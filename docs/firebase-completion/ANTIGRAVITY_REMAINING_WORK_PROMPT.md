# Antigravity 전달용 — 생각쑥쑥 Firebase 전환 잔여 구현·통합 검증

작성: 2026-10-17. **이 문서 전체를 작업 지시로 사용한다.** 같은 폴더의 이전 결과 문서는 참고 자료이며, 이 문서와 실제 코드·시험 결과가 현재 기준이다.

## 1. 목표와 작업 장소

생각쑥쑥의 온라인 전환을 이어서 구현하라. 학습 확장, 실제 다인용 게임, 교사 개인 백업·격리 복구의 코드가 상당 부분 구현됐으나 화면 연결과 최신 변경의 통합 검증, 운영 배포 및 GitHub 마무리가 남았다. 완료 보고서만 믿지 말고 실제 코드를 읽고 동작을 확인하라.

**모든 작업은 아래 저장소에서 한다. 다른 복사본이나 바탕화면의 예전 원본을 수정하지 않는다.**

```text
C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01
```

현재 브랜치는 `main`, 마지막 커밋은 `4e5abdb4c83301b80ba70d26d9f30110d580af5a`다. 미커밋 변경 및 untracked 파일이 매우 많다. **현재 폴더 전체가 실제 구현 기준이다. HEAD만 복사하거나 clone만 다시 받아서는 클라우드 코드가 빠진다.**

프로젝트 ID는 `schoolclassscorecheck`, 표시 이름은 `thinkgrowing`, 운영 주소는 `https://schoolclassscorecheck.web.app`이다. 현재 온라인은 이전 시범판이며, 이번 추가 코드는 아직 배포하지 않았다.

### 이번 작업 권한

- 로컬 코드·시험·문서 수정과 demo 에뮬레이터 검증을 수행한다.
- 기존 데이터, 기존 로컬 SQLite 기능, 투표기와 게임을 보존한다.
- **실제 클라우드 자원 생성·변경, 배포, 운영 학생 자료 변경, 커밋·브랜치·PR·push는 이번 프롬프트에서 수행하지 않는다.** 최종 Codex 검토를 위한 준비와 보고서까지 마무리한다. 사용자가 별도로 이 작업들을 명시 승인하면 그 범위만 추가 수행한다.
- API 키, 쿠키, 학생 접속 코드, 복구 코드, 비밀번호, 서비스 계정 키를 출력하거나 문서·소스·Git에 넣지 않는다. 실제 OpenAI 호출은 하지 않는다. 교사 개인 설정 기능과 합성 시험을 유지한다.
- reset/checkout/clean 등으로 기존 변경을 지우지 않는다. 원본 폴더·백업·실제 DB를 삭제하지 않는다. 다른 사용자의 프로세스를 종료하지 않는다. 시험 프로세스는 자신이 시작한 PID를 기록하고 종료한다.
- 학교 정책 미정 상태에서 Bucket Lock, 임의 보존 기간, 자동 영구 삭제를 설정하지 않는다. 기존 동의·학교 확인·권한·보존 삭제 차단을 완화하지 않는다.

## 2. 먼저 확인할 파일

아래 경로는 모두 위 저장소를 기준으로 한다.

1. `docs/firebase-completion/INTEGRATION_CONTRACT.md`: 원래 병렬 작업 계약과 보안 원칙.
2. `cloud/api_server.py`: 실제 라우팅, 인증·학교 설정·점검 상태 차단, 내부 게임/백업 API.
3. `cloud/learning_extensions.py`, `cloud/assessment_data.py`, `cloud/evaluation_materials.py`: 실제 학습 모델과 접근 검사.
4. `cloud/backup_service.py`, `backup_scope.py`, `backup_snapshot.py`, `backup_manifest.py`, `backup_oidc.py`: 최신 백업 구현.
5. `cloud/engine_bridge.py`, `cloud/games_runtime.js`, `cloud/engine_state.js`, `cloud/game_service.py`: 중앙 입장과 실제 게임 서버 연결.
6. `cloud/site/` 전체, `scripts/firebase_prepare.py`: 클라우드 화면과 생성 번들. 로컬 학생·교사 화면 원본은 `학생용_프로그램/essay*.js`에 있다.
7. `scripts/firebase_emulator_smoke.py`, `scripts/firebase_local.py`, `tests/test_firebase_*.py`, `tests/test_cloud_games_runtime.js`, `tests/run_cloud_engines_browser.js`.
8. `cloud/Dockerfile`, `.dockerignore`, `scripts/firebase_deploy.py`, `.github/workflows/firebase-foundation.yml`: 배포 준비 코드. **읽기·준비만 하고 실제 배포 명령은 실행하지 않는다.**

