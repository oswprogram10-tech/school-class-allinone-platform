"""Interactive Branching Materials and Quests Service (B16).

Authoring, branching quest playback, teacher sharing, and class assignment (E08, E12).

Design Principles & Invariants:
1. Visual Branching Quest Authoring: Interactive card/slide activities with
   branching logic (correct -> next mission, incorrect -> hint/remediation card).
2. Graph Integrity: Start node must exist; referenced next_node_ids must be valid.
3. Cross-Device & Accessibility: Fully responsive for PC, tablet, and Chromebooks;
   touch tap and keyboard (Tab/Enter) friendly.
4. Free Sharing & Cloning: Materials can be shared freely in the teacher library;
   other teachers can clone an independent copy to adapt for their own classroom.
   No paid content, monetization or marketplace fees.
5. Snapshot Isolation: Assigning to a class creates an immutable snapshot run
   so subsequent edits to the author's copy do not break student progress.
6. Privacy & Isolation: Students only access their own quest progress.
"""
from datetime import datetime, timezone
import copy
import re
import uuid
from typing import Any, Dict, List, Optional

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text

MATERIALS = "interactiveMaterials"
RUNS = "interactiveMaterialRuns"
PROGRESS = "interactiveStudentProgress"

MAX_NODES = 30
MAX_CHOICES_PER_NODE = 6
MAX_TITLE_LENGTH = 100
MAX_BODY_LENGTH = 2000
MAX_REVISION = 1_000_000


def _now():
    return datetime.now(timezone.utc)


