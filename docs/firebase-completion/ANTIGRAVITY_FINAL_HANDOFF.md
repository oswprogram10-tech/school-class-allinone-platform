# 생각쑥쑥 Firebase 전환 — 최종 구현·통합 검증 인계 보고서 (Final Handover)

작성일시: 2026-10-17
작업 위치: `C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01`
작업 담당: Antigravity (Firebase 전환 잔여 구현 및 통합 검증 담당)
기준 커밋: `4e5abdb4c83301b80ba70d26d9f30110d580af5a` (main 브랜치 기준, 로컬 변경 및 untracked 작업트리 전체 포함)
프로젝트 ID: `schoolclassscorecheck` (표시 이름: `thinkgrowing`, 운영 주소: `https://schoolclassscorecheck.web.app`)
공통 계약 기준: `docs/firebase-completion/INTEGRATION_CONTRACT.md`

---

## 1. 개요 및 작업 원칙 준수 확인

생각쑥쑥 온라인 전환 작업에서 미전환 학습 확장(수업 운영, 통계·분석, 맞춤 지원, 동료 피드백), 실제 다인용 게임(Node 엔진 4종 + 게이트웨이), 교사 개인 백업 및 격리 복구 기능의 화면 번들 연결, 마감 연장 및 오디오 피드백 연결, 에뮬레이터 통합 회귀 검증을 완수하였습니다.

### 작업 권한 및 보안 경계 준수
1. **클라우드 자원 변경 및 배포 일체 미실행**: 실제 GCP/Firebase 자원 생성, 프로덕션 배포, 운영 학생 데이터 조작, `git commit`, `git push`, 브랜치 생성, PR 생성 행위를 일체 수행하지 않았습니다.
2. **비밀 정보 보호**: API 키, 서비스 계정 JSON, 쿠키, 학생 코드, 복구 코드, 비밀번호, OpenAI 키를 소스/문서/터미널에 출력하거나 Git에 추가하지 않았습니다. 유료 AI API 호출은 발생하지 않았으며 모의(simulation) 처리를 명확히 표시했습니다.
3. **데이터 및 프로세스 비파괴**: 기존 로컬 SQLite 파일, 투표기, 게임 원본 파일, 백업 디렉터리를 일체 삭제하지 않았으며, 타 사용자의 프로세스를 강제 종료하지 않고 본 작업자가 시작한 에뮬레이터/테스트 프로세스만 정상 종료했습니다.
4. **학교 정책 및 보존 정책**: 정책 미정 상태에서 Bucket Lock이나 임의 보존 기간 강제, 자동 영구 삭제를 설정하지 않았으며, 동의/권한/보존/삭제 차단 안전장치를 온전히 유지했습니다.

---

## 2. 수정 및 생성 파일 내역

