# B21·B22 앱 진입·연동 계약

최종 갱신: 2026-10-29

이 문서는 생각쑥쑥 본체와 독립 배포되는 B21 학교 운영 앱, B22 중학교 전환 지원 앱 사이의 **공통 진입 기반** 계약을 정의한다. 독립 앱의 업무 기능은 `apps/` 아래에서 관리하며, 이 문서는 공통 연결에 집중한다.

2026-10-29 보강: 사용자가 학년 정보의 교사 직접 관리를 확정했다. 본체의 대표 교사가 학급의 학교급·학년도·학년·학기를 저장하고, B22 로그인 콜백이 B22 교사 전용 `/api/oidc/b22-roster`에서 대상 학급의 최소 명부를 확인한다. 이 명부는 토큰을 보관하지 않는 서버 세션 안에서 5분간 신규 그룹·학생 배정에 사용된다. 생년월일·학년·학교를 학생 입력이나 학급 이름으로 추정하지 않는다. 상세 구현과 개통 순서는 [`b21-b22-release-2026-10-29.md`](b21-b22-release-2026-10-29.md)에 기록한다.

## 1. 이번에 구현한 범위

- 로그인된 사용자가 `/apps.html`에서 이용 가능한 앱과 준비 상태를 확인한다.
- 앱 목록은 `cloud/site/apps-catalog.js` 한 곳에서 관리한다.
- 로그인한 교사·학생 화면의 내비게이션에 `앱 → 앱 목록` 진입점을 추가한다(클라우드 번들 전용).
- 학교 관리자 화면 상단에 `앱 목록` 링크를 추가한다.
- 앱 주소가 없거나 HTTPS가 아니면 **준비 중**으로 표시하고 링크를 만들지 않는다.
- B21·B22의 ThinkGrow OIDC 로그인 연결 코드를 준비했다. 비밀값·Cloud Run URL·named database가 배포 환경에 설정되기 전까지는 fail-closed 상태를 유지한다.
- B21·B22는 각자 지정된 Seoul Firestore named database와 서버 세션 어댑터를 사용하도록 구성했다.

이번 범위에서 제공하지 않는 것: 보호자 접근, 학년 자동 판별, 앱 간 학습 기록 자동 이전.

2026-10-29 운영 상태: 앱별 Cloud Run 서비스·서울 Firestore·전용 실행 계정·Secret Manager·일일 백업이 생성됐다. OIDC 인증 인코딩 수정을 배포했고 앱에 설치된 실제 클라이언트 라이브러리로 정상·잘못된 비밀 검사를 확인했다. 합성 활성 교사 검증에서 본체 세션·B22 SSO·학급 위조 차단·로그아웃을 통과하고 시험 자료 정리를 확인했다. 앱 목록의 교사 항목은 B22, 학교 관리자 항목은 B21로 연결한다. 실제 학교 관리자와 학생의 별도 로그인은 현장 계정으로 추가 확인할 수 있으며, 합성 교사 검증을 해당 역할의 운영 검증으로 간주하지 않는다.

## 2. 앱 카탈로그

파일: `cloud/site/apps-catalog.js` (유일한 앱 주소 원본)

| 앱 ID | 표시 코드 | 첫 출시 예정 기능 | 의도한 이용 대상 | 현재 화면에 표시하는 역할 | 상태 |
|---|---|---|---|---|---|
| `b21-school-operations` | B21 | 학교 일정, 급식 | 활성 학교 소속 학교 관리자 | `school_admin` | `available` |
| `b22-transition-support` | B22 | 중학교 생활 준비, 입학 후 적응 | 전환 대상 학생, 담당 교직원 | `student`, `teacher` | `available` |

### 2.1 상태 값

| 값 | 의미 | 링크 |
|---|---|---|
| `planned` | 아직 배포되지 않았거나 주소가 설정되지 않음 | 만들지 않음, `준비 중` |
| `available` | 배포되었고 HTTPS 주소가 유효함 | 새 탭 링크 |
| `paused` | 운영 중지 | 만들지 않음, `일시 중지` |

`available`이어도 `entryUrl`이 비어 있거나 `https:`가 아니거나 사용자 정보(`user:pass@`)가 들어 있으면 **자동으로 `planned`로 낮춘다.** 알 수 없는 상태 값도 `planned`로 처리한다. 이 판정은 `apps.js`와 `tests/test_app_launcher.js`에 고정되어 있다.

### 2.2 앱 주소 설정 방법

