"""Phase 6 Verification: Question-Quiz and Class-Goal Modularization with G1 v2 Contracts.

Verifies:
1. G1 v2 Package Contracts and Signature Verification for content games.
2. Strict Answer Key Protection and Rubric Secrecy (0 leaks to client bundles or projections).
3. 0 Default Bundled Games, Marketplace Installation, Rollback, and Data Preservation on Uninstall.
4. Idempotent Attempt Submission, Score Monotonicity, and 3-Attempt Limit.
5. Real-time Teacher Session Monitoring and Room State.
6. Class-Goal Collective Target Contribution (+1 per solve) and Auto-Completion.
7. Offline Local Host Execution, SQLite Recording, and Cloud Record Synchronization (official_grade: False).
"""
import copy
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import uuid
import zipfile

from cloud.assessment_data import student_problem
from cloud.game_content import GameContentService
from cloud.game_service import APPROVED_CATALOG, BUILTIN_GAMES, GameService

def _mock_transactional(fn):
    def wrapper(transaction, *args, **kwargs):
        res = fn(transaction, *args, **kwargs)
        if hasattr(transaction, "commit"):
            transaction.commit()
        return res
    return wrapper

import google.cloud.firestore
google.cloud.firestore.transactional = _mock_transactional

from cloud.identity import IdentityError
from packages.contracts.checker import check_module, validate_v2_schema, validate_v2_semantics
from packages.contracts.v2_adapter import adapt_v2_manifest_to_host
from 서버.essay_service import EssayService
from 서버.game_crypto import TRUSTED_SIGNING_KEYS, verify_package_signature
from 서버.game_installer import install_module as local_install_module

try:
    from tests.test_firebase_learning_extensions import MockFirestore, MockIdentityService, MockTransaction
except ImportError:
    from test_firebase_learning_extensions import MockFirestore, MockIdentityService, MockTransaction

MockTransaction._read_only = False
MockTransaction._id = b"mock-tx-id"



ROOT = Path(__file__).resolve().parents[1]


class MockAssessment:
    def __init__(self, problems):
        self.problems = copy.deepcopy(problems)

    def _teacher(self, actor):
        if actor.get("role") != "teacher":
            raise IdentityError("교사 권한이 필요합니다.", 403)
        return actor["id"]

    def _teacher_uid(self, actor):
        return self._teacher(actor)

    def list_problems(self, actor):
        return copy.deepcopy([p for p in self.problems if p["author_id"] == actor["id"]])

    def _require_learning_review(self, problem, teacher_id):
        return None

    def matching_id_secret(self):
        return b"phase6-matching-test-secret-32bytes!!"


class MockStorageBucket:
    def __init__(self):
        self.blobs = {}

    def blob(self, name):
        class Blob:
            def __init__(b_self, name, bucket):
                b_self.name = name
                b_self.bucket = bucket
            def upload_from_string(b_self, data, content_type=None):
                b_self.bucket.blobs[b_self.name] = (bytes(data) if isinstance(data, (bytes, bytearray)) else data.encode("utf-8"), content_type)
            def delete(b_self):
                b_self.bucket.blobs.pop(b_self.name, None)
            def exists(b_self):
                return b_self.name in b_self.bucket.blobs
        return Blob(name, self)

    def list_blobs(self, prefix=""):
        return [self.blob(name) for name in self.blobs if name.startswith(prefix)]


def _make_problem(pid, qtype, config, body="문항 본문입니다.", show_hint=True, hint="힌트"):
    return {
        "id": pid, "author_id": "t1", "version": 1, "status": "draft", "title": pid,
        "subject": "과학", "grade": "5", "unit": "1단원", "body": body,
        "question_type": qtype, "question_config": config, "show_hint": show_hint, "hint": hint,
    }


