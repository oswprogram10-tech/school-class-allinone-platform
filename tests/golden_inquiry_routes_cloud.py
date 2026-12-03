"""Synthetic route table and a replay harness for the online inquiry route golden (plan 4-5, step b3).

tests/fixtures/inquiry_routes_cloud_golden_4_5.json was recorded from
dispatch_inquiry_route (cloud/inquiry_routes.py) BEFORE that function was split
into smaller module functions, and is replayed afterwards. The function is
called directly with a recording fake request handler, a recording identity
service and a recording inquiry service (all defined here, test side only).

Two kinds of cases:

* the route table: every path the function knows (each ``action`` string it
  compares, plus unknown actions, paths outside ``/api/inquiry/``, a missing
  slash, an extra path segment, a trailing slash and upper case) times
  GET / HEAD / POST / PUT times the caller (no login cookie, student, teacher,
  another class's teacher, admin), each with a complete, valid request;
* scenarios for the remaining branches: every missing-field check, the origin
  check, unreadable bodies, the join login paths, file uploads (JSON + base64,
  raw bytes, size limits, bad Content-Length, bad base64), file download
  headers, services and providers that raise IdentityError or another error,
  and a request handler whose error reply itself fails.

For every case it records, in order, everything the function did: reads of
request headers, cookie and body, calls to the identity provider and its
methods, calls to the inquiry service provider and each service method (with a
summary of the arguments), every reply (status, body, headers, content type),
every ``identity_error`` (error kind, status, code, message), the return value
or an exception that left the function. Equal replies and equal event lists are
stored once and referenced by index to keep the fixture small. Synthetic data
only; no network, server process, real account, key or student record.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_inquiry_routes_cloud import record; record()"

``record()`` is never called while the tests run; the tests only replay.
``coverage()`` (also not used by the tests) lists the lines of the dispatch
functions that no case reaches.
"""
import base64
import hashlib
import json
import sys
from pathlib import Path

from cloud import inquiry_routes as routes_module
from cloud.identity import IdentityError

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "inquiry_routes_cloud_golden_4_5.json"
PUBLIC_ORIGIN = "https://class.example.test"

ACTORS = {
    "none": None,
    "student": {"id": "s_syn_1", "role": "student", "name": "합성 학생"},
    "teacher": {"id": "t_syn_1", "role": "teacher", "name": "합성 교사"},
    "other_teacher": {"id": "t_syn_2", "role": "teacher", "name": "합성 타학급 교사"},
    "admin": {"id": "a_syn_1", "role": "admin"},
}
IDENTITIES = tuple(ACTORS)

# Every action string compared in dispatch_inquiry_route, in source order of first appearance.
GET_ACTIONS = (
    "code-info", "student-activities", "classes", "class-students", "available-resources", "activities",
    "activity", "workspace", "summary", "groups-history", "game-launch", "files", "file-slides",
    "file-download", "jigsaw-personal-summary", "jigsaw-gate", "jigsaw-events",
)
POST_ACTIONS = (
    "join", "file-upload", "file-delete", "activity-create", "activity-update", "activity-status",
    "activity-stage", "activity-clone", "activity-delete", "groups-auto", "groups-manual", "roles-rotate",
    "groups-restore", "notes-sync", "card-add", "reflection-update", "exit-ticket-submit",
    "teacher-note-save", "jigsaw-topics", "jigsaw-assign", "jigsaw-stage", "jigsaw-personal-summary",
    "jigsaw-explain-report", "jigsaw-explain-confirm", "jigsaw-exemption", "jigsaw-final-submit",
)
ACTIONS = tuple(dict.fromkeys(GET_ACTIONS + POST_ACTIONS))
EXTRA_PATHS = (
    "/api/inquiry/unknown-action",
    "/api/inquiry/",
    "/api/inquiry/classes/",
    "/api/inquiry/classes/extra",
    "/api/inquiry/CLASSES",
    "/api/inquiry/Join",
    "/api/inquiry",
    "/api/inquiryx/classes",
    "/API/inquiry/classes",
    "/api/games/classes",
)
PATHS = tuple(f"/api/inquiry/{action}" for action in ACTIONS) + EXTRA_PATHS
METHODS = ("GET", "HEAD", "POST", "PUT")

