import copy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import firebase_deploy, school_signup_release as gate
from scripts.live_school_signup_probe import run_probe
from scripts.live_school_signup_probe import _authorized_synthetic_school


IMAGE = "test/image@sha256:" + "a" * 64
REV = "projects/schoolclassscorecheck/locations/us-central1/services/think-grow-api/revisions/think-grow-api-test"


class Client:
    def __init__(self):
        self.service = {"trafficStatuses": [{"revision": REV, "percent": 100}]}
        self.revision = {"containers": [{"image": IMAGE, "env": [
            {"name": "THINKGROW_TEACHER_SIGNUP_MODE", "value": "school_approval"},
            {"name": "THINKGROW_SERVICE_STATE", "value": "maintenance"},
            {"name": "THINKGROW_PRODUCTION_VERIFIED", "value": "0"}]}]}

    def request(self, host, path):
        return copy.deepcopy(self.revision if "/revisions/" in path else self.service)


class ReleaseTests(unittest.TestCase):
    def test_deploy_rollback_target_uses_active_traffic_not_latest_ready(self):
        active = "projects/schoolclassscorecheck/locations/us-central1/services/think-grow-api/revisions/think-grow-api-00052-zws"
        maintenance = "projects/schoolclassscorecheck/locations/us-central1/services/think-grow-api/revisions/think-grow-api-00053-p2b"
        service = {
            "latestReadyRevision": maintenance,
            "trafficStatuses": [{"revision": active, "percent": 100}],
        }
        self.assertEqual(firebase_deploy.current_traffic_revision(service), active)

    def test_deploy_refuses_ambiguous_rollback_target(self):
        with self.assertRaisesRegex(RuntimeError, "100% traffic"):
            firebase_deploy.current_traffic_revision({
                "trafficStatuses": [
                    {"revision": "think-grow-api-00052-zws", "percent": 50},
                    {"revision": "think-grow-api-00053-p2b", "percent": 50},
                ]
            })

    def test_checks_actual_traffic_not_latest_revision(self):
        self.assertEqual(gate.checked_runtime(Client(), IMAGE), REV)

    def test_api_short_revision_is_resolved_inside_teacher_service(self):
        client = Client()
        client.service["trafficStatuses"][0]["revision"] = "think-grow-api-00029-ptb"
        self.assertTrue(gate.checked_runtime(client, IMAGE).endswith("/revisions/think-grow-api-00029-ptb"))

    def test_wrong_or_mutable_image_rejected(self):
        for image in ("test/image:latest", IMAGE + "b"):
            with self.assertRaises(RuntimeError):
                gate.checked_runtime(Client(), image)

    def test_split_or_unsettled_traffic_rejected(self):
        for change in ({"reconciling": True}, {"trafficStatuses": []},
                       {"trafficStatuses": [{"revision": REV, "percent": 99}]}):
            client = Client(); client.service.update(change)
            with self.assertRaises(RuntimeError):
                gate.checked_runtime(client, IMAGE)

    def test_legacy_signup_or_wrong_mode_rejected(self):
        for index, value in ((0, "legacy_invite"), (1, "active"), (2, "1")):
            client = Client(); client.revision["containers"][0]["env"][index]["value"] = value
            with self.assertRaises(RuntimeError):
                gate.checked_runtime(client, IMAGE)

    def test_active_requires_both_active_controls(self):
        client = Client()
        client.revision["containers"][0]["env"][1]["value"] = "active"
        client.revision["containers"][0]["env"][2]["value"] = "1"
        self.assertEqual(gate.checked_runtime(client, IMAGE, True), REV)

    def test_prechecks_do_not_claim_active_or_cleanup(self):
        with patch.object(firebase_deploy, "load_state", return_value={"image": IMAGE}), \
             patch.object(firebase_deploy, "save_state") as save:
            gate.mark_prechecks(IMAGE, REV)
        state = save.call_args.args[0]
        self.assertFalse(state["live_active_verified"])
        self.assertTrue(state["school_signup_cleanup_pending"])

    def test_changed_local_image_cannot_be_marked(self):
        with patch.object(firebase_deploy, "load_state", return_value={"image": "other"}), \
             patch.object(firebase_deploy, "save_state") as save:
            with self.assertRaises(RuntimeError):
                gate.mark_prechecks(IMAGE, REV)
            save.assert_not_called()

    def test_nonactive_cleanup_cannot_inherit_old_active_flags(self):
        with patch.object(firebase_deploy, "load_state", return_value={"image": IMAGE, "live_active_verified": True}), \
             patch.object(firebase_deploy, "save_state") as save:
            gate.finish(IMAGE, REV, False)
        self.assertFalse(save.call_args.args[0]["live_active_verified"])
        self.assertFalse(save.call_args.args[0]["production_ready"])

    def test_cleanup_error_invalidates_and_rolls_back(self):
        args = SimpleNamespace(verify_release=True)
        with patch("scripts.live_school_signup_probe._run_probe", side_effect=RuntimeError("cleanup")), \
             patch.object(firebase_deploy, "load_state", return_value={"previous_ready_revision": REV}), \
             patch.object(gate, "GcloudClient", return_value="client"), \
             patch.object(gate, "invalidate") as invalidate, patch.object(gate, "route") as route:
            with self.assertRaisesRegex(RuntimeError, "cleanup"):
                run_probe(args)
            invalidate.assert_called_once()
            route.assert_called_once_with("client", REV)

    def test_retired_verifier_never_accesses_shared_secret(self):
        with patch.object(firebase_deploy, "secret_value") as secret:
            with self.assertRaisesRegex(RuntimeError, "School approval"):
                firebase_deploy.verify_app(None)
            secret.assert_not_called()

    def test_signup_probe_accepts_only_named_synthetic_fixtures(self):
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261022-출시"))
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261030-출시검증"))
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261031-PortOne-배포"))
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261031-게임공개검증"))
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261031_2-게임공개검증"))
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261107-반로그인"))
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261108-날씨배경"))
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261114-학교관리자"))
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261118-게임플랫폼"))
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261125-통합배포"))
        self.assertTrue(_authorized_synthetic_school("합성 운영검증 학교 20261126-통합배포"))
        self.assertFalse(_authorized_synthetic_school("합성 운영검증 학교 20261113-학교관리자"))
        self.assertFalse(_authorized_synthetic_school("합성 운영검증 학교 20261117-게임플랫폼"))
        self.assertFalse(_authorized_synthetic_school("시범학교"))
        self.assertFalse(_authorized_synthetic_school("합성 운영검증 학교 20261101-기타"))

    def test_wrong_traffic_service_cannot_be_written(self):
        with self.assertRaises(RuntimeError):
            gate.route(None, "projects/another/services/another/revisions/another")

    def test_activation_routes_created_revision_not_stale_ready_revision(self):
        client = Client()
        client.service.update(latestCreatedRevision=REV, latestReadyRevision=REV + "-old")
        client.revision["containers"][0]["env"][1]["value"] = "active"
        client.revision["containers"][0]["env"][2]["value"] = "1"
        with patch.object(firebase_deploy, "deploy"), patch.object(gate, "route") as route, \
             patch.object(firebase_deploy, "load_state", return_value={"image": IMAGE}), \
             patch.object(firebase_deploy, "save_state"):
            self.assertEqual(gate.activate(client, IMAGE), REV)
            route.assert_called_once_with(client, REV)

    def test_wrong_created_image_does_not_receive_traffic(self):
        client = Client(); client.service["latestCreatedRevision"] = REV
        with patch.object(firebase_deploy, "deploy"), patch.object(gate, "route") as route:
            with self.assertRaises(RuntimeError):
                gate.activate(client, IMAGE + "wrong")
            route.assert_not_called()


if __name__ == "__main__":
    unittest.main()
