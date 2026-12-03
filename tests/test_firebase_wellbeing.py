"""Synthetic emulator tests for B13 emotional check-in and support follow-up.

Safety & Scope
--------------
* Runs only against the local ``demo-think-grow`` Auth+Firestore emulators.
  A normal ``python -m unittest`` run skips this module entirely.
* Every teacher, class, student, guardian link, check-in, support case and
  guardian summary is synthetic. No production account, student record, key or
  certificate is used, and no deployment, push or real-data mutation happens.
* The tests assert the approved contract: fixed emotion choices only, no
  diagnosis/risk score/automatic alert, homeroom owner plus explicit support
  grants only, teacher-authored guardian summaries, and 30-day post-semester
  deletion or immediate owner deletion.
"""
import json
import os
import secrets
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from pathlib import Path
from types import SimpleNamespace

from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings
from cloud.identity import _digest, _email_key

ROOT = Path(__file__).resolve().parents[1]
EMULATOR_VARIABLES = ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST")
KST = timezone(timedelta(hours=9))


def _emulator_settings():
    if not all(os.environ.get(name) for name in EMULATOR_VARIABLES):
        return None
    try:
        settings = Settings.load()
    except ValueError:
        return None
    if settings.mode != "emulator" or settings.project_id != "demo-think-grow":
        return None
    return settings


EMULATOR_SETTINGS = _emulator_settings()
EMULATOR_REASON = (
    "B13 wellbeing tests need the demo Auth+Firestore emulators "
    "(FIREBASE_AUTH_EMULATOR_HOST and FIRESTORE_EMULATOR_HOST with demo-think-grow)"
)


