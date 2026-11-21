# 작업 카드 NAVPHONE — 휴대폰 교사 메뉴판이 첫 화면 절반을 차지하는 문제

근거: `docs/design/ui-issues-2026-11-21.md` 4번.

## 증상
- 390px 폭 교사 화면에서 머리글 메뉴 7개(오늘·수업·과제·평가·수업 자료·우리 반·기록·분석·설정)가 2열 4줄로 깔린다.
- 화면 높이 844px 중 약 260px를 메뉴판이 차지해 내용이 아래로 밀린다(`tmp/ui-shots/교사화면-20261121/휴대폰-390/01-…-1.png`).
- 원인: `학생용_프로그램/essay.css`의 `@media (max-width: 700px)`에 있는 `.nav-group { flex: 1 1 50%; max-width: 50%; }`.
- "펼침 목록이 열린 채로 찍힘"은 자동 촬영의 마우스 hover 때문이었다. `essay.js` 747행 `pointerenter`는 `pointerType === 'mouse'`만 받으므로 실제 터치에서는 생기지 않는다. 이 카드에서 다루지 않는다.

## 목표
휴대폰 폭(≤700px) 교사 화면에서 메뉴 그룹을 **한 줄 가로 스크롤 띠**로 바꾼다. 메뉴판 높이는 머리글 첫 줄(로고·버튼) + 한 줄로 줄인다.

## 구현 결정
1. `학생용_프로그램/essay.css`만 고친다. JS는 바꾸지 않는다.
   - 다른 카드 UTILSHELL이 같은 시기에 `essay.js`를 고친다. 그래서 JS를 건드리지 않는 것이 이 카드의 범위다.
2. 새 규칙은 파일 맨 끝에 `@media (max-width: 700px)` 블록 하나로 둔다. 선택자는 교사로 한정한다: `body[data-role="teacher"]:not(.theme-high-contrast)`.
   - 기존 유리 규칙(`:is(.teacher-app-view, .dashboard-view)`)보다 나중에 오고 우선순위가 같거나 높아야 한다. 계산된 스타일로 이기는지 확인한다.
   - 고대비(`theme-high-contrast`)와 학생 화면은 지금 그대로 둔다.
3. 규칙 내용:
   - `.primary-nav`
     - `flex-wrap: nowrap; overflow-x: auto; overflow-y: hidden;`
     - `scroll-snap-type: x proximity; scrollbar-width: none; -webkit-overflow-scrolling: touch; overscroll-behavior-x: contain;`
     - `::-webkit-scrollbar { display: none; }`
     - 오른쪽 끝에 더 있다는 표시로 `mask-image`(와 `-webkit-mask-image`) `linear-gradient(to right, #000 calc(100% - 28px), transparent)`를 준다.
   - `.nav-group { flex: 0 0 auto; max-width: none; scroll-snap-align: start; }`
   - `.nav-trigger { width: auto; min-height: 44px; padding: 0 12px; white-space: nowrap; gap: 4px; }`
     - 터치 대상 44px 기준(`docs/design/design-system.md` 5절)을 지킨다.
   - 메뉴판 아래 여백, 머리글 첫 줄과 메뉴 줄 사이 여백을 줄여서 메뉴판 전체 높이가 390×844 기준 약 130px 이하가 되게 한다.
4. 펼침 목록(`.nav-dropdown.nav-dropdown-mobile`)은 `position: fixed`라서 가로 스크롤 띠에 잘리지 않는다.
   - 조상에 `transform`, `filter`, `backdrop-filter`를 새로 주지 않는다(5834행 주석 참고).
   - 목록이 뜨는 위치(`--nav-menu-top`)는 JS가 버튼 위치로 계산하므로 그대로 동작해야 한다.
5. 활성 그룹 표시(`.nav-group.is-active`)의 배경·밑줄 규칙이 한 줄 띠에서도 보이는지 확인한다.

## 확인 방법 (작성자)
- 브라우저 확인은 검수자가 로컬 서버로 한다. 작성자는 CSS 문법과 아래 검사만 돌린다.
- 돌릴 검사:
  - `node tests/test_firebase_cloud_ui.js`
  - `python -m unittest discover -s tests -p test_firebase_foundation.py -k nav`
    - `-k`로 고를 수 없으면 이 파일은 건너뛰고 그렇다고 보고한다.
  - `tests/` 안에 essay.css의 700px 규칙이나 `.nav-group` 폭을 검사하는 테스트가 있으면 찾아서 돌리고 결과를 보고한다(`grep -rn "nav-group" tests`).
- 전체 CI는 돌리지 않는다.

## 건드리지 말 것
- `essay.js`와 다른 JS, 학생 화면 규칙, 701px 이상 규칙, 고대비 규칙.
- `dist/`, `graphify-out/`, `tmp/`.

## 완료 조건
- 위 검사 통과.
- 390px 교사 화면에서 메뉴 그룹이 한 줄로 나오고 가로로 밀어 나머지를 볼 수 있다(검수자 브라우저 확인).
