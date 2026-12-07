"""Owned, serialized game lifecycle. No port-based adoption or broad process kills."""
from collections import deque
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import threading
import time
import urllib.error
import urllib.request

from .game_registry import GameRegistry, GameModuleDescriptor

@dataclass(frozen=True)
class GameSpec:
    id: str
    title: str
    port: int
    teacher: str
    student: str
    transport: str

GAMES = {
    "alley8": GameSpec("alley8", "8번 골목", 8080, "/teacher/", "/student/", "websocket"),
    "donut": GameSpec("donut", "도넛 카운티", 3000, "/teacher.html", "/student.html", "sse"),
    "pico": GameSpec("pico", "피코 파크", 5000, "/dashboard", "/student.html", "websocket"),
}

class RuntimeErrorResponse(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status

class GameScopeStore:
    """Additive reservation table only; never updates essay records or game scores."""
    def __init__(self, path):
        self.path = Path(path).absolute()

    def load(self, allowed_keys=None):
        if not self.path.is_file():
            return {}
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='game_runtime_scopes' AND type='table'").fetchone():
                return {}
            entries = {}
            valid_keys = allowed_keys if allowed_keys is not None else set(GAMES.keys())
            for key, raw in db.execute('SELECT game_id,scope_json FROM game_runtime_scopes'):
                scope = json.loads(raw)
                if key not in valid_keys or set(scope) != {'teacher_id', 'class_id'} or not all(isinstance(v,str) and v for v in scope.values()):
                    raise RuntimeErrorResponse('게임 학급 설정을 확인해 주세요. 공유 모드로 자동 전환하지 않습니다.', 503)
                entries[key] = scope
            return entries

    def save(self, key, scope):
        # Binding is called only after account/class validation has created the DB.
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=rw', uri=True, timeout=15)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS game_runtime_scopes(game_id TEXT PRIMARY KEY,scope_json TEXT NOT NULL)')
            if scope is None:
                db.execute('DELETE FROM game_runtime_scopes WHERE game_id=?', (key,))
            else:
                db.execute('INSERT INTO game_runtime_scopes VALUES(?,?) ON CONFLICT(game_id) DO UPDATE SET scope_json=excluded.scope_json',
                           (key,json.dumps(scope,separators=(',',':'))))

class WindowsChildren:
    """OS job owns only children explicitly assigned by this launcher.

    Closing the teacher console/terminating Python also closes the job handle;
    Windows then terminates those children, not unrelated port occupants.
    """
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        class Basic(ctypes.Structure):
            _fields_=[('ProcessTime',ctypes.c_longlong),('JobTime',ctypes.c_longlong),('LimitFlags',wintypes.DWORD),
                ('Minimum',ctypes.c_size_t),('Maximum',ctypes.c_size_t),('Active',wintypes.DWORD),
                ('Affinity',ctypes.c_size_t),('Priority',wintypes.DWORD),('Scheduling',wintypes.DWORD)]
        class Extended(ctypes.Structure):
            _fields_=[('Basic',Basic),('IO',ctypes.c_ulonglong*6),('ProcessMemory',ctypes.c_size_t),
                ('JobMemory',ctypes.c_size_t),('PeakProcess',ctypes.c_size_t),('PeakJob',ctypes.c_size_t)]
        self.kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        self.kernel.CreateJobObjectW.restype=wintypes.HANDLE
        self.kernel.CreateJobObjectW.argtypes=[ctypes.c_void_p,wintypes.LPCWSTR]
        self.kernel.SetInformationJobObject.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
        self.kernel.AssignProcessToJobObject.argtypes=[wintypes.HANDLE,wintypes.HANDLE]
        self.kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        self.handle=self.kernel.CreateJobObjectW(None,None)
        info=Extended();info.Basic.LimitFlags=0x2000
        if not self.handle or not self.kernel.SetInformationJobObject(self.handle,9,ctypes.byref(info),ctypes.sizeof(info)):
            self.close()
            raise OSError('Windows game child ownership initialization failed')

    def assign(self, proc):
        if not self.kernel.AssignProcessToJobObject(self.handle,int(proc._handle)):
            raise OSError('Windows game child ownership assignment failed')

    def close(self):
        if getattr(self,'handle',None):
            self.kernel.CloseHandle(self.handle);self.handle=None

    def __del__(self):
        self.close()

