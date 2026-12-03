"""Synthetic cases and a replay harness for the student answer save golden (plan 4-5, step a7).

tests/fixtures/save_answer_golden_4_5.json was recorded from
AssessmentDataService.save_answer (cloud/assessment_data.py) BEFORE that method was
split into smaller private methods, and is replayed afterwards. Each case seeds a
small synthetic school world in the in-memory Firestore fake used by the existing
service tests, then calls ``service.save_answer(actor, payload, offline=...)`` for a
list of steps (state carries over from one step of a case to the next). For every
step it records the result (or the error kind, status, code, message and offline
conflict snapshot), the ordered list of every storage call the service made
(document gets and writes, query streams with their rows, the transaction and its
writes in call order), and every document that the step created or changed. A move
that changes the result, the order of the checks, the order of storage reads and
writes, or the stored documents fails the replay. The clock (``datetime`` in
cloud.assessment_data) and the ids (``uuid``) are fixed. Synthetic data only; no
emulator, network or real account.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_save_answer import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import copy
import hashlib
import itertools
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from cloud import assessment_data as assessment_module
from cloud.assessment_data import AssessmentDataService
from cloud.identity import IdentityError
from cloud.question_types import get_matching_student_id_maps

try:
    from test_firebase_learning_extensions import MockFirestore, MockIdentityService
except ImportError:
    from tests.test_firebase_learning_extensions import MockFirestore, MockIdentityService

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "save_answer_golden_4_5.json"
FIXED_NOW = datetime(2026, 11, 20, 1, 0, tzinfo=timezone.utc)
SECRET = b"synthetic-matching-id-key"
ACTORS = {
    "s1": {"id": "s1", "role": "student"},
    "s2": {"id": "s2", "role": "student"},
    "s3": {"id": "s3", "role": "student"},
    "s9": {"id": "s9", "role": "student"},
    "teacher": {"id": "t1", "role": "teacher"},
    "bare_student": {"role": "student"},
    "nobody": None,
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
    """Case data spells datetimes as {"$dt": iso}; a naive iso string stays naive.

    {"$repeat": [text, count]} is a long string; {"$opaque": {...}} is the list of
    student-facing matching pairs for one student and assignment.
    """
    if isinstance(value, dict):
        if set(value) == {"$dt"}:
            return datetime.fromisoformat(value["$dt"])
        if set(value) == {"$repeat"}:
            text, count = value["$repeat"]
            return text * count
        if set(value) == {"$opaque"}:
            spec = value["$opaque"]
            orig_to_sl, orig_to_sr, _, _ = get_matching_student_id_maps(
                MATCH_CONFIG, student_id=spec["student"], assignment_id=spec["assignment"],
                problem_id=spec["problem"], id_secret=SECRET)
            return [{"left_id": orig_to_sl[left], "right_id": orig_to_sr[right]} for left, right in spec["pairs"]]
        return {key: decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [decode(item) for item in value]
    return value


# ---------------------------------------------------------------- call recording
class _LogStream:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def __iter__(self):
        for snap in self._inner:
            self._log.append(f"row {snap.id}")
            yield snap


class _LogQuery:
    def __init__(self, inner, log, name, filters=()):
        self._inner = inner
        self._log = log
        self._name = name
        self._filters = tuple(filters)

    def where(self, field, op, value):
        return _LogQuery(self._inner.where(field, op, value), self._log, self._name,
                         self._filters + (f"{field}{op}{value!r}",))

    def stream(self, *args, **kwargs):
        self._log.append(f"stream {self._name} " + " ".join(self._filters))
        return _LogStream(self._inner.stream(*args, **kwargs), self._log)


class _LogDocument:
    def __init__(self, inner, log, path):
        self._inner = inner
        self._log = log
        self.path = path

    def get(self, transaction=None):
        self._log.append(f"get {self.path}" + (" tx" if transaction is not None else ""))
        if transaction is None:
            return self._inner.get()
        return self._inner.get(transaction=getattr(transaction, "_inner", transaction))

    def set(self, data):
        self._log.append(f"set {self.path}")
        return self._inner.set(data)

    def update(self, data):
        self._log.append(f"update {self.path}")
        return self._inner.update(data)

    def create(self, data):
        self._log.append(f"create {self.path}")
        return self._inner.create(data)

    def delete(self):
        self._log.append(f"delete {self.path}")
        return self._inner.delete()


class _LogCollection(_LogQuery):
    def document(self, doc_id=None):
        return _LogDocument(self._inner.document(doc_id), self._log, f"{self._name}/{doc_id}")


class _LogTransaction:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def set(self, ref, data, merge=False):
        self._log.append(f"tx.set {ref.path}" + (" merge" if merge else ""))
        return self._inner.set(ref._inner, data, merge=merge)

    def create(self, ref, data):
        self._log.append(f"tx.create {ref.path}")
        return self._inner.create(ref._inner, data)

    def update(self, ref, data):
        self._log.append(f"tx.update {ref.path}")
        return self._inner.update(ref._inner, data)

    def delete(self, ref):
        self._log.append(f"tx.delete {ref.path}")
        return self._inner.delete(ref._inner)

    def commit(self):
        self._log.append("tx.commit")
        return self._inner.commit()

    def __getattr__(self, name):
        return getattr(self._inner, name)


class RecordingFirestore:
    """Wraps a seeded MockFirestore so reads and writes are logged. Seeding goes to the inner fake."""

    def __init__(self, inner):
        self._inner = inner
        self.calls = []

    def collection(self, name):
        return _LogCollection(self._inner.collection(name), self.calls, name)

    def transaction(self, *args, **kwargs):
        self.calls.append("transaction")
        return _LogTransaction(self._inner.transaction(*args, **kwargs), self.calls)

    def __getattr__(self, name):
        return getattr(self._inner, name)


# ---------------------------------------------------------------- harness
def seed(db):
    def put(collection, doc_id, data):
        db.collection(collection).document(doc_id).set(data)

    for student_id, active in (("s1", True), ("s2", True), ("s3", False), ("s9", True)):
        put("students", student_id, {"id": student_id, "name": f"학생 {student_id}", "active": active})
    put("classes", "c1", {"id": "c1", "active": True, "owner_id": "t1"})
    put("classes", "c2", {"id": "c2", "active": True, "owner_id": "t1"})
    for student_id in ("s1", "s2", "s3"):
        put("classMemberships", f"c1__{student_id}",
            {"class_id": "c1", "student_id": student_id, "active": True})
    put("offlineDevices", "dev1", {"revoked": False, "epoch": 1})
    put("offlineDevices", "dev_rev", {"revoked": True, "epoch": 1})


def capture(function):
    try:
        return {"result": jsonable(function())}
    except IdentityError as error:
        out = {"status": error.status, "code": error.code, "message": str(error)}
        snapshot = getattr(error, "remote_snapshot", None)
        if snapshot is not None:
            out["remote_snapshot"] = snapshot
        return {"error": out}
    except Exception as error:  # recorded, so a changed failure mode is caught too
        return {"exception": {"type": type(error).__name__, "message": str(error)}}


def dump(base):
    return {name: copy.deepcopy(col._docs) for name, col in base._cols.items()}


def changed(before, after):
    out = {}
    for name in sorted(after):
        for doc_id, data in after[name].items():
            if before.get(name, {}).get(doc_id) != data:
                out[f"{name}/{doc_id}"] = data
    for name in sorted(before):
        for doc_id in before[name]:
            if doc_id not in after.get(name, {}):
                out[f"{name}/{doc_id}"] = "deleted"
    return jsonable(dict(sorted(out.items())))


def build_offline(spec):
    if spec is None:
        return None
    offline = {
        "effective_at": decode(spec["effective_at"]),
        "device_id": spec["device_id"],
        "operation_id": spec["operation_id"],
        "payload_hash": spec["payload_hash"],
        "epoch": spec["epoch"],
        "created_ms": spec["created_ms"],
        "receipt_builder": lambda ms: {"receipt_for": spec["operation_id"], "ms": ms},
    }
    return offline


def run_case(case_args):
    counter = itertools.count(1)
    fake_uuid = SimpleNamespace(uuid4=lambda: SimpleNamespace(hex=f"u{next(counter):04d}"))
    with mock.patch.object(assessment_module, "datetime", FixedDatetime), \
            mock.patch.object(assessment_module, "uuid", fake_uuid):
        base = MockFirestore()
        seed(base)
        for collection, doc_id, data in case_args.get("setup", []):
            base.collection(collection).document(doc_id).set(decode(data))
        db = RecordingFirestore(base)
        service = AssessmentDataService(MockIdentityService(db))
        service._matching_id_secret = SECRET
        steps = []
        for call in case_args["calls"]:
            for collection, doc_id, data in call.get("before", []):
                base.collection(collection).document(doc_id).set(decode(data))
            del db.calls[:]
            state = dump(base)
            actor = ACTORS[call["actor"]]
            payload = decode(call["payload"])
            offline = build_offline(call.get("offline"))
            out = capture(lambda: service.save_answer(actor, payload, offline=offline))
            out["db_calls"] = list(db.calls)
            out["docs_changed"] = changed(state, dump(base))
            steps.append(out)
        return steps


def _compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def fixture_text(value, level=0):
    """Indented JSON where short values stay on one line and string lists are packed."""
    pad = " " * level
    compact = _compact(value)
    if len(compact) <= 420 or not isinstance(value, (dict, list)):
        return compact
    if isinstance(value, list):
        if all(isinstance(item, str) for item in value):
            lines, line = [], ""
            for item in value:
                part = _compact(item)
                if line and len(line) + len(part) > 110:
                    lines.append(line)
                    line = ""
                line += part + ","
            lines.append(line)
            return "[\n" + "\n".join(f"{pad} {text}" for text in lines).rstrip(",") + f"\n{pad}]"
        items = [f"{pad} {fixture_text(item, level + 1)}" for item in value]
        return "[\n" + ",\n".join(items) + f"\n{pad}]"
    items = [f"{pad} {_compact(key)}: {fixture_text(item, level + 1)}" for key, item in value.items()]
    return "{\n" + ",\n".join(items) + f"\n{pad}}}"


def args_digest(args):
    """The fixture keeps a digest of each case's inputs (the case builders below are the readable source)."""
    return hashlib.sha256(_compact(args).encode("utf-8")).hexdigest()


