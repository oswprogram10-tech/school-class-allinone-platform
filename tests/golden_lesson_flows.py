"""Synthetic cases and a replay harness for the lesson-flow golden (W3 step 3).

The same builders and harness recorded tests/fixtures/lesson_flows_golden_w3.json
from LearningExtensionsService before the pure lesson-flow rules moved, and
replay it afterwards. Every case runs through the service methods with
in-memory fakes for storage, transactions, class authorization, the assignment,
inquiry and game services, audit and the clock. Each case records the result,
the ordered writes to storage and every call into another service, so a move
that adds a duplicate assignment or game room, or changes when a step is
persisted, fails. Synthetic data only; no Firestore, network or real records.
"""
import copy
import hashlib
import json
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest import mock

from cloud import learning_ext_lesson_flow as le
from cloud.identity import IdentityError
from cloud.learning_extensions import LearningExtensionsService

FIXED_NOW = datetime(2026, 11, 10, 1, 0, tzinfo=timezone.utc)
TEACHER = {"id": "t_golden", "role": "teacher"}
OTHER_TEACHER = {"id": "t_other", "role": "teacher"}
STUDENT = {"id": "s_golden", "role": "student"}
ACTORS = {"teacher": TEACHER, "other": OTHER_TEACHER, "student": STUDENT, "none": None}
OWNER_ID = "t_owner"

PROBLEMS = {
    "p_own": {"author_id": TEACHER["id"], "status": "active"},
    "p_own2": {"author_id": TEACHER["id"]},
    "p_owner": {"author_id": OWNER_ID, "status": "active"},
    "p_other": {"author_id": OTHER_TEACHER["id"], "status": "active"},
    "p_arch": {"author_id": TEACHER["id"], "status": "archived"},
    "p_bad": {"author_id": TEACHER["id"]},
    "p_boom": {"author_id": TEACHER["id"]},
}
ACTIVITIES = {
    "a_own": {"teacher_id": TEACHER["id"]},
    "a_owner": {"teacher_id": OWNER_ID},
    "a_other": {"teacher_id": OTHER_TEACHER["id"]},
    "a_bad": {"teacher_id": TEACHER["id"]},
}


class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW if tz is not None else FIXED_NOW.replace(tzinfo=None)


def _default(value):
    if isinstance(value, datetime):
        return {"$datetime": value.isoformat()}
    raise TypeError(type(value).__name__)


def jsonable(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=_default))


