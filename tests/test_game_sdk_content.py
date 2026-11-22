"""Content sets for static SDK games (the "content" permission): start with a set, the student content
projection, server-side pair checks and the cap on the reported result. Synthetic, in-memory Firestore double."""
import json
from pathlib import Path
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_game_products import CLASS_B, CLASS_C
from test_game_sdk_bridge import OTHER_STUDENT, SdkBridgeBase
from test_marketplace import STUDENT, TEACHER_A, TEACHER_B
from cloud import game_service as gs

CONTENT = ("result", "progress", "save", "content")


def matching_item(problem_id, pairs=3, extra_left=0):
    left = [{"id": f"l{i}", "text": f"왼쪽{i}"} for i in range(pairs + extra_left)]
    right = [{"id": f"r{i}", "text": f"오른쪽{i}"} for i in range(pairs + extra_left)]
    return {"source_problem_id": problem_id, "source_version": 1, "title": f"문항 {problem_id}",
            "question_type": "matching",
            "question_config": {"left_items": left, "right_items": right,
                                "pairs": [{"left_id": f"l{i}", "right_id": f"r{i}"} for i in range(pairs)],
                                "points_per_pair": 1, "max_score": pairs}}


def set_doc(set_id, items, owner=TEACHER_B["id"], class_id=CLASS_B, title="낱말 세트"):
    return {"id": set_id, "owner_id": owner, "class_id": class_id, "title": title, "version": 1,
            "immutable": True, "items": items, "question_count": len(items)}


class ContentBase(SdkBridgeBase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"THINKGROW_SECRET_MASTER_KEY": "synthetic-test-key"})
        env.start()
        self.addCleanup(env.stop)
        self.sets = self.db.collection("gameContentSets")
        self.sets.document("set1").set(set_doc("set1", [matching_item("p1"), matching_item("p2", extra_left=1)]))

    def install(self, module_id="mod-content", permissions=CONTENT):
        self.games.settings = None
        _, share_id = self.submit_sdk(module_id, permissions=permissions)
        self.install_id = self.install_share(TEACHER_B, share_id)["install_id"]
        # The matching card ids need the service settings (the key itself comes from the environment).
        self.games.settings = types.SimpleNamespace(mode="test")
        return self.install_id

    def start_with(self, set_id=None, teacher=TEACHER_B):
        payload = {"class_id": CLASS_B}
        if set_id is not None:
            payload["content_set_id"] = set_id
        return self.games.start_game(teacher, self.install_id, payload)

    def open_content(self, set_id="set1", permissions=CONTENT):
        self.install(permissions=permissions)
        self.start_with(set_id)
        self.join()
        self.join(OTHER_STUDENT)

    def join(self, student=STUDENT, run_id=None):
        self.room_ref().update({"participants": {**(self.room_ref().get().to_dict().get("participants") or {}),
                                                  student["id"]: {"name": student["name"], "run_id": run_id or self.run_id()}}})

    def content(self, student=STUDENT):
        return self.games.get_sdk_content(student, self.install_id, CLASS_B, self.run_id())

    def check(self, student=STUDENT, **fields):
        payload = {"class_id": CLASS_B, "run_id": self.run_id()}
        payload.update(fields)
        return self.games.check_sdk_pair(student, self.install_id, payload)

    def sid_maps(self, student, item_id):
        from cloud.question_types import get_matching_student_id_maps
        config = self.sets.document("set1").get().to_dict()
        config = next(i for i in config["items"] if i["source_problem_id"] == item_id)["question_config"]
        o2l, o2r, _, _ = get_matching_student_id_maps(
            config, student_id=student["id"], assignment_id=self.run_id(), problem_id=item_id,
            id_secret=self.games._matching_secret())
        return o2l, o2r

    def check_orig(self, left, right, item_id="p1", student=STUDENT):
        o2l, o2r = self.sid_maps(student, item_id)
        return self.check(student, item_id=item_id, left_id=o2l[left], right_id=o2r[right])

    def progress_doc(self, student=STUDENT):
        ref = self.db.collection("gameSdkContentProgress").document(
            f"{self.install_id}__{CLASS_B}__{self.run_id()}__{student['id']}")
        snap = ref.get()
        return snap.to_dict() if snap.exists else None


