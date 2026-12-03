"""BUGFIX-B regression tests: index-free video activity list, SERVER_ERROR, backup restarts."""
import json
import logging
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_firebase_backup as F
from backup_time_patch import patch_backup_now
import test_firebase_learning_extensions as L
from cloud import api_server
from cloud.backup_snapshot import epoch_string
from cloud.identity import IdentityError


def old_epoch():
    return epoch_string(datetime.now(timezone.utc) - timedelta(hours=2))


class VideoActivityListTests(unittest.TestCase):
    def setUp(self):
        self.case = L.TestFirebaseLearningExtensions("test_scenario_17_video_prompts_and_worksheet_annotations")
        self.case.setUp()
        self.service = self.case.service
        self.alice = self.case.t_alice

    def save(self, title):
        return self.service.write(self.alice, "video-activity-save", {
            "class_id": "class_1", "title": title, "video_url": "https://school.example/video.mp4",
            "rights_confirmed": True, "prompts": [{"position_seconds": 10, "prompt": "무엇이 보이나요?"}]
        })["activity"]["id"]

    def set_created(self, activity_id, value):
        ref = self.case.db.collection("videoActivities").document(activity_id)
        data = ref.get().to_dict()
        data["created_at"] = value
        ref.set(data)

    def test_teacher_list_needs_no_composite_index_and_sorts_newest_first(self):
        now = datetime.now(timezone.utc)
        ids = [self.save(title) for title in ("가", "나", "다", "라", "마")]
        self.set_created(ids[0], now - timedelta(days=2))
        self.set_created(ids[1], now)
        self.set_created(ids[2], None)
        self.set_created(ids[3], "not a date")
        self.set_created(ids[4], now - timedelta(days=1))

        def needs_index(*args, **kwargs):
            raise RuntimeError("400 The query requires an index")

        with mock.patch.object(L.MockQuery, "order_by", needs_index):
            result = self.service.read(self.alice, "video-activities", {})
        listed = [row["id"] for row in result["activities"]]
        self.assertEqual(listed[:3], [ids[1], ids[4], ids[0]])
        self.assertEqual(set(listed[3:]), {ids[2], ids[3]})

    def test_teacher_list_is_capped_at_fifty(self):
        for number in range(52):
            self.save("영상 %d" % number)
        result = self.service.read(self.alice, "video-activities", {})
        self.assertEqual(len(result["activities"]), 50)


class IdentityErrorHandlerTests(unittest.TestCase):
    def handler_class(self):
        settings = mock.Mock(service_state="active", public_origin="https://school.example")
        return api_server.handler_for(settings, identity_service=mock.Mock())

    def call(self, error, path="/api/essay/video-activities?token=secret"):
        sent = {}
        stub = mock.Mock()
        stub.path = path
        stub.send_json = lambda status, body: sent.update(status=status, body=body)
        self.handler_class().identity_error(stub, error)
        return sent

    def test_identity_error_is_unchanged(self):
        sent = self.call(IdentityError("로그인해 주세요.", 401, "AUTH_REQUIRED"))
        self.assertEqual(sent["status"], 401)
        self.assertEqual(sent["body"], {"error": "로그인해 주세요.", "code": "AUTH_REQUIRED"})

    def test_unknown_error_is_503_server_error_with_string_code_and_log(self):
        class GoogleStyleError(Exception):
            code = 400

        with self.assertLogs("cloud.api_server", level="ERROR") as logs:
            try:
                raise GoogleStyleError("index missing")
            except GoogleStyleError as error:
                sent = self.call(error)
        self.assertEqual(sent["status"], 503)
        self.assertEqual(sent["body"]["code"], "SERVER_ERROR")
        self.assertIsInstance(sent["body"]["code"], str)
        self.assertNotIn("인증 서비스", sent["body"]["error"])
        text = "\n".join(logs.output)
        self.assertIn("GoogleStyleError", text)
        self.assertIn("/api/essay/video-activities", text)
        self.assertNotIn("token=secret", text)
        self.assertIn("Traceback", text)

    def test_identity_error_with_numeric_code_is_stringified(self):
        error = IdentityError("x", 409, 12)
        self.assertEqual(self.call(error)["body"]["code"], "12")


