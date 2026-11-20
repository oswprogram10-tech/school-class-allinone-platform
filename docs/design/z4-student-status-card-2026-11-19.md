# 카드 Z4 — '오늘' 06 학생 현황 카드와 SVG 그래프 (2026-11-19)

근거: `docs/design/backlog-z-plan-2026-11-19.md`의 Z4, 결정 D4(학생 현황 카드에는 과제 제출과 도움 요청을 보인다).
- 브랜치: `task/Z-sonnet`. Z3 뒤에서 이어 갑니다.
- 앱은 초등 전용입니다. 게임 파일은 건드리지 않습니다.
- 화면만 바꿉니다. 서버와 API는 바꾸지 않습니다.

## 지금 상태 (2026-11-19 조사)
- '오늘'(`essay.js` `dashboard`) 화면의 카드 순서
  1. 핵심 요약
  2. 01 처리 대기열
  3. 02 과제, 03 결과: `dashboard-split` 안에 나란히
  4. 04 설정
  5. 05 바로가기
- 대시보드가 이미 불러오는 데이터
  - `activeAssignments`
  - `reports`(과제 id → 보고서). 보고서의 `students[]`에 학생별 `submission_status`·`grading_status`가 있습니다.
  - 도움 요청: `applyHelpData`가 `actionItems`에 `category:'help'`로 넣습니다. 온라인 응답에는 `student_id`가 있습니다.
- 학습 분석(`essay-extra.js` 642행 근처 `statisticsView`)
  - 학생 한 명을 고르면 점수 성장을 `<canvas>` 선으로 그립니다.
  - 색이 `#216747`로 고정돼 있고, 축·눈금·접근성 설명이 없습니다. 어두운 테마에서도 색이 그대로입니다.

## 구현 결정

### 1. 공용 SVG 그래프 함수 (`학생용_프로그램/essay.js`, 전역)
- `svgEl(tag, attrs)`: `document.createElementNS('http://www.w3.org/2000/svg', tag)`에 속성을 붙입니다.
- `tgBarSvg(parts, {label, width=120, height=10})`
  - `parts`는 `[{value, kind}]`입니다. kind는 `done`, `miss`, `help`, `empty` 중 하나입니다.
  - 가로 막대 하나를 그립니다. 합이 0이면 `empty` 칸 하나만 그립니다.
  - `viewBox="0 0 width height"`를 쓰고, CSS에서 `width:100%;max-width:…px`로 줄어들게 합니다.
  - `role="img"`, `aria-label=label`, `<title>`=label을 붙입니다.
- `tgLineSvg(points, {label, yMax=1, yLabel, xLabel})`
  - `points`는 `[{x: 표시용 문자열, y: 0~yMax 숫자, title}]`입니다.
  - 크기는 `viewBox="0 0 640 200"`이고, 왼쪽 여백 40, 아래 여백 28입니다.
  - y 눈금선은 0, 50%, 100% 세 줄이고 축 글자는 `0`, `50%`, `100%`입니다.
  - x 글자는 점이 8개 이하면 모두, 그보다 많으면 처음·가운데·끝만 씁니다.
  - 선 하나에 점(circle r=4)을 찍고, 점마다 `<title>`을 붙입니다.
  - 점이 1개면 선 없이 점만 그립니다.
  - `role="img"`, `aria-label`을 붙입니다. 그래프 아래에 같은 내용을 담은 `<details><summary>표로 보기</summary>` 표를 둡니다. 화면 읽기 도구와 인쇄용입니다.
- 색은 **CSS 클래스로만** 줍니다. SVG 안에 hex를 쓰지 않습니다. `essay.css`에 다음을 더합니다.
  - `.tg-svg-done{fill:var(--tg-accent)}`
  - `.tg-svg-miss{fill:var(--tg-danger-soft)}`
  - `.tg-svg-help{fill:var(--tg-warning)}`
  - `.tg-svg-empty{fill:var(--tg-surface-2)}`
  - `.tg-svg-grid{stroke:var(--tg-line)}`
  - `.tg-svg-axis{fill:var(--tg-text-muted);font-size:11px}`
  - `.tg-svg-line{stroke:var(--tg-accent);fill:none;stroke-width:3}`
  - `.tg-svg-dot{fill:var(--tg-accent)}`
  - 토큰 이름은 `essay.css`의 실제 정의를 확인해서 씁니다. 없는 토큰이면 비슷한 토큰을 쓰고 보고합니다.

### 2. 06 학생 현황 카드 (`dashboard`)
- 자리: 05 바로가기 카드 **앞**에 둡니다. 번호는 `06 · 학생`이고 제목은 '학생 현황'입니다.
  - 05보다 앞에 오지만 번호가 06인 것은 계획서의 번호를 지킨 것입니다. 05 바로가기를 맨 끝에 둡니다.
- `dashboardNote` 요약: "선택한 학급 학생별 제출과 도움 요청입니다."
- `dashboardNote` 자세히: "진행 중인 과제 가운데 이 학생이 대상인 과제의 제출 수와, 아직 끝나지 않은(요청·확인함) 도움 요청 수입니다. 점수와 평가 결과는 이 카드에 보이지 않습니다."
- 대상 학급은 위쪽에서 고른 학급(`classId`)입니다.
  - 학급이 없으면 `showEmpty(host,'위쪽에서 학급을 고르면 학생별 현황이 보입니다.')`입니다.
  - 학생 명단은 `api('students?class_id='+classId)`로 한 번만 불러옵니다.
