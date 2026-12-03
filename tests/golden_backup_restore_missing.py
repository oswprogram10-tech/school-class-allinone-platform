"""Synthetic worlds and a replay harness for the active restore golden (plan 4-5, step c3).

tests/fixtures/backup_restore_missing_golden_4_5.json was recorded from
BackupRestoreMixin.restore_missing (cloud/backup_restore.py) BEFORE that method
was split into smaller private methods, and is replayed afterwards.

Each world is built once per process with the real service code on the
in-memory fakes of tests/test_firebase_backup.py (seed, policy, create_backup
with the clock frozen), then some data is "lost". Every run works on a deep
copy of that world. The service's Firestore and both buckets are wrapped by
recording proxies (test side only; the fakes are not changed), so the record of
a run is the ordered list of every storage call restore_missing made, including
the real helpers it calls (_load_completed_run, _load_manifest,
_verify_manifest_objects, _read_restore_records, _active_restore_plan,
_restore_server_game_states, _read_object, ...): document get/create/set/
update/delete with path and a content digest, query streams with the ids they
yielded, blob exists/reload/download/upload/delete with path, generation
conditions, length and sha256, the generation/size reads, write_option and each
_media_bucket()/_backup_bucket() selection. After the run the whole store
(every document, every object of both buckets) is compared with the start
state, and the result or error (kind, status, code, message, cause kind) is
kept. Only ``_now`` and ``secrets`` inside cloud.backup_restore are replaced
during a run (fixed clock and body object names).

Failure injection: a run can make the k-th recorded storage call raise before
it takes effect ("raise"), raise after it took effect ("after"), silently do
nothing ("noop"), or (create) take effect but return no update_time
("no_update_time"). The sweeps replay a base case once per injectable call and
mode; a sweep run stores only the calls after the injected one (the calls
before it must equal the base case's), and identical outcomes are stored once.
Hooks change the world just before the n-th call that starts with a given text
(a concurrent writer), without being recorded as calls.

Regenerate the fixture ONLY from the pre-split code (never from the split code),
from the repository root, with one line:

    python -B -c "import sys; sys.path[:0] = ['.', 'tests']; from golden_backup_restore_missing import record; record()"

``record()`` is never called while the tests run; the tests only replay.
Synthetic data only; no emulator, network or real account.
"""
import contextlib
import copy
import hashlib
import json
import sys
import types
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from cloud import backup_manifest as M
from cloud import backup_restore as R
from cloud import backup_snapshot
from cloud.backup_service import BackupService
from cloud.identity import IdentityError

try:
    import test_firebase_backup as F
    from backup_time_patch import patch_backup_now
except ImportError:  # pragma: no cover - imported as tests.<name>
    from tests import test_firebase_backup as F
    from tests.backup_time_patch import patch_backup_now

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "backup_restore_missing_golden_4_5.json"
BUILD_NOW = datetime(2026, 10, 18, 9, 0, tzinfo=timezone.utc)
RESTORE_NOW = datetime(2026, 10, 18, 10, 0, tzinfo=timezone.utc)
ACTOR = {"id": "t1", "role": "teacher"}
OPERATION_ID = "0123456789abcdef0123456789abcdef"
INJECTABLE = {"get", "create", "set", "update", "delete", "stream", "exists", "reload", "download", "upload",
              "blob.delete", "list"}
WRITES = {"create", "set", "update", "delete", "upload", "blob.delete"}


class InjectedFailure(Exception):
    pass


class FixedDatetime(datetime):
    """``datetime`` whose now() is BUILD_NOW; only the fakes' and snapshot reader's module names are patched."""

    @classmethod
    def now(cls, tz=None):
        frozen = cls(2026, 10, 18, 9, 0, tzinfo=timezone.utc)
        return frozen if tz is not None else frozen.replace(tzinfo=None)


def _default(value):
    if isinstance(value, datetime):
        return {"$dt": value.isoformat()}
    if isinstance(value, (bytes, bytearray)):
        return {"$bytes": hashlib.sha256(bytes(value)).hexdigest()[:16], "len": len(value)}
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    return repr(value)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=_default)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()[:12]


def bytes_tag(payload):
    return f"{len(payload)}:{hashlib.sha256(bytes(payload)).hexdigest()[:12]}"


# ---------------------------------------------------------------- recording proxies
class Recorder:
    def __init__(self, world, inject=(), hooks=()):
        self.world = world
        self.calls = []
        self.kinds = []
        self.inject = {item["k"]: item["mode"] for item in inject}
        self.hooks = [dict(hook, seen=0) for hook in hooks]

    def short(self, text):
        return shorten(self.world, text)

    def note(self, line):
        self.calls.append(self.short(line))
        self.kinds.append(None)

    def op(self, kind, line, apply, describe=None):
        for hook in self.hooks:
            if line.startswith(hook["at"]):
                hook["seen"] += 1
                if hook["seen"] == hook["n"]:
                    apply_mutation(self.world, hook["do"])
        index = len(self.calls)
        mode = self.inject.get(index)
        if mode is None:
            try:
                value = apply()
            except Exception as error:
                self.calls.append(self.short(line) + " -> raised " + type(error).__name__)
                self.kinds.append(kind)
                raise
            self.calls.append(self.short(line + (describe(value) if describe else "")))
            self.kinds.append(kind)
            return value
        if kind not in INJECTABLE:  # pragma: no cover - guards a bad case
            raise AssertionError("not injectable: " + line)
        self.calls.append(self.short(line) + " !" + mode)
        self.kinds.append(kind)
        if mode == "raise":
            raise InjectedFailure("injected failure")
        if mode == "after":
            apply()
            raise InjectedFailure("injected failure")
        if mode == "noop":
            return None
        if mode == "no_update_time":
            apply()
            return types.SimpleNamespace()
        raise AssertionError(mode)  # pragma: no cover


