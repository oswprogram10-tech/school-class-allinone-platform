# Antigravity 작업 결과 보고서 — 4A단계 — 성취기준 기반 AI 문항 저작

- **작업 일시**: 2026-10-19
- **대상 제품**: 생각쑥쑥 3.1 · Stable 1.0 (버전 문자열 엄격 유지)
- **저장소 절대 경로**: `C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01`
- **GitHub / Firebase 배포 및 커밋 여부**: **미반영 (No Commit, No Branch, No Push, No PR, No Release, No Live Deploy)**
- **빌드 매니페스트**: `dist/firebase/build-manifest.json` 내 `production_ready: false` 유지 (93개 호스팅 정적 자산 안전 동기화 완료)
- **테스트 실행 결과 요약**:
  - `python -B -m unittest discover -s tests -p "test_ai_authoring.py"`: **18 tests passed (100% OK)** (클라우드 MockFirestore 및 로컬 SQLite 전수 검증, 엔벨로프·구조화 출력·오류 격리·잡 삭제 포함)
  - `python -B -m unittest discover -s tests -p "test_essay_question_types.py"`: **31 tests passed (100% OK)** (7개 문항 유형 검증기 및 자동 채점 회귀)
  - `python -B -m unittest discover -s tests -p "test_ai_accounts.py"`: **8 tests passed (100% OK)** (교사 암호화 AI 계정 및 정책 회귀)
  - `python -B -m unittest discover -s tests -p "test_firebase_backup.py"`: **33 tests passed (100% OK)** (`aiAuthoringJobs` 백업 스코프 및 `aiAuthoringDailyUsage` 제외 원장 검증)
  - `python -B -m unittest discover -s tests -p "test_firebase_backup_consistency.py"`: **24 tests passed (100% OK)** (백업 스코프 복원 및 스키마 일관성 전수 검증)
  - `python -B -m unittest discover -s tests -p "test_firebase_build_source.py"`: **2 tests passed (100% OK)** (신규 런타임 파일 배포 소스 등록 검증)
  - `python -B -m unittest discover -s tests -p "test_jigsaw_inquiry.py"`: **9 tests passed (100% OK)** (선행 3단계 직소 탐구 회귀)
  - `python -B -m unittest discover -s tests -p "test_growth_timeline.py"`: **19 tests passed (100% OK)** (선행 2단계 성장 타임라인 회귀)
  - `python -B -m unittest discover -s tests -p "test_essay_stage4.py"`: **20 tests passed (100% OK)** (로컬 SQLite 보존 삭제 fail-closed 날짜 검증 및 AI 잡 연동)
  - `python -B -m unittest discover -s tests -p "test_evaluation_retention_logic.py"`: **4 tests passed (100% OK)** (보존 삭제 해시 및 AI 잡 포함 검증)
  - `node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_game_hub.js tests/test_game_gateway.js`: **56 tests passed (100% OK)** (`test_essay_browser.js` 22개 전수 통과)

---

## 1. 필수 구현 요구사항 대응표

