"""Jigsaw Collaborative Learning ('직소 협동학습') Module for Cloud Firestore.

Implements:
1. Activity mode ('standard' vs 'jigsaw') and Jigsaw stage management (home_prep, expert_inquiry, home_sharing, final_submission).
2. Stable Home Group (모집단) and Expert Group (전문가 집단) formation with subtopic assignment.
3. Strict stage-based workspace isolation (student restricted to active stage group).
4. Individual subtopic summary notes (개인 소주제 정리) & expert products sharing.
5. Explanation self-report & teacher confirmation during home return/sharing.
6. Final Submission Gate validating subtopic completion and teacher exemptions (with reasons).
7. Purposeful process evidence ledger (산출물 버전, 설명 보고/확인, 단계 전환, 예외 기록; no surveillance).
8. Atomic transitions with optimistic concurrency control (revision check).
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any, Callable, Dict, List, Optional
import uuid

from .identity import IdentityError

JIGSAW_STAGES = ("home_prep", "expert_inquiry", "home_sharing", "final_submission")
STAGE_LABELS = {
    "home_prep": "모집단 준비",
    "expert_inquiry": "전문가 탐구",
    "home_sharing": "모집단 복귀·설명",
    "final_submission": "최종 제출",
}

VALID_PROCESS_EVENTS = {
    "artifact_version",
    "personal_summary_saved",
    "sharing_self_reported",
    "sharing_teacher_confirmed",
    "stage_transition",
    "exemption_recorded",
}


def _clean_text_jigsaw(value: Any, name: str, limit: int = 5000, required: bool = True) -> str:
    if value is None:
        if not required:
            return ""
        raise IdentityError(f"{name}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{name}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


class JigsawInquiryMixin:
    """Mixin for CloudInquiryService adding Jigsaw Collaborative Learning."""

    def _commit_jigsaw_revision(
        self,
        actor: Dict[str, Any],
        activity_id: str,
        expected_revision: Any,
        mutate: Callable[[Dict[str, Any], str, int], Dict[str, Any]],
        event_details: Optional[Callable[[str, int], Dict[str, Any]]] = None,
        event_type: str = "stage_transition",
        event_student_id: Optional[str] = None,
        require_expected_revision: bool = True,
    ) -> Dict[str, Any]:
        """Compare and update a jigsaw config, including its ledger event, atomically."""
        if require_expected_revision and (isinstance(expected_revision, bool) or not isinstance(expected_revision, int)):
            raise IdentityError("최신 활동 상태를 새로고침한 뒤 다시 시도해 주세요.", 400, "REVISION_REQUIRED")
        if expected_revision is not None and (isinstance(expected_revision, bool) or not isinstance(expected_revision, int)):
            raise IdentityError("활동 revision 형식이 올바르지 않습니다.", 400, "INVALID_REVISION")

        activity_ref = self.db.collection("inquiryActivities").document(activity_id)
        transaction = self.db.transaction()
        event_id = f"evt_{uuid.uuid4().hex}" if event_details else None
        now = datetime.now(timezone.utc).isoformat()

        @self.identity._transactional
        def commit(tx):
            snap = activity_ref.get(transaction=tx)
            if not snap.exists:
                raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
            activity = snap.to_dict() or {}
            if activity.get("teacher_id") != actor.get("id"):
                raise IdentityError("해당 활동에 대한 관리 권한이 없습니다.", 403, "ACCESS_DENIED")
            if activity.get("mode") != "jigsaw":
                raise IdentityError("직소 모드 활동에서만 변경할 수 있습니다.", 400, "NOT_JIGSAW_MODE")

            config = dict(activity.get("jigsaw_config") or {})
            current_revision = int(config.get("revision", 1))
            current_stage = config.get("stage", "home_prep")
            if expected_revision is not None and expected_revision != current_revision:
                raise IdentityError(
                    f"활동 상태가 변경되었습니다 (현재 revision: {current_revision}). 새로고침 후 다시 시도해 주세요.",
                    409,
                    "REVISION_CONFLICT",
                )

            result = mutate(config, current_stage, current_revision) or {}
            new_revision = current_revision + 1
            config["revision"] = new_revision
            tx.update(activity_ref, {"jigsaw_config": config, "updated_at": now})

            if event_details:
                event_ref = self.db.collection("inquiryProcessEvents").document(event_id)
                tx.create(event_ref, {
                    "id": event_id,
                    "activity_id": activity_id,
                    "class_id": activity.get("class_id", ""),
                    "group_id": None,
                    "student_id": event_student_id,
                    "event_type": event_type,
                    "details": event_details(current_stage, new_revision),
                    "created_at": now,
                })

            return {**result, "revision": new_revision}

        return commit(transaction)

    # --------------------------------------------------------------------------
    # Subtopics & Jigsaw Configuration
    # --------------------------------------------------------------------------
    def configure_jigsaw_topics(
        self, actor: Dict[str, Any], activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Configure or update subtopics for a jigsaw activity with optimistic locking."""
        act = self._verify_activity_owner(actor, activity_id)
        if act.get("mode") != "jigsaw":
            raise IdentityError("직소 모드 활동에서만 소주제를 설정할 수 있습니다.", 400, "NOT_JIGSAW_MODE")

        raw_topics = payload.get("topics")
        if not isinstance(raw_topics, list) or len(raw_topics) < 2:
            raise IdentityError("소주제는 최소 2개 이상 설정해야 합니다.", 400, "INVALID_TOPICS")

        cleaned_topics = []
        topic_ids = set()
        for idx, t in enumerate(raw_topics):
            if not isinstance(t, dict):
                continue
            t_id = str(t.get("id") or f"topic_{idx + 1}").strip()
            if t_id in topic_ids:
                raise IdentityError("소주제 ID가 중복되었습니다.", 400, "DUPLICATE_TOPIC_ID")
            topic_ids.add(t_id)

            title = _clean_text_jigsaw(t.get("title"), f"소주제 {idx + 1} 제목", 100)
            desc = str(t.get("description") or "").strip()[:500]
            cleaned_topics.append({
                "id": t_id,
                "title": title,
                "description": desc,
                "order_index": idx,
            })

        if len(cleaned_topics) < 2:
            raise IdentityError("유효한 소주제가 2개 이상 필요합니다.", 400, "INVALID_TOPICS")

        def mutate(config, _stage, _revision):
            config["topics"] = cleaned_topics
            return {"success": True, "topics": cleaned_topics}

        return self._commit_jigsaw_revision(
            actor,
            activity_id,
            payload.get("expected_revision"),
            mutate,
        )

    # --------------------------------------------------------------------------
    # Group Formation: Home Groups & Expert Groups
    # --------------------------------------------------------------------------
    def _build_jigsaw_group_writes(
        self, topics, num_home_groups, existing_home, existing_expert, activity_id, now, GROUP_COLORS
    ):
        """Build expert/home group definitions and write plans (reusing existing groups).

        Returns (home_groups, expert_groups, group_writes, group_resources)."""
        home_groups: List[Dict[str, Any]] = []
        expert_groups: Dict[str, Dict[str, Any]] = {}
        group_writes = []
        group_resources = []

        # Create/reuse Expert Groups (1 per subtopic)
        for t_idx, topic in enumerate(topics):
            t_id = topic["id"]
            if t_id in existing_expert:
                eg = existing_expert[t_id]
                eg_id = eg["id"]
                group_data = {**eg,
                    "name": f"전문가 {t_idx + 1}모둠 ({topic['title']})",
                    "status": "active",
                    "updated_at": now,
                }
                group_writes.append(("update", eg_id, {"name": group_data["name"], "status": "active", "updated_at": now}))
                expert_groups[t_id] = group_data
            else:
                eg_id = f"grp_exp_{uuid.uuid4().hex[:12]}"
                eg_data = {
                    "id": eg_id,
                    "activity_id": activity_id,
                    "name": f"전문가 {t_idx + 1}모둠 ({topic['title']})",
                    "color": GROUP_COLORS[t_idx % len(GROUP_COLORS)],
                    "order_index": 100 + t_idx,
                    "group_type": "expert",
                    "topic_id": t_id,
                    "status": "active",
                    "created_at": now,
                }
                group_writes.append(("set", eg_id, eg_data))
                group_resources.append(eg_id)
                expert_groups[t_id] = eg_data

        # Create/reuse Home Groups
        for h_idx in range(num_home_groups):
            if h_idx in existing_home:
                hg = existing_home[h_idx]
                hg_id = hg["id"]
                group_data = {**hg,
                    "name": f"{h_idx + 1}모둠 (모집단)",
                    "status": "active",
                    "updated_at": now,
                }
                group_writes.append(("update", hg_id, {"name": group_data["name"], "status": "active", "updated_at": now}))
                home_groups.append(group_data)
            else:
                hg_id = f"grp_home_{uuid.uuid4().hex[:12]}"
                hg_data = {
                    "id": hg_id,
                    "activity_id": activity_id,
                    "name": f"{h_idx + 1}모둠 (모집단)",
                    "color": GROUP_COLORS[h_idx % len(GROUP_COLORS)],
                    "order_index": h_idx,
                    "group_type": "home",
                    "topic_id": None,
                    "status": "active",
                    "created_at": now,
                }
                group_writes.append(("set", hg_id, hg_data))
                group_resources.append(hg_id)
                home_groups.append(hg_data)
        return home_groups, expert_groups, group_writes, group_resources

    def _build_jigsaw_student_assignments(
        self, manual_mapping, students, topics, home_groups, expert_groups, num_home_groups, num_topics, STANDARD_ROLES
    ):
        """Distribute students across home groups and topics (manual mapping or round-robin)."""
        # Distribute students across home groups and topics
        student_assignments = []
        if manual_mapping and isinstance(manual_mapping, list):
            # Validate manual student distribution
            for m in manual_mapping:
                s_id = m.get("student_id")
                hg_id = m.get("home_group_id") or home_groups[0]["id"]
                t_id = m.get("topic_id") or topics[0]["id"]
                if not isinstance(t_id, str) or t_id not in expert_groups:
                    raise IdentityError("선택한 소주제를 찾을 수 없습니다. 소주제를 확인한 뒤 다시 시도해 주세요.", 400, "INVALID_TOPIC_ID")
                eg_id = expert_groups[t_id]["id"]
                student_assignments.append({
                    "student_id": s_id,
                    "home_group_id": hg_id,
                    "expert_group_id": eg_id,
                    "topic_id": t_id,
                    "role": m.get("role", "진행자"),
                })
        else:
            # Automatic balanced round-robin distribution
            for s_idx, st in enumerate(students):
                h_idx = s_idx % num_home_groups
                t_idx = (s_idx // num_home_groups) % num_topics
                t_id = topics[t_idx]["id"]
                hg_id = home_groups[h_idx]["id"]
                eg_id = expert_groups[t_id]["id"]
                role = STANDARD_ROLES[t_idx % len(STANDARD_ROLES)]
                student_assignments.append({
                    "student_id": st["id"],
                    "home_group_id": hg_id,
                    "expert_group_id": eg_id,
                    "topic_id": t_id,
                    "role": role,
                })
        return student_assignments

    def _build_jigsaw_member_data(self, activity_id, student_assignments, now):
        """Build inquiryGroupMembers documents. Returns (member_data, member_ids)."""
        member_data = []
        member_ids = set()
        for assign in student_assignments:
            s_id = assign["student_id"]
            m_id = f"{activity_id}__{s_id}"
            member_ids.add(m_id)
            member_data.append((m_id, {
                "id": m_id,
                "activity_id": activity_id,
                "group_id": assign["home_group_id"],  # backward-compatibility default
                "home_group_id": assign["home_group_id"],
                "expert_group_id": assign["expert_group_id"],
                "topic_id": assign["topic_id"],
                "student_id": s_id,
                "role": assign["role"],
                "explanation_status": "pending",
                "explanation_note": "",
                "teacher_confirmed": False,
                "created_at": now,
                "updated_at": now,
            }))
        return member_data, member_ids

    def assign_jigsaw_groups(
        self, actor: Dict[str, Any], activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Form stable Home Groups and Expert Groups for Jigsaw collaborative inquiry."""
        act = self._verify_activity_owner(actor, activity_id)
        if act.get("mode") != "jigsaw":
            raise IdentityError("직소 모드 활동에서만 직소 모둠을 편성할 수 있습니다.", 400, "NOT_JIGSAW_MODE")

        config = dict(act.get("jigsaw_config") or {})
        topics = config.get("topics") or []
        if len(topics) < 2:
            raise IdentityError("직소 모둠을 편성하기 전에 먼저 2개 이상의 소주제를 설정해 주세요.", 400, "TOPICS_REQUIRED")

        current_rev = int(config.get("revision", 1))
        expected_rev = payload.get("expected_revision")
        if isinstance(expected_rev, bool) or not isinstance(expected_rev, int):
            raise IdentityError("최신 활동 상태를 새로고침한 뒤 다시 시도해 주세요.", 400, "REVISION_REQUIRED")
        if expected_rev != current_rev:
            raise IdentityError("동시 변경이 감지되었습니다. 최신 상태를 확인한 후 다시 시도해 주세요.", 409, "REVISION_CONFLICT")

        students = self.list_class_students(actor, act["class_id"])
        if not students:
            raise IdentityError("학급에 배정할 학생이 없습니다.", 400, "NO_STUDENTS")

        # Snapshot existing groups to inquiryGroupHistory before modifying
        existing_detail = self._fetch_activity_groups_detail(activity_id)
        now = datetime.now(timezone.utc).isoformat()
        history_id = uuid.uuid4().hex if existing_detail else None
        history_data = None
        if existing_detail:
            history_data = {
                "activity_id": activity_id,
                "snapshot_type": "jigsaw_assign",
                "data_json": json.dumps({"action": "jigsaw_assign", "timestamp": now, "groups": existing_detail}, ensure_ascii=False),
                "created_at": now,
            }

        # Manual or automated distribution
        manual_mapping = payload.get("manual_mapping")  # list of {student_id, home_group_name, topic_id}
        num_topics = len(topics)

        # 1. Prepare Home Groups & Expert Groups definitions
        # Home groups count: based on total students / num_topics
        num_students = len(students)
        num_home_groups = max(1, (num_students + num_topics - 1) // num_topics)

        from .inquiry_service import GROUP_COLORS, STANDARD_ROLES

        # Look up existing groups in this activity to preserve stable IDs if already formed
        existing_groups_ref = self.db.collection("inquiryGroups").where("activity_id", "==", activity_id).stream()
        existing_groups = [g.to_dict() for g in existing_groups_ref]

        existing_home = {g.get("order_index", 0): g for g in existing_groups if g.get("group_type") == "home"}
        existing_expert = {g.get("topic_id"): g for g in existing_groups if g.get("group_type") == "expert"}

        home_groups, expert_groups, group_writes, group_resources = self._build_jigsaw_group_writes(
            topics, num_home_groups, existing_home, existing_expert, activity_id, now, GROUP_COLORS
        )

        # Distribute students across home groups and topics
        student_assignments = self._build_jigsaw_student_assignments(
            manual_mapping, students, topics, home_groups, expert_groups, num_home_groups, num_topics, STANDARD_ROLES
        )

        # Prepare all writes first. The revision check and the complete group
        # replacement are committed together so stale requests cannot partially
        # overwrite another teacher's assignment.
        old_mems = list(self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).stream())
        member_data, member_ids = self._build_jigsaw_member_data(activity_id, student_assignments, now)

        event_id = f"evt_{uuid.uuid4().hex}"
        write_count = (
            len(group_writes)
            + (2 * len(group_resources))
            + sum(1 for old in old_mems if old.id not in member_ids)
            + len(member_data)
            + 2  # activity config + process event
            + (1 if history_data else 0)
        )
        if write_count > 500:
            raise IdentityError("한 번에 처리할 수 있는 모둠 수를 초과했습니다. 학생 수나 소주제를 나누어 다시 시도해 주세요.", 400, "ASSIGNMENT_TOO_LARGE")

        activity_ref = self.db.collection("inquiryActivities").document(activity_id)
        transaction = self.db.transaction()

        @self.identity._transactional
        def commit_assignment(tx):
            current_snap = activity_ref.get(transaction=tx)
            if not current_snap.exists:
                raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
            current_activity = current_snap.to_dict() or {}
            if current_activity.get("teacher_id") != actor.get("id"):
                raise IdentityError("해당 활동에 대한 관리 권한이 없습니다.", 403, "ACCESS_DENIED")
            if current_activity.get("mode") != "jigsaw":
                raise IdentityError("직소 모드 활동에서만 직소 모둠을 편성할 수 있습니다.", 400, "NOT_JIGSAW_MODE")

            current_config = dict(current_activity.get("jigsaw_config") or {})
            latest_revision = int(current_config.get("revision", 1))
            if latest_revision != expected_rev:
                raise IdentityError("동시 변경이 감지되었습니다. 최신 상태를 확인한 후 다시 시도해 주세요.", 409, "REVISION_CONFLICT")
            if current_config.get("topics") != topics:
                raise IdentityError("소주제 설정이 변경되었습니다. 새로고침 후 다시 편성해 주세요.", 409, "REVISION_CONFLICT")

            for operation, group_id_to_write, data in group_writes:
                group_ref = self.db.collection("inquiryGroups").document(group_id_to_write)
                if operation == "update":
                    tx.update(group_ref, data)
                else:
                    tx.set(group_ref, data)

            for group_id_to_write in group_resources:
                tx.set(self.db.collection("inquirySharedNotes").document(group_id_to_write), {
                    "id": group_id_to_write,
                    "group_id": group_id_to_write,
                    "activity_id": activity_id,
                    "version": 1,
                    "cards": [],
                    "conclusion": "",
                    "checklist": [],
                    "mission_progress": {},
                    "updated_by": actor["id"],
                    "updated_at": now,
                })
                tx.set(self.db.collection("inquiryGroupReflections").document(group_id_to_write), {
                    "id": group_id_to_write,
                    "group_id": group_id_to_write,
                    "activity_id": activity_id,
                    "collaboration_praise": "",
                    "evidence_used": "",
                    "next_improvements": "",
                    "updated_by": actor["id"],
                    "updated_at": now,
                })

            members_ref = self.db.collection("inquiryGroupMembers")
            for old in old_mems:
                if old.id not in member_ids:
                    tx.delete(members_ref.document(old.id))
            for member_id, data in member_data:
                tx.set(members_ref.document(member_id), data)

            if history_data:
                tx.set(self.db.collection("inquiryGroupHistory").document(history_id), history_data)

            new_config = dict(current_config)
            new_rev = latest_revision + 1
            new_config["revision"] = new_rev
            new_config["stage"] = "home_prep"
            tx.update(activity_ref, {"jigsaw_config": new_config, "updated_at": now})
            tx.create(self.db.collection("inquiryProcessEvents").document(event_id), {
                "id": event_id,
                "activity_id": activity_id,
                "class_id": current_activity.get("class_id", ""),
                "group_id": None,
                "student_id": None,
                "event_type": "stage_transition",
                "details": {"stage": "home_prep", "action": "jigsaw_assign", "revision": new_rev},
                "created_at": now,
            })
            return new_rev

        new_rev = commit_assignment(transaction)

        act_updated = self.get_activity(actor, activity_id)
        return {
            "success": True,
            "revision": new_rev,
            "stage": "home_prep",
            "home_groups": home_groups,
            "expert_groups": list(expert_groups.values()) if isinstance(expert_groups, dict) else expert_groups,
            "activity": act_updated,
        }

    # --------------------------------------------------------------------------
    # Stage Transitions with Concurrency / Revision Lock
    # --------------------------------------------------------------------------
    def set_jigsaw_stage(
        self, actor: Dict[str, Any], activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Atomically transition jigsaw stage with optimistic concurrency control."""
        act = self._verify_activity_owner(actor, activity_id)
        if act.get("mode") != "jigsaw":
            raise IdentityError("직소 모드 활동에서만 단계를 전환할 수 있습니다.", 400, "NOT_JIGSAW_MODE")

        new_stage = str(payload.get("stage") or "").strip()
        if new_stage not in JIGSAW_STAGES:
            raise IdentityError(
                f"유효한 직소 단계가 아닙니다. ({', '.join(JIGSAW_STAGES)})",
                400,
                "INVALID_JIGSAW_STAGE",
            )

        def mutate(config, current_stage, _revision):
            if current_stage not in JIGSAW_STAGES:
                raise IdentityError("현재 직소 단계 데이터가 올바르지 않습니다.", 409, "INVALID_CURRENT_STAGE")
            config["stage"] = new_stage
            return {
                "success": True,
                "activity_id": activity_id,
                "stage": new_stage,
                "stage_label": STAGE_LABELS.get(new_stage, new_stage),
            }

        return self._commit_jigsaw_revision(
            actor,
            activity_id,
            payload.get("expected_revision"),
            mutate,
            event_details=lambda current, revision: {
                "from_stage": current,
                "to_stage": new_stage,
                "revision": revision,
                "teacher_id": actor["id"],
            },
        )

    # --------------------------------------------------------------------------
    # Personal Subtopic Summary Notes (개인 소주제 정리)
    # --------------------------------------------------------------------------
    def save_personal_summary(
        self, actor: Dict[str, Any], activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Save a student's personal notes on their assigned subtopic."""
        if not isinstance(actor, dict) or actor.get("role") != "student":
            raise IdentityError("개인 소주제 정리는 학생만 저장할 수 있습니다.", 403, "STUDENT_ONLY")

        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()
        config = act.get("jigsaw_config") or {}
        if act.get("mode") != "jigsaw" or config.get("stage", "home_prep") != "expert_inquiry":
            raise IdentityError("전문가 탐구 단계에서만 개인 소주제를 정리할 수 있습니다.", 400, "INVALID_JIGSAW_STAGE")
        if act.get("status") in ("finished", "paused"):
            raise IdentityError("현재 상태에서는 내용을 저장할 수 없습니다.", 403, "ACTIVITY_STATUS_BLOCKED")

        mem = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
        if not mem.exists:
            raise IdentityError("모둠에 배정된 후 소주제 정리를 작성할 수 있습니다.", 400, "NOT_ASSIGNED")
        m_data = mem.to_dict()
        topic_id = m_data.get("topic_id")
        if not topic_id:
            raise IdentityError("배정된 담당 소주제가 없습니다.", 400, "NO_TOPIC_ASSIGNED")

        summary_text = _clean_text_jigsaw(payload.get("summary_text"), "개인 소주제 정리 내용", 10000, False)
        raw_points = payload.get("key_points")
        key_points = [str(p).strip() for p in raw_points if str(p).strip()] if isinstance(raw_points, list) else []

        now = datetime.now(timezone.utc).isoformat()
        doc_id = f"{activity_id}__{actor['id']}"

        data = {
            "id": doc_id,
            "activity_id": activity_id,
            "student_id": actor["id"],
            "topic_id": topic_id,
            "summary_text": summary_text,
            "key_points": key_points,
            "updated_at": now,
        }
        self.db.collection("inquiryPersonalSummaries").document(doc_id).set(data)

        self.record_process_event(
            activity_id=activity_id,
            class_id=act["class_id"],
            student_id=actor["id"],
            group_id=m_data.get("expert_group_id"),
            event_type="personal_summary_saved",
            details={"topic_id": topic_id, "points_count": len(key_points)},
        )

        return {"success": True, "saved": True, "summary": data}

    def get_personal_summary(
        self, actor: Dict[str, Any], activity_id: str, student_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Fetch a personal subtopic summary for the actor or a student."""
        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        target_student_id = actor["id"]
        role = actor.get("role")
        if role == "teacher":
            if act.get("teacher_id") != actor.get("id"):
                raise IdentityError("담당 교사만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
            if student_id:
                target_student_id = student_id
        elif role == "student":
            if student_id and student_id != actor["id"]:
                # During home_sharing, students in the same home group can read each other's summary
                config = act.get("jigsaw_config") or {}
                if config.get("stage") in ("home_sharing", "final_submission"):
                    my_m = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
                    other_m = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{student_id}").get()
                    if my_m.exists and other_m.exists:
                        if my_m.to_dict().get("home_group_id") == other_m.to_dict().get("home_group_id"):
                            target_student_id = student_id
                        else:
                            raise IdentityError("같은 모집단 모둠원의 정리만 열람할 수 있습니다.", 403, "ACCESS_DENIED")
                    else:
                        raise IdentityError("모둠 소속을 확인할 수 없습니다.", 403, "ACCESS_DENIED")
                else:
                    raise IdentityError("다른 학생의 개인 정리는 열람할 수 없습니다.", 403, "ACCESS_DENIED")

        doc = self.db.collection("inquiryPersonalSummaries").document(f"{activity_id}__{target_student_id}").get()
        if doc.exists:
            d_dict = doc.to_dict() or {}
            return {
                "found": True,
                "summary": d_dict,
                **d_dict,
            }
        default_summary = {
            "activity_id": activity_id,
            "student_id": target_student_id,
            "summary_text": "",
            "key_points": [],
            "updated_at": "",
        }
        return {
            "found": False,
            "summary": default_summary,
            **default_summary,
        }

    # --------------------------------------------------------------------------
    # Home Group Sharing & Explanations (설명 완료 보고 및 교사 확인)
    # --------------------------------------------------------------------------
    def report_jigsaw_explanation(
        self, actor: Dict[str, Any], activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Student self-reports explanation of their subtopic in the home group."""
        if not isinstance(actor, dict) or actor.get("role") != "student":
            raise IdentityError("설명 완료 보고는 학생만 제출할 수 있습니다.", 403, "STUDENT_ONLY")

        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        config = act.get("jigsaw_config") or {}
        if config.get("stage") != "home_sharing":
            raise IdentityError("설명 완료 보고는 '모집단 복귀·설명' 단계에서만 가능합니다.", 400, "INVALID_STAGE")

        mem_ref = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}")
        mem = mem_ref.get()
        if not mem.exists:
            raise IdentityError("배정 정보를 찾을 수 없습니다.", 400, "NOT_ASSIGNED")
        m_data = mem.to_dict()

        note = str(payload.get("note") or "").strip()[:500]
        now = datetime.now(timezone.utc).isoformat()

        mem_ref.update({
            "explanation_status": "completed",
            "explanation_note": note,
            "updated_at": now,
        })

        self.record_process_event(
            activity_id=activity_id,
            class_id=act["class_id"],
            student_id=actor["id"],
            group_id=m_data.get("home_group_id"),
            event_type="sharing_self_reported",
            details={"topic_id": m_data.get("topic_id"), "note": note},
        )

        return {
            "success": True,
            "reported": True,
            "status": "reported",
            "explanation_status": "completed",
            "updated_at": now,
        }

    def confirm_jigsaw_explanation(
        self, actor: Dict[str, Any], activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Teacher confirms that student has explained their subtopic."""
        act = self._verify_activity_owner(actor, activity_id)
        student_id = str(payload.get("student_id") or "").strip()
        if not student_id:
            raise IdentityError("확인할 student_id가 필요합니다.", 400, "STUDENT_ID_REQUIRED")

        mem_ref = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{student_id}")
        mem = mem_ref.get()
        if not mem.exists:
            raise IdentityError("해당 학생의 활동 배정 정보를 찾을 수 없습니다.", 404, "STUDENT_NOT_ASSIGNED")
        m_data = mem.to_dict()

        confirmed = bool(payload.get("confirmed", True))
        now = datetime.now(timezone.utc).isoformat()

        mem_ref.update({
            "teacher_confirmed": confirmed,
            "updated_at": now,
        })

        self.record_process_event(
            activity_id=activity_id,
            class_id=act["class_id"],
            student_id=student_id,
            group_id=m_data.get("home_group_id"),
            event_type="sharing_teacher_confirmed",
            details={"confirmed": confirmed, "teacher_id": actor["id"]},
        )

        return {
            "success": True,
            "confirmed": confirmed,
            "teacher_confirmed": confirmed,
            "student_id": student_id,
            "updated_at": now,
        }

    # --------------------------------------------------------------------------
    # Exemption / Absence Handling (결석·면제 교사 예외 승인)
    # --------------------------------------------------------------------------
    def set_student_jigsaw_exemption(
        self, actor: Dict[str, Any], activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Record teacher exemption / absence with explicit reason."""
        act = self._verify_activity_owner(actor, activity_id)
        student_id = str(payload.get("student_id") or "").strip()
        if not student_id:
            raise IdentityError("student_id가 필요합니다.", 400, "STUDENT_ID_REQUIRED")

        reason = _clean_text_jigsaw(payload.get("reason"), "면제/예외 사유", 500)
        exempt = bool(payload.get("exempt", payload.get("is_exempt", True)))
        topic_id = str(payload.get("topic_id") or "").strip()

        now = datetime.now(timezone.utc).isoformat()

        def mutate(config, _stage, _revision):
            exemptions = list(config.get("exemptions") or [])
            exemptions = [e for e in exemptions if not (
                e.get("student_id") == student_id and (not topic_id or e.get("topic_id") == topic_id)
            )]
            if exempt:
                exemptions.append({
                    "student_id": student_id,
                    "topic_id": topic_id,
                    "reason": reason,
                    "approved_by": actor["id"],
                    "created_at": now,
                })
            config["exemptions"] = exemptions
            return {"success": True, "exempt": exempt, "exemptions": exemptions}

        return self._commit_jigsaw_revision(
            actor,
            activity_id,
            None,
            mutate,
            event_details=lambda _stage, _revision: {
                "exempt": exempt,
                "reason": reason,
                "topic_id": topic_id,
                "approved_by": actor["id"],
            },
            event_type="exemption_recorded",
            event_student_id=student_id,
            require_expected_revision=False,
        )

    # --------------------------------------------------------------------------
    # Final Submission Gate & Submission
    # --------------------------------------------------------------------------
    def check_final_submission_gate(
        self, actor: Dict[str, Any], activity_id: str, group_id: str
    ) -> Dict[str, Any]:
        """Validate whether all required subtopics in a home group are completed or exempted."""
        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        role = actor.get("role")
        if role == "teacher":
            if act["teacher_id"] != actor["id"]:
                raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")
        elif role == "student":
            mem = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not mem.exists or mem.to_dict().get("home_group_id") != group_id:
                raise IdentityError("소속 모집단 모둠만 검사할 수 있습니다.", 403, "ACCESS_DENIED")
        else:
            raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

        config = act.get("jigsaw_config") or {}
        if act.get("mode") != "jigsaw":
            raise IdentityError("직소 모드 활동에서만 최종 제출을 확인할 수 있습니다.", 400, "NOT_JIGSAW_MODE")
        if config.get("stage", "home_prep") != "final_submission":
            raise IdentityError("최종 제출 단계에서만 제출 가능 여부를 확인할 수 있습니다.", 400, "INVALID_JIGSAW_STAGE")

        group_doc = self.db.collection("inquiryGroups").document(group_id).get()
        group = group_doc.to_dict() if group_doc.exists else None
        if not group or group.get("activity_id") != activity_id or group.get("group_type") != "home":
            raise IdentityError("이 활동의 모집단 모둠을 확인할 수 없습니다.", 404, "HOME_GROUP_NOT_FOUND")

        topics = config.get("topics") or []
        if len(topics) < 2:
            raise IdentityError("최종 제출 전에 소주제를 먼저 설정해 주세요.", 400, "TOPICS_REQUIRED")
        exemptions = config.get("exemptions") or []

        # Find members in this home group
        m_snaps = self.db.collection("inquiryGroupMembers").where("activity_id", "==", activity_id).where("home_group_id", "==", group_id).stream()
        members = [m.to_dict() for m in m_snaps]

        missing = []
        status_by_topic = []

        for topic in topics:
            t_id = topic["id"]
            topic_members = [m for m in members if m.get("topic_id") == t_id]
            is_satisfied = False
            reason_msg = ""

            # A personal expert note is preparation evidence, not proof of sharing it
            # with the home group. Require a sharing report/teacher confirmation.
            for tm in topic_members:
                s_id = tm["student_id"]
                # Check for exemption
                ex = next((e for e in exemptions if e.get("student_id") == s_id and (not e.get("topic_id") or e.get("topic_id") == t_id)), None)
                if ex:
                    is_satisfied = True
                    reason_msg = f"교사 승인 예외 ({ex.get('reason', '면제')})"
                    break

                if tm.get("explanation_status") == "completed" or tm.get("teacher_confirmed"):
                    is_satisfied = True
                    reason_msg = "설명 완료"
                    break

            if not topic_members:
                # No member assigned to this topic in this home group!
                # Check class-wide exemption for this topic
                ex_topic = next((e for e in exemptions if e.get("topic_id") == t_id), None)
                if ex_topic:
                    is_satisfied = True
                    reason_msg = f"교사 승인 예외 ({ex_topic.get('reason')})"
                else:
                    reason_msg = "담당 학생 없음"

            status_by_topic.append({
                "topic_id": t_id,
                "title": topic["title"],
                "satisfied": is_satisfied,
                "status_label": reason_msg,
                "members_count": len(topic_members),
            })

            if not is_satisfied:
                missing.append({
                    "topic_id": t_id,
                    "title": topic["title"],
                    "reason": reason_msg or "설명 또는 산출물 미완료",
                })

        gate_passed = len(missing) == 0
        return {
            "group_id": group_id,
            "gate_passed": gate_passed,
            "can_submit": gate_passed,
            "status_by_topic": status_by_topic,
            "missing_topics": missing,
            "message": "모든 소주제의 준비가 확인되었습니다." if gate_passed else f"{len(missing)}개 소주제의 정리/설명이 아직 미완료 상태입니다.",
        }

    def submit_final_jigsaw(
        self, actor: Dict[str, Any], activity_id: str, group_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Submit final synthesis for the Home Group through the Gate."""
        gate_res = self.check_final_submission_gate(actor, activity_id, group_id)
        if not gate_res["gate_passed"]:
            raise IdentityError(
                f"최종 제출 게이트 미통과: {gate_res['message']}",
                400,
                "GATE_CHECK_FAILED",
            )

        raw_text = payload.get("conclusion") or payload.get("final_report")
        conclusion = _clean_text_jigsaw(raw_text, "최종 종합 결론", 10000, False)
        now = datetime.now(timezone.utc).isoformat()

        note_ref = self.db.collection("inquirySharedNotes").document(group_id)
        activity_ref = self.db.collection('inquiryActivities').document(activity_id)
        @self.identity._transactional
        def submit(tx):
            act_doc = activity_ref.get(transaction=tx)
            note_doc = note_ref.get(transaction=tx)
            act = act_doc.to_dict() or {}
            if not act_doc.exists or act.get('status') in ('finished', 'paused'):
                raise IdentityError('종료되거나 일시정지된 활동에는 제출할 수 없습니다.', 409, 'ACTIVITY_NOT_ACTIVE')
            note = note_doc.to_dict() if note_doc.exists else {}
            new_version = int(note.get('version', 1)) + 1
            mp = dict(note.get('mission_progress') or {})
            mp.update(status='submitted', final_submitted_at=now, final_submitted_by=actor['id'])
            tx.update(note_ref, {'conclusion': conclusion or note.get('conclusion', ''),
                'version': new_version, 'mission_progress': mp, 'updated_by': actor['id'], 'updated_at': now})
            return new_version
        new_version = submit(self.db.transaction())

        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        class_id = (act_doc.to_dict() if act_doc.exists else {}).get("class_id", "")

        self.record_process_event(
            activity_id=activity_id,
            class_id=class_id,
            group_id=group_id,
            student_id=actor["id"] if actor.get("role") == "student" else None,
            event_type="artifact_version",
            details={"action": "final_jigsaw_submit", "version": new_version},
        )

        return {
            "success": True,
            "submitted": True,
            "status": "submitted",
            "group_id": group_id,
            "version": new_version,
            "submitted_at": now,
        }

    # --------------------------------------------------------------------------
    # Purposeful Process Events Ledger
    # --------------------------------------------------------------------------
    def record_process_event(
        self,
        activity_id: str,
        class_id: str,
        event_type: str,
        student_id: Optional[str] = None,
        group_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Record a purposeful participation process event (no surveillance or scoring)."""
        if event_type not in VALID_PROCESS_EVENTS:
            raise IdentityError("허용되지 않은 과정 기록 유형입니다.", 400, "INVALID_EVENT_TYPE")

        event_id = f"evt_{uuid.uuid4().hex}"
        now = datetime.now(timezone.utc).isoformat()

        data = {
            "id": event_id,
            "activity_id": activity_id,
            "class_id": class_id,
            "group_id": group_id,
            "student_id": student_id,
            "event_type": event_type,
            "details": details or {},
            "created_at": now,
        }
        self.db.collection("inquiryProcessEvents").document(event_id).set(data)
        return event_id

    def list_process_events(
        self,
        actor: Dict[str, Any],
        activity_id: str,
        group_id: Optional[str] = None,
        student_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List participation process events within authorized scope."""
        act_doc = self.db.collection("inquiryActivities").document(activity_id).get()
        if not act_doc.exists:
            raise IdentityError("활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
        act = act_doc.to_dict()

        role = actor.get("role")
        if role == "teacher":
            if act["teacher_id"] != actor["id"]:
                raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")
        elif role == "student":
            # Student can only list events for themselves or their group
            mem = self.db.collection("inquiryGroupMembers").document(f"{activity_id}__{actor['id']}").get()
            if not mem.exists:
                raise IdentityError("모둠에 배정되지 않았습니다.", 403, "ACCESS_DENIED")
            student_id = actor["id"]
        else:
            raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

        query = self.db.collection("inquiryProcessEvents").where("activity_id", "==", activity_id)
        if group_id:
            query = query.where("group_id", "==", group_id)
        if student_id:
            query = query.where("student_id", "==", student_id)

        events = [e.to_dict() for e in query.stream()]
        events.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return events
