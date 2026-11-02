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
from 서버.game_checkpoints import GameCheckpointStore, checkpoint_metadata, companion_path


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
        av_columns={r[1] for r in db.execute('PRAGMA table_info(answer_versions)')}
        av_cols='id,answer_id,version,body,saved_at,submitted_at'
        if 'input_mode' in av_columns:
            av_cols+=',input_mode,recorder_id,transcribed_at'
        for table,columns in [('answer_versions',av_cols),('grading_results','id,answer_version_id,total_score,confirmed,level'),('feedback','id,grading_id,body,public')]:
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
        for stage2_table, s2_cols in [
            ('answer_revisions', 'id,assignment_id,student_id,version_id,revision_points,next_action,reason,created_at'),
            ('self_reflections', 'id,assignment_id,student_id,understanding,note,created_at'),
            ('observations', 'id,teacher_id,class_id,student_id,standard_id,note_text,observed_at,created_at'),
            ('scaffold_usage_logs', 'id,assignment_id,student_id,scaffold_step,viewed_at'),
            ('game_activity_logs', 'id,game_id,class_id,student_id,event_type,details,sequence,created_at')
        ]:
            if db.execute('SELECT 1 FROM sqlite_master WHERE name=?', (stage2_table,)).fetchone():
                for row in db.execute('SELECT '+s2_cols+' FROM '+stage2_table+' ORDER BY id'):
                    digest.update(json.dumps(row, ensure_ascii=False).encode())
        foundation=hashlib.sha256();foundation_counts={}
        for table in ['class_teacher_grants','student_processing_permissions','student_offline_keys','foundation_migrations','game_runtime_scopes',
                      'curriculum_releases','standards','problem_learning_specs','lesson_templates','ai_promise_acknowledgements',
                      'game_content_sets','game_content_sessions','game_content_participants','game_content_attempts','game_content_progress']:
            if db.execute('SELECT 1 FROM sqlite_master WHERE name=?',(table,)).fetchone():
                rows=db.execute('SELECT * FROM '+table+' ORDER BY 1,2').fetchall();foundation_counts[table]=len(rows)
                foundation.update(table.encode())
                for row in rows:foundation.update(json.dumps(row,ensure_ascii=False).encode())
        return {'integrity':integrity,'foreign_key_errors':len(foreign),'schema_version':int(version),'counts':counts,'records_sha256':digest.hexdigest(),
                'foundation_sha256':foundation.hexdigest(),'foundation_counts':foundation_counts,'free_bytes':shutil.disk_usage(Path(path).absolute().parent).free}


def backup(source, output, *, checkpoint_source=None):
    source=Path(source).absolute();target=Path(output).absolute()
    if source==target or target.exists():raise ValueError('새 백업 파일 경로를 지정하세요. 기존 파일은 덮어쓰지 않습니다.')
    game_source = Path(checkpoint_source) if checkpoint_source else (companion_path(source) if checkpoint_source is None else None)
    game_target = target.with_name(target.name + ".games.sqlite3")
    game_check = None
    if game_source is not None and game_source.is_file():
        if game_target.exists() or game_source.resolve() == game_target.resolve():
            raise ValueError('새 게임 저장 백업 경로가 필요합니다. 기존 파일은 덮어쓰지 않습니다.')
        game_check = checkpoint_metadata(game_source)
    check=inspect(source)
    if check['integrity']!='ok' or check['foreign_key_errors']:raise ValueError('원본 DB 무결성이 올바르지 않습니다.')
    target.parent.mkdir(parents=True,exist_ok=True)
    with closing(readonly(source)) as db,closing(sqlite3.connect(target)) as destination:db.backup(destination)
    verified=inspect(target)
    if check['records_sha256']!=verified['records_sha256']:raise ValueError('백업 원문 대조에 실패했습니다. 원본은 그대로 유지됩니다.')
    if check['foundation_sha256']!=verified['foundation_sha256']:raise ValueError('백업 권한·학생 처리 기록 대조에 실패했습니다.')
    if game_check is not None:
        # Each SQLite snapshot is consistent. Operators run this outside lessons.
        # There is no claim of one atomic transaction across two independent databases.
        with game_target.open("xb"):
            pass
        with closing(readonly(game_source)) as db, closing(sqlite3.connect(game_target)) as destination:
            db.backup(destination)
        game_verified = checkpoint_metadata(game_target)
        if game_check != game_verified:
            raise ValueError('게임 저장 백업 대조에 실패했습니다. 원본은 보존됩니다.')
        verified["game_checkpoints"] = {**game_verified, "file": game_target.name}
    return verified


def restore(source, output):
    source_path = Path(source).absolute()
    paired = source_path.with_name(source_path.name + ".games.sqlite3")
    # A restore never guesses a different live checkpoint file in the backup directory.
    restored_games = Path(output).absolute().with_name(Path(output).name + ".games.sqlite3")
    if restored_games.exists():
        raise ValueError('복구 대상의 게임 저장 파일이 이미 있습니다. 새 경로를 지정해 주세요.')
    before=backup(source,output,checkpoint_source=paired if paired.is_file() else False)
    if "game_checkpoints" not in before:
        # An explicit empty companion prevents an essay-only restore from adopting
        # unrelated live checkpoints in the same directory on its first launch.
        with restored_games.open("xb"):
            pass
        GameCheckpointStore(restored_games).connect().close()
        before["game_checkpoints"] = {**checkpoint_metadata(restored_games), "file": restored_games.name}
    # Only a newly created restore candidate is migrated; the live DB is untouched.
    service=EssayService(output)
    with service.connection() as db:
        db.execute('DELETE FROM essay_sessions')
        db.execute('DELETE FROM lesson_entry_tokens')
        db.execute("UPDATE lesson_sessions SET closed_at=COALESCE(closed_at,?)",(datetime.now(timezone.utc).isoformat(),))
        db.execute("UPDATE essay_ai_proposals SET state='failed',error='복구 후 진행 중 요청 폐기; 새로 검토해 주세요.' WHERE state IN ('pending','reviewing')")
        db.execute('UPDATE essay_ai_accounts SET enabled=0')
    after=inspect(output)
    if before['records_sha256']!=after['records_sha256']:raise ValueError('복구한 평가 원문이 원본과 다릅니다.')
    if "game_checkpoints" in before:
        after["game_checkpoints"] = before["game_checkpoints"]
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
