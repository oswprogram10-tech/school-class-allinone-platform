# UI-PLT-08 작업 보고

- 브랜치: `task/UI-PLT-08-opencode`
- 갈라진 곳: `codex/app-converter-release-20261104`
- 작업 폴더: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-08-opencode`
- 바꾼 파일: `학생용_프로그램/essay.js`, `학생용_프로그램/essay.css`, `tests/test_student_inquiry_home.js`, `docs/ui-screens/UI-PLT-08/`(사진 8장), 이 보고서
- 바꾸지 않은 것: `cloud/site/`, 게임 파일, 교사 화면, 공개 페이지, `:root` 토큰, `docs/design/tokens.json`, `docs/design/design-system.md`, `graphify-out/`, `.superdesign/`

## 구현 내용

### 1. 목록을 두 묶음으로
- `studentHome()`의 지역 `render()`를 `drawActivities()`로 이름을 바꿨다(전역 `render`와 겹치지 않게). 호출부(`group.onchange`, 초기 그리기, 로딩 실패 처리)도 함께 바꿨다.
- 보이는 활동을 `section.student-activity-group` 두 개로 나눈다.
  - `data-group="tasks"` + `h3.student-activity-group-title` "해야 할 과제": `kind`가 `assignment`·`general`.
  - `data-group="together"` + `h3.student-activity-group-title` "함께 하는 활동": `kind`가 `game`·`inquiry`.
- 두 묶음 모두 `.student-activity-list` 안에 들어가고, tasks를 먼저 그린다. 빈 묶음은 그리지 않으며, 둘 다 비면 기존 `p.student-activity-empty` 문구를 그대로 쓴다.
- 묶음 안 정렬은 기존 `activitySort` 그대로다. 필터 `select`(`studentHomeFilter`, `now`·`done`·`all`, 기본 `all`)는 학생 홈의 첫 번째 `SELECT`이며 두 묶음에 함께 적용된다.

### 2. 해야 할 과제 강조
- 카드 `className`은 정확히 `student-activity-card` 그대로 두었다. 강조는 `dataset.activityEmphasis='primary'`로만 표시한다.
- `assignment`·`general`이면서 `complete`·`past`·`scheduled`가 아닌 카드에만 `primary`를 준다.
- CSS(모두 `body[data-role="student"] #workspace …` 아래):
  - 강조 카드: 1px `--tg-text` 테두리 + 왼쪽 4px `--tg-accent` 띠, 제목 20px/800, 상태 알약 `--tg-accent-soft`/`--tg-accent-text`, 버튼은 `--tg-accent`로 칠한 기본 모양.
  - 1280px에서 과제 카드는 전체 폭 한 줄에 하나.
  - 함께 하는 활동: 제목 16px/700, "다음 행동" 13px(숨기지 않음), 버튼은 보조 모양, 761px 이상 2열·1100px 이상 3열.
  - 게임·탐구의 "지금 참여할 수 있어요" 알약은 중립(`--tg-surface-2`/`--tg-text`)으로 바꿨다. `revision`·`past` 색 규칙은 그대로다.

### 3. 경고·새로고침·링크 정리
- `p.student-activity-warning`과 "다시 확인" 버튼을 `div.student-home-alerts`로 옮겨 `student-activity-summary` 바로 아래, 목록 위에 두었다. class와 문구는 그대로다.
- "다시 확인"은 `sourceErrors`를 비우고 `loading=true`로 만든 뒤 `loadExtraActivities()`를 다시 부른다. 이미 있는 활동은 `seen`으로 걸러진다.
- "활동 새로고침"은 `div.student-home-toolbar` 안, 필터 `select` 오른쪽 보조 버튼으로 옮겼다. 동작은 `refresh()` 뒤 전역 `render('student-home')`이다.
- 아래 버튼 5개는 `nav.student-home-links`(제목 `p.student-home-links-title` "내 기록·설정") 한 줄로 모았다. 조건(`typeof … === 'function'`, `isCloudMode()`)과 누를 때 동작은 그대로이고, 링크 버튼은 최소 높이 40px다.

### 4. 오프라인 보관 과제 카드
- `card(parent,'오프라인 보관 과제')`를 `foldCard(parent,'오프라인 보관 과제')`(기본 닫힘)로 바꿨다.
- 목록을 채운 뒤 보관본이 1개 이상이면 `details.open=true`로 펼친다. 보관본이 없거나 기기 보관 키를 못 쓰면 접힌 채로 둔다. 안의 문구와 동작은 그대로다.