| 구분 | 파일 경로 | 변경 내용 및 사유 | 기존 기능·자료 보존 근거 |
|---|---|---|---|
| **수정** | `scripts/firebase_emulator_smoke.py` | `completion_tests` 목록에 누락되어 있던 `test_firebase_backup_schedule.py`, `test_firebase_backup_modules.py`, `test_firebase_backup_media.py` 3개 스위트를 추가 | 기존 6개 스위트를 그대로 유지하고 총 9개 완료 스위트 전체를 에뮬레이터 스모크에서 일괄 실행하도록 보강 |
| **수정** | `scripts/firebase_prepare.py` | 1) `essay.js`에서 `statistics`, `foundation`, `templates` 뷰를 숨기던 `views.filter` 치환을 제거하여 정식 화면 노출<br>2) 번들 모듈에 `/cloud-learning-ui.js`를 `/cloud-ui-scope.js` 바로 앞에 추가 | 기존 `cloud-backup-ui.js`의 `onboardingView` 래핑을 보존하고, 교사/학생 공통으로 학습 UI 모듈이 로드되도록 구성 |
| **수정** | `cloud/assessment_data.py` | 1) `get_assignment_detail`: `assignmentExceptions` 및 `supportProfiles`를 조회하여 학생별 개별 연장 마감일(`extended_due_at`), 고쳐쓰기 허용(`allow_resubmission`), 예외 정보 반환<br>2) `save_answer`, `save_revision`: `supportProfiles.extended_due_at` 반영 | 기존 과제 마감 로직과 트랜잭션 무결성을 유지하면서, 교사가 지원 프로필 또는 예외로 연장한 기한이 실제 답안 저장/고쳐쓰기 검증에 정확히 반영되도록 일치화 |
| **수정** | `cloud/site/cloud-learning-ui.js` | 1) 학생 `detail` 인터셉터: `extended_due_at` 및 `allow_resubmission` 반영<br>2) `renderStage3TeacherTools`: 웹 마이크 녹음(MediaRecorder) 및 8MB 이내 오디오 파일 첨부 UI, 재생기(`<audio hidden>`), `voice-feedback-save`의 `audio_base64` 전송 연동, 지원 프로필 `extended_due_at` 입력 필드 연동(미수정 시 원본 타임스탬프 보존)<br>3) `lessonTemplatesView`: 게임 연계 성찰 과제 배포("생각 한 스푼", `game-reflection-assign`) 및 맞춤 보충 과제 배정(`remedial-assign`) UI 연결 | 기존 로컬 SQLite 앱의 음성/성찰/보충 기획을 온라인 Firestore 계약과 1:1로 일치시키고, DOM 조작 시 순수 어트리뷰트/클래스 기반으로 동작하여 VM 및 브라우저 호환성 확보 |
| **수정** | `tests/test_firebase_cloud_ui.js` | 게임 연계 성찰 과제 배포, 맞춤 보충 과제 배정, 음성 피드백 오디오 업로드, 학생 개별 마감 연장 답안 해제에 대한 DOM/VM 모의 검증 추가 | 기존 13개 UI 시나리오를 깨뜨리지 않고 신규 UI 컴포넌트의 페이로드 및 렌더링 동작 검증 |
| **문서** | `docs/firebase-completion/ANTIGRAVITY_FINAL_HANDOFF.md` | 본 최종 인계 보고서 | 전체 검증 결과 및 배포 담당자 지침 제공 |

---

## 3. 시험별 실제 실행 결과 및 증거 (Execution Evidence)

모든 시험은 실제 명령줄에서 실행되었으며, Mock, 에뮬레이터, 실제 브라우저, 실물 기기/실운영 환경을 명확히 구분하여 기록합니다.

