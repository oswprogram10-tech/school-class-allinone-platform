# Firebase 전환: 인증·명부·문제은행·교육과정·서술형 평가·평가 자료·실시간 게임/투표 단계

> **2026-10-17 승인 후 최신 안내:** 결제 연결을 확인하고 실제 자원 생성·온라인 시범 운영 배포를 완료했다. 학교 확인은 교사 최초 설정으로 분리했고, 미확인 계정의 학생 자료 접근은 서버에서 차단한다. 접속은 https://schoolclassscorecheck.web.app 이다. 실제 배포 상태는 [배포 보고서](DEPLOYMENT_REPORT.md)와 `deployment-state.json`을 우선한다. 아래 준비 단계의 미배포·자원 미생성 문구는 당시 기록이다. 이번 범위는 온라인 시범 운영이며 로컬 전체 기능의 완전 이전이 아니다.

실제 Hosting 설정은 저장소 루트의 `firebase.production.json`, demo 설정은 `cloud/firebase.json`이다. CLI의 공개 폴더 경계를 지키기 위해 운영 설정을 루트에 둔다. 운영 공개 상태 확인은 `/health`, `/ready`를 사용한다. 첫 교사 가입 초대 코드는 프로젝트 소유자가 Secret Manager의 `thinkgrow-signup-invite`에서 확인해 비공개로 전달한다. 이 값과 교사 AI 키를 문서·Git·채팅에 붙이지 않는다.

교사 PC 버전과 독립된 클라우드 경로다. Firebase 인증, 학급·학생 명부, 교사별 문제은행, 교육과정 연결, 과제·답안·채점·공개 등 서술형 평가 핵심 API와 함께, 문제 첨부, 답안 미디어/음성, OCR 전사 초안, AI 계정 암호화·가상 협의·비용 관측성, 성장 포트폴리오, 학교생활기록 초안, 교육청 CSV, 2인 승인 보존 정책 등 4단계 평가 자료 API, 그리고 독립 익명 투표·룰렛 및 실시간 게임 룸·상태 동기화/복구·모듈 설치 등 5단계 기능을 구현했다. 최신 합성 데이터 검사 결과는 [검증 결과](VALIDATION.md)에 기록한다. 2026-10-20 현재 서비스는 Firebase에 온라인 시범 운영으로 배포되어 있으며 `/ready`에서 `production_ready: true`로 확인됐다. 다만 `release_scope: limited_online_pilot`, `legacy_feature_parity: false`이므로 모든 기능의 실사용 검증이나 로컬판과의 완전한 동등성을 뜻하지 않는다. 실제 배포와 미검증 범위는 [배포 보고서](DEPLOYMENT_REPORT.md)를 기준으로 한다.

기능별 보존·이전 목록은 [기준선](BASELINE.md), 실행한 검사와 미확인 범위는 [검증 결과](VALIDATION.md)에 기록했다.
마켓플레이스의 PortOne **테스트 결제** 연동, 키 설정, 환불·검증 제한은 [테스트 결제 안내](../docs/portone-marketplace-test-payments.md)에 기록했다. 기본은 비활성이며 실제 결제·정산은 포함하지 않는다.
기존 온라인 Firebase 프로젝트의 읽기 전용 점검과 사용자가 나중에 직접 해야 할 설정은 [프로젝트 점검 기록](PROJECT-INSPECTION.md)에 정리했다.
6단계 운영 출시 준비 및 사전 점검 내역은 [운영 준비 점검표](PHASE6_OPERATIONS.md)에 정리했다.
7단계 운영 배포 게이트 및 사전 검증 명세는 [배포 게이트](PHASE7_DEPLOYMENT_GATE.md)에 정리했다.
인증 컬렉션·학생 코드/QR 문서 계약·남은 승인 기준은 [인증 스키마](IDENTITY_SCHEMA.md)에 정리했다.

## 로컬 시험

Python 3.12, Node.js 24, Java 21 이상을 권장한다. 개발용 Firebase CLI는 15.19.1로 고정한다. 작업 폴더 전용 Java가 `tmp/firebase-runtime/java21/<배포판>/bin/`에 있으면 이를 우선 사용하고 PC의 기본 Java는 바꾸지 않는다. 다른 PC나 CI에서는 Java 21을 별도로 준비한다.

