"""Route table cases and a replay harness for the classroom PC essay API (plan 4-5, step b5).

tests/fixtures/essay_api_local_golden_4_5.json was recorded from
``서버.essay_api.dispatch`` BEFORE that function was split, and is replayed
afterwards. ``dispatch`` decides which service method an ``/api/essay/...`` or
``/api/games/content-...`` address reaches and which checks (cross-site POST,
request size, JSON shape, API-key transport, localhost-only routes, login)
come first, so every step records, in order:

* every call the function made: ``store()``, each service method with a short
  summary of its arguments (the actor, the payload, the ``q(...)`` values the
  route tables capture), ``secure_request``, ``local_dispatch``, and the
  handler methods (``same_origin``, ``local_teacher``, ``rfile.read``,
  ``send_response``, ``send_header``, ``end_headers``, ``json_response`` with
  its extra headers, ``wfile.write``);
* the response bodies (inline when short, otherwise sha256 prefix and length);
* the return value, or the type and message of an exception that leaves
  ``dispatch``.

The service, ``store()``, ``secure_request`` and ``local_dispatch`` are
recording fakes patched for the duration of one step only. The handler wraps
the ``MockHandler`` of tests/test_essay_stage4.py (not modified). Synthetic
values only: no database, network, server process, real account or key.

The fixture holds a route matrix (every address the function names, plus
unknown, prefix-only, trailing-slash, case and extra-segment variants, times
GET/HEAD/POST/PUT, times no cookie/student/teacher/other teacher, plus an
empty-query GET and a cross-site POST column) and a list of targeted cases
(request size and body shape, API-key transport, localhost and HTTPS checks,
file download headers, every ``except`` branch, exceptions that escape).
Each distinct event string is stored once ("events"), each distinct step is a
list of event indexes ("records"), and matrix cells and cases point at a record.
The default POST body is summarised as ``PAYLOAD`` wherever it is passed on.

Regenerate the fixture ONLY from the pre-split code (never from the split
code), from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_essay_api_local import record; record()"

``record()`` is never called while the tests run; the tests only replay.

2026-12-08: the education-office CSV export was deleted, so its two addresses
(rows) and its download error case were removed from the fixture by hand; nothing
else was re-recorded. tests/test_essay_api_local_golden.py checks that both
addresses now answer exactly like an unknown action.
"""
import hashlib
import json
import os
import sqlite3
from io import BytesIO
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

from 서버 import classroom_tls, direct_migration, essay_api
from 서버.essay_service import EssayError

try:
    from test_essay_stage4 import MockHandler
except ImportError:
    from tests.test_essay_stage4 import MockHandler

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "essay_api_local_golden_4_5.json"

