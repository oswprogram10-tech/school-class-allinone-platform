# Antigravity 구현 결과 보고서 — 미전환 학습 기능의 Firestore 구현

작성일시: 2026-10-17
작업 디렉터리: `C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01`
담당자: Antigravity (미전환 학습 기능 및 공동 운영 구현 담당)
공통 계약 기준: `docs/firebase-completion/INTEGRATION_CONTRACT.md` 및 `docs/firebase-completion/ANTIGRAVITY_LEARNING.md`

---

## 1. 개요 및 인계 상태

생각쑥쑥 온라인 전환 과정에서 기존 로컬 SQLite(서버/essay_api.py, essay_foundation.py, essay_features.py, essay_stage2.py, essay_stage3.py)에 존재하던 미전환 학습 확장, 수업·공동 운영, 운영·비교·분석, 학생 지원 및 동료 피드백 기능들을 Firebase Firestore 기반의 서비스로 온전히 구현하고 오프라인 단위 테스트 검증을 완료하였습니다.

- **원칙 준수**:
  - 임의의 TODO, 빈 성공 반환, 가짜 모의 데이터 없이 모든 비즈니스 로직, 권한 검증, 유효성 검증, 멱등성 및 원자적 트랜잭션을 실제 코드로 구현했습니다.
  - 외부 네트워크 접속, 실 GCP/Firebase 자원 생성, 유료 AI 호출, Git 커밋/push/PR/배포 행위를 일체 수행하지 않았습니다.
  - 기존 13개 사용자 수정 파일 및 기존 클라우드 서비스 파일(`cloud/api_server.py`, `cloud/identity.py`, `cloud/assessment_data.py` 등)을 직접 변경하지 않고, 공통 연결에 필요한 수정 사항은 본 문서의 제안 패치(Section 7)로 정리했습니다.

---

## 2. 생성 및 수정 파일

| 구분 | 파일 경로 | 설명 |
|---|---|---|
| 신규 구현 | `cloud/learning_extensions.py` | `LearningExtensionsService`, `READ_ACTIONS`, `WRITE_ACTIONS`, `COLLECTIONS`, 4개 영역 비즈니스 로직 |
| 신규 테스트 | `tests/test_firebase_learning_extensions.py` | 10개 핵심 보안·원자성·격리 시나리오 및 추가 엣지 케이스를 검증하는 오프라인 단위 테스트 (16개 전원 통과) |
| 결과 문서 | `docs/firebase-completion/ANTIGRAVITY_RESULT.md` | 본 구현 결과 보고서 |

---

## 3. 엔드포인트별 실제 계약 및 동작 명세

`cloud/learning_extensions.py`는 `LearningExtensionsService`를 통해 `read(actor, action, query)` 및 `write(actor, action, payload)` 인터페이스를 제공합니다.

### A. 수업·공동 운영

#### 1. `class-grants` (GET)
- **권한**: 교사 본인. 해당 학급의 대표 교사(`owner_id == actor['id']`)만 조회 가능 (타 교사 조회 시 403 `ROSTER_OWNER_REQUIRED`).
- **입력**: `query['class_id']`
- **반환**: `list[dict]`
  - 각 항목: `class_id`, `teacher_id`, `name`, `login`, `actions`, `subjects`, `expires`, `expires_at`, `revoked` (bool), `revision` (int), `updated_by`, `updated_at`.
- **에러**: 400 (학급 ID 누락/형식 오류), 403 (비대표 교사 또는 비활성 학급).

#### 2. `class-grant-save` (POST)
- **권한**: 해당 학급의 대표 교사만 설정 가능.
- **입력**:
  - `class_id`: 학급 ID (문자열, 1~128자)
  - `login`: 부여 대상 교사의 로그인 ID/이메일 (활성 교사 계정 확인, 본인 계정 부여 시 400 거부)
  - `actions`: 허용 작업 목록 (`read` 필수 포함, `read`, `assign`, `grade`, `publish`, `export`, `analyze`, `game` 중 선택)
  - `subjects`: 교과 한정 목록 (최대 20개, 각 200자 이내). `game` 권한과 교과 한정 목록 동시 부여 시 400 거부.
  - `expires`: 권한 종료일 (현재 이후 시점이어야 함)
  - `revoked`: 권한 철회 여부 (bool)
  - `revision`: 낙관적 락 revision (불일치 시 409 `GRANT_CONFLICT` 반환)