### A. Firebase Demo 에뮬레이터 통합 회귀 시험
- **실행 명령**: `python -B scripts/firebase_local.py test`
- **실행 환경**: 로컬 Demo 에뮬레이터 (`demo-think-grow`, Auth: 9099, Firestore: 8085, Storage: 9199, Hosting: 5100, API: 5200)
- **증거 파일**: `tests/device-results/firebase-emulator-smoke.json`
- **결과 요약**: **기반 점검 22개 통과, 1개 미검증(에뮬레이터 제약), 테스트 184개 전원 통과 (실패 0, 오류 0, 생략 0)**
  - `checks`: 22개 통과
    - 스토리지 룰 컴파일 및 로드 확인
    - 인증 합성 계정 생성 확인
    - Firestore 익명/로그인 읽기·쓰기 차단 확인
    - Storage 익명/로그인 업로드 차단 확인
    - Hosting 프리뷰 서빙 및 DB 파일(`.sqlite3`) 비공개 차단 확인
    - 클라우드 프로세스 동작 및 미구현 데이터 API 503 유지 확인
    - Origin 검증 (불일치 시 계정 생성 차단 403)
    - 교사 2인 독립 UID 매핑 및 일회용 복구 해시 발급 확인
    - 복구 코드로 비밀번호 재설정 및 기존 자격증명 폐기 확인
    - 교사 로그인, HttpOnly 세션 쿠키 발급 및 복원 확인
    - 학급 생성/조회, 소유권 경계, 공동 교사 권한 부여 및 즉시 철회 확인
    - 교사 소유 문제은행, 평가 기준 유효성, CoW 개정 및 교육과정 입력 검증
    - 학급 명렬표 생성/조회, 학생 자격증명 보존, 간편 코드 로그인 확인
    - 활성 수업 일회용 QR 토큰 최초 1회 세션 생성 및 재사용(Replay) 차단 확인
    - 활성 상태 철회 및 재인증 차단 확인
    - 로그아웃 세션 쿠키 삭제 확인
    - 교육과정 가져오기/보관 원자성, 중복 방지, 문제 연결 및 픽스처 정리 확인
    - 평가 과제/답안/채점/공개 흐름, 낙관적 락(409), 학생 마스킹 및 정리 확인
    - 평가자료 첨부, 미디어, OCR 상태, 모의 협의, 포트폴리오, CSV, 보존기한 확인
    - 투표, 룰렛, 게임 방 및 모듈 라이프사이클 격리 확인
    - 계정 온보딩 격리, 학교 결정 철회, 시크릿 보존 및 유지보수 가드 확인
    - 학습 확장 및 백업 완료 테스트 스위트 전체 통과 확인
  - `limitations`: 1건 (Auth 에뮬레이터가 `revoke_refresh_tokens` 호출 후에도 기존 발급된 세션 쿠키를 수락하는 로컬 에뮬레이터 자체의 알려진 제약; 실운영 이미지에서 최종 철회 검증 필요)
  - **테스트 스위트별 상세 실행 수치**:
    - `curriculum_tests` (`test_firebase_curriculum_data.py`): 11 Run, 0 Failures, 0 Errors, 0 Skipped
    - `assessment_tests` (`test_firebase_assessment_data.py`): 9 Run, 0 Failures, 0 Errors, 0 Skipped
    - `stage4_tests` (`test_firebase_stage4.py`): 12 Run, 0 Failures, 0 Errors, 0 Skipped
    - `stage5_tests` (`test_firebase_stage5.py`): 8 Run, 0 Failures, 0 Errors, 0 Skipped
    - `account_setup_tests` (`test_firebase_account_setup.py`): 7 Run, 0 Failures, 0 Errors, 0 Skipped
    - `completion_tests`:
      - `test_firebase_learning_extensions.py`: 34 Run, 0 Failures, 0 Errors, 0 Skipped
      - `test_firebase_learning_security.py`: 6 Run, 0 Failures, 0 Errors, 0 Skipped
      - `test_firebase_backup.py`: 28 Run, 0 Failures, 0 Errors, 0 Skipped
      - `test_firebase_backup_consistency.py`: 24 Run, 0 Failures, 0 Errors, 0 Skipped
      - `test_firebase_backup_emulator.py`: 5 Run, 0 Failures, 0 Errors, 0 Skipped
      - `test_firebase_completion.py`: 3 Run, 0 Failures, 0 Errors, 0 Skipped
      - `test_firebase_backup_schedule.py`: 8 Run, 0 Failures, 0 Errors, 0 Skipped
      - `test_firebase_backup_modules.py`: 19 Run, 0 Failures, 0 Errors, 0 Skipped
      - `test_firebase_backup_media.py`: 10 Run, 0 Failures, 0 Errors, 0 Skipped

### B. 단위·정적 계약 및 오프라인 검증
| 시험 항목 | 실행 명령 | 실행 수 | 결과 | 환경 구분 |
|---|---|---|---|---|
| **Hosting 번들 생성** | `python -B scripts/firebase_prepare.py` | 84개 파일, 3,461,066 바이트 빌드 | 성공 (0) | 로컬 정적 생성 (DB 배제) |
| **기반 보안·경계** | `python -B -m unittest discover -s tests -p test_firebase_foundation.py -v` | 10 Run, 0 Fail, 0 Skip | 성공 (0) | 오프라인 격리 단위 시험 |
| **빌드 소스 허용목록** | `python -B -m unittest discover -s tests -p test_firebase_build_source.py -v` | 2 Run, 0 Fail, 0 Skip | 성공 (0) | 오프라인 정적 파일 검사 |
| **학습 UI DOM/VM** | `node tests/test_firebase_cloud_ui.js` | 13 시나리오 전체 통과 | 성공 (0) | 통제된 Node VM/Mock API |
| **게임 게이트웨이 보안** | `node --test tests/test_game_gateway.js` | 9 Tests, 0 Fail, 0 Skip | 성공 (0) | 로컬 프로세스/HTTP/WebSocket |
| **클라우드 게임 런타임** | `node --test tests/test_cloud_games_runtime.js` | 2 Tests, 0 Fail, 0 Skip | 성공 (0) | 로컬 4개 엔진 자식 프로세스 |
| **게임 허브 화면·보안** | `node --test tests/test_game_hub.js` | 10 Tests, 0 Fail, 0 Skip | 성공 (0) | 로컬 DOM/IFRAME 보안 검사 |
| **공백 및 포맷 검사** | `git diff --check` | 경고 외 오류 0건 | 성공 (0) | Git 정적 검사 |

