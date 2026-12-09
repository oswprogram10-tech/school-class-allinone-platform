"""Firestore-backed teacher problem bank, assignments, answers, grading, and publication.

Complete Phase 3 assessment workflows with teacher and student authorization,
immutable copy-on-write problem snapshots, immutable answer versions,
optimistic locking, and strict separation between grading and publication.
"""
import copy
from datetime import datetime, timezone
import json
import re
import uuid

from .identity import IdentityError, grant_is_active
from .secret_keys import master_key
from .evaluation_common import _text
from . import core_store

try:
    from .question_types import (
        QUESTION_TYPES, validate_question_config, sanitize_question_for_student,
        auto_grade_answer, format_answer_body, QuestionValidationError,
        canonicalize_matching_pairs, project_matching_pairs_for_student
    )
except ImportError:
    from question_types import (
        QUESTION_TYPES, validate_question_config, sanitize_question_for_student,
        auto_grade_answer, format_answer_body, QuestionValidationError,
        canonicalize_matching_pairs, project_matching_pairs_for_student
    )

REVIEW_KEYS = ("alignment", "language", "evidence", "fairness")


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


def _offline_conflict(message, code, version=None):
    error = IdentityError(message, 409, code)
    snapshot = {"code": code, "status": 409}
    if version is not None:
        snapshot["version"] = version
    error.remote_snapshot = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
    return error


