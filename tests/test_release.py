"""Release identity and package privacy tests. Never publishes or touches real data."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from scripts.build_release import VENDORED_APPS, build, eligible, git, validate_release_identity, vendored
from scripts.publish_release import release_metadata
from test_classroom_server import request
from 서버.app_version import RELEASE, VERSION

ROOT=Path(__file__).resolve().parents[1]

def fake_node_modules(directory, mismatch=None):
    """Stand-in node_modules for each shipped app, matching its committed lock (no npm, no network)."""
    folders={}
    for app in VENDORED_APPS:
        lock=json.loads(git(ROOT,"show","HEAD:"+app+"/package-lock.json"))
        wanted={k:v for k,v in lock["packages"].items() if k and not v.get("dev")}
        modules=Path(directory)/"modules"/app.replace("/","_")/"node_modules"
        for key,meta in wanted.items():
            (modules/key[len("node_modules/"):]).mkdir(parents=True,exist_ok=True)
            (modules/key[len("node_modules/"):]/"package.json").write_text(json.dumps({"version":meta["version"]}),encoding="utf-8")
        (modules/".bin").mkdir(exist_ok=True); (modules/".bin"/"tool").write_text("x",encoding="utf-8")
        installed={k:{"version":("0.0.0" if k==mismatch else v["version"])} for k,v in wanted.items()}
        (modules/".package-lock.json").write_text(json.dumps({"packages":installed}),encoding="utf-8")
        folders[app]=modules
    return folders

class ReleaseTests(unittest.TestCase):
    def test_application_version_identity_is_public_and_not_database_schema(self):
        self.assertEqual(VERSION,"4.1")
        self.assertEqual(RELEASE,{"name":"생각쑥쑥","version":"4.1","tag":"v4.1","releaseName":"정식 버전 2.1"})
        response=request("/api/version",method="GET")
        self.assertEqual(response.status,200)
        self.assertEqual(json.loads(response.wfile.getvalue()),{"name":"생각쑥쑥","version":"4.1","tag":"v4.1","releaseName":"정식 버전 2.1"})
        self.assertEqual(json.loads(request("/api/status",method="GET").wfile.getvalue())["version"],"4.1")

    def test_release_label_is_independent_and_bound_to_official_version(self):
        self.assertEqual(validate_release_identity(RELEASE), RELEASE)
        self.assertEqual(validate_release_identity({"name":"생각쑥쑥","version":"3.0","tag":"v3.0"})["version"], "3.0")
        for invalid in (
            {"name":"생각쑥쑥","version":"4.1","tag":"v4.1"},
            {"name":"생각쑥쑥","version":"4.1","tag":"v4.1","releaseName":"정식 버전 2.0"},
            {"name":"생각쑥쑥","version":"4.0","tag":"v4.0","releaseName":"4.0"},
            {"name":"생각쑥쑥","version":"3.0","tag":"v3.0","releaseName":"Stable 1.0"},
        ):
            with self.subTest(identity=invalid), self.assertRaises(ValueError):
                validate_release_identity(invalid)

    def test_stable_release_metadata_uses_official_tag_and_display_name(self):
        manifest={**RELEASE,"commit":"abc123"}
        result=release_metadata(manifest,"abc123")
        self.assertEqual(result["tag"],"v4.1")
        self.assertEqual(result["title"],"생각쑥쑥 4.1 — 정식 버전 2.1")
        self.assertEqual(result["notes"],"docs/releases/RELEASE_NOTES_4.1.md")
        self.assertEqual(result["package"],"think-grow-4.1.zip")
        self.assertEqual(result["assets"],{"think-grow-4.1.zip","SHA256SUMS.txt","release-manifest.json"})
        with self.assertRaises(ValueError):
            release_metadata({**manifest,"commit":"other"},"abc123")

    def test_release_filter_excludes_private_runtime_but_keeps_public_game_data(self):
        for path in ["서버/data/real.sqlite3","서버/.essay-secrets/master.key","교사용_프로그램/pico/node_modules/ws/index.js",
                     "tests/fixture.json","서버/config.pem","서버/backup.db","서버/record.db-wal","서버/.env","../START.bat",".git/config",
                     "서버/__pycache__/essay_service.cpython-312.pyc","서버/cache.pyc","서버/server.log","docs/private.key"]:
            self.assertFalse(eligible(path)) if not path.startswith("../") else self.assertRaises(ValueError,eligible,path)
        self.assertTrue(eligible("교사용_프로그램/alley8/data/default_quizzes.json"))
        self.assertTrue(eligible("서버/classroom.env.example"))
        self.assertFalse(eligible("RELEASE_NOTES_4.0.md"))
        self.assertTrue(eligible("docs/releases/RELEASE_NOTES_3.1.md"))
        self.assertTrue(eligible("docs/3.0/installation.md"))
        # Only user guides, release notes and README-linked docs ship; developer records stay out.
        for path in ["docs/3.0/student.md", "docs/releases/RELEASE_NOTES_4.1.md", "docs/architecture.md",
                     "docs/app-integration-contract.md", "docs/online-upload-preparation.md",
                     "docs/online-stage2-results-2026-10-20.md", "docs/local-online-direct-migration-v3.md"]:
            self.assertTrue(eligible(path))
        for path in ["docs/maintenance/index.md", "docs/maintenance/modules/packaging.md",
                     "docs/architecture-stabilization-plan-2026-11-09.md",
                     "docs/ui-screens/UI-PLT-02/teacher-records-light-390.png", "docs/public-home-release-2026-10-24.json",
                     "docs/releases/b21-b22-preparation-2026-10-29.json", "docs/releases/RELEASE_NOTES_4.1.md.bak",
                     "docs/research/notes.md", "docs/design/tokens.json", "docs/offline-app/plan.md"]:
            self.assertFalse(eligible(path))
        # Only the shared question rules, response analysis and AI item normalization leave cloud/;
        # other online code stays out.
        self.assertTrue(eligible("cloud/__init__.py"))
        self.assertTrue(eligible("cloud/question_types.py"))
        self.assertTrue(eligible("cloud/learning_analysis.py"))
        self.assertTrue(eligible("cloud/authoring_items.py"))
        for path in ["cloud/assessment_data.py", "cloud/api_server.py", "cloud/Dockerfile", "cloud/site/index.html"]:
            self.assertFalse(eligible(path))

    def test_zip_runs_question_rules_from_its_own_files(self):
        (ROOT/"tests/tmp").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/"tests/tmp") as directory:
            result=build(ROOT,Path(directory)/"dist",fake_node_modules(directory))
            extracted=Path(directory)/"unzipped"
            with zipfile.ZipFile(result["zip"]) as archive:
                names=archive.namelist()
                prefix=names[0].split("/",1)[0]+"/"
                self.assertEqual(sorted(n[len(prefix):] for n in names if n.startswith(prefix+"cloud/")),
                                 ["cloud/__init__.py","cloud/authoring_items.py","cloud/learning_analysis.py","cloud/question_types.py"])
                manifest=json.loads(archive.read(prefix+"release-manifest.json"))
                archive.extractall(extracted)
            app=extracted/prefix.rstrip("/")
            listed={f["path"]:f["sha256"] for f in manifest["files"]}
            self.assertEqual(listed["cloud/question_types.py"],
                             hashlib.sha256((app/"cloud/question_types.py").read_bytes()).hexdigest())
            # Isolated interpreter (-I): only the extracted package is importable.
            probe=("import json,sys;sys.path.insert(0,sys.argv[1]);"
                   "from 서버 import essay_questions as l;from cloud import question_types as c;"
                   "g=l.auto_grade_answer('true_false',{'correct_answer':True,'max_score':5},{'selected':True});"
                   "s=l.sanitize_question_for_student({'id':'p','question_type':'short_answer','question_config':{'canonical_answer':'a','max_score':2}});"
                   "print(json.dumps({'local':l.__file__,'online':c.__file__,'same':l.validate_question_config is c.validate_question_config,"
                   "'score':g['score'],'masked':'canonical_answer' not in s['question_config']}))")
            output=subprocess.run([sys.executable,"-I","-B","-c",probe,str(app)],cwd=directory,check=True,
                                  stdout=subprocess.PIPE,env={**os.environ,"PYTHONIOENCODING":"utf-8"}).stdout
            seen=json.loads(output)
            for key in ("local","online"):
                self.assertTrue(Path(seen[key]).resolve().is_relative_to(app.resolve()), seen[key])
            self.assertEqual((seen["same"],seen["score"],seen["masked"]),(True,5,True))

    def test_zip_is_committed_only_verifiable_and_never_overwrites(self):
        (ROOT/"tests/tmp").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/"tests/tmp") as directory:
            modules=fake_node_modules(directory)
            result=build(ROOT,Path(directory)/"dist",modules)
            directory=Path(directory)/"dist"
            committed=json.loads(git(ROOT,'show','HEAD:version.json'))
            self.assertEqual(result['version'],committed['version'])
            prefix='think-grow-'+committed['version']+'/'
            with zipfile.ZipFile(result["zip"]) as archive:
                names=archive.namelist()
                self.assertIn(prefix+"START.bat",names)
                self.assertIn(prefix+"version.json",names)
                self.assertFalse(any("/tests/" in n or n.endswith(".sqlite3") for n in names))
                # Node libraries ship only for the apps that start without the internet, never hidden files (.bin).
                shipped=[n[len(prefix):] for n in names if "/node_modules/" in n]
                self.assertTrue(shipped)
                self.assertTrue(all(vendored(n) for n in shipped))
                self.assertFalse(any("/.bin/" in n or "/." in n for n in shipped))
                for app in VENDORED_APPS:
                    self.assertIn(prefix+app+"/node_modules/ws/package.json" if app.endswith("pico") else prefix+app+"/node_modules/express/package.json",names)
                    self.assertIn(prefix+app+"/THIRD-PARTY-NOTICES.txt",names)
                self.assertEqual(json.loads(archive.read(prefix+"release-manifest.json"))["commit"],result["commit"])
            with self.assertRaises(FileExistsError):build(ROOT,directory,modules)

    def test_shipped_libraries_must_match_the_committed_lock(self):
        self.assertTrue(vendored("교사용_프로그램/vote/node_modules/express/index.js"))
        for path in ["교사용_프로그램/vote/node_modules/.bin/qrcode","교사용_프로그램/vote/node_modules/.package-lock.json",
                     "교사용_프로그램/edu-runner-3d/node_modules/three/index.js","교사용_프로그램/vote/node_modules"]:
            self.assertFalse(vendored(path),path)
        (ROOT/"tests/tmp").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/"tests/tmp") as directory:
            with self.assertRaises(ValueError):
                build(ROOT,Path(directory)/"dist",fake_node_modules(directory,mismatch="node_modules/express"))

