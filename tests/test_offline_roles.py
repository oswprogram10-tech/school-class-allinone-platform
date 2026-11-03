"""Synthetic role, replay and approved-package regression tests. No external data."""
import base64
import hashlib
import io
import json
import time
import unittest
import uuid
import zipfile
from types import SimpleNamespace
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cloud.offline_roles import authenticate, game_bundle, OfflineRoleService
from cloud.offline_devices import APPS
from cloud.offline_lessons import compact
from cloud.assessment_data import AssessmentDataService
from cloud.guardian_engagement import GuardianEngagementService
from cloud.identity import IdentityError
import test_offline_devices as fixtures


class RoleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.OfflineDeviceTests();self.fixture.setUp()
        self.fixture.actor = {"role":"teacher","id":"teacher-a"}
        self.device = Ed25519PrivateKey.from_private_bytes(bytes([12])*32)
        from cryptography.hazmat.primitives import serialization
        request=self.fixture.request(self.fixture.code())
        request["device_public_key"]=base64.b64encode(self.device.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)).decode()
        self.credential=self.fixture.service.redeem(request)["credential"]
        self.grant=json.loads(self.credential["payload"])
    def request(self, **changes):
        payload={"protocol":1,"app_id":APPS["teacher"],"subject_id":"teacher-a","device_id":self.grant["device_id"],"issued_ms":int(time.time()*1000),"request_id":str(uuid.uuid4()),"action":"workspace","data":{},**changes}
        raw=compact(payload)
        return {"credential":self.credential,"payload":raw,"proof":base64.b64encode(self.device.sign(b"thinkgrow.role-request.v1\0"+raw.encode())).decode()}
    def test_device_proof_role_and_epoch_are_checked(self):
        actor,_,_,_=authenticate(self.fixture.service,self.request());self.assertEqual(actor["role"],"teacher")
        for changes in ({"app_id":APPS["guardian"]},{"subject_id":"other"},{"issued_ms":1}):
            with self.assertRaises(IdentityError):authenticate(self.fixture.service,self.request(**changes))
        self.fixture.identity.db.rows[("offlineDevices",self.grant["device_id"])]["epoch"]+=1
        with self.assertRaises(IdentityError):authenticate(self.fixture.service,self.request())
    def test_role_action_does_not_accept_parent_reply_from_teacher(self):
        service=OfflineRoleService(self.fixture.service,None,None,None)
        with self.assertRaises(IdentityError):service.exchange(self.request(action="parent_reply",data={"link_id":"secret","body":"not allowed"}))
    def test_teacher_projection_is_signed_and_omits_unrelated_metadata(self):
        assessment=SimpleNamespace(list_assignments=lambda a:[{"id":"a","problem_title":"수업","class_name":"학급","private_key":"NEVER"}],
            submissions=lambda a,i:{"problem":{"title":"문항","rubrics":[],"evaluation_mode":"score","internal_secret":"NEVER"},
            "students":[{"id":"answer","student_id":"s","name":"학생","submission_status":"submitted","version":{"id":"v","body":"합성 답안"}}]})
        self.fixture.service.assessment=lambda:assessment
        service=OfflineRoleService(self.fixture.service,None,lambda:SimpleNamespace(list_game_shares=lambda a:[]),None)
        signed=service.exchange(self.request(data={"assignment_id":"a"}))["reply"]
        self.fixture.key.public_key().verify(base64.b64decode(signed["signature"]),b"thinkgrow.role-reply.v1\0"+signed["payload"].encode())
        reply=json.loads(signed["payload"]);self.assertEqual(reply["app_id"],APPS["teacher"]);self.assertNotIn("NEVER",signed["payload"])


