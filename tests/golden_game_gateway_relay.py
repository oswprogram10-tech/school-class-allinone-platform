"""Synthetic routes and a replay harness for the game gateway relay golden (plan 4-5, step b7).

tests/fixtures/game_gateway_relay_golden_4_5.json was recorded from
``서버.game_gateway.relay(handler, runtime, authorize)`` BEFORE that function was
split into smaller module functions, and is replayed afterwards. Each case builds a
synthetic registry (static modules in a temporary directory, process modules with
fake processes), a recording runtime and recording handlers, then sends a list of
requests. For every request it records, in order:

* every call relay makes into the module helpers it uses (resolve_route,
  static_asset_headers, check_transport_allowed, is_teacher_only_path,
  validate_upstream_port, static_capability, mimetypes.guess_type), into the
  runtime (registry lookups, lifecycle lock enter/exit, ticket, protocol,
  public_origin, client_context, note_student), into ``authorize`` and
  ``game_access.actor``, into the relay slot semaphore (acquire/release) and into
  the handler (same_origin, local_teacher, set_session, json_response,
  send_response, send_header, end_headers, rfile/wfile reads, writes and flushes);
* the fake upstream HTTP connection: constructor, request line, every header sent
  upstream in order, the body (length + sha256), getresponse, response reads and
  close; the fake WebSocket sockets and select();
* the return value or the exception that left relay, the final status, the body
  written (length, sha256 and a short prefix), close_connection,
  _game_response_started and whether handler.headers was restored.

Nothing real is opened: http.client, select, ssl, time, secrets and mimetypes are
replaced inside ``서버.game_gateway`` only, and RELAY_SLOTS / STATIC_CAPABILITIES are
replaced or cleared for each case. The clock and capability tokens are fixed.
Session cookies set by the handler are masked (their signature depends on a
per-process secret). Synthetic data only; no network, sockets, processes, keys or
student records.

The fixture interns every recorded line once in ``strings``; each request's
outcome is a list of indexes into it.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_game_gateway_relay import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import hashlib
import http.client as real_http_client
import io
import json
import mimetypes as real_mimetypes
import os
import re
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from test_classroom_server import Handler
from 서버 import game_access, game_gateway as gw
from 서버.game_runtime import RuntimeErrorResponse

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "game_gateway_relay_golden_4_5.json"
FIXED_TIME = 1796200000.0
LOG = []
STATE = {"tmp": None, "quiet": 0}


# ---------------------------------------------------------------- summaries
def sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


def scrub(text):
    tmp = STATE["tmp"]
    if tmp:
        text = text.replace(tmp, "<MOD>")
    return re.sub(r"classroom_(teacher|student)=[0-9a-z]+\.\d+\.[0-9a-f]+", r"classroom_\1=<session>", text)


def summ(value):
    if isinstance(value, RecHandler):
        return "H"
    if isinstance(value, SimpleNamespace) and getattr(value, "_kind", None) == "runtime":
        return "RT"
    if isinstance(value, SimpleNamespace) and getattr(value, "_kind", None) == "desc":
        return "desc:" + value.key
    if isinstance(value, (bytes, bytearray)):
        return "bytes[%d:%s]" % (len(value), sha(bytes(value)))
    if isinstance(value, (str, Path)):
        return scrub(str(value))
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, (list, tuple)):
        return [summ(item) for item in value]
    if isinstance(value, dict):
        return {str(k): summ(v) for k, v in value.items()}
    return type(value).__name__


def text(value):
    return json.dumps(summ(value), ensure_ascii=False, separators=(",", ":"))


def log(*parts):
    if not STATE["quiet"]:
        if len(LOG) > 3000:  # a changed loop must fail the replay, not hang it
            raise RuntimeError("runaway relay loop")
        LOG.append(" ".join(scrub(p) if isinstance(p, str) else text(p) for p in parts))


def error_text(error):
    return "%s(%s) %s" % (type(error).__name__, getattr(error, "status", ""), scrub(str(error)))


def spy(name, real):
    def wrapper(*args, **kwargs):
        index = len(LOG)
        log(name, list(args) + (["%s=%s" % (k, text(v)) for k, v in kwargs.items()]))
        try:
            result = real(*args, **kwargs)
        except Exception as error:
            if not STATE["quiet"]:
                LOG[index] += " !! " + error_text(error)
            raise
        if not STATE["quiet"]:
            LOG[index] += " -> " + text(result)
        return result
    return wrapper


# ---------------------------------------------------------------- handler
class RecWriter(io.BytesIO):
    def write(self, data):
        log("wfile.write", bytes(data))
        return super().write(data)

    def flush(self):
        log("wfile.flush")


class RecReader(io.BytesIO):
    def read(self, size=-1):
        data = super().read(size)
        log("rfile.read", size, len(data))
        return data


class RecHandler(Handler):
    def same_origin(self):
        result = super().same_origin()
        log("H.same_origin ->", result)
        return result

    def local_teacher(self):
        STATE["quiet"] += 1
        try:
            result = super().local_teacher()
        finally:
            STATE["quiet"] -= 1
        log("H.local_teacher ->", result)
        return result

    def set_session(self, role):
        log("H.set_session", role)
        return super().set_session(role)

    def json_response(self, status, data, headers=()):
        log("H.json_response", status, data)
        STATE["quiet"] += 1
        try:
            return super().json_response(status, data, headers)
        finally:
            STATE["quiet"] -= 1

    def send_response(self, status, *args):
        log("H.send_response", status)
        return super().send_response(status, *args)

    def send_header(self, name, value):
        log("H.send_header", name + ": " + str(value))
        self.sent_headers.append((name, value))
        return super().send_header(name, value)

    def end_headers(self):
        log("H.end_headers")
        return super().end_headers()


# ---------------------------------------------------------------- fakes
class FakeSlots:
    def __init__(self, free=True):
        self.free = free

    def acquire(self, blocking=True):
        log("SLOTS.acquire", blocking, "->", self.free)
        return self.free

    def release(self):
        log("SLOTS.release")


class RecLock:
    def __init__(self, key):
        self.key = key

    def __enter__(self):
        log("lock.enter", self.key)

    def __exit__(self, kind, error, tb):
        log("lock.exit", self.key, kind.__name__ if kind else None)
        return False


class FakeProc:
    def __init__(self, polls):
        self.polls = list(polls)

    def poll(self):
        value = self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]
        log("proc.poll ->", value)
        return value


class FakeRegistry:
    def __init__(self, descs, leases=None):
        self.descs = descs
        if leases is not None:
            self.port_pool = SimpleNamespace(leases=leases)

    def get(self, key):
        log("registry.get", key)
        return self.descs.get(key)

    def __contains__(self, key):
        log("registry.contains", key)
        return key in self.descs


class FakeSock:
    def __init__(self, name, recvs=(), pending=()):
        self.name, self.recvs, self.pendings = name, list(recvs), list(pending)

    def settimeout(self, value):
        log(self.name + ".settimeout", value)

    def recv(self, size):
        data = self.recvs.pop(0).encode() if self.recvs else b""
        log(self.name + ".recv", size, data)
        return data

    def sendall(self, data):
        log(self.name + ".sendall", data)

    def pending(self):
        value = self.pendings.pop(0) if self.pendings else 0
        log(self.name + ".pending ->", value)
        return value


class FakeTLSSock(FakeSock):
    pass


class FakeResponse:
    def __init__(self, spec, sockets):
        self.status = spec.get("status", 200)
        self.headers = [tuple(item) for item in spec.get("headers", [])]
        body = spec.get("body", "")
        if isinstance(body, dict):  # {"repeat": text, "times": n}
            body = body["repeat"] * body["times"]
        self.chunks = [c.encode() for c in spec.get("chunks", [])] or [body.encode()]
        self.buffer = b"".join(self.chunks)
        self.fp = SimpleNamespace(raw=SimpleNamespace(_sock=sockets.get("fp")))

    def getheaders(self):
        log("resp.getheaders")
        return list(self.headers)

    def getheader(self, name, default=None):
        value = next((v for k, v in self.headers if k.lower() == name.lower()), default)
        log("resp.getheader", name, "->", value)
        return value

    def read(self, size=None):
        data = self.buffer if size is None else self.buffer[:size]
        self.buffer = self.buffer[len(data):]
        log("resp.read", size, len(data))
        return data

    def read1(self, size):
        data = self.chunks.pop(0)[:size] if self.chunks else b""
        log("resp.read1", size, data)
        return data


def make_connection_class(name, spec_box):
    class FakeConnection:
        def __init__(self, host, port, timeout=None, **kwargs):
            log("upstream." + name, host, port, timeout, sorted(kwargs.items()))
            self.spec = spec_box["upstream"]
            self.sockets = spec_box["sockets"]
            self.sock = self.sockets.get("conn")

        def request(self, method, path, body=None, headers=None):
            log("upstream.request", method, path, body)
            for key, value in (headers or {}).items():
                log("upstream.header", key + ": " + str(value))
            if self.spec.get("raise") == "request":
                raise ConnectionRefusedError("synthetic refused")

        def getresponse(self):
            log("upstream.getresponse")
            if self.spec.get("raise") == "getresponse":
                raise real_http_client.RemoteDisconnected("synthetic disconnect")
            return FakeResponse(self.spec, self.sockets)

        def close(self):
            log("upstream.close")
    FakeConnection.__name__ = name
    return FakeConnection


# ---------------------------------------------------------------- world
STATIC_FILES = {
    "index.html": '<html><head><title>t</title></head><body><script src="./app.js"></script>'
                  '<img src="img/a.png"><a href="https://example.invalid/x">x</a>'
                  "<link href='/style.css'><img src=\"data:x\"><a href=\"#top\">t</a></body></html>",
    "main.html": "<html><head></head><body><script src='app.js'></script></body></html>",
    "nohead.html": "<html><body>no head</body></html>",
    "teacher.html": "<html><head></head><body>teacher</body></html>",
    "app.js": "console.log('synthetic');",
    "style.css": "body{}",
    "data.json": '{"a":1}',
    "img/a.png": "PNGSYNTH",
    "sub/index.html": "<html><head></head><body>sub</body></html>",
    "notes.txt": "plain",
    ".secret.js": "hidden",
    "package.json": "{}",
    "node_modules/x.js": "x",
}


def build_module_dir(root):
    mod = root / "stat"
    for name, body in STATIC_FILES.items():
        target = mod / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    try:
        os.symlink(mod / "app.js", mod / "link.js")
        os.symlink(mod, root / "statlink")
    except (OSError, NotImplementedError, AttributeError):
        # This machine may not create symbolic links (for example Windows without
        # developer mode). The test skips the cases that need them instead of failing.
        pass
    return mod


def symlinks_available():
    """Whether this machine lets a test create symbolic links."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            os.symlink(Path(tmp) / "target", Path(tmp) / "link")
        except (OSError, NotImplementedError, AttributeError):
            return False
    return True


