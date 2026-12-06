"""Route table cases and a replay harness for the classroom PC game API (plan 4-5, step b6).

tests/fixtures/game_api_local_golden_4_5.json was recorded from
``서버.game_api.dispatch`` BEFORE that function was split, and is replayed
afterwards. ``dispatch`` decides which runtime, installer, results-store or
class-signal call an ``/api/games/...`` (unified) or ``/api/<game>/<action>``
(legacy) address reaches, and which checks come first (cross-site request,
login, teacher, game access, class scope, request size, body shape). Every
step records, in order:

* every handler call (``same_origin``, ``has_session``, ``local_teacher``,
  each header read, ``rfile.read``, ``json_response`` with its status, body
  and extra headers; long bodies as sha256 prefix and length);
* every call into ``game_access``, the runtime (status/start/stop/release/
  collect_results/protocol/all_keys, ``locks[key]`` enter and exit,
  ``registry.get``), the installer, the results store, ``CLASS_SIGNALS``, the
  supervisor, ``append_message``, and the module helpers ``_small_json``,
  ``_results_store``, ``close_game`` and ``_close_lesson_game``;
* the return value, or the type and message of an exception that leaves
  ``dispatch``.

``game_access``, ``CLASS_SIGNALS``, ``game_supervisor``, ``_results_store``
and the ``서버.game_installer`` module are replaced by recording fakes inside
``서버.game_api`` (and the package attribute) for one step only. ``_small_json``,
``close_game`` and ``_close_lesson_game`` are recorded and then run for real
(against the same fakes). The runtime is a recording fake shaped like the
``GameRuntime`` the existing tests build (``states``, ``locks``, ``registry``,
``root``); no game process, server, network, database or real account is
used. Built zip bytes are summarised by entry names and content hashes, so the
zip timestamps do not matter.

The fixture holds a route matrix (every address the function names, plus
unknown, prefix-only, trailing-slash, case and extra-segment variants, times
GET/HEAD/POST/PUT, times no login/student/teacher/other teacher/classroom
teacher cookie, plus a cross-site POST column) and a list of targeted cases
(request size and body shape, inspect/install/uninstall bodies, results,
close-all, legacy address values, every ``except`` branch, escaping
exceptions). Each distinct event string is stored once ("events"), each
distinct step is a list of event indexes ("records"), and matrix cells and
cases point at a record.

Regenerate the fixture ONLY from the pre-split code (never from the split
code), from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_game_api_local import record; record()"

``record()`` is never called while the tests run; the tests only replay.
``python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_game_api_local import coverage; coverage()"``
prints the lines of ``dispatch`` no step reaches.
"""
import base64
import functools
import hashlib
import io
import json
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import 서버
from 서버 import game_api
import 서버.game_installer  # the package attribute must exist before it is patched
from 서버.game_results import GameResultsError
from 서버.game_runtime import GAMES, RuntimeErrorResponse

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "game_api_local_golden_4_5.json"

# ---------------------------------------------------------------- addresses
UNIFIED_FIXED = ["participation", "signal", "status", "overview", "close-all", "results", "results/r1",
                 "catalog", "inspect", "install"]
GAME_ACTIONS = ["status", "start", "stop", "release", "logs", "uninstall", "data", "results", "close"]
LEGACY_ACTIONS = ["status", "start", "stop", "release", "logs"]
MATRIX_KEYS = ["alley8", "donut", "pico", "modx", "mody"]
ODD_PATHS = [
    "/api/games", "/api/games/", "/api/games/status/", "/api/games/Status", "/API/games/status",
    "/api/games/pico", "/api/games/pico/start/extra", "/api/games/nope/status", "/api/games/pico/bogus",
    "/api/games/pico/Status", "/api/games//status", "/api/games/results/r1/x", "/api/games/results/r404",
    "/api/games/results/r2", "/api/games/overview/x", "/api/games/status?x=1", "/api/games/ghost/status",
    "/api/pico/uninstall", "/api/pico/data", "/api/pico/results", "/api/pico/close", "/api/nope/status",
    "/api/pico", "/api/pico/status/x", "/api/PICO/status", "/api/ghost/status", "/api/games/pico/status/",
    "/other", "/api/essay/classes",
]


def matrix_paths():
    paths = ["/api/games/" + name for name in UNIFIED_FIXED]
    paths += [f"/api/games/{key}/{action}" for key in MATRIX_KEYS for action in GAME_ACTIONS]
    paths += [f"/api/{key}/{action}" for key in MATRIX_KEYS for action in LEGACY_ACTIONS]
    return paths + ODD_PATHS


METHODS = ["GET", "HEAD", "POST", "PUT"]
IDENTITIES = ["none", "student", "teacher", "other", "cookie"]
MATRIX_COLUMNS = [f"{m} {who}" for m in METHODS for who in IDENTITIES] + ["POST teacher cross-site"]

