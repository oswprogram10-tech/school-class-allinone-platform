"""Real demo integration of independently delivered learning/backup API contracts."""
import unittest
import uuid
from unittest.mock import patch
import test_firebase_assessment_data as fixtures
from cloud.identity import IdentityService


@unittest.skipUnless(fixtures.EMULATOR_SETTINGS is not None, fixtures.EMULATOR_REASON)
class CompletionIntegrationTests(unittest.TestCase):
    setUpClass = classmethod(fixtures.FirebaseAssessmentDataTests.setUpClass.__func__)
    tearDownClass = classmethod(fixtures.FirebaseAssessmentDataTests.tearDownClass.__func__)
    setUp = fixtures.FirebaseAssessmentDataTests.setUp
    call = fixtures.FirebaseAssessmentDataTests.call
    _json = staticmethod(fixtures.FirebaseAssessmentDataTests._json)
    _cookie = staticmethod(fixtures.FirebaseAssessmentDataTests._cookie)
    register_teacher = fixtures.FirebaseAssessmentDataTests.register_teacher
    create_class = fixtures.FirebaseAssessmentDataTests.create_class
    create_student = fixtures.FirebaseAssessmentDataTests.create_student
    setup_problem_and_curriculum = fixtures.FirebaseAssessmentDataTests.setup_problem_and_curriculum
    _cleanup = fixtures.FirebaseAssessmentDataTests._cleanup

    def test_lesson_api_and_encrypted_offline_key(self):
        status, error, _ = self.call("/api/essay/lesson-preflight?class_id=synthetic")
        self.assertEqual(status, 401, error)
        teacher = self.register_teacher("completion")
        room = self.create_class(teacher); student = self.create_student(teacher, room["id"])
        db = IdentityService(self.settings).db
        self.addCleanup(self.clean_extensions, teacher["id"], student["id"], room["id"])
        status, error, _ = self.call("/api/essay/lesson-open", "POST", {"class_id": room["id"]},
                                     teacher["cookie"], origin="https://unexpected.invalid")
        self.assertEqual(status, 403, error)
        self.assertEqual(error.get("code"), "ORIGIN_REJECTED")
        status, result, _ = self.call("/api/essay/lesson-preflight?class_id=" + room["id"], cookie=teacher["cookie"])
        self.assertEqual(status, 200, result); self.assertIsNone(result["free_bytes"])
        status, opened, _ = self.call("/api/essay/lesson-open", "POST", {"class_id": room["id"]}, teacher["cookie"])
        self.assertEqual(status, 200, opened); self.assertEqual(len(opened["cards"]), 1)
        token = opened["cards"][0]["token"]
        self.assertNotIn(token, str([s.to_dict() for s in db.collection("lessonEntryTokens").where("class_id", "==", room["id"]).stream()]))
        self.assertEqual(self.call("/api/essay/lesson-login", "POST", {"token": token})[0], 200)
        self.assertEqual(self.call("/api/essay/lesson-login", "POST", {"token": token})[0], 401)
        first = self.call("/api/essay/offline-key", cookie=student["cookie"])
        second = self.call("/api/essay/offline-key", cookie=student["cookie"])
        self.assertEqual(first[0], 200, first[1]); self.assertEqual(first[1], second[1])
        stored = db.collection("studentOfflineKeys").document(student["id"]).get().to_dict()
        self.assertNotIn(first[1]["key"], str(stored))
        status, closed, _ = self.call("/api/essay/lesson-close", "POST", {"id": opened["id"]}, teacher["cookie"])
        self.assertEqual(status, 200, closed); self.assertNotEqual(closed["backup"], "saved")

    def test_backup_policy_isolation_and_operator_auth(self):
        status, data, _ = self.call("/api/essay/backup-policy")
        self.assertEqual(status, 401, data)
        teacher = self.register_teacher("backup-route")
        room = self.create_class(teacher)
        self.addCleanup(self.clean_extensions, teacher["id"], None, room["id"])
        status, data, _ = self.call("/api/essay/backup-policy", cookie=teacher["cookie"])
        self.assertEqual(status, 200, data); self.assertFalse(data["enabled"])
        status, error, _ = self.call("/api/essay/backup-create", "POST", {}, teacher["cookie"],
                                     origin="https://unexpected.invalid")
        self.assertEqual(status, 403, error)
        self.assertEqual(error.get("code"), "ORIGIN_REJECTED")
        status, error, _ = self.call("/api/essay/backup-create", "POST", {}, teacher["cookie"])
        self.assertEqual(status, 400, error)
        self.assertEqual(self.call("/internal/backup/run-due", "POST", {})[0], 503)

    def test_engine_admission_replay_scope_fencing_and_revocation(self):
        from cloud.engine_bridge import EngineBridge
        from cloud.game_service import GameService
        from cloud.evaluation_materials import EvaluationMaterialsService
        from cloud.identity import IdentityError
        teacher=self.register_teacher("engine-bridge")
        room=self.create_class(teacher); student=self.create_student(teacher,room["id"])
        identity=IdentityService(self.settings); db=identity.db
        bridge=EngineBridge(identity,GameService(identity),EvaluationMaterialsService(identity))
        actor=identity.session(student["cookie"])
        status,added,_=self.call("/api/games/alley8/library-add","POST",{},teacher["cookie"])
        self.assertEqual(status,200,added)
        status,started,_=self.call("/api/games/alley8/start","POST",{"class_id":room["id"]},teacher["cookie"])
        self.assertEqual(status,200,started)
        self.addCleanup(self.clean_engine,room["id"])
        with patch.dict("os.environ",{"THINKGROW_ENGINE_ORIGIN":"http://127.0.0.1:19876"}):
            with self.assertRaises(IdentityError) as error:
                bridge.issue(actor,"alley8",{"class_id":room["id"]},student["cookie"])
            self.assertEqual(error.exception.code,"ROOM_NOT_JOINED")
            self.assertEqual(self.call("/api/games/alley8/join","POST",{"class_id":room["id"],"room_code":started["room_code"]},student["cookie"])[0],200)
            ticket=bridge.issue(actor,"alley8",{"class_id":room["id"]},student["cookie"])
        self.assertNotIn(ticket["token"],ticket["launch_url"])
        session=bridge.exchange({"token":ticket["token"]})
        with self.assertRaises(IdentityError):bridge.exchange({"token":ticket["token"]})
        request={"session":session["session"],"game_id":"alley8","runtime_id":"synthetic-runtime"}
        self.assertEqual(bridge.authorize(request)["actor_id"],student["id"])
        lease=bridge.lease({**request,"load":True})
        with self.assertRaises(IdentityError) as error:
            bridge.lease({**request,"runtime_id":"competing-runtime"})
        self.assertEqual(error.exception.code,"ENGINE_LEASE_BUSY")
        state={"quizData":[],"students":[],"roomCode":"4321"}
        checkpoint={"game_id":"alley8","class_id":room["id"],"runtime_id":"synthetic-runtime","fence":lease["fence"],"state":state}
        self.assertTrue(bridge.checkpoint(checkpoint)["saved"])
        self.assertEqual(bridge.lease({**request,"load":True})["state"],state)
        with self.assertRaises(IdentityError) as error:bridge.checkpoint({**checkpoint,"fence":lease["fence"]+1})
        self.assertEqual(error.exception.code,"ENGINE_LEASE_LOST")
        db.collection("classMemberships").document(room["id"]+"__"+student["id"]).update({"active":False})
        with self.assertRaises(IdentityError):bridge.authorize(request)

    def clean_engine(self,class_id):
        from cloud.evaluation_materials import EvaluationMaterialsService
        identity=IdentityService(self.settings); db=identity.db; materials=EvaluationMaterialsService(identity)
        for collection in ("engineEntryTokens","engineSessions","engineStates","gameRooms"):
            for snap in db.collection(collection).where("class_id","==",class_id).stream():
                if collection=="engineStates":
                    data=snap.to_dict();materials.bucket.blob(data["object"]).delete(if_generation_match=data["generation"])
                snap.reference.delete();self.assertFalse(snap.reference.get().exists)
        for collection in ("engineLeases","gameScopes"):
            ref=db.collection(collection).document("alley8");snap=ref.get()
            if snap.exists and snap.to_dict().get("class_id")==class_id:ref.delete()

    def test_class_signin_link_shows_numbers_and_still_needs_the_code(self):
        teacher = self.register_teacher("class-link")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"], name="합성 번호 학생", number="07")
        self.addCleanup(self.clean_extensions, teacher["id"], student["id"], room["id"])
        db = IdentityService(self.settings).db
        self.addCleanup(lambda: [r.reference.delete() for r in db.collection("classSigninLinks").where("class_id", "==", room["id"]).stream()])
        status, error, _ = self.call("/api/essay/class-signin-link", "POST", {"class_id": room["id"], "op": "issue"})
        self.assertEqual(status, 401, error)
        status, state, _ = self.call("/api/essay/class-signin-link", "POST", {"class_id": room["id"], "op": "status"}, teacher["cookie"])
        self.assertEqual(status, 200, state); self.assertFalse(state["active"])
        status, state, _ = self.call("/api/essay/class-signin-link", "POST", {"class_id": room["id"], "op": "issue"}, teacher["cookie"])
        self.assertEqual(status, 200, state); self.assertTrue(state["active"])
        token = state["token"]
        self.assertFalse(db.collection("classSigninLinks").document(token).get().exists, "link is keyed by digest")
        status, roster, _ = self.call("/api/essay/class-roster", "POST", {"token": token})
        self.assertEqual(status, 200, roster)
        self.assertEqual([s["number"] for s in roster["students"]], ["07"])
        self.assertNotIn("합성 번호 학생", str(roster)); self.assertNotIn(student["login"], str(roster)); self.assertNotIn(student["id"], str(roster))
        key = roster["students"][0]["key"]
        wrong = "000000" if student["code"] != "000000" else "000001"
        status, error, _ = self.call("/api/essay/class-login", "POST", {"token": token, "key": key, "code": wrong})
        self.assertEqual(status, 401, error)
        status, error, _ = self.call("/api/essay/class-login", "POST", {"token": token, "key": "f" * 24, "code": student["code"]})
        self.assertEqual(status, 401, error)
        status, user, headers = self.call("/api/essay/class-login", "POST", {"token": token, "key": key, "code": student["code"]})
        self.assertEqual(status, 200, user); self.assertEqual(user["id"], student["id"])
        status, state2, _ = self.call("/api/essay/class-signin-link", "POST", {"class_id": room["id"], "op": "issue"}, teacher["cookie"])
        self.assertEqual(status, 200, state2); self.assertNotEqual(state2["token"], token)
        self.assertEqual(self.call("/api/essay/class-roster", "POST", {"token": token})[0], 404)
        self.assertEqual(self.call("/api/essay/class-signin-link", "POST", {"class_id": room["id"], "op": "stop"}, teacher["cookie"])[1]["active"], False)
        self.assertEqual(self.call("/api/essay/class-roster", "POST", {"token": state2["token"]})[0], 404)

    def test_class_code_cards_are_owner_only_and_audited(self):
        teacher = self.register_teacher("code-cards")
        other = self.register_teacher("code-cards-other")
        room = self.create_class(teacher)
        first = self.create_student(teacher, room["id"], name="합성 카드 학생", number="2")
        second = self.create_student(teacher, room["id"], name="합성 카드 친구", number="10")
        self.addCleanup(self.clean_extensions, teacher["id"], first["id"], room["id"])
        status, error, _ = self.call("/api/essay/account", "POST", {"action": "view-class-codes", "class_id": room["id"]}, first["cookie"])
        self.assertIn(status, (401, 403), error)
        status, error, _ = self.call("/api/essay/account", "POST", {"action": "view-class-codes", "class_id": room["id"]}, other["cookie"])
        self.assertIn(status, (403, 404), error)
        status, data, _ = self.call("/api/essay/account", "POST", {"action": "view-class-codes", "class_id": room["id"]}, teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual([(c["number"], c["code"], c["login"]) for c in data["cards"]],
                         [("2", first["code"], first["login"]), ("10", second["code"], second["login"])])
        db = IdentityService(self.settings).db
        audits = [a.to_dict() for a in db.collection("auditLogs").where("target_id", "==", room["id"]).stream()]
        self.assertTrue(any(a.get("action") == "view_class_access_codes" for a in audits))
        self.assertNotIn(first["code"], str(audits))

    def test_picture_password_is_optional_hashed_and_numeric_recovery_stays(self):
        status, catalog, _ = self.call("/api/essay/picture-catalog")
        self.assertEqual(status, 200, catalog)
        self.assertEqual(catalog["length"], 5)
        self.assertEqual(len(catalog["icons"]), 16)
        teacher = self.register_teacher("picture")
        room = self.create_class(teacher); student = self.create_student(teacher, room["id"])
        self.addCleanup(self.clean_extensions, teacher["id"], student["id"], room["id"])
        sequence = ["apple", "sun", "cat", "moon", "star"]
        wrong_sequence = ["apple", "sun", "cat", "moon", "fish"]
        wrong_code = "000000" if student["code"] != "000000" else "000001"

        status, error, _ = self.call("/api/essay/picture-login", "POST",
                                     {"login": student["login"], "sequence": sequence})
        self.assertEqual(status, 401, error)
        self.assertEqual(error.get("code"), "INVALID_CREDENTIALS")
        status, picture, _ = self.call("/api/essay/picture-password", "POST",
                                       {"action": "status"}, student["cookie"])
        self.assertEqual(status, 200, picture); self.assertFalse(picture["enabled"])

        status, error, _ = self.call("/api/essay/picture-password", "POST",
                                     {"action": "set", "password": wrong_code, "sequence": sequence},
                                     student["cookie"])
        self.assertEqual(status, 401, error)
        status, error, _ = self.call("/api/essay/picture-password", "POST",
                                     {"action": "set", "password": student["code"],
                                      "sequence": ["apple", "sun"]}, student["cookie"])
        self.assertEqual(status, 400, error)
        status, saved, _ = self.call("/api/essay/picture-password", "POST",
                                     {"action": "set", "password": student["code"], "sequence": sequence},
                                     student["cookie"])
        self.assertEqual(status, 200, saved); self.assertTrue(saved["enabled"])
        record = IdentityService(self.settings).db.collection("students").document(student["id"]).get().to_dict()
        self.assertNotEqual(record.get("picture_hash"), None)
        self.assertNotEqual(record.get("picture_hash"), sequence)
        self.assertNotIn(sequence[0], str(record.get("picture_hash")))
        self.assertEqual(record.get("picture_length"), 5)
        self.assertEqual(record.get("picture_catalog_version"), 1)

        status, error, _ = self.call("/api/essay/picture-login", "POST",
                                     {"login": student["login"], "sequence": wrong_sequence})
        self.assertEqual(status, 401, error)
        status, logged_in, headers = self.call("/api/essay/picture-login", "POST",
                                               {"login": student["login"], "sequence": sequence})
        self.assertEqual(status, 200, logged_in)
        self.assertTrue(self._cookie(headers))
        status, numeric, _ = self.call("/api/essay/login", "POST",
                                       {"login": student["login"], "password": student["code"]})
        self.assertEqual(status, 200, numeric)
        status, _, _ = self.call("/api/essay/picture-login", "POST",
                                 {"login": teacher["email"], "sequence": sequence})
        self.assertEqual(status, 401)

        status, error, _ = self.call("/api/essay/picture-password", "POST",
                                     {"action": "disable", "password": wrong_code}, student["cookie"])
        self.assertEqual(status, 401, error)
        status, disabled, _ = self.call("/api/essay/picture-password", "POST",
                                        {"action": "disable", "password": student["code"]},
                                        student["cookie"])
        self.assertEqual(status, 200, disabled); self.assertFalse(disabled["enabled"])
        self.assertEqual(self.call("/api/essay/picture-login", "POST",
                                   {"login": student["login"], "sequence": sequence})[0], 401)
        self.assertEqual(self.call("/api/essay/login", "POST",
                                   {"login": student["login"], "password": student["code"]})[0], 200)

        self.assertEqual(self.call("/api/essay/picture-password", "POST",
                                   {"action": "set", "password": student["code"], "sequence": sequence},
                                   student["cookie"])[0], 200)
        status, reissued, _ = self.call("/api/essay/account", "POST",
                                        {"action": "reissue", "class_id": room["id"],
                                         "student_id": student["id"]}, teacher["cookie"])
        self.assertEqual(status, 200, reissued)
        self.assertTrue(reissued.get("code"))
        self.assertEqual(self.call("/api/essay/picture-login", "POST",
                                   {"login": student["login"], "sequence": sequence})[0], 401)
        self.assertEqual(self.call("/api/essay/login", "POST",
                                   {"login": student["login"], "password": reissued["code"]})[0], 200)

        limited = self.create_student(teacher, room["id"], name="합성 잠금 학생", number="02")
        for _ in range(5):
            self.assertEqual(self.call("/api/essay/picture-login", "POST",
                                       {"login": limited["login"], "sequence": sequence})[0], 401)
        status, error, _ = self.call("/api/essay/picture-login", "POST",
                                     {"login": limited["login"], "sequence": sequence})
        self.assertEqual(status, 429, error)
        self.assertEqual(error.get("code"), "RATE_LIMITED")

    def clean_extensions(self, owner, student, class_id):
        db = IdentityService(self.settings).db
        for collection in ("lessons", "lessonEntryTokens", "privacyRequests", "supportProfiles", "scaffoldUsageLogs"):
            for row in db.collection(collection).where("class_id", "==", class_id).stream():
                row.reference.delete(); self.assertFalse(row.reference.get().exists)
        for collection, ident in (("studentOfflineKeys", student), ("backupPolicies", owner)):
            if ident:
                ref = db.collection(collection).document(ident); ref.delete(); self.assertFalse(ref.get().exists)
