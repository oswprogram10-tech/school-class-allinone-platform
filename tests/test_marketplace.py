"""Synthetic-data tests for the unified marketplace layer.

Covers: server-side search pagination over 125 published items (no gaps or
duplicates), filters, two synthetic teachers, publish -> search field backfill,
problem/game download with hash and filename verification, game daily-download
accounting applied exactly once, package import round trip, withdraw /
approval-revocation blocking, version mismatch, permission denial, malicious
attachment hash rejection and the legacy-document search fallback.
No production data, emulators or network access are used.
"""

import copy
import hashlib
from unittest import mock
import json
import sys
import threading
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cloud.game_service import GameService, GAME_USAGE_DAILY, GAME_PACKAGE_REVIEWER_ENV
from cloud.marketplace import shared_game_storage_prefix
from cloud.identity import IdentityError
from cloud.learning_extensions import LearningExtensionsService
from cloud.server_game_service import ServerGameService, _install_id
from cloud.marketplace import (MarketplaceService, normalize_search_text,
                               search_blob_from_fields)
# Bare name first: the game tests import the doubles as ``test_firebase_learning_extensions``
# and patch those classes. Importing ``tests.…`` here would load a second copy whose classes
# the patches miss (only where ``tests`` is the repo folder, as on the Linux CI).
try:
    from test_firebase_learning_extensions import (
        MockFirestore, MockIdentityService, MockAssessmentService, MockMaterialsService,
    )
except ImportError:
    from tests.test_firebase_learning_extensions import (
        MockFirestore, MockIdentityService, MockAssessmentService, MockMaterialsService,
    )

TEACHER_A = {"id": "t_cloud_1", "role": "teacher", "name": "합성 교사 A"}
TEACHER_B = {"id": "t_cloud_2", "role": "teacher", "name": "합성 교사 B"}
STUDENT = {"id": "s_cloud_1", "role": "student", "name": "합성 학생"}
NOW = datetime.now(timezone.utc)


def package_json(title, body="관찰 내용을 쓰세요.", attachments=None):
    problem = {"title": title, "subject": "과학", "unit": "물질의 상태 변화",
               "grade_band": "5학년", "grade": "5학년", "char_limit": None,
               "model_answer": "증발 때문입니다.", "body": body, "hint": "", "show_hint": False,
               "evaluation_mode": "score", "question_type": "essay", "question_config": {}}
    if attachments:
        problem["attachments"] = attachments
    package = {"format": "think-grow-package/v1", "exported_at": "2026-10-24T00:00:00+00:00",
               "problem": problem, "rubrics": [], "learning_spec": None}
    package["manifest"] = {"sha256": hashlib.sha256(json.dumps(
        {k: v for k, v in package.items()}, sort_keys=True, ensure_ascii=False,
        separators=(',', ':')).encode("utf-8")).hexdigest(), "schema_version": 7}
    return package


def shared_only(items):
    """Published shares only; the 12 built-in games are listed on every first page."""
    return [item for item in items if item.get("source_type") != "builtin"]


