from __future__ import annotations
import copy, hashlib, importlib, io, json, tempfile, unittest, zipfile
from pathlib import Path
from types import SimpleNamespace
from test_cloud_resource_pack_store import FakeBucket
from cloud.resource_pack_release import CloudResourcePackReleasePublisher, inspect_signed_resource_release
from cloud.engine_bridge import EngineBridge
from cloud.resource_pack_service import CloudResourcePackService
from packages.contracts.checker import compute_content_sha256

crypto = importlib.import_module("\uC11C\uBC84.game_crypto")
pack_rules = importlib.import_module("\uC11C\uBC84.game_resource_packs")
ROOT = Path(__file__).resolve().parents[1]

class Snap:
    def __init__(self, data): self.data, self.exists = copy.deepcopy(data), data is not None
    def to_dict(self): return copy.deepcopy(self.data)
class Doc:
    def __init__(self, db, path): self.db, self.path = db, path
    def get(self, transaction=None):
        if transaction is not None and transaction.wrote:
            raise AssertionError("Firestore transaction reads must precede writes")
        return Snap(self.db.rows.get(self.path))
    def set(self, data, merge=False):
        if merge and self.path in self.db.rows: self.db.rows[self.path].update(copy.deepcopy(data))
        else: self.db.rows[self.path] = copy.deepcopy(data)
    def create(self, data):
        if self.path in self.db.rows: raise AssertionError("immutable document already exists")
        self.set(data)
    def collection(self, name): return Collection(self.db, self.path + "/" + name)
class Collection:
    def __init__(self, db, path): self.db, self.path = db, path
    def document(self, name): return Doc(self.db, self.path + "/" + name)
class Tx:
    def __init__(self): self.ops=[]; self.wrote=False
    def create(self, ref, data): self.wrote=True; self.ops.append(("create", ref, data))
    def set(self, ref, data): self.wrote=True; self.ops.append(("set", ref, data))
    def commit(self):
        for kind, ref, data in self.ops: getattr(ref, kind)(data)
class DB:
    def __init__(self): self.rows={}
    def collection(self, name): return Collection(self, name)
    def transaction(self): return Tx()

class CloudResourcePackReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name)
        self.seed=b"r"*32; self.key_id="synthetic-resource-test-key"
        self.trusted={self.key_id:crypto.ed25519_publickey(self.seed).hex()}
        raw=b"synthetic model bytes"; out=io.BytesIO()
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as zf: zf.writestr("assets/model.glb",raw)
        (self.root/"packs").mkdir(); (self.root/"packs/models.zip").write_bytes(out.getvalue())
        files=[{"path":"assets/model.glb","bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}]
        manifest=json.loads((ROOT/"packages/contracts/examples/game-module-v2.example.json").read_text(encoding="utf-8"))
        manifest["identity"].update(publisher_id="thinkgrow",game_id="eduworld-3d",version="1.0.0",
             release_id="thinkgrow/eduworld-3d@1.0.0",signing_key_id=self.key_id)
        client=io.BytesIO()
        with zipfile.ZipFile(client,"w") as zf: zf.writestr("index.html","resource data only")
        client_bytes=client.getvalue(); (self.root/"client.zip").write_bytes(client_bytes)
        manifest["artifacts"]["client"]={"kind":"static_zip","path":"client.zip","sha256":hashlib.sha256(client_bytes).hexdigest(),"bytes":len(client_bytes)}
        manifest["modes"]["cloud"]={"availability":"supported","verification":"verified","reason":"synthetic signed image"}
        digest="sha256:"+"a"*64
        manifest["artifacts"]["cloud_server"]={"image":"us-docker.pkg.dev/synthetic/games/eduworld@"+digest,"digest":digest}
        manifest["modes"]["classroom"]={"availability":"unverified","verification":"not_run","reason":"synthetic"}
        manifest["modes"]["solo"]={"availability":"unsupported","verification":"not_run","reason":"resource only"}
        manifest["rights"]["asset_licenses"]=[]
        manifest["resource_packs"]={"format":"thinkgrow.resource-pack-manifest/1","rights_notice":"synthetic", "packs":[{
          "id":"models","version":"1.0.0","content_sha256":pack_rules.compute_resource_pack_content_sha256(files),"signing_key_id":self.key_id,
          "artifact":{"kind":"resource_pack_zip","path":"packs/models.zip","sha256":hashlib.sha256(out.getvalue()).hexdigest(),"bytes":len(out.getvalue())},
          "unpacked_bytes":len(raw),"required":True,"files":files}]}
        manifest["identity"]["content_sha256"]=compute_content_sha256(self.root)
        (self.root/"manifest.json").write_text(json.dumps(manifest),encoding="utf-8")
        crypto.create_package_signature(self.root,self.seed,self.key_id)
        self.release_id=manifest["identity"]["release_id"]; self.db=DB(); self.bucket=FakeBucket()

    def tearDown(self): self.temp.cleanup()
    def test_release_signature_validation_and_immutable_registration(self):
        _,sig,digest=inspect_signed_resource_release(self.root,trusted_keys=self.trusted)
        self.assertEqual(sig["key_id"],self.key_id)
        publisher=CloudResourcePackReleasePublisher(self.db,self.bucket,trusted_keys=self.trusted)
        result=publisher.publish(self.root,activate=True)
        self.assertTrue(result["active"]); self.assertEqual(result["package_sha256"],digest)
        active=self.db.collection("gameResourcePackReleases").document("eduworld-3d").get().to_dict()
        self.assertEqual(active["release_id"],self.release_id)
        bridge=EngineBridge(SimpleNamespace(db=self.db),None)
        self.assertEqual(bridge._active_resource_release("eduworld-3d"),
                         {"resource_release_version":"1.0.0","resource_release_id":self.release_id})
        self.assertEqual(publisher.publish(self.root,activate=True)["package_sha256"],digest)

    def test_older_release_activation_requires_explicit_rollback(self):
        publisher=CloudResourcePackReleasePublisher(self.db,self.bucket,trusted_keys=self.trusted)
        publisher.publish(self.root,activate=True)
        manifest_path=self.root/"manifest.json"
        version_one=json.loads(manifest_path.read_text(encoding="utf-8"))
        version_two=copy.deepcopy(version_one)
        version_two["identity"]["version"]="2.0.0"
        version_two["identity"]["release_id"]="thinkgrow/eduworld-3d@2.0.0"
        manifest_path.write_text(json.dumps(version_two),encoding="utf-8")
        crypto.create_package_signature(self.root,self.seed,self.key_id)
        publisher.publish(self.root,activate=True)
        manifest_path.write_text(json.dumps(version_one),encoding="utf-8")
        crypto.create_package_signature(self.root,self.seed,self.key_id)
        with self.assertRaisesRegex(ValueError,"explicit rollback"):
            publisher.publish(self.root,activate=True)
        result=publisher.publish(self.root,activate=True,allow_rollback=True)
        self.assertEqual(result["version"],"1.0.0")
        active=self.db.collection("gameResourcePackReleases").document("eduworld-3d").get().to_dict()
        self.assertEqual(active["version"],"1.0.0")

    def test_unverified_cloud_mode_cannot_be_activated(self):
        manifest=json.loads((self.root/"manifest.json").read_text(encoding="utf-8"))
        manifest["modes"]["cloud"]={"availability":"unverified","verification":"not_run","reason":"not verified"}
        (self.root/"manifest.json").write_text(json.dumps(manifest),encoding="utf-8")
        crypto.create_package_signature(self.root,self.seed,self.key_id)
        publisher=CloudResourcePackReleasePublisher(self.db,self.bucket,trusted_keys=self.trusted)
        with self.assertRaisesRegex(ValueError,"unverified Cloud mode"):
            publisher.publish(self.root,activate=True)
        self.assertEqual(self.bucket.objects,{})

    def test_revoked_release_cannot_be_reactivated(self):
        publisher=CloudResourcePackReleasePublisher(self.db,self.bucket,trusted_keys=self.trusted)
        publisher.publish(self.root,activate=True)
        root=self.db.collection("gameResourcePackReleases").document("eduworld-3d")
        version=root.collection("versions").document("1.0.0")
        version.set({**version.get().to_dict(),"status":"revoked"})
        before=root.get().to_dict()
        with self.assertRaisesRegex(ValueError,"revoked"):
            publisher.publish(self.root,activate=True)
        self.assertEqual(version.get().to_dict()["status"],"revoked")
        self.assertEqual(root.get().to_dict(),before)

    def test_unsigned_and_tampered_releases_fail_closed(self):
        (self.root/"package.sig").unlink()
        with self.assertRaises(Exception): inspect_signed_resource_release(self.root,trusted_keys=self.trusted)
        crypto.create_package_signature(self.root,self.seed,self.key_id)
        (self.root/"packs/models.zip").write_bytes(b"tampered")
        with self.assertRaises(Exception): inspect_signed_resource_release(self.root,trusted_keys=self.trusted)

    def test_asset_delivery_is_session_bound_declared_and_revocable(self):
        publisher=CloudResourcePackReleasePublisher(self.db,self.bucket,trusted_keys=self.trusted)
        publisher.publish(self.root,activate=True)
        context={"game_id":"eduworld-3d","resource_release_version":"1.0.0","resource_release_id":self.release_id}
        def authorize(payload):
            if payload["session"]!="valid-session":
                from cloud.identity import IdentityError
                raise IdentityError("unauthorized",401,"AUTH_REQUIRED")
            return context
        service=CloudResourcePackService(SimpleNamespace(db=self.db),SimpleNamespace(bucket=self.bucket),SimpleNamespace(authorize=authorize))
        info,body=service.read_authorized("valid-session","eduworld-3d","/assets/model.glb")
        self.assertEqual(body,b"synthetic model bytes"); self.assertEqual(info["bytes"],len(body))
        from cloud.identity import IdentityError
        with self.assertRaises(IdentityError): service.read_authorized("bad-session","eduworld-3d","/assets/model.glb")
        with self.assertRaises(IdentityError) as error: service.read_authorized("valid-session","eduworld-3d","/assets/missing.glb")
        self.assertEqual(error.exception.status,404)
        version=self.db.collection("gameResourcePackReleases").document("eduworld-3d").collection("versions").document("1.0.0")
        version.set({**version.get().to_dict(),"status":"revoked"})
        with self.assertRaises(IdentityError): service.read_authorized("valid-session","eduworld-3d","/assets/model.glb")

if __name__ == "__main__": unittest.main()
