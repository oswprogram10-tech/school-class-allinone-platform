"""Local operator tooling: inspect, consistent backup, restore-to-new-file, drill.

Never overwrites the live DB or deletes any record/backup. Run outside lessons.
"""
import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from 서버.essay_service import EssayService


def readonly(path):
    source=Path(path).absolute()
    if not source.is_file():raise ValueError('DB 파일을 지정해 주세요.')
    return sqlite3.connect(source.as_uri()+'?mode=ro',uri=True,timeout=15)


def inspect(path):
    with closing(readonly(path)) as db:
        integrity=db.execute('PRAGMA integrity_check').fetchone()[0]
        foreign=db.execute('PRAGMA foreign_key_check').fetchall()
        version=db.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0]
        counts={name:db.execute('SELECT count(*) FROM '+name).fetchone()[0] for name in ['users','classes','assignments','answers','answer_versions','grading_results','feedback']}
        digest=hashlib.sha256()
        grade_columns={r[1] for r in db.execute('PRAGMA table_info(grading_results)')}
        for table,columns in [('answer_versions','id,answer_id,version,body,saved_at,submitted_at'),('grading_results','id,answer_version_id,total_score,confirmed,level'),('feedback','id,grading_id,body,public')]:
            if table=='grading_results' and 'level' not in grade_columns:columns=columns.replace(',level',',NULL AS level')
            for row in db.execute('SELECT '+columns+' FROM '+table+' ORDER BY id'):digest.update(json.dumps(row,ensure_ascii=False).encode())
        for row in db.execute('SELECT grading_id,rubric_id,score FROM grading_scores ORDER BY grading_id,rubric_id'):digest.update(json.dumps(row,ensure_ascii=False).encode())
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='essay_snapshots'").fetchone():
            for row in db.execute('SELECT assignment_id,data FROM essay_snapshots ORDER BY assignment_id'):digest.update(json.dumps(row,ensure_ascii=False).encode())
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='essay_attachments'").fetchone():
            for row in db.execute('SELECT id,sha256,content,name,mime,problem_id FROM essay_attachments ORDER BY id'):
                actual=hashlib.sha256(row[2]).hexdigest()
                if actual!=row[1]:raise ValueError('첨부 무결성 검사에 실패했습니다.')
                digest.update((row[0]+actual).encode())
                digest.update(json.dumps(row[3:],ensure_ascii=False).encode())
        return {'integrity':integrity,'foreign_key_errors':len(foreign),'schema_version':int(version),'counts':counts,'records_sha256':digest.hexdigest(),'free_bytes':shutil.disk_usage(Path(path).absolute().parent).free}


def backup(source, output):
    source=Path(source).absolute();target=Path(output).absolute()
    if source==target or target.exists():raise ValueError('새 백업 파일 경로를 지정하세요. 기존 파일은 덮어쓰지 않습니다.')
    check=inspect(source)
    if check['integrity']!='ok' or check['foreign_key_errors']:raise ValueError('원본 DB 무결성이 올바르지 않습니다.')
    target.parent.mkdir(parents=True,exist_ok=True)
    with closing(readonly(source)) as db,closing(sqlite3.connect(target)) as destination:db.backup(destination)
    verified=inspect(target)
    if check['records_sha256']!=verified['records_sha256']:raise ValueError('백업 원문 대조에 실패했습니다. 원본은 그대로 유지됩니다.')
    return verified


def restore(source, output):
    before=backup(source,output)
    # Only a newly created restore candidate is migrated; the live DB is untouched.
    service=EssayService(output)
    with service.connection() as db:
        db.execute('DELETE FROM essay_sessions')
        db.execute("UPDATE essay_ai_proposals SET state='failed',error='복구 후 진행 중 요청 폐기; 새로 검토해 주세요.' WHERE state IN ('pending','reviewing')")
        db.execute('UPDATE essay_ai_accounts SET enabled=0')
    after=inspect(output)
    if before['records_sha256']!=after['records_sha256']:raise ValueError('복구한 평가 원문이 원본과 다릅니다.')
    after['sessions_revoked']=True;return after


def main():
    parser=argparse.ArgumentParser(description='원본을 덮어쓰지 않는 생각쑥쑥 백업/복구 도구')
    sub=parser.add_subparsers(dest='command',required=True)
    p=sub.add_parser('check');p.add_argument('--db',required=True)
    p=sub.add_parser('backup');p.add_argument('--db',required=True);p.add_argument('--output',required=True)
    p=sub.add_parser('restore');p.add_argument('--backup',required=True);p.add_argument('--output',required=True)
    p=sub.add_parser('drill');p.add_argument('--db',required=True);p.add_argument('--directory',required=True)
    args=parser.parse_args()
    if args.command=='check':result=inspect(args.db)
    elif args.command=='backup':result=backup(args.db,args.output)
    elif args.command=='restore':result=restore(args.backup,args.output)
    else:
        directory=Path(args.directory).resolve();directory.mkdir(parents=True,exist_ok=True)
        name=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        copied=directory/(name+'-backup.sqlite3');restored=directory/(name+'-restored.sqlite3')
        result={'backup':backup(args.db,copied),'restored':restore(copied,restored),'live_db_changed':False}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,sqlite3.Error,OSError) as error:
        print('백업/복구 확인 실패: '+str(error),file=sys.stderr);raise SystemExit(1)
