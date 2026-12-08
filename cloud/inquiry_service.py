"""Firestore-backed Together Inquiry Lab ('함께 탐구실') Service for Cloud Run.

Decoupled group collaborative inquiry service for online Firebase platform.
Manages:
- Teacher activity lifecycle (waiting, in_progress, paused, finished) and stages.
- Automated and manual group assignments with role assignment and rotation.
- Snapshot archival in inquiryGroupHistory and non-destructive group preservation.
- Workspace synchronization with optimistic locking (shared notes, consensus conclusion, idea cards).
- Cooperative mission integration with graceful degradation (quiz & game linking).
- Shared group reflections and strictly confidential individual exit tickets.
- Real-time teacher observation notes and aggregated monitoring summaries.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
import random
import secrets
from typing import Any, Dict, List, Optional
import uuid

from .game_service import REMOVED_ENGINE_GAME_IDS
from .identity import IdentityError
from .inquiry_file_validation import InquiryFileValidationMixin
from .jigsaw_inquiry import JigsawInquiryMixin, _clean_text_jigsaw
from . import core_store


GROUP_COLORS = [
    "#1E6B4B",  # Chalkboard Forest
    "#2563EB",  # Ocean Blue
    "#D97706",  # Warm Amber
    "#9333EA",  # Creative Purple
    "#DC2626",  # Crimson Brick
    "#0891B2",  # Deep Cyan
    "#4B5563",  # Cool Graphite
    "#EA580C",  # Vibrant Orange
]

STANDARD_ROLES = [
    "진행자",      # Discussion Leader
    "기록자",      # Note Taker / Synthesizer
    "발표자",      # Group Presenter
    "자료 탐색자",  # Resource & Evidence Explorer
    "시간 관리자",  # Timekeeper
]

# O8: an activity's subject. Same elementary list and order as essay.js SUBJECT_OPTIONS.
INQUIRY_SUBJECTS = (
    "국어", "수학", "사회", "과학", "영어", "도덕", "실과", "체육", "음악", "미술",
    "바른 생활", "슬기로운 생활", "즐거운 생활",
)
DEFAULT_INQUIRY_SUBJECT = "과학"


def _inquiry_subject(value: Any) -> Optional[str]:
    """The subject when ``value`` names one in the list (spaces trimmed), otherwise None."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if value in INQUIRY_SUBJECTS else None


# GAME-V15: the five engine games left the API image. They are now marketplace server games a
# teacher installs and opens from the game console, so an inquiry mission cannot link or launch them.
ENGINE_GAME_MISSION_TEACHER_MESSAGE = (
    "이 게임은 마켓에서 수업에 추가해 게임 관제실에서 여는 게임으로 바뀌어 탐구 미션으로 연결할 수 없습니다. "
    "다른 게임이나 미션을 골라 주세요."
)
ENGINE_GAME_MISSION_STUDENT_MESSAGE = "이 탐구 미션의 게임은 더 열 수 없습니다. 선생님께 알려 주세요."


def _removed_engine_game(mission_config: Dict[str, Any]) -> bool:
    return str((mission_config or {}).get("game_id") or "") in REMOVED_ENGINE_GAME_IDS


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ident() -> str:
    return uuid.uuid4().hex


_clean_text = _clean_text_jigsaw  # same validator as the jigsaw module (identical body)


def _generate_entry_code() -> str:
    # 6-character uppercase alphanumeric excluding easily confused chars (O, 0, I, 1)
    chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(chars) for _ in range(6))


