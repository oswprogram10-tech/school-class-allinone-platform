"""Synthetic route table and a replay harness for the game route dispatcher golden (plan 4-5, step b2).

tests/fixtures/game_routes_golden_4_5.json was recorded from
cloud.game_routes.dispatch_game_route BEFORE that function was split into smaller
module functions, and is replayed afterwards. It holds two parts:

* ``matrix``: every address the dispatcher knows (the shapes of its ``matched``
  test, the server-submission/server-session hand-offs, unknown, prefix-only,
  wrong part count, case and trailing-slash variants), each under /api/games and
  /api/game-modules, times GET/HEAD/POST/PUT/DELETE, times four callers (no
  cookie, a cookie whose session lookup raises, a student, a teacher).
* ``scenarios``: single requests that reach the remaining branches (Origin
  check, request size and Content-Type of /api/games/inspect, empty JSON bodies,
  server packages with and without a server service provider, the settings
  origin of content headers, query defaults, service errors of each kind).

For every request it records the return value (or an exception that leaves the
function), and the ordered list of everything the dispatcher did: cookie reads,
identity and service provider calls, session lookups, header reads, JSON reads
(with their size limit), every game-service call with its arguments, the
server-route hand-off and the provider it got, raw body reads, response status,
headers, JSON bodies and written bytes (length and sha256), and the error given
to ``handler.identity_error``. Identical outcomes are stored once in
``outcomes`` and referenced by index; inside them each call entry and response
is an index into ``parts`` (see ``expand``). Synthetic data only: no network, server
process, real account, key or token.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_game_routes import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import cloud.server_game_routes as server_routes_module
import cloud.server_game_service as server_service_module
from cloud.game_routes import dispatch_game_route
from cloud.identity import IdentityError

try:
    from test_server_game_pipeline import MockHttpHandler
except ImportError:
    from tests.test_server_game_pipeline import MockHttpHandler

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "game_routes_golden_4_5.json"
APP_ORIGIN = "https://class.example.test"
QUERY = "?class_id=c-syn&run_id=run-syn"
GAME_ID = "g-syn"

METHODS = ["GET", "HEAD", "POST", "PUT", "DELETE"]
WHO = ["anon", "broken", "student", "teacher"]
ACTORS = {
    "student": {"id": "s-syn", "role": "student"},
    "teacher": {"id": "t-syn", "role": "teacher"},
}
COOKIES = {"anon": None, "broken": "ck-broken", "student": "ck-student", "teacher": "ck-teacher"}

GET_SUFFIXES = [
    "status", "participation", "catalog", "report", "usage", "reports",
    "shares", "shares/mine", "shares/sh-syn",
    "submissions", "submissions/review", "submissions/sub-syn",
    f"{GAME_ID}/content/index.html", f"{GAME_ID}/content/g/tok-syn/main.js",
    f"{GAME_ID}/state", f"{GAME_ID}/room-status", f"{GAME_ID}/data", f"{GAME_ID}/status",
    f"{GAME_ID}/versions", f"{GAME_ID}/play-session", f"{GAME_ID}/sdk-results", f"{GAME_ID}/sdk-content",
]
POST_SUFFIXES = [
    "inspect", "install", "shares/publish", "shares/withdraw", "shares/sh-syn/install", "shares/sh-syn/report",
    "reports/rp-syn/review", "submissions", "submissions/inspect",
    "submissions/sub-syn/approve", "submissions/sub-syn/reject", "submissions/sub-syn/revoke",
    "submissions/sub-syn/install", "submissions/sub-syn/publish-share", "submissions/sub-syn/withdraw-share",
] + [f"{GAME_ID}/{action}" for action in (
    "start", "stop", "release", "join", "sync", "leave", "rollback", "version", "uninstall",
    "engine-ticket", "content-grant", "library-add", "library-remove", "sdk-progress", "sdk-result", "sdk-check")]
OTHER_SUFFIXES = [
    # matched, then a nested branch gives up (return False inside the share/submission blocks)
    "submissions/content/x", "shares/content/x", "submissions/start", "shares/start", "reports/start",
    # hand-offs to the server game route dispatcher
    "server-submissions", "server-submissions/srv-syn/approve", "server-sessions", "server-sessions/ss-syn",
    # never matched
    "", "unknown", "shares/sh-syn/extra", "submissions/sub-syn/unknown", f"{GAME_ID}/unknown",
    f"{GAME_ID}/STATE", "STATUS", "status/", f"{GAME_ID}/state/", f"{GAME_ID}/content",
    "a/b/c/d/e", "reports/rp-syn/approve",
]
RAW_PATHS = ["/api/gamesx/status", "/api/game-modulesx", "/API/games/status", "/api/other", "/", "/api/gamesx/g/state"]


def matrix_paths():
    paths = []
    for suffix in GET_SUFFIXES + POST_SUFFIXES + OTHER_SUFFIXES:
        for prefix in ("/api/games", "/api/game-modules"):
            path = prefix + ("/" + suffix if suffix else "")
            if path not in paths:  # "submissions" is both a GET and a POST address
                paths.append(path)
    return paths + RAW_PATHS


def SCENARIOS():
    s = []

    def add(name, path, method="POST", **kwargs):
        s.append({"name": name, "path": path, "method": method, **kwargs})

    g = "/api/games"
    # POST Origin check: other origin rejected, same origin and missing Origin pass.
    add("origin_rejected", f"{g}/{GAME_ID}/start", headers={"Origin": "https://evil.example.test"})
    add("origin_rejected_no_cookie", f"{g}/inspect", who="anon", headers={"Origin": "https://evil.example.test"})
    add("origin_same", f"{g}/{GAME_ID}/start", headers={"Origin": APP_ORIGIN})
    add("origin_empty", f"{g}/{GAME_ID}/start", headers={"Origin": ""})
    # Empty JSON body (read_json returned None) at every reader.
    for suffix in ("submissions", "submissions/inspect", "shares/sh-syn/report", "shares/sh-syn/install",
                   "shares/publish", "reports/rp-syn/review", "inspect", "install", f"{GAME_ID}/start"):
        add(f"body_none:{suffix}", f"{g}/{suffix}", body=None,
            headers={"Content-Type": "application/json"} if suffix == "inspect" else {})
    add("body_none:submissions/approve", f"{g}/submissions/sub-syn/reject", body=None)
    # Server packages: with the given server provider and with the built-in fallback.
    for suffix in ("submissions", "submissions/inspect"):
        for key in ("package_type", "runtime_type"):
            add(f"server_pkg:{suffix}:{key}", f"{g}/{suffix}", body={key: "server", "name": "syn"})
            add(f"server_pkg_fallback:{suffix}:{key}", f"{g}/{suffix}", body={key: "server"}, server_provider=False)
        add(f"server_pkg_list_body:{suffix}", f"{g}/{suffix}", body=["server"])
        add(f"server_pkg_web:{suffix}", f"{g}/{suffix}", body={"package_type": "web"})
    # /api/games/inspect: JSON and raw bodies, Content-Length checks, dict and non-dict results.
    add("inspect_json", f"{g}/inspect", headers={"Content-Type": "application/json; charset=utf-8"}, body={"package_base64": "c3lu"})
    add("inspect_raw", f"{g}/inspect", headers={"Content-Type": "application/zip", "Content-Length": "7"}, raw=b"PK-syn!")
    add("inspect_raw_no_type", f"{g}/inspect", headers={"Content-Length": "4"}, raw=b"PKsy")
    add("inspect_raw_list_result", f"{g}/inspect", headers={"Content-Length": "3"}, raw=b"abc", inspect_result="list")
    add("inspect_json_list_result", f"{g}/inspect", headers={"Content-Type": "application/json"}, body={}, inspect_result="list")
    add("inspect_bad_length", f"{g}/inspect", headers={"Content-Length": "seven"})
    add("inspect_zero_length", f"{g}/inspect", headers={"Content-Length": "0"})
    add("inspect_negative_length", f"{g}/inspect", headers={"Content-Length": "-1"})
    add("inspect_max_length", f"{g}/inspect", headers={"Content-Length": str(50 * 1024 * 1024)}, raw=b"x")
    add("inspect_too_large", f"{g}/inspect", headers={"Content-Length": str(50 * 1024 * 1024 + 1)})
    add("inspect_modules_prefix", "/api/game-modules/inspect", headers={"Content-Type": "application/json"}, body={})
    # Content files: headers follow settings.public_origin; HEAD writes no body.
    for origin in (APP_ORIGIN, "http://localhost:8080", "javascript:alert(1)", None):
        for method in ("GET", "HEAD"):
            add(f"content:{origin}:{method}", f"{g}/{GAME_ID}/content/g/tok/index.html", method=method, origin=origin)
    add("content_big", f"{g}/{GAME_ID}/content/a.bin", method="GET", content_size=200000)
    # Query defaults (no query string) and explicit values.
    for suffix in ("status", "report", f"{GAME_ID}/state", f"{GAME_ID}/room-status", f"{GAME_ID}/play-session",
                   f"{GAME_ID}/sdk-content", f"{GAME_ID}/sdk-results", f"{GAME_ID}/status"):
        add(f"no_query:{suffix}", f"{g}/{suffix}", method="GET", query="")
        add(f"other_query:{suffix}", f"{g}/{suffix}", method="GET", query="?class_id=c-2&class_id=c-3&run_id=")
    # join: client address present or missing.
    add("join_client_ip", f"{g}/{GAME_ID}/join", client_address=("203.0.113.9", 4444))
    add("join_no_client", f"{g}/{GAME_ID}/join", client_address=None)
    add("join_empty_client", f"{g}/{GAME_ID}/join", client_address=())
    # Retired engine game vs unknown engine id.
    add("engine_retired", f"{g}/alley8/engine-ticket")
    add("engine_unknown", f"{g}/{GAME_ID}/engine-ticket", who="anon")
    # Payload merge for share publish/withdraw from a submission; approve ignores the body.
    add("submission_publish_share_body", f"{g}/submissions/sub-syn/publish-share", body={"class_id": "c-9", "submission_id": "x"})
    add("submission_withdraw_share_body", f"{g}/submissions/sub-syn/withdraw-share", body={"reason": "r"})
    add("submission_reject_empty", f"{g}/submissions/sub-syn/reject", body={})
    # Service errors: IdentityError keeps its status/code, anything else goes to the same handler.
    for kind in ("identity", "runtime", "value"):
        add(f"err:{kind}:list_game_share_reports", f"{g}/reports", method="GET", error={"method": "list_game_share_reports", "kind": kind})
        add(f"err:{kind}:serve_module_content", f"{g}/{GAME_ID}/content/x.js", method="GET", error={"method": "serve_module_content", "kind": kind})
        add(f"err:{kind}:start_game", f"{g}/{GAME_ID}/start", error={"method": "start_game", "kind": kind})
        add(f"err:{kind}:submit_game_package", f"{g}/submissions", error={"method": "submit_game_package", "kind": kind})
        add(f"err:{kind}:inspect_package", f"{g}/inspect", headers={"Content-Type": "application/json"}, error={"method": "inspect_package", "kind": kind})
        add(f"err:{kind}:game_service_provider", f"{g}/status", method="GET", error={"method": "<provider>", "kind": kind})
        add(f"err:{kind}:read_json", f"{g}/install", error={"method": "<read_json>", "kind": kind})
        add(f"err:{kind}:server_provider", f"{g}/submissions", body={"package_type": "server"}, error={"method": "<server_provider>", "kind": kind})
    add("err:identity:get_submission:anon", f"{g}/submissions/sub-syn", method="GET", who="anon",
        error={"method": "get_submission", "kind": "identity"})
    # Hand-off with the built-in server provider (no server_game_service_provider given).
    add("server_route_fallback", f"{g}/server-submissions", method="GET", server_provider=False)
    add("server_route_fallback_modules", "/api/game-modules/server-sessions/x", method="POST", server_provider=False)
    add("server_route_returns_false", f"{g}/server-sessions", method="DELETE", server_route_result=False)
    return [{"who": "teacher", "query": QUERY, "headers": {}, "body": {"class_id": "c-syn"}, **item} for item in s]


# ---------------------------------------------------------------- recording fakes
def _short(value):
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return {"$bytes": len(value), "sha256": hashlib.sha256(value).hexdigest()[:16]}
    if isinstance(value, dict) and set(value) == {"id", "role"}:
        return "actor:" + value["id"]
    if isinstance(value, (dict, list, tuple)):
        return json.loads(json.dumps(value, ensure_ascii=False, default=str))
    return f"<{type(value).__name__}>"


def _call(log, name, args=(), kwargs=None):
    entry = [name] + [_short(arg) for arg in args]
    if kwargs:
        entry.append({key: _short(value) for key, value in sorted(kwargs.items())})
    log.append(entry)


def _error(kind):
    if kind == "identity":
        return IdentityError("합성 거절", 403, "SYN_DENIED")
    if kind == "runtime":
        return RuntimeError("synthetic failure")
    return ValueError("synthetic bad value")


class _Headers(dict):
    def __init__(self, data, log):
        super().__init__(data)
        self._log = log

    def get(self, key, default=None):
        self._log.append(["header", key])
        return super().get(key, default)


class _RawBody(io.BytesIO):
    def __init__(self, data, log):
        super().__init__(data)
        self._log = log

    def read(self, size=-1):
        self._log.append(["rfile.read", size])
        return super().read(size)


class RecordingHandler(MockHttpHandler):
    """The existing MockHttpHandler with every call the dispatcher makes logged."""

    def __init__(self, log, spec):
        super().__init__(command=spec["method"], path=spec["path"] + spec["query"],
                         headers=None, body=spec["body"], cookie=COOKIES[spec["who"]])
        self._log = log
        self._spec = spec
        self.headers = _Headers(spec["headers"], log)
        self.rfile = _RawBody(spec.get("raw", b""), log)
        if "client_address" in spec:
            self.client_address = spec["client_address"]
        else:
            self.client_address = ("198.51.100.7", 5555)

    def cookie_value(self):
        self._log.append(["cookie_value"])
        return super().cookie_value()

    def read_json(self, max_bytes=64 * 1024):
        self._log.append(["read_json", max_bytes])
        error = self._spec.get("error") or {}
        if error.get("method") == "<read_json>":
            raise _error(error["kind"])
        return json.loads(json.dumps(super().read_json(max_bytes)))

    def send_json(self, status, payload):
        _call(self._log, "send_json", (status, payload))
        super().send_json(status, payload)

    def send_response(self, code):
        _call(self._log, "send_response", (code,))
        super().send_response(code)

    def send_header(self, key, value):
        _call(self._log, "send_header", (key, value))
        super().send_header(key, value)

    def end_headers(self):
        self._log.append(["end_headers"])
        super().end_headers()

    def identity_error(self, err):
        self._log.append(["identity_error", type(err).__name__, str(err),
                          getattr(err, "status", None), getattr(err, "code", None)])
        super().identity_error(err)


class _WFile(io.BytesIO):
    def __init__(self, log):
        super().__init__()
        self._log = log

    def write(self, data):
        _call(self._log, "wfile.write", (bytes(data),))
        return super().write(data)


class RecordingGameService:
    """Logs each service method with its arguments and returns a fixed small value."""

    db = "<db-syn>"
    bucket = "<bucket-syn>"

    def __init__(self, log, spec):
        self._log = log
        self._spec = spec

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def method(*args, **kwargs):
            _call(self._log, "svc." + name, args, kwargs)
            error = self._spec.get("error") or {}
            if error.get("method") == name:
                raise _error(error["kind"])
            if name == "serve_module_content":
                data = (b"<syn>" * (self._spec.get("content_size", 40) // 5 + 1))[: self._spec.get("content_size", 40)]
                return data, "text/html; charset=utf-8"
            if name == "inspect_package":
                if self._spec.get("inspect_result") == "list":
                    return ["inspected"]
                return {"ok": True, "name": "syn", "_files": ["a"], "_raw": "x"}
            if name in {"list_game_shares", "list_my_game_shares"}:
                return [{"id": "sh-syn", "m": name}]
            return {"m": name}

        return method


class RecordingServerGameService:
    def __init__(self, log, label):
        self._log = log
        self.label = label

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def method(*args, **kwargs):
            _call(self._log, f"srv[{self.label}]." + name, args, kwargs)
            return {"m": "srv." + name}

        return method


def run_step(spec):
    log = []
    error = spec.get("error") or {}

    class Identity:
        def session(self, cookie):
            log.append(["identity.session", cookie])
            if spec["who"] == "broken":
                raise RuntimeError("synthetic session failure")
            return dict(ACTORS[spec["who"]])

    def identity_provider():
        log.append(["identity_provider"])
        return Identity()

    svc = RecordingGameService(log, spec)

    def game_service_provider():
        log.append(["game_service_provider"])
        if error.get("method") == "<provider>":
            raise _error(error["kind"])
        return svc

    def server_game_service_provider():
        log.append(["server_game_service_provider"])
        if error.get("method") == "<server_provider>":
            raise _error(error["kind"])
        return RecordingServerGameService(log, "given")

    def fallback_server_service(db, bucket):
        _call(log, "ServerGameService", (db, bucket))
        return RecordingServerGameService(log, "fallback")

    def fake_server_route(handler, path, *, settings, identity_provider, server_game_service_provider):
        _call(log, "dispatch_server_game_route", (path,), {
            "handler_is_given": handler is handler_obj, "settings_is_given": settings is settings_obj,
            "identity_provider_is_given": identity_provider is identity_provider_fn,
            "server_provider_is_given": server_game_service_provider is given_provider})
        made = server_game_service_provider()
        log.append(["server provider made", getattr(made, "label", None)])
        return spec.get("server_route_result", True)

    settings_obj = SimpleNamespace(public_origin=spec.get("origin", APP_ORIGIN))
    handler_obj = RecordingHandler(log, spec)
    handler_obj.wfile = _WFile(log)
    identity_provider_fn = identity_provider
    given_provider = server_game_service_provider if spec.get("server_provider", True) else None
    outcome = {}
    with mock.patch.object(server_routes_module, "dispatch_server_game_route", fake_server_route), \
            mock.patch.object(server_service_module, "ServerGameService", fallback_server_service):
        try:
            outcome["return"] = dispatch_game_route(
                handler_obj, spec["path"], settings=settings_obj, identity_provider=identity_provider_fn,
                game_service_provider=game_service_provider, server_game_service_provider=given_provider)
        except Exception as exc:  # recorded, never expected from the dispatcher
            outcome["exception"] = [type(exc).__name__, str(exc)]
    outcome["calls"] = log
    outcome["response"] = {
        "status": handler_obj.sent_status,
        "json": _short(handler_obj.sent_json),
        "headers": handler_obj.sent_headers,
        "body": _short(handler_obj.wfile.getvalue()),
    }
    return json.loads(json.dumps(outcome, ensure_ascii=False))


def matrix_spec(path, method, who):
    return {"path": path, "method": method, "who": who, "query": QUERY,
            "headers": {"Content-Type": "application/json"}, "body": {"class_id": "c-syn"}}


def expand(packed, parts):
    """Turn a stored outcome (call and response entries given as indexes into ``parts``) back into a full one."""
    outcome = {key: value for key, value in packed.items() if key not in {"calls", "response"}}
    outcome["calls"] = [parts[number] for number in packed["calls"]]
    outcome["response"] = parts[packed["response"]]
    return outcome


def build():
    """Run every matrix cell and scenario; identical outcomes and identical call entries are stored once."""
    outcomes, index = [], {}
    parts, part_index = [], {}

    def part(value):
        key = json.dumps(value, ensure_ascii=False, sort_keys=True)
        if key not in part_index:
            part_index[key] = len(parts)
            parts.append(value)
        return part_index[key]

    def ref(outcome):
        key = json.dumps(outcome, ensure_ascii=False, sort_keys=True)
        if key not in index:
            index[key] = len(outcomes)
            packed = {name: value for name, value in outcome.items() if name not in {"calls", "response"}}
            packed["calls"] = [part(entry) for entry in outcome["calls"]]
            packed["response"] = part(outcome["response"])
            outcomes.append(packed)
        return index[key]

    grid = {}
    for path in matrix_paths():
        grid[path] = {method: [ref(run_step(matrix_spec(path, method, who))) for who in WHO] for method in METHODS}
    scenarios = []
    for spec in SCENARIOS():
        args = {key: value for key, value in spec.items() if key not in {"raw", "client_address"}}
        if "raw" in spec:
            args["raw_hex"] = spec["raw"].hex()
        if "client_address" in spec:
            args["client_address"] = spec["client_address"]
        scenarios.append({"args": args, "outcome": ref(run_step(spec))})
    return {
        "matrix": {"methods": METHODS, "who": WHO, "query": QUERY, "grid": grid},
        "scenarios": scenarios,
        "outcomes": outcomes,
        "parts": parts,
    }


def spec_from_args(args):
    spec = {key: value for key, value in args.items() if key not in {"raw_hex", "client_address"}}
    if "raw_hex" in args:
        spec["raw"] = bytes.fromhex(args["raw_hex"])
    if "client_address" in args:
        value = args["client_address"]
        spec["client_address"] = tuple(value) if isinstance(value, list) else value
    return spec


def record():
    data = json.loads(json.dumps(build(), ensure_ascii=False))
    def one(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    def rows(items):
        return "[\n" + ",\n".join(one(item) for item in items) + "\n]"

    grid = data["matrix"]["grid"]
    head = {key: value for key, value in data["matrix"].items() if key != "grid"}
    text = (
        '{"matrix":' + one(head)[:-1] + ',"grid":{\n'
        + ",\n".join(one(path) + ":" + one(cells) for path, cells in grid.items()) + "\n}},\n"
        + '"scenarios":' + rows(data["scenarios"]) + ",\n"
        + '"outcomes":' + rows(data["outcomes"]) + ",\n"
        + '"parts":' + rows(data["parts"]) + "}"
    )
    assert json.loads(text) == data
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(text + "\n", encoding="utf-8")
    return data


def line_coverage():
    """Lines of dispatch_game_route never executed by the matrix and scenarios (for the report only)."""
    import sys
    import inspect
    import cloud.game_routes as routes_module

    code = routes_module.dispatch_game_route.__code__
    lines, start = inspect.getsourcelines(routes_module.dispatch_game_route)
    hit = set()
    filename = code.co_filename

    def tracer(frame, event, arg):
        if frame.f_code.co_filename != filename:
            return None
        if event in ("line", "call"):
            hit.add(frame.f_lineno)
        return tracer

    sys.settrace(tracer)
    try:
        build()
    finally:
        sys.settrace(None)
    missing = []
    for offset, text in enumerate(lines):
        number = start + offset
        stripped = text.strip()
        if not stripped or stripped.startswith("#") or number in hit:
            continue
        missing.append((number, stripped))
    return missing
