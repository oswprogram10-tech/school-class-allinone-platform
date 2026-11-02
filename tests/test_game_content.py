"""Synthetic regression tests for versioned common question game content."""
import copy
import unittest

from cloud.game_content import GameContentService
from cloud.identity import IdentityError
from cloud.question_types import get_matching_student_id_maps


class Snapshot:
    def __init__(self, doc_id, data):
        self.id, self.data, self.exists = doc_id, copy.deepcopy(data), data is not None

    def to_dict(self):
        return copy.deepcopy(self.data) if self.exists else None


class Doc:
    def __init__(self, collection, doc_id): self.collection, self.id = collection, str(doc_id)
    def get(self, transaction=None): return Snapshot(self.id, self.collection.rows.get(self.id))
    def set(self, data, merge=False):
        if merge and self.id in self.collection.rows: self.collection.rows[self.id].update(copy.deepcopy(data))
        else: self.collection.rows[self.id] = copy.deepcopy(data)
    def update(self, data):
        if self.id not in self.collection.rows: raise KeyError(self.id)
        self.collection.rows[self.id].update(copy.deepcopy(data))
    def create(self, data):
        if self.id in self.collection.rows: raise AssertionError("duplicate create")
        self.set(data)
    def delete(self): self.collection.rows.pop(self.id, None)


class Query:
    def __init__(self, collection, filters=()): self.collection, self.filters = collection, list(filters)
    def where(self, field, op, value): return Query(self.collection, [*self.filters, (field, op, value)])
    def stream(self):
        for doc_id, data in list(self.collection.rows.items()):
            if all(op == "==" and data.get(field) == value for field, op, value in self.filters):
                yield Snapshot(doc_id, data)


class Collection:
    def __init__(self): self.rows = {}
    def document(self, doc_id): return Doc(self, doc_id)
    def where(self, field, op, value): return Query(self).where(field, op, value)
    def stream(self): return Query(self).stream()


class Transaction:
    def set(self, ref, data, merge=False): ref.set(data, merge=merge)
    def update(self, ref, data): ref.update(data)
    def create(self, ref, data): ref.create(data)
    def delete(self, ref): ref.delete()


class Database:
    def __init__(self): self.collections = {}
    def collection(self, name): return self.collections.setdefault(name, Collection())
    def transaction(self): return Transaction()


class Identity:
    def __init__(self, db): self.db = db
    @property
    def _transactional(self): return lambda callback: callback
    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        class_doc = self.db.collection("classes").document(class_id).get()
        if not class_doc.exists or not class_doc.to_dict().get("active") or class_doc.to_dict().get("owner_id") != uid:
            raise IdentityError("class denied", 403, "CLASS_ACCESS_DENIED")
        return class_doc.to_dict()
    def authorize_student_class(self, student_id, class_id):
        member = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        class_doc = self.db.collection("classes").document(class_id).get()
        if not member.exists or member.to_dict().get("active") is not True or not class_doc.exists:
            raise IdentityError("membership denied", 403, "CLASS_ACCESS_DENIED")


class Assessment:
    def __init__(self, problems): self.problems = copy.deepcopy(problems)
    def _teacher(self, actor):
        if actor.get("role") != "teacher": raise IdentityError("teacher required", 403)
        return actor["id"]
    def _teacher_uid(self, actor): return self._teacher(actor)
    def list_problems(self, actor): return copy.deepcopy([p for p in self.problems if p["author_id"] == actor["id"]])
    def _require_learning_review(self, problem, teacher_id): return None
    def matching_id_secret(self): return b"synthetic-game-content-secret-32bytes"


class Games:
    @staticmethod
    def _generate_room_code(): return "4321"
    @staticmethod
    def stop_game(actor, game_id, payload):
        return {"success": True, "status": "stopped", "game_id": game_id, "class_id": payload["class_id"]}


def problem(pid, qtype, config, body="Question body"):
    return {"id": pid, "author_id": "t1", "version": 1, "status": "draft", "title": pid,
            "subject": "과학", "grade": "5", "unit": "단원", "body": body,
            "question_type": qtype, "question_config": config, "show_hint": True, "hint": "힌트"}


