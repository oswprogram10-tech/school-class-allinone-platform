"""Focused review regressions; synthetic databases and in-memory archives only."""
import base64
import io
import hashlib
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import zipfile

import test_essay_stage3 as media_fixture
TINY_PNG = media_fixture.TINY_PNG
from 서버.essay_service import EssayError
from cloud.identity import IdentityError
from cloud.inquiry_file_validation import InquiryFileValidationMixin
from cloud.server_game_package import validate_hashed_requirements
from cloud.evaluation_ai_live import EvaluationAILiveWorkflowMixin
from test_firebase_learning_extensions import MockFirestore
from types import SimpleNamespace


class MediaReviewRegressions(unittest.TestCase):
    setUp = media_fixture.EssayStage3Tests.setUp
    tearDown = media_fixture.EssayStage3Tests.tearDown

    def upload(self, extra=b''):
        return self.service.upload_answer_media(self.students[0]['id'], {
            'assignment_id': self.assignment['id'], 'media_type': 'drawing',
            'file_name': 'drawing.png', 'mime_type': 'image/png',
            'base64': base64.b64encode(TINY_PNG + extra).decode(),
        })['media_id']

    def test_submitted_media_is_immutable_even_for_identical_body_and_receipt(self):
        first, second = self.upload(), self.upload(b'another')
        payload = dict(assignment_id=self.assignment['id'], body='same', expected_version=0,
                       submit=True, media_ids=[first], request_id='review-media-request')
        saved = self.service.save(self.students[0]['id'], payload)
        self.assertEqual(saved, self.service.save(self.students[0]['id'], payload))
        for request in (dict(payload, media_ids=[second]),
                        dict(payload, media_ids=[first, second], request_id='new-request')):
            with self.assertRaises(EssayError) as error:
                self.service.save(self.students[0]['id'], request)
            self.assertEqual(error.exception.status, 409)
        detail = self.service.detail(self.students[0]['id'], self.assignment['id'])
        self.assertEqual([m['id'] for m in detail['version']['media']], [first])

    def test_invalid_media_does_not_commit_an_answer_version(self):
        with self.assertRaises(EssayError):
            self.service.save(self.students[0]['id'], dict(assignment_id=self.assignment['id'],
                body='draft', expected_version=0, media_ids=['missing']))
        with self.service.read_connection() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM answer_versions').fetchone()[0], 0)

    def test_duplicate_media_reuses_id_at_full_quota(self):
        mid = self.upload()
        with self.service.connection() as db:
            db.execute('UPDATE answer_media SET byte_size=? WHERE id=?', (15 * 1024 * 1024, mid))
        self.assertEqual(self.upload(), mid)

    def test_students_cannot_start_full_media_audit(self):
        with self.assertRaises(EssayError) as error:
            self.service.verify_media_integrity(self.students[0]['id'])
        self.assertEqual(error.exception.status, 403)
        self.assertEqual(self.service.verify_media_integrity(self.teacher['id'])['total_count'], 0)


class ToolAndArchiveReviewRegressions(unittest.TestCase):
    def test_cached_ai_proposals_keep_simulated_or_unknown_provenance(self):
        service = EvaluationAILiveWorkflowMixin()
        service.db = MockFirestore()
        service._teacher = lambda actor: 'teacher'
        service.assessment = SimpleNamespace(submissions=lambda *_: {'assignment': {'class_id': 'class-one'}})
        service._ai_provider_ready = lambda *_: ('openai', 'model-one', 'synthetic-key')
        service.ai_batch_preview = lambda *_: {'preview_hash': 'reviewed-hash', 'total_count': 1,
            'skipped': [], 'items': [{'student_id': 'student-one', 'version_id': 'version-one'}]}
        request_id = hashlib.sha256(b'assignment-one:student-one:version-one:batch:openai:model-one').hexdigest()
        proposal_id = hashlib.sha256(('teacher:' + request_id).encode()).hexdigest()
        ref = service.db.collection('aiProposals').document(proposal_id)
        for simulated in (True, None, False):
            row = {'owner_id': 'teacher', 'state': 'ready', 'provider_id': 'openai', 'model': 'model-one'}
            if simulated is not None: row['is_simulated'] = simulated
            ref.set(row)
            result = service.ai_batch_propose({'id': 'teacher'}, {'assignment_id': 'assignment-one',
                'items': [], 'reviewed': True, 'confirm_external': True, 'preview_hash': 'reviewed-hash'})
            self.assertEqual(result['is_simulated'], simulated is not False)
            self.assertEqual(result['external_api_connected'], simulated is False)

    def test_pptx_limits_are_checked_before_reading_any_xml(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('ppt/slide1.xml', b'x' * (2 * 1024 * 1024))
        with patch.object(zipfile.ZipFile, 'read', side_effect=AssertionError('decompressed first')):
            with self.assertRaises(IdentityError) as error:
                InquiryFileValidationMixin()._sanitize_pptx(stream.getvalue())
        self.assertEqual(error.exception.code, 'SUSPICIOUS_COMPRESSION_RATIO')

    def test_unmatched_pattern_fails_instead_of_reporting_success(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, '-B', 'scripts/online_stage2_regression.py',
            '--pattern', 'test_review_definitely_missing.py'], cwd=root, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'No tests matched pattern', result.stderr)

    def test_python_recipe_requires_pins_and_hashes(self):
        with self.assertRaises(IdentityError):
            validate_hashed_requirements('flask>=3.0\n')
        with self.assertRaises(IdentityError):
            validate_hashed_requirements('flask==3.0.0\n')
        for newline in ('\n', '\r\n'):
            validate_hashed_requirements('flask==3.0.0 ' + chr(92) + newline + ' --hash=sha256:' + 'e' * 64 + newline)


if __name__ == '__main__':
    unittest.main()