def needs_symlinks(case_args):
    """Whether a case requests one of the symbolic links build_module_dir creates."""
    text = json.dumps(case_args, ensure_ascii=False)
    return "link.js" in text or "statlink" in text


def desc(key, runtime_type="process", **extra):
    values = dict(key=key, runtime_type=runtime_type, transports=[], permissions={}, entry_file=None,
                  module_dir=None, storage={}, teacher=None, studio=None, port=None)
    values.update(extra)
    return SimpleNamespace(_kind="desc", **values)


def build_registry(root, mod, leases):
    return FakeRegistry({
        "stat": desc("stat", "static", module_dir=str(mod)),
        "stat2": desc("stat2", "static", module_dir=str(mod), transports=["http", "websocket", "sse"],
                      permissions={"allowed_roles": ["teacher"]}, entry_file="main.html",
                      storage={"persists_data": True}, teacher="/play/stat2/console"),
        "statgone": desc("statgone", "static", module_dir=str(root / "missing")),
        "statnone": desc("statnone", "static", module_dir=""),
        "statlink": desc("statlink", "static", module_dir=str(root / "statlink")),
        "proc": desc("proc", transports=["http", "sse", "websocket"], teacher="/play/proc/admin",
                     studio="/studio-x/", port=8200),
        "procteach": desc("procteach", permissions={"allowed_roles": ["teacher"]}, port=8210),
        "prochttp": desc("prochttp", transports=["http"], port=8220),
        "procport": desc("procport", port=9100),
        "proclease": desc("proclease", port=8230),
        "procnone": desc("procnone", port=None),
        "edu-runner-3d": desc("edu-runner-3d", port=8300),
        "eduworld-3d": desc("eduworld-3d", port=8400),
    }, leases)


