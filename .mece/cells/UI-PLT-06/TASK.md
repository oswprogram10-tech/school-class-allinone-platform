# UI-PLT-06 교사 작업 화면 정리: 설계도 스타일, 목록 먼저, 버튼 위계

## 목표
교사가 가장 오래 머무는 다섯 화면을 대시보드(UI-PLT-05)와 같은 설계도 스타일로 맞추고, 쓰기 쉽게 정리한다.
- 대상: 학급·학생 관리, 과제·제출·채점, 제출 현황, 답안 채점, 문제은행.
- 정리 방향:
  - 자주 보는 목록을 먼저 보인다.
  - 만들기 양식은 접는다.
  - 버튼은 주 동작 하나와 보조 동작으로 나눈다.
  - 화면에 보이는 개발용 표기를 지운다.

먼저 읽을 것:
- `docs/design/design-system.md`
- `docs/design/ui-audit-2026-11-06.md` (이 카드는 점검 1–4·6·7·9·13번을 다룬다)
- `.mece/cells/UI-PLT-05/TASK.md` (설계도 스타일 규칙)
- 지금 화면 사진: `docs/ui-screens/UI-PLT-02/teacher-{classes,assignments,grading,problems}-light-1280.png`
- 완성된 대시보드 사진: `docs/ui-screens/UI-PLT-05/teacher-dashboard-light-1280.png`

**`codex/app-converter-release-20261104`에서 갈라진다.**

## 대상과 위치 (`학생용_프로그램/` 기준)

| 부분 | 그리는 곳 |
|---|---|
| 화면 전환 | `render()` essay.js 936행, 화면 함수 고르기 963행 |
| 공통 요소 | `field()` 688행, `card()` 695행, `button()` 18행 |
| 학급·학생 관리 | `classView()` 1912행. 학생 목록 2050~2080행 |
| 문제은행 | `problemView()` 2081행. 목록·필터 2083~2088행 |
| 과제·제출·채점 | `assignmentView()` 2765행 |
| 제출 현황 | `openReport()` 2786행 |
| 답안 채점 | `gradeView()` 2836행. 버튼 2937~2941행 |
| 개발용 표기 | `essay-stage2.js`, `essay-stage3.js`, `essay-stage4.js`, `essay-curriculum.js`의 제목 문자열 |
| CSS | `essay.css` 끝의 `/* UI-PLT-05 dashboard blueprint */` 블록 뒤 |

## 구현 결정

1. **범위 표시 class.**
   - `render()`에서 화면 함수를 부르기 직전에 `document.body?.classList?.toggle('teacher-work-view', role==='teacher' && ['classes','problems','assignments'].includes(view))`를 넣는다.
   - 제출 현황(`openReport`)과 채점(`gradeView`)은 과제 화면 안에서 열리므로 같은 class가 유지된다.
   - 새 CSS는 모두 `body.teacher-work-view #workspace …` 아래에 둔다.
     - `#workspace`를 꼭 붙인다. 기존 `#workspace …` ID 규칙이 `body.… ` 규칙보다 우선하기 때문이다(UI-PLT-05에서 확인).
   - `essay.css` 끝에 `/* UI-PLT-06 teacher work views */` 블록 하나로 추가한다.

2. **설계도 변수와 패널.**
   - UI-PLT-05 블록의 변수 정의(`--bp-ink`, `--bp-shadow`, `--tg-mono`, `--chart-*`)와 어두운 화면 재정의의 선택자에 `body.teacher-work-view`를 더한다. 값을 새로 복사하지 않는다.
   - 패널: `#workspace .workspace-content > section.card`에 대시보드와 같은 모양을 준다.
     - 테두리 1px `--bp-ink`, 모서리 `--tg-radius-sm`, 그림자 `--bp-shadow`(600px 이하 `3px 3px 0 var(--bp-ink)`).
   - 패널 안의 `section.card`(예: 과제 항목, `roster-row`)는 테두리·그림자 없이 위 1px `--tg-line` 구분선만 둔다. 카드 안에 카드를 겹치지 않는다.
   - 바탕 점무늬는 넣지 않는다(입력 화면이라 산만해진다).
   - 패널 `h2`: 24px 800. 600px 이하 20px.

