# UI-PLT-05 결과 보고

## 요약

- 교사 대시보드를 시안 C(설계도 스타일)로 바꾸고, 제출 waffle·지표 미터·과제 막대·준비 상태 구간·처리 목록 미터를 붙였다. 밝게/어둡게, 1280/390 모두 확인했다.
- 작업 위치: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-05-opencode`
- 브랜치: `task/UI-PLT-05-opencode` (갈라진 기준: `codex/app-converter-release-20261104`, HEAD `686b816f7d980cf26d49bb7f9dbb929e5abb61b1`)
- 단일 커밋으로 기록했다. `main` 병합·푸시는 하지 않았다.
- 범위는 대시보드뿐이다. `:root` 토큰 블록, `docs/design/tokens.json`, `docs/design/design-system.md`, 다른 화면 CSS, API·데이터 흐름은 바꾸지 않았다.
- 기존 대시보드 규칙은 **삭제 없음**. 새 블록이 뒤에서 덮어쓴다.

## 바꾼 파일

| 파일 | 내용 |
|---|---|
| `학생용_프로그램/essay.js` | 카드 머리(`card(parent,title,index)`), 두 칸 소개와 제출 waffle, 지표 미터, 과제/결과 분할 패널, 준비 상태 요약·구간·mono 로그인 값, 처리 행 미터, 필터 `is-zero`, 기능 아이콘·muted 지표, `total` 전달 |
| `학생용_프로그램/essay.css` | 파일 끝에 `/* UI-PLT-05 dashboard blueprint */` 블록 1개(24,114바이트) 추가. 전체 4,687행. 새 규칙은 모두 `body.dashboard-view` 아래에 있다. |
| `tests/test_essay_browser.js` | 카드가 요구한 시험 3개 추가(아래 참고) |
| `docs/ui-screens/UI-PLT-05/teacher-dashboard-{light,dark}-{1280,390}.png` | 완료 확인용 화면 사진 4장 |
| `.mece/cells/UI-PLT-05/REPORT.md` | 이 보고서 |

`git diff --stat`: 3개 소스/시험 파일, 838 insertions, 30 deletions(대부분 JS의 기존 마크업 교체).

## 구현 결정 대응

1. **범위와 CSS 위치** — 대시보드만 바꿨다. 새 규칙은 모두 `body.dashboard-view` 아래이며, `essay.css` 끝의 `/* UI-PLT-05 dashboard blueprint */` 한 블록에만 있다. 공통 머리글·메뉴·푸터 규칙은 건드리지 않았다. 쓸모없어진 기존 규칙은 **삭제하지 않았다(삭제 없음)**.
2. **대시보드 전용 변수** — `body.dashboard-view`에 `--bp-ink`, `--bp-shadow`, `--tg-mono`, `--chart-done: #38c98a`, `--chart-pending: #c98a1a`, `--chart-miss`를 두었고, `:root[data-theme="dark"] body.dashboard-view`에 `--bp-ink`, `--bp-shadow: 5px 5px 0 #000`, `--chart-done: #25a06b`, `--chart-pending: #c4831c`를 두었다. 새 16진수 색에는 "색약 구분 검사를 통과한 그래프 전용 색" 주석을 붙였다. `:root` 토큰 블록과 `tokens.json`은 그대로다.
3. **바탕과 패널** — 20px 간격 점무늬(밝게 .07, 어둡게 흰 점 .06)를 `body.dashboard-view`에 깔았다. `.dashboard-intro`, 대시보드 안 `section.card`, `.dashboard-split`은 1px 테두리·작은 반경·`5px 5px 0` 그림자(600px 이하 3px)를 쓴다.
4. **머리** — 소개를 `1.4fr / 1fr` 두 칸으로 나눴다. 왼쪽은 eyebrow, 44px 제목, 범위·새로고침·집계 기준 접기, 오른쪽은 `.dashboard-intro-chart`다. 차트가 없으면 `hidden`과 `is-chart-hidden`으로 한 칸이 된다.
5. **섹션 머리** — `card()`가 `01 · 처리 대기열` … `05 · 바로가기` 색인을 만들고, `.dashboard-card-head` 안에 제목·요약·오른쪽 `자세히` 접기를 둔다.
6. **핵심 요약** — 6열 격자, 1px `--bp-ink` 칸 구분, 44px mono 값(`--tg-accent-text`), 미제출·채점 대기는 `--tg-warning`. 제출/미제출/채점 대기 아래에 대상 대비 미터를 붙였다.
7. **제출 waffle** — 15열, 기본은 대상 수만큼 칸, 150 초과면 100칸(1% 모드, 제출 3/200 → 2칸). 완료는 `--chart-done`, 나머지는 `--chart-miss` 빗금, 1:1 비율·1px 테두리. waffle과 미터에 `role="img"`, `aria-label`, 같은 `title`을 넣었고 비율·범례·채점 대기 수치를 함께 표시한다. 1% 모드 캡션은 "한 칸 = 제출 대상의 1%".
8. **과제/결과 분할 패널** — `.dashboard-split` 1.35fr/1fr, 760px 이하 1열. 과제 막대는 14px, 1px 테두리, 제출/미제출 빗금/채점 대기/채점 완료 색, 0~대상 축과 수치 줄을 붙였다.
9. **운영 준비** — 구간 줄(12px, 4px 간격, 1px 테두리, ok `--chart-done`, warn `--chart-pending`, neutral `--tg-surface-2`)과 3열 격자(1px `--bp-ink` 선, 760px 이하 1열)를 넣었다. `.readiness-value`는 tone 알약이고 로그인 측정만 `is-mono` 글자다.
10. **처리 목록** — 필터/정렬 줄은 위아래 1px 선의 `--tg-surface-2` 띠, 필터는 알약이며 활성은 `--tg-text` 바탕/`--tg-surface` 글자, 0건은 `is-zero`로 흐리게. 행은 150px | 1fr | auto 3열, 분류 알약·26px mono 건수·미터·비율, 600px 이하 1열·CTA 전체 폭. CTA는 알약이고 첫 행만 `--tg-accent`로 칠했다. 채점 대기 분류 알약은 `--tg-warning-soft`.
11. **기능 영역** — 4열(1024px 이하 2열, 600px 이하 1열), 1px 선 격자. 각 article 앞에 40px 상자 안 22px `span.dashboard-feature-icon.is-<lesson|materials|activity|classes>`(`aria-hidden`)를 두고, CSS `mask`/`-webkit-mask` + `currentColor`로 시안의 네 SVG 경로를 data URI로 그렸다. JS `innerHTML`은 쓰지 않았다. 사용량 데이터가 없는 활동 지표는 `--tg-text-muted`.

