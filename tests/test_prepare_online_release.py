"""Offline upload boundaries, runtime completeness and separate package contracts."""
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts.prepare_online_release import (
    ROOT, classify, create_bundle, inventory_snapshot, source_snapshot,
    validate_hosting, validate_server_sources,
)


class PreparationBoundaryTests(unittest.TestCase):
    def test_private_and_generated_files_cannot_become_upload_sources(self):
        for name in ("서버/data/student.sqlite3", "backups/lesson.zip", "cloud/.env", "cloud/service.key"):
            self.assertEqual(classify(name, {name}), "preserve-private", name)
        self.assertEqual(classify("교사용_프로그램/pico/node_modules/ws/index.js"), "dependencies")
        self.assertEqual(classify("tests/tmp/large-file.bin"), "generated")
        self.assertEqual(classify("dist/firebase/hosting/index.html"), "generated")
        self.assertEqual(classify("cloud/identity.py", {"cloud/identity.py"}), "server-source")
        self.assertEqual(classify("서버/start_server.py"), "lan-only")
        self.assertEqual(classify("tests/test_question_types.py"), "development")
        with tempfile.TemporaryDirectory(dir=ROOT / "dist") as temp:
            with self.assertRaisesRegex(ValueError, "Excluded path"):
                source_snapshot(Path(temp), {".env"})

    def test_inventory_uses_metadata_redacts_private_names_and_skips_its_own_output(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "dist") as temp:
            root = Path(temp)
            (root / "backups").mkdir()
            (root / "backups/private-student-name.zip").write_bytes(b"synthetic")
            (root / "node_modules").mkdir()
            (root / "node_modules/index.js").write_bytes(b"module")
            output = root / "dist/online-release/bundle/operator"
            output.mkdir(parents=True)
            (output / "not-in-inventory.txt").write_bytes(b"generated")
            with patch.object(Path, "read_bytes", side_effect=AssertionError("Excluded contents were read")):
                result = inventory_snapshot(root, output / "files.csv", set(), set())
            self.assertEqual(result["files"], 2)
            self.assertEqual(result["bytes"], 15)
            csv = (output / "files.csv").read_text(encoding="utf-8-sig")
            self.assertNotIn("private-student-name", csv)
            self.assertIn("[preserve-private]/1", csv)
            self.assertNotIn("not-in-inventory", csv)
            self.assertEqual(result["metadata_errors"], [])

    def test_unlisted_internal_imports_and_docker_omissions_stop_preparation(self):
        content = {".dockerignore": b"**\n!cloud/\n", "cloud/routes.py": b"x = 1\n"}
        with self.assertRaisesRegex(ValueError, "Docker allowlist"):
            validate_server_sources(content)
        content[".dockerignore"] += b"!cloud/routes.py\n"
        content["cloud/routes.py"] = b"from .missing import handler\n"
        with self.assertRaisesRegex(ValueError, "Server import missing"):
            validate_server_sources(content)
        content["cloud/routes.py"] = b"x = 1\n"
        validate_server_sources(content)

    def test_missing_browser_assets_stop_preparation(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "dist") as temp:
            root = Path(temp)
            (root / "index.html").write_text('<script src="/missing.js"></script>', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Public asset missing"):
                validate_hosting(root, [{"path": "index.html"}])
            (root / "missing.js").write_bytes(b"/* synthetic */")
            validate_hosting(root, [{"path": "index.html"}, {"path": "missing.js"}])

    def test_source_snapshot_rejects_escapes_and_credential_patterns(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "dist") as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, "Unsafe source"):
                source_snapshot(root, {"../outside.py"})
            (root / "unsafe.js").write_text("sk-" + "A" * 40, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Possible credential"):
                source_snapshot(root, {"unsafe.js"})

    def test_existing_or_outside_output_is_never_overwritten(self):
        with self.assertRaisesRegex(ValueError, "Choose a new directory"):
            create_bundle(ROOT, ROOT / "cloud")
        base = ROOT / "dist/online-release"
        base.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as temp:
            marker = Path(temp) / "keep.txt"
            marker.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                create_bundle(ROOT, temp)
            self.assertEqual(marker.read_bytes(), b"keep")


class RealPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = ROOT / "dist/online-release"
        base.mkdir(parents=True, exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=base)
        cls.output = Path(cls.temp.name) / "bundle"
        # Metadata enumeration is covered with synthetic fixtures above. Build
        # the real allowlisted application once without re-scanning dependencies.
        def inventory(root, csv_path, server, web):
            csv_path.write_text("synthetic inventory\n", encoding="utf-8")
            return {"categories": {}, "metadata_errors": [], "files": 0, "bytes": 0}
        with patch("scripts.prepare_online_release.inventory_snapshot", side_effect=inventory):
            try:
                cls.result = create_bundle(ROOT, cls.output)
            except BaseException:
                cls.temp.cleanup()
                raise

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_zip_public_directory_and_rules_have_separate_destinations(self):
        config = json.loads((self.output / "firebase.production.json").read_text(encoding="utf-8"))
        app_site, game_site = config["hosting"]
        self.assertEqual(app_site["site"], "schoolclassscorecheck")
        self.assertEqual(app_site["public"], "firebase/hosting")
        self.assertEqual(game_site["public"], "firebase/games-hosting")
        self.assertNotIn("firestore", config)
        guide = (self.output / "UPLOAD-GUIDE.md").read_text(encoding="utf-8")
        self.assertIn("--only hosting:schoolclassscorecheck ", guide)
        self.assertNotIn("--only hosting --config", guide)
        with zipfile.ZipFile(self.output / "firebase-hosting.zip") as archive:
            names = set(archive.namelist())
            self.assertIn("firebase/hosting/index.html", names)
            self.assertIn("firebase/hosting/game_sdk.js", names)
            sdk = archive.read("firebase/hosting/game_sdk.js")
            self.assertIn(b"mini-score", sdk)
            self.assertNotIn(b"localhost", sdk)
            self.assertNotIn(b"/api/game/score", sdk)
            self.assertNotIn(b"STD-01", sdk)
            self.assertIn("firebase.production.json", names)
            self.assertIn("firebase/games-hosting/play/drawer-sort/index.html", names)
            self.assertIn("firebase/games-hosting/thinkgrow-game-exit.js", names)
            self.assertFalse(any(x.startswith("firebase/games-hosting/") and not x.startswith(
                ("firebase/games-hosting/play/", "firebase/games-hosting/thinkgrow-")) for x in names))
            self.assertNotIn("firebase/hosting/교사용_프로그램/vote/public/index.html", names)
            self.assertFalse(any(x.startswith(("operator/", "config/", "cloud/")) for x in names))
            self.assertFalse(any(x.endswith((".py", ".db", ".sqlite3")) for x in names))

    def test_backend_contains_refactored_api_modules_and_exact_manifest_bytes(self):
        manifest = json.loads((self.output / "operator/package-manifest.json").read_text(encoding="utf-8"))
        rows = {x["path"]: x for x in manifest["cloud_run"]}
        with tarfile.open(self.output / "cloud-run-source.tar.gz", "r:gz") as archive:
            self.assertIn("cloud/service_container.py", archive.getnames())
            self.assertIn("cloud/inquiry_routes.py", archive.getnames())
            self.assertIn("cloud/game_package.py", archive.getnames())
            self.assertIn("cloud/minigame_service.py", archive.getnames())
            self.assertEqual(set(archive.getnames()), set(rows))
            for member in archive.getmembers():
                self.assertTrue(member.isfile())
                self.assertFalse({"node_modules", "backups", "tmp", ".git"} & set(Path(member.name).parts))
                data = archive.extractfile(member).read()
                self.assertEqual(hashlib.sha256(data).hexdigest(), rows[member.name]["sha256"])
                self.assertEqual(data, (self.output / "cloud-run/source" / member.name).read_bytes())

    def test_report_does_not_claim_upload_or_full_operational_verification(self):
        report = json.loads((self.output / "operator/preparation-report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "prepared_locally")
        self.assertFalse(report["production_ready"])
        self.assertFalse(report["deployment_performed"])
        self.assertEqual(report["checks"]["container_build"], "not_run")
        self.assertEqual(report["checks"]["live_feature_parity"], "not_run")
        self.assertEqual(report["checks"]["archive_integrity"], "passed")
        self.assertIn("current working files", report["provenance"]["source"])


if __name__ == "__main__":
    unittest.main()
