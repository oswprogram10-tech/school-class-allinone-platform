"""Synthetic emulator tests for B12 teacher-controlled seating and groups.

Safety & Scope
--------------
* Runs only against the local ``demo-think-grow`` Auth+Firestore emulators.
  A normal ``python -m unittest`` run skips this module entirely.
* Every teacher, class, student, seat and group is synthetic. No production
  account, student record, key or certificate is used, and no deployment, push
  or real-data mutation happens here.
* The plan is verified to be manual and minimal: seat coordinates and group
  membership only, with no personality, relationship, health or grade fields.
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
    "B12 seating tests need the demo Auth+Firestore emulators "
    "(FIREBASE_AUTH_EMULATOR_HOST and FIRESTORE_EMULATOR_HOST with demo-think-grow)"
)


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class FirebaseSeatingChartTests(unittest.TestCase):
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

    def classroom(self, students=3):
        teacher = self.register_teacher("seating")
        room = self.create_class(teacher)
        roster = [self.create_student(teacher, room["id"], name=f"합성 학생 {index + 1}",
                                      number=f"{index + 1:02d}") for index in range(students)]
        return teacher, room["id"], roster

    def state(self, actor, class_id):
        status, data, _ = self.call("/api/essay/seating-state" + self._query(class_id=class_id),
                                    cookie=actor["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def save(self, teacher, payload):
        status, data, _ = self.call("/api/essay/seating-save", "POST", payload,
                                    cookie=teacher["cookie"])
        return status, data

    def restore(self, teacher, payload):
        status, data, _ = self.call("/api/essay/seating-restore", "POST", payload,
                                    cookie=teacher["cookie"])
        return status, data

    def reset(self, actor, payload):
        status, data, _ = self.call("/api/essay/seating-reset", "POST", payload,
                                    cookie=actor["cookie"])
        return status, data

    def plan(self, class_id, assignments, expected=0, groups=None, rows=3, cols=3,
             blocked=None, randomized=False, **extra):
        payload = {
            "class_id": class_id,
            "layout": {"rows": rows, "cols": cols, "blocked": blocked or []},
            "assignments": assignments,
            "groups": groups or [],
            "randomized": randomized,
            "expected_revision": expected,
        }
        payload.update(extra)
        return payload

    # -------------------------------------------------------------------- tests
    def test_teacher_manual_plan_and_student_sees_only_own_seat_and_group(self):
        teacher, class_id, roster = self.classroom(3)
        first, second, third = roster

        empty = self.state(teacher, class_id)
        self.assertEqual(empty["revision"], 0)
        self.assertEqual(empty["assignments"], [])
        self.assertEqual(empty["groups"], [])
        self.assertEqual(empty["layout"], {"rows": 5, "cols": 6, "blocked": []})
        self.assertEqual(len(empty["roster"]), 3)
        self.assertTrue(all(row["row"] is None for row in empty["roster"]))

        status, data = self.save(teacher, self.plan(class_id, [
            {"student_id": first["id"], "row": 1, "col": 1},
            {"student_id": second["id"], "row": 1, "col": 2},
            {"student_id": third["id"], "row": 2, "col": 1},
        ], groups=[{"id": "g1", "name": "1모둠", "student_ids": [first["id"], second["id"]]}],
           blocked=["3-3"], randomized=True))
        self.assertEqual(status, 200, data)
        self.assertEqual(data["status"], "saved")
        self.assertEqual(data["revision"], 1)
        self.assertTrue(data["randomized"])
        self.assertEqual(len(data["state"]["assignments"]), 3)
        self.assertEqual(data["state"]["groups"][0]["name"], "1모둠")
        self.assertEqual(data["state"]["history"], [])

        own = self.state(first, class_id)
        self.assertEqual(own["role"], "student")
        self.assertEqual(own["seat"], {"row": 1, "col": 1})
        self.assertEqual(own["group"], {"id": "g1", "name": "1모둠"})
        self.assertTrue(own["randomized"])
        for hidden in ("roster", "assignments", "groups", "history", "layout"):
            self.assertNotIn(hidden, own)
        rendered = json.dumps(own, ensure_ascii=False)
        self.assertNotIn(second["name"], rendered)
        self.assertNotIn(third["name"], rendered)

        ungrouped = self.state(third, class_id)
        self.assertEqual(ungrouped["seat"], {"row": 2, "col": 1})
        self.assertIsNone(ungrouped["group"])

    def test_validation_rejects_duplicate_or_out_of_range_placements(self):
        teacher, class_id, roster = self.classroom(2)
        first, second = roster

        cases = [
            (self.plan(class_id, [{"student_id": first["id"], "row": 1, "col": 1},
                                  {"student_id": first["id"], "row": 1, "col": 2}]),
             "SEATING_DUPLICATE_STUDENT"),
            (self.plan(class_id, [{"student_id": first["id"], "row": 1, "col": 1},
                                  {"student_id": second["id"], "row": 1, "col": 1}]),
             "SEATING_DUPLICATE_SEAT"),
            (self.plan(class_id, [{"student_id": first["id"], "row": 1, "col": 1}],
                       blocked=["1-1"]),
             "SEATING_SEAT_BLOCKED"),
            (self.plan(class_id, [], groups=[{"name": "같은 모둠"}, {"name": "같은 모둠"}]),
             "SEATING_DUPLICATE_GROUP"),
            (self.plan(class_id, [], groups=[{"name": "1모둠", "student_ids": [first["id"]]},
                                             {"name": "2모둠", "student_ids": [first["id"]]}]),
             "SEATING_DUPLICATE_GROUP_MEMBER"),
            (self.plan(class_id, [{"student_id": first["id"], "row": 4, "col": 1}]),
             "INVALID_REQUEST"),
            (self.plan(class_id, [{"student_id": first["id"], "row": 0, "col": 1}]),
             "INVALID_REQUEST"),
            (self.plan(class_id, [], rows=13),
             "INVALID_REQUEST"),
            (self.plan(class_id, [], rows=1, cols=1,
                       groups=[{"name": f"모둠 {index}"} for index in range(13)]),
             "SEATING_LIMIT_REACHED"),
        ]
        for payload, expected_code in cases:
            status, data = self.save(teacher, payload)
            self.assertEqual(status, 400, (expected_code, data))
            self.assertEqual(data.get("code"), expected_code, data)

        # A student from another class is never accepted just because the id exists.
        other_teacher = self.register_teacher("seating-other")
        other_class = self.create_class(other_teacher, "합성 다른 반")
        outsider = self.create_student(other_teacher, other_class["id"], name="합성 다른 학생", number="01")
        status, data = self.save(teacher, self.plan(class_id, [
            {"student_id": outsider["id"], "row": 1, "col": 1}]))
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "CLASS_ACCESS_DENIED")
        self.assertEqual(self.state(teacher, class_id)["revision"], 0)

    def test_revision_conflict_history_cap_and_restore(self):
        teacher, class_id, roster = self.classroom(2)
        first, second = roster

        for revision in range(1, 13):
            status, data = self.save(teacher, self.plan(class_id, [
                {"student_id": first["id"], "row": (revision - 1) % 3 + 1, "col": 1},
                {"student_id": second["id"], "row": 1, "col": 2},
            ], expected=revision - 1))
            self.assertEqual(status, 200, data)
            self.assertEqual(data["revision"], revision)

        state = self.state(teacher, class_id)
        self.assertEqual(state["revision"], 12)
        self.assertEqual(len(state["history"]), 10)
        self.assertEqual([row["revision"] for row in state["history"]], list(range(11, 1, -1)))

        stale = self.save(teacher, self.plan(class_id, [], expected=11))
        self.assertEqual(stale[0], 409, stale[1])
        self.assertEqual(stale[1].get("code"), "SEATING_REVISION_CONFLICT")

        missing = self.restore(teacher, {"class_id": class_id, "expected_revision": 12,
                                         "revision": 1})
        self.assertEqual(missing[0], 404, missing[1])
        self.assertEqual(missing[1].get("code"), "SEATING_REVISION_NOT_FOUND")

        status, data = self.restore(teacher, {"class_id": class_id, "expected_revision": 12,
                                              "revision": 2})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["status"], "restored")
        self.assertEqual(data["source_revision"], 2)
        self.assertEqual(data["revision"], 13)
        seats = {row["student_id"]: (row["row"], row["col"])
                 for row in data["state"]["assignments"]}
        self.assertEqual(seats[first["id"]], (2, 1))
        self.assertEqual(data["state"]["history"][0]["revision"], 12)

    def test_stale_restore_is_refused_after_student_leaves(self):
        teacher, class_id, roster = self.classroom(2)
        first, second = roster
        status, data = self.save(teacher, self.plan(class_id, [
            {"student_id": first["id"], "row": 1, "col": 1},
            {"student_id": second["id"], "row": 1, "col": 2}], expected=0))
        self.assertEqual(status, 200, data)

        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        member = admin.db.collection("classMemberships").document(f"{class_id}__{first['id']}")
        member.set({"active": False}, merge=True)

        # The current teacher view only shows active class members, so the
        # departed student's seat is free for the next manual save.
        current = self.state(teacher, class_id)
        self.assertEqual([row["student_id"] for row in current["assignments"]], [second["id"]])

        status, data = self.save(teacher, self.plan(class_id, [
            {"student_id": second["id"], "row": 1, "col": 1}], expected=1))
        self.assertEqual(status, 200, data)
        status, data = self.restore(teacher, {"class_id": class_id, "expected_revision": 2,
                                              "revision": 1})
        self.assertEqual(status, 409, data)
        self.assertEqual(data.get("code"), "SEATING_STALE_REVISION")
        self.assertEqual(self.state(teacher, class_id)["revision"], 2)

    def test_permissions_cross_class_and_unknown_delete_action(self):
        teacher, class_id, roster = self.classroom(2)
        first = roster[0]
        other_teacher = self.register_teacher("seating-b")
        other_class = self.create_class(other_teacher, "합성 다른 반")
        other_student = self.create_student(other_teacher, other_class["id"],
                                            name="합성 다른 학생", number="01")

        status, data, _ = self.call("/api/essay/seating-state" + self._query(class_id=class_id),
                                    cookie=other_teacher["cookie"])
        self.assertEqual(status, 403, data)
        status, data = self.save(other_teacher, self.plan(class_id, []))
        self.assertEqual(status, 403, data)
        status, data, _ = self.call("/api/essay/seating-state" + self._query(class_id=class_id),
                                    cookie=first["cookie"])
        self.assertEqual(status, 200, data)
        status, data, _ = self.call("/api/essay/seating-state" + self._query(class_id=class_id),
                                    cookie=other_student["cookie"])
        self.assertEqual(status, 403, data)
        status, data, _ = self.call("/api/essay/seating-state" + self._query(class_id=other_class["id"]),
                                    cookie=first["cookie"])
        self.assertEqual(status, 403, data)

        status, data = self.save(first, self.plan(class_id, []))
        self.assertEqual(status, 403, data)
        status, data, _ = self.call("/api/essay/seating-save", "POST",
                                    self.plan(class_id, []), cookie=teacher["cookie"],
                                    origin="https://foreign.invalid")
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "ORIGIN_REJECTED")

        status, _, _ = self.call("/api/essay/seating-delete", "POST",
                                 {"class_id": class_id}, cookie=teacher["cookie"])
        self.assertNotEqual(status, 200)

    def test_audit_and_no_personality_fields_are_stored(self):
        teacher, class_id, roster = self.classroom(1)
        student = roster[0]
        status, data = self.save(teacher, self.plan(class_id, [
            {"student_id": student["id"], "row": 1, "col": 1}],
            personality="성격 추론", relationship="친밀도", health="의료 메모",
            grade="성적", recommendation="추천 점수"))
        self.assertEqual(status, 200, data)
        self.assertNotIn("personality", json.dumps(data["state"], ensure_ascii=False))
        self.assertNotIn("relationship", json.dumps(data["state"], ensure_ascii=False))
        self.assertNotIn("health", json.dumps(data["state"], ensure_ascii=False))

        status, data = self.save(teacher, self.plan(class_id, [
            {"student_id": student["id"], "row": 2, "col": 2}], expected=1))
        self.assertEqual(status, 200, data)
        self.assertEqual(data["revision"], 2)
        status, data = self.restore(teacher, {"class_id": class_id, "expected_revision": 2,
                                              "revision": 1})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["revision"], 3)

        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        rows = [row.to_dict() for row in admin.db.collection("auditLogs").where(
            "actor_id", "==", teacher["id"]).stream()]
        actions = {row.get("action") for row in rows}
        self.assertIn("seating_plan_saved", actions)
        self.assertIn("seating_plan_restored", actions)

    def test_owner_reset_removes_plan_and_history_only(self):
        teacher, class_id, roster = self.classroom(2)
        first, second = roster
        status, data = self.save(teacher, self.plan(class_id, [
            {"student_id": first["id"], "row": 1, "col": 1}],
            groups=[{"id": "g1", "name": "1모둠", "student_ids": [first["id"]]}]))
        self.assertEqual(status, 200, data)
        status, data = self.save(teacher, self.plan(class_id, [
            {"student_id": second["id"], "row": 2, "col": 2}], expected=1))
        self.assertEqual(status, 200, data)
        self.assertEqual(data["revision"], 2)
        self.assertEqual(len(data["state"]["history"]), 1)

        # A co-teacher with assign rights may edit the plan but not clean it.
        co = self.register_teacher("seating-co")
        status, data, _ = self.call(
            "/api/essay/class-grant-save", "POST",
            {"class_id": class_id, "login": co["email"],
             "actions": ["read", "assign"], "subjects": [], "revision": 0},
            cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(self.state(co, class_id)["revision"], 2)
        status, data = self.reset(co, {"class_id": class_id, "confirmed": True})
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "ROSTER_OWNER_REQUIRED")

        # Students and unrelated teachers are rejected as well.
        status, data = self.reset(first, {"class_id": class_id, "confirmed": True})
        self.assertEqual(status, 403, data)
        outsider = self.register_teacher("seating-outsider")
        status, data = self.reset(outsider, {"class_id": class_id, "confirmed": True})
        self.assertEqual(status, 403, data)

        # Confirmation is required and nothing is deleted before it.
        status, data = self.reset(teacher, {"class_id": class_id})
        self.assertEqual(status, 400, data)
        self.assertEqual(data.get("code"), "CONFIRMATION_REQUIRED")
        self.assertEqual(self.state(teacher, class_id)["revision"], 2)

        status, data = self.reset(teacher, {"class_id": class_id, "confirmed": True})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["counts"]["plans"], 1)
        after = self.state(teacher, class_id)
        self.assertEqual(after["revision"], 0)
        self.assertEqual(after["assignments"], [])
        self.assertEqual(after["groups"], [])
        self.assertEqual(after["history"], [])
        self.assertEqual(len(after["roster"]), 2)
        self.assertTrue(all(row["row"] is None for row in after["roster"]))

        # Cleaning again is idempotent; a fresh plan can start at revision 1.
        status, data = self.reset(teacher, {"class_id": class_id, "confirmed": True})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["counts"]["plans"], 0)
        status, data = self.save(teacher, self.plan(class_id, [
            {"student_id": first["id"], "row": 1, "col": 1}]))
        self.assertEqual(status, 200, data)
        self.assertEqual(data["revision"], 1)

        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        rows = [row.to_dict() for row in admin.db.collection("auditLogs").where(
            "actor_id", "==", teacher["id"]).stream()]
        resets = [row for row in rows if row.get("action") == "seating_plan_reset"]
        self.assertEqual(len(resets), 2)
        self.assertEqual({row["target_id"] for row in resets}, {class_id})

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
            for collection, field in (("classes", "owner_id"), ("auditLogs", "actor_id")):
                for row in admin.db.collection(collection).where(field, "==", tid).stream():
                    track(row.reference)
            for room in admin.db.collection("classes").where("owner_id", "==", tid).stream():
                track(admin.db.collection("seatingPlans").document(room.id))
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


class SeatingChartSurfaceTests(unittest.TestCase):
    """Non-emulator checks for backup scope, bundles, actions and privacy text."""

    def test_backup_scope_is_class_scoped_and_not_restored(self):
        from cloud.backup_scope import DOC_CLASS, included_rules, rule_for, validate_coverage
        self.assertTrue(validate_coverage())
        included = {rule.collection for rule in included_rules()}
        self.assertIn("seatingPlans", included)
        rule = rule_for("seatingPlans")
        self.assertEqual(rule.links, ((DOC_CLASS, None),))
        from cloud.backup_service import RESTORE_COLLECTIONS
        self.assertNotIn("seatingPlans", RESTORE_COLLECTIONS)

    def test_actions_bundle_deploy_and_docker_lists_include_seating(self):
        extensions = (ROOT / "cloud" / "learning_extensions.py").read_text(encoding="utf-8")
        prepare = (ROOT / "scripts" / "firebase_prepare.py").read_text(encoding="utf-8")
        deploy = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
        for action in ("seating-state", "seating-save", "seating-restore", "seating-reset"):
            self.assertIn('"' + action + '"', extensions)
        self.assertIn("reset_plan", extensions)
        self.assertIn("SeatingChartService", extensions)
        self.assertIn('"seatingPlans"', extensions)
        self.assertIn("cloud/site/cloud-seating-ui.js", prepare)
        self.assertIn("cloud/seating_chart.py", deploy)
        self.assertIn("!cloud/seating_chart.py", dockerignore)

    def test_ui_marks_random_as_non_recommendation_and_hides_other_students(self):
        ui = (ROOT / "cloud" / "site" / "cloud-seating-ui.js").read_text(encoding="utf-8")
        self.assertIn("무작위", ui)
        self.assertIn("추천이나 판단이 아니", ui)
        self.assertIn("다른 학생의 자리나 모둠은 보이지 않습니다", ui)
        self.assertIn("성격·친밀도·건강·성적 메모는 입력받지 않으며", ui)
        self.assertIn("좌석표 기록 정리", ui)
        self.assertIn("학생 명단과 학급 소속은 그대로입니다", ui)
        self.assertIn("보관은 기록을 유지", ui)
        self.assertNotIn("innerHTML", ui)


if __name__ == "__main__":
    unittest.main()
