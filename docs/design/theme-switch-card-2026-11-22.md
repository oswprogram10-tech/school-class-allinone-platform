# 작업 카드 THEMESW — 교사 밝은/어두운 화면 스위치 (점 그림 달·해)

근거: `docs/design/ui-plan-requests-2026-11-22.md` 3번(테마 버튼을 레퍼런스처럼)과 8-2의 '3. 테마 스위치'(같은 부품을 마켓플레이스도 씀).
레퍼런스는 snapblocks의 ember-tide 영상이다. 유료 부품이므로 코드를 사거나 베끼지 않고 느낌만 참고해 새로 만든다. 점 그림(달·해)도 직접 만든다. WebGL·외부 라이브러리는 쓰지 않는다.
사용자 결정(2026-11-22):
- 글자 없이 그림만 둔다.
- 애니메이션도 레퍼런스처럼 한다. 점이 흩어졌다 다시 모이고, 테두리 빛이 돌고, 끌기도 된다.
- 둘레는 4번 내비게이션 트랙 형식을 따른다.
- 교사만 바꾼다. 학생·보호자·서비스 홈 버튼은 그대로다.

앞 카드 NAVLENS(트랙 형식)와 NAVMORPH(하위 메뉴)가 main에 들어간 뒤 시작한다.

## 지금 상태
- 버튼: `교사용_프로그램/essay.html` 23행 `<button id="theme-toggle" class="theme-toggle" type="button" aria-pressed="false">어두운 화면</button>`. 학생 `학생용_프로그램/essay.html` 33행도 같은 버튼이다.
- 동작: `학생용_프로그램/theme.js`(모든 역할 공통, head에서 바로 실행)
  - `set(theme)`: `data-theme`을 바꾸고 `localStorage['thinkgrow-theme']`에 저장한다. 버튼의 `aria-pressed`와 **`textContent`**(글자)를 바꾼다.
  - `bind()`: `DOMContentLoaded`에서 click을 달고, 글자를 맞춘다.
- 모양: `학생용_프로그램/essay.css` 901행(기본), 5947·5958행(교사 위 막대: 유리, 높이 50px), 6480행(dock), 7086행(휴대폰 44px). 교사 로그인 중에는 `body.auth-view .app-header`가 오른쪽 위에 고정돼 있다(휴대폰은 LOGINCARD가 위 여백을 확보함).
- 트랙 형식(NAVLENS)
  - 바탕 `rgba(18, 20, 24, .52)`, 테두리 `1px rgba(229, 229, 229, .22)`, 알약 모서리
  - 그림자 `inset 0 1px 2px rgba(0,0,0,.35), inset 0 -1px 0 rgba(255,255,255,.06)`
  - PC 높이 50px, 휴대폰 44px

## 목표
- 교사 화면(로그인·대시보드 dock·안쪽 화면 위 막대·휴대폰)의 테마 버튼이 작은 스위치가 된다.
  - 유리 트랙 홈 안에 정사각형 유리 손잡이가 있다.
  - 손잡이 안에는 점으로 찍은 달(어두운 화면) 또는 해(밝은 화면)가 있다.
- 바뀔 때(약 0.7초)
  - 점들이 흩어졌다가 다른 그림으로 다시 모인다.
  - 손잡이 테두리를 따라 빛이 한 바퀴 돈다.
  - 빛 색이 하늘색(어두운 화면, 아래쪽)과 주황(밝은 화면, 위쪽)으로 바뀐다.
- 누르기, Enter·Space, 끌기(끄는 만큼 변화가 따라감, 되감기 가능)가 모두 된다.
- 다른 화면(마켓플레이스, 8번 카드)도 가져다 쓸 수 있는 독립 부품으로 만든다.

## 구현 결정

### 1. 부품 파일과 켜는 방법
- 새 파일 두 개를 만든다.
  - `학생용_프로그램/theme-switch.css`: 부품 모양. 선택자는 `.tg-theme-switch`로 시작한다. 역할 선택자에 묶지 않는다.
  - `학생용_프로그램/theme-switch.js`: 부품 동작. `window.ThinkGrowThemeSwitch = { upgrade(button) }`를 내보낸다.
- 켜는 표시는 HTML 속성이다. 교사 `essay.html`의 `#theme-toggle`에 `data-theme-switch`를 붙인다. 학생 html에는 붙이지 않으므로 학생은 지금 그대로다.
- 교사 `essay.html` `<head>`에 넣는다.
  - `<link rel="stylesheet" href="/학생용_프로그램/theme-switch.css">`. 지금 css 링크 다음 줄이다.
  - `<script defer src="/학생용_프로그램/theme-switch.js"></script>`. `theme.js` 다음, `login-leaf.js` 앞이다.
