"""Prepare an unsigned G1 v2 resource-only release manifest for EduWorld.

This script never creates a signature or registers cloud objects. A project
publisher must sign the completed release with an already trusted key before
scripts/publish_cloud_resource_packs.py will accept it.
"""
import argparse
import copy
import hashlib
import io
import json
from pathlib import Path
import zipfile
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.contracts.checker import compute_content_sha256, validate_v2_semantics
from importlib import import_module
PROJECT_SIGNING_KEY_ID = import_module("\uC11C\uBC84.game_crypto").GAME_RELEASE_SIGNING_KEY_ID


def prepare(artifact_root: Path):
    artifact_root = artifact_root.resolve(strict=True)
    manifest_path = artifact_root / "manifest.json"
    signature_path = artifact_root / "package.sig"
    if signature_path.exists():
        raise FileExistsError("Refusing to modify a signed resource release")
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (previous.get("schema_version") != "2.0.0"
                or (previous.get("identity") or {}).get("game_id") != "eduworld-3d"):
            raise FileExistsError("Refusing to replace a non-candidate manifest")
        raise FileExistsError("An unsigned candidate already exists; pass --replace-unsigned-candidate")
    source_path = artifact_root / "resource_packs_manifest.json"
    source = json.loads(source_path.read_text(encoding="utf-8"))
    client_path = artifact_root / "client.zip"
    bootstrap = b"<!doctype html><meta charset=\"utf-8\"><title>EduWorld resource release</title><p>This package contains signed EduWorld resource data only; it is not a runnable game build.</p>"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        info = zipfile.ZipInfo("index.html", date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o100644 << 16
        archive.writestr(info, bootstrap)
    client_bytes = buffer.getvalue()
    if client_path.exists():
        if client_path.read_bytes() != client_bytes:
            raise FileExistsError("Existing client.zip differs from the deterministic resource-only artifact")
    else:
        client_path.write_bytes(client_bytes)
    packs = copy.deepcopy(source.get("packs"))
    if not isinstance(packs, list) or not packs:
        raise ValueError("No generated resource packs were found")
    for pack in packs:
        pack["signing_key_id"] = PROJECT_SIGNING_KEY_ID
    source["packs"] = packs
    source_path.write_text(json.dumps(source, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "schema_version": "2.0.0",
        "identity": {
            "publisher_id": "thinkgrow", "game_id": "eduworld-3d",
            "version": "1.0.0", "release_id": "thinkgrow/eduworld-3d@1.0.0",
            "content_sha256": "0" * 64, "signing_key_id": PROJECT_SIGNING_KEY_ID,
        },
        "compatibility": {
            "host_api": "^2.0.0", "sdk": "^2.0.0", "event_schema": "^1.0.0",
            "runtimes": [{"type": "webview", "version": ">=120"}],
            "platforms": [
                {"os": "windows", "architecture": "x64", "minimum_os": "10.0", "webview": ">=120"},
                {"os": "android", "architecture": "arm64", "minimum_os": "10", "webview": ">=120"},
                {"os": "ios", "architecture": "arm64", "minimum_os": "16.0", "webview": ">=120"},
                {"os": "macos", "architecture": "arm64", "minimum_os": "13.0", "webview": ">=120"},
            ],
        },
        "modes": {
            "cloud": {"availability": "unverified", "verification": "not_run", "reason": "자원 릴리스 후보이며 실제 브라우저·Cloud Run 검수가 남아 있습니다."},
            "classroom": {"availability": "unverified", "verification": "not_run", "reason": "설치판 자원 연결은 별도 교사 실행기 검수가 필요합니다."},
            "solo": {"availability": "unsupported", "verification": "not_run", "reason": "이 후보에는 단독 실행 게임 클라이언트가 포함되지 않습니다."},
        },
        "artifacts": {"client": {"kind": "static_zip", "path": "client.zip",
                                   "sha256": hashlib.sha256(client_bytes).hexdigest(),
                                   "bytes": len(client_bytes)},
                      "cloud_server": None, "windows_local_server": None},
        "entrypoints": {"student": "index.html", "teacher": None, "static": None, "server_health": None},
        "capabilities": {"checkpoint": "none", "context": ["class", "student", "release", "run"],
                         "events": [], "files": [], "network_origins": []},
        "persistence": {"settings_schema": "1.0.0", "content_schema": "1.0.0", "run_schema": "1.0.0",
                        "student_data_schema": "1.0.0", "restore": "preserve"},
        "rights": {"code_license": "not-publicly-licensed", "asset_licenses": [],
                   "price": {"amount": 0, "currency": "KRW"},
                   "age_rating": "all_ages", "personal_data": "none"},
        "resource_packs": {"format": "thinkgrow.resource-pack-manifest/1",
                           "rights_notice": source.get("rights_notice", ""), "packs": packs},
    }
    manifest["identity"]["content_sha256"] = compute_content_sha256(artifact_root)
    validate_v2_semantics(manifest, module_dir=artifact_root)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"manifest": str(manifest_path), "valid_schema_and_artifacts": True,
            "signed": False, "pack_count": len(packs), "content_sha256": manifest["identity"]["content_sha256"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact_root", type=Path,
                        nargs="?", default=ROOT / "artifacts/eduworld-resource-packs/v1.0.0")
    parser.add_argument("--replace-unsigned-candidate", action="store_true",
                        help="Replace only an existing unsigned EduWorld candidate after validation")
    args = parser.parse_args()
    if args.replace_unsigned_candidate:
        candidate = args.artifact_root / "manifest.json"
        signature = args.artifact_root / "package.sig"
        old = json.loads(candidate.read_text(encoding="utf-8")) if candidate.is_file() else {}
        if signature.exists() or old.get("schema_version") != "2.0.0" or (old.get("identity") or {}).get("game_id") != "eduworld-3d":
            parser.error("Only the existing unsigned EduWorld v2 candidate can be replaced")
        candidate.unlink()
    print(json.dumps(prepare(args.artifact_root), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
