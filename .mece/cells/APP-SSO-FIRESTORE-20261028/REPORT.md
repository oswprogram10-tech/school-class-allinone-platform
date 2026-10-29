# B21/B22 SSO·Firestore 운영 준비 결과

## 범위와 결정

사용자 승인 범위에 따라 B21·B22를 ThinkGrow OIDC와 앱별 Firestore named database로 연결할 소스·문서를 준비했다. Cloud Run 서비스, named database, IAM, Secret Manager 비밀, 운영 사용자 데이터는 생성·변경하지 않았다. 배포, 카탈로그 공개, commit/push도 하지 않았다.

- Cloud Run 서비스는 앱별로 분리하고 `us-central1`에서 HTTPS `run.app` origin을 쓴다.
- Firestore named database는 각각 `b21-school-operations`, `b22-transition-support`; 리전은 Seoul `asia-northeast3`이다.
- ThinkGrow Cloud `__session`만 `SameSite=Lax`로 설정하고 emulator/local은 `Strict`로 유지한다.
- OIDC Authorization Code + PKCE S256, state/nonce, 짧은 단회용 코드, 백채널 token exchange, 앱별 HttpOnly/Secure/Lax 쿠키를 사용한다.

## 구현

- ThinkGrow `/api/oidc/*` issuer/discovery/JWKS/authorize/token/userinfo 라우트와 역할별 제한을 추가했다. claims는 기존 ThinkGrow 세션에서만 얻으며, `school_id` 외에 학년·보호자 관계·학생 전환 자격은 새로 만들지 않는다.
- B21 OIDC RP와 B22 OIDC RP를 추가했다. 세션·인증 흐름 문서는 각자의 전용 named DB에 저장하고 raw app session token은 저장하지 않는다.
- B21 운영 OIDC는 활성 학교 소속 `school_admin` claim만 받는다. `teacher` claim과 학교 소속이 없는 계정은 거부하며, 내부 `staff` 위임 모델은 개발용 합성 검증에만 남긴다. 앱 카탈로그의 B21 `audience`/`audienceRoles`도 `school_admin`으로 맞췄다.
- ThinkGrow OIDC issuer도 `teacher` claim을 B22에만 발급하도록 제한했다. B22는 그대로 교사를 `staff`, 학생을 `student`로만 매핑하고 `school_admin`은 거부한다.
- B21·B22 운영 Firestore 어댑터는 정확한 DB ID와 명시적 GCP project ID를 요구하며 운영 설정 누락 시 fail-closed로 유지한다.
- B22는 ThinkGrow `teacher`만 `staff`, `student`만 `student`로 매핑한다. `school_admin`을 학교 liaison으로 승격하지 않는다. OIDC 인증 오류는 401/403을 유지한다.
- B21 식단 날짜 슬롯 중복 방지와 날짜 이동을 트랜잭션 처리한다. 운영 Firestore에서 일정·식단 삭제와 감사 스냅샷을 같은 트랜잭션에 기록한다.
- 두 Dockerfile이 lockfile 기준 운영 의존성을 설치하도록 수정했다.
- B21/B22 README, 공통 진입 계약, 단계별 운영 설정 가이드를 갱신했다.

## 의존성 검토

- `openid-client@6.8.8` (MIT): OIDC RP metadata discovery, Authorization Code/PKCE 검증에 사용.
- `@google-cloud/firestore@9.1.0` (Apache-2.0): 앱별 서버 Firestore named DB 접근에 사용.
- ThinkGrow issuer는 새 패키지를 추가하지 않고 기존 `cryptography` 의존성으로 RS256 서명을 처리한다. Authlib는 최종 구현에서 사용하지 않아 requirements에서 제거했다. 임시 조사 패키지 `.mece/cells/APP-SSO-FIRESTORE-20261028/pydeps`도 삭제했다.
- 설치 시 transitive `glob@10.5.0` 지원 종료 경고가 관찰됐다. 이번 셀에서는 major override나 별도 `npm audit`을 하지 않았다. 배포 dependency audit에서 다시 확인할 항목이다.

## 검증

