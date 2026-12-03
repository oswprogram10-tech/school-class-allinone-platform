"""Synthetic cases and a replay harness for the help-request golden (W3 step 4).

The same builders and harness recorded tests/fixtures/help_requests_golden_w3.json
from LearningExtensionsService before the pure help-request rules moved, and
replay it afterwards. Each case seeds a small synthetic class world in the
in-memory Firestore fake used by the existing service tests, then runs a
sequence of steps through the public read/write actions or the service's own
helper methods. For every step the result or error, the ordered storage writes
(including those committed by a transaction) and the audit calls are recorded,
so a move that changes a status transition, writes twice, writes a reflection
note, or audits a no-op fails. The clock is fixed. Synthetic data only.
"""
import json
from datetime import datetime, timedelta, timezone
from unittest import mock

from cloud import learning_extensions as le
from cloud import learning_ext_help as le_help
from cloud.identity import IdentityError
from cloud.learning_extensions import LearningExtensionsService

try:
    from test_firebase_learning_extensions import (
        MockAssessmentService, MockCollectionReference, MockFirestore,
        MockIdentityService, MockMaterialsService,
    )
except ImportError:
    from tests.test_firebase_learning_extensions import (
        MockAssessmentService, MockCollectionReference, MockFirestore,
        MockIdentityService, MockMaterialsService,
    )

FIXED_NOW = datetime(2026, 11, 11, 1, 0, tzinfo=timezone.utc)
ACTORS = {
    "alice": {"id": "t_alice", "role": "teacher", "name": "김선생"},
    "bob": {"id": "t_bob", "role": "teacher", "name": "박선생"},
    "co_read": {"id": "t_co_read", "role": "teacher"},
    "co_assign": {"id": "t_co_assign", "role": "teacher"},
    "co_revoked": {"id": "t_co_revoked", "role": "teacher"},
    "co_expired": {"id": "t_co_expired", "role": "teacher"},
    "no_uid": {"id": "t_no_uid", "role": "teacher"},
    "charlie": {"id": "s_charlie", "role": "student"},
    "david": {"id": "s_david", "role": "student"},
    "eve": {"id": "s_eve", "role": "student"},
    "frank": {"id": "s_frank", "role": "student"},
    "gina": {"id": "s_gina", "role": "student"},
    "ghost": {"id": "s_ghost", "role": "student"},
    "nobody": None,
    "bare": {"role": "student"},
}
NOTE = "성찰에만 남긴 비공개 메모"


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
    """Case data spells datetimes as {"$dt": iso} or {"$ago": minutes} (before FIXED_NOW)."""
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
    except Exception as error:  # recorded, so a changed failure mode is caught too
        return {"exception": {"type": type(error).__name__, "message": str(error)}}


class _RecordingCollection(MockCollectionReference):
    def _log(self, op, doc_id, data):
        if self.db.recording:
            self.db.writes.append([op, self.name, doc_id, jsonable(data)])

    def _set_data(self, doc_id, data):
        self._log("set", doc_id, data)
        super()._set_data(doc_id, data)

    def _update_data(self, doc_id, data):
        self._log("update", doc_id, data)
        super()._update_data(doc_id, data)

    def _delete_data(self, doc_id):
        self._log("delete", doc_id, None)
        super()._delete_data(doc_id)


class RecordingFirestore(MockFirestore):
    def __init__(self):
        super().__init__()
        self.recording = False
        self.writes = []

    def collection(self, name):
        if name not in self._cols:
            self._cols[name] = _RecordingCollection(self, name)
        return self._cols[name]


FAR_FUTURE = datetime(2099, 1, 1, tzinfo=timezone.utc)
LONG_AGO = datetime(2000, 1, 1, tzinfo=timezone.utc)