DEFAULT_STATES = {
    "proc": {"scope": {"class_id": "c-1", "teacher_id": "tea-1"}, "instance": "inst-p",
             "instance_token": "synthetic-instance-token"},
    "eduworld-3d": {"scope": {"class_id": "c-1", "teacher_id": "tea-1"}, "instance": "inst-ew",
                    "instance_token": "synthetic-world-token"},
    "stat2": {"scope": {"class_id": "c-1", "teacher_id": "tea-1"}},
}


def build_runtime(registry, opts):
    keys = list(registry.descs) + ["alley8", "donut", "pico"] if registry is not None else ["alley8", "donut", "pico"]
    states = {}
    for key in keys:
        state = {"proc": FakeProc([None]), "instance": None, "scope": None}
        state.update(json.loads(json.dumps(DEFAULT_STATES.get(key, {}))))
        state.update(json.loads(json.dumps(opts.get("states", {}).get(key, {}))))
        polls = state.pop("polls", None)
        if state.get("proc") == "stopped":
            state["proc"] = None
        elif polls is not None:
            state["proc"] = FakeProc(polls)
        states[key] = state
    runtime = SimpleNamespace(_kind="runtime", states=states,
                              locks={k: RecLock(k) for k in keys if k not in opts.get("no_lock", [])})
    if registry is not None:
        runtime.registry = registry

    def ticket(key, role, method, path):
        log("RT.ticket", key, role, method, path)
        return "ticket(%s,%s,%s,%s)" % (key, role, method, path)
    runtime.ticket = ticket
    protocol = opts.get("protocol", "http")

    def proto():
        log("RT.protocol ->", protocol)
        return protocol
    runtime.protocol = proto
    if not opts.get("no_upstream_protocol"):
        def upstream_protocol(key):
            log("RT.upstream_protocol", key, "->", protocol)
            return protocol
        runtime.upstream_protocol = upstream_protocol

    def client_context():
        log("RT.client_context")
        return "synthetic-context"
    runtime.client_context = client_context
    if not opts.get("no_public_origin"):
        def public_origin():
            log("RT.public_origin")
            return "http://localhost:8000"
        runtime.public_origin = public_origin
    if not opts.get("no_note"):
        def note_student(key, delta=0):
            log("RT.note_student", key, delta)
        runtime.note_student = note_student
    return runtime