이전 `CODEX_REVIEW_AND_RESUME_2026-10-17.md`는 작업 도중 작성되어 실패·미지원 상태 설명 일부가 오래됐다. 아래 최신 결과를 우선한다.

## 3. 완료된 코드와 확인한 결과

### 학습·보안

- 학습 확장 API를 공통 서버에 연결했다.
- 약한 암호화 대체 경로를 제거했다. 수업 종료 시 백업을 하지 않았는데 성공이라고 표시하던 문제를 고쳤다.
- 공통 피드백의 원자 저장·중복 방지, UUID 답안 버전, 교과/학급 권한, 동료 평가 동의·철회·재배정·익명 응답, 지원 프로필의 학급 범위, AI 약속 접근, 문제 패키지의 정식 검증·미확인 초안 저장을 보강했다.
- 수업 열기·닫기 및 동료 평가 변경은 트랜잭션으로 보강했다. 실제 Firestore `Aborted` 충돌에만 제한된 재시도와 새 트랜잭션을 적용했다.
- 음성 피드백 **파일 다운로드 주소 자체**에서도 현재 제출 버전·최신 확정 공개 채점·일치하는 피드백 기록을 검사한다. 비공개 재채점, 다른 학생·학급, 소속 철회 시 차단한다. 학생이 교사 음성 피드백 종류로 업로드하는 것도 차단했다.

### 백업

- 교사별 정책, 실제 Firestore 제공자 read_time 고정 및 재개, 1시간 초과 차단, 비공개 Storage 읽기 검증, 격리 영역 생성 전용 복구·읽기 검증·조건부 정리를 구현했다.
- 실제 게임 체크포인트의 Storage bytes/generation/SHA까지 보존하고 격리 복구 시 새 객체를 가리키도록 했다.
- 일반 답안 미디어·첨부가 없으면 조용히 제외하지 않고 실패한다. generation 고정과 가능한 원본 크기/해시 검사를 추가했다.
- 모듈/이전 버전은 owner_id로 분리했다. 소유자 미지정 예전 기록은 보존하고 운영자 검토 대상으로 표시한다.
- 최신 추가로 모듈 `__package.zip`과 ZIP에 대응하는 모든 제공 파일을 검증·백업하고 격리 영역에서 재구성하도록 했다. **이 부분은 단위 시험은 통과했으나 실제 에뮬레이터 통합 검증이 아직 필요하다.**
- 자동 백업은 UTC 날짜별 1회, 짧은 호출로 이어서 처리하도록 구현했다. 정책 미정·학교 확인 철회 시 자동 실행을 하지 않는다.

### 게임과 UI·배포 준비

- alley8, donut, pico, edu-runner-3d 실제 Node 게임 서버를 하나의 게이트웨이 뒤에서 실행한다. 사용자 임의 실행 파일은 허용하지 않는다.
- 중앙 인증을 통과한 일회용 입장권을 URL이 아닌 POST 본문으로 교환한다. 게임 세션은 HttpOnly 쿠키, 권한/소속/인증 철회 재검사, 실행 lease/fence, 비공개 체크포인트로 보호한다.
- 학급 게임 QR은 Hosting의 `game-entry.html`에서 로그인·학급 방 참여를 거친다. 엔진의 모둠/방 코드도 유지한다. 교사 게임 화면은 전체 페이지로 열린다.
- 게임 원본의 고정 포트 주소를 클라우드 주소로 바꾸는 처리를 수정했고, 원래 포트가 URL에 남는 문제도 고쳤다. 중앙 게임 신원으로 학생을 묶고 재접속 상태를 보강했다.
- Runner는 중앙 교사 신원을 사용하고 별도 가입·로그인을 차단한다. Express의 `/api` 마운트가 `req.url`을 자르는 문제는 `서버/classroom_security.js`에서 서명 검증에 `originalUrl || url`을 사용하도록 마지막에 수정했다.
- `cloud/site/cloud-backup-ui.js`: 최초 설정에 교사 개인 백업 정책/생성/목록/검증/격리 복구 화면을 추가했고 번들에 연결했다.
- `/api/status`는 인증된 교사에게 온라인 학생 주소를 반환한다.
- **`cloud-learning-ui.js`와 `cloud-ui-scope.js`의 최신 어댑터는 준비됐으나 번들 연결이 아직 안 됐다.** 아래 작업에서 연결한다.
- Docker와 소스 allowlist를 Node+Python+신뢰한 4개 게임으로 확장했다. 서버 최대 1대/미사용 0대는 유지하고, 준비 설정은 1 CPU·1GiB·동시 요청 80·연결 최대 1시간으로 바꿨다. 실제 클라우드 설정은 아직 바뀌지 않았다.
- OIDC 전용 백업 Scheduler 준비 함수 `configure-backups`를 추가했지만 **실제로 실행하지 않았다.** 5분마다 호출하되 계정별 백업은 UTC 날짜별 1회이며, 미완료 실행을 재개한다.