상세 명령과 결과는 [실행 로그](../../runs/APP-SSO-FIRESTORE-20261028.md)에 기록했다.

- B21: 54개 테스트 통과. 앱 인증·권한·전용 DB 설정·합성 Firestore 트랜잭션 adapter fake와 B21 OIDC start/callback·관리자 전용 역할·잘못된 callback·만료/재사용 flow·로그아웃 7개 시나리오 포함.
- B22: 36개 테스트 통과. API 인증 오류 상태·전용 DB 설정·합성 Firestore adapter fake와 B22 OIDC start/callback·교사/학생 매핑·school_admin 거부·만료/재사용 flow·로그아웃 7개 시나리오 포함.
- ThinkGrow OIDC 정책: 합성 role mapping과 Cloud Lax/local Strict 쿠키 4개 테스트 통과. `teacher`의 B21 거부와 B22 허용을 확인했다.
- 앱 런처·카탈로그: `node --test tests/test_app_launcher.js`의 27개 합성 시나리오 통과. B21 `audienceRoles`/`eligibleRoles`가 `school_admin`만 포함하고 B22가 `teacher`/`student`만 포함하는지 확인했다.
- 변경 JS `node --check`, Python AST syntax check, `git diff --check` 통과. Git은 기존 CRLF 변환 안내만 출력했다.
- 실제 Firebase/Firestore/Cloud Run/브라우저 로그인은 실행하지 않았다.

## 앱 목록 안내 문구 후속 정리

통합 검수에서 앱 준비 안내가 항상 `SSO 연결 안 됨`·`별도 로그인`이라고 고정되어, 배포 후 ThinkGrow OIDC 흐름과 모순될 수 있음을 확인했다. `cloud/site/apps.html`은 현재·향후 상태가 바뀌어도 오해가 없도록 카드의 준비 상태를 기준으로 안내하고, 사용 가능 앱은 `ThinkGrow로 로그인` 후 앱으로 돌아오는 흐름으로 설명한다. `cloud/site/apps.js`의 사용 가능 카드 문구도 같은 흐름에 맞췄다. `tests/test_app_launcher.js`에서 이전 문구가 다시 들어오지 않고 새 안내가 표시되는지 검증했다. 앱 런처 합성 시나리오 27개가 통과했고, `git diff --check`도 오류 없이 완료됐다. 이 안내 수정은 정적 Hosting 소스만 바꾸며 Hosting 빌드·배포나 Cloud 자원 변경은 하지 않았다.

## 운영 전 남은 작업

1. Cloud Run 두 서비스와 서울 named database를 만든다. 두 DB는 기본 무료 할당 데이터베이스에 포함되지 않으며 사용량에 따라 과금된다. TTL 삭제도 비용이 발생할 수 있으므로 예산·결제 설정을 먼저 확인한다.
2. `b21-app-runtime`, `b22-app-runtime` 서비스 계정을 분리하고 `roles/datastore.user`에 database-name IAM condition을 둔다. project 상속/기존 권한이 다른 DB 접근을 허용하지 않는지도 확인한다.
3. 실제 `run.app` origin을 받은 뒤 각 OIDC callback을 등록한다. ThinkGrow 서명 private key와 앱별 client secret은 Secret Manager에 저장하고 서비스별로 필요한 secret만 읽도록 한다.
4. `docs/app-sso-firestore-deployment.md`의 TTL 정책과 예산·백업 단계를 검토하고 합성 canary로 own-DB 허용·cross-DB 거부를 확인한다.
5. issuer discovery/JWKS부터 실계정 승인 검증까지 수행하고, 각 앱 API·로그아웃·세션 만료를 확인한다. 성공 후에만 앱 카탈로그의 `planned`를 `available`로 바꾼다.

제품 범위의 별도 미결정 사항: B21 교직원 위임을 관리할 운영 UI와 OIDC claim 연결(연결 전까지 B21은 `school_admin`만 허용), B22 학생 학년/전환 자격의 신뢰 가능한 원천, 실제 백업·복구 및 모바일 브라우저 검증. 이번 작업은 이 값이나 권한을 추론하지 않는다.
