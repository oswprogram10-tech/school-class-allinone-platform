"""Synthetic worlds and a replay harness for the classroom retention deletion golden (plan 4-5, step c2).

tests/fixtures/retention_deletion_local_golden_4_5.json was recorded from
EssayStage4Mixin.execute_retention_deletion (서버/essay_stage4.py) BEFORE that
method was split into smaller private methods, and is replayed afterwards.

Each case builds a small synthetic world in a real SQLite file in a temporary
folder (the way tests/test_essay_stage4.py builds its service), then calls
``service.execute_retention_deletion(actor, payload)`` once. The connections that
``service.connection()`` and ``service.read_connection()`` hand out, and the
backup target connection the method opens itself, are wrapped on the test side
so that every SQL statement is recorded in the order it ran: the connection it
ran on, the statement, its arguments, the rowcount (or the error it raised), the
rows fetched from it, the backup() call, and the COMMIT / ROLLBACK of the write
transaction. SQL run by the other methods the deletion calls (role, own_class,
verify_user_password, _retention_media_plan, _audit) is recorded too; nothing is
faked except the clock, uuid4 and (for two cases) the integrity check answer,
all patched inside 서버.essay_stage4 only; one case makes the old transcripts
count raise sqlite3.DatabaseError instead of OperationalError. For every case the harness also
records the full start state of the world (every row of every table), the
difference to the end state, the files left in the backups folder (name, an
integrity check, the number of tables and the row counts), and the result or
the error (kind, status, message, cause).

The failure sweep replays the base case ``ok_single_answer_kept`` with the k-th
storage call (execute or backup, counted over all recorded connections) raising
sqlite3.OperationalError, for every k; writes are also replayed with the
statement applied before the error. Each run records the error, the calls from
the failing one onwards, the end state and the backups folder.

The answer clean-up loop iterates a list built from a set of answer ids, whose
order can change between Python processes. The calls of that loop (a count
SELECT, then a DELETE when nothing is left) are kept together per answer and the
per-answer groups are sorted; the order inside a group and the position of the
loop stay strict. The sweep base case has a single answer in that set.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_retention_deletion_local import record; record()"

``record()`` is never called while the tests run; the tests only replay.
Synthetic data only; no network, no real account or key.
"""
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import time as real_time
import uuid as real_uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from 서버.essay_service import EssayService, EssayError

STAGE4 = sys.modules[EssayService.execute_retention_deletion.__module__]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "retention_deletion_local_golden_4_5.json"
FIXED_NOW = datetime(2030, 3, 1, 9, 0, tzinfo=timezone.utc)
SWEEP_BASE = "ok_single_answer_kept"
LOOP_SQL = (
    "SELECT COUNT(*) as c FROM answer_versions WHERE answer_id=?",
    "DELETE FROM answers WHERE id=?",
)
PASSWORDS = {
    "t-a": ("teacher-a", "golden-pass-a-123", "salt-golden-a"),
    "t-b": ("teacher-b", "golden-pass-b-456", "salt-golden-b"),
    "t-c": ("teacher-c", "golden-pass-c-789", "salt-golden-c"),
    "t-d": ("teacher-d", "golden-pass-d-000", "salt-golden-d"),
}
INTERN_MIN = 72
LONG_TEXT = 2000   # only the built-in lesson template text is longer; it is kept as length + sha256


# ---------------------------------------------------------------- patched clock / uuid / sqlite3
class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW if tz is not None else FIXED_NOW.replace(tzinfo=None)


class _FakeTime:
    def time(self):
        return FIXED_NOW.timestamp()

    def __getattr__(self, name):
        return getattr(real_time, name)


class _FakeUuid:
    def __init__(self):
        self.count = 0

    def uuid4(self):
        self.count += 1
        return real_uuid.UUID(int=self.count << 96 | self.count)

    def __getattr__(self, name):
        return getattr(real_uuid, name)


class _Sqlite3Proxy:
    """Stands in for the sqlite3 module inside 서버.essay_stage4 so connect() is recorded."""

    def __init__(self, recorder):
        self._recorder = recorder

    def connect(self, *args, **kwargs):
        raw = sqlite3.connect(*args, **kwargs)
        return self._recorder.wrap(raw, "d")

    def __getattr__(self, name):
        return getattr(sqlite3, name)


# ---------------------------------------------------------------- normalisation
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?$")


