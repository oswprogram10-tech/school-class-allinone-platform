"""Build an immutable, data-free LAN application ZIP from the committed Git tree."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import zipfile

ROOT_FILES = {"START.bat", "launch.py", "README.md", "requirements.txt", "version.json"}
# Single-source modules the LAN server imports from outside ROOT_DIRS. Listed file by
# file so no other online (cloud/) code enters the school package.
SHARED_FILES = {"cloud/__init__.py", "cloud/question_types.py", "cloud/learning_analysis.py", "cloud/authoring_items.py"}
REQUIRED = ROOT_FILES - {"requirements.txt"} | SHARED_FILES | {"교사용_프로그램/Code.gs", "교사용_프로그램/pico/package-lock.json", "서버/start_server.py"}
ROOT_DIRS = {"서버", "교사용_프로그램", "학생용_프로그램", "게임_서버", "docs"}
# Only these docs reach schools: the 3.0 user guides, release notes and the documents README
# links to. Everything else under docs/ is a developer or online-operations record (screenshots,
# deployment results, research, maintenance cards) and stays in the repository only.
SCHOOL_DOC_PREFIXES = ("docs/3.0/",)
SCHOOL_DOC_FILES = {"docs/architecture.md", "docs/app-integration-contract.md", "docs/online-upload-preparation.md",
                    "docs/online-stage2-results-2026-10-20.md", "docs/local-online-direct-migration-v3.md"}
RELEASE_NOTES = re.compile(r"docs/releases/RELEASE_NOTES_[0-9][0-9.]*\.md")

def school_doc(path):
    return path.startswith(SCHOOL_DOC_PREFIXES) or path in SCHOOL_DOC_FILES or bool(RELEASE_NOTES.fullmatch(path))

PRIVATE_DIRS = {".git", ".essay-secrets", "__pycache__", "node_modules", "data", "backups", "tmp", "temp", "device-results"}
PRIVATE_EXTS = {".db", ".sqlite", ".sqlite3", ".pem", ".key", ".crt", ".p12", ".pfx", ".pyc", ".pyo", ".log"}
KEY_PATTERN = re.compile(rb"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}")

def eligible(path):
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or "\\" in path:
        raise ValueError("Unsafe tracked path")
    if p.parts[0] not in ROOT_DIRS and path not in ROOT_FILES and path not in SHARED_FILES:
        return False
    if p.parts[0] == "docs" and not school_doc(path):
        return False
    # Public quiz data directories are intentional; only server/data is private.
    if any(part in PRIVATE_DIRS - {"data"} or part.startswith(".") for part in p.parts):
        return False
    if p.parts[:2] == ("서버", "data") or p.suffix.lower() in PRIVATE_EXTS:
        return False
    if re.search(r'\.(?:db|sqlite3?)-(?:wal|shm|journal)$',p.name) or p.name == ".env" or (p.name.startswith(".env.") and not p.name.endswith(".example")):
        return False
    return True

def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, stdout=subprocess.PIPE).stdout

def validate_release_identity(version):
    if not isinstance(version, dict):
        raise ValueError("Release identity mismatch")
    value = version.get('version', '')
    fields = set(version)
    valid_fields = fields in ({'name', 'version', 'tag'}, {'name', 'version', 'tag', 'releaseName'})
    supported_version = isinstance(value, str) and bool(
        re.fullmatch(r'(?:2\.0|3\.[01](?:-(?:alpha|beta|rc)\.[1-9][0-9]*)?|4\.[01])', value)
    )
    release_labels = {'3.1': 'Stable 1.0', '4.0': '정식 버전 2.0', '4.1': '정식 버전 2.1'}
    stable_label_matches = (
        version.get('releaseName') == release_labels[value]
        if value in release_labels else 'releaseName' not in version
    )
    if (not valid_fields or version.get('name') != '생각쑥쑥' or not supported_version
            or version.get('tag') != 'v' + value or not stable_label_matches):
        raise ValueError("Release identity mismatch")
    return version

def build(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    head = git(root, "rev-parse", "HEAD").decode().strip()
    version = validate_release_identity(json.loads(git(root, "show", "HEAD:version.json")))
    value=version['version']
    output.mkdir(parents=True, exist_ok=True)
    filename='think-grow-'+value+'.zip'
    paths = [output / filename, output / "SHA256SUMS.txt", output / "release-manifest.json"]
    if any(p.exists() for p in paths):
        raise FileExistsError("Existing release files are never overwritten")
    entries = []
    for item in git(root, "ls-tree", "-r", "-z", "HEAD").split(b"\0"):
        if not item:
            continue
        meta, raw_path = item.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        path = raw_path.decode("utf-8")
        if not eligible(path):
            continue
        if kind != "blob" or mode not in {"100644", "100755"}:
            raise ValueError("Symlink/submodule cannot enter the deployment ZIP")
        content = git(root, "cat-file", "blob", oid)
        if KEY_PATTERN.search(content):
            raise ValueError("Possible API key in a deployment file; publication refused")
        entries.append((path, content))
    required=REQUIRED|{'docs/releases/RELEASE_NOTES_'+value.split('-')[0]+'.md'}
    if not required.issubset({p for p, _ in entries}):
        raise ValueError("Required release entry point or documentation missing")
    prefix = 'think-grow-'+value+'/'
    manifest = {**version, "commit":head, "files":[{"path":p,"sha256":hashlib.sha256(c).hexdigest()} for p,c in entries],
                "containsStudentData":False, "containsAPIKeys":False, "deployment":"GitHub package only; school installation is separate"}
    metadata = (json.dumps(manifest, ensure_ascii=False, indent=2)+"\n").encode("utf-8")
    with zipfile.ZipFile(paths[0], "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for p, content in entries + [("release-manifest.json", metadata)]:
            info = zipfile.ZipInfo(prefix+p, date_time=(2026,10,15,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
            archive.writestr(info, content)
    digest = hashlib.sha256(paths[0].read_bytes()).hexdigest()
    paths[1].write_text(digest+"  "+filename+"\n", encoding="utf-8")
    paths[2].write_bytes(metadata)
    with zipfile.ZipFile(paths[0]) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP integrity failed")
        for item in archive.namelist():
            if item != prefix+"release-manifest.json" and not eligible(item[len(prefix):]):
                raise ValueError("Unexpected private entry in package")
    return {"version":version["version"], "commit":head, "sha256":digest, "files":len(entries), "zip":str(paths[0])}

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",default="dist")
    args=parser.parse_args()
    print(json.dumps(build(Path(__file__).resolve().parents[1],args.output),ensure_ascii=False))

