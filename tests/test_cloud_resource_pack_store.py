import hashlib
import io
import unittest
import zipfile

from google.api_core.exceptions import PreconditionFailed
from cloud.resource_pack_store import CloudResourcePackStore
from 서버.game_resource_packs import ResourcePackError, compute_resource_pack_content_sha256


class FakeBlob:
    def __init__(self, bucket, name, generation=None):
        self.bucket, self.name, self.requested_generation = bucket, name, generation
        self.generation = self.size = None
    def upload_from_string(self, data, content_type=None, if_generation_match=None):
        if self.name in self.bucket.objects:
            raise PreconditionFailed("exists")
        self.bucket.objects[self.name] = (1, data)
    def reload(self, if_generation_match=None):
        generation, data = self.bucket.objects[self.name]
        if ((self.requested_generation is not None and self.requested_generation != generation)
                or (if_generation_match is not None and if_generation_match != generation)):
            raise PreconditionFailed("changed")
        self.generation, self.size = generation, len(data)
    def download_as_bytes(self, if_generation_match=None, raw_download=False):
        self.reload(if_generation_match=if_generation_match)
        return self.bucket.objects[self.name][1]


class RangedFakeBlob(FakeBlob):
    def open(self, mode, chunk_size=None, if_generation_match=None):
        self.reload(if_generation_match=if_generation_match)
        return io.BytesIO(self.bucket.objects[self.name][1])

    def download_as_bytes(self, if_generation_match=None, raw_download=False):
        raise AssertionError("asset reads should use generation-pinned range access")


class FakeBucket:
    def __init__(self): self.objects = {}
    def blob(self, name, generation=None): return FakeBlob(self, name, generation)


class CloudPackStoreTests(unittest.TestCase):
    def setUp(self):
        self.bucket = FakeBucket()
        self.store = CloudResourcePackStore(self.bucket)
        self.asset = b"verified model bytes"
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("assets/model.glb", self.asset)
        self.archive = out.getvalue()
        files = [{"path": "assets/model.glb", "bytes": len(self.asset), "sha256": hashlib.sha256(self.asset).hexdigest()}]
        self.decl = {"id": "models", "version": "1.0.0", "signing_key_id": "test-key", "required": True,
                     "artifact": {"kind": "resource_pack_zip", "path": "packs/models.zip", "bytes": len(self.archive),
                                  "sha256": hashlib.sha256(self.archive).hexdigest()},
                     "content_sha256": compute_resource_pack_content_sha256(files),
                     "unpacked_bytes": len(self.asset), "files": files}

    def test_publish_retry_and_generation_pinned_asset(self):
        receipt = self.store.put(self.decl, self.archive)
        self.assertEqual(self.store.put(self.decl, self.archive), receipt)
        self.assertEqual(self.store.read_asset(self.decl, receipt["generation"], "assets/model.glb"), self.asset)
        with self.assertRaises(ResourcePackError): self.store.read_asset(self.decl, receipt["generation"], "../model.glb")
        with self.assertRaises(ResourcePackError): self.store.read_asset(self.decl, receipt["generation"], "assets/other.glb")

    def test_asset_read_uses_a_generation_pinned_seekable_object(self):
        receipt = self.store.put(self.decl, self.archive)
        self.bucket.blob = lambda name, generation=None: RangedFakeBlob(self.bucket, name, generation)
        self.assertEqual(self.store.read_asset(self.decl, receipt["generation"], "assets/model.glb"), self.asset)

    def test_rejects_wrong_archive_and_object_change(self):
        with self.assertRaises(ResourcePackError): self.store.put(self.decl, self.archive + b"x")
        receipt = self.store.put(self.decl, self.archive)
        name = next(iter(self.bucket.objects))
        self.bucket.objects[name] = (2, self.archive)
        with self.assertRaises(PreconditionFailed): self.store.read_asset(self.decl, receipt["generation"], "assets/model.glb")

    def test_rejects_same_size_tampering_and_conflicting_existing_object(self):
        receipt = self.store.put(self.decl, self.archive)
        name = next(iter(self.bucket.objects))
        self.bucket.objects[name] = (receipt["generation"], b"x" * len(self.archive))
        with self.assertRaises(ResourcePackError): self.store.read_asset(self.decl, receipt["generation"], "assets/model.glb")
        with self.assertRaises(ResourcePackError): self.store.put(self.decl, self.archive)


if __name__ == "__main__": unittest.main()
