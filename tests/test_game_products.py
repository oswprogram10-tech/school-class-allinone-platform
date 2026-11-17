"""Game products, versions and shared artifacts (GAME-P1).

Two parts:
- Synthetic unit tests on the in-memory Firestore/Storage doubles used by the other
  game tests (always run, no emulator).
- Emulator tests through the real HTTP routes (skipped unless the demo emulators are on).
"""
import base64
import copy
import hashlib
import json
import os
import sys
import unittest
import uuid
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_game_visibility_integration as gv
from test_marketplace import MarketplaceTestBase, TEACHER_A, TEACHER_B, STUDENT
from cloud import game_service as gs
from cloud.game_service import GAME_PACKAGE_REVIEWER_ENV
from cloud.identity import IdentityError

try:
    from game_emulator_fixture import (
        EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture, _package,
    )
except ImportError:
    from tests.game_emulator_fixture import (
        EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture, _package,
    )

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import migrate_game_products as migrate  # noqa: E402

PASSTHROUGH = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
REVIEWER = gv.TEACHER_REVIEWER
TEACHER_C = {"id": "t_normal", "role": "teacher", "name": "일반 교사"}
CLASS_B, CLASS_C = "c-prod-b", "c-prod-c"


class ArtifactBucket(gv.MockBucket):
    """Mock bucket that can refuse every write under ``game-artifacts/``."""
    fail_artifacts = False

    def blob(self, name):
        blob = super().blob(name)
        if self.fail_artifacts and name.startswith("game-artifacts/"):
            def boom(*args, **kwargs):
                raise RuntimeError("synthetic artifact write failure")
            blob.upload_from_string = boom
        return blob


class ProductTestBase(MarketplaceTestBase):
    def setUp(self):
        super().setUp()
        gs._clear_room_cache()
        gs._clear_pointer_cache()
        self.addCleanup(gs._clear_room_cache)
        self.addCleanup(gs._clear_pointer_cache)
        self.bucket = ArtifactBucket()
        self.games.bucket = self.bucket
        self.games.blobs = {}
        for doc_id, uid in (("t_reviewer", "uid_t_reviewer"), ("t_normal", "uid_t_normal")):
            self.db.collection("teachers").document(doc_id).set(
                {"id": doc_id, "uid": uid, "email": doc_id + "@school.example", "active": True})
        env = mock.patch.dict(os.environ, {
            GAME_PACKAGE_REVIEWER_ENV: "uid_t_1,uid_t_2,uid_t_reviewer,t_reviewer"})
        env.start()
        self.addCleanup(env.stop)
        txn = mock.patch("google.cloud.firestore.transactional", PASSTHROUGH)
        txn.start()
        self.addCleanup(txn.stop)
        self.db.collection("classes").document(CLASS_B).set({"owner_id": "t_cloud_2", "active": True})
        self.db.collection("classes").document(CLASS_C).set({"owner_id": "t_normal", "active": True})
        for class_id in (CLASS_B, CLASS_C):
            self.db.collection("classMemberships").document(f"{class_id}__s_cloud_1").set(
                {"active": True})

    # ------------------------------------------------------------------ helpers
    def submit(self, module_id, version="1.0.0", body=None, owner=TEACHER_A, visibility="public"):
        zip_bytes = gv.make_static_zip(module_id, version=version, title="제품 게임",
                                       body=body or f"본문 {version}")
        return self.games.submit_game_package(owner, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": visibility,
            "package_base64": base64.b64encode(zip_bytes).decode("ascii")})

    def approve(self, submission_id):
        return self.games.approve_submission(REVIEWER, submission_id)

    def revoke(self, submission_id):
        return self.games.revoke_submission(REVIEWER, submission_id, {"reason": "합성 철회"})

    def release(self, module_id, version, body=None):
        """Submit and approve one version; returns (submission id, share id)."""
        sub_id = self.submit(module_id, version, body)["id"]
        approved = self.approve(sub_id)
        return sub_id, approved["marketplace_share_id"]

    def install_share(self, teacher, share_id):
        return self.games.install_game_share(teacher, share_id, {"reviewed": True})

    def module(self, install_id):
        return self.db.collection("gameModules").document(install_id).get().to_dict()

    def version_doc(self, module_id, version, owner="t_cloud_1"):
        pid = gs._product_id(owner, module_id)
        return self.db.collection("gameVersions").document(f"{pid}__{version}").get().to_dict()

    def product_doc(self, module_id, owner="t_cloud_1"):
        return self.db.collection("gameProducts").document(gs._product_id(owner, module_id)).get().to_dict()

    def start(self, teacher, class_id, install_id):
        return self.games.start_game(teacher, install_id, {"class_id": class_id})

    def stop(self, teacher, class_id, install_id):
        return self.games.stop_game(teacher, install_id, {"class_id": class_id})

    def serve(self, install_id, grant_path):
        marker = f"/api/games/{install_id}/content/"
        data, _ = self.games.serve_module_content(install_id, grant_path[len(marker):],
                                                  record_download=False)
        return data.decode("utf-8")

    def store_objects(self, prefix):
        return [name for name in self.bucket.files if name.startswith(prefix)]


