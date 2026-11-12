"""Class signal board: tells logged-in student devices to open or close a class game.

Contract shared with the online version (plan section 3.3):
``{seq, kind, game_id, run, title, path}`` per class, where ``kind`` is
``game_open`` | ``game_closing`` | ``game_closed``. ``seq`` only grows, so a
device reacts once per change. The board lives in memory: a teacher-PC restart
stops every game, so there is nothing to reopen afterwards.
"""
import itertools
import threading
import time

KINDS = {"game_open", "game_closing", "game_closed"}


class ClassSignalBoard:
    def __init__(self):
        self._lock = threading.Lock()
        self._signals = {}
        self._seq = itertools.count(1)
        self._run = itertools.count(1)

    def publish(self, class_id, kind, game_id, title=None, path=None, run=None):
        if kind not in KINDS or not class_id or not game_id:
            raise ValueError("invalid class signal")
        with self._lock:
            current = self._signals.get(class_id)
            if kind == "game_open":
                run = run or f"{game_id}-{next(self._run)}"
            else:
                # Only close the game that is actually open (or closing) for this class.
                if not current or current["game_id"] != game_id or current["kind"] == "game_closed":
                    return None
                run, title, path = current["run"], title or current["title"], path or current["path"]
            signal = {"seq": next(self._seq), "kind": kind, "game_id": game_id, "run": run,
                      "title": title or game_id, "path": path, "at": int(time.time())}
            self._signals[class_id] = signal
            return dict(signal)

    def latest(self, class_ids):
        """Newest signal among the given classes, or an empty signal."""
        with self._lock:
            found = [self._signals[c] for c in class_ids if c in self._signals]
        if not found:
            return {"seq": 0, "kind": None}
        newest = max(found, key=lambda s: s["seq"])
        return {k: v for k, v in newest.items() if k != "at"}

    def current(self, class_id):
        with self._lock:
            signal = self._signals.get(class_id)
            return dict(signal) if signal else None

    def clear(self):
        with self._lock:
            self._signals.clear()


BOARD = ClassSignalBoard()
