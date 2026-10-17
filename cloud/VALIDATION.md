# Firebase 실행 기반 검증 결과

## 2026-10-17 최초 설정·실배포 작업 추가 결과 (이하 과거 결과보다 우선)

- demo 기반 통합 체크 21개 + 교육과정 11 + 서술형 평가 9 + 평가 자료 12 + 투표/게임 8 + 계정 최초 설정 7 = **68개 통과**, 실패·오류·건너뜀 0개.
- 재실행 중 교육과정 동시 4요청이 에뮬레이터의 `Transaction lock timeout`으로 503을 반환했다. 고정 크기 잠금으로 동일 요청의 프로세스 내 중복 처리를 묶었으며, 교차 프로세스 중복 방지는 기존 결정적 ID와 Firestore 원자 트랜잭션을 그대로 유지했다. 수정 후 68개를 다시 통과했다. 실패를 제외하거나 테스트를 약화하지 않았다.
- 첫 설정 전 자료 차단, 학교 확인 철회, 승인된 공동 교사도 학급 소유자의 철회를 우회하지 못함, 임시 저장·버전 충돌·Origin 경계·AI 키 비노출 및 빈 키 보존을 검사했다.
- Chromium에서 PC/모바일 크기 첫 화면, 정적 게임 4개의 실제 렌더링/불투명 출처 격리, 학교 확인 화면·미정 저장·승인 전 자료 요청 없음, 게임 QR 및 투표 생성 QR/익명 제출 payload를 확인했다. 학교 확인·관제실·투표 UI 검사의 backend는 mock이며 실제 Firebase 통합 검사를 대체하지 않는다.
- **실제 Firebase Auth**에서 고유한 합성 계정으로 세션 쿠키를 발급·검증하고 토큰을 철회한 뒤 거부됨을 확인했다. 임시 Auth 계정은 삭제·부재 재조회했다. 에뮬레이터의 철회 한계는 그대로 기록하되 실제 환경의 별도 증거로 보완했다.
- Cloud Build에서 컨테이너를 빌드했다. Cloud Run·Hosting 최종 연결 및 활성화 결과는 [배포 보고서](DEPLOYMENT_REPORT.md)에 별도 기록한다.
- 이후 실제 Cloud Run 직접/Hosting 경유 가입·로그인·설정 경계 검증과 활성화를 완료했다. 활성화 뒤 API 세션 철회 401 및 공개 사이트 읽기 전용 Chromium 검사도 통과했다. 준비 완료는 온라인 시범 운영 범위이며 전체 기능 동등성을 뜻하지 않는다.
- 실물 기기·학교망·35명 동시 수업·유료 AI 품질·잠금형 정기 백업/복구는 검증하지 않았다. 기존 게임 엔진의 실제 다인용 온라인 플레이도 아직 이전 전이다.

---

## 이전 단계의 검증 이력

확인일: 2026-10-17. 운영 배포 전 단계의 로컬 검증이다.

## 최신 5단계 독립 투표·실시간 게임·모듈 및 전체 회귀 검증