class ProductVersionTests(ProductTestBase):
    # 1
    def test_product_id_is_deterministic_and_depends_on_owner_and_module(self):
        pid = gs._product_id("t1", "mod-a")
        self.assertEqual(pid, gs._product_id("t1", "mod-a"))
        self.assertRegex(pid, r"^prd-[0-9a-f]{32}$")
        self.assertNotEqual(pid, gs._product_id("t2", "mod-a"))
        self.assertNotEqual(pid, gs._product_id("t1", "mod-b"))
        self.assertEqual(pid, "prd-" + hashlib.sha256(b"t1\0mod-a").hexdigest()[:32])

    # 2
    def test_same_version_rules(self):
        first = self.submit("mod-ver", "1.0.0", body="가")
        self.assertEqual(first["status"], "pending_review")
        version = self.version_doc("mod-ver", "1.0.0")
        self.assertEqual((version["status"], version["submission_id"]), ("in_review", first["id"]))
        self.assertIsNone(version["artifact_prefix"])
        self.assertEqual(self.product_doc("mod-ver")["latest_version"], None)

        with mock.patch.object(gs.game_scanning, "scan_package",
                               wraps=gs.game_scanning.scan_package) as scanner:
            again = self.submit("mod-ver", "1.0.0", body="가")
            self.assertEqual(again["id"], first["id"])  # same hash: the existing submission
            with self.assertRaises(IdentityError) as error:
                self.submit("mod-ver", "1.0.0", body="나")  # same version, other content
            self.assertEqual((error.exception.status, error.exception.code), (409, "GAME_VERSION_EXISTS"))
            self.assertEqual(scanner.call_count, 0, "no scan for a refused version")
        self.assertEqual(len([r for r in self.db.collection("gameSubmissions").stream()]), 1)

        self.games.reject_submission(REVIEWER, first["id"], {"reason": "합성 거절"})
        self.assertEqual(self.version_doc("mod-ver", "1.0.0")["status"], "rejected")
        retry = self.submit("mod-ver", "1.0.0", body="나")  # rejected versions can be sent again
        self.assertNotEqual(retry["id"], first["id"])
        version = self.version_doc("mod-ver", "1.0.0")
        self.assertEqual((version["status"], version["submission_id"]), ("in_review", retry["id"]))

    # 3
    def test_approval_writes_the_shared_artifact_and_marks_the_version(self):
        sub_id = self.submit("mod-art", "1.0.0", body="공유")["id"]
        stored = self.db.collection("gameSubmissions").document(sub_id).get().to_dict()
        pid = gs._product_id("t_cloud_1", "mod-art")
        self.assertEqual((stored["product_id"], stored["version_id"]), (pid, f"{pid}__1.0.0"))
        self.approve(sub_id)
        prefix = f"game-artifacts/{pid}/1.0.0/{stored['content_hash']}/"
        self.assertEqual(sorted(name[len(prefix):] for name in self.store_objects("game-artifacts/")
                                if name.startswith(prefix)), ["index.html", "manifest.json"])
        version = self.version_doc("mod-art", "1.0.0")
        self.assertEqual((version["status"], version["artifact_prefix"], version["artifact_files"]),
                         ("approved", prefix, 2))
        self.assertEqual(version["approval"]["submission_id"], sub_id)
        self.assertIn("review", version["scan_report"])
        product = self.product_doc("mod-art")
        self.assertEqual((product["latest_version"], product["latest_version_id"]), ("1.0.0", f"{pid}__1.0.0"))

    def test_failed_artifact_write_leaves_the_submission_pending(self):
        sub_id = self.submit("mod-fail", "1.0.0")["id"]
        self.bucket.fail_artifacts = True
        with self.assertRaises(IdentityError) as error:
            self.approve(sub_id)
        self.assertEqual((error.exception.status, error.exception.code), (503, "ARTIFACT_WRITE_FAILED"))
        self.assertEqual(self.db.collection("gameSubmissions").document(sub_id).get().to_dict()["status"],
                         "pending_review")
        self.assertEqual(self.version_doc("mod-fail", "1.0.0")["status"], "in_review")
        self.assertIsNone(self.product_doc("mod-fail")["latest_version"])
        self.bucket.fail_artifacts = False
        self.assertEqual(self.approve(sub_id)["status"], "approved")  # a retry succeeds

    def test_an_artifact_with_different_bytes_is_never_overwritten(self):
        sub_id = self.submit("mod-clash", "1.0.0")["id"]
        stored = self.db.collection("gameSubmissions").document(sub_id).get().to_dict()
        pid = gs._product_id("t_cloud_1", "mod-clash")
        self.bucket.blob(f"game-artifacts/{pid}/1.0.0/{stored['content_hash']}/index.html").upload_from_string(
            b"planted", content_type="text/html")
        with self.assertRaises(IdentityError) as error:
            self.approve(sub_id)
        self.assertEqual(error.exception.code, "ARTIFACT_WRITE_FAILED")

    def test_reject_updates_the_version_in_the_same_step(self):
        sub_id = self.submit("mod-rej", "1.0.0")["id"]
        self.games.reject_submission(REVIEWER, sub_id, {"reason": "합성 거절"})
        self.assertEqual(self.version_doc("mod-rej", "1.0.0")["status"], "rejected")

    def test_extract_helper_is_shared_and_checks_the_entry_file(self):
        raw = gv.make_static_zip("mod-extract")
        files = gs._extract_package_files(raw, "index.html")
        self.assertEqual(sorted(path for path, _, _ in files), ["index.html", "manifest.json"])
        self.assertEqual(dict((p, c) for p, _, c in files)["index.html"], "text/html")
        with self.assertRaises(IdentityError) as error:
            gs._extract_package_files(raw, "missing.html")
        self.assertEqual(error.exception.code, "ENTRY_FILE_MISSING")

    # 4
    def test_two_teachers_installing_a_share_copy_no_files(self):
        _, share_id = self.release("mod-ptr", "1.0.0")
        before = set(self.bucket.files)
        first = self.install_share(TEACHER_B, share_id)
        second = self.install_share(TEACHER_C, share_id)
        self.assertEqual(self.store_objects("game-modules/"), [])
        self.assertEqual(set(self.bucket.files), before, "no new object at all")
        self.assertNotEqual(first["install_id"], second["install_id"])
        self.assertEqual(first["install_id"], gs._shared_install_id("t_cloud_2", "t_cloud_1", "mod-ptr"))
        pointers = [d for d in (self.module(first["install_id"]), self.module(second["install_id"]))]
        for doc in pointers:
            self.assertEqual(doc["storage_layout"], "product-pointer-v1")
            self.assertEqual(doc["product_ref"], {
                "product_id": gs._product_id("t_cloud_1", "mod-ptr"), "follow": "latest",
                "pinned_version": None})
            self.assertEqual((doc["version"], doc["status"]), ("1.0.0", "installed"))
            self.assertIn("share_id", doc["shared_from"])
            self.assertNotIn("storage_prefix", doc)
        self.assertEqual(self.install_share(TEACHER_B, share_id)["already_installed"], True)

    def test_installing_your_own_approved_submission_is_a_pointer_with_the_old_install_id(self):
        sub_id, _ = self.release("mod-own", "1.0.0")
        result = self.games.install_submission(TEACHER_A, sub_id, {"reviewed": True})
        self.assertEqual(result["install_id"], gs._install_id("t_cloud_1", "mod-own"))
        self.assertEqual(result["storage_layout"], "product-pointer-v1")
        self.assertEqual(self.store_objects("game-modules/"), [])
        self.assertTrue(self.games.install_submission(TEACHER_A, sub_id, {"reviewed": True})["already_installed"])

    def test_direct_zip_install_stays_a_private_copy_and_says_so(self):
        raw = gv.make_static_zip("mod-direct", body="직접")
        with mock.patch.object(self.games, "_assess_package_source", return_value={
                "inspection": self.games.inspect_package({"package_base64": base64.b64encode(raw).decode()}),
                "content_hash": gs._package_content_hash(raw), "source_type": "trusted_signature",
                "catalog_id": None, "signature_status": "verified", "signature_key_id": None}):
            result = self.games.install_module(TEACHER_A, {"package_base64": base64.b64encode(raw).decode()})
        self.assertTrue(result["legacy_private"])
        self.assertTrue(self.store_objects("game-modules/"))
        self.assertEqual(self.module(result["install_id"])["storage_layout"], "versioned")

    def test_a_submission_from_before_products_still_installs_as_a_copy(self):
        sub_id, _ = self.release("mod-old", "1.0.0")
        pid = gs._product_id("t_cloud_1", "mod-old")
        self.db.collection("gameVersions").document(f"{pid}__1.0.0").delete()
        self.db.collection("gameSubmissions").document(sub_id).update({"product_id": None, "version_id": None})
        result = self.games.install_submission(TEACHER_A, sub_id, {"reviewed": True})
        self.assertNotIn("storage_layout", result)
        self.assertEqual(self.module(result["install_id"])["storage_layout"], "versioned")
        self.assertTrue(self.store_objects("game-modules/"))

    # 5
    def test_latest_follows_new_versions_but_an_open_room_keeps_its_version(self):
        _, share_1 = self.release("mod-up", "1.0.0", body="첫 판")
        installed = self.install_share(TEACHER_B, share_1)["install_id"]
        started = self.start(TEACHER_B, CLASS_B, installed)
        self.assertEqual(started["status"], "running")
        room = self.db.collection("gameRooms").document(f"{installed}__{CLASS_B}").get().to_dict()
        v1 = self.version_doc("mod-up", "1.0.0")
        self.assertEqual(room["content_version"], {"version_id": v1["id"], "artifact_prefix": v1["artifact_prefix"]})

        before = self.module(installed)
        self.release("mod-up", "1.1.0", body="둘째 판")
        self.assertEqual(self.module(installed), before, "the install document does not change")
        self.assertEqual(gs._resolve_pointer(self.db, before)["version"], "1.1.0")

        grant = self.games.issue_content_grant(STUDENT, installed, {"class_id": CLASS_B})
        self.assertIn("첫 판", self.serve(installed, grant["path"]), "the open room stays on 1.0.0")
        teacher_grant = self.games.issue_content_grant(TEACHER_B, installed, {})
        self.assertIn("둘째 판", self.serve(installed, teacher_grant["path"]), "a preview uses the latest")

        self.stop(TEACHER_B, CLASS_B, installed)
        gs._clear_room_cache()
        self.start(TEACHER_B, CLASS_B, installed)
        room = self.db.collection("gameRooms").document(f"{installed}__{CLASS_B}").get().to_dict()
        v2 = self.version_doc("mod-up", "1.1.0")
        self.assertEqual(room["content_version"]["version_id"], v2["id"])
        grant = self.games.issue_content_grant(STUDENT, installed, {"class_id": CLASS_B})
        self.assertIn("둘째 판", self.serve(installed, grant["path"]))
        status = self.games.get_status(TEACHER_B, CLASS_B)
        row = [g for g in status["games"] if g["id"] == installed][0]
        self.assertEqual((row["version"], row["follow"], row["pinned_version"]), ("1.1.0", "latest", None))

    # 6
    def test_revoking_the_newest_version_falls_back_and_blocks_pinned_installs(self):
        _, share_1 = self.release("mod-rv", "1.0.0", body="첫 판")
        sub_2, share_2 = self.release("mod-rv", "1.1.0", body="둘째 판")
        following = self.install_share(TEACHER_B, share_1)["install_id"]
        pinned = self.install_share(TEACHER_C, share_2)["install_id"]
        self.games.set_module_version(TEACHER_C, pinned, {"pin": "1.1.0"})
        self.assertEqual(gs._resolve_pointer(self.db, self.module(following))["version"], "1.1.0")

        self.start(TEACHER_C, CLASS_C, pinned)
        live = self.games.issue_content_grant(STUDENT, pinned, {"class_id": CLASS_C})
        self.assertIn("둘째 판", self.serve(pinned, live["path"]))

        self.revoke(sub_2)
        product = self.product_doc("mod-rv")
        self.assertEqual((product["latest_version"], self.version_doc("mod-rv", "1.1.0")["status"]),
                         ("1.0.0", "revoked"))
        self.assertEqual(gs._resolve_pointer(self.db, self.module(following))["version"], "1.0.0")
        self.start(TEACHER_B, CLASS_B, following)  # the following teacher keeps playing 1.0.0
        with self.assertRaises(IdentityError) as error:
            gs._resolve_pointer(self.db, self.module(pinned))
        self.assertEqual(error.exception.code, "GAME_REVOKED")
        with self.assertRaises(IdentityError) as error:
            self.serve(pinned, live["path"])  # the ticket issued before the revocation
        self.assertEqual((error.exception.status, error.exception.code), (403, "GAME_REVOKED"))
        with self.assertRaises(IdentityError) as error:
            self.games.get_room_status(STUDENT, pinned, CLASS_C)
        self.assertEqual(error.exception.code, "GAME_REVOKED")
        self.stop(TEACHER_C, CLASS_C, pinned)
        with self.assertRaises(IdentityError) as error:
            self.start(TEACHER_C, CLASS_C, pinned)
        self.assertEqual(error.exception.code, "GAME_REVOKED")

    def test_a_room_opened_on_the_revoked_version_is_cut_even_when_latest_falls_back(self):
        _, share_1 = self.release("mod-cut", "1.0.0", body="첫 판")
        sub_2, share_2 = self.release("mod-cut", "1.1.0", body="둘째 판")
        installed = self.install_share(TEACHER_B, share_2)["install_id"]
        self.start(TEACHER_B, CLASS_B, installed)  # opened on 1.1.0
        live = self.games.issue_content_grant(STUDENT, installed, {"class_id": CLASS_B})
        self.assertIn("둘째 판", self.serve(installed, live["path"]))
        self.revoke(sub_2)
        with self.assertRaises(IdentityError) as error:
            self.serve(installed, live["path"])
        self.assertEqual(error.exception.code, "GAME_REVOKED")
        with self.assertRaises(IdentityError) as error:
            self.games.get_room_status(STUDENT, installed, CLASS_B)
        self.assertEqual(error.exception.code, "GAME_REVOKED")
        with self.assertRaises(IdentityError) as error:
            self.games.issue_content_grant(STUDENT, installed, {"class_id": CLASS_B})
        self.assertEqual(error.exception.code, "GAME_REVOKED")
        self.stop(TEACHER_B, CLASS_B, installed)
        gs._clear_room_cache()
        self.start(TEACHER_B, CLASS_B, installed)  # reopening resolves the older version
        again = self.games.issue_content_grant(STUDENT, installed, {"class_id": CLASS_B})
        self.assertIn("첫 판", self.serve(installed, again["path"]))

    def test_version_state_is_cached_for_content_requests_and_a_revoke_still_cuts_at_once(self):
        from test_firebase_learning_extensions import MockDocumentReference
        sub_id, share_id = self.release("mod-cache", "1.0.0", body="캐시")
        installed = self.install_share(TEACHER_B, share_id)["install_id"]
        self.start(TEACHER_B, CLASS_B, installed)
        grant = self.games.issue_content_grant(STUDENT, installed, {"class_id": CLASS_B})
        original = MockDocumentReference.get
        reads = []

        def counting(ref, transaction=None):
            if ref.col_ref.name == "gameVersions":
                reads.append(ref.id)
            return original(ref, transaction=transaction)
        with mock.patch.object(MockDocumentReference, "get", counting):
            gs._clear_pointer_cache()
            self.assertIn("캐시", self.serve(installed, grant["path"]))
            self.assertIn("캐시", self.serve(installed, grant["path"]))
            self.assertEqual(len(reads), 1, "two requests inside the TTL read the version once")
            self.revoke(sub_id)
            reads.clear()
            with self.assertRaises(IdentityError) as error:
                self.serve(installed, grant["path"])
            self.assertEqual(error.exception.code, "GAME_REVOKED")

    def test_transaction_reads_bypass_the_cache(self):
        _, share_id = self.release("mod-bypass", "1.0.0")
        installed = self.install_share(TEACHER_B, share_id)["install_id"]
        doc = self.module(installed)
        gs._resolve_pointer(self.db, doc, full=False)  # warms the cache
        pid = gs._product_id("t_cloud_1", "mod-bypass")
        self.db.collection("gameVersions").document(f"{pid}__1.0.0").update({"status": "revoked"})
        gs._resolve_pointer(self.db, doc, full=False)  # still cached: outside a transaction
        with self.assertRaises(IdentityError):
            gs._resolve_pointer(self.db, doc, tx=self.db.transaction(), full=False)

    # 7
    def test_revoking_the_only_approved_version_blocks_every_pointer_install(self):
        sub_id, share_id = self.release("mod-only", "1.0.0")
        first = self.install_share(TEACHER_B, share_id)["install_id"]
        second = self.install_share(TEACHER_C, share_id)["install_id"]
        self.start(TEACHER_B, CLASS_B, first)
        live = self.games.issue_content_grant(STUDENT, first, {"class_id": CLASS_B})
        self.assertIn("본문", self.serve(first, live["path"]))
        self.revoke(sub_id)
        self.assertIsNone(self.product_doc("mod-only")["latest_version"])
        for teacher, class_id, install_id in ((TEACHER_B, CLASS_B, first), (TEACHER_C, CLASS_C, second)):
            with self.assertRaises(IdentityError) as error:
                self.start(teacher, class_id, install_id)
            self.assertEqual((error.exception.status, error.exception.code), (403, "GAME_REVOKED"))
        with self.assertRaises(IdentityError) as error:
            self.serve(first, live["path"])
        self.assertEqual(error.exception.code, "GAME_REVOKED")
        with self.assertRaises(IdentityError) as error:
            self.games.get_room_status(STUDENT, first, CLASS_B)
        self.assertEqual(error.exception.code, "GAME_REVOKED")
        row = [g for g in self.games.get_status(TEACHER_B, CLASS_B)["games"] if g["id"] == first][0]
        self.assertEqual(row["module_status"], "revoked")

    # 8
    def test_version_choice_api(self):
        _, share_1 = self.release("mod-pin", "1.0.0")
        self.release("mod-pin", "1.1.0")
        installed = self.install_share(TEACHER_B, share_1)["install_id"]
        with self.assertRaises(IdentityError) as error:
            self.games.set_module_version(TEACHER_A, installed, {"pin": "1.0.0"})
        self.assertEqual(error.exception.status, 403)
        legacy_id = "legacy-copy"
        self.db.collection("gameModules").document(legacy_id).set({
            "id": legacy_id, "owner_id": "t_cloud_2", "status": "installed", "version": "1.0.0",
            "storage_layout": "versioned"})
        with self.assertRaises(IdentityError) as error:
            self.games.set_module_version(TEACHER_B, legacy_id, {"pin": "1.0.0"})
        self.assertEqual((error.exception.status, error.exception.code), (409, "NOT_PRODUCT_POINTER"))
        with self.assertRaises(IdentityError) as error:
            self.games.set_module_version(TEACHER_B, installed, {"pin": "9.9.9"})
        self.assertEqual((error.exception.status, error.exception.code), (404, "VERSION_NOT_FOUND"))
        for bad in ({}, {"pin": "1.0.0", "follow": "latest"}, {"follow": "newest"}, {"pin": "../x"}, {"pin": 3}):
            with self.assertRaises(IdentityError) as error:
                self.games.set_module_version(TEACHER_B, installed, bad)
            self.assertEqual(error.exception.code, "INVALID_REQUEST", bad)

        self.start(TEACHER_B, CLASS_B, installed)
        with self.assertRaises(IdentityError) as error:
            self.games.set_module_version(TEACHER_B, installed, {"pin": "1.0.0"})
        self.assertEqual((error.exception.status, error.exception.code), (409, "MODULE_IN_USE"))
        self.stop(TEACHER_B, CLASS_B, installed)

        result = self.games.set_module_version(TEACHER_B, installed, {"pin": "1.0.0"})
        self.assertEqual((result["follow"], result["pinned_version"], result["version"]), ("pinned", "1.0.0", "1.0.0"))
        doc = self.module(installed)
        self.assertEqual(doc["product_ref"]["pinned_version"], "1.0.0")
        self.assertEqual(gs._resolve_pointer(self.db, doc)["version"], "1.0.0")
        row = [g for g in self.games.get_status(TEACHER_B, CLASS_B)["games"] if g["id"] == installed][0]
        self.assertEqual((row["follow"], row["pinned_version"], row["version"]), ("pinned", "1.0.0", "1.0.0"))

        result = self.games.set_module_version(TEACHER_B, installed, {"follow": "latest"})
        self.assertEqual((result["follow"], result["pinned_version"], result["version"]), ("latest", None, "1.1.0"))
        self.assertEqual(gs._resolve_pointer(self.db, self.module(installed))["version"], "1.1.0")

    # 9
    def test_rollback_is_refused_for_pointer_installs_only(self):
        _, share_id = self.release("mod-rb", "1.0.0")
        installed = self.install_share(TEACHER_B, share_id)["install_id"]
        with self.assertRaises(IdentityError) as error:
            self.games.rollback_module(TEACHER_B, installed, {})
        self.assertEqual((error.exception.status, error.exception.code), (409, "USE_VERSION_PIN"))
        legacy_id = "legacy-rb"
        self.db.collection("gameModules").document(legacy_id).set({
            "id": legacy_id, "owner_id": "t_cloud_2", "status": "installed", "version": "1.0.0"})
        with self.assertRaises(IdentityError) as error:
            self.games.rollback_module(TEACHER_B, legacy_id, {})
        self.assertNotEqual(error.exception.code, "USE_VERSION_PIN")  # the old copy path is unchanged

    # 10
    def test_versions_list_has_no_review_or_submitter_data(self):
        sub_1, share_1 = self.release("mod-list", "1.0.0")
        sub_2, _ = self.release("mod-list", "1.1.0")
        rejected = self.submit("mod-list", "1.2.0", body="거절됨")["id"]
        self.games.reject_submission(REVIEWER, rejected, {"reason": "합성 거절"})
        installed = self.install_share(TEACHER_B, share_1)["install_id"]
        listing = self.games.list_module_versions(TEACHER_B, installed)
        self.assertEqual([row["version"] for row in listing["versions"]], ["1.1.0", "1.0.0"])
        for row in listing["versions"]:
            self.assertEqual(set(row), {"version", "approved_at", "file_count"})
        text = json.dumps(listing, ensure_ascii=False)
        for forbidden in ("scan_report", "owner_id", sub_1, sub_2, rejected, "t_cloud_1"):
            self.assertNotIn(forbidden, text)
        with self.assertRaises(IdentityError) as error:
            self.games.list_module_versions(TEACHER_A, installed)
        self.assertEqual(error.exception.status, 403)

    def test_quota_counts_the_artifact_once_for_the_owner_and_never_for_pointers(self):
        _, share_id = self.release("mod-quota", "1.0.0")
        owner_used = self.games._game_storage_used("t_cloud_1")
        self.assertGreater(owner_used, 0)
        self.install_share(TEACHER_B, share_id)
        self.install_share(TEACHER_C, share_id)
        self.assertEqual(self.games._game_storage_used("t_cloud_2"), 0)
        self.assertEqual(self.games._game_storage_used("t_normal"), 0)
        self.assertEqual(self.games._game_storage_used("t_cloud_1"), owner_used)
        with mock.patch.dict(os.environ, {gs.GAME_STORAGE_QUOTA_ENV: "10"}):
            sub_id = self.submit("mod-quota2", "1.0.0")["id"]
            with self.assertRaises(IdentityError) as error:
                self.approve(sub_id)
        self.assertEqual(error.exception.code, "GAME_STORAGE_QUOTA_EXCEEDED")


    def test_status_shows_latest_version_for_pointers_and_marks_only_direct_copies_legacy_private(self):
        _, share_1 = self.release("mod-st", "1.0.0")
        installed = self.install_share(TEACHER_B, share_1)["install_id"]
        self.release("mod-st", "1.1.0", body="둘째")
        self.games.set_module_version(TEACHER_B, installed, {"pin": "1.0.0"})
        gs._clear_pointer_cache()
        row = [g for g in self.games.get_status(TEACHER_B)["games"] if g["id"] == installed][0]
        self.assertEqual((row["follow"], row["pinned_version"], row["version"], row["latest_version"]),
                         ("pinned", "1.0.0", "1.0.0", "1.1.0"))
        self.assertNotIn("legacy_private", row)

        raw = gv.make_static_zip("mod-direct-st", body="직접")
        with mock.patch.object(self.games, "_assess_package_source", return_value={
                "inspection": self.games.inspect_package({"package_base64": base64.b64encode(raw).decode()}),
                "content_hash": gs._package_content_hash(raw), "source_type": "trusted_signature",
                "catalog_id": None, "signature_status": "verified", "signature_key_id": None}):
            direct = self.games.install_module(TEACHER_A, {"package_base64": base64.b64encode(raw).decode()})
        rows = {g["id"]: g for g in self.games.get_status(TEACHER_A)["games"]}
        self.assertIs(rows[direct["install_id"]].get("legacy_private"), True)
        self.assertNotIn("latest_version", rows[direct["install_id"]])

        sub_id, _ = self.release("mod-old-st", "1.0.0")
        pid = gs._product_id("t_cloud_1", "mod-old-st")
        self.db.collection("gameVersions").document(f"{pid}__1.0.0").delete()
        self.db.collection("gameSubmissions").document(sub_id).update({"product_id": None, "version_id": None})
        copy_install = self.games.install_submission(TEACHER_A, sub_id, {"reviewed": True})["install_id"]
        rows = {g["id"]: g for g in self.games.get_status(TEACHER_A)["games"]}
        self.assertNotIn("legacy_private", rows[copy_install])

    def test_catalog_install_is_not_legacy_private_but_trusted_signature_is(self):
        def install(module_id, source_type, catalog_id):
            raw = gv.make_static_zip(module_id, body="설치")
            with mock.patch.object(self.games, "_assess_package_source", return_value={
                    "inspection": self.games.inspect_package({"package_base64": base64.b64encode(raw).decode()}),
                    "content_hash": gs._package_content_hash(raw), "source_type": source_type,
                    "catalog_id": catalog_id, "signature_status": "verified", "signature_key_id": None}):
                return self.games.install_module(TEACHER_A, {"package_base64": base64.b64encode(raw).decode()})
        catalog = install("mod-cat-st", "approved_catalog", "cat-x")
        signed = install("mod-sig-st", "trusted_signature", None)
        self.assertNotIn("legacy_private", catalog)
        self.assertTrue(signed["legacy_private"])
        rows = {g["id"]: g for g in self.games.get_status(TEACHER_A)["games"]}
        self.assertNotIn("legacy_private", rows[catalog["install_id"]])
        self.assertIs(rows[signed["install_id"]].get("legacy_private"), True)

    def test_status_latest_version_is_none_when_nothing_is_approved(self):
        sub_id, share_id = self.release("mod-st-none", "1.0.0")
        installed = self.install_share(TEACHER_B, share_id)["install_id"]
        self.revoke(sub_id)
        gs._clear_pointer_cache()
        row = [g for g in self.games.get_status(TEACHER_B)["games"] if g["id"] == installed][0]
        self.assertIsNone(row["latest_version"])
        self.assertEqual(row["module_status"], "revoked")


