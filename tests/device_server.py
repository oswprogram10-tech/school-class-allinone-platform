"""Isolated PC/phone and 35-browser fixture server. Never opens production DB."""
import argparse
import http.server
import json
import os
import sqlite3
import sys
import tempfile
import threading
import uuid
from contextlib import closing
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from 서버.essay_service import EssayService
from 서버.essay_ops import backup,readonly

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8766)
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--results',default=str(ROOT/'tests'/'tmp'/'device-test'))
    parser.add_argument('--checkpoint',action='store_true',help='현재 가상 DB만 새 파일에 보존하고 종료')
    parser.add_argument('--resume-db',help='보존한 가상 DB 사본으로 시험 서버 재개')
    parser.add_argument('--parent-pipe',action='store_true',help='자동 시험 부모 입력 파이프 종료 시 이 서버만 정상 종료')
    args=parser.parse_args()
    directory=Path(args.results);directory.mkdir(parents=True,exist_ok=True)
    if args.checkpoint or args.resume_db:
        fixture=json.loads((directory/'fixture.json').read_text(encoding='utf-8'))
        if fixture.get('teacher',{}).get('login')!='test-teacher' or len(fixture.get('students',[]))!=35:raise ValueError('가상 시험 자료만 재개할 수 있습니다.')
        if args.checkpoint:
            candidates=[]
            for candidate in directory.glob('*/synthetic.sqlite3'):
                with closing(readonly(candidate)) as db:
                    if db.execute('SELECT 1 FROM users WHERE id=?',(fixture['teacher_id'],)).fetchone():candidates.append(candidate)
            if len(candidates)!=1:raise ValueError('실행 중 가상 DB를 하나로 확인할 수 없습니다.')
            output=directory/('preserved-'+uuid.uuid4().hex+'.sqlite3');backup(candidates[0],output)
            print('CHECKPOINT '+str(output),flush=True);return
        source=Path(args.resume_db).absolute()
        if source.parent!=directory.absolute() or not source.name.startswith('preserved-'):raise ValueError('시험 폴더의 보존 사본만 지정해 주세요.')
        with closing(readonly(source)) as db:
            if not db.execute('SELECT 1 FROM users WHERE id=?',(fixture['teacher_id'],)).fetchone():raise ValueError('가상 계정이 일치하지 않습니다.')
    os.environ['ESSAY_AI_ENABLED']='0'
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        if args.resume_db:
            with closing(readonly(source)) as db,closing(sqlite3.connect(Path(temp)/'synthetic.sqlite3')) as destination:db.backup(destination)
        service=EssayService(Path(temp)/'synthetic.sqlite3')
        if not args.resume_db:fixture=create_fixture(service,directory)
        serve(service,args)


def create_fixture(service,directory):
        teacher=service.register_teacher({'login':'test-teacher','name':'시험 교사','password':'synthetic-teacher-password'})
        c=service.new_class(teacher['id'],{'name':'가상 35명 시험 학급'})
        students=[service.student(teacher['id'],{'class_id':c['id'],'name':f'시험 학생 {i+1:02}','number':str(i+1)}) for i in range(35)]
        # A convenient synthetic account for the user's physical phone check.
        with service.connection() as db:
            db.execute('DELETE FROM essay_credentials WHERE user_id=?',(students[0]['id'],))
            service.credential(db,students[0]['id'],'phone-test','synthetic-phone-password')
        students[0].update(login='phone-test',code='synthetic-phone-password')
        problem=service.problem(teacher['id'],{'problem':{'title':'증발 설명하기','subject':'과학','body':'햇볕에 둔 컵의 물이 줄어드는 이유를 설명해 주세요.','model_answer':'비공개 모범 답안: 증발','teacher_memo':'비공개 교사 메모','hint':'물의 상태 변화를 떠올려 보세요.','show_hint':False},'rubrics':[{'label':'개념 이해','max_score':4,'level_guide':{'0':'개념 없음','4':'증발 설명'}},{'label':'이유 설명','max_score':6}]})
        second=service.problem(teacher['id'],{'problem':{'title':'탐구 이어가기','subject':'과학','body':'물의 양을 비교하려면 무엇을 같게 해야 할까요?'},'rubrics':[{'label':'비교 조건','max_score':10}]})
        a=service.assignment(teacher['id'],{'class_id':c['id'],'problem_id':problem['id']})
        b=service.bundle(teacher['id'],{'title':'두 문항 탐구','class_id':c['id'],'problem_ids':[problem['id'],second['id']]})
        fixture={'teacher':{'login':'test-teacher','password':'synthetic-teacher-password'},'teacher_id':teacher['id'],'class_id':c['id'],'students':students,'assignment_id':a['id'],'problem':problem,'bundle_id':b['id']}
        (directory/'fixture.json').write_text(json.dumps(fixture,ensure_ascii=False),encoding='utf-8')
        return fixture


def serve(service,args):
        os.environ['ESSAY_DB_PATH']=str(service.path)
        from 서버 import essay_api,start_server
        essay_api._store=service
        class QuietHandler(start_server.ClassroomHTTPHandler):
            def log_message(self,*args):pass
        server=start_server.ClassroomHTTPServer((args.host,args.port),QuietHandler)
        start_server.PORT=server.server_address[1]
        if args.host in {'127.0.0.1','localhost'}:start_server.LOCAL_IP=args.host
        if args.parent_pipe:
            def parent_closed():
                sys.stdin.buffer.read()
                server.shutdown()
            threading.Thread(target=parent_closed,daemon=True).start()
        print(f'TEST_READY http://{args.host}:{args.port}',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
        finally:server.server_close()

if __name__=='__main__':main()