def decode(value):
    """Case args spell datetimes as {"$dt": iso} or {"$ago": minutes} (relative to FIXED_NOW)."""
    if isinstance(value, dict):
        if set(value) == {"$dt"}:
            return datetime.fromisoformat(value["$dt"])
        if set(value) == {"$ago"}:
            return FIXED_NOW - timedelta(minutes=value["$ago"])
        return {key: decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [decode(item) for item in value]
    return value


def capture(function):
    try:
        return {"result": jsonable(function())}
    except IdentityError as error:
        return {"error": {"status": error.status, "code": error.code, "message": str(error)}}
    except Exception as error:  # Record non-contract exceptions too, so moves keep them.
        return {"exception": type(error).__name__, "message": str(error)}


def run_id_for(teacher_id, run_key):
    return "lfr_" + hashlib.sha256(f"{teacher_id}\n{run_key}".encode("utf-8")).hexdigest()[:40]


# ---------------------------------------------------------------- storage fakes
class _Snap:
    def __init__(self, doc_id, data):
        self.id, self._data = doc_id, data
        self.exists = data is not None

    def to_dict(self):
        return copy.deepcopy(self._data)


class _Ref:
    def __init__(self, db, collection, doc_id):
        self.db, self.collection, self.id = db, collection, doc_id

    def get(self, transaction=None):
        self.db.log("get" if transaction is None else "tx_get", self.collection, self.id)
        return _Snap(self.id, self.db.docs.get((self.collection, self.id)))

    def create(self, record):
        key = (self.collection, self.id)
        if key in self.db.docs:
            self.db.log("create_conflict", self.collection, self.id)
            raise RuntimeError("409 already exists")
        self.db.docs[key] = copy.deepcopy(record)
        self.db.log("create", self.collection, self.id, record)

    def update(self, fields, op="update"):
        if self.collection == "lessonFlowRuns" and op == "update":
            self.db.run_updates += 1
            if self.db.run_updates == self.db.fail_update_on:
                self.db.log("update_failed", self.collection, self.id, fields)
                raise RuntimeError("synthetic storage failure")
        self.db.docs.setdefault((self.collection, self.id), {}).update(copy.deepcopy(fields))
        self.db.log(op, self.collection, self.id, fields)


class _Query:
    def __init__(self, db, collection, filters=(), order=None, limit=None):
        self.db, self.collection, self.filters = db, collection, list(filters)
        self.order, self.max = order, limit

    def where(self, field, op, value):
        assert op == "=="
        return _Query(self.db, self.collection, self.filters + [(field, value)], self.order, self.max)

    def order_by(self, field, direction=None):
        return _Query(self.db, self.collection, self.filters, (field, direction), self.max)

    def limit(self, count):
        return _Query(self.db, self.collection, self.filters, self.order, count)

    def stream(self):
        self.db.log("query", self.collection, None, {"filters": self.filters, "order": self.order,
                                                      "limit": self.max})
        rows = [(doc_id, data) for (name, doc_id), data in sorted(self.db.docs.items())
                if name == self.collection and all(data.get(f) == v for f, v in self.filters)]
        if self.order:
            field, direction = self.order
            rows.sort(key=lambda row: (str(row[1].get(field)), row[0]),
                      reverse=direction == "DESCENDING")
        return [_Snap(doc_id, data) for doc_id, data in rows[: self.max]]


class _Collection(_Query):
    def __init__(self, db, name):
        super().__init__(db, name)

    def document(self, doc_id):
        return _Ref(self.db, self.collection, doc_id)


class _Transaction:
    def __init__(self, db):
        self.db = db

    def update(self, ref, fields):
        ref.update(fields, op="tx_update")


class FakeDB:
    def __init__(self, docs=None, fail_update_on=None):
        self.docs = {}
        for collection, rows in (docs or {}).items():
            for doc_id, data in rows.items():
                self.docs[(collection, doc_id)] = copy.deepcopy(data)
        self.events, self.run_updates, self.fail_update_on = [], 0, fail_update_on

    def log(self, op, collection, doc_id, data=None):
        event = [op, collection, doc_id]
        if data is not None:
            event.append(copy.deepcopy(data))
        self.events.append(event)

    def collection(self, name):
        return _Collection(self, name)

    def transaction(self):
        return _Transaction(self)


# ---------------------------------------------------------------- service fakes
def _fail(table, key, calls, label):
    mode = (table or {}).get(key)
    if mode == "identity":
        raise IdentityError(f"{label} 거부: {key}", 403, "SYNTHETIC_DENIED")
    if mode == "runtime":
        raise RuntimeError(f"{label} 오류: {key}")
    if mode == "empty":
        raise RuntimeError("")
    return mode


class FakeIdentity:
    def __init__(self, calls, denied):
        self.calls, self.denied = calls, set(denied or ())

    def authorize_teacher_class(self, uid, class_id, action=None):
        self.calls.append(["authorize_teacher_class", uid, class_id, action])
        if class_id in self.denied:
            raise IdentityError("학급 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")

    @staticmethod
    def _transactional(function):
        return function


class FakeAssessment:
    def __init__(self, calls, fail):
        self.calls, self.fail = calls, fail

    def create_assignment(self, actor, payload):
        self.calls.append(["create_assignment", payload])
        _fail(self.fail, payload["problem_id"], self.calls, "과제")
        return {"id": f"asg_{len(self.calls)}"}


class FakeInquiry:
    def __init__(self, calls, fail):
        self.calls, self.fail = calls, fail

    def clone_activity(self, actor, activity_id, target_class_id=None):
        self.calls.append(["clone_activity", activity_id, target_class_id])
        _fail(self.fail, activity_id, self.calls, "탐구")
        return {"id": f"inq_{len(self.calls)}", "entry_code": f"E{len(self.calls)}",
                "class_id": target_class_id}


class FakeGame:
    def __init__(self, calls, fail):
        self.calls, self.fail = calls, fail

    def start_game(self, actor, game_id, options):
        self.calls.append(["start_game", game_id, options])
        mode = _fail(self.fail, game_id, self.calls, "게임")
        if mode == "no_room":
            return {"run_id": "gr_without_room"}
        if mode == "code_only":
            return {"code": f"C{len(self.calls)}"}
        return {"room_code": f"R{len(self.calls)}", "run_id": f"gr_{len(self.calls)}"}


def new_service(config):
    calls = []
    fail = config.get("fail") or {}
    service = object.__new__(LearningExtensionsService)
    service.db = FakeDB(decode(config.get("docs") or {}), config.get("fail_update_on"))
    service.identity = FakeIdentity(calls, config.get("denied_classes"))
    service.assessment = FakeAssessment(calls, fail.get("assignment"))
    providers = config.get("providers") or {}
    inquiry = FakeInquiry(calls, fail.get("inquiry"))
    game = FakeGame(calls, fail.get("game"))
    service.inquiry_service_provider = (lambda: inquiry) if providers.get("inquiry", True) else None
    service.game_service_provider = (lambda: game) if providers.get("game", True) else None
    service.audits = []
    service._create_audit = lambda *args, **kwargs: service.audits.append(jsonable([args, kwargs]))
    service._teacher_uid = lambda actor: "uid_" + service._teacher(actor)

    def assign_game_reflection(actor, payload):
        calls.append(["assign_game_reflection", payload])
        _fail(fail.get("reflection"), payload["game_id"], calls, "성찰")
        return {"assignment_id": f"gref_{len(calls)}", "problem_id": "p_ref_" + payload["game_id"]}
    service.assign_game_reflection = assign_game_reflection

    template = decode(config.get("template"))

    def get_lesson_template(actor, template_id):
        calls.append(["get_lesson_template", template_id])
        service._teacher(actor)
        if template is None or template_id != template.get("id"):
            raise IdentityError("수업 템플릿을 찾을 수 없습니다.", 404, "LESSON_TEMPLATE_NOT_FOUND")
        return copy.deepcopy(template)
    service.get_lesson_template = get_lesson_template

    def lesson_template_access(actor, template_id, edit=False):
        calls.append(["_lesson_template_access", template_id, edit])
        if template is None or template_id != template.get("id"):
            raise IdentityError("수업 템플릿을 찾을 수 없습니다.", 404, "LESSON_TEMPLATE_NOT_FOUND")
        return copy.deepcopy(template), config.get("role", "owner"), None
    service._lesson_template_access = lesson_template_access
    service._lesson_template_snapshot = lambda *args: calls.append(["_lesson_template_snapshot", *args])
    return service, calls


@contextmanager
def fixed_clock():
    with mock.patch.object(le, "datetime", FixedDatetime):
        yield


def _base_docs():
    return {"problems": copy.deepcopy(PROBLEMS), "inquiryActivities": copy.deepcopy(ACTIVITIES)}


def run_case(kind, args):
    with fixed_clock():
        return _run_case(kind, copy.deepcopy(args))


def _run_case(kind, args):
    if kind == "normalize":
        service, calls = new_service({"docs": _base_docs()})
        outcome = capture(lambda: service._normalize_lesson_flow(
            TEACHER["id"], decode(args["raw"]), owner_id=args.get("owner_id")))
        outcome["reads"] = jsonable(service.db.events)
        return outcome
    if kind == "stale":
        service, _ = new_service({})
        return capture(lambda: service._lesson_flow_stale(decode(args["value"])))
    if kind == "step_key":
        service, _ = new_service({})
        return capture(lambda: service._lesson_flow_step_key(args["run_id"], args["position"]))
    if kind == "response":
        service, _ = new_service({})
        return capture(lambda: service._lesson_flow_run_response(decode(args["run"]), args["replayed"]))

    config = args.get("config") or {}
    docs = _base_docs()
    for collection, rows in (config.get("docs") or {}).items():
        docs.setdefault(collection, {}).update(rows)
    run_docs = config.get("runs_by_key") or {}
    for run_key, run in run_docs.items():
        teacher_id = run.get("teacher_id", TEACHER["id"])
        docs.setdefault("lessonFlowRuns", {})[run_id_for(teacher_id, run_key)] = run
    config = dict(config, docs=docs)
    service, calls = new_service(config)
    actor = ACTORS[args.get("actor", "teacher")]
    payload = decode(args.get("payload"))
    method = {
        "save": lambda: service.save_lesson_flow(actor, payload),
        "list": lambda: service.list_lesson_flow_runs(actor, args.get("template_id")),
        "run": lambda: service.run_lesson_flow(actor, payload),
        "resume": lambda: service.resume_lesson_flow(actor, payload),
    }[kind]
    outcome = capture(method)
    outcome["writes"] = jsonable([event for event in service.db.events
                                  if event[0] not in {"get", "tx_get", "query"}])
    outcome["calls"] = jsonable(calls)
    outcome["audits"] = service.audits
    return outcome


# ---------------------------------------------------------------- case builders
def _assignment(problem_id, label=None):
    step = {"kind": "assignment", "problem_id": problem_id}
    if label is not None:
        step["label"] = label
    return step


def _inquiry(activity_id, label=None):
    step = {"kind": "inquiry", "activity_id": activity_id}
    if label is not None:
        step["label"] = label
    return step


def _game(game_id, reflection=None, launch=None, label=None):
    step = {"kind": "game", "game_id": game_id}
    if reflection is not None:
        step["reflection_problem_id"] = reflection
    if launch is not None:
        step["launch_room"] = launch
    if label is not None:
        step["label"] = label
    return step


def _template(steps, template_id="tpl_1"):
    return {"id": template_id, "created_by": TEACHER["id"], "revision": 3,
            "flow": {"version": 1, "steps": steps}}


def _run_payload(run_key="key-1", **extra):
    payload = {"id": "tpl_1", "class_id": "class_a", "run_key": run_key}
    payload.update(extra)
    return payload


def _stored_run(status, steps_done, flow_steps, updated_ago=1, **extra):
    run = {"teacher_id": TEACHER["id"], "template_id": "tpl_1", "class_id": "class_a",
           "status": status, "draft": False, "steps": steps_done,
           "flow": {"version": 1, "steps": flow_steps},
           "starts_at": None, "due_at": None,
           "created_at": {"$ago": 30}, "updated_at": {"$ago": updated_ago}}
    run.update(extra)
    return run


def CASE_BUILDERS():
    cases = []

    def add(kind, name, args):
        cases.append((kind, name, args))

    # -- flow normalization (shape and source ownership, in step order)
    raw_cases = {
        "none": None,
        "empty_dict": {},
        "list_not_dict": [],
        "string": "flow",
        "steps_none": {"steps": None},
        "steps_dict": {"steps": {"kind": "assignment"}},
        "steps_string": {"steps": "abc"},
        "max_steps": {"steps": [_game(f"g_{i}") for i in range(12)]},
        "too_many_steps": {"steps": [_game(f"g_{i}") for i in range(13)]},
        "step_not_dict": {"steps": [_assignment("p_own"), "x"]},
        "bad_kind": {"steps": [{"kind": "video"}]},
        "kind_whitespace": {"steps": [{"kind": " assignment ", "problem_id": "p_own"}]},
        "kind_missing": {"steps": [{}]},
        "label_101": {"steps": [_assignment("p_own", "가" * 101)]},
        "label_100_trimmed": {"steps": [_assignment("p_own", "  " + "가" * 100 + "  ")]},
        "label_blank": {"steps": [_assignment("p_own", "   ")]},
        "label_number": {"steps": [_assignment("p_own", 7)]},
        "assignment_own": {"steps": [_assignment("p_own", "도입")]},
        "assignment_no_status": {"steps": [_assignment("p_own2")]},
        "assignment_other": {"steps": [_assignment("p_other")]},
        "assignment_archived": {"steps": [_assignment("p_arch")]},
        "assignment_missing": {"steps": [_assignment("p_missing")]},
        "assignment_id_missing": {"steps": [{"kind": "assignment"}]},
        "assignment_id_blank": {"steps": [{"kind": "assignment", "problem_id": "  "}]},
        "assignment_id_long": {"steps": [_assignment("p" * 129)]},
        "assignment_id_number": {"steps": [{"kind": "assignment", "problem_id": 5}]},
        "assignment_id_padded": {"steps": [_assignment("  p_own  ")]},
        "inquiry_own": {"steps": [_inquiry("a_own", "탐구")]},
        "inquiry_other": {"steps": [_inquiry("a_other")]},
        "inquiry_missing": {"steps": [_inquiry("a_missing")]},
        "inquiry_id_missing": {"steps": [{"kind": "inquiry"}]},
        "game_plain": {"steps": [_game("g_1")]},
        "game_reflection_own": {"steps": [_game("g_1", reflection="p_own")]},
        "game_reflection_blank": {"steps": [_game("g_1", reflection="   ")]},
        "game_reflection_other": {"steps": [_game("g_1", reflection="p_other")]},
        "game_reflection_archived": {"steps": [_game("g_1", reflection="p_arch")]},
        "game_reflection_long": {"steps": [_game("g_1", reflection="r" * 129)]},
        "game_launch_true": {"steps": [_game("g_1", launch=True)]},
        "game_launch_truthy_string": {"steps": [_game("g_1", launch="yes")]},
        "game_id_missing": {"steps": [{"kind": "game"}]},
        "duplicate_assignment": {"steps": [_assignment("p_own"), _assignment("p_own")]},
        "duplicate_inquiry": {"steps": [_inquiry("a_own"), _inquiry("a_own")]},
        "duplicate_game_same_reflection": {"steps": [_game("g_1", "p_own"), _game("g_1", "p_own")]},
        "same_game_different_reflection": {"steps": [_game("g_1"), _game("g_1", "p_own")]},
        "same_id_different_kinds": {"steps": [_assignment("p_own"), _game("p_own")]},
        "error_order_bad_kind_after_denied": {"steps": [_assignment("p_other"), {"kind": "x"}]},
        "error_order_denied_after_bad_kind": {"steps": [{"kind": "x"}, _assignment("p_other")]},
        "mixed_ok": {"steps": [_assignment("p_own", "1"), _inquiry("a_own"), _game("g_1", "p_own2", True, "게임")]},
        "extra_fields_dropped": {"steps": [dict(_assignment("p_own"), secret="x", activity_id="a")], "version": 9},
    }
    for name, raw in raw_cases.items():
        add("normalize", name, {"raw": raw})
    for name, raw in {
        "owner_problem_allowed": {"steps": [_assignment("p_owner")]},
        "owner_activity_allowed": {"steps": [_inquiry("a_owner")]},
        "owner_reflection_allowed": {"steps": [_game("g_1", reflection="p_owner")]},
        "owner_other_still_denied": {"steps": [_assignment("p_other")]},
        "own_still_allowed": {"steps": [_assignment("p_own")]},
    }.items():
        add("normalize", "with_owner:" + name, {"raw": raw, "owner_id": OWNER_ID})

    # -- stale check (10 minutes, any parseable value)
    for name, value in {
        "aware_9m": {"$ago": 9}, "aware_10m": {"$ago": 10}, "aware_11m": {"$ago": 11},
        "iso_z_11m": (FIXED_NOW - timedelta(minutes=11)).isoformat().replace("+00:00", "Z"),
        "iso_naive_11m": (FIXED_NOW - timedelta(minutes=11)).replace(tzinfo=None).isoformat(),
        "iso_naive_5m": (FIXED_NOW - timedelta(minutes=5)).replace(tzinfo=None).isoformat(),
        "iso_offset": "2026-11-10T09:55:00+09:00",
        "future": {"$ago": -30},
        "none": None, "empty": "", "garbage": "not-a-date", "number": 12345,
        "naive_dt_11m": {"$dt": (FIXED_NOW - timedelta(minutes=11)).replace(tzinfo=None).isoformat()},
    }.items():
        add("stale", name, {"value": value})

    for run_id, position in (("lfr_a", 0), ("lfr_a", 1), ("lfr_b", 0), ("", 3), ("lfr_한글", 11)):
        add("step_key", f"{run_id}:{position}", {"run_id": run_id, "position": position})

    # -- response shape
    for name, run, replayed in (
        ("empty", {}, False),
        ("running_fresh", {"id": "r1", "status": "running", "updated_at": {"$ago": 1}}, False),
        ("running_stale", {"id": "r1", "status": "running", "updated_at": {"$ago": 20}}, True),
        ("running_no_updated", {"id": "r1", "status": "running"}, False),
        ("completed", {"id": "r1", "template_id": "t", "class_id": "c", "draft": 1,
                       "steps": [{"status": "created"}], "status": "completed"}, True),
        ("partial", {"id": "r1", "status": "partial", "error": "x"}, False),
        ("failed", {"id": "r1", "status": "failed", "error": "boom"}, False),
        ("unknown", {"id": "r1", "status": "weird", "draft": None}, False),
    ):
        add("response", name, {"run": run, "replayed": replayed})

    # -- save (template access, normalization, revision, snapshot, audit)
    add("save", "ok", {"payload": {"id": "tpl_1", "flow": {"steps": [_assignment("p_own")]}},
                       "config": {"template": _template([])}})
    add("save", "owner_sources_for_coeditor", {
        "payload": {"id": "tpl_1", "flow": {"steps": [_assignment("p_owner"), _inquiry("a_owner")]}},
        "config": {"template": dict(_template([]), created_by=OWNER_ID, revision=None), "role": "editor"}})
    add("save", "empty_flow", {"payload": {"id": "tpl_1"}, "config": {"template": _template([])}})
    add("save", "denied_source", {"payload": {"id": "tpl_1", "flow": {"steps": [_assignment("p_other")]}},
                                  "config": {"template": _template([])}})
    add("save", "missing_template", {"payload": {"id": "tpl_x", "flow": {}}, "config": {"template": _template([])}})
    add("save", "bad_id", {"payload": {"id": ""}, "config": {"template": _template([])}})
    add("save", "student", {"actor": "student", "payload": {"id": "tpl_1"}, "config": {"template": _template([])}})

    # -- list (teacher filter, template filter, interrupted/can_resume)
    listed = {"lessonFlowRuns": {
        "r_fresh": {"teacher_id": TEACHER["id"], "template_id": "tpl_1", "status": "running",
                    "created_at": {"$ago": 5}, "updated_at": {"$ago": 1}},
        "r_stale": {"teacher_id": TEACHER["id"], "template_id": "tpl_1", "status": "running",
                    "created_at": {"$ago": 40}, "updated_at": {"$ago": 30}},
        "r_partial": {"teacher_id": TEACHER["id"], "template_id": "tpl_2", "status": "partial",
                      "created_at": {"$ago": 50}, "updated_at": {"$ago": 45}},
        "r_failed": {"teacher_id": TEACHER["id"], "template_id": "tpl_2", "status": "failed",
                     "created_at": {"$ago": 60}, "updated_at": {"$ago": 59}},
        "r_done": {"teacher_id": TEACHER["id"], "template_id": "tpl_1", "status": "completed",
                   "created_at": {"$ago": 70}, "updated_at": {"$ago": 69}},
        "r_other": {"teacher_id": OTHER_TEACHER["id"], "template_id": "tpl_1", "status": "failed",
                    "created_at": {"$ago": 3}, "updated_at": {"$ago": 3}},
    }}
    add("list", "all", {"config": {"docs": listed}})
    add("list", "by_template", {"template_id": "tpl_1", "config": {"docs": listed}})
    add("list", "bad_template_id", {"template_id": "x" * 129, "config": {"docs": listed}})
    add("list", "student", {"actor": "student", "config": {"docs": listed}})
    add("list", "none", {"config": {}})

    # -- run
    mixed = [_assignment("p_own", "도입"), _inquiry("a_own"), _game("g_1", reflection="p_own2"),
             _game("g_2"), _game("g_3", launch=True, label="방")]
    add("run", "all_steps_created", {"payload": _run_payload(starts_at="2026-11-11T09:00:00+09:00",
                                                             due_at="2026-11-12T09:00:00+09:00"),
                                     "config": {"template": _template(mixed)}})
    add("run", "draft_true", {"payload": _run_payload(draft=True), "config": {"template": _template(mixed[:2])}})
    add("run", "draft_truthy_not_true", {"payload": _run_payload(draft="yes"),
                                         "config": {"template": _template(mixed[:1])}})
    add("run", "partial_assignment_identity_error", {
        "payload": _run_payload(), "config": {"template": _template([_assignment("p_own"), _assignment("p_bad")]),
                                              "fail": {"assignment": {"p_bad": "identity"}}}})
    add("run", "partial_runtime_error", {
        "payload": _run_payload(), "config": {"template": _template([_assignment("p_bad"), _inquiry("a_own")]),
                                              "fail": {"assignment": {"p_bad": "runtime"}}}})
    add("run", "failed_all", {
        "payload": _run_payload(), "config": {"template": _template([_assignment("p_bad"), _inquiry("a_bad")]),
                                              "fail": {"assignment": {"p_bad": "runtime"},
                                                       "inquiry": {"a_bad": "identity"}}}})
    add("run", "empty_error_message", {
        "payload": _run_payload(), "config": {"template": _template([_assignment("p_bad")]),
                                              "fail": {"assignment": {"p_bad": "empty"}}}})
    add("run", "inquiry_provider_missing", {
        "payload": _run_payload(), "config": {"template": _template([_inquiry("a_own"), _assignment("p_own")]),
                                              "providers": {"inquiry": False}}})
    add("run", "game_room_launch_ok", {
        "payload": _run_payload(), "config": {"template": _template([_game("g_1", reflection="p_own", launch=True)])}})
    add("run", "game_room_code_only", {
        "payload": _run_payload(), "config": {"template": _template([_game("g_c", launch=True)]),
                                              "fail": {"game": {"g_c": "code_only"}}}})
    add("run", "game_room_blocked_identity", {
        "payload": _run_payload(), "config": {"template": _template([_game("g_x", launch=True), _assignment("p_own")]),
                                              "fail": {"game": {"g_x": "identity"}}}})
    add("run", "game_room_no_code", {
        "payload": _run_payload(), "config": {"template": _template([_game("g_x", launch=True)]),
                                              "fail": {"game": {"g_x": "no_room"}}}})
    add("run", "game_room_runtime_failure", {
        "payload": _run_payload(), "config": {"template": _template([_game("g_x", launch=True)]),
                                              "fail": {"game": {"g_x": "runtime"}}}})
    add("run", "game_room_empty_runtime_failure", {
        "payload": _run_payload(), "config": {"template": _template([_game("g_x", launch=True)]),
                                              "fail": {"game": {"g_x": "empty"}}}})
    add("run", "game_service_missing", {
        "payload": _run_payload(), "config": {"template": _template([_game("g_1", launch=True)]),
                                              "providers": {"game": False}}})
    add("run", "room_opened_then_reflection_failed", {
        "payload": _run_payload(), "config": {"template": _template([_game("g_1", reflection="p_bad", launch=True)]),
                                              "fail": {"assignment": {"p_bad": "runtime"}}}})
    add("run", "room_opened_then_builtin_reflection_failed", {
        "payload": _run_payload(), "config": {"template": _template([_game("g_r", launch=True, label="L")]),
                                              "fail": {"reflection": {"g_r": "identity"}}}})
    add("run", "replay_same_key", {
        "payload": _run_payload("again"),
        "config": {"template": _template(mixed),
                   "runs_by_key": {"again": _stored_run("completed", [{"status": "created", "position": 0}],
                                                         [_assignment("p_own")], id="ignored")}}})
    add("run", "replay_running_fresh", {
        "payload": _run_payload("busy"),
        "config": {"template": _template(mixed),
                   "runs_by_key": {"busy": _stored_run("running", [], [_assignment("p_own")])}}})
    add("run", "storage_failure_mid_run", {
        "payload": _run_payload(), "config": {"template": _template([_assignment("p_own"), _assignment("p_own2")]),
                                              "fail_update_on": 2}})
    add("run", "storage_failure_after_room", {
        "payload": _run_payload(), "config": {"template": _template([_game("g_1", launch=True)]),
                                              "fail_update_on": 1}})
    add("run", "storage_failure_final_update", {
        "payload": _run_payload(), "config": {"template": _template([_assignment("p_own")]),
                                              "fail_update_on": 2}})
    for name, payload in {
        "bad_run_key_missing": _run_payload(""),
        "bad_run_key_chars": _run_payload("a b"),
        "bad_run_key_long": _run_payload("k" * 129),
        "run_key_max": _run_payload("k" * 128),
        "run_key_trimmed": _run_payload("  key-2  "),
        "bad_dates_order": _run_payload(starts_at="2026-11-12T00:00:00", due_at="2026-11-11T00:00:00"),
        "equal_dates": _run_payload(starts_at="2026-11-12T00:00:00", due_at="2026-11-12T00:00:00"),
        "bad_start": _run_payload(starts_at="tomorrow"),
        "missing_class": {"id": "tpl_1", "run_key": "k"},
        "missing_template_id": {"class_id": "class_a", "run_key": "k"},
        "unknown_template": dict(_run_payload(), id="tpl_x"),
    }.items():
        add("run", name, {"payload": payload, "config": {"template": _template(mixed[:1])}})
    add("run", "empty_flow", {"payload": _run_payload(), "config": {"template": _template([])}})
    add("run", "template_without_flow", {"payload": _run_payload(),
                                         "config": {"template": {"id": "tpl_1", "created_by": TEACHER["id"]}}})
    add("run", "class_denied", {"payload": _run_payload(), "config": {"template": _template(mixed[:1]),
                                                                       "denied_classes": ["class_a"]}})
    add("run", "student", {"actor": "student", "payload": _run_payload(),
                           "config": {"template": _template(mixed[:1])}})

    # -- resume
    steps3 = [_assignment("p_own"), _game("g_1", reflection="p_bad", launch=True), _inquiry("a_own")]
    done0 = {"kind": "assignment", "status": "created", "position": 0, "assignment_id": "asg_old",
             "problem_id": "p_own"}
    room1 = {"kind": "game", "status": "partial", "position": 1, "step_key": "k1", "game_id": "g_1",
             "room_code": "R_old", "game_run_id": "gr_old"}
    failed1 = {"kind": "game", "status": "failed", "position": 1, "error": "x", "game_id": "g_1",
               "room_code": "R_old", "game_run_id": "gr_old"}
    failed2 = {"kind": "inquiry", "status": "failed", "position": 2, "error": "y"}

    def resume(name, run, actor="teacher", **config):
        docs = {"lessonFlowRuns": {"lfr_r": run}} if run is not None else {}
        add("resume", name, {"actor": actor, "payload": {"run_id": "lfr_r"},
                             "config": dict(config, docs=docs)})

    resume("partial_reuses_room_and_skips_created", _stored_run("partial", [done0, failed1, failed2], steps3))
    resume("interrupted_running_with_partial_room", _stored_run("running", [done0, room1], steps3, updated_ago=11))
    resume("running_fresh_not_claimed", _stored_run("running", [done0], steps3, updated_ago=2))
    resume("completed_not_rerun", _stored_run("completed", [done0], steps3[:1]))
    resume("failed_reruns_all", _stored_run("failed", [failed2], [_inquiry("a_own")], draft=True,
                                            starts_at="2026-11-11T09:00:00", due_at="2026-11-12T09:00:00"))
    resume("failed_still_failing", _stored_run("failed", [], [_assignment("p_bad")]),
           fail={"assignment": {"p_bad": "runtime"}})
    resume("created_without_step_key", _stored_run("partial", [dict(done0)], [_assignment("p_own")]))
    resume("prior_not_list", _stored_run("partial", {"0": done0}, [_assignment("p_own")]))
    resume("prior_bad_positions", _stored_run("partial", [dict(done0, position="0"), dict(done0, position=True), "x"],
                                              [_assignment("p_own")]))
    resume("legacy_run_without_flow", _stored_run("failed", [done0], [], flow=None))
    resume("legacy_run_empty_flow", _stored_run("partial", [done0], []))
    resume("other_teacher_run", _stored_run("failed", [], steps3, teacher_id=OTHER_TEACHER["id"]))
    resume("missing_run", None)
    resume("class_denied", _stored_run("failed", [], steps3), denied_classes=["class_a"])
    resume("student", _stored_run("failed", [], steps3), actor="student")
    resume("storage_failure_during_resume", _stored_run("failed", [], [_assignment("p_own"), _inquiry("a_own")]),
           fail_update_on=2)
    resume("room_blocked_again", _stored_run("failed", [], [_game("g_x", launch=True)]),
           fail={"game": {"g_x": "identity"}})
    add("resume", "bad_run_id", {"payload": {"run_id": ""}, "config": {}})
    return cases
