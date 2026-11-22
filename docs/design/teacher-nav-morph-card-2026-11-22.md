# 작업 카드 NAVMORPH — 교사 하위 메뉴: 트랙이 늘어나 판이 되기

근거: `docs/design/ui-plan-requests-2026-11-22.md` 5번(하위 메뉴가 열리는 모습)과 그 안의 '정한 것'·'설명 한 줄' 표.
레퍼런스는 snapblocks의 morph-navbar 영상이다. 유료 부품이므로 코드를 사거나 베끼지 않고 느낌만 참고해 새로 만든다. 외부 라이브러리는 쓰지 않는다.
앞 카드 NAVLENS(유리 트랙·렌즈, `학생용_프로그램/teacher-nav-lens.js`)가 main에 병합돼 있다. 이 카드는 그 위에 얹는다.

## 지금 상태
- 묶음마다 따로 뜬 상자(`.nav-group > .nav-dropdown > .nav-dropdown-inner`)가 열린다.
  - PC: `position:absolute; top:100%`(wrap 기준), 너비 최대 380px. 교사 모양은 `essay.css` 5937행 부근(`rgba(22,22,22,.94)`, 모서리 24px)이다.
  - 대시보드 아래 막대(dock, 1101px 이상): `bottom:100%`로 위로 열린다(6485행 부근).
  - 휴대폰(≤700px): `.nav-dropdown-mobile`, `position:fixed`, 왼쪽·오른쪽 12px(1102행 부근).
- `essay.js`
  - `openPrimaryNav()`(816행 부근): 다른 묶음이 열려 있으면 `closePrimaryNav({immediate:true})`로 바로 닫고 새 상자를 연다.
  - `bindPrimaryNavGroup()`: 묶음(`wrap`)에서 마우스가 나가면 130ms 뒤 닫는다(포커스가 안에 있으면 닫지 않음).
  - 967행 부근 `document` `pointerdown`: 열린 묶음 밖을 누르면 닫는다.
  - `positionPrimaryMenu()`: 위치와 `--nav-menu-inner-max-height`를 정한다.
- 하위 메뉴 항목에는 이미 설명(`.nav-item-description`)이 있다. 기본 항목은 `essay.js` `teacherNavGroups`(215행 부근), 클라우드 도구 항목은 `cloud/site/cloud-*-ui.js`의 덮어쓰기에 있다.

## 목표
- 하위 메뉴가 따로 뜬 상자가 아니라, 유리 트랙(`#primary-nav`)이 늘어나서 판이 되는 한 덩어리로 보인다.
  - dock(대시보드 아래 막대)는 위로, 위 막대와 휴대폰은 아래로 늘어난다.
- 묶음 사이를 옮기면 판을 닫았다 열지 않는다. 판 하나가 새 묶음 크기로 탄력 있게 늘고 줄며, 안의 항목은 흐려지며 바뀐다(약 0.35초).
- 가리킨 항목 뒤로 밝은 칸이 미끄러지듯 따라간다.
- 모든 항목에 설명 한 줄이 있고, 문구는 계획 문서의 확정 표를 따른다.
- 마우스가 바와 판 어느 곳에든 있으면 열려 있고, 둘 다에서 나가면 접힌다.

## 구현 결정

### 1. 구조: 판 바탕 하나(`.nav-morph`) + 지금 상자는 내용만
- 새 파일 `학생용_프로그램/teacher-nav-morph.js`를 만든다. `window.TeacherNavMorph`를 내보낸다.
  - 교사 `교사용_프로그램/essay.html`에만 `teacher-nav-lens.js` 다음 줄에 `<script defer>`로 넣는다. 학생 html에는 넣지 않는다.
  - 호스팅 빌드는 `.js`를 그대로 싣는다(NAVLENS에서 확인됨). 빌드 결과에 파일이 있는지만 확인한다.
- 판 바탕은 `<div class="nav-morph" aria-hidden="true">` 하나다.
  - `.header-inner` 안 마지막 자식으로 넣는다. `position:absolute`, 좌표는 `.header-inner` 기준이다.
  - `z-index:-1`로 둔다. `.header-inner`는 `isolation:isolate`이므로 바깥 알약(`::before`) 위, 메뉴 글자·렌즈·하위 메뉴 내용 아래에 그려진다.
  - 휴대폰에서도 `#primary-nav`(가로 스크롤 줄)의 자식이 아니므로 잘리지 않는다. `.header-inner`에 `overflow`가 걸려 있으면 보고한다.
