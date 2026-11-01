"""Socratic Student AI Tutor service (B15).

Teacher-controlled, guided dialogue with strict anti-solution guardrails (E13).

Design Principles & Invariants:
1. Anti-Solution Guardrail: The AI tutor NEVER provides direct answers or writes
   essays on behalf of students. When answers are demanded, it redirects to thinking.
2. 3-Stage Socratic Ladder:
   - Stage 1: Inquiry & condition exploration
   - Stage 2: Concept clues & prerequisite recall
   - Stage 3: Strategy scaffolding & progressive reasoning
3. Teacher Control & Kill Switch: The teacher sets activity objectives, max turns
   (3-15, default 10), and can pause or close the session at any time.
4. Privacy & Safe Mock Engine: Student PII (name, number, school) is strictly excluded
   from prompts. Default operation uses an offline Mock Socratic Engine.
5. AI Promise Gate: Students must acknowledge the classroom AI promise before starting.
6. Post-Tutoring Reflection: Students summarize what they learned before completion.
7. Retention & Immediate Deletion: Conversations are kept class-private for teacher
   review; the teacher can purge any session immediately.
8. No clinical, risk score, crisis detection or diagnosis functionality.
"""
from datetime import datetime, timezone
import re
import uuid
from typing import Any, Dict, List, Optional

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text

ACTIVITIES = "aiTutoringActivities"
SESSIONS = "aiTutoringSessions"

MAX_TURNS_LIMIT = 15
DEFAULT_MAX_TURNS = 10
MAX_REFLECTION_LENGTH = 500
MAX_MESSAGE_LENGTH = 1000

SOLUTION_REQUEST_PATTERNS = [
    r"정답.*(알려|말해|뭐야|줘|가르쳐)",
    r"답.*(알려|말해|뭐야|줘|가르쳐)",
    r"풀어.*줘",
    r"대신.*(써|작성|해)",
    r"정답이.*뭐",
    r"답이.*뭐",
    r"답을.*알려",
    r"정답을.*알려",
    r"과제.*써줘",
]


def _now():
    return datetime.now(timezone.utc)


