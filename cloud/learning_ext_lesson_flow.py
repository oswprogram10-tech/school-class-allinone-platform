"""Multi-activity lesson flow operations (A04) for ``LearningExtensionsService``.

``LearningExtensionsService`` in ``cloud/learning_extensions.py`` inherits ``LessonFlowMixin``.
Rule: this module never imports ``cloud.learning_extensions`` (that module imports this one).
"""

import copy
from datetime import datetime, timezone

from .identity import IdentityError
from .assessment_data import _date
from .learning_common import text as _text
from .learning_common import created_at_sort_key as _created_at_sort_key
from . import lesson_flows
from . import core_store


class LessonFlowMixin:
    """Lesson-flow save and runs; rules stay in lesson_flows, audit remains service-owned."""

    # ------------------------------------------------------------------
    # A04 Multi-Activity Lesson Flow (save + re-run in another class)
    # ------------------------------------------------------------------
    def _normalize_lesson_flow(self, teacher_id, raw, owner_id=None):
        """Validates teacher-owned references without modifying any source."""
        def stored(collection, doc_id):
            snap = self.db.collection(collection).document(doc_id).get()
            return snap.to_dict() if snap.exists else None
        return lesson_flows.normalize_lesson_flow(
            teacher_id, raw, owner_id,
            lambda problem_id: stored("problems", problem_id),
            lambda activity_id: stored("inquiryActivities", activity_id))

    def save_lesson_flow(self, actor, payload):
        teacher_id = self._teacher(actor)
        template_id = _text(payload.get("id"), "수업 템플릿 ID", 128)
        template, role, _ = self._lesson_template_access(actor, template_id, edit=True)
        flow = self._normalize_lesson_flow(teacher_id, payload.get("flow"),
                                           owner_id=template.get("created_by"))
        revision = int(template.get("revision") or 1) + 1
        now = datetime.now(timezone.utc)
        update = {"flow": flow, "revision": revision, "updated_at": now, "updated_by": teacher_id}
        self.db.collection("lessonTemplates").document(template_id).update(update)
        merged = copy.deepcopy(template)
        merged.update(update)
        self._lesson_template_snapshot(template_id, revision, merged, teacher_id, now)
        self._create_audit(teacher_id, "lesson_flow_save", "lesson_template", template_id,
                           {"steps": len(flow["steps"]), "revision": revision, "role": role})
        return {"status": "saved", "id": template_id, "flow": flow, "revision": revision}

    def list_lesson_flow_runs(self, actor, template_id=None):
        teacher_id = self._teacher(actor)
        query = self.db.collection("lessonFlowRuns").where("teacher_id", "==", teacher_id)
        if template_id:
            template_id = _text(template_id, "수업 템플릿 ID", 128)
            query = query.where("template_id", "==", template_id)
        runs = []
        # Equality filters only (no composite index); newest 20 chosen in Python.
        rows = [(snap.id, snap.to_dict() or {}) for snap in query.stream()]
        rows.sort(key=lambda pair: _created_at_sort_key(pair[1]), reverse=True)
        for run_id, row in rows[:20]:
            runs.append(lesson_flows.run_list_entry(row, run_id, datetime.now(timezone.utc)))
        return {"runs": runs}

    def _lesson_flow_stale(self, value):
        return lesson_flows.is_stale(value, datetime.now(timezone.utc))

    def _lesson_flow_step_key(self, run_id, position):
        return lesson_flows.step_key(run_id, position)

    def _lesson_flow_run_response(self, run, replayed):
        return lesson_flows.run_response(run, replayed, datetime.now(timezone.utc))

    def _lesson_flow_launch_room(self, actor, class_id, step):
        """A04: opens a room only through the approved/installed game contract."""
        if not self.game_service_provider:
            raise IdentityError("게임 실행 서비스를 사용할 수 없습니다.", 503,
                                "GAME_SERVICE_UNAVAILABLE")
        started = self.game_service_provider().start_game(
            actor, step["game_id"], {"class_id": class_id})
        room_code = (started or {}).get("room_code") or (started or {}).get("code")
        if not room_code:
            raise IdentityError("게임 방 코드를 확인하지 못했습니다.", 502,
                                "GAME_ROOM_UNAVAILABLE")
        return {
            "game_id": step["game_id"],
            "room_code": room_code,
            "game_run_id": (started or {}).get("run_id"),
        }

    def _lesson_flow_execute(self, actor, run_ref, run_id, class_id, steps, context, prior=()):
        """Executes only steps that were not already created; persists each step."""
        by_position = lesson_flows.prior_by_position(prior)
        draft = bool(context.get("draft"))
        starts_at = context.get("starts_at")
        due_at = context.get("due_at")
        results = []
        for position, step in enumerate(steps):
            previous = by_position.get(position) or {}
            if previous.get("status") == "created":
                previous["step_key"] = (previous.get("step_key")
                                        or self._lesson_flow_step_key(run_id, position))
                results.append(previous)
                continue
            step_key = self._lesson_flow_step_key(run_id, position)
            step_result = None
            room = {}
            if previous.get("room_code"):
                room = {"game_id": previous.get("game_id"),
                        "room_code": previous.get("room_code"),
                        "game_run_id": previous.get("game_run_id")}
            blocked = None
            if step.get("launch_room") and step.get("kind") == "game" and not room:
                try:
                    room = self._lesson_flow_launch_room(actor, class_id, step)
                except IdentityError as error:
                    blocked = str(error) or "승인되어 수업에 추가된 게임 방을 열 수 없습니다."
                    step_result = {
                        "kind": step.get("kind", ""),
                        "status": "blocked",
                        "error": blocked,
                    }
                except Exception as error:
                    step_result = {
                        "kind": step.get("kind", ""),
                        "status": "failed",
                        "error": str(error) or "게임 방을 열지 못했습니다.",
                    }
                else:
                    # Persist the room immediately so a retry cannot open a second room
                    # merely because the reflection assignment failed afterwards.
                    interim = {
                        "kind": step.get("kind", ""),
                        "status": "partial",
                        "position": position,
                        "step_key": step_key,
                        **room,
                    }
                    if step.get("label"):
                        interim["label"] = step["label"]
                    results.append(interim)
                    run_ref.update({"steps": results, "status": "running",
                                    "updated_at": datetime.now(timezone.utc)})
                    step_result = None
                if step_result is not None:
                    step_result["position"] = position
                    step_result["step_key"] = step_key
                    if step.get("label"):
                        step_result["label"] = step["label"]
                    results.append(step_result)
                    run_ref.update({"steps": results, "status": "running",
                                    "updated_at": datetime.now(timezone.utc)})
                    continue
            if step_result is None:
                try:
                    step_result = self._run_lesson_flow_step(
                        actor, class_id, step, draft, starts_at, due_at)
                    step_result["status"] = "created"
                except Exception as error:  # Record per-step failure, do not hide it.
                    step_result = {
                        "kind": step.get("kind", ""),
                        "status": "failed",
                        "error": str(error) or "단계를 실행하지 못했습니다.",
                    }
                step_result.update(room)
                step_result["position"] = position
                step_result["step_key"] = step_key
                if step.get("label"):
                    step_result["label"] = step["label"]
                if (results and results[-1].get("position") == position
                        and results[-1].get("status") == "partial"):
                    results[-1] = step_result
                else:
                    results.append(step_result)
                run_ref.update({"steps": results, "status": "running",
                                "updated_at": datetime.now(timezone.utc)})
        status = lesson_flows.final_status(results)
        run_ref.update({"status": status, "steps": results,
                        "updated_at": datetime.now(timezone.utc)})
        return status, results

    def _run_lesson_flow_step(self, actor, class_id, step, draft, starts_at, due_at):
        kind = step["kind"]
        if kind == "quest":
            created = self.interactive.assign_to_class(actor, {
                "class_id": class_id, "material_id": step["material_id"]})
            return {"kind": kind, "material_id": step["material_id"],
                    "run_id": created["run_id"]}
        if kind == "assignment":
            created = self.assessment.create_assignment(actor, {
                "problem_id": step["problem_id"],
                "class_id": class_id,
                "starts_at": starts_at,
                "due_at": due_at,
                "draft": draft,
            })
            return {"kind": kind, "assignment_id": created["id"],
                    "problem_id": step["problem_id"]}
        if kind == "inquiry":
            if not self.inquiry_service_provider:
                raise IdentityError("탐구 활동 복제 서비스를 사용할 수 없습니다.", 503,
                                    "INQUIRY_SERVICE_UNAVAILABLE")
            cloned = self.inquiry_service_provider().clone_activity(
                actor, step["activity_id"], target_class_id=class_id)
            return {
                "kind": kind,
                "activity_id": cloned.get("id"),
                "source_activity_id": step["activity_id"],
                "entry_code": cloned.get("entry_code"),
                "class_id": cloned.get("class_id", class_id),
            }
        if step.get("reflection_problem_id"):
            created = self.assessment.create_assignment(actor, {
                "problem_id": step["reflection_problem_id"],
                "class_id": class_id,
                "starts_at": starts_at,
                "due_at": due_at,
                "draft": draft,
            })
            return {
                "kind": kind,
                "game_id": step["game_id"],
                "assignment_id": created["id"],
                "problem_id": step["reflection_problem_id"],
            }
        created = self.assign_game_reflection(actor, {
            "class_id": class_id,
            "game_id": step["game_id"],
            "starts_at": starts_at,
            "due_at": due_at,
            "draft": draft,
        })
        return {
            "kind": kind,
            "game_id": step["game_id"],
            "assignment_id": created["assignment_id"],
            "problem_id": created["problem_id"],
        }

    def run_lesson_flow(self, actor, payload):
        """Run a saved flow in a target class; a repeated run key is idempotent."""
        teacher_id = self._teacher(actor)
        template_id = _text(payload.get("id"), "수업 템플릿 ID", 128)
        class_id = _text(payload.get("class_id"), "학급 ID", 128)
        run_key = lesson_flows.run_key_from(payload.get("run_key"))
        starts_at = _date(payload.get("starts_at"), "시작 시간")
        due_at = _date(payload.get("due_at"), "마감 시간")
        if starts_at and due_at and starts_at >= due_at:
            raise IdentityError("마감은 시작 시간 이후여야 합니다.", 400, "INVALID_REQUEST")
        draft = payload.get("draft") is True

        template = self.get_lesson_template(actor, template_id)
        steps = copy.deepcopy((template.get("flow") or {}).get("steps") or [])
        if not steps:
            raise IdentityError("저장된 수업 흐름이 없습니다. 먼저 흐름을 저장해 주세요.",
                                400, "LESSON_FLOW_EMPTY")

        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="assign")

        run_id = lesson_flows.run_id_for(teacher_id, run_key)
        run_ref = self.db.collection("lessonFlowRuns").document(run_id)
        now = datetime.now(timezone.utc)
        run_doc = lesson_flows.new_run_document(
            run_id, teacher_id, run_key, template_id, class_id, draft, steps,
            starts_at, due_at, now)
        try:
            run_ref.create(run_doc)
        except Exception:
            existing = run_ref.get()
            if existing.exists:
                return self._lesson_flow_run_response(existing.to_dict() or {}, True)
            raise

        context = {"draft": draft, "starts_at": starts_at, "due_at": due_at}
        try:
            status, results = self._lesson_flow_execute(
                actor, run_ref, run_id, class_id, steps, context)
        except Exception as error:
            run_ref.update({"status": "failed", "error": str(error) or "수업 흐름을 실행하지 못했습니다.",
                            "updated_at": datetime.now(timezone.utc)})
            raise

        self._create_audit(teacher_id, "lesson_flow_run", "lesson_template", template_id,
                           {"run_id": run_id, "class_id": class_id, "status": status,
                            "steps": len(results)})
        final = run_ref.get().to_dict() or {}
        final["id"] = run_id
        return self._lesson_flow_run_response(final, False)

    def resume_lesson_flow(self, actor, payload):
        """Retries only failed/interrupted steps; concurrent resumes cannot both execute."""
        teacher_id = self._teacher(actor)
        run_id = _text(payload.get("run_id"), "실행 ID", 128)
        run_ref = self.db.collection("lessonFlowRuns").document(run_id)
        snap = run_ref.get()
        if not snap.exists:
            raise IdentityError("실행 기록을 찾을 수 없습니다.", 404, "LESSON_FLOW_RUN_NOT_FOUND")
        run = snap.to_dict() or {}
        if run.get("teacher_id") != teacher_id:
            raise IdentityError("실행 기록을 찾을 수 없습니다.", 404, "LESSON_FLOW_RUN_NOT_FOUND")
        class_id = run.get("class_id")
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="assign")

        claimed = {}

        @self.identity._transactional
        def claim(t):
            current_snap = run_ref.get(transaction=t)
            if not current_snap.exists:
                raise IdentityError("실행 기록을 찾을 수 없습니다.", 404,
                                    "LESSON_FLOW_RUN_NOT_FOUND")
            current = current_snap.to_dict() or {}
            if current.get("teacher_id") != teacher_id:
                raise IdentityError("실행 기록을 찾을 수 없습니다.", 404,
                                    "LESSON_FLOW_RUN_NOT_FOUND")
            core_store.class_doc(self.db, class_id).get(transaction=t)
            status = current.get("status")
            if status == "completed":
                claimed["run"] = current
                return
            if status == "running" and not self._lesson_flow_stale(current.get("updated_at")):
                claimed["run"] = current
                return
            claimed["run"] = current
            claimed["owned"] = True
            t.update(run_ref, {"status": "running", "updated_at": datetime.now(timezone.utc),
                               "error": None})

        tx = self.db.transaction()
        claim(tx)
        current = claimed.get("run") or {}
        if not claimed.get("owned"):
            current["id"] = run_id
            return self._lesson_flow_run_response(current, False)

        steps = (current.get("flow") or {}).get("steps") or []
        if not steps:
            message = lesson_flows.LEGACY_RUN_MESSAGE
            run_ref.update({"status": "failed", "error": message,
                            "updated_at": datetime.now(timezone.utc)})
            failed = run_ref.get().to_dict() or {}
            failed["id"] = run_id
            response = self._lesson_flow_run_response(failed, False)
            response["error"] = message
            return response

        context = lesson_flows.run_context(current)
        prior = current.get("steps") or []
        try:
            status, results = self._lesson_flow_execute(
                actor, run_ref, run_id, class_id, steps, context, prior)
        except Exception as error:
            run_ref.update({"status": "failed", "error": str(error) or "수업 흐름을 이어서 실행하지 못했습니다.",
                            "updated_at": datetime.now(timezone.utc)})
            raise

        self._create_audit(teacher_id, "lesson_flow_resume", "lesson_template",
                           current.get("template_id", ""),
                           {"run_id": run_id, "class_id": class_id, "status": status,
                            "steps": len(results)})
        final = run_ref.get().to_dict() or {}
        final["id"] = run_id
        return self._lesson_flow_run_response(final, False)