### 검증 기록 — 서로 다른 시점/범위의 결과를 합쳐 완료라고 쓰지 말 것

- 마지막 전체 에뮬레이터 회귀: **147개 테스트 통과, 실패/오류/생략 0**, 기반 점검 22개 통과. 증거: `tests/device-results/firebase-emulator-smoke.json`. **그 뒤의 모듈 ZIP 백업 등 추가 변경은 이 147개 결과만으로 검증됐다고 볼 수 없다.**
- 최신 백업 오프라인 5개 묶음: **89개 통과**. `_backup.py`, `_backup_consistency.py`, `_backup_schedule.py`, `_backup_modules.py`, `_backup_media.py`.
- 클라우드 학습 UI 어댑터: `node tests/test_firebase_cloud_ui.js`의 **통제된 VM/mock API 13개 시나리오 통과**. 실제 backend/브라우저 검증과 구분한다.
- `node --test tests/test_game_gateway.js tests/test_cloud_games_runtime.js`: 11개 통과 이력. 실제 4개 게임 프로세스의 HTTP, 두 게임 WebSocket 역할 검사·재접속, 저장·재시작을 합성 중앙 서비스와 확인했다.
- 마지막 서명 수정 뒤 `node --test tests/test_game_gateway.js`: 9개 통과. `node tests/run_cloud_engines_browser.js`: **실제 Chromium에서 게임 4개 교사 화면, 8번 골목 QR, Pico 모둠 QR 6개, 실제 WebSocket, Runner 중앙 교사 화면 통과**. 중앙 인증·Storage는 합성 대역이고 실제 Firebase 동시 시험은 아니다.
- `node tests/run_firebase_preview.js`: 정적 게임 4개 sandbox/화면, 학교 미확정 최초 설정, 백업 미정 저장, 게임/투표 QR의 브라우저 시험 통과. API는 통제된 대역이다.
- 기존 로컬 회귀: game registry 9개, game module runtime 20개, game hub 10개 통과. Firebase foundation 10개와 배포 소스 선택 2개도 통과했다.
- 실물 기기·학교망·35대 실제 수업, 실제 유료 AI 응답 품질은 확인하지 않았다. 에뮬레이터의 refresh-token 철회 제한 때문에 실제 운영 이미지의 철회 검증은 별도로 필요하다.
- 보조 작업자 및 시작한 시험들은 종료했다. 새 작업 전 같은 포트를 쓰는 실제 사용자 프로세스를 임의 종료하지 말라.

## 4. 남은 작업 — 아래 순서대로 구현·검증하라

### A. 최신 통합 검사를 먼저 완성

1. 현재 변경과 untracked 목록을 확인하고 위 증거를 읽는다.
2. `scripts/firebase_emulator_smoke.py`의 추가 시험 목록에 현재 빠진 다음 묶음을 넣는다: `test_firebase_backup_schedule.py`, `test_firebase_backup_modules.py`, `test_firebase_backup_media.py`. 기존 묶음은 제거하지 않는다.
3. `python -B scripts/firebase_local.py test`로 **demo-think-grow**에만 실제 통합 검사를 실행한다. 새 모듈 ZIP 백업의 정상/변조/누락/타 교사/이전 버전/재개/격리 복구/정리 실패 경로를 실제 Storage/Firestore 에뮬레이터에서도 검증하라.
4. ZIP 안 manifest의 버전 값과 시작 경로가 설치기의 정규화/허용 규칙과 일치하는지 검토한다. 설치할 수 있는 정상 패키지를 백업에서 부당하게 거절하거나, unsafe 경로를 느슨하게 허용하지 않는다. 예전 mutable 저장 구조는 운영자 검토 차단을 유지한다.
5. 공통 피드백 동시 요청·수업 중복 열기 검사를 재실행하여 충돌 재시도가 실제로 안정적인지 확인한다. 일반 인증/검증 오류를 재시도하거나 테스트 기대값을 낮추어 통과시키지 않는다.

Windows 시험 환경에서 기본 임시 폴더 접근 오류가 나면 앱 결함과 구분하라. 저장소 안 `dist`의 독립 임시 폴더를 사용해 검사할 수 있다. 예:

```text
python -B -c "import tempfile,unittest,pathlib; tempfile.tempdir=str(pathlib.Path('dist').resolve()); r=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover('tests',pattern='test_game_registry.py')); raise SystemExit(not r.wasSuccessful())"
```

### B. 준비된 학습 UI를 실제 번들에 연결

`scripts/firebase_prepare.py`에서:

```python
# statistics/foundation/templates를 숨기는 views.filter(...) 치환을 제거한다.
# 기존 cloud-ui-scope.js 추가 바로 앞에 아래 모듈을 넣는다.
modules.append({"path": "/cloud-learning-ui.js", "source": (root / "cloud/site/cloud-learning-ui.js").read_text(encoding="utf-8")})
```

이후 다시 prepare하고 브라우저에서 실제 API와 확인하라. `cloud-backup-ui.js`가 onboardingView를 감싼 연결을 덮어쓰지 않는다. 남은 점검:

- 공동 교사/교과 권한, 수업 QR·닫기, 학생 처리 근거, 통계, 템플릿, 문제 교환, 개인정보 요청함·처리, 지원 프로필, 동료 평가·음성 피드백, OCR/포트폴리오 화면의 입력·응답 모델과 오류 표시.
- 현재 `detail`의 마감 예외/연장·재개 정보가 UI에 충분히 전달되는지 보완한다. 마감을 연장했는데 화면이 막거나 잘못 허용하지 않아야 한다.
- 음성 편집은 현재 대체 텍스트 저장 중심이다. 기존 로컬 앱에서 제공하던 녹음/오디오 업로드까지 온라인에서 연결됐는지 확인하고 누락을 구현하라.
- 게임 활동→성찰 과제, 보충 과제 등 남은 UI를 실제 엔드포인트에 연결하고 권한/감사 기록을 검증하라.
- 배치 AI 작업이 simulation인 경우 실제 AI 채점처럼 표시하지 않는다. 학교 정책/동의/교사 키/명시 전송 경계를 지켜라.
- 디스크 측정 불가를 0GB로 표시하지 않고, 백업을 만들지 않은 수업 종료를 성공 백업이라고 표시하지 않는다.

### C. 게임·모듈 사용 흐름 마무리

- 실제 에뮬레이터 중앙 로그인·학교 설정·학급·4자리 방 참여·POST 입장권과 실제 Node 게이트웨이를 결합한 E2E 검사를 추가한다. 지금 두 부분은 각각 검증했지만 완전 결합 검사는 남아 있다.
- QR로 새 학생이 들어오는 경우, 잘못된 코드, 방 닫기/해제, 타 학급/권한 철회, 재접속/서버 재시작, HTTPS WebSocket/Socket.IO/SSE를 시험하라. Runner의 교사 권한과 전체 페이지 관제도 확인한다.
- 각 게임의 진행/성적은 교사 확정 평가 자료와 혼동하지 않는다. 저장은 마지막 체크포인트 기준이며 갑작스러운 종료 직전 상태까지 보장한다고 쓰지 않는다.
- 승인 카탈로그/정적 ZIP 검사·설치·상태·롤백·제거 화면의 누락을 점검하고 교사가 쓸 수 있도록 연결한다. 기본 내장 게임과 사용자 정적 모듈을 구분한다. 사용자 업로드 Node/실행 파일은 클라우드에서 실행하지 않는다.
- 모듈의 owner_id 차단을 실제 두 교사로 시험한다. 다른 교사의 설치/버전/자료/백업을 바꾸거나 가져올 수 없어야 한다. 모듈 ID 충돌은 교사별 구분 설계 또는 명확한 안내로 처리하고 기존 것을 덮어쓰지 않는다. 소유자 없는 옛 데이터는 임의로 귀속·삭제하지 않는다.
- 35개 가상 접속을 시험한다면 **모의 부하 시험**이라고 구분한다. 실물 35대·학교망 시험 통과로 기록하지 않는다.

### D. 백업 화면·운영 안전성

- 최초 설정에서 미정 상태 저장, 학교 확인 철회, 정책 revision 충돌, 계정 분리를 실제 API/브라우저로 확인한다.
- 수동 백업·진행 중 재개·무결성 확인·격리 복구의 성공/실패/부분 정리 표시를 검증한다. 실제 운영 컬렉션을 덮어쓰는 복구 기능을 일반 교사 화면에 추가하지 않는다.
- 모듈 패키지·게임 체크포인트·첨부·답안 미디어·학습 확장 컬렉션까지 복원 범위를 검증한다. 새 컬렉션이 생기면 AST 범위 검사와 복구 계약도 갱신한다.
- Auth 계정과 Secret Manager 마스터 키는 Firestore 백업만으로 복구되지 않는다. 별도 운영자 복구 절차/의존성과 검증 한계를 명시한다.
- 정책 미정 시 자동 실행/자동 삭제를 켜지 않는다. 보존 잠금과 영구 삭제 차단을 제거하지 않는다. 체크포인트 이력·백업이 누적될 때 비용/저장 한도를 문서화하고 임의 삭제 없이 안전하게 처리한다.

