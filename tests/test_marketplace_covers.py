"""MKCOVER: marketplace cover pictures for the four kinds (server side).

Synthetic data only. No emulator, network or production data.
"""
import base64
import json
import logging
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT, ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from cloud import backup_scope  # noqa: E402
from cloud import marketplace_covers as C  # noqa: E402
from cloud import marketplace_popular as P  # noqa: E402
from cloud.class_materials import ClassMaterialsService  # noqa: E402
from cloud.game_service import BUILTIN_GAMES, GAME_PACKAGE_REVIEWER_ENV, builtin_market_id  # noqa: E402
from cloud.identity import IdentityError  # noqa: E402
from cloud.marketplace import MarketplaceService  # noqa: E402
from test_firebase_learning_extensions import MockQuery  # noqa: E402
from test_game_content_shares import RUNNER, GameContentTestBase, TEACHER_C  # noqa: E402
from test_marketplace import STUDENT, TEACHER_A, TEACHER_B, SyntheticServerGameService  # noqa: E402

T0 = datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc)
PRIVATE_MARKERS = ("t_cloud_", "uid_t_", "합성 교사", "@school.example", "marketplace-covers/")
KINDS = ("problem", "game", "class_material", "game_content")


def webp(width=600, height=800, size=2000):
    """A webp-looking blob with a real lossy header, so the size check can read it."""
    head = (b"RIFF" + (size - 8).to_bytes(4, "little") + b"WEBP" + b"VP8 " + (size - 20).to_bytes(4, "little")
            + b"\x10\x02\x00" + b"\x9d\x01\x2a" + width.to_bytes(2, "little") + height.to_bytes(2, "little"))
    return head + b"\x00" * (size - len(head))


def b64(data):
    return base64.b64encode(data).decode()