```powershell
npm ci --prefix cloud --ignore-scripts --no-audit --no-fund
python -m pip install -r cloud/requirements.txt
python -B scripts/firebase_local.py check
python -B scripts/firebase_local.py test
python -B scripts/firebase_local.py start
```

`check`는 CLI·Java 실행 도구를 검사한다. `test`는 합성 계정으로 Auth·Firestore·Storage·Hosting 기반 동작과 교사 가입·로그인·복구, 학생 코드 로그인, 일회용 QR, 세션·학급 경계, 문제은행 소유권·버전 보존을 확인한다. 같은 demo 에뮬레이터에서 교육과정 회귀 11개, 서술형 평가 회귀 9개, 4단계 평가 자료 회귀 12개, 5단계 게임·투표 회귀 8개도 실행한다. 평가 회귀는 과제·묶음, 답안 버전과 동시성, 대리 입력, 채점·공개 분리, 고쳐 쓰기·성찰·예외·재응시, 트랜잭션 실패 시 데이터와 감사 기록의 원자적 롤백 및 `assignmentBundles` 정리를 확인한다. 평가 자료 회귀는 첨부·미디어 업로드 및 다운로드 헤더, Tesseract kor 가용성 및 전사 초안, AES-GCM-256 AAD AI 키 암호화 및 동의 가드, 가상 협의 인용구 검증, 포트폴리오 미평가 표기, 생활기록 초안 기재요령 점검, 수식 인젝션 방어 CSV, 2인 승인 및 비밀번호 재인증 보존 정책을 확인한다. 5단계 회귀는 익명 투표 생성·코드 검증, SHA-256 토큰 해시 트랜잭션 중복 방지(1인 1표), 학생 결과 마스킹, 확률 룰렛 스핀, 보존 정책 게이트 및 해시 자동 정리, 게임 엔진 단일 학급 바인딩(`gameScopes`), 4자리 PIN 룸 입장, 실시간 진행 상태 동기화 및 재접속 복구, 승인 카탈로그 패키지 검사(ZipSlip 및 확장자 방어) 및 설치/롤백을 검증한다. 테스트는 일회용 demo 에뮬레이터에서 실행 후 자동 종료되며, 세션 토큰 철회 하위 시나리오도 미검증으로 남는다. `start`는 준비 화면/API 서버를 유지한다. 종료는 Ctrl+C다.

- 준비 화면과 API: `http://127.0.0.1:5200/`
- Hosting 정적 파일: `http://127.0.0.1:5100/`
- Auth 9099, Firestore 8085, Storage 9199, emulator hub 4401, logging 4501. Firestore 내부 UI WebSocket은 CLI 기본 포트 9150을 사용할 수 있다.
- 로컬 도구의 Firebase 대상은 `demo-think-grow`다. 도구는 실제 프로젝트 ID·자격 증명을 전달하지 않고, 작업 폴더의 캐시를 사용한다. 로컬 시험에는 Firebase 로그인과 결제 계정이 필요하지 않다.
- Hosting 에뮬레이터는 정적 파일만 검증한다. 5200의 준비 서버는 같은 출처에서 HTTP API를 함께 확인한다. Cloud Run 재작성은 원격 프로젝트·리전 확정 후 추가하며, 현재 로컬 설정이 실제 Cloud Run에 요청하지 않는다.

## 현재 API 계약

