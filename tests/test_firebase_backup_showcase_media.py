"""Backup coverage for teacher-uploaded showcase attachments (classShowcaseMedia)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for entry in (ROOT, ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from cloud import backup_manifest as M  # noqa: E402
from cloud import backup_scope as S  # noqa: E402
from cloud.identity import IdentityError  # noqa: E402
from test_firebase_backup import FULL_POLICY, build_service, seed  # noqa: E402

MB = 1024 * 1024


def media_row(media_id, data, status="active", **extra):
    return {"id": media_id, "class_id": "c1", "uploaded_by": "t1", "showcase_id": "s1" if status == "active" else None,
            "kind": "video", "file_name": media_id + ".mp4", "mime_type": "video/mp4", "extension": ".mp4",
            "byte_size": len(data), "sha256": M.sha256_hex(data), "storage_path": "showcase-media/" + media_id,
            "status": status, **extra}


class ShowcaseMediaBackupTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = build_service()
        seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        self.service.save_policy(self.actor, dict(FULL_POLICY))

    def run_backup(self, key):
        return self.service.create_backup(self.actor, {"idempotency_key": key, "deadline_seconds": 55})

    def test_scope_rules_cover_the_new_collections(self):
        self.assertTrue(S.validate_coverage())
        rule = S.rule_for("classShowcaseMedia")
        self.assertTrue(rule.storage)
        self.assertEqual(rule.links, ((S.WHERE_CLASS, "class_id"),))
        self.assertEqual(S.STORAGE_PREFIXES["classShowcaseMedia"], "showcase-media/")
        self.assertFalse(S.rule_for("classShowcaseUploadSessions").links)
        self.assertIn("classShowcaseMedia", S.KNOWN_COLLECTIONS)
        self.assertIn("classShowcaseUploadSessions", S.KNOWN_COLLECTIONS)

    def test_active_video_bytes_are_backed_up_and_pending_deleted_are_documents_only(self):
        video = (b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * (6 * MB // 256))[:6 * MB]
        self.db.collection("classShowcaseMedia").document("sm_active").set(media_row("sm_active", video))
        self.db.collection("classShowcaseMedia").document("sm_pending").set(media_row("sm_pending", b"pending!", "pending"))
        self.db.collection("classShowcaseMedia").document("sm_deleted").set(media_row("sm_deleted", b"deleted!", "deleted"))
        self.db.collection("classShowcaseMedia").document("sm_foreign").set(
            {**media_row("sm_foreign", b"foreign!"), "class_id": "c2"})
        self.media.put("showcase-media/sm_active", video)
        self.media.put("showcase-media/sm_pending", b"pending!")
        result = self.run_backup("showcase-media")
        self.assertEqual(result["status"], "complete", result)
        run = self.db.collection("backupRuns").document(result["run_id"]).get().to_dict()
        manifest = self.service._load_manifest(run)
        counts = {item["collection"]: item["expected_documents"] for item in manifest["scope"]["collections"]}
        self.assertEqual(counts.get("classShowcaseMedia"), 3)  # three rows of this teacher's class
        entries = [e for e in manifest["media"] if e["collection"] == "classShowcaseMedia"]
        self.assertEqual([e["id"] for e in entries], ["sm_active"])
        self.assertEqual(entries[0]["bytes"], 6 * MB)  # above the usual 5MB object limit
        self.assertEqual(entries[0]["sha256"], M.sha256_hex(video))
        self.assertEqual(self.service._read_object(self.backup, entries[0]["object"])[0], video)
        self.assertNotIn("classShowcaseUploadSessions", counts)

    def test_size_limit_is_50mb_for_this_family_only(self):
        # Direct call: deterministic, and independent of the plan deadline on a loaded machine.
        read = self.service._read_referenced_media
        big = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * (50 * MB - 12)
        self.assertEqual(len(big), 50 * MB)
        self.media.put("showcase-media/sm_big", big)
        data, generation = read(self.media, "classShowcaseMedia", "sm_big", media_row("sm_big", big))
        self.assertEqual(data, big)
        over = big + b"\x00"
        self.media.put("showcase-media/sm_big", over)
        with self.assertRaises(IdentityError) as ctx:
            read(self.media, "classShowcaseMedia", "sm_big", media_row("sm_big", over))
        self.assertEqual(ctx.exception.code, "BACKUP_TOO_LARGE")
        # the row must point at the fixed prefix and match its own hash
        wrong = {**media_row("sm_big", over[:100]), "storage_path": "media/sm_big"}
        self.media.put("showcase-media/sm_small", over[:100])
        with self.assertRaises(IdentityError):
            read(self.media, "classShowcaseMedia", "sm_small", wrong)

    def test_other_families_keep_the_5mb_limit(self):
        read = self.service._read_referenced_media
        data = b"x" * (5 * MB + 1)
        row = {"file_size": len(data), "sha256": M.sha256_hex(data), "storage_path": "inquiry_materials/if_big"}
        self.media.put("inquiry_materials/if_big", data)
        with self.assertRaises(IdentityError) as ctx:
            read(self.media, "inquiryFiles", "if_big", row)
        self.assertEqual(ctx.exception.code, "BACKUP_TOO_LARGE")
        ok = b"x" * (5 * MB)
        self.media.put("inquiry_materials/if_ok", ok)
        self.assertEqual(read(self.media, "inquiryFiles", "if_ok", {
            "file_size": len(ok), "sha256": M.sha256_hex(ok), "storage_path": "inquiry_materials/if_ok"})[0], ok)

    def test_exhibitions_are_in_scope_and_cover_bytes_are_backed_up(self):
        rule = S.rule_for("classExhibitions")
        self.assertEqual(rule.links, ((S.WHERE_CLASS, "class_id"),))
        self.assertFalse(rule.storage)
        self.assertEqual(rule.privacy, "class_content")
        self.assertIn("classExhibitions", S.KNOWN_COLLECTIONS)
        self.assertTrue(S.validate_coverage())
        cover = b"RIFF" + (60).to_bytes(4, "little") + b"WEBP" + b"VP8 " + bytes(60)
        self.db.collection("classExhibitions").document("ex1").set({
            "id": "ex1", "class_id": "c1", "title": "봄", "status": "open", "theme": "green", "cover_media_id": "sm_cover"})
        self.db.collection("classExhibitions").document("ex_foreign").set({
            "id": "ex_foreign", "class_id": "c2", "title": "남의 반", "status": "open", "cover_media_id": None})
        self.db.collection("classShowcaseItems").document("work1").set({
            "id": "work1", "class_id": "c1", "exhibition_id": "ex1", "title": "작품", "status": "published"})
        row = media_row("sm_cover", cover, kind="image", file_name="cover.webp", mime_type="image/webp",
                        extension=".webp", source="cover", exhibition_id="ex1")
        row["showcase_id"] = None  # a cover belongs to an exhibition, not to a work
        self.db.collection("classShowcaseMedia").document("sm_cover").set(row)
        self.media.put("showcase-media/sm_cover", cover)
        result = self.run_backup("exhibition-cover")
        self.assertEqual(result["status"], "complete", result)
        run = self.db.collection("backupRuns").document(result["run_id"]).get().to_dict()
        manifest = self.service._load_manifest(run)
        counts = {item["collection"]: item["expected_documents"] for item in manifest["scope"]["collections"]}
        self.assertEqual(counts.get("classExhibitions"), 1)  # only this teacher's class
        entries = [e for e in manifest["media"] if e["collection"] == "classShowcaseMedia"]
        self.assertEqual([e["id"] for e in entries], ["sm_cover"])
        self.assertEqual(self.service._read_object(self.backup, entries[0]["object"])[0], cover)

    def test_showcase_media_is_not_a_restore_family(self):
        # Showcase documents are never restored, so their bytes must not be copied back or counted.
        import cloud.backup_service as BS
        self.assertNotIn("classShowcaseMedia", BS.RESTORE_COLLECTIONS)
        many = [{"collection": "classShowcaseMedia", "id": f"m{i}", "bytes": 50 * MB}
                for i in range(BS.MAX_ACTIVE_RESTORE_MEDIA_OBJECTS + 1)]
        self.assertIsNone(BS.BackupService._restore_limit_plan({"totals": {"documents": 1}, "media": many}))
        blocked = BS.BackupService._restore_limit_plan({"totals": {"documents": 1}, "media": many + [
            {"collection": "answerMedia", "id": "a", "bytes": BS.MAX_ACTIVE_RESTORE_MEDIA_BYTES + 1}]})
        self.assertEqual(blocked["blockers"], ["media_byte_limit"])
        self.assertEqual(blocked["media"]["total_in_backup"], 1)


if __name__ == "__main__":
    unittest.main()