class GradeReplayTests(unittest.TestCase):
    def setUp(self):
        self.db=fixtures.Database();self.db.rows.update({("answerVersions","v1"):{"id":"v1","answer_id":"a1","version":1},
            ("answers","a1"):{"id":"a1","assignment_id":"assignment","current_version":1,"submission_status":"submitted"},
            ("offlineDevices","device"):{"subject_id":"teacher","epoch":2,"revoked":False}})
        self.service=object.__new__(AssessmentDataService);self.service.db=self.db
        self.service.identity=SimpleNamespace(_transactional=self.db.transactional)
        self.service._teacher=lambda actor:"teacher"
        self.service._authorize_teacher_assignment=lambda *a,**k:({}, {"evaluation_mode":"score","rubrics":[{"id":"r","max_score":5}]})
        self.payload={"answer_version_id":"v1","scores":{"r":4},"feedback":"Feedback","confirm":True,"base_grading_revision":"legacy"}
        self.offline={"device_id":"device","epoch":2,"request_id":"request","hash":"payload-hash"}
    def test_retry_creates_one_grade_and_never_publishes(self):
        first=self.service.grade({},self.payload,offline=self.offline)
        second=self.service.grade({},self.payload,offline=self.offline)
        self.assertEqual(first,second)
        rows=[row for (collection,_),row in self.db.rows.items() if collection=="gradingResults"]
        self.assertEqual(len(rows),1);self.assertFalse(rows[0]["public"])
    def test_concurrent_grade_new_submission_and_epoch_change_reject(self):
        self.service.grade({},self.payload)
        with self.assertRaises(IdentityError):self.service.grade({},self.payload,offline=self.offline)
        self.db.rows[("answers","a1")].pop("grading_revision")
        self.db.rows[("answers","a1")]["current_version"]=2
        with self.assertRaises(IdentityError):self.service.grade({},self.payload,offline=self.offline)
        self.db.rows[("answers","a1")]["current_version"]=1
        self.db.rows[("offlineDevices","device")]["epoch"]=3
        with self.assertRaises(IdentityError):self.service.grade({},self.payload,offline=self.offline)


class ParentReplayTests(unittest.TestCase):
    def test_repeated_reply_is_one_message_and_one_notification(self):
        db=fixtures.Database();link={"id":"link","status":"active","guardian_uid":"parent","link_revision":3,"class_id":"room","teacher_id":"teacher","student_id":"student"}
        db.rows[("guardianLinks","link")]=link;db.rows[("offlineDevices","device")]={"subject_id":"parent","epoch":2}
        service=object.__new__(GuardianEngagementService);service.db=db;service.identity=SimpleNamespace(_transactional=db.transactional)
        service._require_guardian_link=lambda *args:link
        notifications=[];service._notify=lambda *args:notifications.append(True)
        args={"operation_id":"operation","device_context":{"device_id":"device","epoch":2}}
        first=service.send_guardian_message({"id":"parent"},{"link_id":"link","body":"Hello"},**args)
        second=service.send_guardian_message({"id":"parent"},{"link_id":"link","body":"Hello"},**args)
        self.assertEqual(first,second);self.assertEqual(len(notifications),1)
        self.assertEqual(sum(c=="guardianMessages" for c,_ in db.rows),1)
        with self.assertRaises(IdentityError):service.send_guardian_message({"id":"parent"},{"link_id":"link","body":"Changed"},**args)


class PackageTests(unittest.TestCase):
    def package(self, **offline):
        output=io.BytesIO()
        with zipfile.ZipFile(output,"w") as z:
            z.writestr("manifest.json",json.dumps({"version":"1.0.0","runtime":{"type":"static"},"offline":{"host_api":1,"solo":True,"entry":"index.html",**offline}}))
            z.writestr("index.html","<p>Synthetic game</p>")
        raw=output.getvalue();return raw,hashlib.sha256(raw).hexdigest()
    def test_only_explicit_solo_contract_and_bound_hash(self):
        raw,digest=self.package();bundle=game_bundle(raw,"game","Game",digest)
        self.assertEqual(bundle["entry"],"index.html")
        for options in ({"solo":False},{"host_api":2},{"entry":"../secret"}):
            raw,digest=self.package(**options)
            with self.assertRaises(IdentityError):game_bundle(raw,"game","Game",digest)
        raw,digest=self.package()
        with self.assertRaises(IdentityError):game_bundle(raw,"game","Game","0"*64)


if __name__=="__main__":unittest.main()
