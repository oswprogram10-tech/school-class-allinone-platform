"""Regression and contract tests for Together Inquiry Lab ('함께 탐구실') in Firebase Cloud mode.

Verifies:
1. Activity Lifecycle & Class Access Control (Teacher only).
2. Automated and Manual Group Assignments with History Archival.
3. Preservation of existing groups, notes, and reflections across group reassignments.
4. Role assignment and non-destructive role rotation.
5. Join by Entry Code with strict student authentication (No ID spoofing bypass).
6. Workspace synchronization with optimistic locking (409 conflict detection).
7. Structured group reflections (칭찬, 근거, 개선점) and confidential student exit tickets.
8. Teacher live monitoring summary and private observation notes.
9. End-to-end HTTP API Server routing via /api/inquiry/.
"""

import base64
import copy
from datetime import datetime, timezone
from http.client import HTTPConnection
import io
import json
import os
import sys
import threading
import time
import unittest
import uuid
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cloud.inquiry_service import CloudInquiryService


def make_test_pdf(text="생각쑥쑥 모둠 탐구 보고서"):
    content = f"""%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >> endobj
4 0 obj << /Length {len(text) + 20} >> stream
BT
/F1 12 Tf
72 712 Td
({text}) Tj
ET
endstream
endobj
xref
0 5
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000214 00000 n 
trailer << /Size 5 /Root 1 0 R >>
startxref
310
%%EOF
"""
    return content.encode("utf-8")


