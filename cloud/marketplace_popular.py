"""Marketplace popularity: usage records, automatic ranking, operator picks, mixing (MKPOP).

Server only. Three collections, none of them readable by a client:
- ``marketplaceUsage``: one document per (kind, share, teacher) saying when that
  teacher last used the material. The teacher id stays inside this document and
  never reaches a response or a log.
- ``marketplacePopular/current``: the ranking computed at most once a day
  (distinct teachers per material in the last 30 days).
- ``marketplaceFeatured``: the operator's picks (reviewers only).

This module holds the pure functions and the small storage helpers.
``marketplace.py`` and ``game_content_shares.py`` only call them.
"""
import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone
from . import core_store

_LOG = logging.getLogger(__name__)

USAGE_COLLECTION = "marketplaceUsage"
POPULAR_COLLECTION = "marketplacePopular"
POPULAR_DOC = "current"
FEATURED_COLLECTION = "marketplaceFeatured"

WINDOW_DAYS = 30
POPULAR_MIN_TEACHERS = 3
POPULAR_LIMIT = 10
POPULAR_REFRESH = timedelta(hours=24)
MAX_STORED_COUNTS = 1000
FEATURED_SLOTS = (3, 6, 9)  # 0-based places of the picks inside the mixed ten
FEATURED_MAX = 3
USAGE_KINDS = frozenset({"problem", "game", "class_material", "game_content"})


