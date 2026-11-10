"""Pure lesson-flow rules for teacher lesson templates (W3 step 3).

Moved out of LearningExtensionsService without changing behavior. This module
only validates and shapes data: flow steps, run keys and run IDs, the stale
check, step keys, the final run status and the run response. Everything with
side effects stays in the service: teacher and class authorization, template
access, reading problem and activity sources (passed in as lookups), creating
assignments, cloning inquiry activities, opening game rooms, writing
lessonFlowRuns after every step, the resume claim transaction and audit.
"""
import hashlib
import re
from datetime import datetime, timedelta, timezone

from .identity import IdentityError
from .learning_common import iso as _iso, text as _text

LESSON_FLOW_MAX_STEPS = 12
LESSON_FLOW_STALE_AFTER = timedelta(minutes=10)
RESUMABLE_STATUSES = {"failed", "partial"}
LEGACY_RUN_MESSAGE = ("이 실행은 이전 버전에서 시작되어 단계 원본이 저장되지 않았습니다. "
                      "중복 배정을 피하기 위해 자동으로 이어서 실행하지 않습니다. "
                      "새 재실행 키로 처음부터 다시 실행해 주세요.")


def normalize_lesson_flow(teacher_id, raw, owner_id, load_problem, load_activity):
    """Validates teacher-owned references without modifying any source.

    load_problem(problem_id) and load_activity(activity_id) return the stored
    document or None; they are called in step order, so errors keep their order.
    """
    allowed_authors = {teacher_id, owner_id or teacher_id}
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise IdentityError("수업 흐름 형식을 확인해 주세요.", 400, "INVALID_LESSON_FLOW")
    raw_steps = raw.get("steps")
    if raw_steps is None:
        raw_steps = []
    if not isinstance(raw_steps, list):
        raise IdentityError("수업 흐름 단계 목록을 확인해 주세요.", 400, "INVALID_LESSON_FLOW")
    if len(raw_steps) > LESSON_FLOW_MAX_STEPS:
        raise IdentityError(
            f"수업 흐름은 {LESSON_FLOW_MAX_STEPS}단계까지 저장할 수 있습니다.",
            400, "INVALID_LESSON_FLOW")

    steps = []
    seen = set()
    for index, raw_step in enumerate(raw_steps):
        if not isinstance(raw_step, dict):
            raise IdentityError(f"{index + 1}번째 단계 형식을 확인해 주세요.",
                                400, "INVALID_LESSON_FLOW")
        kind = str(raw_step.get("kind") or "").strip()
        if kind not in {"assignment", "inquiry", "game"}:
            raise IdentityError(f"{index + 1}번째 단계 종류를 확인해 주세요.",
                                400, "INVALID_LESSON_FLOW")
        label = str(raw_step.get("label") or "").strip()
        if len(label) > 100:
            raise IdentityError("단계 이름은 100자 이내로 입력해 주세요.",
                                400, "INVALID_LESSON_FLOW")

        if kind == "assignment":
            problem_id = _text(raw_step.get("problem_id"), "문제 ID", 128)
            problem = load_problem(problem_id)
            if (not problem or problem.get("author_id") not in allowed_authors
                    or problem.get("status") == "archived"):
                raise IdentityError(
                    f"{index + 1}번째 단계의 문제는 이 수업자료의 교사가 만든 문제만 사용할 수 있습니다.",
                    403, "LESSON_FLOW_SOURCE_DENIED")
            step = {"kind": kind, "problem_id": problem_id}
            signature = (kind, problem_id)
        elif kind == "inquiry":
            activity_id = _text(raw_step.get("activity_id"), "탐구 활동 ID", 128)
            activity = load_activity(activity_id)
            if not activity or activity.get("teacher_id") not in allowed_authors:
                raise IdentityError(
                    f"{index + 1}번째 단계의 탐구 활동은 이 수업자료의 교사가 만든 활동만 사용할 수 있습니다.",
                    403, "LESSON_FLOW_SOURCE_DENIED")
            step = {"kind": kind, "activity_id": activity_id}
            signature = (kind, activity_id)
        else:
            game_id = _text(raw_step.get("game_id"), "게임 ID", 128)
            reflection_problem_id = str(
                raw_step.get("reflection_problem_id") or "").strip() or None
            if reflection_problem_id:
                reflection_problem_id = _text(
                    reflection_problem_id, "성찰 문제 ID", 128)
                problem = load_problem(reflection_problem_id)
                if (not problem or problem.get("author_id") not in allowed_authors
                        or problem.get("status") == "archived"):
                    raise IdentityError(
                        f"{index + 1}번째 단계의 성찰 문제는 이 수업자료의 교사가 만든 문제만 사용할 수 있습니다.",
                        403, "LESSON_FLOW_SOURCE_DENIED")
            step = {"kind": kind, "game_id": game_id}
            if reflection_problem_id:
                step["reflection_problem_id"] = reflection_problem_id
            if raw_step.get("launch_room") is True:
                step["launch_room"] = True
            signature = (kind, game_id, reflection_problem_id)

        if signature in seen:
            raise IdentityError("같은 자료를 두 번 넣은 단계가 있습니다. 한 번만 넣어 주세요.",
                                400, "INVALID_LESSON_FLOW")
        seen.add(signature)
        if label:
            step["label"] = label
        steps.append(step)
    return {"version": 1, "steps": steps}


