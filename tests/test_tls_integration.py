"""CI-only real, certificate-verified HTTPS + WSS + SSE on synthetic data.

Uses owned processes; never touches the user's existing servers or trust store.
"""
import base64
import http.client
import json
import os
import shutil
import signal
import ssl
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get('RUN_CLASSROOM_TLS_INTEGRATION')=='1','실제 포트 TLS 시험은 격리된 CI에서 실행')
class TLSIntegrationTests(unittest.TestCase):
    def test_verified_https_game_wss_and_sse_with_secure_cookies(self):
        tempRoot=ROOT/'tests'/'tmp';tempRoot.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=tempRoot) as directory:
            temp=Path(directory).resolve()
            self.assertTrue(temp.is_relative_to(tempRoot.resolve()))
            key,cert=temp/'test.key',temp/'test.pem'
            openssl = shutil.which('openssl')
            if not openssl and os.name == 'nt':
                # Git for Windows ships both MSYS and native MinGW builds; the MSYS
                # executable may be blocked in restricted Windows environments.
                for candidate in (Path(os.environ.get('ProgramFiles', 'C:/Program Files'))/'Git/mingw64/bin/openssl.exe', Path('C:/Program Files/OpenSSL-Win64/bin/openssl.exe'), Path(os.environ.get('ProgramFiles', 'C:/Program Files'))/'Git/usr/bin/openssl.exe'):
                    if candidate.is_file():
                        openssl = str(candidate)
                        break
            if not openssl:
                self.skipTest('격리 TLS 통합 시험에 필요한 OpenSSL 실행 파일이 없습니다.')
            subprocess.run([openssl,'req','-x509','-newkey','rsa:2048','-nodes','-sha256','-days','1','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost,IP:127.0.0.1','-keyout',str(key),'-out',str(cert)],check=True,capture_output=True)
            env={**os.environ,'CLASSROOM_TLS_CERT':str(cert),'CLASSROOM_TLS_KEY':str(key),'CLASSROOM_TLS_CA':str(cert),'CLASSROOM_PUBLIC_HOST':'127.0.0.1','ESSAY_DB_PATH':str(temp/'synthetic.sqlite3'),'VOTE_DB_PATH':str(temp/'vote.sqlite3'),'ESSAY_AI_ENABLED':'0','CLASSROOM_NO_BROWSER':'1'}
            env.pop('OPENAI_API_KEY',None)
            context=ssl.create_default_context(cafile=str(cert))
            process=subprocess.Popen(['python','-B','launch.py'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            def request(port,path='/',method='GET',body=None,headers=None):
                conn=http.client.HTTPSConnection('localhost',port,context=context,timeout=5)
                data=json.dumps(body).encode() if body is not None else None
                conn.request(method,path,body=data,headers={'Content-Type':'application/json',**(headers or {})})
                response=conn.getresponse();status=response.status;hdr=dict(response.getheaders())
                raw=b'' if status==101 or hdr.get('Content-Type','').startswith('text/event-stream') else response.read()
                response.close();conn.close();return status,hdr,raw
            try:
                for _ in range(100):
                    if process.poll() is not None:self.fail('합성 HTTPS 서버가 조기에 종료되었습니다.')
                    try:
                        if request(8000,'/api/status')[0]==200:break
                    except (OSError,http.client.HTTPException):pass
                    time.sleep(.1)
                else:self.fail('HTTPS 시작 시간 초과')
                status,headers,_=request(8000,'/'+__import__('urllib.parse',fromlist=['quote']).quote('교사용_프로그램')+'/')
                self.assertEqual(status,200);self.assertIn('Secure',headers['Set-Cookie'])
                body=json.loads(request(8000,'/api/status')[2]);self.assertTrue(body['student_direct_url'].startswith('https://'))
                self.assertEqual(request(8000,'/api/essay/register','POST',{'login':'tls-test','name':'합성 교사','password':'synthetic-password-123'})[0],201)
                _,headers,_=request(8000,'/api/essay/login','POST',{'login':'tls-test','password':'synthetic-password-123'})
                self.assertIn('Secure',headers['Set-Cookie'])
                for port,path in [(8080,'/teacher/'),(3000,'/teacher.html'),(5000,'/dashboard')]:
                    status,hdr,_=request(port,path);self.assertEqual(status,200);self.assertIn('Secure',hdr['Set-Cookie'])
                _,hdr,_=request(3000,'/teacher.html');cookie=hdr['Set-Cookie'].split(';')[0]
                status,_,raw=request(3000,'/api/room/create','POST',{'title':'합성 TLS 수업'},{'Cookie':cookie,'Origin':'https://localhost:3000'})
                self.assertEqual(status,200);pin=json.loads(raw)['pin']
                status,hdr,_=request(3000,'/api/stream?pin='+pin+'&role=student',headers={'Origin':'https://localhost:8000'})
                self.assertEqual(status,200);self.assertTrue(hdr['Content-Type'].startswith('text/event-stream'))
                status,_,_=request(5000,'/',headers={'Connection':'Upgrade','Upgrade':'websocket','Sec-WebSocket-Key':base64.b64encode(b'synthetic-key-12').decode(),'Sec-WebSocket-Version':'13','Origin':'https://localhost:8000'})
                self.assertEqual(status,101)
                self.assertEqual(request(3000,'/api/room/create','POST',{'title':'차단'},{'Cookie':cookie,'Origin':'http://localhost:3000'})[0],403)
                # Same external port: verify trusted certificate on both relay legs.
                _,hdr,_=request(8000,'/'+__import__('urllib.parse',fromlist=['quote']).quote('교사용_프로그램')+'/')
                main_cookie=hdr['Set-Cookie'].split(';')[0]
                self.assertEqual(request(8000,'/play/alley8/teacher/',headers={'Cookie':main_cookie})[0],200)
                status,_,_=request(8000,'/play/pico/',headers={'Cookie':main_cookie,'Connection':'Upgrade','Upgrade':'websocket','Sec-WebSocket-Key':base64.b64encode(b'synthetic-key-12').decode(),'Sec-WebSocket-Version':'13','Origin':'https://localhost:8000'})
                self.assertEqual(status,101)
                status,hdr,_=request(8000,'/play/donut/api/stream?pin='+pin+'&role=student',headers={'Origin':'https://localhost:8000'})
                self.assertEqual(status,200);self.assertTrue(hdr['Content-Type'].startswith('text/event-stream'))
                _,hdr,_=request(8000,'/api/essay/login','POST',{'login':'tls-test','password':'synthetic-password-123'})
                account_cookie=hdr['Set-Cookie'].split(';')[0]
                _,_,raw=request(8000,'/api/essay/class','POST',{'name':'합성 TLS 학급'},{'Cookie':account_cookie})
                class_id=json.loads(raw)['id']
                self.assertEqual(request(8000,'/api/games/pico/stop','POST',{}, {'Cookie':account_cookie})[0],200)
                self.assertEqual(request(8000,'/api/games/pico/start','POST',{'class_id':class_id}, {'Cookie':account_cookie})[0],200)
                self.assertEqual(request(5000,'/student.html')[0],403)
                self.assertEqual(request(8000,'/play/pico/dashboard',headers={'Cookie':account_cookie})[0],200)
                self.assertEqual(request(8000,'/play/pico/dashboard',headers={'Cookie':main_cookie})[0],403)
            finally:
                if process.poll() is None:
                    if os.name=='nt':process.terminate()  # This test's owned child only; Job/pipe cleans game children.
                    else:process.send_signal(signal.SIGINT)
                try:process.wait(timeout=12)
                except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)


if __name__=='__main__':unittest.main()
