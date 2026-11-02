"""Comprehensive tests for ThinkGrow G4 Server Game Runtime Boundary & Isolation.

These are local synthetic service tests. They do not prove that the G1 host SDK,
Cloud Run worker lifecycle, live IAM/VPC policy, or offline Windows runtime is
integrated end to end.

Pillars covered:
1. URL Session Secrets Removal & Cookie Transport:
   - No bearer tokens in URL paths/queries.
   - HttpOnly, SameSite=Lax cookie-based session transport scoped to session prefix.
   - Single-use ticket exchange, token forgery/tampering/expiry/cross-class denial.
2. Execution Run Separation & Single Active Lease / Fence:
   - Execution scope: (module_digest, class_id, run_id).
   - Monotonic fence increments on each lease acquisition/failover.
   - Stale fence writes rejected.
   - State checkpoints (save/load) gated by active lease and fence.
   - Run and room authorization invalidation on teacher stop and idle timeout.
3. Pre-flight Check of Isolation Configuration (Fail-Closed):
   - Service account validation (dedicated runtime SA without excess GCP IAM roles).
   - Direct VPC egress (ALL_TRAFFIC) and untrusted network tags.
   - Resource limits (CPU, memory, max instances, container concurrency, timeout).
   - Cloud Run IAM invoker check: denies allUsers and allAuthenticatedUsers.
4. Permissions & Student Learning Activity Records Invariant:
   - Event type, sequence, identity derivation, and payload validation; full G1 host integration is not covered.
   - Monotonic sequence enforcement per (run_id, actor_id).
   - Payload size <= 64KB cap and reserved key protection.
   - Event deduplication and sliding-window rate limiting (20 events/sec).
   - Stored strictly in gameActivityRecords as learning activity (is_official_grade = False).
   - Records preserved across game update, rollback, or uninstallation.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import time
import unittest
from typing import Any, Dict, Optional

from cloud.identity import IdentityError
from cloud.server_game_service import ServerGameService, render_server_game_template
from cloud.server_game_routes import dispatch_server_game_route
from cloud.server_game_cloud import (
    verify_server_game_isolation_config,
    verify_cloud_run_invoker_iam,
    FORBIDDEN_RUNTIME_IAM_ROLES,
    MAX_ALLOWED_CPU,
    MAX_ALLOWED_MEMORY_BYTES,
)


# ==============================================================================
# In-Memory Synthetic Mocks for Firestore
# ==============================================================================

class MockDocSnap:
    def __init__(self, doc_id: str, data: Optional[Dict[str, Any]], ref: Optional[Any] = None):
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None
        self.exists = data is not None
        self.reference = ref

    def to_dict(self) -> Optional[Dict[str, Any]]:
        return copy.deepcopy(self._data) if self.exists else None


class MockDoc:
    def __init__(self, collection: Any, doc_id: str):
        self.collection = collection
        self.id = str(doc_id)

    def get(self, transaction: Any = None) -> MockDocSnap:
        data = self.collection.rows.get(self.id)
        return MockDocSnap(self.id, data, ref=self)

    def set(self, data: Dict[str, Any], merge: bool = False) -> None:
        if merge and self.id in self.collection.rows:
            self.collection.rows[self.id].update(copy.deepcopy(data))
        else:
            self.collection.rows[self.id] = copy.deepcopy(data)

    def update(self, data: Dict[str, Any]) -> None:
        if self.id not in self.collection.rows:
            raise KeyError(f"Document {self.id} not found")
        self.collection.rows[self.id].update(copy.deepcopy(data))

    def create(self, data: Dict[str, Any]) -> None:
        if self.id in self.collection.rows:
            raise AssertionError(f"Duplicate document {self.id}")
        self.set(data)

    def delete(self) -> None:
        self.collection.rows.pop(self.id, None)


class MockQuery:
    def __init__(self, collection: Any, filters: tuple = (), order_by: Any = None, limit_count: Any = None):
        self.collection = collection
        self.filters = list(filters)
        self._order_by = order_by
        self._limit_count = limit_count

    def where(self, field: str, op: str, value: Any) -> MockQuery:
        return MockQuery(self.collection, tuple([*self.filters, (field, op, value)]), self._order_by, self._limit_count)

    def order_by(self, field: str, direction: str = "ASCENDING") -> MockQuery:
        return MockQuery(self.collection, tuple(self.filters), (field, direction), self._limit_count)

    def limit(self, count: int) -> MockQuery:
        return MockQuery(self.collection, tuple(self.filters), self._order_by, count)

    def stream(self):
        matched = []
        for doc_id, row in list(self.collection.rows.items()):
            match = True
            for f, op, v in self.filters:
                val = row
                for part in f.split("."):
                    if not isinstance(val, dict):
                        val = None
                        break
                    val = val.get(part)
                if op == "==" and val != v:
                    match = False
                    break
                elif op == ">" and not (val is not None and val > v):
                    match = False
                    break
            if match:
                matched.append((doc_id, row))
        if self._order_by:
            field, direction = self._order_by
            matched.sort(key=lambda item: item[1].get(field, 0), reverse=(direction == "DESCENDING"))
        if self._limit_count is not None:
            matched = matched[:self._limit_count]
        for doc_id, row in matched:
            yield MockDocSnap(doc_id, row, ref=MockDoc(self.collection, doc_id))


class MockCollection:
    def __init__(self):
        self.rows: Dict[str, Dict[str, Any]] = {}

    def document(self, doc_id: str) -> MockDoc:
        return MockDoc(self, str(doc_id))

    def where(self, field: str, op: str, value: Any) -> MockQuery:
        return MockQuery(self).where(field, op, value)

    def stream(self):
        for doc_id, row in list(self.rows.items()):
            yield MockDocSnap(doc_id, row, ref=MockDoc(self, doc_id))


class MockDB:
    def __init__(self):
        self._collections: Dict[str, MockCollection] = {}

    def collection(self, name: str) -> MockCollection:
        if name not in self._collections:
            self._collections[name] = MockCollection()
        return self._collections[name]


# ==============================================================================
# Test Suite
# ==============================================================================

class ServerGameBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.db = MockDB()
        self.session_secret = "test-session-secret-key-32chars-minimum!!"
        self.service = ServerGameService(
            db=self.db,
            session_secret=self.session_secret,
            runtime_token_provider=lambda aud: "mock-runtime-identity-token",
        )

        # Set up test environment flags
        os.environ["THINKGROW_SERVER_GAMES_ENABLED"] = "1"
        os.environ["THINKGROW_SERVER_GAME_NETWORK_ISOLATION_VERIFIED"] = "1"
        os.environ["THINKGROW_UNTRUSTED_VPC_NETWORK"] = "thinkgrow-untrusted-vpc"
        os.environ["THINKGROW_UNTRUSTED_VPC_SUBNET"] = "thinkgrow-untrusted-subnet"
        os.environ["THINKGROW_GAME_PACKAGE_REVIEWER_UIDS"] = "rev-001"
        os.environ["THINKGROW_ENGINE_ORIGIN"] = "https://engine.run.app"

        self.teacher = {"id": "t-1", "uid": "t-1", "role": "teacher"}
        self.student = {"id": "s-1", "uid": "s-1", "role": "student"}
        self.other_student = {"id": "s-2", "uid": "s-2", "role": "student"}

        self.class_id = "class-alpha"
        self.game_id = "quiz-duel"
        self.sub_id = "sub-001"
        self.run_id = "run-20261101-001"
        self.image_digest = "us-central1-docker.pkg.dev/proj/untrusted-games/quiz@sha256:" + "a" * 64

        # Seed teacher profile & class
        self.db.collection("teachers").document("t-1").set({"uid": "t-1", "name": "Teacher Alpha"})
        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id, "owner_id": "t-1", "active": True, "students": ["s-1", "s-2"]
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__s-1").set({
            "class_id": self.class_id, "student_id": "s-1", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__s-2").set({
            "class_id": self.class_id, "student_id": "s-2", "active": True
        })

        # Seed submission & installed module
        self.db.collection("serverGameSubmissions").document(self.sub_id).set({
            "id": self.sub_id,
            "owner_id": "t-1",
            "source_module_id": self.game_id,
            "version": "1.0.0",
            "status": "deployed",
            "approval": {"build_artifact_digest": self.image_digest},
            "manifest": {
                "name": "quiz-duel",
                "version": "1.0.0",
                "runtime": {"engine": "node:20", "port": 8080, "health_path": "/api/health"},
                "resources": {"cpu": "1.0", "memory": "512Mi", "timeout_seconds": 300, "max_concurrency": 80},
                "endpoints": {"teacher": "/teacher.html", "student": "/play.html"},
                "permissions": {"allowed_roles": ["teacher", "student"], "events": [
                    "started", "stage_changed", "question_answered", "score_updated",
                    "paused", "resumed", "checkpoint_saved", "completed", "heartbeat",
                ]},
            },
        })
        self.db.collection("gameModules").document(f"install-{self.sub_id}").set({
            "id": f"install-{self.sub_id}",
            "owner_id": "t-1",
            "source_module_id": self.game_id,
            "status": "installed",
            "version": "1.0.0",
        })

        # Seed active game room
        self.db.collection("gameRooms").document(f"{self.game_id}__{self.class_id}").set({
            "game_id": self.game_id,
            "class_id": self.class_id,
            "room_code": "ROOM77",
            "status": "running",
            "run_id": self.run_id,
            "participants": {"s-1": {"joined_at": "2026-11-01T00:00:00Z"}, "s-2": {"joined_at": "2026-11-01T00:00:00Z"}},
            "runtime_snapshot": {
                "id": "install-sub-001",
                "install_id": "install-sub-001",
                "runtime_type": "server",
                "owner_id": "t-1",
                "source_module_id": self.game_id,
                "submission_id": self.sub_id,
                "image_digest": self.image_digest,
                "content_hash": "b" * 64,
                "version": "1.0.0",
                "cloud_run_url": "https://quiz-duel-srv-xyz.us-central1.run.app",
                "endpoints": {"teacher": "/teacher.html", "student": "/play.html"},
                "permissions": {"allowed_roles": ["teacher", "student"], "events": [
                    "started", "stage_changed", "question_answered", "score_updated",
                    "paused", "resumed", "checkpoint_saved", "completed", "heartbeat",
                ]},
            },
        })

        self.db.collection("serverGameRuns").document(self.run_id).set({
            "status": "active", "class_id": self.class_id, "game_id": self.game_id,
            "updated_at": "2026-11-01T00:00:00Z", "module_digest": self.image_digest,
            "worker": {"status": "ready", "origin": "https://quiz-duel-srv-xyz.us-central1.run.app"}
        })

    def _worker_cloud(self):
        class Cloud:
            def __init__(self):
                self.service = None
                self.creates = self.deletes = 0
                self.policy = {"bindings": []}
                self.lose_create_response = False
            def optional(self, host, path):
                return copy.deepcopy(self.service)
            def request(self, host, path, method="GET", payload=None):
                if host == "cloudresourcemanager.googleapis.com":
                    return {"bindings": []}
                if method == "POST" and "?serviceId=" in path:
                    self.creates += 1
                    self.service = {**copy.deepcopy(payload), "uri": "https://dedicated-run.run.app",
                                    "reconciling": True, "latestReadyRevision": "revision-1",
                                    "terminalCondition": {"state": "CONDITION_SUCCEEDED"}}
                    if self.lose_create_response:
                        raise RuntimeError("response lost after create")
                    return {"name": "projects/proj/locations/us-central1/operations/create"}
                if path.endswith(":getIamPolicy"):
                    return copy.deepcopy(self.policy)
                if path.endswith(":setIamPolicy"):
                    self.policy = payload["policy"]
                    return self.policy
                if method == "DELETE":
                    self.deletes += 1
                    self.service = None
                    return {"name": "projects/proj/locations/us-central1/operations/delete"}
                raise AssertionError((host, path, method))
        self.service.cloud_client = cloud = Cloud()
        self.service._cloud_location = lambda: ("proj", "us-central1")
        self.db.collection("serverGameRuns").document(self.run_id).delete()
        return cloud

    def _prepare_worker(self):
        return self.service.prepare_run_worker(self.teacher, self.class_id, self.game_id, self.run_id)

    def test_real_api_omitted_false_and_zero_defaults_remain_private_and_scale_to_zero(self):
        cloud = self._worker_cloud()
        self._prepare_worker()
        cloud.service["reconciling"] = False
        cloud.service.pop("invokerIamDisabled")
        cloud.service["template"]["scaling"].pop("minInstanceCount")
        self.assertEqual(self._prepare_worker()["status"], "ready")
        cloud.service["invokerIamDisabled"] = True
        with self.assertRaises(IdentityError) as error:
            self._prepare_worker()
        self.assertEqual(error.exception.code, "RUNTIME_NOT_READY")

    def test_worker_pending_blocks_shared_runtime_then_routes_dedicated_service(self):
        cloud = self._worker_cloud()
        with self.assertRaises(IdentityError) as error:
            self.service.issue_game_session_ticket(self.student, self.game_id, {"class_id": self.class_id})
        self.assertEqual(error.exception.code, "RUN_WORKER_NOT_READY")
        self.assertEqual(self._prepare_worker()["status"], "preparing")
        self.assertEqual(self._prepare_worker()["status"], "preparing")
        cloud.service["reconciling"] = False
        self.assertEqual(self._prepare_worker()["status"], "ready")
        self.assertEqual(cloud.creates, 1)
        request = cloud.request
        def ensure_ready_during_recheck(host, path, method="GET", payload=None):
            if path.endswith(":getIamPolicy"):
                current = self.db.collection("serverGameRuns").document(self.run_id).get().to_dict()
                self.assertEqual(current["worker"]["status"], "ready")
            return request(host, path, method, payload)
        cloud.request = ensure_ready_during_recheck
        self.assertEqual(self._prepare_worker()["status"], "ready")
        self.assertEqual(cloud.service["template"]["scaling"]["maxInstanceCount"], 1)
        ticket = self.service.issue_game_session_ticket(self.student, self.game_id, {"class_id": self.class_id})
        exchange = self.service.exchange_gateway_ticket({"ticket": ticket["ticket"]})
        authorized = self.service.authorize_gateway(exchange)
        self.assertEqual(authorized["origin"], "https://dedicated-run.run.app")
        self.service.terminate_run(self.teacher, self.class_id, self.game_id, self.run_id)
        self.assertEqual(cloud.deletes, 1)
        self.assertTrue(self.service.cleanup_run_worker(self.run_id))

    def test_scheduler_deletes_orphaned_worker_after_room_replacement(self):
        cloud = self._worker_cloud()
        self._prepare_worker()
        cloud.service["reconciling"] = False
        self._prepare_worker()
        self.db.collection("gameRooms").document(self.game_id + "__" + self.class_id).update({"run_id": "replacement"})
        self.service.sweep_idle_runs()
        self.assertEqual(cloud.deletes, 1)
        data = self.db.collection("serverGameRuns").document(self.run_id).get().to_dict()
        self.assertEqual(data["status"], "stopped")

    def test_worker_create_response_loss_recovers_without_duplicate(self):
        cloud = self._worker_cloud()
        cloud.lose_create_response = True
        with self.assertRaises(RuntimeError):
            self._prepare_worker()
        cloud.service["reconciling"] = False
        self.assertEqual(self._prepare_worker()["status"], "ready")
        self.assertEqual(cloud.creates, 1)

    def test_worker_rejects_foreign_service_and_student_control(self):
        cloud = self._worker_cloud()
        with self.assertRaises(IdentityError):
            self.service.prepare_run_worker(self.student, self.class_id, self.game_id, self.run_id)
        self.assertEqual(cloud.creates, 0)
        self._prepare_worker()
        cloud.service["labels"]["thinkgrow-run"] = "foreign"
        with self.assertRaises(IdentityError) as error:
            self._prepare_worker()
        self.assertEqual(error.exception.code, "RUN_SCOPE_CONFLICT")
        self.assertEqual(cloud.creates, 1)

    def test_stop_during_worker_preparation_never_publishes_ready(self):
        cloud = self._worker_cloud()
        self._prepare_worker()
        cloud.service["reconciling"] = False
        request = cloud.request
        def stop_during_request(host, path, method="GET", payload=None):
            if path.endswith(":setIamPolicy"):
                self.service.terminate_run(self.teacher, self.class_id, self.game_id, self.run_id)
            return request(host, path, method, payload)
        cloud.request = stop_during_request
        with self.assertRaises(IdentityError):
            self._prepare_worker()
        data = self.db.collection("serverGameRuns").document(self.run_id).get().to_dict()
        self.assertEqual(data["status"], "stopped")
        self.assertNotEqual(data["worker"]["status"], "ready")

    def _stateful_worker(self):
        cloud = self._worker_cloud()
        source = self.db.collection("serverGameSubmissions").document(self.sub_id)
        data = source.get().to_dict()
        data["manifest"]["runtime"]["state_protocol"] = "thinkgrow.server-state/1"
        source.set(data)
        state = {"instance_id": "process-1", "checkpoint": {"stage": 1}, "calls": []}
        def exchange(origin, payload):
            state["calls"].append(copy.deepcopy(payload))
            response = {"protocol": payload["protocol"], "run_id": payload["run_id"],
                        "fence": payload["fence"], "instance_id": state["instance_id"]}
            if payload["operation"] == "restore":
                state["checkpoint"] = copy.deepcopy(payload["checkpoint"])
                response["restored"] = True
            else:
                response["checkpoint"] = copy.deepcopy(state["checkpoint"])
            return response
        self.service.runtime_state_client = exchange
        self._prepare_worker()
        cloud.service["reconciling"] = False
        self.assertEqual(self._prepare_worker()["status"], "ready")
        env = cloud.service["template"]["containers"][0]["env"]
        self.assertEqual([row["value"] for row in env if row["name"] == "THINKGROW_RUN_ID"], [self.run_id])
        self.assertEqual([row["value"] for row in env if row["name"] == "THINKGROW_RUNTIME_MODE"], ["run"])
        self.assertTrue(any(row["operation"] == "restore" for row in state["calls"]))
        return cloud, state

    def test_uploaded_worker_restart_restores_checkpoint_before_admission(self):
        cloud, state = self._stateful_worker()
        state["checkpoint"] = {"stage": 3}
        self.service.maintain_run_worker(self.teacher, self.class_id, self.game_id, self.run_id)
        state["instance_id"], state["checkpoint"] = "process-2", {"stage": 0}
        result = self.service.maintain_run_worker(self.teacher, self.class_id, self.game_id, self.run_id)
        self.assertEqual(result["instance_id"], "process-2")
        self.assertEqual(state["checkpoint"], {"stage": 3})
        self.assertTrue(any(c["operation"] == "restore" for c in state["calls"]))
        run = self.db.collection("serverGameRuns").document(self.run_id)
        run.update({"lease_expires_at": 0})
        with self.assertRaises(IdentityError) as error:
            self.service._run_worker_origin({"run_id": self.run_id, "class_id": self.class_id,
                                            "game_id": self.game_id, "image_digest": self.image_digest})
        self.assertEqual(error.exception.code, "RUN_WORKER_LEASE_EXPIRED")

    def test_uploaded_worker_maintenance_is_serialized(self):
        cloud, state = self._stateful_worker()
        run = self.db.collection("serverGameRuns").document(self.run_id)
        before = run.get().to_dict()
        worker = before["worker"]
        worker.update(controller_until=time.time()+60, controller_token="another-controller")
        run.update({"worker": worker})
        count = len(state["calls"])
        result = self.service.maintain_run_worker(self.teacher, self.class_id, self.game_id, self.run_id)
        self.assertEqual(result["status"], "busy")
        self.assertEqual(len(state["calls"]), count)
        self.assertEqual(run.get().to_dict()["fence"], before["fence"])

    def test_uploaded_worker_wrong_fence_cannot_replace_saved_checkpoint(self):
        cloud, state = self._stateful_worker()
        run = self.db.collection("serverGameRuns").document(self.run_id)
        before = run.get().to_dict()["last_checkpoint"]
        self.service.runtime_state_client = lambda origin, payload: {
            "protocol": payload["protocol"], "run_id": payload["run_id"], "fence": payload["fence"]-1,
            "instance_id": "process-other", "checkpoint": {"stage": 99}}
        with self.assertRaises(IdentityError):
            self.service.maintain_run_worker(self.teacher, self.class_id, self.game_id, self.run_id)
        after = run.get().to_dict()
        self.assertEqual(after["last_checkpoint"], before)
        self.assertEqual(after["worker"]["status"], "recovering")

    def test_state_protocol_manifest_rejects_unknown_and_nonstring_values(self):
        from cloud.server_game_package import validate_server_manifest
        source = self.db.collection("serverGameSubmissions").document(self.sub_id).get().to_dict()
        for protocol in ("unknown", {}, [], None, False):
            manifest = copy.deepcopy(source["manifest"])
            manifest["runtime"]["state_protocol"] = protocol
            valid, reasons, warnings = validate_server_manifest(manifest)
            self.assertTrue(any("state_protocol" in reason for reason in reasons))

    def test_isolation_preflight_rejects_inherited_project_public_binding(self):
        from types import SimpleNamespace
        _, knative = render_server_game_template("proj", "us-central1", self.game_id, self.image_digest)
        client = SimpleNamespace(request=lambda *args: {"bindings": [
            {"role": "roles/run.invoker", "members": ["allUsers"]}]})
        with self.assertRaises(IdentityError) as error:
            verify_server_game_isolation_config(knative, client=client, project_id="proj")
        self.assertEqual(error.exception.code, "PROJECT_PUBLIC_BINDING_FORBIDDEN")

    def test_login_revocation_is_rechecked_without_storing_primary_cookie(self):
        from types import SimpleNamespace
        uid = "synthetic-auth-uid"
        auth_time = int(time.time()) - 10
        user = SimpleNamespace(disabled=False, tokens_valid_after_timestamp=0)
        self.db.collection("uidMappings").document(uid).set({
            "active": True, "role": "student", "app_user_id": self.student["id"]})
        self.service.identity = SimpleNamespace(
            app="synthetic-app", auth=SimpleNamespace(
                verify_session_cookie=lambda cookie, **kwargs: {"uid": uid, "auth_time": auth_time},
                get_user=lambda checked_uid, **kwargs: user))
        class_doc = self.db.collection("classes").document(self.class_id).get().to_dict()
        self.service._authorize_actor_class = lambda actor, class_id: class_doc
        cookie = "synthetic-primary-cookie-never-store"
        ticket = self.service.issue_game_session_ticket(self.student, self.game_id,
                    {"class_id": self.class_id, "run_id": self.run_id}, primary_cookie=cookie)
        exchanged = self.service.exchange_gateway_ticket({"ticket": ticket["ticket"]})
        stored = self.db.collection("serverGameSessions").document(exchanged["session_id"]).get().to_dict()
        self.assertEqual(stored["auth_uid"], uid)
        self.assertNotIn(cookie, json.dumps(stored))
        user.disabled = True
        self.service._login_check_cache.clear()
        with self.assertRaises(IdentityError) as error:
            self.service.authorize_gateway(exchanged)
        self.assertEqual(error.exception.code, "GAME_SESSION_REVOKED")

    def test_automatic_resume_must_pin_the_original_run(self):
        with self.assertRaises(IdentityError) as error:
            self.service.issue_game_session_ticket(self.student, self.game_id,
                {"class_id": self.class_id, "run_id": "previous-run"})
        self.assertEqual(error.exception.code, "GAME_ROOM_CLOSED")

    def test_state_client_rejects_external_or_credentialed_origins(self):
        from cloud.server_game_cloud import runtime_state_exchange
        for url in ("https://attacker.invalid", "https://user:pass@game.run.app",
                    "https://game.run.app/redirect", "http://game.run.app"):
            with self.assertRaises(IdentityError):
                runtime_state_exchange(url, {}, lambda origin: self.fail("token must not be issued"))

    @staticmethod
    def _g1_event(exchange, event_id, event_type, sequence, payload):
        host = exchange["host_context"]
        return {
            "type": "THINKGROW_GAME_EVENT",
            "event_id": event_id,
            "sequence": sequence,
            "publisher_id": host["publisher_id"],
            "game_id": host["game_id"],
            "game_release": host["game_release"],
            "content_sha256": host["content_sha256"],
            "install_id": host["install_id"],
            "run_id": host["run_id"],
            "credential_epoch": host["credential_epoch"],
            "source": host["source"],
            "scope": host["scope"],
            "event_type": event_type,
            "payload": payload,
            "client_claimed_at": "2026-11-01T00:00:00.000Z",
        }

    # ==========================================================================
    # Pillar 1 Tests: URL Secrets Removal & Cookie Transport
    # ==========================================================================

    def test_ticket_issuance_and_exchange_sets_cookie_metadata(self):
        """Ticket exchange returns HttpOnly cookie metadata and iframe entry without session in URL."""
        ticket_res = self.service.issue_game_session_ticket(
            self.student, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77", "version": "1.0.0"}
        )
        self.assertTrue(ticket_res["success"])
        self.assertIn("ticket", ticket_res)

        # Exchange ticket
        exchange_res = self.service.exchange_gateway_ticket({"ticket": ticket_res["ticket"]})
        self.assertEqual(exchange_res["role"], "student")
        self.assertEqual(exchange_res["class_id"], self.class_id)
        self.assertEqual(exchange_res["entry"], "/play.html")

        # Cookie transport metadata
        self.assertEqual(exchange_res["cookie_name"], "tg_server_game_session")
        expected_cookie_val = f"{exchange_res['session_id']}.{exchange_res['session']}"
        self.assertEqual(exchange_res["cookie_value"], expected_cookie_val)
        self.assertEqual(exchange_res["cookie_path"], f"/api/games/server-sessions/play/{exchange_res['session_id']}/")

        # Single-use: Second exchange of the same ticket must be rejected
        with self.assertRaises(IdentityError) as ctx:
            self.service.exchange_gateway_ticket({"ticket": ticket_res["ticket"]})
        self.assertEqual(ctx.exception.code, "GAME_TICKET_USED")

    def test_gateway_authorization_supports_cookie_token_and_rejects_tampered(self):
        """Gateway authorization verifies valid cookie tokens and rejects forged/expired tokens."""
        ticket_res = self.service.issue_game_session_ticket(
            self.student, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77"}
        )
        exchange = self.service.exchange_gateway_ticket({"ticket": ticket_res["ticket"]})

        # Authorize with cookie format: "<session_id>.<session_token>"
        auth_cookie = self.service.authorize_gateway({
            "session_id": exchange["session_id"],
            "session": exchange["cookie_value"]
        })
        self.assertEqual(auth_cookie["context"]["actor_id"], self.student["id"])
        self.assertTrue(auth_cookie["context"]["pseudonymous_actor_id"].startswith("actor-"))
        self.assertEqual(auth_cookie["context"]["role"], "student")
        self.assertEqual(auth_cookie["context"]["class_id"], self.class_id)
        self.assertEqual(auth_cookie["id_token"], "mock-runtime-identity-token")

        # Authorize with raw session token
        auth_raw = self.service.authorize_gateway({
            "session_id": exchange["session_id"],
            "session": exchange["session"]
        })
        self.assertEqual(auth_raw["context"]["actor_id"], auth_cookie["context"]["actor_id"])

        # Forged token must be rejected
        with self.assertRaises(IdentityError) as ctx:
            self.service.authorize_gateway({
                "session_id": exchange["session_id"],
                "session": "forged_session_token_1234567890123456"
            })
        self.assertEqual(ctx.exception.code, "GAME_SESSION_INVALID")

    def test_cross_class_ticket_rejected(self):
        """Ticket issued for class-alpha cannot be used or verified against class-beta."""
        ticket_res = self.service.issue_game_session_ticket(
            self.student, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77"}
        )
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_game_session_ticket(
                ticket_res["ticket"],
                expected_game_id=self.game_id,
                expected_class_id="class-beta"
            )
        self.assertEqual(ctx.exception.code, "SCOPE_MISMATCH")

    # ==========================================================================
    # Pillar 2 Tests: Execution Run Separation, Lease / Monotonic Fence & Checkpoints
    # ==========================================================================

    def test_run_lease_acquisition_single_active_owner_and_monotonic_fence(self):
        """Lease acquisition enforces single active owner and strictly monotonic fence."""
        # Worker 1 acquires lease
        lease1 = self.service.acquire_run_lease(
            self.teacher, self.class_id, self.game_id, self.run_id, worker_id="worker-node-1", ttl_seconds=60
        )
        self.assertEqual(lease1["fence"], 1)
        self.assertEqual(lease1["lease_owner"], "worker-node-1")
        self.assertEqual(lease1["status"], "active")

        # Worker 2 attempts acquisition while Worker 1 is still active -> Conflict (409)
        with self.assertRaises(IdentityError) as ctx:
            self.service.acquire_run_lease(
                self.teacher, self.class_id, self.game_id, self.run_id, worker_id="worker-node-2", ttl_seconds=60
            )
        self.assertEqual(ctx.exception.code, "RUN_LEASE_CONFLICT")

        # Same Worker 1 can re-acquire/renew its lease
        lease1_re = self.service.acquire_run_lease(
            self.teacher, self.class_id, self.game_id, self.run_id, worker_id="worker-node-1", ttl_seconds=60
        )
        self.assertEqual(lease1_re["fence"], 2)  # fence monotonically increments

    def test_student_cannot_control_a_server_game_lease_or_checkpoint(self):
        with self.assertRaises(IdentityError) as ctx:
            self.service.acquire_run_lease(
                self.student, self.class_id, self.game_id, self.run_id,
                worker_id="student-worker", ttl_seconds=60
            )
        self.assertEqual(ctx.exception.code, "TEACHER_REQUIRED")

        with self.assertRaises(IdentityError) as ctx:
            self.service.terminate_run(self.student, self.class_id, self.game_id, self.run_id)
        self.assertEqual(ctx.exception.code, "TEACHER_REQUIRED")

    def test_run_id_cannot_be_reused_for_another_scope(self):
        self.db.collection("serverGameRuns").document(self.run_id).set({
            "run_id": self.run_id, "class_id": "class-other", "game_id": self.game_id,
            "module_digest": self.image_digest, "status": "active", "fence": 1,
            "lease_owner": "old-worker", "lease_expires_at": time.time() + 60,
        })
        with self.assertRaises(IdentityError) as ctx:
            self.service.acquire_run_lease(
                self.teacher, self.class_id, self.game_id, self.run_id,
                worker_id="worker-node-2", ttl_seconds=60
            )
        self.assertEqual(ctx.exception.code, "RUN_SCOPE_CONFLICT")

    def test_public_ticket_exchange_does_not_return_cookie_secret(self):
        class Handler:
            command = "POST"
            path = "/api/games/server-sessions/exchange"
            headers = {}

            def cookie_value(self):
                return ""

            def send_json(self, status, payload):
                self.status, self.payload = status, payload

        handler = Handler()
        handled = dispatch_server_game_route(
            handler, handler.path, settings=type("Settings", (), {"public_origin": "https://example.invalid"})(),
            identity_provider=lambda: None, server_game_service_provider=lambda: self.service
        )
        self.assertTrue(handled)
        self.assertEqual(handler.status, 404)
        self.assertEqual(handler.payload["code"], "INTERNAL_GATEWAY_REQUIRED")
        self.assertNotIn("cookie_value", handler.payload)

    def test_lease_route_rejects_boolean_fence_before_coercion(self):
        class Handler:
            command = "POST"
            path = "/api/games/server-sessions/lease/renew"
            headers = {}

            def cookie_value(self):
                return ""

            def read_json(self, max_bytes):
                return {"run_id": "run-1", "worker_id": "worker-1", "fence": True}

            def send_json(self, status, payload):
                self.status, self.payload = status, payload

        handler = Handler()
        handled = dispatch_server_game_route(
            handler, handler.path, settings=type("Settings", (), {"public_origin": "https://example.invalid"})(),
            identity_provider=lambda: None, server_game_service_provider=lambda: self.service
        )
        self.assertTrue(handled)
        self.assertEqual(handler.status, 400)
        self.assertEqual(handler.payload["code"], "INVALID_INTEGER")

    def test_lease_renewal_and_stale_fence_rejection(self):
        """Lease renewal rejects stale fences from previous workers."""
        lease1 = self.service.acquire_run_lease(
            self.teacher, self.class_id, self.game_id, self.run_id, worker_id="worker-node-1", ttl_seconds=60
        )
        current_fence = lease1["fence"]

        # Valid renewal with matching fence
        renewed = self.service.renew_run_lease(
            self.teacher, self.run_id, worker_id="worker-node-1", fence=current_fence, ttl_seconds=60
        )
        self.assertTrue(renewed["renewed"])
        self.assertEqual(renewed["fence"], current_fence)

        # Stale fence write (e.g. fence - 1 or wrong fence)
        with self.assertRaises(IdentityError) as ctx:
            self.service.renew_run_lease(
                self.teacher, self.run_id, worker_id="worker-node-1", fence=current_fence + 99
            )
        self.assertEqual(ctx.exception.code, "STALE_FENCE_REJECTED")

        # Wrong worker attempting renewal
        with self.assertRaises(IdentityError) as ctx:
            self.service.renew_run_lease(
                self.teacher, self.run_id, worker_id="worker-node-impostor", fence=current_fence
            )
        self.assertEqual(ctx.exception.code, "STALE_FENCE_REJECTED")

    def test_state_checkpoint_persistence_and_stale_write_rejection(self):
        """State checkpoints are saved and loaded reliably, rejecting stale fence writes."""
        lease = self.service.acquire_run_lease(
            self.teacher, self.class_id, self.game_id, self.run_id, worker_id="worker-node-1", ttl_seconds=60
        )
        fence = lease["fence"]

        checkpoint_data = {
            "round": 3,
            "scores": {"s-1": 150, "s-2": 120},
            "phase": "active_question",
        }

        # Save checkpoint
        save_res = self.service.save_run_checkpoint(
            self.teacher, self.run_id, worker_id="worker-node-1", fence=fence, checkpoint_data=checkpoint_data
        )
        self.assertEqual(save_res["checkpoint_version"], 1)

        # Load checkpoint (e.g. on client reconnection or container resume)
        loaded = self.service.load_run_checkpoint(
            self.teacher, self.run_id, worker_id="worker-node-1", fence=fence
        )
        self.assertEqual(loaded["checkpoint"]["round"], 3)
        self.assertEqual(loaded["checkpoint"]["scores"]["s-1"], 150)

        # Stale fence checkpoint save must be rejected
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_run_checkpoint(
                self.teacher, self.run_id, worker_id="worker-node-1", fence=fence + 5, checkpoint_data={"round": 4}
            )
        self.assertEqual(ctx.exception.code, "STALE_FENCE_REJECTED")

        # Checkpoint payload exceeding 128KB limit must be rejected
        large_payload = {"huge_blob": "x" * (130 * 1024)}
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_run_checkpoint(
                self.teacher, self.run_id, worker_id="worker-node-1", fence=fence, checkpoint_data=large_payload
            )
        self.assertEqual(ctx.exception.code, "CHECKPOINT_TOO_LARGE")

    def test_run_termination_invalidates_active_sessions_and_room(self):
        """Terminating a run invalidates the room, active sessions, and lease."""
        ticket = self.service.issue_game_session_ticket(
            self.student, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77"}
        )
        exchange = self.service.exchange_gateway_ticket({"ticket": ticket["ticket"]})

        # Initially authorized
        auth = self.service.authorize_gateway({"session_id": exchange["session_id"], "session": exchange["session"]})
        self.assertEqual(auth["context"]["run_id"], self.run_id)

        # Teacher stops/terminates the run
        term = self.service.terminate_run(self.teacher, self.class_id, self.game_id, self.run_id, reason="teacher_stop")
        self.assertEqual(term["status"], "stopped")

        # Subsequent authorize call immediately fails with GAME_ROOM_CLOSED
        with self.assertRaises(IdentityError) as ctx:
            self.service.authorize_gateway({"session_id": exchange["session_id"], "session": exchange["session"]})
        self.assertEqual(ctx.exception.code, "GAME_ROOM_CLOSED")

    def test_idle_sweep_stops_idle_server_rooms(self):
        rooms = self.db.collection("gameRooms")
        server_room_id = f"{self.game_id}__{self.class_id}"
        server_room = rooms.rows.pop(server_room_id)
        # Non-server rooms must not consume the bounded scan before server rooms.
        rooms.rows["static-room-a"] = {"status": "running", "runtime_snapshot": {"runtime_type": "static"}}
        rooms.rows["static-room-b"] = {"status": "running", "runtime_snapshot": {"runtime_type": "static"}}
        rooms.rows[server_room_id] = server_room
        room_ref = rooms.document(server_room_id)
        room_ref.update({"participants": {}, "last_participant_left_at": time.time() - 700})
        from unittest.mock import patch
        with patch("cloud.server_game_service.notify_gateway_terminate_run", return_value=0):
            result = self.service.sweep_idle_runs(max_runs=1)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["rooms_scanned"], 1)
        self.assertEqual(result["checked"], 1)
        self.assertEqual(result["terminated"], 1)
        self.assertEqual(self.db.collection("serverGameRuns").document(self.run_id).get().to_dict()["status"], "stopped")

    def test_idle_timeout_terminates_run(self):
        """Idle room with no participants past timeout terminates automatically."""
        # Empty participants and old timestamp
        room_ref = self.db.collection("gameRooms").document(f"{self.game_id}__{self.class_id}")
        room_ref.update({
            "participants": {},
            "last_participant_left_at": time.time() - 700  # > 600s
        })
        terminated = self.service.check_run_idle(self.class_id, self.game_id, self.run_id, idle_timeout_seconds=600)
        self.assertTrue(terminated)
        # Run is now stopped
        run_snap = self.db.collection("serverGameRuns").document(self.run_id).get()
        self.assertEqual(run_snap.to_dict()["status"], "stopped")
        self.assertEqual(run_snap.to_dict()["termination_reason"], "idle_timeout")

    def test_idle_timeout_does_not_stop_a_room_without_a_trusted_timestamp(self):
        room_ref = self.db.collection("gameRooms").document(f"{self.game_id}__{self.class_id}")
        room_ref.update({"participants": {}, "last_participant_left_at": None, "created_at": None, "opened_at": None})
        self.assertFalse(self.service.check_run_idle(self.class_id, self.game_id, self.run_id, idle_timeout_seconds=600))
        self.assertEqual(room_ref.get().to_dict()["status"], "running")

    # ==========================================================================
    # Pillar 3 Tests: Pre-flight Check of Isolation Configuration (Fail-Closed)
    # ==========================================================================

    def test_cloud_run_reserved_port_is_not_sent_as_an_environment_variable(self):
        from cloud.server_game_cloud import v2_service
        receipt, knative = render_server_game_template("proj", "us-central1", self.game_id, self.image_digest)
        container = v2_service(knative)["template"]["containers"][0]
        self.assertEqual(container["ports"], [{"containerPort": 8080}])
        self.assertNotIn("PORT", [row["name"] for row in container["env"]])
        self.assertNotIn("- name: PORT", receipt)
        _, underscored = render_server_game_template("proj", "us-central1", "quiz_duel", self.image_digest)
        values = {row["name"]: row["value"] for row in v2_service(underscored)["template"]["containers"][0]["env"]}
        self.assertEqual(values["THINKGROW_GAME_ID"], "quiz_duel")
        self.assertEqual(values["THINKGROW_CLASS_ID"], "release-probe")

    def test_valid_isolation_descriptor_passes_preflight(self):
        """Valid isolation descriptor passes pre-flight checks."""
        _, knative = render_server_game_template(
            "schoolclassscorecheck", "us-central1", "quiz-duel", self.image_digest
        )
        receipt = verify_server_game_isolation_config(knative)
        self.assertTrue(receipt["valid"])
        self.assertEqual(receipt["service_account"], "tg-game-runtime@schoolclassscorecheck.iam.gserviceaccount.com")
        self.assertEqual(receipt["vpc_access"]["egress"], "ALL_TRAFFIC")
        self.assertEqual(receipt["resources"]["cpu"], "1.0")
        self.assertEqual(receipt["resources"]["memory"], "512Mi")

    def test_invalid_service_account_rejected_by_isolation_check(self):
        """Service account with invalid pattern or privileged identity rejected."""
        _, knative = render_server_game_template(
            "schoolclassscorecheck", "us-central1", "quiz-duel", self.image_digest
        )
        knative["spec"]["template"]["spec"]["serviceAccountName"] = "privileged-sa@schoolclassscorecheck.iam.gserviceaccount.com"
        with self.assertRaises(IdentityError) as ctx:
            verify_server_game_isolation_config(knative)
        self.assertEqual(ctx.exception.code, "INVALID_RUNTIME_SERVICE_ACCOUNT")

    def test_forbidden_iam_role_on_runtime_sa_rejected(self):
        """Service account having broad IAM roles (e.g. roles/owner) rejected."""
        _, knative = render_server_game_template(
            "schoolclassscorecheck", "us-central1", "quiz-duel", self.image_digest
        )

        class MockCloudClientWithForbiddenRole:
            def request(self, host, path, method="GET", payload=None):
                if "getIamPolicy" in path:
                    return {
                        "bindings": [
                            {
                                "role": "roles/owner",
                                "members": ["serviceAccount:tg-game-runtime@schoolclassscorecheck.iam.gserviceaccount.com"]
                            }
                        ]
                    }
                return {}

        with self.assertRaises(IdentityError) as ctx:
            verify_server_game_isolation_config(knative, client=MockCloudClientWithForbiddenRole(), project_id="schoolclassscorecheck")
        self.assertEqual(ctx.exception.code, "EXCESSIVE_IAM_ROLE")

    def test_cloud_run_invoker_iam_rejects_all_users(self):
        """Cloud Run IAM invoker check rejects allUsers or unapproved identities."""
        policy_public = {
            "bindings": [
                {"role": "roles/run.invoker", "members": ["allUsers"]}
            ]
        }
        with self.assertRaises(IdentityError) as ctx:
            verify_cloud_run_invoker_iam(policy_public, allowed_invoker_sa="think-grow-api-sa@proj.iam.gserviceaccount.com")
        self.assertEqual(ctx.exception.code, "PUBLIC_INVOCATION_FORBIDDEN")

        policy_valid = {
            "bindings": [
                {"role": "roles/run.invoker", "members": ["serviceAccount:think-grow-api-sa@proj.iam.gserviceaccount.com"]}
            ]
        }
        # Valid policy does not raise
        verify_cloud_run_invoker_iam(policy_valid, allowed_invoker_sa="think-grow-api-sa@proj.iam.gserviceaccount.com")

    def test_resource_limit_violations_rejected(self):
        """Resource limit exceedances (CPU, memory, maxScale, concurrency) rejected."""
        _, knative = render_server_game_template(
            "schoolclassscorecheck", "us-central1", "quiz-duel", self.image_digest
        )
        # Exceed CPU (> 2.0)
        knative["spec"]["template"]["spec"]["containers"][0]["resources"]["limits"]["cpu"] = "4.0"
        with self.assertRaises(IdentityError) as ctx:
            verify_server_game_isolation_config(knative)
        self.assertEqual(ctx.exception.code, "CPU_LIMIT_EXCEEDED")

        # Exceed Memory (> 1Gi)
        knative["spec"]["template"]["spec"]["containers"][0]["resources"]["limits"]["cpu"] = "1.0"
        knative["spec"]["template"]["spec"]["containers"][0]["resources"]["limits"]["memory"] = "4Gi"
        with self.assertRaises(IdentityError) as ctx:
            verify_server_game_isolation_config(knative)
        self.assertEqual(ctx.exception.code, "MEMORY_LIMIT_EXCEEDED")

    # ==========================================================================
    # Pillar 4 Tests: Permissions & Learning Activity Records Invariant
    # ==========================================================================

    def test_record_game_event_g1_envelope_and_server_sequence(self):
        """The service derives host identity and assigns a monotonic run sequence."""
        ticket = self.service.issue_game_session_ticket(
            self.student, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77"}
        )
        exchange = self.service.exchange_gateway_ticket({"ticket": ticket["ticket"]})
        session_id = exchange["session_id"]
        session_token = exchange["session"]

        # Valid event sequence 1: started
        ev1 = self._g1_event(exchange, "ev-001", "started", 1, {"stage": "stage_1"})
        res1 = self.service.record_game_event(session_id, session_token, ev1)
        self.assertEqual(res1["status"], "recorded")
        self.assertEqual(res1["run_sequence"], 1)

        # Valid event sequence 2: question_answered
        ev2 = self._g1_event(exchange, "ev-002", "question_answered", 2,
                             {"question_id": "q1", "is_correct": True, "score_delta": 10})
        res2 = self.service.record_game_event(session_id, session_token, ev2)
        self.assertEqual(res2["status"], "recorded")
        self.assertEqual(res2["run_sequence"], 2)

        # Client sequences may restart after a reload; the server sequence remains monotonic.
        ev_after_reload = self._g1_event(exchange, "ev-003", "score_updated", 1, {"score": 10})
        res3 = self.service.record_game_event(session_id, session_token, ev_after_reload)
        self.assertEqual(res3["status"], "recorded")
        self.assertEqual(res3["run_sequence"], 3)

    def test_game_event_deduplication(self):
        """Duplicate event_id is handled idempotently without duplicate storage."""
        ticket = self.service.issue_game_session_ticket(
            self.student, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77"}
        )
        exchange = self.service.exchange_gateway_ticket({"ticket": ticket["ticket"]})

        ev = self._g1_event(exchange, "ev-dedup-100", "started", 1, {"stage": "entry"})
        res1 = self.service.record_game_event(exchange["session_id"], exchange["session"], ev)
        self.assertEqual(res1["status"], "recorded")

        # Re-sending identical event_id
        res2 = self.service.record_game_event(exchange["session_id"], exchange["session"], ev)
        self.assertEqual(res2["status"], "deduplicated")

    def test_game_event_payload_size_limit_and_reserved_key_protection(self):
        """Payload > 64KB or tampering with reserved keys (__thinkgrow, actor_id, etc.) rejected."""
        ticket = self.service.issue_game_session_ticket(
            self.student, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77"}
        )
        exchange = self.service.exchange_gateway_ticket({"ticket": ticket["ticket"]})

        # Reserved key override attempt
        ev_tamper = self._g1_event(exchange, "ev-tamper", "score_updated", 1,
                                   {"actor_id": "teacher-admin", "score": 9999})
        with self.assertRaises(IdentityError) as ctx:
            self.service.record_game_event(exchange["session_id"], exchange["session"], ev_tamper)
        self.assertEqual(ctx.exception.code, "RESERVED_KEY_OVERRIDE")

        # Exceeding 64KB payload
        huge_ev = self._g1_event(exchange, "ev-huge", "stage_changed", 1,
                                 {"large_state": "x" * (65 * 1024)})
        with self.assertRaises(IdentityError) as ctx:
            self.service.record_game_event(exchange["session_id"], exchange["session"], huge_ev)
        self.assertEqual(ctx.exception.code, "EVENT_PAYLOAD_TOO_LARGE")

    def test_records_stored_as_learning_activity_not_official_grades(self):
        """Game records are stored strictly as learning activities and not official grades."""
        ticket = self.service.issue_game_session_ticket(
            self.student, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77"}
        )
        exchange = self.service.exchange_gateway_ticket({"ticket": ticket["ticket"]})

        ev = self._g1_event(exchange, "ev-record-01", "completed", 10, {"final_score": 100})
        self.service.record_game_event(exchange["session_id"], exchange["session"], ev)

        rec = next(iter(self.db.collection("gameActivityRecords").rows.values()))
        self.assertIsNotNone(rec)
        self.assertEqual(rec["record_type"], "learning_activity")
        self.assertFalse(rec["is_official_grade"])
        self.assertEqual(rec["actor_id"], "s-1")
        self.assertEqual(rec["class_id"], self.class_id)
        self.assertEqual(rec["run_id"], self.run_id)

        # Official grades collection (e.g. gradingResults or schoolRecordDrafts) remains untouched
        self.assertEqual(len(self.db.collection("gradingResults").rows), 0)
        self.assertEqual(len(self.db.collection("schoolRecordDrafts").rows), 0)


    def test_concurrent_30_students_event_submission_and_rate_limiting(self):
        """Simulate 30 students in the same classroom submitting events concurrently; enforce 20/s rate limit."""
        room_ref = self.db.collection("gameRooms").document(f"{self.game_id}__{self.class_id}")
        room_data = room_ref.get().to_dict() or {}
        participants = dict(room_data.get("participants") or {})
        for i in range(1, 31):
            participants[f"student_{i:02d}"] = {}
        room_data["participants"] = participants
        room_ref.set(room_data)

        sessions = []
        for i in range(1, 31):
            s_id = f"student_{i:02d}"
            # Seed student profile & class membership
            self.db.collection("students").document(s_id).set({"id": s_id, "name": f"학생_{i:02d}"})
            self.db.collection("classMemberships").document(f"{self.class_id}__{s_id}").set({
                "class_id": self.class_id, "student_id": s_id, "active": True
            })
            # Issue ticket & exchange
            ticket = self.service.issue_game_session_ticket(
                {"id": s_id, "role": "student"}, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77"}
            )
            exchange = self.service.exchange_gateway_ticket({"ticket": ticket["ticket"]})
            sessions.append((s_id, exchange))

        # Each of the 30 students submits 1 'started' event
        for idx, (s_id, ex) in enumerate(sessions):
            ev = self._g1_event(ex, f"ev-start-{s_id}", "started", 1, {"ready": True})
            res = self.service.record_game_event(ex["session_id"], ex["session"], ev)
            self.assertEqual(res["status"], "recorded")
            self.assertEqual(res["run_sequence"], idx + 1)

        self.assertEqual(len(self.db.collection("gameActivityRecords").rows), 30)

        # Rate limiting test: student 1 submits 19 more events in the same second window (total 20 -> OK)
        s1_id, s1_ex = sessions[0]
        for seq in range(2, 21):
            ev = self._g1_event(s1_ex, f"ev-burst-{seq}", "question_answered", seq, {"q_id": seq, "correct": True})
            res = self.service.record_game_event(s1_ex["session_id"], s1_ex["session"], ev)
            self.assertEqual(res["status"], "recorded")

        # 21st event from student 1 in the same 1-second window MUST be rejected with 429
        ev_excess = self._g1_event(s1_ex, "ev-excess-21", "question_answered", 21, {"q_id": 21})
        with self.assertRaises(IdentityError) as ctx:
            self.service.record_game_event(s1_ex["session_id"], s1_ex["session"], ev_excess)
        self.assertEqual(ctx.exception.code, "RATE_LIMIT_EXCEEDED")
        self.assertEqual(ctx.exception.status, 429)

    def test_teacher_activity_feed_privacy_hides_raw_ids_and_payloads(self):
        """Teacher UI activity feed exposes roster names and event types, but hides raw student IDs and internal payloads."""
        # Seed student profile
        self.db.collection("students").document("s-1").set({"id": "s-1", "name": "홍길동"})
        ticket = self.service.issue_game_session_ticket(
            self.student, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77"}
        )
        exchange = self.service.exchange_gateway_ticket({"ticket": ticket["ticket"]})

        # Submit an event containing sensitive/internal game payload
        secret_payload = {"secret_level": 42, "internal_score": 999, "student_secret_note": "do-not-leak"}
        ev = self._g1_event(exchange, "ev-privacy-01", "stage_changed", 1, secret_payload)
        self.service.record_game_event(exchange["session_id"], exchange["session"], ev)

        # Teacher queries run activity
        activity = self.service.list_run_activity(self.teacher, self.class_id, self.game_id, self.run_id)
        self.assertEqual(activity["run_id"], self.run_id)
        self.assertEqual(len(activity["events"]), 1)

        event_item = activity["events"][0]
        # Privacy Invariant 1: actor_id is completely stripped
        self.assertNotIn("actor_id", event_item)
        # Privacy Invariant 2: payload details are completely stripped
        self.assertNotIn("payload", event_item)
        self.assertNotIn("secret_level", str(event_item))
        self.assertNotIn("student_secret_note", str(event_item))
        # Privacy Invariant 3: Roster display name is resolved cleanly
        self.assertEqual(event_item.get("actor_name"), "홍길동")
        self.assertEqual(event_item.get("event_type"), "stage_changed")

    def test_unauthorized_event_capability_rejected(self):
        """Events not granted in runtime/manifest capabilities are rejected with 403."""
        ticket = self.service.issue_game_session_ticket(
            self.student, self.game_id, {"class_id": self.class_id, "room_code": "ROOM77"}
        )
        exchange = self.service.exchange_gateway_ticket({"ticket": ticket["ticket"]})

        # Manifest only permitted ALLOWED_SERVER_GAME_EVENTS; test an unauthorized event type
        tampered_ev = self._g1_event(exchange, "ev-unauth-01", "admin_elevate", 1, {})
        with self.assertRaises(IdentityError) as ctx:
            self.service.record_game_event(exchange["session_id"], exchange["session"], tampered_ev)
        self.assertEqual(ctx.exception.code, "EVENT_CAPABILITY_DENIED")

    def test_active_teardown_wiring_notifies_gateway_on_terminate_and_stop(self):
        """Termination best-effort notifies the same-instance gateway control route."""
        from unittest.mock import patch, MagicMock
        from cloud.game_service import GameService

        with patch("urllib.request.urlopen") as mock_urlopen:
            mock_resp = MagicMock()
            mock_resp.read.return_value = json.dumps({"ok": True, "sockets_closed": 3}).encode("utf-8")
            mock_resp.__enter__.return_value = mock_resp
            mock_urlopen.return_value = mock_resp

            # Case 1: ServerGameService.terminate_run triggers gateway termination
            with patch.dict(os.environ, {"THINKGROW_GATEWAY_CONTROL_URL": "http://127.0.0.1:8080", "THINKGROW_GATEWAY_CONTROL_SECRET": "synthetic-gateway-control-secret-32"}):
                res = self.service.terminate_run(self.teacher, self.class_id, self.game_id, self.run_id)
                self.assertEqual(res["status"], "stopped")
                self.assertEqual(res["sockets_closed"], 3)
                self.assertTrue(mock_urlopen.called)
                req = mock_urlopen.call_args[0][0]
                self.assertEqual(req.full_url, "http://127.0.0.1:8080/api/games/server-sessions/control/terminate-run")
                self.assertEqual(req.get_header("Authorization"), "Bearer synthetic-gateway-control-secret-32")
                payload = json.loads(req.data.decode("utf-8"))
                self.assertEqual(payload["run_id"], self.run_id)

            mock_urlopen.reset_mock()

            # Case 2: GameService.stop_game triggers gateway termination when run_id is linked to room
            with patch.dict(os.environ, {"THINKGROW_GATEWAY_CONTROL_URL": "http://127.0.0.1:8080", "THINKGROW_GATEWAY_CONTROL_SECRET": "synthetic-gateway-control-secret-32"}):
                ident = type("MockIdent", (), {"db": self.db, "settings": None, "app": None, "authorize_teacher_class": lambda *a, **k: True})(); game_svc = GameService(ident)
                stop_res = game_svc.stop_game(self.teacher, self.game_id, {"class_id": self.class_id})
                self.assertTrue(stop_res["success"])
                self.assertEqual(stop_res["status"], "stopped")
                self.assertTrue(mock_urlopen.called)
                req2 = mock_urlopen.call_args[0][0]
                self.assertEqual(req2.get_header("Authorization"), "Bearer synthetic-gateway-control-secret-32")
                payload2 = json.loads(req2.data.decode("utf-8"))
                self.assertEqual(payload2["run_id"], self.run_id)


if __name__ == "__main__":
    unittest.main()