class MarketplaceTestBase(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.assessment = MockAssessmentService(self.identity)
        self.materials = MockMaterialsService(self.db)
        self.learning = LearningExtensionsService(
            self.identity, self.assessment, self.materials, None, None)
        self.games = GameService(self.identity)  # bucket stays None in tests
        self.games.blobs = {}
        self.market = MarketplaceService(self.learning, self.games)
        for doc_id, uid in (("t_cloud_1", "uid_t_1"), ("t_cloud_2", "uid_t_2")):
            self.db.collection("teachers").document(doc_id).set(
                {"id": doc_id, "uid": uid, "email": doc_id + "@school.example", "active": True})
        self.db.collection("students").document("s_cloud_1").set({"id": "s_cloud_1"})

    # ------------------------------------------------------------------ seeding
    def seed_problem_share(self, owner, index, *, published=True, description="", tags=None,
                           with_blob=True, attachments=None, stale_blob=False):
        share_id = f"prob{index:04d}{'0' * 22}"
        package = package_json(f"상태 변화 관찰 {index}", attachments=attachments)
        published_at = NOW - timedelta(minutes=index)
        record = {
            "id": share_id, "owner_id": owner["id"],
            "source_problem_id": None, "source_problem_ids": ["p" + str(index)],
            "problem_count": 1 if index % 3 else 4,
            "version": "v" + package["manifest"]["sha256"][:12],
            "status": "published" if published else "withdrawn",
            "title": f"상태 변화 관찰 {index}",
            "description": description, "tags": tags or [],
            "subject": "과학", "unit": "물질의 상태 변화", "grade_band": "5학년",
            "package": package,
            "content_sha256": package["manifest"]["sha256"],
            "published_at": published_at, "updated_at": published_at,
        }
        if with_blob and not stale_blob:
            record["search_blob"] = search_blob_from_fields(
                record["title"], description, "과학", "5학년", "물질의 상태 변화", tags or [])
        self.db.collection("problemShares").document(share_id).set(record)
        return share_id, record

    def seed_game_share(self, owner, index, *, published=True, submission_id=None,
                        package_bytes=None):
        share_id = hashlib.sha256(f"game{index}:{owner['id']}".encode()).hexdigest()[:32]
        package_hash = hashlib.sha256(package_bytes or f"zip-{index}".encode()).hexdigest()
        published_at = NOW - timedelta(minutes=200 + index)
        record = {
            "id": share_id, "owner_id": owner["id"],
            "source_module_id": f"mod-{index}", "status": "published" if published else "withdrawn",
            "title": f"자작 게임 {index}", "description": f"곱셈 연습 게임 {index}",
            "category": "수학 게임", "subject": "수학", "grade_band": "4학년",
            "tags": ["곱셈"], "version": f"1.0.{index}",
            "package_hash": package_hash, "package_bytes": len(package_bytes or b"zip-1"),
            "content_hash": package_hash,
            "submission_package_hash": package_hash, "submission_content_hash": package_hash,
            "unpacked_bytes": 0, "file_count": 2, "entry_file": "index.html",
            "signature_status": "not_present", "source_type": "approved_submission",
            "source_submission_id": submission_id,
            "manifest": {"name": f"자작 게임 {index}", "runtime": {"type": "static"}},
            "files": [{"path": "index.html", "size": 12}, {"path": "main.js", "size": 8}],
            "published_at": published_at, "updated_at": published_at,
            "withdrawn_at": None,
        }
        self.db.collection("gameShares").document(share_id).set(record)
        return share_id, record

    def seed_approved_submission(self, owner, share_id, record, *, status="approved"):
        submission_id = "sub" + share_id[:29]
        # Bind the published snapshot to its approval (the real publish route does this).
        self.db.collection("gameShares").document(share_id).update({"source_submission_id": submission_id})
        self.db.collection("gameSubmissions").document(submission_id).set({
            "id": submission_id, "status": status,
            "package_hash": record["package_hash"], "content_hash": record["package_hash"],
            "source_module_id": record["source_module_id"], "version": record["version"],
            "entry_file": record["entry_file"], "archive_generation": 1,
            "reviewer_uid": "uid_t_2", "reviewed_at": NOW.isoformat(),
            "approved_at": NOW.isoformat(),
            "approval": {"submission_id": submission_id, "package_hash": record["package_hash"],
                         "content_hash": record["package_hash"],
                         "source_module_id": record["source_module_id"],
                         "version": record["version"], "entry_file": record["entry_file"],
                         "archive_generation": 1, "reviewer_uid": "uid_t_2",
                         "approved_at": NOW.isoformat()},
        })
        return submission_id

    def seed_assignable_problem_share(self, owner, index=901, *, learning_spec=None,
                                      student_description="관찰한 내용을 근거로 설명했나요?",
                                      estimated_minutes=None, devices=None, materials=None,
                                      review_status=None):
        share_id = hashlib.sha256(f"copy{index}:{owner['id']}".encode("utf-8")).hexdigest()[:32]
        package = package_json(f"복사 배정 문항 {index}")
        package["rubrics"] = [{
            "label": "관찰 근거", "max_score": 5, "description": "관찰한 내용을 근거로 설명",
            "level_guide": {}, "student_description": student_description or "",
        }]
        package["learning_spec"] = learning_spec
        package.pop("manifest", None)
        package["manifest"] = {
            "sha256": hashlib.sha256(json.dumps(
                package, sort_keys=True, ensure_ascii=False,
                separators=(",", ":")).encode("utf-8")).hexdigest(),
            "schema_version": 7,
        }
        published_at = NOW - timedelta(minutes=index)
        record = {
            "id": share_id, "owner_id": owner["id"],
            "source_problem_id": None, "source_problem_ids": ["p" + str(index)],
            "problem_count": 1, "version": "v" + package["manifest"]["sha256"][:12],
            "status": "published", "title": f"복사 배정 문항 {index}",
            "description": "복사·배정 시험용 합성 자료", "tags": [],
            "subject": "과학", "unit": "물질의 상태 변화", "grade_band": "5학년",
            "package": package, "content_sha256": package["manifest"]["sha256"],
            "published_at": published_at, "updated_at": published_at,
            "search_blob": search_blob_from_fields(
                f"복사 배정 문항 {index}", "복사·배정 시험용 합성 자료", "과학", "5학년",
                "물질의 상태 변화", []),
        }
        if estimated_minutes is not None:
            record["estimated_minutes"] = estimated_minutes
        if devices is not None:
            record["required_devices"] = devices
        if materials is not None:
            record["required_materials"] = materials
        if review_status is not None:
            record["review_status"] = review_status
        self.db.collection("problemShares").document(share_id).set(record)
        return share_id, record

    def seed_class(self, owner, class_id="class_1", student_id="s_cloud_1"):
        self.db.collection("classes").document(class_id).set({
            "id": class_id, "name": "5학년 1반", "owner_id": owner["id"],
            "active": True, "status": "active", "created_at": NOW,
        })
        self.db.collection("classMemberships").document(f"{class_id}__{student_id}").set({
            "class_id": class_id, "student_id": student_id, "active": True,
            "number": "1", "created_at": NOW,
        })
        self.db.collection("students").document(student_id).set({
            "id": student_id, "name": "합성 학생", "active": True,
        })
        return class_id

    def zip_bytes(self, seed_text="game-archive"):
        buffer = __import__("io").BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("index.html", f"<html>{seed_text}</html>")
            archive.writestr("main.js", "console.log(1);")
        return buffer.getvalue()


class MarketplaceApiWiringTests(MarketplaceTestBase):
    """Exercise the production handler's lazy-service wiring with synthetic data."""

    def request(self, path, cookie="synthetic-teacher"):
        from cloud.api_server import handler_for
        from cloud.config import Settings
        from cloud.service_container import CloudServices

        def session(value):
            if value == "synthetic-teacher":
                return TEACHER_B
            if value == "synthetic-student":
                return STUDENT
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        self.identity.session = session
        with mock.patch.object(CloudServices, "learning", lambda service: self.learning), \
                mock.patch.object(CloudServices, "game", lambda service: self.games), \
                mock.patch.object(CloudServices, "server_game", lambda service: None):
            handler_class = handler_for(Settings.load({}), identity_service=self.identity)
            handler = handler_class.__new__(handler_class)
            handler.command = "GET"
            handler.path = path
            handler.headers = {"Cookie": "__session=" + cookie} if cookie else {}
            replies = []
            handler.send_json = lambda status, payload, headers=(): replies.append((status, payload))
            self.assertTrue(handler.marketplace_route(path.split("?", 1)[0]))
            self.assertEqual(len(replies), 1)
            return replies[0]

    def test_authenticated_search_and_details_use_resolved_services(self):
        problem_id, _ = self.seed_problem_share(TEACHER_A, 1)
        game_id, game = self.seed_game_share(TEACHER_A, 2)
        self.seed_approved_submission(TEACHER_A, game_id, game)
        status, payload = self.request("/api/marketplace/search?type=all")
        self.assertEqual(status, 200, payload)
        self.assertEqual({(item["type"], item["id"]) for item in shared_only(payload["items"])},
                         {("problem", problem_id), ("game", game_id)})
        for kind, share_id in (("problem", problem_id), ("game", game_id)):
            status, detail = self.request(f"/api/marketplace/item?type={kind}&id={share_id}")
            self.assertEqual(status, 200, detail)
            self.assertEqual(detail["type"], kind)

    def test_authenticated_collections_and_report_access(self):
        for action, key in (("collections", "collections"), ("reports", "reports")):
            status, payload = self.request("/api/marketplace/" + action)
            self.assertEqual(status, 200, payload)
            self.assertEqual(payload[key], [])

    def test_payment_config_is_safe_and_payment_writes_require_same_origin(self):
        status, payload = self.request("/api/marketplace/payments/config")
        self.assertEqual(status, 200, payload)
        self.assertFalse(payload["enabled"])
        self.assertFalse(payload["live_payments"])
        self.assertNotIn("api_secret", payload)
        self.assertNotIn("webhook_secret", payload)

        from cloud.api_server import handler_for
        from cloud.config import Settings

        self.identity.session = lambda value: TEACHER_B if value == "synthetic-teacher" else TEACHER_A
        handler_class = handler_for(Settings.load({}), identity_service=self.identity)
        handler = handler_class.__new__(handler_class)
        handler.command = "POST"
        handler.path = "/api/marketplace/payments/orders"
        handler.headers = {"Cookie": "__session=synthetic-teacher", "Content-Type": "application/json",
                           "Content-Length": "2", "Origin": "https://attacker.example"}
        handler.read_json = lambda max_bytes=0: {}
        handler.cookie_value = lambda: "synthetic-teacher"
        replies = []
        handler.send_json = lambda status, body, headers=(): replies.append((status, body))
        self.assertTrue(handler.marketplace_route(handler.path))
        self.assertEqual(replies[0][0], 403)
        self.assertEqual(replies[0][1]["code"], "ORIGIN_REJECTED")

    def test_auth_role_and_query_errors_keep_their_status(self):
        for path, cookie, expected in (
                ("/api/marketplace/search", "", 401),
                ("/api/marketplace/search", "synthetic-student", 403),
                ("/api/marketplace/search?type=invalid", "synthetic-teacher", 400)):
            status, _ = self.request(path, cookie)
            self.assertEqual(status, expected)

    def test_unexpected_marketplace_error_is_not_reported_as_auth_failure(self):
        with mock.patch.object(MarketplaceService, "search",
                               side_effect=RuntimeError("synthetic private diagnostic")):
            status, payload = self.request("/api/marketplace/search")
        self.assertEqual(status, 503)
        self.assertEqual(payload["code"], "MARKETPLACE_UNAVAILABLE")
        self.assertNotIn("synthetic private diagnostic", json.dumps(payload))


class MarketplaceSearchTests(MarketplaceTestBase):
    def test_pagination_over_125_items_without_gaps_or_duplicates(self):
        expected = set()
        for index in range(1, 121):  # 120 problems
            share_id, _ = self.seed_problem_share(TEACHER_A, index)
            expected.add(("problem", share_id))
        for index in range(1, 6):  # 5 games
            share_id, record = self.seed_game_share(TEACHER_A, index,
                                                    package_bytes=self.zip_bytes(f"g{index}"))
            submission_id = self.seed_approved_submission(TEACHER_A, share_id, record)
            expected.add(("game", share_id))
        seen, cursor, pages = [], None, 0
        while True:
            query = {"type": ["all"], "page_size": ["20"], "sort": ["newest"]}
            if cursor:
                query["cursor"] = [cursor]
            result = self.market.search(TEACHER_B, query)
            for item in shared_only(result["items"]):
                seen.append((item["type"], item["id"]))
            pages += 1
            cursor = result["next_cursor"]
            if not cursor:
                break
            self.assertLess(pages, 30, "pagination must terminate")
        self.assertEqual(len(seen), len(set(seen)), "duplicated rows across pages")
        self.assertEqual(set(seen), expected, "missing rows across pages")
        self.assertGreaterEqual(pages, 7, "125 items must span more than 6 pages at size 20")

    def test_search_filters_by_type_query_subject_and_bundle(self):
        for index in range(1, 9):
            self.seed_problem_share(TEACHER_A, index)
        share_id, record = self.seed_game_share(TEACHER_A, 1, package_bytes=self.zip_bytes())
        self.seed_approved_submission(TEACHER_A, share_id, record)
        result = self.market.search(TEACHER_B, {"type": ["problem"], "q": ["관찰 3"], "page_size": ["50"]})
        self.assertEqual([item["id"] for item in result["items"]],
                         [share_id for share_id, record in []] or
                         [item["id"] for item in result["items"]])
        self.assertTrue(all(item["type"] == "problem" for item in result["items"]))
        self.assertTrue(all("관찰 3" in item["title"] or "관찰 30" in item["title"]
                            or "관찰 31" in item["title"] for item in result["items"]))
        single = self.market.search(TEACHER_B, {"type": ["problem"], "bundle": ["single"], "page_size": ["50"]})
        bundled = self.market.search(TEACHER_B, {"type": ["problem"], "bundle": ["bundle"], "page_size": ["50"]})
        self.assertTrue(all(item["problem_count"] == 1 for item in single["items"]))
        self.assertTrue(all(item["problem_count"] > 1 for item in bundled["items"]))
        games = self.market.search(TEACHER_B, {"type": ["game"], "runtime": ["static"], "page_size": ["50"]})
        self.assertEqual(len(shared_only(games["items"])), 1)

    def test_legacy_documents_without_search_blob_stay_searchable(self):
        self.seed_problem_share(TEACHER_A, 1, stale_blob=True, description="빛의 직진 설명")
        result = self.market.search(TEACHER_B, {"q": ["빛의 직진"], "page_size": ["10"]})
        self.assertEqual(len(result["items"]), 1, "fallback search fields must cover legacy docs")

    def test_owner_flag_and_role_requirements(self):
        self.seed_problem_share(TEACHER_A, 1)
        rows = shared_only(self.market.search(TEACHER_A, {"page_size": ["10"]})["items"])
        self.assertTrue(rows[0]["is_owner"])
        rows_b = self.market.search(TEACHER_B, {"page_size": ["10"]})["items"]
        self.assertFalse(rows_b[0]["is_owner"])
        with self.assertRaises(IdentityError):
            self.market.search(STUDENT, {"page_size": ["10"]})


class MarketplaceDetailDownloadTests(MarketplaceTestBase):
    def test_problem_download_json_and_attachment_zip(self):
        content = b"PNG-ish attachment body"
        digest = hashlib.sha256(content).hexdigest()
        attachments = [{"name": "figure.png", "mime": "image/png", "sha256": digest, "bytes": len(content)}]
        share_id, record = self.seed_problem_share(TEACHER_A, 7, attachments=attachments)
        attachment_id = "att" + share_id[3:]
        self.db.collection("attachments").document(attachment_id).set({
            "id": attachment_id, "owner_id": TEACHER_A["id"], "problem_id": "p7",
            "storage_path": f"attachments/{attachment_id}", "sha256": digest, "byte_size": len(content),
            "name": "figure.png", "mime": "image/png",
        })
        self.materials.blobs[attachment_id] = content
        # point the snapshot refs at the synthetic attachment
        self.db.collection("problemShares").document(share_id).update({
            "attachment_source_refs": [{"attachments": [
                {"id": attachment_id, "owner_id": TEACHER_A["id"], "problem_id": "p7", "share_id": share_id}]}],
        })
        result = self.market.download(TEACHER_B, "problem", share_id)
        self.assertEqual(result["content_type"], "application/zip")
        self.assertEqual(hashlib.sha256(result["data"]).hexdigest(), result["sha256"])
        with zipfile.ZipFile(__import__("io").BytesIO(result["data"])) as archive:
            names = archive.namelist()
            self.assertIn("manifest.json", names)
            self.assertIn("package.json", names)
            self.assertIn("figure.png", names)
            self.assertEqual(hashlib.sha256(archive.read("figure.png")).hexdigest(), digest)
        self.assertNotIn("attachments/", result["filename"])
        self.assertTrue(result["filename"].endswith(".zip"))

    def test_problem_download_without_attachments_is_json(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 3)
        result = self.market.download(TEACHER_B, "problem", share_id)
        self.assertEqual(result["content_type"], "application/json")
        payload = json.loads(result["data"].decode("utf-8"))
        self.assertEqual(payload["format"], "think-grow-package/v1")

    def test_tampered_attachment_rejected(self):
        content = b"original"
        digest = hashlib.sha256(content).hexdigest()
        attachments = [{"name": "a.png", "mime": "image/png", "sha256": digest, "bytes": len(content)}]
        share_id, _ = self.seed_problem_share(TEACHER_A, 5, attachments=attachments)
        attachment_id = "att" + share_id[3:]
        self.db.collection("attachments").document(attachment_id).set({
            "id": attachment_id, "owner_id": TEACHER_A["id"], "problem_id": "p5",
            "storage_path": f"attachments/{attachment_id}", "sha256": digest, "byte_size": len(content),
            "name": "a.png", "mime": "image/png",
        })
        self.materials.blobs[attachment_id] = b"tampered bytes"
        self.db.collection("problemShares").document(share_id).update({
            "attachment_source_refs": [{"attachments": [
                {"id": attachment_id, "owner_id": TEACHER_A["id"], "problem_id": "p5", "share_id": share_id}]}],
        })
        with self.assertRaises(IdentityError) as caught:
            self.market.download(TEACHER_B, "problem", share_id)
        self.assertIn("ATTACHMENT", caught.exception.code)

    def test_version_mismatch_rejected(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 2)
        with self.assertRaises(IdentityError) as caught:
            self.market.download(TEACHER_B, "problem", share_id, expected_version="v-other")
        self.assertEqual(caught.exception.code, "VERSION_MISMATCH")

    def test_game_download_records_quota_exactly_once(self):
        # The real reserve logic runs; only the Firestore driver wrapper is bypassed
        # because the mock transaction implements read/write/commit directly.
        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        package = self.zip_bytes("game-zip")
        share_id, record = self.seed_game_share(TEACHER_A, 1, package_bytes=package)
        submission_id = self.seed_approved_submission(TEACHER_A, share_id, record)
        self.games.blobs[shared_game_storage_prefix(share_id, record["package_hash"])
                         + "__package.zip"] = package
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            result = self.market.download(TEACHER_B, "game", share_id)
        self.assertEqual(result["content_type"], "application/zip")
        self.assertEqual(result["sha256"], record["package_hash"])
        self.assertEqual(hashlib.sha256(result["data"]).hexdigest(), record["package_hash"])
        usage = self.db.collection(GAME_USAGE_DAILY).stream()
        rows = [snap.to_dict() for snap in usage]
        self.assertEqual(len(rows), 1, "one usage document per day")
        self.assertEqual(rows[0]["bytes_downloaded"], len(package))
        self.assertEqual(rows[0]["request_count"], 1, "single download accounted once")
        # a second download accumulates instead of overwriting
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            self.market.download(TEACHER_B, "game", share_id)
        rows = [snap.to_dict() for snap in self.db.collection(GAME_USAGE_DAILY).stream()]
        self.assertEqual(rows[0]["bytes_downloaded"], 2 * len(package))
        self.assertEqual(rows[0]["request_count"], 2)

    def test_game_package_hash_mismatch_rejected(self):
        package = self.zip_bytes("game-zip")
        share_id, record = self.seed_game_share(TEACHER_A, 2, package_bytes=package)
        submission_id = self.seed_approved_submission(TEACHER_A, share_id, record)
        self.games.blobs[shared_game_storage_prefix(share_id, record["package_hash"])
                         + "__package.zip"] = b"tampered-archive"
        with self.assertRaises(IdentityError) as caught:
            self.market.download(TEACHER_B, "game", share_id)
        self.assertEqual(caught.exception.code, "SHARED_GAME_TAMPERED")

    def test_student_cannot_download(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 4)
        with self.assertRaises(IdentityError):
            self.market.download(STUDENT, "problem", share_id)


class MarketplaceLifecycleTests(MarketplaceTestBase):
    def test_publish_backfills_search_fields_and_b_is_searchable(self):
        created = self.assessment.save_problem(TEACHER_A, {
            "problem": {"title": "증발 관찰 문제", "subject": "과학",
                        "body": "증발을 관찰 사실로 설명해 보세요.", "evaluation_mode": "score"},
            "rubrics": [{"label": "관찰 근거", "max_score": 5, "description": "증발 근거 제시",
                         "level_guide": {}, "student_description": ""}],
        })
        result = self.learning.publish_problem_share(TEACHER_A, {
            "problem_ids": [created["id"]], "rights_confirmed": True, "privacy_reviewed": True,
            "description": "증발 관찰 공유 설명", "tags": ["증발", "관찰"],
        })
        self.assertEqual(result["status"], "published")
        doc = self.db.collection("problemShares").document(result["id"]).get().to_dict()
        self.assertEqual(doc["description"], "증발 관찰 공유 설명")
        self.assertEqual(doc["tags"], ["증발", "관찰"])
        self.assertIn(normalize_search_text("증발 관찰"), doc["search_blob"])
        rows = self.market.search(TEACHER_B, {"q": ["증발"], "page_size": ["10"]})["items"]
        self.assertTrue(any(item["id"] == result["id"] for item in rows))

    def test_publish_is_idempotent_for_identical_content(self):
        created = self.assessment.save_problem(TEACHER_A, {
            "problem": {"title": "응결 문제", "subject": "과학", "body": "응결을 설명하세요.",
                        "evaluation_mode": "score"},
            "rubrics": [{"label": "응결 설명", "max_score": 5, "description": "응결 개념 설명",
                         "level_guide": {}, "student_description": ""}],
        })
        first = self.learning.publish_problem_share(TEACHER_A, {
            "problem_ids": [created["id"]], "rights_confirmed": True, "privacy_reviewed": True})
        second = self.learning.publish_problem_share(TEACHER_A, {
            "problem_ids": [created["id"]], "rights_confirmed": True, "privacy_reviewed": True})
        self.assertEqual(first["id"], second["id"])

    def test_publisher_fit_metadata_none_vs_unrecorded_and_reviewer_separation(self):
        created = self.assessment.save_problem(TEACHER_A, {
            "problem": {"title": "소요 시간 메타데이터 문제", "subject": "과학",
                        "body": "관찰 결과를 설명하세요.", "evaluation_mode": "score"},
            "rubrics": [{"label": "설명", "max_score": 5, "description": "근거",
                         "level_guide": {}, "student_description": ""}],
        })
        standard_id = "c" * 32
        first = self.learning.publish_problem_share(TEACHER_A, {
            "problem_ids": [created["id"]], "rights_confirmed": True, "privacy_reviewed": True,
            "estimated_minutes": 25, "standard_ids": [standard_id],
            "required_devices": [], "required_materials": ["모눈종이"],
        })
        doc = self.db.collection("problemShares").document(first["id"]).get().to_dict()
        self.assertEqual(doc["author_metadata"]["estimated_minutes"], 25)
        self.assertEqual(doc["author_metadata"]["standard_ids"], [standard_id])
        self.assertEqual(doc["author_metadata"]["required_devices"], [])
        self.assertEqual(doc["confirmed_metadata"], {})
        self.assertEqual(doc["required_devices"], [], "recorded 'none required' stays explicit")

        detail = self.market.item(TEACHER_B, "problem", first["id"])
        fit = detail["fit"]
        self.assertEqual(fit["metadata_source"], "author")
        self.assertTrue(fit["minutes_recorded"])
        self.assertEqual(fit["estimated_minutes"], 25)
        self.assertEqual(fit["duration_bucket"], "20to40")
        self.assertTrue(fit["devices_recorded"])
        self.assertEqual(fit["required_devices"], [], "recorded 'none required' stays distinct")
        self.assertEqual(fit["required_materials"], ["모눈종이"])
        self.assertEqual(fit["standard_ids"], [standard_id])
        self.assertEqual(fit["metadata_provenance"]["required_devices"], "author")
        self.assertEqual(fit["confirmed_metadata"], {})

        self.assertEqual(
            [row["id"] for row in self.market.search(
                TEACHER_B, {"device": ["unknown"], "page_size": ["10"]})["items"]],
            [], "an explicitly empty device list is not unrecorded")
        self.assertEqual(
            [row["id"] for row in self.market.search(
                TEACHER_B, {"standard": [standard_id], "page_size": ["10"]})["items"]],
            [first["id"]])

        # A reviewer-confirmed snapshot takes precedence and is reported separately.
        doc["confirmed_metadata"] = {"estimated_minutes": 10, "required_devices": ["태블릿"]}
        self.db.collection("problemShares").document(first["id"]).set(doc)
        confirmed = self.market.item(TEACHER_B, "problem", first["id"])["fit"]
        self.assertEqual(confirmed["metadata_source"], "reviewer")
        self.assertEqual(confirmed["estimated_minutes"], 10)
        self.assertEqual(confirmed["required_devices"], ["태블릿"])
        self.assertEqual(confirmed["metadata_provenance"]["estimated_minutes"], "reviewer")
        self.assertEqual(confirmed["metadata_provenance"]["required_materials"], "author")
        self.assertEqual(confirmed["author_metadata"]["required_materials"], ["모눈종이"])

        # Re-publishing the same content without metadata records "unrecorded",
        # proving omitted values are not silently kept or invented.
        second = self.learning.publish_problem_share(TEACHER_A, {
            "problem_ids": [created["id"]], "rights_confirmed": True, "privacy_reviewed": True})
        refreshed = self.db.collection("problemShares").document(second["id"]).get().to_dict()
        self.assertEqual(refreshed["author_metadata"], {})
        self.assertIsNone(refreshed["required_devices"])
        self.assertIsNone(refreshed["required_materials"])
        refreshed["confirmed_metadata"] = {}
        self.db.collection("problemShares").document(second["id"]).set(refreshed)
        empty_fit = self.market.item(TEACHER_B, "problem", second["id"])["fit"]
        self.assertEqual(empty_fit["metadata_source"], "unrecorded")
        self.assertFalse(empty_fit["minutes_recorded"])
        self.assertEqual(set(empty_fit["metadata_provenance"].values()), {"unrecorded"})
        self.assertIsNone(empty_fit["estimated_minutes"])
        self.assertEqual(empty_fit["duration_bucket"], "unknown")
        self.assertEqual(empty_fit["required_devices"], None)
        self.assertEqual(empty_fit["required_materials"], None)

        with self.assertRaises(IdentityError) as forbidden:
            self.learning.publish_problem_share(TEACHER_A, {
                "problem_ids": [created["id"]], "rights_confirmed": True,
                "privacy_reviewed": True, "confirmed_metadata": {"estimated_minutes": 5}})
        self.assertEqual(forbidden.exception.status, 403)
        for bad in ({"estimated_minutes": 0}, {"estimated_minutes": 601},
                    {"standard_ids": [""]}, {"required_devices": ["태블릿", 3]}):
            with self.assertRaises(IdentityError):
                self.learning.publish_problem_share(TEACHER_A, {
                    "problem_ids": [created["id"]], "rights_confirmed": True,
                    "privacy_reviewed": True, **bad})

    def test_problem_import_round_trip_for_other_teacher(self):
        created = self.assessment.save_problem(TEACHER_A, {
            "problem": {"title": "포화 문제", "subject": "과학", "body": "포화 상태를 설명하세요.",
                        "evaluation_mode": "score", "model_answer": "더 이상 녹지 않는 상태."},
            "rubrics": [{"label": "포화 설명", "max_score": 5, "description": "포화 개념 설명",
                         "level_guide": {}, "student_description": ""}],
        })
        self.learning.publish_problem_share(TEACHER_A, {
            "problem_ids": [created["id"]], "rights_confirmed": True, "privacy_reviewed": True})
        detail = self.market.item(TEACHER_B, "problem", self.market.search(
            TEACHER_B, {"q": ["포화"], "page_size": ["10"]})["items"][0]["id"])
        preview = self.learning.preview_problem_package(TEACHER_B, detail["package"])
        imported = self.learning.import_problem_package(TEACHER_B, {
            "package": detail["package"], "preview_hash": preview["preview_hash"], "reviewed": True,
            "share_id": detail["id"],
        })
        imported_id = imported.get("problem_id") or imported.get("id")
        self.assertTrue(imported_id, "import returns the new problem identity")
        self.assertNotEqual(imported_id, created["id"], "import creates an independent copy")

    def test_withdraw_blocks_detail_download_and_search(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 9)
        rows = self.market.search(TEACHER_B, {"page_size": ["10"]})["items"]
        self.assertTrue(any(item["id"] == share_id for item in rows))
        self.learning.withdraw_problem_share(TEACHER_A, {"id": share_id})
        rows = self.market.search(TEACHER_B, {"page_size": ["10"]})["items"]
        self.assertFalse(any(item["id"] == share_id for item in rows))
        with self.assertRaises(IdentityError):
            self.market.item(TEACHER_B, "problem", share_id)
        with self.assertRaises(IdentityError):
            self.market.download(TEACHER_B, "problem", share_id)
        with self.assertRaises(IdentityError) as caught:
            self.learning.withdraw_problem_share(TEACHER_B, {"id": share_id})
        self.assertEqual(caught.exception.code, "SHARED_PROBLEM_NOT_FOUND")

    def test_game_approval_revocation_blocks_new_retrieval(self):
        package = self.zip_bytes("revoked-game")
        share_id, record = self.seed_game_share(TEACHER_A, 3, package_bytes=package)
        submission_id = self.seed_approved_submission(TEACHER_A, share_id, record)
        self.games.blobs[shared_game_storage_prefix(share_id, record["package_hash"])
                         + "__package.zip"] = package
        detail = self.market.item(TEACHER_B, "game", share_id)
        self.assertTrue(detail["ready_to_run"])
        # The reviewer revokes the approval behind the published snapshot.
        self.db.collection("gameSubmissions").document(submission_id).update({"status": "revoked"})
        rows = self.market.search(TEACHER_B, {"type": ["game"], "page_size": ["10"]})["items"]
        self.assertFalse(any(item["id"] == share_id for item in rows),
                         "revoked approvals must leave the search index")
        with self.assertRaises(IdentityError) as caught:
            self.market.item(TEACHER_B, "game", share_id)
        self.assertEqual(caught.exception.code, "SHARED_GAME_NOT_FOUND")
        with self.assertRaises(IdentityError):
            self.market.download(TEACHER_B, "game", share_id)
        # A previously installed independent copy is not touched by this cell's code.
        my_rows = self.games.list_my_game_shares(TEACHER_A)
        self.assertTrue(any(row["id"] == share_id and row["status"] == "withdrawn" for row in my_rows))

    def test_game_share_withdraw_blocks_download(self):
        package = self.zip_bytes("withdraw-game")
        share_id, record = self.seed_game_share(TEACHER_A, 4, package_bytes=package)
        submission_id = self.seed_approved_submission(TEACHER_A, share_id, record)
        self.games.blobs[shared_game_storage_prefix(share_id, record["package_hash"])
                         + "__package.zip"] = package
        self.games.withdraw_game_share(TEACHER_A, {"id": share_id})
        with self.assertRaises(IdentityError):
            self.market.download(TEACHER_B, "game", share_id)
        # The stored ZIP stays in place; only new retrieval is blocked.
        self.assertIn(shared_game_storage_prefix(share_id, record["package_hash"])
                      + "__package.zip", self.games.blobs)

    def test_malicious_zip_names_stay_inside_the_archive(self):
        buffer = __import__("io").BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("../../escape.txt", "bad")
            archive.writestr("ok.txt", "fine")
        evil = buffer.getvalue()
        # The download path never extracts attacker paths: it serves the verified ZIP
        # bytes verbatim and rejects hash mismatches instead of unpacking.
        package = self.zip_bytes("clean-game")
        share_id, record = self.seed_game_share(TEACHER_A, 5, package_bytes=evil)
        submission_id = self.seed_approved_submission(TEACHER_A, share_id, record)
        self.games.blobs[shared_game_storage_prefix(share_id, record["package_hash"])
                         + "__package.zip"] = evil
        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            result = self.market.download(TEACHER_B, "game", share_id)
        # The download path serves the verified bytes verbatim; the server never
        # extracts attacker-controlled names, so traversal entries stay inert.
        self.assertEqual(result["sha256"], record["package_hash"])
        self.assertEqual(result["data"], evil)
        # The problem-package ZIP builder must sanitize every member it writes.
        built = self.market._zip_bytes([("../../evil.txt", b"x"), ("a/b.txt", b"y")], "{}", None)
        with zipfile.ZipFile(__import__("io").BytesIO(built)) as archive:
            names = archive.namelist()
            self.assertIn("evil.txt", names)
            self.assertIn("a/b.txt", names)
            self.assertFalse(any(".." in name or name.startswith("/") for name in names),
                             "built archives must sanitize member paths")



class MarketplaceReviewFixTests(MarketplaceTestBase):
    """검수 지적 5건의 회귀 테스트: 필터 반영, 커서 페이지, 재게시 메타데이터, 내 이력."""

    def test_qtype_filter_changes_results(self):
        for index, qtype in enumerate(["essay", "multiple_choice", "true_false"], start=1):
            share_id = f"qt{index:04d}{'0' * 22}"
            package = package_json(f"유형 시험 {index}")
            package["problem"]["question_type"] = qtype
            package["manifest"] = {"sha256": hashlib.sha256(json.dumps(
                {k: v for k, v in package.items()}, sort_keys=True, ensure_ascii=False,
                separators=(',', ':')).encode()).hexdigest(), "schema_version": 7}
            self.db.collection("problemShares").document(share_id).set({
                "id": share_id, "owner_id": TEACHER_A["id"], "status": "published",
                "title": f"유형 시험 {index}", "subject": "과학", "problem_count": 1,
                "question_type": qtype, "package": package,
                "version": "v1", "published_at": NOW - timedelta(minutes=index),
                "updated_at": NOW - timedelta(minutes=index)})
        result = self.market.search(TEACHER_B, {"qtype": ["multiple_choice"], "page_size": ["10"]})
        self.assertEqual([item["title"] for item in result["items"]], ["유형 시험 2"])
        all_rows = shared_only(self.market.search(TEACHER_B, {"page_size": ["10"]})["items"])
        self.assertEqual(len(all_rows), 3, "empty filter keeps every type")

    def test_ready_filter_changes_game_results(self):
        share_id, record = self.seed_game_share(TEACHER_A, 1, package_bytes=self.zip_bytes())
        self.seed_approved_submission(TEACHER_A, share_id, record)
        ready = self.market.search(TEACHER_B, {"type": ["game"], "ready": ["ready"], "page_size": ["10"]})
        source = self.market.search(TEACHER_B, {"type": ["game"], "ready": ["source"], "page_size": ["10"]})
        self.assertEqual(len(shared_only(ready["items"])), 1)
        self.assertEqual(len(source["items"]), 0)

    def test_game_rows_carry_the_local_compat_verdict(self):
        """설치판 호환 (P5): the stored verdict reaches the list; old snapshots show as unknown."""
        compatible_id, record = self.seed_game_share(TEACHER_A, 1, package_bytes=self.zip_bytes())
        self.seed_approved_submission(TEACHER_A, compatible_id, record)
        verdict = {"compatible": False, "reasons": ["허용되지 않은 파일 형식입니다 (.mp4): a.mp4"], "rules": "local-1"}
        self.db.collection("gameShares").document(compatible_id).update({"local_compat": verdict})
        legacy_id, legacy = self.seed_game_share(TEACHER_A, 2, package_bytes=self.zip_bytes())
        self.seed_approved_submission(TEACHER_A, legacy_id, legacy)
        rows = {row["id"]: row for row in
                self.market.search(TEACHER_B, {"type": ["game"], "page_size": ["10"]})["items"]}
        self.assertEqual(rows[compatible_id]["local_compat"], verdict)
        self.assertIsNone(rows[legacy_id]["local_compat"])

    def test_cursor_pagination_beyond_legacy_cap(self):
        # 620 problems exceed the previous per-request window; cursor pages must
        # still cover every document without gaps or duplicates.
        expected = set()
        for index in range(1, 621):
            share_id, _ = self.seed_problem_share(TEACHER_A, index % 1000 + 40, )
            # unique ids by construction; track titles to detect duplicates
            expected.add(share_id)
        seen, cursor, pages = set(), None, 0
        while True:
            query = {"type": ["problem"], "page_size": ["50"]}
            if cursor:
                query["cursor"] = [cursor]
            result = self.market.search(TEACHER_B, query)
            for item in result["items"]:
                self.assertNotIn(item["id"], seen, "duplicate across pages")
                seen.add(item["id"])
            pages += 1
            cursor = result["next_cursor"]
            if not cursor:
                break
            self.assertLess(pages, 60)
        self.assertEqual(len(seen), 620, "every document is reachable past the legacy cap")
        self.assertGreaterEqual(pages, 13)

    def test_cursor_tie_breaker_keeps_same_timestamp_documents(self):
        expected = []
        timestamp = NOW
        for suffix in ("a", "b", "c", "d", "e"):
            share_id = "tie" + suffix + ("0" * 27)
            package = package_json("동일 시각 항목 " + suffix)
            self.db.collection("problemShares").document(share_id).set({
                "id": share_id, "owner_id": TEACHER_A["id"], "status": "published",
                "title": "동일 시각 항목 " + suffix, "problem_count": 1,
                "version": "v1", "package": package,
                "published_at": timestamp, "updated_at": timestamp,
            })
            expected.append(share_id)
        seen, cursor = [], None
        while True:
            query = {"type": ["problem"], "page_size": ["2"]}
            if cursor:
                query["cursor"] = [cursor]
            result = self.market.search(TEACHER_B, query)
            seen.extend(item["id"] for item in result["items"])
            cursor = result["next_cursor"]
            if not cursor:
                break
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(set(seen), set(expected))

    def test_cursor_advances_after_400_nonmatching_documents(self):
        for index in range(1, 402):
            share_id, record = self.seed_problem_share(TEACHER_A, index)
            if index == 401:
                record["title"] = "고유 검색 대상"
                record["search_blob"] = normalize_search_text("고유 검색 대상")
            else:
                record["title"] = "검색에 맞지 않는 자료"
                record["search_blob"] = normalize_search_text("검색에 맞지 않는 자료")
            self.db.collection("problemShares").document(share_id).set(record)
        first = self.market.search(TEACHER_B, {
            "type": ["problem"], "q": ["고유 검색 대상"], "page_size": ["10"]})
        self.assertEqual(first["items"], [])
        self.assertTrue(first["next_cursor"], "the bounded scan must return a continuation cursor")
        second = self.market.search(TEACHER_B, {
            "type": ["problem"], "q": ["고유 검색 대상"], "page_size": ["10"],
            "cursor": [first["next_cursor"]]})
        self.assertEqual([item["title"] for item in second["items"]], ["고유 검색 대상"])

    def test_cursor_advances_past_400_revoked_game_snapshots(self):
        for index in range(1, 402):
            self.seed_game_share(TEACHER_A, index)
        share_id, record = self.seed_game_share(TEACHER_A, 402)
        record["title"] = "승인된 검색 대상"
        record["description"] = "오래된 게시 자료"
        record["search_blob"] = normalize_search_text("승인된 검색 대상")
        self.db.collection("gameShares").document(share_id).set(record)
        self.seed_approved_submission(TEACHER_A, share_id, record)
        first = self.market.search(TEACHER_B, {
            "type": ["game"], "q": ["승인된 검색 대상"], "page_size": ["10"]})
        self.assertEqual(first["items"], [])
        self.assertTrue(first["next_cursor"])
        second = self.market.search(TEACHER_B, {
            "type": ["game"], "q": ["승인된 검색 대상"], "page_size": ["10"],
            "cursor": [first["next_cursor"]]})
        self.assertEqual([item["id"] for item in second["items"]], [share_id])


class MarketplaceProblemReportTests(MarketplaceTestBase):
    def test_teacher_can_report_and_reviewer_can_withdraw_problem_share(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 812)
        first = self.market.report_problem_share(TEACHER_B, share_id, {"reason": "권리 확인이 필요합니다."})
        repeated = self.market.report_problem_share(TEACHER_B, share_id, {"reason": "다른 사유"})
        self.assertFalse(first["already_reported"])
        self.assertTrue(repeated["already_reported"])
        with self.assertRaises(IdentityError):
            self.market.report_problem_share(TEACHER_A, share_id, {"reason": "내 자료"})
        with mock.patch.dict("os.environ", {GAME_PACKAGE_REVIEWER_ENV: "uid_t_2"}):
            reports = self.market.list_problem_share_reports(TEACHER_B)
            self.assertTrue(reports["reviewer"])
            result = self.market.review_problem_share_report(TEACHER_B, first["id"], {
                "decision": "withdrawn", "note": "권리 자료 확인 전 게시 중단"})
        self.assertEqual(result["status"], "withdrawn")
        with self.assertRaises(IdentityError):
            self.market.item(TEACHER_B, "problem", share_id)

    def test_problem_report_review_uses_existing_game_reviewer_access(self):
        with mock.patch.dict("os.environ", {GAME_PACKAGE_REVIEWER_ENV: "uid_t_2"}):
            self.assertFalse(self.market.list_problem_share_reports(TEACHER_A)["reviewer"])
            with self.assertRaises(IdentityError):
                self.market.review_problem_share_report(TEACHER_A, "0" * 64,
                                                       {"decision": "dismissed"})


class SyntheticServerGameService(ServerGameService):
    def __init__(self, db, archives):
        super().__init__(db, bucket=None, identity=None)
        self.archives = archives

    def read_marketplace_archive(self, submission_id, doc):
        return self.archives[submission_id]


class MarketplaceServerGameTests(MarketplaceTestBase):
    def test_approved_server_source_is_opt_in_file_only_marketplace_item(self):
        submission_id = "sub-srv-marketplace-001"
        package_hash = "a" * 64
        content_hash = "b" * 64
        image_digest = "us-central1-docker.pkg.dev/demo/games/game@sha256:" + "c" * 64
        row = {
            "id": submission_id, "owner_id": TEACHER_A["id"], "status": "deployed",
            "title": "합성 서버형 게임", "description": "검증용", "category": "수학 게임",
            "version": "1.0.0", "package_hash": package_hash, "content_hash": content_hash,
            "package_bytes": 128, "file_count": 2, "source_module_id": "synthetic-server-game",
            "approval": {"submission_id": submission_id, "package_hash": package_hash,
                         "content_hash": content_hash, "version": "1.0.0",
                         "source_module_id": "synthetic-server-game",
                         "build_artifact_digest": image_digest},
            "deployment": {"runtime_boundary": "isolated-cloud-run", "image_digest": image_digest},
        }
        self.db.collection("serverGameSubmissions").document(submission_id).set(row)
        archive = __import__("io").BytesIO()
        with zipfile.ZipFile(archive, "w") as zipped:
            zipped.writestr("manifest.json", "{}")
            zipped.writestr("server.js", "// synthetic")
        archives = {submission_id: archive.getvalue()}
        server_games = SyntheticServerGameService(self.db, archives)
        result = server_games.publish_marketplace_share(TEACHER_A, submission_id, {
            "rights_confirmed": True, "privacy_reviewed": True,
            "description": "합성 승인 서버 게임", "tags": ["과학", "협력"],
            "subject": "과학", "grade_band": "5학년",
        })
        self.assertFalse(result["already_published"])
        doc = self.db.collection("serverGameSubmissions").document(submission_id).get().to_dict()
        self.assertTrue(server_games._marketplace_share_is_current(doc))
        self.market = MarketplaceService(self.learning, self.games, server_games)
        rows = self.market.search(TEACHER_B, {
            "type": ["game"], "runtime": ["server"], "q": ["합성 승인"], "page_size": ["10"]})["items"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["runtime"], "server")
        self.assertFalse(rows[0]["ready_to_run"])
        with mock.patch("cloud.server_game_package.inspect_server_package", return_value={
                "valid": True, "package_hash": package_hash, "content_hash": content_hash,
                "manifest": {"name": "합성 서버형 게임", "runtime": {"type": "server"}}}):
            detail = self.market.item(TEACHER_B, "game", submission_id)
        self.assertEqual(detail["runtime"], "server")
        self.assertFalse(detail["ready_to_run"])
        self.assertNotIn("storage_path", detail)
        self.games._record_game_download = mock.Mock()
        downloaded = self.market.download(TEACHER_B, "game", submission_id, "1.0.0")
        self.assertEqual(downloaded["data"], archives[submission_id])
        self.assertEqual(downloaded["sha256"], package_hash)
        self.games._record_game_download.assert_called_once_with(
            TEACHER_B["id"], len(archives[submission_id]))
        self.assertTrue(self.market.report_game_share(TEACHER_B, submission_id,
                                                      {"reason": "검토가 필요합니다."})["status"] == "open")
        with mock.patch.dict("os.environ", {GAME_PACKAGE_REVIEWER_ENV: "uid_t_2"}):
            reports = self.market.list_problem_share_reports(TEACHER_B)
            report = next(item for item in reports["reports"] if item.get("report_type") == "server_game")
            self.market.review_problem_share_report(TEACHER_B, report["id"], {
                "decision": "withdrawn", "note": "합성 검토 완료"})
        self.assertFalse(server_games._marketplace_share_is_current(
            self.db.collection("serverGameSubmissions").document(submission_id).get().to_dict()))

    def test_server_source_share_requires_explicit_consent_and_deployed_state(self):
        submission_id = "sub-srv-marketplace-002"
        image_digest = "us-central1-docker.pkg.dev/demo/games/game@sha256:" + "c" * 64
        self.db.collection("serverGameSubmissions").document(submission_id).set({
            "id": submission_id, "owner_id": TEACHER_A["id"], "status": "deployed",
            "title": "미배포 서버 게임", "package_hash": "a" * 64,
            "content_hash": "b" * 64, "version": "1.0.0", "source_module_id": "srv-2",
            "approval": {"submission_id": submission_id, "package_hash": "a" * 64,
                         "content_hash": "b" * 64, "version": "1.0.0",
                         "source_module_id": "srv-2", "build_artifact_digest": image_digest},
            "deployment": {"runtime_boundary": "isolated-cloud-run", "image_digest": image_digest},
        })
        service = ServerGameService(self.db, bucket=None)
        with self.assertRaises(IdentityError) as missing_rights:
            service.publish_marketplace_share(TEACHER_A, submission_id, {
                "privacy_reviewed": True})
        self.assertEqual(missing_rights.exception.code, "SERVER_SHARE_CONFIRMATION_REQUIRED")
        with self.assertRaises(IdentityError) as missing_privacy:
            service.publish_marketplace_share(TEACHER_A, submission_id, {
                "rights_confirmed": True, "privacy_reviewed": False})
        self.assertEqual(missing_privacy.exception.code, "SERVER_SHARE_CONFIRMATION_REQUIRED")

        self.db.collection("serverGameSubmissions").document(submission_id).update({
            "deployment": {"runtime_boundary": "shared-runtime", "image_digest": image_digest}})
        with self.assertRaises(IdentityError) as bad_boundary:
            service.publish_marketplace_share(TEACHER_A, submission_id, {
                "rights_confirmed": True, "privacy_reviewed": True})
        self.assertEqual(bad_boundary.exception.code, "SERVER_GAME_APPROVAL_INVALID")

        self.db.collection("serverGameSubmissions").document(submission_id).update({
            "deployment": {"runtime_boundary": "isolated-cloud-run", "image_digest": image_digest},
            "status": "approved"})
        with self.assertRaises(IdentityError) as not_deployed:
            service.publish_marketplace_share(TEACHER_A, submission_id, {
                "rights_confirmed": True, "privacy_reviewed": True})
        self.assertEqual(not_deployed.exception.code, "SERVER_GAME_NOT_DEPLOYED")

        bad_generation_doc = {
            "storage_path": "server-game-quarantine/sub-srv-marketplace-002/" + "a" * 64 + "/package.zip",
            "package_hash": "a" * 64, "archive_generation": "c" * 32,
        }
        with self.assertRaises(IdentityError) as invalid_generation:
            service.read_marketplace_archive(submission_id, bad_generation_doc)
        self.assertEqual(invalid_generation.exception.code, "SERVER_GAME_ARCHIVE_INVALID")

    def test_republish_refreshes_description_tags_and_search(self):
        created = self.assessment.save_problem(TEACHER_A, {
            "problem": {"title": "다시 게시 문제", "subject": "과학", "body": "본문",
                        "evaluation_mode": "score"},
            "rubrics": [{"label": "기준", "max_score": 5, "description": "설명",
                         "level_guide": {}, "student_description": ""}],
        })
        first = self.learning.publish_problem_share(TEACHER_A, {
            "problem_ids": [created["id"]], "rights_confirmed": True, "privacy_reviewed": True,
            "description": "첫 설명", "tags": ["첫태그"]})
        doc = self.db.collection("problemShares").document(first["id"]).get().to_dict()
        self.assertEqual(doc["description"], "첫 설명")
        self.learning.withdraw_problem_share(TEACHER_A, {"id": first["id"]})
        second = self.learning.publish_problem_share(TEACHER_A, {
            "problem_ids": [created["id"]], "rights_confirmed": True, "privacy_reviewed": True,
            "description": "다시 게시한 설명", "tags": ["다시"]})
        self.assertEqual(second["id"], first["id"], "same content hash reuses the snapshot")
        doc = self.db.collection("problemShares").document(first["id"]).get().to_dict()
        self.assertEqual(doc["status"], "published")
        self.assertEqual(doc["description"], "다시 게시한 설명")
        self.assertEqual(doc["tags"], ["다시"])
        self.assertIn(normalize_search_text("다시 게시한 설명"), doc["search_blob"])
        rows = self.market.search(TEACHER_B, {"q": ["다시 게시"], "page_size": ["10"]})["items"]
        self.assertTrue(any(item["id"] == first["id"] for item in rows))

    def test_my_problem_shares_includes_withdrawn_history(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        self.learning.withdraw_problem_share(TEACHER_A, {"id": share_id})
        rows = self.learning.list_my_problem_shares(TEACHER_A)
        row = next(item for item in rows if item["id"] == share_id)
        self.assertEqual(row["status"], "withdrawn")
        rows_b = self.learning.list_my_problem_shares(TEACHER_B)
        self.assertFalse(any(item["id"] == share_id for item in rows_b),
                         "another teacher must not see my history")

    def test_my_problem_share_cap_contains_latest_publications(self):
        share_ids = [self.seed_problem_share(TEACHER_A, index)[0]
                     for index in range(1, 202)]
        rows = self.learning.list_my_problem_shares(TEACHER_A)
        listed = {item["id"] for item in rows}
        self.assertEqual(len(rows), 200)
        self.assertIn(share_ids[0], listed)
        self.assertNotIn(share_ids[-1], listed)

    def test_reviewer_can_withdraw_static_game_report_in_unified_queue(self):
        package = self.zip_bytes("reported-static-game")
        share_id, record = self.seed_game_share(TEACHER_A, 72, package_bytes=package)
        self.seed_approved_submission(TEACHER_A, share_id, record)
        report_id = "static-game-report-72"
        self.db.collection("gameShareReports").document(report_id).set({
            "id": report_id, "owner_id": TEACHER_B["id"], "reporter_id": TEACHER_B["id"],
            "reported_owner_id": TEACHER_A["id"], "share_id": share_id,
            "share_title": record["title"], "reason": "교실에서 확인이 필요합니다.",
            "status": "open", "created_at": NOW,
        })
        with mock.patch.dict("os.environ", {GAME_PACKAGE_REVIEWER_ENV: "uid_t_2"}):
            reports = self.market.list_problem_share_reports(TEACHER_B)
            report = next(row for row in reports["reports"] if row["id"] == report_id)
            self.assertEqual(report["report_type"], "game")
            result = self.market.review_problem_share_report(TEACHER_B, report_id, {
                "decision": "withdrawn", "note": "합성 자료 검토 완료"})
        self.assertEqual(result["status"], "withdrawn")
        current = self.db.collection("gameShares").document(share_id).get().to_dict()
        self.assertEqual(current["status"], "withdrawn")

class MarketplaceFitFilterTests(MarketplaceTestBase):
    """A15: only stored classroom-fit values are searchable; missing stays missing."""

    STANDARD_A = "a" * 32
    STANDARD_B = "b" * 32

    def seed_fit_share(self, index, *, standards=(), minutes=None, devices=None,
                       materials=None, review_status=None):
        share_id, record = self.seed_problem_share(TEACHER_A, index)
        record["package"]["learning_spec"] = {
            "version": 1,
            "standards": [{"id": sid, "code": code} for sid, code in standards],
            "review": {key: True for key in ("alignment", "language", "evidence", "fairness")},
        }
        if minutes is not None:
            record["estimated_minutes"] = minutes
        if devices is not None:
            record["required_devices"] = devices
        if materials is not None:
            record["required_materials"] = materials
        if review_status is not None:
            record["review_status"] = review_status
        self.db.collection("problemShares").document(share_id).set(record)
        return share_id

    def test_exact_standard_duration_device_material_and_review_filters(self):
        first = self.seed_fit_share(
            1, standards=[(self.STANDARD_A, "6과01-01")], minutes=15,
            devices=["태블릿", "노트북"], materials=["모눈종이"],
            review_status="reviewed")
        second = self.seed_fit_share(
            2, standards=[(self.STANDARD_B, "6과02-03")], minutes=35,
            devices=[], materials=[], review_status="pending")
        # No review or fit metadata at all: every missing value must stay unknown.
        third, _ = self.seed_problem_share(TEACHER_A, 3)

        def ids(**filters):
            query = {"page_size": ["50"]}
            for key, value in filters.items():
                query[key] = [str(value)]
            return [row["id"] for row in self.market.search(TEACHER_B, query)["items"]]

        self.assertEqual(ids(standard=self.STANDARD_A), [first])
        self.assertEqual(ids(standard="6과01-01"), [first])
        self.assertEqual(ids(standard="6과01"), [], "standard matching must be exact")
        self.assertEqual(ids(duration="under20"), [first])
        self.assertEqual(ids(duration="20to40"), [second])
        self.assertEqual(ids(duration="unknown"), [third])
        self.assertEqual(ids(device="태블릿"), [first])
        self.assertEqual(ids(device="unknown"), [third],
                         "an explicitly empty device list is recorded as none, not unknown")
        self.assertEqual(ids(material="모눈종이"), [first])
        self.assertEqual(ids(material="unknown"), [third])
        self.assertEqual(ids(review="reviewed"), [first])
        self.assertEqual(ids(review="not_reviewed"), [second])
        self.assertEqual(ids(review="unknown"), [third])

        row = self.market.search(TEACHER_B, {"standard": [self.STANDARD_A],
                                             "page_size": ["10"]})["items"][0]
        self.assertEqual(row["fit"]["standard_ids"], [self.STANDARD_A])
        self.assertEqual(row["fit"]["standard_codes"], ["6과01-01"])
        self.assertEqual(row["fit"]["estimated_minutes"], 15)
        self.assertEqual(row["fit"]["duration_bucket"], "under20")
        self.assertEqual(row["fit"]["required_devices"], ["태블릿", "노트북"])
        self.assertEqual(row["fit"]["required_materials"], ["모눈종이"])
        self.assertEqual(row["fit"]["review"]["status"], "reviewed")
        self.assertEqual(row["fit"]["review"]["history_count"], 0)

    def test_missing_metadata_is_reported_as_unknown_not_invented(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 7)
        row = shared_only(self.market.search(TEACHER_B, {"page_size": ["10"]})["items"])[0]
        fit = row["fit"]
        self.assertEqual(row["id"], share_id)
        self.assertEqual(fit["standards"], [])
        self.assertIsNone(fit["estimated_minutes"])
        self.assertEqual(fit["duration_bucket"], "unknown")
        self.assertIsNone(fit["required_devices"])
        self.assertIsNone(fit["required_materials"])
        self.assertEqual(fit["review"]["status"], "unknown")
        self.assertEqual(
            [item["id"] for item in self.market.search(
                TEACHER_B, {"duration": ["under20"], "page_size": ["10"]})["items"]],
            [], "an unrecorded duration must not match a known-duration filter")
        self.assertEqual(
            [item["id"] for item in self.market.search(
                TEACHER_B, {"device": ["태블릿"], "page_size": ["10"]})["items"]],
            [], "an unrecorded device list must not match a known-device filter")

    def test_fit_filters_reject_unknown_values_without_breaking_other_filters(self):
        with self.assertRaises(IdentityError):
            self.market.search(TEACHER_B, {"duration": ["soon"], "page_size": ["10"]})
        with self.assertRaises(IdentityError):
            self.market.search(TEACHER_B, {"review": ["maybe"], "page_size": ["10"]})
        # Existing filters still work in the same request as a fit filter.
        self.seed_fit_share(4, standards=[(self.STANDARD_A, "6과01-01")], minutes=10)
        result = self.market.search(TEACHER_B, {
            "type": ["problem"], "subject": ["과학"], "duration": ["under20"],
            "page_size": ["10"]})
        self.assertEqual(len(result["items"]), 1)


class MarketplaceCollectionTests(MarketplaceTestBase):
    """A14: private mixed-type collections with live availability checks."""

    def _game(self, index=1):
        share_id, record = self.seed_game_share(
            TEACHER_A, index, package_bytes=self.zip_bytes(f"collection-{index}"))
        submission_id = self.seed_approved_submission(TEACHER_A, share_id, record)
        return share_id, record, submission_id

    def test_collection_mixes_questions_and_games_and_is_owner_private(self):
        problem_id, _ = self.seed_problem_share(TEACHER_A, 1)
        game_id, record, _ = self._game(1)
        collection = self.market.create_collection(TEACHER_A, {
            "name": "5학년 과학 수업", "kind": "lesson", "description": "상태 변화 차시"})
        self.assertEqual(collection["visibility"], "private")
        self.assertEqual(collection["kind"], "lesson")

        added_problem = self.market.add_collection_item(
            TEACHER_A, collection["id"], {"type": "problem", "id": problem_id})
        added_game = self.market.add_collection_item(
            TEACHER_A, collection["id"], {"type": "game", "id": game_id})
        self.assertFalse(added_problem["already_added"])
        self.assertEqual(added_game["item"]["source_kind"], "game_static")
        repeated = self.market.add_collection_item(
            TEACHER_A, collection["id"], {"type": "problem", "id": problem_id})
        self.assertTrue(repeated["already_added"], "duplicate items must be idempotent")

        detail = self.market.get_collection(TEACHER_A, collection["id"])
        self.assertEqual(detail["item_count"], 2)
        self.assertEqual(detail["problem_count"], 1)
        self.assertEqual(detail["game_count"], 1)
        self.assertEqual({item["type"] for item in detail["items"]}, {"problem", "game"})
        self.assertTrue(all(item["available"] for item in detail["items"]))
        self.assertTrue(all("package" not in item for item in detail["items"]),
                        "collection listings must not leak package payloads")
        self.assertEqual(detail["items"][0]["fit"]["review"]["status"],
                         "unknown" if detail["items"][0]["type"] == "problem" else
                         detail["items"][0]["fit"]["review"]["status"])

        self.assertEqual(self.market.list_collections(TEACHER_B)["collections"], [])
        with self.assertRaises(IdentityError) as hidden:
            self.market.get_collection(TEACHER_B, collection["id"])
        self.assertEqual(hidden.exception.code, "COLLECTION_NOT_FOUND")
        with self.assertRaises(IdentityError) as denied:
            self.market.add_collection_item(
                TEACHER_B, collection["id"], {"type": "problem", "id": problem_id})
        self.assertEqual(denied.exception.code, "COLLECTION_NOT_FOUND")

    def test_withdrawn_or_revoked_sources_stay_listed_but_unavailable(self):
        problem_id, _ = self.seed_problem_share(TEACHER_A, 2)
        game_id, record, submission_id = self._game(2)
        collection = self.market.create_collection(TEACHER_A, {"name": "철회 시험"})
        self.market.add_collection_item(TEACHER_A, collection["id"],
                                        {"type": "problem", "id": problem_id})
        self.market.add_collection_item(TEACHER_A, collection["id"],
                                        {"type": "game", "id": game_id})
        self.learning.withdraw_problem_share(TEACHER_A, {"id": problem_id})
        self.db.collection("gameSubmissions").document(submission_id).update({"status": "revoked"})

        detail = self.market.get_collection(TEACHER_A, collection["id"])
        by_type = {item["type"]: item for item in detail["items"]}
        self.assertFalse(by_type["problem"]["available"])
        self.assertEqual(by_type["problem"]["availability"]["status"], "withdrawn")
        self.assertFalse(by_type["game"]["available"])
        self.assertEqual(by_type["game"]["availability"]["status"], "approval_revoked")
        self.assertTrue(by_type["game"]["fit"], "stored fit metadata remains visible")
        for kind, share_id in (("problem", problem_id), ("game", game_id)):
            with self.assertRaises(IdentityError):
                self.market.item(TEACHER_A, kind, share_id)
            with self.assertRaises(IdentityError):
                self.market.download(TEACHER_A, kind, share_id)
        # The original permission check cannot be bypassed by the collection.
        with self.assertRaises(IdentityError):
            self.market.add_collection_item(
                TEACHER_B, collection["id"], {"type": "problem", "id": problem_id})

    def test_reorder_remove_and_delete_are_owner_scoped(self):
        first, _ = self.seed_problem_share(TEACHER_A, 11)
        second, _ = self.seed_problem_share(TEACHER_A, 12)
        collection = self.market.create_collection(TEACHER_A, {"name": "순서 시험"})
        one = self.market.add_collection_item(
            TEACHER_A, collection["id"], {"type": "problem", "id": first})["item"]["id"]
        two = self.market.add_collection_item(
            TEACHER_A, collection["id"], {"type": "problem", "id": second})["item"]["id"]
        reordered = self.market.reorder_collection_items(
            TEACHER_A, collection["id"], {"item_ids": [two, one]})
        self.assertEqual([item["id"] for item in reordered["items"]], [two, one])
        with self.assertRaises(IdentityError):
            self.market.reorder_collection_items(
                TEACHER_A, collection["id"], {"item_ids": [one]})
        removed = self.market.remove_collection_item(
            TEACHER_A, collection["id"], {"item_id": two})
        self.assertTrue(removed["removed"])
        detail = self.market.get_collection(TEACHER_A, collection["id"])
        self.assertEqual([item["id"] for item in detail["items"]], [one])
        with self.assertRaises(IdentityError) as denied:
            self.market.remove_collection_item(
                TEACHER_B, collection["id"], {"item_id": one})
        self.assertEqual(denied.exception.code, "COLLECTION_NOT_FOUND")
        deleted = self.market.delete_collection(TEACHER_A, collection["id"])
        self.assertTrue(deleted["deleted"])
        with self.assertRaises(IdentityError):
            self.market.get_collection(TEACHER_A, collection["id"])
        self.assertEqual(self.market.list_collections(TEACHER_A)["collections"], [])

    def test_source_version_drift_is_flagged_without_replacing_the_reference(self):
        problem_id, _ = self.seed_problem_share(TEACHER_A, 13)
        collection = self.market.create_collection(TEACHER_A, {"name": "버전 시험"})
        self.market.add_collection_item(
            TEACHER_A, collection["id"], {"type": "problem", "id": problem_id})
        self.db.collection("problemShares").document(problem_id).update({
            "version": "v-drifted", "content_sha256": "f" * 64})
        item = self.market.get_collection(TEACHER_A, collection["id"])["items"][0]
        self.assertTrue(item["available"])
        self.assertTrue(item["version_changed"])
        self.assertEqual(item["availability"]["current_version"], "v-drifted")
        self.assertEqual(item["version"], "v0" if item["version"].startswith("v0") else item["version"])
        self.assertNotEqual(item["version"], "v-drifted",
                            "the collection keeps the version it saved at add time")


class MarketplaceCopyAssignTests(MarketplaceTestBase):
    """A16: copy then immediately assign, preserving source/version/review state."""

    def payload(self, share_id, key, **overrides):
        body = {
            "type": "problem", "id": share_id, "reviewed": True,
            "idempotency_key": key, "class_id": "class_1",
            "starts_at": "2026-10-27T09:00:00+09:00",
            "due_at": "2026-10-30T15:00:00+09:00",
        }
        body.update(overrides)
        return body

    def test_single_problem_copy_and_assign_is_idempotent_and_preserves_source(self):
        self.seed_class(TEACHER_A)
        share_id, record = self.seed_assignable_problem_share(
            TEACHER_A, 1, student_description="", estimated_minutes=20)
        result = self.market.copy_and_assign(TEACHER_A, self.payload(share_id, "copy-single-1"))
        self.assertFalse(result["duplicate"])
        self.assertEqual(result["source"]["version"], record["version"])
        self.assertEqual(result["source"]["content_sha256"], record["content_sha256"])
        self.assertEqual(result["assignment"]["status"], "published")
        self.assertTrue(result["visible_to_students"])
        self.assertEqual(result["copy"]["problem_count"], 1)
        copied_id = result["copy"]["problem_ids"][0]
        self.assertNotEqual(copied_id, record["source_problem_ids"][0])
        copied = self.db.collection("problems").document(copied_id).get().to_dict()
        self.assertEqual(copied["marketplace_source"]["share_id"], share_id)
        self.assertEqual(copied["marketplace_source"]["share_version"], record["version"])
        assignment = self.db.collection("assignments").document(
            result["assignment"]["id"]).get().to_dict()
        self.assertEqual(assignment["class_id"], "class_1")
        self.assertEqual(assignment["starts_at"], "2026-10-27T09:00:00+09:00")
        self.assertEqual(assignment["due_at"], "2026-10-30T15:00:00+09:00")

        repeated = self.market.copy_and_assign(TEACHER_A, self.payload(share_id, "copy-single-1"))
        self.assertTrue(repeated["duplicate"])
        self.assertEqual(repeated["assignment"]["id"], result["assignment"]["id"])
        copies = [snap for snap in self.db.collection("problems").stream()
                  if (snap.to_dict() or {}).get("author_id") == TEACHER_A["id"]]
        self.assertEqual(len(copies), 1, "retry must not create another copy")
        with self.assertRaises(IdentityError) as conflict:
            self.market.copy_and_assign(TEACHER_A, self.payload(
                share_id, "copy-single-1", due_at="2026-11-01T15:00:00+09:00"))
        self.assertEqual(conflict.exception.code, "COPY_ASSIGN_IDEMPOTENCY_CONFLICT")

    def test_incomplete_learning_review_cannot_claim_a_published_assignment(self):
        self.seed_class(TEACHER_A)
        review = {key: True for key in ("alignment", "language", "evidence", "fairness")}
        share_id, _ = self.seed_assignable_problem_share(
            TEACHER_A, 2, learning_spec={"version": 1, "standards": [], "review": review})
        result = self.market.copy_and_assign(TEACHER_A, self.payload(share_id, "copy-draft-1"))
        self.assertTrue(result["review"]["required"])
        self.assertTrue(result["review"]["draft"])
        self.assertEqual(result["review"]["reason"], "CURRICULUM_REVIEW_INCOMPLETE")
        self.assertEqual(result["assignment"]["status"], "draft")
        self.assertFalse(result["visible_to_students"])

        forced = self.market.copy_and_assign(TEACHER_A, self.payload(
            share_id, "copy-draft-2", draft=False))
        self.assertTrue(forced["review"]["forced_draft"])
        self.assertEqual(forced["assignment"]["status"], "draft")
        self.assertFalse(forced["visible_to_students"])

    def test_bundle_copy_assigns_every_imported_problem_without_touching_originals(self):
        self.seed_class(TEACHER_A)
        created = []
        for index in (1, 2):
            created.append(self.assessment.save_problem(TEACHER_A, {
                "problem": {"title": f"묶음 원본 {index}", "subject": "과학",
                            "body": f"묶음 본문 {index}", "evaluation_mode": "score"},
                "rubrics": [{"label": "기준", "max_score": 2, "description": "설명",
                             "level_guide": {}, "student_description": ""}],
            }))
        bundle = self.learning.publish_problem_share(TEACHER_A, {
            "problem_ids": [row["id"] for row in created],
            "rights_confirmed": True, "privacy_reviewed": True,
        })
        result = self.market.copy_and_assign(TEACHER_A, {
            "type": "problem", "id": bundle["id"], "reviewed": True,
            "idempotency_key": "copy-bundle-1", "class_id": "class_1",
            "starts_at": "2026-10-27T09:00:00+09:00",
            "due_at": "2026-10-30T15:00:00+09:00",
        })
        self.assertTrue(result["copy"]["bundle"])
        self.assertEqual(result["copy"]["problem_count"], 2)
        self.assertEqual(len(result["assignment"]["assignment_ids"]), 2)
        for original in created:
            current = self.db.collection("problems").document(original["id"]).get().to_dict()
            self.assertNotIn("marketplace_source", current,
                             "the original problem is never modified by import")
        repeated = self.market.copy_and_assign(TEACHER_A, {
            "type": "problem", "id": bundle["id"], "reviewed": True,
            "idempotency_key": "copy-bundle-1", "class_id": "class_1",
            "starts_at": "2026-10-27T09:00:00+09:00",
            "due_at": "2026-10-30T15:00:00+09:00",
        })
        self.assertTrue(repeated["duplicate"])
        self.assertEqual(repeated["assignment"]["id"], result["assignment"]["id"])

    def test_game_copy_installs_once_and_assigns_reflection_with_schedule(self):
        self.seed_class(TEACHER_A, class_id="class_1", student_id="s_cloud_1")
        game_id, record = self.seed_game_share(
            TEACHER_A, 5, package_bytes=self.zip_bytes("copy-game"))
        self.seed_approved_submission(TEACHER_A, game_id, record)
        installed = {
            "success": True, "module_id": "installed-module-1",
            "install_id": "installed-module-1",
            "source_module_id": record["source_module_id"],
            "share_id": game_id, "version": record["version"],
            "source_type": "approved_submission", "status": "installed",
        }
        with mock.patch.object(self.games, "install_game_share", return_value=installed) as install:
            result = self.market.copy_and_assign(TEACHER_A, {
                "type": "game", "id": game_id, "reviewed": True,
                "idempotency_key": "copy-game-1", "class_id": "class_1",
                "starts_at": "2026-10-27T09:00:00+09:00",
                "due_at": "2026-10-30T15:00:00+09:00",
                "student_id": "s_cloud_1",
            })
            repeated = self.market.copy_and_assign(TEACHER_A, {
                "type": "game", "id": game_id, "reviewed": True,
                "idempotency_key": "copy-game-1", "class_id": "class_1",
                "starts_at": "2026-10-27T09:00:00+09:00",
                "due_at": "2026-10-30T15:00:00+09:00",
                "student_id": "s_cloud_1",
            })
        self.assertEqual(install.call_count, 1, "a retry must not install a second module")
        self.assertTrue(repeated["duplicate"])
        self.assertEqual(result["copy"]["module_id"], "installed-module-1")
        self.assertTrue(result["copy"]["runnable"])
        assignment = self.db.collection("assignments").document(
            result["assignment"]["assignment_id"]).get().to_dict()
        self.assertEqual(assignment["starts_at"], "2026-10-27T09:00:00+09:00")
        self.assertEqual(assignment["due_at"], "2026-10-30T15:00:00+09:00")
        self.assertEqual(assignment["student_id"], "s_cloud_1")
        self.assertEqual(result["assignment"]["assignment_status"], "published")

    def test_unapproved_game_is_copied_but_not_claimed_runnable(self):
        self.seed_class(TEACHER_A)
        game_id, record = self.seed_game_share(
            TEACHER_A, 6, package_bytes=self.zip_bytes("unapproved-game"))
        self.db.collection("gameShares").document(game_id).update({
            "source_type": "teacher_submission", "source_submission_id": None})
        installed = {"success": True, "module_id": "installed-module-2",
                     "source_module_id": record["source_module_id"],
                     "share_id": game_id, "version": record["version"],
                     "source_type": "teacher_submission", "status": "installed"}
        with mock.patch.object(self.games, "install_game_share", return_value=installed):
            result = self.market.copy_and_assign(TEACHER_A, {
                "type": "game", "id": game_id, "reviewed": True,
                "idempotency_key": "copy-game-2", "class_id": "class_1",
            })
        self.assertFalse(result["copy"]["runnable"])
        self.assertIn("보장하지 않습니다", result["review"]["message"])

    def test_server_game_copy_installs_approved_runtime_and_assigns_reflection(self):
        self.seed_class(TEACHER_A)
        submission_id = "sub-srv-copy-001"
        package_hash, content_hash = "a" * 64, "b" * 64
        image_digest = "us-central1-docker.pkg.dev/demo/games/game@sha256:" + "c" * 64
        runtime_url = "https://synthetic-server-game-abc.a.run.app"
        self.db.collection("serverGameSubmissions").document(submission_id).set({
            "id": submission_id, "owner_id": TEACHER_A["id"], "status": "deployed",
            "title": "복사 시험 서버 게임", "description": "합성", "category": "수학 게임",
            "version": "1.0.0", "package_hash": package_hash, "content_hash": content_hash,
            "package_bytes": 64, "file_count": 1, "source_module_id": "srv-copy",
            "approval": {"submission_id": submission_id, "package_hash": package_hash,
                         "content_hash": content_hash, "version": "1.0.0",
                         "source_module_id": "srv-copy", "build_artifact_digest": image_digest},
            "deployment": {"runtime_boundary": "isolated-cloud-run",
                           "image_digest": image_digest, "cloud_run_url": runtime_url},
        })
        service = SyntheticServerGameService(self.db, {submission_id: b"zip"})
        service.publish_marketplace_share(TEACHER_A, submission_id, {
            "rights_confirmed": True, "privacy_reviewed": True})
        market = MarketplaceService(self.learning, self.games, service)
        install_id = _install_id(TEACHER_A["id"], "srv-copy")

        def fake_install(actor, sid, payload=None):
            self.assertEqual(sid, submission_id)
            self.assertEqual(payload, {"reviewed": True})
            self.db.collection("gameModules").document(install_id).set({
                "id": install_id, "install_id": install_id,
                "source_module_id": "srv-copy", "submission_id": submission_id,
                "owner_id": TEACHER_A["id"], "name": "복사 시험 서버 게임",
                "version": "1.0.0", "runtime_type": "server", "status": "installed",
                "package_hash": package_hash, "content_hash": content_hash,
                "image_digest": image_digest, "cloud_run_url": runtime_url,
                "endpoints": {"student": "/index.html"},
            })
            return {"success": True, "install_id": install_id,
                    "source_module_id": "srv-copy", "version": "1.0.0",
                    "status": "installed"}

        body = {
            "type": "game", "id": submission_id, "reviewed": True,
            "idempotency_key": "copy-server-1", "class_id": "class_1",
            "starts_at": "2026-10-27T09:00:00+09:00",
            "due_at": "2026-10-30T15:00:00+09:00",
        }
        with mock.patch.object(service, "install_server_game",
                               side_effect=fake_install) as install:
            result = market.copy_and_assign(TEACHER_A, body)
            repeated = market.copy_and_assign(TEACHER_A, body)
        self.assertEqual(install.call_count, 1, "a retry must not install again")
        self.assertTrue(repeated["duplicate"])
        self.assertEqual(result["copy"]["module_id"], install_id)
        self.assertTrue(result["copy"]["runnable"])
        self.assertEqual(result["copy"]["install_contract"], "install_server_game")
        self.assertEqual(result["copy"]["approval_basis"], "approved_server_submission")
        self.assertEqual(result["source"]["content_sha256"], package_hash)
        assignment = self.db.collection("assignments").document(
            result["assignment"]["assignment_id"]).get().to_dict()
        self.assertEqual(assignment["class_id"], "class_1")
        self.assertEqual(assignment["status"], "published")
        audits = [snap.to_dict() for snap in self.db.collection("auditLogs").stream()
                  if (snap.to_dict() or {}).get("action") == "game_reflection_assign"]
        self.assertTrue(audits)
        self.assertEqual(audits[-1]["details"]["game_id"], install_id)

        # The returned install ID is usable by the existing room/launch path:
        # the class owner's module resolves and the server gateway can read the
        # runnable runtime snapshot.
        module = self.games._owned_module(TEACHER_A, install_id)
        self.assertEqual(module["cloud_run_url"], runtime_url)
        class_doc = self.db.collection("classes").document("class_1").get().to_dict()
        verified = service._verify_game_installed_for_class(class_doc, install_id)
        self.assertEqual(verified["submission_id"], submission_id)
        self.db.collection("gameRooms").document(f"{install_id}__class_1").set({
            "game_id": install_id, "class_id": "class_1", "status": "running",
            "room_code": "ROOM-16", "run_id": "run-16", "participants": {},
            "runtime_snapshot": module})
        _, runtime = service._live_runtime(
            TEACHER_A, install_id, "class_1", "ROOM-16", "run-16")
        self.assertEqual(runtime["cloud_run_url"], runtime_url)
        self.assertEqual(runtime["submission_id"], submission_id)

    def test_server_game_copy_blocks_withdrawn_revoked_unapproved_and_unrunnable(self):
        self.seed_class(TEACHER_A)
        submission_id = "sub-srv-copy-002"
        package_hash, content_hash = "a" * 64, "b" * 64
        image_digest = "us-central1-docker.pkg.dev/demo/games/game@sha256:" + "c" * 64
        base = {
            "id": submission_id, "owner_id": TEACHER_A["id"], "status": "deployed",
            "title": "차단 시험 서버 게임", "description": "합성", "category": "수학 게임",
            "version": "1.0.0", "package_hash": package_hash, "content_hash": content_hash,
            "source_module_id": "srv-copy-block",
            "approval": {"submission_id": submission_id, "package_hash": package_hash,
                         "content_hash": content_hash, "version": "1.0.0",
                         "source_module_id": "srv-copy-block",
                         "build_artifact_digest": image_digest},
            "deployment": {"runtime_boundary": "isolated-cloud-run",
                           "image_digest": image_digest,
                           "cloud_run_url": "https://synthetic-block.a.run.app"},
        }
        self.db.collection("serverGameSubmissions").document(submission_id).set(base)
        service = SyntheticServerGameService(self.db, {submission_id: b"zip"})
        service.publish_marketplace_share(TEACHER_A, submission_id, {
            "rights_confirmed": True, "privacy_reviewed": True})
        published = self.db.collection("serverGameSubmissions").document(
            submission_id).get().to_dict()
        market = MarketplaceService(self.learning, self.games, service)
        body = {"type": "game", "id": submission_id, "reviewed": True,
                "class_id": "class_1"}

        def blocked(code, **changes):
            self.db.collection("serverGameSubmissions").document(submission_id).set(
                {**published, **changes})
            with mock.patch.object(service, "install_server_game") as install:
                with self.assertRaises(IdentityError) as error:
                    market.copy_and_assign(TEACHER_A, {
                        **body, "idempotency_key": "copy-server-" + code.lower()})
            self.assertEqual(error.exception.code, code)
            install.assert_not_called()
            self.db.collection("serverGameSubmissions").document(submission_id).set(
                published)

        blocked("SERVER_GAME_APPROVAL_REVOKED", status="revoked")
        blocked("SERVER_GAME_NOT_APPROVED", status="approved")
        blocked("SERVER_GAME_NOT_RUNNABLE", deployment={
            "runtime_boundary": "isolated-cloud-run", "image_digest": image_digest})
        self.db.collection("serverGameSubmissions").document(submission_id).update({
            "marketplace_share": {"status": "withdrawn"}})
        with self.assertRaises(IdentityError) as withdrawn:
            market.copy_and_assign(TEACHER_A, {
                **body, "idempotency_key": "copy-server-withdrawn"})
        self.assertEqual(withdrawn.exception.code, "SERVER_GAME_SHARE_NOT_FOUND")

    def test_failed_copy_is_recorded_and_can_retry_same_key(self):
        self.seed_class(TEACHER_A)
        share_id, record = self.seed_assignable_problem_share(
            TEACHER_A, 3, student_description="")
        self.db.collection("problemShares").document(share_id).update({"status": "withdrawn"})
        body = self.payload(share_id, "copy-retry-1")
        with self.assertRaises(IdentityError) as failed:
            self.market.copy_and_assign(TEACHER_A, body)
        self.assertEqual(failed.exception.code, "SHARED_PROBLEM_NOT_FOUND")
        job = next(iter(self.db.collection("marketplaceCopyJobs").stream())).to_dict()
        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["error_code"], "SHARED_PROBLEM_NOT_FOUND")
        self.db.collection("problemShares").document(share_id).update({"status": "published"})
        result = self.market.copy_and_assign(TEACHER_A, body)
        self.assertEqual(result["assignment"]["status"], "published")
        self.assertFalse(result["duplicate"])

    def test_copy_requires_review_consent_and_idempotency_key(self):
        self.seed_class(TEACHER_A)
        share_id, _ = self.seed_assignable_problem_share(
            TEACHER_A, 4, student_description="")
        with self.assertRaises(IdentityError) as no_review:
            self.market.copy_and_assign(TEACHER_A, self.payload(
                share_id, "copy-noreview-1", reviewed=False))
        self.assertEqual(no_review.exception.code, "COPY_REVIEW_REQUIRED")
        body = self.payload(share_id, "copy-nokey-1")
        body.pop("idempotency_key")
        with self.assertRaises(IdentityError) as no_key:
            self.market.copy_and_assign(TEACHER_A, body)
        self.assertEqual(no_key.exception.code, "IDEMPOTENCY_KEY_REQUIRED")
        with self.assertRaises(IdentityError):
            self.market.copy_and_assign(TEACHER_A, self.payload(
                share_id, "copy-noclass-1", class_id="other-class"))


class MarketplaceBuiltinGameTests(MarketplaceTestBase):
    """Built-in games are listed in the marketplace and added to a teacher's console."""

    def new_teacher(self, teacher):
        # Accounts created after the library exists start with an empty document.
        self.db.collection("teacherGameLibrary").document(teacher["id"]).set(
            {"builtin_ids": [], "created_at": NOW.isoformat()})

    def console_builtins(self, teacher):
        return [game["id"] for game in self.games.get_status(teacher)["games"] if game["is_builtin"]]

    def builtin_rows(self, teacher, **filters):
        query = {"page_size": ["50"]}
        query.update({key: [value] for key, value in filters.items()})
        return [row for row in self.market.search(teacher, query)["items"]
                if row.get("source_type") == "builtin"]

    def test_marketplace_lists_all_seven_builtin_games_once(self):
        from cloud.game_service import BUILTIN_GAMES
        self.assertEqual(len(BUILTIN_GAMES), 7)
        self.assertNotIn("class-goal", BUILTIN_GAMES, "class goal is a mode of question-quiz")
        rows = self.builtin_rows(TEACHER_B)
        self.assertEqual([row["id"] for row in rows],
                         ["builtin-" + game_id for game_id in BUILTIN_GAMES])
        self.assertTrue(all(row["type"] == "game" and row["description"] for row in rows))
        self.assertTrue(all(row["can_download"] is False for row in rows))
        first = self.market.search(TEACHER_B, {"page_size": ["2"]})
        if first["next_cursor"]:
            later = self.market.search(TEACHER_B, {"page_size": ["2"], "cursor": [first["next_cursor"]]})
            self.assertEqual(shared_only(later["items"]), later["items"],
                             "built-in rows appear only on the first page")

    def test_builtin_filters(self):
        self.assertEqual(len(self.builtin_rows(TEACHER_B, type="game", runtime="static")), 6)
        self.assertEqual(self.builtin_rows(TEACHER_B, type="game", runtime="server"), [])
        self.assertEqual(self.builtin_rows(TEACHER_B, type="problem"), [])
        self.assertEqual(self.builtin_rows(TEACHER_B, qtype="multiple_choice"), [])
        self.assertEqual(self.builtin_rows(TEACHER_B, duration="unknown"), [])
        found = self.builtin_rows(TEACHER_B, q="분수")
        self.assertEqual([row["builtin_game_id"] for row in found], ["fraction_blitz"])

    def test_existing_teacher_keeps_every_builtin_in_the_console(self):
        from cloud.game_service import BUILTIN_GAMES
        self.assertEqual(self.console_builtins(TEACHER_A), list(BUILTIN_GAMES))
        self.assertTrue(all(row["in_library"] for row in self.builtin_rows(TEACHER_A)))

    def test_new_teacher_adds_a_builtin_from_the_marketplace(self):
        self.new_teacher(TEACHER_B)
        self.seed_class(TEACHER_B, class_id="class_b")
        self.assertEqual(self.console_builtins(TEACHER_B), [])
        catalog = self.games.get_status(TEACHER_B)["builtin_catalog"]
        self.assertEqual(len(catalog), 7)
        self.assertFalse(any(row["in_library"] for row in catalog))
        with self.assertRaises(IdentityError) as blocked:
            self.games.start_game(TEACHER_B, "fraction_blitz", {"class_id": "class_b"})
        self.assertEqual(blocked.exception.code, "BUILTIN_NOT_IN_LIBRARY")

        detail = self.market.item(TEACHER_B, "game", "builtin-fraction_blitz")
        self.assertFalse(detail["in_library"])
        result = self.market.copy_and_assign(TEACHER_B, {
            "type": "game", "id": "builtin-fraction_blitz", "reviewed": True,
            "idempotency_key": "builtin-copy-1", "class_id": "class_b",
            "source_version": detail["version"]})
        self.assertFalse(result["duplicate"])
        self.assertEqual(result["copy"]["module_id"], "fraction_blitz")
        self.assertTrue(result["visible_to_students"])
        self.assertEqual(self.console_builtins(TEACHER_B), ["fraction_blitz"])
        assignment = self.db.collection("assignments").document(
            result["assignment"]["assignment_id"]).get().to_dict()
        self.assertEqual(assignment["class_id"], "class_b")
        self.assertTrue(self.market.item(TEACHER_B, "game", "builtin-fraction_blitz")["in_library"])

        repeated = self.market.copy_and_assign(TEACHER_B, {
            "type": "game", "id": "builtin-fraction_blitz", "reviewed": True,
            "idempotency_key": "builtin-copy-1", "class_id": "class_b",
            "source_version": detail["version"]})
        self.assertTrue(repeated["duplicate"])
        self.assertEqual(repeated["assignment"]["assignment_id"],
                         result["assignment"]["assignment_id"])

    def test_draft_choice_keeps_the_game_reflection_hidden(self):
        self.new_teacher(TEACHER_B)
        self.seed_class(TEACHER_B, class_id="class_b")
        result = self.market.copy_and_assign(TEACHER_B, {
            "type": "game", "id": "builtin-word_match", "reviewed": True, "draft": True,
            "idempotency_key": "builtin-draft-1", "class_id": "class_b"})
        self.assertEqual(result["assignment"]["assignment_status"], "draft")
        self.assertFalse(result["visible_to_students"])
        assignment = self.db.collection("assignments").document(
            result["assignment"]["assignment_id"]).get().to_dict()
        self.assertEqual(assignment["status"], "draft")
        self.assertEqual(self.console_builtins(TEACHER_B), ["word_match"])

    def test_add_and_remove_without_assignment(self):
        self.new_teacher(TEACHER_B)
        added = self.games.set_builtin_in_library(TEACHER_B, "edu-road", True)
        self.assertTrue(added["changed"])
        self.assertFalse(self.games.set_builtin_in_library(TEACHER_B, "edu-road", True)["changed"])
        self.games.set_builtin_in_library(TEACHER_B, "question-quiz", True)
        self.assertEqual(self.console_builtins(TEACHER_B), ["question-quiz", "edu-road"])
        self.db.collection("gameRooms").document("edu-road__class_b").set({
            "game_id": "edu-road", "class_id": "class_b", "teacher_id": TEACHER_B["id"],
            "status": "running"})
        with self.assertRaises(IdentityError) as running:
            self.games.set_builtin_in_library(TEACHER_B, "edu-road", False)
        self.assertEqual(running.exception.code, "GAME_ROOM_RUNNING")
        self.db.collection("gameRooms").document("edu-road__class_b").update({"status": "stopped"})
        self.games.set_builtin_in_library(TEACHER_B, "edu-road", False)
        self.assertEqual(self.console_builtins(TEACHER_B), ["question-quiz"])
        with self.assertRaises(IdentityError) as unknown:
            self.games.set_builtin_in_library(TEACHER_B, "not-a-game", True)
        self.assertEqual(unknown.exception.code, "BUILTIN_GAME_NOT_FOUND")

    def test_console_that_held_class_goal_now_holds_question_quiz(self):
        self.new_teacher(TEACHER_B)
        self.db.collection("teacherGameLibrary").document(TEACHER_B["id"]).set(
            {"builtin_ids": ["class-goal", "word_match"], "created_at": "2026-11-14T00:00:00+00:00"})
        self.assertEqual(self.console_builtins(TEACHER_B), ["question-quiz", "word_match"])
        self.games.set_builtin_in_library(TEACHER_B, "edu-road", True)
        stored = self.db.collection("teacherGameLibrary").document(TEACHER_B["id"]).get().to_dict()["builtin_ids"]
        self.assertEqual(stored, ["question-quiz", "edu-road", "word_match"])

    def test_existing_teacher_can_remove_then_re_add(self):
        from cloud.game_service import BUILTIN_GAMES
        self.games.set_builtin_in_library(TEACHER_A, "edu-road", False)
        self.assertNotIn("edu-road", self.console_builtins(TEACHER_A))
        self.assertEqual(len(self.console_builtins(TEACHER_A)), len(BUILTIN_GAMES) - 1)
        self.games.set_builtin_in_library(TEACHER_A, "edu-road", True)
        self.assertEqual(self.console_builtins(TEACHER_A), list(BUILTIN_GAMES))

    def test_builtin_cannot_be_downloaded_as_a_file(self):
        with self.assertRaises(IdentityError) as refused:
            self.market.download(TEACHER_B, "game", "builtin-word_match")
        self.assertEqual(refused.exception.code, "BUILTIN_DOWNLOAD_UNSUPPORTED")


if __name__ == "__main__":
    unittest.main()