def _date(value, label):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    if not isinstance(value, str):
        raise IdentityError(f"{label} 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
    v = value.strip()
    if not v:
        return None
    try:
        parsed = datetime.fromisoformat(v)
        return parsed.isoformat()
    except ValueError:
        raise IdentityError(f"{label} 형식을 확인해 주세요.", 400, "INVALID_REQUEST")


def _compute_state(assignment, now=None):
    if now is None:
        now = datetime.now(timezone.utc)
    status = assignment.get("status", "draft")
    if status == "draft":
        return "draft"
    if status == "ended":
        return "ended"
    if status == "closed":
        return "closed"
    due_at = assignment.get("due_at")
    starts_at = assignment.get("starts_at")
    if due_at:
        due_dt = datetime.fromisoformat(due_at) if isinstance(due_at, str) else due_at
        if due_dt.tzinfo is None:
            due_dt = due_dt.replace(tzinfo=timezone.utc)
        if now > due_dt:
            return "closed"
    if starts_at:
        starts_dt = datetime.fromisoformat(starts_at) if isinstance(starts_at, str) else starts_at
        if starts_dt.tzinfo is None:
            starts_dt = starts_dt.replace(tzinfo=timezone.utc)
        if now < starts_dt:
            return "scheduled"
    return "active"


def student_problem(problem, student_id="", assignment_id="", matching_id_secret=None):
    result = sanitize_question_for_student(problem, student_id, assignment_id, matching_id_secret)
    result["created_at"] = _iso(result.get("created_at"))
    result["updated_at"] = _iso(result.get("updated_at"))
    for key in ("model_answer", "author_id", "teacher_memo"):
        result.pop(key, None)
    if not result.get("show_hint", True):
        result["hint"] = ""
    if "learning" in result:
        stds = []
        for s in result["learning"].get("standards", []):
            rel = {k: v for k, v in s.get("release", {}).items() if k != "review_note"}
            stds.append({k: s[k] for k in ("code", "body", "subject", "grade_band", "content_area", "source_location") if k in s} | {"release": rel})
        result["learning"] = {"version": 1, "standards": stds}
        result["rubrics"] = [
            {k: r[k] for k in ("id", "label", "max_score", "student_description") if k in r}
            for r in result.get("rubrics", [])
        ]
        sc = problem["learning"].get("scaffold")
        if sc and sc.get("approved") is True:
            result["learning"]["scaffold"] = {
                "keywords": list(sc.get("keywords", [])),
                "graphic_organizer": sc.get("graphic_organizer", ""),
                "sentence_starters": list(sc.get("sentence_starters", [])),
            }
    else:
        result["rubrics"] = [
            {k: r[k] for k in ("id", "label", "max_score") if k in r}
            for r in result.get("rubrics", [])
        ]
    return result


class AssessmentDataService:
    """Persist authored problems, assignments, answers, grading, and publication."""

    def __init__(self, identity_service, notification_provider=None):
        self.identity = identity_service
        self.db = identity_service.db
        self._notification_provider = notification_provider
        self._matching_id_secret = None

    def matching_id_secret(self):
        if self._matching_id_secret is None:
            settings = getattr(self.identity, "settings", None)
            if settings is None:
                raise IdentityError("연결형 문항 보안 키를 사용할 수 없습니다.", 503, "SECRET_KEY_NOT_CONFIGURED")
            try:
                self._matching_id_secret = master_key(settings)
            except RuntimeError as error:
                raise IdentityError("연결형 문항 보안 키가 구성되지 않았습니다.", 503, "SECRET_KEY_NOT_CONFIGURED") from error
        return self._matching_id_secret

    @staticmethod
    def _teacher(actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        return actor["id"]

    @staticmethod
    def _student(actor):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        return actor["id"]

    def _teacher_uid(self, actor):
        teacher_id = self._teacher(actor)
        teacher = core_store.teacher_doc(self.db, teacher_id).get()
        profile = teacher.to_dict() if teacher.exists else None
        uid = profile.get("uid") if profile else None
        if not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid

    def _require_learning_review(self, problem, teacher_id, tx=None):
        if not isinstance(problem, dict) or "learning" not in problem:
            return
        review = problem["learning"].get("review", {})
        if not all(review.get(k) is True for k in REVIEW_KEYS):
            raise IdentityError("배포 전에 학습 목표·쉬운 문장·판단 근거·공정성 점검을 완료해 주세요.", 409, "CURRICULUM_REVIEW_INCOMPLETE")
        rubrics = problem.get("rubrics", [])
        if any(not str(r.get("student_description", "")).strip() for r in rubrics):
            raise IdentityError("배포 전에 모든 평가 요소의 학생용 문장을 작성해 주세요.", 409, "STUDENT_DESCRIPTION_REQUIRED")
        standards = problem["learning"].get("standards", [])
        for standard in standards:
            rel_id = standard.get("release_id")
            if not rel_id:
                continue
            r_ref = self.db.collection("curriculumReleases").document(rel_id)
            r_snap = r_ref.get(transaction=tx) if tx else r_ref.get()
            r_data = r_snap.to_dict() if r_snap.exists else None
            if not r_data or r_data.get("owner_id") != teacher_id or r_data.get("archived") is True:
                raise IdentityError("보관된 교육과정 자료가 연결되어 있습니다. 문제의 기준을 다시 확인해 주세요.", 409, "CURRICULUM_RELEASE_ARCHIVED")
            if (r_data.get("document") or {}).get("review_status") == "unverified":
                raise IdentityError("검수 상태가 확인되지 않은 교육과정 자료가 연결되어 있습니다. 문제의 기준을 다시 확인해 주세요.", 409, "CURRICULUM_RELEASE_UNVERIFIED")

    def _authorize_teacher_assignment(self, actor, assignment_id, action="read", tx=None):
        uid = self._teacher_uid(actor)
        if not isinstance(assignment_id, str) or not assignment_id:
            raise IdentityError("과제 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        ref = self.db.collection("assignments").document(assignment_id)
        snap = ref.get(transaction=tx) if tx else ref.get()
        assignment = snap.to_dict() if snap.exists else None
        if not assignment or assignment.get("status") == "archived":
            raise IdentityError("과제를 찾을 수 없습니다.", 404, "ASSIGNMENT_NOT_FOUND")
        problem = assignment.get("snapshot", {})
        self.identity.authorize_teacher_class(uid, assignment["class_id"], action=action, subject=problem.get("subject"))
        return assignment, problem

    def _authorize_student_assignment(self, actor, assignment_id, tx=None):
        student_id = self._student(actor)
        if not isinstance(assignment_id, str) or not assignment_id:
            raise IdentityError("과제 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        ref = self.db.collection("assignments").document(assignment_id)
        snap = ref.get(transaction=tx) if tx else ref.get()
        assignment = snap.to_dict() if snap.exists else None
        if not assignment or assignment.get("status") == "draft":
            raise IdentityError("배정된 과제만 열람할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")
        if assignment.get("migration_job_id"):
            from .direct_migration import row
            job = row(self.db.collection("migrationV3Jobs").document(assignment["migration_job_id"]))
            if not assignment.get("migration_reviewed") or not job or job.get("status") != "completed":
                raise IdentityError("선생님의 이관 자료 확인이 필요합니다.", 403, "MIGRATION_REVIEW_REQUIRED")
        if assignment.get("student_id") and assignment["student_id"] != student_id:
            raise IdentityError("배정된 과제만 열람할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")
        self.identity.authorize_student_class(student_id, assignment["class_id"])
        return assignment, assignment.get("snapshot", {})

    # ---------------------------------------------------------------- Problem Bank
    def list_problems(self, actor):
        teacher_id = self._teacher(actor)
        profile = core_store.teacher_doc(self.db, teacher_id).get()
        if not profile.exists or (profile.to_dict() or {}).get("active") is not True:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        rows = []
        for snapshot in self.db.collection("problems").where("author_id", "==", teacher_id).stream():
            problem = snapshot.to_dict() or {}
            if problem.get("status") == "archived":
                continue
            problem.pop("_migration_key", None)
            problem["id"] = snapshot.id
            problem["created_at"] = _iso(problem.get("created_at"))
            problem["updated_at"] = _iso(problem.get("updated_at"))
            rows.append(problem)
        rows.sort(key=lambda item: (item.get("updated_at") or "", item["id"]), reverse=True)
        return rows

    @staticmethod
    def _check_rubrics(rubrics):
        """Validate rubric entries and return them with generated ids."""
        checked = []
        for rubric in rubrics:
            if not isinstance(rubric, dict) or type(rubric.get("max_score")) is not int or not 0 <= rubric["max_score"] <= 1000:
                raise IdentityError("배점은 0~1000의 정수여야 합니다.", 400, "INVALID_REQUEST")
            guide = rubric.get("level_guide", {})
            if (not isinstance(guide, dict) or any(
                    not isinstance(key, str) or not key.isascii() or not key.isdigit()
                    or not 0 <= int(key) <= rubric["max_score"]
                    or not isinstance(value, str) or len(value) > 2000
                    for key, value in guide.items())):
                raise IdentityError("수준별 기준을 확인해 주세요.", 400, "INVALID_REQUEST")
            student_description = _text(rubric.get("student_description", ""), "학생용 기준", 2000, False)
            checked.append({
                "id": uuid.uuid4().hex,
                "label": _text(rubric.get("label"), "평가 요소", 200),
                "max_score": rubric["max_score"],
                "description": _text(rubric.get("description", ""), "평가 내용", 2000, False),
                "level_guide": dict(guide),
                "student_description": student_description,
            })
        if len(str(checked).encode("utf-8")) > 40000:
            raise IdentityError("평가 기준이 너무 깁니다.", 400, "INVALID_REQUEST")
        return checked

    @staticmethod
    def _validate_learning_spec(spec):
        """Validate the optional learning spec; return (clean_sc, standard_ids, review_data)."""
        clean_sc = None
        standard_ids = []
        review_data = None

        if spec is not None:
            allowed_keys = {"standard_ids", "review", "scaffold"}
            if not isinstance(spec, dict) or not set(spec).issubset(allowed_keys) or not {"standard_ids", "review"}.issubset(set(spec)):
                raise IdentityError("성취기준 연결과 문항 점검을 확인해 주세요.", 400, "INVALID_REQUEST")
            standard_ids = spec.get("standard_ids")
            review_data = spec.get("review")
            if (not isinstance(standard_ids, list) or len(standard_ids) > 20
                    or any(not isinstance(i, str) or not re.fullmatch(r'[0-9a-f]{32}', i) for i in standard_ids)
                    or len(set(standard_ids)) != len(standard_ids)
                    or not isinstance(review_data, dict) or set(review_data) != set(REVIEW_KEYS)
                    or any(type(v) is not bool for v in review_data.values())):
                raise IdentityError("성취기준 선택과 점검 항목을 확인해 주세요.", 400, "INVALID_REQUEST")

            raw_sc = spec.get("scaffold")
            if raw_sc is not None:
                if not isinstance(raw_sc, dict):
                    raise IdentityError("글쓰기 비계 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
                allowed_sc_keys = {"keywords", "graphic_organizer", "sentence_starters", "approved", "teacher_memo"}
                if not set(raw_sc).issubset(allowed_sc_keys):
                    raise IdentityError("글쓰기 비계 항목을 확인해 주세요.", 400, "INVALID_REQUEST")
                keywords = raw_sc.get("keywords", [])
                if not isinstance(keywords, list) or any(not isinstance(w, str) for w in keywords):
                    raise IdentityError("핵심 낱말 목록을 확인해 주세요.", 400, "INVALID_REQUEST")
                graphic = raw_sc.get("graphic_organizer", "")
                if not isinstance(graphic, str):
                    raise IdentityError("생각 정리 틀을 확인해 주세요.", 400, "INVALID_REQUEST")
                starters = raw_sc.get("sentence_starters", [])
                if not isinstance(starters, list) or any(not isinstance(s, str) for s in starters):
                    raise IdentityError("문장 시작 도우미 목록을 확인해 주세요.", 400, "INVALID_REQUEST")
                if "approved" in raw_sc:
                    if type(raw_sc["approved"]) is not bool:
                        raise IdentityError("비계 승인 여부를 확인해 주세요.", 400, "INVALID_REQUEST")
                    approved_val = raw_sc["approved"]
                else:
                    approved_val = False
                clean_sc = {
                    "keywords": [w.strip() for w in keywords if w.strip()],
                    "graphic_organizer": graphic.strip(),
                    "sentence_starters": [s.strip() for s in starters if s.strip()],
                    "approved": approved_val,
                }
                if "teacher_memo" in raw_sc:
                    if not isinstance(raw_sc["teacher_memo"], str):
                        raise IdentityError("교사용 비계 메모를 확인해 주세요.", 400, "INVALID_REQUEST")
                    clean_sc["teacher_memo"] = raw_sc["teacher_memo"]
        return clean_sc, standard_ids, review_data

    def save_problem(self, actor, payload, *, validate_only=False):
        teacher_id = self._teacher(actor)
        profile = core_store.teacher_doc(self.db, teacher_id).get()
        if not profile.exists or (profile.to_dict() or {}).get("active") is not True:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        migration_key = payload.get("_migration_key")
        if migration_key is not None:
            if not isinstance(migration_key, str) or not re.fullmatch(r"[0-9a-f]{64}", migration_key):
                raise IdentityError("이관 중복 방지 키를 확인해 주세요.", 400, "INVALID_REQUEST")
            existing = self.db.collection("problems").where("_migration_key", "==", migration_key).limit(1).stream()
            for snapshot in existing:
                document = snapshot.to_dict() or {}
                if document.get("author_id") != teacher_id:
                    continue
                document["id"] = snapshot.id
                return document
        problem = payload.get("problem", {})
        rubrics = payload.get("rubrics", [])
        if not isinstance(problem, dict) or not isinstance(rubrics, list) or len(rubrics) > 30:
            raise IdentityError("문제와 평가 기준을 확인해 주세요.", 400, "INVALID_REQUEST")

        clean = {
            key: _text(problem.get(key, ""), key, 20000 if key in {"body", "model_answer", "hint"} else 200,
                       key in {"title", "subject", "body"})
            for key in ("title", "subject", "body", "grade", "unit", "model_answer", "hint")
        }
        mode = problem.get("evaluation_mode", "score")
        if not isinstance(mode, str) or mode not in {"score", "level", "feedback"}:
            raise IdentityError("평가 방식을 확인해 주세요.", 400, "INVALID_REQUEST")
        char_limit = problem.get("char_limit")
        if char_limit is not None and (type(char_limit) is not int or not 1 <= char_limit <= 50000):
            raise IdentityError("글자 수 제한은 1~50000 또는 제한 없음으로 설정해 주세요.",
                                400, "INVALID_REQUEST")
        show_hint = problem.get("show_hint", True)
        if type(show_hint) is not bool:
            raise IdentityError("힌트 공개 설정을 확인해 주세요.", 400, "INVALID_REQUEST")
        teacher_memo = _text(problem.get("teacher_memo", ""), "교사용 메모", 10000, False)

        checked = self._check_rubrics(rubrics)

        spec = payload.get("learning")
        if spec is None and any(r.get("student_description") for r in checked):
            raise IdentityError("성취기준 연결과 문항 점검을 확인해 주세요.", 400, "INVALID_REQUEST")

        clean_sc, standard_ids, review_data = self._validate_learning_spec(spec)

        previous_id = problem.get("id")
        old_ref = None
        version = 1
        if previous_id:
            if not isinstance(previous_id, str) or not previous_id or len(previous_id) > 128:
                raise IdentityError("문제 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
            old_ref = self.db.collection("problems").document(previous_id)

        question_type = problem.get("question_type", "essay") or "essay"
        if question_type not in QUESTION_TYPES:
            raise IdentityError(f"지원하지 않는 문항 유형입니다: {question_type}", 400, "INVALID_REQUEST")
        q_config = problem.get("question_config", {})
        if question_type != "essay":
            try:
                q_config = validate_question_config(question_type, q_config, clean["body"])
            except QuestionValidationError as e:
                raise IdentityError(str(e), 400, "INVALID_REQUEST")
            if not checked:
                checked = [{
                    "id": uuid.uuid4().hex,
                    "label": "문항 배점",
                    "max_score": q_config.get("max_score", q_config.get("points", 10)),
                    "description": "문항 유형별 자동 채점 배점",
                    "level_guide": {},
                    "student_description": "문항 배점",
                }]

        new_id = migration_key[:32] if migration_key else uuid.uuid4().hex
        new_ref = self.db.collection("problems").document(new_id)
        audit_ref = core_store.audit_log_doc(self.db, uuid.uuid4().hex)
        now = datetime.now(timezone.utc)
        document = {
            **clean, "evaluation_mode": mode, "show_hint": show_hint,
            "teacher_memo": teacher_memo, "char_limit": char_limit,
            "author_id": teacher_id, "version": version, "status": "draft",
            "rubrics": checked, "created_at": now, "updated_at": now,
            "question_type": question_type,
            "question_config": q_config,
            "response_schema_version": 1,
        }
        if migration_key is not None:
            document["_migration_key"] = migration_key
        if validate_only:
            if previous_id or spec is not None:
                raise IdentityError("검사 전용 경로에서는 새 이관 문항만 확인할 수 있습니다.", 400, "INVALID_REQUEST")
            return {**document, "id": new_id}
        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            old = None
            if old_ref is not None:
                snapshot = old_ref.get(transaction=tx)
                old = snapshot.to_dict() if snapshot.exists else None
                if not old or old.get("author_id") != teacher_id or old.get("status") == "archived":
                    raise IdentityError("작성한 문제만 수정할 수 있습니다.", 403, "PROBLEM_ACCESS_DENIED")
                if "learning" in old and payload.get("learning") is None:
                    raise IdentityError("교육과정·학생용 기준 화면을 다시 불러온 뒤 수정해 주세요.", 409, "CURRICULUM_SPEC_REQUIRED")
                document["version"] = old.get("version", 1) + 1
                document["created_at"] = old.get("created_at", now)

            if spec is not None:
                standards_list = []
                for sid in standard_ids:
                    s_snap = self.db.collection("curriculumStandards").document(sid).get(transaction=tx)
                    s_data = s_snap.to_dict() if s_snap.exists else None
                    if not s_data or s_data.get("owner_id") != teacher_id or s_data.get("archived") is True:
                        raise IdentityError("본인이 검수한 교육과정 기준을 선택해 주세요.", 403, "CURRICULUM_ACCESS_DENIED")
                    if s_data.get("subject") != clean["subject"]:
                        raise IdentityError("문제 교과와 성취기준 교과가 다릅니다.", 400, "SUBJECT_MISMATCH")
                    r_snap = self.db.collection("curriculumReleases").document(s_data["release_id"]).get(transaction=tx)
                    r_data = r_snap.to_dict() if r_snap.exists else None
                    if not r_data or r_data.get("owner_id") != teacher_id or r_data.get("archived") is True:
                        raise IdentityError("본인이 검수한 교육과정 기준을 선택해 주세요.", 403, "CURRICULUM_ACCESS_DENIED")
                    if (r_data.get("document") or {}).get("review_status") == "unverified":
                        raise IdentityError("검수 상태가 확인되지 않은 교육과정 기준은 문제와 성취기준 분석에 연결할 수 없습니다. 원문과 검수 기록을 먼저 확인해 주세요.", 409, "CURRICULUM_STANDARD_UNVERIFIED")
                    standards_list.append({
                        "id": sid,
                        "release_id": s_data["release_id"],
                        "code": s_data.get("code", ""),
                        "body": s_data.get("body", ""),
                        "subject": s_data.get("subject", ""),
                        "grade_band": s_data.get("grade_band", ""),
                        "content_area": s_data.get("content_area", ""),
                        "source_location": s_data.get("source_location", ""),
                        "release": r_data.get("document", {}),
                    })
                learning_doc = {
                    "version": 1,
                    "standards": standards_list,
                    "review": review_data,
                }
                if clean_sc is not None:
                    learning_doc["scaffold"] = clean_sc
                document["learning"] = learning_doc

            if old_ref is not None:
                tx.update(old_ref, {"status": "archived", "updated_at": now,
                                    "superseded_by": new_id})
            tx.create(new_ref, document)
            tx.create(audit_ref, {
                "actor_id": teacher_id, "action": "save_problem", "target_type": "problem",
                "target_id": new_id, "details": {"previous_id": previous_id or ""},
                "created_at": now,
            })

        persist(transaction)
        result = {**document, "id": new_id}
        result["created_at"] = _iso(result["created_at"])
        result["updated_at"] = _iso(result["updated_at"])
        return result

    # ---------------------------------------------------------------- Assignments
    def create_assignment(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        problem_id = _text(payload.get("problem_id"), "문제 ID", 128)
        class_id = _text(payload.get("class_id"), "학급 ID", 128)
        starts_at = _date(payload.get("starts_at"), "시작 시간")
        due_at = _date(payload.get("due_at"), "마감 시간")
        if starts_at and due_at and starts_at >= due_at:
            raise IdentityError("마감은 시작 시간 이후여야 합니다.", 400, "INVALID_REQUEST")

        student_id = payload.get("student_id") or None
        if student_id is not None:
            student_id = _text(student_id, "학생 ID", 128)

        p_snap = self.db.collection("problems").document(problem_id).get()
        problem = p_snap.to_dict() if p_snap.exists else None
        if not problem or problem.get("status") == "archived":
            raise IdentityError("문제를 찾을 수 없습니다.", 404, "NOT_FOUND")
        if problem.get("author_id") != teacher_id:
            raise IdentityError("작성한 문제만 배포할 수 있습니다.", 403, "PROBLEM_ACCESS_DENIED")
        if not problem.get("rubrics") and problem.get("question_type", "essay") == "essay":
            raise IdentityError("배포 전 평가 기준을 설정해 주세요.", 400, "INVALID_REQUEST")

        self.identity.authorize_teacher_class(uid, class_id, action="assign", subject=problem.get("subject"))

        migration_key = payload.get("_migration_key")
        if migration_key is not None:
            if not isinstance(migration_key, str) or not re.fullmatch(r"[0-9a-f]{64}", migration_key):
                raise IdentityError("이관 중복 방지 키를 확인해 주세요.", 400, "INVALID_REQUEST")
            existing = self.db.collection("assignments").where("_migration_key", "==", migration_key).limit(1).stream()
            for snapshot in existing:
                document = snapshot.to_dict() or {}
                if (document.get("author_id") != teacher_id or document.get("class_id") != class_id
                        or document.get("problem_id") != problem_id
                        or document.get("student_id") != student_id
                        or document.get("allow_late") is not (payload.get("allow_late") is True)):
                    raise IdentityError("기존 이관 과제와 현재 요청이 달라졌습니다.", 409, "MIGRATION_CONFLICT")
                return {"id": snapshot.id, "problem_id": problem_id, "class_id": class_id,
                        "student_id": document.get("student_id"), "starts_at": document.get("starts_at"),
                        "due_at": document.get("due_at"), "status": document.get("status", "draft")}

        if student_id:
            m_snap = core_store.class_membership_doc(self.db, class_id + "__" + student_id).get()
            if not m_snap.exists or (m_snap.to_dict() or {}).get("active") is not True:
                raise IdentityError("학급에 소속된 학생을 선택해 주세요.", 400, "INVALID_REQUEST")

        is_draft = payload.get("draft") is True
        if not is_draft:
            self._require_learning_review(problem, teacher_id)

        snapshot = copy.deepcopy(problem)
        snapshot["id"] = problem_id
        snapshot["created_at"] = _iso(snapshot.get("created_at"))
        snapshot["updated_at"] = _iso(snapshot.get("updated_at"))
        assignment_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        status = "draft" if is_draft else "published"

        doc = {
            "id": assignment_id,
            "problem_id": problem_id,
            "class_id": class_id,
            "student_id": student_id,
            "author_id": teacher_id,
            "starts_at": starts_at,
            "due_at": due_at,
            "allow_late": bool(payload.get("allow_late", False)),
            "status": status,
            "snapshot": snapshot,
            "created_at": now,
            "updated_at": now,
        }
        if migration_key is not None:
            doc["_migration_key"] = migration_key

        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            tx.set(self.db.collection("assignments").document(assignment_id), doc)
            tx.create(core_store.audit_log_doc(self.db, uuid.uuid4().hex), {
                "actor_id": teacher_id, "action": "assignment_create", "target_type": "assignment",
                "target_id": assignment_id, "details": {"class_id": class_id, "problem_id": problem_id},
                "created_at": now,
            })

        persist(transaction)
        if status == "published" and self._notification_provider:
            try:
                self._notification_provider().notify_class_event(
                    "assignment", class_id, assignment_id,
                    student_ids=[student_id] if student_id else None,
                    due_at=due_at, entity_type="assignment", entity_id=assignment_id)
            except Exception:
                pass
        return {
            "id": assignment_id,
            "problem_id": problem_id,
            "class_id": class_id,
            "student_id": student_id,
            "starts_at": starts_at,
            "due_at": due_at,
            "status": status,
        }

    def _load_bundle_problems(self, teacher_id, uid, class_id, problem_ids, is_draft):
        """Load and authorize each problem for a bundle; return [(id, problem)]."""
        problems = []
        for pid in problem_ids:
            if not isinstance(pid, str) or not pid:
                raise IdentityError("문제 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
            p_snap = self.db.collection("problems").document(pid).get()
            p = p_snap.to_dict() if p_snap.exists else None
            if not p or p.get("status") == "archived":
                raise IdentityError("문제를 찾을 수 없습니다.", 404, "NOT_FOUND")
            if p.get("author_id") != teacher_id or (not p.get("rubrics") and p.get("question_type", "essay") == "essay"):
                raise IdentityError("작성한 문제와 평가 기준을 확인해 주세요.", 403, "PROBLEM_ACCESS_DENIED")
            self.identity.authorize_teacher_class(uid, class_id, action="assign", subject=p.get("subject"))
            p["id"] = pid
            if not is_draft:
                self._require_learning_review(p, teacher_id)
            problems.append((pid, p))
        return problems

    @staticmethod
    def _build_bundle_assignment_docs(problems, bundle_id, class_id, student_id, teacher_id,
                                      starts_at, due_at, payload, status, now):
        """Build one assignment document per problem; return (docs, ids)."""
        assignment_docs = []
        assignment_ids = []
        for pos, (pid, p) in enumerate(problems):
            aid = uuid.uuid4().hex
            assignment_ids.append(aid)
            snap = copy.deepcopy(p)
            snap["id"] = pid
            snap["created_at"] = _iso(snap.get("created_at"))
            snap["updated_at"] = _iso(snap.get("updated_at"))
            assignment_docs.append({
                "id": aid,
                "bundle_id": bundle_id,
                "bundle_index": pos,
                "problem_id": pid,
                "class_id": class_id,
                "student_id": student_id,
                "author_id": teacher_id,
                "starts_at": starts_at,
                "due_at": due_at,
                "allow_late": bool(payload.get("allow_late", False)),
                "status": status,
                "snapshot": snap,
                "created_at": now,
                "updated_at": now,
            })
        return assignment_docs, assignment_ids

    def create_bundle(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)

        problem_ids = payload.get("problem_ids", [])
        if not isinstance(problem_ids, list) or not (1 <= len(problem_ids) <= 30) or len(set(problem_ids)) != len(problem_ids):
            raise IdentityError("1~30개의 서로 다른 문제를 선택해 주세요.", 400, "INVALID_REQUEST")

        title = _text(payload.get("title"), "과제 제목", 200)
        class_id = _text(payload.get("class_id"), "학급 ID", 128)
        starts_at = _date(payload.get("starts_at"), "시작 시간")
        due_at = _date(payload.get("due_at"), "마감 시간")
        if starts_at and due_at and starts_at >= due_at:
            raise IdentityError("마감은 시작 시간 이후여야 합니다.", 400, "INVALID_REQUEST")

        student_id = payload.get("student_id") or None
        if student_id is not None:
            student_id = _text(student_id, "학생 ID", 128)
            m_snap = core_store.class_membership_doc(self.db, f"{class_id}__{student_id}").get()
            if not m_snap.exists or (m_snap.to_dict() or {}).get("active") is not True:
                raise IdentityError("담당 학급의 학생만 배정할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")

        is_draft = payload.get("draft") is True
        problems = self._load_bundle_problems(teacher_id, uid, class_id, problem_ids, is_draft)

        # A16: a marketplace copy stores its progress after the bundle is
        # created. If the process dies in that window a retry would otherwise
        # create a second bundle, so the bundle accepts the same deterministic
        # idempotency key as a single assignment.
        migration_key = payload.get("_migration_key")
        if migration_key is not None:
            if not isinstance(migration_key, str) or not re.fullmatch(r"[0-9a-f]{64}", migration_key):
                raise IdentityError("이관 중복 방지 키를 확인해 주세요.", 400, "INVALID_REQUEST")
            existing = self.db.collection("assignmentBundles").where(
                "_migration_key", "==", migration_key).limit(1).stream()
            for snapshot in existing:
                document = snapshot.to_dict() or {}
                if (document.get("author_id") != teacher_id
                        or document.get("class_id") != class_id
                        or document.get("student_id") != student_id
                        or sorted(document.get("problem_ids") or []) != sorted(problem_ids)
                        or document.get("allow_late") is not (payload.get("allow_late") is True)):
                    raise IdentityError("기존 이관 묶음과 현재 요청이 달라졌습니다.", 409,
                                        "MIGRATION_CONFLICT")
                return {"id": snapshot.id,
                        "assignment_ids": list(document.get("assignment_ids") or []),
                        "class_id": class_id, "student_id": student_id,
                        "starts_at": document.get("starts_at"), "due_at": document.get("due_at"),
                        "status": document.get("status", "draft")}

        bundle_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        status = "draft" if is_draft else "published"

        bundle_doc = {
            "id": bundle_id,
            "title": title,
            "class_id": class_id,
            "author_id": teacher_id,
            "student_id": student_id,
            "problem_ids": list(problem_ids),
            "starts_at": starts_at,
            "due_at": due_at,
            "allow_late": bool(payload.get("allow_late", False)),
            "status": status,
            "created_at": now,
            "updated_at": now,
        }
        if migration_key is not None:
            bundle_doc["_migration_key"] = migration_key

        assignment_docs, assignment_ids = self._build_bundle_assignment_docs(
            problems, bundle_id, class_id, student_id, teacher_id,
            starts_at, due_at, payload, status, now)

        # Stored on the bundle so an idempotent retry can return the same ids.
        bundle_doc["assignment_ids"] = list(assignment_ids)

        tx = self.db.transaction()
        @self.identity._transactional
        def persist(t):
            t.set(self.db.collection("assignmentBundles").document(bundle_id), bundle_doc)
            for adoc in assignment_docs:
                t.set(self.db.collection("assignments").document(adoc["id"]), adoc)
            audit_id = uuid.uuid4().hex
            t.set(core_store.audit_log_doc(self.db, audit_id), {
                "actor_id": teacher_id,
                "action": "create_bundle",
                "target_type": "bundle",
                "target_id": bundle_id,
                "details": {"class_id": class_id, "assignment_ids": assignment_ids, "problem_count": len(problems)},
                "created_at": now,
            })

        persist(tx)
        if status == "published" and self._notification_provider:
            try:
                self._notification_provider().notify_class_event(
                    "assignment", class_id, bundle_id,
                    student_ids=[student_id] if student_id else None,
                    due_at=due_at, entity_type="assignment",
                    entity_id=assignment_ids[0] if assignment_ids else None)
            except Exception:
                pass
        return {"id": bundle_id, "assignment_ids": assignment_ids}

    def list_assignments(self, actor):
        role = actor.get("role") if isinstance(actor, dict) else None
        now = datetime.now(timezone.utc)
        result = []

        if role == "teacher":
            teacher_id = self._teacher(actor)
            uid = self._teacher_uid(actor)
            # Find classes owned or granted
            class_map = {}
            for snap in core_store.class_collection(self.db).where("owner_id", "==", teacher_id).stream():
                cd = snap.to_dict() or {}
                if cd.get("active") is True:
                    class_map[snap.id] = cd
            for snap in self.db.collection("classTeacherGrants").where("teacher_id", "==", teacher_id).where("revoked", "==", False).stream():
                gd = snap.to_dict() or {}
                if not grant_is_active(gd):
                    continue
                cid = gd.get("class_id")
                if cid and cid not in class_map:
                    try:
                        c_dict = self.identity.authorize_teacher_class(uid, cid, action="read")
                        class_map[cid] = c_dict
                    except IdentityError:
                        pass

            for cid, c_data in class_map.items():
                for a_snap in self.db.collection("assignments").where("class_id", "==", cid).stream():
                    a = a_snap.to_dict() or {}
                    if a.get("status") == "archived":
                        continue
                    subj = a.get("snapshot", {}).get("subject")
                    try:
                        self.identity.authorize_teacher_class(uid, cid, action="read", subject=subj)
                    except IdentityError:
                        continue
                    item = {
                        "id": a_snap.id,
                        "problem_id": a.get("problem_id", ""),
                        "class_id": cid,
                        "student_id": a.get("student_id"),
                        "starts_at": a.get("starts_at"),
                        "due_at": a.get("due_at"),
                        "allow_late": a.get("allow_late", False),
                        "status": a.get("status", "draft"),
                        "state": _compute_state(a, now),
                        "problem_title": a.get("snapshot", {}).get("title", ""),
                        "class_name": c_data.get("name", ""),
                        "grade": c_data.get("grade", ""),
                        "section": c_data.get("section", ""),
                        "created_at": _iso(a.get("created_at")),
                        "updated_at": _iso(a.get("updated_at")),
                    }
                    result.append(item)

        elif role == "student":
            student_id = self._student(actor)
            class_map = {}
            for member_snap in core_store.class_membership_collection(self.db).where("student_id", "==", student_id).stream():
                md = member_snap.to_dict() or {}
                if md.get("active") is not True:
                    continue
                cid = md.get("class_id")
                if not cid or cid in class_map:
                    continue
                c_snap = core_store.class_doc(self.db, cid).get()
                cd = c_snap.to_dict() if c_snap.exists else None
                if cd and cd.get("active") is True:
                    class_map[cid] = cd

            for cid, c_data in class_map.items():
                for a_snap in self.db.collection("assignments").where("class_id", "==", cid).stream():
                    a = a_snap.to_dict() or {}
                    if a.get("migration_job_id") and not a.get("migration_reviewed"):
                        continue
                    if a.get("status") in {"draft", "archived"}:
                        continue
                    if a.get("student_id") and a["student_id"] != student_id:
                        continue
                    ans_snap = self.db.collection("answers").document(
                        f"{a_snap.id}__{student_id}").get()
                    answer = ans_snap.to_dict() if ans_snap.exists else None
                    item = {
                        "id": a_snap.id,
                        "problem_id": a.get("problem_id", ""),
                        "class_id": cid,
                        "student_id": a.get("student_id"),
                        "starts_at": a.get("starts_at"),
                        "due_at": a.get("due_at"),
                        "allow_late": a.get("allow_late", False),
                        "status": a.get("status", "published"),
                        "state": _compute_state(a, now),
                        "submission_status": (answer or {}).get("submission_status"),
                        "grading_status": (answer or {}).get("grading_status"),
                        "problem_title": a.get("snapshot", {}).get("title", ""),
                        "class_name": c_data.get("name", ""),
                        "grade": c_data.get("grade", ""),
                        "section": c_data.get("section", ""),
                        "created_at": _iso(a.get("created_at")),
                        "updated_at": _iso(a.get("updated_at")),
                    }
                    result.append(item)
        else:
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        result.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
        return result

    def _student_bundle_navigation(self, assignment, assignment_id, student_id):
        bundle_id = assignment.get("bundle_id")
        if not bundle_id:
            return [{"assignment_id": assignment_id, "position": 0}]

        navigation = [{"assignment_id": assignment_id,
                       "position": int(assignment.get("bundle_index") or 0)}]
        for snap in self.db.collection("assignments").where("bundle_id", "==", bundle_id).stream():
            if snap.id == assignment_id:
                continue
            item = snap.to_dict() or {}
            if item.get("status") in {"draft", "archived"}:
                continue
            if item.get("student_id") and item["student_id"] != student_id:
                continue
            if item.get("migration_job_id") and not item.get("migration_reviewed"):
                continue
            navigation.append({"assignment_id": snap.id,
                               "position": int(item.get("bundle_index") or 0)})
        navigation.sort(key=lambda item: (item["position"], item["assignment_id"]))
        return navigation

    def get_assignment_detail(self, actor, assignment_id):
        assignment, raw_problem = self._authorize_student_assignment(actor, assignment_id)
        student_id = actor["id"]
        problem = student_problem(raw_problem, student_id=student_id, assignment_id=assignment_id,
                                  matching_id_secret=(self.matching_id_secret()
                                                      if raw_problem.get("question_type") == "matching" else None))

        ans_snap = self.db.collection("answers").document(f"{assignment_id}__{student_id}").get()
        answer = ans_snap.to_dict() if ans_snap.exists else None

        version = None
        result = None
        if answer:
            v_snaps = list(self.db.collection("answerVersions")
                           .where("answer_id", "==", answer["id"])
                           .where("version", "==", answer.get("current_version", 1))
                           .stream())
            if v_snaps:
                version = v_snaps[0].to_dict()
                g_list = [g.to_dict() for g in self.db.collection("gradingResults")
                          .where("answer_version_id", "==", version["id"]).stream()]
                if g_list:
                    g_list.sort(key=lambda x: (str(x.get("created_at") or ""), x.get("migration_order", 0)), reverse=True)
                    latest_g = g_list[0]
                    if latest_g.get("confirmed") is True and latest_g.get("public") is True:
                        result = {
                            "id": latest_g["id"],
                            "scores": latest_g.get("scores", {}),
                            "feedback": latest_g.get("feedback", ""),
                            "level": latest_g.get("level"),
                            "total_score": latest_g.get("total_score"),
                            "created_at": _iso(latest_g.get("created_at")),
                        }

        a_clean = {
            "id": assignment["id"],
            "problem_id": assignment.get("problem_id", ""),
            "migration_origin": assignment.get("migration_origin"),
            "migration_imported_at": assignment.get("migration_imported_at"),
            "class_id": assignment.get("class_id", ""),
            "student_id": assignment.get("student_id"),
            "starts_at": assignment.get("starts_at"),
            "due_at": assignment.get("due_at"),
            "allow_late": assignment.get("allow_late", False),
            "status": assignment.get("status", "published"),
            "state": _compute_state(assignment),
            "created_at": _iso(assignment.get("created_at")),
            "updated_at": _iso(assignment.get("updated_at")),
        }
        ex_snap = self.db.collection("assignmentExceptions").document(f"{assignment_id}__{student_id}").get()
        if ex_snap.exists:
            ex = ex_snap.to_dict() or {}
            if ex.get("due_at"):
                a_clean["original_due_at"] = a_clean["due_at"]
                a_clean["due_at"] = _iso(ex["due_at"])
                a_clean["has_extension"] = True
            if ex.get("allow_resubmission"):
                a_clean["allow_resubmission"] = True
            a_clean["exception"] = {
                "due_at": _iso(ex.get("due_at")),
                "allow_resubmission": bool(ex.get("allow_resubmission")),
            }
        a_clean["deadline_extended"] = False
        if ex_snap.exists and ex.get("due_at"):
            due_at = ex["due_at"]
            due_dt = datetime.fromisoformat(due_at) if isinstance(due_at, str) else due_at
            if due_dt.tzinfo is None:
                due_dt = due_dt.replace(tzinfo=timezone.utc)
            a_clean["deadline_extended"] = due_dt > datetime.now(timezone.utc)
        if answer:
            answer["created_at"] = _iso(answer.get("created_at"))
            answer["updated_at"] = _iso(answer.get("updated_at"))
            answer["submitted_at"] = _iso(answer.get("submitted_at"))
        if version:
            version["saved_at"] = _iso(version.get("saved_at"))
            version["submitted_at"] = _iso(version.get("submitted_at"))
            if raw_problem.get("question_type") == "matching":
                v_struct = version.get("structured_answer")
                if isinstance(v_struct, dict) and "pairs" in v_struct:
                    version = copy.deepcopy(version)
                    version["structured_answer"]["pairs"] = project_matching_pairs_for_student(
                        v_struct.get("pairs"),
                        raw_problem.get("question_config") or {},
                        student_id=student_id,
                        assignment_id=assignment_id,
                        problem_id=str(raw_problem.get("id", "")),
                        id_secret=self.matching_id_secret(),
                    )

        return {
            "assignment": a_clean,
            "problem": problem,
            "answer": answer,
            "version": version,
            "result": result,
            "navigation": self._student_bundle_navigation(assignment, assignment_id, student_id),
        }

    def submissions(self, actor, assignment_id):
        assignment, problem = self._authorize_teacher_assignment(actor, assignment_id, action="read")
        class_id = assignment["class_id"]

        students = []
        for m_snap in core_store.class_membership_collection(self.db).where("class_id", "==", class_id).where("active", "==", True).stream():
            m = m_snap.to_dict() or {}
            sid = m.get("student_id")
            if not sid:
                continue
            if assignment.get("student_id") and assignment["student_id"] != sid:
                continue

            st_snap = self.db.collection("students").document(sid).get()
            st_data = st_snap.to_dict() if st_snap.exists else {}

            ans_snap = self.db.collection("answers").document(f"{assignment_id}__{sid}").get()
            answer = ans_snap.to_dict() if ans_snap.exists else None

            item = {
                "student_id": sid,
                "name": st_data.get("name", "학생"),
                "number": m.get("number", ""),
                "id": answer.get("id") if answer else None,
                "assignment_id": assignment_id,
                "current_version": answer.get("current_version") if answer else 0,
                "submission_status": answer.get("submission_status") if answer else None,
                "grading_status": answer.get("grading_status") if answer else None,
                "submitted_at": _iso(answer.get("submitted_at")) if answer else None,
                "offline_submitted_at": answer.get("offline_submitted_at") if answer else None,
                "offline_arrived_late": bool(answer.get("offline_arrived_late")) if answer else False,
                "version": None,
                "grade": None,
            }

            if answer:
                v_snaps = list(self.db.collection("answerVersions")
                               .where("answer_id", "==", answer["id"])
                               .where("version", "==", answer.get("current_version", 1))
                               .stream())
                if v_snaps:
                    ver = v_snaps[0].to_dict()
                    item["version"] = {
                        "id": ver["id"],
                        "version": ver.get("version"),
                        "body": ver.get("body", ""),
                        "structured_answer": ver.get("structured_answer", {}),
                        "saved_at": _iso(ver.get("saved_at")),
                        "submitted_at": _iso(ver.get("submitted_at")),
                        "input_mode": ver.get("input_mode", "student_web"),
                        "recorder_id": ver.get("recorder_id"),
                        "transcribed_at": _iso(ver.get("transcribed_at")),
                    }
                    g_list = [g.to_dict() for g in self.db.collection("gradingResults")
                              .where("answer_version_id", "==", ver["id"]).stream()]
                    if g_list:
                        g_list.sort(key=lambda x: (str(x.get("created_at") or ""), x.get("migration_order", 0)), reverse=True)
                        g = g_list[0]
                        item["grade"] = {
                            "id": g["id"],
                            "confirmed": g.get("confirmed", False),
                            "scores": g.get("scores", {}),
                            "feedback": g.get("feedback", ""),
                            "level": g.get("level"),
                            "total_score": g.get("total_score"),
                            "public": g.get("public", False),
                            "auto_graded": g.get("auto_graded", False),
                            "grading_details": g.get("grading_details", {}),
                            "created_at": _iso(g.get("created_at")),
                        }

            students.append(item)

        students.sort(key=lambda s: (int(s["number"]) if str(s["number"]).isdigit() else 9999, s["name"]))

        a_clean = {
            "id": assignment["id"],
            "problem_id": assignment.get("problem_id", ""),
            "migration_origin": assignment.get("migration_origin"),
            "migration_imported_at": assignment.get("migration_imported_at"),
            "class_id": assignment.get("class_id", ""),
            "student_id": assignment.get("student_id"),
            "starts_at": assignment.get("starts_at"),
            "due_at": assignment.get("due_at"),
            "allow_late": assignment.get("allow_late", False),
            "status": assignment.get("status", "published"),
            "state": _compute_state(assignment),
            "created_at": _iso(assignment.get("created_at")),
            "updated_at": _iso(assignment.get("updated_at")),
        }
        p_clean = copy.deepcopy(problem)
        p_clean["created_at"] = _iso(p_clean.get("created_at"))
        p_clean["updated_at"] = _iso(p_clean.get("updated_at"))
        return {"assignment": a_clean, "problem": p_clean, "students": students}

    def _prepare_answer_body(self, payload, problem, student_id, assignment_id):
        """Validate and normalize the answer body; return (body, structured_answer, q_type, q_config, submit)."""
        body = _text(payload.get("body", ""), "답안", 50000, required=False)
        structured_answer = payload.get("structured_answer")
        if structured_answer is not None and not isinstance(structured_answer, dict):
            raise IdentityError("구조화 답안 형식이 올바르지 않습니다.", 400, "INVALID_REQUEST")

        q_type = problem.get("question_type", "essay") or "essay"
        q_config = problem.get("question_config") or {}

        if q_type == "matching" and isinstance(structured_answer, dict):
            structured_answer = copy.deepcopy(structured_answer)
            try:
                structured_answer["pairs"] = canonicalize_matching_pairs(
                    structured_answer.get("pairs"),
                    q_config,
                    student_id=student_id,
                    assignment_id=assignment_id,
                    problem_id=str(problem.get("id", "")),
                    id_secret=self.matching_id_secret(),
                )
            except QuestionValidationError as e:
                raise IdentityError(str(e), 400, "INVALID_REQUEST")

        if not body and structured_answer and q_type != "essay":
            body = format_answer_body(q_type, q_config, structured_answer,
                                      matching_id_secret=(self.matching_id_secret() if q_type == "matching" else None))

        submit = payload.get("submit") is True
        if submit and not body.strip() and not structured_answer:
            raise IdentityError("답안을 작성해 주세요.", 400, "INVALID_REQUEST")
        if problem.get("char_limit") and len(body) > problem["char_limit"]:
            raise IdentityError("문제에 설정된 글자 수 제한을 초과했습니다.", 400, "INVALID_REQUEST")
        return body, structured_answer, q_type, q_config, submit

    def save_answer(self, actor, payload, *, offline=None):
        student_id = self._student(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 128)
        assignment, problem = self._authorize_student_assignment(actor, assignment_id)

        if assignment.get("migration_job_id"):
            raise IdentityError("과거 이관 기록은 읽기 전용입니다. 새 과제로 재배정해 주세요.", 409, "MIGRATION_HISTORY_READ_ONLY")

        body, structured_answer, q_type, q_config, submit = self._prepare_answer_body(
            payload, problem, student_id, assignment_id)

        now, d_dt = self._answer_submit_window(assignment, assignment_id, student_id, offline)

        ans_id = f"{assignment_id}__{student_id}"
        ans_ref = self.db.collection("answers").document(ans_id)
        result_holder = {}

        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            ledger_ref = None
            if offline is not None:
                # Read the idempotency ledger and the device state before any
                # write, matching the offline grading transaction order.
                ledger_ref = self.db.collection("offlineSubmissionOperations").document(
                    f"{offline['device_id']}__{offline['operation_id']}")
                ledger_snap = ledger_ref.get(transaction=tx)
                ledger = ledger_snap.to_dict() if ledger_snap.exists else None
                if ledger:
                    if ledger.get("payload_hash") == offline["payload_hash"]:
                        result_holder["response"] = {
                            "answer_id": ledger.get("answer_id"),
                            "version": ledger.get("version"),
                            "status": "submitted",
                            "receipt": ledger.get("receipt"),
                        }
                        return
                    raise _offline_conflict("같은 제출 ID로 다른 내용이 도착했습니다.", "OFFLINE_CONFLICT")
                device_snap = self.db.collection("offlineDevices").document(offline["device_id"]).get(transaction=tx)
                device = device_snap.to_dict() if device_snap.exists else None
                if not device or device.get("revoked") or device.get("epoch") != offline["epoch"]:
                    raise IdentityError("기기 등록을 갱신해 주세요.", 403, "OFFLINE_DEVICE_REVOKED")

            ans_snap = ans_ref.get(transaction=tx)
            existing = ans_snap.to_dict() if ans_snap.exists else None
            current = existing.get("current_version", 0) if existing else 0

            # Optimistic lock check. Offline devices cannot know the server
            # version, so the device path skips it and checks submission state
            # below instead.
            if offline is None:
                expected = payload.get("expected_version")
                if type(expected) is not int or expected != current:
                    raise IdentityError("다른 창에서 답안이 변경되었습니다. 새로 열어 확인해 주세요.", 409, "CONCURRENT_MODIFICATION")

            # Check if already submitted
            if existing and existing.get("submission_status") in {"submitted", "resubmission_complete"}:
                v_snaps = list(self.db.collection("answerVersions")
                               .where("answer_id", "==", ans_id)
                               .where("version", "==", current)
                               .stream())
                latest_body = v_snaps[0].to_dict().get("body", "") if v_snaps else ""
                latest_struct = v_snaps[0].to_dict().get("structured_answer", {}) if v_snaps else {}
                if submit and latest_body == body and latest_struct == (structured_answer or {}):
                    if offline is None:
                        result_holder["response"] = {
                            "answer_id": ans_id,
                            "version": current,
                            "status": existing["submission_status"],
                            "saved_at": v_snaps[0].to_dict().get("saved_at") if v_snaps else None,
                        }
                        return
                    # A new operation with the same frozen content still needs
                    # its own receipt, but must not create another version.
                    receipt = offline["receipt_builder"](int(now.timestamp() * 1000))
                    tx.create(ledger_ref, {
                        "payload_hash": offline["payload_hash"], "receipt": receipt,
                        "answer_id": ans_id, "version": current, "created_at": now,
                    })
                    result_holder["response"] = {
                        "answer_id": ans_id,
                        "version": current,
                        "status": existing["submission_status"],
                        "saved_at": v_snaps[0].to_dict().get("saved_at") if v_snaps else None,
                        "receipt": receipt,
                    }
                    return
                if offline is not None:
                    raise _offline_conflict("제출된 답안은 수정할 수 없습니다.", "ALREADY_SUBMITTED", current)
                raise IdentityError("제출된 답안은 수정할 수 없습니다.", 409, "ALREADY_SUBMITTED")

            new_ver = current + 1
            now_iso = now.isoformat()
            sub_status = ("resubmission_complete" if existing and existing.get("submitted_at") else "submitted") if submit else "draft"

            vid = uuid.uuid4().hex
            v_doc = {
                "id": vid,
                "answer_id": ans_id,
                "assignment_id": assignment_id,
                "version": new_ver,
                "body": body,
                "structured_answer": structured_answer or {},
                "saved_at": now_iso,
                "submitted_at": now_iso if submit else None,
                "input_mode": "student_offline" if offline is not None else "student_web",
                "recorder_id": student_id,
                "transcribed_at": now_iso,
            }
            tx.set(self.db.collection("answerVersions").document(vid), v_doc)

            a_doc = {
                "id": ans_id,
                "assignment_id": assignment_id,
                "student_id": student_id,
                "current_version": new_ver,
                "submission_status": sub_status,
                "grading_status": "ungraded",
                "submitted_at": now_iso if submit else (existing.get("submitted_at") if existing else None),
                "updated_at": now,
            }
            if not existing:
                a_doc["created_at"] = now
            if offline is not None:
                created_ms = offline.get("created_ms")
                created_dt = (datetime.fromtimestamp(created_ms / 1000, tz=timezone.utc)
                              if created_ms is not None else None)
                a_doc["offline_submitted_at"] = created_dt.isoformat() if created_dt is not None else None
                a_doc["offline_arrived_late"] = bool(created_dt is not None and d_dt is not None and created_dt <= d_dt < now)
            elif existing and ("offline_submitted_at" in existing or "offline_arrived_late" in existing):
                # A later web version replaces the device submission, so its
                # offline markers must not linger on the teacher roster.
                a_doc["offline_submitted_at"] = None
                a_doc["offline_arrived_late"] = False

            if submit:
                if q_type != "essay":
                    auto_res = auto_grade_answer(
                        q_type, q_config, structured_answer or {}, body,
                        student_id=student_id, assignment_id=assignment_id, problem_id=str(problem.get("id", "")),
                        allow_canonical_matching_ids=True,
                        matching_id_secret=(self.matching_id_secret() if q_type == "matching" else None),
                    )
                    gid = uuid.uuid4().hex
                    rubrics = problem.get("rubrics", [])
                    r_scores = {}
                    if rubrics:
                        r_scores = {rubrics[0]["id"]: auto_res.get("score", 0)}
                    g_doc = {
                        "id": gid,
                        "answer_version_id": vid,
                        "answer_id": ans_id,
                        "grader_id": None,
                        "scores": r_scores,
                        "total_score": auto_res.get("score", 0),
                        "feedback": auto_res.get("feedback", ""),
                        "confirmed": False,
                        "public": False,
                        "auto_graded": True,
                        "grading_details": auto_res.get("details", {}),
                        "created_at": now,
                        "updated_at": now,
                    }
                    tx.set(self.db.collection("gradingResults").document(gid), g_doc)
                    a_doc["grading_status"] = "grading"

                tx.create(core_store.audit_log_doc(self.db, uuid.uuid4().hex), {
                    "actor_id": student_id, "action": "submit", "target_type": "answer",
                    "target_id": ans_id, "details": {"version": new_ver}, "created_at": now,
                })

            tx.set(ans_ref, a_doc, merge=True)

            result_holder["vid"] = vid
            response = {
                "answer_id": ans_id,
                "version": new_ver,
                "status": sub_status,
                "saved_at": now_iso,
            }
            if offline is not None:
                receipt = offline["receipt_builder"](int(now.timestamp() * 1000))
                tx.create(ledger_ref, {
                    "payload_hash": offline["payload_hash"], "receipt": receipt,
                    "answer_id": ans_id, "version": new_ver, "created_at": now,
                })
                response["receipt"] = receipt
            result_holder["response"] = response

        persist(transaction)
        self._attach_answer_media(payload, assignment_id, student_id, result_holder)
        return result_holder["response"]

    def _answer_submit_window(self, assignment, assignment_id, student_id, offline):
        """Check status, start time, exception and deadline; return (now, d_dt)."""
        now = datetime.now(timezone.utc)
        judge = offline["effective_at"] if offline is not None else now
        if assignment.get("status") not in {"published", "active", "closed"}:
            raise IdentityError("마감되었거나 비활성 상태인 과제입니다.", 403, "ASSIGNMENT_NOT_ACTIVE")

        starts_at = assignment.get("starts_at")
        if starts_at:
            s_dt = datetime.fromisoformat(starts_at) if isinstance(starts_at, str) else starts_at
            if s_dt.tzinfo is None:
                s_dt = s_dt.replace(tzinfo=timezone.utc)
            if judge < s_dt:
                raise IdentityError("아직 제출 기간이 아닙니다.", 409, "NOT_STARTED")

        ex_snap = self.db.collection("assignmentExceptions").document(f"{assignment_id}__{student_id}").get()
        ex = ex_snap.to_dict() if ex_snap.exists else None

        if assignment.get("status") == "closed":
            if offline is not None:
                # A closed assignment still accepts a device-frozen submission
                # made before its deadline, whether or not a student exception
                # exists. The web path below keeps its original behavior.
                closed_due = ex.get("due_at") if ex and ex.get("due_at") else assignment.get("due_at")
                closed_dt = None
                if closed_due:
                    closed_dt = datetime.fromisoformat(closed_due) if isinstance(closed_due, str) else closed_due
                    if closed_dt.tzinfo is None:
                        closed_dt = closed_dt.replace(tzinfo=timezone.utc)
                if not (closed_dt and judge < closed_dt):
                    raise IdentityError("마감된 과제입니다.", 409, "DEADLINE_EXCEEDED")
            else:
                ex_due_dt = None
                if ex and ex.get("due_at"):
                    ex_due_dt = datetime.fromisoformat(ex["due_at"]) if isinstance(ex["due_at"], str) else ex["due_at"]
                    if ex_due_dt.tzinfo is None:
                        ex_due_dt = ex_due_dt.replace(tzinfo=timezone.utc)
                if not (ex_due_dt and judge < ex_due_dt):
                    raise IdentityError("마감된 과제입니다.", 409, "DEADLINE_EXCEEDED")

        due = ex.get("due_at") if ex and ex.get("due_at") else assignment.get("due_at")
        d_dt = None
        if due:
            d_dt = datetime.fromisoformat(due) if isinstance(due, str) else due
            if d_dt.tzinfo is None:
                d_dt = d_dt.replace(tzinfo=timezone.utc)
            if judge > d_dt and not assignment.get("allow_late") and not (ex and ex.get("allow_resubmission")):
                raise IdentityError("마감된 과제입니다. 선생님께 기한 연장을 요청해 주세요.", 409, "DEADLINE_EXCEEDED")
        return now, d_dt

    def _attach_answer_media(self, payload, assignment_id, student_id, result_holder):
        """Link uploaded media to the saved answer version."""
        media_ids = payload.get("media_ids")
        if isinstance(media_ids, list) and media_ids:
            created_vid = result_holder.get("vid")
            for mid in media_ids:
                m_snap = self.db.collection("answerMedia").document(mid).get()
                if m_snap.exists:
                    m = m_snap.to_dict()
                    if m.get("student_id") == student_id and m.get("assignment_id") == assignment_id:
                        self.db.collection("answerVersionMedia").document(f"{created_vid}__{mid}").set({
                            "version_id": created_vid, "media_id": mid
                        })
                        if not m.get("answer_version_id"):
                            self.db.collection("answerMedia").document(mid).update({"answer_version_id": created_vid})

    def submit_proxy_answer(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 128)
        student_id = _text(payload.get("student_id"), "학생 ID", 128)
        body = _text(payload.get("body", ""), "답안 내용", 50000, required=False)
        input_mode = payload.get("input_mode", "proxy_paper")
        if input_mode not in {"proxy_paper", "proxy_oral"}:
            raise IdentityError("대리 입력 방식은 지필(proxy_paper) 또는 구술(proxy_oral)이어야 합니다.", 400, "INVALID_REQUEST")
        submit = payload.get("submit") is not False

        assignment, problem = self._authorize_teacher_assignment(actor, assignment_id, action="grade")

        m_snap = core_store.class_membership_doc(self.db, f"{assignment['class_id']}__{student_id}").get()
        if not m_snap.exists or (m_snap.to_dict() or {}).get("active") is not True:
            raise IdentityError("학급에 소속된 학생을 선택해 주세요.", 400, "INVALID_REQUEST")

        if problem.get("char_limit") and len(body) > problem["char_limit"]:
            raise IdentityError(f"답안은 {problem['char_limit']}자 이내로 작성해 주세요.", 400, "INVALID_REQUEST")

        ans_id = f"{assignment_id}__{student_id}"
        ans_ref = self.db.collection("answers").document(ans_id)
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        result_holder = {}

        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            ans_snap = ans_ref.get(transaction=tx)
            existing = ans_snap.to_dict() if ans_snap.exists else None
            current = existing.get("current_version", 0) if existing else 0
            new_ver = current + 1
            sub_status = "submitted" if submit else "draft"

            vid = uuid.uuid4().hex
            v_doc = {
                "id": vid,
                "answer_id": ans_id,
                "assignment_id": assignment_id,
                "version": new_ver,
                "body": body,
                "saved_at": now_iso,
                "submitted_at": now_iso if submit else None,
                "input_mode": input_mode,
                "recorder_id": teacher_id,
                "transcribed_at": now_iso,
            }
            tx.set(self.db.collection("answerVersions").document(vid), v_doc)

            a_doc = {
                "id": ans_id,
                "assignment_id": assignment_id,
                "student_id": student_id,
                "current_version": new_ver,
                "submission_status": sub_status,
                "grading_status": "ungraded",
                "submitted_at": now_iso if submit else (existing.get("submitted_at") if existing else None),
                "updated_at": now,
            }
            if not existing:
                a_doc["created_at"] = now
            tx.set(ans_ref, a_doc, merge=True)

            tx.create(core_store.audit_log_doc(self.db, uuid.uuid4().hex), {
                "actor_id": teacher_id, "action": "proxy_answer_submit", "target_type": "answer",
                "target_id": ans_id,
                "details": {"student_id": student_id, "version": new_ver, "input_mode": input_mode, "submit": submit},
                "created_at": now,
            })

            result_holder["vid"] = vid
            result_holder["response"] = {
                "status": "submitted" if submit else "saved",
                "answer_id": ans_id,
                "version": new_ver,
                "input_mode": input_mode,
            }

        persist(transaction)
        media_ids = payload.get("media_ids")
        if isinstance(media_ids, list) and media_ids:
            created_vid = result_holder.get("vid")
            for mid in media_ids:
                m_snap = self.db.collection("answerMedia").document(mid).get()
                if m_snap.exists:
                    m = m_snap.to_dict()
                    if m.get("student_id") == student_id and m.get("assignment_id") == assignment_id:
                        self.db.collection("answerVersionMedia").document(f"{created_vid}__{mid}").set({
                            "version_id": created_vid, "media_id": mid
                        })
                        if not m.get("answer_version_id"):
                            self.db.collection("answerMedia").document(mid).update({"answer_version_id": created_vid})
        return result_holder["response"]

    # ---------------------------------------------------------------- Grading & Publishing
    def grade(self, actor, payload, *, offline=None):
        teacher_id = self._teacher(actor)
        answer_version_id = _text(payload.get("answer_version_id"), "답안 버전 ID", 128)
        scores = payload.get("scores", {})
        if not isinstance(scores, dict):
            raise IdentityError("항목별 점수를 확인해 주세요.", 400, "INVALID_REQUEST")
        feedback = _text(payload.get("feedback", ""), "피드백", 10000, required=False)
        confirm = payload.get("confirm") is True
        level = payload.get("level")

        v_snap = self.db.collection("answerVersions").document(answer_version_id).get()
        version_doc = v_snap.to_dict() if v_snap.exists else None
        if not version_doc:
            raise IdentityError("답안을 찾을 수 없습니다.", 404, "NOT_FOUND")

        ans_snap = self.db.collection("answers").document(version_doc["answer_id"]).get()
        answer = ans_snap.to_dict() if ans_snap.exists else None
        if not answer:
            raise IdentityError("답안을 찾을 수 없습니다.", 404, "NOT_FOUND")

        assignment, problem = self._authorize_teacher_assignment(actor, answer["assignment_id"], action="grade")

        if version_doc.get("version") != answer.get("current_version") or answer.get("submission_status") not in {"submitted", "resubmission_complete"}:
            raise IdentityError("현재 제출된 답안만 채점할 수 있습니다.", 409, "CANNOT_GRADE")

        mode = problem.get("evaluation_mode", "score")
        rubrics = problem.get("rubrics", [])
        if mode == "level" and confirm and level not in {"매우 잘함", "잘함", "보통", "노력 필요"}:
            raise IdentityError("성취 수준을 선택해 주세요.", 400, "INVALID_REQUEST")

        clean_scores = {}
        if mode == "score":
            limits = {r["id"]: r["max_score"] for r in rubrics}
            if confirm and set(scores) != set(limits):
                raise IdentityError("모든 평가 요소의 점수를 입력해 주세요.", 400, "INVALID_REQUEST")
            for rid, sc in scores.items():
                if rid not in limits or type(sc) is not int or not 0 <= sc <= limits[rid]:
                    raise IdentityError("평가 기준 배점 범위의 정수를 입력해 주세요.", 400, "INVALID_REQUEST")
                clean_scores[rid] = sc

        total_score = sum(clean_scores.values()) if mode == "score" and confirm else None
        gid = uuid.uuid4().hex
        now = datetime.now(timezone.utc)

        g_doc = {
            "id": gid,
            "answer_version_id": answer_version_id,
            "answer_id": answer["id"],
            "grader_id": teacher_id,
            "confirmed": confirm,
            "total_score": total_score,
            "scores": clean_scores,
            "feedback": feedback,
            "level": level if mode == "level" else None,
            "public": False,  # Always initially private!
            "created_at": now,
            "updated_at": now,
        }

        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            current_answer = self.db.collection("answers").document(answer["id"]).get(transaction=tx)
            current_row = current_answer.to_dict() if current_answer.exists else {}
            operation_ref = None
            if offline is not None:
                operation_ref = self.db.collection("offlineGradingOperations").document(offline["device_id"] + "__" + offline["request_id"])
                device = self.db.collection("offlineDevices").document(offline["device_id"]).get(transaction=tx)
                device = device.to_dict() if device.exists else {}
                previous = operation_ref.get(transaction=tx)
                if device.get("revoked") or device.get("epoch") != offline["epoch"] or device.get("subject_id") != teacher_id:
                    raise IdentityError("기기 자격이 변경되었습니다.", 403, "OFFLINE_DEVICE_REVOKED")
                if previous.exists:
                    previous = previous.to_dict() or {}
                    if previous.get("hash") != offline["hash"]: raise IdentityError("요청 내용이 변경되었습니다.", 409, "OFFLINE_CONFLICT")
                    return previous["result"]
                if current_row.get("grading_revision", "legacy") != payload.get("base_grading_revision"):
                    raise IdentityError("다른 채점이 저장되었습니다. 새로 준비한 자료와 비교하세요.", 409, "OFFLINE_CONFLICT")
            if current_row.get("current_version") != version_doc.get("version") or current_row.get("submission_status") not in {"submitted", "resubmission_complete"}:
                raise IdentityError("제출 판본이 변경되었습니다.", 409, "CANNOT_GRADE")
            tx.create(self.db.collection("gradingResults").document(gid), g_doc)
            tx.update(self.db.collection("answers").document(answer["id"]), {"grading_revision": gid})
            if confirm:
                tx.update(self.db.collection("answers").document(answer["id"]), {
                    "grading_status": "graded", "updated_at": now
                })
            tx.create(core_store.audit_log_doc(self.db, uuid.uuid4().hex), {
                "actor_id": teacher_id, "action": "grade", "target_type": "grading",
                "target_id": gid, "details": {"confirmed": confirm}, "created_at": now,
            })
            result = {"grading_id": gid, "confirmed": confirm, "total_score": total_score,
                      "level": level if mode == "level" else None}
            if operation_ref is not None: tx.create(operation_ref, {"hash": offline["hash"], "result": result})
            return result

        return persist(transaction)

    def publish(self, actor, payload):
        teacher_id = self._teacher(actor)
        gid = _text(payload.get("grading_id"), "채점 ID", 128)

        g_snap = self.db.collection("gradingResults").document(gid).get()
        grading = g_snap.to_dict() if g_snap.exists else None
        if not grading:
            raise IdentityError("채점 결과를 찾을 수 없습니다.", 404, "NOT_FOUND")
        if not grading.get("confirmed"):
            raise IdentityError("확정된 채점만 공개할 수 있습니다.", 409, "UNCONFIRMED_GRADING")

        ans_snap = self.db.collection("answers").document(grading["answer_id"]).get()
        answer = ans_snap.to_dict() if ans_snap.exists else None
        if not answer:
            raise IdentityError("답안을 찾을 수 없습니다.", 404, "NOT_FOUND")

        self._authorize_teacher_assignment(actor, answer["assignment_id"], action="publish")
        if grading.get("migration_job_id"):
            assignment, _ = self._authorize_teacher_assignment(actor, answer["assignment_id"], action="publish")
            if not assignment.get("migration_reviewed"):
                raise IdentityError("먼저 이관 자료를 검토해 주세요.", 409, "MIGRATION_REVIEW_REQUIRED")


        now = datetime.now(timezone.utc)
        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            tx.update(self.db.collection("gradingResults").document(gid), {"public": True, "updated_at": now})
            tx.update(self.db.collection("answers").document(answer["id"]), {"grading_status": "published", "grading_revision": uuid.uuid4().hex, "updated_at": now})
            tx.create(core_store.audit_log_doc(self.db, uuid.uuid4().hex), {
                "actor_id": teacher_id, "action": "publish", "target_type": "grading",
                "target_id": gid, "details": {"answer_id": answer["id"]}, "created_at": now,
            })

        persist(transaction)
        return {"published": True, "grading_id": gid}

    # ---------------------------------------------------------------- Histories
    def history(self, actor, assignment_id, student_id):
        role = actor.get("role") if isinstance(actor, dict) else None
        if role == "teacher":
            self._authorize_teacher_assignment(actor, assignment_id, action="read")
            sid = _text(student_id, "학생 ID", 128)
        elif role == "student":
            self._authorize_student_assignment(actor, assignment_id)
            sid = self._student(actor)
        else:
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        ans_id = f"{assignment_id}__{sid}"
        ans_snap = self.db.collection("answers").document(ans_id).get()
        if not ans_snap.exists:
            return []

        v_map = {}
        for v in self.db.collection("answerVersions").where("answer_id", "==", ans_id).stream():
            vd = v.to_dict()
            v_map[vd["id"]] = vd.get("version")

        rows = []
        for g in self.db.collection("gradingResults").where("answer_id", "==", ans_id).stream():
            gd = g.to_dict()
            if role == "student" and (not gd.get("confirmed") or not gd.get("public")):
                continue
            rows.append({
                "id": gd["id"],
                "answer_version_id": gd.get("answer_version_id"),
                "version": v_map.get(gd.get("answer_version_id")),
                "confirmed": gd.get("confirmed", False),
                "scores": gd.get("scores", {}),
                "feedback": gd.get("feedback", ""),
                "level": gd.get("level"),
                "total_score": gd.get("total_score"),
                "public": gd.get("public", False),
                "created_at": _iso(gd.get("created_at")),
                "updated_at": _iso(gd.get("updated_at")),
            })

        rows.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
        return rows

    def revision_history(self, actor, assignment_id, student_id):
        role = actor.get("role") if isinstance(actor, dict) else None
        if role == "teacher":
            self._authorize_teacher_assignment(actor, assignment_id, action="read")
            sid = _text(student_id, "학생 ID", 128)
        elif role == "student":
            self._authorize_student_assignment(actor, assignment_id)
            sid = self._student(actor)
        else:
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        ans_id = f"{assignment_id}__{sid}"
        ans_snap = self.db.collection("answers").document(ans_id).get()
        if not ans_snap.exists:
            return {"versions": [], "revisions": []}

        versions = []
        for v in self.db.collection("answerVersions").where("answer_id", "==", ans_id).stream():
            vd = v.to_dict()
            versions.append({
                "id": vd["id"],
                "version": vd.get("version"),
                "body": vd.get("body", ""),
                "saved_at": _iso(vd.get("saved_at")),
                "submitted_at": _iso(vd.get("submitted_at")),
                "input_mode": vd.get("input_mode", "student_web"),
                "recorder_id": vd.get("recorder_id"),
                "transcribed_at": _iso(vd.get("transcribed_at")),
            })
        versions.sort(key=lambda v: v.get("version") or 0)

        revisions = []
        for r in self.db.collection("answerRevisions").where("assignment_id", "==", assignment_id).where("student_id", "==", sid).stream():
            rd = r.to_dict()
            revisions.append({
                "version_id": rd.get("version_id"),
                "revision_points": rd.get("revision_points", []),
                "next_action": rd.get("next_action", ""),
                "reason": rd.get("reason", ""),
                "created_at": _iso(rd.get("created_at")),
            })
        revisions.sort(key=lambda r: str(r.get("created_at") or ""))

        return {"versions": versions, "revisions": revisions}

    # ---------------------------------------------------------------- State, Exception, Retake, Revision, Reflection
    def assignment_state(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 128)
        state = _text(payload.get("state"), "과제 상태", 30)
        if state not in {"active", "closed", "ended", "published"}:
            raise IdentityError("과제 상태를 확인해 주세요.", 400, "INVALID_REQUEST")

        assignment, _ = self._authorize_teacher_assignment(actor, assignment_id, action="assign")

        # Bundle propagation: check if assignment belongs to a bundle
        bundle_id = assignment.get("bundle_id")
        target_ids = [assignment_id]
        if bundle_id:
            for b_snap in self.db.collection("assignments").where("bundle_id", "==", bundle_id).stream():
                if b_snap.id != assignment_id:
                    target_ids.append(b_snap.id)

        now = datetime.now(timezone.utc)
        audit_id = uuid.uuid4().hex
        tx = self.db.transaction()

        @self.identity._transactional
        def persist(t):
            for aid in target_ids:
                t.update(self.db.collection("assignments").document(aid), {"status": state, "updated_at": now})
            if bundle_id:
                b_ref = self.db.collection("assignmentBundles").document(bundle_id)
                t.update(b_ref, {"status": state, "updated_at": now})
            t.create(core_store.audit_log_doc(self.db, audit_id), {
                "actor_id": teacher_id, "action": "assignment_state", "target_type": "assignment",
                "target_id": assignment_id, "details": {"status": state, "bundle_id": bundle_id, "count": len(target_ids)},
                "created_at": now,
            })

        persist(tx)
        if (state in {"published", "active"} and assignment.get("status") not in {"published", "active"}
                and self._notification_provider):
            try:
                self._notification_provider().notify_class_event(
                    "assignment", assignment.get("class_id"),
                    f"assignment:{assignment_id}:published:{now.isoformat()}",
                    student_ids=[assignment.get("student_id")] if assignment.get("student_id") else None,
                    due_at=assignment.get("due_at"), entity_type="assignment", entity_id=assignment_id)
            except Exception:
                pass
        return {"status": state}

    def exception(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 128)
        student_id = _text(payload.get("student_id"), "학생 ID", 128)
        due_at = _date(payload.get("due_at"), "마감 시간")
        # Only override allow_resubmission when the caller actually supplies it;
        # a due-date-only update must not revoke an existing (or granted) resubmission.
        supplied_resubmission = payload.get("allow_resubmission") if "allow_resubmission" in payload else None

        assignment, _ = self._authorize_teacher_assignment(actor, assignment_id, action="assign")

        m_snap = core_store.class_membership_doc(self.db, f"{assignment['class_id']}__{student_id}").get()
        if not m_snap.exists or (m_snap.to_dict() or {}).get("active") is not True:
            raise IdentityError("학급에 소속된 학생을 선택해 주세요.", 400, "INVALID_REQUEST")

        ex_id = f"{assignment_id}__{student_id}"
        now = datetime.now(timezone.utc)
        audit_id = uuid.uuid4().hex
        tx = self.db.transaction()

        @self.identity._transactional
        def persist(t):
            ex_ref = self.db.collection("assignmentExceptions").document(ex_id)
            ex_snap = ex_ref.get(transaction=t)
            existing = ex_snap.to_dict() if ex_snap.exists else {}
            if supplied_resubmission is None:
                allow_resubmission = bool(existing.get("allow_resubmission", False))
            else:
                allow_resubmission = bool(supplied_resubmission)

            ans_ref = self.db.collection("answers").document(f"{assignment_id}__{student_id}")
            ans_snap = ans_ref.get(transaction=t) if allow_resubmission else None

            t.set(ex_ref, {
                "assignment_id": assignment_id,
                "student_id": student_id,
                "due_at": due_at,
                "allow_resubmission": allow_resubmission,
                "updated_at": now,
            }, merge=True)
            if allow_resubmission and ans_snap and ans_snap.exists:
                ans_data = ans_snap.to_dict()
                if ans_data.get("submission_status") in {"submitted", "resubmission_complete"}:
                    t.update(ans_ref, {"submission_status": "revision_allowed", "updated_at": now})
            t.set(core_store.audit_log_doc(self.db, audit_id), {
                "actor_id": teacher_id, "action": "exception", "target_type": "assignment",
                "target_id": assignment_id,
                "details": {"student_id": student_id, "allow_resubmission": allow_resubmission, "due_at": due_at},
                "created_at": now,
            })

        persist(tx)
        return {"status": "saved"}

    def retake(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 128)
        allowed = payload.get("allowed") is not False

        assignment, _ = self._authorize_teacher_assignment(actor, assignment_id, action="assign")
        if allowed and assignment.get("status") == "ended":
            raise IdentityError("종료된 과제를 먼저 다시 진행해 주세요.", 409, "ASSIGNMENT_ENDED")

        target_student = payload.get("student_id")
        if target_student:
            targets = [target_student]
        else:
            targets = [
                m.to_dict()["student_id"]
                for m in core_store.class_membership_collection(self.db)
                .where("class_id", "==", assignment["class_id"])
                .where("active", "==", True).stream()
                if m.to_dict().get("student_id")
            ]

        now = datetime.now(timezone.utc)
        audit_id = uuid.uuid4().hex
        tx = self.db.transaction()

        @self.identity._transactional
        def persist(t):
            ans_snaps = {}
            for sid in targets:
                ans_ref = self.db.collection("answers").document(f"{assignment_id}__{sid}")
                ans_snaps[sid] = (ans_ref, ans_ref.get(transaction=t))

            for sid in targets:
                ex_id = f"{assignment_id}__{sid}"
                ex_ref = self.db.collection("assignmentExceptions").document(ex_id)
                t.set(ex_ref, {
                    "assignment_id": assignment_id, "student_id": sid, "allow_resubmission": allowed, "updated_at": now
                }, merge=True)

                ans_ref, ans_snap = ans_snaps[sid]
                if ans_snap.exists:
                    ans_data = ans_snap.to_dict()
                    if allowed and ans_data.get("submission_status") in {"submitted", "resubmission_complete"}:
                        t.update(ans_ref, {"submission_status": "revision_allowed", "grading_status": "ungraded", "updated_at": now})
                    elif not allowed and (ans_data.get("submitted_at") or ans_data.get("submission_status") == "revision_allowed"):
                        revert_status = "resubmission_complete" if ans_data.get("current_version", 1) > 1 else "submitted"
                        t.update(ans_ref, {"submission_status": revert_status, "updated_at": now})

            t.create(core_store.audit_log_doc(self.db, audit_id), {
                "actor_id": teacher_id, "action": "retake_permission", "target_type": "assignment",
                "target_id": assignment_id, "details": {"student_id": target_student, "allowed": allowed},
                "created_at": now,
            })

        persist(tx)
        return {"students": len(targets), "allowed": allowed}

    def save_revision_guidance(self, actor, payload):
        teacher_id = self._teacher(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 128)
        student_id = _text(payload.get("student_id"), "학생 ID", 128)
        points = payload.get("revision_points", [])
        if not isinstance(points, list) or not (1 <= len(points) <= 2):
            raise IdentityError("고칠 점은 1~2개를 선택하거나 입력해 주세요.", 400, "INVALID_REQUEST")
        clean_points = [_text(p, "고칠 점", 200) for p in points]
        next_action = _text(payload.get("next_action"), "다음 행동", 500)

        self._authorize_teacher_assignment(actor, assignment_id, action="grade")

        now = datetime.now(timezone.utc)
        ex_id = f"{assignment_id}__{student_id}"
        audit_id = uuid.uuid4().hex
        tx = self.db.transaction()

        @self.identity._transactional
        def persist(t):
            ans_ref = self.db.collection("answers").document(f"{assignment_id}__{student_id}")
            ans_snap = ans_ref.get(transaction=t)

            ex_ref = self.db.collection("assignmentExceptions").document(ex_id)
            t.set(ex_ref, {
                "assignment_id": assignment_id, "student_id": student_id, "allow_resubmission": True, "updated_at": now
            }, merge=True)

            if ans_snap.exists:
                t.update(ans_ref, {"submission_status": "revision_allowed", "updated_at": now})

            t.set(core_store.audit_log_doc(self.db, audit_id), {
                "actor_id": teacher_id, "action": "revision_guidance_saved", "target_type": "assignment",
                "target_id": assignment_id,
                "details": {"student_id": student_id, "points": clean_points, "next_action": next_action},
                "created_at": now,
            })

        persist(tx)
        return {"status": "guidance_saved", "revision_points": clean_points, "next_action": next_action}

    def submit_revision(self, actor, payload):
        student_id = self._student(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 128)
        body = _text(payload.get("body"), "수정 답안", 50000)
        reason = _text(payload.get("reason"), "수정 이유", 500)
        points_addressed = payload.get("revision_points_addressed", [])
        if not isinstance(points_addressed, list):
            points_addressed = []

        assignment, problem = self._authorize_student_assignment(actor, assignment_id)
        if assignment.get("status") not in {"published", "active"}:
            raise IdentityError("마감되었거나 비활성 상태인 과제입니다.", 403, "ASSIGNMENT_NOT_ACTIVE")

        now = datetime.now(timezone.utc)
        starts_at = assignment.get("starts_at")
        if starts_at:
            s_dt = datetime.fromisoformat(starts_at) if isinstance(starts_at, str) else starts_at
            if s_dt.tzinfo is None:
                s_dt = s_dt.replace(tzinfo=timezone.utc)
            if now < s_dt:
                raise IdentityError("아직 제출 기간이 아닙니다.", 409, "NOT_STARTED")

        ex_snap = self.db.collection("assignmentExceptions").document(f"{assignment_id}__{student_id}").get()
        exc = ex_snap.to_dict() if ex_snap.exists else None
        if not exc or not exc.get("allow_resubmission"):
            raise IdentityError("재제출(고쳐 쓰기) 권한이 허용되지 않았습니다.", 403, "RESUBMISSION_NOT_ALLOWED")

        due = exc.get("due_at") if exc and exc.get("due_at") else assignment.get("due_at")
        if due:
            d_dt = datetime.fromisoformat(due) if isinstance(due, str) else due
            if d_dt.tzinfo is None:
                d_dt = d_dt.replace(tzinfo=timezone.utc)
            if now > d_dt and not assignment.get("allow_late"):
                raise IdentityError("마감된 과제입니다. 선생님께 기한 연장을 요청해 주세요.", 409, "DEADLINE_EXCEEDED")

        if problem.get("char_limit") and len(body) > problem["char_limit"]:
            raise IdentityError(f"답안은 {problem['char_limit']}자 이내로 작성해 주세요.", 400, "INVALID_REQUEST")

        ans_id = f"{assignment_id}__{student_id}"
        ans_ref = self.db.collection("answers").document(ans_id)
        result_holder = {}

        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            ans_snap = ans_ref.get(transaction=tx)
            ans = ans_snap.to_dict() if ans_snap.exists else None
            if not ans:
                raise IdentityError("이전에 제출한 답안이 없습니다.", 404, "NOT_FOUND")

            expected = payload.get("expected_version")
            if expected is not None and int(expected) != ans.get("current_version", 0):
                raise IdentityError("다른 기기에서 답안이 수정되었습니다. 새로고침 후 다시 시도해 주세요.", 409, "CONCURRENT_MODIFICATION")

            new_ver = ans.get("current_version", 0) + 1
            now_iso = now.isoformat()

            # Reset allow_resubmission to prevent duplicate replay
            tx.update(self.db.collection("assignmentExceptions").document(f"{assignment_id}__{student_id}"), {
                "allow_resubmission": False, "updated_at": now
            })

            tx.update(ans_ref, {
                "current_version": new_ver,
                "submission_status": "resubmission_complete",
                "grading_status": "ungraded",
                "submitted_at": now_iso,
                "updated_at": now,
            })

            vid = uuid.uuid4().hex
            tx.set(self.db.collection("answerVersions").document(vid), {
                "id": vid, "answer_id": ans["id"], "assignment_id": assignment_id, "version": new_ver, "body": body,
                "saved_at": now_iso, "submitted_at": now_iso, "input_mode": "student_web",
                "recorder_id": student_id, "transcribed_at": now_iso,
            })

            rev_id = uuid.uuid4().hex
            tx.set(self.db.collection("answerRevisions").document(rev_id), {
                "id": rev_id, "assignment_id": assignment_id, "student_id": student_id,
                "version_id": vid, "revision_points": points_addressed, "next_action": "",
                "reason": reason, "created_at": now_iso,
            })

            result_holder["response"] = {"status": "resubmitted", "version": new_ver, "reason": reason}

        persist(transaction)
        return result_holder["response"]

    def submit_self_reflection(self, actor, payload):
        student_id = self._student(actor)
        assignment_id = _text(payload.get("assignment_id"), "과제 ID", 128)
        understanding = payload.get("understanding")
        if understanding not in {"confident", "confused", "need_help"}:
            raise IdentityError("이해도는 ○ 스스로 설명 가능(confident), △ 조금 헷갈림(confused), □ 도움 요청(need_help) 중 하나를 선택해 주세요.", 400, "INVALID_REQUEST")
        note = _text(payload.get("note", ""), "성찰 소감", 500, required=False)

        self._authorize_student_assignment(actor, assignment_id)

        ans_snap = self.db.collection("answers").document(f"{assignment_id}__{student_id}").get()
        ans = ans_snap.to_dict() if ans_snap.exists else None
        ver_str = str(ans.get("current_version", 1)) if ans else "1"

        ref_id = f"{assignment_id}__{student_id}__{ver_str}"
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        doc = {
            "id": ref_id,
            "assignment_id": assignment_id,
            "student_id": student_id,
            "version_id": ver_str,
            "understanding": understanding,
            "note": note,
            "created_at": now_iso,
        }

        audit_id = uuid.uuid4().hex
        tx = self.db.transaction()

        @self.identity._transactional
        def persist(t):
            t.set(self.db.collection("selfReflections").document(ref_id), doc)
            t.set(core_store.audit_log_doc(self.db, audit_id), {
                "actor_id": student_id, "action": "self_reflection_submit", "target_type": "assignment",
                "target_id": assignment_id, "details": {"understanding": understanding, "version": ver_str},
                "created_at": now,
            })

        persist(tx)
        return {"status": "reflection_saved", "understanding": understanding, "note": note}