3. **공통 접는 영역 함수.** essay.js `card()` 아래에 `foldCard(parent, title, open=false)`를 더한다.
   - `section.card.fold-card` 안에 `details`를 만든다. `summary` 안에 `h2`(title)를 넣는다. `open` 값에 따라 처음에 펼친다.
   - 돌려주는 값은 `details` 요소다. 호출부는 지금처럼 그 안에 `field`, `button`을 붙인다.
   - `summary`는 행 전체가 눌리는 영역이다. 오른쪽에 "펼치기/접기" 표시(CSS 화살표, 글자 없음).

4. **학급·학생 관리 (`classView`).**
   - 그리는 순서:
     1. 학생 등록
     2. 학생 목록
     3. CSV 가져오기(온라인 모드일 때)
     4. 학급 만들기
   - 학급이 선택되지 않았으면(`!classId`) 지금처럼 학급 만들기만 보인다. 이때는 펼쳐 둔다.
   - 학급 만들기: `foldCard(parent,'새 학급 만들기', !classId || classes.length===0)`.
   - 학생 등록: 접지 않는다. 번호·이름 입력과 등록 버튼을 한 줄에 둔다.
     - class `inline-form`. 761px 이상 격자 `120px 1fr auto`, 그 이하 한 열.
     - 번호 칸은 `type=number`가 아니라 지금처럼 text를 유지한다.
   - CSV 가져오기: `foldCard(parent,'학생 명부 CSV 가져오기')`. 안의 내용과 순서는 그대로다.
   - 학생 목록: `card(parent,'학생 목록')`. 제목 옆에 `span.roster-count` "{n}명".
     - 각 `roster-row`는 읽기 행이다.
       - 761px 이상 격자 `64px 1fr 1fr auto`: 번호(mono) | 이름 | 학생 ID(mono, `--tg-text-muted`, 줄바꿈 없이 말줄임) | 관리.
       - 600px 이하: 번호·이름 한 줄, 학생 ID 아래 줄, 관리 오른쪽.
     - 관리는 `details.roster-manage`이다. `summary` "관리"는 보조 알약 모양이다.
       - 펼치면 행 아래에 수정 영역이 열린다.
       - 수정 영역: 번호·이름 입력(지금의 `field(row,'번호','number',…)`, `field(row,'이름','name',…)`를 이 안으로 옮김), "수정 저장", 접속 코드 버튼들(지금 조건 그대로), "학생 로그인 정지".
       - "학생 로그인 정지"는 맨 끝에 두고 `danger-action` class를 더한다.
     - 공동 학급(`owner===false`) 목록도 같은 읽기 행 모양으로 바꾼다. 관리 버튼은 없다.
   - 학생이 0명이면 `empty(box,'아직 등록한 학생이 없습니다. 위에서 번호와 이름을 입력해 등록해 주세요.')`.
   - 공동 학급은 지금처럼 학생 등록 없이 목록만 보이고 끝난다(`return` 유지). 학급 만들기는 그 앞에 그린다.

5. **과제·제출·채점 (`assignmentView`).**
   - 그리는 순서: 과제·제출 현황 목록 → 문제 배포.
   - 문제 배포: `foldCard(parent,'새 과제 배포', !assignments.some(a=>a.class_id===classId))`.
     - 과제가 하나도 없으면 펼친다.
     - 안의 입력과 버튼은 그대로다. 배포 권한 없을 때 비활성화하는 코드도 그대로 동작해야 한다.
   - 과제 목록: 각 과제 행 배치.
     - 761px 이상: 격자 `1fr auto`. 왼쪽에 제목(18px 700)과 상태 줄, 오른쪽에 버튼.
     - 600px 이하: 한 열.
   - 상태 줄: 상태 알약(`assignmentStatus(a.state)`) + "마감 {날짜}".
     - `due_at`이 없으면 "마감 없음"이라고 쓴다. `stamp()`가 "—"를 돌려줄 때도 마찬가지다.
     - 묶음 과제는 앞에 "{묶음 제목} · {n}번"을 붙인다.
   - 버튼:
     - "제출 현황·채점"만 칠한 기본 버튼이다.
     - "배포 시작/다시 진행", "마감", "종료"는 `details.assignment-more`(summary "상태 변경") 안으로 옮긴다.
     - "종료"에는 `danger-action` class를 더한다.

