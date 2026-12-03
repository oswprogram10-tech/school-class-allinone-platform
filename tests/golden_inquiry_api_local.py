"""Route table cases and a replay harness for the classroom PC inquiry API (plan 4-5, step b4).

tests/fixtures/inquiry_api_local_golden_4_5.json was recorded from
``서버.inquiry_api.dispatch`` BEFORE that function was split, and is replayed
afterwards. ``dispatch`` decides which service method an ``/api/inquiry/...``
address reaches and which checks (cross-site POST, request size, JSON shape,
method, login) come first, so every step records, in order:

* every call the function made: ``get_inquiry_service()``, ``essay_store()``
  and its ``authenticate``/``login`` calls (through the unchanged
  ``authenticate_actor``), ``set_cookie``, each service method with a short
  summary of its arguments (the actor, the payload, the ``q(...)`` values),
  ``read_connection`` with every SQL statement (sha256 prefix and length), its
  parameters, the number of rows fetched and the moment the connection closes,
  ``scan_available_games``, and the handler methods (``same_origin``,
  ``rfile.read``, ``send_response``, ``send_header``, ``end_headers``,
  ``json_response``, ``wfile.write``);
* the response bodies (inline when short, otherwise sha256 prefix and length);
* the return value, or the type and message of an exception that leaves
  ``dispatch``.

The service, ``get_inquiry_service``, ``essay_store``, ``set_cookie`` and
``scan_available_games`` are recording fakes patched for one step only. The
three SQL-reading routes (``classes``, ``class-students``,
``available-resources``) read a temporary SQLite database built the way
tests/test_inquiry_workflow.py builds one (EssayService + InquiryService
schema, synthetic rows only); ``read_connection``, ``_verify_teacher`` and
``_verify_class_owner`` are recorded and then answered by a real
InquiryService on that database. The handler wraps the ``MockHandler`` of
tests/test_inquiry_workflow.py (not modified). Synthetic values only: no
network, server process, real account, key or student record.

The fixture holds a route matrix (every action the function names, plus
unknown, prefix-only, trailing-slash, case and extra-segment variants, times
GET/HEAD/POST/PUT, times no cookie/student/teacher/other teacher, plus an
empty-query GET, an empty-body POST and a cross-site POST column) and a list
of targeted cases (request size and body shape, raw and JSON file upload, file
download headers, join with and without login, every ``except`` branch,
exceptions that escape). Each distinct event string is stored once
("events"), each distinct step is a list of event indexes ("records"), and
matrix cells and cases point at a record. The default POST body is summarised
as ``PAYLOAD`` wherever it is passed on.

Regenerate the fixture ONLY from the pre-split code (never from the split
code), from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_inquiry_api_local import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import atexit
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import types
from contextlib import contextmanager
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

from 서버 import inquiry_api
from 서버.essay_service import EssayError, EssayService
from 서버.inquiry_service import InquiryError, InquiryService

try:
    from test_inquiry_workflow import MockHandler
except ImportError:
    from tests.test_inquiry_workflow import MockHandler

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "inquiry_api_local_golden_4_5.json"

# ---------------------------------------------------------------- addresses
# Every action compared in dispatch, in source order (jigsaw-personal-summary has a GET and a POST branch).
ACTIONS = [
    "code-info", "join", "student-activities", "classes", "class-students", "available-resources",
    "activities", "activity-create", "activity", "activity-update", "activity-status", "activity-stage",
    "activity-clone", "activity-delete", "groups-auto", "groups-manual", "roles-rotate", "groups-history",
    "groups-restore", "workspace", "notes-sync", "card-add", "reflection-update", "exit-ticket-submit",
    "teacher-note-save", "summary", "game-launch", "files", "file-slides", "file-download", "file-upload",
    "file-delete", "jigsaw-personal-summary", "jigsaw-gate", "jigsaw-events", "jigsaw-topics",
    "jigsaw-assign", "jigsaw-stage", "jigsaw-explain-report", "jigsaw-explain-confirm", "jigsaw-exemption",
    "jigsaw-final-submit",
]
P = "/api/inquiry/"
# Unknown, prefix-only, trailing slash, case, extra segment and other-prefix variants.
ODD_PATHS = [
    P, "/api/inquiry", P + "unknown-action", P + "classes/", P + "Classes", "/API/inquiry/classes",
    "/api/Inquiry/classes", P + "classes/extra", "/api/inquiry//classes", "/api/inquiryx/classes",
    P + "code-info/", P + "Code-info", P + "join/", P + "file-upload/", P + "FILE-UPLOAD",
    "/api/essay/classes", "/other",
]


def matrix_paths():
    return [P + action for action in ACTIONS] + ODD_PATHS


IDENTITIES = ["none", "student", "teacher", "other"]
METHODS = ["GET", "HEAD", "POST", "PUT"]
MATRIX_COLUMNS = [f"{m} {who}" for m in METHODS for who in IDENTITIES] + [
    "GET teacher empty-query", "POST teacher empty-body", "POST teacher cross-site"]

TOKENS = {"student": "tS", "teacher": "tT", "other": "tO"}
USERS = {
    "tS": {"id": "s1", "role": "student", "display_name": "합성학생"},
    "tT": {"id": "t1", "role": "teacher", "display_name": "합성교사"},
    "tO": {"id": "t2", "role": "teacher", "display_name": "다른교사"},
}
QUERY = [
    ("code", " ab12cd "), ("class_id", "c1"), ("id", "a1"), ("activity_id", "a1"), ("group_id", "g1"),
    ("file_id", "f1"), ("download", "1"), ("filename", "보고서%201.pdf"), ("file_name", "x.pdf"),
    ("student_id", "s2"), ("game_id", "gm1"),
]
FULL_QUERY = urlencode(QUERY)
DEFAULT_PAYLOAD = {
    "activity_id": "a1", "group_id": "g1", "status": "running", "stage_index": "2", "group_size": "3",
    "method": "sequential", "groups": [{"name": "A", "members": [{"student_id": "s1"}]}], "history_id": "h1",
    "note": "합성 관찰", "file_id": "f1", "code": " ab12cd ", "file_name": "발표.pdf", "base64": "aGVsbG8=",
}

ERRORS = {
    "inquiry409": lambda: InquiryError("합성 충돌", 409),
    "inquiry": lambda: InquiryError("합성 입력 오류"),
    "inquiry403": lambda: InquiryError("합성 권한 없음", 403),
    "essay": lambda: EssayError("합성 로그인 실패"),
    "essay429": lambda: EssayError("합성 시도 제한", 429),
    "value": lambda: ValueError("synthetic value"),
    "key": lambda: KeyError("synthetic"),
    "operational": lambda: sqlite3.OperationalError("database is locked"),
    "os": lambda: OSError("synthetic disk"),
    "runtime": lambda: RuntimeError("synthetic escape"),
}


# ---------------------------------------------------------------- synthetic database
_DB = {}


def database():
    """A temporary SQLite database with the essay + inquiry schema and synthetic rows (built once)."""
    if "service" not in _DB:
        folder = tempfile.mkdtemp(prefix="inquiry_golden_")
        atexit.register(shutil.rmtree, folder, True)
        path = os.path.join(folder, "golden_inquiry.sqlite3")
        EssayService(path)
        service = InquiryService(path)
        with service.connection() as db:
            stamp = "2026-10-18T00:00:00Z"
            db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES ('t1', 'teacher', '합성교사', 'active', ?)", (stamp,))
            db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES ('t2', 'teacher', '다른교사', 'active', ?)", (stamp,))
            db.execute("INSERT INTO classes (id, name, teacher_id, grade, section, status, created_at) VALUES ('c1', '합성 5학년 1반', 't1', '5', '1', 'active', ?)", (stamp,))
            db.execute("INSERT INTO classes (id, name, teacher_id, grade, section, status, created_at) VALUES ('c2', '합성 5학년 2반', 't1', '5', '2', 'active', '2026-10-19T00:00:00Z')")
            for number, sid in ((2, "s1"), (10, "s2"), (1, "s3")):
                db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES (?, 'student', ?, 'active', ?)", (sid, f"합성학생{sid}", stamp))
                db.execute("INSERT INTO class_members (class_id, student_id, number, status, joined_at) VALUES ('c1', ?, ?, 'active', ?)", (sid, str(number), stamp))
            db.execute("""
                INSERT INTO problems (id, author_id, title, subject, body, status, created_at, updated_at)
                VALUES ('prob1', 't1', '합성 퀴즈', '과학', '합성 문제 본문', 'active', ?, ?)
            """, (stamp, stamp))
        _DB["service"] = service
    return _DB["service"]


# ---------------------------------------------------------------- summaries
def _sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


def summary(value):
    if isinstance(value, FakeService):
        return "service"
    if isinstance(value, RecordingHandler):
        return "handler"
    if isinstance(value, _LogDB):
        return "db"
    if value == DEFAULT_PAYLOAD:
        return "PAYLOAD"
    if value is None or isinstance(value, (bool, int, float)):
        return repr(value)
    if isinstance(value, str):
        return repr(value) if len(value) <= 40 else f"str#{_sha(value.encode())}/{len(value)}"
    if isinstance(value, (bytes, bytearray)):
        return f"bytes#{_sha(bytes(value))}/{len(value)}"
    if isinstance(value, (dict, list, tuple)):
        text = json.dumps(value, ensure_ascii=False, default=repr)
        return text if len(text) <= 90 else f"json#{_sha(text.encode())}/{len(text)}"
    return type(value).__name__


def call_text(name, args, kwargs):
    parts = [summary(arg) for arg in args] + [f"{key}={summary(val)}" for key, val in kwargs.items()]
    return f"{name}({','.join(parts)})"


def body_text(data):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    if text is not None and len(text) <= 100:
        return text
    return f"#{_sha(data)}/{len(data)}"


# ---------------------------------------------------------------- recording fakes
class _LogCursor:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def fetchall(self):
        rows = self._inner.fetchall()
        self._log.append(f"db.fetchall -> {len(rows)}")
        return rows


class _LogDB:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def execute(self, sql, params=()):
        self._log.append(f"db.execute(sql#{_sha(sql.encode())}/{len(sql)},{summary(params)})")
        return _LogCursor(self._inner.execute(sql, params), self._log)


class FakeService:
    """Records every method call and returns a fixed synthetic value (or raises).

    read_connection, _verify_teacher and _verify_class_owner are recorded and then
    answered by a real InquiryService on the synthetic database."""

    def __init__(self, log, returns, raises):
        self._log = log
        self._returns = returns
        self._raises = raises

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def method(*args, **kwargs):
            self._log.append("svc." + call_text(name, args, kwargs))
            if name in self._raises:
                raise ERRORS[self._raises[name]]()
            return self._value(name, args)
        return method

    def read_connection(self):
        self._log.append("svc.read_connection()")
        if "read_connection" in self._raises:
            raise ERRORS[self._raises["read_connection"]]()
        return self._connection()

    @contextmanager
    def _connection(self):
        with database().read_connection() as conn:
            try:
                yield _LogDB(conn, self._log)
            finally:
                self._log.append("db.close")

    def _value(self, name, args):
        if name in ("_verify_teacher", "_verify_class_owner"):
            db = args[0]._inner
            return getattr(database(), name)(db, *args[1:])
        spec = self._returns.get(name)
        if spec is not None:
            if name == "get_group_file":  # case data spells the file bytes as {"hex": ...}
                return bytes.fromhex(spec[0]["hex"]), spec[1], spec[2], spec[3]
            return spec
        if name == "get_group_file":
            return b"%PDF-synthetic", "합성 발표 1.pdf", "application/pdf", "pdf"
        if name == "sync_shared_notes":
            return {"m": name, "conflict": False}
        if name in ("list_student_activities", "list_group_files", "list_process_events"):
            return [{"m": name}]
        return {"m": name}


class FakeEssayStore:
    def __init__(self, log, args):
        self._log = log
        self._args = args

    def authenticate(self, token):
        self._log.append(f"store.authenticate({summary(token)})")
        if "auth_raises" in self._args:
            raise ERRORS[self._args["auth_raises"]]()
        if token in USERS:
            return dict(USERS[token])
        raise EssayError("로그인이 필요합니다.", 401)

    def login(self, data):
        self._log.append(f"store.login({summary(data)})")
        if "login_raises" in self._args:
            raise ERRORS[self._args["login_raises"]]()
        role = self._args.get("login_role", "student")
        return "tNew", {"id": "s9" if role == "student" else "t9", "role": role}


class _LogReader:
    def __init__(self, data, log):
        self._data = data
        self._pos = 0
        self._log = log

    def read(self, size=-1):
        self._log.append(f"h.read({size})")
        chunk = self._data[self._pos:] if size < 0 else self._data[self._pos:self._pos + size]
        self._pos += len(chunk)
        return chunk


class _LogWriter:
    def __init__(self, log):
        self._log = log

    def write(self, data):
        self._log.append("h.write " + body_text(bytes(data)))
        return len(data)


class RecordingHandler(MockHandler):
    """The inquiry workflow MockHandler with every call the dispatcher makes recorded."""

    def __init__(self, log, path, method, cookie, body, headers, origin, json_failures):
        super().__init__(path, method, cookie or None)
        self._log = log
        self._origin = origin
        self._json_failures = json_failures
        self.headers.pop("Content-Length", None)
        self.headers.update(headers)
        self.rfile = _LogReader(body, log)
        self.wfile = _LogWriter(log)

    def send_response(self, status):
        self._log.append(f"h.send_response({status})")

    def send_header(self, name, value):
        self._log.append(f"h.header {name}: {value}")

    def end_headers(self):
        self._log.append("h.end_headers")

    def json_response(self, status, payload):
        text = body_text(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        self._log.append(f"h.json {status} {text}")
        if self._json_failures:
            self._json_failures -= 1
            raise BrokenPipeError("synthetic client gone")

    def same_origin(self):
        self._log.append("h.same_origin")
        return self._origin


# ---------------------------------------------------------------- one step
@contextmanager
def _fake_start_server(log, args):
    """Stand-in for 서버.start_server during one step (the real module starts runtimes on import)."""
    module = types.ModuleType("서버.start_server")

    def scan_available_games():
        log.append("scan_available_games()")
        if "games_raise" in args:
            raise ERRORS[args["games_raise"]]()
        return [{"id": "gm1", "title": "합성 게임"}]

    module.scan_available_games = scan_available_games
    name = "서버.start_server"
    saved = sys.modules.get(name)
    sys.modules[name] = module
    try:
        yield
    finally:
        if saved is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = saved


def run_case(args):
    """Run one request through dispatch with recording fakes; return the ordered event list."""
    log = []
    path = args["path"]
    method = args.get("method", "GET")
    who = args.get("who", "teacher")
    query = args.get("query", "full")
    if query == "full":
        path += "?" + FULL_QUERY
    elif query:
        path += "?" + query
    cookie = args.get("cookie")
    if cookie is None and who != "none":
        cookie = "essay_session=" + TOKENS[who]
    body = args.get("body")
    if body is None and method == "POST":
        body = json.dumps(args.get("payload", DEFAULT_PAYLOAD), ensure_ascii=False)
    raw = b""
    if body is not None:
        raw = body.encode("utf-8") if isinstance(body, str) else bytes.fromhex(body["hex"])
    headers = {}
    if method == "POST":
        content_type = args.get("content_type", "application/json")
        if content_type is not None:
            headers["Content-Type"] = content_type
    length = args.get("length")
    if length is None and method == "POST" and not args.get("no_length"):
        length = str(len(raw))
    if length is not None:
        headers["Content-Length"] = length
    handler = RecordingHandler(log, path, method, cookie, raw, headers, args.get("origin", True),
                               args.get("json_failures", 0))
    service = FakeService(log, args.get("returns", {}), args.get("raises", {}))
    store = FakeEssayStore(log, args)

    def fake_service():
        log.append("get_inquiry_service()")
        if "service_raises" in args:
            raise ERRORS[args["service_raises"]]()
        return service

    def fake_store():
        log.append("essay_store()")
        return store

    def fake_set_cookie(h, token):
        log.append(f"set_cookie({summary(h)},{summary(token)})")

    with mock.patch.object(inquiry_api, "get_inquiry_service", fake_service), \
            mock.patch.object(inquiry_api, "essay_store", fake_store), \
            mock.patch.object(inquiry_api, "set_cookie", fake_set_cookie), \
            _fake_start_server(log, args):
        try:
            result = inquiry_api.dispatch(handler)
        except Exception as exc:  # an exception that leaves dispatch is part of the contract
            log.append(f"raise {type(exc).__name__}: {exc}")
        else:
            log.append("return " + summary(result))
    return log


def matrix_args(path, column):
    parts = column.split(" ")
    args = {"path": path, "method": parts[0], "who": parts[1]}
    if "empty-query" in parts:
        args["query"] = ""
    if "empty-body" in parts:
        args["payload"] = {}
    if "cross-site" in parts:
        args["origin"] = False
    return args


# ---------------------------------------------------------------- targeted cases
def CASES():
    cases = []

    def add(name, **args):
        cases.append({"name": name, "args": args})

    # What happens before the try: the service is fetched first, and its failure escapes.
    add("service_raises_escapes", path=P + "classes", service_raises="runtime")
    add("service_not_fetched_for_other_prefix", path="/api/essay/classes", service_raises="runtime")
    # Other methods are refused before login.
    for verb in ("DELETE", "OPTIONS", "PATCH"):
        add(f"method_{verb}", path=P + "classes", method=verb, who="none")
    # Request size: both caps at the limit, above it, negative, not a number, missing.
    add("size_at_limit_json", path=P + "activity-create", method="POST", length="512000", body="{}")
    add("size_over_limit_json", path=P + "activity-create", method="POST", length="512001")
    add("size_over_limit_join_no_cookie", path=P + "join", method="POST", who="none", length="512001")
    add("size_at_limit_upload", path=P + "file-upload", method="POST", content_type="application/octet-stream",
        length=str(28 * 1024 * 1024))
    add("size_over_limit_upload", path=P + "file-upload", method="POST", content_type="application/octet-stream",
        length=str(28 * 1024 * 1024 + 1))
    add("size_upload_cap_needs_exact_action", path=P + "file-upload/", method="POST",
        content_type="application/octet-stream", length="600000")
    add("size_negative", path=P + "activity-create", method="POST", length="-1")
    add("size_not_number", path=P + "activity-create", method="POST", length="12x")
    add("size_missing_header", path=P + "activity-create", method="POST", no_length=True)
    add("cross_site_before_size", path=P + "activity-create", method="POST", length="999999999", origin=False)
    add("cross_site_no_cookie", path=P + "activity-create", method="POST", who="none", origin=False)
    # Body shapes.
    add("body_empty", path=P + "activity-create", method="POST", body="")
    add("body_invalid_json", path=P + "activity-create", method="POST", body="{not json")
    add("body_not_utf8", path=P + "activity-create", method="POST", body={"hex": "7b22ff227d"})
    add("body_list", path=P + "activity-create", method="POST", body="[1,2]")
    add("body_string", path=P + "activity-create", method="POST", body='"x"')
    add("body_null", path=P + "join", method="POST", who="none", body="null")
    add("body_ignored_content_type_for_other_action", path=P + "activity-create", method="POST",
        content_type="text/plain")
    add("body_missing_content_type", path=P + "activity-create", method="POST", content_type=None)
    # Public code lookup.
    add("code_info_no_query", path=P + "code-info", who="none", query="")
    add("code_info_error", path=P + "code-info", who="none", raises={"join_activity_by_code": "inquiry409"})
    add("code_info_escape_to_500", path=P + "code-info", who="none", raises={"join_activity_by_code": "runtime"})
    # Join: every way of finding the student.
    creds = dict(DEFAULT_PAYLOAD, login=" s-login ", password=" pw ")
    add("join_student_cookie", path=P + "join", method="POST", who="student", payload=creds)
    add("join_teacher_cookie", path=P + "join", method="POST", who="teacher", payload=creds)
    add("join_bad_cookie_login_student", path=P + "join", method="POST", who="none", cookie="essay_session=tZ",
        payload=creds)
    add("join_no_cookie_login_student", path=P + "join", method="POST", who="none", payload=creds)
    add("join_no_cookie_login_teacher", path=P + "join", method="POST", who="none", payload=creds,
        login_role="teacher")
    add("join_no_cookie_login_fails", path=P + "join", method="POST", who="none", payload=creds,
        login_raises="essay")
    add("join_no_cookie_login_fails_429", path=P + "join", method="POST", who="none", payload=creds,
        login_raises="essay429")
    add("join_no_cookie_login_escape_to_500", path=P + "join", method="POST", who="none", payload=creds,
        login_raises="runtime")
    add("join_no_cookie_password_only", path=P + "join", method="POST", who="none",
        payload={"code": "x", "password": "pw"})
    add("join_no_cookie_login_only", path=P + "join", method="POST", who="none", payload={"code": "x", "login": "a"})
    add("join_no_cookie_blank_creds", path=P + "join", method="POST", who="none",
        payload={"code": None, "login": "  ", "password": "  "})
    add("join_authenticate_error_status", path=P + "join", method="POST", who="student", payload=creds,
        auth_raises="essay429")
    add("join_service_error", path=P + "join", method="POST", who="student",
        raises={"join_activity_by_code": "inquiry403"})
    # Login check for the authenticated part.
    add("cookie_unknown_token", path=P + "activities", cookie="essay_session=tZ")
    add("cookie_malformed", path=P + "activities", cookie='essay_session="\\x')
    add("cookie_other_name", path=P + "activities", cookie="other=tT")
    add("authenticate_error_status", path=P + "activities", auth_raises="essay429")
    add("authenticate_escape_to_500", path=P + "activities", auth_raises="operational")
    # SQL-reading routes.
    add("classes_other_teacher_empty", path=P + "classes", who="other")
    add("class_students_other_class", path=P + "class-students", query="class_id=c2")
    add("class_students_unknown_class", path=P + "class-students", query="class_id=c9")
    add("read_connection_fails", path=P + "classes", raises={"read_connection": "operational"})
    add("available_resources_games_fail", path=P + "available-resources", games_raise="os")
    add("verify_teacher_error", path=P + "available-resources", raises={"_verify_teacher": "inquiry409"})
    # Query-dependent values.
    add("activities_no_class", path=P + "activities", query="class_id=")
    add("workspace_no_group", path=P + "workspace", query="activity_id=a1")
    add("game_launch_no_game", path=P + "game-launch", query="activity_id=a1")
    add("files_no_group", path=P + "files", query="activity_id=a1")
    add("jigsaw_summary_no_student", path=P + "jigsaw-personal-summary", query="activity_id=a1")
    add("jigsaw_gate_no_group", path=P + "jigsaw-gate", query="activity_id=a1")
    add("jigsaw_events_only_activity", path=P + "jigsaw-events", query="activity_id=a1")
    add("file_download_inline", path=P + "file-download", query="file_id=f1&download=0")
    add("file_download_unicode_name", path=P + "file-download",
        returns={"get_group_file": [{"hex": "89504e47"}, "그림 \"1\"; a/b.png", "image/png", "image"]})
    add("file_download_error", path=P + "file-download", raises={"get_group_file": "inquiry403"})
    # Payload-dependent values.
    add("activity_stage_default", path=P + "activity-stage", method="POST", payload={"activity_id": "a1"})
    add("activity_stage_not_number", path=P + "activity-stage", method="POST",
        payload={"activity_id": "a1", "stage_index": "x"})
    add("activity_stage_missing_id_bad_index", path=P + "activity-stage", method="POST",
        payload={"stage_index": "x"})
    add("activity_status_missing_status", path=P + "activity-status", method="POST", payload={"activity_id": "a1"})
    add("groups_auto_defaults", path=P + "groups-auto", method="POST", payload={"activity_id": "a1"})
    add("groups_auto_bad_size", path=P + "groups-auto", method="POST", payload={"activity_id": "a1", "group_size": "x"})
    add("groups_manual_no_groups", path=P + "groups-manual", method="POST", payload={"activity_id": "a1"})
    add("roles_rotate_no_group", path=P + "roles-rotate", method="POST", payload={"activity_id": "a1"})
    add("groups_restore_no_history", path=P + "groups-restore", method="POST", payload={"activity_id": "a1"})
    add("notes_sync_conflict", path=P + "notes-sync", method="POST",
        returns={"sync_shared_notes": {"conflict": True, "version": 3}})
    add("notes_sync_no_group", path=P + "notes-sync", method="POST", payload={"activity_id": "a1"})
    add("teacher_note_default_note", path=P + "teacher-note-save", method="POST",
        payload={"activity_id": "a1", "group_id": "g1"})
    add("jigsaw_final_no_group", path=P + "jigsaw-final-submit", method="POST", payload={"activity_id": "a1"})
    # File upload: JSON body forms.
    U = P + "file-upload"
    for key in ("file_base64", "content_base64"):
        add(f"upload_json_{key}", path=U, method="POST",
            payload={"activity_id": "a1", "group_id": "g1", "filename": "자료.pptx", key: "aGk="})
    add("upload_json_bad_base64", path=U, method="POST", payload=dict(DEFAULT_PAYLOAD, base64="abc"))
    add("upload_json_missing_name", path=U, method="POST", payload={"activity_id": "a1", "group_id": "g1",
                                                                    "base64": "aGk="})
    add("upload_json_charset", path=U, method="POST", content_type="application/json; charset=utf-8")
    # File upload: raw body forms.
    raw = {"path": U, "method": "POST", "content_type": "application/octet-stream"}
    add("upload_raw", **raw, query="activity_id=a1&group_id=g1&filename=%25EB%25B0%259C%25ED%2591%259C.pdf",
        body={"hex": "25504446ff00"})
    add("upload_raw_file_name_key", **raw, query="activity_id=a1&group_id=g1&file_name=b.pdf", body="pdf")
    add("upload_raw_no_content_type", path=U, method="POST", content_type=None,
        query="activity_id=a1&group_id=g1&filename=c.pdf", body="pdf")
    add("upload_raw_missing_query", **raw, query="activity_id=a1&group_id=g1", body="pdf")
    add("upload_raw_empty", **raw, query="activity_id=a1&group_id=g1&filename=c.pdf", body="")
    add("upload_raw_no_length", **raw, query="activity_id=a1&group_id=g1&filename=c.pdf", body="pdf",
        no_length=True)
    add("upload_raw_at_20mb", **raw, query="activity_id=a1&group_id=g1&filename=c.pdf", body="pdf",
        length=str(20 * 1024 * 1024))
    add("upload_raw_over_20mb", **raw, query="activity_id=a1&group_id=g1&filename=c.pdf", body="pdf",
        length=str(20 * 1024 * 1024 + 1))
    add("upload_raw_cross_site", **raw, query="activity_id=a1&group_id=g1&filename=c.pdf", body="pdf",
        origin=False)
    add("upload_raw_no_cookie", **raw, who="none", query="activity_id=a1&group_id=g1&filename=c.pdf", body="pdf")
    add("upload_service_error", path=U, method="POST", raises={"upload_group_file": "inquiry409"})
    # Every except branch: an InquiryError of each status and other exceptions, from a GET and a POST route.
    for kind in ("inquiry409", "inquiry", "inquiry403", "value", "key", "operational", "essay"):
        add(f"read_raises_{kind}", path=P + "summary", raises={"get_activity_summary": kind})
        add(f"write_raises_{kind}", path=P + "jigsaw-final-submit", method="POST",
            raises={"submit_final_jigsaw": kind})
    add("student_home_error", path=P + "student-activities", who="student",
        raises={"list_student_activities": "inquiry403"})
    # A response that cannot be written: the except branch writes again, and its failure escapes.
    add("response_fails_once", path=P + "activities", json_failures=1)
    add("response_fails_twice", path=P + "activities", json_failures=2)
    add("error_response_fails", path=P + "activity", query="", json_failures=1)
    return cases


# ---------------------------------------------------------------- recording
def build():
    """Run every matrix cell and targeted case. Each distinct event string is stored once
    ("events"); each distinct step is a space-separated list of event indexes ("records")."""
    events, event_index, records, record_index = [], {}, [], {}

    def ref(step):
        ids = []
        for event in step:
            if event not in event_index:
                event_index[event] = len(events)
                events.append(event)
            ids.append(str(event_index[event]))
        key = " ".join(ids)
        if key not in record_index:
            record_index[key] = len(records)
            records.append(key)
        return record_index[key]

    rows = {}
    for path in matrix_paths():
        rows[path] = " ".join(str(ref(run_case(matrix_args(path, column)))) for column in MATRIX_COLUMNS)
    cases = [{"name": case["name"], "args": case["args"], "record": ref(run_case(case["args"]))}
             for case in CASES()]
    return {"columns": MATRIX_COLUMNS, "rows": rows, "cases": cases, "records": records, "events": events}


def load():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def expected(data, record_id):
    """The recorded event list of one step."""
    return [data["events"][int(i)] for i in data["records"][record_id].split(" ")]


def record():
    data = build()

    def block(name, items, last=False):
        out = [json.dumps(name) + ":["]
        out += [json.dumps(item, ensure_ascii=False, separators=(",", ":")) + ("," if i < len(items) - 1 else "")
                for i, item in enumerate(items)]
        out.append("]" + ("" if last else ","))
        return out

    lines = ["{" + json.dumps("columns") + ":" + json.dumps(data["columns"], ensure_ascii=False) + ","]
    lines.append(json.dumps("rows") + ":{")
    rows = list(data["rows"].items())
    lines += [json.dumps(path, ensure_ascii=False) + ":" + json.dumps(refs) + ("," if i < len(rows) - 1 else "")
              for i, (path, refs) in enumerate(rows)]
    lines.append("},")
    lines += block("cases", data["cases"])
    lines += block("records", data["records"])
    lines += block("events", data["events"], last=True)
    lines.append("}")
    FIXTURE.parent.mkdir(exist_ok=True)
    FIXTURE.write_text("\n".join(lines) + "\n", encoding="utf-8")
