# B21 학교 운영 앱

생각쑥쑥 3.0의 B21 학교 운영 앱 첫 출시 범위입니다. 학교 일정과 급식 정보를 학교별로 분리해 관리하고, 나이스 공개 학교정보·시간표·학사일정·급식 메뉴를 읽기 전용으로 조회합니다. ThinkGrow 앱과 별도 Cloud Run 서비스·Firestore 데이터베이스를 사용하는 독립 Node.js 앱입니다. ThinkGrow OIDC 로그인과 Firestore 어댑터 코드는 준비했지만, 운영 자원·비밀값·앱 주소는 아직 설정하지 않았습니다. 운영 사용 가능 상태로 보면 안 됩니다.

모듈 구성과 저장소·인증 계약은 [`docs/architecture.md`](docs/architecture.md)에 정리되어 있습니다.

## 범위

- 학교 일정: 월간 달력, 날짜별 목록, 일정 등록·수정·삭제(제목, 날짜, 시작·종료 시각, 분류, 안내)
- 급식 정보: 날짜별 식단과 급식 구분(조식·중식·석식·간식) 등록·수정·삭제, 날짜별·월간 목록
- 변경 이력: 각 자료에 수정자 ID와 시각, 필드별 변경 내용 기록. 삭제는 서버 감사 컬렉션에 스냅샷 기록
- 한국 시간(Asia/Seoul) 기준 날짜·시각 입력과 표시

나이스 연동은 공개 학교정보·학급 시간표·학사일정·급식 메뉴를 서버에서 읽어 표시하는 범위로 한정합니다. 이 자료는 수기 B21 일정·급식 자료와 분리되어 있으며 나이스나 B21 자료를 수정·가져오기하지 않습니다. 학생 명부·성적·출결·SSO·비공개 자료 연동은 포함하지 않습니다. 상세 동작과 운영 설정은 [`docs/neis-public-data.md`](docs/neis-public-data.md)를 참고하세요.

그 밖에 포함하지 않는 것: 수납·결제, 건강정보 처리, 공식 출결, 차량·위치 추적, 문자·메일·푸시, 학생·보호자 계정, B22 기능. 앱 카탈로그의 운영 주소·상태 변경은 실제 배포 후 별도 절차로 진행합니다.

## 실행

요구 사항: Node.js 22 이상 (개발 확인: Node 24.16.0). 운영 OIDC·Firestore 클라이언트는 `package.json`에 고정된 `openid-client` 및 `@google-cloud/firestore` 의존성을 사용합니다. `npm ci`로 잠금 파일 기준 설치합니다.

### 기본 실행(운영 fail-closed)

환경 변수를 지정하지 않고 실행하면 `B21_ENV=production`으로 시작합니다. OIDC·Firestore 구현은 기본 비활성 상태이므로 `auth=not_configured`, `storage=not_configured`가 되고 보호 API는 데이터 조회나 변경 없이 503으로 닫힙니다. 실제 ThinkGrow 자격 증명, 전용 Firestore DB, Cloud Run 주소가 구성되지 않은 상태에서 운영 로그인·저장은 사용할 수 없습니다.

```powershell
cd apps/b21-school-operations
npm start
```

기본 주소는 `http://127.0.0.1:4100` 입니다.

### 로컬 개발 실행(명시적 opt-in)

로컬에서 합성 계정과 파일 저장을 쓰려면 아래 세 가지를 모두 명시해야 합니다. 하나라도 빠지면 해당 기능은 켜지지 않습니다.

```powershell
cd apps/b21-school-operations
$env:B21_ENV = "development"   # 비운영 환경 이름
$env:B21_DEV_AUTH = "1"        # 개발용 합성 로그인
$env:B21_DEV_STORAGE = "file"  # 개발용 JSON 파일 저장
npm start
```