class CloudInquiryService(InquiryFileValidationMixin, JigsawInquiryMixin):
    """Firestore-backed collaborative group inquiry learning service."""

    def __init__(self, identity_service, assessment_data_service=None, storage_bucket=None):
        self.identity = identity_service
        self.db = identity_service.db
        self.settings = getattr(identity_service, "settings", None)
        self.assessment_data = assessment_data_service
        self._storage_blobs: Dict[str, bytes] = {}
        if storage_bucket is not None:
            self.bucket = storage_bucket
        else:
            try:
                if self.settings and getattr(self.settings, "mode", "") == "emulator":
                    storage_host = os.environ.get("STORAGE_EMULATOR_HOST") or os.environ.get("FIREBASE_STORAGE_EMULATOR_HOST", "127.0.0.1:9199")
                    if not storage_host.startswith("http"):
                        storage_host = f"http://{storage_host}"
                    os.environ["STORAGE_EMULATOR_HOST"] = storage_host
                    from google.auth.credentials import AnonymousCredentials
                    from google.cloud import storage as gcs
                    gcs_client = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
                    self.bucket = gcs_client.bucket(f"{self.settings.project_id}.appspot.com")
                elif self.settings and getattr(self.settings, "mode", "") == "cloud":
                    from firebase_admin import storage
                    self.bucket = storage.bucket(os.environ.get("THINKGROW_MEDIA_BUCKET") or f"{self.settings.project_id}.appspot.com", app=getattr(identity_service, "app", None))
                else:
                    self.bucket = None
            except Exception:
                self.bucket = None

    def _require_cloud_storage(self) -> None:
        """Prevent Cloud mode from silently falling back to process-local bytes."""
        if getattr(self.settings, "mode", "") == "cloud" and self.bucket is None:
            raise IdentityError(
                "클라우드 파일 저장소를 사용할 수 없습니다. 설정을 확인한 뒤 다시 시도해 주세요.",
                503,
                "STORAGE_UNAVAILABLE",
            )

    # --------------------------------------------------------------------------
    # Auth & Scope Verification
    # --------------------------------------------------------------------------
    def _teacher_uid(self, actor: Dict[str, Any]) -> str:
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "ACCESS_DENIED")
        teacher_doc = core_store.teacher_doc(self.db, actor["id"]).get()
        profile = teacher_doc.to_dict() if teacher_doc.exists else None
        uid = profile.get("uid") if profile else None
        if not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid

    def _verify_class_access(self, actor: Dict[str, Any], class_id: str, required_role: str = "teacher") -> str:
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        role = actor.get("role")
        if role == "teacher":
            uid = self._teacher_uid(actor)
            try:
                self.identity.authorize_teacher_class(uid, class_id, "read", roster=False)
            except Exception:
                raise IdentityError("해당 학급에 대한 교사 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
            return "teacher"
        elif role == "student":
            if required_role == "teacher":
                raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
            mem_doc = core_store.class_membership_doc(self.db, f"{class_id}__{actor['id']}").get()
            if not mem_doc.exists or not (mem_doc.to_dict() or {}).get("active", True):
                raise IdentityError("해당 학급의 학생 멤버십이 확인되지 않았습니다.", 403, "CLASS_ACCESS_DENIED")
            return "student"
        else:
            raise IdentityError("유효한 역할이 아닙니다.", 403, "ACCESS_DENIED")

    def _verify_activity_owner(self, actor: Dict[str, Any], activity_id: str) -> Dict[str, Any]:
        self._teacher_uid(actor)
        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("탐구 활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()
        if act.get("teacher_id") != actor["id"]:
            raise IdentityError("해당 활동에 대한 관리 권한이 없습니다.", 403, "ACTIVITY_ACCESS_DENIED")
        return act

    def _verify_group_in_activity(self, group_id: str, activity_id: str) -> Dict[str, Any]:
        grp_doc = self.db.collection("inquiryGroups").document(group_id).get()
        if not grp_doc.exists:
            raise IdentityError("모둠을 찾을 수 없습니다.", 404, "GROUP_NOT_FOUND")
        grp = grp_doc.to_dict()
        if grp.get("activity_id") != activity_id:
            raise IdentityError("해당 활동에 속한 모둠을 찾을 수 없습니다.", 404, "GROUP_MISMATCH")
        return grp

    def _verify_student_in_class(self, student_id: str, class_id: str) -> Dict[str, Any]:
        mem_doc = core_store.class_membership_doc(self.db, f"{class_id}__{student_id}").get()
        if not mem_doc.exists or not (mem_doc.to_dict() or {}).get("active", True):
            raise IdentityError("해당 학급 학생만 모둠에 배정할 수 있습니다.", 403, "STUDENT_NOT_IN_CLASS")
        return mem_doc.to_dict()

    # --------------------------------------------------------------------------
    # Classes & Resources
    # --------------------------------------------------------------------------
    def list_teacher_classes(self, actor: Dict[str, Any]) -> List[Dict[str, Any]]:
        self._teacher_uid(actor)
        classes_ref = list(core_store.class_collection(self.db).where("owner_id", "==", actor["id"]).stream())
        if not classes_ref:
            classes_ref = list(core_store.class_collection(self.db).where("teacher_id", "==", actor["id"]).stream())
        results = []
        for c_snap in classes_ref:
            c = c_snap.to_dict()
            if c.get("active", True) is not False and c.get("status", "active") != "inactive":
                # count active members
                mems = core_store.class_membership_collection(self.db).where("class_id", "==", c_snap.id).where("active", "==", True).stream()
                m_count = sum(1 for _ in mems)
                results.append({
                    "id": c_snap.id,
                    "name": c.get("name", ""),
                    "grade": c.get("grade", ""),
                    "section": c.get("section", ""),
                    "student_count": m_count,
                })
        return sorted(results, key=lambda x: x.get("name", ""))

    def list_class_students(self, actor: Dict[str, Any], class_id: str) -> List[Dict[str, Any]]:
        self._verify_class_access(actor, class_id, required_role="teacher")
        mems = core_store.class_membership_collection(self.db).where("class_id", "==", class_id).where("active", "==", True).stream()
        students = []
        for m_snap in mems:
            m = m_snap.to_dict()
            s_id = m.get("student_id")
            s_doc = self.db.collection("students").document(s_id).get() if s_id else None
            display_name = (s_doc.to_dict() if s_doc and s_doc.exists else {}).get("name", s_id)
            students.append({
                "id": s_id,
                "display_name": display_name,
                "number": m.get("number", ""),
            })
        try:
            return sorted(students, key=lambda s: int(s["number"]) if str(s["number"]).isdigit() else 9999)
        except Exception:
            return students

    def get_available_resources(self, actor: Dict[str, Any]) -> Dict[str, Any]:
        self._teacher_uid(actor)
        problems_list = []
        try:
            probs = self.db.collection("problems").where("author_id", "==", actor["id"]).limit(50).stream()
            for p in probs:
                p_data = p.to_dict()
                problems_list.append({
                    "id": p.id,
                    "title": p_data.get("title", ""),
                    "body": p_data.get("body", p_data.get("prompt", "")),
                    "evaluation_mode": p_data.get("evaluation_mode", "essay"),
                    "created_at": p_data.get("created_at", ""),
                })
        except Exception:
            problems_list = []

        # Known standard games catalog
        known_games = [
            {"id": "fraction_blitz", "title": "⚡ 분수 연산 스피드 챌린지 (수학)", "category": "math"},
            {"id": "word_match", "title": "🧩 교과 핵심 어휘 매칭 (다교과)", "category": "korean"},
        ]
        return {"quizzes": problems_list, "games": known_games}

    # --------------------------------------------------------------------------
    # Activity CRUD
    # --------------------------------------------------------------------------
    def create_activity(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        class_id = _clean_text(payload.get("class_id"), "학급 ID", 64)
        self._verify_class_access(actor, class_id, required_role="teacher")

        title = _clean_text(payload.get("title"), "활동 제목", 100)
        learning_goal = _clean_text(payload.get("learning_goal"), "학습 목표", 500)
        guide = str(payload.get("guide") or "").strip()
        expected_duration = int(payload.get("expected_duration") or 40)
        if not (5 <= expected_duration <= 240):
            expected_duration = 40

        stages = payload.get("stages")
        if not isinstance(stages, list) or len(stages) < 2:
            stages = ["문제 탐색", "모둠 토의", "결론 도출", "공유 및 성찰"]
        stages = [str(s).strip() for s in stages if str(s).strip()]

        mission_config = payload.get("mission_config") or {}
        if not isinstance(mission_config, dict):
            mission_config = {}
        if _removed_engine_game(mission_config):
            raise IdentityError(ENGINE_GAME_MISSION_TEACHER_MESSAGE, 400, "ENGINE_GAME_RETIRED")

        mode = str(payload.get("mode") or "standard").strip().lower()
        if mode not in ("standard", "jigsaw"):
            mode = "standard"

        jigsaw_config = payload.get("jigsaw_config") or {}
        if not isinstance(jigsaw_config, dict):
            jigsaw_config = {}
        if mode == "jigsaw":
            jigsaw_config.setdefault("stage", "home_prep")
            jigsaw_config.setdefault("revision", 1)
            jigsaw_config.setdefault("topics", [])
            jigsaw_config.setdefault("exemptions", [])

        now = _utc_now()
        activity_id = f"inq_{_ident()}"

        # Generate unique 6-character entry code
        entry_code = ""
        for _ in range(10):
            candidate = _generate_entry_code()
            existing = self.db.collection("inquiryActivities").where("entry_code", "==", candidate).limit(1).get()
            if not existing:
                entry_code = candidate
                break
        if not entry_code:
            entry_code = secrets.token_hex(3).upper()

        act_data = {
            "id": activity_id,
            "class_id": class_id,
            "teacher_id": actor["id"],
            "title": title,
            "learning_goal": learning_goal,
            "guide": guide,
            "expected_duration": expected_duration,
            "stages": stages,
            "current_stage_index": 0,
            "status": "waiting",
            "entry_code": entry_code,
            "code_active": True,
            "mission_config": mission_config,
            "mode": mode,
            "jigsaw_config": jigsaw_config,
            "subject": _inquiry_subject(payload.get("subject")) or DEFAULT_INQUIRY_SUBJECT,
            "created_at": now,
            "updated_at": now,
            "closed_at": None,
        }
        self.db.collection("inquiryActivities").document(activity_id).set(act_data)
        return self.get_activity(actor, activity_id)

    def list_activities(self, actor: Dict[str, Any], class_id: Optional[str] = None) -> List[Dict[str, Any]]:
        self._teacher_uid(actor)
        query = self.db.collection("inquiryActivities").where("teacher_id", "==", actor["id"])
        if class_id:
            query = query.where("class_id", "==", class_id)

        acts = query.stream()
        results = []
        for a_snap in acts:
            item = a_snap.to_dict()
            act_id = a_snap.id
            # counts
            g_count = sum(1 for g in self.db.collection("inquiryGroups").where("activity_id", "==", act_id).stream() if (g.to_dict() or {}).get("status") != "inactive")
            m_count = sum(1 for _ in self.db.collection("inquiryGroupMembers").where("activity_id", "==", act_id).stream())
            item["group_count"] = g_count
            item["member_count"] = m_count
            results.append(item)

        return sorted(results, key=lambda x: x.get("created_at", ""), reverse=True)

    def list_student_activities(self, actor: Dict[str, Any]) -> List[Dict[str, Any]]:
        """List only activities assigned to the authenticated student.

        Membership is resolved through inquiryGroupMembers using the session
        user ID; no request-supplied student ID is accepted. Class membership,
        active account/class, and an active group in the same activity are
        re-checked. The response intentionally contains only card fields.
        """
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        if actor.get("role") != "student":
            raise IdentityError("학생만 자신의 탐구 활동을 조회할 수 있습니다.", 403, "ACCESS_DENIED")

        student_id = actor["id"]
        student_doc = self.db.collection("students").document(student_id).get()
        if student_doc.exists and (student_doc.to_dict() or {}).get("active") is False:
            raise IdentityError("활성 학생 계정만 조회할 수 있습니다.", 403, "ACCOUNT_INACTIVE")

        mem_snaps = list(
            self.db.collection("inquiryGroupMembers")
            .where("student_id", "==", student_id)
            .stream()
        )

        status_order = {"in_progress": 0, "waiting": 1, "paused": 2, "finished": 3}
        activities: Dict[str, Dict[str, Any]] = {}
        created: Dict[str, str] = {}
        for m_snap in mem_snaps:
            membership = m_snap.to_dict() or {}
            activity_id = membership.get("activity_id")
            if not activity_id or activity_id in activities:
                continue

            act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
            if not act_doc.exists:
                continue
            act = act_doc.to_dict() or {}
            if act.get("active") is False:
                continue

            class_id = act.get("class_id")
            if not class_id:
                continue
            class_doc = core_store.class_doc(self.db, class_id).get()
            if not class_doc.exists:
                continue
            class_data = class_doc.to_dict() or {}
            if class_data.get("active") is False or class_data.get("status") == "inactive":
                continue

            class_mem_doc = core_store.class_membership_doc(self.db, f"{class_id}__{student_id}").get()
            if not class_mem_doc.exists:
                continue
            class_mem = class_mem_doc.to_dict() or {}
            if class_mem.get("active", True) is not True:
                continue

            group_ids = {
                membership.get("group_id"),
                membership.get("home_group_id"),
                membership.get("expert_group_id"),
            } - {None}
            has_active_group = False
            for group_id in group_ids:
                group_doc = self.db.collection("inquiryGroups").document(group_id).get()
                if not group_doc.exists:
                    continue
                group = group_doc.to_dict() or {}
                if group.get("activity_id") == activity_id and group.get("status") != "inactive":
                    has_active_group = True
                    break
            if not has_active_group:
                continue

            activities[activity_id] = {
                "id": activity_id,
                "class_id": class_id,
                "title": str(act.get("title") or "탐구 활동"),
                "status": str(act.get("status") or "waiting"),
            }
            created[activity_id] = str(act.get("created_at") or "")

        ordered = list(activities.values())
        ordered.sort(key=lambda item: item["title"])
        ordered.sort(key=lambda item: created.get(item["id"], ""), reverse=True)
        ordered.sort(key=lambda item: status_order.get(item["status"], 4))
        return ordered

    def get_activity(self, actor: Dict[str, Any], activity_id: str) -> Dict[str, Any]:
        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        if act.get("mode") == "jigsaw":
            act["jigsaw_config"] = act.get("jigsaw_config") or {}
            act["mode"] = "jigsaw"
        else:
            act["jigsaw_config"] = None

        role = actor.get("role")
        if role == "teacher":
            if act["teacher_id"] != actor["id"]:
                raise IdentityError("해당 활동에 대한 접근 권한이 없습니다.", 403, "ACCESS_DENIED")
            groups = self._fetch_activity_groups_detail(activity_id)
            act["groups"] = groups
            mem_snaps = self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).stream()
            act["members"] = [m.to_dict() for m in mem_snaps]
            act["is_teacher"] = True
            act["mission_status"] = self._resolve_mission_status(act.get("mission_config", {}))
            return act
        else:
            self._verify_class_access(actor, act["class_id"], required_role="student")
            # find student's group
            mem_ref = self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).where("student_id", "==", actor["id"]).limit(1).get()
            my_group = None
            if mem_ref:
                m_data = mem_ref[0].to_dict()
                target_gid = m_data.get("group_id")
                if act.get("mode") == "jigsaw":
                    j_stage = (act.get("jigsaw_config") or {}).get("stage", "home_prep")
                    if j_stage == "expert_inquiry":
                        target_gid = m_data.get("expert_group_id") or target_gid
                    else:
                        target_gid = m_data.get("home_group_id") or target_gid

                g_doc = self.db.collection("inquiryGroups").document(target_gid).get() if target_gid else None
                g_data = g_doc.to_dict() if g_doc and g_doc.exists else {}
                my_group = {
                    "group_id": target_gid,
                    "home_group_id": m_data.get("home_group_id"),
                    "expert_group_id": m_data.get("expert_group_id"),
                    "topic_id": m_data.get("topic_id"),
                    "role": m_data.get("role", "진행자"),
                    "group_name": g_data.get("name", ""),
                    "group_color": g_data.get("color", "#1E6B4B"),
                    "explanation_status": m_data.get("explanation_status", "pending"),
                    "teacher_confirmed": m_data.get("teacher_confirmed", False),
                }
                if act.get("mode") == "jigsaw":
                    act["jigsaw_info"] = {
                        "mode": "jigsaw",
                        "stage": (act.get("jigsaw_config") or {}).get("stage", "home_prep"),
                        "active_group_id": target_gid,
                        "home_group_id": m_data.get("home_group_id"),
                        "expert_group_id": m_data.get("expert_group_id"),
                        "topic_id": m_data.get("topic_id"),
                    }
            act["is_teacher"] = False
            act["my_group"] = my_group
            act["mission_status"] = self._resolve_mission_status(act.get("mission_config", {}))
            return act

    def update_activity(self, actor: Dict[str, Any], activity_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        activity = self._verify_activity_owner(actor, activity_id)
        if activity.get("status") == "finished":
            raise IdentityError("종료된 활동은 수정할 수 없습니다.", 403, "ACTIVITY_FINISHED")
        title = _clean_text(payload.get("title"), "활동 제목", 100)
        learning_goal = _clean_text(payload.get("learning_goal"), "학습 목표", 500)
        guide = str(payload.get("guide") or "").strip()
        expected_duration = int(payload.get("expected_duration") or 40)
        if not (5 <= expected_duration <= 240):
            expected_duration = 40

        stages = payload.get("stages")
        if not isinstance(stages, list) or len(stages) < 2:
            stages = ["문제 탐색", "모둠 토의", "결론 도출", "공유 및 성찰"]
        stages = [str(s).strip() for s in stages if str(s).strip()]

        mission_config = payload.get("mission_config") or {}
        if not isinstance(mission_config, dict):
            mission_config = {}
        if _removed_engine_game(mission_config):
            # An older activity keeps its stored mission so other fields can still be edited;
            # only newly linking one of the removed games is refused.
            current = self.db.collection("inquiryActivities").document(activity_id).get()
            stored = ((current.to_dict() or {}) if current.exists else {}).get("mission_config") or {}
            if str(stored.get("game_id") or "") != str(mission_config.get("game_id") or ""):
                raise IdentityError(ENGINE_GAME_MISSION_TEACHER_MESSAGE, 400, "ENGINE_GAME_RETIRED")

        now = _utc_now()
        update_data = {
            "title": title,
            "learning_goal": learning_goal,
            "guide": guide,
            "expected_duration": expected_duration,
            "stages": stages,
            "mission_config": mission_config,
            "updated_at": now,
        }
        # A request without a known subject (e.g. from an older screen) keeps the stored one.
        subject = _inquiry_subject(payload.get("subject"))
        if subject:
            update_data["subject"] = subject
        self.db.collection("inquiryActivities").document(activity_id).update(update_data)
        return self.get_activity(actor, activity_id)

    def set_activity_status(self, actor: Dict[str, Any], activity_id: str, status: str) -> Dict[str, Any]:
        valid_statuses = ("waiting", "in_progress", "paused", "finished")
        if status not in valid_statuses:
            raise IdentityError("유효한 활동 상태가 아닙니다.", 400, "INVALID_STATUS")

        self._verify_activity_owner(actor, activity_id)
        now = _utc_now()
        update_data = {
            "status": status,
            "code_active": (status != "finished"),
            "closed_at": now if status == "finished" else None,
            "updated_at": now,
        }
        self.db.collection("inquiryActivities").document(activity_id).update(update_data)
        return self.get_activity(actor, activity_id)

    def set_activity_stage(self, actor: Dict[str, Any], activity_id: str, stage_index: int) -> Dict[str, Any]:
        act = self._verify_activity_owner(actor, activity_id)
        stages = act.get("stages", [])
        if not (0 <= stage_index < len(stages)):
            raise IdentityError("유효한 단계 번호가 아닙니다.", 400, "INVALID_STAGE")

        now = _utc_now()
        self.db.collection("inquiryActivities").document(activity_id).update({
            "current_stage_index": stage_index,
            "updated_at": now,
        })
        return self.get_activity(actor, activity_id)

    def clone_activity(self, actor: Dict[str, Any], activity_id: str,
                       target_class_id: Optional[str] = None) -> Dict[str, Any]:
        """Clone only the activity definition, never groups or student work.

        ``target_class_id`` creates a fresh waiting activity in another class the
        teacher can assign; the original class is used when it is omitted.
        """
        original = self._verify_activity_owner(actor, activity_id)
        class_id = original["class_id"]
        if target_class_id:
            target_class_id = _clean_text(target_class_id, "학급 ID", 64)
            self._verify_class_access(actor, target_class_id, required_role="teacher")
            class_id = target_class_id
        new_id = f"inq_{_ident()}"
        now = _utc_now()
        entry_code = ""
        for _ in range(10):
            candidate = _generate_entry_code()
            if not self.db.collection("inquiryActivities").where("entry_code", "==", candidate).limit(1).get():
                entry_code = candidate
                break
        if not entry_code:
            entry_code = secrets.token_hex(3).upper()

        cloned_data = {
            "id": new_id,
            "class_id": class_id,
            "teacher_id": actor["id"],
            "title": f"{original['title']} (복사본)",
            "learning_goal": original["learning_goal"],
            "guide": original.get("guide", ""),
            "expected_duration": original.get("expected_duration", 40),
            "stages": original.get("stages", []),
            "current_stage_index": 0,
            "status": "waiting",
            "entry_code": entry_code,
            "code_active": True,
            "mission_config": original.get("mission_config", {}),
            "mode": original.get("mode", "standard"),
            "jigsaw_config": dict(original.get("jigsaw_config") or {}),
            "subject": _inquiry_subject(original.get("subject")) or DEFAULT_INQUIRY_SUBJECT,
            "created_at": now,
            "updated_at": now,
            "closed_at": None,
        }
        self.db.collection("inquiryActivities").document(new_id).set(cloned_data)
        return self.get_activity(actor, new_id)

    def delete_activity(self, actor: Dict[str, Any], activity_id: str) -> Dict[str, Any]:
        self._verify_activity_owner(actor, activity_id)
        # delete groups and activity
        grps = self.db.collection("inquiryGroups").where("activity_id", "==", activity_id).stream()
        for g in grps:
            self.db.collection("inquiryGroups").document(g.id).delete()
            self.db.collection("inquirySharedNotes").document(g.id).delete()
            self.db.collection("inquiryGroupReflections").document(g.id).delete()

        mems = self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).stream()
        for m in mems:
            self.db.collection("inquiryGroupMembers").document(m.id).delete()

        self.db.collection("inquiryActivities").document(activity_id).delete()
        return {"deleted": True, "activity_id": activity_id}

    # --------------------------------------------------------------------------
    # Group Formation & Role Management
    # --------------------------------------------------------------------------
    def _fetch_activity_groups_detail(self, activity_id: str) -> List[Dict[str, Any]]:
        grps = self.db.collection("inquiryGroups").where("activity_id", "==", activity_id).stream()
        group_list = [g.to_dict() for g in grps if (g.to_dict() or {}).get("status") != "inactive"]
        group_list.sort(key=lambda x: (x.get("order_index", 0), x.get("created_at", "")))

        all_mem_snaps = list(self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).stream())
        all_mems = [m.to_dict() for m in all_mem_snaps]

        result = []
        for g in group_list:
            g_id = g["id"]
            g_type = g.get("group_type", "standard")
            if g_type == "expert":
                matched = [m for m in all_mems if m.get("expert_group_id") == g_id]
            elif g_type == "home":
                matched = [m for m in all_mems if m.get("home_group_id") == g_id or (not m.get("home_group_id") and m.get("group_id") == g_id)]
            else:
                matched = [m for m in all_mems if m.get("group_id") == g_id or m.get("home_group_id") == g_id]

            members = []
            for m_data in matched:
                s_id = m_data.get("student_id")
                s_doc = self.db.collection("students").document(s_id).get() if s_id else None
                s_name = (s_doc.to_dict() if s_doc and s_doc.exists else {}).get("name", s_id)
                # number
                mem_rec = core_store.class_membership_collection(self.db).where("student_id", "==", s_id).limit(1).get()
                s_num = mem_rec[0].to_dict().get("number", "") if mem_rec else ""
                members.append({
                    "id": m_data.get("id", f"{activity_id}__{s_id}"),
                    "student_id": s_id,
                    "role": m_data.get("role", "진행자"),
                    "display_name": s_name,
                    "number": s_num,
                    "home_group_id": m_data.get("home_group_id"),
                    "expert_group_id": m_data.get("expert_group_id"),
                    "topic_id": m_data.get("topic_id"),
                    "explanation_status": m_data.get("explanation_status", "pending"),
                    "explanation_note": m_data.get("explanation_note", ""),
                    "teacher_confirmed": m_data.get("teacher_confirmed", False),
                })
            try:
                members.sort(key=lambda x: int(x["number"]) if str(x["number"]).isdigit() else 9999)
            except Exception:
                pass
            g["members"] = members

            # Shared notes summary
            note_doc = self.db.collection("inquirySharedNotes").document(g_id).get()
            if note_doc.exists:
                note = note_doc.to_dict()
                cards = note.get("cards", [])
                checklist = note.get("checklist", [])
                mp = note.get("mission_progress", {})
                g["notes_summary"] = {
                    "version": note.get("version", 1),
                    "cards_count": len(cards),
                    "conclusion_preview": (note.get("conclusion", "")[:120]),
                    "checklist_done": sum(1 for c in checklist if c.get("checked")),
                    "checklist_total": len(checklist),
                    "mission_status": mp.get("status", "pending"),
                    "mission_score": mp.get("score"),
                    "self_reported_score": mp.get("self_reported_score"),
                    "consensus_answer": mp.get("consensus_answer", ""),
                    "mission_strategy": mp.get("strategy_note", ""),
                    "submission_type": mp.get("submission_type", ""),
                    "submitted_at": mp.get("submitted_at") or mp.get("reported_at", ""),
                    "updated_at": note.get("updated_at", ""),
                }
            else:
                g["notes_summary"] = None

            # Reflection summary
            ref_doc = self.db.collection("inquiryGroupReflections").document(g_id).get()
            if ref_doc.exists:
                ref = ref_doc.to_dict()
                completed = bool(ref.get("collaboration_praise") or ref.get("evidence_used") or ref.get("next_improvements"))
                g["reflection"] = {
                    "completed": completed,
                    "collaboration_praise": ref.get("collaboration_praise", ""),
                    "evidence_used": ref.get("evidence_used", ""),
                    "next_improvements": ref.get("next_improvements", ""),
                    "updated_at": ref.get("updated_at", ""),
                }
            else:
                g["reflection"] = {
                    "completed": False,
                    "collaboration_praise": "",
                    "evidence_used": "",
                    "next_improvements": "",
                    "updated_at": "",
                }
            g["reflection_completed"] = g["reflection"]["completed"]

            # Teacher note
            t_note_doc = self.db.collection("inquiryTeacherNotes").document(f"{activity_id}__{g_id}").get()
            g["teacher_note"] = (t_note_doc.to_dict() if t_note_doc.exists else {}).get("note", "")

            # Group submitted files (PDF/PPTX)
            file_snaps = self.db.collection("inquiryFiles").where("activity_id", "==", activity_id).where("group_id", "==", g_id).stream()
            group_files = [f.to_dict() for f in file_snaps if (f.to_dict() or {}).get("status") == "active"]
            group_files.sort(key=lambda x: x.get("uploaded_at", ""))
            g["files"] = group_files

            result.append(g)

        return result

    def auto_assign_groups(
        self, actor: Dict[str, Any], activity_id: str, group_size: int = 4, method: str = "random"
    ) -> List[Dict[str, Any]]:
        act = self._verify_activity_owner(actor, activity_id)
        if not (2 <= group_size <= 10):
            group_size = 4

        students = self.list_class_students(actor, act["class_id"])
        if not students:
            raise IdentityError("학급에 배정할 학생이 없습니다.", 400, "NO_STUDENTS")

        student_list = list(students)
        if method == "random":
            random.shuffle(student_list)

        num_students = len(student_list)
        num_groups = max(1, (num_students + group_size - 1) // group_size)
        chunks: List[List[Dict[str, Any]]] = [[] for _ in range(num_groups)]
        for i, st in enumerate(student_list):
            chunks[i % num_groups].append(st)

        # Snapshot existing state to inquiryGroupHistory before modifying
        existing_detail = self._fetch_activity_groups_detail(activity_id)
        now = _utc_now()
        if existing_detail:
            self.db.collection("inquiryGroupHistory").document(_ident()).set({
                "activity_id": activity_id,
                "snapshot_type": "auto_assign",
                "data_json": json.dumps({"action": "auto_assign", "timestamp": now, "groups": existing_detail}, ensure_ascii=False),
                "created_at": now,
            })

        # Preserve existing groups by order_index so notes & reflections are not lost
        existing_groups_ref = self.db.collection("inquiryGroups").where("activity_id", "==", activity_id).stream()
        existing_groups = [g.to_dict() for g in existing_groups_ref]
        existing_groups.sort(key=lambda x: x.get("order_index", 0))
        existing_map = {g.get("order_index", 0): g["id"] for g in existing_groups}

        # Clear old members
        old_mems = self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).stream()
        for m in old_mems:
            self.db.collection("inquiryGroupMembers").document(m.id).delete()

        assigned_group_ids = set()
        for idx, chunk in enumerate(chunks):
            if not chunk:
                continue
            group_name = f"{idx + 1}모둠"
            color = GROUP_COLORS[idx % len(GROUP_COLORS)]

            if idx in existing_map:
                group_id = existing_map[idx]
                self.db.collection("inquiryGroups").document(group_id).update({
                    "name": group_name,
                    "color": color,
                    "status": "active",
                    "updated_at": now,
                })
            else:
                group_id = f"grp_{_ident()}"
                self.db.collection("inquiryGroups").document(group_id).set({
                    "id": group_id,
                    "activity_id": activity_id,
                    "name": group_name,
                    "color": color,
                    "order_index": idx,
                    "status": "active",
                    "created_at": now,
                })
                self.db.collection("inquirySharedNotes").document(group_id).set({
                    "id": group_id,
                    "group_id": group_id,
                    "activity_id": activity_id,
                    "version": 1,
                    "cards": [],
                    "conclusion": "",
                    "checklist": [],
                    "mission_progress": {},
                    "updated_by": actor["id"],
                    "updated_at": now,
                })
                self.db.collection("inquiryGroupReflections").document(group_id).set({
                    "id": group_id,
                    "group_id": group_id,
                    "activity_id": activity_id,
                    "collaboration_praise": "",
                    "evidence_used": "",
                    "next_improvements": "",
                    "updated_by": actor["id"],
                    "updated_at": now,
                })

            assigned_group_ids.add(group_id)

            for m_idx, st in enumerate(chunk):
                role = STANDARD_ROLES[m_idx % len(STANDARD_ROLES)]
                m_id = f"{activity_id}__{st['id']}"
                self.db.collection("inquiryGroupMembers").document(m_id).set({
                    "id": m_id,
                    "group_id": group_id,
                    "activity_id": activity_id,
                    "student_id": st["id"],
                    "role": role,
                    "created_at": now,
                    "updated_at": now,
                })

        # Surplus cleanup (non-destructive preservation)
        for g in existing_groups:
            if g["id"] not in assigned_group_ids:
                self.db.collection("inquiryGroups").document(g["id"]).update({"status": "inactive"})

        self.db.collection("inquiryActivities").document(activity_id).update({"updated_at": now})
        return self._fetch_activity_groups_detail(activity_id)

    def manual_assign_groups(
        self, actor: Dict[str, Any], activity_id: str, groups_data: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        act = self._verify_activity_owner(actor, activity_id)
        if not isinstance(groups_data, list) or not groups_data:
            raise IdentityError("모둠 구성 데이터가 필요합니다.", 400, "INVALID_GROUPS_DATA")

        # verify students belong to class and no duplicates
        all_student_ids = []
        for g in groups_data:
            for m in g.get("members", []):
                s_id = m.get("student_id")
                if s_id:
                    all_student_ids.append(s_id)

        if len(all_student_ids) != len(set(all_student_ids)):
            raise IdentityError("한 학생이 여러 모둠에 중복 배정될 수 없습니다.", 400, "DUPLICATE_STUDENT")

        for s_id in all_student_ids:
            self._verify_student_in_class(s_id, act["class_id"])

        # Snapshot existing state before modifying
        existing_detail = self._fetch_activity_groups_detail(activity_id)
        now = _utc_now()
        if existing_detail:
            self.db.collection("inquiryGroupHistory").document(_ident()).set({
                "activity_id": activity_id,
                "snapshot_type": "manual_assign",
                "data_json": json.dumps({"action": "manual_assign", "timestamp": now, "groups": existing_detail}, ensure_ascii=False),
                "created_at": now,
            })

        # Preserve existing groups by order_index
        existing_groups_ref = self.db.collection("inquiryGroups").where("activity_id", "==", activity_id).stream()
        existing_groups = [g.to_dict() for g in existing_groups_ref]
        existing_groups.sort(key=lambda x: x.get("order_index", 0))
        existing_map = {g.get("order_index", 0): g["id"] for g in existing_groups}

        old_mems = self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).stream()
        for m in old_mems:
            self.db.collection("inquiryGroupMembers").document(m.id).delete()

        assigned_group_ids = set()
        for idx, g in enumerate(groups_data):
            group_name = str(g.get("name") or f"{idx + 1}모둠").strip()
            color = str(g.get("color") or GROUP_COLORS[idx % len(GROUP_COLORS)]).strip()

            if idx in existing_map:
                group_id = existing_map[idx]
                self.db.collection("inquiryGroups").document(group_id).update({
                    "name": group_name,
                    "color": color,
                    "status": "active",
                    "updated_at": now,
                })
            else:
                group_id = f"grp_{_ident()}"
                self.db.collection("inquiryGroups").document(group_id).set({
                    "id": group_id,
                    "activity_id": activity_id,
                    "name": group_name,
                    "color": color,
                    "order_index": idx,
                    "status": "active",
                    "created_at": now,
                })
                self.db.collection("inquirySharedNotes").document(group_id).set({
                    "id": group_id,
                    "group_id": group_id,
                    "activity_id": activity_id,
                    "version": 1,
                    "cards": [],
                    "conclusion": "",
                    "checklist": [],
                    "mission_progress": {},
                    "updated_by": actor["id"],
                    "updated_at": now,
                })
                self.db.collection("inquiryGroupReflections").document(group_id).set({
                    "id": group_id,
                    "group_id": group_id,
                    "activity_id": activity_id,
                    "collaboration_praise": "",
                    "evidence_used": "",
                    "next_improvements": "",
                    "updated_by": actor["id"],
                    "updated_at": now,
                })

            assigned_group_ids.add(group_id)

            members = g.get("members", [])
            for m_idx, m in enumerate(members):
                s_id = m.get("student_id")
                role = str(m.get("role") or STANDARD_ROLES[m_idx % len(STANDARD_ROLES)]).strip()
                m_id = f"{activity_id}__{s_id}"
                self.db.collection("inquiryGroupMembers").document(m_id).set({
                    "id": m_id,
                    "group_id": group_id,
                    "activity_id": activity_id,
                    "student_id": s_id,
                    "role": role,
                    "created_at": now,
                    "updated_at": now,
                })

        for g in existing_groups:
            if g["id"] not in assigned_group_ids:
                self.db.collection("inquiryGroups").document(g["id"]).update({"status": "inactive"})

        self.db.collection("inquiryActivities").document(activity_id).update({"updated_at": now})
        return self._fetch_activity_groups_detail(activity_id)

    def rotate_group_roles(self, actor: Dict[str, Any], activity_id: str, group_id: Optional[str] = None) -> List[Dict[str, Any]]:
        self._verify_activity_owner(actor, activity_id)
        if group_id:
            self._verify_group_in_activity(group_id, activity_id)

        now = _utc_now()
        grps = self._fetch_activity_groups_detail(activity_id)
        for g in grps:
            if group_id and g["id"] != group_id:
                continue
            mems = g.get("members", [])
            if len(mems) <= 1:
                continue
            roles = [m["role"] for m in mems]
            rotated = [roles[-1]] + roles[:-1]
            for m, new_role in zip(mems, rotated):
                self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{m['student_id']}").update({
                    "role": new_role,
                    "updated_at": now,
                })

        self.db.collection("inquiryActivities").document(activity_id).update({"updated_at": now})
        return self._fetch_activity_groups_detail(activity_id)

    def get_group_history(self, actor: Dict[str, Any], activity_id: str) -> List[Dict[str, Any]]:
        self._verify_activity_owner(actor, activity_id)
        snaps = self.db.collection("inquiryGroupHistory").where("activity_id", "==", activity_id).stream()
        results = []
        for s in snaps:
            d = s.to_dict()
            try:
                data = json.loads(d.get("data_json", "{}"))
            except Exception:
                data = {}
            results.append({
                "id": s.id,
                "activity_id": activity_id,
                "snapshot_type": d.get("snapshot_type", "unknown"),
                "created_at": d.get("created_at", ""),
                "snapshot": data,
            })
        return sorted(results, key=lambda x: x.get("created_at", ""), reverse=True)

    def restore_group_snapshot(
        self, actor: Dict[str, Any], activity_id: str, history_id: str
    ) -> List[Dict[str, Any]]:
        self._verify_activity_owner(actor, activity_id)
        snap_doc = self.db.collection("inquiryGroupHistory").document(history_id).get()
        if not snap_doc.exists or snap_doc.to_dict().get("activity_id") != activity_id:
            raise IdentityError("편성 이력 스냅샷을 찾을 수 없습니다.", 404, "HISTORY_NOT_FOUND")

        d = snap_doc.to_dict()
        try:
            snap_data = json.loads(d.get("data_json", "{}"))
        except Exception:
            raise IdentityError("스냅샷 데이터를 해석할 수 없습니다.", 400, "INVALID_SNAPSHOT")

        groups = snap_data.get("groups", [])
        if not groups:
            raise IdentityError("스냅샷에 모둠 구성 정보가 없습니다.", 400, "EMPTY_SNAPSHOT")

        restored_groups_data = []
        for g in groups:
            members = []
            for m in g.get("members", []):
                s_id = m.get("student_id") or m.get("id")
                if s_id:
                    members.append({
                        "student_id": s_id,
                        "role": m.get("role", "진행자"),
                    })
            restored_groups_data.append({
                "name": g.get("name"),
                "color": g.get("color"),
                "members": members,
            })

        return self.manual_assign_groups(actor, activity_id, restored_groups_data)

    # --------------------------------------------------------------------------
    # Join By Code / QR
    # --------------------------------------------------------------------------
    def join_activity_by_code(self, code: str, student_id: Optional[str] = None) -> Dict[str, Any]:
        code = str(code or "").strip().upper()
        if not code:
            raise IdentityError("참여 코드를 입력해 주세요.", 400, "CODE_REQUIRED")

        act_snaps = self.db.collection("inquiryActivities").where("entry_code", "==", code).limit(1).get()
        if not act_snaps:
            raise IdentityError("참여 코드와 일치하는 활동이 없습니다.", 404, "ACTIVITY_NOT_FOUND")

        act = act_snaps[0].to_dict()
        if act.get("status") == "finished" or not act.get("code_active") or act.get("closed_at"):
            raise IdentityError("종료되었거나 만료된 참여 코드입니다.", 403, "CODE_EXPIRED")
        if act.get("status") == "paused":
            raise IdentityError("활동이 현재 일시 정지 상태입니다. 선생님의 안내를 기다려 주세요.", 403, "ACTIVITY_PAUSED")

        result: Dict[str, Any] = {
            "activity_id": act["id"],
            "class_id": act["class_id"],
            "title": act["title"],
            "status": act["status"],
            "entry_code": act["entry_code"],
        }

        if student_id:
            # Verify student membership
            mem_doc = core_store.class_membership_doc(self.db, f"{act['class_id']}__{student_id}").get()
            if not mem_doc.exists or not (mem_doc.to_dict() or {}).get("active", True):
                raise IdentityError("해당 학급 학생만 참여할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")

            m_doc = self.db.collection("inquiryGroupMembers").document(f"{act['id']}__{student_id}").get()
            if m_doc.exists:
                m_data = m_doc.to_dict()
                g_doc = self.db.collection("inquiryGroups").document(m_data["group_id"]).get()
                g_data = g_doc.to_dict() if g_doc.exists else {}
                result["my_group"] = {
                    "group_id": m_data["group_id"],
                    "role": m_data.get("role", "진행자"),
                    "group_name": g_data.get("name", ""),
                    "group_color": g_data.get("color", "#1E6B4B"),
                }
            else:
                result["my_group"] = None
            result["requires_login"] = False
        else:
            result["requires_login"] = True
            result["my_group"] = None

        return result

    # --------------------------------------------------------------------------
    # Group Workspace (Shared Notes, Cards, Reflection, Exit Tickets)
    # --------------------------------------------------------------------------
    def _resolve_workspace_group_id(self, actor, act, activity_id, group_id, is_teacher):
        """Resolve (and authorize) the group whose workspace is requested."""
        if is_teacher:
            if act["teacher_id"] != actor["id"]:
                raise IdentityError("해당 활동의 담당 교사만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
            if not group_id:
                grps = self._fetch_activity_groups_detail(activity_id)
                if not grps:
                    raise IdentityError("구성된 모둠이 없습니다.", 404, "NO_GROUPS")
                group_id = grps[0]["id"]
            else:
                self._verify_group_in_activity(group_id, activity_id)
        else:
            self._verify_class_access(actor, act["class_id"], required_role="student")
            m_doc = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not m_doc.exists:
                raise IdentityError("아직 모둠에 배정되지 않았습니다. 선생님께 문의해 주세요.", 403, "NOT_ASSIGNED")
            my_m = m_doc.to_dict()
            if act.get("mode") == "jigsaw":
                stage = (act.get("jigsaw_config") or {}).get("stage", "home_prep")
                allowed_group = my_m.get("expert_group_id") if stage == "expert_inquiry" else (my_m.get("home_group_id") or my_m.get("group_id"))
                if group_id and group_id != allowed_group:
                    stage_name = "전문가 탐구" if stage == "expert_inquiry" else "모집단"
                    raise IdentityError(f"현재 {stage_name} 단계에서는 지정된 모둠에만 접근할 수 있습니다.", 403, "ACCESS_DENIED")
                group_id = allowed_group
            else:
                if group_id and group_id != my_m["group_id"]:
                    raise IdentityError("다른 모둠의 탐구실에는 접근할 수 없습니다.", 403, "ACCESS_DENIED")
                group_id = my_m["group_id"]
        return group_id

    def _load_or_create_workspace_note(self, actor, activity_id, group_id, now):
        """Read the shared notes document, creating the empty default if missing."""
        note_doc = self.db.collection("inquirySharedNotes").document(group_id).get()
        if note_doc.exists:
            note = note_doc.to_dict()
        else:
            note = {
                "id": group_id,
                "group_id": group_id,
                "activity_id": activity_id,
                "version": 1,
                "cards": [],
                "conclusion": "",
                "checklist": [],
                "mission_progress": {},
                "updated_by": actor["id"],
                "updated_at": now,
            }
            self.db.collection("inquirySharedNotes").document(group_id).set(note)
        return note

    def _load_or_create_workspace_reflection(self, actor, activity_id, group_id, now):
        """Read the group reflection document, creating the empty default if missing."""
        ref_doc = self.db.collection("inquiryGroupReflections").document(group_id).get()
        if ref_doc.exists:
            ref = ref_doc.to_dict()
        else:
            ref = {
                "id": group_id,
                "group_id": group_id,
                "activity_id": activity_id,
                "collaboration_praise": "",
                "evidence_used": "",
                "next_improvements": "",
                "updated_by": actor["id"],
                "updated_at": now,
            }
            self.db.collection("inquiryGroupReflections").document(group_id).set(ref)
        return ref

    def _list_workspace_members(self, activity_id, group_id):
        """Fetch the members of a group (home, expert or legacy group id)."""
        all_mem_snaps = list(self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).stream())
        members = []
        for m in all_mem_snaps:
            m_data = m.to_dict()
            if m_data.get("group_id") == group_id or m_data.get("home_group_id") == group_id or m_data.get("expert_group_id") == group_id:
                s_id = m_data.get("student_id")
                s_doc = self.db.collection("students").document(s_id).get() if s_id else None
                s_name = (s_doc.to_dict() if s_doc and s_doc.exists else {}).get("name", s_id)
                members.append({
                    "student_id": s_id,
                    "role": m_data.get("role", "진행자"),
                    "display_name": s_name,
                    "home_group_id": m_data.get("home_group_id"),
                    "expert_group_id": m_data.get("expert_group_id"),
                    "topic_id": m_data.get("topic_id"),
                })
        return members

    def get_group_workspace(self, actor: Dict[str, Any], activity_id: str, group_id: Optional[str] = None) -> Dict[str, Any]:
        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        role = actor.get("role")
        is_teacher = role == "teacher"

        group_id = self._resolve_workspace_group_id(actor, act, activity_id, group_id, is_teacher)

        grp = self._verify_group_in_activity(group_id, activity_id)
        now = _utc_now()

        # Shared notes
        note = self._load_or_create_workspace_note(actor, activity_id, group_id, now)

        # Reflection
        ref = self._load_or_create_workspace_reflection(actor, activity_id, group_id, now)

        # Student exit ticket: strictly private!
        my_exit_ticket = None
        if not is_teacher:
            exit_doc = self.db.collection("inquiryExitTickets").document(f"{activity_id}__{actor['id']}").get()
            if exit_doc.exists:
                my_exit_ticket = exit_doc.to_dict()

        # Teacher note
        t_note_doc = self.db.collection("inquiryTeacherNotes").document(f"{activity_id}__{group_id}").get()
        teacher_note = (t_note_doc.to_dict() if t_note_doc.exists else {}).get("note", "")

        # Fetch group members
        members = self._list_workspace_members(activity_id, group_id)

        return {
            "activity": {
                "id": act["id"],
                "class_id": act["class_id"],
                "title": act["title"],
                "learning_goal": act["learning_goal"],
                "guide": act.get("guide", ""),
                "expected_duration": act.get("expected_duration", 40),
                "stages": act.get("stages", []),
                "current_stage_index": act.get("current_stage_index", 0),
                "status": act.get("status", "waiting"),
                "mission_config": act.get("mission_config", {}),
                "mission_status": self._resolve_mission_status(act.get("mission_config", {})),
            },
            "group": {
                "id": grp["id"],
                "name": grp["name"],
                "color": grp["color"],
                "members": members,
            },
            "shared_notes": {
                "version": note.get("version", 1),
                "cards": note.get("cards", []),
                "conclusion": note.get("conclusion", ""),
                "checklist": note.get("checklist", []),
                "mission_progress": note.get("mission_progress", {}),
                "updated_by": note.get("updated_by", ""),
                "updated_at": note.get("updated_at", ""),
            },
            "reflection": {
                "collaboration_praise": ref.get("collaboration_praise", ""),
                "evidence_used": ref.get("evidence_used", ""),
                "next_improvements": ref.get("next_improvements", ""),
                "updated_at": ref.get("updated_at", ""),
            },
            "my_exit_ticket": my_exit_ticket,
            "teacher_note": teacher_note if is_teacher else "",
            "files": self.list_group_files(actor, activity_id, group_id),
            "is_teacher": is_teacher,
            "jigsaw": {
                "mode": act.get("mode", "standard"),
                "stage": (act.get("jigsaw_config") or {}).get("stage", "home_prep"),
                "topics": (act.get("jigsaw_config") or {}).get("topics", []),
            } if act.get("mode") == "jigsaw" else None,
        }

    def _authorize_notes_sync(self, actor, act, activity_id, group_id, role):
        """Check that the actor may edit this group's shared notes."""
        if role == "student":
            mem = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not mem.exists:
                raise IdentityError("소속 모둠의 공유 기록만 수정할 수 있습니다.", 403, "ACCESS_DENIED")
            m_data = mem.to_dict()
            if act.get("mode") == "jigsaw":
                stage = (act.get("jigsaw_config") or {}).get("stage", "home_prep")
                allowed_group = m_data.get("expert_group_id") if stage == "expert_inquiry" else (m_data.get("home_group_id") or m_data.get("group_id"))
                if group_id != allowed_group:
                    stage_name = "전문가 탐구" if stage == "expert_inquiry" else "모집단"
                    raise IdentityError(f"현재 {stage_name} 단계에서 허용된 모둠의 공유 기록만 수정할 수 있습니다.", 403, "ACCESS_DENIED")
            else:
                if m_data.get("group_id") != group_id:
                    raise IdentityError("소속 모둠의 공유 기록만 수정할 수 있습니다.", 403, "ACCESS_DENIED")
        elif role == "teacher":
            if act["teacher_id"] != actor["id"]:
                raise IdentityError("담당 교사만 수정할 수 있습니다.", 403, "ACCESS_DENIED")
        else:
            raise IdentityError("수정 권한이 없습니다.", 403, "ACCESS_DENIED")

    def _merge_mission_progress(self, note, payload, role, actor, now):
        """Merge incoming mission_progress into the stored one by role. Returns the new mission_progress."""
        prev_mp = note.get("mission_progress") or {}
        incoming_mp = payload.get("mission_progress")
        if isinstance(incoming_mp, dict):
            clean_mp = dict(prev_mp)
            if role == "student":
                if "status" in incoming_mp:
                    raw_st = str(incoming_mp.get("status") or "").strip()
                    clean_mp["status"] = raw_st if raw_st in ("in_progress", "submitted") else prev_mp.get("status", "in_progress")
                if "submission_type" in incoming_mp:
                    clean_mp["submission_type"] = str(incoming_mp.get("submission_type") or "").strip()[:32]
                if "consensus_answer" in incoming_mp:
                    clean_mp["consensus_answer"] = _clean_text(incoming_mp.get("consensus_answer"), "모둠 합의 답안", 2000, False)
                if "strategy_note" in incoming_mp:
                    clean_mp["strategy_note"] = _clean_text(incoming_mp.get("strategy_note"), "전략 및 탐구 노트", 1000, False)
                if "self_reported_score" in incoming_mp:
                    srs = incoming_mp.get("self_reported_score")
                    if srs is not None and str(srs).strip() != "":
                        try:
                            int_srs = int(srs)
                            if int_srs < 0 or int_srs > 100:
                                raise IdentityError("점수는 0에서 100 사이여야 합니다.", 400, "INVALID_SCORE")
                            clean_mp["self_reported_score"] = int_srs
                        except (ValueError, TypeError):
                            raise IdentityError("점수는 0에서 100 사이의 숫자여야 합니다.", 400, "INVALID_SCORE")
                    else:
                        clean_mp["self_reported_score"] = None
                clean_mp["submitted_at"] = incoming_mp.get("submitted_at") or now
                clean_mp["submitted_by"] = actor["id"]
                # Official score & teacher feedback remain strictly untouched by students
                if "score" in prev_mp:
                    clean_mp["score"] = prev_mp["score"]
                else:
                    clean_mp.pop("score", None)
            elif role == "teacher":
                if "score" in incoming_mp:
                    sc = incoming_mp.get("score")
                    if sc is not None and str(sc).strip() != "":
                        try:
                            int_sc = int(sc)
                        except (ValueError, TypeError):
                            raise IdentityError("평가 점수는 0에서 100 사이의 숫자여야 합니다.", 400, "INVALID_SCORE")
                        if int_sc < 0 or int_sc > 100:
                            raise IdentityError("평가 점수는 0에서 100 사이여야 합니다.", 400, "INVALID_SCORE")
                        clean_mp["score"] = int_sc
                    else:
                        clean_mp["score"] = None
                if "teacher_feedback" in incoming_mp:
                    clean_mp["teacher_feedback"] = _clean_text(incoming_mp.get("teacher_feedback"), "교사 피드백", 1000, False)
                if "status" in incoming_mp:
                    clean_mp["status"] = str(incoming_mp.get("status") or "done").strip()[:32]
                if "strategy_note" in incoming_mp:
                    clean_mp["strategy_note"] = _clean_text(incoming_mp.get("strategy_note"), "전략 및 탐구 노트", 1000, False)
                clean_mp["reviewed_at"] = now
                clean_mp["reviewed_by"] = actor["id"]
            mission_progress = clean_mp
        else:
            mission_progress = prev_mp
        return mission_progress

    def sync_shared_notes(
        self, actor: Dict[str, Any], activity_id: str, group_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()
        self._verify_group_in_activity(group_id, activity_id)

        if act.get("status") == "finished":
            raise IdentityError("종료된 활동은 수정할 수 없습니다.", 403, "ACTIVITY_FINISHED")
        if act.get("status") == "paused":
            raise IdentityError("활동이 일시 정지되었습니다. 잠시 후 다시 시도해 주세요.", 403, "ACTIVITY_PAUSED")

        role = actor.get("role")
        self._authorize_notes_sync(actor, act, activity_id, group_id, role)

        note_ref = self.db.collection("inquirySharedNotes").document(group_id)
        expected_version = payload.get("expected_version")
        tx = self.db.transaction()

        # Read, version check and write run in one transaction so two saves that
        # saw the same version cannot both succeed and silently drop one of them.
        @self.identity._transactional
        def save(transaction):
            note_doc = note_ref.get(transaction=transaction)
            if not note_doc.exists:
                raise IdentityError("모둠 기록을 찾을 수 없습니다.", 404, "NOTES_NOT_FOUND")
            note = note_doc.to_dict()

            current_version = note.get("version", 1)

            # Optimistic lock check
            if expected_version is not None and expected_version != current_version:
                return {
                    "conflict": True,
                    "current_version": current_version,
                    "shared_notes": {
                        "version": current_version,
                        "cards": note.get("cards", []),
                        "conclusion": note.get("conclusion", ""),
                        "checklist": note.get("checklist", []),
                        "mission_progress": note.get("mission_progress", {}),
                        "updated_by": note.get("updated_by", ""),
                        "updated_at": note.get("updated_at", ""),
                    },
                    "message": "다른 모둠원이 내용을 먼저 저장했습니다. 최신 내용을 확인하세요.",
                }

            new_version = current_version + 1
            now = _utc_now()

            cards = payload.get("cards") if isinstance(payload.get("cards"), list) else note.get("cards", [])
            conclusion = _clean_text(payload.get("conclusion"), "결론", 10000, False) if payload.get("conclusion") is not None else note.get("conclusion", "")
            checklist = payload.get("checklist") if isinstance(payload.get("checklist"), list) else note.get("checklist", [])
            mission_progress = self._merge_mission_progress(note, payload, role, actor, now)

            updated_note = {
                "version": new_version,
                "cards": cards,
                "conclusion": conclusion,
                "checklist": checklist,
                "mission_progress": mission_progress,
                "updated_by": actor["id"],
                "updated_at": now,
            }
            transaction.update(note_ref, updated_note)
            return {
                "conflict": False,
                "version": new_version,
                "shared_notes": updated_note,
            }

        result = save(tx)
        if result["conflict"]:
            return result
        new_version = result["version"]
        cards = result["shared_notes"]["cards"]

        if act.get("mode") == "jigsaw":
            self.record_process_event(
                activity_id=activity_id,
                class_id=act["class_id"],
                group_id=group_id,
                student_id=actor["id"] if role == "student" else None,
                event_type="artifact_version",
                details={"version": new_version, "cards_count": len(cards), "action": "sync_notes"},
            )

        return result

    def add_idea_card(
        self, actor: Dict[str, Any], activity_id: str, group_id: str, card_payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()
        self._verify_group_in_activity(group_id, activity_id)

        if act.get("status") in ("finished", "paused"):
            raise IdentityError("현재 상태에서는 아이디어를 추가할 수 없습니다.", 403, "ACTIVITY_STATUS_BLOCKED")

        text = _clean_text(card_payload.get("text") or card_payload.get("content"), "아이디어 카드 내용", 1000)
        category = str(card_payload.get("category") or card_payload.get("card_type") or "생각").strip()[:30]

        role = actor.get("role")
        user_role_label = "학생"
        author_name = actor.get("name", "학생")
        if role == "student":
            mem = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not mem.exists:
                raise IdentityError("해당 모둠의 학생만 카드를 추가할 수 있습니다.", 403, "ACCESS_DENIED")
            m_data = mem.to_dict()
            if act.get("mode") == "jigsaw":
                stage = (act.get("jigsaw_config") or {}).get("stage", "home_prep")
                allowed_group = m_data.get("expert_group_id") if stage == "expert_inquiry" else (m_data.get("home_group_id") or m_data.get("group_id"))
                if group_id != allowed_group:
                    stage_name = "전문가 탐구" if stage == "expert_inquiry" else "모집단"
                    raise IdentityError(f"현재 {stage_name} 단계에서 허용된 모둠에만 카드를 추가할 수 있습니다.", 403, "ACCESS_DENIED")
            else:
                if m_data.get("group_id") != group_id:
                    raise IdentityError("해당 모둠의 학생만 카드를 추가할 수 있습니다.", 403, "ACCESS_DENIED")
            user_role_label = m_data.get("role", "학생")
        elif role == "teacher":
            if act["teacher_id"] != actor["id"]:
                raise IdentityError("해당 활동의 담당 교사만 카드를 추가할 수 있습니다.", 403, "ACCESS_DENIED")
            user_role_label = "선생님"
        else:
            raise IdentityError("카드를 추가할 권한이 없습니다.", 403, "ACCESS_DENIED")

        note_ref = self.db.collection("inquirySharedNotes").document(group_id)
        note_doc = note_ref.get()
        if not note_doc.exists:
            raise IdentityError("공유 기록을 찾을 수 없습니다.", 404, "NOTES_NOT_FOUND")
        note = note_doc.to_dict()

        cards = list(note.get("cards", []))
        now = _utc_now()
        new_card = {
            "id": _ident(),
            "student_id": actor["id"],
            "author_name": author_name,
            "role": user_role_label,
            "text": text,
            "category": category,
            "created_at": now,
        }
        cards.append(new_card)

        new_version = note.get("version", 1) + 1
        note_ref.update({
            "version": new_version,
            "cards": cards,
            "updated_by": actor["id"],
            "updated_at": now,
        })

        if act.get("mode") == "jigsaw":
            self.record_process_event(
                activity_id=activity_id,
                class_id=act["class_id"],
                group_id=group_id,
                student_id=actor["id"] if role == "student" else None,
                event_type="artifact_version",
                details={"version": new_version, "cards_count": len(cards), "action": "add_card"},
            )

        return {
            "card": new_card,
            "version": new_version,
            "cards_count": len(cards),
        }

    def update_group_reflection(
        self, actor: Dict[str, Any], activity_id: str, group_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()
        self._verify_group_in_activity(group_id, activity_id)

        if act.get("status") == "finished":
            raise IdentityError("종료된 활동은 성찰을 수정할 수 없습니다.", 403, "ACTIVITY_FINISHED")

        role = actor.get("role")
        if role == "student":
            mem = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not mem.exists or mem.to_dict().get("group_id") != group_id:
                raise IdentityError("해당 모둠원만 성찰을 작성할 수 있습니다.", 403, "ACCESS_DENIED")
        elif role == "teacher":
            if act["teacher_id"] != actor["id"]:
                raise IdentityError("해당 활동의 담당 교사만 성찰을 수정할 수 있습니다.", 403, "ACCESS_DENIED")
        else:
            raise IdentityError("성찰을 수정할 권한이 없습니다.", 403, "ACCESS_DENIED")

        praise = _clean_text(payload.get("collaboration_praise"), "협력 칭찬", 2000, False)
        evidence = _clean_text(payload.get("evidence_used"), "탐구 근거", 2000, False)
        improvements = _clean_text(payload.get("next_improvements"), "개선점", 2000, False)
        now = _utc_now()

        ref_data = {
            "id": group_id,
            "group_id": group_id,
            "activity_id": activity_id,
            "collaboration_praise": praise,
            "evidence_used": evidence,
            "next_improvements": improvements,
            "updated_by": actor["id"],
            "updated_at": now,
        }
        self.db.collection("inquiryGroupReflections").document(group_id).set(ref_data)

        return {
            "saved": True,
            "collaboration_praise": praise,
            "evidence_used": evidence,
            "next_improvements": improvements,
            "updated_at": now,
        }

    # --------------------------------------------------------------------------
    # Exit Tickets (Strict Individual Privacy)
    # --------------------------------------------------------------------------
    def submit_exit_ticket(self, actor: Dict[str, Any], activity_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(actor, dict) or actor.get("role") != "student":
            raise IdentityError("출구 티켓은 학생만 제출할 수 있습니다.", 403, "STUDENT_ONLY")

        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()
        self._verify_class_access(actor, act["class_id"], required_role="student")

        mem = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
        if not mem.exists:
            raise IdentityError("모둠에 배정된 후 출구 티켓을 제출할 수 있습니다.", 400, "NOT_ASSIGNED")
        group_id = mem.to_dict().get("group_id")

        contribution = _clean_text(payload.get("my_contribution"), "내가 기여한 점", 2000)
        learned = _clean_text(payload.get("learned_new"), "새롭게 알게 된 점", 2000)
        questions = _clean_text(payload.get("remaining_questions"), "더 알고 싶은 점", 2000, False)
        now = _utc_now()

        ticket_id = f"{activity_id}__{actor['id']}"
        self.db.collection("inquiryExitTickets").document(ticket_id).set({
            "id": ticket_id,
            "activity_id": activity_id,
            "group_id": group_id,
            "student_id": actor["id"],
            "my_contribution": contribution,
            "learned_new": learned,
            "remaining_questions": questions,
            "submitted_at": now,
        })

        return {
            "submitted": True,
            "activity_id": activity_id,
            "student_id": actor["id"],
            "submitted_at": now,
        }

    # --------------------------------------------------------------------------
    # Teacher Observation Notes & Activity Summary
    # --------------------------------------------------------------------------
    def save_teacher_note(self, actor: Dict[str, Any], activity_id: str, group_id: str, note: str) -> Dict[str, Any]:
        self._verify_activity_owner(actor, activity_id)
        self._verify_group_in_activity(group_id, activity_id)
        note_text = _clean_text(note, "교사 관찰 기록", 5000, False)
        now = _utc_now()

        t_id = f"{activity_id}__{group_id}"
        self.db.collection("inquiryTeacherNotes").document(t_id).set({
            "id": t_id,
            "activity_id": activity_id,
            "group_id": group_id,
            "teacher_id": actor["id"],
            "note": note_text,
            "created_at": now,
            "updated_at": now,
        })
        return {"saved": True, "note": note_text, "updated_at": now}

    def get_activity_summary(self, actor: Dict[str, Any], activity_id: str) -> Dict[str, Any]:
        act = self._verify_activity_owner(actor, activity_id)
        groups = self._fetch_activity_groups_detail(activity_id)

        # Exit tickets
        tickets_snaps = self.db.collection("inquiryExitTickets").where("activity_id", "==", activity_id).stream()
        exit_tickets = []
        for t_snap in tickets_snaps:
            t = t_snap.to_dict()
            s_id = t.get("student_id")
            s_doc = self.db.collection("students").document(s_id).get() if s_id else None
            s_name = (s_doc.to_dict() if s_doc and s_doc.exists else {}).get("name", s_id)
            mem_rec = core_store.class_membership_collection(self.db).where("student_id", "==", s_id).limit(1).get()
            s_num = mem_rec[0].to_dict().get("number", "") if mem_rec else ""

            # group name
            g_obj = next((g for g in groups if g["id"] == t.get("group_id")), None)
            g_name = g_obj.get("name", "") if g_obj else ""

            exit_tickets.append({
                "id": t["id"],
                "student_id": s_id,
                "student_name": s_name,
                "student_number": s_num,
                "group_name": g_name,
                "my_contribution": t.get("my_contribution", ""),
                "learned_new": t.get("learned_new", ""),
                "remaining_questions": t.get("remaining_questions", ""),
                "submitted_at": t.get("submitted_at", ""),
            })

        try:
            exit_tickets.sort(key=lambda x: int(x["student_number"]) if str(x["student_number"]).isdigit() else 9999)
        except Exception:
            pass

        total_members = sum(len(g.get("members", [])) for g in groups)

        return {
            "activity": {
                "id": act["id"],
                "class_id": act["class_id"],
                "title": act["title"],
                "learning_goal": act["learning_goal"],
                "status": act.get("status", "waiting"),
                "entry_code": act.get("entry_code", ""),
                "code_active": act.get("code_active", True),
                "stages": act.get("stages", []),
                "current_stage_index": act.get("current_stage_index", 0),
                "expected_duration": act.get("expected_duration", 40),
                "created_at": act.get("created_at", ""),
                "mission_config": act.get("mission_config", {}),
                "mission_status": self._resolve_mission_status(act.get("mission_config", {})),
            },
            "stats": {
                "group_count": len(groups),
                "total_members": total_members,
                "exit_tickets_count": len(exit_tickets),
            },
            "groups": groups,
            "exit_tickets": exit_tickets,
        }

    # --------------------------------------------------------------------------
    # Mission Status with Graceful Degradation
    # --------------------------------------------------------------------------
    def _resolve_mission_status(self, mission_config: Dict[str, Any]) -> Dict[str, Any]:
        if not mission_config:
            return {"enabled": False}

        mission_type = mission_config.get("type") or "custom"
        result: Dict[str, Any] = {
            "enabled": True,
            "type": mission_type,
            "description": mission_config.get("description", ""),
            "target": mission_config.get("target", ""),
            "available": True,
        }

        if mission_type == "quiz":
            problem_id = mission_config.get("problem_id")
            if not problem_id:
                result["available"] = False
                result["message"] = "연결된 퀴즈 문항 ID가 없습니다."
                return result

            try:
                prob_doc = self.db.collection("problems").document(problem_id).get()
                if prob_doc.exists:
                    p = prob_doc.to_dict()
                    result["available"] = True
                    result["problem_id"] = problem_id
                    result["title"] = p.get("title", "")
                    result["prompt"] = p.get("body", p.get("prompt", ""))
                    result["evaluation_mode"] = p.get("evaluation_mode", "essay")
                else:
                    result["available"] = False
                    result["message"] = "선택한 퀴즈 문항을 찾을 수 없습니다. (삭제되었거나 접근 불가)"
                    result["fallback_title"] = mission_config.get("title", "연결된 퀴즈")
            except Exception:
                result["available"] = False
                result["message"] = "선택한 퀴즈 문항을 확인할 수 없습니다."
                result["fallback_title"] = mission_config.get("title", "연결된 퀴즈")

        elif mission_type == "game":
            game_id = mission_config.get("game_id")
            if not game_id:
                result["available"] = False
                result["message"] = "연결된 게임 모듈 ID가 없습니다."
                return result

            known_games = {
                "fraction_blitz": "⚡ 분수 연산 스피드 챌린지 (수학)",
                "word_match": "🧩 교과 핵심 어휘 매칭 (다교과)",
            }
            if game_id in REMOVED_ENGINE_GAME_IDS:
                result["available"] = False
                result["message"] = ENGINE_GAME_MISSION_TEACHER_MESSAGE
                result["fallback_title"] = mission_config.get("title", f"게임 ({game_id})")
            elif game_id in known_games:
                result["available"] = True
                result["game_id"] = game_id
                result["title"] = known_games[game_id]
            else:
                result["available"] = False
                result["message"] = f"지정된 학습 게임('{game_id}')을 현재 서버에서 찾을 수 없습니다."
                result["fallback_title"] = mission_config.get("title", f"게임 ({game_id})")

        return result

    def verify_game_launch(
        self, actor: Dict[str, Any], activity_id: str, game_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Validate activity-class-game-group binding and student membership before game launch."""
        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        if act.get("status") == "finished":
            raise IdentityError("종료된 활동입니다.", 403, "ACTIVITY_FINISHED")
        if act.get("status") == "paused":
            raise IdentityError("활동이 현재 일시 정지 상태입니다. 선생님의 안내를 기다려 주세요.", 403, "ACTIVITY_PAUSED")

        role = actor.get("role")
        group_id = None
        group_name = None

        if role == "student":
            self._verify_student_in_class(actor["id"], act["class_id"])
            mem = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not mem.exists:
                raise IdentityError("아직 모둠에 배정되지 않았습니다. 선생님께 문의해 주세요.", 403, "NOT_ASSIGNED_TO_GROUP")
            group_id = mem.to_dict().get("group_id")
            grp_doc = self.db.collection("inquiryGroups").document(group_id).get()
            group_name = (grp_doc.to_dict() if grp_doc.exists else {}).get("name", "우리 모둠")
        elif role == "teacher":
            if act.get("teacher_id") != actor.get("id"):
                raise IdentityError("해당 활동의 담당 교사만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
            group_name = "교사 확인"
        else:
            raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")

        mission_config = act.get("mission_config") or {}
        if mission_config.get("type") != "game":
            raise IdentityError("이 활동의 협력 미션은 학습 게임이 아닙니다.", 400, "INVALID_MISSION_TYPE")

        expected_game_id = mission_config.get("game_id")
        if not expected_game_id:
            raise IdentityError("활동에 연계된 게임 정보가 없습니다.", 400, "GAME_NOT_CONFIGURED")

        if game_id and game_id != expected_game_id:
            raise IdentityError("요청한 게임이 활동의 연계 게임과 일치하지 않습니다.", 400, "GAME_MISMATCH")

        if expected_game_id in REMOVED_ENGINE_GAME_IDS:
            message = ENGINE_GAME_MISSION_TEACHER_MESSAGE if role == "teacher" else ENGINE_GAME_MISSION_STUDENT_MESSAGE
            raise IdentityError(message, 409, "ENGINE_GAME_RETIRED")

        mission_status = self._resolve_mission_status(mission_config)
        game_title = mission_status.get("title") or mission_config.get("title") or expected_game_id

        room_code = None
        is_running = False
        if self.db and act.get("class_id"):
            try:
                room_doc = self.db.collection("gameRooms").document(f"{expected_game_id}__{act['class_id']}").get()
                if room_doc.exists:
                    rd = room_doc.to_dict() or {}
                    if rd.get("status") == "running":
                        is_running = True
                        room_code = rd.get("room_code")
            except Exception:
                pass

        return {
            "verified": True,
            "activity_id": act["id"],
            "class_id": act["class_id"],
            "group_id": group_id,
            "group_name": group_name,
            "game_id": expected_game_id,
            "game_title": game_title,
            "room_code": room_code,
            "room_mode": "shared_class",
            "is_running": is_running,
            "room_notice": "학급 공용 게임 방에 모둠 협력으로 참여합니다.",
            "launch_url": f"/student/game-entry.html?activity_id={act['id']}&game_id={expected_game_id}",
        }

    # --------------------------------------------------------------------------
    # Group File Submission & In-App Presentation (PDF & PPTX)
    # --------------------------------------------------------------------------
    MAX_GROUP_FILES = 5

    def _extract_pptx_slides(self, file_bytes: bytes) -> List[Dict[str, Any]]:
        from .inquiry_pptx import extract_pptx_slides
        return extract_pptx_slides(file_bytes)

    def upload_group_file(
        self, actor: Dict[str, Any], activity_id: str, group_id: str, filename: str, file_bytes: bytes, mime_type: Optional[str] = None
    ) -> Dict[str, Any]:
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("탐구 활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        if act.get("status") == "finished":
            raise IdentityError("종료된 활동에는 자료를 제출할 수 없습니다.", 403, "ACTIVITY_FINISHED")
        if act.get("status") == "paused":
            raise IdentityError("활동이 일시 정지되어 자료를 업로드할 수 없습니다.", 403, "ACTIVITY_PAUSED")

        self._verify_group_in_activity(group_id, activity_id)

        role = actor.get("role")
        uploader_name = actor.get("name") or actor["id"]
        if role == "teacher":
            if act.get("teacher_id") != actor["id"]:
                raise IdentityError("해당 활동의 담당 교사만 자료를 업로드할 수 있습니다.", 403, "ACCESS_DENIED")
        elif role == "student":
            self._verify_class_access(actor, act["class_id"], required_role="student")
            m_doc = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not m_doc.exists:
                raise IdentityError("소속 모둠에만 자료를 제출할 수 있습니다.", 403, "ACCESS_DENIED")
            m_data = m_doc.to_dict()
            if act.get("mode") == "jigsaw":
                stage = (act.get("jigsaw_config") or {}).get("stage", "home_prep")
                allowed_group = m_data.get("expert_group_id") if stage == "expert_inquiry" else (m_data.get("home_group_id") or m_data.get("group_id"))
                if group_id != allowed_group:
                    stage_name = "전문가 탐구" if stage == "expert_inquiry" else "모집단"
                    raise IdentityError(f"현재 {stage_name} 단계에서 허용된 모둠에만 자료를 제출할 수 있습니다.", 403, "ACCESS_DENIED")
            else:
                if m_data.get("group_id") != group_id:
                    raise IdentityError("소속 모둠에만 자료를 제출할 수 있습니다.", 403, "ACCESS_DENIED")
        else:
            raise IdentityError("유효한 역할이 아닙니다.", 403, "ACCESS_DENIED")

        clean_filename, file_type = self._validate_file_upload(filename, file_bytes)

        # Quota check: max 5 active files per group
        active_snaps = list(
            self.db.collection("inquiryFiles")
            .where("activity_id", "==", activity_id)
            .where("group_id", "==", group_id)
            .stream()
        )
        active_count = sum(1 for f in active_snaps if (f.to_dict() or {}).get("status") == "active")
        if active_count >= self.MAX_GROUP_FILES:
            raise IdentityError("모둠당 최대 5개까지만 제출할 수 있습니다. 기존 파일을 삭제한 후 다시 시도해 주세요.", 400, "FILE_LIMIT_EXCEEDED")

        file_id = _ident()
        sha256 = hashlib.sha256(file_bytes).hexdigest()
        now = _utc_now()
        storage_path = f"inquiry_materials/{file_id}"

        # Store blob in bucket or local test fallback
        if self.bucket is not None:
            try:
                blob = self.bucket.blob(storage_path)
                content_type = "application/pdf" if file_type == "pdf" else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
                blob.upload_from_string(file_bytes, content_type=content_type)
            except Exception as e:
                raise IdentityError(f"클라우드 저장소(Storage) 업로드에 실패했습니다: {e}", 500, "STORAGE_UPLOAD_FAILED")
        else:
            self._require_cloud_storage()
            self._storage_blobs[file_id] = file_bytes

        file_meta = {
            "id": file_id,
            "activity_id": activity_id,
            "group_id": group_id,
            "class_id": act["class_id"],
            "file_name": clean_filename,
            "file_type": file_type,
            "file_size": len(file_bytes),
            "sha256": sha256,
            "uploader_id": actor["id"],
            "uploader_name": uploader_name,
            "uploaded_at": now,
            "status": "active",
            "storage_path": storage_path,
        }
        self.db.collection("inquiryFiles").document(file_id).set(file_meta)

        if act.get("mode") == "jigsaw":
            self.record_process_event(
                activity_id=activity_id,
                class_id=act["class_id"],
                group_id=group_id,
                student_id=actor["id"] if role == "student" else None,
                event_type="artifact_version",
                details={"action": "file_upload", "file_id": file_id, "file_name": clean_filename, "file_type": file_type},
            )

        return {
            "ok": True,
            "file": file_meta,
        }

    def list_group_files(
        self, actor: Dict[str, Any], activity_id: str, group_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("탐구 활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        role = actor.get("role")
        if role == "teacher":
            if act.get("teacher_id") != actor["id"]:
                raise IdentityError("해당 활동의 담당 교사만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
        elif role == "student":
            self._verify_class_access(actor, act["class_id"], required_role="student")
            m_doc = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not m_doc.exists:
                raise IdentityError("아직 모둠에 배정되지 않았습니다.", 403, "NOT_ASSIGNED")
            m_data = m_doc.to_dict()
            if act.get("mode") == "jigsaw":
                stage = (act.get("jigsaw_config") or {}).get("stage", "home_prep")
                allowed_groups = {m_data.get("home_group_id"), m_data.get("expert_group_id"), m_data.get("group_id")} - {None}
                if stage in ("home_sharing", "final_submission"):
                    home_grp = m_data.get("home_group_id")
                    if home_grp:
                        peer_snaps = self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).where("home_group_id", "==", home_grp).stream()
                        for ps in peer_snaps:
                            eg = ps.to_dict().get("expert_group_id")
                            if eg:
                                allowed_groups.add(eg)
                if group_id and group_id not in allowed_groups:
                    raise IdentityError("다른 모둠의 자료에는 접근할 수 없습니다.", 403, "ACCESS_DENIED")
                if not group_id:
                    group_id = m_data.get("expert_group_id") if stage == "expert_inquiry" else (m_data.get("home_group_id") or m_data.get("group_id"))
            else:
                my_grp = m_data.get("group_id")
                if group_id and group_id != my_grp:
                    raise IdentityError("다른 모둠의 자료에는 접근할 수 없습니다.", 403, "ACCESS_DENIED")
                group_id = my_grp
        else:
            raise IdentityError("유효한 역할이 아닙니다.", 403, "ACCESS_DENIED")

        query = self.db.collection("inquiryFiles").where("activity_id", "==", activity_id)
        if group_id:
            query = query.where("group_id", "==", group_id)

        file_snaps = query.stream()
        results = []
        for s in file_snaps:
            d = s.to_dict()
            if d.get("status") == "active":
                results.append(d)

        results.sort(key=lambda x: x.get("uploaded_at", ""))
        return results

    def get_group_file(self, actor: Dict[str, Any], file_id: str) -> tuple[bytes, str, str, str]:
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        file_doc = self.db.collection("inquiryFiles").document(file_id).get()
        if not file_doc.exists:
            raise IdentityError("파일을 찾을 수 없습니다.", 404, "FILE_NOT_FOUND")
        file_meta = file_doc.to_dict()

        if file_meta.get("status") != "active":
            raise IdentityError("삭제되었거나 사용할 수 없는 파일입니다.", 404, "FILE_NOT_FOUND")

        activity_id = file_meta.get("activity_id")
        group_id = file_meta.get("group_id")

        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        role = actor.get("role")
        if role == "teacher":
            if act.get("teacher_id") != actor["id"]:
                raise IdentityError("해당 활동의 담당 교사만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
        elif role == "student":
            self._verify_class_access(actor, act["class_id"], required_role="student")
            m_doc = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not m_doc.exists:
                raise IdentityError("소속 모둠의 파일만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
            m_data = m_doc.to_dict()
            if act.get("mode") == "jigsaw":
                stage = (act.get("jigsaw_config") or {}).get("stage", "home_prep")
                allowed_groups = {m_data.get("home_group_id"), m_data.get("expert_group_id"), m_data.get("group_id")} - {None}
                if stage in ("home_sharing", "final_submission"):
                    home_grp = m_data.get("home_group_id")
                    if home_grp:
                        peer_snaps = self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).where("home_group_id", "==", home_grp).stream()
                        for ps in peer_snaps:
                            eg = ps.to_dict().get("expert_group_id")
                            if eg:
                                allowed_groups.add(eg)
                if group_id not in allowed_groups:
                    raise IdentityError("소속 모둠의 파일만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
            else:
                if m_data.get("group_id") != group_id:
                    raise IdentityError("소속 모둠의 파일만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
        else:
            raise IdentityError("유효한 역할이 아닙니다.", 403, "ACCESS_DENIED")

        file_bytes = None
        if self.bucket is not None:
            try:
                blob = self.bucket.blob(file_meta.get("storage_path", f"inquiry_materials/{file_id}"))
                if blob.exists():
                    file_bytes = blob.download_as_bytes()
                else:
                    raise IdentityError("클라우드 저장소에서 해당 파일 객체를 찾을 수 없습니다.", 404, "STORAGE_OBJECT_NOT_FOUND")
            except IdentityError:
                raise
            except Exception as e:
                raise IdentityError(f"클라우드 저장소(Storage) 파일 읽기 오류: {e}", 500, "STORAGE_READ_FAILED")
        else:
            self._require_cloud_storage()
            file_bytes = self._storage_blobs.get(file_id)

        if file_bytes is None:
            raise IdentityError("파일 본문 데이터를 불러올 수 없습니다.", 404, "FILE_CONTENT_NOT_FOUND")

        file_type = file_meta.get("file_type", "pdf")
        mime = "application/pdf" if file_type == "pdf" else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        return file_bytes, file_meta.get("file_name", "download"), mime, file_type

    def get_group_file_slides(self, actor: Dict[str, Any], file_id: str) -> Dict[str, Any]:
        file_bytes, file_name, _, file_type = self.get_group_file(actor, file_id)
        if file_type != "pptx":
            raise IdentityError("PPTX 파일만 슬라이드 내용을 추출할 수 있습니다.", 400, "INVALID_FILE_TYPE")

        slides = self._extract_pptx_slides(file_bytes)
        return {
            "file_id": file_id,
            "file_name": file_name,
            "file_type": "pptx",
            "total_slides": len(slides),
            "slides": slides,
        }

    def delete_group_file(self, actor: Dict[str, Any], file_id: str) -> Dict[str, Any]:
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        file_doc = self.db.collection("inquiryFiles").document(file_id).get()
        if not file_doc.exists:
            raise IdentityError("파일을 찾을 수 없습니다.", 404, "FILE_NOT_FOUND")
        file_meta = file_doc.to_dict()

        if file_meta.get("status") != "active":
            raise IdentityError("이미 삭제된 파일입니다.", 404, "FILE_NOT_FOUND")

        activity_id = file_meta.get("activity_id")
        group_id = file_meta.get("group_id")

        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        role = actor.get("role")
        if role == "teacher":
            if act.get("teacher_id") != actor["id"]:
                raise IdentityError("해당 활동의 담당 교사만 삭제할 수 있습니다.", 403, "ACCESS_DENIED")
        elif role == "student":
            self._verify_class_access(actor, act["class_id"], required_role="student")
            m_doc = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not m_doc.exists or m_doc.to_dict().get("group_id") != group_id:
                raise IdentityError("소속 모둠의 파일만 삭제할 수 있습니다.", 403, "ACCESS_DENIED")
        else:
            raise IdentityError("유효한 역할이 아닙니다.", 403, "ACCESS_DENIED")

        if self.bucket is not None:
            storage_path = file_meta.get("storage_path", f"inquiry_materials/{file_id}")
            blob = self.bucket.blob(storage_path)
            try:
                blob.delete()
            except Exception as e:
                if blob.exists():
                    raise IdentityError(f"클라우드 저장소(Storage) 파일 삭제 중 오류가 발생했습니다: {e}", 500, "STORAGE_DELETE_FAILED")
        else:
            self._require_cloud_storage()
            self._storage_blobs.pop(file_id, None)

        self.db.collection("inquiryFiles").document(file_id).update({"status": "deleted", "deleted_at": _utc_now()})

        return {"ok": True, "deleted": True, "file_id": file_id}

