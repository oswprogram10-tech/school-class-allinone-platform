"""Generate bounded EduWorld resource pack ZIP archives and manifest metadata.

Preserves source assets, strictly validates data-only file types, computes
deterministic canonical content_sha256, enforces bounds (<=800 files,
<=32MiB unpacked, <=50MiB archive), conforms strictly to game-module-v2.schema.json,
and prevents accidental overwrite of existing versioned releases.
"""
from pathlib import Path, PurePosixPath
import argparse
import hashlib
import json
import os
import shutil
import sys
import zipfile
from typing import Any, Dict, List, Optional, Set

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from 서버.game_resource_packs import (
    ALLOWED_RESOURCE_PACK_EXTENSIONS,
    MAX_PACK_ARCHIVE_BYTES,
    MAX_PACK_FILES,
    MAX_PACK_UNPACKED_BYTES,
    ResourcePackError,
    ResourcePackSecurityError,
    check_safe_posix_resource_path,
    compute_resource_pack_content_sha256,
    inspect_resource_pack_archive,
)
from scripts.plan_eduworld_resource_packs import plan, regular
from importlib import import_module
PROJECT_SIGNING_KEY_ID = import_module("\uC11C\uBC84.game_crypto").GAME_RELEASE_SIGNING_KEY_ID

DEFAULT_RIGHTS_NOTICE = (
    "author-confirmed 2026-11-02: All 3D assets and textures authored for free educational "
    "distribution within the ThinkGrow platform. No open source license or commercial resale granted."
)