class StartWithSetTests(ContentBase):
    def test_start_stores_set_and_a_plain_restart_drops_it(self):
        self.install()
        self.start_with("set1")
        room = self.room_ref().get().to_dict()
        self.assertEqual((room["content_set_id"], room["content_set_version"], room["content_set_title"]),
                         ("set1", 1, "낱말 세트"))
        listed = {g["id"]: g for g in self.games.get_status(TEACHER_B, CLASS_B)["games"]}[self.install_id]
        self.assertEqual(listed["content_set"], {"id": "set1", "title": "낱말 세트"})
        self.assertIn("content", listed["sdk_permissions"])
        self.start_with()
        room = self.room_ref().get().to_dict()
        self.assertNotIn("content_set_id", room)
        listed = {g["id"]: g for g in self.games.get_status(TEACHER_B, CLASS_B)["games"]}[self.install_id]
        self.assertIsNone(listed["content_set"])

    def test_game_without_the_permission_is_refused(self):
        self.install(permissions=("result", "progress", "save"))
        self.assertEqual(self.error_of(self.start_with, "set1"), (400, "CONTENT_NOT_SUPPORTED"))

    def test_built_in_game_is_refused(self):
        with self.assertRaises(gs.IdentityError) as raised:
            self.games.start_game(TEACHER_B, "pico", {"class_id": CLASS_B, "content_set_id": "set1"})
        self.assertNotEqual(raised.exception.code, "CONTENT_SET_NOT_FOUND")

    def test_other_teachers_or_other_classes_set_is_not_found(self):
        self.install()
        self.sets.document("theirs").set(set_doc("theirs", [matching_item("p1")], owner=TEACHER_A["id"]))
        self.sets.document("otherclass").set(set_doc("otherclass", [matching_item("p1")], class_id=CLASS_C))
        for set_id in ("theirs", "otherclass", "missing"):
            self.assertEqual(self.error_of(self.start_with, set_id), (404, "CONTENT_SET_NOT_FOUND"), set_id)

    def test_set_without_a_matching_item_is_refused(self):
        self.install()
        other = matching_item("p9")
        other["question_type"] = "true_false"
        self.sets.document("nomatch").set(set_doc("nomatch", [other]))
        self.assertEqual(self.error_of(self.start_with, "nomatch"), (409, "CONTENT_SET_NO_MATCHING"))


class ContentProjectionTests(ContentBase):
    def test_projection_has_cards_and_pair_count_only(self):
        self.open_content()
        out = self.content()
        self.assertEqual(out["set"]["id"], "set1")
        self.assertEqual([i["id"] for i in out["set"]["items"]], ["p1", "p2"])
        first, second = out["set"]["items"]
        self.assertEqual(set(first), {"id", "type", "title", "pairCount", "left", "right"})
        self.assertEqual((first["pairCount"], len(first["left"]), second["pairCount"], len(second["left"])), (3, 3, 3, 4))
        self.assertEqual({c["text"] for c in first["left"]}, {"왼쪽0", "왼쪽1", "왼쪽2"})
        raw = json.dumps(out, ensure_ascii=False)
        for original in ("l0", "r0", '"pairs"', "left_id", "right_id", "points_per_pair"):
            self.assertNotIn(original, raw)
        for card in first["left"] + first["right"]:
            self.assertEqual(set(card), {"id", "text"})
            self.assertRegex(card["id"], r"^[A-Za-z0-9_-]{1,128}$")

    def test_ids_differ_between_students_and_between_runs_of_the_same_student(self):
        self.open_content()
        a, b = self.content(STUDENT)["set"]["items"][0], self.content(OTHER_STUDENT)["set"]["items"][0]
        self.assertTrue({c["id"] for c in a["left"]}.isdisjoint({c["id"] for c in b["left"]}))
        self.assertTrue({c["id"] for c in a["right"]}.isdisjoint({c["id"] for c in b["right"]}))
        self.assertEqual(self.content(STUDENT), self.content(STUDENT))

    def test_null_without_a_set_and_for_a_set_that_lost_its_matching_items(self):
        self.install()
        self.start_with()
        self.join()
        self.assertEqual(self.content(), {"set": None})
        self.start_with("set1")
        self.join()
        self.sets.document("set1").set(set_doc("set1", []))
        self.assertEqual(self.content(), {"set": None})

    def test_permission_run_and_membership_are_checked(self):
        self.install(permissions=("result", "progress", "save"))
        self.start_with()
        self.join()
        self.assertEqual(self.error_of(self.games.get_sdk_content, STUDENT, self.install_id, CLASS_B, self.run_id()),
                         (403, "PERMISSION_DENIED"))
        self.install("mod-content-2")
        self.start_with("set1")
        self.join()
        self.assertEqual(self.error_of(self.games.get_sdk_content, STUDENT, self.install_id, CLASS_B, "old-run"),
                         (409, "RUN_CHANGED"))
        self.assertEqual(self.error_of(self.games.get_sdk_content, TEACHER_B, self.install_id, CLASS_B, self.run_id()),
                         (403, "STUDENT_ONLY"))


