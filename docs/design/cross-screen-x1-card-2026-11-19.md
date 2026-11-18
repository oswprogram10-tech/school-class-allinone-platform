# 카드 X1 — 공통 바탕 (학급 선택·도우미·글 접기)

계획: `docs/design/cross-screen-ui-plan-2026-11-18.md`의 "카드 X1". 이 카드는 그 계획에 구현 결정을 더한 것이다.
앱은 초등 전용이다. 게임 파일은 건드리지 않는다.

## 범위
- 고칠 파일: `학생용_프로그램/essay.js`, `학생용_프로그램/essay.css`, 새 테스트 `tests/test_utility_shell.js`.
- 건드리지 말 것: `cloud/site/*` 모듈 전부(X2 몫), 메뉴·'오늘' 대시보드 코드(X3 몫), 다른 essay-*.js(X4 몫), 게임 파일.

## 구현 결정

### 1. 공통 화면 틀 `mountUtilityShell(group, label, {classPicker = true, className = ''} = {})`
- essay.js에 새 함수. 하는 일:
  1. `setNavContext(group, label)`
  2. `#workspace`를 비운다. 없으면 `null`을 돌려준다.
  3. 일반 화면과 같은 도구줄을 그린다(아래 2번의 `buildWorkspaceToolbar`).
  4. `<div class="utility-view {className}">`을 붙여 돌려준다.
- 이 함수는 `leaveCurrentView`를 부르지 않는다. 부르는 쪽이 먼저 부른다(지금 모듈들이 그렇게 하므로 순서가 같다).
- 학생 역할(`role === 'student'`)이면 학급 선택 없이 경로 표시만 그린다. 학생 화면은 지금 모양을 그대로 둔다.
- `openUtilityPanel`은 이 함수를 쓴다. 설정 화면(`kind === 'settings'`)은 `classPicker:false`.

### 2. 도구줄 공통화 `buildWorkspaceToolbar({classPicker = true} = {})`
- `render()` 안의 `.workspace-toolbar` 만드는 코드(`page-context` + `.class-picker` select)를 이 함수로 뺀다. `render()`와 `mountUtilityShell` 둘 다 쓴다. DOM 모양과 클래스 이름은 지금과 똑같이 둔다(기존 테스트·CSS가 기대).
- 학급 select의 onchange:
  - 일반 화면: 지금처럼 `await beforeNavigate(); setClassId(select.value); await render();`
  - 추가 화면(utility): `await beforeNavigate(); setClassId(select.value);`만 한다. 다시 그리기는 이벤트를 받은 모듈 몫이다. 화면 전체를 다시 그리지 않는다.
  - 실패하면 select 값을 되돌리고 `showError`(지금과 같음).
- 구분은 함수 인자 `{onClassChange}`로 받는다. 기본값이 `render()`.

### 3. 학급 변경 알림 `setClassId(id, {silent = false} = {})`
- `classId`를 바꾸는 곳은 이 함수 하나로 모은다. 대상:
  - 위쪽 select
  - `openDashboardReport`(지금 `classId=a.class_id`)
  - '학습 분석에서 보기' 버튼(지금 `classId=room.id` 후 select 값을 직접 맞춤)
  - 대시보드 행동 항목(`classId=item.classId`)
  - 학급 저장(`classId=r.id`)
  - `refresh()`의 기본값 맞추기(`classId = classes[0]?.id || ''`)는 `silent:true`
- 값이 실제로 바뀔 때만 `document.dispatchEvent(new CustomEvent('thinkgrow:classchange', {detail:{classId}}))`를 한 번 보낸다. 같은 값이면 보내지 않는다.
- `CustomEvent`가 없는 환경(node 테스트용 가짜 DOM)에서는 조용히 건너뛴다.
- 화면에 학급 select가 있으면 값도 맞춘다(`.class-picker select`).
- `window.selectedClassId`는 이 카드에서 만들지 않는다. X2가 읽는 쪽을 지운다.