| 경로 | 결과 |
|---|---|
| `/healthz` | 200: 프로세스가 실행됨 |
| `/readyz` | 503: 전체 운영 기능이 준비되지 않음 |
| `/api/cloud/status` | 200: Phase 5 게임/투표 및 평가 단계 완료, 전체 운영 준비는 false |
| `GET /api/essay/session` | Firebase `__session` 쿠키를 검증. 로그인하지 않았으면 401 |
| `POST /api/essay/register`, `/login`, `/recover`, `/logout`, `/lesson-login` | 교사 Firebase Auth·학생 ID/6자리 숫자 코드 인증 경로. 학생 로그인 QR은 공개 로그인 화면만 열며, 레거시 `/lesson-login` 경로는 호환용으로 남음. 쓰기는 설정한 정확한 Origin만 허용 |
| `GET /api/essay/classes`, `POST /api/essay/class` | 로그인한 교사의 소유·허가 학급 목록 및 학급 생성 |
| `GET /api/essay/students?class_id=…`, `POST /api/essay/student`, `POST /api/essay/account` | 서버 권한 확인 후 학생 명부 조회·등록·수정. 학생 ID는 명부에 표시하며, 학급 담당 교사는 `view-code`/`reissue` 작업으로 숫자 코드를 열람·재설정. 새 코드는 해시와 함께 AES-GCM 암호화 저장; 과거 hash-only 계정은 코드 재설정 후 조회 가능 |
| `GET /api/essay/problems`, `POST /api/essay/problem` | 교사 본인 문제 조회·저장. 편집은 이전 버전을 보관하는 새 버전 생성 방식 |
| `GET /api/essay/curriculum`, `POST /api/essay/curriculum-preview`, `/curriculum-import`, `/curriculum-archive` | 교사 소유 교육과정 검색·미리보기·해시 확인 가져오기·보관/해제. 가져오기와 보관은 관련 기준·감사 기록을 단일 트랜잭션으로 반영 |
| 교육과정 검수 데이터를 포함한 문제 저장 | 본인이 검수한 활성 기준과 교과를 확인하고 문제 버전에 학습 기준·학생용 평가 기준·비계를 보존. 잘못된 입력 400, 다른 교사의 기준 403, 기존 연결을 누락한 개정 409 |
| 과제·과제묶음·답안·대리입력·채점·공개·이력·재응시 API | 서버 권한 확인, 불변 스냅샷, 판본 낙관적 동시성 제어(409), 비공개 채점과 명시적 결과 공개 분리, 다중 문서 변경 원자적 트랜잭션 반영 |
| 첨부·답안미디어·OCR·AI·포트폴리오·CSV·보존정책 API (Phase 4) | 2MB 첨부/5MB 미디어(SVG 차단, sandbox 헤더, SHA-256 중복제거), OCR kor 점검 및 초안, AES-GCM-256 AI 키 암호화 및 동의 검증, 가상협의 인용구 확인, 포트폴리오 '미평가' 표기, 생활기록 초안 기재요령 경고, 수식 인젝션 방어 UTF-8-SIG CSV, 2인 승인 비밀번호 재인증 보존정책 |
| 독립 투표·룰렛 API (`/api/vote/*`, `/vote/api/*`) | 독립 투표 생성, 6자리 코드 검증, 기기 토큰 SHA-256 해시 트랜잭션 중복 방지(1인 1표), 비공개 결과 마스킹, 확률 룰렛 스핀, 보존 정책 게이트 및 만료 해시 자동 정리 |
| 실시간 게임 룸 및 모듈 API (`/api/games/*`) | 단일 학급 엔진 바인딩(`gameScopes`), 룸 시작/종료/해제, 4자리 PIN 학생 입장, 진행 상태 동기화 및 재접속 복구, 승인 카탈로그 패키지 검사(ZipSlip 방어) 및 설치/롤백 |
| 마켓플레이스 테스트 결제 (`/api/marketplace/payments/*`) | PortOne TEST 채널만 허용, 서버 금액·주문·상태 검증 뒤 권한 부여, 환불 확인 웹훅. 기본 비활성, 실결제·정산 미지원 |
| 마켓플레이스 인기 자료 (`/api/marketplace/popular`, `featured`, `featured/save`, `featured/remove`, `search?sort=popular`) | 담기·가져오기·내려받기·복사 배정을 교사·자료 한 쌍마다 한 문서로 기록(`marketplaceUsage`, 주인 본인 제외), 최근 30일 서로 다른 교사 수로 하루 한 번 계산(`marketplacePopular`), 3명 이상만 자동 순위, 검토자 전용 추천(`marketplaceFeatured`, `auditLogs` 기록)을 4·7·10번째에 섞어 10개. 응답에 교사 신원 없음. 인기순 검색은 `p:<위치>` 커서 |
| 마켓플레이스 표지 (`/api/marketplace/cover/save`, `cover`, `cover/remove`, `covers/mine`) | 문항·게임·수업 자료·게임 자료에 선택 표지 1장(webp, 300KB 이하, 긴 변 960px, 비율 2:3~4:3). 자료 주인만 저장·바꾸기·지우기, 검토자는 표지만 내리기(`auditLogs`). 검색·상세·인기 응답 줄에 `cover: {w,h,v}`(한 쪽씩 묶어 읽기), 표지가 없으면 화면이 자동 포스터를 그림. 철회·검토자 철회 결정 때 표지도 지움(실패해도 철회는 막지 않음). `marketplaceCovers` 문서·`marketplace-covers/` 파일은 백업에서 제외 |

