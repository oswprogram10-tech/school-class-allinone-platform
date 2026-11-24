# 카드 MENU-M5 — '수업 설계' 한 화면(내 수업 / 템플릿에서 시작 / 학급 공개 현황), 공개할 때 날짜

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M5('3. 통합'의 첫 항목). M4까지 들어 있는 작업 브랜치 `task/MENU-M2-M12-sonnet`에서 이어서 한다.
교사 화면과 온라인 서버를 바꾼다. 학생 화면은 건드리지 않는다. 앱은 초등 전용이다.

## 목표
- 온라인판 교사 메뉴의 '수업 설계·학급 공개'와 '수업 템플릿'을 **'수업 설계'** 한 항목으로 합친다.
- 화면에 탭 세 개를 둔다: **내 수업 / 템플릿에서 시작 / 학급 공개 현황**.
- 학급에 내보내는 길을 '학급에 공개' 하나로 모은다. '수업 흐름 저장·재실행'은 이미 흐름을 저장해 둔 수업에서만 보인다.
- 학급에 공개할 때 시작일·마감일을 넣을 수 있다.
- 템플릿을 복제하면 차시 계획이 단원·차시로 옮겨져, 바로 수업 설계에서 이어 쓸 수 있다.

## 지금 상태 (조사한 사실)
- 수업과 템플릿은 같은 저장소(`lessonTemplates`)의 같은 문서다. 종류를 가르는 칸은 없고 기본 템플릿만 `is_builtin`이다. 한 문서 안에 `sessions`(글로 쓴 차시 계획), `units`(단원→차시→자료), `flow.steps`(수업 흐름)가 따로 있다.
- 온라인 `coursesView`(`cloud/site/cloud-learning-ui.js` 885행 근처)는 한 카드에 '새 수업 만들기', '내 수업'(기본 템플릿이 아닌 문서), '학급 공개 현황'을 차례로 그린다. 시작할 때 `beforeNavigate`·`cleanup`을 스스로 비운다.
- 온라인 `lessonTemplatesView`(같은 파일 643행 근처)는 모든 문서(기본 템플릿 포함)를 보여 주고, 버튼 '상세 보기 (차시별 계획·AI 약속)', '템플릿 복제하여 사용', (기본이 아니면) '수업 흐름 저장·재실행'이 있다. 정리 코드는 없고 받은 `parent`에 그리기만 한다.
- '학급에 공개'(`course-publish`, `publish_course`)는 `units`만 보고 과제·탐구·게임 성찰 과제를 만든다. 날짜를 받지 않아 과제의 `starts_at`·`due_at`이 비어 있다(`_course_units_snapshot`이 `_run_lesson_flow_step(actor, class_id, step, False, None, None)`을 부른다). 다시 공개하면 이미 만든 자료는 다시 쓴다.
- '수업 흐름 재실행'(`lesson-flow-run`)은 `flow.steps`만 보고 과제를 만든다. 날짜와 초안 여부를 받는다. 공개 문서(`courseOfferings`)는 만들지 않는다.
- 템플릿을 복제하면 `sessions`만 복사되고 `units`는 비어 있다. 수업 설계 편집기와 공개는 `units`만 보므로, 복제한 수업은 단원·차시가 빈 채로 보인다.
- 흐름 편집기는 날짜 칸 값을 그대로 보낸다(`cloud-learning-ui.js` 634행 근처, `학생용_프로그램/essay-stage2.js` 450행 근처). 시간대가 없는 글자다. 과제 내기 화면은 `localDate()`(`essay.js`)로 바꿔 보낸다. 그래서 흐름으로 만든 과제는 온라인에서 9시간 어긋나고, 교실 PC 서버는 시간대 없는 날짜를 거절한다(코드로 읽은 것, 실행해 보지 않음).
- 교실 PC판에는 `courses` 화면이 없다. `templates` 화면(`essay-stage2.js`의 `lessonTemplatesView`)만 있고, 제목 편집·공동 편집자·문제 공유 패키지가 붙어 있다.
- 메뉴: `courses`는 `typeof coursesView==='function'`일 때만 나온다. `templates`는 조건 없이 나온다. M2의 잠금은 `courses`에만 걸려 있다(문항 1개 이상, 또는 이미 수업 문서가 있으면 열림).
- M4에서 탭 줄을 그리는 함수 `teacherTabs(parent, {label, tabs, selected, onSelect, aside})`가 `essay.js`에 생겼다. 이 카드에서 그대로 쓴다. 모양(`.teacher-tabs`)도 그대로 쓴다.