# who -> (account returned by game_access.actor, classroom cookie sessions)
WHO = {
    "none": (None, ()),
    "student": ({"id": "s1", "role": "student", "name": "합성학생"}, ()),
    "teacher": ({"id": "t1", "role": "teacher", "name": "합성교사"}, ()),
    "other": ({"id": "t2", "role": "teacher", "name": "다른교사"}, ()),
    "cookie": (None, ("teacher",)),
    "kidcookie": (None, ("student",)),
    "admin": ({"id": "a1", "role": "admin", "name": "합성관리자"}, ("teacher",)),
}
CLASS_OWNER = {"c1": "t1", "c2": "t2", "c9": "t9"}
TITLES = {"alley8": "8번 골목", "donut": "도넛 카운티", "pico": "피코 파크", "modx": "모듈엑스", "mody": "모듈와이",
          "ghost": "유령"}
BASE_STATE = {
    "alley8": {"running": False, "owned": False, "scope": None},
    "donut": {"running": True, "owned": True, "scope": None},
    "pico": {"running": True, "owned": True, "scope": {"teacher_id": "t1", "class_id": "c1"}},
    "ghost": {"running": False, "owned": False, "scope": {"teacher_id": "t9", "class_id": "c9"}},
    "modx": {"running": True, "owned": True, "scope": None},
    "mody": {"running": False, "owned": False, "scope": {"teacher_id": "t1", "class_id": "c1"}},
}
DESCS = {
    "pico": {"name": "피코(내장)", "is_builtin": True, "port": 5000, "student": "/student.html", "studio": True,
             "storage": {}},
    "ghost": None,
    "modx": {"name": "모듈엑스", "is_builtin": False, "port": 9100, "student": "/s/", "studio": True,
             "storage": {"backup_supported": True}},
    "mody": {"name": "모듈와이", "is_builtin": False, "port": None, "student": "/", "studio": False, "storage": {}},
}
STATIC = {"modx"}
CATALOG = [{"id": "quiz-cards", "package_files": {"manifest.json": "{\"id\": \"quiz-cards\"}",
                                                   "index.html": "<p>합성</p>"}}]
MAX_ZIP = 2048
ERRORS = {
    "os": lambda: OSError("synthetic disk"),
    "key": lambda: KeyError("synthetic"),
    "type": lambda: TypeError("synthetic type"),
    "value": lambda: ValueError("synthetic value"),
    "unicode": lambda: UnicodeError("synthetic unicode"),
    "rte500": lambda: RuntimeErrorResponse("합성 실행 오류", 500),
    "rte409": lambda: RuntimeErrorResponse("합성 상태 충돌", 409),
    "results": lambda: GameResultsError("합성 저장 실패"),
}


# ---------------------------------------------------------------- summaries
class World:
    root = None


def _sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


def summary(value):
    if isinstance(value, RecordingHandler):
        return "h"
    if isinstance(value, FakeRuntime):
        return "rt"
    if isinstance(value, Path):
        text = str(value)
        if World.root and text.startswith(World.root):
            text = "ROOT" + text[len(World.root):]
        return "path:" + text
    if callable(value) and hasattr(value, "__name__"):
        return "fn:" + value.__name__
    if value is None or isinstance(value, (bool, int, float)):
        return repr(value)
    if isinstance(value, str):
        return repr(value) if len(value) <= 40 else f"str#{_sha(value.encode())}/{len(value)}"
    if isinstance(value, (bytes, bytearray)):
        value = bytes(value)
        if value[:2] == b"PK":
            try:
                with zipfile.ZipFile(io.BytesIO(value)) as zf:
                    return "zip(" + ",".join(f"{n}:{_sha(zf.read(n))}" for n in zf.namelist()) + ")"
            except zipfile.BadZipFile:
                pass
        return repr(value) if len(value) <= 40 else f"bytes#{_sha(value)}/{len(value)}"
    if isinstance(value, (dict, list, tuple)):
        text = json.dumps(value, ensure_ascii=False, default=summary)
        return text if len(text) <= 90 else f"json#{_sha(text.encode())}/{len(text)}"
    return type(value).__name__


def call_text(name, args, kwargs):
    parts = [summary(arg) for arg in args] + [f"{key}={summary(val)}" for key, val in kwargs.items()]
    return f"{name}({','.join(parts)})"


def body_text(data):
    text = json.dumps(data, ensure_ascii=False, default=summary)
    return text if len(text) <= 160 else f"#{_sha(text.encode())}/{len(text)}"


