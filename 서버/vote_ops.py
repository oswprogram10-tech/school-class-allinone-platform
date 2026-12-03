"""Database inspection, online backup, and disaster recovery operations for vote.sqlite3.
Ensures the vote program's persistence seamlessly integrates with thinking-growth backups.
"""
from contextlib import closing
from datetime import datetime
import os
from pathlib import Path
import shutil
import sqlite3
import sys

SERVER_DIR = Path(__file__).resolve().parent
DEFAULT_VOTE_DB = SERVER_DIR / 'data' / 'vote.sqlite3'

def get_vote_db_path(custom_path=None):
    if custom_path:
        return Path(custom_path).resolve()
    env_path = os.environ.get('VOTE_DB_PATH')
    if env_path:
        return Path(env_path).resolve()
    return DEFAULT_VOTE_DB

def inspect_vote(db_path=None):
    """Checks file existence, schema integrity, and returns summary metadata."""
    target = get_vote_db_path(db_path)
    if not target.is_file():
        return {
            'exists': False,
            'path': str(target),
            'valid': False,
            'error': 'Database file does not exist'
        }

    try:
        uri = f"{target.as_uri()}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=5)) as conn:
            conn.row_factory = sqlite3.Row
            # 1. Integrity check
            integrity = conn.execute("PRAGMA integrity_check").fetchall()
            if not integrity or integrity[0][0] != "ok":
                return {
                    'exists': True,
                    'path': str(target),
                    'valid': False,
                    'error': f"Integrity check failed: {integrity}"
                }

            # 2. Schema check
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            required_tables = {'schema_meta', 'polls', 'poll_options', 'poll_voter_hashes'}
            if not required_tables.issubset(tables):
                return {
                    'exists': True,
                    'path': str(target),
                    'valid': False,
                    'missing_tables': list(required_tables - tables),
                    'error': 'Missing required tables'
                }

            # 3. Meta & record counts
            version_row = conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
            schema_version = version_row[0] if version_row else 'unknown'

            poll_count = conn.execute("SELECT COUNT(*) FROM polls").fetchone()[0]
            option_count = conn.execute("SELECT COUNT(*) FROM poll_options").fetchone()[0]
            hash_count = conn.execute("SELECT COUNT(*) FROM poll_voter_hashes").fetchone()[0]

            latest_poll = conn.execute("SELECT id, title, join_code, status, total_voters, created_at FROM polls ORDER BY created_at DESC LIMIT 1").fetchone()

            return {
                'exists': True,
                'path': str(target),
                'valid': True,
                'schema_version': schema_version,
                'poll_count': poll_count,
                'option_count': option_count,
                'voter_hash_count': hash_count,
                'size_bytes': target.stat().st_size,
                'latest_poll': dict(latest_poll) if latest_poll else None
            }
    except Exception as err:
        return {
            'exists': True,
            'path': str(target),
            'valid': False,
            'error': str(err)
        }

def backup_vote(dest_path, source_path=None):
    """Performs an online, zero-downtime SQLite backup to dest_path."""
    source = get_vote_db_path(source_path)
    dest = Path(dest_path).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)

    if not source.is_file():
        raise FileNotFoundError(f"Source vote database not found: {source}")

    # Use SQLite online backup API to ensure clean snapshot even during WAL operations
    with closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True, timeout=10)) as src_conn, \
         closing(sqlite3.connect(str(dest), timeout=10)) as dst_conn:
        src_conn.backup(dst_conn)

    # Verify destination database integrity
    inspection = inspect_vote(dest)
    if not inspection.get('valid'):
        try:
            dest.unlink(missing_ok=True)
        except Exception:
            pass
        raise RuntimeError(f"Backup verification failed: {inspection.get('error')}")

    return {
        'status': 'success',
        'source': str(source),
        'destination': str(dest),
        'bytes': dest.stat().st_size,
        'poll_count': inspection.get('poll_count'),
        'timestamp': datetime.now().isoformat()
    }

