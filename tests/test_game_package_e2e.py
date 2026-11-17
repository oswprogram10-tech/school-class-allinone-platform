"""GAME-T1: a package built in the games repository (thinkgrow-games) goes through the whole flow.

submit -> scan -> review and approve -> install -> open a room -> student ticket and content
-> play-session / sdk-progress / sdk-result -> teacher sdk-results -> revoke.

The zip comes from the environment variable THINKGROW_GAME_PACKAGE (a path to a file made by
`npm run package -- games/<folder>` in the games repository, any game). Without it the whole module is
skipped, so the app's CI never depends on the games repository. The emulator tests also need
the demo Auth+Firestore+Storage emulators.
Only synthetic data; the scan tools are fakes.
"""
import base64
import io
import json
import os
from pathlib import Path
import re
import sys
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cloud import game_scanning
from cloud.game_routes import game_content_headers
from cloud.game_service import GAME_PACKAGE_REVIEWER_ENV
from game_emulator_fixture import EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture

PACKAGE_ENV = "THINKGROW_GAME_PACKAGE"
PACKAGE_PATH = os.environ.get(PACKAGE_ENV, "").strip()
SKIP_REASON = f"set {PACKAGE_ENV} to a package zip from the games repository to run this"

# A result as a game would send it (the app does not check it against the game's own rules).
RESULT = {"score": 4, "max_score": 20, "correct": 3, "total": 10, "duration_ms": 95000}

FAKE_TOOLS = {
    "_scan_clamav": lambda directory: {"status": "clean", "version": "fake-clamav", "db_updated_at": None, "findings": []},
    "_scan_yara": lambda directory, names: {"status": "clean", "version": "fake-yara", "rules_sha256": "", "findings": []},
    "_scan_guarddog": lambda directory: {"status": "clean", "version": "fake-guarddog", "findings": []},
    "_scan_retire": lambda directory: {"status": "clean", "version": "fake-retire", "repo_updated_at": None, "findings": []},
}


def package_bytes():
    return Path(PACKAGE_PATH).read_bytes()


@unittest.skipUnless(PACKAGE_PATH, SKIP_REASON)
class PackageFileTests(unittest.TestCase):
    """No emulator needed: the zip is what the app's upload path expects."""

    def test_zip_has_the_sdk_on_top_and_an_sdk_manifest(self):
        with zipfile.ZipFile(io.BytesIO(package_bytes())) as archive:
            names = archive.namelist()
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        self.assertIn("thinkgrow-game-sdk.js", names)
        self.assertIn("index.html", names)
        self.assertEqual(manifest["sdk"], "1")
        self.assertEqual(manifest["permissions"], ["result", "progress"])
        self.assertEqual(manifest["entry"], "index.html")