class CheckTests(ContentBase):
    def setUp(self):
        super().setUp()
        self.open_content()

    def test_correct_wrong_and_repeats(self):
        self.assertEqual(self.check_orig("l0", "r0"), {"correct": True})
        self.assertEqual(self.check_orig("l0", "r1"), {"correct": False})
        self.assertEqual(self.check_orig("l0", "r0"), {"correct": True})
        row = self.progress_doc()
        self.assertEqual(row["found"], ["p1:l0:r0"])
        self.assertEqual((row["mistakes"], row["checks"]), (1, 3))
        self.assertEqual((row["game_id"], row["class_id"], row["student_id"]), (self.install_id, CLASS_B, STUDENT["id"]))
        self.assertEqual(self.check_orig("l1", "r1"), {"correct": True})
        self.assertEqual(self.progress_doc()["found"], ["p1:l0:r0", "p1:l1:r1"])
        self.assertIsNone(self.progress_doc(OTHER_STUDENT))

    def test_unknown_ids_and_foreign_students_ids_are_400(self):
        o2l, o2r = self.sid_maps(STUDENT, "p1")
        for fields in ({"left_id": "nope", "right_id": o2r["r0"]}, {"left_id": o2l["l0"], "right_id": "nope"},
                       {"left_id": "l0", "right_id": "r0"}, {"left_id": "bad id!", "right_id": "x"}):
            self.assertEqual(self.error_of(lambda: self.check(STUDENT, item_id="p1", **fields)), (400, "INVALID_PAYLOAD"))
        other_l, other_r = self.sid_maps(OTHER_STUDENT, "p1")
        self.assertEqual(self.error_of(lambda: self.check(STUDENT, item_id="p1", left_id=other_l["l0"], right_id=other_r["r0"])),
                         (400, "INVALID_PAYLOAD"))
        self.assertIsNone(self.progress_doc())

    def test_item_not_in_set_is_403(self):
        self.assertEqual(self.error_of(lambda: self.check(STUDENT, item_id="zzz", left_id="a", right_id="b")),
                         (403, "QUESTION_NOT_IN_SESSION"))

    def test_run_mismatch_and_permission(self):
        self.assertEqual(self.error_of(lambda: self.check(STUDENT, run_id="old", item_id="p1", left_id="a", right_id="b")),
                         (409, "RUN_CHANGED"))
        self.install("mod-nocontent", permissions=("result",))
        self.start_with()
        self.join()
        self.assertEqual(self.error_of(lambda: self.check(STUDENT, item_id="p1", left_id="a", right_id="b")),
                         (403, "PERMISSION_DENIED"))

    def test_limit_of_600_checks(self):
        o2l, o2r = self.sid_maps(STUDENT, "p1")
        for _ in range(600):
            self.check(STUDENT, item_id="p1", left_id=o2l["l0"], right_id=o2r["r1"])
        self.assertEqual(self.error_of(lambda: self.check(STUDENT, item_id="p1", left_id=o2l["l0"], right_id=o2r["r1"])),
                         (429, "RATE_LIMITED"))
        row = self.progress_doc()
        self.assertEqual((row["checks"], row["mistakes"]), (600, 600))
        self.assertEqual(self.check(OTHER_STUDENT, **dict(zip(("item_id", "left_id", "right_id"),
                         ("p1", *[m["l0"] for m in [self.sid_maps(OTHER_STUDENT, "p1")[0]]], self.sid_maps(OTHER_STUDENT, "p1")[1]["r0"])))),
                         {"correct": True})

    def test_stopped_room_is_refused(self):
        self.stop(TEACHER_B, CLASS_B, self.install_id)
        self.assertEqual(self.error_of(lambda: self.check(STUDENT, item_id="p1", left_id="a", right_id="b"))[1], "ROOM_STOPPED")


