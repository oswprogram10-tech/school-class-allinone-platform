"""Classify local files and prepare separate Hosting/Cloud Run packages, offline.

Existing sources, local records, credentials and backups are never moved or edited.
Only an unused directory below dist/online-release/ is created. No cloud client,
package installer, Git write, database reader or deployment command is invoked.
"""
import argparse
import ast
import csv
from datetime import datetime, timezone
import gzip
import hashlib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import shutil
import subprocess
import sys
import tarfile
from urllib.parse import unquote, urlsplit
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import firebase_deploy
from scripts.firebase_prepare import prepare, web_files, STATIC_MODULES, SECRET_PATTERN
from scripts import game_origin

CONFIG_FILES = ("cloud/firestore.rules", "cloud/firestore.indexes.json", "cloud/storage.rules",
                "cloud/run-service.template.yaml", "cloud/runtime-policy.example.json",
                "cloud/site/vendor/pdfjs/PROVENANCE.json")
LABELS = {
    "web-source": "웹 화면·정적 게임의 빌드 입력",
    "server-source": "Cloud Run 서버 빌드 입력",
    "deploy-config": "운영자가 검토할 배포 설정",
    "preserve-private": "로컬 기록·백업·비밀 설정: 원본 보존, 업로드 제외",
    "dependencies": "개발·빌드 의존성: 서버 빌드 시 재설치",
    "generated": "빌드 결과·캐시·임시 시험 자료: 업로드 제외",
    "git-metadata": "로컬 Git 이력: 배포 제외",
    "development": "시험·문서·작업 도구: 서버 실행물에서 제외",
    "lan-only": "기존 교사 PC판 코드: 원본 보존",
    "local-state": "로컬 실행·작업 상태: 업로드 제외",
    "unreviewed": "자동 선택 대상 밖: 원본 보존, 별도 검토",
    "link-skipped": "연결된 경로: 따라가지 않고 원본 보존",
}


def classify(name, server_names=(), web_names=()):
    p = PurePosixPath(name)
    parts = p.parts
    if ("backups" in parts or ".essay-secrets" in parts or parts[:2] == ("서버", "data")
            or any(x == ".env" or (x.startswith(".env.") and not x.endswith(".example")) for x in parts)
            or p.suffix.lower() in {".db", ".sqlite", ".sqlite3", ".key", ".pem", ".p12", ".pfx", ".crt"}
            or any(x in p.name for x in (".sqlite3-", ".sqlite-", ".db-"))):
        return "preserve-private"
    if ".git" in parts:
        return "git-metadata"
    if any(x in {"node_modules", ".venv", "venv", "env", "ENV"} for x in parts):
        return "dependencies"
    if (any(x in {"dist", "tmp", "temp", "__pycache__", ".firebase", ".test-temp", "device-results"} for x in parts)
            or parts[:2] == (".mece", "runs") or p.suffix in {".pyc", ".pyo", ".tsbuildinfo", ".tmp"}
            or (parts and parts[0].startswith("vote_socket_test_"))):
        return "generated"
    if p.suffix == ".log" or name == "cloud/deployment-state.json" or (parts and parts[0] == ".opencode"):
        return "local-state"
    if name in server_names:
        return "server-source"
    if name in web_names:
        return "web-source"
    if name in CONFIG_FILES or name in {"firebase.production.json", "cloud/firebase.json", "cloud/.firebaserc"}:
        return "deploy-config"
    if parts and parts[0] in {"tests", "docs", "scripts", ".github", ".mece"}:
        return "development"
    if (name in {"START.bat", "launch.py", "requirements.txt"}
            or (parts and parts[0] in {"서버", "게임_서버", "교사용_프로그램", "학생용_프로그램"})):
        return "lan-only"
    return "unreviewed"