FULL_QUERY = (
    "code=%20ab12c%20&class_id=c_syn_1&id=act_syn_1&activity_id=act_syn_1&group_id=g_syn_1"
    "&game_id=game_syn_1&file_id=f_syn_1&student_id=s_syn_9&download=1"
    "&filename=%EB%B3%B4%EA%B3%A0%EC%84%9C%20v1.pdf"
)
FULL_PAYLOAD = {
    "code": " ab12c ", "activity_id": "act_syn_1", "group_id": "g_syn_1", "status": "running",
    "stage_index": "2", "group_size": "3", "method": "balanced", "groups": [["s_syn_1", "s_syn_2"]],
    "history_id": "h_syn_1", "note": "합성 메모", "file_id": "f_syn_1", "file_name": "보고서.pdf",
    "base64": base64.b64encode(b"%PDF-1.4 synthetic").decode("ascii"),
}
RAW_BYTES = b"synthetic raw upload bytes"


# ---------------------------------------------------------------- recording fakes
def _sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


class Recorder:
    def __init__(self):
        self.events = []
        self.bodies = None  # set by run_case to an interning callback

    def add(self, text):
        self.events.append(text)


def summarize(value, ctx):
    """A short, stable text for one argument."""
    if value is ctx.get("payload") and value is not None:
        return "PAYLOAD"
    if isinstance(value, dict) and "role" in value and "id" in value:
        return f"actor:{value['id']}"
    if isinstance(value, (bytes, bytearray)):
        return f"bytes:{len(value)}:{_sha(bytes(value))}"
    if isinstance(value, dict):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        return f"dict:{_sha(text.encode('utf-8'))}"
    return repr(value)


class FakeHeaders:
    def __init__(self, values, rec):
        self._values = dict(values)
        self._rec = rec

    def get(self, name, default=None):
        value = self._values.get(name, default)
        self._rec.add(f"header {name}={value!r}")
        return value


class FakeRFile:
    def __init__(self, data, rec):
        self._data = data
        self._rec = rec

    def read(self, size=-1):
        self._rec.add(f"rfile.read({size})")
        return self._data[:size] if size >= 0 else self._data


class FakeRequest:
    """Stands in for the api_server request handler; records every helper the route uses."""

    def __init__(self, rec, method, path, query, headers, cookie, body_payload, raw, client_address,
                 identity_error_raises):
        self.command = method
        self.path = path + ("?" + query if query else "")
        self.headers = FakeHeaders(headers, rec)
        self.rfile = FakeRFile(raw, rec)
        self.client_address = client_address
        self._rec = rec
        self._cookie = cookie
        self._payload = body_payload
        self._identity_error_raises = identity_error_raises

    def cookie_value(self):
        self._rec.add(f"cookie_value -> {self._cookie!r}")
        return self._cookie

    def read_json(self, max_bytes=16 * 1024):
        result = "None" if self._payload is None else "PAYLOAD"
        self._rec.add(f"read_json(max_bytes={max_bytes}) -> {result}")
        return self._payload

    def send_json(self, status, value, headers=()):
        body = json.dumps(value, ensure_ascii=False, sort_keys=True)
        self._rec.add(f"send_json {status} body#{self._rec.bodies(body)} headers={list(map(list, headers))!r}")

    def reply(self, status, body, content_type="application/json; charset=utf-8", headers=()):
        self._rec.add(f"reply {status} {summarize(body, {})} type={content_type!r} "
                      f"headers={list(map(list, headers))!r}")

    def identity_error(self, error):
        self._rec.add(f"identity_error {type(error).__name__} status={getattr(error, 'status', None)!r} "
                      f"code={getattr(error, 'code', None)!r} message={str(error)!r}")
        if self._identity_error_raises:
            raise RuntimeError("synthetic identity_error failure")


class FakeIdentity:
    def __init__(self, rec, ctx, login_result):
        self._rec = rec
        self._ctx = ctx
        self._login = login_result

    def session(self, cookie):
        self._rec.add(f"identity.session({cookie!r})")
        if cookie == "c-boom":
            raise RuntimeError("synthetic session store failure")
        role = cookie.removeprefix("c-") if cookie else ""
        actor = ACTORS.get(role)
        if not actor:
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        return dict(actor)

    def login(self, payload, client_ip):
        self._rec.add(f"identity.login({summarize(payload, self._ctx)}, {client_ip!r})")
        if self._login == "fail":
            raise IdentityError("아이디 또는 비밀번호를 확인해 주세요.", 401, "LOGIN_FAILED")
        return dict(ACTORS[self._login]), {"session": f"sess-{self._login}"}

    def cookie_header(self, session, is_cloud):
        self._rec.add(f"identity.cookie_header({session!r}, {is_cloud!r})")
        return f"__session={session['session']}; Path=/; HttpOnly"