## 범위
- 고칠 파일:
  - `cloud/site/cloud-learning-ui.js`: `coursesView`, `lessonTemplatesView`, 공개 창(`coursePublishPanel`), 흐름 편집기의 날짜 보내기, 계정 화면의 '수업 템플릿' 버튼(207행 근처)
  - `학생용_프로그램/essay.js`: 메뉴 항목, `teacherViewMeta`, `render()`의 화면 이름 표
  - `학생용_프로그램/essay-stage2.js`: 흐름 편집기의 날짜 보내기 한 곳만
  - `cloud/learning_extensions.py`: `publish_course`, `_course_units_snapshot`, `clone_lesson_template`
  - `cloud/site/online-scope.html`: 기능 이름 표기
  - 시험: 아래 '테스트'
- 건드리지 말 것:
  - 학생 화면(`studentCoursesView`, 학생 과제 목록)과 학생용 서버 응답
  - 수업 설계 편집기(`courseEditor`)의 동작
  - `lesson-flow-save`·`lesson-flow-run`·`lesson-flow-resume`의 서버 동작
  - 교실 PC 서버(`서버/`)와 교실 PC판 템플릿 화면의 구성
  - `TEACHER_NAV_LAYOUT`, M2의 잠금 표
  - 권한 검사

## 구현 결정

### 1. 메뉴와 화면 이름 (`essay.js`)
- 수업 자료 묶음에서 두 항목을 이렇게 바꾼다.
```js
...(typeof coursesView==='function'
  ? [{view:'courses', label:'수업 설계', description:'단원·차시 짜기, 템플릿으로 시작, 학급 공개'}]
  : [{view:'templates', label:'수업 템플릿', description:'수업 흐름 틀 고르고 다시 쓰기'}]),
```
  - 온라인판에는 '수업 설계'만, 교실 PC판에는 '수업 템플릿'만 나온다.
- `teacherViewMeta`: `courses:['수업 자료','수업 설계']`. `templates`는 그대로 둔다.
- `render()`의 화면 이름 표에서 `templates`: `coursesView`가 있으면 '수업 설계' 화면을 '템플릿에서 시작' 탭으로 연다. 없으면 지금처럼 `lessonTemplatesView`다.
  - 이때 화면 제목과 메뉴의 '지금 보는 항목' 표시는 `courses` 것을 쓴다.
- `TEACHER_NAV_LAYOUT`은 그대로 둔다(`templates` 키가 남아 있어도 항목이 없으면 영향이 없다).

### 2. '수업 설계' 화면 (`coursesView`)
- IIFE 안에 한 번 쓰고 지우는 변수 `courseTabRequest`(처음 값 `null`)를 둔다.
- 바깥에서 쓰는 함수 둘을 전역으로 내놓는다.
  - `requestCourseTab(tab)`: 값만 넣는다(`render()`의 표가 쓴다).
  - `openCourseTab(tab)`: 값을 넣고 `render('courses')`를 부른다.
- 그릴 때: 탭은 `mine`, `templates`, `offerings` 가운데 요청받은 것, 없으면 `mine`. 읽은 뒤 `courseTabRequest = null`.
- 시작할 때 하던 정리(`beforeNavigate`, `cleanup`, `parent.replaceChildren()`)는 그대로 둔다.
- 화면 구성:
  1. 제목 카드 `수업 설계 — 수업 → 단원 → 차시`와 지금 있는 안내(`helpNote`) 그대로.
  2. `teacherTabs(카드, {label:'수업 설계 구역', tabs:[{id:'mine',label:'내 수업'},{id:'templates',label:'템플릿에서 시작'},{id:'offerings',label:'학급 공개 현황'}], selected, onSelect})`.
  3. 탭 내용 칸에 고른 탭의 내용.
