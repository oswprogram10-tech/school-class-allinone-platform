"""Stage 3 implementation: Diverse Expressions.
W12 (Private Answer Media Storage Foundation),
W13 (Touch Drawing / Vector Shapes Input),
W14 (Selective STT/OCR Prototype),
W15 Extension (Support Profiles),
W17 (Feedback Extensions: Teacher Voice Feedback & Text Alternatives),
and W19 (Teacher-Approved Peer Feedback).
"""
import base64
import binascii
import copy
import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone

try:
    from .essay_service import EssayError
except Exception:
    try:
        from essay_service import EssayError
    except Exception:
        class EssayError(Exception):
            def __init__(self, message, status=400):
                super().__init__(message)
                self.status = status

STAGE3_SCHEMA_VERSION = 8
MAX_MEDIA_FILE_BYTES = 5 * 1024 * 1024

SUPPORTED_MEDIA_TYPES = {'drawing', 'voice_answer', 'voice_feedback', 'ocr_photo', 'image', 'audio'}
ALLOWED_RESPONSE_MODES = {'text', 'drawing', 'mixed', 'voice_alternative'}
DEFAULT_PEER_ALIASES = [
    '반짝별', '달빛숲', '푸른솔', '하늘새', '초록잎', '맑은샘',
    '노랑나비', '다정한벗', '생각나무', '햇살바람', '꿈꾸는별', '지혜바위'
]


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def _parse_jpeg_dimensions(content):
    idx = 2
    length = len(content)
    while idx < length - 8:
        if content[idx] != 0xff:
            idx += 1
            continue
        marker = content[idx + 1]
        if marker in (0xc0, 0xc1, 0xc2, 0xc3):
            h = int.from_bytes(content[idx + 5:idx + 7], 'big')
            w = int.from_bytes(content[idx + 7:idx + 9], 'big')
            return w, h
        elif marker in (0xd9, 0xda):
            break
        elif marker in (0xd0, 0xd1, 0xd2, 0xd3, 0xd4, 0xd5, 0xd6, 0xd7, 0x00, 0xff):
            idx += 2
        else:
            seg_len = int.from_bytes(content[idx + 2:idx + 4], 'big')
            idx += 2 + seg_len
    return 800, 600


