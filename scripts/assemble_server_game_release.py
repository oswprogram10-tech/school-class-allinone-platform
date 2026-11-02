"""Finalize and sign a first-party server-game G1 candidate after isolated Cloud validation."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from cloud.server_game_build import verified_image
from cloud.server_game_package import inspect_server_package
from packages.contracts.checker import compute_content_sha256, validate_v2_semantics
from scripts.sign_game_release_windows import sign_release

REQUIRED_CHECKS = {
    "isolated_build_success", "private_service_ready", "anonymous_invocation_denied",
    "gameplay_blocked_before_restore", "snapshot_protocol", "restore_protocol",
    "engine_state_roundtrip", "teacher_page_after_restore", "wrong_class_denied",
    "wrong_run_denied", "student_teacher_access_denied", "missing_gateway_context_denied",
    "advance_fence", "stale_fence_denied",
}
OWNER_RIGHTS_SOURCE = (
    "Project owner confirmed direct creation or free-public-distribution rights for all included code, "
    "media and learning content on 2026-11-02."
)
OWNER_RIGHTS_LABEL = "Owner-authorized free public distribution"


def _archive_paths(path: Path) -> set[str]:
    with zipfile.ZipFile(path) as archive:
        return {item.filename for item in archive.infolist() if not item.is_dir()}


def finalize(candidate_dir: Path, validation_dir: Path, key_file: Path) -> dict:
    candidate_dir = candidate_dir.resolve(strict=True)
    validation_dir = validation_dir.resolve(strict=True)
    if not candidate_dir.is_relative_to(ROOT):
        raise ValueError("Candidate must remain inside this checkout")
    if (candidate_dir / "package.sig").exists():
        raise FileExistsError("Existing package signature is preserved")

    result = json.loads((validation_dir / "result.json").read_text(encoding="utf-8"))
    build = json.loads((validation_dir / "build-result.json").read_text(encoding="utf-8"))
    if result.get("complete") is not True or result.get("synthetic_only") is not True:
        raise ValueError("A complete synthetic-only Cloud validation is required")
    if result.get("production_trusted") is not False:
        raise ValueError("Cloud evidence must not claim production trust")
    if result.get("test_service_deleted") is not True or result.get("context_deleted") is not True:
        raise ValueError("Temporary Cloud test resources must be confirmed deleted")
    if build.get("status") != "SUCCESS" or result.get("build_id") != build.get("id"):
        raise ValueError("Cloud build provenance is incomplete or mismatched")

    rows = [item for item in result.get("checks", []) if item.get("passed") is True]
    if any(item.get("passed") is not True for item in result.get("checks", [])):
        raise ValueError("Cloud result contains a failed check")
    names = {item.get("check") for item in rows}
    game_id = result.get("game_id")
    required = set(REQUIRED_CHECKS)
    if game_id == "edu-runner-3d":
        required.add("teacher_privileged_api")
    if not required.issubset(names):
        raise ValueError("Required Cloud checks are missing: " + ", ".join(sorted(required - names)))

    manifest_path = candidate_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    identity = manifest.get("identity", {})
    if identity.get("publisher_id") != "thinkgrow" or identity.get("game_id") != game_id:
        raise ValueError("Candidate identity does not match Cloud evidence")
    if identity.get("version") is None:
        raise ValueError("Candidate version is missing")
    cloud_path = candidate_dir / "artifacts" / "cloud-source.zip"
    inspection = inspect_server_package(cloud_path.read_bytes())
    cloud_rows = [item for item in rows if item.get("check") == "isolated_build_success"]
    if (not inspection.get("valid") or len(cloud_rows) != 1
            or cloud_rows[0].get("package_sha256") != inspection.get("package_hash")):
        raise ValueError("Cloud build did not validate this candidate's exact cloud-source.zip")
    cloud_images = build.get("images", [])
    if not cloud_images:
        raise ValueError("Cloud build has no image provenance")
    image = verified_image(build, cloud_images[0])
    if image != result.get("image"):
        raise ValueError("Verified Cloud image does not match the live-test result")

    key_doc = json.loads(key_file.resolve(strict=True).read_text(encoding="utf-8"))
    identity["signing_key_id"] = key_doc["key_id"]
    manifest["artifacts"]["cloud_server"] = {"image": image, "digest": image.split("@")[1]}
    manifest["modes"]["cloud"] = {
        "availability": "supported", "verification": "verified",
        "reason": "Exact G1 cloud-source.zip passed isolated Cloud Run checks with synthetic actors; real Firebase identity and long-session device acceptance remain separate.",
    }
    manifest["modes"]["classroom"] = {
        "availability": "unverified", "verification": "not_run",
        "reason": "The signed game-specific Windows installation and school LAN/device acceptance have not been completed.",
    }
    manifest["modes"]["solo"] = {
        "availability": "unsupported", "verification": "not_run",
        "reason": "This server game requires a teacher-hosted or Cloud game server.",
    }
    manifest["rights"]["code_license"] = OWNER_RIGHTS_LABEL
    asset_paths = _archive_paths(candidate_dir / manifest["artifacts"]["client"]["path"])
    asset_paths |= _archive_paths(candidate_dir / manifest["artifacts"]["windows_local_server"]["path"])
    manifest["rights"]["asset_licenses"] = [
        {"path": path, "license": OWNER_RIGHTS_LABEL, "source": OWNER_RIGHTS_SOURCE}
        for path in sorted(asset_paths)
    ]

    evidence = {
        "format": "thinkgrow.server-game-release-evidence/1",
        "game_id": game_id,
        "version": identity["version"],
        "cloud_source_package_sha256": inspection["package_hash"],
        "cloud_image": image,
        "cloud_build_id": result["build_id"],
        "cloud_validation_sha256": hashlib.sha256((validation_dir / "result.json").read_bytes()).hexdigest(),
        "passed_cloud_checks": len(rows),
        "synthetic_actors": True,
        "owner_rights_confirmed": True,
        "owner_rights_confirmation_date": "2026-11-02",
        "production_deployed": False,
        "real_firebase_auth_tested": False,
    }
    (candidate_dir / "release-evidence.json").write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    report_path = candidate_dir / "build-report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["unsigned_candidate"] = False
    report["signed_candidate"] = True
    report["production_trusted"] = False
    report["rights_confirmation"] = OWNER_RIGHTS_SOURCE
    report["pending"] = [
        "Actual Firebase admission, revocation and long-session reauthentication",
        "Signed Windows installation and school LAN/device acceptance",
        "Public marketplace activation and default release-lock inclusion",
    ]
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    identity["content_sha256"] = compute_content_sha256(candidate_dir)
    validate_v2_semantics(manifest, module_dir=candidate_dir)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    signature = sign_release(key_file, candidate_dir)
    return {
        "game_id": game_id,
        "version": identity["version"],
        "candidate": candidate_dir.relative_to(ROOT).as_posix(),
        "cloud_image": image,
        "cloud_checks": len(rows),
        "asset_license_entries": len(asset_paths),
        "package_sha256": signature["package_digest"],
        "signed": signature["signed"],
        "production_release_activated": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-dir", type=Path, required=True)
    parser.add_argument("--validation-dir", type=Path, required=True)
    parser.add_argument("--key-file", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(finalize(args.candidate_dir, args.validation_dir, args.key_file), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