class FakeService:
    """Records each service call; returns a fixed value or raises as the case asks."""

    def __init__(self, rec, ctx, fail):
        self._rec = rec
        self._ctx = ctx
        self._fail = fail or {}

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def call(*args, **kwargs):
            parts = [summarize(arg, self._ctx) for arg in args]
            parts += [f"{key}={summarize(value, self._ctx)}" for key, value in kwargs.items()]
            self._rec.add(f"svc.{name}({', '.join(parts)})")
            failure = self._fail.get(name)
            if failure == "identity":
                raise IdentityError("합성 서비스 거절", 403, "INQUIRY_FORBIDDEN")
            if failure == "other":
                raise KeyError("synthetic service failure")
            if name == "get_group_file":
                return b"%PDF-1.4 synthetic file", "탐구 보고서 (최종).pdf", "application/pdf", "pdf"
            if name in {"list_student_activities", "list_group_files", "list_process_events"}:
                return [{"from": name}]
            if name == "sync_shared_notes" and failure == "conflict":
                return {"from": name, "conflict": True}
            return {"from": name}
        return call


class Settings:
    def __init__(self, mode):
        self.public_origin = PUBLIC_ORIGIN
        self.mode = mode


# ---------------------------------------------------------------- cases
def _request(method, path, identity, **over):
    args = {
        "method": method, "path": path, "query": FULL_QUERY,
        "headers": {"Content-Type": "application/json", "Content-Length": "512"},
        "cookie": f"c-{identity}" if ACTORS[identity] else "",
        "payload": FULL_PAYLOAD, "raw": "", "client": ["203.0.113.7", 50000], "mode": "cloud",
        "login": "student", "fail": {}, "provider_fail": "", "identity_error_raises": False,
    }
    args.update(over)
    return args


def _drop(payload, *keys):
    return {key: value for key, value in payload.items() if key not in keys}


def _drop_query(*keys):
    return "&".join(part for part in FULL_QUERY.split("&") if part.split("=", 1)[0] not in keys)


GET_REQUIRED = {
    "class-students": ("class_id",), "activity": ("id",), "workspace": ("activity_id",),
    "summary": ("activity_id",), "groups-history": ("activity_id",), "game-launch": ("activity_id",),
    "files": ("activity_id",), "file-slides": ("file_id",), "file-download": ("file_id",),
    "jigsaw-personal-summary": ("activity_id",), "jigsaw-gate": ("activity_id", "group_id"),
    "jigsaw-events": ("activity_id",),
}
GET_OPTIONAL = {
    "activities": ("class_id",), "workspace": ("group_id",), "game-launch": ("game_id",),
    "files": ("group_id",), "file-download": ("download",), "jigsaw-personal-summary": ("student_id",),
    "jigsaw-events": ("group_id", "student_id"),
}
POST_REQUIRED = {
    "activity-update": ("activity_id",), "activity-status": ("activity_id", "status"),
    "activity-stage": ("activity_id",), "activity-clone": ("activity_id",), "activity-delete": ("activity_id",),
    "groups-auto": ("activity_id",), "groups-manual": ("activity_id", "groups"),
    "roles-rotate": ("activity_id",), "groups-restore": ("activity_id", "history_id"),
    "notes-sync": ("activity_id", "group_id"), "card-add": ("activity_id", "group_id"),
    "reflection-update": ("activity_id", "group_id"), "exit-ticket-submit": ("activity_id",),
    "teacher-note-save": ("activity_id", "group_id"), "file-delete": ("file_id",),
    "jigsaw-topics": ("activity_id",), "jigsaw-assign": ("activity_id",), "jigsaw-stage": ("activity_id",),
    "jigsaw-personal-summary": ("activity_id",), "jigsaw-explain-report": ("activity_id",),
    "jigsaw-explain-confirm": ("activity_id",), "jigsaw-exemption": ("activity_id",),
    "jigsaw-final-submit": ("activity_id", "group_id"),
}
POST_OPTIONAL = {
    "activity-stage": ("stage_index",), "groups-auto": ("group_size", "method"),
    "roles-rotate": ("group_id",), "teacher-note-save": ("note",),
}


