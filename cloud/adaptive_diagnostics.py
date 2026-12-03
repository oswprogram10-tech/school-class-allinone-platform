"""Adaptive diagnostics and personalized learning paths service (B14).

Curriculum-standard and prerequisite rule-based branching with mandatory teacher
gate approval (E02, E06, C03).

Design Principles & Invariants:
1. Standards & Difficulty Evidence: Items are linked to curriculum achievement
   standards and explicit difficulty levels (basic, standard, advanced).
2. Prerequisite Rule-based Branching: Recommendations (remedial concept
   reinforcement vs advanced extension) are transparently explained with human-readable
   reasons citing specific standards and observed responses.
3. No Permanent Labelling: Never categorises students into permanent ability groups
   or high/medium/low ranks based on clicks or a single score.
4. Mandatory Teacher Gate: Diagnostic completion produces recommendations in
   a 'pending' state. Individual assignments are NEVER created until the teacher
   reviews, approves, modifies or dismisses the proposed next step.
5. Student Privacy & Neutral Concept Framing: Students see only their own progress,
   framed around concepts ("성취기준별 개념 다지기"), with zero peer comparison,
   rankings or percentiles.
6. Concurrency & Auditing: Uses revision-based optimistic locking (409 on conflict)
   and logs all assignments/decisions to auditLogs.
"""
from datetime import datetime, timezone
import uuid
from typing import Any, Dict, List, Optional

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text

ADAPTIVE_PATHS = "adaptiveDiagnosticPaths"
ADAPTIVE_RUNS = "adaptivePathRuns"
ADAPTIVE_PROGRESS = "adaptiveStudentProgress"

MAX_TITLE_LENGTH = 100
MAX_STANDARDS_PER_PATH = 20
MAX_PROBLEMS_PER_PATH = 30
MAX_NODES_PER_PATH = 50
MAX_REVISION = 1_000_000


def _now():
    return datetime.now(timezone.utc)


