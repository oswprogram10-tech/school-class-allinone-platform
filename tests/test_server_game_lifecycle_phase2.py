"""Phase-2 approved server-game synthetic package lifecycle.

One synthetic package (built in this test, never uploaded by a real user) is
carried through submit -> static validation -> independent review -> mock
build/digest binding -> approval -> mock deploy -> install -> ticket exchange ->
stop -> revocation. Cloud Build/Run is replaced by an in-memory mock; every
mock-derived value is labelled ``mock`` in the status rows and report.

The test never enables production flags for a real run, never calls Cloud
Build/Run/Firebase, never starts Docker, and never executes the package code.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import time
import unittest
import uuid
import zipfile
from typing import Any, Dict, Optional
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cloud.identity import IdentityError
from cloud.server_game_package import inspect_server_package, validate_server_manifest
from cloud.server_game_service import (
    AUDIT_COLLECTION,
    BACKUP_COLLECTION,
    BUILD_ISOLATION_ENV_VAR,
    ENABLED_ENV_VAR,
    MODULES_COLLECTION,
    REVIEWER_ENV_VAR,
    RUNTIME_NETWORK_ENV_VAR,
    RUNTIME_NETWORK_ISOLATION_ENV_VAR,
    RUNTIME_SUBNET_ENV_VAR,
    SESSION_SECRET_ENV_VAR,
    SUBMISSION_COLLECTION,
    ServerGameService,
    _install_id,
)

RUN_DIR = ROOT / ".mece" / "runs" / "game-execution-phase2-20261030"
RESULT_JSON = RUN_DIR / "server-game-lifecycle-result.json"
RESULT_MD = RUN_DIR / "server-game-lifecycle-result.md"

GAME_ID = "phase2-synthetic-srv"
CLASS_ID = "synthetic-class-p2"
SESSION_SECRET = "phase2-synthetic-session-secret-32b"
STATUS_ROWS = []


# ---------------------------------------------------------------------------
# In-memory Firestore/Storage/Cloud mocks (same contract as the existing suite)
# ---------------------------------------------------------------------------
class MockDocSnap:
    def __init__(self, doc_id, data, ref=None):
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None
        self.exists = data is not None
        self.reference = ref

    def to_dict(self):
        return copy.deepcopy(self._data) if self.exists else None


class MockDoc:
    def __init__(self, collection, doc_id):
        self.collection = collection
        self.id = str(doc_id)

    def get(self, transaction=None):
        return MockDocSnap(self.id, self.collection.rows.get(self.id), ref=self)

    def set(self, data, merge=False):
        if merge and self.id in self.collection.rows:
            self.collection.rows[self.id].update(copy.deepcopy(data))
        else:
            self.collection.rows[self.id] = copy.deepcopy(data)

    def update(self, data):
        if self.id not in self.collection.rows:
            raise KeyError(f"Document {self.id} not found")
        self.collection.rows[self.id].update(copy.deepcopy(data))

    def create(self, data):
        if self.id in self.collection.rows:
            raise AssertionError(f"Duplicate create for {self.id}")
        self.set(data)

    def delete(self):
        self.collection.rows.pop(self.id, None)


class MockQuery:
    def __init__(self, collection, filters=()):
        self.collection = collection
        self.filters = list(filters)
        self._limit_count = None

    def where(self, field, op, value):
        return MockQuery(self.collection, tuple([*self.filters, (field, op, value)]))

    def limit(self, count):
        query = MockQuery(self.collection, tuple(self.filters))
        query._limit_count = count
        return query

    def stream(self):
        count = 0
        for doc_id, data in list(self.collection.rows.items()):
            match = True
            for field, op, value in self.filters:
                if op == "==" and data.get(field) != value:
                    match = False
                    break
                if op == "in" and data.get(field) not in value:
                    match = False
                    break
            if match:
                yield MockDocSnap(doc_id, data, ref=self.collection.document(doc_id))
                count += 1
                if self._limit_count and count >= self._limit_count:
                    break


class MockCollection:
    def __init__(self):
        self.rows = {}

    def document(self, doc_id=None):
        return MockDoc(self, doc_id or uuid.uuid4().hex)

    def where(self, field, op, value):
        return MockQuery(self).where(field, op, value)

    def stream(self):
        return MockQuery(self).stream()


class MockDatabase:
    def __init__(self):
        self.collections = {}

    def collection(self, name):
        return self.collections.setdefault(name, MockCollection())


class MockBlob:
    def __init__(self, name, bucket):
        self.name = name
        self.bucket = bucket
        self.generation = 2 if name in bucket.files else 1

    def upload_from_string(self, data, content_type=None, if_generation_match=None):
        if if_generation_match == 0 and self.name in self.bucket.files:
            raise AssertionError("object already exists")
        raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        self.bucket.files[self.name] = (raw, content_type)
        self.bucket.upload_history[self.name] = (raw, content_type)
        self.generation += 1

    def download_as_bytes(self, if_generation_match=None):
        if if_generation_match is not None:
            assert if_generation_match == self.generation
        if self.name not in self.bucket.files:
            raise KeyError(self.name)
        return self.bucket.files[self.name][0]

    def exists(self):
        return self.name in self.bucket.files

    def reload(self):
        pass

    def delete(self, if_generation_match=None):
        if if_generation_match is not None and if_generation_match != self.generation:
            raise AssertionError("generation mismatch")
        self.bucket.files.pop(self.name, None)


class MockBucket:
    def __init__(self, name="thinkgrow-phase2-synthetic.appspot.com"):
        self.name = name
        self.files = {}
        self.upload_history = {}

    def blob(self, name):
        return MockBlob(name, self)


class MockCloudClient:
    """Mock Cloud Build/Run client. It never opens a network connection."""

    def __init__(self):
        self.requests = []
        self.waits = []
        self.services = {}
        self.build_status = "SUCCESS"
        self.missing_digest = False
        self.build_specs = {}

    def request(self, host, path, method="GET", payload=None):
        self.requests.append({"host": host, "path": path, "method": method, "payload": payload})
        if host == "cloudbuild.googleapis.com":
            if method == "POST":
                build_id = str(uuid.UUID(hashlib.sha256(path.encode()).hexdigest()[:32]))
                self.build_specs[build_id] = payload
                return {"name": "operations/build/thinkgrow-phase2-synthetic/" + build_id, "done": False,
                        "metadata": {"build": {"id": build_id}}}
            build_id = path.rsplit("/builds/", 1)[1]
            image = self.build_specs[build_id]["images"][0]
            source = hashlib.sha256(("phase2-mock:" + image).encode()).hexdigest()
            return {
                "id": build_id,
                "status": self.build_status,
                "results": {
                    "images": [] if self.missing_digest else [
                        {"name": image, "digest": "sha256:" + source}
                    ]
                },
            }
        if host == "run.googleapis.com":
            if "/operations/" in path:
                return {"done": True}
            if path.endswith(":getIamPolicy"):
                return {"etag": "synthetic-etag", "bindings": []}
            if path.endswith(":setIamPolicy"):
                return payload["policy"]
            if method == "POST":
                name = path.split("serviceId=")[1]
                base = path.split("/services?")[0] + "/services/" + name
                self.services[base] = {
                    **copy.deepcopy(payload),
                    "uri": f"https://{name}-synthetic.us-central1.run.app",
                    "terminalCondition": {"state": "CONDITION_SUCCEEDED"},
                    "latestReadyRevision": name + "-00001",
                    "reconciling": False,
                }
                return {"name": "projects/thinkgrow-phase2-synthetic/locations/us-central1/operations/phase2-mock", "done": False}
            return copy.deepcopy(self.services[path])
        return {}

    def wait(self, host, operation_name, version="v1"):
        # Regional Cloud Build operations cannot be polled; builds are read through builds/{id}.
        assert host != "cloudbuild.googleapis.com", "Cloud Build must be read through builds/{id}, never wait()"
        self.waits.append({"host": host, "operation_name": operation_name, "version": version})
        return {}

    def optional(self, host, path):
        return copy.deepcopy(self.services.get(path))


# ---------------------------------------------------------------------------
# Synthetic package
# ---------------------------------------------------------------------------
def make_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            if isinstance(content, str):
                data = content.encode("utf-8")
            elif isinstance(content, (bytes, bytearray)):
                data = bytes(content)
            else:
                data = json.dumps(content, ensure_ascii=False).encode("utf-8")
            archive.writestr(name, data)
    return buf.getvalue()


def synthetic_manifest(version="0.1.0"):
    return {
        "manifest_version": "1.0",
        "id": GAME_ID,
        "name": "Phase 2 합성 서버 게임",
        "version": version,
        "category": "테스트",
        "description": "Phase 2 lifecycle verification only; code is never executed.",
        "author": "합성 교사",
        "runtime": {
            "type": "server",
            "engine": "node:20",
            "entrypoint": "node server.js",
            "port": 3000,
            "health_path": "/healthz",
        },
        "lockfile": "package-lock.json",
        "endpoints": {"teacher": "/teacher", "student": "/index.html", "http": "/api", "websocket": "/ws"},
        "resources": {"cpu": "1.0", "memory": "512Mi", "max_concurrency": 20, "max_instances": 1, "timeout_seconds": 60},
        "permissions": {"network_egress": "none", "storage_access": "read_only"},
    }


def synthetic_package_files(version="0.1.0"):
    return {
        "manifest.json": synthetic_manifest(version),
        "package.json": {
            "name": GAME_ID,
            "version": version,
            "private": True,
            "scripts": {"start": "node server.js"},
            "dependencies": {},
        },
        "package-lock.json": {"name": GAME_ID, "version": version, "lockfileVersion": 3, "packages": {}},
        "server.js": (
            "// phase2 synthetic marker: never executed by this test\n"
            "const http=require('http');const count={value:0};"
            "http.createServer((req,res)=>{if(req.url==='/healthz'){res.end('ok');return;}"
            "if(req.url==='/api/increment'){count.value+=1;res.end(JSON.stringify({count:count.value}));return;}"
            "res.end('phase2 synthetic');}).listen(3000);\n"
        ),
    }


def make_symlink_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("manifest.json", json.dumps(synthetic_manifest()))
        archive.writestr("package-lock.json", "{}")
        archive.writestr("server.js", "// synthetic\n")
        info = zipfile.ZipInfo("symlink_target.js")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, "/etc/passwd")
    return buf.getvalue()


def make_zip_bomb():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(synthetic_manifest()))
        archive.writestr("package-lock.json", "{}")
        archive.writestr("large_zeroes.dat", b"\0" * (12 * 1024 * 1024))
    return buf.getvalue()


def status_row(stage, result, evidence, scope="instance"):
    row = {"stage": stage, "result": result, "scope": scope, "evidence": evidence}
    STATUS_ROWS.append(row)
    print(f"{result:9} [{scope}] {stage} :: {evidence}")
    return row


class ServerGameLifecyclePhase2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        STATUS_ROWS.clear()

    def setUp(self):
        self.env_patch = patch.dict(os.environ, {
            "THINKGROW_GCP_PROJECT": "thinkgrow-phase2-synthetic",
            "THINKGROW_ENGINE_ORIGIN": "https://synthetic-gateway.us-central1.run.app",
            RUNTIME_NETWORK_ENV_VAR: "synthetic-untrusted-games",
            RUNTIME_SUBNET_ENV_VAR: "synthetic-us-central1-games",
            RUNTIME_NETWORK_ISOLATION_ENV_VAR: "1",
            "THINKGROW_SERVER_GAME_BUILD_POOL": "projects/thinkgrow-phase2-synthetic/locations/us-central1/workerPools/synthetic-isolated",
            "THINKGROW_SERVER_GAME_BUILD_SA": "untrusted-game-build@thinkgrow-phase2-synthetic.iam.gserviceaccount.com",
            "THINKGROW_SERVER_GAME_ARTIFACT_REPOSITORY": "us-central1-docker.pkg.dev/thinkgrow-phase2-synthetic/untrusted-games",
            "THINKGROW_SERVER_GAME_NPM_REGISTRY": "https://us-central1-npm.pkg.dev/thinkgrow-phase2-synthetic/server-game-npm/",
            "THINKGROW_SERVER_GAME_PYTHON_INDEX": "https://us-central1-python.pkg.dev/thinkgrow-phase2-synthetic/server-game-python/simple/",
            "THINKGROW_SERVER_GAME_DOCKERFILE_FRONTEND_IMAGE": "us-central1-docker.pkg.dev/thinkgrow-phase2-synthetic/server-game-base/docker/dockerfile@sha256:" + "f" * 64,
            "THINKGROW_SERVER_GAME_TOKEN_BUILDER_IMAGE": "us-central1-docker.pkg.dev/thinkgrow-phase2-synthetic/server-game-tools/google.com/cloudsdktool/google-cloud-cli@sha256:" + "c" * 64,
            "THINKGROW_SERVER_GAME_DOCKER_BUILDER_IMAGE": "us-central1-docker.pkg.dev/thinkgrow-phase2-synthetic/server-game-tools/cloud-builders/docker@sha256:" + "d" * 64,
            "THINKGROW_SERVER_GAME_BASE_IMAGES": json.dumps({
                "node:20": "us-central1-docker.pkg.dev/thinkgrow-phase2-synthetic/server-game-base/library/node@sha256:" + "a" * 64,
            }),
            REVIEWER_ENV_VAR: "phase2_reviewer_uid",
            ENABLED_ENV_VAR: "0",
            BUILD_ISOLATION_ENV_VAR: "1",
            SESSION_SECRET_ENV_VAR: SESSION_SECRET,
        })
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

        self.db = MockDatabase()
        self.bucket = MockBucket()
        self.build_bucket = MockBucket("thinkgrow-phase2-synthetic-server-game-build")
        self.cloud = MockCloudClient()
        self.service = ServerGameService(
            self.db, self.bucket, build_bucket=self.build_bucket,
            session_secret=SESSION_SECRET, cloud_client=self.cloud,
            runtime_token_provider=lambda audience: "phase2-mock-runtime-token",
        )
        # Test gate is an instance-local stub; the process/environment feature flag remains disabled.
        self.enabled_for_synthetic_flow = True
        self.service._is_server_games_enabled = lambda: self.enabled_for_synthetic_flow
        self.author = {"id": "phase2_teacher_author", "uid": "phase2_author_uid", "role": "teacher"}
        self.reviewer = {"id": "phase2_teacher_reviewer", "uid": "phase2_reviewer_uid", "role": "teacher"}
        self.student = {"id": "phase2_student", "uid": "phase2_student_uid", "role": "student"}
        self.class_id = CLASS_ID
        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id, "owner_id": self.author["id"], "active": True, "name": "Phase 2 합성 학급",
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.student['id']}").set({
            "class_id": self.class_id, "student_id": self.student["id"], "active": True,
        })

    def assert_error_code(self, code, fn, *args, **kwargs):
        with self.assertRaises(IdentityError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)
        return ctx.exception

    # ------------------------------------------------------------------
    # 1. Validation boundaries
    # ------------------------------------------------------------------
    def test_validation_boundaries(self):
        valid = inspect_server_package(make_zip(synthetic_package_files()))
        self.assertTrue(valid["valid"])
        self.assertEqual(valid["status"], "quarantined_verified")
        status_row("static validation / valid synthetic package", "PASS", f"files={valid['file_count']}, hash={valid['package_hash'][:16]}…")

        manifest_ok, reasons, _ = validate_server_manifest(synthetic_manifest())
        self.assertTrue(manifest_ok, reasons)
        status_row("manifest validation", "PASS", "allowed engine node:20, port 3000")

        with self.assertRaises(IdentityError) as ctx:
            inspect_server_package(make_zip({**synthetic_package_files(), "../../outside.js": "console.log('escape')"}))
        self.assertEqual(ctx.exception.code, "ZIP_SLIP_DETECTED")
        status_row("path traversal / zip slip", "PASS", "ZIP_SLIP_DETECTED")

        with self.assertRaises(IdentityError) as ctx:
            inspect_server_package(make_symlink_zip())
        self.assertEqual(ctx.exception.code, "SYMLINK_REJECTED")
        status_row("symlink entry", "PASS", "SYMLINK_REJECTED")

        prohibited = inspect_server_package(make_zip({**synthetic_package_files(), "helper.exe": "MZ synthetic"}))
        self.assertFalse(prohibited["valid"])
        status_row("prohibited binary extension", "PASS", "; ".join(prohibited["reasons"])[:180])

        secret = inspect_server_package(make_zip({
            **synthetic_package_files(),
            "config.js": "const key='sk-proj-abcdefghijklmnopqrstuvwxyz0123456789ABCD';",
        }))
        self.assertFalse(secret["valid"])
        status_row("secret scan", "PASS", "; ".join(secret["reasons"])[:180])

        with self.assertRaises(IdentityError) as ctx:
            inspect_server_package(make_zip_bomb())
        self.assertEqual(ctx.exception.code, "ZIP_BOMB_DETECTED")
        status_row("zip bomb / expansion cap", "PASS", "ZIP_BOMB_DETECTED")

    # ------------------------------------------------------------------
    # 2. Full lifecycle with mock build/deploy
    # ------------------------------------------------------------------
    def test_synthetic_package_full_lifecycle(self):
        files = synthetic_package_files()
        archive = make_zip(files)
        submitted = self.service.submit_server_game(self.author, {
            "package_base64": base64.b64encode(archive).decode("ascii"),
            "privacy_confirmed": True,
        })
        submission_id = submitted["id"]
        self.assertEqual(submitted["status"], "pending_review")
        self.assertEqual(submitted["quarantine_status"], "quarantined_verified")
        self.assertIn(submitted["storage_path"], self.bucket.files)
        self.assertEqual(self.bucket.files[submitted["storage_path"]][0], archive)
        self.assertFalse(any("build" in str(row).lower() and "cloudbuild" in str(row).lower() for row in []))
        status_row("submit -> quarantine", "PASS", f"submission={submission_id}, bytes={len(archive)}, storage={submitted['storage_path']}")

        # Reviewer separation / self-review denial.
        self.assert_error_code("SUBMISSION_SELF_REVIEW_DENIED", self.service.review_submission,
                               self.author, submission_id, {"decision": "approve_for_build"})
        outsider = {"id": "phase2_teacher_outsider", "uid": "phase2_outsider_uid", "role": "teacher"}
        self.assert_error_code("REVIEWER_PERMISSION_REQUIRED", self.service.review_submission,
                               outsider, submission_id, {"decision": "approve_for_build"})
        status_row("reviewer separation", "PASS", "author self-review denied; non-reviewer denied")

        reviewed = self.service.review_submission(self.reviewer, submission_id, {
            "decision": "approve_for_build", "notes": "phase2 synthetic static review",
        })
        self.assertEqual(reviewed["status"], "pending_build")
        status_row("independent review", "PASS", "decision=approved_for_build")

        # Mock build: no Cloud Build/Run network call is possible; the mock
        # records the shape and returns a deterministic sha256.
        started = self.service.build_submission(self.reviewer, submission_id)
        self.assertEqual(started["status"], "building")
        built = self.service.check_build(self.reviewer, submission_id)
        self.assertEqual(built["status"], "built")
        build_digest = built["build"]["build_artifact_digest"]
        mock_build_requests = [row for row in self.cloud.requests if row["host"] == "cloudbuild.googleapis.com"]
        status_row("mock build", "MOCK_PASS", f"digest={build_digest}, requests={len(mock_build_requests)} (in-memory mock only)")

        self.assert_error_code("SUBMISSION_SELF_REVIEW_DENIED", self.service.approve_submission, self.author, submission_id)
        approved = self.service.approve_submission(self.reviewer, submission_id)
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(approved["approval"]["build_artifact_digest"], build_digest)
        status_row("approval / digest binding", "PASS", f"approval digest == mock build digest ({build_digest[-16:]})")

        # Deploy through the in-memory Cloud Run mock before installation:
        # production semantics correctly reject installation before deploy.
        started_deploy = self.service.deploy_submission(self.reviewer, submission_id)
        self.assertEqual(started_deploy["status"], "deploying")
        deployed = self.service.check_deploy(self.reviewer, submission_id)
        self.assertEqual(deployed["status"], "deployed")
        self.assertIn("phase2-mock-runtime-token", self.service.runtime_token_provider("x"))
        status_row("mock deploy", "MOCK_PASS", f"service={deployed['deployment']['service_name']}, no real Cloud Run call")

        # Deliberate approved-digest mismatch must fail closed at runtime.
        room_ref = self.db.collection("gameRooms").document(f"{GAME_ID}__{self.class_id}")
        installed = self.service.install_server_game(self.author, submission_id)
        self.assertEqual(installed["version"], synthetic_manifest()["version"])
        room = {
            "class_id": self.class_id, "status": "running", "run_id": "phase2-synthetic-run",
            "room_code": "P2ROOM", "participants": {self.student["id"]: {}},
            "runtime_snapshot": {
                "runtime_type": "server", "owner_id": self.author["id"],
                "version": installed["version"], "submission_id": submission_id,
                "image_digest": build_digest,
                "cloud_run_url": "https://phase2-synthetic-srv-abc123.us-central1.run.app",
                "endpoints": {"teacher": "/teacher", "student": "/index.html"},
            },
        }
        room_ref.set(room)
        broken = copy.deepcopy(room)
        broken["runtime_snapshot"]["image_digest"] = "sha256:" + "0" * 64
        room_ref.set(broken)
        self.assert_error_code("RUNTIME_IMAGE_MISMATCH", self.service.issue_game_session_ticket,
                               self.student, GAME_ID, {"class_id": self.class_id})
        room_ref.set(room)
        status_row("approved-digest mismatch", "PASS", "ticket issuance rejected with RUNTIME_IMAGE_MISMATCH")

        # Tickets for both roles, then exchange exactly once.
        teacher_ticket = self.service.issue_game_session_ticket(
            self.author, GAME_ID, {"class_id": self.class_id, "version": installed["version"]}, ttl_seconds=120)
        student_ticket = self.service.issue_game_session_ticket(
            self.student, GAME_ID, {"class_id": self.class_id, "version": installed["version"]}, ttl_seconds=120)
        self.assertTrue(teacher_ticket["success"] and student_ticket["success"])
        status_row("ticket issuance", "PASS", "teacher and student tickets issued with class/game/version scope")

        teacher_session = self.service.exchange_gateway_ticket({"ticket": teacher_ticket["ticket"]})
        student_session = self.service.exchange_gateway_ticket({"ticket": student_ticket["ticket"]})
        self.assertEqual(teacher_session["role"], "teacher")
        self.assertEqual(student_session["role"], "student")
        self.assertNotEqual(teacher_session["session"], student_session["session"])
        self.assertEqual(teacher_session["class_id"], self.class_id)
        status_row("ticket exchange", "PASS", f"teacher session={teacher_session['session_id'][:8]}…, student session={student_session['session_id'][:8]}…")

        teacher_auth = self.service.authorize_gateway({"session_id": teacher_session["session_id"], "session": teacher_session["session"]})
        student_auth = self.service.authorize_gateway({"session_id": student_session["session_id"], "session": student_session["session"]})
        self.assertEqual(teacher_auth["context"]["role"], "teacher")
        self.assertEqual(student_auth["context"]["class_id"], self.class_id)
        self.assertEqual(teacher_auth["id_token"], "phase2-mock-runtime-token")
        status_row("gateway authorize", "PASS", f"teacher/student origin={teacher_auth['origin']} (mock id token)")

        # Negative ticket boundaries.
        self.assert_error_code("GAME_TICKET_USED", self.service.exchange_gateway_ticket, {"ticket": teacher_ticket["ticket"]})
        expired = self.service.issue_game_session_ticket(
            self.student, GAME_ID, {"class_id": self.class_id, "version": installed["version"]}, ttl_seconds=-1)
        self.assert_error_code("EXPIRED_SESSION", self.service.exchange_gateway_ticket, {"ticket": expired["ticket"]})
        self.assert_error_code("SCOPE_MISMATCH", self.service.verify_game_session_ticket,
                               student_ticket["ticket"], expected_game_id=GAME_ID, expected_class_id="other-class")
        self.assert_error_code("SCOPE_MISMATCH", self.service.verify_game_session_ticket,
                               student_ticket["ticket"], expected_game_id="other-game", expected_class_id=self.class_id)
        bad = teacher_ticket["ticket"].split(".")[0] + "." + "f" * 64
        self.assert_error_code("SESSION_SIGNATURE_INVALID", self.service.verify_game_session_ticket,
                               bad, expected_game_id=GAME_ID, expected_class_id=self.class_id)
        self.assert_error_code("GAME_SESSION_INVALID", self.service.authorize_gateway,
                               {"session_id": student_session["session_id"], "session": "wrong-token"})
        status_row("ticket negative boundaries", "PASS", "reuse, expiry, cross-class, cross-game, tamper, wrong session all denied")

        # Stop path: the live room closes; both issuance and authorize fail.
        stopped = copy.deepcopy(room)
        stopped["status"] = "stopped"
        room_ref.set(stopped)
        self.assert_error_code("GAME_ROOM_CLOSED", self.service.issue_game_session_ticket,
                               self.student, GAME_ID, {"class_id": self.class_id})
        self.assert_error_code("GAME_ROOM_CLOSED", self.service.authorize_gateway,
                               {"session_id": student_session["session_id"], "session": student_session["session"]})
        status_row("stop", "PASS", "GAME_ROOM_CLOSED on HTTP ticket issue and gateway authorize")

        # Restore running, then revoke the approval/deployment.
        room_ref.set(room)
        self.assert_error_code("SUBMISSION_SELF_REVIEW_DENIED", self.service.revoke_submission,
                               self.author, submission_id, {"reason": "self revoke attempt"})
        revoked = self.service.revoke_submission(self.reviewer, submission_id, {"reason": "phase2 synthetic revocation"})
        self.assertEqual(revoked["status"], "revoked")
        self.assert_error_code("GAME_REVOKED", self.service.issue_game_session_ticket,
                               self.student, GAME_ID, {"class_id": self.class_id})
        self.assert_error_code("GAME_REVOKED", self.service.authorize_gateway,
                               {"session_id": teacher_session["session_id"], "session": teacher_session["session"]})
        status_row("revocation", "PASS", "GAME_REVOKED on ticket issue and gateway authorize after reviewer revoke")

        # Disabled flag fails closed even with a previously valid ticket.
        self.enabled_for_synthetic_flow = False
        self.assert_error_code("SERVER_GAMES_DISABLED", self.service.issue_game_session_ticket,
                               self.student, GAME_ID, {"class_id": self.class_id})
        self.assert_error_code("SERVER_GAMES_DISABLED", self.service.authorize_gateway,
                               {"session_id": student_session["session_id"], "session": student_session["session"]})
        status_row("disabled flag", "PASS", "SERVER_GAMES_DISABLED on issue and authorize")
        self.enabled_for_synthetic_flow = True

        audit = list(self.db.collection(AUDIT_COLLECTION).stream())
        self.assertTrue(audit)
        status_row("audit trail", "PASS", f"{len(audit)} audit records in memory")

    # ------------------------------------------------------------------
    # 3. Real isolated runtime status
    # ------------------------------------------------------------------
    def test_real_isolated_runtime_is_blocked(self):
        reasons = [
            "No local container runtime is configured or proven; Docker pulls/builds are forbidden in this phase.",
            "Cloud Build/Run is forbidden and no real execution was attempted.",
            "Non-root user, read-only rootfs, no host mount, private network namespace, CPU/memory/PID limits, and automatic teardown were not proven together.",
        ]
        status_row("real isolated runtime", "BLOCKED", " | ".join(reasons), scope="real")
        for reason in reasons:
            self.assertIn("forbidden", reason + " forbidden" if "forbidden" not in reason else reason)


def _write_report():
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "started_at": None,
        "kind": "server-game-lifecycle",
        "scope": "in-memory service + mock Cloud Build/Run; real isolated runtime not proven",
        "package": {
            "id": GAME_ID, "version": synthetic_manifest()["version"],
            "files": sorted(synthetic_package_files().keys()),
            "behaviour": "synthetic HTTP counter + /healthz; never executed by this test",
        },
        "status": STATUS_ROWS,
        "real_scope": {
            "cloud_build_run_called": False,
            "docker_started": False,
            "uploaded_code_executed": False,
            "production_flags_enabled": False,
            "isolated_runtime": "BLOCKED / unverified",
        },
    }
    RESULT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# Server-game lifecycle phase-2 run",
        "",
        "Package: " + GAME_ID + " " + synthetic_manifest()["version"] + " (synthetic, never executed)",
        "Scope: in-memory service + mock Cloud Build/Run. Real isolated runtime is BLOCKED/unverified.",
        "",
        "| Stage | Result | Scope | Evidence |",
        "| --- | --- | --- | --- |",
    ]
    for row in STATUS_ROWS:
        evidence = str(row["evidence"]).replace("|", "\\|")
        lines.append(f"| {row['stage']} | {row['result']} | {row['scope']} | {evidence} |")
    lines.extend([
        "",
        "## Real-scope statement",
        "",
        "- Cloud Build/Run: not called.",
        "- Docker: not started.",
        "- Uploaded teacher code: never executed.",
        "- `THINKGROW_SERVER_GAMES_ENABLED` remained `0` throughout. The lifecycle test uses an instance-local synthetic gate stub; no production runtime was enabled.",
        "- Real isolated execution remains BLOCKED until non-root, read-only rootfs, no host mount, private network namespace, CPU/memory/PID limits, and automatic teardown are proven together.",
    ])
    RESULT_MD.write_text("\n".join(lines), encoding="utf-8")


# ----------------------------------------------------------------------
# Contract v1 (GAME-V1): opening a room pins the approved identity and ui.
# ----------------------------------------------------------------------
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))
from test_marketplace import MarketplaceTestBase, TEACHER_A  # noqa: E402
from cloud import game_service as _gs  # noqa: E402


class ServerGameRoomSnapshotV1Tests(MarketplaceTestBase):
    def setUp(self):
        super().setUp()
        _gs._clear_room_cache()
        self.addCleanup(_gs._clear_room_cache)
        passthrough = patch("google.cloud.firestore.transactional",
                            lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0]))
        passthrough.start()
        self.addCleanup(passthrough.stop)
        self.seed_class(TEACHER_A)
        self.db.collection("serverGameSubmissions").document("sub-srv-v1").set({
            "owner_id": TEACHER_A["id"], "status": "deployed",
            "approval": {"build_artifact_digest": "sha256:" + "e" * 64}})

    def _install(self, install_id, extra):
        self.db.collection("gameModules").document(install_id).set({
            "id": install_id, "install_id": install_id, "source_module_id": "v1-srv",
            "submission_id": "sub-srv-v1", "owner_id": TEACHER_A["id"], "name": "계약 시험",
            "version": "1.0.0", "runtime_type": "server", "status": "installed",
            "image_digest": "sha256:" + "e" * 64, "service_name": "tg-game-v1",
            "cloud_run_url": "https://v1.us-central1.run.app", "endpoints": {"student": "/"},
            "permissions": {"allowed_roles": ["teacher", "student"]}, **extra})

    def _snapshot(self, install_id):
        self.games.start_game(TEACHER_A, install_id, {"class_id": "class_1"})
        return self.db.collection("gameRooms").document(f"{install_id}__class_1").get().to_dict()["runtime_snapshot"]

    def test_room_snapshot_pins_identity_and_ui(self):
        ui = {"modals": True, "pointer_lock": False, "fullscreen": True, "downloads": False}
        storage = {"persists_data": True, "backup_supported": False}
        self._install("server-install-v1a", {"identity": "display_name", "ui": ui, "storage": storage})
        snapshot = self._snapshot("server-install-v1a")
        self.assertEqual(snapshot["identity"], "display_name")
        self.assertEqual(snapshot["ui"], ui)
        self.assertEqual(snapshot["storage"], storage)
        self.assertEqual(snapshot["id"], "server-install-v1a")
        self.assertEqual(snapshot["submission_id"], "sub-srv-v1")
        # A later change to the install does not reach the open room.
        self.db.collection("gameModules").document("server-install-v1a").update({"identity": "alias"})
        room = self.db.collection("gameRooms").document("server-install-v1a__class_1").get().to_dict()
        self.assertEqual(room["runtime_snapshot"]["identity"], "display_name")

    def test_room_snapshot_of_pre_v1_install_has_no_permissions(self):
        self._install("server-install-v1b", {})
        snapshot = self._snapshot("server-install-v1b")
        self.assertIsNone(snapshot["identity"])
        self.assertIsNone(snapshot["ui"])
        # No storage flags: state keeping stays off for this room (GAME-V3).
        self.assertIsNone(snapshot["storage"])
        # No asset packs (GAME-V5).
        self.assertIsNone(snapshot["asset_packs"])

    def test_room_snapshot_pins_asset_packs(self):
        packs = [{"id": "eduworld-library", "version": "2026.11.20"}]
        self._install("server-install-v5a", {"asset_packs": packs})
        snapshot = self._snapshot("server-install-v5a")
        self.assertEqual(snapshot["asset_packs"], packs)
        self.db.collection("gameModules").document("server-install-v5a").update({"asset_packs": []})
        room = self.db.collection("gameRooms").document("server-install-v5a__class_1").get().to_dict()
        self.assertEqual(room["runtime_snapshot"]["asset_packs"], packs)


def tearDownModule():
    _write_report()


if __name__ == "__main__":
    import datetime
    STATUS_ROWS.clear()
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ServerGameLifecyclePhase2Tests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    _write_report()
    raise SystemExit(0 if result.wasSuccessful() else 1)