- **동작**: Firestore 트랜잭션으로 `classTeacherGrants` 문서(`{class_id}__{target_teacher_id}`) 원자적 갱신 및 `auditLogs` 기록.
- **반환**: `{"revision": new_revision}`

#### 3. `lesson-preflight` (GET)
- **권한**: 해당 학급의 대표 교사.
- **입력**: `query['class_id']`
- **반환**:
  - `active_student_accounts`: 학급 내 활성 학생 계정 수
  - `count_kind`: `"active_login_accounts_not_devices"`
  - `free_bytes`: 여유 스토리지 바이트 (클라우드 안전 기본값)
  - `latest_backup_at`: 최근 수업/백업 시각 (ISO)
  - `lessons`: 최근 10개 수업 목록 (`id`, `created_at`, `expires`, `closed_at`, `backup_state`)
  - `physical_devices_verified`: `False`

#### 4. `lesson-open` (POST)
- **권한**: 해당 학급의 대표 교사.
- **입력**: `class_id`, `minutes` (5~120분 정수, 기본값 30).
- **검증**: 학급 내 진행 중인 활성 수업(`active=True`, `closed_at=None`, `expires_at > now`)이 존재하면 409 `LESSON_ACTIVE` 반환.
- **동작**:
  - `lessons` 문서 생성 (`active=True`, `backup_state="pending"`).
  - 학급 내 활성 학생별로 32바이트 고엔트로피 난수 토큰(`secrets.token_urlsafe(32)`) 발급.
  - `lessonEntryTokens`에 문서 ID `_digest(token)`(sha256 hex)으로 해시만 저장 (`consumed=False`).
  - 학생용 카드 목록 반환 (학생 이름, 번호, 1회용 토큰 원문). 토큰 원문은 최초 발급 시 1회만 클라이언트에 반환되며 서버 문서나 감사 로그에는 절대 저장되지 않음.
- **반환**: `{"id": lesson_id, "expires": expiry_ts, "expires_at": expiry_iso, "cards": cards, "single_use": True}`

#### 5. `lesson-close` (POST)
- **권한**: 해당 수업을 개설한 교사 (`teacher_id == actor['id']`, 타 교사 종료 시 403).
- **입력**: `id` (수업 ID).
- **동작**: `lessons` 문서 `active=False`, `closed_at=now`, `backup_state="saved"` 갱신. `lessonEntryTokens` 중 미사용 토큰 일괄 `consumed=True` 만료 처리.
- **반환**: `{"closed": True, "backup": "saved"}`

#### 6. `offline-key` (GET)
- **권한**: 학생 본인(`actor['role'] == 'student'`). 교사 또는 타 학생 호출 시 403 거부.
- **동작**:
  - `studentOfflineKeys` 컬렉션의 `{student_id}` 문서 조회.
  - 기생성된 키가 있으면 AES-GCM 복호화하여 반환.
  - 최초 요청 시 32바이트 암호 난수를 생성하고 서버 마스터 시크릿과 student_id를 AAD로 결합하여 AES-GCM 암호화 저장 후 반환.
  - 동시 최초 생성 경쟁 발생 시 Firestore 트랜잭션을 통해 기존 생성본을 보존하여 기기 간 키 불일치 방지.
  - 키 원문은 영속 문서나 감사 로그에 절대 남기지 않음.
- **반환**: `{"key": base64_encoded_32bytes_key}`

---

### B. 운영·비교·분석

#### 7. `memberships` (GET)
- **권한**: 학생 본인.
- **반환**: 학생이 현재 소속된 활성 학급 목록 (`[{"id": class_id, "name": class_name}, ...]`). 보관된 학급은 제외.

#### 8. `archived-classes` (GET)
- **권한**: 교사 본인.
- **반환**: 교사 본인이 소유한 학급 중 보관(`status == 'archived'` 또는 `active == False`) 상태인 학급 목록.

#### 9. `class-archive` (POST)
- **권한**: 해당 학급의 대표 교사.
- **입력**: `class_id`, `restore` (bool, optional).
- **동작**:
  - `classes` 문서의 `status`를 `'archived'` 또는 `'active'`, `active`를 `False` 또는 `True`로 전이.
  - 학급 내 모든 답안, 과제, 평가 이력 데이터는 완전 보존됨.
  - 보관 시 해당 학급에서 진행 중인 활성 수업 세션을 즉시 종료.
- **반환**: `{"status": new_status, "records_preserved": True}`

#### 10. `audit` (GET)
- **권한**: 교사 본인.
- **반환**: 교사 본인이 수행한 최근 200건의 `auditLogs` 목록 (최신순 정렬).

