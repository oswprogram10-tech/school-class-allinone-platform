"""Synthetic unit tests for game submission visibility and marketplace unification.

Validates the 10 core checklist requirements:
1. Public submission is hidden from marketplace search, detail, and download before review.
2. Static game with public selection is auto-published upon review approval.
3. Private submission is invisible to non-owner teachers in marketplace and submission APIs (404).
4. Server game requires independent review, isolated build, immutable artifact approval, and dedicated deployment before publication/runnable.
5. Published games are discoverable and installable through existing marketplace flows.
6. Switching from private to public requires owner consent and approvals.
7. Withdrawn or rejected materials block new search, detail, and download.
8. Concurrent or repeated publish/withdraw actions are idempotent.
9. Legacy unshared submissions and existing shares preserve their state without unintended exposure.
10. Unauthorized access by non-owner teachers, invalid roles, and tampered version hashes are consistently rejected.
"""

import base64
import copy
import hashlib
import io
import json
import os
import sys
import unittest
from datetime import datetime, timezone
from unittest import mock
import zipfile

# Ensure paths
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_marketplace import (
    MarketplaceTestBase,
    SyntheticServerGameService,
    TEACHER_A,
    TEACHER_B,
    STUDENT,
    NOW,
)
from cloud.game_service import GameService, GAME_PACKAGE_REVIEWER_ENV
from cloud.server_game_service import ServerGameService, REVIEWER_ENV_VAR
from cloud.marketplace import MarketplaceService, shared_game_storage_prefix
from cloud.identity import IdentityError

TEACHER_REVIEWER = {"id": "t_reviewer", "uid": "uid_t_reviewer", "role": "teacher", "name": "검토 교사"}
TEACHER_NON_REVIEWER = {"id": "t_normal", "uid": "uid_t_normal", "role": "teacher", "name": "일반 교사"}


class MockBlob:
    def __init__(self, name, bucket):
        self.name = name
        self.bucket = bucket
        self.generation = bucket.generations.get(name, 1)

    @property
    def size(self):
        return len(self.bucket.files.get(self.name, (b"", None))[0])

    def upload_from_string(self, data, content_type=None, if_generation_match=None):
        if if_generation_match == 0 and self.name in self.bucket.files:
            raise AssertionError("object already exists")
        raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        self.bucket.files[self.name] = (raw, content_type)
        self.bucket.generations[self.name] = self.bucket.generations.get(self.name, 1) + 1
        self.generation = self.bucket.generations[self.name]

    def download_as_bytes(self, if_generation_match=None, raw_download=False):
        if if_generation_match is not None and if_generation_match != self.generation:
            raise AssertionError("generation mismatch")
        if self.name not in self.bucket.files:
            raise KeyError(self.name)
        return self.bucket.files[self.name][0]

    def exists(self):
        return self.name in self.bucket.files

    def reload(self):
        self.generation = self.bucket.generations.get(self.name, 1)

    def delete(self, if_generation_match=None):
        self.bucket.files.pop(self.name, None)
        self.bucket.generations.pop(self.name, None)


class MockBucket:
    def __init__(self, name="test.appspot.com"):
        self.name = name
        self.files = {}
        self.generations = {}

    def blob(self, name):
        return MockBlob(name, self)