def shorten(world, text):
    """Spell the world's long run id and operation key as $run / $op in recorded text."""
    run_id = world.info["run_id"]
    operation_key = world.info["operation_path"].rsplit("/", 1)[1]
    return (text.replace(f"backups/runs/{run_id}/", "$run/").replace(run_id, "$run_id")
            .replace(operation_key, "$op"))


def _snap_tag(snap):
    return " -> " + (("#" + digest(snap.to_dict())) if snap.exists else "missing")


class RecDoc:
    def __init__(self, rec, inner):
        self._rec = rec
        self._inner = inner

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def get(self, *args, **kwargs):
        return self._rec.op("get", "get " + self._inner.path, lambda: self._inner.get(*args, **kwargs), _snap_tag)

    def create(self, data):
        return self._rec.op("create", f"create {self._inner.path} #{digest(data)}", lambda: self._inner.create(data))

    def set(self, data):
        return self._rec.op("set", f"set {self._inner.path} #{digest(data)}", lambda: self._inner.set(data))

    def update(self, data):
        return self._rec.op("update", f"update {self._inner.path} #{digest(data)}", lambda: self._inner.update(data))

    def delete(self, option=None):
        return self._rec.op("delete", f"delete {self._inner.path} option={option!r}",
                            lambda: self._inner.delete(option=option))


class RecQuery:
    def __init__(self, rec, inner, name, parts):
        self._rec = rec
        self._inner = inner
        self._name = name
        self._parts = parts

    def where(self, field, op, value):
        return RecQuery(self._rec, self._inner.where(field, op, value), self._name,
                        self._parts + [f"where {field}{op}{value!r}"])

    def limit(self, count):
        return RecQuery(self._rec, self._inner.limit(count), self._name, self._parts + [f"limit {count}"])

    def document(self, doc_id):
        return RecDoc(self._rec, self._inner.document(doc_id))

    def stream(self, *args, **kwargs):
        line = " ".join(["stream " + self._name] + self._parts)
        rows = self._rec.op("stream", line, lambda: list(self._inner.stream(*args, **kwargs)),
                            lambda rows: " -> " + ",".join(snap.id for snap in rows))
        return iter(rows)


class RecDB:
    def __init__(self, rec, inner):
        self._rec = rec
        self._inner = inner

    def collection(self, name):
        return RecQuery(self._rec, self._inner.collection(name), name, [])

    def document(self, path):
        return RecDoc(self._rec, self._inner.document(path))

    def write_option(self, last_update_time):
        self._rec.note(f"write_option {last_update_time!r}")
        return self._inner.write_option(last_update_time=last_update_time)

    def __getattr__(self, name):
        self._rec.note("db." + name)
        return getattr(self._inner, name)


class RecBlob:
    def __init__(self, rec, tag, inner):
        self._rec = rec
        self._tag = tag
        self._inner = inner
        self._name = f"{tag}:{inner.name}" + ("" if inner.selected_generation is None
                                               else f"@{inner.selected_generation}")

    def __getattr__(self, name):
        return getattr(self._inner, name)

    @property
    def generation(self):
        value = self._inner.generation
        self._rec.note(f"generation {self._name} = {value!r}")
        return value

    @property
    def size(self):
        value = self._inner.size
        self._rec.note(f"size {self._name} = {value!r}")
        return value

    def exists(self):
        return self._rec.op("exists", "exists " + self._name, self._inner.exists, lambda value: f" -> {value}")

    def reload(self, *args, **kwargs):
        return self._rec.op("reload", "reload " + self._name, lambda: self._inner.reload(*args, **kwargs))

    def download_as_bytes(self, **kwargs):
        return self._rec.op("download", f"download {self._name} {sorted(kwargs.items())}",
                            lambda: self._inner.download_as_bytes(**kwargs), lambda data: " -> " + bytes_tag(data))

    def upload_from_string(self, payload, content_type=None, if_generation_match=None):
        line = (f"upload {self._name} {bytes_tag(payload)} type={content_type} "
                f"if_generation_match={if_generation_match!r}")
        return self._rec.op("upload", line, lambda: self._inner.upload_from_string(
            payload, content_type=content_type, if_generation_match=if_generation_match))

    def delete(self, if_generation_match=None):
        return self._rec.op("blob.delete", f"blob.delete {self._name} if_generation_match={if_generation_match!r}",
                            lambda: self._inner.delete(if_generation_match=if_generation_match))


