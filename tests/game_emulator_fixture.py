"""Shared Auth/Firestore/Storage emulator fixture for game tests.

Only demo-think-grow emulators are used; all data is synthetic and disposable.
"""
import base64
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

from cloud import game_package
from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings
from cloud.identity import _email_key
try:
    from game_signing import create_package_signature, ed25519_publickey
except ImportError:
    from tests.game_signing import create_package_signature, ed25519_publickey

try:
    from game_service_patch import patch_game_global
except ImportError:
    from tests.game_service_patch import patch_game_global

TEST_KEY_ID = "synthetic-cloud-game-sharing"
TEST_SEED = bytes.fromhex("6c" * 32)
TEST_PUBLIC_KEY = ed25519_publickey(TEST_SEED).hex()
TEST_TRUSTED_KEYS = {TEST_KEY_ID: TEST_PUBLIC_KEY}
OTHER_SEED = bytes.fromhex("6d" * 32)

EMULATOR_VARIABLES = ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST", "FIREBASE_STORAGE_EMULATOR_HOST")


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
EMULATOR_REASON = "Game sharing tests require demo Auth+Firestore+Storage emulators with demo-think-grow"


def _package(module_id, version="1.0.0", name=None, body="공유 게임", signature="valid",
             sign_seed=TEST_SEED):
    manifest = {
        "schema_version": "1.0",
        "id": module_id,
        "name": name or f"합성 공유 게임 {module_id}",
        "version": version,
        "author": "합성 교사",
        "category": "합성",
        "description": "합성 공유 테스트용 정적 게임",
        "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
        "endpoints": {"student": "/index.html", "teacher": None},
        "transports": ["http"],
        "permissions": {"scope_required": True, "allowed_roles": ["teacher", "student"]},
        "storage": {"persists_data": False, "backup_supported": False},
    }
    files = {
        "manifest.json": json.dumps(manifest, ensure_ascii=False),
        "index.html": f"<!doctype html><h1>{body}</h1><script src='assets/game.js'></script>",
        "assets/game.js": "window.sharedSynthetic = true;",
    }
    if signature == "valid":
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as raw:
            folder = Path(raw)
            for filename, content in files.items():
                target = folder / filename
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            create_package_signature(folder, sign_seed, TEST_KEY_ID)
            files["package.sig"] = (folder / "package.sig").read_text(encoding="utf-8")
    elif signature is not None:
        files["package.sig"] = signature
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for filename, content in files.items():
            info = zipfile.ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def content_via_grant(call, game_id, actor, subpath="index.html", class_id=None):
    """Fetch uploaded-game content the way the app does: get a grant, then use its path.

    `call` is a test class's call(path, method, payload, cookie) helper. The grant
    must be issued (200); the file request itself carries no cookie, only the
    token in the path. Returns the file request's (status, body, headers).
    """
    payload = {"class_id": class_id} if class_id else {}
    status, grant, _ = call(f"/api/games/{game_id}/content-grant", "POST", payload, cookie=actor["cookie"])
    if status != 200:
        raise AssertionError(f"content-grant failed: {status} {grant!r}")
    marker = f"/api/games/{game_id}/content/g/"
    if not grant["path"].startswith(marker):
        raise AssertionError(f"unexpected grant path {grant['path']!r}")
    token = grant["path"][len(marker):].split("/")[0]
    return call(f"{marker}{token}/{subpath}")


