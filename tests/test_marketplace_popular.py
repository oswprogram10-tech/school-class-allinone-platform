"""MKPOP: marketplace usage records, automatic popular ranking, operator picks and mixing.

Synthetic data only. No emulator, network or production data.
"""
import hashlib
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT, ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from cloud import marketplace_popular as P  # noqa: E402
from cloud.class_materials import ClassMaterialsService  # noqa: E402
from cloud.game_service import GAME_PACKAGE_REVIEWER_ENV, BUILTIN_GAMES, builtin_market_id  # noqa: E402
from cloud.identity import IdentityError  # noqa: E402
from cloud.marketplace import shared_game_storage_prefix  # noqa: E402
from cloud.marketplace_popular import count_recent_teachers, mix_popular  # noqa: E402
from test_game_content_shares import GameContentTestBase, question_set  # noqa: E402
from test_marketplace import (MarketplaceTestBase, TEACHER_A, TEACHER_B, shared_only)  # noqa: E402

T0 = datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc)
TEACHER_C = {"id": "t_cloud_3", "role": "teacher", "name": "합성 교사 C"}
PRIVATE_MARKERS = ("t_cloud_", "uid_t_", "합성 교사", "@school.example", "synthetic-teacher-")


def usage_row(kind, share_id, teacher, used):
    return {"kind": kind, "share_id": share_id, "teacher_id": teacher, "last_used_at": used}


class CountRecentTeachersTests(unittest.TestCase):
    def test_same_teacher_counts_once_and_materials_stay_apart(self):
        rows = [usage_row("problem", "a", "t1", T0), usage_row("problem", "a", "t1", T0),
                usage_row("problem", "a", "t2", T0), usage_row("problem", "b", "t1", T0),
                usage_row("game", "a", "t1", T0)]
        counts = {(c["kind"], c["share_id"]): c["teachers"] for c in count_recent_teachers(rows, T0)}
        self.assertEqual(counts, {("problem", "a"): 2, ("problem", "b"): 1, ("game", "a"): 1})

    def test_thirty_day_boundary(self):
        exact = T0 - timedelta(days=30)
        rows = [usage_row("problem", "in", "t1", exact),
                usage_row("problem", "out", "t1", exact - timedelta(seconds=1))]
        counts = count_recent_teachers(rows, T0)
        self.assertEqual([(c["kind"], c["share_id"]) for c in counts], [("problem", "in")])

    def test_order_is_teachers_then_newest_and_no_teacher_id_is_returned(self):
        rows = [usage_row("problem", "old2", "t1", T0 - timedelta(days=5)),
                usage_row("problem", "old2", "t2", T0 - timedelta(days=5)),
                usage_row("problem", "new2", "t1", T0 - timedelta(days=1)),
                usage_row("problem", "new2", "t2", T0 - timedelta(days=2)),
                usage_row("problem", "one", "t1", T0)]
        counts = count_recent_teachers(rows, T0)
        self.assertEqual([c["share_id"] for c in counts], ["new2", "old2", "one"])
        self.assertNotIn("teacher_id", json.dumps(counts))
        self.assertNotIn('"t1"', json.dumps(counts))

    def test_iso_text_times_work_and_junk_rows_are_ignored(self):
        rows = [usage_row("problem", "a", "t1", T0.isoformat()), usage_row("problem", "a", "", T0),
                usage_row("problem", "a", "t2", "not a time"), {"kind": "x"}, "junk"]
        self.assertEqual([c["teachers"] for c in count_recent_teachers(rows, T0)], [1])


def entries(prefix, count):
    return [{"kind": "problem", "share_id": f"{prefix}{n}", "teachers": 20 - n} for n in range(count)]


