# UI-PLT-06 결과 보고

## 요약

- 교사 작업 화면 다섯 곳(학급·학생 관리, 과제·제출·채점, 제출 현황, 답안 채점, 문제은행)을 UI-PLT-05 대시보드와 같은 설계도 스타일로 맞췄다.
- 자주 보는 목록을 먼저 두고, 만들기 양식은 `details`로 접었으며, 화면마다 칠한 기본 버튼을 카드의 위계대로 하나로 정리했다.
- 화면에 보이던 개발용 작업 번호 `(W09)`~`(W36)` 표기를 모두 지웠다.
- 작업 위치: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-06-opencode`
- 브랜치: `task/UI-PLT-06-opencode` (갈라진 기준: `codex/app-converter-release-20261104`, HEAD `073c5b17`)
- 단일 커밋으로 기록했다. `main` 병합·푸시는 하지 않았다.
- 범위는 교사 작업 화면과 그 CSS·시험·화면 사진이다. 대시보드(UI-PLT-05), 학생 화면, 공개 페이지, 공통 머리글·메뉴·푸터, `:root` 토큰, `docs/design/tokens.json`, `docs/design/design-system.md`는 바꾸지 않았다.

## 바뀐 파일

| 파일 | 내용 |
|---|---|
| `학생용_프로그램/essay.js` | `foldCard()` 추가, `render()`의 `teacher-work-view` class, `classView`·`assignmentView`·`openReport`·`gradeView`·`problemView` 재배치 |
| `학생용_프로그램/essay.css` | UI-PLT-05 변수 선택자에 `body.teacher-work-view` 추가(값 복사 없음, 배경 점무늬는 대시보드 전용 유지), 끝에 `/* UI-PLT-06 teacher work views */` 블록 추가 |
| `학생용_프로그램/essay-extra.js` | `gradeExtras()`의 피드백·지도 도구·지원 영역을 `foldCard`로 접음 |
| `학생용_프로그램/essay-stage2.js` | 화면 제목의 `(W11)`, `(W16)`, `(W09)`, `(W31)` 표기 제거 |
| `학생용_프로그램/essay-stage3.js` | 화면 제목의 `(W19)`, `(W15 · W17)`, `(W17)`, `(W15 확장)` 표기 제거 |
| `학생용_프로그램/essay-stage4.js` | 화면 제목·버튼의 `(W24)`~`(W36)` 표기 제거 |
| `학생용_프로그램/essay-curriculum.js` | `글쓰기 비계 설정 (W15)` 표기 제거 |
| `tests/test_essay_browser.js` | 새 시험 4개 추가, 기존 문제은행 시험의 편집 트리거를 새 `수정` 버튼으로 갱신 |
| `tests/capture_ui_screens_edge.cjs` | 채점 화면을 실제 경로처럼 과제 목록을 거쳐 열고, 늦은 설정 화면 렌더에 덮이지 않도록 재시도 |
| `docs/ui-screens/UI-PLT-06/*.png` | 화면 5개 × 밝게/어둡게 × 1280/390 = 20장 |
| `.mece/cells/UI-PLT-06/REPORT.md` | 이 보고서 |

`git diff --stat`(화면 사진 제외): 9개 파일, 620 insertions, 70 deletions.

## 구현 결정 대응

1. **범위 표시 class** — `render()`가 화면 함수를 부르기 직전에 `document.body?.classList?.toggle('teacher-work-view', role==='teacher' && ['classes','problems','assignments'].includes(view))`를 실행한다. 제출 현황과 채점은 과제 화면에서 열리므로 class가 유지된다. 새 CSS는 모두 `body.teacher-work-view #workspace …` 아래에만 있다.
2. **설계도 변수와 패널** — UI-PLT-05 블록의 `--bp-ink`, `--bp-shadow`, `--tg-mono`, `--chart-*` 정의와 어두운 화면 재정의 선택자에 `body.teacher-work-view`를 더했다. 값은 복사하지 않았고, 바탕 점무늬는 `body.dashboard-view`에만 남겼다. 패널은 1px `--bp-ink` 테두리·`--tg-radius-sm`·`--bp-shadow`(600px 이하 3px), 제목 24px 800(600px 이하 20px)이다. 패널 안의 `section.card`는 테두리·그림자 없이 위 1px `--tg-line` 구분선만 둔다.
3. **`foldCard()`** — `card()` 아래에 추가했다. `section.card.fold-card > details > summary > h2` 구조이며 `details`를 돌려준다. 화살표는 CSS로만 그린다.
4. **학급·학생 관리** — 그리는 순서는 학생 등록 → 학생 목록 → CSV 가져오기(온라인) → 학급 만들기다. 학생 등록은 접지 않고 `inline-form` 한 줄(761px 이상 `120px 1fr auto`, 그 이하 한 열)이다. 번호 입력은 계속 text다. 학생 목록 제목 옆에 `span.roster-count`로 인원을 붙였다. 각 `roster-row`는 읽기 행이고 관리는 `details.roster-manage`("관리" 알약) 안에 번호·이름 수정, 수정 저장, 접속 코드 버튼(기존 조건 그대로), 마지막에 `danger-action`이 붙은 학생 로그인 정지를 둔다. 공동 학급도 같은 읽기 행이며 학생 등록 없이 끝난다. 0명 안내 문구를 추가했다.
5. **과제·제출·채점** — 목록이 먼저, 배포 양식이 뒤다. 배포는 과제가 없을 때만 펼친다. 상태 줄은 상태 알약 + "마감 {날짜}", 마감이 없으면 "마감 없음"이다. 묶음 과제는 앞에 묶음 제목과 번호를 붙인다. "제출 현황·채점"만 칠한 기본 버튼이고, 배포 시작/다시 진행·마감·종료는 `details.assignment-more`("상태 변경") 안으로 옮겼다. 종료에는 `danger-action`을 붙였다.
6. **제출 현황** — 필터 4개를 `report-filters` 한 줄 4열(600px 이하 2열)로 두고, "현황 새로고침"은 필터 줄 오른쪽 끝의 보조 버튼으로 옮겼다. 요약 앞에 제출/미제출(빗금)/채점 대기 막대를 두고 각 칸에 `title`·`aria-label`을 붙였다. 학생 행은 `1fr auto` 격자에 "답안·채점" 기본 버튼을 두고, 기한 연장·재제출 허용/회수는 `details.report-row-more`("기한·재제출") 안으로 옮겼다. 8초 자동 갱신과 포커스 회피는 그대로다.
7. **답안 채점** — 첫 줄 `grading-primary-actions`(이전 학생 | 채점 완료 저장 | 저장 후 다음 학생), 둘째 줄 `grading-secondary-actions`(채점 임시 저장 | 결과 공개 | 목록으로). 다음 학생이 있으면 "저장 후 다음 학생"만 칠한 기본 버튼이고 "채점 완료 저장"은 보조다. 마지막 학생일 때만 "채점 완료 저장"이 기본이 된다. 자주 쓰는 피드백·고쳐 쓰기·대리 입력·맞춤 피드백·지원은 `foldCard`로 접었다. 761px 이상은 답안 1.2fr / 채점 1fr, 사이 1px `--bp-ink` 세로선, 채점 칸은 sticky다.
8. **문제은행** — 검색·분류 4개를 한 줄(검색 2fr, 나머지 1fr, 600px 이하 2열)로 두었다. 결과는 읽기 행으로 바꿔 제목(16px 700) + "교과 · 학년 · 단원" + 오른쪽 "수정"(보조), "보관"(보조, `danger-action`)을 둔다. "수정"은 기존과 같은 `editor(p)`를 부른다. 문제 출제 카드는 계속 항상 보인다.
9. **개발용 표기** — 네 파일의 화면 제목 문자열에서 `(W…)` 표기를 모두 지웠다. 코드 주석은 그대로다. `'✏️ 3.0 맞춤 지도 도구 …'`는 카드대로 `'맞춤 지도 도구 (대리 입력 · 고쳐 쓰기)'`로 바꿨다. 제목 앞 이모지는 건드리지 않았다.
10. **위험한 동작 버튼** — 기존 `danger-action` 규칙이 없어 UI-PLT-06 블록에 보조 버튼 모양 + `--tg-danger` 글자색 + 테두리 40% 규칙을 추가했다. 확인 창 동작은 그대로다.
11. **수업 도구 버튼** — `.toolkit-launcher`는 그대로 두고 `body.teacher-work-view #workspace`에 `padding: 0 0 88px`을 주어 마지막 내용이 가리지 않게 했다.

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --check` (수정한 JS 6개, 시험·캡처 스크립트 2개) | 모두 exit 0 |
| `node --test tests/test_essay_browser.js` | **40 tests, 40 pass, 0 fail** |
| `node tests/test_firebase_cloud_ui.js` | exit 0 (`passed: true`, `firebaseEmulatorsStarted: 0`, `networkRequests: 0`, `physicalDevicesTested: 0`) |
| `python -m unittest discover -s tests -p test_roster_csv_import.py` | **15 tests OK** |
| `python -m unittest discover -s tests -p test_firebase_foundation.py` | **15 tests OK** |
| `python -m unittest discover -s tests -p test_build_patch_anchors.py` | **3 tests OK** |
| `python -m unittest discover -s tests -p test_design_tokens.py` | **6 tests OK** |
| `node tests/run_browser_35.js` | **실행 불가 — `Error: Cannot find module 'playwright'`** |

`run_browser_35.js`는 카드 지침대로 고치지 않고 보고한다. 이 환경에는 Playwright가 설치되어 있지 않다. 브라우저 확인은 저장소에 있는 Edge 캡처 대체 경로(`tests/capture_ui_screens_edge.cjs`)로 수행했다.

추가한 시험 4개:

- `Teacher work UI: classView lists students before the forms and folds class creation` — 첫 패널 "학생 등록", 둘째 "학생 목록", "새 학급 만들기" `details` 닫힘, `roster-row` 2개와 각 행의 `details.roster-manage` 안 "접속 코드 재발급".
- `Teacher work UI: assignmentView shows the list first and folds deployment when assignments exist` — 첫 패널 "과제·제출 현황", "새 과제 배포" 닫힘, "마감 없음" 표시, "마감"·"종료"가 `details.assignment-more` 안.
- `Teacher work UI: assignmentView opens deployment when the class has no assignments` — 과제 0개면 "새 과제 배포" `details` 열림.
- `Teacher work UI: gradeView has one filled primary action` — 다음 학생이 있을 때 `button-primary`가 정확히 1개이고 글자가 "저장 후 다음 학생".

## 화면 사진과 눈검사

`docs/ui-screens/UI-PLT-06/`에 20장을 만들었다. 한 화면씩 따로 캡처해 설정 화면이 섞이는 경합을 피했다.

| 화면 | 파일 |
|---|---|
| 학급·학생 관리 | `teacher-classes-{light,dark}-{1280,390}.png` |
| 문제은행 | `teacher-problems-{light,dark}-{1280,390}.png` |
| 과제·제출·채점 | `teacher-assignments-{light,dark}-{1280,390}.png` |
| 답안 채점 | `teacher-grading-{light,dark}-{1280,390}.png` |
| 대시보드(비교용) | `teacher-dashboard-{light,dark}-{1280,390}.png` |

- 1280 캡처 PNG는 세로 스크롤바 15px 때문에 1265px 폭이고, 내용은 1280px 기준이다.
- 390 캡처는 **정확히 390px 폭**이며, `captureBeyondViewport`가 가로로 넓어지지 않았다. 즉 390px에서 페이지 가로 스크롤이 없다.
- 학급 화면: 학생 등록 한 줄 + 학생 목록 읽기 행 + 접힌 "새 학급 만들기". 칠한 기본 버튼은 "학생 등록·접속 정보 발급" 하나다(펼친 "학급 저장" 제외).
- 과제 화면: 목록이 먼저, "새 과제 배포"는 접힘. 행마다 "제출 현황·채점"만 칠했고 "상태 변경"은 접힘.
- 채점 화면: 761px 이상 2칸 + 세로선, 390px 한 칸 + 위쪽 구분선. 칠한 기본 버튼은 "저장 후 다음 학생" 하나.
- 문제은행: 필터 한 줄, 읽기 행, "수정"·"보관" 보조 버튼, "문제 저장"만 칠함.
- 어두운 화면에서도 패널 테두리·그림자·접기 화살표가 보인다.
- 대시보드 1280 밝게 사진을 UI-PLT-05 완성 사진과 픽셀 비교했다. 차이는 합성 과제의 표시 순서가 달라 생긴 글자 영역(940px × 2 + 121px)뿐이고, 레이아웃·색·그림자 규칙 차이는 없다.

## 완료 확인

- [x] 시험 통과(실패는 원인과 함께 보고) — `run_browser_35.js`만 Playwright 부재로 실행 불가
- [x] `docs/ui-screens/UI-PLT-06/`에 화면별 `<light|dark>-<1280|390>` 사진 20장
- [x] 390px에서 페이지 가로 스크롤 없음(캡처 폭 정확히 390px)
- [x] 각 화면에서 칠한 기본 버튼이 결정대로 하나뿐임(학급 화면은 "학생 등록·접속 정보 발급", 펼친 "학급 저장" 제외)
- [x] 화면 문자열에 `(W` + 숫자 표기 0줄
- [x] 대시보드 사진(1280 밝게)이 UI-PLT-05와 같음(합성 데이터 순서 차이만)
- [x] `.mece/cells/UI-PLT-06/REPORT.md`, 커밋 1개

## 판단과 편차

- **기존 시험 1개 선택자 갱신**: 문제은행 결과를 제목 버튼에서 읽기 행으로 바꾸면서, `Question Types UI: score editing persists …` 시험이 찾던 "제목을 포함한 버튼"이 없어졌다. 카드 8번이 "수정" 버튼이 같은 `editor(p)`를 부른다고 정했으므로, 시험이 `수정` 버튼을 누르도록 바꿨다. 시험의 검증 내용(배점 5 유지, 8로 저장)은 그대로다.
- **캡처 스크립트 보정**: `teacher-grading`은 실제 화면처럼 과제 목록을 먼저 렌더해 `teacher-work-view`를 켠 뒤 채점 화면을 열도록 했다. 로그인 직후 늦게 끝나는 설정 저장이 화면을 덮는 경우가 있어, 채점 화면이 유지될 때까지 재시도한다. 앱 동작은 바꾸지 않았다.
- **온라인 CSV 카드 위치**: `tests/test_roster_csv_import.py`가 `fileInput.onchange` 핸들러와 `const box=card(parent,'학생 목록')` 사이 소스를 자른다. 그 줄을 그대로 유지하기 위해 CSV 카드를 분리된 holder에 만든 뒤 학생 목록 뒤에 붙였다.
- **마감 없음 판정**: `due_at`이 없거나 `stamp()`가 "—"를 돌려줄 때 모두 "마감 없음"으로 쓴다.

## 건드리지 않은 것

- API 호출, 데이터 처리, 이벤트 동작, 상태 변수, 확인 창 문구.
- 시험이 찾는 버튼 문구("접속 코드 재발급", "배포 확정", "제출 현황·채점", "답안·채점", "재제출 허용", "채점 완료 저장", "결과 공개", "목록으로", "문제 저장")와 class(`roster-row`, `grading-split-layout`, `grading-rubric-pane`, `grading-answer-pane`), 입력 `name` 속성.
- 대시보드(UI-PLT-05) 화면과 CSS 동작, 학생 화면, 공개 페이지, 공통 머리글·메뉴·푸터.
- `:root` 토큰, `docs/design/tokens.json`, `docs/design/design-system.md`, 설정 마법사, 자료·운영 설정 화면.
- `cloud/site/`, 게임 관련 파일, `graphify-out/`, `.superdesign/`, 배포·푸시.

## 후속 수정 (2차 커밋)

- **대시보드에서 바로 연 제출 현황·채점**: `openReport()`와 `gradeView()` 시작에서 `document.body?.classList?.remove('dashboard-view')`와 `document.body?.classList?.add('teacher-work-view')`를 실행한다. 대시보드의 세 진입 경로(essay.js 1112·1546·1680)로 열어도 새 작업 화면 스타일이 적용된다. 다른 메뉴로 이동할 때는 `render()`의 기존 `toggle`이 class를 정리하므로 그대로 두었다.
- **문제은행 보조 줄**: `[p.subject, p.grade?p.grade+'학년':'', p.unit].filter(Boolean).join(' · ')`로 바꿔 빈 값을 빼고 이어 붙인다.
- **AI 도우미 접기**: `essay-extra.js` 376–377의 `AI 채점 보조`, `맞춤 보충 문제 추천` details는 채점 패널 밖 `.workspace-content` 바로 아래에 붙는다. JS 구조와 문구는 그대로 두고, `body.teacher-work-view #workspace .workspace-content > details` CSS로 위 구분선·굵은 제목·오른쪽 화살표를 입혔다(600px 이하 좌우 여백 18px).
- **시험 1개 추가**: `Teacher work UI: openReport from dashboard switches to teacher-work-view` — body에 `dashboard-view`가 있는 상태에서 `openReport`를 부르면 `teacher-work-view`가 있고 `dashboard-view`가 없음을 확인한다.
- **화면 사진 2장 추가**: `docs/ui-screens/UI-PLT-06/teacher-report-from-dashboard-light-{1280,390}.png`. 실제 대시보드를 렌더한 뒤 `openReport()`를 직접 호출해 캡처했고, 390px 폭은 정확히 390px이다.
- **캡처 스크립트**: `teacher-report-from-dashboard` 화면을 추가해 대시보드 → `openReport()` 경로를 재현한다. 로그인 직후 늦은 설정 화면 렌더가 덮으면 다시 시도한다.

### 2차 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --check` (`essay.js`, `test_essay_browser.js`, `capture_ui_screens_edge.cjs`) | 모두 exit 0 |
| `node --test tests/test_essay_browser.js` | **41 tests, 41 pass, 0 fail** |
| `python -m unittest discover -s tests -p test_roster_csv_import.py` | **15 tests OK** |
| `node tests/capture_ui_screens_edge.cjs --card UI-PLT-06 --screens teacher-report-from-dashboard --widths 1280,390` | 4장 생성 후 밝게 2장만 남김 |

### 2차 완료 확인

- [x] 대시보드에서 연 제출 현황에서도 `teacher-work-view` 스타일 적용(1280·390 사진)
- [x] 문제은행 결과 행에서 빈 교과·학년·단원 값을 빼고 `·`로 이어 붙임
- [x] AI 채점 보조·맞춤 보충 문제 추천 접기가 기본 ▶ 대신 굵은 제목·오른쪽 화살표·위 구분선으로 표시됨
- [x] `node --test tests/test_essay_browser.js` 41/41 통과, 2차 커밋 1개(푸시·main 병합 없음)
