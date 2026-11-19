# 카드 B22-open — 앱 목록에서 B22가 열리지 않는 문제 (2026-11-20)

근거: `docs/design/backlog-z-plan-2026-11-19.md`의 "확인: B22 앱이 열리지 않는 원인".
- 브랜치: `task/Z-sonnet`. Z7 뒤(8265e011)에서 이어 갑니다.
- 앱은 초등 전용입니다. 게임 파일은 건드리지 않습니다.

## 조사 결과 (2026-11-20, 실서버 읽기만)
- B22 서비스(`b22-transition-support`)는 정상입니다.
  - 첫 화면 200
  - `/api/config`: `auth_mode=thinkgrow_oidc`, `auth_configured=true`, `storage_configured=true`
  - `/api/auth/oidc/start`는 302로 본체 `/api/oidc/authorize`로 보냅니다.
- 막히는 곳은 본체 `cloud/oidc_provider.py`의 `/api/oidc/authorize`입니다. 실패하면 **브라우저 화면에 JSON 글자만 나옵니다.**
  - 로그인 쿠키가 없으면 401 `{"error":"AUTH_REQUIRED",…}`
  - 교사 계정에 활성 학교 소속이 없으면 403 `OIDC_MEMBERSHIP_REQUIRED`
  - 역할이 맞지 않으면 403 `OIDC_ROLE_NOT_ALLOWED`
  - 운영 기록: 2026-11-06 실제 사용자 요청이 authorize에서 403이었습니다.
- 로그인 화면(`학생용_프로그램/essay.js` 6311행 근처)의 `next`는 `/marketplace.html`만 받습니다. 그래서 로그인한 뒤 B22로 돌아갈 수 없습니다.

## 구현 결정

### 1. authorize 실패를 사람이 읽는 화면으로 (`cloud/oidc_provider.py`)
- 요청 검사(client_id, redirect_uri, scope 등)에서 실패하는 400은 **지금처럼 JSON**입니다. 잘못 만든 요청이므로 앱으로 돌려보내지 않습니다.
- 그 검사를 통과한 뒤 `IdentityError`가 나면, 요청 `Accept`에 `text/html`이 있을 때만 HTML 안내 화면을 돌려줍니다. 없으면 지금처럼 JSON입니다(기존 시험 호환).
  - 상태 코드는 그대로입니다(401, 403).
  - 헤더: `Content-Type: text/html; charset=utf-8`, `Cache-Control: no-store`, `X-Frame-Options: DENY`, `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`
  - 화면은 서버에서 만든 작은 정적 HTML입니다. 외부 파일과 스크립트는 쓰지 않습니다.
    - 사용자 입력은 넣지 않습니다. 넣어야 하면 `html.escape`를 씁니다.
    - 밝은 바탕에 진한 글자이고, 390px에서도 넘치지 않습니다.
- 문구(코드별)
  - `AUTH_REQUIRED`(401)
    - 제목 "생각쑥쑥에 먼저 로그인해 주세요"
    - 본문 "이 앱은 생각쑥쑥 계정으로 들어갑니다. 로그인한 뒤 다시 열어 주세요."
    - 버튼 1, 교사: '교사로 로그인'. `/교사용_프로그램/essay.html?next=<지금 authorize 경로와 쿼리, URL 인코딩>`으로 갑니다. 교사 로그인 페이지 실제 경로는 marketplace.js `gotoLogin`이 쓰는 것과 같게 합니다.
    - 버튼 2, 학생: '학생으로 로그인'. 학생 로그인 화면 경로로 갑니다. 학생 쪽에 `next` 처리가 없으면 `next` 없이 링크만 둡니다. 확인하고 보고하세요.
  - `OIDC_MEMBERSHIP_REQUIRED`(403)
    - 제목 "학교 소속 확인이 필요합니다"
    - 본문 "이 앱은 학교 소속이 확인된 선생님만 쓸 수 있습니다. 생각쑥쑥에서 학교 가입을 신청하고 학교 관리자의 승인을 받은 뒤 다시 열어 주세요."
    - 교사 화면에서 학교 가입을 신청하는 실제 메뉴 이름을 찾아 문구에 넣습니다(예: '설정 → 학교 소속'). 없으면 위 문구 그대로 두고 보고합니다.
    - 버튼 '생각쑥쑥으로 돌아가기'(교사 화면).
  - `OIDC_ROLE_NOT_ALLOWED`(403)
    - 제목 "이 계정으로는 열 수 없는 앱입니다"
    - 본문 "선생님과 학생 계정만 이 앱을 쓸 수 있습니다."
    - 버튼 '앱 목록으로'(`/apps.html`)
  - 그 밖의 IdentityError
    - 제목 "앱을 열 수 없습니다"
    - 본문 "잠시 뒤 다시 시도해 주세요. 계속되면 학교 관리자에게 알려 주세요."
    - 버튼 '앱 목록으로'
