# UI-PLT-05 교사 대시보드 설계도 스타일과 그래프

## 목표
교사 대시보드를 시안 C(설계도 스타일, 생각쑥쑥 색)로 바꾼다. 수치 옆에 그래프를 붙여 제출·채점·준비 상태를 눈으로 바로 읽게 한다. 밝게·어둡게 모두.

먼저 읽을 것:
- `docs/design/design-system.md`
- 시안 원본 `docs/design/references/teacher-dashboard-blueprint-c.html`(합성 데이터, 브라우저로 열어 볼 것)

**`codex/app-converter-release-20261104`에서 갈라진다.**

## 대상과 위치 (`학생용_프로그램/` 기준)
| 부분 | 그리는 곳 |
|---|---|
| 대시보드 전체 | `dashboard()` essay.js 956행 (`body.dashboard-view`를 붙이고 뗌) |
| 머리(intro) | essay.js 977~1006행 |
| 핵심 요약 지표 | `renderSummary()` 1110행 |
| 막대 | `addBarLine()` 1084행, `resultBar()` 1098행 |
| 과제 진행 | `renderAssignments()` 1153행 |
| 운영 준비 | 1284~1300행 |
| 처리할 일 | `actionRow()` 1505행, 필터 1568행, 항목 생성 1746·1759행 |
| 기능 영역 | 1634행 |
| 카드 | `card()` 695행 |
| CSS | `essay.css` 대시보드 1236~1708행, 처리 목록 2167~2380행, 후속 3988~4070행 |

## 구현 결정
1. **범위와 CSS 위치.**
   - 대시보드만 바꾼다. 새 CSS는 모두 `body.dashboard-view` 아래에 둔다. 다른 화면과 공통 머리글·메뉴·푸터에는 영향이 없어야 한다.
   - `essay.css` 끝에 `/* UI-PLT-05 dashboard blueprint */` 블록 하나로 추가한다.
   - 이 블록 때문에 쓸모없어진 기존 대시보드 규칙은 지워도 된다. 지운 규칙은 REPORT에 적는다.
2. **대시보드 전용 변수.**
   - `body.dashboard-view`에 둔다:
     - `--bp-ink: var(--tg-text)`
     - `--bp-shadow: 5px 5px 0 var(--bp-ink)`
     - `--tg-mono: ui-monospace, "Cascadia Mono", Consolas, monospace`
     - `--chart-done: #38c98a`
     - `--chart-pending: #c98a1a`
     - `--chart-miss: var(--tg-line-strong)`
   - `:root[data-theme="dark"] body.dashboard-view`에 둔다:
     - `--bp-ink: var(--tg-line-strong)`
     - `--bp-shadow: 5px 5px 0 #000`
     - `--chart-done: #25a06b`
     - `--chart-pending: #c4831c`
   - 새 16진수 색 옆에는 주석을 단다: "색약 구분 검사를 통과한 그래프 전용 색".
   - `:root` 블록과 `tokens.json`은 바꾸지 않는다.
3. **바탕과 패널.**
   - 바탕: `body.dashboard-view`에 20px 간격 점무늬를 깐다.
     - 방식: 시안의 `data:image/svg+xml` 원 하나. 밝은 화면 불투명도 .07, 어두운 화면 흰 점 .06.
   - 패널 모양: `.dashboard-intro`, 대시보드 안의 `section.card`, 결정 7의 `.dashboard-split`에 적용한다.
     - 테두리 1px `--bp-ink`
     - 모서리 `--tg-radius-sm`
     - 그림자 `--bp-shadow`(폭 600px 이하에서 `3px 3px 0 var(--bp-ink)`)
     - 패널 사이 간격 `--tg-space-5`
   - 카드 안에 카드를 겹치지 않는다.
4. **글꼴과 버튼.**
   - 고정폭 `--tg-mono`는 숫자에만 쓴다: 지표 값, 큰 비율 숫자, 처리 건수, 필터 수, 막대 아래 수치, 결정 6의 구역 번호. 한글 라벨과 버튼은 `--tg-font` 그대로다(시안의 고정폭 한글 라벨은 따르지 않는다).
   - 버튼 모양은 디자인 시스템 4절의 알약을 유지한다(시안의 각진 버튼은 따르지 않는다).
   - 대시보드에서 칠해진 기본 버튼은 처리 목록 첫 행의 "기존 화면 열기" 하나뿐이다(결정 9). "수업 도구", "현황 새로고침"을 포함한 나머지는 보조 버튼이다.
