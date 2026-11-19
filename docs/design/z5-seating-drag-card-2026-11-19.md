# 카드 Z5 — 자리 배치 끌어 놓기 (2026-11-19)

근거: `docs/design/backlog-z-plan-2026-11-19.md`의 Z5.
- 브랜치: `task/Z-sonnet`. Z4 뒤에서 이어 갑니다.
- 앱은 초등 전용입니다. 게임 파일은 건드리지 않습니다.
- **화면만 바꿉니다.** 서버(`seating-save`·`seating-state` 등), 저장 형식, 기록·복원은 그대로입니다.

## 지금 상태 (2026-11-19 조사)
- 자리 배치는 온라인에만 있습니다: `cloud/site/cloud-seating-ui.js`의 `drawEditor`.
- 지금 배치하는 방법
  - 좌석표(`drawGrid`)는 보기 전용입니다. 칸마다 '빈 좌석' 체크만 있습니다.
  - 실제 배치는 아래 '학생 명단과 배치'에서 학생마다 좌석 select를 골라서 합니다.
- 상태는 `draft.assignments`(Map: student_id → {row,col})와 `draft.layout.blocked`(Set: 'r-c')에 있습니다. 바꿀 때마다 `renderAll()`로 다시 그립니다.

## 구현 결정

### 1. 상태 바꾸기 함수 (순수 함수, 시험하기 쉽게)
- `drawEditor` 안에 `placeStudent(studentId, targetKey)`를 둡니다.
  - `targetKey`가 `null`이면 자리를 비웁니다(아직 자리 없음으로).
  - 빈 좌석(`blocked`)이면 아무것도 바꾸지 않고 `false`를 돌려줍니다. 이때 `notice('빈 좌석에는 앉힐 수 없습니다.', true)`를 보입니다.
  - 대상 칸에 다른 학생이 있으면 **두 학생이 자리를 바꿉니다**.
    - 옮기는 학생이 원래 자리가 없었다면, 원래 있던 학생은 '아직 자리 없음'으로 갑니다.
  - 같은 칸이면 아무것도 하지 않습니다.
  - 바뀌면 `true`를 돌려주고 `renderAll()`을 부릅니다.
  - 바뀐 뒤 화면 읽기용 안내(`aria-live="polite"` 영역)에 "3번 김가나 → 2행 4열" 또는 "3번 김가나 ↔ 5번 이다라 자리 바꿈"을 씁니다.
- 지금 있는 select 변경 코드도 `placeStudent`를 쓰도록 정리합니다. 다만 select에서 '사용 중' 자리는 지금처럼 고를 수 없게 둡니다.

### 2. 끌어 놓기 (Pointer Events)
- **HTML5 drag and drop(`draggable`, `dragstart`)은 쓰지 않습니다.** 휴대폰·태블릿에서 동작하지 않습니다.
- 끌 수 있는 것
  - 좌석에 앉은 학생 이름 칩(`.seating-chip-student`)
  - '아직 자리 없음' 칸의 학생 칩
- 순서
  1. `pointerdown`(주 버튼만, `event.button===0`)
     - 칩에서 `setPointerCapture(event.pointerId)`
     - 시작 좌표를 기억합니다.
     - 아직 끌기로 보지 않습니다. 이 단계에서는 탭과 끌기를 구분하지 않습니다.
  2. `pointermove`: 시작점에서 6px 넘게 움직이면 끌기를 시작합니다.
     - 칩 복제본(`.seating-drag-ghost`, `position:fixed`, `pointer-events:none`)을 손가락이나 마우스 위치에 띄웁니다.
     - `document.elementFromPoint`로 아래 칸을 찾고, `.is-drop-target` 강조를 줍니다.
     - 빈 좌석 위에서는 `.is-drop-blocked`로 표시합니다.
  3. `pointerup`
     - 끌기 중이면 놓은 칸의 `data-seat`(또는 '아직 자리 없음' 칸의 `data-seat=""`)로 `placeStudent`를 부릅니다.
     - 끌기가 아니었으면 탭으로 보고 3절의 탭-탭 선택을 합니다.
  4. `pointercancel`·`lostpointercapture`: 복제본과 강조를 지우고 아무것도 바꾸지 않습니다.
- 칩에는 `touch-action:none`, 좌석표에는 `touch-action:pan-y`를 줍니다. 끌기 중이 아닐 때는 세로 스크롤이 되어야 합니다.
- 끌기 중 화면 위아래 60px 안에 오면 `window.scrollBy`로 천천히 스크롤합니다(`requestAnimationFrame`).
- `prefers-reduced-motion`이면 복제본의 이동 애니메이션(transition)을 끕니다.

### 3. 탭-탭 방식 (키보드·보조기기·끌기 어려운 사용자)
- 칩은 `button` 요소입니다(`type=button`, `aria-pressed`).
- 칩을 누르면 '선택됨'(`aria-pressed=true`, `.is-picked`)이 됩니다. 안내: "3번 김가나 선택됨. 옮길 좌석을 누르세요. Esc로 취소."
- 선택된 상태에서 좌석 칸(`button` 또는 `role=button`, `tabindex=0`)이나 '아직 자리 없음' 칸을 누르거나 Enter·Space를 치면 `placeStudent`를 부릅니다.
- 같은 칩을 다시 누르거나 Esc를 치면 선택을 풉니다.
- 좌석 칸의 `aria-label`: "2행 4열, 3번 김가나" / "2행 4열, 비어 있음" / "2행 4열, 빈 좌석(앉을 수 없음)"

