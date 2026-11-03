"""Minimal emotional check-in, support follow-up, and guardian summary (B13).

Privacy contract
----------------
* Students submit one fixed-choice emotion per day and may add a short memo.
  The server stores no diagnosis, score, risk level, or automatic alert.
* Only the homeroom class owner and an explicitly granted support teacher may
  read the check-in detail. A support grant is separate from
  ``classTeacherGrants`` so it never widens access to grades or assignments.
* Teachers may mark a check-in "확인 필요" manually and write a support case.
  A case records the support action, not a clinical judgment.
* Guardian sharing is a separate, teacher-authored summary. Raw check-ins,
  memos, and case notes are never copied into a guardian report automatically.
* Check-ins, cases, and guardian summaries become eligible for deletion 30
  days after the teacher-recorded semester end and are purged on the next
  wellbeing request, or immediately when the owner requests it. The service has
  no background scheduler, so the UI must describe this lazy timing honestly.
"""
import re
import uuid
from datetime import date, datetime, timedelta, timezone

from .identity import IdentityError, _email_key, _timestamp
from .learning_common import iso as _iso
from .learning_common import safe_id as _safe_id
from .learning_common import text as _text

CHECKINS = "wellbeingCheckins"
CASES = "wellbeingCases"
GRANTS = "classWellbeingGrants"
SETTINGS = "wellbeingSettings"
SUMMARIES = "guardianWellbeingSummaries"

KST = timezone(timedelta(hours=9))
RETENTION_DAYS = 30
CHECKIN_MEMO_LIMIT = 200
ATTENTION_NOTE_LIMIT = 200
CASE_SUMMARY_LIMIT = 1000
CASE_NEXT_STEP_LIMIT = 300
SUMMARY_LIMIT = 1000
MAX_RECENT_DAYS = 30
MAX_STUDENT_DAYS = 14

EMOTIONS = {
    "good": "좋아요",
    "okay": "괜찮아요",
    "tired": "지쳐요",
    "hard": "힘들어요",
}
CASE_STATUSES = {
    "open": "지원 중",
    "monitoring": "지켜보는 중",
    "closed": "종료",
}
SUPPORT_TYPES = {
    "class_adjustment": "학급 내 조정",
    "counselling": "상담 연계",
    "guardian_contact": "보호자 상담",
    "monitoring": "관찰·지속 확인",
    "other": "기타 지원",
}
# The platform must not become a diagnostic record. These terms are refused in
# teacher-written case text; the check-in memo is not scanned (a student must be
# able to write plainly without the server suppressing their words).
DIAGNOSTIC_TERMS = (
    "adhd", "자폐", "난독", "우울증", "불안장애", "진단", "dsm", "icd",
    "disorder", "syndrome", "deficit",
)
FORBIDDEN_CASE_FIELDS = ("diagnosis", "risk_score", "risk_level", "clinical_score")

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _now():
    return datetime.now(timezone.utc)


def _today():
    return datetime.now(KST).date()


def _parse_date(value, label):
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        raise IdentityError(f"{label}을(를) YYYY-MM-DD 형식으로 입력해 주세요.",
                            400, "INVALID_REQUEST")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST") from None
    if parsed.isoformat() != value:
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return parsed


def _optional_text(value, label, limit):
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise IdentityError(f"{label}은(는) {limit}자 이내로 입력해 주세요.",
                            400, "INVALID_REQUEST")
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def _case_text(value, label, limit, *, required=False):
    text = _optional_text(value, label, limit)
    if required and not text:
        raise IdentityError(f"{label}을(를) 입력해 주세요.", 400, "INVALID_REQUEST")
    folded = text.casefold()
    if any(term in folded for term in DIAGNOSTIC_TERMS):
        raise IdentityError("지원 기록에는 진단명·위험 점수를 적지 않습니다. 지원 내용과 다음 단계만 적어 주세요.",
                            400, "WELLBEING_DIAGNOSIS_NOT_ALLOWED")
    return text


def _emotion(value):
    if value not in EMOTIONS:
        raise IdentityError("오늘의 마음에 해당하는 항목을 골라 주세요.",
                            400, "WELLBEING_EMOTION_REQUIRED")
    return value


