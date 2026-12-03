"""Synthetic cases and a replay harness for the classroom POST route table (plan 4-5, step b8).

tests/fixtures/start_server_post_golden_4_5.json was recorded from
ClassroomHTTPHandler.do_POST (서버/start_server.py) BEFORE that method was split
into smaller private methods, and is replayed afterwards. Each case resets the
module's shared state (game state, message list, connected students), seeds a
synthetic essay database (one teacher, one class, two students, fixed session
tokens) in a temporary SQLite file, and sends a list of POST steps through a
socket-free handler built on the existing fake in tests/test_classroom_server.py
(which loads the server module without starting it). Each step records:

* the return value of do_POST, or the exception that left it (kind and message);
* every call in order: the five earlier route dispatchers (recording fakes that
  answer a fixed true/false, so the full asking order is kept when all say no),
  has_session/same_origin, game_access.actor/is_teacher (real, wrapped), the
  essay store calls (authenticate, read_connection, each SQL statement and the
  row it fetched, log_game_event), append_message, scan_available_games (fake),
  json_response, send_response, send_header, end_headers, set_session;
* the response status, headers and body (JSON when it parses);
* the shared state after the step (game state, messages appended in the step,
  message counter, connected students) and the game activity log rows.

The clock is fixed inside the server module only (time.time and time.strftime);
the per-process session signing key is masked in Set-Cookie headers. Synthetic
data only; no network, no listening socket, no real account, key or student.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_start_server_post import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import copy
import hashlib
import json
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

try:
    from test_classroom_server import Handler as ClassroomHandler, server
except ImportError:
    from tests.test_classroom_server import Handler as ClassroomHandler, server

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "start_server_post_golden_4_5.json"
FIXED_TS = 1795000000.0
FIXED_CLOCK = "09:30:00"
SESSION_EXPIRES = 4102444800.0  # 2100-01-01, far past any test run
TEACHER, STUDENT, LONER, CLASS = "syn-teacher-1", "syn-student-1", "syn-student-2", "syn-class-1"
ESSAY_TOKENS = {"essay_teacher": "synthetic-token-teacher",
                "essay_student": "synthetic-token-student",
                "essay_loner": "synthetic-token-loner"}
# who -> (classroom cookie role, essay session token)
WHO = {
    "none": (None, None),
    "cls_student": ("student", None),
    "cls_teacher": ("teacher", None),
    "essay_teacher": (None, "synthetic-token-teacher"),
    "essay_student": (None, "synthetic-token-student"),
    "essay_loner": (None, "synthetic-token-loner"),
    "essay_bad_token": (None, "synthetic-token-unknown"),
    "cls_and_essay_student": ("student", "synthetic-token-student"),
}
DISPATCHERS = ("essay_api.dispatch", "inquiry_api.dispatch", "vote_gateway.relay",
               "game_api.dispatch", "game_gateway.relay")
GAMES = [{"id": "fraction_blitz", "title": "합성 게임 1"}, {"id": "word_match", "title": "합성 게임 2"}]
BASE_GAME_STATE = {"status": "IDLE", "active_game_id": "fraction_blitz", "started_at": None, "leaderboard": {}}


# ---------------------------------------------------------------- synthetic world
_WORLD = {}


def world():
    """One temporary essay database per process; activity logs are cleared per case."""
    if "service" not in _WORLD:
        from 서버.essay_service import EssayService
        _WORLD["tmp"] = tempfile.TemporaryDirectory(prefix="start_server_post_golden_")
        service = EssayService(Path(_WORLD["tmp"].name) / "golden.sqlite3")
        with service.connection() as db:
            now = "2026-11-20T00:00:00+00:00"
            for user_id, role, name in ((TEACHER, "teacher", "합성 담임"), (STUDENT, "student", "합성 학생"),
                                        (LONER, "student", "합성 무소속")):
                db.execute("INSERT INTO users(id,role,display_name,created_at) VALUES (?,?,?,?)",
                           (user_id, role, name, now))
            db.execute("INSERT INTO classes(id,name,teacher_id,created_at) VALUES (?,?,?,?)",
                       (CLASS, "합성 학급", TEACHER, now))
            db.execute("INSERT INTO class_members(class_id,student_id,status,joined_at) VALUES (?,?,?,?)",
                       (CLASS, STUDENT, "active", now))
            for user_id, token in ((TEACHER, ESSAY_TOKENS["essay_teacher"]), (STUDENT, ESSAY_TOKENS["essay_student"]),
                                   (LONER, ESSAY_TOKENS["essay_loner"])):
                db.execute("INSERT INTO essay_sessions VALUES (?,?,?)",
                           (hashlib.sha256(token.encode()).hexdigest(), user_id, SESSION_EXPIRES))
        _WORLD["service"] = service
    return _WORLD["service"]


def activity_rows(service):
    with closing_connection(service) as db:
        return [list(row) for row in db.execute(
            "SELECT game_id,class_id,student_id,event_type,details,sequence FROM game_activity_logs "
            "ORDER BY sequence, student_id")]


@contextmanager
def closing_connection(service):
    db = sqlite3.connect(str(service.path))
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------- recording fakes
class FakeTime:
    """Replaces the server module's ``time`` name only."""

    @staticmethod
    def time():
        return FIXED_TS

    @staticmethod
    def strftime(fmt, *args):
        return FIXED_CLOCK if fmt == "%H:%M:%S" and not args else "<strftime:" + fmt + ">"