class GameContentTests(unittest.TestCase):
    def setUp(self):
        self.db = Database()
        self.identity = Identity(self.db)
        self.db.collection("classes").document("c1").set({"active": True, "owner_id": "t1"})
        self.db.collection("classes").document("c2").set({"active": True, "owner_id": "t1"})
        for sid in ("s1", "s2"):
            self.db.collection("classMemberships").document(f"c1__{sid}").set({"class_id": "c1", "student_id": sid, "active": True})
        for gid in ("question-quiz", "class-goal"):
            self.db.collection("gameModules").document(f"inst__t1__{gid}").set({
                "owner_id": "t1", "source_module_id": gid, "status": "installed", "version": "1.0.0"
            })
        self.problems = [
            problem("q-tf", "true_false", {"correct_answer": True, "max_score": 2}),
            problem("q-mc", "multiple_choice", {"options": [{"id": "a", "text": "A"}, {"id": "b", "text": "B"}], "correct_option_id": "b", "max_score": 3}),
            problem("q-match", "matching", {"left_items": [{"id": "left-apple", "text": "사과"}, {"id": "left-sun", "text": "해"}],
                "right_items": [{"id": "right-red", "text": "빨강"}, {"id": "right-light", "text": "빛"}],
                "pairs": [{"left_id": "left-apple", "right_id": "right-red"}, {"left_id": "left-sun", "right_id": "right-light"}], "points_per_pair": 1}),
            problem("q-order", "ordering", {"items": [{"id": "step-c", "text": "셋"}, {"id": "step-a", "text": "하나"}, {"id": "step-b", "text": "둘"}], "max_score": 4}),
            problem("q-short", "short_answer", {"canonical_answer": "물", "max_score": 5}),
            problem("q-fill", "fill_in_blank", {"blanks": [{"id": "b1", "canonical_answer": "증발", "max_score": 2}, {"id": "b2", "canonical_answer": "구름", "max_score": 2}]}, "[[blank:b1]] 뒤에 [[blank:b2]]가 된다."),
            problem("q-essay", "essay", {}),
        ]
        self.assessment = Assessment(self.problems)
        self.svc = GameContentService(self.identity, self.assessment, Games())
        self.teacher = {"id": "t1", "role": "teacher"}
        self.student = {"id": "s1", "role": "student"}

    def make_set(self):
        return self.svc.create_set(self.teacher, {"class_id": "c1", "title": "시험 문항", "problem_ids": [p["id"] for p in self.problems[:6]]})

    def start(self, game_id):
        content_set = self.make_set()
        result = self.svc.start(self.teacher, {"class_id": "c1", "set_id": content_set["id"], "game_id": game_id,
                                               "goal_target": 6 if game_id == "class-goal" else 6})
        room = self.db.collection("gameRooms").document(f"{game_id}__c1")
        room.update({"participants": {"s1": {"name": "학생1"}}})
        return content_set, result

    def correct_answer(self, question, session_id):
        qtype = question["question_type"]
        if qtype == "true_false": return {"selected": True}
        if qtype == "multiple_choice": return {"selected_option_id": "b"}
        if qtype == "matching":
            config = self.problems[2]["question_config"]
            left_map, right_map, _, _ = get_matching_student_id_maps(config, "s1", session_id, "q-match", self.assessment.matching_id_secret())
            return {"pairs": [{"left_id": left_map["left-apple"], "right_id": right_map["right-red"]},
                               {"left_id": left_map["left-sun"], "right_id": right_map["right-light"]}]}
        if qtype == "ordering": return {"ordered_ids": ["step-c", "step-a", "step-b"]}
        if qtype == "short_answer": return {"text": "물"}
        if qtype == "fill_in_blank": return {"blanks": {"b1": "증발", "b2": "구름"}}
        self.fail(f"unexpected type {qtype}")

    def test_set_is_immutable_and_essay_is_excluded(self):
        content_set = self.make_set()
        saved = self.db.collection("gameContentSets").document(content_set["id"]).get().to_dict()
        self.problems[0]["body"] = "changed source"
        self.assertEqual(saved["items"][0]["body"], "Question body")
        with self.assertRaises(IdentityError):
            self.svc.create_set(self.teacher, {"class_id": "c1", "title": "essay", "problem_ids": ["q-essay"]})

    def test_attached_problem_is_marked_ineligible_and_rejected(self):
        # Content-game snapshots are plain text only: the renderer has no
        # attachment viewer and the projector layout has no place for one. The
        # library must say so, and create_set must reject instead of silently
        # dropping the attachment and asking a student to answer an incomplete
        # question.
        attached = problem("q-attached", "true_false", {"correct_answer": True, "max_score": 2})
        attached["attachments"] = [{"id": "file-1", "name": "자료.png", "size": 1024}]
        self.assessment.problems.append(attached)

        library = self.svc.library(self.teacher, "c1")
        row = next(item for item in library["problems"] if item["id"] == "q-attached")
        self.assertFalse(row["eligible"])
        self.assertEqual(row["attachment_count"], 1)
        self.assertIn("첨부", row["reason"])

        with self.assertRaises(IdentityError) as error:
            self.svc.create_set(self.teacher, {"class_id": "c1", "title": "첨부 포함",
                                               "problem_ids": ["q-attached"]})
        self.assertEqual(error.exception.status, 409)
        self.assertEqual(error.exception.code, "QUESTION_ATTACHMENT_UNSUPPORTED")
        self.assertIn("첨부", str(error.exception))

        # A mix that includes an attached problem is rejected as a whole; no
        # partial set is persisted.
        with self.assertRaises(IdentityError) as error:
            self.svc.create_set(self.teacher, {"class_id": "c1", "title": "일부 첨부",
                                               "problem_ids": ["q-tf", "q-attached"]})
        self.assertEqual(error.exception.code, "QUESTION_ATTACHMENT_UNSUPPORTED")
        self.assertEqual(self.db.collection("gameContentSets").rows, {})

    def test_all_six_types_are_server_graded_in_both_modes_without_key_leaks(self):
        for game_id in ("question-quiz", "class-goal"):
            with self.subTest(game_id=game_id):
                content_set, started = self.start(game_id)
                for index, original in enumerate(self.problems[:6]):
                    run = self.svc.run(self.student, game_id, "c1")
                    question = run["question"]
                    self.assertEqual(question["id"], original["id"])
                    serialized = str(question)
                    self.assertNotIn("correct_answer", serialized)
                    self.assertNotIn("canonical_answer", serialized)
                    self.assertNotIn("correct_option_id", serialized)
                    if question["question_type"] == "matching":
                        public_ids = {item["id"] for item in question["question_config"]["left_items"]}
                        self.assertTrue(all(value not in public_ids for value in ("left-apple", "left-sun")))
                    answer = self.correct_answer(question, started["session_id"])
                    body = {"class_id": "c1", "game_id": game_id, "problem_id": original["id"],
                            "request_id": f"request_{index:03d}", "answer": answer}
                    result = self.svc.submit_answer(self.student, body)
                    self.assertTrue(result["is_correct"])
                    self.assertNotIn("correct_answer", str(result))
                    replay = self.svc.submit_answer(self.student, body)
                    self.assertTrue(replay.get("idempotent_replay"))
                    self.assertEqual(replay["student_score"], result["student_score"])
                final = self.svc.run(self.student, game_id, "c1")
                if game_id == "question-quiz":
                    self.assertTrue(final["completed"])
                else:
                    self.assertEqual(final["class_progress"], 6)
                    self.assertEqual(final["goal_target"], 6)
                    self.assertEqual(self.db.collection("gameContentSessions").document(started["session_id"]).get().to_dict()["status"], "completed")

    def test_client_score_wrong_shape_replay_conflict_and_solve_cap(self):
        _, started = self.start("question-quiz")
        run = self.svc.run(self.student, "question-quiz", "c1")
        with self.assertRaises(IdentityError):
            self.svc.submit_answer(self.student, {"class_id": "c1", "game_id": "question-quiz", "problem_id": "q-tf", "request_id": "request_000", "answer": {"selected": True}, "score": 999})
        with self.assertRaises(IdentityError):
            self.svc.submit_answer(self.student, {"class_id": "c1", "game_id": "question-quiz", "problem_id": "q-tf", "request_id": "request_000", "answer": {"selected": True, "correct": True}})
        body = {"class_id": "c1", "game_id": "question-quiz", "problem_id": "q-tf", "request_id": "request_000", "answer": {"selected": False}}
        first = self.svc.submit_answer(self.student, body)
        with self.assertRaises(IdentityError):
            self.svc.submit_answer(self.student, {**body, "answer": {"selected": True}})
        for idx in (1, 2):
            self.svc.submit_answer(self.student, {**body, "request_id": f"request_00{idx}", "answer": {"selected": False}})
        with self.assertRaises(IdentityError):
            self.svc.submit_answer(self.student, {**body, "request_id": "request_003", "answer": {"selected": False}})
        remaining = self.svc.run(self.student, "question-quiz", "c1")
        self.assertEqual(remaining["question"]["id"], "q-mc")
        self.assertEqual(remaining["attempts_used"], 0)

    def test_student_membership_revocation_and_cross_class_are_denied(self):
        _, started = self.start("question-quiz")
        with self.assertRaises(IdentityError):
            self.svc.run({"id": "s1", "role": "student"}, "question-quiz", "c2")
        self.db.collection("classMemberships").document("c1__s1").update({"active": False})
        with self.assertRaises(IdentityError):
            self.svc.run(self.student, "question-quiz", "c1")

    def test_teacher_can_stop_only_supported_content_mode(self):
        _, started = self.start("question-quiz")
        result = self.svc.stop(self.teacher, {"class_id": "c1", "game_id": "question-quiz"})
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["game_id"], "question-quiz")
        with self.assertRaises(IdentityError):
            self.svc.stop(self.teacher, {"class_id": "c1", "game_id": "unknown"})

    def test_release_frees_content_scope_for_another_class(self):
        from cloud.game_service import GameService

        _, started = self.start("question-quiz")
        games = GameService.__new__(GameService)
        games.db = self.db
        games._verify_class_access = lambda actor, class_id, required_role="any", action="read": self.identity.authorize_teacher_class(
            actor["id"], class_id, action=action,
        )

        with self.assertRaises(IdentityError):
            GameService.release_game(games, {"id": "other-teacher", "role": "teacher"}, "question-quiz", {"class_id": "c1"})
        self.assertTrue(self.db.collection("gameScopes").document("question-quiz__c1").get().exists)

        result = GameService.release_game(games, self.teacher, "question-quiz", {"class_id": "c1"})
        self.assertTrue(result["released"])
        self.assertFalse(self.db.collection("gameScopes").document("question-quiz__c1").get().exists)
        self.assertEqual(self.db.collection("gameRooms").document("question-quiz__c1").get().to_dict()["status"], "stopped")
        self.assertEqual(self.db.collection("gameContentSessions").document(started["session_id"]).get().to_dict()["status"], "stopped")

        next_set = self.svc.create_set(self.teacher, {"class_id": "c2", "title": "두 번째 학급", "problem_ids": ["q-tf"]})
        next_room = self.svc.start(self.teacher, {"class_id": "c2", "set_id": next_set["id"], "game_id": "question-quiz"})
        self.assertEqual(next_room["class_id"], "c2")


