"""GAME-V4b: retired Cloud Run service cleanup and the approved-resources rule.

Everything runs against in-memory fakes. The fake Cloud Run client records every request, so a test can check
that a delete request went to exactly one address. Nothing here touches a real project, the network or Docker.
"""
from __future__ import annotations

import copy
import io
import json
import os
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from cloud.game_service import GameService
from cloud.identity import IdentityError
from cloud.server_game_service import (
    AUDIT_COLLECTION, CLEANUP_COLLECTION, CLEANUP_MAX_ATTEMPTS, ENABLED_ENV_VAR, MODULES_COLLECTION,
    REVIEWER_ENV_VAR, RUNTIME_NETWORK_ENV_VAR, RUNTIME_NETWORK_ISOLATION_ENV_VAR, RUNTIME_SUBNET_ENV_VAR,
    SUBMISSION_COLLECTION, BACKUP_COLLECTION, ServerGameService, _install_id, queue_retired_service,
    render_server_game_template,
)
import server_game_cleanup as script

PROJECT = "schoolclassscorecheck"
REGION = "us-central1"
REPO = f"{REGION}-docker.pkg.dev/{PROJECT}/untrusted-games/synthetic@sha256:"
ACCOUNT = f"tg-game-runtime@{PROJECT}.iam.gserviceaccount.com"


def _path_value(data, dotted):
    value = data
    for part in dotted.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


class Snap:
    def __init__(self, doc_id, data, ref):
        self.id, self.reference = doc_id, ref
        self._data = copy.deepcopy(data) if data is not None else None
        self.exists = data is not None

    def to_dict(self):
        return copy.deepcopy(self._data) if self.exists else None


class Doc:
    def __init__(self, collection, doc_id):
        self.collection, self.id = collection, str(doc_id)

    def get(self, transaction=None):
        return Snap(self.id, self.collection.rows.get(self.id), self)

    def set(self, data, merge=False):
        self.collection.rows[self.id] = copy.deepcopy(data)

    def update(self, data):
        if self.id not in self.collection.rows:
            raise KeyError(self.id)
        self.collection.rows[self.id].update(copy.deepcopy(data))

    def delete(self):
        self.collection.rows.pop(self.id, None)


class Query:
    def __init__(self, collection, filters=()):
        self.collection, self.filters = collection, tuple(filters)

    def where(self, field, op, value):
        assert op == "=="
        return Query(self.collection, (*self.filters, (field, value)))

    def stream(self):
        for doc_id, data in list(self.collection.rows.items()):
            if all(_path_value(data, field) == value for field, value in self.filters):
                yield Snap(doc_id, data, self.collection.document(doc_id))


class Collection(Query):
    def __init__(self):
        super().__init__(self)
        self.collection = self
        self.rows = {}

    def document(self, doc_id=None):
        return Doc(self, doc_id or uuid.uuid4().hex)


class Db:
    def __init__(self):
        self.collections = {}

    def collection(self, name):
        return self.collections.setdefault(name, Collection())

    def rows(self, name):
        return self.collection(name).rows


class FakeCloud:
    """Cloud Run fake. ``log`` holds every (method, path) it was asked for."""

    def __init__(self):
        self.services = {}
        self.log = []
        self.delete_error = None
        self.get_error = None

    def optional(self, host, path):
        self.log.append(("GET", path))
        if self.get_error:
            raise self.get_error
        return copy.deepcopy(self.services.get(path))

    def request(self, host, path, method="GET", payload=None):
        self.log.append((method, path))
        if path.endswith(":getIamPolicy"):
            return {"etag": "e", "bindings": []}
        if path.endswith(":setIamPolicy"):
            return payload["policy"]
        if method == "DELETE":
            if self.delete_error:
                raise self.delete_error
            self.services.pop(path, None)
            return {"name": "operations/delete", "done": False}
        if method == "POST":
            name = path.split("serviceId=")[1]
            base = path.split("/services?")[0] + "/services/" + name
            self.services[base] = {**copy.deepcopy(payload), "name": base.removeprefix("/v2/"),
                                   "uri": f"https://{name}-x.{REGION}.run.app",
                                   "terminalCondition": {"state": "CONDITION_SUCCEEDED"},
                                   "latestReadyRevision": name + "-00001", "reconciling": False}
            return {"name": "projects/p/locations/l/operations/create", "done": False}
        return copy.deepcopy(self.services[path])

    def wait(self, host, name, version="v1"):
        return {}

    def calls(self, method):
        return [path for call_method, path in self.log if call_method == method]


