"""Stage 2 implementation: Dual rubrics, shared packages, proxy input,
writing scaffolds, revision feedback loops, self-reflection, observation notes,
learning analysis, remedial tasks, game logs, reflection tasks, lesson templates,
and AI promises.
"""
import copy
import base64
import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

try:
    from .essay_questions import QUESTION_TYPES, validate_question_config, QuestionValidationError
except ImportError:
    from essay_questions import QUESTION_TYPES, validate_question_config, QuestionValidationError

STAGE2_SCHEMA_VERSION = 7
LESSON_FLOW_MAX_STEPS = 12


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

LEVEL_TEMPLATES = {
    '3_level': [
        {'score': 0, 'label': '미도달', 'description': '현상을 관찰하지 못하거나 오개념을 보임'},
        {'score': 1, 'label': '보통', 'description': '현상을 관찰했으나 까닭 설명이 불완전함'},
        {'score': 2, 'label': '우수', 'description': '관찰 근거를 바탕으로 상태 변화 까닭을 바르게 설명함'}
    ],
    '4_level': [
        {'score': 0, 'label': '미노력', 'description': '답안을 작성하지 않거나 관련 없는 내용 작성'},
        {'score': 1, 'label': '기본 이해', 'description': '물의 양이 줄어든 사실만 기술함'},
        {'score': 2, 'label': '적용/설명', 'description': '증발로 물이 공기 중으로 이동한 까닭을 기술함'},
        {'score': 3, 'label': '심화/종합', 'description': '조건 비교 및 관찰 근거를 종합하여 인과관계를 완성도 높게 설명함'}
    ]
}

BUILTIN_W32_TEMPLATE = {
    'id': 'builtin-w32-science-evaporation',
    'title': '초등 과학 3차시 — 햇볕 아래 둔 물이 줄어드는 까닭을 관찰하고 설명하기 (증발)',
    'grade_band': '교사 확인 필요 (3~4학년군 후보)',
    'subject': '과학',
    'overview': '현상 관찰부터 까닭 설명, 조건 비교 후속 탐구와 배움 성찰로 이어지는 3차시 통합 수업 모델입니다. 점수화 대신 진단 기록과 단계적 비계를 제공합니다.',
    'sessions': [
        {
            'session': 1,
            'title': '1차시: 현상 관찰, 학생의 기존 생각과 질문 기록',
            'goal': '햇볕 아래 둔 물의 변화를 관찰하고, 눈으로 본 사실과 내 생각을 구별하여 질문을 만든다.',
            'diagnostic_only': True,
            'materials': '투명 컵 2개, 물, 유성 매직, 시간별 관찰 기록지 또는 사진 카드',
            'intro_question': '어제 운동장에 고여 있던 물웅덩이는 왜 오늘은 보이지 않을까요?',
            'student_activities': [
                '1. 교실 창가 햇볕이 드는 곳에 물을 담은 컵을 두고 수면 높이를 매직으로 표시한다.',
                '2. 25~30분 뒤 또는 다음날 수면 높이 변화를 관찰하고 눈으로 본 것만 기록한다.',
                '3. 물이 줄어들었다면(또는 그대로라면) 왜 그렇게 되었는지 내 생각을 쓰고 궁금한 점을 적는다.'
            ],
            'scaffold_hints': [
                '눈으로 본 것(사실)과 내 생각(추측)을 나누어 써 보세요.',
                '물이 줄어들지 않았더라도 괜찮아요. 관찰한 그대로를 적는 것이 훌륭한 과학 탐구입니다.'
            ],
            'checklist': ['수면 높이 표시 확인', '변화가 미미할 때 사전 준비 자료 활용 안내', '첫 생각 평가 점수화 금지 확인']
        },
        {
            'session': 2,
            'title': '2차시: 관찰 근거로 설명 문장 만들기, 교사 피드백 뒤 고쳐 쓰기',
            'goal': '관찰한 결과를 근거로 물이 줄어든 까닭을 설명하는 문장을 만들고, 도움말을 받아 고쳐 쓴다.',
            'diagnostic_only': False,
            'materials': '1차시 관찰 기록지, 2차시 활동지, 낱말 카드(증발, 수증기, 공기)',
            'intro_question': '눈에 보이지 않게 된 물은 어디로 갔을까요?',
            'student_activities': [
                '1. 1차시 기록을 다시 읽고 "물이 줄어든 까닭"을 한 문장으로 써 본다.',
                '2. 선생님의 도움말(고칠 점 1~2개, 다음 행동 1개)을 확인한다.',
                '3. "수정 이유"를 생각하며 더 알기 쉬운 설명 문장으로 고쳐 쓴다.'
            ],
            'scaffold_hints': [
                '낱말 비계: 증발, 공기 중, 수증기',
                '문장 시작: "물이 줄어든 까닭은 ~ 때문입니다."',
                '정리 틀: [햇볕/열을 받음] → [물 표면에서 보이지 않는 상태로 변함] → [공기 중으로 이동]'
            ],
            'checklist': ['학생이 쓴 원문 존중', '정답 단어 강요하지 않기', '고쳐 쓴 글에서 발전한 점 격려']
        },
        {
            'session': 3,
            'title': '3차시: 조건을 바꾸어 비교하는 간단한 후속 탐구, 배움 성찰',
            'goal': '햇볕에 둔 컵과 그늘에 둔 컵을 비교하는 조건을 설계하고, 3차시 동안 배운 점을 성찰한다.',
            'diagnostic_only': False,
            'materials': '동일한 컵 2개, 동일한 양의 물, 햇볕 장소, 그늘 장소, 3차시 성찰 활동지',
            'intro_question': '햇볕이 없는 그늘에 둔 물은 전혀 줄어들지 않을까요?',
            'student_activities': [
                '1. 같게 할 조건(물의 양, 컵 모양)과 다르게 할 조건(햇볕/그늘)을 정한다.',
                '2. 비교 결과를 관찰하고 차이가 작거나 없더라도 솔직하게 기록한다.',
                '3. 신호등 이해도(○ 스스로 설명 가능 / △ 조금 헷갈림 / □ 도움 요청)와 배움 한 줄을 적는다.'
            ],
            'scaffold_hints': [
                '그늘에서도 물이 줄어들 수 있어요. 햇볕은 증발을 더 빠르게 도와주는 조건입니다.',
                '이해도 표시는 평가 점수가 아니며 선생님이 다음 수업을 준비하는 데 쓰입니다.'
            ],
            'checklist': ['비교 조건 공정성 확인', '차이가 뚜렷하지 않은 결과도 수용', '성찰 응답 비공개 원칙 확인']
        }
    ],
    'ai_promise': {
        'title': '우리의 AI 사용 약속',
        'rules': [
            '1. AI는 아이디어를 떠올리거나 힌트를 얻는 도구로만 사용해요.',
            '2. AI가 만들어 준 문장을 그대로 베껴 쓰지 않아요.',
            '3. 내 생각과 관찰한 사실을 내 말로 직접 써요.',
            '4. AI의 도움을 받았을 때는 어떤 도움을 받았는지 솔직하게 표시해요.'
        ]
    }
}


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


