"""Class-scoped formative diagnosis sessions and cursor-based live events.

Answer text is stored once in ``classroomDiagnosticSubmissions``. Realtime
events contain only a submission reference, never a duplicate answer body.
All reads and writes re-check the authenticated teacher/class or student
membership; client-supplied student identities are never trusted.
"""
import re
import uuid
from datetime import datetime, timezone

from .identity import IdentityError


ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
REQUEST_ID_RE = re.compile(r"^[A-Fa-f0-9-]{32,36}$")
SUBJECT_CODE_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
MAX_PROMPT = 2000
MAX_ANSWER = 10000
MAX_MEMO = 500
EVENT_PAGE_SIZE = 100
MAX_EVENTS_PER_SESSION = 5000


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


def _text(value, label, limit, *, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _id(value, label):
    value = _text(value, label, 128)
    if not ID_RE.fullmatch(value):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


class ClassroomDiagnosticsService:
    """Firestore-backed, class-isolated live formative diagnosis."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

    def _teacher_uid(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        teacher = self.db.collection("teachers").document(actor["id"]).get()
        row = teacher.to_dict() if teacher.exists else None
        uid = row.get("uid") if row else None
        if not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid

    def _authorize_teacher(self, actor, class_id, action="read", subject=None):
        uid = self._teacher_uid(actor)
        return self.identity.authorize_teacher_class(uid, class_id, action=action, subject=subject)

    def _authorize_teacher_session(self, actor, class_id, session, action="read"):
        # A subject-scoped co-teacher must be allowed for every subject ever
        # used in this session; otherwise a subject change could expose earlier
        # responses from a subject outside that teacher's grant.
        subjects = session.get("subject_history")
        if not isinstance(subjects, list) or not subjects:
            subjects = [session.get("subject_code")]
        subjects = list(dict.fromkeys(code for code in [*subjects, session.get("subject_code")]
                                      if isinstance(code, str) and code))
        room = None
        for subject in subjects:
            room = self._authorize_teacher(actor, class_id, action, subject=subject)
        if room is None:
            room = self._authorize_teacher(actor, class_id, action)
        return room

    def _authorize_student(self, actor, class_id):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 로그인이 필요합니다.", 403, "STUDENT_REQUIRED")
        profile = self.identity.authorize_student_class(actor["id"], class_id)
        member = self.db.collection("classMemberships").document(f"{class_id}__{actor['id']}").get()
        return profile, (member.to_dict() or {}) if member.exists else {}

    @staticmethod
    def _public_session(row, class_name=""):
        if not row:
            return None
        return {
            "id": row.get("id"), "class_id": row.get("class_id"), "class_name": class_name,
            "status": row.get("status"), "subject_code": row.get("subject_code", ""),
            "subject": row.get("subject", ""), "prompt": row.get("prompt", ""),
            "started_at": _iso(row.get("started_at")), "ended_at": _iso(row.get("ended_at")),
            "event_sequence": int(row.get("event_sequence") or 0),
        }

    def get_state(self, actor, class_id=None):
        if not isinstance(actor, dict) or not actor.get("role"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        if actor["role"] == "teacher":
            class_id = _id(class_id, "학급")
            pointer = self.db.collection("classroomDiagnosticClassState").document(class_id).get()
            state = pointer.to_dict() if pointer.exists else {}
            session_id = state.get("active_session_id") or state.get("last_session_id")
            session = self.db.collection("classroomDiagnosticSessions").document(session_id).get() if session_id else None
            row = session.to_dict() if session and session.exists else None
            room = (self._authorize_teacher_session(actor, class_id, row)
                    if row else self._authorize_teacher(actor, class_id, "read"))
            return {"active": bool(row and row.get("status") == "active"),
                    "session": self._public_session(row, (room or {}).get("name", ""))}

        if actor["role"] != "student":
            raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")
        rows = []
        memberships = self.db.collection("classMemberships").where("student_id", "==", actor["id"]).stream()
        for membership in memberships:
            member = membership.to_dict() or {}
            class_id = member.get("class_id")
            if member.get("active") is not True or not isinstance(class_id, str):
                continue
            try:
                self._authorize_student(actor, class_id)
            except IdentityError as error:
                if error.status in {403, 404}:
                    continue
                raise
            room_snap = self.db.collection("classes").document(class_id).get()
            room = room_snap.to_dict() if room_snap.exists else {}
            pointer = self.db.collection("classroomDiagnosticClassState").document(class_id).get()
            state = pointer.to_dict() if pointer.exists else {}
            session_id = state.get("active_session_id")
            if not session_id:
                continue
            session_snap = self.db.collection("classroomDiagnosticSessions").document(session_id).get()
            session = session_snap.to_dict() if session_snap.exists else None
            if session and session.get("status") == "active" and session.get("class_id") == class_id:
                rows.append(self._public_session(session, (room or {}).get("name", "")))
        rows.sort(key=lambda item: (item.get("class_name", "").casefold(), item["class_id"]))
        return rows

    def _event_ref(self, session_id, sequence):
        return self.db.collection("classroomDiagnosticEvents").document(f"{session_id}__{sequence:012d}")

    def _next_event(self, tx, session_ref, session, event_type, details, actor_id,
                    target_id=None, session_updates=None):
        sequence = int(session.get("event_sequence") or 0) + 1
        if sequence > MAX_EVENTS_PER_SESSION:
            raise IdentityError("이 수업 진단의 실시간 기록 한도에 도달했습니다. 새 수업을 시작해 주세요.",
                                409, "DIAGNOSTIC_EVENT_LIMIT")
        now = _now()
        event = {"id": sequence, "sequence": sequence, "session_id": session["id"],
                 "class_id": session["class_id"], "type": event_type, "created_at": now,
                 "actor_id": actor_id, **details}
        if target_id:
            event["target_student_id"] = target_id
        tx.update(session_ref, {"event_sequence": sequence, "updated_at": now, **(session_updates or {})})
        tx.create(self._event_ref(session["id"], sequence), event)
        return sequence

    def start_session(self, actor, payload):
        class_id = _id(payload.get("class_id"), "학급")
        subject_code = _text(payload.get("subject_code"), "교과 코드", 40)
        if not SUBJECT_CODE_RE.fullmatch(subject_code):
            raise IdentityError("교과 코드를 확인해 주세요.", 400, "INVALID_REQUEST")
        subject = _text(payload.get("subject"), "교과", 80)
        prompt = _text(payload.get("prompt"), "진단 질문", MAX_PROMPT)
        self._authorize_teacher(actor, class_id, "assign", subject=subject_code)
        now = _now(); session_id = uuid.uuid4().hex
        row = {"id": session_id, "class_id": class_id, "teacher_id": actor["id"],
               "status": "active", "subject_code": subject_code, "subject": subject,
               "subject_history": [subject_code], "prompt": prompt, "event_sequence": 0,
               "started_at": now, "ended_at": None, "updated_at": now}
        pointer_ref = self.db.collection("classroomDiagnosticClassState").document(class_id)
        session_ref = self.db.collection("classroomDiagnosticSessions").document(session_id)
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        transaction = self.db.transaction()

        @self.identity._transactional
        def create(tx):
            pointer_snap = pointer_ref.get(transaction=tx)
            pointer = pointer_snap.to_dict() if pointer_snap.exists else {}
            existing_id = pointer.get("active_session_id")
            existing = None
            if existing_id:
                existing_snap = self.db.collection("classroomDiagnosticSessions").document(existing_id).get(transaction=tx)
                existing = existing_snap.to_dict() if existing_snap.exists else None
            if existing and existing.get("status") == "active":
                raise IdentityError("이미 진행 중인 수업 진단이 있습니다. 먼저 종료해 주세요.", 409, "DIAGNOSTIC_ALREADY_ACTIVE")
            tx.create(session_ref, row)
            tx.set(pointer_ref, {"class_id": class_id, "active_session_id": session_id,
                                 "last_session_id": session_id, "updated_at": now})
            tx.create(audit_ref, {"actor_id": actor["id"], "action": "diagnostic_session_start",
                                  "target_type": "class", "target_id": class_id,
                                  "details": {"session_id": session_id}, "created_at": now})

        create(transaction)
        return {"active": True, "session": self._public_session(row)}

    def end_session(self, actor, payload):
        class_id = _id(payload.get("class_id"), "학급")
        session_id = _id(payload.get("session_id"), "수업 진단")
        pointer_ref = self.db.collection("classroomDiagnosticClassState").document(class_id)
        session_ref = self.db.collection("classroomDiagnosticSessions").document(session_id)
        snapshot = session_ref.get(); initial = snapshot.to_dict() if snapshot.exists else None
        if not initial or initial.get("class_id") != class_id:
            raise IdentityError("수업 진단을 찾을 수 없습니다.", 404, "DIAGNOSTIC_NOT_FOUND")
        self._authorize_teacher_session(actor, class_id, initial, "assign")
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        transaction = self.db.transaction()

        @self.identity._transactional
        def finish(tx):
            pointer_snap = pointer_ref.get(transaction=tx); session_snap = session_ref.get(transaction=tx)
            pointer = pointer_snap.to_dict() if pointer_snap.exists else {}
            session = session_snap.to_dict() if session_snap.exists else None
            if not session or session.get("class_id") != class_id or session.get("status") != "active" or pointer.get("active_session_id") != session_id:
                raise IdentityError("진행 중인 수업 진단을 찾을 수 없습니다.", 409, "DIAGNOSTIC_NOT_ACTIVE")
            now = _now()
            self._next_event(tx, session_ref, session, "SESSION_ENDED", {}, actor["id"],
                             session_updates={"status": "ended", "ended_at": now})
            tx.set(pointer_ref, {"class_id": class_id, "active_session_id": None,
                                 "last_session_id": session_id, "updated_at": now})
            tx.create(audit_ref, {"actor_id": actor["id"], "action": "diagnostic_session_end",
                                  "target_type": "class", "target_id": class_id,
                                  "details": {"session_id": session_id}, "created_at": now})

        finish(transaction)
        final = session_ref.get().to_dict()
        return {"active": False, "session": self._public_session(final)}

    def change_subject(self, actor, payload):
        class_id = _id(payload.get("class_id"), "학급")
        session_id = _id(payload.get("session_id"), "수업 진단")
        subject_code = _text(payload.get("subject_code"), "교과 코드", 40)
        if not SUBJECT_CODE_RE.fullmatch(subject_code):
            raise IdentityError("교과 코드를 확인해 주세요.", 400, "INVALID_REQUEST")
        subject = _text(payload.get("subject"), "교과", 80)
        prompt = _text(payload.get("prompt"), "진단 질문", MAX_PROMPT)
        session_ref = self.db.collection("classroomDiagnosticSessions").document(session_id)
        initial_snap = session_ref.get(); initial = initial_snap.to_dict() if initial_snap.exists else None
        if not initial or initial.get("class_id") != class_id or initial.get("status") != "active":
            raise IdentityError("진행 중인 수업 진단을 찾을 수 없습니다.", 409, "DIAGNOSTIC_NOT_ACTIVE")
        self._authorize_teacher_session(actor, class_id, initial, "assign")
        self._authorize_teacher(actor, class_id, "assign", subject=subject_code)
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        transaction = self.db.transaction()
        result = {"event_id": None}

        @self.identity._transactional
        def update(tx):
            snap = session_ref.get(transaction=tx); session = snap.to_dict() if snap.exists else None
            if not session or session.get("class_id") != class_id or session.get("status") != "active":
                raise IdentityError("진행 중인 수업 진단을 찾을 수 없습니다.", 409, "DIAGNOSTIC_NOT_ACTIVE")
            now = _now()
            history = list(session.get("subject_history") or [session.get("subject_code")])
            if subject_code not in history:
                history.append(subject_code)
            result["event_id"] = self._next_event(
                tx, session_ref, session, "CHANGE_SUBJECT",
                {"subject_code": subject_code, "subject": subject, "prompt": prompt}, actor["id"],
                session_updates={"subject_code": subject_code, "subject": subject,
                                 "prompt": prompt, "subject_history": history})
            tx.create(audit_ref, {"actor_id": actor["id"], "action": "diagnostic_subject_change",
                                  "target_type": "class", "target_id": class_id,
                                  "details": {"session_id": session_id, "subject_code": subject_code}, "created_at": now})

        update(transaction)
        return {"saved": True, "subject_code": subject_code, "subject": subject,
                "prompt": prompt, **result}

    def submit(self, actor, payload):
        class_id = _id(payload.get("class_id"), "학급")
        session_id = _id(payload.get("session_id"), "수업 진단")
        request_id = _text(payload.get("request_id"), "제출 요청 ID", 36)
        if not REQUEST_ID_RE.fullmatch(request_id):
            raise IdentityError("제출 요청 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        answer = _text(payload.get("answer"), "생각", MAX_ANSWER)
        profile, member = self._authorize_student(actor, class_id)
        session_ref = self.db.collection("classroomDiagnosticSessions").document(session_id)
        pointer_ref = self.db.collection("classroomDiagnosticClassState").document(class_id)
        submission_id = f"{session_id}__{actor['id']}"
        submission_ref = self.db.collection("classroomDiagnosticSubmissions").document(submission_id)
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        transaction = self.db.transaction(); result = {}

        @self.identity._transactional
        def save(tx):
            session_snap = session_ref.get(transaction=tx); pointer_snap = pointer_ref.get(transaction=tx)
            existing_snap = submission_ref.get(transaction=tx)
            session = session_snap.to_dict() if session_snap.exists else None
            pointer = pointer_snap.to_dict() if pointer_snap.exists else {}
            existing = existing_snap.to_dict() if existing_snap.exists else None
            if (not session or session.get("class_id") != class_id or session.get("status") != "active"
                    or pointer.get("active_session_id") != session_id):
                raise IdentityError("선생님이 진행 중인 수업 진단이 아닙니다.", 409, "DIAGNOSTIC_NOT_ACTIVE")
            if existing and existing.get("request_id") == request_id:
                result.update({"accepted": True, "duplicate": True, "revision": existing.get("revision", 1),
                               "submitted_at": _iso(existing.get("submitted_at"))})
                return
            now = _now(); revision = int((existing or {}).get("revision") or 0) + 1
            row = {"id": submission_id, "class_id": class_id, "session_id": session_id,
                   "student_id": actor["id"], "student_name": profile.get("name", actor.get("name", "학생")),
                   "number": member.get("number", ""), "subject_code": session["subject_code"],
                   "subject": session["subject"], "prompt_snapshot": session["prompt"],
                   "answer": answer, "revision": revision, "request_id": request_id,
                   "submitted_at": now, "resolved": bool((existing or {}).get("resolved", False)),
                   "teacher_memo": (existing or {}).get("teacher_memo", ""),
                   "resolved_at": (existing or {}).get("resolved_at"),
                   "resolved_by": (existing or {}).get("resolved_by")}
            tx.set(submission_ref, row)
            sequence = self._next_event(tx, session_ref, session, "STUDENT_SUBMIT",
                                        {"submission_id": submission_id, "student_id": actor["id"],
                                         "revision": revision}, actor["id"])
            tx.create(audit_ref, {"actor_id": actor["id"], "action": "diagnostic_submit",
                                  "target_type": "class", "target_id": class_id,
                                  "details": {"session_id": session_id, "revision": revision}, "created_at": now})
            result.update({"accepted": True, "duplicate": False, "revision": revision,
                           "submitted_at": now.isoformat(), "event_id": sequence})

        save(transaction)
        return result

    def resolve(self, actor, payload):
        class_id = _id(payload.get("class_id"), "학급")
        session_id = _id(payload.get("session_id"), "수업 진단")
        student_id = _id(payload.get("student_id"), "학생")
        memo = _text(payload.get("memo", ""), "지도 메모", MAX_MEMO, required=False)
        self.identity.authorize_student_class(student_id, class_id)
        session_ref = self.db.collection("classroomDiagnosticSessions").document(session_id)
        pointer_ref = self.db.collection("classroomDiagnosticClassState").document(class_id)
        submission_ref = self.db.collection("classroomDiagnosticSubmissions").document(f"{session_id}__{student_id}")
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        initial_snap = session_ref.get(); initial = initial_snap.to_dict() if initial_snap.exists else None
        if not initial or initial.get("class_id") != class_id:
            raise IdentityError("수업 진단을 찾을 수 없습니다.", 404, "DIAGNOSTIC_NOT_FOUND")
        self._authorize_teacher_session(actor, class_id, initial, "assign")
        transaction = self.db.transaction()
        result = {"event_id": None}

        @self.identity._transactional
        def apply(tx):
            pointer_snap = pointer_ref.get(transaction=tx); session_snap = session_ref.get(transaction=tx); submission_snap = submission_ref.get(transaction=tx)
            pointer = pointer_snap.to_dict() if pointer_snap.exists else {}
            session = session_snap.to_dict() if session_snap.exists else None
            submission = submission_snap.to_dict() if submission_snap.exists else None
            if not session or session.get("class_id") != class_id or session.get("status") != "active" or pointer.get("active_session_id") != session_id:
                raise IdentityError("진행 중인 수업 진단을 찾을 수 없습니다.", 409, "DIAGNOSTIC_NOT_ACTIVE")
            if not submission:
                raise IdentityError("학생 제출을 찾을 수 없습니다.", 404, "DIAGNOSTIC_SUBMISSION_NOT_FOUND")
            now = _now()
            tx.update(submission_ref, {"resolved": True, "teacher_memo": memo,
                                       "resolved_at": now, "resolved_by": actor["id"]})
            result["event_id"] = self._next_event(
                tx, session_ref, session, "TEACHER_RESOLVED",
                {"student_id": student_id, "memo": memo}, actor["id"], student_id)
            tx.create(audit_ref, {"actor_id": actor["id"], "action": "diagnostic_resolve",
                                  "target_type": "class", "target_id": class_id,
                                  "details": {"session_id": session_id, "student_id": student_id}, "created_at": now})

        apply(transaction)
        return {"resolved": True, **result}

    def get_submissions(self, actor, class_id, session_id):
        class_id = _id(class_id, "학급"); session_id = _id(session_id, "수업 진단")
        session_snap = self.db.collection("classroomDiagnosticSessions").document(session_id).get()
        session = session_snap.to_dict() if session_snap.exists else None
        if not session or session.get("class_id") != class_id:
            raise IdentityError("수업 진단을 찾을 수 없습니다.", 404, "DIAGNOSTIC_NOT_FOUND")
        if actor.get("role") == "teacher":
            self._authorize_teacher_session(actor, class_id, session, "read")
            rows = [snap.to_dict() or {} for snap in self.db.collection("classroomDiagnosticSubmissions").where("session_id", "==", session_id).stream()]
            rows.sort(key=lambda row: (_iso(row.get("submitted_at")) or "", row.get("number", "")))
        elif actor.get("role") == "student":
            self._authorize_student(actor, class_id)
            row_snap = self.db.collection("classroomDiagnosticSubmissions").document(f"{session_id}__{actor['id']}").get()
            rows = [row_snap.to_dict() or {}] if row_snap.exists else []
        else:
            raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")
        public_rows = [{"id": row.get("id"), "student_id": row.get("student_id"),
                        "name": row.get("student_name", "학생"), "number": row.get("number", ""),
                        "answer": row.get("answer", ""), "revision": row.get("revision", 1),
                        "subject": row.get("subject", ""), "prompt_snapshot": row.get("prompt_snapshot", ""),
                        "submitted_at": _iso(row.get("submitted_at")), "resolved": bool(row.get("resolved")),
                        "teacher_memo": row.get("teacher_memo", ""), "resolved_at": _iso(row.get("resolved_at"))}
                       for row in rows]
        return {"session": self._public_session(session), "submissions": public_rows}

    def get_events(self, actor, class_id, session_id, since):
        class_id = _id(class_id, "학급"); session_id = _id(session_id, "수업 진단")
        try:
            since = max(0, int(since))
        except (TypeError, ValueError, OverflowError):
            raise IdentityError("이벤트 번호를 확인해 주세요.", 400, "INVALID_CURSOR") from None
        if since > 2**53:
            raise IdentityError("이벤트 번호를 확인해 주세요.", 400, "INVALID_CURSOR")
        session_snap = self.db.collection("classroomDiagnosticSessions").document(session_id).get()
        session = session_snap.to_dict() if session_snap.exists else None
        if not session or session.get("class_id") != class_id:
            raise IdentityError("수업 진단을 찾을 수 없습니다.", 404, "DIAGNOSTIC_NOT_FOUND")
        is_teacher = actor.get("role") == "teacher"
        if is_teacher:
            self._authorize_teacher_session(actor, class_id, session, "read")
        elif actor.get("role") == "student":
            self._authorize_student(actor, class_id)
        else:
            raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")
        query = (self.db.collection("classroomDiagnosticEvents")
                 .where("session_id", "==", session_id)
                 .where("sequence", ">", since)
                 .order_by("sequence")
                 .limit(EVENT_PAGE_SIZE))
        events = []; fetched = []
        for snap in query.stream():
            row = snap.to_dict() or {}
            fetched.append(row)
            if not is_teacher and not (
                row.get("type") == "CHANGE_SUBJECT"
                or row.get("type") == "SESSION_ENDED"
                or (row.get("type") == "TEACHER_RESOLVED" and row.get("target_student_id") == actor["id"])
            ):
                continue
            events.append({"id": int(row.get("sequence") or row.get("id") or 0),
                           "type": row.get("type"), "subject_code": row.get("subject_code"),
                           "subject": row.get("subject"), "prompt": row.get("prompt"),
                           "student_id": row.get("student_id") if is_teacher else None,
                           "submission_id": row.get("submission_id") if is_teacher else None,
                           "revision": row.get("revision") if is_teacher else None,
                           "memo": row.get("memo") if row.get("target_student_id") == actor.get("id") or is_teacher else None,
                           "created_at": _iso(row.get("created_at"))})
        events.sort(key=lambda item: item["id"])
        next_cursor = (int(fetched[-1].get("sequence") or 0) if len(fetched) >= EVENT_PAGE_SIZE
                       else int(session.get("event_sequence") or since))
        next_cursor = max(since, next_cursor)
        return {"events": events, "next_cursor": next_cursor, "active": session.get("status") == "active"}

    def message(self, actor, payload):
        message_type = payload.get("type")
        if message_type == "CHANGE_SUBJECT":
            return self.change_subject(actor, payload)
        if message_type == "TEACHER_RESOLVED":
            return self.resolve(actor, payload)
        raise IdentityError("허용하지 않는 진단 메시지 종류입니다.", 400, "INVALID_MESSAGE_TYPE")