# ---------------------------------------------------------------- addresses
GAME_READS = ["content-library", "content-sets", "content-run", "content-session"]
GAME_WRITES = ["content-sets", "content-start", "content-stop", "content-join", "content-answer"]
READS = [
    "session", "classes", "students", "problems", "assignments", "detail", "submissions", "drafts",
    "history", "archived-problems", "library", "statistics", "compare", "anonymous-compare",
    "anonymous-displays", "video-activities", "video-activity-detail", "schedules", "paper-card-session",
    "worksheet-annotations", "policy", "privacy-requests", "audit", "ai-settings", "ai-proposals",
    "memberships", "archived-classes", "teacher-setup", "teacher-readiness", "class-grants",
    "processing-permissions", "lesson-preflight", "offline-key", "curriculum", "rubric-templates",
    "package-export", "revision-history", "reflections-summary", "help-requests", "my-help-requests",
    "observations", "learning-analysis", "lesson-templates", "lesson-template-detail",
    "lesson-template-materials", "lesson-template-revisions", "lesson-flow-runs", "ai-promise",
    "transcripts", "support-profile", "voice-feedback", "peer-review-task", "peer-reviews-teacher",
    "peer-reviews-received", "media-integrity", "ocr-available", "evidence-search",
    "ai-cost-observability", "ai-providers", "ai-provider-test", "portfolio", "school-record-draft",
    "retention-policy", "retention-delete-preview", "general-tasks",
    "general-task-records", "announcements", "announcement-reads", "toolkit-state", "growth-timeline",
    "ai-authoring-jobs", "ai-authoring-job",
]
WRITES = [
    "class", "class-update", "student", "problem", "curriculum-preview", "curriculum-import",
    "curriculum-archive", "assignment", "answer", "grade", "publish", "exception", "problem-draft",
    "bundle", "assignment-state", "account", "library-save", "library-archive", "problem-archive",
    "attachment-add", "retake", "common-feedback", "anonymous-display-create", "anonymous-display-revoke",
    "video-activity-save", "video-response-save", "worksheet-annotation-save",
    "worksheet-annotation-delete", "schedule-save", "schedule-delete", "paper-card-session-create",
    "paper-card-resolve", "paper-card-confirm", "policy-save", "privacy-request", "privacy-review",
    "class-archive", "teacher-setup-save", "login-measurement", "ai-preview", "ai-propose", "ai-review",
    "ai-account-save", "class-grant-save", "processing-save", "lesson-open", "lesson-close",
    "package-preview", "package-import", "proxy-answer", "scaffold-view", "revision-guidance",
    "revision-submit", "self-reflection", "help-request", "help-request-status", "observation-create",
    "remedial-assign", "game-event", "game-reflection-assign", "lesson-template-clone",
    "lesson-template-save", "lesson-template-share", "lesson-template-restore", "lesson-flow-save",
    "lesson-flow-run", "lesson-flow-resume", "ai-promise-save", "ai-promise-ack", "media-upload",
    "transcript-save", "support-profile-save", "voice-feedback-save", "peer-pairs-assign",
    "peer-review-submit", "peer-review-moderate", "peer-review-report", "ocr-recognize",
    "evidence-register", "evidence-revoke", "ai-deliberation-preview", "ai-deliberation-confirm",
    "ai-batch-propose", "portfolio-save", "school-record-save", "retention-policy-save",
    "retention-policy-confirm", "retention-delete-execute", "general-task-save", "general-task-status",
    "general-task-complete", "general-task-verify", "general-task-revision", "general-task-exempt",
    "general-task-reopen", "announcement-save", "announcement-status", "announcement-acknowledge",
    "toolkit-timer", "toolkit-focus", "toolkit-board", "toolkit-picker", "ai-authoring-preview",
    "ai-authoring-generate", "ai-authoring-job-delete",
]
# Actions the function handles outside the route tables.
SPECIAL = [
    "restore-backup", "public-anonymous-compare", "register", "login", "lesson-login", "recover",
    "logout", "migration-export", "media-download", "attachment",
    "export", "direct-migration-status", "direct-migration-",
]
# Unknown, prefix-only, trailing slash, case, extra segment and other-prefix variants.
ODD_PATHS = [
    "/api/essay/", "/api/essay", "/api/essay/unknown-action", "/api/essay/classes/",
    "/api/essay/Classes", "/API/essay/classes", "/api/essay/classes/extra", "/api/essay//classes",
    "/api/essay/content-library", "/api/essay/restore-backup/", "/api/essay/public-anonymous-compare/",
    "/api/essay/Logout", "/api/essay/direct-migration", "/api/games/content-", "/api/games/content-unknown",
    "/api/games/content-library/", "/api/games/content-library/x", "/api/games/Content-library",
    "/api/games/library", "/api/games/public-anonymous-compare", "/api/games/restore-backup", "/other",
]


def matrix_paths():
    essay = sorted(set(READS) | set(WRITES) | set(SPECIAL))
    games = sorted(set(GAME_READS) | set(GAME_WRITES))
    return ["/api/essay/" + a for a in essay] + ["/api/games/" + a for a in games] + ODD_PATHS