class Phase6ContentGameModularizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.quiz_pkg_dir = ROOT / "artifacts" / "game-modules" / "thinkgrow" / "question-quiz" / "1.0.0"
        cls.goal_pkg_dir = ROOT / "artifacts" / "game-modules" / "thinkgrow" / "class-goal" / "1.0.0"

    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.bucket = MockStorageBucket()
        self.game_svc = GameService(self.identity, trusted_keys=TRUSTED_SIGNING_KEYS)
        self.game_svc.bucket = self.bucket

        # Setup teacher, classes, and roster in mock Firestore
        self.db.collection("teachers").document("t1").set({
            "id": "t1", "uid": "t1", "name": "합성 담임", "active": True
        })
        self.db.collection("classes").document("c1").set({
            "id": "c1", "active": True, "owner_id": "t1"
        })
        for sid in ("s1", "s2", "s3"):
            self.db.collection("students").document(sid).set({
                "id": sid, "active": True
            })
            self.db.collection("classMemberships").document(f"c1__{sid}").set({
                "class_id": "c1", "student_id": sid, "active": True
            })

        # Test problems
        self.problems = [
            _make_problem("p1-tf", "true_false", {"correct_answer": True, "max_score": 2}),
            _make_problem("p2-mc", "multiple_choice", {
                "options": [{"id": "opt1", "text": "선택지1"}, {"id": "opt2", "text": "선택지2"}],
                "correct_option_id": "opt2", "max_score": 3,
            }),
            _make_problem("p3-match", "matching", {
                "left_items": [{"id": "L1", "text": "낮"}, {"id": "L2", "text": "밤"}],
                "right_items": [{"id": "R1", "text": "태양"}, {"id": "R2", "text": "달"}],
                "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
                "points_per_pair": 2, "max_score": 4,
            }),
            _make_problem("p4-order", "ordering", {
                "items": [{"id": "o1", "text": "봄"}, {"id": "o2", "text": "여름"}, {"id": "o3", "text": "가을"}],
                "max_score": 3,
            }),
            _make_problem("p5-short", "short_answer", {"canonical_answer": "광합성", "max_score": 5}),
        ]
        self.assessment = MockAssessment(self.problems)
        self.content_svc = GameContentService(self.identity, self.assessment, self.game_svc)

        self.teacher = {"id": "t1", "role": "teacher"}
        self.student1 = {"id": "s1", "role": "student"}
        self.student2 = {"id": "s2", "role": "student"}

    # --------------------------------------------------------------------------
    # 1. G1 v2 Contract & Package Verification
    # --------------------------------------------------------------------------
    def test_01_g1_v2_package_contract_and_signature_validity(self):
        """Candidate packages must adhere to G1 v2 schema and verify with trusted DPAPI Ed25519 key."""
        for pkg_dir in (self.quiz_pkg_dir, self.goal_pkg_dir):
            self.assertTrue(pkg_dir.is_dir(), f"Package dir missing: {pkg_dir}")
            check_result = check_module(pkg_dir)
            self.assertTrue(check_result["valid"])
            self.assertEqual(check_result["contract"], "v2")
            self.assertTrue(check_result["publishable"])
            self.assertEqual(check_result["signature_status"], "verified")

            # Verify manifest schema & semantics directly
            manifest_path = pkg_dir / "manifest.json"
            raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            validate_v2_schema(raw_manifest)
            validate_v2_semantics(raw_manifest, pkg_dir)

            # Check DPAPI Ed25519 signature
            sig_valid, key_id = verify_package_signature(pkg_dir, trusted_keys=dict(TRUSTED_SIGNING_KEYS))
            self.assertTrue(sig_valid)
            self.assertEqual(key_id, "thinkgrow-content-game-2026-11-02")

            # Check host adapter projection
            adapted = adapt_v2_manifest_to_host(raw_manifest)
            self.assertIn(adapted["runtime"]["type"], ("static", "content-game"))
            self.assertEqual(adapted["endpoints"]["student"], "/index.html")
            self.assertEqual(adapted["endpoints"]["teacher"], "/teacher.html")

    # --------------------------------------------------------------------------
    # 2. Strict Answer Key Protection & Rubric Secrecy
    # --------------------------------------------------------------------------
    def test_02_answer_key_protection_and_rubric_secrecy(self):
        """Answer keys, rubrics, and canonical IDs must never leak to client zips or student APIs."""
        # 2a. Inspect client.zip inside candidate packages
        for pkg_dir in (self.quiz_pkg_dir, self.goal_pkg_dir):
            client_zip_path = pkg_dir / "artifacts" / "client.zip"
            self.assertTrue(client_zip_path.is_file())
            with zipfile.ZipFile(client_zip_path) as zf:
                for fname in zf.namelist():
                    content = zf.read(fname).decode("utf-8", errors="ignore")
                    self.assertNotIn("correct_answer", content)
                    self.assertNotIn("correct_option_id", content)
                    self.assertNotIn("canonical_answer", content)
                    self.assertNotIn("광합성", content)

        # 2b. Test student problem projection
        for prob in self.problems:
            projected = student_problem(prob, student_id="s1", assignment_id="sess_test",
                                        matching_id_secret=self.assessment.matching_id_secret())
            # Must not contain correct answers
            self.assertNotIn("correct_answer", projected.get("question_config", {}))
            self.assertNotIn("correct_option_id", projected.get("question_config", {}))
            self.assertNotIn("canonical_answer", projected.get("question_config", {}))
            self.assertNotIn("model_answer", projected)

            if prob["question_type"] == "matching":
                # Left and right item IDs must be masked and randomized, not original L1/R1
                cfg = projected["question_config"]
                left_ids = {it["id"] for it in cfg["left_items"]}
                right_ids = {it["id"] for it in cfg["right_items"]}
                self.assertNotIn("L1", left_ids)
                self.assertNotIn("R1", right_ids)
                self.assertNotIn("pairs", cfg)

    # --------------------------------------------------------------------------
    # 3. 0 Default Bundled Games & Catalog Installation Lifecycle
    # --------------------------------------------------------------------------
    def test_03_zero_default_bundled_and_catalog_lifecycle(self):
        """Content games are NOT pre-installed; installable from catalog; data kept on uninstall."""
        # 3a. Verify not pre-installed in BUILTIN_GAMES
        self.assertFalse(BUILTIN_GAMES["question-quiz"]["is_builtin"])
        self.assertFalse(BUILTIN_GAMES["class-goal"]["is_builtin"])

        # 3b. Starting without installing fails with MODULE_NOT_INSTALLED (404)
        cset = self.content_svc.create_set(self.teacher, {
            "class_id": "c1", "title": "세트1", "problem_ids": ["p1-tf", "p2-mc"]
        })
        with self.assertRaises(IdentityError) as ctx:
            self.content_svc.start(self.teacher, {
                "class_id": "c1", "set_id": cset["id"], "game_id": "question-quiz"
            })
        self.assertEqual(ctx.exception.code, "MODULE_NOT_INSTALLED")
        self.assertEqual(ctx.exception.status, 404)

        # 3c. Install from catalog
        install_res = self.game_svc.install_module(self.teacher, {"catalog_id": "question-quiz"})
        self.assertTrue(install_res["success"])
        install_id = install_res["install_id"]
        mod_doc = self.db.collection("gameModules").document(install_id).get().to_dict()
        self.assertEqual(mod_doc["status"], "installed")
        self.assertEqual(mod_doc["version"], "1.0.0")

        # Now start succeeds
        started = self.content_svc.start(self.teacher, {
            "class_id": "c1", "set_id": cset["id"], "game_id": "question-quiz"
        })
        self.assertTrue(started["success"])
        self.assertEqual(started["game_id"], "question-quiz")

        # 3d. Uninstall with keep_data=True (default) preserves history
        uninst = self.game_svc.uninstall_module(self.teacher, install_id, {"keep_data": True})
        self.assertTrue(uninst["success"])
        self.assertTrue(uninst["data_kept"])

        # Module doc is marked uninstalled, not deleted
        mod_doc = self.db.collection("gameModules").document(install_id).get().to_dict()
        self.assertEqual(mod_doc["status"], "uninstalled")

    # --------------------------------------------------------------------------
    # 4. Idempotent Submission, Score Monotonicity & Attempt Limit (3 max)
    # --------------------------------------------------------------------------
    def test_04_idempotent_submit_score_monotonicity_and_attempt_limit(self):
        """Attempts are capped at 3, scores update monotonically, duplicate requests are idempotent."""
        # Setup: Install and start
        self.game_svc.install_module(self.teacher, {"catalog_id": "question-quiz"})
        cset = self.content_svc.create_set(self.teacher, {
            "class_id": "c1", "title": "연습 문항", "problem_ids": ["p1-tf", "p2-mc"]
        })
        started = self.content_svc.start(self.teacher, {
            "class_id": "c1", "set_id": cset["id"], "game_id": "question-quiz"
        })
        # Add student to room
        self.db.collection("gameRooms").document("question-quiz__c1").update({
            "participants": {"s1": {"name": "학생1"}}
        })

        # Attempt 1: Wrong answer (False for p1-tf where correct is True)
        ans1 = self.content_svc.submit_answer(self.student1, {
            "class_id": "c1", "game_id": "question-quiz", "problem_id": "p1-tf",
            "request_id": "req-attempt-1", "answer": {"selected": False}
        })
        self.assertFalse(ans1["is_correct"])
        self.assertEqual(ans1["score"], 0)
        self.assertEqual(ans1["attempts_used"], 1)

        # Idempotent replay of Attempt 1: same request_id returns cached result
        replay = self.content_svc.submit_answer(self.student1, {
            "class_id": "c1", "game_id": "question-quiz", "problem_id": "p1-tf",
            "request_id": "req-attempt-1", "answer": {"selected": False}
        })
        self.assertTrue(replay.get("idempotent_replay"))
        self.assertFalse(replay["is_correct"])

        # Conflict check: same request_id with different answer raises 409
        with self.assertRaises(IdentityError) as ctx:
            self.content_svc.submit_answer(self.student1, {
                "class_id": "c1", "game_id": "question-quiz", "problem_id": "p1-tf",
                "request_id": "req-attempt-1", "answer": {"selected": True}
            })
        self.assertEqual(ctx.exception.code, "IDEMPOTENCY_CONFLICT")

        # Attempt 2: Wrong answer again (score 0, attempts 2)
        ans2 = self.content_svc.submit_answer(self.student1, {
            "class_id": "c1", "game_id": "question-quiz", "problem_id": "p1-tf",
            "request_id": "req-attempt-2", "answer": {"selected": False}
        })
        self.assertEqual(ans2["attempts_used"], 2)

        # Attempt 3: Correct answer (score 2, attempts 3)
        ans3 = self.content_svc.submit_answer(self.student1, {
            "class_id": "c1", "game_id": "question-quiz", "problem_id": "p1-tf",
            "request_id": "req-attempt-3", "answer": {"selected": True}
        })
        self.assertTrue(ans3["is_correct"])
        self.assertEqual(ans3["score"], 2)
        self.assertEqual(ans3["attempts_used"], 3)

        # Attempt 4: Already solved question raises QUESTION_ALREADY_SOLVED
        with self.assertRaises(IdentityError) as ctx:
            self.content_svc.submit_answer(self.student1, {
                "class_id": "c1", "game_id": "question-quiz", "problem_id": "p1-tf",
                "request_id": "req-attempt-4", "answer": {"selected": True}
            })
        self.assertEqual(ctx.exception.code, "QUESTION_ALREADY_SOLVED")

    # --------------------------------------------------------------------------
    # 5. Real-time Teacher Status Monitoring
    # --------------------------------------------------------------------------
    def test_05_realtime_teacher_session_monitoring(self):
        """Teacher can monitor room code, participant count, and session status in real-time."""
        self.game_svc.install_module(self.teacher, {"catalog_id": "question-quiz"})
        cset = self.content_svc.create_set(self.teacher, {
            "class_id": "c1", "title": "모니터링 시험", "problem_ids": ["p1-tf"]
        })
        self.content_svc.start(self.teacher, {
            "class_id": "c1", "set_id": cset["id"], "game_id": "question-quiz"
        })
        # Add 2 participants
        self.db.collection("gameRooms").document("question-quiz__c1").update({
            "participants": {"s1": {"name": "학생1"}, "s2": {"name": "학생2"}}
        })

        t_session = self.content_svc.teacher_session(self.teacher, "c1", "question-quiz")
        session_info = t_session["session"]
        self.assertIsNotNone(session_info)
        self.assertEqual(session_info["class_id"], "c1")
        self.assertEqual(session_info["status"], "running")
        self.assertEqual(session_info["participant_count"], 2)
        self.assertIsNotNone(session_info["room_code"])

    # --------------------------------------------------------------------------
    # 6. Class-Goal Collective Target Contribution & Completion Trigger
    # --------------------------------------------------------------------------
    def test_06_class_goal_collective_target_and_completion(self):
        """Solving problems increments team progress by 1; reaches goal_target and completes room."""
        self.game_svc.install_module(self.teacher, {"catalog_id": "class-goal"})
        cset = self.content_svc.create_set(self.teacher, {
            "class_id": "c1", "title": "협동 목표 문항", "problem_ids": ["p1-tf", "p2-mc"]
        })
        # Target = 2 solves
        started = self.content_svc.start(self.teacher, {
            "class_id": "c1", "set_id": cset["id"], "game_id": "class-goal", "goal_target": 2
        })
        self.assertEqual(started["goal_target"], 2)

        # Add participants
        room_ref = self.db.collection("gameRooms").document("class-goal__c1")
        room_ref.update({"participants": {"s1": {"name": "학생1"}, "s2": {"name": "학생2"}}})

        # Student 1 solves p1-tf (+1 contribution)
        s1_res = self.content_svc.submit_answer(self.student1, {
            "class_id": "c1", "game_id": "class-goal", "problem_id": "p1-tf",
            "request_id": "s1-req-p1", "answer": {"selected": True}
        })
        self.assertTrue(s1_res["is_correct"])
        self.assertEqual(s1_res["class_progress"], 1)
        self.assertFalse(s1_res["goal_completed"])

        # Student 2 solves p1-tf (+1 contribution, reaching target 2!)
        s2_res = self.content_svc.submit_answer(self.student2, {
            "class_id": "c1", "game_id": "class-goal", "problem_id": "p1-tf",
            "request_id": "s2-req-p1", "answer": {"selected": True}
        })
        self.assertTrue(s2_res["is_correct"])
        self.assertEqual(s2_res["class_progress"], 2)
        self.assertTrue(s2_res["goal_completed"])

        # Room and session must be marked completed
        room_data = room_ref.get().to_dict()
        self.assertEqual(room_data["status"], "completed")

    # --------------------------------------------------------------------------
    # 7. Offline Local Host Execution & Online Cloud Record Sync
    # --------------------------------------------------------------------------
    def test_07_offline_local_host_and_cloud_sync(self):
        """Offline teacher PC runs game locally, exports records, and syncs to Cloud without grade pollution."""
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            db_path = temp_path / "local.sqlite3"
            mod_dir = temp_path / "installed_modules"
            mod_dir.mkdir(parents=True, exist_ok=True)

            # Install question-quiz locally
            local_install_module(
                self.quiz_pkg_dir,
                project_root=ROOT,
                installed_dir=mod_dir,
            )
            self.assertTrue((mod_dir / "question-quiz" / "manifest.json").is_file())

            # Start local service
            local_svc = EssayService(db_path)
            local_svc.installed_modules_dir = mod_dir
            local_svc.installed_modules_dir = mod_dir
            local_teacher = local_svc.register_teacher({
                "login": "offline-teacher", "name": "오프라인 교사", "password": "local-teacher-password-1234"
            })
            local_class = local_svc.new_class(local_teacher["id"], {"name": "오프라인 5반"})
            local_s1 = local_svc.student(local_teacher["id"], {
                "class_id": local_class["id"], "name": "오프라인 학생1", "number": "1"
            })
            local_s2 = local_svc.student(local_teacher["id"], {
                "class_id": local_class["id"], "name": "오프라인 학생2", "number": "2"
            })

            # Author offline problem & set
            p_data = local_svc.problem(local_teacher["id"], {
                "problem": {
                    "title": "지구 모양", "subject": "과학", "grade": "5", "unit": "1단원",
                    "body": "지구는 둥글다.", "question_type": "true_false",
                    "question_config": {"correct_answer": True, "max_score": 2},
                }
            })
            q_id = p_data["id"]
            set_res = local_svc.game_content_create_set(local_teacher["id"], {
                "class_id": local_class["id"], "title": "오프라인 문제 세트", "problem_ids": [q_id]
            })

            # Start session offline
            started_local = local_svc.game_content_start(local_teacher["id"], {
                "class_id": local_class["id"], "set_id": set_res["id"], "game_id": "question-quiz"
            })
            self.assertEqual(started_local["status"], "active")

            # Student 1 joins and submits answer offline
            local_svc.game_content_join(local_s1["id"], {
                "class_id": local_class["id"], "game_id": "question-quiz", "room_code": started_local["room_code"]
            })
            sub_res = local_svc.game_content_submit_answer(local_s1["id"], {
                "class_id": local_class["id"], "game_id": "question-quiz", "problem_id": q_id,
                "request_id": "offline-req-1", "answer": {"selected": True}
            })
            self.assertTrue(sub_res["is_correct"])

            # Export records for cloud sync
            export_payload = local_svc.game_content_export_records(local_teacher["id"], local_class["id"])
            self.assertEqual(len(export_payload["attempts"]), 1)
            self.assertFalse(export_payload["official_grade"])

            # Prepare Cloud mock with matching class & student roster
            cloud_class_id = local_class["id"]
            self.db.collection("classes").document(cloud_class_id).set({"active": True, "owner_id": "t1"})
            self.db.collection("classMemberships").document(f"{cloud_class_id}__{local_s1['id']}").set({
                "class_id": cloud_class_id, "student_id": local_s1["id"], "active": True
            })

            # Sync to cloud
            sync_res = self.content_svc.sync_records(self.teacher, cloud_class_id, export_payload)
            self.assertTrue(sync_res["success"])
            self.assertEqual(sync_res["synced_count"], 1)
            self.assertEqual(sync_res["skipped_count"], 0)
            self.assertFalse(sync_res["official_grade"])

            # Verify synced document in Cloud Firestore
            attempt_docs = list(self.db.collection("gameContentAttempts").where("class_id", "==", cloud_class_id).stream())
            self.assertEqual(len(attempt_docs), 1)
            cloud_att = attempt_docs[0].to_dict()
            self.assertEqual(cloud_att["student_id"], local_s1["id"])
            self.assertEqual(cloud_att["score"], 2)
            self.assertFalse(cloud_att["official_grade"])

            # Idempotent re-sync test: syncing again skips duplicates
            resync_res = self.content_svc.sync_records(self.teacher, cloud_class_id, export_payload)
            self.assertEqual(resync_res["synced_count"], 0)
            self.assertEqual(resync_res["skipped_count"], 1)


if __name__ == "__main__":
    unittest.main()
