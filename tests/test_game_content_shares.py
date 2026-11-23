"""GAME-S1: teacher-to-teacher game content shares (app API, storage, marketplace, backup).

Synthetic data only. No emulator, network or production data.
"""
import hashlib
import json
import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT, ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from cloud import backup_manifest as M  # noqa: E402
from cloud import backup_scope as S  # noqa: E402
from cloud import game_content_shares as G  # noqa: E402
from cloud.game_content_shares import GameContentShareService, dispatch_game_content_share_route  # noqa: E402
from cloud.game_service import GAME_PACKAGE_REVIEWER_ENV  # noqa: E402
from cloud.identity import IdentityError  # noqa: E402
from cloud.server_game_service import _install_id  # noqa: E402
from test_firebase_backup import FakeBucket, FULL_POLICY, build_service, seed  # noqa: E402
from test_marketplace import MarketplaceTestBase, TEACHER_A, TEACHER_B, STUDENT  # noqa: E402

TEACHER_C = {"id": "t_cloud_3", "role": "teacher", "name": "합성 교사 C"}
GUARDIAN = {"id": "g_cloud_1", "role": "guardian", "name": "합성 보호자"}
RUNNER = "tg-edu-runner-3d"
WORLD = "tg-eduworld-3d"
INTERNAL_KEYS = {"object", "generation", "owner_id", "search_blob", "rights_confirmed", "privacy_reviewed",
                 "rights_confirmed_at", "privacy_reviewed_at", "created_at", "updated_at", "withdrawn_reason"}


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 20, 3, 0, tzinfo=timezone.utc)

    def __call__(self):
        self.now = self.now + timedelta(microseconds=1)
        return self.now


def question_set(n=1, **extra):
    return {"format": "edu-runner/question-set", "questions": [{"q": f"{n}+{n}=?", "a": str(n + n)}], **extra}


class GameContentTestBase(MarketplaceTestBase):
    def setUp(self):
        super().setUp()
        self.db.collection("teachers").document("t_cloud_3").set(
            {"id": "t_cloud_3", "uid": "uid_t_3", "email": "t3@school.example", "active": True})
        self.bucket = FakeBucket("media")
        self.clock = Clock()
        self.svc = GameContentShareService(self.db, self.bucket, identity=self.identity, clock=self.clock)

    def install(self, teacher, game_id=RUNNER, kinds=("question_set",), status="installed"):
        install_id = _install_id(teacher["id"], game_id)
        row = {"id": install_id, "install_id": install_id, "source_module_id": game_id,
               "owner_id": teacher["id"], "runtime_type": "server", "status": status, "version": "1.2.0"}
        if kinds is not None:
            row["content_sharing"] = list(kinds)
        self.db.collection("gameModules").document(install_id).set(row)

    def publish(self, teacher=TEACHER_A, data=None, **fields):
        payload = {"game_id": RUNNER, "kind": "question_set", "title": "덧셈 달리기",
                   "description": "두 자리 덧셈", "subject": "수학", "grade_band": "초등 1~2학년",
                   "tags": ["덧셈"], "data": data if data is not None else question_set(),
                   "rights_confirmed": True, "privacy_reviewed": True}
        payload.update(fields)
        return self.svc.publish(teacher, payload)

    def code(self, fn, *args, **kwargs):
        with self.assertRaises(IdentityError) as ctx:
            fn(*args, **kwargs)
        return ctx.exception.code, ctx.exception.status

    def docs(self):
        return self.db.collection(G.COLLECTION)._docs


