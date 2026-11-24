# 카드 MENU-M4 — '과제' 화면을 탭 두 개로, 알림장은 따로

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M4('3. 통합'의 둘째 항목, '4. 다른 기능의 하위로'의 마지막 항목). M3까지 들어 있는 작업 브랜치 `task/MENU-M2-M12-sonnet`에서 이어서 한다.
교사 화면만 바꾼다. 학생 화면과 서버는 건드리지 않는다. 온라인판과 교실 PC판 모두 해당한다(같은 코드다). 앱은 초등 전용이다.

## 목표
- 메뉴 '과제 내기·채점'과 '알림장·일반 과제'를 **'과제'**와 **'알림장'** 두 항목으로 다시 나눈다.
- '과제' 화면에 탭 두 개를 둔다: **평가 과제**(지금의 과제 내기·채점 화면), **일반 과제**(지금 알림장·일반 과제 화면의 일반 과제 절반).
- '알림장' 화면은 지금 화면의 알림장 절반이다.
- 메뉴의 '종이 카드 스캔 (시험 중)' 링크를 평가 과제 탭 안의 버튼으로 옮긴다.

## 지금 상태 (조사한 사실)
- `generalTasksView`(`학생용_프로그램/essay-extra.js` 775~889행)는 한 화면에 일반 과제 절반(783~845행)과 알림장 절반(847~888행)을 차례로 그린다. 두 절반은 변수와 상태를 나눠 쓰지 않는다. 묶인 곳은 맨 위 안내 카드 하나와, 어떤 동작 뒤에든 화면 전체를 `generalTasksView(parent)`로 다시 그리는 것뿐이다.
- `assignmentView`(`학생용_프로그램/essay.js` 4386행 근처)는 두 곳에서 "원래 함수를 부른 뒤 구역을 덧붙이는" 방식으로 감싼다: 교실 PC판 `essay-stage2.js` 752~759행, 온라인판 `cloud/site/cloud-learning-ui.js` 866~871행. 둘 다 전역 `assignmentView`를 다시 지정한다. 그래서 탭 화면은 `assignmentView`를 **이름으로** 불러야 덧붙인 구역이 유지된다.
- 평가 과제 화면은 배포나 상태 변경 뒤에 `refresh()`하고 `render('assignments')`로 스스로 다시 그린다. 채점 화면(`openReport`)은 넘겨받은 `parent`를 통째로 바꿔 그리고, 8초마다 다시 읽는 타이머를 `cleanup`에 건다.
- `render('assignments')`를 부르는 곳은 모두 평가 과제를 뜻한다('오늘' 화면의 버튼, 문제은행의 '과제로 내기', 달력의 과제 일정 등).
- `render('tasks')`를 부르는 곳은 세 군데다: 대시보드의 일반 과제 항목(예비 경로, `essay.js` 2854행 근처), 달력의 일반 과제 마감(5731행 근처), 달력의 알림장 게시(5745행 근처).
- 서버에서 일반 과제와 알림장은 저장소도 동작도 따로다. 묶인 곳이 없다.
- 학생 쪽 `tasks` 도구(`studentTasksView`)는 교사 화면과 별개다.

## 범위
- 고칠 파일:
  - `학생용_프로그램/essay.js`: 화면 이름 표(`render()` 안), `teacherViewMeta`, `teacherNavGroups`의 과제·평가 묶음, `TEACHER_NAV_LAYOUT.learn`, 새 탭 화면 함수, `render('tasks')`를 부르던 세 곳
  - `학생용_프로그램/essay-extra.js`: `generalTasksView`를 둘로 나누기
  - `학생용_프로그램/essay.css`: 탭 모양
  - 시험: 아래 '테스트'에 적은 것