def manifest(version="1.0.0", resources=None):
    return {"id": "quiz-battle-srv", "name": "퀴즈", "version": version,
            "runtime": {"type": "server", "port": 3000, "health_path": "/healthz"},
            "endpoints": {"http": "/api"},
            "resources": resources or {"cpu": "1.0", "memory": "512Mi", "max_concurrency": 80,
                                       "max_instances": 2, "timeout_seconds": 120},
            "permissions": {"network_egress": "none"}}


class CleanupBase(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(os.environ, {
            "THINKGROW_GCP_PROJECT": PROJECT, ENABLED_ENV_VAR: "1", REVIEWER_ENV_VAR: "rev-uid",
            RUNTIME_NETWORK_ENV_VAR: "synthetic-untrusted-games", RUNTIME_SUBNET_ENV_VAR: "synthetic-games-subnet",
            RUNTIME_NETWORK_ISOLATION_ENV_VAR: "1"})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("THINKGROW_GCP_REGION", None)
        self.db = Db()
        self.cloud = FakeCloud()
        self.svc = ServerGameService(self.db, None, cloud_client=self.cloud)
        self.teacher = {"id": "teacher-a", "uid": "teacher-a", "role": "teacher"}
        self.reviewer = {"id": "rev", "uid": "rev-uid", "role": "teacher"}

    # -- seeds ---------------------------------------------------------------
    def seed_submission(self, sub_id, version, hex_char, owner="teacher-a", resources=None, approval_resources=None,
                        status="deployed"):
        image = REPO + hex_char * 64
        doc = {"id": sub_id, "owner_id": owner, "status": status, "version": version,
               "source_module_id": "quiz-battle-srv", "package_hash": "p" + sub_id, "content_hash": "c" + sub_id,
               "title": "퀴즈", "manifest": manifest(version, resources),
               "approval": {"submission_id": sub_id, "package_hash": "p" + sub_id, "content_hash": "c" + sub_id,
                            "version": version, "source_module_id": "quiz-battle-srv",
                            "build_artifact_digest": image, "permissions": {}},
               # a deployment made for somebody else: installing makes the teacher's own service
               "deployment": {"runtime_boundary": "isolated-cloud-run", "image_digest": image,
                              "owner_id": "operator-x", "service_name": "tg-game-quiz-battle-srv-operator"}}
        if approval_resources is not None:
            doc["approval"]["resources"] = approval_resources
        self.db.rows(SUBMISSION_COLLECTION)[sub_id] = doc
        return image

    def service_name(self, image, teacher="teacher-a"):
        return render_server_game_template(PROJECT, REGION, "quiz-battle-srv", image, manifest(), owner_id=teacher)[1]["metadata"]["name"]

    def put_service(self, name, labels=None, account=ACCOUNT, resource_name=None):
        base = f"/v2/projects/{PROJECT}/locations/{REGION}/services/{name}"
        self.cloud.services[base] = {
            "name": resource_name or base.removeprefix("/v2/"),
            "labels": {"thinkgrow-managed-by": "operator", "thinkgrow-runtime": "isolated-server-game"} if labels is None else labels,
            "template": {"serviceAccount": account}}
        return base

    def queue(self, name, age_minutes=30, reason="updated", **extra):
        queue_retired_service(self.db, name, "teacher-a", "install-1", reason)
        entry = self.db.rows(CLEANUP_COLLECTION)[name]
        entry["queued_at"] = (datetime.now(timezone.utc) - timedelta(minutes=age_minutes)).isoformat()
        entry.update(extra)

    def entry(self, name):
        return self.db.rows(CLEANUP_COLLECTION).get(name)

    def snapshot(self, skip=()):
        """Every non-empty collection (a read of a missing collection creates an empty one in the fake)."""
        return {name: copy.deepcopy(c.rows) for name, c in self.db.collections.items() if c.rows and name not in skip}

    def audit_actions(self):
        return [row["action"] for row in self.db.rows(AUDIT_COLLECTION).values()]


GOOD = "tg-game-quiz-battle-srv-aaaaaaaaaaaaaaaaaaaaaaaa"
OTHER = "tg-game-quiz-battle-srv-bbbbbbbbbbbbbbbbbbbbbbbb"


class QueueTests(CleanupBase):
    def test_version_update_queues_old_service_but_same_image_does_not(self):
        image1 = self.seed_submission("sub1", "1.0.0", "a")
        image2 = self.seed_submission("sub2", "2.0.0", "b")
        first = self.svc.install_server_game(self.teacher, "sub1")
        self.assertEqual(first["status"], "installed")
        self.assertEqual(self.db.rows(CLEANUP_COLLECTION), {})
        self.svc.install_server_game(self.teacher, "sub1")  # same image again: same service name
        self.assertEqual(self.db.rows(CLEANUP_COLLECTION), {})
        self.svc.install_server_game(self.teacher, "sub2")
        old, new = self.service_name(image1), self.service_name(image2)
        self.assertNotEqual(old, new)
        entry = self.entry(old)
        self.assertEqual((entry["service_name"], entry["reason"], entry["owner_id"], entry["attempts"]),
                         (old, "updated", "teacher-a", 0))
        self.assertEqual(entry["module_id"], _install_id("teacher-a", "quiz-battle-srv"))
        self.assertNotIn(new, self.db.rows(CLEANUP_COLLECTION))
        install = self.db.rows(MODULES_COLLECTION)[_install_id("teacher-a", "quiz-battle-srv")]
        self.assertEqual(install["service_name"], new)

    def test_reinstalling_a_queued_service_takes_it_off_the_list(self):
        image1 = self.seed_submission("sub1", "1.0.0", "a")
        self.seed_submission("sub2", "2.0.0", "b")
        self.svc.install_server_game(self.teacher, "sub1")
        self.svc.install_server_game(self.teacher, "sub2")
        self.assertIn(self.service_name(image1), self.db.rows(CLEANUP_COLLECTION))
        self.svc.install_server_game(self.teacher, "sub1")  # back to the old image: its name is in use again
        self.assertNotIn(self.service_name(image1), self.db.rows(CLEANUP_COLLECTION))
        self.assertEqual(len(self.db.rows(CLEANUP_COLLECTION)), 1)  # the newer one is now the retired one

    def test_rollback_queues_the_service_it_leaves_and_unqueues_the_restored_one(self):
        image1 = self.seed_submission("sub1", "1.0.0", "a")
        image2 = self.seed_submission("sub2", "2.0.0", "b")
        self.svc.install_server_game(self.teacher, "sub1")
        self.svc.install_server_game(self.teacher, "sub2")
        install_id = _install_id("teacher-a", "quiz-battle-srv")
        self.assertIn(self.service_name(image1), self.db.rows(CLEANUP_COLLECTION))
        self.svc.rollback_server_game(self.teacher, install_id, {"target_version": "1.0.0"})
        rows = self.db.rows(CLEANUP_COLLECTION)
        self.assertNotIn(self.service_name(image1), rows)
        self.assertEqual(rows[self.service_name(image2)]["reason"], "rolled_back")

    def test_revoke_queues_every_install_and_the_deployment_service(self):
        self.seed_submission("sub1", "1.0.0", "a")
        self.db.rows(SUBMISSION_COLLECTION)["sub1"]["deployment"]["service_name"] = "tg-game-operator-own"
        for teacher, name in (("teacher-a", GOOD), ("teacher-b", OTHER)):
            install_id = _install_id(teacher, "quiz-battle-srv")
            self.db.rows(MODULES_COLLECTION)[install_id] = {
                "id": install_id, "owner_id": teacher, "submission_id": "sub1", "status": "installed",
                "service_name": name}
        self.db.rows(MODULES_COLLECTION)["unrelated"] = {"id": "unrelated", "owner_id": "x", "submission_id": "other",
                                                          "status": "installed", "service_name": "tg-game-unrelated"}
        self.svc.revoke_submission(self.reviewer, "sub1", {"reason": "합성 철회"})
        rows = self.db.rows(CLEANUP_COLLECTION)
        self.assertEqual(set(rows), {GOOD, OTHER, "tg-game-operator-own"})
        self.assertTrue(all(row["reason"] == "revoked" for row in rows.values()))
        self.assertEqual(rows[OTHER]["owner_id"], "teacher-b")

    def test_uninstall_queues_the_service_and_never_changes_the_result(self):
        install_id = _install_id("teacher-a", "quiz-battle-srv")
        self.db.rows(MODULES_COLLECTION)[install_id] = {
            "id": install_id, "owner_id": "teacher-a", "status": "installed", "runtime_type": "server",
            "service_name": GOOD, "submission_id": "sub1"}
        games = GameService.__new__(GameService)
        games.db, games.bucket = self.db, None
        games._teacher_uid = lambda actor: actor["id"]
        result = games.uninstall_module(self.teacher, install_id, {"keep_data": True})
        self.assertEqual(result["success"], True)
        self.assertEqual(self.entry(GOOD)["reason"], "uninstalled")
        self.assertEqual(self.db.rows(MODULES_COLLECTION)[install_id]["status"], "uninstalled")

    def test_nothing_is_written_while_the_switch_is_off(self):
        os.environ[ENABLED_ENV_VAR] = "0"
        self.assertFalse(queue_retired_service(self.db, GOOD, "t", "m", "updated"))
        self.assertEqual(self.db.rows(CLEANUP_COLLECTION), {})
        os.environ[ENABLED_ENV_VAR] = "1"
        self.queue(GOOD)  # queued while on, then the switch goes off
        os.environ[ENABLED_ENV_VAR] = "0"
        self.put_service(GOOD)
        report = self.svc.sweep_retired_services()
        self.assertFalse(report["enabled"])
        self.assertEqual(self.cloud.log, [])
        self.assertIn(GOOD, self.db.rows(CLEANUP_COLLECTION))

    def test_updating_with_the_switch_off_writes_no_cleanup_state(self):
        # A switch that is off means no deploy either; an owner install reusing the deployment record still works.
        os.environ[ENABLED_ENV_VAR] = "0"
        image = self.seed_submission("sub1", "1.0.0", "a")
        self.db.rows(SUBMISSION_COLLECTION)["sub1"]["deployment"]["owner_id"] = "teacher-a"
        self.svc.install_server_game(self.teacher, "sub1")
        self.assertEqual(self.db.rows(CLEANUP_COLLECTION), {})
        self.assertEqual(self.cloud.log, [])
        self.assertTrue(image)


class SweepConditionTests(CleanupBase):
    def sweep(self, limit=5):
        return self.svc.sweep_retired_services(limit=limit)

    def test_all_conditions_met_sends_one_delete_to_exactly_that_service(self):
        base = self.put_service(GOOD)
        other_base = self.put_service(OTHER)
        self.queue(GOOD)
        report = self.sweep()
        self.assertEqual(report["deleted"], [GOOD])
        self.assertEqual(self.cloud.calls("DELETE"), [base])
        self.assertNotIn(other_base, self.cloud.calls("DELETE"))
        self.assertTrue(all(path == base for method, path in self.cloud.log))  # it only ever talked about this one
        self.assertIsNone(self.entry(GOOD))
        self.assertIn("server_game_service_retired", self.audit_actions())

    def test_younger_than_ten_minutes_is_left_alone(self):
        self.put_service(GOOD)
        self.queue(GOOD, age_minutes=9)
        self.sweep()
        self.assertEqual(self.cloud.log, [])
        self.assertIsNotNone(self.entry(GOOD))

    def test_install_pointing_at_it_blocks_and_the_entry_stays(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        self.db.rows(MODULES_COLLECTION)["i1"] = {"id": "i1", "status": "installed", "service_name": GOOD,
                                                  "submission_id": "sub1"}
        self.db.rows(SUBMISSION_COLLECTION)["sub1"] = {"status": "deployed"}
        self.assertEqual(self.sweep()["waiting"], [GOOD])
        self.assertEqual(self.cloud.calls("DELETE"), [])
        self.assertIsNotNone(self.entry(GOOD))

    def test_uninstalled_or_revoked_installs_do_not_block(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        self.db.rows(MODULES_COLLECTION)["i1"] = {"id": "i1", "status": "uninstalled", "service_name": GOOD}
        self.db.rows(MODULES_COLLECTION)["i2"] = {"id": "i2", "status": "installed", "service_name": GOOD,
                                                  "submission_id": "sub-revoked"}
        self.db.rows(SUBMISSION_COLLECTION)["sub-revoked"] = {"status": "revoked"}
        self.assertEqual(self.sweep()["deleted"], [GOOD])

    def test_an_install_whose_submission_cannot_be_read_still_blocks(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        self.db.rows(MODULES_COLLECTION)["i1"] = {"id": "i1", "status": "installed", "service_name": GOOD,
                                                  "submission_id": "missing"}
        self.assertEqual(self.sweep()["waiting"], [GOOD])

    def test_deployed_submission_with_this_deployment_blocks(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        self.db.rows(SUBMISSION_COLLECTION)["sub1"] = {"status": "deployed", "deployment": {"service_name": GOOD}}
        self.assertEqual(self.sweep()["waiting"], [GOOD])
        self.assertEqual(self.cloud.calls("DELETE"), [])

    def test_open_room_pointing_at_it_blocks_but_a_stopped_room_does_not(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        self.db.rows("gameRooms")["g__c1"] = {"status": "running", "runtime_snapshot": {"service_name": GOOD}}
        self.assertEqual(self.sweep()["waiting"], [GOOD])
        self.assertEqual(self.cloud.calls("DELETE"), [])
        self.db.rows("gameRooms")["g__c1"]["status"] = "stopped"
        self.assertEqual(self.sweep()["deleted"], [GOOD])

    def test_in_use_for_a_day_drops_the_entry_without_touching_the_service(self):
        self.put_service(GOOD)
        self.queue(GOOD, age_minutes=25 * 60)
        self.db.rows(MODULES_COLLECTION)["i1"] = {"id": "i1", "status": "installed", "service_name": GOOD,
                                                  "submission_id": "s"}
        self.db.rows(SUBMISSION_COLLECTION)["s"] = {"status": "deployed"}
        self.assertEqual(self.sweep()["dropped"], [GOOD])
        self.assertIsNone(self.entry(GOOD))
        self.assertEqual(self.cloud.log, [])

    def test_wrong_name_is_refused_once_and_never_retried(self):
        for name in ("other-service-1", "TG-GAME-upper", "tg-game-" + "a" * 60):
            self.queue(name)
        report = self.sweep(limit=10)
        self.assertEqual(sorted(report["blocked"]), sorted(["other-service-1", "TG-GAME-upper", "tg-game-" + "a" * 60]))
        self.assertEqual(self.cloud.log, [])
        for name in report["blocked"]:
            self.assertEqual(self.entry(name)["blocked_reason"], "SERVICE_NAME_REFUSED")
        self.assertEqual(self.sweep(limit=10)["blocked"], [])  # no second try
        self.assertEqual(self.cloud.log, [])

    def test_missing_label_is_refused_and_not_retried(self):
        self.put_service(GOOD, labels={"thinkgrow-managed-by": "operator"})
        self.queue(GOOD)
        self.assertEqual(self.sweep()["blocked"], [GOOD])
        self.assertEqual(self.cloud.calls("DELETE"), [])
        self.assertEqual(self.entry(GOOD)["blocked_reason"], "RUNTIME_LABEL_MISSING")
        self.cloud.log.clear()
        self.sweep()
        self.assertEqual(self.cloud.log, [])

    def test_no_labels_at_all_is_refused(self):
        self.put_service(GOOD, labels={})
        self.queue(GOOD)
        self.assertEqual(self.sweep()["blocked"], [GOOD])

    def test_other_service_account_is_refused(self):
        self.put_service(GOOD, account=f"tg-game-runtime@other-project.iam.gserviceaccount.com")
        self.queue(GOOD)
        self.assertEqual(self.sweep()["blocked"], [GOOD])
        self.assertEqual(self.entry(GOOD)["blocked_reason"], "RUNTIME_ACCOUNT_MISMATCH")
        self.assertEqual(self.cloud.calls("DELETE"), [])

    def test_service_in_another_location_is_refused(self):
        self.put_service(GOOD, resource_name=f"projects/{PROJECT}/locations/europe-west1/services/{GOOD}")
        self.queue(GOOD)
        self.assertEqual(self.sweep()["blocked"], [GOOD])
        self.assertEqual(self.cloud.calls("DELETE"), [])

    def test_404_deletes_only_the_waiting_entry(self):
        self.queue(GOOD)  # no such service in Cloud Run
        self.assertEqual(self.sweep()["already_gone"], [GOOD])
        self.assertIsNone(self.entry(GOOD))
        self.assertEqual(self.cloud.calls("DELETE"), [])

    def test_cleanup_never_touches_state_images_submissions_or_installs(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        self.db.rows("serverGameStates")["st"] = {"x": 1}
        self.db.rows(SUBMISSION_COLLECTION)["sub1"] = {"status": "deployed"}
        self.db.rows(MODULES_COLLECTION)["i-other"] = {"id": "i-other", "status": "installed", "service_name": OTHER,
                                                       "submission_id": "sub1"}
        skip = (CLEANUP_COLLECTION, AUDIT_COLLECTION)
        before = self.snapshot(skip)
        self.sweep()
        after = self.snapshot(skip)
        self.assertEqual(before, after)

    def test_failure_counts_and_the_fifth_failure_stops_retrying(self):
        from cloud.identity import IdentityError as IE
        self.put_service(GOOD)
        self.queue(GOOD)
        self.cloud.delete_error = IE("x", 502, "SERVER_GAME_CLOUD_ERROR")
        for expected in range(1, CLEANUP_MAX_ATTEMPTS + 1):
            self.assertEqual(self.sweep()["failed"], [GOOD])
            self.assertEqual(self.entry(GOOD)["attempts"], expected)
            self.assertEqual(self.entry(GOOD)["last_error_code"], "SERVER_GAME_CLOUD_ERROR")
        self.cloud.log.clear()
        self.assertEqual(self.sweep(), {**self.sweep(), "failed": []})
        self.assertEqual(self.cloud.log, [])  # no sixth attempt
        self.assertIsNotNone(self.entry(GOOD))

    def test_limit_caps_the_entries_handled(self):
        names = [f"tg-game-quiz-{index:024d}" for index in range(5)]
        for name in names:
            self.put_service(name)
            self.queue(name)
        self.assertEqual(len(self.sweep(limit=2)["deleted"]), 2)
        self.assertEqual(len(self.cloud.calls("DELETE")), 2)

    def test_a_sweep_waiting_on_an_in_use_entry_does_not_starve_the_next_one(self):
        in_use = "tg-game-quiz-" + "1" * 24
        free = "tg-game-quiz-" + "2" * 24
        self.put_service(in_use)
        self.put_service(free)
        self.queue(in_use, age_minutes=60)
        self.queue(free, age_minutes=30)
        self.db.rows("gameRooms")["g"] = {"status": "running", "runtime_snapshot": {"service_name": in_use}}
        self.assertEqual(self.sweep(limit=1)["waiting"], [in_use])
        self.assertEqual(self.sweep(limit=1)["deleted"], [free])

    def test_status_is_read_only_and_says_what_blocks(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        self.queue(OTHER, age_minutes=2)
        self.db.rows("gameRooms")["g"] = {"status": "running", "runtime_snapshot": {"service_name": GOOD}}
        before = self.snapshot()
        rows = {row["service_name"]: row for row in self.svc.cleanup_status()}
        self.assertFalse(rows[GOOD]["deletable_now"])
        self.assertEqual(rows[GOOD]["used_by"]["rooms"], ["g"])
        self.assertEqual(rows[OTHER]["verdict"], "young")
        self.assertEqual(self.cloud.log, [])
        self.assertEqual(before, self.snapshot())


class RaceAndFailureTests(CleanupBase):
    def test_an_install_written_after_the_claim_is_seen_by_the_recheck(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        original = self.svc._service_users
        calls = []

        def users(name):
            calls.append(name)
            if len(calls) == 2:  # the second look happens after the sweep claimed the entry
                self.db.rows(MODULES_COLLECTION)["late"] = {"id": "late", "status": "installed", "service_name": name,
                                                            "submission_id": "s"}
                self.db.rows(SUBMISSION_COLLECTION)["s"] = {"status": "deployed"}
            return original(name)

        self.svc._service_users = users
        report = self.svc.sweep_retired_services(limit=2)
        self.assertEqual(report["waiting"], [GOOD])
        self.assertEqual(self.cloud.calls("DELETE"), [])
        self.assertIsNone(self.entry(GOOD)["claimed_at"])  # the claim was given back

    def test_an_install_that_meets_a_fresh_claim_is_undone_and_asks_for_a_retry(self):
        image1 = self.seed_submission("sub1", "1.0.0", "a")
        self.seed_submission("sub2", "2.0.0", "b")
        self.svc.install_server_game(self.teacher, "sub1")
        self.svc.install_server_game(self.teacher, "sub2")
        old = self.service_name(image1)
        install_id = _install_id("teacher-a", "quiz-battle-srv")
        before = copy.deepcopy(self.db.rows(MODULES_COLLECTION)[install_id])
        self.db.rows(CLEANUP_COLLECTION)[old]["claimed_at"] = datetime.now(timezone.utc).isoformat()
        with self.assertRaises(IdentityError) as caught:
            self.svc.install_server_game(self.teacher, "sub1")
        self.assertEqual(caught.exception.code, "SERVER_GAME_CLEANUP_IN_PROGRESS")
        self.assertEqual(self.db.rows(MODULES_COLLECTION)[install_id], before)  # still the newer install
        self.assertIn(old, self.db.rows(CLEANUP_COLLECTION))
        # an old claim (a sweep that died) does not block
        self.db.rows(CLEANUP_COLLECTION)[old]["claimed_at"] = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
        self.svc.install_server_game(self.teacher, "sub1")
        self.assertNotIn(old, self.db.rows(CLEANUP_COLLECTION))

    def test_a_sweep_that_blows_up_does_not_fail_install_or_revoke(self):
        self.seed_submission("sub1", "1.0.0", "a")
        with patch.object(ServerGameService, "sweep_retired_services", side_effect=RuntimeError("boom")):
            result = self.svc.install_server_game(self.teacher, "sub1")
            self.assertEqual(result["status"], "installed")
            self.svc.revoke_submission(self.reviewer, "sub1", {"reason": "합성"})
        self.assertEqual(self.db.rows(SUBMISSION_COLLECTION)["sub1"]["status"], "revoked")
        self.assertIn("server_game_cleanup_error", self.audit_actions())

    def test_a_queue_write_failure_does_not_fail_the_install(self):
        self.seed_submission("sub1", "1.0.0", "a")
        self.seed_submission("sub2", "2.0.0", "b")
        self.svc.install_server_game(self.teacher, "sub1")
        with patch("cloud.server_game_service.queue_retired_service", side_effect=RuntimeError("down")):
            result = self.svc.install_server_game(self.teacher, "sub2")
        self.assertEqual(result["version"], "2.0.0")

    def test_a_cloud_error_during_the_install_sweep_is_swallowed(self):
        from cloud.identity import IdentityError as IE
        image1 = self.seed_submission("sub1", "1.0.0", "a")
        self.seed_submission("sub2", "2.0.0", "b")
        self.svc.install_server_game(self.teacher, "sub1")
        old = self.service_name(image1)
        self.put_service(old)
        self.cloud.delete_error = IE("x", 502, "SERVER_GAME_CLOUD_ERROR")
        self.db.rows(CLEANUP_COLLECTION)  # entry appears when sub2 is installed; age it so the sweep acts
        self.svc.install_server_game(self.teacher, "sub2")
        self.db.rows(CLEANUP_COLLECTION)[old]["queued_at"] = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        result = self.svc.install_server_game(self.teacher, "sub2")  # the sweep after it hits the cloud error
        self.assertEqual(result["status"], "installed")
        self.assertEqual(self.entry(old)["attempts"], 1)

    def test_install_twice_gives_the_same_result(self):
        self.seed_submission("sub1", "1.0.0", "a")
        first = self.svc.install_server_game(self.teacher, "sub1")
        second = self.svc.install_server_game(self.teacher, "sub1")
        self.assertEqual(first, second)
        creates = [path for method, path in self.cloud.log if method == "POST" and "serviceId=" in path]
        self.assertEqual(len(creates), 1)  # the second call found the service and did not create another

    def test_the_install_sweep_removes_an_old_service_end_to_end(self):
        image1 = self.seed_submission("sub1", "1.0.0", "a")
        self.seed_submission("sub2", "2.0.0", "b")
        self.svc.install_server_game(self.teacher, "sub1")
        old_base = f"/v2/projects/{PROJECT}/locations/{REGION}/services/{self.service_name(image1)}"
        self.svc.install_server_game(self.teacher, "sub2")
        self.assertIn(old_base, self.cloud.services)  # not deleted at once: the entry has to age first
        self.db.rows(CLEANUP_COLLECTION)[self.service_name(image1)]["queued_at"] = (
            datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat()
        self.svc.install_server_game(self.teacher, "sub2")
        self.assertNotIn(old_base, self.cloud.services)
        self.assertEqual(self.cloud.calls("DELETE"), [old_base])


class ApprovedResourcesTests(CleanupBase):
    def deployed_resources(self, sub_id):
        service = next(iter(self.cloud.services.values()))
        return service["template"]["containers"][0]["resources"]["limits"], service["template"]

    def test_deploy_uses_the_approved_resources_not_the_manifest(self):
        self.seed_submission("sub1", "1.0.0", "a",
                             resources={"cpu": "2", "memory": "2Gi", "max_concurrency": 200, "max_instances": 2, "timeout_seconds": 300},
                             approval_resources={"cpu": "1.0", "memory": "512Mi", "max_concurrency": 10, "max_instances": 1, "timeout_seconds": 60})
        self.svc.install_server_game(self.teacher, "sub1")
        limits, template = self.deployed_resources("sub1")
        self.assertEqual(limits, {"cpu": "1.0", "memory": "512Mi"})
        self.assertEqual(template["maxInstanceRequestConcurrency"], 10)
        self.assertEqual(template["timeout"], "60s")
        self.assertEqual(template["scaling"]["maxInstanceCount"], 1)

    def test_deploy_falls_back_to_the_manifest_without_approved_resources(self):
        self.seed_submission("sub1", "1.0.0", "a",
                             resources={"cpu": "2", "memory": "1Gi", "max_concurrency": 7, "max_instances": 2, "timeout_seconds": 30})
        self.svc.install_server_game(self.teacher, "sub1")
        limits, template = self.deployed_resources("sub1")
        self.assertEqual(limits, {"cpu": "2", "memory": "1Gi"})
        self.assertEqual(template["maxInstanceRequestConcurrency"], 7)


class ScriptTests(CleanupBase):
    def run_script(self, argv, env=None, cloud=True):
        service = ServerGameService(self.db, None, cloud_client=self.cloud if cloud else None)
        out, err = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"GCLOUD_PROJECT": PROJECT, **(env or {})}), redirect_stdout(out), redirect_stderr(err):
            code = script.main(argv, service_factory=lambda: service)
        return code, out.getvalue(), err.getvalue()

    def test_status_reads_only(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        before = self.snapshot()
        code, out, _ = self.run_script(["--status"])
        self.assertEqual(code, 0)
        self.assertIn(GOOD, out)
        self.assertIn("DELETE", out)
        self.assertEqual(self.cloud.log, [])
        self.assertEqual(before, self.snapshot())
        code, out, _ = self.run_script(["--status", "--json"])
        self.assertTrue(json.loads(out)[0]["deletable_now"])

    def test_sweep_without_project_confirm_deletes_nothing(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        for argv in (["--sweep"], ["--sweep", "--project-confirm", "another-project"]):
            code, _, err = self.run_script(argv)
            self.assertEqual(code, 2)
            self.assertIn("Refusing", err)
        self.assertEqual(self.cloud.log, [])
        self.assertIsNotNone(self.entry(GOOD))

    def test_the_emulator_alone_is_not_a_confirmation_for_a_delete(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        code, _, _ = self.run_script(["--sweep"], env={"FIRESTORE_EMULATOR_HOST": "127.0.0.1:8080"})
        self.assertEqual(code, 2)
        self.assertEqual(self.cloud.log, [])

    def test_sweep_with_confirmation_deletes_and_limit_applies(self):
        names = [f"tg-game-quiz-{index:024d}" for index in range(4)]
        for name in names:
            self.put_service(name)
            self.queue(name)
        code, out, _ = self.run_script(["--sweep", "--project-confirm", PROJECT, "--limit", "3"])
        self.assertEqual(code, 0)
        self.assertEqual(len(self.cloud.calls("DELETE")), 3)
        self.assertEqual(len(self.db.rows(CLEANUP_COLLECTION)), 1)

    def test_bad_limit_is_refused_and_no_target_is_refused(self):
        self.assertEqual(self.run_script(["--sweep", "--project-confirm", PROJECT, "--limit", "0"])[0], 2)
        out, err = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {}, clear=False), redirect_stdout(out), redirect_stderr(err):
            os.environ.pop("GCLOUD_PROJECT", None)
            os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
            self.assertEqual(script.main(["--status"], service_factory=lambda: self.svc), 2)

    def test_switch_off_sweep_does_nothing(self):
        self.put_service(GOOD)
        self.queue(GOOD)
        code, out, _ = self.run_script(["--sweep", "--project-confirm", PROJECT], env={ENABLED_ENV_VAR: "0"})
        self.assertEqual(code, 0)
        self.assertIn("switched off", out)
        self.assertEqual(self.cloud.log, [])


if __name__ == "__main__":
    unittest.main()
