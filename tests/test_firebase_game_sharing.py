"""Synthetic emulator tests for teacher-to-teacher static game sharing.

Only demo-think-grow Auth/Firestore/Storage emulators are used. Every account,
class, module, snapshot, signature fixture, and ZIP is synthetic and disposable.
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
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

from cloud import game_package
from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings
from cloud.game_package import inspect_package_signature
from cloud.identity import _email_key
from 서버.game_crypto import create_package_signature, ed25519_publickey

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


class GamePackageSignatureTests(unittest.TestCase):
    def test_cloud_signature_check_matches_legacy_ed25519_digest(self):
        from cloud import game_package
        from 서버 import game_crypto
        from 서버.game_crypto import create_package_signature, ed25519_publickey
        self.assertEqual(game_package.PROJECT_SIGNING_KEY_ID, game_crypto.PROJECT_SIGNING_KEY_ID)
        self.assertEqual(game_package.PROJECT_SIGNING_PUBLIC_KEY_HEX,
                         game_crypto.PROJECT_SIGNING_PUBLIC_KEY_HEX)
        seed = bytes.fromhex("5a" * 32)
        key_id = "synthetic-test-authority"
        trusted = {key_id: ed25519_publickey(seed).hex()}
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as raw:
            folder = Path(raw)
            (folder / "manifest.json").write_text(json.dumps({"id": "signed", "version": "1.0.0"}),
                                                  encoding="utf-8")
            (folder / "index.html").write_text("<h1>signed</h1>", encoding="utf-8")
            create_package_signature(folder, seed, key_id)
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                for name in ("manifest.json", "index.html", "package.sig"):
                    archive.write(folder / name, arcname=name)
            self.assertEqual(inspect_package_signature(buffer.getvalue(), trusted_keys=trusted)["status"],
                             "verified")
            (folder / "index.html").write_text("<h1>tampered</h1>", encoding="utf-8")
            tampered = io.BytesIO()
            with zipfile.ZipFile(tampered, "w") as archive:
                for name in ("manifest.json", "index.html", "package.sig"):
                    archive.write(folder / name, arcname=name)
            self.assertEqual(inspect_package_signature(tampered.getvalue(), trusted_keys=trusted)["status"],
                             "invalid")
        self.assertEqual(inspect_package_signature(b"not-a-zip")["status"], "invalid")


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class GameSharingEmulatorTests(unittest.TestCase):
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
        with mock.patch.object(game_service, "APPROVED_CATALOG", fixture):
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

    def test_teacher_only_list_detail_publish_and_minimal_metadata(self):
        t1 = self.register_teacher("owner")
        t2 = self.register_teacher("receiver")
        class1 = self.create_class(t1)
        student = self.create_student(t1, class1["id"])
        source_module_id = f"share-meta-{uuid.uuid4().hex[:10]}"
        self.modules.append(source_module_id)
        status, installed, _ = self.install(t1, _package(source_module_id, body="메타데이터 공유"))
        self.assertEqual(status, 200, installed)
        self.assertEqual(installed["source_module_id"], source_module_id)
        install_id = installed["module_id"]
        self.modules.append(install_id)
        self.assertRegex(install_id, r"^install-[0-9a-f]{32}$")

        status, missing, _ = self.call("/api/games/shares")
        self.assertEqual(status, 403, missing)
        status, denied, _ = self.call("/api/games/shares", cookie=student["cookie"])
        self.assertEqual(status, 403, denied)

        status, unpublished, _ = self.publish(t1, install_id, rights=False, privacy=True)
        self.assertEqual(status, 400, unpublished)
        self.assertEqual(unpublished.get("code"), "SHARE_REVIEW_REQUIRED")
        status, wrong_owner, _ = self.publish(t2, install_id)
        self.assertEqual(status, 403, wrong_owner)
        self.assertEqual(wrong_owner.get("code"), "MODULE_OWNER_REQUIRED")

        status, published, _ = self.publish(t1, install_id)
        self.assertEqual(status, 200, published)
        share_id = published["id"]
        self.shares.append(share_id)
        self.assertEqual(len(share_id), 32)
        status, again, _ = self.publish(t1, install_id)
        self.assertEqual(status, 200, again)
        self.assertTrue(again["already_published"])

        status, listing, _ = self.call("/api/games/shares", cookie=t2["cookie"])
        self.assertEqual(status, 200, listing)
        item = next(row for row in listing["shares"] if row["id"] == share_id)
        self.assertEqual(item["title"], f"합성 공유 게임 {source_module_id}")
        self.assertFalse(item["is_owner"])
        self.assertNotIn("owner_id", json.dumps(listing))
        self.assertNotIn(t1["email"], json.dumps(listing))
        self.assertNotIn(t1["id"], json.dumps(listing))
        self.assertNotIn("storage_prefix", json.dumps(listing))
        self.assertEqual(item["signature_status"], "verified")
        self.assertEqual(item["source_type"], "trusted_signature")

        status, detail, _ = self.call(f"/api/games/shares/{share_id}", cookie=t2["cookie"])
        self.assertEqual(status, 200, detail)
        self.assertEqual(detail["package"]["manifest"]["version"], "1.0.0")
        self.assertTrue(detail["package"]["verification"]["zip_inspection"] == "passed")
        self.assertEqual(detail["package"]["verification"]["source"], "trusted_signature")
        self.assertIn("메타데이터 공유", detail["package"]["entry_preview"])
        self.assertNotIn(t1["id"], json.dumps(detail))
        self.assertNotIn("game-shares/", json.dumps(detail))

        status, mine, _ = self.call("/api/games/shares/mine", cookie=t1["cookie"])
        self.assertEqual(status, 200, mine)
        self.assertTrue(any(row["id"] == share_id and row["status"] == "published" for row in mine["shares"]))
        status, others, _ = self.call("/api/games/shares/mine", cookie=t2["cookie"])
        self.assertEqual(status, 200, others)
        self.assertFalse(any(row["id"] == share_id for row in others["shares"]))

        status, denied_withdraw, _ = self.call("/api/games/shares/withdraw", "POST",
                                               {"id": share_id}, cookie=t2["cookie"])
        self.assertEqual(status, 404, denied_withdraw)
        self.assertEqual(denied_withdraw.get("code"), "SHARED_GAME_NOT_FOUND")
        status, no_review, _ = self.call(f"/api/games/shares/{share_id}/install", "POST", {},
                                         cookie=t2["cookie"])
        self.assertEqual(status, 400, no_review)
        self.assertEqual(no_review.get("code"), "SHARED_GAME_REVIEW_REQUIRED")
        status, denied_install, _ = self.call(f"/api/games/shares/{share_id}/install", "POST", {"reviewed": True},
                                              cookie=student["cookie"])
        self.assertEqual(status, 403, denied_install)

    def test_same_source_id_install_and_share_isolation(self):
        t1 = self.register_teacher("publisher-a")
        t2 = self.register_teacher("publisher-b")
        t3 = self.register_teacher("receiver-c")
        class1 = self.create_class(t1)
        class3 = self.create_class(t3)
        source_module_id = f"same-{uuid.uuid4().hex[:10]}"
        self.modules.append(source_module_id)

        status, installed1, _ = self.install(
            t1, _package(source_module_id, body="첫 번째 교사 원본"))
        self.assertEqual(status, 200, installed1)
        status, installed2, _ = self.install(
            t2, _package(source_module_id, body="두 번째 교사 원본"))
        self.assertEqual(status, 200, installed2)
        install1, install2 = installed1["module_id"], installed2["module_id"]
        self.modules.extend([install1, install2])
        self.assertNotEqual(install1, install2)
        self.assertEqual(installed1["source_module_id"], source_module_id)
        self.assertEqual(installed2["source_module_id"], source_module_id)

        from cloud.identity import IdentityService
        admin = IdentityService(self.settings).db
        first_doc = admin.collection("gameModules").document(install1).get().to_dict()
        second_doc = admin.collection("gameModules").document(install2).get().to_dict()
        self.assertEqual(first_doc["owner_id"], t1["id"])
        self.assertEqual(second_doc["owner_id"], t2["id"])
        self.assertEqual(first_doc["source_module_id"], source_module_id)
        self.assertEqual(second_doc["source_module_id"], source_module_id)

        # The same teacher's repeat request is idempotent and leaves the row alone.
        status, repeated, _ = self.install(t1, _package(source_module_id, body="첫 번째 교사 원본"))
        self.assertEqual(status, 200, repeated)
        self.assertTrue(repeated["already_installed"])
        self.assertEqual(repeated["module_id"], install1)
        self.assertEqual(admin.collection("gameModules").document(install1).get().to_dict(), first_doc)

        status, first, _ = self.publish(t1, install1)
        self.assertEqual(status, 200, first)
        status, second, _ = self.publish(t2, install2)
        self.assertEqual(status, 200, second)
        share1, share2 = first["id"], second["id"]
        self.shares.extend([share1, share2])
        self.assertNotEqual(share1, share2)
        self.assertEqual(self._share_doc(share1).to_dict()["source_module_id"], source_module_id)
        self.assertEqual(self._share_doc(share2).to_dict()["source_module_id"], source_module_id)
        self.assertEqual(self._share_doc(share1).to_dict()["owner_id"], t1["id"])
        self.assertEqual(self._share_doc(share2).to_dict()["owner_id"], t2["id"])

        status, copy1, _ = self.call(f"/api/games/shares/{share1}/install", "POST",
                                     {"reviewed": True}, cookie=t3["cookie"])
        self.assertEqual(status, 200, copy1)
        local3a = copy1["module_id"]
        self.modules.append(local3a)
        status, copy2, _ = self.call(f"/api/games/shares/{share2}/install", "POST",
                                     {"reviewed": True}, cookie=t3["cookie"])
        self.assertEqual(status, 200, copy2)
        local3b = copy2["module_id"]
        self.modules.append(local3b)
        self.assertNotEqual(local3a, local3b)
        self.assertTrue(local3a.startswith("share-"))
        self.assertTrue(local3b.startswith("share-"))

        doc1 = admin.collection("gameModules").document(local3a).get().to_dict()
        doc2 = admin.collection("gameModules").document(local3b).get().to_dict()
        self.assertEqual(doc1["owner_id"], t3["id"])
        self.assertEqual(doc2["owner_id"], t3["id"])
        self.assertEqual(doc1["shared_from"]["source_module_id"], source_module_id)
        self.assertEqual(doc2["shared_from"]["source_module_id"], source_module_id)
        self.assertNotEqual(doc1["package_hash"], doc2["package_hash"])
        self.assertNotIn(t1["id"], json.dumps(doc1))
        self.assertNotIn(t2["id"], json.dumps(doc1))

        status, status3, _ = self.call("/api/games/status", cookie=t3["cookie"])
        self.assertEqual(status, 200, status3)
        shared_rows = [row for row in status3["games"] if row.get("shared_share_id") in {share1, share2}]
        self.assertEqual(len(shared_rows), 2)
        self.assertTrue(all(row["module_status"] == "installed" for row in shared_rows))
        self.assertTrue(all(row["source_module_id"] == source_module_id for row in shared_rows))

        status, cross_uninstall, _ = self.call(f"/api/games/{local3a}/uninstall", "POST",
                                               {"keep_data": True}, cookie=t1["cookie"])
        self.assertEqual(status, 403, cross_uninstall)
        self.assertEqual(cross_uninstall.get("code"), "MODULE_OWNER_REQUIRED")
        status, cross_rollback, _ = self.call(f"/api/games/{local3a}/rollback", "POST",
                                              {"target_version": "1.0.0"}, cookie=t1["cookie"])
        self.assertEqual(status, 403, cross_rollback)
        self.assertEqual(cross_rollback.get("code"), "MODULE_OWNER_REQUIRED")

        status, content1, headers1 = self.call(f"/api/games/{local3a}/content/index.html",
                                               cookie=t3["cookie"])
        self.assertEqual(status, 200)
        self.assertIn("assets/game.js", content1.decode("utf-8") if isinstance(content1, bytes) else content1)
        self.assertIn("sandbox", headers1.get("Content-Security-Policy", ""))
        self.scopes.append(install1)
        self.rooms.append(f"{install1}__{class1['id']}")
        status, source_room, _ = self.call(f"/api/games/{install1}/start", "POST",
                                           {"class_id": class1["id"]}, cookie=t1["cookie"])
        self.assertEqual(status, 200, source_room)
        self.scopes.append(local3a)
        self.rooms.append(f"{local3a}__{class3['id']}")
        status, room, _ = self.call(f"/api/games/{local3a}/start", "POST",
                                    {"class_id": class3["id"]}, cookie=t3["cookie"])
        self.assertEqual(status, 200, room)
        self.assertEqual(room["status"], "running")

    def test_tampered_source_and_snapshot_are_rejected(self):
        t1 = self.register_teacher("tamper-owner")
        t2 = self.register_teacher("tamper-receiver")
        source_module_id = f"tamper-{uuid.uuid4().hex[:10]}"
        self.modules.append(source_module_id)
        status, installed, _ = self.install(t1, _package(source_module_id, body="변조 전"))
        self.assertEqual(status, 200, installed)
        install_id = installed["module_id"]
        self.modules.append(install_id)

        from cloud.identity import IdentityService
        from cloud.game_service import _module_storage_prefix
        admin = IdentityService(self.settings).db
        source_doc = admin.collection("gameModules").document(install_id).get().to_dict()
        bucket = self._bucket()
        bucket.blob(_module_storage_prefix(install_id, source_doc) + "__package.zip").upload_from_string(
            b"tampered-source", content_type="application/zip")
        status, rejected, _ = self.publish(t1, install_id)
        self.assertEqual(status, 409, rejected)
        self.assertEqual(rejected.get("code"), "SHARED_GAME_SOURCE_TAMPERED")

        # Restore the exact package archive from a fresh install so the publish
        # path can proceed, then tamper only the published snapshot.
        package = _package(source_module_id, body="변조 전")
        status, reinstalled, _ = self.call("/api/games/install", "POST",
                                           {"package_base64": package}, cookie=t1["cookie"])
        self.assertEqual(status, 200, reinstalled)
        self.assertEqual(reinstalled["module_id"], install_id)
        status, published, _ = self.publish(t1, install_id)
        self.assertEqual(status, 200, published)
        share_id = published["id"]
        self.shares.append(share_id)
        share = self._share_doc(share_id).to_dict()
        bucket.blob(share["archive_object"]).upload_from_string(
            b"tampered-snapshot", content_type="application/zip")
        status, blocked, _ = self.call(f"/api/games/shares/{share_id}/install", "POST", {"reviewed": True},
                                       cookie=t2["cookie"])
        self.assertEqual(status, 409, blocked)
        self.assertEqual(blocked.get("code"), "SHARED_GAME_PACKAGE_TAMPERED")

    def test_invalid_or_untrusted_signature_is_blocked_at_install(self):
        t1 = self.register_teacher("signature-owner")
        source_module_id = f"signed-{uuid.uuid4().hex[:10]}"
        bad_signature = json.dumps({
            "key_id": "untrusted-synthetic-authority",
            "public_key": "00" * 32,
            "signature": "00" * 64,
            "package_digest": "00" * 32,
        })
        status, rejected, _ = self.install(
            t1, _package(source_module_id, signature=bad_signature))
        self.assertEqual(status, 400, rejected)
        self.assertEqual(rejected.get("code"), "PACKAGE_SIGNATURE_INVALID")

        status, untrusted, _ = self.install(
            t1, _package(source_module_id, body="다른 키", sign_seed=OTHER_SEED))
        self.assertEqual(status, 400, untrusted)
        self.assertEqual(untrusted.get("code"), "PACKAGE_SIGNATURE_INVALID")
        from cloud.identity import IdentityService
        self.assertEqual(list(IdentityService(self.settings).db.collection("gameModules").where(
            "source_module_id", "==", source_module_id).stream()), [])

    def test_withdrawal_blocks_new_installs_but_preserves_existing_copies(self):
        t1 = self.register_teacher("withdraw-owner")
        t2 = self.register_teacher("withdraw-receiver")
        class2 = self.create_class(t2)
        student2 = self.create_student(t2, class2["id"])
        source_module_id = f"withdraw-{uuid.uuid4().hex[:10]}"
        self.modules.append(source_module_id)
        status, installed, _ = self.install(t1, _package(source_module_id, body="철회 보존 확인"))
        self.assertEqual(status, 200, installed)
        source_install_id = installed["module_id"]
        self.modules.append(source_install_id)
        status, published, _ = self.publish(t1, source_install_id)
        self.assertEqual(status, 200, published)
        share_id = published["id"]
        self.shares.append(share_id)
        status, copied, _ = self.call(f"/api/games/shares/{share_id}/install", "POST", {"reviewed": True},
                                      cookie=t2["cookie"])
        self.assertEqual(status, 200, copied)
        local_id = copied["module_id"]
        self.modules.append(local_id)

        from cloud.identity import IdentityService
        admin = IdentityService(self.settings).db
        source_before = admin.collection("gameModules").document(source_install_id).get().to_dict()
        local_before = admin.collection("gameModules").document(local_id).get().to_dict()
        share_before = self._share_doc(share_id).to_dict()

        status, withdrawn, _ = self.call("/api/games/shares/withdraw", "POST",
                                         {"id": share_id}, cookie=t1["cookie"])
        self.assertEqual(status, 200, withdrawn)
        self.assertEqual(withdrawn["status"], "withdrawn")
        status, again, _ = self.call("/api/games/shares/withdraw", "POST",
                                     {"id": share_id}, cookie=t1["cookie"])
        self.assertEqual(status, 200, again)
        self.assertTrue(again["already_withdrawn"])

        status, listing, _ = self.call("/api/games/shares", cookie=t2["cookie"])
        self.assertEqual(status, 200, listing)
        self.assertFalse(any(row["id"] == share_id for row in listing["shares"]))
        status, detail, _ = self.call(f"/api/games/shares/{share_id}", cookie=t2["cookie"])
        self.assertEqual(status, 404, detail)
        status, blocked, _ = self.call(f"/api/games/shares/{share_id}/install", "POST", {"reviewed": True},
                                       cookie=t2["cookie"])
        self.assertEqual(status, 409, blocked)
        self.assertEqual(blocked.get("code"), "SHARED_GAME_WITHDRAWN")

        self.assertEqual(admin.collection("gameModules").document(source_install_id).get().to_dict(), source_before)
        self.assertEqual(admin.collection("gameModules").document(local_id).get().to_dict(), local_before)
        share_after = self._share_doc(share_id).to_dict()
        self.assertEqual(share_after["status"], "withdrawn")
        self.assertEqual(share_after["package_hash"], share_before["package_hash"])
        bucket = self._bucket()
        self.assertTrue(bucket.blob(share_after["archive_object"]).exists())

        status, status2, _ = self.call("/api/games/status", cookie=t2["cookie"])
        self.assertEqual(status, 200, status2)
        row = next(row for row in status2["games"] if row["id"] == local_id)
        self.assertEqual(row["module_status"], "installed")
        self.assertEqual(row["shared_share_id"], share_id)
        status, content, _ = self.call(f"/api/games/{local_id}/content/index.html",
                                       cookie=student2["cookie"])
        self.assertEqual(status, 200)
        self.assertIn("assets/game.js", content.decode("utf-8") if isinstance(content, bytes) else content)
        self.scopes.append(local_id)
        self.rooms.append(f"{local_id}__{class2['id']}")
        status, room, _ = self.call(f"/api/games/{local_id}/start", "POST",
                                    {"class_id": class2["id"]}, cookie=t2["cookie"])
        self.assertEqual(status, 200, room)
        status, joined, _ = self.call(f"/api/games/{local_id}/join", "POST",
                                      {"class_id": class2["id"], "room_code": room["room_code"]},
                                      cookie=student2["cookie"])
        self.assertEqual(status, 200, joined)

        # The same immutable snapshot can be made available again after review.
        status, republished, _ = self.publish(t1, source_install_id)
        self.assertEqual(status, 200, republished)
        self.assertEqual(republished["id"], share_id)
        status, visible, _ = self.call("/api/games/shares", cookie=t2["cookie"])
        self.assertEqual(status, 200, visible)
        self.assertTrue(any(row["id"] == share_id for row in visible["shares"]))

    def test_install_is_idempotent_and_does_not_touch_existing_modules(self):
        t1 = self.register_teacher("idempotent-owner")
        t2 = self.register_teacher("idempotent-receiver")
        source_module_id = f"idem-{uuid.uuid4().hex[:10]}"
        self.modules.append(source_module_id)
        status, installed, _ = self.install(t1, _package(source_module_id, body="멱등 설치"))
        self.assertEqual(status, 200, installed)
        source_install_id = installed["module_id"]
        self.modules.append(source_install_id)
        status, published, _ = self.publish(t1, source_install_id)
        self.assertEqual(status, 200, published)
        share_id = published["id"]
        self.shares.append(share_id)
        status, first, _ = self.call(f"/api/games/shares/{share_id}/install", "POST", {"reviewed": True},
                                     cookie=t2["cookie"])
        self.assertEqual(status, 200, first)
        local_id = first["module_id"]
        self.modules.append(local_id)
        from cloud.identity import IdentityService
        before = IdentityService(self.settings).db.collection("gameModules").document(local_id).get().to_dict()
        status, second, _ = self.call(f"/api/games/shares/{share_id}/install", "POST", {"reviewed": True},
                                      cookie=t2["cookie"])
        self.assertEqual(status, 200, second)
        self.assertTrue(second["already_installed"])
        self.assertEqual(second["module_id"], local_id)
        after = IdentityService(self.settings).db.collection("gameModules").document(local_id).get().to_dict()
        self.assertEqual(before, after)

    def test_new_version_updates_only_recipient_copy_and_keeps_rollback(self):
        t1 = self.register_teacher("version-owner")
        t2 = self.register_teacher("version-receiver")
        source_module_id = f"version-{uuid.uuid4().hex[:10]}"
        self.modules.append(source_module_id)
        status, installed, _ = self.install(t1, _package(source_module_id, version="1.0.0", body="첫 버전"))
        self.assertEqual(status, 200, installed)
        source_install_id = installed["module_id"]
        self.modules.append(source_install_id)
        status, first, _ = self.publish(t1, source_install_id)
        self.assertEqual(status, 200, first)
        share1 = first["id"]
        self.shares.append(share1)
        status, copied, _ = self.call(f"/api/games/shares/{share1}/install", "POST", {"reviewed": True},
                                      cookie=t2["cookie"])
        self.assertEqual(status, 200, copied)
        local_id = copied["module_id"]
        self.modules.append(local_id)

        status, upgraded, _ = self.install(t1, _package(source_module_id, version="2.0.0", body="두 번째 버전"))
        self.assertEqual(status, 200, upgraded)
        self.assertEqual(upgraded["module_id"], source_install_id)
        status, second, _ = self.publish(t1, source_install_id)
        self.assertEqual(status, 200, second)
        share2 = second["id"]
        self.shares.append(share2)
        self.assertNotEqual(share1, share2)
        status, updated, _ = self.call(f"/api/games/shares/{share2}/install", "POST", {"reviewed": True},
                                       cookie=t2["cookie"])
        self.assertEqual(status, 200, updated)
        self.assertEqual(updated["module_id"], local_id)

        from cloud.identity import IdentityService
        admin = IdentityService(self.settings).db
        local_doc = admin.collection("gameModules").document(local_id).get().to_dict()
        self.assertEqual(local_doc["version"], "2.0.0")
        self.assertEqual(local_doc["previous_version"], "1.0.0")
        self.assertEqual(local_doc["shared_from"]["source_module_id"], source_module_id)
        own_backup = admin.collection("gameModuleBackups").document(
            f"{source_install_id}__1.0.0").get().to_dict()
        shared_backup = admin.collection("gameModuleBackups").document(
            f"{local_id}__1.0.0").get().to_dict()
        self.assertEqual(own_backup["owner_id"], t1["id"])
        self.assertEqual(shared_backup["owner_id"], t2["id"])
        self.assertEqual(own_backup["install_id"], source_install_id)
        self.assertEqual(shared_backup["install_id"], local_id)
        self.assertEqual(own_backup["source_module_id"], source_module_id)
        self.assertNotEqual(own_backup["package_hash"], local_doc["package_hash"])
        self.assertEqual(shared_backup["package_hash"], own_backup["package_hash"])

        status, status2, _ = self.call("/api/games/status", cookie=t2["cookie"])
        self.assertEqual(status, 200, status2)
        row = next(row for row in status2["games"] if row["id"] == local_id)
        self.assertEqual(row["version"], "2.0.0")
        self.assertEqual(row["previous_version"], "1.0.0")
        self.assertTrue(row["has_rollback"])

        status, rolled, _ = self.call(f"/api/games/{local_id}/rollback", "POST",
                                      {"target_version": "1.0.0"}, cookie=t2["cookie"])
        self.assertEqual(status, 200, rolled)
        self.assertEqual(rolled["restored_version"], "1.0.0")
        restored = admin.collection("gameModules").document(local_id).get().to_dict()
        self.assertEqual(restored["version"], "1.0.0")
        self.assertEqual(restored["owner_id"], t2["id"])
        status, content, _ = self.call(f"/api/games/{local_id}/content/index.html",
                                       cookie=t2["cookie"])
        self.assertEqual(status, 200)
        self.assertIn("첫 버전", content.decode("utf-8") if isinstance(content, bytes) else content)
        self.assertEqual(admin.collection("gameModules").document(source_install_id).get().to_dict()["version"],
                         "2.0.0")

    def test_catalog_install_is_per_teacher_idempotent_and_isolated(self):
        t1 = self.register_teacher("catalog-a")
        t2 = self.register_teacher("catalog-b")
        class1 = self.create_class(t1)
        class2 = self.create_class(t2)
        student2 = self.create_student(t2, class2["id"], "카탈로그 학생", "02")
        source_module_id = "quiz-cards"

        status, blocked, _ = self.call("/api/games/install", "POST",
                                       {"catalog_id": source_module_id}, cookie=t1["cookie"])
        self.assertEqual(status, 403, blocked)
        self.assertEqual(blocked.get("code"), "CATALOG_GAME_UNAVAILABLE")

        # The isolation/install lifecycle remains covered with a test-only
        # installable catalog fixture; the shipped placeholder stays blocked.
        status, installed1, _ = self._install_catalog_fixture(t1, source_module_id)
        self.assertEqual(status, 200, installed1)
        status, installed2, _ = self._install_catalog_fixture(t2, source_module_id)
        self.assertEqual(status, 200, installed2)
        install1, install2 = installed1["module_id"], installed2["module_id"]
        self.modules.extend([install1, install2])
        self.assertNotEqual(install1, install2)
        self.assertEqual(installed1["source_module_id"], source_module_id)
        self.assertEqual(installed2["source_module_id"], source_module_id)
        self.assertEqual(installed1["source_type"], "approved_catalog")
        self.assertEqual(installed1["signature_status"], "not_present")

        status, repeated, _ = self._install_catalog_fixture(t1, source_module_id)
        self.assertEqual(status, 200, repeated)
        self.assertTrue(repeated["already_installed"])
        self.assertEqual(repeated["module_id"], install1)

        from cloud.identity import IdentityService
        admin = IdentityService(self.settings).db
        self.assertEqual(len(list(admin.collection("gameModules").where(
            "owner_id", "==", t1["id"]).stream())), 1)

        # Both teachers can open the same catalog game in different classes.
        self.scopes.extend([install1, install2])
        self.rooms.extend([f"{install1}__{class1['id']}", f"{install2}__{class2['id']}"])
        status, room1, _ = self.call(f"/api/games/{install1}/start", "POST",
                                     {"class_id": class1["id"]}, cookie=t1["cookie"])
        self.assertEqual(status, 200, room1)
        status, room2, _ = self.call(f"/api/games/{install2}/start", "POST",
                                     {"class_id": class2["id"]}, cookie=t2["cookie"])
        self.assertEqual(status, 200, room2)
        self.assertEqual(len(room1["room_code"]), 4)
        self.assertEqual(len(room2["room_code"]), 4)
        status, joined, _ = self.call(f"/api/games/{install2}/join", "POST",
                                      {"class_id": class2["id"], "room_code": room2["room_code"]},
                                      cookie=student2["cookie"])
        self.assertEqual(status, 200, joined)

        second_before = admin.collection("gameModules").document(install2).get().to_dict()
        # A running installation must keep its version until its own room is
        # explicitly stopped; teacher B's independent room is unaffected.
        version_two = _package(source_module_id, version="2.0.0", body="교사 A 갱신")
        code, denied, _ = self.call("/api/games/install", "POST",
            {"package_base64": version_two}, cookie=t1["cookie"])
        self.assertEqual(code, 409, denied)
        self.assertEqual(denied.get("code"), "MODULE_IN_USE")
        self.assertEqual(admin.collection("gameModules").document(install1).get().to_dict()["version"], "1.0.0")
        self.assertEqual(self.call(f"/api/games/{install1}/stop", "POST",
                                  {"class_id": class1["id"]}, cookie=t1["cookie"])[0], 200)
        status, upgraded, _ = self.call("/api/games/install", "POST",
                                        {"package_base64": _package(
                                            source_module_id, version="2.0.0", body="교사 A 갱신")},
                                        cookie=t1["cookie"])
        self.assertEqual(status, 200, upgraded)
        self.assertEqual(upgraded["module_id"], install1)
        self.assertEqual(upgraded["version"], "2.0.0")
        self.assertEqual(admin.collection("gameModules").document(install2).get().to_dict(),
                         second_before)
        self.assertEqual(admin.collection("gameRooms").document(f"{install2}__{class2['id']}").get().to_dict()["status"], "running")
        self.assertEqual(self.call(f"/api/games/{install1}/start", "POST",
                                  {"class_id": class1["id"]}, cookie=t1["cookie"])[0], 200)
        code, denied, _ = self.call(f"/api/games/{install1}/rollback", "POST",
            {"target_version": "1.0.0"}, cookie=t1["cookie"])
        self.assertEqual(code, 409, denied)
        self.assertEqual(denied.get("code"), "MODULE_IN_USE")
        self.assertEqual(self.call(f"/api/games/{install1}/stop", "POST",
                                  {"class_id": class1["id"]}, cookie=t1["cookie"])[0], 200)
        backup1 = admin.collection("gameModuleBackups").document(f"{install1}__1.0.0").get()
        self.assertTrue(backup1.exists)
        self.assertFalse(admin.collection("gameModuleBackups").document(
            f"{install2}__1.0.0").get().exists)

        status, rolled, _ = self.call(f"/api/games/{install1}/rollback", "POST",
                                      {"target_version": "1.0.0"}, cookie=t1["cookie"])
        self.assertEqual(status, 200, rolled)
        self.assertEqual(admin.collection("gameModules").document(install1).get().to_dict()["version"],
                         "1.0.0")
        self.assertEqual(admin.collection("gameModules").document(install2).get().to_dict(),
                         second_before)
        status, state2, _ = self.call(f"/api/games/{install2}/state?class_id={class2['id']}",
                                      cookie=t2["cookie"])
        self.assertEqual(status, 200, state2)
        self.assertEqual(state2["status"], "running")

        status, removed, _ = self.call(f"/api/games/{install1}/uninstall", "POST",
                                       {"keep_data": True}, cookie=t1["cookie"])
        self.assertEqual(status, 200, removed)
        status, status2, _ = self.call("/api/games/status", cookie=t2["cookie"])
        self.assertEqual(status, 200, status2)
        row2 = next(row for row in status2["games"] if row["id"] == install2)
        self.assertEqual(row2["module_status"], "installed")
        status, content2, _ = self.call(f"/api/games/{install2}/content/index.html",
                                        cookie=t2["cookie"])
        self.assertEqual(status, 200)
        status, state2_after, _ = self.call(f"/api/games/{install2}/state?class_id={class2['id']}",
                                            cookie=t2["cookie"])
        self.assertEqual(status, 200, state2_after)
        self.assertEqual(state2_after["status"], "running")

    def test_package_source_policy_allows_approved_or_trusted_only(self):
        t1 = self.register_teacher("source-policy")

        status, blocked, _ = self.call("/api/games/install", "POST",
                                       {"catalog_id": "quiz-cards"}, cookie=t1["cookie"])
        self.assertEqual(status, 403, blocked)
        self.assertEqual(blocked.get("code"), "CATALOG_GAME_UNAVAILABLE")

        status, approved, _ = self._install_catalog_fixture(t1, "quiz-cards")
        self.assertEqual(status, 200, approved)
        self.modules.append(approved["module_id"])
        self.assertEqual(approved["source_type"], "approved_catalog")
        self.assertEqual(approved["signature_status"], "not_present")

        status, approved_bytes, _ = self._install_catalog_fixture(
            t1, "speed-math", package_bytes=True)
        self.assertEqual(status, 200, approved_bytes)
        self.modules.append(approved_bytes["module_id"])
        self.assertEqual(approved_bytes["source_module_id"], "speed-math")
        self.assertEqual(approved_bytes["source_type"], "approved_catalog")
        self.assertEqual(approved_bytes["signature_status"], "not_present")

        trusted_source = f"trusted-{uuid.uuid4().hex[:10]}"
        status, trusted, _ = self.install(t1, _package(trusted_source))
        self.assertEqual(status, 200, trusted)
        self.modules.append(trusted["module_id"])
        self.assertEqual(trusted["source_type"], "trusted_signature")
        self.assertEqual(trusted["signature_status"], "verified")

        unsigned_source = f"unsigned-{uuid.uuid4().hex[:10]}"
        status, unsigned, _ = self.install(t1, _package(unsigned_source, signature=None))
        self.assertEqual(status, 403, unsigned)
        self.assertEqual(unsigned.get("code"), "PACKAGE_SOURCE_NOT_APPROVED")

        forged_source = "quiz-cards"
        forged_files = {
            "manifest.json": json.dumps({
                "schema_version": "1.0", "id": forged_source, "name": "위조 카드",
                "version": "1.0.0", "author": "위조", "category": "위조",
                "description": "승인 ID만 흉내 낸 패키지",
                "runtime": {"type": "static", "entry_file": "index.html"},
                "endpoints": {"student": "/index.html"}, "transports": ["http"],
                "permissions": {"scope_required": True, "allowed_roles": ["student"]},
                "storage": {"persists_data": False},
            }),
            "index.html": "<h1>forged approved id</h1>",
        }
        forged = io.BytesIO()
        with zipfile.ZipFile(forged, "w") as archive:
            for filename, content in forged_files.items():
                archive.writestr(filename, content)
        status, forged_res, _ = self.call("/api/games/install", "POST",
                                          {"package_base64": base64.b64encode(forged.getvalue()).decode("ascii")},
                                          cookie=t1["cookie"])
        self.assertEqual(status, 403, forged_res)
        self.assertEqual(forged_res.get("code"), "PACKAGE_SOURCE_NOT_APPROVED")

        status, stripped, _ = self.install(
            t1, self._strip_signature(_package(f"stripped-{uuid.uuid4().hex[:10]}")))
        self.assertEqual(status, 403, stripped)
        self.assertEqual(stripped.get("code"), "PACKAGE_SOURCE_NOT_APPROVED")

        unavailable_source = f"unavailable-{uuid.uuid4().hex[:10]}"
        with mock.patch.object(game_package, "_ed25519_verify", return_value=None):
            status, unavailable, _ = self.install(t1, _package(unavailable_source))
        self.assertEqual(status, 503, unavailable)
        self.assertEqual(unavailable.get("code"), "SIGNATURE_VERIFICATION_UNAVAILABLE")

    def test_legacy_install_reused_and_other_teacher_isolated(self):
        t1 = self.register_teacher("legacy-owner")
        t2 = self.register_teacher("legacy-other")
        source_module_id = f"legacy-{uuid.uuid4().hex[:10]}"
        self.modules.append(source_module_id)
        legacy_package = _package(source_module_id, version="0.9.0", body="기존 설치")
        legacy_hash, _ = self._seed_module_storage(source_module_id, legacy_package, "0.9.0")
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings).db
        admin.collection("gameModules").document(source_module_id).set({
            "id": source_module_id,
            "owner_id": t1["id"],
            "name": "기존 설치 게임",
            "version": "0.9.0",
            "runtime_type": "static",
            "entry_file": "index.html",
            "status": "installed",
            "package_hash": legacy_hash,
            "storage_layout": "versioned",
            "is_builtin": False,
        })

        status, upgraded, _ = self.install(
            t1, _package(source_module_id, version="1.0.0", body="레거시 갱신"))
        self.assertEqual(status, 200, upgraded)
        self.assertEqual(upgraded["module_id"], source_module_id)
        legacy_doc = admin.collection("gameModules").document(source_module_id).get().to_dict()
        self.assertEqual(legacy_doc["version"], "1.0.0")
        self.assertEqual(legacy_doc["source_module_id"], source_module_id)
        self.assertEqual(legacy_doc["install_id"], source_module_id)
        legacy_backup = admin.collection("gameModuleBackups").document(
            f"{source_module_id}__0.9.0").get()
        self.assertTrue(legacy_backup.exists)

        status, isolated, _ = self.install(
            t2, _package(source_module_id, version="1.0.0", body="레거시 갱신"))
        self.assertEqual(status, 200, isolated)
        self.assertNotEqual(isolated["module_id"], source_module_id)
        self.assertTrue(isolated["module_id"].startswith("install-"))
        self.modules.append(isolated["module_id"])
        self.assertEqual(admin.collection("gameModules").document(source_module_id).get().to_dict(),
                         legacy_doc)
        self.assertEqual(admin.collection("gameModules").document(
            isolated["module_id"]).get().to_dict()["owner_id"], t2["id"])

    def test_unapproved_existing_module_and_share_are_revalidated(self):
        t1 = self.register_teacher("legacy-bad-owner")
        t2 = self.register_teacher("legacy-bad-receiver")
        module_source = f"legacy-bad-{uuid.uuid4().hex[:10]}"
        self.modules.append(module_source)
        bad_package = _package(module_source, signature=None)
        bad_hash, _ = self._seed_module_storage(module_source, bad_package, "1.0.0")
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings).db
        admin.collection("gameModules").document(module_source).set({
            "id": module_source, "owner_id": t1["id"], "name": "미승인 기존 모듈",
            "version": "1.0.0", "runtime_type": "static", "entry_file": "index.html",
            "status": "installed", "package_hash": bad_hash, "storage_layout": "versioned",
            "is_builtin": False,
        })
        status, rejected, _ = self.publish(t1, module_source)
        self.assertEqual(status, 403, rejected)
        self.assertEqual(rejected.get("code"), "PACKAGE_SOURCE_NOT_APPROVED")

        share_source = f"share-bad-{uuid.uuid4().hex[:10]}"
        share_package = _package(share_source, signature=None)
        from cloud.game_package import package_content_hash
        raw = base64.b64decode(share_package)
        share_hash = hashlib.sha256(raw).hexdigest()
        share_id = uuid.uuid4().hex
        prefix = f"game-shares/{share_id}/{share_hash}/"
        bucket = self._bucket()
        bucket.blob(prefix + "package.zip").upload_from_string(raw, content_type="application/zip")
        admin.collection("gameShares").document(share_id).set({
            "id": share_id, "owner_id": t1["id"], "source_module_id": share_source,
            "status": "published", "title": "미승인 공유", "description": "",
            "category": "합성", "version": "1.0.0", "runtime_type": "static",
            "entry_file": "index.html", "package_hash": share_hash,
            "package_bytes": len(raw), "unpacked_bytes": 1024, "file_count": 3,
            "files": [], "manifest": {}, "verification": {},
            "content_hash": package_content_hash(raw), "signature_status": "not_present",
            "storage_layout": "share-archive-v1", "storage_prefix": prefix,
            "archive_object": prefix + "package.zip", "published_at": "2026-10-20T00:00:00+00:00",
            "updated_at": "2026-10-20T00:00:00+00:00",
        })
        self.shares.append(share_id)
        status, blocked, _ = self.call(f"/api/games/shares/{share_id}/install", "POST",
                                       {"reviewed": True}, cookie=t2["cookie"])
        self.assertEqual(status, 403, blocked)
        self.assertEqual(blocked.get("code"), "PACKAGE_SOURCE_NOT_APPROVED")
        self.assertTrue(admin.collection("gameShares").document(share_id).get().exists)

    def test_share_routes_enforce_origin_and_teacher_role(self):
        t1 = self.register_teacher("route-owner")
        source_module_id = f"route-{uuid.uuid4().hex[:10]}"
        self.modules.append(source_module_id)
        status, installed, _ = self.install(t1, _package(source_module_id))
        self.assertEqual(status, 200, installed)
        install_id = installed["module_id"]
        self.modules.append(install_id)
        status, blocked, _ = self.call("/api/games/shares/publish", "POST",
                                       {"module_id": install_id, "rights_confirmed": True,
                                        "privacy_reviewed": True},
                                       cookie=t1["cookie"], origin="https://untrusted.invalid")
        self.assertEqual(status, 403, blocked)
        self.assertEqual(blocked.get("code"), "ORIGIN_REJECTED")
        status, unauthenticated, _ = self.call("/api/games/shares/publish", "POST",
                                               {"module_id": install_id, "rights_confirmed": True,
                                                "privacy_reviewed": True})
        self.assertEqual(status, 403, unauthenticated)
        status, invalid, _ = self.call("/api/games/shares/not-a-share", cookie=t1["cookie"])
        self.assertEqual(status, 404, invalid)
        self.assertEqual(invalid.get("code"), "SHARED_GAME_NOT_FOUND")

    def test_concurrent_distinct_installs_cannot_exceed_one_teacher_storage_quota(self):
        from concurrent.futures import ThreadPoolExecutor
        from cloud.game_service import GameService, GAME_STORAGE_QUOTA_ENV, _install_id
        from cloud.identity import IdentityService
        teacher = self.register_teacher("parallel-quota")
        sources = ["parallel-a-" + uuid.uuid4().hex[:8], "parallel-b-" + uuid.uuid4().hex[:8]]
        packages = [_package(source) for source in sources]
        for source in sources:
            self.modules.extend([source, _install_id(teacher["id"], source)])
        limit = max(len(base64.b64decode(package)) for package in packages) + 8
        barrier = threading.Barrier(2)
        original = GameService._enforce_game_storage_quota
        def simultaneous_preflight(service, *args):
            result = original(service, *args)
            barrier.wait(timeout=10)  # Prove both requests passed the old preflight.
            return result
        with mock.patch.dict(os.environ, {GAME_STORAGE_QUOTA_ENV: str(limit)}), \
             mock.patch.object(GameService, "_enforce_game_storage_quota", new=simultaneous_preflight), \
             ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda package: self.install(teacher, package), packages))
        self.assertEqual(sorted(row[0] for row in results), [200, 413], results)
        failure = next(row[1] for row in results if row[0] != 200)
        self.assertEqual(failure["code"], "GAME_STORAGE_QUOTA_EXCEEDED")
        db = IdentityService(self.settings).db
        installed = list(db.collection("gameModules").where("owner_id", "==", teacher["id"]).stream())
        self.assertEqual(len(installed), 1)
        self.assertLessEqual(sum(s.to_dict()["package_bytes"] for s in installed), limit)

    def test_game_storage_and_daily_download_quotas_are_enforced_and_visible(self):
        from cloud.game_service import (
            GAME_DAILY_DOWNLOAD_QUOTA_ENV, GAME_STORAGE_QUOTA_ENV,
        )

        teacher = self.register_teacher("quota")
        storage_module = f"quota-storage-{uuid.uuid4().hex[:10]}"
        self.modules.append(storage_module)
        with mock.patch.dict(os.environ, {GAME_STORAGE_QUOTA_ENV: "1"}):
            status, blocked, _ = self.install(teacher, _package(storage_module))
        self.assertEqual(status, 413, blocked)
        self.assertEqual(blocked.get("code"), "GAME_STORAGE_QUOTA_EXCEEDED")

        download_module = f"quota-download-{uuid.uuid4().hex[:10]}"
        self.modules.append(download_module)
        status, installed, _ = self.install(teacher, _package(download_module, body="quota content"))
        self.assertEqual(status, 200, installed)
        install_id = installed["module_id"]
        self.modules.append(install_id)
        content_path = f"/api/games/{install_id}/content/index.html"

        with mock.patch.dict(os.environ, {GAME_DAILY_DOWNLOAD_QUOTA_ENV: "1"}):
            status, blocked, _ = self.call(content_path, cookie=teacher["cookie"])
        self.assertEqual(status, 429, blocked)
        self.assertEqual(blocked.get("code"), "GAME_DAILY_DOWNLOAD_QUOTA_EXCEEDED")

        with mock.patch.dict(os.environ, {GAME_DAILY_DOWNLOAD_QUOTA_ENV: "100000"}):
            status, body, _ = self.call(content_path, cookie=teacher["cookie"])
        self.assertEqual(status, 200)
        self.assertIn("quota content", body.decode("utf-8"))
        downloaded = len(body)

        with mock.patch.dict(os.environ, {GAME_DAILY_DOWNLOAD_QUOTA_ENV: str(downloaded)}):
            status, blocked_again, _ = self.call(content_path, cookie=teacher["cookie"])
            self.assertEqual(status, 429, blocked_again)
            self.assertEqual(blocked_again.get("code"), "GAME_DAILY_DOWNLOAD_QUOTA_EXCEEDED")
            status, usage, _ = self.call("/api/games/usage", cookie=teacher["cookie"])
        self.assertEqual(status, 200, usage)
        self.assertEqual(usage["daily_download_bytes"], downloaded)
        self.assertEqual(usage["daily_download_limit_bytes"], downloaded)
        self.assertGreaterEqual(
            usage["storage_bytes"],
            len(base64.b64decode(_package(download_module, body="quota content"))))

    def test_game_share_report_is_teacher_only_idempotent_and_reviewable(self):
        from cloud.game_service import GAME_PACKAGE_REVIEWER_ENV, GAME_SHARE_REPORTS
        from cloud.identity import IdentityService

        owner = self.register_teacher("report-owner")
        reporter = self.register_teacher("reporter")
        reviewer = self.register_teacher("report-reviewer")
        module_source = f"report-{uuid.uuid4().hex[:10]}"
        self.modules.append(module_source)
        status, installed, _ = self.install(owner, _package(module_source, body="report target"))
        self.assertEqual(status, 200, installed)
        module_id = installed["module_id"]
        self.modules.append(module_id)
        status, published, _ = self.publish(owner, module_id)
        self.assertEqual(status, 200, published)
        share_id = published["id"]
        self.shares.append(share_id)

        status, own_report, _ = self.call(
            f"/api/games/shares/{share_id}/report", "POST", {"reason": "자기 게시물"},
            cookie=owner["cookie"])
        self.assertEqual(status, 400, own_report)
        self.assertEqual(own_report.get("code"), "CANNOT_REPORT_OWN_GAME")

        status, denied, _ = self.call("/api/games/reports", cookie=reporter["cookie"])
        self.assertEqual(status, 403, denied)
        self.assertEqual(denied.get("code"), "GAME_REVIEWER_REQUIRED")
        status, submitted, _ = self.call(
            f"/api/games/shares/{share_id}/report", "POST",
            {"reason": "합성 신고: 게임 설명과 자료가 맞지 않습니다."}, cookie=reporter["cookie"])
        self.assertEqual(status, 200, submitted)
        report_id = submitted["id"]
        self.reports.append(report_id)
        self.assertEqual(submitted["status"], "open")
        status, duplicate, _ = self.call(
            f"/api/games/shares/{share_id}/report", "POST", {"reason": "중복 신고"},
            cookie=reporter["cookie"])
        self.assertEqual(status, 200, duplicate)
        self.assertTrue(duplicate["already_reported"])
        self.assertEqual(duplicate["id"], report_id)

        admin = IdentityService(self.settings)
        reviewer_profile = admin.db.collection("teachers").document(reviewer["id"]).get().to_dict()
        reviewer_uid = reviewer_profile["uid"]
        with mock.patch.dict(os.environ, {GAME_PACKAGE_REVIEWER_ENV: reviewer_uid}):
            status, queue, _ = self.call("/api/games/reports", cookie=reviewer["cookie"])
            self.assertEqual(status, 200, queue)
            row = next(item for item in queue["reports"] if item["id"] == report_id)
            self.assertEqual(row["reporter_id"], reporter["id"])
            self.assertEqual(row["share_id"], share_id)
            status, decision, _ = self.call(
                f"/api/games/reports/{report_id}/review", "POST",
                {"decision": "withdrawn", "note": "합성 자료 검토 결과 게시 중단"},
                cookie=reviewer["cookie"])
            self.assertEqual(status, 200, decision)
            self.assertEqual(decision["status"], "withdrawn")

        share = self._share_doc(share_id).to_dict()
        self.assertEqual(share["status"], "withdrawn")
        status, unavailable, _ = self.call(f"/api/games/shares/{share_id}", cookie=reporter["cookie"])
        self.assertEqual(status, 404, unavailable)
        self.assertEqual(unavailable.get("code"), "SHARED_GAME_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
