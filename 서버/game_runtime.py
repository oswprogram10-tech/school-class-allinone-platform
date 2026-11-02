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

from .game_registry import GameRegistry, GameModuleDescriptor
from .game_manifest import load_and_validate_manifest, ManifestError
from .game_crypto import compute_package_digest, PackageIntegrityError
from .game_checkpoints import GameCheckpointStore, CheckpointError, StaleCheckpointError, MAX_CHECKPOINT_BYTES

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

def proxy_ticket(secret, game_id, instance, scope, role, method, path, expires=None, *, actor_id=None, display_name=None):
    exp = int(expires) if expires is not None else int(time.time()) + 30
    claim = {"game": game_id, "instance": instance, "scope": scope,
             "role": role, "method": method, "path": path, "expires": exp}
    if actor_id is not None:
        if not isinstance(actor_id, str) or not actor_id or len(actor_id) > 200:
            raise RuntimeErrorResponse("게임 사용자 신원이 올바르지 않습니다.", 403)
        claim.update(actor_id=actor_id, display_name=str(display_name or role)[:40])
    value = json.dumps(claim, separators=(",", ":"))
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
    if payload.get("role") not in ("teacher", "student", "health"):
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

class GameRuntime:
    def __init__(self, root, secret, environment, protocol, client_context, scope_store=None, registry=None,
                 checkpoint_store=None, data_root=None, checkpoint_interval=5):
        self.root, self.secret, self.environment = Path(root), secret, environment
        self.protocol, self.client_context = protocol, client_context
        self.registry = registry if registry is not None else GameRegistry(self.root)

        # New hosts can explicitly select an empty registry. Legacy launchers retain
        # their existing catalog; an empty install must not resurrect built-in games.
        self.include_legacy = getattr(self.registry, "load_builtins", True)
        all_keys = (set(GAMES.keys()) if self.include_legacy else set()) | set(self.registry.keys())
        self.states = {key: {"proc": None, "instance": None, "scope": None,
                            "started": None, "events": deque(maxlen=50),
                            "instance_token": None} for key in all_keys}
        self.locks = {key: threading.RLock() for key in all_keys}
        self.checkpoint_store = checkpoint_store
        self.data_root = Path(data_root) if data_root is not None else self.root / "서버" / "data" / "modules"
        self.checkpoint_interval = max(1, checkpoint_interval)
        self.checkpoint_stop = threading.Event()
        self.checkpoint_thread = None
        self.closed = False
        self.windows_children = None
        self.children_lock = threading.Lock()
        self.scope_store = scope_store
        if scope_store:
            for key, scope in scope_store.load(allowed_keys=all_keys).items():
                if key in self.states:
                    self.states[key]['scope'] = scope

    def _ensure_game(self, key):
        if key not in self.states and ((self.registry and key in self.registry) or (self.include_legacy and key in GAMES)):
            self.states[key] = {"proc": None, "instance": None, "scope": None,
                                "started": None, "events": deque(maxlen=50),
                                "instance_token": None}
            self.locks[key] = threading.RLock()

    def all_keys(self):
        keys = list(GAMES.keys()) if self.include_legacy else []
        seen = set(keys)
        if self.registry:
            for k in sorted(self.registry.keys()):
                if k not in seen:
                    keys.append(k)
                    seen.add(k)
        for k in sorted(self.states.keys()):
            proc = self.states[k].get("proc")
            if k not in seen and (self.include_legacy or (proc is not None and proc.poll() is None)):
                keys.append(k)
                seen.add(k)
        return keys

    def _get_descriptor(self, key):
        if self.registry and key in self.registry:
            return self.registry[key]
        return None

    def _legacy_spec(self, key):
        desc = self._get_descriptor(key)
        return GAMES.get(key) if self.include_legacy and (desc is None or desc.is_builtin) else None

    def _installed_release_data_dir(self, desc, scope):
        """Revalidate executable bytes and isolate new module data without moving legacy DBs."""
        try:
            verified = load_and_validate_manifest(desc.module_dir / "manifest.json",
                module_dir=desc.module_dir, is_builtin=False,
                trusted_keys=getattr(self.registry, "trusted_keys", None))
            if verified != desc.manifest:
                raise ManifestError("등록된 게임 버전 정보가 바뀌었습니다. 목록을 새로 불러와 주세요.")
            artifact = (verified.get("artifacts") or {}).get("windows_local_server")
            if artifact:
                from .game_artifact_runtime import verify_extracted_windows_server
                if not desc.runtime_dir or not verify_extracted_windows_server(desc.module_dir, verified, desc.runtime_dir):
                    raise ManifestError("분리된 서버 실행 파일이 서명된 Windows artifact와 다릅니다.")
            signature = json.loads((desc.module_dir / "package.sig").read_text(encoding="utf-8"))
            digest_bytes = bytes.fromhex(signature["package_digest"])
            if len(digest_bytes) != 32:
                raise ManifestError("설치된 패키지 서명 다이제스트 형식이 올바르지 않습니다.")
            digest = digest_bytes.hex()
        except (ManifestError, PackageIntegrityError, OSError, ValueError) as error:
            raise RuntimeErrorResponse("설치된 게임의 서명·내용을 확인하지 못했습니다. 원본을 보존하고 시작을 중단합니다.", 503) from error
        scope_digest = hashlib.sha256(json.dumps(scope, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        legacy_data_dir = self.data_root / desc.id / desc.version / digest / scope_digest
        # Preserve existing classroom data at the historical path.
        if legacy_data_dir.is_dir() and any(legacy_data_dir.iterdir()):
            return legacy_data_dir

        # Keep Windows SQLite paths below MAX_PATH by hashing release and scope identity.
        compact_digest = hashlib.sha256(json.dumps(
            {"game_id": desc.id, "version": desc.version, "package_sha256": digest, "scope": scope},
            sort_keys=True, separators=(",", ":")
        ).encode()).hexdigest()
        return self.data_root / "v1" / desc.id / compact_digest

    def event(self, key, action, outcome):
        self._ensure_game(key)
        if key in self.states:
            self.states[key]["events"].append({"time": time.time(), "action": action, "outcome": outcome})

    def occupied(self, key):
        self._ensure_game(key)
        desc = self._get_descriptor(key)
        if desc and desc.runtime_type == "static":
            return False
        spec = self._legacy_spec(key)
        port = spec.port if spec else (desc.port if desc else None)
        if not port:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=.2):
                return True
        except OSError:
            return False

    def ticket(self, key, role, method, path, *, actor=None):
        self._ensure_game(key)
        state = self.states[key]
        desc = self._get_descriptor(key)
        managed = (desc and not desc.is_builtin and
                   desc.manifest.get("runtime", {}).get("managed_state") == "thinkgrow.local-state/1")
        secret = state["instance_token"] if managed else self.secret
        if actor is not None and (not isinstance(actor, dict) or actor.get("role") != role):
            raise RuntimeErrorResponse("게임 사용자 역할이 일치하지 않습니다.", 403)
        return proxy_ticket(secret, key, state["instance"], state["scope"], role, method, path,
                            actor_id=str(actor["id"]) if actor and actor.get("id") is not None else None,
                            display_name=actor.get("display_name") or actor.get("name") if actor else None)

    def upstream_protocol(self, key):
        desc = self._get_descriptor(key)
        if desc and not desc.is_builtin and desc.manifest.get("runtime", {}).get("managed_state") == "thinkgrow.local-state/1":
            return 'http'  # TLS terminates at the owning app; no certificate/key reaches the module.
        return 'http' if key in {'edu-runner-3d', 'eduworld-3d'} else self.protocol()

    def health(self, key, *, during_start=False):
        self._ensure_game(key)
        desc = self._get_descriptor(key)
        if desc and desc.runtime_type == "static":
            if desc.module_dir:
                entry = desc.module_dir / desc.entry_file
                if entry.is_file():
                    return {"gameId": key, "status": "healthy"}
            return {"gameId": key, "status": "healthy"}

        state = self.states[key]
        if state.get("restoring") and not during_start:
            return None
        proc = state["proc"]
        if proc is None or proc.poll() is not None:
            return None
        spec = self._legacy_spec(key)
        port = spec.port if spec else (desc.port if desc else None)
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

    def _checkpoint_supported(self, key):
        desc = self._get_descriptor(key)
        if self.checkpoint_store is None:
            return False
        if desc and not desc.is_builtin:
            return desc.manifest.get("runtime", {}).get("managed_state") == "thinkgrow.local-state/1"
        return key in {"alley8", "donut", "pico", "edu-runner-3d"}

    def _checkpoint_revision(self, key, cwd, entry_file, desc):
        if desc and not desc.is_builtin:
            return compute_package_digest(cwd).hex()
        digest = hashlib.sha256()
        digest.update(json.dumps(desc.manifest if desc else {"id": key}, sort_keys=True).encode())
        for path in (cwd / entry_file, self.root / "서버" / "game_worker.js", self.root / "서버" / "game_state.js"):
            digest.update(path.read_bytes())
        for relative in ("public/js/game-rules.js", "package-lock.json", "prisma/schema.prisma"):
            path = cwd / relative
            if path.is_file():
                digest.update(path.read_bytes())
        return digest.hexdigest()

    def _checkpoint_request(self, key, action, value=None):
        desc = self._get_descriptor(key)
        spec = self._legacy_spec(key)
        port = spec.port if spec else desc.port
        body = json.dumps(value or {}, ensure_ascii=False, allow_nan=False).encode()
        if len(body) > MAX_CHECKPOINT_BYTES:
            raise CheckpointError("게임 저장 상태가 허용 크기를 넘었습니다.")
        req = urllib.request.Request(
            f"{self.upstream_protocol(key)}://127.0.0.1:{port}/__thinkgrow_runtime/{action}",
            data=body, method="POST", headers={"Content-Type": "application/json",
                "X-Classroom-Internal-Token": self.states[key]["instance_token"]})
        with urllib.request.urlopen(req, timeout=4, context=self.client_context()) as response:
            raw = response.read(MAX_CHECKPOINT_BYTES + 1)
        if len(raw) > MAX_CHECKPOINT_BYTES:
            raise CheckpointError("게임 저장 상태가 허용 크기를 넘었습니다.")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise CheckpointError("게임 저장 응답 형식이 올바르지 않습니다.")
        return value

    def checkpoint(self, key):
        """Persist only the current owned process; checkpoint errors retain the prior copy."""
        with self.locks[key]:
            state = self.states[key]
            if (not state.get("checkpoint_ready") or not state.get("proc")
                    or state["proc"].poll() is not None):
                return False
            value = self._checkpoint_request(key, "snapshot")
            self.checkpoint_store.save(key, state["scope"], state["checkpoint_revision"],
                                       state["checkpoint_generation"], value)
            self.event(key, "checkpoint", "saved")
            return True

    def _start_checkpoint_loop(self):
        with self.children_lock:
            if self.checkpoint_thread is not None:
                return
            def tick():
                while not self.checkpoint_stop.wait(self.checkpoint_interval):
                    for key in list(self.states):
                        if self.closed:
                            return
                        if not self._checkpoint_supported(key):
                            continue
                        try:
                            self.checkpoint(key)
                        except StaleCheckpointError:
                            self.event(key, "checkpoint", "ownership_lost")
                            with self.locks[key]:
                                self._stop(key)
                        except Exception:
                            self.event(key, "checkpoint", "failed")
            self.checkpoint_thread = threading.Thread(target=tick, daemon=True, name="game-checkpoints")
            self.checkpoint_thread.start()

    def status(self, key):
        self._ensure_game(key)
        if key not in self.locks:
            raise RuntimeErrorResponse("게임 요청을 찾을 수 없습니다.", 404)
        with self.locks[key]:
            state = self.states[key]
            desc = self._get_descriptor(key)
            spec = self._legacy_spec(key)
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
                        "running": bool(h), "owned": True, "phase": "healthy" if h else "stopped",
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
                    "events": list(state["events"])}

    def statuses(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            return list(pool.map(self.status, self.all_keys()))

    def start(self, key, scope=None):
        if not ((self.registry and key in self.registry) or (self.include_legacy and key in GAMES)):
            raise RuntimeErrorResponse("설치된 게임을 찾을 수 없습니다.", 404)
        self._ensure_game(key)
        if key not in self.locks:
            raise RuntimeErrorResponse("게임 요청을 찾을 수 없습니다.", 404)
        with self.locks[key]:
            if self.closed:
                raise RuntimeErrorResponse("서버 종료 중에는 게임을 시작할 수 없습니다.", 503)
            state = self.states[key]
            desc = self._get_descriptor(key)
            spec = self._legacy_spec(key)

            # Static module fast path
            if desc and desc.runtime_type == "static":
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

            # Never trust a stale registry signature when starting installed code.
            installed_data_dir = None
            if desc and not desc.is_builtin:
                if desc.permissions.get("scope_required") and (not isinstance(scope, dict)
                        or not scope.get("teacher_id") or not scope.get("class_id")):
                    raise RuntimeErrorResponse("이 설치 게임은 담당 학급을 선택한 뒤 실행해야 합니다.", 400)
                installed_data_dir = self._installed_release_data_dir(desc, scope)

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
                cwd = desc.runtime_dir or desc.module_dir
                entry_file = desc.entry_file
            else:
                cwd = self.root / "교사용_프로그램" / key
                entry_file = "server.js"

            if not (cwd / entry_file).is_file():
                raise RuntimeErrorResponse("게임 실행 파일이 없습니다.", 503)

            port = spec.port if spec else (desc.port if desc else None)
            if not port and desc and desc.runtime_type in ("node_builtin", "node_packaged") and self.registry:
                try:
                    port = self.registry.port_pool.get_port(key, legacy=bool(desc.is_builtin))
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

            saved_state = None
            state["checkpoint_ready"] = False
            state["restoring"] = self._checkpoint_supported(key)
            if state["restoring"]:
                try:
                    revision = self._checkpoint_revision(key, cwd, entry_file, desc)
                    generation, saved_state = self.checkpoint_store.claim(key, scope, revision)
                    state.update(checkpoint_revision=revision, checkpoint_generation=generation)
                except (CheckpointError, OSError, sqlite3.Error, ValueError):
                    state["restoring"] = False
                    raise RuntimeErrorResponse("게임 저장 상태를 확인하지 못했습니다. 기존 상태를 보존하고 시작을 중단합니다.", 503)
            state["instance"] = secrets.token_hex(16)
            state["instance_token"] = secrets.token_hex(16)
            if self.scope_store and scope is not None:
                try:
                    self.scope_store.save(key, scope)
                except sqlite3.Error:
                    raise RuntimeErrorResponse('학급 연결 저장에 실패했습니다. 기존 자료는 변경하지 않습니다.', 503)
            state["scope"] = scope

            is_legacy = bool(spec or (desc and desc.is_builtin))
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
                env["CLASSROOM_GAME_DATA_DIR"] = str(self.data_root / key)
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
                    "CLASSROOM_GAME_DATA_DIR": str(installed_data_dir),
                }
                for v in ("PATH", "SYSTEMROOT", "TEMP", "TMP"):
                    if v in os.environ:
                        env[v] = os.environ[v]

            host_mapping_file = self.root / "서버" / "data" / "resource_packs" / "mappings" / f"{key}.asset_manifest.json"
            if host_mapping_file.is_file():
                env["CLASSROOM_GAME_ASSET_MANIFEST"] = str(host_mapping_file.resolve())
            elif (cwd / "asset_manifest.json").is_file():
                env["CLASSROOM_GAME_ASSET_MANIFEST"] = str((cwd / "asset_manifest.json").resolve())
            resource_packs_data_dir = self.root / "서버" / "data" / "resource_packs"
            if resource_packs_data_dir.is_dir():
                env["CLASSROOM_GAME_ASSET_DIR"] = str(resource_packs_data_dir.resolve())

            try:
                # Do not create an unowned child when Windows job setup fails.
                with self.children_lock:
                    if os.name == 'nt' and self.windows_children is None:
                        self.windows_children = WindowsChildren()
                command = (["node", str(self.root / "서버" / "game_worker.js"), key]
                           if is_legacy and key in {"alley8", "donut", "pico", "edu-runner-3d", "eduworld-3d"}
                           else ["node", str(cwd / entry_file)])
                state["proc"] = subprocess.Popen(command, cwd=cwd, env=env,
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
                if self.health(key, during_start=True):
                    if state.get("restoring"):
                        try:
                            if saved_state is not None:
                                response = self._checkpoint_request(key, "restore", saved_state)
                                if response.get("restored") is not True:
                                    raise CheckpointError("복원 응답을 확인할 수 없습니다.")
                                self.event(key, "restore", "restored")
                            state["checkpoint_ready"] = True
                            state["restoring"] = False
                            self.checkpoint(key)
                            self._start_checkpoint_loop()
                        except Exception:
                            state["checkpoint_ready"] = False
                            self._stop(key)
                            raise RuntimeErrorResponse("게임 진행 상태를 복원하지 못했습니다. 원본 저장 상태를 보존했습니다.", 503)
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
            if state.get("checkpoint_ready"):
                try:
                    self.checkpoint(key)
                except Exception:
                    self.event(key, "checkpoint", "failed")
            state["checkpoint_ready"] = False
            state["restoring"] = False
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
        self.checkpoint_stop.set()
        for key in list(self.states.keys()):
            with self.locks[key]:
                try:
                    self._stop(key)
                except (OSError, subprocess.TimeoutExpired):
                    self.event(key, "shutdown", "failed")
        if self.checkpoint_thread:
            self.checkpoint_thread.join(timeout=5)
        if self.windows_children:
            self.windows_children.close()

