"""Synthetic cases and a replay harness for the game share publish golden (plan 4-5, step a2).

tests/fixtures/game_share_publish_golden_4_5.json was recorded from
GameSharesMixin.publish_game_share (cloud/game_service_shares.py) BEFORE that method was
split into smaller private methods, and is replayed afterwards. Each case seeds a small
synthetic world (teachers, installed modules, approved submissions, existing shares, bucket
objects) in the in-memory Firestore and bucket fakes used by the existing game service tests,
then calls ``service.publish_game_share(actor, payload)`` for a list of steps. For every step
it records the result (or the error kind, status, code and message), ONE ordered list of every
Firestore call (collection, document, get, where, limit, stream, rows, writes, and the reads
and writes inside the transaction) mixed with every bucket call (blob, exists, reload,
download, upload, delete), and the storage state the step changed (documents and bucket
objects, with size and sha256 for bytes). A move that changes a result, the order of storage
calls, which error comes first, or what is stored fails the replay.

Determinism: the clock (``datetime``) and ``uuid.uuid4`` are replaced in every
``cloud.game_service*`` module that binds them (``cloud.game_service_shares`` alone is not
enough: the malware-scan audit row is written from ``cloud.game_service_submissions`` and the
storage-quota guard from ``cloud.game_service``). The malware scan is a stub that returns a
fixed verdict. Synthetic data only; no emulator, network or real account.

Regenerate the fixture ONLY from the pre-split code (never from the split code), from the
repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_game_share_publish import record; record()"

``record()`` is never called while the tests run; the tests only replay.
"""
import base64
import hashlib
import io
import json
import re
import sys
import types
import uuid as real_uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from cloud import game_scanning
from cloud.game_service import GameService
from cloud.game_service_shared import _module_storage_prefix, _shared_game_id
from cloud.identity import IdentityError

try:
    import test_game_visibility_integration as gv
    from test_firebase_learning_extensions import MockFirestore, MockIdentityService
    from game_emulator_fixture import TEST_TRUSTED_KEYS, _package
except ImportError:
    from tests import test_game_visibility_integration as gv
    from tests.test_firebase_learning_extensions import MockFirestore, MockIdentityService
    from tests.game_emulator_fixture import TEST_TRUSTED_KEYS, _package

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "game_share_publish_golden_4_5.json"
FIXED_NOW = datetime(2026, 11, 20, 1, 0, tzinfo=timezone.utc)
NOW_ISO = FIXED_NOW.isoformat()
PASSTHROUGH = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
TEACHERS = {"a": ("t_cloud_1", "uid_t_1"), "b": ("t_cloud_2", "uid_t_2")}
ACTORS = {
    "a": {"id": "t_cloud_1", "role": "teacher", "name": "합성 교사 A"},
    "b": {"id": "t_cloud_2", "role": "teacher", "name": "합성 교사 B"},
    "no_uid": {"id": "t_no_uid", "role": "teacher"},
    "student": {"id": "s_cloud_1", "role": "student", "name": "합성 학생"},
    "nobody": None,
}
SCAN_REPORTS = {
    "clean": {"verdict": "clean", "tools": {"clamav": {"status": "clean", "findings": []}}},
    "blocked": {"verdict": "blocked", "tools": {"yara_x": {"status": "blocked", "findings": [
        {"path": "m.js", "rule": "game_browser_miner", "severity": "high"}]}}},
    "unavailable": {"verdict": "unavailable", "tools": {"clamav": {"status": "unavailable", "findings": []}}},
}


class FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW if tz is not None else FIXED_NOW.replace(tzinfo=None)


class FakeUuid:
    """Stands in for the uuid module inside the game service modules: counter-based uuid4."""

    def __init__(self):
        self.count = 0

    def uuid4(self):
        self.count += 1
        return types.SimpleNamespace(hex=f"{self.count:032x}")


def _default(value):
    if isinstance(value, datetime):
        return {"$datetime": value.isoformat()}
    if isinstance(value, (bytes, bytearray)):
        return {"$bytes": len(value), "sha256": hashlib.sha256(bytes(value)).hexdigest()[:16]}
    raise TypeError(type(value).__name__)


def jsonable(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=_default, sort_keys=True))


