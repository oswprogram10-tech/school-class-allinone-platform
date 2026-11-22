# 작업 카드 CALYEAR — 교사 달력 연간(학년도) 보기 (교사만)

근거: `docs/design/ui-plan-requests-2026-11-22.md` 7번 '고칠 방향'의 연간 보기, '정할 것' 1·2번.
레퍼런스: Refero의 Airbnb(12달 배치), (Not Boring) Habits(점 표시). 느낌만 참고한다. 외부 라이브러리는 쓰지 않는다.
앞 카드 CALMONTH가 main에 들어간 뒤 시작한다. CALMONTH가 만든 '년' 자리 표시를 이 카드가 채운다.

## 지금 상태 (CALMONTH 뒤)
- `학생용_프로그램/teacher-calendar.js`: `monthMatrix`, `assignmentBars`, `layoutLanes`, `schoolYearOf`, `renderMonth`
- `학생용_프로그램/essay.js` `weeklyCalendarView`: 교사일 때 '주 · 월 · 년' 전환, `calView`, `cursor`, 저장 키 `thinkgrow-teacher-calendar-view`. '년'은 자리 표시다.

## 목표 (교사)
- '년'은 학년도(3월~다음 해 2월) 12달을 작은 달력으로 보인다. 제목 '2026학년도'.
- 일정이 있는 날 아래에 범례 색 점이 찍힌다(종류별 최대 3개).
- 오늘은 동그라미, 지난 날은 흐리다.
- 달 이름을 누르면 그 달 월간, 날짜를 누르면 그 날짜를 고른 월간으로 간다.

## 구현 결정

### 1. teacher-calendar.js에 더하기
- `schoolYearMonths(year)`: `[{year, month}]` 12개, 3월(year)~2월(year+1).
- `dayKinds(events)`: `Map<dayKey, string[]>`. 그날 일정 종류를 범례 순서대로 중복 없이 모은다. 과제는 시작일에 `assignment-start`, 마감일에 `assignment-due` 점만 찍는다(막대 없음).
- `renderYear(host, {schoolYear, events, today, onOpenMonth, onOpenDay, el})`
- `module.exports`에도 더한다.

### 2. essay.js
- '년'일 때 `month` 칸 대신 `year` 칸을 그린다. 자리 표시를 없앤다.
- 앞뒤 버튼 글자 '이전 학년도·이번 학년도·다음 학년도'. 기간 글자 '2026학년도 (2026년 3월 – 2027년 2월)'.
- '이번 학년도'는 `schoolYearOf(오늘)`이다(2027년 1월에 누르면 2026학년도).
- 보기 사이 이동
  - 월 → 년: 보고 있던 달이 든 학년도.
  - 주 → 년: 보고 있던 주 월요일이 든 학년도.
  - 년 → 월: 달 이름을 누르면 그 달, 날짜면 그 달 + 그 날 고름. 전환의 '월'을 누르면 `cursor`의 달.
- `summary`: '이번 학년도 저장된 일정 n개 · 과제 시작 …'(같은 형식).

### 3. 모양
- 배치: PC(≥1024px) 4열×3줄, 태블릿(701~1023px) 3열×4줄, 휴대폰(≤700px) 2열×6줄. `grid-template-columns: repeat(N, minmax(0,1fr))`.
- 작은 달 하나
  - 머리: 달 이름 버튼('3월', 1월·2월은 '2027년 1월'처럼 해를 붙임).
  - 월요일 시작 7열 작은 격자(`monthMatrix` 재사용). 다른 달 날짜 칸은 비워 둔다(숫자 없음).
  - 날짜 숫자는 작게(12px, 휴대폰 11px). 아래 점 줄에 색 점 최대 3개(4px). 4종류 이상이면 앞 3개만이다.
  - 오늘은 동그라미, 오늘보다 앞선 날은 `opacity .5`.
- 달 이름 옆 일정 수 요약은 넣지 않는다(계획에서 '그려 보고 정함'이었고, 휴대폰 2열에서 좁아 이번엔 뺀다). 대신 달 머리 버튼 읽기 이름에 '3월, 일정 12개'를 넣는다.
- 색: 점 색은 CALMONTH가 만든 범례 색 연결(`.tcal-dot-<kind>` 또는 `--tcal-<kind>`)을 그대로 쓴다. 새 16진수 색 금지.
- 교사 화면 스타일은 CALMONTH 월간과 같은 카드 바탕·격자선이다. 새 CSS는 `body[data-role="teacher"]` 아래, `essay.css` `/* Z6:` 표시 앞이다.

### 4. 접근성·키보드
- 연간 전체는 `role="grid"` 12개가 아니라, 달마다 `role="grid"`(aria-label '2026년 3월')다.
- 날짜 버튼 읽기 이름: '3월 2일, 일정 2개'. 일정 없는 날도 버튼이다(누르면 그 달 월간).
- 키보드: 달 안에서 화살표로 날짜 이동, 달 끝을 넘으면 다음 달 격자로 포커스가 간다. Page Up·Page Down은 앞뒤 학년도, Enter·Space는 그 날 월간 열기.
- 움직임 줄이기·고대비는 CALMONTH와 같다(고대비: 점에 1px 테두리, 오늘 노란 테두리).

### 5. 공통
- 학생은 지금 그대로다(전환 없음).
- 새 문구는 위 버튼·기간·읽기 이름뿐이다. 파일 줄바꿈은 원래대로.
- 성능: 한 학년도 ≈ 365칸 버튼. 한 번에 `DocumentFragment`로 그린다. 일정 1,000개에서도 그리기가 50ms 안쪽인지 브라우저에서 재서 보고한다.

## 테스트
- `tests/test_teacher_calendar.js`에 더한다.
  - `schoolYearMonths(2026)`: 첫째 2026-03, 마지막 2027-02, 12개.
  - `dayKinds`: 같은 날 같은 종류는 하나, 범례 순서, 과제 시작·마감 날짜 점.
- `tests/test_week_calendar.js`에 더한다.
  - 교사 '년': 작은 달 12개, 제목 'n학년도', '이전 학년도' 버튼.
  - 달 이름 누르면 월간으로 가고 그 달이 열린다.
  - 저장 키 '년'이면 처음부터 연간이다.
- 돌릴 검사: 위 두 시험, `node --test tests/test_z6_coteacher_view.js`, `PYTHONPATH=. python tests/test_design_tokens.py`. 브라우저 시험은 `NODE_PATH=D:/ThinkGrow-Work/thinkgrow-school-apply/node_modules`. 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- CALMONTH와 같은 서버·합성 데이터(학년도에 걸쳐 흩어진 일정, 1·2월 일정 포함).
- 사진(저장소 밖 `…\scratchpad\shots-calyear\`): PC 1280·태블릿 768·휴대폰 390, 밝은·어두운 화면, 연간 → 월간 이동, 학생 '주간 일정' 한 장.
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다. 로그인 값은 보고에 적지 않는다.

## 건드리지 말 것
- 학생 화면, 주간·월간 보기 동작(이동 연결만 더함), 서버 API.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 교사 '년'이 학년도 12달을 기기별 배치로 보이고, 일정 점·오늘·지난 날 표시가 있다.
- 달·날짜를 누르면 월간으로 가고, 학년도 앞뒤 이동이 된다. 키보드로 다룰 수 있다.
