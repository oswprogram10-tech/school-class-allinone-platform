"""Concurrency tests for shared-notes saves ('모둠 공유 기록 저장') in both editions.

Two saves that saw the same version must never both report success:
one of them wins (version + 1, its content stored) and the other gets the
existing conflict response.

Cloud edition (CloudInquiryService):
    The shared fake Firestore in tests/test_firebase_inquiry.py only has a
    pass-through transaction (each write is applied at once, nothing can
    conflict), so this file wraps it to emulate the part of real Firestore
    behaviour that matters here:
      * db.transaction() returns a transaction that remembers every document
        read through ref.get(transaction=tx) together with the data it saw;
      * writes made through tx.update/tx.set/tx.create are buffered and only
        applied on commit;
      * on commit, if any document read in the transaction has changed since
        it was read, nothing is written and the transactional function is run
        again (up to 5 attempts, like google.cloud.firestore.transactional);
        when every attempt conflicts, ValueError is raised, as the real
        decorator does.
    Differences from real Firestore: the real server SDK locks documents read
    in a transaction (pessimistic) instead of comparing data at commit, it
    also aborts on lock timeouts and contention we do not model, it checks
    update times instead of data, and it has no single-process ordering. The
    overlap itself is forced deterministically: the first save's read of the
    notes document runs the second save to completion before returning.

Classroom PC edition (서버 InquiryService):
    Two threads send saves with the same expected_version at the same time,
    repeated 20 times, against a temporary SQLite database.
"""

from __future__ import annotations

import copy
import os
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    from test_firebase_inquiry import (
        FakeCollection,
        FakeDocRef,
        FakeFirestore,
        FakeIdentityService,
        FakeStorageBucket,
    )
except ImportError:
    from tests.test_firebase_inquiry import (
        FakeCollection,
        FakeDocRef,
        FakeFirestore,
        FakeIdentityService,
        FakeStorageBucket,
    )

from cloud.config import Settings
from cloud.inquiry_service import CloudInquiryService
from 서버.essay_service import EssayService
from 서버.inquiry_service import InquiryService

NOTES_COLLECTION = "inquirySharedNotes"
MAX_TX_ATTEMPTS = 5


# --------------------------------------------------------------------------- fake Firestore transactions
class _TxContention(Exception):
    """A document read in the transaction changed before commit."""


class FakeTransaction:
    def __init__(self, db):
        self.db = db
        self._reads = {}
        self._writes = []

    def _begin(self):
        self._reads = {}
        self._writes = []

    def _record_read(self, path, data):
        self._reads.setdefault(path, copy.deepcopy(data))

    def update(self, ref, data):
        self._writes.append(("update", ref, copy.deepcopy(dict(data))))

    def set(self, ref, data, merge=False):
        self._writes.append(("set", ref, copy.deepcopy(dict(data))))

    def create(self, ref, data):
        self._writes.append(("create", ref, copy.deepcopy(dict(data))))

    def _commit(self):
        for path, seen in self._reads.items():
            if self.db.data.get(path) != seen:
                self.db.tx_contentions += 1
                raise _TxContention(path)
        for op, ref, data in self._writes:
            getattr(ref, op)(data)


def fake_transactional(fn):
    """Stand-in for google.cloud.firestore.transactional (retry on contention)."""

    def run(transaction):
        for _ in range(MAX_TX_ATTEMPTS):
            transaction._begin()
            transaction.db.tx_attempts += 1
            result = fn(transaction)
            try:
                transaction._commit()
            except _TxContention:
                continue
            return result
        raise ValueError(f"Failed to commit transaction in {MAX_TX_ATTEMPTS} attempts.")

    return run


class TxFakeDocRef(FakeDocRef):
    def get(self, transaction=None):
        snap = super().get(transaction=transaction)
        is_note = self.path.startswith(NOTES_COLLECTION + "/")
        if is_note:
            self.db.note_reads += 1
        if transaction is not None:
            transaction._record_read(self.path, self.db.data.get(self.path))
        if is_note and self.db.after_note_read:
            hook = self.db.after_note_read.pop(0)
            hook()
        return snap

    def update(self, data):
        if self.path.startswith(NOTES_COLLECTION + "/"):
            self.db.note_writes += 1
        super().update(data)


class TxFakeCollection(FakeCollection):
    def document(self, doc_id):
        return TxFakeDocRef(self.db, f"{self.collection}/{doc_id}")


class TxFakeFirestore(FakeFirestore):
    def __init__(self):
        super().__init__()
        self.after_note_read = []
        self.note_reads = 0
        self.note_writes = 0
        self.tx_attempts = 0
        self.tx_contentions = 0

    def collection(self, name):
        return TxFakeCollection(self, name)

    def transaction(self):
        return FakeTransaction(self)

    def reset_counters(self):
        self.note_reads = 0
        self.note_writes = 0
        self.tx_attempts = 0
        self.tx_contentions = 0