| 검사 | 결과 |
|---|---|
| Auth·Firestore·Storage·Hosting 기반 및 통합 체크 | 20개 통과 (교육과정, 서술형 평가, 4단계 평가 자료, 5단계 독립 투표·룰렛·실시간 게임 룸·모듈 수명주기 및 정리 검증 통과) |
| 교육과정 전용 실제 demo 에뮬레이터 회귀 (`test_firebase_curriculum_data.py`) | 11개 통과, 실패·오류·건너뜀 0개 |
| 서술형 평가 전용 실제 demo 에뮬레이터 회귀 (`test_firebase_assessment_data.py`) | 9개 종합 시나리오 통과 (과제 배정, 묶음 과제, 답안 제출, 낙관적 락, 대리 입력, 채점-공개 분리, 고쳐 쓰기, 성찰, 예외, 재응시 토글 상태 보존, 트랜잭션 롤백 원자성, `assignmentBundles` 정리 검증) |
| 평가 자료 전용 실제 demo 에뮬레이터 회귀 (`test_firebase_stage4.py`) | 12개 통과, 실패·오류·건너뜀 0개 (문제 첨부/다운로드 헤더, 답안 미디어/중복제거/미디어 무결성 교사 권한 격리, OCR kor 가용성 및 전사 초안, 교사 개인 AI 키 암호화·연결점검 및 동의 가드, 다관점 가상 협의, 비용 관측성, 학급 근거자료 등록/철회, 성장 포트폴리오 미평가 표기, 생활기록 초안 기재요령 점검, 수식 인젝션 방어 UTF-8-SIG CSV, 보존 정책/잠금형 버킷 사전 백업/해시 read-back/정리 저널 검증) |
| 독립 투표·룰렛·실시간 게임 룸·모듈 전용 demo 에뮬레이터 회귀 (`test_firebase_stage5.py`) | 8개 종합 시나리오 통과, 실패·오류·건너뜀 0개 (독립 투표 생성/암호학적 참여코드 회전/결과 토글, 비로그인·로그인 익명 투표 및 SHA-256 토큰 해시 트랜잭션 중복 방지, 학생 비공개 마스킹, 6자리 투표코드 5회 실패 시 429 차단, 서버 암호학적 난수 룰렛 스핀 공정성 및 시드 조작 방어, 보존 정책 게이트 및 해시 자동 정리, 게임 룸 수명주기 및 단일 학급 엔진 바인딩 `gameScopes` 격리, 학생 참여목록 `room_code` 원천 제거, 미입장 학생 방 상태 조회 403 `ROOM_NOT_JOINED` 차단 및 입장 학생 대상 `room_code` 마스킹(교사만 PIN 확인), 4자리 PIN 5회 실패 시 Firestore 분산 `rateLimits` 기반 429 차단, 학생 전역 `state_delta` 변조 403 차단 및 본인 `participant_state` 격리 동기화, 재접속 상태 복구, 승인 카탈로그 ZipSlip/위험 확장자 패키지 검사, 정적 모듈 CSP sandbox 웹 서빙, Storage `versions/` 선 업로드 및 검증 후 `content/` 프로모션 방식의 원자적 설치, 버전 업그레이드 시 자동 백업, `versions/{target_version}/` 선 복원 방식의 원자적 롤백 복원, 데이터 미보존 제거 시 Storage 파일 정리, 읽기 전용 공동 교사 투표생성/게임시작 403 차단) |
| Firebase 기반 및 기존 회귀 (`test_firebase_foundation.py`, `test_essay_curriculum.py`, `test_essay_stage2.py`) | 43개 통과 |
| 실제 운영 토큰 철회 | 기존과 동일하게 1개 하위 시나리오 미검증 (에뮬레이터 세션 쿠키 수명 특성) |
| 실제 Cloud Run 이미지 빌드·운영 배포 | 미실행. 이 PC에서 Docker를 사용할 수 없음 |

문제 첨부(2MB, PNG/JPEG/PDF/TXT), 학생 답안 미디어(5MB, SVG 원천 차단, 15MB 학생당 총용량, SHA-256 멱등 중복제거), 미디어 무결성 감사(교사 인증 필수, 소유/권한 학급 범위 엄격 제한), 한글 OCR(Dockerfile 내 tesseract-ocr/tesseract-ocr-kor 패키지 지정, 환경 가용성 점검 및 501 안전 안내, 비파괴 전사 초안), 교사 개인 AI 계정(클라우드 THINKGROW_SECRET_MASTER_KEY 강제, AES-GCM-256 및 teacher_id AAD 바인딩 암호화, 평문 미노출, 연결 점검 분기), 학생 외부 AI 처리 동의(학급 보존 정책 2인 승인 및 학부모 서면 동의 403 가드, class_id 일관 바인딩), 다관점 가상 협의(side-by-side 생성 및 본문 인용구 원문 대조), 관측성 분리(모의/실제 분리), 학급 로컬 근거자료(성취기준/모범답안/학급답안 경계 격리), 성장 포트폴리오(미평가 '미평가' 문자열 표기 및 비공개 관찰 격리), 생활기록 초안(교육부 기재요령 단정적 표현 경고 및 교사 명시적 승인), CSV 내보내기(수식 인젝션 방지 `'` 접두사, UTF-8-SIG BOM), 보존 정책(미설정 시 임의 기본값 제거, 2인 교사 승인, Firebase Auth 비밀번호 재인증, 전용 잠금형 Cloud Storage 버킷에 create-only 사전 백업, 해시 read-back 검증, 미디어 정리 재시도 저널)을 구현했다. Cloud Run의 실제 잠금형 버킷·IAM 구성은 아직 생성·검증하지 않았다.

