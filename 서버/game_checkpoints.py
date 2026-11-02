"""Local controller checkpoints. Constructor never opens an existing classroom DB."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import time

MAX_CHECKPOINT_BYTES = 1024 * 1024

class CheckpointError(Exception):
    pass

class StaleCheckpointError(CheckpointError):
    pass

def encoded(value):
    try:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as error:
        raise CheckpointError("게임 저장 상태 형식이 올바르지 않습니다.") from error
    if not isinstance(value, dict) or len(raw) > MAX_CHECKPOINT_BYTES:
        raise CheckpointError("게임 저장 상태 크기 또는 형식이 올바르지 않습니다.")
    return raw

class GameCheckpointStore:
    def __init__(self, path):
        self.path = Path(path).absolute()

    @staticmethod
    def identity(game_id, scope, revision):
        if scope is not None and (not isinstance(scope, dict) or set(scope) != {"teacher_id", "class_id"}
                                  or not all(isinstance(v, str) and v for v in scope.values())):
            raise CheckpointError("게임 저장 학급 범위가 올바르지 않습니다.")
        if not isinstance(game_id, str) or not game_id or not isinstance(revision, str) or len(revision) != 64:
            raise CheckpointError("게임 저장 버전이 올바르지 않습니다.")
        scope_key = hashlib.sha256(json.dumps(scope, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        return game_id, scope_key, revision

    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""CREATE TABLE IF NOT EXISTS game_checkpoints(
            game_id TEXT NOT NULL, scope_key TEXT NOT NULL, revision TEXT NOT NULL,
            generation INTEGER NOT NULL, payload BLOB, digest TEXT, saved_at REAL,
            PRIMARY KEY(game_id,scope_key,revision))""")
        return db

    def claim(self, game_id, scope, revision):
        identity = self.identity(game_id, scope, revision)
        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT generation,payload,digest FROM game_checkpoints WHERE game_id=? AND scope_key=? AND revision=?", identity).fetchone()
                state = None
                if row and row[1] is not None:
                    raw = bytes(row[1])
                    if len(raw) > MAX_CHECKPOINT_BYTES or hashlib.sha256(raw).hexdigest() != row[2]:
                        raise CheckpointError("게임 저장 상태가 손상되었습니다. 원본을 보존하고 복원을 중단합니다.")
                    try:
                        state = json.loads(raw)
                        encoded(state)
                    except (ValueError, TypeError) as error:
                        raise CheckpointError("게임 저장 상태를 읽을 수 없습니다.") from error
                generation = row[0] + 1 if row else 1
                db.execute("""INSERT INTO game_checkpoints(game_id,scope_key,revision,generation)
                    VALUES(?,?,?,?) ON CONFLICT(game_id,scope_key,revision)
                    DO UPDATE SET generation=excluded.generation""", (*identity, generation))
                db.commit()
                return generation, state
            except Exception:
                db.rollback()
                raise

    def save(self, game_id, scope, revision, generation, state):
        identity = self.identity(game_id, scope, revision)
        raw = encoded(state)
        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                updated = db.execute("""UPDATE game_checkpoints SET payload=?,digest=?,saved_at=?
                    WHERE game_id=? AND scope_key=? AND revision=? AND generation=?""",
                    (raw, hashlib.sha256(raw).hexdigest(), time.time(), *identity, generation))
                if updated.rowcount != 1:
                    raise StaleCheckpointError("다른 실행 관리자가 이 게임의 저장 권한을 인수했습니다.")
                db.commit()
            except Exception:
                db.rollback()
                raise

def checkpoint_metadata(path):
    """Read-only verification for operator backup; returns no game payload."""
    path = Path(path).absolute()
    if not path.is_file():
        raise CheckpointError("게임 저장 파일을 찾을 수 없습니다.")
    digest = hashlib.sha256()
    count = 0
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=15)) as db:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise CheckpointError("게임 저장 파일 무결성 검사에 실패했습니다.")
        for row in db.execute("SELECT game_id,scope_key,revision,generation,payload,digest,saved_at FROM game_checkpoints ORDER BY game_id,scope_key,revision"):
            game_id, scope_key, revision, generation, payload, checksum, saved_at = row
            if not isinstance(generation, int) or generation < 1:
                raise CheckpointError("게임 저장 세대가 올바르지 않습니다.")
            if payload is not None:
                raw = bytes(payload)
                if len(raw) > MAX_CHECKPOINT_BYTES or hashlib.sha256(raw).hexdigest() != checksum:
                    raise CheckpointError("게임 저장 상태가 손상되었습니다.")
                encoded(json.loads(raw))
            digest.update(json.dumps([game_id, scope_key, revision, generation, checksum, saved_at],
                                     sort_keys=True, separators=(",", ":")).encode())
            count += 1
    return {"integrity": "ok", "checkpoint_count": count, "records_sha256": digest.hexdigest()}

def companion_path(database):
    """Restored candidates use their own sidecar; live legacy DBs retain the existing path."""
    database = Path(database).absolute()
    paired = database.with_name(database.name + ".games.sqlite3")
    return paired if paired.is_file() else database.with_name("game_checkpoints.sqlite3")
