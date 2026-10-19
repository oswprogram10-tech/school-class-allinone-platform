"""Stage 2 implementation: Dual rubrics, shared packages, proxy input,
writing scaffolds, revision feedback loops, self-reflection, observation notes,
learning analysis, remedial tasks, game logs, reflection tasks, lesson templates,
and AI promises.
"""
import copy
import hashlib
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

try:
    from .essay_questions import QUESTION_TYPES, validate_question_config, QuestionValidationError
except ImportError:
    from essay_questions import QUESTION_TYPES, validate_question_config, QuestionValidationError

STAGE2_SCHEMA_VERSION = 7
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
                    created_by TEXT NOT NULL,
                    is_builtin INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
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
                for t in ['answer_versions', 'curriculum_releases']
                if db.execute(f"SELECT 1 FROM sqlite_master WHERE name='{t}'").fetchone()
            }
            for table, col_name, col_def in [
                ('answer_versions', 'input_mode', 'input_mode TEXT DEFAULT \'student_direct\''),
                ('answer_versions', 'recorder_id', 'recorder_id TEXT'),
                ('answer_versions', 'transcribed_at', 'transcribed_at TEXT'),
                ('curriculum_releases', 'review_status', 'review_status TEXT DEFAULT \'reviewed\''),
                ('curriculum_releases', 'license_status', 'license_status TEXT DEFAULT \'unverified\''),
                ('curriculum_releases', 'errata_status', 'errata_status TEXT DEFAULT \'pending_check\'')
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

        # Extra metadata status fields with defaults
        clean['review_status'] = release.get('review_status', 'reviewed')
        if clean['review_status'] not in {'official_approved', 'reviewed', 'unverified'}:
            clean['review_status'] = 'reviewed'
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

            # 2. Standards progress - ONLY standards owned by this actor
            standards_rows = db.execute(
                '''SELECT s.id, s.code, s.body, s.subject, count(DISTINCT a.id) as assignment_count
                   FROM standards s
                   JOIN curriculum_releases r ON r.id = s.release_id
                   LEFT JOIN problem_learning_specs pls ON pls.document LIKE '%' || s.id || '%'
                   LEFT JOIN assignments a ON a.problem_id=pls.problem_id AND a.class_id=?
                   WHERE r.owner_id=? AND r.archived=0
                   GROUP BY s.id ORDER BY s.code ASC LIMIT 50''',
                (class_id, actor)
            ).fetchall()
            standards_progress = [
                {
                    'id': r['id'],
                    'code': r['code'],
                    'body': r['body'],
                    'subject': r['subject'],
                    'assessed': r['assignment_count'] > 0,
                    'assignment_count': r['assignment_count']
                }
                for r in standards_rows
            ]

            return {
                'today_candidates': candidates,
                'standards_progress': standards_progress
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
                "INSERT INTO assignments(id, class_id, problem_id, status, created_at) VALUES (?,?,?,'published',?)",
                (assignment_id, class_id, prob_id, now_ts)
            )
            self._audit(db, actor, 'game_reflection_assign', 'assignment', assignment_id, {'game_id': game_id})

        return {'status': 'assigned', 'assignment_id': assignment_id, 'problem_id': prob_id}

    # --------------------------------------------------------------------------
    # W32 In-App Lesson Templates & AI Promise
    # --------------------------------------------------------------------------
    def list_lesson_templates(self, actor):
        """Lists builtin and teacher-created 3-session lesson templates."""
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            rows = db.execute(
                '''SELECT id, title, grade_band, subject, overview, is_builtin, created_at, created_by
                   FROM lesson_templates
                   WHERE is_builtin=1 OR created_by=?
                   ORDER BY is_builtin DESC, created_at DESC''',
                (actor,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_lesson_template(self, actor, template_id):
        """Retrieves full lesson template details with sessions and AI promise."""
        with self.read_connection() as db:
            self.role(db, actor, 'teacher')
            row = db.execute('SELECT * FROM lesson_templates WHERE id=?', (template_id,)).fetchone()
            if not row:
                raise self.Error('수업 템플릿을 찾을 수 없습니다.', 404)
            if not row['is_builtin'] and row['created_by'] != actor:
                raise self.Error('접근 권한이 없습니다.', 403)
            result = dict(row)
            result['sessions'] = json.loads(result.pop('sessions_json'))
            result['ai_promise'] = json.loads(result.pop('ai_promise_json'))
            return result

    def clone_lesson_template(self, actor, template_id):
        """Clones an existing lesson template so teacher can customize it."""
        tpl = self.get_lesson_template(actor, template_id)
        new_id = uuid.uuid4().hex
        now_ts = datetime.now(timezone.utc).isoformat()
        with self.connection() as db:
            db.execute(
                '''INSERT INTO lesson_templates(id, title, grade_band, subject, overview,
                                                sessions_json, ai_promise_json, created_by, is_builtin, created_at)
                   VALUES (?,?,?,?,?,?,?,?,0,?)''',
                (
                    new_id,
                    tpl['title'] + ' (복사본)',
                    tpl['grade_band'],
                    tpl['subject'],
                    tpl['overview'],
                    canonical_json(tpl['sessions']),
                    canonical_json(tpl['ai_promise']),
                    actor,
                    now_ts
                )
            )
            self._audit(db, actor, 'lesson_template_clone', 'lesson_template', new_id, {'original_id': template_id})

        return {'status': 'cloned', 'id': new_id}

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