- 판 바탕 모양:
  - 바탕 `rgba(18, 20, 24, .92)`
  - 테두리 `1px rgba(229, 229, 229, .22)`
  - 모서리: 닫혔을 때 트랙과 같은 알약, 열렸을 때 24px
  - `backdrop-filter: blur(14px)`. 판 바탕 자신에게만 준다. 하위 메뉴의 조상이 아니므로 된다.
  - 그림자는 `0 18px 50px rgba(0,0,0,.35)`.
- 교사·고대비 아님일 때 `.nav-dropdown-inner`는 바탕·테두리·그림자·blur를 없앤다(`background: transparent` 등). 판 바탕이 그 역할을 한다. 고대비는 지금 상자 그대로다.
- 판 위치(교사·고대비 아님에서만, 모듈이 `positionPrimaryMenu` 뒤에 덮어쓴다):
  - PC 위 막대·dock: 하위 메뉴 상자의 왼쪽·너비를 **트랙(`#primary-nav`)의 왼쪽·너비**에 맞춘다. wrap 기준 `left = trackRect.left - wrapRect.left`, `width = trackRect.width`.
    - 위로 열리는 dock은 지금처럼 `bottom:100%`이다.
    - 트랙과 판 사이 간격은 6px로 한다. 지금 `padding-top: 8px`/dock `padding-bottom: 10px`을 6px로 바꾼다.
  - 휴대폰: 고정 상자의 `left`·`right`를 트랙의 왼쪽·오른쪽 끝에 맞춘다(`left = trackRect.left`, `right = innerWidth - trackRect.right`). `top`은 지금 계산을 쓴다.
- 판 바탕의 사각형 = 트랙 사각형과 열린 `.nav-dropdown-inner` 사각형을 함께 감싸는 사각형이다. `.header-inner` 기준 좌표로 바꿔서 쓴다.
  - 닫힌 상태는 트랙 사각형과 같고 `opacity:0`이다.
- 판 안 배치: `.nav-dropdown-inner`를 `display:grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 2px`로 한다. 트랙이 넓은 PC에서는 2~3열, 휴대폰은 1열이 된다.
  - 키보드 위·아래 화살표 순서는 DOM 순서 그대로다.

### 2. 움직임
- **열기:** 판 바탕이 트랙 사각형에서 펼친 사각형으로 커진다.
  - WAAPI로 `top`·`left`·`width`·`height`·`border-radius`·`opacity`를 바꾼다. 380ms, `cubic-bezier(.3, 1.25, .5, 1)`(살짝 넘침).
  - 내용(`.nav-dropdown-inner`)은 120ms 뒤 `opacity 0→1`, `translateY(±6px)→0`, 220ms로 나타난다. 방향은 판이 늘어나는 쪽이다.
- **묶음 바꾸기:** 판 바탕은 지금 보이는 사각형에서 새 사각형으로 바로 이어서 움직인다(같은 380ms·같은 곡선). 진행 중이면 그 자리에서 이어 간다.
  - 옛 내용은 복제본(`cloneNode(true)`, `aria-hidden`, `inert`, `pointer-events:none`)을 판 바탕 안에 잠깐 두고 150ms에 흐리게 지운 뒤 없앤다.
  - 새 내용은 위 '열기'처럼 나타난다.
- **닫기:** 내용이 150ms에 흐려지고, 판 바탕은 트랙 사각형으로 줄어들며 `opacity 0`이 된다(260ms).
- **움직임 줄이기:** 판 바탕과 내용을 애니메이션 없이 바로 바꾼다. 복제본도 쓰지 않는다.
- **렌즈와 같은 박자:** 렌즈는 같은 이벤트(마우스 올림·포커스)에서 동시에 움직이기 시작한다. 렌즈 코드는 바꾸지 않는다.
- 판 바탕 위치는 움직임을 시작할 때 한 번 잰다. 창 크기 변경·휴대폰 줄 스크롤(`#primary-nav` `scroll`)이 있으면 열린 판을 애니메이션 없이 다시 맞춘다.
- 판 크기를 바꿀 때 `.nav-dropdown-inner`의 실제 높이를 쓴다. 지금 `--nav-menu-inner-max-height` 제한을 그대로 따르므로, dock에서 위로 열 때 화면 위 끝을 넘지 않는다. 판이 화면보다 길면 내용 안에서 스크롤한다.

