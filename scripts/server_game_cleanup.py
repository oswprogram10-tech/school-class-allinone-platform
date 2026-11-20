"""Work off the list of retired server-game Cloud Run services (GAME-V4b).

Every install of a server game has its own Cloud Run service, and a new game version makes a new one. The
old service is written to the Firestore collection ``serverGameServiceCleanup`` when an install is updated,
rolled back, uninstalled or its approval is revoked. The server works the list off a little after each such
request; this script does the same by hand.

    --status                                  read only: every waiting service and whether it could be
                                              deleted now (older than 10 minutes, no install, deployed
                                              submission or open room still points at it)
    --sweep --project-confirm <project>       delete the services that pass every check, oldest checked
                                              first. ``--limit`` (default 20) caps how many entries are
                                              handled in one run

A service is deleted only when ALL of these hold; otherwise it is left alone:
  1. it was written to the list more than 10 minutes ago
  2. its name is ``tg-game-...`` in the configured project and region
  3. no installed game and no deployed submission points at it
  4. no open (running) room points at it
  5. the real service carries the label ``thinkgrow-runtime=isolated-server-game`` and runs as the game
     runtime service account ``tg-game-runtime@<project>``

Only the Cloud Run service is deleted. Saved game state, images, submissions and install documents are never
touched. Nothing happens while ``THINKGROW_SERVER_GAMES_ENABLED`` is off.

Without ``--project-confirm <project>`` (equal to the configured Cloud project, even with the Firestore
emulator, because the delete goes to Cloud Run) nothing is deleted. Exit code 2 means refused.
Run it only on purpose and only against the project you mean to clean.
"""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cloud.identity import IdentityError  # noqa: E402


def format_status(rows):
    if not rows:
        return "No services are waiting to be cleaned up."
    lines = [f"{'service':<48} {'reason':<12} {'age(min)':<9} {'tries':<6} {'now':<8} detail"]
    for row in rows:
        age = "-" if row["age_seconds"] is None else str(row["age_seconds"] // 60)
        detail = []
        if row["blocked_reason"]:
            detail.append("BLOCKED " + row["blocked_reason"] + " (needs a person)")
        if row["last_error_code"]:
            detail.append("last error " + row["last_error_code"])
        for key, label in (("installs", "install"), ("deployments", "deployed submission"), ("rooms", "open room")):
            if row["used_by"].get(key):
                detail.append(f"{label}: {', '.join(row['used_by'][key])}")
        lines.append(f"{row['service_name']:<48} {row['reason'] or '-':<12} {age:<9} {row['attempts']:<6} "
                     f"{'DELETE' if row['deletable_now'] else row['verdict']:<8} {'; '.join(detail)}")
    return "\n".join(lines)


def _build_service():
    from cloud.config import Settings
    from cloud.identity import IdentityService
    from cloud.server_game_cloud import ServerGameCloudClient
    from cloud.server_game_service import ServerGameService
    settings = Settings.load()
    identity = IdentityService(settings)
    return ServerGameService(identity.db, None, identity=identity,
                             cloud_client=ServerGameCloudClient.from_environment(settings.project_id))


def main(argv=None, service_factory=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--status", action="store_true", help="list the waiting services (read only)")
    action.add_argument("--sweep", action="store_true", help="delete the services that pass every check")
    parser.add_argument("--limit", type=int, default=20, help="entries handled per --sweep run (default 20)")
    parser.add_argument("--project-confirm", default=None, metavar="PROJECT_ID",
                        help="required for --sweep; must equal the configured Cloud project")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args(argv)
    if not (os.environ.get("FIRESTORE_EMULATOR_HOST") or os.environ.get("GCLOUD_PROJECT")):
        print("Refusing to run: set FIRESTORE_EMULATOR_HOST (emulator) or GCLOUD_PROJECT (explicit project).",
              file=sys.stderr)
        return 2
    if args.sweep and not 1 <= args.limit <= 200:
        print("Refusing to run: --limit must be between 1 and 200.", file=sys.stderr)
        return 2
    service = (service_factory or _build_service)()
    if args.status:
        rows = service.cleanup_status()
        print(json.dumps(rows, ensure_ascii=False, indent=2) if args.json else format_status(rows))
        return 0
    try:
        project, region = service._cloud_location()
    except IdentityError as error:
        print(f"Refusing to delete: {error}", file=sys.stderr)
        return 2
    if args.project_confirm != project:
        print("Refusing to delete: pass --project-confirm <project id> equal to the configured Cloud project "
              f"({project}).", file=sys.stderr)
        return 2
    if not service.cloud_client:
        print("Refusing to delete: the Cloud Run client is not configured "
              "(THINKGROW_SERVER_GAME_CONTROL_PLANE_ENABLED, THINKGROW_SERVER_GAME_OPERATOR_SA).", file=sys.stderr)
        return 2
    if not service._is_server_games_enabled():
        print("Nothing done: server games are switched off (THINKGROW_SERVER_GAMES_ENABLED).")
        return 0
    print(f"Sweeping retired game services in {project}/{region}, at most {args.limit} entries.")
    report = service.sweep_retired_services(limit=args.limit)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