class Normalizer:
    def __init__(self, run_dir):
        self.run_dir = str(run_dir)
        self.wall = real_time.time()

    def value(self, value):
        if isinstance(value, (bytes, bytearray, memoryview)):
            data = bytes(value)
            return {"$bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()[:16]}
        if isinstance(value, str):
            if len(value) > LONG_TEXT:
                data = value.encode()
                return {"$text": len(data), "sha256": hashlib.sha256(data).hexdigest()[:16]}
            if self.run_dir in value:
                value = value.replace(self.run_dir, "<RUN>")
            if _ISO.match(value):
                try:
                    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    if abs(parsed.timestamp() - self.wall) < 3 * 86400:
                        return "<wallclock>"
                except ValueError:
                    pass
            return value
        if isinstance(value, (list, tuple)):
            return [self.value(item) for item in value]
        if isinstance(value, dict):
            return {str(key): self.value(item) for key, item in value.items()}
        if isinstance(value, sqlite3.Row):
            return [self.value(item) for item in tuple(value)]
        if value is None or isinstance(value, (bool, int, float)):
            return value
        return {"$repr": type(value).__name__}


# ---------------------------------------------------------------- recording wrappers
class _Injected(Exception):
    pass


class Recorder:
    def __init__(self, normalizer, fail_at=None, fail_mode="before", integrity=None, fail_sql=None):
        self.norm = normalizer
        self.fail_sql = fail_sql
        self.events = []
        self.calls = 0
        self.call_kinds = []
        self.fail_at = fail_at
        self.fail_mode = fail_mode
        self.integrity = integrity
        self.labels = {}

    def label(self, prefix):
        self.labels[prefix] = self.labels.get(prefix, 0) + 1
        return f"{prefix}{self.labels[prefix]}"

    def wrap(self, raw, prefix):
        label = self.label(prefix)
        self.events.append(["open", label])
        return RecConn(raw, label, self)

    def next_call(self, kind):
        self.calls += 1
        self.call_kinds.append(kind)
        return self.calls == self.fail_at


class RecCursor:
    def __init__(self, cursor, recorder, forced=None):
        self._cursor = cursor
        self._recorder = recorder
        self._forced = forced

    def fetchone(self):
        row = self._cursor.fetchone()
        if self._forced is not None:
            row = self._forced[0]
            self._recorder.events.append(["f1", {"forced": self._recorder.norm.value(row)}])
            return row
        self._recorder.events.append(["f1", self._recorder.norm.value(row)])
        return row

    def fetchall(self):
        rows = self._cursor.fetchall()
        self._recorder.events.append(["fa", self._recorder.norm.value(rows)])
        return rows

    def __iter__(self):
        return iter(self.fetchall())

    def __getattr__(self, name):
        return getattr(self._cursor, name)


class RecConn:
    def __init__(self, raw, label, recorder):
        self._raw = raw
        self._label = label
        self._recorder = recorder

    def execute(self, sql, params=()):
        rec = self._recorder
        args = rec.norm.value(list(params))
        is_write = sql.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
        fail = rec.next_call("write" if is_write else "read")
        if rec.fail_sql and sql.startswith(rec.fail_sql[0]):
            rec.events.append(["x", self._label, sql, args, "!injected " + rec.fail_sql[1]])
            raise getattr(sqlite3, rec.fail_sql[1])("golden injected failure")
        if fail and rec.fail_mode == "before":
            rec.events.append(["x", self._label, sql, args, "!injected"])
            raise sqlite3.OperationalError("golden injected failure")
        try:
            cursor = self._raw.execute(sql, params)
        except Exception as error:
            rec.events.append(["x", self._label, sql, args, f"!{type(error).__name__}: {error}"])
            raise
        rec.events.append(["x", self._label, sql, args, cursor.rowcount])
        if fail:
            rec.events.append(["inject-after", self._label])
            raise sqlite3.OperationalError("golden injected failure")
        forced = None
        if self._label.startswith("d") and sql.strip() == "PRAGMA integrity_check" and rec.integrity is not None:
            forced = (None if rec.integrity == "none" else (rec.integrity,),)
        return RecCursor(cursor, rec, forced)

    def backup(self, target, *args, **kwargs):
        rec = self._recorder
        target_label = target._label if isinstance(target, RecConn) else "?"
        if rec.next_call("backup"):
            rec.events.append(["backup", self._label, target_label, "!injected"])
            raise sqlite3.OperationalError("golden injected failure")
        raw_target = target._raw if isinstance(target, RecConn) else target
        self._raw.backup(raw_target, *args, **kwargs)
        rec.events.append(["backup", self._label, target_label])

    def close(self):
        self._recorder.events.append(["close", self._label])
        self._raw.close()

    def __getattr__(self, name):
        return getattr(self._raw, name)


def install(service, recorder):
    cls = type(service)

    @contextmanager
    def connection():
        with cls.connection(service) as raw:
            label = recorder.label("w")

            def trace(statement):
                head = statement.strip().split(" ", 1)[0].upper()
                if head in ("COMMIT", "ROLLBACK", "BEGIN"):
                    recorder.events.append(["tx", label, statement.strip()])

            raw.set_trace_callback(trace)
            recorder.events.append(["open", label])
            try:
                yield RecConn(raw, label, recorder)
            finally:
                recorder.events.append(["leave", label])
        recorder.events.append(["closed", label])

    @contextmanager
    def read_connection():
        with cls.read_connection(service) as raw:
            label = recorder.label("r")
            recorder.events.append(["open", label])
            yield RecConn(raw, label, recorder)
        recorder.events.append(["closed", label])

    service.connection = connection
    service.read_connection = read_connection


def sort_set_loop(events):
    """Group the answer clean-up loop calls per answer and sort the groups (see module doc)."""
    out = []
    index = 0
    while index < len(events):
        event = events[index]
        if event[0] == "x" and event[2] == LOOP_SQL[0]:
            groups = []
            while index < len(events) and events[index][0] == "x" and events[index][2] == LOOP_SQL[0]:
                group = [events[index]]
                index += 1
                while index < len(events) and (
                        events[index][0] in ("f1", "fa", "inject-after")
                        or (events[index][0] == "x" and events[index][2] == LOOP_SQL[1])):
                    group.append(events[index])
                    index += 1
                groups.append(group)
            groups.sort(key=lambda group: json.dumps(group, ensure_ascii=False, sort_keys=True))
            out.append(["set-loop", len(groups)])
            for group in groups:
                out.extend(group)
            continue
        out.append(event)
        index += 1
    return out


# ---------------------------------------------------------------- state
def dump_state(path, norm):
    with sqlite3.connect(Path(path).absolute().as_uri() + "?mode=ro", uri=True) as db:
        tables = [row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        state = {}
        for table in tables:
            rows = [norm.value(list(row)) for row in db.execute(f'SELECT * FROM "{table}"')]
            rows.sort(key=lambda row: json.dumps(row, ensure_ascii=False, sort_keys=True))
            state[table] = rows
    return state


def diff_state(before, after):
    out = {}
    for table in sorted(set(before) | set(after)):
        old = [json.dumps(row, ensure_ascii=False, sort_keys=True) for row in before.get(table, [])]
        new = [json.dumps(row, ensure_ascii=False, sort_keys=True) for row in after.get(table, [])]
        removed = list(old)
        added = []
        for row in new:
            if row in removed:
                removed.remove(row)
            else:
                added.append(row)
        entry = {}
        if removed:
            entry["-"] = [json.loads(row) for row in removed]
        if added:
            entry["+"] = [json.loads(row) for row in added]
        if table not in before:
            entry["table"] = "created"
        if table not in after:
            entry["table"] = "dropped"
        if entry:
            out[table] = entry
    return out


def backups_listing(run_dir, norm):
    folder = Path(run_dir) / "backups"
    if not folder.exists():
        return None
    listing = []
    for item in sorted(folder.iterdir()):
        entry = {"name": norm.value(item.name)}
        if item.suffix == ".sqlite3" and item.is_file():
            with sqlite3.connect(item.absolute().as_uri() + "?mode=ro", uri=True) as db:
                entry["integrity"] = db.execute("PRAGMA integrity_check").fetchone()[0]
                entry["journal_mode"] = db.execute("PRAGMA journal_mode").fetchone()[0]
                tables = [row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
                entry["tables"] = len(tables)
                entry["rows"] = {}
                for table in tables:
                    count = db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                    if count:
                        entry["rows"][table] = count
        listing.append(entry)
    return listing


# ---------------------------------------------------------------- worlds
_HASHES = {}


def _secret(user_id):
    if user_id not in _HASHES:
        _, password, salt = PASSWORDS[user_id]
        _HASHES[user_id] = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 210000).hex()
    return _HASHES[user_id]


T0 = "2028-01-01T00:00:00Z"


def _base(db, policy="approved", approver="t-b"):
    for user_id, role, name, status in (
            ("t-a", "teacher", "합성 담임", "active"), ("t-b", "teacher", "합성 승인자", "active"),
            ("t-c", "teacher", "합성 타교사", "active"), ("t-d", "teacher", "합성 휴직", "inactive"),
            ("s-1", "student", "합성 학생1", "active"), ("s-2", "student", "합성 학생2", "active"),
            ("s-9", "student", "합성 타학급", "active")):
        db.execute("INSERT INTO users(id,role,display_name,status,created_at) VALUES (?,?,?,?,?)",
                   (user_id, role, name, status, T0))
    for user_id, (login, _, salt) in PASSWORDS.items():
        db.execute("INSERT INTO essay_credentials VALUES (?,?,?,?)", (user_id, login, salt, _secret(user_id)))
    for class_id, teacher, status in (("c-1", "t-a", "active"), ("c-2", "t-c", "active"), ("c-off", "t-a", "archived")):
        db.execute("INSERT INTO classes(id,name,teacher_id,status,created_at) VALUES (?,?,?,?,?)",
                   (class_id, "합성 " + class_id, teacher, status, T0))
    for problem_id, author in (("p-1", "t-a"), ("p-9", "t-c")):
        db.execute("INSERT INTO problems(id,title,subject,body,author_id,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                   (problem_id, "합성 문항", "과학", "합성 본문", author, T0, T0))
    db.execute("INSERT INTO rubrics(id,problem_id,label,max_score) VALUES ('r-1','p-1','개념',3)")
    db.execute("INSERT INTO rubrics(id,problem_id,label,max_score) VALUES ('r-2','p-1','근거',2)")
    for assignment_id, problem_id, class_id in (("a-1", "p-1", "c-1"), ("a-2", "p-1", "c-1"), ("a-9", "p-9", "c-2")):
        db.execute("INSERT INTO assignments(id,problem_id,class_id,created_at) VALUES (?,?,?,?)",
                   (assignment_id, problem_id, class_id, T0))
        db.execute("INSERT INTO essay_snapshots VALUES (?,?)", (assignment_id, '{"snapshot":"합성"}'))
    if policy:
        db.execute("INSERT INTO retention_policies(class_id,retention_days,status,approver_1,approver_2,"
                   "approved_at,scope_breakdown_json,updated_at) VALUES ('c-1',30,?,'t-a',?,?,'{}',?)",
                   (policy, approver, T0 if policy == "approved" else None, T0))
    for set_id, class_id, teacher in (("gs-1", "c-1", "t-a"), ("gs-9", "c-2", "t-c")):
        db.execute("INSERT INTO game_content_sets(id,class_id,teacher_id,title,items_json,created_at) "
                   "VALUES (?,?,?,?,?,?)", (set_id, class_id, teacher, "합성 세트", "[]", T0))


def _answer(db, answer_id, assignment_id, student_id, versions):
    db.execute("INSERT INTO answers(id,assignment_id,student_id,submission_status,current_version) "
               "VALUES (?,?,?,'submitted',?)", (answer_id, assignment_id, student_id, len(versions)))
    for number, (version_id, saved_at) in enumerate(versions, 1):
        db.execute("INSERT INTO answer_versions(id,answer_id,version,body,saved_at) VALUES (?,?,?,?,?)",
                   (version_id, answer_id, number, f"합성 답안 {version_id}", saved_at))


def _grading(db, grading_id, version_id, scores, feedback=None):
    db.execute("INSERT INTO grading_results(id,answer_version_id,grader_id,confirmed,total_score,created_at,updated_at) "
               "VALUES (?,?,'t-a',1,?,?,?)", (grading_id, version_id, sum(score for _, score in scores), T0, T0))
    for rubric_id, score in scores:
        db.execute("INSERT INTO grading_scores VALUES (?,?,?)", (grading_id, rubric_id, score))
    if feedback:
        db.execute("INSERT INTO feedback(id,grading_id,body,created_at,updated_at) VALUES (?,?,?,?,?)",
                   (feedback, grading_id, "합성 피드백", T0, T0))


def _delib(db, delib_id, assignment_id, student_id, version_id):
    db.execute("INSERT INTO ai_virtual_deliberations(id,assignment_id,student_id,version_id,perspective_a_json,"
               "perspective_b_json,evidence_matches_json,created_at,updated_at) VALUES (?,?,?,?,'{}','{}','[]',?,?)",
               (delib_id, assignment_id, student_id, version_id, T0, T0))


def _media(db, media_id, assignment_id, student_id, version_id, links=(), transcripts=()):
    content = ("합성 그림 " + media_id).encode()
    db.execute("INSERT INTO answer_media(id,assignment_id,student_id,answer_version_id,media_type,file_name,"
               "mime_type,sha256,byte_size,content,created_at) VALUES (?,?,?,?,'drawing',?,'image/png',?,?,?,?)",
               (media_id, assignment_id, student_id, version_id, media_id + ".png",
                hashlib.sha256(content).hexdigest(), len(content), content, T0))
    for link in links:
        db.execute("INSERT INTO answer_version_media VALUES (?,?)", (link, media_id))
    for transcript_id in transcripts:
        db.execute("INSERT INTO answer_transcripts(id,media_id,assignment_id,student_id,source_type,raw_transcript,"
                   "edited_transcript,created_at,updated_at) VALUES (?,?,?,?,'ocr','합성 원문','합성 편집',?,?)",
                   (transcript_id, media_id, assignment_id, student_id, T0, T0))


def _voice(db, feedback_id, assignment_id, student_id, media_id):
    db.execute("INSERT INTO teacher_voice_feedbacks(id,assignment_id,student_id,teacher_id,media_id,text_alternative,"
               "created_at) VALUES (?,?,?,'t-a',?,'합성 대체 텍스트',?)",
               (feedback_id, assignment_id, student_id, media_id, T0))


def _job(db, job_id, class_id, created_at, owner="t-a"):
    db.execute("INSERT INTO essay_ai_authoring_jobs(id,owner_id,request_id,request_fingerprint,class_id,status,"
               "question_type,count,standards_json,input_json,created_at,updated_at) "
               "VALUES (?,?,?,?,?,'ready','short_answer',1,'[]','{}',?,?)",
               (job_id, owner, job_id, "fp-" + job_id, class_id, created_at, created_at))


def _game(db, session_id, status, closed_at, class_id="c-1", students=(), attempts=True, progress=True):
    set_id, teacher = ("gs-1", "t-a") if class_id == "c-1" else ("gs-9", "t-c")
    db.execute("INSERT INTO game_content_sessions(id,set_id,class_id,teacher_id,game_id,room_code,status,"
               "started_at,closed_at) VALUES (?,?,?,?,'question-quiz','R0',?,?,?)",
               (session_id, set_id, class_id, teacher, status, T0, closed_at))
    for student_id in students:
        db.execute("INSERT INTO game_content_participants VALUES (?,?,?)", (session_id, student_id, T0))
        if attempts:
            db.execute("INSERT INTO game_content_attempts(id,session_id,set_id,class_id,student_id,problem_id,"
                       "request_id,fingerprint,score,max_score,is_correct,attempt_number,result_json,created_at) "
                       "VALUES (?,?,?,?,?,'q-1','req','fp',1,1,1,1,'{}',?)",
                       (f"at-{session_id}-{student_id}", session_id, set_id, class_id, student_id, T0))
        if progress:
            db.execute("INSERT INTO game_content_progress(session_id,set_id,class_id,teacher_id,student_id,"
                       "problem_id,question_type,subject,attempts,solved,score,max_score,updated_at) "
                       "VALUES (?,?,?,?,?,'q-1','short_answer','과학',1,1,1,1,?)",
                       (session_id, set_id, class_id, teacher, student_id, T0))


def _legacy_transcripts(db, rows):
    db.execute("CREATE TABLE transcripts (id TEXT PRIMARY KEY, version_id TEXT, body TEXT)")
    for transcript_id, version_id in rows:
        db.execute("INSERT INTO transcripts VALUES (?,?,'합성 옛 전사')", (transcript_id, version_id))


EXPIRED_1 = "2029-01-10T00:00:00Z"
EXPIRED_2 = "2029-12-31T00:00:00Z"
LIVE = "2030-02-20T00:00:00Z"
BOUNDARY = "2030-01-30T09:00:00+00:00"   # equal to the cutoff: not before it, so kept


def _rich(db, legacy=False):
    _base(db)
    _answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1), ("v-1b", EXPIRED_2)])
    _answer(db, "an-2", "a-1", "s-2", [("v-2a", "2029-06-01T00:00:00Z"), ("v-2b", LIVE)])
    _answer(db, "an-3", "a-2", "s-1", [("v-3a", BOUNDARY)])
    _answer(db, "an-9", "a-9", "s-9", [("v-9a", EXPIRED_1)])
    _grading(db, "g-1", "v-1a", [("r-1", 3), ("r-2", 2)], "fb-1")
    _grading(db, "g-2", "v-2a", [("r-1", 1)], "fb-2")
    _grading(db, "g-3", "v-2b", [("r-1", 2)], "fb-3")
    _delib(db, "dl-1", "a-1", "s-1", "v-1b")
    _delib(db, "dl-2", "a-1", "s-2", "v-2b")
    _delib(db, "dl-9", "a-9", "s-9", "v-9a")
    _media(db, "m-1", "a-1", "s-1", "v-1a", ["v-1a"], ["tr-1a", "tr-1b"])
    _media(db, "m-2", "a-1", "s-2", "v-2a", ["v-2a", "v-2b"], ["tr-2"])
    _media(db, "m-3", "a-1", "s-1", "v-1b", ["v-1b"], ["tr-3"])
    _voice(db, "vf-1", "a-1", "s-1", "m-3")
    _media(db, "m-4", "a-2", "s-1", "v-3a", ["v-3a"], ["tr-4"])
    _media(db, "m-5", "a-1", "s-1", "v-1a")
    _media(db, "m-6", "a-1", "s-1", "v-1a", ["v-1a", "v-1b"])
    _media(db, "m-9", "a-9", "s-9", "v-9a", ["v-9a"], ["tr-9"])
    _job(db, "j-1", "c-1", "2029-01-01T00:00:00Z")
    _job(db, "j-2", "c-1", "2030-02-25T00:00:00Z")
    _job(db, "j-3", "c-1", "not-a-timestamp")
    _job(db, "j-4", "c-1", "2029-05-05T00:00:00")
    _job(db, "j-9", "c-2", "2029-01-01T00:00:00Z", owner="t-c")
    _job(db, "j-n", None, "2029-01-01T00:00:00Z", owner="t-b")
    _game(db, "gx-1", "completed", "2029-12-01T00:00:00Z", students=("s-1", "s-2"))
    _game(db, "gx-2", "stopped", "2029-11-01T00:00:00Z")
    _game(db, "gx-3", "active", None, students=("s-1",))
    _game(db, "gx-4", "completed", LIVE, students=("s-2",))
    _game(db, "gx-5", "completed", "bad-date", students=("s-1",), attempts=False)
    _game(db, "gx-6", "active", "2029-01-01T00:00:00Z", students=("s-2",), progress=False)
    _game(db, "gx-7", "completed", None, students=("s-1",))
    _game(db, "gx-9", "completed", "2029-01-01T00:00:00Z", class_id="c-2", students=("s-9",))
    if legacy:
        _legacy_transcripts(db, [("lt-1", "v-1a"), ("lt-2", "v-2a"), ("lt-3", "v-2b"), ("lt-9", "v-9a")])