class ResultCapTests(ContentBase):
    def setUp(self):
        super().setUp()
        self.open_content()

    def submit(self, **overrides):
        payload = self.result_payload(score=100, max_score=100, correct=6, total=6)
        payload.update(overrides)
        self.games.save_sdk_result(STUDENT, self.install_id, payload)
        room = self.room_ref().get().to_dict()
        # the shared double may keep a dotted field path flat
        return room.get(f"participants.{STUDENT['id']}.sdk_result") or room["participants"][STUDENT["id"]]["sdk_result"]

    def test_forged_score_is_capped_and_counts_replaced(self):
        self.check_orig("l0", "r0")
        self.check_orig("l1", "r1")
        self.check_orig("l0", "r2")
        saved = self.submit()
        # 6 pairs over both items, 2 found
        self.assertEqual((saved["correct"], saved["total"]), (2, 6))
        self.assertAlmostEqual(saved["score"], 100 * 2 / 6)
        self.assertEqual(saved["content_check"], {"correct": 2, "total": 6, "mistakes": 1, "capped": True, "scoring": "cap"})

    def test_honest_score_is_not_capped_and_nothing_found_gives_zero(self):
        saved = self.submit(score=0, max_score=10)
        self.assertEqual((saved["score"], saved["correct"], saved["total"]), (0, 0, 6))
        self.assertFalse(saved["content_check"]["capped"])

    def test_nothing_found_caps_a_high_score_to_zero(self):
        self.assertEqual(self.submit()["score"], 0)

    def test_room_without_a_set_behaves_as_before(self):
        self.start_with()
        self.join()
        saved = self.submit(score=3, max_score=5, correct=3, total=5)
        self.assertEqual((saved["score"], saved["correct"], saved["total"]), (3, 3, 5))
        self.assertNotIn("content_check", saved)
        self.assertEqual(self.content(), {"set": None})


if __name__ == "__main__":
    unittest.main()


class BlindPlayRoundTripTests(ContentBase):
    """A student who never sees the answers plays every item through the service, like the game does."""

    def test_blind_play_finds_every_pair_and_the_honest_score_is_kept(self):
        self.open_content()
        projection = self.content()
        dump = os.environ.get("THINKGROW_DUMP_SDK_CONTENT")
        if dump:
            Path(dump).write_text(json.dumps(projection, ensure_ascii=False), encoding="utf-8")
        found = mistakes = 0
        for item in projection["set"]["items"]:
            found_here = 0
            open_right = [card["id"] for card in item["right"]]
            for left in item["left"]:
                if found_here == item["pairCount"]:
                    break
                for right in list(open_right):
                    if self.check(item_id=item["id"], left_id=left["id"], right_id=right)["correct"]:
                        found_here += 1
                        open_right.remove(right)
                        break
                    mistakes += 1
            self.assertEqual(found_here, item["pairCount"], item["id"])
            found += found_here
        total = sum(item["pairCount"] for item in projection["set"]["items"])
        self.assertEqual(found, total)
        row = self.progress_doc()
        self.assertEqual((len(row["found"]), row["mistakes"]), (found, mistakes))
        score = max(0, 25 * found - 10 * mistakes)  # the word_match formula
        self.games.save_sdk_result(STUDENT, self.install_id, {
            "class_id": CLASS_B, "run_id": self.run_id(), "score": score, "max_score": 25 * total,
            "duration_ms": 1000, "correct": found, "total": total})
        room = self.room_ref().get().to_dict()
        # the shared double may keep a dotted field path flat
        stored = room.get(f"participants.{STUDENT['id']}.sdk_result") or room["participants"][STUDENT["id"]]["sdk_result"]
        self.assertEqual((stored["score"], stored["correct"], stored["total"]), (score, found, total))
        self.assertEqual(stored["content_check"], {"correct": found, "total": total, "mistakes": mistakes, "capped": False, "scoring": "cap"})