- `B21_ENV=development`만 지정하면 인증·저장소 모두 `not_configured`로 남습니다.
- `B21_DEV_AUTH=1`만 지정하면 개발용 인증 어댑터는 선택되지만 저장소가 없어 세션을 만들 수 없습니다.
- `B21_DEV_STORAGE=file`만 지정하면 파일 저장은 선택되지만 인증이 없어 보호 API가 503으로 닫힙니다.
- 개발용 데이터는 기본적으로 `var/dev-data.json`에 저장되며 `.gitignore`로 제외됩니다.
- `B21_ENV=production`에서는 위 개발용 플래그를 모두 무시합니다. 파일도 만들지 않고 합성 계정·합성 위임도 노출하지 않습니다.

### 개발용 합성 계정

`B21_DEV_AUTH=1`과 `B21_DEV_STORAGE=file`이 모두 켜진 비운영 환경에서만 로그인 화면에 표시됩니다. 실제 학교나 교직원 정보가 아닙니다.

| 계정 ID | 역할 | 소속(합성) | 권한 |
|---|---|---|---|
| `admin.alpha` | 학교 관리자 | 알파초등학교 | 알파초 일정·급식 읽기/쓰기 |
| `admin.beta` | 학교 관리자 | 베타초등학교 | 베타초 일정·급식 읽기/쓰기 |
| `admin.multi` | 학교 관리자 | 알파초·베타초 | 활성 학교에 따라 읽기/쓰기, 학교 전환 가능 |
| `staff.alpha` | 교직원 | 알파초등학교 | 위임 전에는 읽기 불가 |
| `staff.delegated` | 교직원 | 알파초등학교 | 아래 환경 변수로 위임을 심은 경우에만 읽기 |

`staff.delegated`의 읽기 위임을 로컬에서 확인하려면 위 로컬 개발 실행 상태에서 다음을 추가로 지정합니다. `B21_DEV_AUTH=1`과 `B21_DEV_STORAGE=file`이 모두 켜진 경우에만 서버 시작 시 알파초에 합성 위임 기록을 한 번 심습니다.

```powershell
$env:B21_DEV_DELEGATED_STAFF = "staff.delegated"
npm start
```

교직원 쓰기는 위임 여부와 관계없이 항상 거부됩니다.

### 환경 변수

| 이름 | 기본값 | 설명 |
|---|---|---|
| `B21_ENV` | `production` | `development`, `test`, `production` 중 하나. 없거나 비어 있으면 `production`. 그 외 값은 시작 단계에서 오류 |
| `B21_DEV_AUTH` | 없음(꺼짐) | `1`일 때만 비운영 환경에서 개발용 로그인 활성화. `0`은 끔. 운영에서는 값과 관계없이 무시됨 |
| `B21_DEV_STORAGE` | 없음(꺼짐) | `file`일 때만 비운영 환경에서 개발용 JSON 파일 저장 활성화. `0`은 끔. 운영에서는 값과 관계없이 무시됨 |
| `B21_DEV_DATA_FILE` | `var/dev-data.json` | `B21_DEV_STORAGE=file`일 때 사용할 JSON 파일 경로. 개발 저장소가 꺼져 있으면 사용하지 않음 |
| `B21_DEV_DELEGATED_STAFF` | 없음 | 개발용 인증과 파일 저장이 모두 켜졌을 때 열람 위임을 심을 합성 계정 ID 목록(쉼표 구분) |
| `B21_HOST` | 로컬은 `127.0.0.1`, `PORT`가 있으면 `0.0.0.0` | 수신 호스트. Cloud Run에서는 `0.0.0.0`에 바인딩 |
| `PORT` | Cloud Run이 지정, 로컬 미설정 | 플랫폼 수신 포트. 지정되면 `B21_PORT`보다 우선 |
| `B21_PORT` | `4100` | 로컬에서 쓸 포트. 플랫폼 `PORT`가 있으면 사용하지 않음 |
| `B21_PUBLIC_ORIGIN` | 없음 | 리버스 프록시 뒤에서 쓸 공개 출처(`https://...`, 경로 없음). 지정 시 상태 변경 요청의 Origin 검증 기준 |
| `NEIS_OPENAPI_KEY` | 없음 | 나이스 공개 OpenAPI 서버 인증키. 서버에서만 사용하며 브라우저 설정 응답에 포함하지 않음 |