class BackupBase(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        self.service.save_policy(self.actor, dict(F.FULL_POLICY))

    def run_ref(self):
        paths = [path for path in self.db.data if path.startswith("backupRuns/")]
        self.assertEqual(len(paths), 1)
        return self.db.collection("backupRuns").document(paths[0].split("/", 1)[1])

    def make_plan_phase_run(self):
        with mock.patch.object(self.service, "_build_plan", side_effect=RuntimeError("boom")):
            with self.assertRaises(IdentityError) as raised:
                self.service.create_backup(self.actor, {"idempotency_key": "k1"})
        self.assertEqual(raised.exception.code, "BACKUP_STEP_FAILED")
        ref = self.run_ref()
        run = ref.get().to_dict()
        self.assertEqual(run["phase"], "plan")
        self.assertEqual(run["status"], "running")
        return ref

    def expire(self, ref, **extra):
        consistency = dict(ref.get().to_dict()["consistency"])
        consistency.update(extra)
        consistency["epoch"] = old_epoch()
        ref.update({"consistency": consistency})


class BackupRestartTests(BackupBase):
    def test_unexpected_step_error_is_logged_and_does_not_fail_run(self):
        with self.assertLogs("cloud.backup_service", level="ERROR") as logs:
            ref = self.make_plan_phase_run()
        text = "\n".join(logs.output)
        self.assertIn("RuntimeError", text)
        self.assertIn(ref.id, text)
        self.assertIn("phase=plan", text)
        self.assertIsNone(ref.get().to_dict().get("error_code"))

    def test_plan_phase_expiry_restarts_snapshot_and_completes(self):
        with self.assertLogs("cloud.backup_service", level="ERROR"):
            ref = self.make_plan_phase_run()
        self.expire(ref)
        result = self.service.create_backup(self.actor, {"run_id": ref.id, "deadline_seconds": 55})
        self.assertEqual(result["status"], "complete")
        run = ref.get().to_dict()
        self.assertEqual(run["consistency"]["restarts"], 1)
        self.assertNotEqual(run["consistency"]["epoch"], old_epoch())

    def test_plan_phase_restarts_are_limited_to_three(self):
        with self.assertLogs("cloud.backup_service", level="ERROR"):
            ref = self.make_plan_phase_run()
        self.expire(ref, restarts=3)
        with self.assertRaises(IdentityError) as raised:
            self.service.create_backup(self.actor, {"run_id": ref.id})
        self.assertEqual(raised.exception.code, "BACKUP_SNAPSHOT_EXPIRED")
        self.assertEqual(ref.get().to_dict()["status"], "failed")

    def test_documents_phase_expiry_still_fails(self):
        with mock.patch.object(self.service, "_advance_documents", return_value=False):
            first = self.service.create_backup(self.actor, {"idempotency_key": "k2"})
        ref = self.db.collection("backupRuns").document(first["run_id"])
        self.assertEqual(ref.get().to_dict()["phase"], "documents")
        self.expire(ref)
        with self.assertRaises(IdentityError) as raised:
            self.service.create_backup(self.actor, {"run_id": first["run_id"]})
        self.assertEqual(raised.exception.code, "BACKUP_SNAPSHOT_EXPIRED")
        run = ref.get().to_dict()
        self.assertEqual(run["status"], "failed")
        self.assertNotIn("restarts", run["consistency"])

    def test_plan_phase_with_touched_or_documents_does_not_restart(self):
        with self.assertLogs("cloud.backup_service", level="ERROR"):
            ref = self.make_plan_phase_run()
        self.expire(ref, touched=["answers/ans1"])
        with self.assertRaises(IdentityError) as raised:
            self.service.create_backup(self.actor, {"run_id": ref.id})
        self.assertEqual(raised.exception.code, "BACKUP_SNAPSHOT_EXPIRED")


class RunDueIsolationTests(BackupBase):
    def test_one_teacher_exception_does_not_stop_the_tick(self):
        F.seed(self.db, self.media, teacher_id="t2", uid="uid-t2", email="t2@example.com")
        self.service.save_policy({"id": "t2", "role": "teacher"}, dict(F.FULL_POLICY))
        calls = []

        def fake_run(owner_id, **kwargs):
            calls.append(owner_id)
            if owner_id == "t1":
                raise RuntimeError("firestore exploded")
            return {"run_id": kwargs["run_id"], "status": "complete"}

        day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        with mock.patch.object(self.service, "_run_for_owner", side_effect=fake_run), \
                patch_backup_now(return_value=day), \
                self.assertLogs("cloud.backup_service", level="ERROR"):
            result = self.service.run_due()
        self.assertEqual(calls, ["t1", "t2"])
        self.assertEqual(result["started"], 1)
        failed = [row for row in result["skipped"] if row["owner_id"] == "t1"]
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]["reason"], "BACKUP_UNAVAILABLE")
        self.assertTrue(failed[0]["run_id"])
        json.dumps(result)


if __name__ == "__main__":
    unittest.main()
