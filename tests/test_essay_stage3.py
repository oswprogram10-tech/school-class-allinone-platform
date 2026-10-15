"""Comprehensive tests for Think Grow 3.0 Stage 3: Diverse Expressions
W12 (Private Answer Media Storage Foundation),
W13 (Touch Drawing & Vector Shapes Canvas),
W14 (Selective STT / Audio Recording Prototype),
W15 (Support Profile Accommodations),
W17 (Teacher Voice Feedback & Text Alternative),
W19 (Teacher-Approved Peer Feedback Workflow).
"""
import base64
import copy
import hashlib
import io
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from 서버 import essay_api
from 서버.essay_service import EssayService, EssayError
from 서버.essay_stage3 import STAGE3_SCHEMA_VERSION, validate_media_content


class MockHandler:
    def __init__(self, path, method='GET', cookie=None, body=None):
        self.path = path
        self.command = method
        self.headers = {}
        if cookie:
            self.headers['Cookie'] = cookie
        raw_body = json.dumps(body).encode() if isinstance(body, dict) else (body or b'')
        self.headers['Content-Length'] = str(len(raw_body))
        self.rfile = io.BytesIO(raw_body)
        self.wfile = io.BytesIO()
        self.status = 200
        self.response_headers = {}
        self.response_payload = None

    def send_response(self, status):
        self.status = status

    def send_header(self, name, value):
        self.response_headers[name] = value

    def end_headers(self):
        pass

    def json_response(self, status, payload):
        self.status = status
        self.response_payload = payload
        self.wfile.write(json.dumps(payload).encode())


# Synthetic media byte fixtures
TINY_PNG = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' +
    b'\x00\x00\x00\x20\x00\x00\x00\x20\x08\x06\x00\x00\x00\x73\x7a\x7a\xf4' +
    (b'\x00' * 50) +
    b'IEND\xaeB`\x82'
)

TINY_JPEG = (
    b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00\x60\x00\x60\x00\x00'
    b'\xff\xdb\x00C\x00' + (b'\x01' * 64) +
    b'\xff\xc0\x00\x11\x08\x00\x20\x00\x20\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01'
    b'\xff\xd9'
)

TINY_WEBM_AUDIO = b'\x1a\x45\xdf\xa3' + b'\x00' * 40
TINY_WAV_AUDIO = b'RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x44\xac\x00\x00' + b'\x00' * 20

SAFE_SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><circle cx="50" cy="50" r="40" fill="green"/></svg>'
MALICIOUS_SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert("xss")</script><rect width="10" height="10"/></svg>'
MALICIOUS_SVG_EVENT = b'<svg xmlns="http://www.w3.org/2000/svg" onload="fetch(\'/steal\')"><rect width="10" height="10"/></svg>'