def _single(db):
    _base(db)
    _answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1), ("v-1b", EXPIRED_2), ("v-1c", LIVE)])
    _grading(db, "g-1", "v-1a", [("r-1", 3), ("r-2", 2)], "fb-1")
    _delib(db, "dl-1", "a-1", "s-1", "v-1b")
    _media(db, "m-1", "a-1", "s-1", "v-1a", ["v-1a"], ["tr-1"])
    _media(db, "m-2", "a-1", "s-1", "v-1a", ["v-1a", "v-1c"], ["tr-2"])
    _media(db, "m-3", "a-1", "s-1", "v-1b", ["v-1b"])
    _voice(db, "vf-1", "a-1", "s-1", "m-3")
    _job(db, "j-1", "c-1", "2029-01-01T00:00:00Z")
    _job(db, "j-2", "c-1", "2030-02-25T00:00:00Z")
    _game(db, "gx-1", "completed", "2029-12-01T00:00:00Z", students=("s-1",))
    _game(db, "gx-3", "active", None, students=("s-1",))
    _legacy_transcripts(db, [("lt-1", "v-1a"), ("lt-2", "v-1c")])


def _single_gone(db):
    _base(db)
    _answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1), ("v-1b", EXPIRED_2)])
    _answer(db, "an-3", "a-2", "s-1", [("v-3a", LIVE)])
    _media(db, "m-1", "a-1", "s-1", "v-1b", ["v-1b"], ["tr-1"])