class TxFakeIdentityService(FakeIdentityService):
    @property
    def _transactional(self):
        return fake_transactional


# --------------------------------------------------------------------------- cloud edition
class CloudSharedNotesConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.db = TxFakeFirestore()
        settings = Settings.load({
            "THINKGROW_ENV": "cloud",
            "GCLOUD_PROJECT": "synthetic-test-proj",
            "THINKGROW_PUBLIC_ORIGIN": "https://test.invalid",
            "THINKGROW_SERVICE_STATE": "active",
        })
        self.identity = TxFakeIdentityService(self.db, settings)
        self.service = CloudInquiryService(self.identity, storage_bucket=FakeStorageBucket())

        self.teacher = {"id": "teacher_01", "role": "teacher", "name": "김교사"}
        self.db.collection("teachers").document("teacher_01").set(
            {"id": "teacher_01", "uid": "uid_teacher_01", "name": "김교사", "active": True})
        self.class_id = "class_synthetic"
        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id, "owner_id": "teacher_01", "name": "합성 학급",
            "grade": "5", "section": "1", "active": True,
        })
        for idx in (1, 2):
            sid = f"st_0{idx}"
            self.db.collection("students").document(sid).set(
                {"id": sid, "name": f"학생{idx}", "login": f"syn{idx}", "password": "x", "active": True})
            self.db.collection("classMemberships").document(f"{self.class_id}__{sid}").set(
                {"class_id": self.class_id, "student_id": sid, "number": str(idx), "active": True})

        act = self.service.create_activity(self.teacher, {
            "class_id": self.class_id, "title": "동시 저장 검증", "learning_goal": "합성 목표",
        })
        self.activity_id = act["id"]
        groups = self.service.auto_assign_groups(self.teacher, self.activity_id, group_size=2)
        self.group_id = groups[0]["id"]
        self.note_path = f"{NOTES_COLLECTION}/{self.group_id}"
        self.st1 = {"id": "st_01", "role": "student"}
        self.st2 = {"id": "st_02", "role": "student"}

    def _note(self):
        return copy.deepcopy(self.db.data[self.note_path])

    def _overlap(self, first_actor, first_payload, second_actor, second_payload):
        """Run the second save to completion right after the first save reads the notes."""
        results = {}

        def run_second():
            results["second"] = self.service.sync_shared_notes(
                second_actor, self.activity_id, self.group_id, second_payload)

        self.db.after_note_read.append(run_second)
        results["first"] = self.service.sync_shared_notes(
            first_actor, self.activity_id, self.group_id, first_payload)
        self.assertEqual(self.db.after_note_read, [], "overlap hook did not run")
        return results["first"], results["second"]

    def test_fake_transaction_reruns_when_read_document_changes(self):
        # Self-check of the emulation used below (not of the service).
        ref = self.db.collection("syntheticDocs").document("d1")
        ref.set({"n": 1})
        calls = []

        def body(tx):
            calls.append(1)
            n = ref.get(transaction=tx).to_dict()["n"]
            if len(calls) == 1:
                ref.update({"n": 10})  # a concurrent writer before our commit
            tx.update(ref, {"n": n + 1})
            return n

        self.assertEqual(fake_transactional(body)(self.db.transaction()), 10)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.db.data["syntheticDocs/d1"], {"n": 11})

    def test_overlapping_saves_with_same_expected_version_lose_nothing(self):
        v = self._note()["version"]
        first, second = self._overlap(
            self.st1, {"expected_version": v, "conclusion": "A 결론"},
            self.st2, {"expected_version": v, "conclusion": "B 결론"},
        )
        outcomes = sorted([bool(first["conflict"]), bool(second["conflict"])])
        self.assertEqual(outcomes, [False, True],
                         f"both saves reported success: first={first}, second={second}")
        winner, loser = (first, second) if not first["conflict"] else (second, first)
        note = self._note()
        self.assertEqual(note["version"], v + 1)
        self.assertEqual(winner["version"], v + 1)
        self.assertEqual(note["conclusion"], winner["shared_notes"]["conclusion"])
        self.assertEqual(loser["current_version"], v + 1)
        self.assertEqual(loser["shared_notes"]["conclusion"], note["conclusion"])
        self.assertEqual(loser["message"], "다른 모둠원이 내용을 먼저 저장했습니다. 최신 내용을 확인하세요.")
        self.assertEqual(list(loser.keys()), ["conflict", "current_version", "shared_notes", "message"])

    def test_overlapping_saves_repeated_20_times_are_stable(self):
        for i in range(20):
            v = self._note()["version"]
            first, second = self._overlap(
                self.st1, {"expected_version": v, "conclusion": f"A{i}"},
                self.st2, {"expected_version": v, "conclusion": f"B{i}"},
            )
            self.assertEqual(sorted([bool(first["conflict"]), bool(second["conflict"])]), [False, True], f"round {i}")
            self.assertEqual(self._note()["version"], v + 1, f"round {i}")

    def test_overlapping_saves_without_expected_version_both_apply(self):
        v = self._note()["version"]
        first, second = self._overlap(
            self.st1, {"conclusion": "A 결론"},
            self.st2, {"conclusion": "B 결론"},
        )
        self.assertFalse(first["conflict"])
        self.assertFalse(second["conflict"])
        note = self._note()
        # Each save must be counted: the later commit (first) re-reads v+1 and writes v+2.
        self.assertEqual(note["version"], v + 2)
        self.assertEqual(note["conclusion"], "A 결론")
        self.assertEqual(first["version"], v + 2)
        self.assertEqual(second["version"], v + 1)

    def test_jigsaw_mode_records_process_event_only_for_winner(self):
        act_ref = self.db.collection("inquiryActivities").document(self.activity_id)
        act_ref.update({"mode": "jigsaw"})
        events = []
        self.service.record_process_event = lambda **kwargs: events.append(kwargs)

        v = self._note()["version"]
        first, second = self._overlap(
            self.teacher, {"expected_version": v, "conclusion": "교사 A"},
            self.teacher, {"expected_version": v, "conclusion": "교사 B"},
        )
        winner = first if not first["conflict"] else second
        self.assertEqual(len(events), 1, f"events={events}")
        self.assertEqual(events[0]["event_type"], "artifact_version")
        self.assertEqual(events[0]["details"]["version"], winner["version"])
        self.assertEqual(events[0]["details"]["action"], "sync_notes")

    def test_single_save_reads_and_writes_notes_once(self):
        v = self._note()["version"]
        self.db.reset_counters()
        res = self.service.sync_shared_notes(self.st1, self.activity_id, self.group_id, {
            "expected_version": v, "conclusion": "단독 저장",
        })
        self.assertEqual(list(res.keys()), ["conflict", "version", "shared_notes"])
        self.assertFalse(res["conflict"])
        self.assertEqual(res["version"], v + 1)
        self.assertEqual(list(res["shared_notes"].keys()),
                         ["version", "cards", "conclusion", "checklist", "mission_progress", "updated_by", "updated_at"])
        self.assertEqual(self.db.note_reads, 1)
        self.assertEqual(self.db.note_writes, 1)
        self.assertEqual(self._note()["conclusion"], "단독 저장")


