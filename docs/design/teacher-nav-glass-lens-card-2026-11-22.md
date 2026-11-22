# 작업 카드 NAVLENS — 교사 내비게이션 바: 유리 트랙 + 렌즈

근거: `docs/design/ui-plan-requests-2026-11-22.md` 4번(내비게이션 바를 레퍼런스처럼).
레퍼런스는 snapblocks의 glass-tabs 영상이다. 유료 부품이므로 코드를 사거나 베끼지 않고 느낌만 참고해 새로 만든다. WebGL·외부 라이브러리는 쓰지 않는다.
사용자 결정(2026-11-22):
- 렌즈는 마우스를 올린 메뉴 묶음을 따라간다.
- 렌즈 끌기를 넣는다.
- 교사 이름과 로그아웃 버튼은 트랙 밖에 따로 두고 디자인만 맞춘다.

이 카드는 5번(하위 메뉴가 트랙에서 늘어나는 모양)과 3번(테마 스위치)보다 먼저 한다. 하위 메뉴 판의 모양은 이 카드에서 바꾸지 않는다.

## 지금 상태
- 메뉴 만들기: `학생용_프로그램/essay.js` 679행 부근 `renderPrimaryNav()`, 730행 `bindPrimaryNavGroup()`, 779행 `positionPrimaryMenu()`, 811행 `openPrimaryNav()`, 858행 `closePrimaryNav()`. 학생도 같은 코드를 쓴다(`studentNavGroups`).
- 묶음 하나는 `.nav-group > button.nav-trigger (+ .nav-dropdown)`이다.
  - 지금 화면의 묶음은 `.nav-group.is-active`이고, 그 트리거에 `aria-current="page"`가 붙는다.
  - 하위 메뉴가 없는 묶음('오늘' 등 `group.view`)은 누르면 바로 그 화면으로 간다.
  - 마우스를 올리면 하위 메뉴가 열린다(`byHover`).
- 모양(`학생용_프로그램/essay.css`):
  - 위 막대: 5826~5870행 부근 `body[data-role="teacher"]:is(.teacher-app-view, .dashboard-view):not(.theme-high-contrast)`. `.header-inner::before`가 어두운 알약 유리다.
  - 고른 칸·올린 칸은 `.nav-trigger`의 `rgba(255,255,255,.1)` 배경이다.
  - PC 대시보드 아래 떠 있는 막대: 6341~6412행 부근 `@media (min-width:1101px) body[data-role="teacher"].teacher-dock`.
  - 휴대폰 가로로 밀리는 줄: 6973~7003행 부근 `@media (max-width:700px)`. 이 줄과 조상에는 `mask`·`transform`·`filter`·`backdrop-filter`를 주면 안 된다. 고정 위치 하위 메뉴가 잘리거나 기준이 바뀐다(주석 참고).
- 교사 화면은 밝은 화면·어두운 화면 모두 어두운 해질녘 바탕이다.

## 목표
- 교사 메뉴 막대가 어두운 유리 트랙이 되고, 그 위에 두꺼운 유리 렌즈가 하나 얹힌다.
- 렌즈는 지금 화면의 묶음 위에 있다가 아래를 따라간다.
  - 마우스를 올린 묶음
  - 키보드 포커스가 있는 묶음
  - 끌고 있는 위치
- 렌즈는 납작하게 눌리며 미끄러져 가서 내려앉고 살짝 출렁인다(약 0.5초).
- 교사 이름·테마 버튼·로그아웃은 트랙 밖에 두고, 같은 유리 질감·테두리·높이로 맞춘다.

## 구현 결정