def _scenarios():
    """(name, args) for the branches the route table does not reach."""
    out = []
    add = lambda name, args: out.append((name, args))
    p = lambda action: f"/api/inquiry/{action}"
    upload_json = {"Content-Type": "application/json; charset=utf-8", "Content-Length": "4096"}

    # Missing / empty fields on every GET and POST check (teacher), and optional fields left out.
    for action, keys in GET_REQUIRED.items():
        for key in keys:
            add(f"GET {action} without {key}", _request("GET", p(action), "teacher", query=_drop_query(key)))
            add(f"GET {action} empty {key}", _request("GET", p(action), "teacher", query=_drop_query(key) + f"&{key}="))
    for action, keys in GET_OPTIONAL.items():
        add(f"GET {action} without optional", _request("GET", p(action), "teacher", query=_drop_query(*keys)))
    add("GET file-download download=0", _request("GET", p("file-download"), "student",
                                                  query=_drop_query("download") + "&download=0"))
    for action, keys in POST_REQUIRED.items():
        for key in keys:
            add(f"POST {action} without {key}", _request("POST", p(action), "teacher", payload=_drop(FULL_PAYLOAD, key)))
            add(f"POST {action} empty {key}", _request("POST", p(action), "teacher", payload={**FULL_PAYLOAD, key: ""}))
    for action, keys in POST_OPTIONAL.items():
        add(f"POST {action} without optional", _request("POST", p(action), "teacher", payload=_drop(FULL_PAYLOAD, *keys)))
    add("POST activity-stage bad stage_index", _request("POST", p("activity-stage"), "teacher",
                                                       payload={**FULL_PAYLOAD, "stage_index": "x"}))
    add("POST groups-auto bad group_size", _request("POST", p("groups-auto"), "teacher",
                                                   payload={**FULL_PAYLOAD, "group_size": None}))
    add("POST notes-sync conflict", _request("POST", p("notes-sync"), "student", fail={"sync_shared_notes": "conflict"}))

    # Unreadable bodies.
    for action in ("join", "file-delete", "activity-create", "jigsaw-final-submit", "unknown-action"):
        add(f"POST {action} body unreadable", _request("POST", p(action), "teacher", payload=None))

    # Origin check (both POST branches); GET is not checked.
    for action in ("join", "file-upload", "activity-create", "unknown-action"):
        add(f"POST {action} foreign origin", _request("POST", p(action), "teacher",
                                                      headers={"Origin": "https://evil.example.test"}))
        add(f"POST {action} same origin", _request("POST", p(action), "teacher",
                                                   headers={"Origin": PUBLIC_ORIGIN, "Content-Type": "application/json"}))
        add(f"POST {action} empty origin", _request("POST", p(action), "teacher",
                                                    headers={"Origin": "", "Content-Type": "application/json"}))
    add("GET classes foreign origin", _request("GET", p("classes"), "teacher", headers={"Origin": "https://evil.example.test"}))

    # Join: cookie and login paths.
    for who in IDENTITIES:
        for login in ("student", "teacher", "fail"):
            add(f"POST join cookie={who} login={login}", _request("POST", p("join"), who, login=login,
                                                                  payload={"code": "ab1", "login": " kid ", "password": " pw "}))
    add("POST join session store failure", _request("POST", p("join"), "none", cookie="c-boom"))
    add("POST join login only", _request("POST", p("join"), "none", payload={"code": "x", "login": "kid"}))
    add("POST join password only", _request("POST", p("join"), "none", payload={"code": "x", "password": "pw"}))
    add("POST join no code", _request("POST", p("join"), "none", payload={"login": "kid", "password": "pw"}))
    add("POST join code None", _request("POST", p("join"), "student", payload={"code": None}))
    add("POST join local mode", _request("POST", p("join"), "none", mode="local"))
    add("POST join no client address", _request("POST", p("join"), "none", client=None))
    add("POST join service refuses", _request("POST", p("join"), "student", fail={"join_activity_by_code": "identity"}))
    add("POST join service fails", _request("POST", p("join"), "none", fail={"join_activity_by_code": "other"}))
    add("GET code-info no code", _request("GET", p("code-info"), "none", query=_drop_query("code")))
    add("GET code-info service refuses", _request("GET", p("code-info"), "none", fail={"join_activity_by_code": "identity"}))
    add("GET code-info service fails", _request("GET", p("code-info"), "teacher", fail={"join_activity_by_code": "other"}))

    # File upload: JSON + base64, raw bytes, limits and bad values.
    up = p("file-upload")
    add("POST file-upload json", _request("POST", up, "student", headers=upload_json))
    add("POST file-upload json filename+file_base64", _request(
        "POST", up, "student", headers=upload_json,
        payload={**_drop(FULL_PAYLOAD, "file_name", "base64"), "filename": "a.txt", "file_base64": "aGk="}))
    add("POST file-upload json content_base64", _request(
        "POST", up, "student", headers=upload_json,
        payload={**_drop(FULL_PAYLOAD, "base64"), "content_base64": "aGVsbG8="}))
    for key in ("activity_id", "group_id", "file_name", "base64"):
        add(f"POST file-upload json without {key}", _request("POST", up, "student", headers=upload_json,
                                                            payload=_drop(FULL_PAYLOAD, key)))
    add("POST file-upload json bad base64", _request("POST", up, "student", headers=upload_json,
                                                     payload={**FULL_PAYLOAD, "base64": "abc"}))
    add("POST file-upload json body unreadable", _request("POST", up, "student", headers=upload_json, payload=None))
    add("POST file-upload json service refuses", _request("POST", up, "student", headers=upload_json,
                                                          fail={"upload_group_file": "identity"}))
    add("POST file-upload json at 28MB", _request("POST", up, "student", headers={
        "Content-Type": "application/json", "Content-Length": str(28 * 1024 * 1024)}))
    add("POST file-upload json over 28MB", _request("POST", up, "student", headers={
        "Content-Type": "application/json", "Content-Length": str(28 * 1024 * 1024 + 1)}))
    raw_len = str(len(RAW_BYTES))
    raw_headers = {"Content-Type": "application/octet-stream", "Content-Length": raw_len}
    add("POST file-upload raw", _request("POST", up, "student", headers=raw_headers, raw=RAW_BYTES.decode()))
    add("POST file-upload raw upper-case json type", _request(
        "POST", up, "student", headers={"Content-Type": "Application/JSON", "Content-Length": raw_len},
        raw=RAW_BYTES.decode()))
    add("POST file-upload raw no content type", _request("POST", up, "student", headers={"Content-Length": raw_len},
                                                         raw=RAW_BYTES.decode()))
    add("POST file-upload raw file_name query", _request(
        "POST", up, "student", headers=raw_headers, raw=RAW_BYTES.decode(),
        query=_drop_query("filename") + "&file_name=%ED%8C%8C%EC%9D%BC.txt"))
    for key in ("activity_id", "group_id", "filename"):
        add(f"POST file-upload raw without {key}", _request("POST", up, "student", headers=raw_headers,
                                                           raw=RAW_BYTES.decode(), query=_drop_query(key)))
    for label, length in (("zero", "0"), ("negative", "-5"), ("missing", None), ("not a number", "12abc"),
                          ("at 20MB", str(20 * 1024 * 1024)), ("over 20MB", str(20 * 1024 * 1024 + 1)),
                          ("at 28MB", str(28 * 1024 * 1024)), ("over 28MB", str(28 * 1024 * 1024 + 1))):
        headers = {"Content-Type": "application/octet-stream"}
        if length is not None:
            headers["Content-Length"] = length
        add(f"POST file-upload raw length {label}", _request("POST", up, "student", headers=headers,
                                                            raw=RAW_BYTES.decode()))
    add("POST file-upload raw service fails", _request("POST", up, "student", headers=raw_headers,
                                                       raw=RAW_BYTES.decode(), fail={"upload_group_file": "other"}))
    add("POST file-upload raw no login", _request("POST", up, "none", headers=raw_headers, raw=RAW_BYTES.decode()))

    # Services and providers that raise.
    for kind in ("identity", "other"):
        for method, action, svc_name in (("GET", "student-activities", "list_student_activities"),
                                         ("GET", "classes", "list_teacher_classes"),
                                         ("GET", "files", "list_group_files"),
                                         ("GET", "file-download", "get_group_file"),
                                         ("GET", "jigsaw-events", "list_process_events"),
                                         ("POST", "file-delete", "delete_group_file"),
                                         ("POST", "activity-create", "create_activity"),
                                         ("POST", "notes-sync", "sync_shared_notes"),
                                         ("POST", "jigsaw-final-submit", "submit_final_jigsaw")):
            add(f"{method} {action} service {kind}", _request(method, p(action), "teacher", fail={svc_name: kind}))
        add(f"GET classes provider {kind}", _request("GET", p("classes"), "teacher", provider_fail=kind))
        add(f"POST join provider {kind}", _request("POST", p("join"), "student", provider_fail=kind))
    add("GET classes session store failure", _request("GET", p("classes"), "none", cookie="c-boom"))
    add("GET classes identity_error fails", _request("GET", p("classes"), "none", identity_error_raises=True))
    add("POST activity-create identity_error fails", _request(
        "POST", p("activity-create"), "teacher", fail={"create_activity": "other"}, identity_error_raises=True))

    # The function receives account_setup_provider; a refusing one shows whether it is consulted.
    for method, action in (("GET", "classes"), ("POST", "activity-create"), ("POST", "join")):
        add(f"{method} {action} account setup refuses", _request(method, p(action), "teacher", provider_fail="setup"))
    return out