def _games_many(db):
    _base(db)
    for number in range(305):
        session_id = f"gm-{number:03d}"
        with_children = number in (0, 299, 300, 304)
        _game(db, session_id, "completed" if number % 2 else "stopped", "2029-10-01T00:00:00Z",
              students=("s-1", "s-2") if with_children else ())
    _game(db, "gm-active", "active", None, students=("s-1",))
    _game(db, "gm-live", "completed", LIVE, students=("s-2",))


def _distinct_counts(db):
    """Every count a deletion step returns differs from the others (1..8), so swapped returns show."""
    _base(db)
    _answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1), ("v-1b", EXPIRED_2)])           # 1 answer
    _grading(db, "g-1", "v-1a", [("r-1", 3)])                                                # 2 gradings
    _grading(db, "g-2", "v-1b", [("r-2", 1)])
    _media(db, "m-1", "a-1", "s-1", "v-1a", ["v-1a"], ["tr-1a", "tr-1b"])                    # 3 media,
    _media(db, "m-2", "a-1", "s-1", "v-1b", ["v-1b"], ["tr-2"])                              # 4 transcripts
    _media(db, "m-3", "a-1", "s-1", "v-1b", ["v-1b"], ["tr-3"])
    sessions = ["gd-1", "gd-2", "gd-3", "gd-4", "gd-5"]                                       # 5 sessions
    for session_id in sessions:
        _game(db, session_id, "completed", "2029-10-01T00:00:00Z")
    participants = [("gd-1", "s-1"), ("gd-1", "s-2")] + [(sid, "s-1") for sid in sessions[1:]]  # 6
    for session_id, student_id in participants:
        db.execute("INSERT INTO game_content_participants VALUES (?,?,?)", (session_id, student_id, T0))
    progress = [("gd-1", "s-1", "q-1"), ("gd-1", "s-1", "q-2"), ("gd-1", "s-2", "q-1")] + [
        (sid, "s-1", "q-1") for sid in sessions[1:]]                                         # 7
    for session_id, student_id, problem_id in progress:
        db.execute("INSERT INTO game_content_progress(session_id,set_id,class_id,teacher_id,student_id,"
                   "problem_id,question_type,subject,attempts,solved,score,max_score,updated_at) "
                   "VALUES (?,'gs-1','c-1','t-a',?,?,'short_answer','과학',1,1,1,1,?)",
                   (session_id, student_id, problem_id, T0))
    attempts = [("gd-1", "s-1", "q-1", 1), ("gd-1", "s-1", "q-1", 2), ("gd-1", "s-1", "q-2", 1),
                ("gd-1", "s-2", "q-1", 1)] + [(sid, "s-1", "q-1", 1) for sid in sessions[1:]]   # 8
    for number, (session_id, student_id, problem_id, attempt) in enumerate(attempts):
        db.execute("INSERT INTO game_content_attempts(id,session_id,set_id,class_id,student_id,problem_id,"
                   "request_id,fingerprint,score,max_score,is_correct,attempt_number,result_json,created_at) "
                   "VALUES (?,?,'gs-1','c-1',?,?,?,'fp',1,1,1,?,'{}',?)",
                   (f"atd-{number}", session_id, student_id, problem_id, f"req-{number}", attempt, T0))