`B21_DEV_AUTH`와 `B21_DEV_STORAGE`에 허용되지 않은 값을 넣으면 비운영 환경에서 시작이 거부됩니다. 운영 환경에서는 개발용 값을 읽지 않으므로 같은 값이 있어도 무시됩니다.

### 검증

```powershell
npm test
# 또는
node --test "tests/**/*.test.js"
```

테스트는 합성 계정과 임시 저장소만 사용합니다. 실제 Firebase·운영 계정·운영 데이터·실제 브라우저·배포 환경은 사용하지 않습니다.

## 로컬 개발 저장과 운영 저장의 구분

- **로컬 개발**: `B21_DEV_STORAGE=file`을 명시한 비운영 환경에서만 `src/storage/dev-file-store.js`가 JSON 파일 하나를 읽고 통째로 다시 씁니다. 단일 프로세스 개발 확인용이며, 여러 서버가 동시에 쓰는 환경이나 운영 데이터베이스가 아닙니다. 파일을 지우면 초기화됩니다.
- **운영 준비 코드**: `B21_STORAGE_TYPE=firestore`를 명시하고 정확한 DB ID `b21-school-operations`, GCP 프로젝트 ID, 운영 모드를 지정할 때만 `src/storage/firestore-store.js`가 선택됩니다. 실제 named database·IAM·Cloud Run 설정은 아직 없어 이 저장소를 운영에 사용할 수 없습니다. 설정이 빠지면 `src/storage/unconfigured-store.js`가 보호 API를 503으로 닫으며 메모리나 JSON 파일로 대체하지 않습니다.
- 브라우저 `localStorage`/`sessionStorage`는 자료 저장에 사용하지 않습니다.
- ThinkGrow Firestore를 브라우저나 이 앱에서 직접 읽거나 쓰지 않습니다. B21 자료는 ThinkGrow 평가·학급 데이터와 분리된 저장소에 둡니다.

## Cloud Run 배포 준비

- 호스팅 결정: B21 전용 Cloud Run 서비스에서 화면과 API를 같은 출처로 제공합니다. 서비스 생성 후 부여되는 HTTPS `run.app` 주소를 앱 카탈로그의 유일한 진입 주소로 사용합니다. 별도 도메인을 구매하지 않습니다.
- 권장 작업 기준은 기존 ThinkGrow Google Cloud 프로젝트 `schoolclassscorecheck`와 기존 서비스 리전 `us-central1`입니다. 실제 서비스 생성 전에 프로젝트·결제·권한을 다시 확인합니다.
- 컨테이너는 Cloud Run이 지정하는 `PORT`를 우선 사용하고, `PORT`가 있을 때 `0.0.0.0`에 바인딩합니다. 로컬 기본 실행은 `127.0.0.1`을 유지합니다. `Dockerfile`은 운영 환경을 기본값으로 두며 개발 플래그를 켜지 않습니다.
- 운영 설정은 `B21_ENV=production`입니다. `B21_DEV_AUTH`, `B21_DEV_STORAGE`, `B21_DEV_DATA_FILE`, `B21_DEV_DELEGATED_STAFF`는 운영 서비스에 설정하지 않습니다.
- Cloud Run 로컬 파일 시스템은 영구 저장소가 아닙니다. `b21-school-operations` Firestore named database와 전용 서비스 계정 권한이 연결되기 전에는 일정·급식 API가 503으로 닫힙니다. JSON 개발 저장소를 운영에 연결하지 마세요.
- OIDC 설정은 `B21_AUTH_MODE=thinkgrow_oidc`, `B21_OIDC_ISSUER`, `B21_OIDC_CLIENT_ID`, `B21_OIDC_REDIRECT_URI` 및 Secret Manager에서 제공하는 `B21_OIDC_CLIENT_SECRET`이 필요합니다. 정확한 값과 배포 순서는 [`docs/app-sso-firestore-deployment.md`](../../docs/app-sso-firestore-deployment.md)를 따릅니다.
- 최소 인스턴스는 0으로 두어 유휴 인스턴스를 유지하지 않습니다. 사용량에 따라 무료 제공량을 넘는 요금이 발생할 수 있으므로, 실제 생성 전 결제 계정과 비용 알림을 확인합니다.
- 아직 Cloud Run 서비스, 서비스 계정, 데이터베이스, 비밀값은 생성하지 않았고 배포도 하지 않았습니다.