def proxy_ticket(secret, game_id, instance, scope, role, method, path, expires=None):
    exp = int(expires) if expires is not None else int(time.time()) + 30
    value = json.dumps({"game": game_id, "instance": instance, "scope": scope,
                        "role": role, "method": method, "path": path,
                        "expires": exp}, separators=(",", ":"))
    import base64
    encoded = base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")
    return encoded + "." + hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()

def verify_proxy_ticket(secret, token, game_id=None, instance=None, scope=None, method=None, path=None):
    """Verifies an HMAC-SHA256 gateway proxy ticket, checking signature, expiration, and claims."""
    if not token or not isinstance(token, str) or "." not in token:
        raise RuntimeErrorResponse("유효하지 않은 게이트웨이 티켓 형식입니다.", 403)
    parts = token.split(".")
    if len(parts) != 2:
        raise RuntimeErrorResponse("유효하지 않은 게이트웨이 티켓 구조입니다.", 403)
    encoded, sig = parts
    expected_sig = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise RuntimeErrorResponse("게이트웨이 티켓 서명이 일치하지 않습니다.", 403)
    import base64
    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    except (ValueError, UnicodeError):
        raise RuntimeErrorResponse("게이트웨이 티켓 페이로드 해석에 실패했습니다.", 403)
    now = time.time()
    expires = payload.get("expires", 0)
    if not isinstance(expires, (int, float)) or expires <= now or expires > now + 35:
        raise RuntimeErrorResponse("만료되었거나 유효 기간이 잘못된 게이트웨이 티켓입니다.", 403)
    if game_id is not None and payload.get("game") != game_id:
        raise RuntimeErrorResponse("게임 모듈 ID가 일치하지 않는 티켓입니다.", 403)
    if instance is not None and payload.get("instance") != instance:
        raise RuntimeErrorResponse("실행 인스턴스가 일치하지 않는 티켓입니다.", 403)
    if scope is not None and payload.get("scope") != scope:
        raise RuntimeErrorResponse("학급 범위(scope)가 일치하지 않는 티켓입니다.", 403)
    if method is not None and payload.get("method") != method:
        raise RuntimeErrorResponse("HTTP 메서드가 일치하지 않는 티켓입니다.", 403)
    if path is not None and payload.get("path") != path:
        raise RuntimeErrorResponse("요청 경로가 일치하지 않는 티켓입니다.", 403)
    if payload.get("role") not in ("teacher", "student", "health", "results"):
        raise RuntimeErrorResponse("허용되지 않은 역할(role) 티켓입니다.", 403)
    return payload