class RecBucket:
    def __init__(self, rec, tag, inner):
        self._rec = rec
        self._tag = tag
        self._inner = inner

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def blob(self, name, generation=None):
        return RecBlob(self._rec, self._tag, self._inner.blob(name, generation))

    def list_blobs(self, prefix="", max_results=None):
        rows = self._rec.op("list", f"list {self._tag}:{prefix} max={max_results}",
                            lambda: list(self._inner.list_blobs(prefix=prefix, max_results=max_results)),
                            lambda rows: " -> " + ",".join(blob.name for blob in rows))
        return iter(RecBlob(self._rec, self._tag, blob) for blob in rows)


# ---------------------------------------------------------------- worlds
class World:
    def __init__(self, db, backup, media, info):
        self.db = db
        self.backup = backup
        self.media = media
        self.info = info

    def bucket(self, tag):
        return {"B": self.backup, "M": self.media}[tag]


def _state(db, media, install, class_id="c1", owner="t1", body=True):
    ident = f"{install}__{class_id}"
    raw = json.dumps({"lesson": "합성 " + install, "players": ["s1"]}).encode("utf-8")
    row = {"install_id": install, "class_id": class_id, "owner_id": owner, "game_id": "eduworld",
           "object": None, "generation": None, "sha256": None, "bytes": 0, "boot_id": "boot-old-1",
           "rev": 4, "fence": 3, "digest": None, "updated_at": F.NOW}
    if body:
        path = f"server-game-states/{install}/{class_id}/" + hashlib.md5(ident.encode()).hexdigest() + ".json"
        media.put(path, raw)
        row.update({"object": path, "generation": media.blob(path).generation, "bytes": len(raw),
                    "sha256": M.sha256_hex(raw)})
    db.collection("serverGameStates").document(ident).set(row)
    return ident, row


@contextlib.contextmanager
def frozen_build_clock():
    with contextlib.ExitStack() as stack:
        stack.enter_context(patch_backup_now(return_value=BUILD_NOW))
        stack.enter_context(mock.patch.object(F, "datetime", FixedDatetime))
        stack.enter_context(mock.patch.object(backup_snapshot, "datetime", FixedDatetime))
        stack.enter_context(mock.patch("time.time", return_value=BUILD_NOW.timestamp()))
        yield


def _lose_state(db, media, ident, row):
    db.collection("serverGameStates").document(ident).delete()
    if row.get("object"):
        media.blob(row["object"]).delete()


def _build(name):
    service, db, backup, media = F.build_service()
    F.seed(db, media)
    service.save_policy(ACTOR, dict(F.FULL_POLICY))
    states = {}
    if name in {"main", "nothing"}:
        db.collection("attachments").document("att2").set({"owner_id": "t1", "name": "g", "updated_at": F.NOW})
        media.put("attachments/att2", b"attach-two-bytes")
        for install, owner, body in (("inst1", "t1", True), ("inst2", "t1", True), ("inst3", "t1", False),
                                     ("inst4", "t1", True), ("inst5", "t2", True)):
            ident, row = _state(db, media, install, owner=owner, body=body)
            states[ident] = row
    if name == "limit":
        for index in range(300):
            db.collection("problems").document(f"px{index:03d}").set(
                {"author_id": "t1", "title": f"합성 {index}", "updated_at": F.NOW})
    result = service.create_backup(ACTOR, {"idempotency_key": "golden-" + name, "deadline_seconds": 55})
    if result["status"] != "complete":  # pragma: no cover - world guard
        raise AssertionError(result)
    run_id = result["run_id"]
    if name == "main":
        db.collection("problems").document("p1").delete()
        db.collection("answers").document("ans1").delete()
        media.blob("attachments/att1").delete()
        media.blob("attachments/att2").delete()
        for ident in ("inst1__c1", "inst3__c1", "inst4__c1", "inst5__c1"):
            _lose_state(db, media, ident, states[ident])
        # Protected (never restored) and live-only data that must stay as it is.
        db.collection("studentLogins").document("loginhash").delete()
        db.collection("problems").document("p_live").set({"author_id": "t1", "title": "백업 뒤 자료"})
    if name == "limit":
        db.collection("problems").document("p1").delete()
    run = db.collection("backupRuns").document(run_id).get().to_dict()
    manifest = json.loads(backup.store[run["manifest_object"]][0])
    objects = {f"{entry['collection']}/{entry['id']}": entry["object"] for entry in manifest["media"]}
    objects.update({f"fragment/{entry['collection']}/{entry['seq']}": entry["object"]
                    for entry in manifest["fragments"]})
    info = {"run_id": run_id, "manifest_object": run["manifest_object"], "objects": objects,
            "operation_path": "backupRestoreOperations/" + hashlib.sha256(
                ("t1|" + OPERATION_ID).encode("utf-8")).hexdigest()}
    with mock.patch.object(R, "_now", lambda: RESTORE_NOW):
        try:
            preview = service.restore_preview(ACTOR, {"run_id": run_id, "verify_hashes": True})
            info["plan"] = (preview.get("restore_plan") or {}).get("plan_sha256")
        except IdentityError:
            info["plan"] = None
    return World(db, backup, media, info)