1. 해당 앱의 Cloud Run 서비스를 생성하고 할당된 기본 HTTPS `run.app` 주소를 확인한다. 직접 주소는 그 앱의 정식 진입점으로만 사용한다.
2. 운영 인증·저장소가 연결되고 API 권한·오류 동작을 검증하기 전까지 앱 상태를 `planned`로 유지한다.
3. 앱이 준비되면 `cloud/site/apps-catalog.js`에 확인된 HTTPS 주소를 입력하고 상태를 `available`로 바꾼다. URL에 인증 정보나 학생 식별자를 넣지 않는다.
4. `node --test tests/test_app_launcher.js`와 Hosting 준비 빌드를 실행한 뒤 앱 카탈로그 변경을 Hosting에 배포한다.
5. 각 앱 서비스와 카탈로그 배포를 검증한다. 이 절차 전에는 상태를 `planned`로 유지한다.

URL에는 토큰·세션 ID·이메일·학생 식별자를 넣지 않는다. 쿼리 문자열은 앱 자체의 공개 설정에만 사용하고, 인증 정보 전달 수단으로 쓰지 않는다.

## 3. 실제 인증·세션 계약

현재 온라인판은 `GET /api/essay/session`과 HTTP 전용 세션 쿠키 `__session`을 사용한다.

- 쿠키 속성: 클라우드 `__session`은 최상위 OIDC 로그인 이동을 위해 `Path=/; HttpOnly; SameSite=Lax; Secure; Max-Age=28800`(8시간)이다. 로컬·에뮬레이터는 `SameSite=Strict`를 유지한다. `Domain` 속성은 없어 호스트 전용이다.
- 세션 쿠키는 브라우저 JavaScript에서 읽을 수 없고, 응답 본문에도 토큰이 포함되지 않는다.
- 앱 목록 화면은 같은 출처의 세션 API만 호출하며, 사용자 정보를 URL·`localStorage`·`sessionStorage`에 저장하지 않는다.
- 한 브라우저에는 `__session` 쿠키가 하나뿐이므로 교사·학생·학교 관리자 세션을 동시에 유지하지 못한다. `/apps.html`은 항상 현재 쿠키의 역할을 그대로 보여 주며, 역할을 바꾸려면 해당 로그인 화면에서 다시 로그인해야 한다.

### 3.1 역할별로 실제 제공되는 필드

| 역할 | 확인 경로 | 실제 반환 필드 |
|---|---|---|
| 교사 `teacher` | `/api/essay/session` | `id`, `role`, `name`, `login`, `school_id`(없으면 `null`), `school_name`(없으면 `null`), `membership_status` |
| 학생 `student` | `/api/essay/session` | `id`, `role`, `name`, `login` |
| 학교 관리자 `school_admin` | `/api/essay/session` | `id`, `role`, `name`, `login`, `school_id`, `school_name`, `membership_status` |
| 보호자 `guardian` | `/api/essay/guardian/session` | `id`(Firebase uid), `role`, `name`, `login`(이메일) |

`sub`로 쓸 값은 `id`다. 단, 보호자의 `id`는 `app_user_id`가 아니라 Firebase uid이므로 학생·교사 ID와 같은 의미로 쓰지 않는다.

### 3.2 제공되지 않는 정보

다음 값은 현재 세션에 없으므로 **추정하거나 만들어 권한을 부여하지 않는다.**

- 학년·학기·학교급(초등/중등) 정보 → B22 대상 학년 판별 불가
- 학급 배치 정보 → 앱 진입 시 전달하지 않음
- B21 교직원 권한 위임 정보 → 학교 관리자 외 교사에게 B21 카드를 표시하지 않음
- B22 보호자 접근 권한, 보호자-학생 연결 정보 → 보호자에게 B22를 표시하지 않음
- 앱별 이용 동의·구독·라이선스 상태

### 3.3 표시와 인가의 분리

`eligibleRoles`는 **화면 표시 필터일 뿐**이다. 카드가 보인다고 앱 접근이 허용되지 않으며, 카드가 보이지 않는다고 서버 접근이 차단되지 않는다. 실제 접근 권한은 각 앱이 자기 서버에서 세션·역할·소속·학년을 다시 확인해야 한다.

생각쑥쑥은 B21·B22의 API를 대신 호출하거나 프록시하지 않는다.

앱 카탈로그 링크에는 사용자 값이나 토큰을 넣지 않는다. 사용자가 대상 앱에서 ThinkGrow 로그인을 선택하면 브라우저가 ThinkGrow OIDC 승인 주소로 이동한다. ThinkGrow의 서버가 `__session`을 확인하고 1회용 코드를 발급하며, 앱 서버가 백채널로 코드를 교환한 후 자기 도메인의 HttpOnly 세션 쿠키를 만든다.

## 4. SSO 구현과 배포 전제

### 4.1 ThinkGrow 세션 쿠키를 앱에 직접 공유할 수 없는 이유