def _many_answers(db):
    """Three answers lose every version and are deleted, one keeps a live version.

    With more than one deleted answer, the per-answer grouping of the clean-up loop
    differs from any reordering that runs the counts and the deletes apart, whatever
    order the set of answer ids is iterated in."""
    _base(db)
    _answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1)])
    _answer(db, "an-2", "a-1", "s-2", [("v-2a", EXPIRED_1), ("v-2b", EXPIRED_2)])
    _answer(db, "an-3", "a-2", "s-1", [("v-3a", EXPIRED_1), ("v-3b", "2029-03-01T00:00:00Z"), ("v-3c", EXPIRED_2)])
    _answer(db, "an-4", "a-2", "s-2", [("v-4a", EXPIRED_1), ("v-4b", LIVE)])
    _media(db, "m-1", "a-1", "s-1", "v-1a", ["v-1a"], ["tr-1"])                           # an-1: 1 media, 1 transcript
    _grading(db, "g-2", "v-2b", [("r-1", 2)], "fb-2")                                      # an-2: 1 grading
    _grading(db, "g-3a", "v-3a", [("r-1", 1), ("r-2", 1)])                                 # an-3: 2 gradings,
    _grading(db, "g-3c", "v-3c", [("r-2", 2)], "fb-3c")                                    # 2 media, 3 transcripts,
    _media(db, "m-3a", "a-2", "s-1", "v-3a", ["v-3a"], ["tr-3a", "tr-3b"])                 # 1 deliberation
    _media(db, "m-3c", "a-2", "s-1", "v-3c", ["v-3c", "v-3b"], ["tr-3c"])
    _delib(db, "dl-3", "a-2", "s-1", "v-3b")
    _grading(db, "g-4b", "v-4b", [("r-1", 3)])                                             # an-4 keeps v-4b
    _media(db, "m-4", "a-2", "s-2", "v-4a", ["v-4a", "v-4b"], ["tr-4"])


