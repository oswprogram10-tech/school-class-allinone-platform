import base64
import copy
import json
import time
import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
import test_offline_devices as device_fixtures
from cloud.offline_lessons import prepare,project_question,compact,DOMAIN
from cloud.identity import IdentityError

class PreparedLessonTests(unittest.TestCase):
 def setUp(self):
  fixture=device_fixtures.OfflineDeviceTests();fixture.setUp();self.service=fixture.service;self.fixture=fixture
  self.raw={"id":"problem-a","title":"Public title","prompt":"PUBLIC-LESSON-MARKER","hint":"hint","model_answer":"PRIVATE-ANSWER","teacher_memo":"PRIVATE-ANSWER","question_type":"essay","question_config":{},"unknown_private":"PRIVATE-ANSWER"}
  self.assignment={"id":"assignment-a","class_id":"class-a","status":"published","snapshot":self.raw}
  fixture.identity._authorize_student_assignment=lambda actor,assignment:(copy.deepcopy(self.assignment),copy.deepcopy(self.raw))
  fixture.identity.matching_id_secret=lambda:b"synthetic-private-id-key"
  fixture.identity.list_assignments=lambda actor:[{"id":"assignment-a","state":"active","problem_title":"Public title","class_name":"Class","model_answer":"PRIVATE-ANSWER"}]
  self.device=Ed25519PrivateKey.from_private_bytes(bytes([72])*32)
  request=fixture.request(fixture.code(["assignment-a"]));request["device_public_key"]=base64.b64encode(self.device.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)).decode()
  self.credential=self.service.redeem(request)["credential"];self.grant=json.loads(self.credential["payload"])
 def request(self,**changed):
  data={"protocol":1,"action":"prepare_lessons","app_id":self.grant["app_id"],"subject_id":self.grant["subject_id"],"device_id":self.grant["device_id"],"issued_ms":int(time.time()*1000),"request_id":"d6021a70-a15d-47a7-979c-40f1e9d437f9","assignment_ids":["assignment-a"],**changed}
  raw=compact(data);return {"credential":self.credential,"payload":raw,"proof":base64.b64encode(self.device.sign(DOMAIN+raw.encode())).decode()}
 def test_signed_projection_does_not_export_private_fields(self):
  before=copy.deepcopy(self.fixture.identity.db.rows);signed=prepare(self.service,self.request())["lessons"][0]
  self.service.signer.public_key().verify(base64.b64decode(signed["signature"]),b"thinkgrow.lesson.v1\0"+signed["payload"].encode())
  lesson=json.loads(signed["payload"]);self.assertEqual(lesson["prompt"],"PUBLIC-LESSON-MARKER");self.assertNotIn("PRIVATE-ANSWER",signed["payload"]);self.assertEqual(before,self.fixture.identity.db.rows)
 def test_all_seven_question_types_use_positive_projection(self):
  fixtures={"essay":{},"true_false":{"correct_answer":True},"multiple_choice":{"options":[{"id":"a","text":"A","explanation":"PRIVATE-ANSWER"},{"id":"b","text":"B"}],"correct_option_id":"a"},"matching":{"left_items":[{"id":"l1","text":"L"}],"right_items":[{"id":"r1","text":"R"}],"pairs":[{"left_id":"l1","right_id":"r1"}]},"ordering":{"items":[{"id":"first","text":"A"},{"id":"second","text":"B"}]},"short_answer":{"accepted_answers":["PRIVATE-ANSWER"]},"fill_in_blank":{"blanks":[{"id":"blank-a","answers":["PRIVATE-ANSWER"]}]}}
  for kind,config in fixtures.items():
   raw={**self.raw,"question_type":kind,"question_config":config};p=project_question(raw,self.fixture.actor,"assignment-a",b"secret")
   self.assertEqual(p["content"]["kind"],kind);self.assertNotIn("PRIVATE-ANSWER",json.dumps(p));self.assertNotIn("correct",json.dumps(p))
 def test_ordering_ids_are_opaque_and_account_bound(self):
  self.raw.update(question_type="ordering",question_config={"items":[{"id":"first","text":"A"},{"id":"second","text":"B"}]})
  first=project_question(self.raw,self.fixture.actor,"assignment-a",b"secret")["content"]["items"]
  second=project_question(self.raw,{"id":"another-student"},"assignment-a",b"secret")["content"]["items"]
  self.assertTrue(all(i["id"].startswith("oi_") for i in first));self.assertFalse({i["id"] for i in first}&{i["id"] for i in second})
 def test_tampered_proof_or_foreign_binding_is_rejected(self):
  for field,value in [("app_id","com.thinkgrow.offline.teacher"),("subject_id","another"),("device_id","00000000-0000-0000-0000-000000000000"),("issued_ms",1),("assignment_ids",["foreign-assignment"])]:
   with self.assertRaises(IdentityError):prepare(self.service,self.request(**{field:value}))
  request=self.request();request["payload"]+=" "
  with self.assertRaises(IdentityError):prepare(self.service,request)
 def test_revoked_stale_or_inactive_device_is_rejected(self):
  row=self.fixture.identity.db.rows[("offlineDevices",self.grant["device_id"])]
  row["revoked"]=True
  with self.assertRaises(IdentityError):prepare(self.service,self.request())
  row["revoked"]=False;row["epoch"]+=1
  with self.assertRaises(IdentityError):prepare(self.service,self.request())
  row["epoch"]-=1;self.fixture.identity.disabled=True
  with self.assertRaises(IdentityError):prepare(self.service,self.request())
 def test_closed_archived_and_scheduled_lessons_are_not_exported(self):
  for status in ("draft","archived","closed","ended"):
   self.assignment["status"]=status
   with self.assertRaises(IdentityError):prepare(self.service,self.request())
  self.assignment.update(status="published",starts_at="2099-01-01T00:00:00Z")
  with self.assertRaises(IdentityError):prepare(self.service,self.request())
 def test_private_answer_changes_do_not_change_public_revision_hash(self):
  first=json.loads(prepare(self.service,self.request())["lessons"][0]["payload"])["package_revision"]
  self.raw["model_answer"]="DIFFERENT-PRIVATE-ANSWER"
  second=json.loads(prepare(self.service,self.request())["lessons"][0]["payload"])["package_revision"]
  self.assertEqual(first,second)
 def test_assignment_list_never_exports_snapshot_or_other_metadata(self):
  result=self.service.available_assignments(self.fixture.actor);self.assertEqual(set(result["assignments"][0]),{"id","problem_title","class_name"});self.assertNotIn("PRIVATE-ANSWER",json.dumps(result))
 def test_request_size_and_unknown_types_fail_closed(self):
  for ids in ([],["assignment-a"]*2,[{}]):
   with self.assertRaises(IdentityError):prepare(self.service,self.request(assignment_ids=ids))
  self.raw.update(question_type="unknown",question_config={"max_score":1})
  with self.assertRaises(IdentityError):prepare(self.service,self.request())
 def test_required_media_is_not_silently_dropped(self):
  for field in ("attachments","materials","games"):
   self.raw[field]=["required-file"]
   with self.assertRaises(IdentityError) as caught:prepare(self.service,self.request())
   self.assertEqual(caught.exception.code,"OFFLINE_REQUIRED_CONTENT_UNSUPPORTED");del self.raw[field]
  self.raw["prompt"]='<img src="https://invalid.example/required.png">'
  with self.assertRaises(IdentityError):prepare(self.service,self.request())
 def test_public_support_and_official_character_limit_are_preserved(self):
  self.raw.update(char_limit=123,rubrics=[{"id":"rubric","label":"Public rubric","student_description":"Public support","description":"PRIVATE-ANSWER","level_guide":{"1":"PRIVATE-ANSWER"}}],learning={"standards":[{"code":"A","body":"Public standard","release":{"review_note":"PRIVATE-ANSWER"}}],"scaffold":{"approved":True,"keywords":["Public keyword"],"graphic_organizer":"Public organizer","sentence_starters":["Public starter"],"teacher_memo":"PRIVATE-ANSWER"}})
  lesson=json.loads(prepare(self.service,self.request())["lessons"][0]["payload"])
  self.assertEqual(lesson["content"]["max_length"],123)
  for text in ("Public rubric","Public support","Public standard","Public keyword","Public organizer","Public starter"):self.assertIn(text,lesson["prompt"])
  self.assertNotIn("PRIVATE-ANSWER",json.dumps(lesson))
if __name__=="__main__":unittest.main()
