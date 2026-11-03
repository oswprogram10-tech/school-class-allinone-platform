# B21 아키텍처

## 1. 구성

```
apps/b21-school-operations/
├─ src/
│  ├─ server.js                 HTTP 서버 시작과 종료
│  ├─ runtime.js                설정 기반 어댑터 선택·앱 조립
│  ├─ app.js                    API 라우팅, 세션·권한 결합, 오류 응답
│  ├─ http.js                   JSON 파서, 보안 헤더, 정적 파일, Origin 검사
│  ├─ config.js                 환경 변수와 운영 fail-closed 규칙
│  ├─ permissions.js            역할·학교·교직원 위임 판정
│  ├─ validation.js             날짜·시각·필드 검증
│  ├─ time.js                   Asia/Seoul 기준 오늘·월 계산
│  ├─ errors.js                 AppError(상태, 코드, 메시지, 상세)
│  ├─ domain/
│  │  ├─ schedules.js           수기 일정 유스케이스
│  │  ├─ meals.js               수기 급식 유스케이스
│  │  └─ neis-openapi.js        나이스 공개정보 프록시·변환·캐시
│  ├─ auth/
│  │  ├─ cookies.js             b21_session 쿠키 직렬화·파싱
│  │  ├─ dev-accounts.js        개발용 합성 계정 정의
│  │  ├─ dev-auth.js            개발용 쿠키 세션 어댑터
│  │  └─ not-configured-auth.js 운영 인증 경계(503)
│  ├─ storage/
│  │  ├─ state-store.js         저장소 계약의 기준 구현
│  │  ├─ dev-file-store.js      개발용 JSON 파일 어댑터
│  │  └─ unconfigured-store.js  운영 저장 경계(503)
├─ public/                      vanilla HTML/CSS/JS 화면
├─ tests/                       node:test 기반 합성 검증
└─ README.md
```

외부 패키지와 프레임워크는 사용하지 않습니다. Node 내장 `http`, `fs`, `crypto`, `Intl`만 사용합니다.

## 2. 요청 흐름

1. `server.js`가 `loadConfig()`로 환경을 확정하고 `createRuntime()`으로 저장소·인증 어댑터를 골라 앱을 조립한다.
   - `B21_ENV`가 없거나 비어 있으면 `production`이다. 허용되지 않은 이름이나 잘못된 플래그 값은 서버를 열기 전에 오류로 거부한다.
   - 비운영 환경에서도 `B21_DEV_AUTH=1`이 없으면 미설정 인증, `B21_DEV_STORAGE=file`이 없으면 미설정 저장소를 쓴다.
   - `B21_ENV=production`이면 개발용 플래그 값을 읽지 않고 항상 두 어댑터를 미설정으로 둔다.
   - 합성 교직원 위임은 개발 인증과 파일 저장이 모두 켜졌을 때만 심는다.
2. `createApp()`이 라우터를 만들고 모든 응답에 보안 헤더를 먼저 설정한다.
3. `/api/*` 요청:
   - 상태 변경 메서드(POST/PATCH/PUT/DELETE)는 `Origin`을 검증한다.
   - `auth.resolve(req)`가 세션을 반환하지 않으면 401, 어댑터가 미설정이면 503.
   - `accessFor(store, session)`이 활성 학교와 역할·위임 기록으로 `canRead`/`canWrite`를 계산한다.
   - 도메인 서비스가 학교 범위를 다시 적용해 조회·변경한다.
4. 그 외 경로는 `public/` 정적 파일로 처리한다. `/`는 `index.html`이다.

나이스 공개정보 경로는 B21 세션과 활성 학교의 읽기 권한을 매번 확인한다. 학교 연결 변경에는 학교 관리자 쓰기 권한이 필요하다. 서버는 고정된 HTTPS 호스트 `open.neis.go.kr`에 요청하며 브라우저에는 인증키를 전달하지 않는다. 검색·시간표·학사일정·급식 응답은 5분 인스턴스 메모리 캐시를 사용한다. 키가 없거나 유효하지 않으면 설정 오류를 반환한다.

## 3. 저장소 계약

`src/storage/state-store.js`가 기준 구현이며, 운영 어댑터도 아래 메서드를 구현해야 한다.

- 세션: `createSession`, `getSession`, `updateSession`, `deleteSession`
- 일정: `listSchedules(schoolId, {month|date})`, `getSchedule`, `insertSchedule`, `replaceSchedule`, `deleteSchedule`
- 급식: `listMeals`, `getMeal`, `findMealSlot(schoolId, date, mealType, excludeId)`, `insertMeal`, `replaceMeal`, `deleteMeal`
- 위임: `hasStaffGrant`, `addStaffGrant`, `listStaffGrants`
- 감사: `appendAudit`, `listAudit`
- 나이스 연결: `getNeisSchool`, `setNeisSchool`

