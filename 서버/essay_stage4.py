"""Stage 4 implementation: Learning Expansion & Observability.
W14 (Local Tesseract OCR Execution & Validation),
W24 (Local Evidence Search & Anchors with Class Boundaries),
W25 (AI Feedback Draft, Evidence Highlight & Virtual Deliberation),
W26 (Batched AI Requests & Cost Observability Schema),
W27 (AI Provider Selection & Boundary Isolation),
W33 (Growth Portfolio & One-Page Report),
W34 (Elementary School Record Draft Grounded in MOE Guidelines),
W35 (Education Office CSV Prototype Adapter),
and W36 (Conditional Retention & Deletion Policy with Dual-Approval).
"""
import csv
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import uuid
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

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

STAGE4_SCHEMA_VERSION = 9

def stage4_canonical_json(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _is_before_retention_cutoff(value, cutoff_iso):
    """Fail closed for missing or malformed timestamps in retention preview and deletion."""
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        normalized = value.strip().replace("Z", "+00:00")
        created_at = datetime.fromisoformat(normalized)
        cutoff_norm = cutoff_iso.strip().replace("Z", "+00:00")
        cutoff = datetime.fromisoformat(cutoff_norm)
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        if cutoff.tzinfo is None:
            cutoff = cutoff.replace(tzinfo=timezone.utc)
        return created_at.astimezone(timezone.utc) < cutoff.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return False


_STANDARD_CODE_RE = re.compile(r"^[\[\]0-9A-Za-z가-힣\-_. ]{1,64}$")


def _observation_date(value):
    """Return the observed_at value to store: now (UTC ISO) when empty, else a checked ISO date or datetime."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return datetime.now(timezone.utc).isoformat()
    error = "관찰 날짜를 확인해 주세요."
    if not isinstance(value, str):
        raise EssayError(error, 400)
    text = value.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            moment = datetime.fromisoformat(text + "T00:00:00")
        else:
            moment = datetime.fromisoformat(text)
    except ValueError:
        raise EssayError(error, 400) from None
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc)
    day = moment.date()
    today = datetime.now(timezone.utc).date()
    if day < date(2000, 1, 1) or day > today + timedelta(days=1):
        raise EssayError(error, 400)
    return text


def _standard_code(value):
    """Return a checked standard code (e.g. [4국01-01]) or None when empty."""
    if value is None:
        return None
    error = "성취기준 코드를 확인해 주세요."
    if not isinstance(value, str):
        raise EssayError(error, 400)
    text = value.strip()
    if not text:
        return None
    if len(text) > 64 or not _STANDARD_CODE_RE.fullmatch(text):
        raise EssayError(error, 400)
    return text


class EssayStage4Mixin:
    # --------------------------------------------------------------------------
    # Database Migration for Stage 4
    # --------------------------------------------------------------------------
    def initialize_features(self):
        super().initialize_features()
        with self.connection() as db:
            try:
                db.execute('ALTER TABLE observations ADD COLUMN is_public INTEGER NOT NULL DEFAULT 0')
            except sqlite3.OperationalError:
                pass
            try:
                db.execute('ALTER TABLE ai_request_metrics ADD COLUMN is_simulated INTEGER NOT NULL DEFAULT 0')
            except sqlite3.OperationalError:
                pass

            for sql in [
                '''CREATE TABLE IF NOT EXISTS local_evidence_records (
                    id TEXT PRIMARY KEY,
                    source_type TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    version_id TEXT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    class_id TEXT,
                    author_id TEXT NOT NULL,
                    is_shared INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    revoked_at TEXT
                )''',
                'CREATE INDEX IF NOT EXISTS local_evidence_lookup ON local_evidence_records(source_type, class_id, status)',

                '''CREATE TABLE IF NOT EXISTS ai_virtual_deliberations (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    version_id TEXT NOT NULL,
                    perspective_a_json TEXT NOT NULL,
                    perspective_b_json TEXT NOT NULL,
                    evidence_matches_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft',
                    confirmed_perspective TEXT,
                    confirmed_by TEXT REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )''',
                'CREATE INDEX IF NOT EXISTS ai_deliberation_lookup ON ai_virtual_deliberations(assignment_id, student_id)',

                '''CREATE TABLE IF NOT EXISTS ai_request_metrics (
                    id TEXT PRIMARY KEY,
                    actor_id TEXT NOT NULL REFERENCES users(id),
                    request_id TEXT NOT NULL,
                    assignment_id TEXT NOT NULL,
                    student_id TEXT,
                    version_id TEXT,
                    kind TEXT NOT NULL,
                    model TEXT NOT NULL,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
                    duration_ms INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    is_simulated INTEGER NOT NULL DEFAULT 0,
                    error_type TEXT,
                    created_at TEXT NOT NULL
                )''',
                'CREATE INDEX IF NOT EXISTS ai_request_metrics_lookup ON ai_request_metrics(actor_id, created_at)',
                'CREATE INDEX IF NOT EXISTS ai_request_metrics_idempotency ON ai_request_metrics(request_id)',

                '''CREATE TABLE IF NOT EXISTS ai_provider_configs (
                    provider_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    endpoint_url TEXT,
                    rate_limit_rpm INTEGER NOT NULL DEFAULT 60,
                    is_active INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                )''',

                '''CREATE TABLE IF NOT EXISTS student_portfolios (
                    id TEXT PRIMARY KEY,
                    student_id TEXT NOT NULL REFERENCES users(id),
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    title TEXT NOT NULL,
                    items_json TEXT NOT NULL,
                    summary_text TEXT,
                    created_by TEXT NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )''',
                'CREATE INDEX IF NOT EXISTS student_portfolios_lookup ON student_portfolios(class_id, student_id)',

                '''CREATE TABLE IF NOT EXISTS school_record_drafts (
                    id TEXT PRIMARY KEY,
                    student_id TEXT NOT NULL REFERENCES users(id),
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    subject TEXT NOT NULL,
                    draft_text TEXT NOT NULL,
                    grounding_evidence_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft',
                    teacher_id TEXT NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(class_id, student_id, subject)
                )''',
                'CREATE INDEX IF NOT EXISTS school_record_drafts_lookup ON school_record_drafts(class_id, student_id)',

                '''CREATE TABLE IF NOT EXISTS education_office_csv_configs (
                    id TEXT PRIMARY KEY,
                    office_name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'unsupported_prototype',
                    column_mapping_json TEXT NOT NULL,
                    encoding TEXT NOT NULL DEFAULT 'utf-8-sig',
                    created_at TEXT NOT NULL
                )''',

                '''CREATE TABLE IF NOT EXISTS retention_policies (
                    class_id TEXT PRIMARY KEY REFERENCES classes(id),
                    retention_days INTEGER NOT NULL DEFAULT 365,
                    status TEXT NOT NULL DEFAULT 'unconfigured',
                    policy_version INTEGER NOT NULL DEFAULT 1,
                    approver_1 TEXT,
                    approver_2 TEXT,
                    approved_at TEXT,
                    backup_retention_rule TEXT NOT NULL DEFAULT 'keep_immutable',
                    scope_breakdown_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )''',

                '''CREATE TABLE IF NOT EXISTS retention_deletion_logs (
                    id TEXT PRIMARY KEY,
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    requested_by TEXT NOT NULL REFERENCES users(id),
                    scope TEXT NOT NULL,
                    preview_json TEXT NOT NULL,
                    executed INTEGER NOT NULL DEFAULT 0,
                    dual_confirmed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )''',
                'CREATE INDEX IF NOT EXISTS observations_lookup ON observations(class_id, student_id, is_public)'
            ]:
                db.execute(sql)

            # Pre-populate provider configs if empty
            db.execute('''INSERT OR IGNORE INTO ai_provider_configs(provider_id, name, status, endpoint_url, rate_limit_rpm, is_active, updated_at)
                          VALUES ('openai', 'OpenAI (개인 키)', 'configured', 'https://api.openai.com/v1/responses', 60, 1, ?)''',
                       (datetime.now(timezone.utc).isoformat(),))
            db.execute('''INSERT OR IGNORE INTO ai_provider_configs(provider_id, name, status, endpoint_url, rate_limit_rpm, is_active, updated_at)
                          VALUES ('institutional_mock', '교육청/기관 전용 API (어댑터 경계)', 'unsupported', NULL, 0, 0, ?)''',
                       (datetime.now(timezone.utc).isoformat(),))
            db.execute('''INSERT OR IGNORE INTO ai_provider_configs(provider_id, name, status, endpoint_url, rate_limit_rpm, is_active, updated_at)
                          VALUES ('local_llm_mock', '학교 온프레미스 로컬 모델', 'unsupported', NULL, 0, 0, ?)''',
                       (datetime.now(timezone.utc).isoformat(),))

            db.execute('INSERT OR IGNORE INTO foundation_migrations VALUES (?,?)',
                       (STAGE4_SCHEMA_VERSION, datetime.now(timezone.utc).isoformat()))
            db.execute("UPDATE schema_meta SET value=? WHERE key='schema_version'", (str(STAGE4_SCHEMA_VERSION),))

    # --------------------------------------------------------------------------
    # W14 Local Tesseract OCR Engine Execution & Security
    # --------------------------------------------------------------------------
    def get_tesseract_cmd(self):
        """Locates the tesseract executable across standard locations and PATH."""
        cmd = shutil.which('tesseract')
        if cmd:
            return cmd
        local_app = os.path.expandvars(r'%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe')
        if os.path.isfile(local_app):
            return local_app
        # LOCALAPPDATA can be redirected by a sandbox or service environment;
        # also check the conventional per-user install under the profile directory.
        profile_app = Path.home() / 'AppData' / 'Local' / 'Programs' / 'Tesseract-OCR' / 'tesseract.exe'
        if profile_app.is_file():
            return str(profile_app)
        prog_files = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        if os.path.isfile(prog_files):
            return prog_files
        env_cmd = os.environ.get('TESSERACT_PATH')
        if env_cmd and os.path.isfile(env_cmd):
            return env_cmd
        return None

    def get_tesseract_languages(self, cmd=None):
        """Queries tesseract for installed languages without external network calls."""
        tess = cmd or self.get_tesseract_cmd()
        if not tess:
            return set()
        try:
            res = subprocess.run([tess, '--list-langs'], capture_output=True, text=True, timeout=5)
            if res.returncode != 0:
                return set()
            langs = set()
            for line in res.stdout.splitlines():
                line = line.strip()
                if line and not line.startswith('List of available') and not line.endswith(':'):
                    langs.add(line)
            return langs
        except Exception:
            return set()

    def is_local_ocr_available(self):
        """Checks if verified offline local OCR engine AND Korean language data ('kor') are installed."""
        cmd = self.get_tesseract_cmd()
        if not cmd:
            return False
        langs = self.get_tesseract_languages(cmd)
        return 'kor' in langs

    def perform_ocr(self, actor, payload):
        """Executes real local Tesseract OCR on a private student worksheet image.
        Re-uses media permissions, enforces timeout, output limits, and safe cleanup.
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        media_id = self.feature_text(payload.get('media_id'), '미디어 ID', 64)

        with self.read_connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor_id,)).fetchone()
            if not user:
                raise self.Error('로그인이 필요합니다.', 401)

            if user['role'] == 'student':
                self.assigned(db, actor_id, assignment_id)
                media = db.execute("SELECT * FROM answer_media WHERE id=?", (media_id,)).fetchone()
                if not media:
                    raise self.Error('미디어를 찾을 수 없습니다.', 404)
                if media['student_id'] != actor_id:
                    raise self.Error('다른 학생의 미디어는 판독할 수 없습니다.', 403)
                if media['assignment_id'] != assignment_id:
                    raise self.Error('해당 과제의 미디어가 아닙니다.', 400)
            elif user['role'] == 'teacher':
                self.assignment_access(db, actor_id, assignment_id, 'grade')
                media = db.execute("SELECT * FROM answer_media WHERE id=?", (media_id,)).fetchone()
                if not media:
                    raise self.Error('미디어를 찾을 수 없습니다.', 404)
                if media['assignment_id'] != assignment_id:
                    raise self.Error('해당 과제의 미디어가 아닙니다.', 400)
            else:
                raise self.Error('OCR 수행 권한이 없습니다.', 403)

            if media['mime_type'] not in ('image/png', 'image/jpeg', 'image/webp'):
                raise self.Error('OCR은 PNG, JPEG, WebP 래스터 이미지만 지원합니다.', 400)
            if media['byte_size'] > 10 * 1024 * 1024:
                raise self.Error('이미지 파일 크기가 너무 큽니다 (최대 10MB).', 400)

            media_content = media['content']
            target_student_id = media['student_id']

        if not self.is_local_ocr_available():
            raise self.Error('로컬 OCR 엔진(Tesseract 및 한국어 언어 팩)이 준비되지 않았습니다.', 501)

        cmd = self.get_tesseract_cmd()
        ext = '.png' if 'png' in media['mime_type'] else ('.webp' if 'webp' in media['mime_type'] else '.jpg')
        temp_path = os.path.join(tempfile.gettempdir(), f'ocr_{uuid.uuid4().hex}{ext}')

        try:
            with open(temp_path, 'wb') as f:
                f.write(media_content)

            try:
                proc = subprocess.run(
                    [cmd, temp_path, 'stdout', '-l', 'kor', '--psm', '6'],
                    capture_output=True,
                    timeout=15
                )
            except subprocess.TimeoutExpired:
                raise self.Error('문자 인식 처리 시간이 초과되었습니다 (15초 제한).', 408)

            if proc.returncode != 0:
                raise self.Error('문자 인식 엔진 실행에 실패했습니다.', 500)

            raw_text = proc.stdout.decode('utf-8', errors='replace').strip()
            if len(raw_text) > 50000:
                raw_text = raw_text[:50000]

        finally:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

        # Directly store real recognized text into answer_transcripts table
        tid = uuid.uuid4().hex
        now_ts = datetime.now(timezone.utc).isoformat()
        with self.connection() as db:
            db.execute(
                '''INSERT INTO answer_transcripts(id, media_id, assignment_id, student_id,
                                                   source_type, raw_transcript, edited_transcript,
                                                   status, engine_location, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
                (tid, media_id, assignment_id, target_student_id, 'ocr', raw_text, raw_text,
                 'draft', 'local_tesseract_kor', now_ts, now_ts)
            )
            self._audit(db, actor_id, 'ocr_recognition', 'answer_media', media_id, {
                'assignment_id': assignment_id, 'transcript_id': tid, 'text_length': len(raw_text)
            })

        return {
            'ok': True,
            'transcript_id': tid,
            'raw_transcript': raw_text,
            'edited_transcript': raw_text,
            'engine': 'Tesseract (kor)',
            'media_id': media_id
        }

    # --------------------------------------------------------------------------
    # W24: Local Evidence Search & Anchors (Class Boundary Enforcement)
    # --------------------------------------------------------------------------
    def search_local_evidence(self, actor, payload):
        """Searches local grounding evidence across approved curriculum, teacher exemplars,
        and permitted class answers. Enforces strict class privacy boundaries and verbatim checks.
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        query = self.feature_text(payload.get('query', ''), '검색어', 200)
        class_id = payload.get('class_id')
        subject = payload.get('subject')

        with self.read_connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor_id,)).fetchone()
            if not user:
                raise self.Error('로그인이 필요합니다.', 401)

            results = []

            # 1. Search official curriculum standards (standards & curriculum_releases)
            curriculum_rows = []
            try:
                curriculum_sql = """SELECT s.code, s.subject, s.grade_band, s.content_area as title, s.body as content
                                    FROM standards s
                                    JOIN curriculum_releases r ON r.id=s.release_id
                                    WHERE r.archived=0"""
                c_params = []
                if subject:
                    curriculum_sql += " AND s.subject=?"
                    c_params.append(subject)
                curriculum_rows = db.execute(curriculum_sql, c_params).fetchall()
            except sqlite3.OperationalError:
                curriculum_rows = []

            for row in curriculum_rows:
                comb = f"{row['title']} {row['content']}"
                if query.lower() in comb.lower():
                    # Extract matched excerpt
                    idx = comb.lower().find(query.lower())
                    start = max(0, idx - 40)
                    end = min(len(comb), idx + len(query) + 40)
                    excerpt = comb[start:end]
                    results.append({
                        'source_type': 'curriculum',
                        'source_id': row['code'],
                        'version': '2022_revised',
                        'title': f"[{row['code']}] {row['title']}",
                        'excerpt': excerpt,
                        'verbatim_match': True,
                        'access_scope': 'public_curriculum',
                        'reviewer_id': 'moe',
                        'used_at': datetime.now(timezone.utc).isoformat()
                    })

            # Also check local curriculum evidence
            cur_ev_sql = """SELECT id, source_id, title, content
                            FROM local_evidence_records
                            WHERE source_type='curriculum' AND status='active'"""
            for row in db.execute(cur_ev_sql).fetchall():
                comb = f"{row['title']} {row['content']}"
                if query.lower() in comb.lower():
                    idx = comb.lower().find(query.lower())
                    start = max(0, idx - 40)
                    end = min(len(comb), idx + len(query) + 40)
                    results.append({
                        'source_type': 'curriculum',
                        'source_id': row['source_id'] or row['id'],
                        'version': 'local',
                        'title': row['title'],
                        'excerpt': comb[start:end],
                        'verbatim_match': True,
                        'access_scope': 'public_curriculum',
                        'reviewer_id': actor_id,
                        'used_at': datetime.now(timezone.utc).isoformat()
                    })

            # 2. Search teacher approved exemplars & rubrics
            # Teacher can access their own exemplars and explicitly shared exemplars from other teachers
            exemplar_sql = """SELECT id, source_id, title, content, is_shared, author_id, class_id
                              FROM local_evidence_records
                              WHERE source_type='exemplar' AND status='active'"""
            ex_rows = db.execute(exemplar_sql).fetchall()
            for row in ex_rows:
                # Boundary check: must be author, in same class, or explicitly shared
                can_read = (row['author_id'] == actor_id) or (row['is_shared'] == 1)
                if can_read and query.lower() in row['content'].lower():
                    results.append({
                        'source_type': 'exemplar',
                        'source_id': row['id'],
                        'version': '1',
                        'title': row['title'],
                        'excerpt': row['content'][:150],
                        'verbatim_match': True,
                        'access_scope': 'shared_exemplar' if row['is_shared'] else 'private_exemplar',
                        'reviewer_id': row['author_id'],
                        'used_at': datetime.now(timezone.utc).isoformat()
                    })

            # 3. Search class student answers (strictly scoped to teacher's class)
            if class_id and user['role'] == 'teacher':
                self.class_access(db, actor_id, class_id, 'read')
                ans_rows = db.execute(
                    '''SELECT v.id as version_id, v.version, v.body, p.title as problem_title, u.display_name as student_name
                       FROM answer_versions v
                       JOIN answers a ON a.id=v.answer_id
                       JOIN assignments asgn ON asgn.id=a.assignment_id
                       JOIN problems p ON p.id=asgn.problem_id
                       JOIN users u ON u.id=a.student_id
                       WHERE asgn.class_id=? AND v.body LIKE ?
                       ORDER BY v.saved_at DESC LIMIT 10''',
                    (class_id, f'%{query}%')
                ).fetchall()
                for row in ans_rows:
                    results.append({
                        'source_type': 'class_answer',
                        'source_id': row['version_id'],
                        'version': str(row['version']),
                        'title': f"{row['problem_title']} - 학생 답안",
                        'excerpt': row['body'][:150],
                        'verbatim_match': True,
                        'access_scope': f'class:{class_id}',
                        'reviewer_id': actor_id,
                        'used_at': datetime.now(timezone.utc).isoformat()
                    })

        has_evidence = len(results) > 0
        return {
            'query': query,
            'results': results,
            'has_evidence': has_evidence,
            'status': 'found' if has_evidence else 'no_evidence',
            'fallback': '근거 없음 (교사 직접 검토 경로를 이용해 주세요.)' if not has_evidence else None
        }

    def register_local_evidence(self, actor, payload):
        """Teacher registers or updates an exemplar for local evidence anchoring."""
        source_type = payload.get('source_type', 'exemplar')
        title = self.feature_text(payload.get('title'), '근거 제목', 200)
        content = self.feature_text(payload.get('content'), '근거 내용', 10000)
        class_id = payload.get('class_id')
        is_shared = 1 if payload.get('is_shared') else 0

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            if class_id:
                self.class_access(db, actor, class_id, 'read')

            eid = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO local_evidence_records(id, source_type, source_id, title, content,
                                                      class_id, author_id, is_shared, status, created_at)
                   VALUES (?,?,?,?,?,?,?,?,'active',?)''',
                (eid, source_type, eid, title, content, class_id, actor, is_shared, now_ts)
            )
            self._audit(db, actor, 'register_evidence', 'local_evidence', eid, {'title': title, 'is_shared': is_shared})

        return {'status': 'registered', 'evidence_id': eid}

    def revoke_local_evidence(self, actor, evidence_id):
        """Revokes evidence. Once revoked, it is purged from search results and marked revoked."""
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            row = db.execute("SELECT * FROM local_evidence_records WHERE id=?", (evidence_id,)).fetchone()
            if not row:
                raise self.Error('근거 자료를 찾을 수 없습니다.', 404)
            if row['author_id'] != actor:
                raise self.Error('본인이 등록한 근거 자료만 철회할 수 있습니다.', 403)

            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute("UPDATE local_evidence_records SET status='revoked', revoked_at=? WHERE id=?", (now_ts, evidence_id))
            self._audit(db, actor, 'revoke_evidence', 'local_evidence', evidence_id)

        return {'status': 'revoked', 'evidence_id': evidence_id}

    # --------------------------------------------------------------------------
    # W25: AI Feedback Draft, Evidence Highlight & Virtual Deliberation
    # --------------------------------------------------------------------------
    def ai_deliberation_preview(self, actor, payload):
        """Generates multi-perspective virtual deliberation drafts side-by-side.
        Validates verbatim matches of extracted quotes; rejects on mismatch.
        """
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        student_id = self.feature_text(payload.get('student_id'), '학생 ID', 64)

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            asgn = self.assignment_access(db, actor, assignment_id, 'grade')
            class_id = asgn['class_id']

            # W23 / Policy check: must have explicit student AI processing permission
            if not self.processing_allowed(db, class_id, student_id, 'external_ai'):
                raise self.Error('해당 학생의 외부 AI 처리 동의가 없어 제안을 생성할 수 없습니다.', 403)

            # Get latest student submission version
            ans = db.execute(
                "SELECT id, submission_status FROM answers WHERE assignment_id=? AND student_id=?",
                (assignment_id, student_id)
            ).fetchone()
            if not ans:
                raise self.Error('제출된 답안을 찾을 수 없습니다.', 404)

            ver = db.execute(
                "SELECT id, version, body FROM answer_versions WHERE answer_id=? ORDER BY version DESC LIMIT 1",
                (ans['id'],)
            ).fetchone()
            if not ver:
                raise self.Error('답안 본문 버전을 찾을 수 없습니다.', 404)

            prob = self.problem_data(db, asgn['problem_id'])
            student_text = ver['body'] or ''
            subject = prob.get('subject') or '교과'
            title = prob.get('title') or '과제'

            # Dynamic Concept & Expression Extraction from student text
            candidates = [w for w in re.split(r'[\s,.?!]+', f"{subject} {title} 증발 햇빛 물 온도 상태변화 수증기 원인 결과 관찰 사실 현상") if len(w) >= 2]
            ev_a = [w for w in candidates if w in student_text][:2]
            if not ev_a:
                words = [w for w in re.split(r'[\s,.?!]+', student_text) if len(w) >= 2]
                ev_a = words[:2] if words else [student_text[:10]]

            connectors = ['때문에', '해서', '하면', '된다', '변한다', '생각한다', '까닭', '결과', '줄어듭니다', '늘어납니다', '나타난다']
            ev_b = [w for w in connectors if w in student_text][:2]
            if not ev_b:
                words_rev = [w for w in re.split(r'[\s,.?!]+', student_text) if len(w) >= 2 and w not in ev_a]
                ev_b = words_rev[:2] if words_rev else ([student_text[-10:]] if len(student_text) >= 10 else [student_text])

            quoted_a = ', '.join(f"'{w}'" for w in ev_a)
            quoted_b = ', '.join(f"'{w}'" for w in ev_b)

            p_a = {
                'perspective_name': f'{subject} 개념 및 내용 타당성 관점',
                'level': '잘함' if len(student_text) >= 30 else '보통',
                'feedback': f"'{title}' 활동과 관련하여 학생 답안에서 {quoted_a} 등의 핵심 내용을 중심으로 교과 개념을 전개하였습니다.",
                'evidence': ev_a,
                'rationale': f'{subject} 성취기준 및 평가 요소에 부합하는 서술을 확인할 수 있습니다.',
                'limitation': '구체적인 관찰 정황이나 추가적인 근거 사례를 보강하면 글의 설득력이 더욱 높아집니다.'
            }
            p_b = {
                'perspective_name': '서술 구성 및 논리적 연결 관점',
                'level': '보통',
                'feedback': f"문장 내에서 {quoted_b} 등의 표현을 활용하여 원인과 결과를 유기적으로 연결하고자 시도하였습니다.",
                'evidence': ev_b,
                'rationale': '서술형 문장의 기본 구조(원인-결과, 주장과 뒷받침)를 충실히 갖추었습니다.',
                'limitation': '문장 간의 접속 관계와 설명의 구체성을 한층 더 다듬을 수 있습니다.'
            }

            # Verbatim Grounding Verification:
            all_evidence = p_a['evidence'] + p_b['evidence']
            for quote in all_evidence:
                if quote not in student_text:
                    # Mismatch found: discard AI result and revert to teacher grading
                    self._audit(db, actor, 'ai_evidence_mismatch', 'answer_version', ver['id'], {'mismatched_quote': quote})
                    return {
                        'status': 'evidence_mismatch',
                        'error': f'답안 원문과 일치하지 않는 인용("{quote}")이 발견되어 AI 제안을 폐기하고 직접 채점으로 전환합니다.',
                        'fallback': 'teacher_direct_grading'
                    }

            delib_id = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO ai_virtual_deliberations(id, assignment_id, student_id, version_id,
                                                        perspective_a_json, perspective_b_json,
                                                        evidence_matches_json, status, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,'draft',?,?)''',
                (delib_id, assignment_id, student_id, ver['id'],
                 stage4_canonical_json(p_a), stage4_canonical_json(p_b),
                 stage4_canonical_json(all_evidence), now_ts, now_ts)
            )

        return {
            'status': 'draft',
            'deliberation_id': delib_id,
            'assignment_id': assignment_id,
            'student_id': student_id,
            'version_id': ver['id'],
            'perspective_a': p_a,
            'perspective_b': p_b,
            'evidence_matches': all_evidence,
            'is_simulated': True,
            'model': 'mock-simulation-gpt-4o-mini',
            'external_api_connected': False,
            'quality_benchmarked': False,
            'engine_notice': '⚠️ 로컬 모의 시뮬레이션 분석 엔진으로 생성된 가상 협의 초안입니다. (실제 외부 유료 API 미호출)',
            'simulation_disclaimer': '현재 단계는 로컬 mock 시뮬레이션으로 동작하며, 교사별 실제 OpenAI API 키 연동 및 실제 AI 평가 품질 검증은 미완료 상태입니다.',
            'notice': '본 비교는 교사 검토용 초안이며 학생에게 자동 발송되거나 점수에 자동 반영되지 않습니다.'
        }

    def ai_confirm_deliberation(self, actor, payload):
        """Teacher explicitly selects and confirms one perspective or custom composite."""
        delib_id = self.feature_text(payload.get('deliberation_id'), '협의 ID', 64)
        choice = payload.get('choice', 'perspective_a')
        custom_feedback = payload.get('custom_feedback')

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            delib = db.execute("SELECT * FROM ai_virtual_deliberations WHERE id=?", (delib_id,)).fetchone()
            if not delib:
                raise self.Error('가상 협의 기록을 찾을 수 없습니다.', 404)

            self.assignment_access(db, actor, delib['assignment_id'], 'grade')
            p_a = json.loads(delib['perspective_a_json'])
            p_b = json.loads(delib['perspective_b_json'])
            selected = p_a if choice == 'perspective_a' else p_b
            final_fb = custom_feedback or selected['feedback']

            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''UPDATE ai_virtual_deliberations
                   SET status='confirmed', confirmed_perspective=?, confirmed_by=?, updated_at=?
                   WHERE id=?''',
                (choice, actor, now_ts, delib_id)
            )
            self._audit(db, actor, 'ai_deliberation_confirmed', 'ai_deliberation', delib_id, {'choice': choice})

        return {
            'status': 'confirmed',
            'deliberation_id': delib_id,
            'selected_perspective': choice,
            'final_feedback': final_fb
        }

    # --------------------------------------------------------------------------
    # W26: Batched AI Requests & Cost Observability Schema
    # --------------------------------------------------------------------------
    def ai_batch_propose(self, actor, payload):
        """Dispatches batched AI proposals with per-answer immutable version tracking,
        idempotency, and privacy-preserving request metrics logging.
        """
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        items = payload.get('items', [])
        if not isinstance(items, list) or len(items) > 50:
            raise self.Error('일괄 처리 항목 수는 1~50개여야 합니다.')

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            asgn = self.assignment_access(db, actor, assignment_id, 'grade')
            class_id = asgn['class_id']

            # Check daily quota
            today = datetime.now(timezone.utc).isoformat()[:10]
            current_count = db.execute(
                "SELECT COUNT(*) as cnt FROM ai_request_metrics WHERE actor_id=? AND substr(created_at, 1, 10)=?",
                (actor, today)
            ).fetchone()['cnt']
            daily_limit = int(os.environ.get('ESSAY_AI_DAILY_REQUESTS', '50'))
            if current_count + len(items) > daily_limit:
                raise self.Error(f'일일 AI 처리 한도({daily_limit}건)를 초과합니다. (오늘 처리: {current_count}건)', 429)

            batch_results = []
            now_ts = datetime.now(timezone.utc).isoformat()

            for item in items:
                student_id = item.get('student_id')
                version_id = item.get('version_id')
                if not student_id or not version_id:
                    continue

                # Idempotency key per (assignment, student, version, kind)
                req_id = hashlib.sha256(f"{assignment_id}:{student_id}:{version_id}:batch".encode()).hexdigest()

                # 1. Check existing metric
                existing = db.execute("SELECT id, status FROM ai_request_metrics WHERE request_id=?", (req_id,)).fetchone()
                if existing:
                    batch_results.append({
                        'student_id': student_id,
                        'version_id': version_id,
                        'status': 'cached',
                        'request_id': req_id
                    })
                    continue

                # 2. Check student permission
                if not self.processing_allowed(db, class_id, student_id, 'external_ai'):
                    batch_results.append({
                        'student_id': student_id,
                        'version_id': version_id,
                        'status': 'skipped_consent_denied',
                        'request_id': req_id
                    })
                    continue

                # 3. Record synthetic metrics (no raw student answer, no API key stored!)
                metric_id = uuid.uuid4().hex
                prompt_tokens = 150
                completion_tokens = 80
                est_cost = (prompt_tokens * 0.0000015) + (completion_tokens * 0.000002)
                duration_ms = 180

                db.execute(
                    '''INSERT INTO ai_request_metrics(id, actor_id, request_id, assignment_id,
                                                      student_id, version_id, kind, model,
                                                      prompt_tokens, completion_tokens, estimated_cost_usd,
                                                      duration_ms, status, is_simulated, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (metric_id, actor, req_id, assignment_id, student_id, version_id,
                     'batch_feedback', 'mock-simulation-gpt-4o-mini', prompt_tokens, completion_tokens,
                     est_cost, duration_ms, 'simulated_success', 1, now_ts)
                )

                batch_results.append({
                    'student_id': student_id,
                    'version_id': version_id,
                    'status': 'simulated_success',
                    'is_simulated': True,
                    'model': 'mock-simulation-gpt-4o-mini',
                    'request_id': req_id,
                    'estimated_cost_usd': round(est_cost, 6)
                })

        return {
            'assignment_id': assignment_id,
            'total_items': len(items),
            'processed': len(batch_results),
            'results': batch_results
        }

    def get_ai_cost_observability(self, actor, class_id=None):
        """Returns aggregated token usage, cost metrics, and limits without leaking raw text.
        Clearly separates real billable calls from simulated requests.
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        with self.read_connection() as db:
            self.role(db, actor_id, 'teacher')
            rows = db.execute(
                '''SELECT model, status, is_simulated, COUNT(*) as req_count,
                          COALESCE(SUM(prompt_tokens), 0) as total_prompt_tokens,
                          COALESCE(SUM(completion_tokens), 0) as total_completion_tokens,
                          COALESCE(SUM(estimated_cost_usd), 0.0) as total_cost_usd
                   FROM ai_request_metrics
                   WHERE actor_id=?
                   GROUP BY model, status, is_simulated''',
                (actor_id,)
            ).fetchall()

            daily_limit = int(os.environ.get('ESSAY_AI_DAILY_REQUESTS', '50'))
            today = datetime.now(timezone.utc).isoformat()[:10]
            today_count = db.execute(
                "SELECT COUNT(*) as cnt FROM ai_request_metrics WHERE actor_id=? AND substr(created_at, 1, 10)=?",
                (actor_id, today)
            ).fetchone()['cnt']

            real_reqs = sum(r['req_count'] for r in rows if not r['is_simulated'])
            sim_reqs = sum(r['req_count'] for r in rows if r['is_simulated'])
            real_cost = sum(r['total_cost_usd'] for r in rows if not r['is_simulated'])
            sim_cost = sum(r['total_cost_usd'] for r in rows if r['is_simulated'])

            return {
                'today_requests': today_count,
                'daily_limit': daily_limit,
                'real_requests': real_reqs,
                'simulated_requests': sim_reqs,
                'real_cost_usd': round(real_cost, 6),
                'simulated_cost_usd': round(sim_cost, 6),
                'metrics_by_model': [dict(r) for r in rows]
            }

    # --------------------------------------------------------------------------
    # W27: AI Provider Selection & Boundary Isolation
    # --------------------------------------------------------------------------
    def ai_providers_list(self, actor):
        """Lists available AI providers. Explicitly isolates institutional/local mock adapters."""
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            rows = db.execute("SELECT provider_id, name, status, rate_limit_rpm, is_active FROM ai_provider_configs").fetchall()
            return [dict(r) for r in rows]

    def ai_provider_test_connection(self, actor, provider_id):
        """Tests provider connectivity without exposing keys to clients."""
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            row = db.execute("SELECT * FROM ai_provider_configs WHERE provider_id=?", (provider_id,)).fetchone()
            if not row:
                raise self.Error('제공자 설정을 찾을 수 없습니다.', 404)

            if row['status'] == 'unsupported':
                return {
                    'provider_id': provider_id,
                    'status': 'unsupported',
                    'available': False,
                    'message': f"{row['name']}는 현재 연결되지 않은 어댑터 경계 상태입니다. 교사 직접 채점 경로를 이용하세요."
                }

            # For OpenAI personal key
            acc = db.execute("SELECT * FROM essay_ai_accounts WHERE owner_id=?", (actor,)).fetchone()
            has_key = bool(acc and acc['encrypted_key'])
            return {
                'provider_id': 'openai',
                'status': 'configured' if has_key else 'key_required',
                'available': has_key,
                'message': '개인 OpenAI API 키가 정상적으로 보호 저장되어 있습니다.' if has_key else '개인 API 키를 먼저 등록해 주세요.'
            }

    def create_observation(self, actor, payload):
        """Creates teacher observation note for student, explicitly marking is_public (0 or 1)."""
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        student_id = self.feature_text(payload.get('student_id'), '학생 ID', 64)
        note_text = self.feature_text(payload.get('note_text'), '관찰 기록', 2000)
        standard_id = _standard_code(payload.get('standard_id'))
        is_public = 1 if payload.get('is_public') is True or payload.get('is_public') == 1 else 0
        observed_at = _observation_date(payload.get('observed_at'))

        with self.connection() as db:
            self.role(db, actor_id, 'teacher')
            self.class_access(db, actor_id, class_id, 'grade')
            mem = db.execute("SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'", (class_id, student_id)).fetchone()
            if not mem:
                raise self.Error('해당 학급의 학생이 아닙니다.', 404)
            oid = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO observations(id, teacher_id, class_id, student_id, standard_id, note_text, is_public, observed_at, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)''',
                (oid, actor_id, class_id, student_id, standard_id, note_text, is_public, observed_at, now_ts)
            )
            self._audit(db, actor_id, 'create_observation', 'observation', oid, {'is_public': is_public})
        return {'status': 'created', 'observation_id': oid, 'is_public': bool(is_public)}

    def list_observations(self, actor, class_id, student_id=None):
        """Lists observations. Teachers can view all notes (with is_public flag).
        Students can ONLY view public notes (is_public=1); private notes are never leaked.
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        with self.read_connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor_id,)).fetchone()
            if not user:
                raise self.Error('로그인이 필요합니다.', 401)
            if user['role'] == 'teacher':
                self.class_access(db, actor_id, class_id, 'read')
                params = [class_id]
                sql = "SELECT id, teacher_id, class_id, student_id, standard_id, note_text, is_public, observed_at, created_at FROM observations WHERE class_id=?"
                if student_id:
                    sql += " AND student_id=?"
                    params.append(student_id)
                sql += " ORDER BY observed_at DESC"
                rows = db.execute(sql, params).fetchall()
                return [dict(r) for r in rows]
            elif user['role'] == 'student':
                if student_id and student_id != actor_id:
                    raise self.Error('다른 학생의 관찰 기록은 조회할 수 없습니다.', 403)
                rows = db.execute(
                    "SELECT id, standard_id, note_text, is_public, observed_at, created_at FROM observations WHERE class_id=? AND student_id=? AND is_public=1 ORDER BY observed_at DESC",
                    (class_id, actor_id)
                ).fetchall()
                return [dict(r) for r in rows]
            else:
                raise self.Error('권한이 없습니다.', 403)

    # --------------------------------------------------------------------------
    # W33: Growth Portfolio / One-Page Report
    # --------------------------------------------------------------------------
    def generate_growth_portfolio(self, actor, class_id, student_id, options=None):
        """Generates grounded growth portfolio report.
        Includes revision trajectories, published grades, public observations.
        Excludes unassessed (marked '미평가', never 0), private notes, peer comments.
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        options = options or {}
        excluded_ids = set(options.get('excluded_ids', []))

        with self.read_connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor_id,)).fetchone()
            if not user:
                raise self.Error('로그인이 필요합니다.', 401)

            if user['role'] == 'teacher':
                self.class_access(db, actor_id, class_id, 'read')
            elif user['role'] == 'student':
                if actor_id != student_id:
                    raise self.Error('다른 학생의 포트폴리오는 조회할 수 없습니다.', 403)
            else:
                raise self.Error('조회 권한이 없습니다.', 403)

            stu = db.execute(
                "SELECT u.id, u.display_name, m.number FROM users u JOIN class_members m ON m.student_id=u.id WHERE u.id=? AND m.class_id=?",
                (student_id, class_id)
            ).fetchone()
            if not stu:
                raise self.Error('해당 학급의 학생 정보를 찾을 수 없습니다.', 404)

            # 1. Answer version histories (W16)
            ans_rows = db.execute(
                '''SELECT a.id as answer_id, asgn.id as assignment_id, p.title as problem_title, p.subject,
                          v.id as version_id, v.version, v.body, v.saved_at as created_at
                   FROM answers a
                   JOIN assignments asgn ON asgn.id=a.assignment_id
                   JOIN problems p ON p.id=asgn.problem_id
                   JOIN answer_versions v ON v.answer_id=a.id
                   WHERE asgn.class_id=? AND a.student_id=?
                   ORDER BY asgn.created_at, v.version''',
                (class_id, student_id)
            ).fetchall()

            history_items = []
            for r in ans_rows:
                if r['version_id'] in excluded_ids:
                    continue
                # Select newest grading revision only (ORDER BY rowid DESC LIMIT 1)
                grade = db.execute(
                    "SELECT * FROM grading_results WHERE answer_version_id=? ORDER BY rowid DESC LIMIT 1",
                    (r['version_id'],)
                ).fetchone()
                f = None
                if grade:
                    f = db.execute(
                        "SELECT body, public FROM feedback WHERE grading_id=?",
                        (grade['id'],)
                    ).fetchone()
                # Public only if grade is confirmed and feedback has public == 1
                is_pub = bool(grade and grade['confirmed'] and f and f['public'])
                eval_display = {
                    'status': 'published' if is_pub else '미평가',
                    'score': grade['total_score'] if (is_pub and grade and grade['total_score'] is not None) else ('미평가' if not is_pub else None),
                    'level': ((grade['level'] if grade else None) or ('잘함' if grade and grade['total_score'] and grade['total_score'] >= 4 else ('보통' if grade and grade['total_score'] else None))) if is_pub else '미평가',
                    'feedback': (f['body'] if (is_pub and f and f['body']) else '')
                }
                history_items.append({
                    'item_id': r['version_id'],
                    'assignment_title': r['problem_title'],
                    'subject': r['subject'],
                    'version': r['version'],
                    'excerpt': r['body'][:120],
                    'created_at': r['created_at'],
                    'evaluation': eval_display
                })

            # 2. Observations from observations table (STRICT: ONLY PUBLIC is_public=1)
            obs_rows = db.execute(
                '''SELECT id, standard_id, note_text as content, observed_at, created_at
                   FROM observations
                   WHERE class_id=? AND student_id=? AND is_public=1
                   ORDER BY observed_at DESC''',
                (class_id, student_id)
            ).fetchall()

            observations = [
                {
                    'observation_id': r['id'],
                    'title': '성실한 관찰 기록',
                    'content': r['content'],
                    'observed_at': r['observed_at'],
                    'created_at': r['created_at']
                }
                for r in obs_rows if r['id'] not in excluded_ids
            ]

            report = {
                'student_id': student_id,
                'student_name': stu['display_name'],
                'student_number': stu['number'],
                'class_id': class_id,
                'generated_at': datetime.now(timezone.utc).isoformat(),
                'version_trajectories': history_items,
                'public_observations': observations
            }

            return report

    def save_growth_portfolio(self, actor, payload):
        """Saves finalized student growth portfolio report."""
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        student_id = self.feature_text(payload.get('student_id'), '학생 ID', 64)
        title = self.feature_text(payload.get('title', '성장 포트폴리오'), '제목', 100)
        items = payload.get('items', {})

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            self.class_access(db, actor, class_id, 'grade')

            pid = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO student_portfolios(id, student_id, class_id, title, items_json, summary_text, created_by, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?)''',
                (pid, student_id, class_id, title, stage4_canonical_json(items), payload.get('summary_text', ''), actor, now_ts, now_ts)
            )
            self._audit(db, actor, 'save_portfolio', 'student_portfolio', pid)

        return {'status': 'saved', 'portfolio_id': pid}

    # --------------------------------------------------------------------------
    # W34: Elementary School Record Draft Grounded in MOE Primary Guidance
    # --------------------------------------------------------------------------
    MOE_2026_GUIDELINE_URL = "https://www.moe.go.kr/boardCnts/viewRenew.do?boardID=316&boardSeq=105372&lev=0&m=0302&opType=N&page=1&s=moe"

    def generate_school_record_draft(self, actor, class_id, student_id, subject):
        """Generates elementary school student record draft (교과학습발달상황 세부능력 및 특기사항)
        strictly grounded in underlying student answer versions and published evaluations.
        Every sentence links to underlying evidence, actual student writing, and MOE guidelines.
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        with self.read_connection() as db:
            self.role(db, actor_id, 'teacher')
            self.class_access(db, actor_id, class_id, 'read')

            stu = db.execute("SELECT display_name FROM users WHERE id=?", (student_id,)).fetchone()
            if not stu:
                raise self.Error('학생 정보를 찾을 수 없습니다.', 404)

            # Retrieve published evaluations and answers for this subject
            rows = db.execute(
                '''SELECT asgn.id as assignment_id, p.title as problem_title, p.unit,
                          v.id as version_id, v.version, v.body, g.level, g.total_score, f.body as feedback, g.updated_at,
                          (SELECT COUNT(*) FROM answer_versions av WHERE av.answer_id=a.id) as total_versions
                   FROM answers a
                   JOIN assignments asgn ON asgn.id=a.assignment_id
                   JOIN problems p ON p.id=asgn.problem_id
                   JOIN answer_versions v ON v.answer_id=a.id
                   JOIN grading_results g ON g.answer_version_id=v.id
                   LEFT JOIN feedback f ON f.grading_id=g.id
                   WHERE asgn.class_id=? AND a.student_id=? AND p.subject=? AND g.confirmed=1
                   ORDER BY g.updated_at''',
                (class_id, student_id, subject)
            ).fetchall()

            standard_title = '2026 교육부 학교생활기록부 기재요령 (초등학교 교과학습발달상황)'

            if not rows:
                return {
                    'student_id': student_id,
                    'subject': subject,
                    'status': 'draft',
                    'draft_text': '평가 완료된 공개 학습 기록이 부족하여 문안을 구성할 수 없습니다. 서술형 평가 결과를 먼저 확정해 주세요.',
                    'evidence_anchors': [],
                    'official_standard': standard_title,
                    'official_guideline_url': self.MOE_2026_GUIDELINE_URL
                }

            sentences = []
            anchors = []

            for r in rows:
                unit_str = f"[{r['unit']}]" if r['unit'] else ""
                body_text = re.sub(r'\s+', ' ', (r['body'] or '')).strip()
                level = r['level']
                if not level:
                    total_score = r['total_score']
                    if total_score is not None:
                        level = '잘함' if total_score >= 4 else ('보통' if total_score >= 2 else '노력 필요')
                    else:
                        level = '보통'
                feedback = (r['feedback'] or '').strip()

                # Describe only recorded student text and published evaluation; do not infer
                # observation, understanding, effort, or reasoning from a score or keywords.
                excerpt = body_text[:180]
                desc = f'답안에 “{excerpt}”라고 작성함' if excerpt else '답안 내용이 비어 있음'

                # Version history proves that multiple versions exist, but not that a
                # particular feedback item caused the revision or that the student acted independently.
                fb_clause = ""
                ver_num = r['version'] or 1
                total_vers = r['total_versions'] or 1
                if feedback:
                    fb_clean = re.sub(r'\s+', ' ', feedback)[:80]
                    fb_clause = f' (확정 평가 수준: {level}; 교사 피드백 기록: “{fb_clean}”)'
                elif ver_num > 1 or total_vers > 1:
                    fb_clause = f' (답안 버전 {ver_num}; 전체 기록 버전 {total_vers})'

                s = f"{unit_str} {r['problem_title']} 활동에서 {desc}{fb_clause}."
                sentences.append(s)
                anchors.append({
                    'sentence': s,
                    'source_type': 'answer_version',
                    'source_id': r['version_id'],
                    'problem_title': r['problem_title'],
                    'answer_excerpt': excerpt,
                    'level': level,
                    'confirmed_feedback': feedback,
                    'timestamp': r['updated_at'],
                    'official_guideline_url': self.MOE_2026_GUIDELINE_URL
                })

            full_draft = ' '.join(sentences)

            return {
                'student_id': student_id,
                'student_name': stu['display_name'],
                'class_id': class_id,
                'subject': subject,
                'status': 'draft',
                'draft_text': full_draft,
                'evidence_anchors': anchors,
                'official_standard': standard_title,
                'official_guideline_url': self.MOE_2026_GUIDELINE_URL,
                'notice': '본 문안은 교사 검토 및 승인 전 초안입니다. 교사의 수정·확정 후에만 공식 기록에 반영할 수 있습니다.'
            }

    DOGMATIC_EXPRESSIONS = [
        '정확히 이해', '완벽히 이해', '완벽히 습득', '성실히 참여', '매우 뛰어남',
        '탁월한 능력', '태도를 보임', '우수한 역량', '성실한 태도'
    ]

    def validate_school_record_guidelines(self, text):
        """Checks for dogmatic, subjective, or speculative phrases discouraged by MOE primary guidelines."""
        warnings = []
        for dogmatic in self.DOGMATIC_EXPRESSIONS:
            if dogmatic in text:
                warnings.append(f"교육부 기재요령상 추측성·단정적 표현('{dogmatic}')은 지양됩니다. 구체적 관찰·수행 사실 위주로 기술해 주세요.")
        return warnings

    def save_school_record_draft(self, actor, payload):
        """Saves reviewed and approved school record draft.
        Enforces explicit teacher approval validation and MOE primary guidance compliance.
        Does not allow clients to bypass approval by sending status='approved'.
        """
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        student_id = self.feature_text(payload.get('student_id'), '학생 ID', 64)
        subject = self.feature_text(payload.get('subject'), '교과목', 64)
        draft_text = self.feature_text(payload.get('draft_text'), '기재 문안', 5000)
        evidence = payload.get('evidence_anchors', [])

        # Approval status requires explicit teacher approval confirmation
        action = payload.get('action')
        is_approved = payload.get('is_approved') is True or action == 'approve'
        status = 'approved' if is_approved else 'draft'

        # MOE Primary Guidance Compliance Check
        warnings = self.validate_school_record_guidelines(draft_text)

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            self.class_access(db, actor, class_id, 'grade')

            rid = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO school_record_drafts(id, student_id, class_id, subject, draft_text,
                                                    grounding_evidence_json, status, teacher_id, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(class_id, student_id, subject) DO UPDATE SET
                       draft_text=excluded.draft_text,
                       grounding_evidence_json=excluded.grounding_evidence_json,
                       status=excluded.status,
                       teacher_id=excluded.teacher_id,
                       updated_at=excluded.updated_at''',
                (rid, student_id, class_id, subject, draft_text, stage4_canonical_json(evidence), status, actor, now_ts, now_ts)
            )
            self._audit(db, actor, 'save_school_record', 'school_record', rid, {
                'subject': subject, 'status': status, 'is_approved': is_approved, 'warnings_count': len(warnings)
            })

        return {
            'status': 'saved',
            'record_id': rid,
            'approval_status': status,
            'guideline_warnings': warnings,
            'message': '생활기록부 문안이 성공적으로 승인·확정되었습니다.' if status == 'approved' else '생활기록부 문안이 임시 저장(초안)되었습니다.'
        }

    # --------------------------------------------------------------------------
    # W35: Education Office CSV Prototype Adapter
    # --------------------------------------------------------------------------
    def preview_education_office_csv(self, actor, class_id):
        """Previews generic education office CSV export with validation and duplicate checks.
        Explicitly marked as inactive prototype ('미지원/시제품') since official spec is unconfirmed.
        """
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            self.class_access(db, actor, class_id, 'read')

            rows = db.execute(
                '''SELECT u.id as student_id, m.number, u.display_name as name,
                          p.subject, p.unit, p.title as problem_title,
                          g.level, g.total_score, f.body as feedback, g.updated_at
                   FROM class_members m
                   JOIN users u ON u.id=m.student_id
                   LEFT JOIN answers a ON a.student_id=u.id
                   LEFT JOIN assignments asgn ON asgn.id=a.assignment_id AND asgn.class_id=m.class_id
                   LEFT JOIN problems p ON p.id=asgn.problem_id
                   LEFT JOIN answer_versions v ON v.answer_id=a.id
                   LEFT JOIN grading_results g ON g.answer_version_id=v.id AND g.confirmed=1
                   LEFT JOIN feedback f ON f.grading_id=g.id
                   WHERE m.class_id=? AND m.status='active'
                   ORDER BY CAST(m.number AS INTEGER), u.display_name''',
                (class_id,)
            ).fetchall()

            preview_items = []
            seen_students = set()
            duplicates = 0

            for r in rows:
                if (r['student_id'], r['problem_title']) in seen_students:
                    duplicates += 1
                seen_students.add((r['student_id'], r['problem_title']))

                preview_items.append({
                    'number': r['number'],
                    'name': r['name'],
                    'subject': r['subject'] or '-',
                    'unit': r['unit'] or '-',
                    'problem': r['problem_title'] or '-',
                    'level': r['level'] or '미평가',
                    'feedback': r['feedback'] or '',
                    'date': r['updated_at'] or '-'
                })

            return {
                'adapter_status': 'unsupported_prototype',
                'notice': '교육청 공식 연계 규격이 미확정되어 범용 매핑 시제품 상태입니다. 공식 나이스/하이러닝 직접 연동을 보장하지 않습니다.',
                'total_rows': len(preview_items),
                'duplicate_rows': duplicates,
                'preview_rows': preview_items[:10],
                'all_rows': preview_items
            }

    def sanitize_csv_cell(self, val):
        """Neutralizes spreadsheet formula injection attacks (=, +, -, @, \\t, \\r)
        and formats strings safely for CSV according to RFC 4180.
        """
        if val is None:
            return ""
        s = str(val)
        # Prevent spreadsheet formula injection (=, +, -, @, \t, \r)
        if s and s[0] in ('=', '+', '-', '@', '\t', '\r'):
            s = "'" + s
        return s

    def export_education_office_csv(self, actor, class_id, encoding='utf-8-sig'):
        """Generates generic CSV string with minimal PII across ALL class records,
        fully defended against CSV formula injection and conforming to RFC 4180.
        """
        prev = self.preview_education_office_csv(actor, class_id)
        rows_to_export = prev.get('all_rows', prev.get('preview_rows', []))

        output = io.StringIO()
        writer = csv.writer(output, quoting=csv.QUOTE_ALL, lineterminator='\r\n')

        headers = ["번호", "이름", "교과", "단원", "평가문항", "성취수준", "교사피드백", "평가일자"]
        writer.writerow([self.sanitize_csv_cell(h) for h in headers])

        for row in rows_to_export:
            writer.writerow([
                self.sanitize_csv_cell(row.get('number')),
                self.sanitize_csv_cell(row.get('name')),
                self.sanitize_csv_cell(row.get('subject')),
                self.sanitize_csv_cell(row.get('unit')),
                self.sanitize_csv_cell(row.get('problem')),
                self.sanitize_csv_cell(row.get('level')),
                self.sanitize_csv_cell(row.get('feedback')),
                self.sanitize_csv_cell(row.get('date')),
            ])

        csv_text = output.getvalue()
        if encoding == 'utf-8-sig' and not csv_text.startswith('\ufeff'):
            csv_text = '\ufeff' + csv_text
        return csv_text

    # --------------------------------------------------------------------------
    # W36: Conditional Retention & Deletion Policy (Dual Approval Workflow)
    # --------------------------------------------------------------------------
    def verify_user_password(self, db, user_id, password):
        """Verifies teacher/admin password securely via PBKDF2 hash comparison."""
        if not password or not isinstance(password, str):
            return False
        row = db.execute(
            "SELECT c.*, u.role, u.status FROM essay_credentials c JOIN users u ON u.id=c.user_id WHERE c.user_id=? AND u.status='active'",
            (user_id,)
        ).fetchone()
        if not row:
            row = db.execute(
                "SELECT c.*, u.role, u.status FROM essay_credentials c JOIN users u ON u.id=c.user_id WHERE c.login=? AND u.status='active'",
                (user_id,)
            ).fetchone()
        if not row:
            return False
        calc_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), row['salt'].encode(), 210000).hex()
        return hmac.compare_digest(calc_hash, row['secret_hash'])

    def get_retention_policy(self, actor, class_id):
        """Retrieves data retention policy for class. Default is unconfigured."""
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        with self.read_connection() as db:
            self.role(db, actor_id, 'teacher')
            self.class_access(db, actor_id, class_id, 'read')

            row = db.execute("SELECT * FROM retention_policies WHERE class_id=?", (class_id,)).fetchone()
            if not row:
                return {
                    'class_id': class_id,
                    'status': 'unconfigured',
                    'retention_days': 365,
                    'message': '학교 보존 정책 미설정 상태입니다. 법적·학사적 기준 확정 전까지 런타임 자동 삭제는 비활성화됩니다.',
                    'backup_rule': 'keep_immutable (불변 백업 영구 보존)',
                    'scopes': {
                        'db_answers': '보존',
                        'answer_media': '보존',
                        'transcripts_ocr_stt': '보존',
                        'exported_files': '보존',
                        'audit_logs': '보존 (최소 6개월)',
                        'backups': '영구 보존 (삭제 대상 제외)'
                    }
                }
            return dict(row)

    def save_retention_policy(self, actor, payload):
        """Configures retention policy. Requires two distinct teachers.
        Transitions to 'pending_second_approval' until approver 2 authenticates and confirms.
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        retention_days = int(payload.get('retention_days', 365))
        if retention_days < 1:
            raise self.Error('보존 기간은 1일 이상이어야 합니다.')

        approver_1 = actor_id
        approver_2 = payload.get('approver_2') or payload.get('approver_2_id')
        if not approver_2:
            raise self.Error('2차 승인자(동료 교사 또는 관리자)를 지정해야 합니다.')

        with self.connection() as db:
            self.role(db, actor_id, 'teacher')
            self.own_class(db, actor_id, class_id)

            # Find approver 2 in users table
            app2_row = db.execute(
                "SELECT id, role, display_name FROM users WHERE (id=? OR id=(SELECT user_id FROM essay_credentials WHERE login=?)) AND role='teacher' AND status='active'",
                (approver_2, approver_2)
            ).fetchone()
            if not app2_row:
                raise self.Error('유효한 2차 승인자(교사)를 찾을 수 없습니다.', 404)

            app2_id = app2_row['id']
            if app2_id == approver_1:
                raise self.Error('1차 승인자와 2차 승인자는 서로 다른 교사여야 합니다.', 400)

            status = 'pending_second_approval'
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO retention_policies(class_id, retention_days, status, policy_version,
                                                   approver_1, approver_2, approved_at, backup_retention_rule,
                                                   scope_breakdown_json, updated_at)
                   VALUES (?,?,?,1,?,?,NULL,'keep_immutable',?,?)
                   ON CONFLICT(class_id) DO UPDATE SET
                       retention_days=excluded.retention_days,
                       status=excluded.status,
                       approver_1=excluded.approver_1,
                       approver_2=excluded.approver_2,
                       approved_at=NULL,
                       updated_at=excluded.updated_at''',
                (class_id, retention_days, status, approver_1, app2_id,
                 stage4_canonical_json({'db': True, 'media': True, 'transcripts': True}), now_ts)
            )
            self._audit(db, actor_id, 'save_retention_policy', 'retention_policy', class_id, {
                'status': status, 'approver_1': approver_1, 'approver_2': app2_id
            })

        return {
            'status': status,
            'class_id': class_id,
            'approver_1': approver_1,
            'approver_2': app2_id,
            'message': '보유 정책 초안이 저장되었습니다. 2차 승인자의 비밀번호 확인 인증 후 최종 승인 상태로 전환됩니다.'
        }

    def confirm_retention_policy(self, actor, payload):
        """Approver 2 verifies their identity with password and approves the policy."""
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        password = payload.get('password')
        if not password:
            raise self.Error('2차 승인을 위해 비밀번호를 입력해 주세요.', 400)

        with self.connection() as db:
            self.role(db, actor_id, 'teacher')
            pol = db.execute("SELECT * FROM retention_policies WHERE class_id=?", (class_id,)).fetchone()
            if not pol:
                raise self.Error('해당 학급의 보존 정책이 존재하지 않습니다.', 404)
            if pol['approver_2'] != actor_id:
                raise self.Error('지정된 2차 승인자 본인만 정책을 승인할 수 있습니다.', 403)

            # Cryptographic verification of password
            if not self.verify_user_password(db, actor_id, password):
                raise self.Error('2차 승인자의 비밀번호가 일치하지 않습니다.', 403)

            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                "UPDATE retention_policies SET status='approved', approved_at=?, updated_at=? WHERE class_id=?",
                (now_ts, now_ts, class_id)
            )
            self._audit(db, actor_id, 'confirm_retention_policy', 'retention_policy', class_id, {'status': 'approved'})

        return {
            'status': 'approved',
            'class_id': class_id,
            'approved_at': now_ts,
            'message': '2차 승인이 완료되어 보유·삭제 정책이 확정되었습니다.'
        }

    def preview_retention_deletion(self, actor, class_id):
        """Non-destructive preview of data past retention expiration,
        including detailed list of specific records and counts by scope.
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        with self.read_connection() as db:
            self.role(db, actor_id, 'teacher')
            self.class_access(db, actor_id, class_id, 'read')

            policy = db.execute("SELECT * FROM retention_policies WHERE class_id=?", (class_id,)).fetchone()
            if not policy or policy['status'] != 'approved':
                return {
                    'class_id': class_id,
                    'can_execute': False,
                    'reason': '보유·삭제 정책이 확정 및 2인 승인되지 않아 삭제 대상을 계산할 수 없습니다.',
                    'expired_items_count': 0,
                    'details': []
                }

            days = policy['retention_days']
            cutoff = time.time() - (days * 86400)
            cutoff_iso = datetime.fromtimestamp(cutoff, timezone.utc).isoformat()

            # Find all expired answer versions with detailed metadata: one row per
            # version, chosen by the same joins and conditions as the deletion.
            # Problem and user rows only label a row, so a missing one keeps it.
            expired_rows = db.execute(
                '''SELECT v.id as version_id, v.version, v.saved_at, a.id as answer_id,
                          a.student_id as student_id,
                          CASE WHEN u.id IS NULL THEN '(삭제된 계정)' ELSE u.display_name END as student_name,
                          cm.number as student_number,
                          asgn.id as assignment_id,
                          CASE WHEN p.id IS NULL THEN '(삭제된 문제)' ELSE p.title END as problem_title,
                          (SELECT COUNT(*) FROM answer_version_media avm WHERE avm.version_id=v.id) as media_count,
                          (SELECT COUNT(*) FROM answer_transcripts at JOIN answer_media am ON am.id=at.media_id WHERE am.answer_version_id=v.id) as transcript_count
                   FROM answer_versions v
                   JOIN answers a ON a.id=v.answer_id
                   JOIN assignments asgn ON asgn.id=a.assignment_id
                   LEFT JOIN problems p ON p.id=asgn.problem_id
                   LEFT JOIN users u ON u.id=a.student_id
                   LEFT JOIN class_members cm ON cm.class_id=asgn.class_id AND cm.student_id=a.student_id
                   WHERE asgn.class_id=? AND v.saved_at < ?
                   ORDER BY v.saved_at''',
                (class_id, cutoff_iso)
            ).fetchall()
            v_ids = [r['version_id'] for r in expired_rows]
            gradings_by_version, total_gradings = self._retention_preview_gradings(db, v_ids)

            details = []
            expired_per_answer = {}

            for r in expired_rows:
                expired_per_answer[r['answer_id']] = expired_per_answer.get(r['answer_id'], 0) + 1
                m_cnt = r['media_count'] or 0
                t_cnt = r['transcript_count'] or 0
                latest = gradings_by_version.get(r['version_id'])

                details.append({
                    'version_id': r['version_id'],
                    'answer_id': r['answer_id'],
                    'version_number': r['version'],
                    'student_id': r['student_id'],
                    'student_name': r['student_name'],
                    'student_number': r['student_number'],
                    'assignment_id': r['assignment_id'],
                    'assignment_title': r['problem_title'],
                    'saved_at': r['saved_at'],
                    'media_count': m_cnt,
                    'transcript_count': t_cnt,
                    'has_grading': latest is not None,
                    'grading_info': (latest['level'] or (f"{latest['total_score']}점" if latest['total_score'] is not None else None)) if latest is not None else None
                })

            # Same rule as the deletion: an answer goes only when none of its versions survives.
            expired_answers_count = sum(
                1 for aid, expired in expired_per_answer.items()
                if db.execute('SELECT COUNT(*) FROM answer_versions WHERE answer_id=?', (aid,)).fetchone()[0] == expired
            )

            media_plan = self._retention_media_plan(db, v_ids)
            total_media = sum(not keep for _, keep in media_plan)
            total_transcripts = sum(
                db.execute('SELECT COUNT(*) FROM answer_transcripts WHERE media_id=?', (mid,)).fetchone()[0]
                for mid, keep in media_plan if not keep
            )
            if v_ids:
                # Same rule as the deletion: the old transcripts table counts when it exists.
                placeholders = ','.join('?' for _ in v_ids)
                try:
                    total_transcripts += db.execute(
                        f"SELECT COUNT(*) as c FROM transcripts WHERE version_id IN ({placeholders})", v_ids
                    ).fetchone()['c']
                except sqlite3.OperationalError:
                    pass
            all_ai_jobs = db.execute(
                '''SELECT id, question_type, count, status, created_at
                   FROM essay_ai_authoring_jobs
                   WHERE class_id=? ORDER BY created_at''',
                (class_id,)
            ).fetchall()
            expired_ai_jobs = [
                row for row in all_ai_jobs
                if _is_before_retention_cutoff(row['created_at'], cutoff_iso)
            ]
            game_sessions = db.execute(
                "SELECT id,status,closed_at FROM game_content_sessions WHERE class_id=? AND status!='active' AND closed_at IS NOT NULL",
                (class_id,)
            ).fetchall()
            expired_game_sessions = [row for row in game_sessions
                                     if _is_before_retention_cutoff(row['closed_at'], cutoff_iso)]
            expired_game_session_ids = [row['id'] for row in expired_game_sessions]
            game_attempts_count = 0
            game_progress_count = 0
            game_participants_count = 0
            if expired_game_session_ids:
                for offset in range(0, len(expired_game_session_ids), 300):
                    batch = expired_game_session_ids[offset:offset + 300]
                    marks = ','.join('?' for _ in batch)
                    game_attempts_count += db.execute(
                        f"SELECT COUNT(*) FROM game_content_attempts WHERE session_id IN ({marks})", batch
                    ).fetchone()[0]
                    game_progress_count += db.execute(
                        f"SELECT COUNT(*) FROM game_content_progress WHERE session_id IN ({marks})", batch
                    ).fetchone()[0]
                    game_participants_count += db.execute(
                        f"SELECT COUNT(*) FROM game_content_participants WHERE session_id IN ({marks})", batch
                    ).fetchone()[0]
            return {
                'class_id': class_id,
                'can_execute': True,
                'retention_days': days,
                'cutoff_date': cutoff_iso,
                'expired_answers_count': expired_answers_count,
                'expired_versions_count': len(expired_rows),
                'expired_media_count': total_media,
                'preserved_media_count': sum(bool(keep) for _, keep in media_plan),
                'expired_transcripts_count': total_transcripts,
                'expired_gradings_count': total_gradings,
                'expired_ai_authoring_jobs_count': len(expired_ai_jobs),
                'expired_ai_authoring_jobs': [dict(row) for row in expired_ai_jobs],
                'expired_game_content_sessions_count': len(expired_game_sessions),
                'expired_game_content_attempts_count': game_attempts_count,
                'expired_game_content_progress_count': game_progress_count,
                'expired_game_content_participants_count': game_participants_count,
                'expired_game_content_sessions': [
                    {'session_id': row['id'], 'status': row['status'], 'closed_at': row['closed_at']}
                    for row in expired_game_sessions
                ],
                'details': details,
                'notice': '학급에 연결된 AI 초안과 종료된 문항 게임의 학생 시도·진행 기록은 확정된 보존 기간과 2인 승인 삭제 절차를 따릅니다. 교사가 재사용하는 문항 세트, 불변 백업, 과제 스냅샷은 삭제 대상에서 제외됩니다.'
            }

    def _retention_preview_gradings(self, db, version_ids):
        """Preview only: the newest grading per expired version and the number of grading rows.

        The rows are those the deletion selects (every grading of an expired version);
        the newest is the largest (updated_at, created_at, id).
        """
        if not version_ids:
            return {}, 0
        marks = ','.join('?' for _ in version_ids)
        rows = db.execute(
            f'''SELECT id, answer_version_id, level, total_score, created_at, updated_at
                FROM grading_results WHERE answer_version_id IN ({marks})''',
            version_ids
        ).fetchall()
        latest = {}
        for row in rows:
            key = (row['updated_at'] or '', row['created_at'] or '', row['id'] or '')
            current = latest.get(row['answer_version_id'])
            if current is None or key > current[0]:
                latest[row['answer_version_id']] = (key, row)
        return {vid: row for vid, (_, row) in latest.items()}, len(rows)

    def _retention_media_plan(self, db, version_ids):
        """Find affected media and a surviving version/feedback reference to preserve."""
        if not version_ids:
            return []
        marks = ','.join('?' for _ in version_ids)
        candidates = db.execute(
            f'''SELECT id FROM answer_media WHERE answer_version_id IN ({marks})
                OR id IN (SELECT media_id FROM answer_version_media WHERE version_id IN ({marks}))''',
            version_ids + version_ids
        ).fetchall()
        plan = []
        for row in candidates:
            mid = row['id']
            surviving = db.execute(
                f'''SELECT version_id FROM answer_version_media WHERE media_id=?
                    AND version_id NOT IN ({marks}) ORDER BY version_id LIMIT 1''',
                [mid] + version_ids
            ).fetchone()
            feedback = db.execute('SELECT 1 FROM teacher_voice_feedbacks WHERE media_id=? LIMIT 1', (mid,)).fetchone()
            # A feedback reference preserves the media without requiring an answer version.
            plan.append((mid, surviving['version_id'] if surviving else (True if feedback else None)))
        return plan

    def execute_retention_deletion(self, actor, payload):
        """Executes actual deletion workflow only when policy is approved and dual authenticated.
        Authenticates approver 2 password, executes real DB deletion of expired items,
        while strictly preserving immutable snapshots and backups.
        """
        actor_id = actor['id'] if isinstance(actor, dict) else actor
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        dual_confirmed = payload.get('dual_confirmed') is True
        approver_2_id = payload.get('approver_2_id') or payload.get('approver_2')
        approver_2_password = payload.get('approver_2_password')

        with self.connection() as db:
            self.role(db, actor_id, 'teacher')
            self.own_class(db, actor_id, class_id)

            policy, target_id = self._retention_verify_second_approver(class_id, dual_confirmed, approver_2_id, approver_2_password, db)

            # ------------------------------------------------------------------
            # MANDATORY PRE-DELETION BACKUP GUARANTEE
            # Guaranteed creation of an immutable SQLite snapshot before any deletion
            # ------------------------------------------------------------------
            pre_deletion_backup_path = self._retention_pre_deletion_backup()

            # ------------------------------------------------------------------
            # REAL DATABASE DELETION
            # ------------------------------------------------------------------
            days = policy['retention_days']
            cutoff = time.time() - (days * 86400)
            cutoff_iso = datetime.fromtimestamp(cutoff, timezone.utc).isoformat()

            # Find all expired answer versions for this class
            expired_versions = db.execute(
                '''SELECT v.id as version_id, v.answer_id
                   FROM answer_versions v
                   JOIN answers a ON a.id=v.answer_id
                   JOIN assignments asgn ON asgn.id=a.assignment_id
                   WHERE asgn.class_id=? AND v.saved_at < ?''',
                (class_id, cutoff_iso)
            ).fetchall()

            all_ai_jobs = db.execute(
                '''SELECT id, owner_id, class_id, request_id, request_fingerprint, status,
                          question_type, count, standards_json, input_json, result_json,
                          usage_json, error, created_at, updated_at
                   FROM essay_ai_authoring_jobs WHERE class_id=?''',
                (class_id,)
            ).fetchall()
            expired_ai_jobs = [
                row for row in all_ai_jobs
                if _is_before_retention_cutoff(row['created_at'], cutoff_iso)
            ]
            expired_ai_job_ids = [row['id'] for row in expired_ai_jobs]

            v_ids = [r['version_id'] for r in expired_versions]
            deleted_answers_cnt, deleted_gradings_cnt, deleted_media_cnt, deleted_transcripts_cnt = self._retention_delete_expired_answers(db, expired_versions, v_ids)

            deleted_ai_authoring_jobs_cnt = 0
            if expired_ai_job_ids:
                placeholders = ','.join('?' for _ in expired_ai_job_ids)
                deleted_ai_authoring_jobs_cnt = db.execute(
                    f"DELETE FROM essay_ai_authoring_jobs WHERE id IN ({placeholders})",
                    expired_ai_job_ids,
                ).rowcount

            # Expired, already-closed game sessions and their student records are
            # removed; active sessions and teacher-owned reusable sets are retained.
            deleted_game_attempts_cnt, deleted_game_progress_cnt, deleted_game_participants_cnt, deleted_game_sessions_cnt = self._retention_delete_expired_game_content(class_id, db, cutoff_iso)

            # Record deletion execution log
            lid = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO retention_deletion_logs(id, class_id, requested_by, scope, preview_json, executed, dual_confirmed, created_at)
                   VALUES (?,?,?,?,?,1,1,?)''',
                (lid, class_id, actor_id, 'expired_records', stage4_canonical_json({
                    'retention_days': days,
                    'cutoff_date': cutoff_iso,
                    'deleted_versions_count': len(v_ids),
                    'deleted_answers_count': deleted_answers_cnt,
                    'deleted_media_count': deleted_media_cnt,
                    'deleted_transcripts_count': deleted_transcripts_cnt,
                    'deleted_gradings_count': deleted_gradings_cnt,
                    'deleted_ai_authoring_jobs_count': deleted_ai_authoring_jobs_cnt,
                    'ai_authoring_job_ids': expired_ai_job_ids,
                    'deleted_game_content_sessions_count': deleted_game_sessions_cnt,
                    'deleted_game_content_attempts_count': deleted_game_attempts_cnt,
                    'deleted_game_content_progress_count': deleted_game_progress_cnt,
                    'deleted_game_content_participants_count': deleted_game_participants_cnt,
                    'teacher_game_content_sets_preserved': True,
                    'approver_1': actor_id,
                    'approver_2': target_id,
                    'pre_deletion_backup': pre_deletion_backup_path,
                    'preserved_snapshots': True,
                    'preserved_backups': True
                }), now_ts)
            )
            self._audit(db, actor_id, 'execute_retention_deletion', 'class', class_id, {
                'log_id': lid, 'deleted_versions': len(v_ids), 'deleted_answers': deleted_answers_cnt,
                'deleted_media': deleted_media_cnt, 'deleted_transcripts': deleted_transcripts_cnt,
                'deleted_ai_authoring_jobs': deleted_ai_authoring_jobs_cnt,
                'deleted_game_content_sessions': deleted_game_sessions_cnt,
                'deleted_game_content_attempts': deleted_game_attempts_cnt,
                'deleted_game_content_progress': deleted_game_progress_cnt,
                'pre_deletion_backup': pre_deletion_backup_path
            })

        return {
            'status': 'executed',
            'log_id': lid,
            'deleted_versions_count': len(v_ids),
            'deleted_answers_count': deleted_answers_cnt,
            'deleted_media_count': deleted_media_cnt,
            'deleted_transcripts_count': deleted_transcripts_cnt,
            'deleted_gradings_count': deleted_gradings_cnt,
            'deleted_ai_authoring_jobs_count': deleted_ai_authoring_jobs_cnt,
            'deleted_game_content_sessions_count': deleted_game_sessions_cnt,
            'deleted_game_content_attempts_count': deleted_game_attempts_cnt,
            'deleted_game_content_progress_count': deleted_game_progress_cnt,
            'deleted_game_content_participants_count': deleted_game_participants_cnt,
            'teacher_game_content_sets_preserved': True,
            'pre_deletion_backup': pre_deletion_backup_path,
            'preserved_snapshots': True,
            'preserved_backups': True,
            'message': f'보존 기한 경과 데이터(답안 버전 {len(v_ids)}건, 미디어 {deleted_media_cnt}건, 전사문 {deleted_transcripts_cnt}건, AI 초안 {deleted_ai_authoring_jobs_cnt}건)를 안전하게 삭제했습니다. 삭제 전 복구용 백업이 생성되었습니다.'
        }

    def _retention_verify_second_approver(self, class_id, dual_confirmed, approver_2_id, approver_2_password, db):
        """Check the approved policy and verify the second approver before deletion."""
        policy = db.execute("SELECT * FROM retention_policies WHERE class_id=?", (class_id,)).fetchone()
        if not policy or policy['status'] != 'approved':
            raise self.Error('보유·삭제 정책이 확정 및 2인 승인되지 않아 실제 삭제를 실행할 수 없습니다.', 400)

        if not dual_confirmed:
            raise self.Error('삭제 실행을 위해서는 관리자의 2차 승인 확인이 필수입니다.', 400)

        if not approver_2_id or not approver_2_password:
            raise self.Error('2차 승인자의 확인 계정과 비밀번호가 필요합니다.', 400)

        # Verify approver 2 identity matches policy
        if policy['approver_2'] != approver_2_id:
            app2_row = db.execute(
                "SELECT id FROM users WHERE id=? OR id=(SELECT user_id FROM essay_credentials WHERE login=?)",
                (approver_2_id, approver_2_id)
            ).fetchone()
            if not app2_row or app2_row['id'] != policy['approver_2']:
                raise self.Error('지정된 2차 승인자와 일치하지 않습니다.', 403)
            target_id = app2_row['id']
        else:
            target_id = policy['approver_2']

        # Cryptographic verification of approver 2 password
        if not self.verify_user_password(db, target_id, approver_2_password):
            raise self.Error('2차 승인자의 비밀번호가 일치하지 않아 삭제를 실행할 수 없습니다.', 403)
        return policy, target_id

    def _retention_pre_deletion_backup(self):
        """Write and integrity-check the mandatory pre-deletion SQLite backup."""
        backup_dir = Path(self.path).parent / 'backups'
        backup_dir.mkdir(exist_ok=True)
        pre_backup_target = backup_dir / (
            datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') +
            '-before-retention-deletion-' + uuid.uuid4().hex[:8] + '.sqlite3'
        )
        # Do not call backup() on the BEGIN IMMEDIATE connection: SQLite may wait
        # indefinitely while it tries to checkpoint that connection's active txn.
        # A separate read-only connection captures the committed pre-deletion DB;
        # the active writer lock prevents competing writes until this txn completes.
        with self.read_connection() as source, closing(sqlite3.connect(str(pre_backup_target), timeout=15)) as dst:
            source.backup(dst)
            dst.execute('PRAGMA journal_mode=DELETE')  # backups stay single, self-contained files
            result = dst.execute('PRAGMA integrity_check').fetchone()
            if not result or result[0] != 'ok':
                pre_backup_target.unlink(missing_ok=True)
                raise self.Error('삭제 전 백업의 무결성 검증에 실패하여 삭제를 중단했습니다.', 500)
        pre_deletion_backup_path = str(pre_backup_target)
        return pre_deletion_backup_path

    def _retention_delete_expired_answers(self, db, expired_versions, v_ids):
        """Delete expired answer versions with their gradings, media, transcripts and empty answers."""
        deleted_answers_cnt = 0
        deleted_gradings_cnt = 0
        deleted_media_cnt = 0
        deleted_transcripts_cnt = 0

        if v_ids:
            placeholders = ','.join('?' for _ in v_ids)

            # 1. Feedback & Grading scores & Grading results
            g_rows = db.execute(f"SELECT id FROM grading_results WHERE answer_version_id IN ({placeholders})", v_ids).fetchall()
            g_ids = [g['id'] for g in g_rows]
            deleted_gradings_cnt = len(g_ids)
            if g_ids:
                g_placeholders = ','.join('?' for _ in g_ids)
                db.execute(f"DELETE FROM feedback WHERE grading_id IN ({g_placeholders})", g_ids)
                db.execute(f"DELETE FROM grading_scores WHERE grading_id IN ({g_placeholders})", g_ids)
                db.execute(f"DELETE FROM grading_results WHERE id IN ({g_placeholders})", g_ids)

            # 2. Virtual Deliberations
            db.execute(f"DELETE FROM ai_virtual_deliberations WHERE version_id IN ({placeholders})", v_ids)

            # 3. Detach expired versions first. Shared media and its transcripts
            # remain available to surviving versions or voice-feedback records.
            media_plan = self._retention_media_plan(db, v_ids)
            db.execute(f"DELETE FROM answer_version_media WHERE version_id IN ({placeholders})", v_ids)
            for mid, keep in media_plan:
                if keep:
                    db.execute('UPDATE answer_media SET answer_version_id=? WHERE id=?',
                               (None if keep is True else keep, mid))
                else:
                    deleted_transcripts_cnt += db.execute(
                        'DELETE FROM answer_transcripts WHERE media_id=?', (mid,)
                    ).rowcount
                    deleted_media_cnt += db.execute('DELETE FROM answer_media WHERE id=?', (mid,)).rowcount

            try:
                t_cnt2 = db.execute(f"SELECT COUNT(*) as c FROM transcripts WHERE version_id IN ({placeholders})", v_ids).fetchone()['c']
                deleted_transcripts_cnt += t_cnt2
                db.execute(f"DELETE FROM transcripts WHERE version_id IN ({placeholders})", v_ids)
            except sqlite3.OperationalError:
                pass

            # 4. Answer versions
            db.execute(f"DELETE FROM answer_versions WHERE id IN ({placeholders})", v_ids)

            # 5. Clean up empty answers
            ans_ids = list({r['answer_id'] for r in expired_versions})
            for aid in ans_ids:
                rem = db.execute("SELECT COUNT(*) as c FROM answer_versions WHERE answer_id=?", (aid,)).fetchone()['c']
                if rem == 0:
                    db.execute("DELETE FROM answers WHERE id=?", (aid,))
                    deleted_answers_cnt += 1
        return deleted_answers_cnt, deleted_gradings_cnt, deleted_media_cnt, deleted_transcripts_cnt

    def _retention_delete_expired_game_content(self, class_id, db, cutoff_iso):
        """Delete expired closed game sessions and their student records in batches."""
        game_session_rows = db.execute(
            "SELECT id,closed_at FROM game_content_sessions WHERE class_id=? AND status!='active' AND closed_at IS NOT NULL",
            (class_id,)
        ).fetchall()
        expired_game_session_ids = [row['id'] for row in game_session_rows
                                    if _is_before_retention_cutoff(row['closed_at'], cutoff_iso)]
        deleted_game_attempts_cnt = 0
        deleted_game_progress_cnt = 0
        deleted_game_participants_cnt = 0
        for offset in range(0, len(expired_game_session_ids), 300):
            batch = expired_game_session_ids[offset:offset + 300]
            placeholders = ','.join('?' for _ in batch)
            deleted_game_attempts_cnt += db.execute(
                f"DELETE FROM game_content_attempts WHERE session_id IN ({placeholders})", batch
            ).rowcount
            deleted_game_progress_cnt += db.execute(
                f"DELETE FROM game_content_progress WHERE session_id IN ({placeholders})", batch
            ).rowcount
            deleted_game_participants_cnt += db.execute(
                f"DELETE FROM game_content_participants WHERE session_id IN ({placeholders})", batch
            ).rowcount
            db.execute(f"DELETE FROM game_content_sessions WHERE id IN ({placeholders})", batch)
        deleted_game_sessions_cnt = len(expired_game_session_ids)
        return deleted_game_attempts_cnt, deleted_game_progress_cnt, deleted_game_participants_cnt, deleted_game_sessions_cnt

    def restore_from_backup(self, backup_path, actor=None):
        """Trusted offline operator only: stop the server before calling this method.

        Network callers are denied by essay_api. Older backups must first be
        migrated to a new file with essay_ops.restore; this drill accepts only
        compatible backups from this database's private backups directory.
        """
        if actor is not None:
            raise self.Error('복원은 서버를 중지한 뒤 오프라인 운영 절차로만 실행할 수 있습니다.', 403)
        if not isinstance(backup_path, (str, Path)) or not str(backup_path).strip():
            raise self.Error('복원 대상 백업 파일을 지정해 주세요.', 400)
        live_path = Path(self.path).resolve()
        backup_dir = (live_path.parent / 'backups').resolve()
        b_path = Path(backup_path).resolve()
        if not b_path.is_relative_to(backup_dir) or b_path == live_path:
            raise self.Error('현재 저장소의 backups 폴더 안에 있는 백업만 복원할 수 있습니다.', 400)
        if not b_path.is_file():
            raise self.Error('복원 대상 백업 파일이 존재하지 않습니다.', 404)

        def table_shape(db, name):
            quoted = '"' + name.replace('"', '""') + '"'
            return [tuple(r) for r in db.execute(f'PRAGMA table_info({quoted})')]

        def check_integrity(db):
            if [tuple(r) for r in db.execute('PRAGMA integrity_check')] != [('ok',)]:
                raise self.Error('백업 데이터베이스 무결성 검증에 실패했습니다.', 400)
            if db.execute('PRAGMA foreign_key_check').fetchone():
                raise self.Error('백업 데이터베이스의 참조 무결성 검증에 실패했습니다.', 400)

        try:
            with self.read_connection() as live:
                expected = {
                    row['name']: table_shape(live, row['name'])
                    for row in live.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
                }
                expected_keys = {
                    name: [tuple(r) for r in live.execute('PRAGMA foreign_key_list("' + name.replace('"', '""') + '")')]
                    for name in expected
                }

            # Build, validate, and sanitize a candidate before opening the live DB
            # for writing. A read transaction pins the validated source snapshot.
            with tempfile.TemporaryDirectory(prefix='essay-restore-', dir=live_path.parent) as temp_dir:
                candidate_path = Path(temp_dir) / 'candidate.sqlite3'
                with closing(sqlite3.connect(b_path.as_uri() + '?mode=ro', uri=True, timeout=15)) as source:
                    source.execute('BEGIN')
                    for name, columns in expected.items():
                        if table_shape(source, name) != columns:
                            raise self.Error('백업 테이블·스키마가 현재 저장소와 호환되지 않습니다. 새 파일로 복원·이관해 주세요.', 400)
                        keys = [tuple(r) for r in source.execute('PRAGMA foreign_key_list("' + name.replace('"', '""') + '")')]
                        if keys != expected_keys[name]:
                            raise self.Error('백업 테이블의 참조 스키마가 호환되지 않습니다.', 400)
                    version = source.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
                    if not version or version[0] != str(STAGE4_SCHEMA_VERSION):
                        raise self.Error('백업 저장소 버전이 호환되지 않습니다. 새 파일로 복원·이관해 주세요.', 400)
                    check_integrity(source)
                    with closing(sqlite3.connect(str(candidate_path))) as candidate:
                        source.backup(candidate)
                        candidate.execute('PRAGMA journal_mode=DELETE')

                pre_restore_target = backup_dir / (
                    datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') +
                    '-before-restore-' + uuid.uuid4().hex + '.sqlite3'
                )
                with closing(sqlite3.connect(str(candidate_path))) as candidate:
                    candidate.execute('PRAGMA foreign_keys=ON')
                    with candidate:
                        candidate.execute('DELETE FROM essay_sessions')
                        candidate.execute('DELETE FROM lesson_entry_tokens')
                        candidate.execute('UPDATE lesson_sessions SET closed_at=COALESCE(closed_at,?)',
                                          (datetime.now(timezone.utc).isoformat(),))
                        candidate.execute("UPDATE essay_ai_proposals SET state='failed',error='복구 후 진행 중 요청 폐기; 새로 검토해 주세요.' WHERE state IN ('pending','reviewing')")
                        candidate.execute('UPDATE essay_ai_accounts SET enabled=0')
                        self._audit(candidate, None, 'restore_database_from_backup', 'database', self.path, {
                            'backup_path': str(b_path), 'pre_restore_backup': str(pre_restore_target)
                        })
                    check_integrity(candidate)

                    # Preserve the complete current database before any live write.
                    with self.read_connection() as live, closing(sqlite3.connect(str(pre_restore_target))) as before:
                        live.backup(before)
                        before.execute('PRAGMA journal_mode=DELETE')  # backups stay single, self-contained files
                        check_integrity(before)
                    with closing(sqlite3.connect(self.path, timeout=15)) as destination:
                        candidate.backup(destination)
                        destination.execute('PRAGMA journal_mode=WAL')  # the live store keeps WAL
        except (sqlite3.Error, OSError) as exc:
            raise self.Error('백업 검증 또는 복원에 실패했습니다. 오프라인 운영 도구로 확인해 주세요.', 400) from exc

        return {
            'status': 'restored',
            'backup_path': str(b_path),
            'database_path': self.path,
            'pre_restore_backup': str(pre_restore_target),
            'sessions_revoked': True,
            'message': '백업으로부터 애플리케이션 데이터베이스가 성공적으로 복원되었습니다.'
        }