def record():
    """Write the fixture from the CURRENT code. Run it only on the pre-split code."""
    cases = []
    for case in CASES():
        cases.append({"name": case["name"], "args_sha256": args_digest(case["args"]),
                      "expected": run_case(case["args"])})
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(fixture_text({"cases": cases}), encoding="utf-8")


# ---------------------------------------------------------------- case builders
def dt(text):
    return {"$dt": text}


PAST = "2026-11-10T00:00:00+00:00"
FUTURE = "2026-12-01T00:00:00+00:00"
FUTURE_NAIVE = "2026-12-01T00:00:00"
PAST_NAIVE = "2026-11-10T00:00:00"
CREATED_MS = int(datetime(2026, 11, 14, 12, tzinfo=timezone.utc).timestamp() * 1000)

MATCH_CONFIG = {
    "left_items": [{"id": "L1", "text": "사자"}, {"id": "L2", "text": "고래"}],
    "right_items": [{"id": "R1", "text": "육지"}, {"id": "R2", "text": "바다"}],
    "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
    "points_per_pair": 3,
    "max_score": 6,
}
MC_CONFIG = {
    "options": [{"id": "o1", "text": "정답 보기"}, {"id": "o2", "text": "오답 보기"}],
    "correct_option_id": "o1", "explanation": "해설", "max_score": 6,
}
TF_CONFIG = {"correct_answer": True, "explanation": "해설", "max_score": 2}
ORD_CONFIG = {"items": [{"id": "i1", "text": "씨앗"}, {"id": "i2", "text": "싹"}, {"id": "i3", "text": "꽃"}],
              "max_score": 8, "scoring_mode": "exact"}
