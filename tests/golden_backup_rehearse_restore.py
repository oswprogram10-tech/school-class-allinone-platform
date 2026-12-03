"""Synthetic worlds and a replay harness for the restore rehearsal golden (plan 4-5, step c4).

tests/fixtures/backup_rehearse_restore_golden_4_5.json was recorded from
BackupRehearsalMixin.rehearse_restore (cloud/backup_rehearsal.py) BEFORE that
method was split into smaller private methods, and is replayed afterwards.

A world is a real backup made by the real service code (create_backup) in the
in-memory Firestore/Storage fakes of tests/test_firebase_backup.py: a teacher, a
class, a student and learning records, ordinary attachments, an engine state and
a server game state (one with a body, one without), a versioned game module and
its archive that share one storage prefix, a shared game, a game submission, a
server game source with its server-run module, a product pointer, another
teacher's data, and the leftovers of a different rehearsal namespace. The clock
is frozen while the world is built so that every backup byte is the same in
every process. Each case copies the world, applies its setup (seeded objects,
a re-signed manifest, tampered bytes), and calls ``service.rehearse_restore``
once with the real ``_load_completed_run``, ``_load_manifest``,
``_verify_manifest_objects``, ``_read_object``, ``_boundary_ok``,
``_rehearsal_collection``, ``_module_archive_index``, ``_to_firestore``,
``_cleanup_rehearsal`` (spied, then called), ``_backup_bucket``,
``_media_bucket`` and ``validate_restore_target``. Only
``cloud.backup_rehearsal._now`` is patched during the call.

Recorded per case, in call order: every Firestore read (get, stream with its
limit and the ids it yielded), write (create with the sha256 of the written
document; the documents themselves are listed under "docs") and delete (with
its precondition), every Storage call on the backup and media buckets (exists,
reload, download with its generation precondition and the sha256 of the bytes,
upload with path, length, sha256, content type and precondition, list with its
prefix, delete with its precondition), any exception a call raised, and the
arguments handed to ``_cleanup_rehearsal`` (including ``uncertain``). Then the
result or the error (kind, status, code, message, ``raise ... from`` cause),
the end state as a difference from the start state (documents and objects that
appeared, disappeared or changed), and whether everything outside the
rehearsal namespace is exactly as it was.

The failure sweep reruns the full world (cleanup on) once per storage call k
of the normal run with call k raising: before it takes effect, and for writes
also after it took effect (1494 runs). The calls before k are the normal run's, so only
the calls after the faulted one are stored, and neighbouring k whose stored calls and
outcome are the same are kept as one range (213 ranges).

No code path iterates a set while calling storage: restored_module_prefixes is
only tested for membership, and _cleanup_rehearsal walks sorted collections and
dicts/lists in insertion order. So the calls are compared in order, strictly.

Regenerate the fixture ONLY from the pre-split code (never from the split code).
The split landed after commit fa526471; from the repository root this one line
compiles that commit's cloud/backup_rehearsal.py in memory and records from it
(the work tree is not touched):

    python -B -c "import sys, subprocess; sys.path[:0] = ['.', 'tests']; from golden_backup_rehearse_restore import record; record(subprocess.run(['git', 'show', 'fa526471:cloud/backup_rehearsal.py'], capture_output=True, text=True, check=True).stdout)"

Cases added after the first recording (LATER_CASES) are numbered after the sweep in
the fixture, so the earlier part of the fixture stays as it was first written.

``record()`` is never called while the tests run; the tests only replay.
Synthetic data only; no emulator, network or real account.
"""
import copy
import hashlib
import io
import json
import os
import sys
import types
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
TESTS = str(Path(__file__).resolve().parent)
for _path in (str(ROOT), TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_firebase_backup as F  # noqa: E402
from backup_time_patch import patch_backup_now  # noqa: E402
from cloud import backup_manifest as M  # noqa: E402
from cloud import backup_rehearsal as rehearsal_module  # noqa: E402
from cloud import backup_snapshot as snapshot_module  # noqa: E402
from cloud.backup_service import BackupService  # noqa: E402
from cloud.identity import IdentityError  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "backup_rehearse_restore_golden_4_5.json"
FIXED_NOW = datetime(2026, 11, 20, 1, 0, tzinfo=timezone.utc)
ZIP_TIME = (2026, 1, 1, 0, 0, 0)
BUCKET_NAME = "demo-think-grow.appspot.com"
ACTORS = {
    "teacher": {"id": "t1", "role": "teacher"},
    "other_teacher": {"id": "t2", "role": "teacher"},
    "unknown_teacher": {"id": "t9", "role": "teacher"},
    "student": {"id": "s1", "role": "student"},
    "nobody": None,
}
RUN_ID = BackupService._run_id_for("t1", "golden")
RUN_PREFIX = M.OBJECT_PREFIX + RUN_ID + "/"  # spelled "$RUN/" in the recorded call lines
NS = "drill"


class InjectedFault(Exception):
    """Raised by the recording fakes in place of (or right after) one storage call."""


class SecondInjectedFault(InjectedFault):
    """A second injected fault in the same run, so the record shows which of the two escaped."""


class FrozenDatetime(datetime):
    """Stands in for ``datetime`` in the fake and the snapshot reader while a world is built."""

    @classmethod
    def now(cls, tz=None):
        frozen = cls(2026, 11, 20, 1, 0, tzinfo=timezone.utc)
        return frozen if tz is not None else frozen.replace(tzinfo=None)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def enc(value):
    """JSON form of a stored value: datetimes, bytes and document references are spelled out."""
    if isinstance(value, datetime):
        return {"$dt": value.isoformat()}
    if isinstance(value, (bytes, bytearray)):
        return {"$bytes": f"{len(value)}:{sha(bytes(value))[:16]}"}
    if isinstance(value, F.FakeDocRef):
        return {"$ref": value.path}
    if isinstance(value, dict):
        return {str(key): enc(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [enc(item) for item in value]
    return value


def canon(value):
    return json.dumps(enc(value), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value):
    return sha(canon(value).encode("utf-8"))[:16]


def digest_of_json(content):
    """digest() of a value already in its JSON form (enc() leaves that form as it is)."""
    return digest(content)


# ---------------------------------------------------------------- recording fakes
class Recorder:
    """Shared call log, the fault switches of one run, and the document contents seen."""

    def __init__(self, hooks=None, sweep=None):
        hooks = hooks or {}
        self.calls = []
        self.kinds = []
        self.docs = {}
        self.count = 0
        self.sweep = sweep
        # [op, target, mode] or [op, target, mode, "second"] (raises SecondInjectedFault)
        self.fail = [tuple(item) + (None,) * (4 - len(item)) for item in hooks.get("fail", [])]
        self.swaps = {(label, path, nth): text for label, path, nth, text in hooks.get("download_swap", [])}
        self.before_create = {path: data for path, data in hooks.get("before_create_set", [])}
        self.after_create = {path: data for path, data in hooks.get("after_create_set", [])}
        self.downloads = {}

    def call(self, op, target, line, write, action):
        line = line.replace(RUN_PREFIX, "$RUN/")
        self.count += 1
        self.kinds.append((op, write))
        mode = None
        fault = InjectedFault
        if self.sweep and self.sweep[0] == self.count:
            mode = self.sweep[1]
        for fail_op, fail_target, fail_mode, fail_kind in self.fail:
            if fail_op == op and fail_target == target:
                mode = fail_mode
                fault = SecondInjectedFault if fail_kind == "second" else InjectedFault
        if mode == "before":
            self.calls.append(line + " !! injected before")
            raise fault(line)
        try:
            out, note = action()
        except Exception as error:
            self.calls.append(f"{line} !! {type(error).__name__}: {error}")
            raise
        self.calls.append(line + (" -> " + note if note else ""))
        if mode == "after":
            self.calls.append("  !! injected after")
            raise fault(line)
        return out


class RecQuery:
    def __init__(self, rec, inner, desc):
        self._rec = rec
        self._inner = inner
        self._desc = desc

    def where(self, field, op, value):
        return RecQuery(self._rec, self._inner.where(field, op, value), f"{self._desc} where {field}{op}{value!r}")

    def limit(self, count):
        return RecQuery(self._rec, self._inner.limit(count), f"{self._desc} limit={count}")

    def stream(self):
        def action():
            rows = list(self._inner.stream())
            return iter(rows), "[" + ",".join(row.id for row in rows) + "]"
        return self._rec.call("stream", self._desc, "stream " + self._desc, False, action)


class RecCollection(RecQuery):
    def __init__(self, rec, inner, name, db):
        super().__init__(rec, inner, name)
        self._name = name
        self._db = db

    def document(self, doc_id):
        return RecDoc(self._rec, self._inner.document(doc_id), self._db)


class RecDoc:
    def __init__(self, rec, inner, db):
        self._rec = rec
        self._inner = inner
        self._db = db
        self.id = inner.id
        self.path = inner.path

    def get(self, transaction=None):
        def action():
            snap = self._inner.get()
            if not snap.exists:
                return snap, "missing"
            return snap, "exists " + digest(snap.to_dict())
        return self._rec.call("get", self.path, "get " + self.path, False, action)

    def create(self, data):
        key = digest(data)
        self._rec.docs[key] = json.loads(canon(data))

        def action():
            if self.path in self._rec.before_create:
                self._db.data[self.path] = dict(self._rec.before_create[self.path])
                self._db.touch(self.path)
            written = self._inner.create(data)
            if self.path in self._rec.after_create:
                self._db.data[self.path] = dict(self._rec.after_create[self.path])
                self._db.touch(self.path)
            return written, f"update_time={written.update_time}"
        return self._rec.call("create", self.path, f"create {self.path} doc={key}", True, action)

    def set(self, data):
        key = digest(data)
        self._rec.docs[key] = json.loads(canon(data))
        return self._rec.call("set", self.path, f"set {self.path} doc={key}", True,
                              lambda: (self._inner.set(data), None))

    def update(self, data):
        key = digest(data)
        self._rec.docs[key] = json.loads(canon(data))
        return self._rec.call("update", self.path, f"update {self.path} doc={key}", True,
                              lambda: (self._inner.update(data), None))

    def delete(self, option=None):
        return self._rec.call("delete", self.path, f"delete {self.path} option={option}", True,
                              lambda: (self._inner.delete(option=option), None))


class RecFirestore:
    """Wraps a FakeFirestore; document()/write_option() build local values and are not storage calls."""

    def __init__(self, inner, rec):
        self._inner = inner
        self._rec = rec

    def collection(self, name):
        return RecCollection(self._rec, self._inner.collection(name), name, self._inner)

    def document(self, path):
        return self._inner.document(path)

    def write_option(self, last_update_time):
        return self._inner.write_option(last_update_time=last_update_time)

    def __getattr__(self, name):
        return getattr(self._inner, name)


class RecBlob:
    def __init__(self, rec, inner, label):
        self._rec = rec
        self._inner = inner
        self._label = label
        self.name = inner.name
        self._where = f"{label}:{inner.name}"

    @property
    def generation(self):
        return self._inner.generation

    @property
    def size(self):
        return self._inner.size

    def exists(self):
        def action():
            found = self._inner.exists()
            return found, str(found)
        return self._rec.call("exists", self._where, "exists " + self._where, False, action)

    def reload(self):
        return self._rec.call("reload", self._where, "reload " + self._where, False,
                              lambda: (self._inner.reload(), None))

    def download_as_bytes(self, **kwargs):
        def action():
            raw = self._inner.download_as_bytes(**kwargs)
            seen = self._rec.downloads.get(self._where, 0) + 1
            self._rec.downloads[self._where] = seen
            swapped = self._rec.swaps.get((self._label, self.name, seen))
            if swapped is not None:
                raw = swapped.encode("utf-8")
            return raw, f"{len(raw)}:{sha(raw)[:16]}"
        args = ",".join(f"{key}={value}" for key, value in sorted(kwargs.items()))
        return self._rec.call("download", self._where, f"download {self._where} ({args})", False, action)

    def upload_from_string(self, payload, content_type=None, if_generation_match=None):
        raw = bytes(payload)

        def action():
            self._inner.upload_from_string(payload, content_type=content_type,
                                           if_generation_match=if_generation_match)
            return None, f"generation={self._inner.generation}"
        return self._rec.call("upload", self._where,
                              f"upload {self._where} {len(raw)}:{sha(raw)[:16]} type={content_type} "
                              f"if_generation_match={if_generation_match}", True, action)

    def delete(self, if_generation_match=None):
        return self._rec.call("blob_delete", self._where,
                              f"blob_delete {self._where} if_generation_match={if_generation_match}", True,
                              lambda: (self._inner.delete(if_generation_match=if_generation_match), None))


class RecBucket:
    def __init__(self, rec, inner, label):
        self._rec = rec
        self._inner = inner
        self._label = label
        self.name = inner.name

    def blob(self, name, generation=None):
        return RecBlob(self._rec, self._inner.blob(name, generation), self._label)

    def list_blobs(self, prefix="", max_results=None):
        where = f"{self._label}:{prefix}"

        def action():
            blobs = list(self._inner.list_blobs(prefix=prefix, max_results=max_results))
            return (iter([RecBlob(self._rec, blob, self._label) for blob in blobs]),
                    "[" + ",".join(blob.name for blob in blobs) + "]")
        return self._rec.call("list", where, f"list {where} max_results={max_results}", False, action)


# ---------------------------------------------------------------- worlds
def _zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, raw in files.items():
            archive.writestr(zipfile.ZipInfo(name, date_time=ZIP_TIME), raw)
    return buffer.getvalue()


def _module_files(manifest_id, version):
    return {"manifest.json": json.dumps({"id": manifest_id, "version": version,
                                         "runtime": {"type": "static", "entry_file": "index.html"}}).encode(),
            "index.html": ("<script src='assets/game.js'></script>" + version).encode(),
            "assets/game.js": b"window.userGame = {score: 7};"}


def _put_package(db, media, collection, ident, row, manifest_id):
    files = _module_files(manifest_id, row["version"])
    raw = _zip(files)
    row.update({"package_hash": M.sha256_hex(raw), "entry_file": "index.html"})
    layout = row.setdefault("storage_layout", "versioned")
    if layout == "submission-archive-v1":
        prefix = f"game-submissions/{ident}/{row['package_hash']}/"
        row.update({"storage_prefix": prefix, "archive_object": prefix + "package.zip"})
        media.put(prefix + "package.zip", raw)
    elif layout == "share-archive-v1":
        prefix = f"game-shares/{ident}/{row['package_hash']}/"
        row.update({"storage_prefix": prefix, "archive_object": prefix + "package.zip"})
        media.put(prefix + "package.zip", raw)
    else:
        from cloud.game_service import _module_storage_prefix
        prefix = _module_storage_prefix(row.get("install_id") or row["id"], row)
        if prefix + "__package.zip" not in media.store:
            media.put(prefix + "__package.zip", raw)
            for name, content in files.items():
                media.put(prefix + name, content)
    db.collection(collection).document(ident).set(row)


def _seed_full(db, media):
    # Engine state with a body.
    raw = b'{"score":7,"players":["s1"]}'
    path = "engines/quiz/c1/" + "a" * 32 + ".json"
    media.put(path, raw)
    db.collection("engineStates").document("quiz__c1").set(
        {"game_id": "quiz", "class_id": "c1", "object": path, "generation": media.blob(path).generation,
         "bytes": len(raw), "sha256": M.sha256_hex(raw), "updated_at": F.NOW})
    # Server game state with a body, and a pointer without one.
    raw = b'{"lesson":"map","players":["s1"]}'
    path = "server-game-states/inst1/c1/" + "b" * 32 + ".json"
    media.put(path, raw)
    db.collection("serverGameStates").document("inst1__c1").set(
        {"install_id": "inst1", "class_id": "c1", "owner_id": "t1", "game_id": "eduworld", "object": path,
         "generation": media.blob(path).generation, "bytes": len(raw), "sha256": M.sha256_hex(raw),
         "boot_id": "boot-1", "rev": 4, "fence": 3, "digest": None, "updated_at": F.NOW})
    db.collection("serverGameStates").document("inst2__c1").set(
        {"install_id": "inst2", "class_id": "c1", "owner_id": "t1", "game_id": "eduworld", "object": None,
         "generation": None, "sha256": None, "bytes": 0, "digest": None, "boot_id": "boot-1",
         "rev": -1, "fence": 1, "updated_at": F.NOW})
    # A versioned module and its archive of the same version: one isolated prefix, met twice.
    _put_package(db, media, "gameModules", "mod-a",
                 {"id": "mod-a", "owner_id": "t1", "version": "1.0.0", "status": "installed"}, "mod-a")
    _put_package(db, media, "gameModuleBackups", "mod-a__1.0.0",
                 {"id": "mod-a", "owner_id": "t1", "version": "1.0.0", "status": "installed"}, "mod-a")
    _put_package(db, media, "gameShares", "a" * 32,
                 {"id": "a" * 32, "owner_id": "t1", "source_module_id": "shared-src", "version": "1.0.0",
                  "status": "published", "storage_layout": "share-archive-v1"}, "shared-src")
    _put_package(db, media, "gameSubmissions", "sub-" + "7" * 32,
                 {"id": "sub-" + "7" * 32, "owner_id": "t1", "source_module_id": "sub-src", "version": "1.0.0",
                  "status": "pending_review", "storage_layout": "submission-archive-v1"}, "sub-src")
    # A server game source and the server-run module that points at it (documents only).
    raw = b"synthetic quarantined server source; never executed\n" * 4
    path = "server-game-quarantine/srv-src/" + M.sha256_hex(raw) + "/package.zip"
    media.put(path, raw)
    db.collection("serverGameSubmissions").document("srv-src").set(
        {"id": "srv-src", "owner_id": "t1", "runtime_type": "server", "status": "deployed",
         "package_hash": M.sha256_hex(raw), "package_bytes": len(raw), "storage_path": path,
         "archive_generation": str(media.blob(path).generation), "approval": {"synthetic": True},
         "deployment": {"synthetic": True}})
    db.collection("gameModules").document("srv-install").set(
        {"id": "srv-install", "owner_id": "t1", "runtime_type": "server", "status": "installed",
         "version": "1.0.0", "submission_id": "srv-src", "image_digest": "synthetic-image"})
    # A product pointer install (document only).
    db.collection("gameModules").document("install-pointer").set(
        {"id": "install-pointer", "owner_id": "t1", "version": "1.0.0", "status": "installed",
         "runtime_type": "static", "storage_layout": "product-pointer-v1", "package_hash": "c" * 64,
         "entry_file": "index.html", "product_ref": {"product_id": "prd-x", "follow": "latest"}})
    # Another teacher's module stays out of the backup.
    db.collection("gameModules").document("foreign-mod").set(
        {"id": "foreign-mod", "owner_id": "t2", "version": "1.0.0", "status": "installed"})


def _leftovers(db, media):
    """Another rehearsal namespace and a second active teacher, added after the backup."""
    db.collection("teachers").document("t2").set({"uid": "uid-t2", "active": True, "updated_at": F.NOW})
    db.collection("reh_other__classes").document("c1").set({"owner_id": "t1", "name": "Other drill"})
    db.collection("backupRehearsals").document("other").set({"namespace": "other", "run_id": RUN_ID})
    media.put("rehearsal/other/attachments/att1", b"other drill bytes")


_WORLDS = {}


def _build_world(kind):
    service, db, backup, media = F.build_service()
    with patch_backup_now(return_value=FIXED_NOW), \
            mock.patch.object(F, "datetime", FrozenDatetime), \
            mock.patch.object(snapshot_module, "datetime", FrozenDatetime):
        F.seed(db, media)
        if kind == "full":
            _seed_full(db, media)
        actor = ACTORS["teacher"]
        service.save_policy(actor, dict(F.FULL_POLICY))
        result = service.create_backup(actor, {"idempotency_key": "golden", "deadline_seconds": 55})
    if result.get("status") != "complete" or result.get("run_id") != RUN_ID:
        raise AssertionError(f"world {kind} backup did not complete: {result}")
    _leftovers(db, media)
    return {"db": (db.data, db.versions, db.revision),
            "backup": (backup.store, backup.history, backup._generation),
            "media": (media.store, media.history, media._generation)}


def world(kind):
    if kind not in _WORLDS:
        _WORLDS[kind] = _build_world(kind)
    snap = copy.deepcopy(_WORLDS[kind])
    db = F.FakeFirestore()
    db.data, db.versions, db.revision = snap["db"]
    backup = F.FakeBucket(BUCKET_NAME)
    backup.store, backup.history, backup._generation = snap["backup"]
    media = F.FakeBucket(BUCKET_NAME)
    media.store, media.history, media._generation = snap["media"]
    return db, backup, media


# ---------------------------------------------------------------- case setup
def _manifest(db, backup):
    run = db.data["backupRuns/" + RUN_ID]
    return json.loads(backup.store[run["manifest_object"]][0])


def _sign(db, backup, manifest, validate=True):
    """Store an edited manifest and point the run at its new hash (valid by M.validate_manifest
    unless ``validate`` is False, for a manifest the service must refuse)."""
    manifest["totals"]["fragment_bytes"] = sum(entry["bytes"] for entry in manifest["fragments"])
    manifest["totals"]["documents"] = sum(entry["count"] for entry in manifest["fragments"])
    manifest["totals"]["fragments"] = len(manifest["fragments"])
    if validate:
        M.validate_manifest(manifest)
    raw = M.canonical_bytes(manifest)
    run = db.data["backupRuns/" + RUN_ID]
    backup.put(run["manifest_object"], raw)
    run["manifest_sha256"] = M.sha256_hex(raw)


def _put_fragment(backup, entry, fragment):
    raw = M.canonical_bytes(fragment)
    backup.put(entry["object"], raw)
    entry.update({"bytes": len(raw), "sha256": M.sha256_hex(raw)})


def _edit_fragment(db, backup, collection, edit):
    manifest = _manifest(db, backup)
    entry = next(item for item in manifest["fragments"] if item["collection"] == collection)
    fragment = json.loads(backup.store[entry["object"]][0])
    edit(fragment)
    _put_fragment(backup, entry, fragment)
    _sign(db, backup, manifest)


def _add_duplicate(db, backup, collection, change):
    """Append a fragment that repeats the first record of a collection (same or changed data)."""
    manifest = _manifest(db, backup)
    entry = next(item for item in manifest["fragments"] if item["collection"] == collection)
    fragment = json.loads(backup.store[entry["object"]][0])
    record = copy.deepcopy(fragment["records"][0])
    if change:
        record["data"]["golden_changed"] = True
    seq = max(item["seq"] for item in manifest["fragments"]) + 1
    extra = dict(fragment, seq=seq, count=1, records=[record])
    new_entry = {"seq": seq, "collection": collection, "kind": entry["kind"],
                 "object": M.fragment_object_path(RUN_ID, seq), "count": 1}
    _put_fragment(backup, new_entry, extra)
    manifest["fragments"].append(new_entry)
    for item in manifest["scope"]["collections"]:
        if item["collection"] == collection:
            item["expected_documents"] += 1
    _sign(db, backup, manifest)


def _edit_manifest(db, backup, edit, validate=True):
    manifest = _manifest(db, backup)
    edit(manifest)
    _sign(db, backup, manifest, validate)


def apply_setup(db, backup, media, steps):
    buckets = {"backup": backup, "media": media}
    for step in steps:
        op = step[0]
        if op == "doc_set":
            db.collection(step[1].split("/")[0]).document(step[1].split("/", 1)[1]).set(step[2])
        elif op == "run_update":
            db.data["backupRuns/" + RUN_ID].update(step[1])
        elif op == "obj_put":
            buckets[step[1]].put(step[2], step[3].encode("utf-8"))
        elif op == "obj_drop":
            buckets[step[1]].store.pop(step[2])
        elif op == "fragment_field":
            _edit_fragment(db, backup, step[1], lambda fragment, key=step[2], value=step[3]:
                           fragment.__setitem__(key, value))
        elif op == "fragment_duplicate":
            _add_duplicate(db, backup, step[1], step[2])
        elif op == "scope_field":
            _edit_manifest(db, backup, lambda manifest, key=step[1], value=step[2]:
                           manifest["scope"].__setitem__(key, value))
        elif op == "module_files":
            def edit(manifest, collection=step[1], delta=step[2]):
                entry = next(item for item in manifest["media"] if item["collection"] == collection)
                entry["module_package"]["files"] += delta
            _edit_manifest(db, backup, edit)
        elif op == "fragment_count":
            # The manifest's count for a collection (fragment entry and scope index together);
            # the fragment bytes themselves are not changed.
            def edit(manifest, collection=step[1], delta=step[2]):
                entry = next(item for item in manifest["fragments"] if item["collection"] == collection)
                entry["count"] += delta
                for item in manifest["scope"]["collections"]:
                    if item["collection"] == collection:
                        item["expected_documents"] += delta
            _edit_manifest(db, backup, edit)
        elif op == "scope_unchecked":
            # Scope index edits that M.validate_manifest refuses, stored without validation.
            def edit(manifest, what=step[1], collection=step[2]):
                items = manifest["scope"]["collections"]
                if what == "drop_collection":
                    items[:] = [item for item in items if item["collection"] != collection]
                else:
                    next(item for item in items if item["collection"] == collection).pop("expected_documents")
            _edit_manifest(db, backup, edit, validate=False)
        else:
            raise ValueError(op)


# ---------------------------------------------------------------- one run
def _state(db, backup, media):
    return {"db": {path: canon(data) for path, data in db.data.items()},
            "backup": {name: f"{len(raw)}:{sha(raw)[:16]}:{gen}" for name, (raw, gen) in backup.store.items()},
            "media": {name: f"{len(raw)}:{sha(raw)[:16]}:{gen}" for name, (raw, gen) in media.store.items()}}


def _in_namespace(area, path, namespace):
    if not namespace:
        return False
    if area == "db":
        return path.startswith(f"reh_{namespace}__") or path == f"backupRehearsals/{namespace}"
    if area == "media":
        return path.startswith(f"rehearsal/{namespace}/") or f"/reh_{namespace}__" in path
    return False


def _diff(before, after, namespace, docs):
    """Changes from the start state; a document's content is named by its digest (listed in ``docs``)."""
    changes = {}
    operational_same = True
    for area in ("db", "backup", "media"):
        old, new = before[area], after[area]
        area_changes = {}
        for path in sorted(set(old) | set(new)):
            if old.get(path) == new.get(path):
                continue
            if path in new and area == "db":
                content = json.loads(new[path])
                docs[digest_of_json(content)] = content
                value = "doc=" + digest_of_json(content)
            else:
                value = new.get(path)
            if path not in old:
                area_changes[path] = ["added", value]
            elif path not in new:
                area_changes[path] = ["removed"]
            else:
                area_changes[path] = ["changed", value]
            if not _in_namespace(area, path, namespace):
                operational_same = False
        if area_changes:
            changes[area] = area_changes
    return changes, operational_same


def _error(error):
    out = {"kind": type(error).__name__}
    if not isinstance(error, InjectedFault):  # its message only repeats the call line already recorded
        out["message"] = str(error)
    if isinstance(error, IdentityError):
        out.update(status=error.status, code=error.code)
    if error.__cause__ is not None:
        out["cause"] = type(error.__cause__).__name__
    return out


def _namespace_of(payload):
    target = payload.get("target_namespace") if isinstance(payload, dict) else None
    if not isinstance(target, str):
        return None
    target = target.strip()
    return target[4:] if target.startswith("reh_") else target


def run_case(args, sweep=None):
    """Run one case; returns (calls, outcome, recorder)."""
    db, backup, media = world(args["world"])
    apply_setup(db, backup, media, args.get("setup", []))
    rec = Recorder(args.get("hooks"), sweep)
    rec_backup = RecBucket(rec, backup, "backup")
    rec_media = RecBucket(rec, media, "media")
    identity = F.FakeIdentity(RecFirestore(db, rec))
    service = BackupService(identity, materials=types.SimpleNamespace(bucket=rec_media))
    service._bucket_cache[BUCKET_NAME] = rec_backup
    before_cleanup = args.get("hooks", {}).get("before_cleanup", [])

    def cleanup_spy(namespace, created_collections, media_paths, marker_ref, *, uncertain=False):
        # One line per argument item; collections with nothing created are named only by their
        # count and the digest of their order.
        rec.calls.append(f"CLEANUP namespace={namespace} uncertain={uncertain} marker={marker_ref.path} "
                         f"collections={len(created_collections)}:{digest(list(created_collections))}")
        for name, rows in created_collections.items():
            for ident, stamp in rows.items():
                rec.calls.append(f"  created {name}/{ident} update_time={stamp}")
        for path, generation in media_paths:
            rec.calls.append(f"  media {path} generation={generation}")
        apply_setup(db, backup, media, before_cleanup)
        return type(service)._cleanup_rehearsal(service, namespace, created_collections, media_paths, marker_ref,
                                                uncertain=uncertain)

    service._cleanup_rehearsal = cleanup_spy
    start = _state(db, backup, media)
    outcome = {}
    environ = {key: value for key, value in os.environ.items()
               if key not in {"THINKGROW_BACKUP_BUCKET", "THINKGROW_RETENTION_BACKUP_BUCKET",
                              "THINKGROW_MEDIA_BUCKET"}}
    with mock.patch.dict(os.environ, environ, clear=True), \
            mock.patch.object(rehearsal_module, "_now", return_value=FIXED_NOW):
        try:
            outcome["result"] = json.loads(canon(service.rehearse_restore(ACTORS[args["actor"]], args["payload"])))
        except Exception as error:  # noqa: BLE001 - every error kind is part of the record
            outcome["error"] = _error(error)
    changes, operational_same = _diff(start, _state(db, backup, media), _namespace_of(args["payload"]), rec.docs)
    outcome["end_changes"] = changes
    outcome["operational_unchanged"] = operational_same
    return rec.calls, outcome, rec


# ---------------------------------------------------------------- cases
def _media(collection, ident):
    return M.media_object_path(RUN_ID, collection, ident)


def CASES():
    full = {"run_id": RUN_ID, "target_namespace": NS}
    keep = dict(full, cleanup=False)
    module_hash = M.sha256_hex(_zip(_module_files("mod-a", "1.0.0")))
    share_prefix = f"game-shares/reh_{NS}__{'a' * 32}/{M.sha256_hex(_zip(_module_files('shared-src', '1.0.0')))}/"
    submission_prefix = (f"game-submissions/reh_{NS}__sub-{'7' * 32}/"
                         f"{M.sha256_hex(_zip(_module_files('sub-src', '1.0.0')))}/")
    module_prefix = f"game-modules/reh_{NS}__mod-a/versions/1.0.0/{module_hash}/"
    return [
        {"name": "full_cleanup_default", "world": "full", "actor": "teacher", "payload": full},
        {"name": "full_cleanup_off_keeps_rehearsal", "world": "full", "actor": "teacher", "payload": keep},
        {"name": "plain_cleanup_default_reh_prefix_target", "world": "plain", "actor": "teacher",
         "payload": {"run_id": RUN_ID, "target_namespace": " reh_" + NS + " "}},
        {"name": "legacy_manifest_without_scope_index", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["scope_field", "collections", []]]},
        # ---- checks before any rehearsal write, and which one wins
        {"name": "student_with_bad_run_and_reserved_target", "world": "plain", "actor": "student",
         "payload": {"run_id": "nope", "target_namespace": "(default)"}},
        {"name": "no_actor", "world": "plain", "actor": "nobody", "payload": full},
        {"name": "teacher_without_profile", "world": "plain", "actor": "unknown_teacher", "payload": full},
        {"name": "payload_not_a_dict", "world": "plain", "actor": "teacher", "payload": "x"},
        {"name": "bad_run_id_and_reserved_target", "world": "plain", "actor": "teacher",
         "payload": {"run_id": "nope", "target_namespace": "(default)"}},
        {"name": "unknown_run", "world": "plain", "actor": "teacher",
         "payload": {"run_id": "0" * 32, "target_namespace": NS}},
        {"name": "other_teachers_run", "world": "plain", "actor": "other_teacher", "payload": full},
        {"name": "run_not_complete", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["run_update", {"status": "running"}]]},
        {"name": "manifest_hash_mismatch", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["run_update", {"manifest_sha256": "0" * 64}]]},
        {"name": "fragment_missing_and_reserved_target", "world": "plain", "actor": "teacher",
         "payload": {"run_id": RUN_ID, "target_namespace": "(default)"},
         "setup": [["obj_drop", "backup", M.fragment_object_path(RUN_ID, 0)]]},
        {"name": "fragment_changed_after_verification", "world": "plain", "actor": "teacher", "payload": full,
         "hooks": {"download_swap": [["backup", M.fragment_object_path(RUN_ID, 0), 2, "{}"]]}},
        {"name": "fragment_run_id_mismatch", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["fragment_field", "classes", "run_id", "f" * 32]]},
        {"name": "fragment_collection_mismatch", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["fragment_field", "classes", "collection", "students"]]},
        {"name": "fragment_seq_mismatch", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["fragment_field", "classes", "seq", 999]]},
        {"name": "duplicate_record_differs", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["fragment_duplicate", "classes", True]]},
        {"name": "boundary_invalid_and_reserved_target", "world": "plain", "actor": "teacher",
         "payload": {"run_id": RUN_ID, "target_namespace": "(default)"},
         "setup": [["scope_field", "owned_classes", []]]},
        {"name": "target_invalid", "world": "plain", "actor": "teacher",
         "payload": {"run_id": RUN_ID, "target_namespace": "Bad Name!"}},
        {"name": "target_operational_collection", "world": "plain", "actor": "teacher",
         "payload": {"run_id": RUN_ID, "target_namespace": "classes"}},
        {"name": "target_missing", "world": "plain", "actor": "teacher", "payload": {"run_id": RUN_ID}},
        {"name": "target_collection_not_empty", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["doc_set", f"reh_{NS}__students/x", {"foreign": True}]]},
        {"name": "marker_already_exists", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["doc_set", f"backupRehearsals/{NS}", {"namespace": NS, "run_id": "someone"}]]},
        {"name": "marker_create_fails_without_marker", "world": "plain", "actor": "teacher", "payload": full,
         "hooks": {"fail": [["create", f"backupRehearsals/{NS}", "before"]]}},
        {"name": "marker_create_committed_then_failed", "world": "plain", "actor": "teacher", "payload": full,
         "hooks": {"fail": [["create", f"backupRehearsals/{NS}", "after"]]}},
        # ---- inside the try: media
        {"name": "submission_prefix_occupied", "world": "full", "actor": "teacher", "payload": full,
         "setup": [["obj_put", "media", submission_prefix + "other", "foreign"]]},
        {"name": "submission_prefix_occupied_cleanup_off", "world": "full", "actor": "teacher", "payload": keep,
         "setup": [["obj_put", "media", submission_prefix + "other", "foreign"]]},
        {"name": "share_prefix_occupied", "world": "full", "actor": "teacher", "payload": full,
         "setup": [["obj_put", "media", share_prefix + "other", "foreign"]]},
        {"name": "module_prefix_occupied", "world": "full", "actor": "teacher", "payload": full,
         "setup": [["obj_put", "media", module_prefix + "other", "foreign"]]},
        {"name": "engine_target_object_exists", "world": "full", "actor": "teacher", "payload": full,
         "setup": [["obj_put", "media", f"rehearsal/{NS}/engineStates/quiz__c1", "foreign"]]},
        {"name": "backup_media_changed_during_restore", "world": "full", "actor": "teacher", "payload": full,
         "hooks": {"download_swap": [["backup", _media("attachments", "att1"), 2, "changed"]]}},
        {"name": "module_zip_file_count_differs", "world": "full", "actor": "teacher", "payload": full,
         "setup": [["module_files", "gameShares", 1]]},
        {"name": "restored_media_readback_differs", "world": "full", "actor": "teacher", "payload": full,
         "hooks": {"download_swap": [["media", f"rehearsal/{NS}/attachments/att1", 1, "wrong"]]}},
        {"name": "module_file_upload_fails", "world": "full", "actor": "teacher", "payload": full,
         "hooks": {"fail": [["upload", f"media:{module_prefix}assets/game.js", "before"]]}},
        # ---- inside the try: documents and the final comparison
        {"name": "document_create_collides", "world": "full", "actor": "teacher", "payload": full,
         "hooks": {"before_create_set": [[f"reh_{NS}__students/s1", {"foreign": True}]]}},
        {"name": "document_readback_differs", "world": "full", "actor": "teacher", "payload": full,
         "hooks": {"after_create_set": [[f"reh_{NS}__classes/c1", {"foreign": True}]]}},
        {"name": "count_mismatch_from_duplicate_record", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["fragment_duplicate", "classes", False]]},
        {"name": "count_mismatch_cleanup_off", "world": "plain", "actor": "teacher", "payload": keep,
         "setup": [["fragment_duplicate", "classes", False]]},
        # ---- cleanup meets foreign changes
        {"name": "cleanup_meets_foreign_changes", "world": "full", "actor": "teacher", "payload": full,
         "hooks": {"before_cleanup": [["doc_set", f"reh_{NS}__teachers/t1", {"foreign": True}],
                                      ["obj_put", "media", f"rehearsal/{NS}/engineStates/quiz__c1", "replaced"]]}},
    ] + LATER_CASES(full)