| 번호 | 요구사항 | 완료 여부 | 조치 내용 및 검증 |
| :--- | :--- | :---: | :--- |
| **1** | AI 저작의 별도 서비스·액션·화면 모듈 분리 및 자료 접근 통제 | **완료** | 기존 AI 채점(`EvaluationAIMixin`), 모의 협의와 명확히 분리된 `AIAuthoringService`(`cloud/ai_authoring.py`) 및 `EssayAIAuthoringMixin`(`서버/essay_ai_authoring.py`)을 신설함. 입력은 교사가 제공한 텍스트(`source_text`, 최대 10,000자)와 추가 요구사항(`requirements`, 최대 2,000자)으로 제한하며 임의 URL 다운로드나 파일 변환을 일체 배제함. |
| **2** | 성취기준(학습목표) 연계 및 가짜 성취기준 등록 방지 | **완료** | 교사가 선택한 성취기준 ID를 공식 교육과정 컬렉션(`curriculumStandards`, `curriculumReleases` / `standards`, `curriculum_releases`)에서 조회하고, 교사 소유 여부 및 보관(archived) 여부를 엄격히 검증함. AI가 허위 성취기준을 날조할 수 없도록 검수된 공식 기준 메타데이터를 그대로 바인딩하며 위조 ID 요청 시 404/400/403으로 즉각 거부함. |
| **3** | 교사별 암호화 OpenAI 설정 및 학교 개인정보 정책 재사용 | **완료** | 시스템 공용 키나 타 교사 키를 절대 사용하지 않고 `teacherAIAccounts` / `essay_ai_accounts`에 AES-GCM으로 암호화된 교사 본인의 개인 키를 복호화해 사용함. `teacherPolicies` 및 학교 개인정보 처리 승인(`approved`, `external_ai_approved`)이 완료되지 않은 경우 409(`AI_POLICY_REQUIRED`)로 차단함. |
| **4** | 실제 OpenAI API 호출 어댑터 및 대역(Mock) 분리 | **완료** | 최신 OpenAI Chat Completions API(`gpt-4o-mini`, Structured Outputs `response_format: {"type": "json_schema", ...}`) 규격의 호출 어댑터를 구현함. 테스트 및 무과금 환경(`mode == "emulator"`, `sk-test-`, `sk-mock-`, `ESSAY_AI_MOCK=1`)에서는 유료 API 호출을 차단하고 결정론적 합성 문항 생성기(`generate_synthetic_question`)로 안전하게 격리 동작함. |
| **5** | 7종 문항 유형 정규화 검증 및 프롬프트 인젝션 다층 방어 | **완료** | AI 생성 결과물(`question_config`, `body`, `model_answer`, `rubrics`)에 대해 기존 `validate_question_config`를 전수 실행함. 제시문 내에 시스템 탈옥 지시어가 포함되어도 시스템 프롬프트에서 이를 순수 '분석 데이터'로 격리하고 사후 검증기에서 걸러내도록 다층 방어 체계를 적용함. |
| **6** | 생성 결과 초안(draft) 격리 및 자동 배포·덮어쓰기 금지 | **완료** | AI 생성 결과는 `status: "pending"` → `"ready"`의 독립 잡(Job)에만 보존되는 '미발행 초안'임. 기존 문제를 덮어쓰거나 자동 배포하지 않으며, 교사가 검토 후 [문제 편집기]로 불러와 수동 확인하고 표준 문제 저장 API(`POST /api/essay/problem`)를 통해 `status: "draft"`로 저장함. 교육과정 4대 점검표(`alignment`, `language`, `evidence`, `fairness`)를 확인하기 전에는 배포할 수 없음(409). |
| **7** | 멱등성 보장(`request_id`) 및 일일 요청 예산 통제 | **완료** | 클라이언트가 생성한 `request_id`와 결정론적 ID `sha256(owner_id:request_id)`, `aiAuthoringDailyUsage` 카운터를 통해 중복 클릭·동시성 경합 시 기존 잡을 반환하여 이중 호출 및 과금을 차단함. 1회 최대 생성 개수(1~5개) 및 일일 호출 한도(`ESSAY_AI_DAILY_AUTHORING_LIMIT`)를 초과하면 429(`DAILY_LIMIT_EXCEEDED`)로 거부함. |
| **8** | 개인정보 마스킹(PII Redaction) 및 감사 로그 비밀 누설 방지 | **완료** | 전송 전 학생 이름(교사 학급 명부 기반), 이메일, 전화번호, 주민등록번호 형식을 자동 마스킹함. 생성 완료 후 기록되는 `auditLogs` 및 잡 레코드에는 문항 유형, 개수, 토큰 수 등 최소 메타데이터만 기록하고 비밀 키나 민감 원문은 일체 기록하지 않음. |

---

## 1.1 재검수 지적사항 보완 내역 (Review Remediation)

Codex 및 사용자 재검수에서 지적된 항목들에 대해 전면적인 코드 보완 및 검증을 완료함:

1. **미리보기 API 응답 형식 불일치 해소 (API Envelope Alignment)**:
   - 서버(`cloud/ai_authoring.py`, `서버/essay_ai_authoring.py`)의 `preview` 응답 최상위에 `data`뿐만 아니라 `standards`, `redaction_notice`, `redacted_source`, `redacted_requirements`, `warning`을 직접 노출하도록 정규화함.
   - 화면(`학생용_프로그램/essay.js`)은 `prev.standards`와 `prev.data.standards`, `prev.redaction_notice`와 `prev.warning`을 모두 안전하게 수용하도록 양방향 호환 처리하여 렌더링 오류를 원천 차단함.