def process_metrics(proc):
    """Best-effort owned-process measurements; unavailable is null, never zero."""
    if not proc or proc.poll() is not None:
        return {"rssBytes": None, "cpuSeconds": None}
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.OpenProcess.restype = wintypes.HANDLE
            kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            handle = kernel.OpenProcess(0x1000 | 0x10, False, proc.pid)
            if not handle:
                return {"rssBytes": None, "cpuSeconds": None}
            try:
                counters = Counters(); counters.cb = ctypes.sizeof(counters)
                psapi = ctypes.WinDLL("psapi")
                psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
                memory_ok = psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
                times = [wintypes.FILETIME() for _ in range(4)]
                kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.c_void_p] * 4
                cpu_ok = kernel.GetProcessTimes(handle, *(ctypes.byref(t) for t in times))
                ticks = lambda t: (t.dwHighDateTime << 32) | t.dwLowDateTime
                return {"rssBytes": counters.WorkingSetSize if memory_ok else None,
                        "cpuSeconds": (ticks(times[2]) + ticks(times[3])) / 10000000 if cpu_ok else None}
            finally:
                kernel.CloseHandle(handle)
        stat = Path(f"/proc/{proc.pid}/stat").read_text().rsplit(")", 1)[1].split()
        rss = int(Path(f"/proc/{proc.pid}/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
        return {"rssBytes": rss, "cpuSeconds": (int(stat[11]) + int(stat[12])) / os.sysconf("SC_CLK_TCK")}
    except (OSError, ValueError, AttributeError, IndexError):
        return {"rssBytes": None, "cpuSeconds": None}

# Games whose Node libraries are not in the school ZIP and are installed on the first START.bat run
# (launch.py). Without them the rest of the app runs; the game reports phase "not_ready" and refuses
# to start, with a message that says how to install them. Same list as launch.py's require check.
RUNTIME_LIBRARIES = {
    "edu-runner-3d": ("express", "qrcode", "socket.io", "socket.io-client", "three", "@prisma/client"),
}
NOT_READY_MESSAGE = ("에듀런 3D 라이브러리가 아직 설치되지 않아 이 게임만 쓸 수 없습니다. "
                     "인터넷이 되는 상태에서 START.bat을 다시 실행하면 설치합니다.")


class GameRuntime:
    def __init__(self, root, secret, environment, protocol, client_context, scope_store=None, registry=None):
        self.root, self.secret, self.environment = Path(root), secret, environment
        self.protocol, self.client_context = protocol, client_context
        self.registry = registry if registry is not None else GameRegistry(self.root)

        all_keys = set(GAMES.keys()) | set(self.registry.keys())
        self.states = {key: {"proc": None, "instance": None, "scope": None,
                            "started": None, "events": deque(maxlen=50),
                            "instance_token": None} for key in all_keys}
        self.locks = {key: threading.RLock() for key in all_keys}
        self.closed = False
        self.windows_children = None
        self.children_lock = threading.Lock()
        self.scope_store = scope_store
        if scope_store:
            for key, scope in scope_store.load(allowed_keys=all_keys).items():
                if key in self.states:
                    self.states[key]['scope'] = scope

    def note_student(self, key, delta=0):
        """Gateway hook (P4 overview): last student request and open live relays per game."""
        state = self.states.get(key)
        if state is None:
            return
        with self.children_lock:
            state["student_seen"] = time.monotonic()
            state["live_students"] = max(0, state.get("live_students", 0) + delta)

    def _ensure_game(self, key):
        if key not in self.states and ((self.registry and key in self.registry) or key in GAMES):
            self.states[key] = {"proc": None, "instance": None, "scope": None,
                                "started": None, "events": deque(maxlen=50),
                                "instance_token": None}
            self.locks[key] = threading.RLock()

    def all_keys(self):
        keys = list(GAMES.keys())
        seen = set(keys)
        if self.registry:
            for k in sorted(self.registry.keys()):
                if k not in seen:
                    keys.append(k)
                    seen.add(k)
        for k in sorted(self.states.keys()):
            if k not in seen:
                keys.append(k)
                seen.add(k)
        return keys

    def _get_descriptor(self, key):
        if self.registry and key in self.registry:
            return self.registry[key]
        return None

    def event(self, key, action, outcome):
        self._ensure_game(key)
        if key in self.states:
            self.states[key]["events"].append({"time": time.time(), "action": action, "outcome": outcome})

    def occupied(self, key):
        self._ensure_game(key)
        desc = self._get_descriptor(key)
        if desc and desc.runtime_type == "static":
            return False
        port = GAMES[key].port if key in GAMES else (desc.port if desc else None)
        if not port:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=.2):
                return True
        except OSError:
            return False

    def ticket(self, key, role, method, path):
        self._ensure_game(key)
        state = self.states[key]
        return proxy_ticket(self.secret, key, state["instance"], state["scope"], role, method, path)

    def upstream_protocol(self, key):
        return 'http' if key in {'edu-runner-3d', 'eduworld-3d'} else self.protocol()

    @staticmethod
    def _static_entry_present(desc):
        """A static game is servable only while its entry file exists in its module folder."""
        return bool(desc.module_dir) and (Path(desc.module_dir) / desc.entry_file).is_file()

    def health(self, key):
        self._ensure_game(key)
        desc = self._get_descriptor(key)
        if desc and desc.runtime_type == "static":
            if self._static_entry_present(desc):
                return {"gameId": key, "status": "healthy"}
            return None

        state = self.states[key]
        proc = state["proc"]
        if proc is None or proc.poll() is not None:
            return None
        port = GAMES[key].port if key in GAMES else (desc.port if desc else None)
        if not port:
            return None
        health_path = (desc.health if desc else None) or "/api/health"
        try:
            headers = {"X-Classroom-Proxy": self.ticket(key, "health", "GET", health_path)}
            if state.get("instance_token"):
                headers["X-Classroom-Internal-Token"] = state["instance_token"]
            req = urllib.request.Request(f"{self.upstream_protocol(key)}://127.0.0.1:{port}{health_path}",
                headers=headers)
            with urllib.request.urlopen(req, timeout=.6, context=self.client_context()) as response:
                data = json.loads(response.read(65536))
            if data.get("gameId") == key and data.get("instance") == state["instance"]:
                return data
        except (OSError, ValueError):
            pass
        return None

    RESULTS_SCHEMA = "thinkgrow.game-results/1"
    RESULTS_LIMIT = 2 * 1024 * 1024

    def collect_results(self, key):
        """Asks a running server engine for its results export (plan 3.2).

        Static games have no server and so no results (plan decision 7)."""
        self._ensure_game(key)
        desc = self._get_descriptor(key)
        if desc and desc.runtime_type == "static":
            raise RuntimeErrorResponse("이 게임은 결과를 저장하지 않습니다. (정적 게임)", 409)
        state = self.states[key]
        proc = state["proc"]
        port = GAMES[key].port if key in GAMES else (desc.port if desc else None)
        if proc is None or proc.poll() is not None or not port:
            raise RuntimeErrorResponse("게임 서버가 켜져 있을 때만 결과를 가져올 수 있습니다.", 409)
        headers = {"X-Classroom-Proxy": self.ticket(key, "results", "GET", "/api/results")}
        if state.get("instance_token"):
            headers["X-Classroom-Internal-Token"] = state["instance_token"]
        req = urllib.request.Request(f"{self.upstream_protocol(key)}://127.0.0.1:{port}/api/results", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5, context=self.client_context()) as response:
                raw = response.read(self.RESULTS_LIMIT + 1)
        except urllib.error.HTTPError as error:
            raise RuntimeErrorResponse(f"게임이 결과 요청을 거절했습니다. (HTTP {error.code})", 502)
        except OSError:
            raise RuntimeErrorResponse("게임에서 결과를 받지 못했습니다.", 502)
        if len(raw) > self.RESULTS_LIMIT:
            raise RuntimeErrorResponse("게임 결과가 너무 큽니다.", 502)
        try:
            data = json.loads(raw)
        except ValueError:
            raise RuntimeErrorResponse("게임 결과 형식이 올바르지 않습니다.", 502)
        if (not isinstance(data, dict) or data.get("schema") != self.RESULTS_SCHEMA
                or data.get("gameId") != key or data.get("instance") != state["instance"]):
            raise RuntimeErrorResponse("게임 결과의 출처를 확인할 수 없습니다.", 502)
        return data

    def missing_libraries(self, key):
        """Names in RUNTIME_LIBRARIES[key] with no node_modules/<name>/package.json in the game's folder."""
        names = RUNTIME_LIBRARIES.get(key)
        if not names:
            return []
        desc = self._get_descriptor(key)
        folder = (desc.module_dir if desc and desc.module_dir else self.root / "교사용_프로그램" / key) / "node_modules"
        return [name for name in names if not (folder / name / "package.json").is_file()]

    def status(self, key):
        self._ensure_game(key)
        if key not in self.locks:
            raise RuntimeErrorResponse("게임 요청을 찾을 수 없습니다.", 404)
        with self.locks[key]:
            state = self.states[key]
            desc = self._get_descriptor(key)
            spec = GAMES.get(key)
            title = spec.title if spec else (desc.name if desc else key)
            port = spec.port if spec else (desc.port if desc else None)
            transport = spec.transport if spec else (desc.transport if desc else "http")

            if desc and desc.runtime_type == "static":
                h = self.health(key)
                teacher_path = f"/play/{key}{desc.teacher}" if desc.teacher else None
                student_path = f"/play/{key}{desc.student}"
                studio_path = f"/play/{key}{desc.studio}" if desc.studio else None
                return {"id": key, "title": title, "port": None, "transport": transport,
                        "is_builtin": bool(desc and desc.is_builtin),
                        "running": bool(h), "owned": True, "phase": "healthy" if h else "missing_entry",
                        "pid": None, "exitCode": None, "uptimeSeconds": None,
                        "healthMs": 0.1, "metrics": {"rssBytes": None, "cpuSeconds": None},
                        "scope": state["scope"], "roomCode": None,
                        "teacherPath": teacher_path, "studentPath": student_path,
                        "studioPath": studio_path, "events": list(state["events"])}

            proc = state["proc"]
            alive = proc is not None and proc.poll() is None
            began = time.monotonic()
            health = self.health(key)
            elapsed = round((time.monotonic() - began) * 1000, 2)
            occupied = self.occupied(key) if not alive else False
            phase = "healthy" if health else "unhealthy" if alive else "port_conflict" if occupied else "stopped"
            missing = [] if alive else self.missing_libraries(key)
            if missing:
                phase = "not_ready"
            teacher_rel = spec.teacher if spec else (desc.teacher if desc else "/teacher/")
            student_rel = spec.student if spec else (desc.student if desc else "/student/")
            studio_rel = "/studio" if (key == "pico" or (desc and desc.studio)) else None
            return {"id": key, "title": title, "port": port, "transport": transport,
                    "is_builtin": bool(desc and desc.is_builtin),
                    "running": bool(health), "owned": alive, "phase": phase,
                    "pid": proc.pid if alive else None, "exitCode": proc.poll() if proc and not alive else None,
                    "uptimeSeconds": round(time.monotonic() - state["started"], 2) if (alive and state["started"]) else None,
                    "healthMs": elapsed, "metrics": process_metrics(proc), "scope": state["scope"],
                    "roomCode": health.get("roomCode") if health else None,
                    "teacherPath": f"/play/{key}{teacher_rel}" if teacher_rel else None,
                    "studentPath": f"/play/{key}{student_rel}",
                    "studioPath": f"/play/{key}{studio_rel}" if studio_rel else None,
                    "missingLibraries": missing,
                    "events": list(state["events"])}

    def statuses(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            return list(pool.map(self.status, self.all_keys()))

    def start(self, key, scope=None):
        self._ensure_game(key)
        if key not in self.locks:
            raise RuntimeErrorResponse("게임 요청을 찾을 수 없습니다.", 404)
        with self.locks[key]:
            if self.closed:
                raise RuntimeErrorResponse("서버 종료 중에는 게임을 시작할 수 없습니다.", 503)
            state = self.states[key]
            desc = self._get_descriptor(key)
            spec = GAMES.get(key)

            # Static module fast path
            if desc and desc.runtime_type == "static":
                if not self._static_entry_present(desc):
                    # Refuse before saving any class link so students are never sent to a 404.
                    self.event(key, "start", "missing_entry")
                    raise RuntimeErrorResponse("게임 파일을 찾을 수 없습니다. 모듈을 다시 설치해 주세요.", 503)
                if state["scope"] is not None and state["scope"] != scope:
                    raise RuntimeErrorResponse("기존 담당 교사가 학급 연결을 해제해야 합니다.")
                state["scope"] = scope
                if self.scope_store and scope is not None:
                    try:
                        self.scope_store.save(key, scope)
                    except sqlite3.Error:
                        raise RuntimeErrorResponse('학급 연결 저장에 실패했습니다. 기존 자료는 변경하지 않습니다.', 503)
                self.event(key, "start", "healthy")
                return self.status(key)

            # Server process module handling
            # A stopped class reservation remains until its owner explicitly releases it.
            if state["scope"] is not None and state["scope"] != scope:
                raise RuntimeErrorResponse("기존 담당 교사가 학급 연결을 해제해야 합니다.")
            if state["proc"] and state["proc"].poll() is None:
                if state["scope"] != scope:
                    raise RuntimeErrorResponse("실행 중인 게임의 학급을 변경할 수 없습니다.")
                if self.health(key):
                    return self.status(key)
                raise RuntimeErrorResponse("실행 중이지만 응답하지 않습니다. 종료 후 다시 시작해 주세요.", 503)
            if self.occupied(key):
                self.event(key, "start", "port_conflict")
                raise RuntimeErrorResponse("다른 프로그램이 게임 포트를 사용 중입니다. 자동 종료하지 않습니다.")

            if desc and desc.module_dir:
                cwd = desc.module_dir
                entry_file = desc.entry_file
            else:
                cwd = self.root / "교사용_프로그램" / key
                entry_file = "server.js"

            if not (cwd / entry_file).is_file():
                raise RuntimeErrorResponse("게임 실행 파일이 없습니다.", 503)
            if self.missing_libraries(key):
                # Refuse before a port, class link or child process is made.
                self.event(key, "start", "not_ready")
                raise RuntimeErrorResponse(NOT_READY_MESSAGE, 503)

            port = spec.port if spec else (desc.port if desc else None)
            if not port and desc and desc.runtime_type in ("node_builtin", "node_packaged") and self.registry:
                try:
                    port = self.registry.port_pool.get_port(key)
                    desc.port = port
                except OSError:
                    raise RuntimeErrorResponse("게임 서버용 포트를 확보할 수 없습니다. 잠시 후 다시 시도해 주세요.", 503)
            if not port or not isinstance(port, int):
                raise RuntimeErrorResponse("게임 포트 설정이 올바르지 않습니다.", 503)
            if spec:
                if port != spec.port:
                    raise RuntimeErrorResponse("허용되지 않은 게임 포트 설정입니다.", 403)
            elif not (8100 <= port <= 8900):
                raise RuntimeErrorResponse("허용되지 않은 게임 포트 대역입니다.", 403)

            state["instance"] = secrets.token_hex(16)
            state["instance_token"] = secrets.token_hex(16)
            if self.scope_store and scope is not None:
                try:
                    self.scope_store.save(key, scope)
                except sqlite3.Error:
                    raise RuntimeErrorResponse('학급 연결 저장에 실패했습니다. 기존 자료는 변경하지 않습니다.', 503)
            state["scope"] = scope

            is_legacy = (key in GAMES) or (desc and desc.is_builtin)
            if is_legacy:
                env = dict(self.environment())
                env['CLASSROOM_AUTH_SECRET'] = self.secret
                env.update(CLASSROOM_GAME_ID=key, CLASSROOM_GAME_INSTANCE=state["instance"],
                           CLASSROOM_GAME_SCOPE=json.dumps(scope, separators=(",", ":")), CLASSROOM_MANAGED_CHILD='1')
                if key == "pico":
                    env["PICO_PORT"] = str(port)
                if key == "edu-runner-3d":
                    env["NODE_ENV"] = "production" if self.protocol() == "https" else "development"
                env["PORT"] = str(port)
                env["CLASSROOM_GAME_PORT"] = str(port)
                env["CLASSROOM_INSTANCE_TOKEN"] = state["instance_token"]
                env["CLASSROOM_GAME_DATA_DIR"] = str(self.root / "서버" / "data" / "modules" / key)
            else:
                # Stripped environment whitelist for new installed modules
                env = {
                    "PORT": str(port),
                    "CLASSROOM_GAME_PORT": str(port),
                    "CLASSROOM_GAME_ID": key,
                    "CLASSROOM_GAME_INSTANCE": state["instance"],
                    "CLASSROOM_GAME_SCOPE": json.dumps(scope, separators=(",", ":")) if scope else "",
                    "CLASSROOM_INSTANCE_TOKEN": state["instance_token"],
                    "CLASSROOM_MANAGED_CHILD": "1",
                    "CLASSROOM_GAME_DATA_DIR": str(self.root / "서버" / "data" / "modules" / key),
                }
                for v in ("PATH", "SYSTEMROOT", "TEMP", "TMP"):
                    if v in os.environ:
                        env[v] = os.environ[v]

            try:
                # Do not create an unowned child when Windows job setup fails.
                with self.children_lock:
                    if os.name == 'nt' and self.windows_children is None:
                        self.windows_children = WindowsChildren()
                state["proc"] = subprocess.Popen(["node", str(cwd / entry_file)], cwd=cwd, env=env,
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                if os.name == 'nt' and isinstance(getattr(state['proc'],'_handle',None),int):
                    try:
                        self.windows_children.assign(state['proc'])
                    except OSError:
                        self._stop(key)
                        raise
            except OSError:
                self.event(key, "start", "launch_failed")
                raise RuntimeErrorResponse("Node.js 실행 환경을 확인해 주세요.", 503)
            state["started"] = time.monotonic()
            state["student_seen"] = None
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and state["proc"].poll() is None:
                if self.health(key):
                    self.event(key, "start", "healthy")
                    return self.status(key)
                time.sleep(.08)
            self.event(key, "start", "readiness_failed")
            self._stop(key)
            raise RuntimeErrorResponse("게임 준비 확인에 실패했습니다. 상태 기록을 확인해 주세요.", 503)

    def _stop(self, key):
        state = self.states[key]
        proc = state["proc"]
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()  # Only this exact Popen-owned child, never another port/PID.
                proc.wait(timeout=2)
        state["started"] = None
        if proc and proc.stdin:
            try:
                proc.stdin.close()
            except OSError:
                pass

    def stop(self, key):
        self._ensure_game(key)
        if key not in self.locks:
            raise RuntimeErrorResponse("게임 요청을 찾을 수 없습니다.", 404)
        with self.locks[key]:
            proc = self.states[key]['proc']
            if (proc is None or proc.poll() is not None) and self.occupied(key):
                self.event(key, "stop", "external_not_owned")
                raise RuntimeErrorResponse("직접 실행하지 않은 서버는 종료하지 않습니다.")
            try:
                self._stop(key)
            except (OSError, subprocess.TimeoutExpired):
                self.event(key, "stop", "failed")
                raise RuntimeErrorResponse("종료를 확인하지 못했습니다.", 503)
            self.event(key, "stop", "stopped")
            return self.status(key)

    def release(self, key):
        self._ensure_game(key)
        if key not in self.locks:
            raise RuntimeErrorResponse("게임 요청을 찾을 수 없습니다.", 404)
        with self.locks[key]:
            state = self.states[key]
            if state["proc"] and state["proc"].poll() is None:
                raise RuntimeErrorResponse("게임 종료 후 학급 연결을 해제해 주세요.")
            if self.scope_store and state['scope']:
                try:
                    self.scope_store.save(key, None)
                except sqlite3.Error:
                    raise RuntimeErrorResponse('학급 연결 해제 저장에 실패했습니다.', 503)
            state["scope"] = None
            self.event(key, "release", "released")
            return self.status(key)

    def close(self):
        # Set before acquiring per-game locks, so a queued start cannot create an orphan.
        self.closed = True
        for key in list(self.states.keys()):
            with self.locks[key]:
                try:
                    self._stop(key)
                except (OSError, subprocess.TimeoutExpired):
                    self.event(key, "shutdown", "failed")
        if self.windows_children:
            self.windows_children.close()