# Cases added after the first recording (41 cases). record() numbers their lines and outcomes
# after the sweep's, so the first recording's part of the fixture stays as it was.
FIRST_RECORDING_CASES = 41


def LATER_CASES(full):
    marker = f"backupRehearsals/{NS}"
    return [
        # Per-collection counts differ, the total agrees: only "not mismatches" fails verification.
        {"name": "count_mismatch_with_equal_total", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["fragment_count", "classes", 1], ["fragment_count", "students", -1]]},
        # Legacy manifest (no scope index, so no per-collection comparison) whose total is one more
        # than the documents restored: only the total condition fails verification.
        {"name": "legacy_manifest_total_differs", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["fragment_duplicate", "classes", False], ["scope_field", "collections", []]]},
        # Scope index without a collection that has records, or without expected_documents:
        # M.validate_manifest refuses both before any rehearsal step.
        {"name": "scope_index_missing_a_collection", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["scope_unchecked", "drop_collection", "students"]]},
        {"name": "scope_index_missing_expected_documents", "world": "plain", "actor": "teacher", "payload": full,
         "setup": [["scope_unchecked", "drop_expected", "students"]]},
        # The marker create fails and so does the get that checks whether the marker exists.
        {"name": "marker_create_and_check_fail", "world": "plain", "actor": "teacher", "payload": full,
         "hooks": {"fail": [["create", marker, "before"], ["get", marker, "before", "second"]]}},
        {"name": "marker_create_committed_then_check_fails", "world": "plain", "actor": "teacher",
         "payload": full,
         "hooks": {"fail": [["create", marker, "after"], ["get", marker, "before", "second"]]}},
    ]


