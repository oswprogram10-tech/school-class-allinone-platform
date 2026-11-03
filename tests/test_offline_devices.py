"""Synthetic-only device enrollment tests; no Firebase credentials or network."""
import base64
import copy
import json
import os
import threading
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cloud.identity import IdentityError
from cloud.offline_devices import OfflineDeviceService, APPS, WEEK, fingerprint
from cloud.offline_device_routes import dispatch_offline_device_route


class Snapshot:
    def __init__(self, row):
        self.exists = row is not None
        self.row = copy.deepcopy(row)
    def to_dict(self):
        return copy.deepcopy(self.row)


class Ref:
    def __init__(self, db, key): self.db, self.key = db, key
    def get(self, transaction=None): return Snapshot(self.db.rows.get(self.key))


class Collection:
    def __init__(self, db, name): self.db, self.name = db, name
    def document(self, name): return Ref(self.db, (self.name, name))


class Transaction:
    def __init__(self, db): self.db = db
    def create(self, ref, row):
        if ref.key in self.db.rows: raise RuntimeError("exists")
        self.db.rows[ref.key] = copy.deepcopy(row)
    def set(self, ref, row): self.db.rows[ref.key] = copy.deepcopy(row)
    def update(self, ref, row): self.db.rows[ref.key].update(copy.deepcopy(row))


class Database:
    def __init__(self): self.rows, self.lock = {}, threading.RLock()
    def collection(self, name): return Collection(self, name)
    def transaction(self): return Transaction(self)
    def transactional(self, function):
        def run(tx):
            with self.lock:
                before = copy.deepcopy(self.rows)
                try: return function(tx)
                except Exception:
                    self.rows = before
                    raise
        return run


class Identity:
    def __init__(self):
        self.db = Database()
        self.firestore = self.db
        self.settings = SimpleNamespace(onboarding_required=False)
        self.disabled = False
        self.db.rows[("teachers", "teacher-a")] = {"uid": "teacher-uid"}
        self.db.rows[("classes", "class-a")] = {"school_id": "school-a"}
    def _student_profile(self, subject):
        if self.disabled or subject != "student-a": raise IdentityError("inactive", 403)
        return {"id": subject, "role": "student"}, "student-uid"
    def _teacher_profile(self, uid):
        if self.disabled or uid != "teacher-uid": raise IdentityError("inactive", 403)
        return {"id": "teacher-a", "role": "teacher"}
    def _guardian_profile(self, uid):
        if self.disabled or uid != "parent-a": raise IdentityError("inactive", 403)
        return {"id": uid, "role": "guardian"}
    def _authorize_student_assignment(self, actor, assignment):
        if actor["id"] != "student-a" or assignment != "assignment-a": raise IdentityError("not assigned", 403)
        return {"class_id": "class-a", "snapshot": {"model_answer": "NEVER-SHIP"}}, {}


