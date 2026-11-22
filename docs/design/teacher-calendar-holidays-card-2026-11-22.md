# 작업 카드 CALHOLI — 교사 달력에 공휴일과 학사 일정(방학·재량휴업일 등) 넣기 (교사만)

근거: `docs/design/ui-plan-requests-2026-11-22.md` 7번 '정할 것' 4번(사용자 답 "넣기")과 1번(교사만).
앞 카드 CALMONTH·CALYEAR가 main에 들어간 뒤 시작한다.

## 지금 상태 (CALYEAR 뒤)
- 교사 달력: 주·월·년 보기, `학생용_프로그램/teacher-calendar.js`(순수 계산 + `renderMonth`·`renderYear`).
- 일정 저장: `cloud/learning_extensions.py`
  - `SCHEDULE_KINDS = {timetable, activity, game, inquiry}`, `SCHEDULE_DATED_KINDS = {activity, game, inquiry}`(370행 부근)
  - `save_class_schedule`(1726행 부근), `_schedule_view`(1624행 부근), `list_class_schedules`(1682행 부근)
  - 시험 `tests/test_schedule_entries.py`
- 편집 칸: essay.js `weeklyCalendarView`의 '시간표·활동 일정 등록'(종류 select, `saveSchedule`).
- 공휴일 정보는 앱 어디에도 없다. Python `holidays` 꾸러미도 설치돼 있지 않다.

## 목표 (교사)
- 국가 공휴일이 주·월·년 보기에 보인다(빨간 날짜 숫자 + 이름).
- 교사가 '학사 일정'(방학, 재량휴업일, 개교기념일, 학기 시작, 학기 끝, 기타)을 날짜만으로 넣을 수 있다. '내 학급 모두에 넣기'가 된다.
- 학생 화면에는 아무것도 바뀌지 않는다. 학생 목록에 학사 일정이 오지 않는다.

## 구현 결정

### 1. 공휴일 파일 `학생용_프로그램/korean-holidays.json`
- 모양
  ```json
  {"source": "…", "checked_on": "2026-11-22",
   "years": {"2026": {"status": "verified", "days": [{"date": "2026-01-01", "name": "1월 1일", "substitute": false}, …]},
             "2027": {…}, "2028": {"status": "provisional", …}}}
  ```
- 2026·2027년: 우주항공청(예전 한국천문연구원) '월력요항'과 하나씩 대조한다(`status: verified`). 설날·추석 연휴, 부처님오신날, 대체공휴일, 선거일 같은 법정 공휴일을 모두 날짜로 푼다.
- 2028년: 월력요항이 아직 없으면 「관공서의 공휴일에 관한 규정」과 음력 변환으로 만들고 `status: provisional`로 적는다. 화면에서는 똑같이 보이되 연간 보기 위에 '2028년 공휴일은 잠정입니다'를 작게 알린다.
- 꾸러미를 새로 설치하지 않는다. 대조는 웹의 공식 자료(월력요항 발표, 법령)로 하고, 쓴 주소와 날짜를 `source`와 보고에 적는다. 임시공휴일은 발표된 것만 넣는다.
- 앱은 실행 중에 외부 공휴일 API를 부르지 않는다. 이 파일만 읽는다.
- 읽기: teacher-calendar.js에 `loadHolidays()`(한 번만 `fetch('korean-holidays.json')`, 실패하면 빈 목록, 오류 문구 없음)와 `holidayMap(data)`(`Map<dayKey, {name, substitute}>`)를 더한다.
- 목록에 없는 해를 보면 공휴일 없이 그린다. 연간 보기 위에 '이 해의 공휴일 정보가 아직 없습니다'를 작게 알린다.
- 배포 묶음에 json이 실리는지 `scripts/firebase_prepare.py`를 확인한다. 안 실리면 그 파일 하나만 실리게 고친다(다른 확장자 규칙은 건드리지 않음). 서비스 워커 캐시 목록이 있으면 교사 쪽만 확인하고, 학생 서비스 워커 시험(`tests/test_student_service_worker.js`)이 그대로 통과해야 한다.

