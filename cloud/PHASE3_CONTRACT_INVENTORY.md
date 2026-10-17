# PHASE3 계약 인벤토리 — 서술형 평가 API·데이터 계약과 Firebase 전환 범위

> 기존 앱 계약과 Firebase 현재 구현을 비교한 인벤토리. 교육과정 3C 구현·검증 보완을 반영했다. 기존 업무 DB·백업은 변경하지 않음.
> 조사 일시(UTC): 2026-10-16. 저장소: `C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01` (git `main`, 작업트리 1개).
> 기존 변경 사항(`git status`상 수정 파일 다수)은 되돌리거나 정리하지 않음.
> 최초 조사는 업무 DB·백업·비밀 설정 내용을 열지 않고 수행했다. 후속 교육과정 구현·로컬 demo 검증 상태를 반영했으며 실행 결과는 `cloud/VALIDATION.md`에 기록한다. 실제 Firebase 연결·로그인·배포나 기존 데이터 이관 완료를 뜻하지 않는다.
> 실제 학생 이름·답안·접속 코드·API 키·인증서·비밀값은 포함하지 않음. 근거는 파일 경로와 함수/메서드명으로만 제시.

## 1. 데이터 위치 (경로만, 내용 미열람)

| 구분 | 위치 | 근거 (코드) |
|---|---|---|
| 기존 앱 기본 평가 DB | `서버/data/essay_assessment.sqlite3` | `서버/essay_api.py:26` `EssayService(os.environ.get('ESSAY_DB_PATH', ... 'data', 'essay_assessment.sqlite3'))` |
| 외부 DB 경로 지정 가능 | 환경변수 `ESSAY_DB_PATH` 설정 시 외부 경로 사용 가능. 값·외부 파일은 확인하지 않음 | `서버/essay_api.py:26` |
| 기존 DB 일일 백업 | `서버/data/backups/` (날짜별 `.sqlite3`, 당일 1회, `source.backup()` 방식) | `서버/essay_service.py:145-160` `daily_backup()` |
| 스키마 업그레이드 직전 스냅샷 | DB 부모 경로의 `backups/`에 `-before-schema<버전>-*.sqlite3` 저장 | `서버/essay_service.py:137-143` `upgrade_backup()` |
| 수업 종료 백업 | DB 부모 경로의 `backups/`에 `lesson-<id>-*.sqlite3`, 무결성 검사 후 `saved`/`failed` 기록 | `서버/essay_foundation.py:303-317` `lesson_close()` |
| Firebase 전환 기준선 백업 | `backups/firebase-baseline-20261016T072254869480Z/` — 학생 자료 포함 가능. 본 조사에서 폴더를 열거나 목록화하지 않음 | 작업 지시 지정 경로 (내용 미확인) |

SQLite 스키마 근거는 DB 파일이 아니라 코드에서만 확인 (`서버/essay_store.py`, 각 mixin의 `initialize_features`).

### 1.1 SQLite 핵심 테이블 (12개, `서버/essay_store.py:59-183` `_initialize`에 정의)

`users`, `classes`, `class_members`, `problems`, `rubrics`, `assignments`, `answers`, `answer_versions`, `grading_results`, `grading_scores`, `feedback`, `audit_logs` + `schema_meta`.

### 1.2 SQLite 부가 운영 테이블 (코드에 정의된 것만, DB 내용 미확인)

- `서버/essay_service.py:86-123` (`_EssayCore.__init__`): `essay_credentials`, `essay_sessions`, `essay_snapshots`, `essay_exceptions`, `essay_auth_attempts`, `essay_receipts`, `essay_problem_drafts`, `essay_bundles`, `essay_bundle_items`, `essay_recovery`. additive 컬럼: `class_members.number`, `problems.evaluation_mode/show_hint/teacher_memo/char_limit`, `grading_results.level` (`서버/essay_service.py:125-134`).
- `서버/essay_foundation.py:36-60`: `class_teacher_grants`, `student_processing_permissions`, `lesson_sessions`, `lesson_entry_tokens`, `lesson_auth_sessions`, `foundation_migrations`, `student_offline_keys`.
- `서버/essay_setup.py:27-40`: `essay_teacher_setup`, `essay_login_measurements`, `essay_ai_accounts`.
- `서버/essay_curriculum.py:23-35`: `curriculum_releases`, `standards`, `problem_learning_specs`.
- `서버/essay_stage2.py:116-190`: `observations`, `self_reflections`, `answer_revisions`, `game_activity_logs`, `lesson_templates`, `classroom_ai_promises`, `student_ai_acknowledgments`, `scaffold_usage_logs` (+ `answer_versions.input_mode/recorder_id/transcribed_at`, `curriculum_releases.review_status/license_status/errata_status`).
- `서버/essay_features.py:28-66`: `essay_library`, `essay_attachments`, `essay_retake_options`, `essay_common_receipts`, `essay_policies`, `essay_privacy_requests`, `essay_ai_proposals`.
- `서버/essay_stage3.py:149-243`: `answer_media`, `answer_version_media`, `answer_transcripts`, `student_support_profiles`, `teacher_voice_feedbacks`, `peer_review_pairs`, `peer_reviews`.
- `서버/essay_stage4.py:64-188`: `local_evidence_records`, `ai_virtual_deliberations`, `ai_request_metrics`, `ai_provider_configs`, `student_portfolios`, `school_record_drafts`, `education_office_csv_configs`, `retention_policies`, `retention_deletion_logs` (+ `observations.is_public`).

