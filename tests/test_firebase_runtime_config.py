import copy
import unittest
from unittest.mock import patch

from scripts.firebase_runtime_config import DEFAULTS, REVIEWERS, merge_environment, validate_policy
from scripts import firebase_deploy


class RuntimeConfigTests(unittest.TestCase):
    def existing(self):
        return {"template": {"containers": [{"env": [
            {"name": REVIEWERS, "value": "actualReviewer-123"},
            {"name": "THINKGROW_GAME_STORAGE_QUOTA_BYTES", "value": "12345"},
            {"name": "THINKGROW_ENGINE_ORIGIN", "value": "https://engine.example.invalid"},
            {"name": "THINKGROW_BACKUP_AUDIENCE", "value": "https://backup.example.invalid"},
            {"name": "OTHER_SETTING", "value": "must-preserve"},
            {"name": "THINKGROW_SECRET_MASTER_KEY", "valueSource": {"secretKeyRef": {"secret": "existing-key", "version": "7"}}}
        ]}]}}

    def test_preserve_values_secret_versions_and_input(self):
        old = self.existing(); saved = copy.deepcopy(old)
        env = {r["name"]: r for r in merge_environment(old, {}, "demo-think-grow")}
        for row in old["template"]["containers"][0]["env"]:
            self.assertEqual(env[row["name"]], row)
        self.assertEqual(old, saved)
        self.assertEqual(env["THINKGROW_SERVICE_STATE"]["value"], "maintenance")
        self.assertEqual(env["THINKGROW_PRODUCTION_VERIFIED"]["value"], "0")

    def test_new_deployment_defaults_do_not_invent_reviewer(self):
        env = {r["name"]: r for r in merge_environment(None, {}, "demo-think-grow")}
        for name, value in DEFAULTS.items():
            self.assertEqual(env[name]["value"], value)
        self.assertEqual(env["THINKGROW_TEACHER_SIGNUP_MODE"]["value"], "school_approval")
        self.assertEqual(env["THINKGROW_ADMIN_API_URL"]["value"],
                         "https://thinkgrow-admin-api-hsadavgjkq-uc.a.run.app")

    def test_shared_signup_secret_is_removed_from_generated_runtime_environment(self):
        existing = self.existing()
        existing["template"]["containers"][0]["env"].append({
            "name": "THINKGROW_TEACHER_SIGNUP_INVITE", "valueSource": {
                "secretKeyRef": {"secret": "thinkgrow-signup-invite", "version": "latest"}}})
        env = {row["name"]: row for row in merge_environment(existing, {}, "demo-think-grow")}
        self.assertNotIn("THINKGROW_TEACHER_SIGNUP_INVITE", env)
        self.assertEqual(env["THINKGROW_TEACHER_SIGNUP_MODE"]["value"], "school_approval")

    def test_activation_keeps_policy_and_explicit_changes_require_reverification(self):
        env = {r["name"]: r for r in merge_environment(self.existing(), {}, "demo-think-grow", True)}
        self.assertEqual(env[REVIEWERS]["value"], "actualReviewer-123")
        self.assertEqual(env["THINKGROW_PRODUCTION_VERIFIED"]["value"], "1")
        with self.assertRaises(ValueError):
            merge_environment(self.existing(), {}, "demo-think-grow", True, {REVIEWERS: "newReviewer"})

    def test_explicit_disable_zero_and_normalization(self):
        env = {r["name"]: r for r in merge_environment(self.existing(), {}, "demo-think-grow", policy={
            REVIEWERS: "", "THINKGROW_GAME_STORAGE_QUOTA_BYTES": 0})}
        self.assertEqual(env[REVIEWERS]["value"], "")
        self.assertEqual(env["THINKGROW_GAME_STORAGE_QUOTA_BYTES"]["value"], "0")
        self.assertEqual(validate_policy({REVIEWERS: "one,one, two"})[REVIEWERS], "one,two")

    def test_invalid_config_is_rejected(self):
        for config in ([1], {"FIREBASE_WEB_API_KEY": "no"}, {REVIEWERS: "REPLACE_WITH_UID"},
                       {REVIEWERS: "with space"}, {REVIEWERS: ["one"]}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                validate_policy(config)
        quota = "THINKGROW_GAME_STORAGE_QUOTA_BYTES"
        for value in (True, -1, 1.5, "1e9", "", 2**64):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_policy({quota: value})

    def test_duplicate_existing_names_rejected(self):
        old = self.existing(); old["template"]["containers"][0]["env"] *= 2
        with self.assertRaises(ValueError):
            merge_environment(old, {}, "demo-think-grow")

    def test_deploy_rejects_before_any_cloud_write(self):
        class Client:
            def optional(self, *args): return self.existing
            def request(self, *args): raise AssertionError("No cloud write is allowed")
        client = Client(); client.existing = self.existing()
        with patch.object(firebase_deploy, "load_state", return_value={"image": "synthetic"}):
            with self.assertRaises(ValueError):
                firebase_deploy.deploy(client, runtime_policy={"UNAPPROVED": "value"})

    def test_actual_deploy_and_activate_request_keep_existing_environment(self):
        class Client:
            def __init__(self, existing):
                self.existing, self.bodies = existing, []
                self.base = f"/v2/projects/{firebase_deploy.PROJECT}/locations/{firebase_deploy.REGION}/services/{firebase_deploy.SERVICE}"
                self.candidate = f"projects/{firebase_deploy.PROJECT}/locations/{firebase_deploy.REGION}/services/{firebase_deploy.SERVICE}/revisions/synthetic-revision"
                self.old_revision = f"projects/{firebase_deploy.PROJECT}/locations/{firebase_deploy.REGION}/services/{firebase_deploy.SERVICE}/revisions/previous-revision"
                self.existing["latestReadyRevision"] = self.old_revision
                self.existing["trafficStatuses"] = [{"revision":self.old_revision,"percent":100}]
                self.service = {"uri": "https://synthetic.invalid", "latestReadyRevision": self.old_revision,
                                "latestCreatedRevision": self.old_revision,
                                "traffic": [{"revision": "previous-revision", "percent": 100}],
                                "trafficStatuses":[{"revision":self.old_revision,"percent":100}]}
                self.revision = {"containers": [{"image": "registry.example/runtime@sha256:"+"a"*64}],
                                 "conditions": [{"type": "Ready", "state": "CONDITION_SUCCEEDED"}]}
            def optional(self, *args): return self.existing
            def wait(self, *args): pass
            def request(self, host, path, method="GET", body=None):
                if method == "PATCH":
                    self.bodies.append(body)
                    if "updateMask=traffic" in path:
                        self.service["traffic"] = body["traffic"]
                        self.service["latestReadyRevision"] = self.candidate
                        self.service["trafficStatuses"] = [{"revision":self.candidate,"percent":100}]
                    else:
                        self.service["latestCreatedRevision"] = self.candidate
                        self.revision["containers"] = copy.deepcopy(body["template"]["containers"])
                    return {"name": "synthetic-operation"}
                if path == self.base: return self.service
                if path == "/v2/" + self.candidate: return self.revision
                raise AssertionError("Unexpected Cloud Run read: " + path)
        image="registry.example/runtime@sha256:"+"a"*64
        state = {"image": image, "live_auth_revocation_verified": True, "live_hosting_verified": True,
                 "verified_image": image, "hosting_verified_image": image}
        for activate in (False, True):
            client = Client(self.existing())
            with patch.object(firebase_deploy, "load_state", side_effect=lambda: dict(state)), \
                 patch.object(firebase_deploy, "save_state"), patch.object(firebase_deploy, "bind"), \
                 patch.object(firebase_deploy, "log"):
                firebase_deploy.deploy(client, activate)
            self.assertEqual(len(client.bodies), 2)
            env = {r["name"]: r for r in client.bodies[0]["template"]["containers"][0]["env"]}
            self.assertEqual(env[REVIEWERS]["value"], "actualReviewer-123")
            self.assertEqual(env["THINKGROW_SECRET_MASTER_KEY"]["valueSource"]["secretKeyRef"]["version"], "7")
            self.assertEqual(env["OTHER_SETTING"]["value"], "must-preserve")
            self.assertEqual(env["THINKGROW_SERVICE_STATE"]["value"], "active" if activate else "maintenance")
            self.assertEqual(client.bodies[1]["traffic"], [{
                "type": "TRAFFIC_TARGET_ALLOCATION_TYPE_REVISION", "revision": "synthetic-revision", "percent": 100
            }])
            self.assertEqual(client.service["latestReadyRevision"], client.candidate)


if __name__ == "__main__":
    unittest.main()
