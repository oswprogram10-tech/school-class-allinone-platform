"""Regression checks for B08 internal 수업 -> 단원 -> 차시 composition and class publication.

Safety & Scope
--------------
* Runs only against the local ``demo-think-grow`` Auth+Firestore emulators.
  A normal ``python -m unittest`` run skips this module entirely.
* Every teacher, class, student, problem, curriculum standard and answer is
  synthetic. No production account, student record, key or certificate is used.
* The plan store is the existing ``lessonTemplates`` collection extended with
  ``units``; class publication is a separate ``courseOfferings`` document that
  keeps references only. Publishing reuses the existing assignment service, so
  answers and grades are never copied between classes.
* Student progress counts only submitted/resubmitted assignment records. Opening
  an inquiry or game screen must not count as completion.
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

from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings
from cloud.identity import _digest, _email_key

REVIEW_KEYS = ("alignment", "language", "evidence", "fairness")
EMULATOR_VARIABLES = ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST")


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
    "B08 course tests need the demo Auth+Firestore emulators "
    "(FIREBASE_AUTH_EMULATOR_HOST and FIRESTORE_EMULATOR_HOST with demo-think-grow)"
)


def synthetic_package(count=1):
    return {
        "format": "think-grow-curriculum/v1",
        "release": {
            "title": "합성 수업 설계 교육과정",
            "edition": "course-synthetic-1",
            "source_title": "공식 자료가 아닌 합성 원문",
            "source_url": "https://example.invalid/course-source",
            "source_file_sha256": "c" * 64,
            "license_name": "합성 이용 조건",
            "license_url": "https://example.invalid/course-license",
            "review_note": "합성 수업 검수 기록",
        },
        "standards": [
            {
                "code": f"SYN-COURSE-{index:03d}",
                "body": f"합성 수업 성취기준 {index}",
                "subject": "과학",
                "grade_band": "3-4학년군",
                "content_area": "관찰",
                "source_location": f"합성 문서 {index}쪽",
            }
            for index in range(count)
        ],
    }


def reviewed_problem(standard_id, title="합성 수업 문제"):
    return {
        "problem": {
            "title": title,
            "subject": "과학",
            "grade": "4",
            "unit": "물질의 상태",
            "body": "관찰한 사실을 들어 설명하세요.",
            "model_answer": "합성 모범답안",
            "hint": "합성 힌트",
            "evaluation_mode": "score",
            "show_hint": True,
            "teacher_memo": "합성 교사 메모",
            "char_limit": 500,
        },
        "rubrics": [{
            "label": "관찰 근거",
            "max_score": 5,
            "description": "합성 채점 기준",
            "level_guide": {"0": "근거 없음", "5": "구체적 근거"},
            "student_description": "관찰한 사실을 구체적으로 적었나요?",
        }],
        "learning": {
            "standard_ids": [standard_id],
            "review": {key: True for key in REVIEW_KEYS},
        },
    }


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class FirebaseCourseCompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = EMULATOR_SETTINGS
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)

    def setUp(self):
        self.teachers = []
        self.students = []
        self.addCleanup(self._cleanup)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=5)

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

    def setup_problem_and_standard(self, teacher, title="합성 수업 문제"):
        status, preview, _ = self.call("/api/essay/curriculum-preview", "POST",
                                       {"package": synthetic_package()}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, preview)
        status, imported, _ = self.call("/api/essay/curriculum-import", "POST",
                                        {"package": preview["package"],
                                         "preview_hash": preview["preview_hash"],
                                         "reviewed": True},
                                        cookie=teacher["cookie"])
        self.assertEqual(status, 200, imported)
        status, catalog, _ = self.call("/api/essay/curriculum?query=SYN-COURSE",
                                       cookie=teacher["cookie"])
        self.assertEqual(status, 200, catalog)
        self.assertEqual(len(catalog["standards"]), 1)
        standard = catalog["standards"][0]
        status, problem, _ = self.call("/api/essay/problem", "POST",
                                       reviewed_problem(standard["id"], title),
                                       cookie=teacher["cookie"])
        self.assertEqual(status, 200, problem)
        return problem["id"], standard["id"]

    def create_plan(self, teacher, title="합성 수업"):
        status, data, _ = self.call("/api/essay/course-plan-create", "POST",
                                    {"title": title, "subject": "과학",
                                     "grade_band": "3-4학년군",
                                     "overview": "합성 수업 개요"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(data["template"]["units"], [])
        return data["template"]

    def save_units(self, teacher, plan, units, title=None, expected_revision=None):
        return self.call("/api/essay/lesson-template-save", "POST", {
            "id": plan["id"],
            "expected_revision": plan["revision"] if expected_revision is None else expected_revision,
            "title": title or plan["title"],
            "units": units,
        }, cookie=teacher["cookie"])

    def publish(self, teacher, plan, class_id, run_key=None):
        return self.call("/api/essay/course-publish", "POST", {
            "id": plan["id"], "class_id": class_id,
            "run_key": run_key or ("course-" + uuid.uuid4().hex),
        }, cookie=teacher["cookie"])

    @staticmethod
    def units_for(problem_id, standard_id):
        return [{
            "id": "unit-1",
            "title": "1단원 물질의 변화",
            "sessions": [{
                "id": "session-1",
                "title": "1차시 관찰하기",
                "goal": "관찰한 사실을 근거로 설명한다.",
                "items": [
                    {"kind": "assignment", "problem_id": problem_id,
                     "label": "관찰 글쓰기"},
                    {"kind": "material", "standard_id": standard_id},
                ],
            }],
        }, {
            "id": "unit-2",
            "title": "2단원 정리",
            "sessions": [{
                "id": "session-2",
                "title": "2차시 되돌아보기",
                "items": [{"kind": "assignment", "problem_id": problem_id,
                           "label": "정리 글쓰기"}],
            }],
        }]

    # ------------------------------------------------------------------- tests
    def test_course_route_contract_auth_origin_and_empty_states(self):
        status, data, headers = self.call("/api/essay/course-offerings")
        self.assertEqual(status, 401, data)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

        teacher = self.register_teacher("course-empty")
        status, data, _ = self.call("/api/essay/course-plan-create", "POST", {},
                                    cookie=teacher["cookie"],
                                    origin="https://unexpected.invalid")
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "ORIGIN_REJECTED")

        # A student can read only their own published offerings, never create plans.
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        status, data, _ = self.call("/api/essay/course-offerings", cookie=student["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(data, {"offerings": []}, "a student with no published course sees an empty list")
        status, data, _ = self.call("/api/essay/course-plan-create", "POST",
                                    {"title": "학생이 만든 수업"}, cookie=student["cookie"])
        self.assertEqual(status, 403, data)

        # Publishing a plan without units is refused before any class artifact exists.
        plan = self.create_plan(teacher)
        status, data, _ = self.publish(teacher, plan, room["id"])
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "COURSE_EMPTY")

    def test_plan_validation_rejects_limits_duplicates_and_foreign_sources(self):
        teacher = self.register_teacher("course-valid")
        other = self.register_teacher("course-other")
        room = self.create_class(teacher)
        problem_id, standard_id = self.setup_problem_and_standard(teacher)
        other_problem_id, other_standard_id = self.setup_problem_and_standard(
            other, title="다른 교사 문제")
        plan = self.create_plan(teacher)

        too_many_units = [{"id": f"u{i}", "title": f"{i}단원", "sessions": []}
                          for i in range(21)]
        status, data, _ = self.save_units(teacher, plan, too_many_units)
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "INVALID_COURSE")

        duplicate = [{"id": "u1", "title": "단원", "sessions": [{
            "id": "s1", "title": "차시",
            "items": [{"kind": "assignment", "problem_id": problem_id},
                      {"kind": "assignment", "problem_id": problem_id}],
        }]}]
        status, data, _ = self.save_units(teacher, plan, duplicate)
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "INVALID_COURSE")

        foreign_problem = [{"id": "u1", "title": "단원", "sessions": [{
            "id": "s1", "title": "차시",
            "items": [{"kind": "assignment", "problem_id": other_problem_id}],
        }]}]
        status, data, _ = self.save_units(teacher, plan, foreign_problem)
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "COURSE_SOURCE_DENIED")

        foreign_standard = [{"id": "u1", "title": "단원", "sessions": [{
            "id": "s1", "title": "차시",
            "items": [{"kind": "material", "standard_id": other_standard_id}],
        }]}]
        status, data, _ = self.save_units(teacher, plan, foreign_standard)
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "COURSE_SOURCE_DENIED")

        unknown_kind = [{"id": "u1", "title": "단원", "sessions": [{
            "id": "s1", "title": "차시", "items": [{"kind": "video"}]}]}]
        status, data, _ = self.save_units(teacher, plan, unknown_kind)
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "INVALID_COURSE_ITEM")

        # An empty unit/session is allowed; ordering is preserved as submitted.
        units = self.units_for(problem_id, standard_id)
        status, saved, _ = self.save_units(teacher, plan, units)
        self.assertEqual(status, 200, saved)
        self.assertEqual([unit["title"] for unit in saved["template"]["units"]],
                         ["1단원 물질의 변화", "2단원 정리"])
        self.assertEqual(saved["template"]["revision"], 2)

        # A second teacher cannot read or edit the plan.
        status, data, _ = self.call(
            "/api/essay/lesson-template-detail" + self._query(id=plan["id"]),
            cookie=other["cookie"])
        self.assertEqual(status, 403, data)
        status, data, _ = self.call("/api/essay/lesson-template-save", "POST", {
            "id": plan["id"], "expected_revision": 2, "title": "가로채기", "units": [],
        }, cookie=other["cookie"])
        self.assertEqual(status, 403, data)
        status, data, _ = self.publish(other, plan, room["id"])
        self.assertEqual(status, 403, data)

    def test_publish_reuses_plan_across_classes_and_is_idempotent(self):
        teacher = self.register_teacher("course-publish")
        room_a = self.create_class(teacher, "합성 4학년 1반")
        room_b = self.create_class(teacher, "합성 4학년 2반")
        student_a = self.create_student(teacher, room_a["id"])
        student_b = self.create_student(teacher, room_b["id"], name="합성 학생 둘", number="02")
        problem_id, standard_id = self.setup_problem_and_standard(teacher)
        plan = self.create_plan(teacher, "합성 재사용 수업")
        status, saved, _ = self.save_units(teacher, plan, self.units_for(problem_id, standard_id))
        self.assertEqual(status, 200, saved)
        revision = saved["template"]["revision"]

        run_key = "publish-run-" + uuid.uuid4().hex
        status, first, _ = self.publish(teacher, saved["template"], room_a["id"], run_key)
        self.assertEqual(status, 200, first)
        self.assertFalse(first["replayed"])
        offering_a = first["offering"]
        self.assertEqual(offering_a["status"], "published", offering_a)
        self.assertEqual(offering_a["template_revision"], revision)
        self.assertEqual(offering_a["units"][0]["sessions"][0]["items"][0]["artifact_status"], "ready")
        assignment_a = offering_a["units"][0]["sessions"][0]["items"][0]["assignment_id"]
        self.assertTrue(assignment_a)
        self.assertEqual(offering_a["units"][1]["sessions"][0]["items"][0]["kind"], "assignment")

        # The same run key replays the stored result and creates no second assignment.
        status, replay, _ = self.publish(teacher, saved["template"], room_a["id"], run_key)
        self.assertEqual(status, 200, replay)
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["offering"]["id"], offering_a["id"])
        self.assertEqual(replay["offering"]["units"][0]["sessions"][0]["items"][0]["assignment_id"],
                         assignment_a)
        status, listed, _ = self.call("/api/essay/assignments", cookie=teacher["cookie"])
        self.assertEqual(status, 200, listed)
        class_a_assignments = [row for row in listed if row["class_id"] == room_a["id"]]
        self.assertEqual(len(class_a_assignments), 2,
                         "one publishing run must create exactly two assignment artifacts")

        # Publishing the same plan revision to another class creates its own artifacts.
        status, second, _ = self.publish(teacher, saved["template"], room_b["id"])
        self.assertEqual(status, 200, second)
        offering_b = second["offering"]
        self.assertEqual(offering_b["status"], "published", offering_b)
        assignment_b = offering_b["units"][0]["sessions"][0]["items"][0]["assignment_id"]
        self.assertNotEqual(assignment_a, assignment_b)
        self.assertEqual(offering_b["title"], offering_a["title"])
        self.assertEqual(offering_b["template_revision"], revision)

        offerings = self.call("/api/essay/course-offerings", cookie=teacher["cookie"])[1]["offerings"]
        self.assertEqual(len(offerings), 2)
        status, empty_other, _ = self.call(
            "/api/essay/course-offerings" + self._query(class_id="not-a-class"),
            cookie=teacher["cookie"])
        self.assertEqual(status, 200, empty_other)
        self.assertEqual(empty_other["offerings"], [])

        # A student sees only their class's offering and counts only submissions.
        status, student_view, _ = self.call("/api/essay/course-offerings", cookie=student_a["cookie"])
        self.assertEqual(status, 200, student_view)
        self.assertEqual(len(student_view["offerings"]), 1)
        mine = student_view["offerings"][0]
        self.assertEqual(mine["class_id"], room_a["id"])
        self.assertEqual(mine["progress"]["assignment_total"], 2)
        self.assertEqual(mine["progress"]["assignment_submitted"], 0)
        self.assertIn("과제 제출 기록만", mine["progress"]["notice"])
        self.assertEqual(mine["units"][0]["sessions"][0]["items"][1]["kind"], "material")
        self.assertEqual(mine["units"][0]["sessions"][0]["items"][1]["artifact_status"], "ready")

        status, other_view, _ = self.call("/api/essay/course-offerings", cookie=student_b["cookie"])
        self.assertEqual(status, 200, other_view)
        self.assertEqual([row["class_id"] for row in other_view["offerings"]], [room_b["id"]])

        status, answer, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": assignment_a,
            "body": "합성 관찰 답안입니다.",
            "submit": True,
            "expected_version": 0,
        }, cookie=student_a["cookie"])
        self.assertEqual(status, 200, answer)

        status, after, _ = self.call("/api/essay/course-offerings", cookie=student_a["cookie"])
        self.assertEqual(status, 200, after)
        self.assertEqual(after["offerings"][0]["progress"]["assignment_submitted"], 1)
        self.assertIn("submitted",
                      after["offerings"][0]["units"][0]["sessions"][0]["items"][0]
                      ["assignment_status"]["submission_status"])

        # Archiving hides the offering from students but keeps the records.
        status, archived, _ = self.call("/api/essay/course-offering-update", "POST", {
            "id": offering_a["id"], "action": "archive",
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, archived)
        self.assertEqual(archived["status"], "archived")
        status, hidden, _ = self.call("/api/essay/course-offerings", cookie=student_a["cookie"])
        self.assertEqual(status, 200, hidden)
        self.assertEqual(hidden["offerings"], [])
        status, still_there, _ = self.call(
            "/api/essay/course-offering-detail" + self._query(id=offering_a["id"]),
            cookie=student_a["cookie"])
        self.assertEqual(status, 404, still_there)
        status, teacher_view, _ = self.call(
            "/api/essay/course-offering-detail" + self._query(id=offering_a["id"]),
            cookie=teacher["cookie"])
        self.assertEqual(status, 200, teacher_view)
        self.assertEqual(teacher_view["status"], "archived")
        self.assertTrue(any(row["id"] == assignment_a
                            for row in self.call("/api/essay/assignments",
                                                 cookie=teacher["cookie"])[1]))

        # Restoring returns the same offering and the submitted progress.
        status, restored, _ = self.call("/api/essay/course-offering-update", "POST", {
            "id": offering_a["id"], "action": "restore",
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, restored)
        status, visible, _ = self.call("/api/essay/course-offerings", cookie=student_a["cookie"])
        self.assertEqual(status, 200, visible)
        self.assertEqual(visible["offerings"][0]["progress"]["assignment_submitted"], 1)

        # A student not in the class cannot read the offering by id.
        status, denied, _ = self.call(
            "/api/essay/course-offering-detail" + self._query(id=offering_a["id"]),
            cookie=student_b["cookie"])
        self.assertEqual(status, 403, denied)

    def test_reordering_items_reuses_assignments_and_keeps_submitted_progress(self):
        teacher = self.register_teacher("course-reorder")
        room = self.create_class(teacher, "합성 4학년 3반")
        student = self.create_student(teacher, room["id"])
        problem_id, standard_id = self.setup_problem_and_standard(teacher)
        plan = self.create_plan(teacher, "합성 순서 변경 수업")
        units = self.units_for(problem_id, standard_id)
        status, saved, _ = self.save_units(teacher, plan, units)
        self.assertEqual(status, 200, saved)

        status, first, _ = self.publish(teacher, saved["template"], room["id"])
        self.assertEqual(status, 200, first)
        first_session = first["offering"]["units"][0]["sessions"][0]["items"]
        assignment_id = next(item["assignment_id"] for item in first_session
                             if item["kind"] == "assignment")
        self.assertTrue(assignment_id)
        status, answer, _ = self.call("/api/essay/answer", "POST", {
            "assignment_id": assignment_id,
            "body": "순서 변경 전에 제출한 합성 답안입니다.",
            "submit": True,
            "expected_version": 0,
        }, cookie=student["cookie"])
        self.assertEqual(status, 200, answer)

        # Swap the material and the assignment inside the same session. The
        # material has no class artifact, but the assignment must keep its ID.
        reordered = self.units_for(problem_id, standard_id)
        reordered[0]["sessions"][0]["items"].reverse()
        status, resaved, _ = self.save_units(teacher, saved["template"], reordered)
        self.assertEqual(status, 200, resaved)
        self.assertEqual(resaved["template"]["revision"], saved["template"]["revision"] + 1)
        status, republished, _ = self.publish(teacher, resaved["template"], room["id"])
        self.assertEqual(status, 200, republished)
        items = republished["offering"]["units"][0]["sessions"][0]["items"]
        self.assertEqual([item["kind"] for item in items], ["material", "assignment"])
        self.assertEqual(items[1]["assignment_id"], assignment_id,
                         "reordering must reuse the class assignment")

        status, listed, _ = self.call("/api/essay/assignments", cookie=teacher["cookie"])
        self.assertEqual(status, 200, listed)
        self.assertEqual(len([row for row in listed if row["class_id"] == room["id"]]), 2,
                         "reordering must not create replacement assignments")

        status, view, _ = self.call("/api/essay/course-offerings", cookie=student["cookie"])
        self.assertEqual(status, 200, view)
        self.assertEqual(view["offerings"][0]["progress"]["assignment_total"], 2)
        self.assertEqual(view["offerings"][0]["progress"]["assignment_submitted"], 1,
                         "submitted progress must follow the reused assignment")
        assignment_item = next(item for item in view["offerings"][0]["units"][0]["sessions"][0]["items"]
                               if item["kind"] == "assignment")
        self.assertEqual(assignment_item["assignment_status"]["submission_status"],
                         "submitted")

    def test_partial_publish_surfaces_errors_without_claiming_completion(self):
        teacher = self.register_teacher("course-partial")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id, standard_id = self.setup_problem_and_standard(teacher)
        status, reflection, _ = self.call("/api/essay/problem", "POST",
                                          reviewed_problem(standard_id, "합성 성찰 문제"),
                                          cookie=teacher["cookie"])
        self.assertEqual(status, 200, reflection)
        reflection_id = reflection["id"]
        plan = self.create_plan(teacher, "합성 부분 공개 수업")
        units = [{
            "id": "unit-1",
            "title": "1단원",
            "sessions": [{
                "id": "session-1",
                "title": "1차시",
                "items": [
                    {"kind": "assignment", "problem_id": problem_id},
                    {"kind": "game", "game_id": "synthetic-game",
                     "reflection_problem_id": reflection_id},
                ],
            }],
        }]
        status, saved, _ = self.save_units(teacher, plan, units)
        self.assertEqual(status, 200, saved)

        # The reflection problem is archived after planning. Publishing must not
        # silently present the game step as ready.
        status, replaced, _ = self.call("/api/essay/problem", "POST", {
            "problem": {**reviewed_problem(standard_id, "합성 성찰 문제")["problem"],
                        "id": reflection_id},
            "rubrics": reviewed_problem(standard_id)["rubrics"],
            "learning": reviewed_problem(standard_id)["learning"],
        }, cookie=teacher["cookie"])
        self.assertEqual(status, 200, replaced)
        self.assertNotEqual(replaced["id"], reflection_id)

        status, result, _ = self.publish(teacher, saved["template"], room["id"])
        self.assertEqual(status, 200, result)
        offering = result["offering"]
        self.assertEqual(offering["status"], "partial")
        self.assertEqual(len(offering["errors"]), 1)
        game_item = offering["units"][0]["sessions"][0]["items"][1]
        self.assertEqual(game_item["artifact_status"], "error")
        self.assertTrue(game_item["error"])

        status, student_view, _ = self.call("/api/essay/course-offerings",
                                            cookie=student["cookie"])
        self.assertEqual(status, 200, student_view)
        session = student_view["offerings"][0]["units"][0]["sessions"][0]
        self.assertEqual([item["kind"] for item in session["items"]], ["assignment"],
                         "a failed artifact must not be shown as a finished classroom item")
        self.assertEqual(student_view["offerings"][0]["progress"]["assignment_total"], 1)

    def test_assignment_status_reflects_session_starts_and_due_dates(self):
        teacher = self.register_teacher("course-dates")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        problem_id, standard_id = self.setup_problem_and_standard(teacher)
        plan = self.create_plan(teacher, "합성 일정 수업")
        units = self.units_for(problem_id, standard_id)
        status, saved, _ = self.save_units(teacher, plan, units)
        self.assertEqual(status, 200, saved)
        status, published, _ = self.publish(teacher, saved["template"], room["id"])
        self.assertEqual(status, 200, published)
        assignment_id = published["offering"]["units"][0]["sessions"][0]["items"][0]["assignment_id"]

        # The linked assignment is visible to the student list with an explicit state.
        status, rows, _ = self.call("/api/essay/assignments", cookie=student["cookie"])
        self.assertEqual(status, 200, rows)
        row = next(item for item in rows if item["id"] == assignment_id)
        self.assertEqual(row["submission_status"], None)
        self.assertIn(row["state"], {"active", "published", "scheduled", "closed", "ended"})

    def test_publish_dates_go_to_new_assignments_and_the_offering(self):
        # MENU-M5
        teacher = self.register_teacher("course-publish-dates")
        room = self.create_class(teacher)
        problem_id, standard_id = self.setup_problem_and_standard(teacher)
        plan = self.create_plan(teacher, "합성 날짜 수업")
        status, saved, _ = self.save_units(teacher, plan, self.units_for(problem_id, standard_id))
        self.assertEqual(status, 200, saved)
        template = saved["template"]

        def publish(**extra):
            return self.call("/api/essay/course-publish", "POST", dict(
                {"id": template["id"], "class_id": room["id"],
                 "run_key": "course-" + uuid.uuid4().hex}, **extra), cookie=teacher["cookie"])

        status, bad, _ = publish(starts_at="2099-05-05T10:00:00Z", due_at="2099-05-05T10:00:00Z")
        self.assertEqual(status, 400, bad)
        status, rows, _ = self.call("/api/essay/assignments", cookie=teacher["cookie"])
        self.assertEqual([row for row in rows if row["class_id"] == room["id"]], [])

        status, first, _ = publish(starts_at="2099-05-04T01:00:00Z", due_at="2099-05-06T07:00:00Z")
        self.assertEqual(status, 200, first)
        offering = first["offering"]
        self.assertTrue(offering["starts_at"].startswith("2099-05-04T01:00:00"))
        self.assertTrue(offering["due_at"].startswith("2099-05-06T07:00:00"))
        status, rows, _ = self.call("/api/essay/assignments", cookie=teacher["cookie"])
        mine = [row for row in rows if row["class_id"] == room["id"]]
        self.assertEqual(len(mine), 2)
        self.assertTrue(all(str(row["starts_at"]).startswith("2099-05-04") for row in mine), mine)
        self.assertTrue(all(str(row["due_at"]).startswith("2099-05-06") for row in mine), mine)

        # Publishing again reuses the assignments and does not change their dates.
        status, second, _ = publish(starts_at="2099-07-01T01:00:00Z", due_at="2099-07-02T01:00:00Z")
        self.assertEqual(status, 200, second)
        status, rows, _ = self.call("/api/essay/assignments", cookie=teacher["cookie"])
        again = [row for row in rows if row["class_id"] == room["id"]]
        self.assertEqual(len(again), 2)
        self.assertTrue(all(str(row["starts_at"]).startswith("2099-05-04") for row in again), again)
        status, third, _ = publish()
        self.assertEqual(status, 200, third)
        self.assertIsNone(third["offering"]["starts_at"])
        self.assertIsNone(third["offering"]["due_at"])

    def test_quest_item_is_saved_published_and_hidden_from_student_content(self):
        # MENU-M14: a quest in a session is assigned to the class, not made into a game reflection.
        teacher = self.register_teacher("course-quest")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        nodes = [
            {"id": "a", "title": "시작", "body": "본문", "choices": [
                {"id": "c1", "text": "답", "is_correct": True, "next_node_id": "b", "feedback": "좋아요"}],
             "hint_node_id": None, "is_terminal": False},
            {"id": "b", "title": "끝", "body": "끝", "choices": [], "hint_node_id": None, "is_terminal": True},
        ]
        status, quest, _ = self.call("/api/essay/interactive-material-save", "POST", {
            "title": "합성 퀘스트", "subject": "과학", "start_node_id": "a", "nodes": nodes},
            cookie=teacher["cookie"])
        self.assertEqual(status, 200, quest)
        plan = self.create_plan(teacher, "합성 퀘스트 수업")
        status, saved, _ = self.save_units(teacher, plan, [{"id": "u1", "title": "1단원", "sessions": [
            {"id": "s1", "title": "1차시", "items": [{"kind": "quest", "material_id": quest["id"]}]}]}])
        self.assertEqual(status, 200, saved)
        status, published, _ = self.publish(teacher, saved["template"], room["id"])
        self.assertEqual(status, 200, published)
        status, rows, _ = self.call("/api/essay/assignments", cookie=teacher["cookie"])
        self.assertEqual([row for row in rows if row["class_id"] == room["id"]], [])
        status, offers, _ = self.call("/api/essay/course-offerings", cookie=student["cookie"])
        self.assertEqual(status, 200, offers)
        item = offers["offerings"][0]["units"][0]["sessions"][0]["items"][0]
        self.assertEqual(item["quest_status"], "not_started")
        for word in ("nodes", "is_correct", "choices"):
            self.assertNotIn(word, json.dumps(offers))

    # ----------------------------------------------------------------- cleanup
    def _cleanup(self):
        """Delete only records created by this test's synthetic teachers."""
        if not self.teachers and not self.students:
            return
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        refs, auth_uids = {}, set()

        def track(ref):
            if ref and ref.path not in refs:
                refs[ref.path] = ref

        for teacher in self.teachers:
            tid = teacher.get("id")
            email_key = _email_key(teacher.get("email"))
            profile = admin.db.collection("teachers").document(tid).get() if tid else None
            uid = (profile.to_dict() or {}).get("uid") if profile and profile.exists else ""
            for collection, field in (
                ("classes", "owner_id"),
                ("problems", "author_id"),
                ("curriculumReleases", "owner_id"),
                ("curriculumStandards", "owner_id"),
                ("auditLogs", "actor_id"),
                ("lessonTemplates", "created_by"),
                ("lessonTemplateRevisions", "edited_by"),
                ("lessonTemplateEditors", "teacher_id"),
                ("courseOfferings", "teacher_id"),
                ("lessonFlowRuns", "teacher_id"),
                ("assignmentBundles", "author_id"),
                ("interactiveMaterials", "owner_id"),
                ("interactiveMaterialRuns", "owner_id"),
            ):
                for row in admin.db.collection(collection).where(field, "==", tid).stream():
                    track(row.reference)
            for room in admin.db.collection("classes").where("owner_id", "==", tid).stream():
                for grant in admin.db.collection("classTeacherGrants").where("class_id", "==", room.id).stream():
                    track(grant.reference)
                for member in admin.db.collection("classMemberships").where("class_id", "==", room.id).stream():
                    track(member.reference)
                for assignment in admin.db.collection("assignments").where("class_id", "==", room.id).stream():
                    track(assignment.reference)
                    aid = assignment.id
                    for answer in admin.db.collection("answers").where("assignment_id", "==", aid).stream():
                        track(answer.reference)
                        for version in admin.db.collection("answerVersions").where(
                                "answer_id", "==", answer.id).stream():
                            track(version.reference)
                            for grade in admin.db.collection("gradingResults").where(
                                    "answer_version_id", "==", version.id).stream():
                                track(grade.reference)
                    for exception in admin.db.collection("assignmentExceptions").where(
                            "assignment_id", "==", aid).stream():
                        track(exception.reference)
                    for revision in admin.db.collection("answerRevisions").where(
                            "assignment_id", "==", aid).stream():
                        track(revision.reference)
                    for reflection in admin.db.collection("selfReflections").where(
                            "assignment_id", "==", aid).stream():
                        track(reflection.reference)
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


if __name__ == "__main__":
    unittest.main()