### 1.3 Firebase 컬렉션 (코드에 확인되는 15개)

`cloud/IDENTITY_SCHEMA.md:7-21` + 구현 코드 대조:

| 컬렉션 | 근거 코드 |
|---|---|
| `teachers`, `teacherEmails`, `teacherRecovery`, `uidMappings` | `cloud/identity.py:272-318` `_teacher_register`, `:372-435` `recover_teacher`, `:157-174` `_teacher_profile` |
| `students`, `studentLogins` | `cloud/identity.py:333-360` `_student_login`, `cloud/classroom_data.py:171-198` `save_student` |
| `classes`, `classTeacherGrants`, `classMemberships` | `cloud/identity.py:216-251` `authorize_teacher_class/authorize_student_class`, `cloud/classroom_data.py:52-135` |
| `problems`, `auditLogs` | `cloud/assessment_data.py:36-151`, `cloud/classroom_data.py:63-69` |
| `lessons`, `lessonEntryTokens` | `cloud/identity.py:442-483` `lesson_login` |
| `curriculumReleases`, `curriculumStandards` | `cloud/curriculum_data.py`: `CurriculumDataService.curriculum_import/curriculum_archive/curriculum_search`. 문제 학습 기준은 별도 컬렉션 대신 `problems.learning`에 버전별로 보존 |

`cloud/config.py:60-61`은 Cloud 모드에서 로컬 SQLite 경로(`ESSAY_DB_PATH`)를 거부함. Firestore 클라이언트 규칙은 deny-all이며 API가 Admin SDK로 매 요청 역할·활성 상태를 도출 (`cloud/IDENTITY_SCHEMA.md:5`).

## 2. 기존 HTTP 경로 ↔ 서비스 메서드 계약표

베이스 경로: `GET/POST /api/essay/<action>` (`서버/essay_api.py:45-49` `dispatch`). 아래 표는 관련 경로를 기능별로 묶은 계약 요약이며, 라우터 action 이름 전체는 §2.1에 따로 열거한다. `restore-backup`은 메서드와 무관하게 403 거부 (`서버/essay_api.py:51-52`). POST는 SameSite/Origin 검사 + 크기 제한 (`서버/essay_api.py:56-72`). 인증은 `essay_session` 쿠키 → `EssayService.authenticate` (`서버/essay_api.py:93-95`, `서버/essay_service.py:230-235`).