### 4. 화면 구성
- 좌석표(`drawGrid`) 안내 문구를 바꿉니다: "학생 이름을 끌어 좌석에 놓거나, 이름을 누른 뒤 좌석을 누르세요. 앉은 자리에 놓으면 두 학생이 자리를 바꿉니다."
- 칸 안의 '빈 좌석' 체크는 그대로 둡니다. 체크 줄은 칸 아래쪽에 둡니다.
- **'아직 자리 없음' 칸**: 좌석표 바로 아래에 둡니다.
  - 자리 없는 학생 칩을 번호순으로 둡니다.
  - 비면 "모든 학생이 자리에 앉았습니다."를 보입니다.
  - 칸 자체가 놓는 곳(`data-seat=""`)입니다.
  - 390px에서는 이 칸을 화면 아래에 `position:sticky; bottom:0`으로 붙입니다. 높이는 최대 40vh이고, 넘치면 안에서 스크롤합니다.
- '학생 명단과 배치'(select 목록)는 `details`(접기) 안에 넣습니다. 제목은 '목록으로 고르기'이고 기본은 접힘입니다. 모둠 select도 이 안에 그대로 있습니다.
- 390px에서는 좌석 칸 최소 너비를 96px에서 64px로 줄이고, 칸 안 글자를 12px로 합니다. 좌석표는 가로 스크롤이 됩니다(지금처럼 `overflow:auto`). **페이지 전체**의 가로 넘침은 0이어야 합니다.
- 색은 모두 `var(--tg-…)` 토큰입니다. X2 시험(`test_utility_modules_x2.py`)이 hex·rgb를 막습니다.
- 인쇄(`@media print`)에서 '아직 자리 없음' 칸과 '목록으로 고르기'는 숨깁니다.

### 5. 저장
- 저장 버튼과 흐름(`drawSave`, `savePlan`, `expected_revision`)은 그대로입니다. 끌어 놓기는 `draft`만 바꿉니다.
- 저장하지 않은 변경이 있으면 지금 방식대로 경고합니다. 지금 방식이 있으면 그대로 따르고, 없으면 새로 만들지 않습니다.

## 건드리지 말 것
- 게임 파일, `cloud/deployment-state.json`, `graphify-out/`
- 서버(`cloud/*.py`), 저장 형식, 기록·복원·초기화 흐름
- 학생 화면(`renderStudent`)
- 모둠 기능의 동작

## 시험
- node `tests/test_z5_seating_drag.js` (vm·문자열 검사, 가짜 DOM 또는 함수 단위)
  - `placeStudent`
    - 빈칸 이동
    - 앉은 칸에 놓으면 자리 바꿈
    - 자리 없던 학생을 앉은 칸에 놓으면 원래 학생이 자리 없음으로
    - 빈 좌석은 거부
    - 같은 칸은 변화 없음
    - `null`이면 자리 비우기
  - 소스에 `draggable`·`dragstart`가 없고, `setPointerCapture`·`pointercancel`·`touch-action`이 있습니다.
  - '목록으로 고르기' details가 있습니다.
- Playwright 캡처·동작 시험 `tests/capture_z5.js`
  - 본보기: 온라인 화면을 합성 데이터로 띄우는 기존 시험(예: `tests/test_firebase_cloud_ui.js`의 seating 부분이나 `tests/capture_backlog_y1.js`)을 찾아 따릅니다. 실서버 요청은 0개입니다.
  - 1280px(마우스)과 390px(`hasTouch:true`, 터치 탭·끌기)에서 확인합니다.
  - 동작
    - 마우스로 자리 없음 → 1행 1열 끌기
    - 1행 1열 → 1행 2열(앉은 칸) 끌어 자리 바꾸기
    - 빈 좌석에 놓기 거부
    - 터치로 같은 동작
    - 키보드: Tab으로 칩 → Enter → Tab으로 좌석 → Enter
    - 저장 요청 payload의 assignments가 기대값과 같음
  - 확인 항목(assert): 페이지 가로 넘침 0(390px), 끌기 중 세로 스크롤이 막히지 않음(끌기 전 `scrollBy` 가능)
  - 화면: `seating-grid`, `seating-dragging`, `seating-unseated-390`
- 기존 시험 다시 돌리기
  - `test_utility_modules_x2.py`
  - `test_firebase_cloud_ui.js`(seating 부분)
  - seating 서버 시험(`tests/test_*seating*`, 화면이 서버를 부르는 방식이 그대로인지 확인)
  - `test_firebase_build_source.py`

## 완료 조건
- 위 시험과 캡처가 모두 통과합니다. 390px 넘침은 0입니다.
- 커밋은 `task/Z-sonnet`에 합니다. 푸시, 병합, 브랜치 전환은 하지 않습니다.
