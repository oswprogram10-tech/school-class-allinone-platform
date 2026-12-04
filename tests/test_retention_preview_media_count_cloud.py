"""Cloud retention deletion preview: the media count is what the deletion deletes (O26).

EvaluationMaterialsService.preview_retention_deletion (cloud/evaluation_materials.py) must count
an unshared expired media only when its ``answerMedia`` document exists, because
_retention_related_records deletes (and counts) only existing media documents. The media link
(``answerVersionMedia``) and the transcripts of that media id are deleted either way, and the
preview hash keeps taking the media id set, as the execution does.

Worlds, fakes, clock, payload, preview and execution runners come from
tests/test_retention_preview_orphans.py and tests/golden_retention_deletion_cloud.py.
The hash check computes the expected fingerprint from the id groups of each world with
cloud.evaluation_retention_logic.retention_deletion_preview_hash (no git history is needed).

Synthetic data only; no emulator, network or real account.
"""
import os
import sys
import unittest
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TESTS)
for _path in (ROOT, TESTS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import golden_retention_deletion_cloud as golden  # noqa: E402
import test_retention_preview_orphans as orphans  # noqa: E402
from cloud.evaluation_retention_logic import retention_deletion_preview_hash  # noqa: E402

OLD = golden.OLD
RECENT = golden.RECENT
COUNT_PAIRS = orphans.COUNT_PAIRS + (("expired_media_count", "deleted_media_count"),)


def _put(db, collection, doc_id, data):
    db.collection(collection).document(doc_id).set(data)


def _answer(db):
    _put(db, "assignments", "a1", {"class_id": "c1"})
    _put(db, "answers", "ans1", {"assignment_id": "a1"})
    _put(db, "answerVersions", "v1", {"id": "v1", "answer_id": "ans1", "assignment_id": "a1", "saved_at": OLD})


def seed_missing_media_only(db, media):
    """1. The only expired media link points at a media id without an answerMedia document."""
    _answer(db)
    _put(db, "answerVersionMedia", "avm1", {"version_id": "v1", "media_id": "m-gone"})
    _put(db, "answerTranscripts", "tr1", {"version_id": None, "media_id": "m-gone"})


def seed_existing_and_missing(db, media):
    """2. One expired media with its document (m1) and one without (m-gone)."""
    _answer(db)
    _put(db, "answerVersionMedia", "avm1", {"version_id": "v1", "media_id": "m1"})
    _put(db, "answerVersionMedia", "avm2", {"version_id": "v1", "media_id": "m-gone"})
    _put(db, "answerMedia", "m1", {"kind": "image"})
    media.put("media/m1", b"m1-bytes")
    _put(db, "answerTranscripts", "tr1", {"version_id": None, "media_id": "m1"})
    _put(db, "answerTranscripts", "tr2", {"version_id": None, "media_id": "m-gone"})


def seed_missing_shared(db, media):
    """3. A media id without a document, linked by the expired v1 and the surviving v2."""
    _answer(db)
    _put(db, "answerVersions", "v2", {"id": "v2", "answer_id": "ans1", "assignment_id": "a1", "saved_at": RECENT})
    _put(db, "answerVersionMedia", "avm1", {"version_id": "v1", "media_id": "m-gone"})
    _put(db, "answerVersionMedia", "avm2", {"version_id": "v2", "media_id": "m-gone"})


WORLDS = {
    "o26_missing_media_only": seed_missing_media_only,
    "o26_existing_and_missing": seed_existing_and_missing,
    "o26_missing_shared": seed_missing_shared,
}


def preview(world):
    with mock.patch.dict(golden.WORLDS, WORLDS):
        result, _ = orphans.run_preview(dict(world=world))
    return result


def execute(world, preview_hash):
    with mock.patch.dict(golden.WORLDS, WORLDS):
        return orphans.run_execute(dict(world=world), preview_hash)


# The id groups the preview hash takes in each world: class, versions, answers, media,
# transcripts, gradings, deliberations, version media. The media group is every unshared
# expired media id, whether or not its answerMedia document exists (as in the execution).
HASH_GROUPS = {
    "o26_missing_media_only": ("c1", ["v1"], ["ans1"], ["m-gone"], ["tr1"], [], [], ["avm1"]),
    "o26_existing_and_missing": ("c1", ["v1"], ["ans1"], ["m1", "m-gone"], ["tr1", "tr2"], [], [], ["avm1", "avm2"]),
    "o26_missing_shared": ("c1", ["v1"], [], [], [], [], [], ["avm1"]),
}
# The answerMedia documents each world holds.
MEDIA_DOCS = {"o26_missing_media_only": set(), "o26_existing_and_missing": {"m1"}, "o26_missing_shared": set()}


class PreviewMediaCountTests(unittest.TestCase):
    maxDiff = None

    def roundtrip(self, world):
        """Preview, then execute with its hash: no 409, every count pair equal."""
        result = preview(world)
        self.assertTrue(result["can_execute"])
        record = execute(world, result["preview_hash"])
        self.assertIn("result", record["outcome"], record["outcome"])
        executed = record["outcome"]["result"]
        self.assertEqual(executed["status"], "executed")
        for preview_key, result_key in COUNT_PAIRS:
            with self.subTest(count=preview_key):
                self.assertEqual(result[preview_key], executed[result_key])
        return result, executed, orphans.removed_docs(record)

    def test_1_missing_media_document_only(self):
        result, executed, removed = self.roundtrip("o26_missing_media_only")
        self.assertEqual(result["expired_media_count"], 0)
        self.assertEqual(executed["deleted_media_count"], 0)
        self.assertEqual(result["expired_version_media_count"], 1)
        self.assertEqual(result["expired_transcripts_count"], 1)
        self.assertEqual(removed, ["answerTranscripts/tr1", "answerVersionMedia/avm1", "answerVersions/v1",
                                   "answers/ans1"])

    def test_2_existing_and_missing_media(self):
        result, executed, removed = self.roundtrip("o26_existing_and_missing")
        self.assertEqual(result["expired_media_count"], 1)
        self.assertEqual(executed["deleted_media_count"], 1)
        self.assertIn("answerMedia/m1", removed)
        self.assertEqual(result["expired_transcripts_count"], 2)

    def test_3_missing_media_kept_by_surviving_version(self):
        result, executed, removed = self.roundtrip("o26_missing_shared")
        self.assertEqual(result["expired_media_count"], 0)
        self.assertEqual(result["preserved_media_count"], 1)
        self.assertEqual(removed, ["answerVersionMedia/avm1", "answerVersions/v1"])

    def test_5_preview_hash_still_takes_every_unshared_media_id(self):
        self.assertEqual(sorted(HASH_GROUPS), sorted(WORLDS))
        for world, groups in HASH_GROUPS.items():
            with self.subTest(world=world):
                result = preview(world)
                self.assertEqual(result["preview_hash"], retention_deletion_preview_hash(*groups))
                # Narrowing the media group to existing documents would give another hash
                # wherever a document is missing (and the execution would refuse it with 409).
                existing_only = list(groups)
                existing_only[3] = [mid for mid in groups[3] if mid in MEDIA_DOCS[world]]
                narrowed = retention_deletion_preview_hash(*existing_only)
                if existing_only[3] != groups[3]:
                    self.assertNotEqual(result["preview_hash"], narrowed)
                self.assertEqual(result["expired_media_count"], len(existing_only[3]))


if __name__ == "__main__":
    unittest.main()