| HTTP | 호출 함수 | 역할/권한 | 주요 입력 → 출력 | SQLite 테이블 | 근거 테스트 |
|---|---|---|---|---|---|
| POST `/api/essay/register` | `EssayService.register_teacher` (`서버/essay_service.py:179`) | 무인증, `local_teacher`만 (`서버/essay_api.py:73-77`) | login/name/password(12자↑) → id/name/recovery_code | `users`, `essay_credentials`, `essay_recovery` | `tests/test_essay_workflow.py:176` |
| POST `/api/essay/login` | `EssayService.login` (`서버/essay_service.py:195`) | 무인증, PBKDF2+시도 제한 | login/password → 세션쿠키+user | `essay_credentials`, `essay_sessions`, `essay_auth_attempts` | `tests/test_essay_workflow.py:163,176` |
| POST `/api/essay/lesson-login` | `EssayService.lesson_login` (`서버/essay_foundation.py:244`) | 무인증, HTTPS/`local_teacher` (`서버/essay_api.py:79-82`) | token → 1회성 세션 | `lesson_entry_tokens`, `lesson_sessions`, `essay_sessions`, `lesson_auth_sessions` | `tests/test_essay_foundation.py:116,134` |
| POST `/api/essay/recover` | `EssayService.recover` | 무인증 | login/recovery_code → 회전된 코드 | `essay_recovery`, `essay_credentials` | `tests/test_essay_polish.py:77` |
| POST `/api/essay/logout` | `EssayService.logout` (`서버/essay_service.py:237`) | 세션 소유자 | 쿠키 → `{}` + 쿠키 삭제 | `essay_sessions` | `tests/test_essay_workflow.py:163` |
| GET `/api/essay/session` | `authenticate` 결과 반환 | 로그인 | 쿠키 → user | `essay_sessions`, `users` | `tests/test_essay_workflow.py:163` |
| GET `/api/essay/classes` | `classes` (`서버/essay_service.py:241`, foundation override `서버/essay_foundation.py:113`) | teacher + `class_access(roster=True)` | — → 학급 목록(권한 포함) | `classes`, `class_teacher_grants` | `tests/test_essay_workflow.py:40`, `tests/test_essay_foundation.py:55` |
| POST `/api/essay/class` | `new_class`→`create_class` (`서버/essay_service.py:246`, `서버/essay_store.py:201`) | teacher | name/grade/section → id | `classes` | `tests/test_essay_workflow.py:40` |
| GET `/api/essay/students?class_id=` | `students` (`서버/essay_service.py:252`) | `class_access(roster=True)` | class_id → 명부 | `class_members`, `users`, `essay_credentials` | `tests/test_essay_workflow.py:40,66` |
| POST `/api/essay/student` | `student` (`서버/essay_service.py:257`) | `own_class` | class_id/name/number (+id 수정 시) → id/login/code | `users`, `class_members`, `essay_credentials` | `tests/test_essay_workflow.py:40` |
| GET `/api/essay/problems` | `problems`→`problem_data` (`서버/essay_service.py:288,280`) | teacher 본인 | — → 문제+rubrics(+learning/attachments) | `problems`, `rubrics`, `problem_learning_specs`, `essay_attachments` | `tests/test_essay_workflow.py:141` |
| POST `/api/essay/problem` | `problem` (`서버/essay_service.py:293`, curriculum/feature override) | teacher 본인, copy-on-write | problem+rubrics(+learning) → 신규 id | `problems`, `rubrics`, `problem_learning_specs` | `tests/test_essay_workflow.py:141`, `tests/test_essay_stage2.py:646` |
| POST `/api/essay/curriculum-preview` | `curriculum_preview` (`서버/essay_curriculum.py:73`) | teacher | package → package/count/preview_hash | 없음(검증만) | `tests/test_essay_stage2.py:80` |
| POST `/api/essay/curriculum-import` | `curriculum_import` (`서버/essay_curriculum.py:80`) | teacher, reviewed+hash 확인 | package → release id | `curriculum_releases`, `standards` | `tests/test_essay_stage2.py:80` |
| POST `/api/essay/curriculum-archive` | `curriculum_archive` (`서버/essay_curriculum.py:123`) | 검수 본인 | id/archived → 상태 | `curriculum_releases` | `tests/test_essay_stage2.py:80` |
| GET `/api/essay/curriculum` | `curriculum_search` (`서버/essay_curriculum.py:98`) | teacher | query/subject/grade_band/release_id/offset → releases/standards | `curriculum_releases`, `standards` | `tests/test_essay_stage2.py:80` |
| POST `/api/essay/assignment` | `assignment` (`서버/essay_service.py:344`) | `class_access(assign)`+저자 본인+`require_learning_review` | problem_id/class_id/시간 → id | `assignments`, `essay_snapshots` | `tests/test_essay_workflow.py:46,53` |
| GET `/api/essay/assignments` | `assignments` (`서버/essay_service.py:379`) | teacher(담당분만)/student(배정분만) | — → state 포함 목록 | `assignments`, `classes`, `problems` | `tests/test_essay_workflow.py:46` |
| GET `/api/essay/detail?assignment_id=` | `detail` (`서버/essay_service.py:438`, stage3 확장 `서버/essay_stage3.py:462`) | student `assigned` | assignment_id → assignment/problem/answer/version/result | `assignments`, `essay_snapshots`, `answers`, `answer_versions`, `grading_results`, `feedback` | `tests/test_essay_workflow.py:58,80` |
| GET `/api/essay/submissions?assignment_id=` | `submissions` (`서버/essay_service.py:532`) | `assignment_access` | assignment_id → 학생별 version/grade | `answers`, `answer_versions`, `grading_results`, `grading_scores`, `feedback` | `tests/test_essay_workflow.py:66,73` |
| POST `/api/essay/answer` | `save` (`서버/essay_service.py:478`, stage3 미디어 확장 `서버/essay_stage3.py:417`, feature 재제출 가드 `서버/essay_features.py:211`) | student `assigned`, expected_version 필수 | assignment_id/body/submit/media_ids → answer_id/version | `answers`, `answer_versions`, `essay_receipts`, `answer_version_media` | `tests/test_essay_workflow.py:58,106,112`, `tests/test_essay_stage3.py:374` |
| POST `/api/essay/proxy-answer` | `submit_proxy_answer` (`서버/essay_stage2.py:503`) | teacher `assignment_access(grade)` | assignment_id/student_id/body → version | `answers`, `answer_versions` | `tests/test_essay_stage2.py:169,492` |
| POST `/api/essay/grade` | `grade` (`서버/essay_service.py:556`) | `assignment_access(grade)` | answer_version_id/scores/feedback/level → grading id | `grading_results`, `grading_scores`, `feedback` | `tests/test_essay_workflow.py:73,80` |
| POST `/api/essay/publish` | `publish` (`서버/essay_service.py:591`) | `assignment_access(publish)` | grading_id → published | `feedback`, `answers` | `tests/test_essay_workflow.py:80` |
| GET `/api/essay/history` | `history` (`서버/essay_service.py:706`) | `assignment_access` | assignment_id/student_id → 확정 이력 | `grading_results`, `feedback` | `tests/test_essay_polish.py:49` |
| GET `/api/essay/revision-history` | `revision_history` (`서버/essay_stage2.py:688`) | teacher `assignment_access(read)`/student 본인 | assignment_id/student_id → versions/revisions | `answer_versions`, `answer_revisions` | `tests/test_essay_stage2.py:230` |
| POST `/api/essay/exception`, `/api/essay/retake` | `exception` (`서버/essay_service.py:606`), `retake` (`서버/essay_features.py:187`) | `assignment_access(assign)` | assignment_id/student_id/due → 상태 | `essay_exceptions`, `essay_retake_options` | `tests/test_essay_workflow.py:150`, `tests/test_essay_polish.py:42` |
| POST `/api/essay/assignment-state` | `assignment_state` (`서버/essay_service.py:689`) | `assignment_access(assign)` | assignment_id/state → 상태 | `assignments` | `tests/test_essay_polish.py:64` |
| POST `/api/essay/bundle`, GET 확장 | `bundle` (`서버/essay_service.py:665`), `export_problem_package`/`import_package_preview`/`import_problem_package` (`서버/essay_stage2.py:338,385,427`) | teacher 본인 문제만 | problem_ids → bundle/assignments | `essay_bundles`, `essay_bundle_items`, `assignments` | `tests/test_essay_polish.py:29`, `tests/test_essay_stage2.py:120,646` |
| GET `/api/essay/export`, `/api/essay/education-office-csv-download` | `export_csv` (`서버/essay_service.py:623`), `export_education_office_csv` (stage4) | `class_access(export)` | class_id → CSV | `assignments`, `answers`, `grading_results` | `tests/test_essay_workflow.py:98`, `tests/test_essay_stage4.py:632` |
| POST `/api/essay/attachment-add`, GET `/api/essay/attachment` | `attachment_add`/`attachment` (`서버/essay_features.py:152,172`) | teacher 본인 문제(추가), 배정 과제 구성원(조회) | problem_id/base64 → id | `essay_attachments` | `tests/test_essay_stage4.py:935` (용량 경계) |
| POST `/api/essay/media-upload`, GET `/api/essay/media-download`, GET `/api/essay/media-integrity` | `upload_answer_media`/`get_answer_media`/`verify_media_integrity` (`서버/essay_stage3.py:253,343,394`) | student 본인 / teacher `grade`·`read` | assignment_id/media_type/base64 → media_id | `answer_media`, `answer_version_media` | `tests/test_essay_stage3.py:126,142,179,243,268,345` |
| POST `/api/essay/ocr-recognize`, GET `/api/essay/ocr-available` | `perform_ocr`/`is_local_ocr_available`+`get_tesseract_languages` (`서버/essay_stage4.py:256,248`, `서버/essay_stage3.py:509`) | 과제 접근자, 로컬 `kor` 필요 | assignment_id/media_id → transcript | `answer_media`, `answer_transcripts` | `tests/test_essay_stage4.py:161,209` |
| POST `/api/essay/transcript-save`, GET `/api/essay/transcripts` | `save_transcript_draft`/`list_transcripts` (`서버/essay_stage3.py:514,563`) | student 본인 / teacher `grade`·`read` | STT/OCR 초안 → id | `answer_transcripts` | `tests/test_essay_stage3.py:416,446` |
| POST `/api/essay/ai-preview|ai-propose|ai-review`, GET `/api/essay/ai-settings|ai-proposals` | `ai_preview`/`ai_propose`/`ai_review`/`ai_settings`/`ai_list` (`서버/essay_ai.py:100,147,205,60,135`) | teacher, 외부전송 승인+개인키+서버허용 필요 | assignment_id/kind → proposal | `essay_ai_proposals`, `essay_ai_accounts` | `tests/test_essay_foundation.py:102` |
| POST `/api/essay/ai-account-save` | `ai_account_save`→`save_ai_account_db` (`서버/essay_ai.py:96,71`) | teacher 본인, localhost/HTTPS | model/api_key → settings | `essay_ai_accounts` | `tests/test_ai_accounts.py` 계열 (지정 외 참고) |
| POST `/api/essay/ai-deliberation-preview|ai-deliberation-confirm|ai-batch-propose`, GET `/api/essay/ai-cost-observability|ai-providers|ai-provider-test` | `ai_deliberation_preview`/`ai_confirm_deliberation`/`ai_batch_propose`/`get_ai_cost_observability`/`ai_providers_list`/`ai_provider_test_connection` (`서버/essay_stage4.py:533,644,681,773,816,823`) | teacher `grade`·`read`, `processing_allowed(external_ai)` | assignment_id/student_id → draft/metrics | `ai_virtual_deliberations`, `ai_request_metrics`, `ai_provider_configs` | `tests/test_essay_stage4.py:315,375,444` |
| POST `/api/essay/evidence-register|evidence-revoke`, GET `/api/essay/evidence-search` | `register_local_evidence`/`revoke_local_evidence`/`search_local_evidence` (`서버/essay_stage4.py:489,514,358`) | teacher, 학급 경계 | query/class_id → results | `local_evidence_records` | `tests/test_essay_stage4.py:256` |
| POST `/api/essay/revision-guidance|revision-submit`, POST `/api/essay/self-reflection`, GET `/api/essay/reflections-summary` | `save_revision_guidance`/`submit_revision`/`submit_self_reflection`/`class_reflections_summary` (`서버/essay_stage2.py:589,619,721,746`) | teacher `grade`/student `assigned` | assignment_id → 상태 | `essay_exceptions`, `answer_revisions`, `self_reflections` | `tests/test_essay_stage2.py:230,278` |
| POST `/api/essay/scaffold-view` | `record_scaffold_view` (`서버/essay_stage2.py:573`) | student | assignment_id/step → recorded | `scaffold_usage_logs` | `tests/test_essay_stage2.py:204,580` |
| POST `/api/essay/observation-create`, GET `/api/essay/observations` | `create_observation`/`list_observations` (stage2 `서버/essay_stage2.py:790,819`, stage4 공개범위 확장 `서버/essay_stage4.py:849,875`) | teacher `analyze`·`read` / student 공개분만 | class_id/student_id → 목록 | `observations` | `tests/test_essay_stage2.py:311` |
| GET `/api/essay/learning-analysis`, POST `/api/essay/remedial-assign` | `learning_analysis`/`assign_remedial_task` (`서버/essay_stage2.py:835`) | teacher `analyze` | class_id → 후보/기준 진도 | `self_reflections`, `answers`, `standards` | `tests/test_essay_stage2.py:326,675,806,897` |
| POST `/api/essay/support-profile-save`, GET `/api/essay/support-profile` | `save_support_profile`/`get_support_profile` (`서버/essay_stage3.py:591,650`) | teacher `assign`/student 본인 | class_id/student_id → 프로필 | `student_support_profiles` | `tests/test_essay_stage3.py:504,536` |
| POST `/api/essay/voice-feedback-save`, GET `/api/essay/voice-feedback` | `save_voice_feedback`/`get_voice_feedback` (`서버/essay_stage3.py:740,777`) | teacher `grade`/student 본인 | 대체텍스트 필수 → id | `teacher_voice_feedbacks`, `answer_media` | `tests/test_essay_stage3.py:666`, `tests/test_essay_stage4.py:954` |
| POST `/api/essay/peer-pairs-assign|peer-review-submit|peer-review-moderate|peer-review-report`, GET `/api/essay/peer-review-task|peer-reviews-teacher|peer-reviews-received` | `assign_peer_pairs`/`submit_peer_review`/`moderate_peer_review`/`get_peer_review_task`/`list_peer_reviews_for_teacher` (`서버/essay_stage3.py:817,915,973,872,952`) | teacher `assign`·`grade`/student 배정 본인 | pair/review → 상태 | `peer_review_pairs`, `peer_reviews` | `tests/test_essay_stage3.py:713` |
| GET `/api/essay/portfolio`, POST `/api/essay/portfolio-save`, GET `/api/essay/school-record-draft`, POST `/api/essay/school-record-save`, GET `/api/essay/education-office-csv-preview` | `generate_growth_portfolio`/`save_growth_portfolio`/`generate_school_record_draft`/`preview_education_office_csv` (stage4 `서버/essay_stage4.py:908`~) | teacher `read`/student 본인, 미평가는 `미평가` 표시 | class_id/student_id → 보고서 | `answers`, `answer_versions`, `grading_results`, `observations`, `student_portfolios`, `school_record_drafts` | `tests/test_essay_stage4.py:464,532,632` |
| GET `/api/essay/retention-policy|retention-delete-preview`, POST `/api/essay/retention-policy-save|retention-policy-confirm|retention-delete-execute` | `get_retention_policy`/`preview_retention_deletion`/`save_retention_policy`/`confirm_retention_policy`/`execute_retention_deletion` (stage4) | teacher, 이중 승인 | class_id/scope → 정책/로그 | `retention_policies`, `retention_deletion_logs` | `tests/test_essay_stage4.py:705,1126` |
| GET `/api/essay/statistics|compare|policy|privacy-requests|audit|memberships|archived-classes|archived-problems|library|teacher-setup|class-grants|processing-permissions|lesson-preflight|offline-key|rubric-templates|package-export|lesson-templates|lesson-template-detail|ai-promise` + 대응 POST | `statistics`/`compare`/`policy`/`privacy_requests`/`audit`/`memberships`/`archived_classes`/`archived_problems`/`library`/`teacher_setup`/`grants`/`processing_permissions`/`lesson_preflight`/`offline_key`/`rubric_level_templates`/`export_problem_package` 등 | teacher/student별 상이 (`role`/`class_access`/`assigned`) | 조회 키 → 문서 | 각 대응 테이블 | `tests/test_essay_workflow.py`, `tests/test_essay_foundation.py`, `tests/test_essay_stage2.py`, `tests/test_essay_stage4.py` |