def short(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=repr)
    if len(text) <= 160:
        return text
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()[:16] + ":len" + str(len(text))


class _Cursor:
    def __init__(self, inner, log):
        self._inner, self._log = inner, log

    def fetchone(self):
        row = self._inner.fetchone()
        self._log.append("sql.fetchone->" + short(dict(row) if row is not None else None))
        return row


class _Connection:
    def __init__(self, inner, log):
        self._inner, self._log = inner, log

    def execute(self, sql, params=()):
        self._log.append("sql.execute:" + " ".join(sql.split()) + " " + short(list(params)))
        return _Cursor(self._inner.execute(sql, params), self._log)


class StoreProxy:
    def __init__(self, service, log):
        self._service, self._log = service, log

    @contextmanager
    def read_connection(self):
        self._log.append("store.read_connection")
        with self._service.read_connection() as db:
            yield _Connection(db, self._log)

    def authenticate(self, token):
        self._log.append("store.authenticate:" + token)
        try:
            user = self._service.authenticate(token)
        except Exception as error:
            self._log.append("store.authenticate!" + type(error).__name__)
            raise
        self._log.append("store.authenticate->" + short(user))
        return user

    def log_game_event(self, actor, payload):
        self._log.append("store.log_game_event:" + actor + " " + short(payload))
        try:
            result = self._service.log_game_event(actor, payload)
        except Exception as error:
            self._log.append("store.log_game_event!" + type(error).__name__ + ":" + str(error))
            raise
        self._log.append("store.log_game_event->" + short(result))
        return result

    def __getattr__(self, name):
        self._log.append("store." + name)
        return getattr(self._service, name)