class ReachableTotalTests(ContentBase):
    """sdk-content, sdk-check and the result count the same items, so an honest full run reaches the total."""

    def store(self, score, max_score, correct, total):
        self.games.save_sdk_result(STUDENT, self.install_id, {
            "class_id": CLASS_B, "run_id": self.run_id(), "score": score, "max_score": max_score,
            "duration_ms": 1000, "correct": correct, "total": total})
        room = self.room_ref().get().to_dict()
        return room.get(f"participants.{STUDENT['id']}.sdk_result") or room["participants"][STUDENT["id"]]["sdk_result"]

    def find_all(self, projection):
        for item in projection["set"]["items"]:
            hits = 0
            for left in item["left"]:
                for right in item["right"]:
                    if hits < item["pairCount"] and self.check(item_id=item["id"], left_id=left["id"], right_id=right["id"])["correct"]:
                        hits += 1
            self.assertEqual(hits, item["pairCount"])

    def test_items_past_30_broken_items_and_duplicates_are_left_out_everywhere(self):
        broken = matching_item("broken")
        broken["question_config"]["left_items"] = broken["question_config"]["left_items"][:1]  # one card only
        twice = matching_item("p1")  # the same problem again
        doubled = matching_item("pd", pairs=2)
        doubled["question_config"]["pairs"] = doubled["question_config"]["pairs"] * 2  # the same pairs twice
        items = [matching_item("p1"), broken, twice, doubled] + [matching_item(f"q{i}", pairs=2) for i in range(40)]
        self.sets.document("set1").set(set_doc("set1", items))
        self.open_content()
        projection = self.content()
        ids = [item["id"] for item in projection["set"]["items"]]
        self.assertEqual(len(ids), 30)
        self.assertEqual(ids[:3], ["p1", "pd", "q0"])
        self.assertNotIn("broken", ids)
        self.assertEqual(projection["set"]["items"][1]["pairCount"], 2)
        self.find_all(projection)
        total = sum(item["pairCount"] for item in projection["set"]["items"])
        self.assertEqual(total, 3 + 2 + 28 * 2)
        stored = self.store(25 * total, 25 * total, total, total)
        self.assertEqual((stored["correct"], stored["total"], stored["score"]), (total, total, 25 * total))
        self.assertFalse(stored["content_check"]["capped"])
        o2l, o2r = self.sid_maps(STUDENT, "p1")
        self.assertEqual(self.error_of(lambda: self.check(item_id="q35", left_id=o2l["l0"], right_id=o2r["r0"])),
                         (403, "QUESTION_NOT_IN_SESSION"))

    def test_a_full_score_with_a_fractional_max_is_not_cut(self):
        self.open_content()
        self.find_all(self.content())
        stored = self.store(0.7, 0.7, 6, 6)  # 0.7 * 6 / 6 is 0.7000000000000001 by division, never below
        self.assertEqual(stored["score"], 0.7)
        self.assertFalse(stored["content_check"]["capped"])

    def test_a_set_gone_at_result_time_stores_zero_and_says_so(self):
        self.open_content()
        self.find_all(self.content())
        self.sets.document("set1").delete()
        stored = self.store(150, 150, 6, 6)
        self.assertEqual((stored["score"], stored["correct"], stored["total"]), (0, 0, 0))
        self.assertTrue(stored["content_check"]["set_missing"])