### 운영 전 필요한 인프라

1. 전용 Firestore named database와 DB 단위 조건부 IAM을 생성·확인합니다. `findMealSlot`은 Firestore 트랜잭션 슬롯 문서로 중복을 막습니다.
2. ThinkGrow OIDC client, 정확한 Cloud Run callback URI, Secret Manager 비밀과 RS256 키, 키 회전·복구 절차를 구성합니다.
3. Firestore 운영 저장소는 자료 삭제와 감사 스냅샷을 같은 트랜잭션에서 처리합니다. 로컬 개발 파일 저장은 단일 프로세스 합성 데이터 전용입니다.
4. (후속 승인 시) 교직원 열람 위임 모델과 관리 화면(현재는 저장소의 `grants` 컬렉션과 서버 검사만 존재). 초기 운영은 `school_admin` 전용이므로 이 항목은 B21 개통의 필수 조건이 아닙니다.
5. 비밀 관리, 감사 로그 보존·조회 정책, 장애·백업·복구 운영 절차.
6. 응답 수가 늘어날 경우를 대비한 페이지네이션(현재 월 단위 조회).

## 인증과 권한

- ThinkGrow OIDC 인증 코드(`src/auth/oidc-auth.js`)와 운영 구성 검증은 구현되어 있습니다. 하지만 필요한 Cloud Run·Secret Manager·Firestore 설정이 없으므로 현재 기본 상태는 `not_configured`이며 로그인은 닫혀 있습니다. B21은 S256 PKCE·state·nonce를 확인하고 HttpOnly/Secure 세션 쿠키를 발급합니다.
- 운영 OIDC는 `role=school_admin`이고 활성 학교 `school_id`가 있는 계정만 받습니다. `teacher`·`student`·`school_admin`이 아닌 역할은 `403 OIDC_ROLE_NOT_ALLOWED`로 거부하며, 교직원 위임 정보는 OIDC claim에 연결되지 않았습니다.
- 사용자·역할·학교는 검증된 서버 세션에서만 결정합니다. 요청 본문·쿼리의 `school_id`, `role`, `userId`는 권한 근거로 쓰지 않습니다.
- 개발용 인증은 비운영 환경에서 `B21_DEV_AUTH=1`을 지정한 경우에만 생성됩니다. 파일 저장까지 쓰려면 `B21_DEV_STORAGE=file`도 필요합니다. 기본 실행과 운영 설정에서는 플래그가 있더라도 무시되고 합성 계정이 노출되지 않습니다.
- 세션 쿠키 이름은 `b21_session`이며 `HttpOnly; SameSite=Lax; Path=/`, 운영에서는 `Secure`가 추가됩니다. 만료는 8시간입니다. 운영 모드는 HTTPS 배포를 전제로 합니다.
- 개발용 파일에는 합성 계정의 세션 레코드도 함께 저장됩니다. 실제 사용자 세션을 이 파일에 두지 마세요.
- 상태 변경 요청은 `Origin`이 요청 호스트(또는 `B21_PUBLIC_ORIGIN`)와 일치해야 합니다.

### 역할별 권한

