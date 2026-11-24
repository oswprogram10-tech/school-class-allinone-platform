"""HTTP adapter for the essay service. No legacy classroom ID is trusted."""
import json
import os
import sqlite3
import threading
from http.cookies import SimpleCookie, CookieError
from urllib.parse import urlparse, parse_qs, quote

try:
    from .essay_service import EssayService, EssayError
    from .essay_stage3 import MAX_MEDIA_FILE_BYTES
except ImportError:
    from essay_service import EssayService, EssayError
    from essay_stage3 import MAX_MEDIA_FILE_BYTES

_store = None
_lock = threading.Lock()
# One bounded base64 file plus the ordinary JSON/metadata budget.
MEDIA_JSON_MAX_BYTES = 4 * ((MAX_MEDIA_FILE_BYTES + 2) // 3) + 256000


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
    local_game_content = parsed.path.startswith('/api/games/content-')
    if not parsed.path.startswith('/api/essay/') and not local_game_content:
        return False
    action=(parsed.path[len('/api/games/'):] if local_game_content
            else parsed.path[len('/api/essay/'):])
    try:
        if action == 'restore-backup':
            raise EssayError('데이터베이스 복원은 서버를 중지한 뒤 교사 PC의 오프라인 운영 도구에서 실행해 주세요.', 403)
        service=store()
        if parsed.path=='/api/essay/public-anonymous-compare':
            if handler.command!='GET':
                raise EssayError('지원하지 않는 요청입니다.',405)
            query=parse_qs(parsed.query)
            client_address=getattr(handler,'client_address',None)
            client_ip=(client_address[0] if isinstance(client_address,(tuple,list))
                       and client_address else '')
            data=service.public_anonymous_compare(query.get('token',[''])[0],client_ip)
            handler.json_response(200,data,(('Cache-Control','no-store'),
                                            ('Referrer-Policy','no-referrer'),
                                            ('X-Content-Type-Options','nosniff')))
            return True
        payload={}
        if handler.command=='POST':
            if not handler.same_origin():
                raise EssayError('다른 사이트의 요청은 허용되지 않습니다.',403)
            length=int(handler.headers.get('Content-Length','0'))
            maximum=3*1024*1024 if action=='attachment-add' else 256000
            if action in {'media-upload', 'voice-feedback-save'}:
                maximum = MEDIA_JSON_MAX_BYTES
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
        if action in {'login','lesson-login'} and handler.command=='POST':
            if action=='lesson-login':
                from .classroom_tls import secure_request
                if not secure_request(handler) and not handler.local_teacher():
                    raise EssayError('수업 입장은 HTTPS 또는 이 PC의 localhost에서 사용해 주세요.',403)
            token,user=(service.lesson_login(payload,handler.client_address[0]) if action=='lesson-login' else service.login(payload))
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
        if action.startswith('direct-migration-'):
            from .direct_migration import local_dispatch
            return local_dispatch(handler,service,user,action,payload)
        query=parse_qs(parsed.query)
        q=lambda key: query.get(key,[''])[0]
        if local_game_content:
            if handler.command == 'GET':
                reads = {
                    'content-library': lambda: service.game_content_library(actor, q('class_id')),
                    'content-sets': lambda: service.game_content_list_sets(actor, q('class_id')),
                    'content-run': lambda: service.game_content_run(actor, q('game_id'), q('class_id')),
                    'content-session': lambda: service.game_content_teacher_session(actor, q('class_id'), q('game_id')),
                }
                if action not in reads:
                    raise EssayError('API를 찾을 수 없습니다.',404)
                handler.json_response(200, reads[action]())
                return True
            if handler.command != 'POST':
                raise EssayError('지원하지 않는 요청입니다.',405)
            writes = {
                'content-sets': lambda: service.game_content_create_set(actor, payload),
                'content-start': lambda: service.game_content_start(actor, payload),
                'content-stop': lambda: service.game_content_stop(actor, payload),
                'content-join': lambda: service.game_content_join(actor, payload),
                'content-answer': lambda: service.game_content_submit_answer(actor, payload),
            }
            if action not in writes:
                raise EssayError('API를 찾을 수 없습니다.',404)
            handler.json_response(200, writes[action]())
            return True
        if handler.command=='GET':
            if action=='offline-key':
                from .classroom_tls import secure_request
                if not secure_request(handler) and not handler.local_teacher():
                    raise EssayError('기기 답안 보관은 HTTPS 또는 이 PC의 localhost에서 사용해 주세요.',403)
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
                'anonymous-compare':lambda:service.anonymous_compare(actor,q('assignment_id')),
                'anonymous-displays':lambda:service.list_anonymous_displays(actor,q('assignment_id') or None),
                'video-activities':lambda:service.list_video_activities(actor),
                'video-activity-detail':lambda:service.video_activity_detail(actor,q('id')),
                'schedules':lambda:service.list_class_schedules(actor,q('class_id') or None),
                'paper-card-session':lambda:service.paper_card_session(actor,q('id')),
                'worksheet-annotations':lambda:service.worksheet_annotations(
                    actor,q('attachment_id'),q('problem_id') or None,q('assignment_id') or None),
                'policy':lambda:service.policy(actor,q('class_id') or None),
                'privacy-requests':lambda:service.privacy_requests(actor),
                'audit':lambda:service.audit(actor),
                'ai-settings':lambda:service.ai_settings(actor),
                'ai-proposals':lambda:service.ai_list(actor,q('assignment_id')),
                'memberships':lambda:service.memberships(actor),
                'archived-classes':lambda:service.archived_classes(actor),
                'teacher-setup':lambda:service.teacher_setup(actor),
                'teacher-readiness':lambda:service.teacher_readiness(actor),
                'class-grants':lambda:service.grants(actor,q('class_id')),
                'processing-permissions':lambda:service.processing_permissions(actor,q('class_id')),
                'lesson-preflight':lambda:service.lesson_preflight(actor,q('class_id')),
                'offline-key':lambda:service.offline_key(actor),
                'curriculum':lambda:service.curriculum_search(actor,q('query'),q('subject'),q('grade_band'),q('release_id'),q('offset') or '0',q('selected')),
                'rubric-templates':lambda:service.rubric_level_templates(),
                'package-export':lambda:service.export_problem_package(actor,q('problem_id')),
                'revision-history':lambda:service.revision_history(actor,q('assignment_id'),q('student_id')),
                'reflections-summary':lambda:service.class_reflections_summary(actor,q('assignment_id')),
                'help-requests':lambda:service.get_help_requests(actor,q('class_id')),
                'my-help-requests':lambda:service.my_help_requests(
                    actor,q('class_id') or None,q('context_type') or None,q('context_id') or None),
                'observations':lambda:service.list_observations(actor,q('class_id'),q('student_id') or None),
                'learning-analysis':lambda:service.learning_analysis(actor,q('class_id')),
                'lesson-templates':lambda:service.list_lesson_templates(actor),
                'lesson-template-detail':lambda:service.get_lesson_template(actor,q('id')),
                'lesson-template-materials':lambda:service.lesson_template_materials(actor,q('id')),
                'lesson-template-revisions':lambda:service.lesson_template_revisions(actor,q('id')),
                'lesson-flow-runs':lambda:service.list_lesson_flow_runs(
                    actor,q('template_id') or None),
                'ai-promise':lambda:service.get_ai_promise(actor,q('class_id')),
                'transcripts':lambda:service.list_transcripts(actor,q('assignment_id'),q('student_id') or None),
                'support-profile':lambda:service.get_support_profile(actor,student_id=q('student_id') or None,class_id=q('class_id') or None),
                'voice-feedback':lambda:service.get_voice_feedback(actor,q('assignment_id'),q('student_id') or None),
                'peer-review-task':lambda:service.get_peer_review_task(actor,q('assignment_id')),
                'peer-reviews-teacher':lambda:service.list_peer_reviews_for_teacher(actor,q('assignment_id'),q('status') or None),
                'peer-reviews-received':lambda:service.get_received_peer_reviews(actor,q('assignment_id')),
                'media-integrity':lambda:service.verify_media_integrity(actor),
                'ocr-available':lambda:{'available':service.is_local_ocr_available(),'engine':'Tesseract (kor)','languages':list(service.get_tesseract_languages())},
                'evidence-search':lambda:service.search_local_evidence(actor,{'query':q('query') or '','class_id':q('class_id') or None,'subject':q('subject') or None}),
                'ai-cost-observability':lambda:service.get_ai_cost_observability(actor,q('class_id') or None),
                'ai-providers':lambda:service.ai_providers_list(actor),
                'ai-provider-test':lambda:service.ai_provider_test_connection(actor,q('provider_id') or 'openai'),
                'portfolio':lambda:service.generate_growth_portfolio(actor,q('class_id'),q('student_id') or (actor['id'] if isinstance(actor,dict) else actor)),
                'school-record-draft':lambda:service.generate_school_record_draft(actor,q('class_id'),q('student_id'),q('subject') or '과학'),
                'education-office-csv-preview':lambda:service.preview_education_office_csv(actor,q('class_id')),
                'retention-policy':lambda:service.get_retention_policy(actor,q('class_id')),
                'retention-delete-preview':lambda:service.preview_retention_deletion(actor,q('class_id')),
                'general-tasks':lambda:service.get_general_tasks(actor,q('class_id') or None,q('status') or None),
                'general-task-records':lambda:service.get_general_task_records(actor,q('task_id')),
                'announcements':lambda:service.get_announcements(actor,q('class_id') or None),
                'announcement-reads':lambda:service.get_announcement_reads(actor,q('announcement_id')),
                'toolkit-state':lambda:service.get_toolkit_state(actor,q('class_id') or None),
                'growth-timeline':lambda:service.get_growth_timeline(
                    actor, q('class_id'), q('student_id') or (actor['id'] if isinstance(actor,dict) else actor),
                    {k: q(k) for k in ('subject', 'source_type', 'evidence_type', 'date_from', 'date_to', 'page', 'limit') if q(k)}
                ),
                'ai-authoring-jobs':lambda:service.ai_authoring_list(actor,int(q('limit') or 20)),
                'ai-authoring-job':lambda:service.ai_authoring_job(actor,q('id') or q('job_id')),
            }
            if action=='education-office-csv-download':
                csv_str=service.export_education_office_csv(actor,q('class_id'))
                data=csv_str.encode('utf-8-sig')
                handler.send_response(200)
                handler.send_header('Content-Type','text/csv; charset=utf-8')
                handler.send_header('Content-Disposition','attachment; filename="education-office-prototype.csv"')
                handler.end_headers()
                handler.wfile.write(data)
                return True
            if action=='media-download':
                data=service.get_answer_media(actor,q('id'),q('assignment_id') or None)
                handler.send_response(200)
                mime=data['mime']
                handler.send_header('Content-Type',mime)
                handler.send_header('Content-Length',str(len(data['content'])))
                safe_raster={'image/png','image/jpeg','image/webp'}
                safe_audio={'audio/webm','audio/wav','audio/ogg','audio/mp4','audio/mpeg','audio/x-wav','video/webm'}
                disposition='inline' if (mime in safe_raster or mime in safe_audio) else 'attachment'
                handler.send_header('Content-Disposition',disposition+"; filename*=UTF-8''"+quote(data['name']))
                handler.send_header('X-Content-Type-Options','nosniff')
                handler.send_header('Content-Security-Policy',"default-src 'none'; sandbox")
                handler.send_header('Cache-Control','private, no-store')
                handler.end_headers();handler.wfile.write(data['content']);return True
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
            if action == 'migration-export':
                package = service.export_migration_package(actor, payload)
                data = json.dumps(package, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
                if len(data) > 8 * 1024 * 1024:
                    raise EssayError('이관 파일이 8MB를 넘습니다. 이관 범위나 기록 수를 나누어 진행해 주세요.', 413)
                handler.send_response(200)
                handler.send_header('Content-Type', 'application/json; charset=utf-8')
                handler.send_header('Content-Disposition', 'attachment; filename="think-grow-migration.json"')
                handler.send_header('Content-Length', str(len(data)))
                handler.send_header('Cache-Control', 'private, no-store')
                handler.send_header('X-Content-Type-Options', 'nosniff')
                handler.end_headers()
                handler.wfile.write(data)
                return True
            writes={
                'class':lambda:service.new_class(actor,payload),
                'class-update':lambda:service.update_class(actor,payload),
                'student':lambda:service.student(actor,payload),
                'problem':lambda:service.problem(actor,payload),
                'curriculum-preview':lambda:service.curriculum_preview(actor,payload),
                'curriculum-import':lambda:service.curriculum_import(actor,payload),
                'curriculum-archive':lambda:service.curriculum_archive(actor,payload),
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
                'anonymous-display-create':lambda:service.create_anonymous_display(actor,payload),
                'anonymous-display-revoke':lambda:service.revoke_anonymous_display(actor,payload),
                'video-activity-save':lambda:service.video_activity_save(actor,payload),
                'video-response-save':lambda:service.video_response_save(actor,payload),
                'worksheet-annotation-save':lambda:service.worksheet_annotation_save(actor,payload),
                'worksheet-annotation-delete':lambda:service.worksheet_annotation_delete(actor,payload),
                'schedule-save':lambda:service.save_class_schedule(actor,payload),
                'schedule-delete':lambda:service.delete_class_schedule(actor,payload),
                'paper-card-session-create':lambda:service.create_paper_card_session(actor,payload),
                'paper-card-resolve':lambda:service.resolve_paper_card(actor,payload),
                'paper-card-confirm':lambda:service.confirm_paper_card(actor,payload),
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
                'class-grant-save':lambda:service.grant_save(actor,payload),
                'processing-save':lambda:service.processing_save(actor,payload),
                'lesson-open':lambda:service.lesson_open(actor,payload),
                'lesson-close':lambda:service.lesson_close(actor,payload),
                'package-preview':lambda:service.import_package_preview(actor,payload.get('package')),
                'package-import':lambda:service.import_problem_package(actor,payload),
                'proxy-answer':lambda:service.submit_proxy_answer(actor,payload),
                'scaffold-view':lambda:service.record_scaffold_view(actor,payload),
                'revision-guidance':lambda:service.save_revision_guidance(actor,payload),
                'revision-submit':lambda:service.submit_revision(actor,payload),
                'self-reflection':lambda:service.submit_self_reflection(actor,payload),
                'help-request':lambda:service.create_help_request(actor,payload),
                'help-request-status':lambda:service.update_help_request_status(actor,payload),
                'observation-create':lambda:service.create_observation(actor,payload),
                'remedial-assign':lambda:service.assign_remedial_task(actor,payload),
                'game-event':lambda:service.log_game_event(actor,payload),
                'game-reflection-assign':lambda:service.assign_game_reflection(actor,payload),
                'lesson-template-clone':lambda:service.clone_lesson_template(actor,payload.get('id')),
                'lesson-template-save':lambda:service.save_lesson_template(actor,payload),
                'lesson-template-share':lambda:service.share_lesson_template(actor,payload),
                'lesson-template-restore':lambda:service.restore_lesson_template(actor,payload),
                'lesson-flow-save':lambda:service.save_lesson_flow(actor,payload),
                'lesson-flow-run':lambda:service.run_lesson_flow(actor,payload),
                'lesson-flow-resume':lambda:service.resume_lesson_flow(actor,payload),
                'ai-promise-save':lambda:service.save_ai_promise(actor,payload),
                'ai-promise-ack':lambda:service.acknowledge_ai_promise(actor,payload),
                'media-upload':lambda:service.upload_answer_media(actor,payload),
                'transcript-save':lambda:service.save_transcript_draft(actor,payload),
                'support-profile-save':lambda:service.save_support_profile(actor,payload),
                'voice-feedback-save':lambda:service.save_voice_feedback(actor,payload),
                'peer-pairs-assign':lambda:service.assign_peer_pairs(actor,payload),
                'peer-review-submit':lambda:service.submit_peer_review(actor,payload),
                'peer-review-moderate':lambda:service.moderate_peer_review(actor,payload),
                'peer-review-report':lambda:service.report_peer_review(actor,payload),
                'ocr-recognize':lambda:service.perform_ocr(actor,payload),
                'evidence-register':lambda:service.register_local_evidence(actor,payload),
                'evidence-revoke':lambda:service.revoke_local_evidence(actor,payload.get('evidence_id')),
                'ai-deliberation-preview':lambda:service.ai_deliberation_preview(actor,payload),
                'ai-deliberation-confirm':lambda:service.ai_confirm_deliberation(actor,payload),
                'ai-batch-propose':lambda:service.ai_batch_propose(actor,payload),
                'portfolio-save':lambda:service.save_growth_portfolio(actor,payload),
                'school-record-save':lambda:service.save_school_record_draft(actor,payload),
                'retention-policy-save':lambda:service.save_retention_policy(actor,payload),
                'retention-policy-confirm':lambda:service.confirm_retention_policy(actor,payload),
                'retention-delete-execute':lambda:service.execute_retention_deletion(actor,payload),
                'general-task-save':lambda:service.save_general_task(actor,payload),
                'general-task-status':lambda:service.set_general_task_status(actor,payload),
                'general-task-complete':lambda:service.complete_general_task(actor,payload),
                'general-task-verify':lambda:service.verify_general_task_record(actor,payload),
                'general-task-revision':lambda:service.request_general_task_revision(actor,payload),
                'general-task-exempt':lambda:service.exempt_general_task_record(actor,payload),
                'general-task-reopen':lambda:service.reopen_general_task_record(actor,payload),
                'announcement-save':lambda:service.save_announcement(actor,payload),
                'announcement-status':lambda:service.set_announcement_status(actor,payload),
                'announcement-acknowledge':lambda:service.acknowledge_announcement(actor,payload),
                'toolkit-timer':lambda:service.toolkit_timer(actor,payload),
                'toolkit-focus':lambda:service.toolkit_focus(actor,payload),
                'toolkit-board':lambda:service.toolkit_board(actor,payload),
                'toolkit-picker':lambda:service.toolkit_picker(actor,payload),
                'ai-authoring-preview':lambda:service.ai_authoring_preview(actor,payload),
                'ai-authoring-generate':lambda:service.ai_authoring_generate(actor,payload),
                'ai-authoring-job-delete':lambda:service.ai_authoring_delete(actor,payload),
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