Firebase 대응: 인증·학급·명부·문제은행·교육과정 경로에 더해 과제 배정, 답안 버전 저장/제출, 대리 입력, 채점-공개 분리, 재응시/예외, 고쳐 쓰기 지도/제출, 자기성찰 등 서술형 평가 핵심 워크플로, 4단계 평가 자료(문제 첨부, 학생 답안 미디어, OCR 가용성/전사 초안, AI 계정 암호화·동의 검증·가상 협의·비용 관측성 분리, 학급 근거자료, 성장 포트폴리오, 학교생활기록 초안, 교육청 CSV, 2인 승인 보존 정책), 그리고 5단계 독립 익명 투표·룰렛, 실시간 게임 룸(4자리 PIN, 상태 동기화/재접속 복구), 정적 모듈 패키지 검사·설치·서빙·롤백까지 Firestore/Storage 및 트랜잭션으로 구현했다 (`cloud/api_server.py`: `identity_route/classroom_route/assessment_route/curriculum_route/evaluation_materials_route/vote_route/game_route`). 미구현 경로에 대한 fallback은 GET/HEAD와 POST 모두 503 `CLOUD_DATA_MIGRATION_PENDING` / `CLOUD_MIGRATION_PENDING`이다.

### 2.1 기존 앱 라우터 action 전체 목록

