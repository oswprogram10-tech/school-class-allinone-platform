"""B20 class external lesson links.

A teacher may publish a short-lived link to a school-approved external HTTPS
site on the class page. The school administrator, not the teacher, owns the
per-school allow-list of exact hosts. This module never calls, embeds, or
inspects the target page and never performs an outbound request.

Sensitive handling
------------------
* Only exact, normalised host names are approved. Wildcards, suffixes and
  substring matches are never accepted.
* Full URLs are treated as sensitive. They are stored only on the active link
  document, are returned only to an authorised teacher or after a student's
  open request is re-authorised, and are never written to audit details or
  error messages.
* Expiry and revocation purge the active document (including the URL) and
  leave a URL-free tombstone. School-host revocation purges all matching pages
  before returning.
* Access is fail-closed from the expiry instant, but the stored URL is removed
  on the next list/open/manage request. Deleting at the exact expiry instant
  cannot be guaranteed by any asynchronous scheduler or TTL, so the approved
  policy (2026-10-28) is "block immediately, purge on the next request". Do not
  report this as deletion at the exact expiry instant.
* Teacher list and update requests re-check the current host approval, so a
  revoked host never returns its full URL even if a purge was interrupted.
* The four collections below are excluded from teacher backups and from
  restore, so a restored old backup cannot revive an expired or revoked link.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import ipaddress
import re
import uuid
from urllib.parse import urlsplit

from .identity import IdentityError
from .learning_common import safe_id as _safe_id, text as _text
from .school_admin import require_school_admin
from . import core_store


SCHOOL_HOSTS = "schoolExternalHosts"
CLASS_LINKS = "classExternalLinks"
LINK_TOMBSTONES = "classExternalLinkTombstones"

HOST_LIMIT = 253
URL_LIMIT = 2000
TITLE_LIMIT = 80
NOTICE_LIMIT = 300
PURPOSE_MIN = 10
PURPOSE_LIMIT = 300
REASON_LIMIT = 300
DEFAULT_EXPIRY_DAYS = 1
MAX_EXPIRY_DAYS = 365
MAX_LINKS_PER_CLASS = 30
# Page batch for host revocation; cleanup repeats until no matching rows remain.
MAX_PURGE_PER_REQUEST = 200

_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".home", ".lan", ".arpa")
_IPV4 = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def _now():
    return datetime.now(timezone.utc)


def _bad(message, code="INVALID_REQUEST", status=400):
    return IdentityError(message, status, code)


def _iso(value):
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    return value if isinstance(value, str) else ""


def _timestamp(value):
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.timestamp()
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(
                tzinfo=timezone.utc).timestamp()
        except ValueError:
            return None
    return None


def normalize_host(value):
    """Return one exact lower-case host, or raise.

    Rejects IP literals, user info, single-label/intranet names, wildcards and
    anything that is not a plain DNS host name.
    """
    if not isinstance(value, str):
        raise _bad("승인할 사이트 주소를 확인해 주세요.")
    host = value.strip().lower()
    if not host or len(host) > HOST_LIMIT or any(char.isspace() for char in host):
        raise _bad("승인할 사이트 주소를 확인해 주세요.")
    if any(char in host for char in ("*", "/", "\\", "@", ":", "?", "#", "%")):
        raise _bad("사이트 주소에는 호스트 이름만 입력해 주세요.")
    host = host.rstrip(".")
    if not host or ".." in host:
        raise _bad("승인할 사이트 주소를 확인해 주세요.")
    try:
        ascii_host = host.encode("idna").decode("ascii").lower()
    except UnicodeError:
        raise _bad("승인할 사이트 주소를 확인해 주세요.") from None
    if _IPV4.match(ascii_host):
        raise _bad("IP 주소는 승인할 수 없습니다.")
    try:
        ipaddress.ip_address(ascii_host)
    except ValueError:
        pass
    else:
        raise _bad("IP 주소는 승인할 수 없습니다.")
    labels = ascii_host.split(".")
    if len(labels) < 2 or not all(_LABEL.match(label) for label in labels):
        raise _bad("승인할 사이트 주소를 확인해 주세요.")
    if ascii_host == "localhost" or ascii_host.endswith(_BLOCKED_SUFFIXES):
        raise _bad("내부 주소는 승인할 수 없습니다.")
    return ascii_host


def parse_https_url(value):
    """Return ``(url, host)`` for a strict public HTTPS URL.

    No user info, no non-standard port, no whitespace or backslashes. The
    caller must still confirm that ``host`` has an active school approval.
    """
    if not isinstance(value, str):
        raise _bad("외부 사이트 주소를 확인해 주세요.")
    url = value.strip()
    if not url or len(url) > URL_LIMIT:
        raise _bad("외부 사이트 주소를 확인해 주세요.")
    if any(char.isspace() or ord(char) < 32 for char in url) or "\\" in url:
        raise _bad("외부 사이트 주소를 확인해 주세요.")
    split = urlsplit(url)
    if split.scheme.lower() != "https":
        raise _bad("HTTPS 주소만 등록할 수 있습니다.")
    if "@" in split.netloc or split.username is not None or split.password is not None:
        raise _bad("로그인 정보가 포함된 주소는 등록할 수 없습니다.")
    try:
        port = split.port
    except ValueError:
        raise _bad("외부 사이트 주소를 확인해 주세요.") from None
    if port is not None and port != 443:
        raise _bad("표준 HTTPS 포트(443)만 사용할 수 있습니다.")
    if not split.hostname:
        raise _bad("외부 사이트 주소를 확인해 주세요.")
    host = normalize_host(split.hostname)
    return url, host


def _host_id(school_id, host):
    digest = hashlib.sha256((school_id + "\n" + host).encode("utf-8")).hexdigest()
    return digest[:32]


def _school_host_key(school_id, host):
    return school_id + "|" + host


class ExternalLinkService:
    """Class link CRUD plus school-scoped host approval."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

    # ------------------------------------------------------------------ helpers
    def _audit(self, actor_id, action, target_type, target_id, details):
        collection = core_store.audit_log_collection(self.db)
        reference = collection.document(uuid.uuid4().hex)
        reference.set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details,
            "created_at": _now(),
        })

    def _teacher_school(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        school_id = actor.get("school_id")
        if (not isinstance(school_id, str) or not school_id
                or actor.get("membership_status") != "active"):
            raise IdentityError(
                "학교 소속이 확인된 교사만 외부 수업 링크를 관리할 수 있습니다.",
                409, "SCHOOL_MEMBERSHIP_REQUIRED")
        return school_id

    def _teacher_uid(self, actor):
        # The session actor carries the teacher app ID; the class gate is keyed by
        # the Firebase UID stored on the teacher profile (as attendance.py does).
        snapshot = core_store.teacher_doc(self.db, actor["id"]).get()
        profile = snapshot.to_dict() if snapshot.exists else None
        uid = profile.get("uid") if profile else None
        if not profile or profile.get("active") is not True or not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid

    def _teacher_room(self, actor, class_id, action="assign"):
        school_id = self._teacher_school(actor)
        class_id = _safe_id(class_id, "학급")
        room = self.identity.authorize_teacher_class(self._teacher_uid(actor), class_id, action)
        room_school = room.get("school_id") if isinstance(room, dict) else None
        if isinstance(room_school, str) and room_school and room_school != school_id:
            raise IdentityError("학급의 학교 소속과 교사의 학교 소속이 다릅니다.",
                                403, "CLASS_ACCESS_DENIED")
        return class_id, school_id, room

    def _student_class(self, actor, class_id):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "STUDENT_REQUIRED")
        class_id = _safe_id(class_id, "학급")
        self.identity.authorize_student_class(actor["id"], class_id)
        return class_id

    def _host_document(self, school_id, host):
        return self.db.collection(SCHOOL_HOSTS).document(_host_id(school_id, host))

    def _approved_host(self, school_id, host):
        snapshot = self._host_document(school_id, host).get()
        data = snapshot.to_dict() if snapshot.exists else None
        if (not data or data.get("status") != "active" or data.get("school_id") != school_id
                or data.get("host") != host):
            raise IdentityError(
                "학교 관리자가 승인한 사이트만 학급에 게시할 수 있습니다.",
                403, "EXTERNAL_HOST_NOT_APPROVED")
        return data

    def _active_links(self, class_id):
        return list(self.db.collection(CLASS_LINKS).where("class_id", "==", class_id).stream())

    def _tombstone(self, link_id):
        snapshot = self.db.collection(LINK_TOMBSTONES).document(link_id).get()
        return snapshot.to_dict() if snapshot.exists else None

    def _purge(self, link_id, data, actor_id, reason):
        """Delete the active document, including its URL, and keep no-URL metadata."""
        class_id = data.get("class_id") if isinstance(data, dict) else None
        school_id = data.get("school_id") if isinstance(data, dict) else None
        if not isinstance(link_id, str) or not link_id:
            return
        self.db.collection(LINK_TOMBSTONES).document(link_id).set({
            "link_id": link_id,
            "class_id": class_id,
            "school_id": school_id,
            "expires_at": data.get("expires_at") if isinstance(data, dict) else None,
            "purged_at": _now(),
            "reason": reason,
        })
        reference = self.db.collection(CLASS_LINKS).document(link_id)
        try:
            reference.delete()
        except Exception:
            # Keep the URL out of the active document even when the delete fails.
            try:
                reference.update({"url": "", "status": "revoked"})
            except Exception:
                pass
            raise
        if isinstance(data, dict):
            self._audit(actor_id, "external_link.purge", "class_external_link", link_id, {
                "class_id": class_id,
                "host": data.get("host"),
                "reason": reason,
                "expires_at": _iso(data.get("expires_at")),
            })

    def _purge_expired(self, rows, actor_id="system"):
        now = _now().timestamp()
        active = []
        for snapshot in rows:
            data = snapshot.to_dict() or {}
            expires = _timestamp(data.get("expires_at"))
            expired = expires is None or expires <= now
            if data.get("status") != "active" or expired:
                self._purge(snapshot.id, data, actor_id, "expired" if expired else "revoked")
                continue
            active.append((snapshot.id, data))
        return active

    def _purge_school_host(self, school_id, host, actor_id):
        """Remove every link for one exact school/host, page by page.

        The host document is marked revoked *before* this runs, so an
        interrupted purge still blocks every student open and hides the URL
        from teacher responses. Successful deletes shrink the query result, so
        repeating the same bounded query reaches every page. Rows that keep
        failing are neutralised (URL blanked, status revoked) and skipped so a
        single bad document cannot stop cleanup of the rest.
        """
        key = _school_host_key(school_id, host)
        collection = self.db.collection(CLASS_LINKS)
        purged = 0
        stalled = set()
        while True:
            rows = list(collection.where("school_host_key", "==", key)
                        .limit(MAX_PURGE_PER_REQUEST).stream())
            if not rows:
                break
            progressed = False
            for snapshot in rows:
                if snapshot.id in stalled:
                    continue
                data = snapshot.to_dict() or {}
                if data.get("school_id") != school_id or data.get("host") != host:
                    # The derived key can only identify this school and host.
                    # A mismatching row is inconsistent; never leave its URL
                    # readable while the host is inactive.
                    reference = collection.document(snapshot.id)
                    try:
                        reference.delete()
                        progressed = True
                    except Exception:
                        try:
                            reference.update({"url": "", "status": "revoked"})
                        except Exception:
                            pass
                        stalled.add(snapshot.id)
                    continue
                try:
                    self._purge(snapshot.id, data, actor_id, "school_host_revoked")
                except Exception:
                    # _purge blanks the URL and marks the record revoked before
                    # re-raising, so fail-closed access is already preserved.
                    stalled.add(snapshot.id)
                    continue
                purged += 1
                progressed = True
            if not progressed:
                break
        return purged

    def _public_link(self, link_id, data, *, include_url):
        result = {
            "id": link_id,
            "class_id": data.get("class_id"),
            "host": data.get("host"),
            "title": data.get("title"),
            "notice": data.get("notice"),
            "created_by": data.get("created_by"),
            "created_by_name": data.get("created_by_name"),
            "created_at": _iso(data.get("created_at")),
            "updated_at": _iso(data.get("updated_at")),
            "expires_at": _iso(data.get("expires_at")),
        }
        if include_url:
            result["url"] = data.get("url")
        else:
            result.pop("created_by", None)
            result.pop("created_by_name", None)
        return result

    def _public_host(self, host_id, data):
        return {
            "id": host_id,
            "host": data.get("host"),
            "purpose": data.get("purpose"),
            "status": data.get("status"),
            "requested_by_name": data.get("requested_by_name"),
            "requested_at": _iso(data.get("requested_at")),
            "decided_at": _iso(data.get("decided_at")),
            "decision_note": data.get("decision_note") or "",
            "revoked_at": _iso(data.get("revoked_at")),
        }

    def _expiry(self, payload):
        now = _now()
        raw_expires = payload.get("expires_at")
        if isinstance(raw_expires, str) and raw_expires.strip():
            try:
                expires = datetime.fromisoformat(raw_expires.strip().replace("Z", "+00:00"))
            except ValueError:
                raise _bad("만료 시각을 확인해 주세요.") from None
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            expires = expires.astimezone(timezone.utc)
        else:
            days = payload.get("expires_in_days", DEFAULT_EXPIRY_DAYS)
            try:
                days = int(days)
            except (TypeError, ValueError):
                raise _bad("이용 기간을 확인해 주세요.") from None
            if days < 1 or days > MAX_EXPIRY_DAYS:
                raise _bad("이용 기간은 1일 이상 365일 이하여야 합니다.")
            expires = now + timedelta(days=days)
        if expires <= now:
            raise _bad("만료 시각은 현재보다 뒤여야 합니다.")
        if expires > now + timedelta(days=MAX_EXPIRY_DAYS):
            raise _bad("이용 기간은 최대 365일입니다.")
        return expires

    def _validate_link_payload(self, payload):
        title = _text(payload.get("title"), "링크 제목", TITLE_LIMIT)
        notice = _text(payload.get("notice"), "학생 안내문", NOTICE_LIMIT)
        url, host = parse_https_url(payload.get("url"))
        expires = self._expiry(payload)
        if len(title) < 2:
            raise _bad("링크 제목을 2자 이상 입력해 주세요.")
        if len(notice) < 5:
            raise _bad("학생 안내문을 5자 이상 입력해 주세요.")
        return title, notice, url, host, expires

    # --------------------------------------------------------------- teacher
    def teacher_state(self, actor, class_id):
        class_id, school_id, _room = self._teacher_room(actor, class_id)
        keys = self._purge_expired(self._active_links(class_id), actor["id"])
        visible = []
        for link_id, data in keys:
            if data.get("school_id") != school_id:
                self._purge(link_id, data, actor["id"], "school_host_revoked")
                continue
            try:
                self._approved_host(school_id, data.get("host") or "")
            except IdentityError:
                # A school-host revocation may have been interrupted. Never
                # hand the full URL back for a host that is no longer active.
                self._purge(link_id, data, actor["id"], "school_host_revoked")
                continue
            visible.append((link_id, data))
        links = [self._public_link(link_id, data, include_url=True)
                 for link_id, data in sorted(
                     visible, key=lambda item: _timestamp(item[1].get("created_at")) or 0,
                     reverse=True)]
        hosts = self._host_rows(school_id)
        return {
            "class_id": class_id,
            "school_id": school_id,
            "can_manage": True,
            "links": links,
            "hosts": [self._public_host(host_id, data) for host_id, data in hosts],
            "default_expiry_days": DEFAULT_EXPIRY_DAYS,
            "max_expiry_days": MAX_EXPIRY_DAYS,
            "notice": "승인된 사이트라도 생각쑥쑥 밖의 사이트입니다. 링크에는 개인정보나 비밀번호를 적지 마세요.",
        }

    def _host_rows(self, school_id):
        rows = list(self.db.collection(SCHOOL_HOSTS).where(
            "school_id", "==", school_id).stream())
        result = [(snapshot.id, snapshot.to_dict() or {}) for snapshot in rows]
        order = {"pending": 0, "active": 1, "rejected": 2, "revoked": 3}
        result.sort(key=lambda item: (order.get(item[1].get("status"), 9),
                                      item[1].get("host") or ""))
        return result

    def create_link(self, actor, payload):
        class_id, school_id, _room = self._teacher_room(actor, payload.get("class_id"))
        title, notice, url, host, expires = self._validate_link_payload(payload)
        self._approved_host(school_id, host)
        active = self._purge_expired(self._active_links(class_id), actor["id"])
        if len(active) >= MAX_LINKS_PER_CLASS:
            raise _bad(f"학급당 링크는 {MAX_LINKS_PER_CLASS}개까지 등록할 수 있습니다.",
                       409, "LINK_LIMIT_REACHED")
        link_id = uuid.uuid4().hex
        now = _now()
        self.db.collection(CLASS_LINKS).document(link_id).set({
            "class_id": class_id,
            "school_id": school_id,
            "school_host_key": _school_host_key(school_id, host),
            "host": host,
            "title": title,
            "url": url,
            "notice": notice,
            "status": "active",
            "created_by": actor["id"],
            "created_by_name": actor.get("name") or "교사",
            "created_at": now,
            "updated_at": now,
            "expires_at": expires,
        })
        self._audit(actor["id"], "external_link.create", "class_external_link", link_id, {
            "class_id": class_id, "host": host, "expires_at": _iso(expires)})
        return self._public_link(link_id, {
            "class_id": class_id, "host": host, "title": title, "url": url,
            "notice": notice, "created_by": actor["id"],
            "created_by_name": actor.get("name") or "교사",
            "created_at": now, "updated_at": now, "expires_at": expires,
        }, include_url=True)

    def update_link(self, actor, payload):
        class_id, school_id, _room = self._teacher_room(actor, payload.get("class_id"))
        link_id = _safe_id(payload.get("link_id"), "링크")
        snapshot = self.db.collection(CLASS_LINKS).document(link_id).get()
        data = snapshot.to_dict() if snapshot.exists else None
        if (not data or data.get("class_id") != class_id or data.get("school_id") != school_id
                or data.get("status") != "active"):
            raise IdentityError("수정할 수 있는 링크를 찾을 수 없습니다.",
                                404, "LINK_NOT_FOUND")
        if self._tombstone(link_id):
            self._purge(link_id, data, actor["id"], "revoked")
            raise IdentityError("이 링크는 더 이상 사용할 수 없습니다.", 410, "LINK_UNAVAILABLE")
        current_expiry = _timestamp(data.get("expires_at"))
        if current_expiry is None or current_expiry <= _now().timestamp():
            self._purge(link_id, data, actor["id"], "expired")
            raise IdentityError("이 링크는 더 이상 사용할 수 없습니다.", 410, "LINK_UNAVAILABLE")
        title, notice, url, host, expires = self._validate_link_payload(payload)
        try:
            self._approved_host(school_id, host)
        except IdentityError:
            if host == data.get("host"):
                # The existing host was revoked; never keep or return its old
                # URL. A different approved host can still repair the card.
                self._purge(link_id, data, actor["id"], "school_host_revoked")
                raise IdentityError("이 링크는 더 이상 사용할 수 없습니다.", 410,
                                    "LINK_UNAVAILABLE") from None
            raise
        now = _now()
        update = {
            "title": title,
            "url": url,
            "notice": notice,
            "host": host,
            "school_host_key": _school_host_key(school_id, host),
            "expires_at": expires,
            "updated_at": now,
        }
        self.db.collection(CLASS_LINKS).document(link_id).update(update)
        self._audit(actor["id"], "external_link.update", "class_external_link", link_id, {
            "class_id": class_id, "host": host, "expires_at": _iso(expires)})
        merged = dict(data)
        merged.update(update)
        return self._public_link(link_id, merged, include_url=True)

    def revoke_link(self, actor, payload):
        class_id, school_id, _room = self._teacher_room(actor, payload.get("class_id"))
        link_id = _safe_id(payload.get("link_id"), "링크")
        reason = (payload.get("reason") or "").strip() if isinstance(payload.get("reason"), str) else ""
        if len(reason) > REASON_LIMIT:
            raise _bad("사유를 300자 이내로 입력해 주세요.")
        snapshot = self.db.collection(CLASS_LINKS).document(link_id).get()
        data = snapshot.to_dict() if snapshot.exists else None
        if (not data or data.get("class_id") != class_id or data.get("school_id") != school_id):
            raise IdentityError("취소할 링크를 찾을 수 없습니다.", 404, "LINK_NOT_FOUND")
        self._purge(link_id, data, actor["id"], "revoked")
        return {"revoked": True}

    def request_host(self, actor, payload):
        class_id, school_id, _room = self._teacher_room(actor, payload.get("class_id"))
        host = normalize_host(payload.get("host"))
        purpose = _text(payload.get("purpose"), "사용 목적", PURPOSE_LIMIT)
        if len(purpose) < PURPOSE_MIN:
            raise _bad("사용 목적을 10자 이상 입력해 주세요.")
        reference = self._host_document(school_id, host)
        snapshot = reference.get()
        current = snapshot.to_dict() if snapshot.exists else None
        if current and current.get("status") == "active":
            return {"host": host, "status": "active", "created": False}
        if current and current.get("status") == "pending":
            return {"host": host, "status": "pending", "created": False}
        now = _now()
        reference.set({
            "school_id": school_id,
            "host": host,
            "purpose": purpose,
            "status": "pending",
            "requested_by": actor["id"],
            "requested_by_name": actor.get("name") or "교사",
            "requested_at": now,
            "requested_class_id": class_id,
            "decided_by": None,
            "decided_at": None,
            "decision_note": "",
            "created_at": (current or {}).get("created_at") or now,
            "revoked_at": None,
        })
        self._audit(actor["id"], "external_host.request", "school_external_host",
                    _host_id(school_id, host), {"host": host})
        return {"host": host, "status": "pending", "created": True}

    # --------------------------------------------------------------- student
    def student_links(self, actor, class_id):
        class_id = self._student_class(actor, class_id)
        rows = self._purge_expired(self._active_links(class_id))
        room = core_store.class_doc(self.db, class_id).get()
        class_school = (room.to_dict() or {}).get("school_id") if room.exists else None
        now = _now().timestamp()
        visible = []
        for link_id, data in rows:
            host = data.get("host")
            if not isinstance(host, str):
                continue
            if class_school and data.get("school_id") != class_school:
                self._purge(link_id, data, "system", "revoked")
                continue
            try:
                self._approved_host(data.get("school_id") or "", host)
            except IdentityError:
                self._purge(link_id, data, "system", "school_host_revoked")
                continue
            expires = _timestamp(data.get("expires_at"))
            if expires is None or expires <= now:
                self._purge(link_id, data, "system", "expired")
                continue
            visible.append(self._public_link(link_id, data, include_url=False))
        visible.sort(key=lambda item: item.get("expires_at") or "")
        return {
            "class_id": class_id,
            "links": visible,
            "notice": "표시된 곳은 생각쑥쑥 밖의 사이트입니다. 선생님이 안내한 경우에만 열고, 개인정보나 비밀번호는 입력하지 마세요.",
        }

    def open_link(self, actor, payload):
        class_id = self._student_class(actor, payload.get("class_id"))
        link_id = _safe_id(payload.get("link_id"), "링크")
        if self._tombstone(link_id):
            raise IdentityError("이 링크는 만료되었거나 취소되었습니다.", 410, "LINK_UNAVAILABLE")
        snapshot = self.db.collection(CLASS_LINKS).document(link_id).get()
        data = snapshot.to_dict() if snapshot.exists else None
        if (not data or data.get("class_id") != class_id or data.get("status") != "active"):
            raise IdentityError("이 링크는 만료되었거나 취소되었습니다.", 410, "LINK_UNAVAILABLE")
        room = core_store.class_doc(self.db, class_id).get()
        class_school = (room.to_dict() or {}).get("school_id") if room.exists else None
        if class_school and data.get("school_id") != class_school:
            self._purge(link_id, data, "system", "revoked")
            raise IdentityError("이 링크는 만료되었거나 취소되었습니다.", 410, "LINK_UNAVAILABLE")
        expires = _timestamp(data.get("expires_at"))
        if expires is None or expires <= _now().timestamp():
            self._purge(link_id, data, "system", "expired")
            raise IdentityError("이 링크는 만료되었거나 취소되었습니다.", 410, "LINK_UNAVAILABLE")
        try:
            self._approved_host(data.get("school_id") or "", data.get("host") or "")
        except IdentityError:
            self._purge(link_id, data, "system", "school_host_revoked")
            raise IdentityError("이 링크는 만료되었거나 취소되었습니다.", 410, "LINK_UNAVAILABLE") from None
        url = data.get("url")
        if not isinstance(url, str) or not url:
            raise IdentityError("이 링크는 만료되었거나 취소되었습니다.", 410, "LINK_UNAVAILABLE")
        # Re-validate at open time so a tampered or legacy record cannot turn
        # into a non-HTTPS, user-info, private-host or unapproved-host URL.
        validated_url, host = parse_https_url(url)
        if host != data.get("host"):
            raise IdentityError("이 링크는 만료되었거나 취소되었습니다.", 410, "LINK_UNAVAILABLE")
        self._audit(actor["id"], "external_link.open", "class_external_link", link_id, {
            "class_id": class_id, "host": host})
        return {
            "url": validated_url,
            "host": host,
            "title": data.get("title"),
            "notice": data.get("notice"),
            "expires_at": _iso(data.get("expires_at")),
        }

    # ---------------------------------------------------------- school admin
    def admin_hosts(self, actor):
        _membership, _school = require_school_admin(self.identity, actor)
        rows = self._host_rows(actor["school_id"])
        return {
            "school_id": actor["school_id"],
            "hosts": [self._public_host(host_id, data) for host_id, data in rows],
        }

    def admin_decide(self, actor, payload):
        require_school_admin(self.identity, actor)
        host_id = _safe_id(payload.get("host_id"), "사이트")
        decision = payload.get("decision")
        if decision not in {"approve", "reject"}:
            raise _bad("처리 방법을 확인해 주세요.")
        note = (payload.get("note") or "").strip() if isinstance(payload.get("note"), str) else ""
        if len(note) > REASON_LIMIT:
            raise _bad("메모를 300자 이내로 입력해 주세요.")
        reference = self.db.collection(SCHOOL_HOSTS).document(host_id)
        snapshot = reference.get()
        data = snapshot.to_dict() if snapshot.exists else None
        if not data or data.get("school_id") != actor["school_id"]:
            raise IdentityError("승인 요청을 찾을 수 없습니다.", 404, "HOST_REQUEST_NOT_FOUND")
        current = data.get("status")
        if decision == "approve":
            if current == "active":
                return {"host": data.get("host"), "status": "active"}
            if current != "pending":
                raise IdentityError("승인 대기 중인 요청만 승인할 수 있습니다.",
                                    409, "HOST_REQUEST_NOT_PENDING")
            reference.update({
                "status": "active",
                "decided_by": actor["id"],
                "decided_by_name": actor.get("name") or "학교 관리자",
                "decided_at": _now(),
                "decision_note": note,
                "revoked_at": None,
            })
            self._audit(actor["id"], "external_host.approve", "school_external_host",
                        host_id, {"host": data.get("host")})
            return {"host": data.get("host"), "status": "active"}
        if current != "pending":
            raise IdentityError("승인 대기 중인 요청만 반려할 수 있습니다.",
                                409, "HOST_REQUEST_NOT_PENDING")
        reference.update({
            "status": "rejected",
            "decided_by": actor["id"],
            "decided_by_name": actor.get("name") or "학교 관리자",
            "decided_at": _now(),
            "decision_note": note,
        })
        self._audit(actor["id"], "external_host.reject", "school_external_host",
                    host_id, {"host": data.get("host")})
        return {"host": data.get("host"), "status": "rejected"}

    def admin_revoke(self, actor, payload):
        require_school_admin(self.identity, actor)
        host_id = _safe_id(payload.get("host_id"), "사이트")
        reason = (payload.get("reason") or "").strip() if isinstance(payload.get("reason"), str) else ""
        if len(reason) > REASON_LIMIT:
            raise _bad("사유를 300자 이내로 입력해 주세요.")
        reference = self.db.collection(SCHOOL_HOSTS).document(host_id)
        snapshot = reference.get()
        data = snapshot.to_dict() if snapshot.exists else None
        if not data or data.get("school_id") != actor["school_id"]:
            raise IdentityError("승인된 사이트를 찾을 수 없습니다.", 404, "HOST_REQUEST_NOT_FOUND")
        if data.get("status") != "active":
            raise IdentityError("승인된 사이트만 사용 중지할 수 있습니다.",
                                409, "HOST_NOT_ACTIVE")
        host = data.get("host")
        reference.update({
            "status": "revoked",
            "revoked_at": _now(),
            "revoked_by": actor["id"],
            "decision_note": reason,
        })
        purged = self._purge_school_host(actor["school_id"], host, actor["id"])
        self._audit(actor["id"], "external_host.revoke", "school_external_host",
                    host_id, {"host": host, "purged_links": purged})
        return {"host": host, "status": "revoked", "purged_links": purged}