class RecordingHandler(ClassroomHandler):
    """The existing socket-free handler fake, with every response call logged."""

    def __init__(self, step, log):
        role, token = WHO[step.get("who", "none")]
        raw = step.get("raw")
        if isinstance(raw, dict):
            raw = bytes.fromhex(raw["hex"])
        elif isinstance(raw, str):
            raw = raw.encode("utf-8")
        super().__init__(step["path"], step.get("payload"), role, "POST", "127.0.0.1", step.get("origin"), raw)
        if token:
            cookie = self.headers.get("Cookie")
            self.headers["Cookie"] = (cookie + "; " if cookie else "") + "essay_session=" + token
        for name, value in step.get("headers", {}).items():
            if value is None:
                self.headers.pop(name, None)
            else:
                self.headers[name] = value
        self._log = log
        self.sent_headers = []

    def has_session(self, role):
        result = super().has_session(role)
        self._log.append(f"has_session:{role}->{result}")
        return result

    def same_origin(self):
        result = super().same_origin()
        self._log.append(f"same_origin->{result}")
        return result

    def set_session(self, role):
        self._log.append("set_session:" + role)
        return super().set_session(role)

    def json_response(self, status, data, headers=()):
        self._log.append(f"json_response:{status} " + short(data))
        return super().json_response(status, data, headers)

    def send_response(self, status, *args):
        self._log.append(f"send_response:{status}")
        super().send_response(status, *args)

    def send_header(self, name, value):
        value = mask(value)
        self._log.append(f"send_header:{name}")
        self.sent_headers.append([name, value])
        super().send_header(name, value)

    def end_headers(self):
        self._log.append("end_headers")
        super().end_headers()


def mask(value):
    return re.sub(r"(classroom_\w+=\w+\.\d+\.)[0-9a-f]{64}", r"\1<signature>", str(value))


def _arg(value, handler):
    if value is handler:
        return "self"
    for name in ("GAME_RUNTIME", "VOTE_RUNTIME", "append_message", "LOCAL_IP", "PORT"):
        if value is getattr(server, name):
            return name
    if callable(value):
        return "<callable>"
    return short(value)