독립 익명 투표·확률 룰렛 프로그램(1인 1표 기기 토큰 SHA-256 해시 트랜잭션 중복 방지, 비로그인 6자리 코드 투표, 학생 비공개 마스킹, 서버 측 암호학적 난수 강제 룰렛 스핀 및 클라이언트 시드 조작 원천 방지, 보존 정책 게이트 및 만료 해시 자동 정리), 실시간 게임 룸(단일 학급 엔진 바인딩 `gameScopes`, 학생 참여 목록 `room_code` 제거 및 미입장 학생 상태 조회 차단, 입장 학생 대상 PIN 마스킹, Firestore `rateLimits` 기반 분산 시도 제한, 4자리 PIN 룸 입장, 미참여 학생 차단, 학생 전역 상태 변조 원천 차단 및 참가자별 상태 격리 동기화, 재접속 복구), 승인 카탈로그 패키지 검사(ZipSlip 및 위험 확장자 방어), 정적 모듈 CSP sandbox 웹 서빙(`GET /api/games/{id}/content/{subpath}`), Storage `versions/` 선 업로드/검증 후 `content/` 복사 프로모션을 거쳐 Firestore 메타데이터를 갱신하는 원자적 설치, 버전 업그레이드 자동 백업, 백업본 원자적 롤백(`POST /api/games/{id}/rollback`), 모듈 데이터 정리 시 Cloud Storage 정적 파일 영구 삭제, 쓰기 작업 시 `action="vote"`, `action="game"` 검증을 통한 읽기 전용 공동 교사 권한 상승 방지를 완비했다. 기존 SQLite 업무 데이터는 읽거나 변경하지 않았다.

과제 배정(`create_assignment`), 과제 묶음(`create_bundle`), 답안 제출(`save_answer`, `submit_revision`), 대리 입력(`submit_proxy_answer`), 채점(`grade`), 결과 공개(`publish`), 과제 상태 변경(`assignment_state`), 예외 부여(`exception`), 재응시 설정(`retake`), 수정 안내(`save_revision_guidance`), 자기성찰(`submit_self_reflection`)의 모든 다중 문서 변경과 감사 기록(`auditLogs`) 저장을 단일 트랜잭션으로 원자화했다. `retake(allowed=False)` 실행 시 이미 고쳐 쓴 답안(`current_version > 1`)의 `resubmission_complete` 상태를 안전하게 복구하며, 트랜잭션 중간 실패 시 문서와 감사 기록이 어긋나지 않고 전체 롤백된다.

과제 생성 및 묶음 배정 시 출제 문제의 지문·루브릭·학습기준을 불변 스냅샷으로 저장하여 출제 원본이 변경되더라도 기배포 과제의 평가 기준이 유지된다. 학생 조회 시 모범답안·교사메모·루브릭 가이드가 원천 마스킹되며, 채점 결과는 명시적 결과 공개(`publish`) 전까지 학생에게 완전 은닉된다.

상태 API(`/readyz`, `/api/cloud/status`)는 Phase 5 단계와 features 상태를 정확히 반영하며, 운영 준비 상태 `/readyz`는 운영 배포 전 상태이므로 `ready: false` (503)를 유지한다.

교육과정, 서술형 평가, 평가 자료, 5단계 회귀는 자신이 만든 합성 데이터·Auth 계정·Firestore 문서·Storage blob을 모두 삭제하고 read-back 검증(`AssertionError`)을 통과했다. 평가 테스트 정리 루틴의 `assignmentBundles` 누락 문제도 완전히 해결되었다. 이번 검증은 `emulators:exec`로 실행한 일회용 demo 에뮬레이터에서 이뤄졌고 종료 시 에뮬레이터가 닫혔다. 실제 Firebase 프로젝트나 기존 업무 DB·백업은 사용하지 않았다.