SA_CONFIG = {"canonical_answer": "광합성", "acceptable_answers": ["빛합성"], "explanation": "해설", "max_score": 4}
FIB_CONFIG = {"blanks": [{"id": "b1", "canonical_answer": "이산화탄소", "acceptable_answers": ["탄산가스"], "max_score": 2},
                         {"id": "b2", "canonical_answer": "산소", "acceptable_answers": ["O2"], "max_score": 3}],
              "max_score": 5}


def prob(question_type="essay", config=None, pid="p1", **extra):
    data = {"id": pid, "title": "합성 문제", "prompt": "질문", "question_type": question_type,
            "question_config": config if config is not None else {}}
    data.update(extra)
    return data


def asg(assignment_id, snapshot=None, **extra):
    data = {"id": assignment_id, "class_id": "c1", "status": "published",
            "snapshot": snapshot if snapshot is not None else prob(),
            "due_at": None, "starts_at": None, "allow_late": False}
    data.update(extra)
    return ["assignments", assignment_id, data]


def exc(assignment_id, student_id="s1", **data):
    return ["assignmentExceptions", f"{assignment_id}__{student_id}", data]


def step(actor, payload, offline=None, before=None):
    out = {"actor": actor, "payload": payload}
    if offline is not None:
        out["offline"] = offline
    if before:
        out["before"] = before
    return out