_WORLDS = {}


def build_world(name):
    if name not in _WORLDS:
        with frozen_build_clock():
            _WORLDS[name] = _build(name)
    return _WORLDS[name]


def world_fingerprint(world):
    return digest(store_state(world))


# ---------------------------------------------------------------- mutations
def _resolve(world, value):
    if isinstance(value, str) and value.startswith("$"):
        key, _, rest = value[1:].partition(":")
        if key == "obj":
            return world.info["objects"][rest]
        if key == "op":
            return world.info["operation_path"]
        if key == "fresh":
            return value
        return world.info[key]
    if isinstance(value, list):
        return [_resolve(world, item) for item in value]
    if isinstance(value, dict):
        return {k: _resolve(world, v) for k, v in value.items()}
    return value


def _decode(value):
    """Case data spells datetimes as {"$dt": iso} (canonical() writes them so)."""
    if isinstance(value, dict):
        if set(value) == {"$dt"}:
            return datetime.fromisoformat(value["$dt"])
        return {key: _decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_decode(item) for item in value]
    return value


def apply_mutation(world, mutation):
    kind, *rest = _resolve(world, mutation)
    db = world.db
    if kind == "put_doc":
        path, data = rest
        db.data[path] = _decode(data)
        db.touch(path)
    elif kind == "update_doc":
        path, fields = rest
        db.data[path] = {**db.data[path], **_decode(fields)}
        db.touch(path)
    elif kind == "del_doc":
        db.data.pop(rest[0], None)
    elif kind == "put_obj":
        tag, name, text = rest
        world.bucket(tag).put(name, text.encode("utf-8"))
    elif kind == "swap_bytes":
        tag, name, text = rest
        bucket = world.bucket(tag)
        bucket.store[name] = (text.encode("utf-8"), bucket.store[name][1])
    elif kind == "del_obj":
        tag, name = rest
        world.bucket(tag).store.pop(name, None)
    elif kind == "scope_append":
        # Re-sign the manifest with one extra scope entry; only the boundary check looks at it.
        key, value = rest
        manifest = json.loads(world.backup.store[world.info["manifest_object"]][0])
        manifest["scope"].setdefault(key, []).append(value)
        payload = M.canonical_bytes(manifest)
        world.backup.put(world.info["manifest_object"], payload)
        run_path = "backupRuns/" + world.info["run_id"]
        db.data[run_path] = {**db.data[run_path], "manifest_sha256": M.sha256_hex(payload)}
    else:  # pragma: no cover
        raise AssertionError(kind)


# ---------------------------------------------------------------- state and outcome
def store_state(world):
    docs = {path: data for path, data in world.db.data.items()}
    objects = {}
    for tag in ("B", "M"):
        for name, (payload, generation) in world.bucket(tag).store.items():
            objects[f"{tag}:{name}"] = f"{bytes_tag(payload)}@{generation}"
    return {"docs": docs, "objects": objects}


def _compact(data):
    out = {}
    for key, value in sorted(data.items()):
        text = canonical(value)
        out[key] = json.loads(text) if len(text) <= 90 else "#" + digest(value)
    return out


def state_diff(before, after):
    diff = {}
    added = {p: _compact(after["docs"][p]) for p in sorted(set(after["docs"]) - set(before["docs"]))}
    removed = sorted(set(before["docs"]) - set(after["docs"]))
    changed = {p: _compact(after["docs"][p]) for p in sorted(set(before["docs"]) & set(after["docs"]))
               if canonical(before["docs"][p]) != canonical(after["docs"][p])}
    obj_added = {n: after["objects"][n] for n in sorted(set(after["objects"]) - set(before["objects"]))}
    obj_removed = sorted(set(before["objects"]) - set(after["objects"]))
    obj_changed = {n: after["objects"][n] for n in sorted(set(before["objects"]) & set(after["objects"]))
                   if before["objects"][n] != after["objects"][n]}
    for key, value in (("docs_added", added), ("docs_removed", removed), ("docs_changed", changed),
                       ("objects_added", obj_added), ("objects_removed", obj_removed),
                       ("objects_changed", obj_changed)):
        if value:
            diff[key] = value
    return diff


def _error(error):
    cause = error.__cause__
    out = {"type": type(error).__name__, "message": str(error)}
    if isinstance(error, IdentityError):
        out.update({"status": error.status, "code": error.code})
    if cause is not None:
        out["cause"] = type(cause).__name__
        if isinstance(cause, IdentityError):
            out["cause_code"] = cause.code
    return out


def _summary(world):
    lock = world.db.data.get("backupRestoreLocks/t1")
    operation = world.db.data.get(world.info["operation_path"])
    out = {"lock_left": lock is not None}
    if operation is not None:
        out["operation"] = {key: operation.get(key) for key in ("status", "rollback_verified", "error_code")}
    return out


