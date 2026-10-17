"""Firestore-backed Independent Anonymous Vote & Roulette Service for Phase 5.

This service is strictly decoupled from the Game runtime and game registry.
It handles anonymous polling, 1-vote-per-device token hashing, probability roulette spins,
retention policies, and auto-purge with Firestore transactional integrity.
"""
from datetime import datetime, timezone
import hashlib
import hmac
import random
import secrets
import threading
import time
import uuid

from .identity import IdentityError, _timestamp
from .rate_limiter import check_rate_limit, record_failed_attempt, clear_failed_attempts

_VOTE_LOCK = threading.Lock()
_VOTE_FAILED_ATTEMPTS = {}


def _record_vote_failed_attempt(key, window_seconds=300, max_attempts=5):
    now = time.time()
    with _VOTE_LOCK:
        attempts = [t for t in _VOTE_FAILED_ATTEMPTS.get(key, []) if now - t < window_seconds]
        attempts.append(now)
        _VOTE_FAILED_ATTEMPTS[key] = attempts
        return len(attempts) >= max_attempts


def _check_vote_rate_limit(key, window_seconds=300, max_attempts=5):
    now = time.time()
    with _VOTE_LOCK:
        attempts = [t for t in _VOTE_FAILED_ATTEMPTS.get(key, []) if now - t < window_seconds]
        _VOTE_FAILED_ATTEMPTS[key] = attempts
        if len(attempts) >= max_attempts:
            raise IdentityError("참여 코드 입력 시도 횟수를 초과했습니다. 잠시 후 다시 시도해 주세요.", 429, "TOO_MANY_ATTEMPTS")


def _clear_vote_failed_attempts(key):
    with _VOTE_LOCK:
        _VOTE_FAILED_ATTEMPTS.pop(key, None)


def _safe_id(value, label):
    if not isinstance(value, str) or not value.strip():
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    val = value.strip()
    if any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in val):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return val


def _iso(val):
    if isinstance(val, datetime):
        return val.isoformat()
    return val or ""


def _timing_safe_match(a, b):
    if not isinstance(a, str) or not isinstance(b, str):
        return False
    return hmac.compare_digest(a.strip(), b.strip())


DEFAULT_COLORS = [
    "#FF6384", "#36A2EB", "#FFCE56", "#4BC0C0",
    "#9966FF", "#FF9F40", "#E7E9ED", "#22C55E",
    "#EC4899", "#8B5CF6", "#F59E0B", "#06B6D4"
]