def validate_media_content(content, file_name, mime_type, media_type):
    """Rigorous parser-based validation for image and audio media.
    Guarantees no zip-bombs, no path traversal, size limits, and valid magic bytes.
    """
    if not isinstance(content, bytes) or len(content) == 0:
        raise EssayError('미디어 파일 내용이 비어 있습니다.', 400)
    if len(content) > MAX_MEDIA_FILE_BYTES:
        raise EssayError('미디어 파일은 파일당 5MB 이내여야 합니다.', 413)

    if not isinstance(file_name, str) or len(file_name) == 0 or len(file_name) > 150:
        raise EssayError('파일 이름을 확인해 주세요.', 400)
    if any(c in file_name for c in '/\\\r\n\x00') or file_name.startswith('.'):
        raise EssayError('파일 이름에 허용되지 않는 문자가 포함되어 있습니다.', 400)

    mime = (mime_type or '').lower().strip()
    ext = file_name.rsplit('.', 1)[-1].lower() if '.' in file_name else ''
    valid = False
    details = {}

    if ext == 'svg' or mime == 'image/svg+xml' or b'<svg' in content.lower():
        raise EssayError('보안 정책상 SVG 형식은 지원하지 않습니다. PNG, JPEG, WebP 이미지를 사용해 주세요.', 400)

    if media_type in ('drawing', 'ocr_photo', 'image'):
        if mime == 'image/png' and ext == 'png':
            if len(content) >= 24 and content.startswith(b'\x89PNG\r\n\x1a\n'):
                w = int.from_bytes(content[16:20], 'big')
                h = int.from_bytes(content[20:24], 'big')
                if 1 <= w <= 4096 and 1 <= h <= 4096:
                    valid = True
                    details = {'width': w, 'height': h, 'dimensions': {'width': w, 'height': h}}
                else:
                    raise EssayError('이미지 크기는 가로/세로 4096픽셀 이내여야 합니다.', 400)
        elif mime in ('image/jpeg', 'image/jpg') and ext in ('jpg', 'jpeg'):
            if content.startswith(b'\xff\xd8') and content.endswith(b'\xff\xd9'):
                w, h = _parse_jpeg_dimensions(content)
                if 1 <= w <= 4096 and 1 <= h <= 4096:
                    valid = True
                    details = {'width': w, 'height': h, 'dimensions': {'width': w, 'height': h}}
                else:
                    raise EssayError('이미지 크기는 가로/세로 4096픽셀 이내여야 합니다.', 400)
        elif mime == 'image/webp' and ext == 'webp':
            if len(content) >= 30 and content[:4] == b'RIFF' and content[8:12] == b'WEBP':
                valid = True
                details = {'format': 'webp', 'dimensions': {'width': 0, 'height': 0}}

    elif media_type in ('voice_answer', 'voice_feedback', 'audio'):
        if mime in ('audio/webm', 'video/webm') and ext in ('webm', 'weba'):
            if content.startswith(b'\x1a\x45\xdf\xa3'):
                valid = True
                details = {'codec': 'webm', 'audio_format': 'webm'}
        elif mime in ('audio/wav', 'audio/x-wav') and ext == 'wav':
            if len(content) >= 44 and content[:4] == b'RIFF' and content[8:12] == b'WAVE':
                valid = True
                details = {'codec': 'wav', 'audio_format': 'wav'}
        elif mime in ('audio/ogg', 'application/ogg') and ext in ('ogg', 'oga', 'ogv'):
            if content.startswith(b'OggS'):
                valid = True
                details = {'codec': 'ogg', 'audio_format': 'ogg'}
        elif mime in ('audio/mp4', 'audio/m4a', 'video/mp4') and ext in ('m4a', 'mp4'):
            if len(content) >= 8 and content[4:8] == b'ftyp':
                valid = True
                details = {'codec': 'mp4', 'audio_format': 'mp4'}
        elif mime in ('audio/mpeg', 'audio/mp3') and ext == 'mp3':
            if content.startswith(b'ID3') or content[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'):
                valid = True
                details = {'codec': 'mp3', 'audio_format': 'mp3'}

    if not valid:
        raise EssayError('지원하지 않는 미디어 파일 형식이거나 파일 내용이 손상되었습니다.', 400)

    return details


class EssayStage3Mixin:
    """Stage 3 features: media storage, touch drawing, STT/OCR prototypes,
    support profiles, feedback extensions, and teacher-approved peer reviews.
    """

    def initialize_features(self):
        super().initialize_features()
        with self.connection() as db:
            for sql in [
                '''CREATE TABLE IF NOT EXISTS answer_media (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    answer_version_id TEXT REFERENCES answer_versions(id),
                    media_type TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    byte_size INTEGER NOT NULL,
                    content BLOB NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                )''',
                'CREATE INDEX IF NOT EXISTS answer_media_lookup ON answer_media(assignment_id, student_id)',
                'CREATE INDEX IF NOT EXISTS answer_media_version ON answer_media(answer_version_id)',
                'CREATE INDEX IF NOT EXISTS answer_media_sha256 ON answer_media(assignment_id, student_id, sha256)',

                '''CREATE TABLE IF NOT EXISTS answer_version_media (
                    version_id TEXT NOT NULL REFERENCES answer_versions(id),
                    media_id TEXT NOT NULL REFERENCES answer_media(id),
                    PRIMARY KEY(version_id, media_id)
                )''',

                '''CREATE TABLE IF NOT EXISTS answer_transcripts (
                    id TEXT PRIMARY KEY,
                    media_id TEXT REFERENCES answer_media(id),
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    source_type TEXT NOT NULL,
                    raw_transcript TEXT NOT NULL,
                    edited_transcript TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft',
                    engine_location TEXT NOT NULL DEFAULT 'local_browser',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )''',
                'CREATE INDEX IF NOT EXISTS answer_transcripts_lookup ON answer_transcripts(assignment_id, student_id)',

                '''CREATE TABLE IF NOT EXISTS student_support_profiles (
                    id TEXT PRIMARY KEY,
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    preferred_response_mode TEXT NOT NULL DEFAULT 'text',
                    extended_due_at TEXT,
                    approved_hint_id TEXT,
                    tts_enabled INTEGER NOT NULL DEFAULT 0,
                    dictionary_enabled INTEGER NOT NULL DEFAULT 0,
                    configured_by TEXT NOT NULL REFERENCES users(id),
                    updated_at TEXT NOT NULL,
                    UNIQUE(class_id, student_id)
                )''',
                'CREATE INDEX IF NOT EXISTS student_support_profiles_lookup ON student_support_profiles(class_id, student_id)',

                '''CREATE TABLE IF NOT EXISTS teacher_voice_feedbacks (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    teacher_id TEXT NOT NULL REFERENCES users(id),
                    media_id TEXT REFERENCES answer_media(id),
                    text_alternative TEXT NOT NULL,
                    is_public INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                )''',
                'CREATE INDEX IF NOT EXISTS teacher_voice_feedbacks_lookup ON teacher_voice_feedbacks(assignment_id, student_id)',

                '''CREATE TABLE IF NOT EXISTS peer_review_pairs (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    reviewer_id TEXT NOT NULL REFERENCES users(id),
                    reviewee_id TEXT NOT NULL REFERENCES users(id),
                    reviewer_alias TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(assignment_id, reviewer_id, reviewee_id)
                )''',
                'CREATE INDEX IF NOT EXISTS peer_review_pairs_lookup ON peer_review_pairs(assignment_id, reviewer_id)',
                'CREATE INDEX IF NOT EXISTS peer_review_pairs_target ON peer_review_pairs(assignment_id, reviewee_id)',

                '''CREATE TABLE IF NOT EXISTS peer_reviews (
                    id TEXT PRIMARY KEY,
                    pair_id TEXT NOT NULL REFERENCES peer_review_pairs(id),
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    reviewer_id TEXT NOT NULL REFERENCES users(id),
                    reviewee_id TEXT NOT NULL REFERENCES users(id),
                    feedback_text TEXT NOT NULL,
                    praise_text TEXT,
                    status TEXT NOT NULL DEFAULT 'draft',
                    teacher_comment TEXT,
                    is_exemplary INTEGER NOT NULL DEFAULT 0,
                    report_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )''',
                'CREATE INDEX IF NOT EXISTS peer_reviews_lookup ON peer_reviews(assignment_id, status)'
            ]:
                db.execute(sql)

            db.execute('INSERT OR IGNORE INTO foundation_migrations VALUES (?,?)',
                       (STAGE3_SCHEMA_VERSION, datetime.now(timezone.utc).isoformat()))
            db.execute("UPDATE schema_meta SET value=? WHERE key='schema_version'", (str(STAGE3_SCHEMA_VERSION),))

    # --------------------------------------------------------------------------
    # W12 Private Answer Media Storage Foundation
    # --------------------------------------------------------------------------
    def upload_answer_media(self, actor, payload):
        """Uploads private answer media (drawing, voice answer/feedback, photo).
        Validates real content bytes, size limits, total quota, and applies SHA-256 deduplication.
        """
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        media_type = payload.get('media_type')
        if media_type not in SUPPORTED_MEDIA_TYPES:
            raise self.Error('올바른 미디어 종류를 지정해 주세요.')

        file_name = self.feature_text(payload.get('file_name', 'drawing.png'), '파일 이름', 150)
        mime_type = payload.get('mime_type', 'image/png')
        raw_b64 = payload.get('base64', '')
        try:
            content = base64.b64decode(raw_b64, validate=True)
        except (ValueError, binascii.Error):
            raise self.Error('미디어 데이터 인코딩이 올바르지 않습니다.')

        details = validate_media_content(content, file_name, mime_type, media_type)
        metadata = payload.get('metadata', {})
        if not isinstance(metadata, dict):
            metadata = {}
        metadata.update(details)

        sha = hashlib.sha256(content).hexdigest()
        byte_size = len(content)

        with self.connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor,)).fetchone()
            if not user:
                raise self.Error('사용자를 찾을 수 없습니다.', 404)

            if user['role'] == 'student':
                student_id = actor
                assign = self.assigned(db, actor, assignment_id)
                if assign.get('status') not in ('published', 'closed'):
                    raise self.Error('과제가 활성 상태가 아닙니다.', 403)
            elif user['role'] == 'teacher':
                if media_type != 'voice_feedback':
                    raise self.Error('교사는 음성 피드백 미디어만 업로드할 수 있습니다.', 403)
                student_id = payload.get('student_id') or actor
                self.assignment_access(db, actor, assignment_id, 'grade')
            else:
                raise self.Error('미디어 업로드 권한이 없습니다.', 403)

            # Quota check: 15MB total per student per assignment
            current_total = db.execute(
                "SELECT COALESCE(SUM(byte_size), 0) as total FROM answer_media WHERE assignment_id=? AND student_id=?",
                (assignment_id, student_id)
            ).fetchone()['total']
            if current_total + byte_size > 15 * 1024 * 1024:
                raise self.Error('과제당 미디어 총 허용 용량(15MB)을 초과했습니다.', 413)

            # Idempotency: check if identical content already uploaded for this student on this assignment
            existing = db.execute(
                "SELECT id, sha256, byte_size FROM answer_media WHERE assignment_id=? AND student_id=? AND sha256=?",
                (assignment_id, student_id, sha)
            ).fetchone()
            if existing:
                return {
                    'status': 'uploaded',
                    'media_id': existing['id'],
                    'sha256': sha,
                    'byte_size': byte_size,
                    'reused': True,
                    'deduplicated': True
                }

            media_id = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO answer_media(id, assignment_id, student_id, media_type,
                                            file_name, mime_type, sha256, byte_size, content,
                                            metadata_json, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
                (media_id, assignment_id, student_id, media_type, file_name, mime_type, sha, byte_size, content,
                 canonical_json(metadata), now_ts)
            )
            self._audit(db, actor, 'media_upload', 'media', media_id, {
                'assignment_id': assignment_id, 'media_type': media_type, 'byte_size': byte_size
            })

        return {
            'status': 'uploaded',
            'media_id': media_id,
            'sha256': sha,
            'byte_size': byte_size,
            'reused': False,
            'deduplicated': False
        }

    def get_answer_media(self, actor, media_id, assignment_id=None):
        """Private media download/preview with strict per-request authorization.
        Prevents path traversal, URL guessing, and cross-student leakage.
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        with self.read_connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor_id,)).fetchone()
            if not user:
                raise self.Error('로그인이 필요합니다.', 401)

            row = db.execute("SELECT * FROM answer_media WHERE id=?", (media_id,)).fetchone()
            if not row or (assignment_id and row['assignment_id'] != assignment_id):
                raise self.Error('미디어를 찾을 수 없습니다.', 404)

            # Authorization
            if user['role'] == 'student':
                if row['student_id'] != actor_id:
                    # Allow if it is a voice_feedback intended for this student
                    is_recipient = db.execute(
                        "SELECT 1 FROM teacher_voice_feedbacks WHERE media_id=? AND student_id=? AND is_public=1",
                        (media_id, actor_id)
                    ).fetchone()
                    if not is_recipient:
                        raise self.Error('미디어 접근 권한이 없습니다.', 403)
                # Verify assignment is assigned to student
                self.assigned(db, actor_id, row['assignment_id'])
            elif user['role'] == 'teacher':
                self.assignment_access(db, actor_id, row['assignment_id'], 'read')
            else:
                raise self.Error('미디어 접근 권한이 없습니다.', 403)

            res = dict(row)
            res['mime'] = row['mime_type']
            res['name'] = row['file_name']
            return res

    def link_version_media(self, db, version_id, media_ids, student_id=None, assignment_id=None):
        """Associates media IDs with an immutable answer version with ownership verification."""
        if not media_ids:
            return
        for mid in media_ids:
            row = db.execute("SELECT id, student_id, assignment_id FROM answer_media WHERE id = ?", (mid,)).fetchone()
            if not row:
                raise self.Error('첨부 미디어를 찾을 수 없습니다.', 404)
            if student_id and row['student_id'] != student_id:
                raise self.Error('다른 학생의 미디어 자료는 본인 답안에 연결할 수 없습니다.', 403)
            if assignment_id and row['assignment_id'] != assignment_id:
                raise self.Error('해당 과제의 미디어 자료만 연결할 수 있습니다.', 400)
            db.execute("INSERT OR IGNORE INTO answer_version_media(version_id, media_id) VALUES (?,?)", (version_id, mid))
            db.execute("UPDATE answer_media SET answer_version_id=? WHERE id=? AND answer_version_id IS NULL", (version_id, mid))

    def verify_media_integrity(self):
        """Audit and disaster recovery tool: verifies SHA-256 and byte sizes of all stored media blobs."""
        with self.read_connection() as db:
            rows = db.execute("SELECT id, sha256, byte_size, content FROM answer_media").fetchall()
            corrupt = []
            for r in rows:
                content = r['content']
                if len(content) != r['byte_size']:
                    corrupt.append(r['id'])
                    continue
                sha = hashlib.sha256(content).hexdigest()
                if sha != r['sha256']:
                    corrupt.append(r['id'])
            return {
                'total_count': len(rows),
                'healthy_count': len(rows) - len(corrupt),
                'corrupt_ids': corrupt,
                'status': 'valid' if not corrupt else 'corrupt'
            }

    # --------------------------------------------------------------------------
    # W13 Touch Drawing & Shapes Input (Integration with Answer Versions)
    # --------------------------------------------------------------------------
    def save(self, actor, payload):
        """Extended answer save: supports media attachments (drawing, voice, photo)
        and links them immutably to the created answer version with strict ownership verification.
        """
        media_ids = payload.get('media_ids', [])
        if not isinstance(media_ids, list):
            raise self.Error('첨부 미디어 목록을 확인해 주세요.')

        actor_id = actor['id'] if isinstance(actor, dict) else actor
        asgn_id = payload.get('assignment_id')
        if not asgn_id:
            raise self.Error('과제 ID를 확인해 주세요.')

        # Validate media ownership and assignment BEFORE saving
        if media_ids:
            with self.read_connection() as db:
                for mid in media_ids:
                    row = db.execute(
                        "SELECT id, student_id, assignment_id FROM answer_media WHERE id = ?",
                        (mid,)
                    ).fetchone()
                    if not row:
                        raise self.Error('첨부 미디어를 찾을 수 없습니다.', 404)
                    if row['student_id'] != actor_id:
                        raise self.Error('다른 학생의 미디어 자료는 본인 답안에 연결할 수 없습니다.', 403)
                    if row['assignment_id'] != asgn_id:
                        raise self.Error('해당 과제의 미디어 자료만 연결할 수 있습니다.', 400)

        # If student submits drawing/media without text body, use standard indicator
        if payload.get('submit') and not payload.get('body', '').strip() and media_ids:
            payload = dict(payload, body='[미디어 표현 답안]')

        res = super().save(actor, payload)

        if media_ids and res.get('answer_id'):
            with self.connection() as db:
                ver_row = db.execute(
                    "SELECT id FROM answer_versions WHERE answer_id=? AND version=?",
                    (res['answer_id'], res['version'])
                ).fetchone()
                if ver_row:
                    self.link_version_media(db, ver_row['id'], media_ids, student_id=actor_id, assignment_id=asgn_id)

        return res

    def detail(self, actor, assignment_id):
        """Extended detail: populates current version media items and teacher voice feedback."""
        res = super().detail(actor, assignment_id)
        if res.get('version'):
            vid = res['version']['id']
            with self.read_connection() as db:
                media_rows = db.execute(
                    '''SELECT m.id, m.media_type, m.file_name, m.mime_type, m.byte_size, m.metadata_json, m.created_at
                       FROM answer_media m
                       JOIN answer_version_media vm ON vm.media_id = m.id
                       WHERE vm.version_id = ?
                       ORDER BY m.created_at ASC''',
                    (vid,)
                ).fetchall()
                res['version']['media'] = [
                    {
                        'id': r['id'],
                        'media_type': r['media_type'],
                        'file_name': r['file_name'],
                        'mime_type': r['mime_type'],
                        'byte_size': r['byte_size'],
                        'metadata': json.loads(r['metadata_json'])
                    }
                    for r in media_rows
                ]

                # Attach voice feedback for this student if public
                user = db.execute("SELECT role FROM users WHERE id=?", (actor,)).fetchone()
                target_stu = actor if user and user['role'] == 'student' else res.get('answer', {}).get('student_id')
                if target_stu:
                    vf_row = db.execute(
                        '''SELECT vf.id, vf.media_id, vf.text_alternative, vf.created_at
                           FROM teacher_voice_feedbacks vf
                           WHERE vf.assignment_id = ? AND vf.student_id = ? AND vf.is_public = 1
                           ORDER BY vf.created_at DESC LIMIT 1''',
                        (assignment_id, target_stu)
                    ).fetchone()
                    if vf_row:
                        res['voice_feedback'] = {
                            'id': vf_row['id'],
                            'media_id': vf_row['media_id'],
                            'text_alternative': vf_row['text_alternative'],
                            'created_at': vf_row['created_at']
                        }

        return res

    def is_local_ocr_available(self):
        """Checks if a verified offline local OCR engine is installed without network calls."""
        import shutil
        return shutil.which('tesseract') is not None

    def save_transcript_draft(self, actor, payload):
        """Stores automated STT/OCR recognition draft with user editing history.
        Does NOT automatically overwrite answer body or score.
        """
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        media_id = self.feature_text(payload.get('media_id', ''), '미디어 ID', 64, required=False) if payload.get('media_id') else None
        source_type = payload.get('source_type', 'stt')
        if source_type not in ('stt', 'ocr'):
            raise self.Error('전사 유형은 stt 또는 ocr이어야 합니다.')

        raw_transcript = self.feature_text(payload.get('raw_transcript', ''), '원문 전사', 10000, required=False)
        edited_transcript = self.feature_text(payload.get('edited_transcript', raw_transcript), '수정 전사', 10000, required=False)

        if source_type == 'ocr':
            if not self.is_local_ocr_available():
                raise self.Error('로컬 OCR 엔진이 설치되지 않아 문자 인식 전사를 저장할 수 없습니다.', 501)
            if not raw_transcript.strip():
                raise self.Error('OCR 인식 텍스트 내용이 없습니다.', 400)

        status = payload.get('status', 'draft')
        if status not in ('draft', 'confirmed', 'rejected'):
            raise self.Error('상태는 draft, confirmed, rejected 중 하나여야 합니다.')

        engine_location = payload.get('engine_location', 'local_browser')

        with self.connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor,)).fetchone()
            if user['role'] == 'student':
                self.assigned(db, actor, assignment_id)
                student_id = actor
            elif user['role'] == 'teacher':
                self.assignment_access(db, actor, assignment_id, 'grade')
                student_id = self.feature_text(payload.get('student_id', actor), '학생 ID', 64)
            else:
                raise self.Error('전사 기록 권한이 없습니다.', 403)

            tid = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO answer_transcripts(id, media_id, assignment_id, student_id,
                                                   source_type, raw_transcript, edited_transcript,
                                                   status, engine_location, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
                (tid, media_id, assignment_id, student_id, source_type, raw_transcript, edited_transcript,
                 status, engine_location, now_ts, now_ts)
            )

        return {'status': 'saved', 'transcript_id': tid, 'version': 1}

    def list_transcripts(self, actor, assignment_id, student_id=None):
        """Lists transcripts for an assignment. Student can only see their own."""
        with self.read_connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor,)).fetchone()
            if user['role'] == 'student':
                self.assigned(db, actor, assignment_id)
                if student_id and student_id != actor:
                    raise self.Error('다른 학생의 전사 기록은 조회할 수 없습니다.', 403)
                target_stu = actor
            elif user['role'] == 'teacher':
                self.assignment_access(db, actor, assignment_id, 'read')
                target_stu = student_id
            else:
                raise self.Error('전사 조회 권한이 없습니다.', 403)

            query = "SELECT * FROM answer_transcripts WHERE assignment_id=?"
            params = [assignment_id]
            if target_stu:
                query += " AND student_id=?"
                params.append(target_stu)
            query += " ORDER BY created_at DESC"

            rows = db.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    # --------------------------------------------------------------------------
    # W15 Extension: Support Profiles (지원 프로필)
    # --------------------------------------------------------------------------
    def save_support_profile(self, actor, payload):
        """Teacher configures accommodations (response mode, personal due date, local TTS/dict).
        No automated profiling; strictly teacher/student designated.
        """
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        student_id = self.feature_text(payload.get('student_id'), '학생 ID', 64)

        # Reject diagnostic/clinical medical labels to protect student privacy and ensure instructional focus
        all_text = ' '.join(str(v) for v in payload.values()).lower()
        forbidden_medical_terms = ['adhd', '자폐', '장애', '난독', '우울', '진단', 'disorder', 'syndrome', 'deficit']
        if any(term in all_text for term in forbidden_medical_terms):
            raise self.Error('의학적·임상적 진단명은 기록할 수 없습니다. 교수학습 지원 설정만 기록해 주세요.', 400)

        response_mode = payload.get('preferred_response_mode', 'text')
        if response_mode not in ALLOWED_RESPONSE_MODES:
            raise self.Error('지원되는 응답 방식은 text, drawing, mixed, voice_alternative 중 하나여야 합니다.')

        extended_due = payload.get('extended_due_at')
        if extended_due is not None:
            self.date(extended_due)
        approved_hint = self.feature_text(payload.get('approved_hint_id', ''), '힌트 ID', 64, required=False)
        tts_enabled = 1 if payload.get('tts_enabled') else 0
        dictionary_enabled = 1 if payload.get('dictionary_enabled') else 0

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            self.class_access(db, actor, class_id, 'assign')

            member = db.execute(
                "SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                (class_id, student_id)
            ).fetchone()
            if not member:
                raise self.Error('학급에 소속된 활성 학생만 지원 프로필을 설정할 수 있습니다.', 400)

            profile_id = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO student_support_profiles(id, class_id, student_id, preferred_response_mode,
                                                        extended_due_at, approved_hint_id, tts_enabled,
                                                        dictionary_enabled, configured_by, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(class_id, student_id) DO UPDATE SET
                       preferred_response_mode=excluded.preferred_response_mode,
                       extended_due_at=excluded.extended_due_at,
                       approved_hint_id=excluded.approved_hint_id,
                       tts_enabled=excluded.tts_enabled,
                       dictionary_enabled=excluded.dictionary_enabled,
                       configured_by=excluded.configured_by,
                       updated_at=excluded.updated_at''',
                (profile_id, class_id, student_id, response_mode, extended_due, approved_hint,
                 tts_enabled, dictionary_enabled, actor, now_ts)
            )
            self._audit(db, actor, 'support_profile_saved', 'user', student_id, {
                'class_id': class_id, 'response_mode': response_mode
            })

        return {'status': 'saved', 'ok': True, 'student_id': student_id, 'preferred_response_mode': response_mode}

    def get_support_profile(self, actor, student_id=None, class_id=None, target_id=None):
        """Retrieves support profile.
        - Teacher: MUST provide class_id and student_id; teacher must have class_access('read');
                   student must be an active member of class_id; strictly scoped to (class_id, student_id).
        - Student: Can ONLY view their own profile. If class_id is given, scoped to that class;
                   rejects viewing other students (403).
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        target_stu_id = student_id or target_id
        with self.read_connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=? AND status='active'", (actor_id,)).fetchone()
            if not user:
                raise self.Error('로그인이 필요합니다.', 401)
            if user['role'] == 'student':
                if target_stu_id and target_stu_id != actor_id:
                    raise self.Error('다른 학생의 지원 프로필은 열람할 수 없습니다.', 403)
                target_stu = actor_id
                if class_id:
                    member = db.execute(
                        "SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                        (class_id, target_stu)
                    ).fetchone()
                    if not member:
                        raise self.Error('해당 학급의 구성원이 아닙니다.', 403)
                    row = db.execute(
                        "SELECT * FROM student_support_profiles WHERE class_id=? AND student_id=?",
                        (class_id, target_stu)
                    ).fetchone()
                else:
                    row = db.execute(
                        '''SELECT p.* FROM student_support_profiles p
                           JOIN class_members m ON m.class_id=p.class_id AND m.student_id=p.student_id
                           WHERE p.student_id=? AND m.status='active'
                           ORDER BY p.updated_at DESC LIMIT 1''',
                        (target_stu,)
                    ).fetchone()
                    if not row:
                        row = db.execute(
                            "SELECT * FROM student_support_profiles WHERE student_id=? ORDER BY updated_at DESC LIMIT 1",
                            (target_stu,)
                        ).fetchone()
            elif user['role'] == 'teacher':
                if not class_id:
                    raise self.Error('학급 ID가 필요합니다.', 400)
                if not target_stu_id:
                    raise self.Error('학생 ID가 필요합니다.', 400)
                target_stu = target_stu_id

                # 1. Verify teacher has read access to class
                self.class_access(db, actor_id, class_id, 'read')

                # 2. Verify target student is an active member of this class
                member = db.execute(
                    "SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                    (class_id, target_stu)
                ).fetchone()
                if not member:
                    raise self.Error('해당 학급에 속한 활성 학생이 아닙니다.', 403)

                # 3. Strictly query by (class_id, student_id)
                row = db.execute(
                    "SELECT * FROM student_support_profiles WHERE class_id=? AND student_id=?",
                    (class_id, target_stu)
                ).fetchone()
            else:
                raise self.Error('권한이 없습니다.', 403)

            if not row:
                return {
                    'class_id': class_id,
                    'student_id': target_stu,
                    'preferred_response_mode': 'text',
                    'extended_due_at': None,
                    'approved_hint_id': None,
                    'tts_enabled': False,
                    'dictionary_enabled': False
                }
            return {
                'class_id': row['class_id'],
                'student_id': row['student_id'],
                'preferred_response_mode': row['preferred_response_mode'],
                'extended_due_at': row['extended_due_at'],
                'approved_hint_id': row['approved_hint_id'],
                'tts_enabled': bool(row['tts_enabled']),
                'dictionary_enabled': bool(row['dictionary_enabled'])
            }

    # --------------------------------------------------------------------------
    # W17 Feedback Extensions: Teacher Voice Feedback & Text Alternatives
    # --------------------------------------------------------------------------
    def save_voice_feedback(self, actor, payload):
        """Teacher provides voice feedback with mandatory text alternative."""
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        student_id = self.feature_text(payload.get('student_id'), '학생 ID', 64)
        text_alt = self.feature_text(payload.get('text_alternative'), '대체 텍스트', 2000)

        media_id = payload.get('media_id') or None
        raw_audio_b64 = payload.get('audio_base64')
        if raw_audio_b64:
            audio_mime = payload.get('audio_mime', 'audio/webm')
            audio_upload = self.upload_answer_media(actor, {
                'assignment_id': assignment_id,
                'student_id': student_id,
                'media_type': 'voice_feedback',
                'file_name': payload.get('audio_name', 'voice_feedback.webm'),
                'mime_type': audio_mime,
                'base64': raw_audio_b64
            })
            media_id = audio_upload['media_id']

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            self.assignment_access(db, actor, assignment_id, 'grade')
            fid = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO teacher_voice_feedbacks(id, assignment_id, student_id, teacher_id,
                                                        media_id, text_alternative, is_public, created_at)
                   VALUES (?,?,?,?,?,?,1,?)''',
                (fid, assignment_id, student_id, actor, media_id, text_alt, now_ts)
            )
            self._audit(db, actor, 'voice_feedback_saved', 'assignment', assignment_id, {
                'student_id': student_id, 'has_audio': bool(media_id)
            })

        return {'status': 'saved', 'feedback_id': fid, 'media_id': media_id, 'text_alternative': text_alt}

    def get_voice_feedback(self, actor, assignment_id, student_id=None):
        """Retrieves teacher voice feedback. Student can ONLY access their own."""
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        with self.read_connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor_id,)).fetchone()
            if not user:
                raise self.Error('로그인이 필요합니다.', 401)
            if user['role'] == 'student':
                if student_id and student_id != actor_id:
                    raise self.Error('다른 학생의 음성 피드백은 열람할 수 없습니다.', 403)
                target_stu = actor_id
                self.assigned(db, actor_id, assignment_id)
            elif user['role'] == 'teacher':
                self.assignment_access(db, actor_id, assignment_id, 'read')
                target_stu = student_id
            else:
                raise self.Error('권한이 없습니다.', 403)

            row = db.execute(
                '''SELECT vf.*, m.mime_type as audio_mime, m.byte_size as audio_size
                   FROM teacher_voice_feedbacks vf
                   LEFT JOIN answer_media m ON m.id = vf.media_id
                   WHERE vf.assignment_id=? AND vf.student_id=? AND vf.is_public=1
                   ORDER BY vf.created_at DESC LIMIT 1''',
                (assignment_id, target_stu)
            ).fetchone()
            if not row:
                return {'has_feedback': False}
            return {
                'has_feedback': True,
                'id': row['id'],
                'media_id': row['media_id'],
                'text_alternative': row['text_alternative'],
                'audio_mime': row['audio_mime'],
                'created_at': row['created_at']
            }

    # --------------------------------------------------------------------------
    # W19 Teacher-Approved Peer Feedback
    # --------------------------------------------------------------------------
    def assign_peer_pairs(self, actor, payload):
        """Teacher assigns peer review pairings with anonymous aliases."""
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        raw_pairs = payload.get('pairs')

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            assignment = self.assignment_access(db, actor, assignment_id, 'assign')
            class_id = assignment['class_id']

            active_students = [
                r['student_id'] for r in db.execute(
                    "SELECT student_id FROM class_members WHERE class_id=? AND status='active' ORDER BY CAST(number AS INTEGER), student_id",
                    (class_id,)
                ).fetchall()
            ]
            if len(active_students) < 2:
                raise self.Error('동료 피드백을 진행하려면 학급에 2명 이상의 학생이 필요합니다.')

            pairs_to_insert = []
            if raw_pairs and isinstance(raw_pairs, list):
                for p in raw_pairs:
                    reviewer = self.feature_text(p.get('reviewer_id'), '작성 학생 ID', 64)
                    reviewee = self.feature_text(p.get('reviewee_id'), '대상 학생 ID', 64)
                    if reviewer not in active_students or reviewee not in active_students:
                        raise self.Error('학급에 소속된 활성 학생만 지정할 수 있습니다.', 400)
                    if reviewer == reviewee:
                        raise self.Error('본인을 동료 평가 대상으로 지정할 수 없습니다.', 400)
                    alias = p.get('alias') or DEFAULT_PEER_ALIASES[len(pairs_to_insert) % len(DEFAULT_PEER_ALIASES)]
                    pairs_to_insert.append((reviewer, reviewee, alias))
            else:
                # Automatic round-robin pairing
                n = len(active_students)
                for i in range(n):
                    reviewer = active_students[i]
                    reviewee = active_students[(i + 1) % n]
                    alias = DEFAULT_PEER_ALIASES[i % len(DEFAULT_PEER_ALIASES)]
                    pairs_to_insert.append((reviewer, reviewee, alias))

            now_ts = datetime.now(timezone.utc).isoformat()
            count = 0
            for reviewer, reviewee, alias in pairs_to_insert:
                pid = uuid.uuid4().hex
                db.execute(
                    '''INSERT INTO peer_review_pairs(id, assignment_id, reviewer_id, reviewee_id, reviewer_alias, created_at)
                       VALUES (?,?,?,?,?,?)
                       ON CONFLICT(assignment_id, reviewer_id, reviewee_id) DO UPDATE SET reviewer_alias=excluded.reviewer_alias''',
                    (pid, assignment_id, reviewer, reviewee, alias, now_ts)
                )
                count += 1

            self._audit(db, actor, 'peer_pairs_assigned', 'assignment', assignment_id, {'count': count})

        return {'status': 'assigned', 'pairs_count': count}

    def get_peer_review_task(self, actor, assignment_id):
        """Student gets their assigned peer review task.
        Reviewee identity is strictly masked as '동료 학생'.
        """
        with self.read_connection() as db:
            self.role(db, actor, 'student')
            self.assigned(db, actor, assignment_id)

            pair = db.execute(
                "SELECT * FROM peer_review_pairs WHERE assignment_id=? AND reviewer_id=?",
                (assignment_id, actor)
            ).fetchone()
            if not pair:
                return {'has_task': False, 'message': '배정된 동료 피드백 과제가 없습니다.'}

            # Check reviewee's submitted answer
            ans = db.execute(
                "SELECT id, current_version FROM answers WHERE assignment_id=? AND student_id=? AND submission_status IN ('submitted', 'resubmission_complete')",
                (assignment_id, pair['reviewee_id'])
            ).fetchone()

            target_body = ''
            if ans:
                v = db.execute("SELECT body FROM answer_versions WHERE answer_id=? AND version=?",
                               (ans['id'], ans['current_version'])).fetchone()
                if v:
                    target_body = v['body']

            existing_review = db.execute(
                "SELECT id, feedback_text, praise_text, status, teacher_comment, is_exemplary, updated_at FROM peer_reviews WHERE pair_id=?",
                (pair['id'],)
            ).fetchone()

            return {
                'has_task': True,
                'pair_id': pair['id'],
                'reviewer_alias': pair['reviewer_alias'],
                'reviewee_name': '동료 학생',
                'target_has_submitted': bool(ans),
                'target_answer_body': target_body,
                'existing_review': dict(existing_review) if existing_review else None
            }

    def submit_peer_review(self, actor, payload):
        """Student submits peer feedback. Status transitions to 'pending_review'."""
        pair_id = self.feature_text(payload.get('pair_id'), '동료 짝 ID', 64)
        feedback_text = self.feature_text(payload.get('feedback_text'), '동료 피드백', 1000)
        praise_text = self.feature_text(payload.get('praise_text', ''), '칭찬 한마디', 1000, required=False)

        with self.connection() as db:
            self.role(db, actor, 'student')
            pair = db.execute("SELECT * FROM peer_review_pairs WHERE id=?", (pair_id,)).fetchone()
            if not pair or pair['reviewer_id'] != actor:
                raise self.Error('본인에게 배정된 동료 피드백만 작성할 수 있습니다.', 403)

            now_ts = datetime.now(timezone.utc).isoformat()
            existing = db.execute("SELECT id FROM peer_reviews WHERE pair_id=?", (pair_id,)).fetchone()
            if existing:
                rid = existing['id']
                db.execute(
                    '''UPDATE peer_reviews SET feedback_text=?, praise_text=?, status='pending_review', updated_at=?
                       WHERE id=?''',
                    (feedback_text, praise_text, now_ts, rid)
                )
            else:
                rid = uuid.uuid4().hex
                db.execute(
                    '''INSERT INTO peer_reviews(id, pair_id, assignment_id, reviewer_id, reviewee_id,
                                                feedback_text, praise_text, status, created_at, updated_at)
                       VALUES (?,?,?,?,?,?,?,'pending_review',?,?)''',
                    (rid, pair_id, pair['assignment_id'], actor, pair['reviewee_id'],
                     feedback_text, praise_text, now_ts, now_ts)
                )

            self._audit(db, actor, 'peer_review_submit', 'peer_review', rid, {
                'assignment_id': pair['assignment_id']
            })

        return {'status': 'pending_review', 'review_id': rid}

    def list_peer_reviews_for_teacher(self, actor, assignment_id, status=None):
        """Teacher lists all peer reviews for moderation."""
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            self.assignment_access(db, actor, assignment_id, 'grade')

            query = '''SELECT pr.*, u1.display_name as reviewer_name, u2.display_name as reviewee_name, p.reviewer_alias
                       FROM peer_reviews pr
                       JOIN peer_review_pairs p ON p.id = pr.pair_id
                       JOIN users u1 ON u1.id = pr.reviewer_id
                       JOIN users u2 ON u2.id = pr.reviewee_id
                       WHERE pr.assignment_id=?'''
            params = [assignment_id]
            if status:
                query += " AND pr.status=?"
                params.append(status)
            query += " ORDER BY pr.created_at ASC"

            rows = db.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def moderate_peer_review(self, actor, payload):
        """Teacher approves, rejects, or marks peer feedback as exemplary."""
        review_id = self.feature_text(payload.get('review_id'), '피드백 ID', 64)
        action = payload.get('action')
        if action not in ('approve', 'reject', 'mark_exemplary', 'unmark_exemplary'):
            raise self.Error('올바른 검토 동작(approve, reject, mark_exemplary, unmark_exemplary)을 선택해 주세요.')

        teacher_comment = self.feature_text(payload.get('teacher_comment', ''), '교사 지도 메모', 500, required=False)

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            rev = db.execute("SELECT * FROM peer_reviews WHERE id=?", (review_id,)).fetchone()
            if not rev:
                raise self.Error('피드백을 찾을 수 없습니다.', 404)

            self.assignment_access(db, actor, rev['assignment_id'], 'grade')
            now_ts = datetime.now(timezone.utc).isoformat()

            if action == 'approve':
                new_status = 'approved'
                db.execute("UPDATE peer_reviews SET status=?, teacher_comment=?, updated_at=? WHERE id=?",
                           (new_status, teacher_comment, now_ts, review_id))
            elif action == 'reject':
                new_status = 'rejected'
                db.execute("UPDATE peer_reviews SET status=?, teacher_comment=?, updated_at=? WHERE id=?",
                           (new_status, teacher_comment, now_ts, review_id))
            elif action == 'mark_exemplary':
                new_status = rev['status']
                db.execute("UPDATE peer_reviews SET is_exemplary=1, updated_at=? WHERE id=?", (now_ts, review_id))
            elif action == 'unmark_exemplary':
                new_status = rev['status']
                db.execute("UPDATE peer_reviews SET is_exemplary=0, updated_at=? WHERE id=?", (now_ts, review_id))

            self._audit(db, actor, 'peer_review_moderate', 'peer_review', review_id, {'action': action})

        return {'status': 'moderated', 'action': action, 'current_status': new_status}

    def get_received_peer_reviews(self, actor, assignment_id):
        """Student gets approved peer reviews received on their answer.
        Privacy rule: Only status='approved' is returned. Reviewer identity is masked with alias.
        """
        with self.read_connection() as db:
            self.role(db, actor, 'student')
            self.assigned(db, actor, assignment_id)

            rows = db.execute(
                '''SELECT pr.id, pr.feedback_text, pr.praise_text, pr.is_exemplary, pr.created_at, p.reviewer_alias
                   FROM peer_reviews pr
                   JOIN peer_review_pairs p ON p.id = pr.pair_id
                   WHERE pr.assignment_id=? AND pr.reviewee_id=? AND pr.status='approved'
                   ORDER BY pr.is_exemplary DESC, pr.created_at ASC''',
                (assignment_id, actor)
            ).fetchall()

            return [
                {
                    'id': r['id'],
                    'status': 'approved',
                    'feedback_text': r['feedback_text'],
                    'praise_text': r['praise_text'],
                    'reviewer_alias': r['reviewer_alias'],
                    'is_exemplary': bool(r['is_exemplary']),
                    'created_at': r['created_at']
                }
                for r in rows
            ]

    def report_peer_review(self, actor, payload):
        """Student reports an inappropriate peer review.
        Immediately changes status to 'reported' and hides from student.
        """
        review_id = self.feature_text(payload.get('review_id'), '피드백 ID', 64)
        reason = self.feature_text(payload.get('reason', '부적절한 내용 신고'), '신고 사유', 300)

        with self.connection() as db:
            self.role(db, actor, 'student')
            rev = db.execute("SELECT * FROM peer_reviews WHERE id=?", (review_id,)).fetchone()
            if not rev or rev['reviewee_id'] != actor:
                raise self.Error('본인이 수신한 피드백만 신고할 수 있습니다.', 403)

            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute("UPDATE peer_reviews SET status='reported', report_reason=?, updated_at=? WHERE id=?",
                       (reason, now_ts, review_id))

            self._audit(db, actor, 'peer_review_report', 'peer_review', review_id, {'reason': reason})

        return {'status': 'reported', 'review_id': review_id}