def run_case(args):
    """Run one case on a fresh copy of its world; returns (calls, kinds, outcome)."""
    world = copy.deepcopy(build_world(args["world"]))
    for mutation in args.get("setup", []):
        apply_mutation(world, mutation)
    identity = F.FakeIdentity(world.db)
    service = BackupService(identity)
    if "settings" in args:
        service.settings = types.SimpleNamespace(**args["settings"])
    service._backup_bucket = lambda: world.backup
    service._media_bucket = lambda: world.media
    tokens = iter(range(1, 1000))
    fake_secrets = types.SimpleNamespace(token_hex=lambda n: f"{next(tokens):0{2 * n}x}")
    payload = _resolve(world, args["payload"])
    with mock.patch.object(R, "_now", lambda: RESTORE_NOW), mock.patch.object(R, "secrets", fake_secrets):
        if isinstance(payload, dict) and payload.get("plan_sha256") == "$fresh":
            preview = service.restore_preview(ACTOR, {"run_id": payload["run_id"], "verify_hashes": True})
            payload = {**payload, "plan_sha256": preview["restore_plan"]["plan_sha256"]}
        before = store_state(world)
        rec = Recorder(world, args.get("inject", []), args.get("hooks", []))
        service.db = RecDB(rec, world.db)
        backup_bucket, media_bucket = RecBucket(rec, "B", world.backup), RecBucket(rec, "M", world.media)

        def pick_backup():
            rec.note("bucket backup")
            return backup_bucket

        def pick_media():
            rec.note("bucket media")
            return media_bucket

        service._backup_bucket = pick_backup
        service._media_bucket = pick_media
        outcome = {}
        try:
            outcome["result"] = json.loads(canonical(service.restore_missing(args["actor"], payload)))
        except Exception as error:  # noqa: BLE001 - every escaping error is part of the record
            outcome["error"] = _error(error)
    outcome["summary"] = _summary(world)
    outcome["state"] = state_diff(before, store_state(world))
    for hook in rec.hooks:
        if hook["seen"] < hook["n"]:
            outcome.setdefault("unfired_hooks", []).append(hook["at"])
    return rec.calls, rec.kinds, json.loads(shorten(world, canonical(outcome)))


# ---------------------------------------------------------------- cases
def _payload(run="$run_id", confirm="$run_id", plan="$plan", operation=OPERATION_ID):
    return {"run_id": run, "confirm_run_id": confirm, "plan_sha256": plan, "operation_id": operation}


# Index of the final operation update inside ``try`` in the restore_all_missing call list
# (the fixture's sweep "rollback" checks that this call is that update).
FINAL_UPDATE_K = 1382
PROD_OPEN = {"mode": "production", "service_state": "open"}
PROD_MAINT = {"mode": "production", "service_state": "maintenance"}


