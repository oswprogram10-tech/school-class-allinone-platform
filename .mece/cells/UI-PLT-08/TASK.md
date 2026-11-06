# UI-PLT-08 학생 홈 정리: 오늘 할 과제 먼저, 함께 하는 활동은 아래로

## 목표
학생이 로그인하자마자 "오늘 내가 할 것"을 바로 알게 한다.
- 지금은 평가 과제와 게임·탐구 활동이 같은 크기·같은 버튼으로 섞여 있다(점검 11번).
- 경고 문장과 버튼 5~6개가 목록 아래에 흩어져 있다.
- 학생 답안 화면의 단계 표시가 390px에서 세로 4줄로 길어진다(점검 12번).

먼저 읽을 것:
- `docs/design/design-system.md`
- `docs/design/ui-audit-2026-11-06.md` (이 카드는 점검 11·12번을 다룬다)
- 지금 화면 사진: `docs/ui-screens/UI-AUDIT-20261106/student-home-light-{1280,390}.png`, `student-answer-light-390.png`

**`codex/app-converter-release-20261104`에서 갈라진다.**

## 대상과 위치 (`학생용_프로그램/` 기준)

| 부분 | 그리는 곳 |
|---|---|
| 학생 홈 | `studentHome()` essay.js 3097행 |
| 활동 카드 | 같은 함수 안 `activityCard()` 약 3263행, 목록 그리기 `render()` 약 3278행 |
| 게임·탐구·일반 과제 불러오기 | `loadExtraActivities()` 약 3312행 |
| 아래 버튼들 | 약 3344~3349행 |
| 답안 단계 표시 | `studentAnswer()` 안 `student-step-bar` 약 4206행 |
| CSS | 학생 활동 카드 `essay.css` 약 3692~3760행, 단계 표시 약 4193~4260행(`.student-step-bar`) |
| 온라인판 덧붙임 | `cloud/site/cloud-learning-ui.js` 1095행("학급 AI 사용 약속"), `cloud/site/cloud-external-links-ui.js` 267행("외부 수업 링크"). 둘 다 `studentHome` 뒤에 카드를 붙인다. **고치지 않는다.** |

## 구현 결정

1. **목록을 두 묶음으로.** `studentHome` 안 `render()`가 보이는 활동(`visible`)을 둘로 나눠 그린다.
   - "해야 할 과제": `kind`가 `assignment` 또는 `general`.
   - "함께 하는 활동": `kind`가 `game` 또는 `inquiry`.
   - 각 묶음은 `section.student-activity-group`(`data-group="tasks"` / `"together"`) 안에 `h3.student-activity-group-title` 제목과 카드들을 둔다. 둘 다 `items`(`.student-activity-list`) 안에 들어간다.
   - 한 묶음이 비면 그 묶음은 그리지 않는다. 둘 다 비면 지금처럼 `p.student-activity-empty` 하나만 그린다(문구 그대로).
   - 묶음 안 순서는 지금 `activitySort` 그대로다.
   - 필터 `select`(`studentHomeFilter`, 값 `now`·`done`·`all`, 기본 `all`)는 그대로 두고 두 묶음 모두에 적용한다.

2. **해야 할 과제를 더 크게.**
   - 카드 `className`은 **정확히 `student-activity-card` 그대로** 둔다(시험이 `className ===`으로 찾는다). 강조는 data 속성으로만 한다.
   - `activityCard()`에서 `kind`가 `assignment`·`general`이고 `complete`·`past`·`scheduled`가 모두 아니면 `item.dataset.activityEmphasis='primary'`.
   - 강조 카드: 1px `--tg-text` 테두리, 왼쪽 4px `--tg-accent` 띠, 제목 20px 800, 버튼은 칠한 기본 모양(`student-activity-action`에 CSS로 배경 `--tg-accent`). 1280px에서 한 줄에 하나(전체 폭).
   - "함께 하는 활동" 카드: 작게. 제목 16px 700, "다음 행동" 문장은 숨기지 않되 13px, 버튼은 보조 모양. 761px 이상에서 2열, 1100px 이상 3열.
   - 상태 알약 색: 강조 카드 `--tg-accent` 계열, 게임·탐구의 "지금 참여할 수 있어요"는 중립(`--tg-surface-2` 바탕, `--tg-text` 글자). 지금 노란색은 경고처럼 보여 쓰지 않는다. `revision`·`past` 상태 색 규칙은 그대로.
   - 모든 새 CSS 선택자는 `body[data-role="student"] #workspace …` 아래에 둔다.

3. **경고와 버튼 정리.**
   - 경고(`p.student-activity-warning`)와 "다시 확인" 버튼은 목록 **위**, 요약 문장(`student-activity-summary`) 바로 아래로 옮긴다. class와 문구는 그대로.
   - "다시 확인"은 지금 `studentHome` 안의 지역 `render`를 불러 목록만 다시 그린다(이름이 겹쳐 전역 `render`가 아니다). 실제로 다시 불러오도록 바꾼다: `sourceErrors`를 비우고 `loading=true`로 한 뒤 `loadExtraActivities()`를 다시 부른다. 이미 있는 활동은 `seen`으로 걸러져 중복되지 않는다.
   - "활동 새로고침"은 필터 `select` 오른쪽 같은 줄(`div.student-home-toolbar`)의 보조 버튼으로 옮긴다. 동작은 `refresh()` 뒤 전역 화면 다시 그리기여야 한다. 지역 `render`와 이름이 겹치므로 `window.render?.('student-home')`처럼 전역을 분명히 부르거나, 지역 함수 이름을 `drawActivities`로 바꾼다(권장: 지역 함수 이름 변경. `group.onchange` 등 호출부도 함께).
   - 아래의 "개인정보 안내·내 요청", "내 할 일·알림장 확인", "내 성장 포트폴리오", "그림 비밀번호 설정", "화면 맞춤·접근성 설정"은 `nav.student-home-links` 한 줄로 모은다. 제목 `p.student-home-links-title` "내 기록·설정". 링크 모양 작은 알약(높이 36px 이상, 누르기 쉬운 크기 유지). 조건(`typeof … === 'function'`, `isCloudMode()`)과 누를 때 동작은 그대로다.