def _revision(value: Any) -> int:
    if type(value) is not int or value < 0:
        raise IdentityError("버전 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


class MockSocraticTutor:
    """Offline Socratic dialogue engine for elementary students."""

    @staticmethod
    def generate_response(topic: str, turn: int, message: str) -> str:
        msg = message.strip().casefold()
        for pat in SOLUTION_REQUEST_PATTERNS:
            if re.search(pat, msg):
                return (
                    "생각쑥쑥 AI 튜터는 스스로 생각하는 과정을 돕는 친구예요. 정답을 바로 알려줄 수는 없어요. "
                    "먼저 문제에서 묻고 있는 조건이나 궁금한 점을 한 가지 이야기해 볼까요?"
                )

        if turn <= 2:
            return (
                f"좋은 질문이에요! '{topic}'을(를) 탐구할 때, "
                "문제에서 가장 먼저 눈에 띄는 단서나 조건은 무엇인가요? 생각나는 대로 편하게 적어 보세요."
            )
        elif turn <= 4:
            return (
                f"맞아요, 생각의 방향이 아주 좋아요! 수업 시간에 배운 '{topic}' 관련 개념을 떠올려 보세요. "
                "어떤 원리나 공식을 이용해 볼 수 있을까요? 힌트를 활용해 보세요."
            )
        else:
            return (
                f"정말 훌륭해요! 이제 해결 전략을 마무리해 볼까요? "
                "단계별로 어떤 순서로 풀어나가면 좋을지 스스로 정리해 보세요."
            )


class StudentAiTutoringService:
    """Service managing guarded student AI tutoring sessions."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

    # -- Guards ---------------------------------------------------------------

    def _teacher_id(self, actor: Dict[str, Any]) -> str:
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        return str(actor["id"])

    def _teacher_uid(self, actor: Dict[str, Any]) -> str:
        tid = self._teacher_id(actor)
        profile = self.db.collection("teachers").document(tid).get()
        uid = (profile.to_dict() or {}).get("uid") if profile.exists else None
        return uid or tid

    def _require_teacher_class(self, actor: Dict[str, Any], class_id: str, action: str = "assign") -> str:
        class_id = _safe_id(class_id, "학급 ID")
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action=action)
        return class_id

    def _require_student_class(self, actor: Dict[str, Any], class_id: str) -> str:
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "STUDENT_REQUIRED")
        class_id = _safe_id(class_id, "학급 ID")
        self.identity.authorize_student_class(actor["id"], class_id)
        return class_id

    def _audit(self, actor_id: str, action: str, target_type: str, target_id: str, details: Optional[Dict[str, Any]] = None):
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "created_at": _now(),
        })

    def _check_ai_promise(self, class_id: str, student_id: str):
        ack_snap = self.db.collection("studentAiAcknowledgments").document(f"{class_id}__{student_id}").get()
        if not ack_snap.exists:
            raise IdentityError("AI 튜터를 이용하기 전에 먼저 학급의 'AI 약속'을 확인하고 서약해 주세요.",
                                403, "AI_PROMISE_REQUIRED")

    # -- Activity Management (Teacher) ----------------------------------------

    def list_activities(self, actor: Dict[str, Any], class_id: Optional[str] = None) -> List[Dict[str, Any]]:
        role = actor.get("role")
        if role == "teacher":
            teacher_id = self._teacher_id(actor)
            query = self.db.collection(ACTIVITIES).where("owner_id", "==", teacher_id)
            if class_id:
                query = query.where("class_id", "==", _safe_id(class_id, "학급 ID"))
            activities = []
            for snap in query.stream():
                doc = snap.to_dict() or {}
                activities.append({
                    "id": snap.id,
                    "class_id": doc.get("class_id", ""),
                    "title": doc.get("title", ""),
                    "topic": doc.get("topic", ""),
                    "max_turns": doc.get("max_turns", DEFAULT_MAX_TURNS),
                    "status": doc.get("status", "active"),
                    "created_at": _iso(doc.get("created_at")),
                    "updated_at": _iso(doc.get("updated_at")),
                })
            activities.sort(key=lambda a: str(a.get("created_at") or ""), reverse=True)
            return activities

        elif role == "student":
            if not class_id:
                raise IdentityError("학급 ID를 지정해 주세요.", 400, "CLASS_ID_REQUIRED")
            self._require_student_class(actor, class_id)
            activities = []
            for snap in self.db.collection(ACTIVITIES).where("class_id", "==", class_id).where("status", "in", ["active", "paused"]).stream():
                doc = snap.to_dict() or {}
                activities.append({
                    "id": snap.id,
                    "title": doc.get("title", ""),
                    "topic": doc.get("topic", ""),
                    "max_turns": doc.get("max_turns", DEFAULT_MAX_TURNS),
                    "status": doc.get("status", "active"),
                })
            return activities

        raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

    def get_activity_detail(self, actor: Dict[str, Any], activity_id: str) -> Dict[str, Any]:
        activity_id = _safe_id(activity_id, "활동 ID")
        snap = self.db.collection(ACTIVITIES).document(activity_id).get()
        if not snap.exists:
            raise IdentityError("튜터링 활동을 찾을 수 없습니다.", 404, "NOT_FOUND")
        doc = snap.to_dict() or {}

        if actor.get("role") == "teacher":
            self._require_teacher_class(actor, doc.get("class_id", ""), action="read")
            # Include student participation counts
            sessions = []
            for s_snap in self.db.collection(SESSIONS).where("activity_id", "==", activity_id).stream():
                s_doc = s_snap.to_dict() or {}
                sessions.append({
                    "student_id": s_doc.get("student_id"),
                    "turn_count": s_doc.get("turn_count", 0),
                    "status": s_doc.get("status", "in_progress"),
                    "has_reflection": bool(s_doc.get("reflection")),
                    "teacher_reviewed": s_doc.get("teacher_reviewed", False),
                    "updated_at": _iso(s_doc.get("updated_at")),
                })
            return {
                "id": snap.id,
                "class_id": doc.get("class_id", ""),
                "title": doc.get("title", ""),
                "topic": doc.get("topic", ""),
                "instructions": doc.get("instructions", ""),
                "max_turns": doc.get("max_turns", DEFAULT_MAX_TURNS),
                "status": doc.get("status", "active"),
                "sessions": sessions,
                "revision": doc.get("revision", 0),
                "created_at": _iso(doc.get("created_at")),
                "updated_at": _iso(doc.get("updated_at")),
            }

        elif actor.get("role") == "student":
            self._require_student_class(actor, doc.get("class_id", ""))
            return {
                "id": snap.id,
                "class_id": doc.get("class_id", ""),
                "title": doc.get("title", ""),
                "topic": doc.get("topic", ""),
                "instructions": doc.get("instructions", ""),
                "max_turns": doc.get("max_turns", DEFAULT_MAX_TURNS),
                "status": doc.get("status", "active"),
            }

        raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

    def save_activity(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        title = _text(payload.get("title"), "활동 제목", 100)
        topic = _text(payload.get("topic"), "학습 주제/개념", 200)
        instructions = _text(payload.get("instructions") or "", "학습 안내", 500, required=False)

        max_turns = payload.get("max_turns", DEFAULT_MAX_TURNS)
        try:
            max_turns = int(max_turns)
            if max_turns < 3 or max_turns > MAX_TURNS_LIMIT:
                max_turns = DEFAULT_MAX_TURNS
        except (ValueError, TypeError):
            max_turns = DEFAULT_MAX_TURNS

        status = payload.get("status", "active")
        if status not in ("active", "paused", "closed"):
            status = "active"

        now = _now()
        activity_id = payload.get("activity_id")

        if activity_id:
            activity_id = _safe_id(activity_id, "활동 ID")
            ref = self.db.collection(ACTIVITIES).document(activity_id)
            snap = ref.get()
            if not snap.exists:
                raise IdentityError("수정할 활동을 찾을 수 없습니다.", 404, "NOT_FOUND")
            existing = snap.to_dict() or {}
            if existing.get("owner_id") != teacher_id:
                raise IdentityError("본인의 활동만 수정할 수 있습니다.", 403, "ACTIVITY_ACCESS_DENIED")
            expected_rev = _revision(payload.get("expected_revision"))
            current_rev = existing.get("revision", 0)
            if current_rev != expected_rev:
                raise IdentityError("다른 창에서 먼저 수정되었습니다. 새로고침 후 다시 시도해 주세요.",
                                    409, "AI_TUTOR_REVISION_CONFLICT")
            revision = current_rev + 1
            doc = {
                **existing,
                "title": title,
                "topic": topic,
                "instructions": instructions,
                "max_turns": max_turns,
                "status": status,
                "revision": revision,
                "updated_at": now,
            }
            ref.set(doc)
            self._audit(teacher_id, "ai_tutoring_activity_update", "activity", activity_id, {"status": status})
        else:
            activity_id = uuid.uuid4().hex
            ref = self.db.collection(ACTIVITIES).document(activity_id)
            revision = 0
            doc = {
                "id": activity_id,
                "class_id": class_id,
                "owner_id": teacher_id,
                "title": title,
                "topic": topic,
                "instructions": instructions,
                "max_turns": max_turns,
                "status": status,
                "provider": "mock",
                "revision": revision,
                "created_at": now,
                "updated_at": now,
            }
            ref.set(doc)
            self._audit(teacher_id, "ai_tutoring_activity_create", "activity", activity_id)

        return {"id": activity_id, "title": title, "status": status, "revision": revision}

    # -- Student Dialogue Flow ------------------------------------------------

    def start_session(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        activity_id = _safe_id(payload.get("activity_id"), "활동 ID")
        act_snap = self.db.collection(ACTIVITIES).document(activity_id).get()
        if not act_snap.exists:
            raise IdentityError("튜터링 활동을 찾을 수 없습니다.", 404, "NOT_FOUND")
        act_doc = act_snap.to_dict() or {}

        class_id = act_doc.get("class_id", "")
        self._require_student_class(actor, class_id)
        student_id = str(actor["id"])

        if act_doc.get("status") == "paused":
            raise IdentityError("선생님이 AI 튜터 이용을 잠시 멈췄습니다. 선생님의 안내를 기다려 주세요.",
                                400, "ACTIVITY_PAUSED")
        if act_doc.get("status") == "closed":
            raise IdentityError("종료된 튜터링 활동입니다.", 400, "ACTIVITY_CLOSED")

        # Check AI Promise
        self._check_ai_promise(class_id, student_id)

        session_id = f"{activity_id}__{student_id}"
        sess_ref = self.db.collection(SESSIONS).document(session_id)
        sess_snap = sess_ref.get()

        now = _now()
        if sess_snap.exists:
            sess_doc = sess_snap.to_dict() or {}
            return {
                "session_id": session_id,
                "activity_id": activity_id,
                "turn_count": sess_doc.get("turn_count", 0),
                "max_turns": act_doc.get("max_turns", DEFAULT_MAX_TURNS),
                "status": sess_doc.get("status", "in_progress"),
                "messages": sess_doc.get("messages", []),
                "has_reflection": bool(sess_doc.get("reflection")),
            }

        # Initialize new session with welcome message
        welcome_text = (
            f"안녕! 오늘은 '{act_doc.get('topic', '학습 주제')}'에 대해 함께 생각해보는 시간이야. "
            "문제를 풀다가 궁금한 점이나 헷갈리는 부분을 자유롭게 질문해 줘. "
            "정답을 바로 알려주는 대신, 네가 스스로 정답을 찾을 수 있도록 친절히 도와줄게!"
        )
        initial_messages = [{
            "role": "tutor",
            "text": welcome_text,
            "created_at": _iso(now),
        }]
        sess_doc = {
            "id": session_id,
            "activity_id": activity_id,
            "class_id": class_id,
            "student_id": student_id,
            "turn_count": 0,
            "messages": initial_messages,
            "status": "in_progress",
            "reflection": "",
            "reflection_submitted_at": None,
            "teacher_reviewed": False,
            "teacher_comment": "",
            "revision": 0,
            "created_at": now,
            "updated_at": now,
        }
        sess_ref.set(sess_doc)
        return {
            "session_id": session_id,
            "activity_id": activity_id,
            "turn_count": 0,
            "max_turns": act_doc.get("max_turns", DEFAULT_MAX_TURNS),
            "status": "in_progress",
            "messages": initial_messages,
            "has_reflection": False,
        }

    def chat(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        activity_id = _safe_id(payload.get("activity_id"), "활동 ID")
        message_text = _text(payload.get("message"), "질문 내용", MAX_MESSAGE_LENGTH)

        act_snap = self.db.collection(ACTIVITIES).document(activity_id).get()
        if not act_snap.exists:
            raise IdentityError("튜터링 활동을 찾을 수 없습니다.", 404, "NOT_FOUND")
        act_doc = act_snap.to_dict() or {}
        class_id = act_doc.get("class_id", "")
        self._require_student_class(actor, class_id)
        student_id = str(actor["id"])

        if act_doc.get("status") == "paused":
            raise IdentityError("선생님이 AI 튜터 이용을 잠시 멈췄습니다. 선생님의 안내를 기다려 주세요.",
                                400, "ACTIVITY_PAUSED")
        if act_doc.get("status") == "closed":
            raise IdentityError("종료된 튜터링 활동입니다.", 400, "ACTIVITY_CLOSED")

        self._check_ai_promise(class_id, student_id)

        session_id = f"{activity_id}__{student_id}"
        sess_ref = self.db.collection(SESSIONS).document(session_id)
        sess_snap = sess_ref.get()
        if not sess_snap.exists:
            raise IdentityError("진행 중인 세션이 없습니다. 먼저 세션을 시작해 주세요.", 404, "SESSION_NOT_FOUND")
        sess_doc = sess_snap.to_dict() or {}

        if sess_doc.get("status") == "completed":
            raise IdentityError("이미 성찰 제출이 완료된 세션입니다.", 400, "SESSION_COMPLETED")

        max_turns = act_doc.get("max_turns", DEFAULT_MAX_TURNS)
        current_turns = sess_doc.get("turn_count", 0)
        if current_turns >= max_turns:
            raise IdentityError(
                f"정해진 대화 횟수(최대 {max_turns}회)를 모두 사용했습니다. 이제 '배움 성찰'을 작성하여 제출해 주세요.",
                400, "MAX_TURNS_REACHED"
            )

        now = _now()
        new_turn = current_turns + 1

        # Generate Socratic response (Mock engine ensures offline safety & anti-solution)
        topic = act_doc.get("topic", "학습 내용")
        tutor_response = MockSocraticTutor.generate_response(topic, new_turn, message_text)

        messages = list(sess_doc.get("messages", []))
        messages.append({"role": "student", "text": message_text, "created_at": _iso(now)})
        messages.append({"role": "tutor", "text": tutor_response, "created_at": _iso(now)})

        new_doc = {
            **sess_doc,
            "turn_count": new_turn,
            "messages": messages,
            "revision": sess_doc.get("revision", 0) + 1,
            "updated_at": now,
        }
        sess_ref.set(new_doc)

        return {
            "turn_count": new_turn,
            "max_turns": max_turns,
            "response": tutor_response,
            "is_last_turn": (new_turn >= max_turns),
        }

    def submit_reflection(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        activity_id = _safe_id(payload.get("activity_id"), "활동 ID")
        reflection = _text(payload.get("reflection"), "배움 성찰", MAX_REFLECTION_LENGTH)

        act_snap = self.db.collection(ACTIVITIES).document(activity_id).get()
        if not act_snap.exists:
            raise IdentityError("튜터링 활동을 찾을 수 없습니다.", 404, "NOT_FOUND")
        act_doc = act_snap.to_dict() or {}
        class_id = act_doc.get("class_id", "")
        self._require_student_class(actor, class_id)
        student_id = str(actor["id"])

        session_id = f"{activity_id}__{student_id}"
        sess_ref = self.db.collection(SESSIONS).document(session_id)
        sess_snap = sess_ref.get()
        if not sess_snap.exists:
            raise IdentityError("세션을 찾을 수 없습니다.", 404, "SESSION_NOT_FOUND")
        sess_doc = sess_snap.to_dict() or {}

        now = _now()
        new_doc = {
            **sess_doc,
            "status": "completed",
            "reflection": reflection,
            "reflection_submitted_at": now,
            "revision": sess_doc.get("revision", 0) + 1,
            "updated_at": now,
        }
        sess_ref.set(new_doc)
        return {"status": "completed", "session_id": session_id}

    # -- Session Review & Immediate Deletion (Teacher) -----------------------

    def get_session_detail(self, actor: Dict[str, Any], activity_id: str, student_id: Optional[str] = None) -> Dict[str, Any]:
        activity_id = _safe_id(activity_id, "활동 ID")
        act_snap = self.db.collection(ACTIVITIES).document(activity_id).get()
        if not act_snap.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "NOT_FOUND")
        act_doc = act_snap.to_dict() or {}
        class_id = act_doc.get("class_id", "")

        if actor.get("role") == "teacher":
            self._require_teacher_class(actor, class_id, action="analyze")
            if not student_id:
                raise IdentityError("학생 ID를 지정해 주세요.", 400, "STUDENT_ID_REQUIRED")
            target_sid = _safe_id(student_id, "학생 ID")
            session_id = f"{activity_id}__{target_sid}"
            sess_snap = self.db.collection(SESSIONS).document(session_id).get()
            if not sess_snap.exists:
                raise IdentityError("학생의 세션 기록을 찾을 수 없습니다.", 404, "SESSION_NOT_FOUND")
            s_doc = sess_snap.to_dict() or {}

            # Retrieve student name
            st_snap = self.db.collection("students").document(target_sid).get()
            st_name = (st_snap.to_dict() or {}).get("name", "학생") if st_snap.exists else "학생"

            return {
                "session_id": session_id,
                "activity_id": activity_id,
                "student_id": target_sid,
                "student_name": st_name,
                "turn_count": s_doc.get("turn_count", 0),
                "max_turns": act_doc.get("max_turns", DEFAULT_MAX_TURNS),
                "messages": s_doc.get("messages", []),
                "reflection": s_doc.get("reflection", ""),
                "reflection_submitted_at": _iso(s_doc.get("reflection_submitted_at")),
                "status": s_doc.get("status", "in_progress"),
                "teacher_reviewed": s_doc.get("teacher_reviewed", False),
                "teacher_comment": s_doc.get("teacher_comment", ""),
                "revision": s_doc.get("revision", 0),
            }

        elif actor.get("role") == "student":
            self._require_student_class(actor, class_id)
            if student_id and str(student_id) != str(actor["id"]):
                raise IdentityError("본인의 세션만 조회할 수 있습니다.", 403, "SESSION_ACCESS_DENIED")
            target_sid = str(actor["id"])
            session_id = f"{activity_id}__{target_sid}"
            sess_snap = self.db.collection(SESSIONS).document(session_id).get()
            if not sess_snap.exists:
                return {"status": "not_started", "messages": []}
            s_doc = sess_snap.to_dict() or {}
            return {
                "session_id": session_id,
                "turn_count": s_doc.get("turn_count", 0),
                "max_turns": act_doc.get("max_turns", DEFAULT_MAX_TURNS),
                "messages": s_doc.get("messages", []),
                "reflection": s_doc.get("reflection", ""),
                "status": s_doc.get("status", "in_progress"),
                "teacher_comment": s_doc.get("teacher_comment", ""),
            }

        raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

    def review_session(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        activity_id = _safe_id(payload.get("activity_id"), "활동 ID")
        student_id = _safe_id(payload.get("student_id"), "학생 ID")
        comment = _text(payload.get("teacher_comment") or "", "교사 코멘트", 300, required=False)

        act_snap = self.db.collection(ACTIVITIES).document(activity_id).get()
        if not act_snap.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "NOT_FOUND")
        class_id = (act_snap.to_dict() or {}).get("class_id", "")
        self._require_teacher_class(actor, class_id, action="grade")

        session_id = f"{activity_id}__{student_id}"
        sess_ref = self.db.collection(SESSIONS).document(session_id)
        sess_snap = sess_ref.get()
        if not sess_snap.exists:
            raise IdentityError("세션을 찾을 수 없습니다.", 404, "SESSION_NOT_FOUND")
        sess_doc = sess_snap.to_dict() or {}

        expected_rev = _revision(payload.get("expected_revision"))
        if sess_doc.get("revision", 0) != expected_rev:
            raise IdentityError("세션 정보가 변경되었습니다. 새로고침 후 다시 시도해 주세요.",
                                409, "AI_TUTOR_REVISION_CONFLICT")

        now = _now()
        new_doc = {
            **sess_doc,
            "teacher_reviewed": True,
            "teacher_comment": comment,
            "revision": sess_doc.get("revision", 0) + 1,
            "updated_at": now,
        }
        sess_ref.set(new_doc)
        self._audit(teacher_id, "ai_tutoring_session_review", "session", session_id)
        return {"status": "reviewed", "session_id": session_id}

    def delete_session(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        activity_id = _safe_id(payload.get("activity_id"), "활동 ID")
        student_id = _safe_id(payload.get("student_id"), "학생 ID")

        act_snap = self.db.collection(ACTIVITIES).document(activity_id).get()
        if not act_snap.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "NOT_FOUND")
        class_id = (act_snap.to_dict() or {}).get("class_id", "")
        self._require_teacher_class(actor, class_id, action="assign")

        session_id = f"{activity_id}__{student_id}"
        sess_ref = self.db.collection(SESSIONS).document(session_id)
        if sess_ref.get().exists:
            sess_ref.delete()
            self._audit(teacher_id, "ai_tutoring_session_delete", "session", session_id)

        return {"status": "deleted", "session_id": session_id}