def CASES():
    """Plain cases (name, args). Sweeps are listed by SWEEPS()."""
    lock = ["put_doc", "backupRestoreLocks/t1", {"owner_id": "t1", "operation_id": "f" * 32, "status": "running"}]
    old_op = ["put_doc", "$op", {"owner_id": "t1", "operation_id": OPERATION_ID, "status": "complete"}]
    cases = [
        ("student_and_every_other_check_fails", {"world": "main", "actor": {"id": "s1", "role": "student"},
                                                 "settings": PROD_OPEN,
                                                 "payload": _payload(confirm="x", plan="bad", operation="bad")}),
        ("inactive_teacher", {"world": "main", "actor": {"id": "t2", "role": "teacher"}, "payload": _payload()}),
        ("confirm_mismatch_with_bad_plan_and_open_service", {
            "world": "main", "actor": ACTOR, "settings": PROD_OPEN,
            "payload": _payload(confirm="0" * 32, plan="bad", operation="bad")}),
        ("payload_not_a_dict", {"world": "main", "actor": ACTOR, "payload": None}),
        ("plan_not_hex_with_open_service", {"world": "main", "actor": ACTOR, "settings": PROD_OPEN,
                                            "payload": _payload(plan="Z" * 64)}),
        ("plan_not_a_string", {"world": "main", "actor": ACTOR, "payload": _payload(plan=7)}),
        ("operation_id_invalid_with_open_service", {"world": "main", "actor": ACTOR, "settings": PROD_OPEN,
                                                    "payload": _payload(operation="A" * 32)}),
        ("operation_id_not_a_string", {"world": "main", "actor": ACTOR, "payload": _payload(operation=None)}),
        ("production_service_open", {"world": "main", "actor": ACTOR, "settings": PROD_OPEN,
                                     "payload": _payload()}),
        ("production_no_service_state", {"world": "main", "actor": ACTOR, "settings": {"mode": "production"},
                                         "payload": _payload()}),
        ("run_id_malformed", {"world": "main", "actor": ACTOR, "payload": _payload(run="nope", confirm="nope")}),
        ("run_not_found", {"world": "main", "actor": ACTOR, "payload": _payload(run="0" * 32, confirm="0" * 32)}),
        ("fragment_tampered_and_over_limit", {
            "world": "limit", "actor": ACTOR, "payload": _payload(plan="0" * 64),
            "setup": [["swap_bytes", "B", "$obj:fragment/problems/8", "{}"]]}),
        ("fragment_tampered", {"world": "main", "actor": ACTOR, "payload": _payload(),
                               "setup": [["swap_bytes", "B", "$obj:fragment/problems/8", "{}"]]}),
        ("over_document_limit", {"world": "limit", "actor": ACTOR, "payload": _payload(plan="0" * 64)}),
        ("boundary_invalid_with_stale_plan", {"world": "main", "actor": ACTOR, "payload": _payload(plan="0" * 64),
                                              "setup": [["scope_append", "owned_classes", "c9"]]}),
        ("plan_stale", {"world": "main", "actor": ACTOR, "payload": _payload(plan="0" * 64)}),
        ("conflict_with_old_plan_is_stale", {"world": "main", "actor": ACTOR, "payload": _payload(),
                                             "setup": [["put_doc", "problems/p1", {"author_id": "t1",
                                                                                   "title": "새 현재 문항"}]]}),
        ("conflict_blocked", {"world": "main", "actor": ACTOR, "payload": _payload(plan="$fresh"),
                              "setup": [["put_doc", "problems/p1", {"author_id": "t1", "title": "새 현재 문항"}]]}),
        ("nothing_missing", {"world": "nothing", "actor": ACTOR, "payload": _payload()}),
        ("lock_already_held", {"world": "main", "actor": ACTOR, "payload": _payload(), "setup": [lock]}),
        ("operation_replay", {"world": "main", "actor": ACTOR, "payload": _payload(), "setup": [old_op]}),
        ("restore_all_missing", {"world": "main", "actor": ACTOR, "payload": _payload()}),
        ("restore_all_missing_production_maintenance", {"world": "main", "actor": ACTOR, "settings": PROD_MAINT,
                                                        "payload": _payload()}),
        ("plan_changes_after_lock", {
            "world": "main", "actor": ACTOR, "payload": _payload(),
            "hooks": [{"at": "create backupRestoreOperations/", "n": 1, "do": ["del_doc", "assignments/a1"]}]}),
        ("attachment_appears_with_other_bytes", {
            "world": "main", "actor": ACTOR, "payload": _payload(),
            "hooks": [{"at": "exists M:attachments/att2", "n": 3, "do": ["put_obj", "M", "attachments/att2", "다른"]}]}),
        ("attachment_appears_with_same_bytes", {
            "world": "main", "actor": ACTOR, "payload": _payload(),
            "hooks": [{"at": "exists M:attachments/att1", "n": 3,
                       "do": ["put_obj", "M", "attachments/att1", "attach-bytes"]}]}),
        ("backup_attachment_changes_after_plan", {
            "world": "main", "actor": ACTOR, "payload": _payload(),
            "hooks": [{"at": "exists M:attachments/att2", "n": 3,
                       "do": ["swap_bytes", "B", "$obj:attachments/att2", "바뀐 백업"]}]}),
        ("restored_attachment_reads_back_wrong", {
            "world": "main", "actor": ACTOR, "payload": _payload(),
            "hooks": [{"at": "download M:attachments/att2", "n": 1,
                       "do": ["swap_bytes", "M", "attachments/att2", "깨진 내용"]}]}),
        ("document_appears_with_other_content", {
            "world": "main", "actor": ACTOR, "payload": _payload(),
            "hooks": [{"at": "get problems/p1", "n": 3, "do": ["put_doc", "problems/p1", {"title": "동시 작성"}]}]}),
        ("document_appears_with_same_content", {
            "world": "main", "actor": ACTOR, "payload": _payload(),
            "hooks": [{"at": "get answers/ans1", "n": 3,
                       "do": ["put_doc", "answers/ans1", {"assignment_id": "a1", "student_id": "s1",
                                                          "updated_at": F.NOW}]}]}),
        ("restored_document_reads_back_wrong", {
            "world": "main", "actor": ACTOR, "payload": _payload(),
            "hooks": [{"at": "get problems/p1", "n": 4, "do": ["update_doc", "problems/p1", {"title": "변형"}]}]}),
        ("final_update_fails_and_everything_is_rolled_back", {
            "world": "main", "actor": ACTOR, "payload": _payload(), "inject": [{"k": FINAL_UPDATE_K, "mode": "raise"}]}),
        ("rollback_finds_attachment_already_gone", {
            "world": "main", "actor": ACTOR, "payload": _payload(), "inject": [{"k": FINAL_UPDATE_K, "mode": "raise"}],
            "hooks": [{"at": "exists M:attachments/att2", "n": 4, "do": ["del_obj", "M", "attachments/att2"]}]}),
        ("rollback_finds_state_body_already_gone", {
            "world": "main", "actor": ACTOR, "payload": _payload(), "inject": [{"k": FINAL_UPDATE_K, "mode": "raise"}],
            "hooks": [{"at": "exists M:server-game-states/inst4/", "n": 1,
                       "do": ["del_obj", "M", "server-game-states/inst4/c1/00000000000000000000000000000002.json"]}]}),
        ("game_state_body_fails_verification_partial", {
            "world": "main", "actor": ACTOR, "payload": _payload(),
            "hooks": [{"at": "exists B:$obj:serverGameStates/inst4__c1", "n": 2,
                       "do": ["swap_bytes", "B", "$obj:serverGameStates/inst4__c1", "{\"tampered\":true}!"]}]}),
    ]
    out = []
    for name, args in cases:
        hooks = args.get("hooks")
        if hooks:
            args = dict(args, hooks=[dict(hook, at=_expand_at(args["world"], hook["at"])) for hook in hooks])
        out.append({"name": name, "args": json.loads(canonical(args))})
    return out


