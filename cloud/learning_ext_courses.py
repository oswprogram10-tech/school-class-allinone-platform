"""Course composition and class publication operations (B08) for ``LearningExtensionsService``.

``LearningExtensionsService`` in ``cloud/learning_extensions.py`` inherits ``CourseCompositionMixin``.
Rule: this module never imports ``cloud.learning_extensions`` (that module imports this one).
"""

import copy
import hashlib
import re
import uuid
from datetime import datetime, timezone

from .identity import IdentityError
from .assessment_data import _compute_state, _date
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text
from . import core_store


# B08 course composition: 수업(lessonTemplates) -> 단원 -> 차시 -> linked items.
COURSE_MAX_UNITS = 20
COURSE_MAX_SESSIONS_PER_UNIT = 20
COURSE_MAX_ITEMS_PER_SESSION = 30
COURSE_ITEM_KINDS = frozenset({"assignment", "inquiry", "game", "material", "quest"})
COURSE_PROGRESS_NOTICE = (
    "과제 제출 기록만 진도로 계산합니다. 탐구 활동·게임 화면을 열어 본 것은 "
    "완료나 성취로 계산하지 않습니다."
)


class CourseCompositionMixin:
    """Course plans and offerings; authorization helpers and audit remain service-owned."""

    # ------------------------------------------------------------------
    # B08 Course composition and class publication
    # 수업(lessonTemplates) -> 단원 -> 차시 -> 기존 문제·탐구·게임·교육과정 기준
    # ------------------------------------------------------------------
    def _course_item_signature(self, item):
        kind = item.get("kind")
        if kind == "assignment":
            return "assignment|" + str(item.get("problem_id") or "")
        if kind == "inquiry":
            return "inquiry|" + str(item.get("activity_id") or "")
        if kind == "game":
            return "game|" + str(item.get("game_id") or "") + "|" + str(
                item.get("reflection_problem_id") or "")
        if kind == "quest":
            return "quest|" + str(item.get("material_id") or "")
        return "material|" + str(item.get("standard_id") or "")

    def _course_artifact_key(self, signature, unit_id, session_id):
        """Order-independent key for one referenced source inside a session.

        The same source may be used by several sessions, so the unit and session
        remain part of the key. Reordering items within a session must not create
        a second class assignment or inquiry.
        """
        return f"{signature}@{unit_id}/{session_id}"

    def _course_artifact_lookup(self, artifacts, signature, unit_id, session_id, index):
        """Find an artifact by the current key, then by a legacy indexed key.

        Older publications stored ``.../<index>``. This fallback keeps those
        assignments and submitted answers attached when an item is reordered.
        """
        key = self._course_artifact_key(signature, unit_id, session_id)
        if key in artifacts:
            return key, artifacts[key]
        legacy_exact = f"{key}/{index}"
        if legacy_exact in artifacts:
            return legacy_exact, artifacts[legacy_exact]
        legacy_prefix = key + "/"
        for candidate in sorted(artifacts):
            if candidate.startswith(legacy_prefix):
                return candidate, artifacts[candidate]
        return key, None

    def _course_item_step(self, item):
        if item.get("kind") == "assignment":
            return {"kind": "assignment", "problem_id": item["problem_id"]}
        if item.get("kind") == "inquiry":
            return {"kind": "inquiry", "activity_id": item["activity_id"]}
        if item.get("kind") == "game":
            step = {"kind": "game", "game_id": item["game_id"]}
            if item.get("reflection_problem_id"):
                step["reflection_problem_id"] = item["reflection_problem_id"]
            return step
        if item.get("kind") == "quest":
            return {"kind": "quest", "material_id": item["material_id"]}
        raise IdentityError("공개할 수 없는 자료 종류입니다.", 400, "INVALID_COURSE_ITEM")

    def _course_problem(self, problem_id, allowed_authors, position):
        problem_snap = self.db.collection("problems").document(problem_id).get()
        problem = problem_snap.to_dict() if problem_snap.exists else None
        if (not problem or problem.get("author_id") not in allowed_authors
                or problem.get("status") == "archived"):
            raise IdentityError(
                f"{position}의 문제는 이 수업을 만든 교사의 문제만 사용할 수 있습니다.",
                403, "COURSE_SOURCE_DENIED")
        return problem

    def _normalize_course_item(self, teacher_id, raw, allowed_authors, position):
        if not isinstance(raw, dict):
            raise IdentityError(f"{position}의 자료 형식을 확인해 주세요.",
                                400, "INVALID_COURSE_ITEM")
        kind = str(raw.get("kind") or "").strip()
        if kind not in COURSE_ITEM_KINDS:
            raise IdentityError(f"{position}의 자료 종류를 확인해 주세요.",
                                400, "INVALID_COURSE_ITEM")
        label = str(raw.get("label") or "").strip()
        if len(label) > 100:
            raise IdentityError("자료 이름은 100자 이내로 입력해 주세요.",
                                400, "INVALID_COURSE_ITEM")
        item = {"kind": kind}
        if label:
            item["label"] = label

        if kind == "assignment":
            problem_id = _text(raw.get("problem_id"), "문제 ID", 128)
            self._course_problem(problem_id, allowed_authors, position)
            item["problem_id"] = problem_id
            return item, self._course_item_signature(item)

        if kind == "inquiry":
            activity_id = _text(raw.get("activity_id"), "탐구 활동 ID", 128)
            activity_snap = self.db.collection("inquiryActivities").document(activity_id).get()
            activity = activity_snap.to_dict() if activity_snap.exists else None
            if not activity or activity.get("teacher_id") not in allowed_authors:
                raise IdentityError(
                    f"{position}의 탐구 활동은 이 수업을 만든 교사의 활동만 사용할 수 있습니다.",
                    403, "COURSE_SOURCE_DENIED")
            item["activity_id"] = activity_id
            return item, self._course_item_signature(item)

        if kind == "game":
            game_id = _text(raw.get("game_id"), "게임 ID", 128)
            reflection_problem_id = str(raw.get("reflection_problem_id") or "").strip() or None
            if reflection_problem_id:
                self._course_problem(reflection_problem_id, allowed_authors, position)
                item["reflection_problem_id"] = reflection_problem_id
            item["game_id"] = game_id
            return item, self._course_item_signature(item)

        if kind == "quest":
            material_id = _safe_id(raw.get("material_id"), "퀘스트 ID")
            snap = self.db.collection("interactiveMaterials").document(material_id).get()
            material = snap.to_dict() if snap.exists else None
            if not material or material.get("archived") is True:
                raise IdentityError("퀘스트를 찾을 수 없습니다.", 400, "INVALID_COURSE_ITEM")
            if material.get("owner_id") not in allowed_authors:
                raise IdentityError(
                    "내 퀘스트만 연결할 수 있습니다. 자료실의 퀘스트는 먼저 복제해 주세요.",
                    403, "COURSE_SOURCE_DENIED")
            item["material_id"] = material_id
            item["title"] = str(material.get("title") or "")[:200]
            return item, self._course_item_signature(item)

        standard_id = _text(raw.get("standard_id"), "교육과정 기준 ID", 128)
        standard_snap = self.db.collection("curriculumStandards").document(standard_id).get()
        standard = standard_snap.to_dict() if standard_snap.exists else None
        if not standard or standard.get("owner_id") != teacher_id:
            raise IdentityError(
                f"{position}의 교육과정 기준은 내가 가져온 자료만 연결할 수 있습니다.",
                403, "COURSE_SOURCE_DENIED")
        item.update({
            "standard_id": standard_id,
            "code": str(standard.get("code") or ""),
            "title": str(standard.get("code") or standard.get("body") or "")[:200],
            "body": str(standard.get("body") or "")[:2000],
            "subject": str(standard.get("subject") or ""),
            "grade_band": str(standard.get("grade_band") or ""),
        })
        return item, self._course_item_signature(item)

    def _normalize_course_units(self, teacher_id, raw, owner_id=None):
        """Validate the ordered 수업 -> 단원 -> 차시 -> 자료 structure.

        Only references are stored. Problems, inquiry activities, games and
        curriculum standards remain owned by their existing collections.
        """
        allowed_authors = {teacher_id, owner_id or teacher_id}
        if raw is None:
            raw = []
        if not isinstance(raw, list):
            raise IdentityError("단원 목록을 확인해 주세요.", 400, "INVALID_COURSE")
        if len(raw) > COURSE_MAX_UNITS:
            raise IdentityError(f"단원은 {COURSE_MAX_UNITS}개까지 만들 수 있습니다.",
                                400, "INVALID_COURSE")

        units = []
        unit_ids = set()
        for unit_index, raw_unit in enumerate(raw):
            if not isinstance(raw_unit, dict):
                raise IdentityError(f"{unit_index + 1}번째 단원 형식을 확인해 주세요.",
                                    400, "INVALID_COURSE")
            unit_id = str(raw_unit.get("id") or "").strip()
            if not unit_id:
                unit_id = "u_" + uuid.uuid4().hex[:12]
            if (not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", unit_id)
                    or unit_id in unit_ids):
                raise IdentityError("단원 ID를 확인해 주세요.", 400, "INVALID_COURSE")
            unit_ids.add(unit_id)
            title = _text(raw_unit.get("title"), f"{unit_index + 1}번째 단원 이름", 200)

            raw_sessions = raw_unit.get("sessions")
            if raw_sessions is None:
                raw_sessions = []
            if (not isinstance(raw_sessions, list)
                    or len(raw_sessions) > COURSE_MAX_SESSIONS_PER_UNIT):
                raise IdentityError(
                    f"단원마다 차시는 {COURSE_MAX_SESSIONS_PER_UNIT}개까지 만들 수 있습니다.",
                    400, "INVALID_COURSE")
            sessions = []
            session_ids = set()
            for session_index, raw_session in enumerate(raw_sessions):
                if not isinstance(raw_session, dict):
                    raise IdentityError(
                        f"{unit_index + 1}단원 {session_index + 1}번째 차시 형식을 확인해 주세요.",
                        400, "INVALID_COURSE")
                session_id = str(raw_session.get("id") or "").strip()
                if not session_id:
                    session_id = "s_" + uuid.uuid4().hex[:12]
                if (not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", session_id)
                        or session_id in session_ids):
                    raise IdentityError("차시 ID를 확인해 주세요.", 400, "INVALID_COURSE")
                session_ids.add(session_id)
                session_title = _text(
                    raw_session.get("title"),
                    f"{unit_index + 1}단원 {session_index + 1}번째 차시 이름", 200)
                goal = str(raw_session.get("goal") or "").strip()
                if len(goal) > 2000:
                    raise IdentityError("차시 목표는 2000자 이내로 입력해 주세요.",
                                        400, "INVALID_COURSE")

                raw_items = raw_session.get("items")
                if raw_items is None:
                    raw_items = []
                if (not isinstance(raw_items, list)
                        or len(raw_items) > COURSE_MAX_ITEMS_PER_SESSION):
                    raise IdentityError(
                        f"차시마다 자료는 {COURSE_MAX_ITEMS_PER_SESSION}개까지 연결할 수 있습니다.",
                        400, "INVALID_COURSE")
                items = []
                signatures = set()
                for item_index, raw_item in enumerate(raw_items):
                    position = (f"{unit_index + 1}단원 {session_index + 1}차시 "
                                f"{item_index + 1}번째 자료")
                    item, signature = self._normalize_course_item(
                        teacher_id, raw_item, allowed_authors, position)
                    if signature in signatures:
                        raise IdentityError("같은 자료를 한 차시에 두 번 연결했습니다.",
                                            400, "INVALID_COURSE")
                    signatures.add(signature)
                    items.append(item)
                session = {"id": session_id, "title": session_title, "items": items}
                if goal:
                    session["goal"] = goal
                sessions.append(session)
            units.append({"id": unit_id, "title": title, "sessions": sessions})
        return units

    def create_course_plan(self, actor, payload):
        teacher_id = self._teacher(actor)
        title = _text(payload.get("title"), "수업 이름", 200)
        subject = _text(payload.get("subject") or "", "교과", 100, False)
        grade_band = _text(payload.get("grade_band") or "", "학년군", 100, False)
        overview = str(payload.get("overview") or "").strip()
        if len(overview) > 5000:
            raise IdentityError("수업 개요를 5000자 이내로 입력해 주세요.",
                                400, "INVALID_REQUEST")
        now = datetime.now(timezone.utc)
        plan_id = uuid.uuid4().hex
        doc = {
            "id": plan_id,
            "title": title,
            "grade_band": grade_band,
            "subject": subject,
            "overview": overview,
            "sessions": [],
            "units": [],
            "flow": {"version": 1, "steps": []},
            "created_by": teacher_id,
            "is_builtin": False,
            "created_at": now,
            "revision": 1,
            "updated_at": now,
            "updated_by": teacher_id,
        }
        self.db.collection("lessonTemplates").document(plan_id).set(doc)
        self._lesson_template_snapshot(plan_id, 1, doc, teacher_id, now)
        self._create_audit(teacher_id, "course_plan_create", "lesson_template", plan_id,
                           {"title": title})
        return {"status": "created", "id": plan_id,
                "template": self.get_lesson_template(actor, plan_id)}

    def _course_artifact_ready(self, artifact, class_id, kind):
        if not isinstance(artifact, dict):
            return False
        if kind in {"assignment", "game"} and artifact.get("assignment_id"):
            snap = self.db.collection("assignments").document(
                artifact["assignment_id"]).get()
            assignment = snap.to_dict() if snap.exists else None
            if (not assignment or assignment.get("class_id") != class_id
                    or assignment.get("status") == "archived"):
                return False
        if kind == "quest":
            run_id = artifact.get("run_id")
            if not isinstance(run_id, str) or not run_id:
                return False
            snap = self.db.collection("interactiveMaterialRuns").document(run_id).get()
            run = snap.to_dict() if snap.exists else None
            return bool(run and run.get("class_id") == class_id
                        and run.get("status") == "active")
        if kind == "inquiry":
            snap = self.db.collection("inquiryActivities").document(
                artifact.get("activity_id") or "").get()
            activity = snap.to_dict() if snap.exists else None
            if not activity or activity.get("class_id") != class_id:
                return False
        return True

    def _course_units_snapshot(self, actor, template, class_id, artifacts,
                               starts_at=None, due_at=None):
        """Materialize only missing class artifacts and build the student snapshot."""
        units = []
        errors = []
        for unit in template.get("units") or []:
            out_unit = {"id": unit.get("id", ""), "title": unit.get("title", ""),
                        "sessions": []}
            for session in unit.get("sessions") or []:
                out_session = {"id": session.get("id", ""),
                               "title": session.get("title", ""), "items": []}
                if session.get("goal"):
                    out_session["goal"] = session["goal"]
                for item_index, item in enumerate(session.get("items") or []):
                    resolved = copy.deepcopy(item)
                    signature = self._course_item_signature(item)
                    artifact_key = self._course_artifact_key(
                        signature, unit.get("id", ""), session.get("id", ""))
                    if item.get("kind") == "material":
                        resolved["artifact_status"] = "ready"
                        out_session["items"].append(resolved)
                        continue
                    found_key, artifact = self._course_artifact_lookup(
                        artifacts, signature, unit.get("id", ""), session.get("id", ""),
                        item_index)
                    if self._course_artifact_ready(artifact, class_id, item.get("kind")):
                        resolved.update({key: artifact[key] for key in artifact
                                         if key not in {"kind", "class_id"}})
                        resolved["artifact_status"] = "ready"
                        if found_key != artifact_key:
                            artifacts[artifact_key] = artifacts.pop(found_key, artifact)
                    else:
                        try:
                            result = self._run_lesson_flow_step(
                                actor, class_id, self._course_item_step(item),
                                False, starts_at, due_at)
                            result["class_id"] = class_id
                            if found_key != artifact_key:
                                artifacts.pop(found_key, None)
                            artifacts[artifact_key] = result
                            resolved.update({key: result[key] for key in result
                                             if key not in {"kind", "class_id"}})
                            resolved["artifact_status"] = "ready"
                        except Exception as error:
                            message = str(error) or "자료를 학급에 준비하지 못했습니다."
                            resolved["artifact_status"] = "error"
                            resolved["error"] = message
                            errors.append({
                                "unit_id": unit.get("id", ""),
                                "session_id": session.get("id", ""),
                                "kind": item.get("kind", ""),
                                "error": message,
                            })
                    out_session["items"].append(resolved)
                out_unit["sessions"].append(out_session)
            units.append(out_unit)
        return units, errors

    @staticmethod
    def _course_publish_window(payload):
        """Validate the run key and start/due times; returns (run_key, starts_at, due_at) (publish_course)."""
        run_key = str(payload.get("run_key") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", run_key):
            raise IdentityError("공개 요청 키를 확인해 주세요.", 400, "INVALID_RUN_KEY")
        starts_at = _date(payload.get("starts_at"), "시작 시간")
        due_at = _date(payload.get("due_at"), "마감 시간")
        if starts_at and due_at:
            def _instant(value):
                parsed = datetime.fromisoformat(value)
                return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            if _instant(starts_at) >= _instant(due_at):
                raise IdentityError("마감은 시작 시간 이후여야 합니다.", 400, "INVALID_REQUEST")
        return run_key, starts_at, due_at

    @staticmethod
    def _course_offering_stored(template, units, artifacts, status, errors, starts_at, due_at, now):
        """The offering fields written after a publish run (publish_course)."""
        stored = {
            "title": template.get("title", ""),
            "subject": template.get("subject", ""),
            "grade_band": template.get("grade_band", ""),
            "overview": template.get("overview", ""),
            "template_revision": int(template.get("revision") or 1),
            "units": units,
            "artifacts": artifacts,
            "status": status,
            "errors": errors,
            "starts_at": starts_at,
            "due_at": due_at,
            "published_at": now,
            "updated_at": datetime.now(timezone.utc),
        }
        return stored

    def publish_course(self, actor, payload):
        """Publish a lesson plan to one class, reusing already-created artifacts.

        The offering keeps references only. Assignments, inquiry clones and game
        reflections are created through the existing services, and a repeated
        request with the same ``run_key`` returns the stored result.
        """
        teacher_id = self._teacher(actor)
        template_id = _text(payload.get("id"), "수업 ID", 128)
        class_id = _text(payload.get("class_id"), "학급 ID", 128)
        run_key, starts_at, due_at = self._course_publish_window(payload)

        template = self.get_lesson_template(actor, template_id)
        if not template.get("units"):
            raise IdentityError("단원과 차시를 먼저 구성한 뒤 공개해 주세요.",
                                400, "COURSE_EMPTY")
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="assign")

        offering_id = "co_" + hashlib.sha256(
            f"{teacher_id}|{template_id}|{class_id}".encode("utf-8")).hexdigest()[:40]
        offering_ref = self.db.collection("courseOfferings").document(offering_id)
        now = datetime.now(timezone.utc)
        claimed = {}

        @self.identity._transactional
        def claim(tx):
            snap = offering_ref.get(transaction=tx)
            current = snap.to_dict() if snap.exists else {}
            if (current.get("last_run_key") == run_key
                    and current.get("status") in {"published", "partial"}):
                claimed["replay"] = current
                return
            if (current.get("status") == "publishing"
                    and not self._lesson_flow_stale(current.get("updated_at"))):
                claimed["busy"] = True
                return
            claimed["artifacts"] = copy.deepcopy(current.get("artifacts") or {})
            claimed["publish_revision"] = int(current.get("publish_revision") or 0) + 1
            claimed["created_at"] = current.get("created_at") or now
            core_store.class_doc(self.db, class_id).get(transaction=tx)
            tx.set(offering_ref, {
                "id": offering_id,
                "teacher_id": teacher_id,
                "template_id": template_id,
                "class_id": class_id,
                "status": "publishing",
                "last_run_key": run_key,
                "publish_revision": claimed["publish_revision"],
                "created_at": claimed["created_at"],
                "updated_at": now,
            }, merge=True)

        tx = self.db.transaction()
        claim(tx)
        if claimed.get("replay"):
            return {"status": claimed["replay"].get("status", "published"),
                    "offering": self.get_course_offering(actor, offering_id),
                    "replayed": True}
        if claimed.get("busy"):
            raise IdentityError("이 수업을 다른 요청이 공개하고 있습니다. 잠시 후 다시 확인해 주세요.",
                                409, "COURSE_PUBLISH_BUSY")

        artifacts = claimed.get("artifacts") or {}
        try:
            units, errors = self._course_units_snapshot(
                actor, template, class_id, artifacts, starts_at, due_at)
        except Exception as error:
            offering_ref.update({
                "status": "failed",
                "error": str(error) or "수업을 공개하지 못했습니다.",
                "updated_at": datetime.now(timezone.utc),
            })
            raise

        status = "published" if not errors else "partial"
        stored = self._course_offering_stored(
            template, units, artifacts, status, errors, starts_at, due_at, now)
        offering_ref.update(stored)
        self._create_audit(teacher_id, "course_publish", "lesson_template", template_id,
                           {"offering_id": offering_id, "class_id": class_id,
                            "status": status, "publish_revision": claimed["publish_revision"],
                            "errors": len(errors)})
        return {"status": status, "offering": self.get_course_offering(actor, offering_id),
                "replayed": False}

    def update_course_offering(self, actor, payload):
        teacher_id = self._teacher(actor)
        offering_id = _text(payload.get("id"), "공개 ID", 128)
        action = str(payload.get("action") or "").strip()
        if action not in {"archive", "restore"}:
            raise IdentityError("공개 상태 변경을 확인해 주세요.",
                                400, "INVALID_COURSE_ACTION")
        snap = self.db.collection("courseOfferings").document(offering_id).get()
        offering = snap.to_dict() if snap.exists else None
        if not offering or offering.get("teacher_id") != teacher_id:
            raise IdentityError("공개한 수업을 찾을 수 없습니다.",
                                404, "COURSE_OFFERING_NOT_FOUND")
        self.identity.authorize_teacher_class(
            self._teacher_uid(actor), offering.get("class_id", ""), action="assign")
        status = "archived" if action == "archive" else (
            "partial" if offering.get("errors") else "published")
        now = datetime.now(timezone.utc)
        self.db.collection("courseOfferings").document(offering_id).update({
            "status": status, "updated_at": now,
        })
        self._create_audit(teacher_id, "course_offering_" + action,
                           "course_offering", offering_id,
                           {"class_id": offering.get("class_id", ""), "status": status})
        return {"id": offering_id, "status": status}

    def _offering_view(self, offering):
        view = copy.deepcopy(offering)
        view["published_at"] = _iso(view.get("published_at"))
        view["updated_at"] = _iso(view.get("updated_at"))
        view["created_at"] = _iso(view.get("created_at"))
        return view

    def _student_course_offering(self, offering, student_id):
        units = []
        assignment_total = 0
        assignment_submitted = 0
        for unit in offering.get("units") or []:
            out_unit = {"id": unit.get("id", ""), "title": unit.get("title", ""),
                        "sessions": []}
            for session in unit.get("sessions") or []:
                out_session = {"id": session.get("id", ""),
                               "title": session.get("title", ""), "items": []}
                if session.get("goal"):
                    out_session["goal"] = session["goal"]
                for item in session.get("items") or []:
                    if item.get("artifact_status") != "ready":
                        continue
                    resolved = copy.deepcopy(item)
                    kind = item.get("kind")
                    if kind == "assignment":
                        assignment_id = item.get("assignment_id")
                        a_snap = self.db.collection("assignments").document(
                            assignment_id or "").get()
                        assignment = a_snap.to_dict() if a_snap.exists else None
                        if (not assignment
                                or assignment.get("status") in {"draft", "archived"}
                                or (assignment.get("student_id")
                                    and assignment["student_id"] != student_id)):
                            continue
                        answer_snap = self.db.collection("answers").document(
                            f"{assignment_id}__{student_id}").get()
                        answer = answer_snap.to_dict() if answer_snap.exists else None
                        submission = (answer or {}).get("submission_status") or "not_started"
                        resolved["assignment_status"] = {
                            "state": _compute_state(assignment),
                            "submission_status": submission,
                            "grading_status": (answer or {}).get("grading_status") or "ungraded",
                            "due_at": _iso(assignment.get("due_at")),
                            "title": (assignment.get("snapshot") or {}).get("title", ""),
                        }
                        assignment_total += 1
                        if submission in {"submitted", "resubmission_complete"}:
                            assignment_submitted += 1
                    elif kind == "inquiry":
                        a_snap = self.db.collection("inquiryActivities").document(
                            item.get("activity_id") or "").get()
                        activity = a_snap.to_dict() if a_snap.exists else None
                        if not activity or activity.get("class_id") != offering.get("class_id"):
                            continue
                        resolved["inquiry_status"] = activity.get("status", "")
                        resolved["title"] = activity.get("title", item.get("label", ""))
                    elif kind == "game":
                        resolved["game_status"] = "linked"
                    elif kind == "quest":
                        material_id = item.get("material_id") or ""
                        run_snap = self.db.collection("interactiveMaterialRuns").document(
                            item.get("run_id") or "").get()
                        run = run_snap.to_dict() if run_snap.exists else None
                        if (not run or run.get("status") != "active"
                                or run.get("class_id") != offering.get("class_id")
                                or run.get("material_id") != material_id):
                            continue
                        prog_snap = self.db.collection("interactiveStudentProgress").document(
                            f"{offering.get('class_id')}__{material_id}__{student_id}").get()
                        prog = prog_snap.to_dict() if prog_snap.exists else None
                        resolved = {key: resolved[key] for key in
                                    ("kind", "label", "title", "material_id", "artifact_status")
                                    if key in resolved}
                        resolved["quest_status"] = (
                            (prog or {}).get("status") or "in_progress") if prog else "not_started"
                    out_session["items"].append(resolved)
                out_unit["sessions"].append(out_session)
            units.append(out_unit)
        return {
            "id": offering.get("id", ""),
            "title": offering.get("title", ""),
            "subject": offering.get("subject", ""),
            "grade_band": offering.get("grade_band", ""),
            "overview": offering.get("overview", ""),
            "class_id": offering.get("class_id", ""),
            "template_revision": offering.get("template_revision"),
            "published_at": _iso(offering.get("published_at")),
            "units": units,
            "progress": {
                "assignment_total": assignment_total,
                "assignment_submitted": assignment_submitted,
                "notice": COURSE_PROGRESS_NOTICE,
            },
        }

    def list_course_offerings(self, actor, class_id=None):
        role = actor.get("role") if isinstance(actor, dict) else None
        result = []
        if role == "teacher":
            teacher_id = self._teacher(actor)
            query = self.db.collection("courseOfferings").where(
                "teacher_id", "==", teacher_id)
            if class_id:
                query = query.where("class_id", "==", class_id)
            for snap in query.stream():
                offering = snap.to_dict() or {}
                offering["id"] = snap.id
                result.append(self._offering_view(offering))
            result.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
            return {"offerings": result}

        student_id = self._student(actor)
        class_ids = []
        for member_snap in core_store.class_membership_collection(self.db).where(
                "student_id", "==", student_id).stream():
            member = member_snap.to_dict() or {}
            if member.get("active") is not True:
                continue
            cid = member.get("class_id")
            if not cid or cid in class_ids:
                continue
            room_snap = core_store.class_doc(self.db, cid).get()
            room = room_snap.to_dict() if room_snap.exists else None
            if room and room.get("active") is True:
                class_ids.append(cid)
        for cid in class_ids:
            for snap in self.db.collection("courseOfferings").where(
                    "class_id", "==", cid).stream():
                offering = snap.to_dict() or {}
                if offering.get("status") not in {"published", "partial"}:
                    continue
                offering["id"] = snap.id
                result.append(self._student_course_offering(offering, student_id))
        result.sort(key=lambda item: str(item.get("published_at") or ""), reverse=True)
        return {"offerings": result}

    def get_course_offering(self, actor, offering_id):
        offering_id = _text(offering_id, "공개 ID", 128)
        snap = self.db.collection("courseOfferings").document(offering_id).get()
        offering = snap.to_dict() if snap.exists else None
        if not offering:
            raise IdentityError("공개한 수업을 찾을 수 없습니다.",
                                404, "COURSE_OFFERING_NOT_FOUND")
        role = actor.get("role") if isinstance(actor, dict) else None
        if role == "teacher":
            self._teacher(actor)
            if offering.get("teacher_id") != actor.get("id"):
                self.identity.authorize_teacher_class(
                    self._teacher_uid(actor), offering.get("class_id", ""), action="read")
            offering["id"] = snap.id
            return self._offering_view(offering)
        student_id = self._student(actor)
        self.identity.authorize_student_class(student_id, offering.get("class_id", ""))
        if offering.get("status") not in {"published", "partial"}:
            raise IdentityError("공개한 수업을 찾을 수 없습니다.",
                                404, "COURSE_OFFERING_NOT_FOUND")
        return self._student_course_offering(offering, student_id)