| 역할 | 일정 읽기 | 일정 쓰기 | 급식 읽기 | 급식 쓰기 |
|---|---|---|---|---|
| `school_admin` | 활성 학교 허용 | 활성 학교 허용 | 활성 학교 허용 | 활성 학교 허용 |
| `staff` (위임 있음) | 허용 | 거부 | 허용 | 거부 |
| `staff` (위임 없음) | 거부 | 거부 | 거부 | 거부 |
| 그 외 역할 | 거부 | 거부 | 거부 | 거부 |

위 표의 `staff` 행은 `B21_DEV_AUTH=1`·`B21_DEV_STORAGE=file`을 함께 켠 비운영 환경에서만 확인하는 내부 권한 모델입니다. 운영 ThinkGrow OIDC는 `school_admin`만 발급하므로 교사 계정으로는 B21 세션이 만들어지지 않습니다. 교직원 위임을 실제 운영 claim과 연결하기 전에는 이 표를 운영 접근 허용 근거로 사용하지 않습니다.

같은 사용자가 여러 학교에 속해도 활성 학교 하나의 자료만 조회·수정할 수 있습니다. 다른 학교 자료 ID를 직접 지정하면 해당 학교 범위에서 찾지 못하므로 `404`가 됩니다.

## 화면 흐름

1. 접속 시 앱 설정과 세션을 확인합니다. 확인 실패·네트워크 오류는 `다시 확인` 버튼이 있는 안내로 표시하고, 로그인 화면으로 잘못 넘기지 않습니다.
2. 로그인하지 않았으면 로그인 안내를 표시합니다. 개발용 인증과 파일 저장이 모두 켜진 경우에만 합성 계정 목록이 나타나고, 그 외에는 설정 상태에 맞는 안내만 표시합니다.
3. 로그인 후 상단에 사용자 이름·역할, 여러 학교 소속이면 학교 선택, 로그아웃 버튼이 표시됩니다.
4. 교직원 열람 위임이 없으면 자료 영역 대신 권한 없음 안내와 `다시 확인`을 표시합니다.
5. **학교 일정** 탭: 월 이동, 오늘 표시, 월간 달력(건수·첫 일정 제목), 날짜 선택 시 해당 날짜 목록. 학교 관리자에게만 `일정 등록`·`수정`·`삭제` 버튼이 보입니다. 등록·수정 폼은 취소할 수 있고, 서버 검증 오류를 필드별로 표시합니다.
6. **급식 정보** 탭: 월 이동, 날짜 필터, 날짜별 또는 월 전체 목록. 학교 관리자에게만 등록·수정·삭제 버튼이 보입니다. 같은 날짜·급식 구분이 중복되면 기존 항목 수정을 안내합니다.
7. **나이스 공개자료** 탭: 학교 관리자가 나이스 학교를 검색·연결한 뒤 학교 기본정보, 날짜별 학년·반 시간표, 월별 학사일정, 날짜별 급식 메뉴를 읽기 전용으로 조회합니다. 학교 연결은 학교 관리자만 변경할 수 있고, 교직원은 기존 읽기 위임 권한을 따라 조회만 할 수 있습니다.
8. 나이스 응답 자료는 B21에 별도 보관하지 않고 요청 시 조회합니다. 연결된 교육청·학교 코드와 시간표 API 선택에 필요한 학교 종류만 B21 저장소에 남기며, 나이스 자료는 기존 수기 일정·급식 목록에 자동으로 합치지 않습니다.
9. 저장 성공·실패, 빈 목록, 로딩, 네트워크 오류를 각각 안내합니다. 삭제는 확인 후 실행되며, 삭제 후 목록을 다시 불러옵니다.

