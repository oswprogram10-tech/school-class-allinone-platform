"""Saved game results on the teacher PC (plan 3.2, P3).

An additive table only: it never changes essay records, assessment tables or
game scopes. Each row is one export taken from a running server engine for one
class. Students are kept as the engine reported them (id and name/nickname);
nothing else about them is stored. Viewing only: copying results into
assessments is a later, teacher-chosen feature (plan decision 6).
"""
from contextlib import closing
import json
from pathlib import Path
import secrets
import sqlite3
import time

MAX_COLUMNS = 20
MAX_ROWS = 1000
MAX_TEXT = 200
MAX_PAYLOAD = 1024 * 1024
SCALARS = (str, int, float, bool, type(None))


class GameResultsError(ValueError):
    pass


def _clip(value):
    if isinstance(value, str):
        return value[:MAX_TEXT]
    if isinstance(value, float):
        return round(value, 3)
    return value


def normalize(export):
    """Keeps only the shared table shape; drops anything an engine adds beyond it."""
    columns = export.get("columns")
    rows = export.get("rows")
    if not isinstance(columns, list) or not isinstance(rows, list):
        raise GameResultsError("결과에 표(columns, rows)가 없습니다.")
    clean_columns = []
    for column in columns[:MAX_COLUMNS]:
        if isinstance(column, dict) and isinstance(column.get("key"), str) and column["key"]:
            clean_columns.append({"key": column["key"][:40], "label": str(column.get("label") or column["key"])[:60]})
    if not clean_columns:
        raise GameResultsError("결과 표의 열이 비어 있습니다.")
    keys = [c["key"] for c in clean_columns] + ["id"]
    clean_rows = []
    for row in rows[:MAX_ROWS]:
        if isinstance(row, dict):
            clean_rows.append({k: _clip(row.get(k)) for k in keys if isinstance(row.get(k), SCALARS)})
    summary = export.get("summary") if isinstance(export.get("summary"), dict) else {}
    clean_summary = {}
    for k, v in list(summary.items())[:20]:
        if isinstance(v, SCALARS):
            clean_summary[str(k)[:40]] = _clip(v)
        elif isinstance(v, dict):
            clean_summary[str(k)[:40]] = {str(a)[:40]: _clip(b) for a, b in list(v.items())[:50] if isinstance(b, SCALARS)}
    detail = export.get("detail") if isinstance(export.get("detail"), dict) else {}
    result = {"title": str(export.get("title") or "")[:80], "collectedAt": str(export.get("collectedAt") or "")[:40],
              "summary": clean_summary, "columns": clean_columns, "rows": clean_rows, "detail": detail,
              "truncated": len(rows) > MAX_ROWS}
    if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > MAX_PAYLOAD:
        result["detail"] = {}
        if len(json.dumps(result, ensure_ascii=False).encode("utf-8")) > MAX_PAYLOAD:
            raise GameResultsError("결과가 너무 커서 저장할 수 없습니다.")
    return result


class GameResultStore:
    def __init__(self, path):
        self.path = Path(path).absolute()

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS game_results(
            id TEXT PRIMARY KEY, class_id TEXT NOT NULL, teacher_id TEXT NOT NULL, game_id TEXT NOT NULL,
            instance TEXT, run TEXT, title TEXT, collected_at TEXT, saved_at INTEGER NOT NULL,
            row_count INTEGER NOT NULL, payload TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS game_results_class ON game_results(class_id, saved_at)")
        return db

    def latest(self, game_id, class_id):
        """Epoch seconds of the newest saved result for this game and class, or None."""
        with closing(self._connect()) as db:
            row = db.execute("SELECT MAX(saved_at) FROM game_results WHERE game_id=? AND class_id=?",
                             (game_id, class_id)).fetchone()
        return row[0] if row else None

    def save(self, scope, game_id, export, run=None):
        if not scope or not scope.get("class_id") or not scope.get("teacher_id"):
            raise GameResultsError("학급에 연결된 게임만 결과를 저장할 수 있습니다.")
        result = normalize(export)
        record_id = secrets.token_hex(12)
        with closing(self._connect()) as db, db:
            db.execute("INSERT INTO game_results VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (record_id, scope["class_id"], scope["teacher_id"], game_id, str(export.get("instance") or ""),
                        run, result["title"], result["collectedAt"], int(time.time()), len(result["rows"]),
                        json.dumps(result, ensure_ascii=False)))
        return {"id": record_id, "gameId": game_id, "classId": scope["class_id"], "run": run,
                "title": result["title"], "rowCount": len(result["rows"]), "truncated": result["truncated"]}

    def list(self, class_id, limit=50):
        if not self.path.is_file():
            return []
        with closing(self._connect()) as db:
            rows = db.execute("""SELECT id,game_id,run,title,collected_at,saved_at,row_count FROM game_results
                                 WHERE class_id=? ORDER BY saved_at DESC, rowid DESC LIMIT ?""", (class_id, limit)).fetchall()
        return [{"id": r["id"], "gameId": r["game_id"], "run": r["run"], "title": r["title"],
                 "collectedAt": r["collected_at"], "savedAt": r["saved_at"], "rowCount": r["row_count"]} for r in rows]

    def get(self, record_id):
        if not self.path.is_file():
            return None
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM game_results WHERE id=?", (record_id,)).fetchone()
        if not row:
            return None
        return {"id": row["id"], "classId": row["class_id"], "gameId": row["game_id"], "run": row["run"],
                "savedAt": row["saved_at"], **json.loads(row["payload"])}
