# 작업 카드 CALMONTH — 교사 달력에 '주 · 월 · 년' 전환과 월간 보기 넣기 (교사만)

근거: `docs/design/ui-plan-requests-2026-11-22.md` 7번의 '고칠 방향', '정할 것' 1·3번.
레퍼런스: Refero의 Missive(월 격자, 어두운 화면), Cron(옆 판), Wrike(여러 날 막대). 느낌만 참고한다. 외부 라이브러리는 쓰지 않는다.
이 카드 뒤에 CALYEAR(연간 보기), CALHOLI(공휴일·학사 일정) 카드가 이어진다. 이 카드에서 연간 칸은 자리만 만든다.

## 지금 상태
- `학생용_프로그램/essay.js` `weeklyCalendarView(parent)`(5344행 부근)
  - 위에서부터 `controls`(이전 주·이번 주·다음 주·기간), `legend`, `timetable`, `summary`, `grid`, `editor`, `notes`, '일정 새로 고침'이다.
  - `load()`가 모든 일정을 한 번에 불러 `events`(`{kind, when:Date, title, className, status, keyPrefix, open, actionLabel, …}`)로 만든다.
  - `renderWeek()`가 `weekOffset`으로 주를 골라 그린다.
  - 과제 시작·마감은 같은 `keyPrefix`(`assignment:<id>`)를 가진다.
- 시험 `tests/test_week_calendar.js`는 실제 essay.js를 작은 DOM으로 돌린다.

## 목표 (교사)
- 달력 맨 위에 '주 · 월 · 년' 알약 전환이 있다. 처음 기본값은 '주'이고, 고른 보기는 기억한다.
- '월'은 월요일 시작 7열 격자다.
  - 날짜 칸에 일정 칩(색 점 + 제목)이 있다.
  - 과제 시작~마감은 칸을 가로지르는 막대 하나로 이어진다.
  - 날짜를 누르면 그날 일정이 옆 판(PC) 또는 격자 아래(휴대폰)에 나온다.
- 주간 보기는 지금과 똑같다. 학생 '주간 일정'은 바뀌지 않는다(전환 없음).

## 구현 결정

### 1. 새 파일 `학생용_프로그램/teacher-calendar.js` (순수 계산 + 그리기)
- `window.TeacherCalendar = { monthMatrix, assignmentBars, layoutLanes, schoolYearOf, renderMonth }`로 내보낸다. Node 시험에서도 `module.exports`로 같은 것을 낸다(파일 끝 `if (typeof module !== 'undefined') module.exports = …`).
- 순수 함수 (DOM 없음)
  - `monthMatrix(year, month)`: 그 달이 든 월요일 시작 주들. `[{start:Date, days:[Date×7]}]`, 5~6줄이다.
  - `assignmentBars(events)`: `assignment-start`와 `assignment-due`를 `keyPrefix`로 짝짓는다.
    - 둘 다 있고 날짜가 다르면 막대 `{key, title, start:Date, end:Date, startEvent, dueEvent}`다.
    - 같은 날이면 그날 짧은 막대(`sameDay:true`)다.
    - 짝이 없는 쪽은 막대가 아니다(그냥 칩으로 남는다).
    - 반환 `{bars, chipEvents}`. `chipEvents`는 막대에 들어가지 않은 나머지 일정이다.
  - `layoutLanes(bars, weeks)`: 주마다 막대를 잘라 `{bar, week, colStart, colEnd, lane, capStart, capEnd}` 조각을 만든다.
    - `capStart`·`capEnd`는 진짜 시작·마감 쪽 끝인지다(잘린 쪽은 false).
    - 기간이 긴 막대부터 위쪽 줄에 놓는다. 같은 막대는 모든 주에서 같은 `lane`을 쓴다(달 전체에서 한 번 정함).
    - 달 밖에서 시작·끝나는 막대는 보이는 격자의 첫 칸·끝 칸에서 자른다.
  - `schoolYearOf(date)`: 3월~다음 해 2월 학년도. 1·2월이면 앞 해다. CALYEAR에서 쓰지만 여기서 만들고 시험한다.
- `renderMonth(host, {year, month, events, today, selectedKey, onSelectDay, onOpenBar, el})`: 격자 DOM을 만든다. `el`은 essay.js의 `el`을 넘겨받아 쓴다.
- 교사 `교사용_프로그램/essay.html`에만 `<script src="…/teacher-calendar.js">`를 essay.js 앞에 넣는다(NAVLENS 스크립트 태그 방식 그대로). 학생 html은 건드리지 않는다.
- `scripts/firebase_prepare.py`는 `.js`를 확장자로 싣는다. 실리는지 확인만 한다.