# ---------------------------------------------------------------- harness
def run_step(step, claims, log, is_teacher_script):
    handler = None

    def dispatcher(name):
        def fake(*args):
            log.append(name + "(" + ",".join(_arg(arg, handler) for arg in args) + ")")
            claim = claims.get(name, False)
            if claim == "raise":
                raise RuntimeError("synthetic " + name + " failure")
            if claim == "call_authorize":
                result = args[2]("synthetic-game")
                log.append("authorize_lambda->" + short(result))
                return True
            log.append(name + "->" + str(bool(claim)))
            return bool(claim)
        return fake

    def append_message(payload):
        log.append("append_message:" + short(payload))
        result = ORIGINAL_APPEND(payload)
        log.append("append_message->" + str(result))
        return result

    def scan_available_games():
        log.append("scan_available_games")
        return copy.deepcopy(GAMES)

    def actor(h):
        log.append("game_access.actor")
        result = ORIGINAL_ACTOR(h)
        log.append("game_access.actor->" + short(result and result.get("id")))
        return result

    script = list(is_teacher_script or [])

    def is_teacher(h):
        log.append("game_access.is_teacher")
        result = script.pop(0) if script else ORIGINAL_IS_TEACHER(h)
        log.append("game_access.is_teacher->" + str(result))
        return result

    def authorize(h, runtime, key, control=False):
        log.append("game_access.authorize(" + ",".join(_arg(arg, h) for arg in (h, runtime, key)) + f",control={control})")
        return "teacher"

    service = world()

    def store():
        log.append("essay_api.store")
        return StoreProxy(service, log)

    patches = [
        mock.patch.object(server, "time", FakeTime),
        mock.patch.object(server, "append_message", append_message),
        mock.patch.object(server, "scan_available_games", scan_available_games),
        mock.patch.object(server.essay_api, "dispatch", dispatcher("essay_api.dispatch")),
        mock.patch.object(server.inquiry_api, "dispatch", dispatcher("inquiry_api.dispatch")),
        mock.patch.object(server.vote_gateway, "relay", dispatcher("vote_gateway.relay")),
        mock.patch.object(server.game_api, "dispatch", dispatcher("game_api.dispatch")),
        mock.patch.object(server.game_gateway, "relay", dispatcher("game_gateway.relay")),
        mock.patch.object(server.game_access, "actor", actor),
        mock.patch.object(server.game_access, "is_teacher", is_teacher),
        mock.patch.object(server.game_access, "authorize", authorize),
        mock.patch.object(server.essay_api, "store", store),
    ]
    before = len(server.message_history)
    for patch in patches:
        patch.start()
    try:
        # Built under the fixed clock, so its classroom cookie is signed for that time.
        handler = RecordingHandler(step, log)
        out = {}
        try:
            out["return"] = short(handler.do_POST())
        except Exception as error:
            out["exception"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        for patch in reversed(patches):
            patch.stop()
    out["calls"] = list(log)
    out["status"] = handler.status
    out["headers"] = handler.sent_headers
    body = handler.wfile.getvalue()
    try:
        out["body"] = json.loads(body.decode("utf-8")) if body else None
    except ValueError:
        out["body"] = {"sha256": hashlib.sha256(body).hexdigest(), "length": len(body)}
    out["state"] = {
        "game_state": copy.deepcopy(server.game_state),
        "new_messages": copy.deepcopy(server.message_history[before:]) if len(server.message_history) >= before
        else ["<history shrank>"],
        "message_sequence": server.message_sequence,
        "connected_students": copy.deepcopy(server.connected_students),
    }
    out["activity_logs"] = activity_rows(service)
    return out


ORIGINAL_APPEND = server.append_message
ORIGINAL_ACTOR = server.game_access.actor
ORIGINAL_IS_TEACHER = server.game_access.is_teacher


def run_case(case_args):
    service = world()
    with closing_connection(service) as db:
        db.execute("DELETE FROM game_activity_logs")
        db.commit()
    saved = (copy.deepcopy(server.game_state), list(server.message_history), server.message_sequence,
             copy.deepcopy(server.connected_students))
    try:
        server.game_state.clear()
        server.game_state.update(copy.deepcopy(BASE_GAME_STATE))
        server.game_state.update(copy.deepcopy(case_args.get("state", {})))
        server.message_history.clear()
        server.message_sequence = 0
        server.connected_students.clear()
        server.connected_students.update(copy.deepcopy(case_args.get("connected", {})))
        steps = []
        for step in case_args["steps"]:
            steps.append(run_step(step, case_args.get("claims", {}), [], case_args.get("is_teacher_script")))
        return steps
    finally:
        server.game_state.clear()
        server.game_state.update(saved[0])
        server.message_history[:] = saved[1]
        server.message_sequence = saved[2]
        server.connected_students.clear()
        server.connected_students.update(saved[3])


PACKED = ("headers", "body", "state", "activity_logs")


def pack(cases):
    """Keep the fixture small: each distinct call line and each distinct recorded value is
    written once (tables "calls" and "values"); steps point at them by index."""
    calls, values, call_index, value_index = [], [], {}, {}
    packed = []
    for case in cases:
        steps = []
        for step in case["expected"]:
            step = dict(step)
            refs = []
            for call in step["calls"]:
                if call not in call_index:
                    call_index[call] = len(calls)
                    calls.append(call)
                refs.append(call_index[call])
            step["calls"] = refs
            for key in PACKED:
                text = json.dumps(step[key], ensure_ascii=False, sort_keys=True)
                if text not in value_index:
                    value_index[text] = len(values)
                    values.append(step[key])
                step[key] = value_index[text]
            steps.append(step)
        packed.append(dict(case, expected=steps))
    return {"calls": calls, "values": values, "cases": packed}


def unpack(data):
    """The recorded cases with every call line and value written out again."""
    cases = []
    for case in data["cases"]:
        steps = []
        for step in case["expected"]:
            step = dict(step)
            step["calls"] = [data["calls"][index] for index in step["calls"]]
            for key in PACKED:
                step[key] = copy.deepcopy(data["values"][step[key]])
            steps.append(step)
        cases.append(dict(case, expected=steps))
    return cases


def load_fixture():
    return unpack(json.loads(FIXTURE.read_text(encoding="utf-8")))


def record():
    """Write the fixture from the CURRENT code. Run it only on the pre-split code."""
    cases = []
    for case in CASES():
        cases.append({"name": case["name"], "args": case["args"], "expected": run_case(case["args"])})
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(pack(cases), ensure_ascii=False, separators=(",", ":")) + "\n",
                       encoding="utf-8")


