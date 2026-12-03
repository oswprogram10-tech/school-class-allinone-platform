"""Synthetic route table and a replay harness for the cloud API dispatcher golden (plan 4-5, step b1).

tests/fixtures/api_dispatch_routes_golden_4_5.json was recorded from
``handler_for(...).Handler.dispatch`` (cloud/api_server.py) BEFORE that method
was split into smaller methods, and is replayed afterwards. Every case builds a
handler without a socket (``Handler.__new__`` as in tests/test_marketplace.py),
replaces every sub-dispatcher it can reach -- the ``self.*_route`` methods,
``internal_notifications_run_due``, ``serve_preview`` and the module-level
``dispatch_*`` functions that ``dispatch`` calls directly -- with recording fakes
that answer a scripted True/False (or raise), and replaces the services the
dispatcher calls itself (identity session, account setup gate, server-game
gateway and state, backups, the internal bearer and Scheduler OIDC checks) with
recording fakes. ``send_json``/``reply`` stay real: the raw HTTP response the
handler writes (status line, headers except Date, body) is recorded.

For each case the recording holds (1) the ordered list of every fake that was
called, with its path and a summary of its arguments and answer, (2) the status
line and headers written, (3) the body (short bodies verbatim, long ones as
sha256 and length) and (4) an exception that left ``dispatch``. Identical
outcomes, header blocks and bodies are stored once and referenced by index.

The matrix is every known path x GET/HEAD/POST/PUT/DELETE/OPTIONS x
cookie (none/teacher/student) x settings context (onboarding off/on,
service_state active/maintenance, setup gate pass/deny/crash), plus a static
root block, an internal-route block (bearer/Scheduler check missing/refused/
accepted, body limits, gateway faults) and, for every distinct order of
sub-dispatcher questions, one variant per position where that sub-dispatcher
answers True (and one where the last one raises). Synthetic data only; no
network, socket, server process, real key or real account.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_api_dispatch_routes import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import dataclasses
import hashlib
import io
import json
import os
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest import mock
from urllib.parse import unquote, urlsplit

from cloud import api_server
from cloud import backup_oidc
from cloud import internal_auth
from cloud.config import Settings
from cloud.identity import IdentityError
from cloud.service_container import CloudServices

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "api_dispatch_routes_golden_4_5.json"

METHODS = ("GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS")
COOKIES = ("-", "teacher", "student")
# (onboarding_required, service_state, account_setup().require_access behaviour)
CONTEXTS = (
    (False, "active", "pass"),
    (False, "maintenance", "pass"),
    (True, "active", "pass"),
    (True, "active", "deny"),
    (True, "active", "crash"),
    (True, "maintenance", "pass"),
    (True, "maintenance", "deny"),
    (True, "maintenance", "crash"),
)

# Every path-like string literal of the pre-split dispatch (66, extracted with ast),
# in the order it appears in the function.
LITERAL_PATHS = (
    "/api/migration/v3/", "/api/oidc/", "/internal/server-games/", "/api/internal/admin/teachers/",
    "/api/internal/admin/school-admins", "/internal/backup/run-due", "/internal/notifications/run-due",
    "/api/essay/session", "/api/essay/register", "/api/essay/login", "/api/essay/recover",
    "/api/essay/lesson-login", "/api/essay/picture-login", "/api/essay/picture-catalog",
    "/api/essay/picture-password", "/api/essay/class-roster", "/api/essay/class-login",
    "/api/essay/logout", "/api/essay/account", "/api/essay/signup-school-preview",
    "/api/essay/join-requests", "/api/essay/join-requests/status", "/api/essay/join-requests/withdraw",
    "/api/essay/school-applications", "/api/essay/teacher-setup", "/api/essay/teacher-setup-save",
    "/api/essay/login-measurement", "/api/essay/policy", "/api/essay/policy-save", "/api/essay/ai-settings",
    "/api/essay/backup-policy", "/api/essay/backup-policy-save", "/api/essay/weather",
    "/api/essay/network-test-create", "/api/essay/network-test-status", "/api/essay/network-test-close",
    "/api/essay/network-test-join", "/api/essay/network-test-ping", "/api/essay/network-test-report",
    "/api/", "/health", "/healthz", "/api/vote/verify-code", "/api/vote/submit", "/vote/api/verify-code",
    "/vote/api/submit", "/api/inquiry/code-info", "/api/inquiry/join", "/api/essay/", "/api/vote/",
    "/vote/api/", "/api/games", "/api/inquiry/", "/api/class-materials/", "/api/essay/school-admin/",
    "/ready", "/readyz", "/api/cloud/status", "/", "/api/status", "/학생용_프로그램/",
    "/api/essay/notifications/", "/api/essay/attendance", "/api/essay/absence-notice",
    "/api/games/content-", "/api/marketplace/",
)
# Representative paths under each prefix, the admin game review path (a module name,
# not a literal), unknown and near-miss paths, case / trailing slash / query /
# percent-encoding variants, extra segments, dot segments and backslashes.
EXTRA_PATHS = (
    api_server.ADMIN_GAME_REVIEW_PATH,
    "/api/migration/v3/export", "/api/oidc/token", "/internal/server-games/exchange",
    "/internal/server-games/unknown", "/internal/server-games/exchange/extra",
    "/api/internal/admin/teachers/t-synthetic", "/api/internal/admin/teachers",
    "/api/internal/admin/school-admins/", "/internal/backup/run-due/", "/internal/notifications/run-due/",
    "/api/essay/unknown-feature", "/api/essay/notifications/preferences", "/api/essay/attendance/today",
    "/api/essay/absence-notice/list", "/api/essay/ai-authoring/draft", "/api/essay/school-admin/login",
    "/api/essay/school-admin/dashboard", "/api/essay/session/", "/api/essay/SESSION",
    "/api/vote/sessions", "/vote/api/sessions", "/api/vote", "/vote/apix", "/api/vote/verify-code/",
    "/api/games/rooms", "/api/games/content-library", "/api/gamesx", "/api/inquiry", "/api/inquiry/missions",
    "/api/class-materials/search", "/api/class-materials", "/api/marketplace/search", "/api/marketplace",
    "/api/unknown", "/api", "/API/status", "/api/status/", "/Health", "/health/", "/health?probe=1",
    "/%68ealth", "/api/cloud/status/", "/nope", "/index.html", "/.hidden", "",
    "/a/../health", "/./health", "/%2e%2e/health", "/api\\essay", "/api/%5cessay/session",
    "/static/a\\b.js",
)
PATHS = LITERAL_PATHS + EXTRA_PATHS

SERVER_GAME_ACTIONS = ("exchange", "authorize", "state_load", "state_save", "library", "unknown")
# Body variants for the internal server-game routes: (name, extra headers, body bytes)
BODIES = {
    "std": ({"Content-Type": "application/json", "Content-Length": "2"}, b"{}"),
    "cl20k": ({"Content-Type": "application/json", "Content-Length": "20000"}, b"{}"),
    "cl3m": ({"Content-Type": "application/json", "Content-Length": str(3 * 1024 * 1024)}, b"{}"),
    "badjson": ({"Content-Type": "application/json", "Content-Length": "3"}, b"{x}"),
    "text": ({"Content-Type": "text/plain", "Content-Length": "2"}, b"{}"),
}
AUTHS = {"-": None, "bad": "Bearer synthetic-bad", "good": "Bearer synthetic-good"}
FAULTS = ("-", "identity", "runtime")

ROUTE_METHODS = (
    "oidc_route", "admin_directory_route", "school_admin_route", "guardian_route", "notifications_route",
    "account_setup_route", "network_diagnostics_route", "teacher_tools_route", "backup_route",
    "game_content_share_route", "classroom_route", "external_link_route", "attendance_route",
    "assessment_route", "curriculum_route", "evaluation_materials_route", "extension_route",
    "identity_route", "vote_route", "game_content_route", "game_route", "inquiry_route",
    "tasks_announcements_route", "classroom_toolkit_route", "classroom_diagnostic_route",
    "growth_timeline_route", "class_materials_route", "marketplace_route", "ai_authoring_route",
    "internal_notifications_run_due", "serve_preview",
)
MODULE_DISPATCHERS = (
    "dispatch_direct_migration", "dispatch_admin_game_review_route",
    "dispatch_offline_device_route", "dispatch_weather_route",
)
SCHEDULER_ENV = {
    "THINKGROW_BACKUP_AUDIENCE": "https://synthetic.invalid/backup",
    "THINKGROW_BACKUP_SCHEDULER_EMAIL": "scheduler@synthetic.invalid",
}
ACTORS = {
    "synthetic-teacher": {"id": "t-synthetic", "role": "teacher"},
    "synthetic-student": {"id": "s-synthetic", "role": "student"},
}


# ---------------------------------------------------------------- case keys
def case_key(method, path, cookie="-", ctx=0, root=0, auth="-", fault="-", body="std"):
    return json.dumps([method, path, cookie, ctx, root, auth, fault, body], ensure_ascii=False)


def CASES():
    """The ordered list of case keys (JSON arrays); the fixture stores one outcome per key."""
    keys = []
    for path in PATHS:
        for method in METHODS:
            for cookie in COOKIES:
                for ctx in range(len(CONTEXTS)):
                    keys.append(case_key(method, path, cookie, ctx))
    # Static preview root present (the root-less branch is in the block above).
    for path in PATHS:
        for method in METHODS:
            keys.append(case_key(method, path, root=1))
    # Internal server-game routes: method gate, bearer check, maintenance, body limits, gateway faults.
    for action in SERVER_GAME_ACTIONS:
        path = "/internal/server-games/" + action
        for method in METHODS:
            for auth in AUTHS:
                keys.append(case_key(method, path, auth=auth))
        for ctx in (0, 1):
            for auth in AUTHS:
                for fault in FAULTS:
                    for body in BODIES:
                        keys.append(case_key("POST", path, ctx=ctx, auth=auth, fault=fault, body=body))
    # Scheduler routes: method gate, OIDC check, maintenance, service fault.
    for path in ("/internal/backup/run-due", "/internal/notifications/run-due"):
        for method in METHODS:
            for ctx in (0, 1):
                for auth in AUTHS:
                    for fault in FAULTS:
                        keys.append(case_key(method, path, ctx=ctx, auth=auth, fault=fault))
    return keys


# ---------------------------------------------------------------- recording fakes
def _summary(value, handler):
    if value is handler:
        return "self"
    if callable(value):
        return getattr(value, "__name__", type(value).__name__)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return repr(value)
    return type(value).__name__


class Run:
    """One dispatch call: the scripted answers and the ordered call log.

    An argument equal to the request's decoded path is written as ``@`` so that the
    same order of questions on different paths is stored once.
    """

    def __init__(self, cookie_actor_access, fault, script, path):
        self.path = path
        self.access = cookie_actor_access
        self.fault = fault
        self.script = script or {}
        self.calls = []
        self.counts = {}

    def answer(self, name, entry):
        index = self.counts.get(name, 0)
        self.counts[name] = index + 1
        mode = self.script.get("%s#%d" % (name, index), "false")
        if mode == "raise":
            self.calls.append(entry + " -> raise")
            raise RuntimeError("synthetic sub-dispatcher failure: " + name)
        self.calls.append(entry + " -> " + ("True" if mode == "true" else "False"))
        return mode == "true"

    def arg(self, value):
        return "@" if value == self.path else str(value)

    def service_fault(self, name):
        if self.fault == "identity":
            self.calls.append(name + " !IdentityError")
            raise IdentityError("synthetic service refusal", 403, "SYNTHETIC_DENIED")
        if self.fault == "runtime":
            self.calls.append(name + " !RuntimeError")
            raise RuntimeError("synthetic service failure")


def _route_fake(run, name):
    def fake(*args):
        return run.answer(name, "%s(%s)" % (name, ", ".join(run.arg(arg) for arg in args)))
    return fake


def _module_fake(run, name):
    def fake(handler, path, **kwargs):
        detail = ", ".join("%s=%s" % (key, _summary(kwargs[key], handler)) for key in sorted(kwargs))
        return run.answer(name, "%s(%s, %s; %s)" % (name, _summary(handler, handler), run.arg(path), detail))
    fake.__name__ = name
    return fake


class FakeIdentity:
    def __init__(self, run):
        self.run = run

    def session(self, cookie):
        self.run.calls.append("identity.session(%s)" % (cookie or "-"))
        if cookie in ACTORS:
            return dict(ACTORS[cookie])
        raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")


class FakeAccountSetup:
    def __init__(self, run):
        self.run = run

    def require_access(self, actor):
        self.run.calls.append("account_setup.require_access(%s) [%s]" % (actor.get("id"), self.run.access))
        if self.run.access == "deny":
            raise IdentityError("교사의 최초 운영 설정을 완료해 주세요.", 409, "ACCOUNT_SETUP_REQUIRED")
        if self.run.access == "crash":
            raise RuntimeError("synthetic setup store failure")


class FakeGateway:
    def __init__(self, run, prefix):
        self.run = run
        self.prefix = prefix

    def __getattr__(self, name):
        if name not in {"library_gateway", "exchange_gateway_ticket", "authorize_gateway", "state_load", "state_save"}:
            raise AttributeError(name)

        def method(*args):
            label = "%s.%s(%s)" % (self.prefix, name, ", ".join(
                json.dumps(arg, sort_keys=True) if isinstance(arg, dict) else _summary(arg, None) for arg in args))
            self.run.calls.append(label)
            self.run.service_fault(label)
            return {"synthetic": label}
        method.__name__ = name
        return method


class FakeBackups:
    def __init__(self, run):
        self.run = run

    def run_due(self, **kwargs):
        label = "backups.run_due(%s)" % json.dumps(kwargs, sort_keys=True)
        self.run.calls.append(label)
        self.run.service_fault(label)
        return {"synthetic": "backup run"}


def _provider(run, name, factory):
    def provider(services):
        run.calls.append("services.%s()" % name)
        return factory()
    provider.__name__ = name
    return provider


def _fake_bearer(run):
    def require_internal_bearer(authorization):
        run.calls.append("require_internal_bearer(%s)" % (authorization or "-"))
        if authorization != AUTHS["good"]:
            raise IdentityError("synthetic bearer refused", 401, "ENGINE_BRIDGE_AUTH_REQUIRED")
    return require_internal_bearer


def _fake_scheduler(run):
    def verify_scheduler_request(authorization, audience, email, **kwargs):
        run.calls.append("verify_scheduler_request(%s, %s, %s%s)" % (
            authorization or "-", audience, email, ", " + json.dumps(sorted(kwargs)) if kwargs else ""))
        if authorization != AUTHS["good"]:
            raise IdentityError("synthetic scheduler refused", 401, "SCHEDULER_UNAUTHORIZED")
        return {"email": email}
    return verify_scheduler_request


# ---------------------------------------------------------------- one case
def _static_root(tmp):
    hosting = Path(tmp) / "hosting"
    if not hosting.is_dir():
        hosting.mkdir(parents=True)
        (Path(tmp) / "build-manifest.json").write_text(
            json.dumps({"generated_by": "think-grow-firebase-prepare-v1"}), encoding="utf-8")
    return hosting


# The standard library's reason phrase for a few status codes changed between
# Python versions (for example 413 is "Request Entity Too Large" up to 3.11 and
# "Content Too Large" from 3.13). The fixture was recorded with the newer
# phrases, so the older ones are read as the newer ones here. Only the phrase
# the library picks on its own is touched; the status code is never changed.
_REASON_PHRASES = {
    "413 Request Entity Too Large": "413 Content Too Large",
    "414 Request-URI Too Long": "414 URI Too Long",
    "416 Requested Range Not Satisfiable": "416 Range Not Satisfiable",
    "422 Unprocessable Entity": "422 Unprocessable Content",
}


def _stable_status_line(line):
    version, sep, rest = line.partition(" ")
    if sep and version.startswith("HTTP/") and rest in _REASON_PHRASES:
        return version + " " + _REASON_PHRASES[rest]
    return line


def _parse_response(raw):
    head, sep, body = raw.partition(b"\r\n\r\n")
    lines = [line for line in head.decode("latin-1").split("\r\n") if line] if raw else []
    lines = [line for line in lines if not line.lower().startswith("date:")]
    if lines:
        lines[0] = _stable_status_line(lines[0])
    return lines, (body if sep else b"")


def run_case(key, script=None, tmp=None):
    """Dispatch one request described by ``key``; return (calls, header lines, body bytes, exception)."""
    method, path, cookie, ctx, root, auth, fault, body_name = json.loads(key)
    onboarding, state, access = CONTEXTS[ctx]
    run = Run(access, fault, script, unquote(urlsplit(path).path))
    settings = dataclasses.replace(Settings.load({}), onboarding_required=onboarding, service_state=state)
    with ExitStack() as stack:
        stack.enter_context(mock.patch.dict(os.environ, SCHEDULER_ENV))
        stack.enter_context(mock.patch.object(api_server, "_LOGGER", mock.Mock()))
        for name in MODULE_DISPATCHERS:
            stack.enter_context(mock.patch.object(api_server, name, _module_fake(run, name)))
        stack.enter_context(mock.patch.object(internal_auth, "require_internal_bearer", _fake_bearer(run)))
        stack.enter_context(mock.patch.object(backup_oidc, "verify_scheduler_request", _fake_scheduler(run)))
        for name, factory in (
                ("account_setup", lambda: FakeAccountSetup(run)),
                ("backups", lambda: FakeBackups(run)),
                ("server_game", lambda: FakeGateway(run, "server_game")),
                ("server_game_state", lambda: FakeGateway(run, "server_game_state"))):
            stack.enter_context(mock.patch.object(CloudServices, name, _provider(run, name, factory)))
        static_root = _static_root(tmp) if root else None
        handler_class = api_server.handler_for(settings, static_root=static_root, identity_service=FakeIdentity(run))
        unfaked = sorted(name for name in vars(handler_class) if name.endswith("_route") and name not in ROUTE_METHODS)
        if unfaked:
            raise AssertionError("sub-dispatchers without a recording fake: %s" % unfaked)
        handler = handler_class.__new__(handler_class)
        headers, raw_body = BODIES[body_name]
        headers = dict(headers)
        if cookie != "-":
            headers["Cookie"] = "__session=synthetic-" + cookie
        if AUTHS[auth] is not None:
            headers["Authorization"] = AUTHS[auth]
        handler.command = method
        handler.path = path
        handler.headers = headers
        handler.rfile = io.BytesIO(raw_body)
        handler.wfile = io.BytesIO()
        handler.request_version = "HTTP/1.1"
        handler.requestline = method + " (synthetic)"
        handler.client_address = ("127.0.0.1", 0)
        handler.date_time_string = lambda timestamp=None: "SYNTHETIC-DATE"
        for name in ROUTE_METHODS:
            setattr(handler, name, _route_fake(run, name))
        real_identity_error = handler.identity_error

        def identity_error(error):
            run.calls.append("identity_error(%s:%s:%s)" % (
                type(error).__name__, getattr(error, "status", "-"), getattr(error, "code", "-")))
            return real_identity_error(error)
        handler.identity_error = identity_error
        exception = None
        try:
            returned = handler.dispatch()
            if returned is not None:
                run.calls.append("returned %r" % (returned,))
        except Exception as error:  # an exception that leaves dispatch is part of the contract
            exception = "%s: %s" % (type(error).__name__, error)
        lines, body = _parse_response(handler.wfile.getvalue())
    return run.calls, lines, body, exception


# ---------------------------------------------------------------- outcome tables
class Tables:
    def __init__(self, heads=None, bodies=None, outcomes=None, calls=None):
        self.heads = list(heads or [])
        self.bodies = list(bodies or [])
        self.outcomes = list(outcomes or [])
        self.calls = list(calls or [])
        self._index = {}
        for name in ("heads", "bodies", "outcomes", "calls"):
            for position, value in enumerate(getattr(self, name)):
                self._index[(name, json.dumps(value, ensure_ascii=False, sort_keys=True))] = position

    def ref(self, name, value):
        token = (name, json.dumps(value, ensure_ascii=False, sort_keys=True))
        if token not in self._index:
            getattr(self, name).append(value)
            self._index[token] = len(getattr(self, name)) - 1
        return self._index[token]

    def find(self, name, value):
        return self._index.get((name, json.dumps(value, ensure_ascii=False, sort_keys=True)))


def body_record(body):
    if len(body) <= 240:
        return {"text": body.decode("utf-8", "replace")}
    return {"len": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def outcome_record(result, tables, add=True):
    calls, lines, body, exception = result
    lookup = tables.ref if add else tables.find
    head = lookup("heads", lines)
    body_ref = lookup("bodies", body_record(body))
    call_refs = [lookup("calls", entry) for entry in calls]
    if head is None or body_ref is None or None in call_refs:
        return None
    value = [call_refs, head, body_ref]
    if exception:
        value.append(exception)
    return lookup("outcomes", value)


def describe(result):
    calls, lines, body, exception = result
    return {"calls": calls, "head": lines, "body": body_record(body), "exception": exception}


def route_calls(calls):
    """The sub-dispatcher entries of a call log, as (name, occurrence) keys."""
    names = set(ROUTE_METHODS) | set(MODULE_DISPATCHERS)
    keys, counts = [], {}
    for entry in calls:
        name = entry.split("(", 1)[0]
        if name in names:
            keys.append("%s#%d" % (name, counts.get(name, 0)))
            counts[name] = counts.get(name, 0) + 1
    return keys


def build_variants(keys, base_outcomes, tables):
    """For each distinct order of sub-dispatcher questions: True at each position, and the last one raising."""
    seen, variants = set(), []
    for index, key in enumerate(keys):
        order = tuple(route_calls([tables.calls[ref] for ref in tables.outcomes[base_outcomes[index]][0]]))
        if not order or order in seen:
            continue
        seen.add(order)
        for position, name in enumerate(order):
            variants.append([index, {name: "true"}])
        variants.append([index, {order[-1]: "raise"}])
    return variants


def run_length(values):
    """[a, a, a, b] -> [[a, 3], [b, 1]]"""
    runs = []
    for value in values:
        if runs and runs[-1][0] == value:
            runs[-1][1] += 1
        else:
            runs.append([value, 1])
    return runs


def expand(runs):
    return [value for value, count in runs for _ in range(count)]


def record():
    keys = CASES()
    tables = Tables()
    with tempfile.TemporaryDirectory() as tmp:
        base = [outcome_record(run_case(key, tmp=tmp), tables) for key in keys]
        variants = build_variants(keys, base, tables)
        for variant in variants:
            variant.append(outcome_record(run_case(keys[variant[0]], variant[1], tmp=tmp), tables))
    payload = {
        "note": "Recorded from the pre-split Handler.dispatch; see tests/golden_api_dispatch_routes.py.",
        "case_count": len(keys),
        "case_keys_sha256": hashlib.sha256("\n".join(keys).encode("utf-8")).hexdigest(),
        "paths": list(PATHS),
        "heads": tables.heads,
        "bodies": tables.bodies,
        "calls": tables.calls,
        "outcomes": tables.outcomes,
        "cases": run_length(base),
        "variants": variants,
    }
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return payload