- 건드리지 말 것:
  - `assignmentView`의 본문과 두 감싸는 함수(`essay-stage2.js`, `cloud-learning-ui.js`)
  - `openReport`·`gradeView`의 동작
  - 학생 화면(`studentTasksView`, 학생 메뉴의 `tasks` 도구, 학생 과제 목록)
  - 서버 코드, 권한 검사
  - M2의 잠금 표(`TEACHER_NAV_NEEDS` 등). 키 `assignments`는 그대로 쓴다.
  - `교사용_프로그램/paper-card-scan.*`
  - 퀘스트를 과제 종류로 넣는 일(M11 몫)

## 구현 결정

### 1. 화면 이름과 메뉴
- 화면 이름 세 개를 쓴다.

| 화면 이름 | 뜻 | 그리는 함수 |
|---|---|---|
| `assignments` | '과제' 화면(탭 두 개) | 새 함수 `assignmentHubView` |
| `notices` | '알림장' 화면 | 새 함수 `announcementsView` |
| `tasks` | 옛 이름. '과제' 화면을 일반 과제 탭으로 연다 | `assignmentHubView`를 일반 과제 탭으로 부르는 한 줄 함수 |

- `teacherViewMeta`: `assignments:['과제·평가','과제']`, `tasks:['과제·평가','과제']`, `notices:['과제·평가','알림장']`.
- `teacherNavGroups`의 과제·평가 묶음(이 값 그대로):
```js
{ id:'learn', label:'과제·평가', items:[
  {view:'assignments', label:'과제', description:'평가 과제와 일반 과제 내고 확인·채점'},
  {view:'notices', label:'알림장', description:'학급 알림장 올리고 읽음 확인'}
]},
```
  - `{view:'tasks', …}` 항목과 `{href:'paper-card-scan.html', …}` 항목을 지운다.
  - `announcementsView`가 없으면(모듈이 안 실린 경우) 알림장 항목을 넣지 않는다.
- `TEACHER_NAV_LAYOUT.learn`: `['assignments','notices','u:adaptive-diagnostics','u:ai-tutoring']`.
- `document.body`에 `teacher-work-view`를 붙이는 조건(2041행 근처)은 지금처럼 `assignments`에만 둔다. `tasks`로 들어와도 같은 화면이므로 같이 붙인다.
- '오늘' 화면의 알약 버튼 글자 '과제 내기·채점'과 그 밖의 버튼 글자는 바꾸지 않는다. 메뉴 항목 이름만 바뀐다.

### 2. 탭 화면 `assignmentHubView(parent)`
- 모듈 변수 `assignmentTabRequest`(처음 값 `null`)를 둔다. 한 번 쓰고 지우는 값이다.
- 그릴 때: `const tab = assignmentTabRequest === 'general' ? 'general' : 'eval'; assignmentTabRequest = null;`
  - `assignPreset`이 있으면(문제은행에서 '과제로 내기'로 온 경우) 항상 `eval`이다.
  - `generalTasksView`가 없으면 탭 줄을 그리지 않고 평가 과제만 그린다.
- 화면 구성(위에서 아래로):
  1. 탭 줄: `<div class="teacher-tabs" role="tablist" aria-label="과제 종류">` 안에 버튼 둘. 글자는 `평가 과제`, `일반 과제`.
  2. 평가 과제 탭일 때만: 탭 줄 오른쪽에 링크 버튼 `종이 카드로 모으기 (시험 중)`. 누르면 `navigateTo('paper-card-scan.html')`(메뉴 링크가 하던 것과 같은 주소). 설명(`title`): 'QR 종이 카드로 학생 응답 모으기'.
  3. 탭 내용 칸: `<div class="teacher-tabpanel" role="tabpanel">`.
- 탭 내용:
  - `eval`: `await assignmentView(panel)`. **이름으로 부른다**(감싸는 함수가 전역을 다시 지정하므로 변수에 미리 담아 두지 않는다).
  - `general`: `await generalTasksView(panel)`.