### 3. 가리킨 항목 하이라이트
- 열린 `.nav-dropdown-inner` 안에 `<span class="nav-item-glow" aria-hidden="true">` 하나를 둔다. `position:absolute`, inner는 `position:relative`.
- `pointerover`(mouse)와 `focusin`으로 그 `.nav-item`의 `offsetLeft/Top/Width/Height`에 맞춰 옮긴다.
  - `transform`·`width`·`height`, 180ms, `cubic-bezier(.3,.7,.2,1)`
  - 바탕 `rgba(255, 255, 255, .1)`, 모서리 10px
- 처음 나타날 때는 그 자리에서 `opacity`만 켠다(미끄러지지 않음). 마우스가 판에서 나가면 `aria-current="page"` 항목으로 돌아가거나, 그런 항목이 없으면 흐려진다.
- 교사의 `.nav-item:hover`/`:focus-visible` 바탕은 투명으로 둔다. 하이라이트가 그 역할을 한다.
  - 키보드 초점 테두리(`:focus-visible` 외곽선)는 그대로 둔다.
  - `aria-current` 항목의 왼쪽 초록 줄도 그대로다.
- 움직임 줄이기면 미끄러지지 않고 바로 옮긴다.

### 4. 여닫기 규칙 (essay.js, 교사만)
- 모듈은 `attach(nav)`에서 `nav.dataset.morph = 'on'`을 붙인다. essay.js의 바뀐 규칙은 **이 표시가 있을 때만** 쓴다. 학생은 표시가 없으므로 지금 동작 그대로다.
- `bindPrimaryNavGroup`의 `pointerleave`:
  - 표시가 있고 `event.relatedTarget`이 `#primary-nav` 안이면 닫지 않는다. 판은 wrap의 자식이라 트랙 안에 든다.
  - 트랙 전체에서 나갈 때 닫는 일은 아래 새 처리기가 한다.
- 새 처리기: `renderPrimaryNav`에서 교사일 때 `nav`에 `pointerleave`(mouse)를 단다. 바와 판 모두에서 나가면 130ms 뒤 닫는다.
  - 그 사이 다시 들어오면 취소한다.
  - 포커스가 `nav` 안에 있으면 닫지 않는다(NAVLENS 끌기 뒤 열린 채 남기 규칙과 맞음).
  - `renderPrimaryNav`가 다시 불려도 처리기가 겹치지 않게 한다.
- `openPrimaryNav`에서 다른 묶음으로 바꿀 때:
  - `closePrimaryNav({immediate:true, switching:true})`로 '바꾸기'임을 알린다.
  - `closePrimaryNav`는 `switching`이면 판 바탕을 접지 않는다(`TeacherNavMorph.close`를 부르지 않음).
- 훅은 세 곳에만 둔다. 모두 `role === 'teacher'`일 때 `window.TeacherNavMorph?.…`로 부른다.
  - `openPrimaryNav`의 `positionPrimaryMenu` 직후: `morph.place(wrap, menu)` — 위치 덮어쓰기
  - `openPrimaryNav` 끝: `morph.open(wrap, menu, {switching})` — 판 바탕 움직이기
  - `closePrimaryNav`에서 `switching`이 아닐 때: `morph.close(previous.menu, {immediate})`
- 967행 부근 `document` `pointerdown`:
  - 표시가 있고 누른 곳이 `#primary-nav .nav-trigger`이면 닫지 않는다. 휴대폰에서 다른 묶음을 누르면 닫혔다 열리지 않고 판이 바뀐다.
  - 이어지는 `click`이 `openPrimaryNav`(바꾸기)를 부른다.
- 휴대폰(터치):
  - 묶음을 누르면 펼친다. 같은 묶음을 다시 누르면 접힌다(지금 동작).
  - 다른 묶음을 누르면 판이 바뀐다. 판 밖을 누르거나 항목을 고르면 접힌다.