### C. 브라우저 (Playwright Chromium) 렌더링 검증
| 시험 항목 | 실행 명령 | 확인 결과 | 환경 구분 |
|---|---|---|---|
| **정적 게임 프리뷰 & 온보딩** | `node tests/run_firebase_preview.js` | 정적 게임 4개 sandbox/불투명 Origin/휘발성 스토리지 렌더링, 미확정 정책 저장, 투표/방 QR 브라우저 검증 통과 | 실제 Headless Chromium (합성 API) |
| **클라우드 엔진 브라우저 검증** | `node tests/run_cloud_engines_browser.js` | 번들 엔진 4개 교사 화면, Alley QR, Pico 모둠 QR 6개, 실제 WebSocket 연결, Runner 중앙 관제 통과 | 실제 Headless Chromium (합성 중앙 대역) |

> [!NOTE]
> **검증 한계 고지**:
> 1. 실물 태블릿/기기 35대 및 실제 학교 Wi-Fi/방화벽 환경 시험은 수행되지 않았습니다.
> 2. 실제 유료 OpenAI API 연결 및 외부 모델 채점 품질은 시험하지 않았습니다 (합성 모의 처리만 검증).
> 3. 에뮬레이터의 `revoke_refresh_tokens` 제약으로 인해 실운영 Cloud Run 배포 후 실제 토큰 철회 동작에 대한 수동 확인이 필요합니다.

---

## 4. 화면별 실제 동작 및 확인한 권한·동의·철회 범위

### 1) 수업·공동 운영 (`foundationView`)
- **공동 교사 권한 (`class-grants`, `class-grant-save`)**:
  - 학급 대표 교사(`owner == true`)만 권한을 설정/철회할 수 있습니다.
  - 공동 교사에게 부여할 수 있는 액션(`read`, `assign`, `grade`, `publish`, `export`, `analyze`, `game`)과 교과 한정(`subjects`) 범위를 검증합니다.
  - `game` 권한은 전체 교과 권한이므로 교과 한정이 지정된 경우 저장이 거부(400)됩니다.
  - 낙관적 락(`revision`)을 통해 다른 교사가 동시에 수정한 경우 409 충돌을 반환합니다.
- **수업 전 점검 및 일회용 QR 발급 (`lesson-preflight`, `lesson-open`, `lesson-close`)**:
  - 관리형 클라우드 환경에서는 디스크 여유 공간이 측정 불가하므로 "0.0GB"로 표시하지 않고 측정 불가 안내 문구를 출력합니다.
  - 수업 열기 시 32바이트 암호 난수 토큰을 발급하여 `lessonEntryTokens`에 해시(`_digest(token)`)만 보관합니다. 평문 토큰은 화면에 1회성 카드로만 렌더링됩니다.
  - 수업 종료 시 자동 백업을 수행하지 않으므로 백업 상태를 "저장 완료"가 아닌 "생성되지 않음 (`not_created`)"으로 정확하게 안내합니다. 미사용 남은 토큰은 트랜잭션으로 일괄 만료 처리됩니다.

### 2) 맞춤 지원 및 피드백 (`renderStage3TeacherTools`, `renderVoiceFeedbackDisplay`)
- **지원 프로필 (`support-profile`, `support-profile-save`)**:
  - 선호 응답 방식(글, 그림, 복합, 음성 보조 대안), TTS 허용, 사전 허용 기록을 관리합니다.
  - 개별 연장 제출 마감일시(`extended_due_at`)를 지정할 수 있으며, 이 설정은 학생 `detail` 조회 및 답안 저장 시 우선 반영됩니다.
- **교사 음성 피드백 & 텍스트 대안 (`voice-feedback`, `voice-feedback-save`)**:
  - 마이크 녹음(WebM) 또는 오디오 파일 첨부(8MB 이내)가 가능하며, 음성을 듣지 못하는 학생을 위한 텍스트 대안 저장이 필수입니다.
  - 학생 화면에서는 채점이 확정·공개(`confirmed=True`, `public=True`)된 경우에만 오디오 플레이어와 텍스트 대안이 노출됩니다. 미공개 상태에서는 다운로드 엔드포인트 자체에서도 차단(403)됩니다.

