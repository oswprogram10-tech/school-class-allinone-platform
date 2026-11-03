"""Classroom positive-behaviour point store (B11).

The store is intentionally separate from grades, assignments and mandatory
learning support. Students can only see their own balance, ledger and requests;
there is no public ranking, no negative point adjustment and no cash-linked
benefit.

All writes go through short Firestore transactions so concurrent requests cannot
overspend a balance or exceed a reward limit. Ledger rows are append-only.
"""
from datetime import datetime, timezone
import uuid

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text

SETTINGS = "classPointSettings"
BEHAVIORS = "classPointBehaviors"
REWARDS = "classPointRewards"
ACCOUNTS = "classPointAccounts"
ENTRIES = "classPointEntries"
REQUESTS = "classPointRequests"

MAX_BEHAVIORS = 20
MAX_REWARDS = 50
MAX_AWARD_STUDENTS = 60
MAX_LEDGER_ROWS = 100
MAX_PENDING_REQUESTS = 20
BEHAVIOR_LABEL_LIMIT = 40
BEHAVIOR_POINTS_MIN = 1
BEHAVIOR_POINTS_MAX = 5
REWARD_TITLE_LIMIT = 60
REWARD_DESCRIPTION_LIMIT = 300
REWARD_COST_MIN = 1
REWARD_COST_MAX = 100
REWARD_PER_STUDENT_MAX = 20
REWARD_STOCK_MAX = 999
NOTICE_LIMIT = 500
NOTE_LIMIT = 100
REASON_LIMIT = 200

ENTRY_LABELS = {
    "award": "적립",
    "request_hold": "교환 신청 보류",
    "request_refund": "교환 신청 환급",
    "redemption": "교환 확정",
    "reversal": "적립 정정",
}
REQUEST_LABELS = {
    "pending": "교사 확인 대기",
    "approved": "교환 완료",
    "rejected": "반려·환급",
    "cancelled": "학생 취소·환급",
}


def _now():
    return datetime.now(timezone.utc)


def _int(value, label, minimum, maximum):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise IdentityError(f"{label}을(를) 숫자로 입력해 주세요.", 400, "INVALID_REQUEST")
    if isinstance(value, bool) or not (minimum <= number <= maximum):
        raise IdentityError(f"{label} 범위를 확인해 주세요.", 400, "INVALID_REQUEST")
    return number


def _optional_int(value, label, minimum, maximum):
    if value in (None, ""):
        return None
    return _int(value, label, minimum, maximum)