# ---------------------------------------------------------------- case builders
CONNECTED = {"STD-01": {"name": "합성 PIN 학생", "time": "08:00:00"}}
# Every route string compared in do_POST, plus variants it treats differently or alike.
ROUTES = [
    ("verify", "/api/verify-code", {"code": "591382", "student_id": "STD-02", "student_name": "합성 새 학생"}),
    ("message_submit", "/api/message", {"type": "STUDENT_SUBMIT", "report": {"answer": "합성 답"}}),
    ("message_subject", "/api/message", {"type": "CHANGE_SUBJECT", "subject": "science"}),
    ("control_start", "/api/game/control", {"action": "start"}),
    ("score", "/api/game/score", {"score": 7, "student_id": "STD-01", "details": {"round": 1}}),
    ("unknown", "/api/unknown", {}),
    ("root", "/", {}),
    ("score_query", "/api/game/score?x=1", {"score": 7, "student_id": "STD-01"}),
    ("score_slash", "/api/game/score/", {"score": 7, "student_id": "STD-01"}),
    ("score_upper", "/API/GAME/SCORE", {"score": 7, "student_id": "STD-01"}),
    ("score_extra", "/api/game/score/extra", {"score": 7, "student_id": "STD-01"}),
    ("game_prefix", "/api/game", {"action": "start"}),
    ("verify_slash", "/api/verify-code/", {"code": "591382"}),
    ("message_slash", "/api/message/", {"type": "STUDENT_SUBMIT", "report": {}}),
]