def seed(db):
    def put(collection, doc_id, data):
        db.collection(collection).document(doc_id).set(data)

    for tid, name, active in (("t_alice", "김선생", True), ("t_bob", "박선생", True),
                              ("t_co_read", "공동선생", True), ("t_co_assign", "배정선생", True),
                              ("t_co_revoked", "철회선생", True), ("t_co_expired", "만료선생", True)):
        put("teachers", tid, {"id": tid, "uid": tid, "name": name, "role": "teacher", "active": active})
    put("teachers", "t_no_uid", {"id": "t_no_uid", "name": "uid없음", "active": True})
    put("classes", "class_1", {"id": "class_1", "name": "4학년 1반", "owner_id": "t_alice",
                               "status": "active", "active": True})
    put("classes", "class_2", {"id": "class_2", "name": "4학년 2반", "owner_id": "t_bob",
                               "status": "active", "active": True})
    put("classes", "class_arch", {"id": "class_arch", "name": "지난 반", "owner_id": "t_alice",
                                  "status": "archived", "active": False})
    for teacher, actions, extra in (("t_co_read", ["read"], {}),
                                    ("t_co_assign", ["assign"], {}),
                                    ("t_co_revoked", ["read"], {"revoked": True}),
                                    ("t_co_expired", ["read"], {"expires_at": LONG_AGO})):
        put("classTeacherGrants", f"class_1__{teacher}",
            {"class_id": "class_1", "teacher_id": teacher, "actions": actions, **extra})
    for sid, name in (("s_charlie", "이하늘"), ("s_david", "최바다"), ("s_eve", "정별"),
                      ("s_frank", "강산"), ("s_gina", "윤솔")):
        put("students", sid, {"id": sid, "name": name, "role": "student", "active": True})
    for class_id, sid, active in (("class_1", "s_charlie", True), ("class_1", "s_david", True),
                                  ("class_2", "s_eve", True), ("class_1", "s_frank", False),
                                  ("class_1", "s_gina", True), ("class_arch", "s_gina", True),
                                  ("class_2", "s_gina", True)):
        put("classMemberships", f"{class_id}__{sid}",
            {"class_id": class_id, "student_id": sid, "active": active,
             "status": "active" if active else "inactive"})
    for aid, class_id, status, title in (("assign_1", "class_1", "published", "증발 실험"),
                                         ("assign_2", "class_2", "published", "다른 반 과제"),
                                         ("assign_3", "class_1", "published", None),
                                         ("assign_draft", "class_1", "draft", "초안 과제"),
                                         ("as__x__s_charlie", "class_1", "published", "구분자 과제")):
        snapshot = {"id": f"prob_{aid}", "subject": "과학"}
        if title:
            snapshot["title"] = title
        put("assignments", aid, {"id": aid, "class_id": class_id, "problem_id": f"prob_{aid}",
                                 "status": status, "snapshot": snapshot})
    put("inquiryActivities", "act_1", {"id": "act_1", "class_id": "class_1", "teacher_id": "t_alice",
                                       "title": "물의 여행", "status": "active"})
    put("inquiryActivities", "act_untitled", {"id": "act_untitled", "class_id": "class_1",
                                              "teacher_id": "t_alice", "status": "active"})
    put("inquiryActivities", "act_del", {"id": "act_del", "class_id": "class_1", "teacher_id": "t_alice",
                                         "title": "지운 활동", "status": "deleted"})
    put("inquiryActivities", "act_arch", {"id": "act_arch", "class_id": "class_1", "teacher_id": "t_alice",
                                          "title": "보관 활동", "status": "archived"})
    put("inquiryActivities", "act_2", {"id": "act_2", "class_id": "class_2", "teacher_id": "t_bob",
                                       "title": "다른 반 탐구", "status": "active"})
    put("gameRooms", "room_1", {"id": "room_1", "class_id": "class_1", "game_id": "question-quiz",
                                "status": "running"})
    put("gameRooms", "room_2", {"id": "room_2", "class_id": "class_1", "game_id": "custom-game",
                                "status": "running"})
    put("gameRooms", "room_3", {"id": "room_3", "class_id": "class_1", "game_id": "ended-game",
                                "status": "ended"})
    put("gameRooms", "room_4", {"id": "room_4", "class_id": "class_2", "game_id": "question-quiz",
                                "status": "running"})