def linked(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def safe_file(root, name):
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name:
        raise ValueError("Unsafe source path: " + name)
    source = root.joinpath(*p.parts)
    for item in (source, *source.parents):
        if item == root:
            break
        if linked(item):
            raise ValueError("Linked source path refused: " + name)
    if not source.is_file() or not source.resolve().is_relative_to(root):
        raise ValueError("Source missing or outside the project: " + name)
    return source


def hosting_inputs(root):
    names = set()
    for folder in ("교사용_프로그램", "학생용_프로그램", "게임_서버/games", "cloud/site"):
        for source, relative in web_files(root / folder):
            if folder in {"교사용_프로그램", "학생용_프로그램"} and relative.parts[0] == "edu-runner-3d":
                continue
            if folder == "교사용_프로그램" and relative.parts[0] == "vote":
                continue
            names.add(source.relative_to(root).as_posix())
    for module_id in STATIC_MODULES:
        directory = root / "서버/installed_modules" / module_id
        names.add((directory / "manifest.json").relative_to(root).as_posix())
        names.update(source.relative_to(root).as_posix() for source, _ in web_files(directory))
    names.add("게임_서버/game_gateway.js")
    # Game site (plan S1/S3): its config and the helper scripts it serves.
    names.add("cloud/game_origin.json")
    names.update("cloud/game-origin/" + name for name in game_origin.HELPER_SCRIPTS)
    names.add("cloud/site/game-sdk-cloud.js")
    names.update(path.relative_to(root).as_posix() for path in (root / "cloud/site/vendor/pdfjs").rglob("LICENSE*.txt"))
    return names


def inventory_snapshot(root, csv_path, server_names, web_names):
    """Read names and lengths only; never open excluded file contents.

    Private and unreviewed filenames are redacted. The detailed CSV is for the
    operator only and is outside both upload archives. Skip our own new output.
    """
    summary, errors = {}, []
    bundle = csv_path.parent.parent
    with csv_path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("path", "category", "bytes", "destination"))

        def error(exc):
            errors.append(type(exc).__name__)

        for directory, dirs, files in os.walk(root, followlinks=False, onerror=error):
            parent = Path(directory)
            dirs[:] = [name for name in dirs if parent / name != bundle]
            links = [name for name in dirs if linked(parent / name)]
            dirs[:] = [name for name in dirs if name not in links]
            for name in files + links:
                source = parent / name
                relative = source.relative_to(root).as_posix()
                category = "link-skipped" if linked(source) else classify(relative, server_names, web_names)
                try:
                    size = 0 if category == "link-skipped" else source.stat().st_size
                except OSError as exc:
                    error(exc)
                    continue
                row = summary.setdefault(category, {"files": 0, "bytes": 0, "description": LABELS[category]})
                row["files"] += 1
                row["bytes"] += size
                redacted = category in {"preserve-private", "local-state", "unreviewed", "link-skipped"}
                display = f"[{category}]/{row['files']}" if redacted else relative
                writer.writerow((display, category, size, LABELS[category]))
    return {"categories": summary, "metadata_errors": errors,
            "files": sum(x["files"] for x in summary.values()),
            "bytes": sum(x["bytes"] for x in summary.values())}


def validate_server_sources(contents):
    rules = set(contents[".dockerignore"].decode("utf-8-sig").splitlines())
    missing = [name for name in contents if name.startswith("cloud/")
               and (name.endswith(".py") or name == "cloud/Dockerfile") and "!" + name not in rules]
    if missing:
        raise ValueError("Docker allowlist omits server modules: " + ", ".join(sorted(missing)))
    for name, data in contents.items():
        if not name.endswith(".py"):
            continue
        tree = ast.parse(data, filename=name)
        compile(tree, name, "exec")  # Syntax check without writing pyc files or running application code.
        for node in ast.walk(tree):
            targets = []
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                if node.module:
                    targets.append("cloud/" + node.module.replace(".", "/") + ".py")
                else:
                    targets.extend("cloud/" + x.name + ".py" for x in node.names)
            elif isinstance(node, ast.Import):
                targets.extend(x.name.replace(".", "/") + ".py" for x in node.names if x.name.startswith("cloud."))
            for target in targets:
                if target not in contents:
                    raise ValueError(f"Server import missing from package: {name} -> {target}")


