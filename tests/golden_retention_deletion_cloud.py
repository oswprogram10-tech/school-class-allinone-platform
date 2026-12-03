"""Synthetic cases and a replay harness for the cloud retention deletion golden (plan 4-5, step c1).

tests/fixtures/retention_deletion_cloud_golden_4_5.json was recorded from
EvaluationMaterialsService.execute_retention_deletion (cloud/evaluation_materials.py)
BEFORE that method was split into smaller private methods, and is replayed afterwards.

Each case seeds a synthetic class world in the in-memory Firestore and Storage fakes of
the existing retention tests (tests/test_firebase_backup.py, tests/test_game_state_retention.py),
asks preview_retention_deletion for the preview hash in the same world (unrecorded), then
calls execute_retention_deletion once through recording wrappers and keeps:

* every storage call in the order it was made: document get, query stream (collection,
  filters and the ids it returned), document create/set/update/delete (path and a hash of the
  content), batch.delete/batch.set in the order they were put in the batch, commit, Storage
  exists/reload/download/upload/delete/list (name, length, sha256, generation precondition),
  the backup bucket handle and its reload, and the approver password check;
* the result, or the error kind, status, code, message and the kind of its ``from`` cause;
* the end state as a difference from the start state (documents and objects created,
  removed or changed), and for the main worlds the full list of what is left.

The real helpers run unmasked: _retention_backup_bucket, _store_retention_backup,
_purge_expired_game_states, _commit_retention_batch, _complete_retention_storage_cleanup
and the module level _expired_* collectors and retention_deletion_preview_hash. Only the
approver password check (identity._auth_request), the clock (time.time, datetime.now) and
uuid.uuid4 of cloud.evaluation_materials are replaced.

Set iteration. The method walks the sets v_ids, media_candidate_ids,
truly_orphaned_media_ids and affected_answer_ids, and then lists built from them
(gradings, deliberations, transcripts, version media, media documents, answers, and the
journal's media_blobs) both while taking the backup, while filling the batch and during
Storage cleanup. String set order changes between Python processes, so each pass of one of
those loops is recorded as one group whose iterations are sorted as whole units (calls inside
an iteration keep their order; the number of iterations and the group's position are exact).
The loops are found by their header text (LOOP_HEADERS) with a line tracer. The same lists
inside written content (backup JSON, journal media_blobs/failed_media) are sorted by id
before hashing. The world ``single_sets`` has one element in every such set.

Fault sweep. The world ``full`` is run again once per storage call k = 1..N of its normal
run (in canonical order), with that call raising; writes are also tried "applied, then
raising". Each run keeps its error, the calls after the fault, the end state difference and
a hash of its whole call list.

Regenerate the fixture ONLY from the pre-split code (never from the split code), from the
repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_retention_deletion_cloud import record; record()"

Since the split (commit 6e26a919) the work tree holds the split code: load
``git show 216a841f:cloud/evaluation_materials.py`` into the module in memory (compile and exec
it into ``cloud.evaluation_materials.__dict__`` under its own file name, registered in linecache
and TARGET_FILES) before calling ``record()``. The two passing limit cases (350 game content
targets, 448 planned deletes) keep only call counts per kind and hashes of the full call list and
end state difference, to keep the fixture small.

``record()`` is never called while the tests run; the tests only replay. Synthetic data only;
no emulator, network or real account.
"""
import hashlib
import json
import linecache
import os
import sys
import threading
import types
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
for _path in (ROOT, TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from cloud import evaluation_materials as em  # noqa: E402
from test_firebase_backup import FakeBucket, FakeFirestore  # noqa: E402
from test_game_state_retention import FailingBucket  # noqa: E402

FIXTURE = Path(TESTS) / "fixtures" / "retention_deletion_cloud_golden_4_5.json"
FIXED_NOW = datetime(2026, 11, 20, 1, 0, tzinfo=timezone.utc)
FIXED_TS = FIXED_NOW.timestamp()
OLD = "2026-09-01T00:00:00+00:00"          # before the 30 day cutoff (2026-10-21T01:00)
RECENT = "2026-11-10T00:00:00+00:00"       # after it
OLD_DT = datetime(2026, 9, 1, tzinfo=timezone.utc)
RECENT_DT = datetime(2026, 11, 10, tzinfo=timezone.utc)
BACKUP_BUCKET = "synthetic-retention-backups"
MEDIA_BUCKET = "synthetic-student-media"
PASSWORD = "synthetic-approver-password"

LOOP_HEADERS = (
    "for vid in v_ids:",
    "for mid in media_candidate_ids:",
    "for mid in truly_orphaned_media_ids:",
    "for aid in affected_answer_ids:",
    "for m in media_docs_to_delete:",
    "for g in gradings_to_delete:",
    "for d in deliberations_to_delete:",
    "for tr in transcripts_to_delete:",
    "for avm in avm_to_delete:",
    "for ans in answers_to_delete:",
    'for item in operation.get("media_blobs", []):',
)
# Extra file names whose frames are traced like cloud/evaluation_materials.py
# (used only by out-of-tree mutation checks that compile a changed copy in memory).
TARGET_FILES = set()
WRITE_PREFIXES = ("fs.set ", "fs.create ", "fs.update ", "fs.delete ", "fs.commit", "media.upload ",
                  "media.delete ", "backup.upload ", "backup.delete ")
BACKUP_SET_LISTS = ("gradings", "deliberations", "transcripts", "version_media", "media", "answers")


class InjectedFault(RuntimeError):
    pass


# ---------------------------------------------------------------- values
def _default(value):
    if isinstance(value, datetime):
        return {"$dt": value.isoformat()}
    if isinstance(value, (set, frozenset)):
        return {"$set": sorted(value)}
    if isinstance(value, bytes):
        return {"$bytes": len(value), "sha256": hashlib.sha256(value).hexdigest()}
    raise TypeError(type(value).__name__)


def jsonable(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=_default))