2. **개인정보 전송 사전 검토 UI 강화 (Pre-Consent PII & Content Inspection)**:
   - 전송 동의 체크박스 이전에 교사가 입력한 제시문과 요구사항의 실제 마스킹 결과를 확인할 수 있는 전용 카드(`ai-authoring-masked-source`, `ai-authoring-masked-reqs`)를 렌더링함.
   - 교사가 마스킹된 실제 전송 내용을 직접 확인하고 필수 동의 체크박스를 선택해야만 [2단계 초안 생성] 버튼이 활성화되도록 접근성 및 정보 주체 통제권을 보장함.
3. **성취기준 파라미터 유연성 및 문자열 ID 명시 전달 (Standard IDs Format Compatibility)**:
   - 서버(`_verify_and_load_standards`, `_verify_standards_local`)에서 성취기준 목록 입력으로 문자열 ID(`"std_uuid"`)와 객체 형태(`{"id": "std_uuid", ...}`)를 모두 수용하도록 파서를 확장함.
   - 프론트엔드(`essay.js`)는 미리보기 데이터에서 ID 문자열 배열만을 명시적으로 추출(`standards: standardIds`, `standard_ids: standardIds`)하여 전송하도록 보장함.
4. **OpenAI Structured Outputs (Strict JSON Schema) 강제 및 실패 상태 원자적 격리 (Failure Isolation)**:
   - 단순 `json_object` 모드 대신 최신 OpenAI Structured Outputs 규격(`response_format: {"type": "json_schema", "json_schema": {"name": "authored_questions", "strict": True, "schema": AUTHORING_JSON_SCHEMA}}`)을 적용하여 문항 데이터 구조의 무결성을 API 레벨에서 보장함.
   - 생성 및 문항 검증(`validate_question_config`) 전 과정을 포괄하는 try/except 예외 격리를 구현하여, 스키마 위반이나 검증 실패 발생 시 잡 상태를 즉시 `"failed"`로 갱신하고 구체적 실패 사유를 DB에 기록하여 작업이 `"pending"` 상태로 영구 고착되는 문제를 원천 차단함.
5. **원자적 멱등성 및 일일 사용량 한도 제어 (Atomic Idempotency & Budget Ledger)**:
   - 클라우드 Firestore: 잡 문서 ID를 `sha256(teacher_id:request_id)`의 결정론적 키로 지정하여 중복 생성 경쟁 상태를 방지함. 일일 사용량은 `aiAuthoringDailyUsage` 일일 문서 및 Firestore 트랜잭션/원자적 카운터를 통해 동시 요청 시의 이중 과금 및 한도 초과를 차단함.
   - 로컬 SQLite: `(owner_id, request_id)` 고유 인덱스 및 단일 트랜잭션 내에서 일일 누적 생성량을 조회·증가시켜 동시성 레이스를 제어함. 동일 `request_id`로 다른 내용 요청 시 409 `IDEMPOTENCY_CONFLICT`로 거부함.
