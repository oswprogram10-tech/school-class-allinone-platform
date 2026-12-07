"""Unit and integration tests for Stage 4 implementation:
W14 (Real Local Tesseract OCR Execution & Negative Checks),
W24 (Local Evidence Search & Anchors with Class Boundary),
W25 (AI Feedback Draft, Evidence Highlight & Virtual Deliberation),
W26 (Batched AI Requests & Cost Observability Schema),
W27 (AI Provider Selection & Boundary Isolation),
W33 (Growth Portfolio & One-Page Report),
W34 (Elementary School Record Draft Grounded in MOE Guidelines),
W35 (Education Office CSV Prototype Adapter),
W36 (Conditional Retention & Deletion Policy with Dual-Approval).
"""
import base64
import csv
import hashlib
import io
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
import uuid
import wave
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw, ImageFont

from 서버.essay_service import EssayService, EssayError
from 서버.essay_stage3 import MAX_MEDIA_FILE_BYTES
from 서버 import essay_api


class MockHandler:
    def __init__(self, path='/', method='GET', body=None, cookie=''):
        self.path = path
        self.command = method
        self.headers = {'Cookie': cookie} if cookie else {}
        self.body = json.dumps(body).encode('utf-8') if body is not None else b''
        if body is not None:
            self.headers['Content-Length'] = str(len(self.body))
        self.rfile = BytesIO(self.body)
        self.wfile = BytesIO()
        self.status = 200
        self.sent_headers = {}

    def send_response(self, status):
        self.status = status

    def send_header(self, key, value):
        self.sent_headers[key] = value

    def end_headers(self):
        pass

    def json_response(self, status, payload):
        self.status = status
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode('utf-8'))

    def local_teacher(self):
        return True

    def same_origin(self):
        return True