- 탭을 고르면(`onSelect`): `courseTabRequest`에 넣고 `render('courses')`, 다시 그린 뒤 고른 탭 버튼에 초점.
- 탭 내용:
  - **내 수업**: '새 수업 만들기' 폼과 '내 수업' 목록(지금 코드 그대로). 줄마다 버튼 '수업 설계 열기', '학급에 공개'. 그 수업에 저장된 흐름이 있으면(`plan.has_flow`) 버튼 '수업 흐름 저장·재실행 (이전 방식)'을 하나 더 둔다. 누르면 지금의 `lessonFlowEditor`를 그 줄 아래에 연다.
  - **템플릿에서 시작**: `await lessonTemplatesView(panel)`(3번).
  - **학급 공개 현황**: 지금의 '학급 공개 현황' 구역(5번).
- 다시 그릴 때 머무는 탭:
  - 수업을 만든 뒤: 내 수업(지금처럼 `render('courses')`).
  - 공개 취소·다시 공개 뒤: `openCourseTab('offerings')`.
  - 공개 결과의 버튼 글자를 `학급 공개 현황 보기`로 바꾸고 `openCourseTab('offerings')`.
- 칸 이름(`course_new_title` 등)과 datalist id는 바꾸지 않는다.

### 3. '템플릿에서 시작' 탭 (`lessonTemplatesView`, 온라인)
- 전역 함수로 남긴다. 받은 `parent`에 그리기만 한다(시험이 직접 부른다).
- 카드 제목을 `템플릿에서 시작`으로 바꾸고, 첫 줄 안내를 둔다: "기본 템플릿이나 내 수업을 복제해 새 수업을 시작합니다. 복제하면 차시 계획이 단원·차시로 옮겨집니다."
- 목록은 지금처럼 모든 문서다(기본 템플릿과 내 수업).
- 버튼:
  - '상세 보기 (차시별 계획·AI 약속)': 그대로.
  - '템플릿 복제하여 사용': 복제한 뒤 "복제했습니다. '내 수업'에서 단원·차시를 이어서 구성해 주세요."를 알리고 `openCourseTab('mine')`. (`openCourseTab`이 없는 경우는 없다. 같은 파일이다.)
  - '수업 흐름 저장·재실행': 이 탭에서는 그리지 않는다(내 수업 탭으로 옮겼다). '기본 템플릿은 복제한 뒤 수업 흐름을 저장할 수 있습니다.' 문장도 지운다.
- M3에서 넣은 '학급 AI 사용 약속' 안내 카드는 그대로 둔다.
- 계정 화면의 버튼(207행 근처) `수업 템플릿` → 글자 `수업 설계`, 동작 `render('courses')`.

### 4. 공개할 때 날짜
**화면 (`coursePublishPanel`)**
- 학급 선택 아래에 칸 둘을 더한다.
  - `시작일 (비워 두면 바로 시작)`: 이름 `course_publish_starts_<수업 id>`, `datetime-local`
  - `마감일 (선택)`: 이름 `course_publish_due_<수업 id>`, `datetime-local`
- 안내 한 줄: "날짜는 이번에 새로 만들어지는 과제에 들어갑니다. 전에 공개해서 이미 만든 과제의 날짜는 바뀌지 않습니다. 탐구 활동에는 날짜가 없습니다."
- 둘 다 있고 시작이 마감보다 늦거나 같으면 서버에 보내지 않고 "마감일은 시작일보다 뒤여야 합니다."를 알린다.
- 보낼 때 `localDate(값)`으로 바꾼다. 값이 있는 것만 `starts_at`, `due_at`으로 더한다(둘 다 비면 지금과 같은 `{id, class_id, run_key}`다).

**서버 (`publish_course`)**
- `starts_at`, `due_at`을 받는다. `run_lesson_flow`가 하는 것과 같은 방식으로 확인한다(`_date`로 형식 확인, 둘 다 있고 시작이 마감보다 늦거나 같으면 400).
  - 비교는 글자가 아니라 시각으로 한다(`datetime.fromisoformat`으로 바꾸고, 시간대가 없으면 UTC로 본다). 화면이 보내는 값은 `Z`로 끝나는 UTC다.
- `_course_units_snapshot`에 두 값을 넘기고, 새로 만드는 자료에 `_run_lesson_flow_step(actor, class_id, step, False, starts_at, due_at)`으로 넣는다. 초안 여부는 지금처럼 `False`다.
- 이미 만든 자료는 지금처럼 다시 쓴다. 그 과제의 날짜는 바꾸지 않는다.
- 공개 문서(`courseOfferings`)에 `starts_at`, `due_at`을 적는다. 값이 없이 공개하면 두 칸을 비운다(`None`).
- 같은 `run_key`로 다시 오면 지금처럼 저장된 결과를 돌려준다.