아래 이름은 모두 `/api/essay/<action>`의 `<action>` 값이며 `서버/essay_api.py`의 `reads`·`writes` 딕셔너리 및 그 앞의 특수 분기에서 대조했다. 전체 경로명을 빠짐없이 열거한 것이며, 이것만으로 각 액션의 모든 입력 검증·권한 규칙까지 검증했다는 뜻은 아니다.

| 메서드/분기 | action 이름 | 코드 근거 및 동작 |
|---|---|---|
| GET `reads` (52개) | `session`, `classes`, `students`, `problems`, `assignments`, `detail`, `submissions`, `drafts`, `history`, `archived-problems`, `library`, `statistics`, `compare`, `policy`, `privacy-requests`, `audit`, `ai-settings`, `ai-proposals`, `memberships`, `archived-classes`, `teacher-setup`, `class-grants`, `processing-permissions`, `lesson-preflight`, `offline-key`, `curriculum`, `rubric-templates`, `package-export`, `revision-history`, `reflections-summary`, `observations`, `learning-analysis`, `lesson-templates`, `lesson-template-detail`, `ai-promise`, `transcripts`, `support-profile`, `voice-feedback`, `peer-review-task`, `peer-reviews-teacher`, `peer-reviews-received`, `media-integrity`, `ocr-available`, `evidence-search`, `ai-cost-observability`, `ai-providers`, `ai-provider-test`, `portfolio`, `school-record-draft`, `education-office-csv-preview`, `retention-policy`, `retention-delete-preview` | `서버/essay_api.py:103-156`의 `reads` map. 각 키는 동명 `service` 메서드(일부는 익명 dict 생성)에 연결됨 |
| GET 특수 응답 | `education-office-csv-download`, `media-download`, `attachment`, `export` | `서버/essay_api.py:157-197`; CSV 또는 첨부/미디어 응답을 직접 작성 |
| POST 인증·세션 특수 분기 | `register`, `login`, `lesson-login`, `recover`, `logout` | `서버/essay_api.py:73-91,194-208`; 앞의 네 action은 별도 인증 처리, `logout`은 인증 뒤 쿠키를 지움 |
| POST `writes` (68개) | `class`, `student`, `problem`, `curriculum-preview`, `curriculum-import`, `curriculum-archive`, `assignment`, `answer`, `grade`, `publish`, `exception`, `problem-draft`, `bundle`, `assignment-state`, `account`, `library-save`, `library-archive`, `problem-archive`, `attachment-add`, `retake`, `common-feedback`, `policy-save`, `privacy-request`, `privacy-review`, `class-archive`, `teacher-setup-save`, `login-measurement`, `ai-preview`, `ai-propose`, `ai-review`, `ai-account-save`, `class-grant-save`, `processing-save`, `lesson-open`, `lesson-close`, `package-preview`, `package-import`, `proxy-answer`, `scaffold-view`, `revision-guidance`, `revision-submit`, `self-reflection`, `observation-create`, `remedial-assign`, `game-event`, `game-reflection-assign`, `lesson-template-clone`, `ai-promise-save`, `ai-promise-ack`, `media-upload`, `transcript-save`, `support-profile-save`, `voice-feedback-save`, `peer-pairs-assign`, `peer-review-submit`, `peer-review-moderate`, `peer-review-report`, `ocr-recognize`, `evidence-register`, `evidence-revoke`, `ai-deliberation-preview`, `ai-deliberation-confirm`, `ai-batch-propose`, `portfolio-save`, `school-record-save`, `retention-policy-save`, `retention-policy-confirm`, `retention-delete-execute` | `서버/essay_api.py:209-278`의 `writes` map. 각 키의 실제 서비스 메서드 호출은 이 map을 기준으로 확인 가능 |
| 별도 거부 | `restore-backup` | `서버/essay_api.py:51-52`; 403으로 거부 |