`firestore.rules`, `storage.rules`는 로그인 여부와 관계없이 클라이언트 자료 접근을 차단한다. Admin SDK는 규칙을 우회하므로 각 서버 경로가 요청마다 소유자·공동 교사 범위를 검사한다. 현재 서버는 기존 SQLite를 불러오지 않으며 학급·명부·교사용 문제은행·교육과정 연결 기능, 서술형 평가 핵심 워크플로, 평가 자료/미디어/AI/포트폴리오/CSV/보존 기능, 독립 투표·룰렛 및 실시간 게임 룸·모듈 기능을 제공한다. 온라인 서비스는 배포됐지만 제한 시범판이며 전체 운영 완료나 로컬판과의 완전한 기능 동등성을 의미하지 않는다. `ready`와 `/ready`의 현재 운영 상태는 이 섹션의 오래된 준비 단계 기록이 아니라 [배포 보고서](DEPLOYMENT_REPORT.md)와 `deployment-state.json`에서 확인한다. Firebase를 설정하지 않은 상태에서 실제 운영 로그인이 성공한다고 표시하지 않는다.

로컬 API 실행에 필요한 `firebase-admin`은 `cloud/requirements.txt`에 고정했다. 에뮬레이터 모드에서는 demo 프로젝트와 작업 중 메모리에서 생성하는 임시 서명 키만 쓰며, 실제 프로젝트 ID·서비스 자격 증명은 사용하지 않는다. 공개 클라우드 실행은 Cloud Run Application Default Credentials를 사용한다. 비밀 초대 코드는 저장소·Hosting 파일에 넣지 않는다.

## 공개 파일과 보존 경계

`python -B scripts/firebase_prepare.py`는 `dist/firebase/hosting/`에 허용된 웹 파일만 생성한다. 생성 파일 목록·SHA-256·전체 크기는 비공개 측의 `dist/firebase/build-manifest.json`에 남긴다.

- 코드·DB·키·node_modules·서버 스크립트·원본 소스·운영 자료·모듈 설치 메타데이터는 공개 폴더에서 제외한다.
- 평가 앱의 서버 생성 `essay-app.js`를 정적 파일로 재현하되 기존 스크립트 순서·분리 실행을 보존한다.
- 정적 게임 네 개의 독립 경로와 불투명 출처 sandbox·메모리 내 Storage를 보존한다. CORS 허용은 이 공개 정적 게임 경로에만 적용한다.
- 에듀런은 서버 연결이 필요한 별도 엔진이어서 준비 Hosting 산출물에 포함하지 않는다. 실제 이전은 게임 단계에서 진행한다.
- 이미 생성한 디렉터리에 다른 파일이 추가되면 빌드를 거부한다. 이전 빌드가 생성한 것으로 확인된 파일만 갱신·정리한다.
- `dist/`, `tmp/`, `backups/`, `.firebase/`, 로그·에뮬레이터 자료는 Git·배포물에서 제외한다.

## 기존 상태 백업

```powershell
python -B scripts/firebase_baseline.py
```

매번 새 `backups/firebase-baseline-<UTC 시각>/`에 작업 중인 코드·아직 커밋하지 않은 게임도 포함한 소스 ZIP과 SQLite 온라인 백업을 생성한다. 기존 파일·DB를 덮어쓰지 않으며 백업 DB의 무결성을 검사한다. 복사된 DB는 학생 자료와 보호된 계정 설정을 포함할 수 있으므로 폴더 전체를 비공개로 보관한다. 공개 CI 산출물에 올리지 않는다.