5. **머리(intro)를 두 칸으로 바꾼다.**
   - 마크업: `intro` 안을 두 칸으로 나눈다.
     - 왼쪽 `div.dashboard-intro-main`: 기존 eyebrow → `title` → `scope` → `introActions` → `details.dashboard-intro-details`(summary "집계 기준", 안에 기존 `scopeNote`) 순서.
     - 오른쪽 `div.dashboard-intro-chart`: `renderSummary()`가 채운다.
   - `introActions`는 `summaryCard`에서 이 자리로 옮긴다. `scopeNote` 변수와 1780·1783행의 `textContent` 갱신은 그대로 둔다.
   - 제목: 44px, 800, `--tg-accent-text`, 자간 -.035em. 폭 760px 이하에서는 34px.
   - 배치:
     - 761px 이상: 1.4fr / 1fr 두 칸, 오른쪽 칸은 왼쪽 1px 점선.
     - 그 이하: 위아래, 오른쪽 칸은 위 1px 점선.
6. **구역 번호.**
   - `card()` 결과의 `h2` 앞에 `el('p', '<번호>', {className: 'eyebrow dashboard-section-index'})`를 넣는다.
   - 번호와 이름:

     | 번호 | 카드 |
     |---|---|
     | `01 · 처리 대기열` | 지금 처리할 일 |
     | `02 · 과제` | 과제 진행 |
     | `03 · 결과` | 학습 결과 |
     | `04 · 운영` | 운영 준비 상태 |
     | `05 · 바로가기` | 기능 영역 |

   - 카드 `h2`: 30px 800(600px 이하 24px).
   - "자세히" `summary`: 테두리가 있는 작은 알약. 761px 이상에서는 카드 머리 오른쪽, 그 이하에서는 요약 문장 아래.
7. **과제 진행과 학습 결과를 한 패널 두 칸으로.**
   - `div.dashboard-split`을 `parent`에 넣는다. `assignmentCard`와 `learningCard`는 `card(split, ...)`로 만든다.
   - 안쪽 카드의 테두리·그림자는 없앤다. 두 칸 사이는 1px `--bp-ink` 세로선.
   - 761px 이상에서 1.35fr / 1fr, 그 이하에서 위아래(가로선).