# ---------------------------------------------------------------- recording fakes
class _Base:
    prefix = ""

    def __init__(self, log, cfg):
        self._log = log
        self._cfg = cfg

    def _call(self, name, args=(), kwargs=None):
        self._log.append(self.prefix + call_text(name, args, kwargs or {}))
        kind = self._cfg.get("raises", {}).get(self.prefix + name)
        if kind:
            raise ERRORS[kind]()


class RecHeaders:
    def __init__(self, log, values):
        self._log = log
        self._values = values

    def get(self, name, default=None):
        self._log.append(f"h.header {name}")
        return self._values.get(name, default)


class RecReader:
    def __init__(self, log, data):
        self._log = log
        self._inner = io.BytesIO(data)

    def read(self, size=-1):
        self._log.append(f"h.read({size})")
        return self._inner.read(size)


class RecordingHandler:
    """Shaped like the Mock handlers of tests/test_class_signals.py: path, command, headers, rfile."""

    def __init__(self, log, path, method, who, origin, local, headers, body):
        self._log = log
        self.path, self.command = path, method
        self.headers = RecHeaders(log, headers)
        self.rfile = RecReader(log, body)
        self.who = who
        self._origin, self._local = origin, local

    def same_origin(self):
        self._log.append("h.same_origin")
        return self._origin

    def has_session(self, role):
        self._log.append(f"h.has_session({role})")
        return role in WHO[self.who][1]

    def local_teacher(self):
        self._log.append("h.local_teacher")
        return self._local

    def json_response(self, status, data, headers=()):
        extra = "" if not headers else " +" + summary(list(headers))
        self._log.append(f"h.json {status} {body_text(data)}{extra}")


class FakeAccess(_Base):
    """game_access: actor/is_teacher/authorize/class_scope/student_class_ids with synthetic rules."""
    prefix = "acc."

    def actor(self, handler):
        self._call("actor", (handler,))
        user = WHO[handler.who][0]
        return dict(user) if user else None

    def is_teacher(self, handler):
        self._call("is_teacher", (handler,))
        user, sessions = WHO[handler.who]
        return "teacher" in sessions or bool(user and user["role"] == "teacher")

    def authorize(self, handler, runtime, key, control=False):
        self._call("authorize", (handler, runtime, key), {"control": control})
        scope = runtime.states[key]["scope"]
        user, sessions = WHO[handler.who]
        if scope:
            if not user:
                raise RuntimeErrorResponse("생각쑥쑥에 로그인한 담당 학급만 접근할 수 있습니다.", 403)
            if user["role"] == "teacher" and user["id"] == scope["teacher_id"]:
                return "teacher"
            if not control and user["role"] == "student":
                return "student"
            raise RuntimeErrorResponse("다른 교사·학급의 게임에는 접근할 수 없습니다.", 403)
        if "teacher" in sessions or (user and user["role"] == "teacher"):
            return "teacher"
        if handler.command in {"GET", "HEAD"} and handler._local:
            return "teacher"
        if control:
            raise RuntimeErrorResponse("교사 권한이 필요합니다.", 403)
        return "student"

    def student_class_ids(self, user):
        self._call("student_class_ids", (user,))
        return ["c1"] if user and user.get("role") == "student" else []

    def class_scope(self, handler, class_id):
        self._call("class_scope", (handler, class_id))
        if not class_id:
            return None
        user = WHO[handler.who][0]
        if not user or user["role"] != "teacher":
            raise RuntimeErrorResponse("학급 연결은 생각쑥쑥 교사 로그인이 필요합니다.", 403)
        if CLASS_OWNER.get(class_id) != user["id"]:
            raise RuntimeErrorResponse("합성 학급에 접근할 수 없습니다.", 403)
        return {"teacher_id": user["id"], "class_id": class_id}


class FakeSignals(_Base):
    prefix = "sig."

    def latest(self, class_ids):
        self._call("latest", (class_ids,))
        return {"seq": 3, "kind": "game_open", "classes": class_ids}

    def current(self, class_id):
        self._call("current", (class_id,))
        return self._cfg.get("current", {"run": "run1", "game_id": "pico"})

    def publish(self, class_id, kind, key, **fields):
        self._call("publish", (class_id, kind, key), fields)
        return None


class FakeStore(_Base):
    prefix = "store."

    def list(self, class_id):
        self._call("list", (class_id,))
        return [{"id": "r1", "classId": class_id}]

    def get(self, result_id):
        self._call("get", (result_id,))
        return {"r1": {"id": "r1", "classId": "c1", "rows": 2},
                "r2": {"id": "r2", "classId": "c2", "rows": 1}}.get(result_id)

    def save(self, scope, key, export, run=None):
        self._call("save", (scope, key, export), {"run": run})
        return {"id": "r9", "rowCount": 2, "run": run}

    def latest(self, key, class_id):
        self._call("latest", (key, class_id))
        return {"at": "합성시각"} if key == "pico" else None


