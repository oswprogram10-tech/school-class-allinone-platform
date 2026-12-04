"""Classroom retention deletion: the preview counts what the deletion removes.

EssayStage4Mixin.preview_retention_deletion (서버/essay_stage4.py) must announce the same
numbers that execute_retention_deletion then deletes (its version query, and
_retention_delete_expired_answers / _retention_delete_expired_game_content):

* (a) an answer is deleted only when none of its versions survives the deletion;
* (b) one row per expired version, however many gradings it has; gradings are counted
  as the deletion selects them (every grading row of an expired version);
* (c) a version whose problem or user row is missing is still deleted (only the answer and
  assignment joins choose the versions), so the preview lists it too.

Each world is built in a temporary SQLite file with the helpers of
tests/golden_retention_deletion_local.py (same clock, same base world). For every world:
preview, count the rows of the touched tables, execute, count again, and compare the
preview with both the execution result and the real row differences.

Synthetic data only; no network, no real account.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
for _path in (ROOT, TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import golden_retention_deletion_local as golden  # noqa: E402
from 서버.essay_service import EssayService  # noqa: E402

STAGE4 = golden.STAGE4
EXPIRED_1 = golden.EXPIRED_1
EXPIRED_2 = golden.EXPIRED_2
LIVE = golden.LIVE
T0 = golden.T0
PAYLOAD = golden._pay()
TEACHER = "t-a"
CLASS = "c-1"

# Preview count -> execution result count.
COUNT_PAIRS = (
    ("expired_answers_count", "deleted_answers_count"),
    ("expired_versions_count", "deleted_versions_count"),
    ("expired_media_count", "deleted_media_count"),
    ("expired_transcripts_count", "deleted_transcripts_count"),
    ("expired_gradings_count", "deleted_gradings_count"),
    ("expired_ai_authoring_jobs_count", "deleted_ai_authoring_jobs_count"),
    ("expired_game_content_sessions_count", "deleted_game_content_sessions_count"),
    ("expired_game_content_attempts_count", "deleted_game_content_attempts_count"),
    ("expired_game_content_progress_count", "deleted_game_content_progress_count"),
    ("expired_game_content_participants_count", "deleted_game_content_participants_count"),
)
# Preview count -> tables whose row count drops by exactly that much.
ROW_PAIRS = (
    ("expired_answers_count", ("answers",)),
    ("expired_versions_count", ("answer_versions",)),
    ("expired_media_count", ("answer_media",)),
    ("expired_transcripts_count", ("answer_transcripts", "transcripts")),
    ("expired_gradings_count", ("grading_results",)),
)
TABLES = ("answers", "answer_versions", "answer_media", "answer_transcripts", "grading_results", "transcripts")


# ---------------------------------------------------------------- world helpers
def _grade(db, grading_id, version_id, total=None, level=None, created=T0, updated=T0):
    db.execute("INSERT INTO grading_results(id,answer_version_id,grader_id,confirmed,total_score,level,"
               "created_at,updated_at) VALUES (?,?,'t-a',1,?,?,?,?)",
               (grading_id, version_id, total, level, created, updated))


def world_basic(db):
    """1. One answer with one expired version: 1 grading, 1 media, 1 transcript."""
    golden._base(db)
    golden._answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1)])
    golden._grading(db, "g-1", "v-1a", [("r-1", 3)])
    golden._media(db, "m-1", "a-1", "s-1", "v-1a", ["v-1a"], ["tr-1"])


def world_answer_kept(db):
    """2. (a) One expired and one live version of the same answer: the answer stays."""
    golden._base(db)
    golden._answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1), ("v-1b", LIVE)])


def world_answers_mixed(db):
    """3. (a) an-1 loses every version, an-2 keeps a live one: one answer is deleted."""
    golden._base(db)
    golden._answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1), ("v-1b", EXPIRED_2)])
    golden._answer(db, "an-2", "a-1", "s-2", [("v-2a", EXPIRED_1), ("v-2b", LIVE)])


def world_many_gradings(db):
    """4. (b) v-1a has 2 gradings, v-1b has 3, v-1c none: 3 versions, 5 gradings.

    Newest of v-1a: g-a2 (latest updated_at) -> level '잘함'. Newest of v-1b: g-b3 and g-b1
    share updated_at, g-b3 has the later created_at -> '7점' (g-b2 is older on both).
    """
    golden._base(db)
    golden._answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1), ("v-1b", EXPIRED_1), ("v-1c", EXPIRED_2)])
    _grade(db, "g-a1", "v-1a", total=1, updated="2029-01-02T00:00:00Z")
    _grade(db, "g-a2", "v-1a", level="잘함", updated="2029-02-02T00:00:00Z")
    _grade(db, "g-b1", "v-1b", total=4, created="2029-01-01T00:00:00Z", updated="2029-03-03T00:00:00Z")
    _grade(db, "g-b2", "v-1b", total=2, created="2029-01-05T00:00:00Z", updated="2029-01-05T00:00:00Z")
    _grade(db, "g-b3", "v-1b", total=7, created="2029-01-03T00:00:00Z", updated="2029-03-03T00:00:00Z")


def world_missing_rows(db):
    """5. (c) v-p's problem row and v-u's user row are gone (seeded here, removed with foreign keys off)."""
    golden._base(db)
    db.execute("INSERT INTO problems(id,title,subject,body,author_id,created_at,updated_at) "
               "VALUES ('p-gone','합성 삭제 문항','과학','합성 본문','t-a',?,?)", (T0, T0))
    db.execute("INSERT INTO assignments(id,problem_id,class_id,created_at) VALUES ('a-gone','p-gone','c-1',?)", (T0,))
    db.execute("INSERT INTO users(id,role,display_name,status,created_at) "
               "VALUES ('s-gone','student','합성 떠난 학생','active',?)", (T0,))
    golden._answer(db, "an-p", "a-gone", "s-1", [("v-p", EXPIRED_1)])
    golden._answer(db, "an-u", "a-1", "s-gone", [("v-u", EXPIRED_2)])
    golden._answer(db, "an-ok", "a-1", "s-1", [("v-ok", EXPIRED_1)])
    golden._grading(db, "g-u", "v-u", [("r-1", 2)])


def remove_missing_rows(path):
    """Delete the problem and user rows with foreign keys off, on a separate connection."""
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA foreign_keys = OFF")
        db.execute("DELETE FROM problems WHERE id='p-gone'")
        db.execute("DELETE FROM users WHERE id='s-gone'")
        db.commit()
    finally:
        db.close()


def world_shared_media(db):
    """6. The expired v-1a and the live v-1b share m-1: the media and its transcript stay."""
    golden._base(db)
    golden._answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1), ("v-1b", LIVE)])
    golden._media(db, "m-1", "a-1", "s-1", "v-1a", ["v-1a", "v-1b"], ["tr-1"])


def world_nothing(db):
    """7. Nothing expired."""
    golden._base(db)
    golden._answer(db, "an-1", "a-1", "s-1", [("v-1a", LIVE)])
    golden._grading(db, "g-1", "v-1a", [("r-1", 3)])


def world_other_class(db):
    """8. Expired data of class c-2 is not counted; c-1 has one expired answer of its own."""
    golden._base(db)
    golden._answer(db, "an-1", "a-1", "s-1", [("v-1a", EXPIRED_1)])
    golden._answer(db, "an-9", "a-9", "s-9", [("v-9a", EXPIRED_1), ("v-9b", EXPIRED_2)])
    golden._grading(db, "g-9", "v-9a", [("r-1", 1)])
    golden._media(db, "m-9", "a-9", "s-9", "v-9a", ["v-9a"], ["tr-9"])


def world_legacy_transcripts(db):
    """The old ``transcripts`` table, when present, is counted by version as the deletion does."""
    world_answers_mixed(db)
    golden._legacy_transcripts(db, [("lt-1", "v-1a"), ("lt-2", "v-2a"), ("lt-3", "v-2b")])


# ---------------------------------------------------------------- harness
class World:
    def __init__(self, seed, after_seed=None):
        self.dir = tempfile.mkdtemp(prefix="retention-preview-local-")
        self.path = str(Path(self.dir) / "essay.sqlite3")
        EssayService(self.path)
        db = sqlite3.connect(self.path)
        try:
            db.execute("PRAGMA foreign_keys = ON")
            seed(db)
            db.commit()
        finally:
            db.close()
        if after_seed is not None:
            after_seed(self.path)
        self.service = EssayService(self.path)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def counts(self):
        db = sqlite3.connect(self.path)
        try:
            out = {}
            for table in TABLES:
                try:
                    out[table] = db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                except sqlite3.OperationalError:
                    out[table] = 0
            return out
        finally:
            db.close()

    def ids(self, table):
        db = sqlite3.connect(self.path)
        try:
            return {row[0] for row in db.execute(f'SELECT id FROM "{table}"')}
        finally:
            db.close()

    def preview(self):
        with self._clock():
            return self.service.preview_retention_deletion(TEACHER, CLASS)

    def execute(self):
        with self._clock():
            return self.service.execute_retention_deletion(TEACHER, dict(PAYLOAD))

    @staticmethod
    def _clock():
        return _Clock()


class _Clock:
    def __enter__(self):
        self.patches = [mock.patch.object(STAGE4, "datetime", golden.FixedDatetime),
                        mock.patch.object(STAGE4, "time", golden._FakeTime())]
        for patch in self.patches:
            patch.start()

    def __exit__(self, *exc):
        for patch in reversed(self.patches):
            patch.stop()


def roundtrip(test, seed, after_seed=None):
    """Preview, execute, and compare. Returns (preview, result, deleted version ids, world row counts)."""
    world = World(seed, after_seed)
    test.addCleanup(world.close)
    preview = world.preview()
    test.assertTrue(preview["can_execute"], preview)
    before = world.counts()
    versions_before = world.ids("answer_versions")
    result = world.execute()
    test.assertEqual(result["status"], "executed")
    after = world.counts()
    removed_versions = versions_before - world.ids("answer_versions")
    for preview_key, result_key in COUNT_PAIRS:
        with test.subTest(count=preview_key):
            test.assertEqual(preview[preview_key], result[result_key])
    for preview_key, tables in ROW_PAIRS:
        with test.subTest(rows=preview_key):
            test.assertEqual(preview[preview_key], sum(before[t] - after[t] for t in tables))
    detail_ids = [row["version_id"] for row in preview["details"]]
    test.assertEqual(len(detail_ids), len(set(detail_ids)))
    test.assertEqual(len(detail_ids), preview["expired_versions_count"])
    test.assertEqual(set(detail_ids), removed_versions)
    return preview, result, removed_versions


# ---------------------------------------------------------------- tests
class PreviewMatchesDeletionTests(unittest.TestCase):
    maxDiff = None

    def test_1_basic(self):
        preview, _, _ = roundtrip(self, world_basic)
        self.assertEqual([preview[key] for key, _ in COUNT_PAIRS[:5]], [1, 1, 1, 1, 1])
        row = preview["details"][0]
        self.assertEqual((row["version_id"], row["student_name"], row["assignment_title"]),
                         ("v-1a", "합성 학생1", "합성 문항"))
        self.assertTrue(row["has_grading"])
        self.assertEqual(row["grading_info"], "3점")

    def test_2_answer_with_live_version_is_kept(self):
        preview, _, _ = roundtrip(self, world_answer_kept)
        self.assertEqual(preview["expired_answers_count"], 0)
        self.assertEqual(preview["expired_versions_count"], 1)

    def test_3_only_fully_expired_answer_is_counted(self):
        preview, _, removed = roundtrip(self, world_answers_mixed)
        self.assertEqual(preview["expired_answers_count"], 1)
        self.assertEqual(removed, {"v-1a", "v-1b", "v-2a"})

    def test_4_one_row_per_version_with_many_gradings(self):
        preview, _, _ = roundtrip(self, world_many_gradings)
        self.assertEqual(preview["expired_versions_count"], 3)
        self.assertEqual(preview["expired_gradings_count"], 5)
        self.assertEqual(len(preview["details"]), 3)
        rows = {row["version_id"]: row for row in preview["details"]}
        self.assertEqual((rows["v-1a"]["has_grading"], rows["v-1a"]["grading_info"]), (True, "잘함"))
        self.assertEqual((rows["v-1b"]["has_grading"], rows["v-1b"]["grading_info"]), (True, "7점"))
        self.assertEqual((rows["v-1c"]["has_grading"], rows["v-1c"]["grading_info"]), (False, None))

    def test_5_missing_problem_or_user_row(self):
        preview, _, removed = roundtrip(self, world_missing_rows, remove_missing_rows)
        rows = {row["version_id"]: row for row in preview["details"]}
        self.assertEqual(set(rows), {"v-p", "v-u", "v-ok"})
        self.assertEqual(rows["v-p"]["assignment_title"], "(삭제된 문제)")
        self.assertEqual(rows["v-p"]["student_name"], "합성 학생1")
        self.assertEqual(rows["v-u"]["student_name"], "(삭제된 계정)")
        self.assertEqual(rows["v-u"]["student_id"], "s-gone")
        self.assertEqual(rows["v-u"]["assignment_title"], "합성 문항")
        self.assertEqual(rows["v-ok"]["student_name"], "합성 학생1")
        self.assertEqual(preview["expired_answers_count"], 3)
        self.assertEqual(preview["expired_gradings_count"], 1)

    def test_6_shared_media_is_preserved(self):
        preview, _, _ = roundtrip(self, world_shared_media)
        self.assertEqual(preview["expired_media_count"], 0)
        self.assertEqual(preview["preserved_media_count"], 1)
        self.assertEqual(preview["expired_transcripts_count"], 0)

    def test_7_nothing_expired(self):
        preview, _, _ = roundtrip(self, world_nothing)
        for key, _ in COUNT_PAIRS:
            with self.subTest(count=key):
                self.assertEqual(preview[key], 0)
        self.assertEqual(preview["details"], [])

    def test_8_other_class_is_not_counted(self):
        preview, _, removed = roundtrip(self, world_other_class)
        self.assertEqual(removed, {"v-1a"})
        self.assertEqual([preview[key] for key, _ in COUNT_PAIRS[:5]], [1, 1, 0, 0, 0])

    def test_legacy_transcripts_table(self):
        preview, result, _ = roundtrip(self, world_legacy_transcripts)
        self.assertEqual(preview["expired_transcripts_count"], 2)

    def test_golden_worlds(self):
        """The worlds of the deletion golden (tests/golden_retention_deletion_local.py) agree too."""
        for name in ("rich", "rich_legacy", "single", "single_gone", "distinct_counts", "many_answers", "nothing"):
            with self.subTest(world=name):
                roundtrip(self, golden.WORLDS[name])


if __name__ == "__main__":
    unittest.main()
