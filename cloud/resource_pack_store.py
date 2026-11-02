"""Verified immutable resource-pack objects for the cloud game host.

Callers must obtain pack declarations from an independently authenticated release.
This module does not publish releases, grant access, or expose HTTP endpoints.
"""
import hashlib
import hmac
import io
import zipfile

from google.api_core.exceptions import PreconditionFailed
from 서버.game_resource_packs import (
    ResourcePackError, check_safe_posix_resource_path,
    inspect_resource_pack_archive, validate_resource_pack_decl,
)


class CloudResourcePackStore:
    PREFIX = "game-resource-packs/sha256/"

    def __init__(self, bucket):
        if bucket is None:
            raise ResourcePackError("Resource-pack storage is unavailable")
        self.bucket = bucket

    @staticmethod
    def _check(declaration, content):
        validate_resource_pack_decl(declaration)
        if not isinstance(content, bytes):
            raise ResourcePackError("Archive content must be bytes")
        artifact = declaration["artifact"]
        if len(content) != artifact["bytes"] or not hmac.compare_digest(
            hashlib.sha256(content).hexdigest(), artifact["sha256"].lower()
        ):
            raise ResourcePackError("Archive does not match the declared artifact")
        inspection = inspect_resource_pack_archive(content)
        if (inspection["unpacked_bytes"] != declaration["unpacked_bytes"]
                or not hmac.compare_digest(inspection["content_sha256"].lower(),
                                           declaration["content_sha256"].lower())):
            raise ResourcePackError("Archive files do not match the declared content")
        expected = {row["path"]: (row["bytes"], row["sha256"].lower()) for row in declaration["files"]}
        actual = {row["path"]: (row["bytes"], row["sha256"].lower()) for row in inspection["files"]}
        if expected != actual:
            raise ResourcePackError("Archive file list does not match the declaration")

    def put(self, declaration, content):
        self._check(declaration, content)
        digest = declaration["artifact"]["sha256"].lower()
        blob = self.bucket.blob(self.PREFIX + digest + ".zip")
        try:
            blob.upload_from_string(content, content_type="application/zip", if_generation_match=0)
        except PreconditionFailed:
            pass
        blob.reload()
        generation = int(blob.generation or 0)
        if generation < 1 or int(blob.size or 0) != len(content):
            raise ResourcePackError("Stored archive metadata is invalid")
        stored = blob.download_as_bytes(if_generation_match=generation, raw_download=True)
        self._check(declaration, stored)
        return {"sha256": digest, "bytes": len(content), "generation": generation}

    def read_asset(self, declaration, generation, path):
        """Read one declared file from an immutable, previously verified GCS generation.

        GCS generations are immutable. ``put`` verifies the complete archive before
        returning that generation, so reads can use ZIP central-directory range
        reads and verify the requested file without downloading every pack again.
        """
        validate_resource_pack_decl(declaration)
        check_safe_posix_resource_path(path)
        if type(generation) is not int or generation < 1:
            raise ResourcePackError("A fixed storage generation is required")
        expected = next((row for row in declaration["files"] if row["path"] == path), None)
        if expected is None:
            raise ResourcePackError("Asset is not declared by the release")
        digest = declaration["artifact"]["sha256"].lower()
        blob = self.bucket.blob(self.PREFIX + digest + ".zip", generation=generation)
        blob.reload(if_generation_match=generation)
        if int(blob.size or 0) != declaration["artifact"]["bytes"]:
            raise ResourcePackError("Stored archive size is invalid")

        try:
            if callable(getattr(blob, "open", None)):
                with blob.open("rb", chunk_size=256 * 1024,
                               if_generation_match=generation) as source:
                    with zipfile.ZipFile(source) as zf:
                        info = zf.getinfo(path)
                        if info.file_size != expected["bytes"]:
                            raise ResourcePackError("Stored asset size does not match the release")
                        content = zf.read(info)
            else:
                # Small fake buckets and compatibility adapters may not expose
                # ranged reads. Keep their stronger whole-archive verification.
                archive = blob.download_as_bytes(if_generation_match=generation,
                                                 raw_download=True)
                self._check(declaration, archive)
                with zipfile.ZipFile(io.BytesIO(archive)) as zf:
                    content = zf.read(path)
        except KeyError as exc:
            raise ResourcePackError("Asset is not present in the stored archive") from exc
        except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
            raise ResourcePackError("Stored resource pack cannot be read") from exc

        if len(content) != expected["bytes"] or not hmac.compare_digest(
            hashlib.sha256(content).hexdigest(), expected["sha256"].lower()
        ):
            raise ResourcePackError("Stored asset does not match the release")
        return content