class EssayStage3Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / 'stage3_test.sqlite3'
        self.service = EssayService(self.db_path)
        essay_api._store = self.service

        # Create teacher, class, and students
        self.teacher = self.service.register_teacher({
            'login': 'teacher-stage3',
            'name': '박선생',
            'password': 'stage3-teacher-password'
        })
        self.cls = self.service.new_class(self.teacher['id'], {'name': '4학년 1반'})
        self.students = [
            self.service.student(self.teacher['id'], {
                'class_id': self.cls['id'],
                'name': f'학생{i+1}',
                'number': str(i+1)
            })
            for i in range(4)
        ]

        # Create a problem and published assignment
        self.problem = self.service.problem(self.teacher['id'], {
            'problem': {
                'title': '물의 증발과 수증기',
                'subject': '과학',
                'body': '햇볕이 비치는 곳과 그늘진 곳에서 물이 줄어드는 현상을 관찰하고 까닭을 써 봅시다.',
                'model_answer': '물이 눈에 보이지 않는 기체인 수증기로 변해 공기 중으로 날아가기 때문입니다.'
            },
            'rubrics': [
                {'label': '현상 설명', 'max_score': 3, 'description': '증발의 개념'},
                {'label': '까닭 제시', 'max_score': 3, 'description': '수증기 상태 변화'}
            ]
        })
        self.assignment = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': self.problem['id'],
            'status': 'published'
        })

    def tearDown(self):
        self.temp_dir.cleanup()

    # --------------------------------------------------------------------------
    # W12 Schema Migration and Table Verification
    # --------------------------------------------------------------------------
    def test_w12_schema_migration_and_tables(self):
        from 서버.essay_service import SCHEMA_VERSION
        self.assertGreaterEqual(SCHEMA_VERSION, 8)
        self.assertEqual(STAGE3_SCHEMA_VERSION, 8)
        with self.service.read_connection() as db:
            tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for expected in [
                'answer_media', 'answer_version_media', 'answer_transcripts',
                'student_support_profiles', 'teacher_voice_feedbacks',
                'peer_review_pairs', 'peer_reviews'
            ]:
                self.assertIn(expected, tables, f"Expected table {expected} not found")

    # --------------------------------------------------------------------------
    # W12 Media Content Validation & Magic Bytes
    # --------------------------------------------------------------------------
    def test_w12_media_validation_magic_bytes(self):
        # Valid PNG
        details = validate_media_content(TINY_PNG, 'test.png', 'image/png', 'drawing')
        self.assertEqual(details['dimensions']['width'], 32)
        self.assertEqual(details['dimensions']['height'], 32)

        # Valid JPEG
        details_jpeg = validate_media_content(TINY_JPEG, 'test.jpg', 'image/jpeg', 'drawing')
        self.assertGreaterEqual(details_jpeg['dimensions']['width'], 1)

        # Valid audio WebM & WAV
        det_webm = validate_media_content(TINY_WEBM_AUDIO, 'voice.webm', 'audio/webm', 'voice_answer')
        self.assertEqual(det_webm['audio_format'], 'webm')

        det_wav = validate_media_content(TINY_WAV_AUDIO, 'voice.wav', 'audio/wav', 'voice_answer')
        self.assertEqual(det_wav['audio_format'], 'wav')

        # SVG uploads are completely disallowed under strict security policy to prevent XSS
        for svg_data, name in [
            (SAFE_SVG, 'diagram.svg'),
            (MALICIOUS_SVG, 'evil.svg'),
            (MALICIOUS_SVG_EVENT, 'evil_evt.svg'),
            (b'<svg>alert()</svg>', 'sneaky.png'),
        ]:
            with self.assertRaises(EssayError) as ctx:
                validate_media_content(svg_data, name, 'image/svg+xml' if 'svg' in name else 'image/png', 'drawing')
            self.assertIn('보안 정책상 SVG', str(ctx.exception))

        # Invalid: Oversized file (> 5MB)
        oversized = b'\x89PNG\r\n\x1a\n' + b'\x00' * (5 * 1024 * 1024 + 10)
        with self.assertRaises(EssayError) as ctx:
            validate_media_content(oversized, 'huge.png', 'image/png', 'drawing')
        self.assertIn('5MB', str(ctx.exception))

    # --------------------------------------------------------------------------
    # W12 Media Upload, Quota, Deduplication, and Integrity Audit
    # --------------------------------------------------------------------------
    def test_w12_media_upload_quota_dedup_and_integrity(self):
        s1 = self.students[0]
        # 1. Normal upload
        b64_png = base64.b64encode(TINY_PNG).decode()
        res1 = self.service.upload_answer_media(s1['id'], {
            'assignment_id': self.assignment['id'],
            'media_type': 'drawing',
            'file_name': 'my_drawing.png',
            'mime_type': 'image/png',
            'base64': b64_png,
            'metadata': {'alt_text': '비커에서 물이 증발하는 모습'}
        })
        self.assertIn('media_id', res1)
        self.assertEqual(res1['byte_size'], len(TINY_PNG))

        # 2. SHA-256 Deduplication: uploading identical bytes returns existing record
        res2 = self.service.upload_answer_media(s1['id'], {
            'assignment_id': self.assignment['id'],
            'media_type': 'drawing',
            'file_name': 'duplicate.png',
            'mime_type': 'image/png',
            'base64': b64_png,
            'metadata': {'alt_text': '중복 업로드'}
        })
        self.assertEqual(res1['media_id'], res2['media_id'])
        self.assertTrue(res2.get('deduplicated'))

        # 3. Quota check: synthesize approaching quota limit
        # Inject existing media records up to quota limit (15MB)
        with self.service.connection() as db:
            dummy_content = b'\x89PNG\r\n\x1a\n' + b'\x00' * 100
            db.execute(
                '''INSERT INTO answer_media(id, assignment_id, student_id, media_type, file_name, mime_type, byte_size, sha256, content, created_at)
                   VALUES ('fake-large', ?, ?, 'drawing', 'large.png', 'image/png', ?, ?, ?, datetime('now'))''',
                (self.assignment['id'], s1['id'], 15 * 1024 * 1024, 'dummy_sha', dummy_content)
            )

        # Upload should now be rejected due to quota limit
        different_png = TINY_PNG + b'different_salt_bytes'
        with self.assertRaises(EssayError) as ctx:
            self.service.upload_answer_media(s1['id'], {
                'assignment_id': self.assignment['id'],
                'media_type': 'drawing',
                'file_name': 'quota_overflow.png',
                'mime_type': 'image/png',
                'base64': base64.b64encode(different_png).decode()
            })
        self.assertIn('총 허용 용량', str(ctx.exception))

        # 4. Media Integrity Verification tool
        integrity = self.service.verify_media_integrity()
        self.assertEqual(integrity['status'], 'corrupt')  # due to the synthetic mismatch row
        self.assertIn('fake-large', integrity['corrupt_ids'])

        # Clean up the synthetic bad row and verify healthy status
        with self.service.connection() as db:
            db.execute("DELETE FROM answer_media WHERE id='fake-large'")
        healthy_integrity = self.service.verify_media_integrity()
        self.assertEqual(healthy_integrity['status'], 'valid')
        self.assertEqual(len(healthy_integrity['corrupt_ids']), 0)

    # --------------------------------------------------------------------------
    # W12 Private Media Download Authorization
    # --------------------------------------------------------------------------
    def test_w12_private_media_download_authorization(self):
        s1, s2 = self.students[0], self.students[1]
        b64_png = base64.b64encode(TINY_PNG).decode()
        upload = self.service.upload_answer_media(s1['id'], {
            'assignment_id': self.assignment['id'],
            'media_type': 'drawing',
            'file_name': 'private.png',
            'mime_type': 'image/png',
            'base64': b64_png
        })
        mid = upload['media_id']

        # 1. Owner student can download
        media_rec = self.service.get_answer_media({'id': s1['id'], 'role': 'student'}, mid)
        self.assertEqual(media_rec['content'], TINY_PNG)

        # 2. Teacher can download
        teacher_rec = self.service.get_answer_media({'id': self.teacher['id'], 'role': 'teacher'}, mid)
        self.assertEqual(teacher_rec['content'], TINY_PNG)

        # 3. Foreign student CANNOT download (403 Forbidden)
        with self.assertRaises(EssayError) as ctx:
            self.service.get_answer_media({'id': s2['id'], 'role': 'student'}, mid)
        self.assertEqual(ctx.exception.status, 403)

    def test_w12_media_ownership_and_assignment_verification(self):
        s1, s2 = self.students[0], self.students[1]
        b64_png = base64.b64encode(TINY_PNG).decode()
        upload = self.service.upload_answer_media(s1['id'], {
            'assignment_id': self.assignment['id'],
            'media_type': 'drawing',
            'file_name': 'student1_sketch.png',
            'mime_type': 'image/png',
            'base64': b64_png
        })
        mid1 = upload['media_id']

        # 1. Foreign student (s2) attempting to link s1's media_id is rejected with 403
        with self.assertRaises(EssayError) as ctx:
            self.service.save(s2['id'], {
                'assignment_id': self.assignment['id'],
                'body': '다른 학생 미디어를 훔쳐 쓰려는 시도',
                'expected_version': 0,
                'submit': True,
                'media_ids': [mid1]
            })
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn('다른 학생의 미디어 자료', str(ctx.exception))

        # 2. Saving with non-existent media_id raises 404
        with self.assertRaises(EssayError) as ctx:
            self.service.save(s1['id'], {
                'assignment_id': self.assignment['id'],
                'body': '존재하지 않는 미디어 연결',
                'expected_version': 0,
                'submit': False,
                'media_ids': ['non-existent-mid']
            })
        self.assertEqual(ctx.exception.status, 404)

        # 3. Create a second assignment and upload media there
        problem2 = self.service.problem(self.teacher['id'], {
            'problem': {'title': '두 번째 과제', 'subject': '과학', 'body': '온도 측정'},
            'rubrics': [{'label': '측정', 'max_score': 3}]
        })
        asgn2 = self.service.assignment(self.teacher['id'], {
            'class_id': self.cls['id'],
            'problem_id': problem2['id'],
            'status': 'published'
        })
        upload2 = self.service.upload_answer_media(s1['id'], {
            'assignment_id': asgn2['id'],
            'media_type': 'drawing',
            'file_name': 'asgn2_sketch.png',
            'mime_type': 'image/png',
            'base64': b64_png
        })
        mid2 = upload2['media_id']

        # Saving answer for assignment 1 using mid2 (from assignment 2) is rejected with 400
        with self.assertRaises(EssayError) as ctx:
            self.service.save(s1['id'], {
                'assignment_id': self.assignment['id'],
                'body': '다른 과제의 미디어 연결 시도',
                'expected_version': 0,
                'submit': True,
                'media_ids': [mid2]
            })
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn('해당 과제의 미디어 자료만', str(ctx.exception))

        # 4. Valid save with s1's own media succeeds
        res = self.service.save(s1['id'], {
            'assignment_id': self.assignment['id'],
            'body': '정상적인 내 미디어 첨부 답안',
            'expected_version': 0,
            'submit': True,
            'media_ids': [mid1]
        })
        self.assertEqual(res['version'], 1)
        self.assertEqual(res['status'], 'submitted')

    def test_w12_media_download_security_headers_and_csp(self):
        s1 = self.students[0]
        token, _ = self.service.login({'login': 'teacher-stage3', 'password': 'stage3-teacher-password'})

        upload = self.service.upload_answer_media(s1['id'], {
            'assignment_id': self.assignment['id'],
            'media_type': 'drawing',
            'file_name': 'chart.png',
            'mime_type': 'image/png',
            'base64': base64.b64encode(TINY_PNG).decode()
        })
        mid = upload['media_id']

        # Test media-download via essay_api.dispatch
        handler = MockHandler(
            path=f'/api/essay/media-download?id={mid}&assignment_id={self.assignment["id"]}',
            method='GET',
            cookie=f'essay_session={token}'
        )
        handled = essay_api.dispatch(handler)
        self.assertTrue(handled)
        self.assertEqual(handler.status, 200)
        self.assertEqual(handler.response_headers.get('Content-Security-Policy'), "default-src 'none'; sandbox")
        self.assertEqual(handler.response_headers.get('X-Content-Type-Options'), "nosniff")
        self.assertTrue(handler.response_headers.get('Content-Disposition', '').startswith('inline;'))

    # --------------------------------------------------------------------------
    # W13 Touch Drawing & Shapes Input (Integration with Answer Versions)
    # --------------------------------------------------------------------------
    def test_w13_drawing_attached_to_answer_version(self):
        s1 = self.students[0]
        # Upload drawing media
        upload = self.service.upload_answer_media(s1['id'], {
            'assignment_id': self.assignment['id'],
            'media_type': 'drawing',
            'file_name': 'evaporation_sketch.png',
            'mime_type': 'image/png',
            'base64': base64.b64encode(TINY_PNG).decode(),
            'metadata': {'alt_text': '비커 속 물 수위 변화 스케치', 'strokes_count': 12}
        })
        mid = upload['media_id']

        # 1. Submit drawing without text body -> automatically gets standard indicator
        res1 = self.service.save(s1['id'], {
            'assignment_id': self.assignment['id'],
            'body': '',
            'expected_version': 0,
            'submit': True,
            'media_ids': [mid]
        })
        self.assertEqual(res1['version'], 1)
        self.assertEqual(res1['status'], 'submitted')

        # 2. Verify version detail contains media attachment
        detail = self.service.detail(s1['id'], self.assignment['id'])
        self.assertEqual(detail['version']['body'], '[미디어 표현 답안]')
        self.assertIn('media', detail['version'])
        self.assertEqual(len(detail['version']['media']), 1)
        self.assertEqual(detail['version']['media'][0]['id'], mid)
        self.assertEqual(detail['version']['media'][0]['metadata']['alt_text'], '비커 속 물 수위 변화 스케치')

        # 3. Verify teacher submissions view also includes student version media
        subs = self.service.submissions(self.teacher['id'], self.assignment['id'])
        s1_sub = next(s for s in subs['students'] if s['student_id'] == s1['id'])
        self.assertIsNotNone(s1_sub['version'])
        self.assertIn('media', s1_sub['version'])
        self.assertEqual(s1_sub['version']['media'][0]['id'], mid)

    # --------------------------------------------------------------------------
    # W14 Selective STT Prototype & Transcripts
    # --------------------------------------------------------------------------
    def test_w14_selective_stt_transcripts(self):
        s1, s2 = self.students[0], self.students[1]

        # 1. Save STT transcript draft
        res = self.service.save_transcript_draft(s1['id'], {
            'assignment_id': self.assignment['id'],
            'raw_transcript': '물이 햇볕을 받아서 날라갔어요',
            'edited_transcript': '물이 햇볕을 받아서 수증기로 변해 날아갔어요.',
            'confidence': 0.88,
            'client_engine': 'browser-web-speech'
        })
        self.assertIn('transcript_id', res)
        self.assertEqual(res['version'], 1)

        # 2. Confirm student's answer body was NOT overwritten
        detail = self.service.detail(s1['id'], self.assignment['id'])
        # No answer was saved yet, version is None
        self.assertIsNone(detail['version'])

        # 3. List transcripts
        transcripts = self.service.list_transcripts(s1['id'], self.assignment['id'])
        self.assertEqual(len(transcripts), 1)
        self.assertEqual(transcripts[0]['edited_transcript'], '물이 햇볕을 받아서 수증기로 변해 날아갔어요.')

        # 4. Foreign student cannot list another student's transcripts
        with self.assertRaises(EssayError) as ctx:
            self.service.list_transcripts(s2['id'], self.assignment['id'], student_id=s1['id'])
        self.assertEqual(ctx.exception.status, 403)

    @patch.object(EssayService, 'is_local_ocr_available', return_value=False)
    def test_w14_worksheet_photo_and_ocr_boundary(self, _mock_ocr):
        s1 = self.students[0]

        # 0. Existing answer setup to verify it is NOT overwritten
        self.service.save(s1['id'], {
            'assignment_id': self.assignment['id'],
            'body': '학생이 키보드로 직접 작성한 소중한 기존 답안',
            'expected_version': 0,
            'submit': False
        })
        detail_before = self.service.detail(s1['id'], self.assignment['id'])
        self.assertEqual(detail_before['version']['body'], '학생이 키보드로 직접 작성한 소중한 기존 답안')

        # 1. OCR engine check: local OCR is not installed, no external network requests made
        self.assertFalse(self.service.is_local_ocr_available())

        # 2. Uploading photo alone does NOT create or store any transcript in answer_transcripts
        upload = self.service.upload_answer_media(s1['id'], {
            'assignment_id': self.assignment['id'],
            'media_type': 'ocr_photo',
            'file_name': 'worksheet_photo.jpg',
            'mime_type': 'image/jpeg',
            'base64': base64.b64encode(TINY_JPEG).decode(),
            'metadata': {'source': 'student_worksheet_photo'}
        })
        self.assertIn('media_id', upload)
        photo_mid = upload['media_id']

        transcripts = self.service.list_transcripts(s1['id'], self.assignment['id'])
        self.assertEqual(len(transcripts), 0, "Photo upload alone must not create transcripts")

        # 3. Attempting to save OCR transcript draft without local OCR engine is rejected with 501
        with self.assertRaises(EssayError) as ctx:
            self.service.save_transcript_draft(s1['id'], {
                'assignment_id': self.assignment['id'],
                'media_id': photo_mid,
                'source_type': 'ocr',
                'raw_transcript': '[학습지 손글씨 인식 결과 (시제품)] 임의 문장',
                'edited_transcript': '[학습지 손글씨 인식 결과 (시제품)] 임의 문장',
                'status': 'draft'
            })
        self.assertEqual(ctx.exception.status, 501)
        self.assertIn('로컬 OCR 엔진이 설치되지 않아', str(ctx.exception))

        # 4. Verify fixed dummy example sentences NEVER exist in transcripts or answers
        with self.service.read_connection() as db:
            rows = db.execute("SELECT raw_transcript, edited_transcript FROM answer_transcripts WHERE assignment_id=?", (self.assignment['id'],)).fetchall()
            for r in rows:
                self.assertNotIn('손글씨 인식 결과', r['raw_transcript'])
                self.assertNotIn('손글씨 인식 결과', r['edited_transcript'])

        # 5. Existing answer body was NOT overwritten by photo upload or OCR
        detail_after = self.service.detail(s1['id'], self.assignment['id'])
        self.assertEqual(detail_after['version']['body'], '학생이 키보드로 직접 작성한 소중한 기존 답안')

    # --------------------------------------------------------------------------
    # W15 Support Profile Accommodations & Permission Tests
    # --------------------------------------------------------------------------
    def test_w15_support_profile_accommodations(self):
        s1, s2 = self.students[0], self.students[1]

        # 1. Teacher configures accommodation settings
        saved = self.service.save_support_profile(self.teacher['id'], {
            'class_id': self.cls['id'],
            'student_id': s1['id'],
            'preferred_response_mode': 'mixed',
            'tts_enabled': True,
            'dictionary_enabled': True
        })
        self.assertTrue(saved['ok'])

        # 2. Verify clinical/diagnostic labels are rejected to protect student privacy
        with self.assertRaises(EssayError) as ctx:
            self.service.save_support_profile(self.teacher['id'], {
                'class_id': self.cls['id'],
                'student_id': s1['id'],
                'notes': '학생이 ADHD 증상이 있어 집중이 어려움'
            })
        self.assertIn('의학적·임상적 진단명', str(ctx.exception))

        # 3. Student can retrieve their own profile
        profile = self.service.get_support_profile({'id': s1['id'], 'role': 'student'}, s1['id'])
        self.assertTrue(profile['tts_enabled'])
        self.assertEqual(profile['preferred_response_mode'], 'mixed')

        # 4. Student CANNOT retrieve another student's profile (403 Forbidden)
        with self.assertRaises(EssayError) as ctx:
            self.service.get_support_profile({'id': s2['id'], 'role': 'student'}, s1['id'])
        self.assertEqual(ctx.exception.status, 403)

    def test_w15_support_profile_permissions(self):
        s1, s2 = self.students[0], self.students[1]

        # Register a second teacher and second class with a student
        teacher2 = self.service.register_teacher({
            'login': 'teacher-other',
            'name': '이선생',
            'password': 'teacher-other-pass'
        })
        cls2 = self.service.new_class(teacher2['id'], {'name': '4학년 2반'})
        s_other = self.service.student(teacher2['id'], {
            'class_id': cls2['id'],
            'name': '타학급학생',
            'number': '1'
        })

        # Save support profile for s1 in self.cls
        self.service.save_support_profile(self.teacher['id'], {
            'class_id': self.cls['id'],
            'student_id': s1['id'],
            'preferred_response_mode': 'mixed',
            'tts_enabled': True,
            'dictionary_enabled': True
        })

        # Requirement 1: Teacher query without class_id is rejected (HTTP 400)
        with self.assertRaises(EssayError) as ctx:
            self.service.get_support_profile(self.teacher['id'], student_id=s1['id'], class_id=None)
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn('학급 ID가 필요합니다', str(ctx.exception))

        # Requirement 2: Query for student in another teacher's class is rejected (HTTP 403)
        with self.assertRaises(EssayError) as ctx:
            self.service.get_support_profile(self.teacher['id'], student_id=s_other['id'], class_id=cls2['id'])
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn('공동 학급 권한이 없거나 종료되었습니다', str(ctx.exception))

        # Requirement 3: Teacher query for a student NOT in their class is rejected (HTTP 403)
        # (self.teacher owns self.cls, but s_other belongs to cls2)
        with self.assertRaises(EssayError) as ctx:
            self.service.get_support_profile(self.teacher['id'], student_id=s_other['id'], class_id=self.cls['id'])
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn('해당 학급에 속한 활성 학생이 아닙니다', str(ctx.exception))

        # Requirement 4: Teacher query for active student in own class succeeds
        prof = self.service.get_support_profile(self.teacher['id'], student_id=s1['id'], class_id=self.cls['id'])
        self.assertEqual(prof['student_id'], s1['id'])
        self.assertEqual(prof['class_id'], self.cls['id'])
        self.assertEqual(prof['preferred_response_mode'], 'mixed')
        self.assertTrue(prof['tts_enabled'])

        # Requirement 5: Student querying self succeeds; querying other student is rejected (HTTP 403)
        student_own = self.service.get_support_profile({'id': s1['id'], 'role': 'student'}, student_id=s1['id'])
        self.assertEqual(student_own['student_id'], s1['id'])

        with self.assertRaises(EssayError) as ctx:
            self.service.get_support_profile({'id': s1['id'], 'role': 'student'}, student_id=s2['id'])
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn('다른 학생의 지원 프로필은 열람할 수 없습니다', str(ctx.exception))

        # Requirement 6: HTTP API route enforces the exact same permission rules
        t1_token, _ = self.service.login({'login': 'teacher-stage3', 'password': 'stage3-teacher-password'})
        t2_token, _ = self.service.login({'login': 'teacher-other', 'password': 'teacher-other-pass'})

        # 6-a. Missing class_id on teacher query -> 400
        h_no_cls = MockHandler(
            path=f'/api/essay/support-profile?student_id={s1["id"]}',
            method='GET',
            cookie=f'essay_session={t1_token}'
        )
        essay_api.dispatch(h_no_cls)
        self.assertEqual(h_no_cls.status, 400)

        # 6-b. Teacher 2 querying Teacher 1's class -> 403
        h_foreign_cls = MockHandler(
            path=f'/api/essay/support-profile?student_id={s1["id"]}&class_id={self.cls["id"]}',
            method='GET',
            cookie=f'essay_session={t2_token}'
        )
        essay_api.dispatch(h_foreign_cls)
        self.assertEqual(h_foreign_cls.status, 403)

        # 6-c. Teacher 1 querying student not in their class -> 403
        h_non_member = MockHandler(
            path=f'/api/essay/support-profile?student_id={s_other["id"]}&class_id={self.cls["id"]}',
            method='GET',
            cookie=f'essay_session={t1_token}'
        )
        essay_api.dispatch(h_non_member)
        self.assertEqual(h_non_member.status, 403)

        # 6-d. Teacher 1 querying valid member -> 200
        h_valid = MockHandler(
            path=f'/api/essay/support-profile?student_id={s1["id"]}&class_id={self.cls["id"]}',
            method='GET',
            cookie=f'essay_session={t1_token}'
        )
        essay_api.dispatch(h_valid)
        self.assertEqual(h_valid.status, 200)
        self.assertEqual(h_valid.response_payload['student_id'], s1['id'])

        # 6-e. Student 1 querying Student 2 via API -> 403
        with self.service.connection() as db:
            import secrets
            s_salt = secrets.token_hex(16)
            from 서버.essay_service import digest
            db.execute("INSERT OR REPLACE INTO essay_credentials VALUES (?,?,?,?)", (s1['id'], 'student1-login', s_salt, digest('student1-pass', s_salt)))
        s1_token, _ = self.service.login({'login': 'student1-login', 'password': 'student1-pass'})

        h_stu_foreign = MockHandler(
            path=f'/api/essay/support-profile?student_id={s2["id"]}',
            method='GET',
            cookie=f'essay_session={s1_token}'
        )
        essay_api.dispatch(h_stu_foreign)
        self.assertEqual(h_stu_foreign.status, 403)

        # 6-f. Student 1 querying own profile via API -> 200
        h_stu_self = MockHandler(
            path='/api/essay/support-profile',
            method='GET',
            cookie=f'essay_session={s1_token}'
        )
        essay_api.dispatch(h_stu_self)
        self.assertEqual(h_stu_self.status, 200)
        self.assertEqual(h_stu_self.response_payload['student_id'], s1['id'])

    # --------------------------------------------------------------------------
    # W17 Teacher Voice Feedback with Mandatory Text Alternative
    # --------------------------------------------------------------------------
    def test_w17_teacher_voice_feedback_and_text_alternative(self):
        s1, s2 = self.students[0], self.students[1]

        # Teacher uploads audio feedback blob
        upload = self.service.upload_answer_media(self.teacher['id'], {
            'assignment_id': self.assignment['id'],
            'media_type': 'voice_feedback',
            'file_name': 'teacher_voice.webm',
            'mime_type': 'audio/webm',
            'base64': base64.b64encode(TINY_WEBM_AUDIO).decode()
        })
        mid = upload['media_id']

        # 1. Rejects if text alternative is missing or empty (Accessibility mandate)
        with self.assertRaises(EssayError) as ctx:
            self.service.save_voice_feedback(self.teacher['id'], {
                'assignment_id': self.assignment['id'],
                'student_id': s1['id'],
                'media_id': mid,
                'text_alternative': '   '
            })
        self.assertIn('대체 텍스트', str(ctx.exception))

        # 2. Saves valid voice feedback with text alternative
        res = self.service.save_voice_feedback(self.teacher['id'], {
            'assignment_id': self.assignment['id'],
            'student_id': s1['id'],
            'media_id': mid,
            'text_alternative': '증발의 개념을 일상 경험과 잘 연결했어요. 다음에는 온도의 영향도 함께 생각해 보세요.',
            'is_public': True
        })
        self.assertIn('feedback_id', res)

        # 3. Student s1 retrieves their voice feedback
        vf = self.service.get_voice_feedback({'id': s1['id'], 'role': 'student'}, self.assignment['id'], s1['id'])
        self.assertTrue(vf['has_feedback'])
        self.assertEqual(vf['media_id'], mid)
        self.assertIn('증발의 개념', vf['text_alternative'])

        # 4. Student s2 CANNOT access s1's voice feedback (403 Forbidden)
        with self.assertRaises(EssayError) as ctx:
            self.service.get_voice_feedback({'id': s2['id'], 'role': 'student'}, self.assignment['id'], s1['id'])
        self.assertEqual(ctx.exception.status, 403)

    # --------------------------------------------------------------------------
    # W19 Teacher-Approved Peer Feedback Full Workflow
    # --------------------------------------------------------------------------
    def test_w19_peer_feedback_lifecycle(self):
        s1, s2, s3, s4 = self.students[0], self.students[1], self.students[2], self.students[3]

        # 1. Students submit answers
        for s, txt in zip(self.students, [
            '햇볕을 받으면 물이 따뜻해져서 수증기로 더 빨리 날아갑니다.',
            '물이 공기 중으로 사라지는 현상을 증발이라고 합니다.',
            '비커의 물이 줄어드는 것은 물이 수증기가 되었기 때문입니다.',
            '증발은 끓지 않아도 액체 표면에서 일어납니다.'
        ]):
            self.service.save(s['id'], {
                'assignment_id': self.assignment['id'],
                'body': txt,
                'expected_version': 0,
                'submit': True
            })

        # 2. Teacher assigns peer review pairs
        assign_res = self.service.assign_peer_pairs(self.teacher['id'], {'assignment_id': self.assignment['id']})
        self.assertEqual(assign_res['pairs_count'], 4)

        # 3. Reviewer s1 checks their peer review task
        task = self.service.get_peer_review_task(s1['id'], self.assignment['id'])
        self.assertTrue(task['has_task'])
        # Crucial privacy requirement: Real student name/number must NEVER be disclosed to reviewer
        self.assertEqual(task['reviewee_name'], '동료 학생')
        self.assertIsNotNone(task['reviewer_alias'])
        self.assertTrue(task['target_has_submitted'])
        self.assertGreater(len(task['target_answer_body']), 0)

        # 4. Reviewer s1 submits peer feedback
        submit_res = self.service.submit_peer_review(s1['id'], {
            'pair_id': task['pair_id'],
            'praise_text': '증발이라는 낱말을 알맞게 사용해서 설명이 훌륭해요!',
            'feedback_text': '햇볕이 없는 곳에서도 증발이 일어나는지 덧붙이면 더 좋을 것 같아요.'
        })
        self.assertEqual(submit_res['status'], 'pending_review')

        # 5. Teacher Approval Gate: unapproved review is COMPLETELY INVISIBLE to reviewee
        with self.service.read_connection() as db:
            pair_row = db.execute("SELECT reviewee_id FROM peer_review_pairs WHERE id=?", (task['pair_id'],)).fetchone()
            target_reviewee_id = pair_row['reviewee_id']

        rec_before = self.service.get_received_peer_reviews(target_reviewee_id, self.assignment['id'])
        self.assertEqual(len(rec_before), 0, "Unapproved peer feedback must not be shown to student")

        # 6. Teacher moderates peer review
        teacher_list = self.service.list_peer_reviews_for_teacher(self.teacher['id'], self.assignment['id'])
        self.assertGreaterEqual(len(teacher_list), 1)
        target_item = next(r for r in teacher_list if r['id'] == submit_res['review_id'])
        self.assertEqual(target_item['status'], 'pending_review')
        # Teacher CAN see real names for classroom guidance
        self.assertIn('학생', target_item['reviewer_name'])

        # Teacher approves and marks as exemplary
        self.service.moderate_peer_review(self.teacher['id'], {
            'review_id': target_item['id'],
            'action': 'approve'
        })
        self.service.moderate_peer_review(self.teacher['id'], {
            'review_id': target_item['id'],
            'action': 'mark_exemplary'
        })

        # 7. Now reviewee sees the approved peer review
        rec_after = self.service.get_received_peer_reviews(target_reviewee_id, self.assignment['id'])
        self.assertEqual(len(rec_after), 1)
        r_item = rec_after[0]
        self.assertEqual(r_item['status'], 'approved')
        self.assertTrue(r_item['is_exemplary'])
        self.assertEqual(r_item['reviewer_alias'], task['reviewer_alias'])
        # Anonymity guarantee: Reviewer real ID or real name must NEVER be exposed to reviewee
        self.assertNotIn('reviewer_id', r_item)
        self.assertNotIn('reviewer_name', r_item)

        # 8. Report inappropriate content: reviewee reports the comment
        report_res = self.service.report_peer_review(target_reviewee_id, {
            'review_id': r_item['id'],
            'reason': '친구가 보낸 말이 약간 오해될 수 있어요.'
        })
        self.assertEqual(report_res['status'], 'reported')

        # 9. Reported review is IMMEDIATELY hidden from student view
        rec_reported = self.service.get_received_peer_reviews(target_reviewee_id, self.assignment['id'])
        self.assertEqual(len(rec_reported), 0)

        # 10. Zero Score Impact Guarantee: Peer review does not alter student's grading scores or level
        subs = self.service.submissions(self.teacher['id'], self.assignment['id'])
        for s in subs['students']:
            self.assertIsNone(s['grade'], "Peer reviews must not generate or alter official teacher grades")


if __name__ == '__main__':
    unittest.main()