def create_pack_archive(
    source_root: Path,
    pack_decl: Dict[str, Any],
    out_zip_path: Path,
) -> Dict[str, Any]:
    """Creates a deterministic ZIP archive for a single resource pack."""
    files = pack_decl["files"]
    if len(files) > MAX_PACK_FILES:
        raise ResourcePackError(f"Pack {pack_decl['id']} file count ({len(files)}) exceeds {MAX_PACK_FILES}")

    out_zip_path = Path(out_zip_path)
    if out_zip_path.exists():
        raise FileExistsError(f"Target pack archive already exists and cannot be overwritten: {out_zip_path}")

    out_zip_path.parent.mkdir(parents=True, exist_ok=True)
    temp_zip = out_zip_path.with_suffix(f".tmp_{os.getpid()}")

    total_unpacked = 0
    # Sort files bytewise by UTF-8 encoded relative path
    sorted_files = sorted(files, key=lambda f: f["path"].encode("utf-8"))

    with zipfile.ZipFile(temp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for f in sorted_files:
            rel_path = check_safe_posix_resource_path(f["path"])
            src_file = source_root / rel_path
            if not src_file.is_file():
                raise ResourcePackError(f"Source asset not found: {src_file}")

            data = src_file.read_bytes()
            if len(data) != f["bytes"]:
                raise ResourcePackError(
                    f"File size mismatch for {rel_path}: declared {f['bytes']}, actual {len(data)}"
                )

            file_hash = hashlib.sha256(data).hexdigest()
            if file_hash.lower() != f["sha256"].lower():
                raise ResourcePackError(
                    f"File SHA-256 mismatch for {rel_path}: declared {f['sha256']}, actual {file_hash}"
                )

            total_unpacked += len(data)
            if total_unpacked > MAX_PACK_UNPACKED_BYTES:
                raise ResourcePackError(
                    f"Unpacked size ({total_unpacked}) exceeds limit {MAX_PACK_UNPACKED_BYTES}"
                )

            # Create ZipInfo with fixed deterministic timestamp (2026-11-02 00:00:00)
            zinfo = zipfile.ZipInfo(filename=rel_path, date_time=(2026, 11, 2, 0, 0, 0))
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zinfo.external_attr = 0o644 << 16
            zf.writestr(zinfo, data)

    archive_size = temp_zip.stat().st_size
    if archive_size > MAX_PACK_ARCHIVE_BYTES:
        temp_zip.unlink(missing_ok=True)
        raise ResourcePackError(
            f"Archive size ({archive_size}) exceeds limit {MAX_PACK_ARCHIVE_BYTES}"
        )

    # Compute archive SHA-256
    hasher = hashlib.sha256()
    with temp_zip.open("rb") as s:
        for chunk in iter(lambda: s.read(1024 * 1024), b""):
            hasher.update(chunk)
    archive_sha = hasher.hexdigest()

    # Move to final location
    temp_zip.rename(out_zip_path)

    # Verify self-inspection
    inspection = inspect_resource_pack_archive(out_zip_path)
    if inspection["content_sha256"].lower() != pack_decl["content_sha256"].lower():
        raise ResourcePackError(
            f"Inspection content digest mismatch: expected {pack_decl['content_sha256']}, got {inspection['content_sha256']}"
        )

    return {
        "pack_id": pack_decl["id"],
        "archive_file": out_zip_path.name,
        "archive_sha256": archive_sha,
        "byte_length": archive_size,
        "unpacked_bytes": total_unpacked,
        "files_count": len(files),
        "content_sha256": inspection["content_sha256"],
    }


def generate_resource_packs(
    source_root: Path,
    plan_data: Dict[str, Any],
    output_dir: Path,
    version: str = "1.0.0",
    signing_key_id: str = PROJECT_SIGNING_KEY_ID,
    rights_notice: str = DEFAULT_RIGHTS_NOTICE,
    sample_limit: Optional[int] = None,
) -> Dict[str, Any]:
    """Generates all pack archives and the formal resource_packs manifest structure matching v2 schema."""
    output_dir = Path(output_dir).resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Output directory exists and is not empty: {output_dir}. Overwriting existing versions is prohibited.")

    packs_dir = output_dir / "packs"
    packs_dir.mkdir(parents=True, exist_ok=True)

    packs_to_process = plan_data.get("packs", [])
    if sample_limit is not None and sample_limit > 0:
        packs_to_process = packs_to_process[:sample_limit]

    manifest_packs = []
    report_entries = []

    for p in packs_to_process:
        zip_name = f"{p['id']}.zip"
        zip_path = packs_dir / zip_name
        stat_info = create_pack_archive(source_root, p, zip_path)
        report_entries.append(stat_info)

        # Conforms strictly to v2 schema resourcePackArtifact
        manifest_packs.append({
            "id": p["id"],
            "version": version,
            "content_sha256": p["content_sha256"],
            "signing_key_id": signing_key_id,
            "artifact": {
                "kind": "resource_pack_zip",
                "path": f"packs/{zip_name}",
                "sha256": stat_info["archive_sha256"],
                "bytes": stat_info["byte_length"],
            },
            "unpacked_bytes": stat_info["unpacked_bytes"],
            "required": True,
            "files": p["files"],
        })

    resource_packs_manifest = {
        "format": "thinkgrow.resource-pack-manifest/1",
        "rights_notice": rights_notice,
        "packs": manifest_packs,
    }

    manifest_file = output_dir / "resource_packs_manifest.json"
    manifest_file.write_text(json.dumps(resource_packs_manifest, indent=2) + "\n", encoding="utf-8")

    report_file = output_dir / "pack_hashes_report.json"
    report_data = {
        "schema": "thinkgrow.resource-pack-report/1",
        "version": version,
        "source_root": str(source_root.resolve()),
        "generated_packs_count": len(report_entries),
        "total_archive_bytes": sum(r["byte_length"] for r in report_entries),
        "total_unpacked_bytes": sum(r["unpacked_bytes"] for r in report_entries),
        "packs": report_entries,
    }
    report_file.write_text(json.dumps(report_data, indent=2) + "\n", encoding="utf-8")

    return resource_packs_manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=ROOT / "experiments/eduworld-3d-prototype")
    parser.add_argument("--plan-file", type=Path, default=ROOT / ".mece/runs/g4-recovery-20261101/eduworld-resource-pack-plan.json")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--version", type=str, default="1.0.0")
    parser.add_argument("--sample-limit", type=int, default=None)
    args = parser.parse_args()

    if not args.plan_file.is_file():
        raise FileNotFoundError(f"Plan file not found: {args.plan_file}")

    plan_data = json.loads(args.plan_file.read_text(encoding="utf-8"))
    result = generate_resource_packs(
        source_root=args.source_dir,
        plan_data=plan_data,
        output_dir=args.output_dir,
        version=args.version,
        sample_limit=args.sample_limit,
    )
    print(f"Generated {len(result['packs'])} resource packs in {args.output_dir}")


if __name__ == "__main__":
    main()