- 탭 버튼의 접근성: `role="tab"`, `aria-selected`, `aria-controls`(내용 칸의 id), 고른 탭만 `tabIndex=0`이고 나머지는 `-1`. 내용 칸은 `aria-labelledby`로 고른 탭을 가리킨다. 키보드: ← →로 옆 탭으로 옮겨 고르고, Home·End로 처음·끝 탭. 학생 답안 탭(`essay.js` 6310~6350행)이 쓰는 방식과 같게 한다.
- 탭을 고르면: `assignmentTabRequest`에 값을 넣고 `render('assignments')`를 부른다. 직접 내용만 갈아 끼우지 않는다. 채점 화면이 걸어 둔 타이머와 저장 확인(`beforeNavigate`, `cleanup`)을 `render()`가 정리하기 때문이다. 다시 그린 뒤 고른 탭 버튼으로 초점을 돌려준다.
- 바깥에서 여는 함수 `openAssignmentTab(tab)`: `assignmentTabRequest = tab; return render('assignments');`
- `tasks` 화면 함수: `parent => { assignmentTabRequest = 'general'; return assignmentHubView(parent); }`
- 이렇게 하면:
  - 메뉴나 '오늘' 화면에서 `render('assignments')`로 들어오면 늘 평가 과제 탭이다.
  - 평가 과제 탭 안에서 스스로 다시 그릴 때(`render('assignments')`)도 평가 과제 탭이다.
  - 일반 과제 탭 안에서 다시 그릴 때는 `generalTasksView(panel)`을 직접 부르므로(3번) 일반 과제 탭에 머문다.
- 채점 화면(`openReport`)은 평가 과제 탭의 내용 칸 안에 그려진다. 탭 줄은 그 위에 남는다. 이 상태에서 '일반 과제' 탭을 누르면 `render()`를 거쳐 정리된 뒤 넘어간다. 채점 화면을 더 고치지 않는다.

### 2-1. 탭 줄을 다시 쓸 수 있는 함수로 (구현을 맡길 때 더함)
- `essay.js`에 `teacherTabs(parent, {label, tabs:[{id,label}], selected, onSelect, aside})`를 만든다. 돌려주는 값은 `{bar, panel, focusSelected}`다. 다음 카드 M5가 같은 탭을 쓴다.
- `parent`에 줄 하나(`div.teacher-tabs-row`)와 내용 칸(`div.teacher-tabpanel`)을 차례로 붙인다. 줄 안에 탭 묶음(`div.teacher-tabs`)과 `aside`(없어도 된다)를 둔다.
- 클릭과 ← → Home End는 옮겨 갈 탭의 id로 `onSelect(id)`를 부르기만 한다. 다시 그리는 일은 부르는 쪽이 한다.
- `assignmentHubView`는 이 함수로 만든다. '종이 카드로 모으기 (시험 중)' 버튼은 `aside`로 넘긴다.

### 3. `generalTasksView`를 둘로 나누기 (`essay-extra.js`)
- `generalTasksView(parent)`는 **일반 과제 절반만** 그린다(783~845행의 만들기 폼, 목록, 학생별 확인 창). 이 절반 안에서 다시 그릴 때는 지금처럼 `generalTasksView(parent)`를 부른다.
- 새 함수 `announcementsView(parent)`는 **알림장 절반만** 그린다(847~888행의 작성 폼, 목록, 확인한 학생 명단). 이 절반 안에서 다시 그릴 때는 `announcementsView(parent)`를 부른다.
- 두 함수 모두 시작할 때 지금 776행이 하는 정리(`beforeNavigate`, `cleanup`, 화면 비우기)를 그대로 한다.
- 맨 위 안내 카드('일반 과제 및 알림장 관리', 780~781행)는 둘로 나눈다. 지금 문장에서 각 절반에 해당하는 말만 남긴다. 제목은 '일반 과제'와 '알림장'으로 한다.
- 학급을 고르지 않았을 때: 일반 과제는 제목 '일반 과제', 알림장은 제목 '알림장'이고 본문은 지금과 같은 "먼저 상단에서 학급을 선택해 주세요."다. 서버에 아무것도 요청하지 않는다.
- 학생 명단 읽기(`students?class_id=`)는 일반 과제 쪽에서만 한다. 알림장 쪽은 부르지 않는다.
- 폼의 칸 이름(`taskTitle`, `taskDesc`, `annRecheck` 등), 버튼 글자, 알림 문구, 부르는 서버 동작은 바꾸지 않는다.