class FakeSupervisor(_Base):
    prefix = "sup."

    def _static(self, key):
        self._call("_static", (key,))
        return key in self._cfg.get("static", STATIC)

    def overview(self, statuses, last_saved):
        ids = [data["id"] for data in statuses]
        self._call("overview", (ids, last_saved))
        return {"games": ids, "latest": [last_saved(key, "c1") for key in ids]}


class FakeInstaller(_Base):
    prefix = "inst."
    MAX_ZIP_BYTES = MAX_ZIP
    APPROVED_CATALOG = CATALOG

    def get_catalog(self, registry=None):
        self._call("get_catalog", (registry,))
        return [{"id": "quiz-cards"}]

    def inspect_package(self, source, trusted_keys=None):
        self._call("inspect_package", (source,), {"trusted_keys": trusted_keys})
        return dict(self._cfg.get("inspect", {"valid": True, "requires_operator_approval": False, "reasons": []}))

    def install_from_catalog(self, catalog_id, **kwargs):
        self._call("install_from_catalog", (catalog_id,), kwargs)
        return {"module_id": catalog_id, "installed": True}

    def install_module(self, source, **kwargs):
        self._call("install_module", (source,), kwargs)
        return {"module_id": "pkgmod", "installed": True}

    def uninstall_module(self, key, **kwargs):
        self._call("uninstall_module", (key,), kwargs)
        return {"removed": key, "keep_data": kwargs.get("keep_data")}


class FakeRegistry(_Base):
    prefix = "reg."
    trusted_keys = {"synthetic-authority": "ab" * 4}
    installed_dir = Path("/synthetic/installed_modules")

    def __init__(self, log, cfg):
        super().__init__(log, cfg)
        self._descs = {key: SimpleNamespace(**desc) if desc else None for key, desc in DESCS.items()}

    def __bool__(self):
        return True

    def keys(self):
        return list(self._descs)

    def get(self, key):
        self._call("get", (key,))
        return self._descs.get(key)


class _Lock:
    def __init__(self, log, key):
        self._log, self._key = log, key

    def __enter__(self):
        self._log.append(f"lock+ {self._key}")
        return self

    def __exit__(self, *exc):
        self._log.append(f"lock- {self._key}")
        return False


class FakeRuntime(_Base):
    """Shaped like GameRuntime: states[key]['scope'], locks[key], registry, root; calls are recorded."""
    prefix = "rt."

    def __init__(self, log, cfg, root):
        super().__init__(log, cfg)
        self.root = root
        registry = cfg.get("registry", "yes")
        if registry == "yes":
            self.registry = FakeRegistry(log, cfg)
            keys = list(GAMES) + [k for k in sorted(DESCS) if k not in GAMES]
        else:
            if registry == "none_value":
                self.registry = None
            keys = list(GAMES)
        self._keys = keys
        self.states, self._flags = {}, {}
        for key in keys:
            base = dict(BASE_STATE[key], **cfg.get("state", {}).get(key, {}))
            self.states[key] = {"proc": None, "scope": base["scope"]}
            self._flags[key] = {"running": base["running"], "owned": base["owned"]}
        self.locks = {key: _Lock(log, key) for key in keys}

    def all_keys(self):
        self._call("all_keys")
        return list(self._keys)

    def protocol(self):
        self._call("protocol")
        return self._cfg.get("protocol", "http")

    def _status(self, key):
        flags = self._flags[key]
        data = {"id": key, "title": TITLES[key], "phase": "healthy" if flags["running"] else "stopped",
                "running": flags["running"], "owned": flags["owned"], "scope": self.states[key]["scope"],
                "pid": 4242 if flags["running"] else None, "events": [{"action": "synthetic"}],
                "metrics": {"rss": 1}}
        if key not in ("mody", "ghost"):
            data.update(teacherPath=f"/play/{key}/teacher/", studentPath=f"/play/{key}/student/")
        if key == "modx":
            data["studioPath"] = "/play/modx/studio/"
        return data

    def status(self, key):
        self._call("status", (key,))
        return self._status(key)

    def start(self, key, scope=None):
        self._call("start", (key, scope))
        self.states[key]["scope"] = scope
        self._flags[key].update(running=self._cfg.get("start_running", True), owned=True)
        return self._status(key)

    def stop(self, key):
        self._call("stop", (key,))
        self._flags[key].update(running=False, owned=False)
        return self._status(key)

    def release(self, key):
        self._call("release", (key,))
        self.states[key]["scope"] = None
        return self._status(key)

    def collect_results(self, key):
        self._call("collect_results", (key,))
        return {"rows": [{"student": "합성"}], "game": key}


# ---------------------------------------------------------------- one step
def _recorded(log, function):
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        log.append("fn." + call_text(function.__name__, args, kwargs))
        return function(*args, **kwargs)
    return wrapper


