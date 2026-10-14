"""HTTP adapter for the essay service. No legacy classroom ID is trusted."""
import json
import os
import sqlite3
import threading
from http.cookies import SimpleCookie, CookieError
from urllib.parse import urlparse, parse_qs, quote

try:
    from .essay_service import EssayService, EssayError
except ImportError:
    from essay_service import EssayService, EssayError

_store = None
_lock = threading.Lock()


def store():
    global _store
    with _lock:
        if _store is None:
            _store = EssayService(os.environ.get('ESSAY_DB_PATH', os.path.join(os.path.dirname(__file__), 'data', 'essay_assessment.sqlite3')))
        _store.daily_backup()
    return _store


def cookie_token(handler):
    try:
        return SimpleCookie(handler.headers.get('Cookie',''))['essay_session'].value
    except (CookieError, KeyError):
        return ''


def set_cookie(handler, token):
    # Configure ESSAY_HTTPS=1 only behind a trusted HTTPS reverse proxy.
    from .classroom_tls import secure_request
    secure = '; Secure' if os.environ.get('ESSAY_HTTPS') == '1' or secure_request(handler) else ''
    handler.send_header('Set-Cookie', f'essay_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={28800 if token else 0}{secure}')


def dispatch(handler):
    parsed=urlparse(handler.path)
    if not parsed.path.startswith('/api/essay/'):
        return False
    action=parsed.path[len('/api/essay/'):]
    try:
        service=store()
        payload={}
        if handler.command=='POST':
            if not handler.same_origin():
                raise EssayError('다른 사이트의 요청은 허용되지 않습니다.',403)
            length=int(handler.headers.get('Content-Length','0'))
            maximum=3*1024*1024 if action=='attachment-add' else 256000
            if not 0 <= length <= maximum:
                raise EssayError('요청이 너무 큽니다.',413)
            payload=json.loads(handler.rfile.read(length).decode('utf-8') or '{}')
            if not isinstance(payload,dict):
                raise EssayError('JSON 객체가 필요합니다.')
            key_payload=payload.get('ai_account') if action=='teacher-setup-save' else payload if action=='ai-account-save' else None
            if isinstance(key_payload,dict) and key_payload.get('api_key'):
                from .classroom_tls import secure_request
                if not secure_request(handler) and not handler.local_teacher():raise EssayError('API 키는 교사 PC의 localhost 또는 실제 HTTPS에서만 저장해 주세요.',403)
        elif handler.command!='GET':
            raise EssayError('지원하지 않는 요청입니다.',405)
        if action=='register' and handler.command=='POST':
            if not handler.local_teacher():
                raise EssayError('교사 PC의 localhost에서 계정을 만들어 주세요.',403)
            handler.json_response(201, service.register_teacher(payload))
            return True
        if action=='login' and handler.command=='POST':
            token,user=service.login(payload)
            handler.send_response(200)
            set_cookie(handler,token)
            handler.send_header('Content-Type','application/json; charset=utf-8')
            handler.end_headers()
            handler.wfile.write(json.dumps(user,ensure_ascii=False).encode())
            return True
        if action=='recover' and handler.command=='POST':
            handler.json_response(200,service.recover(payload))
            return True
        token=cookie_token(handler)
        user=service.authenticate(token)
        actor=user['id']
        query=parse_qs(parsed.query)
        q=lambda key: query.get(key,[''])[0]
        if handler.command=='GET':
            reads={
                'session':lambda:user,
                'classes':lambda:service.classes(actor),
                'students':lambda:service.students(actor,q('class_id')),
                'problems':lambda:service.problems(actor),
                'assignments':lambda:service.assignments(actor),
                'detail':lambda:service.detail(actor,q('assignment_id')),
                'submissions':lambda:service.submissions(actor,q('assignment_id')),
                'drafts':lambda:service.drafts(actor),
                'history':lambda:service.history(actor,q('assignment_id'),q('student_id')),
                'archived-problems':lambda:service.archived_problems(actor),
                'library':lambda:service.library(actor,q('kind')),
                'statistics':lambda:service.statistics(actor,q('class_id'),q('since') or None,q('until') or None),
                'compare':lambda:service.compare(actor,q('assignment_id'),q('student_id') or None),
                'policy':lambda:service.policy(actor,q('class_id') or None),
                'privacy-requests':lambda:service.privacy_requests(actor),
                'audit':lambda:service.audit(actor),
                'ai-settings':lambda:service.ai_settings(actor),
                'ai-proposals':lambda:service.ai_list(actor,q('assignment_id')),
                'memberships':lambda:service.memberships(actor),
                'archived-classes':lambda:service.archived_classes(actor),
                'teacher-setup':lambda:service.teacher_setup(actor),
            }
            if action=='attachment':
                data=service.attachment(actor,q('id'),q('assignment_id') or None)
                handler.send_response(200)
                handler.send_header('Content-Type',data['mime'])
                handler.send_header('Content-Length',str(len(data['content'])))
                disposition='inline' if data['mime'] in {'image/png','image/jpeg'} else 'attachment'
                handler.send_header('Content-Disposition',disposition+"; filename*=UTF-8''"+quote(data['name']))
                handler.send_header('X-Content-Type-Options','nosniff')
                handler.send_header('Cache-Control','private, no-store')
                handler.end_headers();handler.wfile.write(data['content']);return True
            if action=='export':
                data=service.export_csv(actor,q('class_id')).encode('utf-8')
                handler.send_response(200)
                handler.send_header('Content-Type','text/csv; charset=utf-8')
                handler.send_header('Content-Disposition','attachment; filename="essay-assessments.csv"')
                handler.end_headers()
                handler.wfile.write(data)
                return True
            if action not in reads:
                raise EssayError('API를 찾을 수 없습니다.',404)
            handler.json_response(200, reads[action]())
        elif action=='logout':
            service.logout(token)
            handler.send_response(200)
            set_cookie(handler,'')
            handler.send_header('Content-Type','application/json')
            handler.end_headers()
            handler.wfile.write(b'{}')
        else:
            writes={
                'class':lambda:service.new_class(actor,payload),
                'student':lambda:service.student(actor,payload),
                'problem':lambda:service.problem(actor,payload),
                'assignment':lambda:service.assignment(actor,payload),
                'answer':lambda:service.save(actor,payload),
                'grade':lambda:service.grade(actor,payload),
                'publish':lambda:service.publish(actor,payload),
                'exception':lambda:service.exception(actor,payload),
                'problem-draft':lambda:service.draft(actor,payload),
                'bundle':lambda:service.bundle(actor,payload),
                'assignment-state':lambda:service.assignment_state(actor,payload),
                'account':lambda:service.account(actor,payload),
                'library-save':lambda:service.library_save(actor,payload),
                'library-archive':lambda:service.library_archive(actor,payload),
                'problem-archive':lambda:service.archive_problem(actor,payload),
                'attachment-add':lambda:service.attachment_add(actor,payload),
                'retake':lambda:service.retake(actor,payload),
                'common-feedback':lambda:service.common_feedback(actor,payload),
                'policy-save':lambda:service.policy_save(actor,payload),
                'privacy-request':lambda:service.privacy_request(actor,payload),
                'privacy-review':lambda:service.privacy_review(actor,payload),
                'class-archive':lambda:service.archive_class(actor,payload),
                'teacher-setup-save':lambda:service.teacher_setup_save(actor,payload),
                'login-measurement':lambda:service.login_measurement(actor,payload),
                'ai-preview':lambda:{k:v for k,v in service.ai_preview(actor,payload).items() if k!='_envelope'},
                'ai-propose':lambda:service.ai_propose(actor,payload),
                'ai-review':lambda:service.ai_review(actor,payload),
                'ai-account-save':lambda:service.ai_account_save(actor,payload),
            }
            if action not in writes:
                raise EssayError('API를 찾을 수 없습니다.',404)
            handler.json_response(200,writes[action]())
    except EssayError as exc:
        handler.json_response(exc.status,{'error':str(exc)})
    except sqlite3.IntegrityError:
        handler.json_response(409,{'error':'중복된 정보이거나 연결된 데이터가 없습니다.'})
    except (TypeError,ValueError,KeyError,UnicodeError):
        handler.json_response(400,{'error':'입력 형식을 확인해 주세요.'})
    except (sqlite3.Error,OSError):
        handler.json_response(503,{'error':'저장소에 접근하지 못했습니다. 입력을 유지하고 다시 시도해 주세요.'})
    return True
