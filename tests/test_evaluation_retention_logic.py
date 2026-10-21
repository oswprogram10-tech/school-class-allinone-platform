"""Focused tests for pure retention preview logic."""
import hashlib
import unittest

from cloud.evaluation_retention_logic import retention_deletion_preview_hash


class RetentionPreviewHashTests(unittest.TestCase):
    def test_preserves_existing_preview_hash_format(self):
        groups = (
            "class-1",
            {"v-2", "v-1"},
            {"answer-1"},
            {"media-2", "media-1"},
            {"transcript-1"},
            {"grading-1"},
            {"deliberation-1"},
            {"version-media-1"},
        )
        legacy_elements = [groups[0], *(",".join(sorted(group)) for group in groups[1:])]
        expected = hashlib.sha256(":".join(legacy_elements).encode("utf-8")).hexdigest()

        actual = retention_deletion_preview_hash(*groups)

        self.assertEqual(actual, expected)

    def test_hash_is_independent_of_firestore_iteration_order(self):
        forward = retention_deletion_preview_hash(
            "class-1", ["v-1", "v-2"], ["a-1"], ["m-1", "m-2"],
            ["t-1"], ["g-1"], ["d-1"], ["vm-1"],
        )
        reversed_order = retention_deletion_preview_hash(
            "class-1", ["v-2", "v-1"], ["a-1"], ["m-2", "m-1"],
            ["t-1"], ["g-1"], ["d-1"], ["vm-1"],
        )

        self.assertEqual(forward, reversed_order)

    def test_hash_changes_when_id_moves_to_a_different_resource_group(self):
        before = retention_deletion_preview_hash(
            "class-1", ["v-1"], ["a-1"], ["m-1"], [], [], [], [],
        )
        moved = retention_deletion_preview_hash(
            "class-1", ["v-1"], ["a-1"], [], ["m-1"], [], [], [],
        )

        self.assertNotEqual(before, moved)

    def test_hash_covers_expired_ai_authoring_jobs(self):
        before = retention_deletion_preview_hash(
            "class-1", [], [], [], [], [], [], [], [],
        )
        after = retention_deletion_preview_hash(
            "class-1", [], [], [], [], [], [], [], ["ai-job-1"],
        )
        self.assertNotEqual(before, after)

    def test_hash_covers_expired_classroom_diagnostic_records(self):
        before = retention_deletion_preview_hash(
            "class-1", [], [], [], [], [], [], [], [], [],
        )
        after = retention_deletion_preview_hash(
            "class-1", [], [], [], [], [], [], [], [], [],
            ["classroomDiagnosticSessions:session-1", "classroomDiagnosticSubmissions:submission-1"],
        )
        reordered = retention_deletion_preview_hash(
            "class-1", [], [], [], [], [], [], [], [], [],
            ["classroomDiagnosticSubmissions:submission-1", "classroomDiagnosticSessions:session-1"],
        )

        self.assertNotEqual(before, after)
        self.assertEqual(after, reordered)


if __name__ == "__main__":
    unittest.main()
