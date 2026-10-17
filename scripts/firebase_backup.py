"""Operator CLI for the cloud backup service.

It is deliberately boring: inspect and preview are the defaults, every write
needs an explicit isolated namespace plus a confirmation token that must match
the run id, and the live ``(default)`` dataset or a real collection name is
always refused. It never creates cloud resources, never deletes from the backup
bucket, and refuses non-demo projects for anything but read-only inspection.

Examples (demo emulators only):

    python -B scripts/firebase_backup.py inspect --owner <teacher_id> --project demo-think-grow
    python -B scripts/firebase_backup.py preview --owner <teacher_id> --run <run_id> --project demo-think-grow
    python -B scripts/firebase_backup.py rehearse --owner <teacher_id> --run <run_id> --target drill1 --project demo-think-grow
    python -B scripts/firebase_backup.py run-due --operator --project demo-think-grow
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cloud.backup_service import BackupService, validate_restore_target  # noqa: E402
from cloud.config import Settings  # noqa: E402
from cloud.evaluation_materials import EvaluationMaterialsService  # noqa: E402
from cloud.identity import IdentityError, IdentityService  # noqa: E402

DEMO_PROJECT = "demo-think-grow"
READ_ONLY_COMMANDS = {"inspect", "preview", "verify-oidc"}


def _emit(payload):
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str))


def _guard_project(args):
    if args.project != DEMO_PROJECT and not args.allow_non_demo:
        raise SystemExit("운영 프로젝트에서는 실행하지 않습니다. 기본은 demo 프로젝트 전용입니다.")
    if args.project != DEMO_PROJECT and args.command not in READ_ONLY_COMMANDS:
        raise SystemExit("읽기 전용 명령만 demo 외 프로젝트에서 허용됩니다.")


def _services(project):
    settings = Settings.load()
    if settings.project_id != project:
        raise SystemExit(f"설정된 프로젝트({settings.project_id})가 요청한 {project}와 다릅니다.")
    identity = IdentityService(settings)
    materials = EvaluationMaterialsService(identity)
    return BackupService(identity, materials)


def _actor(args):
    if not args.owner:
        raise SystemExit("--owner <teacher_id>가 필요합니다.")
    return {"id": args.owner, "role": "teacher"}


def cmd_inspect(args, service):
    policy = service.get_policy(_actor(args))
    runs = service.list_backups(_actor(args))
    _emit({"policy": policy, "runs": runs})


def cmd_preview(args, service):
    payload = {"run_id": args.run, "verify_hashes": bool(args.deep)}
    _emit(service.restore_preview(_actor(args), payload))


def cmd_rehearse(args, service):
    namespace = validate_restore_target(args.target)
    payload = {"run_id": args.run, "target_namespace": namespace, "cleanup": not args.keep}
    _emit(service.rehearse_restore(_actor(args), payload))


def cmd_restore(args, service):
    namespace = validate_restore_target(args.target)
    if args.confirm != args.run:
        raise SystemExit("--confirm 값이 --run 값과 정확히 일치해야 합니다.")
    payload = {"run_id": args.run, "target_namespace": namespace, "cleanup": False}
    report = service.rehearse_restore(_actor(args), payload)
    report["activation_note"] = (
        "격리 namespace에만 복구했습니다. 운영 컬렉션 활성화는 별도 운영자 절차이며 이 도구는 수행하지 않습니다."
    )
    _emit(report)


def cmd_run_due(args, service):
    if not args.operator:
        raise SystemExit("run-due는 --operator 명시가 필요합니다.")
    _emit(service.run_due(deadline_seconds=args.deadline))


def build_parser():
    parser = argparse.ArgumentParser(description="생각쑥쑥 클라우드 백업 운영자 도구 (비파괴)")
    parser.add_argument("--project", default=DEMO_PROJECT, help="대상 Firebase 프로젝트 ID")
    parser.add_argument("--allow-non-demo", action="store_true", help="demo 외 프로젝트에서 읽기 전용 명령 허용")
    sub = parser.add_subparsers(dest="command", required=True)

    inspect = sub.add_parser("inspect", help="백업 정책과 실행 목록 조회 (읽기 전용)")
    inspect.add_argument("--owner", required=True)

    preview = sub.add_parser("preview", help="복구 계획 미리보기 (쓰기 없음)")
    preview.add_argument("--owner", required=True)
    preview.add_argument("--run", required=True)
    preview.add_argument("--deep", action="store_true", help="모든 조각의 SHA-256까지 재검증")

    rehearse = sub.add_parser("rehearse", help="격리 namespace로 복구 리허설")
    rehearse.add_argument("--owner", required=True)
    rehearse.add_argument("--run", required=True)
    rehearse.add_argument("--target", required=True)
    rehearse.add_argument("--keep", action="store_true", help="리허설 자료를 지우지 않고 보존")

    restore = sub.add_parser("restore", help="격리 namespace로 복구(영속). 운영 활성화는 아님")
    restore.add_argument("--owner", required=True)
    restore.add_argument("--run", required=True)
    restore.add_argument("--target", required=True)
    restore.add_argument("--confirm", required=True, help="--run 과 동일한 값이어야 함")

    run_due = sub.add_parser("run-due", help="정기 백업 실행 (운영자 전용)")
    run_due.add_argument("--operator", action="store_true")
    run_due.add_argument("--deadline", type=int, default=40)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    _guard_project(args)
    handlers = {"inspect": cmd_inspect, "preview": cmd_preview, "rehearse": cmd_rehearse,
                "restore": cmd_restore, "run-due": cmd_run_due}
    service = _services(args.project)
    try:
        handlers[args.command](args, service)
    except IdentityError as error:
        print(json.dumps({"error": error.code, "message": str(error)}, ensure_ascii=False))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