IDENTITIES = ["none", "student", "teacher", "other"]
METHODS = ["GET", "HEAD", "POST", "PUT"]
MATRIX_COLUMNS = [f"{m} {who}" for m in METHODS for who in IDENTITIES] + [
    "GET teacher empty-query", "POST teacher cross-site"]

TOKENS = {"student": "tS", "teacher": "tT", "other": "tO", "odd": "tX"}
USERS = {
    "tS": {"id": "s1", "role": "student", "name": "합성학생"},
    "tT": {"id": "t1", "role": "teacher", "name": "합성교사"},
    "tO": {"id": "t2", "role": "teacher", "name": "다른교사"},
    # A user whose id is a dict, to reach the isinstance(actor, dict) side of two routes.
    "tX": {"id": {"id": "t9"}, "role": "teacher", "name": "형태시험"},
}
QUERY_KEYS = [
    "announcement_id", "assignment_id", "attachment_id", "class_id", "context_id", "context_type",
    "date_from", "date_to", "evidence_type", "game_id", "grade_band", "id", "job_id", "kind", "limit",
    "offset", "page", "problem_id", "provider_id", "query", "release_id", "selected", "since",
    "source_type", "status", "student_id", "subject", "task_id", "template_id", "token", "until",
]
FULL_QUERY = urlencode([(k, {"limit": "7", "offset": "3", "page": "2"}.get(k, k)) for k in QUERY_KEYS])
DEFAULT_PAYLOAD = {"id": "p1", "package": {"k": 1}, "evidence_id": "e1"}
LIMITS = {"attachment-add": 3 * 1024 * 1024, "media-upload": essay_api.MEDIA_JSON_MAX_BYTES,
          "voice-feedback-save": essay_api.MEDIA_JSON_MAX_BYTES}

ERRORS = {
    "essay409": lambda: EssayError("합성 충돌", 409),
    "essay": lambda: EssayError("합성 입력 오류"),
    "integrity": lambda: sqlite3.IntegrityError("UNIQUE constraint failed: synthetic"),
    "type": lambda: TypeError("synthetic type"),
    "value": lambda: ValueError("synthetic value"),
    "key": lambda: KeyError("synthetic"),
    "unicode": lambda: UnicodeError("synthetic unicode"),
    "operational": lambda: sqlite3.OperationalError("database is locked"),
    "database": lambda: sqlite3.DatabaseError("synthetic database"),
    "os": lambda: OSError("synthetic disk"),
    "permission": lambda: PermissionError("synthetic permission"),
    "runtime": lambda: RuntimeError("synthetic escape"),
    "attribute": lambda: AttributeError("synthetic attribute"),
}


# ---------------------------------------------------------------- summaries
def _sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


def summary(value):
    if isinstance(value, FakeService):
        return "service"
    if isinstance(value, RecordingHandler):
        return "handler"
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
class FakeService:
    """Records every method call and returns a fixed synthetic value (or raises)."""

    def __init__(self, log, returns, raises):
        self._log = log
        self._returns = returns
        self._raises = raises

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def method(*args, **kwargs):
            self._log.append("svc." + call_text(name, args, kwargs))
            if name in self._raises:
                raise ERRORS[self._raises[name]]()
            return self._value(name, args)
        return method

    def _value(self, name, args):
        spec = self._returns.get(name)
        if name == "authenticate":
            if args[0] in USERS:
                return dict(USERS[args[0]])
            raise EssayError("로그인이 필요합니다.", 401)
        if name in ("login", "lesson_login"):
            return "tNew", {"id": "t1", "role": "teacher"}
        if name == "export_migration_package":
            return {"m": "x" * spec} if spec is not None else {"m": name}
        if name in ("get_answer_media", "attachment"):
            mime, filename = spec or ("image/png", "합성 사진 1.png")
            return {"mime": mime, "content": b"\x89PNG-synthetic", "name": filename}
        if name == "export_csv":
            return "번호,이름\n1,합성\n"
        if name == "ai_preview":
            return {"m": name, "_envelope": {"hidden": 1}}
        if name == "is_local_ocr_available":
            return True
        if name == "get_tesseract_languages":
            return ("kor", "eng")
        if name == "logout":
            return None
        return {"m": name}


