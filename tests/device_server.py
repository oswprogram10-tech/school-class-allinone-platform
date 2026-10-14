"""Isolated PC/phone and 35-browser fixture server. Never opens production DB."""
import argparse
import http.server
import json
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from 서버 import essay_api,start_server
from 서버.essay_service import EssayService

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8766)
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--results',default=str(ROOT/'tests'/'tmp'/'device-test'))
    args=parser.parse_args()
    directory=Path(args.results);directory.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        service=EssayService(Path(temp)/'synthetic.sqlite3')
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
        essay_api._store=service
        class QuietHandler(start_server.ClassroomHTTPHandler):
            def log_message(self,*args):pass
        class TestHTTPServer(http.server.ThreadingHTTPServer):
            request_queue_size=128
        server=TestHTTPServer((args.host,args.port),QuietHandler)
        print(f'TEST_READY http://{args.host}:{args.port}',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
        finally:server.server_close()

if __name__=='__main__':main()