6. **교사용 잡 삭제·이력 관리 UI 신설 및 교사별 보존 연동 (Job History UI, Deletion & Retention Integration)**:
   - 교사용 모달([학생용_프로그램/essay.js](file:///C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/학생용_프로그램/essay.js)) 내에 [📋 이전 AI 저작 이력 및 초안 관리] 카드를 신설하여 학급 미연결 초안을 교사가 직접 조회(`GET /api/essay/ai-authoring-jobs`), 편집기 불러오기(`GET /api/essay/ai-authoring-job`), 삭제(`POST /api/essay/ai-authoring-job-delete`)할 수 있도록 구현함.
   - 학급에 연결된 AI 저작 초안은 교사 및 학급별로 확정·2인 승인된 보존 정책(`retentionPolicies`) 기간, 사전 잠금 백업, 2인 승인 삭제 절차를 따르며, 자동 임의 삭제는 수행하지 않음.
   - 로컬 SQLite 보존 삭제(`서버/essay_stage4.py`)에서도 클라우드와 동일하게 `_is_before_retention_cutoff` fail-closed 날짜 검증을 도입하여 타임스탬프 누락·오류 레코드가 만료로 오분류되어 삭제되지 않도록 보장함.
   - `cloud/backup_scope.py`에 `aiAuthoringJobs` 포함 규칙과 `aiAuthoringDailyUsage` 제외 규칙을 등록하여 백업 스코프 일관성을 충족함.

---

## 2. 완료 조건과 시험 대응표

| 완료 조건 항목 | 검증 대상 및 테스트 케이스 | 결과 | 비고 |
| :--- | :--- | :---: | :--- |
| **7종 문항 유형 정상/비정상 출력 검증** | `test_7_question_types_generation_and_validation`<br>`test_invalid_output_validator_rejection`<br>`test_local_all_7_types_preview_and_generate` | **통과 (100%)** | `essay`, `true_false`, `multiple_choice`, `matching`, `ordering`, `short_answer`, `fill_in_blank` 7종 모두 스키마 정규화 통과. 불량 옵션, 보기 누락, 빈칸 토큰 불일치 시 `QuestionValidationError`로 즉각 기각됨. |
| **권한 격리 및 학생/타 교사 차단** | `test_permission_boundaries`<br>`test_local_permission_and_standards_rejection` | **통과 (100%)** | 학생 세션으로 preview/generate 호출 시 403(`TEACHER_REQUIRED`) 거부. OpenAI 미설정 교사 호출 시 409 거부. 타 교사의 성취기준 접근 시 403 거부. |
| **일일 예산 및 최대 개수 통제** | `test_budget_and_max_count_limits` | **통과 (100%)** | `count=6` 요청 시 400 거부. 일일 한도 초과 시 429 거부. 원자적 일일 사용량 원장(`aiAuthoringDailyUsage`)을 통한 동시 요청 한도 초과 방지. |
| **개인정보 마스킹 및 프롬프트 인젝션 방어** | `test_pii_redaction_and_prompt_injection_defense` | **통과 (100%)** | 학급 학생 이름(홍길동), 전화번호, 이메일이 `[학생 이름]`, `[전화번호]`, `[이메일]`로 치환됨. 악의적 시스템 탈옥 지시어가 텍스트 지문으로 격리 처리됨. |
| **성취기준 무결성 및 날조 기준 기각** | `test_standards_integrity_and_fake_standards_rejection`<br>`test_preview_envelope_and_dict_standards_compatibility`<br>`test_local_preview_envelope_and_dict_standards` | **통과 (100%)** | 존재하지 않는 임의 성취기준 ID는 400 거부. 보관(비활성) 처리된 성취기준 사용 시 400 거부. 공식 성취기준 출처 및 개정판 보존 확인. 문자열 ID 및 객체 ID 형태 양방향 호환 검증 완료. |
| **멱등성 및 중복 요청 방지** | `test_idempotency_and_duplicate_request_prevention`<br>`test_local_idempotency_and_list_jobs` | **통과 (100%)** | 동일한 `request_id`로 재요청 시 추가 API 호출 없이 기존 준비된 잡 반환 확인. 결정론적 문서 ID `sha256(owner_id:request_id)`로 동시성 충돌 방지. |
| **오류 격리 및 실패 상태 갱신** | `test_openai_validation_error_transitions_to_failed_status`<br>`test_local_validation_error_transitions_to_failed_status` | **통과 (100%)** | OpenAI 응답 검증 또는 스키마 오류 발생 시 잡이 `pending`에 머무르지 않고 즉시 `status: "failed"` 및 구체적 에러 메시지를 기록하도록 원자적 격리 보장. |
| **교사 잡 삭제 및 소유권 보호** | `test_delete_job_and_ownership_enforcement`<br>`test_local_delete_job_and_ownership` | **통과 (100%)** | 교사 본인 잡 정상 삭제 및 감사 로그 기록. 타 교사의 잡 삭제 시도 시 403 거부. 학급 연결 잡은 교사·학급별 확정 2인 승인 보존 정책(`retentionPolicies`), 학급 미연결 잡은 교사 직접 관리 수명주기 적용. |
| **수동 저작 격리 및 엔드투엔드 라이프사이클** | `test_full_lifecycle_preview_edit_save_review_assign_grade` | **통과 (100%)** | 1) Preview(마스킹/추정) → 2) Generate(초안) → 3) 교사 수정 → 4) 미배포 문제 저장(draft) → 5) 점검표 미완료 시 배포 차단(409) → 6) 점검 완료 후 배포 → 7) 학생 풀이/채점 정상 수행. |
| **교사 브라우저 UI 모달 전체 흐름** | `tests/test_essay_browser.js` (AI Authoring UI flow) | **통과 (100%)** | 모달 열기 → 성취기준 실시간 검색·선택 → 마스킹 미리보기 카드 확인 → 동의 체크박스 선택 → 초안 생성 → 카드 확인 → [편집기 불러오기] 클릭 시 입력 폼 자동 채움 및 이전 이력 조회·삭제 전 과정 브라우저 DOM 검증. |
| **백업 스코프 및 배포 소스 검증** | `test_firebase_backup.py`<br>`test_firebase_build_source.py` | **통과 (100%)** | `aiAuthoringJobs`가 `CollectionRule("aiAuthoringJobs", ((WHERE_TEACHER, "owner_id"),))`로 등록되고 `aiAuthoringDailyUsage`가 `EXCLUDED_RULES`로 등록되어 백업·복원 일관성 33개 테스트 통과. 배포 소스 목록 등록 2개 테스트 통과. |