### 1. 트랙 (CSS, 교사만)
- 테마는 밝은 화면·어두운 화면 모두 **어두운 유리**로 한다. 계획 초안에는 "밝은 화면이면 밝은 유리"라고 적었지만, 교사 화면 바탕이 두 테마 모두 어둡다. 그래서 대시보드 카드·LOGINCARD와 같은 값으로 통일한다.
- 트랙은 메뉴 묶음 줄(`#primary-nav`)만 감싸는 알약이다.
  - 바탕: `rgba(18, 20, 24, .52)`
  - 테두리: `1px rgba(229, 229, 229, .22)`
  - 안쪽 파인 그림자: `inset 0 1px 2px rgba(0,0,0,.35)`, `inset 0 -1px 0 rgba(255,255,255,.06)`
  - 높이: PC 44px, 안쪽 여백 4px. 휴대폰에서는 밀리는 줄 안에서 높이 44px 이상.
- 트랙의 유리 흐림(`backdrop-filter`)은 **트랙 자신이 아니라 가상 요소**(`#primary-nav::before` 등) 또는 형제 요소에 준다. 휴대폰에서 `#primary-nav`가 스크롤 줄이므로, 흐림을 그 요소나 조상에 주면 하위 메뉴가 깨진다. 흐림이 위험하면 휴대폰에서는 흐림 없이 바탕색만 쓴다.
- 지금 바깥 알약(`.header-inner::before`, 브랜드·메뉴·이름·버튼 전체를 감싼 것)은 그대로 둔다. 트랙은 그 안에 들어가는 한 단계 더 어두운 띠다.
- 메뉴 글자:
  - 보통 `rgba(255,255,255,.62)`
  - 렌즈 아래 `#fff`
  - 글자 색은 `.18s`로 바뀐다
- 기존 `.nav-trigger` 배경 강조(올림·열림·지금 화면의 `rgba(255,255,255,.1)`)는 렌즈가 있을 때 지운다(`background: transparent`). 렌즈가 그 역할을 한다.
- 교사 이름(`#identity`), 테마 버튼(`#theme-toggle`), 로그아웃(`#logout`)은 트랙 밖에 그대로 둔다.
  - 이름: 글자만 그대로 둔다.
  - 테마·로그아웃 버튼: 트랙과 같은 바탕·테두리·높이 44px(dock에서는 지금 40px를 44px로)·알약 모서리로 맞춘다.
  - 로그아웃의 흰 바탕(dock 6398행)은 유리로 바꾼다. 글자는 흰색.
  - 3번 카드에서 테마 버튼을 새 스위치로 바꿀 때 이 모양을 그대로 쓴다.

### 2. 렌즈 (새 파일 `학생용_프로그램/teacher-nav-lens.js`)
- 교사 `교사용_프로그램/essay.html`에 `<script defer src="/학생용_프로그램/teacher-nav-lens.js"></script>`를 `teacher-meadow.js` 줄 다음에 넣는다.
  - 학생 html에는 넣지 않는다.
  - 호스팅 빌드(`scripts/firebase_prepare.py`)가 이 파일을 실어 나르는지 확인한다. `teacher-meadow.js`가 실리는 방식과 같으면 된다. 파일 목록·해시 검사 시험이 있으면 맞춘다.
- `window.TeacherNavLens = { attach(nav, hooks), detach(nav), moveTo(wrap, opts) }`를 내보낸다.
- `essay.js` `renderPrimaryNav()` 끝에서 `role === 'teacher'`일 때만 `window.TeacherNavLens?.attach(nav, { open, close })`를 부른다.
  - `open(wrap)`은 그 묶음의 트리거·메뉴로 `openPrimaryNav(wrap, trigger, menu, {byHover:true})`를 부르는 작은 함수다.
  - `close()`는 `closePrimaryNav()`다.
  - essay.js는 이 몇 줄 외에는 바꾸지 않는다. 학생 경로는 그대로다.
- 렌즈 요소:
  - `<span class="nav-lens" aria-hidden="true">`을 `#primary-nav` 안 첫 자식으로 넣는다.
  - `position:absolute`, `pointer-events:auto`(끌기용), `z-index`는 트리거 글자 아래다.
  - 트리거 글자는 렌즈 위에 보여야 하므로 `.nav-trigger { position: relative; z-index: 1 }`.
  - `renderPrimaryNav`가 다시 불리면 이전 렌즈와 이벤트를 정리하고 새로 붙인다(중복 금지).