기존 로컬 라우터는 알 수 없는 action 또는 해당 메서드 map에 없는 action·메서드 조합을 404로 처리하고, GET/POST 외 메서드는 405로 처리한다 (`서버/essay_api.py:71-72,198-199,279-280`). 이 전체 목록은 route-key 전수 인덱스이며, 위 계약표에서 묶은 주변 기능을 포함해 모든 세부 권한·입출력 경계를 줄 단위로 검증한 것은 아니다.

## 3. 기능 분류와 근거 함수·테스트

| 분류 | 기존 앱 근거 함수 | 근거 테스트 |
|---|---|---|
| 문제은행 | `EssayService.problem/problems/problem_data`, `EssayFeatureMixin.archive_problem/archived_problems`, `EssayStage2Mixin.export_problem_package/import_problem_package` | `tests/test_essay_workflow.py:141`, `tests/test_essay_stage2.py:120,450,646` |
| 평가 기준 | `problem` 내 rubrics 검증+`level_guide`, `EssayStage2Mixin.rubric_level_templates/validate_rubric_step_scores` | `tests/test_essay_workflow.py:73,129`, `tests/test_essay_stage2.py:100` |
| 과제 | `assignment/assignments/assignment_state/bundle`, `require_learning_review` | `tests/test_essay_workflow.py:46,53`, `tests/test_essay_polish.py:29,64` |
| 학생 답안/버전 | `save/detail/latest/assigned/snapshot`, `submit_proxy_answer/submit_revision`, `answer_versions.input_mode` | `tests/test_essay_workflow.py:58,106,112,120`, `tests/test_essay_stage2.py:169,230` |
| 채점 | `grade/history/compare/common_feedback`, stage4 `ai_deliberation_preview/ai_confirm_deliberation`는 교사 확정 전 초안 | `tests/test_essay_workflow.py:73,80`, `tests/test_essay_stage4.py:315` |
| 결과 공개 | `publish/public_result`, `feedback.public`, `answers.grading_status=published` | `tests/test_essay_workflow.py:80` |
| 첨부/OCR | `attachment_add/attachment`(문제 첨부), `upload_answer_media/get_answer_media/link_version_media/verify_media_integrity`, `perform_ocr/save_transcript_draft/list_transcripts` | `tests/test_essay_stage3.py:126-374`, `tests/test_essay_stage4.py:161,209,935,954,995` |
| 교육과정 | `curriculum_package/curriculum_preview/curriculum_import/curriculum_search/curriculum_archive/save_learning_spec/require_learning_review/student_problem` | `tests/test_essay_stage2.py:80`, `tests/test_essay_stage2.py:806` |
| AI | `ai_preview/ai_propose/ai_review/ai_settings/ai_account_save`, `ai_batch_propose/get_ai_cost_observability/ai_providers_list/ai_provider_test_connection`, `search_local_evidence/register_local_evidence` | `tests/test_essay_foundation.py:102`, `tests/test_essay_stage4.py:256,315,375,444` |
| 보존/백업 | `daily_backup/upgrade_backup`, `lesson_close/lesson_preflight`, `export_csv/preview_education_office_csv`, `generate_growth_portfolio/school_record`, `retention_*`, `audit/privacy_*`, `offline_key` | `tests/test_essay_workflow.py:98,120`, `tests/test_essay_foundation.py:143,153`, `tests/test_essay_operations.py:16`, `tests/test_essay_stage4.py:464-1126` |