- 키보드·`aria-expanded`·`aria-controls`·Esc·포커스가 나가면 닫기는 지금 그대로다.
- essay.js 변경은 위 항목에 필요한 만큼만 한다(대략 30줄 안쪽). 학생 경로가 바뀌지 않았음을 시험으로 보인다.

### 5. 설명 한 줄
- 계획 문서 5번의 '설명 한 줄' 표에서 **초안** 칸 문구로 바꾼다. '(그대로)'는 두지 않는다.
  - 기본 항목은 `학생용_프로그램/essay.js` `teacherNavGroups`, 클라우드 도구 항목은 `cloud/site/cloud-*-ui.js`의 덮어쓰기다. 각 항목이 실제로 어디서 오는지 찾아 그곳을 고친다.
- 이름(`label`)은 바꾸지 않는다. 학생 메뉴 설명도 바꾸지 않는다.
- 옛 문구를 기대하는 시험이 있으면(`grep -rn "<옛 문구 일부>" tests`) 새 문구로 고친다.
- 교사 판 안에서 설명은 한 줄로 둔다: `white-space:nowrap; overflow:hidden; text-overflow:ellipsis`. 툴팁은 이미 `title`로 붙어 있다.
- 표의 항목이 코드에 없거나, 코드에는 있는데 표에 없는 항목이 있으면 고치지 말고 보고한다.

### 6. 범위 밖으로 떨어지는 경우
- 고대비: 판 바탕·하이라이트 숨김(`display:none`), 상자 위치 덮어쓰기 안 함, 지금 상자 그대로다. 모듈은 열 때마다 `body.classList.contains('theme-high-contrast')`를 본다.
- 학생: 파일을 싣지 않고, `data-morph`가 없으며, CSS는 모두 `body[data-role="teacher"]…:not(.theme-high-contrast)` 범위다.
- 휴대폰 규칙: `#primary-nav`와 그 조상(`.header-inner`, `header.app-header`)에 `transform`·`filter`·`backdrop-filter`·`mask`를 새로 주지 않는다. NAVLENS의 정적 시험이 계속 통과해야 한다.
- 새 16진수 색 금지(위 rgba만). 새 문구는 위 설명 표뿐이다. 파일 줄바꿈은 원래대로.
- `teacher-nav-morph.js` 맨 위 주석에 레퍼런스(느낌만 참고, 코드 아님)와 동작 요약을 적는다.

## 테스트
- 새 `tests/test_teacher_nav_morph.js`(node, 새 의존성 없이 VM과 가짜 DOM, `tests/test_teacher_nav_lens.js` 방식):
  - `attach`가 `.nav-morph` 하나만 만들고 다시 부르면 겹치지 않는다. `nav.dataset.morph === 'on'`이다.
  - `place`가 PC에서 상자 왼쪽·너비를 트랙에 맞추고, 휴대폰에서 `left/right`를 트랙 끝에 맞춘다. 고대비면 아무것도 바꾸지 않는다.
  - `open` → 다른 묶음으로 `open(…, {switching:true})`: 판 바탕을 접지 않고 새 사각형으로 움직인다. 복제본이 생겼다가 지워진다.
  - `close`: 판 바탕이 트랙 사각형·`opacity 0`으로 간다.
  - 움직임 줄이기면 `animate`가 불리지 않는다.
  - 하이라이트가 가리킨 항목으로 옮겨 가고, 판에서 나가면 `aria-current` 항목으로 돌아간다.
- essay.js 여닫기 규칙: 기존 VM 방식 시험(`grep -rlE "openPrimaryNav|closePrimaryNav|bindPrimaryNavGroup" tests`)에 더하거나, 새 시험 안에서 essay.js의 해당 함수만 떼어 돌린다. 어려우면 Playwright 확인으로 대신하고 보고한다.
  - 교사(`data-morph`): 묶음 사이 틈으로 마우스가 나가도 안 닫힘, 트랙·판 밖으로 나가면 130ms 뒤 닫힘, 다른 트리거 `pointerdown`에 안 닫힘
  - 학생(표시 없음): 지금처럼 묶음에서 나가면 닫힘