---

## 3. 변경 및 신규 소스 파일 목록

### 1) 클라우드 (Cloud Firestore) 계층
- **신규** `cloud/ai_authoring.py`:
  - `AIAuthoringService`: 성취기준 검증, PII 마스킹(`redact_pii`), 토큰 추정, 멱등 잡 관리(결정론적 doc ID), 일일 사용량 원자적 원장(`aiAuthoringDailyUsage`), 암호화 키 복호화, OpenAI Structured Outputs 어댑터(`AUTHORING_JSON_SCHEMA`, `strict: True`), 합성 생성기(`generate_synthetic_question`), 잡 조회/목록/삭제(`delete_job`) 기능 제공.
  - 검증 예외 발생 시 잡 상태를 즉시 `"failed"`로 원자적 갱신하여 고착 방지.
- **신규** `cloud/ai_authoring_routes.py`:
  - `ai_authoring_route`: `/api/essay/ai-authoring-preview`, `/api/essay/ai-authoring-generate`, `/api/essay/ai-authoring-jobs`, `/api/essay/ai-authoring-job`, `/api/essay/ai-authoring-job-delete` 엔드포인트 디스패치 및 교사 권한/소유권 검사.
- **수정** `cloud/service_container.py`:
  - `ServiceContainer.ai_authoring()` lazy 프로바이더 등록.
- **수정** `cloud/api_server.py`:
  - `ai_authoring_service` 바인딩 및 GET/POST 라우터에 `ai_authoring_route` 디스패치 연결.
- **수정** `cloud/backup_scope.py`:
  - `COLLECTION_RULES`에 `CollectionRule("aiAuthoringJobs", ((WHERE_TEACHER, "owner_id"),))` 등록 (교사·학급별 확정 보존 정책 및 소유권 기반 삭제 명시).
  - `EXCLUDED_RULES`에 임시 일일 쿼터 원장인 `"aiAuthoringDailyUsage"` 등록 및 `KNOWN_COLLECTIONS`에 두 컬렉션 모두 추가.
- **수정** `scripts/firebase_deploy.py`:
  - `SOURCE_FILES` 목록에 `"cloud/ai_authoring.py"` 및 `"cloud/ai_authoring_routes.py"` 등록.

### 2) 로컬 (SQLite) 계층
- **신규** `서버/essay_ai_authoring.py`:
  - `EssayAIAuthoringMixin`: 자동 마이그레이션을 통해 `essay_ai_authoring_jobs` 테이블 생성(유니크 제약 `(owner_id, request_id)`).
  - `ai_authoring_preview`, `ai_authoring_generate`, `ai_authoring_list`, `ai_authoring_job`, `ai_authoring_delete` 메서드 구현.
  - 교사 암호화 키(`essay_ai_accounts`) 복호화(`SecretStore`), 로컬 합성 문항 생성기(`generate_synthetic_question_local`), 실패 시 잡 `failed` 상태 갱신 제공.
- **수정** `서버/essay_service.py`:
  - `EssayAIAuthoringMixin`을 임포트하고 `EssayService` 상속 구조에 결합.
- **수정** `서버/essay_api.py`:
  - `reads`에 `ai-authoring-jobs`, `ai-authoring-job` 등록, `writes`에 `ai-authoring-preview`, `ai-authoring-generate`, `ai-authoring-job-delete` 등록.