WORLDS = {
    "rich": _rich,
    "rich_legacy": lambda db: _rich(db, legacy=True),
    "single": _single,
    "single_gone": _single_gone,
    "games_many": _games_many,
    "nothing": _base,
    "pending": lambda db: _base(db, policy="pending_second_approval"),
    "inactive_approver": lambda db: _base(db, approver="t-d"),
    "distinct_counts": _distinct_counts,
    "many_answers": _many_answers,
}

_TEMPLATES = {}
_TEMPLATE_DIR = []


def _template(world):
    if world not in _TEMPLATES:
        if not _TEMPLATE_DIR:
            _TEMPLATE_DIR.append(tempfile.TemporaryDirectory(prefix="golden-retention-templates-"))
        folder = Path(_TEMPLATE_DIR[0].name) / world
        folder.mkdir()
        path = folder / "essay.sqlite3"
        EssayService(str(path))
        with sqlite3.connect(path) as db:
            db.execute("PRAGMA foreign_keys = ON")
            WORLDS[world](db)
            problems = db.execute("PRAGMA foreign_key_check").fetchall()
            assert not problems, problems
        db.close()
        with sqlite3.connect(path) as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.close()
        _TEMPLATES[world] = path
    return _TEMPLATES[world]


# ---------------------------------------------------------------- running a case
def _outcome(function):
    try:
        return {"result": function()}
    except Exception as error:  # every failure kind is recorded
        out = {"type": type(error).__name__, "message": str(error)}
        if isinstance(error, EssayError):
            out["status"] = getattr(error, "status", None)
        if error.__cause__ is not None:
            out["cause"] = type(error.__cause__).__name__
        return {"error": out}