IDENTITIES = {
    "none": None,
    "student": "student",
    "teacher": "teacher",
    "foreign": "foreign",
}
ACTORS = {
    "student": {"id": "stu-1", "role": "student", "display_name": "합성 학생"},
    "teacher": {"id": "tea-1", "role": "teacher", "name": "합성 교사"},
}


def make_authorize(results):
    results = list(results)

    def authorize(key):
        handler = STATE["handler"]
        cookie = handler.headers.get("Cookie") if hasattr(handler.headers, "get") else None
        value = results.pop(0) if len(results) > 1 else results[0]
        log("authorize", key, "cookie=" + scrub(str(cookie)), "->", value)
        if value == "none":
            raise RuntimeErrorResponse("생각쑥쑥에 로그인한 담당 학급만 접근할 수 있습니다.", 403)
        if value == "foreign":
            raise RuntimeErrorResponse("연결한 학급이 비활성 상태입니다.", 403)
        if value == "boom":
            raise RuntimeError("synthetic authorize failure")
        return value
    return authorize


def default_upstream(path):
    clean = path.split("?", 1)[0]
    if clean.endswith("/") or clean.endswith(".html"):
        return {"status": 200, "headers": [["Content-Type", "text/html; charset=utf-8"],
                                           ["Content-Length", "39"], ["Connection", "keep-alive"],
                                           ["X-Game", "1"]],
                "body": "<html><head></head><body>up</body></html>"}
    return {"status": 200, "headers": [["Content-Type", "application/json"], ["Content-Length", "11"],
                                       ["Set-Cookie", "up=1"], ["Access-Control-Allow-Origin", "*"]],
            "body": '{"ok":true}'}


# ---------------------------------------------------------------- running
def capture(function):
    try:
        return "return " + text(function())
    except Exception as error:  # recorded, so a changed failure mode is caught too
        return "raise " + error_text(error)


def run_step(runtime, step):
    who = step.get("who", "teacher")
    handler = RecHandler(step["path"], None, None, step.get("method", "GET"), step.get("peer", "127.0.0.1"),
                         None, step.get("body", "").encode())
    handler.sent_headers = []
    handler.headers = {"Host": step.get("host", "localhost:8000")}
    if who in ("student", "teacher", "foreign"):
        handler.headers["Cookie"] = "classroom_%s=synthetic-%s" % ("teacher" if who == "foreign" else who, who)
    if step.get("body"):
        handler.headers["Content-Length"] = str(len(step["body"].encode()))
    handler.headers.update(step.get("headers", {}))
    handler.rfile = RecReader(step.get("body", "").encode())
    handler.wfile = RecWriter()
    sockets = {}
    ws = step.get("ws")
    if ws:
        sock_class = FakeTLSSock if ws.get("tls") else FakeSock
        client = FakeSock("client", ws.get("client", []))
        upstream = sock_class("upstream", ws.get("upstream", []), ws.get("pending", []))
        handler.connection = client
        sockets["fp" if ws.get("via_fp") else "conn"] = upstream
        names = {"client": client, "upstream": upstream}
        selects = [list(item) for item in ws.get("select", [])]

        def fake_select(read, write, error, timeout):
            ready = selects.pop(0) if selects else []
            log("select", [s.name for s in read], timeout, "->", ready)
            return [names[n] for n in ready], [], []
        STATE["select"] = fake_select
    STATE["handler"] = handler
    STATE["box"]["upstream"] = step.get("upstream") or default_upstream(step["path"])
    STATE["box"]["sockets"] = sockets
    gw.RELAY_SLOTS = FakeSlots(step.get("slots", True))
    authorize = make_authorize(step.get("authorize", [IDENTITIES.get(who, who)]))
    actor_value = step.get("actor", ACTORS.get(who))

    def fake_actor(h):
        log("actor ->", actor_value)
        return actor_value
    original_headers = handler.headers
    del LOG[:]
    with mock.patch.object(game_access, "actor", fake_actor):
        outcome = capture(lambda: gw.relay(handler, runtime, authorize))
    body = handler.wfile.getvalue()
    lines = list(LOG) + [
        outcome,
        "status " + text(handler.status),
        "body len=%d sha=%s head=%s" % (len(body), sha(body), scrub(body[:90].decode("utf-8", "replace"))),
        "close_connection %s started %s headers_restored %s" % (
            getattr(handler, "close_connection", None), getattr(handler, "_game_response_started", None),
            handler.headers is original_headers),
    ]
    return lines