def web(assignment_id, version=0, actor="s1", before=None, **extra):
    payload = {"assignment_id": assignment_id, "body": "학생 답안", "expected_version": version}
    payload.update(extra)
    return step(actor, payload, before=before)


def off(assignment_id, effective="2026-11-18T00:00:00+00:00", op=None, device="dev1", payload_hash="h1",
        epoch=1, created=CREATED_MS, actor="s1", before=None, **extra):
    payload = {"assignment_id": assignment_id, "body": "기기 답안", "submit": True}
    payload.update(extra)
    spec = {"effective_at": dt(effective), "device_id": device, "operation_id": op or f"op_{assignment_id}",
            "payload_hash": payload_hash, "epoch": epoch, "created_ms": created}
    return step(actor, payload, offline=spec, before=before)


def answer_doc(assignment_id, student_id="s1", **extra):
    data = {"id": f"{assignment_id}__{student_id}", "assignment_id": assignment_id, "student_id": student_id,
            "current_version": 1, "submission_status": "submitted", "grading_status": "ungraded",
            "submitted_at": "2026-11-18T00:00:00+00:00"}
    data.update(extra)
    return ["answers", data["id"], data]


def version_doc(assignment_id, version=1, body="학생 답안", structured=None, student_id="s1"):
    answer_id = f"{assignment_id}__{student_id}"
    return ["answerVersions", f"v_{assignment_id}_{version}", {
        "id": f"v_{assignment_id}_{version}", "answer_id": answer_id, "assignment_id": assignment_id,
        "version": version, "body": body, "structured_answer": structured or {},
        "saved_at": "2026-11-18T00:00:00+00:00"}]