class MixPopularTests(unittest.TestCase):
    def ids(self, mixed):
        return [row["share_id"] for row in mixed]

    def test_matrix_of_auto_and_featured_sizes(self):
        expectations = {
            (0, 0): [], (0, 2): ["f0", "f1"], (0, 5): ["f0", "f1", "f2", "f3", "f4"],
            (5, 0): ["a0", "a1", "a2", "a3", "a4"],
            (5, 2): ["a0", "a1", "a2", "a3", "a4", "f0", "f1"],
            (5, 5): ["a0", "a1", "a2", "a3", "a4", "f0", "f1", "f2", "f3", "f4"],
            (12, 0): [f"a{n}" for n in range(10)],
            (12, 2): ["a0", "a1", "a2", "f0", "a3", "a4", "f1", "a5"] + ["a6", "a7"][:0],
            (12, 5): ["a0", "a1", "a2", "f0", "a3", "a4", "f1", "a5", "a6", "f2"],
        }
        # 12 auto + 2 picks: eight automatic places hold, the picks take the 4th and 7th place.
        expectations[(12, 2)] = ["a0", "a1", "a2", "f0", "a3", "a4", "f1", "a5", "a6", "a7"]
        for (auto_n, feat_n), expected in expectations.items():
            mixed = mix_popular(entries("a", auto_n), entries("f", feat_n))
            self.assertEqual(self.ids(mixed), expected, (auto_n, feat_n))
            self.assertEqual([row["rank"] for row in mixed], list(range(1, len(expected) + 1)))
            self.assertLessEqual(len(mixed), 10)

    def test_boundaries_where_the_picks_start_to_follow(self):
        # 7 automatic + 3 picks: 7 >= 10 - 3, so the picks take the 4th, 7th and 10th places.
        mixed = mix_popular(entries("a", 7), entries("f", 3))
        self.assertEqual(self.ids(mixed), ["a0", "a1", "a2", "f0", "a3", "a4", "f1", "a5", "a6", "f2"])
        # 6 automatic + 3 picks: not enough to fill, so the picks follow in order.
        mixed = mix_popular(entries("a", 6), entries("f", 3))
        self.assertEqual(self.ids(mixed), ["a0", "a1", "a2", "a3", "a4", "a5", "f0", "f1", "f2"])

    def test_overlap_stays_once_in_the_automatic_place_and_is_marked(self):
        auto = entries("a", 12)
        featured = [{"kind": "problem", "share_id": "a2"}, {"kind": "problem", "share_id": "f1"}]
        mixed = mix_popular(auto, featured)
        self.assertEqual(self.ids(mixed).count("a2"), 1)
        by_id = {row["share_id"]: row for row in mixed}
        self.assertTrue(by_id["a2"]["featured"])
        self.assertEqual(by_id["a2"]["source"], "auto")
        self.assertEqual(by_id["a2"]["teachers"], 18)
        self.assertEqual(by_id["f1"]["source"], "featured")
        self.assertIsNone(by_id["f1"]["teachers"])
        # Only one pick is left after the overlap, so g is 1 and it takes the 4th place.
        self.assertEqual(self.ids(mixed)[3], "f1")
        self.assertEqual(len(mixed), 10)

    def test_same_id_of_another_kind_is_not_an_overlap(self):
        mixed = mix_popular([{"kind": "problem", "share_id": "x", "teachers": 4}],
                            [{"kind": "game", "share_id": "x"}])
        self.assertEqual([(r["kind"], r["featured"]) for r in mixed],
                         [("problem", False), ("game", True)])