8. **그래프 (이 카드의 핵심).** 공통 규칙:
   - 모든 막대·칸은 1px `--bp-ink` 테두리로 감싼다.
   - 조각 사이에는 2px `--tg-surface` 틈을 둔다.
   - 미제출은 `--chart-miss` 135° 빗금 무늬로 칠한다(`repeating-linear-gradient`, 색만이 아니라 무늬로도 구분).
   - 그래프 요소마다 `role="img"`, `aria-label`, 같은 문장의 `title`을 단다. 마우스 툴팁은 `title`만 쓰고 새 JS 이벤트·타이머는 만들지 않는다.
   - 수치는 항상 글자로도 옆에 보인다.

   **a. 제출 칸 그림(와플)**
   - 함수: `submissionWaffle(aggregate)`. `renderSummary()`가 `.dashboard-intro-chart`를 채운다.
   - 숨기는 경우: 진행 중 과제가 0개이거나, `aggregate.loaded === 0`이거나, `aggregate.total === 0`. 이때는 비우고 `hidden`을 붙인다.
   - 칸 수:
     - `total ≤ 150`: 대상 1건 = 칸 1개. 제출 완료 칸은 `is-done`, 나머지는 `is-miss`.
     - `total > 150`: 칸 100개. 제출 칸 수는 `submitted > 0 ? Math.max(1, Math.round(submitted / total * 100)) : 0`. 캡션 "한 칸 = 제출 대상의 1%"를 붙인다.
   - 모양: 15열 격자, 칸 사이 3px, 최대 폭 330px. 칸 요소는 `aria-hidden`.
   - 위: eyebrow "제출 현황 · 진행 중 과제의 제출 대상".
   - 큰 숫자: `span.dashboard-intro-ratio`(제출 수, 40px mono) + `small` "/ {대상}건 제출 완료".
     - **`dashboard-metric-value` class를 쓰지 않는다.** 시험이 그 값을 센다.
   - 아래: 범례 "제출 완료 a · 미제출 b".
   - 그 아래 채점 미터: "채점 대기 p / 제출 답안 s", 채운 폭 p/s. s가 0이면 빈 미터와 "제출 답안 없음".
   - 일부 과제를 못 불러왔으면(`partialReports && loaded > 0`) 캡션 "확인된 과제만 포함"을 붙인다.

   **b. 지표 미터**
   - `metrics` 배열 끝에 종류 키를 붙이고 `dashboard-metric is-<키>` class를 단다. 키는 `classes`, `students`, `active`, `submitted`, `missing`, `pending`.
   - `submitted`, `missing`, `pending` 지표에만 값 아래 `span.dashboard-metric-meter`를 단다.

     | 지표 | 채운 폭 | 색 |
     |---|---|---|
     | `submitted` | submitted/total | `--chart-done` |
     | `missing` | missing/total | 빗금 |
     | `pending` | pending/submitted | `--chart-pending` |

   - 분모가 0이거나 값이 '—'이면 미터를 만들지 않는다.
   - 0보다 크지만 1% 미만이면 최소 폭 3px.
   - `missing`, `pending`의 값 글자는 `--tg-warning`.
   - 지표 띠 배치:
     - 한 패널 안 6열, 열 사이 1px `--bp-ink` 세로선
     - 1024px 이하 3열, 600px 이하 2열(가로선 포함)
     - 값 44px mono `--tg-accent-text`(600px 이하 34px)
     - 이 결정이 UI-PLT-02 결정 4의 "4열"을 대신한다.
   - "핵심 요약" `h2`는 12px 작은 머리말로 줄이고, 설명 문단은 지표 띠 아래 캡션으로 옮긴다.

   **c. 처리 목록 행 미터**
   - 1746·1759행 항목에 `total`을 더한다: 채점 대기는 `counts.submitted`, 미제출은 `counts.total`.
   - `actionRow()`에서 `Number.isFinite(item.total) && item.total > 0`이면 건수 아래에 두 요소를 단다.
     - 미터: 폭 110px, 높이 8px.
       - 미제출: 빗금, 폭 count/total.
       - 채점 대기: `--chart-pending`.
     - 캡션 `span.teacher-action-ratio`: 미제출은 "대상 {total}명 중 {count}명", 채점 대기는 "제출 답안 {total}건 중 {count}건".
   - 일반 과제·동료 피드백·도움 요청 행에는 미터가 없다.

   **d. 과제 진행 막대**
   - 기존 `dashboard-bar-*`의 색을 바꾼다:
     - submitted → `--chart-done`
     - missing → 빗금
     - pending → `--chart-pending`
   - 막대 높이 14px.
   - 각 행의 막대 아래에 축 `span.dashboard-bar-axis`를 넣는다: 왼쪽 "0", 오른쪽 "대상 {total}명", 위 1px `--tg-line`.
   - `addBarLine()`의 `ariaLabel`을 track의 `title`에도 넣는다.
   - 범례 칸도 같은 색과 무늬로 바꾼다.

   **e. 학습 결과**
   - `.dashboard-result-fill`은 `--chart-done`, `.dashboard-result-track`은 1px `--bp-ink` 테두리.
   - 빈 상태 `.dashboard-empty`는 1px 점선 상자.

   **f. 운영 준비 띠**
   - `readinessBody`의 `grid` 앞에 두 가지를 넣는다:
     - `div.readiness-summary`: "확인 완료 a / 6 · 확인 전 b · 주의 c". tone 기준으로 ok, neutral, warn 수를 센다.
     - `div.readiness-segments`: 칸 6개, 각 `title`과 `aria-label`은 `${label} · ${value}`.
   - 칸 색: ok는 `--chart-done`, warn은 `--chart-pending`, neutral은 `--tg-surface-2`. 높이 12px, 사이 4px.
   - `readiness-grid` 배치: 3열, 칸 사이 1px `--bp-ink` 선. 760px 이하 1열.
   - `.readiness-value`: tone 색의 작은 알약. warn은 `--tg-warning-soft` 바탕과 `--tg-warning` 글자, ok는 accent 계열. 로그인 측정 값은 알약이 아니라 mono 글자.
9. **처리 목록.**
   - 필터와 정렬:
     - 필터는 알약. 활성 필터는 `--tg-text` 바탕에 `--tg-surface` 글자.
     - 수가 0인 필터는 `is-zero` class를 더해 흐리게 한다. `makeFilter`에서 `count === 0`일 때.
     - 필터 줄과 정렬 줄은 위아래 1px `--bp-ink` 선이 있는 `--tg-surface-2` 띠.
   - 행 배치(761px 이상): 3열 격자 `150px | 1fr | auto`.
     - 1열: `row-head`(분류 알약, 건수 26px mono, 결정 8c의 미터). 두 줄을 차지한다.
     - 2열: 제목 18px 700, 그 아래 `meta`.
     - 3열: `cta`. 두 줄을 차지한다.
   - 행 배치(600px 이하): 한 열, CTA는 폭 전체.
   - CTA:
     - `.teacher-action-cta`는 보조 버튼 모양의 알약.
     - `.teacher-action-list > .teacher-action-row:first-child .teacher-action-cta`만 칠한 기본 버튼(`--tg-accent`).
   - 분류 알약: 채점 대기는 `--tg-warning-soft` 바탕.