### 3) 프론트엔드 (UI) 계층
- **수정** `학생용_프로그램/essay.js`:
  - 문제 관리 화면(`problemView`) 상단에 `🤖 성취기준 AI 문항 저작 (4A)` 버튼 추가.
  - 접근성 기준을 준수한 `openAIAuthoringModal(parent, editorCallback)` 구현:
    - 학년군, 교과, 성취기준 실시간 검색 및 다중 배지 선택기 제공.
    - 7개 문항 유형 선택기(`essay`, `true_false`, `multiple_choice`, `matching`, `ordering`, `short_answer`, `fill_in_blank`).
    - 1단계(Preview): 검수된 성취기준 요약, **마스킹된 제시문 및 요구사항 검토 카드(`ai-authoring-masked-source`, `ai-authoring-masked-reqs`)**, 예상 토큰 수 및 프롬프트 인젝션 방어 안내, **교사 확인 필수 동의 체크박스**.
    - 2단계(Generate): 비동기 초안 생성, 토큰 사용량 표시, 초안 카드 목록 렌더링.
    - [📝 이 초안을 문제 편집기에 불러와 검토·저장하기] 버튼을 통해 선택된 초안 객체를 기존 `editor(item)`로 전달하여 교사가 직접 수정한 후 표준 문제 저장(`status: "draft"`)으로 연계.
    - `prev.standards` 및 `prev.data.standards`, `warning` 및 `redaction_notice` 양방향 엔벨로프 안전 파싱, 성취기준 ID 문자열 배열 명시 추출(`standardIds`).
- **수정 동기화** `dist/firebase/hosting/학생용_프로그램/essay.js`:
  - `python -B scripts/firebase_prepare.py` 실행을 통해 93개 호스팅 파일에 안전하게 동기화 완료 (`production_ready: false` 유지).

### 4) 테스트 계층
- **신규** `tests/test_ai_authoring.py`:
  - 클라우드 Firestore(MockFirestore) 및 로컬 SQLite 통합 회귀 시험 18종 구현:
    - 7종 문항 유형 전수 생성 및 스키마 검증
    - 악의적/결함 question_config 검증기 기각 시험
    - 권한 경계(학생, 타 교사, 정책 미승인) 시험
    - 일일 예산 및 최대 개수 한도 시험
    - PII 마스킹 및 프롬프트 인젝션 방어 시험
    - 성취기준 무결성 및 날조 성취기준 기각 시험
    - 멱등성 및 request_id 중복 요청 방지 시험
    - 프리뷰 엔벨로프 및 딕셔너리 성취기준 객체 호환 시험 (Cloud & Local)
    - OpenAI 응답 검증 실패 시 failed 상태 전이 및 에러 메시지 기록 시험 (Cloud & Local)
    - 잡 삭제 권한 및 소유권 보호 시험 (Cloud & Local)
    - 프리뷰 → 생성 → 교사 수정 → 초안 저장 → 배포 전 점검표 확인 → 배포 → 학생 풀이 → 자동 채점 라이프사이클 전수 검증
    - 로컬 SQLite 7종 생성, 멱등성, 권한/성취기준 기각 시험
- **수정** `tests/test_essay_browser.js`:
  - AI 저작 모달 열기 → 성취기준 실시간 검색·선택 → 마스킹 미리보기 카드 확인 → 필수 동의 체크박스 → 생성 → 초안 카드 렌더링 → 문제 편집기 불러오기 연동 전 과정 엔드투엔드 브라우저 회귀 테스트 (22개 브라우저 테스트 통과, 56개 전체 JS 러너 통과).

---

## 4. 데이터·API·권한 계약

### 1) AI 저작 잡 데이터 모델 (`aiAuthoringJobs` / `essay_ai_authoring_jobs`)

```json
{
  "id": "job_01h8abc123...",
  "owner_id": "teacher_uid_or_id",
  "request_id": "req_1729300000_abc123",
  "status": "ready",
  "question_type": "short_answer",
  "count": 1,
  "standards_count": 1,
  "input": {
    "subject": "과학",
    "grade_band": "초등 3~4학년",
    "difficulty": "중",
    "source_text": "물의 증발 현상 관찰...",
    "requirements": "3학년 눈높이에 맞춘 친절한 설명"
  },
  "items": [
    {
      "title": "[과학] 4과05-01 성취기준 기반 short_answer 문항",
      "subject": "과학",
      "grade": "초등 3~4학년",
      "unit": "성취기준 연계",
      "body": "액체 상태의 물이 표면에서 서서히 기체 상태인 수증기로 변하는 현상을 무엇이라고 하는지 쓰시오.",
      "evaluation_mode": "score",
      "question_type": "short_answer",
      "question_config": {
        "canonical_answer": "증발",
        "acceptable_answers": ["증발 현상"],
        "case_sensitive": false,
        "explanation": "액체 표면에서 분자가 기화하는 현상을 증발이라고 합니다.",
        "max_score": 5
      },
      "model_answer": "증발",
      "rubrics": [
        {
          "label": "문항 배점",
          "max_score": 5,
          "student_description": "단답형 정답 배점",
          "level_guide": {}
        }
      ],
      "learning": {
        "standards": [
          {
            "id": "std_uuid_hex",
            "code": "4과05-01",
            "body": "물과 수증기의 상태 변화를 관찰하고 물의 증발 현상을 설명할 수 있다.",
            "subject": "과학",
            "grade_band": "초등 3~4학년",
            "content_area": "물질의 상태",
            "source_location": "과학과 교육과정 42쪽",
            "release": {
              "title": "2022 개정 초등 과학과 교육과정",
              "edition": "2022 개정"
            }
          }
        ],
        "review": {
          "alignment": false,
          "language": false,
          "evidence": false,
          "fairness": false
        }
      }
    }
  ],
  "usage": {
    "prompt_tokens": 420,
    "completion_tokens": 310,
    "total_tokens": 730,
    "is_estimate": true
  },
  "created_at": "2026-10-19T00:00:00Z",
  "updated_at": "2026-10-19T00:00:01Z"
}
```