def CASES():
    cases = []
    for path in PATHS:
        for method in METHODS:
            for who in IDENTITIES:
                cases.append({"name": f"{method} {path} as {who}", "args": _request(method, path, who)})
    for name, args in _scenarios():
        cases.append({"name": name, "args": args})
    return cases


def args_digest(cases):
    text = json.dumps([case["args"] for case in cases], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- replay
def run_case(args, intern_body):
    rec = Recorder()
    rec.bodies = intern_body
    payload = None if args["payload"] is None else json.loads(json.dumps(args["payload"]))
    ctx = {"payload": payload}
    request = FakeRequest(
        rec, args["method"], args["path"], args["query"], args["headers"], args["cookie"], payload,
        args["raw"].encode("utf-8"), tuple(args["client"]) if args["client"] else None,
        args["identity_error_raises"])
    identity = FakeIdentity(rec, ctx, args["login"])
    service = FakeService(rec, ctx, args["fail"])

    def identity_provider():
        rec.add("identity()")
        return identity

    def inquiry_service_provider():
        rec.add("inquiry_service()")
        if args["provider_fail"] == "identity":
            raise IdentityError("합성 서비스 준비 안 됨", 503, "INQUIRY_UNAVAILABLE")
        if args["provider_fail"] == "other":
            raise RuntimeError("synthetic provider failure")
        return service

    def account_setup_provider():
        rec.add("account_setup()")
        if args["provider_fail"] == "setup":
            raise IdentityError("첫 설정을 마쳐 주세요.", 403, "ACCOUNT_SETUP_REQUIRED")
        return object()

    try:
        result = routes_module.dispatch_inquiry_route(
            request, args["path"], settings=Settings(args["mode"]), identity_provider=identity_provider,
            inquiry_service_provider=inquiry_service_provider, account_setup_provider=account_setup_provider)
        rec.add(f"return {result!r}")
    except Exception as error:  # an exception that leaves the function
        rec.add(f"exception {type(error).__name__}: {error}")
    return rec.events


class Interner:
    def __init__(self, items=None):
        self.items = list(items or [])
        self._index = {self._key(item): index for index, item in enumerate(self.items)}

    @staticmethod
    def _key(item):
        return json.dumps(item, ensure_ascii=False)

    def __call__(self, item):
        key = self._key(item)
        if key not in self._index:
            self._index[key] = len(self.items)
            self.items.append(item)
        return self._index[key]


def replay():
    """Returns the fixture document produced by the current code."""
    cases = CASES()
    bodies = Interner()
    outcomes = Interner()
    rows = [[case["name"], outcomes(run_case(case["args"], bodies))] for case in cases]
    return {
        "note": "Recorded from dispatch_inquiry_route before the 4-5 split. Do not regenerate from split code.",
        "args_sha256": args_digest(cases),
        "bodies": bodies.items,
        "outcomes": outcomes.items,
        "cases": rows,
    }


def record():
    data = replay()
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(data, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"wrote {FIXTURE} ({FIXTURE.stat().st_size} bytes, {len(data['cases'])} cases, "
          f"{len(data['outcomes'])} outcomes, {len(data['bodies'])} bodies)")


def coverage():
    """Prints the lines of the module's functions that no case executes (report aid only)."""
    import ast
    source_path = Path(routes_module.__file__)
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    wanted = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            for sub in ast.walk(node):
                if isinstance(sub, ast.stmt) and sub is not node:
                    wanted.add(sub.lineno)
    seen = set()
    filename = str(source_path)

    def tracer(frame, event, arg):
        if frame.f_code.co_filename == filename:
            if event == "line":
                seen.add(frame.f_lineno)
            return tracer
        return None

    sys.settrace(tracer)
    try:
        replay()
    finally:
        sys.settrace(None)
    missing = sorted(wanted - seen)
    print("unreached statement lines:", missing)
    return missing