### 4. `render('tasks')`를 부르던 세 곳 (`essay.js`)
- 대시보드의 일반 과제 항목(2854행 근처의 예비 경로): `openAssignmentTab('general')`.
- 달력의 일반 과제 마감(5731행 근처): `openAssignmentTab('general')`.
- 달력의 알림장 게시(5745행 근처, 버튼 '알림장 열기'): `render('notices')`.
- 학생 쪽 `tasks` 도구를 여는 곳(330·974·4835·5014·5732·5746행 근처 가운데 학생 경로)은 건드리지 않는다. 한 함수 안에 교사와 학생 경로가 같이 있으면 교사 경로만 바꾼다.

### 5. 탭 모양 (`essay.css`)
- 새 색을 만들지 않는다. `#hex`와 `rgb()`를 쓰지 않는다(`/* Z6:` 표시 아래에는 색을 직접 적을 수 없다. `tests/test_z6_coteacher_view.js`가 본다). 고대비 규칙의 색은 색 이름(`black`, `yellow`, `white`)으로 적는다.
- `.teacher-tabs`: 가로로 나란한 알약 묶음. 버튼 높이 44px 이상.
- 고른 탭: `--tg-accent-soft` 바탕에 `--tg-accent-text` 글자. 고르지 않은 탭: 바탕 없음, `--tg-text-muted` 글자. 불투명한 초록 채움은 쓰지 않는다.
- 초점 표시는 `--tg-focus` 테두리.
- 탭 줄과 '종이 카드로 모으기' 버튼은 한 줄에 양끝으로 놓고, 390px 폭에서는 버튼이 아래 줄로 내려간다.
- 교사 어두운 유리 화면, 밝은 화면, 고대비 세 가지에서 읽히게 한다.

## 테스트
- 고칠 시험:
  - `tests/test_z1_screen_cleanup.js` 107~111행: 종이 카드 링크가 메뉴(`nav.learn`)에 있다는 단언을 "메뉴에 없다"로 바꾼다. 이름 글자 단언은 새 버튼 글자 `종이 카드로 모으기 (시험 중)`로 바꾼다.
  - `tests/test_menu_m2.js`: 안내 창 문구 등에 메뉴 이름 '과제 내기·채점'을 기대하는 곳이 있으면 '과제'로 바꾼다. '오늘' 화면의 알약 버튼은 글자가 그대로이므로 그쪽 기대값은 바꾸지 않는다.
  - `tests/test_firebase_cloud_ui.js` 1229~1233행(묶음과 `['assignments','learn']`): 새 메뉴에 맞춘다.
  - `tests/test_essay_browser.js` 1111~1320행: `generalTasksView`를 직접 불러 일반 과제를 본다. 알림장 부분을 같이 보고 있으면 그 부분은 `announcementsView`를 부르게 고친다.
  - `tests/run_browser_35.js` 270·285행: 메뉴 이름 '과제 내기·채점'을 '과제'로.
  - `tests/capture_z1.js` 168행: 기다리는 글자를 새 버튼 글자로(찍는 스크립트라 실행하지는 않는다).