## API 요약

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/api/health` | 앱·인증·저장소 모드 확인(비밀 없음) |
| GET | `/api/config` | 환경, 인증·저장소 모드, 오늘 날짜, 개발용 계정(개발 인증·파일 저장이 모두 켜진 경우만) |
| POST | `/api/auth/dev-login` | 개발용 합성 계정 로그인(운영 503) |
| GET | `/api/auth/oidc/start` | 운영 OIDC 로그인 시작(설정된 경우만) |
| GET | `/api/auth/oidc/callback` | OIDC callback 검증 및 앱 세션 발급 |
| POST | `/api/auth/logout` | 세션 삭제와 쿠키 만료 |
| POST | `/api/auth/school` | 세션에 허용된 학교로 전환 |
| GET | `/api/session` | 현재 사용자·활성 학교·권한 |
| GET/POST | `/api/schedules` | 월·날짜 목록 조회 / 일정 등록 |
| GET/PATCH/DELETE | `/api/schedules/:id` | 일정 단건 조회·수정·삭제 |
| GET/POST | `/api/meals` | 월·날짜 목록 조회 / 급식 등록 |
| GET/PATCH/DELETE | `/api/meals/:id` | 급식 단건 조회·수정·삭제 |
| GET | `/api/neis/schools?query=...` | 연결할 나이스 학교 검색 |
| GET/PUT | `/api/neis/school` | 현재 B21 학교의 나이스 학교 연결 조회·변경 |
| GET | `/api/neis/school-info` | 연결된 학교 기본정보 조회 |
| GET | `/api/neis/timetable?date=...&grade=...&class=...` | 날짜·학년·반별 공개 시간표 조회 |
| GET | `/api/neis/calendar?month=YYYY-MM` | 월별 공개 학사일정 조회 |
| GET | `/api/neis/meals?date=YYYY-MM-DD` | 날짜별 공개 급식 메뉴 조회 |

오류는 `{ "error": { "code", "message", "details" } }` 형식입니다. 주요 코드: `AUTH_REQUIRED`(401), `FORBIDDEN` 계열(403), `VALIDATION_ERROR`(400), `DUPLICATE_MEAL`(409), `NOT_FOUND` 계열(404), `STORAGE_NOT_CONFIGURED`·`AUTH_NOT_CONFIGURED`(503).

## 자료 구조

일정·급식 레코드는 모두 `id`, `schoolId`, `createdAt`, `createdBy`, `updatedAt`, `updatedBy`, `history[]`를 가집니다. 일정은 `title`, `date`, `startTime`, `endTime`, `category`, `note`, 급식은 `date`, `mealType`, `menu`, `note`를 추가로 가집니다. 날짜는 `YYYY-MM-DD`, 시각은 `HH:MM`(한국 시간 기준 벽시계 값)입니다. 삭제된 자료는 목록에서 제거되지만 `audit` 컬렉션에 삭제자·시각·스냅샷이 남습니다.

## 보안·개인정보 경계

- 학생·보호자 계정과 접근은 구현하지 않았습니다.
- 학생별 출석, 성적, 건강·알레르기 정보, 위치 정보, 결제 정보는 수집·저장하지 않습니다.
- 학생 명부·성적·출결 등 비공개 자료는 나이스에서 가져오지 않습니다. 나이스 공개 급식 메뉴의 알레르기 표시는 개인별 안전 확인으로 해석하지 않습니다.
- 정적 응답에는 CSP(`default-src 'self'`, `frame-ancestors 'none'` 등), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`를 적용합니다.
- JSON 본문은 64KB로 제한하고, 정적 파일은 `public/` 밖으로 나가는 경로를 거부합니다.

## 아직 검증하지 않은 것

- 실제 ThinkGrow SSO 로그인, 운영 계정, 학교 관리자 소속 검증
- 운영 데이터베이스 연결·마이그레이션·백업·동시성
- 실제 브라우저·태블릿에서의 화면 조작, 스크린리더, 네트워크 지연
- 실제 배포, 도메인, TLS, 리버스 프록시, 운영 모니터링
- ThinkGrow 앱 카탈로그의 B21 주소·상태 변경(이번 작업 범위 밖)

검증은 로컬 합성 데이터와 자동 테스트에 한정됩니다. 커밋·푸시·배포·운영 Firebase 변경은 하지 않았습니다.