def _revision(value: Any) -> int:
    if type(value) is not int or value < 0 or value > MAX_REVISION:
        raise IdentityError("버전 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _normalize_path_standards(payload):
    """Validates and normalizes the standards linked to a diagnostic path."""
    raw_standards = payload.get("standards")
    if not isinstance(raw_standards, list) or not raw_standards:
        raise IdentityError("하나 이상의 성취기준을 연결해 주세요.", 400, "INVALID_REQUEST")
    if len(raw_standards) > MAX_STANDARDS_PER_PATH:
        raise IdentityError(f"성취기준은 최대 {MAX_STANDARDS_PER_PATH}개까지 연결 가능합니다.", 400, "INVALID_REQUEST")

    standards = []
    for s in raw_standards:
        if not isinstance(s, dict):
            continue
        sid = _safe_id(s.get("id"), "성취기준 ID")
        code = _text(s.get("code") or sid, "성취기준 코드", 50)
        body = _text(s.get("body") or "", "성취기준 내용", 500, required=False)
        standards.append({"id": sid, "code": code, "body": body})
    return standards


def _derive_recommendation(submitted_diag_items, standards_eval, remedial_map, advanced_map):
    """Rule-based remedial/advanced recommendation from per-standard evidence."""
    recommendation = None
    if submitted_diag_items > 0:
        # Find standards needing reinforcement
        remedial_targets = [
            (sid_key, data) for sid_key, data in standards_eval.items()
            if data["need_help"] or (data["items_count"] > 0 and data["correct_count"] < data["items_count"])
        ]

        if remedial_targets:
            # Pick the first prerequisite needing reinforcement
            target_std_id, target_data = remedial_targets[0]
            node = remedial_map.get(target_std_id)
            p_id = node.get("problem_id") if node else None
            title = node.get("title") if node else "기초 개념 다지기"
            tpl = node.get("reason_template") if node else ""
            code = target_data.get("code", target_std_id)
            reason = tpl or f"성취기준 [{code}] 관련 기초 개념 보충이 필요하여 '{title}' 과제를 추천합니다."
            recommendation = {
                "target_type": "remedial",
                "standard_id": target_std_id,
                "standard_code": code,
                "suggested_problem_id": p_id,
                "suggested_title": title,
                "reason": reason,
            }
        else:
            # All answered items are mastered -> recommend extension
            ext_targets = [
                (sid_key, data) for sid_key, data in standards_eval.items()
                if data["items_count"] > 0 and data["correct_count"] == data["items_count"]
            ]
            if ext_targets:
                target_std_id, target_data = ext_targets[0]
                node = advanced_map.get(target_std_id)
                p_id = node.get("problem_id") if node else None
                title = node.get("title") if node else "심화 탐구 과제"
                tpl = node.get("reason_template") if node else ""
                code = target_data.get("code", target_std_id)
                reason = tpl or f"성취기준 [{code}] 목표를 충실히 달성하여 심화 탐구 '{title}' 과제를 추천합니다."
                recommendation = {
                    "target_type": "advanced",
                    "standard_id": target_std_id,
                    "standard_code": code,
                    "suggested_problem_id": p_id,
                    "suggested_title": title,
                    "reason": reason,
                }
    return recommendation


def _next_teacher_decision(prog):
    """Keeps a decided teacher_decision, otherwise returns a fresh pending one."""
    existing_decision = prog.get("teacher_decision") or {}
    # Keep teacher decision if already approved/modified/dismissed
    new_decision = existing_decision if existing_decision.get("status") in ("approved", "modified", "dismissed") else {
        "status": "pending",
        "assigned_problem_id": None,
        "assigned_assignment_id": None,
        "decided_by": None,
        "decided_at": None,
        "teacher_note": "",
    }
    return new_decision


class AdaptiveDiagnosticsService:
    """Service handling adaptive diagnostics and teacher-governed learning paths."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

    # -- Permission & Actor Guards -------------------------------------------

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

    # -- Path Authoring (CRUD) ------------------------------------------------

    def list_paths(self, actor: Dict[str, Any]) -> List[Dict[str, Any]]:
        teacher_id = self._teacher_id(actor)
        paths = []
        for snap in self.db.collection(ADAPTIVE_PATHS).where("owner_id", "==", teacher_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("archived") is True:
                continue
            paths.append({
                "id": snap.id,
                "title": doc.get("title", ""),
                "subject": doc.get("subject", ""),
                "grade_band": doc.get("grade_band", ""),
                "standards_count": len(doc.get("standards") or []),
                "diagnostic_problems_count": len(doc.get("diagnostic_problem_ids") or []),
                "remedial_nodes_count": len(doc.get("remedial_nodes") or []),
                "advanced_nodes_count": len(doc.get("advanced_nodes") or []),
                "revision": doc.get("revision", 0),
                "created_at": _iso(doc.get("created_at")),
                "updated_at": _iso(doc.get("updated_at")),
            })
        paths.sort(key=lambda p: str(p.get("created_at") or ""), reverse=True)
        return paths

    def get_path(self, actor: Dict[str, Any], path_id: str) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        path_id = _safe_id(path_id, "진단 경로 ID")
        snap = self.db.collection(ADAPTIVE_PATHS).document(path_id).get()
        if not snap.exists:
            raise IdentityError("진단 경로를 찾을 수 없습니다.", 404, "NOT_FOUND")
        doc = snap.to_dict() or {}
        if doc.get("owner_id") != teacher_id:
            raise IdentityError("본인의 진단 경로만 조회할 수 있습니다.", 403, "PATH_ACCESS_DENIED")
        if doc.get("archived") is True:
            raise IdentityError("보관 처리된 진단 경로입니다.", 400, "ARCHIVED_PATH")
        return {
            "id": snap.id,
            "title": doc.get("title", ""),
            "subject": doc.get("subject", ""),
            "grade_band": doc.get("grade_band", ""),
            "description": doc.get("description", ""),
            "standards": doc.get("standards") or [],
            "diagnostic_problem_ids": doc.get("diagnostic_problem_ids") or [],
            "remedial_nodes": doc.get("remedial_nodes") or [],
            "advanced_nodes": doc.get("advanced_nodes") or [],
            "revision": doc.get("revision", 0),
            "created_at": _iso(doc.get("created_at")),
            "updated_at": _iso(doc.get("updated_at")),
        }

    def _normalize_path_nodes(self, raw_list, kind_label):
        """Validates and normalizes remedial/advanced nodes (checks problem existence)."""
        if not raw_list:
            return []
        if not isinstance(raw_list, list) or len(raw_list) > MAX_NODES_PER_PATH:
            raise IdentityError(f"{kind_label} 노드 목록을 확인해 주세요.", 400, "INVALID_REQUEST")
        nodes = []
        for n in raw_list:
            if not isinstance(n, dict):
                continue
            std_id = _safe_id(n.get("standard_id"), "성취기준 ID")
            prob_id = _safe_id(n.get("problem_id"), "문제 ID")
            label = _text(n.get("title") or "맞춤 학습 과제", "노드 제목", 100)
            reason_tpl = _text(n.get("reason_template") or "", "추천 사유 템플릿", 300, required=False)
            # Verify problem existence
            p_snap = self.db.collection("problems").document(prob_id).get()
            if not p_snap.exists:
                raise IdentityError(f"추천 문제 {prob_id}를 찾을 수 없습니다.", 404, "PROBLEM_NOT_FOUND")
            nodes.append({
                "standard_id": std_id,
                "problem_id": prob_id,
                "title": label,
                "reason_template": reason_tpl,
            })
        return nodes

    def save_path(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        title = _text(payload.get("title"), "진단 경로 제목", MAX_TITLE_LENGTH)
        subject = _text(payload.get("subject"), "교과", 50)
        grade_band = _text(payload.get("grade_band") or "공통", "학년군", 20, required=False)
        description = _text(payload.get("description") or "", "설명", 500, required=False)

        standards = _normalize_path_standards(payload)

        raw_diag_probs = payload.get("diagnostic_problem_ids")
        if not isinstance(raw_diag_probs, list) or not raw_diag_probs:
            raise IdentityError("하나 이상의 진단 문항을 지정해 주세요.", 400, "INVALID_REQUEST")
        if len(raw_diag_probs) > MAX_PROBLEMS_PER_PATH:
            raise IdentityError(f"진단 문항은 최대 {MAX_PROBLEMS_PER_PATH}개까지 지정 가능합니다.", 400, "INVALID_REQUEST")

        diag_problem_ids = []
        for pid in raw_diag_probs:
            pid = _safe_id(pid, "문제 ID")
            p_snap = self.db.collection("problems").document(pid).get()
            if not p_snap.exists:
                raise IdentityError(f"진단 문제 {pid}를 찾을 수 없습니다.", 404, "PROBLEM_NOT_FOUND")
            p_doc = p_snap.to_dict() or {}
            if p_doc.get("author_id") != teacher_id and p_doc.get("status") != "published":
                raise IdentityError(f"문제 {pid}에 접근할 권한이 없습니다.", 403, "PROBLEM_ACCESS_DENIED")
            diag_problem_ids.append(pid)

        remedial_nodes = self._normalize_path_nodes(payload.get("remedial_nodes"), "보충")
        advanced_nodes = self._normalize_path_nodes(payload.get("advanced_nodes"), "심화")

        now = _now()
        path_id = payload.get("path_id")
        if path_id:
            path_id = _safe_id(path_id, "진단 경로 ID")
            ref = self.db.collection(ADAPTIVE_PATHS).document(path_id)
            snap = ref.get()
            if not snap.exists:
                raise IdentityError("수정할 진단 경로를 찾을 수 없습니다.", 404, "NOT_FOUND")
            existing = snap.to_dict() or {}
            if existing.get("owner_id") != teacher_id:
                raise IdentityError("본인의 진단 경로만 수정할 수 있습니다.", 403, "PATH_ACCESS_DENIED")
            expected_rev = _revision(payload.get("expected_revision"))
            current_rev = existing.get("revision", 0)
            if current_rev != expected_rev:
                raise IdentityError("다른 기기나 창에서 먼저 수정되었습니다. 새로고침 후 다시 시도해 주세요.",
                                    409, "ADAPTIVE_REVISION_CONFLICT")
            revision = current_rev + 1
            doc = {
                **existing,
                "title": title,
                "subject": subject,
                "grade_band": grade_band,
                "description": description,
                "standards": standards,
                "diagnostic_problem_ids": diag_problem_ids,
                "remedial_nodes": remedial_nodes,
                "advanced_nodes": advanced_nodes,
                "revision": revision,
                "updated_at": now,
            }
            ref.set(doc)
            self._audit(teacher_id, "adaptive_path_update", "adaptive_path", path_id, {"revision": revision})
        else:
            path_id = uuid.uuid4().hex
            ref = self.db.collection(ADAPTIVE_PATHS).document(path_id)
            revision = 0
            doc = {
                "id": path_id,
                "owner_id": teacher_id,
                "title": title,
                "subject": subject,
                "grade_band": grade_band,
                "description": description,
                "standards": standards,
                "diagnostic_problem_ids": diag_problem_ids,
                "remedial_nodes": remedial_nodes,
                "advanced_nodes": advanced_nodes,
                "revision": revision,
                "archived": False,
                "created_at": now,
                "updated_at": now,
            }
            ref.set(doc)
            self._audit(teacher_id, "adaptive_path_create", "adaptive_path", path_id)

        return {"id": path_id, "title": title, "revision": revision, "status": "saved"}

    # -- Launching a Diagnostic Run -------------------------------------------

    def launch_run(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        path_id = _safe_id(payload.get("path_id"), "진단 경로 ID")

        p_snap = self.db.collection(ADAPTIVE_PATHS).document(path_id).get()
        if not p_snap.exists:
            raise IdentityError("진단 경로를 찾을 수 없습니다.", 404, "NOT_FOUND")
        path_doc = p_snap.to_dict() or {}
        if path_doc.get("owner_id") != teacher_id:
            raise IdentityError("작성한 진단 경로만 배포할 수 있습니다.", 403, "PATH_ACCESS_DENIED")
        if path_doc.get("archived") is True:
            raise IdentityError("보관 처리된 진단 경로는 실행할 수 없습니다.", 400, "ARCHIVED_PATH")

        # Active students in the class
        active_students = []
        for snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            m_doc = snap.to_dict() or {}
            if m_doc.get("active") is True and m_doc.get("student_id"):
                active_students.append(str(m_doc["student_id"]))

        if not active_students:
            raise IdentityError("학급에 소속된 활성 학생이 없습니다.", 400, "NO_ACTIVE_STUDENTS")

        now = _now()
        run_id = f"{class_id}__{path_id}"
        run_ref = self.db.collection(ADAPTIVE_RUNS).document(run_id)
        run_ref.set({
            "id": run_id,
            "class_id": class_id,
            "path_id": path_id,
            "owner_id": teacher_id,
            "status": "active",
            "created_at": now,
            "updated_at": now,
        })

        diag_pids = path_doc.get("diagnostic_problem_ids") or []
        created_assignments = 0

        # Create diagnostic assignments for each student & problem
        for pid in diag_pids:
            prob_snap = self.db.collection("problems").document(pid).get()
            prob = prob_snap.to_dict() or {}
            for sid in active_students:
                aid = f"{class_id}__{pid}__{sid}"
                a_ref = self.db.collection("assignments").document(aid)
                if not a_ref.get().exists:
                    a_ref.set({
                        "id": aid,
                        "class_id": class_id,
                        "problem_id": pid,
                        "student_id": sid,
                        "status": "published",
                        "snapshot": prob,
                        "is_diagnostic": True,
                        "path_id": path_id,
                        "created_at": now,
                        "updated_at": now,
                    })
                    created_assignments += 1

        # Initialize student progress documents
        for sid in active_students:
            prog_id = f"{class_id}__{path_id}__{sid}"
            prog_ref = self.db.collection(ADAPTIVE_PROGRESS).document(prog_id)
            if not prog_ref.get().exists:
                prog_ref.set({
                    "id": prog_id,
                    "class_id": class_id,
                    "path_id": path_id,
                    "student_id": sid,
                    "status": "diagnostic_assigned",
                    "standards_evidence": {},
                    "recommendation": None,
                    "teacher_decision": {
                        "status": "pending",
                        "assigned_problem_id": None,
                        "assigned_assignment_id": None,
                        "decided_by": None,
                        "decided_at": None,
                        "teacher_note": "",
                    },
                    "revision": 0,
                    "created_at": now,
                    "updated_at": now,
                })

        self._audit(teacher_id, "adaptive_run_launch", "adaptive_run", run_id, {
            "students_count": len(active_students),
            "assignments_created": created_assignments,
        })

        return {
            "run_id": run_id,
            "class_id": class_id,
            "path_id": path_id,
            "student_count": len(active_students),
            "assignments_created": created_assignments,
            "status": "launched",
        }

    # -- Sync Evaluations & Generate Recommendations --------------------------

    def sync_evaluations(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        path_id = _safe_id(payload.get("path_id"), "진단 경로 ID")

        path_snap = self.db.collection(ADAPTIVE_PATHS).document(path_id).get()
        if not path_snap.exists:
            raise IdentityError("진단 경로를 찾을 수 없습니다.", 404, "NOT_FOUND")
        path_doc = path_snap.to_dict() or {}
        diag_pids = set(path_doc.get("diagnostic_problem_ids") or [])
        remedial_map = {n.get("standard_id"): n for n in (path_doc.get("remedial_nodes") or [])}
        advanced_map = {n.get("standard_id"): n for n in (path_doc.get("advanced_nodes") or [])}

        now = _now()
        synced_count = 0

        # Query all student progress for this run
        for prog_snap in self.db.collection(ADAPTIVE_PROGRESS).where("class_id", "==", class_id).where("path_id", "==", path_id).stream():
            prog = prog_snap.to_dict() or {}
            sid = prog.get("student_id")
            if not sid:
                continue

            # Check diagnostic answers for this student
            standards_eval = {}
            total_diag_items = len(diag_pids)
            submitted_diag_items = 0

            for pid in diag_pids:
                aid = f"{class_id}__{pid}__{sid}"
                ans_stream = self.db.collection("answers").where("assignment_id", "==", aid).stream()
                for a_snap in ans_stream:
                    ans_doc = a_snap.to_dict() or {}
                    if ans_doc.get("student_id") != sid:
                        continue
                    status = ans_doc.get("submission_status")
                    if status not in ("submitted", "resubmission_complete", "revision_allowed"):
                        continue
                    submitted_diag_items += 1

                    # Look up linked standards from problem snapshot
                    p_snap = self.db.collection("problems").document(pid).get()
                    prob_data = p_snap.to_dict() or {}
                    linked_stds = (prob_data.get("learning") or {}).get("standards") or []
                    if not linked_stds:
                        # Fallback to standards defined on the path
                        linked_stds = path_doc.get("standards") or []

                    # Determine score / correctness
                    # Check confirmed grade results or auto_graded
                    is_correct = True
                    needs_help = False

                    # Check self reflection help request
                    for ref_snap in self.db.collection("selfReflections").where("assignment_id", "==", aid).stream():
                        ref_doc = ref_snap.to_dict() or {}
                        if ref_doc.get("student_id") == sid and ref_doc.get("understanding") == "need_help":
                            needs_help = True

                    # Check grading results
                    c_ver = ans_doc.get("current_version", 1)
                    for g_snap in self.db.collection("gradingResults").where("answer_id", "==", a_snap.id).stream():
                        g_doc = g_snap.to_dict() or {}
                        # If teacher grade given
                        total_score = g_doc.get("total_score")
                        max_score = g_doc.get("max_score")
                        if total_score is not None and max_score is not None and max_score > 0:
                            if total_score < (max_score * 0.7):
                                is_correct = False

                    for std in linked_stds:
                        s_id = std.get("id") if isinstance(std, dict) else str(std)
                        if not s_id:
                            continue
                        cur = standards_eval.setdefault(s_id, {
                            "code": (std.get("code") if isinstance(std, dict) else s_id) or s_id,
                            "items_count": 0,
                            "correct_count": 0,
                            "need_help": False,
                        })
                        cur["items_count"] += 1
                        if is_correct:
                            cur["correct_count"] += 1
                        if needs_help:
                            cur["need_help"] = True

            # Derive rule-based recommendation
            recommendation = _derive_recommendation(submitted_diag_items, standards_eval, remedial_map, advanced_map)

            # Update progress
            new_decision = _next_teacher_decision(prog)

            prog_status = prog.get("status", "diagnostic_assigned")
            if submitted_diag_items >= total_diag_items and total_diag_items > 0:
                prog_status = "diagnostic_completed"

            new_prog = {
                **prog,
                "status": prog_status,
                "standards_evidence": standards_eval,
                "recommendation": recommendation,
                "teacher_decision": new_decision,
                "revision": (prog.get("revision", 0) + 1),
                "updated_at": now,
            }
            prog_snap.reference.set(new_prog)
            synced_count += 1

        self._audit(teacher_id, "adaptive_evaluations_sync", "adaptive_run", f"{class_id}__{path_id}", {
            "synced_students": synced_count,
        })

        return {
            "class_id": class_id,
            "path_id": path_id,
            "synced_students": synced_count,
            "status": "synced",
        }

    # -- Teacher Decision Gate (Approve / Modify / Dismiss) -------------------

    def decide_recommendation(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        path_id = _safe_id(payload.get("path_id"), "진단 경로 ID")
        student_id = _safe_id(payload.get("student_id"), "학생 ID")
        decision = _text(payload.get("decision"), "교사 결정", 20)

        if decision not in ("approve", "modify", "dismiss"):
            raise IdentityError("올바른 교사 결정을 선택해 주세요 (approve/modify/dismiss).", 400, "INVALID_REQUEST")

        prog_id = f"{class_id}__{path_id}__{student_id}"
        prog_ref = self.db.collection(ADAPTIVE_PROGRESS).document(prog_id)
        prog_snap = prog_ref.get()
        if not prog_snap.exists:
            raise IdentityError("학생의 진단 진행 기록을 찾을 수 없습니다.", 404, "PROGRESS_NOT_FOUND")
        prog = prog_snap.to_dict() or {}

        expected_rev = _revision(payload.get("expected_revision"))
        current_rev = prog.get("revision", 0)
        if current_rev != expected_rev:
            raise IdentityError("다른 기기나 탭에서 먼저 처리되었습니다. 다시 확인해 주세요.",
                                409, "ADAPTIVE_REVISION_CONFLICT")

        now = _now()
        rec = prog.get("recommendation")
        teacher_note = _text(payload.get("teacher_note") or "", "교사 메모", 300, required=False)

        assigned_pid = None
        assigned_aid = None

        if decision == "approve":
            if not rec or not rec.get("suggested_problem_id"):
                raise IdentityError("승인할 추천 문제가 없습니다.", 400, "NO_RECOMMENDATION")
            assigned_pid = rec["suggested_problem_id"]
        elif decision == "modify":
            assigned_pid = _safe_id(payload.get("problem_id"), "배정할 문제 ID")
        elif decision == "dismiss":
            assigned_pid = None

        if assigned_pid:
            # Verify problem
            prob_snap = self.db.collection("problems").document(assigned_pid).get()
            if not prob_snap.exists:
                raise IdentityError("배정할 문제를 찾을 수 없습니다.", 404, "PROBLEM_NOT_FOUND")
            prob = prob_snap.to_dict() or {}

            # Create individual assignment for this student
            assigned_aid = f"{class_id}__{assigned_pid}__{student_id}"
            a_ref = self.db.collection("assignments").document(assigned_aid)
            a_ref.set({
                "id": assigned_aid,
                "class_id": class_id,
                "problem_id": assigned_pid,
                "student_id": student_id,
                "status": "published",
                "snapshot": prob,
                "path_id": path_id,
                "path_step": "personalized",
                "created_at": now,
                "updated_at": now,
            })

        decision_status = "approved" if decision == "approve" else ("modified" if decision == "modify" else "dismissed")

        new_prog = {
            **prog,
            "status": "path_assigned" if assigned_aid else "dismissed",
            "teacher_decision": {
                "status": decision_status,
                "assigned_problem_id": assigned_pid,
                "assigned_assignment_id": assigned_aid,
                "decided_by": teacher_id,
                "decided_at": now,
                "teacher_note": teacher_note,
            },
            "revision": current_rev + 1,
            "updated_at": now,
        }
        prog_ref.set(new_prog)

        self._audit(teacher_id, "adaptive_recommendation_decide", "adaptive_progress", prog_id, {
            "decision": decision_status,
            "assigned_problem_id": assigned_pid,
            "assigned_assignment_id": assigned_aid,
        })

        return {
            "student_id": student_id,
            "decision": decision_status,
            "assigned_problem_id": assigned_pid,
            "assigned_assignment_id": assigned_aid,
            "revision": current_rev + 1,
            "status": "success",
        }

    # -- Query State (Teacher view vs Student view) ---------------------------

    def _get_teacher_state(self, actor: Dict[str, Any], class_id: str, path_id: str,
                           path_snap, path_doc: Dict[str, Any]) -> Dict[str, Any]:
        """Teacher dashboard view of one diagnostic path for a class."""
        self._require_teacher_class(actor, class_id, action="analyze")
        # Build teacher view with all students
        roster = {}
        for m_snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            m_doc = m_snap.to_dict() or {}
            if m_doc.get("active") is not True:
                continue
            sid = m_doc.get("student_id")
            if not sid:
                continue
            st_snap = self.db.collection("students").document(sid).get()
            st_doc = st_snap.to_dict() or {}
            roster[sid] = {
                "name": st_doc.get("name", "학생"),
                "number": str(m_doc.get("number") or st_doc.get("number") or ""),
            }

        students_progress = []
        for prog_snap in self.db.collection(ADAPTIVE_PROGRESS).where("class_id", "==", class_id).where("path_id", "==", path_id).stream():
            prog = prog_snap.to_dict() or {}
            sid = prog.get("student_id")
            member = roster.get(sid, {"name": "학생", "number": ""})
            students_progress.append({
                "student_id": sid,
                "student_name": member["name"],
                "student_number": member["number"],
                "status": prog.get("status", "diagnostic_assigned"),
                "standards_evidence": prog.get("standards_evidence") or {},
                "recommendation": prog.get("recommendation"),
                "teacher_decision": {
                    **(prog.get("teacher_decision") or {}),
                    "decided_at": _iso((prog.get("teacher_decision") or {}).get("decided_at")),
                },
                "revision": prog.get("revision", 0),
                "updated_at": _iso(prog.get("updated_at")),
            })

        def order_key(s):
            try:
                return (0, int(s["student_number"]), s["student_name"])
            except (ValueError, TypeError):
                return (1, 0, s["student_name"])

        students_progress.sort(key=order_key)

        return {
            "class_id": class_id,
            "path": {
                "id": path_snap.id,
                "title": path_doc.get("title", ""),
                "subject": path_doc.get("subject", ""),
                "grade_band": path_doc.get("grade_band", ""),
                "standards": path_doc.get("standards") or [],
            },
            "students": students_progress,
            "scope_note": "교사 전용 대시보드로, 학생별 진단 응답 근거와 추천 다음 단계를 검토하고 승인·수정할 수 있습니다.",
        }

    def _get_student_state(self, actor: Dict[str, Any], class_id: str, path_id: str,
                           path_doc: Dict[str, Any]) -> Dict[str, Any]:
        """Student view: neutral concept progress and the next activity."""
        self._require_student_class(actor, class_id)
        student_id = str(actor["id"])

        prog_id = f"{class_id}__{path_id}__{student_id}"
        prog_snap = self.db.collection(ADAPTIVE_PROGRESS).document(prog_id).get()
        prog = prog_snap.to_dict() or {} if prog_snap.exists else {}

        decision = prog.get("teacher_decision") or {}
        dec_status = decision.get("status", "pending")

        next_activity = None
        if dec_status in ("approved", "modified"):
            prob_snap = self.db.collection("problems").document(decision.get("assigned_problem_id", "")).get()
            prob = prob_snap.to_dict() or {} if prob_snap.exists else {}
            next_activity = {
                "status": "ready",
                "title": prob.get("title", "맞춤 배움 활동"),
                "assignment_id": decision.get("assigned_assignment_id"),
                "teacher_note": decision.get("teacher_note", ""),
                "message": "선생님이 승인한 다음 배움 활동이 준비되었습니다.",
            }
        elif dec_status == "dismissed":
            next_activity = {
                "status": "completed",
                "message": "이번 단원의 진단 및 배움 활동을 마쳤습니다.",
            }
        elif prog.get("status") == "diagnostic_completed":
            next_activity = {
                "status": "waiting_teacher",
                "message": "진단 문항을 모두 완료했습니다. 선생님이 다음 배움 활동을 확인하고 계십니다.",
            }
        else:
            next_activity = {
                "status": "diagnostic_in_progress",
                "message": "먼저 배정된 진단 문제를 차근차근 해결해 보세요.",
            }

        # Neutral, concept-based evidence view for the student (no ranks, scores, or levels)
        concept_progress = []
        standards_data = prog.get("standards_evidence") or {}
        for std_id, s_info in standards_data.items():
            concept_progress.append({
                "concept_code": s_info.get("code", std_id),
                "status_label": "개념 다지기 완료" if s_info.get("correct_count", 0) >= s_info.get("items_count", 1) else "개념 학습 진행 중",
            })

        return {
            "class_id": class_id,
            "path_id": path_id,
            "path_title": path_doc.get("title", ""),
            "concept_progress": concept_progress,
            "next_activity": next_activity,
        }

    def get_state(self, actor: Dict[str, Any], class_id: str, path_id: str) -> Dict[str, Any]:
        class_id = _safe_id(class_id, "학급 ID")
        path_id = _safe_id(path_id, "진단 경로 ID")

        path_snap = self.db.collection(ADAPTIVE_PATHS).document(path_id).get()
        if not path_snap.exists:
            raise IdentityError("진단 경로를 찾을 수 없습니다.", 404, "NOT_FOUND")
        path_doc = path_snap.to_dict() or {}

        if actor.get("role") == "teacher":
            return self._get_teacher_state(actor, class_id, path_id, path_snap, path_doc)

        elif actor.get("role") == "student":
            return self._get_student_state(actor, class_id, path_id, path_doc)
        else:
            raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")
