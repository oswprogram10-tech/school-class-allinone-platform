"""Module runtime abstraction: StaticGameModule and ProcessGameModule."""
from abc import ABC, abstractmethod
from collections import deque
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import threading
import time
from typing import Optional, Dict, Any
import urllib.request

from .game_registry import GameModuleDescriptor
from .game_ports import is_port_in_use
from .game_runtime import RuntimeErrorResponse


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


class BaseGameModule(ABC):
    """Abstract interface for all game modules."""

    def __init__(self, descriptor: GameModuleDescriptor):
        self.descriptor = descriptor
        self.id = descriptor.id
        self.lock = threading.RLock()
        self.events = deque(maxlen=50)
        self.scope: Optional[Dict[str, Any]] = None

    def event(self, action: str, outcome: str):
        self.events.append({"time": time.time(), "action": action, "outcome": outcome})

    @abstractmethod
    def start(self, scope: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        pass

    @abstractmethod
    def stop(self) -> Dict[str, Any]:
        pass

    @abstractmethod
    def release(self) -> Dict[str, Any]:
        pass

    @abstractmethod
    def health(self) -> Optional[Dict[str, Any]]:
        pass

    @abstractmethod
    def status(self) -> Dict[str, Any]:
        pass

    @abstractmethod
    def occupied(self) -> bool:
        pass


class StaticGameModule(BaseGameModule):
    """Runtime for static web games served directly by the web server (no backend process)."""

    def __init__(self, descriptor: GameModuleDescriptor):
        super().__init__(descriptor)

    def occupied(self) -> bool:
        return False

    def health(self) -> Optional[Dict[str, Any]]:
        if self.descriptor.module_dir:
            module_root = self.descriptor.runtime_dir or self.descriptor.module_dir
            entry = module_root / self.descriptor.entry_file
            if entry.is_file():
                return {"gameId": self.id, "status": "healthy"}
        return {"gameId": self.id, "status": "healthy"}

    def status(self) -> Dict[str, Any]:
        with self.lock:
            h = self.health()
            phase = "healthy" if h else "missing_entry"
            return {
                "id": self.id,
                "title": self.descriptor.name,
                "port": None,
                "transport": self.descriptor.transport,
                "running": bool(h),
                "owned": True,
                "phase": phase,
                "pid": None,
                "exitCode": None,
                "uptimeSeconds": None,
                "healthMs": 0.1,
                "metrics": {"rssBytes": None, "cpuSeconds": None},
                "scope": self.scope,
                "roomCode": None,
                "teacherPath": f"/play/{self.id}{self.descriptor.teacher}" if self.descriptor.teacher else None,
                "studentPath": f"/play/{self.id}{self.descriptor.student}",
                "studioPath": f"/play/{self.id}{self.descriptor.studio}" if self.descriptor.studio else None,
                "events": list(self.events),
            }

    def start(self, scope: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        with self.lock:
            if self.scope is not None and self.scope != scope:
                raise RuntimeErrorResponse("기존 담당 교사가 학급 연결을 해제해야 합니다.")
            self.scope = scope
            self.event("start", "healthy")
            return self.status()

    def stop(self) -> Dict[str, Any]:
        with self.lock:
            self.event("stop", "stopped")
            return self.status()

    def release(self) -> Dict[str, Any]:
        with self.lock:
            self.scope = None
            self.event("release", "released")
            return self.status()


class ProcessGameModule(BaseGameModule):
    """Runtime for process-based games running a Node/Python backend on a loopback port."""

    def __init__(self, descriptor: GameModuleDescriptor,
                 protocol_getter, client_context_getter,
                 windows_children_getter, secret: str = ""):
        super().__init__(descriptor)
        self.protocol_getter = protocol_getter
        self.client_context_getter = client_context_getter
        self.windows_children_getter = windows_children_getter
        self.secret = secret

        self.proc: Optional[subprocess.Popen] = None
        self.instance: Optional[str] = None
        self.instance_token: Optional[str] = None
        self.started: Optional[float] = None
        self.port: int = descriptor.port or 0

    def occupied(self) -> bool:
        if self.port <= 0:
            return False
        return is_port_in_use(self.port)

    def health(self) -> Optional[Dict[str, Any]]:
        if self.proc is None or self.proc.poll() is not None:
            return None
        health_path = self.descriptor.health or "/api/health"
        try:
            url = f"{'http' if self.id == 'eduworld-3d' else self.protocol_getter()}://127.0.0.1:{self.port}{health_path}"
            headers = {}
            if self.instance_token:
                headers["X-Classroom-Internal-Token"] = self.instance_token
            # Legacy ticket compatibility for built-in legacy engines
            if self.descriptor.is_builtin and self.secret:
                import base64, hashlib, hmac
                val = json.dumps({"game": self.id, "instance": self.instance, "scope": self.scope,
                                  "role": "health", "method": "GET", "path": health_path,
                                  "expires": int(time.time()) + 30}, separators=(",", ":"))
                enc = base64.urlsafe_b64encode(val.encode()).decode().rstrip("=")
                sig = hmac.new(self.secret.encode(), enc.encode(), hashlib.sha256).hexdigest()
                headers["X-Classroom-Proxy"] = f"{enc}.{sig}"

            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=0.6, context=self.client_context_getter()) as response:
                data = json.loads(response.read(65536))
            if data.get("gameId") == self.id and data.get("instance") == self.instance:
                return data
        except (OSError, ValueError):
            pass
        return None

    def status(self) -> Dict[str, Any]:
        with self.lock:
            alive = self.proc is not None and self.proc.poll() is None
            began = time.monotonic()
            h = self.health()
            elapsed = round((time.monotonic() - began) * 1000, 2)
            is_occ = self.occupied() if not alive else False
            phase = "healthy" if h else "unhealthy" if alive else "port_conflict" if is_occ else "stopped"

            return {
                "id": self.id,
                "title": self.descriptor.name,
                "port": self.port,
                "transport": self.descriptor.transport,
                "running": bool(h),
                "owned": alive,
                "phase": phase,
                "pid": self.proc.pid if alive else None,
                "exitCode": self.proc.poll() if self.proc and not alive else None,
                "uptimeSeconds": round(time.monotonic() - self.started, 2) if alive and self.started else None,
                "healthMs": elapsed,
                "metrics": process_metrics(self.proc),
                "scope": self.scope,
                "roomCode": h.get("roomCode") if h else None,
                "teacherPath": f"/play/{self.id}{self.descriptor.teacher}" if self.descriptor.teacher else None,
                "studentPath": f"/play/{self.id}{self.descriptor.student}",
                "studioPath": f"/play/{self.id}/studio" if (self.id == "pico" or self.descriptor.studio) else None,
                "events": list(self.events),
            }

    def start(self, scope: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        with self.lock:
            if self.scope is not None and self.scope != scope:
                raise RuntimeErrorResponse("기존 담당 교사가 학급 연결을 해제해야 합니다.")
            if self.proc and self.proc.poll() is None:
                if self.scope != scope:
                    raise RuntimeErrorResponse("실행 중인 게임의 학급을 변경할 수 없습니다.")
                if self.health():
                    return self.status()
                raise RuntimeErrorResponse("실행 중이지만 응답하지 않습니다. 종료 후 다시 시작해 주세요.", 503)

            if self.occupied():
                self.event("start", "port_conflict")
                raise RuntimeErrorResponse("다른 프로그램이 게임 포트를 사용 중입니다. 자동 종료하지 않습니다.")

            cwd = self.descriptor.module_dir
            cwd = self.descriptor.runtime_dir or cwd
            if not cwd or not (cwd / self.descriptor.entry_file).is_file():
                raise RuntimeErrorResponse("게임 실행 파일이 없습니다.", 503)

            self.instance = secrets.token_hex(16)
            self.instance_token = secrets.token_hex(16)
            self.scope = scope

            # Build sanitized environment whitelist (Phase 1 contract Section 3.6 & 4.2)
            env = {
                "PORT": str(self.port),
                "CLASSROOM_GAME_PORT": str(self.port),
                "CLASSROOM_GAME_ID": self.id,
                "CLASSROOM_GAME_INSTANCE": self.instance,
                "CLASSROOM_GAME_SCOPE": json.dumps(scope, separators=(",", ":")) if scope else "",
                "CLASSROOM_INSTANCE_TOKEN": self.instance_token,
                "CLASSROOM_MANAGED_CHILD": "1",
            }
            # Dedicated data directory
            module_root = self.descriptor.module_dir
            data_root = module_root.parents[1] if module_root else cwd.parents[1]
            data_dir = data_root / "data" / "modules" / self.id
            env["CLASSROOM_GAME_DATA_DIR"] = str(data_dir)

            # Minimal OS variables
            for var in ("PATH", "SYSTEMROOT", "TEMP", "TMP"):
                if var in os.environ:
                    env[var] = os.environ[var]

            # Legacy compatibility for built-in games only (Phase 5 will migrate them)
            if self.descriptor.is_builtin:
                if self.secret:
                    env["CLASSROOM_AUTH_SECRET"] = self.secret
                if self.id == "pico":
                    env["PICO_PORT"] = str(self.port)

            try:
                windows_children = self.windows_children_getter()
                cmd = ["node", str(cwd / self.descriptor.entry_file)]
                self.proc = subprocess.Popen(
                    cmd, cwd=cwd, env=env,
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                )
                if os.name == "nt" and windows_children and isinstance(getattr(self.proc, "_handle", None), int):
                    try:
                        windows_children.assign(self.proc)
                    except OSError:
                        self._stop()
                        raise
            except OSError:
                self.event("start", "launch_failed")
                raise RuntimeErrorResponse("Node.js 실행 환경을 확인해 주세요.", 503)

            self.started = time.monotonic()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and self.proc.poll() is None:
                if self.health():
                    self.event("start", "healthy")
                    return self.status()
                time.sleep(0.08)

            self.event("start", "readiness_failed")
            self._stop()
            raise RuntimeErrorResponse("게임 준비 확인에 실패했습니다. 상태 기록을 확인해 주세요.", 503)

    def _stop(self):
        proc = self.proc
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
        self.started = None
        if proc and proc.stdin:
            try:
                proc.stdin.close()
            except OSError:
                pass

    def stop(self) -> Dict[str, Any]:
        with self.lock:
            proc = self.proc
            if (proc is None or proc.poll() is not None) and self.occupied():
                self.event("stop", "external_not_owned")
                raise RuntimeErrorResponse("직접 실행하지 않은 서버는 종료하지 않습니다.")
            try:
                self._stop()
            except (OSError, subprocess.TimeoutExpired):
                self.event("stop", "failed")
                raise RuntimeErrorResponse("종료를 확인하지 못했습니다.", 503)
            self.event("stop", "stopped")
            return self.status()

    def release(self) -> Dict[str, Any]:
        with self.lock:
            if self.proc and self.proc.poll() is None:
                raise RuntimeErrorResponse("게임 종료 후 학급 연결을 해제해 주세요.")
            self.scope = None
            self.event("release", "released")
            return self.status()