class MigrationScriptTests(ProductTestBase):
    def legacy_world(self):
        """An approved, shared and installed game as it was before products existed."""
        sub_id, share_id = self.release("mod-mig", "1.0.0", body="옛 설치")
        installed = self.install_share(TEACHER_B, share_id)["install_id"]
        own = self.games.install_submission(TEACHER_A, sub_id, {"reviewed": True})["install_id"]
        pid = gs._product_id("t_cloud_1", "mod-mig")
        # Turn it back into the old shape: no product records, copied files, plain submission.
        self.db.collection("gameProducts").document(pid).delete()
        self.db.collection("gameVersions").document(f"{pid}__1.0.0").delete()
        for name in [n for n in self.bucket.files if n.startswith("game-artifacts/")]:
            del self.bucket.files[name]
        self.db.collection("gameSubmissions").document(sub_id).update({"product_id": None, "version_id": None})
        submission = self.db.collection("gameSubmissions").document(sub_id).get().to_dict()
        share = self.db.collection("gameShares").document(share_id).get().to_dict()
        raw = self.bucket.files[submission["archive_object"]][0]
        for module_id, doc in ((installed, self.module(installed)), (own, self.module(own))):
            prefix = f"game-modules/{module_id}/versions/1.0.0/{submission['package_hash']}/"
            doc = {k: v for k, v in doc.items() if k not in {"product_ref"}}
            doc.update({"storage_layout": "versioned", "storage_prefix": prefix,
                        "package_bytes": len(raw), "package_hash": submission["package_hash"]})
            self.db.collection("gameModules").document(module_id).set(doc)
            for path, data, content_type in gs._extract_package_files(raw, "index.html"):
                self.bucket.blob(prefix + path).upload_from_string(data, content_type=content_type)
        self.assertEqual(share["source_submission_id"], sub_id)
        return sub_id, installed, own, pid

    def snapshot(self):
        return (copy.deepcopy({name: col._docs for name, col in self.db._cols.items()}),
                {name: blob for name, blob in self.bucket.files.items()})

    def test_dry_run_writes_nothing(self):
        sub_id, installed, own, pid = self.legacy_world()
        before = self.snapshot()
        report = migrate.run(self.games, apply=False)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(report["mode"], "dry-run")
        self.assertEqual(report["submissions"]["to_migrate"], 1)
        self.assertEqual(report["modules"]["to_migrate"], 2)
        self.assertEqual((report["submissions"]["migrated"], report["modules"]["migrated"]), (0, 0))

    def test_apply_is_idempotent_and_pins_the_installed_version(self):
        sub_id, installed, own, pid = self.legacy_world()
        report = migrate.run(self.games, apply=True)
        self.assertEqual((report["submissions"]["migrated"], report["modules"]["migrated"]), (1, 2))
        self.assertEqual(report["submissions"]["skipped"] + report["modules"]["skipped"], [])
        version = self.version_doc("mod-mig", "1.0.0")
        self.assertEqual(version["status"], "approved")
        self.assertTrue(self.store_objects(version["artifact_prefix"]))
        self.assertEqual(self.product_doc("mod-mig")["latest_version"], "1.0.0")
        for module_id in (installed, own):
            doc = self.module(module_id)
            self.assertEqual(doc["storage_layout"], "product-pointer-v1")
            self.assertEqual(doc["product_ref"], {"product_id": pid, "follow": "pinned", "pinned_version": "1.0.0"})
            self.assertNotIn("storage_prefix", doc)
            self.assertEqual(gs._resolve_pointer(self.db, doc)["version"], "1.0.0")
        self.assertTrue(self.store_objects("game-modules/"), "old copies are not deleted")
        after_first = self.snapshot()

        again = migrate.run(self.games, apply=True)
        self.assertEqual((again["submissions"]["migrated"], again["modules"]["migrated"],
                          again["products"]["migrated"]), (0, 0, 0))
        self.assertEqual(self.snapshot(), after_first)
        # The migrated teacher can now fall behind no newer approval: a new version is not picked up.
        self.release("mod-mig", "1.1.0", body="새 판")
        self.assertEqual(gs._resolve_pointer(self.db, self.module(installed))["version"], "1.0.0")

    def test_a_revoked_submission_is_migrated_so_pinned_copies_stop(self):
        sub_id, installed, own, pid = self.legacy_world()
        self.revoke(sub_id)
        migrate.run(self.games, apply=True)
        self.assertEqual(self.version_doc("mod-mig", "1.0.0")["status"], "revoked")
        self.assertIsNone(self.product_doc("mod-mig")["latest_version"])
        with self.assertRaises(IdentityError) as error:
            gs._resolve_pointer(self.db, self.module(installed))
        self.assertEqual(error.exception.code, "GAME_REVOKED")

    def test_apply_keeps_the_old_fields_in_legacy_copy(self):
        sub_id, installed, own, pid = self.legacy_world()
        before = {m: self.module(m) for m in (installed, own)}
        migrate.run(self.games, apply=True)
        for module_id, old in before.items():
            copy_ = self.module(module_id)["legacy_copy"]
            expected = {k: old[k] for k in migrate.LEGACY_COPY_FIELDS if k in old}
            self.assertEqual(copy_, expected)
            self.assertEqual(copy_["storage_layout"], "versioned")
            self.assertIn("storage_prefix", copy_)
            self.assertIn("package_bytes", copy_)

    def test_revert_dry_run_writes_nothing_and_counts(self):
        self.legacy_world()
        migrate.run(self.games, apply=True)
        before = self.snapshot()
        report = migrate.revert(self.games, apply=False)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(report["mode"], "revert-dry-run")
        self.assertEqual((report["modules"]["to_revert"], report["modules"]["reverted"]), (2, 0))

    def test_revert_apply_restores_the_old_documents_and_serves_from_the_old_path(self):
        sub_id, installed, own, pid = self.legacy_world()
        before = {m: self.module(m) for m in (installed, own)}
        migrate.run(self.games, apply=True)
        report = migrate.revert(self.games, apply=True)
        self.assertEqual((report["modules"]["to_revert"], report["modules"]["reverted"]), (2, 2))
        for module_id, old in before.items():
            now = self.module(module_id)
            for key in ("product_ref", "migrated_from_layout", "migrated_at", "legacy_copy"):
                self.assertNotIn(key, now)
            self.assertEqual(now, old)
        self.assertTrue(self.version_doc("mod-mig", "1.0.0"), "products and versions stay")
        grant = self.games.issue_content_grant(TEACHER_B, installed, {})
        self.assertIn("옛 설치", self.serve(installed, grant["path"]))
        again = migrate.revert(self.games, apply=True)
        self.assertEqual((again["modules"]["to_revert"], again["modules"]["reverted"]), (0, 0))
        # and it can be migrated again
        self.assertEqual(migrate.run(self.games, apply=True)["modules"]["migrated"], 2)

    def test_revert_skips_pointers_without_legacy_copy(self):
        sub_id, installed, own, pid = self.legacy_world()
        migrate.run(self.games, apply=True)
        doc = self.module(installed)
        doc.pop("legacy_copy")
        self.db.collection("gameModules").document(installed).set(doc)
        report = migrate.revert(self.games, apply=True)
        self.assertEqual(report["modules"]["skipped"], [{"id": installed, "reason": "no_legacy_copy"}])
        self.assertEqual(report["modules"]["reverted"], 1)
        self.assertEqual(self.module(installed)["storage_layout"], "product-pointer-v1")

    def test_revert_ignores_pointers_that_were_never_migrated(self):
        _, share_id = self.release("mod-fresh", "1.0.0")
        installed = self.install_share(TEACHER_B, share_id)["install_id"]
        before = self.snapshot()
        report = migrate.revert(self.games, apply=True)
        self.assertEqual((report["modules"]["to_revert"], report["modules"]["skipped"]), (0, []))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.module(installed)["storage_layout"], "product-pointer-v1")

    def test_report_counts_legacy_shares_and_private_installs(self):
        self.legacy_world()
        self.db.collection("gameShares").document("share-old").set({"id": "share-old", "status": "published"})
        self.db.collection("gameModules").document("direct-1").set({
            "id": "direct-1", "owner_id": "t_cloud_1", "status": "installed", "runtime_type": "static",
            "storage_layout": "versioned", "version": "1.0.0", "name": "직접 올림"})
        self.db.collection("gameModules").document("cat-1").set({
            "id": "cat-1", "owner_id": "t_cloud_1", "status": "installed", "runtime_type": "static",
            "storage_layout": "versioned", "version": "1.0.0", "source_type": "approved_catalog"})
        report = migrate.run(self.games, apply=False)
        self.assertEqual(report["modules"]["catalog_copies"], 1)
        legacy = report["shares"]["legacy_without_submission"]
        self.assertEqual(legacy["count"], 1)
        self.assertEqual(legacy["ids"], ["share-old"])
        self.assertEqual(report["modules"]["legacy_private"], 1)
        self.assertNotIn("직접 올림", json.dumps(report, ensure_ascii=False))

    def test_writing_to_a_real_project_needs_a_matching_project_confirm(self):
        from cloud import identity
        for argv in (["--apply"], ["--apply", "--project-confirm", "proj-b"],
                     ["--revert", "--apply"], ["--revert", "--apply", "--project-confirm", "proj-b"]):
            with mock.patch.dict(os.environ, {"GCLOUD_PROJECT": "proj-a"}), \
                    mock.patch.object(identity, "IdentityService",
                                      side_effect=AssertionError("client built")) as built, \
                    mock.patch.object(migrate, "run") as run, mock.patch.object(migrate, "revert") as rev:
                os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
                self.assertEqual(migrate.main(argv), 2, argv)
                built.assert_not_called()
                run.assert_not_called()
                rev.assert_not_called()

    def test_matching_project_confirm_and_dry_runs_go_through(self):
        from cloud import identity
        for argv, target in ((["--apply", "--project-confirm", "proj-a"], "run"),
                             ([], "run"), (["--revert"], "revert"),
                             (["--revert", "--apply", "--project-confirm", "proj-a"], "revert")):
            with mock.patch.dict(os.environ, {"GCLOUD_PROJECT": "proj-a"}), \
                    mock.patch.object(identity, "IdentityService"), \
                    mock.patch.object(gs, "GameService"), \
                    mock.patch("cloud.config.Settings"), \
                    mock.patch.object(migrate, "run", return_value={"ok": 1}) as run, \
                    mock.patch.object(migrate, "revert", return_value={"ok": 2}) as rev:
                os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
                self.assertEqual(migrate.main(argv), 0, argv)
                called = {"run": run, "revert": rev}[target]
                called.assert_called_once()
                self.assertEqual(called.call_args.kwargs["apply"], "--apply" in argv)

    def test_emulator_host_needs_no_project_confirm(self):
        from cloud import identity
        with mock.patch.dict(os.environ, {"FIRESTORE_EMULATOR_HOST": "127.0.0.1:8080"}), \
                mock.patch.object(identity, "IdentityService"), mock.patch.object(gs, "GameService"), \
                mock.patch("cloud.config.Settings"), \
                mock.patch.object(migrate, "run", return_value={}) as run:
            self.assertEqual(migrate.main(["--apply"]), 0)
            run.assert_called_once()

    def test_refuses_to_run_without_an_explicit_target(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for name in ("FIRESTORE_EMULATOR_HOST", "GCLOUD_PROJECT"):
                os.environ.pop(name, None)
            self.assertEqual(migrate.main([]), 2)


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class GameProductEmulatorTests(GameEmulatorFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        gs._clear_room_cache()
        self.addCleanup(gs._clear_room_cache)
        self.products = []
        self.submissions = []
        self.addCleanup(self._cleanup_products)

    def _cleanup_products(self):
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        for submission_id in self.submissions:
            try:
                admin.db.collection("gameSubmissions").document(submission_id).delete()
            except Exception:
                pass
        for product_id in self.products:
            try:
                for version in admin.db.collection("gameVersions").where("product_id", "==", product_id).stream():
                    version.reference.delete()
                admin.db.collection("gameProducts").document(product_id).delete()
                for blob in list(self._bucket().list_blobs(prefix=f"game-artifacts/{product_id}/")):
                    blob.delete()
            except Exception:
                pass
        for module_id in list(self.modules):
            try:
                for blob in list(self._bucket().list_blobs(prefix=f"game-modules/{module_id}/")):
                    blob.delete()
            except Exception:
                pass

    def reviewer_uid(self, teacher):
        from cloud.identity import IdentityService
        profile = IdentityService(self.settings).db.collection("teachers").document(teacher["id"]).get()
        return (profile.to_dict() or {}).get("uid")

    def test_submit_approve_share_install_play_revoke(self):
        owner = self.register_teacher("prod-owner")
        reviewer = self.register_teacher("prod-reviewer")
        installer = self.register_teacher("prod-install")
        room = self.create_class(installer)
        student = self.create_student(installer, room["id"], name="합성 학생 제품")
        module_id = f"prod-{uuid.uuid4().hex[:10]}"
        product_id = gs._product_id(owner["id"], module_id)
        self.products.append(product_id)
        with mock.patch.dict(os.environ, {GAME_PACKAGE_REVIEWER_ENV: self.reviewer_uid(reviewer),
                                          "THINKGROW_GAME_SCAN_MODE": "off"}):
            status, submitted, _ = self.call("/api/games/submissions", "POST", {
                "package_base64": _package(module_id, "1.0.0", body="제품 첫 판", signature=None),
                "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public"},
                cookie=owner["cookie"])
            self.assertEqual(status, 200, submitted)
            submission_id = submitted["id"]
            self.submissions.append(submission_id)
            status, approved, _ = self.call(f"/api/games/submissions/{submission_id}/approve", "POST", {},
                                            cookie=reviewer["cookie"])
            self.assertEqual(status, 200, approved)
            share_id = approved["marketplace_share_id"]
            self.shares.append(share_id)

            status, installed, _ = self.call(f"/api/games/shares/{share_id}/install", "POST",
                                             {"reviewed": True}, cookie=installer["cookie"])
            self.assertEqual(status, 200, installed)
            install_id = installed["module_id"]
            self.modules.append(install_id)
            self.rooms.append(f"{install_id}__{room['id']}")
            self.scopes.append(f"{install_id}__{room['id']}")
            self.assertEqual(self.store_objects_emulator("game-modules/" + install_id + "/"), [])

            status, started, _ = self.call(f"/api/games/{install_id}/start", "POST",
                                           {"class_id": room["id"]}, cookie=installer["cookie"])
            self.assertEqual(status, 200, started)
            status, grant, _ = self.call(f"/api/games/{install_id}/content-grant", "POST",
                                         {"class_id": room["id"]}, cookie=student["cookie"])
            self.assertEqual(status, 200, grant)
            status, body, _ = self.call(grant["path"])
            self.assertEqual(status, 200)
            self.assertIn("제품 첫 판".encode("utf-8"), body)

            status, listed, _ = self.call(f"/api/games/{install_id}/versions", cookie=installer["cookie"])
            self.assertEqual((status, [v["version"] for v in listed["versions"]]), (200, ["1.0.0"]))
            status, rollback, _ = self.call(f"/api/games/{install_id}/rollback", "POST", {},
                                            cookie=installer["cookie"])
            self.assertEqual((status, rollback.get("code")), (409, "USE_VERSION_PIN"))

            status, revoked, _ = self.call(f"/api/games/submissions/{submission_id}/revoke", "POST",
                                           {"reason": "합성 철회"}, cookie=reviewer["cookie"])
            self.assertEqual(status, 200, revoked)
            status, body, _ = self.call(grant["path"])
            self.assertEqual((status, body.get("code")), (403, "GAME_REVOKED"))
            status, body, _ = self.call(f"/api/games/{install_id}/room-status?class_id={room['id']}",
                                        cookie=student["cookie"])
            self.assertEqual((status, body.get("code")), (403, "GAME_REVOKED"))

    def store_objects_emulator(self, prefix):
        return [blob.name for blob in self._bucket().list_blobs(prefix=prefix)]
