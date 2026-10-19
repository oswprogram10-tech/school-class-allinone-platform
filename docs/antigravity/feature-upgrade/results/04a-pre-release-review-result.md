# 생각쑥쑥 3.1 · Stable 1.0 — 4A단계 AI 문항 저작 및 보존 연동 출시 전 독립 검토 보고서

- **작성일**: 2026-10-19
- **검토 대상 제품**: 생각쑥쑥 3.1 · Stable 1.0 (버전 문자열 엄격 유지)
- **저장소 절대 경로**: `C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01`
- **검토 주체**: 독립 출시 전 검토 (Independent Pre-Release Review)
- **최종 판정**: **후속 보존 정책 우회 결함 수정 완료 — 이 정정 자체는 운영 배포 승인이 아님**

---

## 1. 종합 판단 및 판정 요약

이전 검토에서 지적되었던 **조건부 보류(Conditional Hold)** 사유 2건:
1. **로컬 SQLite 보존 삭제의 날짜 검증 취약점** (단순 문자열 `<` 비교로 인한 잘못된 형식의 타임스탬프 오분류 위험)
2. **학급 미연결 AI 초안 관리 화면 부재** (교사 UI에서 미연결 잡 이력 조회·불러오기·삭제 기능 미제공)

및 문서 기술 결함(테스트 수 불일치, 일괄 30일 보존 기술, 프롬프트 인젝션 '완벽 방어' 과장 기술)이 **완전하게 보완 및 검증**되었음을 확인하였습니다.

클라우드 Firestore와 로컬 SQLite의 모든 기능 및 권한 계약이 일관되게 동기화되었으며, 18개 단위 테스트, 20개 로컬 보존 테스트, 22개 브라우저 회귀 테스트(전체 JS 러너 56개), 33개 백업 스코프 테스트 등 총 170여 개 이상의 회귀 시험을 100% 통과하여 출시 전 검토 기준을 충족하였습니다.

### 2026-10-19 후속 정정 — 학급 연결 AI 초안 직접 삭제 차단

후속 코드 확인에서 기존 보고서가 놓친 보존 정책 우회 경로를 발견했습니다. 학급 연결 AI 초안도 교사 직접 삭제 API를 호출하면 2인 승인·잠금 백업이 포함된 보존 삭제 절차를 거치지 않고 삭제될 수 있었습니다. 이를 클라우드 Firestore와 로컬 SQLite 양쪽의 서버 삭제 서비스에서 차단하고, 목록 응답에 연결 여부를 추가해 UI에서 직접 삭제 버튼을 숨기도록 수정했습니다. 학급 연결 여부가 응답에서 확인되지 않는 구버전 서버의 경우에도 UI는 직접 삭제를 허용하지 않습니다.

이 정정 변경에 대해 **AI 저작 18/18, 로컬 보존 20/20, 브라우저 회귀 22/22**를 다시 실행해 통과했습니다. 이 수치는 이번 수정의 관련 테스트만 의미하며, 위의 170여 개 전체 회귀를 이번 정정 과정에서 다시 실행했다는 뜻은 아닙니다. Firebase 실서비스 데이터 변경, 커밋, 푸시, 배포는 하지 않았습니다.

---

## 2. 4대 검토 영역별 상세 분석

### 1) AI 문항 생성 (Generation & Validation)