class AssetReferences(HTMLParser):
    def __init__(self):
        super().__init__()
        self.references = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        key = "src" if tag in {"script", "img", "audio", "video", "source"} else None
        if tag == "link" and "stylesheet" in values.get("rel", "").split():
            key = "href"
        if key and values.get(key):
            self.references.append(values[key])


def validate_hosting(public, entries):
    names = {row["path"] for row in entries}
    missing = []
    for row in entries:
        name = row["path"]
        if not name.endswith(".html"):
            continue
        parser = AssetReferences()
        parser.feed((public / name).read_text(encoding="utf-8-sig"))
        for reference in parser.references:
            url = urlsplit(reference)
            if url.scheme or url.netloc or not url.path:
                continue
            path = unquote(url.path)
            target = posixpath.normpath(path.lstrip("/") if path.startswith("/")
                                       else posixpath.join(posixpath.dirname(name), path))
            if target not in names:
                missing.append(f"{name} -> {target}")
    if missing:
        raise ValueError("Public asset missing: " + "; ".join(missing))


def fingerprint(name, data):
    return {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def source_snapshot(root, names):
    result = {}
    for name in sorted(names):
        category = classify(name, names)
        if category in {"preserve-private", "dependencies", "generated", "local-state", "git-metadata"}:
            raise ValueError("Excluded path entered upload selection: " + name)
        data = safe_file(root, name).read_bytes()
        if SECRET_PATTERN.search(data):
            raise ValueError("Possible credential in selected source: " + name)
        result[name] = data
    return result


def archive_server(path, contents):
    with path.open("xb") as stream, gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as zipped:
        with tarfile.open(fileobj=zipped, mode="w") as archive:
            for name, data in sorted(contents.items()):
                info = tarfile.TarInfo(name)
                info.size, info.mode, info.mtime = len(data), 0o644, 0
                archive.addfile(info, io.BytesIO(data))


def git_provenance(root):
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True).stdout
    changed = git("diff", "--name-only", "-z", "HEAD").decode("utf-8").split("\0")
    untracked = git("ls-files", "--others", "--exclude-standard", "-z").decode("utf-8").split("\0")
    return {"head": git("rev-parse", "HEAD").decode().strip(),
            "branch": git("branch", "--show-current").decode().strip(),
            "source": "current working files, including uncommitted selected changes",
            "changed_paths": sorted(x for x in changed if x), "untracked_paths": sorted(x for x in untracked if x)}