- OIDC 규격대로 `redirect_uri?error=access_denied`로 돌려보내는 방식은 이번에 하지 않습니다. B22 콜백에 오류 화면이 따로 없기 때문입니다.

### 2. 로그인 뒤 돌아가기 (`학생용_프로그램/essay.js`)
- 교사 로그인 성공 뒤 `next` 허용 목록에 `/api/oidc/authorize?…`를 더합니다.
  - 정규식: `^\/api\/oidc\/authorize\?[^#]*$`. 같은 사이트 경로만 받습니다. `//`로 시작하거나 스킴이 있으면 거절합니다.
  - 기존 `/marketplace.html` 규칙은 그대로 둡니다.
- 안전성: authorize가 client_id와 redirect_uri를 등록값과 정확히 비교하므로, 등록된 앱으로만 갈 수 있습니다.
- 온라인 빌드(`scripts/firebase_prepare.py`)가 이 줄을 replace로 바꾸는지 확인하고, 깨지는 anchor가 있으면 맞춥니다.

## 건드리지 말 것
- 게임 파일, `cloud/deployment-state.json`, `graphify-out/`
- `apps/b22-transition-support/`, `apps/b21-school-operations/`(별도 배포 앱)
- OIDC 토큰·서명·client 설정, `_claims_for`의 권한 규칙(학교 소속 필수는 그대로)
- 실서버 설정, Secret Manager, IAM

## 시험
- Python: 기존 OIDC 시험(`tests/test_*oidc*`)을 찾아 그 방식을 따릅니다.
  - Accept가 text/html이면 401 HTML이 나오고, 교사 로그인 링크의 `next`가 authorize 경로입니다.
  - 403 MEMBERSHIP과 ROLE 화면의 제목이 맞습니다.
  - CSP와 no-store 헤더가 있습니다.
  - Accept가 없으면 지금처럼 JSON입니다.
  - 잘못된 client_id는 Accept와 상관없이 400 JSON입니다.
  - 화면에 `<script`가 없습니다.
- node: `next` 허용 규칙. `/api/oidc/authorize?client_id=x`는 통과하고, `//evil.example/api/oidc/authorize?`, `https://evil/…`, `/api/oidc/token?`은 거절합니다.
  - 테스트하기 쉽게 허용 판정을 작은 함수(`safeLoginNext(value)`)로 떼어도 됩니다.
- 기존 시험 다시 돌리기: OIDC 관련 Python 시험, `test_firebase_build_source.py`, `test_essay_browser.js`, `test_firebase_cloud_ui.js`
- 실서버 요청은 0입니다. `tests/run_firebase_live.js` 등 live 시험은 돌리지 않습니다.

## 완료 조건
- 위 시험이 모두 통과합니다.
- 커밋은 `task/Z-sonnet`에 합니다. 푸시, 병합, 브랜치 전환은 하지 않습니다.
- 배포는 사용자가 합니다.