def digest(data):
    return hashlib.sha256(json.dumps(jsonable(data), ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:10]


_HEX64 = re.compile(r"[0-9a-f]{64}")


def abbreviate(value):
    """Cut every 64-hex hash inside recorded strings to 16 chars, to keep the fixture small."""
    if isinstance(value, str):
        return _HEX64.sub(lambda match: match.group()[:16] + "~", value)
    if isinstance(value, list):
        return [abbreviate(item) for item in value]
    if isinstance(value, dict):
        return {abbreviate(key): abbreviate(item) for key, item in value.items()}
    return value


def args_digest(args):
    """The fixture keeps a digest of each case's arguments (not the arguments) to stay small."""
    return hashlib.sha256(json.dumps(args, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:20]


def shorten(data):
    return hashlib.sha256(data).hexdigest()[:16]


# ---------------------------------------------------------------- call recording
def _ref_path(ref):
    return f"{ref.col_ref.name}/{ref.id}"


def _unwrap(value):
    return getattr(value, "_inner", value) if isinstance(value, (_LogDocument, _RecTransaction)) else value


class _LogSnapshot:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    @property
    def reference(self):
        return _LogDocument(self._inner.reference, self._log, None)

    def __getattr__(self, name):
        return getattr(self._inner, name)


class _LogStream:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def __iter__(self):
        for snap in self._inner:
            self._log.append(f"row:{snap.id}")
            yield _LogSnapshot(snap, self._log)


class _LogQuery:
    def __init__(self, inner, log, db):
        self._inner = inner
        self._log = log
        self._db = db

    def where(self, field, op, value):
        self._log.append(f"where:{field}{op}{value!r}")
        return _LogQuery(self._inner.where(field, op, value), self._log, self._db)

    def order_by(self, field, direction="ASCENDING"):
        self._log.append(f"order_by:{field} {direction}")
        return _LogQuery(self._inner.order_by(field, direction), self._log, self._db)

    def limit(self, count):
        self._log.append(f"limit:{count}")
        return _LogQuery(self._inner.limit(count), self._log, self._db)

    def stream(self, *args, **kwargs):
        args = [_unwrap(arg) for arg in args]
        kwargs = {key: _unwrap(value) for key, value in kwargs.items()}
        self._log.append("stream" + (":tx" if kwargs.get("transaction") is not None else ""))
        return _LogStream(self._inner.stream(*args, **kwargs), self._log)


class _LogDocument:
    def __init__(self, inner, log, db):
        self._inner = inner
        self._log = log
        self._db = db

    @property
    def id(self):
        return self._inner.id

    def get(self, *args, **kwargs):
        args = [_unwrap(arg) for arg in args]
        kwargs = {key: _unwrap(value) for key, value in kwargs.items()}
        path = _ref_path(self._inner)
        snap = self._inner.get(*args, **kwargs)
        self._log.append(f"get:{path}:{int(bool(snap.exists))}" + (":tx" if kwargs.get("transaction") is not None else ""))
        if self._db is not None:
            self._db.after_get(path)
        return _LogSnapshot(snap, self._log)

    def _write(self, action, data=None):
        text = f"{action}:{_ref_path(self._inner)}"
        if data is not None:
            text += "#" + digest(data)
        self._log.append(text)

    def set(self, data, *args, **kwargs):
        self._write("set", data)
        return self._inner.set(data, *args, **kwargs)

    def create(self, data):
        self._write("create", data)
        return self._inner.create(data)

    def update(self, data):
        self._write("update", data)
        return self._inner.update(data)

    def delete(self):
        self._write("delete")
        return self._inner.delete()


class _LogCollection(_LogQuery):
    """A collection call is logged only when a query starts on it; document() logs the full path."""

    def __init__(self, inner, log, db, name):
        super().__init__(inner, log, db)
        self._name = name

    def where(self, *args):
        self._log.append(f"collection:{self._name}")
        return super().where(*args)

    def order_by(self, *args):
        self._log.append(f"collection:{self._name}")
        return super().order_by(*args)

    def limit(self, count):
        self._log.append(f"collection:{self._name}")
        return super().limit(count)

    def stream(self, *args, **kwargs):
        self._log.append(f"collection:{self._name}")
        return super().stream(*args, **kwargs)

    def document(self, doc_id=None):
        ref = self._inner.document(doc_id)
        self._log.append(f"doc:{ref.col_ref.name}/{ref.id}")
        return _LogDocument(ref, self._log, self._db)


class _RecTransaction:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def _op(self, action, ref, data=None, *args, **kwargs):
        ref = _unwrap(ref)
        text = f"tx.{action}:{_ref_path(ref)}"
        if data is not None:
            text += "#" + digest(data)
        self._log.append(text)
        method = getattr(self._inner, action)
        return method(ref, data, *args, **kwargs) if data is not None else method(ref)

    def get(self, ref):
        self._log.append(f"tx.get:{_ref_path(_unwrap(ref))}")
        return self._inner.get(_unwrap(ref))

    def set(self, ref, data, *args, **kwargs):
        return self._op("set", ref, data, *args, **kwargs)

    def update(self, ref, data):
        return self._op("update", ref, data)

    def create(self, ref, data):
        return self._op("create", ref, data)

    def delete(self, ref):
        return self._op("delete", ref)

    def commit(self):
        self._log.append("tx.commit")
        return self._inner.commit()

    def __getattr__(self, name):
        return getattr(self._inner, name)


class RecordingFirestore:
    """Wraps a seeded MockFirestore so every call is logged. Seeding goes to the inner fake."""

    def __init__(self, inner, log, hooks=()):
        self._inner = inner
        self.calls = log
        self.hooks = [dict(hook, seen=0) for hook in hooks]

    def collection(self, name):
        return _LogCollection(self._inner.collection(name), self.calls, self, name)

    def transaction(self, *args, **kwargs):
        self.calls.append("transaction")
        return _RecTransaction(self._inner.transaction(*args, **kwargs), self.calls)

    def after_get(self, path):
        """A hook mutates the stored document right after its Nth read (the read keeps the old value)."""
        for hook in self.hooks:
            if hook["path"] == path:
                hook["seen"] += 1
                if hook["seen"] == hook["nth"]:
                    collection, doc_id = hook.get("target", path).split("/", 1)
                    self._inner.collection(collection)._update_data(doc_id, hook["update"])

    def __getattr__(self, name):
        return getattr(self._inner, name)


class FaultBlob(gv.MockBlob):
    def _fault(self, kind):
        return self.bucket.faults.get(self.name, {}).get(kind)

    def _count(self, op):
        key = (self.name, op)
        self.bucket.counters[key] = self.bucket.counters.get(key, 0) + 1
        return self.bucket.counters[key]

    @property
    def size(self):
        base = gv.MockBlob.size.fget(self)
        if self._fault("size") is not None:
            return self._fault("size")
        if self._fault("size_delta") is not None:
            return base + self._fault("size_delta")
        return base

    def exists(self):
        if self._fault("exists_false_once") and self._count("exists") == 1:
            return False
        return super().exists()

    def reload(self):
        if self._fault("reload_error"):
            raise RuntimeError("synthetic reload failure")
        super().reload()
        if self._fault("generation0"):
            self.generation = 0

    def download_as_bytes(self, if_generation_match=None, raw_download=False):
        if self._fault("download_error"):
            raise RuntimeError("synthetic download failure")
        return super().download_as_bytes(if_generation_match=if_generation_match, raw_download=raw_download)

    def upload_from_string(self, data, content_type=None, if_generation_match=None):
        if self._fault("upload_error"):
            raise RuntimeError("synthetic upload failure")
        return super().upload_from_string(data, content_type=content_type,
                                          if_generation_match=if_generation_match)

    def delete(self, if_generation_match=None):
        if self._fault("delete_error"):
            raise RuntimeError("synthetic delete failure")
        return super().delete(if_generation_match=if_generation_match)


class FaultBucket(gv.MockBucket):
    """The existing mock bucket plus named faults (the recorded code path decides what fires)."""

    def __init__(self):
        super().__init__()
        self.faults = {}
        self.counters = {}

    def blob(self, name):
        return FaultBlob(name, self)


class _RecBlob:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def exists(self):
        result = self._inner.exists()
        self._log.append(f"bucket.exists:{self._inner.name}:{int(result)}")
        return result

    def reload(self):
        self._log.append(f"bucket.reload:{self._inner.name}")
        return self._inner.reload()

    def download_as_bytes(self, *args, **kwargs):
        self._log.append(f"bucket.download:{self._inner.name}:gen={kwargs.get('if_generation_match')}"
                         f":raw={kwargs.get('raw_download')}")
        return self._inner.download_as_bytes(*args, **kwargs)

    def upload_from_string(self, data, *args, **kwargs):
        raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        self._log.append(f"bucket.upload:{self._inner.name}:{len(raw)}:{shorten(raw)}"
                         f":ct={kwargs.get('content_type')}:gen={kwargs.get('if_generation_match')}")
        return self._inner.upload_from_string(data, *args, **kwargs)

    def delete(self, *args, **kwargs):
        self._log.append(f"bucket.delete:{self._inner.name}:gen={kwargs.get('if_generation_match')}")
        return self._inner.delete(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._inner, name)


class RecordingBucket:
    def __init__(self, inner, log):
        self._inner = inner
        self._log = log

    def blob(self, name):
        self._log.append(f"bucket.blob:{name}")
        return _RecBlob(self._inner.blob(name), self._log)

    def __getattr__(self, name):
        return getattr(self._inner, name)


# ---------------------------------------------------------------- world building
DROP = "$drop"
_PKG_CACHE = {}
_INSPECTOR = []


def pkg(module_id="mod-a", version="1.0.0", kind="signed", body="본문"):
    return {"id": module_id, "version": version, "kind": kind, "body": body}


def _fixed_zip(raw):
    """make_static_zip stamps the current time into the ZIP; rewrite it with a fixed timestamp."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            fixed = zipfile.ZipInfo(info.filename, date_time=(1980, 1, 1, 0, 0, 0))
            fixed.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(fixed, source.read(info))
    return out.getvalue()


def package_bytes(spec):
    key = json.dumps(spec, sort_keys=True)
    if key not in _PKG_CACHE:
        if spec["kind"] == "signed":
            _PKG_CACHE[key] = base64.b64decode(_package(
                spec["id"], version=spec["version"], body=spec["body"]))
        else:
            _PKG_CACHE[key] = _fixed_zip(gv.make_static_zip(
                spec["id"], version=spec["version"], body=spec["body"]))
    return _PKG_CACHE[key]


def inspect_submission(raw):
    if not _INSPECTOR:
        _INSPECTOR.append(GameService(MockIdentityService(MockFirestore()), trusted_keys=TEST_TRUSTED_KEYS))
    return _INSPECTOR[0]._inspect_submission_bytes(raw)


def _apply(doc, fields, tokens):
    for key, value in (fields or {}).items():
        if value == DROP:
            doc.pop(key, None)
        else:
            doc[key] = tokens.get(value, value) if isinstance(value, str) else value
    return doc


def _decode(value):
    return value


class World:
    """Seeds the inner fake Firestore/bucket from a list of setup items; keeps name -> path maps."""

    def __init__(self, base, bucket):
        self.base = base
        self.bucket = bucket
        self.paths = {}
        self.hooks = []

    def put(self, collection, doc_id, data):
        self.base.collection(collection).document(doc_id).set(data)

    def owner(self, key):
        return TEACHERS[key][0]

    def share_id(self, owner_key, spec):
        raw = package_bytes(spec)
        return _shared_game_id(self.owner(owner_key), spec["id"], hashlib.sha256(raw).hexdigest())

    def add(self, item):
        kind = item[0]
        getattr(self, "add_" + kind)(*item[1:])

    def add_module(self, doc_id, spec):
        raw = package_bytes(spec["pkg"])
        digest_hex = hashlib.sha256(raw).hexdigest()
        tokens = {"$hash": digest_hex, "$bytes": len(raw)}
        doc = {
            "id": doc_id, "install_id": doc_id, "source_module_id": spec["pkg"]["id"],
            "owner_id": self.owner(spec.get("owner", "a")), "name": "합성 설치본", "version": spec["pkg"]["version"],
            "category": "합성", "description": "설명", "runtime_type": "static", "entry_file": "index.html",
            "status": "installed", "package_hash": digest_hex, "package_bytes": len(raw),
            "content_hash": "c" * 64, "source_type": "trusted_signature", "storage_layout": "versioned",
            "installed_at": NOW_ISO,
        }
        if "$content" in json.dumps(spec.get("fields", {})):
            tokens["$content_hash"] = inspect_submission(raw)["content_hash"]
        _apply(doc, spec.get("fields"), tokens)
        self.put("gameModules", doc_id, doc)
        try:
            prefix = _module_storage_prefix(doc_id, doc)
        except IdentityError:
            prefix = None
        if prefix is not None:
            self.paths["module:" + doc_id] = prefix + "__package.zip"
            if spec.get("files", "present") == "present":
                self.bucket.files[prefix + "__package.zip"] = (raw, "application/zip")

    def add_submission(self, sub_id, spec):
        raw = package_bytes(spec["pkg"])
        data = inspect_submission(raw)
        package_hash = data["package_hash"]
        prefix = f"game-submissions/{sub_id}/{package_hash}/"
        doc = {
            "id": sub_id, "owner_id": self.owner(spec.get("owner", "a")), "status": "approved",
            "source_module_id": data["source_module_id"], "title": "합성 제출물", "version": data["version"],
            "entry_file": data["entry_file"], "package_hash": package_hash, "content_hash": data["content_hash"],
            "package_bytes": len(raw), "storage_layout": "submission-archive-v1", "storage_prefix": prefix,
            "archive_object": prefix + "package.zip", "archive_generation": 1,
            "reviewer_uid": "uid_t_2", "reviewed_at": NOW_ISO, "visibility": "private",
            "approval": {"submission_id": sub_id, "package_hash": package_hash,
                         "content_hash": data["content_hash"], "source_module_id": data["source_module_id"],
                         "version": data["version"], "entry_file": data["entry_file"],
                         "archive_generation": 1, "reviewer_uid": "uid_t_2", "approved_at": NOW_ISO},
        }
        _apply(doc, spec.get("fields"), {"$hash": package_hash})
        self.put("gameSubmissions", sub_id, doc)
        if spec.get("files", "present") == "present":
            self.paths["submission:" + sub_id] = doc["archive_object"]
            self.bucket.files[doc["archive_object"]] = (
                spec.get("bytes", raw) if not isinstance(spec.get("bytes"), str) else raw[:-1] + b"x",
                "application/zip")

    def add_share(self, label, owner_key, spec_pkg, fields=None):
        raw = package_bytes(spec_pkg)
        digest_hex = hashlib.sha256(raw).hexdigest()
        share_id = self.share_id(owner_key, spec_pkg)
        doc = {"id": share_id, "owner_id": self.owner(owner_key), "source_module_id": spec_pkg["id"],
               "status": "published", "title": "기존 공유", "version": spec_pkg["version"],
               "package_hash": digest_hex, "source_type": "trusted_signature", "published_at": NOW_ISO}
        _apply(doc, fields, {})
        self.put("gameShares", share_id, doc)
        self.paths["share:" + label] = share_id

    def add_snapshot(self, label, owner_key, spec_pkg, mode):
        raw = package_bytes(spec_pkg)
        share_id = self.share_id(owner_key, spec_pkg)
        path = f"game-shares/{share_id}/{hashlib.sha256(raw).hexdigest()}/package.zip"
        content = {"same": raw, "short": raw[:-1], "swap": raw[:-1] + bytes([raw[-1] ^ 1])}[mode]
        self.bucket.files[path] = (content, "application/zip")
        self.paths["snapshot:" + label] = path

    def add_archive_path(self, label, owner_key, spec_pkg):
        """Names the share archive path of a package without writing the object (for faults)."""
        raw = package_bytes(spec_pkg)
        share_id = self.share_id(owner_key, spec_pkg)
        self.paths["snapshot:" + label] = f"game-shares/{share_id}/{hashlib.sha256(raw).hexdigest()}/package.zip"

    def add_raw(self, collection, doc_id, data):
        self.put(collection, doc_id, data)

    def add_fault(self, target, kind, arg=True):
        path = self.paths.get(target, target)
        self.bucket.faults.setdefault(path, {})[kind] = arg

    def add_hook(self, path, nth, update, target=None):
        hook = {"path": path, "nth": nth, "update": update}
        if target:
            hook["target"] = target
        self.hooks.append(hook)


def seed_base(base):
    for key, (doc_id, uid) in TEACHERS.items():
        base.collection("teachers").document(doc_id).set(
            {"id": doc_id, "uid": uid, "email": doc_id + "@school.example", "active": True})
    base.collection("teachers").document("t_no_uid").set({"id": "t_no_uid", "active": True})
    base.collection("students").document("s_cloud_1").set({"id": "s_cloud_1"})


def snapshot_state(base, bucket):
    docs = {}
    for name, collection in base._cols.items():
        for doc_id, data in collection._docs.items():
            docs[f"{name}/{doc_id}"] = jsonable(data)
    objects = {path: {"bytes": len(content), "sha256": shorten(content), "content_type": ctype}
               for path, (content, ctype) in bucket.files.items()}
    return docs, objects


def diff_state(before, after):
    changed = {}
    for path in sorted(set(before[0]) | set(after[0])):
        if before[0].get(path) != after[0].get(path):
            changed[path] = after[0].get(path, "$deleted")
    objects = {}
    for path in sorted(set(before[1]) | set(after[1])):
        if before[1].get(path) != after[1].get(path):
            objects[path] = after[1].get(path, "$deleted")
    return {"docs": changed, "objects": objects}


def capture(function):
    try:
        return {"result": jsonable(function())}
    except IdentityError as error:
        return {"error": {"status": error.status, "code": error.code, "message": str(error)}}
    except Exception as error:  # recorded, so a changed failure mode is caught too
        return {"exception": {"type": type(error).__name__, "message": str(error)}}


class patched_game_modules:
    """Fixed clock, counter uuid and a stubbed scan for every game service module that binds them."""

    def __init__(self, verdict="clean"):
        self.verdict = verdict
        self.patches = []

    def __enter__(self):
        fake_uuid = FakeUuid()
        for name, module in sorted(sys.modules.items()):
            if not name.startswith("cloud.game_service") or module is None:
                continue
            if getattr(module, "datetime", None) is datetime:
                self.patches.append(mock.patch.object(module, "datetime", FixedDatetime))
            if getattr(module, "uuid", None) is real_uuid:
                self.patches.append(mock.patch.object(module, "uuid", fake_uuid))

        def fake_scan(source_bytes, *, stage, settings):
            return {"stage": stage, "mode": "enforce", "package_sha256": hashlib.sha256(source_bytes).hexdigest(),
                    "scanned_at": NOW_ISO, **json.loads(json.dumps(SCAN_REPORTS[self.verdict]))}

        self.patches.append(mock.patch.object(game_scanning, "scan_package", side_effect=fake_scan))
        self.patches.append(mock.patch("google.cloud.firestore.transactional", PASSTHROUGH))
        for patch in self.patches:
            patch.start()
        return self

    def __exit__(self, *exc):
        for patch in reversed(self.patches):
            patch.stop()


def run_case(case_args, call, world_cls=World):
    """Replay one case; ``call(service, step)`` makes the recorded service call."""
    with patched_game_modules() as patched:
        base = MockFirestore()
        seed_base(base)
        bucket = FaultBucket()
        world = world_cls(base, bucket)
        for item in case_args.get("setup", []):
            world.add(item)
        log = []
        db = RecordingFirestore(base, log, world.hooks)
        service = GameService(MockIdentityService(db), trusted_keys=TEST_TRUSTED_KEYS)
        service.bucket = RecordingBucket(bucket, log)
        steps = []
        for step in case_args["steps"]:
            if step.get("bucket") == "none":
                service.bucket = None
            else:
                service.bucket = RecordingBucket(bucket, log)
            patched.verdict = step.get("scan", "clean")
            before = snapshot_state(base, bucket)
            del log[:]
            out = capture(lambda: call(service, step))
            out["calls"] = list(log)
            out["changed"] = diff_state(before, snapshot_state(base, bucket))
            steps.append(abbreviate(out))
        return steps


def publish_call(service, step):
    return service.publish_game_share(ACTORS[step["actor"]], step["payload"])


def run_publish_case(case_args):
    return run_case(case_args, publish_call)


def record():
    """Write the fixture from the CURRENT code. Run it only on the pre-split code."""
    cases = []
    for case in CASES():
        cases.append({"name": case["name"], "args_digest": args_digest(case["args"]),
                      "expected": run_publish_case(case["args"])})
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    text = "{\"cases\":[\n" + ",\n".join(json.dumps(case, ensure_ascii=False, sort_keys=True,
                                                    separators=(",", ":")) for case in cases) + "\n]}\n"
    FIXTURE.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- case builders
OK = {"rights_confirmed": True, "privacy_reviewed": True}


def module(doc_id, spec_pkg=None, owner="a", files="present", **fields):
    return ["module", doc_id, {"pkg": spec_pkg or pkg(), "owner": owner, "files": files, "fields": fields}]


def submission(sub_id, spec_pkg=None, owner="a", files="present", tamper=False, **fields):
    spec = {"pkg": spec_pkg or pkg("mod-s", kind="plain"), "owner": owner, "files": files, "fields": fields}
    if tamper:
        spec["bytes"] = "tamper"
    return ["submission", sub_id, spec]


def step(actor="a", scan="clean", bucket=None, **payload):
    out = {"actor": actor, "payload": {**OK, **payload}, "scan": scan}
    if bucket:
        out["bucket"] = bucket
    return out


def raw_step(actor, payload, **extra):
    return {"actor": actor, "payload": payload, "scan": "clean", **extra}


def long_id(length):
    return "a" * length


def jsonable_args(setup, steps):
    return jsonable({"setup": setup, "steps": steps})


def CASES():
    cases = []

    def add(name, setup, steps):
        cases.append({"name": name, "args": jsonable_args(setup, steps)})

    pk_plain = pkg("mod-s", kind="plain")
    pk_a = pkg("mod-a")

    # 1. Review confirmation and teacher checks come first.
    add("review_and_actor_checks", [], [
        raw_step("a", {}), raw_step("a", {"rights_confirmed": True}),
        raw_step("a", {"rights_confirmed": True, "privacy_reviewed": "yes"}),
        raw_step("a", {"rights_confirmed": False, "privacy_reviewed": True}),
        raw_step("student", dict(OK)), raw_step("nobody", dict(OK)), raw_step("no_uid", dict(OK)),
        raw_step("a", dict(OK)),
    ])

    # 2. Submission path errors, in order.
    add("submission_path_errors", [
        submission("s-ok", pk_plain),
        submission("s-pending", pk_plain, status="pending_review"),
        submission("s-other", pk_plain, owner="b"),
        submission("s-noapproval", pk_plain, approval=DROP),
        submission("s-badapproval", pk_plain, approval={"submission_id": "s-badapproval", "package_hash": "x"}),
        submission("s-nofile", pk_plain, files="absent"),
        submission("s-layout", pk_plain, storage_layout="other"),
        submission("s-gen", pk_plain, archive_generation=5),
        submission("s-tampered", pk_plain, tamper=True),
        submission("s-dl", pk_plain), ["fault", "submission:s-dl", "download_error"],
    ], [
        step(submission_id="bad id!"), step(submission_id="s-missing"), step(submission_id="s-other"),
        step(submission_id="s-pending"), step(submission_id="s-noapproval"), step(submission_id="s-badapproval"),
        step(submission_id="s-nofile"), step(submission_id="s-layout"), step(submission_id="s-gen"),
        step(submission_id="s-tampered"), step(submission_id="s-dl"), step(submission_id="s-ok", bucket="none"),
        step(submission_id=" s-other "),
    ])

    # 3. Approval revoked while the package is being checked.
    add("submission_revoked_during_check", [
        submission("s-ok", pk_plain),
        ["hook", "gameSubmissions/s-ok", 1, {"status": "revoked"}],
    ], [step(submission_id="s-ok")])
    add("submission_approval_changed_during_check", [
        submission("s-ok", pk_plain),
        ["hook", "gameSubmissions/s-ok", 1, {"approval": {"submission_id": "s-ok", "package_hash": "changed"}}],
    ], [step(submission_id="s-ok")])

    # 4. Publishing an approved submission, then again.
    add("submission_success_and_repeat", [submission("s-ok", pk_plain)], [
        step(submission_id="s-ok", description="  설명 덮어쓰기  ", subject="수학", grade_band="3학년",
             tags=["분수", "곱셈", 7]),
        step(submission_id="s-ok"),
    ])

    # 5. Module id, ownership, install state and runtime type checks.
    add("module_checks", [
        module("inst-b", owner="b"), module("inst-off", status="uninstalled"), module("inst-nostatus", status=DROP),
        module("inst-server", runtime_type="server"), module("inst-noruntime", runtime_type=DROP),
        module("inst-both", status="uninstalled", runtime_type="server"),
    ], [
        raw_step("a", dict(OK)), raw_step("a", {**OK, "module_id": 5}), raw_step("a", {**OK, "module_id": "bad id!"}),
        step(module_id="question-quiz"), step(module_id="drawer-sort"), step(module_id="inst-missing"),
        step(module_id="inst-b"), step(module_id="inst-off"), step(module_id="inst-nostatus"),
        step(module_id="inst-server"), step(module_id="inst-noruntime"), step(module_id="inst-both"),
        step(actor="b", module_id="inst-b", scan="blocked"),
    ])

    # 6. Pointer installs: publish from the approved submission they came from.
    ptr = {"storage_layout": "product-pointer-v1"}
    add("pointer_installs", [
        submission("s-ok", pk_plain), submission("s-b", pk_plain, owner="b"),
        module("ptr-ok", pk_plain, files="absent", submission_id="s-ok", **ptr),
        module("ptr-nosub", pk_plain, files="absent", **ptr),
        module("ptr-gone", pk_plain, files="absent", submission_id="s-gone", **ptr),
        module("ptr-other", pk_plain, files="absent", submission_id="s-b", **ptr),
        module("ptr-int", pk_plain, files="absent", submission_id=5, **ptr),
        module("ptr-empty", pk_plain, files="absent", submission_id="", **ptr),
    ], [
        step(module_id="ptr-nosub"), step(module_id="ptr-gone"), step(module_id="ptr-other"),
        step(module_id="ptr-int"), step(module_id="ptr-empty"),
        step(module_id="ptr-ok", tags=["포인터"]),
    ])

    # 7. Source id, version and hash checks.
    add("source_identity_checks", [
        module("m-badsrc", source_module_id="bad id!"), module("m-long", source_module_id=long_id(201)),
        module("m-longshared", shared_from={"share_id": "sh1", "source_module_id": long_id(201)}),
        module("m-badshared", shared_from={"share_id": "sh1", "source_module_id": "bad id!"}),
        module("m-nover", version=DROP), module("m-badver", version="bad ver!"),
        module("m-nohash", package_hash=DROP, storage_layout="legacy"), module("m-badhash", package_hash="XYZ", storage_layout="legacy"),
        module("m-upperhash", package_hash="A" * 64, storage_layout="legacy"),
        module("m-spaces", version="  1.0.0  "),
    ], [
        step(module_id="m-badsrc"), step(module_id="m-long"), step(module_id="m-longshared"),
        step(module_id="m-badshared"), step(module_id="m-nover"), step(module_id="m-badver"),
        step(module_id="m-nohash"), step(module_id="m-badhash"), step(module_id="m-upperhash"),
        step(module_id="m-spaces", bucket="none"), step(module_id="m-badver", bucket="none"),
        step(module_id="m-spaces", tags="x", scan="blocked"),
    ])

    # 8. The installed ZIP: bucket, existence, metadata, download, size and hash checks.
    add("source_package_checks", [
        module("m-nofile", pkg("mod-1"), files="absent"),
        module("m-reload", pkg("mod-2")), ["fault", "module:m-reload", "reload_error"],
        module("m-gen0", pkg("mod-3")), ["fault", "module:m-gen0", "generation0"],
        module("m-big", pkg("mod-4")), ["fault", "module:m-big", "size", 50 * 1024 * 1024 + 1],
        module("m-download", pkg("mod-5")), ["fault", "module:m-download", "download_error"],
        module("m-size", pkg("mod-6")), ["fault", "module:m-size", "size_delta", 1],
        module("m-zero", pkg("mod-7")), ["fault", "module:m-zero", "size", 0],
        module("m-hash", pkg("mod-8"), package_hash="b" * 64),
        module("m-legacy", pkg("mod-9"), storage_layout="legacy"),
    ], [
        step(module_id=name) for name in ("m-nofile", "m-reload", "m-gen0", "m-big", "m-download", "m-size",
                                           "m-zero", "m-hash")
    ] + [step(module_id="m-legacy", tags=5)])

    # 9. Tag, subject and grade checks run before the malware scan.
    add("tag_checks", [module("m-ok", pk_a)], [
        step(module_id="m-ok", tags="x"), step(module_id="m-ok", tags=[str(i) for i in range(11)]),
        step(module_id="m-ok", tags=[5]), step(module_id="m-ok", tags=[""]), step(module_id="m-ok", tags=["   "]),
        step(module_id="m-ok", tags=["가" * 31]), step(module_id="m-ok", tags=["ok", None]),
        step(module_id="m-ok", tags="x", scan="blocked"), step(module_id="m-ok", tags=["가" * 30], scan="blocked"), step(module_id="m-ok", tags=None, scan="unavailable"),
    ])

    # 10. Installed copies of approved submissions.
    sub_mod = {"source_type": "approved_submission", "content_hash": "$content_hash"}
    add("approved_submission_copies", [
        submission("s-ok", pk_plain), submission("s-pend", pk_plain, status="pending_review"),
        module("c-ok", pk_plain, submission_id="s-ok", **sub_mod),
        module("c-badhash", pk_plain, submission_id="s-ok", source_type="approved_submission", content_hash="d" * 64),
        module("c-gone", pk_plain, submission_id="s-gone", **sub_mod),
        module("c-badid", pk_plain, submission_id="bad id!", **sub_mod),
        module("c-pend", pk_plain, submission_id="s-pend", **sub_mod),
        module("c-srcid", pk_plain, submission_id="s-ok", source_module_id="other-mod", **{k: v for k, v in sub_mod.items() if k != "source_module_id"}),
        module("c-nosubid", pk_plain, source_type="approved_submission", content_hash="$content_hash"),
    ], [
        step(module_id="c-badhash"), step(module_id="c-gone"), step(module_id="c-badid"),
        step(module_id="c-pend"), step(module_id="c-srcid"), step(module_id="c-nosubid"),
        step(module_id="c-ok", subject="과학", tags=["복사본"]), step(module_id="c-ok"),
    ])

    # 11. Ordinary installed copies: source policy, scan, manifest identity, then the share.
    add("ordinary_copies", [
        module("n-ok", pk_a), module("n-plain", pkg("mod-p", kind="plain")),
        module("n-id", pkg("mod-i"), source_module_id="other-id"),
        module("n-ver", pkg("mod-v"), version="2.0.0"),
        module("n-entry", pkg("mod-e"), entry_file="main.html"),
    ], [
        step(module_id="n-plain"), step(module_id="n-id"), step(module_id="n-ver"), step(module_id="n-entry"),
        step(module_id="n-ok", scan="blocked"), step(module_id="n-ok", scan="unavailable"),
        step(module_id="n-ok", description="덮어쓴 설명", subject="수학", grade_band="3학년",
                                          tags=["a", " b "]),
        step(module_id="n-ok"),
    ])

    # 12. Shared copies keep the original manifest id when they are shared again.
    add("shared_from_variants", [
        module("copy-1", pkg("mod-a"), source_module_id="local-x",
               shared_from={"share_id": "sh1", "source_module_id": "mod-a"}),
        module("copy-2", pkg("mod-b"), shared_from={"share_id": "sh1"}),
        module("mod-c", pkg("mod-c"), source_module_id=DROP, shared_from="text"),
        module("copy-5", pkg("mod-e"), source_module_id="local-y", shared_from={"share_id": "sh1"}),
    ], [step(module_id=name) for name in ("copy-1", "copy-2", "mod-c", "copy-5")])

    # 13. A saved snapshot already exists: same bytes, different size or hash, unreadable.
    add("existing_snapshot", [
        module("s-same", pkg("mod-1")), ["snapshot", "same", "a", pkg("mod-1"), "same"],
        module("s-short", pkg("mod-2")), ["snapshot", "short", "a", pkg("mod-2"), "short"],
        module("s-swap", pkg("mod-3")), ["snapshot", "swap", "a", pkg("mod-3"), "swap"],
        module("s-reload", pkg("mod-4")), ["snapshot", "reload", "a", pkg("mod-4"), "same"],
        ["fault", "snapshot:reload", "reload_error"],
        module("s-gen", pkg("mod-5")), ["snapshot", "gen", "a", pkg("mod-5"), "same"],
        ["fault", "snapshot:gen", "generation0"],
        module("s-dl", pkg("mod-6")), ["snapshot", "dl", "a", pkg("mod-6"), "same"],
        ["fault", "snapshot:dl", "download_error"],
        module("s-big", pkg("mod-7")), ["snapshot", "big", "a", pkg("mod-7"), "same"],
        ["fault", "snapshot:big", "size", 50 * 1024 * 1024 + 1],
    ], [step(module_id=name) for name in ("s-short", "s-swap", "s-reload", "s-gen", "s-dl", "s-big", "s-same")])

    # 14. No saved snapshot: upload it, or lose a race with a concurrent publish.
    add("snapshot_upload_and_race", [
        module("r-race", pkg("mod-1")), ["snapshot", "race", "a", pkg("mod-1"), "same"],
        ["fault", "snapshot:race", "exists_false_once"],
        module("r-swap", pkg("mod-2")), ["snapshot", "swap", "a", pkg("mod-2"), "swap"],
        ["fault", "snapshot:swap", "exists_false_once"],
        module("r-gen", pkg("mod-3")), ["snapshot", "gen", "a", pkg("mod-3"), "same"],
        ["fault", "snapshot:gen", "exists_false_once"], ["fault", "snapshot:gen", "generation0"],
        module("r-fail", pkg("mod-4")), ["archive_path", "fail", "a", pkg("mod-4")],
        ["fault", "snapshot:fail", "upload_error"],
        module("r-short", pkg("mod-5")), ["snapshot", "short", "a", pkg("mod-5"), "short"],
        ["fault", "snapshot:short", "exists_false_once"],
        module("r-dl", pkg("mod-6")), ["snapshot", "dl", "a", pkg("mod-6"), "same"],
        ["fault", "snapshot:dl", "exists_false_once"], ["fault", "snapshot:dl", "download_error"],
    ], [step(module_id=name) for name in ("r-swap", "r-gen", "r-fail", "r-short", "r-dl", "r-race")])

    # 15. The transaction: an existing share of the same snapshot.
    for label, fields, repeat in (
            ("owned_by_someone_else", {"owner_id": "t_cloud_2"}, False),
            ("hash_changed", {"package_hash": "e" * 64}, False),
            ("already_published", {}, False),
            ("withdrawn_then_republished", {"status": "withdrawn", "withdrawn_at": NOW_ISO}, True),
            ("unknown_status", {"status": "draft"}, False)):
        steps = [step(module_id="n-ok", subject="국어", tags=["다시"])]
        if repeat:
            steps.append(step(module_id="n-ok"))
        add("existing_share_" + label, [module("n-ok", pk_a), ["share", "x", "a", pk_a, fields]], steps)

    # 16. The transaction when the share came from an approved submission copy.
    for label, hooks, extra, fields in (
            ("approval_revoked_in_transaction", [["hook", "gameSubmissions/s-ok", 1, {"status": "revoked"}]], [], None),
            ("revoked_and_delete_fails", [["hook", "gameSubmissions/s-ok", 1, {"status": "revoked"}],
                                          ["archive_path", "arch", "a", pk_plain],
                                          ["fault", "snapshot:arch", "delete_error"]], [], None),
            ("revoked_but_snapshot_existed", [["hook", "gameSubmissions/s-ok", 1, {"status": "revoked"}],
                                              ["snapshot", "pre", "a", pk_plain, "same"]], [], None),
            ("published_share_updates_submission", [], [["share", "x", "a", pk_plain, {}]], None),
            ("withdrawn_share_updates_both", [], [["share", "x", "a", pk_plain, {"status": "withdrawn"}]], None),
            ("other_owner_share", [], [["share", "x", "a", pk_plain, {"owner_id": "t_cloud_2"}]], None),
            ("fresh_share", [], [], None)):
        setup = [submission("s-ok", pk_plain), module("c-ok", pk_plain, submission_id="s-ok", **sub_mod)] + hooks + extra
        add("submission_copy_transaction_" + label, setup, [step(module_id="c-ok")])
    return cases