### 2) API 엔드포인트 명세

| 엔드포인트 | 메서드 | 인증/권한 | 기능 및 요청/응답 계약 |
| :--- | :---: | :---: | :--- |
| `/api/essay/ai-authoring-preview` | `POST` | 교사 전용 (`teacher`) | **1단계 전송 데이터 및 개인정보 검토**<br>- 요청: `subject`, `grade_band`, `question_type`, `count`(1~5), `difficulty`, `standard_ids`, `source_text`, `requirements`<br>- 응답: `preview_hash`, `data`, `standards`, `redaction_notice`, `estimate` |
| `/api/essay/ai-authoring-generate` | `POST` | 교사 전용 (`teacher`) | **2단계 AI 문항 초안 생성**<br>- 요청: `...data`, `reviewed: true`, `preview_hash`, `request_id`<br>- 응답: `job_id`, `status: "ready"`, `count`, `items`, `usage` |
| `/api/essay/ai-authoring-jobs` | `GET` | 교사 전용 (`teacher`) | 교사 본인의 과거 AI 저작 잡 목록 조회 (최대 50건, 최신순) |
| `/api/essay/ai-authoring-job` | `GET` | 교사 전용 (`teacher`) | 특정 잡 상세 조회 (`job_id` 쿼리 파라미터 필요, 타 교사 조회 시 403) |
| `/api/essay/ai-authoring-job-delete` | `POST` | 교사 전용 (`teacher`) | **AI 저작 잡 삭제**<br>- 요청: `job_id`<br>- 응답: `status: "deleted"`, `job_id`<br>- 교사 본인 소유 잡 검증 및 삭제 후 감사 로그 기록 (타 교사 잡 시도 시 403) |

---

## 5. 보안, 개인정보 및 프롬프트 인젝션 방어 원칙 준수 검증
 
1. **프롬프트 인젝션(Prompt Injection) 다층 방어 체계 (Defense-in-Depth)**:
   - 자연어 기반 LLM 입력에 대한 '완벽한' 단일 방어는 불가능하다는 보안 원칙에 입각하여, 시스템 전반에 걸친 다층 방어선(Defense-in-Depth)을 구축함:
     1. **시스템 지침 분리**: 제시문(`source_text`)과 교사 요구사항(`requirements`)을 `=== UNTRUSTED TEACHER MATERIAL ===` 경계로 엄격히 감싸 시스템 레벨 프롬프트 및 시스템 지침과 분리함.
     2. **입력 사전 검사 및 PII 마스킹**: 학생 이름 및 개인정보 마스킹 선행 처리로 민감 정보의 외부 전송을 사전 차단함.
     3. **OpenAI Structured Outputs (Strict JSON Schema)**: API 응답이 규정된 스키마에 정확히 맞지 않으면 OpenAI API 레벨에서 거부되도록 강제함.
     4. **사후 문항 유형별 결정론적 스키마 검증**: `validate_question_config`를 통해 허용되지 않은 필드나 결함 있는 설정을 기각하고 작업 상태를 즉시 `failed`로 전이함.
     5. **교사 수동 검토 및 교육과정 4대 점검표 필수 승인**: AI 생성 결과가 문제 은행이나 학급에 즉시 등록되지 않고 격리된 초안(draft)으로 보관되며, 교사가 편집기에서 4대 점검표(`alignment`, `language`, `evidence`, `fairness`)를 확인·승인해야만 배포 가능하도록 통제함.
