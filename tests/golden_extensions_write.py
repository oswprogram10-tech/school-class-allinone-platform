"""Synthetic cases and a replay harness for the extensions write dispatch golden (plan 4-5, step b9).

tests/fixtures/extensions_write_golden_4_5.json was recorded from
LearningExtensionsService.write (cloud/learning_extensions.py) BEFORE that
dispatcher was split into smaller private methods, and is replayed afterwards.

``write(actor, action, payload)`` only routes: it checks the action against
WRITE_ACTIONS, checks that the payload is a dict, and hands the call to one of
the service's own handler methods or to a sub-service (points, seating,
wellbeing, adaptive, tutoring, interactive, showcase, showcase.exhibitions,
focus_mode, materials). Every handler is replaced, on one service instance and
only inside this harness, by a recording fake that writes down its name and
arguments and returns a fixed value (or raises, in the error modes). The
sub-service fakes also write down every attribute looked up on them, so the
``hasattr(self.materials, "processing_save")`` check is recorded too. The
materials fake wraps the MockMaterialsService used by the existing service
tests. Storage is the MockFirestore of those tests behind a recorder, so any
storage call made by the dispatcher itself would show up.

Every step records the ordered calls, then the result (and whether it is the
very object the handler returned) or the error that left ``write`` (kind,
status, code, message). The "branch_order" case sends the action as a str
subclass that records each ``==`` comparison made on it, so the order in which
the branches test the action is pinned as well (a count and a sha256 per
action; the full list for the last branch and for an unknown action).

The table covers every action of WRITE_ACTIONS (all of which have a branch and
vice versa) for no actor, a student, a teacher and another teacher; payload
shapes that the routing reads (package, falsy package, id, empty); payloads
that are not dicts; unknown, prefix-only, case and trailing-space variants and
read-only action names; the processing-save delegation with and without the
materials method and without a materials service; each sub-service set to
None; and every handler raising IdentityError or RuntimeError. Synthetic data
only; no emulator, network or real account.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_extensions_write import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import hashlib
import json
from pathlib import Path

from cloud.identity import IdentityError
from cloud.learning_extensions import WRITE_ACTIONS, LearningExtensionsService

try:
    from test_firebase_learning_extensions import (
        MockAssessmentService, MockFirestore, MockIdentityService, MockMaterialsService,
    )
except ImportError:
    from tests.test_firebase_learning_extensions import (
        MockAssessmentService, MockFirestore, MockIdentityService, MockMaterialsService,
    )

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "extensions_write_golden_4_5.json"

ACTORS = {
    "nobody": None,
    "student": {"id": "s_syn_1", "role": "student", "name": "합성 학생"},
    "teacher": {"id": "t_syn_1", "role": "teacher", "name": "합성 담임"},
    "other_teacher": {"id": "t_syn_2", "role": "teacher", "name": "합성 타교사"},
}

PAYLOADS = {
    "basic": lambda: {"id": "syn_1", "class_id": "class_syn", "title": "합성 제목"},
    "package": lambda: {"package": {"title": "합성 패키지", "items": [1, 2]}, "id": "syn_pkg"},
    "falsy_package": lambda: {"package": {}, "id": ""},
    "empty": lambda: {},
    "none": lambda: None,
    "list": lambda: [{"id": "syn_1"}],
    "str": lambda: "합성",
    "int": lambda: 7,
}

# Handlers write() hands calls to: the service's own methods, and sub-service methods.
SELF_METHODS = (
    "acknowledge_ai_promise", "archive_class", "archive_library", "assign_game_reflection",
    "assign_peer_pairs", "assign_remedial_task", "class_signin_link", "clone_lesson_template",
    "close_lesson", "confirm_paper_card", "create_anonymous_display", "create_course_plan",
    "create_paper_card_session", "create_privacy_request", "create_student_help_request",
    "delete_class_schedule", "delete_worksheet_annotation", "import_migration",
    "import_problem_package", "log_game_event", "moderate_peer_review", "open_lesson",
    "preview_migration", "preview_problem_package", "publish_course", "publish_problem_share",
    "record_scaffold_view", "report_peer_review", "resolve_paper_card", "respond_class_invite",
    "restore_lesson_template", "resume_lesson_flow", "review_privacy_request",
    "revoke_anonymous_display", "run_lesson_flow", "save_ai_promise", "save_class_grant",
    "save_class_schedule", "save_common_feedback", "save_lesson_flow", "save_lesson_template",
    "save_support_profile", "save_video_activity", "save_video_response", "save_voice_feedback",
    "save_worksheet_annotation", "share_lesson_template", "submit_peer_review",
    "update_course_offering", "update_help_request_status", "withdraw_problem_share",
)
SUB_SERVICES = {
    "points": ("award", "cancel_request", "decide_request", "redeem", "reset_student_records",
               "reverse_award", "save_behavior", "save_reward", "save_settings"),
    "seating": ("reset_plan", "restore_plan", "save_plan"),
    "wellbeing": ("delete_records", "save_case", "save_checkin", "save_flag", "save_grant",
                  "save_settings"),
    "adaptive": ("decide_recommendation", "launch_run", "save_path", "sync_evaluations"),
    "tutoring": ("chat", "delete_session", "review_session", "save_activity", "start_session",
                 "submit_reflection"),
    "interactive": ("assign_to_class", "clone_material", "save_material", "share_material",
                    "step_play", "unassign_from_class"),
    "showcase": ("discard_media", "moderate_comment", "move_showcase_item", "save_showcase_item",
                 "submit_comment", "update_showcase_status", "upload_chunk", "upload_complete",
                 "upload_start"),
    "focus_mode": ("end_session", "start_session"),
}
SHOWCASE_EXHIBITIONS = ("delete_exhibition", "save_exhibition", "set_cover", "update_status")
# One action per sub-service for the "sub-service is None" case.
NONE_SUB_ACTIONS = {
    "points": "class-points-settings", "seating": "seating-save",
    "wellbeing": "wellbeing-checkin-save", "adaptive": "adaptive-path-save",
    "tutoring": "ai-tutoring-activity-save", "interactive": "interactive-material-save",
    "showcase": "showcase-item-save", "focus_mode": "focus-session-start",
}
UNKNOWN_ACTIONS = (
    "", "unknown-action", "class-points", "class-points-award-x", "CLASS-POINTS-AWARD",
    "Class-Grant-Save", "class-grant-save/", "/class-grant-save", "class-grant-save ",
    " class-grant-save", "class_grant_save", "class-grants", "processing-permissions",
    "showcase-items", "focus-session-state",
)
BAD_ACTIONS = {"none": None, "int": 5, "list": ["class-grant-save"]}


def all_actions():
    return sorted(WRITE_ACTIONS)


# ---------------------------------------------------------------- recording fakes
class _Probe:
    """Holds the per-step log and the call context used to name arguments."""

    def __init__(self):
        self.log = []
        self.mode = "ok"
        self.actor = None
        self.payload = None
        self.returned = None

    def name_arg(self, value):
        if value is self.actor and value is not None:
            return "actor"
        if value is self.payload and value is not None:
            return "payload"
        if isinstance(self.payload, dict) and "package" in self.payload \
                and value is self.payload["package"] and value is not None:
            return "payload['package']"
        return "=" + json.dumps(value, ensure_ascii=False, sort_keys=True)

    def handler(self, name):
        def fake(*args, **kwargs):
            parts = [self.name_arg(arg) for arg in args]
            parts += ["%s=%s" % (key, self.name_arg(kwargs[key])) for key in sorted(kwargs)]
            self.log.append("call:%s(%s)" % (name, ", ".join(parts)))
            if self.mode == "identity_error":
                raise IdentityError("합성 오류 " + name, 409, "SYNTH_CONFLICT")
            if self.mode == "runtime_error":
                raise RuntimeError("합성 실패 " + name)
            self.returned = {"fake": name, "ok": True}
            return self.returned
        return fake


class _FakeSubService:
    """A sub-service fake: logs each attribute lookup, exposes only the listed methods."""

    def __init__(self, path, probe, methods, children=None, inner=None):
        self.__dict__["_path"] = path
        self.__dict__["_probe"] = probe
        self.__dict__["_methods"] = set(methods)
        self.__dict__["_children"] = dict(children or {})
        self.__dict__["_inner"] = inner

    def __getattr__(self, name):
        probe = self.__dict__["_probe"]
        path = self.__dict__["_path"]
        probe.log.append("attr:%s.%s" % (path, name))
        if name in self.__dict__["_children"]:
            return self.__dict__["_children"][name]
        if name in self.__dict__["_methods"]:
            return probe.handler("%s.%s" % (path, name))
        inner = self.__dict__["_inner"]
        if inner is None:
            raise AttributeError(name)
        return getattr(inner, name)


class _RecordingDb:
    def __init__(self, inner, probe):
        self._inner = inner
        self._probe = probe

    def collection(self, name):
        self._probe.log.append("db.collection:%s" % name)
        return self._inner.collection(name)

    def batch(self):
        self._probe.log.append("db.batch")
        return self._inner.batch()

    def transaction(self, *args, **kwargs):
        self._probe.log.append("db.transaction")
        return self._inner.transaction(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._inner, name)


class LoggingAction(str):
    """An action string that records every == comparison made on it (branch order probe)."""

    def __new__(cls, value, log):
        obj = super().__new__(cls, value)
        obj._log = log
        return obj

    def __eq__(self, other):
        self._log.append(str(other))
        return str.__eq__(self, other)

    def __ne__(self, other):
        self._log.append("!=" + str(other))
        return str.__ne__(self, other)

    __hash__ = str.__hash__


def build_service(probe, materials="with", none_sub=None):
    db = _RecordingDb(MockFirestore(), probe)
    identity = MockIdentityService(db)
    inner_materials = MockMaterialsService(db)
    if materials == "with":
        materials_obj = _FakeSubService("materials", probe, ("processing_save",), inner=inner_materials)
    elif materials == "without":
        materials_obj = _FakeSubService("materials", probe, (), inner=inner_materials)
    else:
        materials_obj = None
    service = LearningExtensionsService(identity, MockAssessmentService(identity), materials_obj, None, None)
    for name in SELF_METHODS:
        setattr(service, name, probe.handler("self." + name))
    for path, methods in SUB_SERVICES.items():
        children = {}
        if path == "showcase":
            children["exhibitions"] = _FakeSubService(
                "showcase.exhibitions", probe, SHOWCASE_EXHIBITIONS)
        setattr(service, path, _FakeSubService(path, probe, methods, children))
    if none_sub:
        setattr(service, none_sub, None)
    return service


# ---------------------------------------------------------------- cases
def CASES():
    cases = []

    def add(name, steps):
        cases.append({"name": name, "steps": steps})

    def step(actor, action, payload="basic", **extra):
        out = {"actor": actor, "action": action, "payload": payload}
        out.update(extra)
        return out

    actions = all_actions()
    for actor in ACTORS:
        add("actions_" + actor, [step(actor, action) for action in actions])
    for shape in ("package", "falsy_package", "empty"):
        add("payload_" + shape, [step("teacher", action, shape) for action in actions])
    add("payload_not_dict", [step("teacher", action, "none") for action in actions]
        + [step(actor, action, shape)
           for actor in ("nobody", "student")
           for action in ("class-grant-save", "package-preview", "class-points-award", "processing-save")
           for shape in ("none", "list", "str", "int")])
    add("unknown_actions", [step(actor, action, shape)
                            for action in UNKNOWN_ACTIONS
                            for actor, shape in (("teacher", "basic"), ("nobody", "none"))])
    add("bad_action_types", [step("teacher", "$" + kind, "basic") for kind in BAD_ACTIONS]
        + [step("teacher", "$" + kind, "none") for kind in BAD_ACTIONS])
    add("processing_save_materials", [
        step(actor, "processing-save", shape, materials=materials)
        for materials in ("with", "without", "none")
        for actor, shape in (("teacher", "basic"), ("student", "empty"), ("nobody", "basic"))])
    add("sub_service_none", [step("teacher", action, none_sub=path)
                             for path, action in NONE_SUB_ACTIONS.items()])
    add("handler_identity_error", [step("teacher", action, mode="identity_error") for action in actions])
    add("handler_runtime_error", [step("student", action, mode="runtime_error") for action in actions])
    add("branch_order", [step("teacher", action, probe_order=True) for action in actions]
        + [step("teacher", "unknown-action", probe_order=True),
           step("teacher", "class-grant-save", "none", probe_order=True)])
    return cases


def _action_value(name):
    if name.startswith("$"):
        return BAD_ACTIONS[name[1:]]
    return name


def run_step(args):
    probe = _Probe()
    service = build_service(probe, args.get("materials", "with"), args.get("none_sub"))
    probe.mode = args.get("mode", "ok")
    actor = ACTORS[args["actor"]]
    payload = PAYLOADS[args["payload"]]()
    probe.actor, probe.payload = actor, payload
    order = []
    action = _action_value(args["action"])
    if args.get("probe_order"):
        action = LoggingAction(action, order)
    out = {}
    try:
        result = service.write(actor, action, payload)
    except IdentityError as exc:
        out["error"] = {"kind": "IdentityError", "status": exc.status, "code": exc.code, "message": str(exc)}
    except Exception as exc:  # noqa: BLE001 - the golden records any escaping exception
        out["exception"] = {"kind": type(exc).__name__, "message": str(exc)}
    else:
        out["result"] = json.loads(json.dumps(result, ensure_ascii=False))
        out["same_object"] = result is probe.returned and result is not None
    out["calls"] = probe.log
    if args.get("probe_order"):
        joined = "\n".join(order)
        out["compare_count"] = len(order)
        out["compare_sha256"] = hashlib.sha256(joined.encode("utf-8")).hexdigest()
        if args["action"] in ("processing-save", "unknown-action") or args["payload"] == "none":
            out["compare_order"] = order
    return out


def run_case(case):
    return [run_step(args) for args in case["steps"]]


# ---------------------------------------------------------------- recording (pre-split code only)
def _check_handler_lists():
    """Pre-split only: the fakes above must cover exactly what write() calls."""
    import ast
    import inspect
    import textwrap
    tree = ast.parse(textwrap.dedent(inspect.getsource(LearningExtensionsService.write)))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            parts, cur = [], node.func
            while isinstance(cur, ast.Attribute):
                parts.append(cur.attr)
                cur = cur.value
            if isinstance(cur, ast.Name) and cur.id == "self":
                found.add(".".join(reversed(parts)))
    expected = set(SELF_METHODS) | {"%s.%s" % (p, m) for p, ms in SUB_SERVICES.items() for m in ms}
    expected |= {"showcase.exhibitions." + m for m in SHOWCASE_EXHIBITIONS} | {"materials.processing_save"}
    assert found == expected, (sorted(found - expected), sorted(expected - found))


def trace_unvisited_lines():
    """Pre-split only: run every case under a line tracer; return write() lines never run."""
    import inspect
    import sys
    code = LearningExtensionsService.write.__code__
    lines, start = inspect.getsourcelines(LearningExtensionsService.write)
    seen = set()

    def tracer(frame, event, arg):
        if frame.f_code is code:
            if event == "line":
                seen.add(frame.f_lineno)
            return tracer
        return None

    sys.settrace(tracer)
    try:
        for case in CASES():
            run_case(case)
    finally:
        sys.settrace(None)
    missing = []
    for offset, text in enumerate(lines[1:], start=start + 1):
        stripped = text.strip()
        if stripped and not stripped.startswith("#") and offset not in seen:
            missing.append((offset, stripped))
    return missing


def steps_sha256(steps):
    """The fixture keeps a digest of each case's step arguments; CASES() rebuilds them."""
    text = json.dumps(steps, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def expected_steps(data, case):
    """Expand a recorded case: each step points at one entry of the shared outcome table."""
    return [data["outcomes"][index] for index in case["expected"]]


def record():
    _check_handler_lists()
    outcomes, index_of, cases = [], {}, []
    for case in CASES():
        indexes = []
        for out in run_case(case):
            key = json.dumps(out, ensure_ascii=False, sort_keys=True)
            if key not in index_of:
                index_of[key] = len(outcomes)
                outcomes.append(out)
            indexes.append(index_of[key])
        cases.append({"name": case["name"], "steps_sha256": steps_sha256(case["steps"]),
                      "expected": indexes})
    data = {"source": "cloud/learning_extensions.py LearningExtensionsService.write (pre-split)",
            "write_actions": all_actions(), "cases": cases, "outcomes": outcomes}
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    def one(value):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    lines = ['{"source":%s,' % one(data["source"]), '"write_actions":%s,' % one(data["write_actions"]),
             '"cases":[']
    lines += [one(case) + ("," if i + 1 < len(cases) else "") for i, case in enumerate(cases)]
    lines += ['],', '"outcomes":[']
    lines += [one(out) + ("," if i + 1 < len(outcomes) else "") for i, out in enumerate(outcomes)]
    lines += [']}']
    assert json.loads("\n".join(lines)) == data
    FIXTURE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    missing = trace_unvisited_lines()
    print("steps", sum(len(c["steps"]) for c in CASES()), "outcomes", len(outcomes),
          "bytes", FIXTURE.stat().st_size, "unvisited write() lines", missing)