def new_service():
    db = RecordingFirestore()
    identity = MockIdentityService(db)
    service = LearningExtensionsService(identity, MockAssessmentService(identity),
                                        MockMaterialsService(db), None, None)
    audits = []

    def record_audit(actor_id, action, target_type, target_id, details=None):
        audits.append(jsonable([actor_id, action, target_type, target_id, details]))
        return "audit_synthetic"
    service._create_audit = record_audit
    return db, service, audits


def _run_step(service, step):
    kind = step[0]
    if kind == "write":
        _, actor, action, payload = step
        return lambda: service.write(ACTORS[actor], action, decode(payload))
    if kind == "read":
        _, actor, action, query = step
        return lambda: service.read(ACTORS[actor], action, {k: [v] for k, v in query.items()})
    if kind == "call":
        method, args = step[1], decode(step[2])
        kwargs = decode(step[3]) if len(step) > 3 else {}
        if method == "_help_context_for_student":
            args = [ACTORS[args[0]], *args[1:]]
        return lambda: getattr(service, method)(*args, **kwargs)
    if kind == "static":
        _, method, args = step
        return lambda: getattr(LearningExtensionsService, method)(*decode(args))
    raise ValueError(kind)


def run_case(case_args):
    with mock.patch.object(le, "datetime", FixedDatetime), mock.patch.object(le_help, "datetime", FixedDatetime):
        db, service, audits = new_service()
        seed(db)
        for collection, doc_id, data in case_args.get("setup", []):
            db.collection(collection).document(doc_id).set(decode(data))
        db.recording = True
        steps = []
        for step in case_args["steps"]:
            db.writes.clear()
            del audits[:]
            out = capture(_run_step(service, step))
            out["writes"] = list(db.writes)
            out["audits"] = list(audits)
            steps.append(out)
        return steps


# ------------------------------------------------------------------ cases
def hid(context_type, context_id, student_id):
    """New-format id, computed here so the fixture never depends on the code under test."""
    import base64
    raw = json.dumps([context_type, context_id, student_id], ensure_ascii=False,
                     separators=(",", ":")).encode("utf-8")
    return "hr1_" + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def W(actor, action, payload):
    return ["write", actor, action, payload]


def R(actor, action, query):
    return ["read", actor, action, query]


def req(actor, context_type="assignment", context_id="assign_1", **extra):
    return W(actor, "help-request", {"context_type": context_type, "context_id": context_id, **extra})


def status(actor, request_id, target, class_id="class_1"):
    return W(actor, "help-request-status", {"class_id": class_id, "request_id": request_id, "status": target})


def queue(actor="alice", class_id="class_1"):
    return R(actor, "help-requests", {"class_id": class_id})


def mine(actor, **query):
    return R(actor, "my-help-requests", query)


def reflection(doc_id, assignment_id, student_id, understanding, created_at):
    return ["selfReflections", doc_id, {"id": doc_id, "assignment_id": assignment_id,
                                        "student_id": student_id, "understanding": understanding,
                                        "note": NOTE, "created_at": created_at}]


def stored(doc_id, **fields):
    doc = {"id": doc_id, "class_id": "class_1", "student_id": "s_charlie", "student_name": "이하늘",
           "context_type": "assignment", "context_id": "assign_1", "context_title": "증발 실험",
           "status": "requested", "source": "request", "requested_at": {"$ago": 30},
           "updated_at": {"$ago": 30}, "request_count": 1,
           "history": [{"status": "requested", "at": {"$ago": 30}, "by": "이하늘",
                        "by_id": "s_charlie", "source": "request"}]}
    doc.update(fields)
    return ["helpRequests", doc_id, doc]


C1 = hid("assignment", "assign_1", "s_charlie")
OLD = "assignment__assign_1__s_charlie"