4. **오프라인 보관 과제 카드.** 약 3351행 `const offlineCard=card(parent,'오프라인 보관 과제')`를 UI-PLT-06의 `foldCard(parent,'오프라인 보관 과제')`(닫힘)로 바꾼다. 목록을 비동기로 채운 뒤 보관본이 1개 이상이면 `details.open=true`로 펼친다. 보관본이 없거나 기기 보관을 못 쓰는 경우는 접힌 채로 둔다. 안의 문구와 동작은 그대로.

5. **답안 단계 표시 (점검 12번).**
   - 600px 이하에서 `.student-step-bar`를 가로 한 줄 4칸으로 둔다. 칸마다 번호 원만 보이고, 지금 단계(`is-current`)만 이름을 함께 보인다. 지난 단계는 체크 표시.
   - 글자는 지우지 않는다. 이름은 CSS로만 숨기고(시각적 숨김 방식, `display:none` 금지) 화면 낭독기는 그대로 읽는다. `aria-current`, `role` 그대로.
   - 601px 이상 모양은 그대로다.

## 건드리지 말 것
- 활동을 모으는 규칙(`assignmentActivity`, `generalTaskActivity`, `gameActivity`, `inquiryActivity`), 상태 문장, 정렬, API 호출, `navigateTo`·`openUtilityPanel` 동작.
- 시험이 찾는 것:
  - 카드 `className === 'student-activity-card'`, `data-activity-kind`, `data-activity-id`, `data-activity-state`, `data-assignment-id`.
  - class `student-activity-summary`, `student-activity-warning`, `student-activity-empty`, `student-activity-due`, `student-activity-state`.
  - 필터 `select`가 학생 홈에서 **첫 번째 `SELECT`**라는 점, 값 `now`·`done`·`all`, 기본 `all`.
  - 문구 "확인된 활동이 없어요.", "아직 배정된 활동이 없어요.", "일부 활동을 확인하지 못했어요", "탐구실 바로 열기", "지금 참여할 수 있어요".
  - 답안 화면: `step-item` 4개, `is-current`·`is-done` class, 탭(`role=tab`) 구조.
- `cloud/site/` 전체, 게임 파일, 교사 화면, 공개 페이지.
- `:root` 토큰 블록, `docs/design/tokens.json`, `docs/design/design-system.md`.
- `graphify-out/`, `.superdesign/`, 배포·푸시.

## 테스트
- `tests/test_student_inquiry_home.js`에 시험 세 개를 더한다. 실행: `node --test tests/test_student_inquiry_home.js`
  - `Student home: tasks and together activities are drawn in separate groups`
    - 평가 과제 1개, 게임 1개, 탐구(in_progress) 1개. `section.student-activity-group[data-group="tasks"]` 안에 과제 카드, `[data-group="together"]` 안에 게임·탐구 카드가 있고, tasks 묶음이 먼저다.
  - `Student home: only pending tasks are emphasized`
    - 아직 안 한 평가 과제 카드는 `dataset.activityEmphasis==='primary'`, 게임 카드와 제출한 과제 카드는 아니다.
  - `Student home: retry reloads activities and the warning sits above the list`
    - 탐구 API가 처음엔 실패, 두 번째는 성공하게 한다. 경고가 첫 묶음보다 앞에 있고, "다시 확인"을 누르면 탐구 카드가 생기고 경고가 사라진다.
- 기존 시험:
  - `node --test tests/test_student_inquiry_home.js` 전체
  - `node --test tests/test_essay_browser.js`
  - `node tests/test_firebase_cloud_ui.js`
  - `node --test tests/test_app_launcher.js`
  - `node --test tests/test_essay_offline.js` (오프라인 보관 과제 카드를 찾는다)
  - Python: `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "<파일명>.py"`로 `test_build_patch_anchors.py`, `test_design_tokens.py`
  - `node tests/run_browser_35.js`: Playwright가 없어 실행이 안 되면 고치지 말고 보고한다.
- 화면 사진: `node tests/capture_ui_screens_edge_student.cjs --card UI-PLT-08 --screens student-home,student-answer`

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] `docs/ui-screens/UI-PLT-08/`에 화면별 `<light|dark>-<1280|390>` 사진
- [ ] 390px에서 페이지 가로 스크롤 없음
- [ ] 학생 홈 첫 화면(390px)에 "해야 할 과제" 묶음이 게임보다 먼저 보임
- [ ] 390px 답안 화면의 단계 표시가 한 줄
- [ ] 어두운 화면에서 강조 카드 띠·알약 색이 구분됨
- [ ] `.mece/cells/UI-PLT-08/REPORT.md`, 커밋 1개