def CASES():
    cases = []

    def add(name, setup, calls):
        cases.append({"name": name, "args": jsonable({"setup": setup, "calls": calls})})

    # 1. Authorization, migration history and answer body validation, all before any write.
    add("access_and_body_errors", [
        asg("a_ok"), asg("a_draft", status="draft"), asg("a_other", student_id="s2"),
        asg("a_c2", class_id="c2"),
        asg("a_mig_unrev", migration_job_id="j1", migration_reviewed=False),
        asg("a_mig_running", migration_job_id="j2", migration_reviewed=True),
        asg("a_mig_nojob", migration_job_id="j_missing", migration_reviewed=True),
        asg("a_mig_ok", migration_job_id="j3", migration_reviewed=True),
        asg("a_char", prob(char_limit=5)),
        asg("a_match", prob("matching", MATCH_CONFIG, pid="p_match")),
        ["migrationV3Jobs", "j1", {"status": "completed"}],
        ["migrationV3Jobs", "j2", {"status": "running"}],
        ["migrationV3Jobs", "j3", {"status": "completed"}],
    ], [
        step("teacher", {"assignment_id": "a_ok"}),
        step("nobody", {"assignment_id": "a_ok"}),
        step("bare_student", {"assignment_id": "a_ok"}),
        step("s1", {}),
        step("s1", {"assignment_id": 5}),
        step("s1", {"assignment_id": ""}),
        step("s1", {"assignment_id": {"$repeat": ["a", 129]}}),
        step("s1", {"assignment_id": "a_missing"}),
        step("s1", {"assignment_id": "a_draft"}),
        step("s1", {"assignment_id": "a_other"}),
        step("s9", {"assignment_id": "a_ok"}),
        step("s3", {"assignment_id": "a_ok"}),
        step("s1", {"assignment_id": "a_c2"}),
        step("s1", {"assignment_id": "a_mig_unrev"}),
        step("s1", {"assignment_id": "a_mig_running"}),
        step("s1", {"assignment_id": "a_mig_nojob"}),
        step("s1", {"assignment_id": "a_mig_ok"}),
        step("s1", {"assignment_id": "a_ok", "body": 123}),
        step("s1", {"assignment_id": "a_ok", "body": {"$repeat": ["가", 50001]}, "expected_version": 0}),
        step("s1", {"assignment_id": "a_ok", "structured_answer": ["x"], "expected_version": 0}),
        step("s1", {"assignment_id": "a_match", "structured_answer": {"pairs": "x"}, "expected_version": 0}),
        step("s1", {"assignment_id": "a_match", "structured_answer": {"pairs": [{"left_id": "L1"}]},
                    "expected_version": 0}),
        step("s1", {"assignment_id": "a_match", "structured_answer": {"pairs": [{"left_id": "zz", "right_id": "yy"}]},
                    "expected_version": 0}),
        step("s1", {"assignment_id": "a_ok", "body": "", "submit": True, "expected_version": 0}),
        step("s1", {"assignment_id": "a_ok", "body": "   ", "submit": True, "expected_version": 0}),
        step("s1", {"assignment_id": "a_char", "body": "여섯글자입니", "expected_version": 0}),
        step("s1", {"assignment_id": "a_char", "body": "다섯글자임", "expected_version": 0}),
        step("s1", {"assignment_id": "a_match", "structured_answer": {"pairs": []}, "expected_version": 0}),
        step("s1", {"assignment_id": "a_ok", "body": "임시", "submit": "true", "expected_version": 0}),
        step("s1", {"assignment_id": "a_ok", "expected_version": 1}),
    ])

    # 2. Web path: assignment status, start time, deadline, exceptions, closed assignments.
    now_str = "2026-11-20T01:00:00+00:00"
    web_setup = [
        asg("w_ended", status="ended"), asg("w_scheduled", status="scheduled"), asg("w_active", status="active"),
        asg("w_start_future", starts_at=FUTURE), asg("w_start_future_naive_dt", starts_at=dt(FUTURE_NAIVE)),
        asg("w_start_past", starts_at=PAST), asg("w_start_past_naive", starts_at=PAST_NAIVE),
        asg("w_start_past_dt", starts_at=dt(PAST)), asg("w_start_past_naive_dt", starts_at=dt(PAST_NAIVE)),
        asg("w_due_past", due_at=PAST), asg("w_due_past_late", due_at=PAST, allow_late=True),
        asg("w_due_future", due_at=FUTURE), asg("w_due_future_naive", due_at=FUTURE_NAIVE),
        asg("w_due_future_dt", due_at=dt(FUTURE)), asg("w_due_future_naive_dt", due_at=dt(FUTURE_NAIVE)),
        asg("w_due_past_naive_dt", due_at=dt(PAST_NAIVE)), asg("w_due_now", due_at=now_str),
        asg("w_ex_extend", due_at=PAST), exc("w_ex_extend", due_at=FUTURE),
        asg("w_ex_extend_dt", due_at=PAST), exc("w_ex_extend_dt", due_at=dt(FUTURE_NAIVE)),
        asg("w_ex_resub", due_at=PAST), exc("w_ex_resub", allow_resubmission=True),
        asg("w_ex_resub_past", due_at=PAST), exc("w_ex_resub_past", due_at=PAST, allow_resubmission=True),
        asg("w_ex_nodue", due_at=FUTURE), exc("w_ex_nodue"),
        asg("w_ex_past", due_at=FUTURE), exc("w_ex_past", due_at=PAST),
        asg("w_ex_past_late", due_at=FUTURE, allow_late=True), exc("w_ex_past_late", due_at=PAST),
        asg("w_closed", status="closed", due_at=FUTURE),
        asg("w_closed_ex", status="closed", due_at=PAST), exc("w_closed_ex", due_at=FUTURE),
        asg("w_closed_ex_naive_dt", status="closed", due_at=PAST), exc("w_closed_ex_naive_dt", due_at=dt(FUTURE_NAIVE)),
        asg("w_closed_ex_dt", status="closed", due_at=PAST), exc("w_closed_ex_dt", due_at=dt(FUTURE)),
        asg("w_closed_ex_past", status="closed", due_at=FUTURE), exc("w_closed_ex_past", due_at=PAST),
        asg("w_closed_ex_nodue", status="closed", due_at=FUTURE), exc("w_closed_ex_nodue"),
    ]
    names = ["w_ended", "w_scheduled", "w_active", "w_start_future", "w_start_future_naive_dt", "w_start_past",
             "w_start_past_naive", "w_start_past_dt", "w_start_past_naive_dt", "w_due_past", "w_due_past_late",
             "w_due_future", "w_due_future_naive", "w_due_future_dt", "w_due_future_naive_dt",
             "w_due_past_naive_dt", "w_due_now", "w_ex_extend", "w_ex_extend_dt", "w_ex_resub", "w_ex_resub_past",
             "w_ex_nodue", "w_ex_past", "w_ex_past_late", "w_closed", "w_closed_ex", "w_closed_ex_naive_dt",
             "w_closed_ex_dt", "w_closed_ex_past", "w_closed_ex_nodue"]
    add("web_status_window_exceptions", web_setup,
        [web(name, submit=bool(index % 2)) for index, name in enumerate(names)])

    # 3. Offline path: device frozen time against start, due, exceptions and closed assignments.
    offline_setup = [
        asg("o_active"),
        asg("o_start", starts_at=FUTURE), asg("o_start_ok", starts_at="2026-11-17T00:00:00+00:00"),
        asg("o_due", due_at="2026-11-15T00:00:00+00:00"),
        asg("o_due_late", due_at="2026-11-15T00:00:00+00:00"),
        asg("o_due_allow", due_at="2026-11-15T00:00:00+00:00", allow_late=True),
        asg("o_ex", due_at="2026-11-12T00:00:00+00:00"), exc("o_ex", due_at="2026-11-19T00:00:00+00:00"),
        asg("o_closed_ok", status="closed", due_at="2026-11-25T00:00:00+00:00"),
        asg("o_closed_naive_dt", status="closed", due_at=dt("2026-11-25T00:00:00")),
        asg("o_closed_ex", status="closed", due_at=PAST), exc("o_closed_ex", due_at="2026-11-30T00:00:00+00:00"),
        asg("o_closed_ex_dt", status="closed", due_at=PAST), exc("o_closed_ex_dt", due_at=dt("2026-11-30T00:00:00")),
        asg("o_closed_nodue", status="closed"),
        asg("o_closed_past", status="closed", due_at="2026-11-25T00:00:00+00:00"),
        asg("o_closed_ex_nodue", status="closed", due_at=FUTURE), exc("o_closed_ex_nodue"),
        asg("o_dev"),
    ]
    add("offline_window_and_device", offline_setup, [
        off("o_active", effective="2026-11-18T00:00:00+00:00"),
        off("o_start", effective="2026-11-18T00:00:00+00:00"),
        off("o_start_ok", effective="2026-11-18T00:00:00+00:00"),
        off("o_due", effective="2026-11-14T00:00:00+00:00"),
        off("o_due_late", effective="2026-11-16T00:00:00+00:00"),
        off("o_due_allow", effective="2026-11-16T00:00:00+00:00"),
        off("o_ex", effective="2026-11-15T00:00:00+00:00"),
        off("o_closed_ok", effective="2026-11-19T00:00:00+00:00"),
        off("o_closed_naive_dt", effective="2026-11-19T00:00:00+00:00"),
        off("o_closed_ex", effective="2026-11-19T00:00:00+00:00"),
        off("o_closed_ex_dt", effective="2026-11-19T00:00:00+00:00"),
        off("o_closed_nodue", effective="2026-11-19T00:00:00+00:00"),
        off("o_closed_past", effective="2026-11-26T00:00:00+00:00"),
        off("o_closed_ex_nodue", effective="2026-11-19T00:00:00+00:00"),
        off("o_dev", device="dev_missing"),
        off("o_dev", device="dev_rev"),
        off("o_dev", epoch=2),
        step("s1", {"assignment_id": "o_dev", "body": "기기 답안", "expected_version": 99, "submit": True},
             offline={"effective_at": dt("2026-11-18T00:00:00+00:00"), "device_id": "dev1", "operation_id": "op_dev_ok",
                      "payload_hash": "h1", "epoch": 1, "created_ms": None}),
    ])

    # 4. Offline ledger, replay, conflicts, late markers and offline/web state transitions.
    add("offline_ledger_and_state", [
        asg("a_off", due_at="2026-11-15T00:00:00+00:00", allow_late=True),
        asg("a_off2"), asg("a_off3"),
        asg("a_off4", due_at="2026-11-15T00:00:00+00:00", allow_late=True),
        asg("a_off5"), asg("a_off6"), asg("a_off7"), asg("a_off8"),
    ], [
        off("a_off", effective="2026-11-14T00:00:00+00:00", op="op1", payload_hash="h1"),
        off("a_off", effective="2026-11-14T00:00:00+00:00", op="op1", payload_hash="h1"),
        off("a_off", effective="2026-11-14T00:00:00+00:00", op="op1", payload_hash="h2"),
        off("a_off", effective="2026-11-14T00:00:00+00:00", op="op2", payload_hash="h3"),
        off("a_off", effective="2026-11-14T00:00:00+00:00", op="op3", payload_hash="h4", body="다른 답안"),
        web("a_off", version=1),
        off("a_off2", op="op4", submit=False, created=None),
        off("a_off2", op="op5", submit=False, payload_hash="h5"),
        web("a_off2", version=2),
        web("a_off2", version=3),
        off("a_off3", op="op6", payload_hash="h6", created=CREATED_MS),
        off("a_off4", effective="2026-11-14T00:00:00+00:00", op="op7", payload_hash="h7",
            created=int(datetime(2026, 11, 16, tzinfo=timezone.utc).timestamp() * 1000)),
        off("a_off5", op="op8", payload_hash="h8", before=[
            answer_doc("a_off5", current_version=2, submission_status="draft")]),
        off("a_off6", op="op9", payload_hash="h9", before=[
            answer_doc("a_off6", submission_status="resubmission_complete"), version_doc("a_off6", body="기기 답안")]),
        off("a_off7", op="op10", payload_hash="h10", before=[answer_doc("a_off7")]),
        web("a_off7", version=1, before=None),
        web("a_off8", version=1, submit=True, before=[answer_doc("a_off8"), version_doc("a_off8")]),
        web("a_off8", version=1, submit=True, before=[
            answer_doc("a_off8", submission_status="resubmission_complete")]),
    ])

    # 5. Web path: optimistic lock, versions, drafts, submit, idempotent resubmit, rejected edits.
    add("web_versions_and_lock", [
        asg("a_web"), asg("a_web2"), asg("a_web3"),
    ], [
        step("s1", {"assignment_id": "a_web", "body": "초안"}),
        web("a_web", version=True),
        step("s1", {"assignment_id": "a_web", "body": "초안", "expected_version": "0"}),
        web("a_web", version=5),
        web("a_web", version=0, body="초안"),
        web("a_web", version=1, body="초안 수정"),
        web("a_web", version=2, body="최종 답안", submit=True),
        web("a_web", version=3, body="최종 답안", submit=True),
        web("a_web", version=3, body="바뀐 최종 답안", submit=True),
        web("a_web", version=3, body="최종 답안", submit=False),
        web("a_web", version=2, body="최종 답안", submit=True),
        web("a_web2", version=3, submit=True, before=[
            answer_doc("a_web2", current_version=3, submission_status="draft")]),
        web("a_web2", version=4, submit=True),
        web("a_web3", version=0, body="구조화", submit=True, structured_answer={"k": 1}),
        web("a_web3", version=1, body="구조화", submit=True, structured_answer={"k": 1}),
        web("a_web3", version=1, body="구조화", submit=True, structured_answer={"k": 2}),
        web("a_web3", version=1, body="구조화", submit=True),
    ])

    # 6. Automatic grading for every question type, drafts and ungraded submissions.
    pairs_ok = {"$opaque": {"student": "s1", "assignment": "g_match", "problem": "p_match",
                            "pairs": [["L1", "R1"], ["L2", "R2"]]}}
    pairs_part = {"$opaque": {"student": "s1", "assignment": "g_match_part", "problem": "p_match",
                              "pairs": [["L1", "R1"], ["L2", "R1"]]}}
    add("grading_by_question_type", [
        asg("g_tf", prob("true_false", TF_CONFIG)), asg("g_tf_body", prob("true_false", TF_CONFIG)),
        asg("g_mc", prob("multiple_choice", MC_CONFIG)), asg("g_mc_wrong", prob("multiple_choice", MC_CONFIG)),
        asg("g_mc_draft", prob("multiple_choice", MC_CONFIG)),
        asg("g_mc_rubric", prob("multiple_choice", MC_CONFIG, rubrics=[{"id": "r1"}, {"id": "r2"}])),
        asg("g_ord", prob("ordering", ORD_CONFIG)), asg("g_ord_wrong", prob("ordering", ORD_CONFIG)),
        asg("g_sa", prob("short_answer", SA_CONFIG)), asg("g_sa_wrong", prob("short_answer", SA_CONFIG)),
        asg("g_fib", prob("fill_in_blank", FIB_CONFIG)),
        asg("g_match", prob("matching", MATCH_CONFIG, pid="p_match")),
        asg("g_match_part", prob("matching", MATCH_CONFIG, pid="p_match")),
        asg("g_essay"), asg("g_essay_rubric", prob(rubrics=[{"id": "r1"}])),
        asg("g_noconfig", prob("short_answer", {})), asg("g_notype", prob(None, {"max_score": 1})),
        asg("g_noid", {"title": "id 없음", "question_type": "multiple_choice", "question_config": MC_CONFIG}),
        asg("g_empty_snapshot", {}),
    ], [
        web("g_tf", body="", submit=True, structured_answer={"selected": True}),
        web("g_tf_body", body="거짓", submit=True),
        web("g_mc", body="", submit=True, structured_answer={"selected_option_id": "o1"}),
        web("g_mc_wrong", body="", submit=True, structured_answer={"selected_option_id": "o2"}),
        web("g_mc_draft", body="", structured_answer={"selected_option_id": "o1"}),
        web("g_mc_rubric", body="", submit=True, structured_answer={"selected_option_id": "o1"}),
        web("g_ord", body="", submit=True, structured_answer={"ordered_ids": ["i1", "i2", "i3"]}),
        web("g_ord_wrong", body="", submit=True, structured_answer={"ordered_ids": ["i2", "i1", "i3"]}),
        web("g_sa", body="", submit=True, structured_answer={"text": "광합성"}),
        web("g_sa_wrong", body="모름", submit=True),
        web("g_fib", body="", submit=True, structured_answer={"blanks": {"b1": "이산화탄소", "b2": "질소"}}),
        web("g_match", body="", submit=True, structured_answer={"pairs": pairs_ok}),
        web("g_match_part", body="", submit=True, structured_answer={"pairs": pairs_part}),
        web("g_essay", body="서술형 답안", submit=True),
        web("g_essay_rubric", body="서술형 답안", submit=True),
        web("g_noconfig", body="답", submit=True),
        web("g_notype", body="답", submit=True),
        web("g_noid", body="", submit=True, structured_answer={"selected_option_id": "o1"}),
        web("g_empty_snapshot", body="답", submit=True),
    ])

    # 7. Attaching uploaded media to the new version.
    add("media_attachment", [
        asg("a_media"), asg("a_media_other"), asg("a_media_2"),
        ["answerMedia", "m_ok", {"student_id": "s1", "assignment_id": "a_media"}],
        ["answerMedia", "m_ok2", {"student_id": "s1", "assignment_id": "a_media"}],
        ["answerMedia", "m_linked", {"student_id": "s1", "assignment_id": "a_media", "answer_version_id": "old_v"}],
        ["answerMedia", "m_other_student", {"student_id": "s2", "assignment_id": "a_media"}],
        ["answerMedia", "m_other_assignment", {"student_id": "s1", "assignment_id": "a_media_other"}],
        ["answerMedia", "m_ok3", {"student_id": "s1", "assignment_id": "a_media_2"}],
        ["answerMedia", "m_replay", {"student_id": "s1", "assignment_id": "a_media_2"}],
    ], [
        web("a_media", version=0),
        web("a_media", version=1, media_ids=[]),
        web("a_media", version=2, media_ids="m_ok"),
        web("a_media", version=3, media_ids={"m_ok": 1}),
        web("a_media", version=9, media_ids=["m_ok"]),
        web("a_media", version=4, media_ids=["m_missing", "m_other_student", "m_other_assignment",
                                              "m_linked", "m_ok"]),
        web("a_media", version=5, media_ids=["m_ok2"], submit=True),
        web("a_media", version=6, media_ids=["m_ok2"], submit=True),
        off("a_media_2", op="op_m1", media_ids=["m_ok3"]),
        off("a_media_2", op="op_m1", media_ids=["m_replay"]),
    ])
    return cases