### 2. essay.js 바꾸기 (교사일 때만)
- `role === 'teacher' && window.TeacherCalendar`일 때만 전환을 만든다. 아니면 지금 코드 그대로 지나간다.
- 상태: `calView`('week'|'month'|'year'), `cursor`(지금 보는 날짜, 처음 오늘).
  - 저장 키 `localStorage['thinkgrow-teacher-calendar-view']`. 읽기·쓰기는 try/catch로 감싸고, 실패하면 '주'다.
  - '년'은 이 카드에서 버튼은 보이되 누르면 `'year'`를 저장하고 "연간 보기는 준비 중입니다" 같은 자리 표시를 그린다. CALYEAR가 채운다.
- 전환: `controls` 앞에 `<div class="tcal-switch" role="radiogroup" aria-label="달력 보기">`, 버튼 셋 `role="radio"` `aria-checked`, 글자 '주'·'월'·'년'이다. 왼쪽·오른쪽 화살표로 옮긴다.
- 앞뒤 버튼 글자는 보기에 따라 바꾼다: '이전 주·이번 주·다음 주' / '이전 달·이번 달·다음 달'. 기간 글자는 월간이면 '2026년 11월'이다.
- `weekOffset`은 그대로 쓰되, 보기를 바꿀 때 `cursor`로 맞춘다.
  - 주 → 월: 보고 있던 주의 월요일(목요일 기준이 아니라 월요일 기준)이 든 달.
  - 월 → 주: 고른 날(없으면 그 달 1일, 이번 달이면 오늘)이 든 주.
  - 옆 판의 '이 주 보기' 버튼도 같은 방식으로 주간으로 간다.
- `renderWeek()`를 `renderView()` 아래로 둔다. 주간이면 지금 `renderWeek()` 그대로 부르고, 월간이면 `timetable`·`grid`를 숨기고 `month` 칸에 `TeacherCalendar.renderMonth`를 부른다.
  - `summary`는 월간이면 '이번 달 저장된 일정 n개 · …'로 같은 형식이다.
- 주간 보기 DOM·글자·시험은 지금과 같아야 한다(`tests/test_week_calendar.js` 그대로 통과).

### 3. 월간 격자 모양
- `<div class="tcal-month" role="grid" aria-label="2026년 11월">`. 요일 머리 줄(`role="row"`, `columnheader` 월~일), 주 줄마다 `role="row"`, 날짜 칸 `role="gridcell"`(안에 `<button>`)이다.
- 날짜 칸
  - 왼쪽 위 날짜 숫자. 오늘은 동그라미(`var(--tg-accent)` 바탕). 다른 달 날짜는 흐리게(`opacity .45`).
  - 막대 줄(위쪽) + 칩(아래쪽). 막대와 칩을 합쳐 3줄까지 보이고, 나머지는 '+n개 더' 글자다.
  - 칩: 범례 색 점(6px) + 제목 한 줄 말줄임. 시각이 있으면 '09:00' 작게.
- 막대: 주 줄 안에 `grid-column: colStart / colEnd+1`, `grid-row: lane`으로 겹쳐 그린다.
  - 바탕은 `linear-gradient(90deg, <과제 시작 색>, <과제 마감 색>)`에 옅게(`opacity`나 `color-mix`로 35%). 양 끝 4px는 진한 색이다.
  - `capStart`면 왼쪽 모서리 둥글게(8px), 아니면 각지게. `capEnd`도 같다.
  - 막대 안에 과제 이름, `capEnd` 조각 끝에 마감 시각을 작게.
  - 같은 날 막대(`sameDay`)는 그 칸 안의 짧은 막대다.
  - `<button>`이고 읽기 이름은 '과제 ○○, 11월 3일 시작, 11월 14일 마감'이다.
- 날짜 칸 읽기 이름: '11월 22일, 일정 3개, 걸친 과제 2개'.
- 색: 범례 색은 지금 `.week-calendar-key-*::before`의 값을 쓴다. 새 16진수 색을 만들지 않도록, 그 규칙 줄에 새 선택자(`.tcal-dot-<kind>` 등)를 덧붙이거나 `--tcal-<kind>` 사용자 속성을 그 줄에서 정해 같이 쓴다.
- 교사 어두운 화면: 대시보드 카드처럼 어두운 반투명 바탕(`var(--tg-surface)` 계열), 격자선 `rgba(255,255,255,.08)`. 밝은 화면은 기존 밝은 카드 값이다. 새 CSS는 모두 `body[data-role="teacher"]` 아래이고, `essay.css`의 `/* Z6:` 표시보다 앞에 둔다.

### 4. 고른 날 옆 판
- PC(≥1024px): 격자 오른쪽 `minmax(260px, 320px)` 칸. 그 아래 폭에서는 격자 아래다.
- 머리: '11월 22일 (일)'. 그날 일정을 지금 `eventCard(event)`로 그린다(과제 열기 등 버튼 그대로).
- 그날 걸친 과제 막대도 '과제 ○○ · 11월 3일 시작 · 11월 14일 마감' 줄과 '과제 열기' 버튼으로 보인다.
- 막대를 누르면 그 과제의 시작일을 고르고 옆 판에 그 과제를 맨 위에 보인다.
- '이 주 보기' 버튼이 있다.
- 처음 월간을 열면 이번 달이면 오늘, 아니면 1일이 골라져 있다.