class RetentionTests(ContentBase):
    def test_old_progress_of_finished_runs_expires_but_not_of_the_running_run(self):
        from cloud.evaluation_materials import _expired_game_content_records
        self.open_content()
        self.check_orig("l0", "r0")
        progress = self.db.collection("gameSdkContentProgress")
        progress.document("old").set({"game_id": self.install_id, "class_id": CLASS_B, "run_id": "finished-run",
                                      "student_id": STUDENT["id"], "found": [], "mistakes": 0, "checks": 1,
                                      "updated_at": "2020-01-01T00:00:00+00:00"})
        live = f"{self.install_id}__{CLASS_B}__{self.run_id()}__{STUDENT['id']}"
        progress.document(live).update({"updated_at": "2020-01-01T00:00:00+00:00"})
        expired = _expired_game_content_records(self.db, CLASS_B, "2025-01-01T00:00:00+00:00")
        self.assertEqual([row["id"] for row in expired["gameSdkContentProgress"]], ["old"])


class ManifestScoringTests(ContentBase):
    """A game that declares contentScoring gets its content-run score computed by the server."""

    SCORING = {"pointsPerPair": 25, "pointsPerMiss": 10}

    def open_scored(self, scoring=SCORING):
        import test_game_sdk_bridge as bridge
        plain = bridge.sdk_manifest

        def with_scoring(*args, **kwargs):
            manifest = plain(*args, **kwargs)
            manifest["contentScoring"] = scoring
            return manifest

        with mock.patch.object(bridge, "sdk_manifest", with_scoring):
            self.open_content()

    def store(self, score, max_score, correct=0, total=0):
        self.games.save_sdk_result(STUDENT, self.install_id, {
            "class_id": CLASS_B, "run_id": self.run_id(), "score": score, "max_score": max_score,
            "duration_ms": 1000, "correct": correct, "total": total})
        room = self.room_ref().get().to_dict()
        return room.get(f"participants.{STUDENT['id']}.sdk_result") or room["participants"][STUDENT["id"]]["sdk_result"]

    def test_the_server_score_replaces_a_forged_one(self):
        self.open_scored()
        self.check_orig("l0", "r0")
        self.check_orig("l1", "r2")  # wrong
        self.check_orig("l1", "r1")
        stored = self.store(999, 999, 6, 6)
        self.assertEqual((stored["score"], stored["max_score"], stored["correct"], stored["total"]), (40, 150, 2, 6))
        self.assertEqual(stored["content_check"], {"correct": 2, "total": 6, "mistakes": 1, "capped": True, "scoring": "manifest"})

    def test_trying_every_pair_costs_the_declared_penalty(self):
        self.open_scored()
        found = mistakes = 0
        for item in self.content()["set"]["items"]:
            for left in item["left"]:
                for right in item["right"]:
                    if self.check(item_id=item["id"], left_id=left["id"], right_id=right["id"])["correct"]:
                        found += 1
                    else:
                        mistakes += 1
        self.assertEqual(found, 6)
        stored = self.store(150, 150, 6, 6)
        self.assertEqual(stored["score"], max(0, 25 * 6 - 10 * mistakes))
        self.assertLess(stored["score"], 150)

    def test_an_honest_score_is_kept(self):
        self.open_scored()
        for left, right in (("l0", "r0"), ("l1", "r1"), ("l2", "r2")):
            self.check_orig(left, right)
        stored = self.store(75, 150, 3, 6)
        self.assertEqual((stored["score"], stored["max_score"]), (75, 150))
        self.assertFalse(stored["content_check"]["capped"])

    def test_the_declaration_needs_the_content_permission_and_sane_numbers(self):
        self.assertIsNone(gs._sdk_content_scoring(self.SCORING, ["result"]))
        self.assertEqual(gs._sdk_content_scoring(self.SCORING, ["content"]), {"points_per_pair": 25, "points_per_miss": 10})
        self.assertEqual(gs._sdk_content_scoring({"points_per_pair": 3, "points_per_miss": 0}, ["content"]),
                         {"points_per_pair": 3, "points_per_miss": 0})
        for bad in ({"pointsPerPair": 0, "pointsPerMiss": 1}, {"pointsPerPair": 2.5, "pointsPerMiss": 1},
                    {"pointsPerPair": True, "pointsPerMiss": 1}, {"pointsPerPair": 5}, {"pointsPerPair": 5, "pointsPerMiss": 1001}, "25/10"):
            self.assertIsNone(gs._sdk_content_scoring(bad, ["content"]), bad)

    def test_a_game_without_a_declaration_is_only_capped(self):
        self.open_content()
        self.check_orig("l0", "r0")
        stored = self.store(150, 150, 6, 6)
        self.assertEqual((stored["score"], stored["max_score"]), (25, 150))
        self.assertEqual(stored["content_check"]["scoring"], "cap")