def is_stale(value, now):
    """True when a running record was last updated more than ten minutes before now."""
    if isinstance(value, datetime):
        updated = value
    else:
        try:
            updated = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        except ValueError:
            return False
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    return (now - updated) > LESSON_FLOW_STALE_AFTER


def step_key(run_id, position):
    return hashlib.sha256(f"{run_id}:{position}".encode("utf-8")).hexdigest()[:24]


def run_key_from(raw):
    run_key = str(raw or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", run_key):
        raise IdentityError("재실행 키를 확인해 주세요.", 400, "INVALID_RUN_KEY")
    return run_key


def run_id_for(teacher_id, run_key):
    """The same teacher and run key always name the same run (idempotent run)."""
    digest = hashlib.sha256(f"{teacher_id}\n{run_key}".encode("utf-8")).hexdigest()[:40]
    return f"lfr_{digest}"


def new_run_document(run_id, teacher_id, run_key, template_id, class_id, draft, steps,
                     starts_at, due_at, now):
    return {
        "id": run_id,
        "teacher_id": teacher_id,
        "run_key": run_key,
        "template_id": template_id,
        "class_id": class_id,
        "status": "running",
        "draft": draft,
        "steps": [],
        "flow": {"version": 1, "steps": steps},
        "starts_at": starts_at,
        "due_at": due_at,
        "created_at": now,
        "updated_at": now,
    }


def run_context(run):
    """Assignment timing and draft flag a resumed run reuses from its stored record."""
    return {
        "draft": bool(run.get("draft")),
        "starts_at": run.get("starts_at"),
        "due_at": run.get("due_at"),
    }


def prior_by_position(prior):
    """Earlier step results keyed by integer position; anything else is ignored."""
    by_position = {}
    for item in prior if isinstance(prior, (list, tuple)) else []:
        if isinstance(item, dict) and type(item.get("position")) is int:
            by_position[item["position"]] = item
    return by_position


def final_status(results):
    if all(item["status"] == "created" for item in results):
        return "completed"
    if any(item["status"] == "created" for item in results):
        return "partial"
    return "failed"


def run_response(run, replayed, now):
    status = run.get("status", "running")
    interrupted = status == "running" and is_stale(run.get("updated_at"), now)
    in_progress = status == "running" and not interrupted
    return {
        "status": "interrupted" if interrupted else status,
        "run_id": run.get("id", ""),
        "template_id": run.get("template_id", ""),
        "class_id": run.get("class_id", ""),
        "draft": bool(run.get("draft")),
        "steps": run.get("steps", []),
        "error": run.get("error"),
        "replayed": replayed,
        "interrupted": interrupted,
        "in_progress": in_progress,
        "can_resume": interrupted or status in RESUMABLE_STATUSES,
    }


def run_list_entry(run, run_id, now):
    """One row of the teacher's recent runs; a stale running run shows as interrupted."""
    run["id"] = run_id
    run["created_at"] = _iso(run.get("created_at"))
    run["updated_at"] = _iso(run.get("updated_at"))
    interrupted = run.get("status") == "running" and is_stale(run.get("updated_at"), now)
    run["interrupted"] = interrupted
    run["can_resume"] = interrupted or run.get("status") in RESUMABLE_STATUSES
    if interrupted:
        run["status"] = "interrupted"
    return run