6. **제출 현황 (`openReport`).**
   - 필터 4개(이름·번호, 제출 상태, 채점 상태, 정렬)를 761px 이상에서 한 줄 4열로 둔다. 600px 이하 2열.
   - 요약 문장(`summary`) 앞에 UI-PLT-05의 제출 칸 그림과 같은 막대를 단다.
     - `div.report-progress`: 제출 / 미제출(빗금) / 채점 대기(`--chart-pending`). 각 칸에 `title`과 `aria-label`을 단다.
     - 숫자는 요약 문장에 이미 있으므로 새 문장은 만들지 않는다.
   - 학생 행:
     - 761px 이상 격자 `1fr auto`. 왼쪽 "번호 이름"(h3)과 상태 줄, 오른쪽 "답안·채점"(칠한 기본 버튼).
     - 기한 연장·재제출 허용·재제출 허용 회수와 그 입력칸은 `details.report-row-more`(summary "기한·재제출") 안으로 옮긴다.
   - "현황 새로고침"은 카드 맨 아래에서 필터 줄 오른쪽 끝으로 옮긴다. 보조 버튼이다.
   - 8초 자동 갱신, 포커스가 화면 안에 있으면 갱신을 건너뛰는 동작은 그대로다.

7. **답안 채점 (`gradeView`).**
   - 버튼 위계:
     - 칠한 기본 버튼은 "저장 후 다음 학생" 하나다.
     - 마지막 학생이라 그 버튼이 없을 때만 "채점 완료 저장"이 기본 버튼이 된다.
     - "채점 완료 저장"은 그 외에는 보조 버튼이다.
     - "채점 임시 저장", "결과 공개", "목록으로", "이전 학생"은 보조 버튼이다.
   - 버튼 배치: 두 줄로 나눈다.
     - 첫 줄 `div.grading-primary-actions`: 이전 학생 | 채점 완료 저장 | 저장 후 다음 학생(오른쪽 끝).
     - 둘째 줄 `div.grading-secondary-actions`: 채점 임시 저장 | 결과 공개 | 목록으로.
   - 자주 쓰는 피드백, 문구 저장, 최초·수정 답안 비교, 맞춤 지도 도구, 맞춤 피드백 영역은 `foldCard`로 접는다. 이 영역들은 채점 칸(`grading-rubric-pane`) 아래에 있다.
     - 제목: "자주 쓰는 피드백", "고쳐 쓰기·대리 입력", "맞춤 피드백·지원"
   - 채점 칸 배치(`grading-split-layout`):
     - 761px 이상: 답안 1.2fr / 채점 1fr 두 칸, 사이에 1px `--bp-ink` 세로선.
     - 채점 칸은 `position: sticky; top: var(--tg-space-4)`로 답안을 내려도 따라온다.

8. **문제은행 (`problemView`).**
   - 검색과 분류 필터 4개를 761px 이상에서 한 줄(검색 2fr, 나머지 1fr씩)로 둔다. 600px 이하 2열.
   - 결과는 지금의 "제목 · 교과 · 학년 · 단원" 버튼 대신 읽기 행으로 바꾼다.
     - 행 구성: 제목(16px 700) + 아래 "교과 · 학년 · 단원"(muted) + 오른쪽 "수정"(보조), "보관"(보조, `danger-action`).
     - "수정"은 지금 제목 버튼과 같은 `editor(p)`를 부른다.
   - 문제 출제 카드(`editorBox`)는 지금처럼 항상 보인다(시험이 바로 "문제 저장" 버튼을 찾는다).

9. **개발용 표기 지우기.**
   - 화면 제목에서 괄호로 붙은 작업 번호 `(W09)`~`(W36)`, `(W15 · W17)`, `(W15 확장)`을 모두 지운다.
     - 대상은 `essay-stage2.js`, `essay-stage3.js`, `essay-stage4.js`, `essay-curriculum.js`의 문자열이다.
     - 코드 주석은 그대로 둔다.
   - `'✏️ 3.0 맞춤 지도 도구 (대리 입력 · 고쳐 쓰기)'`는 `'맞춤 지도 도구 (대리 입력 · 고쳐 쓰기)'`로 바꾼다.
   - 제목 앞 그림 문자(이모지)는 이 카드에서 바꾸지 않는다.

10. **위험한 동작 버튼.**
    - `danger-action` class가 이미 있으면 그 규칙을 쓴다. 없으면 이 블록에 추가한다: 보조 버튼 모양에 글자색 `--tg-danger`, 테두리 `--tg-danger` 40%.
    - 확인 창(`confirm`) 동작은 그대로다.