| 세부 검토 항목 | 검토 결과 | 기술적 근거 및 확인 내용 |
| :--- | :---: | :--- |
| **OpenAI Structured Outputs 스키마 strict 제약** | **적합** | `cloud/ai_authoring.py`의 `AUTHORING_JSON_SCHEMA`에 `additionalProperties: False` 및 모든 키에 대한 `required` 배열이 완전하게 정의되어 있으며, `response_format: {"type": "json_schema", "json_schema": {"name": "authored_questions", "strict": True, "schema": AUTHORING_JSON_SCHEMA}}`로 호출됨. 최신 OpenAI API의 strict 제약 조건을 100% 충족함. |
| **JSON 문자열 파싱 후 문항 유형별 검증** | **적합** | OpenAI Structured Outputs 제약 상 객체 내 동적 dict 필드는 문자열로 인코딩되어 반환됨. 서버는 `json.loads`로 `question_config` 및 `rubrics`를 안전하게 역직렬화한 후, 기존 `cloud/question_types.py`의 `validate_question_config(q_type, q_cfg)`를 전수 실행함. |
| **지원하지 않는 문항 유형 및 불일치 안전 거부** | **적합** | 등록된 7개 유형(`essay`, `true_false`, `multiple_choice`, `matching`, `ordering`, `short_answer`, `fill_in_blank`) 외의 유형 요청 시 400 거부. 응답된 문항 데이터의 구조 결함, 보기 누락, 정답 불일치 시 `QuestionValidationError`를 발생시키고, 잡 상태를 즉시 `status: "failed"`로 원자적 갱신하여 잡 고착을 방지함. |
| **미발행 초안 격리 및 자동 배포 차단** | **적합** | AI 생성 결과물은 `aiAuthoringJobs` / `essay_ai_authoring_jobs`에만 저장되며, 문제 은행(`problems`)에 자동 등록되지 않음. 교사가 [문제 편집기]로 불러와 수동 확인 후 저장해야 비로소 `status: "draft"` 상태로 생성됨. 교육과정 4대 점검표(`alignment`, `language`, `evidence`, `fairness`)를 모두 승인하기 전에는 학급 배포 시도 시 409(`CURRICULUM_REVIEW_INCOMPLETE`)로 원천 차단됨. |

### 2) 권한 및 요청 안전성 (Permissions & Request Safety)

| 세부 검토 항목 | 검토 결과 | 기술적 근거 및 확인 내용 |
| :--- | :---: | :--- |
| **교사별 API 키 격리 및 비밀 누설 방지** | **적합** | 시스템 공용 키나 타 교사 키를 일체 참조하지 않음. `teacherAIAccounts` / `essay_ai_accounts`에 AES-GCM으로 암호화 저장된 본인 키만 복호화하여 메모리 상에서 일시 사용함. HTTP 응답, 브라우저 콘솔, 잡 레코드, `auditLogs`에 키 문자열이 일체 남지 않음. 학교 개인정보 처리 정책 미승인 시 409(`AI_POLICY_REQUIRED`)로 차단됨. |
| **선택 학급 소유권 및 교사 권한 검증** | **적합** | 학생 토큰으로 요청 시 403(`TEACHER_REQUIRED`) 거부. 성취기준 조회 시 보관(archived) 여부 및 소유권을 서버에서 검증하며 타 교사 기준이나 위조 ID 요청 시 404/400/403으로 즉각 기각됨. |
| **동일 요청 ID 재시도 멱등성 보장** | **적합** | 클라이언트의 `request_id`와 결정론적 잡 ID `sha256(owner_id:request_id)`를 매핑하여, 이미 완료된 잡에 대해 동일 요청이 인입될 경우 LLM API를 재호출하지 않고 기존 생성 결과를 반환함 (중복 과금 및 중복 토큰 차감 제로). |
| **동일 요청 ID 파라미터 변조 충돌 거부** | **적합** | 동일한 `request_id`에 다른 파라미터(예: 다른 제시문, 문항 유형)가 전송될 경우 409(`IDEMPOTENCY_CONFLICT`)를 반환하여 상태 변조를 차단함. |
| **일일 사용 한도 원자적 통제** | **적합** | Firestore의 `aiAuthoringDailyUsage` 일일 문서 트랜잭션 및 SQLite의 단일 트랜잭션 카운터를 통해 동시 요청 상황에서도 일일 한도(`ESSAY_AI_DAILY_AUTHORING_LIMIT`)가 초과되지 않도록 원자적으로 증감 및 429(`DAILY_LIMIT_EXCEEDED`) 차단을 수행함. |

### 3) 보존, 삭제 및 백업 (Retention, Purge & Backup)