def _expand_at(world_name, text):
    if "$obj:" in text:
        head, _, key = text.partition("$obj:")
        return head + build_world(world_name).info["objects"][key]
    return text


# ---------------------------------------------------------------- sweeps
READS = {"get", "stream", "exists", "reload", "download", "list"}
SWEEP_MODES = {
    # Every injectable call of a full restore: reads fail; writes fail before or after taking effect.
    "main": {"read": ["raise"], "create": ["raise", "after"], "update": ["raise", "after"],
             "delete": ["raise", "after"], "upload": ["raise", "after"], "blob.delete": ["raise", "after"],
             "set": ["raise", "after"]},
    # Every call of the rollback that follows a failed final update: the rollback itself fails.
    "rollback": {"read": ["raise"], "update": ["raise", "after"], "delete": ["raise", "after", "noop"],
                 "blob.delete": ["raise", "after", "noop"]},
    # Each create before the failed final update returns no update_time.
    "no_update_time": {"create": ["no_update_time"]},
    # Lock create, operation create (already used) and the lock release that follows it.
    "replay": {"read": ["raise"], "create": ["raise", "after"], "delete": ["raise", "after", "noop"]},
}


def SWEEPS():
    return [
        {"name": "main", "base": "restore_all_missing", "range": "all"},
        {"name": "rollback", "base": "final_update_fails_and_everything_is_rolled_back", "range": "after_inject"},
        {"name": "no_update_time", "base": "final_update_fails_and_everything_is_rolled_back",
         "range": "before_inject"},
        {"name": "replay", "base": "operation_replay", "range": "from:create backupRestoreLocks/"},
    ]


def kind_of(line):
    return line.split(" ", 1)[0]


def sweep_runs(sweep, base_args, base_calls):
    """The (k, mode) pairs a sweep replays, from the base case's recorded call lines."""
    modes = SWEEP_MODES[sweep["name"]]
    injected = [item["k"] for item in base_args.get("inject", [])]
    if sweep["range"] == "all":
        span = range(len(base_calls))
    elif sweep["range"] == "after_inject":
        span = range(max(injected) + 1, len(base_calls))
    elif sweep["range"] == "before_inject":
        span = range(0, min(injected))
    else:
        prefix = sweep["range"].split(":", 1)[1]
        start = next(i for i, line in enumerate(base_calls) if line.startswith(prefix))
        span = range(start, len(base_calls))
    runs = []
    for k in span:
        kind = kind_of(base_calls[k])
        key = "read" if kind in READS else kind
        for mode in modes.get(key, []):
            runs.append((k, mode))
    return runs


def sweep_args(base_args, k, mode):
    return dict(base_args, inject=list(base_args.get("inject", [])) + [{"k": k, "mode": mode}])


# ---------------------------------------------------------------- recording
def _write_fixture(data):
    parts = ["{", f' "note": {json.dumps(data["note"], ensure_ascii=False)},', ' "lines": [']
    parts.append(",\n".join("  " + json.dumps(line, ensure_ascii=False) for line in data["lines"]))
    parts.append(" ],")
    parts.append(' "values": [')
    parts.append(",\n".join("  " + json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                            for item in data["values"]))
    parts.append(" ],")
    parts.append(' "outcomes": [')
    parts.append(",\n".join("  " + json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                            for item in data["outcomes"]))
    parts.append(" ],")
    parts.append(' "cases": [')
    parts.append(",\n".join("  " + json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                            for item in data["cases"]))
    parts.append(" ],")
    parts.append(' "sweeps": [')
    sweeps = []
    for sweep in data["sweeps"]:
        head = {key: value for key, value in sweep.items() if key != "runs"}
        runs = ",\n".join("    " + json.dumps(run, separators=(",", ":")) for run in sweep["runs"])
        sweeps.append("  {" + json.dumps(head, ensure_ascii=False, sort_keys=True)[1:-1]
                      + ', "runs": [\n' + runs + "\n  ]}")
    parts.append(",\n".join(sweeps))
    parts.append(" ]")
    parts.append("}")
    FIXTURE.write_text("\n".join(parts) + "\n", encoding="utf-8")


def pack(ids):
    """[3, 4, 5, 9] -> [[3, 5], 9]: ascending runs of line ids become [first, last]."""
    out = []
    for value in ids:
        if out and isinstance(out[-1], list) and out[-1][1] + 1 == value:
            out[-1][1] = value
        elif out and isinstance(out[-1], int) and out[-1] + 1 == value:
            out[-1] = [out[-1], value]
        else:
            out.append(value)
    return out


def unpack(packed):
    out = []
    for item in packed:
        if isinstance(item, list):
            out.extend(range(item[0], item[1] + 1))
        else:
            out.append(item)
    return out