### 5. '학급 공개 현황' 탭
- 지금 구역 그대로다. 줄의 둘째 문장 뒤에, 공개 문서에 날짜가 있으면 한 줄을 더한다: `시작 2026. 11. 24. 09:00 · 마감 2026. 11. 28. 16:00`(있는 것만). 날짜 글자는 이 파일이 이미 쓰는 `when()`으로 만든다.

### 6. 복제할 때 차시 계획을 단원·차시로 옮기기 (서버 `clone_lesson_template`)
- 원본의 `units`가 비어 있고 `sessions`가 있으면, 복제본의 `units`를 이렇게 만든다.
  - 단원 하나: id `u_`+12자리, 제목은 원본 제목(200자까지).
  - 차시: `sessions` 순서대로, id `s_`+12자리, 제목은 그 차시의 `title`(없으면 `1차시`, `2차시`…), `goal`이 글자이면 2000자까지 넣는다. `items`는 빈 목록.
  - 차시 수는 단원당 한도(`COURSE_MAX_SESSIONS_PER_UNIT`)까지만 옮긴다.
- 원본에 `units`가 있으면 지금처럼 그대로 복사한다.
- `sessions`, `ai_promise`, `flow`를 복사하는 것은 그대로다.
- 기본 템플릿 자체와 이미 복제해 둔 문서는 바꾸지 않는다(자료 옮기기를 하지 않는다).

### 7. 흐름 편집기의 날짜 보내기
- 온라인(`cloud-learning-ui.js`의 `lesson-flow-run` 호출)과 교실 PC판(`essay-stage2.js`의 같은 호출)에서 `starts_at`·`due_at`을 `localDate(값)`으로 바꿔 보낸다(비면 `null`). 다른 것은 바꾸지 않는다.

### 8. 그 밖의 표기
- `cloud/site/online-scope.html`: '수업 템플릿'을 따로 나열한 곳을 지우고, 수업 설계를 설명하는 줄에 '템플릿에서 시작'과 '시작일·마감일'을 넣는다. 뜻이 달라지지 않게 문맥을 읽고 고친다.
- 화면 글자 가운데 '수업 설계·학급 공개'가 남은 곳이 있으면 '수업 설계'로 바꾼다. 서버 오류 문구와 감사 기록 이름은 바꾸지 않는다.

## 사용자에게 알릴 판단 (검수자가 보고한다)
- 새 수업에서는 '수업 흐름'을 새로 만들 수 없다. 이미 흐름이 저장된 수업에서만 쓸 수 있다. 되돌리려면 2번의 `plan.has_flow` 조건만 빼면 된다.
- 새 선생님은 문항을 하나 만들기 전에는 '템플릿에서 시작'도 열 수 없다(M2의 `courses` 잠금을 그대로 따른다).

## 테스트
- 고칠 시험:
  - `tests/test_firebase_cloud_ui.js`
    - 'templates: …' 시험: 카드 제목과 복제 뒤 동작(내 수업 탭으로 감)에 맞춘다.
    - A04 흐름 시험(`lessonTemplatesView(mount)`에서 '수업 흐름 저장·재실행'을 찾는 곳): `coursesView(mount)`의 내 수업 탭에서 `has_flow:true`인 수업으로 흐름 편집기를 여는 것으로 바꾼다. `has_flow`가 없는 수업에는 그 버튼이 없음을 확인한다. `lesson-flow-run`에 가는 날짜가 `Z`로 끝나는지 확인한다.
    - 'H course design', 'B08 course design': 제목 문구, 공개 뒤 버튼 글자, 공개 현황을 보려면 탭을 옮겨야 하는 것에 맞춘다. `course-publish`에 날짜를 넣은 경우와 안 넣은 경우의 값을 확인한다.
    - 'teacher menu: every module item…'의 `['courses','prepare']`는 그대로 통과해야 한다.
  - `tests/test_menu_m1.js` 46행 근처: `coursesView`가 있는 경우 수업 자료 묶음에 `templates`가 없다. `coursesView`가 없는 경우에는 `templates`가 있고 `courses`가 없다. 두 경우를 모두 확인한다.
  - `tests/test_menu_m2.js`: 메뉴 이름을 기대하는 곳이 있으면 맞춘다. 잠금 동작은 바뀌지 않아야 한다.
  - `tests/run_online_stage2_browser.js` 169·175행: 메뉴 버튼 '수업 템플릿'을 누르는 줄. 온라인판에는 이제 그 항목이 없다. 이 흐름이 실제로 필요한 화면(문제 공유 구역은 문제은행 화면에 있다)을 읽고 맞는 메뉴로 고친다. 실행하지는 않는다.