def CASES():
    cases = []

    def add(name, steps, setup=()):
        cases.append({"name": name, "kind": "flow", "args": {"setup": list(setup), "steps": steps}})

    # ---- lifecycle and status order
    add("assignment request full lifecycle and reopen", [
        req("charlie"), queue(), mine("charlie"), status("alice", C1, "acknowledged"),
        mine("charlie"), status("alice", C1, "resolved"), queue(), req("charlie"), queue(),
        status("alice", C1, "acknowledged"), status("alice", C1, "resolved"), req("charlie"),
    ])
    add("duplicate clicks while active are no-ops without audit", [
        req("charlie"), req("charlie"), status("alice", C1, "acknowledged"), req("charlie"),
        queue(),
    ])
    add("status order errors and same-status no-ops", [
        req("charlie"), status("alice", C1, "resolved"), status("alice", C1, "acknowledged"),
        status("alice", C1, "acknowledged"), status("alice", C1, "resolved"),
        status("alice", C1, "resolved"), status("alice", C1, "acknowledged"),
    ])
    add("invalid status targets and request ids", [
        req("charlie"), status("alice", C1, "requested"), status("alice", C1, ""),
        W("alice", "help-request-status", {"class_id": "class_1", "request_id": C1}),
        status("alice", "bad id!", "acknowledged"), status("alice", "", "acknowledged"),
        W("alice", "help-request-status", {"class_id": "class_1", "status": "acknowledged"}),
        status("alice", "x" * 513, "acknowledged"), status("alice", "x" * 512, "acknowledged"),
        status("alice", "요청", "acknowledged"),
        W("alice", "help-request-status", {"request_id": C1, "status": "acknowledged"}),
        status("alice", C1, "acknowledged", class_id="class 1"),
        W("alice", "help-request-status", {"class_id": "class_1", "request_id": 123, "status": "acknowledged"}),
    ])
    add("request validation order for bad input", [
        status("alice", "bad id!", "requested"), status("bob", C1, "acknowledged", class_id="bad id"),
        status("charlie", C1, "acknowledged"), status("no_uid", C1, "acknowledged"),
        status("nobody", C1, "acknowledged"),
    ])
    add("unknown requests are not found", [
        status("alice", hid("inquiry", "act_1", "s_charlie"), "acknowledged"),
        status("alice", "hr2_abc", "acknowledged"), status("alice", "plain_unknown", "acknowledged"),
        status("alice", C1, "acknowledged"), status("alice", hid("game", "question-quiz", "s_charlie"), "acknowledged"),
        status("alice", "hr1_bm90LWpzb24", "acknowledged"),
    ])

    # ---- class and role boundaries
    add("cross class teachers and students", [
        req("charlie"), status("bob", C1, "acknowledged"), status("alice", C1, "acknowledged", class_id="class_2"),
        status("bob", C1, "acknowledged", class_id="class_2"), queue("bob", "class_1"),
        queue("alice", "class_2"), queue("bob", "class_2"), mine("eve"), mine("david"),
        mine("eve", class_id="class_1"), req("eve", context_id="assign_1"),
        req("charlie", context_id="assign_2"), queue("alice", "class_arch"), queue("alice", "bad id"),
        queue("alice", ""), R("alice", "help-requests", {}),
    ])
    add("co-teacher grants", [
        req("charlie"), status("co_read", C1, "acknowledged"), status("co_assign", C1, "resolved"),
        status("co_revoked", C1, "resolved"), status("co_expired", C1, "resolved"),
        status("co_read", C1, "resolved"), queue("co_read"), queue("co_assign"), queue("co_revoked"),
    ])
    add("role checks on every action", [
        R("charlie", "help-requests", {"class_id": "class_1"}), W("alice", "help-request",
                                                               {"context_type": "assignment", "context_id": "assign_1"}),
        mine("alice"), R("nobody", "my-help-requests", {}), W("nobody", "help-request",
                                                              {"context_type": "assignment", "context_id": "assign_1"}),
        R("bare", "my-help-requests", {}), queue("nobody"), queue("no_uid"),
    ])

    # ---- student context validation
    add("student context validation", [
        req("charlie", context_type="essay"), req("charlie", context_type=""),
        W("charlie", "help-request", {"context_id": "assign_1"}),
        req("charlie", context_type="assignment", context_id=""),
        req("charlie", context_type="assignment", context_id="bad id"),
        req("charlie", context_id="assign_1", class_id="bad id"),
        req("charlie", context_id="assign_1", class_id="class_2"),
        req("charlie", context_id="assign_draft"), req("charlie", context_id="missing"),
        req("frank"), req("ghost"),
        req("charlie", context_type="inquiry", context_id="act_del"),
        req("charlie", context_type="inquiry", context_id="act_arch"),
        req("charlie", context_type="inquiry", context_id="act_missing"),
        req("charlie", context_type="inquiry", context_id="act_2"),
        req("charlie", context_type="inquiry", context_id="act_1", class_id="class_2"),
        req("charlie", context_type="game", context_id="question-quiz"),
        req("charlie", context_type="game", context_id="ended-game", class_id="class_1"),
        req("charlie", context_type="game", context_id="question-quiz", class_id="class_2"),
        req("frank", context_type="game", context_id="question-quiz", class_id="class_1"),
        req("charlie", context_type=" assignment ", context_id="assign_1"),
        req("charlie", context_type="assignment", context_id=" assign_1 "),
    ])
    add("inquiry and game requests with titles and queue order", [
        req("david", context_type="game", context_id="question-quiz", class_id="class_1"),
        req("charlie", context_type="inquiry", context_id="act_1"),
        req("charlie", context_type="inquiry", context_id="act_untitled", class_id="class_1"),
        req("charlie", context_type="game", context_id="custom-game", class_id="class_1"),
        req("charlie", context_id="assign_3"), req("david"),
        status("alice", hid("inquiry", "act_1", "s_charlie"), "acknowledged"),
        status("alice", hid("game", "question-quiz", "s_david"), "acknowledged"),
        status("alice", hid("game", "question-quiz", "s_david"), "resolved"),
        queue(), mine("charlie"), mine("david"),
        mine("charlie", context_type="inquiry"), mine("charlie", context_type="game"),
        mine("charlie", context_id="act_1"), mine("charlie", context_type="assignment", context_id="assign_3"),
        mine("charlie", context_type="essay"), mine("charlie", context_id="bad id"),
        mine("charlie", class_id="class_2"), mine("charlie", class_id="class_1"),
        mine("charlie", class_id="bad id"),
    ])
    add("delimiter-bearing assignment id", [
        req("charlie", context_id="as__x__s_charlie"), queue(),
        status("alice", hid("assignment", "as__x__s_charlie", "s_charlie"), "acknowledged"),
        status("alice", hid("assignment", "as__x__s_charlie", "s_charlie"), "resolved"),
        req("charlie", context_id="as__x__s_charlie"), mine("charlie"),
    ])
    add("student with memberships in several classes", [
        req("gina"), mine("gina"), mine("gina", class_id="class_arch"), mine("gina", class_id="class_2"),
        req("gina", context_id="assign_2"), mine("gina"),
    ])

    # ---- legacy need_help reflections
    add("legacy need_help reflection is synthesized without the note and materialized on status", [
        queue(), mine("charlie"), mine("david"), mine("charlie", context_type="inquiry"),
        mine("charlie", context_id="assign_3"), status("alice", C1, "acknowledged"), queue(),
        status("alice", C1, "resolved"), req("charlie"),
    ], setup=[reflection("r1", "assign_1", "s_charlie", "need_help", "2026-11-11T00:10:00+00:00")])
    add("legacy reflection skipped by direct resolve and later choices", [
        status("alice", C1, "resolved"), queue(), mine("charlie"),
    ], setup=[reflection("r1", "assign_1", "s_charlie", "need_help", "2026-11-11T00:10:00+00:00"),
              reflection("r2", "assign_1", "s_david", "need_help", "2026-11-11T00:10:00+00:00"),
              reflection("r3", "assign_1", "s_david", "confident", "2026-11-11T00:20:00+00:00"),
              reflection("r4", "assign_3", "s_charlie", "confused", "2026-11-11T00:20:00+00:00")])
    add("legacy reflection tie on created_at uses document id", [
        queue(), ["call", "_help_latest_reflections", ["assign_1"]],
    ], setup=[reflection("r_b", "assign_1", "s_charlie", "need_help", "2026-11-11T00:10:00+00:00"),
              reflection("r_a", "assign_1", "s_charlie", "confident", "2026-11-11T00:10:00+00:00"),
              reflection("r_c", "assign_1", "s_david", "confident", "2026-11-11T00:10:00+00:00"),
              reflection("r_d", "assign_1", "s_david", "need_help", "2026-11-11T00:10:00+00:00")])
    add("legacy reflection edge cases", [
        queue(), mine("charlie"), mine("david"), status("alice", hid("assignment", "assign_draft", "s_charlie"), "acknowledged"),
        status("alice", hid("assignment", "assign_2", "s_eve"), "acknowledged"),
        ["call", "_help_legacy_doc", ["assign_1", "s_david", "class_1"]],
        ["call", "_help_legacy_doc", ["assign_1", "s_charlie", "class_2"]],
        ["call", "_help_legacy_doc", ["missing", "s_charlie", "class_1"]],
        ["call", "_help_latest_reflections", ["assign_1"]],
    ], setup=[reflection("r1", "assign_draft", "s_charlie", "need_help", "2026-11-11T00:10:00+00:00"),
              reflection("r2", "assign_1", "s_david", "need_help", ""),
              reflection("r3", "assign_1", "", "need_help", "2026-11-11T00:10:00+00:00"),
              reflection("r4", "assign_2", "s_eve", "need_help", "2026-11-11T00:10:00+00:00"),
              reflection("r5", "assign_1", "s_frank", "need_help", "2026-11-11T00:10:00+00:00")])
    add("stored request hides the legacy reflection", [
        queue(), mine("charlie"), req("charlie"),
    ], setup=[reflection("r1", "assign_1", "s_charlie", "need_help", "2026-11-11T00:10:00+00:00"),
              stored(C1, status="resolved")])

    # ---- stored documents in older or odd shapes
    add("old-format stored id is reused for request and status", [
        queue(), req("charlie"), status("alice", C1, "acknowledged"), status("alice", OLD, "resolved"),
        req("charlie"), mine("charlie"),
    ], setup=[stored(OLD, status="resolved", request_count=2)])
    add("two stored documents for one request", [
        queue(), mine("charlie"), ["call", "_help_stored_request_id", ["s_charlie", "assignment", "assign_1", "class_1"]],
        status("alice", C1, "acknowledged"), req("charlie"),
    ], setup=[stored("zz_second", status="requested"), stored(OLD, status="acknowledged")])
    add("stored document with unknown status", [
        queue(), mine("charlie"), req("charlie"), status("alice", C1, "acknowledged"),
        status("alice", C1, "resolved"),
    ], setup=[stored(C1, status="paused", source=None, request_count=None, history=["bad", None,
                                                                                    {"status": "paused"}])])
    add("stored document in another class", [
        req("charlie"), status("alice", C1, "acknowledged"), status("bob", C1, "acknowledged", class_id="class_2"),
        queue(), queue("bob", "class_2"),
    ], setup=[stored(C1, class_id="class_2")])
    add("stored documents with odd fields", [
        queue(), mine("charlie"), mine("david"), status("alice", "odd_1", "acknowledged"),
    ], setup=[stored("odd_1", context_type="essay", request_count="3", student_name=None,
                     context_title=None, requested_at="2026-11-10T23:00:00+00:00"),
              stored("odd_2", student_id="s_david", context_id="", status="resolved",
                     requested_at={"$ago": 90}),
              stored("odd_3", student_id="s_frank", context_id="act_1", context_type="inquiry",
                     status="acknowledged", acknowledged_at={"$ago": 5}, acknowledged_by="김선생"),
              stored("odd_4", student_id="s_charlie", class_id="class_2", context_id="assign_2")])

    # ---- helper contracts the service keeps by name
    for args in (["assignment", "assign_1", "s_charlie"], ["inquiry", "a__b", "s__c"],
                 ["game", "질문-퀴즈", "s_1"], ["assignment", "a:b,c", "\"q\""]):
        cases.append({"name": f"request id {args}", "kind": "flow", "args": {"setup": [], "steps": [
            ["static", "_help_request_id", args],
            ["static", "_help_request_key", [hid(*args)]]]}})
    for value in (None, 5, "", "hr1_", "hr1_!!!", "hr2_" + hid("game", "g", "s")[4:], "hr1_bm90LWpzb24",
                  hid("essay", "a", "s"), hid("game", "", "s"), "hr1_WyJhIiwiYiJd",
                  "hr1_WyJnYW1lIiwxLCJzIl0", hid("game", "g", "s") + "=", "assignment__a__s"):
        cases.append({"name": f"request key {value!r}", "kind": "flow", "args": {"setup": [], "steps": [
            ["static", "_help_request_key", [value]]]}})
    for doc in ({}, {"context_type": "game", "context_id": "g", "student_id": "s"},
                {"context_type": "essay", "context_id": "g", "student_id": "s"},
                {"context_type": "game", "context_id": "", "student_id": "s"},
                {"context_type": "game", "context_id": "g", "student_id": 7}):
        cases.append({"name": f"identity {doc}", "kind": "flow", "args": {"setup": [], "steps": [
            ["static", "_help_request_identity", [doc]]]}})
    for value in ("abc_-XYZ09", " abc ", "a b", None, "", "x" * 512, "x" * 513, "가"):
        cases.append({"name": f"request ref {value!r}", "kind": "flow", "args": {"setup": [], "steps": [
            ["static", "_help_request_ref", [value]]]}})
    cases.append({"name": "status labels", "kind": "flow", "args": {"setup": [], "steps": [
        ["static", "_help_status_label", [value]] for value in ("requested", "acknowledged", "resolved", None, "x")]}})
    cases.append({"name": "public shape", "kind": "flow", "args": {"setup": [], "steps": [
        ["call", "_help_public", [{}]],
        ["call", "_help_public", [{"id": "h", "status": "acknowledged", "request_count": "2",
                                   "requested_at": {"$ago": 3}, "history": [1, {"status": "resolved",
                                                                                "at": {"$ago": 1}}]}],
         {"class_name": "반", "student_name": "학생명"}],
    ]}})
    cases.append({"name": "context for student", "kind": "flow", "args": {"setup": [], "steps": [
        ["call", "_help_context_for_student", ["charlie", {"context_type": "assignment", "context_id": "assign_1"}]],
        ["call", "_help_context_for_student", ["charlie", {"context_type": "inquiry", "context_id": "act_untitled"}]],
        ["call", "_help_context_for_student", ["charlie", {"context_type": "game", "context_id": "custom-game",
                                                           "class_id": "class_1"}]],
        ["call", "_help_context_title", ["game", "question-quiz"]],
        ["call", "_help_context_title", ["assignment", "assign_3"]],
        ["call", "_help_context_title", ["assignment", "missing"]],
        ["call", "_help_context_title", ["inquiry", "missing"]],
        ["call", "_help_context_title", ["essay", "x"]],
        ["call", "_help_active_memberships", ["s_gina"]],
        ["call", "_help_student_name", ["s_missing"]],
    ]}})
    return cases