- 렌즈 모양(CSS만, 그림 파일 없음):
  - 알약, 묶음 트리거 폭 + 좌우 6px, 높이는 트랙 안쪽 높이
  - 바탕: `rgba(255,255,255,.14)`
  - `backdrop-filter: blur(6px) saturate(160%) brightness(1.15)`. 렌즈 자신에게만 준다. 렌즈는 하위 메뉴의 조상이 아니므로 된다.
  - 테두리 빛: `inset 0 0 0 1px rgba(255,255,255,.55)`, `inset 0 1px 1px rgba(255,255,255,.7)`, 바깥 `0 4px 14px rgba(0,0,0,.35)`
  - 무지개 반짝임: `::before`에 `conic-gradient`(연한 하늘·분홍·노랑·하늘, 알파 .35 이하)를 1.2px 테두리 마스크로 둔다. `@property --lens-angle`로 6초에 한 바퀴 돈다. `@property`를 지원하지 않는 브라우저에서는 멈춘 채로 보인다.
  - 렌즈 아래가 휘어 보이는 느낌: `::after`에 위가 밝고 아래가 어두운 세로 그라데이션(알파 .12)을 둔다.
- 위치 옮기기:
  - `transform: translateX(px)`와 `width`를 바꾼다. 위치 계산은 `wrap.offsetLeft`·`trigger.offsetWidth` 기준이다(트랙 안 좌표, 스크롤 포함).
  - 휴대폰 가로 스크롤에서도 렌즈가 칸을 따라간다. 렌즈가 `#primary-nav` 안에 있으므로 스크롤되면 함께 움직인다.
- 움직임(약 0.5초):
  - Web Animations API로 한다. 출발 → 중간(`scaleY .82`, `scaleX 1.12`) → 도착 → 살짝 넘침(`scaleY 1.04`, `scaleX .97`) → 제자리.
  - `easing`은 `cubic-bezier(.3,.7,.2,1)`. 이동 중 새 목표가 오면 지금 위치에서 다시 시작한다(튀지 않게).
  - `prefers-reduced-motion: reduce`이면 애니메이션 없이 바로 옮긴다. 반짝임 회전도 멈춘다.
- 렌즈가 따라가는 규칙:
  - 마우스가 묶음 트리거 위에 오면(`pointerenter`, mouse) 그 묶음으로 간다.
  - 포커스가 트리거로 오면(`focusin`) 그 묶음으로 간다.
  - 마우스가 트랙과 열린 하위 메뉴 판에서 모두 나가고 포커스도 그 밖이면, 약 150ms 뒤 지금 화면의 묶음(`.nav-group.is-active`)으로 돌아간다. 하위 메뉴가 클릭으로 열린 채면 그 묶음에 머문다.
  - 지금 화면 묶음이 없으면(예: 설정 밖 화면) 렌즈를 숨긴다(`opacity 0`).
  - 화면 크기가 바뀌거나 글꼴이 늦게 로드되면 위치를 다시 잰다(`ResizeObserver` on nav, `document.fonts?.ready`).
- 키보드:
  - 트리거에서 왼쪽·오른쪽 화살표는 이전·다음 묶음 트리거로 포커스를 옮긴다(끝에서 처음으로 돈다). 교사만.
  - Home·End는 처음·끝 트리거다. 기존 위·아래 화살표(하위 메뉴 열기)는 그대로다.

### 3. 렌즈 끌기
- 마우스·펜: 렌즈에서 `pointerdown` 후 4px 이상 움직이면 끌기를 시작한다. 4px 미만이면 그 묶음 트리거를 누른 것과 같게 한다(`trigger.click()`).
- 터치: 렌즈를 350ms 길게 누르면(그 사이 8px 넘게 움직이면 취소, 줄 스크롤로 넘긴다) 끌기를 시작한다.
  - 끌기 중에는 `touch-action`을 막아 줄이 밀리지 않게 한다. 렌즈에 `touch-action: pan-x`를 두고, 끌기 시작 때 `setPointerCapture`와 `preventDefault`를 쓴다.
  - 시작할 때 `navigator.vibrate?.(10)`은 쓰지 않는다.