def run(args, fail_at=None, fail_mode="before"):
    """Run one case; return (raw record, call kinds). The record holds no temporary path."""
    template = _template(args["world"])
    with tempfile.TemporaryDirectory(prefix="golden-retention-run-") as run_dir:
        path = Path(run_dir) / "essay.sqlite3"
        shutil.copyfile(template, path)
        norm = Normalizer(run_dir)
        service = EssayService(str(path))
        start = dump_state(path, norm)
        recorder = Recorder(norm, fail_at=fail_at, fail_mode=fail_mode, integrity=args.get("integrity"),
                            fail_sql=args.get("fail_sql"))
        install(service, recorder)
        with mock.patch.object(STAGE4, "datetime", FixedDatetime), \
                mock.patch.object(STAGE4, "time", _FakeTime()), \
                mock.patch.object(STAGE4, "uuid", _FakeUuid()), \
                mock.patch.object(STAGE4, "sqlite3", _Sqlite3Proxy(recorder)):
            outcome = _outcome(lambda: service.execute_retention_deletion(args["actor"], args["payload"]))
        end = dump_state(path, norm)
        record = {
            "outcome": norm.value(outcome),
            "events": sort_set_loop(norm.value(recorder.events)),
            "diff": diff_state(start, end),
            "backups": backups_listing(run_dir, norm),
        }
        return record, start, list(recorder.call_kinds)


def run_case(args):
    record, _, _ = run(args)
    return record


def world_state(world):
    _, start, _ = run({"world": world, "actor": None, "payload": {}})
    return start


def sweep_plan():
    """(k, mode) pairs for the failure sweep over the base case's storage calls."""
    base = next(case for case in CASES() if case["name"] == SWEEP_BASE)
    _, _, kinds = run(base["args"])
    plan = []
    for k, kind in enumerate(kinds, 1):
        plan.append([k, "before"])
        if kind == "write":
            plan.append([k, "after"])
    return base["args"], plan, kinds


def run_sweep_step(base_args, base_events, k, mode):
    """Run one sweep step; split its events into the shared prefix check and the tail."""
    record, _, _ = run(base_args, fail_at=k, fail_mode=mode)
    events = record["events"]
    position = _call_position(events, k)
    record["prefix_matches_base"] = events[:position] == base_events[:position]
    record["events"] = events[position:]
    return record


def _call_position(events, k):
    count = 0
    for index, event in enumerate(events):
        if event[0] in ("x", "backup"):
            count += 1
            if count == k:
                return index
    return len(events)


# ---------------------------------------------------------------- fixture packing
class Interner:
    def __init__(self, sql=None, values=None):
        self.sql = list(sql or [])
        self.values = list(values or [])
        self._sql = {text: index for index, text in enumerate(self.sql)}
        self._values = {json.dumps(v, ensure_ascii=False, sort_keys=True): i for i, v in enumerate(self.values)}

    def pack(self, obj, in_event=False):
        if isinstance(obj, list):
            if obj and obj[0] == "x" and len(obj) == 5 and isinstance(obj[2], str):
                if obj[2] not in self._sql:
                    self._sql[obj[2]] = len(self.sql)
                    self.sql.append(obj[2])
                return ["x", obj[1], self._sql[obj[2]], self.pack(obj[3]), obj[4]]
            packed = [self.pack(item) for item in obj]
            return self._intern(packed)
        if isinstance(obj, dict):
            return self._intern({key: self.pack(item) for key, item in obj.items()})
        if isinstance(obj, str) and len(obj) >= INTERN_MIN:
            return self._intern(obj)
        return obj

    def _intern(self, value):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        if len(text) < INTERN_MIN:
            return value
        if text not in self._values:
            self._values[text] = len(self.values)
            self.values.append(value)
        return {"$v": self._values[text]}