@unittest.skipUnless(PACKAGE_PATH, SKIP_REASON)
@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class GamePackageEmulatorTests(GameEmulatorFixture, unittest.TestCase):
    """Real HTTP routes and real Firestore, one package through the whole life of a game."""

    def setUp(self):
        super().setUp()
        self.submissions = []
        self.addCleanup(self._cleanup_submissions)
        env = mock.patch.dict(os.environ, {"THINKGROW_GAME_SCAN_MODE": "enforce"})
        env.start()
        self.addCleanup(env.stop)
        for name, fake in FAKE_TOOLS.items():
            patch = mock.patch.object(game_scanning, name, fake)
            patch.start()
            self.addCleanup(patch.stop)

    # ------------------------------------------------------------------ helpers
    def _cleanup_submissions(self):
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        for submission_id in self.submissions:
            try:
                admin.db.collection("gameSubmissions").document(submission_id).delete()
            except Exception:
                pass
        try:
            bucket = self._bucket()
            for submission_id in self.submissions:
                for blob in list(bucket.list_blobs(prefix=f"game-submissions/{submission_id}/")):
                    blob.delete()
        except Exception:
            pass

    def set_reviewer(self, teacher):
        from cloud.identity import IdentityService
        profile = IdentityService(self.settings).db.collection("teachers").document(teacher["id"]).get()
        uid = (profile.to_dict() or {}).get("uid")
        env = mock.patch.dict(os.environ, {GAME_PACKAGE_REVIEWER_ENV: uid})
        env.start()
        self.addCleanup(env.stop)

    def grant_path(self, game_id, actor, class_id=None):
        payload = {"class_id": class_id} if class_id else {}
        status, grant, _ = self.call(f"/api/games/{game_id}/content-grant", "POST", payload, cookie=actor["cookie"])
        return status, grant

    # ------------------------------------------------------------------ the whole flow
    def test_package_goes_from_submission_to_revocation(self):
        owner = self.register_teacher("pkg-owner")
        reviewer = self.register_teacher("pkg-reviewer")
        self.set_reviewer(reviewer)
        room = self.create_class(owner)
        class_id = room["id"]
        student = self.create_student(owner, class_id, name="합성 학생 하나", number="01")
        other = self.create_student(owner, class_id, name="합성 학생 둘", number="02")
        raw = package_bytes()
        encoded = base64.b64encode(raw).decode("ascii")

        # 1. The teacher submits the zip.
        status, created, _ = self.call("/api/games/submissions", "POST",
                                       {"package_base64": encoded, "privacy_confirmed": True}, cookie=owner["cookie"])
        self.assertEqual(status, 200, created)
        submission_id = created["id"]
        self.submissions.append(submission_id)

        # 2. The (fake) upload scan passed.
        from cloud.identity import IdentityService
        db = IdentityService(self.settings).db
        stored = db.collection("gameSubmissions").document(submission_id).get().to_dict()
        self.assertEqual(stored["scan_report"]["upload"]["verdict"], "clean")
        self.assertEqual(stored["scan_report"]["upload"]["mode"], "enforce")

        # 3. A reviewer approves (the review scan runs the four fake tools).
        status, approved, _ = self.call(f"/api/games/submissions/{submission_id}/approve", "POST", {},
                                        cookie=reviewer["cookie"])
        self.assertEqual(status, 200, approved)
        stored = db.collection("gameSubmissions").document(submission_id).get().to_dict()
        self.assertEqual(stored["scan_report"]["review"]["verdict"], "clean")
        self.assertEqual(sorted(stored["scan_report"]["review"]["tools"]), ["clamav", "guarddog", "retire", "yara_x"])

        # The version document keeps the SDK fields of the manifest.
        versions = list(db.collection("gameVersions").where("submission_id", "==", submission_id).stream())
        self.assertEqual(len(versions), 1)
        version = versions[0].to_dict()
        self.assertEqual(version["sdk_major"], 1)
        self.assertEqual(version["sdk_permissions"], ["result", "progress"])
        self.assertEqual(version["entry_file"], "index.html")

        # 4. The teacher installs it and opens a room for the class.
        status, installed, _ = self.call(f"/api/games/submissions/{submission_id}/install", "POST",
                                         {"reviewed": True}, cookie=owner["cookie"])
        self.assertEqual(status, 200, installed)
        game_id = installed["module_id"]
        self.modules.append(game_id)
        self.rooms.append(f"{game_id}__{class_id}")
        self.scopes.append(f"{game_id}__{class_id}")
        status, started, _ = self.call(f"/api/games/{game_id}/start", "POST", {"class_id": class_id}, owner["cookie"])
        self.assertEqual(status, 200, started)
        for who in (student, other):
            status, joined, _ = self.call(f"/api/games/{game_id}/join", "POST",
                                          {"class_id": class_id, "room_code": started["room_code"]}, who["cookie"])
            self.assertEqual(status, 200, joined)

        # 5. The student's ticket gives the game files, under the strong CSP.
        status, grant = self.grant_path(game_id, student, class_id)
        self.assertEqual(status, 200, grant)
        marker = f"/api/games/{game_id}/content/g/"
        self.assertTrue(grant["path"].startswith(marker), grant)
        base = grant["path"].rsplit("/", 1)[0]
        status, html, headers = self.call(grant["path"])
        self.assertEqual(status, 200)
        csp = headers["Content-Security-Policy"]
        self.assertEqual(csp, dict(game_content_headers(self.settings.public_origin))["Content-Security-Policy"])
        self.assertIn("script-src 'self';", csp)
        self.assertIn("connect-src 'none'", csp)
        self.assertEqual(headers["Cache-Control"], "no-store")
        # Every file of the zip comes back unchanged, under the same headers. Nothing here depends
        # on how the game is built (Vite bundle or plain files).
        with zipfile.ZipFile(io.BytesIO(package_bytes())) as archive:
            files = {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}
        self.assertEqual(html, files["index.html"])
        self.assertIsNone(re.search(r"<script(?![^>]*\bsrc=)", html.decode("utf-8")), "no inline script in the served page")
        for name, data in sorted(files.items()):
            if name in ("index.html", "manifest.json"):
                continue
            status, body, file_headers = self.call(f"{base}/{name}")
            self.assertEqual(status, 200, name)
            self.assertEqual(body, data, name)
            self.assertEqual(file_headers["Content-Security-Policy"], csp, name)
        self.assertIn(b"submitResult", files["thinkgrow-game-sdk.js"])
        scripts = [data for name, data in files.items() if name.endswith(".js") and name != "thinkgrow-game-sdk.js"]
        self.assertTrue(any(b"thinkgrow-game-sdk.js" in data for data in scripts), "the game loads the packaged SDK")

        # 6. play-session -> sdk-progress -> sdk-result, then the teacher sees it.
        status, info, _ = self.call(f"/api/games/{game_id}/play-session?class_id={class_id}", cookie=student["cookie"])
        self.assertEqual(status, 200, info)
        self.assertEqual((info["sdk_major"], info["permissions"]), (1, ["result", "progress"]))
        run_id = info["run_id"]
        status, saved, _ = self.call(f"/api/games/{game_id}/sdk-progress", "POST",
                                     {"class_id": class_id, "run_id": run_id, "value": 0.3, "stage": "SCI_1_1"}, student["cookie"])
        self.assertEqual((status, saved["saved"]), (200, True), saved)
        status, saved, _ = self.call(f"/api/games/{game_id}/sdk-result", "POST",
                                     {"class_id": class_id, "run_id": run_id, **RESULT}, student["cookie"])
        self.assertEqual((status, saved["saved"]), (200, True), saved)
        status, again, _ = self.call(f"/api/games/{game_id}/sdk-result", "POST",
                                     {"class_id": class_id, "run_id": run_id, **RESULT}, student["cookie"])
        self.assertEqual((status, again.get("code")), (409, "ALREADY_SUBMITTED"))
        status, rows, _ = self.call(f"/api/games/{game_id}/sdk-results?class_id={class_id}", cookie=owner["cookie"])
        self.assertEqual(status, 200, rows)
        by_name = {row["name"]: row for row in rows["results"]}
        first = by_name["합성 학생 하나"]
        self.assertEqual((first["status"], first["score"]), ("finished", RESULT["score"]))
        self.assertEqual(by_name["합성 학생 둘"]["status"], "playing")

        # 7. The reviewer revokes the version: the old ticket stops, nothing new starts.
        status, revoked, _ = self.call(f"/api/games/submissions/{submission_id}/revoke", "POST",
                                       {"reason": "합성 회수 시험"}, cookie=reviewer["cookie"])
        self.assertEqual(status, 200, revoked)
        self.assertEqual(revoked["status"], "revoked")
        status, blocked, _ = self.call(grant["path"])
        self.assertEqual((status, blocked.get("code")), (403, "GAME_REVOKED"), "the old ticket must stop working")
        status, blocked, _ = self.call(f"{base}/thinkgrow-game-sdk.js")
        self.assertEqual((status, blocked.get("code")), (403, "GAME_REVOKED"))
        status, new_grant = self.grant_path(game_id, other, class_id)
        self.assertEqual((status, new_grant.get("code")), (403, "GAME_REVOKED"))
        status, session, _ = self.call(f"/api/games/{game_id}/play-session?class_id={class_id}", cookie=other["cookie"])
        self.assertEqual((status, session.get("code")), (403, "GAME_REVOKED"))
        status, restart, _ = self.call(f"/api/games/{game_id}/start", "POST", {"class_id": class_id}, owner["cookie"])
        self.assertEqual((status, restart.get("code")), (403, "GAME_REVOKED"))


if __name__ == "__main__":
    unittest.main()