- `theme-switch.js`는 실행되면 `[data-theme-switch]` 버튼을 모두 `upgrade`한다. defer라 `DOMContentLoaded` 전에 돈다.
- 호스팅 빌드에 두 파일이 실리는지 확인한다.
- 학생 서비스 워커 캐시 목록 시험(`tests/test_student_service_worker.js`)이 `theme.js` 내용 해시나 목록을 보는지 확인한다. 아래 2번의 `theme.js` 변경 때문에 맞출 것이 있으면 맞춘다.

### 2. theme.js (공통, 최소 변경)
- 버튼에 `data-theme-switch`가 있으면 글자를 덮어쓰지 않는다. 대신 아래를 맞춘다.
  - `aria-checked` = 어두운 화면이면 `"true"`
  - `title` = `"밝은 화면으로 바꾸기"` 또는 `"어두운 화면으로 바꾸기"`
  - 안쪽 `.tg-theme-switch-label`이 있으면 그 글자를 지금 글자 규칙("밝은 화면"/"어두운 화면")으로 바꾼다. 고대비에서 보인다.
  - `aria-pressed`는 지운다. `role="switch"`에는 `aria-checked`를 쓴다.
- 속성이 없으면(학생·보호자·서비스 홈) 지금 코드 그대로다. `textContent`와 `aria-pressed`를 쓴다.
- `set()` 끝에서 `document.dispatchEvent(new CustomEvent('thinkgrow-themechange', { detail: { theme: next } }))`를 보낸다. 실패해도(구형 브라우저) 무시한다.
- 그 밖의 동작(기본 light, 저장 키, `theme-transition` 클래스, `window.ThinkGrowTheme`)은 바꾸지 않는다.

### 3. 부품 구조 (`upgrade(button)`)
- 버튼은 그대로 쓴다(`id`, `type="button"`, click 처리기 유지).
- 버튼에 붙이는 것:
  - `class` `tg-theme-switch`, `role="switch"`, `aria-checked`
  - `aria-label="어두운 화면"`. 스위치 이름은 고정이고, 켜짐이 어두운 화면이다.
  - `title`
- 안쪽을 아래로 바꾼다.
  ```html
  <span class="tg-theme-switch-label">어두운 화면</span>          <!-- 고대비에서만 보임, 평소 시각적으로 숨김 -->
  <span class="tg-theme-switch-track" aria-hidden="true">
    <span class="tg-theme-switch-knob">
      <svg class="tg-theme-switch-dots" viewBox="0 0 28 28">…circle 여러 개…</svg>
    </span>
  </span>
  ```
- 두 번 `upgrade`해도 겹치지 않는다(`dataset.themeSwitchReady`).
- 크기
  - 트랙: 높이는 `var(--tg-theme-switch-h, 50px)`, 너비는 높이 × 1.72
  - 손잡이: 정사각형으로 트랙 높이 − 10px, 모서리 12px, 트랙 안 여백 5px
  - 손잡이 위치: 어두운 화면이면 왼쪽, 밝은 화면이면 오른쪽이다. `transform: translateX()`로 옮긴다.
- 트랙 모양은 위 '트랙 형식' 값을 쓴다.
  - 밝은 화면일 때 트랙 바탕만 `rgba(255, 248, 235, .22)`로 조금 밝힌다. 교사 화면 바탕이 두 테마 모두 어두우므로 유리는 계속 어둡게 둔다.
- 손잡이
  - 서리 유리: `rgba(255,255,255,.16)`, `backdrop-filter: blur(6px) saturate(150%)`, `inset 0 0 0 1px rgba(255,255,255,.45)`, 떠 있는 그림자 `0 4px 10px rgba(0,0,0,.35)`
  - 밝은 화면에서는 손잡이 바탕을 `rgba(255,255,255,.88)`로 하고, 점 색을 진하게 한다.
- 빛
  - 손잡이 `::after`에 테두리 빛을 둔다.
  - 어두운 화면: 아래쪽 하늘색 `rgba(120, 200, 255, .75)`, 그림자 `0 6px 14px -6px` 같은 색
  - 밝은 화면: 위쪽 주황 `rgba(255, 160, 70, .8)`, `0 -6px 14px -6px` 같은 색
  - 도는 빛은 `::before`의 `conic-gradient(from var(--ts-angle), …)` 1.5px 테두리 마스크다. `@property --ts-angle`로 바뀌는 동안만 한 바퀴(0.7초) 돈다.