def as_datetime(value):
    """Datetime (or ISO text) as an aware UTC datetime; None when unusable."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def usage_doc_id(kind, share_id, teacher_id):
    return hashlib.sha256(f"{kind}:{share_id}:{teacher_id}".encode("utf-8")).hexdigest()[:32]


def featured_doc_id(kind, share_id):
    return hashlib.sha256(f"{kind}:{share_id}".encode("utf-8")).hexdigest()[:32]


def _neg_time(value):
    parsed = as_datetime(value)
    return -(parsed.timestamp() if parsed else 0.0)


def count_recent_teachers(rows, now, days=WINDOW_DAYS):
    """Distinct teachers per material whose last use is within ``days`` of ``now``.

    A use exactly ``days`` ago counts; one second earlier does not. Returns
    ``[{kind, share_id, teachers, last_used_at}]`` ordered by teachers (most first),
    then by the newest use. Teacher ids are only counted, never returned.
    """
    cutoff = now - timedelta(days=days)
    teachers, newest = {}, {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        used = as_datetime(row.get("last_used_at"))
        kind, share_id, teacher = row.get("kind"), row.get("share_id"), row.get("teacher_id")
        if used is None or used < cutoff or not kind or not share_id or not teacher:
            continue
        key = (kind, share_id)
        teachers.setdefault(key, set()).add(teacher)
        if key not in newest or used > newest[key]:
            newest[key] = used
    counts = [{"kind": key[0], "share_id": key[1], "teachers": len(people),
               "last_used_at": newest[key].isoformat()}
              for key, people in teachers.items()]
    counts.sort(key=lambda item: (-item["teachers"], _neg_time(item["last_used_at"]),
                                  item["kind"], item["share_id"]))
    return counts


def mix_popular(auto, featured, limit=POPULAR_LIMIT):
    """Mix the automatic ranking with the operator's picks.

    ``auto`` and ``featured`` are ordered lists of dicts with ``kind`` and
    ``share_id`` (``auto`` may carry ``teachers``). A material on both sides stays
    once, in its automatic place, marked ``featured``. Up to three picks take the
    4th, 7th and 10th places when the automatic ranking can fill the rest;
    otherwise the picks follow the automatic ranking.
    """
    def key(item):
        return (item.get("kind"), item.get("share_id"))

    featured_keys = {key(item) for item in featured}
    auto_keys = {key(item) for item in auto}
    auto_rows = [{"kind": item["kind"], "share_id": item["share_id"],
                  "teachers": item.get("teachers"), "featured": key(item) in featured_keys,
                  "source": "auto"} for item in auto]
    picks, seen = [], set()
    for item in featured:
        if key(item) in auto_keys or key(item) in seen:
            continue
        seen.add(key(item))
        picks.append({"kind": item["kind"], "share_id": item["share_id"], "teachers": None,
                      "featured": True, "source": "featured"})
    g = min(FEATURED_MAX, len(picks))
    if len(auto_rows) >= limit - g:
        mixed = auto_rows[:max(limit - g, 0)]
        for slot, pick in zip(FEATURED_SLOTS, picks[:g]):
            mixed.insert(min(slot, len(mixed)), pick)
    else:
        mixed = auto_rows + picks
    mixed = mixed[:limit]
    for rank, row in enumerate(mixed, start=1):
        row["rank"] = rank
    return mixed


class MarketplacePopularStore:
    """Storage helpers over a Firestore-like ``db``."""

    def __init__(self, db, clock=None):
        self.db = db
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    # ------------------------------------------------------------------ usage
    def record_usage(self, kind, share_id, teacher_id, action, *, owner_id=None, now=None):
        """Remember that a teacher used a material. Never raises, never blocks the request."""
        try:
            if (kind not in USAGE_KINDS or not share_id or not teacher_id
                    or (owner_id is not None and owner_id == teacher_id)):
                return False
            now = now or self._clock()
            ref = self.db.collection(USAGE_COLLECTION).document(
                usage_doc_id(kind, share_id, teacher_id))
            snap = ref.get()
            current = snap.to_dict() if snap.exists else None
            if current:
                actions = [a for a in (current.get("actions") or []) if isinstance(a, str)]
                if action not in actions:
                    actions.append(action)
                ref.update({"last_used_at": now, "actions": actions})
            else:
                ref.set({"kind": kind, "share_id": share_id, "teacher_id": teacher_id,
                         "first_used_at": now, "last_used_at": now, "actions": [action]})
            return True
        except Exception:
            # No ids, titles or error text: this log line must never carry a personal value.
            _LOG.warning("marketplace_usage_failed")
            return False

    # ---------------------------------------------------------------- ranking
    def counts(self, now=None):
        """Return ``(computed_at, counts)``, recomputing when older than 24 hours."""
        now = now or self._clock()
        ref = self.db.collection(POPULAR_COLLECTION).document(POPULAR_DOC)
        snap = ref.get()
        data = (snap.to_dict() or {}) if snap.exists else {}
        computed = as_datetime(data.get("computed_at"))
        if (computed is not None and isinstance(data.get("counts"), list)
                and data.get("window_days") == WINDOW_DAYS
                and computed <= now and now - computed <= POPULAR_REFRESH):
            return computed, data["counts"]
        cutoff = now - timedelta(days=WINDOW_DAYS)
        # One microsecond below the cutoff: the strict ">" then keeps "exactly 30 days ago".
        query = self.db.collection(USAGE_COLLECTION).where(
            "last_used_at", ">", cutoff - timedelta(microseconds=1))
        counts = count_recent_teachers((s.to_dict() or {} for s in query.stream()), now,
                                       WINDOW_DAYS)[:MAX_STORED_COUNTS]
        try:
            ref.set({"computed_at": now, "window_days": WINDOW_DAYS, "counts": counts})
        except Exception:
            _LOG.warning("marketplace_popular_store_failed")
        return now, counts

    # --------------------------------------------------------------- featured
    def featured_docs(self):
        rows = [s.to_dict() or {} for s in self.db.collection(FEATURED_COLLECTION).stream()]
        rows = [r for r in rows if r.get("kind") and r.get("share_id")]
        rows.sort(key=lambda r: (r.get("order") if type(r.get("order")) is int else 0,
                                 _neg_time(r.get("added_at")), r["kind"], r["share_id"]))
        return rows

    def featured_get(self, kind, share_id):
        snap = self.db.collection(FEATURED_COLLECTION).document(
            featured_doc_id(kind, share_id)).get()
        return (snap.to_dict() or {}) if snap.exists else None

    def featured_set(self, doc):
        self.db.collection(FEATURED_COLLECTION).document(
            featured_doc_id(doc["kind"], doc["share_id"])).set(doc)

    def featured_delete(self, kind, share_id):
        self.db.collection(FEATURED_COLLECTION).document(
            featured_doc_id(kind, share_id)).delete()

    def audit(self, action, kind, share_id, reviewer_uid, now):
        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
            "action": action, "kind": kind, "share_id": share_id,
            "reviewer_uid": reviewer_uid, "at": now,
        })

    @staticmethod
    def featured_active(doc, now):
        ends = as_datetime(doc.get("ends_at"))
        return ends is None or ends > now
