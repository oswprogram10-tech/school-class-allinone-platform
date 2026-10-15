"""Comprehensive tests for Think Grow 3.0 Stage 2 features:
W07 (metadata hardening), W08 (dual rubric), W09 (packages), W11 (proxy input),
W15 (scaffolds), W16 (revisions), W18 (self-reflection), W20 (observations),
W21 (analysis), W22 (remedials), W28/29/30 (game security/logs/collaborative goals),
W31 (reflection task), and W32 (lesson templates / AI promise).
"""
import copy
import io
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from 서버 import essay_api
from 서버.essay_service import EssayService, EssayError
from 서버.essay_stage2 import STAGE2_SCHEMA_VERSION, BUILTIN_W32_TEMPLATE
import 서버.start_server as start_server


def create_test_package():
    return {
        'format': 'think-grow-curriculum/v1',
        'release': {
            'title': '초등 과학 증발 검수본',
            'edition': 'TEST-EDITION-1',
            'source_title': '2022 개정 교육부 고시 원문 검수',
            'source_url': 'https://example.org/moe-curriculum',
            'source_file_sha256': 'a' * 64,
            'license_name': '공공누리 제1유형 검수 확인',
            'license_url': 'https://example.org/license',
            'review_note': '교사 직접 원문 대조 완료',
            'review_status': 'reviewed',
            'license_status': 'verified',
            'errata_status': 'errata_checked'
        },
        'standards': [
            {
                'code': '4과01-01',
                'body': '물과 수증기의 상태 변화를 관찰하고 물이 증발할 때의 특징을 설명할 수 있다.',
                'subject': '과학',
                'grade_band': '3~4학년군',
                'content_area': '물질의 상태',
                'source_location': '별책 9 과학과 교육과정 15쪽'
            }
        ]
    }