class VoteService:
    """Manages anonymous polls, 1-vote-per-device token hashes, roulette, and retention."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db
        self.settings = getattr(identity_service, "settings", None)

    def _teacher_uid(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        teacher = self.db.collection("teachers").document(actor["id"]).get()
        profile = teacher.to_dict() if teacher.exists else None
        uid = profile.get("uid") if profile else None
        if not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid

    def _verify_class_access(self, actor, class_id, required_role="any", action="read"):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        
        class_id = _safe_id(class_id, "학급 ID")
        role = actor.get("role")

        if role == "teacher":
            uid = self._teacher_uid(actor)
            try:
                self.identity.authorize_teacher_class(uid, class_id, action, roster=False)
            except IdentityError:
                raise IdentityError("해당 학급에 대한 교사 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
            return "teacher"
        elif role == "student":
            if required_role == "teacher":
                raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
            # Verify student membership
            student_id = actor.get("id")
            mem_doc = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
            if not mem_doc.exists or not (mem_doc.to_dict() or {}).get("active"):
                raise IdentityError("해당 학급의 학생 멤버십이 확인되지 않았습니다.", 403, "CLASS_ACCESS_DENIED")
            return "student"
        else:
            raise IdentityError("유효한 역할이 아닙니다.", 403, "CLASS_ACCESS_DENIED")

    def _generate_join_code(self):
        return f"{secrets.randbelow(900000) + 100000}"

    # --------------------------------------------------------------------------
    # Poll Management (Teacher)
    # --------------------------------------------------------------------------
    def create_poll(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")

        title = str(payload.get("title") or "새 익명 투표").strip()[:100]
        description = str(payload.get("description") or "").strip()[:500]
        raw_options = payload.get("options")
        if not isinstance(raw_options, list) or len(raw_options) < 2 or len(raw_options) > 20:
            raise IdentityError("선택지는 2개 이상 20개 이하로 지정해야 합니다.", 400, "INVALID_OPTIONS")

        options = []
        for idx, opt in enumerate(raw_options):
            if isinstance(opt, dict):
                opt_text = str(opt.get("text", "")).strip()[:100]
                opt_color = str(opt.get("color") or DEFAULT_COLORS[idx % len(DEFAULT_COLORS)])
            else:
                opt_text = str(opt).strip()[:100]
                opt_color = DEFAULT_COLORS[idx % len(DEFAULT_COLORS)]
            if not opt_text:
                raise IdentityError("선택지 내용을 입력해 주세요.", 400, "INVALID_OPTIONS")
            options.append({
                "id": f"opt_{idx + 1}",
                "text": opt_text,
                "color": opt_color,
                "votes": 0,
            })

        allow_multiple = bool(payload.get("allow_multiple", False))
        show_results = bool(payload.get("show_results", False))
        now_iso = datetime.now(timezone.utc).isoformat()
        poll_id = f"poll_{uuid.uuid4().hex}"
        join_code = self._generate_join_code()

        doc_data = {
            "id": poll_id,
            "class_id": class_id,
            "created_by": actor["id"],
            "title": title,
            "description": description,
            "options": options,
            "allow_multiple": allow_multiple,
            "status": "open",
            "total_voters": 0,
            "show_results": show_results,
            "join_code": join_code,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

        self.db.collection("polls").document(poll_id).set(doc_data)

        # Audit log
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"],
            "action": "vote_poll_create",
            "target_type": "poll",
            "target_id": poll_id,
            "details": {"class_id": class_id, "title": title, "join_code": join_code},
            "created_at": now_iso,
        })

        return doc_data

    def get_poll(self, actor, class_id, poll_id=None):
        role = self._verify_class_access(actor, class_id)
        poll_doc = None
        if poll_id:
            snap = self.db.collection("polls").document(poll_id).get()
            if snap.exists and snap.to_dict().get("class_id") == class_id:
                poll_doc = snap.to_dict()
        else:
            # Fetch latest poll for this class
            snaps = (
                self.db.collection("polls")
                .where("class_id", "==", class_id)
                .order_by("created_at", direction="DESCENDING")
                .limit(1)
                .stream()
            )
            for s in snaps:
                poll_doc = s.to_dict()
                break

        if not poll_doc:
            raise IdentityError("진행 중인 투표를 찾을 수 없습니다.", 404, "POLL_NOT_FOUND")

        if role == "teacher":
            total_votes = sum(o.get("votes", 0) for o in poll_doc.get("options", []))
            return {**poll_doc, "total_votes": total_votes}

        # Student sanitized view
        show = poll_doc.get("show_results", False)
        total_votes = sum(o.get("votes", 0) for o in poll_doc.get("options", [])) if show else None
        return {
            "id": poll_doc["id"],
            "class_id": poll_doc["class_id"],
            "title": poll_doc["title"],
            "description": poll_doc["description"],
            "allow_multiple": poll_doc["allow_multiple"],
            "status": poll_doc["status"],
            "show_results": show,
            "total_voters": poll_doc["total_voters"] if show else None,
            "total_votes": total_votes,
            "options": [
                {
                    "id": o["id"],
                    "text": o["text"],
                    "color": o["color"],
                    "votes": o["votes"] if show else None,
                }
                for o in poll_doc.get("options", [])
            ],
            "created_at": poll_doc["created_at"],
            "updated_at": poll_doc["updated_at"],
        }

    def verify_code(self, class_id, code, client_ip=""):
        if not code or not str(code).strip():
            raise IdentityError("코드를 입력해주세요.", 400, "INVALID_CODE")
        code_str = str(code).strip()
        class_id = _safe_id(class_id, "학급 ID")

        rate_key = f"vote_{class_id}_{client_ip}"
        check_rate_limit(self.db, rate_key, error_message="참여 코드 입력 시도 횟수를 초과했습니다. 잠시 후 다시 시도해 주세요.")

        # Find matching open poll in class
        snaps = (
            self.db.collection("polls")
            .where("class_id", "==", class_id)
            .where("status", "==", "open")
            .order_by("created_at", direction="DESCENDING")
            .limit(5)
            .stream()
        )
        matched_poll = None
        for s in snaps:
            p = s.to_dict()
            if _timing_safe_match(code_str, p.get("join_code", "")):
                matched_poll = p
                break

        if not matched_poll:
            record_failed_attempt(self.db, rate_key)
            raise IdentityError("올바른 6자리 참여 코드가 아닙니다. 선생님 화면의 코드를 확인해주세요.", 400, "INVALID_CODE")

        clear_failed_attempts(self.db, rate_key)

        # Return sanitized student poll
        show = matched_poll.get("show_results", False)
        total_votes = sum(o.get("votes", 0) for o in matched_poll.get("options", [])) if show else None
        sanitized = {
            "id": matched_poll["id"],
            "class_id": matched_poll["class_id"],
            "title": matched_poll["title"],
            "description": matched_poll["description"],
            "allow_multiple": matched_poll["allow_multiple"],
            "status": matched_poll["status"],
            "show_results": show,
            "total_voters": matched_poll["total_voters"] if show else None,
            "total_votes": total_votes,
            "options": [
                {
                    "id": o["id"],
                    "text": o["text"],
                    "color": o["color"],
                    "votes": o["votes"] if show else None,
                }
                for o in matched_poll.get("options", [])
            ],
        }
        return {"success": True, "poll": sanitized}

    def submit_vote(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        poll_id = _safe_id(payload.get("poll_id"), "투표 ID")
        join_code = str(payload.get("join_code", "")).strip()
        token = str(payload.get("token", "")).strip()
        selected_option_ids = payload.get("selected_option_ids")

        # Allow anonymous voting if join_code is provided and valid
        is_anon = (not actor) or (isinstance(actor, dict) and (actor.get("role") == "anonymous" or str(actor.get("id", "")).startswith("anon_")))
        if is_anon:
            if not join_code:
                raise IdentityError("비로그인 투표에는 6자리 참여 코드가 필요합니다.", 400, "JOIN_CODE_REQUIRED")
            class_doc = self.db.collection("classes").document(class_id).get()
            if not class_doc.exists or not (class_doc.to_dict() or {}).get("active"):
                raise IdentityError("활성 학급을 찾을 수 없습니다.", 404, "CLASS_NOT_FOUND")
        else:
            self._verify_class_access(actor, class_id, action="read")

        if not token or len(token) < 5:
            raise IdentityError("유효한 익명 투표 토큰이 필요합니다.", 400, "INVALID_TOKEN")

        if not isinstance(selected_option_ids, list) or len(selected_option_ids) == 0:
            raise IdentityError("최소 1개 이상의 항목을 선택해주세요.", 400, "INVALID_SELECTION")

        if len(set(selected_option_ids)) != len(selected_option_ids):
            raise IdentityError("중복된 항목이 선택되었습니다.", 400, "INVALID_SELECTION")

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        hash_doc_id = f"{poll_id}__{token_hash}"
        hash_ref = self.db.collection("pollVoterHashes").document(hash_doc_id)
        poll_ref = self.db.collection("polls").document(poll_id)

        from google.cloud.firestore import transactional

        @transactional
        def _execute_vote(transaction):
            poll_snap = poll_ref.get(transaction=transaction)
            if not poll_snap.exists:
                raise IdentityError("투표를 찾을 수 없습니다.", 404, "POLL_NOT_FOUND")
            poll_data = poll_snap.to_dict()

            if poll_data.get("class_id") != class_id:
                raise IdentityError("해당 학급의 투표가 아닙니다.", 404, "POLL_NOT_FOUND")

            if poll_data.get("status") != "open":
                raise IdentityError("현재 투표가 마감되었습니다.", 400, "POLL_CLOSED")

            if not _timing_safe_match(join_code, poll_data.get("join_code", "")):
                raise IdentityError("올바른 6자리 참여 코드가 필요합니다.", 400, "INVALID_CODE")

            if not poll_data.get("allow_multiple", False) and len(selected_option_ids) > 1:
                raise IdentityError("단일 선택 투표입니다. 1개만 선택해주세요.", 400, "MULTIPLE_NOT_ALLOWED")

            # Check voter hash existence
            hash_snap = hash_ref.get(transaction=transaction)
            if hash_snap.exists:
                raise IdentityError("이미 이 기기에서 투표를 완료하셨습니다.", 409, "ALREADY_VOTED")

            # Validate options and increment votes
            options = poll_data.get("options", [])
            opt_map = {o["id"]: o for o in options}
            for oid in selected_option_ids:
                if oid not in opt_map:
                    raise IdentityError("선택한 항목을 찾을 수 없습니다.", 400, "OPTION_NOT_FOUND")
                opt_map[oid]["votes"] = opt_map[oid].get("votes", 0) + 1

            now_iso = datetime.now(timezone.utc).isoformat()
            new_total = poll_data.get("total_voters", 0) + 1

            transaction.update(poll_ref, {
                "options": options,
                "total_voters": new_total,
                "updated_at": now_iso,
            })

            transaction.set(hash_ref, {
                "poll_id": poll_id,
                "token_hash": token_hash,
                "class_id": class_id,
                "created_at": now_iso,
            })

        transaction = self.db.transaction()
        _execute_vote(transaction)

        return {"success": True, "message": "익명 투표가 성공적으로 완료되었습니다!"}

    def refresh_code(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")
        poll_id = _safe_id(payload.get("poll_id"), "투표 ID")

        poll_ref = self.db.collection("polls").document(poll_id)
        snap = poll_ref.get()
        if not snap.exists or snap.to_dict().get("class_id") != class_id:
            raise IdentityError("투표를 찾을 수 없습니다.", 404, "POLL_NOT_FOUND")

        new_code = self._generate_join_code()
        now_iso = datetime.now(timezone.utc).isoformat()
        poll_ref.update({"join_code": new_code, "updated_at": now_iso})

        return {"success": True, "join_code": new_code}

    def close_poll(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")
        poll_id = _safe_id(payload.get("poll_id"), "투표 ID")

        poll_ref = self.db.collection("polls").document(poll_id)
        snap = poll_ref.get()
        if not snap.exists or snap.to_dict().get("class_id") != class_id:
            raise IdentityError("투표를 찾을 수 없습니다.", 404, "POLL_NOT_FOUND")

        now_iso = datetime.now(timezone.utc).isoformat()
        poll_ref.update({"status": "closed", "updated_at": now_iso})
        return {"success": True, "status": "closed"}

    def reopen_poll(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")
        poll_id = _safe_id(payload.get("poll_id"), "투표 ID")

        poll_ref = self.db.collection("polls").document(poll_id)
        snap = poll_ref.get()
        if not snap.exists or snap.to_dict().get("class_id") != class_id:
            raise IdentityError("투표를 찾을 수 없습니다.", 404, "POLL_NOT_FOUND")

        now_iso = datetime.now(timezone.utc).isoformat()
        poll_ref.update({"status": "open", "updated_at": now_iso})
        return {"success": True, "status": "open"}

    def reset_votes(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")
        poll_id = _safe_id(payload.get("poll_id"), "투표 ID")

        poll_ref = self.db.collection("polls").document(poll_id)
        snap = poll_ref.get()
        if not snap.exists or snap.to_dict().get("class_id") != class_id:
            raise IdentityError("투표를 찾을 수 없습니다.", 404, "POLL_NOT_FOUND")

        data = snap.to_dict()
        options = data.get("options", [])
        for o in options:
            o["votes"] = 0

        now_iso = datetime.now(timezone.utc).isoformat()
        poll_ref.update({
            "options": options,
            "total_voters": 0,
            "updated_at": now_iso,
        })

        # Delete all voter hashes for this poll
        hashes = self.db.collection("pollVoterHashes").where("poll_id", "==", poll_id).stream()
        batch = self.db.batch()
        count = 0
        for h in hashes:
            batch.delete(h.reference)
            count += 1
            if count >= 400:
                batch.commit()
                batch = self.db.batch()
                count = 0
        if count > 0:
            batch.commit()

        return {"success": True, "message": "투표가 초기화되었습니다."}

    def adjust_vote(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")
        poll_id = _safe_id(payload.get("poll_id"), "투표 ID")
        option_id = str(payload.get("option_id", "")).strip()
        delta = int(payload.get("delta", 0))

        if delta < -100 or delta > 100 or delta == 0:
            raise IdentityError("조정 값은 -100에서 +100 사이여야 합니다.", 400, "INVALID_DELTA")

        poll_ref = self.db.collection("polls").document(poll_id)
        snap = poll_ref.get()
        if not snap.exists or snap.to_dict().get("class_id") != class_id:
            raise IdentityError("투표를 찾을 수 없습니다.", 404, "POLL_NOT_FOUND")

        data = snap.to_dict()
        options = data.get("options", [])
        matched = False
        for o in options:
            if o["id"] == option_id:
                o["votes"] = max(0, o.get("votes", 0) + delta)
                matched = True
                break
        if not matched:
            raise IdentityError("선택지를 찾을 수 없습니다.", 404, "OPTION_NOT_FOUND")

        new_total = max(0, data.get("total_voters", 0) + delta)
        now_iso = datetime.now(timezone.utc).isoformat()
        poll_ref.update({
            "options": options,
            "total_voters": new_total,
            "updated_at": now_iso,
        })
        return {"success": True, "options": options, "total_voters": new_total}

    def toggle_show_results(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")
        poll_id = _safe_id(payload.get("poll_id"), "투표 ID")
        show = bool(payload.get("show_results", False))

        poll_ref = self.db.collection("polls").document(poll_id)
        snap = poll_ref.get()
        if not snap.exists or snap.to_dict().get("class_id") != class_id:
            raise IdentityError("투표를 찾을 수 없습니다.", 404, "POLL_NOT_FOUND")

        now_iso = datetime.now(timezone.utc).isoformat()
        poll_ref.update({"show_results": show, "updated_at": now_iso})
        return {"success": True, "show_results": show}

    def roulette_spin(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")
        poll_id = _safe_id(payload.get("poll_id"), "투표 ID")

        poll_ref = self.db.collection("polls").document(poll_id)
        snap = poll_ref.get()
        if not snap.exists or snap.to_dict().get("class_id") != class_id:
            raise IdentityError("투표를 찾을 수 없습니다.", 404, "POLL_NOT_FOUND")

        data = snap.to_dict()
        options = data.get("options", [])
        if len(options) < 2:
            raise IdentityError("룰렛을 돌리기 위한 선택지가 부족합니다.", 400, "INSUFFICIENT_OPTIONS")

        candidate_ids = payload.get("candidate_ids")
        if isinstance(candidate_ids, list) and len(candidate_ids) >= 2:
            eligible = [o for o in options if o["id"] in candidate_ids]
            if len(eligible) < 2:
                eligible = options
        else:
            eligible = options

        if getattr(self.settings, "mode", None) == "emulator" and payload.get("_test_seed") is True and payload.get("seed"):
            seed = str(payload.get("seed"))
        else:
            seed = secrets.token_hex(16)
        rng = random.Random(seed)
        winner = rng.choice(eligible)

        result = {
            "success": True,
            "winner": winner,
            "seed": seed,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        return result

    # --------------------------------------------------------------------------
    # Retention Policy & Purge (Data Governance)
    # --------------------------------------------------------------------------
    def get_retention_policy(self, actor, class_id):
        self._verify_class_access(actor, class_id)
        snap = self.db.collection("pollRetentionPolicies").document(class_id).get()
        if snap.exists:
            return snap.to_dict()
        return {
            "class_id": class_id,
            "status": "unconfigured",
            "period": "manual_only",
            "reason": "",
            "auto_delete_enabled": False,
            "updated_at": None,
            "last_auto_purge_at": None,
            "last_auto_purge_count": 0,
            "purpose": "기기당 1회 중복 투표 방지를 위해 브라우저 토큰의 단방향 SHA-256 해시값만 저장합니다.",
        }

    def save_retention_policy(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")

        period = str(payload.get("period", "")).strip()
        allowed_periods = ["manual_only", "session_end", "1_day", "7_days", "semester"]
        if period not in allowed_periods:
            raise IdentityError("유효한 보존 기간 옵션을 선택해주세요.", 400, "INVALID_PERIOD")

        reason = str(payload.get("reason", "")).strip()[:500]
        auto_delete_enabled = bool(payload.get("auto_delete_enabled", False))
        now_iso = datetime.now(timezone.utc).isoformat()

        policy_data = {
            "class_id": class_id,
            "teacher_id": actor["id"],
            "status": "configured",
            "period": period,
            "reason": reason,
            "auto_delete_enabled": auto_delete_enabled,
            "updated_at": now_iso,
            "last_auto_purge_at": None,
            "last_auto_purge_count": 0,
            "purpose": "기기당 1회 중복 투표 방지를 위해 브라우저 토큰의 단방향 SHA-256 해시값만 저장합니다.",
        }
        self.db.collection("pollRetentionPolicies").document(class_id).set(policy_data)

        if auto_delete_enabled:
            self.run_auto_purge(actor, class_id)

        return {
            "success": True,
            "message": "데이터 보유 정책이 성공적으로 설정·확정되었습니다.",
            "policy": policy_data,
        }

    def clear_voter_hashes(self, actor, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")

        policy = self.get_retention_policy(actor, class_id)
        if policy.get("status") != "configured":
            raise IdentityError(
                "보유 정책 미설정: 먼저 데이터 보유 정책을 입력·확정한 후 토큰 해시를 정리할 수 있습니다.",
                400,
                "RETENTION_POLICY_REQUIRED"
            )

        poll_id = payload.get("poll_id")
        q = self.db.collection("pollVoterHashes").where("class_id", "==", class_id)
        if poll_id:
            q = q.where("poll_id", "==", str(poll_id).strip())

        hashes = list(q.stream())
        batch = self.db.batch()
        deleted = 0
        for h in hashes:
            batch.delete(h.reference)
            deleted += 1
            if deleted % 400 == 0:
                batch.commit()
                batch = self.db.batch()
        if deleted % 400 != 0:
            batch.commit()

        return {
            "success": True,
            "purged_count": deleted,
            "message": "중복 투표 방지용 토큰 해시가 안전하게 삭제되었습니다. 투표 집계 결과는 온전히 보존됩니다.",
        }

    def run_auto_purge(self, actor, class_id):
        class_id = _safe_id(class_id, "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="vote")
        policy = self.get_retention_policy(actor, class_id)
        if not policy.get("auto_delete_enabled"):
            return {"purged": 0, "message": "자동 삭제가 비활성화되어 있습니다."}

        period = policy.get("period", "manual_only")
        now = datetime.now(timezone.utc)
        cutoff_iso = None

        if period == "1_day":
            cutoff_iso = datetime.fromtimestamp(now.timestamp() - 86400, timezone.utc).isoformat()
        elif period == "7_days":
            cutoff_iso = datetime.fromtimestamp(now.timestamp() - 7 * 86400, timezone.utc).isoformat()
        elif period == "session_end":
            cutoff_iso = datetime.fromtimestamp(now.timestamp() - 3600, timezone.utc).isoformat()
        elif period == "semester":
            # 대한민국 학기 기준: 1학기(3.1~8.31), 2학기(9.1~다음해 2.28)
            month = now.month
            year = now.year
            if 3 <= month <= 8:
                cutoff_iso = datetime(year, 3, 1, tzinfo=timezone.utc).isoformat()
            else:
                cutoff_iso = datetime(year if month >= 9 else year - 1, 9, 1, tzinfo=timezone.utc).isoformat()

        if not cutoff_iso:
            return {"purged": 0}

        hashes = (
            self.db.collection("pollVoterHashes")
            .where("class_id", "==", class_id)
            .where("created_at", "<", cutoff_iso)
            .stream()
        )
        batch = self.db.batch()
        purged = 0
        for h in hashes:
            batch.delete(h.reference)
            purged += 1
            if purged % 400 == 0:
                batch.commit()
                batch = self.db.batch()
        if purged % 400 != 0:
            batch.commit()

        if purged > 0:
            self.db.collection("pollRetentionPolicies").document(class_id).update({
                "last_auto_purge_at": now.isoformat(),
                "last_auto_purge_count": purged,
            })

        return {"purged": purged, "timestamp": now.isoformat()}

    def server_info(self, actor, class_id):
        self._verify_class_access(actor, class_id, required_role="teacher", action="read")
        latest = self.get_poll(actor, class_id)
        return {
            "join_code": latest.get("join_code"),
            "poll_id": latest.get("id"),
            "status": latest.get("status"),
            "show_results": latest.get("show_results"),
        }