# --------------------------------------------------------------------------- classroom PC edition
class LocalSharedNotesConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.temp_dir.name, "concurrency.sqlite3")
        EssayService(db_path)
        self.svc = InquiryService(db_path)
        with self.svc.connection() as db:
            db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES ('t1', 'teacher', '김선생', 'active', '2026-10-18T00:00:00Z')")
            db.execute("INSERT INTO classes (id, name, teacher_id, grade, section, status, created_at) VALUES ('c1', '합성 학급', 't1', '5', '1', 'active', '2026-10-18T00:00:00Z')")
            for i in (1, 2):
                db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES (?, 'student', ?, 'active', '2026-10-18T00:00:00Z')", (f"s{i}", f"학생{i}"))
                db.execute("INSERT INTO class_members (class_id, student_id, number, status, joined_at) VALUES ('c1', ?, ?, 'active', '2026-10-18T00:00:00Z')", (f"s{i}", str(i)))
        act = self.svc.create_activity("t1", {"class_id": "c1", "title": "동시 저장", "learning_goal": "목표"})
        self.act_id = act["id"]
        groups = self.svc.manual_assign_groups("t1", self.act_id, [
            {"name": "1모둠", "members": [{"student_id": "s1"}, {"student_id": "s2"}]},
        ])
        self.g_id = groups[0]["id"]
        self.svc.set_activity_status("t1", self.act_id, "in_progress")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_concurrent_saves_with_same_expected_version_never_both_succeed(self):
        for i in range(20):
            v = self.svc.get_group_workspace("s1", self.act_id, self.g_id)["shared_notes"]["version"]
            barrier = threading.Barrier(2)
            results, errors = {}, []

            def save(actor, text):
                try:
                    barrier.wait()
                    results[actor] = self.svc.sync_shared_notes(
                        actor, self.act_id, self.g_id, {"expected_version": v, "conclusion": text})
                except Exception as exc:  # pragma: no cover - reported via assertion
                    errors.append(repr(exc))

            threads = [threading.Thread(target=save, args=("s1", f"s1-{i}")),
                       threading.Thread(target=save, args=("s2", f"s2-{i}"))]
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
            self.assertEqual(errors, [], f"round {i}")
            flags = sorted(bool(r["conflict"]) for r in results.values())
            self.assertEqual(flags, [False, True], f"round {i}: {results}")
            winner = next(a for a, r in results.items() if not r["conflict"])
            notes = self.svc.get_group_workspace("s1", self.act_id, self.g_id)["shared_notes"]
            self.assertEqual(notes["version"], v + 1, f"round {i}")
            self.assertEqual(notes["conclusion"], f"{winner}-{i}", f"round {i}")


if __name__ == "__main__":
    unittest.main()