모든 조회·변경은 `schoolId`를 첫 번째 범위로 받는다. 기준 구현은 변경 전 초안을 복제해 `persist(draft)`가 성공한 뒤에만 메모리 상태를 교체하므로, 파일 저장 실패 시 이전 상태가 유지된다.

개발용 파일 어댑터는 비운영 환경에서 `B21_DEV_STORAGE=file`을 명시했을 때만 선택된다. `var/` 아래 JSON 하나를 임시 파일에 쓴 뒤 `rename`한다. 단일 프로세스 전제이며 운영 동시성·트랜잭션을 보장하지 않는다.

운영 저장소가 없거나 개발용 저장소를 켜지 않았을 때 `unconfigured-store.js`의 모든 메서드는 `503 STORAGE_NOT_CONFIGURED`를 던진다. 빈 목록이나 성공 응답으로 대체하지 않는다.

## 4. 인증 계약

운영 어댑터가 구현해야 할 형태:

```js
resolve(req) -> session | null
login({ accountId, schoolId }) -> { session, cookie }   // 운영 SSO에서는 별도 흐름으로 대체
switchSchool(session, schoolId) -> session
logout(session) -> cookie
```

세션은 최소한 `userId`, `name`, `role`, `schoolIds`, `activeSchoolId`, `schools`를 가진다. 사용자·역할·학교는 서명된 세션 또는 서버 측 세션 저장소에서만 결정하고, URL·요청 본문·화면 입력의 ID를 신뢰하지 않는다.

현재 미설정 어댑터(`not-configured-auth.js`)는 위 메서드 모두 503을 던진다. 설정이 완료된 운영 OIDC 어댑터(`oidc-auth.js`)는 `resolve`, `start`, `callback`, `logout`, `switchSchool` 계약을 구현하며, ThinkGrow issuer·클라이언트·callback·Firestore가 모두 준비된 경우에만 선택된다. 배포 계약은 저장소 루트 `docs/app-integration-contract.md` 4장에 정리되어 있다.

개발용 어댑터는 비운영 환경에서 `B21_DEV_AUTH=1`을 명시했을 때만 선택된다. `b21_session` 쿠키와 서버 저장소의 세션 레코드를 사용한다. 8시간 만료, 만료 시 세션 삭제, 로그아웃 시 삭제. 쿠키는 `HttpOnly; SameSite=Lax; Path=/`이고 운영에서만 `Secure`가 붙는다. 로그인에는 저장소가 필요하므로 `B21_DEV_STORAGE=file`이 함께 켜져야 실제 세션이 만들어지고, `/api/config`의 합성 계정 목록도 두 개발 모드가 모두 켜졌을 때만 노출된다.

## 5. 권한 판정

`accessFor()`는 세션의 `activeSchoolId`가 `schoolIds`에 포함되는지 먼저 확인한다.

- `school_admin`: 읽기·쓰기 허용
- `staff`: `grants`에 `(schoolId, userId)`가 있을 때만 읽기 허용, 쓰기는 항상 거부
- 그 외: 모두 거부

이 `staff` 규칙은 개발용 합성 위임을 검증하기 위한 내부 모델이다. 운영 OIDC RP는 `school_admin`만 세션으로 발급하며 `teacher` claim은 거부하므로, 운영에서 교사에게 B21 접근 권한이 생기지 않는다. 위임 정보를 OIDC claim에 연결하는 작업은 별도 승인이 필요하다.

라우터는 요청의 `school_id`, `role`을 읽지 않는다. 도메인 서비스는 `access.schoolId`만 저장소 범위로 사용한다. 다른 학교 ID를 URL에 넣어도 해당 학교 범위에서 찾지 못해 404가 된다.

## 6. 도메인 규칙

### 일정

- 필드: `title`(1–80자), `date`(실제 달력 날짜), `startTime`/`endTime`(선택, `HH:MM`), `category`(academic/event/exam/holiday/other), `note`(≤2000자)
- 종료 시각이 있으면 시작 시각이 필요하고, 종료는 시작보다 늦어야 한다.
- 생성 시 `history[0] = { action: 'created', by, at }`
- 수정 시 변경된 필드만 `changes`에 기록하고 `updatedBy`/`updatedAt`을 갱신한다. 변경이 없으면 이력을 추가하지 않는다.
- 삭제 시 레코드를 제거하고 `audit`에 `action: 'deleted'`, 삭제자, 시각, 스냅샷을 남긴다.

### 급식

- 필드: `date`, `mealType`(breakfast/lunch/dinner/snack), `menu`(1–2000자), `note`(≤1000자)
- `(schoolId, date, mealType)` 조합은 유일하다. 생성·수정 시 중복이면 `409 DUPLICATE_MEAL`.
- 이력·감사 규칙은 일정과 같다.
- 영양·알레르기·건강 정보 필드는 존재하지 않는다.