- 새 시험(화면, node, `tests/test_firebase_cloud_ui.js`에 더한다):
  1. `coursesView`가 탭 셋을 그리고 처음에는 '내 수업'이 골라져 있다.
  2. `openCourseTab('offerings')` 뒤에는 '학급 공개 현황'이 골라져 있고, 그 뒤 `render('courses')`는 다시 '내 수업'이다.
  3. 화면 이름 `templates`로 들어가면 '템플릿에서 시작' 탭이다.
  4. 공개 창: 시작이 마감보다 늦으면 `course-publish`가 가지 않는다. 날짜를 넣으면 `starts_at`·`due_at`이 `Z`로 끝나는 값으로 간다.
  5. 공개 현황 줄에 날짜가 보인다(있을 때만).
  6. 복제 뒤 '내 수업' 탭으로 간다.
- 새 시험(서버, Python):
  - `tests/test_firebase_course_composition.py`: 날짜를 넣어 공개하면 새 과제의 `starts_at`·`due_at`이 그 값이고 공개 문서에도 적힌다. 날짜 없이 공개하면 비어 있다. 시작이 마감보다 늦으면 400이다. 다시 공개해도 이미 만든 과제의 날짜는 그대로다.
  - `tests/test_firebase_learning_extensions.py`(복제 시험 근처): `sessions`만 있는 템플릿을 복제하면 단원 하나와 같은 수의 차시가 생기고 제목·목표가 옮겨진다. `units`가 있는 문서를 복제하면 그대로 복사된다. 복제본을 `lesson-template-save`로 다시 저장할 수 있다(만든 모양이 검사를 통과한다).
- 실행:
  - `node --test tests/test_firebase_cloud_ui.js tests/test_menu_m4.js tests/test_menu_m2.js tests/test_menu_m1.js tests/test_essay_browser.js tests/test_z1_screen_cleanup.js tests/test_z6_coteacher_view.js tests/test_prod_bugfix_ui.js tests/test_app_dialog.js tests/test_teacher_nav_morph.js tests/test_teacher_nav_lens.js tests/test_cross_screen_x3.js tests/test_inquiry_teacher_x5.js tests/test_utility_shell.js`
  - `python -B -m unittest discover -s tests -p "<파일>"`: `test_firebase_course_composition.py`, `test_firebase_learning_extensions.py`, `test_firebase_teacher_readiness.py`, `test_lesson_flows.py`, `test_essay_stage2.py`
  - 실행 전에 `tests` 폴더에서 `수업 템플릿`, `수업 설계`, `coursesView`, `lessonTemplatesView`, `course-publish`, `lesson-template-clone`을 찾아 이 목록에 없는 관련 시험이 있으면 함께 돌린다.
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다. 화면 확인은 검수자가 한다.

## 완료 조건
- 온라인판 교사 메뉴 '수업 자료'에 '수업 설계'가 하나 있고 '수업 템플릿' 항목이 없다. 교실 PC판에는 '수업 템플릿'이 그대로 있다.
- '수업 설계' 화면에 탭 '내 수업'·'템플릿에서 시작'·'학급 공개 현황'이 있고 키보드로 오갈 수 있다.
- 템플릿을 복제하면 내 수업에 단원·차시가 채워진 수업이 생긴다.
- 학급에 공개할 때 시작일·마감일을 넣을 수 있고, 새로 만들어진 과제에 그 날짜가 들어간다.
- 흐름이 저장된 수업에서는 '수업 흐름 저장·재실행 (이전 방식)'을 쓸 수 있고, 날짜가 과제 내기와 같은 형식으로 간다.
- 학생 화면은 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
