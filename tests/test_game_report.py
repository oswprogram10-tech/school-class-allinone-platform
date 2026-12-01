"""Synthetic tests for the A08 class-wide game report (read-only aggregation).

Verifies that every per-game field is grounded in an existing record, that
participation / self-reported activity / server-graded results stay separate,
that only finished content sessions are used, that only active class members
appear, and that nothing is summed, ranked, or graded across games.

No production data, emulator, network, or real account is used.
"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cloud.game_service import GameService
from cloud.identity import IdentityError
try:
    from test_firebase_learning_extensions import MockFirestore, MockIdentityService
except ImportError:
    from tests.test_firebase_learning_extensions import MockFirestore, MockIdentityService


TEACHER = {"id": "t_cloud_1", "role": "teacher", "name": "합성 담임"}
OTHER_TEACHER = {"id": "t_cloud_2", "role": "teacher", "name": "합성 타교사"}
STUDENT = {"id": "s1", "role": "student", "name": "김하늘"}


class ClassGameReportTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.service = GameService(self.identity)  # bucket stays None in tests

        self.db.collection("teachers").document("t_cloud_1").set(
            {"id": "t_cloud_1", "uid": "uid_t_1", "name": "합성 담임", "active": True})
        self.db.collection("teachers").document("t_cloud_2").set(
            {"id": "t_cloud_2", "uid": "uid_t_2", "name": "합성 타교사", "active": True})
        self.db.collection("classes").document("c1").set(
            {"id": "c1", "active": True, "owner_id": "t_cloud_1"})
        self.db.collection("classes").document("c2").set(
            {"id": "c2", "active": True, "owner_id": "t_cloud_2"})

        for student_id, name, active in (
            ("s1", "김하늘", True), ("s2", "나바다", True), ("s3", "다라", False)):
            self.db.collection("students").document(student_id).set(
                {"id": student_id, "name": name, "active": True})
            self.db.collection("classMemberships").document(f"c1__{student_id}").set(
                {"class_id": "c1", "student_id": student_id, "active": active})
        self.db.collection("students").document("s9").set({"id": "s9", "name": "라마", "active": True})
        self.db.collection("classMemberships").document("c2__s9").set(
            {"class_id": "c2", "student_id": "s9", "active": True})

        # 1. Rooms: participation/connection records only.
        self.db.collection("gameRooms").document("fraction_blitz__c1").set({
            "game_id": "fraction_blitz", "class_id": "c1", "status": "running",
            "participants": {
                "s1": {"name": "김하늘", "joined_at": "2026-10-25T01:00:00+00:00",
                       "last_seen_at": "2026-10-25T01:05:00+00:00"},
                "s3": {"name": "다라", "joined_at": "2026-10-25T01:00:00+00:00",
                       "last_seen_at": "2026-10-25T01:01:00+00:00"},
                "ghost": {"name": "없는학생", "joined_at": "2026-10-25T01:00:00+00:00"},
            },
        })
        self.db.collection("gameRooms").document("question-quiz__c1").set({
            "game_id": "question-quiz", "class_id": "c1", "status": "stopped",
            "participants": {
                "s1": {"name": "김하늘", "joined_at": "2026-10-25T02:00:00+00:00"},
                "s2": {"name": "나바다", "joined_at": "2026-10-25T02:01:00+00:00"},
            },
        })
        # 1b. A room document alone is not evidence. `donut` has no participants;
        # `pico` has only an inactive member and an unknown participant; both must
        # not create a report row. `word_match` has an empty room but also a real
        # activity log below, so it must still appear from that record.
        self.db.collection("gameRooms").document("donut__c1").set({
            "game_id": "donut", "class_id": "c1", "status": "running", "participants": {},
        })
        self.db.collection("gameRooms").document("pico__c1").set({
            "game_id": "pico", "class_id": "c1", "status": "stopped",
            "participants": {
                "s3": {"name": "다라", "joined_at": "2026-10-25T01:00:00+00:00"},
                "ghost": {"name": "없는학생", "joined_at": "2026-10-25T01:00:00+00:00"},
            },
        })
        self.db.collection("gameRooms").document("word_match__c1").set({
            "game_id": "word_match", "class_id": "c1", "status": "running", "participants": {},
        })

        # 2. Self-reported activity logs (never verified results).
        self._log("l1", "fraction_blitz", "c1", "s1", "minigame_score",
                  datetime(2026, 10, 25, 1, 0, tzinfo=timezone.utc))
        self._log("l2", "fraction_blitz", "c1", "s1", "minigame_finish",
                  datetime(2026, 10, 25, 1, 5, tzinfo=timezone.utc))
        self._log("l3", "fraction_blitz", "c1", "s2", "minigame_score",
                  datetime(2026, 10, 25, 1, 2, tzinfo=timezone.utc))
        self._log("l4", "alley8", "c2", "s9", "round_complete",
                  datetime(2026, 10, 25, 1, 10, tzinfo=timezone.utc))
        self._log("l5", "fraction_blitz", "c1", "s3", "minigame_score",
                  datetime(2026, 10, 25, 1, 3, tzinfo=timezone.utc))
        self._log("l6", "word_match", "c1", "s1", "minigame_score",
                  datetime(2026, 10, 25, 1, 20, tzinfo=timezone.utc))
        self._verified_minigame_answer("v1", "fraction_blitz", "s1", True,
                                       datetime(2026, 10, 25, 1, 6, tzinfo=timezone.utc))
        self._verified_minigame_answer("v2", "fraction_blitz", "s1", False,
                                       datetime(2026, 10, 25, 1, 7, tzinfo=timezone.utc))
        self._verified_minigame_answer("v3", "fraction_blitz", "s3", True,
                                       datetime(2026, 10, 25, 1, 8, tzinfo=timezone.utc))
        # A client-authored event cannot create the server verification marker.
        self.db.collection("gameActivityLogs").document("fake-verified").set({
            "id": "fake-verified", "game_id": "fraction_blitz", "class_id": "c1", "student_id": "s1",
            "event_type": "minigame_answer", "verification_contract": "mini-answer-v1",
            "score_source": "student_device_report", "official_grade": False,
            "question_id": 1, "answer_correct": True,
            "created_at": datetime(2026, 10, 25, 1, 9, tzinfo=timezone.utc),
        })

        # 3. Content sessions: only finished ones count.
        self._session("sess1", "c1", "question-quiz", "completed", "2026-10-25T02:00:00+00:00")
        self._session("sess2", "c1", "question-quiz", "running", "2026-10-25T03:00:00+00:00")
        self._session("sess3", "c1", "class-goal", "stopped", "2026-10-25T04:00:00+00:00")
        self._session("sess4", "c2", "question-quiz", "completed", "2026-10-25T02:00:00+00:00")

        self._progress("p1", "sess1", "question-quiz", "s1", "q1", 2, True, 3, 3, "2026-10-25T02:10:00+00:00")
        self._progress("p2", "sess1", "question-quiz", "s1", "q2", 1, False, 0, 2, "2026-10-25T02:12:00+00:00")
        self._progress("p3", "sess1", "question-quiz", "s2", "q1", 1, True, 3, 3, "2026-10-25T02:11:00+00:00")
        self._progress("p4", "sess2", "question-quiz", "s1", "q1", 1, True, 3, 3, "2026-10-25T03:01:00+00:00")
        self._progress("p5", "sess3", "class-goal", "s1", "q1", 1, True, 2, 2, "2026-10-25T04:05:00+00:00")
        self._progress("p6", "sess1", "question-quiz", "s3", "q1", 1, True, 3, 3, "2026-10-25T02:09:00+00:00")
        self._progress("p7", "sess4", "question-quiz", "s1", "q1", 1, True, 3, 3, "2026-10-25T02:07:00+00:00")

        self._attempt("a1", "sess1", "question-quiz", "s1", "q1", 1, False, "2026-10-25T02:05:00+00:00")
        self._attempt("a2", "sess1", "question-quiz", "s1", "q1", 2, True, "2026-10-25T02:10:00+00:00")
        self._attempt("a3", "sess1", "question-quiz", "s1", "q2", 1, False, "2026-10-25T02:12:00+00:00")
        self._attempt("a4", "sess1", "question-quiz", "s2", "q1", 1, True, "2026-10-25T02:11:00+00:00")

    # ------------------------------------------------------------------ helpers
    def _log(self, doc_id, game_id, class_id, student_id, event_type, created_at):
        self.db.collection("gameActivityLogs").document(doc_id).set({
            "id": doc_id, "game_id": game_id, "class_id": class_id, "student_id": student_id,
            "event_type": event_type, "details": {"score": 10}, "sequence": 1, "created_at": created_at,
        })

    def _verified_minigame_answer(self, doc_id, game_id, student_id, correct, created_at):
        self.db.collection("gameActivityLogs").document(doc_id).set({
            "id": doc_id, "game_id": game_id, "class_id": "c1", "student_id": student_id,
            "event_type": "minigame_answer", "verification_contract": "mini-answer-v1",
            "score_source": "server_answer_validation", "official_grade": False,
            "question_id": 0, "answer_correct": correct, "created_at": created_at,
        })

    def _session(self, session_id, class_id, game_id, status, created_at):
        self.db.collection("gameContentSessions").document(session_id).set({
            "id": session_id, "class_id": class_id, "game_id": game_id, "status": status,
            "set_id": "set1", "owner_id": "t_cloud_1", "created_at": created_at,
        })

    def _progress(self, doc_id, session_id, game_id, student_id, problem_id, attempts,
                  solved, score, max_score, updated_at):
        self.db.collection("gameContentProgress").document(doc_id).set({
            "class_id": "c1", "session_id": session_id, "game_id": game_id, "student_id": student_id,
            "problem_id": problem_id, "attempts": attempts, "solved": solved, "score": score,
            "max_score": max_score, "updated_at": updated_at,
        })

    def _attempt(self, doc_id, session_id, game_id, student_id, problem_id, number,
                 is_correct, created_at):
        self.db.collection("gameContentAttempts").document(doc_id).set({
            "class_id": "c1", "session_id": session_id, "game_id": game_id, "student_id": student_id,
            "problem_id": problem_id, "attempt_number": number, "is_correct": is_correct,
            "score": 3 if is_correct else 0, "max_score": 3, "created_at": created_at,
        })

    def _report(self):
        return self.service.get_class_game_report(TEACHER, "c1")

    def _game(self, report, game_id):
        return next((game for game in report["games"] if game["game_id"] == game_id), None)

    def _student(self, game_section, student_id):
        return next((row for row in game_section["students"] if row["student_id"] == student_id), None)

    # -------------------------------------------------------------------- tests
    def test_permission_boundaries(self):
        with self.assertRaises(IdentityError) as student_ctx:
            self.service.get_class_game_report(STUDENT, "c1")
        self.assertEqual(student_ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as foreign_ctx:
            self.service.get_class_game_report(OTHER_TEACHER, "c1")
        self.assertEqual(foreign_ctx.exception.status, 403)

        self.assertEqual(self._report()["class_id"], "c1")

    def test_only_games_with_records_appear(self):
        report = self._report()
        ids = {game["game_id"] for game in report["games"]}
        self.assertEqual(
            ids, {"fraction_blitz", "question-quiz", "class-goal", "word_match"})
        self.assertNotIn("alley8", ids)  # only another class had records
        self.assertNotIn("donut", ids)  # empty room alone is not a record
        self.assertNotIn("pico", ids)  # inactive/unknown participants are not a record

    def test_empty_rooms_do_not_create_rows_but_other_records_remain(self):
        report = self._report()
        ids = {game["game_id"] for game in report["games"]}
        # A room with no active class member must not create a row on its own.
        self.assertNotIn("donut", ids)
        self.assertNotIn("pico", ids)
        # The same game with a real activity log still appears from that record,
        # and its empty room contributes no participation section.
        word_match = self._game(report, "word_match")
        self.assertIsNotNone(word_match)
        self.assertEqual(word_match["record_kind"], "activity_log")
        self.assertEqual(word_match["sources"], ["activity_log"])
        self.assertIsNone(word_match["participation"])
        self.assertEqual(word_match["activity"]["event_count"], 1)
        # Verified question results and activity logs for other games are intact.
        self.assertEqual(self._game(report, "question-quiz")["record_kind"], "verified_results")
        self.assertIsNotNone(self._game(report, "fraction_blitz")["activity"])

    def test_record_kind_splits_provenance(self):
        report = self._report()
        self.assertEqual(self._game(report, "fraction_blitz")["record_kind"], "server_checked_answers")
        self.assertEqual(self._game(report, "question-quiz")["record_kind"], "verified_results")
        self.assertEqual(self._game(report, "class-goal")["record_kind"], "verified_results")
        self.assertEqual(
            self._game(report, "fraction_blitz")["sources"],
            ["server_checked_answers", "activity_log", "participation"])
        checked = self._game(report, "fraction_blitz")["server_checked_answers"]
        self.assertTrue(checked["server_checked"])
        self.assertEqual(checked["answer_count"], 2)
        self.assertEqual(checked["correct_count"], 1)
        self.assertEqual(checked["student_count"], 1)  # inactive s3 excluded
        self.assertEqual(self._student(checked, "s1")["answer_count"], 2)
        notes = self._game(report, "fraction_blitz")["notes"]
        self.assertTrue(any("서버 정답표와 대조한 연습 기록" in note
                            and "직접 풀이했는지는 확인할 수 없으며" in note
                            and "공식 성적이나 학습 수준 판정이 아닙니다" in note
                            for note in notes))

    def test_participation_is_roster_scoped_connection_record(self):
        part = self._game(self._report(), "fraction_blitz")["participation"]
        self.assertEqual(part["joined_count"], 1)  # inactive s3 and unknown ghost excluded
        self.assertEqual([row["student_id"] for row in part["students"]], ["s1"])
        self.assertEqual(part["room_status"], "running")

    def test_verified_results_use_only_finished_sessions(self):
        results = self._game(self._report(), "question-quiz")["content_results"]
        self.assertTrue(results["verified"])
        self.assertEqual(results["session_count"], 1)  # running sess2 excluded
        self.assertEqual(results["latest_session_id"], "sess1")
        self.assertEqual(results["student_count"], 2)
        self.assertIsNone(self._student(results, "s3"))  # inactive member excluded

    def test_per_student_attempt_rollup(self):
        results = self._game(self._report(), "question-quiz")["content_results"]
        s1 = self._student(results, "s1")
        self.assertEqual(s1["problems_attempted"], 2)
        self.assertEqual(s1["problems_solved"], 1)
        self.assertEqual(s1["score_total"], 3)
        self.assertEqual(s1["max_score_total"], 5)
        self.assertEqual(s1["attempt_count"], 3)
        self.assertEqual(s1["first_attempt_at"], "2026-10-25T02:05:00+00:00")
        self.assertFalse(s1["first_attempt_correct"])
        self.assertEqual(s1["latest_attempt_at"], "2026-10-25T02:12:00+00:00")
        self.assertFalse(s1["latest_attempt_correct"])
        self.assertEqual(s1["latest_result_at"], "2026-10-25T02:12:00+00:00")

    def test_missing_attempt_records_do_not_fabricate_first_result(self):
        results = self._game(self._report(), "class-goal")["content_results"]
        s1 = self._student(results, "s1")
        self.assertIsNone(s1["first_attempt_at"])
        self.assertIsNone(s1["first_attempt_correct"])
        self.assertEqual(s1["attempt_count"], 1)  # cumulative attempts still reported
        game = self._game(self._report(), "class-goal")
        self.assertTrue(any("최초 시도" in note for note in game["notes"]))

    def test_self_report_is_labelled_and_not_a_result(self):
        activity = self._game(self._report(), "fraction_blitz")["activity"]
        self.assertFalse(activity["verified"])
        self.assertEqual(activity["event_count"], 4)
        self.assertEqual(activity["student_count"], 2)
        s1 = self._student(activity, "s1")
        self.assertEqual(s1["event_count"], 3)
        self.assertEqual(s1["latest_event_at"], "2026-10-25T01:09:00+00:00")
        self.assertEqual(s1["latest_event_type"], "minigame_answer")

    def test_no_cross_game_aggregation_fields(self):
        report = self._report()
        for game in report["games"]:
            self.assertEqual(set(game), {
                "game_id", "title", "subject", "participation", "content_results", "server_checked_answers",
                "sdk_results", "activity", "notes", "sources", "record_kind"})
        # No total score, rank, grade, or level is ever emitted.
        for game in report["games"]:
            self.assertNotIn("rank", game)
            self.assertNotIn("grade", game)
            self.assertNotIn("level", game)
        self.assertIn("성찰", report["scope_note"])
        self.assertIn("순위", report["scope_note"])


if __name__ == "__main__":
    unittest.main()