## 4. Firebase 지원 상태 (제한 범위 + 미완성)

`cloud/config.py` `status()`: `ready=False`, `stage=phase5`, `features`는 `identity_api=True`, `authentication=False`, `class_roster_api=True`, `problem_bank_api=True`, `curriculum_api=True`, `assessment=True`, `evaluation_materials=True`, `games=True`, `vote=True`.

| 상태 | 범위 | 근거 |
|---|---|---|
| 제한 구현 | 학급/명부: `ClassroomDataService.create_class/list_classes/list_students/save_student` + `IdentityService.authorize_teacher_class/authorize_student_class` (소유자/부여 경계, 명부 변경은 소유자만) | `cloud/classroom_data.py:52-198`, `cloud/identity.py:216-251`, `cloud/IDENTITY_SCHEMA.md:29-35`, smoke `197,308`행군 |
| 제한 구현 | 교사용 문제은행: 본인 문제만 조회·개정, copy-on-write 및 교육과정 기준·학생용 기준·비계 보존. 기존 연결을 누락한 수정은 409 거부 | `cloud/assessment_data.py`: `AssessmentDataService.list_problems/save_problem` |
| 제한 구현 | 교사별 교육과정 가져오기·검색·보관/해제. 최대 500개 기준·180KB 패키지와 감사 기록을 단일 트랜잭션으로 반영, 동시 가져오기 중복 방지 | `cloud/curriculum_data.py`: `CurriculumDataService`, `tests/test_firebase_curriculum_data.py` |
| 제한 구현 | 서술형 평가 핵심 워크플로: 과제 배정·묶음(bundle), 과제 상태, 답안 버전 저장/제출, 대리 입력, 채점-공개 분리, 재응시/예외, 고쳐 쓰기 지도/제출, 자기성찰. 다중 문서 변경과 감사 기록을 단일 트랜잭션으로 원자화 | `cloud/assessment_data.py`: `AssessmentDataService`, `tests/test_firebase_assessment_data.py` |
| 제한 구현 | 평가 자료(Phase 4): 문제 첨부(PNG/JPEG/PDF/TXT 2MB), 학생 미디어 업로드·다운로드(SVG 거부, 5MB/15MB 한도, sandbox 헤더, SHA-256 중복제거), OCR 가용성 및 전사 초안, AES-GCM-256 AAD AI 키 암호화 및 동의 가드, 다관점 가상 협의, 관측성 분리, 학급 로컬 근거자료, 포트폴리오(미평가 표기), 생활기록 초안(기재요령 점검), 수식 인젝션 방어 CSV, 2인 승인 비밀번호 재인증 보존 정책 | `cloud/evaluation_materials.py`, `tests/test_firebase_stage4.py` |
| 제한 구현 | 독립 투표·룰렛 및 실시간 게임(Phase 5): 1인 1표 기기 토큰 SHA-256 해시 트랜잭션 중복 방지, 학생 비공개 마스킹, 확률 룰렛, 보존 정책 게이트 및 해시 자동 정리, 단일 학급 엔진 바인딩 `gameScopes`, 4자리 PIN 룸 입장, 진행 상태 동기화/재접속 복구, 승인 카탈로그 ZipSlip/위험 확장자 방어, 정적 웹 모듈 설치/서빙 및 버전 백업/롤백 | `cloud/vote_service.py`, `cloud/game_service.py`, `tests/test_firebase_stage5.py` |
| 제한 구현 | 신원: 교사 가입/로그인/복구, 학생 코드 로그인, 수업 QR 1회성 로그인, 세션 쿠키(`__session`, 8시간) | `cloud/identity.py`, `cloud/api_server.py:119-157`, smoke `69-128,322-348`행군 |
| 미완성 | `/readyz`는 준비 완료가 아님 (503 + `ready:False`) | `cloud/api_server.py:242-243`, `cloud/config.py:67-72` |
| 금지 표현 | 기존 평가 DB를 Firebase로 이전했다는 표현 사용 금지. 본 문서는 이관 완료를 주장하지 않음 | `cloud/IDENTITY_SCHEMA.md:3,44-51`, `cloud/BASELINE.md` 계열 경계와 일치 |