### 5. 키보드·움직임
- 격자: 로빙 tabindex. 화살표로 날짜 이동(달 경계를 넘으면 다음·이전 달로 넘어가고 그 날짜에 포커스), Enter·Space로 고르기, Home·End는 주의 처음·끝, Page Up·Page Down은 앞뒤 달이다.
- 보기를 바꿀 때 `opacity` 0.2초 전환. 움직임 줄이기면 바로다.
- 고대비(`body.theme-high-contrast`): 막대는 바탕 없이 2px 테두리, 오늘은 노란 테두리(지금 주간 `is-today` 고대비 방식 따라함).

### 6. 휴대폰 (≤700px)
- 격자 칸이 좁다. 칩은 색 점만(제목 숨김), 막대는 4px 얇은 띠이고 이름은 시작 칸에만 말줄임으로 쓴다. 띠가 3줄을 넘으면 '+n'.
- 옆 판은 격자 아래에 붙는다. 날짜를 고르면 옆 판으로 부드럽게 스크롤하지 않는다(그대로 둠).
- 가로 스크롤이 생기면 안 된다.

### 7. 공통
- 학생(`role !== 'teacher'`)은 화면·DOM·호출이 지금과 같다. 학생 html에 새 스크립트가 없으므로 `window.TeacherCalendar`도 없다.
- 새 문구는 '주'·'월'·'년', '달력 보기', '이전 달·이번 달·다음 달', '이 주 보기', '+n개 더', 연간 자리 표시, 읽기 이름뿐이다.
- 파일 줄바꿈은 원래대로 둔다(통째로 바꾸지 않음).

## 테스트
- 새 `tests/test_teacher_calendar.js`(node:test)
  - `monthMatrix(2026, 10)`(11월): 첫 줄 월요일이 10월 26일, 줄 수, 모든 줄이 7일.
  - `assignmentBars`: 짝 있음 → 막대, 같은 날 → `sameDay`, 시작만·마감만 → 칩.
  - `layoutLanes`: 주를 넘는 막대가 두 조각이고 `capStart/capEnd`가 맞음, 달을 넘는 막대가 격자 끝에서 잘림, 겹치는 막대 5개가 서로 다른 줄, 같은 막대가 주마다 같은 `lane`, 긴 막대가 위.
  - `schoolYearOf`: 2027-01-15 → 2026, 2026-03-01 → 2026, 2026-02-28 → 2025.
- `tests/test_week_calendar.js`에 더한다.
  - 교사 + `TeacherCalendar` 있음: 전환 세 버튼, '월'을 누르면 격자 `role="grid"`가 생기고 주간 `grid`가 숨음, 앞뒤 버튼 글자가 '이전 달·…'.
  - 저장 키에서 '월'을 읽어 처음부터 월간으로 연다. 저장소 예외면 주간이다.
  - 학생: 전환이 없다(지금 시험이 그대로 통과).
- 돌릴 검사: 위 두 시험, `node --test tests/test_z6_coteacher_view.js tests/test_teacher_nav_morph.js`, `PYTHONPATH=. python tests/test_design_tokens.py`, `PYTHONPATH=. python tests/test_firebase_foundation.py`. 브라우저 시험은 `NODE_PATH=D:/ThinkGrow-Work/thinkgrow-school-apply/node_modules`. 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 로컬 서버는 메인 체크아웃 `D:/ThinkGrow-Work/thinkgrow-school-apply`에서 백그라운드로 `TG_ROOT='<이 작업 폴더>' python -u tmp/ui-shots/_scripts/run_local_root.py < /dev/null`(표준입력 꼭 닫기). 합성 교사는 `python tmp/ui-shots/_scripts/seed_teacher.py`.
- 저장소 밖 임시 스크립트로 합성 과제·일정을 만든다: 주를 넘는 과제, 달을 넘는 과제, 같은 날 과제, 시작만·마감만 과제, 4개 넘게 겹치는 과제, 하루 일정 5개 넘는 날, 빈 달.
- 사진(저장소 밖 `…\scratchpad\shots-calmonth\`): PC 1280·태블릿 768·휴대폰 390에서 주·월, 밝은·어두운 화면, 고른 날 옆 판, 학생 '주간 일정' 한 장(전환 없음).
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다. 로그인 값은 보고에 적지 않는다.

## 건드리지 말 것
- 학생 '주간 일정', 주간 보기 모양·동작, 일정 편집 칸 로직, 서버 API.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 교사 달력에 '주 · 월 · 년' 전환이 있고 보기가 기억된다. 월간 격자에 칩과 과제 막대(주마다 잘림, 같은 줄 유지, 3줄 넘으면 '+n개 더')가 있다.
- 날짜·막대를 누르면 옆 판이 열리고 '이 주 보기'로 주간에 간다. 키보드로 격자를 다룰 수 있다.
- 주간 보기와 학생 화면은 그대로다.