- 세션 쿠키는 `schoolclassscorecheck.web.app`에만 유효한 **호스트 전용** 쿠키다.
- 앱 도메인이 별도이므로 ThinkGrow의 호스트 전용 쿠키는 앱 서버로 전송되지 않는다.
- `web.app`과 각 앱의 `run.app`은 서로 다른 사이트다. ThinkGrow의 `__session` 쿠키는 앱 주소로 전송되지 않는다.
- ThinkGrow 본체 API의 직접 Cloud Run 주소는 Firebase Hosting 경로와 별도 공개 주소이므로 앱의 신원 발급자나 신뢰 주소로 사용하지 않는다. B21·B22는 각자의 전용 Cloud Run 주소를 정식 서비스 주소로 사용하며, 각 앱 서버가 자체 인증과 권한을 검증해야 한다.
- 따라서 ThinkGrow 쿠키 공유, URL에 세션 토큰 삽입, `localStorage` 토큰 전달, 화면에서 역할만 확인하는 방식은 사용하지 않는다. 로그인된 사용자를 검증하기 위해 같은 사이트의 OIDC 리디렉션과 백채널 코드 교환을 구현했다.

### 4.2 구현된 로그인 계약

- ThinkGrow issuer는 `https://schoolclassscorecheck.web.app/api/oidc`이며 discovery, authorize, token, userinfo, JWKS 엔드포인트를 제공한다. `/api/**` Hosting rewrite가 기존 API 서비스로 전달한다.
- B21과 B22 각각 기밀 client ID/secret과 redirect URI를 쓴다. 운영 client secret과 RSA signing key는 Secret Manager에서 서비스 환경으로만 전달한다.
- Authorization Code Flow만 허용한다. `state`, `nonce`, PKCE `S256`, HTTPS와 redirect URI 완전 일치를 요구한다. 코드는 60초 만료·1회 사용이며 앱 서버만 client-secret 인증으로 교환한다. 액세스 토큰은 불투명 난수이고 5분 후 만료한다.
- ID token은 RS256으로 서명되며 `iss`, 단일 `aud`, `sub`, `name`, `role`, `nonce`, `iat`, `exp`, 필요할 때만 `school_id`를 포함한다. 학년, 학생-보호자 관계, 전환 적격성을 만들지 않는다.
- B21은 활성 학교 소속 `school_admin`만 받는다. 교직원 권한 위임은 운영 OIDC claim 원천에 연결되지 않았으므로 `teacher` claim으로 B21 세션을 발급하지 않는다. 내부 `staff` 권한 모델은 개발용 합성 데이터 검증에만 남아 있다. B22는 ThinkGrow 교사를 `staff`, 학생을 `student`로만 매핑한다. `school_admin`을 전환 담당자로 추론하지 않는다.
- 앱 세션은 B21 `b21_session`, B22 `b22_session`으로 각 앱의 호스트 전용 `HttpOnly; Secure; SameSite=Lax` 쿠키에 둔다. 세션·OIDC 임시 상태는 각 앱의 named database에 저장하며 토큰 원문은 저장소 문서 ID로 쓰지 않고 SHA-256 해시를 쓴다. 브라우저 저장소에는 인증 토큰을 두지 않는다.
- ThinkGrow 클라우드 `__session`은 최상위 이동 콜백에서만 필요한 `SameSite=Lax`로 변경했다. 로컬·에뮬레이터는 `Strict`다. 앱 로그아웃은 앱 세션을 폐기하며 ThinkGrow 본체 로그인까지 로그아웃시키지는 않는다.

### 4.3 운영 활성화 전 필요한 설정

OIDC 코드는 기본 비활성이다. 운영에서 사용하려면 각 서비스 URL 발급 후 정확한 callback URI를 정하고, ThinkGrow에 앱별 client ID/secret·서명 키를 Secret Manager로 넣어야 한다. B21·B22 전용 Firestore databases 및 각 Cloud Run 서비스 계정도 먼저 만들고 IAM을 제한해야 한다. 필요한 값과 순서는 [`app-sso-firestore-deployment.md`](app-sso-firestore-deployment.md)에 기록한다.

실제 Firebase 세션, 서비스 간 OIDC 리디렉션, Cloud Run, 운영 데이터베이스 연결은 이 셀에서 실행하지 않았다. 따라서 구현 소스의 합성 검증이 통과해도 운영 로그인이나 저장이 동작한다고 간주하지 않는다.

## 5. 역할·권한 판단 근거

| 앱 | 판단 근거 | 아직 없는 것 |
|---|---|---|
| B21 | `school_admin` 역할은 `schoolAdminMemberships`의 활성 소속과 `schools.status=active`로 서버가 확인한다. OIDC는 이 역할만 발급한다. | 교직원 권한 위임 모델과 OIDC claim 연결, 학교별 B21 이용 설정 |
| B22 | `student`·`teacher` 역할은 세션이 확인한다. | 학년·학기 정보, 전환 대상자 지정, 보호자 접근 결정 |

필요한 후속 승인:

- B21: 학교 관리자가 교직원에게 B21 이용 권한을 부여·철회하는 절차와 저장 위치. 플랫폼 운영자 승인 없이는 새 역할을 만들지 않는다.
- B22: 학생의 학년·전환 대상 여부를 어떤 원천(학교 명부, 보호자 동의, 교사 지정)으로 확인할지 결정. 보호자 접근은 별도 결정 전까지 제공하지 않는다.

## 6. 독립 배포 시 유지할 계약

- **앱 ID는 바뀌지 않는다.** `b21-school-operations`, `b22-transition-support`를 북마크·향후 권한·감사 기록의 안정 키로 쓴다.
- 각 앱은 **자체 출처(origin)·Cloud Run 서비스·저장소·백업·보존 정책·배포 파이프라인**을 가진다. 호스팅 방식은 앱별 Cloud Run 서비스와 Google이 할당하는 HTTPS `run.app` 주소다. 별도 도메인 구매를 전제로 하지 않는다.
- Cloud Run 앱 서비스 기준 리전은 `us-central1`, B21·B22의 앱 전용 Firestore named database 리전은 사용자가 선택한 서울 `asia-northeast3`다. DB ID는 `b21-school-operations`, `b22-transition-support`다. 두 서비스에는 별도 서비스 계정을 쓰고 자기 DB만 접근하도록 IAM을 제한한다.
- Cloud Run 진입 컨테이너는 서비스가 제공하는 `PORT`에서 `0.0.0.0`에 수신한다. 운영 모드는 B21 `B21_ENV=production`, B22 `B22_ENV=production`이며 개발 인증·로컬 파일 저장을 켜지 않는다. 최소 인스턴스는 0으로 두고, 용량·비용 경계는 실제 수업 부하를 시험한 뒤 조정한다.
- 운영 저장소는 명시적 `B21_STORAGE_TYPE=firestore` / `B22_STORAGE_TYPE=firestore`와 정확한 DB ID가 설정된 경우에만 선택한다. Cloud Run 인스턴스 파일 시스템은 운영 자료 저장소로 사용하지 않는다.
- OIDC 설정이 빠지면 보호 API는 fail-closed다. Client secret 및 ThinkGrow RS256 signing key는 Secret Manager로 연결하고 저장소, Docker 이미지, 정적 Hosting 파일에 넣지 않는다.
- 앱은 생각쑥쑥 Firestore를 직접 읽지 않는다. 서비스 계정 키를 브라우저에 두지 않는다.
- 생각쑥쑥 백업·복원 범위에 B21·B22 데이터를 넣지 않는다. 반대 방향도 같다.
- OIDC redirect URI는 실제 각 앱 HTTPS origin의 `/api/auth/oidc/callback`만 등록하고 운영·시험 주소를 섞지 않는다.
- 앱 주소를 바꿀 때는 `apps-catalog.js`만 수정하고, 이전 주소의 리디렉션·공지 계획을 함께 세운다.

## 7. 진입 화면 동작

| 상황 | 표시 |
|---|---|
| 로그인하지 않음 | 로그인 필요 안내와 교사·학생·학교 관리자 로그인 링크. 앱 카드는 표시하지 않음 |
| 교사 | B22 카드(준비 중). B21은 학교 관리자 권한이 아니므로 표시하지 않음 |
| 학생 | B22 카드(준비 중) |
| 학교 관리자 | B21 카드(준비 중) |
| 보호자 | 이용 가능한 앱 없음 안내. B22 보호자 접근은 미결정 |
| 보호자 세션 확인 실패(네트워크·5xx) | 보호자 로그인으로 단정하지 않고 확인 실패 안내와 `다시 확인` 버튼 |
| 세션 확인 실패(네트워크·5xx) | 확인 실패 안내와 `다시 확인` 버튼 |
| 앱 주소 없음/비HTTPS | `준비 중`, 비활성 버튼, 링크 없음 |

## 8. 검증과 한계

- 검증은 합성 카탈로그와 모의 DOM/VM으로 수행한다. `node --test tests/test_app_launcher.js`가 카탈로그 형태, URL 검증, 상태 강등, 역할 필터, 로그인·보호자·오류 화면, 클라우드 내비게이션 삽입을 확인한다. 실제 Firebase 로그인, 운영 계정, 실제 브라우저 팝업·리디렉션, 실제 앱 도메인은 확인하지 않았다.
- 앱 목록 Hosting 배포, Cloud Run 서비스 생성, 커밋·푸시, 새 도메인 구입은 하지 않았다. Dockerfile과 운영 환경 설정만 로컬에서 준비했다.
- OIDC는 배포를 위한 소스 연결까지 구현했지만 운영 설정과 통합 실행은 남아 있다. 역할 위임 운영 화면, 학년 판별, 보호자 접근도 남아 있다.
