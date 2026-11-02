"""Online, class-session-bound reads for signed resource-pack releases."""
import hashlib
import json
import mimetypes
import threading

from google.api_core.exceptions import PreconditionFailed
from importlib import import_module
_resource_pack_rules = import_module("\uC11C\uBC84.game_resource_packs")
ResourcePackError = _resource_pack_rules.ResourcePackError
validate_resource_pack_decl = _resource_pack_rules.validate_resource_pack_decl
from .identity import IdentityError
from .resource_pack_store import CloudResourcePackStore

MAX_INDEX_BYTES = 8 * 1024 * 1024


class CloudResourcePackService:
    """Resolve immutable pack versions and expose only declared game assets."""

    def __init__(self, identity, games, engines, bucket=None):
        self.identity = identity
        self.db = identity.db
        self.games = games
        self.engines = engines
        self.bucket = bucket if bucket is not None else getattr(games, "bucket", None)
        self.store = CloudResourcePackStore(self.bucket) if self.bucket is not None else None
        self._index_lock = threading.RLock()
        self._index_cache = {}
        self._read_slots = threading.BoundedSemaphore(4)

    @staticmethod
    def _unavailable(message="온라인 게임 자원 릴리스가 아직 등록되지 않았습니다."):
        return IdentityError(message, 503, "RESOURCE_PACK_RELEASE_UNAVAILABLE")

    @staticmethod
    def _not_found():
        return IdentityError("게임 릴리스에 포함되지 않은 자원입니다.", 404, "RESOURCE_ASSET_NOT_FOUND")

    def _load_release(self, context):
        game_id = context.get("game_id")
        version = context.get("resource_release_version")
        expected_release_id = context.get("resource_release_id")
        if game_id != "eduworld-3d" or not isinstance(version, str) or not version:
            raise self._not_found()
        ref = (self.db.collection("gameResourcePackReleases").document(game_id)
               .collection("versions").document(version))
        snap = ref.get()
        if not snap.exists:
            raise self._unavailable()
        record = snap.to_dict() or {}
        if (record.get("status") != "published" or record.get("release_id") != expected_release_id
                or record.get("game_id") != game_id or record.get("version") != version
                or record.get("signature_status") != "verified"
                or not isinstance(record.get("signing_key_id"), str)):
            raise self._unavailable("게임 실행에 고정된 자원 릴리스를 확인할 수 없습니다.")
        cache_key = (game_id, version, record.get("index_generation"), record.get("index_sha256"))
        with self._index_lock:
            cached = self._index_cache.get(cache_key)
            if cached is not None:
                return record, cached
            if self.bucket is None:
                raise self._unavailable("온라인 자원 저장소가 구성되지 않았습니다.")
            try:
                blob = self.bucket.blob(record["index_object"], generation=int(record["index_generation"]))
                blob.reload(if_generation_match=int(record["index_generation"]))
                size = int(blob.size or 0)
                if size < 2 or size > MAX_INDEX_BYTES:
                    raise ResourcePackError("Release index size is invalid")
                raw = blob.download_as_bytes(if_generation_match=int(record["index_generation"]), raw_download=True)
                if len(raw) != size or hashlib.sha256(raw).hexdigest() != record["index_sha256"]:
                    raise ResourcePackError("Release index digest does not match")
                index = json.loads(raw.decode("utf-8"))
                self._validate_index(index, record)
            except (KeyError, TypeError, ValueError, UnicodeError, PreconditionFailed) as exc:
                raise self._unavailable("온라인 자원 릴리스 검증에 실패했습니다.") from exc
            self._index_cache[cache_key] = index
            return record, index

    @staticmethod
    def _validate_index(index, record):
        if (not isinstance(index, dict) or index.get("format") != "thinkgrow.resource-pack-index/1"
                or index.get("game_id") != record.get("game_id")
                or index.get("release_id") != record.get("release_id")
                or index.get("version") != record.get("version")
                or index.get("package_sha256") != record.get("package_sha256")
                or index.get("signature_status") != "verified"
                or index.get("signature_key_id") != record.get("signing_key_id")):
            raise ResourcePackError("Release index identity or signature metadata is invalid")
        resource_packs = index.get("resource_packs")
        if (not isinstance(resource_packs, dict)
                or resource_packs.get("format") != "thinkgrow.resource-pack-manifest/1"
                or not isinstance(resource_packs.get("packs"), list)
                or not resource_packs["packs"]):
            raise ResourcePackError("Release index has no resource-pack declarations")
        pack_ids, paths = set(), set()
        for pack in resource_packs["packs"]:
            validate_resource_pack_decl(pack)
            if pack["id"] in pack_ids or type(pack.get("storage_generation")) is not int or pack["storage_generation"] < 1:
                raise ResourcePackError("Release index has duplicate or unpinned pack metadata")
            pack_ids.add(pack["id"])
            for item in pack["files"]:
                if item["path"] in paths:
                    raise ResourcePackError("Release index has duplicate asset paths")
                paths.add(item["path"])

    def _asset_entry(self, context, path):
        _record, index = self._load_release(context)
        if not isinstance(path, str) or not path.startswith("/assets/"):
            raise self._not_found()
        rel_path = path.lstrip("/")
        for pack in index["resource_packs"]["packs"]:
            row = next((entry for entry in pack["files"] if entry["path"] == rel_path), None)
            if row is not None:
                return pack, row
        raise self._not_found()

    def asset_info(self, session, game_id, path):
        context = self.engines.authorize({"session": session, "game_id": game_id})
        pack, row = self._asset_entry(context, path)
        mime = mimetypes.guess_type(row["path"])[0] or "application/octet-stream"
        return {
            "pack": pack,
            "generation": pack["storage_generation"],
            "path": row["path"],
            "bytes": row["bytes"],
            "sha256": row["sha256"],
            "content_type": mime,
            "cache_control": "private, max-age=300",
            "etag": '"' + row["sha256"] + '"',
        }

    def read_authorized(self, session, game_id, path, *, head=False):
        info = self.asset_info(session, game_id, path)
        if head:
            return info, b""
        if self.store is None:
            raise self._unavailable("온라인 자원 저장소가 구성되지 않았습니다.")
        if not self._read_slots.acquire(timeout=10):
            raise IdentityError("온라인 게임 자료 요청이 많습니다. 잠시 후 다시 시도해 주세요.",
                                503, "RESOURCE_ASSET_BUSY")
        try:
            try:
                content = self.store.read_asset(info["pack"], info["generation"], info["path"])
            except (ResourcePackError, PreconditionFailed, OSError, ValueError) as exc:
                raise self._unavailable("온라인 게임 자료의 무결성을 확인할 수 없습니다.") from exc
        finally:
            self._read_slots.release()
        if len(content) != info["bytes"] or hashlib.sha256(content).hexdigest() != info["sha256"]:
            raise self._unavailable("온라인 게임 자료의 해시 검증에 실패했습니다.")
        return info, content