class PublishRulesTests(GameContentTestBase):
    def setUp(self):
        super().setUp()
        self.install(TEACHER_A)

    def test_both_confirmations_are_required(self):
        for fields in ({"rights_confirmed": False}, {"privacy_reviewed": None}, {"rights_confirmed": "true"}):
            self.assertEqual(self.code(self.publish, **fields), ("SHARE_REVIEW_REQUIRED", 400))
        self.assertEqual(self.docs(), {})

    def test_only_installed_games_with_the_sharing_kind(self):
        self.assertEqual(self.code(self.publish, TEACHER_B), ("GAME_NOT_INSTALLED", 403))
        self.install(TEACHER_B, kinds=None)  # installed, but the approval lists no content_sharing
        self.assertEqual(self.code(self.publish, TEACHER_B), ("GAME_CONTENT_SHARING_NOT_ALLOWED", 403))
        self.assertEqual(self.code(self.publish, kind="lesson"), ("GAME_CONTENT_SHARING_NOT_ALLOWED", 403))
        self.install(TEACHER_C, status="removed")
        self.assertEqual(self.code(self.publish, TEACHER_C), ("GAME_NOT_INSTALLED", 403))
        # Another teacher's install never counts for this teacher.
        self.assertEqual(self.code(self.publish, TEACHER_C, game_id=WORLD), ("GAME_NOT_INSTALLED", 403))
        self.assertEqual(self.docs(), {})

    def test_students_guardians_and_anonymous_are_refused(self):
        for actor in (STUDENT, GUARDIAN, None, {"role": "teacher"}):
            self.assertEqual(self.code(self.publish, actor), ("TEACHER_REQUIRED", 403))

    def test_body_must_be_a_json_object_up_to_one_megabyte(self):
        for bad in ([1, 2], "text", 3, {"x": float("nan")}):
            self.assertEqual(self.code(self.publish, data=bad), ("GAME_CONTENT_INVALID", 400))
        self.assertEqual(self.code(self.svc.publish, TEACHER_A, {
            "game_id": RUNNER, "kind": "question_set", "title": "t", "data": None,
            "rights_confirmed": True, "privacy_reviewed": True}), ("GAME_CONTENT_INVALID", 400))
        exact = {"a": "x" * (G.MAX_BODY_BYTES - len('{"a":""}'))}
        self.assertEqual(len(G.canonical_body(exact)), G.MAX_BODY_BYTES)
        self.assertEqual(self.publish(data=exact)["bytes"], G.MAX_BODY_BYTES)
        over = {"a": "x" * (G.MAX_BODY_BYTES - len('{"a":""}') + 1)}
        self.assertEqual(self.code(self.publish, data=over), ("GAME_CONTENT_TOO_LARGE", 413))

    def test_only_elementary_subjects_and_grade_bands(self):
        for fields in ({"grade_band": "중학교 1학년"}, {"grade_band": "고등 2학년"}, {"subject": "물리학"},
                       {"subject": "기술·가정"}, {"grade_band": "5학년"}):
            self.assertEqual(self.code(self.publish, **fields), ("INVALID_REQUEST", 400), fields)
        self.assertEqual(self.publish(subject="", grade_band="")["status"], "published")
        self.assertEqual(self.publish(data=question_set(2), subject="바른 생활",
                                      grade_band="초등 5~6학년")["status"], "published")

    def test_reviewer_metadata_is_refused(self):
        for key in ("reviewer_id", "reviewed_by", "confirmed_metadata", "reviewer_uid"):
            self.assertEqual(self.code(self.publish, **{key: "x"}), ("REVIEWER_METADATA_FORBIDDEN", 403))

    def test_text_fields_and_identifiers(self):
        self.assertEqual(self.code(self.publish, title=""), ("INVALID_REQUEST", 400))
        self.assertEqual(self.code(self.publish, title="가" * 81), ("INVALID_REQUEST", 400))
        self.assertEqual(self.publish(title="가" * 80)["status"], "published")
        self.assertEqual(self.code(self.publish, description="가" * 501), ("INVALID_REQUEST", 400))
        self.assertEqual(self.code(self.publish, tags=["t"] * 11), ("INVALID_REQUEST", 400))
        self.assertEqual(self.code(self.publish, tags=["가" * 21]), ("INVALID_REQUEST", 400))
        for kind in ("Question", "q", "1set", "a" * 32, "set-1"):
            self.assertEqual(self.code(self.publish, kind=kind), ("INVALID_REQUEST", 400), kind)
        for game_id in ("TG", "../x", "a" * 33, ""):
            self.assertEqual(self.code(self.publish, game_id=game_id), ("INVALID_REQUEST", 400), game_id)

    def test_stored_record_and_body(self):
        result = self.publish()
        row = self.docs()[result["id"]]
        self.assertEqual(row["owner_id"], TEACHER_A["id"])
        self.assertEqual(row["author_name"], "합성 교사 A")
        self.assertEqual(row["game_version"], "1.2.0")
        self.assertEqual(row["object"], f"game-content-shares/{result['id']}/{result['content_sha256']}.json")
        stored, generation = self.bucket.store[row["object"]]
        self.assertEqual(int(generation), row["generation"])
        self.assertEqual(stored, G.canonical_body(question_set()))
        self.assertEqual(hashlib.sha256(stored).hexdigest(), row["content_sha256"])
        self.assertTrue(row["rights_confirmed"] and row["privacy_reviewed"])
        self.assertEqual(row["import_count"], 0)
        self.assertEqual(result["id"], G.share_id_for(TEACHER_A["id"], RUNNER, "question_set", row["content_sha256"]))