def unpack(obj, fixture):
    if isinstance(obj, dict):
        if set(obj) == {"$v"}:
            return unpack(fixture["values"][obj["$v"]], fixture)
        return {key: unpack(item, fixture) for key, item in obj.items()}
    if isinstance(obj, list):
        if obj and obj[0] == "x" and len(obj) == 5 and isinstance(obj[2], int):
            return ["x", obj[1], fixture["sql"][obj[2]], unpack(obj[3], fixture), obj[4]]
        return [unpack(item, fixture) for item in obj]
    return obj


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def record():
    """Write the fixture from the CURRENT code. Run it only on the pre-split code."""
    interner = Interner()
    cases = []
    used_worlds = []
    for case in CASES():
        expected = run_case(case["args"])
        cases.append({"name": case["name"], "args": case["args"], "expected": interner.pack(expected)})
        if case["args"]["world"] not in used_worlds:
            used_worlds.append(case["args"]["world"])
    worlds = {world: interner.pack(world_state(world)) for world in used_worlds}
    base_args, plan, kinds = sweep_plan()
    base_events = run_case(base_args)["events"]
    outcomes = []
    keys = {}
    steps = []
    for k, mode in plan:
        step = run_sweep_step(base_args, base_events, k, mode)
        text = json.dumps(step, ensure_ascii=False, sort_keys=True)
        if text not in keys:
            keys[text] = len(outcomes)
            outcomes.append(interner.pack(step))
        steps.append([k, mode, keys[text]])
    data = {
        "about": "Recorded from the pre-split EssayStage4Mixin.execute_retention_deletion; see tests/golden_retention_deletion_local.py.",
        "sql": interner.sql,
        "values": interner.values,
        "worlds": worlds,
        "cases": cases,
        "sweep": {"base": SWEEP_BASE, "calls": len(kinds), "call_kinds": kinds, "steps": steps, "outcomes": outcomes},
    }
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
                       .replace('{"name":', '\n{"name":') + "\n", encoding="utf-8")


# ---------------------------------------------------------------- cases
def _pay(approver="t-b", password="golden-pass-b-456", dual=True, class_id="c-1", **extra):
    payload = {"class_id": class_id, "dual_confirmed": dual, "approver_2_id": approver,
               "approver_2_password": password}
    for key, value in extra.items():
        if value is _DROP:
            payload.pop(key, None)
        else:
            payload[key] = value
    return payload


_DROP = "__drop__"


def _case(name, world, actor, payload, **extra):
    args = {"world": world, "actor": actor, "payload": payload}
    args.update(extra)
    return {"name": name, "args": args}


def CASES():
    teacher = {"id": "t-a", "role": "teacher"}
    return [
        # successful runs
        _case("ok_rich", "rich", "t-a", _pay()),
        _case("ok_rich_legacy_transcripts_actor_dict", "rich_legacy", teacher, _pay()),
        _case("ok_nothing_expired", "nothing", "t-a", _pay()),
        _case(SWEEP_BASE, "single", teacher, _pay()),
        _case("ok_single_answer_deleted", "single_gone", "t-a", _pay()),
        _case("ok_games_two_batches", "games_many", "t-a", _pay()),
        _case("ok_approver_by_login", "rich", "t-a", _pay(approver="teacher-b")),
        _case("ok_approver_alias_key", "nothing", "t-a", _pay(approver_2_id=_DROP, approver_2="t-b")),
        _case("ok_class_id_padded", "nothing", "t-a", _pay(class_id="  c-1  ")),
        _case("ok_distinct_counts", "distinct_counts", "t-a", _pay()),
        _case("ok_many_answers_deleted", "many_answers", "t-a", _pay()),
        # input and permission checks
        _case("e_missing_class_id", "nothing", "t-a", {}),
        _case("e_class_id_not_text", "nothing", "t-a", _pay(class_id=101)),
        _case("e_student_actor", "rich", "s-1", _pay()),
        _case("e_unknown_actor", "rich", "ghost", _pay()),
        _case("e_inactive_actor_dict", "rich", {"id": "t-d"}, _pay()),
        _case("e_other_teacher_class", "rich", "t-c", _pay()),
        _case("e_archived_class", "rich", "t-a", _pay(class_id="c-off")),
        # policy and approval checks, including several at once
        _case("e_no_policy", "rich", "t-c", _pay(class_id="c-2")),
        _case("e_policy_pending", "pending", "t-a", _pay()),
        _case("e_no_policy_not_dual_no_approver", "rich", "t-c",
              {"class_id": "c-2"}),
        _case("e_not_dual_string_true", "rich", "t-a", _pay(dual="true")),
        _case("e_not_dual_and_no_approver", "rich", "t-a", {"class_id": "c-1"}),
        _case("e_missing_approver_id", "rich", "t-a", _pay(approver=None)),
        _case("e_missing_password", "rich", "t-a", _pay(password=_DROP, approver_2_password=_DROP)),
        _case("e_empty_password", "rich", "t-a", _pay(password="")),
        _case("e_approver_login_of_other", "rich", "t-a", _pay(approver="teacher-c")),
        _case("e_approver_unknown", "rich", "t-a", _pay(approver="nobody")),
        _case("e_approver_other_id", "rich", "t-a", _pay(approver="t-c", password="golden-pass-c-789")),
        _case("e_approver_other_id_and_wrong_password", "rich", "t-a", _pay(approver="t-c", password="wrong-pass-0000")),
        _case("e_wrong_password", "rich", "t-a", _pay(password="wrong-pass-0000")),
        _case("e_wrong_password_via_login", "rich", "t-a", _pay(approver="teacher-b", password="wrong-pass-0000")),
        _case("e_password_not_text", "rich", "t-a", _pay(password=12345)),
        _case("e_approver_inactive", "inactive_approver", "t-a", _pay(approver="t-d", password="golden-pass-d-000")),
        # the pre-deletion backup fails its integrity check
        _case("e_backup_integrity_none", "rich", "t-a", _pay(), integrity="none"),
        _case("e_backup_integrity_bad", "rich", "t-a", _pay(), integrity="malformed"),
        # only OperationalError from the old transcripts table is ignored; another error aborts
        _case("e_legacy_transcripts_other_error", "rich_legacy", "t-a", _pay(),
              fail_sql=["SELECT COUNT(*) as c FROM transcripts", "DatabaseError"]),
    ]