#### 11. `library-archive` (POST)
- **권한**: 교사 본인. 본인이 작성한 자료만 보관 가능 (타인 자료 시 403).
- **입력**: `id` (자료 ID).
- **반환**: `{"status": "archived"}`

#### 12. `privacy-request` (POST)
- **권한**: 학생 본인. 소속 활성 학급에 대해서만 접수 가능.
- **입력**: `class_id`, `kind` (`access`, `correction`, `deletion`), `body` (최대 2000자).
- **동작**: `privacyRequests` 컬렉션에 새 요청 생성 (`status="pending"`, 담당 교사는 해당 학급의 대표 교사).
- **반환**: `{"id": req_id, "status": "pending"}`

#### 13. `privacy-requests` (GET)
- **권한**: 교사(본인 학급으로 인입된 요청 목록) 또는 학생(본인이 제출한 요청 목록). 타 학생/교사의 요청 목록은 철저히 차단.
- **반환**: `list[dict]` (요청 ID, 요청 종류, 내용, 상태, 처리 내용 등).

#### 14. `privacy-review` (POST)
- **권한**: 해당 요청의 담당 대표 교사.
- **입력**: `id` (요청 ID), `status` (`reviewing`, `approved`, `rejected`, `completed`), `response` (처리 사유, 최대 3000자).
- **안전 장치**:
  - 삭제(`deletion`) 요청의 경우 학교 정책 미확정 시 승인/완료 불가 (409).
  - 삭제(`deletion`) 요청에 대해 교사가 `completed` 상태로 변경 시도 시 409 `MANUAL_DELETION_REQUIRED` 에러 발생 ("영구 삭제는 승인된 운영자 절차와 백업 처리 확인 후에만 완료할 수 있습니다."). 승인만으로 데이터가 영구 삭제되지 않음을 강제.
- **반환**: `{"status": status}`

#### 15. `compare` (GET)
- **권한**: 과제에 배정된 학생(본인 답안만) 또는 담당 교사.
- **입력**: `query['assignment_id']`, `query['student_id']` (교사 조회 시 필수).
- **학생 개인정보 및 비공개 채점 보호**:
  - 학생이 조회할 때, 아직 확정(`confirmed=True`) 및 공개(`public=True`)되지 않은 채점 결과는 `result: None`으로 마스킹되어 학생에게 절대 누출되지 않음.
- **동작**: 최초 제출본과 최신 제출본 간의 텍스트 토큰 단위 `difflib.SequenceMatcher` 변경점 계산.
- **반환**: `{"versions": version_rows, "diff": changes_list}`

#### 16. `common-feedback` (POST)
- **권한**: 해당 과제의 `grade` 권한을 가진 교사.
- **입력**: `assignment_id`, `body` (최대 5000자), `request_id` (멱등성 ID, 최대 100자).
- **멱등성 및 원자성**:
  - `commonFeedbackReceipts` 컬렉션에 `{teacher_id}__{request_id}`로 영속 영수증 저장.
  - 동일 `request_id`로 재전송 시 동일 내용이면 이전 결과를 즉시 반환.
  - 내용이 변경된 상태로 동일 `request_id`가 재전송되면 409 `IDEMPOTENT_CONFLICT` 에러 발생.
  - 현재 제출 완료 상태인 학생 답안의 최신 버전에 대해 기존 채점 요소 점수를 보존한 채 `[학급 공통 피드백]\n` 문구를 추가한 비공개 초안 채점(`confirmed=False`, `public=False`) 생성.
- **반환**: `{"applied": count, "public": False}`

#### 17. `statistics` (GET)
- **권한**: 해당 학급의 `analyze` 권한을 가진 교사.
- **입력**: `class_id`, `since` (YYYY-MM-DD, 선택), `until` (YYYY-MM-DD, 선택). 시작일이 종료일보다 뒤처지면 400 거부.
- **집계 원칙**:
  - 동일 문제 버전·평가 방식·루브릭별 그룹화.
  - 기간 내 학생별 최신 확정 평가(`confirmed=True`)만 1인 1표본으로 집계. 미평가 학생을 0점 처리하여 평균을 왜곡하지 않음.
  - 수준별 빈도(`매우 잘함`, `잘함`, `보통`, `노력 필요`) 및 루브릭 요소별 평균 산출.
- **반환**: `{"groups": list, "students": dict, "comparison_rule": "..."}`

---

### C. 학습 확장