- 끌기 중:
  - 렌즈 가운데가 포인터를 따라간다. 트랙 양 끝을 넘지 않는다.
  - 렌즈 폭은 가장 가까운 묶음 폭으로 부드럽게 바뀐다.
  - 렌즈 가운데 아래 묶음이 바뀔 때마다, 하위 메뉴가 있는 묶음이면 `hooks.open(wrap)`으로 그 판을 연다. 없는 묶음이면 `hooks.close()`.
  - 휴대폰에서 렌즈가 줄 끝 근처(24px)에 오면 줄을 그 방향으로 천천히 스크롤한다.
- 놓을 때:
  - 가장 가까운 묶음에 내려앉는다(위 움직임).
  - 하위 메뉴가 있으면 열린 채로 둔다. 이때는 '마우스가 나가면 닫힘'이 바로 일어나지 않게 클릭으로 연 것처럼 둔다(`wrap.dataset.hoverOpened = 'false'`).
  - 화면 이동은 하지 않는다. 하위 메뉴가 없는 묶음('오늘')에 놓아도 이동하지 않는다.
- 끌기가 끝난 직후 생기는 `click`이 트리거를 눌러 메뉴를 닫지 않게 한 번 막는다.
- `Esc`를 누르면 끌기를 취소하고 렌즈를 지금 화면 묶음으로 돌린다.

### 4. 범위 밖으로 떨어지는 경우
- 고대비(`.theme-high-contrast`): 렌즈를 숨기고(`display:none`) 지금 막대 모양을 그대로 쓴다. 고대비를 켜고 끌 때 다시 그리지 않아도 CSS만으로 바뀌어야 한다.
- 학생 화면: 렌즈 파일이 없고 `attach`도 안 불리며, CSS 선택자도 모두 `body[data-role="teacher"]`로 묶는다.
- 3D 장면 프레임: 렌즈 움직임은 `transform`·`opacity`·`width`만 바꾼다. 매 프레임 레이아웃을 읽지 않는다. 위치는 옮기기 시작할 때 한 번 잰다.
- `aria`: 렌즈는 `aria-hidden`이다. 트리거의 `aria-current`·`aria-expanded`는 지금처럼 유지된다.

### 5. 공통
- 새 16진수 색 금지(위 rgba 값만). 새 문구 없음. 파일 줄바꿈은 원래대로.
- `teacher-nav-lens.js` 맨 위 주석에 레퍼런스(느낌만 참고, 코드 아님)와 동작 요약을 적는다.
- AGENTS.md의 "익숙하지 않은 기능 전 조사"는 검수자가 했다. 액체 유리 탭은 CSS `backdrop-filter`와 WAAPI로 충분하고, 외부 의존성은 쓰지 않는다. 보고에 한 줄 적는다.

## 테스트
- 새 `tests/test_teacher_nav_lens.js`(node. 새 의존성 없이 VM과 가짜 DOM으로, 기존 `tests/test_teacher_meadow_reveal.js`처럼):
  - 렌즈 하나만 붙고 다시 attach하면 이전 것이 지워진다.
  - 묶음 위 `pointerenter`(mouse) → 렌즈 목표가 그 묶음. 모두 나가면 `.is-active` 묶음으로 돌아간다.
  - 끌기: 다른 묶음 위로 지나가면 `open`이 그 묶음으로 불린다. 놓으면 가장 가까운 묶음에 내려앉고 화면 이동 함수는 불리지 않는다.
  - 터치 350ms 전에 8px 넘게 움직이면 끌기가 시작되지 않는다.
  - 4px 미만 움직임은 `trigger.click()`이다.
  - 왼쪽·오른쪽·Home·End 포커스 이동.
  - 움직임 줄이기면 애니메이션이 불리지 않는다.
