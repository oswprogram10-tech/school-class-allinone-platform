"""Registration of signed G1 resource-pack releases in Cloud Storage/Firestore.

The publisher validates the full local G1 module directory, including its trusted
Ed25519 package signature and all pack bytes, before it creates immutable cloud
objects. Firestore contains only a small version pointer; large indexes stay in
Cloud Storage. Published versions and pack objects are never deleted here.
"""
import hashlib
import json
import re
from pathlib import Path

from google.api_core.exceptions import PreconditionFailed
from importlib import import_module
_resource_pack_rules = import_module("\uC11C\uBC84.game_resource_packs")
ResourcePackError = _resource_pack_rules.ResourcePackError
from .resource_pack_store import CloudResourcePackStore


class ResourcePackReleaseError(ValueError):
    pass


MAX_RELEASE_PACKS = 512
MAX_RELEASE_ARCHIVE_BYTES = 2 * 1024 * 1024 * 1024


def _canonical_json(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _version_key(value):
    match = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?", value or "")
    if not match:
        raise ResourcePackReleaseError("Release version must be valid SemVer")
    major, minor, patch, prerelease = match.groups()
    # SemVer compares prerelease identifiers numerically when both are numeric;
    # stable versions sort after prereleases of the same numeric version.
    prerelease_key = tuple((0, int(part)) if part.isdigit() else (1, part)
                           for part in prerelease.split(".")) if prerelease else ()
    return (int(major), int(minor), int(patch), 1 if prerelease is None else 0,
            prerelease_key)


def inspect_signed_resource_release(module_dir, *, trusted_keys=None, expected_game_id="eduworld-3d"):
    """Validate G1 v2 semantics, every pack archive, and its trusted package.sig."""
    root = Path(module_dir).resolve(strict=True)
    if not root.is_dir():
        raise ResourcePackReleaseError("Release path must be a directory")
    try:
        from packages.contracts.checker import validate_v2_semantics, compute_content_sha256
        crypto = import_module("\uC11C\uBC84.game_crypto")
        TRUSTED_SIGNING_KEYS = crypto.TRUSTED_SIGNING_KEYS
        compute_package_digest = crypto.compute_package_digest
        verify_package_signature = crypto.verify_package_signature
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        validate_v2_semantics(manifest, module_dir=root)
        identity = manifest["identity"]
        if identity.get("game_id") != expected_game_id:
            raise ResourcePackReleaseError("Resource release game_id does not match the requested game")
        version = identity.get("version")
        _version_key(version)
        packs = (manifest.get("resource_packs") or {}).get("packs")
        if not isinstance(packs, list) or not packs:
            raise ResourcePackReleaseError("A publishable online release must contain resource packs")
        keys = dict(TRUSTED_SIGNING_KEYS) if trusted_keys is None else dict(trusted_keys)
        key_id = identity.get("signing_key_id")
        signature = json.loads((root / "package.sig").read_text(encoding="utf-8"))
        if signature.get("key_id") != key_id or key_id not in keys:
            raise ResourcePackReleaseError("Release signature key does not match the G1 identity")
        valid, reason = verify_package_signature(root, trusted_keys=keys)
        if not valid:
            raise ResourcePackReleaseError("Trusted G1 package signature failed: " + str(reason))
        package_sha256 = compute_package_digest(root).hex()
        if compute_content_sha256(root) != identity.get("content_sha256"):
            raise ResourcePackReleaseError("G1 payload digest does not match the release identity")
        return manifest, signature, package_sha256
    except ResourcePackReleaseError:
        raise
    except Exception as exc:
        raise ResourcePackReleaseError("G1 release validation failed: " + str(exc)) from exc


class CloudResourcePackReleasePublisher:
    """Publish signed pack archives and atomically activate their immutable index."""

    COLLECTION = "gameResourcePackReleases"

    def __init__(self, db, bucket, *, trusted_keys=None):
        if db is None or bucket is None:
            raise ResourcePackReleaseError("Firestore and Cloud Storage are required")
        self.db, self.bucket = db, bucket
        self.trusted_keys = trusted_keys
        self.store = CloudResourcePackStore(bucket)

    def _put_immutable(self, name, content, content_type):
        blob = self.bucket.blob(name)
        try:
            blob.upload_from_string(content, content_type=content_type, if_generation_match=0)
        except PreconditionFailed:
            pass
        blob.reload()
        generation = int(blob.generation or 0)
        if generation < 1 or int(blob.size or 0) != len(content):
            raise ResourcePackReleaseError("Immutable release object metadata is invalid")
        stored = blob.download_as_bytes(if_generation_match=generation, raw_download=True)
        if stored != content:
            raise ResourcePackReleaseError("Immutable object already exists with different bytes")
        return generation

    def publish(self, module_dir, *, activate=False, allow_rollback=False, expected_game_id="eduworld-3d"):
        if allow_rollback and not activate:
            raise ResourcePackReleaseError("Rollback permission is meaningful only with activation")
        root = Path(module_dir).resolve(strict=True)
        manifest, signature, package_sha256 = inspect_signed_resource_release(
            root, trusted_keys=self.trusted_keys, expected_game_id=expected_game_id)
        cloud_mode = (manifest.get("modes") or {}).get("cloud") or {}
        if activate and (cloud_mode.get("availability") != "supported"
                         or cloud_mode.get("verification") != "verified"):
            raise ResourcePackReleaseError("An unverified Cloud mode cannot become the active online resource release")
        identity = manifest["identity"]
        game_id, version, release_id = identity["game_id"], identity["version"], identity["release_id"]
        resources = manifest["resource_packs"]
        if len(resources["packs"]) > MAX_RELEASE_PACKS:
            raise ResourcePackReleaseError("Release contains too many resource packs")
        total_archive_bytes = sum(pack["artifact"]["bytes"] for pack in resources["packs"])
        if total_archive_bytes > MAX_RELEASE_ARCHIVE_BYTES:
            raise ResourcePackReleaseError("Release resource-pack archives exceed the online release limit")
        published_packs = []
        for declaration in resources["packs"]:
            archive_path = (root / declaration["artifact"]["path"]).resolve(strict=True)
            if not archive_path.is_relative_to(root) or not archive_path.is_file():
                raise ResourcePackReleaseError("Pack artifact escapes the release directory")
            receipt = self.store.put(declaration, archive_path.read_bytes())
            published_packs.append({**declaration, "storage_generation": receipt["generation"]})

        index = {
            "format": "thinkgrow.resource-pack-index/1",
            "game_id": game_id,
            "version": version,
            "release_id": release_id,
            "package_sha256": package_sha256,
            "signature_status": "verified",
            "signature_key_id": signature["key_id"],
            "resource_packs": {
                "format": resources["format"],
                "rights_notice": resources.get("rights_notice", ""),
                "packs": published_packs,
            },
        }
        index_bytes = _canonical_json(index)
        if len(index_bytes) > 8 * 1024 * 1024:
            raise ResourcePackReleaseError("Release index exceeds the resource provider limit")
        index_sha256 = hashlib.sha256(index_bytes).hexdigest()
        index_object = (f"game-resource-packs/releases/{game_id}/{version}/"
                        f"{package_sha256}/index.json")
        index_generation = self._put_immutable(index_object, index_bytes, "application/json")
        version_record = {
            "status": "published", "game_id": game_id, "version": version,
            "release_id": release_id, "package_sha256": package_sha256,
            "signature_status": "verified", "signing_key_id": signature["key_id"],
            "index_object": index_object, "index_generation": index_generation,
            "index_sha256": index_sha256,
        }
        root_ref = self.db.collection(self.COLLECTION).document(game_id)
        version_ref = root_ref.collection("versions").document(version)
        tx = self.db.transaction()
        def register(transaction):
            # Firestore requires every transaction read to finish before the first write.
            existing_version = version_ref.get(transaction=transaction)
            current = root_ref.get(transaction=transaction)
            current_data = current.to_dict() if current.exists else {}
            if existing_version.exists:
                existing = existing_version.to_dict() or {}
                if existing.get("status") != "published":
                    raise ResourcePackReleaseError("A revoked resource release cannot be republished or activated")
                for key in ("release_id", "package_sha256", "index_sha256"):
                    if existing.get(key) != version_record[key]:
                        raise ResourcePackReleaseError("A published game version is immutable and cannot be replaced")
            if activate:
                current_version = current_data.get("version")
                if current_version and _version_key(version) < _version_key(current_version) and not allow_rollback:
                    raise ResourcePackReleaseError("Activating an older resource release requires explicit rollback")
                if (current_version == version and current_data.get("package_sha256")
                        not in (None, package_sha256)):
                    raise ResourcePackReleaseError("The active version is already bound to different package bytes")
            if not existing_version.exists:
                transaction.create(version_ref, version_record)
            if activate:
                transaction.set(root_ref, {
                    "status": "active", "game_id": game_id, "version": version,
                    "release_id": release_id, "package_sha256": package_sha256,
                })

        # The SDK begins and retries a real transaction inside this wrapper.
        # In-memory adapters used by local checks retain explicit commit.
        from google.cloud.firestore_v1.transaction import Transaction, transactional
        if isinstance(tx, Transaction):
            transactional(register)(tx)
        else:
            register(tx)
            tx.commit()
        return {**version_record, "active": bool(activate)}
