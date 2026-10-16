"""Owned lifecycle manager for the standalone Vote and Roulette Node.js server.
Never treated as a game; completely separated from GAMES registry and game runtime.
"""
import atexit
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time

class VoteRuntime:
    """Manages child Node.js process for anonymous voting and probability roulette."""

    def __init__(self, project_root, auth_secret, env_factory, protocol_fn, port=3100):
        self.project_root = Path(project_root).resolve()
        self.auth_secret = auth_secret
        self.env_factory = env_factory
        self.protocol_fn = protocol_fn
        self.port = port
        self.host = '127.0.0.1'
        self.proc = None
        self.lock = threading.RLock()
        self._windows_job = None
        self._init_windows_job()
        atexit.register(self.stop)

    def _init_windows_job(self):
        if os.name != 'nt':
            return
        try:
            import ctypes
            from ctypes import wintypes
            class Basic(ctypes.Structure):
                _fields_ = [
                    ('ProcessTime', ctypes.c_longlong), ('JobTime', ctypes.c_longlong),
                    ('LimitFlags', wintypes.DWORD), ('Minimum', ctypes.c_size_t),
                    ('Maximum', ctypes.c_size_t), ('Active', wintypes.DWORD),
                    ('Affinity', ctypes.c_size_t), ('Priority', wintypes.DWORD),
                    ('Scheduling', wintypes.DWORD)
                ]
            class Extended(ctypes.Structure):
                _fields_ = [
                    ('Basic', Basic), ('IO', ctypes.c_ulonglong * 6),
                    ('ProcessMemory', ctypes.c_size_t), ('JobMemory', ctypes.c_size_t),
                    ('PeakProcess', ctypes.c_size_t), ('PeakJob', ctypes.c_size_t)
                ]
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel.CreateJobObjectW.restype = wintypes.HANDLE
            kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
            kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
            kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            handle = kernel.CreateJobObjectW(None, None)
            info = Extended()
            info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if handle and kernel.SetInformationJobObject(handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
                self._windows_job = (kernel, handle)
        except Exception:
            self._windows_job = None

    def _assign_job(self, proc):
        if not self._windows_job or not proc:
            return
        try:
            kernel, handle = self._windows_job
            kernel.AssignProcessToJobObject(handle, int(proc._handle))
        except Exception:
            pass

    def is_running(self):
        with self.lock:
            if self.proc is None:
                return False
            if self.proc.poll() is not None:
                self.proc = None
                return False
            return True

    def health_check(self, timeout=2.0):
        try:
            conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
            conn.request('GET', '/vote/api/health')
            resp = conn.getresponse()
            body = resp.read()
            conn.close()
            if resp.status == 200:
                data = json.loads(body.decode('utf-8'))
                return data.get('status') == 'ok'
            return False
        except Exception:
            return False

    def start(self, wait_timeout=10.0):
        with self.lock:
            if self.is_running():
                if self.health_check(timeout=1.0):
                    return True
                self.stop()

            node = shutil.which('node')
            if not node:
                raise RuntimeError("Node.js executable not found in PATH")

            vote_dir = self.project_root / '교사용_프로그램' / 'vote'
            server_script = vote_dir / 'server.js'
            if not server_script.is_file():
                raise FileNotFoundError(f"Vote server script not found: {server_script}")

            env = dict(self.env_factory())
            custom_db_path = env.get('VOTE_DB_PATH')
            if not custom_db_path:
                custom_db_path = str(self.project_root / '서버' / 'data' / 'vote.sqlite3')
            Path(custom_db_path).parent.mkdir(parents=True, exist_ok=True)

            env.update({
                'VOTE_PORT': str(self.port),
                'CLASSROOM_AUTH_SECRET': self.auth_secret,
                'CLASSROOM_MANAGED_CHILD': '1',
                'VOTE_MANAGED': '1',
                'VOTE_DB_PATH': custom_db_path,
                'CLASSROOM_PROTOCOL': self.protocol_fn()
            })

            kwargs = {
                'cwd': str(vote_dir),
                'env': env,
                'stdin': subprocess.PIPE,
                'stdout': subprocess.PIPE,
                'stderr': subprocess.PIPE,
                'text': False
            }
            if os.name == 'nt':
                kwargs['creationflags'] = 0x08000000  # CREATE_NO_WINDOW

            self.proc = subprocess.Popen([node, str(server_script)], **kwargs)
            self._assign_job(self.proc)

            # Wait until the vote server responds to health checks
            deadline = time.monotonic() + wait_timeout
            while time.monotonic() < deadline:
                if self.proc.poll() is not None:
                    _, err = self.proc.communicate()
                    err_msg = err.decode('utf-8', errors='replace') if err else 'Process exited immediately'
                    self.proc = None
                    raise RuntimeError(f"Vote server failed to start: {err_msg}")
                if self.health_check(timeout=0.5):
                    return True
                time.sleep(0.15)

            # Check one last time
            if self.health_check(timeout=1.0):
                return True

            self.stop()
            raise TimeoutError(f"Vote server did not become healthy within {wait_timeout}s on port {self.port}")

    def stop(self):
        with self.lock:
            if self.proc is None:
                return
            proc = self.proc
            self.proc = None

            for stream in (proc.stdin, proc.stdout, proc.stderr):
                try:
                    if stream:
                        stream.close()
                except Exception:
                    pass

            try:
                proc.terminate()
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=1.0)
                except Exception:
                    pass

    def ensure_running(self):
        if not self.is_running() or not self.health_check(timeout=0.5):
            self.start()

    def status(self):
        running = self.is_running()
        healthy = self.health_check(timeout=0.5) if running else False
        return {
            'running': running,
            'healthy': healthy,
            'port': self.port,
            'pid': self.proc.pid if running else None
        }