def _body(args):
    body = args.get("body")
    if body is None:
        return b"{}" if args.get("method", "GET") in ("POST", "PUT") else b""
    if isinstance(body, dict):
        if "json" in body:
            return json.dumps(body["json"], ensure_ascii=False).encode("utf-8")
        if "hex" in body:
            return bytes.fromhex(body["hex"])
        if "zero" in body:
            return b"\0" * body["zero"]
    return body.encode("utf-8")


def run_case(args):
    """Run one request through dispatch with recording fakes; return the ordered event list."""
    log = []
    cfg = args.get("world", {})
    method = args.get("method", "GET")
    raw = _body(args)
    headers = {}
    if raw or method in ("POST", "PUT"):
        headers["Content-Length"] = str(len(raw))
    for name, value in args.get("headers", {}).items():
        if value is None:
            headers.pop(name, None)
        else:
            headers[name] = value
    handler = RecordingHandler(log, args["path"], method, args.get("who", "teacher"), args.get("origin", True),
                               args.get("local", False), headers, raw)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        World.root = str(root)
        for key, files in cfg.get("data_files", {}).items():
            folder = root / "서버" / "data" / "modules" / key
            (folder / "sub").mkdir(parents=True)
            for index, size in enumerate(files):
                (folder / ("sub" if index % 2 else "") / f"f{index}.bin").write_bytes(b"x" * size)
        runtime = FakeRuntime(log, cfg, root)
        store = FakeStore(log, cfg)
        supervisor = FakeSupervisor(log, cfg)

        def results_store(rt):
            log.append("fn._results_store(" + summary(rt) + ")")
            return store if cfg.get("store", True) else None

        def new_supervisor(rt, closer):
            log.append("sup.new(" + summary(rt) + "," + summary(closer) + ")")
            return supervisor

        supervisor_module = SimpleNamespace(
            SUPERVISOR=supervisor if cfg.get("global_supervisor") else None, GameSupervisor=new_supervisor)

        def append_message(message):
            log.append("msg " + json.dumps(message, ensure_ascii=False))

        with mock.patch.object(game_api, "game_access", FakeAccess(log, cfg)), \
                mock.patch.object(game_api, "CLASS_SIGNALS", FakeSignals(log, cfg)), \
                mock.patch.object(game_api, "game_supervisor", supervisor_module), \
                mock.patch.object(game_api, "_results_store", results_store), \
                mock.patch.object(game_api, "_small_json", _recorded(log, game_api._small_json)), \
                mock.patch.object(game_api, "close_game", _recorded(log, game_api.close_game)), \
                mock.patch.object(game_api, "_close_lesson_game", _recorded(log, game_api._close_lesson_game)), \
                mock.patch.object(서버, "game_installer", FakeInstaller(log, cfg)):
            try:
                result = game_api.dispatch(handler, runtime, append_message, args.get("host", "10.0.0.7"), 8000)
            except Exception as exc:  # an exception that leaves dispatch is part of the contract
                log.append(f"raise {type(exc).__name__}: {exc}")
            else:
                log.append("return " + summary(result))
        World.root = None
    return log


def matrix_args(path, column):
    parts = column.split(" ")
    args = {"path": path, "method": parts[0], "who": parts[1]}
    if "cross-site" in parts:
        args["origin"] = False
    return args