def restore_vote(backup_path, target_path=None):
    """Restores vote database from a validated backup file, preserving safety rollback."""
    backup = Path(backup_path).resolve()
    target = get_vote_db_path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    # 1. Verify backup file
    inspection = inspect_vote(backup)
    if not inspection.get('valid'):
        raise ValueError(f"Cannot restore invalid backup: {inspection.get('error')}")

    # 2. Safety copy of current target if it exists
    pre_copy = None
    if target.is_file():
        pre_copy = target.with_suffix(f".pre-restore-{int(datetime.now().timestamp())}.bak")
        shutil.copy2(target, pre_copy)

    try:
        # 3. Perform restoration via online backup API
        with closing(sqlite3.connect(f"{backup.as_uri()}?mode=ro", uri=True, timeout=10)) as bkp_conn, \
             closing(sqlite3.connect(str(target), timeout=10)) as tgt_conn:
            bkp_conn.backup(tgt_conn)

        # 4. Verify restored target database
        target_check = inspect_vote(target)
        if not target_check.get('valid'):
            # Rollback
            if pre_copy and pre_copy.is_file():
                shutil.copy2(pre_copy, target)
            raise RuntimeError(f"Restored database integrity failed: {target_check.get('error')}")

        return {
            'status': 'restored',
            'target': str(target),
            'source_backup': str(backup),
            'pre_restore_backup': str(pre_copy) if pre_copy else None,
            'poll_count': target_check.get('poll_count'),
            'voter_hash_count': target_check.get('voter_hash_count')
        }
    except Exception:
        if pre_copy and pre_copy.is_file():
            try:
                shutil.copy2(pre_copy, target)
            except Exception:
                pass
        raise

def create_timestamped_backup(backup_dir=None, source_path=None):
    """Creates a timestamped snapshot in the backups directory and returns status."""
    source = get_vote_db_path(source_path)
    if not source.is_file():
        raise FileNotFoundError(f"Source vote database not found: {source}")

    if backup_dir is None:
        backup_dir = SERVER_DIR / 'data' / 'backups'
    backup_dir = Path(backup_dir).resolve()
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp_str = datetime.now().strftime('%Y%m%d_%H%M%S')
    dest_path = backup_dir / f"vote_backup_{timestamp_str}.sqlite3"
    return backup_vote(dest_path, source_path=source)

def list_backups(backup_dir=None):
    """Lists existing backup snapshots with inspection metadata."""
    if backup_dir is None:
        backup_dir = SERVER_DIR / 'data' / 'backups'
    backup_dir = Path(backup_dir).resolve()
    if not backup_dir.is_dir():
        return []

    backups = []
    for f in sorted(backup_dir.glob('vote_backup_*.sqlite3'), reverse=True):
        stat = f.stat()
        backups.append({
            'filename': f.name,
            'path': str(f),
            'size_bytes': stat.st_size,
            'created_at': datetime.fromtimestamp(stat.st_mtime).isoformat()
        })
    return backups

def main():
    import argparse
    import json

    parser = argparse.ArgumentParser(description="생각쑥쑥 익명 투표 DB 운영·백업·복구 도구")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. inspect
    inspect_parser = subparsers.add_parser("inspect", help="데이터베이스 무결성 및 통계 검사")
    inspect_parser.add_argument("--db", default=None, help="대상 SQLite 파일 경로 (기본: 서버/data/vote.sqlite3)")

    # 2. backup
    backup_parser = subparsers.add_parser("backup", help="온라인 무중단 스냅샷 백업 수행")
    backup_parser.add_argument("--dest", default=None, help="백업 저장 경로 (기본: 서버/data/backups/vote_backup_YYYYMMDD_HHMMSS.sqlite3)")
    backup_parser.add_argument("--db", default=None, help="대상 SQLite 파일 경로")
    backup_parser.add_argument("--json", action="store_true", help="JSON 결과만 출력")

    # 3. restore
    restore_parser = subparsers.add_parser("restore", help="백업 파일에서 데이터베이스 안전 복구")
    restore_parser.add_argument("backup_file", help="복원할 백업 SQLite 파일 경로")
    restore_parser.add_argument("--target", default=None, help="복원 대상 SQLite 파일 경로")
    restore_parser.add_argument("--json", action="store_true", help="JSON 결과만 출력")

    # 4. list
    list_parser = subparsers.add_parser("list", help="기존 백업 목록 확인")
    list_parser.add_argument("--json", action="store_true", help="JSON 결과만 출력")

    args = parser.parse_args()

    try:
        if args.command == "inspect":
            result = inspect_vote(args.db)
            print(json.dumps(result, indent=2, ensure_ascii=False))
        elif args.command == "backup":
            if args.dest:
                result = backup_vote(args.dest, source_path=args.db)
            else:
                result = create_timestamped_backup(source_path=args.db)
            if getattr(args, 'json', False):
                print(json.dumps(result, ensure_ascii=False))
            else:
                print("[성공] 온라인 백업이 완료되었습니다.")
                print(json.dumps(result, indent=2, ensure_ascii=False))
        elif args.command == "restore":
            result = restore_vote(args.backup_file, target_path=args.target)
            if getattr(args, 'json', False):
                print(json.dumps(result, ensure_ascii=False))
            else:
                print("[성공] 데이터베이스 복구가 완료되었습니다.")
                print(json.dumps(result, indent=2, ensure_ascii=False))
        elif args.command == "list":
            result = list_backups()
            print(json.dumps(result, indent=2, ensure_ascii=False))
    except Exception as e:
        print(f"[오류] 작업 실패: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