시안에서 가져오지 않은 것(연두 상태 띠, 개인정보 띠·검은 푸터, 머리 장식 그림, 마우스 툴팁)도 그대로 넣지 않았다.

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --check 학생용_프로그램/essay.js` | exit 0 |
| `node --test tests/test_essay_browser.js` | **36 tests, 36 pass, 0 fail** |
| `node tests/test_firebase_cloud_ui.js` | exit 0 (`firebaseEmulatorsStarted: 0`, `networkRequests: 0`, `physicalDevicesTested: 0`) |
| `python -m unittest discover -s tests -p test_firebase_foundation.py` | **15 tests OK**, exit 0 |
| `python -m unittest discover -s tests -p test_build_patch_anchors.py` | **3 tests OK**, exit 0 |
| `python -m unittest discover -s tests -p test_design_tokens.py` | **6 tests OK**, exit 0 |
| `node tests/run_browser_35.js` | **실행 불가 — `Error: Cannot find module 'playwright'`** |

추가한 시험 3개:

- `Teacher Pilot UI: dashboard draws a submission waffle and metric meters` — 30명/1제출에서 waffle 칸 30개·`is-done` 1개, `dashboard-metric-meter` 3개, 값 순서 `['1','30','1','1','29','1']`, waffle/막대의 `aria-label`·`title`·축 존재.
- `Teacher Pilot UI: dashboard waffle switches to percent cells above 150 targets` — 200명/3제출에서 칸 100개·`is-done` 2개, "한 칸 = 제출 대상의 1%" 캡션.
- `Teacher Pilot UI: dashboard hides the submission chart without report data` — 진행 중 과제가 없으면 `.dashboard-intro-chart`가 `hidden`, waffle 칸 0개.

`run_browser_35.js`는 카드 지침대로 고치지 않고 보고한다. Playwright가 전역과 모든 워크트리에 설치되어 있지 않아 이 환경에서 실행할 수 없다. 나머지 브라우저 검증은 저장소에 있는 Edge 캡처 대체 경로(`tests/capture_ui_screens_edge.cjs`)로 수행했다.

## 화면 사진과 육안 확인

`docs/ui-screens/UI-PLT-05/`의 4장:

| 파일 | 크기 |
|---|---|
| `teacher-dashboard-light-1280.png` | 1265 × 3519 |
| `teacher-dashboard-dark-1280.png` | 1265 × 3519 |
| `teacher-dashboard-light-390.png` | 390 × 6945 |
| `teacher-dashboard-dark-390.png` | 390 × 6945 |

- 1280 캡처의 PNG 폭 1265px는 세로 스크롤바 폭 15px 때문이며, 콘텐츠 폭은 1280px다.
- 390 캡처의 PNG 폭이 정확히 **390px**이고 내용이 잘리지 않았다. **가로 스크롤 없음.**
- 어두운 화면에서 모든 그래프의 1px 테두리와 미제출 빗금이 보인다(1280·390 모두 확인).
- 처리 목록에서 **칠해진 기본 버튼은 첫 행의 `기존 화면 열기` 하나뿐**이고 나머지 행 CTA는 테두리 버튼이다(1280·390 확인).
- 그래프마다 `aria-label`과 같은 `title`, 그리고 수치 글자가 함께 있다:
  - waffle: `aria-label`/`title` + `1 / 105건 제출 완료`·범례
  - waffle 채점 미터: `aria-label`/`title` + `채점 대기 1 / 제출 답안 1`
  - 지표 미터 3개: `aria-label`/`title` + 값·설명
  - 과제 막대: `aria-label`/`title` + `제출 … / 대상 …` 수치와 0~대상 축
  - 준비 상태 구간: 컨테이너 `aria-label`/`title` + `확인 완료 0 / 6 · 확인 전 4 · 주의 2` 요약과 항목별 값
- 390 캡처는 여러 화면·폭을 한 번에 찍는 Edge 실행에서 설정 마법사가 찍히는 경쟁이 있어, 최종 390 사진은 390 전용 실행으로 다시 찍었다. 제품 화면 문제가 아니라 캡처 도구의 타이밍 문제다.

## 다른 교사 화면 비교(1280 밝게)

작업 전 베이스 워크트리(`thinkgrow-converter-release-20261104`, 같은 커밋)에서 찍은 베이스라인과, 이 작업 워크트리의 캡처를 픽셀 비교했다. 합성 데이터는 캡처마다 일부 다시 생성된다.

- **학급 화면** (`teacher-classes-light-1280.png`)
  - 두 이미지 모두 1265 × 6413.
  - 차이 bbox `(596, 1161, 736, 4430)`, 45,461 px.
  - 이 영역은 캡처마다 새로 생성되는 합성 로그인 ID 열이다. 그 열(`x 590~745, y 1150~4440`)을 마스크하면 **차이 없음(`None`)**.
- **과제 화면** (`teacher-assignments-light-1280.png`)
  - 두 이미지 모두 1265 × 1778.
  - 차이 bbox `(1126, 825, 1265, 903)`, 10,426 px.
  - 해당 영역은 공통 플로팅 `수업 도구` 런처다(베이스라인에는 보이고 재캡처에는 없음). 이 런처를 숨기는 규칙 `body.dashboard-view .toolkit-launcher{display:none!important}`는 이 작업 전부터 있던 규칙이며 새 블록과 무관하다. 같은 조건으로 **베이스 워크트리에서 다시 캡처해도 런처가 동일하게 사라졌고**, 그 재캡처와 이 작업 캡처의 차이는 합성 데이터 영역 `(99, 1100, 353, 1516)`뿐이었다(런처 영역은 서로 같음). 따라서 런처 유무는 캡처 시점의 표시 상태 차이이지 이 작업의 화면 변경이 아니다.
  - 런처 영역을 제외하면 과제 화면도 베이스라인과 같다.

결론: 학급·과제 화면에 이 작업으로 인한 UI 변화는 없다.

## 보호 항목 확인

- `dashboard-metric-value`는 정확히 6개, 순서 `['1','30','1','1','29','1']` 유지(30명/1제출 시험).
- `dashboard-toolkit-action`은 정확히 1개.
- `teacher-action-filter-count`, `teacher-action-row`, `data-action-category` 유지.
- 보호 문구("프로그램 전체 현황", "접근 가능한 활성 학급 전체 …", "제출 1 / 대상 30 · 미제출 29 · 채점 대기 1" 형식, "확정된 평가 기록이 없습니다.") 유지.
- 집계 계산(`reportCounts`, `aggregateReports`), API 호출, 이벤트 연결, 상태 변수는 바꾸지 않았다. 처리 행에 `total`을 실어 미터 비율만 표시하도록 했다.
- `:root` 토큰 블록, `tokens.json`, `design-system.md`, `cloud/site/`, `graphify-out/`, `.superdesign/`은 건드리지 않았다. 카드의 "건드리지 말 것"에 따라 `graphify update`도 실행하지 않았다.
- 푸시·병합 없음.

## 완료 확인

- [x] 시험 통과(36/36). `run_browser_35.js`만 Playwright 부재로 실행 불가 — 원인과 함께 위에 보고.
- [x] `docs/ui-screens/UI-PLT-05/`에 `teacher-dashboard-<light|dark>-<1280|390>.png` 4장.
- [x] 390px 가로 스크롤 없음(폭 390), 어두운 화면에서 그래프 테두리·빗금 보임.
- [x] 칠해진 기본 버튼은 처리 목록 첫 행 하나.
- [x] 그래프마다 `aria-label`·`title`·수치 글자.
- [x] 다른 교사 화면(학급·과제) 사진이 작업 전과 같음 — 위 픽셀 비교 참고.
- [x] `.mece/cells/UI-PLT-05/REPORT.md`, 커밋 1개.

## 검수 수정 (Opus, 병합 전)

- 기존 `#workspace` ID 규칙(essay.css `#workspace summary`, `body[data-role="teacher"] #workspace .teacher-action-filter.is-active`, `#workspace`)이 새 블록보다 우선해 "자세히"·"집계 기준"이 찌그러지고, 활성 필터가 연초록이며, 바깥 흰 패널이 대시보드를 감쌌다. 파일 끝에 `#workspace`를 붙인 수정 블록을 더했다.
- 지표 격자와 과제 막대 목록의 바깥 테두리(상자 안 상자)를 없앴다.
- 700px 이하에서 필터가 한 줄씩 쌓이지 않게 내용 폭으로 바꿨다.
- 어두운 화면 각진 그림자를 `5px 5px 0 var(--tg-line)`로 바꿨다(#000은 바탕과 구분되지 않음).
- 미터 최소 폭을 3%에서 `max(3px, n%)`로 바꿨다(essay.js 3곳).
- 다시 실행: `node --test tests/test_essay_browser.js` 36/36, `test_firebase_cloud_ui.js` exit 0, Python 3종 OK. 화면 사진 4장을 다시 찍었다.