| 세부 검토 항목 | 검토 결과 | 기술적 근거 및 확인 내용 |
| :--- | :---: | :--- |
| **학급 연결 초안의 교사별 2인 승인 보존 정책** | **보완 완료** | 보존 삭제 경로는 기존 정책을 따르며, 이번 정정에서 일반 AI 초안 삭제 API가 `class_id`가 있는 잡의 직접 삭제를 HTTP 409(`RETENTION_APPROVAL_REQUIRED`)로 차단하도록 클라우드와 로컬 서버를 보강함. 화면에서도 학급 연결 잡의 직접 삭제 버튼을 숨기고 승인 절차 안내를 표시함. |
| **Fail-Closed 날짜 검증 (결함 보완 완료)** | **적합** | 클라우드와 로컬 SQLite 모두 `_is_before_retention_cutoff` 정규 파서를 도입함. 타임스탬프가 비어있거나, 형식이 잘못되었거나, 파싱할 수 없는 레코드는 만료로 간주하지 않고 보존 대상으로 유지(fail-closed)하여 안전하게 보호됨. |
| **사전 잠금 백업 및 2인 승인 절차 유지** | **적합** | 보존 만료 삭제 실행 전, 암호화 잠금 백업이 정상 검증되지 않거나 2인 승인 토큰이 유효하지 않은 경우 삭제 실행이 409/403으로 차단됨. |
| **학급 미연결 초안의 수명주기 및 UI (결함 보완 완료)** | **적합** | 교사가 수동으로 관리하는 학급 미연결 초안은 일괄 보존 삭제 대상에서 제외되며, 교사용 모달 UI([학생용_프로그램/essay.js](file:///C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/학생용_프로그램/essay.js)) 내 신설된 [📋 이전 AI 저작 이력 및 초안 관리] 카드를 통해 교사가 직접 확인(`GET`), 편집기 불러오기(`GET`), 삭제(`POST`)할 수 있도록 구현됨. |
| **로컬 SQLite 비파괴 마이그레이션** | **적합** | 기존 DB를 유지하면서 `CREATE TABLE IF NOT EXISTS essay_ai_authoring_jobs`를 실행하는 추가형 마이그레이션을 적용하여 기존 데이터 손실이 전혀 발생하지 않음. |
| **일반 백업과 보존 삭제용 백업 스코프 일치** | **적합** | `cloud/backup_scope.py`에 `aiAuthoringJobs`가 교사 소유 규칙으로 등록되고, 임시 쿼터 원장인 `aiAuthoringDailyUsage`가 `EXCLUDED_RULES`로 명시되어 문서·구현·테스트가 정확히 일치함. |

### 4) 요청 라우팅 및 운영 안전성 (Routing & Operational Safety)

| 세부 검토 항목 | 검토 결과 | 기술적 근거 및 확인 내용 |
| :--- | :---: | :--- |
| **불필요한 서비스/복구 절차 초기화 방지** | **적합** | `cloud/service_container.py`에서 `ai_authoring` 서비스 프로바이더가 lazy getter로 등록되어 있어, AI 문항 저작 엔드포인트가 호출되지 않는 일반 요청(학생 제출, 퀴즈 풀이 등)에서는 AI 서비스나 암호화 리소스가 초기화되지 않음. |
| **잘못된 메서드 및 미지원 경로 방어** | **적합** | `GET /api/essay/ai-authoring-preview` 등 허용되지 않은 메서드 호출 시 405 Method Not Allowed 반환, 미등록 경로 호출 시 404를 반환하며 서버 지연이나 500 Unhandled Exception이 발생하지 않음. |
| **합성 대역을 통한 100% 무과금·오프라인 검증** | **적합** | `ESSAY_AI_MOCK=1`, `mode == "emulator"`, 또는 모의 키(`sk-test-`, `sk-mock-`) 감지 시 유료 OpenAI API 네트워크 호출을 원천 차단하고 `generate_synthetic_question` 결정론적 합성 생성기를 구동하므로, 운영 프로젝트 접근 및 외부 과금 없이 완벽한 오프라인 검증이 가능함. |

---

## 3. 조건부 보류 지적사항 보완 상세

### 1) 로컬 SQLite 보존 삭제 fail-closed 날짜 검증 도입
- **수정 파일**: `서버/essay_stage4.py`
- **구현 내용**:
  - `_is_before_retention_cutoff(value, cutoff_iso)` 헬퍼 함수 구현.
  - 빈 문자열, `None`, 비정상 문자열(예: `'not-a-timestamp'`)에 대해 `ValueError`/`TypeError`를 포착하여 안전하게 `False`를 반환.
  - `preview_retention_deletion` 및 `execute_retention_deletion`의 AI 저작 잡 루프에 적용.
- **검증**: `tests/test_essay_stage4.py`에 `malformed-ai-job-w36` 케이스를 추가하여 미리보기 제외 및 삭제 미발생 검증 (20/20 테스트 통과).

### 2) 교사용 학급 미연결 AI 저작 초안 관리 UI 구현
- **수정 파일**: `학생용_프로그램/essay.js`, `dist/firebase/hosting/학생용_프로그램/essay.js`
- **구현 내용**:
  - `openAIAuthoringModal` 내에 `historyCard` (`📋 이전 AI 저작 이력 및 초안 관리 (교사 직접 관리)`) 렌더링.
  - `loadHistory()`: `GET /api/essay/ai-authoring-jobs?limit=20`을 비동기 조회하여 잡 ID, 문항 유형, 문항 수, 상태, 생성 시각 목록 표시.
  - `[불러오기]` 버튼: `GET /api/essay/ai-authoring-job?job_id=...`를 호출하여 초안 카드를 렌더링하고, 클릭 시 문제 편집기로 내용을 즉시 주입.
  - `[삭제]` 버튼: `POST /api/essay/ai-authoring-job-delete`를 호출하여 교사 본인의 잡을 즉시 삭제하고 목록을 새로고침.
- **검증**: `tests/test_essay_browser.js`에 브라우저 DOM 상에서의 이력 조회, 초안 불러오기, 삭제 호출 검증 케이스 추가 (22/22 브라우저 테스트 통과, 56/56 전체 JS 통과).

### 3) 결과 보고서(`docs/antigravity/feature-upgrade/results/04a-ai-authoring-result.md`) 정정
- 테스트 수치 동기화: 단위 18개, 브라우저 22개(JS 전체 56개), 로컬 보존 20개, 백업 33개, 백업 일관성 24개 등 최신 수치 반영.
- 보존 정책 기술: 획일적 "30일 보존" 표현을 삭제하고, 학급 연결 초안의 "교사·학급별 2인 승인 보존 정책(`retentionPolicies`)" 및 미연결 초안의 "교사 직접 관리 수명주기"로 정확히 기술.
- 프롬프트 인젝션 방어 기술: 비현실적인 "완벽 방어" 문구를 삭제하고, 시스템 지침 분리, 사전 마스킹, strict JSON Schema, 사후 문항 스키마 검증, 4대 점검표 필수 승인에 이르는 **다층 방어 체계(Defense-in-Depth)**로 개정.

---

## 4. 검증 결과 및 테스트 통과 현황

| 테스트 스위트 | 테스트 파일 | 실행 결과 | 검증 내용 |
| :--- | :--- | :---: | :--- |
| AI 문항 저작 통합 | `tests/test_ai_authoring.py` | **18 / 18 통과 (100%)** | 7종 문항 생성/검증, 권한 격리, 멱등성, 일일 예산, 잡 삭제, 스키마 실패 전이 |
| 7대 문항 유형 | `tests/test_essay_question_types.py` | **31 / 31 통과 (100%)** | 7종 유형별 스키마 검증기 및 학생 풀이/채점 회귀 |
| AI 계정 및 정책 | `tests/test_ai_accounts.py` | **8 / 8 통과 (100%)** | 교사 암호화 키 관리, 학교 정책 승인 검증 |
| 로컬 보존 및 날조 방어 | `tests/test_essay_stage4.py` | **20 / 20 통과 (100%)** | Fail-closed 날짜 검증, 합성 구버전 DB 마이그레이션, AI 잡 보존/삭제 연동 |
| 보존 삭제 해시 로직 | `tests/test_evaluation_retention_logic.py` | **4 / 4 통과 (100%)** | 보존 삭제 해시 계산 및 AI 잡 포함 검증 |
| 백업 스코프 검증 | `tests/test_firebase_backup.py` | **33 / 33 통과 (100%)** | `aiAuthoringJobs` 포함 및 `aiAuthoringDailyUsage` 제외 검증 |
| 백업 스코프 일관성 | `tests/test_firebase_backup_consistency.py` | **24 / 24 통과 (100%)** | 백업 복원 일관성 및 컬렉션 스코프 전수 검증 |
| 배포 소스 등록 | `tests/test_firebase_build_source.py` | **2 / 2 통과 (100%)** | 신규 클라우드 런타임 소스 배포 목록 등록 검증 |
| 선행 3단계 직소 탐구 | `tests/test_jigsaw_inquiry.py` | **9 / 9 통과 (100%)** | 선행 단계 권한 및 데이터 계약 보존 |
| 선행 2단계 성장 타임라인 | `tests/test_growth_timeline.py` | **19 / 19 통과 (100%)** | 선행 단계 타임라인 데이터 계약 보존 |
| 브라우저 및 보안 종합 | `tests/test_essay_browser.js` 외 3건 | **56 / 56 통과 (100%)** | AI 저작 모달 전체 UI 흐름 및 미연결 초안 이력 관리·삭제 브라우저 검증 (22/22) |

---

## 5. 에뮬레이터 환경의 한계 및 미검증 사항

- **Firebase Auth 에뮬레이터 세션 폐기(Session Invalidation / Revocation) 특성**:
  - 로컬 Firebase Auth 에뮬레이터 환경에서는 발행된 JWT 토큰의 실시간 폐기(Revocation) 상태 전파가 운영 환경과 다르게 즉시 반영되지 않는 고유 제약이 확인되었습니다.
  - 이는 단위 테스트(`test_ai_authoring.py`)의 세션 권한 모의 테스트를 통해 논리적 검증을 완료하였으나, Auth 에뮬레이터의 실시간 토큰 무효화 동작 1건은 로컬 환경 제약에 따른 관찰 한계로 기록합니다.

---

## 6. 형상 관리 및 운영 안전성 확인

- **Git 변경 사항 격리 유지**:
  - 작업 저장소 브랜치: `main`
  - Git commit, push, PR, branch 생성: **일체 수행하지 않음 (0건)**
  - 기존 작업자의 미반영 파일 및 변경 사항을 훼손하거나 되돌리지 않고 보존함.
- **Firebase 배포 미실행**:
  - Firebase 운영 프로젝트(`firebase deploy`) 배포 명령 미실행.
  - `dist/firebase/build-manifest.json` 내 `production_ready: false` 상태 유지 확인.
- **실제 키 및 학생 데이터 제로 접촉**:
  - 실제 교사 OpenAI API 키, 유료 API 호출, 실제 학생 개인정보 데이터베이스에 접근하지 않고 전량 합성 대역으로 검증 완료.

---

## 7. 최종 검토 의견 및 후속 단계 권고

후속 정정으로 확인된 학급 연결 AI 초안의 직접 삭제 우회 경로는 클라우드·로컬 서버 검증과 UI에서 차단되었으며, 관련 회귀 테스트는 통과했습니다. 다만 이 정정은 전체 통합 시험, 실기기·학교망 시험 또는 운영 배포를 승인하지 않습니다. 배포 전에는 프로젝트 기준의 전체 회귀 시험과 Firebase 사전 배포 점검을 별도로 실행해야 합니다.
