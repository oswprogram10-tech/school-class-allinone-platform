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
import urllib.request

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

    def load(self):
        if not self.path.is_file():
            return {}
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='game_runtime_scopes' AND type='table'").fetchone():
                return {}
            entries = {}
            for key, raw in db.execute('SELECT game_id,scope_json FROM game_runtime_scopes'):
                scope = json.loads(raw)
                if key not in GAMES or set(scope) != {'teacher_id', 'class_id'} or not all(isinstance(v,str) and v for v in scope.values()):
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

def proxy_ticket(secret, game_id, instance, scope, role, method, path):
    value = json.dumps({"game": game_id, "instance": instance, "scope": scope,
                        "role": role, "method": method, "path": path,
                        "expires": int(time.time()) + 30}, separators=(",", ":"))
    import base64
    encoded = base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")
    return encoded + "." + hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()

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

class GameRuntime:
    def __init__(self, root, secret, environment, protocol, client_context, scope_store=None):
        self.root, self.secret, self.environment = Path(root), secret, environment
        self.protocol, self.client_context = protocol, client_context
        self.states = {key: {"proc": None, "instance": None, "scope": None,
                            "started": None, "events": deque(maxlen=50)} for key in GAMES}
        self.locks = {key: threading.RLock() for key in GAMES}
        self.closed = False
        self.windows_children = None
        self.children_lock = threading.Lock()
        self.scope_store = scope_store
        if scope_store:
            for key, scope in scope_store.load().items():
                self.states[key]['scope'] = scope

    def event(self, key, action, outcome):
        self.states[key]["events"].append({"time": time.time(), "action": action, "outcome": outcome})

    def occupied(self, key):
        try:
            with socket.create_connection(("127.0.0.1", GAMES[key].port), timeout=.2):
                return True
        except OSError:
            return False

    def ticket(self, key, role, method, path):
        state = self.states[key]
        return proxy_ticket(self.secret, key, state["instance"], state["scope"], role, method, path)

    def health(self, key):
        state, spec = self.states[key], GAMES[key]
        proc = state["proc"]
        if proc is None or proc.poll() is not None:
            return None
        try:
            req = urllib.request.Request(f"{self.protocol()}://127.0.0.1:{spec.port}/api/health",
                headers={"X-Classroom-Proxy": self.ticket(key, "health", "GET", "/api/health")})
            with urllib.request.urlopen(req, timeout=.6, context=self.client_context()) as response:
                data = json.loads(response.read(65536))
            if data.get("gameId") == key and data.get("instance") == state["instance"]:
                return data
        except (OSError, ValueError):
            pass
        return None

    def status(self, key):
        with self.locks[key]:
            state, spec = self.states[key], GAMES[key]
            proc = state["proc"]
            alive = proc is not None and proc.poll() is None
            began = time.monotonic()
            health = self.health(key)
            elapsed = round((time.monotonic() - began) * 1000, 2)
            occupied = self.occupied(key) if not alive else False
            phase = "healthy" if health else "unhealthy" if alive else "port_conflict" if occupied else "stopped"
            return {"id": key, "title": spec.title, "port": spec.port, "transport": spec.transport,
                    "running": bool(health), "owned": alive, "phase": phase,
                    "pid": proc.pid if alive else None, "exitCode": proc.poll() if proc and not alive else None,
                    "uptimeSeconds": round(time.monotonic() - state["started"], 2) if alive else None,
                    "healthMs": elapsed, "metrics": process_metrics(proc), "scope": state["scope"],
                    "roomCode": health.get("roomCode") if health else None,
                    "teacherPath": f"/play/{key}{spec.teacher}", "studentPath": f"/play/{key}{spec.student}",
                    "studioPath": "/play/pico/studio" if key == "pico" else None,
                    "events": list(state["events"])}

    def statuses(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            return list(pool.map(self.status, GAMES))

    def start(self, key, scope=None):
        with self.locks[key]:
            if self.closed:
                raise RuntimeErrorResponse("서버 종료 중에는 게임을 시작할 수 없습니다.", 503)
            state, spec = self.states[key], GAMES[key]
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
            cwd = self.root / "교사용_프로그램" / key
            if not (cwd / "server.js").is_file():
                raise RuntimeErrorResponse("게임 실행 파일이 없습니다.", 503)
            state["instance"] = secrets.token_hex(16)
            if self.scope_store and scope is not None:
                try:
                    self.scope_store.save(key, scope)
                except sqlite3.Error:
                    raise RuntimeErrorResponse('학급 연결 저장에 실패했습니다. 기존 자료는 변경하지 않습니다.', 503)
            state["scope"] = scope
            env = dict(self.environment())
            env['CLASSROOM_AUTH_SECRET'] = self.secret
            env.update(CLASSROOM_GAME_ID=key, CLASSROOM_GAME_INSTANCE=state["instance"],
                       CLASSROOM_GAME_SCOPE=json.dumps(scope, separators=(",", ":")), CLASSROOM_MANAGED_CHILD='1')
            # Enforce registry ports, rather than inherited developer overrides.
            if key == "pico":
                env["PICO_PORT"] = str(spec.port)
            try:
                # Do not create an unowned child when Windows job setup fails.
                with self.children_lock:
                    if os.name == 'nt' and self.windows_children is None:
                        self.windows_children = WindowsChildren()
                state["proc"] = subprocess.Popen(["node", str(cwd / "server.js")], cwd=cwd, env=env,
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
            proc.stdin.close()

    def stop(self, key):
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
        for key in GAMES:
            with self.locks[key]:
                try:
                    self._stop(key)
                except (OSError, subprocess.TimeoutExpired):
                    self.event(key, "shutdown", "failed")
        if self.windows_children:
            self.windows_children.close()

