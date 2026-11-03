from unittest.mock import patch
"""Synthetic tests for Class Materials in Marketplace and Offline Role domain. No external data."""
import base64
import copy
import hashlib
import io
import json
import threading
import time
import unittest
import uuid
from types import SimpleNamespace
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from cloud.identity import IdentityError
from cloud.offline_roles import authenticate, OfflineRoleService
from cloud.offline_devices import APPS
from cloud.offline_lessons import compact
from cloud.marketplace import MarketplaceService
from cloud.class_materials import ClassMaterialsService
import test_offline_devices as fixtures


class DocSnap:
    def __init__(self, data, doc_id):
        self.exists = data is not None
        self.id = doc_id
        self._data = data or {}

    def to_dict(self):
        return copy.deepcopy(self._data) if self._data else {}


class DocumentRef:
    def __init__(self, db, col_name, doc_id):
        self.db = db
        self.col_name = col_name
        self.doc_id = doc_id
        self.key = (col_name, doc_id)

    def get(self, transaction=None):
        row = self.db.rows.get((self.col_name, self.doc_id))
        return DocSnap(row, self.doc_id)

    def set(self, data):
        self.db.rows[(self.col_name, self.doc_id)] = copy.deepcopy(data)

    def update(self, data):
        key = (self.col_name, self.doc_id)
        if key not in self.db.rows:
            self.db.rows[key] = {}
        self.db.rows[key].update(copy.deepcopy(data))


class EnhancedCollection:
    def __init__(self, db, name, filters=None):
        self.db = db
        self.name = name
        self.filters = filters or []

    def document(self, name):
        return DocumentRef(self.db, self.name, name)

    def where(self, field, op, val):
        return EnhancedCollection(self.db, self.name, filters=self.filters + [(field, op, val)])

    def limit(self, n):
        return self

    def stream(self):
        results = []
        for (col, doc_id), row in list(self.db.rows.items()):
            if col != self.name:
                continue
            match = True
            for field, op, val in self.filters:
                if op == "==" and row.get(field) != val:
                    match = False
                    break
            if match:
                results.append(DocSnap(row, doc_id))
        return results


class EnhancedDatabase:
    def __init__(self):
        self.rows = {}
        self.lock = threading.RLock()

    def collection(self, name):
        return EnhancedCollection(self, name)

    def transaction(self):
        return fixtures.Transaction(self)

    def transactional(self, function):
        def run(tx):
            with self.lock:
                before = copy.deepcopy(self.rows)
                try:
                    return function(tx)
                except Exception:
                    self.rows = before
                    raise
        return run