2. **학생 개인정보 마스킹(PII Redaction)**:
   - 교사의 담당 학급 학생 이름(2글자 이상 실명) 및 전화번호, 이메일, 주민등록번호 정규표현식 매칭을 통해 제시문/요구사항 내의 개인정보를 전송 전 사전에 `[학생 이름]`, `[전화번호]`, `[이메일]`로 자동 마스킹함.
3. **비밀 키 제로 누설(Zero Key Leakage)**:
   - 교사의 OpenAI API 키는 메모리 내에서 일시적으로만 사용되며, `auditLogs`, `aiAuthoringJobs`, HTTP 응답, 브라우저 콘솔, 화면 UI 등에 절대 평문으로 노출되지 않음.
4. **미발행 초안(Draft) 격리 및 4대 점검표 불변식 보존**:
   - 생성된 결과물은 문제 은행에 즉시 등록되거나 학생에게 노출되지 않음.
   - 교사가 검토 후 편집기에서 명시적으로 [문제 저장]을 눌러야 `status: "draft"` 상태의 문제로 저장됨.
   - 저장된 문제의 `learning.review` 점검표(`alignment`, `language`, `evidence`, `fairness`) 4개 항목이 모두 `true`로 승인되기 전에는 학급 배포(`create_assignment`)가 409(`CURRICULUM_REVIEW_INCOMPLETE`)로 원천 차단됨.

---

## 6. 화면 진입 및 합성 재현 절차

1. **교사 로그인 및 문제 관리 화면 진입**:
   - 생각쑥쑥 교사 계정으로 로그인 후 상단 네비게이션에서 [문제 관리] 화면 진입.
2. **AI 문항 저작 모달 열기**:
   - 문제 목록 하단의 `[🤖 성취기준 AI 문항 저작 (4A)]` 버튼 클릭.
   - 접근성 모달 다이얼로그(`ai-authoring-modal`)가 활성화됨.
3. **조건 설정 및 공식 성취기준 연결**:
   - 교과: `과학`, 학년군: `초등 3~4학년`, 문항 유형: `단답형` (또는 7개 유형 중 선택), 난이도: `중`, 생성 개수: `1` 설정.
   - [성취기준 검색] 입력창에 `증발` 입력 후 [조회하기] 클릭 → 검수된 공식 기준(`4과05-01`) [선택] 클릭하여 배지 추가.
   - 제시문 입력창에 `햇빛이 비치는 곳의 물이 그늘진 곳보다 더 빨리 줄어듭니다.` 입력.
4. **1단계 전송 데이터 및 개인정보 검토 (Preview)**:
   - `[🔍 1단계: 전송 데이터 및 개인정보 검토하기]` 클릭.
   - 마스킹 요약, 연결된 공식 성취기준 내용, 예상 토큰 수(~500 토큰) 확인.
   - `[x] 위 전송 데이터, 검수된 성취기준 및 개인정보 마스킹 결과를 확인하였으며...` 체크박스 체크.
5. **2단계 AI 문항 초안 생성 (Generate)**:
   - `[✨ 2단계: AI 문항 초안 생성 요청하기]` 클릭.
   - AI 생성 완료 후 생성된 초안 카드 표시(본문, 정답, 해설, 배점, 루브릭).
6. **3단계 문제 편집기 연동 및 최종 저장**:
   - 초안 카드의 `[📝 이 초안을 문제 편집기에 불러와 검토·저장하기]` 버튼 클릭.
   - 모달이 닫히며 문제 편집기에 제목, 본문, 문항 유형, 정답, 배점, 연결 성취기준이 자동으로 채워짐.
   - 교사가 문구 확인 후 `[문제 저장]` 클릭 → 안전하게 초안(draft) 문제로 등록 완료.

---

## 7. 형상 관리 및 비배포 원칙 준수 확인

- **Git 커밋/푸시/브랜치 생성 없음**: 작업 저장소 상태 `On branch main`, 신규 브랜치 및 커밋을 생성하지 않고 작업 트리에만 안전하게 보존함.
- **운영 Firebase 변경 없음**: 유료 실서버 배포 명령이나 운영 프로젝트 변경 없음.
- **빌드 매니페스트 안정성**: `dist/firebase/build-manifest.json` 내 `production_ready: false` 유지.
- **Codex 인계 상태**: 4A 단계 소스 구현, 합성 검증 테스트, UI 연동, 결과 보고서 작성이 완료되었으며, 4B 단계 착수 또는 운영 검토는 지시에 따라 Codex에 인계함.