def _case_status(value):
    if value not in CASE_STATUSES:
        raise IdentityError("지원 상태를 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _support_type(value):
    if value not in SUPPORT_TYPES:
        raise IdentityError("지원 유형을 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _revision(value):
    if type(value) is not int or value < 0:
        raise IdentityError("지원 기록 버전을 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _doc_id(value, label, limit=400):
    """Validate a Firestore document id without allowing a path separator."""
    if (not isinstance(value, str) or not value or len(value) > limit
            or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
                   for char in value)):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


class WellbeingService:
    """Minimal, teacher-controlled emotional check-in and support records."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

    # -- guards ---------------------------------------------------------------
    def _teacher_uid(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        profile = self.db.collection("teachers").document(actor["id"]).get()
        profile = profile.to_dict() if profile.exists else None
        if not profile or profile.get("active") is not True or not isinstance(profile.get("uid"), str):
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return profile["uid"]

    def _class_doc(self, class_id):
        snap = self.db.collection("classes").document(class_id).get()
        return snap.to_dict() if snap.exists else None

    def _class_ready(self, class_id, class_row=None):
        row = class_row if class_row is not None else self._class_doc(class_id)
        return bool(row and row.get("active") is True and row.get("status") != "archived")

    def _owner_class(self, actor, class_id):
        class_id = _safe_id(class_id, "학급")
        role, room = self._viewer(actor, class_id)
        if role != "owner":
            raise IdentityError("학급 담당 교사만 이 작업을 할 수 있습니다.",
                                403, "ROSTER_OWNER_REQUIRED")
        return class_id, room

    def _grant_doc(self, class_id, teacher_id):
        return self.db.collection(GRANTS).document(f"{class_id}__{teacher_id}")

    def _grant(self, class_id, teacher_id):
        snap = self._grant_doc(class_id, teacher_id).get()
        row = snap.to_dict() if snap.exists else None
        if not row or row.get("revoked") is True:
            return None
        expires = _timestamp(row.get("expires_at"))
        if expires is not None and expires <= _now().timestamp():
            return None
        return row

    def _viewer(self, actor, class_id):
        """Return (role, class_row) for the owner or an explicit support grant."""
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        class_id = _safe_id(class_id, "학급")
        room = self._class_doc(class_id)
        if not self._class_ready(class_id, room):
            raise IdentityError("활성 학급을 찾을 수 없습니다.", 404, "CLASS_NOT_FOUND")
        uid = self._teacher_uid(actor)
        if room.get("owner_id") == actor["id"]:
            self.identity.authorize_teacher_class(uid, class_id, action="read", roster=True)
            return "owner", room
        self.identity._teacher_profile(uid)
        grant = self._grant(class_id, actor["id"])
        if not grant or grant.get("owner_id") != room.get("owner_id"):
            raise IdentityError("이 학급의 마음 지원 기록을 볼 권한이 없습니다.",
                                403, "WELLBEING_ACCESS_DENIED")
        return "support", room

    def _student_class(self, actor, class_id):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        class_id = _safe_id(class_id, "학급")
        self.identity.authorize_student_class(actor["id"], class_id)
        return class_id

    def _member_ok(self, class_id, student_id, tx=None):
        ref = self.db.collection("classMemberships").document(f"{class_id}__{student_id}")
        snap = ref.get(transaction=tx) if tx is not None else ref.get()
        return snap.exists and (snap.to_dict() or {}).get("active") is True

    def _student_row(self, student_id):
        snap = self.db.collection("students").document(student_id).get()
        row = snap.to_dict() if snap.exists else None
        return (student_id, row) if row else (student_id, None)

    def _audit(self, actor_id, action, target_type, target_id, details=None):
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "created_at": _now(),
        })

    # -- retention ------------------------------------------------------------
    def _settings_ref(self, class_id):
        return self.db.collection(SETTINGS).document(class_id)

    def _settings_row(self, class_id):
        snap = self._settings_ref(class_id).get()
        return snap.to_dict() if snap.exists else None

    def _expires_on(self, settings):
        value = (settings or {}).get("semester_end")
        if not isinstance(value, str) or not DATE_RE.fullmatch(value):
            return None
        try:
            return date.fromisoformat(value) + timedelta(days=RETENTION_DAYS)
        except ValueError:
            return None

    def _retention_view(self, settings, role):
        expires_on = self._expires_on(settings)
        expired = bool(expires_on and _today() > expires_on)
        return {
            "semester_end": (settings or {}).get("semester_end"),
            "expires_on": expires_on.isoformat() if expires_on else None,
            "retention_days": RETENTION_DAYS,
            "revision": int((settings or {}).get("revision") or 0),
            "expired": expired,
            "can_manage": role == "owner",
            "last_purged_at": _iso((settings or {}).get("last_purged_at")),
            "last_deleted_at": _iso((settings or {}).get("last_deleted_at")),
            "notice": ("학기 종료일로부터 30일이 지나면 다음 웰빙 접속 때 감정 체크인·지원 기록·보호자 요약을 "
                       "삭제합니다. 교사는 언제든지 즉시 삭제할 수 있습니다."),
        }

    def _delete_query(self, collection, class_id, student_id=None):
        query = self.db.collection(collection).where("class_id", "==", class_id)
        refs = []
        for snap in query.stream():
            row = snap.to_dict() or {}
            if student_id and row.get("student_id") != student_id:
                continue
            refs.append(snap.reference)
        for offset in range(0, len(refs), 400):
            batch = self.db.batch()
            for ref in refs[offset:offset + 400]:
                batch.delete(ref)
            batch.commit()
        return len(refs)

    def _purge_if_expired(self, class_id, actor_id="system:wellbeing-retention"):
        settings = self._settings_row(class_id)
        expires_on = self._expires_on(settings)
        if not expires_on or _today() <= expires_on:
            return 0
        if (settings or {}).get("last_purged_on") == _today().isoformat():
            return 0
        counts = {
            "checkins": self._delete_query(CHECKINS, class_id),
            "cases": self._delete_query(CASES, class_id),
            "guardian_summaries": self._delete_query(SUMMARIES, class_id),
        }
        now = _now()
        self._settings_ref(class_id).set({
            **(settings or {}),
            "class_id": class_id,
            "last_purged_on": _today().isoformat(),
            "last_purged_at": now,
            "last_purged_counts": counts,
        }, merge=True)
        # Attribute the event to the class owner so the record stays inside that
        # teacher's owner-scoped audit and backup scope. ``triggered_by`` shows
        # whether a request or the automatic check performed the purge.
        self._audit((settings or {}).get("teacher_id") or actor_id,
                    "wellbeing_retention_purged", "class", class_id, {
                        "semester_end": settings.get("semester_end"),
                        "expires_on": expires_on.isoformat(),
                        "counts": counts,
                        "triggered_by": actor_id,
                    })
        return sum(counts.values())

    # -- views ----------------------------------------------------------------
    def _roster(self, class_id):
        members = []
        for snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            data = snap.to_dict() or {}
            if data.get("active") is not True:
                continue
            student_id = data.get("student_id")
            if not isinstance(student_id, str) or not student_id:
                continue
            _, student = self._student_row(student_id)
            if not student or student.get("active") is not True:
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

    def _recent_checkins(self, class_id, cutoff, student_id=None):
        query = self.db.collection(CHECKINS).where("class_id", "==", class_id)
        if student_id:
            query = query.where("student_id", "==", student_id)
        query = query.where("date", ">=", cutoff.isoformat())
        rows = []
        for snap in query.stream():
            row = snap.to_dict() or {}
            row["id"] = snap.id
            if row.get("class_id") == class_id and (not student_id or row.get("student_id") == student_id):
                rows.append(row)
        rows.sort(key=lambda row: (str(row.get("date") or ""), str(row.get("updated_at") or "")),
                  reverse=True)
        return rows

    def _checkin_view(self, row, *, include_note=True):
        view = {
            "id": row.get("id"),
            "date": row.get("date"),
            "emotion": row.get("emotion"),
            "emotion_label": EMOTIONS.get(row.get("emotion"), ""),
            "memo": str(row.get("memo") or "")[:CHECKIN_MEMO_LIMIT],
            "updated_at": _iso(row.get("updated_at")),
        }
        if include_note:
            # The teacher-only manual "확인 필요" flag and its note are never
            # returned on the student's own view.
            view["needs_attention"] = row.get("needs_attention") is True
            view["attention_note"] = str(row.get("attention_note") or "")[:ATTENTION_NOTE_LIMIT]
        return view

    def _case_view(self, row):
        if not row:
            return None
        return {
            "id": row.get("id"),
            "status": row.get("status"),
            "status_label": CASE_STATUSES.get(row.get("status"), ""),
            "support_type": row.get("support_type"),
            "support_type_label": SUPPORT_TYPES.get(row.get("support_type"), ""),
            "summary": str(row.get("summary") or "")[:CASE_SUMMARY_LIMIT],
            "next_step": str(row.get("next_step") or "")[:CASE_NEXT_STEP_LIMIT],
            "follow_up_date": row.get("follow_up_date"),
            "revision": int(row.get("revision") or 0),
            "updated_at": _iso(row.get("updated_at")),
            "closed_at": _iso(row.get("closed_at")),
        }

    def _case_row(self, class_id, student_id):
        snap = self.db.collection(CASES).document(f"{class_id}__{student_id}").get()
        return snap.to_dict() if snap.exists else None

    def _student_state(self, class_id, student_id):
        settings = self._settings_row(class_id)
        retention = self._retention_view(settings, "student")
        cutoff = _today() - timedelta(days=MAX_STUDENT_DAYS - 1)
        rows = self._recent_checkins(class_id, cutoff, student_id=student_id)
        today_row = next((row for row in rows if row.get("date") == _today().isoformat()), None)
        return {
            "role": "student",
            "class_id": class_id,
            "class_name": (self._class_doc(class_id) or {}).get("name", ""),
            "today": self._checkin_view(today_row, include_note=False) if today_row else None,
            "history": [self._checkin_view(row, include_note=False) for row in rows],
            "retention": retention,
            "can_checkin": not retention["expired"],
            "notice": ("오늘의 마음은 선생님과 학교에서 허용한 지원 담당자만 볼 수 있습니다. "
                       "진단이나 점수로 계산하지 않으며, 필수 학습 참여에도 영향을 주지 않습니다."),
        }

    def _teacher_state(self, role, class_id, class_row):
        self._purge_if_expired(class_id)
        settings = self._settings_row(class_id)
        retention = self._retention_view(settings, role)
        cutoff = _today() - timedelta(days=MAX_RECENT_DAYS)
        checkins = self._recent_checkins(class_id, cutoff)
        latest = {}
        for row in checkins:
            student_id = row.get("student_id")
            if isinstance(student_id, str) and student_id not in latest:
                latest[student_id] = row
        cases = {}
        for snap in self.db.collection(CASES).where("class_id", "==", class_id).stream():
            row = snap.to_dict() or {}
            if row.get("status") in CASE_STATUSES:
                cases[row.get("student_id")] = row

        if retention["expired"]:
            latest, cases = {}, {}

        if role == "owner":
            members = self._roster(class_id)
        else:
            # Support staff receive only students who actually have a record.
            ids = set(latest) | {key for key, row in cases.items() if row.get("status") != "closed"}
            members = []
            for student_id in sorted(ids):
                _, student = self._student_row(student_id)
                if student:
                    member = self.db.collection("classMemberships").document(
                        f"{class_id}__{student_id}").get()
                    number = (member.to_dict() or {}).get("number", "") if member.exists else ""
                    members.append({"student_id": student_id, "name": student.get("name", "학생"),
                                    "number": number})
        students = []
        for member in members:
            student_id = member["student_id"]
            checkin = latest.get(student_id)
            case = cases.get(student_id)
            students.append({
                "student_id": student_id,
                "name": member["name"],
                "number": member.get("number", ""),
                "latest": ({
                    "date": checkin.get("date"),
                    "emotion": checkin.get("emotion"),
                    "emotion_label": EMOTIONS.get(checkin.get("emotion"), ""),
                    "needs_attention": checkin.get("needs_attention") is True,
                } if checkin else None),
                "case": ({
                    "status": case.get("status"),
                    "status_label": CASE_STATUSES.get(case.get("status"), ""),
                    "follow_up_date": case.get("follow_up_date"),
                    "updated_at": _iso(case.get("updated_at")),
                } if case else None),
            })
        state = {
            "role": role,
            "class_id": class_id,
            "class_name": class_row.get("name", ""),
            "can_manage": role == "owner",
            "retention": retention,
            "students": students,
            "attention_count": sum(1 for row in latest.values() if row.get("needs_attention") is True),
            "open_case_count": sum(1 for row in cases.values() if row.get("status") != "closed"),
            "notice": ("교사가 직접 확인이 필요하다고 표시한 기록만 모읍니다. 자동 감지·위험 점수·진단은 "
                       "만들지 않습니다. 지원 기록은 담임 교사와 학급 담당 교사가 허용한 지원 담당자만 봅니다."),
        }
        if role == "owner":
            state["grants"] = self._grant_views(class_id)
        return state

    def _grant_views(self, class_id):
        rows = []
        for snap in self.db.collection(GRANTS).where("class_id", "==", class_id).stream():
            row = snap.to_dict() or {}
            if row.get("revoked") is True:
                continue
            expires = _timestamp(row.get("expires_at"))
            if expires is not None and expires <= _now().timestamp():
                continue
            teacher_id = row.get("teacher_id")
            teacher = self.db.collection("teachers").document(teacher_id).get() if teacher_id else None
            profile = teacher.to_dict() if teacher and teacher.exists else {}
            rows.append({
                "teacher_id": teacher_id,
                "name": profile.get("name", "지원 담당자"),
                "login": profile.get("email", ""),
                "expires_at": _iso(row.get("expires_at")),
                "created_at": _iso(row.get("created_at")),
            })
        rows.sort(key=lambda row: (row["name"], row["login"]))
        return rows

    # -- reads ----------------------------------------------------------------
    def classes_for_teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        teacher_id = actor["id"]
        self._teacher_uid(actor)
        result = {}
        for snap in self.db.collection("classes").where("owner_id", "==", teacher_id).stream():
            row = snap.to_dict() or {}
            if row.get("active") is True and row.get("status") != "archived":
                result[snap.id] = {"class_id": snap.id, "name": row.get("name", "학급"), "role": "owner"}
        for snap in self.db.collection(GRANTS).where("teacher_id", "==", teacher_id).stream():
            row = snap.to_dict() or {}
            if row.get("revoked") is True:
                continue
            expires = _timestamp(row.get("expires_at"))
            if expires is not None and expires <= _now().timestamp():
                continue
            class_id = row.get("class_id")
            room = self._class_doc(class_id) if isinstance(class_id, str) else None
            if (not self._class_ready(class_id, room)
                    or (room or {}).get("owner_id") != row.get("owner_id")):
                continue
            result[class_id] = {"class_id": class_id, "name": (room or {}).get("name", "학급"),
                                "role": "support"}
        return {"classes": sorted(result.values(), key=lambda row: (row["name"], row["class_id"]))}

    def get_state(self, actor, class_id):
        if isinstance(actor, dict) and actor.get("role") == "student":
            class_id = self._student_class(actor, class_id)
            self._purge_if_expired(class_id, actor_id=actor["id"])
            return self._student_state(class_id, actor["id"])
        role, room = self._viewer(actor, class_id)
        return self._teacher_state(role, class_id, room)

    def get_student(self, actor, class_id, student_id):
        role, _ = self._viewer(actor, class_id)
        class_id = _safe_id(class_id, "학급")
        student_id = _safe_id(student_id, "학생")
        self._purge_if_expired(class_id, actor_id=actor["id"])
        _, student = self._student_row(student_id)
        case = self._case_row(class_id, student_id)
        member = self._member_ok(class_id, student_id)
        recent = self._recent_checkins(
            class_id, _today() - timedelta(days=MAX_RECENT_DAYS), student_id=student_id)
        if not student or (not member and not case and not recent):
            raise IdentityError("이 학급에서 확인할 지원 기록을 찾을 수 없습니다.",
                                404, "NOT_FOUND")
        membership = self.db.collection("classMemberships").document(
            f"{class_id}__{student_id}").get()
        number = (membership.to_dict() or {}).get("number", "") if membership.exists else ""
        cutoff = _today() - timedelta(days=MAX_RECENT_DAYS)
        rows = self._recent_checkins(class_id, cutoff, student_id=student_id)
        return {
            "role": role,
            "class_id": class_id,
            "student": {"student_id": student_id, "name": student.get("name", "학생"),
                        "number": number, "active_member": member},
            "checkins": [self._checkin_view(row) for row in rows],
            "case": self._case_view(case),
            "retention": self._retention_view(self._settings_row(class_id), role),
            "notice": ("확인 필요 표시는 교사가 직접 남기는 참고 표시입니다. 자동 위험 감지나 진단이 아니며, "
                       "학생 화면에는 표시되지 않습니다."),
        }

    # -- writes ---------------------------------------------------------------
    def save_checkin(self, actor, payload):
        class_id = self._student_class(actor, payload.get("class_id"))
        self._purge_if_expired(class_id, actor_id=actor["id"])
        if self._retention_view(self._settings_row(class_id), "student")["expired"]:
            raise IdentityError("이 학급의 마음 체크인 보관 기간이 끝났습니다. 담임 선생님께 문의해 주세요.",
                                409, "WELLBEING_RETENTION_CLOSED")
        emotion = _emotion(payload.get("emotion"))
        memo = _optional_text(payload.get("memo"), "한 줄 메모", CHECKIN_MEMO_LIMIT)
        day = _today().isoformat()
        ref = self.db.collection(CHECKINS).document(f"{class_id}__{actor['id']}__{day}")
        now = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def run(tx):
            snap = ref.get(transaction=tx)
            current = snap.to_dict() if snap.exists else {}
            row = {
                **current,
                "id": ref.id,
                "class_id": class_id,
                "student_id": actor["id"],
                "date": day,
                "emotion": emotion,
                "memo": memo,
                "created_at": current.get("created_at") or now,
                "updated_at": now,
            }
            tx.set(ref, row)

        run(transaction)
        self._audit(actor["id"], "wellbeing_checkin_saved", "wellbeing_checkin", ref.id,
                    {"class_id": class_id, "date": day})
        return {"status": "saved", "state": self._student_state(class_id, actor["id"])}

    def save_flag(self, actor, payload):
        role, _ = self._viewer(actor, payload.get("class_id"))
        checkin_id = _doc_id(payload.get("checkin_id"), "체크인")
        needs_attention = payload.get("needs_attention")
        if not isinstance(needs_attention, bool):
            raise IdentityError("확인 필요 표시를 확인해 주세요.", 400, "INVALID_REQUEST")
        note = _optional_text(payload.get("note"), "확인 메모", ATTENTION_NOTE_LIMIT)
        ref = self.db.collection(CHECKINS).document(checkin_id)
        snap = ref.get()
        row = snap.to_dict() if snap.exists else None
        if not row or row.get("class_id") != _safe_id(payload.get("class_id"), "학급"):
            raise IdentityError("체크인 기록을 찾을 수 없습니다.", 404, "NOT_FOUND")
        now = _now()
        update = {
            "needs_attention": needs_attention,
            "attention_by": actor["id"] if needs_attention else None,
            "attention_at": now if needs_attention else None,
            "attention_note": note if needs_attention else "",
            "updated_at": now,
        }
        ref.update(update)
        self._audit(actor["id"], "wellbeing_checkin_flagged", "wellbeing_checkin", checkin_id,
                    {"class_id": row.get("class_id"), "needs_attention": needs_attention,
                     "viewer_role": role})
        return {"status": "saved",
                "checkin": self._checkin_view({**row, **update})}

    def save_case(self, actor, payload):
        role, _ = self._viewer(actor, payload.get("class_id"))
        class_id = _safe_id(payload.get("class_id"), "학급")
        student_id = _safe_id(payload.get("student_id"), "학생")
        for field in FORBIDDEN_CASE_FIELDS:
            if field in payload and payload.get(field) not in (None, "", False):
                raise IdentityError("지원 기록에는 진단·위험 점수 항목을 저장하지 않습니다.",
                                    400, "WELLBEING_DIAGNOSIS_NOT_ALLOWED")
        status = _case_status(payload.get("status"))
        support_type = _support_type(payload.get("support_type"))
        summary = _case_text(payload.get("summary"), "지원 내용", CASE_SUMMARY_LIMIT, required=True)
        next_step = _case_text(payload.get("next_step"), "다음 단계", CASE_NEXT_STEP_LIMIT)
        follow_up = payload.get("follow_up_date")
        if follow_up:
            follow_up = _parse_date(follow_up, "다음 확인일").isoformat()
        else:
            follow_up = ""
        expected = _revision(payload.get("expected_revision"))
        ref = self.db.collection(CASES).document(f"{class_id}__{student_id}")
        now = _now()
        result = {}
        transaction = self.db.transaction()

        @self.identity._transactional
        def run(tx):
            snap = ref.get(transaction=tx)
            current = snap.to_dict() if snap.exists else {}
            revision = int(current.get("revision") or 0)
            if revision != expected:
                raise IdentityError("지원 기록이 다른 화면에서 먼저 저장되었습니다. 새로 고친 뒤 다시 저장해 주세요.",
                                    409, "WELLBEING_CASE_CONFLICT")
            if not current and not self._member_ok(class_id, student_id, tx=tx):
                raise IdentityError("현재 학급에 속한 학생만 지원 기록을 열 수 있습니다.",
                                    409, "CLASS_ACCESS_DENIED")
            row = {
                **current,
                "id": ref.id,
                "class_id": class_id,
                "student_id": student_id,
                "status": status,
                "support_type": support_type,
                "summary": summary,
                "next_step": next_step,
                "follow_up_date": follow_up,
                "opened_by": current.get("opened_by") or actor["id"],
                "updated_by": actor["id"],
                "created_at": current.get("created_at") or now,
                "updated_at": now,
                "closed_at": now if status == "closed" else None,
                "revision": revision + 1,
            }
            tx.set(ref, row)
            result["case"] = self._case_view(row)

        run(transaction)
        self._audit(actor["id"], "wellbeing_case_saved", "wellbeing_case", ref.id, {
            "class_id": class_id, "student_id": student_id, "status": status,
            "revision": result["case"]["revision"], "viewer_role": role,
        })
        return {"status": "saved", "case": result["case"]}

    def save_settings(self, actor, payload):
        class_id, _ = self._owner_class(actor, payload.get("class_id"))
        semester_end = _parse_date(payload.get("semester_end"), "학기 종료일").isoformat()
        expected = _revision(payload.get("expected_revision"))
        ref = self._settings_ref(class_id)
        now = _now()
        result = {}
        transaction = self.db.transaction()

        @self.identity._transactional
        def run(tx):
            snap = ref.get(transaction=tx)
            current = snap.to_dict() if snap.exists else {}
            revision = int(current.get("revision") or 0)
            if revision != expected:
                raise IdentityError("보관 설정이 다른 화면에서 먼저 저장되었습니다. 새로 고친 뒤 다시 저장해 주세요.",
                                    409, "WELLBEING_SETTINGS_CONFLICT")
            row = {
                **current,
                "class_id": class_id,
                "teacher_id": actor["id"],
                "semester_end": semester_end,
                "retention_days": RETENTION_DAYS,
                "updated_by": actor["id"],
                "updated_at": now,
                "revision": revision + 1,
            }
            tx.set(ref, row)
            result["revision"] = row["revision"]

        run(transaction)
        self._audit(actor["id"], "wellbeing_settings_saved", "wellbeing_settings", class_id, {
            "semester_end": semester_end, "retention_days": RETENTION_DAYS,
            "revision": result["revision"],
        })
        purged = self._purge_if_expired(class_id, actor_id=actor["id"])
        return {"status": "saved", "revision": result["revision"], "purged": purged,
                "retention": self._retention_view(self._settings_row(class_id), "owner")}

    def _resolve_teacher(self, login):
        login = _text(login, "지원 담당자 이메일", 254).casefold()
        target = None
        email_snap = self.db.collection("teacherEmails").document(_email_key(login)).get()
        if email_snap.exists:
            email_doc = email_snap.to_dict() or {}
            if email_doc.get("active") is True and email_doc.get("uid"):
                for snap in self.db.collection("teachers").where("uid", "==", email_doc["uid"]).stream():
                    row = snap.to_dict() or {}
                    if row.get("active") is True:
                        target = snap.id
                        break
        if not target:
            for snap in self.db.collection("teachers").where("email", "==", login).stream():
                row = snap.to_dict() or {}
                if row.get("active") is True:
                    target = snap.id
                    break
        return target, login

    def save_grant(self, actor, payload):
        class_id, _ = self._owner_class(actor, payload.get("class_id"))
        action = payload.get("action")
        if action not in {"add", "revoke"}:
            raise IdentityError("권한 처리 방식을 확인해 주세요.", 400, "INVALID_REQUEST")
        if action == "add":
            target_id, login = self._resolve_teacher(payload.get("login"))
            if not target_id or target_id == actor["id"]:
                raise IdentityError("다른 활성 교사 계정을 지정해 주세요.", 400, "INVALID_REQUEST")
            expires = payload.get("expires")
            expires_at = None
            if expires:
                if isinstance(expires, (int, float)):
                    expires_at = datetime.fromtimestamp(expires, tz=timezone.utc)
                elif isinstance(expires, str):
                    try:
                        expires_at = datetime.fromisoformat(expires.replace("Z", "+00:00"))
                    except ValueError:
                        raise IdentityError("권한 종료일 형식을 확인해 주세요.", 400, "INVALID_REQUEST") from None
                if expires_at and expires_at.timestamp() <= _now().timestamp():
                    raise IdentityError("권한 종료일은 현재 이후여야 합니다.", 400, "INVALID_REQUEST")
            ref = self._grant_doc(class_id, target_id)
            now = _now()
            transaction = self.db.transaction()

            @self.identity._transactional
            def add(tx):
                snap = ref.get(transaction=tx)
                current = snap.to_dict() if snap.exists else {}
                revision = int(current.get("revision") or 0)
                tx.set(ref, {
                    "class_id": class_id,
                    "teacher_id": target_id,
                    "owner_id": actor["id"],
                    "login": login,
                    "expires_at": expires_at,
                    "revoked": False,
                    "revision": revision + 1,
                    "created_by": actor["id"],
                    "created_at": current.get("created_at") or now,
                    "updated_at": now,
                })
                return revision + 1

            revision = add(transaction)
            self._audit(actor["id"], "wellbeing_grant_added", "class", class_id,
                        {"teacher_id": target_id, "revision": revision,
                         "expires_at": _iso(expires_at)})
            return {"status": "added", "teacher_id": target_id, "revision": revision,
                    "grants": self._grant_views(class_id)}
        teacher_id = _safe_id(payload.get("teacher_id"), "지원 담당자")
        ref = self._grant_doc(class_id, teacher_id)
        snap = ref.get()
        row = snap.to_dict() if snap.exists else None
        if not row or row.get("class_id") != class_id:
            raise IdentityError("지원 담당자 권한을 찾을 수 없습니다.", 404, "NOT_FOUND")
        revision = int(row.get("revision") or 0) + 1
        ref.update({"revoked": True, "updated_by": actor["id"],
                    "updated_at": _now(), "revision": revision})
        self._audit(actor["id"], "wellbeing_grant_revoked", "class", class_id,
                    {"teacher_id": teacher_id, "revision": revision})
        return {"status": "revoked", "teacher_id": teacher_id, "revision": revision,
                "grants": self._grant_views(class_id)}

    def delete_records(self, actor, payload):
        class_id, _ = self._owner_class(actor, payload.get("class_id"))
        if payload.get("confirmed") is not True:
            raise IdentityError("삭제할 기록과 범위를 확인해 주세요.", 400, "CONFIRMATION_REQUIRED")
        student_id = payload.get("student_id")
        if student_id:
            student_id = _safe_id(student_id, "학생")
        counts = {
            "checkins": self._delete_query(CHECKINS, class_id, student_id),
            "cases": self._delete_query(CASES, class_id, student_id),
            "guardian_summaries": self._delete_query(SUMMARIES, class_id, student_id),
        }
        now = _now()
        self._settings_ref(class_id).set({
            "class_id": class_id,
            "last_deleted_at": now,
            "last_deleted_by": actor["id"],
            "last_deleted_student_id": student_id or "",
            "last_deleted_counts": counts,
        }, merge=True)
        self._audit(actor["id"], "wellbeing_records_deleted", "class", class_id, {
            "student_id": student_id or "", "counts": counts,
        })
        return {"status": "deleted", "counts": counts,
                "message": "선택한 마음 체크인·지원 기록·보호자 요약을 즉시 삭제했습니다."}