def _canon(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _sorted_rows(rows):
    return sorted(rows, key=_canon) if isinstance(rows, list) else rows


def normalize(value):
    """JSON form; lists whose order comes from set iteration are sorted (see module docstring)."""
    value = jsonable(value)
    if isinstance(value, dict):
        for key in ("media_blobs", "failed_media"):
            if key in value:
                value[key] = _sorted_rows(value[key])
        if "versions" in value and "gradings" in value:
            for key in BACKUP_SET_LISTS:
                if key in value:
                    value[key] = _sorted_rows(value[key])
    return value


def _sha(data):
    return hashlib.sha256(data).hexdigest()


class Recorder:
    def __init__(self, faults=(), coverage=None):
        self.log = []
        self.values = {}
        self.active = False
        self.faults = [dict(fault, seen=0) for fault in faults]
        self.coverage = coverage

    def value(self, data):
        data = normalize(data)
        key = _sha(_canon(data).encode("utf-8"))[:12]
        self.values[key] = data
        return "#" + key

    def op(self, text):
        if self.active:
            self.log.append(("op", text))

    def io(self, pre, apply, describe=None):
        if not self.active:
            return apply()
        index = len(self.log)
        self.log.append(("call", pre))
        fault = None
        for item in self.faults:
            if pre.startswith(item["match"]):
                item["seen"] += 1
                if item["seen"] == item.get("nth", 1):
                    fault = item
        if fault is not None and fault["mode"] == "raise":
            self.log.append(("fault", "raise"))
            raise InjectedFault("injected fault")
        result = apply()
        if describe is not None:
            self.log[index] = ("call", pre + " -> " + describe(result))
        if fault is not None:
            self.log.append(("fault", "after"))
            raise InjectedFault("injected fault")
        return result


# ---------------------------------------------------------------- Firestore wrappers
class RecDocRef:
    def __init__(self, inner, rec):
        self.inner = inner
        self.rec = rec
        self.id = inner.id
        self.path = inner.path

    def get(self, transaction=None):
        return self.rec.io(f"fs.get {self.path}", lambda: self.inner.get(),
                           lambda snap: "exists" if snap.exists else "missing")

    def set(self, data):
        return self.rec.io(f"fs.set {self.path} {self.rec.value(data)}", lambda: self.inner.set(data))

    def create(self, data):
        return self.rec.io(f"fs.create {self.path} {self.rec.value(data)}", lambda: self.inner.create(data))

    def update(self, data):
        return self.rec.io(f"fs.update {self.path} {self.rec.value(data)}", lambda: self.inner.update(data))

    def delete(self, option=None):
        return self.rec.io(f"fs.delete {self.path}", lambda: self.inner.delete(option))


class RecQuery:
    def __init__(self, inner, rec, text):
        self.inner = inner
        self.rec = rec
        self.text = text

    def where(self, field, op, value):
        return RecQuery(self.inner.where(field, op, value), self.rec, f"{self.text} [{field}{op}{value!r}]")

    def limit(self, count):
        return RecQuery(self.inner.limit(count), self.rec, f"{self.text} [limit {count}]")

    def stream(self):
        rows = self.rec.io(f"fs.stream {self.text}", lambda: list(self.inner.stream()),
                           lambda snaps: "[" + ",".join(snap.id for snap in snaps) + "]")
        return iter(rows)


class RecCollection(RecQuery):
    def document(self, doc_id):
        return RecDocRef(self.inner.document(doc_id), self.rec)


class RecBatch:
    def __init__(self, inner, rec):
        self.inner = inner
        self.rec = rec

    def delete(self, ref):
        self.rec.op(f"batch.delete {ref.path}")
        self.inner.delete(ref.inner)

    def set(self, ref, data):
        self.rec.op(f"batch.set {ref.path} {self.rec.value(data)}")
        self.inner.set(ref.inner, data)

    def create(self, ref, data):
        self.rec.op(f"batch.create {ref.path} {self.rec.value(data)}")
        self.inner.create(ref.inner, data)

    def commit(self):
        return self.rec.io(f"fs.commit ops={len(self.inner.ops)}", self.inner.commit)


class RecFirestore:
    def __init__(self, inner, rec):
        self.inner = inner
        self.rec = rec

    def collection(self, name):
        return RecCollection(self.inner.collection(name), self.rec, name)

    def batch(self):
        self.rec.op("batch")
        return RecBatch(self.inner.batch(), self.rec)


# ---------------------------------------------------------------- Storage wrappers
class LockedBucket(FakeBucket):
    def __init__(self, name, locked=True):
        super().__init__(name)
        self.retention_policy_locked = locked
        self.retention_period = 365 * 86400
        self.retention_policy_effective_time = FIXED_NOW - timedelta(days=1)

    def reload(self):
        return None


class RecBlob:
    def __init__(self, inner, rec, label):
        self.inner = inner
        self.rec = rec
        self.label = label
        self.name = inner.name

    @property
    def generation(self):
        return self.inner.generation

    @property
    def size(self):
        return self.inner.size

    def exists(self):
        return self.rec.io(f"{self.label}.exists {self.name}", self.inner.exists, str)

    def reload(self):
        return self.rec.io(f"{self.label}.reload {self.name}", self.inner.reload)

    def download_as_bytes(self, **kwargs):
        return self.rec.io(f"{self.label}.download {self.name} {sorted(kwargs.items())}",
                           lambda: self.inner.download_as_bytes(**kwargs),
                           lambda data: f"len={len(data)} {_payload_ref(self.rec, data)}")

    def upload_from_string(self, payload, content_type=None, if_generation_match=None):
        text = f"{self.label}.upload {self.name} len={len(payload)} {_payload_ref(self.rec, payload)} " \
               f"ct={content_type} igm={if_generation_match}"
        return self.rec.io(text, lambda: self.inner.upload_from_string(
            payload, content_type=content_type, if_generation_match=if_generation_match))

    def delete(self, if_generation_match=None):
        return self.rec.io(f"{self.label}.delete {self.name} igm={if_generation_match}",
                           lambda: self.inner.delete(if_generation_match=if_generation_match))


def _payload_ref(rec, payload):
    try:
        return rec.value(json.loads(payload.decode("utf-8")))
    except (ValueError, UnicodeDecodeError):
        return "sha=" + _sha(payload)[:12]


class RecBucket:
    def __init__(self, inner, rec, label):
        self.inner = inner
        self.rec = rec
        self.label = label
        self.name = inner.name

    def __getattr__(self, name):
        if name.startswith("retention_"):
            return getattr(self.inner, name)
        raise AttributeError(name)

    def blob(self, name, generation=None):
        return RecBlob(self.inner.blob(name, generation), self.rec, self.label)

    def list_blobs(self, prefix="", max_results=None):
        blobs = self.rec.io(f"{self.label}.list prefix={prefix} max={max_results}",
                            lambda: list(self.inner.list_blobs(prefix=prefix, max_results=max_results)),
                            lambda items: "[" + ",".join(blob.name for blob in items) + "]")
        return iter(RecBlob(blob, self.rec, self.label) for blob in blobs)

    def reload(self):
        return self.rec.io(f"{self.label}.bucket_reload {self.name}", self.inner.reload)


class RecStorage:
    def __init__(self, rec, buckets):
        self.rec = rec
        self.buckets = buckets

    def bucket(self, name, app=None):
        self.rec.op(f"storage.bucket {name} app={'identity.app' if app is not None else None}")
        if name not in self.buckets:
            self.buckets[name] = LockedBucket(name, locked=False)
        return RecBucket(self.buckets[name], self.rec, "backup")


class RecIdentity:
    def __init__(self, rec):
        self.rec = rec
        self.app = object()
        self.settings = types.SimpleNamespace(mode="cloud", project_id="demo-synthetic")

    def authorize_teacher_class(self, uid, class_id, action=None):
        return None

    def _auth_request(self, name, body):
        def apply():
            if body.get("password") != PASSWORD:
                raise RuntimeError("INVALID_PASSWORD")
            return {}
        return self.rec.io(f"auth.{name} email={body.get('email')} returnSecureToken={body.get('returnSecureToken')}",
                           apply)


# ---------------------------------------------------------------- clock, uuid, tracer
class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW if tz is not None else FIXED_NOW.replace(tzinfo=None)


class _Uuid:
    def __init__(self):
        self.count = 0

    def uuid4(self):
        self.count += 1
        return types.SimpleNamespace(hex=f"5eed{self.count:028x}")


@contextmanager
def patched_module(uuids):
    real_time = em.time
    fake_time = types.SimpleNamespace(time=lambda: FIXED_TS, monotonic=real_time.monotonic)
    with mock.patch.object(em, "time", fake_time), mock.patch.object(em, "datetime", FixedDatetime), \
            mock.patch.object(em, "uuid", uuids):
        yield


_LOOP_ENDS = {}


def _loop_end(filename, header_line):
    """Last line of the for statement that starts at header_line (from the traced source)."""
    key = (filename, header_line)
    if key not in _LOOP_ENDS:
        import ast
        tree = ast.parse("".join(linecache.getlines(filename)))
        for node in ast.walk(tree):
            if isinstance(node, ast.For):
                _LOOP_ENDS[(filename, node.lineno)] = node.end_lineno
    return _LOOP_ENDS[key]


def _make_tracer(rec):
    files = {em.__file__} | TARGET_FILES

    def global_trace(frame, event, arg):
        if frame.f_code.co_filename not in files:
            return None
        state = {"pending": None}

        def local(frame, event, arg):
            if event == "line":
                if rec.coverage is not None and frame.f_code.co_name == "execute_retention_deletion":
                    rec.coverage.add(frame.f_lineno)
                text = linecache.getline(frame.f_code.co_filename, frame.f_lineno)
                pending = state["pending"]
                if pending is not None:
                    state["pending"] = None
                    header, header_line = pending
                    if rec.active:
                        end_line = _loop_end(frame.f_code.co_filename, header_line)
                        inside = header_line < frame.f_lineno <= end_line
                        rec.log.append(("iter" if inside else "end", header))
                stripped = text.strip()
                if stripped in LOOP_HEADERS:
                    state["pending"] = (stripped, frame.f_lineno)
            elif event == "return" and state["pending"] is not None:
                if rec.active:
                    rec.log.append(("end", state["pending"][0]))
                state["pending"] = None
            return local
        return local
    return global_trace


# ---------------------------------------------------------------- normalized call list
def normalize_log(raw):
    """Calls as strings; each pass of a set-ordered loop becomes a group of sorted iterations."""
    items = []
    group = None
    current = None

    def close(interrupted):
        nonlocal group, current
        if current is not None:
            group["iterations"].append(current)
        group["iterations"].sort(key=_canon)
        if interrupted:
            group["interrupted"] = True
        items.append(group)
        group = None
        current = None

    for kind, text in raw:
        if kind in ("iter", "end"):
            if group is not None and group["loop"] != text:
                close(True)
            if group is None:
                group = {"loop": text, "iterations": []}
            if current is not None:
                group["iterations"].append(current)
                current = None
            if kind == "iter":
                current = []
            else:
                close(False)
            continue
        entry = text if kind == "call" else ("!fault " + text if kind == "fault" else "~" + text)
        if current is not None:
            current.append(entry)
        else:
            items.append(entry)
    if group is not None:
        close(True)
    return items


def flatten(items):
    out = []
    for item in items:
        if isinstance(item, dict):
            for iteration in item["iterations"]:
                out.extend(iteration)
        else:
            out.append(item)
    return out


# ---------------------------------------------------------------- worlds
def _put(db, collection, doc_id, data):
    db.collection(collection).document(doc_id).set(data)


def seed_base(db, approver="t2", days=30, policy_status="approved", class_owner="t1"):
    _put(db, "teachers", "t1", {"uid": "u1", "email": "t1@example.invalid", "name": "합성 담임"})
    _put(db, "teachers", "t2", {"uid": "u2", "email": "t2@example.invalid", "name": "합성 승인자"})
    _put(db, "teachers", "t3", {"uid": "u3", "email": "t3@example.invalid", "name": "합성 타교사"})
    _put(db, "classes", "c1", {"owner_id": class_owner, "name": "합성 1반"})
    _put(db, "classes", "c2", {"owner_id": "t3", "name": "합성 2반"})
    if policy_status is not None:
        policy = {"status": policy_status, "approver_2": approver}
        if days != "absent":
            policy["retention_days"] = days
        _put(db, "retentionPolicies", "c1", policy)
    _put(db, "retentionPolicies", "c2", {"status": "approved", "retention_days": 30, "approver_2": "t1"})


def _server_state(db, bucket, install, class_id, updated, doc_id=None, retired=1, extra=1):
    prefix = f"server-game-states/{install}/{class_id}/"
    body = prefix + "0123456789abcdef0123456789abcdef.json"
    bucket.put(body, b'{"student":"synthetic"}')
    retired_rows = []
    for index in range(retired):
        name = prefix + f"{index:032x}.json"
        bucket.put(name, b"{}")
        retired_rows.append({"object": name, "at": 1.0})
    for index in range(extra):
        bucket.put(prefix + f"ffffffffffffffffffffffffffff{index:04x}.json", b"{}")
    _put(db, "serverGameStates", doc_id or f"{install}__{class_id}", {
        "install_id": install, "class_id": class_id, "owner_id": "t1", "game_id": "g", "object": body,
        "generation": 1, "updated_at": updated, "retired_objects": retired_rows, "rev": 1, "fence": 1})
    return body


def _engine_state(db, bucket, game, class_id, updated, lease=True, count=2):
    prefix = f"engines/{game}/{class_id}/"
    for index in range(count):
        bucket.put(prefix + f"{index:032x}.json", b"{}")
    _put(db, "engineStates", f"{game}__{class_id}", {
        "game_id": game, "class_id": class_id, "object": prefix + f"{count - 1:032x}.json", "updated_at": updated})
    if lease:
        _put(db, "engineLeases", f"{game}__{class_id}", {"runtime_id": "r", "class_id": class_id, "fence": 1})


def seed_full(db, media):
    """Every kind of target, with things that must stay: recent, other class, still-linked media."""
    for aid, class_id in (("a1", "c1"), ("a2", "c1"), ("a9", "c2")):
        _put(db, "assignments", aid, {"class_id": class_id, "snapshot": {"title": f"합성 과제 {aid}"}})
    for ans, aid in (("ans1", "a1"), ("ans2", "a1"), ("ans3", "a2"), ("ans9", "a9")):
        _put(db, "answers", ans, {"assignment_id": aid, "student_id": "s-" + ans, "text": "합성 답안"})
    versions = (
        ("v1", "ans1", "a1", OLD),      # only version of ans1 -> ans1 goes too
        ("v2", "ans2", "a1", OLD),      # ans2 keeps v3
        ("v3", "ans2", "a1", RECENT),
        ("v4", "ans3", "a1", OLD),      # stored under a1, answer belongs to a2: seen twice
        ("v5", "ans4", "a2", OLD),      # answer document is missing
        ("v6", None, "a2", OLD),        # no answer link
        ("v9", "ans9", "a9", OLD),      # other class
    )
    for vid, ans, aid, saved in versions:
        row = {"id": vid, "assignment_id": aid, "saved_at": saved, "text": "합성 버전 " + vid}
        if ans:
            row["answer_id"] = ans
        _put(db, "answerVersions", vid, row)
    for gid, vid in (("g1", "v1"), ("g2", "v2"), ("g3", "v3"), ("g9", "v9")):
        _put(db, "gradingResults", gid, {"answer_version_id": vid, "score": 3})
    for did, vid in (("d1", "v1"), ("d3", "v3")):
        _put(db, "aiVirtualDeliberations", did, {"version_id": vid, "summary": "합성"})
    for tid, vid, mid in (("tr1", "v1", "m1"), ("tr2", "v2", None), ("tr3", None, "m1"), ("tr4", "v3", "m2")):
        _put(db, "answerTranscripts", tid, {"version_id": vid, "media_id": mid, "text": "합성 전사"})
    for lid, vid, mid in (("avm1", "v1", "m1"), ("avm2", "v2", "m2"), ("avm3", "v3", "m2"),
                          ("avm4", "v4", "m3"), ("avm5", "v5", None), ("avm6", "v6", "m5")):
        row = {"version_id": vid}
        if mid:
            row["media_id"] = mid
        _put(db, "answerVersionMedia", lid, row)
    for mid in ("m1", "m2", "m5"):
        _put(db, "answerMedia", mid, {"kind": "audio", "size": 4})
    media.put("media/m1", b"m1-bytes")
    media.put("media/m2", b"m2-bytes")
    for jid, class_id, created in (("j1", "c1", OLD), ("j2", "c1", RECENT), ("j3", "c1", "not a time"),
                                   ("j9", "c2", OLD)):
        _put(db, "aiAuthoringJobs", jid, {"class_id": class_id, "created_at": created, "question_type": "essay",
                                          "count": 2})
    _put(db, "gameContentSessions", "s1", {"class_id": "c1", "status": "ended", "ended_at": OLD})
    _put(db, "gameContentSessions", "s2", {"class_id": "c1", "status": "running", "created_at": OLD})
    _put(db, "gameContentSessions", "s3", {"class_id": "c1", "status": "completed", "completed_at": RECENT})
    _put(db, "gameContentSessions", "s9", {"class_id": "c2", "status": "ended", "ended_at": OLD})
    _put(db, "gameContentAttempts", "at1", {"session_id": "s1", "class_id": "c1"})
    _put(db, "gameContentAttempts", "at2", {"session_id": "s1", "class_id": "c2"})
    _put(db, "gameContentProgress", "pr1", {"session_id": "s1", "class_id": "c1"})
    _put(db, "gameRooms", "r1", {"class_id": "c1", "content_session_id": "s1", "status": "ended"})
    _put(db, "gameRooms", "r2", {"class_id": "c1", "game_id": "gx", "run_id": "run1", "status": "running"})
    _put(db, "gameSdkContentProgress", "sp1", {"class_id": "c1", "game_id": "gx", "run_id": "run1", "updated_at": OLD})
    _put(db, "gameSdkContentProgress", "sp2", {"class_id": "c1", "game_id": "gy", "run_id": "run2", "updated_at": OLD})
    _put(db, "gameSdkContentProgress", "sp3", {"class_id": "c1", "game_id": "gy", "run_id": "run3",
                                                "updated_at": RECENT})
    _put(db, "classroomDiagnosticSessions", "ds1", {"class_id": "c1", "status": "ended", "ended_at": OLD})
    _put(db, "classroomDiagnosticSessions", "ds2", {"class_id": "c1", "status": "active", "ended_at": OLD})
    _put(db, "classroomDiagnosticSubmissions", "sub1", {"class_id": "c1", "session_id": "ds1", "answer": "합성"})
    _put(db, "classroomDiagnosticEvents", "ev1", {"id": 1, "class_id": "c1", "session_id": "ds1"})
    _put(db, "guardianReports", "gr1", {"class_id": "c1", "created_at": OLD})
    _put(db, "guardianReports", "gr2", {"class_id": "c1", "created_at": RECENT})
    _put(db, "guardianReports", "gr9", {"class_id": "c2", "created_at": OLD})
    _put(db, "guardianNotices", "n1", {"class_id": "c1", "updated_at": OLD})
    _put(db, "guardianNoticeReads", "rd1", {"class_id": "c1", "notice_id": "n1", "read_at": RECENT})
    _put(db, "guardianMessages", "gm1", {"class_id": "c1", "created_at": OLD})
    _put(db, "guardianMessages", "gm2", {"class_id": "c1", "created_at": RECENT})
    _put(db, "attendanceRecords", "ar1", {"class_id": "c1", "updated_at": OLD})
    _server_state(db, media, "install-1", "c1", OLD_DT)
    _server_state(db, media, "install-2", "c1", OLD_DT, doc_id="wrong-id", retired=0, extra=0)
    _engine_state(db, media, "game-a", "c1", OLD_DT)
    _engine_state(db, media, "game-b", "c1", RECENT_DT, lease=False, count=1)
    _server_state(db, media, "install-1", "c2", OLD_DT, retired=0, extra=0)


def seed_single(db, media):
    """One element in every set the method walks, so the order inside a group is fixed too."""
    _put(db, "assignments", "a1", {"class_id": "c1"})
    _put(db, "answers", "ans1", {"assignment_id": "a1"})
    _put(db, "answerVersions", "v1", {"id": "v1", "answer_id": "ans1", "assignment_id": "a1", "saved_at": OLD})
    _put(db, "gradingResults", "g1", {"answer_version_id": "v1"})
    _put(db, "aiVirtualDeliberations", "d1", {"version_id": "v1"})
    _put(db, "answerTranscripts", "tr1", {"version_id": "v1", "media_id": "m1"})
    _put(db, "answerVersionMedia", "avm1", {"version_id": "v1", "media_id": "m1"})
    _put(db, "answerMedia", "m1", {"kind": "image"})
    media.put("media/m1", b"single-media")


def seed_nothing(db, media):
    """Only records that must stay: recent, other class, running."""
    _put(db, "assignments", "a1", {"class_id": "c1"})
    _put(db, "answers", "ans1", {"assignment_id": "a1"})
    _put(db, "answerVersions", "v1", {"id": "v1", "answer_id": "ans1", "assignment_id": "a1", "saved_at": RECENT})
    _put(db, "gradingResults", "g1", {"answer_version_id": "v1"})
    _put(db, "guardianReports", "gr9", {"class_id": "c2", "created_at": OLD})
    _put(db, "gameContentSessions", "s2", {"class_id": "c1", "status": "running", "created_at": OLD})
    _engine_state(db, media, "game-b", "c1", RECENT_DT, lease=False, count=1)


def seed_game_content_big(count):
    def seed(db, media):
        _put(db, "gameContentSessions", "s1", {"class_id": "c1", "status": "ended", "ended_at": OLD})
        for index in range(count - 1):
            _put(db, "gameContentAttempts", f"at{index:03d}", {"session_id": "s1", "class_id": "c1"})
    return seed


def seed_reports_big(count, game_content=0):
    def seed(db, media):
        for index in range(count):
            _put(db, "guardianReports", f"gr{index:03d}", {"class_id": "c1", "created_at": OLD})
        if game_content:
            seed_game_content_big(game_content)(db, media)
    return seed


def seed_held(db, media):
    seed_single(db, media)
    _server_state(db, media, "install-1", "c1", OLD_DT)
    _engine_state(db, media, "game-a", "c1", OLD_DT)


def seed_journal_taken(db, media):
    seed_held(db, media)
    # The id the fixed uuid gives the journal is already used.
    _put(db, "retentionDeletionLogs", "5eed0000000000000000000000000001", {"status": "completed", "class_id": "c9"})


HELD_BODY = "server-game-states/install-3/c1/0123456789abcdef0123456789abcdef.json"
ENGAGEMENT_STAMPS = (
    ("guardianMessages", "created_at"), ("guardianTranslationDrafts", "created_at"),
    ("guardianNotices", "updated_at"), ("guardianNoticeVersions", "published_at"),
    ("guardianNoticeReads", "first_read_at"), ("guardianNoticeReplies", "created_at"),
    ("attendanceRecords", "updated_at"), ("attendanceChanges", "changed_at"),
    ("guardianAbsenceNotices", "updated_at"),
)


def seed_distinct(db, media):
    """Every count in the result and the journal is nonzero and differs from the others of its kind.

    versions 9, answers 3, media 2, transcripts 6, gradings 7, deliberations 4, version media 8,
    AI jobs 5, guardian reports 10; game content sessions 1, attempts 3, progress 2, rooms 4,
    SDK progress 5; diagnostic sessions 1, submissions 2, events 3; guardian engagement 1..9 in
    collection order; game saves: server 2 purged + 1 held, engine 4, leases 3, objects 15,
    needs review 5. With HELD_BODY failing, one server save is held.
    """
    _put(db, "assignments", "a1", {"class_id": "c1"})
    for ans in ("ans1", "ans2", "ans3", "ans4"):
        _put(db, "answers", ans, {"assignment_id": "a1"})
    owners = {"v1": "ans1", "v2": "ans1", "v3": "ans2", "v4": "ans3"}
    for n in range(1, 10):
        vid = f"v{n}"
        _put(db, "answerVersions", vid, {"id": vid, "answer_id": owners.get(vid, "ans4"), "assignment_id": "a1",
                                         "saved_at": OLD})
    _put(db, "answerVersions", "v10", {"id": "v10", "answer_id": "ans4", "assignment_id": "a1", "saved_at": RECENT})
    for n in range(1, 8):
        _put(db, "gradingResults", f"g{n}", {"answer_version_id": f"v{n}"})
    for n in range(1, 5):
        _put(db, "aiVirtualDeliberations", f"d{n}", {"version_id": f"v{n}"})
        _put(db, "answerTranscripts", f"tr{n}", {"version_id": f"v{n}", "media_id": None})
    _put(db, "answerTranscripts", "tr5", {"version_id": None, "media_id": "ma"})
    _put(db, "answerTranscripts", "tr6", {"version_id": None, "media_id": "mb"})
    links = {1: "ma", 2: "mb", 3: "mc"}
    for n in range(1, 9):
        row = {"version_id": f"v{n}"}
        if n in links:
            row["media_id"] = links[n]
        _put(db, "answerVersionMedia", f"avm{n}", row)
    _put(db, "answerVersionMedia", "avm9", {"version_id": "v10", "media_id": "mc"})
    for mid in ("ma", "mb", "mc"):
        _put(db, "answerMedia", mid, {"kind": "audio"})
        media.put("media/" + mid, mid.encode("ascii") + b"-bytes")
    for n in range(1, 6):
        _put(db, "aiAuthoringJobs", f"j{n}", {"class_id": "c1", "created_at": OLD})
    for n in range(1, 11):
        _put(db, "guardianReports", f"gr{n:02d}", {"class_id": "c1", "created_at": OLD})
    _put(db, "gameContentSessions", "s1", {"class_id": "c1", "status": "ended", "ended_at": OLD})
    for collection, prefix, count in (("gameContentAttempts", "at", 3), ("gameContentProgress", "pr", 2)):
        for n in range(1, count + 1):
            _put(db, collection, f"{prefix}{n}", {"session_id": "s1", "class_id": "c1"})
    for n in range(1, 5):
        _put(db, "gameRooms", f"r{n}", {"class_id": "c1", "content_session_id": "s1", "status": "ended"})
    for n in range(1, 6):
        _put(db, "gameSdkContentProgress", f"sp{n}", {"class_id": "c1", "game_id": "gz", "run_id": f"run{n}",
                                                       "updated_at": OLD})
    _put(db, "classroomDiagnosticSessions", "ds1", {"class_id": "c1", "status": "ended", "ended_at": OLD})
    for n in range(1, 3):
        _put(db, "classroomDiagnosticSubmissions", f"sub{n}", {"class_id": "c1", "session_id": "ds1"})
    for n in range(1, 4):
        _put(db, "classroomDiagnosticEvents", f"ev{n}", {"id": n, "class_id": "c1", "session_id": "ds1"})
    for count, (collection, field) in enumerate(ENGAGEMENT_STAMPS, 1):
        for n in range(1, count + 1):
            _put(db, collection, f"{collection[:6]}{n}", {"class_id": "c1", field: OLD})
    for install in ("install-1", "install-2", "install-3"):
        _server_state(db, media, install, "c1", OLD_DT)
    for game, lease in (("game-a", True), ("game-b", True), ("game-c", True), ("game-d", False)):
        _engine_state(db, media, game, "c1", OLD_DT, lease=lease)
    for n in range(1, 4):
        _put(db, "serverGameStates", f"wrong-{n}", {"install_id": f"install-w{n}", "class_id": "c1",
                                                    "updated_at": OLD_DT})
    for n in range(1, 3):
        _put(db, "engineStates", f"bad-{n}", {"game_id": f"game-w{n}", "class_id": "c1", "updated_at": OLD_DT})


WORLDS = {
    "distinct": seed_distinct,
    "game_content_350": seed_game_content_big(350),
    "reports_448": seed_reports_big(448),
    "full": seed_full,
    "single": seed_single,
    "nothing": seed_nothing,
    "held": seed_held,
    "journal_taken": seed_journal_taken,
    "game_content_351": seed_game_content_big(351),
    "reports_449": seed_reports_big(449),
    "reports_449_game_351": seed_reports_big(449, game_content=351),
}

TEACHER = {"role": "teacher", "id": "t1", "name": "합성 담임"}


def _payload(**changes):
    payload = {"class_id": "c1", "dual_confirmed": True, "approver_2_id": "t2", "approver_2_password": PASSWORD,
               "preview_hash": "$preview"}
    for key, value in changes.items():
        if value is None:
            payload.pop(key, None)
        else:
            payload[key] = value
    return payload


# name -> spec. Keys: world, about, actor, payload, base (seed_base kwargs), mode, env, faults,
# fail_names (media objects whose delete fails), end (record the full end listing).
CASES = {
    "full_executed": dict(world="full", end=True, hash="spy",
                          about="every kind of target plus records that must stay; executed"),
    "single_sets_executed": dict(world="single", end=True,
                                 about="one element in every walked set: strict order inside groups"),
    "nothing_executed": dict(world="nothing", end=True,
                             payload=_payload(approver_2_id=None, approver_2="t2"),
                             about="nothing expired (approver given as approver_2); backup, journal, empty batch"),
    "emulator_backup_in_media_bucket": dict(world="single", mode="emulator",
                                            about="emulator mode keeps the backup in the media bucket"),
    "cleanup_pending": dict(world="full", hash="spy", fail_names=("media/m1",),
                            about="a media object delete fails after commit: cleanup_pending"),
    "game_state_held": dict(world="held", fail_names=("server-game-states/install-1/c1/"
                                                      "0123456789abcdef0123456789abcdef.json",),
                            about="a game save object cannot be deleted: pointer held, message suffix"),
    "journal_create_fails": dict(world="journal_taken",
                                 about="journal id already used: RETENTION_JOURNAL_FAILED after backup and game "
                                       "object deletes"),
    "commit_raises_but_committed": dict(world="single", faults=[{"match": "fs.commit", "mode": "after"}],
                                        about="commit raises after it applied: journal says pending, continue"),
    "commit_fails_aborted": dict(world="single", faults=[{"match": "fs.commit", "mode": "raise"}],
                                 about="commit not applied: journal set to aborted, COMMIT_FAILED"),
    "commit_fails_abort_write_fails": dict(
        world="single", faults=[{"match": "fs.commit", "mode": "raise"},
                                {"match": "fs.update retentionDeletionLogs/", "mode": "raise"}],
        about="commit not applied and the aborted journal write fails: COMMIT_UNCERTAIN"),
    "commit_fails_read_fails": dict(
        world="single", faults=[{"match": "fs.commit", "mode": "raise"},
                                {"match": "fs.get retentionDeletionLogs/", "mode": "raise"}],
        about="commit raises and the journal read fails: COMMIT_UNCERTAIN"),
    "read_after_commit_fails": dict(world="single",
                                    faults=[{"match": "fs.get retentionDeletionLogs/", "mode": "raise"}],
                                    about="commit ok, the journal read before cleanup fails: raw error"),
    "cleanup_journal_completed_write_fails": dict(
        world="single", faults=[{"match": "fs.update retentionDeletionLogs/", "mode": "raise"}],
        about="completed state cannot be written: RETENTION_CLEANUP_JOURNAL_FAILED"),
    "cleanup_journal_pending_write_fails": dict(
        world="single", fail_names=("media/m1",),
        faults=[{"match": "fs.update retentionDeletionLogs/", "mode": "raise"}],
        about="pending cleanup state cannot be written: RETENTION_CLEANUP_JOURNAL_FAILED"),
    "backup_upload_fails": dict(world="single", faults=[{"match": "backup.upload ", "mode": "raise"}],
                                about="backup cannot be stored: BACKUP_VERIFICATION_FAILED, nothing deleted"),
    "backup_bucket_not_configured": dict(world="single", env={},
                                         about="no backup bucket configured: stops before any write"),
    "backup_bucket_not_locked": dict(world="single", env={"THINKGROW_RETENTION_BACKUP_BUCKET": "unlocked-bucket"},
                                     about="backup bucket without a locked policy"),
    "game_content_351_too_large": dict(world="game_content_351",
                                       about="351 game content targets: 413 before the backup"),
    "total_451_too_large": dict(world="reports_449", about="449 + 2 > 450 planned operations: 413 before the backup"),
    "both_too_large_game_first": dict(world="reports_449_game_351", about="both limits: the game limit comes first"),
    "preview_hash_missing": dict(world="single", payload=_payload(preview_hash=None), about="no preview hash"),
    "preview_hash_empty": dict(world="single", payload=_payload(preview_hash=""), about="empty preview hash"),
    "preview_hash_mismatch": dict(world="single", payload=_payload(preview_hash="0" * 64), about="stale preview hash"),
    "hash_mismatch_and_too_large": dict(world="reports_449", payload=_payload(preview_hash="0" * 64),
                                        about="hash checked before the size limits"),
    "student_actor": dict(world="single", actor={"role": "student", "id": "s1"}, about="not a teacher"),
    "no_actor": dict(world="single", actor=None, payload=_payload(class_id=None), about="no actor and no class"),
    "class_id_missing": dict(world="single", payload=_payload(class_id=None), about="no class id"),
    "class_id_not_text": dict(world="single", payload=_payload(class_id=7), about="class id not a string"),
    "class_id_too_long": dict(world="single", payload=_payload(class_id="c" * 65), about="class id over 64"),
    "class_missing": dict(world="single", payload=_payload(class_id="c404"), about="class does not exist"),
    "class_of_other_teacher": dict(world="single", payload=_payload(class_id="c2"), about="another teacher's class"),
    "other_owner_and_no_policy": dict(world="single", base=dict(class_owner="t3", policy_status=None),
                                      about="owner check before the policy check"),
    "policy_missing": dict(world="single", base=dict(policy_status=None), about="no policy"),
    "policy_not_approved": dict(world="single", base=dict(policy_status="confirmed"), about="policy not approved"),
    "policy_not_approved_and_no_dual": dict(world="single", base=dict(policy_status="confirmed"),
                                            payload=_payload(dual_confirmed=None), about="policy before dual"),
    "dual_missing": dict(world="single", payload=_payload(dual_confirmed=None), about="no dual confirmation"),
    "dual_not_true": dict(world="single", payload=_payload(dual_confirmed="true"), about="dual given as a string"),
    "dual_and_password_missing": dict(world="single", payload=_payload(dual_confirmed=False,
                                                                       approver_2_password=None),
                                      about="dual checked before the approver fields"),
    "approver_missing": dict(world="single", payload=_payload(approver_2_id=None), about="no approver id"),
    "password_missing": dict(world="single", payload=_payload(approver_2_password=None), about="no password"),
    "approver_mismatch": dict(world="single", payload=_payload(approver_2_id="t3"), about="not the policy approver"),
    "approver_mismatch_wrong_password": dict(world="single", payload=_payload(approver_2_id="t3",
                                                                              approver_2_password="wrong"),
                                             about="approver match before the password"),
    "wrong_password": dict(world="single", payload=_payload(approver_2_password="wrong"),
                           about="password check fails: INVALID_CREDENTIALS"),
    "approver_profile_missing": dict(world="nothing", base=dict(approver="t404"),
                                     payload=_payload(approver_2_id="t404"),
                                     about="approver teacher document missing: email None is sent"),
    "days_zero": dict(world="single", base=dict(days=0), about="retention_days 0"),
    "days_negative": dict(world="single", base=dict(days=-5), about="retention_days -5"),
    "days_absent": dict(world="single", base=dict(days="absent"), about="retention_days missing"),
    "days_zero_and_wrong_password": dict(world="single", base=dict(days=0),
                                         payload=_payload(approver_2_password="wrong"),
                                         about="password before the days check"),
    "days_zero_and_hash_missing": dict(world="single", base=dict(days=0), payload=_payload(preview_hash=None),
                                       about="days before the hash check"),
    "distinct_counts_executed": dict(world="distinct", fail_names=(HELD_BODY,),
                                     about="all counts differ within their kind; one game save held"),
    "distinct_counts_cleanup_pending": dict(world="distinct", fail_names=(HELD_BODY, "media/ma"),
                                            about="same world, a media delete also fails: cleanup_pending with "
                                                  "a held game save"),
    "game_content_350_passes": dict(world="game_content_350", summary=True,
                                    about="exactly 350 game content targets: allowed"),
    "planned_448_passes": dict(world="reports_448", summary=True, about="planned deletes + 2 == 450: allowed"),
}
SWEEP_CASE = "full_executed"


def build(spec, rec):
    inner_db = FakeFirestore()
    media = FailingBucket(MEDIA_BUCKET)
    media.fail_names.update(spec.get("fail_names", ()))
    seed_base(inner_db, **spec.get("base", {}))
    WORLDS[spec["world"]](inner_db, media)
    buckets = {BACKUP_BUCKET: LockedBucket(BACKUP_BUCKET)}
    service = em.EvaluationMaterialsService.__new__(em.EvaluationMaterialsService)
    service.identity = RecIdentity(rec)
    service.settings = types.SimpleNamespace(mode=spec.get("mode", "cloud"), project_id="demo-synthetic")
    service.db = RecFirestore(inner_db, rec)
    service.bucket = RecBucket(media, rec, "media")
    service.storage = RecStorage(rec, buckets)
    service.assessment = None
    service._retention_recovery_lock = threading.Lock()
    service._retention_last_recovery_at = 0.0
    return service, inner_db, media, buckets


def _state(rec, inner_db, media, buckets):
    state = {}
    for path, data in inner_db.data.items():
        state["doc:" + path] = rec.value(data)
    for label, bucket in [("media", media)] + sorted(buckets.items()):
        for name, (payload, generation) in bucket.store.items():
            state[f"obj:{label}:{name}"] = f"len={len(payload)} {_payload_ref(rec, payload)} gen={generation}"
    return state


def _diff(before, after):
    return {
        "created": {key: after[key] for key in after if key not in before},
        "removed": [key for key in before if key not in after],
        "changed": {key: after[key] for key in after if key in before and before[key] != after[key]},
    }


def _error(error):
    out = {"error": type(error).__name__, "message": str(error)}
    for attr in ("status", "code"):
        if hasattr(error, attr):
            out[attr] = getattr(error, attr)
    cause = error.__cause__
    if cause is not None:
        out["cause"] = f"{type(cause).__name__}: {cause}"
    return out


def _preview_hash(spec, service):
    """The hash a caller would send, computed in the same world before the recorded run.

    By default preview_retention_deletion gives it. For worlds where the preview cannot
    (spec "hash": "spy"; see the full world: the preview fails on a version without an
    answer id and counts answers whose document is missing), an unrecorded dry run of
    execute_retention_deletion on a fresh copy of the world reads the value it passes to
    retention_deletion_preview_hash, stopping at the hash check before any write.
    """
    with patched_module(_Uuid()):
        if spec.get("hash", "preview") == "preview":
            return service.preview_retention_deletion(TEACHER, "c1").get("preview_hash", "$no-preview")
        seen = []
        real = em.retention_deletion_preview_hash

        def spy(*args):
            seen.append(real(*args))
            return seen[-1]
        probe, _db, _media, _buckets = build(spec, Recorder())
        with mock.patch.object(em, "retention_deletion_preview_hash", spy):
            try:
                probe.execute_retention_deletion(TEACHER, _payload(preview_hash="$probe"))
            except em.IdentityError as error:
                if error.code != "PREVIEW_MISMATCH":
                    raise
        return seen[-1]


def run_case(spec, faults=None, coverage=None):
    """Seed, preview (unrecorded), execute once recorded. Returns (record, raw log, recorder)."""
    rec = Recorder(spec.get("faults", ()) if faults is None else faults, coverage)
    service, inner_db, media, buckets = build(spec, rec)
    env = spec.get("env", {"THINKGROW_RETENTION_BACKUP_BUCKET": BACKUP_BUCKET})
    actor = spec.get("actor", TEACHER)
    payload = dict(spec.get("payload") or _payload())
    with mock.patch.dict(os.environ, env, clear=False):
        if "THINKGROW_RETENTION_BACKUP_BUCKET" not in env:
            os.environ.pop("THINKGROW_RETENTION_BACKUP_BUCKET", None)
        if payload.get("preview_hash") == "$preview":
            payload["preview_hash"] = _preview_hash(spec, service)
        before = _state(rec, inner_db, media, buckets)
        with patched_module(_Uuid()):
            rec.active = True
            previous = sys.gettrace()
            sys.settrace(_make_tracer(rec))
            try:
                outcome = {"result": normalize(service.execute_retention_deletion(actor, payload))}
            except Exception as error:  # recorded, never swallowed silently
                outcome = _error(error)
            finally:
                sys.settrace(previous)
                rec.active = False
    after = _state(rec, inner_db, media, buckets)
    record = {"calls": normalize_log(rec.log), "outcome": outcome, "diff": _diff(before, after)}
    if spec.get("end"):
        record["end"] = sorted(after)
    return record, rec


def _canonical_calls(items):
    """(pre-text, occurrence) of every storage call of a normalized list, in canonical order."""
    seen = {}
    out = []
    for entry in flatten(items):
        if entry.startswith(("~", "!")):
            continue
        pre = entry.split(" -> ", 1)[0]
        seen[pre] = seen.get(pre, 0) + 1
        out.append((pre, seen[pre]))
    return out


def _tail(items):
    """Calls after the injected fault. A group cut short by the fault is replaced by its name."""
    for index, item in enumerate(items):
        if isinstance(item, dict):
            if any(entry.startswith("!fault") for it in item["iterations"] for entry in it):
                if item.get("interrupted"):
                    return ["<interrupted " + item["loop"] + ">"] + items[index + 1:]
                return items[index:]
        elif item.startswith("!fault"):
            return items[index + 1:]
    return ["<no fault>"]


def run_sweep(values):
    spec = CASES[SWEEP_CASE]
    base, rec = run_case(spec)
    values.update(rec.values)
    calls = _canonical_calls(base["calls"])
    entries = []
    for k, (pre, nth) in enumerate(calls, 1):
        modes = ["raise"] + (["after"] if pre.startswith(WRITE_PREFIXES) else [])
        for mode in modes:
            record, rec = run_case(spec, faults=[{"match": pre, "nth": nth, "mode": mode}])
            values.update(rec.values)
            if record["calls"] == base["calls"]:
                raise AssertionError(f"fault {k} {pre} did not fire")
            # A group cut short by the fault holds whichever iterations ran first: only its name is kept.
            stable = [("<interrupted " + item["loop"] + ">") if isinstance(item, dict) and item.get("interrupted")
                      else item for item in record["calls"]]
            full = _sha(_canon(stable).encode("utf-8"))[:16]
            entries.append({"k": k, "call": pre, "nth": nth, "mode": mode, "calls_sha": full,
                            "outcome": {"outcome": record["outcome"], "tail": _tail(record["calls"]),
                                        "diff": record["diff"]}})
    return {"case": SWEEP_CASE, "n": len(calls), "entries": entries}


def summarize(record):
    """Short form for the two large limit cases: call counts per kind plus hashes of the full lists.

    The kind is the call name and the collection or object folder (``~batch.delete guardianReports``);
    the hashes cover the complete normalized call list (order included) and the end state difference,
    so any change in order, content or count still fails the replay.
    """
    counts = {}
    for entry in flatten(record["calls"]):
        head, _, rest = entry.partition(" ")
        kind = head + " " + rest.split(" ", 1)[0].split("/", 1)[0] if rest else head
        counts[kind] = counts.get(kind, 0) + 1
    diff = record["diff"]
    return {
        "outcome": record["outcome"],
        "calls_summary": {"counts": counts, "total": sum(counts.values()),
                          "sha256": _sha(_canon(record["calls"]).encode("utf-8"))},
        "diff_summary": {"created": len(diff["created"]), "removed": len(diff["removed"]),
                         "changed": len(diff["changed"]), "sha256": _sha(_canon(diff).encode("utf-8"))},
    }


def build_all():
    values = {}
    cases = {}
    for name, spec in CASES.items():
        record, rec = run_case(spec)
        if spec.get("summary"):
            record = summarize(record)
        else:
            values.update(rec.values)
        record["about"] = spec["about"]
        cases[name] = record
    sweep = run_sweep(values)
    return {"cases": cases, "sweep": sweep, "values": values}


# ---------------------------------------------------------------- compact file form
class _Table:
    def __init__(self, items=None):
        self.items = list(items or [])
        self.index = {item: i for i, item in enumerate(self.items)}

    def ref(self, text):
        if text not in self.index:
            self.index[text] = len(self.items)
            self.items.append(text)
        return self.index[text]


def _pack_items(items, table):
    out = []
    for item in items:
        if isinstance(item, dict):
            packed = {"loop": item["loop"], "iterations": [[table.ref(e) for e in it] for it in item["iterations"]]}
            if item.get("interrupted"):
                packed["interrupted"] = True
            out.append(packed)
        else:
            out.append(table.ref(item))
    return out


def _unpack_items(items, strings):
    out = []
    for item in items:
        if isinstance(item, dict):
            unpacked = {"loop": item["loop"], "iterations": [[strings[e] for e in it] for it in item["iterations"]]}
            if item.get("interrupted"):
                unpacked["interrupted"] = True
            out.append(unpacked)
        else:
            out.append(strings[item])
    return out


def _pack_diff(diff, table):
    return {"created": {str(table.ref(k)): v for k, v in diff["created"].items()},
            "removed": [table.ref(k) for k in diff["removed"]],
            "changed": {str(table.ref(k)): v for k, v in diff["changed"].items()}}


def _unpack_diff(diff, strings):
    return {"created": {strings[int(k)]: v for k, v in diff["created"].items()},
            "removed": [strings[k] for k in diff["removed"]],
            "changed": {strings[int(k)]: v for k, v in diff["changed"].items()}}


def pack(data):
    table = _Table()
    cases = {}
    for name, record in data["cases"].items():
        packed = {"about": record["about"], "outcome": record["outcome"]}
        if "calls_summary" in record:
            packed.update(calls_summary=record["calls_summary"], diff_summary=record["diff_summary"])
        else:
            packed.update(calls=_pack_items(record["calls"], table), diff=_pack_diff(record["diff"], table))
        if "end" in record:
            packed["end"] = [table.ref(k) for k in record["end"]]
        cases[name] = packed
    outcomes = []
    outcome_index = {}
    entries = []
    for entry in data["sweep"]["entries"]:
        outcome = entry["outcome"]
        packed = {"outcome": outcome["outcome"], "tail": _pack_items(outcome["tail"], table),
                  "diff": _pack_diff(outcome["diff"], table)}
        key = _canon(packed)
        if key not in outcome_index:
            outcome_index[key] = len(outcomes)
            outcomes.append(packed)
        entries.append([entry["k"], table.ref(entry["call"]), entry["nth"], entry["mode"], entry["calls_sha"],
                        outcome_index[key]])
    sweep = {"case": data["sweep"]["case"], "n": data["sweep"]["n"],
             "entry_fields": ["k", "call", "nth", "mode", "calls_sha", "outcome"],
             "entries": entries, "outcomes": outcomes}
    return {"strings": table.items, "cases": cases, "sweep": sweep, "values": data["values"]}


def unpack(packed):
    strings = packed["strings"]
    cases = {}
    for name, record in packed["cases"].items():
        unpacked = {"about": record["about"], "outcome": record["outcome"]}
        if "calls_summary" in record:
            unpacked.update(calls_summary=record["calls_summary"], diff_summary=record["diff_summary"])
        else:
            unpacked.update(calls=_unpack_items(record["calls"], strings),
                            diff=_unpack_diff(record["diff"], strings))
        if "end" in record:
            unpacked["end"] = [strings[k] for k in record["end"]]
        cases[name] = unpacked
    outcomes = [{"outcome": o["outcome"], "tail": _unpack_items(o["tail"], strings),
                 "diff": _unpack_diff(o["diff"], strings)} for o in packed["sweep"]["outcomes"]]
    entries = [{"k": k, "call": strings[call], "nth": nth, "mode": mode, "calls_sha": sha, "outcome": outcomes[o]}
               for k, call, nth, mode, sha, o in packed["sweep"]["entries"]]
    return {"cases": cases, "sweep": {"case": packed["sweep"]["case"], "n": packed["sweep"]["n"],
                                      "entries": entries},
            "values": packed["values"]}


def load_fixture():
    return unpack(json.loads(FIXTURE.read_text(encoding="utf-8")))


def uncovered_lines():
    """Body lines of execute_retention_deletion that no case runs (statement starts only)."""
    import ast
    import inspect
    source_lines, start = inspect.getsourcelines(em.EvaluationMaterialsService.execute_retention_deletion)
    tree = ast.parse("".join(line[4:] if line.startswith("    ") else line for line in source_lines))
    statement_lines = {node.lineno + start - 1 for node in ast.walk(tree.body[0])
                       if isinstance(node, ast.stmt) and node is not tree.body[0]}
    covered = set()
    for spec in CASES.values():
        run_case(spec, coverage=covered)
    return sorted(statement_lines - covered)


def record():
    data = build_all()
    packed = pack(data)
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(packed, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    missed = uncovered_lines()
    print(f"wrote {FIXTURE} ({FIXTURE.stat().st_size} bytes); cases={len(data['cases'])} "
          f"sweep n={data['sweep']['n']} runs={len(data['sweep']['entries'])} "
          f"outcomes={len(packed['sweep']['outcomes'])}; uncovered lines={missed}")
