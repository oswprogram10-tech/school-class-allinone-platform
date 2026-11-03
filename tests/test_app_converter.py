import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from cloud.app_converter import AppConverter, analyze, unpack, package, public_url, fetch, copy_site
from cloud.class_materials import ClassMaterialsService, check_code_signature
from cloud.identity import IdentityError
from cloud.installer_security import verify_installer
from cloud.offline_roles import valid_online_origin
from test_class_materials import MockFirestoreDB, MockFirestoreRef, make_test_signed_pe, make_test_signed_apk, make_test_signed_msi


def archive(files):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():z.writestr(name,data)
    return out.getvalue()


class ConverterTests(unittest.TestCase):
    def setUp(self):
        self.materials=ClassMaterialsService(MockFirestoreDB())
        self.converter=AppConverter(self.materials)
        self.owner={'id':'owner','role':'teacher'}
        self.reviewer={'id':'reviewer','role':'teacher'}
    def create(self,files):
        return self.converter.create(self.owner,{'kind':'zip','title':'수업 앱','rights_confirmed':True,'zip_base64':base64.b64encode(archive(files)).decode()})
    def test_static_conversion_preview_and_independent_approval(self):
        job=self.create({'index.html':b'<script src="app.js"></script>','app.js':b'document.body.textContent="hello"'})
        job=self.converter.convert(job)
        self.assertEqual(job['status'],'ready')
        self.assertEqual(job['manifest']['files']['app.js'],hashlib.sha256(b'document.body.textContent="hello"').hexdigest())
        with self.assertRaises(IdentityError):self.converter.approve(self.owner,job['id'])
        with self.assertRaises(IdentityError):self.converter.approve(self.reviewer,job['id'])
        preview=self.converter.preview(self.reviewer,job['id'])
        self.assertIn('data:text/html;base64,',preview['preview_html'])
        def atomic_create(ref,data):
            if ref.get().exists:raise ValueError('exists')
            ref.set(data)
        with patch.object(MockFirestoreRef,'create',atomic_create,create=True):
            approved=self.converter.approve(self.reviewer,job['id'])
        self.assertEqual(approved['status'],'approved')
        self.assertEqual(self.materials.item(self.reviewer,approved['material_id'])['review_status'],'approved')
        self.assertEqual(self.converter.approve(self.reviewer,job['id'])['material_id'],approved['material_id'])
    def test_tampered_preview_is_rejected(self):
        job=self.converter.convert(self.create({'index.html':b'hello'}))
        self.materials.blobs['app-conversions/'+job['id']+'/result.zip']=b'tampered'
        with self.assertRaises(IdentityError):self.converter.preview(self.reviewer,job['id'])
    def test_vite_source_is_built_instead_of_shipping_source_index(self):
        mode,_=analyze({'package.json':b'{"dependencies":{"vite":"1"}}','index.html':b'<script src="/src/main.tsx"></script>'})
        self.assertEqual(mode,'node')
    def test_next_server_is_queued_for_isolated_build(self):
        job=self.create({'package.json':b'{"dependencies":{"next":"16"}}','package-lock.json':b'{}','app/page.tsx':b'export default ()=>null'})
        self.assertEqual(self.converter.convert(job)['status'],'awaiting_build')
    def test_traversal_secrets_and_duplicate_files_are_rejected(self):
        for name in ['../escape','secret/.env','node_modules/x.js']:
            with self.assertRaises(IdentityError):unpack(archive({name:b'content'}))
    def test_ssrf_rejects_private_ip_and_redirect_targets(self):
        with patch('cloud.app_converter.socket.getaddrinfo',return_value=[(0,0,0,'',('127.0.0.1',443))]):
            with self.assertRaises(IdentityError):public_url('https://public.example/app')
        for value in ['http://example.com','https://user:secret@example.com','https://example.com:8443']:
            with self.assertRaises(IdentityError):public_url(value)
    def test_static_copy_counts_queued_assets_before_fetching_more(self):
        page=b''.join(('<script src="/'+str(i)+'.js"></script>').encode() for i in range(8))
        def source(url):return (page if url.endswith('/') else b'console.log(1)'),url,'text/html' if url.endswith('/') else 'application/javascript'
        with patch('cloud.app_converter.MAX_FILES',3),patch('cloud.app_converter.fetch',side_effect=source) as download:
            with self.assertRaises(IdentityError):copy_site('https://synthetic.example/')
            self.assertEqual(download.call_count,3)
    def test_csp_injection_and_paths_are_not_origins(self):
        for value in ['https://example.com; connect-src *','https://example.com/path','https://u:p@example.com','https://example.com\r\nX: y']:
            self.assertFalse(valid_online_origin(value))
        self.assertTrue(valid_online_origin('https://example.com'))
        self.assertTrue(valid_online_origin('wss://example.com'))
    def test_daily_quota_does_not_store_rejected_sources(self):
        for _ in range(10):self.create({'index.html':b'lesson'})
        with self.assertRaises(IdentityError) as error:self.create({'index.html':b'lesson'})
        self.assertEqual(error.exception.code,'CONVERSION_DAILY_LIMIT')
        self.assertEqual(len(self.materials.blobs),10)
    def test_source_tampering_and_obvious_private_keys_are_rejected(self):
        job=self.create({'index.html':b'lesson'})
        self.materials.blobs['app-conversions/'+job['id']+'/source.zip']=archive({'index.html':b'replaced'})
        with self.assertRaises(IdentityError):self.converter.convert(job)
        with self.assertRaises(IdentityError):self.create({'index.html':('sk-proj-'+'A'*40).encode()})
    def test_bundler_absolute_assets_are_rebased_and_hashes_recomputed(self):
        raw,manifest=package({'index.html':b'<script src="/assets/app.js"></script>','assets/app.js':b'console.log("ok")'},'app')
        files=unpack(raw)
        self.assertIn(b'src="./assets/app.js"',files['index.html'])
        self.assertEqual(manifest['files']['index.html'],hashlib.sha256(files['index.html']).hexdigest())
        self.assertEqual(raw,package({'index.html':b'<script src="/assets/app.js"></script>','assets/app.js':b'console.log("ok")'},'app')[0])
    def test_custom_html_entry_and_supplied_network_contract_are_preserved(self):
        raw,manifest=package({'start.html':b'<p>App</p>','thinkgrow.app.json':b'{"entry":"start.html","network":"online","allowed_origins":["https://api.example.com"]}'},'App')
        self.assertEqual(manifest['entry'],'start.html');self.assertEqual(manifest['network'],'online')
        self.assertEqual(manifest['allowed_origins'],['https://api.example.com'])
    def test_redirect_is_revalidated_before_connecting_to_private_address(self):
        class Connection:
            def request(self,*args,**kwargs):pass
            def getresponse(self):return self
            status=302
            def getheader(self,*args):return 'https://private.example/secret'
            def close(self):pass
        def dns(host,*args,**kwargs):return [(0,0,0,'',('127.0.0.1' if host=='private.example' else '8.8.8.8',443))]
        with patch('cloud.app_converter.socket.getaddrinfo',side_effect=dns),patch('cloud.app_converter.http.client.HTTPSConnection',return_value=Connection()) as connection:
            with self.assertRaises(IdentityError):fetch('https://public.example/app')
            self.assertEqual(connection.call_count,1)