class MarketplaceMaterialsTests(unittest.TestCase):
    def setUp(self):
        self.db = EnhancedDatabase()
        self.blobs = {}

        def blob_factory(path,**options):
            class FakeBlob:
                def __init__(self, p, storage):
                    self.path = p
                    self.storage = storage
                def upload_from_string(self, data, content_type=None):
                    self.storage[self.path] = data if isinstance(data, bytes) else data.encode("utf-8")
                def reload(self):
                    self.size=len(self.storage[self.path]);self.generation=options.get('generation',1)
                def open(self,*args,**kwargs):return io.BytesIO(self.storage[self.path])
                def download_as_bytes(self,start=None,end=None,**kwargs):
                    if self.path not in self.storage:
                        raise FileNotFoundError(self.path)
                    data=self.storage[self.path]
                    return data if start is None else data[start:end+1]
                def delete(self):
                    self.storage.pop(self.path, None)
                def exists(self):
                    return self.path in self.storage
            return FakeBlob(path, self.blobs)

        self.bucket = SimpleNamespace(blob=blob_factory)
        self.materials_service = ClassMaterialsService(self.db, self.bucket)
        self.learning_service = SimpleNamespace(_teacher=lambda actor: actor["id"] if actor.get("role") == "teacher" else None)
        self.marketplace = MarketplaceService(
            self.learning_service,
            SimpleNamespace(list_game_shares=lambda a: []),
            server_game_service=None,
            class_materials_service=self.materials_service,
        )

        self.teacher_actor = {"role": "teacher", "id": "teacher-1", "name": "김교사"}
        self.student_actor = {"role": "student", "id": "student-1", "name": "이학생"}

        # Upload a synthetic PDF material
        pdf_bytes = b"%PDF-1.4\nSynthetic test PDF content"
        pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()
        session = self.materials_service.start_upload(self.teacher_actor, {
            "filename": "lesson1.pdf",
            "size": len(pdf_bytes),
            "mime_type": "application/pdf",
            "sha256": pdf_hash,
            "subtype": "pdf",
            "title": "1단원 학습지",
            "description": "국어 1단원 학습지입니다.",
            "subject": "국어",
            "grade_band": "초등 3~4학년",
            "unit": "1단원",
            "tags": ["학습지", "국어"],
            "rights_confirmed": True,
        })
        self.materials_service.upload_chunk(self.teacher_actor, session["session_id"], 0, pdf_bytes)
        complete = self.materials_service.complete_upload(self.teacher_actor, session["session_id"])
        self.pdf_material_id = complete["id"]
        self.pdf_hash = pdf_hash
        self.pdf_bytes = pdf_bytes

    def test_marketplace_search_class_material_and_subtype_filter(self):
        res = self.marketplace.search(self.teacher_actor, {"type": ["class_material"]})
        self.assertGreaterEqual(len(res["items"]), 1)
        found = next(item for item in res["items"] if item["id"] == self.pdf_material_id)
        self.assertEqual(found["title"], "1단원 학습지")
        self.assertEqual(found["subtype"], "pdf")

        res_pdf = self.marketplace.search(self.teacher_actor, {"type": ["class_material"], "subtype": ["pdf"]})
        self.assertTrue(any(i["id"] == self.pdf_material_id for i in res_pdf["items"]))

        res_video = self.marketplace.search(self.teacher_actor, {"type": ["class_material"], "subtype": ["video"]})
        self.assertFalse(any(i["id"] == self.pdf_material_id for i in res_video["items"]))

    def test_marketplace_class_material_download_and_tamper_detection(self):
        dl = self.marketplace.download(self.teacher_actor, "class_material", self.pdf_material_id)
        self.assertEqual(dl["data"], self.pdf_bytes)
        self.assertEqual(dl["sha256"], self.pdf_hash)
        self.assertEqual(dl["filename"], "lesson1.pdf")

        storage_path = self.materials_service._storage_path(self.pdf_material_id, "1.0.0", self.pdf_hash)
        self.blobs[storage_path] = b"tampered bytes"
        with self.assertRaises(IdentityError) as ctx:
            self.marketplace.download(self.teacher_actor, "class_material", self.pdf_material_id)
        self.assertEqual(ctx.exception.code, "MATERIAL_FILE_TAMPERED")

    def test_app_review_policy(self):
        from test_class_materials import make_test_signed_msi
        msi_bytes = make_test_signed_msi()
        msi_hash = hashlib.sha256(msi_bytes).hexdigest()
        session = self.materials_service.start_upload(self.teacher_actor, {
            "filename": "tool.msi",
            "size": len(msi_bytes),
            "mime_type": "application/x-msi",
            "sha256": msi_hash,
            "subtype": "app",
            "app_kind": "installer",
            "title": "학습 보조 도구",
            "description": "설치형 도구",
            "subject": "수학",
            "grade_band": "초등 5~6학년",
            "rights_confirmed": True,
        })
        self.materials_service.upload_chunk(self.teacher_actor, session["session_id"], 0, msi_bytes)
        complete = self.materials_service.complete_upload(self.teacher_actor, session["session_id"])
        app_id = complete["id"]

        detail = self.marketplace.item(self.teacher_actor, "class_material", app_id)
        self.assertEqual(detail["review_status"], "pending_review")

        reviewer_actor = {"role": "teacher", "id": "reviewer-1"}
        # This tests the approval gate with an explicit external-verifier result.
        # Synthetic certificate containers themselves are rejected by security tests.
        with patch("cloud.installer_security.verify_installer",return_value=("valid_signed","clean")):
            self.materials_service.review_app(reviewer_actor, app_id, True, notes="검증 서비스 결과 확인")
        detail_after = self.marketplace.item(self.teacher_actor, "class_material", app_id)
        self.assertEqual(detail_after["review_status"], "approved")


class RoleMaterialsTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.OfflineDeviceTests()
        self.fixture.setUp()
        self.fixture.actor = {"role": "teacher", "id": "teacher-a"}

        # Upgrade fixture DB to support EnhancedCollection
        old_collection = self.fixture.service.db.collection
        def new_collection(name):
            return EnhancedCollection(self.fixture.service.db, name)
        self.fixture.service.db.collection = new_collection

        self.device = Ed25519PrivateKey.from_private_bytes(bytes([15]) * 32)
        request = self.fixture.request(self.fixture.code())
        request["device_public_key"] = base64.b64encode(self.device.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        self.credential = self.fixture.service.redeem(request)["credential"]
        self.grant = json.loads(self.credential["payload"])

        self.blobs = {}
        def blob_factory(path,**options):
            class FakeBlob:
                def __init__(self, p, storage):
                    self.path = p
                    self.storage = storage
                def upload_from_string(self, data, content_type=None):
                    self.storage[self.path] = data if isinstance(data, bytes) else data.encode("utf-8")
                def reload(self):
                    self.size=len(self.storage[self.path]);self.generation=options.get('generation',1)
                def open(self,*args,**kwargs):return io.BytesIO(self.storage[self.path])
                def download_as_bytes(self,start=None,end=None,**kwargs):
                    if self.path not in self.storage:
                        raise FileNotFoundError(self.path)
                    data=self.storage[self.path]
                    return data if start is None else data[start:end+1]
                def delete(self):
                    self.storage.pop(self.path, None)
                def exists(self):
                    return self.path in self.storage
            return FakeBlob(path, self.blobs)

        self.bucket = SimpleNamespace(blob=blob_factory)
        self.materials_service = ClassMaterialsService(self.fixture.service.db, self.bucket)
        self.learning_service = SimpleNamespace(_teacher=lambda actor: actor["id"] if actor.get("role") == "teacher" else None)
        self.marketplace = MarketplaceService(
            self.learning_service,
            SimpleNamespace(list_game_shares=lambda a: []),
            server_game_service=None,
            class_materials_service=self.materials_service,
        )
        self.fixture.service.assessment = lambda: SimpleNamespace(
            list_assignments=lambda a: [],
            _authorize_teacher_assignment=lambda a, aid, action: ({}, {})
        )

        video_bytes = b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 1024
        video_hash = hashlib.sha256(video_bytes).hexdigest()
        session = self.materials_service.start_upload(self.fixture.actor, {
            "filename": "lesson.mp4",
            "size": len(video_bytes),
            "mime_type": "video/mp4",
            "sha256": video_hash,
            "subtype": "video",
            "title": "과학 실험 영상",
            "description": "실험 영상입니다.",
            "subject": "과학",
            "grade_band": "초등 5~6학년",
            "rights_confirmed": True,
        })
        self.materials_service.upload_chunk(self.fixture.actor, session["session_id"], 0, video_bytes)
        complete = self.materials_service.complete_upload(self.fixture.actor, session["session_id"])
        self.video_id = complete["id"]
        self.video_hash = video_hash
        self.video_bytes = video_bytes

        self.role_service = OfflineRoleService(
            self.fixture.service, None,
            lambda: SimpleNamespace(list_game_shares=lambda a: []),
            lambda: self.marketplace,
        )

    def request(self, **changes):
        payload = {
            "protocol": 1, "app_id": APPS["teacher"], "subject_id": "teacher-a",
            "device_id": self.grant["device_id"], "issued_ms": int(time.time() * 1000),
            "request_id": str(uuid.uuid4()), "action": "workspace", "data": {}, **changes
        }
        raw = compact(payload)
        return {
            "credential": self.credential, "payload": raw,
            "proof": base64.b64encode(self.device.sign(b"thinkgrow.role-request.v1\0" + raw.encode())).decode()
        }

    def test_teacher_workspace_contains_materials_catalog(self):
        reply = self.role_service.exchange(self.request(action="workspace"))["reply"]
        payload = json.loads(reply["payload"])
        materials = payload["data"].get("materials", [])
        self.assertTrue(any(m["id"] == self.video_id for m in materials))

    def test_teacher_assign_material_and_chunk_download(self):
        assignment_id = "assign-1"
        self.fixture.service.assessment = lambda: SimpleNamespace(
            _authorize_teacher_assignment=lambda actor, aid, action: ({}, {})
        )
        assign_reply = self.role_service.exchange(self.request(
            action="assign_material",
            data={"assignment_id": assignment_id, "material_id": self.video_id}
        ))["reply"]
        assign_data = json.loads(assign_reply["payload"])["data"]
        self.assertEqual(assign_data["id"], self.video_id)
        self.assertEqual(assign_data["assignment_id"], assignment_id)

        chunk_reply = self.role_service.exchange(self.request(
            action="download_material_chunk",
            data={"material_id": self.video_id, "offset": 0, "length": 512}
        ))["reply"]
        chunk_data = json.loads(chunk_reply["payload"])["data"]
        self.assertEqual(chunk_data["material_id"], self.video_id)
        self.assertEqual(chunk_data["offset"], 0)
        self.assertEqual(chunk_data["length"], 512)
        chunk_bytes = base64.b64decode(chunk_data["chunk_data_b64"])
        self.assertEqual(chunk_bytes, self.video_bytes[:512])

    def test_student_material_scoping_and_download(self):
        assignment_id = "assign-stu-1"
        self.fixture.service.assessment = lambda: SimpleNamespace(
            list_assignments=lambda a: [],
            _authorize_teacher_assignment=lambda a, aid, action: ({}, {}),
            _authorize_student_assignment=lambda a, aid: ({"id": aid}, {}),
        )
        self.fixture.service.scopes = lambda actor, aids: [{"assignment_id": aid} for aid in aids]

        # Teacher assigns video to assignment_id
        self.role_service.exchange(self.request(
            action="assign_material",
            data={"assignment_id": assignment_id, "material_id": self.video_id}
        ))

        # Setup student device credential
        student_device = Ed25519PrivateKey.from_private_bytes(bytes([21]) * 32)
        req_code = self.fixture.service.issue_code({"role": "student", "id": "student-a"}, {
            "app_id": APPS["student"], "assignment_ids": [assignment_id]
        })["registration_code"]
        student_req = self.fixture.request(req_code)
        student_req["app_id"] = APPS["student"]
        student_req["device_public_key"] = base64.b64encode(student_device.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        student_cred = self.fixture.service.redeem(student_req)["credential"]
        student_grant = json.loads(student_cred["payload"])

        def student_request(**changes):
            payload = {
                "protocol": 1, "app_id": APPS["student"], "subject_id": "student-a",
                "device_id": student_grant["device_id"], "issued_ms": int(time.time() * 1000),
                "request_id": str(uuid.uuid4()), "action": "workspace", "data": {}, **changes
            }
            raw = compact(payload)
            return {
                "credential": student_cred, "payload": raw,
                "proof": base64.b64encode(student_device.sign(b"thinkgrow.role-request.v1\0" + raw.encode())).decode()
            }

        # Student workspace lists assigned material
        stu_reply = self.role_service.exchange(student_request(action="workspace"))["reply"]
        stu_materials = json.loads(stu_reply["payload"])["data"].get("materials", [])
        self.assertEqual(len(stu_materials), 1)
        self.assertEqual(stu_materials[0]["id"], self.video_id)
        self.assertEqual(stu_materials[0]["assignment_id"], assignment_id)

        # Student downloads assigned material chunk
        stu_chunk = self.role_service.exchange(student_request(
            action="download_material_chunk",
            data={"material_id": self.video_id, "assignment_id": assignment_id, "offset": 0, "length": 256}
        ))["reply"]
        stu_chunk_data = json.loads(stu_chunk["payload"])["data"]
        self.assertEqual(stu_chunk_data["material_id"], self.video_id)
        self.assertEqual(len(base64.b64decode(stu_chunk_data["chunk_data_b64"])), 256)

        # Student attempts to download unassigned material -> OFFLINE_SCOPE_DENIED
        with self.assertRaises(IdentityError) as ctx:
            self.role_service.exchange(student_request(
                action="download_material_chunk",
                data={"material_id": "other-mat-999", "assignment_id": assignment_id, "offset": 0}
            ))
        self.assertEqual(ctx.exception.code, "OFFLINE_SCOPE_DENIED")

    def test_game_session_action(self):
        with patch.object(self.role_service,'download',return_value={"id":"game-synthetic-1"}) as approved_source:
            reply = self.role_service.exchange(self.request(
                action="game_session",
                data={"game_id": "game-synthetic-1"}
            ))["reply"]
            self.assertTrue(approved_source.call_args.args[2]['allow_online'])
        data = json.loads(reply["payload"])["data"]
        self.assertEqual(data["game_id"], "game-synthetic-1")
        token_obj = json.loads(data["session_token"])
        self.assertIn("key_id", token_obj)
        self.assertIn("signature", token_obj)
        ticket = json.loads(token_obj["payload"])
        self.assertEqual(ticket["game_id"], "game-synthetic-1")
        self.assertIn("allowed_origins", data)
        self.assertGreater(data["expires_ms"], 0)

    def test_material_session_is_signed_and_rejects_missing_or_unapproved_apps(self):
        material_id='mat-online-test'
        self.fixture.service.db.collection('classMaterials').document(material_id).set({
            'id':material_id,'owner_id':'teacher-a','review_status':'approved','title':'Online app',
            'subtype':'app','app_kind':'web_app','sha256':'a'*64,'version':'1.0.0',
            'offline_available':False,'app_meta':{'allowed_origins':['https://app.example.com']}})
        reply=self.role_service.exchange(self.request(action='material_session',data={'material_id':material_id}))['reply']
        token=json.loads(json.loads(reply['payload'])['data']['session_token'])
        self.fixture.service.signer.public_key().verify(base64.b64decode(token['signature']),b'thinkgrow.material-session.v1\0'+token['payload'].encode())
        ticket=json.loads(token['payload']);self.assertEqual(ticket['game_id'],material_id)
        self.assertEqual(ticket['allowed_origins'],['https://app.example.com'])
        self.fixture.service.db.collection('classMaterials').document(material_id).update({'review_status':'withdrawn'})
        with self.assertRaises(IdentityError):self.role_service.exchange(self.request(action='material_session',data={'material_id':material_id}))


if __name__ == "__main__":
    unittest.main()