def _revision(value: Any) -> int:
    if type(value) is not int or value < 0 or value > MAX_REVISION:
        raise IdentityError("버전 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


class InteractiveMaterialsService:
    """Service managing visual interactive branching materials and classroom quests."""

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

    # -- Validation -----------------------------------------------------------

    def _validate_nodes(self, nodes: List[Dict[str, Any]], start_node_id: str) -> List[Dict[str, Any]]:
        if not isinstance(nodes, list) or not (1 <= len(nodes) <= MAX_NODES):
            raise IdentityError(f"카드는 1개 이상 {MAX_NODES}개 이하로 구성해 주세요.", 400, "INVALID_REQUEST")

        node_ids = set()
        clean_nodes = []
        has_terminal = False

        for n in nodes:
            if not isinstance(n, dict):
                raise IdentityError("카드 정보 형식이 올바르지 않습니다.", 400, "INVALID_REQUEST")
            nid = _safe_id(n.get("id"), "카드 ID")
            if nid in node_ids:
                raise IdentityError(f"중복된 카드 ID가 있습니다: {nid}", 400, "INVALID_REQUEST")
            node_ids.add(nid)

            title = _text(n.get("title") or "카드", "카드 제목", 100)
            body = _text(n.get("body") or "", "카드 본문/상황 설명", MAX_BODY_LENGTH, required=False)
            problem_id = _safe_id(n["problem_id"], "문제 ID") if n.get("problem_id") else None
            is_terminal = bool(n.get("is_terminal"))
            if is_terminal:
                has_terminal = True

            hint_nid = _safe_id(n["hint_node_id"], "힌트 카드 ID") if n.get("hint_node_id") else None

            # Validate choices
            raw_choices = n.get("choices") or []
            if not isinstance(raw_choices, list) or len(raw_choices) > MAX_CHOICES_PER_NODE:
                raise IdentityError(f"선택지는 카드당 최대 {MAX_CHOICES_PER_NODE}개까지 가능합니다.", 400, "INVALID_REQUEST")

            clean_choices = []
            for c in raw_choices:
                if not isinstance(c, dict):
                    continue
                cid = _safe_id(c.get("id") or uuid.uuid4().hex[:8], "선택지 ID")
                ctext = _text(c.get("text"), "선택지 내용", 200)
                is_correct = bool(c.get("is_correct"))
                next_nid = _safe_id(c["next_node_id"], "이동할 카드 ID") if c.get("next_node_id") else None
                feedback = _text(c.get("feedback") or "", "피드백", 300, required=False)
                clean_choices.append({
                    "id": cid,
                    "text": ctext,
                    "is_correct": is_correct,
                    "next_node_id": next_nid,
                    "feedback": feedback,
                })

            clean_nodes.append({
                "id": nid,
                "title": title,
                "body": body,
                "problem_id": problem_id,
                "choices": clean_choices,
                "hint_node_id": hint_nid,
                "is_terminal": is_terminal,
            })

        if start_node_id not in node_ids:
            raise IdentityError(f"시작 카드({start_node_id})가 카드 목록에 존재하지 않습니다.", 400, "INVALID_START_NODE")

        # Verify next_node_id and hint_node_id targets
        for cn in clean_nodes:
            if cn.get("hint_node_id") and cn["hint_node_id"] not in node_ids:
                raise IdentityError(f"카드 '{cn['title']}'의 힌트 대상 카드가 존재하지 않습니다.", 400, "INVALID_NODE_LINK")
            for ch in cn["choices"]:
                if ch.get("next_node_id") and ch["next_node_id"] not in node_ids:
                    raise IdentityError(f"카드 '{cn['title']}'의 선택지 연결 카드가 존재하지 않습니다.", 400, "INVALID_NODE_LINK")

        return clean_nodes

    # -- Authoring CRUD -------------------------------------------------------

    def list_materials(self, actor: Dict[str, Any]) -> List[Dict[str, Any]]:
        teacher_id = self._teacher_id(actor)
        materials = []
        for snap in self.db.collection(MATERIALS).where("owner_id", "==", teacher_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("archived") is True:
                continue
            materials.append({
                "id": snap.id,
                "title": doc.get("title", ""),
                "subject": doc.get("subject", ""),
                "grade_band": doc.get("grade_band", ""),
                "description": doc.get("description", ""),
                "nodes_count": len(doc.get("nodes") or []),
                "is_shared": doc.get("is_shared", False),
                "revision": doc.get("revision", 0),
                "created_at": _iso(doc.get("created_at")),
                "updated_at": _iso(doc.get("updated_at")),
            })
        materials.sort(key=lambda m: str(m.get("created_at") or ""), reverse=True)
        return materials

    def list_shared_materials(self, actor: Dict[str, Any], query_str: Optional[str] = None) -> List[Dict[str, Any]]:
        # Teachers can browse shared materials for free cloning
        self._teacher_id(actor)
        shared = []
        for snap in self.db.collection(MATERIALS).where("is_shared", "==", True).stream():
            doc = snap.to_dict() or {}
            if doc.get("archived") is True:
                continue
            title = doc.get("title", "")
            subject = doc.get("subject", "")
            if query_str and query_str.strip():
                q = query_str.strip().casefold()
                if q not in title.casefold() and q not in subject.casefold():
                    continue
            shared.append({
                "id": snap.id,
                "title": title,
                "subject": subject,
                "grade_band": doc.get("grade_band", ""),
                "description": doc.get("description", ""),
                "nodes_count": len(doc.get("nodes") or []),
                "owner_id": doc.get("owner_id", ""),
                "shared_at": _iso(doc.get("shared_at")),
            })
        shared.sort(key=lambda s: str(s.get("shared_at") or ""), reverse=True)
        return shared

    def get_material(self, actor: Dict[str, Any], material_id: str) -> Dict[str, Any]:
        material_id = _safe_id(material_id, "자료 ID")
        snap = self.db.collection(MATERIALS).document(material_id).get()
        if not snap.exists:
            raise IdentityError("인터랙티브 자료를 찾을 수 없습니다.", 404, "NOT_FOUND")
        doc = snap.to_dict() or {}
        if doc.get("archived") is True:
            raise IdentityError("보관 처리된 자료입니다.", 400, "ARCHIVED_MATERIAL")

        role = actor.get("role")
        if role == "teacher":
            teacher_id = self._teacher_id(actor)
            if doc.get("owner_id") != teacher_id and not doc.get("is_shared"):
                raise IdentityError("공유되지 않은 자료입니다.", 403, "MATERIAL_ACCESS_DENIED")
        else:
            # Students never read the authoring copy (it carries the answer key).
            raise IdentityError("퀘스트는 배정된 과제에서 열 수 있습니다.", 403, "MATERIAL_ACCESS_DENIED")

        return {
            "id": snap.id,
            "owner_id": doc.get("owner_id", ""),
            "title": doc.get("title", ""),
            "subject": doc.get("subject", ""),
            "grade_band": doc.get("grade_band", ""),
            "description": doc.get("description", ""),
            "start_node_id": doc.get("start_node_id", ""),
            "nodes": doc.get("nodes") or [],
            "is_shared": doc.get("is_shared", False),
            "revision": doc.get("revision", 0),
            "created_at": _iso(doc.get("created_at")),
            "updated_at": _iso(doc.get("updated_at")),
        }

    def save_material(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        title = _text(payload.get("title"), "자료 제목", MAX_TITLE_LENGTH)
        subject = _text(payload.get("subject"), "교과", 50)
        grade_band = _text(payload.get("grade_band") or "공통", "학년군", 20, required=False)
        description = _text(payload.get("description") or "", "자료 설명", 500, required=False)
        start_node_id = _safe_id(payload.get("start_node_id"), "시작 카드 ID")

        raw_nodes = payload.get("nodes")
        clean_nodes = self._validate_nodes(raw_nodes, start_node_id)

        now = _now()
        material_id = payload.get("material_id")

        if material_id:
            material_id = _safe_id(material_id, "자료 ID")
            ref = self.db.collection(MATERIALS).document(material_id)
            snap = ref.get()
            if not snap.exists:
                raise IdentityError("수정할 자료를 찾을 수 없습니다.", 404, "NOT_FOUND")
            existing = snap.to_dict() or {}
            if existing.get("owner_id") != teacher_id:
                raise IdentityError("본인의 자료만 수정할 수 있습니다.", 403, "MATERIAL_ACCESS_DENIED")
            expected_rev = _revision(payload.get("expected_revision"))
            current_rev = existing.get("revision", 0)
            if current_rev != expected_rev:
                raise IdentityError("다른 기기나 창에서 먼저 수정되었습니다. 새로고침 후 다시 시도해 주세요.",
                                    409, "INTERACTIVE_REVISION_CONFLICT")
            revision = current_rev + 1
            doc = {
                **existing,
                "title": title,
                "subject": subject,
                "grade_band": grade_band,
                "description": description,
                "start_node_id": start_node_id,
                "nodes": clean_nodes,
                "revision": revision,
                "updated_at": now,
            }
            ref.set(doc)
            self._audit(teacher_id, "interactive_material_update", "material", material_id, {"revision": revision})
        else:
            material_id = uuid.uuid4().hex
            ref = self.db.collection(MATERIALS).document(material_id)
            revision = 0
            doc = {
                "id": material_id,
                "owner_id": teacher_id,
                "title": title,
                "subject": subject,
                "grade_band": grade_band,
                "description": description,
                "start_node_id": start_node_id,
                "nodes": clean_nodes,
                "is_shared": False,
                "shared_at": None,
                "revision": revision,
                "archived": False,
                "created_at": now,
                "updated_at": now,
            }
            ref.set(doc)
            self._audit(teacher_id, "interactive_material_create", "material", material_id)

        return {"id": material_id, "title": title, "revision": revision, "status": "saved"}

    def clone_material(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        source_id = _safe_id(payload.get("source_id"), "원본 자료 ID")

        snap = self.db.collection(MATERIALS).document(source_id).get()
        if not snap.exists:
            raise IdentityError("복사할 자료를 찾을 수 없습니다.", 404, "NOT_FOUND")
        source = snap.to_dict() or {}
        if source.get("archived") is True or not source.get("is_shared"):
            raise IdentityError("공유된 자료만 복사할 수 있습니다.", 403, "CLONE_NOT_ALLOWED")

        now = _now()
        new_id = uuid.uuid4().hex
        new_doc = {
            "id": new_id,
            "owner_id": teacher_id,
            "title": f"{source.get('title', '인터랙티브 자료')} (사본)",
            "subject": source.get("subject", ""),
            "grade_band": source.get("grade_band", ""),
            "description": source.get("description", ""),
            "start_node_id": source.get("start_node_id", ""),
            "nodes": copy.deepcopy(source.get("nodes", [])),
            "is_shared": False,
            "shared_at": None,
            "revision": 0,
            "archived": False,
            "cloned_from": source_id,
            "created_at": now,
            "updated_at": now,
        }
        self.db.collection(MATERIALS).document(new_id).set(new_doc)
        self._audit(teacher_id, "interactive_material_clone", "material", new_id, {"source_id": source_id})
        return {"id": new_id, "title": new_doc["title"], "status": "cloned"}

    def share_material(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        material_id = _safe_id(payload.get("material_id"), "자료 ID")
        is_shared = bool(payload.get("is_shared"))

        ref = self.db.collection(MATERIALS).document(material_id)
        snap = ref.get()
        if not snap.exists:
            raise IdentityError("자료를 찾을 수 없습니다.", 404, "NOT_FOUND")
        doc = snap.to_dict() or {}
        if doc.get("owner_id") != teacher_id:
            raise IdentityError("본인의 자료만 공유 상태를 변경할 수 있습니다.", 403, "MATERIAL_ACCESS_DENIED")

        now = _now()
        ref.update({
            "is_shared": is_shared,
            "shared_at": now if is_shared else None,
            "updated_at": now,
        })
        self._audit(teacher_id, "interactive_material_share", "material", material_id, {"is_shared": is_shared})
        return {"id": material_id, "is_shared": is_shared, "status": "updated"}

    # -- Classroom Assignment & Playback --------------------------------------

    def assign_to_class(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        material_id = _safe_id(payload.get("material_id"), "자료 ID")

        snap = self.db.collection(MATERIALS).document(material_id).get()
        if not snap.exists:
            raise IdentityError("자료를 찾을 수 없습니다.", 404, "NOT_FOUND")
        mat_doc = snap.to_dict() or {}
        if mat_doc.get("owner_id") != teacher_id and not mat_doc.get("is_shared"):
            raise IdentityError("본인이 작성했거나 공유된 자료만 배정할 수 있습니다.", 403, "MATERIAL_ACCESS_DENIED")

        now = _now()
        run_id = f"{class_id}__{material_id}"
        run_ref = self.db.collection(RUNS).document(run_id)

        # Snapshot of material isolates active student run from later edits
        run_ref.set({
            "id": run_id,
            "class_id": class_id,
            "material_id": material_id,
            "owner_id": teacher_id,
            "snapshot": copy.deepcopy(mat_doc),
            "status": "active",
            "created_at": now,
            "updated_at": now,
        })

        self._audit(teacher_id, "interactive_run_assign", "run", run_id, {"class_id": class_id, "material_id": material_id})
        return {"run_id": run_id, "status": "assigned"}

    def unassign_from_class(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        material_id = _safe_id(payload.get("material_id"), "자료 ID")
        run_id = f"{class_id}__{material_id}"
        run_ref = self.db.collection(RUNS).document(run_id)
        if not run_ref.get().exists:
            raise IdentityError("배정된 퀘스트를 찾을 수 없습니다.", 404, "RUN_NOT_FOUND")
        run_ref.update({"status": "closed", "updated_at": _now()})
        self._audit(teacher_id, "interactive_run_unassign", "run", run_id, {"class_id": class_id, "material_id": material_id})
        return {"run_id": run_id, "status": "closed"}

    def _student_class_ids(self, actor: Dict[str, Any], class_id: Optional[str]) -> List[str]:
        if class_id:
            return [self._require_student_class(actor, class_id)]
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "STUDENT_REQUIRED")
        student_id = str(actor["id"])
        result = []
        for m_snap in self.db.collection("classMemberships").where("student_id", "==", student_id).stream():
            m_doc = m_snap.to_dict() or {}
            cid = m_doc.get("class_id")
            if m_doc.get("active") is not True or not cid:
                continue
            c_snap = self.db.collection("classes").document(cid).get()
            c_doc = (c_snap.to_dict() or {}) if c_snap.exists else {}
            if c_doc.get("active") is True and c_doc.get("status") == "active":
                result.append(cid)
        return result

    def list_runs(self, actor: Dict[str, Any], class_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Quests handed out to a class. Never includes card contents or answer keys."""
        role = actor.get("role") if isinstance(actor, dict) else None
        if role == "teacher":
            if not class_id:
                raise IdentityError("학급을 골라 주세요.", 400, "INVALID_REQUEST")
            class_id = self._require_teacher_class(actor, class_id, action="read")
            counts: Dict[str, Dict[str, int]] = {}
            for p_snap in self.db.collection(PROGRESS).where("class_id", "==", class_id).stream():
                p_doc = p_snap.to_dict() or {}
                c = counts.setdefault(p_doc.get("material_id"), {"started": 0, "completed": 0})
                c["started"] += 1
                if p_doc.get("status") == "completed":
                    c["completed"] += 1
            runs = []
            for r_snap in self.db.collection(RUNS).where("class_id", "==", class_id).stream():
                r_doc = r_snap.to_dict() or {}
                snapshot = r_doc.get("snapshot") or {}
                mid = r_doc.get("material_id")
                c = counts.get(mid, {"started": 0, "completed": 0})
                runs.append({
                    "class_id": class_id,
                    "material_id": mid,
                    "title": snapshot.get("title", ""),
                    "nodes_count": len(snapshot.get("nodes") or []),
                    "status": r_doc.get("status", "active"),
                    "assigned_at": _iso(r_doc.get("updated_at")),
                    "started": c["started"],
                    "completed": c["completed"],
                })
            runs.sort(key=lambda r: str(r.get("assigned_at") or ""), reverse=True)
            return runs
        if role != "student":
            raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")
        student_id = str(actor["id"])
        runs = []
        for cid in self._student_class_ids(actor, class_id):
            prog = {}
            for p_snap in self.db.collection(PROGRESS).where("class_id", "==", cid).where("student_id", "==", student_id).stream():
                p_doc = p_snap.to_dict() or {}
                prog[p_doc.get("material_id")] = p_doc
            for r_snap in self.db.collection(RUNS).where("class_id", "==", cid).stream():
                r_doc = r_snap.to_dict() or {}
                if r_doc.get("status") != "active":
                    continue
                snapshot = r_doc.get("snapshot") or {}
                mid = r_doc.get("material_id")
                p_doc = prog.get(mid)
                runs.append({
                    "class_id": cid,
                    "material_id": mid,
                    "title": snapshot.get("title", ""),
                    "description": snapshot.get("description", ""),
                    "status": (p_doc.get("status") or "in_progress") if p_doc else "not_started",
                    "completed_at": _iso(p_doc.get("completed_at")) if p_doc else None,
                    "assigned_at": _iso(r_doc.get("updated_at")),
                })
        runs.sort(key=lambda r: str(r.get("assigned_at") or ""), reverse=True)
        return runs

    def get_play_state(self, actor: Dict[str, Any], class_id: str, material_id: str) -> Dict[str, Any]:
        class_id = _safe_id(class_id, "학급 ID")
        material_id = _safe_id(material_id, "자료 ID")

        run_id = f"{class_id}__{material_id}"
        run_snap = self.db.collection(RUNS).document(run_id).get()
        if not run_snap.exists:
            raise IdentityError("배정된 퀘스트를 찾을 수 없습니다.", 404, "RUN_NOT_FOUND")
        run_doc = run_snap.to_dict() or {}
        snapshot = run_doc.get("snapshot") or {}
        nodes_map = {n["id"]: n for n in (snapshot.get("nodes") or [])}
        start_nid = snapshot.get("start_node_id")

        role = actor.get("role")
        if role == "student":
            self._require_student_class(actor, class_id)
            if run_doc.get("status") != "active":
                raise IdentityError("선생님이 닫은 퀘스트입니다.", 403, "RUN_CLOSED")

        if role == "teacher":
            self._require_teacher_class(actor, class_id, action="analyze")
            # Collect students' progress
            students_progress = []
            for p_snap in self.db.collection(PROGRESS).where("class_id", "==", class_id).where("material_id", "==", material_id).stream():
                p_doc = p_snap.to_dict() or {}
                sid = p_doc.get("student_id")
                st_snap = self.db.collection("students").document(sid).get()
                s_name = (st_snap.to_dict() or {}).get("name", "학생") if st_snap.exists else "학생"
                students_progress.append({
                    "student_id": sid,
                    "student_name": s_name,
                    "current_node_id": p_doc.get("current_node_id"),
                    "status": p_doc.get("status", "in_progress"),
                    "attempts_count": p_doc.get("attempts_count", 0),
                    "completed_at": _iso(p_doc.get("completed_at")),
                })

            return {
                "material_id": material_id,
                "title": snapshot.get("title", ""),
                "description": snapshot.get("description", ""),
                "status": run_doc.get("status", "active"),
                "total_nodes": len(snapshot.get("nodes") or []),
                "students": students_progress,
            }

        elif role == "student":
            self._require_student_class(actor, class_id)
            student_id = str(actor["id"])
            prog_id = f"{class_id}__{material_id}__{student_id}"
            prog_ref = self.db.collection(PROGRESS).document(prog_id)
            prog_snap = prog_ref.get()

            now = _now()
            if not prog_snap.exists:
                # Initialize student progress at start node
                prog_doc = {
                    "id": prog_id,
                    "class_id": class_id,
                    "material_id": material_id,
                    "student_id": student_id,
                    "current_node_id": start_nid,
                    "visited_node_ids": [start_nid],
                    "attempts_count": 0,
                    "status": "in_progress",
                    "completed_at": None,
                    "created_at": now,
                    "updated_at": now,
                }
                prog_ref.set(prog_doc)
            else:
                prog_doc = prog_snap.to_dict() or {}

            curr_nid = prog_doc.get("current_node_id") or start_nid
            curr_node = nodes_map.get(curr_nid)
            if not curr_node and start_nid:
                curr_node = nodes_map.get(start_nid)

            # Strip correct answer markers for student view
            safe_node = None
            if curr_node:
                safe_node = {
                    "id": curr_node.get("id"),
                    "title": curr_node.get("title"),
                    "body": curr_node.get("body"),
                    "problem_id": curr_node.get("problem_id"),
                    "is_terminal": curr_node.get("is_terminal", False),
                    "choices": [
                        {"id": c.get("id"), "text": c.get("text")}
                        for c in (curr_node.get("choices") or [])
                    ],
                }

            return {
                "class_id": class_id,
                "material_id": material_id,
                "material_title": snapshot.get("title", "인터랙티브 퀘스트"),
                "current_node": safe_node,
                "status": prog_doc.get("status", "in_progress"),
                "attempts_count": prog_doc.get("attempts_count", 0),
                "visited_count": len(prog_doc.get("visited_node_ids") or []),
            }

        raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

    def step_play(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        class_id = self._require_student_class(actor, payload.get("class_id"))
        material_id = _safe_id(payload.get("material_id"), "자료 ID")
        node_id = _safe_id(payload.get("node_id"), "카드 ID")
        choice_id = _safe_id(payload.get("choice_id"), "선택지 ID")
        student_id = str(actor["id"])

        run_id = f"{class_id}__{material_id}"
        run_snap = self.db.collection(RUNS).document(run_id).get()
        if not run_snap.exists:
            raise IdentityError("진행 중인 퀘스트가 없습니다.", 404, "RUN_NOT_FOUND")
        run_doc = run_snap.to_dict() or {}
        if run_doc.get("status") != "active":
            raise IdentityError("선생님이 닫은 퀘스트입니다.", 403, "RUN_CLOSED")

        snapshot = run_doc.get("snapshot") or {}
        nodes_map = {n["id"]: n for n in (snapshot.get("nodes") or [])}
        curr_node = nodes_map.get(node_id)
        if not curr_node:
            raise IdentityError("유효하지 않은 카드입니다.", 404, "NODE_NOT_FOUND")

        # Find chosen choice
        chosen = None
        for c in (curr_node.get("choices") or []):
            if c.get("id") == choice_id:
                chosen = c
                break
        if not chosen:
            raise IdentityError("유효하지 않은 선택지입니다.", 400, "CHOICE_NOT_FOUND")

        is_correct = chosen.get("is_correct", False)
        feedback = chosen.get("feedback")

        # Branching logic
        if is_correct:
            next_nid = chosen.get("next_node_id") or node_id
            if not feedback:
                feedback = "정답입니다! 다음 미션으로 나아갑니다."
        else:
            # If incorrect, route to hint_node_id if configured, else retry current
            next_nid = curr_node.get("hint_node_id") or chosen.get("next_node_id") or node_id
            if not feedback:
                feedback = "아쉽네요. 힌트를 확인하고 다시 도전해 보세요!"

        next_node = nodes_map.get(next_nid)
        is_completed = bool(next_node and next_node.get("is_terminal"))

        # Update student progress
        prog_id = f"{class_id}__{material_id}__{student_id}"
        prog_ref = self.db.collection(PROGRESS).document(prog_id)
        prog_snap = prog_ref.get()
        prog = prog_snap.to_dict() or {} if prog_snap.exists else {}

        now = _now()
        visited = list(prog.get("visited_node_ids") or [])
        if next_nid not in visited:
            visited.append(next_nid)

        new_doc = {
            **prog,
            "id": prog_id,
            "class_id": class_id,
            "material_id": material_id,
            "student_id": student_id,
            "current_node_id": next_nid,
            "visited_node_ids": visited,
            "attempts_count": prog.get("attempts_count", 0) + 1,
            "status": "completed" if is_completed else "in_progress",
            "completed_at": now if is_completed else prog.get("completed_at"),
            "updated_at": now,
        }
        prog_ref.set(new_doc)

        safe_next_node = None
        if next_node:
            safe_next_node = {
                "id": next_node.get("id"),
                "title": next_node.get("title"),
                "body": next_node.get("body"),
                "problem_id": next_node.get("problem_id"),
                "is_terminal": next_node.get("is_terminal", False),
                "choices": [
                    {"id": c.get("id"), "text": c.get("text")}
                    for c in (next_node.get("choices") or [])
                ],
            }

        return {
            "is_correct": is_correct,
            "feedback": feedback,
            "next_node": safe_next_node,
            "is_completed": is_completed,
            "status": "completed" if is_completed else "in_progress",
        }