# ---------------------------------------------------------------- targeted cases
def CASES():
    cases = []

    def add(name, **args):
        cases.append({"name": name, "args": args})

    G = "/api/games/"
    b64 = base64.b64encode(b"PK-synthetic-package").decode()
    # Participation and signal.
    add("participation_classroom_student_cookie", path=G + "participation", who="kidcookie")
    add("participation_student_account", path=G + "participation", who="student",
        world={"state": {"alley8": {"running": True}}})
    add("signal_admin", path=G + "signal", who="admin")
    # Status listing: keys this teacher may not control, without a registry, with registry None.
    add("status_listing_cookie_teacher", path=G + "status", who="cookie", world={"protocol": "https"})
    add("status_listing_no_registry", path=G + "status", who="other", world={"registry": "absent"})
    add("status_listing_registry_none", path=G + "status", who="cookie", world={"registry": "none_value"})
    # Overview: global supervisor, no results store.
    add("overview_global_supervisor", path=G + "overview", world={"global_supervisor": True})
    add("overview_no_store", path=G + "overview", world={"store": False})
    add("close_all_get_405", path=G + "close-all")
    add("overview_post_405", path=G + "overview", method="POST")
    # Close all: static class-linked game, failures, nothing active, body checks.
    add("close_all_static_linked", path=G + "close-all", method="POST",
        world={"state": {"modx": {"scope": {"teacher_id": "t1", "class_id": "c1"}}}})
    add("close_all_static_linked_stopped", path=G + "close-all", method="POST",
        world={"state": {"modx": {"scope": {"teacher_id": "t1", "class_id": "c1"}, "running": False}}})
    add("close_all_save_fails", path=G + "close-all", method="POST", world={"raises": {"rt.collect_results": "rte500"}})
    add("close_all_nothing_saved_409", path=G + "close-all", method="POST",
        world={"raises": {"rt.collect_results": "rte409"}})
    add("close_all_all_fail", path=G + "close-all", method="POST",
        world={"raises": {"rt.collect_results": "rte500", "rt.stop": "rte500"}})
    add("close_all_nothing_active", path=G + "close-all", method="POST",
        world={"state": {k: {"owned": False, "running": False} for k in BASE_STATE}})
    add("close_all_no_store", path=G + "close-all", method="POST", world={"store": False})
    add("close_all_no_signal_run", path=G + "close-all", method="POST", world={"current": None})
    add("close_all_cookie_teacher", path=G + "close-all", method="POST", who="cookie")
    add("close_all_transfer_encoding", path=G + "close-all", method="POST", headers={"Transfer-Encoding": "chunked"})
    add("close_all_too_big", path=G + "close-all", method="POST", headers={"Content-Length": "4097"})
    add("close_all_list_body", path=G + "close-all", method="POST", body="[1]")
    add("close_all_bad_json", path=G + "close-all", method="POST", body="{x")
    add("close_all_save_error", path=G + "close-all", method="POST", world={"raises": {"store.save": "results"}})
    # Saved results.
    add("results_list_class", path=G + "results?class_id=c1")
    add("results_list_no_class", path=G + "results")
    add("results_list_empty_class", path=G + "results?class_id=")
    add("results_list_other_class", path=G + "results?class_id=c2")
    add("results_list_no_store", path=G + "results?class_id=c1", world={"store": False})
    add("results_get_no_store", path=G + "results/r1", world={"store": False})
    add("results_get_escape", path=G + "results/r1", world={"raises": {"store.get": "os"}})
    add("results_post_list", path=G + "results", method="POST")
    # Catalog without a registry.
    add("catalog_no_registry", path=G + "catalog", world={"registry": "absent"})
    # Inspect: size, content type and body shapes.
    add("inspect_empty", path=G + "inspect", method="POST", body="")
    add("inspect_at_limit", path=G + "inspect", method="POST", body={"zero": MAX_ZIP})
    add("inspect_over_limit", path=G + "inspect", method="POST", headers={"Content-Length": str(MAX_ZIP + 1)})
    add("inspect_negative", path=G + "inspect", method="POST", headers={"Content-Length": "-1"})
    add("inspect_bad_length", path=G + "inspect", method="POST", headers={"Content-Length": "abc"})
    add("inspect_no_length", path=G + "inspect", method="POST", headers={"Content-Length": None})
    JSON = {"Content-Type": "application/json; charset=utf-8"}
    add("inspect_json_catalog", path=G + "inspect", method="POST", headers=JSON, body={"json": {"catalog_id": "quiz-cards"}})
    add("inspect_json_catalog_missing", path=G + "inspect", method="POST", headers=JSON,
        body={"json": {"catalog_id": "nope"}})
    add("inspect_json_base64", path=G + "inspect", method="POST", headers=JSON, body={"json": {"package_base64": b64}})
    add("inspect_json_both", path=G + "inspect", method="POST", headers=JSON,
        body={"json": {"catalog_id": "quiz-cards", "package_base64": b64}})
    add("inspect_json_neither", path=G + "inspect", method="POST", headers=JSON, body={"json": {"x": 1}})
    add("inspect_json_bad_base64", path=G + "inspect", method="POST", headers=JSON,
        body={"json": {"package_base64": "a"}})
    add("inspect_json_not_utf8", path=G + "inspect", method="POST", headers=JSON, body={"hex": "7b22ff227d"})
    add("inspect_json_invalid", path=G + "inspect", method="POST", headers=JSON, body="{x")
    add("inspect_json_list", path=G + "inspect", method="POST", headers=JSON, body="[1]")
    add("inspect_multipart", path=G + "inspect", method="POST",
        headers={"Content-Type": "multipart/form-data; boundary=x"}, body="--x--")
    add("inspect_no_registry", path=G + "inspect", method="POST", world={"registry": "absent"})
    add("inspect_installer_escape", path=G + "inspect", method="POST", world={"raises": {"inst.inspect_package": "os"}})
    # Install.
    add("install_catalog", path=G + "install", method="POST", body={"json": {"catalog_id": "quiz-cards"}})
    add("install_catalog_no_registry", path=G + "install", method="POST", body={"json": {"catalog_id": "quiz-cards"}},
        world={"registry": "absent"})
    add("install_package", path=G + "install", method="POST", body={"json": {"package_base64": b64}})
    add("install_package_both", path=G + "install", method="POST",
        body={"json": {"catalog_id": "quiz-cards", "package_base64": b64}})
    approval = {"valid": True, "requires_operator_approval": True, "reasons": []}
    add("install_needs_operator_teacher", path=G + "install", method="POST", body={"json": {"package_base64": b64}},
        world={"inspect": approval})
    add("install_needs_operator_local", path=G + "install", method="POST", body={"json": {"package_base64": b64}},
        local=True, world={"inspect": approval})
    add("install_needs_operator_admin", path=G + "install", method="POST", who="admin",
        body={"json": {"package_base64": b64}}, world={"inspect": approval})
    add("install_invalid_reason", path=G + "install", method="POST", body={"json": {"package_base64": b64}},
        world={"inspect": {"valid": False, "reasons": ["합성 사유", "둘째"]}})
    add("install_invalid_no_reason", path=G + "install", method="POST", body={"json": {"package_base64": b64}},
        world={"inspect": {"valid": False, "reasons": []}})
    add("install_invalid_and_operator", path=G + "install", method="POST", body={"json": {"package_base64": b64}},
        world={"inspect": {"valid": False, "requires_operator_approval": True, "reasons": ["합성"]}})
    add("install_neither", path=G + "install", method="POST", body={"json": {}})
    add("install_empty", path=G + "install", method="POST", body="")
    add("install_over_limit", path=G + "install", method="POST", headers={"Content-Length": str(MAX_ZIP + 1)})
    add("install_bad_json", path=G + "install", method="POST", body="{x")
    add("install_not_utf8", path=G + "install", method="POST", body={"hex": "7b22ff227d"})
    add("install_list_body", path=G + "install", method="POST", body="[\"catalog_id\"]")
    add("install_escape", path=G + "install", method="POST", body={"json": {"catalog_id": "quiz-cards"}},
        world={"raises": {"inst.install_from_catalog": "key"}})
    add("install_value_error", path=G + "install", method="POST", body={"json": {"catalog_id": "quiz-cards"}},
        world={"raises": {"inst.install_from_catalog": "value"}})
    # Data.
    add("data_with_files", path=G + "modx/data", world={"data_files": {"modx": [3, 5, 7]}})
    add("data_builtin_files", path=G + "pico/data", world={"data_files": {"pico": [11]}})
    add("data_no_registry", path=G + "pico/data", world={"registry": "absent", "data_files": {"pico": [2]}})
    # Uninstall.
    for who in ("teacher", "other", "cookie"):
        add(f"uninstall_linked_{who}", path=G + "mody/uninstall", method="POST", who=who,
            body={"json": {"keep_data": False}})
    add("uninstall_unlinked_keep_default", path=G + "modx/uninstall", method="POST", body={"json": {}})
    add("uninstall_no_body", path=G + "modx/uninstall", method="POST", body="")
    add("uninstall_no_length", path=G + "modx/uninstall", method="POST", headers={"Content-Length": None})
    add("uninstall_bad_json", path=G + "modx/uninstall", method="POST", body="{x")
    add("uninstall_list_body", path=G + "modx/uninstall", method="POST", body="[1]")
    add("uninstall_value_error", path=G + "modx/uninstall", method="POST", world={"raises": {"inst.uninstall_module": "value"}})
    add("uninstall_os_error", path=G + "modx/uninstall", method="POST", world={"raises": {"inst.uninstall_module": "os"}})
    add("uninstall_no_registry", path=G + "pico/uninstall", method="POST", who="teacher",
        world={"registry": "absent", "state": {"pico": {"scope": None}}})
    add("uninstall_admin", path=G + "pico/uninstall", method="POST", who="admin")
    # Release.
    add("release_linked_cookie", path=G + "pico/release", method="POST", who="cookie")
    add("release_linked_student_account", path=G + "pico/release", method="POST", who="student")
    add("release_unlinked_cookie", path=G + "donut/release", method="POST", who="cookie")
    # Results POST.
    add("results_post_unlinked", path=G + "donut/results", method="POST")
    add("results_post_other_teacher_cookie", path=G + "pico/results", method="POST", who="cookie")
    add("results_post_no_store", path=G + "pico/results", method="POST", world={"store": False})
    add("results_post_signal_other_game", path=G + "pico/results", method="POST",
        world={"current": {"run": "run7", "game_id": "donut"}})
    add("results_post_no_signal", path=G + "pico/results", method="POST", world={"current": None})
    add("results_post_save_error", path=G + "pico/results", method="POST", world={"raises": {"store.save": "results"}})
    add("results_post_collect_409", path=G + "pico/results", method="POST",
        world={"raises": {"rt.collect_results": "rte409"}})
    add("results_post_scope_lost", path=G + "mody/results", method="POST",
        world={"state": {"mody": {"scope": {"teacher_id": "t1", "class_id": "c2"}}}})
    # Close.
    add("close_force", path=G + "pico/close", method="POST", body={"json": {"force": True}})
    add("close_other_teacher_class", path=G + "pico/close", method="POST", who="other")
    add("close_unlinked", path=G + "donut/close", method="POST")
    add("close_save_fails", path=G + "pico/close", method="POST", world={"raises": {"rt.collect_results": "rte500"}})
    add("close_bad_body", path=G + "pico/close", method="POST", body="[1]")
    # Start / stop / release bodies.
    add("start_with_class", path=G + "donut/start", method="POST", body={"json": {"class_id": "c1"}})
    add("start_with_other_class", path=G + "donut/start", method="POST", body={"json": {"class_id": "c2"}})
    add("start_with_empty_class", path=G + "donut/start", method="POST", body={"json": {"class_id": ""}})
    add("start_linked_not_ready", path=G + "pico/start", method="POST", world={"start_running": False})
    add("start_linked_cookie", path=G + "pico/start", method="POST", who="cookie")
    add("start_runtime_error", path=G + "donut/start", method="POST", world={"raises": {"rt.start": "rte409"}})
    add("start_escape", path=G + "donut/start", method="POST", world={"raises": {"rt.start": "type"}})
    add("start_unicode_error", path=G + "donut/start", method="POST", world={"raises": {"rt.start": "unicode"}})
    add("start_transfer_encoding", path=G + "donut/start", method="POST", headers={"Transfer-Encoding": "chunked"})
    add("start_at_limit", path=G + "donut/start", method="POST", body=" " * 4094 + "{}")
    add("start_over_limit", path=G + "donut/start", method="POST", headers={"Content-Length": "4097"})
    add("start_negative_length", path=G + "donut/start", method="POST", headers={"Content-Length": "-1"})
    add("start_no_body", path=G + "donut/start", method="POST", body="")
    add("start_list_body", path=G + "donut/start", method="POST", body="[1]")
    add("start_bad_json", path=G + "donut/start", method="POST", body="{x")
    add("start_not_utf8", path=G + "donut/start", method="POST", body={"hex": "ff"})
    add("stop_linked", path=G + "pico/stop", method="POST", body={"json": {"class_id": "c2"}})
    add("release_unlinked_teacher", path=G + "donut/release", method="POST")
    add("stop_local_teacher_cookie", path=G + "donut/stop", method="POST", who="none", local=True)
    add("status_local_get", path=G + "donut/status", who="none", local=True)
    # Legacy addresses: values added to the reply, local teacher, HTTPS, the studio address.
    add("legacy_pico_https", path="/api/pico/status", who="teacher", world={"protocol": "https"}, host="192.0.2.5")
    add("legacy_modx_other_host", path="/api/modx/status", who="teacher",
        host="192.0.2.5")
    add("legacy_ghost_status", path="/api/ghost/status", who="cookie")
    add("legacy_start_student_public", path="/api/donut/start", method="POST", who="student")
    add("legacy_start_local_none", path="/api/donut/start", method="POST", who="none", local=True)
    add("legacy_status_local_none", path="/api/alley8/status", who="none", local=True)
    add("legacy_no_registry", path="/api/pico/status", world={"registry": "absent"})
    add("legacy_logs_kid", path="/api/donut/logs", who="kidcookie")
    add("legacy_cross_site_get", path="/api/donut/status", origin=False)
    add("legacy_registry_none", path="/api/donut/status", world={"registry": "none_value"})
    # Escapes from the prelude.
    add("prelude_all_keys_escape", path=G + "status", world={"raises": {"rt.all_keys": "os"}})
    add("prelude_not_game_path_escape", path="/other", world={"raises": {"rt.all_keys": "os"}})
    add("access_escape", path=G + "status", world={"raises": {"acc.is_teacher": "key"}})
    add("access_value_error", path=G + "pico/status", world={"raises": {"acc.authorize": "value"}})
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


def coverage():
    """Print the lines of dispatch that no matrix cell or case reaches (line tracing)."""
    import dis
    import sys
    code = game_api.dispatch.__code__
    lines = {line for _, line in dis.findlinestarts(code) if line}
    seen = set()

    def tracer(frame, event, arg):
        if frame.f_code is code:
            if event == "line":
                seen.add(frame.f_lineno)
            return tracer
        return None

    sys.settrace(tracer)
    try:
        for path in matrix_paths():
            for column in MATRIX_COLUMNS:
                run_case(matrix_args(path, column))
        for case in CASES():
            run_case(case["args"])
    finally:
        sys.settrace(None)
    missing = sorted(lines - seen - {code.co_firstlineno})
    print("not reached:", missing)
    return missing
