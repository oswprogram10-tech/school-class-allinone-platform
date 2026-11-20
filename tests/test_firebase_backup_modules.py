"""Owner-scoped module metadata; no legacy ownership inference or global copy."""
import copy
import json
import io
import unittest
from unittest import mock
import zipfile

import test_firebase_backup as F
from cloud import backup_scope as S
from cloud import backup_manifest as M
from cloud.identity import IdentityError


class ServerGameSessionScopeTests(unittest.TestCase):
    def test_session_documents_carry_display_names_and_are_classified_as_student_work(self):
        rule = S.rule_for("serverGameSessions")
        self.assertEqual((rule.privacy, rule.links[0][1], rule.runtime), ("student_work", "class_id", True))
        self.assertNotIn("serverGameSessions", __import__("cloud.backup_service", fromlist=["x"]).RESTORE_COLLECTIONS)


class ModuleBackupScopeTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        self.service.save_policy(self.actor, dict(F.FULL_POLICY))
        self.modules = {
            "owned": {"id": "owned", "owner_id": "t1", "version": "2.0.0", "status": "installed"},
            "foreign": {"id": "foreign", "owner_id": "t2", "private_note": "FOREIGN-MODULE-CONTENT"},
            "legacy": {"id": "legacy", "installed_by": "t1", "author": "t1", "private_note": "LEGACY-MODULE-CONTENT"},
            "legacy-null": {"owner_id": None, "installed_by": "t1"},
            "legacy-empty": {"owner_id": "", "author": "t1"},
            "builtin-row": {"is_builtin": True},
        }
        self.archives = {
            "owned__1.0.0": {"id": "owned", "owner_id": "t1", "version": "1.0.0"},
            "foreign__1.0.0": {"id": "foreign", "owner_id": "t2", "private_note": "FOREIGN-ARCHIVE-CONTENT"},
            "legacy__1.0.0": {"id": "legacy", "installed_by": "t1", "private_note": "LEGACY-ARCHIVE-CONTENT"},
        }
        self.packages = {}
        for collection, ident, row in (("gameModules", "owned", self.modules["owned"]),
                                       ("gameModuleBackups", "owned__1.0.0", self.archives["owned__1.0.0"])):
            self.seed_package(collection, ident, row)
        for collection, rows in (("gameModules", self.modules), ("gameModuleBackups", self.archives)):
            for ident, row in rows.items():
                self.db.collection(collection).document(ident).set(row)

    def seed_package(self, collection, ident, row, extra_files=None, manifest_id=None,
                     storage_layout="versioned"):
        manifest_id = manifest_id or row["id"]
        files = {"manifest.json": json.dumps({"id": manifest_id, "version": row["version"],
                                              "runtime": {"type": "static", "entry_file": "index.html"}}).encode(),
                 "index.html": ("<script src='assets/game.js'></script>" + row["version"]).encode(),
                 "assets/game.js": b"window.userGame = {score: 7};"}
        files.update(extra_files or {})
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, raw in files.items():
                archive.writestr(name, raw)
        raw = buffer.getvalue()
        row.update({"package_hash": M.sha256_hex(raw), "storage_layout": storage_layout,
                    "entry_file": "index.html"})
        if storage_layout == "submission-archive-v1":
            prefix = f"game-submissions/{ident}/{row['package_hash']}/"
            row.update({"storage_prefix": prefix, "archive_object": prefix + "package.zip"})
            self.media.put(prefix + "package.zip", raw)
        else:
            from cloud.game_service import _module_storage_prefix
            prefix = _module_storage_prefix(row.get("install_id") or row["id"], row)
            self.media.put(prefix + "__package.zip", raw)
            for name, content in files.items():
                self.media.put(prefix + name, content)
        self.packages[(collection, ident)] = {"prefix": prefix, "zip": raw, "files": files}

    def complete(self):
        result = self.service.create_backup(self.actor, {"idempotency_key": "module-owner", "deadline_seconds": 55})
        self.assertEqual(result["status"], "complete", result)
        run = self.db.collection("backupRuns").document(result["run_id"]).get().to_dict()
        return result["run_id"], self.service._load_manifest(run)

    def records(self, manifest):
        rows = {}
        for entry in manifest["fragments"]:
            fragment = json.loads(self.backup.store[entry["object"]][0])
            rows.setdefault(entry["collection"], {}).update({row["id"]: row["data"] for row in fragment["records"]})
        return rows

    def test_both_collections_are_owned_not_globally_excluded(self):
        excluded = {rule.collection for rule in S.excluded_rules()}
        for collection in ("gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"):
            self.assertEqual(S.rule_for(collection).links, ((S.WHERE_TEACHER, "owner_id"),))
            self.assertNotIn(collection, excluded)
        self.assertTrue(S.validate_coverage())

    def test_server_runtime_metadata_and_quarantined_source_restore_disabled(self):
        raw = b"synthetic quarantined server source; never executed\n" * 120000  # Above the ordinary 5MiB media cap.
        checksum = M.sha256_hex(raw)
        source_id = "synthetic-server-release"
        path = f"server-game-quarantine/{source_id}/{checksum}/package.zip"
        self.media.put(path, raw)
        blob = self.media.blob(path); blob.reload()
        source = {"id": source_id, "owner_id": "t1", "runtime_type": "server", "status": "deployed",
                  "package_hash": checksum, "package_bytes": len(raw), "storage_path": path,
                  "archive_generation": str(blob.generation), "approval": {"synthetic": True}, "deployment": {"synthetic": True}}
        self.db.collection("serverGameSubmissions").document(source_id).set(source)
        module = {"id": "server-install-synthetic", "owner_id": "t1", "runtime_type": "server",
                  "status": "installed", "version": "1.0.0", "submission_id": source_id,
                  "image_digest": "synthetic-external-image"}
        self.db.collection("gameModules").document(module["id"]).set(module)
        run_id, manifest = self.complete()
        archive = next(item for item in manifest["media"] if item["collection"] == "serverGameSubmissions")
        self.assertEqual(self.backup.store[archive["object"]][0], raw)
        self.assertIn(module["id"], manifest["scope"]["external_module_documents"]["gameModules"])
        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "server_game", "cleanup": False})
        self.assertTrue(report["verified"], report)
        restored = self.db.data[f"reh_server_game__serverGameSubmissions/{source_id}"]
        self.assertEqual(restored["status"], "quarantined_restored")
        self.assertIsNone(restored["approval"])
        self.assertEqual(self.media.blob(restored["storage_path"]).download_as_bytes(), raw)
        self.assertEqual(self.db.data[f"reh_server_game__gameModules/{module['id']}"]["status"], "requires_operator_deployment")
        self.assertEqual(self.db.data[f"serverGameSubmissions/{source_id}"], source)
        self.assertEqual(self.db.data[f"gameModules/{module['id']}"], module)

    def test_product_pointer_installs_back_up_as_documents_only(self):
        from cloud import game_service as gs
        pointer = {"id": "install-pointer", "owner_id": "t1", "version": "1.0.0", "status": "installed",
                   "runtime_type": "static", "storage_layout": "product-pointer-v1",
                   "package_hash": "a" * 64, "entry_file": "index.html",
                   "product_ref": {"product_id": "prd-x", "follow": "latest", "pinned_version": None}}
        self.db.collection("gameModules").document(pointer["id"]).set(pointer)
        run_id, manifest = self.complete()  # the legacy versioned install is still packaged
        self.assertEqual(manifest["scope"]["external_module_documents"]["gameModules"], [pointer["id"]])
        packaged = {item["id"] for item in manifest["media"] if item["collection"] == "gameModules"}
        self.assertEqual(packaged, {"owned"})
        self.assertIn(pointer["id"], self.records(manifest)["gameModules"])
        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "pointer",
                                                           "cleanup": False})
        self.assertTrue(report["verified"], report)
        restored = self.db.data[f"reh_pointer__gameModules/{pointer['id']}"]
        self.assertEqual(restored["storage_layout"], "product-pointer-v1")
        self.assertEqual(restored["status"], "installed")
        self.assertNotIn("backup_package_object", restored)
        self.assertEqual(restored["product_ref"], pointer["product_ref"])
        self.assertEqual(self.db.data[f"gameModules/{pointer['id']}"], pointer)
        # Whether it still runs is decided at run time from the version records.
        version = {"id": "prd-x__1.0.0", "product_id": "prd-x", "status": "revoked", "artifact_prefix": "p/"}
        self.db.collection("gameProducts").document("prd-x").set({"latest_version_id": "prd-x__1.0.0"})
        self.db.collection("gameVersions").document("prd-x__1.0.0").set(version)
        with self.assertRaises(IdentityError) as error:
            gs._resolve_pointer(self.db, restored)
        self.assertEqual(error.exception.code, "GAME_REVOKED")
        self.db.collection("gameVersions").document("prd-x__1.0.0").set({**version, "status": "approved"})
        gs._clear_pointer_cache()
        self.assertEqual(gs._resolve_pointer(self.db, restored)["status"], "approved")

    def test_game_share_reports_are_owned_and_daily_counters_are_operational_only(self):
        excluded = {rule.collection for rule in S.excluded_rules()}
        self.assertEqual(S.rule_for("gameShareReports").links, ((S.WHERE_TEACHER, "owner_id"),))
        self.assertEqual(S.rule_for("gameUsageDaily").links, ())
        self.assertIn("gameUsageDaily", excluded)
        self.assertTrue(S.validate_coverage())

    def test_backup_contains_only_explicitly_owned_module_and_archive(self):
        _, manifest = self.complete()
        rows = self.records(manifest)
        self.assertEqual(rows["gameModules"], {"owned": self.modules["owned"]})
        self.assertEqual(rows["gameModuleBackups"], {"owned__1.0.0": self.archives["owned__1.0.0"]})
        copied = json.dumps(rows)
        for secret in ("FOREIGN-MODULE-CONTENT", "FOREIGN-ARCHIVE-CONTENT", "LEGACY-MODULE-CONTENT", "LEGACY-ARCHIVE-CONTENT"):
            self.assertNotIn(secret, copied)

    def test_legacy_exclusion_reports_operator_review_without_enumerating_or_deleting(self):
        before = copy.deepcopy(self.db.data)
        run_id, manifest = self.complete()
        report = self.service.restore_preview(self.actor, {"run_id": run_id})
        for collection in ("gameModules", "gameModuleBackups"):
            exclusions = [item for item in report["excluded"] if item["collection"] == collection]
            self.assertEqual(len(exclusions), 1)
            self.assertEqual(exclusions[0]["status"], "operator_review")
            self.assertEqual(exclusions[0]["action"], "preserve_source")
            self.assertFalse(exclusions[0]["enumerated"])
            self.assertIn("owner_id", exclusions[0]["predicate"])
        for path, row in before.items():
            self.assertEqual(self.db.data[path], row)
        self.assertTrue(self.service._boundary_ok(manifest, self.records(manifest)))

    def test_rehearsal_restores_owned_metadata_and_preserves_all_sources(self):
        before = copy.deepcopy(self.db.data)
        run_id, _ = self.complete()
        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "owned_modules",
                                                           "cleanup": False})
        self.assertTrue(report["verified"], report)
        for collection, ident, row in (("gameModules", "owned", self.modules["owned"]),
                                       ("gameModuleBackups", "owned__1.0.0", self.archives["owned__1.0.0"])):
            restored = self.db.data[f"reh_owned_modules__{collection}/{ident}"]
            for key, value in row.items():
                if key != "id":
                    self.assertEqual(restored[key], value)
            self.assertEqual(restored["id"], "reh_owned_modules__owned")
            self.assertEqual(restored["backup_original_module_id"], row["id"])
            from cloud.game_service import _module_storage_prefix
            prefix = _module_storage_prefix(restored["id"], restored)
            self.assertEqual(restored["backup_package_object"], prefix + "__package.zip")
            package = self.packages[(collection, ident)]
            self.assertEqual(self.media.blob(prefix + "__package.zip").download_as_bytes(), package["zip"])
            for path, raw in package["files"].items():
                self.assertEqual(self.media.blob(prefix + path).download_as_bytes(), raw)
            self.assertFalse(any("foreign" in path or "legacy" in path for path in self.db.data
                                 if path.startswith(f"reh_owned_modules__{collection}/")))
        for path, row in before.items():
            self.assertEqual(self.db.data[path], row)

    def test_boundary_rejects_foreign_or_unowned_module_injection(self):
        _, manifest = self.complete()
        rows = self.records(manifest)
        for collection, ident, row in (("gameModules", "foreign", self.modules["foreign"]),
                                       ("gameModules", "legacy", self.modules["legacy"]),
                                       ("gameModuleBackups", "foreign__1.0.0", self.archives["foreign__1.0.0"])):
            with self.subTest(collection=collection, ident=ident):
                injected = copy.deepcopy(rows)
                injected[collection][ident] = row
                self.assertFalse(self.service._boundary_ok(manifest, injected))

    def test_shared_game_snapshot_is_owner_scoped_and_restored(self):
        from cloud.game_service import _shared_game_storage_prefix
        share_id = "a" * 32
        foreign_share_id = "b" * 32
        files = {"manifest.json": json.dumps({
            "id": "shared-source", "version": "1.0.0",
            "runtime": {"type": "static", "entry_file": "index.html"},
        }).encode(), "index.html": b"<h1>shared</h1>"}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, raw in files.items():
                archive.writestr(name, raw)
        raw = buffer.getvalue()
        package_hash = M.sha256_hex(raw)
        prefix = _shared_game_storage_prefix(share_id, package_hash)
        foreign_prefix = _shared_game_storage_prefix(foreign_share_id, package_hash)
        owned = {
            "id": share_id, "owner_id": "t1", "source_module_id": "shared-source",
            "version": "1.0.0", "package_hash": package_hash, "entry_file": "index.html",
            "storage_layout": "share-archive-v1", "storage_prefix": prefix,
            "archive_object": prefix + "package.zip", "status": "published",
        }
        foreign = {**owned, "id": foreign_share_id, "owner_id": "t2",
                   "storage_prefix": foreign_prefix,
                   "archive_object": foreign_prefix + "package.zip"}
        self.media.put(prefix + "package.zip", raw)
        self.media.put(foreign_prefix + "package.zip", raw)
        self.db.collection("gameShares").document(share_id).set(owned)
        self.db.collection("gameShares").document(foreign_share_id).set(foreign)

        run_id, manifest = self.complete()
        rows = self.records(manifest)
        self.assertEqual(rows["gameShares"], {share_id: owned})
        entry = next(item for item in manifest["media"] if item["collection"] == "gameShares")
        self.assertEqual(entry["id"], share_id)
        self.assertEqual(entry["module_package"]["share_id"], share_id)
        self.assertEqual(self.backup.store[entry["object"]][0], raw)
        self.assertEqual(entry["sha256"], package_hash)

        report = self.service.rehearse_restore(self.actor, {
            "run_id": run_id, "target_namespace": "shared_games", "cleanup": False,
        })
        self.assertTrue(report["verified"], report)
        restored = self.db.data[f"reh_shared_games__gameShares/{share_id}"]
        self.assertEqual(restored["backup_original_share_id"], share_id)
        self.assertEqual(restored["id"], f"reh_shared_games__{share_id}")
        self.assertEqual(self.media.blob(restored["backup_package_object"]).download_as_bytes(), raw)
        self.assertNotIn(f"reh_shared_games__gameShares/{foreign_share_id}", self.db.data)

    def test_modern_install_ids_and_shared_copies_back_up_with_source_identity(self):
        source_module_id = "source-game"
        install_id = "install-" + "c" * 32
        shared_id = "share-" + "d" * 32
        legacy_shared_id = "share-" + "a" * 32
        submission_id = "sub-" + "7" * 32
        foreign_submission_id = "sub-" + "8" * 32
        backup_id = f"{install_id}__0.9.0"
        general = {
            "id": install_id, "install_id": install_id, "source_module_id": source_module_id,
            "owner_id": "t1", "version": "1.0.0", "status": "installed",
        }
        shared = {
            "id": shared_id, "install_id": shared_id, "source_module_id": source_module_id,
            "owner_id": "t1", "version": "1.0.0", "status": "installed",
            "shared_from": {"share_id": "e" * 32, "source_module_id": source_module_id,
                            "source_version": "1.0.0", "package_hash": "f" * 64},
        }
        previous = {
            "id": install_id, "install_id": install_id, "source_module_id": source_module_id,
            "owner_id": "t1", "version": "0.9.0", "status": "installed",
        }
        legacy_shared = {
            "id": legacy_shared_id, "owner_id": "t1", "version": "1.0.0", "status": "installed",
            "shared_from": {"share_id": "b" * 32, "source_module_id": source_module_id,
                            "source_version": "1.0.0", "package_hash": "f" * 64},
        }
        submission = {
            "id": submission_id, "owner_id": "t1", "source_module_id": source_module_id,
            "version": "1.0.0", "status": "pending_review",
        }
        self.seed_package("gameModules", install_id, general, manifest_id=source_module_id)
        self.seed_package("gameModules", shared_id, shared, manifest_id=source_module_id)
        self.seed_package("gameModules", legacy_shared_id, legacy_shared, manifest_id=source_module_id)
        self.seed_package("gameModuleBackups", backup_id, previous, manifest_id=source_module_id)
        self.seed_package("gameSubmissions", submission_id, submission, manifest_id=source_module_id,
                          storage_layout="submission-archive-v1")
        for collection, ident, row in (("gameModules", install_id, general),
                                       ("gameModules", shared_id, shared),
                                       ("gameModules", legacy_shared_id, legacy_shared),
                                       ("gameModuleBackups", backup_id, previous),
                                       ("gameSubmissions", submission_id, submission)):
            self.db.collection(collection).document(ident).set(row)
        self.db.collection("gameModules").document("install-" + "9" * 32).set({
            "id": "install-" + "9" * 32, "install_id": "install-" + "9" * 32,
            "source_module_id": source_module_id, "owner_id": "t2", "version": "1.0.0",
            "status": "installed", "storage_layout": "versioned",
            "package_hash": "9" * 64, "entry_file": "index.html",
        })
        self.db.collection("gameSubmissions").document(foreign_submission_id).set({
            "id": foreign_submission_id, "owner_id": "t2", "source_module_id": source_module_id,
            "version": "1.0.0", "status": "pending_review",
            "storage_layout": "submission-archive-v1",
            "storage_prefix": f"game-submissions/{foreign_submission_id}/{'8' * 64}/",
            "archive_object": f"game-submissions/{foreign_submission_id}/{'8' * 64}/package.zip",
            "package_hash": "8" * 64, "entry_file": "index.html",
        })

        run_id, manifest = self.complete()
        rows = self.records(manifest)
        self.assertIn(install_id, rows["gameModules"])
        self.assertIn(shared_id, rows["gameModules"])
        self.assertIn(legacy_shared_id, rows["gameModules"])
        self.assertIn(backup_id, rows["gameModuleBackups"])
        self.assertIn(submission_id, rows["gameSubmissions"])
        self.assertNotIn(foreign_submission_id, rows["gameSubmissions"])
        self.assertNotIn("install-" + "9" * 32, rows["gameModules"])
        by_id = {entry["id"]: entry for entry in manifest["media"]
                 if entry["collection"] in {"gameModules", "gameModuleBackups", "gameSubmissions"}}
        for ident, expected_install, expected_source in (
                (install_id, install_id, source_module_id),
                (shared_id, shared_id, source_module_id),
                (legacy_shared_id, legacy_shared_id, source_module_id),
                (backup_id, install_id, source_module_id)):
            self.assertEqual(by_id[ident]["module_package"]["install_id"], expected_install)
            self.assertEqual(by_id[ident]["module_package"]["module_id"], expected_source)
        self.assertEqual(by_id[submission_id]["module_package"]["submission_id"], submission_id)
        self.assertEqual(by_id[submission_id]["module_package"]["module_id"], source_module_id)

        report = self.service.rehearse_restore(self.actor, {
            "run_id": run_id, "target_namespace": "modern_modules", "cleanup": False,
        })
        self.assertTrue(report["verified"], report)
        for ident, expected_install, expected_source in (
                (install_id, install_id, source_module_id),
                (shared_id, shared_id, source_module_id),
                (legacy_shared_id, legacy_shared_id, source_module_id)):
            restored = self.db.data[f"reh_modern_modules__gameModules/{ident}"]
            self.assertEqual(restored["backup_original_install_id"], expected_install)
            self.assertEqual(restored["backup_original_module_id"], expected_source)
            self.assertEqual(self.media.blob(restored["backup_package_object"]).download_as_bytes(),
                             self.packages[("gameModules", ident)]["zip"])
        restored_backup = self.db.data[f"reh_modern_modules__gameModuleBackups/{backup_id}"]
        self.assertEqual(restored_backup["backup_original_install_id"], install_id)
        self.assertEqual(restored_backup["backup_original_module_id"], source_module_id)
        restored_submission = self.db.data[f"reh_modern_modules__gameSubmissions/{submission_id}"]
        self.assertEqual(restored_submission["backup_original_submission_id"], submission_id)
        self.assertEqual(restored_submission["backup_original_module_id"], source_module_id)
        self.assertEqual(self.media.blob(
            restored_submission["backup_package_object"]).download_as_bytes(),
            self.packages[("gameSubmissions", submission_id)]["zip"])

    def test_legacy_manifest_without_install_id_remains_verifiable(self):
        _, manifest = self.complete()
        records = self.records(manifest)
        legacy_entry = next(entry for entry in manifest["media"]
                            if entry["collection"] == "gameModules" and entry["id"] == "owned")
        legacy_entry["module_package"].pop("install_id", None)
        self.assertTrue(M.validate_manifest(manifest))
        self.assertTrue(self.service._boundary_ok(manifest, records))

    def test_builtin_catalog_is_code_dependency_and_packages_are_included(self):
        run_id, manifest = self.complete()
        report = self.service.restore_preview(self.actor, {"run_id": run_id})
        builtin = next(item for item in report["shared_dependencies"] if item["source"] == "cloud.game_service.BUILTIN_GAMES")
        self.assertEqual(builtin["kind"], "trusted_application_catalog")
        self.assertFalse(builtin["firestore_collection"])
        self.assertFalse(any(item["source"] == "game-modules/" for item in report["external_dependencies"]))
        for collection in ("gameModules", "gameModuleBackups"):
            entry = next(item for item in manifest["media"] if item["collection"] == collection)
            package = self.packages[(collection, entry["id"])]
            self.assertEqual(self.backup.store[entry["object"]][0], package["zip"])
            self.assertEqual(entry["sha256"], M.sha256_hex(package["zip"]))
            self.assertEqual(entry["module_package"]["files"], len(package["files"]))
        self.assertNotIn("builtin-row", self.records(manifest)["gameModules"])

    def assert_package_failure(self, code="BACKUP_MODULE_PACKAGE_UNAVAILABLE"):
        with self.assertRaises(IdentityError) as raised:
            self.service.create_backup(self.actor, {"idempotency_key": "module-failure", "deadline_seconds": 55})
        self.assertEqual(raised.exception.code, code)
        run = self.db.collection("backupRuns").document(self.service._run_id_for("t1", "module-failure")).get().to_dict()
        self.assertEqual(run["status"], "failed")
        self.assertIsNone(run["manifest_object"])

    def test_missing_package_zip_fails_closed(self):
        prefix = self.packages[("gameModules", "owned")]["prefix"]
        self.media.store.pop(prefix + "__package.zip")
        self.assert_package_failure()

    def test_wrong_zip_hash_fails_closed(self):
        prefix = self.packages[("gameModules", "owned")]["prefix"]
        self.media.put(prefix + "__package.zip", b"not the installed ZIP")
        self.assert_package_failure()

    def test_missing_runtime_file_fails_closed(self):
        prefix = self.packages[("gameModules", "owned")]["prefix"]
        self.media.store.pop(prefix + "assets/game.js")
        self.assert_package_failure()

    def test_extra_untracked_runtime_file_fails_closed(self):
        prefix = self.packages[("gameModules", "owned")]["prefix"]
        self.media.put(prefix + "unknown.js", b"not in package")
        self.assert_package_failure()

    def test_runtime_file_mutation_fails_even_when_zip_is_intact(self):
        prefix = self.packages[("gameModules", "owned")]["prefix"]
        size = len(self.media.store[prefix + "assets/game.js"][0])
        self.media.put(prefix + "assets/game.js", b"X" * size)
        self.assert_package_failure()

    def test_storage_generation_race_cannot_copy_wrong_runtime_bytes(self):
        prefix = self.packages[("gameModules", "owned")]["prefix"]
        original = F.FakeBlob.download_as_bytes

        def mutate(blob, **kwargs):
            if blob.bucket is self.media and blob.name == prefix + "index.html":
                self.assertIsNotNone(kwargs.get("if_generation_match"))
                self.media.put(blob.name, b"replaced after reload")
            return original(blob, **kwargs)

        with mock.patch.object(F.FakeBlob, "download_as_bytes", mutate):
            self.assert_package_failure()

    def test_unsafe_archive_path_fails_before_any_rehearsal_write(self):
        row = self.modules["owned"]
        self.seed_package("gameModules", "owned", row, {"../outside.js": b"escape"})
        self.db.collection("gameModules").document("owned").set(row)
        self.assert_package_failure()
        self.assertFalse(any(path.startswith("reh_") for path in self.db.data))

    def test_owned_legacy_mutable_layout_requires_operator_review(self):
        self.db.collection("gameModules").document("owned").update({"storage_layout": "legacy"})
        self.assert_package_failure("BACKUP_MODULE_PACKAGE_OPERATOR_REVIEW")
        self.assertIn("gameModules/legacy", self.db.data)

    def test_rehearsal_cleanup_removes_only_new_module_files(self):
        source_before = copy.deepcopy(self.media.store)
        run_id, _ = self.complete()
        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "module_clean"})
        self.assertTrue(report["verified"], report)
        self.assertTrue(report["cleanup"]["verified"], report)
        self.assertEqual(self.media.store, source_before)
        self.assertEqual(len(report["module_files"]), 6)

    def test_rehearsal_collision_preserves_existing_isolated_file(self):
        run_id, _ = self.complete()
        row = self.modules["owned"]
        prefix = f"game-modules/reh_module_taken__owned/versions/{row['version']}/{row['package_hash']}/"
        self.media.put(prefix + "index.html", b"foreign preexisting file")
        with self.assertRaises(IdentityError) as raised:
            self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "module_taken"})
        self.assertEqual(raised.exception.code, "REHEARSAL_TARGET_IN_USE")
        self.assertEqual(self.media.blob(prefix + "index.html").download_as_bytes(), b"foreign preexisting file")
        self.assertIn("backupRehearsals/module_taken", self.db.data)

    def test_package_verification_yields_and_resumes_file_cursor(self):
        original = self.service._read_module_package
        first = [True]

        def yield_after_one_file(bucket, source, **kwargs):
            if first[0]:
                first[0] = False
                kwargs.update(start=0, deadline=1)
                with mock.patch("cloud.backup_service.time.monotonic", side_effect=[0, 2]):
                    return original(bucket, source, **kwargs)
            return original(bucket, source, **kwargs)

        self.service._read_module_package = yield_after_one_file
        result = self.service.create_backup(self.actor, {"idempotency_key": "package-resume", "deadline_seconds": 55})
        self.assertEqual(result["status"], "running", result)
        ref = self.db.collection("backupRuns").document(result["run_id"])
        progress = ref.get().to_dict()["module_verification"]
        self.assertEqual(progress["file"], 1)
        resumed = self.service.create_backup(self.actor, {"run_id": result["run_id"], "deadline_seconds": 55})
        self.assertEqual(resumed["status"], "complete", resumed)
        self.assertIsNone(ref.get().to_dict()["module_verification"])

    def test_package_manifest_without_archive_cannot_claim_complete(self):
        _, manifest = self.complete()
        manifest["media"] = [entry for entry in manifest["media"] if entry["collection"] != "gameModules"]
        with self.assertRaises(M.ManifestError):
            M.validate_manifest(manifest)

    def test_package_binding_cannot_reference_other_module_prefix(self):
        _, manifest = self.complete()
        rows = self.records(manifest)
        entry = next(entry for entry in manifest["media"] if entry["collection"] == "gameModules")
        entry["source_object"] = "game-modules/foreign/versions/2.0.0/" + entry["sha256"] + "/__package.zip"
        self.assertFalse(self.service._boundary_ok(manifest, rows))


if __name__ == "__main__":
    unittest.main()