Windows DPAPI는 실행 계정에 의존한다. 이 스냅샷은 비밀 키 파일을 복사하지 않으며 Linux 전환 때 교사의 API 키를 다시 등록한다. 기존 OS 계정·기존 보호 저장소를 보존해야 한다. 운영 위치를 외부 `ESSAY_DB_PATH`로 바꾼 경우 그 DB와 보호 저장소는 운영자가 별도 보존해야 한다. 이 도구는 저장소의 `서버/data/` 내 현재 DB를 대상으로 한다.

## Cloud Run 준비물

```powershell
docker build -f cloud/Dockerfile -t think-grow-foundation .
```

`.dockerignore`는 필요한 API 모듈·고정된 Firebase Admin 의존성·버전 파일만 컨테이너로 보내도록 제한한다. 일반 사용자 계정으로 실행하며 `$PORT`를 따른다. 실제 배포에는 `THINKGROW_ENV=cloud`, 실제 `GCLOUD_PROJECT`, HTTPS `THINKGROW_PUBLIC_ORIGIN`, 공개 웹 앱 설정의 `FIREBASE_WEB_API_KEY`, 교사 AI 키 암호화 마스터 키(`THINKGROW_SECRET_MASTER_KEY`), `THINKGROW_RETENTION_BACKUP_BUCKET`, 초대 코드 Secret Manager 연동, Cloud Run 서비스 계정의 최소 Auth/Firestore 권한이 필요하다. 테스트 결제를 별도로 연결할 때만 `THINKGROW_MARKETPLACE_PAYMENT_MODE=test`와 PortOne 테스트 상점·채널/API/웹훅 Secret을 Secret Manager에 추가한다. 운영 결제 모드는 허용되지 않는다. 클라우드 설정에 에뮬레이터 주소나 로컬 평가 DB 경로가 섞이면 시작을 거부한다.

### 삭제 전 백업의 보존 잠금

클라우드의 보존 삭제 기능은 학생 미디어 버킷과 **별도의 전용 백업 버킷**을 요구한다. 버킷에는 학교가 승인한 보존 기간을 설정하고, Cloud Storage Bucket Lock이 적용되어 정책이 잠겼으며 효력이 시작된 상태인지 서버가 삭제 직전에 확인한다. 버킷 이름은 `THINKGROW_RETENTION_BACKUP_BUCKET`에 지정한다. 백업은 객체 생성 전용(`if_generation_match=0`)으로 기록하고 저장 후 다시 읽어 SHA-256을 대조한다. 로컬 demo 에뮬레이터는 별도의 잠금 기능을 제공하지 않으므로 이 검사는 로컬에서 실제 Bucket Lock을 입증하지 않는다.

