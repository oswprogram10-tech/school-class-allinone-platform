# UI-PLT-01 웹 앱 디자인 기반: 토큰, 밝게·어둡게 전환, 공통 요소, 로그인·머리글

## 목표
교사·학생 웹 앱이 함께 쓰는 `학생용_프로그램/essay.css`를 `docs/design/design-system.md`와 `docs/design/tokens.json` 기준으로 다시 세우고, 밝게·어둡게 전환을 넣는다. 이 카드는 **모든 화면에 공통인 부분**(토큰, 기본 요소, 머리글·메뉴, 로그인 화면)만 다룬다. 화면별 정리는 UI-PLT-02(교사), UI-PLT-03(학생)이 이어서 한다.

먼저 `docs/design/design-system.md`를 끝까지 읽는다.

## 현재 상태
- 교사 `교사용_프로그램/essay.html`, 학생 `학생용_프로그램/essay.html` 둘 다 `/학생용_프로그램/essay.css` 하나를 쓴다(90KB). `:root`가 두 군데(1행, 642행 근처) 있고 하드코딩 색이 148개 이상, `:focus-visible` 색도 두 가지다. 어두운 화면 규칙은 없다.
- 머리글: `<header class="app-header"><div class="header-inner">` 안에 `#brand-home`, `#primary-nav`, `.header-user`(`#identity`, `#logout`).
- 로그인: `#auth.login-shell` 안에 `.login-story`와 `.login-panel`(`#login-form`).
- `essay-app.js`는 빌드 산출물이다(커밋 안 됨). 소스는 `학생용_프로그램/essay*.js`, `cloud/site/cloud-*.js`이고 `scripts/firebase_prepare.py`의 `essay_bundle()`이 묶는다.
- **위험:** `scripts/firebase_prepare.py`는 essay.js·essay-setup.js·essay-stage4.js·essay.html의 정확한 문자열을 `.replace()`로 바꾼다(79~100행, `cloud_teacher_page` 136행~, `cloud_student_page` 152행~). 문자열이 달라지면 조용히 아무 일도 안 일어나고 빌드는 통과한다.

## 구현 결정
1. **토큰**: `essay.css` 맨 위에 design-system.md 2절 형식으로 `tokens.json`의 모든 토큰을 넣는다. 기존 두 `:root` 블록의 변수(`--ink`, `--muted`, `--green`, `--paper`, `--line`, `--app-bg`, `--surface`, `--surface-muted`, `--ink-strong`, `--line-strong`, `--nav-hover`, `--focus`, `--accent` 등)는 남기되 값을 새 토큰 참조로 바꾼다. 기존 `color-scheme: light` 고정은 지운다.
2. **하드코딩 색 정리 범위**: 이 카드에서는 `body`, 제목, `button`·`.btn` 계열, `input/select/textarea`, `.card`, `#notice`와 알림 줄, `table`, 머리글(`.app-header`, `.primary-nav`, `.nav-item`, `.nav-dropdown*`, `.header-user`), 로그인(`.login-shell`, `.login-story*`, `.login-panel*`, `.auth-boot*`)의 규칙만 토큰으로 바꾼다. 나머지 화면별 규칙의 색은 UI-PLT-02/03이 바꾼다. 단, **어두운 화면에서 글자가 안 보이는 곳**(밝은 배경 고정 + 토큰 글자색 같은 조합)이 생기면 이 카드에서 최소한으로 고친다.
3. **초점 표시**: `:focus-visible` 규칙을 하나로 합친다(design-system.md 4절).
4. **새 파일 `학생용_프로그램/theme.js`** (의존성 없음, 1KB 안팎):
   - 즉시 실행: `localStorage["thinkgrow-theme"]`를 읽어 `"dark"`면 `document.documentElement.dataset.theme="dark"`, 아니면 `"light"`. `try/catch`.
   - `DOMContentLoaded`에서 `#theme-toggle`이 있으면 연결: 누를 때 전환·저장, `aria-pressed`와 글자("어두운 화면"/"밝은 화면") 갱신.
   - 전역 이름은 `window.ThinkGrowTheme = {get(), set(theme)}` 하나만.
5. **페이지에 넣기**: `<script src="/학생용_프로그램/theme.js"></script>`를 `<link rel="stylesheet" ...essay.css>` 바로 다음 줄에 넣는다(defer 없이, 깜박임 방지). 대상: `교사용_프로그램/essay.html`, `학생용_프로그램/essay.html`, `cloud/site/` 중 essay.css를 쓰는 페이지(`cloud-games.html`, `vote.html`, `student-entry.html`, `email-verification.html`). 전환 버튼 `<button id="theme-toggle" class="theme-toggle" type="button" aria-pressed="false">어두운 화면</button>`은 교사·학생 essay.html의 `.header-user` 안 `#logout` 앞에 넣는다. 로그인 전에도 보여야 하므로 머리글이 로그인 전에 숨겨지면 로그인 화면 오른쪽 위에도 보이게 CSS로 처리한다(버튼은 하나만 둔다).
   - LAN 서버(`서버/start_server.py`)도 `학생용_프로그램/` 파일을 그대로 내보내는지 확인하고, 내보내지 않으면 멈추고 묻는다.
