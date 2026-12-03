"""Anonymous answer comparison and big-screen display operations (A10) for ``LearningExtensionsService``.

``LearningExtensionsService`` in ``cloud/learning_extensions.py`` inherits ``AnonymousCompareMixin``.
Rule: this module never imports ``cloud.learning_extensions`` (that module imports this one).
"""

import random
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

from .identity import IdentityError, _digest, _timestamp
from .learning_common import iso as _iso, safe_id as _safe_id
from . import core_store


ANONYMOUS_DISPLAY_MIN_MINUTES = 5
ANONYMOUS_DISPLAY_MAX_MINUTES = 120
ANONYMOUS_DISPLAY_DEFAULT_MINUTES = 45
ANONYMOUS_DISPLAY_MAX_CARDS = 40
ANONYMOUS_DISPLAY_BODY_LIMIT = 4000
ANONYMOUS_DISPLAY_NOTICE = (
    "학생 이름·ID·점수·수준·피드백은 표시하지 않습니다. "
    "답안 내용 자체에 이름이 드러날 수 있으므로 큰 화면에 내보내기 전에 확인해 주세요."
)
ANONYMOUS_DISPLAY_EXPIRY_NOTICE = (
    "만료는 삭제가 아닙니다. 만료·종료는 큰 화면 링크의 공개 접근만 막고, 저장된 익명 답안 "
    "사본은 자동으로 삭제되지 않습니다. 세션이 끝나면 종료하고, 기기에 남은 링크·화면 캡처를 "
    "직접 정리해 주세요."
)
ANONYMOUS_DISPLAY_WARNINGS = (
    "답안 본문에 학생 이름·학급·학교·연락처 등 개인정보가 없는지 내보내기 전에 직접 확인해 주세요.",
    "링크를 아는 사람은 만료 전까지 답안을 볼 수 있습니다. 큰 화면 밖으로 링크를 공유하지 마세요.",
    "만료는 삭제가 아닙니다. 수업이 끝나면 세션을 종료해 주세요.",
)
ANONYMOUS_DISPLAY_MAX_REDACT_TERMS = 20
ANONYMOUS_DISPLAY_REDACT_TERM_LIMIT = 50
ANONYMOUS_RATE_WINDOW_SECONDS = 300
ANONYMOUS_RATE_MAX_REQUESTS = 180
ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS = 600
ANONYMOUS_RATE_MAX_FAILURES = 40