def _today():
    return datetime.now(KST).date()


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class FirebaseWellbeingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = EMULATOR_SETTINGS
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=5)

    def setUp(self):
        self.teachers = []
        self.students = []
        self.addCleanup(self._cleanup)

    # ------------------------------------------------------------------ helpers
    def call(self, path, method="GET", payload=None, cookie=None, origin=None):
        headers = {}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Origin"] = self.settings.public_origin if origin is None else origin
        if cookie:
            headers["Cookie"] = "__session=" + cookie
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=45) as response:
                return response.status, self._json(response.read()), response.headers
        except urllib.error.HTTPError as error:
            return error.code, self._json(error.read()), error.headers

    @staticmethod
    def _json(body):
        try:
            return json.loads(body)
        except (ValueError, UnicodeDecodeError):
            return {}

    @staticmethod
    def _cookie(headers):
        cookie = SimpleCookie()
        cookie.load(headers.get("Set-Cookie", ""))
        return cookie["__session"].value if "__session" in cookie else ""

    @staticmethod
    def _query(**values):
        return "?" + urllib.parse.urlencode({key: value for key, value in values.items() if value != ""})

    def register_teacher(self, label):
        email = f"{label}-{uuid.uuid4().hex}@example.invalid"
        password = "Synthetic-Password-" + secrets.token_urlsafe(9) + "!"
        status, data, _ = self.call("/api/essay/register", "POST",
                                    {"name": f"합성 {label}", "login": email, "password": password})
        self.assertEqual(status, 201, data)
        teacher = {"email": email, "password": password, "id": data["id"], "cookie": ""}
        self.teachers.append(teacher)
        status, data, headers = self.call("/api/essay/login", "POST",
                                          {"login": email, "password": password})
        self.assertEqual(status, 200, data)
        cookie = self._cookie(headers)
        self.assertTrue(cookie, "teacher login must set an __session cookie")
        teacher["cookie"] = cookie
        return teacher

    def create_class(self, teacher, name="합성 4학년 1반"):
        status, data, _ = self.call("/api/essay/class", "POST",
                                    {"name": name, "grade": "4", "section": "1"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def create_student(self, teacher, class_id, name="합성 학생", number="01"):
        status, data, _ = self.call("/api/essay/student", "POST",
                                    {"class_id": class_id, "name": name, "number": number},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        status, login, headers = self.call("/api/essay/login", "POST",
                                           {"login": data["login"], "password": data["code"]})
        self.assertEqual(status, 200, login)
        cookie = self._cookie(headers)
        self.assertTrue(cookie)
        record = {"id": data["id"], "login": data["login"], "code": data["code"],
                  "cookie": cookie, "name": name}
        self.students.append(record)
        return record

    def classroom(self, students=2):
        teacher = self.register_teacher("wellbeing")
        room = self.create_class(teacher)
        roster = [self.create_student(teacher, room["id"], name=f"합성 학생 {index + 1}",
                                      number=f"{index + 1:02d}") for index in range(students)]
        return teacher, room["id"], roster

    def state(self, actor, class_id):
        status, data, _ = self.call("/api/essay/wellbeing-state" + self._query(class_id=class_id),
                                    cookie=actor["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def detail(self, actor, class_id, student_id):
        return self.call("/api/essay/wellbeing-student" +
                         self._query(class_id=class_id, student_id=student_id),
                         cookie=actor["cookie"])

    def checkin(self, student, class_id, emotion="good", memo=""):
        return self.call("/api/essay/wellbeing-checkin-save", "POST",
                         {"class_id": class_id, "emotion": emotion, "memo": memo},
                         cookie=student["cookie"])

    def flag(self, teacher, class_id, checkin_id, needs_attention=True, note=""):
        return self.call("/api/essay/wellbeing-flag", "POST", {
            "class_id": class_id, "checkin_id": checkin_id,
            "needs_attention": needs_attention, "note": note,
        }, cookie=teacher["cookie"])

    def case(self, teacher, class_id, student_id, expected=0, **extra):
        payload = {
            "class_id": class_id, "student_id": student_id, "status": "open",
            "support_type": "monitoring", "summary": "쉬는 시간에 이야기를 나눔",
            "next_step": "다음 주에 다시 확인", "follow_up_date": "",
            "expected_revision": expected,
        }
        payload.update(extra)
        return self.call("/api/essay/wellbeing-case-save", "POST", payload,
                         cookie=teacher["cookie"])

    def grant(self, teacher, class_id, action="add", login="", teacher_id=""):
        payload = {"class_id": class_id, "action": action}
        if login:
            payload["login"] = login
        if teacher_id:
            payload["teacher_id"] = teacher_id
        return self.call("/api/essay/wellbeing-grant-save", "POST", payload,
                         cookie=teacher["cookie"])

    def settings_save(self, teacher, class_id, semester_end, expected=0):
        return self.call("/api/essay/wellbeing-settings-save", "POST", {
            "class_id": class_id, "semester_end": semester_end,
            "expected_revision": expected,
        }, cookie=teacher["cookie"])

    def admin(self):
        from cloud.identity import IdentityService
        return IdentityService(self.settings)

    def guardian_link(self, teacher, class_id, student_id, *, revision="rev-1"):
        """Insert a synthetic, already-approved guardian link for home() checks."""
        guardian_uid = "synthetic-guardian-" + uuid.uuid4().hex
        link_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        self.admin().db.collection("guardianLinks").document(link_id).set({
            "id": link_id, "guardian_uid": guardian_uid,
            "guardian_email": "guardian-" + uuid.uuid4().hex[:8] + "@example.invalid",
            "guardian_name": "합성 보호자", "class_id": class_id,
            "student_id": student_id, "teacher_id": teacher["id"],
            "status": "active", "link_revision": revision,
            "requested_at": now, "created_at": now, "updated_at": now,
        })
        return link_id, guardian_uid

    def publish_summary(self, teacher, class_id, student_id, link_id, **extra):
        today = _today()
        payload = {
            "class_id": class_id, "student_id": student_id,
            "guardian_link_id": link_id,
            "period_start": (today - timedelta(days=6)).isoformat(),
            "period_end": today.isoformat(),
            "summary": "가정에서 함께 이야기할 수 있는 지원 내용을 안내드립니다.",
            "confirmed": True,
        }
        payload.update(extra)
        return self.call("/api/essay/guardian/wellbeing-summary", "POST", payload,
                         cookie=teacher["cookie"])

    # -------------------------------------------------------------------- tests
    def test_student_fixed_emotion_optional_memo_and_same_day_upsert(self):
        teacher, class_id, roster = self.classroom(2)
        first, second = roster

        initial = self.state(first, class_id)
        self.assertEqual(initial["role"], "student")
        self.assertIsNone(initial["today"])
        self.assertEqual(initial["history"], [])
        self.assertTrue(initial["can_checkin"])

        status, data, _ = self.checkin(first, class_id, "good", "오늘은 발표가 조금 긴장됐어요")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["state"]["today"]["emotion"], "good")
        self.assertEqual(data["state"]["today"]["memo"], "오늘은 발표가 조금 긴장됐어요")

        status, data, _ = self.checkin(first, class_id, "tired", "")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["state"]["today"]["emotion"], "tired")
        self.assertEqual(data["state"]["today"]["memo"], "")
        self.assertEqual(len(data["state"]["history"]), 1)

        rows = list(self.admin().db.collection("wellbeingCheckins").where(
            "class_id", "==", class_id).stream())
        self.assertEqual(len(rows), 1, "one student must have one check-in per KST day")

        status, data, _ = self.checkin(first, class_id, "angry", "")
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "WELLBEING_EMOTION_REQUIRED")
        status, data, _ = self.checkin(first, class_id, "good", "가" * 201)
        self.assertEqual(status, 400, data)
        status, data, _ = self.checkin(first, class_id, "good", "가" * 200)
        self.assertEqual(status, 200, data)

        other = self.state(second, class_id)
        self.assertIsNone(other["today"])
        self.assertEqual(other["history"], [])
        self.assertNotIn("발표", json.dumps(other, ensure_ascii=False))

        teacher_state = self.state(teacher, class_id)
        self.assertEqual(len(teacher_state["students"]), 2)
        latest = {row["student_id"]: row["latest"] for row in teacher_state["students"]}
        self.assertEqual(latest[first["id"]]["emotion"], "good")
        self.assertIsNone(latest[second["id"]])

        status, detail, _ = self.detail(teacher, class_id, first["id"])
        self.assertEqual(status, 200, detail)
        self.assertEqual(detail["student"]["student_id"], first["id"])
        self.assertEqual(len(detail["checkins"]), 1)
        self.assertIn("가" * 200, detail["checkins"][0]["memo"])

    def test_checkin_rejects_foreign_class_teacher_and_anonymous(self):
        teacher, class_id, roster = self.classroom(1)
        first = roster[0]
        other_teacher = self.register_teacher("wellbeing-other")
        other_class = self.create_class(other_teacher, "합성 다른 반")
        outsider = self.create_student(other_teacher, other_class["id"], name="합성 다른 학생")

        status, data, _ = self.checkin(outsider, class_id, "good", "")
        self.assertEqual(status, 403, data)
        status, data, _ = self.checkin(teacher, class_id, "good", "")
        self.assertEqual(status, 403, data)
        status, data, _ = self.call("/api/essay/wellbeing-checkin-save", "POST",
                                    {"class_id": class_id, "emotion": "good", "memo": ""})
        self.assertEqual(status, 401, data)
        status, data, _ = self.checkin(first, class_id, "good", "")
        self.assertEqual(status, 200, data)
        status, data, _ = self.checkin(first, class_id, "good", "", )
        # The origin gate is shared with every learning write.
        status, data, _ = self.call("/api/essay/wellbeing-checkin-save", "POST",
                                    {"class_id": class_id, "emotion": "good", "memo": ""},
                                    cookie=first["cookie"], origin="https://foreign.invalid")
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "ORIGIN_REJECTED")

    def test_support_grant_is_explicit_separate_and_revocable(self):
        teacher, class_id, roster = self.classroom(2)
        first, second = roster
        support = self.register_teacher("wellbeing-support")

        status, data, _ = self.call("/api/essay/wellbeing-state" + self._query(class_id=class_id),
                                    cookie=support["cookie"])
        self.assertEqual(status, 403, data)
        status, data, _ = self.call("/api/essay/wellbeing-classes", cookie=support["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(data["classes"], [])

        self.assertEqual(self.checkin(first, class_id, "tired", "지원 담당자 확인용")[0], 200)
        status, data, _ = self.grant(teacher, class_id, login=support["email"])
        self.assertEqual(status, 200, data)
        self.assertEqual(data["status"], "added")
        self.assertEqual(len(data["grants"]), 1)
        self.assertEqual(data["grants"][0]["teacher_id"], support["id"])

        broad = list(self.admin().db.collection("classTeacherGrants").where(
            "class_id", "==", class_id).stream())
        self.assertEqual(broad, [], "support access must not widen the broad class grant")

        status, data, _ = self.call("/api/essay/wellbeing-classes", cookie=support["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual([row["class_id"] for row in data["classes"]], [class_id])
        self.assertEqual(data["classes"][0]["role"], "support")

        support_state = self.state(support, class_id)
        self.assertEqual(support_state["role"], "support")
        self.assertFalse(support_state["can_manage"])
        self.assertNotIn("grants", support_state)
        self.assertEqual([row["student_id"] for row in support_state["students"]], [first["id"]])
        self.assertNotIn(second["name"], json.dumps(support_state, ensure_ascii=False))

        status, detail, _ = self.detail(support, class_id, first["id"])
        self.assertEqual(status, 200, detail)
        self.assertEqual(detail["checkins"][0]["memo"], "지원 담당자 확인용")

        status, data, _ = self.settings_save(support, class_id, _today().isoformat())
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "ROSTER_OWNER_REQUIRED")
        status, data, _ = self.grant(support, class_id, action="revoke", teacher_id=teacher["id"])
        self.assertEqual(status, 403, data)
        status, data, _ = self.call("/api/essay/wellbeing-delete", "POST",
                                    {"class_id": class_id, "confirmed": True},
                                    cookie=support["cookie"])
        self.assertEqual(status, 403, data)
        status, data, _ = self.case(support, class_id, first["id"], summary="지원 담당자 기록")
        self.assertEqual(status, 200, data)

        status, data, _ = self.grant(teacher, class_id, action="revoke", teacher_id=support["id"])
        self.assertEqual(status, 200, data)
        status, data, _ = self.call("/api/essay/wellbeing-state" + self._query(class_id=class_id),
                                    cookie=support["cookie"])
        self.assertEqual(status, 403, data)

        # A grant that has passed its expiry date is ignored even if not revoked.
        status, data, _ = self.grant(teacher, class_id, login=support["email"])
        self.assertEqual(status, 200, data)
        self.admin().db.collection("classWellbeingGrants").document(
            f"{class_id}__{support['id']}").set(
                {"expires_at": datetime.now(timezone.utc) - timedelta(hours=1)}, merge=True)
        status, data, _ = self.call("/api/essay/wellbeing-state" + self._query(class_id=class_id),
                                    cookie=support["cookie"])
        self.assertEqual(status, 403, data)

    def test_manual_flag_and_case_revision_conflict_and_no_diagnosis(self):
        teacher, class_id, roster = self.classroom(1)
        first = roster[0]
        memo = "요즘 쉬는 시간에 혼자 있고 싶다고 함"
        status, data, _ = self.checkin(first, class_id, "hard", memo)
        self.assertEqual(status, 200, data)

        status, detail, _ = self.detail(teacher, class_id, first["id"])
        self.assertEqual(status, 200, detail)
        checkin_id = detail["checkins"][0]["id"]
        note = "쉬는 시간에 교사가 직접 살펴봄"
        status, data, _ = self.flag(teacher, class_id, checkin_id, True, note)
        self.assertEqual(status, 200, data)
        self.assertTrue(data["checkin"]["needs_attention"])
        self.assertEqual(data["checkin"]["attention_note"], note)

        student_state = self.state(first, class_id)
        rendered_student = json.dumps(student_state, ensure_ascii=False)
        self.assertNotIn("needs_attention", rendered_student)
        self.assertNotIn("attention_note", rendered_student)
        self.assertNotIn(note, rendered_student)

        teacher_state = self.state(teacher, class_id)
        self.assertEqual(teacher_state["attention_count"], 1)
        self.assertTrue(teacher_state["students"][0]["latest"]["needs_attention"])

        status, data, _ = self.case(teacher, class_id, first["id"], expected=0)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["case"]["revision"], 1)
        self.assertEqual(data["case"]["summary"], "쉬는 시간에 이야기를 나눔")

        status, data, _ = self.case(teacher, class_id, first["id"], expected=0)
        self.assertEqual(status, 409, data)
        self.assertEqual(data.get("code"), "WELLBEING_CASE_CONFLICT")

        status, data, _ = self.case(teacher, class_id, first["id"], expected=1,
                                 summary="우울증 진단이 의심됨")
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "WELLBEING_DIAGNOSIS_NOT_ALLOWED")
        status, data, _ = self.case(teacher, class_id, first["id"], expected=1,
                                 risk_score=88)
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "WELLBEING_DIAGNOSIS_NOT_ALLOWED")
        status, data, _ = self.case(teacher, class_id, first["id"], expected=1,
                                 summary="", status="open")
        self.assertEqual(status, 400, data)
        status, data, _ = self.case(teacher, class_id, first["id"], expected=1,
                                 follow_up_date="2026-13-40")
        self.assertEqual(status, 400, data)

        status, data, _ = self.case(teacher, class_id, first["id"], expected=1,
                                 status="closed", next_step="지원 종료")
        self.assertEqual(status, 200, data)
        self.assertEqual(data["case"]["revision"], 2)
        self.assertEqual(data["case"]["status"], "closed")

        audits = [row.to_dict() for row in self.admin().db.collection("auditLogs").where(
            "actor_id", "==", teacher["id"]).stream()]
        rendered_audit = json.dumps(audits, ensure_ascii=False, default=str)
        self.assertNotIn(memo, rendered_audit)
        self.assertNotIn(note, rendered_audit)
        self.assertNotIn("쉬는 시간에 이야기를 나눔", rendered_audit)
        actions = {row.get("action") for row in audits}
        self.assertIn("wellbeing_checkin_flagged", actions)
        self.assertIn("wellbeing_case_saved", actions)

    def test_guardian_summary_is_teacher_authored_and_live_link_scoped(self):
        teacher, class_id, roster = self.classroom(1)
        first = roster[0]
        memo = "보호자에게 절대 자동 공유되면 안 되는 메모"
        self.assertEqual(self.checkin(first, class_id, "okay", memo)[0], 200)
        link_id, guardian_uid = self.guardian_link(teacher, class_id, first["id"])

        status, data, _ = self.publish_summary(teacher, class_id, first["id"], link_id,
                                            confirmed=False)
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "CONFIRMATION_REQUIRED")
        status, data, _ = self.publish_summary(
            teacher, class_id, first["id"], link_id,
            period_start=(_today() - timedelta(days=40)).isoformat())
        self.assertEqual(status, 400, data)

        status, data, _ = self.publish_summary(teacher, class_id, first["id"], link_id)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["status"], "published")
        summary_id = data["summary_id"]

        status, rows, _ = self.call("/api/essay/guardian/wellbeing-summaries" +
                                    self._query(class_id=class_id), cookie=teacher["cookie"])
        self.assertEqual(status, 200, rows)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], summary_id)
        self.assertNotIn(memo, json.dumps(rows, ensure_ascii=False))

        from cloud.guardian_portal import GuardianPortalService
        portal = GuardianPortalService(self.admin(), SimpleNamespace())
        home = portal.home({"id": guardian_uid, "login": "synthetic@example.invalid",
                            "name": "합성 보호자"})
        self.assertEqual(len(home["links"]), 1)
        summaries = home["links"][0]["wellbeing_summaries"]
        self.assertEqual(len(summaries), 1)
        self.assertNotIn(memo, json.dumps(home, ensure_ascii=False))
        self.assertNotIn("attention_note", json.dumps(home, ensure_ascii=False))
        self.assertNotIn("wellbeingCheckins", json.dumps(home, ensure_ascii=False))

        other = portal.home({"id": "synthetic-other-guardian", "login": "x@example.invalid",
                             "name": "다른 보호자"})
        self.assertEqual(other["links"], [])

        # Revoking the summary hides it from both the teacher list and the guardian.
        status, data, _ = self.call("/api/essay/guardian/wellbeing-summary-revoke", "POST",
                                    {"summary_id": summary_id}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        status, rows, _ = self.call("/api/essay/guardian/wellbeing-summaries" +
                                    self._query(class_id=class_id), cookie=teacher["cookie"])
        self.assertEqual(status, 200, rows)
        self.assertEqual(rows, [])
        home = portal.home({"id": guardian_uid, "login": "synthetic@example.invalid",
                            "name": "합성 보호자"})
        self.assertEqual(home["links"][0]["wellbeing_summaries"], [])

        # A live link revision change invalidates an older published summary.
        status, data, _ = self.publish_summary(teacher, class_id, first["id"], link_id)
        self.assertEqual(status, 200, data)
        self.admin().db.collection("guardianLinks").document(link_id).set(
            {"link_revision": "rev-2"}, merge=True)
        home = portal.home({"id": guardian_uid, "login": "synthetic@example.invalid",
                            "name": "합성 보호자"})
        self.assertEqual(home["links"][0]["wellbeing_summaries"], [])
        status, rows, _ = self.call("/api/essay/guardian/wellbeing-summaries" +
                                    self._query(class_id=class_id), cookie=teacher["cookie"])
        self.assertEqual(status, 200, rows)
        self.assertEqual(rows, [])

    def test_retention_boundary_automatic_purge_and_immediate_delete(self):
        teacher, class_id, roster = self.classroom(1)
        first = roster[0]
        self.assertEqual(self.checkin(first, class_id, "tired", "보관 기간 확인")[0], 200)
        self.assertEqual(self.case(teacher, class_id, first["id"], expected=0)[0], 200)

        # 30 days after the semester end is still inside the retention window.
        boundary = (_today() - timedelta(days=30)).isoformat()
        status, data, _ = self.settings_save(teacher, class_id, boundary, expected=0)
        self.assertEqual(status, 200, data)
        self.assertFalse(data["retention"]["expired"])
        self.assertEqual(data["retention"]["expires_on"], _today().isoformat())
        self.assertIn("다음 웰빙 접속 때", data["retention"]["notice"])
        self.assertNotIn("자동으로 지웁니다", data["retention"]["notice"])
        self.assertEqual(self.state(first, class_id)["history"][0]["emotion"], "tired")

        # The next day the lazy retention check removes check-ins, cases and
        # guardian summaries together.
        past = (_today() - timedelta(days=31)).isoformat()
        status, data, _ = self.settings_save(teacher, class_id, past, expected=1)
        self.assertEqual(status, 200, data)
        self.assertTrue(data["retention"]["expired"])
        self.assertGreaterEqual(data["purged"], 2)
        admin = self.admin()
        for collection in ("wellbeingCheckins", "wellbeingCases"):
            left = list(admin.db.collection(collection).where("class_id", "==", class_id).stream())
            self.assertEqual(left, [], collection)

        status, data, _ = self.checkin(first, class_id, "good", "")
        self.assertEqual(status, 409, data)
        self.assertEqual(data.get("code"), "WELLBEING_RETENTION_CLOSED")
        student_state = self.state(first, class_id)
        self.assertFalse(student_state["can_checkin"])
        self.assertEqual(student_state["history"], [])

        # Immediate owner deletion is available without waiting for the term.
        teacher2, class_id2, roster2 = self.classroom(1)
        second = roster2[0]
        self.assertEqual(self.checkin(second, class_id2, "hard", "즉시 삭제 확인")[0], 200)
        self.assertEqual(self.case(teacher2, class_id2, second["id"], expected=0)[0], 200)
        status, data, _ = self.call("/api/essay/wellbeing-delete", "POST",
                                    {"class_id": class_id2, "confirmed": True},
                                    cookie=teacher2["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(data["counts"]["checkins"], 1)
        self.assertEqual(data["counts"]["cases"], 1)
        admin = self.admin()
        self.assertEqual(list(admin.db.collection("wellbeingCheckins").where(
            "class_id", "==", class_id2).stream()), [])
        self.assertEqual(list(admin.db.collection("wellbeingCases").where(
            "class_id", "==", class_id2).stream()), [])

        status, data, _ = self.call("/api/essay/wellbeing-delete", "POST",
                                    {"class_id": class_id2, "confirmed": False},
                                    cookie=teacher2["cookie"])
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "CONFIRMATION_REQUIRED")

    def test_owner_settings_revision_and_invalid_dates(self):
        teacher, class_id, _ = self.classroom(1)
        status, data, _ = self.settings_save(teacher, class_id, "2026-02-30")
        self.assertEqual(status, 400, data)
        status, data, _ = self.settings_save(teacher, class_id, "")
        self.assertEqual(status, 400, data)
        status, data, _ = self.settings_save(teacher, class_id, "2026-12-31", expected=0)
        self.assertEqual(status, 200, data)
        status, data, _ = self.settings_save(teacher, class_id, "2026-12-30", expected=0)
        self.assertEqual(status, 409, data)
        self.assertEqual(data.get("code"), "WELLBEING_SETTINGS_CONFLICT")

    # ----------------------------------------------------------------- cleanup
    def _cleanup(self):
        """Delete only records created by this test's synthetic teachers."""
        if not self.teachers and not self.students:
            return
        admin = self.admin()
        refs, auth_uids = {}, set()

        def track(ref):
            if ref and ref.path not in refs:
                refs[ref.path] = ref

        for teacher in self.teachers:
            tid = teacher.get("id")
            email_key = _email_key(teacher.get("email"))
            profile = admin.db.collection("teachers").document(tid).get() if tid else None
            uid = (profile.to_dict() or {}).get("uid") if profile and profile.exists else ""
            for collection, field in (("classes", "owner_id"), ("auditLogs", "actor_id")):
                for row in admin.db.collection(collection).where(field, "==", tid).stream():
                    track(row.reference)
            for room in admin.db.collection("classes").where("owner_id", "==", tid).stream():
                track(admin.db.collection("wellbeingSettings").document(room.id))
                for collection in ("classMemberships", "wellbeingCheckins", "wellbeingCases",
                                   "classWellbeingGrants", "guardianWellbeingSummaries",
                                   "guardianLinks"):
                    for row in admin.db.collection(collection).where(
                            "class_id", "==", room.id).stream():
                        track(row.reference)
            for collection, document_id in (("teachers", tid), ("teacherEmails", email_key),
                                            ("uidMappings", uid), ("teacherRecovery", uid)):
                if document_id:
                    track(admin.db.collection(collection).document(document_id))
            if uid:
                auth_uids.add(uid)

        for student in self.students:
            sid = student.get("id")
            snap = admin.db.collection("students").document(sid).get() if sid else None
            suid = (snap.to_dict() or {}).get("uid", sid) if snap and snap.exists else sid
            track(admin.db.collection("students").document(sid))
            track(admin.db.collection("uidMappings").document(suid))
            if student.get("login"):
                track(admin.db.collection("studentLogins").document(_digest(student["login"].casefold())))
            for member in admin.db.collection("classMemberships").where("student_id", "==", sid).stream():
                track(member.reference)
            for audit in admin.db.collection("auditLogs").where("actor_id", "==", sid).stream():
                track(audit.reference)
            if suid:
                auth_uids.add(suid)

        references = list(refs.values())
        for offset in range(0, len(references), 400):
            batch = admin.db.batch()
            for ref in references[offset:offset + 400]:
                batch.delete(ref)
            batch.commit()
        for uid in auth_uids:
            try:
                admin.auth.delete_user(uid, app=admin.app)
            except admin.auth.UserNotFoundError:
                pass
        leftovers = [ref.path for ref in references if ref.get().exists]
        self.teachers.clear()
        self.students.clear()
        if leftovers:
            raise AssertionError(f"synthetic cleanup incomplete: {leftovers}")


class WellbeingSurfaceTests(unittest.TestCase):
    """Non-emulator checks for backup scope, bundles, actions and privacy text."""

    def test_backup_scope_is_class_scoped_and_never_restored(self):
        from cloud.backup_scope import (DOC_CLASS, WHERE_CLASS, included_rules, rule_for,
                                       validate_coverage)
        from cloud.backup_service import RESTORE_COLLECTIONS
        self.assertTrue(validate_coverage())
        included = {rule.collection for rule in included_rules()}
        for collection in ("wellbeingCheckins", "wellbeingCases", "classWellbeingGrants",
                           "wellbeingSettings", "guardianWellbeingSummaries"):
            self.assertIn(collection, included)
            self.assertNotIn(collection, RESTORE_COLLECTIONS)
        self.assertEqual(rule_for("wellbeingCheckins").links, ((WHERE_CLASS, "class_id"),))
        self.assertEqual(rule_for("wellbeingSettings").links, ((DOC_CLASS, None),))
        self.assertTrue(rule_for("classWellbeingGrants").runtime)
        note = rule_for("guardianWellbeingSummaries").note
        self.assertIn("no raw check-ins", note)
        checkin_note = rule_for("wellbeingCheckins").note
        self.assertIn("no diagnosis or score", checkin_note)
        self.assertIn("never auto-restored", checkin_note)
        self.assertIn("30 days after semester end", checkin_note)

    def test_actions_bundle_deploy_docker_and_indexes_include_wellbeing(self):
        extensions = (ROOT / "cloud" / "learning_extensions.py").read_text(encoding="utf-8")
        prepare = (ROOT / "scripts" / "firebase_prepare.py").read_text(encoding="utf-8")
        deploy = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
        indexes = (ROOT / "cloud" / "firestore.indexes.json").read_text(encoding="utf-8")
        for action in ("wellbeing-classes", "wellbeing-state", "wellbeing-student",
                       "wellbeing-checkin-save", "wellbeing-flag", "wellbeing-case-save",
                       "wellbeing-grant-save", "wellbeing-settings-save", "wellbeing-delete"):
            self.assertIn('"' + action + '"', extensions)
        self.assertIn("WellbeingService", extensions)
        for collection in ("wellbeingCheckins", "wellbeingCases", "classWellbeingGrants",
                           "wellbeingSettings", "guardianWellbeingSummaries"):
            self.assertIn('"' + collection + '"', extensions)
        self.assertIn("cloud/site/cloud-wellbeing-ui.js", prepare)
        self.assertIn("cloud/wellbeing.py", deploy)
        self.assertIn("!cloud/wellbeing.py", dockerignore)
        for collection in ("wellbeingCheckins", "wellbeingCases", "guardianWellbeingSummaries"):
            self.assertIn('"collectionGroup": "' + collection + '"', indexes)

    def test_ui_and_guardian_page_show_teacher_authored_summary_and_no_raw_records(self):
        ui = (ROOT / "cloud" / "site" / "cloud-wellbeing-ui.js").read_text(encoding="utf-8")
        guardian = "".join(path.read_text(encoding="utf-8") for path in sorted((ROOT / "cloud" / "site").glob("guardian*.js")))
        self.assertIn("자동 위험 감지", ui)
        self.assertIn("다음 웰빙 접속 때", ui)
        self.assertNotIn("자동으로 삭제", ui)
        self.assertIn("진단", ui)
        self.assertIn("원문", ui)
        self.assertIn("200", ui)
        self.assertIn("wellbeing-checkin", ui)
        self.assertIn("wellbeing-summaries", ui)
        self.assertIn("wellbeing_summaries", guardian)
        self.assertIn("감정 체크인 원문", guardian)
        self.assertNotIn("innerHTML", ui)
        self.assertNotIn("innerHTML", guardian)


if __name__ == "__main__":
    unittest.main()