`scripts/firebase_local.py test`가 기존 smoke 뒤 교육과정, 서술형 평가, 평가 자료, 5단계 회귀를 자동 실행한다. 네 회귀 묶음에서 테스트가 건너뛰어져도 실패 처리하며, 결과 JSON에 smoke·통합 검사 수와 회귀 테스트 수·실패·오류·건너뜀을 기록한다. 컨테이너 공개 허용 목록에는 `cloud/curriculum_data.py`를 포함했다. 컨테이너 빌드 성공을 주장하는 것은 아니다.

이번 PC에서는 시스템 Python을 바꾸지 않고 `tmp/firebase-runtime/python-packages/`에 `cloud/requirements.txt`의 라이브러리를 설치했다. 이 경로를 사용하는 재현 환경은 다음과 같다. 표준 설치 절차로 SDK를 설치한 PC는 `PYTHONPATH` 지정이 필요 없다.

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = (Resolve-Path 'tmp/firebase-runtime/python-packages').Path
$env:TEMP = (Resolve-Path 'tmp/firebase-runtime/pip-temp').Path
$env:TMP = $env:TEMP
python -B scripts/firebase_local.py test
python -B -c "import sys, unittest; loader = unittest.TestLoader(); suite = unittest.TestSuite(loader.discover('tests', pattern=p) for p in ['test_firebase_foundation.py','test_essay_curriculum.py','test_essay_stage2.py']); result = unittest.TextTestRunner(verbosity=1).run(suite); sys.exit(not result.wasSuccessful())"
```

## 이전 기반 검증 기록 (3C 보완 전)

아래 전체 회귀·브라우저 검사 수는 이전 기반 단계에서 실행한 기록이다. 이번 보완에서는 위 43개 관련 회귀와 실제 에뮬레이터 검증을 실행했다.

| 검사 | 결과 |
|---|---|
| 전체 Python 회귀 | 299개 실행, 298개 통과·1개 선택 실행 항목 건너뜀 |
| 신규 Firebase 기반 Python 검사 | 위 결과에 포함된 9개 통과 |
| 기존 JavaScript 보안·UI·게이트웨이 검사 | 36개 통과 |
| 실제 demo Auth·Firestore·Storage·Hosting 및 인증·명부·문제은행 API | 16개 검사 통과, 세션 토큰 철회 하위 시나리오 1개 미검증: 가입/로그인/복구, 학급·명부 CRUD, 문제 버전·소유자 권한, QR, Origin·쿠키 정책 포함 |
| 실제 Chromium 준비 화면 | 데스크톱·390px 폭 표시 확인 |
| 실제 Chromium 정적 모듈 | 네 게임 표시, 불투명 출처 격리, 메모리 Storage 확인 |
| 기존 PC 실행 환경 | `launch.py --check` 통과 |
| YAML·Git 차이 공백 검사 | 통과 |
| 평가 DB 보존 대조 | 현재 DB와 전환 전 백업의 논리적 SQL 내용 SHA-256 일치 |
| 실제 Cloud Run 이미지 빌드 | 이 PC에 Docker가 없어 미실행. Linux CI 구성을 준비했지만 원격 실행 결과는 아직 없음 |
| 실제 Firebase 프로젝트·학교망·실물 기기 | 미실행 |

건너뛴 항목은 별도 `RUN_CLASSROOM_TLS_INTEGRATION=1` 환경에서 실행하는 기존 인증서 기반 HTTPS/WSS/SSE 통합 시험이다. 이번 로컬 Firebase 검증에서 실제 운영 HTTPS를 시험한 것으로 보지 않는다.

첫 회귀 실행은 네트워크 권한 부여 전 시작해 소켓 접근 오류가 있었고, 이후 기존 투표 CLI 시험에서 부모 Python의 cp949와 자식 UTF-8의 차이를 확인했다. 소켓 접근이 가능한 실행 환경과 `PYTHONUTF8=1`에서 전체 시험을 다시 실행해 위 최종 결과를 확인했다. 제품의 계정·권한 검사를 완화해 시험을 통과시키지 않았다.

Windows 재현 명령:

```powershell
$env:PYTHONUTF8 = '1'
$env:TEMP = (Resolve-Path '.test-temp').Path
$env:TMP = $env:TEMP
python -B -m unittest discover -s tests -p 'test_*.py'
node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_game_hub.js tests/test_game_gateway.js
python -B scripts/firebase_local.py test
node tests/run_firebase_preview.js
python -B launch.py --check
```

`.test-temp`는 이 작업 환경의 기존 시험 임시 폴더다. 다른 환경에서는 쓰기 가능한 시험 전용 임시 폴더를 준비하거나 기본 임시 폴더를 사용한다. 제품 DB 경로를 시험 임시 폴더로 지정하지 않는다.

에뮬레이터 검사에는 규칙의 컴파일·적재 성공 검사가 포함된다. 잘못된 규칙 때문에 요청이 모두 차단되는 상태를 정상 권한 검사로 오판하지 않게 했다. 합성 교사·학생 Auth 계정과 Firestore 시험 문서는 종료 시 정리한다. Auth Emulator는 `revoke_refresh_tokens` 후에도 기존 세션 쿠키를 유효하다고 응답했으므로 토큰 철회는 이 로컬 결과로 입증되지 않았다. 운영 코드는 `check_revoked=True`를 유지하며, 실제 Firebase 또는 동등한 통합 환경에서 추가 검증해야 한다.

공개 정적 파일은 이번 재생성에서도 73개, 3,288,069바이트다. 현재 학급·학생 명부·교사용 문제은행·교육과정 연결, 서술형 평가(과제·답안·대리입력·채점·공개·재응시/예외·고쳐 쓰기·자기성찰), Phase 4 평가 자료(문제 첨부·답안 미디어·OCR·AI 협의/계정·포트폴리오·CSV·보존정책), 및 Phase 5 독립 익명 투표·룰렛·실시간 게임 룸·정적 모듈 설치/롤백 API가 모두 구현 및 검증되었다. 실제 Firebase 서비스 설정·토큰 철회 확인·배포는 수행하지 않았으며, 상태 API는 운영 준비 완료를 보고하지 않는다(`production_ready: false`, `/readyz` 503).

생성 증거 파일은 `tests/device-results/firebase-emulator-smoke.json`, `firebase-preview-browser.json`, `firebase-foundation-*.png`와 `dist/firebase/build-manifest.json`이다. 개인 자료가 포함될 수 있는 `backups/` 스냅샷은 증거 업로드 대상에 넣지 않았다.

다음 구현 범위는 이전 게임 원본 소스의 표준 클린 빌드 재현 및 실제 Firebase 프로젝트 소유자와 결제 연결, 이미지 빌드, 공개 배포, 현장 수업 사용량·청구 검증, 운영 세션 토큰 철회 검증이다. 실제 Firebase 설정·토큰 철회 검증, 업무 데이터 이전과 온라인 공개는 이후 승인 및 점검을 거쳐 진행한다.

## 2026-10-17 후속 보완 및 비파괴적 포트 사전 점검

게임 모듈 파일을 해시가 포함된 불변 버전 경로에 스테이징한 뒤 Firestore 트랜잭션으로 활성 버전 포인터를 전환하도록 보완했다. 롤백도 파일 복사 대신 같은 포인터를 원자적으로 바꾸며, 전역 게임 상태 응답에서 다른 학급의 스코프 식별정보를 숨기고 모듈 파일 응답 캐시를 비활성화했다. 부분 업로드 실패 및 학급 스코프 격리 회귀 검사를 추가했다.

이전 문서에서 프로세스 이름 필터링과 임시 로케이터 일괄 정리를 안전하다고 설명한 내용은 부정확해 철회했다. 실행 파일 이름만으로 Firebase 소유 프로세스를 판별할 수 없고, 임시 로케이터를 무조건 지우면 다른 활성 실행에 영향을 줄 수 있다. `scripts/firebase_local.py`는 필요한 loopback 포트를 사전 bind 검사하고, 점유 포트가 있으면 포트 번호를 안내하며 종료한다. 프로세스 종료나 로케이터 파일 변경은 하지 않는다. `require_local_loopback`는 localhost TCP 연결 가능 여부도 먼저 시험하여, sandbox가 loopback을 막으면 Firebase CLI의 60초 timeout 전에 이유와 재시도 안내를 출력한다. 네트워크 제한 상태에서 Node의 localhost 연결은 `EACCES`로 거부됐고, 로컬 에뮬레이터 시험 권한을 받은 뒤 동일한 통합 명령이 성공했다. 이전 Antigravity 오류의 원인은 기록 부족으로 소급 확정하지 않는다.

비파괴적 포트 사전 점검 적용 후 `python -B scripts/firebase_local.py test`를 다시 실행한 최신 결과:
- 기반 Smoke 및 통합 체크: 20개 전원 통과
- 교육과정 회귀 (`test_firebase_curriculum_data.py`): 11개 통과 (실패 0, 오류 0, 건너뜀 0)
- 서술형 평가 회귀 (`test_firebase_assessment_data.py`): 9개 통과 (실패 0, 오류 0, 건너뜀 0)
- 평가 자료 회귀 (`test_firebase_stage4.py`): 12개 통과 (실패 0, 오류 0, 건너뜀 0)
- 실시간 게임·독립 투표 회귀 (`test_firebase_stage5.py`): 8개 통과 (실패 0, 오류 0, 건너뜀 0)
- 총 60개 테스트 및 검사 전부 통과 (결과: `tests/device-results/firebase-emulator-smoke.json`).
- Auth Emulator의 `revoke_refresh_tokens` 특성에 따른 세션 토큰 철회 하위 시나리오 1개 미검증 유지 (`unverified: 1`, `production_ready: false`).
- 전체 오프라인 회귀 `python -B -m unittest discover -s tests -p 'test_*.py'`: 343개 실행, 37개 건너뜀, 실패·오류 0개. 포트 사전 점검 테스트 4개 포함.

## 6단계 운영 출시 준비 및 사전 점검 현황

로컬 환경에서 안전하게 수행 가능한 6단계 범위(외부 게임 원본 소스 빌드 절차 및 실제 클린 빌드 실행 점검, Cloud Run 컨테이너 및 Hosting 연동 검증, Firebase 프로젝트 운영 준비 점검표 작성)를 진행했다. 세부 점검 내역은 [6단계 운영 준비 보고서](PHASE6_OPERATIONS.md)에 기록했다.
- **판정**: **“비파괴적 포트 사전 점검과 로컬 6단계 회귀 검증 완료. 실제 Firebase 배포·운영 검증은 별도 관리자 승인과 준비가 필요”**
- **외부 게임 4종 클린 빌드 실제 실행 확인**: `shape-clippers`(4.86초), `drawer-sort`(15.77초), `colorful-lab`(`npm.cmd ci` 23초 ➔ 빌드 0.78초), `edu-road`(`npm.cmd ci` 12초 ➔ 빌드 0.83초) 4종 모두 로컬 클린 빌드 성공 및 산출물 해시 100% 일치 확인. `edu-runner-3d`의 Node/Prisma/SQLite 서버 의존성에 따른 클라우드 호스팅 제약 명시.
- **Cloud Run 및 Hosting 연동**: `cloud/Dockerfile` 확인, `.dockerignore` 누락 모듈(Phase 4/5 4개 파일) 보완 완료. Hosting rewrites는 Cloud Run 서비스가 실제로 먼저 배포되어 존재해야만 유효하다는 전제조건 명시.
- **운영 점검표**: `us-central1` 리전, Blaze 요금제, 예산 알림(모니터링 통지이며 지출 자동 차단 아님), Cloud Run 인스턴스(일시적 초과 가능성), 잠금형 버킷(Bucket Lock), 최소 권한 IAM, Secret Manager 연동 항목 체계화.
- **미배포/비활성 유지**: `/readyz` 503 유지, `production_ready: false` 유지.
