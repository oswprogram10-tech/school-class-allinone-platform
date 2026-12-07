"""Build an immutable, data-free LAN application ZIP from the committed Git tree."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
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

# Node libraries shipped inside the ZIP so the app starts without the internet (a school network
# may block npm). Installed at build time from the committed package-lock.json only (npm ci,
# production dependencies, no install scripts); never taken from a working tree.
VENDORED_APPS = ("교사용_프로그램/pico", "교사용_프로그램/vote")
PERMISSIVE_LICENSES = {"MIT", "ISC", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "0BSD"}

def vendored(path):
    """A file of a shipped library: <app>/node_modules/... for an app in VENDORED_APPS."""
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or "\\" in path:
        raise ValueError("Unsafe vendored path")
    for app in VENDORED_APPS:
        head = PurePosixPath(app).parts + ("node_modules",)
        if p.parts[:len(head)] == head and len(p.parts) > len(head):
            rest = p.parts[len(head):]
            # No hidden files (npm's own cache, editor files) and no link folder (.bin).
            return not any(part.startswith(".") for part in rest) and p.suffix.lower() not in PRIVATE_EXTS
    return False

def install_vendored(root, app, modules=None):
    """Return [(zip path, bytes)] for app's node_modules and a notice of the packages and licences.

    modules: an existing node_modules folder already installed from this lock (tests, offline builds);
    otherwise `npm ci --omit=dev --ignore-scripts` runs in a temporary folder."""
    lock = json.loads(git(root, "show", "HEAD:" + app + "/package-lock.json"))
    wanted = {k: v for k, v in lock.get("packages", {}).items() if k and not v.get("dev")}
    with tempfile.TemporaryDirectory() as work:
        if modules is None:
            for name in ("package.json", "package-lock.json"):
                (Path(work) / name).write_bytes(git(root, "show", "HEAD:" + app + "/" + name))
            npm = shutil.which("npm.cmd") or shutil.which("npm")
            if not npm:
                raise ValueError("npm is needed to put " + app + " libraries in the package")
            subprocess.run([npm, "ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=work, check=True,
                           stdout=subprocess.DEVNULL)
            modules = Path(work) / "node_modules"
        modules = Path(modules)
        installed = json.loads((modules / ".package-lock.json").read_text(encoding="utf-8")).get("packages", {})
        for key, meta in wanted.items():
            if installed.get(key, {}).get("version") != meta.get("version"):
                raise ValueError("Installed " + app + " libraries differ from package-lock.json: " + key)
        notices = []
        for key, meta in sorted(wanted.items()):
            licence = meta.get("license", "")
            if licence not in PERMISSIVE_LICENSES:
                raise ValueError("Unreviewed licence in " + app + ": " + key + " " + repr(licence))
            notices.append(key[len("node_modules/"):] + "@" + meta["version"] + "  " + licence)
        entries = []
        for file in sorted(modules.rglob("*")):
            if file.is_symlink():
                continue
            if not file.is_file():
                continue
            path = app + "/node_modules/" + file.relative_to(modules).as_posix()
            if not vendored(path):
                continue
            content = file.read_bytes()
            if KEY_PATTERN.search(content):
                raise ValueError("Possible API key in a vendored file; publication refused")
            entries.append((path, content))
    notice = ("Libraries shipped in " + app + "/node_modules (from package-lock.json; each package keeps its own\n"
              "LICENSE file in its folder). name@version  licence\n\n" + "\n".join(notices) + "\n")
    entries.append((app + "/THIRD-PARTY-NOTICES.txt", notice.encode("utf-8")))
    return entries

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

def build(root, output, vendored_modules=None):
    """vendored_modules: {app: node_modules folder} to use instead of installing (tests, offline builds)."""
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
    for app in VENDORED_APPS:
        entries.extend(install_vendored(root, app, (vendored_modules or {}).get(app)))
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
            name = item[len(prefix):]
            if item != prefix+"release-manifest.json" and not eligible(name) and not vendored(name):
                raise ValueError("Unexpected private entry in package")
    return {"version":version["version"], "commit":head, "sha256":digest, "files":len(entries), "zip":str(paths[0])}

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",default="dist")
    parser.add_argument("--node-modules",action="append",default=[],metavar="APP=DIR",
                        help="ship an installed node_modules for APP (e.g. 교사용_프로그램/vote=...) instead of running npm ci")
    args=parser.parse_args()
    modules=dict(item.split("=",1) for item in args.node_modules) or None
    print(json.dumps(build(Path(__file__).resolve().parents[1],args.output,modules),ensure_ascii=False))