#### 18. `package-export` (GET)
- **권한**: 문제 작성 교사 본인 (`author_id == actor['id']`).
- **입력**: `query['problem_id']`
- **보안 검증**: 학생 식별자, 답안, 모델 답안, 교사 메모, API 키를 철저히 배제하고 문제 본문, 루브릭(학생용 설명 포함), 이중 루브릭 검수 정보만 추출.
- **포맷**: `think-grow-package/v1` 규격, `manifest.sha256` 정규화 해시 포함.

#### 19. `package-preview` (POST)
- **권한**: 교사.
- **입력**: `package` 객체.
- **검증**: `manifest.sha256` 무결성 검증, `<script>`, `javascript:` 스크립트 인젝션 차단.
- **반환**: `{"title": ..., "subject": ..., "rubrics_count": ..., "preview_hash": sha256_hash, "package": ...}`

#### 20. `package-import` (POST)
- **권한**: 교사.
- **입력**: `package`, `preview_hash`, `reviewed` (bool, 교사의 명시적 검토 필수).
- **검증**: `reviewed is True` 및 `preview_hash` 일치 확인. 미검토 시 400, 해시 불일치 시 409.
- **동작**: 가져온 교사를 소유자로 하여 새 문제로 등록.
- **반환**: 생성된 새 문제 객체.

#### 21. `scaffold-view` (POST)
- **권한**: 배정된 학생 본인.
- **입력**: `assignment_id`, `scaffold_step` (단계 명칭).
- **동작**: `scaffoldUsageLogs`에 비계 사용 이력 기록. 학생 점수 감점 없음.
- **반환**: `{"status": "recorded", "step": scaffold_step}`

#### 22. `lesson-templates` (GET) & `lesson-template-detail` (GET)
- **권한**: 교사.
- **내용**: 3차시 과학 증발 통합 수업 모델(`BUILTIN_W32_TEMPLATE`) 보존:
  - 1차시: 현상 관찰, 학생의 기존 생각과 질문 기록 (점수화 없는 진단 기록)
  - 2차시: 관찰 근거로 설명 문장 만들기, 교사 피드백 뒤 고쳐 쓰기 (낱말 비계, 정리 틀)
  - 3차시: 조건을 바꾸어 비교하는 간단한 후속 탐구, 배움 성찰 (신호등 이해도 성찰)
  - AI 사용 약속: 생각 돋보기 활용 4대 약속 규칙 포함
- **동작**: 내장 템플릿 및 교사가 직접 생성한 커스텀 템플릿 목록/상세 조회.

#### 23. `lesson-template-clone` (POST)
- **권한**: 교사.
- **입력**: `id` (복제할 템플릿 ID).
- **동작**: 기존 템플릿의 차시별 활동 및 AI 약속을 복제하여 교사 소유의 수정 가능한 커스텀 템플릿 생성.

#### 24. `rubric-templates` (GET)
- **반환**: 표준 3단계(`3_level`: 미도달, 보통, 우수) 및 4단계(`4_level`: 미노력, 기본 이해, 적용/설명, 심화/종합) 루브릭 템플릿.

#### 25. `reflections-summary` (GET)
- **권한**: 해당 과제의 `read` 권한을 가진 교사.
- **입력**: `query['assignment_id']`
- **동작**: 학급 전체 학생 수를 분모로 하여 신호등 이해도(○ 자신감 `confident`, △ 혼란 `confused`, □ 도움 요청 `need_help`) 응답 분포 및 미응답자 수 집계.
- **반환**: `{"total_students": ..., "answered_count": ..., "unanswered_count": ..., "confident_count": ..., "confused_count": ..., "need_help_count": ..., "items": [...]}`

#### 26. `learning-analysis` (GET)
- **권한**: 해당 학급의 `analyze` 권한을 가진 교사.
- **대시보드**:
  - 임상적/의학적 라벨링 배제, 교수학습적 관점 유지.
  - 오늘 지도가 필요한 학생 후보: 자기성찰에서 '도움 요청(□)'을 표시한 학생 및 고쳐 쓰기 진행 중인 학생 목록.
  - 교사 소유 성취기준 진도 현황.

#### 27. `remedial-assign` (POST)
- **권한**: 문제 작성자이자 해당 학급의 `assign` 권한을 가진 교사.
- **입력**: `class_id`, `problem_id`, `student_ids` (선택된 학생 목록).
- **검증**: 대상 학생 전원이 해당 학급의 활성 학생인지 확인.
- **동작**: 낙인 효과 없는 개별 과제로 배정 (중복 배정 방지).
- **반환**: `{"status": "assigned", "assignment_id": aid, "student_count": n}`