def make_test_pptx(title="우리 모둠 발표", paragraphs=None, notes="선생님 발표 메모"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
  <Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
</Types>""")
        z.writestr("_rels/.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
</Relationships>""")
        z.writestr("ppt/presentation.xml", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:sldIdLst>
    <p:sldId id="256" r:id="rId1" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/>
  </p:sldIdLst>
</p:presentation>""")
        p_xml = ""
        if paragraphs:
            for p in paragraphs:
                p_xml += f"<a:p><a:r><a:t>{p}</a:t></a:r></a:p>"
        else:
            p_xml = "<a:p><a:r><a:t>1. 물이 증발하는 이유</a:t></a:r></a:p><a:p><a:r><a:t>2. 햇빛과 바람의 영향</a:t></a:r></a:p>"

        slide_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:cSld>
    <p:spTree>
      <p:sp>
        <p:nvSpPr>
          <p:nvPr>
            <p:ph type="title"/>
          </p:nvPr>
        </p:nvSpPr>
        <p:txBody>
          <a:p><a:r><a:t>{title}</a:t></a:r></a:p>
        </p:txBody>
      </p:sp>
      <p:sp>
        <p:txBody>
          {p_xml}
        </p:txBody>
      </p:sp>
    </p:spTree>
  </p:cSld>
</p:sld>"""
        z.writestr("ppt/slides/slide1.xml", slide_xml)
        if notes:
            z.writestr("ppt/slides/_rels/slide1.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide1.xml"/>
</Relationships>""")
            z.writestr("ppt/notesSlides/notesSlide1.xml", f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{notes}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld>
</p:notes>""")
    return buf.getvalue()
from cloud.identity import IdentityError
from cloud.config import Settings
from cloud.api_server import ThreadingHTTPServer, handler_for


class FakeSnapshot:
    def __init__(self, ref, data):
        self.reference = ref
        self.id = ref.id
        self._data = copy.deepcopy(data) if data is not None else None

    @property
    def exists(self):
        return self._data is not None

    def to_dict(self):
        return copy.deepcopy(self._data) if self._data is not None else None


class FakeDocRef:
    def __init__(self, db, path):
        self.db = db
        self.path = path
        self.id = path.split("/")[-1]

    def get(self, transaction=None):
        return FakeSnapshot(self, self.db.data.get(self.path))

    def set(self, data):
        self.db.data[self.path] = copy.deepcopy(dict(data))

    def create(self, data):
        if self.path in self.db.data:
            raise Exception(f"Document already exists: {self.path}")
        self.db.data[self.path] = copy.deepcopy(dict(data))

    def update(self, data):
        current = copy.deepcopy(self.db.data.get(self.path) or {})
        for k, v in data.items():
            if "." in k:
                parts = k.split(".")
                target = current
                for p in parts[:-1]:
                    if p not in target or not isinstance(target[p], dict):
                        target[p] = {}
                    target = target[p]
                target[parts[-1]] = copy.deepcopy(v)
            else:
                current[k] = copy.deepcopy(v)
        self.db.data[self.path] = current

    def delete(self):
        self.db.data.pop(self.path, None)


class FakeQuery:
    def __init__(self, db, collection, filters=(), limit_n=None):
        self.db = db
        self.collection = collection
        self.filters = tuple(filters)
        self._limit = limit_n

    def where(self, field, op, value):
        return FakeQuery(self.db, self.collection, self.filters + ((field, op, value),), self._limit)

    def limit(self, count):
        return FakeQuery(self.db, self.collection, self.filters, count)

    def _matches(self, data):
        for field, op, value in self.filters:
            actual = data.get(field)
            if op == "==":
                if actual != value:
                    return False
            elif op == "in":
                if value is None or actual not in value:
                    return False
            else:
                return False
        return True

    def stream(self):
        rows = []
        for path, data in list(self.db.data.items()):
            parts = path.split("/", 1)
            if len(parts) != 2:
                continue
            col, doc_id = parts
            if col != self.collection:
                continue
            if self._matches(data):
                rows.append(FakeSnapshot(FakeDocRef(self.db, path), copy.deepcopy(data)))
        if self._limit is not None:
            rows = rows[: self._limit]
        return iter(rows)

    def get(self):
        return list(self.stream())


class FakeCollection(FakeQuery):
    def __init__(self, db, name):
        super().__init__(db, name)

    def document(self, doc_id):
        return FakeDocRef(self.db, f"{self.collection}/{doc_id}")


class FakeTransaction:
    """Applies each write at once. Overlapping saves are covered in test_inquiry_shared_notes_concurrency."""

    def update(self, ref, data):
        ref.update(data)


class FakeFirestore:
    def __init__(self):
        self.data = {}

    def collection(self, name):
        return FakeCollection(self, name)

    def transaction(self):
        return FakeTransaction()


class FakeStorageBlob:
    def __init__(self, bucket, path):
        self.bucket = bucket
        self.path = path

    def upload_from_string(self, data, content_type=None):
        self.bucket.objects[self.path] = bytes(data)

    def download_as_bytes(self):
        if self.path not in self.bucket.objects:
            raise FileNotFoundError(self.path)
        return self.bucket.objects[self.path]

    def exists(self):
        return self.path in self.bucket.objects

    def delete(self):
        self.bucket.objects.pop(self.path, None)


class FakeStorageBucket:
    def __init__(self):
        self.objects = {}

    def blob(self, path):
        return FakeStorageBlob(self, path)


class FakeAuth:
    def __init__(self, identity):
        self.identity = identity

    def verify_session_cookie(self, cookie, check_revoked=True, app=None):
        if not cookie or cookie not in self.identity.sessions:
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        sess = self.identity.sessions[cookie]
        return {
            "uid": f"uid_{sess['id']}",
            "auth_time": time.time(),
        }

    def get_user(self, uid, app=None):
        class FakeUser:
            disabled = False
            tokens_valid_after_timestamp = 0
        return FakeUser()


class FakeIdentityService:
    def __init__(self, db, settings):
        self.db = db
        self.settings = settings
        self.sessions = {}
        self.auth = FakeAuth(self)
        self.app = None

    @property
    def _transactional(self):
        return lambda function: function

    def session(self, cookie_value):
        if not cookie_value or cookie_value not in self.sessions:
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        return self.sessions[cookie_value]

    def login(self, payload, remote_addr=""):
        login = str(payload.get("login") or "").strip()
        pwd = str(payload.get("password") or "").strip()
        # Look up student in fake db
        for path, data in self.db.data.items():
            if path.startswith("students/") and data.get("login") == login and data.get("password") == pwd:
                user = {"id": data["id"], "role": "student", "name": data.get("name", "학생")}
                token = f"sess_{data['id']}"
                self.sessions[token] = user
                return user, token
        raise IdentityError("로그인 정보가 일치하지 않습니다.", 401, "INVALID_CREDENTIALS")

    def cookie_header(self, session, is_cloud=False):
        return f"__session={session}; Path=/; HttpOnly"

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        teacher_id = None
        for path, data in self.db.data.items():
            if path.startswith("teachers/") and data.get("uid") == uid:
                teacher_id = data.get("id", path.split("/")[-1])
                break
        room_doc = self.db.collection("classes").document(class_id).get()
        if not room_doc.exists or not room_doc.to_dict().get("active"):
            raise IdentityError("활성 학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        room = room_doc.to_dict()
        if room.get("owner_id") == teacher_id:
            return room
        raise IdentityError("학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")

    def authorize_student_class(self, student_id, class_id):
        mem = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        if not mem.exists or not mem.to_dict().get("active"):
            raise IdentityError("학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        return {"id": student_id, "role": "student", "class_id": class_id}

    def _student_profile(self, student_id):
        st_doc = self.db.collection("students").document(student_id).get()
        st = st_doc.to_dict() if st_doc.exists else {"id": student_id, "name": "학생"}
        return {"id": student_id, "role": "student", "name": st.get("name", "학생")}, None

    def _teacher_profile(self, uid):
        return {"id": "teacher_http", "role": "teacher", "name": "한선생", "login": "teacher@test.invalid"}


class CloudInquiryServiceTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeFirestore()
        self.env = {
            "THINKGROW_ENV": "cloud",
            "GCLOUD_PROJECT": "synthetic-test-proj",
            "THINKGROW_PUBLIC_ORIGIN": "https://test.invalid",
            "THINKGROW_SERVICE_STATE": "active",
        }
        self.settings = Settings.load(self.env)
        self.identity = FakeIdentityService(self.db, self.settings)
        self.service = CloudInquiryService(self.identity, storage_bucket=FakeStorageBucket())

        # Seed synthetic teacher, class, and students
        self.teacher = {"id": "teacher_01", "role": "teacher", "name": "김교사"}
        self.teacher_other = {"id": "teacher_02", "role": "teacher", "name": "박교사"}
        self.db.collection("teachers").document("teacher_01").set({"id": "teacher_01", "uid": "uid_teacher_01", "name": "김교사", "active": True})
        self.db.collection("teachers").document("teacher_02").set({"id": "teacher_02", "uid": "uid_teacher_02", "name": "박교사", "active": True})

        self.class_id = "class_grade5_1"
        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id,
            "owner_id": "teacher_01",
            "name": "5학년 1반",
            "grade": "5",
            "section": "1",
            "active": True,
        })

        self.students = [
            {"id": "st_01", "name": "강하늘", "number": "1", "login": "sky01", "password": "pwd1"},
            {"id": "st_02", "name": "김바다", "number": "2", "login": "sea02", "password": "pwd2"},
            {"id": "st_03", "name": "이산들", "number": "3", "login": "hill03", "password": "pwd3"},
            {"id": "st_04", "name": "박구름", "number": "4", "login": "cloud04", "password": "pwd4"},
        ]
        for st in self.students:
            self.db.collection("students").document(st["id"]).set({
                "id": st["id"],
                "name": st["name"],
                "login": st["login"],
                "password": st["password"],
                "active": True,
            })
            self.db.collection("classMemberships").document(f"{self.class_id}__{st['id']}").set({
                "class_id": self.class_id,
                "student_id": st["id"],
                "number": st["number"],
                "active": True,
            })

    def test_01_create_activity_and_access_control(self):
        # 1. Non-teacher rejected
        with self.assertRaises(IdentityError) as ctx:
            self.service.create_activity({"id": "st_01", "role": "student"}, {"class_id": self.class_id, "title": "탐구"})
        self.assertEqual(ctx.exception.status, 403)

        # 2. Non-owner teacher rejected
        with self.assertRaises(IdentityError) as ctx:
            self.service.create_activity(self.teacher_other, {"class_id": self.class_id, "title": "탐구"})
        self.assertEqual(ctx.exception.status, 403)

        # 3. Class owner creates activity successfully
        act = self.service.create_activity(self.teacher, {
            "class_id": self.class_id,
            "title": "빛과 렌즈 모둠 탐구실",
            "learning_goal": "오목 렌즈와 볼록 렌즈의 특징을 비교하고 실생활 적용 사례를 설명할 수 있다.",
            "guide": "모둠별로 역할을 나누어 3가지 실험을 진행하세요.",
            "expected_duration": 40,
            "stages": ["문제 탐색", "실험 관찰", "결론 도출", "모둠 성찰"],
            "mission_config": {"mission_type": "game", "game_id": "fraction_blitz", "mission_title": "분수 탐구 미션"},
        })
        self.assertIn("id", act)
        self.assertEqual(act["title"], "빛과 렌즈 모둠 탐구실")
        self.assertEqual(act["status"], "waiting")
        self.assertEqual(len(act["entry_code"]), 6)
        self.assertEqual(act["current_stage_index"], 0)

        # Retrieve activity
        fetched = self.service.get_activity(self.teacher, act["id"])
        self.assertEqual(fetched["title"], act["title"])
        self.assertEqual(fetched["entry_code"], act["entry_code"])

    def test_01a_removed_engine_games_cannot_be_inquiry_missions(self):
        # GAME-V15 removed alley8, donut, pico, edu-runner-3d and eduworld-3d from the API image;
        # they are marketplace server games now, so inquiry missions no longer offer or launch them.
        offered = {g["id"] for g in self.service.get_available_resources(self.teacher)["games"]}
        self.assertEqual(offered, {"fraction_blitz", "word_match"})

        for game_id in ("alley8", "donut", "pico", "edu-runner-3d", "eduworld-3d"):
            with self.assertRaises(IdentityError) as ctx:
                self.service.create_activity(self.teacher, {
                    "class_id": self.class_id, "title": "탐구", "learning_goal": "목표",
                    "mission_config": {"type": "game", "game_id": game_id},
                })
            self.assertEqual((ctx.exception.status, ctx.exception.code), (400, "ENGINE_GAME_RETIRED"), game_id)

        act = self.service.create_activity(self.teacher, {
            "class_id": self.class_id, "title": "분수 탐구", "learning_goal": "목표",
            "mission_config": {"type": "game", "game_id": "fraction_blitz"},
        })
        # Linking a removed game on edit is refused too.
        with self.assertRaises(IdentityError) as ctx:
            self.service.update_activity(self.teacher, act["id"], {
                "title": "분수 탐구", "learning_goal": "목표", "mission_config": {"type": "game", "game_id": "pico"},
            })
        self.assertEqual(ctx.exception.code, "ENGINE_GAME_RETIRED")

        # An activity made before the change (stored with donut) still opens and can be edited,
        # shows the mission as unavailable, and refuses the game launch with a clear message.
        self.db.collection("inquiryActivities").document(act["id"]).update(
            {"mission_config": {"type": "game", "game_id": "donut", "title": "도넛 탐험"}})
        updated = self.service.update_activity(self.teacher, act["id"], {
            "title": "도넛 탐구(예전 활동)", "learning_goal": "목표",
            "mission_config": {"type": "game", "game_id": "donut", "title": "도넛 탐험"},
        })
        self.assertEqual(updated["title"], "도넛 탐구(예전 활동)")
        status = self.service.get_activity(self.teacher, act["id"])["mission_status"]
        self.assertFalse(status["available"])
        self.assertIn("마켓에서 수업에 추가해", status["message"])
        self.assertEqual(status["fallback_title"], "도넛 탐험")

        self.service.auto_assign_groups(self.teacher, act["id"], group_size=2)
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_game_launch({"id": "st_01", "role": "student"}, act["id"], "donut")
        self.assertEqual((ctx.exception.status, ctx.exception.code), (409, "ENGINE_GAME_RETIRED"))
        self.assertIn("선생님께 알려 주세요", str(ctx.exception))
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_game_launch(self.teacher, act["id"], "donut")
        self.assertIn("다른 게임이나 미션", str(ctx.exception))

    def test_01b_clone_activity_to_target_class_without_student_work(self):
        other_class = "class_grade5_2"
        self.db.collection("classes").document(other_class).set({
            "id": other_class, "owner_id": "teacher_01", "name": "5학년 2반",
            "grade": "5", "section": "2", "active": True,
        })
        source = self.service.create_activity(self.teacher, {
            "class_id": self.class_id,
            "title": "원본 탐구",
            "learning_goal": "관찰 결과를 설명한다.",
            "stages": ["문제 탐색", "모둠 토의", "결론 도출"],
        })
        # Add a synthetic group to prove that cloning does not copy student work.
        self.db.collection("inquiryGroups").document("grp_source").set({
            "id": "grp_source", "activity_id": source["id"], "name": "1모둠",
            "status": "active", "order_index": 0,
        })
        self.db.collection("inquiryGroupMembers").document("mem_source").set({
            "id": "mem_source", "activity_id": source["id"], "group_id": "grp_source",
            "student_id": "st_01", "role": "진행자",
        })

        cloned = self.service.clone_activity(self.teacher, source["id"], target_class_id=other_class)
        self.assertNotEqual(cloned["id"], source["id"])
        self.assertEqual(cloned["class_id"], other_class)
        self.assertEqual(cloned["status"], "waiting")
        self.assertEqual(cloned["groups"], [])
        self.assertEqual(cloned["members"], [])

        original = self.service.get_activity(self.teacher, source["id"])
        self.assertEqual(original["class_id"], self.class_id)
        self.assertEqual(len(original["groups"]), 1)
        self.assertEqual(len(original["members"]), 1)

        same_class = self.service.clone_activity(self.teacher, source["id"])
        self.assertEqual(same_class["class_id"], self.class_id)

        with self.assertRaises(IdentityError) as ctx:
            self.service.clone_activity(
                self.teacher_other, source["id"], target_class_id=self.class_id)
        self.assertEqual(ctx.exception.status, 403)

    def test_02_group_auto_assignment_and_history_snapshot_preservation(self):
        act = self.service.create_activity(self.teacher, {
            "class_id": self.class_id,
            "title": "물질의 상태 변화 모둠 활동",
            "learning_goal": "증발과 끓음의 차이를 협동하여 정리한다.",
        })
        activity_id = act["id"]

        # Initial auto assign (group_size=2) -> creates 2 groups
        groups1 = self.service.auto_assign_groups(self.teacher, activity_id, group_size=2, method="random")
        self.assertEqual(len(groups1), 2)
        group1_id = groups1[0]["id"]
        group2_id = groups1[1]["id"]

        # Find which group st_01 belongs to
        st_group = next(g for g in groups1 if any(m["student_id"] == "st_01" for m in g["members"]))
        group1_id = st_group["id"]

        # Add shared note & reflection to group 1
        st_actor = {"id": "st_01", "role": "student"}
        self.service.sync_shared_notes(st_actor, activity_id, group1_id, {
            "conclusion": "증발은 액체 표면에서만 일어나고 끓음은 내부에서도 일어난다.",
            "expected_version": 1,
        })
        self.service.update_group_reflection(st_actor, activity_id, group1_id, {
            "collaboration_praise": "모두가 실험에 적극적으로 참여함",
            "evidence_used": "온도계와 스톱워치 기록",
            "next_improvements": "역할 분담을 더 명확히 하기",
        })

        # Reassign groups: should snapshot into history and PRESERVE group rows & content
        groups2 = self.service.auto_assign_groups(self.teacher, activity_id, group_size=2, method="random")
        self.assertEqual(len(groups2), 2)

        # Verify history snapshot exists
        history_snaps = list(self.db.collection("inquiryGroupHistory").where("activity_id", "==", activity_id).stream())
        self.assertGreaterEqual(len(history_snaps), 1)
        hist_data = history_snaps[0].to_dict()
        self.assertEqual(hist_data["snapshot_type"], "auto_assign")

        # Verify group 1's shared notes & reflection were NOT deleted
        note_doc = self.db.collection("inquirySharedNotes").document(group1_id).get()
        self.assertTrue(note_doc.exists)
        self.assertEqual(note_doc.to_dict()["conclusion"], "증발은 액체 표면에서만 일어나고 끓음은 내부에서도 일어난다.")

        ref_doc = self.db.collection("inquiryGroupReflections").document(group1_id).get()
        self.assertTrue(ref_doc.exists)
        self.assertEqual(ref_doc.to_dict()["collaboration_praise"], "모두가 실험에 적극적으로 참여함")

    def test_03_manual_group_assignment_with_student_roster(self):
        act = self.service.create_activity(self.teacher, {
            "class_id": self.class_id,
            "title": "수동 모둠 배정 테스트",
            "learning_goal": "자율적인 모둠 구성을 검증한다.",
        })
        activity_id = act["id"]

        # Teacher fetches student roster
        students_roster = self.service.list_class_students(self.teacher, self.class_id)
        self.assertEqual(len(students_roster), 4)

        # Manual assignment: Group 1 (st_01, st_02), Group 2 (st_03, st_04)
        manual_payload = [
            {
                "name": "1모둠",
                "color": "#1E6B4B",
                "members": [
                    {"student_id": "st_01", "role": "진행자"},
                    {"student_id": "st_02", "role": "기록자"},
                ],
            },
            {
                "name": "2모둠",
                "color": "#2563EB",
                "members": [
                    {"student_id": "st_03", "role": "진행자"},
                    {"student_id": "st_04", "role": "발표자"},
                ],
            },
        ]
        assigned = self.service.manual_assign_groups(self.teacher, activity_id, manual_payload)
        self.assertEqual(len(assigned), 2)
        self.assertEqual(len(assigned[0]["members"]), 2)
        self.assertEqual(len(assigned[1]["members"]), 2)

        # Prevent duplicate assignment in multiple groups
        dup_payload = [
            {"name": "1모둠", "members": [{"student_id": "st_01"}]},
            {"name": "2모둠", "members": [{"student_id": "st_01"}]},
        ]
        with self.assertRaises(IdentityError) as ctx:
            self.service.manual_assign_groups(self.teacher, activity_id, dup_payload)
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.code, "DUPLICATE_STUDENT")

        # Student not belonging to class must be rejected with 403 STUDENT_NOT_IN_CLASS
        invalid_payload = [
            {
                "name": "1모둠",
                "members": [{"student_id": "st_outsider_99", "role": "진행자"}],
            }
        ]
        with self.assertRaises(IdentityError) as ctx:
            self.service.manual_assign_groups(self.teacher, activity_id, invalid_payload)
        self.assertEqual(ctx.exception.status, 403)
        self.assertEqual(ctx.exception.code, "STUDENT_NOT_IN_CLASS")

        # Group count reduction: 2 groups down to 1 group preserves surplus group as inactive
        one_group_payload = [
            {
                "name": "1모둠",
                "color": "#1E6B4B",
                "members": [
                    {"student_id": "st_01", "role": "진행자"},
                    {"student_id": "st_02", "role": "기록자"},
                    {"student_id": "st_03", "role": "발표자"},
                    {"student_id": "st_04", "role": "자료 탐색자"},
                ],
            }
        ]
        assigned_one = self.service.manual_assign_groups(self.teacher, activity_id, one_group_payload)
        self.assertEqual(len(assigned_one), 1)

        # The surplus group is not hard-deleted; it is preserved non-destructively as inactive
        all_grps = list(self.db.collection("inquiryGroups").where("activity_id", "==", activity_id).stream())
        self.assertEqual(len(all_grps), 2)
        inactive_grps = [g for g in all_grps if g.to_dict().get("status") == "inactive"]
        self.assertEqual(len(inactive_grps), 1)

        # Verify get_group_history returns snapshots
        history = self.service.get_group_history(self.teacher, activity_id)
        self.assertGreaterEqual(len(history), 1)

        # Restore previous snapshot (which had 2 groups)
        target_snapshot = history[0]
        restored = self.service.restore_group_snapshot(self.teacher, activity_id, target_snapshot["id"])
        self.assertEqual(len(restored), 2)
        self.assertEqual(len(restored[0]["members"]), 2)
        self.assertEqual(len(restored[1]["members"]), 2)

    def test_04_join_by_code_security_and_no_identity_bypass(self):
        act = self.service.create_activity(self.teacher, {
            "class_id": self.class_id,
            "title": "QR 참여 보안 검증",
            "learning_goal": "비인증 접근 차단 및 안전한 학생 참여를 확인한다.",
        })
        code = act["entry_code"]
        self.service.auto_assign_groups(self.teacher, act["id"], group_size=2)

        # 1. Unauthenticated code-info (GET)
        info = self.service.join_activity_by_code(code)
        self.assertEqual(info["title"], "QR 참여 보안 검증")
        self.assertTrue(info["requires_login"])
        self.assertIsNone(info["my_group"])

        # 2. Authenticated student join returns their assigned group
        joined = self.service.join_activity_by_code(code, student_id="st_01")
        self.assertFalse(joined["requires_login"])
        self.assertIsNotNone(joined["my_group"])
        self.assertIn("group_id", joined["my_group"])
        self.assertIn("role", joined["my_group"])

        # 3. Non-class student cannot join
        with self.assertRaises(IdentityError) as ctx:
            self.service.join_activity_by_code(code, student_id="intruder_99")
        self.assertEqual(ctx.exception.status, 403)

    def test_05_workspace_optimistic_locking_and_confidential_exit_ticket(self):
        act = self.service.create_activity(self.teacher, {
            "class_id": self.class_id,
            "title": "동시성 및 출구 티켓 비공개 검증",
            "learning_goal": "낙관적 동시성 잠금 및 출구 티켓 비밀 보장을 검증한다.",
        })
        activity_id = act["id"]
        groups = self.service.auto_assign_groups(self.teacher, activity_id, group_size=4)
        group_id = groups[0]["id"]

        st_actor1 = {"id": "st_01", "role": "student"}
        st_actor2 = {"id": "st_02", "role": "student"}

        # Add idea card
        card_res = self.service.add_idea_card(st_actor1, activity_id, group_id, {
            "content": "가설: 온도가 높을수록 증발 속도가 빨라질 것이다.",
            "card_type": "hypothesis",
        })
        self.assertEqual(card_res["version"], 2)

        # Student 1 updates notes with expected_version=2
        sync1 = self.service.sync_shared_notes(st_actor1, activity_id, group_id, {
            "conclusion": "1차 결론 작성",
            "expected_version": 2,
        })
        self.assertFalse(sync1.get("conflict", False))
        self.assertEqual(sync1["version"], 3)

        # Student 2 tries to update with stale version 2 -> returns 409 conflict
        sync2 = self.service.sync_shared_notes(st_actor2, activity_id, group_id, {
            "conclusion": "2차 충돌 결론",
            "expected_version": 2,
        })
        self.assertTrue(sync2.get("conflict"))
        self.assertEqual(sync2["current_version"], 3)

        # Confidential Student Exit Ticket
        self.service.submit_exit_ticket(st_actor1, activity_id, {
            "my_contribution": "온도계 측정을 도맡아 하고 친구들의 기록을 도왔다.",
            "learned_new": "오목 렌즈는 빛을 퍼지게 한다는 점을 배웠다.",
            "remaining_questions": "렌즈의 두께에 따라 굴절률이 어떻게 변할까?",
        })

        # Student 2 opens workspace: CANNOT see Student 1's exit ticket
        ws2 = self.service.get_group_workspace(st_actor2, activity_id, group_id)
        self.assertIsNone(ws2["my_exit_ticket"])

        # Student 1 opens workspace: CAN see their own exit ticket
        ws1 = self.service.get_group_workspace(st_actor1, activity_id, group_id)
        self.assertIsNotNone(ws1["my_exit_ticket"])
        self.assertEqual(ws1["my_exit_ticket"]["learned_new"], "오목 렌즈는 빛을 퍼지게 한다는 점을 배웠다.")

    def test_06_teacher_summary_and_structured_reflection(self):
        act = self.service.create_activity(self.teacher, {
            "class_id": self.class_id,
            "title": "교사 관제 및 3대 성찰 검증",
            "learning_goal": "칭찬, 근거, 개선점 3대 기둥 성찰 종합을 확인한다.",
        })
        activity_id = act["id"]
        groups = self.service.auto_assign_groups(self.teacher, activity_id, group_size=4)
        group_id = groups[0]["id"]

        st_actor = {"id": "st_01", "role": "student"}

        # Update 3-pillar structured reflection
        self.service.update_group_reflection(st_actor, activity_id, group_id, {
            "collaboration_praise": "모두가 실험 준비와 정리를 분담함",
            "evidence_used": "시간별 수온 측정치 5개",
            "next_improvements": "결론 작성 시간을 5분 더 확보하기",
        })

        # Teacher writes observation note
        self.service.save_teacher_note(self.teacher, activity_id, group_id, "실험 시 안전 안경 착용 지도 완료")

        # Teacher views summary
        summary = self.service.get_activity_summary(self.teacher, activity_id)
        self.assertEqual(summary["activity"]["id"], activity_id)
        self.assertEqual(len(summary["groups"]), 1)
        grp_summary = summary["groups"][0]
        self.assertEqual(grp_summary["teacher_note"], "실험 시 안전 안경 착용 지도 완료")
        self.assertEqual(grp_summary["reflection"]["collaboration_praise"], "모두가 실험 준비와 정리를 분담함")
        self.assertEqual(grp_summary["reflection"]["evidence_used"], "시간별 수온 측정치 5개")
        self.assertEqual(grp_summary["reflection"]["next_improvements"], "결론 작성 시간을 5분 더 확보하기")

    def test_service_file_quota_and_security(self):
        # 1. Setup activity with 2 groups
        act = self.service.create_activity(
            self.teacher,
            {
                "class_id": self.class_id,
                "title": "자료 제출 및 발표 활동",
                "learning_goal": "안전한 파일 제출 및 슬라이드 발표 검증",
            },
        )
        act_id = act["id"]
        groups = self.service.auto_assign_groups(self.teacher, act_id, group_size=2, method="number")
        self.assertEqual(len(groups), 2)
        s1 = {"id": self.students[0]["id"], "role": "student", "name": self.students[0]["name"]}
        s2 = {"id": self.students[1]["id"], "role": "student", "name": self.students[1]["name"]}
        grp1_id = self.db.collection("inquiryGroupMembers").document(f"{act_id}__{s1['id']}").get().to_dict()["group_id"]
        grp2_id = self.db.collection("inquiryGroupMembers").document(f"{act_id}__{s2['id']}").get().to_dict()["group_id"]
        self.assertNotEqual(grp1_id, grp2_id)

        # 2. Reject legacy .ppt with clear Korean message
        with self.assertRaises(IdentityError) as ctx:
            self.service.upload_group_file(s1, act_id, grp1_id, "presentation.ppt", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 old ppt")
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.code, "PPT_NOT_SUPPORTED")
        self.assertIn("다른 이름으로 저장", str(ctx.exception))

        # 3. Reject invalid PDF magic bytes
        with self.assertRaises(IdentityError) as ctx:
            self.service.upload_group_file(s1, act_id, grp1_id, "fake.pdf", b"NOT_A_PDF")
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.code, "INVALID_FILE_CONTENT")

        # 4. Reject invalid PPTX magic bytes
        with self.assertRaises(IdentityError) as ctx:
            self.service.upload_group_file(s1, act_id, grp1_id, "fake.pptx", b"NOT_A_ZIP")
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.code, "INVALID_FILE_CONTENT")

        # 5. PPTX Security: Path Traversal
        traversal_pptx = io.BytesIO()
        with zipfile.ZipFile(traversal_pptx, "w") as z:
            z.writestr("../evil.txt", "malicious")
            z.writestr("ppt/presentation.xml", "<p:presentation/>")
        with self.assertRaises(IdentityError) as ctx:
            self.service.upload_group_file(s1, act_id, grp1_id, "traversal.pptx", traversal_pptx.getvalue())
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn("경로", str(ctx.exception))

        # 6. PPTX Security: Macro / executable
        macro_pptx = io.BytesIO()
        with zipfile.ZipFile(macro_pptx, "w") as z:
            z.writestr("ppt/vbaProject.bin", b"\x00\x01\x02")
            z.writestr("ppt/presentation.xml", "<p:presentation/>")
        with self.assertRaises(IdentityError) as ctx:
            self.service.upload_group_file(s1, act_id, grp1_id, "macro.pptx", macro_pptx.getvalue())
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn("매크로", str(ctx.exception))

        # 7. PPTX Security: XXE / DTD injection
        xxe_pptx = io.BytesIO()
        with zipfile.ZipFile(xxe_pptx, "w") as z:
            z.writestr("ppt/presentation.xml", '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><p:presentation/>')
        with self.assertRaises(IdentityError) as ctx:
            self.service.upload_group_file(s1, act_id, grp1_id, "xxe.pptx", xxe_pptx.getvalue())
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn("XML", str(ctx.exception))

        # 8. PPTX Security: Zip Bomb check (> 60 MiB uncompressed)
        bomb_pptx = io.BytesIO()
        with zipfile.ZipFile(bomb_pptx, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("huge.txt", b"\x00" * (61 * 1024 * 1024))
            z.writestr("ppt/presentation.xml", "<p:presentation/>")
        with self.assertRaises(IdentityError) as ctx:
            self.service.upload_group_file(s1, act_id, grp1_id, "bomb.pptx", bomb_pptx.getvalue())
        self.assertEqual(ctx.exception.status, 413)
        self.assertEqual(ctx.exception.code, "ZIP_BOMB_DETECTED")

        # 9. Quota enforcement: Upload 5 valid files (3 PDFs, 2 PPTXs)
        pdf_bytes = make_test_pdf("모둠 1 연구보고서")
        pptx_bytes = make_test_pptx(title="증발과 수증기", paragraphs=["수온이 높을수록 증발이 빠릅니다.", "표면적이 넓을수록 증발이 빠릅니다."], notes="발표 1분 요약")

        uploaded_ids = []
        for i in range(3):
            res = self.service.upload_group_file(s1, act_id, grp1_id, f"보고서_{i+1}.pdf", pdf_bytes)
            uploaded_ids.append(res["file"]["id"])
        for i in range(2):
            res = self.service.upload_group_file(s1, act_id, grp1_id, f"발표자료_{i+1}.pptx", pptx_bytes)
            uploaded_ids.append(res["file"]["id"])

        files = self.service.list_group_files(s1, act_id, grp1_id)
        self.assertEqual(len(files), 5)

        # 6th file -> rejected with 400 FILE_LIMIT_EXCEEDED
        with self.assertRaises(IdentityError) as ctx:
            self.service.upload_group_file(s1, act_id, grp1_id, "초과파일.pdf", pdf_bytes)
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.code, "FILE_LIMIT_EXCEEDED")

        # 10. Student in Group 2 (s2) isolation tests
        with self.assertRaises(IdentityError) as ctx:
            self.service.list_group_files(s2, act_id, grp1_id)
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            self.service.get_group_file(s2, uploaded_ids[0])
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            self.service.get_group_file_slides(s2, uploaded_ids[3])
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            self.service.delete_group_file(s2, uploaded_ids[0])
        self.assertEqual(ctx.exception.status, 403)

        # 11. Other teacher isolation test
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_group_file(self.teacher_other, uploaded_ids[0])
        self.assertEqual(ctx.exception.status, 403)

        # 12. PPTX Slides extraction test for Group 1 member
        pptx_file_id = uploaded_ids[3]
        slide_info = self.service.get_group_file_slides(s1, pptx_file_id)
        self.assertEqual(slide_info["total_slides"], 1)
        self.assertEqual(slide_info["slides"][0]["title"], "증발과 수증기")
        self.assertEqual(len(slide_info["slides"][0]["paragraphs"]), 2)
        self.assertEqual(slide_info["slides"][0]["notes"], "발표 1분 요약")

        # 13. Summary & Workspace files presence
        summary = self.service.get_activity_summary(self.teacher, act_id)
        grp1_summary = next(g for g in summary["groups"] if g["id"] == grp1_id)
        self.assertEqual(len(grp1_summary.get("files", [])), 5)

        ws = self.service.get_group_workspace(s1, act_id, grp1_id)
        self.assertEqual(len(ws.get("files", [])), 5)

        # 14. File deletion by group member
        del_res = self.service.delete_group_file(s1, uploaded_ids[0])
        self.assertTrue(del_res["deleted"])
        self.assertEqual(len(self.service.list_group_files(s1, act_id, grp1_id)), 4)

        # Can now upload a replacement file
        rep_res = self.service.upload_group_file(s1, act_id, grp1_id, "대체보고서.pdf", pdf_bytes)
        self.assertEqual(len(self.service.list_group_files(s1, act_id, grp1_id)), 5)

        # Owning teacher can delete file
        t_del = self.service.delete_group_file(self.teacher, rep_res["file"]["id"])
        self.assertTrue(t_del["deleted"])
        self.assertEqual(len(self.service.list_group_files(self.teacher, act_id, grp1_id)), 4)

    def test_cloud_storage_bucket_error_handling_and_no_memory_leak(self):
        """Verify storage upload/download/delete failures are handled and in-memory cache does not leak."""
        act = self.service.create_activity(
            self.teacher,
            {"class_id": self.class_id, "title": "스토리지 검증 활동", "learning_goal": "스토리지 안전성 검증"}
        )
        act_id = act["id"]
        groups = self.service.auto_assign_groups(self.teacher, act_id, group_size=2, method="number")
        s1 = {"id": self.students[0]["id"], "role": "student", "name": self.students[0]["name"]}
        grp_id = groups[0]["id"]
        pdf_bytes = make_test_pdf("스토리지 테스트 PDF")

        # Cloud mode must not silently save to process-local memory when Storage is unavailable.
        self.service.bucket = None
        with self.assertRaises(IdentityError) as ctx:
            self.service.upload_group_file(s1, act_id, grp_id, "unavailable.pdf", pdf_bytes)
        self.assertEqual(ctx.exception.status, 503)
        self.assertEqual(ctx.exception.code, "STORAGE_UNAVAILABLE")
        self.assertEqual(self.service.list_group_files(s1, act_id, grp_id), [])
        self.assertEqual(self.service._storage_blobs, {})

        # Mock Bucket
        class MockBlob:
            def __init__(self, path):
                self.path = path
                self._data = None
                self._exists = False
                self.fail_upload = False
                self.fail_delete = False

            def upload_from_string(self, data, content_type=None):
                if self.fail_upload:
                    raise RuntimeError("GCS upload failed")
                self._data = data
                self._exists = True

            def download_as_bytes(self):
                if not self._exists:
                    raise RuntimeError("Object does not exist")
                return self._data

            def exists(self):
                return self._exists

            def delete(self):
                if self.fail_delete:
                    raise RuntimeError("GCS delete permission denied")
                self._exists = False

        class MockBucket:
            def __init__(self):
                self.blobs = {}
                self.fail_next_upload = False
                self.fail_next_delete = False

            def blob(self, path):
                if path not in self.blobs:
                    b = MockBlob(path)
                    b.fail_upload = self.fail_next_upload
                    b.fail_delete = self.fail_next_delete
                    self.blobs[path] = b
                else:
                    self.blobs[path].fail_upload = self.fail_next_upload
                    self.blobs[path].fail_delete = self.fail_next_delete
                return self.blobs[path]

        mock_bucket = MockBucket()
        self.service.bucket = mock_bucket

        try:
            # 1. Storage upload failure must raise 500 STORAGE_UPLOAD_FAILED and NOT leave active file in Firestore
            mock_bucket.fail_next_upload = True
            with self.assertRaises(IdentityError) as ctx:
                self.service.upload_group_file(s1, act_id, grp_id, "fail.pdf", pdf_bytes)
            self.assertEqual(ctx.exception.status, 500)
            self.assertEqual(ctx.exception.code, "STORAGE_UPLOAD_FAILED")
            active_files = self.service.list_group_files(s1, act_id, grp_id)
            self.assertEqual(len(active_files), 0)

            # 2. Successful Storage upload must NOT store file bytes in _storage_blobs (prevent memory leak)
            mock_bucket.fail_next_upload = False
            up_res = self.service.upload_group_file(s1, act_id, grp_id, "success.pdf", pdf_bytes)
            f_id = up_res["file"]["id"]
            self.assertNotIn(f_id, self.service._storage_blobs)

            # 3. Download retrieves from bucket
            fetched_bytes, fname, mime, ftype = self.service.get_group_file(s1, f_id)
            self.assertEqual(fetched_bytes, pdf_bytes)
            self.assertEqual(fname, "success.pdf")
            self.assertNotIn(f_id, self.service._storage_blobs)

            # Cloud mode must not serve a transient memory copy if the bucket disappears.
            self.service._storage_blobs[f_id] = pdf_bytes
            self.service.bucket = None
            with self.assertRaises(IdentityError) as ctx:
                self.service.get_group_file(s1, f_id)
            self.assertEqual(ctx.exception.status, 503)
            self.assertEqual(ctx.exception.code, "STORAGE_UNAVAILABLE")
            self.service._storage_blobs.pop(f_id, None)
            self.service.bucket = mock_bucket

            # 4. Storage read failure when object missing from bucket
            blob_obj = mock_bucket.blobs[up_res["file"]["storage_path"]]
            blob_obj._exists = False
            with self.assertRaises(IdentityError) as ctx:
                self.service.get_group_file(s1, f_id)
            self.assertEqual(ctx.exception.status, 404)
            self.assertEqual(ctx.exception.code, "STORAGE_OBJECT_NOT_FOUND")

            # Restore blob for delete test
            blob_obj._exists = True

            # 5. Storage delete failure when object still exists must raise 500
            mock_bucket.fail_next_delete = True
            with self.assertRaises(IdentityError) as ctx:
                self.service.delete_group_file(s1, f_id)
            self.assertEqual(ctx.exception.status, 500)
            self.assertEqual(ctx.exception.code, "STORAGE_DELETE_FAILED")

            # Missing Cloud Storage must not mark Firestore metadata deleted.
            self.service.bucket = None
            with self.assertRaises(IdentityError) as ctx:
                self.service.delete_group_file(s1, f_id)
            self.assertEqual(ctx.exception.status, 503)
            self.assertEqual(ctx.exception.code, "STORAGE_UNAVAILABLE")
            file_doc = self.db.collection("inquiryFiles").document(f_id).get()
            self.assertEqual(file_doc.to_dict()["status"], "active")
            self.service.bucket = mock_bucket

            # 6. Successful delete removes object and marks deleted
            mock_bucket.fail_next_delete = False
            del_res = self.service.delete_group_file(s1, f_id)
            self.assertTrue(del_res["deleted"])
            self.assertFalse(blob_obj.exists())

        finally:
            self.service.bucket = None

    def test_pptx_rich_slide_images_and_formatting(self):
        """Verify PPTX slides extract embedded images as data URLs and formatted paragraph runs."""
        act = self.service.create_activity(
            self.teacher,
            {"class_id": self.class_id, "title": "그림 슬라이드 활동", "learning_goal": "그림 및 서식 파싱"}
        )
        act_id = act["id"]
        groups = self.service.auto_assign_groups(self.teacher, act_id, group_size=2, method="number")
        s1 = {"id": self.students[0]["id"], "role": "student", "name": self.students[0]["name"]}
        grp_id = groups[0]["id"]

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="png" ContentType="image/png"/>
  <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
  <Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