### 시간

날짜는 한국 시간의 달력 날짜(`YYYY-MM-DD`), 시각은 한국 시간 벽시계(`HH:MM`)로 저장한다. 서버의 로컬 시간대와 무관하게 `Intl.DateTimeFormat`의 `Asia/Seoul`로 오늘·이번 달을 계산한다. 달력 계산은 `Date.UTC`만 사용해 서머타임·로컬 시간대 영향을 받지 않는다.

## 7. HTTP·보안

- JSON 본문 제한 64KB, `application/json`만 허용, 객체만 허용
- 정적 파일은 `path.resolve` 후 `public/` 내부인지 확인하고, 디렉터리·없는 파일은 404
- CSP: `default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'`
- `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`
- API 응답은 `Cache-Control: no-store`
- 상태 변경 요청은 `Origin` 필수. `B21_PUBLIC_ORIGIN`이 있으면 그 값과, 없으면 요청의 scheme·Host와 비교한다.

## 8. 오류 코드

| 코드 | 상태 | 의미 |
|---|---|---|
| `AUTH_REQUIRED` | 401 | 세션 없음 |
| `AUTH_NOT_CONFIGURED` | 503 | 인증 미설정(운영 미연결 또는 개발용 인증 플래그 없음) |
| `STORAGE_NOT_CONFIGURED` | 503 | 저장소 미설정(운영 미연결 또는 개발용 저장소 플래그 없음) |
| `SCHOOL_NOT_ALLOWED` | 403 | 세션에 없는 학교로 전환 시도 |
| `SCHOOL_SCOPE_INVALID` | 403 | 활성 학교가 세션 소속과 불일치 |
| `STAFF_NOT_DELEGATED` | 403 | 교직원 열람 위임 없음 |
| `WRITE_NOT_ALLOWED` / `READ_NOT_ALLOWED` | 403 | 역할상 쓰기·읽기 불가 |
| `VALIDATION_ERROR` | 400 | 필드 검증 실패, `details.fields` |
| `DUPLICATE_MEAL` | 409 | 날짜·급식 구분 중복 |
| `SCHEDULE_NOT_FOUND` / `MEAL_NOT_FOUND` | 404 | 학교 범위에서 찾지 못함 |
| `ORIGIN_REQUIRED` / `ORIGIN_NOT_ALLOWED` | 403 | 상태 변경 요청 출처 불일치 |
| `PAYLOAD_TOO_LARGE` | 413 | 64KB 초과 |
| `UNSUPPORTED_MEDIA_TYPE` | 415 | JSON이 아닌 본문 |
| `INVALID_JSON` | 400 | JSON 형식 오류 |
| `METHOD_NOT_ALLOWED` | 405 | 지원하지 않는 메서드 |
| `INTERNAL_ERROR` | 500 | 처리되지 않은 서버 오류 |

## 9. 화면 구조

`public/app.js`는 단일 페이지로 동작하며 서버가 반환한 권한(`permissions`)으로 관리 버튼을 표시한다. 자료는 월 단위로 받아 달력·목록을 그리고, 날짜 선택은 클라이언트에서 해당 월 자료를 필터링한다.

- 로그인 전: 로그인 안내. 개발용 인증과 파일 저장이 모두 켜진 경우에만 합성 계정 버튼
- 확인 실패: `다시 확인` 버튼이 있는 오류 안내
- 권한 없음: 교직원 위임 안내와 재확인
- 일정: 달력 + 선택 날짜 목록 + 등록/수정 다이얼로그
- 급식: 월/날짜 필터 + 목록 + 등록/수정 다이얼로그
- 저장 중 버튼 비활성화, 성공·실패·네트워크 오류 문구, 필드별 오류, 취소 버튼

`localStorage`/`sessionStorage`는 사용하지 않는다. 화면은 서버 API만 호출한다.

## 10. 알려진 한계

- 운영 인증·운영 저장소·교직원 위임 관리 UI가 없다. 운영 모드에서는 보호 기능이 전부 503이다.
- 앱 카탈로그의 B21 항목과 이 앱의 배포 주소는 연결되지 않았다. 카탈로그·SSO 변경은 이번 범위 밖이다.
- 페이지네이션, 전문 검색, 첨부 파일, 일괄 등록, 시간대별 반복 일정은 없다.
- 실시간 동시 편집 충돌 감지(낙관적 잠금)가 없다. 마지막 저장이 이긴다.
- 감사 로그 조회 UI가 없다. 저장소의 `audit` 기록만 남는다.
- 실제 브라우저·태블릿·스크린리더·리버스 프록시 환경에서 검증하지 않았다.