6. **빌드 문자열 바꾸기를 엄격하게**: `scripts/firebase_prepare.py`에 `def must_replace(text, old, new, label)`을 만들어, `old`가 없으면 `ValueError(f"Build patch anchor missing: {label}")`를 낸다. 79~100행의 모든 `module["source"].replace(...)`와 `cloud_student_page`의 세 `replace`, `cloud_teacher_page`의 `re.sub`(login-context)에 적용한다. `cloud_teacher_page`의 "로그인 ID" 세 가지 변형은 서로 대안이므로 **셋 중 하나 이상** 바뀌었는지 확인한다. `SIGNUP_DETAILS.sub`도 바뀐 횟수가 1인지 확인한다(`subn`).
7. **화면 사진 스크립트 `tests/capture_ui_screens.js`** (Playwright, 합성 데이터만):
   - `tests/run_browser_35.js`가 LAN 서버와 합성 교사·학생을 준비하는 방식을 그대로 따른다(임시 DB 경로, loopback 전용). 그 파일은 고치지 않는다.
   - 인자 `--card <ID>`와 `--screens <이름,...>`. 결과는 `docs/ui-screens/<ID>/<화면>-<light|dark>-<1280|390>.png`.
   - 테마는 `localStorage.setItem('thinkgrow-theme', ...)` 후 새로고침으로 바꾼다.
   - 이 카드에서 만드는 화면: `teacher-login`, `student-login`, `teacher-dashboard`(머리글·메뉴가 보이는 상태), `teacher-nav-open`(메뉴 하나 펼친 상태).
   - 다음 카드가 화면을 추가하기 쉽게 화면 정의를 `const SCREENS = { name: async (page) => {...} }` 한 곳에 둔다.

## 건드리지 말 것
- 아래 id·class·문구는 그대로 둔다(시험이 찾는다): `hero-title`, `login-form`(정확히 `<form id="login-form" method="post">`), `auth`, `auth-boot`, `workspace`, `notice`, `cloud-signup-ui`, `recovery-form`, `primary-nav`, `brand-home`, `login-shell`, `login-story`, `login-panel`, `login-panel-inner`, `email-verification-link`, `toolkit-launcher`, `toolkit-panel-overlay`, `primary-nav-teacher-learn-menu`, `primary-nav-teacher-settings-menu`, `nav-item`, `nav-dropdown`, `nav-dropdown-inner`, `dashboard-metric`, `dashboard-toolkit-action`, `toolkit-panel-head`, `data-assignment-id`, `student-login`, `cloud-game-link`, `cloud-vote-link`.
- `firebase_prepare.py`가 찾는 문자열(구현 결정 6의 대상)은 essay.js·essay-setup.js·essay-stage4.js·essay.html에서 **한 글자도 바꾸지 않는다**.
- 화면 동작, API 호출, `essay*.js`의 로직. 이 카드에서 JS는 `theme.js`, `capture_ui_screens.js`, `firebase_prepare.py`만 고친다.
- `cloud/site/index.html`(공개 홈), `cloud/site/vendor/`, `cloud/deployment-state.json`, `graphify-out/`.
- 외부 글꼴·CDN 추가 금지. 배포·푸시 금지.

## 테스트
- 새 `tests/test_build_patch_anchors.py`:
  - `test_current_sources_build_without_missing_anchor`: 실제 저장소로 `prepare()`가 예외 없이 끝난다(임시 `dist/` 하위 폴더).
  - `test_missing_essay_anchor_fails_build`: 임시 복사본의 essay.js에서 `"async function render(view=currentView) {"`를 바꾸면 `ValueError`에 `Build patch anchor missing`.
  - `test_missing_student_page_anchor_fails_build`: 학생 essay.html의 접속 코드 `<label>`을 바꾸면 실패.
- 새 `tests/test_design_tokens.py`: `docs/design/tokens.json`의 모든 `fixed`·`themed.light` 값이 essay.css의 첫 `:root` 블록에, `themed.dark` 값이 `:root[data-theme="dark"]` 블록에 같은 값으로 있다(공백 무시 비교). `theme.js`가 기본값 `"light"`와 키 `"thinkgrow-theme"`를 쓴다.
- 실행(이 PC에서는 `python -m unittest tests.xxx`가 충돌하므로 이 방식만):
  `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "<파일명>.py"`
  대상: `test_firebase_foundation.py`, `test_build_patch_anchors.py`, `test_design_tokens.py`, `test_branch_web_ui_release.py`
- node: `node tests/test_firebase_cloud_ui.js`, `node tests/test_picture_password_ui.js`. Playwright가 필요한 `tests/run_browser_35.js`는 돌려 보고, 브라우저나 서버 준비가 안 되면 고치려 하지 말고 그 사실을 보고한다.
- 화면 사진: `node tests/capture_ui_screens.js --card UI-PLT-01 --screens teacher-login,student-login,teacher-dashboard,teacher-nav-open`.

## 완료 확인
- [ ] 위 Python 시험 4개, node 시험 2개 통과(실패는 원인과 함께 보고)
- [ ] `docs/ui-screens/UI-PLT-01/`에 16장(4화면 × 밝게·어둡게 × 1280·390)
- [ ] 어두운 화면에서 읽을 수 없는 글자·보이지 않는 입력칸이 없음(사진으로 확인)
- [ ] 390px 폭에서 가로 스크롤 없음
- [ ] `.mece/cells/UI-PLT-01/REPORT.md`에 결과, 바꾼 파일, 남은 하드코딩 색 개수(전·후), 사진 목록 기록
- [ ] 커밋 1개