class GameContentRetentionScopeTests(unittest.TestCase):
    def test_only_expired_closed_session_children_are_selected(self):
        from cloud.evaluation_materials import _expired_game_content_records

        db = Database()
        sessions = db.collection("gameContentSessions")
        sessions.document("closed-expired").set({"class_id": "c1", "status": "stopped", "ended_at": "2000-01-01T00:00:00+00:00"})
        sessions.document("active-old").set({"class_id": "c1", "status": "running", "created_at": "2000-01-01T00:00:00+00:00"})
        sessions.document("closed-recent").set({"class_id": "c1", "status": "completed", "completed_at": "2999-01-01T00:00:00+00:00"})
        db.collection("gameContentAttempts").document("a1").set({"class_id": "c1", "session_id": "closed-expired"})
        db.collection("gameContentAttempts").document("a2").set({"class_id": "c2", "session_id": "closed-expired"})
        db.collection("gameContentProgress").document("p1").set({"class_id": "c1", "session_id": "closed-expired"})
        db.collection("gameRooms").document("question-quiz__c1").set({"class_id": "c1", "content_session_id": "closed-expired", "participants": {"s1": {"name": "학생"}}})
        db.collection("gameRooms").document("other-game__c1").set({"class_id": "c1", "participants": {"s1": {"name": "학생"}}})
        result = _expired_game_content_records(db, "c1", "2026-01-01T00:00:00+00:00")
        self.assertEqual([row["id"] for row in result["gameContentSessions"]], ["closed-expired"])
        self.assertEqual([row["id"] for row in result["gameContentAttempts"]], ["a1"])
        self.assertEqual([row["id"] for row in result["gameContentProgress"]], ["p1"])
        self.assertEqual([row["id"] for row in result["gameRooms"]], ["question-quiz__c1"])


if __name__ == "__main__":
    unittest.main()