- 정적 CSS 시험(`tests/test_design_tokens.py` 등 기존 방식):
  - 렌즈·트랙 규칙이 모두 `body[data-role="teacher"]` 범위이고 `:not(.theme-high-contrast)`로 묶인다.
  - 고대비에서 `.nav-lens`가 숨는다.
  - 휴대폰 `@media (max-width:700px)` 안에서 `#primary-nav`·`.header-inner`에 `backdrop-filter`·`transform`·`filter`·`mask`가 새로 생기지 않았다.
  - 학생 `학생용_프로그램/essay.html`에 `teacher-nav-lens.js`가 없다.
- 돌릴 검사:
  - 위 새 시험
  - `grep -rlE "renderPrimaryNav|nav-trigger|primary-nav|nav-dropdown|teacher-dock" tests`로 찾은 시험(node·python)
  - `PYTHONPATH=. python tests/test_design_tokens.py`, `PYTHONPATH=. python tests/test_firebase_foundation.py`
  - `node --test tests/test_firebase_cloud_ui.js`
- 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 로컬 서버는 메인 체크아웃 `D:/ThinkGrow-Work/thinkgrow-school-apply`에서 백그라운드로 실행한다.
  - `TG_ROOT='<이 작업 폴더>' python -u tmp/ui-shots/_scripts/run_local_root.py < /dev/null`
  - 표준입력은 꼭 닫는다. 주소는 http://127.0.0.1:5200 이다.
  - 준비되면 `python tmp/ui-shots/_scripts/seed_teacher.py`(메인 체크아웃에서)로 합성 교사를 만든다. 로그인 값은 `tmp/ui-shots/_scripts/fixture.json`에 있다. 보고에 적지 않는다.
- 로그인 연출을 건너뛰려면 `tmp/ui-shots/_scripts/record_showcase.cjs`처럼 `localStorage['thinkgrow-meadow-intro-day']`를 오늘로 넣는다.
- 찍을 화면(저장소 밖 임시 폴더):
  - PC 1280×800: 대시보드(아래 막대), 안쪽 화면 하나(위 막대). 렌즈가 지금 묶음에 있을 때, 다른 묶음에 마우스를 올렸을 때 각각.
  - 휴대폰 390×844: 위 막대, 줄을 오른쪽으로 민 뒤.
  - 밝은 화면·어두운 화면 각각 한 번. 고대비 한 장. 학생 화면 메뉴 한 장(바뀌지 않았는지).
- 끌기와 움직임은 Playwright 녹화(`recordVideo`)로 한 번 찍어 둔다(PC·휴대폰 각 10초 안쪽).
- 끝나면 서버와 Firebase 에뮬레이터(포트 4401·4501·8085·9099·9199·5100·5200)를 모두 끈다. **에뮬레이터를 남기지 않는다.** 남아 있는지 보고에 적는다.

## 건드리지 말 것
- 학생 메뉴(`studentNavGroups`, 학생 html, 학생 CSS), 보호자 화면.
- 하위 메뉴 판의 모양과 여닫는 애니메이션(5번 카드), 테마 버튼의 동작·문구(3번 카드). 이 카드는 테마 버튼의 겉모양 높이·바탕만 맞춘다.
- 메뉴 묶음 구성과 문구(`teacherNavGroups`, `arrangeTeacherNav`), 화면 이동 동작.
- 대시보드 dock 숨김(`teacher-dock-hidden`) 동작, 들판 3D 코드, 로그인 화면.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- PC 대시보드·안쪽 화면·휴대폰에서 어두운 유리 트랙 위에 렌즈가 지금 화면 묶음에 놓인다. 마우스·키보드·끌기를 따라 눌렸다 내려앉으며 움직인다(녹화).
- 끌기로 지나가는 묶음의 하위 메뉴가 열리고, 놓으면 열린 채 남으며 화면은 이동하지 않는다.
- 휴대폰에서 줄 밀기는 그대로 되고, 길게 누른 뒤에만 끌린다. 하위 메뉴가 화면에 제대로 붙는다.
- 고대비와 학생 메뉴는 바뀌지 않았다. 움직임 줄이기에서는 바로 옮겨 간다.
- 이름·테마·로그아웃이 트랙과 같은 유리 모양으로 트랙 밖에 있다.