- 점 그림: SVG `circle` 묶음이다.
  - 달: 7×7 격자 안에서 큰 원 안이고 오프셋 원 밖인 점(초승달) + 작은 반짝이 점 2개
  - 해: 가운데 원 안의 점 + 8방향 햇살 점
  - 두 그림의 점 개수를 맞춘다. 적은 쪽은 남는 점을 그림 가운데에 `opacity 0`으로 둔다. 같은 번호의 점끼리 짝을 지어 옮긴다.
  - 점 좌표는 코드에서 계산해 만든다. 이미지 파일은 없다.
  - 점 색: 어두운 화면 `rgba(235, 245, 255, .95)`, 밝은 화면 `rgba(255, 170, 60, 1)`
  - 반짝이 점은 어두운 상태에서 3초마다 살짝 깜빡인다(움직임 줄이기에서는 멈춤).

### 4. 움직임
- 진행값 `p`(0 = 어두운 화면, 1 = 밝은 화면) 하나로 아래를 함께 그린다.
  - 손잡이 위치
  - 점 위치: 짝 좌표를 섞고, 가운데쯤(`sin(πp)`)에 점마다 정해 둔 흩어짐 방향으로 최대 6px 밀었다가 모은다. 흩어짐 방향은 처음 한 번 무작위로 정해 고정한다.
  - 점 색, 빛 위치·색
- `requestAnimationFrame`으로 그리고, 끝나면 멈춘다. 계속 도는 루프는 두지 않는다.
- 누르기·키보드: `thinkgrow-themechange`를 받으면 지금 `p`에서 목표(0 또는 1)까지 700ms, `cubic-bezier(.5,0,.2,1)`로 간다. 도는 빛도 이때 한 바퀴 돈다.
- 끌기
  - 손잡이에서 `pointerdown` 뒤 4px 넘게 가로로 움직이면 끌기다. 손가락이면 트랙 안 가로 움직임이므로 따로 길게 누르기는 필요 없다. `touch-action: none`을 트랙에 준다.
  - 끄는 동안 `p` = 손잡이 위치 비율이다. 변화가 그대로 따라가고, 되돌리면 되감긴다.
  - 놓을 때 `p ≥ .5`이면 밝은 화면, 아니면 어두운 화면이다. 지금 테마와 다르면 `root.classList.add('theme-transition')` 후 `ThinkGrowTheme.set(…)`을 부르고, 남은 길만 애니메이션한다.
  - 끌기 직후 생기는 `click` 한 번을 막는다(두 번 바뀌지 않게).
  - 4px 이하면 보통 누르기(click)다.
- 움직임 줄이기(`prefers-reduced-motion: reduce`): 점 흩어짐·도는 빛·깜빡임 없이 바로 목표 그림과 위치로 바뀐다. 끌기는 되지만 놓을 때 바로 자리 잡는다.
- 다른 탭에서 테마가 바뀌는 경우는 다루지 않는다(지금도 안 함).

### 5. 교사 화면에 맞추기 (essay.css, 교사 범위만)
- 지금 교사 `.theme-toggle` 규칙(5947·5958·6480·7086행 부근)은 버튼 자체에 유리·테두리·높이를 준다. 스위치에서는 트랙이 그 역할을 하므로, `.theme-toggle.tg-theme-switch`는 버튼 자체를 투명하게 둔다.
  - `background: transparent; border: 0; padding: 0; min-height: 0; box-shadow: none`
  - 교사·고대비 아님 범위에 둔다. 우선순위가 이기도록 한다.
- 높이 변수
  - PC 위 막대·dock: `--tg-theme-switch-h: 50px`
  - 휴대폰(≤700px): `44px`
  - 교사 로그인(`body[data-role="teacher"].auth-view`): PC `44px`, 휴대폰 `44px`. LOGINCARD의 휴대폰 위 여백 계산(44px 버튼)이 그대로 맞아야 한다.
- 키보드 초점 테두리는 트랙에 보이게 한다: `.tg-theme-switch:focus-visible .tg-theme-switch-track { outline: 2px solid var(--focus); outline-offset: 2px }`. 지금 버튼 초점 규칙이 버튼 둘레에 그려지면 그것도 된다.
- 고대비(`body.theme-high-contrast`): 트랙·손잡이를 숨기고 `.tg-theme-switch-label`을 보인다. 지금 고대비 버튼 모양(테두리·글자)을 그대로 쓴다. 고대비를 켜고 끌 때 CSS만으로 바뀐다.
- 휴대폰 금지 규칙은 그대로다. `#primary-nav`, `.header-inner`, `header.app-header`에 `transform`·`filter`·`backdrop-filter`·`mask`를 새로 주지 않는다. 손잡이의 `backdrop-filter`는 손잡이 자신에게만 준다.

### 6. 공통
- 새 16진수 색 금지(위 rgba만). 새 문구는 `title` 두 개뿐이다. 파일 줄바꿈은 원래대로.
- `theme-switch.js` 맨 위 주석에 아래를 적는다.
  - 레퍼런스(느낌만 참고, 코드 아님)
  - 부품 쓰는 법(`data-theme-switch` + css·js 두 줄)
  - 8번 마켓플레이스가 같은 부품을 쓴다는 것