#### 28. `game-event` (POST)
- **권한**: 학생(본인 기록만 가능) 또는 교사(학급 `game` 권한).
- **입력**: `game_id`, `class_id`, `event_type`, `details`, `sequence`, `student_id` (선택).
- **동작**: `gameActivityLogs`에 서버 검증된 게임 활동 이력 기록.

#### 29. `game-reflection-assign` (POST)
- **권한**: 학급 `assign` 권한을 가진 교사.
- **입력**: `class_id`, `game_id`, `title`, `prompt`.
- **동작**: '생각 한 스푼' 게임 연계 성찰 과제 및 루브릭 자동 생성 및 학급 배정.
- **반환**: `{"status": "assigned", "assignment_id": aid, "problem_id": pid}`

#### 30. `ai-promise` (GET), `ai-promise-save` (POST), `ai-promise-ack` (POST)
- **`ai-promise`**: 학급별 AI 사용 약속 규칙 조회 (미설정 시 기본 4대 약속 반환). 학생 조회 시 본인의 확인(`acknowledged`) 여부 포함.
- **`ai-promise-save`**: 담당 교사가 학급별 약속 규칙(최대 300자 목록) 저장.
- **`ai-promise-ack`**: 학생이 소속 학급의 AI 사용 약속을 확인·서약(`acknowledged_at` 기록).

---

### D. 학생 지원·동료 피드백

#### 31. `support-profile` (GET) & `support-profile-save` (POST)
- **권한**:
  - 교사: 담당 학급의 활성 학생에 대해 설정 및 조회.
  - 학생: 본인의 지원 프로필만 조회 가능 (타인 조회 시 403).
- **임상 진단명 차단**:
  - `save` 시 `adhd`, `자폐`, `장애`, `난독`, `우울`, `진단`, `disorder`, `syndrome`, `deficit` 등 의학적/임상적 진단명 입력 시 400 `CLINICAL_LABEL_FORBIDDEN`으로 즉시 거부.
- **항목**: 선호 응답 방식(`text`, `drawing`, `mixed`, `voice_alternative`), 개별 마감 기한(`extended_due_at`), 승인된 힌트, TTS 및 사전 도구 지원 여부.
- **연결 안내**: 개별 연장 기한은 답안 제출 마감 검사 경로와의 연결이 필요함(결과 문서 제안).

#### 32. `voice-feedback` (GET) & `voice-feedback-save` (POST)
- **권한**:
  - 교사: `grade` 권한 보유 시 등록.
  - 학생: 본인에게 공개된 음성 피드백만 조회 가능 (타인 조회 시 403).
- **필수 요건**:
  - 접근성 보장을 위한 **대체 텍스트(`text_alternative`) 필수 입력** (누락 시 400 거부).
- **오디오 연동**: Base64 오디오 데이터 전달 시 `EvaluationMaterialsService.upload_answer_media`와 호환되는 비공개 미디어로 연동.

#### 33. 동료 피드백 6종 액션
- **`peer-pairs-assign` (POST)**:
  - 담당 교사가 학급 내 2인 이상 활성 학생을 대상으로 1:1 라운드로빈 또는 지정 짝 매칭.
  - 익명성 보호를 위해 12종의 감성적 가명 닉네임(`반짝별`, `달빛숲`, `푸른솔` 등 `DEFAULT_PEER_ALIASES`) 자동 배정.
- **`peer-review-task` (GET)**:
  - 배정된 학생이 동료 답안을 열람.
  - 피평가 학생의 이름은 `"동료 학생"`으로 철저히 마스킹되어 열람됨.
- **`peer-review-submit` (POST)**:
  - 학생이 피드백 및 칭찬 한마디 작성 제출.
  - 제출 시 상태는 즉시 피평가자에게 공개되지 않고 교사 검토 대기(`status = "pending_review"`)로 전이.
- **`peer-reviews-teacher` (GET)**:
  - 교사가 학급 내 제출된 동료 피드백 목록을 실제 작성자/대상자 실명과 함께 전수 검토.
- **`peer-review-moderate` (POST)**:
  - 교사가 검토 후 승인(`approve`), 반려(`reject`), 우수 사례 지정(`mark_exemplary`) 처리 및 지도 메모 등록.