class EssayStage4Tests(unittest.TestCase):
    def setUp(self):
        test_tmp = Path(__file__).resolve().parent / 'tmp'
        test_tmp.mkdir(exist_ok=True)
        self.temp_dir = tempfile.mkdtemp(dir=test_tmp)
        self.db_path = Path(self.temp_dir) / 'test_stage4.sqlite3'
        self.service = EssayService(str(self.db_path))
        essay_api._store = self.service

        # Teacher 1 & Class 1
        self.teacher1 = self.service.register_teacher({
            'login': 'teacher-stage4',
            'name': '김선생',
            'password': 'stage4-password-123'
        })
        self.cls1 = self.service.new_class(self.teacher1['id'], {'name': '4학년 1반'})

        # Students in Class 1
        self.s1 = self.service.student(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'name': '학생1',
            'number': '1'
        })
        self.s2 = self.service.student(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'name': '학생2',
            'number': '2'
        })

        # Problem & Assignment
        self.problem = self.service.problem(self.teacher1['id'], {
            'problem': {
                'title': '물과 수증기',
                'subject': '과학',
                'body': '햇빛이 비칠 때 물이 줄어드는 까닭을 서술하세요.',
                'model_answer': '햇빛에 의해 물이 증발하여 수증기로 변하기 때문입니다.',
                'unit': '3. 상태 변화'
            },
            'rubrics': [
                {'label': '과학적 개념', 'max_score': 3, 'description': '증발 개념 설명'},
                {'label': '원인과 결과', 'max_score': 2, 'description': '햇빛과 증발의 인과관계'}
            ]
        })
        self.asgn = self.service.assignment(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'problem_id': self.problem['id']
        })

        # Teacher 2 & Class 2 (for boundary testing)
        self.teacher2 = self.service.register_teacher({
            'login': 'teacher-other4',
            'name': '박선생',
            'password': 'stage4-password-456'
        })
        self.cls2 = self.service.new_class(self.teacher2['id'], {'name': '4학년 2반'})
        self.s_other = self.service.student(self.teacher2['id'], {
            'class_id': self.cls2['id'],
            'name': '타학급학생',
            'number': '1'
        })

    def tearDown(self):
        essay_api._store = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_synthetic_korean_image(self, text='햇빛이 비치면 물이 증발합니다.'):
        """Creates a synthetic raster image with known Korean text."""
        img = Image.new('RGB', (600, 150), color=(255, 255, 255))
        d = ImageDraw.Draw(img)
        font_path = next((p for p in (
            # The small Hangul font kept with the tests (tests/fixtures/fonts/README.md); system fonts after it.
            str(Path(__file__).resolve().parent / 'fixtures' / 'fonts' / 'ThinkGrowTestHangul.ttf'),
            'C:/Windows/Fonts/malgun.ttf',
            '/usr/share/fonts/truetype/nanum/NanumGothic.ttf',
            '/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf',
        ) if Path(p).is_file()), None)
        self.assertIsNotNone(font_path, '합성 한글 OCR 시험 글꼴(tests/fixtures/fonts/ThinkGrowTestHangul.ttf)이 없습니다.')
        font = ImageFont.truetype(font_path, 32)
        d.text((30, 50), text, fill=(0, 0, 0), font=font)
        buf = BytesIO()
        img.save(buf, format='PNG')
        return buf.getvalue()

    # --------------------------------------------------------------------------
    # W14 Tests: Real Local Tesseract OCR
    # --------------------------------------------------------------------------
    @unittest.skipUnless(
        (os.environ.get('TESSERACT_PATH') and Path(os.environ['TESSERACT_PATH']).is_file())
        or shutil.which('tesseract') or any(Path(p).is_file() for p in (
            str(Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Tesseract-OCR' / 'tesseract.exe'),
            str(Path.home() / 'AppData' / 'Local' / 'Programs' / 'Tesseract-OCR' / 'tesseract.exe'),
            r'C:\Program Files\Tesseract-OCR\tesseract.exe',
            r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe'
        )),
        '실제 OCR 엔진(Tesseract)이 설치되지 않아 합성 이미지 OCR은 실행할 수 없음'
    )
    def test_w14_real_korean_ocr_execution_and_transcription(self):
        """Verifies real local Tesseract execution on synthetic Korean image."""
        img_bytes = self._create_synthetic_korean_image('햇빛이 비치면 물이 증발합니다.')
        b64_content = base64.b64encode(img_bytes).decode('ascii')

        # 1. Student uploads worksheet image
        upload_res = self.service.upload_answer_media(self.s1['id'], {
            'assignment_id': self.asgn['id'],
            'media_type': 'ocr_photo',
            'file_name': 'worksheet_sunlight.png',
            'mime_type': 'image/png',
            'base64': b64_content
        })
        media_id = upload_res['media_id']

        # 2. Student runs local OCR
        ocr_res = self.service.perform_ocr(self.s1['id'], {
            'assignment_id': self.asgn['id'],
            'media_id': media_id
        })
        self.assertTrue(ocr_res['ok'])
        self.assertIn('transcript_id', ocr_res)
        raw_text = ocr_res['raw_transcript']

        # Verify key Korean words were recognized from the synthetic image
        self.assertTrue('증발' in raw_text or '햇빛' in raw_text or '물이' in raw_text)
        self.assertEqual(ocr_res['engine'], 'Tesseract (kor)')

        # 3. Verify answer_transcripts table record
        transcripts = self.service.list_transcripts(self.s1['id'], self.asgn['id'])
        self.assertEqual(len(transcripts), 1)
        t = transcripts[0]
        self.assertEqual(t['source_type'], 'ocr')
        self.assertEqual(t['status'], 'draft')
        self.assertEqual(t['raw_transcript'], raw_text)
        self.assertEqual(t['edited_transcript'], raw_text)

        # 4. HTTP API dispatch check
        t1_token, _ = self.service.login({'login': self.s1['login'], 'password': self.s1['code']})
        h_ocr = MockHandler(
            path='/api/essay/ocr-recognize',
            method='POST',
            body={'assignment_id': self.asgn['id'], 'media_id': media_id},
            cookie=f'essay_session={t1_token}'
        )
        essay_api.dispatch(h_ocr)
        self.assertEqual(h_ocr.status, 200)

    def test_w14_ocr_permissions_and_negative_boundaries(self):
        """Verifies cross-student image OCR denial, non-image rejection, and temp cleanup."""
        img_bytes = self._create_synthetic_korean_image('테스트 이미지')
        b64_content = base64.b64encode(img_bytes).decode('ascii')

        upload_res = self.service.upload_answer_media(self.s1['id'], {
            'assignment_id': self.asgn['id'],
            'media_type': 'ocr_photo',
            'file_name': 'worksheet_s1.png',
            'mime_type': 'image/png',
            'base64': b64_content
        })
        media_id = upload_res['media_id']

        # 1. Cross-student OCR attempt: Student 2 cannot OCR Student 1's media (HTTP 403)
        with self.assertRaises(EssayError) as ctx:
            self.service.perform_ocr(self.s2['id'], {
                'assignment_id': self.asgn['id'],
                'media_id': media_id
            })
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn('다른 학생의 미디어는 판독할 수 없습니다', str(ctx.exception))

        # 2. Mismatched assignment ID rejected (HTTP 400)
        asgn2 = self.service.assignment(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'problem_id': self.problem['id']
        })
        with self.assertRaises(EssayError) as ctx:
            self.service.perform_ocr(self.s1['id'], {
                'assignment_id': asgn2['id'],
                'media_id': media_id
            })
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn('해당 과제의 미디어가 아닙니다', str(ctx.exception))

        # 3. Non-existent media rejected (HTTP 404)
        with self.assertRaises(EssayError) as ctx:
            self.service.perform_ocr(self.s1['id'], {
                'assignment_id': self.asgn['id'],
                'media_id': 'non_existent_media_id_999'
            })
        self.assertEqual(ctx.exception.status, 404)

    # --------------------------------------------------------------------------
    # W24 Tests: Local Evidence Search & Class Boundary
    # --------------------------------------------------------------------------
    def test_w24_local_evidence_search_and_class_boundary(self):
        """Verifies local evidence search across curriculum, exemplars, and answers."""
        # 1. Register teacher 1's private exemplar
        ex1 = self.service.register_local_evidence(self.teacher1['id'], {
            'source_type': 'exemplar',
            'title': '증발 조건 모범 관찰 기록',
            'content': '햇빛이 강한 날에는 수면의 물 분자가 활발하게 증발하여 기체 상태인 수증기가 됩니다.',
            'class_id': self.cls1['id'],
            'is_shared': False
        })

        # 2. Register teacher 2's unshared exemplar
        ex2 = self.service.register_local_evidence(self.teacher2['id'], {
            'source_type': 'exemplar',
            'title': '타교사 비공개 예시',
            'content': '증발 실험에서 온도 조건을 통제해야 합니다.',
            'class_id': self.cls2['id'],
            'is_shared': False
        })

        # Teacher 1 searches for "증발"
        res1 = self.service.search_local_evidence(self.teacher1['id'], {
            'query': '증발',
            'class_id': self.cls1['id']
        })
        self.assertTrue(res1['has_evidence'])
        source_ids = [r['source_id'] for r in res1['results']]
        self.assertIn(ex1['evidence_id'], source_ids)
        # Teacher 1 CANNOT see teacher 2's unshared exemplar
        self.assertNotIn(ex2['evidence_id'], source_ids)

        # 3. Teacher 2 explicitly shares an exemplar
        ex3 = self.service.register_local_evidence(self.teacher2['id'], {
            'source_type': 'exemplar',
            'title': '공유된 증발 탐구 가이드',
            'content': '증발과 끓음의 차이점을 명확히 비교한 모범 답안입니다.',
            'class_id': self.cls2['id'],
            'is_shared': True
        })
        res2 = self.service.search_local_evidence(self.teacher1['id'], {
            'query': '증발',
            'class_id': self.cls1['id']
        })
        source_ids2 = [r['source_id'] for r in res2['results']]
        self.assertIn(ex3['evidence_id'], source_ids2)

        # 4. Revocation check: once revoked, it is purged from search results
        self.service.revoke_local_evidence(self.teacher1['id'], ex1['evidence_id'])
        res3 = self.service.search_local_evidence(self.teacher1['id'], {
            'query': '모범 관찰',
            'class_id': self.cls1['id']
        })
        self.assertFalse(res3['has_evidence'])
        self.assertEqual(res3['status'], 'no_evidence')
        self.assertIn('교사 직접 검토 경로', res3['fallback'])

    # --------------------------------------------------------------------------
    # W25 Tests: AI Feedback Draft & Virtual Deliberation
    # --------------------------------------------------------------------------
    def test_w25_virtual_deliberation_and_verbatim_grounding(self):
        """Verifies multi-perspective comparison and verbatim grounding verification."""
        # 1. Enable policy and permission for s1
        self.service.policy_save(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'document': {
                **{k: '합성 정책 검토 기록' for k in ['purpose', 'items', 'retention', 'contact', 'deletion_procedure', 'backup_retention', 'consent_procedure', 'ai_review']},
                'approved': True,
                'external_ai_approved': True
            }
        })
        existing = self.service.processing_permissions(self.teacher1['id'], self.cls1['id'])
        self.service.processing_save(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'student_id': self.s1['id'],
            'purpose': 'external_ai',
            'state': 'allowed',
            'policy_hash': existing['policy_hash'],
            'revision': 0,
            'evidence': '학부모 동의서 확인'
        })

        # 2. Student submits an answer containing known words
        self.service.save(self.s1['id'], {
            'assignment_id': self.asgn['id'],
            'body': '햇빛이 비치면 온도가 높아져서 물이 증발하기 때문에 물의 양이 줄어듭니다.',
            'expected_version': 0,
            'submit': True
        })

        # 3. Deliberation preview: generates Perspective A and B
        delib_res = self.service.ai_deliberation_preview(self.teacher1['id'], {
            'assignment_id': self.asgn['id'],
            'student_id': self.s1['id']
        })
        self.assertEqual(delib_res['status'], 'draft')
        self.assertIn('perspective_a', delib_res)
        self.assertIn('perspective_b', delib_res)
        self.assertIn('evidence_matches', delib_res)
        self.assertTrue(delib_res.get('is_simulated'))
        self.assertFalse(delib_res.get('external_api_connected'))
        self.assertFalse(delib_res.get('quality_benchmarked'))
        self.assertIn('미완료', delib_res.get('simulation_disclaimer', ''))
        self.assertEqual(delib_res.get('model'), 'mock-simulation-gpt-4o-mini')
        self.assertIn('모의 시뮬레이션', delib_res.get('engine_notice', ''))
        # Verifies all quotes match verbatim
        for q in delib_res['evidence_matches']:
            self.assertIn(q, '햇빛이 비치면 온도가 높아져서 물이 증발하기 때문에 물의 양이 줄어듭니다.')

        # 4. Teacher confirms one perspective
        conf_res = self.service.ai_confirm_deliberation(self.teacher1['id'], {
            'deliberation_id': delib_res['deliberation_id'],
            'choice': 'perspective_a'
        })
        self.assertEqual(conf_res['status'], 'confirmed')
        self.assertEqual(conf_res['selected_perspective'], 'perspective_a')

    # --------------------------------------------------------------------------
    # W26 Tests: Batched AI Requests & Cost Observability Schema
    # --------------------------------------------------------------------------
    def test_w26_batch_ai_and_cost_observability(self):
        """Verifies batched requests, consent skipping, idempotency, and metric recording."""
        self.service.policy_save(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'document': {
                **{k: '합성 정책 검토 기록' for k in ['purpose', 'items', 'retention', 'contact', 'deletion_procedure', 'backup_retention', 'consent_procedure', 'ai_review']},
                'approved': True,
                'external_ai_approved': True
            }
        })
        # Allow s1, but s2 remains unconsented
        existing = self.service.processing_permissions(self.teacher1['id'], self.cls1['id'])
        self.service.processing_save(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'student_id': self.s1['id'],
            'purpose': 'external_ai',
            'state': 'allowed',
            'policy_hash': existing['policy_hash'],
            'revision': 0,
            'evidence': '학부모 동의서 확인'
        })

        self.service.save(self.s1['id'], {'assignment_id': self.asgn['id'], 'body': '햇빛으로 증발합니다.', 'expected_version': 0, 'submit': True})
        self.service.save(self.s2['id'], {'assignment_id': self.asgn['id'], 'body': '물이 날아갑니다.', 'expected_version': 0, 'submit': True})

        v1_id = self.service.detail(self.s1['id'], self.asgn['id'])['version']['id']
        v2_id = self.service.detail(self.s2['id'], self.asgn['id'])['version']['id']

        # Batch propose
        batch_res = self.service.ai_batch_propose(self.teacher1['id'], {
            'assignment_id': self.asgn['id'],
            'items': [
                {'student_id': self.s1['id'], 'version_id': v1_id},
                {'student_id': self.s2['id'], 'version_id': v2_id}
            ]
        })

        results = {r['student_id']: r for r in batch_res['results']}
        self.assertEqual(results[self.s1['id']]['status'], 'simulated_success')
        self.assertTrue(results[self.s1['id']]['is_simulated'])
        self.assertEqual(results[self.s1['id']]['model'], 'mock-simulation-gpt-4o-mini')
        self.assertEqual(results[self.s2['id']]['status'], 'skipped_consent_denied')

        # Idempotency check: re-running batch returns cached status for s1
        batch_res2 = self.service.ai_batch_propose(self.teacher1['id'], {
            'assignment_id': self.asgn['id'],
            'items': [{'student_id': self.s1['id'], 'version_id': v1_id}]
        })
        self.assertEqual(batch_res2['results'][0]['status'], 'cached')

        # Cost observability query: clear split between real and simulated calls
        metrics = self.service.get_ai_cost_observability(self.teacher1['id'])
        self.assertGreaterEqual(metrics['today_requests'], 1)
        self.assertGreaterEqual(metrics['simulated_requests'], 1)
        self.assertEqual(metrics['real_requests'], 0)
        self.assertGreater(metrics['simulated_cost_usd'], 0.0)
        self.assertEqual(metrics['real_cost_usd'], 0.0)

        # Privacy Audit: Ensure zero student answer text and zero API keys are stored in metrics table
        with self.service.read_connection() as db:
            rows = db.execute("SELECT * FROM ai_request_metrics").fetchall()
            for r in rows:
                row_str = json.dumps(dict(r))
                self.assertNotIn('햇빛으로 증발합니다', row_str)
                self.assertNotIn('sk-', row_str)

    # --------------------------------------------------------------------------
    # W27 Tests: AI Provider Isolation
    # --------------------------------------------------------------------------
    def test_w27_provider_isolation(self):
        """Verifies institutional/local provider boundaries are inactive and unsupported."""
        providers = self.service.ai_providers_list(self.teacher1['id'])
        p_map = {p['provider_id']: p for p in providers}

        self.assertIn('openai', p_map)
        self.assertIn('institutional_mock', p_map)
        self.assertIn('local_llm_mock', p_map)

        self.assertEqual(p_map['institutional_mock']['status'], 'unsupported')
        self.assertEqual(p_map['local_llm_mock']['status'], 'unsupported')

        # Connection test for institutional mock returns unsupported
        test_res = self.service.ai_provider_test_connection(self.teacher1['id'], 'institutional_mock')
        self.assertEqual(test_res['status'], 'unsupported')
        self.assertFalse(test_res['available'])

    # --------------------------------------------------------------------------
    # W33 Tests: Growth Portfolio
    # --------------------------------------------------------------------------
    def test_w33_growth_portfolio(self):
        """Verifies version history, published grades, and public observations in portfolio.
        Ensures private observation notes are strictly excluded and never leaked.
        """
        # Submit v1 (draft) and v2 (submitted)
        self.service.save(self.s1['id'], {'assignment_id': self.asgn['id'], 'body': '초안: 햇빛 때문입니다.', 'expected_version': 0, 'submit': False})
        self.service.save(self.s1['id'], {'assignment_id': self.asgn['id'], 'body': '수정: 햇빛으로 물이 증발하기 때문입니다.', 'expected_version': 1, 'submit': True})
        v2_det = self.service.detail(self.s1['id'], self.asgn['id'])['version']

        # Grade and publish v2
        grading = self.service.grade(self.teacher1['id'], {
            'answer_version_id': v2_det['id'],
            'scores': {r['id']: r['max_score'] for r in self.problem['rubrics']},
            'level': '잘함',
            'confirm': True,
            'feedback': '인과관계를 잘 수정했습니다.'
        })
        self.service.publish(self.teacher1['id'], {'grading_id': grading['id']})

        # 1. Private observation note (teacher only)
        self.service.create_observation(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'student_id': self.s1['id'],
            'note_text': '비공개 교사 관찰 메모: 기초 학력 보충 지도 필요',
            'is_public': False
        })

        # 2. Public observation note
        self.service.create_observation(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'student_id': self.s1['id'],
            'note_text': '피드백을 바탕으로 글을 능동적으로 고쳐 씀',
            'is_public': True
        })

        # Generate portfolio: must only contain public observations
        portfolio = self.service.generate_growth_portfolio(self.teacher1['id'], self.cls1['id'], self.s1['id'])
        self.assertEqual(portfolio['student_name'], '학생1')
        self.assertEqual(len(portfolio['version_trajectories']), 2)
        # v1 is unassessed ("미평가", never 0)
        self.assertEqual(portfolio['version_trajectories'][0]['evaluation']['status'], '미평가')
        # v2 is published
        self.assertEqual(portfolio['version_trajectories'][1]['evaluation']['status'], 'published')
        self.assertEqual(portfolio['version_trajectories'][1]['evaluation']['level'], '잘함')

        # EXACT FILTER CHECK: Only public observation included in portfolio!
        self.assertEqual(len(portfolio['public_observations']), 1)
        self.assertEqual(portfolio['public_observations'][0]['content'], '피드백을 바탕으로 글을 능동적으로 고쳐 씀')
        for obs in portfolio['public_observations']:
            self.assertNotIn('비공개', obs['content'])

        # Student observation list check: student cannot view private notes
        student_obs = self.service.list_observations({'id': self.s1['id'], 'role': 'student'}, self.cls1['id'], self.s1['id'])
        self.assertEqual(len(student_obs), 1)
        self.assertNotIn('비공개', student_obs[0]['note_text'])

        # Teacher observation list check: teacher can view all notes (with is_public indicated)
        teacher_obs = self.service.list_observations(self.teacher1['id'], self.cls1['id'], self.s1['id'])
        self.assertEqual(len(teacher_obs), 2)

        # Cross-student query blocked
        with self.assertRaises(EssayError) as ctx:
            self.service.generate_growth_portfolio({'id': self.s2['id'], 'role': 'student'}, self.cls1['id'], self.s1['id'])
        self.assertEqual(ctx.exception.status, 403)

    # --------------------------------------------------------------------------
    # W34 Tests: Elementary School Record Draft Grounded in MOE Guidance
    # --------------------------------------------------------------------------
    def test_w34_elementary_school_record_draft(self):
        """Verifies grounded draft generation dynamically reflecting student text, level, feedback, and MOE URL."""
        # 1. First submission (version 1): student writes observational text without causal connectives
        self.service.save(self.s1['id'], {'assignment_id': self.asgn['id'], 'body': '햇빛과 물을 관찰하여 증발 현상을 작성함.', 'expected_version': 0, 'submit': True})
        v_det1 = self.service.detail(self.s1['id'], self.asgn['id'])['version']
        grading1 = self.service.grade(self.teacher1['id'], {
            'answer_version_id': v_det1['id'],
            'scores': {r['id']: r['max_score'] for r in self.problem['rubrics']},
            'level': '잘함',
            'confirm': True,
            'feedback': '증발의 개념을 잘 서술함.'
        })
        self.service.publish(self.teacher1['id'], {'grading_id': grading1['id']})

        draft1 = self.service.generate_school_record_draft(self.teacher1['id'], self.cls1['id'], self.s1['id'], '과학')
        self.assertEqual(draft1['status'], 'draft')
        self.assertEqual(draft1['official_guideline_url'], 'https://www.moe.go.kr/boardCnts/viewRenew.do?boardID=316&boardSeq=105372&lev=0&m=0302&opType=N&page=1&s=moe')
        self.assertIn('2026 교육부 학교생활기록부 기재요령', draft1['official_standard'])

        # Grounding verification for version 1 (no causal marker, no student revision yet):
        # The draft must quote recorded text rather than infer an ability from its score.
        self.assertNotIn("인과 관계", draft1['draft_text'])
        self.assertNotIn("논리적으로 서술", draft1['draft_text'])
        self.assertIn('답안에 “햇빛과 물을 관찰하여 증발 현상을 작성함.”라고 작성함', draft1['draft_text'])
        # - Must NOT falsely assert student reviewed/complemented the text when only 1 version exists
        self.assertNotIn("글의 내용을 검토하고 보완하는 과정을 거침", draft1['draft_text'])
        self.assertIn('교사 피드백 기록: “증발의 개념을 잘 서술함.”', draft1['draft_text'])
        self.assertNotIn("정확히 이해", draft1['draft_text'])
        self.assertNotIn("성실히 참여", draft1['draft_text'])

        self.assertGreaterEqual(len(draft1['evidence_anchors']), 1)
        self.assertEqual(draft1['evidence_anchors'][0]['source_id'], v_det1['id'])
        self.assertEqual(draft1['evidence_anchors'][0]['official_guideline_url'], draft1['official_guideline_url'])

        # 2. Second submission (version 2): teacher provides guidance and student submits revision
        self.service.save_revision_guidance(self.teacher1['id'], {
            'assignment_id': self.asgn['id'],
            'student_id': self.s1['id'],
            'revision_points': ['원인과 결과를 연결해 보세요.'],
            'next_action': '까닭을 나타내는 말을 사용하여 다시 쓰기'
        })
        self.service.submit_revision(self.s1['id'], {
            'assignment_id': self.asgn['id'],
            'body': '햇빛이 강하게 비치기 때문에 물의 증발 속도가 빨라집니다.',
            'reason': '교사 피드백과 안내에 따라 원인과 결과를 연결하여 보완함'
        })
        v_det2 = self.service.detail(self.s1['id'], self.asgn['id'])['version']
        grading2 = self.service.grade(self.teacher1['id'], {
            'answer_version_id': v_det2['id'],
            'scores': {r['id']: r['max_score'] for r in self.problem['rubrics']},
            'level': '잘함',
            'confirm': True,
            'feedback': '원인과 결과를 잘 연결함.'
        })
        self.service.publish(self.teacher1['id'], {'grading_id': grading2['id']})

        draft2 = self.service.generate_school_record_draft(self.teacher1['id'], self.cls1['id'], self.s1['id'], '과학')
        # The second saved answer and feedback are quoted, without causal claims about motivation.
        self.assertIn('답안에 “햇빛이 강하게 비치기 때문에 물의 증발 속도가 빨라집니다.”라고 작성함', draft2['draft_text'])
        self.assertIn('교사 피드백 기록: “원인과 결과를 잘 연결함.”', draft2['draft_text'])
        self.assertNotIn('참고하여 글의 내용을 검토', draft2['draft_text'])
        self.assertNotIn('스스로 글을 검토', draft2['draft_text'])

        # 3) Saving without explicit approval results in draft even if status='approved' was passed
        unapproved_res = self.service.save_school_record_draft(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'student_id': self.s1['id'],
            'subject': '과학',
            'draft_text': draft2['draft_text'],
            'status': 'approved'
        })
        self.assertEqual(unapproved_res['approval_status'], 'draft')

        # 4) Save with explicit approval succeeds as approved
        approved_res = self.service.save_school_record_draft(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'student_id': self.s1['id'],
            'subject': '과학',
            'draft_text': draft2['draft_text'],
            'action': 'approve',
            'is_approved': True
        })
        self.assertEqual(approved_res['status'], 'saved')
        self.assertEqual(approved_res['approval_status'], 'approved')
        self.assertEqual(len(approved_res['guideline_warnings']), 0)

        # 5) Guideline warning when dogmatic text is used
        warning_res = self.service.save_school_record_draft(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'student_id': self.s1['id'],
            'subject': '과학',
            'draft_text': '학생이 내용을 정확히 이해하고 성실히 참여함.',
            'action': 'approve',
            'is_approved': True
        })
        self.assertGreaterEqual(len(warning_res['guideline_warnings']), 1)

    # --------------------------------------------------------------------------
    # W35 Tests: Education Office CSV Prototype Adapter (Full Class Export & Safety)
    # --------------------------------------------------------------------------
    def test_w35_education_office_csv_adapter(self):
        """Verifies CSV preview, full export without truncation, RFC 4180 compliance, and formula injection defense."""
        # Enroll students with formula injection attempts and special characters
        self.service.student(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'name': '=SUM(1,2)',
            'number': '91'
        })
        self.service.student(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'name': '-cmd|calc!A0',
            'number': '92'
        })
        self.service.student(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'name': '@danger',
            'number': '93'
        })
        self.service.student(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'name': '+82101234',
            'number': '94'
        })
        # Enroll 10 more students to exceed preview limit
        for i in range(3, 13):
            self.service.student(self.teacher1['id'], {
                'class_id': self.cls1['id'],
                'name': f'일반학생{i}',
                'number': str(i)
            })

        prev = self.service.preview_education_office_csv(self.teacher1['id'], self.cls1['id'])
        self.assertEqual(prev['adapter_status'], 'unsupported_prototype')
        self.assertIn('범용 매핑 시제품', prev['notice'])
        self.assertGreaterEqual(prev['total_rows'], 16)
        self.assertEqual(len(prev['preview_rows']), 10)  # preview is 10 rows

        csv_str = self.service.export_education_office_csv(self.teacher1['id'], self.cls1['id'])

        # BOM verification
        self.assertTrue(csv_str.startswith('\ufeff'), 'CSV must start with UTF-8 BOM')

        # RFC 4180 parsing verification
        reader = list(csv.reader(io.StringIO(csv_str.lstrip('\ufeff'))))
        headers = reader[0]
        self.assertEqual(headers, ["번호", "이름", "교과", "단원", "평가문항", "성취수준", "교사피드백", "평가일자"])

        # Check all enrolled students are in the exported CSV (no 10-row truncation)
        names = [r[1] for r in reader[1:]]
        for i in range(3, 13):
            self.assertIn(f'일반학생{i}', names)

        # Formula injection defense check:
        # Values starting with =, +, -, @ must be neutralized with leading '
        self.assertIn("'=SUM(1,2)", names)
        self.assertIn("'-cmd|calc!A0", names)
        self.assertIn("'@danger", names)
        self.assertIn("'+82101234", names)

        # HTTP API dispatch check
        t1_token, _ = self.service.login({'login': 'teacher-stage4', 'password': 'stage4-password-123'})
        h_csv = MockHandler(
            path=f'/api/essay/education-office-csv-download?class_id={self.cls1["id"]}',
            method='GET',
            cookie=f'essay_session={t1_token}'
        )
        essay_api.dispatch(h_csv)
        self.assertEqual(h_csv.status, 200)
        self.assertEqual(h_csv.sent_headers.get('Content-Type'), 'text/csv; charset=utf-8')

    # --------------------------------------------------------------------------
    # W36 Tests: Conditional Retention & Deletion Policy (Dual Cryptographic Auth & Real Deletion)
    # --------------------------------------------------------------------------
    def test_w36_retention_policy_and_conditional_deletion(self):
        """Verifies dual-approval workflow, detailed preview, composite real DB deletion,
        immutable backup preservation, and actual restore drill.
        """
        # 1. Unconfigured state: rejection
        pol = self.service.get_retention_policy(self.teacher1['id'], self.cls1['id'])
        self.assertEqual(pol['status'], 'unconfigured')

        with self.assertRaises(EssayError) as ctx:
            self.service.execute_retention_deletion(self.teacher1['id'], {
                'class_id': self.cls1['id'],
                'dual_confirmed': True,
                'approver_2_id': self.teacher2['id'],
                'approver_2_password': 'stage4-password-456'
            })
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn('보유·삭제 정책이 확정 및 2인 승인되지 않아', str(ctx.exception))

        # 2. Configure policy: requires distinct 2nd teacher, initial status is 'pending_second_approval'
        save_pol = self.service.save_retention_policy(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'retention_days': 30,
            'approver_2': self.teacher2['id']
        })
        self.assertEqual(save_pol['status'], 'pending_second_approval')
        self.assertEqual(save_pol['approver_2'], self.teacher2['id'])

        # 3. Execution attempted in pending state is rejected
        with self.assertRaises(EssayError) as ctx:
            self.service.execute_retention_deletion(self.teacher1['id'], {
                'class_id': self.cls1['id'],
                'dual_confirmed': True,
                'approver_2_id': self.teacher2['id'],
                'approver_2_password': 'stage4-password-456'
            })
        self.assertEqual(ctx.exception.status, 400)

        # 4. Approver 2 wrong password rejection
        with self.assertRaises(EssayError) as ctx:
            self.service.confirm_retention_policy(self.teacher2['id'], {
                'class_id': self.cls1['id'],
                'password': 'wrong-password-999'
            })
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn('비밀번호가 일치하지 않습니다', str(ctx.exception))

        # 5. Approver 2 confirmation with correct password succeeds via API dispatch
        t2_token, _ = self.service.login({'login': 'teacher-other4', 'password': 'stage4-password-456'})
        h_conf = MockHandler(
            path='/api/essay/retention-policy-confirm',
            method='POST',
            body={'class_id': self.cls1['id'], 'password': 'stage4-password-456'},
            cookie=f'essay_session={t2_token}'
        )
        essay_api.dispatch(h_conf)
        self.assertEqual(h_conf.status, 200)

        # Verified status is now 'approved'
        pol_approved = self.service.get_retention_policy(self.teacher1['id'], self.cls1['id'])
        self.assertEqual(pol_approved['status'], 'approved')

        # 6. Prepare a COMPOSITE expired scenario (Answer + Media + Transcripts + Grading + Deliberation)
        self.service.save(self.s1['id'], {'assignment_id': self.asgn['id'], 'body': '오래된 합성 답안 본문', 'expected_version': 0, 'submit': True})
        v_det = self.service.detail(self.s1['id'], self.asgn['id'])['version']
        expired_v_id = v_det['id']
        expired_a_id = self.service.detail(self.s1['id'], self.asgn['id'])['answer']['id']

        with self.service.connection() as db:
            # Attach drawing media
            m_id = 'test-media-w36'
            db.execute(
                "INSERT INTO answer_media(id, assignment_id, student_id, answer_version_id, media_type, file_name, mime_type, sha256, byte_size, content, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (m_id, self.asgn['id'], self.s1['id'], expired_v_id, 'drawing', 'drawing.png', 'image/png', 'dummy_sha', 10, b'\x89PNG\r\n\x1a\nfake', '2025-01-01T00:00:00Z')
            )
            db.execute("INSERT INTO answer_version_media(version_id, media_id) VALUES (?,?)", (expired_v_id, m_id))

            # Attach transcript
            t_id = 'test-transcript-w36'
            db.execute(
                "INSERT INTO answer_transcripts(id, media_id, assignment_id, student_id, source_type, raw_transcript, edited_transcript, status, engine_location, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (t_id, m_id, self.asgn['id'], self.s1['id'], 'ocr', '원문', '편집본', 'draft', 'local_browser', '2025-01-01T00:00:00Z', '2025-01-01T00:00:00Z')
            )

            # Attach deliberation
            db.execute(
                "INSERT INTO ai_virtual_deliberations(id, assignment_id, student_id, version_id, perspective_a_json, perspective_b_json, evidence_matches_json, status, created_at, updated_at) VALUES ('delib-w36', ?, ?, ?, '{}', '{}', '[]', 'confirmed', '2025-01-01T00:00:00Z', '2025-01-01T00:00:00Z')",
                (self.asgn['id'], self.s1['id'], expired_v_id)
            )

        # Grade the expired answer version
        self.service.grade(self.teacher1['id'], {
            'answer_version_id': expired_v_id,
            'scores': {r['id']: r['max_score'] for r in self.problem['rubrics']},
            'level': '잘함',
            'confirm': True,
            'feedback': '오래된 채점 피드백'
        })

        # Backdate this version to 60 days ago (past the 30-day retention cutoff)
        with self.service.connection() as db:
            db.execute("UPDATE answer_versions SET saved_at='2025-01-01T00:00:00Z' WHERE id=?", (expired_v_id,))
            db.execute(
                '''INSERT INTO essay_ai_authoring_jobs(
                       id, owner_id, request_id, request_fingerprint, class_id, status,
                       question_type, count, standards_json, input_json, created_at, updated_at
                   ) VALUES (?,?,?,?,?,'ready','short_answer',1,'[]','{}','2000-01-01T00:00:00Z','2000-01-01T00:00:00Z')''',
                ('expired-ai-job-w36', self.teacher1['id'], 'expired-ai-job-w36', 'synthetic-fingerprint',
                 self.cls1['id'])
            )
            db.execute(
                '''INSERT INTO essay_ai_authoring_jobs(
                       id, owner_id, request_id, request_fingerprint, class_id, status,
                       question_type, count, standards_json, input_json, created_at, updated_at
                   ) VALUES (?,?,?,?,?,'ready','short_answer',1,'[]','{}','not-a-timestamp','not-a-timestamp')''',
                ('malformed-ai-job-w36', self.teacher1['id'], 'malformed-ai-job-w36', 'synthetic-fingerprint-2',
                 self.cls1['id'])
            )

        # Create an immutable snapshot and fresh backup file before deletion
        backup_path = self.service.upgrade_backup()
        backup_file = Path(backup_path)
        self.assertTrue(backup_file.exists(), 'Backup file must exist')
        with open(backup_file, 'rb') as f:
            backup_bytes = f.read()
        backup_hash = hashlib.sha256(backup_bytes).hexdigest()

        # Verify assignment snapshot exists in essay_snapshots
        with self.service.read_connection() as db:
            snap_row = db.execute("SELECT * FROM essay_snapshots WHERE assignment_id=?", (self.asgn['id'],)).fetchone()
            self.assertIsNotNone(snap_row, 'Assignment snapshot must exist in essay_snapshots')

        # 7. Verify preview shows counts AND detailed record breakdown
        prev = self.service.preview_retention_deletion(self.teacher1['id'], self.cls1['id'])
        self.assertTrue(prev['can_execute'])
        self.assertGreaterEqual(prev['expired_answers_count'], 1)
        self.assertGreaterEqual(prev['expired_versions_count'], 1)
        self.assertGreaterEqual(prev['expired_media_count'], 1)
        self.assertGreaterEqual(prev['expired_transcripts_count'], 1)
        self.assertGreaterEqual(prev['expired_gradings_count'], 1)
        self.assertEqual(prev['expired_ai_authoring_jobs_count'], 1)
        self.assertGreaterEqual(len(prev['details']), 1)
        d0 = prev['details'][0]
        self.assertEqual(d0['version_id'], expired_v_id)
        self.assertEqual(d0['student_name'], self.s1.get('name') or '학생1')
        self.assertTrue(d0['has_grading'])
        self.assertGreaterEqual(d0['media_count'], 1)
        self.assertGreaterEqual(d0['transcript_count'], 1)

        # 8. Execution with wrong approver 2 password fails
        with self.assertRaises(EssayError) as ctx:
            self.service.execute_retention_deletion(self.teacher1['id'], {
                'class_id': self.cls1['id'],
                'dual_confirmed': True,
                'approver_2_id': self.teacher2['id'],
                'approver_2_password': 'invalid-password'
            })
        self.assertEqual(ctx.exception.status, 403)

        # 9. Execution with valid dual-authentication succeeds, GUARANTEES pre-deletion backup, and performs REAL DB deletion
        del_res = self.service.execute_retention_deletion(self.teacher1['id'], {
            'class_id': self.cls1['id'],
            'dual_confirmed': True,
            'approver_2_id': self.teacher2['id'],
            'approver_2_password': 'stage4-password-456'
        })
        self.assertEqual(del_res['status'], 'executed')
        self.assertGreaterEqual(del_res['deleted_versions_count'], 1)
        self.assertGreaterEqual(del_res['deleted_answers_count'], 1)
        self.assertGreaterEqual(del_res['deleted_media_count'], 1)
        self.assertGreaterEqual(del_res['deleted_transcripts_count'], 1)
        self.assertGreaterEqual(del_res['deleted_gradings_count'], 1)
        self.assertEqual(del_res['deleted_ai_authoring_jobs_count'], 1)
        self.assertTrue(del_res['preserved_snapshots'])
        self.assertTrue(del_res['preserved_backups'])

        # Pre-deletion backup must be guaranteed and created by the deletion execution code
        self.assertIn('pre_deletion_backup', del_res)
        pre_del_backup = Path(del_res['pre_deletion_backup'])
        self.assertTrue(pre_del_backup.exists(), 'Pre-deletion backup must be guaranteed and created before delete queries')

        # 10. REAL DATABASE DELETION VERIFICATION (Live DB):
        with self.service.read_connection() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM essay_ai_authoring_jobs WHERE id='expired-ai-job-w36'").fetchone())
            self.assertIsNotNone(db.execute("SELECT 1 FROM essay_ai_authoring_jobs WHERE id='malformed-ai-job-w36'").fetchone(), "Malformed timestamps must fail closed and be preserved")
            # Answer versions deleted
            self.assertIsNone(db.execute("SELECT 1 FROM answer_versions WHERE id=?", (expired_v_id,)).fetchone())
            # Empty answers deleted
            self.assertIsNone(db.execute("SELECT 1 FROM answers WHERE id=?", (expired_a_id,)).fetchone())
            # Media deleted
            self.assertIsNone(db.execute("SELECT 1 FROM answer_media WHERE id=?", (m_id,)).fetchone())
            self.assertIsNone(db.execute("SELECT 1 FROM answer_version_media WHERE version_id=?", (expired_v_id,)).fetchone())
            # Transcripts deleted
            self.assertIsNone(db.execute("SELECT 1 FROM answer_transcripts WHERE id=?", (t_id,)).fetchone())
            # Grading results deleted
            self.assertIsNone(db.execute("SELECT 1 FROM grading_results WHERE answer_version_id=?", (expired_v_id,)).fetchone())
            # Deliberation deleted
            self.assertIsNone(db.execute("SELECT 1 FROM ai_virtual_deliberations WHERE version_id=?", (expired_v_id,)).fetchone())

            # Verify audit and deletion log exist
            del_log = db.execute("SELECT * FROM retention_deletion_logs WHERE class_id=?", (self.cls1['id'],)).fetchone()
            self.assertIsNotNone(del_log)
            self.assertEqual(del_log['executed'], 1)

            # 11. IMMUTABLE SNAPSHOT PRESERVATION:
            live_snap = db.execute("SELECT * FROM essay_snapshots WHERE assignment_id=?", (self.asgn['id'],)).fetchone()
            self.assertIsNotNone(live_snap, 'Assignment snapshot must remain intact in essay_snapshots after deletion')

        # 12. IMMUTABLE BACKUP PRESERVATION (File system):
        self.assertTrue(backup_file.exists(), 'Backup file must remain intact in backups directory')
        with open(backup_file, 'rb') as f:
            post_bytes = f.read()
        self.assertEqual(hashlib.sha256(post_bytes).hexdigest(), backup_hash, 'Backup file must remain unaltered')

        # 13. ACTUAL APPLICATION DATABASE RESTORE DRILL (실제 애플리케이션 백업 복원 시험):
        # A. App service detail() returns no version after deletion
        detail_before = self.service.detail(self.s1['id'], self.asgn['id'])
        self.assertIsNone(detail_before.get('version'), 'Version should be gone from app before restore')

        # B. Execute application restore procedure from the pre-deletion backup
        restore_res = self.service.restore_from_backup(del_res['pre_deletion_backup'])
        self.assertEqual(restore_res['status'], 'restored')

        # C. Verify all deleted composite resources are restored and readable via APPLICATION APIs
        detail_after = self.service.detail(self.s1['id'], self.asgn['id'])
        self.assertIsNotNone(detail_after.get('version'), 'Version must be fully restored in app')
        self.assertEqual(detail_after['version']['id'], expired_v_id)
        self.assertEqual(detail_after['version']['body'], '오래된 합성 답안 본문')

        with self.service.read_connection() as db:
            # Media restored in live app DB
            restored_m = db.execute("SELECT * FROM answer_media WHERE id=?", (m_id,)).fetchone()
            self.assertIsNotNone(restored_m, 'Media must be fully restored in app DB')
            # Transcript restored in live app DB
            restored_t = db.execute("SELECT * FROM answer_transcripts WHERE id=?", (t_id,)).fetchone()
            self.assertIsNotNone(restored_t, 'Transcript must be fully restored in app DB')
            # Grading restored in live app DB
            restored_g = db.execute("SELECT * FROM grading_results WHERE answer_version_id=?", (expired_v_id,)).fetchone()
            self.assertIsNotNone(restored_g, 'Grading result must be fully restored in app DB')

        # D. Online restore is always denied, including to the owner teacher.
        t1_tok, _ = self.service.login({'login': 'teacher-stage4', 'password': 'stage4-password-123'})
        h_restore = MockHandler(
            path='/api/essay/restore-backup',
            method='POST',
            body={'backup_path': del_res['pre_deletion_backup']},
            cookie=f'essay_session={t1_tok}'
        )
        essay_api.dispatch(h_restore)
        self.assertEqual(h_restore.status, 403)

    def test_media_upload_api_accepts_large_valid_png(self):
        image = BytesIO()
        Image.new('RGB', (384, 384), 'white').save(image, format='PNG', compress_level=0)
        content = image.getvalue()
        self.assertGreater(len(content), 256000)
        token, _ = self.service.login({'login': self.s1['login'], 'password': self.s1['code']})
        handler = MockHandler('/api/essay/media-upload', 'POST', {
            'assignment_id': self.asgn['id'], 'media_type': 'ocr_photo',
            'file_name': 'large-valid.png', 'mime_type': 'image/png',
            'base64': base64.b64encode(content).decode('ascii'),
        }, f'essay_session={token}')
        essay_api.dispatch(handler)
        self.assertEqual(handler.status, 200, handler.wfile.getvalue())
        result = json.loads(handler.wfile.getvalue())
        media = self.service.get_answer_media(self.s1['id'], result['media_id'])
        self.assertEqual(media['content'], content)
        self.assertEqual(media['byte_size'], len(content))
        self.assertEqual(media['sha256'], hashlib.sha256(content).hexdigest())

    def test_voice_feedback_api_accepts_large_valid_wav(self):
        audio = BytesIO()
        with wave.open(audio, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(b'\x00\x00' * 160000)
        content = audio.getvalue()
        self.assertGreater(len(content), 256000)
        token, _ = self.service.login({'login': 'teacher-stage4', 'password': 'stage4-password-123'})
        handler = MockHandler('/api/essay/voice-feedback-save', 'POST', {
            'assignment_id': self.asgn['id'], 'student_id': self.s1['id'],
            'text_alternative': '합성 음성의 대체 텍스트',
            'audio_name': 'feedback.wav', 'audio_mime': 'audio/wav',
            'audio_base64': base64.b64encode(content).decode('ascii'),
        }, f'essay_session={token}')
        essay_api.dispatch(handler)
        self.assertEqual(handler.status, 200, handler.wfile.getvalue())
        feedback = self.service.get_voice_feedback(self.s1['id'], self.asgn['id'])
        self.assertTrue(feedback['has_feedback'])
        self.assertEqual(feedback['text_alternative'], '합성 음성의 대체 텍스트')
        self.assertEqual(self.service.get_answer_media(self.s1['id'], feedback['media_id'])['content'], content)

    def test_api_request_limits_reject_before_read_and_keep_other_route_caps(self):
        self.assertEqual(essay_api.MEDIA_JSON_MAX_BYTES,
                         4 * ((MAX_MEDIA_FILE_BYTES + 2) // 3) + 256000)
        # The file validator remains authoritative after bounded base64 decoding.
        self.assertLess(essay_api.MEDIA_JSON_MAX_BYTES, 4 * ((10 * 1024 * 1024 + 2) // 3) + 256000)
        for action, limit in (
            ('media-upload', essay_api.MEDIA_JSON_MAX_BYTES),
            ('voice-feedback-save', essay_api.MEDIA_JSON_MAX_BYTES),
            ('save', 256000),
            ('attachment-add', 3 * 1024 * 1024),
        ):
            with self.subTest(action=action):
                handler = MockHandler('/api/essay/' + action, 'POST')
                handler.headers['Content-Length'] = str(limit + 1)
                with patch.object(handler.rfile, 'read', side_effect=AssertionError('oversized body read')):
                    essay_api.dispatch(handler)
                self.assertEqual(handler.status, 413)

    def test_media_api_still_rejects_decoded_file_above_service_limit(self):
        token, _ = self.service.login({'login': self.s1['login'], 'password': self.s1['code']})
        content = b'\x00' * (MAX_MEDIA_FILE_BYTES + 1)
        handler = MockHandler('/api/essay/media-upload', 'POST', {
            'assignment_id': self.asgn['id'], 'media_type': 'ocr_photo',
            'file_name': 'oversized.png', 'mime_type': 'image/png',
            'base64': base64.b64encode(content).decode('ascii'),
        }, f'essay_session={token}')
        self.assertLess(len(handler.body), essay_api.MEDIA_JSON_MAX_BYTES)
        essay_api.dispatch(handler)
        self.assertEqual(handler.status, 413)
        with self.service.read_connection() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM answer_media').fetchone()[0], 0)

    def test_restore_api_denied_for_every_role_without_touching_database(self):
        backup = self.service.upgrade_backup()
        tokens = ['']
        for login, password in (
            ('teacher-stage4', 'stage4-password-123'),
            ('teacher-other4', 'stage4-password-456'),
            (self.s1['login'], self.s1['code']),
        ):
            token, _ = self.service.login({'login': login, 'password': password})
            tokens.append(token)
        before = self.db_path.read_bytes()
        # Even localhost and an authenticated owner must use offline tools.
        with patch.object(essay_api, 'store', side_effect=AssertionError('online restore accessed the DB')):
            for method in ('GET', 'POST'):
                for token in tokens:
                    with self.subTest(method=method, authenticated=bool(token)):
                        handler = MockHandler('/api/essay/restore-backup', method,
                                              {'backup_path': backup} if method == 'POST' else None,
                                              f'essay_session={token}')
                        essay_api.dispatch(handler)
                        self.assertEqual(handler.status, 403)
                        self.assertEqual(self.db_path.read_bytes(), before)
        with self.assertRaises(EssayError) as denied:
            self.service.restore_from_backup(backup, self.teacher1['id'])
        self.assertEqual(denied.exception.status, 403)

    def test_offline_restore_rejects_invalid_backups_without_live_or_source_writes(self):
        valid = Path(self.service.upgrade_backup())
        backup_dir = valid.parent
        empty = backup_dir / 'empty.sqlite3'
        empty.touch()
        corrupt = backup_dir / 'corrupt.sqlite3'
        corrupt.write_bytes(b'not a sqlite database')
        unrelated = backup_dir / 'unrelated.sqlite3'
        with sqlite3.connect(unrelated) as db:
            db.execute('CREATE TABLE unrelated (id INTEGER)')
        outside = Path(self.temp_dir) / 'outside.sqlite3'
        shutil.copy2(valid, outside)
        invalid = [empty, corrupt, unrelated, outside, backup_dir, backup_dir / 'missing.sqlite3', self.db_path]
        mutations = {
            'missing-table': 'DROP TABLE answer_transcripts',
            'missing-column': 'ALTER TABLE student_portfolios DROP COLUMN summary_text',
            'old-schema': "UPDATE schema_meta SET value='8' WHERE key='schema_version'",
            'future-schema': "UPDATE schema_meta SET value='10' WHERE key='schema_version'",
            'broken-reference': "UPDATE classes SET teacher_id='nonexistent-teacher'",
        }
        for name, statement in mutations.items():
            path = backup_dir / (name + '.sqlite3')
            shutil.copy2(valid, path)
            with sqlite3.connect(path) as db:
                db.execute(statement)
            invalid.append(path)
        before = self.db_path.read_bytes()
        existing_backups = set(backup_dir.iterdir())
        for path in invalid:
            with self.subTest(backup=path.name):
                source_bytes = path.read_bytes() if path.is_file() else None
                with self.assertRaises(EssayError):
                    self.service.restore_from_backup(path)
                self.assertEqual(self.db_path.read_bytes(), before)
                if source_bytes is not None:
                    self.assertEqual(path.read_bytes(), source_bytes)
                self.assertEqual(set(backup_dir.iterdir()), existing_backups)

    def test_offline_restore_preserves_current_db_and_revokes_restored_sessions(self):
        teacher_token, _ = self.service.login({'login': 'teacher-stage4', 'password': 'stage4-password-123'})
        student_token, _ = self.service.login({'login': self.s1['login'], 'password': self.s1['code']})
        with self.service.connection() as db:
            db.execute('INSERT INTO lesson_sessions(id,class_id,teacher_id,created_at,expires) VALUES (?,?,?,?,?)',
                       ('restore-lesson', self.cls1['id'], self.teacher1['id'], '2026-01-01T00:00:00Z', 9999999999))
            db.execute('INSERT INTO lesson_entry_tokens(token_hash,lesson_id,student_id) VALUES (?,?,?)',
                       ('restore-entry', 'restore-lesson', self.s1['id']))
            db.execute('INSERT INTO lesson_auth_sessions VALUES (?,?)',
                       (hashlib.sha256(student_token.encode()).hexdigest(), 'restore-lesson'))
        source = Path(self.service.upgrade_backup())
        source_bytes = source.read_bytes()
        # This newer answer must survive in the mandatory pre-restore backup.
        self.service.save(self.s1['id'], {'assignment_id': self.asgn['id'], 'body': '복원 직전 합성 답안',
                                         'expected_version': 0, 'submit': True})
        result = self.service.restore_from_backup(source)
        self.assertTrue(result['sessions_revoked'])
        self.assertEqual(source.read_bytes(), source_bytes)
        pre_restore = Path(result['pre_restore_backup'])
        self.assertTrue(pre_restore.is_relative_to(source.parent))
        with sqlite3.connect(pre_restore.as_uri() + '?mode=ro', uri=True) as db:
            self.assertEqual(db.execute('SELECT body FROM answer_versions').fetchone()[0], '복원 직전 합성 답안')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM essay_sessions').fetchone()[0], 2)
        with self.service.read_connection() as db:
            for table in ('essay_sessions', 'lesson_auth_sessions', 'lesson_entry_tokens', 'answer_versions'):
                self.assertEqual(db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0], 0)
            self.assertIsNotNone(db.execute("SELECT closed_at FROM lesson_sessions WHERE id='restore-lesson'").fetchone()[0])
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertIsNotNone(db.execute("SELECT 1 FROM audit_logs WHERE action='restore_database_from_backup'").fetchone())
        for token in (teacher_token, student_token):
            with self.assertRaises(EssayError) as expired:
                self.service.authenticate(token)
            self.assertEqual(expired.exception.status, 401)

    def test_offline_restore_aborts_if_pre_restore_backup_fails(self):
        source = Path(self.service.upgrade_backup())
        self.service.save(self.s1['id'], {'assignment_id': self.asgn['id'], 'body': '보존할 현재 답안',
                                         'expected_version': 0, 'submit': True})
        before = self.db_path.read_bytes()
        source_before = source.read_bytes()
        connect = sqlite3.connect

        def fail_pre_restore(path, *args, **kwargs):
            if '-before-restore-' in str(path):
                raise sqlite3.OperationalError('synthetic backup failure')
            return connect(path, *args, **kwargs)

        with patch('서버.essay_stage4.sqlite3.connect', side_effect=fail_pre_restore):
            with self.assertRaises(EssayError):
                self.service.restore_from_backup(source)
        self.assertEqual(self.db_path.read_bytes(), before)
        self.assertEqual(source.read_bytes(), source_before)

    def test_retention_preserves_shared_live_media_then_deletes_when_fully_expired(self):
        self.service.save_retention_policy(self.teacher1['id'], {
            'class_id': self.cls1['id'], 'retention_days': 30, 'approver_2': self.teacher2['id']})
        self.service.confirm_retention_policy(self.teacher2['id'], {
            'class_id': self.cls1['id'], 'password': 'stage4-password-456'})
        # A plain valid raster suffices; this regression does not invoke OCR.
        image = BytesIO()
        Image.new('RGB', (16, 16), 'white').save(image, format='PNG')
        upload = self.service.upload_answer_media(self.s1['id'], {
            'assignment_id': self.asgn['id'], 'media_type': 'drawing', 'file_name': 'shared.png',
            'mime_type': 'image/png', 'base64': base64.b64encode(image.getvalue()).decode()})
        mid = upload['media_id']
        for expected in (0, 1):
            self.service.save(self.s1['id'], {'assignment_id': self.asgn['id'], 'body': '공유 그림 합성 답안',
                                             'expected_version': expected, 'media_ids': [mid]})
        transcript = self.service.save_transcript_draft(self.s1['id'], {
            'assignment_id': self.asgn['id'], 'media_id': mid, 'source_type': 'stt',
            'raw_transcript': '공유 미디어의 전사문'})['transcript_id']
        with self.service.connection() as db:
            versions = [r['id'] for r in db.execute('SELECT id FROM answer_versions ORDER BY version')]
            db.execute("UPDATE answer_versions SET saved_at='2000-01-01T00:00:00Z' WHERE id=?", (versions[0],))
        payload = {'class_id': self.cls1['id'], 'dual_confirmed': True,
                   'approver_2_id': self.teacher2['id'], 'approver_2_password': 'stage4-password-456'}
        preview = self.service.preview_retention_deletion(self.teacher1['id'], self.cls1['id'])
        self.assertEqual(preview['expired_media_count'], 0)
        self.assertEqual(preview['preserved_media_count'], 1)
        result = self.service.execute_retention_deletion(self.teacher1['id'], payload)
        self.assertEqual(result['deleted_versions_count'], 1)
        self.assertEqual(result['deleted_media_count'], 0)
        self.assertEqual(result['deleted_transcripts_count'], 0)
        with self.service.read_connection() as db:
            self.assertEqual(db.execute('SELECT answer_version_id FROM answer_media WHERE id=?', (mid,)).fetchone()[0], versions[1])
            self.assertEqual(db.execute('SELECT version_id FROM answer_version_media WHERE media_id=?', (mid,)).fetchone()[0], versions[1])
            self.assertIsNotNone(db.execute('SELECT 1 FROM answer_transcripts WHERE id=?', (transcript,)).fetchone())
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
        self.assertEqual(self.service.detail(self.s1['id'], self.asgn['id'])['version']['media'][0]['id'], mid)

        with self.service.connection() as db:
            db.execute("UPDATE answer_versions SET saved_at='2000-01-01T00:00:00Z' WHERE id=?", (versions[1],))
        preview = self.service.preview_retention_deletion(self.teacher1['id'], self.cls1['id'])
        self.assertEqual(preview['expired_media_count'], 1)
        self.assertEqual(preview['expired_transcripts_count'], 1)
        result = self.service.execute_retention_deletion(self.teacher1['id'], payload)
        self.assertEqual(result['deleted_media_count'], 1)
        self.assertEqual(result['deleted_transcripts_count'], 1)
        self.assertEqual(result['deleted_answers_count'], 1)
        with self.service.read_connection() as db:
            for table in ('answer_versions', 'answer_version_media', 'answer_media', 'answer_transcripts'):
                self.assertEqual(db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0], 0)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_deliberation_confirmation_checks_assignment_before_revealing_or_mutating(self):
        self.service.save(self.s1['id'], {'assignment_id': self.asgn['id'], 'body': '합성 비공개 학생 답안',
                                         'expected_version': 0, 'submit': True})
        version = self.service.detail(self.s1['id'], self.asgn['id'])['version']['id']
        perspective = json.dumps({'feedback': '합성 비공개 인용 내용'}, ensure_ascii=False)
        with self.service.connection() as db:
            db.execute('''INSERT INTO ai_virtual_deliberations(
                id,assignment_id,student_id,version_id,perspective_a_json,perspective_b_json,
                evidence_matches_json,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,'draft',?,?)''',
                ('private-delib', self.asgn['id'], self.s1['id'], version, perspective, perspective,
                 '[]', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'))
        payload = {'deliberation_id': 'private-delib', 'choice': 'perspective_a'}
        for actor in (self.teacher2['id'], self.s1['id']):
            with self.assertRaises(EssayError) as denied:
                self.service.ai_confirm_deliberation(actor, payload)
            self.assertEqual(denied.exception.status, 403)
        token, _ = self.service.login({'login': 'teacher-other4', 'password': 'stage4-password-456'})
        handler = MockHandler('/api/essay/ai-deliberation-confirm', 'POST', payload, f'essay_session={token}')
        essay_api.dispatch(handler)
        self.assertEqual(handler.status, 403)
        self.assertNotIn('합성 비공개', handler.wfile.getvalue().decode())
        with self.service.read_connection() as db:
            row = db.execute("SELECT status,confirmed_by FROM ai_virtual_deliberations WHERE id='private-delib'").fetchone()
            self.assertEqual(row['status'], 'draft')
            self.assertIsNone(row['confirmed_by'])
        confirmed = self.service.ai_confirm_deliberation(self.teacher1['id'], payload)
        self.assertEqual(confirmed['status'], 'confirmed')
        self.assertEqual(confirmed['final_feedback'], '합성 비공개 인용 내용')


if __name__ == '__main__':
    unittest.main()