def run_case(case_args):
    real_mime = real_mimetypes.MimeTypes(filenames=())
    # The built-in table answers differently for ".js" across Python versions
    # ("application/javascript" up to 3.11, "text/javascript" from 3.12), and
    # the fixture was recorded with the newer answer. Pin it so the recorded
    # values do not depend on the interpreter running the test.
    real_mime.add_type("text/javascript", ".js")
    counter = {"token": 0, "mono": 5000.0}

    def token_urlsafe(size):
        counter["token"] += 1
        value = "cap%04d" % counter["token"]
        log("secrets.token_urlsafe", size, "->", value)
        return value

    def monotonic():
        counter["mono"] += 1.5
        return counter["mono"]

    box = {}
    STATE["box"] = box
    fake_http = SimpleNamespace(client=SimpleNamespace(
        HTTPConnection=make_connection_class("HTTPConnection", box),
        HTTPSConnection=make_connection_class("HTTPSConnection", box),
        HTTPException=real_http_client.HTTPException))
    patches = [
        mock.patch.object(gw, "http", fake_http),
        mock.patch.object(gw, "time", SimpleNamespace(monotonic=monotonic, time=lambda: FIXED_TIME)),
        mock.patch.object(gw, "secrets", SimpleNamespace(token_urlsafe=token_urlsafe)),
        mock.patch.object(gw, "mimetypes", SimpleNamespace(guess_type=spy("mimetypes.guess_type", real_mime.guess_type))),
        mock.patch.object(gw, "select", SimpleNamespace(select=lambda *a: STATE["select"](*a))),
        mock.patch.object(gw, "ssl", SimpleNamespace(SSLSocket=FakeTLSSock)),
        mock.patch.object(gw, "RELAY_SLOTS", FakeSlots()),
        mock.patch.dict(gw.STATIC_CAPABILITIES, clear=True),
    ]
    for name in ("resolve_route", "static_asset_headers", "check_transport_allowed", "is_teacher_only_path",
                 "validate_upstream_port", "static_capability"):
        patches.append(mock.patch.object(gw, name, spy(name, getattr(gw, name))))
    opts = case_args.get("runtime", {})
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        STATE["tmp"] = str(root)
        try:
            mod = build_module_dir(root)
            registry = None if opts.get("no_registry") else build_registry(root, mod, opts.get("leases"))
            runtime = build_runtime(registry, opts)
            for patch in patches:
                patch.start()
            try:
                for step in case_args["steps"]:
                    results.append(run_step(runtime, step))
            finally:
                for patch in reversed(patches):
                    patch.stop()
        finally:
            STATE["tmp"] = None
            del LOG[:]
    return results


def record():
    strings, index = [], {}
    cases = []
    for case in CASES():
        expected = []
        for lines in run_case(case["args"]):
            ids = []
            for line in lines:
                if line not in index:
                    index[line] = len(strings)
                    strings.append(line)
                ids.append(index[line])
            expected.append(ids)
        cases.append({"name": case["name"], "args": case["args"], "expected": expected})
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps({"strings": strings, "cases": cases}, ensure_ascii=False,
                                  separators=(",", ":")) + "\n", encoding="utf-8")


def load_fixture():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    strings = data["strings"]
    return [{"name": c["name"], "args": c["args"],
             "expected": [[strings[i] for i in ids] for ids in c["expected"]]} for c in data["cases"]]


# ---------------------------------------------------------------- cases
MATRIX_PATHS = [
    "/", "/playground", "/play", "/play/", "/play/stat", "/PLAY/stat/index.html", "/play/stat/index.html/",
    "/play/nope/index.html", "/play/a:b/x", "/play/x/../etc",
    "/play/stat/index.html", "/play/stat/", "/play/stat/app.js", "/play/stat/teacher.html",
    "/play/stat2/", "/play/stat2/console",
    "/play/proc/index.html", "/play/proc/admin/x", "/play/proc/api?x=1", "/play/proc/studio-x/a",
    "/play/alley8/student/", "/play/donut/teacher.html", "/play/edu-runner-3d/", "/play/eduworld-3d/",
]
METHODS = ["GET", "HEAD", "POST", "PUT"]
WHO = ["none", "student", "teacher", "foreign"]