Bucket Lock은 보존 기간을 줄이거나 잠금을 해제할 수 없고, 잠금은 되돌릴 수 없다. 기간은 학교의 개인정보·학사 보존 정책과 백업 복구 필요 기간을 승인받은 뒤 책임자가 직접 정해야 한다. 여기서는 버킷을 만들거나 잠그지 않는다. 이 저장소의 배포 구성은 서비스 계정의 삭제 권한을 별도 역할로 분리하고, IAM 조건을 이용해 `backups/runs/` 경로에만 부여하도록 준비한다. **이 로컬 변경만으로 운영 IAM이 바뀌지는 않는다.** 만료된 백업은 자동 삭제하지 않는다. 교사가 백업별 삭제를 명시적으로 승인해야 하며 서버는 백업 소유자, 보존 만료 시각, 객체 generation, 보류 및 잠금 상태를 다시 확인한다. 관련 데이터가 아닌 다른 보존 객체에는 이 삭제 역할이 적용되지 않도록 한다. 실제 잠금 상태가 없거나 검증할 수 없으면 삭제를 거부한다. [Google Cloud Bucket Lock 안내](https://cloud.google.com/storage/docs/bucket-lock), [Cloud Storage IAM 조건](https://cloud.google.com/storage/docs/access-control/iam).

삭제는 Firestore의 자료 제거와 `retentionDeletionLogs`의 `pending_storage_cleanup` 상태 기록을 같은 일괄 작업으로 반영한 뒤 Storage 객체를 정리하는 재시도형 절차다. 객체 정리에 실패하거나 프로세스가 중단되어도 작업 기록은 남고, 다음 평가 API 요청에서 만료된 작업을 재시도한다. 응답이 `202 cleanup_pending`이면 삭제가 끝난 것으로 간주하지 말고 반환된 작업 번호와 로그 상태를 확인한다. 작업 상태를 Firestore에 기록하지 못한 경우에도 오류를 숨기지 않고 `503 RETENTION_CLEANUP_JOURNAL_FAILED`를 반환하며, 기록된 작업 번호로 실제 상태를 확인해야 한다.

`run-service.template.yaml`은 이미지·서비스 계정·프로젝트·리전·별도 잠금형 백업 버킷을 명시적으로 정해야 사용하는 템플릿이다. 초기 제안은 최소 0대·최대 1대, 1 CPU·512MiB, 동시 요청 40, HTTP 요청 제한 55초다. 실제 API·OCR·게임 부하 시험 전의 제안값이며 각 서비스의 최종 사양은 아니다.

이 PC에 Docker가 없다면 컨테이너 빌드 성공을 로컬 검증 결과로 주장하지 않는다. 새 GitHub 워크플로는 자격 증명 없이 Linux에서 이미지 빌드와 실행을 검증하도록 준비한다. 실제 워크플로 실행·배포는 별도다.

저장 위치는 사용자의 2026-10-16 선택에 따라 미국 무료 대상인 `us-central1`로 계획했다. `region-plan.json`에 Firestore·Storage·Cloud Run의 선택을 기록했다. Hosting의 CDN과 Auth는 제공자가 관리하는 서비스여서 모든 처리가 해당 리전에 한정된다고 뜻하지 않는다.

같은 날 로그인된 Firebase 계정에서 표시 이름 `thinkgrowing`, 실제 프로젝트 ID `schoolclassscorecheck`의 접근을 읽기 전용으로 확인했다. `.firebaserc`의 `online` 별칭에 이 ID를 기록했고 기본값은 `demo-think-grow`로 유지했다. 기존 프로젝트의 DB·앱·요금제·실제 리전은 아직 조사·변경하지 않았으며, 새 자원이나 배포를 생성한 것은 아니다. CLI는 프로젝트 조회 결과를 정상 반환했지만 이후 로컬 계정 설정 갱신 파일 저장에서 권한 오류를 보고했다. 실제 클라우드 자동 실행 전에는 해당 CLI 저장 권한을 확인해야 한다. 비밀 키·토큰은 저장소로 복사하지 않았다.

## 현재 제약과 개인 설정이 필요한 시점

- Hosting은 `__session` 이외 쿠키를 일반적으로 전달하지 않으므로 새 세션 이름을 사용한다.
- Hosting 동적 요청은 60초 제한이며, WebSocket은 Cloud Run 직접 연결 경로를 별도로 설계한다.
- Firestore Admin SDK는 규칙을 우회한다. 서버의 교사·학생·학급 권한 검증이 필요하다.
- 선택 리전은 `us-central1`이지만 현재 로컬 설정은 미국의 실제 자원을 생성하지 않는다.
- 실제 계정 연결 전에 사용자가 Firebase 콘솔에서 웹 앱을 등록하고 Email/Password 로그인을 켜야 한다. 그 웹 앱 설정의 API key는 비밀 키는 아니지만 배포 환경변수 `FIREBASE_WEB_API_KEY`에 지정한다.
- 프로젝트 점검에서는 Auth 설정이 없고 Firestore API 조회가 권한 부족으로 확인되지 않았다. 실제 DB 존재·위치가 확정되지 않았으므로 `us-central1` Firestore를 새로 만들지 말고 먼저 기존 리소스 여부를 확인한다.
- 원격 실행 전에는 프로젝트 결제·예산 알림, Cloud Run 서비스 계정 권한, 초대 코드 Secret Manager 설정도 필요하다. 이것들은 아직 설정·변경하지 않았다.

공식 근거: [에뮬레이터 구성](https://firebase.google.com/docs/emulator-suite/install_and_configure), [Hosting 쿠키 전달](https://firebase.google.com/docs/hosting/manage-cache), [Hosting과 Cloud Run](https://firebase.google.com/docs/hosting/cloud-run).