- **`peer-reviews-received` (GET)**:
  - 학생이 본인 답안에 달린 동료 피드백을 열람.
  - **오직 교사가 승인(`approved`)한 피드백만 반환**되며, 작성자 실명은 가명 닉네임(`reviewer_alias`)으로만 노출.
- **`peer-review-report` (POST)**:
  - 학생이 부적절한 내용이 포함된 피드백을 수신한 경우 즉시 신고.
  - 신고 즉시 상태가 `'reported'`로 전이되어 피평가 학생의 화면에서 즉시 비공개 격리 처리됨.

---

## 4. 신규 컬렉션 및 Firestore 인덱스 명세

`LearningExtensionsService`에서 관리하는 12개 컬렉션의 스키마와 인덱스 설계입니다:

| 컬렉션명 | 문서 ID 규칙 | 주요 필드 | 필요 단일/복합 인덱스 |
|---|---|---|---|
| `studentOfflineKeys` | `{student_id}` | `student_id`, `encrypted_key`, `key_nonce`, `created_at` | 단일 키 조회 (기본) |
| `privacyRequests` | `{uuid}` | `id`, `user_id`, `teacher_id`, `class_id`, `kind`, `body`, `status`, `response`, `created_at`, `updated_at` | `teacher_id ASC, created_at DESC`<br>`user_id ASC, created_at DESC` |
| `commonFeedbackReceipts` | `{teacher_id}__{request_id}` | `owner_id`, `request_id`, `fingerprint`, `result`, `created_at` | 단일 키 조회 (기본) |
| `scaffoldUsageLogs` | `{uuid}` | `id`, `assignment_id`, `student_id`, `step`, `created_at` | `assignment_id ASC, student_id ASC` |
| `lessonTemplates` | `{uuid}` | `id`, `title`, `grade_band`, `subject`, `overview`, `sessions`, `ai_promise`, `created_by`, `is_builtin`, `created_at` | `created_by ASC, created_at DESC` |
| `classroomAiPromises` | `{class_id}` | `class_id`, `rules`, `updated_at` | 단일 키 조회 (기본) |
| `studentAiAcknowledgments`| `{class_id}__{student_id}` | `class_id`, `student_id`, `acknowledged_at` | 단일 키 조회 (기본) |
| `gameActivityLogs` | `{uuid}` | `id`, `game_id`, `class_id`, `student_id`, `event_type`, `details`, `sequence`, `created_at` | `class_id ASC, student_id ASC, created_at DESC` |
| `supportProfiles` | `{class_id}__{student_id}` | `id`, `class_id`, `student_id`, `preferred_response_mode`, `extended_due_at`, `approved_hint_id`, `tts_enabled`, `dictionary_enabled`, `configured_by`, `updated_at` | `student_id ASC, updated_at DESC` |
| `voiceFeedbacks` | `{uuid}` | `id`, `assignment_id`, `student_id`, `teacher_id`, `media_id`, `text_alternative`, `is_public`, `created_at` | `assignment_id ASC, student_id ASC, is_public ASC, created_at DESC` |
| `peerReviewPairs` | `{assignment_id}__{rev}__{ree}` | `id`, `assignment_id`, `reviewer_id`, `reviewee_id`, `reviewer_alias`, `created_at` | `assignment_id ASC, reviewer_id ASC` |
| `peerReviews` | `pr__{pair_id}` | `id`, `pair_id`, `assignment_id`, `reviewer_id`, `reviewee_id`, `feedback_text`, `praise_text`, `status`, `teacher_comment`, `is_exemplary`, `created_at`, `updated_at`, `report_reason` | `assignment_id ASC, reviewee_id ASC, status ASC, created_at ASC`<br>`assignment_id ASC, status ASC, created_at ASC` |

---

## 5. 오프라인 단위 테스트 실행 결과

`tests/test_firebase_learning_extensions.py`에 구현된 테스트 스위트는 외부 네트워크나 실행 중인 에뮬레이터에 의존하지 않는 독립적인 고충실도 In-Memory Firestore 모의 하네스를 사용하여 100% 오프라인에서 실행됩니다.

### 실행 명령
```powershell
python -B -m unittest discover -s tests -p "test_firebase_learning_extensions*.py" -v
```