class EssayStage2Mixin:
    """Stage 2 features: rubrics, packages, proxy input, scaffolds, reflections, observations, templates."""

    def initialize_features(self):
        super().initialize_features()
        with self.connection() as db:
            for sql in [
                '''CREATE TABLE IF NOT EXISTS observations (
                    id TEXT PRIMARY KEY,
                    teacher_id TEXT NOT NULL REFERENCES users(id),
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    standard_id TEXT,
                    note_text TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )''',
                'CREATE INDEX IF NOT EXISTS observations_class_student ON observations(class_id, student_id)',
                '''CREATE TABLE IF NOT EXISTS self_reflections (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    version_id TEXT NOT NULL,
                    understanding TEXT NOT NULL,
                    note TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(assignment_id, student_id, version_id)
                )''',
                'CREATE INDEX IF NOT EXISTS self_reflections_assignment ON self_reflections(assignment_id)',
                '''CREATE TABLE IF NOT EXISTS help_requests (
                    id TEXT PRIMARY KEY,
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    context_type TEXT NOT NULL,
                    context_id TEXT NOT NULL,
                    context_title TEXT NOT NULL DEFAULT '',
                    student_id TEXT NOT NULL REFERENCES users(id),
                    student_name TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'request',
                    requested_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    request_count INTEGER NOT NULL DEFAULT 1,
                    acknowledged_at TEXT,
                    acknowledged_by TEXT,
                    acknowledged_by_id TEXT,
                    resolved_at TEXT,
                    resolved_by TEXT,
                    resolved_by_id TEXT,
                    history TEXT NOT NULL DEFAULT '[]',
                    UNIQUE(context_type, context_id, student_id)
                )''',
                'CREATE INDEX IF NOT EXISTS help_requests_class ON help_requests(class_id, status)',
                'CREATE INDEX IF NOT EXISTS help_requests_student ON help_requests(student_id, status)',
                '''CREATE TABLE IF NOT EXISTS answer_revisions (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    version_id TEXT NOT NULL,
                    revision_points TEXT NOT NULL,
                    next_action TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )''',
                'CREATE INDEX IF NOT EXISTS answer_revisions_assignment ON answer_revisions(assignment_id, student_id)',
                '''CREATE TABLE IF NOT EXISTS game_activity_logs (
                    id TEXT PRIMARY KEY,
                    game_id TEXT NOT NULL,
                    class_id TEXT NOT NULL,
                    student_id TEXT NOT NULL REFERENCES users(id),
                    event_type TEXT NOT NULL,
                    details TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(class_id, game_id, student_id, sequence)
                )''',
                'CREATE INDEX IF NOT EXISTS game_activity_logs_lookup ON game_activity_logs(class_id, game_id)',
                '''CREATE TABLE IF NOT EXISTS lesson_templates (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    grade_band TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    overview TEXT NOT NULL,
                    sessions_json TEXT NOT NULL,
                    ai_promise_json TEXT NOT NULL,
                    flow_json TEXT NOT NULL DEFAULT '{}',
                    created_by TEXT NOT NULL,
                    is_builtin INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT,
                    updated_by TEXT
                )''',
                '''CREATE TABLE IF NOT EXISTS lesson_template_editors (
                    template_id TEXT NOT NULL REFERENCES lesson_templates(id),
                    teacher_id TEXT NOT NULL REFERENCES users(id),
                    granted_by TEXT NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(template_id, teacher_id)
                )''',
                '''CREATE TABLE IF NOT EXISTS lesson_template_revisions (
                    id TEXT PRIMARY KEY,
                    template_id TEXT NOT NULL REFERENCES lesson_templates(id),
                    revision INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    grade_band TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    overview TEXT NOT NULL,
                    sessions_json TEXT NOT NULL,
                    ai_promise_json TEXT NOT NULL,
                    flow_json TEXT NOT NULL,
                    edited_by TEXT NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL,
                    UNIQUE(template_id, revision)
                )''',
                'CREATE INDEX IF NOT EXISTS lesson_template_revisions_lookup ON lesson_template_revisions(template_id, revision)',
                '''CREATE TABLE IF NOT EXISTS lesson_flow_runs (
                    id TEXT PRIMARY KEY,
                    teacher_id TEXT NOT NULL REFERENCES users(id),
                    run_key TEXT NOT NULL,
                    template_id TEXT NOT NULL,
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    status TEXT NOT NULL,
                    draft INTEGER NOT NULL DEFAULT 0,
                    result_json TEXT NOT NULL,
                    context_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(teacher_id, run_key)
                )''',
                '''CREATE TABLE IF NOT EXISTS classroom_ai_promises (
                    class_id TEXT PRIMARY KEY REFERENCES classes(id),
                    rules_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )''',
                '''CREATE TABLE IF NOT EXISTS student_ai_acknowledgments (
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    acknowledged_at TEXT NOT NULL,
                    PRIMARY KEY(class_id, student_id)
                )''',
                '''CREATE TABLE IF NOT EXISTS scaffold_usage_logs (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    scaffold_step TEXT NOT NULL,
                    viewed_at TEXT NOT NULL
                )'''
            ]:
                db.execute(sql)

            # Additive column upgrades for existing tables
            existing_cols = {
                t: {r['name'] for r in db.execute(f'PRAGMA table_info({t})')}
                for t in ['answer_versions', 'curriculum_releases', 'lesson_templates', 'lesson_flow_runs']
                if db.execute(f"SELECT 1 FROM sqlite_master WHERE name='{t}'").fetchone()
            }
            for table, col_name, col_def in [
                ('answer_versions', 'input_mode', 'input_mode TEXT DEFAULT \'student_direct\''),
                ('answer_versions', 'recorder_id', 'recorder_id TEXT'),
                ('answer_versions', 'transcribed_at', 'transcribed_at TEXT'),
                ('curriculum_releases', 'review_status', 'review_status TEXT DEFAULT \'reviewed\''),
                ('curriculum_releases', 'license_status', 'license_status TEXT DEFAULT \'unverified\''),
                ('curriculum_releases', 'errata_status', 'errata_status TEXT DEFAULT \'pending_check\''),
                ('lesson_templates', 'flow_json', 'flow_json TEXT NOT NULL DEFAULT \'{}\''),
                ('lesson_templates', 'revision', 'revision INTEGER NOT NULL DEFAULT 1'),
                ('lesson_templates', 'updated_at', 'updated_at TEXT'),
                ('lesson_templates', 'updated_by', 'updated_by TEXT'),
                ('lesson_flow_runs', 'context_json', "context_json TEXT NOT NULL DEFAULT '{}'")
            ]:
                if table in existing_cols and col_name not in existing_cols[table]:
                    db.execute(f'ALTER TABLE {table} ADD COLUMN {col_def}')

            self._ensure_builtin_lesson_templates(db)
            db.execute('INSERT OR IGNORE INTO foundation_migrations VALUES (?,?)',
                       (STAGE2_SCHEMA_VERSION, datetime.now(timezone.utc).isoformat()))
            db.execute("UPDATE schema_meta SET value=? WHERE key='schema_version'", (str(STAGE2_SCHEMA_VERSION),))

    def _ensure_builtin_lesson_templates(self, db):
        system_user = db.execute("SELECT id FROM users WHERE role='teacher' LIMIT 1").fetchone()
        author_id = system_user['id'] if system_user else 'system-builtin'
        exists = db.execute('SELECT 1 FROM lesson_templates WHERE id=?', (BUILTIN_W32_TEMPLATE['id'],)).fetchone()
        if not exists:
            db.execute(
                '''INSERT INTO lesson_templates(id, title, grade_band, subject, overview,
                                                sessions_json, ai_promise_json, created_by, is_builtin, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)''',
                (
                    BUILTIN_W32_TEMPLATE['id'],
                    BUILTIN_W32_TEMPLATE['title'],
                    BUILTIN_W32_TEMPLATE['grade_band'],
                    BUILTIN_W32_TEMPLATE['subject'],
                    BUILTIN_W32_TEMPLATE['overview'],
                    canonical_json(BUILTIN_W32_TEMPLATE['sessions']),
                    canonical_json(BUILTIN_W32_TEMPLATE['ai_promise']),
                    author_id,
                    1,
                    datetime.now(timezone.utc).isoformat()
                )
            )

    # --------------------------------------------------------------------------
    # W07 Curriculum Status Hardening
    # --------------------------------------------------------------------------
    def curriculum_package(self, package):
        """Extended curriculum validator: accepts review_status, license_status, errata_status."""
        if not isinstance(package, dict) or set(package) != {'format', 'release', 'standards'} or package['format'] != 'think-grow-curriculum/v1':
            raise self.Error('교육과정 파일 형식과 항목을 확인해 주세요.')
        release = package['release']
        base_keys = {'title', 'edition', 'source_title', 'source_url', 'source_file_sha256', 'license_name', 'license_url', 'review_note'}
        allowed_extra = {'review_status', 'license_status', 'errata_status'}
        provided_keys = set(release.keys())
        if not base_keys.issubset(provided_keys) or not provided_keys.issubset(base_keys | allowed_extra):
            raise self.Error('출처·개정 버전·이용 조건·검수 기록을 모두 입력해 주세요.')

        clean = {k: self.feature_text(release.get(k), k, 2000 if k == 'review_note' else 1000) for k in sorted(base_keys)}
        for key in ['source_url', 'license_url']:
            try:
                parsed = urlsplit(clean[key])
                valid = parsed.scheme == 'https' and bool(parsed.hostname) and not parsed.username and not parsed.password and not parsed.fragment
                parsed.port
            except ValueError:
                valid = False
            if not valid:
                raise self.Error('출처와 이용 조건은 비밀정보 없는 HTTPS 주소로 입력해 주세요.')

        if not re.fullmatch('[0-9a-fA-F]{64}', clean['source_file_sha256']):
            raise self.Error('검수한 원본 파일의 SHA-256을 입력해 주세요.')
        clean['source_file_sha256'] = clean['source_file_sha256'].lower()

        # Extra metadata status fields with defaults. The app cannot authenticate
        # an official designation from a client-supplied file, so any official
        # claim is stored as ordinary teacher-reviewed material instead.
        review_status = release.get('review_status', 'reviewed')
        if review_status == 'official_approved':
            review_status = 'reviewed'
        if review_status not in {'reviewed', 'unverified'}:
            review_status = 'reviewed'
        clean['review_status'] = review_status
        clean['license_status'] = release.get('license_status', 'unverified')
        if clean['license_status'] not in {'verified', 'unverified', 'custom'}:
            clean['license_status'] = 'unverified'
        clean['errata_status'] = release.get('errata_status', 'pending_check')
        if clean['errata_status'] not in {'errata_checked', 'pending_check', 'not_applicable'}:
            clean['errata_status'] = 'pending_check'

        standards = package['standards']
        if not isinstance(standards, list) or not 1 <= len(standards) <= 500:
            raise self.Error('교육과정 파일은 1~500개 기준을 포함해야 합니다.')
        normalized = []
        codes = set()
        for item in standards:
            required = {'code', 'body', 'subject', 'grade_band', 'content_area', 'source_location'}
            if not isinstance(item, dict) or set(item) != required:
                raise self.Error('성취기준 항목과 원문 위치를 확인해 주세요.')
            row = {k: self.feature_text(item[k], k, 4000 if k == 'body' else 200) for k in sorted(required)}
            if row['code'] in codes:
                raise self.Error('같은 개정판 안에서 성취기준 코드가 중복되었습니다.')
            codes.add(row['code'])
            normalized.append(row)

        result = {'format': package['format'], 'release': clean, 'standards': sorted(normalized, key=lambda r: r['code'])}
        if len(canonical_json(result).encode('utf-8')) > 180000:
            raise self.Error('교육과정 파일은 180KB 이내로 나누어 주세요.', 413)
        return result

    # --------------------------------------------------------------------------
    # W08 Dual Rubric & Item Inspection Enhancements
    # --------------------------------------------------------------------------
    def rubric_level_templates(self):
        """Returns standard 3-level and 4-level rubric scoring templates."""
        return LEVEL_TEMPLATES

    def validate_rubric_step_scores(self, rubrics):
        """Validates that step score levels do not exceed rubric max_score."""
        for r in rubrics:
            max_score = int(r.get('max_score', 0))
            guide = r.get('level_guide')
            if guide:
                if isinstance(guide, str):
                    try:
                        guide = json.loads(guide)
                    except Exception:
                        guide = {}
                if isinstance(guide, dict):
                    for score_key in guide:
                        try:
                            score_val = int(score_key)
                            if not 0 <= score_val <= max_score:
                                raise self.Error(f'단계 점수 {score_val}점이 평가 요소 최대 점수({max_score}점)를 초과합니다.')
                        except ValueError:
                            pass

    def invalidate_learning_review(self, db, problem_id):
        """When problem text/rubrics are modified, invalidate the inspection mark so teacher must re-inspect."""
        row = db.execute('SELECT document FROM problem_learning_specs WHERE problem_id=?', (problem_id,)).fetchone()
        if row:
            spec = json.loads(row['document'])
            spec['review'] = {k: False for k in spec.get('review', {})}
            db.execute('UPDATE problem_learning_specs SET document=? WHERE problem_id=?',
                       (canonical_json(spec), problem_id))

    # --------------------------------------------------------------------------
    # W09 Shared Package Export / Import
    # --------------------------------------------------------------------------
    def export_problem_package(self, actor, problem_id):
        """Export problem, rubrics, dual rubric spec, scaffolds, and question config for all 7 question types. Strictly excludes student data, answers, and keys."""
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            p = self.problem_data(db, problem_id)
            if p['author_id'] != actor:
                raise self.Error('본인이 작성한 문제만 내보낼 수 있습니다.', 403)

            q_type = p.get('question_type', 'essay') or 'essay'
            if q_type not in QUESTION_TYPES:
                q_type = 'essay'
            raw_cfg = p.get('question_config') or {}
            if isinstance(raw_cfg, str):
                try:
                    raw_cfg = json.loads(raw_cfg)
                except Exception:
                    raw_cfg = {}

            # Exclude student data, teacher memo, model answers
            package_problem = {
                'title': p['title'],
                'subject': p['subject'],
                'unit': p.get('unit', ''),
                'grade_band': p.get('grade_band', p.get('grade', '')),
                'grade': p.get('grade', p.get('grade_band', '')),
                'char_limit': p.get('char_limit'),
                'body': p['body'],
                'hint': p.get('hint', ''),
                'show_hint': bool(p.get('show_hint')),
                'evaluation_mode': p.get('evaluation_mode', 'score'),
                'question_type': q_type,
                'question_config': copy.deepcopy(raw_cfg) if q_type != 'essay' else {},
            }
            package_rubrics = []
            for r in p.get('rubrics', []):
                guide = r.get('level_guide', {})
                if isinstance(guide, str):
                    try:
                        guide = json.loads(guide)
                    except Exception:
                        guide = {}
                package_rubrics.append({
                    'label': r['label'],
                    'max_score': r['max_score'],
                    'description': r.get('description', ''),
                    'level_guide': guide if isinstance(guide, dict) else {},
                    'student_description': r.get('student_description', '')
                })
            learning_spec = p.get('learning')

            package = {
                'format': 'think-grow-package/v1',
                'exported_at': datetime.now(timezone.utc).isoformat(),
                'problem': package_problem,
                'rubrics': package_rubrics,
                'learning_spec': learning_spec
            }
            digest = hashlib.sha256(canonical_json(package).encode('utf-8')).hexdigest()
            package['manifest'] = {'sha256': digest, 'schema_version': STAGE2_SCHEMA_VERSION}
            return package

    def import_package_preview(self, actor, package):
        """Preview and validate shared problem package before importing."""
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')

        if not isinstance(package, dict) or package.get('format') != 'think-grow-package/v1':
            raise self.Error('올바른 생각쑥쑥 문제 공유 패키지(think-grow-package/v1)가 아닙니다.')

        manifest = package.get('manifest')
        if not isinstance(manifest, dict) or not manifest.get('sha256'):
            raise self.Error('패키지 무결성 검증 정보(manifest.sha256)가 누락되었습니다.', 400)

        schema_ver = manifest.get('schema_version')
        if schema_ver is not None:
            if not isinstance(schema_ver, int) or schema_ver < 1 or schema_ver > STAGE2_SCHEMA_VERSION:
                raise self.Error('지원하지 않는 패키지 버전입니다.', 400)

        copy_pkg = copy.deepcopy(package)
        copy_pkg.pop('manifest', None)
        expected_digest = hashlib.sha256(canonical_json(copy_pkg).encode('utf-8')).hexdigest()
        if expected_digest.lower() != str(manifest['sha256']).lower():
            raise self.Error('패키지 내용이 손상되었거나 위·변조되었습니다. 무결성 검증에 실패했습니다.', 400)

        problem = package.get('problem')
        rubrics = package.get('rubrics')
        if not isinstance(problem, dict) or not isinstance(rubrics, list):
            raise self.Error('패키지에 유효한 문제 내용과 루브릭이 포함되어야 합니다.')

        # Sanitize against script injection
        title = self.feature_text(problem.get('title'), '문제 제목', 200)
        subject = self.feature_text(problem.get('subject'), '교과', 100)
        body = self.feature_text(problem.get('body'), '문제 내용', 20000)

        for text_val in [title, subject, body]:
            if '<script' in text_val.lower() or 'javascript:' in text_val.lower():
                raise self.Error('패키지에 허용되지 않는 스크립트 코드가 포함되어 있습니다.')

        # Validate question_type & question_config
        q_type = problem.get('question_type')
        if q_type is None or q_type == '':
            # Legacy package: backwards compatibility
            q_type = 'essay'
            clean_q_config = {}
        else:
            if not isinstance(q_type, str) or q_type not in QUESTION_TYPES:
                raise self.Error(f'지원하지 않는 문항 유형입니다: {q_type}', 400)
            if q_type == 'essay':
                clean_q_config = {}
            else:
                raw_cfg = copy.deepcopy(problem.get('question_config'))
                if not isinstance(raw_cfg, dict):
                    raise self.Error('문항 세부 설정(question_config)이 올바르지 않습니다.', 400)
                try:
                    clean_q_config = validate_question_config(q_type, raw_cfg, body)
                except QuestionValidationError as e:
                    raise self.Error(f'문항 설정 검증 실패: {e}', 400)

        if q_type == 'essay' and not rubrics:
            raise self.Error('패키지에 유효한 문제 내용과 루브릭이 포함되어야 합니다.')

        if clean_q_config:
            q_cfg_str = canonical_json(clean_q_config).lower()
            if '<script' in q_cfg_str or 'javascript:' in q_cfg_str:
                raise self.Error('패키지에 허용되지 않는 스크립트 코드가 포함되어 있습니다.')

        max_score = clean_q_config.get('max_score', sum(int(r.get('max_score', 0)) for r in rubrics)) if q_type != 'essay' else sum(int(r.get('max_score', 0)) for r in rubrics)
        q_type_labels = {
            'essay': '서술형 (기본)',
            'true_false': '진위형 (O/X)',
            'multiple_choice': '선다형 (단일 선택)',
            'matching': '연결형',
            'ordering': '배열형',
            'short_answer': '단답형',
            'fill_in_blank': '괄호형 빈칸',
        }

        preview_hash = hashlib.sha256((actor + canonical_json(package)).encode('utf-8')).hexdigest()
        return {
            'title': title,
            'subject': subject,
            'question_type': q_type,
            'question_type_label': q_type_labels.get(q_type, q_type),
            'max_score': max_score,
            'rubrics_count': len(rubrics),
            'has_learning_spec': bool(package.get('learning_spec')),
            'preview_hash': preview_hash,
            'package': package
        }

    def import_problem_package(self, actor, payload):
        """Imports problem package as a new problem owned by the actor."""
        if not payload.get('reviewed'):
            raise self.Error('공유 패키지 가져오기 전 교사의 내용 검토 확인이 필요합니다.', 400)
        preview = self.import_package_preview(actor, payload.get('package'))
        if payload.get('preview_hash') != preview['preview_hash']:
            raise self.Error('가져오기 미리보기 확인이 필요합니다.', 409)

        pkg = preview['package']
        prob_data = pkg['problem']
        rubrics_data = pkg['rubrics']

        q_type = preview.get('question_type', prob_data.get('question_type', 'essay')) or 'essay'
        if q_type not in QUESTION_TYPES:
            raise self.Error(f'지원하지 않는 문항 유형입니다: {q_type}', 400)

        if q_type != 'essay':
            raw_cfg = copy.deepcopy(prob_data.get('question_config') or {})
            try:
                q_config = validate_question_config(q_type, raw_cfg, prob_data.get('body', ''))
            except QuestionValidationError as err:
                raise self.Error(str(err), 400)
        else:
            q_config = {}

        problem_payload = {
            'problem': {
                'title': prob_data['title'],
                'subject': prob_data['subject'],
                'unit': prob_data.get('unit', ''),
                'grade': prob_data.get('grade', prob_data.get('grade_band', '')),
                'body': prob_data['body'],
                'hint': prob_data.get('hint', ''),
                'show_hint': prob_data.get('show_hint', False),
                'evaluation_mode': prob_data.get('evaluation_mode', 'score'),
                'char_limit': prob_data.get('char_limit'),
                'model_answer': prob_data.get('model_answer', ''),
                'question_type': q_type,
                'question_config': q_config,
            },
            'rubrics': [
                {
                    'label': r.get('label', '문항 배점'),
                    'max_score': r.get('max_score'),
                    'description': r.get('description', ''),
                    'level_guide': json.loads(r['level_guide']) if isinstance(r.get('level_guide'), str) else (r.get('level_guide') or {}),
                    'student_description': r.get('student_description', '')
                }
                for r in rubrics_data
            ]
        }
        learning_spec_raw = pkg.get('learning_spec')
        valid_sids = []
        if learning_spec_raw and isinstance(learning_spec_raw, dict):
            candidate_sids = [s['id'] for s in learning_spec_raw.get('standards', []) if isinstance(s, dict) and 'id' in s] if 'standards' in learning_spec_raw else learning_spec_raw.get('standard_ids', [])
            with self.read_connection() as db:
                for sid in candidate_sids:
                    row = db.execute('SELECT 1 FROM standards s JOIN curriculum_releases r ON r.id=s.release_id WHERE s.id=? AND r.owner_id=? AND r.archived=0', (sid, actor)).fetchone()
                    if row:
                        valid_sids.append(sid)
            clean_rev = {k: False for k in ('alignment', 'language', 'evidence', 'fairness')}
            learning = {
                'standard_ids': valid_sids,
                'review': clean_rev
            }
            if 'scaffold' in learning_spec_raw and isinstance(learning_spec_raw['scaffold'], dict):
                raw_sc = learning_spec_raw['scaffold']
                learning['scaffold'] = {
                    'keywords': [w for w in raw_sc.get('keywords', []) if isinstance(w, str)],
                    'graphic_organizer': raw_sc.get('graphic_organizer', '') if isinstance(raw_sc.get('graphic_organizer'), str) else '',
                    'sentence_starters': [s for s in raw_sc.get('sentence_starters', []) if isinstance(s, str)],
                    'approved': False
                }
        elif any(r.get('student_description') for r in rubrics_data):
            learning = {
                'standard_ids': [],
                'review': {'alignment': False, 'language': False, 'evidence': False, 'fairness': False}
            }
        else:
            learning = None

        if learning:
            problem_payload['learning'] = learning

        created = self.problem(actor, problem_payload)

        with self.connection() as db:
            self._audit(db, actor, 'problem_package_import', 'problem', created['id'], {'title': prob_data['title']})

        return created

    # --------------------------------------------------------------------------
    # W11 Teacher Proxy Input (대리 입력)
    # --------------------------------------------------------------------------
    def submit_proxy_answer(self, actor, payload):
        """Allows teacher to record answers written on paper or spoken orally by students."""
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        student_id = self.feature_text(payload.get('student_id'), '학생 ID', 64)
        body = self.feature_text(payload.get('body', ''), '답안 내용', 50000, False)
        input_mode = payload.get('input_mode', 'proxy_paper')
        if input_mode not in {'proxy_paper', 'proxy_oral'}:
            raise self.Error('대리 입력 방식은 지필(proxy_paper) 또는 구술(proxy_oral)이어야 합니다.')
        submit = payload.get('submit') is not False

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            assignment = self.assignment_access(db, actor, assignment_id, 'grade')
            # Verify student membership
            member = db.execute("SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                                (assignment['class_id'], student_id)).fetchone()
            if not member:
                raise self.Error('해당 학급에 등록된 활성 학생이 아닙니다.', 404)

            # Check char limit
            prob = self.snapshot(db, assignment)
            if prob and prob.get('char_limit') and len(body) > prob['char_limit']:
                raise self.Error(f"답안은 {prob['char_limit']}자 이내로 작성해 주세요.", 400)

            # Check existing answer
            ans = db.execute('SELECT id, current_version FROM answers WHERE assignment_id=? AND student_id=?',
                             (assignment_id, student_id)).fetchone()
            now_ts = datetime.now(timezone.utc).isoformat()
            current_ver = ans['current_version'] if ans else 0

            expected_version = payload.get('expected_version')
            if expected_version is not None and int(expected_version) != current_ver:
                raise self.Error('다른 기기에서 답안이 수정되었습니다. 새로고침 후 다시 시도해 주세요.', 409)

            ver = current_ver + 1
            sub_status = 'submitted' if submit else 'draft'
            sub_at = now_ts if submit else None

            if ans:
                aid = ans['id']
                if submit:
                    db.execute("UPDATE answers SET current_version=?, submission_status=?, grading_status='ungraded', submitted_at=? WHERE id=?",
                               (ver, sub_status, sub_at, aid))
                else:
                    db.execute("UPDATE answers SET current_version=?, submission_status=? WHERE id=?",
                               (ver, sub_status, aid))
            else:
                aid = uuid.uuid4().hex
                db.execute(
                    "INSERT INTO answers(id, assignment_id, student_id, current_version, submission_status, grading_status, submitted_at) VALUES (?,?,?,?,?,'ungraded',?)",
                    (aid, assignment_id, student_id, ver, sub_status, sub_at)
                )

            vid = uuid.uuid4().hex
            db.execute(
                '''INSERT INTO answer_versions(id, answer_id, version, body, saved_at, submitted_at,
                                               input_mode, recorder_id, transcribed_at)
                   VALUES (?,?,?,?,?,?,?,?,?)''',
                (vid, aid, ver, body, now_ts, sub_at, input_mode, actor, now_ts)
            )

            self._audit(db, actor, 'proxy_answer_submit', 'answer', aid, {
                'student_id': student_id, 'version': ver, 'input_mode': input_mode, 'submit': submit
            })

        return {'status': 'submitted' if submit else 'saved', 'answer_id': aid, 'version': ver, 'input_mode': input_mode}

    # --------------------------------------------------------------------------
    # W15 Basic Writing Scaffold & Tracking
    # --------------------------------------------------------------------------
    def record_scaffold_view(self, actor, payload):
        """Logs student scaffold usage without penalizing scores."""
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        step = self.feature_text(payload.get('scaffold_step'), '비계 단계', 50)
        with self.connection() as db:
            self.role(db, actor, 'student')
            self.assigned(db, actor, assignment_id)
            log_id = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute('INSERT INTO scaffold_usage_logs VALUES (?,?,?,?,?)',
                       (log_id, assignment_id, actor, step, now_ts))
        return {'status': 'recorded', 'step': step}

    # --------------------------------------------------------------------------
    # W16 Revision Feedback Loop
    # --------------------------------------------------------------------------
    def save_revision_guidance(self, actor, payload):
        """Teacher provides 1-2 revision points and 1 next action for the student."""
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        student_id = self.feature_text(payload.get('student_id'), '학생 ID', 64)
        points = payload.get('revision_points', [])
        next_action = self.feature_text(payload.get('next_action'), '다음 행동', 500)

        if not isinstance(points, list) or not (1 <= len(points) <= 2):
            raise self.Error('고칠 점은 1~2개를 선택하거나 입력해 주세요.')

        clean_points = [self.feature_text(p, '고칠 점', 200) for p in points]
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            self.assignment_access(db, actor, assignment_id, 'grade')
            # Allow resubmission
            db.execute(
                '''INSERT INTO essay_exceptions(assignment_id, student_id, allow_resubmission)
                   VALUES (?,?,1)
                   ON CONFLICT(assignment_id, student_id) DO UPDATE SET allow_resubmission=1''',
                (assignment_id, student_id)
            )
            # Update answer status to revision_allowed if currently submitted
            db.execute("UPDATE answers SET submission_status='revision_allowed' WHERE assignment_id=? AND student_id=?",
                       (assignment_id, student_id))
            self._audit(db, actor, 'revision_guidance_saved', 'assignment', assignment_id, {
                'student_id': student_id, 'points': clean_points, 'next_action': next_action
            })

        return {'status': 'guidance_saved', 'revision_points': clean_points, 'next_action': next_action}

    def submit_revision(self, actor, payload):
        """Student submits revised answer with reason for revision."""
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        body = self.feature_text(payload.get('body'), '수정 답안', 50000)
        reason = self.feature_text(payload.get('reason'), '수정 이유', 500)
        points_addressed = payload.get('revision_points_addressed', [])

        with self.connection() as db:
            self.role(db, actor, 'student')
            assignment = self.assigned(db, actor, assignment_id)

            # Check assignment open
            if assignment.get('status') != 'published':
                raise self.Error('마감되었거나 비활성 상태인 과제입니다.', 403)

            now = datetime.now(timezone.utc)
            if assignment.get('starts_at') and now < datetime.fromisoformat(assignment['starts_at']):
                raise self.Error('아직 제출 기간이 아닙니다.', 409)

            # Check allow_resubmission in essay_exceptions
            exc = db.execute('SELECT allow_resubmission, due_at FROM essay_exceptions WHERE assignment_id=? AND student_id=?',
                             (assignment_id, actor)).fetchone()
            if not exc or not exc['allow_resubmission']:
                raise self.Error('재제출(고쳐 쓰기) 권한이 허용되지 않았습니다.', 403)

            due = exc['due_at'] if exc and exc['due_at'] else assignment.get('due_at')
            if due and now > datetime.fromisoformat(due) and not assignment.get('allow_late'):
                raise self.Error('마감된 과제입니다. 선생님께 기한 연장을 요청해 주세요.', 409)

            # Check char limit
            prob = self.snapshot(db, assignment)
            if prob and prob.get('char_limit') and len(body) > prob['char_limit']:
                raise self.Error(f"답안은 {prob['char_limit']}자 이내로 작성해 주세요.", 400)

            ans = db.execute('SELECT id, current_version FROM answers WHERE assignment_id=? AND student_id=?',
                             (assignment_id, actor)).fetchone()
            if not ans:
                raise self.Error('이전에 제출한 답안이 없습니다.', 404)

            # expected_version check
            expected_version = payload.get('expected_version')
            if expected_version is not None and int(expected_version) != ans['current_version']:
                raise self.Error('다른 기기에서 답안이 수정되었습니다. 새로고침 후 다시 시도해 주세요.', 409)

            aid = ans['id']
            new_ver = ans['current_version'] + 1
            now_ts = now.isoformat()

            # Reset allow_resubmission to 0 to prevent duplicate replay
            db.execute("UPDATE essay_exceptions SET allow_resubmission=0 WHERE assignment_id=? AND student_id=?",
                       (assignment_id, actor))

            # Update answers: grading_status becomes 'ungraded'
            db.execute("UPDATE answers SET current_version=?, submission_status='resubmission_complete', grading_status='ungraded', submitted_at=? WHERE id=?",
                       (new_ver, now_ts, aid))

            vid = uuid.uuid4().hex
            db.execute('INSERT INTO answer_versions(id, answer_id, version, body, saved_at, submitted_at) VALUES (?,?,?,?,?,?)',
                       (vid, aid, new_ver, body, now_ts, now_ts))

            rev_id = uuid.uuid4().hex
            db.execute(
                '''INSERT INTO answer_revisions(id, assignment_id, student_id, version_id, revision_points, next_action, reason, created_at)
                   VALUES (?,?,?,?,?,?,?,?)''',
                (rev_id, assignment_id, actor, vid, json.dumps(points_addressed, ensure_ascii=False), '', reason, now_ts)
            )

        return {'status': 'resubmitted', 'version': new_ver, 'reason': reason}

    def revision_history(self, actor, assignment_id, student_id):
        """Returns version-by-version history for revision comparison."""
        with self.read_connection() as db:
            user = db.execute('SELECT role FROM users WHERE id=?', (actor,)).fetchone()
            if user['role'] == 'student' and actor != student_id:
                raise self.Error('다른 학생의 답안 이력은 열람할 수 없습니다.', 403)
            if user['role'] == 'teacher':
                self.assignment_access(db, actor, assignment_id, 'read')

            ans = db.execute('SELECT id FROM answers WHERE assignment_id=? AND student_id=?',
                             (assignment_id, student_id)).fetchone()
            if not ans:
                return {'versions': [], 'revisions': []}

            versions = [
                dict(r) for r in db.execute(
                    '''SELECT id, version, body, saved_at, submitted_at, input_mode, recorder_id, transcribed_at
                       FROM answer_versions WHERE answer_id=? ORDER BY version ASC''',
                    (ans['id'],)
                ).fetchall()
            ]
            revisions = [
                dict(r) for r in db.execute(
                    '''SELECT version_id, revision_points, next_action, reason, created_at
                       FROM answer_revisions WHERE assignment_id=? AND student_id=? ORDER BY created_at ASC''',
                    (assignment_id, student_id)
                ).fetchall()
            ]
            return {'versions': versions, 'revisions': revisions}

    # --------------------------------------------------------------------------
    # W18 Student Self-Reflection (배움 성찰)
    # --------------------------------------------------------------------------
    def submit_self_reflection(self, actor, payload):
        """Student submits self-reflection with traffic light shape/text."""
        assignment_id = self.feature_text(payload.get('assignment_id'), '과제 ID', 64)
        understanding = payload.get('understanding')
        if understanding not in {'confident', 'confused', 'need_help'}:
            raise self.Error('이해도는 ○ 스스로 설명 가능(confident), △ 조금 헷갈림(confused), □ 도움 요청(need_help) 중 하나를 선택해 주세요.')

        note = self.feature_text(payload.get('note', ''), '성찰 소감', 500, required=False)
        with self.connection() as db:
            self.role(db, actor, 'student')
            self.assigned(db, actor, assignment_id)
            ans = db.execute('SELECT current_version FROM answers WHERE assignment_id=? AND student_id=?',
                             (assignment_id, actor)).fetchone()
            ver_str = str(ans['current_version']) if ans else '1'
            ref_id = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO self_reflections(id, assignment_id, student_id, version_id, understanding, note, created_at)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(assignment_id, student_id, version_id) DO UPDATE SET understanding=?, note=?, created_at=?''',
                (ref_id, assignment_id, actor, ver_str, understanding, note, now_ts, understanding, note, now_ts)
            )

        return {'status': 'reflection_saved', 'understanding': understanding, 'note': note}

    def class_reflections_summary(self, actor, assignment_id):
        """Teacher view: aggregated reflection counts with total class denominator."""
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            assignment = self.assignment_access(db, actor, assignment_id, 'read')
            class_id = assignment['class_id']
            total_students = db.execute("SELECT count(*) FROM class_members WHERE class_id=? AND status='active'",
                                        (class_id,)).fetchone()[0]

            rows = db.execute(
                '''SELECT r.student_id, r.understanding, r.note, r.created_at, u.display_name as student_name
                   FROM self_reflections r
                   JOIN users u ON u.id=r.student_id
                   JOIN class_members m ON m.student_id=r.student_id AND m.class_id=? AND m.status='active'
                   WHERE r.assignment_id=?
                     AND r.id = (
                         SELECT r2.id FROM self_reflections r2
                         WHERE r2.assignment_id = r.assignment_id AND r2.student_id = r.student_id
                         ORDER BY r2.created_at DESC, r2.rowid DESC LIMIT 1
                     )
                   ORDER BY r.created_at DESC''',
                (class_id, assignment_id)
            ).fetchall()

            counts = {'confident': 0, 'confused': 0, 'need_help': 0}
            items = []
            for r in rows:
                counts[r['understanding']] = counts.get(r['understanding'], 0) + 1
                items.append(dict(r))

            unanswered = max(0, total_students - len(rows))
            return {
                'total_students': total_students,
                'answered_count': len(rows),
                'unanswered_count': unanswered,
                'confident_count': counts['confident'],  # ○
                'confused_count': counts['confused'],    # △
                'need_help_count': counts['need_help'],   # □
                'items': items
            }

    # --------------------------------------------------------------------------
    # A09 Help-request queue (class-time support)
    # --------------------------------------------------------------------------
    HELP_STATUS_LABELS = {'requested': '도움 요청', 'acknowledged': '확인함', 'resolved': '지원 완료'}
    HELP_ACTIVE_STATUSES = {'requested', 'acknowledged'}

    @staticmethod
    def _help_request_id(context_type, context_id, student_id):
        """Opaque, collision-free id; no component may be recovered by splitting."""
        raw = json.dumps(
            [context_type, context_id, student_id],
            ensure_ascii=False,
            separators=(',', ':'),
        ).encode('utf-8')
        return 'hr1_' + base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')

    @staticmethod
    def _help_request_key(request_id):
        """Decode a new-format id back to exact components, or return None.

        Stored legacy-format ids are always read by exact row id, never by
        splitting on a delimiter.
        """
        if not isinstance(request_id, str) or not request_id.startswith('hr1_'):
            return None
        body = request_id[4:]
        try:
            raw = base64.urlsafe_b64decode(body + '=' * (-len(body) % 4))
            values = json.loads(raw.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return None
        if not isinstance(values, list) or len(values) != 3:
            return None
        if not all(isinstance(value, str) and value for value in values):
            return None
        context_type, context_id, student_id = values
        if context_type not in {'assignment', 'inquiry', 'game'}:
            return None
        return context_type, context_id, student_id

    @staticmethod
    def _help_request_identity(doc):
        """Logical request key read from stored fields, never parsed from the id."""
        context_type = doc.get('context_type')
        context_id = doc.get('context_id')
        student_id = doc.get('student_id')
        if context_type not in {'assignment', 'inquiry', 'game'}:
            return None
        if not isinstance(context_id, str) or not context_id:
            return None
        if not isinstance(student_id, str) or not student_id:
            return None
        return context_type, context_id, student_id

    @staticmethod
    def _help_stored_request_id(db, student_id, context_type, context_id, class_id):
        """Exact stored row id for a logical request, whatever its id format."""
        rows = db.execute(
            '''SELECT id FROM help_requests
               WHERE student_id=? AND class_id=? AND context_type=? AND context_id=?
               ORDER BY id''',
            (student_id, class_id, context_type, context_id)
        ).fetchall()
        return rows[0]['id'] if rows else None

    @classmethod
    def _help_status_label(cls, status):
        return cls.HELP_STATUS_LABELS.get(status, '도움 요청')

    def _help_public(self, row, student_name=None, class_name=None):
        doc = dict(row)
        history = []
        try:
            raw_history = json.loads(doc.get('history') or '[]')
        except (TypeError, ValueError):
            raw_history = []
        for entry in raw_history if isinstance(raw_history, list) else []:
            if not isinstance(entry, dict):
                continue
            history.append({
                'status': entry.get('status'),
                'status_label': self._help_status_label(entry.get('status')),
                'at': entry.get('at'),
                'by': entry.get('by'),
                'by_id': entry.get('by_id'),
                'source': entry.get('source'),
            })
        status = doc.get('status')
        return {
            'id': doc.get('id'),
            'class_id': doc.get('class_id'),
            'class_name': class_name,
            'student_id': doc.get('student_id'),
            'student_name': student_name or doc.get('student_name') or '학생',
            'context_type': doc.get('context_type'),
            'context_id': doc.get('context_id'),
            'context_title': doc.get('context_title') or '활동',
            'status': status,
            'status_label': self._help_status_label(status),
            'active': status in self.HELP_ACTIVE_STATUSES,
            'source': doc.get('source') or 'request',
            'requested_at': doc.get('requested_at'),
            'updated_at': doc.get('updated_at'),
            'request_count': int(doc.get('request_count') or 1),
            'acknowledged_at': doc.get('acknowledged_at'),
            'acknowledged_by': doc.get('acknowledged_by'),
            'resolved_at': doc.get('resolved_at'),
            'resolved_by': doc.get('resolved_by'),
            'history': history,
        }

    def _help_student_name(self, db, student_id):
        row = db.execute('SELECT display_name FROM users WHERE id=?', (student_id,)).fetchone()
        return row['display_name'] if row else '학생'

    def _help_latest_reflections(self, db, assignment_id):
        """Latest explicit need_help reflection per student; note text is not read."""
        rows = db.execute(
            '''SELECT r.student_id, r.created_at
               FROM self_reflections r
               WHERE r.assignment_id=? AND r.understanding='need_help'
                 AND r.id = (
                     SELECT r2.id FROM self_reflections r2
                     WHERE r2.assignment_id = r.assignment_id AND r2.student_id = r.student_id
                     ORDER BY r2.created_at DESC, r2.rowid DESC LIMIT 1
                 )''',
            (assignment_id,)
        ).fetchall()
        return {row['student_id']: dict(row) for row in rows}

    def _help_legacy_row(self, db, assignment_id, student_id, class_id):
        """Synthesize a read-only row from an explicit legacy need_help reflection.

        The caller already knows the exact components, so no id parsing is needed.
        """
        assignment = db.execute(
            "SELECT * FROM assignments WHERE id=? AND class_id=? AND status!='draft'",
            (assignment_id, class_id)
        ).fetchone()
        if not assignment:
            return None
        reflection = self._help_latest_reflections(db, assignment_id).get(student_id)
        if not reflection:
            return None
        request_id = self._help_request_id('assignment', assignment_id, student_id)
        title = self.snapshot(db, dict(assignment)).get('title') or '과제'
        requested_at = reflection.get('created_at') or datetime.now(timezone.utc).isoformat()
        history = [{
            'status': 'requested', 'at': requested_at,
            'by': self._help_student_name(db, student_id), 'by_id': student_id,
            'source': 'reflection',
        }]
        return {
            'id': request_id,
            'class_id': class_id,
            'context_type': 'assignment',
            'context_id': assignment_id,
            'context_title': title,
            'student_id': student_id,
            'student_name': self._help_student_name(db, student_id),
            'status': 'requested',
            'source': 'reflection',
            'requested_at': requested_at,
            'updated_at': requested_at,
            'request_count': 1,
            'acknowledged_at': None,
            'acknowledged_by': None,
            'acknowledged_by_id': None,
            'resolved_at': None,
            'resolved_by': None,
            'resolved_by_id': None,
            'history': json.dumps(history, ensure_ascii=False),
        }

    def _help_insert(self, db, doc):
        db.execute(
            '''INSERT INTO help_requests(id, class_id, context_type, context_id, context_title,
                   student_id, student_name, status, source, requested_at, updated_at, request_count,
                   acknowledged_at, acknowledged_by, acknowledged_by_id, resolved_at, resolved_by,
                   resolved_by_id, history)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (doc['id'], doc['class_id'], doc['context_type'], doc['context_id'], doc['context_title'],
             doc['student_id'], doc['student_name'], doc['status'], doc['source'], doc['requested_at'],
             doc['updated_at'], doc['request_count'], doc.get('acknowledged_at'),
             doc.get('acknowledged_by'), doc.get('acknowledged_by_id'), doc.get('resolved_at'),
             doc.get('resolved_by'), doc.get('resolved_by_id'), doc['history'])
        )

    def _help_context(self, db, actor, payload):
        context_type = str(payload.get('context_type') or '').strip()
        if context_type not in {'assignment', 'inquiry', 'game'}:
            raise self.Error('도움 요청 활동 종류를 확인해 주세요.')
        context_id = self.feature_text(payload.get('context_id'), '활동 ID', 128)
        requested_class = payload.get('class_id')
        requested_class = self.feature_text(requested_class, '학급 ID', 64) if requested_class else None

        if context_type == 'assignment':
            assignment = self.assigned(db, actor, context_id)
            class_id = assignment['class_id']
            title = self.snapshot(db, assignment).get('title') or '과제'
        elif context_type == 'inquiry':
            try:
                activity = db.execute('SELECT * FROM inquiry_activities WHERE id=?', (context_id,)).fetchone()
            except sqlite3.OperationalError:
                activity = None
            if not activity or activity['status'] in {'deleted', 'archived'}:
                raise self.Error('탐구 활동을 찾을 수 없습니다.', 404)
            class_id = activity['class_id']
            room = db.execute("SELECT 1 FROM classes WHERE id=? AND status='active'", (class_id,)).fetchone()
            member = db.execute(
                "SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                (class_id, actor)
            ).fetchone()
            if not room or not member:
                raise self.Error('현재 학급의 학생 계정이 아닙니다.', 403)
            title = activity['title'] or '탐구 활동'
        else:
            if not requested_class:
                raise self.Error('게임 도움 요청에는 학급 정보가 필요합니다.')
            class_id = requested_class
            room = db.execute("SELECT 1 FROM classes WHERE id=? AND status='active'", (class_id,)).fetchone()
            member = db.execute(
                "SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                (class_id, actor)
            ).fetchone()
            if not room or not member:
                raise self.Error('현재 학급의 학생 계정이 아닙니다.', 403)
            try:
                from .game_runtime import GAMES
            except ImportError:
                from game_runtime import GAMES
            try:
                from .game_content_local import GAME_MODES
            except ImportError:
                from game_content_local import GAME_MODES
            known = set(GAMES) | set(GAME_MODES) | {'edu-runner-3d', 'eduworld-3d'}
            try:
                content_session = db.execute(
                    'SELECT 1 FROM game_content_sessions WHERE class_id=? AND game_id=?',
                    (class_id, context_id)
                ).fetchone()
            except sqlite3.OperationalError:
                content_session = None
            if context_id not in known and not content_session:
                raise self.Error('이 학급에서 사용하는 게임이 아닙니다.', 404)
            spec = GAMES.get(context_id)
            title = spec.title if spec else context_id

        if requested_class and requested_class != class_id:
            raise self.Error('활동의 학급 정보가 일치하지 않습니다.', 403)
        return {
            'student_id': actor,
            'class_id': class_id,
            'context_type': context_type,
            'context_id': context_id,
            'context_title': title,
        }

    def get_help_requests(self, actor, class_id):
        class_id = self.feature_text(class_id, '학급', 64)
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            room = self.class_access(db, actor, class_id, 'read', roster=True)
            class_name = room.get('name') or '학급'

            student_names = {
                row['student_id']: row['display_name']
                for row in db.execute(
                    '''SELECT m.student_id, u.display_name FROM class_members m
                       JOIN users u ON u.id=m.student_id
                       WHERE m.class_id=? AND m.status='active' ''',
                    (class_id,)
                ).fetchall()
            }
            docs = {}
            identities = set()
            for row in db.execute('SELECT * FROM help_requests WHERE class_id=?', (class_id,)).fetchall():
                doc = dict(row)
                identity = self._help_request_identity(doc)
                if identity:
                    if identity in identities:
                        continue
                    identities.add(identity)
                docs[doc['id']] = doc

            for assignment in db.execute('SELECT id FROM assignments WHERE class_id=?', (class_id,)).fetchall():
                for student_id in self._help_latest_reflections(db, assignment['id']):
                    identity = ('assignment', assignment['id'], student_id)
                    if identity in identities:
                        continue
                    legacy = self._help_legacy_row(db, assignment['id'], student_id, class_id)
                    if legacy:
                        docs[legacy['id']] = legacy
                        identities.add(identity)

            items = [
                self._help_public(doc, class_name=class_name,
                                  student_name=student_names.get(doc.get('student_id')))
                for doc in docs.values()
            ]
            items.sort(key=lambda item: (
                0 if item.get('active') else 1,
                str(item.get('requested_at') or ''),
                str(item.get('id') or ''),
            ))
            counts = {status: 0 for status in self.HELP_STATUS_LABELS}
            for item in items:
                if item.get('status') in counts:
                    counts[item['status']] += 1
            return {
                'class_id': class_id,
                'class_name': class_name,
                'items': items,
                'counts': counts,
                'active_count': counts['requested'] + counts['acknowledged'],
            }

    def my_help_requests(self, actor, class_id=None, context_type=None, context_id=None):
        with self.read_connection() as db:
            self.role(db, actor, 'student')
            allowed = [
                row['class_id'] for row in db.execute(
                    '''SELECT m.class_id FROM class_members m
                       JOIN classes c ON c.id=m.class_id
                       WHERE m.student_id=? AND m.status='active' AND c.status='active' ''',
                    (actor,)
                ).fetchall()
            ]
            if class_id:
                class_id = self.feature_text(class_id, '학급', 64)
                if class_id not in allowed:
                    raise self.Error('현재 학급의 학생 계정이 아닙니다.', 403)
                allowed = [class_id]
            if context_type and context_type not in {'assignment', 'inquiry', 'game'}:
                raise self.Error('도움 요청 활동 종류를 확인해 주세요.')
            if context_id:
                context_id = self.feature_text(context_id, '활동 ID', 128)

            docs = {}
            identities = set()
            if allowed:
                placeholders = ','.join('?' for _ in allowed)
                for row in db.execute(
                    f'SELECT * FROM help_requests WHERE student_id=? AND class_id IN ({placeholders})',
                    (actor, *allowed)
                ).fetchall():
                    doc = dict(row)
                    if context_type and doc.get('context_type') != context_type:
                        continue
                    if context_id and doc.get('context_id') != context_id:
                        continue
                    identity = self._help_request_identity(doc)
                    if identity:
                        if identity in identities:
                            continue
                        identities.add(identity)
                    docs[doc['id']] = doc

            for cid in allowed:
                for assignment in db.execute(
                    "SELECT id FROM assignments WHERE class_id=? AND status!='draft'", (cid,)
                ).fetchall():
                    if context_type and context_type != 'assignment':
                        continue
                    if context_id and context_id != assignment['id']:
                        continue
                    if actor not in self._help_latest_reflections(db, assignment['id']):
                        continue
                    identity = ('assignment', assignment['id'], actor)
                    if identity in identities:
                        continue
                    legacy = self._help_legacy_row(db, assignment['id'], actor, cid)
                    if legacy:
                        docs[legacy['id']] = legacy
                        identities.add(identity)

            items = [self._help_public(doc) for doc in docs.values()]
            # Only the requesting student's own name is exposed on this view.
            for item in items:
                item['student_name'] = self._help_student_name(db, actor)
            items.sort(key=lambda item: (
                0 if item.get('active') else 1,
                str(item.get('requested_at') or ''),
                str(item.get('id') or ''),
            ))
            counts = {status: 0 for status in self.HELP_STATUS_LABELS}
            for item in items:
                if item.get('status') in counts:
                    counts[item['status']] += 1
            return {
                'items': items,
                'counts': counts,
                'active_count': counts['requested'] + counts['acknowledged'],
            }

    def create_help_request(self, actor, payload):
        with self.connection() as db:
            self.role(db, actor, 'student')
            context = self._help_context(db, actor, payload)
            request_id = (
                self._help_stored_request_id(
                    db, actor, context['context_type'], context['context_id'], context['class_id']
                )
                or self._help_request_id(
                    context['context_type'], context['context_id'], context['student_id']
                )
            )
            now_ts = datetime.now(timezone.utc).isoformat()
            student_name = self._help_student_name(db, actor)
            row = db.execute('SELECT * FROM help_requests WHERE id=?', (request_id,)).fetchone()
            if row:
                doc = dict(row)
                if doc['class_id'] != context['class_id']:
                    raise self.Error('도움 요청의 학급 정보가 일치하지 않습니다.', 403)
                if doc['status'] in self.HELP_ACTIVE_STATUSES:
                    return {
                        'created': False,
                        'reopened': False,
                        'message': '이미 접수된 도움 요청이 있습니다. 선생님이 확인하면 알려드릴게요.',
                        'request': self._help_public(doc),
                    }
                if doc['status'] != 'resolved':
                    raise self.Error('도움 요청 상태를 확인할 수 없습니다.', 409)
                try:
                    history = json.loads(doc.get('history') or '[]')
                except (TypeError, ValueError):
                    history = []
                history.append({'status': 'requested', 'at': now_ts, 'by': student_name,
                                'by_id': actor, 'source': 'request'})
                db.execute(
                    '''UPDATE help_requests SET status='requested', source='request', requested_at=?,
                       updated_at=?, request_count=request_count+1, acknowledged_at=NULL,
                       acknowledged_by=NULL, acknowledged_by_id=NULL, resolved_at=NULL,
                       resolved_by=NULL, resolved_by_id=NULL, history=? WHERE id=?''',
                    (now_ts, now_ts, json.dumps(history, ensure_ascii=False), request_id)
                )
                self._audit(db, actor, 'help_request_reopen', 'help_request', request_id, {
                    'class_id': context['class_id'],
                    'context_type': context['context_type'],
                    'context_id': context['context_id'],
                })
                doc = dict(db.execute('SELECT * FROM help_requests WHERE id=?', (request_id,)).fetchone())
                return {
                    'created': False,
                    'reopened': True,
                    'message': '도움 요청을 다시 보냈습니다. 선생님이 확인하면 알려드릴게요.',
                    'request': self._help_public(doc),
                }

            doc = {
                'id': request_id,
                **context,
                'student_name': student_name,
                'status': 'requested',
                'source': 'request',
                'requested_at': now_ts,
                'updated_at': now_ts,
                'request_count': 1,
                'acknowledged_at': None,
                'acknowledged_by': None,
                'acknowledged_by_id': None,
                'resolved_at': None,
                'resolved_by': None,
                'resolved_by_id': None,
                'history': json.dumps([{
                    'status': 'requested', 'at': now_ts, 'by': student_name,
                    'by_id': actor, 'source': 'request',
                }], ensure_ascii=False),
            }
            self._help_insert(db, doc)
            self._audit(db, actor, 'help_request_create', 'help_request', request_id, {
                'class_id': context['class_id'],
                'context_type': context['context_type'],
                'context_id': context['context_id'],
            })
            return {
                'created': True,
                'reopened': False,
                'message': '도움 요청을 보냈습니다. 선생님이 확인하면 알려드릴게요.',
                'request': self._help_public(doc),
            }

    def update_help_request_status(self, actor, payload):
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        request_id = self.feature_text(payload.get('request_id'), '도움 요청 ID', 512)
        target = str(payload.get('status') or '').strip()
        if target not in {'acknowledged', 'resolved'}:
            raise self.Error('도움 요청 상태는 확인 또는 지원 완료만 선택할 수 있습니다.')
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            room = self.class_access(db, actor, class_id, 'read', roster=True)
            teacher_name = self._help_student_name(db, actor)
            row = db.execute(
                'SELECT * FROM help_requests WHERE id=? AND class_id=?', (request_id, class_id)
            ).fetchone()
            if not row:
                identity = self._help_request_key(request_id)
                legacy = None
                if identity:
                    context_type, context_id, student_id = identity
                    stored_id = self._help_stored_request_id(
                        db, student_id, context_type, context_id, class_id
                    )
                    if stored_id:
                        request_id = stored_id
                        row = db.execute(
                            'SELECT * FROM help_requests WHERE id=? AND class_id=?',
                            (request_id, class_id)
                        ).fetchone()
                    elif context_type == 'assignment':
                        legacy = self._help_legacy_row(db, context_id, student_id, class_id)
                if not row and not legacy:
                    raise self.Error('도움 요청을 찾을 수 없습니다.', 404)
                if legacy:
                    request_id = legacy['id']
                    self._help_insert(db, legacy)
                    row = db.execute('SELECT * FROM help_requests WHERE id=?', (request_id,)).fetchone()
            doc = dict(row)
            current = doc['status']
            if current == target:
                return self._help_public(doc, class_name=room.get('name') or '학급')
            expected = 'requested' if target == 'acknowledged' else 'acknowledged'
            if current != expected:
                raise self.Error("도움 요청은 '확인' 후 '지원 완료' 순서로 처리해 주세요.", 409)
            now_ts = datetime.now(timezone.utc).isoformat()
            try:
                history = json.loads(doc.get('history') or '[]')
            except (TypeError, ValueError):
                history = []
            history.append({'status': target, 'at': now_ts, 'by': teacher_name,
                            'by_id': actor, 'source': 'teacher'})
            if target == 'acknowledged':
                db.execute(
                    '''UPDATE help_requests SET status=?, updated_at=?, acknowledged_at=?,
                       acknowledged_by=?, acknowledged_by_id=?, history=? WHERE id=?''',
                    (target, now_ts, now_ts, teacher_name, actor,
                     json.dumps(history, ensure_ascii=False), request_id)
                )
            else:
                db.execute(
                    '''UPDATE help_requests SET status=?, updated_at=?, resolved_at=?,
                       resolved_by=?, resolved_by_id=?, history=? WHERE id=?''',
                    (target, now_ts, now_ts, teacher_name, actor,
                     json.dumps(history, ensure_ascii=False), request_id)
                )
            self._audit(
                db, actor,
                'help_request_acknowledged' if target == 'acknowledged' else 'help_request_resolved',
                'help_request', request_id,
                {
                    'class_id': class_id,
                    'student_id': doc['student_id'],
                    'context_type': doc['context_type'],
                    'context_id': doc['context_id'],
                    'status': target,
                }
            )
            updated = dict(db.execute('SELECT * FROM help_requests WHERE id=?', (request_id,)).fetchone())
            return self._help_public(updated, class_name=room.get('name') or '학급')

    # --------------------------------------------------------------------------
    # W20 Observation Notes (관찰 메모)
    # --------------------------------------------------------------------------
    def create_observation(self, actor, payload):
        """Creates private, factual observation note without bias/personality labels."""
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        student_id = self.feature_text(payload.get('student_id'), '학생 ID', 64)
        note_text = self.feature_text(payload.get('note_text'), '관찰 내용', 2000)
        standard_id = payload.get('standard_id')
        if standard_id:
            standard_id = self.feature_text(standard_id, '성취기준 ID', 64)
        observed_at = payload.get('observed_at') or datetime.now(timezone.utc).isoformat()

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            self.class_access(db, actor, class_id, 'analyze')
            member = db.execute("SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                                (class_id, student_id)).fetchone()
            if not member:
                raise self.Error('해당 학급에 소속된 활성 학생이 아닙니다.', 404)

            obs_id = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO observations(id, teacher_id, class_id, student_id, standard_id, note_text, observed_at, created_at)
                   VALUES (?,?,?,?,?,?,?,?)''',
                (obs_id, actor, class_id, student_id, standard_id, note_text, observed_at, now_ts)
            )
            self._audit(db, actor, 'observation_created', 'observation', obs_id, {'student_id': student_id})

        return {'status': 'created', 'id': obs_id, 'observed_at': observed_at}

    def list_observations(self, actor, class_id, student_id=None):
        """Lists private observation notes for teacher."""
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            self.class_access(db, actor, class_id, 'read')
            query = 'SELECT o.*, u.display_name as student_name FROM observations o JOIN users u ON u.id=o.student_id WHERE o.class_id=?'
            params = [class_id]
            if student_id:
                query += ' AND o.student_id=?'
                params.append(student_id)
            query += ' ORDER BY o.observed_at DESC LIMIT 200'
            return [dict(r) for r in db.execute(query, params).fetchall()]

    # --------------------------------------------------------------------------
    # W21 Behavior-Centered Learning Analysis & W22 Remedial Tasks
    # --------------------------------------------------------------------------
    def learning_analysis(self, actor, class_id):
        """Class analysis dashboard: today's guidance candidates, misconceptions, and standards progress."""
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            self.class_access(db, actor, class_id, 'analyze')

            # 1. Today's guidance candidates: students requesting help or with revision allowed
            candidates = []
            help_requests = db.execute(
                '''SELECT r.student_id, u.display_name as name, r.note, a.id as assignment_id, p.title as problem_title
                   FROM self_reflections r
                   JOIN users u ON u.id=r.student_id
                   JOIN class_members m ON m.student_id=r.student_id AND m.class_id=? AND m.status='active'
                   JOIN assignments a ON a.id=r.assignment_id
                   JOIN problems p ON p.id=a.problem_id
                   WHERE a.class_id=?
                     AND r.id = (
                         SELECT r2.id FROM self_reflections r2
                         WHERE r2.assignment_id = r.assignment_id AND r2.student_id = r.student_id
                         ORDER BY r2.created_at DESC, r2.rowid DESC LIMIT 1
                     )
                     AND r.understanding='need_help'
                   ORDER BY r.created_at DESC LIMIT 20''',
                (class_id, class_id)
            ).fetchall()
            for row in help_requests:
                candidates.append({
                    'student_id': row['student_id'],
                    'student_name': row['name'],
                    'reason': '학생 도움 요청 (□)',
                    'assignment_id': row['assignment_id'],
                    'problem_title': row['problem_title'],
                    'note': row['note']
                })

            revision_students = db.execute(
                '''SELECT an.student_id, u.display_name as name, a.id as assignment_id, p.title as problem_title
                   FROM answers an
                   JOIN users u ON u.id=an.student_id
                   JOIN assignments a ON a.id=an.assignment_id
                   JOIN problems p ON p.id=a.problem_id
                   WHERE a.class_id=? AND an.submission_status IN ('revision_allowed', 'resubmission_complete') LIMIT 20''',
                (class_id,)
            ).fetchall()
            for row in revision_students:
                candidates.append({
                    'student_id': row['student_id'],
                    'student_name': row['name'],
                    'reason': '고쳐 쓰기 진행 중 (▲)',
                    'assignment_id': row['assignment_id'],
                    'problem_title': row['problem_title'],
                    'note': ''
                })

            # 2. Standards evidence - only this teacher's own reviewed standards,
            #    linked through each assignment's saved learning spec snapshot.
            #    Draft/archived assignments are not evidence, and class aggregates
            #    never include answer bodies, student names, or reflection notes.
            own_rows = db.execute(
                '''SELECT s.id, s.code, s.body, s.subject, s.grade_band, s.content_area, r.document AS release_document
                   FROM standards s
                   JOIN curriculum_releases r ON r.id = s.release_id
                   WHERE r.owner_id=? AND r.archived=0''',
                (actor,)
            ).fetchall()
            own = {}
            for row in own_rows:
                try:
                    release_document = json.loads(row['release_document'])
                except (TypeError, ValueError):
                    release_document = {}
                # Unverified material is never counted as achievement evidence.
                if release_document.get('review_status') == 'unverified':
                    continue
                own[row['id']] = {k: row[k] for k in
                                  ('id', 'code', 'body', 'subject', 'grade_band', 'content_area')}
            referenced = set()
            snapshot_meta = {}
            evidence = {}
            student_evidence = []
            student_evidence_seen = set()
            # Roster names are only added when the same analyze request also
            # passes the roster gate; the class aggregate never contains names.
            roster = {}
            for row in db.execute(
                    '''SELECT m.student_id, m.number, u.display_name AS name
                       FROM class_members m JOIN users u ON u.id=m.student_id
                       WHERE m.class_id=? AND m.status='active' ''',
                    (class_id,)).fetchall():
                roster[row['student_id']] = {
                    'name': row['name'] or '학생',
                    'number': str(row['number'] or ''),
                }

            def bucket(standard_id):
                return evidence.setdefault(standard_id, {
                    'assignment_count': 0,
                    'submitted_students': set(),
                    'evaluated_students': set(),
                    'published_students': set(),
                    'latest_submitted_at': None,
                    'latest_evaluated_at': None,
                })

            if own:
                assignment_rows = db.execute(
                    "SELECT a.id, a.problem_id, a.student_id, a.status, p.title "
                    "FROM assignments a LEFT JOIN problems p ON p.id=a.problem_id "
                    "WHERE a.class_id=? AND a.status!='archived'",
                    (class_id,)
                ).fetchall()
                for a_row in assignment_rows:
                    assignment = dict(a_row)
                    spec = db.execute('SELECT document FROM problem_learning_specs WHERE problem_id=?',
                                      (assignment['problem_id'],)).fetchone()
                    if not spec:
                        continue
                    try:
                        document = json.loads(spec['document'])
                    except (ValueError, TypeError):
                        continue
                    raw_standards = document.get('standards') if isinstance(document, dict) else None
                    if not isinstance(raw_standards, list):
                        continue
                    linked_ids = []
                    for standard in raw_standards:
                        if not isinstance(standard, dict):
                            continue
                        standard_id = standard.get('id')
                        if standard_id not in own:
                            continue
                        linked_ids.append(standard_id)
                        referenced.add(standard_id)
                        snapshot_meta.setdefault(standard_id, standard)
                    if not linked_ids or assignment['status'] == 'draft':
                        continue
                    for standard_id in linked_ids:
                        bucket(standard_id)['assignment_count'] += 1

                    params = [class_id, assignment['id']]
                    scope = ''
                    if assignment['student_id']:
                        scope = ' AND an.student_id=?'
                        params.append(assignment['student_id'])
                    answers = db.execute(
                        '''SELECT an.student_id, an.current_version, an.submission_status
                           FROM answers an
                           JOIN class_members m ON m.class_id=? AND m.student_id=an.student_id AND m.status='active'
                           WHERE an.assignment_id=?''' + scope,
                        params
                    ).fetchall()
                    for answer in answers:
                        if answer['submission_status'] not in ('submitted', 'resubmission_complete'):
                            continue
                        current_version = answer['current_version']
                        if not isinstance(current_version, int) or current_version < 1:
                            continue
                        version = db.execute(
                            "SELECT v.id, v.submitted_at FROM answer_versions v JOIN answers a ON a.id=v.answer_id "
                            "WHERE a.assignment_id=? AND a.student_id=? AND v.version=?",
                            (assignment['id'], answer['student_id'], current_version)
                        ).fetchone()
                        if not version or not version['submitted_at']:
                            continue
                        confirmed = db.execute(
                            'SELECT id, created_at FROM grading_results WHERE answer_version_id=? AND confirmed=1 '
                            'ORDER BY rowid DESC',
                            (version['id'],)
                        ).fetchall()
                        latest_confirmed = confirmed[0] if confirmed else None
                        published = False
                        if latest_confirmed:
                            feedback = db.execute('SELECT public FROM feedback WHERE grading_id=?',
                                                  (latest_confirmed['id'],)).fetchone()
                            published = bool(feedback and feedback['public'])
                        for standard_id in linked_ids:
                            item = bucket(standard_id)
                            item['submitted_students'].add(answer['student_id'])
                            submitted_at = version['submitted_at']
                            if submitted_at and (item['latest_submitted_at'] is None
                                                 or submitted_at > item['latest_submitted_at']):
                                item['latest_submitted_at'] = submitted_at
                            if latest_confirmed:
                                item['evaluated_students'].add(answer['student_id'])
                                evaluated_at = latest_confirmed['created_at']
                                if evaluated_at and (item['latest_evaluated_at'] is None
                                                     or evaluated_at > item['latest_evaluated_at']):
                                    item['latest_evaluated_at'] = evaluated_at
                                if published:
                                    item['published_students'].add(answer['student_id'])
                            row_key = (standard_id, answer['student_id'], assignment['id'])
                            if row_key in student_evidence_seen:
                                continue
                            student_evidence_seen.add(row_key)
                            confirmed_at = latest_confirmed['created_at'] if latest_confirmed else None
                            if published:
                                row_status, row_label = 'published', '공개된 평가'
                            elif latest_confirmed:
                                row_status, row_label = 'teacher_confirmed', '교사 확인'
                            else:
                                row_status, row_label = 'submitted', '제출'
                            person = roster.get(answer['student_id']) or {'name': '학생', 'number': ''}
                            student_evidence.append({
                                'standard_id': standard_id,
                                'student_id': answer['student_id'],
                                'student_name': person['name'],
                                'student_number': person['number'],
                                'assignment_id': assignment['id'],
                                'assignment_title': assignment.get('title') or '과제',
                                'answer_version': current_version,
                                'submitted_at': version['submitted_at'],
                                'teacher_confirmed_at': confirmed_at,
                                'published_at': confirmed_at if published else None,
                                'status': row_status,
                                'status_label': row_label,
                            })

            standards_progress = []
            for standard_id in sorted(referenced, key=lambda sid: (own[sid]['code'], sid)):
                meta = snapshot_meta.get(standard_id) or {}
                live = own[standard_id]
                item = evidence.get(standard_id) or {
                    'assignment_count': 0, 'submitted_students': set(),
                    'evaluated_students': set(), 'published_students': set(),
                    'latest_submitted_at': None, 'latest_evaluated_at': None,
                }
                assignment_count = item['assignment_count']
                submitted_count = len(item['submitted_students'])
                evaluated_count = len(item['evaluated_students'])
                published_count = len(item['published_students'])
                if assignment_count <= 0:
                    progress_status, status_label = 'unlinked', '미연결·미평가'
                elif submitted_count <= 0:
                    progress_status, status_label = 'awaiting_response', '과제 배정·응답 대기'
                elif evaluated_count <= 0:
                    progress_status, status_label = 'pending_review', '응답 제출·교사 확인 전'
                else:
                    progress_status, status_label = 'evaluated', '교사 평가 기록 있음'
                standards_progress.append({
                    'id': standard_id,
                    'code': meta.get('code') or live['code'],
                    'body': meta.get('body') or live['body'],
                    'subject': meta.get('subject') or live['subject'],
                    'grade_band': meta.get('grade_band') or live['grade_band'],
                    'content_area': meta.get('content_area') or live['content_area'],
                    'assignment_count': assignment_count,
                    'submitted_count': submitted_count,
                    'evaluated_count': evaluated_count,
                    'published_count': published_count,
                    'latest_submitted_at': item['latest_submitted_at'],
                    'latest_evaluated_at': item['latest_evaluated_at'],
                    'status': progress_status,
                    'status_label': status_label,
                })

            student_evidence.sort(key=lambda row: (
                str(row.get('student_number') or ''), str(row.get('student_name') or ''),
                str(row.get('standard_id') or ''), str(row.get('submitted_at') or ''),
                str(row.get('assignment_id') or '')))
            evidence_cap = 600
            return {
                'today_candidates': candidates,
                'standards_progress': standards_progress[:200],
                'student_evidence': student_evidence[:evidence_cap],
                'student_evidence_truncated': len(student_evidence) > evidence_cap,
                'student_evidence_scope_note': '학생별 근거는 이 학급의 분석·명부 권한을 통과한 교사에게만 표시하며, 제출·교사 확인·공개된 평가를 구분합니다. 이름·번호는 학급 집계 수치에 포함하지 않습니다.',
                'standards_scope_note': '성취기준 집계는 이 학급의 배포된 평가 과제·현재 제출 답안·확정 채점 기록만 세며, 기간·학생 필터와 무관한 학급 전체 누적입니다.',
            }

    def assign_remedial_task(self, actor, payload):
        """Assign practice problem to individual students without stigmatizing labels; prevents duplicates."""
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        problem_id = self.feature_text(payload.get('problem_id'), '문제 ID', 64)
        raw_sids = payload.get('student_ids')

        if not isinstance(raw_sids, list) or not raw_sids:
            raise self.Error('과제를 배정할 학생을 한 명 이상 선택해 주세요.')

        deduped_sids = list(dict.fromkeys([self.feature_text(sid, '학생 ID', 64) for sid in raw_sids]))
        if not deduped_sids:
            raise self.Error('과제를 배정할 학생을 한 명 이상 선택해 주세요.')

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            problem = self.problem_data(db, problem_id)
            self.class_access(db, actor, class_id, 'assign', problem['subject'])
            if problem['author_id'] != actor:
                raise self.Error('작성한 문제만 배포할 수 있습니다.', 403)
            if not problem.get('rubrics'):
                raise self.Error('배포 전 평가 기준을 설정해 주세요.')

            # Defect 2 fix: Reuse standard deployment review check
            self.require_learning_review(db, problem)

            # Validate that ALL students belong to this class as active members
            for sid in deduped_sids:
                member = db.execute(
                    "SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                    (class_id, sid)
                ).fetchone()
                if not member:
                    raise self.Error('학급에 소속된 활성 학생만 선택해 주세요.', 400)

            first_aid = None
            now_ts = datetime.now(timezone.utc).isoformat()

            for sid in deduped_sids:
                existing = db.execute(
                    "SELECT id FROM assignments WHERE class_id=? AND problem_id=? AND student_id=? AND status='published'",
                    (class_id, problem_id, sid)
                ).fetchone()
                if existing:
                    aid = existing['id']
                else:
                    aid = uuid.uuid4().hex
                    db.execute(
                        "INSERT INTO assignments(id, class_id, problem_id, student_id, status, created_at) VALUES (?,?,?,?,'published',?)",
                        (aid, class_id, problem_id, sid, now_ts)
                    )
                    db.execute('INSERT OR REPLACE INTO essay_snapshots VALUES (?,?)',
                               (aid, json.dumps(problem, ensure_ascii=False)))
                if not first_aid:
                    first_aid = aid

            self._audit(db, actor, 'remedial_task_assign', 'assignment', first_aid, {
                'problem_id': problem_id, 'students_count': len(deduped_sids)
            })

        return {'status': 'assigned', 'assignment_id': first_aid, 'student_count': len(deduped_sids)}

    # --------------------------------------------------------------------------
    # W30 Game Activity Logs & W31 Post-Game Reflection
    # --------------------------------------------------------------------------
    def log_game_event(self, actor, payload):
        """Logs server-verified game activity events."""
        game_id = self.feature_text(payload.get('game_id'), '게임 ID', 50)
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        event_type = self.feature_text(payload.get('event_type'), '이벤트 종류', 50)
        details = canonical_json(payload.get('details', {}))
        sequence = int(payload.get('sequence', 0))

        if not re.fullmatch(r'^[a-zA-Z0-9_-]{1,50}$', game_id):
            raise self.Error('올바른 게임 식별자가 아닙니다.')

        with self.connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=?", (actor,)).fetchone()
            if not user:
                raise self.Error('사용자를 찾을 수 없습니다.', 404)

            if user['role'] == 'student':
                if payload.get('student_id') and payload['student_id'] != actor:
                    raise self.Error('본인의 게임 기록만 전송할 수 있습니다.', 403)
                student_id = actor
                membership = db.execute(
                    "SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                    (class_id, actor)
                ).fetchone()
                if not membership:
                    raise self.Error('해당 학급의 참여 학생이 아닙니다.', 403)
            elif user['role'] == 'teacher':
                self.class_access(db, actor, class_id, 'game')
                student_id = self.feature_text(payload.get('student_id', actor), '학생 ID', 64)
            else:
                raise self.Error('게임 기록 권한이 없습니다.', 403)

            log_id = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT OR IGNORE INTO game_activity_logs(id, game_id, class_id, student_id, event_type, details, sequence, created_at)
                   VALUES (?,?,?,?,?,?,?,?)''',
                (log_id, game_id, class_id, student_id, event_type, details, sequence, now_ts)
            )

        return {'status': 'logged', 'sequence': sequence}

    def assign_game_reflection(self, actor, payload):
        """Creates '생각 한 스푼' reflective writing assignment linked to game activity."""
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        game_id = self.feature_text(payload.get('game_id'), '게임 ID', 50)
        title = self.feature_text(payload.get('title', '생각 한 스푼 — 게임에서 배운 점'), '과제 제목', 200)
        prompt = self.feature_text(payload.get('prompt', '게임을 하면서 새롭게 알게 된 사실이나 친구와 협동한 경험을 적어 보세요.'), '성찰 질문', 2000)
        starts_at = payload.get('starts_at') or None
        due_at = payload.get('due_at') or None
        for label, value in (('시작 시간', starts_at), ('마감 시간', due_at)):
            if value is not None and not isinstance(value, str):
                raise self.Error(f'{label}을 확인해 주세요.', 400)
        if starts_at and due_at and starts_at >= due_at:
            raise self.Error('마감은 시작 시간 이후여야 합니다.', 400)
        status = 'draft' if payload.get('draft') is True else 'published'

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            self.class_access(db, actor, class_id, 'assign')

            # Create reflection problem
            prob_id = uuid.uuid4().hex
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO problems(id, author_id, title, subject, unit, body, created_at, updated_at)
                   VALUES (?,?,?,'학습성찰','게임연계',?,?,?)''',
                (prob_id, actor, title, prompt, now_ts, now_ts)
            )
            rub_id = uuid.uuid4().hex
            db.execute(
                '''INSERT INTO rubrics(id, problem_id, label, max_score, description)
                   VALUES (?,?, '배움 성찰 및 생각 표현', 2, '게임 속 교과 개념이나 협동 과정을 솔직하게 성찰함')''',
                (rub_id, prob_id)
            )

            # Assign to class
            assignment_id = uuid.uuid4().hex
            db.execute(
                '''INSERT INTO assignments(id, class_id, problem_id, status, starts_at, due_at, created_at)
                   VALUES (?,?,?,?,?,?,?)''',
                (assignment_id, class_id, prob_id, status, starts_at, due_at, now_ts)
            )
            self._audit(db, actor, 'game_reflection_assign', 'assignment', assignment_id,
                        {'game_id': game_id, 'status': status, 'starts_at': starts_at, 'due_at': due_at})

        return {'status': 'assigned', 'assignment_id': assignment_id, 'problem_id': prob_id,
                'assignment_status': status}

    # --------------------------------------------------------------------------
    # W32 In-App Lesson Templates & AI Promise
    # --------------------------------------------------------------------------
    # --------------------------------------------------------------------------
    # A17 Co-teacher lesson-material workspace (grants, conflict, history)
    # --------------------------------------------------------------------------
    LESSON_TEMPLATE_MAX_EDITORS = 20

    def _lesson_template_access(self, db, actor, template_id, edit=False):
        self.role(db, actor, 'teacher')
        row = db.execute('SELECT * FROM lesson_templates WHERE id=?', (template_id,)).fetchone()
        if not row:
            raise self.Error('수업 템플릿을 찾을 수 없습니다.', 404)
        row = dict(row)
        if row['is_builtin']:
            if edit:
                raise self.Error('기본 템플릿은 복제한 뒤 편집해 주세요.', 403)
            return row, 'builtin'
        if row['created_by'] == actor:
            return row, 'owner'
        grant = db.execute('SELECT 1 FROM lesson_template_editors WHERE template_id=? AND teacher_id=?',
                           (template_id, actor)).fetchone()
        if not grant:
            raise self.Error('이 수업자료에 접근할 권한이 없습니다.', 403)
        if edit:
            return row, 'editor'
        return row, 'editor'

    def _lesson_template_revision_snapshot(self, db, row, edited_by, revision, created_at):
        db.execute(
            '''INSERT OR IGNORE INTO lesson_template_revisions
               (id, template_id, revision, title, grade_band, subject, overview,
                sessions_json, ai_promise_json, flow_json, edited_by, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
            (uuid.uuid4().hex, row['id'], revision, row['title'], row['grade_band'],
             row['subject'], row['overview'], row['sessions_json'], row['ai_promise_json'],
             row['flow_json'], edited_by, created_at))

    def _lesson_template_editors(self, db, template_id):
        rows = db.execute(
            '''SELECT u.id,u.display_name AS name,e.created_at
               FROM lesson_template_editors e JOIN users u ON u.id=e.teacher_id
               WHERE e.template_id=? AND u.status='active'
               ORDER BY u.display_name''', (template_id,)).fetchall()
        return [dict(row) for row in rows]

    def list_lesson_templates(self, actor):
        """Lists builtin, owned, and co-editable lesson templates."""
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            rows = db.execute(
                '''SELECT DISTINCT t.* FROM lesson_templates t
                   LEFT JOIN lesson_template_editors e
                     ON e.template_id=t.id AND e.teacher_id=?
                   WHERE t.is_builtin=1 OR t.created_by=? OR e.teacher_id IS NOT NULL
                   ORDER BY t.is_builtin DESC, t.created_at DESC''',
                (actor, actor)
            ).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                flow = self._parse_lesson_flow(item.pop('flow_json', '{}'))
                item['has_flow'] = bool(flow.get('steps'))
                item['role'] = ('builtin' if item['is_builtin']
                                else 'owner' if item['created_by'] == actor else 'editor')
                if item['role'] == 'editor':
                    owner = db.execute('SELECT display_name FROM users WHERE id=?',
                                       (item['created_by'],)).fetchone()
                    item['owner_name'] = owner['display_name'] if owner else ''
                result.append(item)
            return result

    def get_lesson_template(self, actor, template_id):
        """Retrieves full lesson template details with sessions and AI promise."""
        with self.read_connection() as db:
            row, role = self._lesson_template_access(db, actor, template_id)
            result = dict(row)
            result['sessions'] = json.loads(result.pop('sessions_json'))
            result['ai_promise'] = json.loads(result.pop('ai_promise_json'))
            result['flow'] = self._parse_lesson_flow(result.pop('flow_json', '{}'))
            result['role'] = role
            result['editors'] = self._lesson_template_editors(db, template_id) if role in {'owner', 'editor'} else []
            return result

    def lesson_template_materials(self, actor, template_id):
        """A17: list only the actor's materials plus the owner's granted materials.

        The lesson owner's grant covers materials authored by that owner for this
        template. A third teacher's material is never returned or accepted by the
        flow validator.
        """
        with self.read_connection() as db:
            row, role = self._lesson_template_access(db, actor, template_id)
            owner_id = row['created_by']
            authors = [actor] if owner_id == actor else [actor, owner_id]
            placeholders = ','.join('?' for _ in authors)
            problems = [
                self.problem_data(db, item['id'])
                for item in db.execute(
                    'SELECT id FROM problems WHERE author_id IN (' + placeholders + ") "
                    "AND status!='archived' ORDER BY created_at DESC", authors)
            ]
            for problem in problems:
                problem['owner_material'] = problem.get('author_id') == owner_id
            activities = []
            if db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='inquiry_activities'"
            ).fetchone():
                activities = [dict(item) for item in db.execute(
                    'SELECT id,teacher_id,title,class_id,created_at FROM inquiry_activities '
                    'WHERE teacher_id IN (' + placeholders + ') ORDER BY created_at DESC', authors)]
                for activity in activities:
                    activity['owner_material'] = activity.get('teacher_id') == owner_id
            return {
                'template_id': template_id,
                'role': role,
                'owner_id': owner_id if role == 'editor' else None,
                'problems': problems,
                'activities': activities,
                'notice': ('공동 편집자는 자신의 자료와 이 수업자료 소유자가 만든 자료만 사용할 수 있습니다. '
                           '다른 교사의 자료는 목록에 나오지 않습니다.'),
            }

    def clone_lesson_template(self, actor, template_id):
        """Clones an existing lesson template so teacher can customize it."""
        tpl = self.get_lesson_template(actor, template_id)
        new_id = uuid.uuid4().hex
        now_ts = datetime.now(timezone.utc).isoformat()
        with self.connection() as db:
            db.execute(
                '''INSERT INTO lesson_templates(id, title, grade_band, subject, overview,
                                                sessions_json, ai_promise_json, flow_json,
                                                created_by, is_builtin, created_at, revision,
                                                updated_at, updated_by)
                   VALUES (?,?,?,?,?,?,?,?,?,0,?,1,?,?)''',
                (
                    new_id,
                    tpl['title'] + ' (복사본)',
                    tpl['grade_band'],
                    tpl['subject'],
                    tpl['overview'],
                    canonical_json(tpl['sessions']),
                    canonical_json(tpl['ai_promise']),
                    canonical_json(tpl.get('flow') or {'version': 1, 'steps': []}),
                    actor,
                    now_ts,
                    now_ts,
                    actor
                )
            )
            row = db.execute('SELECT * FROM lesson_templates WHERE id=?', (new_id,)).fetchone()
            self._lesson_template_revision_snapshot(db, dict(row), actor, 1, now_ts)
            self._audit(db, actor, 'lesson_template_clone', 'lesson_template', new_id, {'original_id': template_id})

        return {'status': 'cloned', 'id': new_id}

    def share_lesson_template(self, actor, payload):
        """Owner-only editor grants. The owner is always an editor and is never duplicated."""
        template_id = str(payload.get('id') or '').strip()
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            row = db.execute('SELECT * FROM lesson_templates WHERE id=?', (template_id,)).fetchone()
            if not row:
                raise self.Error('수업 템플릿을 찾을 수 없습니다.', 404)
            if row['created_by'] != actor or row['is_builtin']:
                raise self.Error('내가 만든 수업자료만 공동 편집자를 관리할 수 있습니다.', 403)
            raw = payload.get('teacher_ids')
            if payload.get('teacher_logins') is not None:
                logins = payload.get('teacher_logins')
                if not isinstance(logins, list) or len(logins) > self.LESSON_TEMPLATE_MAX_EDITORS:
                    raise self.Error('공동 편집자는 20명까지 지정할 수 있습니다.', 400)
                resolved = []
                for value in logins:
                    if not isinstance(value, str) or not value.strip():
                        raise self.Error('공동 편집자 로그인 ID를 확인해 주세요.', 400)
                    teacher = db.execute(
                        "SELECT u.id FROM users u JOIN essay_credentials c ON c.user_id=u.id "
                        "WHERE c.login=? AND u.role='teacher' AND u.status='active'",
                        (value.strip(),)).fetchone()
                    if not teacher:
                        raise self.Error('로그인 ID와 일치하는 활성 교사 계정을 찾을 수 없습니다.', 400)
                    if teacher['id'] != actor and teacher['id'] not in resolved:
                        resolved.append(teacher['id'])
                raw = resolved
            if raw is None:
                raw = []
            if not isinstance(raw, list) or len(raw) > self.LESSON_TEMPLATE_MAX_EDITORS:
                raise self.Error('공동 편집자는 20명까지 지정할 수 있습니다.', 400)
            teacher_ids = []
            for value in raw:
                if not isinstance(value, str) or not value.strip():
                    raise self.Error('공동 편집자 선택을 확인해 주세요.', 400)
                value = value.strip()
                if value == actor:
                    continue
                if value in teacher_ids:
                    raise self.Error('같은 교사를 두 번 선택했습니다.', 400)
                teacher = db.execute("SELECT 1 FROM users WHERE id=? AND role='teacher' AND status='active'",
                                     (value,)).fetchone()
                if not teacher:
                    raise self.Error('활성 교사 계정만 공동 편집자로 지정할 수 있습니다.', 400)
                teacher_ids.append(value)
            db.execute('DELETE FROM lesson_template_editors WHERE template_id=?', (template_id,))
            now = stamp()
            for teacher_id in teacher_ids:
                db.execute('INSERT INTO lesson_template_editors(template_id,teacher_id,granted_by,created_at) '
                           'VALUES (?,?,?,?)', (template_id, teacher_id, actor, now))
            self._audit(db, actor, 'lesson_template_share', 'lesson_template', template_id,
                        {'editors': teacher_ids})
            editors = self._lesson_template_editors(db, template_id)
        return {'id': template_id, 'editors': editors,
                'notice': ('공동 편집자는 같은 수업자료를 편집할 수 있지만 공유 권한은 소유 교사만 바꿀 수 있습니다. '
                           '편집 내용은 버전 기록에 남습니다.')}

    def save_lesson_template(self, actor, payload):
        """Owner/editor save with optimistic revision conflict detection."""
        template_id = str(payload.get('id') or '').strip()
        try:
            expected = int(payload.get('expected_revision'))
        except (TypeError, ValueError):
            raise self.Error('수업자료 버전을 확인해 주세요.', 400)
        with self.connection() as db:
            row, role = self._lesson_template_access(db, actor, template_id, edit=True)
            if int(row.get('revision') or 1) != expected:
                raise self.Error('다른 교사가 먼저 저장했습니다. 최신 내용을 다시 불러온 뒤 편집해 주세요.', 409)
            title = str(payload.get('title') or row['title']).strip()
            overview = str(payload.get('overview') if payload.get('overview') is not None else row['overview']).strip()
            if not title or len(title) > 200:
                raise self.Error('수업자료 제목을 200자 이내로 입력해 주세요.', 400)
            if len(overview) > 5000:
                raise self.Error('수업 개요를 5000자 이내로 입력해 주세요.', 400)
            sessions = payload.get('sessions')
            if sessions is None:
                sessions = json.loads(row['sessions_json'])
            if not isinstance(sessions, list) or len(sessions) > 20:
                raise self.Error('차시 계획을 확인해 주세요.', 400)
            ai_promise = payload.get('ai_promise')
            if ai_promise is None:
                ai_promise = json.loads(row['ai_promise_json'])
            if not isinstance(ai_promise, dict):
                raise self.Error('AI 약속 형식을 확인해 주세요.', 400)
            flow = payload.get('flow')
            if flow is None:
                flow = self._parse_lesson_flow(row['flow_json'])
            else:
                flow = self._normalize_lesson_flow(db, actor, flow, owner_id=row['created_by'])
            revision = int(row.get('revision') or 1) + 1
            now = stamp()
            db.execute(
                '''UPDATE lesson_templates SET title=?,overview=?,sessions_json=?,ai_promise_json=?,
                       flow_json=?,revision=?,updated_at=?,updated_by=? WHERE id=?''',
                (title, overview, canonical_json(sessions), canonical_json(ai_promise),
                 canonical_json(flow), revision, now, actor, template_id))
            updated = db.execute('SELECT * FROM lesson_templates WHERE id=?', (template_id,)).fetchone()
            self._lesson_template_revision_snapshot(db, dict(updated), actor, revision, now)
            self._audit(db, actor, 'lesson_template_save', 'lesson_template', template_id,
                        {'revision': revision, 'role': role})
            result = dict(updated)
            result['sessions'] = json.loads(result.pop('sessions_json'))
            result['ai_promise'] = json.loads(result.pop('ai_promise_json'))
            result['flow'] = self._parse_lesson_flow(result.pop('flow_json', '{}'))
            result['role'] = role
            result['editors'] = self._lesson_template_editors(db, template_id)
        return {'status': 'saved', 'template': result}

    def lesson_template_revisions(self, actor, template_id):
        with self.read_connection() as db:
            row, role = self._lesson_template_access(db, actor, template_id)
            rows = db.execute(
                '''SELECT id,template_id,revision,title,overview,edited_by,created_at
                   FROM lesson_template_revisions WHERE template_id=?
                   ORDER BY revision DESC LIMIT 50''', (template_id,)).fetchall()
            names = {}
            result = []
            for item in rows:
                item = dict(item)
                if item['edited_by'] not in names:
                    user = db.execute('SELECT display_name FROM users WHERE id=?', (item['edited_by'],)).fetchone()
                    names[item['edited_by']] = user['display_name'] if user else ''
                item['editor_name'] = names[item['edited_by']]
                item['current'] = item['revision'] == int(row.get('revision') or 1)
                result.append(item)
        return {'template_id': template_id, 'role': role,
                'current_revision': int(row.get('revision') or 1), 'items': result}

    def restore_lesson_template(self, actor, payload):
        template_id = str(payload.get('id') or '').strip()
        revision_id = str(payload.get('revision_id') or '').strip()
        try:
            expected = int(payload.get('expected_revision'))
        except (TypeError, ValueError):
            raise self.Error('수업자료 버전을 확인해 주세요.', 400)
        with self.connection() as db:
            row, role = self._lesson_template_access(db, actor, template_id, edit=True)
            if int(row.get('revision') or 1) != expected:
                raise self.Error('다른 교사가 먼저 저장했습니다. 최신 내용을 다시 불러온 뒤 복원해 주세요.', 409)
            snapshot = db.execute('SELECT * FROM lesson_template_revisions WHERE id=? AND template_id=?',
                                  (revision_id, template_id)).fetchone()
            if not snapshot:
                raise self.Error('복원할 버전을 찾을 수 없습니다.', 404)
            revision = int(row.get('revision') or 1) + 1
            now = stamp()
            db.execute(
                '''UPDATE lesson_templates SET title=?,grade_band=?,subject=?,overview=?,
                       sessions_json=?,ai_promise_json=?,flow_json=?,revision=?,updated_at=?,updated_by=?
                   WHERE id=?''',
                (snapshot['title'], snapshot['grade_band'], snapshot['subject'], snapshot['overview'],
                 snapshot['sessions_json'], snapshot['ai_promise_json'], snapshot['flow_json'],
                 revision, now, actor, template_id))
            updated = db.execute('SELECT * FROM lesson_templates WHERE id=?', (template_id,)).fetchone()
            self._lesson_template_revision_snapshot(db, dict(updated), actor, revision, now)
            self._audit(db, actor, 'lesson_template_restore', 'lesson_template', template_id,
                        {'restored_from': snapshot['revision'], 'revision': revision})
        return {'status': 'restored', 'id': template_id, 'revision': revision,
                'restored_from': snapshot['revision']}

    # --------------------------------------------------------------------------
    # A04 Multi-Activity Lesson Flow (save + re-run in another class)
    # --------------------------------------------------------------------------
    @staticmethod
    def _parse_lesson_flow(raw):
        """Reads a stored flow defensively; malformed legacy JSON is treated as empty."""
        if isinstance(raw, dict):
            value = copy.deepcopy(raw)
        else:
            try:
                value = json.loads(raw or '{}')
            except (TypeError, ValueError):
                value = {}
        if not isinstance(value, dict):
            value = {}
        steps = value.get('steps')
        return {
            'version': 1,
            'steps': steps if isinstance(steps, list) else [],
        }

    def _normalize_lesson_flow(self, db, actor, raw, owner_id=None):
        """Validates only teacher-owned source references; it never mutates them."""
        allowed_authors = {actor, owner_id or actor}
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise self.Error('수업 흐름 형식을 확인해 주세요.', 400)
        raw_steps = raw.get('steps')
        if raw_steps is None:
            raw_steps = []
        if not isinstance(raw_steps, list):
            raise self.Error('수업 흐름 단계 목록을 확인해 주세요.', 400)
        if len(raw_steps) > LESSON_FLOW_MAX_STEPS:
            raise self.Error(f'수업 흐름은 {LESSON_FLOW_MAX_STEPS}단계까지 저장할 수 있습니다.', 400)

        steps = []
        seen = set()
        for index, raw_step in enumerate(raw_steps):
            if not isinstance(raw_step, dict):
                raise self.Error(f'{index + 1}번째 단계 형식을 확인해 주세요.', 400)
            kind = str(raw_step.get('kind') or '').strip()
            if kind not in ('assignment', 'inquiry', 'game'):
                raise self.Error(f'{index + 1}번째 단계 종류를 확인해 주세요.', 400)
            label = str(raw_step.get('label') or '').strip()
            if len(label) > 100:
                raise self.Error('단계 이름은 100자 이내로 입력해 주세요.', 400)

            if kind == 'assignment':
                problem_id = str(raw_step.get('problem_id') or '').strip()
                if not problem_id or len(problem_id) > 128:
                    raise self.Error(f'{index + 1}번째 단계의 문제를 선택해 주세요.', 400)
                problem = db.execute(
                    'SELECT id, author_id, status FROM problems WHERE id=?', (problem_id,)
                ).fetchone()
                if not problem or problem['author_id'] not in allowed_authors or problem['status'] == 'archived':
                    raise self.Error(f'{index + 1}번째 단계의 문제는 이 수업자료의 교사가 만든 문제만 사용할 수 있습니다.', 403)
                step = {'kind': kind, 'problem_id': problem_id}
                signature = (kind, problem_id)
            elif kind == 'inquiry':
                activity_id = str(raw_step.get('activity_id') or '').strip()
                if not activity_id or len(activity_id) > 128:
                    raise self.Error(f'{index + 1}번째 단계의 탐구 활동을 선택해 주세요.', 400)
                if not db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='inquiry_activities'"
                ).fetchone():
                    raise self.Error(f'{index + 1}번째 단계의 탐구 활동을 확인할 수 없습니다.', 400)
                activity = db.execute(
                    'SELECT id, teacher_id FROM inquiry_activities WHERE id=?', (activity_id,)
                ).fetchone()
                if not activity or activity['teacher_id'] not in allowed_authors:
                    raise self.Error(f'{index + 1}번째 단계의 탐구 활동은 이 수업자료의 교사가 만든 활동만 사용할 수 있습니다.', 403)
                step = {'kind': kind, 'activity_id': activity_id}
                signature = (kind, activity_id)
            else:
                game_id = str(raw_step.get('game_id') or '').strip()
                if not game_id or len(game_id) > 128:
                    raise self.Error(f'{index + 1}번째 단계의 게임 ID를 확인해 주세요.', 400)
                reflection_problem_id = str(raw_step.get('reflection_problem_id') or '').strip() or None
                if reflection_problem_id:
                    if len(reflection_problem_id) > 128:
                        raise self.Error(f'{index + 1}번째 단계의 성찰 문제를 확인해 주세요.', 400)
                    problem = db.execute(
                        'SELECT id, author_id, status FROM problems WHERE id=?', (reflection_problem_id,)
                    ).fetchone()
                    if not problem or problem['author_id'] not in allowed_authors or problem['status'] == 'archived':
                        raise self.Error(f'{index + 1}번째 단계의 성찰 문제는 이 수업자료의 교사가 만든 문제만 사용할 수 있습니다.', 403)
                step = {'kind': kind, 'game_id': game_id}
                if reflection_problem_id:
                    step['reflection_problem_id'] = reflection_problem_id
                if raw_step.get('launch_room') is True:
                    step['launch_room'] = True
                signature = (kind, game_id, reflection_problem_id)

            if signature in seen:
                raise self.Error('같은 자료를 두 번 넣은 단계가 있습니다. 한 번만 넣어 주세요.', 400)
            seen.add(signature)
            if label:
                step['label'] = label
            steps.append(step)
        return {'version': 1, 'steps': steps}

    def save_lesson_flow(self, actor, payload):
        """Stores an ordered flow for an owner or granted co-editor without changing sources."""
        template_id = self.feature_text(payload.get('id'), '수업 템플릿 ID', 64)
        with self.connection() as db:
            row, role = self._lesson_template_access(db, actor, template_id, edit=True)
            flow = self._normalize_lesson_flow(db, actor, payload.get('flow'),
                                               owner_id=row['created_by'])
            revision = int(row.get('revision') or 1) + 1
            now = stamp()
            db.execute('UPDATE lesson_templates SET flow_json=?,revision=?,updated_at=?,updated_by=? '
                       'WHERE id=?', (canonical_json(flow), revision, now, actor, template_id))
            updated = db.execute('SELECT * FROM lesson_templates WHERE id=?', (template_id,)).fetchone()
            self._lesson_template_revision_snapshot(db, dict(updated), actor, revision, now)
            self._audit(db, actor, 'lesson_flow_save', 'lesson_template', template_id,
                        {'steps': len(flow['steps']), 'revision': revision, 'role': role})
        return {'status': 'saved', 'id': template_id, 'flow': flow, 'revision': revision}

    def list_lesson_flow_runs(self, actor, template_id=None):
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            sql = 'SELECT * FROM lesson_flow_runs WHERE teacher_id=?'
            params = [actor]
            if template_id:
                sql += ' AND template_id=?'
                params.append(template_id)
            sql += ' ORDER BY created_at DESC LIMIT 20'
            result = []
            for row in db.execute(sql, params).fetchall():
                item = dict(row)
                item['draft'] = bool(item['draft'])
                item['result'] = json.loads(item.pop('result_json') or '{}')
                item['context'] = json.loads(item.pop('context_json', '{}') or '{}')
                interrupted = item['status'] == 'running' and self._lesson_flow_stale(
                    item.get('updated_at'))
                item['interrupted'] = interrupted
                item['can_resume'] = interrupted or item['status'] in {'failed', 'partial'}
                if interrupted:
                    item['status'] = 'interrupted'
                result.append(item)
            return {'runs': result}

    def _lesson_flow_run_response(self, row, replayed):
        result = json.loads(row['result_json'] or '{}')
        updated = row['updated_at'] or ''
        interrupted = row['status'] == 'running' and self._lesson_flow_stale(updated)
        in_progress = row['status'] == 'running' and not interrupted
        return {
            'status': 'interrupted' if interrupted else row['status'],
            'run_id': row['id'],
            'template_id': row['template_id'],
            'class_id': row['class_id'],
            'draft': bool(row['draft']),
            'steps': result.get('steps', []),
            'error': result.get('error'),
            'replayed': replayed,
            'interrupted': interrupted,
            'in_progress': in_progress,
            'can_resume': interrupted or row['status'] in {'failed', 'partial'},
        }

    def _lesson_flow_stale(self, updated_at):
        try:
            updated = datetime.fromisoformat(str(updated_at).replace('Z', '+00:00'))
            if updated.tzinfo is None:
                updated = updated.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return False
        return (datetime.now(timezone.utc) - updated) > timedelta(minutes=10)

    def _lesson_flow_step_key(self, run_id, position):
        return hashlib.sha256(f'{run_id}:{position}'.encode('utf-8')).hexdigest()[:24]

    def _lesson_flow_context(self, steps, draft, starts_at, due_at):
        return {
            'flow': {'version': 1, 'steps': copy.deepcopy(steps)},
            'draft': bool(draft),
            'starts_at': starts_at,
            'due_at': due_at,
        }

    def _lesson_flow_execute(self, actor, run_id, class_id, steps, context, prior=()):
        """Runs only missing/failed steps and persists each step before the next.

        Positions whose stored status is ``created`` are never executed again, so
        a resumed run cannot duplicate a completed assignment, inquiry, or
        reflection task. A launch request that this PC build cannot satisfy is
        reported as blocked and nothing is created for it.
        """
        by_position = {}
        for item in prior if isinstance(prior, (list, tuple)) else []:
            if isinstance(item, dict) and type(item.get('position')) is int:
                by_position[item['position']] = item
        results = []
        draft = bool(context.get('draft'))
        starts_at = context.get('starts_at')
        due_at = context.get('due_at')
        for position, step in enumerate(steps):
            previous = by_position.get(position)
            if previous and previous.get('status') == 'created':
                previous['step_key'] = previous.get('step_key') or self._lesson_flow_step_key(run_id, position)
                results.append(previous)
                continue
            if step.get('launch_room'):
                step_result = {
                    'kind': step.get('kind', ''),
                    'status': 'blocked',
                    'error': ('이 PC 버전에는 승인된 게임 방을 자동으로 여는 실행 계약이 없습니다. '
                              '게임 방은 온라인 교사 화면에서 직접 열어 주세요.'),
                }
            else:
                try:
                    step_result = self._run_lesson_flow_step(
                        actor, class_id, step, draft, starts_at, due_at)
                    step_result['status'] = 'created'
                except Exception as error:  # Report the failure instead of hiding it.
                    step_result = {
                        'kind': step.get('kind', ''),
                        'status': 'failed',
                        'error': str(error) or '단계를 실행하지 못했습니다.',
                    }
            step_result['position'] = position
            step_result['step_key'] = self._lesson_flow_step_key(run_id, position)
            if step.get('label'):
                step_result['label'] = step['label']
            results.append(step_result)
            with self.connection() as db:
                db.execute(
                    'UPDATE lesson_flow_runs SET result_json=?,updated_at=? WHERE id=?',
                    (canonical_json({'steps': results}),
                     datetime.now(timezone.utc).isoformat(), run_id))
        if all(item['status'] == 'created' for item in results):
            status = 'completed'
        elif any(item['status'] == 'created' for item in results):
            status = 'partial'
        else:
            status = 'failed'
        with self.connection() as db:
            db.execute(
                'UPDATE lesson_flow_runs SET status=?, result_json=?, updated_at=? WHERE id=?',
                (status, canonical_json({'steps': results}),
                 datetime.now(timezone.utc).isoformat(), run_id))
        return status, results

    def _local_inquiry_service(self):
        try:
            from .inquiry_service import InquiryService
        except ImportError:
            from inquiry_service import InquiryService
        return InquiryService(self.path)

    def _run_lesson_flow_step(self, actor, class_id, step, draft, starts_at, due_at):
        kind = step['kind']
        if kind == 'assignment':
            created = self.assignment(actor, {
                'problem_id': step['problem_id'],
                'class_id': class_id,
                'starts_at': starts_at,
                'due_at': due_at,
                'draft': draft,
            })
            return {'kind': kind, 'assignment_id': created['id'], 'problem_id': step['problem_id']}
        if kind == 'inquiry':
            cloned = self._local_inquiry_service().clone_activity(
                actor, step['activity_id'], target_class_id=class_id)
            return {
                'kind': kind,
                'activity_id': cloned['id'],
                'source_activity_id': step['activity_id'],
                'entry_code': cloned.get('entry_code'),
                'class_id': cloned.get('class_id', class_id),
            }
        if step.get('reflection_problem_id'):
            created = self.assignment(actor, {
                'problem_id': step['reflection_problem_id'],
                'class_id': class_id,
                'starts_at': starts_at,
                'due_at': due_at,
                'draft': draft,
            })
            return {
                'kind': kind,
                'game_id': step['game_id'],
                'assignment_id': created['id'],
                'problem_id': step['reflection_problem_id'],
            }
        created = self.assign_game_reflection(actor, {
            'class_id': class_id,
            'game_id': step['game_id'],
            'starts_at': starts_at,
            'due_at': due_at,
            'draft': draft,
        })
        return {
            'kind': kind,
            'game_id': step['game_id'],
            'assignment_id': created['assignment_id'],
            'problem_id': created['problem_id'],
        }

    def _lesson_flow_fail(self, run_id, message):
        now = datetime.now(timezone.utc).isoformat()
        with self.connection() as db:
            row = db.execute('SELECT result_json FROM lesson_flow_runs WHERE id=?', (run_id,)).fetchone()
            result = json.loads(row['result_json'] or '{}') if row else {}
            result['error'] = message
            db.execute(
                "UPDATE lesson_flow_runs SET status='failed', result_json=?, updated_at=? WHERE id=?",
                (canonical_json(result), now, run_id))

    def run_lesson_flow(self, actor, payload):
        """Runs a saved flow in a target class. A repeated run key is never replayed."""
        template_id = self.feature_text(payload.get('id'), '수업 템플릿 ID', 64)
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        run_key = str(payload.get('run_key') or '').strip()
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', run_key):
            raise self.Error('재실행 키를 확인해 주세요.', 400)
        starts_at = payload.get('starts_at') or None
        due_at = payload.get('due_at') or None
        for label, value in (('시작 시간', starts_at), ('마감 시간', due_at)):
            if value is not None and not isinstance(value, str):
                raise self.Error(f'{label}을 확인해 주세요.', 400)
        if starts_at and due_at and starts_at >= due_at:
            raise self.Error('마감은 시작 시간 이후여야 합니다.', 400)
        draft = payload.get('draft') is True

        template = self.get_lesson_template(actor, template_id)
        steps = (template.get('flow') or {}).get('steps') or []
        if not steps:
            raise self.Error('저장된 수업 흐름이 없습니다. 먼저 흐름을 저장해 주세요.', 400)
        # Snapshot the flow so a later edit cannot change an in-flight/interrupted run.
        context = self._lesson_flow_context(steps, draft, starts_at, due_at)

        with self.connection() as db:
            self.role(db, actor, 'teacher')
            self.class_access(db, actor, class_id, 'assign')
            existing = db.execute(
                'SELECT * FROM lesson_flow_runs WHERE teacher_id=? AND run_key=?',
                (actor, run_key)
            ).fetchone()
            if existing:
                return self._lesson_flow_run_response(existing, True)
            run_id = uuid.uuid4().hex
            now = datetime.now(timezone.utc).isoformat()
            try:
                db.execute(
                    '''INSERT INTO lesson_flow_runs
                       (id, teacher_id, run_key, template_id, class_id, status, draft,
                        result_json, context_json, created_at, updated_at)
                       VALUES (?,?,?,?,?,'running',?,'{}',?,?,?)''',
                    (run_id, actor, run_key, template_id, class_id, int(draft),
                     canonical_json(context), now, now)
                )
            except sqlite3.IntegrityError:
                existing = db.execute(
                    'SELECT * FROM lesson_flow_runs WHERE teacher_id=? AND run_key=?',
                    (actor, run_key)
                ).fetchone()
                if existing:
                    return self._lesson_flow_run_response(existing, True)
                raise

        try:
            status, results = self._lesson_flow_execute(
                actor, run_id, class_id, context['flow']['steps'], context)
        except Exception as error:
            self._lesson_flow_fail(run_id, str(error) or '수업 흐름을 실행하지 못했습니다.')
            raise
        with self.connection() as db:
            self._audit(db, actor, 'lesson_flow_run', 'lesson_template', template_id,
                        {'run_id': run_id, 'class_id': class_id, 'status': status,
                         'steps': len(results)})
            row = db.execute('SELECT * FROM lesson_flow_runs WHERE id=?', (run_id,)).fetchone()
        return self._lesson_flow_run_response(row, False)

    def resume_lesson_flow(self, actor, payload):
        """Retries only failed/interrupted steps of one run; never duplicates ones already created.

        The atomic status claim means two concurrent resume requests cannot both
        execute. A non-stale ``running`` run is reported as in progress instead of
        being taken over.
        """
        run_id = self.feature_text(payload.get('run_id'), '실행 ID', 64)
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            row = db.execute(
                'SELECT * FROM lesson_flow_runs WHERE id=? AND teacher_id=?',
                (run_id, actor)).fetchone()
            if not row:
                raise self.Error('실행 기록을 찾을 수 없습니다.', 404)
            self.class_access(db, actor, row['class_id'], 'assign')
            status = row['status']
            stale = self._lesson_flow_stale(row['updated_at'])
            if status == 'completed':
                return self._lesson_flow_run_response(row, False)
            if status == 'running' and not stale:
                return self._lesson_flow_run_response(row, False)
            now = datetime.now(timezone.utc).isoformat()
            claimed = db.execute(
                '''UPDATE lesson_flow_runs SET status='running', updated_at=?
                   WHERE id=? AND teacher_id=? AND status=? AND updated_at=?''',
                (now, run_id, actor, status, row['updated_at']))
            if claimed.rowcount != 1:
                current = db.execute('SELECT * FROM lesson_flow_runs WHERE id=?', (run_id,)).fetchone()
                raise self.Error('다른 실행 요청이 이미 이 기록을 처리하고 있습니다. 잠시 후 새로고침해 주세요.', 409)
            context = json.loads(row['context_json'] or '{}')
            prior = (json.loads(row['result_json'] or '{}') or {}).get('steps') or []

        steps = (context.get('flow') or {}).get('steps') or []
        if not steps:
            message = ('이 실행은 이전 버전에서 시작되어 단계 원본이 저장되지 않았습니다. '
                       '중복 배정을 피하기 위해 자동으로 이어서 실행하지 않습니다. '
                       '새 재실행 키로 처음부터 다시 실행해 주세요.')
            self._lesson_flow_fail(run_id, message)
            with self.connection() as db:
                row = db.execute('SELECT * FROM lesson_flow_runs WHERE id=?', (run_id,)).fetchone()
            response = self._lesson_flow_run_response(row, False)
            response['error'] = message
            return response

        try:
            status, results = self._lesson_flow_execute(
                actor, run_id, row['class_id'], steps, context, prior)
        except Exception as error:
            self._lesson_flow_fail(run_id, str(error) or '수업 흐름을 이어서 실행하지 못했습니다.')
            raise
        with self.connection() as db:
            self._audit(db, actor, 'lesson_flow_resume', 'lesson_template', row['template_id'],
                        {'run_id': run_id, 'class_id': row['class_id'], 'status': status,
                         'steps': len(results)})
            current = db.execute('SELECT * FROM lesson_flow_runs WHERE id=?', (run_id,)).fetchone()
        return self._lesson_flow_run_response(current, False)

    def get_ai_promise(self, actor, class_id):
        """Gets AI promise rules for a classroom."""
        with self.read_connection() as db:
            row = db.execute('SELECT rules_json, updated_at FROM classroom_ai_promises WHERE class_id=?',
                             (class_id,)).fetchone()
            if row:
                rules = json.loads(row['rules_json'])
                updated_at = row['updated_at']
            else:
                rules = BUILTIN_W32_TEMPLATE['ai_promise']['rules']
                updated_at = None

            acknowledged = False
            user = db.execute('SELECT role FROM users WHERE id=?', (actor,)).fetchone()
            if user and user['role'] == 'student':
                ack = db.execute('SELECT 1 FROM student_ai_acknowledgments WHERE class_id=? AND student_id=?',
                                 (class_id, actor)).fetchone()
                acknowledged = bool(ack)

            return {'class_id': class_id, 'rules': rules, 'updated_at': updated_at, 'acknowledged': acknowledged}

    def save_ai_promise(self, actor, payload):
        """Teacher configures classroom AI promise rules."""
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        rules = payload.get('rules')
        if not isinstance(rules, list) or not rules:
            raise self.Error('AI 사용 약속 규칙을 하나 이상 작성해 주세요.')

        clean_rules = [self.feature_text(r, '약속 규칙', 300) for r in rules]
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            self.class_access(db, actor, class_id, 'assign')
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT INTO classroom_ai_promises(class_id, rules_json, updated_at)
                   VALUES (?,?,?)
                   ON CONFLICT(class_id) DO UPDATE SET rules_json=?, updated_at=?''',
                (class_id, canonical_json(clean_rules), now_ts, canonical_json(clean_rules), now_ts)
            )
            self._audit(db, actor, 'ai_promise_saved', 'class', class_id, {'count': len(clean_rules)})

        return {'status': 'saved', 'class_id': class_id, 'rules': clean_rules}

    def acknowledge_ai_promise(self, actor, payload):
        """Student acknowledges the classroom AI promise."""
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        with self.connection() as db:
            self.role(db, actor, 'student')
            now_ts = datetime.now(timezone.utc).isoformat()
            db.execute(
                '''INSERT OR REPLACE INTO student_ai_acknowledgments(class_id, student_id, acknowledged_at)
                   VALUES (?,?,?)''',
                (class_id, actor, now_ts)
            )

        return {'status': 'acknowledged', 'class_id': class_id}