</Types>""")
            z.writestr("_rels/.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
</Relationships>""")
            z.writestr("ppt/presentation.xml", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst>
</p:presentation>""")
            z.writestr("ppt/_rels/presentation.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>
</Relationships>""")
            z.writestr("ppt/slides/_rels/slide1.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rImg1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/sample.png"/>
</Relationships>""")
            sample_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\rIDATx\x9cc`\x00\x00\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
            z.writestr("ppt/media/sample.png", sample_png)

            slide_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <p:cSld>
    <p:spTree>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="1" name="Title"/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
        <p:txBody><a:p><a:r><a:t>실험 관찰 결과</a:t></a:r></a:p></p:txBody>
      </p:sp>
      <p:sp>
        <p:nvSpPr><p:cNvPr id="2" name="Body"/></p:nvSpPr>
        <p:txBody>
          <a:p>
            <a:pPr algn="ctr"/>
            <a:r><a:rPr b="1"/><a:t>중요한 결론</a:t></a:r>
            <a:r><a:rPr i="1"/><a:t>: 물은 가열하면 증발합니다.</a:t></a:r>
          </a:p>
        </p:txBody>
      </p:sp>
      <p:pic>
        <p:blipFill><a:blip r:embed="rImg1"/></p:blipFill>
      </p:pic>
    </p:spTree>
  </p:cSld>
</p:sld>"""
            z.writestr("ppt/slides/slide1.xml", slide_xml)

        up = self.service.upload_group_file(s1, act_id, grp_id, "experiment.pptx", buf.getvalue())
        slides = self.service.get_group_file_slides(s1, up["file"]["id"])
        self.assertEqual(slides["total_slides"], 1)
        s = slides["slides"][0]
        self.assertEqual(s["title"], "실험 관찰 결과")

        rich = s.get("formatted_paragraphs", [])
        self.assertTrue(len(rich) > 0)
        self.assertEqual(rich[0]["align"], "center")
        self.assertEqual(len(rich[0]["runs"]), 2)
        self.assertTrue(rich[0]["runs"][0]["bold"])
        self.assertTrue(rich[0]["runs"][1]["italic"])

        imgs = s.get("images", [])
        self.assertEqual(len(imgs), 1)
        self.assertEqual(imgs[0]["mime"], "image/png")
        self.assertTrue(imgs[0]["data_url"].startswith("data:image/png;base64,"))

    def test_student_assigned_activity_listing_and_authorization(self):
        student1 = {"id": "st_01", "role": "student", "name": "강하늘"}
        student2 = {"id": "st_02", "role": "student", "name": "김바다"}

        def create(title, status=None):
            act = self.service.create_activity(self.teacher, {
                "class_id": self.class_id, "title": title, "learning_goal": "목표",
            })
            if status:
                self.service.set_activity_status(self.teacher, act["id"], status)
            return act

        def assign(act_id, student_ids):
            return self.service.manual_assign_groups(
                self.teacher,
                act_id,
                [{"name": "1모둠", "members": [{"student_id": s} for s in student_ids]}],
            )[0]["id"]

        main = create("진행 중 탐구", "in_progress")
        main_groups = self.service.auto_assign_groups(self.teacher, main["id"], group_size=2)
        self.assertTrue(any(m["student_id"] == "st_01" for g in main_groups for m in g["members"]))

        # A legacy duplicate link for the same activity must not duplicate a card.
        self.db.collection("inquiryGroupMembers").document("legacy_duplicate_st_01").set({
            "id": "legacy_duplicate_st_01",
            "group_id": main_groups[1]["id"],
            "activity_id": main["id"],
            "student_id": "st_01",
            "role": "기록자",
            "created_at": "2026-10-25T00:00:00Z",
            "updated_at": "2026-10-25T00:00:00Z",
        })

        other = create("다른 학생 탐구", "in_progress")
        assign(other["id"], ["st_02"])
        paused = create("일시 정지 탐구", "paused")
        assign(paused["id"], ["st_01"])
        finished = create("끝난 탐구", "finished")
        assign(finished["id"], ["st_01"])
        inactive_group_act = create("비활성 모둠 탐구", "in_progress")
        inactive_group = assign(inactive_group_act["id"], ["st_01"])
        self.db.collection("inquiryGroups").document(inactive_group).update({"status": "inactive"})
        deleted = create("삭제된 탐구", "in_progress")
        assign(deleted["id"], ["st_01"])
        self.service.delete_activity(self.teacher, deleted["id"])
        create("모둠 미배정 탐구", "in_progress")

        inactive_membership_act = create("비활성 멤버십 탐구", "in_progress")
        assign(inactive_membership_act["id"], ["st_03"])
        self.db.collection("classMemberships").document(f"{self.class_id}__st_03").update({"active": False})

        inactive_user_act = create("비활성 계정 탐구", "in_progress")
        assign(inactive_user_act["id"], ["st_04"])
        self.db.collection("students").document("st_04").update({"active": False})

        cards = self.service.list_student_activities(student1)
        self.assertEqual(
            [card["title"] for card in cards],
            ["진행 중 탐구", "일시 정지 탐구", "끝난 탐구"],
        )
        self.assertEqual([card["status"] for card in cards], ["in_progress", "paused", "finished"])
        self.assertEqual(len({card["id"] for card in cards}), 3)
        for card in cards:
            self.assertEqual(set(card.keys()), {"id", "class_id", "title", "status"})
            self.assertEqual(card["class_id"], self.class_id)
            self.assertNotIn("entry_code", card)
            self.assertNotIn("learning_goal", card)
            self.assertNotIn("groups", card)

        student2_cards = self.service.list_student_activities(student2)
        self.assertEqual({card["id"] for card in student2_cards}, {main["id"], other["id"]})
        self.assertNotIn(finished["id"], {card["id"] for card in student2_cards})
        self.assertEqual(
            [card["id"] for card in self.service.list_student_activities({"id": "st_03", "role": "student"})],
            [],
        )
        self.assertEqual(self.service.list_student_activities({"id": "st_99", "role": "student"}), [])

        for actor in (self.teacher, self.teacher_other, {"id": "st_02", "role": "teacher"}):
            with self.assertRaises(IdentityError) as ctx:
                self.service.list_student_activities(actor)
            self.assertEqual(ctx.exception.status, 403)
        with self.assertRaises(IdentityError) as ctx:
            self.service.list_student_activities({})
        self.assertEqual(ctx.exception.status, 401)
        with self.assertRaises(IdentityError) as ctx:
            self.service.list_student_activities({"id": "st_04", "role": "student"})
        self.assertEqual(ctx.exception.status, 403)

        # Inactive class hides every assignment, then restoration keeps the data.
        self.db.collection("classes").document(self.class_id).update({"active": False})
        self.assertEqual(self.service.list_student_activities(student1), [])
        self.db.collection("classes").document(self.class_id).update({"active": True})
        self.assertEqual(len(self.service.list_student_activities(student1)), 3)


class FirebaseInquiryHttpApiTests(unittest.TestCase):
    """Verify HTTP Server route dispatching for /api/inquiry/."""

    @classmethod
    def setUpClass(cls):
        from dataclasses import replace
        cls.db = FakeFirestore()
        cls.env = {
            "THINKGROW_ENV": "cloud",
            "GCLOUD_PROJECT": "synthetic-http-proj",
            "THINKGROW_PUBLIC_ORIGIN": "https://test.invalid",
            "THINKGROW_SERVICE_STATE": "active",
            "THINKGROW_ENGINE_ORIGIN": "https://engine.test.invalid",
        }
        os.environ["THINKGROW_ENGINE_ORIGIN"] = "https://engine.test.invalid"
        cls.settings = replace(Settings.load(cls.env), onboarding_required=False)
        cls.identity = FakeIdentityService(cls.db, cls.settings)

        # Seed teacher & class
        cls.teacher = {"id": "teacher_http", "role": "teacher", "name": "한선생"}
        cls.db.collection("teachers").document("teacher_http").set({"id": "teacher_http", "uid": "uid_http", "name": "한선생", "active": True})
        cls.db.collection("uidMappings").document("uid_http").set({
            "app_user_id": "teacher_http", "role": "teacher", "active": True,
        })
        cls.class_id = "class_http_1"
        cls.db.collection("classes").document(cls.class_id).set({
            "id": cls.class_id,
            "owner_id": "teacher_http",
            "name": "6학년 2반",
            "active": True,
        })
        cls.student = {"id": "st_http_1", "name": "김영희", "number": "1", "login": "yh01", "password": "pass123"}
        cls.db.collection("students").document("st_http_1").set({
            "id": "st_http_1",
            "name": "김영희",
            "login": "yh01",
            "password": "pass123",
            "active": True,
        })
        cls.db.collection("uidMappings").document("uid_st_http_1").set({
            "app_user_id": "st_http_1", "role": "student", "active": True,
        })
        cls.db.collection("classMemberships").document(f"{cls.class_id}__st_http_1").set({
            "class_id": cls.class_id,
            "student_id": "st_http_1",
            "number": "1",
            "active": True,
        })

        # Inject fake identity into cloud.api_server
        cls.teacher_cookie = "sess_teacher_http"
        cls.identity.sessions[cls.teacher_cookie] = cls.teacher
        cls.student = {"id": "st_http_1", "role": "student", "name": "학생1"}
        cls.student_cookie = "sess_student_http"
        cls.identity.sessions[cls.student_cookie] = cls.student

        cls.service = CloudInquiryService(cls.identity, storage_bucket=FakeStorageBucket())
        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            handler_for(cls.settings, identity_service=cls.identity, inquiry_service_override=cls.service),
        )
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)

    def _request(self, method, path, body=None, cookie=None, origin="https://test.invalid"):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        headers = {"Origin": origin}
        if body is not None:
            headers["Content-Type"] = "application/json"
            payload = json.dumps(body).encode("utf-8")
        else:
            payload = None
        if cookie:
            headers["Cookie"] = f"__session={cookie}"
        conn.request(method, path, payload, headers)
        res = conn.getresponse()
        data = res.read().decode("utf-8")
        conn.close()
        try:
            parsed = json.loads(data)
        except Exception:
            parsed = data
        return res.status, parsed

    def _request_raw(self, method, path, body_bytes=None, content_type=None, cookie=None, origin="https://test.invalid"):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        headers = {"Origin": origin}
        if content_type:
            headers["Content-Type"] = content_type
        if cookie:
            headers["Cookie"] = f"__session={cookie}"
        conn.request(method, path, body_bytes, headers)
        res = conn.getresponse()
        data = res.read()
        res_headers = {k.lower(): v for k, v in res.getheaders()}
        conn.close()
        return res.status, data, res_headers

    def test_http_route_contract_auth_and_origin(self):
        status, data = self._request("GET", "/api/inquiry/activities")
        self.assertEqual(status, 401, data)

        status, body, headers = self._request_raw(
            "POST", "/api/inquiry/activity-create", b"{}", "application/json",
            cookie=self.teacher_cookie, origin="https://untrusted.invalid")
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(body).get("code"), "ORIGIN_REJECTED")
        self.assertEqual(headers.get("cache-control"), "no-store")

    def test_http_01_activity_crud_and_code_info(self):
        # 1. Create activity via POST /api/inquiry/activity-create
        status, act = self._request("POST", "/api/inquiry/activity-create", {
            "class_id": self.class_id,
            "title": "HTTP 모둠 탐구실",
            "learning_goal": "HTTP 통신을 통한 협동 탐구를 검증한다.",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 201)
        self.assertIn("id", act)
        code = act["entry_code"]

        # 2. Get public code info via GET /api/inquiry/code-info?code=...
        status, info = self._request("GET", f"/api/inquiry/code-info?code={code}")
        self.assertEqual(status, 200)
        self.assertEqual(info["title"], "HTTP 모둠 탐구실")
        self.assertTrue(info["requires_login"])

        # 3. Join with student credentials via POST /api/inquiry/join
        status, join_res = self._request("POST", "/api/inquiry/join", {
            "code": code,
            "login": "yh01",
            "password": "pass123",
        })
        self.assertEqual(status, 200)
        self.assertFalse(join_res["requires_login"])

        # 4. Status change via POST /api/inquiry/activity-status
        status, st_res = self._request("POST", "/api/inquiry/activity-status", {
            "activity_id": act["id"],
            "status": "in_progress",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertEqual(st_res["status"], "in_progress")

        # 5. Get activity detail via GET /api/inquiry/activity?id=...
        status, detail = self._request("GET", f"/api/inquiry/activity?id={act['id']}", cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertEqual(detail["status"], "in_progress")

    def test_http_03_student_activities_and_tampered_entry(self):
        act = self.service.create_activity(self.teacher, {
            "class_id": self.class_id, "title": "학생 홈 탐구", "learning_goal": "목표",
        })
        self.service.set_activity_status(self.teacher, act["id"], "in_progress")
        self.service.manual_assign_groups(
            self.teacher, act["id"],
            [{"name": "1모둠", "members": [{"student_id": "st_http_1"}]}],
        )
        unassigned = self.service.create_activity(self.teacher, {
            "class_id": self.class_id, "title": "미배정 탐구", "learning_goal": "목표",
        })

        status, data = self._request(
            "GET", "/api/inquiry/student-activities", cookie=self.student_cookie
        )
        self.assertEqual(status, 200, data)
        card = next(item for item in data["activities"] if item["id"] == act["id"])
        self.assertEqual(set(card.keys()), {"id", "class_id", "title", "status"})
        self.assertEqual(card["status"], "in_progress")
        self.assertNotIn("entry_code", card)

        status, data = self._request(
            "GET", "/api/inquiry/student-activities", cookie=self.teacher_cookie
        )
        self.assertEqual(status, 403, data)
        status, data = self._request("GET", "/api/inquiry/student-activities")
        self.assertEqual(status, 401, data)

        # Tampered activity_id cannot open a workspace without an assignment.
        status, data = self._request(
            "GET", f"/api/inquiry/workspace?activity_id={unassigned['id']}",
            cookie=self.student_cookie,
        )
        self.assertEqual(status, 403, data)

    def test_http_02_group_workspace_and_sync_flow(self):        # 1. Classes & Roster
        status, classes = self._request("GET", "/api/inquiry/classes", cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(classes), 1)

        status, roster = self._request("GET", f"/api/inquiry/class-students?class_id={self.class_id}", cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(roster), 1)

        # 2. Create activity & auto assign groups
        status, act = self._request("POST", "/api/inquiry/activity-create", {
            "class_id": self.class_id,
            "title": "동기화 및 관제 종합 테스트",
            "learning_goal": "HTTP 엔드포인트 전 구간을 검증한다.",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 201)
        act_id = act["id"]

        status, groups = self._request("POST", "/api/inquiry/groups-auto", {
            "activity_id": act_id,
            "group_size": 2,
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(groups), 1)
        grp_id = groups[0]["id"]

        # 3. Get workspace as teacher
        status, ws = self._request("GET", f"/api/inquiry/workspace?activity_id={act_id}&group_id={grp_id}", cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertIn("shared_notes", ws)
        self.assertEqual(ws["shared_notes"]["version"], 1)

        # 4. Add idea card via POST /api/inquiry/card-add
        status, card_res = self._request("POST", "/api/inquiry/card-add", {
            "activity_id": act_id,
            "group_id": grp_id,
            "text": "새로운 관찰 카드",
            "category": "발견",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 201)
        self.assertEqual(card_res["version"], 2)

        # 5. Sync shared notes via POST /api/inquiry/notes-sync
        status, sync_ok = self._request("POST", "/api/inquiry/notes-sync", {
            "activity_id": act_id,
            "group_id": grp_id,
            "expected_version": 2,
            "conclusion": "모둠 합의 결론 저장",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertEqual(sync_ok["version"], 3)

        # 6. Optimistic lock collision (expected_version=1 vs current 3) -> 409 Conflict
        status, sync_conflict = self._request("POST", "/api/inquiry/notes-sync", {
            "activity_id": act_id,
            "group_id": grp_id,
            "expected_version": 1,
            "conclusion": "충돌 결론",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 409)
        self.assertTrue(sync_conflict.get("conflict"))
        self.assertEqual(sync_conflict["current_version"], 3)

        # 7. Update group reflection via POST /api/inquiry/reflection-update
        status, ref_res = self._request("POST", "/api/inquiry/reflection-update", {
            "activity_id": act_id,
            "group_id": grp_id,
            "collaboration_praise": "소통이 원활함",
            "evidence_used": "측정 데이터 3회",
            "next_improvements": "시간 분배",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertTrue(ref_res["saved"])

        # 8. Save teacher note via POST /api/inquiry/teacher-note-save
        status, note_res = self._request("POST", "/api/inquiry/teacher-note-save", {
            "activity_id": act_id,
            "group_id": grp_id,
            "note": "우수한 협력 태도",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertTrue(note_res["saved"])

        # 9. Get activity summary via GET /api/inquiry/summary?activity_id=...
        status, summary = self._request("GET", f"/api/inquiry/summary?activity_id={act_id}", cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertEqual(summary["activity"]["id"], act_id)
        self.assertEqual(len(summary["groups"]), 1)
        self.assertEqual(summary["groups"][0]["teacher_note"], "우수한 협력 태도")
        self.assertEqual(summary["groups"][0]["reflection"]["collaboration_praise"], "소통이 원활함")

        # 10. Fetch group history via GET /api/inquiry/groups-history?activity_id=...
        status, history_res = self._request("GET", f"/api/inquiry/groups-history?activity_id={act_id}", cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        self.assertIsInstance(history_res, list)

        # 11. Trigger group restore via POST /api/inquiry/groups-restore
        if history_res:
            hist_id = history_res[0]["id"]
            status, restore_res = self._request("POST", "/api/inquiry/groups-restore", {
                "activity_id": act_id,
                "history_id": hist_id,
            }, cookie=self.teacher_cookie)
            self.assertEqual(status, 200)
            self.assertIsInstance(restore_res, list)

    def test_mission_submission_and_teacher_evaluation_workflow(self):
        # 1. Teacher creates activity with quiz mission
        status, act = self._request("POST", "/api/inquiry/activity-create", {
            "class_id": self.class_id,
            "title": "협력 미션 검증 활동",
            "learning_goal": "미션 답안 제출과 교사 채점 흐름 검증",
            "mission_config": {"type": "quiz", "title": "탐구 퀴즈 미션"},
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 201)
        act_id = act["id"]

        status, groups = self._request("POST", "/api/inquiry/groups-auto", {
            "activity_id": act_id,
            "group_size": 2,
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        grp_id = groups[0]["id"]

        # 2. Student submits consensus answer and self-reported score
        # Note: student attempts to claim score=100 unilaterally!
        status, student_sync = self._request("POST", "/api/inquiry/notes-sync", {
            "activity_id": act_id,
            "group_id": grp_id,
            "mission_progress": {
                "status": "submitted",
                "submission_type": "quiz",
                "consensus_answer": "빛은 직진하여 그림자를 만든다.",
                "strategy_note": "모둠 합의 답안: 빛은 직진하여 그림자를 만든다.",
                "self_reported_score": 90,
                "score": 100,  # Forgery attempt: student should not be able to set official score
            },
        }, cookie=self.student_cookie)
        self.assertEqual(status, 200)
        mp = student_sync["shared_notes"]["mission_progress"]
        self.assertEqual(mp["status"], "submitted")
        self.assertEqual(mp["consensus_answer"], "빛은 직진하여 그림자를 만든다.")
        self.assertEqual(mp["self_reported_score"], 90)
        self.assertIsNone(mp.get("score"), "Student must not be allowed to forge official score")

        # 3. Teacher inspects activity summary and sees submitted answer and self-reported score
        status, summary = self._request("GET", f"/api/inquiry/summary?activity_id={act_id}", cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        ns = summary["groups"][0]["notes_summary"]
        self.assertEqual(ns["mission_status"], "submitted")
        self.assertEqual(ns["consensus_answer"], "빛은 직진하여 그림자를 만든다.")
        self.assertEqual(ns["self_reported_score"], 90)
        self.assertIsNone(ns["mission_score"])

        # 4. Teacher grades and approves the mission
        status, teacher_eval = self._request("POST", "/api/inquiry/notes-sync", {
            "activity_id": act_id,
            "group_id": grp_id,
            "mission_progress": {
                "score": 95,
                "status": "done",
                "teacher_feedback": "근거 설명이 훌륭함",
            },
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        t_mp = teacher_eval["shared_notes"]["mission_progress"]
        self.assertEqual(t_mp["score"], 95)
        self.assertEqual(t_mp["status"], "done")
        self.assertEqual(t_mp["teacher_feedback"], "근거 설명이 훌륭함")

        # 5. Verify that summary reflects official score
        status, summary2 = self._request("GET", f"/api/inquiry/summary?activity_id={act_id}", cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        ns2 = summary2["groups"][0]["notes_summary"]
        self.assertEqual(ns2["mission_status"], "done")
        self.assertEqual(ns2["mission_score"], 95)
        self.assertEqual(ns2["self_reported_score"], 90)

        # 6. Student makes another update (e.g. conclusion) - teacher's official score must not be erased
        status, student_sync2 = self._request("POST", "/api/inquiry/notes-sync", {
            "activity_id": act_id,
            "group_id": grp_id,
            "conclusion": "최종 모둠 결론 작성",
            "mission_progress": {
                "status": "submitted",
                "consensus_answer": "빛의 직진성에 의한 그림자 형성",
            },
        }, cookie=self.student_cookie)
        self.assertEqual(status, 200)
        mp2 = student_sync2["shared_notes"]["mission_progress"]
        self.assertEqual(mp2["score"], 95, "Official teacher score must be preserved on student update")

    def test_10_score_range_validation_rejection(self):
        status, act = self._request("POST", "/api/inquiry/activity-create", {
            "class_id": self.class_id,
            "title": "점수 검증 활동",
            "learning_goal": "점수 범위 제한 검증",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 201)
        act_id = act["id"]

        status, groups = self._request("POST", "/api/inquiry/groups-auto", {
            "activity_id": act_id,
            "group_size": 2,
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        grp_id = groups[0]["id"]

        # 1. Teacher attempts score > 100 -> rejected with 400
        status, high_res = self._request("POST", "/api/inquiry/notes-sync", {
            "activity_id": act_id,
            "group_id": grp_id,
            "mission_progress": {"score": 150},
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 400)
        self.assertIn("0에서 100 사이", high_res.get("error", ""))

        # 2. Teacher attempts score < 0 -> rejected with 400
        status, neg_res = self._request("POST", "/api/inquiry/notes-sync", {
            "activity_id": act_id,
            "group_id": grp_id,
            "mission_progress": {"score": -5},
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 400)

        # 3. Student attempts self_reported_score > 100 -> rejected with 400
        status, s_high = self._request("POST", "/api/inquiry/notes-sync", {
            "activity_id": act_id,
            "group_id": grp_id,
            "mission_progress": {"self_reported_score": 120},
        }, cookie=self.student_cookie)
        self.assertEqual(status, 400)

    def test_11_cross_activity_and_foreign_group_tampering(self):
        status, act1 = self._request("POST", "/api/inquiry/activity-create", {
            "class_id": self.class_id, "title": "활동 1", "learning_goal": "목표 1",
        }, cookie=self.teacher_cookie)
        status, act2 = self._request("POST", "/api/inquiry/activity-create", {
            "class_id": self.class_id, "title": "활동 2", "learning_goal": "목표 2",
        }, cookie=self.teacher_cookie)
        status, groups1 = self._request("POST", "/api/inquiry/groups-auto", {"activity_id": act1["id"], "group_size": 2}, cookie=self.teacher_cookie)
        status, groups2 = self._request("POST", "/api/inquiry/groups-auto", {"activity_id": act2["id"], "group_size": 2}, cookie=self.teacher_cookie)

        # Attempt to sync notes for act1 using group from act2 -> 404 rejected
        status, res = self._request("POST", "/api/inquiry/notes-sync", {
            "activity_id": act1["id"],
            "group_id": groups2[0]["id"],
            "conclusion": "조작 시도",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 404)

        # Manual assign with a foreign student ID not in this class -> 403 rejected
        status, res = self._request("POST", "/api/inquiry/groups-manual", {
            "activity_id": act1["id"],
            "groups": [
                {"name": "1조", "members": [{"student_id": "outsider_student", "role": "진행자"}]}
            ]
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 403)

    def test_12_game_launch_verification_and_fallback(self):
        status, act = self._request("POST", "/api/inquiry/activity-create", {
            "class_id": self.class_id,
            "title": "연계 게임 미션 활동",
            "learning_goal": "분수 연산 게임 협동",
            "mission_config": {"type": "game", "game_id": "fraction_blitz", "title": "분수 스피드"},
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 201)
        act_id = act["id"]
        status, groups = self._request("POST", "/api/inquiry/groups-auto", {"activity_id": act_id, "group_size": 2}, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)

        # 1. Enrolled student calls game-launch -> verified: True
        status, launch_res = self._request("GET", f"/api/inquiry/game-launch?activity_id={act_id}&game_id=fraction_blitz", cookie=self.student_cookie)
        self.assertEqual(status, 200)
        self.assertTrue(launch_res["verified"])
        self.assertEqual(launch_res["game_id"], "fraction_blitz")
        self.assertEqual(launch_res["room_mode"], "shared_class")
        self.assertIsNotNone(launch_res["group_name"])
        self.assertFalse(launch_res["is_running"])
        self.assertIsNone(launch_res["room_code"])

        # 2. Student tampers with mismatched game_id -> rejected with 400
        status, tamper_res = self._request("GET", f"/api/inquiry/game-launch?activity_id={act_id}&game_id=word_match", cookie=self.student_cookie)
        self.assertEqual(status, 400)

        # 3. Non-member / unassigned caller -> rejected with 403
        outsider_cookie = "sess_outsider_http"
        self.identity.sessions[outsider_cookie] = {"id": "outsider_s", "role": "student", "name": "외부학생"}
        status, outsider_res = self._request("GET", f"/api/inquiry/game-launch?activity_id={act_id}&game_id=fraction_blitz", cookie=outsider_cookie)
        self.assertEqual(status, 403)

    def test_13_inquiry_game_entry_and_retired_engine_ticket(self):
        # 1. A new inquiry mission cannot link one of the removed engine games (GAME-V15).
        status, refused = self._request("POST", "/api/inquiry/activity-create", {
            "class_id": self.class_id,
            "title": "도넛 물리 엔진 협력 탐구",
            "learning_goal": "모둠 협력으로 물리 엔진 미션을 달성한다.",
            "mission_config": {"type": "game", "game_id": "donut", "title": "도넛 탐험"},
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 400)
        self.assertEqual(refused.get("code"), "ENGINE_GAME_RETIRED")

        # An activity made before the change still holds donut as its mission.
        status, act = self._request("POST", "/api/inquiry/activity-create", {
            "class_id": self.class_id,
            "title": "도넛 물리 엔진 협력 탐구",
            "learning_goal": "모둠 협력으로 물리 엔진 미션을 달성한다.",
            "mission_config": {"type": "game", "game_id": "fraction_blitz", "title": "분수 탐험"},
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 201)
        act_id = act["id"]
        self.db.collection("inquiryActivities").document(act_id).update(
            {"mission_config": {"type": "game", "game_id": "donut", "title": "도넛 탐험"}})

        status, groups = self._request("POST", "/api/inquiry/groups-auto", {
            "activity_id": act_id,
            "group_size": 2,
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)

        # 2. Teacher starts game room
        now_iso = datetime.now(timezone.utc).isoformat()
        self.db.collection("gameScopes").document("donut").set({
            "game_id": "donut",
            "class_id": self.class_id,
            "teacher_id": "teacher_http",
            "updated_at": now_iso,
        })
        self.db.collection("gameRooms").document(f"donut__{self.class_id}").set({
            "game_id": "donut",
            "class_id": self.class_id,
            "teacher_id": "teacher_http",
            "run_id": "run_http_donut_01",
            "status": "running",
            "room_code": "5678",
            "participants": {},
            "updated_at": now_iso,
        })

        # 3. The student's inquiry game-launch for that older activity is refused with a clear code,
        #    even with an old engine room still marked running.
        status, launch = self._request(
            "GET",
            f"/api/inquiry/game-launch?activity_id={act_id}&game_id=donut",
            cookie=self.student_cookie,
        )
        self.assertEqual(status, 409)
        self.assertEqual(launch.get("code"), "ENGINE_GAME_RETIRED")

        # 4. The five engine games were removed from the online image (GAME-V15): the old
        #    engine-ticket route answers 409 ENGINE_GAME_RETIRED for them, joined or not.
        status, retired = self._request(
            "POST",
            "/api/games/donut/engine-ticket",
            {"class_id": self.class_id},
            cookie=self.student_cookie,
        )
        self.assertEqual(status, 409)
        self.assertEqual(retired.get("code"), "ENGINE_GAME_RETIRED")

    def test_14_http_file_submission_presentation_and_security(self):
        status, act = self._request("POST", "/api/inquiry/activity-create", {
            "class_id": self.class_id,
            "title": "HTTP 파일 제출 및 발표 활동",
            "learning_goal": "HTTP 통신 상의 파일 업로드, 다운로드, 슬라이드 발표 검증",
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 201)
        act_id = act["id"]

        status, groups = self._request("POST", "/api/inquiry/groups-auto", {
            "activity_id": act_id,
            "group_size": 2,
        }, cookie=self.teacher_cookie)
        self.assertEqual(status, 200)
        grp_id = groups[0]["id"]

        pdf_bytes = make_test_pdf("HTTP 테스트 PDF")
        pptx_bytes = make_test_pptx(title="HTTP 발표 슬라이드", paragraphs=["핵심 1", "핵심 2"], notes="노트 1")

        # 1. Reject .ppt via HTTP
        status, ppt_err = self._request("POST", "/api/inquiry/file-upload", {
            "activity_id": act_id,
            "group_id": grp_id,
            "filename": "old.ppt",
            "file_base64": base64.b64encode(b"old").decode("ascii"),
        }, cookie=self.student_cookie)
        self.assertEqual(status, 400)
        self.assertEqual(ppt_err.get("code"), "PPT_NOT_SUPPORTED")
        self.assertIn("다른 이름으로 저장", ppt_err.get("error", ""))

        # 2. Raw binary streaming upload for PDF
        path = f"/api/inquiry/file-upload?activity_id={act_id}&group_id={grp_id}&filename=test_doc.pdf"
        status, data, _ = self._request_raw("POST", path, body_bytes=pdf_bytes, content_type="application/pdf", cookie=self.student_cookie)
        self.assertEqual(status, 201)
        pdf_meta = json.loads(data.decode("utf-8"))["file"]
        pdf_id = pdf_meta["id"]
        self.assertEqual(pdf_meta["file_name"], "test_doc.pdf")
        self.assertEqual(pdf_meta["file_type"], "pdf")

        # 3. Base64 JSON upload for PPTX
        status, pptx_res = self._request("POST", "/api/inquiry/file-upload", {
            "activity_id": act_id,
            "group_id": grp_id,
            "filename": "presentation.pptx",
            "file_base64": base64.b64encode(pptx_bytes).decode("ascii"),
        }, cookie=self.student_cookie)
        self.assertEqual(status, 201)
        pptx_id = pptx_res["file"]["id"]
        self.assertEqual(pptx_res["file"]["file_name"], "presentation.pptx")
        self.assertEqual(pptx_res["file"]["file_type"], "pptx")

        # 4. List files via GET /api/inquiry/files
        status, res = self._request("GET", f"/api/inquiry/files?activity_id={act_id}", cookie=self.student_cookie)
        self.assertEqual(status, 200)
        files = res.get("files", []) if isinstance(res, dict) else res
        self.assertEqual(len(files), 2)

        # 5. Get slides via GET /api/inquiry/file-slides
        status, slides = self._request("GET", f"/api/inquiry/file-slides?file_id={pptx_id}", cookie=self.student_cookie)
        self.assertEqual(status, 200)
        self.assertEqual(slides["total_slides"], 1)
        self.assertEqual(slides["slides"][0]["title"], "HTTP 발표 슬라이드")
        self.assertEqual(slides["slides"][0]["notes"], "노트 1")

        # 6. Download inline (for viewer iframe) with CSP security headers
        status, dl_data, dl_headers = self._request_raw("GET", f"/api/inquiry/file-download?file_id={pdf_id}", cookie=self.student_cookie)
        self.assertEqual(status, 200)
        self.assertEqual(dl_data[:5], b"%PDF-")
        self.assertEqual(dl_headers.get("content-type"), "application/pdf")
        self.assertEqual(dl_headers.get("x-content-type-options"), "nosniff")
        self.assertIn("default-src 'none'", dl_headers.get("content-security-policy", ""))
        self.assertIn("inline", dl_headers.get("content-disposition", ""))

        # 7. Download attachment with download=1
        status, dl_att, att_headers = self._request_raw("GET", f"/api/inquiry/file-download?file_id={pdf_id}&download=1", cookie=self.student_cookie)
        self.assertEqual(status, 200)
        self.assertIn("attachment", att_headers.get("content-disposition", ""))

        # 8. Unassigned outsider student attempt -> 403 ACCESS_DENIED
        outsider_cookie = "sess_outsider_files"
        self.identity.sessions[outsider_cookie] = {"id": "outsider_files", "role": "student", "name": "타학생"}
        status, denied = self._request("GET", f"/api/inquiry/file-slides?file_id={pptx_id}", cookie=outsider_cookie)
        self.assertEqual(status, 403)

        # 9. Delete file via POST /api/inquiry/file-delete
        status, del_res = self._request("POST", "/api/inquiry/file-delete", {"file_id": pdf_id}, cookie=self.student_cookie)
        self.assertEqual(status, 200)
        self.assertTrue(del_res["deleted"])

        # File list should now have 1 file
        status, res_after = self._request("GET", f"/api/inquiry/files?activity_id={act_id}", cookie=self.student_cookie)
        self.assertEqual(status, 200)
        files_after = res_after.get("files", []) if isinstance(res_after, dict) else res_after
        self.assertEqual(len(files_after), 1)


if __name__ == "__main__":
    unittest.main()

