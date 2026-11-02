"""Validate and optionally register a signed G1 game resource release.

By default this is a local, read-only preflight. Cloud writes require --register;
activation of a new version additionally requires --activate.
"""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cloud.resource_pack_release import CloudResourcePackReleasePublisher, inspect_signed_resource_release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release_dir", type=Path, help="Signed G1 v2 release directory")
    parser.add_argument("--register", action="store_true", help="Upload verified objects and create the immutable release record")
    parser.add_argument("--activate", action="store_true", help="Set this version as the active online resource release")
    parser.add_argument("--allow-rollback", action="store_true", help="Permit activation of a lower SemVer release")
    parser.add_argument("--game-id", default="eduworld-3d")
    args = parser.parse_args()
    if args.activate and not args.register:
        parser.error("--activate requires --register")
    if args.allow_rollback and not args.activate:
        parser.error("--allow-rollback requires --activate")

    manifest, signature, package_sha = inspect_signed_resource_release(
        args.release_dir, expected_game_id=args.game_id)
    packs = manifest["resource_packs"]["packs"]
    total_archive_bytes = sum(pack["artifact"]["bytes"] for pack in packs)
    if not args.register:
        print(json.dumps({"valid": True, "registered": False,
                          "game_id": args.game_id,
                          "release_id": manifest["identity"]["release_id"],
                          "version": manifest["identity"]["version"],
                          "package_sha256": package_sha,
                          "signature_key_id": signature["key_id"],
                          "pack_count": len(packs), "archive_bytes": total_archive_bytes,
                          "next_step": "Re-run with --register; add --activate to switch the online release."},
                         ensure_ascii=False, indent=2))
        return 0

    project = (os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("THINKGROW_PROJECT_ID") or "").strip()
    bucket_name = os.environ.get("THINKGROW_MEDIA_BUCKET", "").strip()
    if not bucket_name and project:
        bucket_name = f"{project}.appspot.com"
    if not project:
        parser.error("Cloud writes require GOOGLE_CLOUD_PROJECT or THINKGROW_PROJECT_ID")
    from google.cloud import firestore, storage
    db = firestore.Client(project=project)
    bucket = storage.Client(project=project).bucket(bucket_name)
    result = CloudResourcePackReleasePublisher(db, bucket).publish(
        args.release_dir, activate=args.activate, allow_rollback=args.allow_rollback,
        expected_game_id=args.game_id)
    print(json.dumps({"registered": True, **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
