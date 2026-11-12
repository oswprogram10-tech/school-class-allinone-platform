"""Server overview and housekeeping for class games (plan section 4, P4).

One background tick per minute, on top of GameRuntime (no new server layer):
- abnormal exit: an owned engine that exited without our stop is reported once;
- idle auto-close: a class-linked server game with no student traffic for 30 minutes
  is closed the same way as "수업 게임 종료" (save first; a failed save keeps it running);
- resource warnings: shown to the teacher, never acted on.
Student traffic comes from the 8000 gateway (``GameRuntime.note_student``), so engines
need no change.
"""
import os
import sys
import threading
import time
import traceback

from .class_signals import BOARD as CLASS_SIGNALS
from .game_runtime import RuntimeErrorResponse

IDLE_LIMIT = 30 * 60          # plan decision 5
TICK_SECONDS = 60
RETRY_AFTER = 10 * 60         # a failed auto-close save is retried this often, not every tick
GAME_MEMORY_WARN = 1536 * 1024 * 1024
GAME_CPU_WARN = 80.0          # percent of one core over the last tick
SYSTEM_MEMORY_WARN = 10.0     # percent of physical memory still available


def system_memory():
    """Best-effort ``(total, available)`` bytes of this PC, or ``None``."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class Status(ctypes.Structure):
                _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            status = Status()
            status.dwLength = ctypes.sizeof(status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return status.ullTotalPhys, status.ullAvailPhys
        info = {}
        with open("/proc/meminfo", encoding="ascii") as handle:
            for line in handle:
                name, value = line.split(":", 1)
                info[name] = int(value.split()[0]) * 1024
        return info["MemTotal"], info["MemAvailable"]
    except (OSError, ValueError, KeyError, AttributeError):
        return None


class GameSupervisor:
    def __init__(self, runtime, closer, clock=time.monotonic, memory=system_memory, idle_limit=IDLE_LIMIT):
        self.runtime, self.closer, self.clock, self.memory = runtime, closer, clock, memory
        self.idle_limit = idle_limit
        self.lock = threading.Lock()
        self.cpu = {}          # key -> (clock, cpuSeconds) from the previous tick
        self.cpu_percent = {}  # key -> percent of one core over the last tick
        self.abnormal = {}     # key -> {"at": epoch, "exitCode": int}
        self.auto_tried = {}   # key -> clock of the last failed auto-close
        self.thread = None

    # -- per-game facts ---------------------------------------------------------------
    def _static(self, key):
        desc = self.runtime._get_descriptor(key) if hasattr(self.runtime, "_get_descriptor") else None
        return bool(desc and desc.runtime_type == "static")

    def idle_seconds(self, key):
        """Seconds since the last student traffic (or the start), ``None`` when not running."""
        state = self.runtime.states[key]
        proc = state["proc"]
        if not proc or proc.poll() is not None or not state["started"]:
            return None
        if state.get("live_students", 0) > 0:
            return 0.0
        since = max(state["started"], state.get("student_seen") or 0)
        return max(0.0, self.clock() - since)

    # -- background tick --------------------------------------------------------------
    def tick(self):
        now = self.clock()
        for key in list(self.runtime.states):
            state = self.runtime.states[key]
            proc = state["proc"]
            if proc is not None and proc.poll() is not None and state["started"]:
                # Exited although nobody stopped it: report once, keep the scope for the teacher.
                with self.runtime.locks[key]:
                    if state["proc"] is proc and state["started"]:
                        state["started"] = None
                        self.runtime.event(key, "exit", "abnormal")
                        with self.lock:
                            self.abnormal[key] = {"at": int(time.time()), "exitCode": proc.poll()}
                        if state["scope"]:
                            # The game is gone for the students too: close their frames.
                            CLASS_SIGNALS.publish(state["scope"]["class_id"], "game_closed", key)
                continue
            if proc is None or proc.poll() is not None:
                with self.lock:
                    self.cpu.pop(key, None); self.cpu_percent.pop(key, None)
                continue
            with self.lock:
                self.abnormal.pop(key, None)
            self._measure(key, proc, now)
            if state["scope"] and not self._static(key):
                self._idle_close(key, now)

    def _measure(self, key, proc, now):
        from .game_runtime import process_metrics
        cpu = process_metrics(proc).get("cpuSeconds")
        with self.lock:
            previous = self.cpu.get(key)
            if cpu is not None:
                self.cpu[key] = (now, cpu)
                if previous and now > previous[0]:
                    self.cpu_percent[key] = round(max(0.0, cpu - previous[1]) / (now - previous[0]) * 100, 1)

    def _idle_close(self, key, now):
        idle = self.idle_seconds(key)
        if idle is None or idle < self.idle_limit:
            return
        tried = self.auto_tried.get(key)
        if tried is not None and now - tried < RETRY_AFTER:
            return
        with self.runtime.locks[key]:
            # Re-check under the lock: a teacher may have closed or restarted it meanwhile.
            idle = self.idle_seconds(key)
            if idle is None or idle < self.idle_limit or not self.runtime.states[key]["scope"]:
                return
            try:
                self.closer(self.runtime, key)
            except RuntimeErrorResponse:
                self.auto_tried[key] = now
                self.runtime.event(key, "auto_close", "save_failed")
                return
            self.auto_tried.pop(key, None)
            self.runtime.event(key, "auto_close", "closed_idle")

    # -- teacher view -----------------------------------------------------------------
    def overview(self, statuses, last_saved):
        """Rows for the games this teacher may see, plus warnings. ``last_saved(key, class_id)``."""
        games, warnings, total = [], [], 0
        for data in statuses:
            key = data["id"]
            state = self.runtime.states.get(key, {})
            scope = data.get("scope") if isinstance(data.get("scope"), dict) else None
            rss = (data.get("metrics") or {}).get("rssBytes")
            total += rss or 0
            with self.lock:
                cpu = self.cpu_percent.get(key)
                abnormal = self.abnormal.get(key)
            idle = self.idle_seconds(key) if key in self.runtime.states else None
            class_id = scope.get("class_id") if scope else None
            row = {"id": key, "title": data.get("title") or key, "running": bool(data.get("running")),
                   "phase": data.get("phase"), "classId": class_id, "static": self._static(key),
                   "liveStudents": state.get("live_students", 0) if data.get("owned") else 0,
                   "idleMinutes": None if idle is None else int(idle // 60),
                   "rssBytes": rss, "cpuPercent": cpu, "uptimeSeconds": data.get("uptimeSeconds"),
                   "lastSavedAt": last_saved(key, class_id) if class_id else None,
                   "abnormalExit": abnormal}
            games.append(row)
            if cpu is not None and cpu >= GAME_CPU_WARN:
                warnings.append({"kind": "cpu", "gameId": key, "message": f"{row['title']} 서버가 CPU를 많이 쓰고 있습니다 ({cpu:.0f}%)."})
            if abnormal:
                warnings.append({"kind": "exit", "gameId": key, "message": f"{row['title']} 서버가 예기치 않게 꺼졌습니다. 마지막 저장 이후 기록은 남아 있지 않습니다."})
        if total >= GAME_MEMORY_WARN:
            warnings.append({"kind": "memory", "gameId": None, "message": f"게임 서버들이 메모리를 {total / 1024 ** 3:.1f}GB 쓰고 있습니다. 쓰지 않는 게임을 꺼 주세요."})
        memory = self.memory()
        if memory and memory[0] and memory[1] / memory[0] * 100 < SYSTEM_MEMORY_WARN:
            warnings.append({"kind": "system_memory", "gameId": None, "message": f"이 PC의 남은 메모리가 {memory[1] / memory[0] * 100:.0f}%뿐입니다."})
        return {"games": games, "warnings": warnings, "idleLimitMinutes": self.idle_limit // 60,
                "gameMemoryBytes": total}

    # -- loop -------------------------------------------------------------------------
    def start(self, interval=TICK_SECONDS):
        def loop():
            while not getattr(self.runtime, "closed", False):
                time.sleep(interval)
                try:
                    self.tick()
                except Exception:  # never let housekeeping take the server down
                    traceback.print_exc(file=sys.stderr)
        self.thread = threading.Thread(target=loop, name="game-supervisor", daemon=True)
        self.thread.start()
        return self


SUPERVISOR = None


def install(runtime, closer):
    global SUPERVISOR
    SUPERVISOR = GameSupervisor(runtime, closer).start()
    return SUPERVISOR