class EssayStage2Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / 'stage2_test.sqlite3'
        self.service = EssayService(self.db_path)
        essay_api._store = self.service

        # Create teacher, class, and students
        self.teacher = self.service.register_teacher({
            'login': 'teacher-stage2',
            'name': '김선생',
            'password': 'stage2-teacher-password'
        })
        self.cls = self.service.new_class(self.teacher['id'], {'name': '4학년 2반'})
        self.students = [
            self.service.student(self.teacher['id'], {
                'class_id': self.cls['id'],
                'name': f'학생{i+1}',
                'number': str(i+1)
            })
            for i in range(5)
        ]

    def tearDown(self):
        self.temp_dir.cleanup()

    # --------------------------------------------------------------------------
    # W07 Curriculum Status Hardening Tests
    # --------------------------------------------------------------------------
    def test_w07_curriculum_status_metadata_hardening(self):
        pkg = create_test_package()
        validated = self.service.curriculum_package(pkg)
        self.assertEqual(validated['release']['review_status'], 'reviewed')
        self.assertEqual(validated['release']['license_status'], 'verified')
        self.assertEqual(validated['release']['errata_status'], 'errata_checked')

        preview = self.service.curriculum_preview(self.teacher['id'], {'package': pkg})
        self.assertEqual(preview['package']['release']['review_status'], 'reviewed')

        imported = self.service.curriculum_import(self.teacher['id'], {
            'package': preview['package'],
            'preview_hash': preview['preview_hash'],
            'reviewed': True
        })
        self.assertTrue(imported['created'])

    # --------------------------------------------------------------------------
    # W08 Dual Rubric Level Templates & Validation
    # --------------------------------------------------------------------------
    def test_w08_rubric_templates_and_step_scores_validation(self):
        templates = self.service.rubric_level_templates()
        self.assertIn('3_level', templates)
        self.assertIn('4_level', templates)
        self.assertEqual(len(templates['3_level']), 3)
        self.assertEqual(len(templates['4_level']), 4)

        # Valid step scores
        valid_rubrics = [{'label': '이유 설명', 'max_score': 3, 'level_guide': {'0': '미흡', '1': '기본', '3': '심화'}}]
        self.service.validate_rubric_step_scores(valid_rubrics)

        # Invalid step score exceeding max_score
        invalid_rubrics = [{'label': '이유 설명', 'max_score': 2, 'level_guide': {'0': '미흡', '3': '초과점수'}}]
        with self.assertRaises(EssayError) as ctx:
            self.service.validate_rubric_step_scores(invalid_rubrics)
        self.assertIn('초과합니다', str(ctx.exception))

    # --------------------------------------------------------------------------
    # W09 Shared Problem Package Export / Import
    # --------------------------------------------------------------------------
    def test_w09_problem_package_export_and_import_roundtrip(self):
        prob = self.service.problem(self.teacher['id'], {
            'problem': {
                'title': '증발의 까닭 설명하기',
                'subject': '과학',
                'unit': '물질의 상태',
                'body': '햇볕에 둔 물이 줄어든 이유를 쓰세요.',
                'model_answer': '비공개 모범답안',
                'teacher_memo': '비공개 교사 메모'
            },
            'rubrics': [
                {'label': '원인과 결과', 'max_score': 3, 'student_description': '물이 줄어든 까닭을 알기 쉽게 썼나요?'}
            ],
            'learning': {
                'standard_ids': [],
                'review': {'alignment': True, 'language': True, 'evidence': True, 'fairness': True}
            }
        })

        # Export package
        pkg = self.service.export_problem_package(self.teacher['id'], prob['id'])
        self.assertEqual(pkg['format'], 'think-grow-package/v1')
        self.assertEqual(pkg['problem']['title'], '증발의 까닭 설명하기')
        # Crucial security check: model_answer, teacher_memo, and student records are excluded
        self.assertNotIn('model_answer', pkg['problem'])
        self.assertNotIn('teacher_memo', pkg['problem'])
        self.assertIn('manifest', pkg)

        # Other teacher imports package
        other_teacher = self.service.register_teacher({
            'login': 'teacher-other',
            'name': '박선생',
            'password': 'other-teacher-password'
        })

        preview = self.service.import_package_preview(other_teacher['id'], pkg)
        self.assertEqual(preview['title'], '증발의 까닭 설명하기')

        imported_prob = self.service.import_problem_package(other_teacher['id'], {
            'package': pkg,
            'preview_hash': preview['preview_hash'],
            'reviewed': True
        })
        self.assertNotEqual(imported_prob['id'], prob['id'])
        self.assertEqual(imported_prob['author_id'], other_teacher['id'])

    # --------------------------------------------------------------------------
    # W11 Teacher Proxy Input (대리 입력)
    # --------------------------------------------------------------------------
    def test_w11_teacher_proxy_input_preserves_student_identity(self):
        prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '대리 입력 문항', 'subject': '국어', 'body': '질문에 답하세요.'},
            'rubrics': [{'label': '기준1', 'max_score': 2}]
        })
        assign = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': prob['id']
        })

        student = self.students[0]
        # Teacher enters oral/paper response on behalf of student
        res = self.service.submit_proxy_answer(self.teacher['id'], {
            'assignment_id': assign['id'],
            'student_id': student['id'],
            'body': '학생이 종이 활동지에 손으로 쓴 답안 내용입니다.',
            'input_mode': 'proxy_paper'
        })
        self.assertEqual(res['status'], 'submitted')
        self.assertEqual(res['input_mode'], 'proxy_paper')

        # Check in DB
        with self.service.read_connection() as db:
            ver = db.execute('SELECT * FROM answer_versions WHERE answer_id=?', (res['answer_id'],)).fetchone()
            self.assertEqual(ver['input_mode'], 'proxy_paper')
            self.assertEqual(ver['recorder_id'], self.teacher['id'])
            self.assertIsNotNone(ver['transcribed_at'])

            ans = db.execute('SELECT student_id, submission_status FROM answers WHERE id=?', (res['answer_id'],)).fetchone()
            self.assertEqual(ans['student_id'], student['id'])
            self.assertEqual(ans['submission_status'], 'submitted')

    # --------------------------------------------------------------------------
    # W15 Writing Scaffold Tracking (Non-penalizing)
    # --------------------------------------------------------------------------
    def test_w15_writing_scaffold_usage_tracking(self):
        prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '비계 문항', 'subject': '과학', 'body': '현상 설명'},
            'rubrics': [{'label': '기준1', 'max_score': 2}]
        })
        assign = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': prob['id']
        })
        assign_id = assign['id']

        res = self.service.record_scaffold_view(self.students[0]['id'], {
            'assignment_id': assign_id,
            'scaffold_step': 'step1_keywords'
        })
        self.assertEqual(res['status'], 'recorded')

        with self.service.read_connection() as db:
            log = db.execute('SELECT * FROM scaffold_usage_logs WHERE assignment_id=? AND student_id=?',
                             (assign_id, self.students[0]['id'])).fetchone()
            self.assertIsNotNone(log)
            self.assertEqual(log['scaffold_step'], 'step1_keywords')

    # --------------------------------------------------------------------------
    # W16 Revision Guidance & Student Revision Loop
    # --------------------------------------------------------------------------
    def test_w16_revision_feedback_loop_and_history(self):
        prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '고쳐 쓰기 문항', 'subject': '과학', 'body': '현상을 설명하세요.'},
            'rubrics': [{'label': '기준1', 'max_score': 2}]
        })
        assign = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': prob['id']
        })
        student = self.students[0]

        # 1. Initial submission
        v1 = self.service.save(student['id'], {
            'assignment_id': assign['id'],
            'body': '처음 쓴 짧은 답안: 물이 없어졌어요.',
            'expected_version': 0,
            'submit': True
        })
        self.assertEqual(v1['version'], 1)

        # 2. Teacher gives revision guidance (1-2 points, 1 next action)
        guidance = self.service.save_revision_guidance(self.teacher['id'], {
            'assignment_id': assign['id'],
            'student_id': student['id'],
            'revision_points': ['물이 줄어든 까닭을 써 보세요.'],
            'next_action': '증발이라는 말을 넣어 한 문장으로 다시 써 보세요.'
        })
        self.assertEqual(guidance['status'], 'guidance_saved')

        # 3. Student submits revision with reason
        v2 = self.service.submit_revision(student['id'], {
            'assignment_id': assign['id'],
            'body': '고쳐 쓴 답안: 햇볕을 받아 물이 증발하여 공기 중으로 날아갔기 때문입니다.',
            'revision_points_addressed': ['물이 줄어든 까닭을 써 보세요.'],
            'reason': '선생님의 도움말대로 증발이라는 낱말과 까닭을 덧붙였습니다.'
        })
        self.assertEqual(v2['status'], 'resubmitted')
        self.assertEqual(v2['version'], 2)

        # 4. Version history check
        history = self.service.revision_history(self.teacher['id'], assign['id'], student['id'])
        self.assertEqual(len(history['versions']), 2)
        self.assertEqual(len(history['revisions']), 1)
        self.assertEqual(history['revisions'][0]['reason'], '선생님의 도움말대로 증발이라는 낱말과 까닭을 덧붙였습니다.')

    # --------------------------------------------------------------------------
    # W18 Student Self-Reflection (Shapes + Text Traffic Light)
    # --------------------------------------------------------------------------
    def test_w18_student_self_reflection_and_class_summary(self):
        prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '성찰 문항', 'subject': '과학', 'body': '현상 설명'},
            'rubrics': [{'label': '기준1', 'max_score': 2}]
        })
        assign = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': prob['id']
        })
        assign_id = assign['id']

        # Student 0: confident (○)
        self.service.submit_self_reflection(self.students[0]['id'], {
            'assignment_id': assign_id,
            'understanding': 'confident',
            'note': '증발의 뜻을 완벽히 이해했습니다.'
        })
        # Student 1: need_help (□)
        self.service.submit_self_reflection(self.students[1]['id'], {
            'assignment_id': assign_id,
            'understanding': 'need_help',
            'note': '그늘에서도 물이 줄어드는 까닭이 아직 헷갈려요.'
        })

        summary = self.service.class_reflections_summary(self.teacher['id'], assign_id)
        self.assertEqual(summary['confident_count'], 1)
        self.assertEqual(summary['need_help_count'], 1)
        self.assertEqual(summary['confused_count'], 0)
        self.assertEqual(summary['answered_count'], 2)

    # --------------------------------------------------------------------------
    # W20 Observation Notes
    # --------------------------------------------------------------------------
    def test_w20_teacher_observation_notes(self):
        obs = self.service.create_observation(self.teacher['id'], {
            'class_id': self.cls['id'],
            'student_id': self.students[0]['id'],
            'note_text': '창가에 둔 비커의 수위를 자로 측정하고 기록지에 꼼꼼하게 메모함.'
        })
        self.assertEqual(obs['status'], 'created')

        notes = self.service.list_observations(self.teacher['id'], self.cls['id'], self.students[0]['id'])
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]['note_text'], '창가에 둔 비커의 수위를 자로 측정하고 기록지에 꼼꼼하게 메모함.')

    # --------------------------------------------------------------------------
    # W21 Learning Analysis & W22 Remedial Tasks
    # --------------------------------------------------------------------------
    def test_w21_and_w22_learning_analysis_and_remedial_task(self):
        # Trigger learning analysis
        analysis = self.service.learning_analysis(self.teacher['id'], self.cls['id'])
        self.assertIn('today_candidates', analysis)
        self.assertIn('standards_progress', analysis)

        # W22: Assign remedial task
        remedial_prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '기초 보정: 물의 상태 변화', 'subject': '과학', 'body': '기초 문제를 풀어보세요.'},
            'rubrics': [{'label': '기본', 'max_score': 2}]
        })
        res = self.service.assign_remedial_task(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': remedial_prob['id'],
            'student_ids': [self.students[0]['id']]
        })
        self.assertEqual(res['status'], 'assigned')
        self.assertEqual(res['student_count'], 1)

    # --------------------------------------------------------------------------
    # W28 Game Security & Class Validation in start_server
    # --------------------------------------------------------------------------
    def test_w28_game_control_requires_teacher_and_score_requires_student(self):
        # 1. Unauthenticated /api/game/control -> 403
        from test_classroom_server import Handler

        class ServerStub:
            def json_response(self, status, data):
                self.status, self.data = status, data
            def has_session(self, role):
                return False
            def same_origin(self):
                return True

        h = Handler('/api/game/control', {'action': 'start'}, None, 'POST', '127.0.0.1', None, None)
        h.headers['Host'] = 'localhost:8000'
        # Calling start_server POST on /api/game/control without teacher session returns 403
        start_server.ClassroomHTTPHandler.do_POST(h)
        self.assertEqual(h.status, 403)

        # 2. Score submit without student session -> 403
        h_score = Handler('/api/game/score', {'score': 100}, None, 'POST', '127.0.0.1', None, None)
        start_server.ClassroomHTTPHandler.do_POST(h_score)
        self.assertEqual(h_score.status, 403)

    # --------------------------------------------------------------------------
    # W29 Game Rank Hidden by Default & Curriculum Guidance
    # --------------------------------------------------------------------------
    def test_w29_game_status_hides_ranks_by_default_and_provides_guidance(self):
        from test_classroom_server import Handler

        # Simulate game status GET as unauthenticated student
        h = Handler('/api/game/status', {}, None, 'GET', '127.0.0.1', None, None)
        start_server.ClassroomHTTPHandler.do_GET(h)
        self.assertEqual(h.status, 200)

        data = json.loads(h.wfile.getvalue().decode('utf-8'))
        self.assertIn('collaborative_goal', data)
        self.assertIn('curriculum_guidance', data)
        # By default, public leaderboard is empty to prevent competitive anxiety
        self.assertEqual(data['leaderboard'], [])

    # --------------------------------------------------------------------------
    # W30 Game Activity Logs & W31 Post-Game Reflection
    # --------------------------------------------------------------------------
    def test_w30_and_w31_game_activity_logs_and_reflection(self):
        # W30: Server game activity log
        log_res = self.service.log_game_event(self.students[0]['id'], {
            'game_id': 'fraction_blitz',
            'class_id': self.cls['id'],
            'student_id': self.students[0]['id'],
            'event_type': 'round_complete',
            'details': {'score': 85, 'round': 1},
            'sequence': 1
        })
        self.assertEqual(log_res['status'], 'logged')

        # W31: Teacher assigns "생각 한 스푼" reflection
        ref_assign = self.service.assign_game_reflection(self.teacher['id'], {
            'class_id': self.cls['id'],
            'game_id': 'fraction_blitz',
            'title': '생각 한 스푼 — 분수 연산 게임 성찰',
            'prompt': '분수 카드를 빠르게 맞추면서 어떤 규칙을 발견했나요?'
        })
        self.assertEqual(ref_assign['status'], 'assigned')

    # --------------------------------------------------------------------------
    # W32 Lesson Templates & AI Promise
    # --------------------------------------------------------------------------
    def test_w32_builtin_lesson_templates_and_ai_promise(self):
        # 1. Builtin template exists and contains evaporation 3-session content
        templates = self.service.list_lesson_templates(self.teacher['id'])
        self.assertTrue(any(t['id'] == BUILTIN_W32_TEMPLATE['id'] for t in templates))

        detail = self.service.get_lesson_template(self.teacher['id'], BUILTIN_W32_TEMPLATE['id'])
        self.assertEqual(len(detail['sessions']), 3)
        self.assertIn('증발', detail['title'])

        # 2. Clone template
        cloned = self.service.clone_lesson_template(self.teacher['id'], BUILTIN_W32_TEMPLATE['id'])
        self.assertEqual(cloned['status'], 'cloned')

        # 3. AI Promise configuration and acknowledgment
        promise = self.service.get_ai_promise(self.teacher['id'], self.cls['id'])
        self.assertIn('rules', promise)

        save_p = self.service.save_ai_promise(self.teacher['id'], {
            'class_id': self.cls['id'],
            'rules': ['AI의 제안은 참고만 하고 내 말로 직접 씁니다.']
        })
        self.assertEqual(save_p['status'], 'saved')

        ack = self.service.acknowledge_ai_promise(self.students[0]['id'], {
            'class_id': self.cls['id']
        })
        self.assertEqual(ack['status'], 'acknowledged')

        # Verify student check
        student_p = self.service.get_ai_promise(self.students[0]['id'], self.cls['id'])
        self.assertTrue(student_p['acknowledged'])

    # --------------------------------------------------------------------------
    # R01~R12 Hardening & Negative Scenario Regression Tests
    # --------------------------------------------------------------------------
    def test_cross_teacher_export_and_template_isolation(self):
        other_teacher = self.service.register_teacher({
            'login': 'teacher-iso-other',
            'name': '이선생',
            'password': 'test-secure-pass-123'
        })
        other_prob = self.service.problem(other_teacher['id'], {
            'problem': {'title': '타 교사 문제', 'subject': '과학', 'body': '타 교사 비공개 문제'},
            'rubrics': [{'label': '근거', 'max_score': 2}]
        })
        # R01: Trying to export other teacher's problem must raise 403
        with self.assertRaises(EssayError) as ctx:
            self.service.export_problem_package(self.teacher['id'], other_prob['id'])
        self.assertEqual(ctx.exception.status, 403)

        # Clone builtin template as other_teacher (private to other_teacher)
        cloned = self.service.clone_lesson_template(other_teacher['id'], BUILTIN_W32_TEMPLATE['id'])
        # Current teacher accessing other teacher's private cloned template must raise 403
        with self.assertRaises(EssayError) as ctx:
            self.service.get_lesson_template(self.teacher['id'], cloned['id'])
        self.assertEqual(ctx.exception.status, 403)

    def test_game_event_and_score_identity_verification(self):
        other_teacher = self.service.register_teacher({
            'login': 'teacher-game-other',
            'name': '최선생',
            'password': 'test-secure-pass-123'
        })
        other_cls = self.service.new_class(other_teacher['id'], {'name': '다른 반'})
        other_stu = self.service.student(other_teacher['id'], {'class_id': other_cls['id'], 'name': '다른학생', 'number': '1'})

        # R02: Student in cls cannot log event with another class or student
        with self.assertRaises(EssayError) as ctx:
            self.service.log_game_event(self.students[0]['id'], {
                'game_id': 'fraction_blitz',
                'class_id': other_cls['id'],
                'student_id': other_stu['id'],
                'event_type': 'round_complete',
                'details': {'score': 9999}
            })
        self.assertEqual(ctx.exception.status, 403)

    def test_revision_and_proxy_input_safeguards(self):
        prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '재제출 테스트 문항', 'subject': '과학', 'body': '관찰 사실을 쓰세요.', 'char_limit': 15},
            'rubrics': [{'label': '관찰', 'max_score': 2}]
        })
        assign = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': prob['id']
        })
        sid = self.students[0]['id']
        # Initial submission
        first = self.service.save(sid, {'assignment_id': assign['id'], 'body': '처음 답안', 'expected_version': 0, 'submit': True})
        version = self.service.detail(sid, assign['id'])['version']
        graded = self.service.grade(self.teacher['id'], {
            'answer_version_id': version['id'],
            'scores': {prob['rubrics'][0]['id']: 1},
            'feedback': '더 보완해 보세요.',
            'confirm': True
        })
        self.service.publish(self.teacher['id'], {'grading_id': graded['id']})

        # Revision attempted without resubmission permission -> 403
        with self.assertRaises(EssayError) as ctx:
            self.service.submit_revision(sid, {
                'assignment_id': assign['id'],
                'body': '허가 없는 수정',
                'reason': '그냥 수정'
            })
        self.assertEqual(ctx.exception.status, 403)

        # Grant resubmission exception
        with self.service.connection() as db:
            db.execute('INSERT OR REPLACE INTO essay_exceptions(assignment_id, student_id, allow_resubmission) VALUES (?,?,1)', (assign['id'], sid))

        # Revision exceeding char_limit (15 chars) -> 400
        with self.assertRaises(EssayError) as ctx:
            self.service.submit_revision(sid, {
                'assignment_id': assign['id'],
                'body': '이 문장은 15자를 훨씬 초과하는 긴 답안입니다.',
                'reason': '초과 답안'
            })
        self.assertEqual(ctx.exception.status, 400)

        # Valid revision succeeds
        rev_res = self.service.submit_revision(sid, {
            'assignment_id': assign['id'],
            'body': '고친 답안입니다',
            'reason': '선생님 피드백 반영'
        })
        self.assertEqual(rev_res['status'], 'resubmitted')

        # Verify answers table status transitioned to 'ungraded'
        with self.service.read_connection() as db:
            ans_row = db.execute('SELECT grading_status FROM answers WHERE id=?', (first['answer_id'],)).fetchone()
            self.assertEqual(ans_row['grading_status'], 'ungraded')

        # Replay without new grant must raise 403 (allow_resubmission was consumed)
        with self.assertRaises(EssayError) as ctx:
            self.service.submit_revision(sid, {
                'assignment_id': assign['id'],
                'body': '재전송 시도',
                'reason': '리플레이'
            })
        self.assertEqual(ctx.exception.status, 403)

    def test_remedial_task_isolation(self):
        prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '개별 보정 과제', 'subject': '과학', 'body': '보정 탐구'},
            'rubrics': [{'label': '탐구', 'max_score': 2}]
        })
        target_sid = self.students[0]['id']
        non_target_sid = self.students[1]['id']

        remedial = self.service.assign_remedial_task(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': prob['id'],
            'student_ids': [target_sid]
        })
        self.assertEqual(remedial['student_count'], 1)

        # Verify target student sees it
        target_assignments = self.service.assignments(target_sid)
        self.assertTrue(any(a['id'] == remedial['assignment_id'] for a in target_assignments))

        # Verify non-target student DOES NOT see it
        non_target_assignments = self.service.assignments(non_target_sid)
        self.assertFalse(any(a['id'] == remedial['assignment_id'] for a in non_target_assignments))

    def test_reflection_and_scaffold_scoping_and_deduplication(self):
        prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '성찰 테스트 문항', 'subject': '과학', 'body': '문제'},
            'rubrics': [{'label': '이유', 'max_score': 2}]
        })
        assign = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': prob['id']
        })
        sid = self.students[0]['id']

        # Foreign student from another class cannot record scaffold or reflection
        other_teacher = self.service.register_teacher({'login': 't-refl-other', 'name': '송선생', 'password': 'test-secure-pass-123'})
        other_cls = self.service.new_class(other_teacher['id'], {'name': '송반'})
        other_stu = self.service.student(other_teacher['id'], {'class_id': other_cls['id'], 'name': '송학생', 'number': '1'})

        with self.assertRaises(EssayError) as ctx:
            self.service.submit_self_reflection(other_stu['id'], {
                'assignment_id': assign['id'],
                'understanding': 'confident',
                'note': '외부 학생 성찰'
            })
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(EssayError) as ctx:
            self.service.record_scaffold_view(other_stu['id'], {
                'assignment_id': assign['id'],
                'scaffold_step': 'step1'
            })
        self.assertEqual(ctx.exception.status, 403)

        # Observation for foreign student in own class is rejected (404)
        with self.assertRaises(EssayError) as ctx:
            self.service.create_observation(self.teacher['id'], {
                'class_id': self.cls['id'],
                'student_id': other_stu['id'],
                'note_text': '타 학급 학생 관찰 기록'
            })
        self.assertEqual(ctx.exception.status, 404)

        # Student records two reflections sequentially
        self.service.submit_self_reflection(sid, {
            'assignment_id': assign['id'],
            'understanding': 'need_help',
            'note': '1차 성찰: 도움 필요'
        })
        self.service.submit_self_reflection(sid, {
            'assignment_id': assign['id'],
            'understanding': 'confident',
            'note': '2차 성찰: 이제 스스로 가능'
        })

        # Summary must deduplicate to only the latest reflection
        summary = self.service.class_reflections_summary(self.teacher['id'], assign['id'])
        self.assertEqual(summary['total_students'], 5)
        self.assertEqual(summary['answered_count'], 1)
        self.assertEqual(summary['unanswered_count'], 4)
        self.assertEqual(summary['need_help_count'], 0)
        self.assertEqual(summary['confident_count'], 1)

        # detail() must include the latest reflection
        detail = self.service.detail(sid, assign['id'])
        self.assertIsNotNone(detail.get('reflection'))
        self.assertEqual(detail['reflection']['understanding'], 'confident')
        self.assertEqual(detail['reflection']['note'], '2차 성찰: 이제 스스로 가능')

    def test_problem_package_integrity_and_review_requirement(self):
        prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '무결성 테스트 문항', 'subject': '과학', 'body': '본문'},
            'rubrics': [{'label': '루브릭', 'max_score': 2}]
        })
        pkg = self.service.export_problem_package(self.teacher['id'], prob['id'])

        other_teacher = self.service.register_teacher({'login': 't-pkg-other', 'name': '오선생', 'password': 'test-secure-pass-123'})

        # Tampered title without updating manifest.sha256 -> 400
        tampered_pkg = copy.deepcopy(pkg)
        tampered_pkg['problem']['title'] = '변조된 문항 제목'
        with self.assertRaises(EssayError) as ctx:
            self.service.import_package_preview(other_teacher['id'], tampered_pkg)
        self.assertEqual(ctx.exception.status, 400)

        # Untampered preview succeeds
        preview = self.service.import_package_preview(other_teacher['id'], pkg)
        self.assertEqual(preview['title'], '무결성 테스트 문항')

        # Importing without reviewed=True must raise 400
        with self.assertRaises(EssayError) as ctx:
            self.service.import_problem_package(other_teacher['id'], {
                'package': pkg,
                'preview_hash': preview['preview_hash'],
                'reviewed': False
            })
        self.assertEqual(ctx.exception.status, 400)

    def test_learning_analysis_curriculum_scoping(self):
        other_teacher = self.service.register_teacher({'login': 't-cur-other', 'name': '한선생', 'password': 'test-secure-pass-123'})
        foreign_pkg = {
            'format': 'think-grow-curriculum/v1',
            'release': {
                'title': '타 교사 전용 교육과정', 'edition': 'PRIVATE-1',
                'source_title': '비공개 출처', 'source_url': 'https://example.org/source',
                'source_file_sha256': 'b' * 64, 'license_name': '비공개',
                'license_url': 'https://example.org/license', 'review_note': '타 교사 검수',
                'review_status': 'reviewed', 'license_status': 'verified', 'errata_status': 'errata_checked'
            },
            'standards': [{
                'code': 'OTHER-STD-999', 'body': '타 교사 기준', 'subject': '과학',
                'grade_band': '3~4학년군', 'content_area': '물질', 'source_location': '1쪽'
            }]
        }
        prev = self.service.curriculum_preview(other_teacher['id'], {'package': foreign_pkg})
        self.service.curriculum_import(other_teacher['id'], {
            'package': prev['package'],
            'preview_hash': prev['preview_hash'],
            'reviewed': True
        })

        analysis = self.service.learning_analysis(self.teacher['id'], self.cls['id'])
        self.assertFalse(any(s['code'] == 'OTHER-STD-999' for s in analysis.get('standards_progress', [])))

    def test_w15_scaffold_save_reopen_and_approval_states(self):
        # 1. Setup curriculum release & standards
        pkg = create_test_package()
        prev = self.service.curriculum_preview(self.teacher['id'], {'package': pkg})
        imported = self.service.curriculum_import(self.teacher['id'], {
            'package': prev['package'],
            'preview_hash': prev['preview_hash'],
            'reviewed': True
        })
        std = self.service.curriculum_search(self.teacher['id'], release_id=imported['id'])['standards'][0]

        # 2. Save problem with scaffold but approved=False
        prob_payload = {
            'problem': {'title': '증발 탐구 비계 문항', 'subject': '과학', 'body': '물이 줄어든 까닭을 설명해 보세요.'},
            'rubrics': [{'label': '과학적 근거', 'max_score': 2, 'student_description': '관찰 사실을 근거로 썼는지'}],
            'learning': {
                'standard_ids': [std['id']],
                'review': {'alignment': True, 'language': True, 'evidence': True, 'fairness': True},
                'scaffold': {
                    'keywords': ['증발', '수증기', '공기 중'],
                    'graphic_organizer': '[관찰 사실] -> [변화 까닭] -> [결론]',
                    'sentence_starters': ['물이 줄어든 까닭은...', '왜냐하면 물이...'],
                    'approved': False,
                    'teacher_memo': '지도 시 3단계를 순서대로 안내할 것'
                }
            }
        }
        created = self.service.problem(self.teacher['id'], prob_payload)

        # Teacher view reopens scaffold intact including approved=False and teacher_memo
        with self.service.read_connection() as db:
            teacher_view = self.service.problem_data(db, created['id'])
        sc_teacher = teacher_view['learning']['scaffold']
        self.assertEqual(sc_teacher['keywords'], ['증발', '수증기', '공기 중'])
        self.assertEqual(sc_teacher['graphic_organizer'], '[관찰 사실] -> [변화 까닭] -> [결론]')
        self.assertEqual(sc_teacher['sentence_starters'], ['물이 줄어든 까닭은...', '왜냐하면 물이...'])
        self.assertFalse(sc_teacher['approved'])
        self.assertEqual(sc_teacher.get('teacher_memo'), '지도 시 3단계를 순서대로 안내할 것')

        # Assign to class
        assign1 = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': created['id']
        })

        # Student view: scaffold must NOT be exposed when approved=False
        stu_id = self.students[0]['id']
        stu_detail1 = self.service.detail(stu_id, assign1['id'])
        self.assertNotIn('scaffold', stu_detail1['problem'].get('learning', {}))

        # 3. Update problem: approved=True
        prob_payload_approved = copy.deepcopy(prob_payload)
        prob_payload_approved['problem']['id'] = created['id']
        prob_payload_approved['learning']['scaffold']['approved'] = True
        updated = self.service.problem(self.teacher['id'], prob_payload_approved)

        # Assign updated problem as assign2
        assign2 = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': updated['id']
        })

        # Student view of assign2: scaffold IS exposed, but only student-facing fields
        stu_detail2 = self.service.detail(stu_id, assign2['id'])
        stu_scaffold = stu_detail2['problem']['learning']['scaffold']
        self.assertEqual(stu_scaffold['keywords'], ['증발', '수증기', '공기 중'])
        self.assertEqual(stu_scaffold['graphic_organizer'], '[관찰 사실] -> [변화 까닭] -> [결론]')
        self.assertEqual(stu_scaffold['sentence_starters'], ['물이 줄어든 까닭은...', '왜냐하면 물이...'])
        # Must NOT expose approved or teacher_memo to student
        self.assertNotIn('approved', stu_scaffold)
        self.assertNotIn('teacher_memo', stu_scaffold)

        # 4. Snapshot immutability: assign1 snapshot must still NOT expose scaffold to student
        stu_detail1_after = self.service.detail(stu_id, assign1['id'])
        self.assertNotIn('scaffold', stu_detail1_after['problem'].get('learning', {}))

        # 5. Scaffold-free problem compatibility
        prob_no_scaffold = {
            'problem': {'title': '비계 없는 일반 문항', 'subject': '과학', 'body': '자유롭게 서술하세요.'},
            'rubrics': [{'label': '창의성', 'max_score': 2, 'student_description': '내 생각을 창의적으로 표현했는지'}],
            'learning': {
                'standard_ids': [std['id']],
                'review': {'alignment': True, 'language': True, 'evidence': True, 'fairness': True}
            }
        }
        created_no_sc = self.service.problem(self.teacher['id'], prob_no_scaffold)
        with self.service.read_connection() as db:
            prob_data = self.service.problem_data(db, created_no_sc['id'])
        self.assertNotIn('scaffold', prob_data['learning'])
        assign_no_sc = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': created_no_sc['id']
        })
        stu_no_sc = self.service.detail(stu_id, assign_no_sc['id'])
        self.assertNotIn('scaffold', stu_no_sc['problem']['learning'])

        # 6. Strict boolean validation on approved field: strings, numbers, None must be rejected (HTTP 400)
        for invalid_val in ['false', 'true', 0, 1, '0', '1', None]:
            invalid_payload = copy.deepcopy(prob_payload)
            invalid_payload['problem'].pop('id', None)
            invalid_payload['learning']['scaffold']['approved'] = invalid_val
            with self.assertRaises(EssayError) as ctx:
                self.service.problem(self.teacher['id'], invalid_payload)
            self.assertEqual(ctx.exception.status, 400)

    def test_remedial_task_requires_learning_review_and_strict_validation(self):
        # 1. Setup curriculum standard
        pkg = create_test_package()
        prev = self.service.curriculum_preview(self.teacher['id'], {'package': pkg})
        imported = self.service.curriculum_import(self.teacher['id'], {
            'package': prev['package'],
            'preview_hash': prev['preview_hash'],
            'reviewed': True
        })
        std = self.service.curriculum_search(self.teacher['id'], release_id=imported['id'])['standards'][0]

        # 2. Create problem with unreviewed learning spec (review flags False)
        unreviewed_prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '미검토 보정 문항', 'subject': '과학', 'body': '보정 탐구 문항입니다.'},
            'rubrics': [{'label': '탐구력', 'max_score': 2, 'student_description': '탐구 과정을 썼는지'}],
            'learning': {
                'standard_ids': [std['id']],
                'review': {'alignment': False, 'language': False, 'evidence': False, 'fairness': False}
            }
        })

        # Calling assign_remedial_task on unreviewed problem must fail with 409
        with self.assertRaises(EssayError) as ctx:
            self.service.assign_remedial_task(self.teacher['id'], {
                'class_id': self.cls['id'],
                'problem_id': unreviewed_prob['id'],
                'student_ids': [self.students[0]['id']]
            })
        self.assertEqual(ctx.exception.status, 409)

        # Verify zero assignments created in database
        with self.service.read_connection() as db:
            count = db.execute("SELECT count(*) as c FROM assignments WHERE problem_id=?", (unreviewed_prob['id'],)).fetchone()['c']
            self.assertEqual(count, 0)

        # 3. Create fully reviewed problem
        reviewed_prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '검토 완료 보정 문항', 'subject': '과학', 'body': '보정 탐구 문항입니다.'},
            'rubrics': [{'label': '탐구력', 'max_score': 2, 'student_description': '탐구 과정을 썼는지'}],
            'learning': {
                'standard_ids': [std['id']],
                'review': {'alignment': True, 'language': True, 'evidence': True, 'fairness': True}
            }
        })

        # 4. Strict student validation: mixed list with foreign student ID -> 400 rejection & zero partial assignments
        other_teacher = self.service.register_teacher({'login': 't-rem-other', 'name': '배선생', 'password': 'test-secure-pass-123'})
        other_cls = self.service.new_class(other_teacher['id'], {'name': '타 학급'})
        other_stu = self.service.student(other_teacher['id'], {'class_id': other_cls['id'], 'name': '타학생', 'number': '1'})

        valid_sid = self.students[0]['id']
        invalid_sid = other_stu['id']

        with self.assertRaises(EssayError) as ctx:
            self.service.assign_remedial_task(self.teacher['id'], {
                'class_id': self.cls['id'],
                'problem_id': reviewed_prob['id'],
                'student_ids': [valid_sid, invalid_sid]
            })
        self.assertEqual(ctx.exception.status, 400)

        # Atomic rollback verification: valid_sid must NOT have any partial assignment created
        with self.service.read_connection() as db:
            count = db.execute("SELECT count(*) as c FROM assignments WHERE problem_id=?", (reviewed_prob['id'],)).fetchone()['c']
            self.assertEqual(count, 0)

        # 5. Deduplication: duplicate student IDs in input list
        res_dedup = self.service.assign_remedial_task(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': reviewed_prob['id'],
            'student_ids': [valid_sid, valid_sid, self.students[1]['id'], self.students[1]['id']]
        })
        self.assertEqual(res_dedup['student_count'], 2)

        # Verify only 2 assignments were created in database
        with self.service.read_connection() as db:
            rows = db.execute("SELECT student_id FROM assignments WHERE problem_id=?", (reviewed_prob['id'],)).fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(set(r['student_id'] for r in rows), {valid_sid, self.students[1]['id']})

        # 6. Idempotent assignment reuse on repeat call
        res_repeat = self.service.assign_remedial_task(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': reviewed_prob['id'],
            'student_ids': [valid_sid, self.students[1]['id']]
        })
        self.assertEqual(res_repeat['student_count'], 2)
        with self.service.read_connection() as db:
            rows_after = db.execute("SELECT student_id FROM assignments WHERE problem_id=?", (reviewed_prob['id'],)).fetchall()
            self.assertEqual(len(rows_after), 2)

    def test_learning_analysis_considers_only_latest_reflection(self):
        prob = self.service.problem(self.teacher['id'], {
            'problem': {'title': '성찰 분석 문항', 'subject': '과학', 'body': '탐구 내용을 서술하세요.'},
            'rubrics': [{'label': '개념 이해', 'max_score': 2}]
        })
        assign = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': prob['id']
        })
        s0 = self.students[0]['id']
        s1 = self.students[1]['id']

        # Initial submissions for s0 and s1
        self.service.save(s0, {'assignment_id': assign['id'], 'body': 's0 첫 답안', 'expected_version': 0, 'submit': True})
        self.service.save(s1, {'assignment_id': assign['id'], 'body': 's1 첫 답안', 'expected_version': 0, 'submit': True})

        # s0 submits initial reflection: need_help (□)
        self.service.submit_self_reflection(s0, {
            'assignment_id': assign['id'],
            'understanding': 'need_help',
            'note': '이 부분이 아직 어려워요.'
        })

        # s1 submits reflection: confident (○)
        self.service.submit_self_reflection(s1, {
            'assignment_id': assign['id'],
            'understanding': 'confident',
            'note': '스스로 잘 설명할 수 있어요.'
        })

        # Check learning analysis: s0 is in today_candidates, s1 is not
        analysis1 = self.service.learning_analysis(self.teacher['id'], self.cls['id'])
        candidates1 = analysis1['today_candidates']
        self.assertTrue(any(c['student_id'] == s0 for c in candidates1))
        self.assertFalse(any(c['student_id'] == s1 for c in candidates1))

        # Teacher grades s0 and allows revision
        v0 = self.service.detail(s0, assign['id'])['version']
        graded = self.service.grade(self.teacher['id'], {
            'answer_version_id': v0['id'],
            'scores': {prob['rubrics'][0]['id']: 1},
            'feedback': '근거를 보완해 보세요.',
            'confirm': True
        })
        self.service.publish(self.teacher['id'], {'grading_id': graded['id']})

        # Teacher gives revision guidance, which sets submission_status='revision_allowed' and allow_resubmission=1
        self.service.save_revision_guidance(self.teacher['id'], {
            'assignment_id': assign['id'],
            'student_id': s0,
            'revision_points': ['관찰 근거 추가'],
            'next_action': '수정 답안 작성'
        })

        # s0 submits revision (v2)
        rev_res = self.service.submit_revision(s0, {
            'assignment_id': assign['id'],
            'body': 's0 고친 답안입니다. 관찰 사실을 더 명확히 썼습니다.',
            'reason': '피드백 반영'
        })
        self.assertEqual(rev_res['status'], 'resubmitted')

        # s0 submits 2nd reflection for version 2: now confident (○)
        self.service.submit_self_reflection(s0, {
            'assignment_id': assign['id'],
            'understanding': 'confident',
            'note': '고쳐 쓴 뒤 스스로 해결했습니다.'
        })

        # s1 submits second reflection: now need_help (□)
        self.service.submit_self_reflection(s1, {
            'assignment_id': assign['id'],
            'understanding': 'need_help',
            'note': '다시 생각해 보니 조금 헷갈려요.'
        })

        # Verify learning analysis:
        # s0's LATEST reflection is 'confident', so s0 must NOT appear due to help_request (nor due to revision since resubmission_complete / latest confident)
        # Note: s1's LATEST reflection is 'need_help', so s1 MUST appear
        analysis2 = self.service.learning_analysis(self.teacher['id'], self.cls['id'])
        help_candidate_ids = [c['student_id'] for c in analysis2['today_candidates'] if '학생 도움 요청' in c['reason']]
        self.assertNotIn(s0, help_candidate_ids)
        self.assertIn(s1, help_candidate_ids)

        # Verify historical reflection records were NOT deleted
        with self.service.read_connection() as db:
            s0_reflections = db.execute(
                "SELECT version_id, understanding, note FROM self_reflections WHERE assignment_id=? AND student_id=? ORDER BY version_id ASC",
                (assign['id'], s0)
            ).fetchall()
            self.assertEqual(len(s0_reflections), 2)
            self.assertEqual(s0_reflections[0]['understanding'], 'need_help')
            self.assertEqual(s0_reflections[1]['understanding'], 'confident')

        # Foreign student from other class submitting need_help must NOT appear in this class analysis
        other_teacher = self.service.register_teacher({'login': 't-refl-other2', 'name': '조선생', 'password': 'test-secure-pass-123'})
        other_cls = self.service.new_class(other_teacher['id'], {'name': '조반'})
        other_stu = self.service.student(other_teacher['id'], {'class_id': other_cls['id'], 'name': '조학생', 'number': '1'})
        other_prob = self.service.problem(other_teacher['id'], {
            'problem': {'title': '조반 문항', 'subject': '과학', 'body': '본문'},
            'rubrics': [{'label': '기준', 'max_score': 2}]
        })
        other_assign = self.service.assignment(other_teacher['id'], {'class_id': other_cls['id'], 'problem_id': other_prob['id']})
        self.service.submit_self_reflection(other_stu['id'], {
            'assignment_id': other_assign['id'],
            'understanding': 'need_help',
            'note': '조반 학생 도움 필요'
        })

        analysis3 = self.service.learning_analysis(self.teacher['id'], self.cls['id'])
        all_candidate_ids = [c['student_id'] for c in analysis3['today_candidates']]
        self.assertNotIn(other_stu['id'], all_candidate_ids)


if __name__ == '__main__':
    unittest.main()