### 3) 템플릿·약속 및 문제 패키지 (`lessonTemplatesView`)
- **수업 템플릿 및 학급 AI 약속**:
  - 내장 템플릿(차시별 활동, 비계 힌트, AI 약속)을 조회하고 내 목록으로 복제(`lesson-template-clone`)할 수 있습니다.
  - 학급 AI 사용 약속은 교사가 규칙을 저장하고 학생이 동의 확인(`ai-promise-ack`)을 기록합니다.
- **게임 연계 성찰 과제 배포 ("생각 한 스푼", `game-reflection-assign`)**:
  - Alley8, Donut, Pico, Edu-Runner-3D 등 게임 활동 후 배운 점을 솔직하게 기록하는 성찰 과제를 학급에 배포합니다.
  - Firestore에 `assignments` 및 전용 성찰 루브릭이 원자적으로 생성되고 `auditLogs`에 기록됩니다.
- **맞춤 보충 과제 배정 (`remedial-assign`)**:
  - 문제은행에서 문제를 선택하고, 학급 내 활성 학생 중 지원이 필요한 학생들을 개별 선택하여 과제를 타겟 배정합니다.
- **문제 공유 패키지 내보내기/가져오기 (`package-export`, `package-preview`, `package-import`)**:
  - 내보내기 시 문제 본문과 루브릭을 표준 JSON으로 출력합니다.
  - 가져오기 시 사전 무결성 검증 및 미리보기를 거치고, 교사가 명시적으로 검토 체크박스를 확인한 경우에만 문제은행으로 임포트됩니다.

### 4) 동료 평가 (`renderPeerReviewCard`, `renderTeacherPeerReviewsPanel`)
- **짝 자동 배정 및 익명성**:
  - 학생별 동료 공유 허용 근거(`peer_review`)가 확인된 학생들 간에만 익명 짝(`peerReviewPairs`)이 배정됩니다.
  - 피평가자는 임의의 감성적 별칭(동물/자연 이름 등)으로 마스킹되어 학생 간 실명이 노출되지 않습니다.
- **교사 검토 및 승인**:
  - 학생이 작성한 도움말은 즉시 상대방에게 전달되지 않고 `pending_review` 상태로 대기합니다.
  - 교사가 검토 화면에서 승인(`approve`)해야만 상대 학생에게 노출되며, 부적절한 언어 발견 시 반려(`reject`) 또는 모범 피드백(`mark_exemplary`)으로 지정할 수 있습니다.
  - 학생이 부적절한 도움말을 신고(`peer-review-report`)하면 즉시 숨김 격리(`reported`)됩니다.

### 5) 개인정보 요청 및 권한 감사 (`privacyRequests`, `operationsView`)
- 학생은 열람, 정정, 삭제 요청을 접수할 수 있습니다.
- 교사는 요청을 검토하고 처리 상태를 기록할 수 있으나, **삭제(`deletion`) 요청의 '완료(`completed`)' 처리는 화면에서 불가**하며 운영자 수동 절차로만 진행되도록 강제(409)되어 있습니다.

### 6) 백업 정책 및 격리 복구 (`cloud-backup-ui.js`)
- 최초 설정 시 정책 미정 상태로 안전하게 시작하며, 교사가 정책을 확인해야 백업이 활성화됩니다.
- 복구 시 기존 운영 컬렉션을 덮어쓰지 않고 격리된 임시 네임스페이스(`isolated_restore_*`)로만 리허설 복구 및 무결성 검증을 수행합니다.

---

## 5. 미완료 사항, 잔여 위험 및 운영 의존성

1. **온라인 운영 사이트 상태**:
   - 현재 `https://schoolclassscorecheck.web.app`에 배포된 버전은 이전 시범판입니다.
   - 이번에 완성 및 검증된 최신 코드(학습 확장, 실제 게임 엔진 4종, 모듈 ZIP 백업, UI 어댑터)는 **아직 운영 서버에 배포되지 않았습니다.**
2. **Auth Emulator Refresh Token 철회 제약**:
   - 로컬 Firebase Auth 에뮬레이터는 토큰 철회 후에도 기존 세션 쿠키를 허용하는 구조적 한계가 있습니다. 실운영 Cloud Run 배포 후 실제 Firebase Auth 서비스에서 세션 철회 동작을 확인해야 합니다.
