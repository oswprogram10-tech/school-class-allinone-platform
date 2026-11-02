import copy,json,os,tempfile,unittest
from pathlib import Path
from scripts.sign_game_release_windows import dpapi,initialize,load,sign_release
import test_cloud_resource_pack_release as fixtures

@unittest.skipUnless(os.name=='nt','Windows DPAPI requires Windows')
class WindowsSigningTests(unittest.TestCase):
 def test_dpapi_roundtrip_and_tamper_rejection(self):
  secret=os.urandom(32);cipher=dpapi(secret)
  self.assertNotIn(secret,cipher);self.assertEqual(dpapi(cipher,decrypt=True),secret)
  with self.assertRaises(OSError):dpapi(cipher[:-8]+b'broken!!',decrypt=True)
 def test_key_container_is_immutable_and_checks_public_identity(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'key.json';meta=initialize(path,'test-key');doc,seed=load(path)
   original=path.read_bytes()
   with self.assertRaises(FileExistsError):initialize(path,'other-key')
   self.assertEqual(path.read_bytes(),original)
   doc['public_key']='00'*32;path.write_text(json.dumps(doc),encoding='utf-8')
   with self.assertRaises(ValueError):load(path)
 def test_signature_requires_trust_and_preserves_existing_signature(self):
  fixture=fixtures.CloudResourcePackReleaseTests();fixture.setUp()
  try:
   with tempfile.TemporaryDirectory() as tmp:
    key=Path(tmp)/'key.json';meta=initialize(key,'windows-test-key')
    root=fixture.root;(root/'package.sig').unlink()
    manifest=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    manifest['identity']['signing_key_id']=meta['key_id']
    for pack in manifest['resource_packs']['packs']:pack['signing_key_id']=meta['key_id']
    (root/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
    with self.assertRaises(ValueError):sign_release(key,root,trusted_keys={})
    result=sign_release(key,root,trusted_keys={meta['key_id']:meta['public_key']})
    self.assertTrue(result['signed'])
    with self.assertRaises(FileExistsError):sign_release(key,root,trusted_keys={meta['key_id']:meta['public_key']})
  finally:fixture.tearDown()