class OfflineDeviceTests(unittest.TestCase):
    def setUp(self):
        self.identity = Identity()
        self.key = Ed25519PrivateKey.from_private_bytes(bytes([93]) * 32)
        self.service = self.create()
        self.service.signer, self.service.key_id = self.key, "synthetic-offline-issuer"
        self.service.enabled = True
        self.actor = {"role": "student", "id": "student-a"}
    def create(self):
        with patch.dict(os.environ, {"THINKGROW_OFFLINE_CREDENTIAL_KEY": "", "THINKGROW_OFFLINE_CREDENTIAL_KEY_ID": ""}):
            return OfflineDeviceService(self.identity, lambda:self.identity, lambda:self.identity, lambda:self.identity)
    def code(self, assignments=None):
        return self.service.issue_code(self.actor, {"app_id": APPS[self.actor["role"]], "assignment_ids": assignments or []})["registration_code"]
    def request(self, code):
        return {"protocol":1, "app_id":APPS[self.actor["role"]], "registration_code":code,
                "request_id":str(uuid.uuid4()), "device_id":str(uuid.uuid4()), "device_public_key":base64.b64encode(bytes([27])*32).decode()}
    def test_prepared_key_does_not_enable_registration(self):
        self.service.enabled = False
        capability = self.service.capabilities()
        self.assertFalse(capability["registration_enabled"])
        self.assertIn("synthetic-offline-issuer", capability["credential_keys"])
        self.assertNotIn("seed", json.dumps(capability))
        with self.assertRaises(IdentityError): self.code()

    def test_missing_signer_fails_closed_without_writing(self):
        service = self.create(); before = copy.deepcopy(self.identity.db.rows)
        with self.assertRaises(IdentityError) as ctx: service.issue_code(self.actor, {"app_id": APPS["student"]})
        self.assertEqual(ctx.exception.code, "OFFLINE_NOT_CONFIGURED")
        self.assertEqual(self.identity.db.rows, before)
    def test_grant_signature_scope_and_raw_code_storage_boundary(self):
        code = self.code(["assignment-a"]); response = self.service.redeem(self.request(code)); signed = response["credential"]
        self.key.public_key().verify(base64.b64decode(signed["signature"]), b"thinkgrow.credential.v1\0" + signed["payload"].encode())
        grant = json.loads(signed["payload"])
        self.assertEqual(grant["expires_ms"] - grant["issued_ms"], WEEK)
        self.assertEqual(grant["scopes"], [{"school_id":"school-a", "class_id":"class-a", "assignment_id":"assignment-a"}])
        self.assertNotIn("NEVER-SHIP", json.dumps(response))
        self.assertNotIn(code, json.dumps(list(self.identity.db.rows.items())))
        self.assertIn(("offlineDeviceCodes", fingerprint(code)), self.identity.db.rows)
    def test_retry_is_identical_and_cannot_rebind_consumed_code(self):
        request = self.request(self.code()); result = self.service.redeem(request)
        self.assertEqual(self.service.redeem(request), result)
        for field, value in [("request_id",str(uuid.uuid4())),("device_id",str(uuid.uuid4())),("device_public_key",base64.b64encode(bytes([28])*32).decode())]:
            with self.assertRaises(IdentityError): self.service.redeem({**request,field:value})
        self.assertEqual(self.identity.db.rows[("offlineDevices",request["device_id"])]["epoch"],1)
    def test_concurrent_redemption_has_one_binding(self):
        first = self.request(self.code()); second = {**first,"request_id":str(uuid.uuid4()),"device_id":str(uuid.uuid4())}; results = []
        def run(request):
            try: self.service.redeem(request); results.append("ok")
            except IdentityError: results.append("rejected")
        threads = [threading.Thread(target=run,args=(r,)) for r in (first,second)]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertCountEqual(results,["ok","rejected"])
        self.assertEqual(len([k for k in self.identity.db.rows if k[0]=="offlineDevices"]),1)
    def test_roles_assignment_and_unknown_fields_are_rejected(self):
        for payload in [{"app_id":APPS["teacher"]},{"app_id":APPS["student"],"subject_id":"another"},{"app_id":APPS["student"],"assignment_ids":["foreign-assignment"]}]:
            with self.assertRaises(IdentityError): self.service.issue_code(self.actor,payload)
        request = self.request(self.code())
        with self.assertRaises(IdentityError): self.service.redeem({**request,"app_id":APPS["teacher"]})
        with self.assertRaises(IdentityError): self.service.redeem({**request,"protocol":True})
    def test_inactive_account_and_revoked_device_cannot_redeem_again(self):
        request = self.request(self.code()); self.service.redeem(request)
        self.identity.disabled = True
        with self.assertRaises(IdentityError): self.service.redeem(request)
        self.identity.disabled = False; self.identity.db.rows[("offlineDevices",request["device_id"])]["revoked"] = True
        with self.assertRaises(IdentityError): self.service.redeem(request)
    def test_expired_unused_code_and_issuance_rate_limit(self):
        request = self.request(self.code())
        with self.assertRaises(IdentityError) as ctx: self.code()
        self.assertEqual(ctx.exception.status,429)
        self.identity.db.rows[("offlineDeviceCodes",fingerprint(request["registration_code"]))]["expires_ms"] = 1
        with self.assertRaises(IdentityError): self.service.redeem(request)
        self.assertNotIn(("offlineDevices",request["device_id"]),self.identity.db.rows)
    def test_teacher_and_guardian_receive_separate_app_credentials(self):
        for role,subject in [("teacher","teacher-a"),("guardian","parent-a")]:
            self.actor = {"role":role,"id":subject}; result = self.service.redeem(self.request(self.code()))
            grant = json.loads(result["credential"]["payload"])
            self.assertEqual(grant["app_id"],APPS[role]);self.assertEqual(grant["subject_id"],subject);self.assertEqual(grant["scopes"],[])
    def test_renewed_device_rejects_older_code_replay(self):
        first = self.request(self.code()); self.service.redeem(first)
        self.identity.db.rows[("offlineDeviceIssuance",fingerprint(APPS["student"]+"\0student-a"))]["last_ms"] = 1
        second = {**first,"registration_code":self.code(),"request_id":str(uuid.uuid4())}
        grant = json.loads(self.service.redeem(second)["credential"]["payload"]);self.assertEqual(grant["epoch"],2)
        with self.assertRaises(IdentityError): self.service.redeem(first)
    def test_real_http_router_issues_code_and_redeems_native_request(self):
        from http.client import HTTPConnection
        from cloud.api_server import ThreadingHTTPServer, handler_for
        from cloud.config import Settings
        from cloud.service_container import CloudServices
        def session(cookie):
            if cookie != "synthetic": raise IdentityError("sign in",401,"AUTH_REQUIRED")
            return self.actor
        self.identity.session = session
        settings = Settings.load({})
        with patch.object(CloudServices,"offline_devices",return_value=self.service):
            server = ThreadingHTTPServer(("127.0.0.1",0),handler_for(settings,identity_service=self.identity))
            worker = threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            def post(path,payload,headers):
                connection = HTTPConnection("127.0.0.1",server.server_port,timeout=5)
                try:
                    connection.request("POST",path,json.dumps(payload),{"Content-Type":"application/json",**headers})
                    response = connection.getresponse();return response.status,json.loads(response.read())
                finally: connection.close()
            try:
                status,_ = post("/api/offline/v1/devices/code",{"app_id":APPS["student"]},{"Origin":settings.public_origin})
                self.assertEqual(status,401)
                status,result = post("/api/offline/v1/devices/code",{"app_id":APPS["student"]},{"Origin":settings.public_origin,"Cookie":"__session=synthetic"})
                self.assertEqual(status,200)
                status,response = post("/api/offline/v1/devices/redeem",self.request(result["registration_code"]),{})
                self.assertEqual(status,200);self.assertEqual(json.loads(response["credential"]["payload"])["subject_id"],"student-a")
            finally:
                server.shutdown();server.server_close();worker.join(timeout=5)

    def test_native_route_rejects_foreign_browser_origin_before_provider(self):
        class Handler:
            command = "POST"; headers = {"Origin":"https://evil.example"}
            def send_json(self,status,body): self.status = status
        handler = Handler()
        def forbidden(): raise AssertionError("must not instantiate service")
        self.assertTrue(dispatch_offline_device_route(handler,"/api/offline/v1/devices/redeem",settings=SimpleNamespace(public_origin="https://school.example"),identity_provider=forbidden,guardian_provider=forbidden,service_provider=forbidden))
        self.assertEqual(handler.status,403)


if __name__ == "__main__": unittest.main()