### 2. 서버: 새 종류 `academic`
- `SCHEDULE_KINDS`에 `"academic"`을 더한다. `SCHEDULE_DATED_KINDS`에는 넣지 않는다. 새 `SCHEDULE_ALLDAY_KINDS = frozenset({"academic"})`.
- `ACADEMIC_TYPES = frozenset({"vacation", "closure", "anniversary", "term_start", "term_end", "other"})`(방학, 재량휴업일, 개교기념일, 학기 시작, 학기 끝, 기타).
- `save_class_schedule`에서 `kind == "academic"`이면
  - `academic_type` 필수, 위 목록 안.
  - `starts_on`, `ends_on`(`YYYY-MM-DD`, 끝 날짜 포함) 필수. `ends_on < starts_on`이면 400, 기간이 120일 넘으면 400이다.
  - `starts_at`·`ends_at`·`weekday`·`period`·시각은 저장하지 않는다(None).
  - 같은 학급·같은 `academic_type`·같은 `starts_on`·같은 제목이 있으면 409다(수정 중인 자기 자신은 뺀다).
  - 권한은 지금과 같다(`authorize_teacher_class(..., action="assign")`).
- `_schedule_view`에 `academic_type`, `starts_on`, `ends_on`을 더한다(다른 종류는 None).
- `list_class_schedules`: 학생(`role == "student"`)에게는 `kind == "academic"`을 빼고 돌려준다. `limits.kinds`도 학생에게는 지금 목록 그대로다.
- 삭제(`schedule-delete`)는 지금 처리 그대로 된다.
- 다른 서버 코드(라우트 목록, API 문서)에 종류 목록이 따로 있으면 같이 맞춘다. 찾은 곳을 보고한다.

### 3. 편집 칸 (essay.js, 교사)
- 종류 select에 '학사 일정'(`academic`)을 더한다. 고르면 새 칸 `academicFields`만 보인다.
  - 세부 종류 select(방학·재량휴업일·개교기념일·학기 시작·학기 끝·기타)
  - '시작 날짜'·'끝 날짜'(`type="date"`, 끝 날짜 비우면 시작 날짜와 같음)
  - '내 학급 모두에 넣기' 체크(새로 넣을 때만 보임, 수정 때 숨김)
- 저장
  - 클라이언트도 끝 < 시작, 120일 초과를 먼저 막는다(문구는 서버와 같은 뜻).
  - '내 학급 모두에 넣기'면 `scheduleClassList()`의 학급마다 `schedule-save`를 한 번씩 부른다. 하나라도 실패하면 성공한 학급 수와 실패한 학급 이름을 `notice`로 알리고 목록을 다시 불러온다.
- `openScheduleEditor(entry)`가 학사 일정도 채운다. `buildEvents`의 일정 칩에 학사 일정은 `kind: 'academic-<type>'`로 들어가되, 아래 4번대로 따로 그린다.
- 학생 `buildEvents`는 `entry.kind === 'academic'`을 무시한다(서버가 이미 빼지만 한 번 더).

### 4. 보이는 모습 (교사)
- 범례에 '공휴일', '학사 일정'을 더한다(교사만). 공휴일 색은 `var(--tg-danger)`, 학사 일정 색은 기존 토큰(`var(--tg-accent-soft)` 계열)이다. 새 16진수 색 금지.
- 월간
  - 공휴일: 날짜 숫자를 `var(--tg-danger)`로, 숫자 옆에 이름('추석')을 작게(말줄임).
  - 여러 날 학사 일정: 날짜 칸 맨 위 옅은 띠. `layoutLanes`와 같은 방식으로 주마다 잘라 잇되 과제 줄 수(3줄)에는 세지 않는다(별도 띠 줄). 띠 안에 제목.
  - 하루짜리 학사 일정(개교기념일·학기 시작 등): 칩 하나.
  - 옆 판에 그날 공휴일·학사 일정 줄이 맨 위에 나온다. 학사 일정 줄에는 '일정 수정' 버튼이 있다.