### 4. 공통 도우미 (essay.js, 전역 함수)
같은 이름이 모듈 IIFE 안에 있어도 그 안에서는 안쪽 것이 이기므로 충돌하지 않는다. 그래도 모듈은 이 카드에서 고치지 않는다.
- `section(parent, title, description)`: `card(parent, title)`을 만들고, 설명이 있으면 `<p class="utility-help">`를 붙인다. 카드를 돌려준다.
- `labelled(text, control)`: `<label class="utility-field"><span>text</span>control</label>`을 돌려준다. 모듈들의 기존 `labelled`(adaptive·ai-tutoring·class-points·external-links·interactive-materials·seating·wellbeing)와 같은 모양이어야 X2가 그대로 바꿔 끼울 수 있다. 먼저 그 일곱 개를 읽고 공통 모양을 고른다.
- `helpNote(parent, short, long)`:
  - `<div class="utility-help">` 안에 `<p>short</p>`를 넣는다.
  - `long`이 있으면 `<details><summary>자세히</summary><p>long</p></details>`를 붙인다.
  - `long`은 문자열 또는 문자열 배열(문단마다 `<p>`)이다. 모두 textContent로 넣고 innerHTML을 쓰지 않는다.
- `statusText(value)`:
  - 기존 `statusNames`에 complete·completed=완료, failed=실패, pending=대기, running=진행 중, stale=중단됨, queued=대기, cancelled=취소됨, skipped=건너뜀, ok=정상, error=오류, disabled=꺼짐, enabled=켜짐을 더한다.
  - 모르는 값은 "알 수 없음", 빈 값은 "미시작"(기존 `status`와 같음).
  - 기존 `status()`는 그대로 둔다. 모르는 값을 그대로 보여 주는 기존 동작에 기대는 화면이 있을 수 있다.

### 5. essay.css
- `.utility-view` 아래 공통 모양을 토큰(`--tg-*`, `--surface`, `--line`, `--ink`, `--muted` 등)으로 정의한다. 대상:
  - `.utility-field`(label 세로 배치, 글자 13px 굵게)
  - `.utility-view input/select/textarea`(높이 38px 이상, 테두리 `--tg-line`, 배경 `--surface`, 글자 `--ink`)
  - `.utility-help`(muted 글자, details/summary 모양)
  - `.utility-notice`(옅은 강조 배경, 모서리 둥글게)
- 고정 색(#fff 등)을 새로 쓰지 않는다. 초원 켬/끔·고대비 테마에서 읽혀야 한다. 기존 토큰이 테마별로 바뀌는지 essay.css에서 확인하고, 테마별로 바뀌는 토큰만 쓴다.

## 테스트
- 새 `tests/test_utility_shell.js`(node --test). essay.js를 기존 테스트(`tests/test_app_dialog.js`, `tests/test_assignment_titles.js`)와 같은 방식으로 불러온다.
  - `setClassId`가 값이 바뀔 때만 이벤트를 한 번 보낸다. 같은 값이면 0번, `silent`면 0번.
  - `mountUtilityShell`이 도구줄과 학급 select를 그린다. `classPicker:false`면 select가 없다. 학생 역할이면 select가 없다.
  - 추가 화면에서 select를 바꾸면 `render`가 불리지 않고 이벤트만 나간다.
  - `helpNote`: long이 없으면 details가 없다. 있으면 summary가 "자세히"다.
  - `statusText`: 알려진 값, 모르는 값("알 수 없음"), 빈 값.
- 기존 시험 그대로 통과: `node --test tests/test_app_dialog.js tests/test_assignment_titles.js tests/test_firebase_cloud_ui.js tests/test_essay_browser.js`(가능한 것), `python -m pytest tests/test_essay_assets.py tests/test_essay_polish.py -q`.
- 브라우저로 교사 화면을 열어 추가 화면(예: 학급 포인트)을 열 때 오류가 없는지 본다. 이번에는 모듈이 아직 자기 틀을 쓰므로 모양이 바뀌지 않는 것이 정상이다. 설정 화면과 학생 쪽 utility 화면(그림 비밀번호 등)만 새 틀을 쓴다.

## 완료 조건
- `openUtilityPanel`로 여는 화면에 위쪽 학급 선택이 보인다(설정 제외).
- 학급을 바꾸면 `thinkgrow:classchange`가 한 번 나간다(테스트).
- 도우미 단위 테스트가 있다.
- 기존 화면 동작은 그대로다.