class IdempotencyTests(GameContentTestBase):
    def setUp(self):
        super().setUp()
        self.install(TEACHER_A)

    def test_same_content_gives_the_same_document_regardless_of_key_order(self):
        first = self.publish(data={"b": 1, "a": {"y": 2, "x": 1}})
        second = self.publish(data={"a": {"x": 1, "y": 2}, "b": 1})
        self.assertEqual(first["id"], second["id"])
        self.assertFalse(first["already_published"])
        self.assertTrue(second["already_published"])
        self.assertEqual(len(self.docs()), 1)
        # Same content as another kind or game is a different document.
        self.install(TEACHER_A, kinds=("question_set", "map"))
        self.assertNotEqual(self.publish(kind="map", data={"b": 1, "a": {"y": 2, "x": 1}})["id"], first["id"])

    def test_concurrent_identical_publishes_make_one_document(self):
        results, errors = [], []
        barrier = threading.Barrier(4)

        def run():
            barrier.wait()
            try:
                results.append(self.publish())
            except Exception as error:  # pragma: no cover - reported below
                errors.append(error)

        threads = [threading.Thread(target=run) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(len({item["id"] for item in results}), 1)
        self.assertEqual(len(self.docs()), 1)
        self.assertEqual(sum(not item["already_published"] for item in results), 1)

    def test_withdrawn_comes_back_and_hidden_cannot(self):
        share_id = self.publish()["id"]
        self.assertEqual(self.svc.withdraw(TEACHER_A, {"id": share_id})["status"], "withdrawn")
        again = self.publish(title="다시 올림")
        self.assertEqual((again["id"], again["revived"], again["already_published"]), (share_id, True, False))
        row = self.docs()[share_id]
        self.assertEqual((row["status"], row["title"], row["withdrawn_at"]), ("published", "다시 올림", None))
        self.db.collection(G.COLLECTION).document(share_id).update({"status": "hidden"})
        self.assertEqual(self.code(self.publish), ("GAME_CONTENT_SHARE_HIDDEN", 409))
        self.assertEqual(self.docs()[share_id]["status"], "hidden")


class ListAndDetailTests(GameContentTestBase):
    def setUp(self):
        super().setUp()
        self.install(TEACHER_A, kinds=("question_set", "map"))
        self.install(TEACHER_B)
        self.install(TEACHER_A, game_id=WORLD, kinds=("lesson",))

    def test_only_installed_teachers_see_list_and_detail(self):
        share_id = self.publish()["id"]
        self.assertEqual(self.code(self.svc.list, TEACHER_C, {"game_id": RUNNER}), ("GAME_NOT_INSTALLED", 403))
        self.assertEqual(self.code(self.svc.get, TEACHER_C, share_id), ("GAME_NOT_INSTALLED", 403))
        for actor in (STUDENT, GUARDIAN, None):
            self.assertEqual(self.code(self.svc.list, actor, {"game_id": RUNNER}), ("TEACHER_REQUIRED", 403))
            self.assertEqual(self.code(self.svc.get, actor, share_id), ("TEACHER_REQUIRED", 403))
            self.assertEqual(self.code(self.svc.mine, actor), ("TEACHER_REQUIRED", 403))
        self.install(TEACHER_C, game_id=WORLD, kinds=("lesson",))  # a different game does not count
        self.assertEqual(self.code(self.svc.get, TEACHER_C, share_id), ("GAME_NOT_INSTALLED", 403))
        listed = self.svc.list(TEACHER_B, {"game_id": RUNNER})["items"]
        self.assertEqual([row["id"] for row in listed], [share_id])

    def test_responses_carry_public_fields_only(self):
        share_id = self.publish()["id"]
        row = self.svc.list(TEACHER_B, {"game_id": RUNNER})["items"][0]
        detail = self.svc.get(TEACHER_B, share_id)
        mine = self.svc.mine(TEACHER_A)["items"][0]
        for item in (row, detail, mine):
            self.assertFalse(INTERNAL_KEYS & set(item), item)
            self.assertNotIn(TEACHER_A["id"], json.dumps(item, ensure_ascii=False, default=str))
            self.assertNotIn("game-content-shares/", json.dumps(item, ensure_ascii=False, default=str))
        self.assertFalse(row["is_owner"])
        self.assertTrue(mine["is_owner"])
        self.assertEqual(detail["data"], question_set())
        self.assertEqual(row["author_name"], "합성 교사 A")
        self.assertNotIn("data", row)

    def test_other_games_never_mix_and_filters_apply(self):
        a = self.publish(title="덧셈 달리기")["id"]
        b = self.publish(data=question_set(2), title="곱셈 숲", subject="수학", grade_band="초등 3~4학년",
                         tags=["구구단"])["id"]
        c = self.publish(data={"map": 1}, kind="map", title="미로", subject="과학", grade_band="초등 5~6학년")["id"]
        w = self.publish(data={"lesson": 1}, game_id=WORLD, kind="lesson", title="덧셈 수업")["id"]
        ids = lambda q: [row["id"] for row in self.svc.list(TEACHER_A, {"game_id": RUNNER, **q})["items"]]
        self.assertEqual(set(ids({})), {a, b, c})
        self.assertNotIn(w, ids({}))
        self.assertEqual(ids({"kind": "map"}), [c])
        self.assertEqual(ids({"q": "구구단"}), [b])
        self.assertEqual(ids({"q": "달리기"}), [a])
        self.assertEqual(ids({"subject": "과학"}), [c])
        self.assertEqual(ids({"grade_band": "초등 3~4학년"}), [b])
        self.assertEqual(self.code(self.svc.list, TEACHER_A, {"game_id": RUNNER, "grade_band": "중1"}),
                         ("INVALID_REQUEST", 400))
        self.assertEqual(self.code(self.svc.list, TEACHER_A, {}), ("INVALID_REQUEST", 400))
        self.assertEqual([row["id"] for row in self.svc.list(TEACHER_A, {"game_id": WORLD})["items"]], [w])

    def test_cursor_pages_newest_first_without_gaps(self):
        published = []
        for n in range(65):
            if n and n % 40 == 0:
                self.clock.now += timedelta(days=1)  # stay under the daily publish limit
            published.append(self.publish(data=question_set(n), title=f"세트 {n}")["id"])
        seen, cursor, pages = [], None, 0
        while True:
            query = {"game_id": RUNNER, **({"cursor": cursor} if cursor else {})}
            page = self.svc.list(TEACHER_B, query)
            self.assertLessEqual(len(page["items"]), G.LIST_PAGE_SIZE)
            seen.extend(row["id"] for row in page["items"])
            pages += 1
            cursor = page["next_cursor"]
            if not cursor:
                break
        self.assertEqual(pages, 3)
        self.assertEqual(seen, list(reversed(published)))
        for bad in ("!!", "W10", G.GameContentShareService._encode_cursor(("x", "not-a-share"))):
            self.assertEqual(self.code(self.svc.list, TEACHER_B, {"game_id": RUNNER, "cursor": bad}),
                             ("INVALID_REQUEST", 400))

    def test_withdrawn_and_hidden_are_gone_even_with_an_old_cursor(self):
        ids = [self.publish(data=question_set(n))["id"] for n in range(31)]
        first = self.svc.list(TEACHER_B, {"game_id": RUNNER})
        self.assertEqual(len(first["items"]), 30)
        self.svc.withdraw(TEACHER_A, {"id": ids[0]})  # the oldest one is on page two
        second = self.svc.list(TEACHER_B, {"game_id": RUNNER, "cursor": first["next_cursor"]})
        self.assertEqual(second["items"], [])
        self.assertIsNone(second["next_cursor"])
        self.assertEqual(self.code(self.svc.get, TEACHER_B, ids[0]), ("GAME_CONTENT_SHARE_NOT_FOUND", 404))

    def test_unknown_or_malformed_ids_are_not_found(self):
        for share_id in ("0" * 64, "../x", None, "A" * 64):
            self.assertEqual(self.code(self.svc.get, TEACHER_B, share_id), ("GAME_CONTENT_SHARE_NOT_FOUND", 404))
        self.assertEqual(self.code(self.svc.get, TEACHER_B, "0" * 64, "steal"), ("INVALID_REQUEST", 400))


class WithdrawTests(GameContentTestBase):
    def setUp(self):
        super().setUp()
        self.install(TEACHER_A)
        self.install(TEACHER_B)

    def test_only_the_publisher_withdraws(self):
        share_id = self.publish()["id"]
        self.assertEqual(self.code(self.svc.withdraw, TEACHER_B, {"id": share_id}),
                         ("GAME_CONTENT_SHARE_NOT_FOUND", 404))
        self.assertEqual(self.code(self.svc.withdraw, STUDENT, {"id": share_id}), ("TEACHER_REQUIRED", 403))
        self.assertEqual(self.docs()[share_id]["status"], "published")
        self.assertEqual(self.svc.withdraw(TEACHER_A, {"id": share_id})["status"], "withdrawn")
        self.assertEqual(self.svc.list(TEACHER_B, {"game_id": RUNNER})["items"], [])
        self.assertEqual(self.code(self.svc.get, TEACHER_B, share_id), ("GAME_CONTENT_SHARE_NOT_FOUND", 404))
        own = self.svc.get(TEACHER_A, share_id)  # the publisher still sees their withdrawn snapshot
        self.assertEqual((own["status"], own["data"]), ("withdrawn", question_set()))
        self.assertEqual(self.svc.mine(TEACHER_A)["items"][0]["status"], "withdrawn")
        # The body object is kept for report review and backups.
        self.assertIn(self.docs()[share_id]["object"], self.bucket.store)
        # Another teacher cannot overwrite it by publishing identical content: the id differs.
        other = self.publish(TEACHER_B, data=question_set())
        self.assertNotEqual(other["id"], share_id)
        self.assertEqual(self.docs()[share_id]["owner_id"], TEACHER_A["id"])


class ReportAndReviewTests(GameContentTestBase):
    def setUp(self):
        super().setUp()
        self.install(TEACHER_A)
        self.install(TEACHER_B)

    def test_report_then_hide_removes_it_and_the_owner_sees_hidden(self):
        share_id = self.publish()["id"]
        first = self.svc.report(TEACHER_B, share_id, {"reason": "저작권이 의심됩니다."})
        again = self.market.report_game_content_share(TEACHER_B, share_id, {"reason": "다른 사유"})
        self.assertEqual((first["id"], first["already_reported"]), (again["id"], False))
        self.assertTrue(again["already_reported"])
        self.assertEqual(self.code(self.svc.report, TEACHER_A, share_id, {"reason": "내 것"}),
                         ("CANNOT_REPORT_OWN_GAME_CONTENT", 400))
        self.assertEqual(self.code(self.svc.report, TEACHER_B, share_id, {"reason": ""}),
                         ("INVALID_REPORT_REASON", 400))
        self.assertEqual(self.code(self.svc.report, STUDENT, share_id, {"reason": "x"}), ("TEACHER_REQUIRED", 403))
        report = self.db.collection(G.REPORT_COLLECTION).document(first["id"]).get().to_dict()
        self.assertEqual((report["share_type"], report["reported_owner_id"], report["owner_id"]),
                         ("game_content", TEACHER_A["id"], TEACHER_B["id"]))
        with mock.patch.dict("os.environ", {GAME_PACKAGE_REVIEWER_ENV: "uid_t_3"}):
            listed = self.market.list_problem_share_reports(TEACHER_C)["reports"]
            self.assertIn(("game_content", first["id"]), {(r["report_type"], r["id"]) for r in listed})
            self.assertEqual(self.code(self.market.review_problem_share_report, TEACHER_B, first["id"],
                                       {"decision": "withdrawn"}), ("GAME_REVIEWER_REQUIRED", 403))
            result = self.market.review_problem_share_report(TEACHER_C, first["id"], {"decision": "withdrawn",
                                                                                     "note": "숨김"})
        self.assertEqual(result, {"id": first["id"], "status": "withdrawn", "share_id": share_id})
        self.assertEqual(self.docs()[share_id]["status"], "hidden")
        self.assertEqual(self.svc.list(TEACHER_B, {"game_id": RUNNER})["items"], [])
        for actor in (TEACHER_A, TEACHER_B):
            self.assertEqual(self.code(self.svc.get, actor, share_id), ("GAME_CONTENT_SHARE_NOT_FOUND", 404))
        mine = self.svc.mine(TEACHER_A)["items"][0]
        self.assertEqual((mine["status"], mine["hidden"]), ("hidden", True))
        self.assertEqual(self.code(self.market.item, TEACHER_B, "game_content", share_id),
                         ("GAME_CONTENT_SHARE_NOT_FOUND", 404))
        self.assertEqual(self.code(self.svc.report, TEACHER_C, share_id, {"reason": "x"}),
                         ("GAME_CONTENT_SHARE_NOT_FOUND", 404))
        self.assertEqual(self.svc.withdraw(TEACHER_A, {"id": share_id})["status"], "hidden")
        self.assertEqual(self.code(self.publish), ("GAME_CONTENT_SHARE_HIDDEN", 409))
        self.assertEqual(self.market.search(TEACHER_B, {"type": ["game_content"]})["items"], [])

    def test_dismissed_report_keeps_it_published(self):
        share_id = self.publish()["id"]
        report = self.svc.report(TEACHER_B, share_id, {"reason": "확인 요청"})
        with mock.patch.dict("os.environ", {GAME_PACKAGE_REVIEWER_ENV: "uid_t_3"}):
            self.market.review_problem_share_report(TEACHER_C, report["id"], {"decision": "dismissed"})
        self.assertEqual(self.docs()[share_id]["status"], "published")

    def test_a_report_pointing_at_another_type_is_refused(self):
        share_id = self.publish()["id"]
        report = self.svc.report(TEACHER_B, share_id, {"reason": "확인 요청"})
        self.db.collection(G.REPORT_COLLECTION).document(report["id"]).update({"share_type": "problem"})
        with mock.patch.dict("os.environ", {GAME_PACKAGE_REVIEWER_ENV: "uid_t_3"}):
            self.assertEqual(self.code(self.market.review_problem_share_report, TEACHER_C, report["id"],
                                       {"decision": "withdrawn"}), ("MARKETPLACE_REPORT_TARGET_CHANGED", 409))
        self.assertEqual(self.docs()[share_id]["status"], "published")


class BodyIntegrityTests(GameContentTestBase):
    def setUp(self):
        super().setUp()
        self.install(TEACHER_A)
        self.install(TEACHER_B)

    def test_body_round_trip_and_tampering(self):
        data = {"z": [1, 2, {"한글": "값"}], "a": None, "m": {"b": True, "a": 1.5}}
        share_id = self.publish(data=data)["id"]
        self.assertEqual(self.svc.get(TEACHER_B, share_id)["data"], data)
        path = self.docs()[share_id]["object"]
        tampered = json.dumps({"z": "바뀐 내용"}).encode("utf-8")
        self.bucket.store[path] = (tampered, self.bucket.store[path][1])
        with self.assertRaises(IdentityError) as ctx:
            self.svc.get(TEACHER_B, share_id)
        self.assertEqual((ctx.exception.code, ctx.exception.status), ("GAME_CONTENT_BODY_INVALID", 503))
        self.assertNotIn("바뀐", str(ctx.exception))
        del self.bucket.store[path]
        self.assertEqual(self.code(self.svc.get, TEACHER_B, share_id), ("GAME_CONTENT_BODY_INVALID", 503))

    def test_a_record_pointing_outside_its_path_is_refused(self):
        share_id = self.publish()["id"]
        self.db.collection(G.COLLECTION).document(share_id).update({"object": "server-game-states/x/y.json"})
        self.assertEqual(self.code(self.svc.get, TEACHER_B, share_id), ("GAME_CONTENT_BODY_INVALID", 503))

    def test_a_failed_upload_check_creates_no_record(self):
        original = FakeBucket.blob

        def corrupt(bucket, name, generation=None):
            blob = original(bucket, name, generation)
            upload = blob.upload_from_string

            def bad_upload(payload, **kwargs):
                return upload(b"{}", **kwargs)
            blob.upload_from_string = bad_upload
            return blob

        with mock.patch.object(FakeBucket, "blob", corrupt):
            self.assertEqual(self.code(self.publish), ("GAME_CONTENT_STORE_FAILED", 503))
        self.assertEqual(self.docs(), {})

    def test_no_bucket_is_a_clear_error(self):
        svc = GameContentShareService(self.db, None, identity=self.identity, clock=self.clock)
        self.assertEqual(self.code(svc.publish, TEACHER_A, {
            "game_id": RUNNER, "kind": "question_set", "title": "t", "data": {},
            "rights_confirmed": True, "privacy_reviewed": True}), ("GAME_CONTENT_STORAGE_UNAVAILABLE", 503))


class LimitTests(GameContentTestBase):
    def setUp(self):
        super().setUp()
        self.install(TEACHER_A)
        self.install(TEACHER_B)

    def test_two_hundred_published_per_teacher(self):
        for n in range(G.MAX_PUBLISHED_PER_TEACHER):
            ident = f"{n:064x}"
            self.db.collection(G.COLLECTION).document(ident).set(
                {"id": ident, "owner_id": TEACHER_A["id"], "status": "published", "game_id": RUNNER})
        self.assertEqual(self.code(self.publish), ("GAME_CONTENT_SHARE_LIMIT", 429))
        self.db.collection(G.COLLECTION).document(f"{0:064x}").update({"status": "withdrawn"})
        self.assertEqual(self.publish()["status"], "published")
        self.assertEqual(self.publish(TEACHER_B)["status"], "published")  # per teacher

    def test_fifty_publishes_a_day(self):
        for n in range(G.MAX_PUBLISH_PER_DAY):
            self.publish(data=question_set(n))
        self.assertEqual(self.code(self.publish, data=question_set(999)), ("GAME_CONTENT_DAILY_PUBLISH_LIMIT", 429))
        # Re-sending something already published is not a new publish.
        self.assertTrue(self.publish(data=question_set(0))["already_published"])
        self.clock.now += timedelta(days=1)
        self.assertEqual(self.publish(data=question_set(999))["status"], "published")

    def test_five_hundred_detail_reads_a_day(self):
        share_id = self.publish()["id"]
        ref, _ = self.svc._usage_ref(TEACHER_B["id"], self.clock.now)
        ref.set({"owner_id": TEACHER_B["id"], "detail_count": G.MAX_DETAIL_PER_DAY - 1})
        self.assertEqual(self.svc.get(TEACHER_B, share_id)["id"], share_id)
        self.assertEqual(self.code(self.svc.get, TEACHER_B, share_id), ("GAME_CONTENT_DAILY_READ_LIMIT", 429))
        self.assertEqual(self.svc.get(TEACHER_A, share_id)["id"], share_id)  # per teacher
        self.clock.now += timedelta(days=1)
        self.assertEqual(self.svc.get(TEACHER_B, share_id)["id"], share_id)

    def test_import_is_counted_once_a_day_per_teacher(self):
        share_id = self.publish()["id"]
        self.install(TEACHER_C)
        self.assertEqual(self.svc.get(TEACHER_B, share_id, "import")["import_count"], 1)
        self.assertEqual(self.svc.get(TEACHER_B, share_id, "import")["import_count"], 1)
        self.assertEqual(self.svc.get(TEACHER_B, share_id)["import_count"], 1)
        self.assertEqual(self.svc.get(TEACHER_C, share_id, "import")["import_count"], 2)
        self.assertEqual(self.svc.get(TEACHER_A, share_id, "import")["import_count"], 2)  # the owner is not counted
        self.clock.now += timedelta(days=1)
        self.assertEqual(self.svc.get(TEACHER_B, share_id, "import")["import_count"], 3)
        self.assertEqual(self.docs()[share_id]["import_count"], 3)


class MarketplaceGameContentTests(GameContentTestBase):
    def setUp(self):
        super().setUp()
        self.install(TEACHER_A)

    def test_search_lists_public_fields_without_body(self):
        share_id = self.publish()["id"]
        problem_id, _ = self.seed_problem_share(TEACHER_B, 1)
        result = self.market.search(TEACHER_C, {"type": ["all"]})
        rows = [row for row in result["items"] if row["type"] == "game_content"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(set(rows[0]), {"type", "id", "title", "description", "subject", "grade_band", "tags",
                                        "game_id", "kind", "bytes", "published_at", "is_owner", "cover"})
        self.assertIsNone(rows[0]["cover"])  # MKCOVER: the row always carries the cover key, empty without one
        self.assertEqual((rows[0]["id"], rows[0]["game_id"], rows[0]["is_owner"]), (share_id, RUNNER, False))
        self.assertIn(problem_id, [row["id"] for row in result["items"]])
        only = self.market.search(TEACHER_A, {"type": ["game_content"], "q": ["덧셈"]})["items"]
        self.assertEqual([(row["id"], row["is_owner"]) for row in only], [(share_id, True)])
        self.assertEqual(self.market.search(TEACHER_A, {"type": ["game_content"], "q": ["없는말"]})["items"], [])
        # Filters that only fit games or problems leave game content out.
        self.assertEqual([r for r in self.market.search(TEACHER_A, {"type": ["all"], "runtime": ["server"]})["items"]
                          if r["type"] == "game_content"], [])
        self.assertEqual([r for r in self.market.search(TEACHER_A, {"type": ["game"]})["items"]
                          if r["type"] == "game_content"], [])

    def test_item_is_public_and_download_is_refused(self):
        share_id = self.publish()["id"]
        item = self.market.item(TEACHER_C, "game_content", share_id)  # not installed: public fields only
        self.assertNotIn("data", item)
        self.assertFalse(INTERNAL_KEYS & set(item))
        self.assertFalse(item["can_download"])
        for share in (share_id, "0" * 64, "../../x"):
            self.assertEqual(self.code(self.market.download, TEACHER_C, "game_content", share),
                             ("GAME_CONTENT_IMPORT_IN_GAME", 409))
        self.svc.withdraw(TEACHER_A, {"id": share_id})
        self.assertEqual(self.code(self.market.item, TEACHER_C, "game_content", share_id),
                         ("GAME_CONTENT_SHARE_NOT_FOUND", 404))
        self.assertEqual(self.market.search(TEACHER_C, {"type": ["game_content"]})["items"], [])
        self.assertEqual(self.code(self.market.item, STUDENT, "game_content", share_id)[1], 403)
        self.assertEqual(self.code(self.market.search, STUDENT, {"type": ["game_content"]})[1], 403)

    def test_cursor_pages_through_game_content_and_old_cursors_skip_it(self):
        made = [self.publish(data=question_set(n))["id"] for n in range(25)]
        seen, cursor = [], None
        while True:
            query = {"type": ["game_content"], "page_size": ["10"]}
            if cursor:
                query["cursor"] = [cursor]
            page = self.market.search(TEACHER_B, query)
            seen.extend(row["id"] for row in page["items"])
            cursor = page["next_cursor"]
            if not cursor:
                break
        self.assertEqual(seen, list(reversed(made)))
        for n in range(12):
            self.seed_problem_share(TEACHER_B, n)
        old_cursor = json.dumps({"p": None, "g": None, "s": None})  # made before game content existed
        page = self.market.search(TEACHER_B, {"type": ["all"], "page_size": ["10"], "cursor": [old_cursor]})
        self.assertTrue(page["items"])
        self.assertFalse([row for row in page["items"] if row["type"] == "game_content"])
        for bad in ({"c": "x"}, {"done": ["z"]}, {"q": None}):
            self.assertEqual(self.code(self.market.search, TEACHER_B, {"cursor": [json.dumps(bad)]}),
                             ("INVALID_REQUEST", 400))


class GatewayLibraryEndToEndTests(GameContentTestBase):
    """GAME-S2: the game screen's requests, through ServerGameService.library_gateway, reach this service."""

    IMAGE = "us-central1-docker.pkg.dev/synthetic/untrusted-games/runner@sha256:" + "a" * 64

    def setUp(self):
        super().setUp()
        import os
        from cloud.server_game_service import ENABLED_ENV_VAR, ServerGameService
        patcher = mock.patch.dict(os.environ, {ENABLED_ENV_VAR: "1"})
        patcher.start()
        self.addCleanup(patcher.stop)
        # identity=None: class checks and names read Firestore directly (the same fallbacks as production).
        self.server = ServerGameService(self.db, None, None, session_secret="s" * 32,
                                        runtime_token_provider=lambda audience: "synthetic-token")
        for teacher in (TEACHER_A, TEACHER_B):
            row = self.db.collection("teachers").document(teacher["id"]).get().to_dict()
            self.db.collection("teachers").document(teacher["id"]).set({**row, "name": teacher["name"]})

    def room(self, teacher, game_id=RUNNER, kinds=("question_set",), role="teacher", actor=None):
        """An open room of `game_id` in the teacher's class and one exchanged gateway session."""
        import time
        class_id = "class_" + teacher["id"]
        self.db.collection("classes").document(class_id).set(
            {"id": class_id, "owner_id": teacher["id"], "active": True})
        self.install(teacher, game_id, kinds)
        submission_id = "sub-" + game_id
        self.db.collection("serverGameSubmissions").document(submission_id).set({
            "owner_id": "t_operator", "status": "deployed",
            "approval": {"build_artifact_digest": self.IMAGE, "permissions": {"content_sharing": list(kinds)}}})
        actor = actor or teacher
        if role == "student":
            self.db.collection("classMemberships").document(f"{class_id}__{actor['id']}").set({"active": True})
        self.db.collection("gameRooms").document(game_id + "__" + class_id).set({
            "class_id": class_id, "status": "running", "run_id": "run-1", "room_code": "ROOM-1",
            "participants": {actor["id"]: {}} if role == "student" else {},
            "runtime_snapshot": {"runtime_type": "server", "owner_id": teacher["id"], "source_module_id": game_id,
                                 "submission_id": submission_id, "version": "1.2.0", "image_digest": self.IMAGE,
                                 "cloud_run_url": "https://synthetic-runner.us-central1.run.app",
                                 "content_sharing": list(kinds)}})
        session_id, token = hashlib.md5((actor["id"] + game_id).encode()).hexdigest(), "t" * 43
        self.db.collection("serverGameSessions").document(session_id).set({
            "ticket_id": session_id, "actor_id": actor["id"], "role": role, "game_id": game_id,
            "class_id": class_id, "room_code": "ROOM-1", "run_id": "run-1", "version": "1.2.0",
            "submission_id": submission_id, "image_digest": self.IMAGE, "expires_at": int(time.time()) + 600,
            "session_hash": hashlib.sha256(token.encode()).hexdigest()})
        return {"session_id": session_id, "session": token}

    def call(self, session, op, args=None):
        return self.server.library_gateway({**session, "op": op, "args": args or {}}, lambda: self.svc)

    def refused(self, session, op, args=None):
        with self.assertRaises(IdentityError) as ctx:
            self.call(session, op, args)
        return ctx.exception.code, ctx.exception.status

    def item(self, n=1, **fields):
        return {"kind": "question_set", "title": f"덧셈 달리기 {n}", "subject": "수학",
                "grade_band": "초등 1~2학년", "data": question_set(n), "rights_confirmed": True,
                "privacy_reviewed": True, **fields}

    def test_publish_list_import_withdraw_report_between_two_teachers(self):
        a, b = self.room(TEACHER_A), self.room(TEACHER_B)
        # A asks for another game's name: the session's game is used.
        first = self.call(a, "publish", self.item(1, game_id=WORLD))
        second = self.call(a, "publish", self.item(2))
        self.assertEqual(self.docs()[first["id"]]["game_id"], RUNNER)
        self.assertEqual(self.docs()[first["id"]]["author_name"], "합성 교사 A")
        listed = self.call(b, "list")["items"]
        self.assertEqual({row["id"] for row in listed}, {first["id"], second["id"]})
        self.assertTrue(all(not row["is_owner"] for row in listed))
        got = self.call(b, "get", {"id": first["id"], "purpose": "import"})
        self.assertEqual(got["data"], question_set(1))
        self.assertEqual(got["import_count"], 1)
        self.assertEqual(self.call(a, "withdraw", {"id": first["id"]})["status"], "withdrawn")
        self.assertEqual([row["id"] for row in self.call(b, "list")["items"]], [second["id"]])
        self.assertEqual(self.refused(b, "get", {"id": first["id"]}), ("GAME_CONTENT_SHARE_NOT_FOUND", 404))
        report = self.call(b, "report", {"id": second["id"], "reason": "문제 오류가 있습니다."})
        self.assertEqual(report["status"], "open")
        self.assertEqual(self.refused(a, "report", {"id": second["id"], "reason": "x"}),
                         ("CANNOT_REPORT_OWN_GAME_CONTENT", 400))
        mine = self.call(a, "mine")["items"]
        self.assertEqual({row["id"]: row["status"] for row in mine},
                         {first["id"]: "withdrawn", second["id"]: "published"})
        # Nothing internal reaches the game.
        for answer in (listed, got, mine):
            self.assertFalse(INTERNAL_KEYS & set().union(*(row.keys() for row in (
                answer if isinstance(answer, list) else [answer]))))

    def test_one_game_never_reaches_another_games_content(self):
        runner = self.room(TEACHER_A)
        world = self.room(TEACHER_A, WORLD, kinds=("lesson",))
        lesson = self.call(world, "publish", self.item(1, kind="lesson"))
        quiz = self.call(runner, "publish", self.item(2))
        self.assertEqual(self.docs()[lesson["id"]]["game_id"], WORLD)
        for op, args in (("get", {"id": lesson["id"]}), ("withdraw", {"id": lesson["id"]}),
                         ("report", {"id": lesson["id"], "reason": "x"})):
            self.assertEqual(self.refused(runner, op, args), ("GAME_CONTENT_SHARE_NOT_FOUND", 404))
        self.assertEqual([row["id"] for row in self.call(runner, "list")["items"]], [quiz["id"]])
        self.assertEqual([row["id"] for row in self.call(runner, "mine")["items"]], [quiz["id"]])
        self.assertEqual(self.refused(runner, "publish", self.item(3, kind="lesson")),
                         ("GAME_CONTENT_SHARING_NOT_ALLOWED", 403))
        self.assertEqual(self.docs()[lesson["id"]]["status"], "published")

    def test_students_and_teachers_without_the_game(self):
        student = self.room(TEACHER_A, role="student", actor=STUDENT)
        for op in ("list", "get", "publish", "withdraw", "mine", "report"):
            self.assertEqual(self.refused(student, op, self.item()), ("TEACHER_REQUIRED", 403))
        # Teacher C has no session for the game at all: a made-up session is refused like authorize.
        self.assertEqual(self.refused({"session_id": "c" * 32, "session": "x" * 43}, "list"),
                         ("GAME_SESSION_INVALID", 401))
        self.assertEqual(self.docs(), {})


class ScopeAndDeployTests(unittest.TestCase):
    def test_backup_scope_rules(self):
        self.assertTrue(S.validate_coverage())
        share_rule = S.rule_for("gameContentShares")
        self.assertEqual(share_rule.links, ((S.WHERE_TEACHER, "owner_id"),))
        self.assertTrue(share_rule.storage)
        self.assertEqual(share_rule.links, S.rule_for("problemShares").links)
        report_rule = S.rule_for("gameContentShareReports")
        self.assertEqual((report_rule.links, report_rule.privacy),
                         (S.rule_for("problemShareReports").links, S.rule_for("problemShareReports").privacy))
        self.assertEqual(S.STORAGE_PREFIXES["gameContentShares"], G.OBJECT_PREFIX)
        for name in ("gameContentShareUsage", "gameContentShareImports"):
            self.assertEqual(S.rule_for(name).links, ())
        for name in (G.COLLECTION, G.REPORT_COLLECTION, G.USAGE_COLLECTION, G.IMPORT_COLLECTION):
            self.assertIn(name, S.KNOWN_COLLECTIONS)
        import cloud.backup_service as BS
        self.assertNotIn("gameContentShares", BS.RESTORE_COLLECTIONS)

    def test_client_rules_block_every_path(self):
        firestore = (ROOT / "cloud" / "firestore.rules").read_text(encoding="utf-8")
        storage = (ROOT / "cloud" / "storage.rules").read_text(encoding="utf-8")
        self.assertIn("match /{document=**}", firestore)
        self.assertIn("match /{allPaths=**}", storage)
        for text in (firestore, storage):
            self.assertIn("allow read, write: if false;", text)
            self.assertEqual(text.count("allow "), 1)

    def test_new_module_is_deployed(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import firebase_deploy
        self.assertIn("cloud/game_content_shares.py", firebase_deploy.SOURCE_FILES)
        allow = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("!cloud/game_content_shares.py", allow)

    def test_indexes_cover_the_queries(self):
        data = json.loads((ROOT / "cloud" / "firestore.indexes.json").read_text(encoding="utf-8"))
        fields = [[f["fieldPath"] for f in item["fields"]] for item in data["indexes"]
                  if item["collectionGroup"] == "gameContentShares"]
        for expected in (["owner_id", "published_at", "__name__"], ["status", "published_at", "__name__"],
                         ["game_id", "status", "published_at", "__name__"]):
            self.assertIn(expected, fields)


class BackupBodyTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = build_service()
        seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        self.service.save_policy(self.actor, dict(FULL_POLICY))

    def add_share(self, owner, data, status="published"):
        raw = G.canonical_body(data)
        sha = hashlib.sha256(raw).hexdigest()
        share_id = G.share_id_for(owner, RUNNER, "question_set", sha)
        path = G.object_path_for(share_id, sha)
        self.media.put(path, raw)
        self.db.collection("gameContentShares").document(share_id).set({
            "id": share_id, "owner_id": owner, "game_id": RUNNER, "kind": "question_set", "status": status,
            "title": "세트", "content_sha256": sha, "bytes": len(raw), "object": path,
            "generation": int(self.media.store[path][1])})
        return share_id, raw

    def test_bodies_of_the_teachers_shares_are_backed_up(self):
        mine, raw = self.add_share("t1", {"q": 1})
        withdrawn, raw_w = self.add_share("t1", {"q": 2}, status="hidden")
        self.add_share("t2", {"q": 3})
        result = self.service.create_backup(self.actor, {"idempotency_key": "game-content", "deadline_seconds": 55})
        self.assertEqual(result["status"], "complete", result)
        run = self.db.collection("backupRuns").document(result["run_id"]).get().to_dict()
        manifest = self.service._load_manifest(run)
        counts = {item["collection"]: item["expected_documents"] for item in manifest["scope"]["collections"]}
        self.assertEqual(counts.get("gameContentShares"), 2)
        entries = {e["id"]: e for e in manifest["media"] if e["collection"] == "gameContentShares"}
        self.assertEqual(set(entries), {mine, withdrawn})
        self.assertEqual(self.service._read_object(self.backup, entries[mine]["object"])[0], raw)
        self.assertEqual(entries[withdrawn]["sha256"], M.sha256_hex(raw_w))

    def test_backup_refuses_a_body_that_does_not_match_its_record(self):
        read = self.service._read_referenced_media
        share_id, raw = self.add_share("t1", {"q": 1})
        row = self.db.collection("gameContentShares").document(share_id).get().to_dict()
        self.assertEqual(read(self.media, "gameContentShares", share_id, row)[0], raw)
        for change in ({"object": "attachments/att1"}, {"content_sha256": "0" * 64}, {"bytes": 1},
                       {"generation": row["generation"] + 5}):
            with self.assertRaises(IdentityError) as ctx:
                read(self.media, "gameContentShares", share_id, {**row, **change})
            self.assertEqual(ctx.exception.code, "BACKUP_MEDIA_UNAVAILABLE", change)


class FakeHandler:
    def __init__(self, command, path, body=None, origin=""):
        self.command = command
        self.path = path
        self.headers = {"Origin": origin} if origin else {}
        self._body = body
        self.sent = None

    def cookie_value(self):
        return "cookie"

    def send_json(self, status, payload):
        self.sent = (status, payload)

    def identity_error(self, error):
        self.sent = (error.status, {"error": str(error), "code": error.code})

    def read_json(self, max_bytes=16384):
        return self._body


class RouteTests(GameContentTestBase):
    def dispatch(self, actor, command, path, body=None, origin=""):
        handler = FakeHandler(command, path, body, origin)
        identity = mock.Mock()
        identity.session.return_value = actor
        settings = mock.Mock(public_origin="https://app.example")
        handled = dispatch_game_content_share_route(handler, path.split("?")[0], settings=settings,
                                                    identity_provider=lambda: identity,
                                                    service_provider=lambda: self.svc)
        return handled, handler.sent

    def test_routes(self):
        self.install(TEACHER_A)
        self.install(TEACHER_B)
        handled, sent = self.dispatch(TEACHER_A, "POST", "/api/essay/game-content-share-publish", {
            "game_id": RUNNER, "kind": "question_set", "title": "덧셈", "data": question_set(),
            "rights_confirmed": True, "privacy_reviewed": True})
        self.assertTrue(handled)
        self.assertEqual(sent[0], 200)
        share_id = sent[1]["id"]
        _, sent = self.dispatch(TEACHER_B, "GET", f"/api/essay/game-content-shares?game_id={RUNNER}")
        self.assertEqual([row["id"] for row in sent[1]["items"]], [share_id])
        _, sent = self.dispatch(TEACHER_B, "GET", f"/api/essay/game-content-share-detail?id={share_id}&purpose=import")
        self.assertEqual((sent[0], sent[1]["data"], sent[1]["import_count"]), (200, question_set(), 1))
        _, sent = self.dispatch(TEACHER_A, "GET", "/api/essay/my-game-content-shares")
        self.assertEqual(sent[1]["items"][0]["id"], share_id)
        _, sent = self.dispatch(TEACHER_B, "POST", "/api/essay/game-content-share-report",
                                {"id": share_id, "reason": "확인"})
        self.assertEqual(sent[0], 200)
        _, sent = self.dispatch(TEACHER_A, "POST", "/api/essay/game-content-share-withdraw", {"id": share_id})
        self.assertEqual(sent, (200, {"id": share_id, "status": "withdrawn"}))
        for actor in (STUDENT, GUARDIAN):
            _, sent = self.dispatch(actor, "GET", f"/api/essay/game-content-shares?game_id={RUNNER}")
            self.assertEqual(sent[0], 403)
        _, sent = self.dispatch(TEACHER_A, "POST", "/api/essay/game-content-share-withdraw", {"id": share_id},
                                origin="https://evil.example")
        self.assertEqual(sent[1]["code"], "ORIGIN_REJECTED")
        self.assertEqual(self.dispatch(TEACHER_A, "GET", "/api/essay/game-content-share-publish"), (False, None))
        self.assertEqual(self.dispatch(TEACHER_A, "GET", "/api/essay/problem-shares"), (False, None))
        self.assertEqual(self.dispatch(TEACHER_A, "GET", "/api/games/content-sets"), (False, None))


if __name__ == "__main__":
    unittest.main()