- 연간
  - 공휴일 날짜는 빨간 숫자.
  - 방학(`vacation`) 기간은 날짜 뒤를 옅게 칠한다.
  - 학기 시작·끝 날짜에 작은 깃발 표시(CSS 삼각형).
  - 달 이름 옆 학사 일정 한 줄 요약은 넣지 않는다. 달 머리 읽기 이름에 '여름방학 7월 24일~8월 16일'을 더한다.
- 주간(교사만): 요일 머리(`week-calendar-day-title`) 아래에 공휴일·학사 일정 이름을 작게 단다. 다른 주간 구성은 바꾸지 않는다. 학생 주간은 그대로다.
- 읽기 이름: 날짜 칸에 '공휴일 추석', '여름방학'을 넣는다.
- 새 CSS는 `body[data-role="teacher"]` 아래, `essay.css` `/* Z6:` 표시 앞이다.

### 5. 공통
- 새 문구: 종류·세부 종류 이름, '시작 날짜'·'끝 날짜', '내 학급 모두에 넣기', 공휴일 알림 두 개, 저장 결과 알림, 읽기 이름.
- 파일 줄바꿈은 원래대로.

## 테스트
- `tests/test_schedule_entries.py`에 더한다.
  - 학사 일정 저장 성공(방학 여러 날, 하루짜리), `_schedule_view` 필드.
  - 끝 < 시작 → 400, 121일 → 400, 120일 → 성공, 세부 종류 틀림 → 400, 같은 것 두 번 → 409.
  - 다른 학급 교사 → 권한 오류.
  - 학생 목록에 학사 일정이 없다. 교사 목록에는 있다.
- `tests/test_teacher_calendar.js`에 더한다.
  - `holidayMap`: 날짜 열쇠, 대체공휴일 표시.
  - json 파일: 모든 날짜가 바른 `YYYY-MM-DD`, 해마다 날짜 순서, 겹침 없음, 2026·2027은 `verified`, 월력요항에서 확인한 대표 값 몇 개(설날·추석 연휴와 그 대체공휴일 등. 값은 카드에 미리 적지 않았으니 대조한 자료에서 가져온다).
  - 해를 넘는 학사 일정(12월 22일~2월 20일)이 월간 띠로 달을 넘어 잘리고 연간에서 두 학년 달에 걸쳐 칠해진다(학년도 안이면 한 학년도 안에서).
- `tests/test_week_calendar.js`에 더한다.
  - 교사 편집 칸에서 '학사 일정'을 고르면 날짜 칸이 보이고, '내 학급 모두에 넣기'면 학급 수만큼 `schedule-save`가 불린다.
  - 학생 달력에 학사 일정이 섞여 와도 카드가 생기지 않는다.
- 돌릴 검사: 위 세 시험, `node --test tests/test_student_service_worker.js tests/test_z6_coteacher_view.js`, `PYTHONPATH=. python tests/test_design_tokens.py`, `PYTHONPATH=. python tests/test_firebase_foundation.py`. 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 같은 서버·합성 교사. 저장소 밖 임시 스크립트로 학급 두 개를 만들고 학사 일정(여름방학, 겨울방학 12월~2월, 재량휴업일, 개교기념일, 학기 시작·끝)을 넣는다. 하나는 '내 학급 모두에 넣기'로 넣는다.
- 사진(저장소 밖 `…\scratchpad\shots-calholi\`): 2026년 9월(추석) 월간, 2027년 2월(설날) 월간, 2026학년도 연간, 주간 요일 머리, PC 1280·휴대폰 390, 밝은·어두운 화면, 학생 '주간 일정' 한 장(학사 일정 없음).
- 공휴일 대조표(날짜, 이름, 근거 주소)를 보고에 붙인다.
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다. 로그인 값은 보고에 적지 않는다.

## 건드리지 말 것
- 학생 화면, 기존 일정 종류의 저장 규칙, 과제·알림장 API.
- 꾸러미 설치, 외부 API 호출, `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 교사 주·월·년에 공휴일(2026~2028)이 보이고, 2026·2027년은 월력요항과 대조돼 있다.
- 교사가 학사 일정을 넣고 고치고 지울 수 있고, '내 학급 모두에 넣기'가 학급마다 한 건씩 저장된다.
- 학생 목록·화면에 학사 일정이 나오지 않는다.
