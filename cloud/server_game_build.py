"""Build only a revalidated, generation-pinned source using an operator-owned recipe."""
import hashlib
import io
import json
import os
import re
import shlex
import tarfile
import zipfile
import uuid
from urllib.parse import urlsplit

from .identity import IdentityError
from .server_game_package import inspect_server_package


def _validate_node_lockfiles(raw):
    """Reject lockfile tarball URLs that could bypass the private npm mirror."""
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for lock_name in ("npm-shrinkwrap.json", "package-lock.json"):
            if lock_name not in archive.namelist():
                continue
            try:
                lock = json.loads(archive.read(lock_name).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise IdentityError("Node 의존성 잠금 파일을 읽을 수 없습니다.", 400, "INVALID_NODE_LOCKFILE") from exc

            def walk(value):
                if isinstance(value, dict):
                    resolved = value.get("resolved")
                    if resolved is not None:
                        if not isinstance(resolved, str):
                            raise IdentityError("Node 잠금 파일의 패키지 출처가 올바르지 않습니다.", 400, "UNTRUSTED_NODE_REGISTRY")
                        parsed = urlsplit(resolved)
                        if (parsed.scheme != "https" or parsed.hostname != "registry.npmjs.org"
                                or parsed.username or parsed.password or parsed.port or parsed.query or parsed.fragment):
                            raise IdentityError(
                                "Node 잠금 파일은 공개 npm 원본 주소만 사용할 수 있습니다. 비공개 미러를 우회하는 주소는 허용되지 않습니다.",
                                400, "UNTRUSTED_NODE_REGISTRY")
                    for child in value.values():
                        walk(child)
                elif isinstance(value, list):
                    for child in value:
                        walk(child)

            if not isinstance(lock, dict):
                raise IdentityError("Node 의존성 잠금 파일 구조가 올바르지 않습니다.", 400, "INVALID_NODE_LOCKFILE")
            walk(lock)


def prepare_build(source_bucket, build_bucket, submission, project, region):
    pool = os.environ.get("THINKGROW_SERVER_GAME_BUILD_POOL", "")
    account = os.environ.get("THINKGROW_SERVER_GAME_BUILD_SA", "")
    repository = os.environ.get("THINKGROW_SERVER_GAME_ARTIFACT_REPOSITORY", "")
    npm_registry = os.environ.get("THINKGROW_SERVER_GAME_NPM_REGISTRY", "")
    python_index = os.environ.get("THINKGROW_SERVER_GAME_PYTHON_INDEX", "")
    dockerfile_frontend = os.environ.get("THINKGROW_SERVER_GAME_DOCKERFILE_FRONTEND_IMAGE", "")
    token_builder = os.environ.get("THINKGROW_SERVER_GAME_TOKEN_BUILDER_IMAGE", "")
    docker_builder = os.environ.get("THINKGROW_SERVER_GAME_DOCKER_BUILDER_IMAGE", "")
    try:
        bases = json.loads(os.environ.get("THINKGROW_SERVER_GAME_BASE_IMAGES", "{}"))
    except ValueError:
        bases = {}
    runtime = submission["manifest"]["runtime"]
    base = bases.get(runtime["engine"], "") if isinstance(bases, dict) else ""
    expected_npm = r"https://" + re.escape(region) + r"-npm\.pkg\.dev/" + re.escape(project) + r"/[a-z][a-z0-9-]*/"
    expected_python = r"https://" + re.escape(region) + r"-python\.pkg\.dev/" + re.escape(project) + r"/[a-z][a-z0-9-]*/simple/"
    expected_base = re.escape(region + "-docker.pkg.dev/" + project + "/server-game-base/")
    expected_tool = re.escape(region + "-docker.pkg.dev/" + project + "/server-game-tools/")
    if (not source_bucket or not build_bucket or not getattr(source_bucket, "name", "")
            or not getattr(build_bucket, "name", "") or source_bucket.name == build_bucket.name
            or not re.fullmatch(r"projects/" + re.escape(project) + r"/locations/" + re.escape(region) + r"/workerPools/[a-z0-9-]+", pool)
            or not re.fullmatch(r"[a-z][a-z0-9-]+@" + re.escape(project) + r"\.iam\.gserviceaccount\.com", account)
            or account.split("@")[0] in {"think-grow-api-sa", "think-grow-build-sa"}
            or not re.fullmatch(re.escape(region + "-docker.pkg.dev/" + project) + r"/[a-z0-9-]+", repository)
            or not re.fullmatch(expected_npm, npm_registry)
            or not re.fullmatch(expected_python, python_index)
            or not re.fullmatch(expected_base + r"[A-Za-z0-9._/-]+@sha256:[a-f0-9]{64}", base)
            or not re.fullmatch(expected_base + r"docker/dockerfile@sha256:[a-f0-9]{64}", dockerfile_frontend)
            or not re.fullmatch(expected_tool + r"[A-Za-z0-9._/-]+@sha256:[a-f0-9]{64}", token_builder)
            or not re.fullmatch(expected_tool + r"[A-Za-z0-9._/-]+@sha256:[a-f0-9]{64}", docker_builder)):
        raise IdentityError("전용 빌드 버킷·빌더 계정·외부 통신 차단 풀·비공개 미러·고정 이미지 설정이 필요합니다.", 503, "BUILD_CONFIGURATION_REQUIRED")
    raw = source_bucket.blob(submission["storage_path"]).download_as_bytes(
        if_generation_match=int(submission["archive_generation"]))
    inspection = inspect_server_package(raw)
    if (not inspection["valid"] or inspection["package_hash"] != submission["package_hash"]
            or inspection["manifest"] != submission["manifest"]):
        raise IdentityError("검토한 패키지와 현재 빌드 소스가 다릅니다.", 409, "BUILD_SOURCE_CHANGED")
    command = json.dumps(shlex.split(runtime["entrypoint"]))
    lines = ["# syntax=" + dockerfile_frontend, "FROM " + base, "WORKDIR /app", "COPY --chown=10001:10001 . ."]
    if runtime["engine"].startswith("node:"):
        _validate_node_lockfiles(raw)
        host_path = npm_registry.removeprefix("https://")
        lines.append(
            "RUN --mount=type=secret,id=artifact_token "
            "token=\"$(cat /run/secrets/artifact_token)\" && "
            "printf '//" + host_path + ":_authToken=%s\\n' \"$token\" > /root/.npmrc && "
            "npm ci --ignore-scripts --omit=dev --registry=" + npm_registry
            + " --replace-registry-host=always && rm -f /root/.npmrc")
    else:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if "requirements.txt" not in archive.namelist():
                raise IdentityError("Python 게임은 해시가 고정된 requirements.txt가 필요합니다.", 400, "HASHED_REQUIREMENTS_REQUIRED")
            requirements = archive.read("requirements.txt").decode("utf-8")
        logical = requirements.replace("\\\n", " ")
        for line in logical.splitlines():
            line = line.strip()
            if line and not line.startswith("#") and not re.fullmatch(r"[A-Za-z0-9_.-]+(?:\[[A-Za-z0-9_,.-]+\])?==[A-Za-z0-9_.+!-]+(?:\s+--hash=sha256:[a-f0-9]{64})+", line):
                raise IdentityError("Python 의존성은 정확한 버전과 SHA-256 해시로 고정해 주세요.", 400, "HASHED_REQUIREMENTS_REQUIRED")
        lines.append(
            "RUN --mount=type=secret,id=artifact_token "
            "token=\"$(cat /run/secrets/artifact_token)\" && "
            "pip install --isolated --no-cache-dir --only-binary=:all: --require-hashes "
            "--index-url=\"https://oauth2accesstoken:${token}@" + python_index.removeprefix("https://")
            + "\" -r requirements.txt")
    lines += ["USER 10001:10001", "EXPOSE " + str(runtime["port"]), "CMD " + command]
    dockerfile = "\n".join(lines) + "\n"
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as target, zipfile.ZipFile(io.BytesIO(raw)) as source:
        entries = [(info.filename.replace("\\", "/"), source.read(info)) for info in source.infolist()
                   if not info.is_dir() and info.filename not in {"Dockerfile", ".dockerignore", "package.sig"}
                   and info.filename.replace("\\", "/").split("/")[-1].casefold() not in {".npmrc", "pip.conf", "pip.ini"}]
        entries += [("Dockerfile", dockerfile.encode()),
                    (".dockerignore", b".git\nnode_modules\n.env*\n.artifact_token\n.npmrc\npip.conf\npip.ini\n")]
        for name, data in entries:
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            target.addfile(info, io.BytesIO(data))
    context = output.getvalue()
    context_hash = hashlib.sha256(context).hexdigest()
    context_path = "server-game-builds/" + submission["id"] + "/" + context_hash + "/" + uuid.uuid4().hex + ".tgz"
    blob = build_bucket.blob(context_path)
    blob.upload_from_string(context, content_type="application/gzip", if_generation_match=0)
    blob.reload()
    image = repository + "/g-" + submission["package_hash"][:24] + ":" + submission["package_hash"]
    spec = {
        "serviceAccount": "projects/" + project + "/serviceAccounts/" + account,
        "source": {"storageSource": {"bucket": build_bucket.name, "object": context_path, "generation": str(blob.generation)}},
        "steps": [
            {"name": token_builder, "entrypoint": "bash",
             "args": ["-ceu", "gcloud auth print-access-token > /workspace/.artifact_token && chmod 600 /workspace/.artifact_token"]},
            {"name": docker_builder, "args": ["build", "--pull", "--secret",
             "id=artifact_token,src=/workspace/.artifact_token", "-t", image, "-f", "Dockerfile", "."],
             "env": ["DOCKER_BUILDKIT=1"]},
        ],
        "images": [image], "options": {"logging": "CLOUD_LOGGING_ONLY", "pool": {"name": pool}}, "timeout": "600s",
    }
    return image, spec, dockerfile, {"bucket": build_bucket, "blob": blob, "generation": int(blob.generation)}


def cleanup_build_context(context_ref):
    """Delete only the exact uploaded context generation; bucket lifecycle is fallback."""
    if not context_ref:
        return
    try:
        context_ref["blob"].delete(if_generation_match=context_ref["generation"])
    except Exception:
        # The dedicated bucket has a short lifecycle rule for crash/cleanup failures.
        pass


def verified_image(build, expected_tag):
    if build.get("status") != "SUCCESS":
        raise IdentityError("컨테이너 빌드가 성공하지 않았습니다.", 502, "BUILD_NOT_SUCCESSFUL")
    images = (build.get("results") or {}).get("images") or []
    for image in images:
        digest = image.get("digest", "")
        if image.get("name") == expected_tag and re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
            return expected_tag.rsplit(":", 1)[0] + "@" + digest
    raise IdentityError("실제 빌드 이미지 다이제스트를 확인할 수 없습니다.", 502, "BUILD_DIGEST_MISSING")
