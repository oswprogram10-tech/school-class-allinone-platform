"""Choose and check the platform publisher of the built-in game products (GAME-T4).

Six built-in games (drawer-sort, shape-clippers, edu-road, colorful-lab,
fraction_blitz, word_match) can run from products published by one platform
teacher account. Since GAME-T5 there is no copy to fall back to: without a published,
approved product a built-in cannot be opened ("preparing"). Which account is
the publisher is the ``owner_id`` of the Firestore document
``gamePlatform/builtinProducts``; this script is the only thing that writes it.

    --status                                  read only: owner and, per game, product id,
                                              newest approved version, sdk fields, and whether
                                              the game runs from the product or is preparing
    --set-owner <teacher id> --project-confirm <project>
                                              write the owner (the teacher must exist);
                                              prints the current and the new value first
    --clear-owner --project-confirm <project> remove the setting: the six built-ins can no
                                              longer be opened (there is no copy any more)

Engine games (alley8, donut, pico, edu-runner-3d, eduworld-3d) were removed from the online
image in GAME-V15 and run as marketplace server-game products; ``--retire-engine`` and
``--restore-engine`` no longer exist (``retired_engines`` is not read any more).

The teacher id is the id of the account document in ``teachers`` (the id the app
uses as ``owner_id`` of a product), not a Firebase Auth uid.

It runs only against the Firebase emulator (``FIRESTORE_EMULATOR_HOST``) or when
``GCLOUD_PROJECT`` is set explicitly. Writing to a real project (no emulator host)
needs ``--project-confirm <project id>`` equal to ``GCLOUD_PROJECT``; otherwise exit
code 2. It never reads student or class data.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cloud import game_service as gs  # noqa: E402
from cloud.identity import IdentityError  # noqa: E402

USES_PRODUCT = "제품 사용"
NOT_RUNNABLE = "준비 중(실행 불가)"
ENGINE_GAMES_LINE = "엔진 게임 5종: 온라인 이미지에서 제거됨(V15), 마켓 서버형 제품으로 운영"
OWNER_FIELDS = ("owner_id", "updated_at", "updated_by")


def _config_ref(db):
    return db.collection(gs.BUILTIN_PRODUCT_CONFIG_COLLECTION).document(gs.BUILTIN_PRODUCT_CONFIG_DOC)


def read_config(db):
    snap = _config_ref(db).get()
    return (snap.to_dict() or {}) if snap.exists else None


def _game_row(db, owner_id, game_id, source):
    row = {"game_id": game_id, "source_module_id": source, "product_id": None,
           "latest_version": None, "sdk_major": None, "sdk_permissions": [], "mode": NOT_RUNNABLE}
    if not owner_id:
        return row
    product_id = gs._product_id(owner_id, source)
    row["product_id"] = product_id
    # Read straight from Firestore (not the 5 second cache) so a status check is current.
    product = db.collection(gs.GAME_PRODUCTS).document(product_id).get()
    version_id = (product.to_dict() or {}).get("latest_version_id") if product.exists else None
    if not isinstance(version_id, str) or not version_id:
        return row
    snap = db.collection(gs.GAME_VERSIONS).document(version_id).get()
    version = (snap.to_dict() or {}) if snap.exists else {}
    if (version.get("status") != "approved" or version.get("product_id") != product_id
            or not version.get("artifact_prefix")):
        return row
    row["latest_version"] = version.get("version")
    row["sdk_major"] = gs._sdk_major_value(version.get("sdk_major"))
    row["sdk_permissions"] = gs._sdk_permission_list(version.get("sdk_permissions"))
    row["mode"] = USES_PRODUCT
    return row


def status(service):
    db = service.db
    config = read_config(db)
    owner_id = config.get("owner_id") if config else None
    owner_id = owner_id.strip() if isinstance(owner_id, str) and owner_id.strip() else None
    return {
        "owner_id": owner_id,
        "updated_at": (config or {}).get("updated_at"),
        "updated_by": (config or {}).get("updated_by"),
        "games": [_game_row(db, owner_id, game_id, source)
                  for game_id, source in gs.BUILTIN_PRODUCT_SOURCES.items()],
    }


def format_status(report):
    lines = [f"publisher owner_id: {report['owner_id'] or '(not set: the six built-ins cannot be opened)'}"]
    if report.get("updated_at"):
        lines.append(f"updated: {report['updated_at']} by {report.get('updated_by')}")
    lines.append(f"{'game':<16} {'product id':<36} {'approved':<10} {'sdk':<4} mode")
    for row in report["games"]:
        lines.append(f"{row['game_id']:<16} {row['product_id'] or '-':<36} "
                     f"{row['latest_version'] or '-':<10} {row['sdk_major'] or '-':<4} {row['mode']}"
                     + (f"  [{','.join(row['sdk_permissions'])}]" if row["sdk_permissions"] else ""))
    lines.append("")
    lines.append(ENGINE_GAMES_LINE)
    return "\n".join(lines)


def _teacher_problem(db, teacher_id):
    """Reason the id cannot publish, or None. Same rule as every teacher action: an account with a uid."""
    snap = db.collection("teachers").document(teacher_id).get()
    profile = snap.to_dict() if snap.exists else None
    if not profile:
        return "teacher_not_found"
    if profile.get("active") is False:
        return "teacher_inactive"
    if not isinstance(profile.get("uid"), str) or not profile["uid"]:
        return "teacher_has_no_login"
    return None


def set_owner(service, teacher_id, actor="builtin_products.py"):
    """Write the publisher. Returns ``{"previous", "new", "written"}`` or ``{"error": code}``."""
    db = service.db
    try:
        teacher_id = gs._safe_id(teacher_id, "교사 ID")
    except IdentityError:
        return {"error": "invalid_teacher_id"}
    problem = _teacher_problem(db, teacher_id)
    if problem:
        return {"error": problem}
    previous = read_config(db)
    now_iso = datetime.now(timezone.utc).isoformat()
    # Fields this call does not own are kept.
    new = {**{k: v for k, v in (previous or {}).items() if k not in OWNER_FIELDS},
           "owner_id": teacher_id, "updated_at": now_iso, "updated_by": actor}
    _config_ref(db).set(new)
    gs._clear_pointer_cache()
    return {"previous": previous, "new": new, "written": True}


def clear_owner(service):
    db = service.db
    previous = read_config(db)
    kept = {k: v for k, v in (previous or {}).items() if k not in OWNER_FIELDS}
    if kept:
        _config_ref(db).set(kept)  # only the owner fields go; other fields stay
    elif previous is not None:
        _config_ref(db).delete()
    gs._clear_pointer_cache()
    return {"previous": previous, "new": kept or None, "written": previous is not None}


def _require_explicit_target():
    if os.environ.get("FIRESTORE_EMULATOR_HOST") or os.environ.get("GCLOUD_PROJECT"):
        return True
    print("Refusing to run: set FIRESTORE_EMULATOR_HOST (emulator) or GCLOUD_PROJECT (explicit project).",
          file=sys.stderr)
    return False


def _confirm_real_project(project_confirm):
    """True unless this would write to a real project without a matching confirmation."""
    if os.environ.get("FIRESTORE_EMULATOR_HOST"):
        return True
    project = os.environ.get("GCLOUD_PROJECT")
    if project and project_confirm == project:
        return True
    print("Refusing to write: pass --project-confirm <project id> equal to GCLOUD_PROJECT "
          "when writing to a real project.", file=sys.stderr)
    return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true", help="show the publisher and each game (read only)")
    action.add_argument("--set-owner", metavar="TEACHER_ID", help="set the platform publisher account")
    action.add_argument("--clear-owner", action="store_true",
                        help="remove the setting; the six built-ins can no longer be opened (no copy to fall back to)")
    parser.add_argument("--project-confirm", default=None, metavar="PROJECT_ID",
                        help="required for writes on a real project; must equal GCLOUD_PROJECT")
    parser.add_argument("--json", action="store_true", help="print the status as JSON")
    args = parser.parse_args(argv)
    if not _require_explicit_target():
        return 2
    writing = bool(args.set_owner or args.clear_owner)
    if writing and not _confirm_real_project(args.project_confirm):
        return 2
    from cloud.config import Settings
    from cloud.identity import IdentityService
    service = gs.GameService(IdentityService(Settings.load()))
    if args.status:
        report = status(service)
        print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else format_status(report))
        return 0
    current = read_config(service.db)
    if args.set_owner:
        print(f"current: {json.dumps(current, ensure_ascii=False)}")
        print(f"new owner_id: {args.set_owner.strip()}")
        result = set_owner(service, args.set_owner)
    else:
        print(f"current: {json.dumps(current, ensure_ascii=False)}")
        print("WARNING: clearing the owner makes all six built-in games (drawer-sort, shape-clippers, edu-road, "
              "colorful-lab, fraction_blitz, word_match) unable to open: there is no copy to fall back to (GAME-T5).")
        print("new: (cleared)")
        result = clear_owner(service)
    if result.get("error"):
        print(f"Refusing to write: {result['error']}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
