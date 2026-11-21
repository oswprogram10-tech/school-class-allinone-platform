"""Manifest, fragment, and run-plan schema for the cloud backup service.

This module is intentionally free of any Firebase/Storage connection. It only
defines the on-disk contract (canonical JSON, hashing, object paths, limits) and
validates it so that a manifest produced in one process is independently
verifiable in another.

Design notes:
- Firestore documents are copied value-for-value after a lossless encode step
  (``encode_value``). Timestamps, bytes, geo points, and references get explicit
  markers so a restore can rebuild the original Firestore value.
- Binary media is never inlined into fragments. Media is written as separate
  create-only Storage objects whose SHA-256 and size are recorded here.
- A run is only ``complete`` when every fragment and media object was written,
  read back, and matched. This module only validates shape; the service enforces
  the ordering and the read-back checks.
"""
import base64
import hashlib
import json
import re
from datetime import datetime, timezone

MANIFEST_SCHEMA = "think-grow-backup/v1"
FRAGMENT_SCHEMA = "think-grow-backup-fragment/v1"
PLAN_SCHEMA = "think-grow-backup-plan/v1"
MANIFEST_VERSION = 1

# Limits keep any single artifact inside Storage/Firestore practical sizes and
# bound the size of the Firestore run ledger (which holds the fragment index).
MAX_FRAGMENT_BYTES = 6 * 1024 * 1024
MAX_FRAGMENTS = 2000
MAX_RECORDS_PER_FRAGMENT = 500
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_MEDIA_OBJECTS = 1000
MAX_MEDIA_OBJECT_BYTES = 5 * 1024 * 1024
MAX_ENGINE_STATE_BYTES = 12 * 1024 * 1024  # also the cap of a server game state body (same 12 MiB)
# Collections whose media entry copies the exact pinned Storage object of a state document.
STATE_MEDIA_COLLECTIONS = {"engineStates": "engines/", "serverGameStates": "server-game-states/"}
MAX_MODULE_PACKAGE_BYTES = 50 * 1024 * 1024
MAX_MODULE_UNPACKED_BYTES = 200 * 1024 * 1024
MAX_MODULE_FILES = 1000
MAX_RUN_MEDIA_BYTES = 512 * 1024 * 1024
MAX_COLLECTIONS = 168  # Includes course-composition, B11 point-store, B12 seating and B13 wellbeing families while retaining a bounded restore scope; SDK content sets added gameSdkContentProgress (161 included).
MAX_PLAN_BYTES = 4 * 1024 * 1024

RUN_ID_RE = re.compile(r"^[0-9a-f]{32}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
OBJECT_PREFIX = "backups/runs/"
SAFE_COLLECTION_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,60}$")
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_\-.:]{1,200}$")

TIMESTAMP_MARK = "__tg_timestamp__"
BYTES_MARK = "__tg_bytes__"
GEOPOINT_MARK = "__tg_geopoint__"
REFERENCE_MARK = "__tg_reference__"


class ManifestError(ValueError):
    """Raised when a manifest/fragment/plan violates the on-disk contract."""

    def __init__(self, message, code="MANIFEST_INVALID"):
        super().__init__(message)
        self.code = code