def validate_local_runtime(output, server_names, hosting_entries):
    """Import from the staged server, never from the developer checkout.

    This checks host-installed dependencies; it is not a container build or a
    request to Firebase. API services are not constructed during module import.
    """
    source = output / "cloud-run/source"
    env = {key: value for key, value in os.environ.items()
           if key.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA"}}
    env.update(THINKGROW_ENV="emulator", GCLOUD_PROJECT="demo-think-grow")
    imported = subprocess.run([sys.executable, "-I", "-B", "-c",
                               "import sys; sys.path.insert(0, sys.argv[1]); import cloud.api_server",
                               str(source)], cwd=source, env=env, capture_output=True, timeout=45)
    if imported.returncode:
        raise ValueError("Staged server API import failed; verify cloud/requirements.txt and bundled modules")
    node = shutil.which("node")
    if not node:
        return {"staged_server_import_on_host": "passed", "javascript_syntax": "not_run (Node.js missing)"}
    files = [source / name for name in server_names if name.endswith(".js")]
    files += [output / "firebase/hosting" / row["path"] for row in hosting_entries if row["path"].endswith((".js", ".mjs"))]
    # Parse in one process without evaluating scripts or loading imports. This
    # also covers Vite ES modules without depending on a package.json in Hosting.
    parser = """const fs=require('node:fs'),vm=require('node:vm');
for(const file of JSON.parse(fs.readFileSync(0,'utf8'))){
 const text=fs.readFileSync(file,'utf8');
 try{new vm.Script(text,{filename:file});}
 catch(classic){try{new vm.SourceTextModule(text,{identifier:file});}
 catch(moduleError){process.stderr.write(file);process.exit(1);}}
}"""
    checked = subprocess.run([node, "--experimental-vm-modules", "-e", parser], cwd=output, env=env,
                             input=json.dumps([str(path) for path in files]), text=True, capture_output=True, timeout=90)
    if checked.returncode:
        raise ValueError("Staged JavaScript syntax check failed")
    return {"staged_server_import_on_host": "passed", "javascript_syntax": "passed", "javascript_files_checked": len(files)}


def create_bundle(root, output):
    root = Path(root).resolve()
    original_output = Path(output).absolute()
    if any(linked(p) for p in (original_output, *original_output.parents)):
        raise ValueError("Linked output path refused")
    output = original_output.resolve()
    if not output.is_relative_to(root / "dist/online-release") or output == root / "dist/online-release":
        raise ValueError("Choose a new directory below dist/online-release/")
    if output.exists():
        raise FileExistsError("Existing preparation files are never overwritten")
    if root != firebase_deploy.ROOT.resolve():
        raise ValueError("Deployment source selection must use this project root")
    server_names = set(firebase_deploy.build_source_files())
    web_names = hosting_inputs(root)
    selected = source_snapshot(root, server_names | web_names | set(CONFIG_FILES) | {"firebase.production.json"})
    server = {name: selected[name] for name in sorted(server_names)}
    validate_server_sources(server)
    provenance = git_provenance(root)
    output.mkdir(parents=True, exist_ok=False)
    operator = output / "operator"
    operator.mkdir()
    inventory = inventory_snapshot(root, operator / "local-file-classification.csv", server_names, web_names)
    built = prepare(root, output / "firebase")
    hosting_manifest = json.loads((output / "firebase/build-manifest.json").read_text(encoding="utf-8"))
    validate_hosting(output / "firebase/hosting", hosting_manifest["files"])
    games_public = "firebase/" + hosting_manifest["games_public"]
    validate_hosting(output / games_public, hosting_manifest["games_files"])
    backend = output / "cloud-run/source"
    for name, data in server.items():
        target = backend / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    runtime_checks = validate_local_runtime(output, server, hosting_manifest["files"])
    config = json.loads(selected["firebase.production.json"])
    origin_config = game_origin.load_config(root / "cloud/game_origin.json")
    app_site = game_origin.app_hosting(config, origin_config)
    app_site["public"] = "firebase/hosting"
    game_site = game_origin.game_hosting(config, origin_config)
    if game_site is not None:
        game_site["public"] = games_public
    (output / "firebase.production.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name in CONFIG_FILES:
        target = output / "config" / PurePosixPath(name).name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(selected[name])
    # A separate optional rules file; the normal Hosting command cannot deploy it.
    rule_config = {"firestore": {"rules": "config/firestore.rules", "indexes": "config/firestore.indexes.json"},
                   "storage": {"rules": "config/storage.rules"}}
    (output / "firebase.data-rules.json").write_text(json.dumps(rule_config, indent=2) + "\n", encoding="utf-8")
    if selected != source_snapshot(root, selected):
        raise RuntimeError("Source changed during preparation; use a new output directory")
    archive_server(output / "cloud-run-source.tar.gz", server)
    with zipfile.ZipFile(output / "firebase-hosting.zip", "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for row in hosting_manifest["files"]:
            name = "firebase/hosting/" + row["path"]
            archive.write(output / name, name)
        for row in hosting_manifest["games_files"]:
            name = games_public + "/" + row["path"]
            archive.write(output / name, name)
        archive.write(output / "firebase.production.json", "firebase.production.json")
    with zipfile.ZipFile(output / "firebase-hosting.zip") as archive:
        if archive.testzip() is not None:
            raise ValueError("Hosting ZIP integrity check failed")
    with tarfile.open(output / "cloud-run-source.tar.gz", "r:gz") as archive:
        members = archive.getmembers()
        if {x.name for x in members} != set(server) or not all(x.isfile() for x in members):
            raise ValueError("Unexpected server archive entries")
        for member in members:
            if archive.extractfile(member).read() != server[member.name]:
                raise ValueError("Server archive content mismatch")
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "prepared_locally", "deployment_performed": False, "production_ready": False,
        "project": app_site["site"], "provenance": provenance, "local_inventory": inventory,
        "hosting": {"files": built["files"], "bytes": built["bytes"], "public_directory": "firebase/hosting"},
        "game_hosting": {"site": game_site["site"] if game_site else None,
                         "site_ready": bool(game_site) and game_origin.game_site_ready(origin_config),
                         "files": built["games_files"], "bytes": built["games_bytes"], "public_directory": games_public},
        "cloud_run": {"files": len(server), "bytes": sum(map(len, server.values())),
                      "entrypoint": "node cloud/games_runtime.js", "dockerfile": "cloud/Dockerfile"},
        "checks": {"explicit_source_selection": "passed", "python_syntax_and_internal_imports": "passed",
                   "cloud_docker_allowlist": "passed", "html_asset_references": "passed",
                   "selected_source_credential_pattern_scan": "passed", "source_unchanged_during_build": "passed",
                   "archive_integrity": "passed", "container_build": "not_run", "live_feature_parity": "not_run"},
        "limitations": ["This is preparation, not a deployed or production-certified release.",
                        "Legacy production_ready=false in firebase/build-manifest.json is a fixed builder flag, not a test result.",
                        "No local SQLite records, backups or student uploads are migrated.",
                        "Container build, API runtime, feature-level regressions and live checks are separate gates."],
    }
    report["checks"].update(runtime_checks)
    sdk = selected["cloud/site/game-sdk-cloud.js"]
    score_endpoint = b"/api/game/score"
    known_gaps = []
    if score_endpoint in sdk and not any(score_endpoint in data for name, data in server.items() if name.endswith(".py")):
        known_gaps.append("분수·어휘 미니게임 SDK의 /api/game/score 저장 경로가 현재 온라인 API에 없습니다. 온라인 점수 기록 연동이 필요합니다.")
    if b"localhost:8001" in sdk:
        known_gaps.append("미니게임 SDK에 교사 PC판 localhost:8001 재시도가 남아 있습니다. 온라인 게시 전 클라우드용 처리가 필요합니다.")
    if b"mini-score" not in sdk or "cloud/minigame_service.py" not in server or b'"mini-score"' not in server.get("cloud/game_routes.py", b""):
        known_gaps.append("미니게임 온라인 SDK·점수 API·서버 모듈의 패키지 연결을 확인하지 못했습니다.")
    report["known_runtime_gaps"] = known_gaps
    report["checks"]["legacy_minigame_cloud_compatibility"] = "blocked" if known_gaps else "static_contract_passed_runtime_not_certified"
    (operator / "preparation-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    files = {"hosting": hosting_manifest["files"], "cloud_run": [fingerprint(n, d) for n, d in server.items()],
             "source_inputs": [fingerprint(n, d) for n, d in sorted(selected.items())],
             "archives": [fingerprint(n, (output / n).read_bytes()) for n in ("firebase-hosting.zip", "cloud-run-source.tar.gz")]}
    (operator / "package-manifest.json").write_text(json.dumps(files, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    guide = ["# 온라인 업로드 준비본", "", "상태: 로컬 파일 분류와 정적 배포 점검 완료. 실제 업로드·배포는 실행하지 않았습니다.", "",
             f"- Firebase Hosting: {built['files']}개, {built['bytes']:,}바이트. firebase-hosting.zip",
             f"- 게임 사이트(게임 출처): {built['games_files']}개, {built['games_bytes']:,}바이트. {games_public} (같은 ZIP)",
             f"- Cloud Run 소스: {len(server)}개, {sum(map(len, server.values())):,}바이트. cloud-run-source.tar.gz",
             "- config/: 규칙·인덱스·서버 환경 템플릿. 운영자가 별도로 검토할 파일입니다.",
             "- operator/: 로컬 분류표, 출처·변경 목록, SHA-256, 검증 범위. 웹 공개·서버 업로드 대상이 아닙니다.", "",
             "## 로컬 파일 분류", "", "| 분류 | 파일 수 | MiB |", "|---|---:|---:|"]
    for category, row in sorted(inventory["categories"].items()):
        guide.append(f"| {LABELS[category]} | {row['files']:,} | {row['bytes'] / 1048576:.2f} |")
    guide += ["", "분류표는 파일명·용량만 조사했습니다. 제외 자료의 내용은 읽지 않았고 원본을 이동·삭제하지 않았습니다.",
              "보존 자료·로컬 상태·미검토 자료의 파일명은 상세 CSV에서 숨겼습니다. 현재 준비본 자신은 집계에서 제외합니다.", "",
              "## 확인된 온라인 실행 보완 사항", ""]
    guide += ["- " + finding for finding in known_gaps] or ["정적 검사에서 확인된 추가 보완 사항 없음. 실제 실행 검증은 별도입니다."]
    guide += ["", "이 항목이 남아 있으면 전체 기능 온라인 완성판으로 배포하지 않습니다.", "",
              "## 후속 배포 순서", "", "1. operator/preparation-report.json과 변경 코드의 회귀 검증 결과를 검토합니다.",
              "2. cloud-run/source를 빌드 컨텍스트로, cloud/Dockerfile로 이미지를 빌드하고 컨테이너 실행을 확인합니다.",
              "3. 기존 서비스 설정·Secret Manager 참조를 유지한 채 검증된 이미지를 Cloud Run에 반영합니다.",
              "4. 이 준비본 폴더에서 아래 Hosting 명령을 실행합니다. ZIP 파일 자체를 사이트에 올리지 않습니다.", "", "```powershell",
              f"firebase.cmd deploy --only hosting:{app_site['site']} --config firebase.production.json --project schoolclassscorecheck",
              "```", "",
              "   게임 사이트는 docs/game-modules/runbooks/game-origin-site.md 순서대로 따로 배포합니다"
              + ("." if game_origin.game_site_ready(origin_config) else " (사이트 ID가 아직 자리표시자라 지금은 배포할 수 없음)."), "",
              "5. 브라우저에서 로그인·학생 QR·평가·게임·함께 탐구실·첨부·백업 등 실제 기능을 확인합니다.",
              "6. 규칙·인덱스 변경이 필요한 경우에만 firebase.data-rules.json과 config/를 별도로 검토·반영합니다.", "",
              "Firebase Hosting에는 공개 웹 파일만 올라갑니다. 서버 소스·운영 분류표·SQLite·백업·키를 올리지 않습니다.",
              "기존 빌더의 production_ready:false를 임의로 바꾸지 않았습니다. 전체 기능 온라인 동등성·컨테이너·실사이트 검증은 별도입니다.", ""]
    (output / "UPLOAD-GUIDE.md").write_text("\n".join(guide), encoding="utf-8")
    return {"output": str(output), "status": report["status"], "hosting": report["hosting"], "cloud_run": report["cloud_run"],
            "inventory_files": inventory["files"], "inventory_bytes": inventory["bytes"],
            "metadata_errors": len(inventory["metadata_errors"]), "deployment_performed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or ROOT / "dist/online-release" / (datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8])
    print(json.dumps(create_bundle(ROOT, output), ensure_ascii=False))


if __name__ == "__main__":
    main()
