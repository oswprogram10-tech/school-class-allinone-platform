"""Synthetic cases and a replay harness for the class game report golden (plan 4-5, step a1).

tests/fixtures/game_report_golden_4_5.json was recorded from
GameReportMixin.get_class_game_report (cloud/game_service_report.py) BEFORE that
method was split into smaller private methods, and is replayed afterwards. Each
case seeds a small synthetic class world in the in-memory Firestore fake used by
the existing service tests, then calls ``service.get_class_game_report(actor,
class_id)`` for a list of (actor, class id) steps. For every step it records the
result (or the error kind, status, code and message) and the ordered list of
every storage call the service made (collection(name), where(...), stream,
document(id), get, and each snapshot a stream yielded). A move that changes the
result, the order of the report sections, the order of storage reads, or which
error comes first fails the replay. The clock is fixed (generated_at). Synthetic
data only; no emulator, network or real account.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_game_report import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from cloud import game_service_report as report_module
from cloud.game_service import GameService
from cloud.identity import IdentityError

try:
    from test_firebase_learning_extensions import MockFirestore, MockIdentityService
except ImportError:
    from tests.test_firebase_learning_extensions import MockFirestore, MockIdentityService

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "game_report_golden_4_5.json"
FIXED_NOW = datetime(2026, 11, 20, 1, 0, tzinfo=timezone.utc)
ACTORS = {
    "teacher": {"id": "t_cloud_1", "role": "teacher", "name": "합성 담임"},
    "other_teacher": {"id": "t_cloud_2", "role": "teacher", "name": "합성 타교사"},
    "co_read": {"id": "t_co_read", "role": "teacher"},
    "co_write": {"id": "t_co_write", "role": "teacher"},
    "no_uid": {"id": "t_no_uid", "role": "teacher"},
    "inactive": {"id": "t_inactive", "role": "teacher"},
    "no_profile": {"id": "t_no_profile", "role": "teacher"},
    "student": {"id": "s1", "role": "student", "name": "김하늘"},
    "admin": {"id": "a1", "role": "admin"},
    "bare_teacher": {"role": "teacher"},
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
    """Case data spells datetimes as {"$dt": iso}; a naive iso string stays naive."""
    if isinstance(value, dict):
        if set(value) == {"$dt"}:
            return datetime.fromisoformat(value["$dt"])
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
            self._log.append(f"row:{snap.id}")
            yield snap


class _LogQuery:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def where(self, field, op, value):
        self._log.append(f"where:{field}{op}{value!r}")
        return _LogQuery(self._inner.where(field, op, value), self._log)

    def order_by(self, field, direction="ASCENDING"):
        self._log.append(f"order_by:{field} {direction}")
        return _LogQuery(self._inner.order_by(field, direction), self._log)

    def limit(self, count):
        self._log.append(f"limit:{count}")
        return _LogQuery(self._inner.limit(count), self._log)

    def stream(self, *args, **kwargs):
        self._log.append("stream")
        return _LogStream(self._inner.stream(*args, **kwargs), self._log)


class _LogDocument:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def get(self, *args, **kwargs):
        self._log.append("get")
        return self._inner.get(*args, **kwargs)


class _LogCollection(_LogQuery):
    def document(self, doc_id=None):
        self._log.append(f"doc:{doc_id}")
        return _LogDocument(self._inner.document(doc_id), self._log)


class RecordingFirestore:
    """Wraps a seeded MockFirestore so reads are logged. Seeding goes to the inner fake."""

    def __init__(self, inner):
        self._inner = inner
        self.calls = []

    def collection(self, name):
        self.calls.append(f"collection:{name}")
        return _LogCollection(self._inner.collection(name), self.calls)

    def __getattr__(self, name):
        return getattr(self._inner, name)


# ---------------------------------------------------------------- harness
def seed(db):
    def put(collection, doc_id, data):
        db.collection(collection).document(doc_id).set(data)

    put("teachers", "t_cloud_1", {"id": "t_cloud_1", "uid": "uid_t_1", "name": "합성 담임", "active": True})
    put("teachers", "t_cloud_2", {"id": "t_cloud_2", "uid": "uid_t_2", "name": "합성 타교사", "active": True})
    put("teachers", "t_co_read", {"id": "t_co_read", "uid": "uid_co_read", "name": "공동1", "active": True})
    put("teachers", "t_co_write", {"id": "t_co_write", "uid": "uid_co_write", "name": "공동2", "active": True})
    put("teachers", "t_no_uid", {"id": "t_no_uid", "name": "uid 없음", "active": True})
    put("teachers", "t_inactive", {"id": "t_inactive", "uid": "uid_inactive", "name": "비활성", "active": False})
    put("classes", "c1", {"id": "c1", "active": True, "owner_id": "t_cloud_1"})
    put("classes", "c2", {"id": "c2", "active": True, "owner_id": "t_cloud_2"})
    put("classes", "c_off", {"id": "c_off", "active": False, "owner_id": "t_cloud_1"})
    put("classes", "c_arch", {"id": "c_arch", "active": True, "status": "archived", "owner_id": "t_cloud_1"})
    put("classTeacherGrants", "c1__t_co_read", {"actions": ["read"], "status": "active"})
    put("classTeacherGrants", "c1__t_co_write", {"actions": ["write"], "status": "active"})
    for student_id, name, active in (("s1", "김하늘", True), ("s2", "나바다", True), ("s3", "다라", False)):
        put("students", student_id, {"id": student_id, "name": name, "active": True})
        put("classMemberships", f"c1__{student_id}",
            {"class_id": "c1", "student_id": student_id, "active": active})
    put("students", "s9", {"id": "s9", "name": "라마", "active": True})
    put("classMemberships", "c2__s9", {"class_id": "c2", "student_id": "s9", "active": True})


def capture(function):
    try:
        return {"result": jsonable(function())}
    except IdentityError as error:
        return {"error": {"status": error.status, "code": error.code, "message": str(error)}}
    except Exception as error:  # recorded, so a changed failure mode is caught too
        return {"exception": {"type": type(error).__name__, "message": str(error)}}


def run_case(case_args):
    with mock.patch.object(report_module, "datetime", FixedDatetime):
        base = MockFirestore()
        seed(base)
        for collection, doc_id, data in case_args.get("setup", []):
            base.collection(collection).document(doc_id).set(decode(data))
        db = RecordingFirestore(base)
        service = GameService(MockIdentityService(db))
        steps = []
        for actor_key, class_id in case_args["calls"]:
            del db.calls[:]
            out = capture(lambda: service.get_class_game_report(ACTORS[actor_key], class_id))
            out["db_calls"] = list(db.calls)
            steps.append(out)
        return steps


def record():
    """Write the fixture from the CURRENT code. Run it only on the pre-split code."""
    cases = []
    for case in CASES():
        cases.append({"name": case["name"], "args": case["args"], "expected": run_case(case["args"])})
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps({"cases": cases}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- case builders
def dt(text):
    return {"$dt": text}


DROP = object()


def _apply(data, extra):
    for key in [key for key, value in data.items() if value is DROP]:
        del data[key]
    for key, value in extra.items():
        if value is DROP:
            data.pop(key, None)
        else:
            data[key] = value
    return data


def member(student_id, active=True, class_id="c1", **extra):
    return ["classMemberships", f"{class_id}__{student_id}",
            _apply({"class_id": class_id, "student_id": student_id, "active": active}, extra)]


def student(student_id, name):
    return ["students", student_id, {"id": student_id, "name": name, "active": True}]


def room(doc_id, game_id, participants, status="running", class_id="c1", **extra):
    data = {"class_id": class_id, "status": status, "participants": participants}
    if game_id is not None:
        data["game_id"] = game_id
    return ["gameRooms", doc_id, _apply(data, extra)]


def player(joined=None, seen=None, **extra):
    data = {}
    if joined is not None:
        data["joined_at"] = joined
    if seen is not None:
        data["last_seen_at"] = seen
    return _apply(data, extra)


def log(doc_id, game_id, student_id, event_type, created, class_id="c1", **extra):
    return ["gameActivityLogs", doc_id, _apply({
        "id": doc_id, "game_id": game_id, "class_id": class_id, "student_id": student_id,
        "event_type": event_type, "details": {"score": 10}, "sequence": 1, "created_at": created}, extra)]


def mini(doc_id, game_id, student_id, correct, created, **extra):
    return ["gameActivityLogs", doc_id, _apply({
        "id": doc_id, "game_id": game_id, "class_id": "c1", "student_id": student_id,
        "event_type": "minigame_answer", "verification_contract": "mini-answer-v1",
        "score_source": "server_answer_validation", "official_grade": False,
        "question_id": 0, "answer_correct": correct, "created_at": created}, extra)]


def sess(doc_id, game_id, status, created, class_id="c1", **extra):
    data = {"id": doc_id, "class_id": class_id, "status": status, "set_id": "set1",
            "owner_id": "t_cloud_1", "created_at": created}
    if game_id is not None:
        data["game_id"] = game_id
    return ["gameContentSessions", doc_id, _apply(data, extra)]


def prog(doc_id, session_id, game_id, student_id, attempts, solved, score, max_score, updated,
         class_id="c1", **extra):
    data = {"class_id": class_id, "session_id": session_id, "student_id": student_id,
            "problem_id": "q", "attempts": attempts, "solved": solved, "score": score,
            "max_score": max_score, "updated_at": updated}
    if game_id is not None:
        data["game_id"] = game_id
    return ["gameContentProgress", doc_id, _apply(data, extra)]


def att(doc_id, session_id, game_id, student_id, is_correct, created, class_id="c1", **extra):
    data = {"class_id": class_id, "session_id": session_id, "student_id": student_id,
            "problem_id": "q", "is_correct": is_correct, "created_at": created}
    if game_id is not None:
        data["game_id"] = game_id
    return ["gameContentAttempts", doc_id, _apply(data, extra)]


def module(game_id, name):
    return ["gameModules", game_id, {} if name is DROP else {"name": name}]


def CASES():
    cases = []

    def add(name, setup, calls=(("teacher", "c1"),)):
        cases.append({"name": name, "args": jsonable({"setup": setup, "calls": [list(c) for c in calls]})})

    # 1. Empty class, and a class that only has records in a different class.
    add("empty_class", [log("other", "alley8", "s9", "round_complete", dt("2026-10-25T01:10:00+00:00"), class_id="c2")],
        [("teacher", "c1"), ("other_teacher", "c2"), ("teacher", " c1 ")])

    # 2. Access errors: which error comes first (class id check, then actor/class access).
    add("access_errors", [], [
        ("other_teacher", "c1"), ("student", "c1"), ("nobody", "c1"), ("bare_teacher", "c1"),
        ("no_uid", "c1"), ("inactive", "c1"), ("no_profile", "c1"), ("admin", "c1"),
        ("co_read", "c1"), ("co_write", "c1"),
        ("teacher", "bad id!"), ("nobody", "bad id!"), ("student", "bad id!"), ("other_teacher", "bad/id"),
        ("teacher", ""), ("teacher", None), ("teacher", 5), ("teacher", "   "),
        ("teacher", "c_missing"), ("teacher", "c_off"), ("teacher", "c_arch"), ("student", "c_missing"),
        ("teacher", " c1 "),
    ])

    # 3. Roster shapes resolved by _class_roster (name fallbacks, bad memberships) feeding a room.
    add("roster_shapes", [
        student("s4", ""), student("s5", "김하늘"), ["students", "s8", {"id": "s8", "active": True}],
        student("s10", "  "),
        member("s4"), member("s5"), member("s6"), member("s8"), member("s10"),
        ["classMemberships", "c1__bad1", {"class_id": "c1", "student_id": 5, "active": True}],
        ["classMemberships", "c1__bad2", {"class_id": "c1", "student_id": "", "active": True}],
        ["classMemberships", "c1__bad3", {"class_id": "c1", "student_id": "s7", "active": "true"}],
        ["classMemberships", "c1__bad4", {"class_id": "c1", "student_id": "s7"}],
        ["classMemberships", "c1__bad5", {}],
        room("drawer-sort__c1", "drawer-sort", {
            "s1": player("2026-10-25T01:00:00+00:00"), "s4": player("2026-10-25T01:01:00+00:00"),
            "s5": player("2026-10-25T01:02:00+00:00"), "s6": player("2026-10-25T01:03:00+00:00"),
            "s8": player("2026-10-25T01:04:00+00:00"), "s10": player("2026-10-25T01:05:00+00:00"),
            "s7": player("2026-10-25T01:06:00+00:00"), "s3": player("2026-10-25T01:07:00+00:00")}),
    ])

    # 4. Room shapes: roster filtering, empty rooms, missing game_id, odd players and time values.
    add("room_shapes", [
        room("fraction_blitz__c1", "fraction_blitz", {
            "s1": player(dt("2026-10-25T01:00:00+00:00"), "2026-10-25T01:05:00+00:00"),
            "s2": player(dt("2026-10-25T01:01:00"), None),
            "s3": player("2026-10-25T01:00:00+00:00"), "ghost": player("2026-10-25T01:00:00+00:00")}),
        room("donut__c1", "donut", {}),
        room("pico__c1", "pico", {"s3": player("2026-10-25T01:00:00+00:00"), "ghost": player("x")}),
        room("alley8__c1", None, {"s1": player("2026-10-25T01:00:00Z", 5)}, status="stopped"),
        ["gameRooms", "edu-road__c1", {"class_id": "c1", "status": "running", "game_id": None,
                                    "participants": {"s1": None, "s2": "text"}}],
        room("plainid", None, {"s2": player("not-a-date", "2026-10-25T01:00:00Z")}),
        ["gameRooms", "colorful-lab__c1", {"class_id": "c1"}],
        room("fraction_blitz__c1b", "fraction_blitz", {"s2": player("2026-10-25T02:00:00+00:00")}, status="stopped"),
        room("drawer-sort__c2", "drawer-sort", {"s9": player("2026-10-25T01:00:00+00:00")}, class_id="c2"),
        room("shape-clippers__c1", "shape-clippers", {"s2": player(), "s1": player()}, status=DROP),
    ])

    # 5. SDK results: run_id match / mismatch, server check vs device report, mistakes, titles.
    add("sdk_results", [
        student("s4", "김하늘"), member("s4"),
        room("alley8__c1", "alley8", {
            "s4": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {
                "run_id": "r1", "score": 5, "max_score": 5, "correct": 5, "total": 5,
                "content_check": "oops", "at": "2026-10-25T01:10:00+00:00"}},
            "s1": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {
                "run_id": "r1", "score": 3, "max_score": 5, "correct": 3, "total": 5,
                "content_check": {"mistakes": [{"q": 1}, {"q": 4}]}, "at": dt("2026-10-25T01:11:00")}},
            "s2": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {
                "run_id": "old", "score": 9, "max_score": 9, "at": "2026-10-25T01:12:00+00:00"}},
            "s3": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {"run_id": "r1", "score": 1}},
            "ghost": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {"run_id": "r1", "score": 1}}},
            run_id="r1", content_set_id="cs1", content_set_title="분수 짝맞추기"),
        room("donut__c1", "donut", {
            "s1": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {
                "run_id": "r9", "score": 7, "max_score": 10, "correct": 7, "total": 10, "at": None,
                "content_check": {}}},
            "s2": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": "not a dict"}},
            run_id="r9", content_set_title="세트 없이 제목만"),
        room("pico__c1", "pico", {
            "s1": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {
                "run_id": "r2", "content_check": {"mistakes": []}, "score": 0, "at": 5}},
            "s2": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {
                "run_id": "r2", "content_check": {"other": 1}, "score": 2}}},
            run_id="r2", content_set_id="cs2", content_set_title="가" * 150),
        room("word_match__c1", "word_match", {
            "s1": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {"score": 4}},
            "s2": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {}}},
            content_set_id="", content_set_title=None),
        room("drawer-sort__c1", "drawer-sort", {
            "s1": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {"run_id": "r5", "score": 2}},
            "s2": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {}}},
            run_id="r5", content_set_id="cs5", content_set_title=123),
        room("edu-road__c1", "edu-road", {
            "s3": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {"run_id": "r6", "score": 2}}},
            run_id="r6", content_set_id="cs6"),
        room("shape-clippers__c1", "shape-clippers", {
            "s1": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": {"run_id": "r7"}},
            "s2": {"joined_at": "2026-10-25T01:00:00+00:00", "sdk_result": None}},
            run_id="r7", content_set_id="cs7", content_set_title="  "),
    ])

    # 6. General activity: latest tracking, ties, odd timestamps, ignored rows.
    add("activity_general", [
        student("s4", "김하늘"), member("s4"),
        log("e1", "drawer-sort", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("e2", "drawer-sort", "s1", "finish", dt("2026-10-25T01:05:00+00:00")),
        log("e3", "drawer-sort", "s1", "retry", dt("2026-10-25T01:03:00+00:00")),
        log("e4", "drawer-sort", "s1", "tie", "2026-10-25T01:05:00Z"),
        log("e5", "drawer-sort", "s1", "nodate", None),
        log("e6", "drawer-sort", "s1", "garbage", "not-a-date"),
        log("e7", "drawer-sort", "s2", None, dt("2026-10-25T01:06:00")),
        log("e8", "drawer-sort", "s4", "play", 5),
        log("e9", "drawer-sort", "s3", "play", dt("2026-10-25T01:00:00+00:00")),
        log("e10", "drawer-sort", "ghost", "play", dt("2026-10-25T01:00:00+00:00")),
        log("e11", "drawer-sort", "s1", "play", dt("2026-10-25T09:00:00+00:00"), class_id="c2"),
        log("n1", 5, "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("n2", "", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("n3", None, "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("n4", DROP, "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("n5", "shape-clippers", DROP, "play", dt("2026-10-25T01:00:00+00:00")),
        log("n6", "shape-clippers", 7, "play", dt("2026-10-25T01:00:00+00:00")),
        log("u1", "edu-road", "s1", "play", None),
        log("u2", "edu-road", "s2", "play", "garbage"),
        log("u3", "edu-road", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("u4", "edu-road", "s1", "later", "2026-10-25T01:00:01+00:00"),
        log("u5", "edu-road", "s2", "same", "2026-10-25T01:00:00+00:00"),
        log("m1", "colorful-lab", "s1", "play", dt("2026-10-25T01:00:00")),
        log("m2", "colorful-lab", "s1", "play", dt("2026-10-25T01:00:00+09:00")),
        log("m3", "colorful-lab", "s2", "play", "2026-10-25T01:00:00"),
    ])

    # 7. Verified mini-game answers vs one broken condition each (those fall back to activity).
    near = [
        ("x1", "fraction_blitz", {"event_type": "minigame_score"}),
        ("x2", "fraction_blitz", {"verification_contract": "mini-answer-v2"}),
        ("x3", "fraction_blitz", {"verification_contract": DROP}),
        ("x4", "fraction_blitz", {"score_source": "student_device_report"}),
        ("x5", "fraction_blitz", {"official_grade": True}),
        ("x6", "fraction_blitz", {"official_grade": DROP}),
        ("x7", "fraction_blitz", {"official_grade": 0}),
        ("x8", "fraction_blitz", {"question_id": True}),
        ("x9", "fraction_blitz", {"question_id": "1"}),
        ("x10", "fraction_blitz", {"question_id": 1.0}),
        ("x11", "fraction_blitz", {"question_id": None}),
        ("x12", "fraction_blitz", {"answer_correct": 1}),
        ("x13", "fraction_blitz", {"answer_correct": "true"}),
        ("x14", "fraction_blitz", {"answer_correct": DROP}),
        ("x15", "alley8", {}),
        ("x16", "drawer-sort", {}),
    ]
    add("minigame_answers", [
        student("s4", "김하늘"), member("s4"),
        mini("v1", "fraction_blitz", "s1", True, dt("2026-10-25T01:06:00+00:00")),
        mini("v2", "fraction_blitz", "s1", False, dt("2026-10-25T01:07:00+00:00")),
        mini("v3", "fraction_blitz", "s3", True, dt("2026-10-25T01:08:00+00:00")),
        mini("v4", "fraction_blitz", "s2", True, "2026-10-25T01:04:00Z"),
        mini("v5", "fraction_blitz", "s4", True, None, question_id=7),
        mini("v6", "fraction_blitz", "ghost", True, dt("2026-10-25T01:09:00+00:00")),
        mini("v7", "fraction_blitz", "s1", True, dt("2026-10-25T01:07:00+00:00"), class_id="c2"),
        mini("w1", "word_match", "s2", False, dt("2026-10-25T02:00:00+00:00")),
        mini("w2", "word_match", "s2", True, dt("2026-10-25T01:59:00+00:00")),
        mini("w3", "word_match", "s1", True, "garbage"),
        mini("w4", "word_match", "s1", True, dt("2026-10-25T02:01:00+00:00")),
        mini("w5", "word_match", "s1", False, dt("2026-10-25T02:01:00+00:00")),
    ] + [mini(doc_id, game_id, "s1", True, dt(f"2026-10-25T03:{index:02d}:00+00:00"), **extra)
         for index, (doc_id, game_id, extra) in enumerate(near)]
      + [mini("y1", "word_match", "s2", True, dt("2026-10-25T04:00:00+00:00"), official_grade=True)])

    # 8. Question-game results: finished sessions only, game_id fallbacks, rollups, time values.
    add("content_results", [
        student("s4", "김하늘"), member("s4"),
        sess("sA", "question-quiz", "completed", "2026-10-25T02:00:00+00:00"),
        sess("sB", "question-quiz", "running", "2026-10-25T03:00:00+00:00"),
        sess("sD", "question-quiz", "ended", dt("2026-10-25T05:00:00+00:00"), id="D-data-id"),
        sess("sC", "class-goal", "stopped", "2026-10-25T04:00:00+00:00"),
        sess("sE", "class-goal", DROP, "2026-10-25T04:30:00+00:00"),
        sess("sF", "class-goal", "paused", "2026-10-25T04:40:00+00:00"),
        sess("sG", "question-quiz", "completed", "2026-10-25T02:00:00+00:00", class_id="c2"),
        sess("sH", 5, "completed", "2026-10-25T06:00:00+00:00"),
        sess("sI", "", "completed", "2026-10-25T06:00:00+00:00"),
        prog("p1", "sA", "question-quiz", "s1", 2, True, 3, 3, "2026-10-25T02:10:00+00:00"),
        prog("p2", "sA", None, "s1", 1, False, None, None, dt("2026-10-25T02:12:00+00:00")),
        prog("p3", "sD", "", "s2", None, "yes", 2, 4, None),
        prog("p4", "sB", "question-quiz", "s1", 1, True, 3, 3, "2026-10-25T03:01:00+00:00"),
        prog("p5", "sA", "question-quiz", "s3", 1, True, 3, 3, "2026-10-25T02:09:00+00:00"),
        prog("p6", DROP, "question-quiz", "s1", 1, True, 3, 3, "2026-10-25T02:09:00+00:00"),
        prog("p7", "nonexistent", "question-quiz", "s1", 1, True, 3, 3, "2026-10-25T02:09:00+00:00"),
        prog("p8", "sC", None, "s1", 1, True, 2, 2, "2026-10-25T04:05:00+00:00"),
        prog("p9", "sD", None, "s1", 1, True, 1, 3, "2026-10-25T05:05:00+00:00"),
        prog("p10", "sA", "ghost-game", "s2", 1, True, 3, 3, "2026-10-25T02:20:00+00:00"),
        prog("p11", "sA", 5, "s2", 1, True, 3, 3, "2026-10-25T02:21:00+00:00"),
        prog("p12", "sH", None, "s2", 1, True, 3, 3, "2026-10-25T02:22:00+00:00"),
        prog("p13", "sA", "question-quiz", "ghost", 1, True, 3, 3, "2026-10-25T02:23:00+00:00"),
        prog("p14", "sD", "question-quiz", "s4", 3, False, 0, 3, "garbage"),
        prog("p15", "sD", "question-quiz", "s1", 1, True, 3, 3, "2026-10-25T02:09:00+00:00", class_id="c2"),
        att("a1", "sA", "question-quiz", "s1", False, "2026-10-25T02:05:00+00:00"),
        att("a2", "sA", None, "s1", True, dt("2026-10-25T02:10:00+00:00")),
        att("a3", "sA", "question-quiz", "s1", False, "2026-10-25T02:12:00+00:00"),
        att("a4", "sA", "question-quiz", "s1", True, "2026-10-25T02:05:00+00:00"),
        att("a5", "sD", "question-quiz", "s2", "true", "2026-10-25T05:11:00+00:00"),
        att("a6", "sD", "question-quiz", "s2", None, None),
        att("a7", "sD", "question-quiz", "s2", True, "garbage"),
        att("a8", "sB", "question-quiz", "s1", True, "2026-10-25T00:00:00+00:00"),
        att("a9", "sA", "question-quiz", "ghost", True, "2026-10-25T00:00:00+00:00"),
        att("a10", "sD", "question-quiz", "s4", True, "2026-10-25T05:00:00+00:00", class_id="c2"),
        att("a11", "sA", "ghost-game", "s2", True, "2026-10-25T02:20:00+00:00"),
        att("a12", "sH", None, "s2", True, "2026-10-25T02:20:00+00:00"),
        att("a13", "sA", 5, "s2", True, "2026-10-25T02:20:00+00:00"),
        att("a14", "missing", "question-quiz", "s2", True, "2026-10-25T02:20:00+00:00"),
        att("a15", "sD", "question-quiz", "s4", True, "2026-10-25T05:00:00+09:00"),
    ])

    # 9. Only unfinished sessions: the progress and attempt reads must not happen.
    add("content_no_finished_session", [
        sess("sB", "question-quiz", "running", "2026-10-25T03:00:00+00:00"),
        sess("sE", "class-goal", DROP, "2026-10-25T04:30:00+00:00"),
        prog("p4", "sB", "question-quiz", "s1", 1, True, 3, 3, "2026-10-25T03:01:00+00:00"),
    ])

    # 10. Sessions without progress, latest session choice (ties, missing time / id), first-attempt note.
    add("content_sessions_only", [
        sess("s1a", "drawer-sort", "completed", "2026-10-25T02:00:00+00:00"),
        sess("s1b", "drawer-sort", "stopped", "2026-10-25T01:00:00+00:00"),
        sess("s1c", "drawer-sort", "running", "2026-10-25T09:00:00+00:00"),
        sess("s2a", "colorful-lab", "ended", DROP, id=DROP),
        sess("s2b", "colorful-lab", "completed", dt("2026-10-25T03:00:00+00:00")),
        sess("s3a", "shape-clippers", "completed", "2026-10-25T02:00:00+00:00"),
        sess("s3b", "shape-clippers", "completed", "2026-10-25T02:00:00Z"),
        sess("s4a", "edu-road", "completed", "2026-10-25T02:00:00+00:00", id=DROP),
        sess("s5a", "inst_game", "completed", "2026-10-25T02:00:00+00:00", id="data-id-5"),
        sess("s6a", "alley8", "completed", "2026-10-25T02:00:00+00:00"),
        prog("p1", "s6a", None, "s1", 1, True, 1, 1, "2026-10-25T02:10:00+00:00"),
        att("a1", "s6a", None, "s1", True, None),
        att("a2", "s6a", None, "s2", True, "2026-10-25T02:05:00+00:00"),
        prog("p2", "s6a", None, "s2", 1, True, 1, 1, "2026-10-25T02:11:00+00:00"),
        module("inst_game", "설치 게임"),
    ])

    # 11. Installed games: module name shapes (found, blank, missing, long, not a string, ties).
    add("installed_games", [
        module("inst_named", "  내 게임  "), module("inst_blank", "   "), module("inst_noname", DROP),
        module("inst_int", 5), module("inst_long", "나" * 150),
        module("inst_dupA", "같은이름"), module("inst_dupB", "같은이름"),
        room("inst_named__c1", "inst_named", {"s1": player("2026-10-25T01:00:00+00:00")}),
        log("i1", "inst_named", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("i2", "inst_blank", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("i3", "inst_noname", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("i4", "inst_int", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("i5", "inst_long", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("i6", "inst_missing", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("i7", "inst_dupB", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("i8", "inst_dupA", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("i9", "drawer-sort", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("i10", "alley8", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        sess("si", "inst_ses", "completed", "2026-10-25T02:00:00+00:00"),
        prog("pi", "si", None, "s1", 1, True, 1, 1, "2026-10-25T02:10:00+00:00"),
        prog("pi2", "si", "inst_prog_only", "s2", 1, True, 1, 1, "2026-10-25T02:10:00+00:00"),
        module("inst_ses", "세션 게임"),
    ])

    # 12a. record_kind matrix: every branch of the source and note rules (no mini-game answers).
    add("record_kind_matrix", [
        student("s4", "김하늘"), member("s4"),
        # activity_log wins over an sdk device report; no participation-only note.
        room("alley8__c1", "alley8", {"s1": {"joined_at": "2026-10-25T01:00:00+00:00",
                                              "sdk_result": {"score": 1}}}),
        log("k1", "alley8", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        # sdk_device_report only (with participation).
        room("donut__c1", "donut", {"s1": {"joined_at": "2026-10-25T01:00:00+00:00",
                                            "sdk_result": {"score": 1}}}),
        # sdk_server_checked, with and without a set title.
        room("pico__c1", "pico", {"s1": {"joined_at": "2026-10-25T01:00:00+00:00",
                                          "sdk_result": {"run_id": "r", "score": 1}}},
             run_id="r", content_set_id="cs", content_set_title="세트 제목"),
        room("shape-clippers__c1", "shape-clippers", {"s1": {"joined_at": "2026-10-25T01:00:00+00:00",
                                                              "sdk_result": {"score": 1}}},
             content_set_id="cs"),
        # participation only.
        room("edu-road__c1", "edu-road", {"s2": player("2026-10-25T01:00:00+00:00")}),
        # verified_results with participation (no participation-only note).
        room("colorful-lab__c1", "colorful-lab", {"s1": player("2026-10-25T01:00:00+00:00")}),
        sess("sc", "colorful-lab", "completed", "2026-10-25T02:00:00+00:00"),
        prog("pc", "sc", None, "s1", 1, True, 1, 1, "2026-10-25T02:10:00+00:00"),
        att("ac", "sc", None, "s1", True, "2026-10-25T02:05:00+00:00"),
        # verified_results beats sdk_server_checked and activity.
        room("question-quiz__c1", "question-quiz", {"s1": {"joined_at": "2026-10-25T01:00:00+00:00",
                                                           "sdk_result": {"run_id": "q", "score": 1}}},
             run_id="q", content_set_id="csq"),
        log("k2", "question-quiz", "s2", "play", dt("2026-10-25T01:00:00+00:00")),
        sess("sq", "question-quiz", "stopped", "2026-10-25T02:00:00+00:00"),
        prog("pq", "sq", None, "s2", 1, False, 0, 1, "2026-10-25T02:10:00+00:00"),
        # activity_log with participation.
        room("drawer-sort__c1", "drawer-sort", {"s1": player("2026-10-25T01:00:00+00:00")}),
        log("k3", "drawer-sort", "s2", "play", dt("2026-10-25T01:00:00+00:00")),
        # activity only, two students.
        log("k4", "class-goal", "s1", "play", dt("2026-10-25T01:00:00+00:00")),
        log("k5", "class-goal", "s4", "play", dt("2026-10-25T01:01:00+00:00")),
    ])

    # 12b. Mini-game ids: participation + verified answers only (quirk: participation note too),
    # and verified answers under a server-checked sdk result (sdk_server_checked wins).
    add("record_kind_minigames_a", [
        room("fraction_blitz__c1", "fraction_blitz", {"s1": player("2026-10-25T01:00:00+00:00")}),
        mini("a1", "fraction_blitz", "s1", True, dt("2026-10-25T01:06:00+00:00")),
        room("word_match__c1", "word_match", {"s1": {"joined_at": "2026-10-25T01:00:00+00:00",
                                                      "sdk_result": {"run_id": "r", "score": 1}}},
             run_id="r", content_set_id="cs", content_set_title="어휘 세트"),
        mini("a2", "word_match", "s1", False, dt("2026-10-25T01:06:00+00:00")),
    ])

    # 12c. Mini-game ids: sdk device report + verified answers (answers win), and
    # content results + verified answers + activity on one game (verified_results wins).
    add("record_kind_minigames_b", [
        room("fraction_blitz__c1", "fraction_blitz", {"s1": {"joined_at": "2026-10-25T01:00:00+00:00",
                                                              "sdk_result": {"score": 2}}}),
        mini("b1", "fraction_blitz", "s1", True, dt("2026-10-25T01:06:00+00:00")),
        log("b2", "word_match", "s2", "minigame_score", dt("2026-10-25T01:07:00+00:00")),
        mini("b3", "word_match", "s2", True, dt("2026-10-25T01:08:00+00:00")),
        sess("sw", "word_match", "completed", "2026-10-25T02:00:00+00:00"),
        prog("pw", "sw", None, "s1", 1, True, 1, 1, "2026-10-25T02:10:00+00:00"),
    ])

    # 12d. Activity next to verified answers on one game, no room (server_checked_answers wins over activity).
    add("record_kind_minigames_c", [
        log("c1", "fraction_blitz", "s2", "minigame_score", dt("2026-10-25T01:07:00+00:00")),
        mini("c2", "fraction_blitz", "s1", True, dt("2026-10-25T01:08:00+00:00")),
        room("word_match__c1", "word_match", {"s2": {"joined_at": "2026-10-25T01:00:00+00:00",
                                                      "sdk_result": {"score": 2}}}),
        log("c3", "word_match", "s2", "minigame_score", dt("2026-10-25T01:09:00+00:00")),
    ])
    return cases