class AnonymousCompareMixin:
    """Anonymous comparison and displays; authorization helpers and audit remain service-owned."""

    # ------------------------------------------------------------------
    # A10 anonymous answer comparison and read-only big-screen view
    # ------------------------------------------------------------------
    def _anonymous_display_card(self, body):
        text = body if isinstance(body, str) else ""
        text = text.strip()
        truncated = len(text) > ANONYMOUS_DISPLAY_BODY_LIMIT
        if truncated:
            text = text[:ANONYMOUS_DISPLAY_BODY_LIMIT].rstrip() + "…"
        return {"body": text, "word_count": len(text.split()), "truncated": truncated}

    @staticmethod
    def _anonymous_client_key(client_ip):
        value = client_ip if isinstance(client_ip, str) else ""
        return value.strip()[:64] or "unknown"

    def _anonymous_rate(self, key, window_seconds, max_attempts):
        """Persistent Firestore-backed request/failure counting.

        ``rate_limiter`` keeps a process cache for speed but also writes the
        shared Firestore document, so a Cloud Run restart does not reset it.
        """
        try:
            from .rate_limiter import check_rate_limit, record_failed_attempt
        except ImportError:
            from rate_limiter import check_rate_limit, record_failed_attempt
        message = "익명 화면 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요."
        check_rate_limit(self.db, key, window_seconds=window_seconds,
                         max_attempts=max_attempts, error_message=message)
        record_failed_attempt(self.db, key, window_seconds=window_seconds,
                              max_attempts=max_attempts)

    def _anonymous_redact_terms(self, value):
        if value is None:
            return []
        if not isinstance(value, list) or len(value) > ANONYMOUS_DISPLAY_MAX_REDACT_TERMS:
            raise IdentityError("가릴 낱말은 20개까지 입력할 수 있습니다.", 400, "INVALID_REQUEST")
        terms, seen = [], set()
        for raw in value:
            if not isinstance(raw, str):
                raise IdentityError("가릴 낱말을 확인해 주세요.", 400, "INVALID_REQUEST")
            term = " ".join(raw.split()).strip()
            if not term:
                continue
            if len(term) > ANONYMOUS_DISPLAY_REDACT_TERM_LIMIT:
                raise IdentityError("가릴 낱말은 하나당 50자 이내로 입력해 주세요.",
                                    400, "INVALID_REQUEST")
            key = term.casefold()
            if key in seen:
                continue
            seen.add(key)
            terms.append(term)
        return sorted(terms, key=len, reverse=True)

    @staticmethod
    def _anonymous_redact(text, terms):
        result = text if isinstance(text, str) else ""
        count = 0
        for term in terms:
            result, replaced = re.subn(re.escape(term), "○○", result, flags=re.IGNORECASE)
            count += replaced
        return result, count

    @staticmethod
    def _anonymous_display_public_cards(cards):
        safe = []
        for card in cards if isinstance(cards, list) else []:
            if not isinstance(card, dict):
                continue
            body = card.get("body") if isinstance(card.get("body"), str) else ""
            label = card.get("label") if isinstance(card.get("label"), str) else "답안"
            count = card.get("word_count")
            safe.append({
                "label": label,
                "body": body,
                "word_count": count if type(count) is int else len(body.split()),
                "truncated": card.get("truncated") is True,
            })
        return safe

    def _anonymous_display_status(self, row):
        if row.get("revoked_at"):
            return "revoked"
        expires = _timestamp(row.get("expires_at"))
        return "expired" if expires is None or expires <= time.time() else "active"

    def _anonymous_display_session_row(self, row):
        return {
            "id": row.get("id"),
            "assignment_id": row.get("assignment_id"),
            "title": row.get("title"),
            "status": self._anonymous_display_status(row),
            "card_count": len(row.get("cards") or []),
            "created_at": _iso(row.get("created_at")),
            "expires_at": _iso(row.get("expires_at")),
            "revoked_at": _iso(row.get("revoked_at")),
        }

    def _anonymous_candidates(self, actor, assignment_id):
        assignment, problem = self.assessment._authorize_teacher_assignment(
            actor, assignment_id, "analyze")
        class_id = assignment.get("class_id")
        members = {}
        for member_snap in core_store.class_membership_collection(self.db).where("class_id", "==", class_id).stream():
            member = member_snap.to_dict() or {}
            if member.get("student_id") and (member.get("active") is True or member.get("status") == "active"):
                members[member["student_id"]] = member.get("number") or ""
        candidates = {}
        for answer_snap in self.db.collection("answers").where("assignment_id", "==", assignment_id).stream():
            answer = answer_snap.to_dict() or {}
            sid = answer.get("student_id")
            if sid not in members:
                continue
            if assignment.get("student_id") and assignment["student_id"] != sid:
                continue
            if answer.get("submission_status") not in {"submitted", "resubmission_complete"}:
                continue
            version = self._current_answer_version(answer, answer_snap.id)
            if not version or version.get("submitted_at") is None:
                continue
            body = version.get("body") if isinstance(version.get("body"), str) else ""
            if not body.strip():
                continue
            card = self._anonymous_display_card(body)
            candidates[sid] = {
                "student_id": sid,
                "name": "학생",
                "number": members[sid],
                "version": version.get("version"),
                "submitted_at": _iso(version.get("submitted_at")),
                "body": body,
                "word_count": card["word_count"],
                "truncated": card["truncated"],
            }
        for sid, item in candidates.items():
            student_snap = self.db.collection("students").document(sid).get()
            student = student_snap.to_dict() if student_snap.exists else {}
            item["name"] = (student or {}).get("name") or "학생"
        return assignment, problem, candidates

    def get_anonymous_compare(self, actor, assignment_id):
        """Teacher-only candidate and session list; answer bodies are not returned."""
        assignment_id = _safe_id(assignment_id, "과제 ID")
        assignment, problem, candidates = self._anonymous_candidates(actor, assignment_id)
        sessions = []
        for snap in (self.db.collection("anonymousDisplaySessions")
                     .where("teacher_id", "==", actor.get("id")).stream()):
            row = snap.to_dict() or {}
            if row.get("assignment_id") != assignment_id:
                continue
            row["id"] = snap.id
            sessions.append(self._anonymous_display_session_row(row))
        sessions.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        ordered = sorted(candidates.values(),
                         key=lambda item: (int(item["number"]) if str(item["number"]).isdigit() else 9999,
                                           item["name"]))
        return {
            "assignment": {"id": assignment_id},
            "problem": {"title": problem.get("title") or "과제",
                        "question_type": problem.get("question_type", "essay") or "essay"},
            "candidates": ordered,
            "sessions": sessions[:20],
            "limits": {
                "min_minutes": ANONYMOUS_DISPLAY_MIN_MINUTES,
                "max_minutes": ANONYMOUS_DISPLAY_MAX_MINUTES,
                "default_minutes": ANONYMOUS_DISPLAY_DEFAULT_MINUTES,
                "max_cards": ANONYMOUS_DISPLAY_MAX_CARDS,
            },
            "notice": ANONYMOUS_DISPLAY_NOTICE,
            "expiry_notice": ANONYMOUS_DISPLAY_EXPIRY_NOTICE,
            "warnings": list(ANONYMOUS_DISPLAY_WARNINGS),
            "redaction_note": ("선택한 답안에서 가릴 낱말을 지정하면 저장·표시되는 사본에서 "
                               "○○로 바꿉니다. 원본 답안은 바뀌지 않습니다."),
        }

    def create_anonymous_display(self, actor, payload):
        actor_id = self._teacher(actor)
        assignment_id = _safe_id(payload.get("assignment_id"), "과제 ID")
        raw_ids = payload.get("student_ids")
        if not isinstance(raw_ids, list) or not 1 <= len(raw_ids) <= ANONYMOUS_DISPLAY_MAX_CARDS:
            raise IdentityError("표시할 답안을 1~40개 선택해 주세요.", 400, "INVALID_REQUEST")
        student_ids = []
        for value in raw_ids:
            if not isinstance(value, str) or not value.strip() or value.strip() in student_ids:
                raise IdentityError("표시할 학생 선택을 확인해 주세요.", 400, "INVALID_REQUEST")
            student_ids.append(value.strip())
        title = payload.get("title") or ""
        if not isinstance(title, str) or len(title) > 120:
            raise IdentityError("표시 제목을 120자 이내로 입력해 주세요.", 400, "INVALID_REQUEST")
        raw_minutes = payload.get("expires_minutes", ANONYMOUS_DISPLAY_DEFAULT_MINUTES)
        if isinstance(raw_minutes, bool):
            raw_minutes = -1
        try:
            minutes = int(raw_minutes)
        except (TypeError, ValueError):
            minutes = -1
        if not ANONYMOUS_DISPLAY_MIN_MINUTES <= minutes <= ANONYMOUS_DISPLAY_MAX_MINUTES:
            raise IdentityError("공개 시간은 5~120분 사이에서 선택해 주세요.", 400, "INVALID_REQUEST")
        redact_terms = self._anonymous_redact_terms(payload.get("redact_terms"))

        assignment, problem, candidates = self._anonymous_candidates(actor, assignment_id)
        if any(sid not in candidates for sid in student_ids):
            raise IdentityError("선택한 학생 중 제출한 답안이 없는 학생이 있습니다.", 400, "INVALID_REQUEST")
        cards, redacted_count = [], 0
        for sid in student_ids:
            body, replaced = self._anonymous_redact(candidates[sid]["body"], redact_terms)
            redacted_count += replaced
            cards.append(self._anonymous_display_card(body))
        random.SystemRandom().shuffle(cards)
        for index, card in enumerate(cards, 1):
            card["label"] = f"답안 {index}"
        title = title.strip() or f"{problem.get('title') or '과제'} 익명 답안"
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=minutes)
        display_id = "ads_" + uuid.uuid4().hex
        self.db.collection("anonymousDisplaySessions").document(display_id).set({
            "id": display_id,
            "teacher_id": actor_id,
            "class_id": assignment.get("class_id"),
            "assignment_id": assignment_id,
            "title": title[:120],
            "token_hash": _digest(token),
            "cards": cards,
            "created_at": now,
            "expires_at": expires_at,
            "revoked_at": None,
        })
        self._create_audit(actor_id, "anonymous_display_create", "assignment", assignment_id,
                           {"display_id": display_id, "card_count": len(cards),
                            "expires_at": expires_at.isoformat(),
                            "redacted_count": redacted_count})
        return {
            "id": display_id,
            "token": token,
            "title": title[:120],
            "expires_at": expires_at.isoformat(),
            "card_count": len(cards),
            "cards": self._anonymous_display_public_cards(cards),
            "notice": ANONYMOUS_DISPLAY_NOTICE,
            "expiry_notice": ANONYMOUS_DISPLAY_EXPIRY_NOTICE,
            "warnings": list(ANONYMOUS_DISPLAY_WARNINGS),
            "redacted_count": redacted_count,
            "redaction_applied": bool(redact_terms),
        }

    def list_anonymous_displays(self, actor, assignment_id=None):
        actor_id = self._teacher(actor)
        if assignment_id:
            assignment_id = _safe_id(assignment_id, "과제 ID")
            self.assessment._authorize_teacher_assignment(actor, assignment_id, "analyze")
        items = []
        for snap in (self.db.collection("anonymousDisplaySessions")
                     .where("teacher_id", "==", actor_id).stream()):
            row = snap.to_dict() or {}
            if assignment_id and row.get("assignment_id") != assignment_id:
                continue
            row["id"] = snap.id
            items.append(self._anonymous_display_session_row(row))
        items.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return {"items": items[:20],
                "expiry_notice": ANONYMOUS_DISPLAY_EXPIRY_NOTICE,
                "notice": "세션 토큰은 만든 직후 한 번만 표시되며 이 목록에는 다시 나오지 않습니다."}

    def revoke_anonymous_display(self, actor, payload):
        actor_id = self._teacher(actor)
        display_id = _safe_id(payload.get("id"), "표시 ID")
        snap = self.db.collection("anonymousDisplaySessions").document(display_id).get()
        row = snap.to_dict() if snap.exists else None
        if not row:
            raise IdentityError("익명 표시 세션을 찾을 수 없거나 만료되었습니다.", 404,
                                "ANONYMOUS_DISPLAY_NOT_FOUND")
        if row.get("teacher_id") != actor_id:
            raise IdentityError("이 익명 표시 세션을 종료할 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        revoked_at = row.get("revoked_at")
        if not revoked_at:
            revoked_at = datetime.now(timezone.utc)
            snap.reference.update({"revoked_at": revoked_at})
            self._create_audit(actor_id, "anonymous_display_revoke", "assignment",
                               row.get("assignment_id"), {"display_id": display_id})
        return {"id": display_id, "status": "revoked", "revoked_at": _iso(revoked_at)}

    def public_anonymous_compare(self, token, client_ip=None):
        """Unauthenticated, read-only presentation payload with no identity fields.

        Request volume and invalid-token failures are counted per client in the
        shared Firestore limiter, so a restart or a second Cloud Run instance
        keeps the same limit.
        """
        client = self._anonymous_client_key(client_ip)
        failure_key = "anonymous-fail:" + client
        self._anonymous_rate("anonymous-request:" + client,
                             ANONYMOUS_RATE_WINDOW_SECONDS,
                             ANONYMOUS_RATE_MAX_REQUESTS)
        if not isinstance(token, str) or not 5 <= len(token) <= 200:
            self._anonymous_rate(failure_key, ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS,
                                 ANONYMOUS_RATE_MAX_FAILURES)
            raise IdentityError("익명 표시 세션을 찾을 수 없거나 만료되었습니다.", 404,
                                "ANONYMOUS_DISPLAY_NOT_FOUND")
        matches = list(self.db.collection("anonymousDisplaySessions")
                       .where("token_hash", "==", _digest(token)).limit(2).stream())
        if len(matches) != 1:
            self._anonymous_rate(failure_key, ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS,
                                 ANONYMOUS_RATE_MAX_FAILURES)
            raise IdentityError("익명 표시 세션을 찾을 수 없거나 만료되었습니다.", 404,
                                "ANONYMOUS_DISPLAY_NOT_FOUND")
        snap = matches[0] if hasattr(matches[0], "to_dict") else matches[0][1]
        row = snap.to_dict() if hasattr(snap, "to_dict") else snap
        if self._anonymous_display_status(row or {}) != "active":
            self._anonymous_rate(failure_key, ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS,
                                 ANONYMOUS_RATE_MAX_FAILURES)
            raise IdentityError("익명 표시 세션을 찾을 수 없거나 만료되었습니다.", 404,
                                "ANONYMOUS_DISPLAY_NOT_FOUND")
        return {
            "title": row.get("title"),
            "created_at": _iso(row.get("created_at")),
            "expires_at": _iso(row.get("expires_at")),
            "cards": self._anonymous_display_public_cards(row.get("cards")),
            "notice": ANONYMOUS_DISPLAY_NOTICE,
        }