class InstallerTests(unittest.TestCase):
    def test_fake_certificate_containers_never_pass_without_verifier(self):
        fixtures=[(make_test_signed_pe(),'.exe'),(make_test_signed_apk(),'.apk'),(make_test_signed_msi(),'.msi')]
        with patch.dict(os.environ,{'THINKGROW_OSSLSIGNCODE':'','THINKGROW_APKSIGNER':''}):
            for raw,extension in fixtures:
                signature,scanner=check_code_signature(raw,extension,'os_installer')
                self.assertNotEqual(signature,'valid_signed')
                self.assertNotEqual(scanner,'clean')
    def test_verifier_failure_and_scanner_failure_cannot_be_overridden(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);tool=root/'tool';tool.write_bytes(b'fixture');ca=root/'ca.pem';ca.write_text('fixture');database=root/'db';database.mkdir();(database/'daily.cvd').write_bytes(b'fixture')
            env={'THINKGROW_OSSLSIGNCODE':str(tool),'THINKGROW_CODE_SIGNING_CA':str(ca),'THINKGROW_CLAMSCAN':str(tool),'THINKGROW_CLAMAV_DATABASE':str(database)}
            def result(code):return subprocess.CompletedProcess([],code,stdout=b'')
            with patch.dict(os.environ,env,clear=True),patch('cloud.installer_security._run',return_value=result(1)):
                self.assertEqual(verify_installer(b'tampered','.exe'),('unsigned','untrusted_signature'))
            with patch.dict(os.environ,env,clear=True),patch('cloud.installer_security._run',side_effect=[result(0),result(2)]):
                self.assertEqual(verify_installer(b'verified','.exe'),('valid_signed','scanner_unavailable'))
            with patch.dict(os.environ,env,clear=True),patch('cloud.installer_security._run',side_effect=[result(0),result(0)]):
                self.assertEqual(verify_installer(b'verified','.exe'),('valid_signed','clean'))

if __name__=='__main__':unittest.main()