class _LogReader:
    def __init__(self, data, log):
        self._inner = BytesIO(data)
        self._log = log

    def read(self, size=-1):
        self._log.append(f"h.read({size})")
        return self._inner.read(size)


class _LogWriter:
    def __init__(self, log):
        self._log = log

    def write(self, data):
        self._log.append("h.write " + body_text(bytes(data)))
        return len(data)


class RecordingHandler(MockHandler):
    """The stage-4 MockHandler with every call the dispatcher makes recorded."""

    def __init__(self, log, path, method, cookie, body, content_length, origin, local, client):
        super().__init__(path, method, None, cookie)
        self._log = log
        self._origin = origin
        self._local = local
        if body is not None:
            self.body = body
        if content_length is not None:
            self.headers["Content-Length"] = content_length
        self.rfile = _LogReader(self.body, log)
        self.wfile = _LogWriter(log)
        if client != "missing":
            self.client_address = client

    def send_response(self, status):
        self._log.append(f"h.send_response({status})")

    def send_header(self, key, value):
        self._log.append(f"h.header {key}: {value}")

    def end_headers(self):
        self._log.append("h.end_headers")

    def json_response(self, status, payload, headers=None):
        text = body_text(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        extra = "" if headers is None else " +" + json.dumps(headers, ensure_ascii=False)
        self._log.append(f"h.json {status} {text}{extra}")

    def same_origin(self):
        self._log.append("h.same_origin")
        return self._origin

    def local_teacher(self):
        self._log.append("h.local_teacher")
        return self._local


# ---------------------------------------------------------------- one step
def _client(spec):
    if spec == "missing":
        return "missing"
    if isinstance(spec, dict):
        return tuple(spec["tuple"])
    return spec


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
    raw = None
    if body is not None:
        raw = body.encode("utf-8") if isinstance(body, str) else bytes.fromhex(body["hex"])
        pad = args.get("pad_to")
        if pad is not None:
            raw = raw + b" " * (pad - len(raw))
    length = args.get("length")
    if length is None and raw is not None and not args.get("no_length"):
        length = str(len(raw))
    client = args.get("client", {"tuple": ["127.0.0.1", 50000]})
    handler = RecordingHandler(log, path, method, cookie or "", raw, length,
                               args.get("origin", True), args.get("local", True), _client(client))
    service = FakeService(log, args.get("returns", {}), args.get("raises", {}))

    def fake_store():
        log.append("store()")
        if "store_raises" in args:
            raise ERRORS[args["store_raises"]]()
        return service

    def fake_secure(h):
        log.append("secure_request(" + summary(h) + ")")
        return args.get("secure", False)

    def fake_local_dispatch(*call_args):
        log.append("local_dispatch" + call_text("", call_args, {}))
        if "migration_raises" in args:
            raise ERRORS[args["migration_raises"]]()
        return args.get("migration_returns", "dm-result")

    env = {"ESSAY_HTTPS": "1"} if args.get("https_env") else {}
    with mock.patch.dict(os.environ, env), \
            mock.patch.object(essay_api, "store", fake_store), \
            mock.patch.object(classroom_tls, "secure_request", fake_secure), \
            mock.patch.object(direct_migration, "local_dispatch", fake_local_dispatch):
        if not args.get("https_env"):
            os.environ.pop("ESSAY_HTTPS", None)
        try:
            result = essay_api.dispatch(handler)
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
    if "cross-site" in parts:
        args["origin"] = False
    return args


# ---------------------------------------------------------------- targeted cases
def CASES():
    cases = []

    def add(name, **args):
        cases.append({"name": name, "args": args})

    E = "/api/essay/"
    # Storage open failures, and what escapes.
    for kind in ("os", "operational", "runtime"):
        add(f"store_raises_{kind}", path=E + "classes", store_raises=kind)
    add("restore_backup_never_opens_store", path=E + "restore-backup", method="POST", store_raises="runtime")
    # Public anonymous compare: client address shapes and missing token.
    for label, client in (("list", ["10.0.0.5", 1]), ("none", None), ("missing", "missing"),
                          ("empty", {"tuple": []}), ("string", "10.0.0.9")):
        add(f"public_compare_client_{label}", path=E + "public-anonymous-compare", who="none", client=client)
    add("public_compare_no_token", path=E + "public-anonymous-compare", who="none", query="")
    add("public_compare_error", path=E + "public-anonymous-compare", who="none",
        raises={"public_anonymous_compare": "essay409"})
    # Request size: every cap at the limit, above it, negative, not a number, missing.
    for action in ("class", "login", "attachment-add", "media-upload", "voice-feedback-save"):
        limit = LIMITS.get(action, 256000)
        add(f"size_at_limit_{action}", path=E + action, method="POST", pad_to=limit)
        add(f"size_over_limit_{action}", path=E + action, method="POST", length=str(limit + 1))
    add("size_negative", path=E + "class", method="POST", length="-1")
    add("size_not_number", path=E + "class", method="POST", length="12x")
    add("size_missing_header", path=E + "class", method="POST", no_length=True)
    add("size_missing_header_cross_site", path=E + "class", method="POST", no_length=True, origin=False)
    # Body shapes.
    add("body_empty", path=E + "class", method="POST", body="")
    add("body_invalid_json", path=E + "class", method="POST", body="{not json")
    add("body_not_utf8", path=E + "class", method="POST", body={"hex": "7b22ff227d"})
    add("body_list", path=E + "class", method="POST", body="[1,2]")
    add("body_string", path=E + "class", method="POST", body='"x"')
    add("body_null", path=E + "login", method="POST", body="null")
    # API key transport for the two key-saving writes.
    key = {"api_key": "sk-synthetic-not-a-key"}
    for action, payload in (("teacher-setup-save", {"ai_account": key}), ("ai-account-save", key)):
        add(f"apikey_{action}_insecure_remote", path=E + action, method="POST", payload=payload, local=False)
        add(f"apikey_{action}_https", path=E + action, method="POST", payload=payload, secure=True, local=False)
        add(f"apikey_{action}_localhost", path=E + action, method="POST", payload=payload)
        add(f"apikey_{action}_empty_key", path=E + action, method="POST",
            payload={"ai_account": {"api_key": ""}} if action == "teacher-setup-save" else {"api_key": ""},
            local=False)
    add("apikey_teacher_setup_not_dict", path=E + "teacher-setup-save", method="POST",
        payload={"ai_account": "sk-x", "api_key": "sk-y"}, local=False)
    add("apikey_other_action_ignored", path=E + "class", method="POST", payload={"ai_account": key, **key},
        local=False)
    # Localhost / HTTPS gated routes.
    add("register_remote", path=E + "register", method="POST", who="none", local=False)
    add("register_error", path=E + "register", method="POST", who="none", raises={"register_teacher": "integrity"})
    add("login_https_env", path=E + "login", method="POST", who="none", https_env=True)
    add("login_secure_cookie", path=E + "login", method="POST", who="none", secure=True)
    add("login_error", path=E + "login", method="POST", who="none", raises={"login": "essay409"})
    add("lesson_login_remote", path=E + "lesson-login", method="POST", who="none", local=False)
    add("lesson_login_https", path=E + "lesson-login", method="POST", who="none", secure=True, local=False)
    add("lesson_login_no_client", path=E + "lesson-login", method="POST", who="none", client="missing")
    add("recover_error", path=E + "recover", method="POST", who="none", raises={"recover": "value"})
    add("offline_key_remote", path=E + "offline-key", local=False)
    add("offline_key_https", path=E + "offline-key", secure=True, local=False)
    # Cookies.
    add("cookie_unknown_token", path=E + "classes", cookie="essay_session=tZ")
    add("cookie_malformed", path=E + "classes", cookie='essay_session="\\x')
    add("cookie_other_name", path=E + "classes", cookie="other=tT")
    add("authenticate_storage_error", path=E + "classes", raises={"authenticate": "operational"})
    # Logout and direct migration.
    add("logout_https_env", path=E + "logout", method="POST", https_env=True)
    add("logout_error", path=E + "logout", method="POST", raises={"logout": "os"})
    add("direct_migration_false", path=E + "direct-migration-status", migration_returns=False)
    add("direct_migration_error", path=E + "direct-migration-status", method="POST", migration_raises="essay409")
    add("direct_migration_escape", path=E + "direct-migration-status", migration_raises="runtime")
    # Migration export size boundary.
    add("migration_export_at_8mb", path=E + "migration-export", method="POST",
        returns={"export_migration_package": 8 * 1024 * 1024 - 8})
    add("migration_export_over_8mb", path=E + "migration-export", method="POST",
        returns={"export_migration_package": 8 * 1024 * 1024 - 7})
    add("migration_export_error", path=E + "migration-export", method="POST",
        raises={"export_migration_package": "integrity"})
    # File downloads: every disposition decision, Unicode names, errors.
    for mime in ("image/jpeg", "image/webp", "audio/webm", "audio/wav", "audio/ogg", "audio/mp4",
                 "audio/mpeg", "audio/x-wav", "video/webm", "application/pdf", "text/html", "image/svg+xml"):
        add(f"media_download_{mime}", path=E + "media-download",
            returns={"get_answer_media": [mime, "녹음 \"1\"; a/b.bin"]})
    for mime in ("image/jpeg", "image/webp", "application/pdf", "text/plain"):
        add(f"attachment_{mime}", path=E + "attachment", returns={"attachment": [mime, "자료 #1.txt"]})
    add("media_download_empty_query", path=E + "media-download", query="id=m1")
    add("attachment_empty_query", path=E + "attachment", query="id=a1")
    for action, method_name in (("media-download", "get_answer_media"), ("attachment", "attachment"),
                                ("export", "export_csv")):
        add(f"download_error_{action}", path=E + action, raises={method_name: "key"})
    # Route-table values that depend on the request.
    add("ai_authoring_jobs_bad_limit", path=E + "ai-authoring-jobs", query="limit=abc")
    add("portfolio_dict_actor", path=E + "portfolio", who="odd", query="class_id=c1")
    add("growth_timeline_dict_actor", path=E + "growth-timeline", who="odd", query="class_id=c1&page=1")
    add("growth_timeline_student", path=E + "growth-timeline", who="student", query="class_id=c1")
    add("package_preview_no_package", path=E + "package-preview", method="POST", payload={"id": "p1"})
    add("ai_provider_test_default", path=E + "ai-provider-test", query="provider_id=")
    # Every except branch from a route-table read, a route-table write and the game tables.
    for kind in ERRORS:
        add(f"read_raises_{kind}", path=E + "classes", raises={"classes": kind})
        add(f"write_raises_{kind}", path=E + "class", method="POST", raises={"new_class": kind})
    for kind in ("essay409", "integrity", "value", "operational", "runtime"):
        add(f"game_read_raises_{kind}", path="/api/games/content-run", raises={"game_content_run": kind})
        add(f"game_write_raises_{kind}", path="/api/games/content-join", method="POST",
            raises={"game_content_join": kind})
    add("ocr_languages_error", path=E + "ocr-available", raises={"get_tesseract_languages": "os"})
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
    lines += [json.dumps(path) + ":" + json.dumps(refs) + ("," if i < len(rows) - 1 else "")
              for i, (path, refs) in enumerate(rows)]
    lines.append("},")
    lines += block("cases", data["cases"])
    lines += block("records", data["records"])
    lines += block("events", data["events"], last=True)
    lines.append("}")
    FIXTURE.parent.mkdir(exist_ok=True)
    FIXTURE.write_text("\n".join(lines) + "\n", encoding="utf-8")