- 정적 CSS 시험(`tests/test_design_tokens.py`):
  - 새 규칙이 교사·고대비 아님 범위다.
  - 고대비에서 `.nav-morph`와 `.nav-item-glow`가 숨는다.
  - 휴대폰 금지 속성이 새로 생기지 않았다.
  - 학생 html에 `teacher-nav-morph.js`가 없다.
- 돌릴 검사:
  - 위 새 시험
  - `node --test tests/test_teacher_nav_lens.js`
  - `grep -rlE "renderPrimaryNav|nav-dropdown|nav-item-description|openPrimaryNav|teacherNavGroups" tests`로 찾은 시험(node·python)
  - `PYTHONPATH=. python tests/test_design_tokens.py`, `PYTHONPATH=. python tests/test_firebase_foundation.py`
  - `node --test tests/test_firebase_cloud_ui.js`
- 브라우저 시험은 작업 폴더에 `node_modules`가 없으면 `NODE_PATH=D:/ThinkGrow-Work/thinkgrow-school-apply/node_modules`로 돌린다.
- 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 로컬 서버는 메인 체크아웃 `D:/ThinkGrow-Work/thinkgrow-school-apply`에서 백그라운드로 실행한다.
  - `TG_ROOT='<이 작업 폴더>' python -u tmp/ui-shots/_scripts/run_local_root.py < /dev/null`
  - 표준입력은 꼭 닫는다. 주소는 http://127.0.0.1:5200 이다.
  - 합성 교사는 `python tmp/ui-shots/_scripts/seed_teacher.py`(메인 체크아웃에서)로 만든다. 로그인 값은 `fixture.json`에 있고 보고에 적지 않는다.
  - CSS·JS를 바꾼 뒤에는 서버를 다시 띄워 빌드되게 한다. `dist/`에 직접 복사하지 않는다.
- 로그인 연출 건너뛰기: `localStorage['thinkgrow-meadow-intro-day']`를 오늘로 넣는다(`tmp/ui-shots/_scripts/record_showcase.cjs` 참고).
- 찍을 화면(저장소 밖 임시 폴더):
  - PC 1280×800 dock: '우리 반' 판(위로 열림, 화면 위 끝 안 넘는지), '수업' 판
  - PC 1280×800 안쪽 화면 위 막대: '과제·평가' 판
  - 휴대폰 390×844: '과제·평가' 판, 줄을 민 뒤 '설정' 판
  - 밝은 화면·어두운 화면 각각 한 번, 고대비 한 장
- 녹화(Playwright `recordVideo`, 각 10초 안쪽):
  - PC: 묶음 사이를 빠르게 오가기, 판 안 항목 훑기(하이라이트), 바깥으로 나가 접히기
  - 휴대폰: 묶음 눌러 펼치기 → 다른 묶음 누르기 → 판 밖 눌러 접기
  - 깜빡임·튐이 없는지 본다.
- 끝나면 서버와 Firebase 에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고, 꺼졌는지 보고한다.

## 건드리지 말 것
- 학생 메뉴(`studentNavGroups`, 학생 html·CSS, 학생 하위 메뉴 동작), 보호자 화면.
- `teacher-nav-lens.js`의 동작(필요하면 보고만), 테마 버튼(3번 카드), 메뉴 묶음 구성·이름·순서(`TEACHER_NAV_LAYOUT`, `arrangeTeacherNav`), 화면 이동 동작.
- dock 숨김(`teacher-dock-hidden`), 들판 3D 코드, 로그인 화면.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- PC dock·위 막대·휴대폰에서 판이 트랙에서 늘어나 한 덩어리로 보이고, 묶음 사이에서 닫혔다 열리지 않고 모양이 바뀐다(녹화).
- 하이라이트가 항목을 따라간다. 설명이 표의 문구로 한 줄씩 보인다.
- 바·판 안에 마우스가 있는 동안 열려 있고, 둘 다에서 나가면 접힌다. 휴대폰 누르기 규칙도 위와 같다.
- dock 판이 화면 위 끝을 넘지 않는다.
- 고대비·학생 메뉴는 그대로다. 움직임 줄이기에서는 바로 바뀐다.