def CASES():
    cases = []

    def add(name, steps, **runtime):
        cases.append({"name": name, "args": {"runtime": runtime, "steps": steps}})

    # 1. The address table: every route shape x method x identity.
    for path in MATRIX_PATHS:
        add("matrix " + path, [{"path": path, "method": m, "who": w, "body": "x=1" if m in ("POST", "PUT") else ""}
                               for m in METHODS for w in WHO])

    # 2. Static modules.
    st = "/play/stat/"
    add("static files", [
        {"path": st + p, "who": "student"} for p in (
            "sub/", "sub", "style.css", "data.json", "img/a.png", "nohead.html", "missing.js", "notes.txt",
            ".secret.js", "package.json", "node_modules/x.js", "link.js", "%2e%2e/x.js")
    ] + [{"path": "/play/stat2/", "who": "student"}, {"path": "/play/stat2/main.html", "method": "HEAD"},
         {"path": "/play/statgone/index.html"}, {"path": "/play/statnone/index.html"},
         {"path": "/play/statlink/index.html"}])
    add("static transports", [
        {"path": st, "headers": {"Upgrade": "websocket"}},
        {"path": st, "headers": {"Accept": "text/event-stream"}},
        {"path": "/play/stat2/", "headers": {"Upgrade": "WebSocket", "Accept": "Text/Event-Stream"}},
    ])
    add("static teacher session", [
        {"path": st, "who": "teacher"},
        {"path": st, "who": "teacher", "peer": "10.0.0.5"},
        {"path": st, "who": "teacher", "host": "classroom.example:8000"},
        {"path": "/play/stat2/", "who": "teacher"},
        {"path": st, "who": "teacher", "headers": {"Origin": "http://localhost:8000"}},
        {"path": st, "who": "teacher", "headers": {"Origin": "https://evil.example"}},
        {"path": st, "who": "teacher", "headers": {"Origin": "null"}},
    ])
    add("static no public origin", [{"path": st, "who": "student"}], no_public_origin=True)
    add("static capability assets", [
        {"path": st + "index.html", "who": "teacher"},
        {"path": st + "__assets/cap0001/app.js", "who": "none", "authorize": ["teacher"], "headers": {"Origin": "null"}},
        {"path": st + "__assets/cap0001/app.js", "who": "none", "method": "HEAD", "authorize": ["teacher"],
         "headers": {"Origin": "null"}},
        {"path": st + "__assets/cap0001/app.js", "who": "none", "method": "POST", "headers": {"Origin": "null"}},
        {"path": st + "__assets/cap0001/app.js", "who": "none", "authorize": ["none"], "headers": {"Origin": "null"}},
        {"path": st + "__assets/cap0001/sub/", "who": "student", "authorize": ["student"]},
        {"path": st + "__assets/cap0001/teacher.html", "who": "student", "authorize": ["student"]},
        {"path": st + "__assets/cap9999/app.js", "who": "none", "headers": {"Origin": "null"}},
        {"path": st + "__assets/cap0001", "who": "none", "headers": {"Origin": "null"}},
        {"path": st + "__assets/cap0001/app.js", "who": "none", "authorize": ["boom"], "headers": {"Origin": "null"}},
    ])
    add("static authorize failure", [{"path": st, "authorize": ["boom"]}])
    add("static slots full", [{"path": st, "slots": False}])

    # 3. Process modules.
    pr = "/play/proc/"
    add("process checks", [
        {"path": pr + "x", "headers": {"Origin": "https://evil.example"}},
        {"path": pr + "x", "headers": {"Origin": "http://localhost:8000"}, "who": "student"},
        {"path": "/play/procteach/x", "who": "student"},
        {"path": "/play/procteach/x", "who": "teacher"},
        {"path": "/play/procport/x"},
        {"path": "/play/proclease/x"},
        {"path": "/play/procnone/x"},
        {"path": "/play/alley8/teacher/", "who": "student"},
        {"path": "/play/pico/dashboard", "who": "teacher"},
        {"path": pr + "x", "slots": False},
        {"path": pr + "x", "authorize": ["boom"]},
    ], leases={"proclease": 8231})
    add("process stopped", [
        {"path": pr + "x"}, {"path": "/play/prochttp/x", "who": "student"},
    ], states={"proc": {"proc": "stopped"}, "prochttp": {"polls": [1]}})
    add("process missing lock", [{"path": "/play/pico/student.html"}], no_lock=["pico"])
    add("process bodies and sizes", [
        {"path": pr + "api", "method": "POST", "body": '{"a":1}', "headers": {"Content-Type": "application/json",
                                                                            "X-Classroom-Role": "teacher",
                                                                            "X-Forwarded-For": "1.2.3.4",
                                                                            "Accept-Language": "ko"}},
        {"path": pr + "api", "method": "POST", "headers": {"Content-Length": str(1024 * 1024 + 1)}},
        {"path": pr + "api", "method": "POST", "headers": {"Content-Length": "-1"}},
        {"path": pr + "api", "method": "POST", "headers": {"Transfer-Encoding": "chunked"}},
        {"path": pr + "api", "method": "POST", "headers": {"Content-Length": "abc"}},
        {"path": pr + "api", "method": "DELETE"},
        {"path": pr + "api", "method": "OPTIONS"},
        # Size and method both wrong: which check answers first is part of the contract.
        {"path": pr + "api", "method": "PUT", "headers": {"Transfer-Encoding": "chunked"}},
        {"path": pr + "api", "method": "DELETE", "headers": {"Content-Length": "-1"}},
        {"path": pr + "ws", "method": "PUT", "headers": {"Upgrade": "websocket", "Content-Length": "abc"}},
    ])
    add("process transports", [
        {"path": "/play/prochttp/x", "headers": {"Upgrade": "websocket"}},
        {"path": "/play/prochttp/x", "headers": {"Accept": "text/event-stream"}},
        {"path": "/play/prochttp/x", "upstream": {"status": 200, "headers": [["Content-Type", "text/event-stream"]],
                                                  "chunks": ["data: 1\n\n"]}},
        {"path": pr + "x", "method": "POST", "headers": {"Upgrade": "websocket"}},
    ])
    add("process responses", [
        {"path": pr + "page.html", "upstream": {"status": 200, "headers": [["Content-Type", "text/html"]],
                                                "body": "<html><head></head>x</html>"}},
        {"path": pr + "page.html", "method": "HEAD",
         "upstream": {"status": 200, "headers": [["Content-Type", "text/html"], ["Content-Length", "27"]],
                      "body": "<html><head></head>x</html>"}},
        {"path": pr + "big.html", "upstream": {"status": 200, "headers": [["Content-Type", "text/html"]],
                                               "body": {"repeat": "a", "times": 2 * 1024 * 1024 + 1}}},
        {"path": pr + "file.bin", "upstream": {"status": 206, "headers": [
            ["Content-Type", "application/octet-stream"], ["Transfer-Encoding", "chunked"], ["Upgrade", "h2"],
            ["Keep-Alive", "5"], ["X-Up", "1"]], "chunks": ["abc", "def"]}},
        {"path": pr + "file.bin", "method": "HEAD",
         "upstream": {"status": 200, "headers": [["Content-Type", "application/octet-stream"],
                                                 ["Content-Length", "3"]], "body": "abc"}},
        {"path": pr + "file.bin", "upstream": {"status": 404, "headers": [], "body": ""}},
        {"path": pr + "x", "upstream": {"raise": "request"}},
        {"path": pr + "x", "upstream": {"raise": "getresponse"}},
        {"path": pr + "x", "who": "teacher", "upstream": {"status": 200, "headers": [["Content-Type", "text/plain"]],
                                                          "body": "t"}},
    ])
    add("process teacher session", [
        {"path": "/play/alley8/student/", "who": "teacher"},
        {"path": "/play/alley8/student/", "who": "teacher", "peer": "10.0.0.5"},
    ], states={"alley8": {"scope": None}})
    add("process https", [{"path": pr + "x"}], protocol="https")
    add("process protocol fallback", [{"path": pr + "x", "who": "student"}], no_upstream_protocol=True, no_note=True)
    add("process no registry", [
        {"path": "/play/alley8/student/", "who": "student"},
        {"path": "/play/proc/x"},
    ], no_registry=True)
    add("process scope variants", [
        {"path": pr + "x"}, {"path": "/play/donut/x", "who": "student"},
    ], states={"proc": {"scope": {"teacher_id": "tea-1"}, "instance_token": None},
               "donut": {"scope": "not-a-dict", "instance_token": "t-d"}})

    # 4. Sessions handed to edu-runner-3d and claims for eduworld-3d.
    er = "/play/edu-runner-3d/"
    add("edu-runner cookies", [
        {"path": er + "api", "headers": {"Cookie": "classroom_student=s; tg_edu_session=\"abc def\""},
         "who": "student"},
        {"path": er + "api", "headers": {"Cookie": "classroom_student=s; other=1"}, "who": "student"},
        {"path": er + "api", "who": "student", "upstream": {"status": 200, "headers": [
            ["Content-Type", "text/plain"],
            ["Set-Cookie", "er_session=sess1; Path=/; Max-Age=600; HttpOnly"],
            ["Set-Cookie", "other=1; Path=/"],
            ["Set-Cookie", "er_session=sess2; Path=/"],
            ["X-Up", "1"]], "body": "ok"}},
    ])
    add("edu-runner cookies https", [
        {"path": er + "api", "who": "student", "upstream": {"status": 200, "headers": [
            ["Set-Cookie", "er_session=sess3; Max-Age=60"]], "body": ""}},
    ], protocol="https")
    ew = "/play/eduworld-3d/"
    add("eduworld claims", [
        {"path": ew + "api?q=1", "who": "student"},
        {"path": ew + "api", "who": "teacher", "method": "POST", "body": "{}"},
        {"path": ew + "api", "who": "student", "actor": None},
        {"path": ew + "api", "who": "student", "actor": {"id": 7, "role": "teacher"}},
        {"path": ew + "api", "who": "teacher", "actor": {"id": 8, "role": "teacher"}},
        {"path": ew + "index.html", "who": "student"},
    ])
    add("eduworld without token or scope", [
        {"path": ew + "api", "who": "student"},
    ], states={"eduworld-3d": {"instance_token": None}})
    add("eduworld without scope", [
        {"path": ew + "api", "who": "student"},
    ], states={"eduworld-3d": {"scope": None}})

    # 5. Streams: SSE and WebSocket.
    add("sse", [
        {"path": pr + "events", "who": "student", "headers": {"Accept": "text/event-stream"},
         "upstream": {"status": 200, "headers": [["Content-Type", "text/event-stream"]],
                      "chunks": ["data: 1\n\n", "data: 2\n\n"]}},
        {"path": pr + "events", "who": "teacher",
         "upstream": {"status": 200, "headers": [["Content-Type", "text/event-stream"]], "chunks": ["data: t\n\n"]}},
        {"path": pr + "events", "who": "student", "authorize": ["student", "student", "none"],
         "upstream": {"status": 200, "headers": [["Content-Type", "text/event-stream"]],
                      "chunks": ["data: 1\n\n", "data: 2\n\n"]}},
        {"path": pr + "events", "who": "student", "authorize": ["student", "student", "teacher"],
         "upstream": {"status": 200, "headers": [["Content-Type", "text/event-stream"]],
                      "chunks": ["data: 1\n\n", "data: 2\n\n"]}},
    ])
    add("sse until stopped", [
        {"path": pr + "events", "who": "student",
         "upstream": {"status": 200, "headers": [["Content-Type", "text/event-stream"]],
                      "chunks": ["data: 1\n\n", "data: 2\n\n"]}},
    ], states={"proc": {"polls": [None, None, 0]}})
    ws_headers = {"Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Key": "c3ludGhldGlj"}
    ws_up = {"status": 101, "headers": [["Upgrade", "websocket"], ["Connection", "Upgrade"],
                                        ["Sec-WebSocket-Accept", "synthetic"], ["Sec-WebSocket-Protocol", "game"],
                                        ["X-Other", "dropped"]]}
    add("websocket", [
        {"path": pr + "ws", "who": "student", "headers": ws_headers, "upstream": ws_up,
         "ws": {"client": ["hi"], "upstream": ["yo"],
                "select": [["client", "upstream"], [], ["upstream"], ["client"]]}},
        {"path": pr + "ws", "who": "teacher", "headers": ws_headers, "upstream": ws_up,
         "ws": {"upstream": [], "select": [["upstream"]], "via_fp": True}},
        {"path": pr + "ws", "who": "student", "headers": ws_headers, "upstream": ws_up,
         "authorize": ["student", "none"],
         "ws": {"select": [[], [], []]}},
        {"path": pr + "ws", "who": "student", "headers": ws_headers, "upstream": ws_up,
         "authorize": ["student", "teacher"],
         "ws": {"select": [[], [], []]}},
        {"path": pr + "ws", "who": "student", "headers": ws_headers, "upstream": ws_up,
         "ws": {"tls": True, "upstream": ["tls"], "pending": [1, 0], "select": [[], ["upstream"]]}},
        {"path": pr + "ws", "who": "student", "headers": ws_headers,
         "upstream": {"status": 403, "headers": [["Content-Type", "text/plain"]], "body": "no"},
         "ws": {}},
    ])
    add("websocket until stopped", [
        {"path": pr + "ws", "who": "student", "headers": ws_headers, "upstream": ws_up,
         "ws": {"select": [[]]}},
    ], states={"proc": {"polls": [None, None, 0]}})
    return cases