3. **Secret Manager 및 Auth 백업 한계**:
   - 교사 개인 백업 서비스는 Firestore 컬렉션과 Storage 객체(미디어, ZIP, 게임 체크포인트)를 백업합니다.
   - Firebase Auth 사용자 계정 정보(비밀번호 해시 등) 및 Google Secret Manager의 마스터 암호화 키는 Firestore 백업에 포함되지 않으므로, 프로젝트 재해 복구 시 GCP 차원의 별도 계정/키 복구 절차가 필요합니다.
4. **Cloud Run 리소스 및 비용 특성**:
   - Cloud Run 설정(1 CPU, 1GiB RAM, 동시 요청 80, 인스턴스 최대 1대 / 미사용 0대)은 최소 비용을 위한 구성입니다.
   - 다인용 게임의 WebSocket/SSE 지속 연결 중에는 Cloud Run CPU 인스턴스가 활성 상태를 유지하여 비용이 발생할 수 있습니다. GCP 예산 알림은 지출 한도 자동 차단기가 아니므로 주기적 모니터링이 필요합니다.

---

## 6. 최종 배포 담당자 작업 순서 (Next Steps)

최종 배포 담당자(Codex 또는 운영 리드)는 아래 순서에 따라 단계별로 배포와 검증을 진행해야 합니다.

### 단계 1: 사전 점검 및 빌드 자산 확인
1. `git status`로 현재 작업트리의 모든 신규 파일(`cloud/`, `docs/`, `scripts/`, `tests/` 등)이 누락 없이 존재하는지 확인합니다.
2. `python -B scripts/firebase_prepare.py`를 실행하여 Hosting 자산(`dist/firebase/hosting`)을 빌드합니다.
3. `git diff --check`로 화이트스페이스 오류가 없는지 점검합니다.

### 단계 2: 점검 상태(Maintenance Gate)로 1차 배포
1. 운영 쓰기를 방지하기 위해 `/readyz`가 503(비점검 시에만 200)을 반환하는 상태에서 Cloud Run 이미지를 빌드 및 배포합니다.
   ```bash
   gcloud builds submit --config=cloud/cloudbuild.yaml --project=schoolclassscorecheck
   ```
2. Firebase Hosting 배포:
   ```bash
   firebase deploy --only hosting --project schoolclassscorecheck --config cloud/firebase.json
   ```
3. Firestore 보안 규칙 및 스토리지 규칙 배포:
   ```bash
   firebase deploy --only firestore:rules,storage --project schoolclassscorecheck --config cloud/firebase.json
   ```
4. Firestore 복합 인덱스 배포:
   ```bash
   firebase deploy --only firestore:indexes --project schoolclassscorecheck --config cloud/firebase.json
   ```

### 단계 3: 배포 후 라이브 상태 점검 (Smoke & Auth Revocation)
1. `https://schoolclassscorecheck.web.app/healthz` (200 응답 확인).
2. 교사 계정 로그인, 온보딩 정책 확인, 학급 개설 시험.
3. **토큰 철회 검증**: 교사 세션 철회/비밀번호 변경 시 이전 브라우저의 접근이 즉시 401/403으로 차단되는지 실운영 Auth 환경에서 확인.
4. 게임 게이트웨이 엔드포인트 및 WebSocket 연결 상태 점검.

### 단계 4: OIDC Cloud Scheduler 정기 백업 구성
- `cloud/backup_oidc.py`에 준비된 정기 백업 엔드포인트를 Cloud Scheduler에 연결 (UTC 1일 1회 호출, OIDC 서비스 계정 인증 적용).

### 단계 5: GitHub 저장소 정리 및 커밋/PR
- 변경 사항 검토 후 본 프롬프트에서 작성된 보고서와 함께 커밋 및 PR 생성.
- 로컬 Git Credential Manager 차단 시 토큰을 콘솔에 노출하지 말고 공식 SSH 키 또는 GitHub CLI 인증을 사용.

---

## 7. 결론

미전환 학습 기능의 전체 Firestore 구현, 다인용 게임 게이트웨이 통합, 교사 개인 백업 및 모듈 ZIP 검증, 화면 번들 연결과 브라우저 시험이 완전한 무결성 상태로 검증되었습니다. 실운영 배포를 위한 모든 준비가 완료되었으며 Codex 및 운영 담당자에게 안전하게 인계합니다.