def CASES():
    cases = []

    def add(name, steps, **args):
        args["steps"] = steps
        cases.append({"name": name, "args": args})

    # 1. Route table: every route and variant x every identity, all earlier dispatchers say no.
    for who in WHO:
        for route, path, payload in ROUTES:
            add(f"table:{route}:{who}", [{"path": path, "who": who, "payload": payload}], connected=CONNECTED)

    # 2. Earlier dispatchers: each one claims the request in turn; one raises; the game gateway's lambda.
    for name in DISPATCHERS:
        add(f"claim:{name}", [{"path": "/api/game/score", "who": "none", "payload": {}}], claims={name: True})
    add("claim:essay_api.dispatch raises", [{"path": "/api/x", "who": "none"}], claims={"essay_api.dispatch": "raise"})
    add("claim:game_api.dispatch raises", [{"path": "/api/x", "who": "none"}], claims={"game_api.dispatch": "raise"})
    add("claim:game_gateway lambda", [{"path": "/api/x", "who": "cls_student"}],
        claims={"game_gateway.relay": "call_authorize"})

    # 3. Origin checks.
    add("origin:cross_site_teacher", [{"path": "/api/game/control", "who": "cls_teacher",
                                       "payload": {"action": "start"}, "origin": "https://example.com"}])
    add("origin:same_site_explicit", [{"path": "/api/game/control", "who": "cls_teacher",
                                       "payload": {"action": "start"}, "origin": "http://localhost:8000"}])
    add("origin:scheme_mismatch", [{"path": "/api/verify-code", "who": "none",
                                    "payload": {"code": "591382"}, "origin": "https://localhost:8000"}])
    add("origin:cross_site_unknown_route", [{"path": "/api/unknown", "who": "none", "origin": "http://evil.test"}])

    # 4. Body size, format and encoding.
    control = {"path": "/api/game/control", "who": "cls_teacher"}
    add("body:too_large", [dict(control, payload={"action": "start"}, headers={"Content-Length": str(1024 * 1024 + 1)})])
    add("body:max_size_header", [dict(control, raw="{}", headers={"Content-Length": str(1024 * 1024)})])
    add("body:negative_length", [dict(control, payload={"action": "start"}, headers={"Content-Length": "-1"})])
    add("body:non_numeric_length", [dict(control, payload={"action": "start"}, headers={"Content-Length": "abc"})])
    add("body:zero_length", [dict(control, raw="")])
    add("body:no_length_header", [dict(control, payload={"action": "start"}, headers={"Content-Length": None})])
    add("body:invalid_json", [dict(control, raw="{not json")])
    add("body:json_list", [dict(control, raw="[1, 2]")])
    add("body:json_null", [dict(control, raw="null")])
    add("body:invalid_utf8", [dict(control, raw={"hex": "7b22ff223a317d"})])
    add("body:invalid_json_no_session", [{"path": "/api/verify-code", "who": "none", "raw": "{bad"}])

    # 5. /api/verify-code.
    verify = {"path": "/api/verify-code", "who": "none"}
    add("verify:student_id_not_string", [dict(verify, payload={"code": "591382", "student_id": 7})])
    add("verify:wrong_code", [dict(verify, payload={"code": "000000", "student_id": "STD-03"})])
    add("verify:missing_code", [dict(verify, payload={})])
    add("verify:spaces_and_dashes", [dict(verify, payload={"code": " 591-382 ", "student_id": "STD-04"})])
    add("verify:numeric_code", [dict(verify, payload={"code": 591382})])
    add("verify:valid_without_student", [dict(verify, payload={"code": "591382"})])
    add("verify:valid_default_name", [dict(verify, payload={"code": "591382", "student_id": "STD-05"})])
    add("verify:then_score_with_pin_session", [
        dict(verify, payload={"code": "591382", "student_id": "STD-77", "student_name": "합성 칠칠"}),
        {"path": "/api/game/score", "who": "cls_student", "payload": {"score": 3, "student_id": "STD-77"}},
        {"path": "/api/game/score", "who": "cls_student", "payload": {"score": 9, "student_id": "STD-77",
                                                                       "details": ["a", 1]}},
    ])

    # 6. /api/message.
    msg = {"path": "/api/message"}
    add("message:bad_type_teacher", [dict(msg, who="cls_teacher", payload={"type": "OTHER"})])
    add("message:missing_type_teacher", [dict(msg, who="cls_teacher", payload={})])
    add("message:submit_without_report", [dict(msg, who="cls_student", payload={"type": "STUDENT_SUBMIT"})])
    add("message:submit_report_not_dict", [dict(msg, who="essay_student",
                                                payload={"type": "STUDENT_SUBMIT", "report": "x"})])
    add("message:submit_by_teacher", [dict(msg, who="essay_teacher",
                                           payload={"type": "STUDENT_SUBMIT", "report": {"a": 1}})])
    add("message:resolved_teacher", [dict(msg, who="cls_teacher", payload={"type": "TEACHER_RESOLVED", "id": 4})])
    add("message:resolved_student", [dict(msg, who="cls_student", payload={"type": "TEACHER_RESOLVED"})])
    add("message:sequence", [
        dict(msg, who="cls_teacher", payload={"type": "CHANGE_SUBJECT", "subject": "math"}),
        dict(msg, who="cls_student", payload={"type": "STUDENT_SUBMIT", "report": {"n": 2}}),
        dict(msg, who="cls_teacher", payload={"type": "TEACHER_RESOLVED", "id": 2}),
    ])

    # 7. /api/game/control.
    ctl = {"path": "/api/game/control", "who": "cls_teacher"}
    seeded = {"leaderboard": {"STD-01": {"score": 5}}, "status": "RUNNING"}
    for action in ("start", "stop", "reset"):
        add(f"control:{action}", [dict(ctl, payload={"action": action})], state=seeded)
    add("control:change_game_valid", [dict(ctl, payload={"action": "change_game", "game_id": "word_match"})],
        state=seeded)
    add("control:change_game_unknown", [dict(ctl, payload={"action": "change_game", "game_id": "nope"})])
    add("control:change_game_missing", [dict(ctl, payload={"action": "change_game"})])
    add("control:toggle_ranks_twice", [dict(ctl, payload={"action": "toggle_ranks"}),
                                       dict(ctl, payload={"action": "toggle_ranks"})])
    add("control:toggle_ranks_explicit", [dict(ctl, payload={"action": "toggle_ranks", "show_ranks": False})],
        state={"show_ranks": True})
    add("control:unknown_action", [dict(ctl, payload={"action": "explode"})])
    add("control:missing_action", [dict(ctl, payload={})])
    add("control:essay_teacher_start", [dict(ctl, who="essay_teacher", payload={"action": "start"})])
    add("control:student_denied", [dict(ctl, who="essay_student", payload={"action": "start"})])
    # The inner teacher check only differs from the first one if the session ends between the two checks.
    add("control:teacher_lost_between_checks", [dict(ctl, who="none", payload={"action": "start"})],
        is_teacher_script=[True, False])
    add("control:full_round", [dict(ctl, payload={"action": "change_game", "game_id": "fraction_blitz"}),
                               dict(ctl, payload={"action": "start"}),
                               {"path": "/api/game/score", "who": "essay_student", "payload": {"score": 11}},
                               dict(ctl, payload={"action": "stop"}),
                               dict(ctl, payload={"action": "reset"})])

    # 8. /api/game/score.
    score = {"path": "/api/game/score"}
    add("score:essay_student_logged", [dict(score, who="essay_student",
                                            payload={"score": "12", "details": {"hits": 3}})])
    add("score:essay_student_default_score", [dict(score, who="essay_student", payload={})])
    add("score:essay_student_and_pin", [dict(score, who="cls_and_essay_student",
                                             payload={"score": 4, "student_id": "STD-01"})], connected=CONNECTED)
    add("score:essay_loner_no_class", [dict(score, who="essay_loner", payload={"score": 4})])
    add("score:essay_teacher_not_student", [dict(score, who="essay_teacher", payload={"score": 4})])
    add("score:classroom_teacher_no_student", [dict(score, who="cls_teacher", payload={"score": 4})])
    add("score:pin_student_ok", [dict(score, who="cls_student", payload={"score": -2, "student_id": "STD-01"})],
        connected=CONNECTED)
    add("score:pin_student_no_name", [dict(score, who="cls_student", payload={"score": 1, "student_id": "STD-09"})],
        connected={"STD-09": {"time": "08:00:00"}})
    add("score:pin_missing_student_id", [dict(score, who="cls_student", payload={"score": 1})], connected=CONNECTED)
    add("score:pin_student_id_not_string", [dict(score, who="cls_student", payload={"score": 1, "student_id": 5})],
        connected=CONNECTED)
    add("score:pin_student_not_connected", [dict(score, who="cls_student",
                                                 payload={"score": 1, "student_id": "STD-99"})], connected=CONNECTED)
    add("score:value_error", [dict(score, who="cls_student", payload={"score": "abc", "student_id": "STD-01"})],
        connected=CONNECTED)
    add("score:type_error_none", [dict(score, who="essay_student", payload={"score": None})])
    add("score:type_error_list", [dict(score, who="essay_student", payload={"score": [1]})])
    add("score:overflow_infinity", [dict(score, who="essay_student", raw='{"score": Infinity}')])
    add("score:float_truncated", [dict(score, who="essay_student", payload={"score": 9.9})])
    add("score:bad_token_pin_ok", [dict(score, who="essay_bad_token", payload={"score": 1, "student_id": "STD-01"})],
        connected=CONNECTED)
    add("score:log_rejected_bad_game_id", [dict(score, who="essay_student", payload={"score": 5})],
        state={"active_game_id": "bad id!"})
    add("score:two_students_one_board", [
        dict(score, who="essay_student", payload={"score": 1}),
        dict(score, who="cls_student", payload={"score": 2, "student_id": "STD-01"}),
        dict(score, who="essay_student", payload={"score": 3, "details": None}),
    ], connected=CONNECTED)
    return cases
