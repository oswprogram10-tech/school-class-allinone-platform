from pathlib import Path
import json,struct,tempfile,unittest
from scripts.plan_eduworld_resource_packs import plan,ModuleCheckError
class ResourcePackTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(prefix='thinkgrow-resource-plan-');self.addCleanup(self.temp.cleanup)
  self.root=Path(self.temp.name);(self.root/'assets').mkdir();self.tracked=set()
 def put(self,name,raw):
  file=self.root/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(raw);self.tracked.add(name)
 def model(self,name,document=None):
  data=json.dumps(document or {'asset':{'version':'2.0'}}).encode();data+=b' '*((-len(data))%4)
  self.put(name,struct.pack('<4sIIII',b'glTF',2,20+len(data),len(data),0x4e4f534a)+data)
 def catalog(self,names):self.put('assets/asset-catalog.json',json.dumps({'fields':['path'],'assets':[[name] for name in names]}).encode())
 def test_complete_models_and_external_textures_are_bounded_and_stable(self):
  self.model('assets/a.glb',{'asset':{'version':'2.0'},'images':[{'uri':'images/texture.png'}]})
  self.model('assets/b.glb');self.model('assets/private-interior.glb');self.put('assets/images/texture.png',b'synthetic texture')
  self.catalog(['assets/a.glb','assets/b.glb'])
  first=plan(self.root,self.tracked,max_files=2,max_bytes=4096)
  self.assertEqual(first,plan(self.root,list(reversed(sorted(self.tracked))),max_files=2,max_bytes=4096))
  self.assertEqual(first['catalog_models'],2);self.assertEqual(first['included_models'],3);self.assertEqual(first['resource_files'],4)
  self.assertFalse(first['installable']);self.assertTrue(all(len(pack['files'])<=2 and pack['unpacked_bytes']<=4096 for pack in first['packs']))
  paths=[row['path'] for pack in first['packs'] for row in pack['files']]
  self.assertEqual(len(paths),len(set(paths)));self.assertIn('assets/private-interior.glb',paths)
 def test_missing_catalog_model_is_rejected(self):
  self.catalog(['assets/missing.glb'])
  with self.assertRaises(ModuleCheckError):plan(self.root,self.tracked)
 def test_external_encoded_and_escaping_dependencies_are_rejected(self):
  for uri in ['https://example.com/model.png','%2e%2e/secret.png','../../secret.png','/assets/x.png']:
   with self.subTest(uri=uri):
    self.model('assets/a.glb',{'images':[{'uri':uri}]});self.catalog(['assets/a.glb'])
    with self.assertRaises(ModuleCheckError):plan(self.root,self.tracked)
 def test_invalid_glb_and_oversized_single_file_are_rejected(self):
  self.put('assets/a.glb',b'bad header');self.catalog(['assets/a.glb'])
  with self.assertRaises(ModuleCheckError):plan(self.root,self.tracked)
  self.model('assets/a.glb')
  with self.assertRaises(ModuleCheckError):plan(self.root,self.tracked,max_bytes=1)
 def test_asset_tampering_changes_the_pack_digest(self):
  self.model('assets/a.glb');self.catalog(['assets/a.glb']);before=plan(self.root,self.tracked)
  self.model('assets/a.glb',{'asset':{'version':'2.0'},'extras':{'changed':True}})
  self.assertNotEqual(before['packs'][0]['content_sha256'],plan(self.root,self.tracked)['packs'][0]['content_sha256'])
if __name__=='__main__':unittest.main()
