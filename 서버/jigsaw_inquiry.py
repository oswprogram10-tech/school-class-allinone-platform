"""Jigsaw Collaborative Learning ('직소 협동학습') Local Module for SQLite.

Provides Local SQLite equivalents of:
1. Subtopic configuration & optimistic locking (revision).
2. Stable Home Groups (모집단) & Expert Groups (전문가 집단) formation and member assignment.
3. Stage-based workspace access restrictions (home_prep, expert_inquiry, home_sharing, final_submission).
4. Individual subtopic summary storage (inquiry_personal_summaries).
5. Home group explanation self-report & teacher confirmation.
6. Final Submission Gate check and gate validation with exemption reasons.
7. Participation process events ledger (inquiry_process_events; no surveillance or ranking).
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

try:
    from .inquiry_service import InquiryError, clean_text, ident, utc_now, GROUP_COLORS, STANDARD_ROLES
except ImportError:
    from inquiry_service import InquiryError, clean_text, ident, utc_now, GROUP_COLORS, STANDARD_ROLES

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


def _actor_id(actor: Any) -> str:
    if isinstance(actor, dict):
        return str(actor.get("id") or "")
    return str(actor or "")


class JigsawInquiryLocalMixin:
    """Local SQLite Mixin for InquiryService adding Jigsaw Collaborative Learning."""

    # --------------------------------------------------------------------------
    # Subtopics & Jigsaw Configuration
    # --------------------------------------------------------------------------
    def configure_jigsaw_topics(
        self, actor: Any, activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        aid = _actor_id(actor)
        with self.connection() as db:
            act = self._verify_activity_owner(db, aid, activity_id)
            if act.get("mode") != "jigsaw":
                raise InquiryError("직소 모드 활동에서만 소주제를 설정할 수 있습니다.", 400)

            raw_topics = payload.get("topics")
            if not isinstance(raw_topics, list) or len(raw_topics) < 2:
                raise InquiryError("소주제는 최소 2개 이상 설정해야 합니다.", 400)

            cleaned_topics = []
            topic_ids = set()
            for idx, t in enumerate(raw_topics):
                if not isinstance(t, dict):
                    continue
                t_id = str(t.get("id") or f"topic_{idx + 1}").strip()
                if t_id in topic_ids:
                    raise InquiryError("소주제 ID가 중복되었습니다.", 400)
                topic_ids.add(t_id)

                title = clean_text(t.get("title"), f"소주제 {idx + 1} 제목", 100)
                desc = str(t.get("description") or "").strip()[:500]
                cleaned_topics.append({
                    "id": t_id,
                    "title": title,
                    "description": desc,
                    "order_index": idx,
                })

            if len(cleaned_topics) < 2:
                raise InquiryError("유효한 소주제가 2개 이상 필요합니다.", 400)

            old_config_json = act.get("jigsaw_config") or "{}"
            config = json.loads(old_config_json)
            current_rev = int(config.get("revision", 1))
            expected_rev = payload.get("expected_revision")
            if isinstance(expected_rev, bool) or not isinstance(expected_rev, int):
                raise InquiryError("최신 활동 상태를 새로고침한 뒤 다시 시도해 주세요.", 400)
            if expected_rev != current_rev:
                raise InquiryError(
                    f"다른 교사가 소주제를 먼저 변경했습니다 (현재 revision: {current_rev}).",
                    409,
                )

            new_rev = current_rev + 1
            config["topics"] = cleaned_topics
            config["revision"] = new_rev
            now = utc_now()

            changed = db.execute(
                "UPDATE inquiry_activities SET jigsaw_config=?, updated_at=? WHERE id=? AND jigsaw_config=?",
                (json.dumps(config, ensure_ascii=False), now, activity_id, old_config_json),
            ).rowcount
            if changed != 1:
                raise InquiryError("다른 교사가 소주제를 먼저 변경했습니다. 새로고침 후 다시 시도해 주세요.", 409)

            return {
                "success": True,
                "revision": new_rev,
                "topics": cleaned_topics,
            }

    # --------------------------------------------------------------------------
    # Group Formation: Home Groups & Expert Groups
    # --------------------------------------------------------------------------
    def assign_jigsaw_groups(
        self, actor: Any, activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        aid = _actor_id(actor)
        with self.connection() as db:
            act = self._verify_activity_owner(db, aid, activity_id)
            if act.get("mode") != "jigsaw":
                raise InquiryError("직소 모드 활동에서만 직소 모둠을 편성할 수 있습니다.", 400)

            config = json.loads(act.get("jigsaw_config") or "{}")
            topics = config.get("topics") or []
            if len(topics) < 2:
                raise InquiryError("직소 모둠을 편성하기 전에 먼저 2개 이상의 소주제를 설정해 주세요.", 400)

            current_rev = int(config.get("revision", 1))
            expected_rev = payload.get("expected_revision")
            if isinstance(expected_rev, bool) or not isinstance(expected_rev, int):
                raise InquiryError("최신 활동 상태를 새로고침한 뒤 다시 시도해 주세요.", 400)
            if expected_rev != current_rev:
                raise InquiryError("동시 변경이 감지되었습니다. 최신 상태를 확인한 후 다시 시도해 주세요.", 409)

            students = self.list_class_students(aid, act["class_id"])
            if not students:
                raise InquiryError("학급에 배정할 학생이 없습니다.", 400)

            old_config_json = act.get("jigsaw_config") or "{}"
            new_rev = current_rev + 1
            config["revision"] = new_rev
            config["stage"] = "home_prep"
            changed = db.execute(
                "UPDATE inquiry_activities SET jigsaw_config=?, updated_at=? WHERE id=? AND jigsaw_config=?",
                (json.dumps(config, ensure_ascii=False), utc_now(), activity_id, old_config_json),
            ).rowcount
            if changed != 1:
                raise InquiryError("활동 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409)

            # Snapshot existing state to inquiry_group_history
            existing_detail = self._fetch_activity_groups_detail(db, activity_id)
            now = utc_now()
            if existing_detail:
                db.execute(
                    "INSERT INTO inquiry_group_history(id, activity_id, snapshot_type, data_json, created_at) VALUES (?, ?, ?, ?, ?)",
                    (
                        ident(),
                        activity_id,
                        "jigsaw_assign",
                        json.dumps({"action": "jigsaw_assign", "timestamp": now, "groups": existing_detail}, ensure_ascii=False),
                        now,
                    ),
                )

            manual_mapping = payload.get("manual_mapping")
            num_topics = len(topics)
            num_students = len(students)
            num_home_groups = max(1, (num_students + num_topics - 1) // num_topics)

            # Fetch existing groups for activity
            existing_groups = [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM inquiry_groups WHERE activity_id=?", (activity_id,)
                ).fetchall()
            ]
            existing_home = {g.get("order_index", 0): g for g in existing_groups if g.get("group_type") == "home"}
            existing_expert = {g.get("topic_id"): g for g in existing_groups if g.get("group_type") == "expert"}

            home_groups = []
            expert_groups = {}

            # Create or update Expert Groups (1 per topic)
            for t_idx, topic in enumerate(topics):
                t_id = topic["id"]
                if t_id in existing_expert:
                    eg = existing_expert[t_id]
                    eg_id = eg["id"]
                    db.execute(
                        "UPDATE inquiry_groups SET name=?, status='active' WHERE id=?",
                        (f"전문가 {t_idx + 1}모둠 ({topic['title']})", eg_id),
                    )
                    expert_groups[t_id] = eg
                else:
                    eg_id = f"grp_exp_{ident()[:12]}"
                    db.execute(
                        """INSERT INTO inquiry_groups(id, activity_id, name, color, order_index, group_type, topic_id, status, created_at)
                           VALUES (?, ?, ?, ?, ?, 'expert', ?, 'active', ?)""",
                        (
                            eg_id,
                            activity_id,
                            f"전문가 {t_idx + 1}모둠 ({topic['title']})",
                            GROUP_COLORS[t_idx % len(GROUP_COLORS)],
                            100 + t_idx,
                            t_id,
                            now,
                        ),
                    )
                    self._ensure_local_group_notes_and_reflection(db, eg_id, activity_id, aid, now)
                    expert_groups[t_id] = {"id": eg_id, "topic_id": t_id}

            # Create or update Home Groups
            for h_idx in range(num_home_groups):
                if h_idx in existing_home:
                    hg = existing_home[h_idx]
                    hg_id = hg["id"]
                    db.execute(
                        "UPDATE inquiry_groups SET name=?, status='active' WHERE id=?",
                        (f"{h_idx + 1}모둠 (모집단)", hg_id),
                    )
                    home_groups.append(hg)
                else:
                    hg_id = f"grp_home_{ident()[:12]}"
                    db.execute(
                        """INSERT INTO inquiry_groups(id, activity_id, name, color, order_index, group_type, topic_id, status, created_at)
                           VALUES (?, ?, ?, ?, ?, 'home', NULL, 'active', ?)""",
                        (
                            hg_id,
                            activity_id,
                            f"{h_idx + 1}모둠 (모집단)",
                            GROUP_COLORS[h_idx % len(GROUP_COLORS)],
                            h_idx,
                            now,
                        ),
                    )
                    self._ensure_local_group_notes_and_reflection(db, hg_id, activity_id, aid, now)
                    home_groups.append({"id": hg_id})

            # Distribute students
            student_assignments = self._build_jigsaw_student_assignments(
                students, topics, home_groups, expert_groups, manual_mapping, num_home_groups, num_topics
            )

            # Clear old members for this activity
            db.execute("DELETE FROM inquiry_group_members WHERE activity_id=?", (activity_id,))

            for assign in student_assignments:
                s_id = assign["student_id"]
                m_id = f"{activity_id}__{s_id}"
                db.execute(
                    """INSERT INTO inquiry_group_members(id, group_id, activity_id, student_id, role,
                                                         home_group_id, expert_group_id, topic_id,
                                                         explanation_status, explanation_note, teacher_confirmed,
                                                         created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', '', 0, ?, ?)""",
                    (
                        m_id,
                        assign["home_group_id"],
                        activity_id,
                        s_id,
                        assign["role"],
                        assign["home_group_id"],
                        assign["expert_group_id"],
                        assign["topic_id"],
                        now,
                        now,
                    ),
                )

            self.record_process_event(
                activity_id=activity_id,
                class_id=act["class_id"],
                event_type="stage_transition",
                details={"stage": "home_prep", "action": "jigsaw_assign", "revision": new_rev},
                db=db,
            )

        act_updated = self.get_activity(aid, activity_id)
        return {
            "success": True,
            "revision": new_rev,
            "stage": "home_prep",
            "home_groups": home_groups,
            "expert_groups": list(expert_groups.values()) if isinstance(expert_groups, dict) else expert_groups,
            "activity": act_updated,
        }

    @staticmethod
    def _build_jigsaw_student_assignments(
        students, topics, home_groups, expert_groups, manual_mapping, num_home_groups, num_topics
    ):
        """학생별 (모집단, 전문가 집단, 소주제, 역할) 배정 목록을 계산한다. DB 접근 없음."""
        student_assignments = []
        if manual_mapping and isinstance(manual_mapping, list):
            for m in manual_mapping:
                s_id = m.get("student_id")
                hg_id = m.get("home_group_id") or home_groups[0]["id"]
                t_id = m.get("topic_id") or topics[0]["id"]
                eg_id = expert_groups[t_id]["id"]
                student_assignments.append({
                    "student_id": s_id,
                    "home_group_id": hg_id,
                    "expert_group_id": eg_id,
                    "topic_id": t_id,
                    "role": m.get("role", "진행자"),
                })
        else:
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

    def _ensure_local_group_notes_and_reflection(
        self, db: sqlite3.Connection, group_id: str, activity_id: str, actor_id: str, now: str
    ) -> None:
        note = db.execute("SELECT id FROM inquiry_shared_notes WHERE group_id=?", (group_id,)).fetchone()
        if not note:
            db.execute(
                """INSERT INTO inquiry_shared_notes(id, group_id, activity_id, version, cards_json, conclusion, checklist_json, mission_progress_json, updated_by, updated_at)
                   VALUES (?, ?, ?, 1, '[]', '', '[]', '{}', ?, ?)""",
                (group_id, group_id, activity_id, actor_id, now),
            )
        ref = db.execute("SELECT id FROM inquiry_group_reflections WHERE group_id=?", (group_id,)).fetchone()
        if not ref:
            db.execute(
                """INSERT INTO inquiry_group_reflections(id, group_id, activity_id, collaboration_praise, evidence_used, next_improvements, updated_by, updated_at)
                   VALUES (?, ?, ?, '', '', '', ?, ?)""",
                (group_id, group_id, activity_id, actor_id, now),
            )

    # --------------------------------------------------------------------------
    # Stage Transitions with Concurrency / Revision Lock
    # --------------------------------------------------------------------------
    def set_jigsaw_stage(
        self, actor: Any, activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        aid = _actor_id(actor)
        with self.connection() as db:
            act = self._verify_activity_owner(db, aid, activity_id)
            if act.get("mode") != "jigsaw":
                raise InquiryError("직소 모드 활동에서만 단계를 전환할 수 있습니다.", 400)

            new_stage = str(payload.get("stage") or "").strip()
            if new_stage not in JIGSAW_STAGES:
                raise InquiryError(f"유효한 직소 단계가 아닙니다. ({', '.join(JIGSAW_STAGES)})", 400)

            config = json.loads(act.get("jigsaw_config") or "{}")
            current_stage = config.get("stage", "home_prep")
            current_rev = int(config.get("revision", 1))

            expected_rev = payload.get("expected_revision")
            if isinstance(expected_rev, bool) or not isinstance(expected_rev, int):
                raise InquiryError("최신 활동 상태를 새로고침한 뒤 다시 시도해 주세요.", 400)
            if expected_rev != current_rev:
                raise InquiryError(
                    f"다른 교사가 단계를 먼저 변경했습니다 (현재 revision: {current_rev}, 현재 단계: {current_stage}).",
                    409,
                )

            if current_stage not in JIGSAW_STAGES:
                raise InquiryError("현재 직소 단계 데이터가 올바르지 않습니다.", 409)

            new_rev = current_rev + 1
            config["stage"] = new_stage
            config["revision"] = new_rev
            now = utc_now()

            old_config_json = act.get("jigsaw_config") or "{}"
            changed = db.execute(
                "UPDATE inquiry_activities SET jigsaw_config=?, updated_at=? WHERE id=? AND jigsaw_config=?",
                (json.dumps(config, ensure_ascii=False), now, activity_id, old_config_json),
            ).rowcount
            if changed != 1:
                raise InquiryError("다른 교사가 단계를 먼저 변경했습니다. 새로고침 후 다시 시도해 주세요.", 409)

            self.record_process_event(
                activity_id=activity_id,
                class_id=act["class_id"],
                event_type="stage_transition",
                details={
                    "from_stage": current_stage,
                    "to_stage": new_stage,
                    "revision": new_rev,
                    "teacher_id": aid,
                },
                db=db,
            )

            return {
                "success": True,
                "activity_id": activity_id,
                "stage": new_stage,
                "stage_label": STAGE_LABELS.get(new_stage, new_stage),
                "revision": new_rev,
            }

    # --------------------------------------------------------------------------
    # Personal Subtopic Summary Notes (개인 소주제 정리)
    # --------------------------------------------------------------------------
    def save_personal_summary(
        self, actor: Any, activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        aid = _actor_id(actor)
        with self.connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (aid,)).fetchone()
            if not user or user["role"] != "student":
                raise InquiryError("개인 소주제 정리는 학생만 저장할 수 있습니다.", 403)

            act = dict(self._get_activity_row(db, activity_id))
            jigsaw_config = json.loads(act.get("jigsaw_config") or "{}")
            if act.get("mode") != "jigsaw" or jigsaw_config.get("stage", "home_prep") != "expert_inquiry":
                raise InquiryError("전문가 탐구 단계에서만 개인 소주제를 정리할 수 있습니다.", 400)
            if act["status"] in ("finished", "paused"):
                raise InquiryError("현재 상태에서는 내용을 저장할 수 없습니다.", 403)

            mem = db.execute(
                "SELECT * FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                (activity_id, aid),
            ).fetchone()
            if not mem:
                raise InquiryError("모둠에 배정된 후 소주제 정리를 작성할 수 있습니다.", 400)
            m_data = dict(mem)
            topic_id = m_data.get("topic_id")
            if not topic_id:
                raise InquiryError("배정된 담당 소주제가 없습니다.", 400)

            summary_text = clean_text(payload.get("summary_text"), "개인 소주제 정리 내용", 10000, False)
            raw_points = payload.get("key_points")
            key_points = [str(p).strip() for p in raw_points if str(p).strip()] if isinstance(raw_points, list) else []

            now = utc_now()
            doc_id = f"{activity_id}__{aid}"

            db.execute(
                """INSERT INTO inquiry_personal_summaries(id, activity_id, student_id, topic_id, summary_text, key_points, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(activity_id, student_id) DO UPDATE SET
                   topic_id=excluded.topic_id, summary_text=excluded.summary_text, key_points=excluded.key_points, updated_at=excluded.updated_at""",
                (doc_id, activity_id, aid, topic_id, summary_text, json.dumps(key_points, ensure_ascii=False), now),
            )

            self.record_process_event(
                activity_id=activity_id,
                class_id=act["class_id"],
                student_id=aid,
                group_id=m_data.get("expert_group_id"),
                event_type="personal_summary_saved",
                details={"topic_id": topic_id, "points_count": len(key_points)},
                db=db,
            )

            return {
                "success": True,
                "saved": True,
                "summary": {
                    "id": doc_id,
                    "activity_id": activity_id,
                    "student_id": aid,
                    "topic_id": topic_id,
                    "summary_text": summary_text,
                    "key_points": key_points,
                    "updated_at": now,
                },
            }

    def get_personal_summary(
        self, actor: Any, activity_id: str, student_id: Optional[str] = None
    ) -> Dict[str, Any]:
        aid = _actor_id(actor)
        with self.read_connection() as db:
            act = dict(self._get_activity_row(db, activity_id))
            user = db.execute("SELECT role FROM users WHERE id=?", (aid,)).fetchone()
            role = user["role"] if user else "student"

            target_student_id = aid
            if role == "teacher":
                if act["teacher_id"] != aid:
                    raise InquiryError("담당 교사만 열람할 수 있습니다.", 403)
                if student_id:
                    target_student_id = student_id
            elif role == "student":
                if student_id and student_id != aid:
                    config = json.loads(act["jigsaw_config"] or "{}")
                    if config.get("stage") in ("home_sharing", "final_submission"):
                        my_m = db.execute("SELECT home_group_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?", (activity_id, aid)).fetchone()
                        other_m = db.execute("SELECT home_group_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?", (activity_id, student_id)).fetchone()
                        if my_m and other_m and my_m["home_group_id"] == other_m["home_group_id"]:
                            target_student_id = student_id
                        else:
                            raise InquiryError("같은 모집단 모둠원의 정리만 열람할 수 있습니다.", 403)
                    else:
                        raise InquiryError("다른 학생의 개인 정리는 열람할 수 없습니다.", 403)

            row = db.execute(
                "SELECT * FROM inquiry_personal_summaries WHERE activity_id=? AND student_id=?",
                (activity_id, target_student_id),
            ).fetchone()

            if row:
                res = dict(row)
                try:
                    res["key_points"] = json.loads(res["key_points"])
                except Exception:
                    res["key_points"] = []
                return {
                    "found": True,
                    "summary": res,
                    **res,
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
        self, actor: Any, activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        aid = _actor_id(actor)
        with self.connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (aid,)).fetchone()
            if not user or user["role"] != "student":
                raise InquiryError("설명 완료 보고는 학생만 제출할 수 있습니다.", 403)

            act = self._get_activity_row(db, activity_id)
            config = json.loads(act["jigsaw_config"] or "{}")
            if config.get("stage") != "home_sharing":
                raise InquiryError("설명 완료 보고는 '모집단 복귀·설명' 단계에서만 가능합니다.", 400)

            mem = db.execute(
                "SELECT * FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                (activity_id, aid),
            ).fetchone()
            if not mem:
                raise InquiryError("배정 정보를 찾을 수 없습니다.", 400)
            m_data = dict(mem)

            note = str(payload.get("note") or "").strip()[:500]
            now = utc_now()

            db.execute(
                "UPDATE inquiry_group_members SET explanation_status='completed', explanation_note=?, updated_at=? WHERE activity_id=? AND student_id=?",
                (note, now, activity_id, aid),
            )

            self.record_process_event(
                activity_id=activity_id,
                class_id=act["class_id"],
                student_id=aid,
                group_id=m_data.get("home_group_id"),
                event_type="sharing_self_reported",
                details={"topic_id": m_data.get("topic_id"), "note": note},
                db=db,
            )

            return {
                "success": True,
                "reported": True,
                "status": "reported",
                "explanation_status": "completed",
                "updated_at": now,
            }

    def confirm_jigsaw_explanation(
        self, actor: Any, activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        aid = _actor_id(actor)
        with self.connection() as db:
            act = self._verify_activity_owner(db, aid, activity_id)
            student_id = str(payload.get("student_id") or "").strip()
            if not student_id:
                raise InquiryError("확인할 student_id가 필요합니다.", 400)

            mem = db.execute(
                "SELECT * FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                (activity_id, student_id),
            ).fetchone()
            if not mem:
                raise InquiryError("해당 학생의 활동 배정 정보를 찾을 수 없습니다.", 404)
            m_data = dict(mem)

            confirmed = 1 if payload.get("confirmed", True) else 0
            now = utc_now()

            db.execute(
                "UPDATE inquiry_group_members SET teacher_confirmed=?, updated_at=? WHERE activity_id=? AND student_id=?",
                (confirmed, now, activity_id, student_id),
            )

            self.record_process_event(
                activity_id=activity_id,
                class_id=act["class_id"],
                student_id=student_id,
                group_id=m_data.get("home_group_id"),
                event_type="sharing_teacher_confirmed",
                details={"confirmed": bool(confirmed), "teacher_id": aid},
                db=db,
            )

            return {
                "success": True,
                "confirmed": bool(confirmed),
                "teacher_confirmed": bool(confirmed),
                "student_id": student_id,
                "updated_at": now,
            }

    # --------------------------------------------------------------------------
    # Exemption / Absence Handling (결석·면제 교사 예외 승인)
    # --------------------------------------------------------------------------
    def set_student_jigsaw_exemption(
        self, actor: Any, activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        aid = _actor_id(actor)
        with self.connection() as db:
            act = self._verify_activity_owner(db, aid, activity_id)
            student_id = str(payload.get("student_id") or "").strip()
            if not student_id:
                raise InquiryError("student_id가 필요합니다.", 400)

            reason = clean_text(payload.get("reason"), "면제/예외 사유", 500)
            exempt = bool(payload.get("exempt", payload.get("is_exempt", True)))
            topic_id = str(payload.get("topic_id") or "").strip()

            old_config_json = act.get("jigsaw_config") or "{}"
            config = json.loads(old_config_json)
            exemptions = list(config.get("exemptions") or [])

            # Remove existing exemption
            exemptions = [e for e in exemptions if not (e.get("student_id") == student_id and (not topic_id or e.get("topic_id") == topic_id))]

            now = utc_now()
            if exempt:
                exemptions.append({
                    "student_id": student_id,
                    "topic_id": topic_id,
                    "reason": reason,
                    "approved_by": aid,
                    "created_at": now,
                })

            config["exemptions"] = exemptions
            new_rev = int(config.get("revision", 1)) + 1
            config["revision"] = new_rev
            changed = db.execute(
                "UPDATE inquiry_activities SET jigsaw_config=?, updated_at=? WHERE id=? AND jigsaw_config=?",
                (json.dumps(config, ensure_ascii=False), now, activity_id, old_config_json),
            ).rowcount
            if changed != 1:
                raise InquiryError("활동 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409)

            self.record_process_event(
                activity_id=activity_id,
                class_id=act["class_id"],
                student_id=student_id,
                event_type="exemption_recorded",
                details={"exempt": exempt, "reason": reason, "topic_id": topic_id, "approved_by": aid},
                db=db,
            )

            return {"success": True, "exempt": exempt, "exemptions": exemptions, "revision": new_rev}

    # --------------------------------------------------------------------------
    # Final Submission Gate & Submission
    # --------------------------------------------------------------------------
    def check_final_submission_gate(
        self, actor: Any, activity_id: str, group_id: str
    ) -> Dict[str, Any]:
        aid = _actor_id(actor)
        with self.read_connection() as db:
            act = dict(self._get_activity_row(db, activity_id))
            user = db.execute("SELECT role FROM users WHERE id=?", (aid,)).fetchone()
            role = user["role"] if user else "student"

            if role == "teacher":
                if act["teacher_id"] != aid:
                    raise InquiryError("접근 권한이 없습니다.", 403)
            elif role == "student":
                mem = db.execute("SELECT home_group_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?", (activity_id, aid)).fetchone()
                if not mem or mem["home_group_id"] != group_id:
                    raise InquiryError("소속 모집단 모둠만 검사할 수 있습니다.", 403)
            else:
                raise InquiryError("권한이 없습니다.", 403)

            config = json.loads(act["jigsaw_config"] or "{}")
            if act.get("mode") != "jigsaw":
                raise InquiryError("직소 모드 활동에서만 최종 제출을 확인할 수 있습니다.", 400)
            if config.get("stage", "home_prep") != "final_submission":
                raise InquiryError("최종 제출 단계에서만 제출 가능 여부를 확인할 수 있습니다.", 400)
            if len(config.get("topics") or []) < 2:
                raise InquiryError("최종 제출 전에 소주제를 먼저 설정해 주세요.", 400)

            home_group = db.execute(
                "SELECT id FROM inquiry_groups WHERE id=? AND activity_id=? AND group_type='home'",
                (group_id, activity_id),
            ).fetchone()
            if not home_group:
                raise InquiryError("이 활동의 모집단 모둠을 확인할 수 없습니다.", 404)
            topics = config.get("topics") or []
            exemptions = config.get("exemptions") or []

            mems = [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM inquiry_group_members WHERE activity_id=? AND home_group_id=?",
                    (activity_id, group_id),
                ).fetchall()
            ]

            missing = []
            status_by_topic = []

            for topic in topics:
                t_id = topic["id"]
                topic_members = [m for m in mems if m.get("topic_id") == t_id]
                is_satisfied = False
                reason_msg = ""

                for tm in topic_members:
                    s_id = tm["student_id"]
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
        self, actor: Any, activity_id: str, group_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        aid = _actor_id(actor)
        gate_res = self.check_final_submission_gate(actor, activity_id, group_id)
        if not gate_res["gate_passed"]:
            raise InquiryError(f"최종 제출 게이트 미통과: {gate_res['message']}", 400)

        raw_text = payload.get("conclusion") or payload.get("final_report")
        conclusion = clean_text(raw_text, "최종 종합 결론", 10000, False)
        now = utc_now()

        with self.connection() as db:
            activity = self._get_activity_row(db, activity_id)
            if activity['status'] in ('finished', 'paused'):
                raise InquiryError('종료되거나 일시정지된 활동에는 제출할 수 없습니다.', 409)
            note_row = db.execute("SELECT version, mission_progress_json, conclusion FROM inquiry_shared_notes WHERE group_id=?", (group_id,)).fetchone()
            curr_version = note_row["version"] if note_row else 1
            new_version = curr_version + 1

            mp = json.loads(note_row["mission_progress_json"]) if note_row and note_row["mission_progress_json"] else {}
            mp["status"] = "submitted"
            mp["final_submitted_at"] = now
            mp["final_submitted_by"] = aid

            final_conclusion = conclusion or (note_row["conclusion"] if note_row else "")

            db.execute(
                """UPDATE inquiry_shared_notes
                   SET conclusion=?, version=?, mission_progress_json=?, updated_by=?, updated_at=?
                   WHERE group_id=?""",
                (final_conclusion, new_version, json.dumps(mp, ensure_ascii=False), aid, now, group_id),
            )

            act = self._get_activity_row(db, activity_id)
            user = db.execute("SELECT role FROM users WHERE id=?", (aid,)).fetchone()
            role = user["role"] if user else "student"

            self.record_process_event(
                activity_id=activity_id,
                class_id=act["class_id"],
                group_id=group_id,
                student_id=aid if role == "student" else None,
                event_type="artifact_version",
                details={"action": "final_jigsaw_submit", "version": new_version},
                db=db,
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
        db: Optional[sqlite3.Connection] = None,
    ) -> str:
        if event_type not in VALID_PROCESS_EVENTS:
            raise InquiryError("허용되지 않은 과정 기록 유형입니다.", 400)

        event_id = f"evt_{ident()}"
        now = utc_now()

        if db is not None:
            db.execute(
                """INSERT INTO inquiry_process_events(id, activity_id, class_id, group_id, student_id, event_type, details_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    event_id,
                    activity_id,
                    class_id,
                    group_id,
                    student_id,
                    event_type,
                    json.dumps(details or {}, ensure_ascii=False),
                    now,
                ),
            )
            return event_id

        with self.connection() as conn:
            conn.execute(
                """INSERT INTO inquiry_process_events(id, activity_id, class_id, group_id, student_id, event_type, details_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    event_id,
                    activity_id,
                    class_id,
                    group_id,
                    student_id,
                    event_type,
                    json.dumps(details or {}, ensure_ascii=False),
                    now,
                ),
            )
        return event_id

    def list_process_events(
        self,
        actor: Any,
        activity_id: str,
        group_id: Optional[str] = None,
        student_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        aid = _actor_id(actor)
        with self.read_connection() as db:
            act = self._get_activity_row(db, activity_id)
            user = db.execute("SELECT role FROM users WHERE id=?", (aid,)).fetchone()
            role = user["role"] if user else "student"

            if role == "teacher":
                if act["teacher_id"] != aid:
                    raise InquiryError("접근 권한이 없습니다.", 403)
            elif role == "student":
                mem = db.execute("SELECT id FROM inquiry_group_members WHERE activity_id=? AND student_id=?", (activity_id, aid)).fetchone()
                if not mem:
                    raise InquiryError("모둠에 배정되지 않았습니다.", 403)
                student_id = aid
            else:
                raise InquiryError("권한이 없습니다.", 403)

            query = "SELECT * FROM inquiry_process_events WHERE activity_id=?"
            params: List[Any] = [activity_id]
            if group_id:
                query += " AND group_id=?"
                params.append(group_id)
            if student_id:
                query += " AND student_id=?"
                params.append(student_id)
            query += " ORDER BY created_at DESC"

            results = []
            for r in db.execute(query, params).fetchall():
                d = dict(r)
                try:
                    d["details"] = json.loads(d.get("details_json") or "{}")
                except Exception:
                    d["details"] = {}
                results.append(d)

            return results