def intern(value, table, ids):
    """Replace long dict/list values (bottom-up) with {"$v": n} into ``table`` (same value, same n)."""
    if isinstance(value, dict):
        value = {key: intern(item, table, ids) for key, item in value.items()}
    elif isinstance(value, list):
        value = [intern(item, table, ids) for item in value]
    else:
        return value
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    if len(text) <= 120:
        return value
    if text not in ids:
        ids[text] = len(table)
        table.append(value)
    return {"$v": ids[text]}


def expand(value, table):
    if isinstance(value, dict):
        if set(value) == {"$v"}:
            return expand(table[value["$v"]], table)
        return {key: expand(item, table) for key, item in value.items()}
    if isinstance(value, list):
        return [expand(item, table) for item in value]
    return value


def fixture_outcome(fixture, index):
    return expand(fixture["outcomes"][index], fixture["values"])


def case_calls(fixture, name, cache=None):
    """The recorded call lines of a plain case (a case may reuse a prefix of an earlier one)."""
    cache = {} if cache is None else cache
    if name not in cache:
        case = next(item for item in fixture["cases"] if item["name"] == name)
        head = case_calls(fixture, case["from"], cache)[:case["prefix"]] if "from" in case else []
        cache[name] = head + [fixture["lines"][i] for i in unpack(case["rest"])]
    return cache[name]


def record():
    lines, line_ids, outcomes, outcome_ids, values, value_ids = [], {}, [], {}, [], {}

    def line_id(line):
        if line not in line_ids:
            line_ids[line] = len(lines)
            lines.append(line)
        return line_ids[line]

    def outcome_id(outcome):
        key = canonical(outcome)
        if key not in outcome_ids:
            outcome_ids[key] = len(outcomes)
            outcomes.append(intern(outcome, values, value_ids))
        return outcome_ids[key]

    cases, base = [], {}
    for case in CASES():
        calls, _kinds, outcome = run_case(case["args"])
        entry = {"name": case["name"], "args": case["args"]}
        best, best_len = None, 0
        for name, (_args, other) in base.items():
            same = 0
            while same < min(len(calls), len(other)) and calls[same] == other[same]:
                same += 1
            if same > best_len:
                best, best_len = name, same
        if best_len >= 20:
            entry.update({"from": best, "prefix": best_len})
        else:
            best_len = 0
        entry["rest"] = pack([line_id(c) for c in calls[best_len:]])
        entry["outcome"] = outcome_id(outcome)
        base[case["name"]] = (case["args"], calls)
        cases.append(entry)
    sweeps = []
    for sweep in SWEEPS():
        base_args, base_calls = base[sweep["base"]]
        runs = []
        for k, mode in sweep_runs(sweep, base_args, base_calls):
            calls, _kinds, outcome = run_case(sweep_args(base_args, k, mode))
            if calls[:k] != base_calls[:k] or calls[k] != base_calls[k].split(" -> ")[0] + " !" + mode:
                raise AssertionError((sweep["name"], k, mode))  # pragma: no cover - recording guard
            runs.append([k, mode, pack([line_id(c) for c in calls[k + 1:]]), outcome_id(outcome)])
        sweeps.append(dict(sweep, runs=runs))
    _write_fixture({"note": "Recorded from the unsplit BackupRestoreMixin.restore_missing; see "
                            "tests/golden_backup_restore_missing.py.",
                    "lines": lines, "values": values, "outcomes": outcomes, "cases": cases, "sweeps": sweeps})


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def replay_all(fixture=None):
    """Replay every case and sweep run; returns a list of (where, problem) for differences."""
    fixture = fixture or load_fixture()
    lines = fixture["lines"]
    problems = []
    base, cache = {}, {}
    for case in fixture["cases"]:
        calls, _kinds, outcome = run_case(case["args"])
        expected = case_calls(fixture, case["name"], cache)
        base[case["name"]] = (case["args"], expected)
        if calls != expected:
            problems.append((case["name"], "calls"))
        if outcome != fixture_outcome(fixture, case["outcome"]):
            problems.append((case["name"], "outcome"))
    for sweep in fixture["sweeps"]:
        base_args, base_calls = base[sweep["base"]]
        for k, mode, suffix, outcome_index in sweep["runs"]:
            calls, _kinds, outcome = run_case(sweep_args(base_args, k, mode))
            where = f"{sweep['name']}:{k}:{mode}"
            injected = base_calls[k].split(" -> ")[0] + " !" + mode
            if calls[:k] != base_calls[:k] or calls[k:] != [injected] + [lines[i] for i in unpack(suffix)]:
                problems.append((where, "calls"))
            if outcome != fixture_outcome(fixture, outcome_index):
                problems.append((where, "outcome"))
    return problems


def unreached_lines(fixture=None):
    """Line numbers of restore_missing that no case or sweep run executes (sys.settrace)."""
    fixture = fixture or load_fixture()
    code = R.BackupRestoreMixin.restore_missing.__code__
    executable = {line for _start, _end, line in code.co_lines() if line is not None and line != code.co_firstlineno}
    seen = set()

    def tracer(frame, event, arg):
        if frame.f_code is code:
            if event == "line":
                seen.add(frame.f_lineno)
            return tracer
        return None

    old = sys.gettrace()
    sys.settrace(tracer)
    try:
        replay_all(fixture)
    finally:
        sys.settrace(old)
    return sorted(executable - seen)
