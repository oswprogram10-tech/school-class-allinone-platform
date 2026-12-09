"""Build a managed, allowlisted Hosting preview; never deploy or read databases."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # also run directly as `python scripts/firebase_prepare.py`
    sys.path.insert(0, str(ROOT))
from scripts.essay_bundle_manifest import essay_script_paths  # noqa: E402
from scripts import game_origin  # noqa: E402  (game site config, plan S1/S3)
from scripts.wiki_build import source_hash as wiki_source_hash  # noqa: E402
from scripts.public_origin import LEGACY_HOSTS, PUBLIC_ORIGIN  # noqa: E402  (domain plan D-2)
# D3B-7: the guardian / school pages keep their source names; only the Hosting path changes.
SITE_PAGE_EXPORT = {"guardian.html": "parent/index.html", "school-admin.html": "school/index.html",
                    "school-apply.html": "school/apply/index.html"}
# D3B-2: the two role folders keep their source names; Hosting serves them under ASCII paths.
ROLE_EXPORT = {"교사용_프로그램": "teacher", "학생용_프로그램": "student"}
ROLE_REWRITE_EXTENSIONS = {".html", ".js", ".mjs", ".css"}


def _role_rewrite_pairs():
    pairs = []
    for old, new in ROLE_EXPORT.items():
        encoded = quote(old, safe="_")
        pairs += [(old.encode("utf-8"), new.encode()), (encoded.encode(), new.encode()),
                  (re.sub(r"%[0-9A-F]{2}", lambda m: m.group(0).lower(), encoded).encode(), new.encode())]
    return tuple(pairs)


ROLE_REWRITE_PAIRS = _role_rewrite_pairs()
ROLE_OLD_NAMES = tuple(old for old, _ in ROLE_REWRITE_PAIRS)
WEB_EXTENSIONS = {".html", ".js", ".mjs", ".css", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico", ".woff", ".woff2", ".ttf", ".pfb", ".bcmap", ".wasm", ".mp3", ".wav", ".ogg", ".glb", ".gltf"}
WIKI_EXTENSIONS = WEB_EXTENSIONS | {".pf_index", ".pf_frag", ".pf_text", ".pf_meta", ".pf_split", ".pf_fragment", ".pagefind"}
PRIVATE_PARTS = {"node_modules", "data", "prisma", "test", "tests", "dist", "source_games", "__pycache__", "client"}
# Public data files that may ship (JSON is otherwise kept out of the bundle).
WEB_DATA_NAMES = {"korean-holidays.json"}
PRIVATE_NAMES = {"server.js", "package.json", "package-lock.json", "manifest.json", "package.sig"}
GAME_SITE_NOT_FOUND = (
    '<!doctype html>\n<html lang="ko">\n<head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1"><title>게임 주소 오류</title></head>\n'
    '<body><p>게임 주소가 올바르지 않습니다.</p></body>\n</html>\n').encode("utf-8")
SECRET_PATTERN = re.compile(rb"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")


def ascii_role_paths(name, data):
    """D3B-2: rewrite the old Korean role folder names (plain and percent-encoded) in app-site
    text files. wiki/ and vendor files stay as they are; the leftover check catches them."""
    parts = name.split("/")
    if (Path(name).suffix.lower() not in ROLE_REWRITE_EXTENSIONS or parts[0] == "wiki" or "vendor" in parts):
        return data
    for old, new in ROLE_REWRITE_PAIRS:
        data = data.replace(old, new)
    return data


def check_no_old_role_names(entries):
    for name, data in entries.items():
        if any(old in name.encode("utf-8") or old in data for old in ROLE_OLD_NAMES):
            raise ValueError("Hosting 결과에 옛 역할 폴더 이름이 남았습니다: " + name)


def web_files(directory):
    if directory.is_symlink():
        raise ValueError("Symlink source directory refused")
    for path in sorted(directory.rglob("*")):
        relative = path.relative_to(directory)
        if any(part in PRIVATE_PARTS or part.startswith(".") for part in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError("Symlink source file refused")
        if path.is_file() and (path.suffix.lower() in WEB_EXTENSIONS or path.name in WEB_DATA_NAMES) and path.name not in PRIVATE_NAMES:
            if not path.resolve().is_relative_to(directory.resolve()):
                raise ValueError("Source file escaped public asset directory")
            yield path, relative


def wiki_entries(root):
    """Return fresh, allowlisted wiki assets under their Hosting ``/wiki/`` path."""
    wiki_root = Path(root) / "wiki"
    dist = wiki_root / "dist"
    if not dist.exists():
        return {}
    if dist.is_symlink() or not dist.is_dir():
        raise ValueError("wiki/dist 심볼릭 링크 또는 폴더가 아닌 경로는 허용하지 않습니다")
    marker_path = dist / ".source-hash"
    if marker_path.is_symlink() or not marker_path.is_file():
        raise ValueError("wiki/dist의 원본 해시가 없습니다. wiki_build.py를 다시 실행하세요")
    try:
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        expected = marker["source_hash"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError("wiki/dist의 원본 해시를 읽을 수 없습니다. wiki_build.py를 다시 실행하세요") from exc
    actual, _ = wiki_source_hash(wiki_root)
    if expected != actual:
        raise ValueError("wiki/dist가 최신 원본과 다릅니다. wiki_build.py를 다시 실행하세요")

    entries = {}
    for path in sorted(dist.rglob("*")):
        relative = path.relative_to(dist)
        if relative.as_posix() == ".source-hash":
            continue
        if path.is_symlink():
            raise ValueError("위키 배포 파일의 심볼릭 링크는 허용하지 않습니다")
        if not path.is_file():
            continue
        allowed = path.suffix.lower() in WIKI_EXTENSIONS
        pagefind_file = relative.parts and relative.parts[0] in {"_pagefind", "pagefind"} and path.suffix.lower() == ".json"
        if allowed or pagefind_file:
            entries["wiki/" + relative.as_posix()] = path.read_bytes()
    return entries


# Logs the newly registered teacher in after cloud-signup-ui.js completes an approved signup.
TEACHER_REGISTRATION_LISTENER = (
    "\nwindow.addEventListener('thinkgrow:teacher-registration-complete',async event=>{"
    "try{const detail=event.detail||{};const oldForm=$('register-form');if(oldForm)oldForm.reset();"
    "$('created-account').hidden=false;$('created-recovery').textContent='복구 코드: '+detail.registration.recovery_code;"
    "user=await api('login',{login:detail.credentials.login,password:detail.credentials.password});"
    "currentView='setup';await start({animateLogin:true,focusAfter:true});notice('가입을 완료했습니다. 복구 코드를 보관한 뒤 개인 운영 설정을 진행해 주세요.');"
    "}catch(error){showError(error);}});\n")
SIGNUP_DETAILS = re.compile(r'<details><summary>교사 계정 만들기</summary><form id="register-form".*?</details>', re.S)
SIGNUP_MOUNT = '<details><summary>학교 코드로 가입 신청</summary><div id="cloud-signup-ui"></div></details>'


def must_replace(text, old, new, label):
    """Replace a build anchor, or fail loudly when the source moved."""
    if old not in text:
        raise ValueError(f"Build patch anchor missing: {label}")
    return text.replace(old, new)


def must_replace_any(text, pairs, label):
    """Apply the first matching alternative anchor, or fail loudly."""
    for old, new in pairs:
        if old in text:
            return text.replace(old, new)
    raise ValueError(f"Build patch anchor missing: {label}")


def must_sub(pattern, replacement, text, label, flags=0):
    """Apply exactly one regex substitution, or fail loudly."""
    result, count = re.subn(pattern, replacement, text, count=1, flags=flags)
    if count != 1:
        raise ValueError(f"Build patch anchor missing: {label}")
    return result


# The teacher inquiry screen ships inside the teacher essay bundle (X5a), so the Hosting build
# patches the module text itself. Only the cloud copy uses the trusted canvas PDF renderer;
# the LAN source and the raw attachment sandbox stay intact.
INQUIRY_PDF_PATCHES = (
    ("pdfFrame.src = `/api/inquiry/file-download?file_id=",
     "pdfFrame.src = `/inquiry-pdf-viewer.html?file_id="),
    ("if (newTabBtn) newTabBtn.href = downloadUrl;",
     'if (newTabBtn) newTabBtn.href = file.file_type === "pdf" ? '
     "`/inquiry-pdf-viewer.html?file_id=${encodeURIComponent(file.id)}` : downloadUrl;"),
)


def essay_bundle(root, teacher):
    paths = list(essay_script_paths(teacher))
    modules = [{"path": "/" + name, "source": (root / name).read_text(encoding="utf-8-sig")} for name in paths]
    if teacher:
        for module in modules:
            if module["path"] == "/교사용_프로그램/inquiry.js":
                for anchor, patched in INQUIRY_PDF_PATCHES:
                    module["source"] = must_replace(module["source"], anchor, patched, "teacher inquiry pdf viewer")
            elif module["path"].endswith("/essay.js"):
                module["source"] = must_replace(
                    module["source"],
                    "$('workspace').hidden=false; await refresh();",
                    "$('workspace').hidden=false;window.THINK_GROW_CLOUD_GAME_LINKS=true;"
                    "teacherSetup=await api('teacher-setup');"
                    "if(teacherSetup.cloud.data_access_allowed){await refresh();}"
                    "else{classes=[];problems=[];assignments=[];currentView='setup';}",
                    "teacher workspace bootstrap")
                module["source"] = must_replace(
                    module["source"],
                    "async function render(view=currentView) {",
                    "async function render(view=currentView) {\n"
                    "if(teacherSetup?.cloud&&!teacherSetup.cloud.data_access_allowed&&view!=='records')view='setup';",
                    "teacher render gate")
                module["source"] = must_replace(
                    module["source"],
                    "async function recordsView(parent) {",
                    "async function recordsView(parent) {\n"
                    "if(teacherSetup?.cloud&&!teacherSetup.cloud.data_access_allowed){"
                    "const records=card(parent,'기록·백업');records.id='settings-records';"
                    "if(typeof cloudBackupPanel==='function')await cloudBackupPanel(records);return;}",
                    "restricted teacher backup settings")
                module["source"] += TEACHER_REGISTRATION_LISTENER
            elif module["path"].endswith("/essay-setup.js"):
                module["source"] = must_replace(
                    module["source"], "학교 표시 이름 (선택)", "학교 표시 이름 (학생 자료 이용 시 필수)",
                    "essay setup school name")
                module["source"] = must_replace(
                    module["source"],
                    "policyApproved.checked=savedSetup.policy.approved===true;",
                    "policyApproved.checked=savedSetup.policy.approved===true;"
                    "const cloudApproval=cloudApprovalFields(pages[1],savedSetup);",
                    "essay setup policy approval")
                module["source"] = must_replace(
                    module["source"],
                    "complete,document:{", "complete,cloud_approvals:cloudApproval(),document:{",
                    "essay setup cloud approvals")
                module["source"] = must_replace(
                    module["source"],
                    "notice(complete?'개인 운영 설정을 저장했습니다. 미시험·정책 미확정 상태는 그대로 표시됩니다.':'입력한 설정을 임시 저장했습니다. 대시보드의 \\'설정 이어서 하기\\'에서 이어서 설정할 수 있습니다.');",
                    "notice(teacherSetup.cloud.data_access_allowed?'운영 설정을 저장했습니다. 학급 기능을 이용할 수 있습니다.':"
                    "'설정을 저장했습니다. 학교 확인과 개인정보 정책이 완료되면 학생 자료를 이용할 수 있습니다.');",
                    "essay setup notice")
        modules.append({"path": "/cloud-account-setup.js", "source": (root / "cloud/site/cloud-account-setup.js").read_text(encoding="utf-8")})
        modules.append({"path": "/cloud-backup-ui.js", "source": (root / "cloud/site/cloud-backup-ui.js").read_text(encoding="utf-8")})
        modules.append({"path": "/cloud-network-diagnostics-ui.js", "source": (root / "cloud/site/cloud-network-diagnostics-ui.js").read_text(encoding="utf-8")})
        modules.append({"path": "/cloud-email-verification-ui.js", "source": (root / "cloud/site/cloud-email-verification-ui.js").read_text(encoding="utf-8")})
        modules.append({"path": "/cloud-signup-ui.js", "source": (root / "cloud/site/cloud-signup-ui.js").read_text(encoding="utf-8")})
        modules.append({"path": "/cloud-guardian-teacher-ui.js", "source": (root / "cloud/site/cloud-guardian-teacher-ui.js").read_text(encoding="utf-8")})
        modules.append({"path": "/cloud-attendance-teacher-ui.js", "source": (root / "cloud/site/cloud-attendance-teacher-ui.js").read_text(encoding="utf-8")})
        # MKCOVER: the cover picker of the problem share screen lives in the teacher bundle only.
        modules.append({"path": "/marketplace-poster.js", "source": (root / "cloud/site/marketplace-poster.js").read_text(encoding="utf-8")})
        modules.append({"path": "/marketplace-cover.js", "source": (root / "cloud/site/marketplace-cover.js").read_text(encoding="utf-8")})
    for module in modules:
        module["source"] = module["source"].replace("/api/media-download", "/api/essay/media-download")
        if module["path"].endswith("/essay-stage4.js"):
            module["source"] = module["source"].replace("window.classId", "classId").replace("window.assignments", "assignments")
    modules.append({"path": "/cloud-learning-ui.js", "source": (root / "cloud/site/cloud-learning-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-class-points-ui.js", "source": (root / "cloud/site/cloud-class-points-ui.js").read_text(encoding="utf-8")})
    if teacher:
        modules.append({"path": "/apps-catalog.js", "source": (root / "cloud/site/apps-catalog.js").read_text(encoding="utf-8")})
        modules.append({"path": "/apps.js", "source": (root / "cloud/site/apps.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-external-links-ui.js", "source": (root / "cloud/site/cloud-external-links-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-app-launcher-ui.js", "source": (root / "cloud/site/cloud-app-launcher-ui.js").read_text(encoding="utf-8")})
    if teacher:
        modules.append({"path": "/cloud-class-academic-ui.js", "source": (root / "cloud/site/cloud-class-academic-ui.js").read_text(encoding="utf-8")})
        modules.append({"path": "/cloud-vote-ui.js", "source": (root / "cloud/site/cloud-vote-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-seating-ui.js", "source": (root / "cloud/site/cloud-seating-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-wellbeing-ui.js", "source": (root / "cloud/site/cloud-wellbeing-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-adaptive-diagnostics-ui.js", "source": (root / "cloud/site/cloud-adaptive-diagnostics-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-ai-tutoring-ui.js", "source": (root / "cloud/site/cloud-ai-tutoring-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-interactive-materials-ui.js", "source": (root / "cloud/site/cloud-interactive-materials-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-exhibition-wheel.js", "source": (root / "cloud/site/cloud-exhibition-wheel.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-class-showcase-ui.js", "source": (root / "cloud/site/cloud-class-showcase-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-class-focus-ui.js", "source": (root / "cloud/site/cloud-class-focus-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-classroom-diagnostics-ui.js", "source": (root / "cloud/site/cloud-classroom-diagnostics-ui.js").read_text(encoding="utf-8")})
    modules.append({"path": "/cloud-ui-scope.js", "source": (root / "cloud/site/cloud-ui-scope.js").read_text(encoding="utf-8")})
    # Keep separate classic-script execution, as the existing LAN bundler does.
    return ("(function(){\nconst modules=" + json.dumps(modules, ensure_ascii=False) + ";\n"
            "for(const module of modules){const script=document.createElement('script');"
            "script.textContent=module.source+'\\n//# sourceURL='+module.path;"
            "document.head.appendChild(script);script.remove();}\n})();\n").encode("utf-8")


def cloud_teacher_page(data):
    """Adapt only the generated cloud copy; the local teacher app remains unchanged."""
    page = data.decode("utf-8-sig")
    page = must_sub(
        r'<p class="login-context">.*?</p>',
        '<p class="login-context">교사 이메일과 비밀번호로 로그인합니다. 신규 교사는 학교 초대 코드로 가입 승인을 요청하고, 승인 후 계정을 만들 수 있습니다. 첫 로그인에서 학교 확인 사항·개인정보 정책·기기 환경을 설정합니다. '
        '<a href="/online-scope.html">온라인 제공 기능과 주의 사항</a></p>',
        page, "teacher login context", flags=re.S)
    page = must_replace_any(page, (
        ('로그인 ID<input name="login" autocomplete="username" required maxlength="80">',
         '이메일<input name="login" type="email" autocomplete="username" required maxlength="254">'),
        ('로그인 ID<input name="login" required autocomplete="username" maxlength="80">',
         '이메일<input name="login" type="email" required autocomplete="username" maxlength="254">'),
        ('로그인 ID<input name="login" autocomplete="username" required>',
         '이메일<input name="login" type="email" autocomplete="username" required maxlength="254">'),
    ), "teacher email login field")
    page = must_sub(SIGNUP_DETAILS, SIGNUP_MOUNT, page, "teacher signup details")
    return page.encode("utf-8")


def cloud_student_page(data):
    """Keep online student credentials available from the public login page."""
    page = data.decode("utf-8-sig")
    page = must_replace(
        page,
        '선생님이 알려준 학생 ID와 접속 코드를 입력하세요.',
        '선생님이 알려준 학생 ID와 숫자 접속 코드를 입력하세요.',
        "student login guidance")
    page = must_replace(
        page,
        '<p class="login-help">로그인 버튼이 계속 비활성 상태라면 연결을 확인하고 화면을 새로 열어 주세요.</p>',
        '<p class="login-help">로그인 정보가 맞지 않으면 담당 선생님께 학생 ID와 접속 코드를 확인해 주세요.</p>',
        "student login help")
    page = must_replace(
        page,
        '<label>접속 코드<input name="password" type="password" autocomplete="current-password" required maxlength="200"></label>',
        '<label>6자리 숫자 접속 코드<input name="password" type="password" inputmode="numeric" pattern="[0-9]{6}" autocomplete="current-password" required maxlength="6"></label>',
        "student access code field")
    return page.encode("utf-8")


def canonical_cloud_page(data):
    # D-2: the Firebase default hosts stay connected; their pages send visitors to the
    # same path on the public address (old QR codes and links keep working).
    hosts = "||".join('location.hostname==="' + host + '"' for host in LEGACY_HOSTS)
    redirect = ('<script>if(' + hosts + ')location.replace("' + PUBLIC_ORIGIN
                + '"+location.pathname+location.search+location.hash);</script>').encode("ascii")
    return re.sub(rb'<head(?:\s[^>]*)?>', lambda m: m.group(0) + redirect, data, count=1, flags=re.I)


def prepare(root, output, origin_kind="production"):
    """Build the hosting folders. ``origin_kind="local"`` (the emulator launcher) writes a game origin
    config that never points at the production game site."""
    if Path(output).is_symlink():
        raise ValueError("Symlink build output refused")
    root, output = Path(root).resolve(), Path(output).resolve()
    if output == root or output in root.parents or (output.is_relative_to(root) and output.relative_to(root).parts[0] != "dist"):
        raise ValueError("Generated in-project hosting files must be inside dist/")
    public = output / "hosting"
    origin_config = game_origin.load_config(root / "cloud" / "game_origin.json")
    games_public = output / origin_config["game_public"]
    marker = output / "build-manifest.json"
    previous = None
    if output.exists() and any(output.iterdir()):
        if not marker.is_file():
            raise ValueError("Existing unmanaged output is never overwritten")
        previous = json.loads(marker.read_text(encoding="utf-8"))
        if previous.get("generated_by") != "think-grow-firebase-prepare-v1" or previous.get("source_root") != str(root):
            raise ValueError("Existing build belongs to another source")
        for directory, key in ((public, "files"), (games_public, "games_files")):
            if directory.is_symlink():
                raise ValueError("Symlink public directory refused")
            allowed_previous = {item["path"] for item in previous.get(key, [])}
            for path in directory.rglob("*"):
                if path.is_symlink() or (path.is_file() and path.relative_to(directory).as_posix() not in allowed_previous):
                    raise ValueError("Unmanaged file in public directory; build refused")
    entries = {}
    game_entries = {}

    def add(name, data, target=entries):
        if SECRET_PATTERN.search(data):
            raise ValueError("Possible credential in public asset; build refused")
        if name in target:
            raise ValueError("Duplicate public asset")
        target[name] = data

    teacher_entry_page = None
    for folder in ("교사용_프로그램", "학생용_프로그램"):
        for path, relative in web_files(root / folder):
            # Vote pages belong to the LAN server; Hosting adds the reviewed cloud
            # vote and game-hub pages below without depending on these source files.
            if folder == "교사용_프로그램" and relative.as_posix() in {"game-hub.html", "vote.html"}:
                continue
            if folder == "교사용_프로그램" and relative.parts[0] == "vote":
                continue
            # D3B-2: the LAN address stubs (교사용_프로그램.html etc.) only forward to the LAN
            # index.html; their file names would keep the old role names in the Hosting result.
            if relative.as_posix() == folder + ".html":
                continue
            # Runner routes need the game service and will be enabled in stage 5.
            if relative.parts[0] == "edu-runner-3d":
                continue
            # The local SQLite experience has its own student join and stop
            # endpoints. Cloud Hosting uses the separately reviewed cloud/site UI.
            if relative.as_posix() in {"game-content.html", "game-content.js"}:
                continue
            # The installed-version marketplace drives the LAN installer API.
            # Online teachers use the separately reviewed /marketplace.html.
            if folder == "교사용_프로그램" and relative.as_posix() in {"local-marketplace.html", "local-marketplace.js"}:
                continue
            data = path.read_bytes()
            if relative.as_posix() == "inquiry.js":
                # Only the cloud copy uses the trusted canvas PDF renderer.
                # The original LAN app and raw attachment sandbox stay intact.
                data = data.replace(b'pdfFrame.src = `/api/inquiry/file-download?file_id=',
                                    b'pdfFrame.src = `/inquiry-pdf-viewer.html?file_id=')
                data = data.replace(b'if (newTabBtn) newTabBtn.href = downloadUrl;',
                    b'if (newTabBtn) newTabBtn.href = file.file_type === "pdf" ? '
                    b'`/inquiry-pdf-viewer.html?file_id=${encodeURIComponent(file.id)}` : downloadUrl;')
            if folder == "교사용_프로그램" and relative.as_posix() == "essay.html":
                data = cloud_teacher_page(data)
                teacher_entry_page = data
            if folder == "학생용_프로그램" and relative.as_posix() == "essay.html":
                data = cloud_student_page(data)
            if folder == "학생용_프로그램" and relative.as_posix() == "lesson-entry.html":
                data = (root / "cloud/site/student-entry.html").read_bytes()
            if folder == "학생용_프로그램" and relative.as_posix() == "lesson-entry.js":
                data = (root / "cloud/site/student-entry.js").read_bytes()
            if path.suffix == ".html":
                data = canonical_cloud_page(data)
            add(ROLE_EXPORT[folder] + "/" + relative.as_posix(), data)
    # These cloud entry pages are independent of the LAN-only teacher source pages.
    for page, cloud_page in (("vote.html", "vote.html"), ("game-hub.html", "cloud-games.html")):
        data = canonical_cloud_page((root / "cloud/site" / cloud_page).read_bytes())
        add(ROLE_EXPORT["교사용_프로그램"] + "/" + page, data)
    # The built-in games run as platform products now (T5): neither site carries game copies.
    # The game site only answers 404 for anything that is not a product content path.
    add("404.html", GAME_SITE_NOT_FOUND, game_entries)
    if (root / "cloud" / "site" / game_origin.APP_CONFIG_NAME).exists():
        raise ValueError(game_origin.APP_CONFIG_NAME + " is generated by the build; remove it from cloud/site")
    add(game_origin.APP_CONFIG_NAME, game_origin.app_config_module(origin_config, origin_kind))
    for path, relative in web_files(root / "cloud" / "site"):
        # cloud/site/index.html is the public home page and becomes the Hosting root.
        name = SITE_PAGE_EXPORT.get(relative.as_posix(), relative.as_posix())
        add(name, canonical_cloud_page(path.read_bytes()) if path.suffix == ".html" else path.read_bytes())
    for old_name in SITE_PAGE_EXPORT:
        if old_name in entries:
            raise ValueError("Hosting 결과에 옛 화면 이름이 남았습니다: " + old_name)
    # The wiki is a separately built static site. Keep it below /wiki/ and do not
    # let arbitrary source or generated files enter the existing Hosting bundle.
    for name, data in wiki_entries(root).items():
        # D-2: wiki pages opened on the old hosts move to the public address too.
        add(name, canonical_cloud_page(data) if name.endswith(".html") else data)
    # The download catalog is public metadata; other arbitrary JSON remains excluded.
    catalog_path = root / "cloud/site/downloads/catalog.json"
    if catalog_path.exists():
        if catalog_path.is_symlink() or not catalog_path.resolve().is_relative_to((root / "cloud/site").resolve()):
            raise ValueError("Linked download catalog refused")
        catalog_data = catalog_path.read_bytes()
        catalog = json.loads(catalog_data)
        if catalog.get("schema_version") != 1 or catalog.get("channel") != "stable" or not isinstance(catalog.get("releases"), list):
            raise ValueError("Invalid public download catalog")
        add("downloads/catalog.json", catalog_data)
    pdf_vendor = root / "cloud/site/vendor/pdfjs"
    for pdf_license in sorted(pdf_vendor.rglob("LICENSE*.txt")):
        if pdf_license.is_symlink() or not pdf_license.resolve().is_relative_to(pdf_vendor.resolve()):
            raise ValueError("Linked PDF license refused")
        add("vendor/pdfjs/" + pdf_license.relative_to(pdf_vendor).as_posix(), pdf_license.read_bytes())
    rhwp_vendor = root / "cloud/site/vendor/rhwp"
    for rhwp_license in sorted(rhwp_vendor.rglob("LICENSE*.txt")):
        if rhwp_license.is_symlink() or not rhwp_license.resolve().is_relative_to(rhwp_vendor.resolve()):
            raise ValueError("Linked rhwp license refused")
        add("vendor/rhwp/" + rhwp_license.relative_to(rhwp_vendor).as_posix(), rhwp_license.read_bytes())
    if teacher_entry_page is None:
        raise ValueError("Teacher entry page is missing from the Hosting build")
    add("game-gateway.js", (root / "게임_서버" / "game_gateway.js").read_bytes())
    for teacher, folder in ((True, "교사용_프로그램"), (False, "학생용_프로그램")):
        add(ROLE_EXPORT[folder] + "/essay-app.js", essay_bundle(root, teacher))
    for name in list(entries):
        entries[name] = ascii_role_paths(name, entries[name])
    check_no_old_role_names(entries)
    output.mkdir(parents=True, exist_ok=True)
    for directory, files, key in ((public, entries, "files"), (games_public, game_entries, "games_files")):
        directory.mkdir(exist_ok=True)
        if previous:
            old_files = {item["path"] for item in previous.get(key, [])}
            for name in old_files - files.keys():
                target = (directory / name).resolve()
                if not target.is_relative_to(directory.resolve()):
                    raise ValueError("Invalid previous artifact path")
                if target.is_file():
                    target.unlink()  # Only this builder's obsolete, generated files.
                    parent = target.parent
                    while parent != directory.resolve() and not any(parent.iterdir()):
                        parent.rmdir()  # empty folders of removed paths (e.g. the old role folders)
                        parent = parent.parent
        for name, data in sorted(files.items()):
            target = directory / name
            if target.is_symlink() or not target.resolve().is_relative_to(directory.resolve()):
                raise ValueError("Public output path escaped managed build directory")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

    def rows(files):
        return [{"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                for name, data in sorted(files.items())]
    manifest = {"generated_by": "think-grow-firebase-prepare-v1", "source_root": str(root),
                "stage": "problem-bank-foundation", "production_ready": False,
                "files": rows(entries), "games_public": origin_config["game_public"], "games_files": rows(game_entries)}
    marker.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"output": str(public), "files": len(entries), "bytes": sum(map(len, entries.values())), "production_ready": False,
            "games_output": str(games_public), "games_files": len(game_entries),
            "games_bytes": sum(map(len, game_entries.values()))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "firebase")
    args = parser.parse_args()
    print(json.dumps(prepare(ROOT, args.output), ensure_ascii=False))