자동 검증 경로: `scripts/firebase_local.py test`가 기반 smoke와 교육과정·서술형 평가·평가 자료·5단계 회귀를 같은 demo 에뮬레이터에서 실행한다. 교육과정 회귀 11개, 서술형 평가 회귀 9개, 평가 자료 회귀 12개, 5단계 회귀 8개(총 40개 테스트)가 100% 통과했다. 기반 smoke/integration 검사 20개도 통과했다. 세션 토큰 철회 하위 시나리오도 미검증 항목이며 실제 실행 결과는 `cloud/VALIDATION.md`에 기록한다.

## 5. 확인하지 못한 사항

- §2.1에서 모든 라우터 action 이름을 열거했지만, 일부 주변 액션(`game-event`, `lesson-template-clone` 등)의 세부 권한·입출력 한계는 개별 검증하지 않음.
- `서버/essay_service.py:739` 이후 잔여 메서드(`recover`, `retake` 후단, `archived_*` 등)의 줄번호 수준 대조.
- `서버/essay_stage2.py:919` 이후·`서버/essay_stage4.py:987` 이후 잔여 구현의 전수 대조.
- Cloud 실 Firestore/Auth 동작, 실 프로젝트·리전·초대코드·호스팅 rewrite (코드상 설정 게이트만 확인, `cloud/IDENTITY_SCHEMA.md:48-50`).
- `backups/firebase-baseline-*/` 내용과 기존 DB 내용 (지시대로 미열람).
- `ESSAY_DB_PATH` 실제값과 외부 파일 (지시대로 미확인).