## 테스트
- 새 `tests/test_theme_switch.js`(node, 새 의존성 없이 VM과 가짜 DOM. `tests/test_teacher_nav_lens.js` 방식)
  - `upgrade`가 role·aria·구조를 만들고, 두 번 불러도 한 번만 만든다.
  - `theme.js`: `data-theme-switch` 버튼은 `set('dark')` 뒤 글자가 그대로다. `aria-checked="true"`이고 title이 바뀌며 `aria-pressed`가 없다.
  - `theme.js`: 속성 없는 버튼(학생)은 지금처럼 `textContent`·`aria-pressed`가 바뀐다.
  - `set()`이 `thinkgrow-themechange`를 보낸다.
  - 끌기: 진행값이 따라가고, `.5` 넘어서 놓으면 `ThinkGrowTheme.set('light')`가 한 번 불리며, 이어진 click은 막힌다. `.5` 전에 놓으면 안 바뀐다.
  - 움직임 줄이기면 `requestAnimationFrame` 애니메이션 없이 바로 목표 상태다.
  - 달·해 점 개수가 같고 좌표가 7×7 격자 안이다.
- 정적 시험(`tests/test_design_tokens.py`)
  - 교사 html에 `data-theme-switch`·css·js가 있고, 학생 html에는 없다.
  - 고대비에서 트랙이 숨고 라벨이 보인다.
  - 휴대폰 금지 속성이 새로 생기지 않았다.
  - 새 16진수 색이 없다.
- 돌릴 검사
  - 위 새 시험
  - `grep -rlE "theme-toggle|thinkgrow-theme|ThinkGrowTheme|theme\.js" tests`로 찾은 test_ 시험(capture_ 스크립트는 제외)
  - `node --test tests/test_teacher_nav_lens.js`(NAVMORPH가 있으면 `tests/test_teacher_nav_morph.js`도)
  - `PYTHONPATH=. python tests/test_design_tokens.py`, `PYTHONPATH=. python tests/test_firebase_foundation.py`
  - `node --test tests/test_firebase_cloud_ui.js tests/test_login_next.js`
  - 브라우저 시험은 `NODE_PATH=D:/ThinkGrow-Work/thinkgrow-school-apply/node_modules`
- 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 로컬 서버는 메인 체크아웃 `D:/ThinkGrow-Work/thinkgrow-school-apply`에서 백그라운드로 실행한다.
  - `TG_ROOT='<이 작업 폴더>' python -u tmp/ui-shots/_scripts/run_local_root.py < /dev/null`
  - 표준입력은 꼭 닫는다. 합성 교사는 `python tmp/ui-shots/_scripts/seed_teacher.py`로 만들고, 로그인 값은 보고에 적지 않는다.
  - 바꾸면 서버를 다시 띄운다. `dist/`에 직접 복사하지 않는다.
- 찍을 화면(저장소 밖 임시 폴더 `…\scratchpad\shots-themesw\`)
  - 교사 로그인 PC 1280·휴대폰 390: 밝은·어두운 각각
  - 대시보드 dock, 안쪽 화면 위 막대: 밝은·어두운 각각
  - 휴대폰 위 막대
  - 고대비 한 장
  - 학생 로그인 화면 버튼 한 장(바뀌지 않았는지)
  - 손잡이를 확대한 사진(달·해 점 그림이 보이게)
- 녹화(각 5초 안쪽)
  - 누르기로 바꾸기
  - 끌기로 반쯤 갔다 되돌리기 → 끝까지 끌어 바꾸기
- 키보드 Tab → Space로 바뀌는지 본다. 읽기 이름은 `role=switch`, 이름 '어두운 화면', `aria-checked`가 바뀐다.
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다.

## 건드리지 말 것
- 학생·보호자·서비스 홈의 테마 버튼 모양과 동작, `student-metro.css`, `student-launch.js`.
- `theme.js`의 기본값·저장 키·`window.ThinkGrowTheme` 모양(위 2번만 바꿈).
- 내비게이션 트랙·렌즈·하위 메뉴(`teacher-nav-lens.js`, `teacher-nav-morph.js`), 로그인 카드 색.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 교사 로그인·dock·위 막대·휴대폰에서 글자 없는 스위치가 트랙 형식으로 보이고, 달·해 점 그림과 빛 색이 테마에 맞는다(사진).
- 누르기·키보드·끌기로 바뀌고, 점이 흩어졌다 모이며 빛이 돈다. 끌기는 되감기가 된다(녹화).
- 고대비에서는 글자 버튼, 움직임 줄이기에서는 바로 바뀐다.
- 학생 화면 버튼은 글자 버튼 그대로다.