11. **수업 도구 버튼.**
    - `.toolkit-launcher`는 지금처럼 오른쪽 아래에 고정한다.
    - 작업 화면에서 마지막 내용이 가리지 않도록 `body.teacher-work-view #workspace`에 `padding-bottom: 88px`을 준다.

## 건드리지 말 것
- API 호출, 데이터 처리, 이벤트 동작, 상태 변수, 확인 창 문구.
- 시험이 찾는 버튼 문구는 글자 그대로 둔다:
  - "접속 코드 재발급", "배포 확정", "제출 현황·채점", "답안·채점", "재제출 허용", "채점 완료 저장", "결과 공개", "목록으로", "문제 저장".
- 시험이 찾는 class: `roster-row`(학생 한 명에 하나, 같은 수), `grading-split-layout`, `grading-rubric-pane`, `grading-answer-pane`.
- 입력의 `name` 속성(`number`, `name`, `due`, `regrade`, `search` 등).
- `tests/test_roster_csv_import.py`가 찾는 소스 문자열 `const box=card(parent,'학생 목록')`. 이 줄은 글자 그대로 둔다.
- 대시보드(UI-PLT-05) 화면과 그 CSS 동작, 학생 화면, 공개 페이지, 공통 머리글·메뉴·푸터.
- `:root` 토큰 블록, `docs/design/tokens.json`, `docs/design/design-system.md`.
- 설정 마법사(`essay-setup.js`), 자료·운영 설정 화면. 다음 카드에서 다룬다.
- `cloud/site/`, 게임 관련 파일, `graphify-out/`, `.superdesign/`, 배포·푸시.

## 테스트
- `tests/test_essay_browser.js`에 시험 네 개를 더한다. 실행: `node --test tests/test_essay_browser.js`
  - `Teacher work UI: classView lists students before the forms and folds class creation`
    - 학생 2명, 학급 선택 상태.
    - 첫 패널 제목이 "학생 등록", 둘째가 "학생 목록"이다.
    - "새 학급 만들기" `details`가 닫혀 있다.
    - `roster-row` 2개, 각 행에 `details.roster-manage`가 있고 그 안에 "접속 코드 재발급" 버튼이 있다.
  - `Teacher work UI: assignmentView shows the list first and folds deployment when assignments exist`
    - 과제 1개가 있으면 첫 패널이 "과제·제출 현황"이고 "새 과제 배포" `details`가 닫혀 있다.
    - 마감이 없는 과제의 상태 줄에 "마감 없음"이 있다.
    - "마감", "종료" 버튼이 `details.assignment-more` 안에 있다.
  - `Teacher work UI: assignmentView opens deployment when the class has no assignments`
    - 과제 0개면 "새 과제 배포" `details`가 열려 있다.
  - `Teacher work UI: gradeView has one filled primary action`
    - 다음 학생이 있는 상태에서 `button-primary` class 버튼이 정확히 1개이고, 글자가 "저장 후 다음 학생"이다.
- 기존 시험:
  - `node --test tests/test_essay_browser.js` 전체
  - `node tests/test_firebase_cloud_ui.js`
  - Python: `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "<파일명>.py"`로 `test_roster_csv_import.py`, `test_firebase_foundation.py`, `test_build_patch_anchors.py`, `test_design_tokens.py`
  - `node tests/run_browser_35.js`: Playwright가 없어 실행이 안 되면 고치지 말고 보고한다.
- 화면 사진: `node tests/capture_ui_screens_edge.cjs --card UI-PLT-06 --screens teacher-classes,teacher-problems,teacher-assignments,teacher-grading,teacher-dashboard`
  - `teacher-grading` 캡처가 실패하면 원인을 적고 나머지만 찍는다.

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] `docs/ui-screens/UI-PLT-06/`에 화면별 `<light|dark>-<1280|390>` 사진
- [ ] 390px에서 페이지 가로 스크롤 없음
- [ ] 각 화면에서 칠한 기본 버튼이 위 결정대로 하나뿐임(학급 화면은 "학생 등록·접속 정보 발급", 펼친 "학급 저장" 제외)
- [ ] 화면 문자열에 `(W` + 숫자 표기가 남아 있지 않음: `rg "'[^']*\(W[0-9]" 학생용_프로그램` 결과 0줄
- [ ] 대시보드 사진(1280 밝게)이 UI-PLT-05와 같음
- [ ] `.mece/cells/UI-PLT-06/REPORT.md`, 커밋 1개
