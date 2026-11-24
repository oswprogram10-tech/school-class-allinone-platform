# 카드 MENU-M12 — 달력의 학기 날짜와 학생 명단의 학기 정보 잇기

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M12. 작업 브랜치 `task/MENU-M2-M12-sonnet`에서 이어서 한다.
교사 화면에 안내와 바로가기만 더한다. 값은 저절로 바꾸지 않는다. 서버는 건드리지 않는다. 온라인판만 해당한다(교실 PC판에는 학급의 학기 정보가 없다).

## 목표
- 시간표·달력에서 학사 일정(학기 시작·끝)을 넣는 곳에, 학급의 학년도·학기는 학생 명단에서 정한다는 안내와 바로가기를 둔다.
- 학생 명단 화면의 '학교급·학년·학기' 카드에, 학기 시작·끝 날짜는 시간표·달력에서 넣는다는 안내와 바로가기를 둔다.

## 지금 상태 (조사한 사실)
- 달력에는 따로 된 학기 설정이 없다. 일정 편집기(`weeklyCalendarView` 안의 `section.schedule-editor`, `학생용_프로그램/essay.js`)에서 종류 '학사 일정'을 고르면 `academicFields`(클래스 `schedule-fields`)가 보이고, 세부 종류(`schedule_academic_type`)에 '학기 시작'(`term_start`)·'학기 끝'(`term_end`)이 있다. 학급마다 저장한다. 날짜만 있고 학기 번호는 없다. 년 보기에 표시만 되고 다른 계산에는 쓰이지 않는다.
- 학생 명단 화면 맨 위의 '학교급·학년·학기' 카드는 `cloud/site/cloud-class-academic-ui.js`가 붙인다(학급 주인에게만). 칸은 `academicSchoolLevel`, `academicYear`, `academicGrade`, `academicTerm`(1학기/2학기), 버튼 '학년 정보 저장'. 학급 문서에 저장한다. 날짜는 없다. 초6 진학 연결에 쓰인다.
- 둘은 서로를 읽지 않는다. 그래서 달력에 2학기 시작을 넣어도 학급의 학기는 1학기로 남을 수 있다.
- 시험이 보는 것:
  - `tests/test_week_calendar.js`: 편집기 안의 첫 `h3`가 '시간표·활동 일정 등록', 입력 칸의 부모가 모두 `label`, `schedule-fields`·`schedule-all-classes` 클래스 이름이 정확히 그 값.
  - `tests/test_class_academic_ui.js`: 가짜 `card`·`field`·`button`으로 돌린다. 마지막으로 만든 카드에서 '학년 정보 저장' 버튼을 찾는다(카드를 하나 더 만들면 깨진다).
  - `tests/test_teacher_copy_x4.py`: 한글 글자열 하나가 120자를 넘으면 실패한다.

## 범위
- 고칠 파일:
  - `학생용_프로그램/essay.js`: 일정 편집기의 학사 일정 칸
  - `cloud/site/cloud-class-academic-ui.js`: 학년 정보 카드
  - 시험: 아래 '테스트'
- 건드리지 말 것: 서버, 저장 동작과 보내는 값, 칸 이름·버튼 글자, 달력의 표시, 교실 PC판에서의 달력 동작

## 구현 결정

### 1. 달력의 학사 일정 칸 (`essay.js`)
- `academicFields` 안, 지금 칸들 다음에 안내 줄을 하나 더한다. `isCloudMode()`일 때만 그린다.
  - 글(`p.utility-help`): `학급의 학년도·학기(1학기/2학기)는 우리 반 → 학생 명단·로그인에서 따로 정합니다.`
  - 둘째 글(같은 줄에 이어서, 따로 된 글자열로): `여기에 학기 날짜를 넣어도 저절로 바뀌지 않습니다.`
  - 버튼 `학생 명단·로그인 열기`: `render('classes')`.
- 새 요소에 `schedule-fields`나 `schedule-all-classes` 클래스를 주지 않는다. 입력 칸을 더하지 않는다. `h3`를 더하지 않는다.
- 이 줄은 학사 일정 칸이 보일 때만 같이 보인다(`academicFields` 안에 두면 그렇게 된다).

### 2. 학년 정보 카드 (`cloud-class-academic-ui.js`)
- 같은 카드 안, '학년 정보 저장' 버튼 다음에 더한다. 카드를 새로 만들지 않는다.
  - 글: `학기 시작·끝 날짜는 수업 → 시간표·달력의 '학사 일정'에서 넣습니다.`
  - 둘째 글: `여기서 학기를 바꿔도 달력의 날짜는 저절로 바뀌지 않습니다.`
  - 버튼 `시간표·달력 열기`: `render('calendar')`.
- 이 파일이 쓰는 도우미(`el`, `button`)만 쓴다.

## 테스트
- `tests/test_week_calendar.js`에 더한다:
  1. 온라인일 때 학사 일정을 고르면 안내 글과 '학생 명단·로그인 열기' 버튼이 보이고, 다른 종류를 고르면 숨는다.
  2. 버튼을 누르면 `classes` 화면으로 간다.
  3. 교실 PC판(`isCloudMode()` 거짓)에서는 안내와 버튼이 없다.
  4. 지금 있는 단언(첫 `h3`, 입력 칸의 부모, 클래스 이름, 저장 요청)은 그대로 통과한다.
- `tests/test_class_academic_ui.js`에 더한다:
  1. 카드에 안내 글과 '시간표·달력 열기' 버튼이 있고, 누르면 `calendar` 화면으로 간다.
  2. '학년 정보 저장'은 지금처럼 찾아지고 지금과 같은 값을 보낸다.
  3. 학급 주인이 아니면 카드 자체가 없다(지금과 같다).
- 실행:
  - `node --test tests/test_week_calendar.js tests/test_teacher_calendar.js tests/test_class_academic_ui.js tests/test_essay_browser.js tests/test_z2_class_manage.js`
  - `python -B -m unittest discover -s tests -p "test_teacher_copy_x4.py"`
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다.

## 완료 조건
- 온라인판 달력에서 학사 일정을 넣을 때 학생 명단으로 가는 안내와 버튼이 보인다.
- 학생 명단 화면의 학년 정보 카드에 달력으로 가는 안내와 버튼이 보인다.
- 어느 쪽 값도 저절로 바뀌지 않는다. 서버는 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