- 학생 한 줄의 내용
  - 번호, 이름
  - **제출**: `제출 a / b`. b는 이 학급의 진행 중 과제 가운데 보고서 `students[]`에 이 학생이 있는 과제 수, a는 그중 `submittedStatus`인 것입니다.
    - 막대 `tgBarSvg([{value:a,kind:'done'},{value:b-a,kind:'miss'}])`
    - b=0이면 '진행 중 과제 없음'만 씁니다.
    - 보고서를 아직 못 불러온 과제가 있으면 줄 끝에 '일부 과제 확인 중'을 작게 씁니다.
  - **도움 요청**: 이 학급 `actionItems` 가운데 `category==='help'`이고 `count>0`이며 학생이 일치하는 것의 수입니다.
    - 학생 일치는 `studentId`로 봅니다. `applyHelpData`가 `request.student_id`를 `studentId`로 같이 저장하도록 한 줄 더합니다.
    - `student_id`가 없는 응답(LAN 등)이면 `student_name`으로 맞춥니다.
    - 0이면 '없음'(흐린 글자), 1 이상이면 '도움 요청 n' 배지(warning 색)를 씁니다.
- 정렬은 select 하나로 고릅니다(기본 '번호순').
  - '번호순'
  - '먼저 살펴볼 학생': 도움 요청 내림차순 → 미제출 수 내림차순 → 번호순
- 줄을 누르면 아무 데도 가지 않습니다(이번 카드 범위 밖). 대신 도움 요청 배지는 01 처리 대기열로 스크롤하는 버튼으로 둡니다(`actionCard.scrollIntoView`).
- 갱신
  - `renderSummary(); … renderFeatures();`를 부르는 곳에서 `renderStudents()`도 부릅니다.
  - 도움 요청 상태를 바꾼 뒤(`applyHelpData` 다음)에도 `renderStudents()`를 부릅니다.
- 레이아웃
  - 1280px: 표 모양 그리드 `grid-template-columns: 3rem minmax(6rem,1fr) minmax(10rem,14rem) auto`
  - 390px: 한 학생이 두 줄입니다(번호·이름 / 막대·도움). 가로 넘침 0
- 학생이 40명을 넘어도 모두 보입니다. 카드 안 세로 스크롤은 만들지 않습니다.
- 개인정보: 점수·수준·답안 내용은 보이지 않습니다. 교사 대시보드에만 있는 카드입니다.

### 3. 학습 분석 점수 그래프를 SVG로 (`essay-extra.js` `statisticsView`)
- 642행의 `<canvas>` 코드를 `tgLineSvg`로 바꿉니다.
  - 점: `{x: 'M/D'(r.at), y: r.maximum ? r.total/r.maximum : 0, title: stamp(r.at)+' · '+r.total+'/'+r.maximum+'점 · '+r.version+'회'}`
  - `yMax=1`, `label='동일 기준 점수 성장 기록: '+점 수+'개'`
- 그 밖의 표, 평균 문장은 그대로 둡니다.
- 온라인 빌드가 이 파일을 다르게 바꿔 넣는지(`scripts/firebase_prepare.py`의 replace) 확인합니다. 깨지는 anchor가 있으면 맞춥니다.

## 건드리지 말 것
- 게임 파일, `cloud/deployment-state.json`, `graphify-out/`
- 서버와 API, 01~05 카드의 내용, 핵심 요약 숫자
- 학생 화면

## 시험
- node `tests/test_z4_student_status.js` (vm·문자열 검사)
  - `tgBarSvg`: 합 0이면 empty 칸 하나, aria-label과 title이 있고 hex 색이 없습니다.
  - `tgLineSvg`: 점 1개·3개·12개에서 circle 수가 맞고, x 글자 수 규칙을 지키며 '표로 보기' 표가 있습니다.
  - 학생 줄 계산 함수(따로 떼어 시험할 수 있게 `studentStatusRows(students, assignments, reports, helpItems)` 같은 순수 함수로 둡니다)
    - 대상 과제 수, 제출 수, 도움 요청 수가 맞습니다.
    - `student_id`가 없으면 이름으로 맞춥니다.
    - '먼저 살펴볼 학생' 정렬이 맞습니다.
  - `essay-extra.js`에 `getContext('2d')`와 `#216747`이 더는 없습니다.
- 화면 캡처 `tests/capture_z4.js`
  - 본보기: `capture_z3.js`. LAN 합성 데이터를 씁니다: 학생 6명, 진행 중 과제 2개, 제출 일부, 도움 요청 2건.
  - 1280px과 390px, 밝은 테마와 어두운 테마에서 찍습니다. `--quick`이면 1280 밝은 테마만 찍습니다.
  - 화면
    - `dashboard-students`: 06 카드
    - `dashboard-students-sorted`: '먼저 살펴볼 학생' 정렬
    - `stats-svg`: 학습 분석에서 학생을 골랐을 때의 SVG 그래프
  - 확인 항목(assert)
    - 390px 넘침 0
    - 06 카드 줄 수가 6
    - 도움 요청 배지 수가 합성 데이터와 같음
    - SVG 안에 `fill="#`가 없음
    - 어두운 테마에서 막대 done 색이 `--tg-accent` 계산값과 같음
- 기존 시험 다시 돌리기
  - node: `test_essay_browser.js`, `test_firebase_cloud_ui.js`, `test_cross_screen_x3.js`, `test_z2_class_manage.js`, `test_z3_observation_form.js`
  - 대시보드를 다루는 기존 시험(찾아서, 예: `test_dashboard*`, `test_teacher_dashboard*`)
  - Python: `test_essay_assets.py`, `test_firebase_build_source.py`, `test_build_patch_anchors.py`(오래 걸립니다. 뒤에서 돌리세요)

## 완료 조건
- 위 시험과 캡처가 모두 통과합니다. 390px 넘침은 0입니다.
- 커밋은 `task/Z-sonnet`에 합니다. 푸시, 병합, 브랜치 전환은 하지 않습니다.