def _iso(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    if isinstance(value, str):
        return value
    raise ManifestError("timestamp values must be datetime or ISO strings")


def sha256_hex(payload):
    return hashlib.sha256(payload).hexdigest()


def encode_value(value):
    """Convert a Firestore value into a JSON-safe structure with lossless markers."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, datetime):
        return {TIMESTAMP_MARK: _iso(value)}
    if isinstance(value, (bytes, bytearray)):
        return {BYTES_MARK: base64.b64encode(bytes(value)).decode("ascii")}
    if isinstance(value, dict):
        return {str(key): encode_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [encode_value(item) for item in value]
    # google.cloud.firestore.GeoPoint exposes latitude/longitude.
    if hasattr(value, "latitude") and hasattr(value, "longitude"):
        return {GEOPOINT_MARK: {"latitude": value.latitude, "longitude": value.longitude}}
    # google.cloud.firestore.DocumentReference exposes path/database.
    if hasattr(value, "path") and hasattr(value, "id"):
        return {REFERENCE_MARK: value.path}
    raise ManifestError("unsupported Firestore value type: " + type(value).__name__, "MANIFEST_UNSUPPORTED_TYPE")


def decode_value(value):
    """Inverse of :func:`encode_value` for timestamps and bytes.

    Geo points and references are returned as marker dicts; the restore path
    rebuilds them with the project client because they need live objects.
    """
    if isinstance(value, list):
        return [decode_value(item) for item in value]
    if isinstance(value, dict):
        if set(value.keys()) == {TIMESTAMP_MARK}:
            try:
                return datetime.fromisoformat(value[TIMESTAMP_MARK])
            except (TypeError, ValueError):
                raise ManifestError("invalid timestamp marker")
        if set(value.keys()) == {BYTES_MARK}:
            try:
                return base64.b64decode(value[BYTES_MARK])
            except (ValueError, TypeError):
                raise ManifestError("invalid bytes marker")
        return {key: decode_value(item) for key, item in value.items()}
    return value


def canonical_json(obj):
    """Deterministic UTF-8 JSON with sorted keys and no whitespace."""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def canonical_bytes(obj):
    return canonical_json(obj).encode("utf-8")


def encode_document(data):
    if not isinstance(data, dict):
        raise ManifestError("document payload must be a mapping")
    return {str(key): encode_value(value) for key, value in data.items()}


def plan_object_path(run_id):
    return f"{OBJECT_PREFIX}{run_id}/plan.json"


def fragment_object_path(run_id, seq):
    return f"{OBJECT_PREFIX}{run_id}/fragments/{int(seq):05d}.json"


def media_object_path(run_id, collection, media_id):
    return f"{OBJECT_PREFIX}{run_id}/media/{collection}/{media_id}"


def manifest_object_path(run_id):
    return f"{OBJECT_PREFIX}{run_id}/manifest.json"


def build_fragment(run_id, seq, kind, collection, records, created_at=None):
    if not isinstance(records, list) or len(records) > MAX_RECORDS_PER_FRAGMENT:
        raise ManifestError("fragment record count out of range", "MANIFEST_LIMIT")
    now = _iso(created_at) or _iso(datetime.now(timezone.utc))
    fragment = {
        "schema": FRAGMENT_SCHEMA,
        "run_id": run_id,
        "seq": int(seq),
        "kind": kind,
        "collection": collection,
        "count": len(records),
        "records": records,
        "created_at": now,
    }
    payload = canonical_bytes(fragment)
    if len(payload) > MAX_FRAGMENT_BYTES:
        raise ManifestError("fragment exceeds the maximum fragment size", "MANIFEST_LIMIT")
    return fragment, payload


def validate_fragment(fragment, run_id):
    if not isinstance(fragment, dict):
        raise ManifestError("fragment is not an object")
    if fragment.get("schema") != FRAGMENT_SCHEMA:
        raise ManifestError("fragment schema mismatch")
    if fragment.get("run_id") != run_id:
        raise ManifestError("fragment run id mismatch")
    if not isinstance(fragment.get("seq"), int) or fragment["seq"] < 0:
        raise ManifestError("fragment seq invalid")
    if not isinstance(fragment.get("collection"), str) or not SAFE_COLLECTION_RE.match(fragment["collection"]):
        raise ManifestError("fragment collection invalid")
    records = fragment.get("records")
    if not isinstance(records, list) or len(records) != fragment.get("count"):
        raise ManifestError("fragment count mismatch")
    if len(records) > MAX_RECORDS_PER_FRAGMENT:
        raise ManifestError("fragment has too many records")
    seen_ids = set()
    for record in records:
        if (not isinstance(record, dict) or not isinstance(record.get("id"), str)
                or not SAFE_ID_RE.fullmatch(record["id"]) or not isinstance(record.get("data"), dict)
                or record["id"] in seen_ids):
            raise ManifestError("fragment record missing id")
        seen_ids.add(record["id"])
    return True


def build_manifest(run_id, owner_id, fragments, media, scope, consistency, created_at, completed_at):
    """Assemble a manifest from the verified fragment and media index entries."""
    totals = {
        "documents": sum(int(entry["count"]) for entry in fragments),
        "fragments": len(fragments),
        "media_objects": len(media),
        "media_bytes": sum(int(entry["bytes"]) for entry in media),
        "fragment_bytes": sum(int(entry["bytes"]) for entry in fragments),
    }
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "version": MANIFEST_VERSION,
        "run_id": run_id,
        "owner_id": owner_id,
        "status": "complete",
        "created_at": _iso(created_at),
        "completed_at": _iso(completed_at),
        "consistency": consistency,
        "scope": scope,
        "fragments": [
            {
                "seq": int(entry["seq"]),
                "collection": entry["collection"],
                "kind": entry["kind"],
                "object": entry["object"],
                "bytes": int(entry["bytes"]),
                "sha256": entry["sha256"],
                "count": int(entry["count"]),
            }
            for entry in fragments
        ],
        "media": [
            {
                "id": entry["id"],
                "collection": entry.get("collection", "answerMedia"),
                "object": entry["object"],
                "bytes": int(entry["bytes"]),
                "sha256": entry["sha256"],
                "source_generation": entry.get("source_generation"),
                **({"source_object": entry["source_object"]} if "source_object" in entry else {}),
                **({"module_package": entry["module_package"]} if "module_package" in entry else {}),
            }
            for entry in media
        ],
        "totals": totals,
        "limits": {
            "max_fragment_bytes": MAX_FRAGMENT_BYTES,
            "max_records_per_fragment": MAX_RECORDS_PER_FRAGMENT,
            "max_media_object_bytes": MAX_MEDIA_OBJECT_BYTES,
            "max_engine_state_bytes": MAX_ENGINE_STATE_BYTES,
            "max_module_package_bytes": MAX_MODULE_PACKAGE_BYTES,
            "max_module_unpacked_bytes": MAX_MODULE_UNPACKED_BYTES,
            "max_module_files": MAX_MODULE_FILES,
            "max_run_media_bytes": MAX_RUN_MEDIA_BYTES,
        },
    }
    payload = canonical_bytes(manifest)
    if len(payload) > MAX_MANIFEST_BYTES:
        raise ManifestError("manifest exceeds the maximum manifest size", "MANIFEST_LIMIT")
    return manifest


def validate_manifest(manifest):
    """Validate a manifest read back from Storage. Raises ManifestError."""
    if not isinstance(manifest, dict):
        raise ManifestError("manifest is not an object")
    if manifest.get("schema") != MANIFEST_SCHEMA:
        raise ManifestError("manifest schema mismatch", "MANIFEST_SCHEMA")
    if manifest.get("version") != MANIFEST_VERSION:
        raise ManifestError("manifest version mismatch", "MANIFEST_VERSION")
    run_id = manifest.get("run_id")
    if not isinstance(run_id, str) or not RUN_ID_RE.match(run_id):
        raise ManifestError("manifest run id invalid", "MANIFEST_RUN_ID")
    if not isinstance(manifest.get("owner_id"), str) or not manifest["owner_id"]:
        raise ManifestError("manifest owner id invalid")
    if manifest.get("status") != "complete":
        raise ManifestError("manifest is not complete", "MANIFEST_INCOMPLETE")

    fragments = manifest.get("fragments")
    media = manifest.get("media")
    if not isinstance(fragments, list) or not isinstance(media, list):
        raise ManifestError("manifest fragment/media lists invalid")
    if len(fragments) > MAX_FRAGMENTS:
        raise ManifestError("manifest has too many fragments", "MANIFEST_LIMIT")
    if len(media) > MAX_MEDIA_OBJECTS:
        raise ManifestError("manifest has too many media objects", "MANIFEST_LIMIT")

    seen_seq = set()
    for entry in fragments:
        if not isinstance(entry, dict):
            raise ManifestError("fragment entry is not an object")
        seq = entry.get("seq")
        if not isinstance(seq, int) or seq < 0 or seq in seen_seq:
            raise ManifestError("fragment seq invalid or duplicated")
        seen_seq.add(seq)
        if not isinstance(entry.get("collection"), str) or not SAFE_COLLECTION_RE.match(entry["collection"]):
            raise ManifestError("fragment collection invalid")
        expected = fragment_object_path(run_id, seq)
        if entry.get("object") != expected:
            raise ManifestError("fragment object path does not match the run id")
        if not isinstance(entry.get("bytes"), int) or not (0 < entry["bytes"] <= MAX_FRAGMENT_BYTES):
            raise ManifestError("fragment byte size out of range", "MANIFEST_LIMIT")
        if not isinstance(entry.get("sha256"), str) or not SHA256_RE.match(entry["sha256"]):
            raise ManifestError("fragment hash invalid")
        if not isinstance(entry.get("count"), int) or entry["count"] < 0:
            raise ManifestError("fragment count invalid")

    total_media_bytes = 0
    seen_media = set()
    for entry in media:
        if not isinstance(entry, dict):
            raise ManifestError("media entry is not an object")
        media_id = entry.get("id")
        if not isinstance(media_id, str) or not SAFE_ID_RE.match(media_id):
            raise ManifestError("media id invalid")
        media_collection = entry.get("collection")
        if not isinstance(media_collection, str) or not SAFE_COLLECTION_RE.match(media_collection):
            raise ManifestError("media collection invalid")
        key = (media_collection, media_id)
        if key in seen_media:
            raise ManifestError("media entry duplicated")
        seen_media.add(key)
        expected = media_object_path(run_id, media_collection, media_id)
        if entry.get("object") != expected:
            raise ManifestError("media object path does not match the run id")
        limit = (MAX_MODULE_PACKAGE_BYTES
                 if media_collection in {"gameModules", "gameModuleBackups", "gameShares", "gameSubmissions", "serverGameSubmissions",
                                         "classShowcaseMedia"}
                 else MAX_ENGINE_STATE_BYTES if media_collection in STATE_MEDIA_COLLECTIONS else MAX_MEDIA_OBJECT_BYTES)
        if not isinstance(entry.get("bytes"), int) or not (0 <= entry["bytes"] <= limit):
            raise ManifestError("media byte size out of range", "MANIFEST_LIMIT")
        if not isinstance(entry.get("sha256"), str) or not SHA256_RE.match(entry["sha256"]):
            raise ManifestError("media hash invalid")
        if media_collection in STATE_MEDIA_COLLECTIONS:
            source = entry.get("source_object")
            generation = entry.get("source_generation")
            if (not isinstance(source, str) or not source.startswith(STATE_MEDIA_COLLECTIONS[media_collection])
                    or not isinstance(generation, str) or not re.fullmatch(r"[1-9][0-9]*", generation)):
                raise ManifestError("engine media source binding missing")
        if media_collection in {"gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"}:
            package = entry.get("module_package")
            if (not isinstance(package, dict) or not isinstance(package.get("module_id"), str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", package["module_id"])
                    or not isinstance(package.get("version"), str)
                    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", package["version"])
                    or type(package.get("files")) is not int or not 1 <= package["files"] <= MAX_MODULE_FILES
                    or type(package.get("unpacked_bytes")) is not int
                    or not 0 <= package["unpacked_bytes"] <= MAX_MODULE_UNPACKED_BYTES
                    or not isinstance(entry.get("source_generation"), str)
                    or not re.fullmatch(r"[1-9][0-9]*", entry["source_generation"])):
                raise ManifestError("module package metadata invalid")
            if media_collection == "gameShares":
                if package.get("share_id") != media_id:
                    raise ManifestError("shared game package identity binding invalid")
                prefix = f"game-shares/{media_id}/{entry['sha256']}/"
                if (package.get("prefix") != prefix
                        or entry.get("source_object") != prefix + "package.zip"):
                    raise ManifestError("shared game package path binding invalid")
            elif media_collection == "gameSubmissions":
                if package.get("submission_id") != media_id:
                    raise ManifestError("game submission package identity binding invalid")
                prefix = f"game-submissions/{media_id}/{entry['sha256']}/"
                if (package.get("prefix") != prefix
                        or entry.get("source_object") != prefix + "package.zip"):
                    raise ManifestError("game submission package path binding invalid")
            else:
                install_id = package.get("install_id") or package["module_id"]
                if (not isinstance(install_id, str)
                        or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", install_id)):
                    raise ManifestError("module package install id invalid")
                prefix = f"game-modules/{install_id}/versions/{package['version']}/{entry['sha256']}/"
                if (package.get("prefix") != prefix or entry.get("source_object") != prefix + "__package.zip"
                        or media_id != (install_id if media_collection == "gameModules"
                                        else install_id + "__" + package["version"])):
                    raise ManifestError("module package identity binding invalid")
        total_media_bytes += entry["bytes"]
    if total_media_bytes > MAX_RUN_MEDIA_BYTES:
        raise ManifestError("media bytes exceed the per-run limit", "MANIFEST_LIMIT")
    if sum(entry.get("module_package", {}).get("unpacked_bytes", 0) for entry in media) > MAX_RUN_MEDIA_BYTES:
        raise ManifestError("module expanded bytes exceed the per-run limit", "MANIFEST_LIMIT")
    if (sum(entry["count"] for entry in fragments if entry["collection"] == "engineStates")
            != sum(entry["collection"] == "engineStates" for entry in media)):
        raise ManifestError("engine checkpoint documents require matching object bytes")
    bodyless = (manifest.get("scope") or {}).get("bodyless_state_documents", {})
    if not isinstance(bodyless, dict) or set(bodyless) - {"serverGameStates"}:
        raise ManifestError("bodyless state declaration invalid")
    for identifiers in bodyless.values():
        if (not isinstance(identifiers, list) or not all(isinstance(item, str) and SAFE_ID_RE.fullmatch(item) for item in identifiers)
                or len(identifiers) != len(set(identifiers))):
            raise ManifestError("bodyless state identity invalid")
    if (sum(entry["count"] for entry in fragments if entry["collection"] == "serverGameStates")
            - len(bodyless.get("serverGameStates", []))
            != sum(entry["collection"] == "serverGameStates" for entry in media)):
        raise ManifestError("server game state documents require matching object bytes")
    external_modules = (manifest.get("scope") or {}).get("external_module_documents", {})
    if not isinstance(external_modules, dict) or set(external_modules) - {"gameModules", "gameModuleBackups"}:
        raise ManifestError("external runtime metadata declaration invalid")
    for identifiers in external_modules.values():
        if (not isinstance(identifiers, list) or not all(isinstance(item, str) and SAFE_ID_RE.fullmatch(item) for item in identifiers)
                or len(identifiers) != len(set(identifiers))):
            raise ManifestError("external runtime metadata identity invalid")
    for collection in ("gameModules", "gameModuleBackups", "gameShares", "gameSubmissions", "serverGameSubmissions"):
        if (sum(entry["count"] for entry in fragments if entry["collection"] == collection) - len(external_modules.get(collection, []))
                != sum(entry["collection"] == collection for entry in media)):
            raise ManifestError("owned module documents require verified package bytes")

    totals = manifest.get("totals")
    if not isinstance(totals, dict):
        raise ManifestError("manifest totals missing")
    expected_totals = {
        "documents": sum(e["count"] for e in fragments),
        "fragments": len(fragments),
        "media_objects": len(media),
        "media_bytes": total_media_bytes,
        "fragment_bytes": sum(e["bytes"] for e in fragments),
    }
    for key, expected in expected_totals.items():
        if totals.get(key) != expected:
            raise ManifestError("manifest totals are inconsistent", "MANIFEST_TOTALS")

    scope = manifest.get("scope")
    if not isinstance(scope, dict) or not isinstance(scope.get("collections"), list):
        raise ManifestError("manifest scope missing")
    if len(scope["collections"]) > MAX_COLLECTIONS:
        raise ManifestError("manifest scope has too many collections", "MANIFEST_LIMIT")
    seen_collections = set()
    counts = {}
    for entry in fragments:
        counts[entry["collection"]] = counts.get(entry["collection"], 0) + entry["count"]
    for item in scope["collections"]:
        if (not isinstance(item, dict) or not isinstance(item.get("collection"), str)
                or not SAFE_COLLECTION_RE.fullmatch(item["collection"])
                or item["collection"] in seen_collections
                or type(item.get("expected_documents")) is not int or item["expected_documents"] < 0):
            raise ManifestError("manifest collection counts invalid")
        seen_collections.add(item["collection"])
    # Legacy manifests sometimes have no scope index; service-produced indexes
    # must exactly match their fragments, including zero-document fragments.
    if scope["collections"] and {item["collection"]: item["expected_documents"] for item in scope["collections"]} != counts:
        raise ManifestError("manifest scope counts differ from fragments", "MANIFEST_TOTALS")
    if (manifest.get("consistency") or {}).get("mode") == "firestore_read_time":
        consistency = manifest["consistency"]
        try:
            epoch = datetime.fromisoformat(consistency["epoch"].replace("Z", "+00:00"))
            if epoch.tzinfo is None or consistency.get("touched"):
                raise ValueError("invalid pinned consistency")
        except (KeyError, TypeError, ValueError) as error:
            raise ManifestError("pinned manifest read time invalid") from error
    if canonical_bytes(manifest).__len__() > MAX_MANIFEST_BYTES:
        raise ManifestError("manifest exceeds the maximum manifest size", "MANIFEST_LIMIT")
    return True


def validate_plan(plan, run_id):
    if not isinstance(plan, dict) or plan.get("schema") != PLAN_SCHEMA:
        raise ManifestError("plan schema mismatch", "PLAN_INVALID")
    if plan.get("run_id") != run_id:
        raise ManifestError("plan run id mismatch", "PLAN_INVALID")
    tasks = plan.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ManifestError("plan has no tasks", "PLAN_INVALID")
    for task in tasks:
        if not isinstance(task, dict) or not isinstance(task.get("collection"), str):
            raise ManifestError("plan task invalid", "PLAN_INVALID")
        if not SAFE_COLLECTION_RE.match(task["collection"]):
            raise ManifestError("plan task collection invalid", "PLAN_INVALID")
        ids = task.get("ids")
        if not isinstance(ids, list):
            raise ManifestError("plan task ids invalid", "PLAN_INVALID")
        for item in ids:
            if not isinstance(item, str) or not SAFE_ID_RE.match(item):
                raise ManifestError("plan task id invalid", "PLAN_INVALID")
    if len(canonical_bytes(plan)) > MAX_PLAN_BYTES:
        raise ManifestError("plan exceeds the maximum plan size", "PLAN_LIMIT")
    return True