### E. 배포 가능한 산출물과 회귀 검사 준비

- `cloud/Dockerfile`, `.dockerignore`, `build_source_files()`가 새 cloud 모듈·게임 학생 자산·QR 라이브러리·Prisma schema/migration·빌드 자산을 정확히 포함하는지 확인한다. 실제 DB, 환경 파일, 자격증명, node_modules 원본 전체, 첨부 문서가 아카이브에 섞이지 않아야 한다.
- 가능하면 로컬 격리 Docker build/health/ready 검사를 한다. 불가능하면 그 사실을 명시하고 검증했다고 쓰지 않는다. 실제 Cloud Build/배포는 별도 승인 전 실행하지 않는다.
- `.github/workflows/firebase-foundation.yml`에 새 소스 검사, 필요한 의존성, 실제 게임 브라우저 검사, 새 UI 검사 등의 실행 위치를 정리한다. 기존 로컬 회귀를 유지한다.
- 준비된 1GiB/동시 요청 80/최대 1대/미사용 0대 설정의 비용·실제 연결 한도를 문서화한다. WebSocket은 연결 중 비용이 발생할 수 있고 예산 알림은 자동 지출 상한이 아니다. “무료 보장”이라고 쓰지 않는다.
- `configure-backups`는 전용 OIDC 호출 계정·최소 권한·정책별 하루 백업·미완료 재개를 위한 준비 코드다. 실제 API 구성과 운영 검증은 최종 배포 담당에게 인계한다.

주요 검사 명령:

```text
python -B scripts/firebase_prepare.py
python -B scripts/firebase_local.py test
python -B -m unittest discover -s tests -p test_firebase_foundation.py -v
python -B -m unittest discover -s tests -p test_firebase_build_source.py -v
node tests/test_firebase_cloud_ui.js
node --test tests/test_game_gateway.js tests/test_cloud_games_runtime.js tests/test_game_hub.js
node tests/run_firebase_preview.js
node tests/run_cloud_engines_browser.js
git diff --check
```

게임 시험 두 개를 동시에 실행하면 같은 자식 서버 포트를 사용할 수 있으므로 순차 실행한다. Firebase 에뮬레이터도 한 세트만 띄운다. 키 없는 실제 OpenAI 전송, 실서비스에 대한 합성 자료 생성은 이번 작업 범위가 아니다.

## 5. 종료 시 보고서

결과를 `docs/firebase-completion/ANTIGRAVITY_FINAL_HANDOFF.md`에 작성하라.

반드시 포함할 것:

1. 수정/생성 파일과 이유, 기존 기능·자료 보존 근거.
2. 각 시험의 실제 명령·실행 수·성공/실패/생략·증거 경로. mock/에뮬레이터/실제 브라우저/실물 기기/실운영을 구분한다.
3. 화면별 실제 동작, 확인한 권한·동의·철회·오류/재시도·재접속 범위.
4. 미완료·위험·운영 의존성. 기존 시범판의 기능이 업데이트됐다고 잘못 쓰지 않는다.
5. 최종 배포 담당이 해야 할 정확한 다음 순서: 추가 통합 검증 → 안전한 빌드 → 점검 상태 배포/이미지·Auth·Hosting 검증 → 활성화 및 실제 철회/게임 검증 → OIDC 정기 백업 검증 → 문서·사용설명 갱신 → 비밀/데이터 점검 → GitHub 업로드/PR/CI 확인.
6. 이번에는 배포·GitHub 변경을 실행하지 않았음을 명시한다. 로컬 Git Credential Manager는 Codex 샌드박스에서 접근 거부됐고, GitHub 연결 도구의 읽기는 성공했다. 자격증명을 출력하는 우회는 금지한다.

문제가 발견되면 원인을 고치고 재시험하라. 해결하려면 실제 운영 권한·학교 정책 확정·비밀 값·데이터 삭제가 필요한 항목은 그 항목만 차단하고 이유를 보고한다. 테스트를 삭제/생략하거나 성공 응답 대역으로 바꾸어 “완료”라고 보고하지 않는다.