class TeacherViewTests(ContentBase):
    """What the class teacher sees: provenance of the results, the set on the room, and the class report."""

    def enrol(self):
        for student in (STUDENT, OTHER_STUDENT):
            self.db.collection("classMemberships").document(f"{CLASS_B}__{student['id']}").set(
                {"class_id": CLASS_B, "student_id": student["id"], "active": True})

    def finish(self, score=40, max_score=150):
        self.games.save_sdk_result(STUDENT, self.install_id, {
            "class_id": CLASS_B, "run_id": self.run_id(), "score": score, "max_score": max_score,
            "duration_ms": 1000, "correct": 2, "total": 6})
        # The double keeps the transaction's dotted path flat; real Firestore nests it under participants.
        room = self.room_ref().get().to_dict()
        for key in [k for k in room if k.startswith("participants.") and k.endswith(".sdk_result")]:
            sid = key[len("participants."):-len(".sdk_result")]
            room.setdefault("participants", {}).setdefault(sid, {})["sdk_result"] = room.pop(key)
        self.room_ref().set(room)

    def test_results_say_the_server_checked_them_when_a_set_was_used(self):
        self.open_content()
        self.check_orig("l0", "r0")
        self.check_orig("l1", "r2")
        self.finish()
        data = self.games.get_sdk_results(TEACHER_B, self.install_id, CLASS_B)
        self.assertEqual(data["score_source"], "server_checked_content")
        self.assertEqual(data["content_set"], {"id": "set1", "title": "낱말 세트"})
        row = next(r for r in data["results"] if r["status"] == "finished")
        self.assertEqual((row["correct"], row["total"], row["mistakes"]), (1, 6, 1))

    def test_a_plain_room_still_reports_the_device_score(self):
        self.install()
        self.start_with()
        self.join()
        self.finish(score=10, max_score=10)
        data = self.games.get_sdk_results(TEACHER_B, self.install_id, CLASS_B)
        self.assertEqual(data["score_source"], "student_device_report")
        self.assertIsNone(data["content_set"])
        self.assertIsNone(data["results"][0]["mistakes"])

    def test_the_class_report_shows_sdk_results_under_the_games_name(self):
        self.open_content()
        self.enrol()
        self.check_orig("l0", "r0")
        self.finish()
        report = self.games.get_class_game_report(TEACHER_B, CLASS_B)
        entry = next(g for g in report["games"] if g["game_id"] == self.install_id)
        self.assertEqual(entry["title"], "SDK 시험 게임", "the installed game's name, not its id")
        self.assertEqual(entry["record_kind"], "sdk_server_checked")
        self.assertIn("sdk_results", entry["sources"])
        sdk = entry["sdk_results"]
        self.assertTrue(sdk["server_checked"])
        self.assertEqual(sdk["content_set_title"], "낱말 세트")
        self.assertEqual([(r["name"], r["correct"], r["total"], r["mistakes"]) for r in sdk["students"]],
                         [(sdk["students"][0]["name"], 1, 6, 0)])
        self.assertFalse(any("참여(연결) 기록만" in note for note in entry["notes"]))
        self.assertTrue(any("서버가 확인했습니다" in note for note in entry["notes"]))