def _request_id(value):
    value = _safe_id(value, "요청 ID")
    if len(value) < 8:
        raise IdentityError("요청 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


class ClassPointStoreService:
    """Teacher-managed positive point ledger and classroom reward requests."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

    # -- guards ---------------------------------------------------------------

    def _teacher_uid(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        profile = self.db.collection("teachers").document(actor["id"]).get()
        if not profile.exists:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return (profile.to_dict() or {}).get("uid") or actor["id"]

    def _teacher_class(self, actor, class_id, action="read"):
        class_id = _safe_id(class_id, "학급")
        uid = self._teacher_uid(actor)
        room = self.identity.authorize_teacher_class(uid, class_id, action=action, roster=True)
        return class_id, room or {}

    def _owner_class(self, actor, class_id):
        """Class-scoped cleanup is limited to the owner, never a co-teacher."""
        class_id, room = self._teacher_class(actor, class_id, "assign")
        if room.get("owner_id") != actor["id"]:
            raise IdentityError("학급 담당 교사만 기록을 정리할 수 있습니다.",
                                403, "ROSTER_OWNER_REQUIRED")
        return class_id, room

    def _student_class(self, actor, class_id):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        class_id = _safe_id(class_id, "학급")
        self.identity.authorize_student_class(actor["id"], class_id)
        return class_id

    def _class_name(self, class_id):
        snap = self.db.collection("classes").document(class_id).get()
        return (snap.to_dict() or {}).get("name", "") if snap.exists else ""

    def _roster(self, class_id):
        members = []
        for snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            data = snap.to_dict() or {}
            if data.get("active") is not True:
                continue
            student_id = data.get("student_id")
            if not isinstance(student_id, str) or not student_id:
                continue
            student_snap = self.db.collection("students").document(student_id).get()
            student = student_snap.to_dict() if student_snap.exists else {}
            if (student or {}).get("active") is not True:
                continue
            members.append({"student_id": student_id, "name": student.get("name", "학생"),
                            "number": data.get("number", "")})

        def order(item):
            try:
                return (0, int(item["number"]), item["name"])
            except (TypeError, ValueError):
                return (1, 0, item["name"])

        members.sort(key=order)
        return members

    def _member_ok(self, class_id, student_id, tx=None):
        ref = self.db.collection("classMemberships").document(f"{class_id}__{student_id}")
        snap = ref.get(transaction=tx) if tx is not None else ref.get()
        return snap.exists and (snap.to_dict() or {}).get("active") is True

    def _audit(self, actor_id, action, target_type, target_id, details=None):
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "created_at": _now(),
        })

    # -- views ----------------------------------------------------------------

    def _settings_view(self, class_id, data=None):
        data = data or {}
        return {
            "class_id": class_id,
            "enabled": data.get("enabled") is True,
            "notice": data.get("notice") or "",
            "updated_at": _iso(data.get("updated_at")),
        }

    def _behavior_view(self, data):
        data = data or {}
        return {
            "id": data.get("id"),
            "label": data.get("label") or "",
            "points": int(data.get("points") or 0),
            "active": data.get("active") is not False,
            "created_at": _iso(data.get("created_at")),
        }

    def _reward_view(self, data, account=None):
        data = data or {}
        stock = data.get("stock")
        stock_used = int(data.get("stock_used") or 0)
        reward = {
            "id": data.get("id"),
            "title": data.get("title") or "",
            "description": data.get("description") or "",
            "cost": int(data.get("cost") or 0),
            "per_student_limit": data.get("per_student_limit"),
            "stock": stock,
            "stock_used": stock_used,
            "stock_remaining": (max(0, int(stock) - stock_used) if stock is not None else None),
            "active": data.get("active") is not False,
            "created_at": _iso(data.get("created_at")),
        }
        if account is not None:
            counts = account.get("reward_counts") or {}
            reward["used_count"] = int(counts.get(data.get("id")) or 0)
        return reward

    def _account_view(self, class_id, student_id, account=None, member=None):
        account = account or {}
        member = member or {}
        return {
            "class_id": class_id,
            "student_id": student_id,
            "name": member.get("name", "학생"),
            "number": member.get("number", ""),
            "balance": int(account.get("balance") or 0),
            "held": int(account.get("held") or 0),
            "total_awarded": int(account.get("total_awarded") or 0),
            "total_spent": int(account.get("total_spent") or 0),
            "total_reversed": int(account.get("total_reversed") or 0),
            "revision": int(account.get("revision") or 0),
            "updated_at": _iso(account.get("updated_at")),
        }

    def _entry_view(self, data):
        data = data or {}
        kind = data.get("kind") or ""
        return {
            "id": data.get("id"),
            "class_id": data.get("class_id"),
            "student_id": data.get("student_id"),
            "kind": kind,
            "kind_label": ENTRY_LABELS.get(kind, kind),
            "points": int(data.get("points") or 0),
            "cost": int(data.get("cost") or 0),
            "balance_after": int(data.get("balance_after") or 0),
            "held_after": int(data.get("held_after") or 0),
            "behavior_id": data.get("behavior_id"),
            "behavior_label": data.get("behavior_label") or "",
            "reward_id": data.get("reward_id"),
            "reward_title": data.get("reward_title") or "",
            "request_id": data.get("request_id"),
            "reason": data.get("reason") or "",
            "actor_id": data.get("actor_id"),
            "actor_role": data.get("actor_role"),
            "reversed": data.get("reversed") is True,
            "reverses_entry_id": data.get("reverses_entry_id"),
            "created_at": _iso(data.get("created_at")),
        }

    def _request_view(self, data, members=None):
        data = data or {}
        members = members or {}
        status = data.get("status") or "pending"
        student_id = data.get("student_id")
        member = members.get(student_id, {})
        return {
            "id": data.get("id"),
            "class_id": data.get("class_id"),
            "student_id": student_id,
            "student_name": member.get("name", "학생"),
            "student_number": member.get("number", ""),
            "reward_id": data.get("reward_id"),
            "reward_title": data.get("reward_title") or "",
            "cost": int(data.get("cost") or 0),
            "status": status,
            "status_label": REQUEST_LABELS.get(status, status),
            "requested_at": _iso(data.get("requested_at")),
            "decided_at": _iso(data.get("decided_at")),
            "decided_by": data.get("decided_by"),
            "note": data.get("note") or "",
        }

    # -- reads ----------------------------------------------------------------

    def _account_doc(self, class_id, student_id):
        return self.db.collection(ACCOUNTS).document(f"{class_id}__{student_id}")

    def _recent_entries(self, class_id, student_id=None, before=None, limit=MAX_LEDGER_ROWS):
        query = self.db.collection(ENTRIES).where("class_id", "==", class_id)
        if student_id:
            query = query.where("student_id", "==", student_id)
        if before is not None:
            query = query.where("created_at", "<", before)
        query = query.order_by("created_at", direction="DESCENDING").limit(max(1, min(int(limit), MAX_LEDGER_ROWS)))
        return [self._entry_view(snap.to_dict() or {}) for snap in query.stream()]

    def _recent_requests(self, class_id, student_id=None, limit=MAX_PENDING_REQUESTS,
                         status=None, tx=None):
        query = self.db.collection(REQUESTS).where("class_id", "==", class_id)
        if student_id:
            query = query.where("student_id", "==", student_id)
        if status:
            query = query.where("status", "==", status)
        query = query.order_by("requested_at", direction="DESCENDING").limit(
            max(1, min(int(limit), MAX_PENDING_REQUESTS)))
        snaps = query.get(transaction=tx) if tx is not None else query.stream()
        return [snap.to_dict() or {} for snap in snaps]

    def _read_settings(self, class_id):
        snap = self.db.collection(SETTINGS).document(class_id).get()
        return self._settings_view(class_id, snap.to_dict() if snap.exists else None)

    def _read_behaviors(self, class_id):
        rows = []
        for snap in self.db.collection(BEHAVIORS).where("class_id", "==", class_id).stream():
            rows.append(self._behavior_view(snap.to_dict() or {}))
        rows.sort(key=lambda row: (str(row.get("created_at") or ""), row.get("label") or ""))
        return rows

    def _read_rewards(self, class_id):
        rows = []
        for snap in self.db.collection(REWARDS).where("class_id", "==", class_id).stream():
            rows.append(self._reward_view(snap.to_dict() or {}))
        rows.sort(key=lambda row: (not row.get("active"), str(row.get("created_at") or "")))
        return rows

    def get_state(self, actor, class_id):
        if not isinstance(actor, dict) or not actor.get("role"):
            raise IdentityError("인증 정보가 필요합니다.", 401, "UNAUTHORIZED")
        class_id = _safe_id(class_id, "학급")
        if actor.get("role") == "teacher":
            class_id, room = self._teacher_class(actor, class_id, "read")
            members = self._roster(class_id)
            member_map = {row["student_id"]: row for row in members}
            accounts = []
            for member in members:
                snap = self._account_doc(class_id, member["student_id"]).get()
                accounts.append(self._account_view(
                    class_id, member["student_id"],
                    snap.to_dict() if snap.exists else {}, member))
            settings = self._read_settings(class_id)
            member_map = {row["student_id"]: row for row in members}
            recent = self._recent_requests(class_id, limit=MAX_PENDING_REQUESTS)
            seen = {row.get("id") for row in recent}
            pending = [row for row in self._recent_requests(
                class_id, limit=MAX_PENDING_REQUESTS, status="pending")
                if row.get("id") not in seen]
            requests = [self._request_view(row, member_map) for row in pending + recent]
            return {
                "role": "teacher",
                "class_id": class_id,
                "class_name": self._class_name(class_id) or room.get("name", ""),
                "settings": settings,
                "behaviors": self._read_behaviors(class_id),
                "rewards": self._read_rewards(class_id),
                "accounts": accounts,
                "requests": requests,
                "entries": self._recent_entries(class_id, limit=20),
                "server_now": _iso(_now()),
                "limits": {
                    "max_behaviors": MAX_BEHAVIORS,
                    "max_rewards": MAX_REWARDS,
                    "max_award_students": MAX_AWARD_STUDENTS,
                    "max_ledger_rows": MAX_LEDGER_ROWS,
                },
            }

        if actor.get("role") == "student":
            student_id = actor["id"]
            class_id = self._student_class(actor, class_id)
            settings = self._read_settings(class_id)
            account_snap = self._account_doc(class_id, student_id).get()
            account = account_snap.to_dict() if account_snap.exists else {}
            rewards = []
            if settings["enabled"]:
                for reward in self._read_rewards(class_id):
                    rewards.append(self._reward_view(reward, account))
                rewards = [row for row in rewards if row["active"]]
            requests = [self._request_view(row, {student_id: {"name": actor.get("name", ""), "number": ""}})
                        for row in self._recent_requests(class_id, student_id=student_id)]
            return {
                "role": "student",
                "class_id": class_id,
                "class_name": self._class_name(class_id),
                "settings": settings,
                "account": self._account_view(class_id, student_id, account, {"name": actor.get("name", "")}),
                "rewards": rewards,
                "requests": requests,
                "entries": self._recent_entries(class_id, student_id=student_id, limit=20),
                "server_now": _iso(_now()),
            }

        raise IdentityError("권한이 없습니다.", 403, "AUTH_REQUIRED")

    def get_ledger(self, actor, class_id, student_id=None, before=None, limit=MAX_LEDGER_ROWS):
        if not isinstance(actor, dict) or not actor.get("role"):
            raise IdentityError("인증 정보가 필요합니다.", 401, "UNAUTHORIZED")
        class_id = _safe_id(class_id, "학급")
        if actor.get("role") == "teacher":
            class_id, _ = self._teacher_class(actor, class_id, "read")
            if student_id:
                student_id = _safe_id(student_id, "학생 ID")
                if not self._member_ok(class_id, student_id):
                    raise IdentityError("현재 학급 학생이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        elif actor.get("role") == "student":
            class_id = self._student_class(actor, class_id)
            if student_id and student_id != actor["id"]:
                raise IdentityError("다른 학생의 포인트 기록은 열람할 수 없습니다.", 403, "POINT_ACCESS_DENIED")
            student_id = actor["id"]
        else:
            raise IdentityError("권한이 없습니다.", 403, "AUTH_REQUIRED")

        before_dt = None
        if before:
            try:
                before_dt = datetime.fromisoformat(str(before).replace("Z", "+00:00"))
            except ValueError:
                raise IdentityError("조회 기준 시각을 확인해 주세요.", 400, "INVALID_REQUEST")
            if before_dt.tzinfo is None:
                raise IdentityError("조회 기준 시각에는 시간대를 포함해 주세요.", 400, "INVALID_REQUEST")
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            limit = MAX_LEDGER_ROWS
        rows = self._recent_entries(class_id, student_id, before_dt, limit)
        return {"class_id": class_id, "student_id": student_id, "entries": rows}

    def reset_student_records(self, actor, payload):
        """Delete per-student accounts, ledger rows and requests for one class.

        Teacher-defined settings, behaviours and rewards are kept so the class
        can keep using the store next term. This is an explicit owner action;
        archiving a class never deletes the store by itself.
        """
        class_id, _ = self._owner_class(actor, payload.get("class_id"))
        if payload.get("confirmed") is not True:
            raise IdentityError("정리할 학생 기록 범위를 확인해 주세요.",
                                400, "CONFIRMATION_REQUIRED")
        counts = {
            "accounts": self._delete_class_rows(ACCOUNTS, class_id),
            "entries": self._delete_class_rows(ENTRIES, class_id),
            "requests": self._delete_class_rows(REQUESTS, class_id),
        }
        self._audit(actor["id"], "class_point_records_reset", "class", class_id, {
            "counts": counts,
            "kept": ["settings", "behaviors", "rewards"],
        })
        return {
            "status": "deleted",
            "class_id": class_id,
            "counts": counts,
            "kept": ["settings", "behaviors", "rewards"],
            "message": ("학생 포인트 계정·원장·교환 신청을 삭제했습니다. "
                        "행동 목록·보상·상점 설정은 유지됩니다."),
        }

    def _delete_class_rows(self, collection, class_id):
        refs = [snap.reference for snap in
                self.db.collection(collection).where("class_id", "==", class_id).stream()]
        for offset in range(0, len(refs), 400):
            batch = self.db.batch()
            for ref in refs[offset:offset + 400]:
                batch.delete(ref)
            batch.commit()
        return len(refs)

    # -- settings and catalogue ----------------------------------------------

    def save_settings(self, actor, payload):
        class_id, _ = self._teacher_class(actor, payload.get("class_id"), "assign")
        enabled = payload.get("enabled") is True
        notice = _text(payload.get("notice", ""), "학생 안내문", NOTICE_LIMIT, required=False)
        now = _now()
        self.db.collection(SETTINGS).document(class_id).set({
            "id": class_id,
            "class_id": class_id,
            "enabled": enabled,
            "notice": notice,
            "updated_by": actor["id"],
            "updated_at": now,
        })
        self._audit(actor["id"], "class_point_settings_saved", "class", class_id,
                    {"enabled": enabled})
        return {"status": "saved", "settings": self._settings_view(class_id, {
            "enabled": enabled, "notice": notice, "updated_at": now})}

    def save_behavior(self, actor, payload):
        class_id, _ = self._teacher_class(actor, payload.get("class_id"), "assign")
        behavior_id = payload.get("id")
        behavior_id = _safe_id(behavior_id, "행동 ID") if behavior_id else uuid.uuid4().hex
        label = _text(payload.get("label"), "긍정 행동 이름", BEHAVIOR_LABEL_LIMIT)
        points = _int(payload.get("points"), "적립 점수", BEHAVIOR_POINTS_MIN, BEHAVIOR_POINTS_MAX)
        active = payload.get("active") is not False
        ref = self.db.collection(BEHAVIORS).document(behavior_id)
        existing = ref.get()
        data = existing.to_dict() if existing.exists else {}
        if existing.exists and data.get("class_id") != class_id:
            raise IdentityError("이 학급의 긍정 행동이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        if not existing.exists and len(self._read_behaviors(class_id)) >= MAX_BEHAVIORS:
            raise IdentityError(f"긍정 행동은 학급당 {MAX_BEHAVIORS}개까지 만들 수 있습니다.",
                                400, "STORE_LIMIT_REACHED")
        now = _now()
        row = {
            "id": behavior_id,
            "class_id": class_id,
            "label": label,
            "points": points,
            "active": active,
            "created_by": data.get("created_by") or actor["id"],
            "created_at": data.get("created_at") or now,
            "updated_at": now,
        }
        ref.set(row)
        self._audit(actor["id"], "class_point_behavior_saved", "class", class_id,
                    {"behavior_id": behavior_id, "points": points, "active": active})
        return {"status": "saved", "behavior": self._behavior_view(row)}

    def save_reward(self, actor, payload):
        class_id, _ = self._teacher_class(actor, payload.get("class_id"), "assign")
        reward_id = payload.get("id")
        reward_id = _safe_id(reward_id, "보상 ID") if reward_id else uuid.uuid4().hex
        title = _text(payload.get("title"), "보상 이름", REWARD_TITLE_LIMIT)
        description = _text(payload.get("description", ""), "보상 설명",
                            REWARD_DESCRIPTION_LIMIT, required=False)
        cost = _int(payload.get("cost"), "교환 비용", REWARD_COST_MIN, REWARD_COST_MAX)
        limit = _optional_int(payload.get("per_student_limit"), "1인 한도",
                              1, REWARD_PER_STUDENT_MAX)
        stock = _optional_int(payload.get("stock"), "학급 재고", 0, REWARD_STOCK_MAX)
        active = payload.get("active") is not False
        ref = self.db.collection(REWARDS).document(reward_id)
        existing = ref.get()
        data = existing.to_dict() if existing.exists else {}
        if existing.exists and data.get("class_id") != class_id:
            raise IdentityError("이 학급의 보상이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        if not existing.exists and len(self._read_rewards(class_id)) >= MAX_REWARDS:
            raise IdentityError(f"보상은 학급당 {MAX_REWARDS}개까지 만들 수 있습니다.",
                                400, "STORE_LIMIT_REACHED")
        stock_used = int(data.get("stock_used") or 0)
        if stock is not None and stock < stock_used:
            raise IdentityError("학급 재고를 이미 신청된 수보다 작게 줄일 수 없습니다.",
                                400, "STORE_LIMIT_REACHED")
        now = _now()
        row = {
            "id": reward_id,
            "class_id": class_id,
            "title": title,
            "description": description,
            "cost": cost,
            "per_student_limit": limit,
            "stock": stock,
            "active": active,
            "created_by": data.get("created_by") or actor["id"],
            "created_at": data.get("created_at") or now,
            "updated_at": now,
        }
        if existing.exists:
            # Keep concurrent stock reservations intact; only configuration
            # fields are overwritten here.
            ref.set(row, merge=True)
        else:
            row["stock_used"] = 0
            ref.set(row)
        self._audit(actor["id"], "class_point_reward_saved", "class", class_id,
                    {"reward_id": reward_id, "cost": cost, "active": active,
                     "stock": stock})
        return {"status": "saved", "reward": self._reward_view(
            dict(row, stock_used=stock_used))}

    # -- awards ---------------------------------------------------------------

    def award(self, actor, payload):
        class_id, _ = self._teacher_class(actor, payload.get("class_id"), "assign")
        settings = self._read_settings(class_id)
        if not settings["enabled"]:
            raise IdentityError("상점을 먼저 사용하도록 설정해 주세요.", 400, "STORE_DISABLED")
        behavior_id = _safe_id(payload.get("behavior_id"), "긍정 행동")
        request_id = _request_id(payload.get("request_id"))

        raw_ids = payload.get("student_ids")
        if not isinstance(raw_ids, list) or not raw_ids:
            raise IdentityError("포인트를 적립할 학생을 선택해 주세요.", 400, "INVALID_REQUEST")
        student_ids = []
        for raw in raw_ids:
            sid = _safe_id(raw, "학생 ID")
            if sid not in student_ids:
                student_ids.append(sid)
        if len(student_ids) > MAX_AWARD_STUDENTS:
            raise IdentityError(f"한 번에 {MAX_AWARD_STUDENTS}명까지 적립할 수 있습니다.",
                                400, "STORE_LIMIT_REACHED")
        for sid in student_ids:
            if not self._member_ok(class_id, sid):
                raise IdentityError("현재 학급 학생이 아닙니다.", 403, "CLASS_ACCESS_DENIED")

        note = _text(payload.get("note", ""), "적립 메모", NOTE_LIMIT, required=False)
        entry_prefix = f"award_{actor['id']}_{request_id}"
        now = _now()
        transaction = self.db.transaction()
        result = {"duplicate": False, "entries": [], "accounts": [], "points": 0}

        @self.identity._transactional
        def run(tx):
            first_ref = self.db.collection(ENTRIES).document(entry_prefix + "_0")
            first_snap = first_ref.get(transaction=tx)
            if first_snap.exists:
                result["duplicate"] = True
                for index in range(len(student_ids)):
                    snap = self.db.collection(ENTRIES).document(entry_prefix + f"_{index}").get(
                        transaction=tx)
                    if snap.exists:
                        result["entries"].append(self._entry_view(snap.to_dict() or {}))
                return
            for sid in student_ids:
                if not self._member_ok(class_id, sid, tx=tx):
                    raise IdentityError("현재 학급 학생이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
            behavior_snap = self.db.collection(BEHAVIORS).document(behavior_id).get(
                transaction=tx)
            behavior = behavior_snap.to_dict() if behavior_snap.exists else {}
            if (not behavior_snap.exists or behavior.get("class_id") != class_id
                    or behavior.get("active") is False):
                raise IdentityError("사용할 수 있는 긍정 행동이 아닙니다.", 400, "STORE_ITEM_NOT_FOUND")
            points = int(behavior.get("points") or 0)
            if not (BEHAVIOR_POINTS_MIN <= points <= BEHAVIOR_POINTS_MAX):
                raise IdentityError("긍정 행동 점수를 확인해 주세요.", 400, "INVALID_REQUEST")
            result["points"] = points
            account_rows = {}
            for sid in student_ids:
                snap = self._account_doc(class_id, sid).get(transaction=tx)
                account_rows[sid] = snap.to_dict() if snap.exists else {}
            for index, sid in enumerate(student_ids):
                account = account_rows[sid]
                balance = int(account.get("balance") or 0)
                held = int(account.get("held") or 0)
                revision = int(account.get("revision") or 0) + 1
                entry_id = entry_prefix + f"_{index}"
                account_row = {
                    "id": f"{class_id}__{sid}",
                    "class_id": class_id,
                    "student_id": sid,
                    "balance": balance + points,
                    "held": held,
                    "total_awarded": int(account.get("total_awarded") or 0) + points,
                    "total_spent": int(account.get("total_spent") or 0),
                    "total_reversed": int(account.get("total_reversed") or 0),
                    "reward_counts": account.get("reward_counts") or {},
                    "revision": revision,
                    "updated_at": now,
                }
                tx.set(self._account_doc(class_id, sid), account_row)
                entry_row = {
                    "id": entry_id,
                    "class_id": class_id,
                    "student_id": sid,
                    "kind": "award",
                    "points": points,
                    "cost": 0,
                    "balance_after": balance + points,
                    "held_after": held,
                    "behavior_id": behavior_id,
                    "behavior_label": behavior.get("label") or "",
                    "reward_id": None,
                    "reward_title": "",
                    "request_id": request_id,
                    "reason": note,
                    "actor_id": actor["id"],
                    "actor_role": "teacher",
                    "reversed": False,
                    "reverses_entry_id": None,
                    "created_at": now,
                }
                tx.set(self.db.collection(ENTRIES).document(entry_id), entry_row)
                result["entries"].append(self._entry_view(entry_row))
                result["accounts"].append(self._account_view(
                    class_id, sid, account_row, {"name": "", "number": ""}))
        run(transaction)
        if not result["duplicate"]:
            self._audit(actor["id"], "class_point_awarded", "class", class_id,
                        {"behavior_id": behavior_id, "points": result["points"],
                         "student_count": len(student_ids), "request_id": request_id})
        return {"status": "awarded", "duplicate": result["duplicate"],
                "points": result["points"], "student_count": len(student_ids),
                "entries": result["entries"], "accounts": result["accounts"]}

    # -- student rewards ------------------------------------------------------

    def redeem(self, actor, payload):
        class_id = self._student_class(actor, payload.get("class_id"))
        settings = self._read_settings(class_id)
        if not settings["enabled"]:
            raise IdentityError("현재 우리 반 상점을 사용하지 않습니다.", 400, "STORE_DISABLED")
        student_id = actor["id"]
        reward_id = _safe_id(payload.get("reward_id"), "보상")
        request_id = _request_id(payload.get("request_id"))
        request_doc_id = f"redeem_{student_id}_{request_id}"
        request_ref = self.db.collection(REQUESTS).document(request_doc_id)
        reward_ref = self.db.collection(REWARDS).document(reward_id)
        now = _now()
        transaction = self.db.transaction()
        result = {"duplicate": False, "request": None, "account": None}

        @self.identity._transactional
        def run(tx):
            existing = request_ref.get(transaction=tx)
            if existing.exists:
                data = existing.to_dict() or {}
                if data.get("student_id") != student_id or data.get("class_id") != class_id:
                    raise IdentityError("요청 ID가 이미 사용되었습니다.", 409, "STORE_REQUEST_CONFLICT")
                result["duplicate"] = True
                result["request"] = self._request_view(data)
                account_snap = self._account_doc(class_id, student_id).get(transaction=tx)
                result["account"] = self._account_view(
                    class_id, student_id, account_snap.to_dict() if account_snap.exists else {},
                    {"name": actor.get("name", "")})
                return
            reward_snap = reward_ref.get(transaction=tx)
            reward = reward_snap.to_dict() if reward_snap.exists else {}
            if (not reward_snap.exists or reward.get("class_id") != class_id
                    or reward.get("active") is False):
                raise IdentityError("현재 신청할 수 있는 보상이 아닙니다.", 400, "STORE_ITEM_NOT_FOUND")
            cost = int(reward.get("cost") or 0)
            if not (REWARD_COST_MIN <= cost <= REWARD_COST_MAX):
                raise IdentityError("보상 비용을 확인해 주세요.", 400, "INVALID_REQUEST")
            account_snap = self._account_doc(class_id, student_id).get(transaction=tx)
            account = account_snap.to_dict() if account_snap.exists else {}
            balance = int(account.get("balance") or 0)
            held = int(account.get("held") or 0)
            counts = dict(account.get("reward_counts") or {})
            if balance < cost:
                raise IdentityError("사용 가능한 포인트가 부족합니다. 학습 활동에는 영향이 없습니다.",
                                    400, "STORE_INSUFFICIENT_POINTS")
            limit = reward.get("per_student_limit")
            used = int(counts.get(reward_id) or 0)
            if limit is not None and used >= int(limit):
                raise IdentityError("이 보상의 1인 신청 한도에 도달했습니다.",
                                    400, "STORE_LIMIT_REACHED")
            stock = reward.get("stock")
            stock_used = int(reward.get("stock_used") or 0)
            if stock is not None and stock_used >= int(stock):
                raise IdentityError("이 보상의 학급 재고가 모두 소진되었습니다.",
                                    400, "STORE_OUT_OF_STOCK")
            pending = self._recent_requests(class_id, student_id=student_id,
                                            limit=MAX_PENDING_REQUESTS, status="pending", tx=tx)
            if len(pending) >= MAX_PENDING_REQUESTS:
                raise IdentityError("대기 중인 신청이 너무 많습니다. 처리 후 다시 신청해 주세요.",
                                    400, "STORE_LIMIT_REACHED")

            counts[reward_id] = used + 1
            account_row = {
                "id": f"{class_id}__{student_id}",
                "class_id": class_id,
                "student_id": student_id,
                "balance": balance - cost,
                "held": held + cost,
                "total_awarded": int(account.get("total_awarded") or 0),
                "total_spent": int(account.get("total_spent") or 0),
                "total_reversed": int(account.get("total_reversed") or 0),
                "reward_counts": counts,
                "revision": int(account.get("revision") or 0) + 1,
                "updated_at": now,
            }
            reward_row = dict(reward)
            reward_row["stock_used"] = stock_used + 1
            request_row = {
                "id": request_doc_id,
                "class_id": class_id,
                "student_id": student_id,
                "reward_id": reward_id,
                "reward_title": reward.get("title") or "",
                "cost": cost,
                "status": "pending",
                "requested_at": now,
                "decided_at": None,
                "decided_by": None,
                "note": "",
            }
            entry_row = {
                "id": f"hold_{request_doc_id}",
                "class_id": class_id,
                "student_id": student_id,
                "kind": "request_hold",
                "points": -cost,
                "cost": cost,
                "balance_after": balance - cost,
                "held_after": held + cost,
                "behavior_id": None,
                "behavior_label": "",
                "reward_id": reward_id,
                "reward_title": reward.get("title") or "",
                "request_id": request_id,
                "reason": "",
                "actor_id": student_id,
                "actor_role": "student",
                "reversed": False,
                "reverses_entry_id": None,
                "created_at": now,
            }
            tx.set(self._account_doc(class_id, student_id), account_row)
            tx.set(reward_ref, reward_row)
            tx.set(request_ref, request_row)
            tx.set(self.db.collection(ENTRIES).document(entry_row["id"]), entry_row)
            result["request"] = self._request_view(request_row)
            result["account"] = self._account_view(class_id, student_id, account_row,
                                                   {"name": actor.get("name", "")})
        run(transaction)
        if not result["duplicate"]:
            self._audit(student_id, "class_point_requested", "class", class_id,
                        {"reward_id": reward_id, "request_id": request_id})
        return {"status": "requested", "duplicate": result["duplicate"],
                "request": result["request"], "account": result["account"]}

    def cancel_request(self, actor, payload):
        class_id = self._student_class(actor, payload.get("class_id"))
        student_id = actor["id"]
        request_id = _safe_id(payload.get("request_id"), "신청 ID")
        request_ref = self.db.collection(REQUESTS).document(request_id)
        now = _now()
        transaction = self.db.transaction()
        result = {"request": None, "account": None}

        @self.identity._transactional
        def run(tx):
            request_snap = request_ref.get(transaction=tx)
            request = request_snap.to_dict() if request_snap.exists else {}
            if (not request_snap.exists or request.get("class_id") != class_id
                    or request.get("student_id") != student_id):
                raise IdentityError("취소할 신청을 찾을 수 없습니다.", 404, "STORE_REQUEST_NOT_FOUND")
            if request.get("status") != "pending":
                raise IdentityError("교사 확인 대기 중인 신청만 취소할 수 있습니다.",
                                    409, "STORE_REQUEST_NOT_PENDING")
            reward_ref = self.db.collection(REWARDS).document(request.get("reward_id"))
            reward_snap = reward_ref.get(transaction=tx)
            reward = reward_snap.to_dict() if reward_snap.exists else {}
            account_snap = self._account_doc(class_id, student_id).get(transaction=tx)
            account = account_snap.to_dict() if account_snap.exists else {}
            cost = int(request.get("cost") or 0)
            balance = int(account.get("balance") or 0)
            held = int(account.get("held") or 0)
            counts = dict(account.get("reward_counts") or {})
            reward_id = request.get("reward_id")
            if counts.get(reward_id):
                counts[reward_id] = max(0, int(counts[reward_id]) - 1)
                if not counts[reward_id]:
                    counts.pop(reward_id, None)
            account_row = {
                "id": f"{class_id}__{student_id}",
                "class_id": class_id,
                "student_id": student_id,
                "balance": balance + cost,
                "held": max(0, held - cost),
                "total_awarded": int(account.get("total_awarded") or 0),
                "total_spent": int(account.get("total_spent") or 0),
                "total_reversed": int(account.get("total_reversed") or 0),
                "reward_counts": counts,
                "revision": int(account.get("revision") or 0) + 1,
                "updated_at": now,
            }
            if reward_snap.exists and reward.get("stock_used"):
                reward_row = dict(reward)
                reward_row["stock_used"] = max(0, int(reward.get("stock_used") or 0) - 1)
                tx.set(reward_ref, reward_row)
            request_row = dict(request)
            request_row.update({"status": "cancelled", "decided_at": now,
                                "decided_by": student_id, "note": "학생 취소"})
            entry_row = {
                "id": f"refund_{request_id}_cancel",
                "class_id": class_id,
                "student_id": student_id,
                "kind": "request_refund",
                "points": cost,
                "cost": cost,
                "balance_after": balance + cost,
                "held_after": max(0, held - cost),
                "behavior_id": None,
                "behavior_label": "",
                "reward_id": reward_id,
                "reward_title": request.get("reward_title") or "",
                "request_id": request_id,
                "reason": "",
                "actor_id": student_id,
                "actor_role": "student",
                "reversed": False,
                "reverses_entry_id": None,
                "created_at": now,
            }
            tx.set(self._account_doc(class_id, student_id), account_row)
            tx.set(request_ref, request_row)
            tx.set(self.db.collection(ENTRIES).document(entry_row["id"]), entry_row)
            result["request"] = self._request_view(request_row)
            result["account"] = self._account_view(class_id, student_id, account_row,
                                                   {"name": actor.get("name", "")})
        run(transaction)
        self._audit(student_id, "class_point_request_cancelled", "class", class_id,
                    {"request_id": request_id})
        return {"status": "cancelled", "request": result["request"], "account": result["account"]}

    def decide_request(self, actor, payload):
        class_id, _ = self._teacher_class(actor, payload.get("class_id"), "assign")
        request_id = _safe_id(payload.get("request_id"), "신청 ID")
        decision = payload.get("decision")
        if decision not in {"approve", "reject"}:
            raise IdentityError("승인 또는 반려를 선택해 주세요.", 400, "INVALID_REQUEST")
        note = _text(payload.get("note", ""), "처리 메모", NOTE_LIMIT, required=False)
        request_ref = self.db.collection(REQUESTS).document(request_id)
        now = _now()
        transaction = self.db.transaction()
        result = {"request": None, "account": None}

        @self.identity._transactional
        def run(tx):
            request_snap = request_ref.get(transaction=tx)
            request = request_snap.to_dict() if request_snap.exists else {}
            if not request_snap.exists or request.get("class_id") != class_id:
                raise IdentityError("신청을 찾을 수 없습니다.", 404, "STORE_REQUEST_NOT_FOUND")
            if request.get("status") != "pending":
                raise IdentityError("이미 처리된 신청입니다.", 409, "STORE_REQUEST_NOT_PENDING")
            student_id = request.get("student_id")
            if not self._member_ok(class_id, student_id, tx=tx):
                raise IdentityError("현재 학급 학생의 신청이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
            account_snap = self._account_doc(class_id, student_id).get(transaction=tx)
            account = account_snap.to_dict() if account_snap.exists else {}
            cost = int(request.get("cost") or 0)
            balance = int(account.get("balance") or 0)
            held = int(account.get("held") or 0)
            counts = dict(account.get("reward_counts") or {})
            reward_id = request.get("reward_id")
            reward_ref = self.db.collection(REWARDS).document(reward_id)
            reward_snap = reward_ref.get(transaction=tx)
            reward = reward_snap.to_dict() if reward_snap.exists else {}
            if decision == "approve":
                account_row = {
                    "id": f"{class_id}__{student_id}",
                    "class_id": class_id,
                    "student_id": student_id,
                    "balance": balance,
                    "held": max(0, held - cost),
                    "total_awarded": int(account.get("total_awarded") or 0),
                    "total_spent": int(account.get("total_spent") or 0) + cost,
                    "total_reversed": int(account.get("total_reversed") or 0),
                    "reward_counts": counts,
                    "revision": int(account.get("revision") or 0) + 1,
                    "updated_at": now,
                }
                entry_kind = "redemption"
                entry_points = 0
                entry_id = f"redeem_{request_id}_approved"
            else:
                if counts.get(reward_id):
                    counts[reward_id] = max(0, int(counts[reward_id]) - 1)
                    if not counts[reward_id]:
                        counts.pop(reward_id, None)
                account_row = {
                    "id": f"{class_id}__{student_id}",
                    "class_id": class_id,
                    "student_id": student_id,
                    "balance": balance + cost,
                    "held": max(0, held - cost),
                    "total_awarded": int(account.get("total_awarded") or 0),
                    "total_spent": int(account.get("total_spent") or 0),
                    "total_reversed": int(account.get("total_reversed") or 0),
                    "reward_counts": counts,
                    "revision": int(account.get("revision") or 0) + 1,
                    "updated_at": now,
                }
                entry_kind = "request_refund"
                entry_points = cost
                entry_id = f"refund_{request_id}_teacher"
            if decision == "reject" and reward_snap.exists and reward.get("stock_used"):
                reward_row = dict(reward)
                reward_row["stock_used"] = max(0, int(reward.get("stock_used") or 0) - 1)
                tx.set(reward_ref, reward_row)
            request_row = dict(request)
            request_row.update({
                "status": "approved" if decision == "approve" else "rejected",
                "decided_at": now,
                "decided_by": actor["id"],
                "note": note,
            })
            entry_row = {
                "id": entry_id,
                "class_id": class_id,
                "student_id": student_id,
                "kind": entry_kind,
                "points": entry_points,
                "cost": cost,
                "balance_after": account_row["balance"],
                "held_after": account_row["held"],
                "behavior_id": None,
                "behavior_label": "",
                "reward_id": reward_id,
                "reward_title": request.get("reward_title") or "",
                "request_id": request_id,
                "reason": note,
                "actor_id": actor["id"],
                "actor_role": "teacher",
                "reversed": False,
                "reverses_entry_id": None,
                "created_at": now,
            }
            tx.set(self._account_doc(class_id, student_id), account_row)
            tx.set(request_ref, request_row)
            tx.set(self.db.collection(ENTRIES).document(entry_id), entry_row)
            result["request"] = self._request_view(request_row)
            result["account"] = self._account_view(class_id, student_id, account_row,
                                                   {"name": ""})
        run(transaction)
        self._audit(actor["id"], "class_point_request_decided", "class", class_id,
                    {"request_id": request_id, "decision": decision})
        return {"status": decision, "request": result["request"], "account": result["account"]}

    # -- correction -----------------------------------------------------------

    def reverse_award(self, actor, payload):
        class_id, _ = self._teacher_class(actor, payload.get("class_id"), "assign")
        entry_id = _safe_id(payload.get("entry_id"), "원장 항목")
        reason = _text(payload.get("reason"), "정정 사유", REASON_LIMIT)
        entry_ref = self.db.collection(ENTRIES).document(entry_id)
        now = _now()
        transaction = self.db.transaction()
        result = {"entry": None, "account": None}

        @self.identity._transactional
        def run(tx):
            entry_snap = entry_ref.get(transaction=tx)
            entry = entry_snap.to_dict() if entry_snap.exists else {}
            if (not entry_snap.exists or entry.get("class_id") != class_id
                    or entry.get("kind") != "award"):
                raise IdentityError("정정할 수 있는 적립 항목이 아닙니다.", 400, "STORE_CANNOT_REVERSE")
            if entry.get("reversed") is True:
                raise IdentityError("이미 정정된 적립입니다.", 409, "STORE_CANNOT_REVERSE")
            student_id = entry.get("student_id")
            if not self._member_ok(class_id, student_id, tx=tx):
                raise IdentityError("현재 학급 학생의 적립이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
            points = int(entry.get("points") or 0)
            account_snap = self._account_doc(class_id, student_id).get(transaction=tx)
            account = account_snap.to_dict() if account_snap.exists else {}
            balance = int(account.get("balance") or 0)
            held = int(account.get("held") or 0)
            if points <= 0 or balance < points:
                raise IdentityError("사용 가능한 잔액이 부족해 이 적립을 정정할 수 없습니다.",
                                    400, "STORE_BALANCE_TOO_LOW")
            account_row = {
                "id": f"{class_id}__{student_id}",
                "class_id": class_id,
                "student_id": student_id,
                "balance": balance - points,
                "held": held,
                "total_awarded": int(account.get("total_awarded") or 0),
                "total_spent": int(account.get("total_spent") or 0),
                "total_reversed": int(account.get("total_reversed") or 0) + points,
                "reward_counts": account.get("reward_counts") or {},
                "revision": int(account.get("revision") or 0) + 1,
                "updated_at": now,
            }
            reversal_row = {
                "id": f"reverse_{entry_id}",
                "class_id": class_id,
                "student_id": student_id,
                "kind": "reversal",
                "points": -points,
                "cost": 0,
                "balance_after": balance - points,
                "held_after": held,
                "behavior_id": entry.get("behavior_id"),
                "behavior_label": entry.get("behavior_label") or "",
                "reward_id": None,
                "reward_title": "",
                "request_id": entry.get("request_id"),
                "reason": reason,
                "actor_id": actor["id"],
                "actor_role": "teacher",
                "reversed": False,
                "reverses_entry_id": entry_id,
                "created_at": now,
            }
            entry_row = dict(entry)
            entry_row.update({"reversed": True, "reversed_at": now,
                              "reversed_by": actor["id"], "reverse_reason": reason})
            tx.set(entry_ref, entry_row)
            tx.set(self._account_doc(class_id, student_id), account_row)
            tx.set(self.db.collection(ENTRIES).document(reversal_row["id"]), reversal_row)
            result["entry"] = self._entry_view(entry_row)
            result["account"] = self._account_view(class_id, student_id, account_row,
                                                   {"name": ""})
        run(transaction)
        self._audit(actor["id"], "class_point_award_reversed", "class", class_id,
                    {"entry_id": entry_id, "reason": reason})
        return {"status": "reversed", "entry": result["entry"], "account": result["account"]}