### 실행 결과 출력
```text
test_ai_promise_lifecycle (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_ai_promise_lifecycle) ... ok
test_builtin_w32_template_and_rubrics_preserved (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_builtin_w32_template_and_rubrics_preserved) ... ok
test_library_archive_permission_boundary (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_library_archive_permission_boundary) ... ok
test_reflections_summary_and_learning_analysis (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_reflections_summary_and_learning_analysis) ... ok
test_remedial_assign_and_game_reflection_assign (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_remedial_assign_and_game_reflection_assign) ... ok
test_scenario_01_privilege_escalation_and_subject_scope_enforcement (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_scenario_01_privilege_escalation_and_subject_scope_enforcement) ... ok
test_scenario_02_grant_revocation_and_class_archive_boundary (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_scenario_02_grant_revocation_and_class_archive_boundary) ... ok
test_scenario_03_lesson_tokens_expiry_single_use_and_closure (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_scenario_03_lesson_tokens_expiry_single_use_and_closure) ... ok
test_scenario_04_privacy_requests_isolation_and_deletion_safeguard (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_scenario_04_privacy_requests_isolation_and_deletion_safeguard) ... ok
test_scenario_05_compare_leak_prevention_and_statistics_confirmed_sampling (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_scenario_05_compare_leak_prevention_and_statistics_confirmed_sampling) ... ok
test_scenario_06_common_feedback_idempotency_and_collision (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_scenario_06_common_feedback_idempotency_and_collision) ... ok
test_scenario_07_package_tampering_and_import_review_enforcement (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_scenario_07_package_tampering_and_import_review_enforcement) ... ok
test_scenario_08_clinical_term_blocking_and_peer_review_moderation (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_scenario_08_clinical_term_blocking_and_peer_review_moderation) ... ok
test_scenario_09_offline_key_encryption_and_concurrency (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_scenario_09_offline_key_encryption_and_concurrency) ... ok
test_scenario_10_synthetic_fixture_cleanup_and_readback (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_scenario_10_synthetic_fixture_cleanup_and_readback) ... ok
test_template_cloning_and_scaffold_view (test_firebase_learning_extensions.TestFirebaseLearningExtensions.test_template_cloning_and_scaffold_view) ... ok

----------------------------------------------------------------------
Ran 16 tests in 0.011s

OK
```

- **통계**: 총 16개 테스트 실행, **16개 통과 (Passed: 16, Failed: 0, Errors: 0, Skipped: 0)**
- **프롬프트 10개 핵심 시나리오 커버리지**:
  1. 교사 A/B, 학급 간, 학생 A/B 위조·권한상승·교과범위 위반 차단 검증: `test_scenario_01` (통과)
  2. 공동 권한 철회 및 학급 보관 후 즉시 차단 검증: `test_scenario_02` (통과)
  3. 수업 토큰 만료, 재사용, 종료 후 입장 거부 검증: `test_scenario_03` (통과)
  4. 개인정보 요청 격리 및 영구 삭제 안전장치(409) 검증: `test_scenario_04` (통과)
  5. compare/statistics 비공개 결과 누출 방지 및 확정본 샘플링 검증: `test_scenario_05` (통과)
  6. 공통 피드백 멱등성 및 변경 재전송 충돌(409) 검증: `test_scenario_06` (통과)
  7. 패키지 변조/XSS 거부 및 검토 필수(400) 검증: `test_scenario_07` (통과)
  8. 지원 프로필 임상어 차단 및 동료 피드백 교사 승인/신고 격리 검증: `test_scenario_08` (통과)
  9. 오프라인 키 동시 생성/재조회 동일 키 유지 및 암호화 보존 검증: `test_scenario_09` (통과)
  10. 합성 픽스처 정확한 ID 삭제 및 read-back 확인 검증: `test_scenario_10` (통과)

---

## 6. 미실행 검사 및 사유

공통 계약(`INTEGRATION_CONTRACT.md`) 규정에 따라 아래 항목은 실행하지 않았으며, Codex 통합 단계에서 순차 검증하도록 인계합니다:

1. **실제 Firebase Local Emulator 포트 기동 검사**:
   - 사유: 다른 담당자와의 포트 충돌 및 Emulator 중복 기동 방지 규칙에 따라, 로컬 Emulator 구동은 Codex가 일괄 실행하도록 위임함.
2. **실제 Firebase/GCP 클라우드 배포 및 접속 검사**:
   - 사유: 운영 프로젝트 자원 변경 금지 및 배포 권한 제약 규칙 준수.
3. **35명 실물 기기/학교망 성능/브라우저 E2E 검사**:
   - 사유: 오프라인 단위 테스트 단계 범위를 초과하는 합성 환경 시험이므로 통과로 세지 않음.

---

## 7. 부모 API 서버 및 기존 서비스 연결 패치 제안 (Codex 인계용)