def make_static_zip(module_id="test-static-mod", version="1.0.0", title="테스트 게임", body="정적 게임 내용"):
    manifest = {
        "schema_version": "1.0",
        "id": module_id,
        "name": title,
        "version": version,
        "author": "교사 제작자",
        "category": "수학",
        "description": "분수 계산 연습 게임",
        "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
        "endpoints": {"student": "/index.html", "teacher": None},
        "transports": ["http"],
        "permissions": {"scope_required": True, "allowed_roles": ["teacher", "student"]},
        "storage": {"persists_data": False, "backup_supported": False},
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
        zf.writestr("index.html", f"<!doctype html><html><body><h1>{body}</h1></body></html>")
    return buf.getvalue()


def make_server_zip(module_id="quiz-battle-srv", version="1.0.0", title="서버 퀴즈 배틀"):
    manifest = {
        "manifest_version": "1.0",
        "id": module_id,
        "name": title,
        "version": version,
        "category": "수학",
        "description": "실시간 퀴즈 배틀 서버형 게임",
        "author": "교사 제작자",
        "runtime": {
            "type": "server",
            "engine": "node:20",
            "entrypoint": "node server.js",
            "port": 3000,
            "health_path": "/healthz",
        },
        "lockfile": "package-lock.json",
        "endpoints": {"http": "/api", "websocket": "/ws"},
        "resources": {
            "cpu": "1.0",
            "memory": "512Mi",
            "max_concurrency": 80,
            "max_instances": 2,
            "timeout_seconds": 120,
        },
        "permissions": {"network_egress": "none", "storage_access": "read_only"},
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
        zf.writestr("package-lock.json", json.dumps({"name": module_id, "lockfileVersion": 3}))
        zf.writestr("server.js", "const http = require('http'); http.createServer().listen(3000);")
    return buf.getvalue()


class GameVisibilityIntegrationTests(MarketplaceTestBase):
    def setUp(self):
        super().setUp()
        self.bucket = MockBucket()
        self.games.bucket = self.bucket
        self.games.blobs = {}

        # Set up reviewer and normal teachers
        self.db.collection("teachers").document("t_reviewer").set({
            "id": "t_reviewer", "uid": "uid_t_reviewer", "email": "reviewer@school.example", "active": True
        })
        self.db.collection("teachers").document("t_normal").set({
            "id": "t_normal", "uid": "uid_t_normal", "email": "normal@school.example", "active": True
        })

        # TEACHER_A is uid_t_1, TEACHER_B is uid_t_2, TEACHER_REVIEWER is uid_t_reviewer
        combined_reviewers = "uid_t_1,uid_t_2,uid_t_reviewer,t_reviewer"
        os.environ[GAME_PACKAGE_REVIEWER_ENV] = combined_reviewers
        os.environ[REVIEWER_ENV_VAR] = combined_reviewers

        # Server game service mock
        self.server_archives = {}
        self.server_games = SyntheticServerGameService(self.db, self.server_archives)
        self.server_games.bucket = self.bucket
        self.market = MarketplaceService(self.learning, self.games, self.server_games)

    def tearDown(self):
        super().tearDown()
        os.environ.pop(GAME_PACKAGE_REVIEWER_ENV, None)
        os.environ.pop(REVIEWER_ENV_VAR, None)

    # --------------------------------------------------------------------------
    # 1. 공개 선택 제출은 검토 전에는 마켓플레이스 검색·조회·다운로드에서 보이지 않는다.
    # --------------------------------------------------------------------------
    def test_01_public_selection_hidden_from_marketplace_before_review(self):
        zip_bytes = make_static_zip("mod-hide-before-review", title="검토 전 숨김 게임")
        payload = {
            "privacy_confirmed": True,
            "rights_confirmed": True,
            "visibility": "public",
            "package_base64": base64.b64encode(zip_bytes).decode("ascii"),
        }
        submission = self.games.submit_game_package(TEACHER_A, payload)
        sub_id = submission["id"]

        # In submissions, owner sees pending_review and public visibility
        self.assertEqual(submission["status"], "pending_review")
        self.assertEqual(submission["visibility"], "public")
        self.assertFalse(submission["marketplace_shared"])

        # Marketplace search by other teacher returns NOTHING
        res = self.market.search(TEACHER_NON_REVIEWER, {"type": ["game"], "q": ["숨김"]})
        self.assertEqual(len(res["items"]), 0)

        # Marketplace item detail by other teacher raises 404 (does NOT leak existence)
        with self.assertRaises(IdentityError) as err:
            self.market.item(TEACHER_NON_REVIEWER, "game", sub_id)
        self.assertEqual(err.exception.status, 404)

        # Marketplace download by other teacher raises 404
        with self.assertRaises(IdentityError) as err_dl:
            self.market.download(TEACHER_NON_REVIEWER, "game", sub_id)
        self.assertEqual(err_dl.exception.status, 404)

        # Same for server game
        srv_zip = make_server_zip("srv-hide-before-review", title="서버형 검토 전 숨김")
        srv_payload = {
            "privacy_confirmed": True,
            "rights_confirmed": True,
            "visibility": "public",
            "package_base64": base64.b64encode(srv_zip).decode("ascii"),
        }
        srv_sub = self.server_games.submit_server_game(TEACHER_A, srv_payload)
        srv_id = srv_sub["id"]
        self.assertEqual(srv_sub["status"], "pending_review")
        self.assertFalse(srv_sub["marketplace_shared"])

        res_srv = self.market.search(TEACHER_NON_REVIEWER, {"type": ["game"], "q": ["서버형"]})
        self.assertEqual(len(res_srv["items"]), 0)

        with self.assertRaises(IdentityError) as err_srv:
            self.market.item(TEACHER_NON_REVIEWER, "game", srv_id)
        self.assertEqual(err_srv.exception.status, 404)

    # --------------------------------------------------------------------------
    # 2. 정적 게임 공개 선택은 기존 검토 조건을 통과한 후 게시된다.
    # --------------------------------------------------------------------------
    def test_02_static_game_public_auto_publishes_upon_approval(self):
        zip_bytes = make_static_zip("mod-auto-pub", title="자동 공개 게임")
        payload = {
            "privacy_confirmed": True,
            "rights_confirmed": True,
            "visibility": "public",
            "package_base64": base64.b64encode(zip_bytes).decode("ascii"),
        }
        submission = self.games.submit_game_package(TEACHER_A, payload)
        sub_id = submission["id"]

        # Submitter cannot approve own submission even if they hold reviewer role
        with self.assertRaises(IdentityError) as own_err:
            self.games.approve_submission(TEACHER_A, sub_id)
        self.assertEqual(own_err.exception.code, "SUBMISSION_SELF_REVIEW_DENIED")

        # Independent reviewer approves
        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            approved = self.games.approve_submission(TEACHER_REVIEWER, sub_id)

        self.assertEqual(approved["status"], "approved")
        self.assertTrue(approved["marketplace_shared"])
        self.assertIsNotNone(approved["marketplace_share_id"])
        share_id = approved["marketplace_share_id"]

        # Now discoverable in marketplace search
        res = self.market.search(TEACHER_B, {"type": ["game"], "q": ["자동"]})
        self.assertEqual(len(res["items"]), 1)
        self.assertEqual(res["items"][0]["id"], share_id)
        self.assertTrue(res["items"][0]["is_published"])
        self.assertTrue(res["items"][0]["can_download"])
        self.assertTrue(res["items"][0]["can_run"])

    # --------------------------------------------------------------------------
    # 3. 비공개 제출은 소유자 외 교사 계정에서 검색·조회·다운로드되지 않는다.
    # --------------------------------------------------------------------------
    def test_03_private_submission_not_accessible_by_non_owner(self):
        zip_bytes = make_static_zip("mod-private-approved", title="비공개 승인 게임")
        payload = {
            "privacy_confirmed": True,
            "rights_confirmed": False,
            "visibility": "private",
            "package_base64": base64.b64encode(zip_bytes).decode("ascii"),
        }
        submission = self.games.submit_game_package(TEACHER_A, payload)
        sub_id = submission["id"]
        self.assertEqual(submission["visibility"], "private")

        # Independent reviewer approves
        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            approved = self.games.approve_submission(TEACHER_REVIEWER, sub_id)

        self.assertEqual(approved["status"], "approved")
        self.assertFalse(approved["marketplace_shared"])
        self.assertIsNone(approved["marketplace_share_id"])

        # Non-owner teacher search -> 0
        res = self.market.search(TEACHER_NON_REVIEWER, {"type": ["game"], "q": ["비공개"]})
        self.assertEqual(len(res["items"]), 0)

        with self.assertRaises(IdentityError) as market_detail:
            self.market.item(TEACHER_NON_REVIEWER, "game", sub_id)
        self.assertEqual(market_detail.exception.status, 404)
        with self.assertRaises(IdentityError) as market_download:
            self.market.download(TEACHER_NON_REVIEWER, "game", sub_id)
        self.assertEqual(market_download.exception.status, 404)

        # Non-owner teacher get_submission -> 404 (never leak existence)
        with self.assertRaises(IdentityError) as err:
            self.games.get_submission(TEACHER_NON_REVIEWER, sub_id)
        self.assertEqual(err.exception.status, 404)

        # Owner teacher CAN see the submission
        owner_view = self.games.get_submission(TEACHER_A, sub_id)
        self.assertEqual(owner_view["status"], "approved")
        self.assertEqual(owner_view["visibility"], "private")
        self.assertFalse(owner_view["marketplace_shared"])

    # --------------------------------------------------------------------------
    # 4. 서버형 게임은 5단계가 끝나기 전 실행 가능 또는 게시 완료로 보이지 않는다.
    # --------------------------------------------------------------------------
    def test_04_server_game_gated_by_five_steps_before_public_and_runnable(self):
        srv_zip = make_server_zip("srv-quiz-gate", title="서버형 게이트 게임")
        payload = {
            "privacy_confirmed": True,
            "rights_confirmed": True,
            "visibility": "public",
            "package_base64": base64.b64encode(srv_zip).decode("ascii"),
        }
        submission = self.server_games.submit_server_game(TEACHER_A, payload)
        sub_id = submission["id"]
        self.server_archives[sub_id] = srv_zip

        # Step 0: Submitted -> pending_review
        self.assertEqual(submission["status"], "pending_review")
        self.assertFalse(submission["marketplace_shared"])
        self.assertEqual(len(self.market.search(TEACHER_B, {"type": ["game"], "runtime": ["server"]})["items"]), 0)

        # Submitter cannot review own game
        with self.assertRaises(IdentityError):
            self.server_games.review_submission(TEACHER_A, sub_id, {"decision": "approve_for_build"})

        # Step 1: Independent review approval -> pending_build
        self.server_games.review_submission(TEACHER_REVIEWER, sub_id, {"decision": "approve_for_build"})
        sub1 = self.db.collection("serverGameSubmissions").document(sub_id).get().to_dict()
        self.assertEqual(sub1["status"], "pending_build")
        self.assertFalse(sub1.get("marketplace_shared", False))

        # Step 2: Build completion -> built
        image_digest = "us-central1-docker.pkg.dev/demo/games/gate@sha256:" + "d" * 64
        self.db.collection("serverGameSubmissions").document(sub_id).update({
            "status": "built",
            "build": {
                "build_id": "build-001",
                "status": "SUCCESS",
                "build_artifact_digest": image_digest,
                "built_at": NOW.isoformat(),
            }
        })
        sub2 = self.db.collection("serverGameSubmissions").document(sub_id).get().to_dict()
        self.assertEqual(sub2["status"], "built")
        self.assertFalse(sub2.get("marketplace_shared", False))

        # Step 3: Approval of immutable artifact -> approved
        self.server_games.approve_submission(TEACHER_REVIEWER, sub_id)
        sub3 = self.db.collection("serverGameSubmissions").document(sub_id).get().to_dict()
        self.assertEqual(sub3["status"], "approved")
        self.assertFalse(sub3.get("marketplace_shared", False))
        # Not in marketplace yet
        self.assertEqual(len(self.market.search(TEACHER_B, {"type": ["game"], "runtime": ["server"]})["items"]), 0)

        # Step 3b: Verify unconfigured/disabled deployment fails closed with reason
        self.server_games._is_server_games_enabled = lambda: False
        with self.assertRaises(IdentityError) as dis_err:
            self.server_games.deploy_submission(TEACHER_REVIEWER, sub_id)
        self.assertEqual(dis_err.exception.code, "SERVER_GAMES_DISABLED")
        self.assertIn("비활성화", str(dis_err.exception))

        self.server_games._is_server_games_enabled = lambda: True
        self.server_games.cloud_client = None
        with self.assertRaises(IdentityError) as cli_err:
            self.server_games.deploy_submission(TEACHER_REVIEWER, sub_id)
        self.assertEqual(cli_err.exception.code, "DEPLOYMENT_CLIENT_NOT_CONFIGURED")
        self.assertIn("cloud_client", str(cli_err.exception))

        # Before deployment, publishing attempt is rejected
        with self.assertRaises(IdentityError) as not_dep_err:
            self.server_games.publish_marketplace_share(TEACHER_A, sub_id, {
                "rights_confirmed": True, "privacy_reviewed": True
            })
        self.assertEqual(not_dep_err.exception.code, "SERVER_GAME_NOT_DEPLOYED")

        # Step 4: Deploy to isolated runtime -> deployed
        self.server_games._is_server_games_enabled = lambda: True
        self.server_games.cloud_client = object()
        self.server_games._deploy_runtime = lambda doc, owner, ref=None, wait=True: {
            "runtime_boundary": "isolated-cloud-run",
            "image_digest": image_digest,
            "cloud_run_url": "https://gate.a.run.app",
        }
        self.server_games.deploy_submission(TEACHER_REVIEWER, sub_id)
        sub4 = self.db.collection("serverGameSubmissions").document(sub_id).get().to_dict()
        self.assertEqual(sub4["status"], "deployed")

        # Step 5: Since public was selected, it is now auto-published!
        self.assertTrue(sub4.get("marketplace_shared"))
        items = self.market.search(TEACHER_B, {"type": ["game"], "runtime": ["server"]})["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], sub_id)
        self.assertTrue(items[0]["is_published"])
        self.assertTrue(items[0]["can_download"])
        # Server game distinguishes marketplace file download from online room execution
        self.assertFalse(items[0]["can_run"])
        self.assertIsNotNone(items[0]["not_ready_reason"])

    # --------------------------------------------------------------------------
    # 5. 공개 게시 후 기존 마켓플레이스에서 자료를 찾고, 허용된 파일·설치 흐름을 이용할 수 있다.
    # --------------------------------------------------------------------------
    def test_05_published_game_findable_and_installable(self):
        zip_bytes = make_static_zip("mod-find-install", title="설치 가능 공개 게임")
        payload = {
            "privacy_confirmed": True,
            "rights_confirmed": True,
            "visibility": "public",
            "package_base64": base64.b64encode(zip_bytes).decode("ascii"),
        }
        submission = self.games.submit_game_package(TEACHER_A, payload)
        sub_id = submission["id"]

        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            approved = self.games.approve_submission(TEACHER_REVIEWER, sub_id)
        share_id = approved["marketplace_share_id"]

        # Search
        res = self.market.search(TEACHER_B, {"type": ["game"], "q": ["설치"]})
        self.assertEqual(len(res["items"]), 1)

        # Item detail
        item = self.market.item(TEACHER_B, "game", share_id)
        self.assertEqual(item["id"], share_id)
        self.assertTrue(item["is_published"])
        self.assertTrue(item["can_download"])
        self.assertTrue(item["can_run"])

        # Download
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            dl = self.market.download(TEACHER_B, "game", share_id)
        self.assertEqual(dl["sha256"], approved["package_hash"])

        # Install
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            install = self.games.install_game_share(TEACHER_B, share_id, {"reviewed": True})
        self.assertTrue(install["success"])
        self.assertEqual(install["source_module_id"], "mod-find-install")

        # Copy and assign to Teacher B's class
        self.seed_class(TEACHER_B, class_id="class_b_static", student_id="s_b_static_1")
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            copy_res = self.market.copy_and_assign(TEACHER_B, {
                "type": "game",
                "id": share_id,
                "reviewed": True,
                "idempotency_key": "copy-static-tb-1",
                "class_id": "class_b_static",
                "starts_at": "2026-10-31T09:00:00+09:00",
                "due_at": "2026-11-05T18:00:00+09:00",
                "student_id": "s_b_static_1",
            })
        self.assertEqual(copy_res["copy"]["status"], "installed")
        self.assertTrue(copy_res["copy"]["runnable"])
        self.assertEqual(copy_res["assignment"]["assignment_status"], "published")
        self.assertTrue(copy_res["visible_to_students"],
                        "a published game reflection must not be reported as a draft")
        self.assertEqual(copy_res["assignment"]["class_id"], "class_b_static")

    # --------------------------------------------------------------------------
    # 6. 비공개에서 공개로 바꿀 때 소유자 동의와 필요한 검토가 적용된다.
    # --------------------------------------------------------------------------
    def test_06_switching_private_to_public_requires_owner_consent_and_approval(self):
        zip_bytes = make_static_zip("mod-switch-pub", title="비공개에서 공개 전환 게임")
        submission = self.games.submit_game_package(TEACHER_A, {
            "privacy_confirmed": True,
            "visibility": "private",
            "package_base64": base64.b64encode(zip_bytes).decode("ascii"),
        })
        sub_id = submission["id"]

        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            self.games.approve_submission(TEACHER_REVIEWER, sub_id)

        # Non-owner cannot publish
        with self.assertRaises(IdentityError) as non_owner_err:
            self.games.publish_game_share(TEACHER_B, {
                "submission_id": sub_id, "rights_confirmed": True, "privacy_reviewed": True
            })
        self.assertEqual(non_owner_err.exception.status, 403)

        # Submitter without rights confirmation -> rejected
        with self.assertRaises(IdentityError) as no_rights_err:
            self.games.publish_game_share(TEACHER_A, {
                "submission_id": sub_id, "rights_confirmed": False, "privacy_reviewed": True
            })
        self.assertIn(no_rights_err.exception.code, ("RIGHTS_CONFIRMATION_REQUIRED", "SHARE_REVIEW_REQUIRED"))

        # Submitter with rights confirmation -> published!
        result = self.games.publish_game_share(TEACHER_A, {
            "submission_id": sub_id,
            "rights_confirmed": True,
            "privacy_reviewed": True,
            "description": "교사 공유 분수 게임",
        })
        self.assertEqual(result["status"], "published")
        share_id = result["id"]

        # Now searchable in marketplace
        res = self.market.search(TEACHER_B, {"type": ["game"], "q": ["분수"]})
        shared = [item for item in res["items"] if item.get("source_type") != "builtin"]
        self.assertEqual(len(shared), 1)

    # --------------------------------------------------------------------------
    # 7. 게시 철회, 배포 철회, 거절된 자료는 새 조회·다운로드가 차단된다.
    # --------------------------------------------------------------------------
    def test_07_withdrawn_or_rejected_blocks_new_search_and_download(self):
        zip_bytes = make_static_zip("mod-withdraw-test", title="철회 테스트 게임")
        submission = self.games.submit_game_package(TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public",
            "package_base64": base64.b64encode(zip_bytes).decode("ascii"),
        })
        sub_id = submission["id"]

        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            approved = self.games.approve_submission(TEACHER_REVIEWER, sub_id)
        share_id = approved["marketplace_share_id"]

        # Confirm it is published first
        self.assertEqual(len(self.market.search(TEACHER_B, {"type": ["game"], "q": ["철회"]})["items"]), 1)

        # Submitter withdraws publication
        with_res = self.games.withdraw_game_share(TEACHER_A, {"share_id": share_id})
        self.assertEqual(with_res["status"], "withdrawn")

        # New search returns 0
        self.assertEqual(len(self.market.search(TEACHER_B, {"type": ["game"], "q": ["철회"]})["items"]), 0)

        # New detail raises 404
        with self.assertRaises(IdentityError) as item_err:
            self.market.item(TEACHER_B, "game", share_id)
        self.assertEqual(item_err.exception.status, 404)

        # New download raises 404
        with self.assertRaises(IdentityError) as dl_err:
            with mock.patch("google.cloud.firestore.transactional", passthrough):
                self.market.download(TEACHER_B, "game", share_id)
        self.assertEqual(dl_err.exception.status, 404)

        # Rejection test: Rejected submission is never published
        rej_zip = make_static_zip("mod-rej", title="거절 게임")
        rej_sub = self.games.submit_game_package(TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public",
            "package_base64": base64.b64encode(rej_zip).decode("ascii"),
        })
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            self.games.reject_submission(TEACHER_REVIEWER, rej_sub["id"], {"reason": "보안 위반"})
        self.assertEqual(len(self.market.search(TEACHER_B, {"type": ["game"], "q": ["거절"]})["items"]), 0)

    # --------------------------------------------------------------------------
    # 8. 동시 게시·재시도에도 중복 목록 항목이 생기지 않는다.
    # --------------------------------------------------------------------------
    def test_08_concurrent_repeated_publish_withdraw_is_idempotent(self):
        zip_bytes = make_static_zip("mod-idempotent", title="멱등성 테스트 게임")
        submission = self.games.submit_game_package(TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public",
            "package_base64": base64.b64encode(zip_bytes).decode("ascii"),
        })
        sub_id = submission["id"]

        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            approved = self.games.approve_submission(TEACHER_REVIEWER, sub_id)
        share_id = approved["marketplace_share_id"]

        # Call publish again on the same submission ID
        rep1 = self.games.publish_game_share(TEACHER_A, {
            "submission_id": sub_id, "rights_confirmed": True, "privacy_reviewed": True
        })
        rep2 = self.games.publish_game_share(TEACHER_A, {
            "submission_id": sub_id, "rights_confirmed": True, "privacy_reviewed": True
        })
        self.assertEqual(rep1["id"], share_id)
        self.assertEqual(rep2["id"], share_id)

        # Count shares in db: exactly 1
        shares = list(self.db.collection("gameShares").where("source_submission_id", "==", sub_id).stream())
        self.assertEqual(len(shares), 1)

        # Withdraw multiple times
        w1 = self.games.withdraw_game_share(TEACHER_A, {"share_id": share_id})
        w2 = self.games.withdraw_game_share(TEACHER_A, {"share_id": share_id})
        self.assertEqual(w1["status"], "withdrawn")
        self.assertEqual(w2["status"], "withdrawn")

    # --------------------------------------------------------------------------
    # 9. 기존에 공개된 자료와 미공개 제출 자료의 공개 상태가 의도치 않게 변경되지 않는다.
    # --------------------------------------------------------------------------
    def test_09_legacy_unshared_submissions_and_shares_preserve_state(self):
        # Existing legacy share (already published before this feature)
        share_id, record = self.seed_game_share(TEACHER_A, 999, published=True)
        self.seed_approved_submission(TEACHER_A, share_id, record)

        # Legacy published share remains discoverable
        res = self.market.search(TEACHER_B, {"type": ["game"]})
        found_ids = [item["id"] for item in res["items"]]
        self.assertIn(share_id, found_ids)

        # Legacy submission without visibility or marketplace_shared field
        legacy_sub_id = "legacy_sub_unshared"
        self.db.collection("gameSubmissions").document(legacy_sub_id).set({
            "id": legacy_sub_id, "owner_id": TEACHER_A["id"], "status": "approved",
            "source_module_id": "legacy-sub-mod", "title": "레거시 미공개 제출",
            "package_hash": "e" * 64, "content_hash": "e" * 64, "version": "1.0.0",
        })
        # Inspecting submission view defaults to private
        view = self.games.get_submission(TEACHER_A, legacy_sub_id)
        self.assertEqual(view["visibility"], "private")
        self.assertFalse(view["marketplace_shared"])

        # Never exposed in marketplace search
        res_unshared = self.market.search(TEACHER_B, {"type": ["game"], "q": ["레거시 미공개"]})
        self.assertEqual(len(res_unshared["items"]), 0)

    # --------------------------------------------------------------------------
    # 10. 비소유 교사의 비공개 접근, 잘못된 세션·역할, 변조된 버전 해시가 거부된다.
    # --------------------------------------------------------------------------
    def test_10_unauthorized_non_owner_invalid_session_tampered_hash_rejected(self):
        # 1. Student access rejected
        with self.assertRaises(IdentityError) as student_err:
            self.market.search(STUDENT, {"type": ["game"]})
        self.assertEqual(student_err.exception.status, 403)

        # 2. Non-owner non-reviewer teacher access to another teacher's submission returns 404 (does NOT leak existence)
        zip_bytes = make_static_zip("mod-auth-test")
        submission = self.games.submit_game_package(TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": False, "visibility": "private",
            "package_base64": base64.b64encode(zip_bytes).decode("ascii"),
        })
        with self.assertRaises(IdentityError) as non_owner_err:
            self.games.get_submission(TEACHER_NON_REVIEWER, submission["id"])
        self.assertEqual(non_owner_err.exception.status, 404)

        # 3. Tampered version hash on download rejected
        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            approved = self.games.approve_submission(TEACHER_REVIEWER, submission["id"])
        # Publish it
        share = self.games.publish_game_share(TEACHER_A, {
            "submission_id": submission["id"], "rights_confirmed": True, "privacy_reviewed": True
        })
        share_id = share["id"]
        package_hash = approved["package_hash"]
        # Tamper package hash in blob storage
        prefix = shared_game_storage_prefix(share_id, package_hash)
        self.bucket.files[prefix + "__package.zip"] = (b"corrupted-bytes", "application/zip")
        self.bucket.files[prefix + "package.zip"] = (b"corrupted-bytes", "application/zip")

        with self.assertRaises(IdentityError) as tamper_err:
            with mock.patch("google.cloud.firestore.transactional", passthrough):
                self.market.download(TEACHER_B, "game", share_id)
        self.assertIn(tamper_err.exception.code, ("SHARED_GAME_INVALID", "SHARED_GAME_TAMPERED", "PACKAGE_HASH_MISMATCH"))



    # --------------------------------------------------------------------------
    # 11. 게시 철회 후 다시 게시할 때 withdrawn_at이 정리되고 게시 완료 상태로 복귀한다.
    # --------------------------------------------------------------------------
    def test_11_republish_clears_withdrawn_state_for_static_and_server_games(self):
        # --- Static Game ---
        zip_bytes = make_static_zip("mod-repub", title="정적 재게시 테스트")
        sub = self.games.submit_game_package(TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public",
            "package_base64": base64.b64encode(zip_bytes).decode("ascii"),
        })
        sub_id = sub["id"]
        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            approved = self.games.approve_submission(TEACHER_REVIEWER, sub_id)
        share_id = approved["marketplace_share_id"]

        # 1. Withdraw static game
        self.games.withdraw_game_share(TEACHER_A, {"share_id": share_id})
        view_withdrawn = self.games.get_submission(TEACHER_A, sub_id)
        self.assertFalse(view_withdrawn["marketplace_shared"])
        self.assertIsNotNone(view_withdrawn["withdrawn_at"])

        # 2. Re-publish static game
        self.games.publish_game_share(TEACHER_A, {
            "submission_id": sub_id, "rights_confirmed": True, "privacy_reviewed": True
        })
        view_repub = self.games.get_submission(TEACHER_A, sub_id)
        self.assertTrue(view_repub["marketplace_shared"])
        self.assertIsNone(view_repub["withdrawn_at"], "re-publish must clear withdrawn_at on submission")

        # --- Server Game ---
        srv_zip = make_server_zip("srv-repub", title="서버형 재게시 테스트")
        srv_sub = self.server_games.submit_server_game(TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public",
            "package_base64": base64.b64encode(srv_zip).decode("ascii"),
        })
        srv_id = srv_sub["id"]
        self.server_archives[srv_id] = srv_zip
        self.server_games.review_submission(TEACHER_REVIEWER, srv_id, {"decision": "approve_for_build"})
        image_digest = "us-central1-docker.pkg.dev/demo/games/repub@sha256:" + "e" * 64
        self.db.collection("serverGameSubmissions").document(srv_id).update({
            "status": "built",
            "build": {"build_id": "b-repub", "status": "SUCCESS", "build_artifact_digest": image_digest, "built_at": NOW.isoformat()}
        })
        self.server_games.approve_submission(TEACHER_REVIEWER, srv_id)
        self.server_games._is_server_games_enabled = lambda: True
        self.server_games.cloud_client = object()
        self.server_games._deploy_runtime = lambda doc, owner, ref=None, wait=True: {
            "runtime_boundary": "isolated-cloud-run", "image_digest": image_digest, "cloud_run_url": "https://repub.a.run.app"
        }
        self.server_games.deploy_submission(TEACHER_REVIEWER, srv_id)

        # 1. Withdraw server game
        self.server_games.withdraw_marketplace_share(TEACHER_A, srv_id)
        srv_view_withdrawn = self.server_games.get_submission(TEACHER_A, srv_id)
        self.assertFalse(srv_view_withdrawn["marketplace_shared"])
        self.assertIsNotNone(srv_view_withdrawn["withdrawn_at"])

        # 2. Re-publish server game
        self.server_games.publish_marketplace_share(TEACHER_A, srv_id, {
            "rights_confirmed": True, "privacy_reviewed": True
        })
        srv_view_repub = self.server_games.get_submission(TEACHER_A, srv_id)
        self.assertTrue(srv_view_repub["marketplace_shared"])
        self.assertIsNone(srv_view_repub["withdrawn_at"], "server re-publish must clear withdrawn_at")

    # --------------------------------------------------------------------------
    # 12. 서버형 게임의 마켓플레이스 안내 문구가 실제 상태와 일치한다.
    # --------------------------------------------------------------------------
    def test_12_server_game_guidance_text_accurately_reflects_post_deploy_status(self):
        srv_zip = make_server_zip("srv-guidance", title="서버형 안내 문구 테스트")
        srv_sub = self.server_games.submit_server_game(TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public",
            "package_base64": base64.b64encode(srv_zip).decode("ascii"),
        })
        srv_id = srv_sub["id"]
        self.server_archives[srv_id] = srv_zip
        self.server_games.review_submission(TEACHER_REVIEWER, srv_id, {"decision": "approve_for_build"})
        image_digest = "us-central1-docker.pkg.dev/demo/games/guidance@sha256:" + "f" * 64
        self.db.collection("serverGameSubmissions").document(srv_id).update({
            "status": "built",
            "build": {"build_id": "b-guide", "status": "SUCCESS", "build_artifact_digest": image_digest, "built_at": NOW.isoformat()}
        })
        self.server_games.approve_submission(TEACHER_REVIEWER, srv_id)
        self.server_games._is_server_games_enabled = lambda: True
        self.server_games.cloud_client = object()
        self.server_games._deploy_runtime = lambda doc, owner, ref=None, wait=True: {
            "runtime_boundary": "isolated-cloud-run", "image_digest": image_digest, "cloud_run_url": "https://guide.a.run.app"
        }
        self.server_games.deploy_submission(TEACHER_REVIEWER, srv_id)

        # Search row
        search_res = self.market.search(TEACHER_B, {"type": ["game"], "runtime": ["server"], "q": ["안내 문구"]})
        self.assertEqual(len(search_res["items"]), 1)
        row = search_res["items"][0]
        self.assertEqual(row["not_ready_reason"], "게임 관제실에서 학급에 설치한 뒤 실행 가능")

        # Item detail
        detail = self.market.item(TEACHER_B, "game", srv_id)
        self.assertEqual(detail["not_ready_reason"], "게임 관제실에서 학급에 설치한 뒤 실행 가능")


    # --------------------------------------------------------------------------
    # 13. 서버형 게임 전체 흐름: 제출 -> 검토 -> 빌드 -> 승인 -> 배포 -> 마켓플레이스 검색 ->
    #     상세 안내 확인 -> 파일 다운로드 -> 학급 설치 및 배정 -> 게임 관제실 실행 -> 철회 및 재게시
    # --------------------------------------------------------------------------
    def test_13_server_game_e2e_marketplace_install_assign_and_launch(self):
        srv_zip = make_server_zip("srv-e2e-full", title="서버형 E2E 전체 흐름 게임")
        payload = {
            "privacy_confirmed": True,
            "rights_confirmed": True,
            "visibility": "public",
            "package_base64": base64.b64encode(srv_zip).decode("ascii"),
        }
        sub = self.server_games.submit_server_game(TEACHER_A, payload)
        sub_id = sub["id"]
        self.server_archives[sub_id] = srv_zip

        # 1. Submission is hidden from Teacher B
        self.assertEqual(len(self.market.search(TEACHER_B, {"type": ["game"], "q": ["E2E"]})["items"]), 0)
        with self.assertRaises(IdentityError) as pre_detail_err:
            self.market.item(TEACHER_B, "game", sub_id)
        self.assertEqual(pre_detail_err.exception.status, 404)

        # 2. Reviewer approves for build
        self.server_games.review_submission(TEACHER_REVIEWER, sub_id, {"decision": "approve_for_build"})

        # 3. Build completes with container digest
        image_digest = "us-central1-docker.pkg.dev/demo/games/e2e-full@sha256:" + "9" * 64
        self.db.collection("serverGameSubmissions").document(sub_id).update({
            "status": "built",
            "build": {
                "build_id": "b-e2e-full",
                "status": "SUCCESS",
                "build_artifact_digest": image_digest,
                "built_at": NOW.isoformat(),
            }
        })

        # 4. Reviewer approves immutable artifact
        self.server_games.approve_submission(TEACHER_REVIEWER, sub_id)

        # 5. Operator deploys to isolated Cloud Run runtime
        self.server_games._is_server_games_enabled = lambda: True
        self.server_games.cloud_client = object()
        runtime_url = "https://e2e-full.a.run.app"
        self.server_games._deploy_runtime = lambda doc, owner, ref=None, wait=True: {
            "runtime_boundary": "isolated-cloud-run",
            "image_digest": image_digest,
            "cloud_run_url": runtime_url,
            "owner_id": owner,
        }
        self.server_games.deploy_submission(TEACHER_REVIEWER, sub_id)

        passthrough = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])

        # 6. Auto-published: Teacher B searches and finds it
        search_res = self.market.search(TEACHER_B, {"type": ["game"], "runtime": ["server"], "q": ["E2E"]})
        self.assertEqual(len(search_res["items"]), 1)
        row = search_res["items"][0]
        self.assertEqual(row["id"], sub_id)
        self.assertTrue(row["is_published"])
        self.assertTrue(row["can_download"])
        self.assertFalse(row["can_run"])
        self.assertEqual(row["not_ready_reason"], "게임 관제실에서 학급에 설치한 뒤 실행 가능")

        # 7. Teacher B views detail
        detail = self.market.item(TEACHER_B, "game", sub_id)
        self.assertEqual(detail["id"], sub_id)
        self.assertTrue(detail["can_download"])
        self.assertFalse(detail["can_run"])
        self.assertEqual(detail["not_ready_reason"], "게임 관제실에서 학급에 설치한 뒤 실행 가능")

        # 8. Teacher B downloads package ZIP
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            dl = self.market.download(TEACHER_B, "game", sub_id)
        self.assertEqual(dl["data"], srv_zip)

        # 9. Teacher B copies and assigns to class
        self.seed_class(TEACHER_B, class_id="class_tb_srv_e2e", student_id="s_tb_srv_e2e_1")
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            copy_res = self.market.copy_and_assign(TEACHER_B, {
                "type": "game",
                "id": sub_id,
                "reviewed": True,
                "idempotency_key": "copy-srv-tb-e2e",
                "class_id": "class_tb_srv_e2e",
                "starts_at": "2026-10-31T09:00:00+09:00",
                "due_at": "2026-11-05T18:00:00+09:00",
            })
        self.assertEqual(copy_res["copy"]["status"], "installed")
        self.assertTrue(copy_res["copy"]["runnable"])
        self.assertEqual(copy_res["copy"]["install_contract"], "install_server_game")
        install_id = copy_res["copy"]["module_id"]

        # 10. Teacher B starts game room in game console
        module = self.games._owned_module(TEACHER_B, install_id)
        self.db.collection("gameRooms").document(f"{install_id}__class_tb_srv_e2e").set({
            "game_id": install_id,
            "class_id": "class_tb_srv_e2e",
            "status": "running",
            "room_code": "ROOM-TB-E2E",
            "run_id": "run-tb-e2e",
            "participants": {},
            "runtime_snapshot": module,
        })

        # 11. Teacher B can request session ticket and exchange at gateway
        os.environ["THINKGROW_GAME_SESSION_SECRET"] = "a-very-long-secret-key-at-least-16-bytes"
        os.environ["THINKGROW_ENGINE_ORIGIN"] = "https://gateway.run.app"
        ticket = self.server_games.issue_game_session_ticket(TEACHER_B, install_id, {
            "class_id": "class_tb_srv_e2e",
            "room_code": "ROOM-TB-E2E",
            "run_id": "run-tb-e2e",
        })
        self.assertIn("ticket", ticket)
        session = self.server_games.exchange_gateway_ticket({"ticket": ticket["ticket"]})
        self.assertIsNotNone(session["session_id"])

        # 12. Teacher A withdraws publication
        self.server_games.withdraw_marketplace_share(TEACHER_A, sub_id)

        # 13. Submitter view reflects withdrawal
        view_withdrawn = self.server_games.get_submission(TEACHER_A, sub_id)
        self.assertFalse(view_withdrawn["marketplace_shared"])
        self.assertIsNotNone(view_withdrawn["withdrawn_at"])

        # 14. Teacher B search/detail/download/copy_and_assign blocked fail-closed
        self.assertEqual(len(self.market.search(TEACHER_B, {"type": ["game"], "q": ["E2E"]})["items"]), 0)
        with self.assertRaises(IdentityError) as w_item_err:
            self.market.item(TEACHER_B, "game", sub_id)
        self.assertEqual(w_item_err.exception.status, 404)

        with self.assertRaises(IdentityError) as w_dl_err:
            with mock.patch("google.cloud.firestore.transactional", passthrough):
                self.market.download(TEACHER_B, "game", sub_id)
        self.assertEqual(w_dl_err.exception.status, 404)

        with self.assertRaises(IdentityError) as w_copy_err:
            with mock.patch("google.cloud.firestore.transactional", passthrough):
                self.market.copy_and_assign(TEACHER_B, {
                    "type": "game",
                    "id": sub_id,
                    "reviewed": True,
                    "idempotency_key": "copy-srv-tb-w",
                    "class_id": "class_tb_srv_e2e",
                    "starts_at": "2026-10-31T09:00:00+09:00",
                    "due_at": "2026-11-05T18:00:00+09:00",
                })
        self.assertEqual(w_copy_err.exception.code, "SERVER_GAME_SHARE_NOT_FOUND")

        # 15. Teacher A re-publishes
        self.server_games.publish_marketplace_share(TEACHER_A, sub_id, {
            "rights_confirmed": True,
            "privacy_reviewed": True,
        })
        view_repub = self.server_games.get_submission(TEACHER_A, sub_id)
        self.assertTrue(view_repub["marketplace_shared"])
        self.assertIsNone(view_repub["withdrawn_at"])

        # 16. Teacher B can search and download again
        repub_items = self.market.search(TEACHER_B, {"type": ["game"], "q": ["E2E"]})["items"]
        self.assertEqual(len(repub_items), 1)
        with mock.patch("google.cloud.firestore.transactional", passthrough):
            repub_dl = self.market.download(TEACHER_B, "game", sub_id)
        self.assertEqual(repub_dl["data"], srv_zip)

    # --------------------------------------------------------------------------
    # 14. 공개 범위를 생략한 신규 제출은 정적·서버형 모두 비공개로 생성된다.
    # --------------------------------------------------------------------------
    def test_14_visibility_defaults_to_private_for_both_submission_types(self):
        static_zip = make_static_zip("mod-private-default", title="기본 비공개 정적 게임")
        static = self.games.submit_game_package(TEACHER_A, {
            "privacy_confirmed": True,
            "rights_confirmed": True,
            "package_base64": base64.b64encode(static_zip).decode("ascii"),
        })
        self.assertEqual(static["visibility"], "private")
        self.assertFalse(static["marketplace_shared"])

        server_zip = make_server_zip("srv-private-default", title="기본 비공개 서버형 게임")
        server = self.server_games.submit_server_game(TEACHER_A, {
            "privacy_confirmed": True,
            "rights_confirmed": True,
            "package_base64": base64.b64encode(server_zip).decode("ascii"),
        })
        self.assertEqual(server["visibility"], "private")
        self.assertFalse(server["marketplace_shared"])

    # --------------------------------------------------------------------------
    # 15. 비공개 서버형 제출은 ID 직접 입력으로 타 교사가 설치할 수 없다.
    # --------------------------------------------------------------------------
    def test_15_private_server_submission_direct_install_is_owner_only(self):
        submission_id = "srv-private-direct-install"
        image_digest = "us-central1-docker.pkg.dev/demo/games/private@sha256:" + "a" * 64
        self.db.collection("serverGameSubmissions").document(submission_id).set({
            "id": submission_id,
            "owner_id": TEACHER_A["id"],
            "status": "deployed",
            "visibility": "private",
            "rights_confirmed": False,
            "marketplace_shared": False,
            "source_module_id": "private-server-game",
            "version": "1.0.0",
            "package_hash": "b" * 64,
            "content_hash": "c" * 64,
            "manifest": {"endpoints": {}, "permissions": {}},
            "approval": {
                "submission_id": submission_id,
                "package_hash": "b" * 64,
                "content_hash": "c" * 64,
                "version": "1.0.0",
                "source_module_id": "private-server-game",
                "build_artifact_digest": image_digest,
            },
            "deployment": {
                "runtime_boundary": "isolated-cloud-run",
                "image_digest": image_digest,
                "owner_id": TEACHER_A["id"],
            },
        })

        with self.assertRaises(IdentityError) as blocked:
            self.server_games.install_server_game(TEACHER_B, submission_id, {})
        self.assertEqual(blocked.exception.status, 404)
        installed = self.server_games.install_server_game(TEACHER_A, submission_id, {})
        self.assertEqual(installed["status"], "installed")

    # --------------------------------------------------------------------------
    # 16. 명시적으로 비공개인 서버 기록은 낡은 공개 표시가 남아도 목록에 나오지 않는다.
    # --------------------------------------------------------------------------
    def test_16_private_server_record_fails_closed_when_share_marker_is_stale(self):
        submission_id = "srv-private-stale-share"
        image_digest = "us-central1-docker.pkg.dev/demo/games/stale@sha256:" + "d" * 64
        self.db.collection("serverGameSubmissions").document(submission_id).set({
            "id": submission_id,
            "owner_id": TEACHER_A["id"],
            "status": "deployed",
            "visibility": "private",
            "rights_confirmed": False,
            "marketplace_shared": True,
            "marketplace_published_at": NOW.isoformat(),
            "package_hash": "e" * 64,
            "content_hash": "f" * 64,
            "version": "1.0.0",
            "source_module_id": "stale-private-server",
            "approval": {
                "submission_id": submission_id,
                "package_hash": "e" * 64,
                "content_hash": "f" * 64,
                "version": "1.0.0",
                "source_module_id": "stale-private-server",
                "build_artifact_digest": image_digest,
            },
            "deployment": {
                "runtime_boundary": "isolated-cloud-run",
                "image_digest": image_digest,
            },
            "marketplace_share": {
                "status": "published",
                "package_hash": "e" * 64,
                "content_hash": "f" * 64,
                "version": "1.0.0",
            },
        })
        self.assertFalse(self.server_games._marketplace_share_is_current(
            self.db.collection("serverGameSubmissions").document(submission_id).get().to_dict()))
        self.assertEqual(len(self.market.search(TEACHER_B, {
            "type": ["game"], "q": ["stale-private-server"]
        })["items"]), 0)
        with self.assertRaises(IdentityError):
            self.server_games.marketplace_share_record(TEACHER_B, submission_id)

    # --------------------------------------------------------------------------
    # 17. 공개 범위는 공유 권리 확인 없이 제출할 수 없다.
    # --------------------------------------------------------------------------
    def test_17_public_submission_requires_rights_acknowledgement(self):
        static_zip = make_static_zip("mod-public-without-rights")
        with self.assertRaises(IdentityError) as static_err:
            self.games.submit_game_package(TEACHER_A, {
                "privacy_confirmed": True,
                "visibility": "public",
                "rights_confirmed": False,
                "package_base64": base64.b64encode(static_zip).decode("ascii"),
            })
        self.assertEqual(static_err.exception.code, "SUBMISSION_RIGHTS_REQUIRED")

        server_zip = make_server_zip("srv-public-without-rights")
        with self.assertRaises(IdentityError) as server_err:
            self.server_games.submit_server_game(TEACHER_A, {
                "privacy_confirmed": True,
                "visibility": "public",
                "rights_confirmed": False,
                "package_base64": base64.b64encode(server_zip).decode("ascii"),
            })
        self.assertEqual(server_err.exception.code, "SUBMISSION_RIGHTS_REQUIRED")


if __name__ == "__main__":
    unittest.main()