class CoverBase(GameContentTestBase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict("os.environ", {GAME_PACKAGE_REVIEWER_ENV: "uid_t_3"})  # TEACHER_C reviews
        patcher.start()
        self.addCleanup(patcher.stop)
        self.storage = C.MemoryBlobStore()
        self.materials = ClassMaterialsService(self.db, None)
        self.market = MarketplaceService(self.learning, self.games, class_materials_service=self.materials,
                                         cover_storage=self.storage)
        self.tick = 0

        def clock():
            self.tick += 1
            return T0 + timedelta(seconds=self.tick)

        self.market._clock = clock
        drop = self.market.covers.drop
        for service in (self.learning, self.games, self.svc, self.materials):
            service.cover_drop = drop
        self.install(TEACHER_A)
        self.ids = self.seed_all()

    # -------------------------------------------------------------- seeding
    def seed_all(self):
        problem, _ = self.seed_problem_share(TEACHER_A, 1)
        game, record = self.seed_game_share(TEACHER_A, 1)
        self.seed_approved_submission(TEACHER_A, game, record)
        self.db.collection("classMaterials").document("mat00001").set({
            "id": "mat00001", "owner_id": TEACHER_A["id"], "review_status": "approved", "title": "합성 수업 자료",
            "version": "v1", "subtype": "pdf", "subject": "과학", "grade_band": "5학년", "unit": "", "tags": [],
            "published_at": T0.isoformat(), "created_at": T0.isoformat()})
        content = self.publish()["id"]
        return {"problem": problem, "game": game, "class_material": "mat00001", "game_content": content}

    # -------------------------------------------------------------- helpers
    def save(self, actor, kind, data=None, **extra):
        body = {"kind": kind, "share_id": self.ids[kind], "data_base64": b64(data if data is not None else webp()),
                "width": 600, "height": 800}
        body.update(extra)
        return self.market.cover_save(actor, body)

    def error(self, fn, *args, **kwargs):
        with self.assertRaises(IdentityError) as ctx:
            fn(*args, **kwargs)
        return ctx.exception

    def cover_docs(self):
        return self.db.collection(C.COLLECTION)._docs

    def audit_actions(self):
        return [snap.to_dict()["action"] for snap in self.db.collection("auditLogs").stream()
                if str((snap.to_dict() or {}).get("action", "")).startswith("marketplace_cover")]

    def files(self):
        return dict(self.storage.blobs)


class SaveTests(CoverBase):
    def test_owner_saves_replaces_and_clears_for_all_four_kinds(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                first = self.save(TEACHER_A, kind, webp(600, 800, 1500))
                self.assertEqual(first["cover"]["w"], 600)
                self.assertEqual(first["cover"]["h"], 800)
                doc = self.cover_docs()[C.cover_doc_id(kind, self.ids[kind])]
                self.assertEqual((doc["kind"], doc["share_id"], doc["owner_id"], doc["status"]),
                                 (kind, self.ids[kind], TEACHER_A["id"], "active"))
                self.assertEqual((doc["byte_size"], doc["width"], doc["height"]), (1500, 600, 800))
                self.assertTrue(doc["media_path"].startswith("marketplace-covers/")
                                and doc["media_path"].endswith(".webp"))
                old_path = doc["media_path"]
                self.assertIn(old_path, self.files())
                second = self.save(TEACHER_A, kind, webp(800, 600, 1800), width=800, height=600)
                self.assertNotEqual(first["cover"]["v"], second["cover"]["v"])
                doc = self.cover_docs()[C.cover_doc_id(kind, self.ids[kind])]
                self.assertNotIn(old_path, self.files())  # the old file is erased on replace
                self.assertIn(doc["media_path"], self.files())
                self.assertLess(doc["created_at"], doc["updated_at"])  # created_at survives a replace
                cleared = self.market.cover_save(TEACHER_A, {"kind": kind, "share_id": self.ids[kind],
                                                             "clear": True})
                self.assertEqual(cleared["cover"], None)
                self.assertNotIn(C.cover_doc_id(kind, self.ids[kind]), self.cover_docs())
                self.assertEqual(self.files(), {})
        self.assertEqual(self.audit_actions().count("marketplace_cover_set"), 8)
        self.assertEqual(self.audit_actions().count("marketplace_cover_clear"), 4)

    def test_someone_elses_material_is_403_and_nothing_is_stored(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                err = self.error(self.save, TEACHER_B, kind)
                self.assertEqual((err.status, err.code), (403, "ACCESS_DENIED"))
        self.assertEqual((self.cover_docs(), self.files()), ({}, {}))
        err = self.error(self.save, STUDENT, "problem")
        self.assertIn(err.status, (401, 403))

    def test_builtin_game_and_missing_materials_are_refused(self):
        builtin = builtin_market_id(next(g for g in BUILTIN_GAMES if g not in self.games.retired_engines()))
        err = self.error(self.market.cover_save, TEACHER_A, {"kind": "game", "share_id": builtin,
                                                             "data_base64": b64(webp()), "width": 600, "height": 800})
        self.assertEqual((err.status, err.code), (400, "COVER_BUILTIN_NOT_ALLOWED"))
        err = self.error(self.market.cover_save, TEACHER_A, {"kind": "problem", "share_id": "nothing",
                                                             "data_base64": b64(webp()), "width": 600, "height": 800})
        self.assertEqual(err.status, 404)
        for body in ({"kind": "bogus", "share_id": "x"}, {"kind": "problem", "share_id": "../x"},
                     {"kind": "problem"}, "text"):
            self.assertEqual(self.error(self.market.cover_save, TEACHER_A, body).status, 400, body)

    def test_a_withdrawn_material_cannot_get_a_cover(self):
        self.db.collection("problemShares").document(self.ids["problem"]).update({"status": "withdrawn"})
        self.assertEqual(self.error(self.save, TEACHER_A, "problem").status, 404)

    def test_size_limit_is_exactly_300kb(self):
        limit = C.MAX_COVER_BYTES
        self.assertEqual(limit, 300 * 1024)
        self.save(TEACHER_A, "problem", webp(600, 800, limit))
        err = self.error(self.save, TEACHER_A, "problem", webp(600, 800, limit + 1))
        self.assertEqual((err.status, err.code), (413, "REQUEST_TOO_LARGE"))
        self.assertEqual(self.error(self.save, TEACHER_A, "problem", data_base64="A" * (limit * 2)).status, 413)
        # The refused upload leaves the good one in place.
        self.assertEqual(len(self.cover_docs()), 1)
        self.assertEqual(len(self.files()), 1)

    def test_only_webp_passes(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
        for data in (png, b"not an image at all, definitely not webp", b"RIFF" + b"\x00" * 60,
                     b"<svg xmlns='http://www.w3.org/2000/svg'></svg>" + b"\x00" * 40):
            self.assertEqual(self.error(self.save, TEACHER_A, "problem", data).status, 400)
        for bad in ("!!!not base64!!!", 12, None, ""):
            body = {"kind": "problem", "share_id": self.ids["problem"], "data_base64": bad,
                    "width": 600, "height": 800}
            self.assertIn(self.error(self.market.cover_save, TEACHER_A, body).status, (400, 413))
        self.assertEqual((self.cover_docs(), self.files()), ({}, {}))

    def test_ratio_and_long_side_boundaries(self):
        ok = ((600, 800), (400, 300), (400, 600), (640, 960), (960, 720), (500, 500))
        for width, height in ok:
            self.save(TEACHER_A, "problem", webp(width, height), width=width, height=height)
        bad = ((400, 601), (400, 299), (200, 100), (100, 200), (641, 961), (961, 721), (0, 10), (-5, 5))
        for width, height in bad:
            with self.subTest(width=width, height=height):
                err = self.error(self.save, TEACHER_A, "problem", webp(max(width, 1), max(height, 1)),
                                 width=width, height=height)
                self.assertEqual(err.status, 400)
        for width, height in (("600", 800), (600.0, 800), (True, 800), (600, None), (None, None)):
            self.assertEqual(self.error(self.save, TEACHER_A, "problem", width=width, height=height).status, 400)

    def test_the_real_header_size_must_match_when_it_can_be_read(self):
        err = self.error(self.save, TEACHER_A, "problem", webp(600, 800), width=300, height=400)
        self.assertEqual((err.status, err.code), (400, "COVER_SIZE_MISMATCH"))
        # A header that cannot be read is skipped (the plain test blob has no start code).
        plain = b"RIFF" + (56).to_bytes(4, "little") + b"WEBP" + b"VP8 " + b"\x00" * 48
        self.assertIsNone(C.webp_dimensions(plain))
        self.save(TEACHER_A, "problem", plain)

    def test_webp_header_readers(self):
        self.assertEqual(C.webp_dimensions(webp(321, 123)), (321, 123))
        lossless = (b"RIFF" + (60).to_bytes(4, "little") + b"WEBPVP8L" + (40).to_bytes(4, "little") + b"\x2f"
                    + ((500 - 1) | ((700 - 1) << 14)).to_bytes(4, "little") + b"\x00" * 40)
        self.assertEqual(C.webp_dimensions(lossless), (500, 700))
        extended = (b"RIFF" + (60).to_bytes(4, "little") + b"WEBPVP8X" + (10).to_bytes(4, "little")
                    + b"\x00\x00\x00\x00" + (800 - 1).to_bytes(3, "little") + (640 - 1).to_bytes(3, "little")
                    + b"\x00" * 30)
        self.assertEqual(C.webp_dimensions(extended), (800, 640))
        self.assertIsNone(C.webp_dimensions(b"short"))

    def test_ratio_helper_edges(self):
        self.assertTrue(C.ratio_in_range(400, 300) and C.ratio_in_range(400, 600))
        self.assertFalse(C.ratio_in_range(400, 299) or C.ratio_in_range(400, 601))


class ReadAndModerationTests(CoverBase):
    def read(self, actor, kind):
        return self.market.cover_read(actor, kind, self.ids[kind])

    def test_everyone_who_can_see_the_material_reads_the_cover(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.save(TEACHER_A, kind, webp(600, 800, 1234))
                for actor in (TEACHER_A, TEACHER_B):
                    result = self.read(actor, kind)
                    self.assertEqual((len(result["data"]), result["content_type"]), (1234, "image/webp"))
                    self.assertTrue(result["version"])
        self.assertEqual(self.error(self.read, STUDENT, "problem").status in (401, 403), True)

    def test_a_cover_of_a_hidden_material_is_404_for_others_but_the_owner_keeps_it(self):
        self.save(TEACHER_A, "problem")
        self.db.collection("problemShares").document(self.ids["problem"]).update({"status": "withdrawn"})
        self.assertEqual(self.error(self.read, TEACHER_B, "problem").status, 404)
        self.db.collection("classMaterials").document("mat00001").update({"review_status": "pending_review"})
        self.save(TEACHER_A, "class_material")
        self.assertEqual(self.error(self.read, TEACHER_B, "class_material").status, 404)
        self.assertTrue(self.read(TEACHER_A, "class_material")["data"])  # own pending material

    def test_missing_cover_or_bad_input_is_404(self):
        self.assertEqual(self.error(self.read, TEACHER_B, "problem").status, 404)
        for kind, share_id in (("bogus", "x"), ("problem", "../x"), ("problem", ""), ("game_content", "z" * 300)):
            self.assertEqual(self.error(self.market.cover_read, TEACHER_B, kind, share_id).status, 404)
        builtin = builtin_market_id(next(g for g in BUILTIN_GAMES if g not in self.games.retired_engines()))
        self.assertEqual(self.error(self.market.cover_read, TEACHER_B, "game", builtin).status, 404)

    def test_a_broken_file_is_409_and_a_missing_file_is_404(self):
        self.save(TEACHER_A, "problem", webp(600, 800, 1500))
        path = self.cover_docs()[C.cover_doc_id("problem", self.ids["problem"])]["media_path"]
        self.storage.blobs[path] = self.storage.blobs[path][:-1] + b"X"  # same size, other hash
        err = self.error(self.read, TEACHER_B, "problem")
        self.assertEqual((err.status, err.code), (409, "MARKETPLACE_COVER_TAMPERED"))
        self.storage.blobs[path] = self.storage.blobs[path] + b"X"  # other size
        self.assertEqual(self.error(self.read, TEACHER_B, "problem").status, 409)
        del self.storage.blobs[path]
        self.assertEqual(self.error(self.read, TEACHER_B, "problem").status, 404)

    def test_reviewer_removes_only_the_cover_and_the_owner_can_upload_again(self):
        self.save(TEACHER_A, "problem")
        err = self.error(self.market.cover_remove, TEACHER_B, {"kind": "problem", "share_id": self.ids["problem"]})
        self.assertEqual((err.status, err.code), (403, "GAME_REVIEWER_REQUIRED"))
        self.assertTrue(self.read(TEACHER_B, "problem")["data"])
        result = self.market.cover_remove(TEACHER_C, {"kind": "problem", "share_id": self.ids["problem"]})
        self.assertTrue(result["removed"])
        doc = self.cover_docs()[C.cover_doc_id("problem", self.ids["problem"])]
        self.assertEqual((doc["status"], doc["removed_by"], doc["media_path"]), ("removed", "uid_t_3", None))
        self.assertEqual(self.files(), {})
        self.assertEqual(self.error(self.read, TEACHER_B, "problem").status, 404)
        self.assertEqual(self.error(self.read, TEACHER_A, "problem").status, 404)
        self.assertIn(self.ids["problem"], [i["id"] for i in self.market.search(TEACHER_B, {"type": ["problem"]})["items"]])
        self.assertEqual(self.error(self.market.cover_remove, TEACHER_C,
                                    {"kind": "problem", "share_id": self.ids["problem"]}).status, 404)
        self.assertIsNone(self.market.search(TEACHER_B, {"type": ["problem"]})["items"][0]["cover"])
        self.save(TEACHER_A, "problem")  # the owner may upload a new one
        self.assertTrue(self.read(TEACHER_B, "problem")["data"])
        actions = self.audit_actions()
        self.assertEqual((actions.count("marketplace_cover_moderated"), actions.count("marketplace_cover_set")), (1, 2))
        entry = next(s.to_dict() for s in self.db.collection("auditLogs").stream()
                     if s.to_dict().get("action") == "marketplace_cover_moderated")
        self.assertEqual((entry["kind"], entry["share_id"], entry["reviewer_uid"]),
                         ("problem", self.ids["problem"], "uid_t_3"))

    def test_responses_never_carry_the_owner_the_path_or_the_hash(self):
        self.save(TEACHER_A, "problem")
        search = self.market.search(TEACHER_B, {"type": ["problem"]})
        detail = self.market.item(TEACHER_B, "problem", self.ids["problem"])
        mine = self.market.covers_mine(TEACHER_A)
        covers = [search["items"][0]["cover"], detail["cover"], mine["items"][0]["cover"]]
        for cover in covers:
            self.assertEqual(set(cover), {"w", "h", "v"})
        text = json.dumps(covers + [mine], ensure_ascii=False, default=str)
        for marker in ("marketplace-covers/", "owner_id", "media_path", "sha256", "uid_t_", "t_cloud_"):
            self.assertNotIn(marker, text)
        self.assertNotIn("media_path", json.dumps(search, default=str))
        self.assertNotIn("marketplace-covers/", json.dumps(detail, default=str))


class WithdrawTests(CoverBase):
    def cover_gone(self, kind):
        self.assertNotIn(C.cover_doc_id(kind, self.ids[kind]), self.cover_docs())
        self.assertEqual(self.files(), {})

    def test_owner_withdraw_erases_the_cover_for_every_kind(self):
        calls = {
            "problem": lambda: self.learning.withdraw_problem_share(TEACHER_A, {"id": self.ids["problem"]}),
            "game": lambda: self.games.withdraw_game_share(TEACHER_A, {"id": self.ids["game"]}),
            "class_material": lambda: self.materials.withdraw(TEACHER_A, "mat00001"),
            "game_content": lambda: self.svc.withdraw(TEACHER_A, {"id": self.ids["game_content"]}),
        }
        for kind, call in calls.items():
            with self.subTest(kind=kind):
                self.save(TEACHER_A, kind)
                self.assertEqual(len(self.files()), 1)
                call()
                self.cover_gone(kind)

    def test_reviewer_withdraw_decision_erases_the_cover(self):
        report = self.market.report_problem_share(TEACHER_B, self.ids["problem"], {"reason": "권리 확인이 필요합니다."})
        self.save(TEACHER_A, "problem")
        self.market.review_problem_share_report(TEACHER_C, report["id"], {"decision": "withdrawn", "note": "중단"})
        self.cover_gone("problem")
        # Game content: the reviewer's "withdrawn" hides it and the cover goes too.
        self.install(TEACHER_B)
        content = self.svc.report(TEACHER_B, self.ids["game_content"], {"reason": "저작권이 의심됩니다."})
        self.save(TEACHER_A, "game_content")
        self.market.review_problem_share_report(TEACHER_C, content["id"], {"decision": "withdrawn", "note": "숨김"})
        self.cover_gone("game_content")

    def test_reviewer_withdraw_decision_on_a_static_game_erases_the_cover(self):
        # The game report transaction needs the real Firestore library, so the open report is seeded.
        self.db.collection("gameShareReports").document("report-game-1").set({
            "id": "report-game-1", "status": "open", "share_id": self.ids["game"], "share_type": "game",
            "reported_owner_id": TEACHER_A["id"], "owner_id": TEACHER_B["id"], "reason": "권리 확인이 필요합니다."})
        self.save(TEACHER_A, "game")
        self.market.review_problem_share_report(TEACHER_C, "report-game-1", {"decision": "withdrawn", "note": "중단"})
        self.cover_gone("game")

    def test_server_game_share_cover_is_saved_and_erased_with_the_withdrawal(self):
        submission_id = "sub-srv-marketplace-001"
        image = "us-central1-docker.pkg.dev/demo/games/game@sha256:" + "c" * 64
        self.db.collection("serverGameSubmissions").document(submission_id).set({
            "id": submission_id, "owner_id": TEACHER_A["id"], "status": "deployed", "title": "합성 서버형 게임",
            "description": "검증용", "category": "수학 게임", "version": "1.0.0", "package_hash": "a" * 64,
            "content_hash": "b" * 64, "package_bytes": 128, "file_count": 2, "source_module_id": "synthetic-server-game",
            "approval": {"submission_id": submission_id, "package_hash": "a" * 64, "content_hash": "b" * 64,
                         "version": "1.0.0", "source_module_id": "synthetic-server-game",
                         "build_artifact_digest": image},
            "deployment": {"runtime_boundary": "isolated-cloud-run", "image_digest": image}})
        server_games = SyntheticServerGameService(self.db, {})
        server_games.publish_marketplace_share(TEACHER_A, submission_id, {
            "rights_confirmed": True, "privacy_reviewed": True, "description": "합성 승인 서버 게임",
            "tags": ["과학"], "subject": "과학", "grade_band": "5학년"})
        market = MarketplaceService(self.learning, self.games, server_games, class_materials_service=self.materials,
                                    cover_storage=self.storage)
        server_games.cover_drop = market.covers.drop
        body = {"kind": "game", "share_id": submission_id, "data_base64": b64(webp()), "width": 600, "height": 800}
        self.assertEqual(self.error(market.cover_save, TEACHER_B, body).status, 403)
        self.assertEqual(market.cover_save(TEACHER_A, body)["cover"]["h"], 800)
        self.assertEqual(len(self.files()), 1)
        server_games.withdraw_marketplace_share(TEACHER_A, submission_id)
        self.assertEqual((self.cover_docs(), self.files()), ({}, {}))

    def test_a_dismissed_report_keeps_the_cover(self):
        report = self.market.report_problem_share(TEACHER_B, self.ids["problem"], {"reason": "확인 요청"})
        self.save(TEACHER_A, "problem")
        self.market.review_problem_share_report(TEACHER_C, report["id"], {"decision": "dismissed"})
        self.assertEqual(len(self.files()), 1)

    def test_a_failing_drop_never_blocks_the_withdrawal_and_logs_no_personal_value(self):
        self.save(TEACHER_A, "problem")
        with mock.patch.object(C.MarketplaceCovers, "_load", side_effect=RuntimeError("t_cloud_1 private")):
            with self.assertLogs("cloud.marketplace_covers", "WARNING") as logs:
                result = self.learning.withdraw_problem_share(TEACHER_A, {"id": self.ids["problem"]})
        self.assertEqual(result["status"], "withdrawn")
        text = "\n".join(logs.output)
        self.assertIn("marketplace_cover_drop_failed", text)
        for marker in PRIVATE_MARKERS + (self.ids["problem"], "private"):
            self.assertNotIn(marker, text)
        # A hook that raises is swallowed too.
        self.learning.cover_drop = mock.Mock(side_effect=RuntimeError("t_cloud_1 private"))
        self.db.collection("problemShares").document(self.ids["problem"]).update({"status": "published"})
        with self.assertLogs("cloud.marketplace_covers", "WARNING") as logs:
            self.learning.withdraw_problem_share(TEACHER_A, {"id": self.ids["problem"]})
        for marker in PRIVATE_MARKERS + ("private",):
            self.assertNotIn(marker, "\n".join(logs.output))

    def test_drop_is_harmless_without_a_cover(self):
        covers = self.market.covers
        self.assertFalse(covers.drop("problem", self.ids["problem"]))
        self.assertFalse(covers.drop("bogus", "x"))
        self.learning.withdraw_problem_share(TEACHER_A, {"id": self.ids["problem"]})


class ListRowTests(CoverBase):
    def count_queries(self):
        counter = {"streams": 0, "gets": 0}
        real_stream = MockQuery.stream

        def stream(query, transaction=None):
            if query.col_ref.name == C.COLLECTION:
                counter["streams"] += 1
            return real_stream(query, transaction)

        patcher = mock.patch.object(MockQuery, "stream", stream)
        patcher.start()
        self.addCleanup(patcher.stop)
        return counter

    def test_a_search_page_reads_all_covers_in_one_batch(self):
        extra = [self.seed_problem_share(TEACHER_A, n)[0] for n in range(2, 8)]
        for share_id in extra[:3]:
            self.market.cover_save(TEACHER_A, {
                "kind": "problem", "share_id": share_id, "data_base64": b64(webp()), "width": 600, "height": 800})
        counter = self.count_queries()
        gets = []
        real_get = type(self.db.collection(C.COLLECTION).document("x")).get

        def get(ref, transaction=None):
            if ref.col_ref.name == C.COLLECTION:
                gets.append(ref.id)
            return real_get(ref, transaction)

        with mock.patch.object(type(self.db.collection(C.COLLECTION).document("x")), "get", get):
            result = self.market.search(TEACHER_B, {"type": ["problem"], "page_size": ["50"]})
        self.assertEqual(len(shared := [i for i in result["items"] if i["type"] == "problem"]), 7)
        self.assertEqual(counter["streams"], 1)  # one batched read for the whole page
        self.assertEqual(gets, [])  # never row by row
        with_cover = {i["id"] for i in shared if i["cover"]}
        self.assertEqual(with_cover, set(extra[:3]))
        for item in shared:
            if item["cover"]:
                self.assertEqual(set(item["cover"]), {"w", "h", "v"})
                self.assertEqual((item["cover"]["w"], item["cover"]["h"]), (600, 800))
        self.assertTrue(all(i["cover"] is None for i in shared if i["id"] not in with_cover))

    def test_a_mixed_page_costs_one_read_per_kind(self):
        for kind in ("problem", "game", "game_content"):
            self.save(TEACHER_A, kind)
        counter = self.count_queries()
        result = self.market.search(TEACHER_B, {"type": ["all"]})
        self.assertEqual(counter["streams"], 4)  # problem, game, game_content + class_material rows
        covered = {(i["type"], i["id"]) for i in result["items"] if i["cover"]}
        self.assertEqual(covered, {(k, self.ids[k]) for k in ("problem", "game", "game_content")})
        builtin = [i for i in result["items"] if i.get("runtime") == "builtin"]
        self.assertTrue(builtin and all(i["cover"] is None for i in builtin))

    def test_item_detail_has_cover_for_all_four_kinds(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.assertIsNone(self.market.item(TEACHER_B, kind, self.ids[kind])["cover"])
                self.save(TEACHER_A, kind)
                detail = self.market.item(TEACHER_B, kind, self.ids[kind])
                self.assertEqual((detail["cover"]["w"], detail["cover"]["h"]), (600, 800))

    def test_popular_rows_and_the_popular_sort_carry_cover(self):
        self.save(TEACHER_A, "problem")
        for index in range(3):
            P.MarketplacePopularStore(self.db).record_usage(
                "problem", self.ids["problem"], f"synthetic-teacher-{index}", "download",
                now=T0 - timedelta(days=1))
        self.market._clock = lambda: T0
        rows = self.market.popular(TEACHER_B)["items"]
        self.assertEqual([r["id"] for r in rows], [self.ids["problem"]])
        self.assertEqual(rows[0]["cover"]["w"], 600)
        rows = self.market.search(TEACHER_B, {"sort": ["popular"], "type": ["problem"]})["items"]
        self.assertEqual(rows[0]["cover"]["h"], 800)

    def test_a_failing_lookup_never_breaks_the_list(self):
        self.save(TEACHER_A, "problem")
        with mock.patch.object(C.MarketplaceCovers, "attach", side_effect=RuntimeError("x")):
            result = self.market.search(TEACHER_B, {"type": ["problem"]})
        self.assertTrue(result["items"])
        with self.assertLogs("cloud.marketplace_covers", "WARNING") as logs:
            with mock.patch.object(self.db, "collection", side_effect=RuntimeError("t_cloud_1 private")):
                rows = self.market.covers.attach([{"type": "problem", "id": self.ids["problem"]}])
        self.assertIsNone(rows[0]["cover"])
        self.assertNotIn("private", "\n".join(logs.output))

    def test_covers_mine_lists_only_my_active_covers(self):
        self.save(TEACHER_A, "problem")
        self.save(TEACHER_A, "game")
        self.market.cover_remove(TEACHER_C, {"kind": "game", "share_id": self.ids["game"]})
        mine = self.market.covers_mine(TEACHER_A)["items"]
        self.assertEqual([(i["kind"], i["share_id"]) for i in mine], [("problem", self.ids["problem"])])
        self.assertEqual(self.market.covers_mine(TEACHER_B)["items"], [])

    def test_many_ids_are_split_into_chunks_of_thirty(self):
        rows = [{"type": "problem", "id": f"id{n:03d}"} for n in range(65)]
        counter = self.count_queries()
        self.market.covers.attach(rows)
        self.assertEqual(counter["streams"], 3)


class RouteTests(CoverBase):
    def call(self, path, actor, method="GET", body=None):
        from cloud.api_server import handler_for
        from cloud.config import Settings
        from cloud.service_container import CloudServices

        self.identity.session = lambda value: actor
        with mock.patch.object(CloudServices, "learning", lambda service: self.learning), \
                mock.patch.object(CloudServices, "game", lambda service: self.games), \
                mock.patch.object(CloudServices, "server_game", lambda service: None), \
                mock.patch("cloud.api_server.MarketplaceService", lambda *args, **kwargs: self.market):
            handler_class = handler_for(Settings.load({}), identity_service=self.identity)
            handler = handler_class.__new__(handler_class)
            handler.command = method
            handler.path = path
            handler.headers = {"Cookie": "__session=synthetic"}
            handler.cookie_value = lambda: "synthetic"
            limits = []
            handler.read_json = lambda max_bytes=0: (limits.append(max_bytes), body)[1]
            replies = []
            handler.send_json = lambda status, payload, headers=(): replies.append((status, payload, None))
            handler.reply = lambda status, data, content_type="", headers=(): replies.append(
                (status, data, (content_type, dict(headers))))
            handler.identity_error = lambda error: replies.append(
                (error.status, {"error": str(error), "code": error.code}, None))
            self.assertTrue(handler.marketplace_route(path.split("?", 1)[0]))
            return replies[0], limits

    def test_save_read_and_remove_routes(self):
        body = {"kind": "problem", "share_id": self.ids["problem"], "data_base64": b64(webp(600, 800, 2500)),
                "width": 600, "height": 800}
        (status, payload, _), limits = self.call("/api/marketplace/cover/save", TEACHER_A, "POST", body)
        self.assertEqual(status, 200, payload)
        self.assertEqual(limits, [512 * 1024])  # room for 300KB of base64, other bodies stay small
        (status, payload, _), _ = self.call("/api/marketplace/cover/save", TEACHER_B, "POST", body)
        self.assertEqual(status, 403)
        url = f"/api/marketplace/cover?kind=problem&id={self.ids['problem']}&v={payload.get('cover', {}).get('v', '')}"
        (status, data, meta), _ = self.call(url, TEACHER_B)
        self.assertEqual((status, len(data), meta[0]), (200, 2500, "image/webp"))
        self.assertEqual(meta[1]["Cache-Control"], "private, max-age=86400")
        (status, _, _), _ = self.call("/api/marketplace/cover?kind=problem&id=nothing", TEACHER_B)
        self.assertEqual(status, 404)
        (status, payload, _), _ = self.call("/api/marketplace/cover/remove", TEACHER_B, "POST",
                                            {"kind": "problem", "share_id": self.ids["problem"]})
        self.assertEqual((status, payload["code"]), (403, "GAME_REVIEWER_REQUIRED"))
        (status, payload, _), limits = self.call("/api/marketplace/cover/remove", TEACHER_C, "POST",
                                                 {"kind": "problem", "share_id": self.ids["problem"]})
        self.assertEqual((status, limits), (200, [64 * 1024]))
        (status, payload, _), _ = self.call("/api/marketplace/covers/mine", TEACHER_A)
        self.assertEqual((status, payload["items"]), (200, []))
        (status, _, _), _ = self.call(url, TEACHER_B)
        self.assertEqual(status, 404)

    def test_students_and_anonymous_are_refused(self):
        (status, _, _), _ = self.call(f"/api/marketplace/cover?kind=problem&id={self.ids['problem']}", STUDENT)
        self.assertIn(status, (401, 403))


class BackupScopeTests(unittest.TestCase):
    def test_the_new_collection_is_classified_and_the_coverage_check_passes(self):
        self.assertTrue(backup_scope.validate_coverage())
        self.assertIn("marketplaceCovers", {rule.collection for rule in backup_scope.excluded_rules()})
        self.assertNotIn("marketplaceCovers", {rule.collection for rule in backup_scope.included_rules()})
        self.assertEqual(backup_scope.rule_for("marketplaceCovers").links, ())
        self.assertIn("marketplaceCovers", backup_scope.KNOWN_COLLECTIONS)


if __name__ == "__main__":
    logging.disable(logging.NOTSET)
    unittest.main()