10. **기능 영역.**
    - 배치: 4열 격자, 칸 사이 1px `--bp-ink` 선. 1024px 이하 2열, 600px 이하 1열.
    - 아이콘: 각 `article` 맨 앞에 `span.dashboard-feature-icon.is-<lesson|materials|activity|classes>`(`aria-hidden`).
      - 40px 테두리 상자 안에 22px 선 아이콘.
      - CSS `mask`(`-webkit-mask` 포함)와 `background: currentColor`로 그린다.
      - SVG는 시안의 네 아이콘 경로를 data URI로 옮긴다.
      - JS에서 `innerHTML`은 쓰지 않는다.
    - 지표 글자는 mono `--tg-accent-text`. 사용량 데이터가 없으면 `--tg-text-muted`.
11. **시안에서 가져오지 않는 것.**
    - 맨 위 연두 상태 띠(지표 띠와 중복)
    - 맨 아래 개인정보 띠와 검은 푸터(공통 푸터는 이 카드 범위 밖)
    - 머리의 장식 그림
    - 마우스 툴팁 스크립트
    - 시안 HTML의 class 이름을 그대로 옮기지 말고, 기존 class에 결정의 이름을 더한다.

## 건드리지 말 것
- 바꾸지 않는 데이터와 동작:
  - 집계 계산(`reportCounts`, `aggregateReports`)
  - API 호출, 이벤트 연결, 상태 변수
  - 1780·1783행 문구
- 바꾸지 않는 문구:
  - "프로그램 전체 현황", "접근 가능한 활성 학급 전체 …", "제출 1 / 대상 30 · 미제출 29 · 채점 대기 1" 형식
  - "확정된 평가 기록이 없습니다."
- 시험이 찾는 class: `dashboard-metric`, `dashboard-metric-value`(정확히 6개, 순서 유지), `dashboard-toolkit-action`(정확히 1개), `teacher-action-filter-count`, `teacher-action-row`, `data-action-category`.
- UI-PLT-01 보존 목록, `scripts/firebase_prepare.py`가 찾는 문자열.
- 다른 화면의 CSS, `:root` 토큰 블록, `docs/design/tokens.json`, `docs/design/design-system.md`.
- `cloud/site/`, `graphify-out/`, `.superdesign/`, 배포·푸시.

## 테스트
- `tests/test_essay_browser.js`에 시험 세 개를 더한다. 실행: `node --test tests/test_essay_browser.js`
  - `Teacher Pilot UI: dashboard draws a submission waffle and metric meters`
    - 기존 30명 1제출 시험과 같은 준비를 쓴다.
    - `.dashboard-intro-chart` 안에 칸 30개, 그중 `is-done` 1개.
    - `dashboard-metric-meter` 3개.
    - `metrics`는 여전히 `['1','30','1','1','29','1']`.
  - `Teacher Pilot UI: dashboard waffle switches to percent cells above 150 targets`
    - 대상 200명, 제출 3명이면 칸 100개, `is-done` 2개, 캡션 "한 칸 = 제출 대상의 1%".
  - `Teacher Pilot UI: dashboard hides the submission chart without report data`
    - 진행 중 과제가 없으면 `.dashboard-intro-chart`가 `hidden`이고 칸이 0개.
- 기존 시험:
  - `node --test tests/test_essay_browser.js` 전체
  - `node tests/test_firebase_cloud_ui.js`
  - Python: `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "<파일명>.py"`로 `test_firebase_foundation.py`, `test_build_patch_anchors.py`, `test_design_tokens.py`
  - `node tests/run_browser_35.js`: 브라우저·서버 준비가 안 되면 고치지 말고 보고한다.
- 화면 사진: `node tests/capture_ui_screens.js --card UI-PLT-05 --screens teacher-dashboard`
  - 실패하면 `tests/capture_ui_screens_edge.cjs`로 찍는다.
  - 둘 다 안 되면 보고한다.

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] `docs/ui-screens/UI-PLT-05/`에 `teacher-dashboard-<light|dark>-<1280|390>.png` 4장
- [ ] 390px에서 페이지 가로 스크롤 없음, 어두운 화면에서 그래프 테두리·빗금이 보임
- [ ] 칠해진 기본 버튼은 처리 목록 첫 행 하나
- [ ] 그래프마다 `aria-label`과 `title`, 수치 글자가 함께 있음
- [ ] 다른 교사 화면(학급·과제)의 사진이 이 작업 전과 같음. 1280 밝게 한 장씩 비교해 REPORT에 적는다.
- [ ] `.mece/cells/UI-PLT-05/REPORT.md`, 커밋 1개