### 5. 답안 단계 표시 (390px 한 줄)
- 단계 라벨을 `span.step-index`(번호), `span.step-dot`, `span.step-label`(이름)로 나눴다.
- 600px 이하에서 `.student-step-bar`는 `repeat(4, minmax(0, 1fr))` 가로 한 줄이고, 각 칸은 번호 원만 보인다. `is-current` 칸만 이름을 함께 보이고, `is-done` 칸은 번호 자리에 체크가 뜬다.
- 이름은 `display:none`이 아니라 시각적 숨김(`position:absolute; clip; clip-path`)으로 숨겨 화면 낭독기는 그대로 읽는다. `aria-current`, `role`, 탭 구조는 그대로다. 601px 이상 모양은 바꾸지 않았다.
- `step-label` 앞에 공백 한 칸을 두었다. 기존 `test_essay_browser.js`의 `textContent.startsWith('제출 완료')` 검사가 노드 시작 텍스트와 충돌하지 않게 하기 위해서다(화면 표시는 `3. 제출 완료` 그대로).

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --test tests/test_student_inquiry_home.js` | 6 tests / 6 pass / 0 fail (새 시험 3개 포함) |
| `node --test tests/test_essay_browser.js` | 46 tests / 46 pass / 0 fail |
| `node tests/test_firebase_cloud_ui.js` | exit 0, `"passed": true` (`firebaseEmulatorsStarted` 0, `networkRequests` 0, `physicalDevicesTested` 0) |
| `node --test tests/test_app_launcher.js` | 1 test / 1 pass / 0 fail |
| `node --test tests/test_essay_offline.js` | 21 tests / 21 pass / 0 fail |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_build_patch_anchors.py"` | Ran 3 tests, OK |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_design_tokens.py"` | Ran 6 tests, OK |
| `node tests/run_browser_35.js` | 실행 불가 — `Error: Cannot find module 'playwright'`. 카드 지시대로 고치지 않고 보고만 한다. |

새로 넣은 시험 3개:
- `Student home: tasks and together activities are drawn in separate groups`
- `Student home: only pending tasks are emphasized`
- `Student home: retry reloads activities and the warning sits above the list`

시험 하네스에는 탐구 API가 첫 요청만 실패하고 다음 요청은 성공하는 `inquiryErrorOnce` 옵션을 더했다.

## 화면 사진

`node tests/capture_ui_screens_edge_student.cjs --card UI-PLT-08 --screens student-home,student-answer`로 캡처했다(합성 고정 서버, 운영 데이터 없음).

- `docs/ui-screens/UI-PLT-08/student-home-light-1280.png`
- `docs/ui-screens/UI-PLT-08/student-home-dark-1280.png`
- `docs/ui-screens/UI-PLT-08/student-home-light-390.png`
- `docs/ui-screens/UI-PLT-08/student-home-dark-390.png`
- `docs/ui-screens/UI-PLT-08/student-answer-light-1280.png`
- `docs/ui-screens/UI-PLT-08/student-answer-dark-1280.png`
- `docs/ui-screens/UI-PLT-08/student-answer-light-390.png`
- `docs/ui-screens/UI-PLT-08/student-answer-dark-390.png`

캡처 하네스의 탐구 요청이 실패하도록 되어 있어 홈 사진에는 "일부 활동을 확인하지 못했어요" 경고가 함께 보인다. 그 상태에서도 "해야 할 과제" 묶음이 "함께 하는 활동"보다 먼저 나온다.

## 390px 가로 스크롤·단계 표시 확인

Edge CDP + `tests/device_server.py` 합성 서버로 390×844에서 쟀다(임시 스크립트는 측정 후 삭제).

- 학생 홈: `innerWidth=390`, `document.documentElement.scrollWidth=390`, `document.body.scrollWidth=390`, 묶음 순서 `["tasks","together"]` → 가로 스크롤 없음.
- 답안 화면: `innerWidth=390`, `document.documentElement.scrollWidth=390`, `document.body.scrollWidth=390`, `.step-item` 4개, `.student-step-bar` 폭 282px → 가로 스크롤 없음, 한 줄.

## 완료 확인

- [x] 시험 통과(실패는 원인과 함께 보고) — 위 표. `run_browser_35.js`만 Playwright 미설치로 실행 불가.
- [x] `docs/ui-screens/UI-PLT-08/`에 화면별 `<light|dark>-<1280|390>` 사진 — 2화면 × 2테마 × 2폭 = 8장.
- [x] 390px에서 페이지 가로 스크롤 없음 — 홈·답안 모두 `scrollWidth = 390`.
- [x] 학생 홈 첫 화면(390px)에 "해야 할 과제" 묶음이 게임보다 먼저 보임 — DOM 순서 `tasks` → `together`, 사진으로도 확인.
- [x] 390px 답안 화면의 단계 표시가 한 줄 — 4칸 가로 배치, `scrollWidth = 390`.
- [x] 어두운 화면에서 강조 카드 띠·알약 색이 구분됨 — `student-home-dark-390.png`, `student-home-dark-1280.png`에서 강조 테두리·왼쪽 띠·알약과 중립 알약이 구분됨.
- [x] `.mece/cells/UI-PLT-08/REPORT.md`, 커밋 1개 — 이 문서와 아래 커밋.

## 참고

- 활동 수집 규칙(`assignmentActivity`, `generalTaskActivity`, `gameActivity`, `inquiryActivity`), 상태 문장, 정렬, API 호출, `navigateTo`·`openUtilityPanel` 동작은 바꾸지 않았다.
- `cloud/site/cloud-learning-ui.js`, `cloud/site/cloud-external-links-ui.js`가 `studentHome` 뒤에 붙이는 카드는 그대로이며, 이 작업에서 `cloud/site/`는 건드리지 않았다.