class PopularBase(MarketplaceTestBase):
    def setUp(self):
        super().setUp()
        self.db.collection("teachers").document("t_cloud_3").set(
            {"id": "t_cloud_3", "uid": "uid_t_3", "email": "t_cloud_3@school.example", "active": True})
        patcher = mock.patch.dict("os.environ", {GAME_PACKAGE_REVIEWER_ENV: "uid_t_2"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.now = T0
        self.market._clock = lambda: self.now

    def use(self, kind, share_id, teachers, days_ago=1.0):
        for index in range(teachers):
            teacher = f"synthetic-teacher-{share_id[:8]}-{index}"
            P.MarketplacePopularStore(self.db).record_usage(
                kind, share_id, teacher, "download", now=T0 - timedelta(days=days_ago))

    def usage_docs(self):
        return [snap.to_dict() for snap in self.db.collection(P.USAGE_COLLECTION).stream()]

    def audit_actions(self):
        return [snap.to_dict()["action"] for snap in self.db.collection("auditLogs").stream()
                if str((snap.to_dict() or {}).get("action", "")).startswith("marketplace_featured")]

    def code(self, fn, *args, **kwargs):
        with self.assertRaises(IdentityError) as ctx:
            fn(*args, **kwargs)
        return ctx.exception.code, ctx.exception.status


class AutomaticRankingTests(PopularBase):
    def test_fewer_than_three_teachers_is_not_ranked_and_empty_is_empty(self):
        self.assertEqual(self.market.popular(TEACHER_B)["items"], [])
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        self.use("problem", share_id, 2)
        self.assertEqual(self.market.popular(TEACHER_B)["items"], [])
        self.now = T0 + timedelta(hours=25)
        self.use("problem", share_id, 3)
        result = self.market.popular(TEACHER_B)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["items"][0]["id"], share_id)
        self.assertEqual(result["items"][0]["popular"], {"rank": 1, "teachers": 3, "featured": False})

    def test_ranking_is_recomputed_at_most_once_a_day(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        self.use("problem", share_id, 3)
        self.assertEqual(self.market.popular(TEACHER_B)["count"], 1)
        other, _ = self.seed_problem_share(TEACHER_A, 2)
        self.use("problem", other, 5)
        self.now = T0 + timedelta(hours=23)
        self.assertEqual(self.market.popular(TEACHER_B)["count"], 1)  # still the stored ranking
        self.now = T0 + timedelta(hours=24, seconds=1)
        result = self.market.popular(TEACHER_B)
        self.assertEqual([item["id"] for item in result["items"]], [other, share_id])
        stored = self.db.collection(P.POPULAR_COLLECTION).document(P.POPULAR_DOC).get().to_dict()
        self.assertEqual(stored["window_days"], 30)
        self.assertNotIn("teacher", json.dumps(stored, default=str).replace("teachers", ""))

    def test_old_use_is_outside_the_window(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        self.use("problem", share_id, 3, days_ago=31)
        self.assertEqual(self.market.popular(TEACHER_B)["items"], [])

    def test_hidden_materials_are_left_out_of_the_automatic_ranking(self):
        visible, _ = self.seed_problem_share(TEACHER_A, 1)
        withdrawn, _ = self.seed_problem_share(TEACHER_A, 2, published=False)
        rejected, _ = self.seed_problem_share(TEACHER_A, 3)
        self.db.collection("problemShares").document(rejected).update({"review_status": "rejected"})
        revoked_game, record = self.seed_game_share(TEACHER_A, 1)
        self.seed_approved_submission(TEACHER_A, revoked_game, record, status="revoked")
        for share_id, kind in ((visible, "problem"), (withdrawn, "problem"), (rejected, "problem"),
                               (revoked_game, "game"), ("missing" + "0" * 20, "problem")):
            self.use(kind, share_id, 3)
        result = self.market.popular(TEACHER_B)
        self.assertEqual([item["id"] for item in result["items"]], [visible])

    def test_ties_go_to_the_more_recent_use(self):
        first, _ = self.seed_problem_share(TEACHER_A, 1)
        second, _ = self.seed_problem_share(TEACHER_A, 2)
        self.use("problem", first, 3, days_ago=5)
        self.use("problem", second, 3, days_ago=1)
        ids = [item["id"] for item in self.market.popular(TEACHER_B)["items"]]
        self.assertEqual(ids, [second, first])

    def test_response_has_no_teacher_identity_and_the_source_label_is_right(self):
        shared, _ = self.seed_problem_share(TEACHER_A, 1)
        self.use("problem", shared, 3)
        builtin_id = next(builtin_market_id(game_id) for game_id in BUILTIN_GAMES
                          if game_id not in self.games.retired_engines())
        self.market.featured_save(TEACHER_B, {"kind": "game", "share_id": builtin_id})
        result = self.market.popular(TEACHER_B)
        labels = {item["id"]: item["source_label"] for item in result["items"]}
        self.assertEqual(labels[shared], "선생님 공유")
        self.assertEqual(labels[builtin_id], "생각쑥쑥 기본 제공")
        text = json.dumps(result, ensure_ascii=False, default=str)
        for marker in PRIVATE_MARKERS:
            self.assertNotIn(marker, text)

    def test_students_cannot_read_the_popular_list(self):
        self.assertEqual(self.code(self.market.popular, {"id": "s_cloud_1", "role": "student"})[1], 403)

    def test_twelve_automatic_plus_picks_follow_the_mixing_rule(self):
        autos = []
        for index in range(12):
            share_id, _ = self.seed_problem_share(TEACHER_A, index + 1)
            self.use("problem", share_id, 3 + (12 - index))
            autos.append(share_id)
        picks = [self.seed_problem_share(TEACHER_A, 100 + n)[0] for n in range(2)]
        for order, pick in enumerate(picks):
            self.market.featured_save(TEACHER_B, {"kind": "problem", "share_id": pick, "order": order})
        ids = [item["id"] for item in self.market.popular(TEACHER_B)["items"]]
        self.assertEqual(ids, autos[:3] + [picks[0]] + autos[3:5] + [picks[1]] + autos[5:8])
        flags = [item["popular"]["featured"] for item in self.market.popular(TEACHER_B)["items"]]
        self.assertEqual(flags.count(True), 2)


class FeaturedTests(PopularBase):
    def test_only_a_reviewer_can_list_save_or_remove(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        body = {"kind": "problem", "share_id": share_id}
        for fn, args in ((self.market.featured_list, ()), (self.market.featured_save, (body,)),
                         (self.market.featured_remove, (body,))):
            self.assertEqual(self.code(fn, TEACHER_A, *args),
                             ("GAME_REVIEWER_REQUIRED", 403))
        self.assertEqual(self.audit_actions(), [])
        self.assertEqual(self.db.collection(P.FEATURED_COLLECTION)._docs, {})

    def test_add_update_remove_leave_audit_records(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        body = {"kind": "problem", "share_id": share_id}
        saved = self.market.featured_save(TEACHER_B, body)
        self.assertFalse(saved["updated"])
        doc = self.db.collection(P.FEATURED_COLLECTION).document(
            P.featured_doc_id("problem", share_id)).get().to_dict()
        self.assertEqual((doc["kind"], doc["share_id"], doc["order"]), ("problem", share_id, 0))
        self.assertEqual(doc["added_by"], "uid_t_2")
        updated = self.market.featured_save(TEACHER_B, {**body, "order": 7})
        self.assertTrue(updated["updated"])
        self.assertEqual(updated["order"], 7)
        listed = self.market.featured_list(TEACHER_B)
        self.assertEqual([(i["share_id"], i["order"], i["expired"], i["visible"], i["title"])
                          for i in listed["items"]], [(share_id, 7, False, True, "상태 변화 관찰 1")])
        self.market.featured_remove(TEACHER_B, body)
        self.assertEqual(self.market.featured_list(TEACHER_B)["items"], [])
        self.assertEqual(self.audit_actions(), ["marketplace_featured_add", "marketplace_featured_update",
                                                "marketplace_featured_remove"])
        entry = [s.to_dict() for s in self.db.collection("auditLogs").stream()][0]
        self.assertEqual((entry["kind"], entry["share_id"], entry["reviewer_uid"]),
                         ("problem", share_id, "uid_t_2"))
        self.assertIn("at", entry)
        self.assertEqual(self.code(self.market.featured_remove, TEACHER_B, body)[1], 404)

    def test_missing_or_hidden_material_is_404_and_bad_input_is_400(self):
        withdrawn, _ = self.seed_problem_share(TEACHER_A, 1, published=False)
        self.assertEqual(self.code(self.market.featured_save, TEACHER_B,
                                   {"kind": "problem", "share_id": withdrawn})[1], 404)
        self.assertEqual(self.code(self.market.featured_save, TEACHER_B,
                                   {"kind": "problem", "share_id": "nothing"})[1], 404)
        visible, _ = self.seed_problem_share(TEACHER_A, 2)
        for body in ({"kind": "bogus", "share_id": visible}, {"kind": "problem"},
                     {"kind": "problem", "share_id": visible, "order": "1"},
                     {"kind": "problem", "share_id": visible, "order": True},
                     {"kind": "problem", "share_id": visible, "ends_at": "garbage"}, "text"):
            self.assertEqual(self.code(self.market.featured_save, TEACHER_B, body)[1], 400, body)
        self.assertEqual(self.audit_actions(), [])

    def test_ends_at_in_the_past_is_400_and_an_expired_pick_drops_out(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        body = {"kind": "problem", "share_id": share_id}
        self.assertEqual(self.code(self.market.featured_save, TEACHER_B, {
            **body, "ends_at": (T0 - timedelta(seconds=1)).isoformat()}), ("FEATURED_ENDS_AT_PAST", 400))
        self.assertEqual(self.code(self.market.featured_save, TEACHER_B, {
            **body, "ends_at": T0.isoformat()})[1], 400)
        self.market.featured_save(TEACHER_B, {**body, "ends_at": (T0 + timedelta(hours=2)).isoformat()})
        self.assertEqual([i["id"] for i in self.market.popular(TEACHER_B)["items"]], [share_id])
        self.now = T0 + timedelta(hours=3)
        self.assertEqual(self.market.popular(TEACHER_B)["items"], [])
        listed = self.market.featured_list(TEACHER_B)["items"]
        self.assertEqual(len(listed), 1)  # the document stays and is marked
        self.assertTrue(listed[0]["expired"])
        # Saving again without ends_at keeps the old end; null clears it.
        self.assertEqual(self.market.featured_save(TEACHER_B, {**body, "ends_at": None})["ends_at"], None)
        self.assertEqual([i["id"] for i in self.market.popular(TEACHER_B)["items"]], [share_id])

    def test_a_pick_that_turns_hidden_is_left_out_but_still_listed(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        self.market.featured_save(TEACHER_B, {"kind": "problem", "share_id": share_id})
        self.db.collection("problemShares").document(share_id).update({"status": "withdrawn"})
        self.assertEqual(self.market.popular(TEACHER_B)["items"], [])
        listed = self.market.featured_list(TEACHER_B)["items"]
        self.assertFalse(listed[0]["visible"])

    def test_routes_use_the_same_reviewer_rule(self):
        status, payload = TestRoutes.call(self, "/api/marketplace/featured", TEACHER_A)
        self.assertEqual((status, payload["code"]), (403, "GAME_REVIEWER_REQUIRED"))
        status, payload = TestRoutes.call(self, "/api/marketplace/featured", TEACHER_B)
        self.assertEqual(status, 200)
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        status, payload = TestRoutes.call(self, "/api/marketplace/featured/save", TEACHER_A,
                                          method="POST", body={"kind": "problem", "share_id": share_id})
        self.assertEqual(status, 403)
        status, payload = TestRoutes.call(self, "/api/marketplace/featured/save", TEACHER_B,
                                          method="POST", body={"kind": "problem", "share_id": share_id})
        self.assertEqual(status, 200)
        status, payload = TestRoutes.call(self, "/api/marketplace/popular", TEACHER_A)
        self.assertEqual(status, 200)
        self.assertEqual(payload["count"], 1)


class TestRoutes:
    """Drive the production route dispatcher without a socket."""

    @staticmethod
    def call(case, path, actor, method="GET", body=None):
        from cloud.api_server import handler_for
        from cloud.config import Settings
        from cloud.service_container import CloudServices

        case.identity.session = lambda value: actor
        with mock.patch.object(CloudServices, "learning", lambda service: case.learning), \
                mock.patch.object(CloudServices, "game", lambda service: case.games), \
                mock.patch.object(CloudServices, "server_game", lambda service: None), \
                mock.patch("cloud.api_server.MarketplaceService", lambda *args, **kwargs: case.market):
            handler_class = handler_for(Settings.load({}), identity_service=case.identity)
            handler = handler_class.__new__(handler_class)
            handler.command = method
            handler.path = path
            handler.headers = {"Cookie": "__session=synthetic"}
            handler.cookie_value = lambda: "synthetic"
            handler.read_json = lambda max_bytes=0: body
            replies = []
            handler.send_json = lambda status, payload, headers=(): replies.append((status, payload))
            handler.identity_error = lambda error: replies.append(
                (error.status, {"error": str(error), "code": error.code}))
            if not handler.marketplace_route(path.split("?", 1)[0]):
                raise AssertionError("route was not handled")
            return replies[0]


class UsageRecordTests(PopularBase):
    def only_usage(self):
        docs = self.usage_docs()
        self.assertEqual(len(docs), 1, docs)
        return docs[0]

    def test_problem_download_is_recorded_once_per_teacher_and_owner_is_skipped(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        self.market.download(TEACHER_A, "problem", share_id)
        self.assertEqual(self.usage_docs(), [])
        self.market.download(TEACHER_B, "problem", share_id)
        doc = self.only_usage()
        self.assertEqual((doc["kind"], doc["share_id"], doc["teacher_id"]), ("problem", share_id, "t_cloud_2"))
        self.assertEqual(doc["actions"], ["download"])
        self.now = T0 + timedelta(days=1)
        self.market.download(TEACHER_B, "problem", share_id)
        doc = self.only_usage()  # still one document
        self.assertEqual(doc["first_used_at"], T0)
        self.assertEqual(doc["last_used_at"], T0 + timedelta(days=1))
        self.assertEqual(doc["actions"], ["download"])

    def test_game_download_is_recorded(self):
        package = self.zip_bytes("g")
        share_id, record = self.seed_game_share(TEACHER_A, 1, package_bytes=package)
        self.seed_approved_submission(TEACHER_A, share_id, record)
        self.games.blobs[shared_game_storage_prefix(share_id, record["package_hash"])
                         + "__package.zip"] = package
        self.games._record_game_download = mock.Mock()  # the daily quota is not under test here
        self.market.download(TEACHER_A, "game", share_id)
        self.assertEqual(self.usage_docs(), [])
        self.market.download(TEACHER_B, "game", share_id)
        doc = self.only_usage()
        self.assertEqual((doc["kind"], doc["share_id"]), ("game", share_id))

    def test_copy_and_assign_is_recorded_for_other_teachers_only(self):
        share_id, _ = self.seed_assignable_problem_share(TEACHER_A, 1)
        self.seed_class(TEACHER_A)
        self.seed_class(TEACHER_B, class_id="class_b")
        body = {"type": "problem", "id": share_id, "reviewed": True, "idempotency_key": "copy-usage-a-1",
                "class_id": "class_1", "starts_at": "2026-10-27T09:00:00+09:00",
                "due_at": "2026-10-30T15:00:00+09:00"}
        self.market.copy_and_assign(TEACHER_A, body)
        self.assertEqual(self.usage_docs(), [])
        self.market.copy_and_assign(TEACHER_B, {**body, "idempotency_key": "copy-usage-b-1",
                                                "class_id": "class_b"})
        doc = self.only_usage()
        self.assertEqual((doc["kind"], doc["actions"]), ("problem", ["copy_assign"]))

    def test_collection_add_is_recorded_and_actions_accumulate(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        for teacher, expected in ((TEACHER_A, 0), (TEACHER_B, 1)):
            collection = self.market.create_collection(teacher, {"name": "담기", "kind": "favorites"})
            self.market.add_collection_item(teacher, collection["id"], {"type": "problem", "id": share_id})
            self.assertEqual(len(self.usage_docs()), expected)
        self.market.download(TEACHER_B, "problem", share_id)
        self.assertEqual(self.only_usage()["actions"], ["collection_add", "download"])

    def test_class_material_download_is_recorded_by_both_routes_and_owner_is_skipped(self):
        service = ClassMaterialsService(self.db, None)
        self.market.class_materials = service
        content = b"%PDF-1.4 synthetic"
        sha = hashlib.sha256(content).hexdigest()
        material = {"id": "mat0001", "owner_id": TEACHER_A["id"], "review_status": "approved",
                    "title": "합성 수업 자료", "version": "v1", "sha256": sha, "size": len(content),
                    "filename": "a.pdf", "mime_type": "application/pdf", "subtype": "document",
                    "subject": "과학", "grade_band": "5학년", "unit": "", "tags": [],
                    "published_at": T0.isoformat(), "created_at": T0.isoformat()}
        self.db.collection("classMaterials").document("mat0001").set(material)
        service.blobs[service._storage_path("mat0001", "v1", sha)] = content
        service.download(TEACHER_A, "mat0001")
        self.assertEqual(self.usage_docs(), [])
        self.market.download(TEACHER_B, "class_material", "mat0001")
        doc = self.only_usage()
        self.assertEqual((doc["kind"], doc["share_id"], doc["teacher_id"]),
                         ("class_material", "mat0001", "t_cloud_2"))
        service.download(TEACHER_C, "mat0001")  # the direct class-materials route
        self.assertEqual(len(self.usage_docs()), 2)

    def test_only_full_or_first_range_piece_is_recorded(self):
        service = ClassMaterialsService(self.db, None)
        content = b"x" * 100
        sha = hashlib.sha256(content).hexdigest()
        self.db.collection("classMaterials").document("matrng1").set({
            "id": "matrng1", "owner_id": TEACHER_A["id"], "review_status": "approved",
            "version": "v1", "sha256": sha, "filename": "a.bin", "mime_type": "video/mp4"})
        service.blobs[service._storage_path("matrng1", "v1", sha)] = content
        with mock.patch.object(P.MarketplacePopularStore, "record_usage") as record:
            part = service.download(TEACHER_B, "matrng1", range_header="bytes=10-19")
            self.assertTrue(part["is_partial"])
            record.assert_not_called()
            service.download(TEACHER_B, "matrng1", range_header="bytes=0-9")
            self.assertEqual(record.call_count, 1)
            service.download(TEACHER_B, "matrng1")
            self.assertEqual(record.call_count, 2)

    def test_a_failing_record_never_blocks_the_request_and_logs_no_personal_value(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        with mock.patch.object(P, "usage_doc_id", side_effect=RuntimeError("t_cloud_2 private")):
            with self.assertLogs("cloud.marketplace_popular", "WARNING") as logs:
                result = self.market.download(TEACHER_B, "problem", share_id)
        self.assertTrue(result["data"])
        text = "\n".join(logs.output)
        self.assertIn("marketplace_usage_failed", text)
        for marker in PRIVATE_MARKERS + (share_id, "private"):
            self.assertNotIn(marker, text)
        self.assertEqual(self.usage_docs(), [])

    def test_a_broken_store_does_not_block_collection_or_copy(self):
        share_id, _ = self.seed_problem_share(TEACHER_A, 1)
        with mock.patch.object(P.MarketplacePopularStore, "record_usage", side_effect=RuntimeError("x")):
            collection = self.market.create_collection(TEACHER_B, {"name": "담기", "kind": "favorites"})
            added = self.market.add_collection_item(
                TEACHER_B, collection["id"], {"type": "problem", "id": share_id})
            self.assertFalse(added["already_added"])
            self.assertTrue(self.market.download(TEACHER_B, "problem", share_id)["data"])


class GameContentUsageTests(GameContentTestBase, PopularBase):
    def setUp(self):
        super().setUp()
        self.install(TEACHER_A)

    def test_import_is_recorded_for_other_teachers_and_never_for_the_owner(self):
        share_id = self.publish()["id"]
        self.install(TEACHER_B)
        self.svc.get(TEACHER_A, share_id, "import")
        self.svc.get(TEACHER_B, share_id)  # only viewing
        self.assertEqual(self.usage_docs(), [])
        self.svc.get(TEACHER_B, share_id, "import")
        self.svc.get(TEACHER_B, share_id, "import")
        docs = self.usage_docs()
        self.assertEqual(len(docs), 1)
        self.assertEqual((docs[0]["kind"], docs[0]["share_id"], docs[0]["actions"]),
                         ("game_content", share_id, ["import"]))

    def test_a_failing_record_does_not_stop_the_import(self):
        share_id = self.publish()["id"]
        self.install(TEACHER_B)
        with mock.patch.object(P, "usage_doc_id", side_effect=RuntimeError("boom")):
            row = self.svc.get(TEACHER_B, share_id, "import")
        self.assertEqual(row["data"], question_set())
        self.assertEqual(row["import_count"], 1)

    def test_game_content_appears_in_the_popular_search(self):
        share_id = self.publish()["id"]
        self.use("game_content", share_id, 2)
        result = self.market.search(TEACHER_B, {"sort": ["popular"], "type": ["game_content"]})
        self.assertEqual([(i["type"], i["id"]) for i in result["items"]], [("game_content", share_id)])
        self.assertEqual(result["items"][0]["popular"], {"teachers": 2})
        self.assertEqual(self.market.search(TEACHER_B, {"sort": ["popular"], "type": ["problem"]})["items"], [])


class PopularSearchTests(PopularBase):
    def seed_ranked(self):
        ids = []
        for index in range(5):
            share_id, _ = self.seed_problem_share(TEACHER_A, index + 1)
            self.use("problem", share_id, 5 - index)  # 5,4,3,2,1 teachers
            ids.append(share_id)
        unused, _ = self.seed_problem_share(TEACHER_A, 50)
        return ids, unused

    def test_order_follows_teacher_count_and_unused_materials_are_absent(self):
        ids, unused = self.seed_ranked()
        result = self.market.search(TEACHER_B, {"sort": ["popular"]})
        self.assertEqual([i["id"] for i in result["items"]], ids)
        self.assertEqual([i["popular"]["teachers"] for i in result["items"]], [5, 4, 3, 2, 1])
        self.assertNotIn(unused, [i["id"] for i in result["items"]])
        self.assertEqual(result["popular_window_days"], 30)
        self.assertIsNone(result["next_cursor"])
        self.assertNotIn("popular_window_days", self.market.search(TEACHER_B, {}))
        for marker in PRIVATE_MARKERS:
            self.assertNotIn(marker, json.dumps(result, ensure_ascii=False, default=str))

    def test_position_cursor_pages_without_gaps_or_repeats(self):
        ids, _ = self.seed_ranked()
        seen, cursor, pages = [], None, 0
        while True:
            query = {"sort": ["popular"], "page_size": ["10"]}
            result = self.market.search(TEACHER_B, query if cursor is None else {**query, "cursor": [cursor]})
            seen += [i["id"] for i in result["items"]]
            pages += 1
            cursor = result["next_cursor"]
            if cursor is None:
                break
            self.assertRegex(cursor, r"^p:[0-9]+$")
        self.assertEqual(seen, ids)
        # A page size of 10 holds all five; check real paging with a 2-item window.
        with mock.patch("cloud.marketplace.PAGE_SIZES", (2, 10)):
            first = self.market.search(TEACHER_B, {"sort": ["popular"], "page_size": ["2"]})
            self.assertEqual([i["id"] for i in first["items"]], ids[:2])
            self.assertEqual(first["next_cursor"], "p:2")
            second = self.market.search(TEACHER_B, {"sort": ["popular"], "page_size": ["2"],
                                                    "cursor": [first["next_cursor"]]})
            self.assertEqual([i["id"] for i in second["items"]], ids[2:4])
            third = self.market.search(TEACHER_B, {"sort": ["popular"], "page_size": ["2"],
                                                   "cursor": [second["next_cursor"]]})
            self.assertEqual([i["id"] for i in third["items"]], ids[4:])
            self.assertIsNone(third["next_cursor"])

    def test_conditions_filter_like_the_newest_search(self):
        ids, _ = self.seed_ranked()
        game_id, record = self.seed_game_share(TEACHER_A, 1)
        self.seed_approved_submission(TEACHER_A, game_id, record)
        self.use("game", game_id, 6)
        everything = [i["id"] for i in self.market.search(TEACHER_B, {"sort": ["popular"]})["items"]]
        self.assertEqual(everything, [game_id] + ids)
        only_games = self.market.search(TEACHER_B, {"sort": ["popular"], "type": ["game"]})
        self.assertEqual([i["id"] for i in only_games["items"]], [game_id])
        only_problems = self.market.search(TEACHER_B, {"sort": ["popular"], "type": ["problem"]})
        self.assertEqual([i["id"] for i in only_problems["items"]], ids)
        by_text = self.market.search(TEACHER_B, {"sort": ["popular"], "q": ["상태 변화 관찰 3"]})
        self.assertEqual([i["id"] for i in by_text["items"]], [ids[2]])
        self.assertEqual(self.market.search(TEACHER_B, {"sort": ["popular"], "subject": ["국어"]})["items"], [])
        bundles = self.market.search(TEACHER_B, {"sort": ["popular"], "type": ["problem"],
                                                 "bundle": ["bundle"]})
        self.assertTrue(all(i["problem_count"] > 1 for i in bundles["items"]))
        self.assertEqual(self.market.search(TEACHER_B, {"sort": ["popular"], "type": ["game"],
                                                           "ready": ["source"]})["items"], [])

    def test_hidden_materials_are_not_listed(self):
        ids, _ = self.seed_ranked()
        self.db.collection("problemShares").document(ids[0]).update({"status": "withdrawn"})
        result = self.market.search(TEACHER_B, {"sort": ["popular"]})
        self.assertEqual([i["id"] for i in result["items"]], ids[1:])

    def test_class_material_kind_is_filtered_the_same_way(self):
        service = ClassMaterialsService(self.db, None)
        self.market.class_materials = service
        for name, review in (("matok01", "approved"), ("matbad1", "pending_review")):
            self.db.collection("classMaterials").document(name).set({
                "id": name, "owner_id": TEACHER_A["id"], "review_status": review, "title": "합성 자료 " + name,
                "version": "v1", "subtype": "document", "subject": "과학", "grade_band": "5학년",
                "published_at": T0.isoformat(), "tags": []})
            self.use("class_material", name, 2)
        result = self.market.search(TEACHER_B, {"sort": ["popular"], "type": ["class_material"]})
        self.assertEqual([i["id"] for i in result["items"]], ["matok01"])
        result = self.market.search(TEACHER_B, {"sort": ["popular"], "type": ["class_material"],
                                                "subject": ["국어"]})
        self.assertEqual(result["items"], [])

    def test_unknown_sort_and_bad_cursors_are_400_and_newest_is_untouched(self):
        self.seed_ranked()
        for query in ({"sort": ["oldest"]}, {"sort": [""]} if False else {"sort": ["POPULAR"]},
                      {"sort": ["popular"], "cursor": ["abc"]},
                      {"sort": ["popular"], "cursor": ["p:-1"]},
                      {"sort": ["popular"], "cursor": ['{"p":["a","b"]}']},
                      {"sort": ["newest"], "cursor": ["p:2"]}):
            self.assertEqual(self.code(self.market.search, TEACHER_B, query),
                             ("INVALID_REQUEST", 400), query)
        newest = self.market.search(TEACHER_B, {"sort": ["newest"]})
        self.assertEqual(len(shared_only(newest["items"])), 6)

    def test_route_accepts_sort_popular(self):
        ids, _ = self.seed_ranked()
        status, payload = TestRoutes.call(self, "/api/marketplace/search?sort=popular&type=problem", TEACHER_B)
        self.assertEqual(status, 200)
        self.assertEqual([i["id"] for i in payload["items"]], ids)
        status, payload = TestRoutes.call(self, "/api/marketplace/search?sort=bogus", TEACHER_B)
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