class GameEmulatorFixture:
    """Mixin with emulator setup and helpers. Combine with unittest.TestCase."""

    @classmethod
    def setUpClass(cls):
        cls._trust_patch = mock.patch.object(
            game_package, "TRUSTED_PACKAGE_SIGNING_KEYS", TEST_TRUSTED_KEYS)
        cls._trust_patch.start()
        storage_host = os.environ.get("FIREBASE_STORAGE_EMULATOR_HOST", "127.0.0.1:9199")
        if not os.environ.get("STORAGE_EMULATOR_HOST"):
            os.environ["STORAGE_EMULATOR_HOST"] = (
                f"http://{storage_host}" if not storage_host.startswith("http") else storage_host
            )
        cls.settings = EMULATOR_SETTINGS
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=5)
        cls._trust_patch.stop()

    def setUp(self):
        self.teachers = []
        self.students = []
        self.classes = []
        self.modules = []
        self.shares = []
        self.reports = []
        self.scopes = []
        self.rooms = []
        self.addCleanup(self._cleanup)

    def call(self, path, method="GET", payload=None, cookie=None, origin=None):
        headers = {}
        data = None
        if origin is not False:
            headers["Origin"] = origin or self.settings.public_origin
        if cookie:
            headers["Cookie"] = f"__session={cookie}"
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        parts = urllib.parse.urlsplit(path)
        clean_path = urllib.parse.quote(parts.path)
        if parts.query:
            clean_path += "?" + urllib.parse.quote(parts.query, safe="=&+:%")
        request = urllib.request.Request(self.base + clean_path, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=20) as response:
                body = response.read()
                try:
                    parsed = json.loads(body.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    parsed = body
                return response.status, parsed, response.headers
        except urllib.error.HTTPError as error:
            body = error.read()
            try:
                parsed = json.loads(body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                parsed = body
            return error.code, parsed, error.headers

    @staticmethod
    def _cookie(headers):
        from http.cookies import SimpleCookie
        cookie = SimpleCookie()
        cookie.load(headers.get("Set-Cookie", ""))
        return cookie["__session"].value if "__session" in cookie else ""

    def register_teacher(self, label="share"):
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
        teacher["cookie"] = self._cookie(headers)
        self.assertTrue(teacher["cookie"])
        return teacher

    def create_class(self, teacher, name="합성 공유 학급"):
        status, data, _ = self.call("/api/essay/class", "POST",
                                    {"name": name, "grade": "5", "section": "1"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.classes.append(data["id"])
        return data

    def create_student(self, teacher, class_id, name="합성 학생", number="01"):
        status, data, _ = self.call("/api/essay/student", "POST",
                                    {"class_id": class_id, "name": name, "number": number},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        status, logged, headers = self.call("/api/essay/login", "POST",
                                            {"login": data["login"], "password": data["code"]})
        self.assertEqual(status, 200, logged)
        student = {"id": data["id"], "class_id": class_id, "cookie": self._cookie(headers)}
        self.students.append(student)
        return student

    def install(self, teacher, package_base64):
        return self.call("/api/games/install", "POST", {"package_base64": package_base64},
                         cookie=teacher["cookie"])

    def publish(self, teacher, module_id, rights=True, privacy=True):
        return self.call("/api/games/shares/publish", "POST",
                         {"module_id": module_id, "rights_confirmed": rights,
                          "privacy_reviewed": privacy}, cookie=teacher["cookie"])

    def _bucket(self):
        from google.auth.credentials import AnonymousCredentials
        from google.cloud import storage as gcs
        client = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
        return client.bucket(f"{self.settings.project_id}.appspot.com")

    def _cleanup(self):
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        for share_id in self.shares:
            try:
                admin.db.collection("gameShares").document(share_id).delete()
            except Exception:
                pass
        for report_id in self.reports:
            try:
                admin.db.collection("gameShareReports").document(report_id).delete()
            except Exception:
                pass
        for module_id in self.modules:
            try:
                admin.db.collection("gameModules").document(module_id).delete()
            except Exception:
                pass
            try:
                for backup in admin.db.collection("gameModuleBackups").where("id", "==", module_id).stream():
                    backup.reference.delete()
            except Exception:
                pass
        try:
            bucket = self._bucket()
            for share_id in self.shares:
                for blob in list(bucket.list_blobs(prefix=f"game-shares/{share_id}/")):
                    blob.delete()
            for module_id in self.modules:
                for blob in list(bucket.list_blobs(prefix=f"game-modules/{module_id}/")):
                    blob.delete()
        except Exception:
            pass
        for scope in self.scopes:
            try:
                admin.db.collection("gameScopes").document(scope).delete()
            except Exception:
                pass
        for room in self.rooms:
            try:
                admin.db.collection("gameRooms").document(room).delete()
            except Exception:
                pass
        for student in self.students:
            try:
                admin.db.collection("students").document(student["id"]).delete()
                admin.auth.delete_user(student["id"], app=admin.app)
            except Exception:
                pass
            try:
                admin.db.collection("classMemberships").document(
                    f"{student['class_id']}__{student['id']}").delete()
            except Exception:
                pass
        for teacher in self.teachers:
            try:
                for usage in admin.db.collection("gameUsageDaily").where(
                        "owner_id", "==", teacher["id"]).stream():
                    usage.reference.delete()
                profile = admin.db.collection("teachers").document(teacher["id"]).get()
                uid = (profile.to_dict() or {}).get("uid") if profile.exists else None
                if uid:
                    admin.auth.delete_user(uid, app=admin.app)
                    admin.db.collection("uidMappings").document(uid).delete()
                    admin.db.collection("teacherRecovery").document(uid).delete()
                admin.db.collection("teachers").document(teacher["id"]).delete()
                admin.db.collection("teacherEmails").document(_email_key(teacher["email"])).delete()
                for audit in admin.db.collection("auditLogs").where("actor_id", "==", teacher["id"]).stream():
                    audit.reference.delete()
            except Exception:
                pass
        for class_id in self.classes:
            try:
                admin.db.collection("classes").document(class_id).delete()
            except Exception:
                pass
        try:
            from cloud.rate_limiter import reset_all_rate_limits
            reset_all_rate_limits()
        except Exception:
            pass

    def _share_doc(self, share_id):
        from cloud.identity import IdentityService
        return IdentityService(self.settings).db.collection("gameShares").document(share_id).get()

    def _approved_catalog_package_b64(self, catalog_id="quiz-cards"):
        from cloud.game_package import inspect_package
        from cloud.game_service import (
            APPROVED_CATALOG, PROHIBITED_EXTENSIONS, WINDOWS_DEVICE_NAMES,
        )
        inspected = inspect_package(
            {"catalog_id": catalog_id},
            approved_catalog=APPROVED_CATALOG,
            prohibited_extensions=PROHIBITED_EXTENSIONS,
            windows_device_names=WINDOWS_DEVICE_NAMES,
        )
        return base64.b64encode(inspected["_source_bytes"]).decode("ascii")

    def _install_catalog_fixture(self, teacher, catalog_id, *, package_bytes=False):
        """Enable one catalog entry only within this synthetic install request."""
        from cloud import game_service
        fixture = copy.deepcopy(game_service.APPROVED_CATALOG)
        item = next(row for row in fixture if row["id"] == catalog_id)
        item["can_install"] = True
        item.pop("unavailable_reason", None)
        with patch_game_global("APPROVED_CATALOG", fixture):
            payload = ({"package_base64": self._approved_catalog_package_b64(catalog_id)}
                       if package_bytes else {"catalog_id": catalog_id})
            return self.call("/api/games/install", "POST", payload,
                             cookie=teacher["cookie"])

    def _seed_module_storage(self, module_id, package_bytes, version):
        from cloud.game_service import _module_storage_prefix
        raw = base64.b64decode(package_bytes) if isinstance(package_bytes, str) else bytes(package_bytes)
        package_hash = hashlib.sha256(raw).hexdigest()
        row = {"version": version, "package_hash": package_hash, "storage_layout": "versioned"}
        prefix = _module_storage_prefix(module_id, row)
        bucket = self._bucket()
        bucket.blob(prefix + "__package.zip").upload_from_string(raw, content_type="application/zip")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                bucket.blob(prefix + info.filename.replace("\\", "/").lstrip("/")).upload_from_string(
                    archive.read(info), content_type="application/octet-stream")
        return package_hash, prefix

    @staticmethod
    def _strip_signature(package_b64):
        raw = base64.b64decode(package_b64)
        output = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(output, "w") as target:
            for info in source.infolist():
                if info.filename.replace("\\", "/").rstrip("/") == "package.sig":
                    continue
                target.writestr(info, source.read(info))
        return base64.b64encode(output.getvalue()).decode("ascii")

    def content_via_grant(self, game_id, actor, subpath="index.html", class_id=None):
        return content_via_grant(self.call, game_id, actor, subpath, class_id)
