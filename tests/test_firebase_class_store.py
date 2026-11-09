"""Synthetic emulator tests for B11 우리 반 긍정 행동 상점.

Safety & Scope
--------------
* Runs only against the local ``demo-think-grow`` Auth+Firestore emulators.
  A normal ``python -m unittest`` run skips this module entirely.
* Every teacher account, class, student, behaviour, reward, award and exchange
  is synthetic. No production account, student record, key or certificate is
  used, and no deployment, push or real-data mutation happens here.
* The store is verified to be separate from grades, assignments and support:
  no test reads or writes answers, gradingResults or supportProfiles.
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
from http.cookies import SimpleCookie
from pathlib import Path

from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings
from cloud.identity import _digest, _email_key

ROOT = Path(__file__).resolve().parents[1]
EMULATOR_VARIABLES = ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST")
STORE_COLLECTIONS = (
    "classPointSettings", "classPointBehaviors", "classPointRewards",
    "classPointAccounts", "classPointEntries", "classPointRequests",
)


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
    "B11 class point store tests need the demo Auth+Firestore emulators "
    "(FIREBASE_AUTH_EMULATOR_HOST and FIRESTORE_EMULATOR_HOST with demo-think-grow)"
)


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class FirebaseClassPointStoreTests(unittest.TestCase):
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

    def classroom(self, teacher=None, students=2):
        teacher = teacher or self.register_teacher("points")
        room = self.create_class(teacher)
        roster = [self.create_student(teacher, room["id"], name=f"합성 학생 {index + 1}",
                                      number=f"{index + 1:02d}") for index in range(students)]
        return teacher, room["id"], roster

    def store(self, teacher, class_id, enabled=True, notice_text="긍정 행동을 기록합니다."):
        status, data, _ = self.call("/api/essay/class-points-settings", "POST",
                                    {"class_id": class_id, "enabled": enabled, "notice": notice_text},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def behavior(self, teacher, class_id, label="끝까지 참여함", points=3):
        status, data, _ = self.call("/api/essay/class-points-behavior-save", "POST",
                                    {"class_id": class_id, "label": label, "points": points, "active": True},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        return data["behavior"]["id"]

    def reward(self, teacher, class_id, title="모둠 자리 고르기", cost=2, limit=2, stock=3):
        status, data, _ = self.call("/api/essay/class-points-reward-save", "POST",
                                    {"class_id": class_id, "title": title, "description": "합성 보상",
                                     "cost": cost, "per_student_limit": limit, "stock": stock,
                                     "active": True}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        return data["reward"]["id"]

    def score(self, teacher, class_id, behavior_id, student_ids, request_id=None, note=""):
        request_id = request_id or uuid.uuid4().hex
        status, data, _ = self.call("/api/essay/class-points-award", "POST",
                                    {"class_id": class_id, "behavior_id": behavior_id,
                                     "student_ids": student_ids, "request_id": request_id, "note": note},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def redeem(self, student, class_id, reward_id, request_id=None):
        request_id = request_id or uuid.uuid4().hex
        status, data, _ = self.call("/api/essay/class-points-redeem", "POST",
                                    {"class_id": class_id, "reward_id": reward_id,
                                     "request_id": request_id},
                                    cookie=student["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def state(self, actor, class_id):
        status, data, _ = self.call("/api/essay/class-points-state" + self._query(class_id=class_id),
                                    cookie=actor["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def ledger(self, actor, class_id, student_id=None):
        status, data, _ = self.call(
            "/api/essay/class-points-ledger"
            + self._query(class_id=class_id, student_id=student_id or "", limit="100"),
            cookie=actor["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def grant(self, teacher, class_id, co_teacher, actions=None):
        status, data, _ = self.call(
            "/api/essay/class-grant-save", "POST",
            {"class_id": class_id, "login": co_teacher["email"],
             "actions": actions or ["read", "assign"], "subjects": [], "revision": 0},
            cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        return data

    # -------------------------------------------------------------------- tests
    def test_teacher_catalogue_and_student_visibility(self):
        teacher, class_id, roster = self.classroom()
        student = roster[0]
        before = self.state(student, class_id)
        self.assertFalse(before["settings"]["enabled"])
        self.assertEqual(before["rewards"], [])
        self.assertEqual(before["account"]["balance"], 0)
        self.assertNotIn("accounts", before)

        self.store(teacher, class_id, notice_text="합성 안내문")
        behavior_id = self.behavior(teacher, class_id, "관찰을 끝까지 기록함", 4)
        reward_id = self.reward(teacher, class_id, "수업 선택 활동", cost=3, limit=1, stock=2)

        view = self.state(teacher, class_id)
        self.assertTrue(view["settings"]["enabled"])
        self.assertEqual(view["settings"]["notice"], "합성 안내문")
        self.assertEqual(len(view["behaviors"]), 1)
        self.assertEqual(view["behaviors"][0]["points"], 4)
        self.assertEqual(len(view["rewards"]), 1)
        self.assertEqual(view["rewards"][0]["cost"], 3)
        self.assertEqual(len(view["accounts"]), 2)
        self.assertTrue(all(account["balance"] == 0 for account in view["accounts"]))

        own = self.state(student, class_id)
        self.assertEqual(own["role"], "student")
        self.assertEqual(own["account"]["student_id"], student["id"])
        self.assertEqual(own["rewards"][0]["id"], reward_id)
        self.assertEqual(own["rewards"][0]["used_count"], 0)
        self.assertNotIn("accounts", own)
        self.assertNotIn("behaviors", own)

        # Other students' data is never returned to a student.
        status, data, _ = self.call(
            "/api/essay/class-points-ledger"
            + self._query(class_id=class_id, student_id=roster[1]["id"]),
            cookie=student["cookie"])
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "POINT_ACCESS_DENIED")

        # Fixed 1-5 point range and announced cost range are enforced.
        for points in (0, 6):
            status, data, _ = self.call("/api/essay/class-points-behavior-save", "POST",
                                        {"class_id": class_id, "label": "범위 밖", "points": points},
                                        cookie=teacher["cookie"])
            self.assertEqual(status, 400, data)
        for cost in (0, 101):
            status, data, _ = self.call("/api/essay/class-points-reward-save", "POST",
                                        {"class_id": class_id, "title": "범위 밖", "cost": cost},
                                        cookie=teacher["cookie"])
            self.assertEqual(status, 400, data)
        for limit in (0, 21):
            status, data, _ = self.call("/api/essay/class-points-reward-save", "POST",
                                        {"class_id": class_id, "title": "한도 밖", "cost": 1,
                                         "per_student_limit": limit},
                                        cookie=teacher["cookie"])
            self.assertEqual(status, 400, data)
        for stock in (-1, 1000):
            status, data, _ = self.call("/api/essay/class-points-reward-save", "POST",
                                        {"class_id": class_id, "title": "재고 밖", "cost": 1,
                                         "stock": stock},
                                        cookie=teacher["cookie"])
            self.assertEqual(status, 400, data)

    def test_award_idempotency_and_hold_approve_reject_cancel(self):
        teacher, class_id, roster = self.classroom(students=3)
        first, second, third = roster
        self.store(teacher, class_id)
        behavior_id = self.behavior(teacher, class_id, points=5)
        reward_id = self.reward(teacher, class_id, cost=2, limit=2, stock=3)

        request_id = uuid.uuid4().hex
        awarded = self.score(teacher, class_id, behavior_id, [first["id"], second["id"]],
                             request_id=request_id)
        self.assertFalse(awarded["duplicate"])
        self.assertEqual(awarded["points"], 5)
        self.assertEqual({row["balance"] for row in awarded["accounts"]}, {5})

        replay = self.score(teacher, class_id, behavior_id, [first["id"], second["id"]],
                            request_id=request_id)
        self.assertTrue(replay["duplicate"])
        self.assertEqual(len(replay["entries"]), 2)
        self.assertEqual(self.state(first, class_id)["account"]["balance"], 5)

        first_request = self.redeem(first, class_id, reward_id)
        self.assertEqual(first_request["request"]["status"], "pending")
        self.assertEqual(first_request["account"]["balance"], 3)
        self.assertEqual(first_request["account"]["held"], 2)

        second_request = self.redeem(first, class_id, reward_id)
        self.assertEqual(second_request["account"]["balance"], 1)
        self.assertEqual(second_request["account"]["held"], 4)

        status, data, _ = self.call("/api/essay/class-points-redeem", "POST",
                                    {"class_id": class_id, "reward_id": reward_id,
                                     "request_id": uuid.uuid4().hex},
                                    cookie=first["cookie"])
        self.assertEqual(status, 400, data)
        self.assertIn(data.get("code"), {"STORE_LIMIT_REACHED", "STORE_INSUFFICIENT_POINTS"})

        status, data, _ = self.call("/api/essay/class-points-cancel", "POST",
                                    {"class_id": class_id, "request_id": first_request["request"]["id"]},
                                    cookie=first["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(data["account"]["balance"], 3)
        self.assertEqual(data["account"]["held"], 2)
        cancelled_again = self.call("/api/essay/class-points-cancel", "POST",
                                    {"class_id": class_id, "request_id": first_request["request"]["id"]},
                                    cookie=first["cookie"])
        self.assertEqual(cancelled_again[0], 409, cancelled_again[1])

        status, data, _ = self.call("/api/essay/class-points-decide", "POST",
                                    {"class_id": class_id, "request_id": second_request["request"]["id"],
                                     "decision": "approve", "note": "합성 승인"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(data["request"]["status"], "approved")
        self.assertEqual(data["account"]["held"], 0)
        self.assertEqual(data["account"]["total_spent"], 2)
        again = self.call("/api/essay/class-points-decide", "POST",
                          {"class_id": class_id, "request_id": second_request["request"]["id"],
                           "decision": "reject"}, cookie=teacher["cookie"])
        self.assertEqual(again[0], 409, again[1])

        # Reject refunds the held points and returns reserved stock.
        self.score(teacher, class_id, behavior_id, [third["id"]])
        rejected = self.redeem(third, class_id, reward_id)
        stock_before = self.state(teacher, class_id)["rewards"][0]["stock_used"]
        status, data, _ = self.call("/api/essay/class-points-decide", "POST",
                                    {"class_id": class_id, "request_id": rejected["request"]["id"],
                                     "decision": "reject", "note": "합성 반려"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(data["account"]["balance"], 5)
        after = self.state(teacher, class_id)["rewards"][0]
        self.assertEqual(after["stock_used"], stock_before - 1)

    def test_stock_and_insufficient_points_never_block_learning(self):
        teacher, class_id, roster = self.classroom(students=2)
        first, second = roster
        self.store(teacher, class_id)
        behavior_id = self.behavior(teacher, class_id, points=1)
        reward_id = self.reward(teacher, class_id, cost=1, limit=None, stock=1)

        status, data, _ = self.call("/api/essay/class-points-redeem", "POST",
                                    {"class_id": class_id, "reward_id": reward_id,
                                     "request_id": uuid.uuid4().hex},
                                    cookie=first["cookie"])
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "STORE_INSUFFICIENT_POINTS")
        self.assertIn("학습 활동에는 영향이 없습니다", data.get("error", ""))

        self.score(teacher, class_id, behavior_id, [first["id"], second["id"]])
        self.redeem(first, class_id, reward_id)
        status, data, _ = self.call("/api/essay/class-points-redeem", "POST",
                                    {"class_id": class_id, "reward_id": reward_id,
                                     "request_id": uuid.uuid4().hex},
                                    cookie=second["cookie"])
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "STORE_OUT_OF_STOCK")

    def test_reward_stock_cannot_drop_below_reserved_requests(self):
        teacher, class_id, roster = self.classroom(students=2)
        first, second = roster
        self.store(teacher, class_id)
        behavior_id = self.behavior(teacher, class_id, points=3)
        reward_id = self.reward(teacher, class_id, cost=1, limit=None, stock=2)
        self.score(teacher, class_id, behavior_id, [first["id"], second["id"]])
        held = self.redeem(first, class_id, reward_id)
        view = self.state(teacher, class_id)["rewards"][0]
        self.assertEqual(view["stock_used"], 1)
        self.assertEqual(view["stock_remaining"], 1)

        # Lowering the class stock below already reserved exchanges is refused.
        too_small = self.call("/api/essay/class-points-reward-save", "POST",
                              {"class_id": class_id, "id": reward_id, "title": "모둠 자리 고르기",
                               "description": "합성 보상", "cost": 1, "stock": 0, "active": True},
                              cookie=teacher["cookie"])
        self.assertEqual(too_small[0], 400, too_small[1])
        self.assertEqual(too_small[1].get("code"), "STORE_LIMIT_REACHED")
        # The reservation must survive a rejected configuration write.
        self.assertEqual(self.state(teacher, class_id)["rewards"][0]["stock_used"], 1)

        kept = self.call("/api/essay/class-points-reward-save", "POST",
                         {"class_id": class_id, "id": reward_id, "title": "모둠 자리 고르기",
                          "description": "합성 보상", "cost": 1, "stock": 1, "active": True},
                         cookie=teacher["cookie"])
        self.assertEqual(kept[0], 200, kept[1])
        self.assertEqual(kept[1]["reward"]["stock_used"], 1)
        self.assertEqual(kept[1]["reward"]["stock_remaining"], 0)

        blocked = self.call("/api/essay/class-points-redeem", "POST",
                            {"class_id": class_id, "reward_id": reward_id,
                             "request_id": uuid.uuid4().hex},
                            cookie=second["cookie"])
        self.assertEqual(blocked[0], 400, blocked[1])
        self.assertEqual(blocked[1].get("code"), "STORE_OUT_OF_STOCK")

        cancelled = self.call("/api/essay/class-points-cancel", "POST",
                              {"class_id": class_id, "request_id": held["request"]["id"]},
                              cookie=first["cookie"])
        self.assertEqual(cancelled[0], 200, cancelled[1])
        freed = self.state(teacher, class_id)["rewards"][0]
        self.assertEqual(freed["stock_used"], 0)
        self.assertEqual(freed["stock_remaining"], 1)
        self.redeem(second, class_id, reward_id)

    def test_correction_once_with_reason_and_no_negative_balance(self):
        teacher, class_id, roster = self.classroom(students=1)
        student = roster[0]
        self.store(teacher, class_id)
        behavior_id = self.behavior(teacher, class_id, points=5)
        self.score(teacher, class_id, behavior_id, [student["id"]])
        reward_id = self.reward(teacher, class_id, cost=4, limit=None, stock=None)
        request = self.redeem(student, class_id, reward_id)
        status, data, _ = self.call("/api/essay/class-points-decide", "POST",
                                    {"class_id": class_id, "request_id": request["request"]["id"],
                                     "decision": "approve"}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)

        entries = self.ledger(teacher, class_id, student["id"])["entries"]
        award = next(entry for entry in entries if entry["kind"] == "award")
        status, data, _ = self.call("/api/essay/class-points-reverse", "POST",
                                    {"class_id": class_id, "entry_id": award["id"],
                                     "reason": "기록 대상이 달랐음"}, cookie=teacher["cookie"])
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "STORE_BALANCE_TOO_LOW")

        self.score(teacher, class_id, behavior_id, [student["id"]])
        entries = self.ledger(teacher, class_id, student["id"])["entries"]
        awards = [entry for entry in entries if entry["kind"] == "award" and not entry["reversed"]]
        self.assertEqual(len(awards), 2)
        target = awards[0]

        empty_reason = self.call("/api/essay/class-points-reverse", "POST",
                                 {"class_id": class_id, "entry_id": target["id"], "reason": "  "},
                                 cookie=teacher["cookie"])
        self.assertEqual(empty_reason[0], 400, empty_reason[1])

        status, data, _ = self.call("/api/essay/class-points-reverse", "POST",
                                    {"class_id": class_id, "entry_id": target["id"],
                                     "reason": "동명이인 확인"}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.assertTrue(data["entry"]["reversed"])
        self.assertEqual(data["account"]["balance"], 1)
        replay = self.call("/api/essay/class-points-reverse", "POST",
                            {"class_id": class_id, "entry_id": target["id"],
                             "reason": "중복 시도"}, cookie=teacher["cookie"])
        self.assertEqual(replay[0], 409, replay[1])
        self.assertEqual(replay[1].get("code"), "STORE_CANNOT_REVERSE")

        redemption = next(entry for entry in self.ledger(teacher, class_id, student["id"])["entries"]
                          if entry["kind"] == "redemption")
        cannot = self.call("/api/essay/class-points-reverse", "POST",
                           {"class_id": class_id, "entry_id": redemption["id"],
                            "reason": "교환 정정 시도"}, cookie=teacher["cookie"])
        self.assertEqual(cannot[0], 400, cannot[1])

        kinds = [entry["kind"] for entry in self.ledger(teacher, class_id, student["id"])["entries"]]
        self.assertIn("reversal", kinds)
        self.assertGreaterEqual(self.state(student, class_id)["account"]["balance"], 0)

    def test_permissions_isolation_origin_and_disabled_store(self):
        teacher_a, class_a, roster_a = self.classroom()
        teacher_b = self.register_teacher("points-b")
        class_b = self.create_class(teacher_b, "합성 다른 반")
        student_b = self.create_student(teacher_b, class_b["id"], name="합성 다른 학생", number="01")

        status, data, _ = self.call("/api/essay/class-points-state" + self._query(class_id=class_a),
                                    cookie=teacher_b["cookie"])
        self.assertEqual(status, 403, data)
        status, data, _ = self.call("/api/essay/class-points-behavior-save", "POST",
                                    {"class_id": class_a, "label": "무단", "points": 1},
                                    cookie=teacher_b["cookie"])
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "CLASS_ACCESS_DENIED")

        status, data, _ = self.call("/api/essay/class-points-award", "POST",
                                    {"class_id": class_a, "behavior_id": "x" * 32,
                                     "student_ids": [roster_a[0]["id"]], "request_id": uuid.uuid4().hex},
                                    cookie=roster_a[0]["cookie"])
        self.assertEqual(status, 403, data)
        status, data, _ = self.call("/api/essay/class-points-state" + self._query(class_id=class_b["id"]),
                                    cookie=roster_a[0]["cookie"])
        self.assertEqual(status, 403, data)

        self.store(teacher_a, class_a)
        behavior_id = self.behavior(teacher_a, class_a)
        status, data, _ = self.call("/api/essay/class-points-award", "POST",
                                    {"class_id": class_a, "behavior_id": behavior_id,
                                     "student_ids": [student_b["id"]], "request_id": uuid.uuid4().hex},
                                    cookie=teacher_a["cookie"])
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "CLASS_ACCESS_DENIED")

        status, data, _ = self.call("/api/essay/class-points-settings", "POST",
                                    {"class_id": class_a, "enabled": True},
                                    cookie=teacher_a["cookie"], origin="https://foreign.invalid")
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "ORIGIN_REJECTED")

    def test_store_disabled_blocks_awards_and_requests(self):
        teacher, class_id, roster = self.classroom(students=1)
        student = roster[0]
        behavior_id = self.behavior(teacher, class_id)
        reward_id = self.reward(teacher, class_id)
        status, data, _ = self.call("/api/essay/class-points-award", "POST",
                                    {"class_id": class_id, "behavior_id": behavior_id,
                                     "student_ids": [student["id"]], "request_id": uuid.uuid4().hex},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "STORE_DISABLED")
        status, data, _ = self.call("/api/essay/class-points-redeem", "POST",
                                    {"class_id": class_id, "reward_id": reward_id,
                                     "request_id": uuid.uuid4().hex},
                                    cookie=student["cookie"])
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "STORE_DISABLED")

        # A student cannot infer another class's store state.
        other_teacher = self.register_teacher("points-c")
        other_class = self.create_class(other_teacher, "합성 세 번째 반")
        self.create_student(other_teacher, other_class["id"], name="합성 세 번째 학생", number="01")
        status, data, _ = self.call("/api/essay/class-points-state" + self._query(class_id=other_class["id"]),
                                    cookie=student["cookie"])
        self.assertEqual(status, 403, data)

    def test_ledger_is_append_only_and_audited(self):
        teacher, class_id, roster = self.classroom(students=1)
        student = roster[0]
        self.store(teacher, class_id)
        behavior_id = self.behavior(teacher, class_id, points=2)
        self.score(teacher, class_id, behavior_id, [student["id"]], note="합성 적립")
        entries = self.ledger(teacher, class_id, student["id"])["entries"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["kind"], "award")
        self.assertEqual(entries[0]["points"], 2)
        self.assertEqual(entries[0]["reason"], "합성 적립")
        self.assertEqual(entries[0]["actor_role"], "teacher")

        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        rows = [row.to_dict() for row in admin.db.collection("auditLogs").where(
            "actor_id", "==", teacher["id"]).stream()]
        actions = {row.get("action") for row in rows}
        self.assertIn("class_point_settings_saved", actions)
        self.assertIn("class_point_behavior_saved", actions)
        self.assertIn("class_point_awarded", actions)

        # No delete endpoint exists for ledger entries: only the documented
        # actions are accepted, and an unknown action cannot remove history.
        status, _, _ = self.call("/api/essay/class-points-entry-delete", "POST",
                                 {"class_id": class_id, "entry_id": entries[0]["id"]},
                                 cookie=teacher["cookie"])
        self.assertNotEqual(status, 200)
        self.assertEqual(len(self.ledger(teacher, class_id, student["id"])["entries"]), 1)

    def test_owner_cleanup_removes_student_records_but_keeps_catalogue(self):
        teacher, class_id, roster = self.classroom(students=2)
        first, second = roster
        self.store(teacher, class_id, notice_text="합성 안내문")
        behavior_id = self.behavior(teacher, class_id, "합성 행동", 3)
        reward_id = self.reward(teacher, class_id, cost=2, limit=1, stock=2)
        self.score(teacher, class_id, behavior_id, [first["id"], second["id"]], note="합성 적립")
        self.redeem(second, class_id, reward_id)

        before = self.state(teacher, class_id)
        self.assertTrue(before["entries"])
        self.assertTrue(before["requests"])
        self.assertTrue(any(account["balance"] for account in before["accounts"]))
        self.assertTrue(any(account["held"] for account in before["accounts"]))

        # A co-teacher may read the store but can never clean it.
        co = self.register_teacher("points-co")
        self.grant(teacher, class_id, co)
        self.assertTrue(self.state(co, class_id)["settings"]["enabled"])
        status, data, _ = self.call("/api/essay/class-points-reset", "POST",
                                    {"class_id": class_id, "confirmed": True},
                                    cookie=co["cookie"])
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "ROSTER_OWNER_REQUIRED")

        # Students cannot clean the class store either.
        status, data, _ = self.call("/api/essay/class-points-reset", "POST",
                                    {"class_id": class_id, "confirmed": True},
                                    cookie=first["cookie"])
        self.assertEqual(status, 403, data)

        # Nothing is deleted without the explicit confirmation flag.
        status, data, _ = self.call("/api/essay/class-points-reset", "POST",
                                    {"class_id": class_id}, cookie=teacher["cookie"])
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "CONFIRMATION_REQUIRED")
        self.assertTrue(self.state(teacher, class_id)["entries"])

        status, data, _ = self.call("/api/essay/class-points-reset", "POST",
                                    {"class_id": class_id, "confirmed": True},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(data["status"], "deleted")
        self.assertEqual(data["counts"]["accounts"], 2)
        self.assertGreaterEqual(data["counts"]["entries"], 2)
        self.assertEqual(data["counts"]["requests"], 1)

        # Student accounts, ledger rows and requests are gone; the teacher
        # catalogue and store settings survive so the class can reuse them.
        after = self.state(teacher, class_id)
        self.assertTrue(after["settings"]["enabled"])
        self.assertEqual(after["settings"]["notice"], "합성 안내문")
        self.assertEqual(len(after["behaviors"]), 1)
        self.assertEqual(len(after["rewards"]), 1)
        self.assertTrue(all(account["balance"] == 0 and account["held"] == 0
                            and account["total_awarded"] == 0
                            for account in after["accounts"]))
        self.assertEqual(after["entries"], [])
        self.assertEqual(after["requests"], [])

        own = self.state(first, class_id)
        self.assertEqual(own["account"]["balance"], 0)
        self.assertEqual(own["entries"], [])
        self.assertEqual(own["requests"], [])

        # The store remains usable after cleanup.
        self.score(teacher, class_id, behavior_id, [first["id"]])
        self.assertEqual(self.state(first, class_id)["account"]["balance"], 3)

        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        rows = [row.to_dict() for row in admin.db.collection("auditLogs").where(
            "actor_id", "==", teacher["id"]).stream()]
        reset_rows = [row for row in rows if row.get("action") == "class_point_records_reset"]
        self.assertEqual(len(reset_rows), 1)
        self.assertEqual(reset_rows[0]["target_id"], class_id)
        self.assertEqual(reset_rows[0]["details"]["counts"]["accounts"], 2)
        self.assertEqual(reset_rows[0]["details"]["kept"],
                         ["settings", "behaviors", "rewards"])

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
                ("auditLogs", "actor_id"),
            ):
                for row in admin.db.collection(collection).where(field, "==", tid).stream():
                    track(row.reference)
            for room in admin.db.collection("classes").where("owner_id", "==", tid).stream():
                for collection in STORE_COLLECTIONS:
                    for row in admin.db.collection(collection).where(
                            "class_id", "==", room.id).stream():
                        track(row.reference)
                for member in admin.db.collection("classMemberships").where(
                        "class_id", "==", room.id).stream():
                    track(member.reference)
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


class ClassPointStoreSurfaceTests(unittest.TestCase):
    """Non-emulator checks for backup scope, indexes, bundles and privacy text."""

    NEW_COLLECTIONS = {
        "classPointSettings", "classPointBehaviors", "classPointRewards",
        "classPointAccounts", "classPointEntries", "classPointRequests",
    }

    def test_backup_scope_covers_store_without_restoring_derived_balances(self):
        from cloud.backup_scope import DOC_CLASS, WHERE_CLASS, included_rules, rule_for, validate_coverage
        self.assertTrue(validate_coverage())
        included = {rule.collection for rule in included_rules()}
        self.assertTrue(self.NEW_COLLECTIONS <= included)
        for name in self.NEW_COLLECTIONS:
            rule = rule_for(name)
            if name == "classPointSettings":
                self.assertIn((DOC_CLASS, None), rule.links, name)
            else:
                self.assertIn((WHERE_CLASS, "class_id"), rule.links, name)
        from cloud.backup_service import RESTORE_COLLECTIONS
        self.assertFalse(self.NEW_COLLECTIONS & set(RESTORE_COLLECTIONS))

    def test_indexes_cover_ledger_and_request_paging(self):
        config = json.loads((ROOT / "cloud" / "firestore.indexes.json").read_text(encoding="utf-8"))
        # The file mirrors the live export, which adds the implicit __name__ field and density.
        indexes = [{"collectionGroup": index["collectionGroup"], "queryScope": index["queryScope"],
                    "fields": [field for field in index["fields"] if field["fieldPath"] != "__name__"]}
                   for index in config["indexes"]]
        self.assertIn(
            {"collectionGroup": "classPointEntries", "queryScope": "COLLECTION",
             "fields": [{"fieldPath": "class_id", "order": "ASCENDING"},
                        {"fieldPath": "created_at", "order": "DESCENDING"}]}, indexes)
        self.assertIn(
            {"collectionGroup": "classPointEntries", "queryScope": "COLLECTION",
             "fields": [{"fieldPath": "class_id", "order": "ASCENDING"},
                        {"fieldPath": "student_id", "order": "ASCENDING"},
                        {"fieldPath": "created_at", "order": "DESCENDING"}]}, indexes)
        self.assertIn(
            {"collectionGroup": "classPointRequests", "queryScope": "COLLECTION",
             "fields": [{"fieldPath": "class_id", "order": "ASCENDING"},
                        {"fieldPath": "student_id", "order": "ASCENDING"},
                        {"fieldPath": "status", "order": "ASCENDING"},
                        {"fieldPath": "requested_at", "order": "DESCENDING"}]}, indexes)

    def test_bundle_and_deploy_include_store_module(self):
        prepare = (ROOT / "scripts" / "firebase_prepare.py").read_text(encoding="utf-8")
        deploy = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
        extensions = (ROOT / "cloud" / "learning_extensions.py").read_text(encoding="utf-8")
        self.assertIn("cloud/site/cloud-class-points-ui.js", prepare)
        self.assertIn("cloud/class_point_store.py", deploy)
        self.assertIn("!cloud/class_point_store.py", dockerignore)
        self.assertIn('"class-points-reset"', extensions)
        self.assertIn("reset_student_records", extensions)

    def test_ui_has_no_ranking_or_cross_student_balance_view(self):
        ui = (ROOT / "cloud" / "site" / "cloud-class-points-ui.js").read_text(encoding="utf-8")
        self.assertIn("class-points-state", ui)
        self.assertIn("class-points-ledger", ui)
        self.assertIn("다른 학생의 포인트나 순위는 보이지 않습니다", ui)
        self.assertIn("필수 학습이나 도움 제공 조건에 쓰이지 않습니다", ui)
        # The student screen never requests a class-wide account list; only the
        # teacher branch renders state.accounts, which the server gates.
        self.assertNotIn("학급 전체 합계", ui)
        self.assertNotIn("전체 순위", ui)
        self.assertIn("학생 포인트 기록 정리", ui)
        self.assertIn("행동 목록·보상·상점 설정은 유지됩니다", ui)
        self.assertIn("보관은 기록을 유지", ui)


if __name__ == "__main__":
    unittest.main()