SWEEP_CASE = {"name": "sweep_full_cleanup_default", "world": "full", "actor": "teacher",
              "payload": {"run_id": RUN_ID, "target_namespace": NS}}


def sweep_points(kinds):
    points = []
    for index, (op, write) in enumerate(kinds, start=1):
        points.append([index, "before"])
        if write:
            points.append([index, "after"])
    return points


# ---------------------------------------------------------------- record / replay
# Call lists are stored as indexes into one table of distinct lines, and each list is
# written as edits of a reference list (the normal run of the same world): [i, j] copies
# reference[i:j], a bare number is one line. decode() turns them back into the lines.
class Table:
    def __init__(self):
        self.items = []
        self.index = {}

    def add(self, value):
        key = json.dumps(value, sort_keys=True, ensure_ascii=False)
        if key not in self.index:
            self.index[key] = len(self.items)
            self.items.append(value)
        return self.index[key]


def encode(reference, sequence):
    import difflib
    out = []
    matcher = difflib.SequenceMatcher(None, reference, sequence, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            out.append([i1, i2])
        elif tag in ("replace", "insert"):
            out.extend(sequence[j1:j2])
    return out


def decode(data, reference, ops):
    ref = data["references"][reference]
    out = []
    for op in ops:
        if isinstance(op, list):
            out.extend(ref[op[0]:op[1]])
        else:
            out.append(op)
    return [data["lines"][index] for index in out]


def outcome_of(data, index):
    outcome = dict(data["outcomes"][index])
    if "result" in outcome:
        outcome["result"] = {key: data["result_values"][value] for key, value in outcome["result"].items()}
    return outcome


def call_position(base_lines, k):
    """Index of storage call k in a call list (CLEANUP lines and indented lines are not calls)."""
    positions = [index for index, line in enumerate(base_lines) if not line.startswith(("CLEANUP", "  "))]
    return positions[k - 1]


def injected(base_lines, k, mode):
    """The normal run's lines before call k, then the line(s) of call k when it faults."""
    position = call_position(base_lines, k)
    line = base_lines[position]
    if mode == "before":
        return base_lines[:position] + [line.split(" -> ")[0] + " !! injected before"]
    return base_lines[:position] + [line, "  !! injected after"]


def sweep_calls(data, run, k):
    """Expected call lines of sweep run group ``run`` = [k_from, k_to, mode, rest, outcome] at fault k."""
    base = decode(data, "full", [[0, len(data["references"]["full"])]])
    return injected(base, k, run[2]) + decode(data, "full", run[3])


REFERENCES = {"full": "full_cleanup_default", "plain": "plain_cleanup_default_reh_prefix_target"}


def _install_source(source):
    """Put the members of BackupRehearsalMixin compiled from ``source`` onto the live class."""
    import linecache
    path = rehearsal_module.__file__
    cls = rehearsal_module.BackupRehearsalMixin
    saved = dict(vars(cls))
    linecache.cache[path] = (len(source), None, source.splitlines(True), path)
    exec(compile(source, path, "exec"), rehearsal_module.__dict__)
    compiled = rehearsal_module.BackupRehearsalMixin
    rehearsal_module.BackupRehearsalMixin = cls
    for name in [name for name in vars(cls) if name not in vars(compiled)]:
        if isinstance(vars(cls)[name], (types.FunctionType, staticmethod, classmethod)):
            delattr(cls, name)
    for name, value in vars(compiled).items():
        if isinstance(value, (types.FunctionType, staticmethod, classmethod)):
            setattr(cls, name, value)

    def restore():
        linecache.cache.pop(path, None)
        for name in list(vars(cls)):
            if name not in saved:
                delattr(cls, name)
        for name, value in saved.items():
            if isinstance(value, (types.FunctionType, staticmethod, classmethod)):
                setattr(cls, name, value)
    return restore


def record(source=None):
    """Write the fixture. ``source``: text of cloud/backup_rehearsal.py to record from (in memory)."""
    restore = _install_source(source) if source is not None else None
    try:
        return _record()
    finally:
        if restore:
            restore()


def _record():
    import inspect
    lines, outcomes, docs = Table(), Table(), {}
    traced = set()
    code_names = {"rehearse_restore", "restore_object"}

    def tracer(frame, event, arg):
        if frame.f_code.co_filename.endswith("backup_rehearsal.py") and frame.f_code.co_name in code_names:
            def local(frame, event, arg):
                if event == "line":
                    traced.add(frame.f_lineno)
                return local
            return local
        return None

    raw_cases = []
    sys.settrace(tracer)
    try:
        for case in CASES():
            calls, outcome, rec = run_case(case)
            docs.update(rec.docs)
            raw_cases.append((case, [lines.add(line) for line in calls], outcome))
        base_calls, base_outcome, base_rec = run_case(SWEEP_CASE)
        docs.update(base_rec.docs)
        sweep_raw = []
        for k, mode in sweep_points(base_rec.kinds):
            calls, outcome, rec = run_case(SWEEP_CASE, (k, mode))
            docs.update(rec.docs)
            sweep_raw.append((k, mode, [lines.add(line) for line in calls], outcome))
    finally:
        sys.settrace(None)
    references = {}
    for world_name, case_name in REFERENCES.items():
        references[world_name] = next(calls for case, calls, _ in raw_cases if case["name"] == case_name)
    base_ints = [lines.add(line) for line in base_calls]
    if base_ints != references["full"]:
        raise AssertionError("the sweep's normal run differs from full_cleanup_default")
    values = Table()

    def pack(outcome):
        outcome = dict(outcome)
        if "result" in outcome:
            outcome["result"] = {key: values.add(value) for key, value in outcome["result"].items()}
        return outcomes.add(outcome)

    first = FIRST_RECORDING_CASES
    raw_cases = [(case, calls, pack(outcome)) for case, calls, outcome in raw_cases[:first]] + raw_cases[first:]
    sweep_raw = [(k, mode, calls, pack(outcome)) for k, mode, calls, outcome in sweep_raw]
    base_outcome = pack(base_outcome)
    raw_cases = raw_cases[:first] + [(case, calls, pack(outcome)) for case, calls, outcome in raw_cases[first:]]
    cases = [{"name": case["name"], "args": case, "calls": encode(references[case["world"]], calls),
              "outcome": outcome} for case, calls, outcome in raw_cases]
    base_lines = [lines.items[index] for index in references["full"]]
    runs = []
    for k, mode, calls, outcome in sweep_raw:
        expected_head = injected(base_lines, k, mode)
        head = [lines.items[index] for index in calls[:len(expected_head)]]
        if head != expected_head:
            raise AssertionError(f"sweep {k} {mode}: the injected call is not where it was expected")
        rest = encode(references["full"], calls[len(head):])
        last = runs[-1] if runs else None
        if last and last[1] == k - 1 and last[2] == mode and last[3] == rest and last[4] == outcome:
            last[1] = k
        else:
            runs.append([k, k, mode, rest, outcome])
    # Keep only the lines that a reference or an edit list names, renumbered in first-use order.
    used = Table()

    def renumber(ops):
        return [op if isinstance(op, list) else used.add(lines.items[op]) for op in ops]

    references = {name: [used.add(lines.items[index]) for index in calls] for name, calls in references.items()}
    for case in cases[:first]:
        case["calls"] = renumber(case["calls"])
    for run in runs:
        run[3] = renumber(run[3])
    for case in cases[first:]:
        case["calls"] = renumber(case["calls"])
    lines = used
    source, first_line = inspect.getsourcelines(rehearsal_module.BackupRehearsalMixin.rehearse_restore)
    untraced = [first_line + offset for offset, text in enumerate(source)
                if offset > 0 and text.strip() and not text.strip().startswith("#")
                and first_line + offset not in traced]
    data = {
        "about": "Recorded from the unsplit BackupRehearsalMixin.rehearse_restore; "
                 "see tests/golden_backup_rehearse_restore.py.",
        "untraced_lines_at_record": untraced,
        "references": references,
        "cases": cases,
        "sweep": {"case": SWEEP_CASE, "base_outcome": base_outcome, "runs": runs},
        "outcomes": outcomes.items,
        "result_values": values.items,
        "docs": dict(sorted(docs.items())),
        "lines": lines.items,
    }
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(text + "\n", encoding="utf-8")
    print(f"cases={len(cases)} sweep_runs={len(runs)} lines={len(lines.items)} outcomes={len(outcomes.items)} "
          f"untraced={untraced} bytes={FIXTURE.stat().st_size}")
    return data