Codex가 공통 라우터(`cloud/api_server.py`)에 `LearningExtensionsService`를 연결할 때 적용할 패치 제안입니다:

### 1) `cloud/api_server.py` 서비스 주입 및 라우트 등록 패치 제안

```python
# cloud/api_server.py 의 handler_for() 내부

# 1. 서비스 인스턴스 팩토리 추가
learning_extensions_service = None

def learning_extensions():
    nonlocal learning_extensions_service
    if learning_extensions_service is None:
        with identity_lock:
            if learning_extensions_service is None:
                from .learning_extensions import LearningExtensionsService
                learning_extensions_service = LearningExtensionsService(
                    identity(),
                    assessment_data(),
                    evaluation_materials(),
                    curriculum_data(),
                    classroom_data()
                )
    return learning_extensions_service

# 2. Handler 클래스 내부에 learning_extensions_route 추가
def learning_extensions_route(self, path):
    from .learning_extensions import READ_ACTIONS, WRITE_ACTIONS
    prefix = "/api/essay/"
    if not path.startswith(prefix):
        return False
    action = path[len(prefix):]

    if self.command in {"GET", "HEAD"} and action in READ_ACTIONS:
        try:
            actor = identity().session(self.cookie_value())
            parsed = urllib.parse.urlsplit(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            result = learning_extensions().read(actor, action, query)
            self.send_json(200, result)
        except Exception as error:
            self.identity_error(error)
        return True

    if self.command == "POST" and action in WRITE_ACTIONS:
        if self.headers.get("Origin", "") != settings.public_origin:
            self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
            return True
        payload = self.read_json(256 * 1024)
        if payload is None:
            return True
        try:
            actor = identity().session(self.cookie_value())
            result = learning_extensions().write(actor, action, payload)
            self.send_json(200, result)
        except Exception as error:
            self.identity_error(error)
        return True

    return False

# 3. Handler.do_GET / do_POST 에서 learning_extensions_route(path) 호출 추가
# (classroom_route, assessment_route 다음에 위치 권장)
```

### 2) `cloud/firestore.indexes.json` 인덱스 추가 제안

```json
{
  "indexes": [
    {
      "collectionGroup": "privacyRequests",
      "queryScope": "COLLECTION",
      "fields": [
        { "fieldPath": "teacher_id", "order": "ASCENDING" },
        { "fieldPath": "created_at", "order": "DESCENDING" }
      ]
    },
    {
      "collectionGroup": "privacyRequests",
      "queryScope": "COLLECTION",
      "fields": [
        { "fieldPath": "user_id", "order": "ASCENDING" },
        { "fieldPath": "created_at", "order": "DESCENDING" }
      ]
    },
    {
      "collectionGroup": "peerReviews",
      "queryScope": "COLLECTION",
      "fields": [
        { "fieldPath": "assignment_id", "order": "ASCENDING" },
        { "fieldPath": "reviewee_id", "order": "ASCENDING" },
        { "fieldPath": "status", "order": "ASCENDING" },
        { "fieldPath": "created_at", "order": "ASCENDING" }
      ]
    }
  ]
}
```

---

## 8. 남은 문제 및 Codex 전달 사항

1. **답안 마감 시간 검증 연동**:
   - `support-profile-save`로 저장되는 학생별 개별 연장 기한(`extended_due_at`)은 현재 `supportProfiles` 문서에 안전하게 보관되고 있습니다.
   - 학생의 실제 답안 제출 시(`AssessmentDataService.save_answer` 또는 `submit_revision`), 해당 학생의 개별 연장 기한이 존재하는지 조회하여 기본 과제 마감일 대신 연장 기한을 적용하는 후속 연결이 `AssessmentDataService` 측에 권장됩니다.
2. **오프라인 키 HTTPS 강제**:
   - `offline-key` 서비스 메서드는 학생 인증 및 데이터 보호를 보장합니다. 부모 HTTP 핸들러(`Handler.learning_extensions_route`) 연결 시 레거시와 동일하게 HTTPS 또는 로컬호스트 검사(`secure_request(handler)`)를 추가해 주시기 바랍니다.
3. **통합 에뮬레이터 회귀 시험**:
   - Antigravity 구현 모듈(`cloud/learning_extensions.py`)과 단위 테스트(`tests/test_firebase_learning_extensions.py`)는 완전 독립적으로 검증되었으므로, 오픈코어의 백업 모듈과 함께 Codex의 통합 빌드 및 에뮬레이터 일괄 회귀 테스트를 진행할 수 있습니다.
