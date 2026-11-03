import json
import threading
import unittest
from http.client import HTTPConnection
from types import SimpleNamespace
from cloud.offline_api_server import ThreadingHTTPServer, handler_for_offline
from cloud.identity import IdentityError

class DedicatedServerTests(unittest.TestCase):
    def setUp(self):
        self.settings=SimpleNamespace(public_origin="https://school.example",service_state="active")
        class Service:
            def ready(self):pass
            def capabilities(self):return {"protocol":1,"registration_enabled":True,"credential_keys":{"synthetic":"public"}}
            def issue_code(self,actor,payload):return {"registration_code":"synthetic", "actor":actor['role']}
        def session(cookie):
            if cookie!="synthetic":raise IdentityError("sign in",401,"AUTH_REQUIRED")
            return {"role":"student"}
        services=SimpleNamespace(identity=lambda:SimpleNamespace(session=session),guardian_portal=lambda:None,offline_devices=lambda:Service())
        self.role_requests=0
        def exchange(payload):
            self.role_requests+=1
            return {"reply":{"signed":"synthetic"}}
        services.offline_roles=lambda:SimpleNamespace(exchange=exchange)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),handler_for_offline(self.settings,services))
        self.worker=threading.Thread(target=self.server.serve_forever,daemon=True);self.worker.start()
    def tearDown(self):self.server.shutdown();self.server.server_close();self.worker.join(timeout=5)
    def request(self,path,method="GET",raw=None,headers=None):
        c=HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            c.request(method,path,raw,{"Content-Type":"application/json",**(headers or {})})
            r=c.getresponse();return r.status,r.read()
        finally:c.close()
    def test_other_platform_endpoints_are_not_exposed(self):
        for path in ("/api/essay/session","/api/essay/assignments","/api/essay/login","/api/games","/"):
            self.assertEqual(self.request(path)[0],404)
    def test_capability_health_and_cookie_authentication(self):
        status,body=self.request('/api/offline/v1/devices/capabilities');self.assertEqual(status,200);self.assertTrue(json.loads(body)['registration_enabled'])
        self.assertEqual(self.request('/health')[0],200)
        path='/api/offline/v1/devices/code';body=json.dumps({'app_id':'com.thinkgrow.offline.student'})
        self.assertEqual(self.request(path,'POST',body,{"Origin":self.settings.public_origin})[0],401)
        self.assertEqual(self.request(path,'POST',body,{"Origin":self.settings.public_origin,"Cookie":"__session=synthetic"})[0],200)
    def test_duplicate_non_object_and_oversized_requests_fail_closed(self):
        for raw in ('{"app_id":"one","app_id":"two"}','[]','{"value":NaN}',json.dumps({'value':'x'*17000})):
            self.assertEqual(self.request('/api/offline/v1/devices/code','POST',raw,{"Origin":self.settings.public_origin})[0],400)
    def test_maintenance_stops_code_issuance(self):
        self.settings.service_state='maintenance'
        self.assertEqual(self.request('/api/offline/v1/devices/code','POST','{}',{"Origin":self.settings.public_origin})[0],503)
    def test_role_route_limits_method_origin_and_size(self):
        path='/api/offline/v1/roles/exchange'
        self.assertEqual(self.request(path)[0],405)
        self.assertEqual(self.request(path,'POST','{}',{"Origin":"https://foreign.example"})[0],403)
        self.assertEqual(self.request(path,'POST','{}')[0],200)
        before=self.role_requests
        # Closing an oversized unread TCP body can reset the client on Windows.
        # Both a 400 and that transport rejection must leave the provider unused.
        try:self.assertEqual(self.request(path,'POST',json.dumps({'data':'x'*262145}))[0],400)
        except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError):pass
        self.assertEqual(self.role_requests,before)

if __name__=='__main__':unittest.main()