- 새 시험 `tests/test_menu_m4.js`(node, `vm`이나 `tests/test_essay_browser.js`의 `harness` 방식):
  1. 과제·평가 묶음의 항목이 과제, 알림장, (있으면) 적응형 진단, AI 약속·학생 AI 튜터 순서다. `tasks` 항목과 종이 카드 링크가 메뉴에 없다. 설명이 30자 이하다.
  2. `render('assignments')`로 들어가면 탭이 둘이고 '평가 과제'가 골라져 있다(`aria-selected="true"`, `tabIndex` 0). 내용 칸에 `assignmentView`가 그려진다.
  3. 감싸는 함수 확인: 전역 `assignmentView`를 가짜 함수로 바꾼 뒤 그리면 그 가짜가 불린다(이름으로 부른다는 확인).
  4. `openAssignmentTab('general')`이나 `render('tasks')`로 들어가면 '일반 과제'가 골라져 있고 `generalTasksView`가 내용 칸에 그려진다. 그 뒤 `render('assignments')`를 다시 부르면 평가 과제 탭이다(한 번 쓰고 지움).
  5. `assignPreset`이 있으면 일반 과제를 요청했어도 평가 과제 탭이다.
  6. 탭을 누르면 `render('assignments')`를 거쳐 다른 탭이 된다. → 키로 옆 탭, Home·End로 처음·끝 탭이 골라진다.
  7. '종이 카드로 모으기 (시험 중)' 버튼이 평가 과제 탭에만 있고, 누르면 `paper-card-scan.html`로 간다.
  8. `generalTasksView`는 일반 과제 카드만, `announcementsView`는 알림장 카드만 그린다(서로의 폼 칸이 없다). `announcementsView`는 `students?class_id=`를 부르지 않는다. 알림장을 저장한 뒤 다시 그려도 알림장 화면이다.
  9. 달력의 알림장 일정 버튼은 `notices`를, 일반 과제 마감은 일반 과제 탭을 연다.
  10. 학생 메뉴와 학생 `tasks` 도구는 바뀌지 않았다.
- 실행:
  - `node --test tests/test_menu_m4.js tests/test_menu_m2.js tests/test_menu_m1.js tests/test_essay_browser.js tests/test_firebase_cloud_ui.js tests/test_z1_screen_cleanup.js tests/test_z6_coteacher_view.js tests/test_stage6_ui_assets.js tests/test_week_calendar.js tests/test_teacher_calendar.js tests/test_teacher_nav_morph.js tests/test_teacher_nav_lens.js tests/test_cross_screen_x3.js tests/test_inquiry_teacher_x5.js tests/test_utility_shell.js tests/test_prod_bugfix_ui.js tests/test_app_dialog.js`
  - 실행 전에 `tests` 폴더에서 `generalTasksView`, `announcement`, `과제 내기·채점`, `paper-card-scan`을 찾아 이 목록에 없는 관련 시험이 있으면 함께 돌린다.
  - 서버는 건드리지 않으므로 Python 시험은 `python -B -m unittest discover -s tests -p "test_essay_polish.py"`만 돌린다.
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다. 화면 확인은 검수자가 한다.

## 완료 조건
- 교사 메뉴 '과제·평가'에 '과제'와 '알림장'이 있고, '알림장·일반 과제'와 '종이 카드 스캔' 항목이 없다.
- '과제' 화면에 탭 '평가 과제'·'일반 과제'가 있고, 키보드로 오갈 수 있다.
- 평가 과제 탭은 지금의 과제 내기·채점 화면과 같다(온라인판의 생각 한 스푼·맞춤 보충 과제 구역 포함).
- 일반 과제 탭에서 과제를 만들거나 상태를 바꿔도 일반 과제 탭에 머문다.
- '알림장' 화면에서 알림장을 쓰고 읽음 현황을 볼 수 있다.
- 평가 과제 탭에 '종이 카드로 모으기 (시험 중)' 버튼이 있다.
- 달력의 알림장 일정은 알림장 화면으로, 일반 과제 마감은 일반 과제 탭으로 간다.
- 학생 화면은 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
