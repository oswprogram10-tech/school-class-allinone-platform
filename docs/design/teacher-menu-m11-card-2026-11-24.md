# 카드 MENU-M11 — 퀘스트를 과제 화면으로: 낸 퀘스트 목록, 학생 과제 목록, 카드 편집

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M11('4. 다른 기능의 하위로'의 퀘스트 제작기). 작업 브랜치 `task/MENU-M2-M12-sonnet`에서 이어서 한다.
사용자 결정(2026-11-24): "목록+카드 편집". 길 A(지금 있는 학급 배정을 쓰고 목록 읽기를 더한다)로 하고, 편집 창에서 카드와 선택지를 더하고 고치고 지울 수 있게 한다.
온라인판만 해당한다(교실 PC판에는 퀘스트가 없다). 앱은 초등 전용이다.

이 카드는 둘로 나눠 구현한다. **가**를 끝내고 검수한 뒤 **나**를 한다.
- **가**: 서버(정답 노출 막기, 낸 퀘스트 목록, 배정 취소), 학생 과제 목록, 과제 화면의 '퀘스트' 탭, 메뉴 항목 빼기
- **나**: 카드 편집

이번에 하지 않는 것: 수업 설계의 차시에 퀘스트 넣기(계획에는 있었다. 서버·편집기·학생 수업 화면·오프라인 보관을 함께 고쳐야 해서 따로 한다), 마감일, 학생별 배정, 일반 과제·평가 과제와의 연결.

## 지금 상태 (조사한 사실)
- 화면은 `cloud/site/cloud-interactive-materials-ui.js` 하나다(교사·학생 공용 묶음). 교사 메뉴 항목을 과제·평가 묶음에 넣고(`TEACHER_NAV_LAYOUT.prepare`가 수업 자료로 옮기고 `TEACHER_NAV_RENAME`이 '퀘스트 제작기'로 바꾼다), 학생 메뉴 '내 기록·설정'에 '인터랙티브 퀘스트 탐구'를 넣는다. `openUtilityPanel`을 감싸 교사는 `renderTeacher`, 학생은 `renderStudent`를 그린다. 둘 다 이 파일 안의 지역 함수다.
- 교사 화면: 내 퀘스트 목록(줄마다 '편집', '학급 배정', '자료실 공유'/'공유 취소'), '새 퀘스트 자료 만들기', 교사 자료실(검색, '내 자료로 사본 복제').
- 편집 창(`showAuthorModal`): 제목·교과·설명 칸과, 카드를 **읽기만** 하는 목록. 카드마다 버튼은 '시작 카드로 지정'뿐이다. 새 퀘스트는 코드에 적힌 카드 3장(증발)으로 시작한다. `grade_band`를 보내지 않아 저장할 때마다 서버 기본값 '공통'으로 바뀐다.
- 자료의 구조(`cloud/interactive_materials.py`의 `_validate_nodes`): 카드 1~30장. 카드 = `{id, title(100), body(2000), problem_id?, choices(6개까지), hint_node_id?, is_terminal}`. 선택지 = `{id, text(200), is_correct, next_node_id?, feedback(300)}`. 시작 카드와 이동·힌트 대상 카드가 목록에 있어야 한다. 종료 카드가 있어야 한다는 검사는 없다.
- 학생이 풀 때(`step_play`): 정답이면 `next_node_id`(없으면 그 카드에 머문다), 오답이면 그 카드의 `hint_node_id`, 없으면 `next_node_id`, 그것도 없으면 머문다. 옮겨 간 카드가 종료 카드면 완료다.
- 학급 배정(`assign_to_class`): 문서 `interactiveMaterialRuns/{학급}__{자료}`에 자료 전체의 복사본(`snapshot`)과 `status:'active'`를 쓴다. 다시 배정하면 덮어쓴다. 닫거나 취소하는 동작이 없다. 남이 공유한 자료도 배정할 수 있다.
- 학생 진행: `interactiveStudentProgress/{학급}__{자료}__{학생}`에 `status`(`in_progress`/`completed`), `attempts_count`, `completed_at` 등.
- 학생 화면(`renderStudent`): 학급 고르기(전역 `classes`. 온라인에서 학생의 `classes`는 비어 있다)와 '퀘스트 코드/ID' 칸, '퀘스트 입장'. 자료 ID는 교사 화면 어디에도 보이지 않는다. 그래서 학생이 지금은 퀘스트를 열 수 없다.
- 낸 퀘스트 목록을 돌려주는 읽기가 없다. 교사용 진행 조회(`interactive-material-play`를 교사가 부르면 학생별 상태)는 서버에만 있고 부르는 화면이 없다.
- **학생이 `interactive-material-detail`을 부르면 정답 표시(`is_correct`)와 피드백이 든 카드 전체가 돌아간다**(`get_material`이 학생이면 그냥 통과시킨다).
- 학생 홈(`학생용_프로그램/essay.js`의 `studentHome`): 활동을 평가 과제(전역 `assignments`), 일반 과제(`general-tasks`), 게임, 탐구에서 모아 `addActivity({key, kind, kindLabel, title, status, dueAt, next, complete, past, scheduled, state, buttonLabel, open})`로 넣는다. 그리는 쪽은 `kind`가 `assignment`·`general`이면 '해야 할 과제', `game`·`inquiry`면 '함께 하는 활동'에 넣고, 그 밖의 `kind`는 그리지 않는다. 읽기 실패 표시는 `sourceErrors={tasks,games,inquiry}`다.
- 과제 화면(`assignmentHubView`, M4): 탭 '평가 과제'·'일반 과제'. 한 번 쓰고 지우는 `assignmentTabRequest`. 학급을 바꾸면 화면 전체를 다시 그려서 '평가 과제' 탭으로 돌아간다(일반 과제 탭에 있었어도).
- 이 파일이 지켜야 하는 규칙(시험이 본다): 색을 직접 적지 않는다, `section(`·`labelled(` 함수를 새로 만들지 않는다(전역 것을 쓴다), `mountUtilityShell(`·`watchClassChange(`·`leaveCurrentView()`가 파일에 있어야 한다, 한글 글자열 하나가 120자를 넘지 않는다, `confirm`·`alert`·`prompt` 대신 `appConfirm`·`appAlert`를 쓴다.

---

# 가. 서버, 학생 과제 목록, '퀘스트' 탭

## 범위 (가)
- 고칠 파일:
  - `cloud/interactive_materials.py`, `cloud/learning_extensions.py`(동작 등록만)
  - `cloud/site/cloud-interactive-materials-ui.js`
  - `학생용_프로그램/essay.js`: `assignmentHubView`, `render()`, `studentHome`, `TEACHER_NAV_LAYOUT.prepare`, `TEACHER_NAV_RENAME`
  - 시험: 아래
- 건드리지 말 것:
  - 자료 저장·복제·공유 동작, 카드 검증(`_validate_nodes`), 학생이 한 걸음 푸는 규칙(`step_play`의 분기)
  - 학생 메뉴 항목과 학생 화면의 모양(퀘스트를 푸는 카드 화면 `renderPlayer`는 그대로 쓴다)
  - 교실 PC 서버(`서버/`)
  - 평가 과제·일반 과제의 서버와 화면
  - M2의 잠금 표
  - `scripts/firebase_prepare.py`가 기준으로 쓰는 `async function render(view=currentView) {` 줄

## 구현 결정 (가)

### 가-1. 정답 노출 막기 (서버)
- `get_material`: 교사가 아니면 403(`MATERIAL_ACCESS_DENIED`, "퀘스트는 배정된 과제에서 열 수 있습니다.")으로 거절한다. 교사는 지금처럼 자기 자료나 공유된 자료만 본다.
- `list_materials`, `list_shared_materials`도 교사만 부를 수 있는지 읽어 확인하고, 아니면 같은 식으로 막는다.
- 학생이 받는 것은 `interactive-material-play`(정답 표시를 뺀 지금 카드)와 아래 목록뿐이다.

### 가-2. 낸 퀘스트 목록 `interactive-material-runs` (서버, 읽기)
- 요청: `GET /api/essay/interactive-material-runs?class_id=<학급>`
- 학생:
  - `class_id`가 있으면 그 학급 소속을 확인하고 그 학급만, 없으면 학생이 속한 활성 학급 모두(학생의 학급 목록을 돌려주는 지금의 읽기 `memberships`가 쓰는 방식 그대로).
  - 학급마다 `interactiveMaterialRuns`에서 `class_id`가 같고 `status`가 `active`인 것을 읽는다.
  - 응답: `[{class_id, material_id, title, description, status, completed_at, assigned_at}]`
    - `title`·`description`은 복사본(`snapshot`)의 값. 카드 내용은 넣지 않는다.
    - `status`: 진행 기록이 없으면 `not_started`, 있으면 그 값(`in_progress`/`completed`).
    - `assigned_at`은 배정 문서의 `updated_at`.
  - 최근에 낸 것부터.
- 교사:
  - `class_id`가 꼭 있어야 한다. 그 학급의 `read` 권한을 확인한다.
  - 닫힌 것(`closed`)도 포함한다.
  - 응답: `[{class_id, material_id, title, nodes_count, status, assigned_at, started, completed}]`
    - `started`·`completed`는 그 학급·그 자료의 진행 기록 수(완료 수).
- 자료를 바꾸지 않는다. 감사 기록도 남기지 않는다.
- `READ_ACTIONS`와 `read()`에 넣는 방식은 `interactive-material-play`와 같다.

### 가-3. 배정 취소 `interactive-material-unassign` (서버, 쓰기)
- 요청 `{class_id, material_id}`. 그 학급의 `assign` 권한이 있어야 한다. 배정 문서가 없으면 404.
- 배정 문서의 `status`를 `closed`로, `updated_at`을 지금으로 바꾼다. 복사본과 학생 진행 기록은 지우지 않는다.
- 감사 기록을 남긴다(지금의 `interactive_run_assign`과 같은 방식, 이름 `interactive_run_unassign`).
- 학생의 `interactive-material-play`와 `interactive-material-step`: 배정 문서의 `status`가 `active`가 아니면 403(`RUN_CLOSED`, "선생님이 닫은 퀘스트입니다.")으로 거절한다. 교사의 진행 조회는 닫힌 것도 볼 수 있다.
- 다시 배정하면 지금처럼 덮어써서 `active`가 된다.

### 가-4. 교사 화면을 과제 화면의 '퀘스트' 탭으로
- `cloud-interactive-materials-ui.js`:
  - 교사 메뉴에 항목을 넣는 부분(`teacherNavGroups`를 감싸는 것)을 지운다. 학생 메뉴 항목은 그대로 둔다.
  - `renderTeacher`를 전역 `questTeacherView(root)`로 내놓는다. 시작할 때 `root.replaceChildren()`을 한다.
  - `openUtilityPanel('interactive-materials', …)`을 교사가 부르는 길은 남긴다(옛 길로 들어와도 화면이 뜬다).
- `essay.js`:
  - `TEACHER_NAV_LAYOUT.prepare`에서 `'u:interactive-materials'`를, `TEACHER_NAV_RENAME`에서 그 항목을 지운다.
  - `assignmentHubView`: `typeof questTeacherView === 'function'`이면 탭이 셋이다: 평가 과제 / 일반 과제 / **퀘스트**(id `quest`). 아니면 지금처럼 둘이다.
  - `assignmentTabRequest`가 `'quest'`이면 퀘스트 탭. 내용은 `await questTeacherView(tabs.panel)`.
  - '종이 카드로 모으기' 버튼은 지금처럼 평가 과제 탭에만 있다.
  - 메뉴 '과제'의 설명을 `평가·일반 과제와 퀘스트 내고 확인·채점`으로 바꾼다.
- **보던 탭에 머물기**: 같은 화면(`assignments`)을 다시 그릴 때(학급을 바꿨을 때 등) 요청이 없으면 마지막으로 그린 탭을 그대로 쓴다. 다른 화면에서 들어올 때는 지금처럼 평가 과제 탭이다.
  - `render()`에서 `currentView`를 바꾸기 전에 "이번이 같은 화면을 다시 그리는 것인가"를 모듈 변수에 적어 두고, `assignmentHubView`가 읽는다.
  - 문제은행에서 '과제로 내기'로 온 경우(`assignPreset`)는 지금처럼 늘 평가 과제 탭이다.
  - `openAssignmentTab(tab)`으로 요청이 있으면 그것이 먼저다.

### 가-5. '퀘스트' 탭의 내용 (교사)
- 지금 교사 화면의 구역을 그대로 쓰되 순서를 바꾼다: **이 학급에 낸 퀘스트**(새로 만든다) → 내 퀘스트(지금의 '내 인터랙티브 퀘스트 목록', 제목을 `내 퀘스트`로) → 교사 자료실.
- 화면 글자의 '인터랙티브 퀘스트'는 '퀘스트'로 줄인다(편집 창 제목 포함). 버튼 '새 퀘스트 자료 만들기'는 `새 퀘스트 만들기`로.
- 맨 위 안내 문장: `퀘스트는 카드와 선택지를 따라가며 푸는 활동입니다. 만든 뒤 학급에 내면 학생의 과제 목록에 나타납니다.`
- **이 학급에 낸 퀘스트**(전역 `classId`):
  - 학급을 고르지 않았으면 `위쪽에서 학급을 골라 주세요.`
  - `interactive-material-runs?class_id=`를 읽는다. 없으면 `아직 이 학급에 낸 퀘스트가 없습니다.`
  - 줄마다: 제목, `낸 날 2026. 11. 24. · 카드 5장`, `시작 12명 · 완료 7명`, 닫힌 것은 `닫음` 표시.
  - 버튼 `학생 진행 보기`: `interactive-material-play?class_id=&material_id=`를 읽어 그 줄 아래에 표(이름, 상태 '하는 중'/'다 했어요', 시도 횟수, 마친 때)를 펼친다. 아직 시작한 학생이 없으면 그 문장.
  - 버튼 `배정 취소`(닫힌 것에는 `다시 내기`): `appConfirm` 뒤 `interactive-material-unassign`(다시 내기는 `interactive-material-assign`). 끝나면 이 구역을 다시 읽는다.
  - 읽기에 실패하면 이 구역에만 오류 글을 보인다.
- '학급 배정' 창: 지금 고른 학급이 처음부터 골라져 있다. 이미 그 학급에 낸 퀘스트면 안내를 더한다: `이미 낸 퀘스트입니다. 다시 내면 지금 내용으로 바뀝니다. 학생 진행 기록은 남습니다.` 배정한 뒤 '이 학급에 낸 퀘스트' 구역을 다시 읽는다. 버튼 글자 '학급 배정'은 `학급에 내기`로.

### 가-6. 학생: ID 없이 열기
- `cloud-interactive-materials-ui.js`의 `renderStudent`:
  - 학급 고르기와 '퀘스트 코드/ID' 칸, '퀘스트 입장' 버튼을 없앤다.
  - `interactive-material-runs`(학급 값 없이)를 읽어 목록을 보인다. 줄마다 제목, 설명, 상태(`아직 하지 않았어요`/`하는 중이에요`/`다 했어요`), 버튼(`퀘스트 열기`/`이어서 하기`/`다시 보기`). 없으면 `선생님이 낸 퀘스트가 없습니다.`
  - 버튼을 누르면 지금의 `interactive-material-play` → `renderPlayer` 흐름으로 푼다(학급·자료 값은 목록에서 온다).
  - 푸는 화면 위에 `퀘스트 목록으로` 버튼을 둔다.
- 바로 열기: 이 파일 안에 한 번 쓰고 지우는 요청 `{classId, materialId}`를 두고, 전역 `openStudentQuest(classId, materialId)`를 내놓는다. 이 함수는 요청을 넣고 학생 메뉴에서 이 항목(`utility==='interactive-materials'`)을 찾아 `openUtilityPanel('interactive-materials', 묶음 이름, 항목 이름)`을 부른다. `renderStudent`는 요청이 있으면 목록 대신 그 퀘스트를 바로 연다(목록으로 돌아가는 버튼은 있다).
- 학생 홈(`essay.js`의 `studentHome`):
  - `isCloudMode()`이고 `typeof openStudentQuest === 'function'`일 때만, 다른 원천과 함께 `api('interactive-material-runs')`를 읽는다.
  - 항목마다 `addActivity`:
    - `key`: `ownerKey + 'quest:' + class_id + ':' + material_id`
    - `kind:'quest'`, `kindLabel:'퀘스트'`, `title`
    - `status`: `아직 하지 않았어요` / `하는 중이에요` / `다 했어요`
    - `next`: `카드를 읽고 선택지를 골라 보세요.` / `하던 곳에서 이어서 해 보세요.` / `다 마친 퀘스트예요.`
    - `complete`: 완료 여부. `dueAt:null`, `past:false`, `scheduled:false`
    - `state`: `pending` / `draft` / `submitted`(지금 다른 활동이 쓰는 값 가운데 뜻이 가까운 것)
    - `buttonLabel`: `퀘스트 열기` / `이어서 하기` / `다시 보기`
    - `open`: `() => openStudentQuest(class_id, material_id)`
  - 그리는 쪽: `quest`를 '해야 할 과제' 묶음에 넣는다(`assignment`·`general`과 같은 조건). 과제로 강조하는 조건에도 넣는다.
  - 읽기 실패: `sourceErrors`에 `quests`를 더하고, 지금 일반 과제가 실패했을 때와 같은 방식으로 한 줄 알린다(`퀘스트를 불러오지 못했어요.`). 다른 활동은 그대로 보인다.
  - 교실 PC판에서는 이 읽기를 하지 않는다.
- 학생 화면의 다른 모양과 문구는 바꾸지 않는다.

## 테스트 (가)
- 서버 `tests/test_interactive_materials.py`에 더한다:
  1. 학생이 `interactive-material-detail`을 부르면 403이다. `interactive-materials`, `interactive-materials-shared`도 학생은 못 부른다. 교사는 지금처럼 된다.
  2. `interactive-material-runs` 학생: 내 학급에 낸 것만, 닫힌 것은 빠지고, 상태가 `not_started` → `in_progress` → `completed`로 바뀐다. 응답에 카드 내용과 정답 표시가 없다. 남의 학급을 `class_id`로 주면 거절된다.
  3. `interactive-material-runs` 교사: `class_id`가 없으면 400, 권한 없는 학급은 거절, 시작·완료 수가 맞고 닫힌 것도 나온다.
  4. `interactive-material-unassign`: 권한 확인, 닫은 뒤 학생의 `play`·`step`이 403(`RUN_CLOSED`), 교사 진행 조회는 된다, 다시 배정하면 학생이 다시 열 수 있고 진행 기록이 남아 있다.
  5. 지금 있는 시험은 그대로 통과한다.
- 화면 `tests/test_menu_m11.js`(node, 새 파일):
  1. 교사 메뉴에 퀘스트 제작기 항목이 없다. 학생 메뉴 항목은 그대로다.
  2. `questTeacherView`가 있으면 과제 화면의 탭이 셋이고 '퀘스트'를 고르면 그 화면이 내용 칸에 그려진다. 없으면 탭이 둘이다.
  3. 보던 탭에 머물기: 일반 과제 탭에서 같은 화면을 다시 그리면 일반 과제 탭이다. 다른 화면에 갔다 오면 평가 과제 탭이다. `assignPreset`이 있으면 평가 과제 탭이다.
  4. '이 학급에 낸 퀘스트': 목록, 시작·완료 수, 닫힌 표시, '학생 진행 보기'의 표, '배정 취소'가 확인 뒤 `interactive-material-unassign`을 보내고 구역을 다시 읽는다. 학급이 없으면 안내만.
  5. 학생 `renderStudent`: ID 칸이 없다. 목록이 상태별 글자·버튼으로 나온다. 누르면 `interactive-material-play`가 그 학급·자료로 간다. `openStudentQuest`로 들어오면 목록 없이 바로 열린다.
  6. 학생 홈: 온라인이면 퀘스트가 '해야 할 과제'에 들어간다. 완료한 것은 완료로 표시된다. 읽기에 실패하면 한 줄 알리고 다른 활동은 그대로다. 교실 PC판이면 읽지 않는다.
- 고칠 시험:
  - `tests/test_menu_m4.js` 123행 근처(탭이 정확히 둘이라는 단언): `questTeacherView`가 없을 때 둘, 있을 때 셋으로.
  - `tests/test_z1_screen_cleanup.js` 105행 근처, `tests/test_firebase_cloud_ui.js`의 메뉴 시험(`['interactive-materials','prepare']`): 항목이 없어진 것에 맞춘다.
  - `tests/test_student_inquiry_home.js` 208~219행: 묶음과 카드 종류 단언이 그대로 통과해야 한다(교실 PC판 준비 코드면 퀘스트를 읽지 않는다). 온라인 경우의 확인을 더한다.
  - `tests/capture_cross_screen_x2.js`, `tests/capture_prod_bugfix_a.js`: 메뉴 이름과 버튼 글자를 새 것으로. 실행하지는 않는다.
- 실행:
  - `python -B -m unittest discover -s tests -p "test_interactive_materials.py"`, `-p "test_utility_modules_x2.py"`, `-p "test_teacher_copy_x4.py"`
  - `node --test tests/test_menu_m11.js tests/test_menu_m4.js tests/test_menu_m2.js tests/test_menu_m1.js tests/test_student_inquiry_home.js tests/test_essay_browser.js tests/test_firebase_cloud_ui.js tests/test_z1_screen_cleanup.js tests/test_cross_screen_x3.js tests/test_prod_bugfix_ui.js tests/test_app_dialog.js tests/test_utility_shell.js`
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.

## 완료 조건 (가)
- 학생이 자료 상세를 불러도 정답 표시를 받지 못한다.
- 교사 메뉴에 퀘스트 제작기가 없고, 과제 화면의 '퀘스트' 탭에서 만들고, 학급에 내고, 낸 퀘스트와 학생 진행을 보고, 배정을 취소할 수 있다.
- 학급을 바꿔도 보던 탭에 머문다.
- 학생은 ID를 입력하지 않고 과제 목록과 퀘스트 화면의 목록에서 퀘스트를 연다.
- 교실 PC판은 바뀌지 않았다.

---

# 나. 카드 편집

## 범위 (나)
- 고칠 파일: `cloud/site/cloud-interactive-materials-ui.js`의 편집 창(`showAuthorModal`)과 이 파일의 `<style>`, 시험
- 건드리지 말 것: 서버(검증은 지금 것으로 충분하다), 학생 화면, 가에서 만든 것

## 구현 결정 (나)

### 나-1. 새 퀘스트의 처음 모습
- 코드에 적힌 증발 카드 3장으로 시작하지 않는다. 카드 둘로 시작한다.
  - 카드 1(시작): 제목 `첫 카드`, 본문 비어 있음, 선택지 하나(`다음으로`, 정답, 카드 2로 이동, 피드백 비어 있음)
  - 카드 2(마지막): 제목 `마지막 카드`, 본문 `잘했어요! 퀘스트를 마쳤습니다.`, 종료 카드
- 버튼 `예시 불러오기 (증발 탐구)`: 지금의 카드 3장으로 바꾼다. 이미 고친 내용이 있으면 `appConfirm`으로 묻는다. 새 퀘스트를 만들 때만 보인다.

### 나-2. 칸
- 제목·교과·설명은 지금 그대로. `학년군` 고르기를 더한다: `공통`, `1~2학년군`, `3~4학년군`, `5~6학년군`. 저장할 때 `grade_band`로 보낸다(고칠 때는 지금 값이 골라져 있다. 목록에 없는 값이면 그 값을 선택지로 하나 더한다).
- 안내 한 줄(고칠 때만): `이미 학급에 낸 퀘스트는 바뀌지 않습니다. 고친 내용을 쓰려면 다시 내 주세요.`

### 나-3. 카드 목록
- 카드마다 번호(`카드 1`, `카드 2` … 목록 순서)와 제목, 본문 앞부분, 선택지(글과 '→ 카드 3 · 제목' 또는 '→ 이 카드에 머묾'), 표시(시작 카드 / 마지막 카드)를 보인다. 내부 id(`n1` 등)는 화면에 보이지 않는다.
- 카드마다 버튼: `고치기`, `시작 카드로 지정`(시작 카드가 아닐 때), `지우기`(시작 카드가 아닐 때).
- 목록 아래 버튼 `카드 추가`(30장이면 누를 수 없고 이유를 알린다). 새 카드는 제목 `새 카드`, 본문·선택지 없음, 종료 아님. id는 지금 없는 값으로 만든다(`n`+숫자).
- `지우기`: `appConfirm` 뒤 지운다. 다른 카드의 선택지나 힌트가 이 카드를 가리키면 그 연결을 비우고(`이 카드에 머묾` / 힌트 없음), 몇 곳을 비웠는지 알린다.

### 나-4. 카드 고치기
- `고치기`를 누르면 그 카드 자리에 고치는 칸이 펼쳐진다(한 번에 한 카드만).
  - `카드 제목`(100자), `카드 본문`(2000자, 여러 줄)
  - `마지막 카드로 쓰기`(체크). 체크하면 선택지와 힌트 칸을 숨긴다(내용은 지우지 않는다).
  - `틀렸을 때 보여 줄 힌트 카드`: `없음` + 다른 카드들
  - 선택지(6개까지): 줄마다 `선택지 글`(200자), `정답`(체크), `고르면 이동할 카드`(`이 카드에 머묾` + 다른 카드들), `골랐을 때 보여 줄 말`(300자), `선택지 지우기`. 아래에 `선택지 추가`.
  - `카드 고치기 마침` / `취소`(취소하면 그 카드를 고치기 전으로 되돌린다).
- 칸은 모두 전역 `labelled()`로 이름을 붙인다. 글자 수 제한은 `maxLength`로 건다.
- 도움말 한 줄: `정답을 고르면 '이동할 카드'로, 틀린 답을 고르면 힌트 카드(없으면 이동할 카드)로 갑니다.`

### 나-5. 저장 전 확인
- 저장을 누르면 먼저 화면에서 확인한다. 걸리면 서버에 보내지 않고 편집 창 안의 알림 칸(`role="alert"`)에 첫 문제를 보이고 그 카드를 펼친다.
  1. 제목이 비었다 → `퀘스트 제목을 적어 주세요.`
  2. 카드 제목이 빈 카드 → `카드 N의 제목을 적어 주세요.`
  3. 글이 빈 선택지 → `카드 N의 선택지 글을 적어 주세요.`
  4. 마지막 카드가 없다 → `마지막 카드가 하나는 있어야 학생이 끝낼 수 있어요.`
  5. 마지막 카드가 아닌데 선택지가 없다 → `카드 N에 선택지가 없어 학생이 넘어갈 수 없어요.`
  6. 시작 카드에서 선택지의 이동과 힌트를 따라가도 마지막 카드에 닿는 길이 없다 → `시작 카드에서 마지막 카드까지 가는 길이 없어요.`
- 막지는 않고 알리기만 하는 것: 시작 카드에서 닿지 않는 카드가 있으면 저장한 뒤 `카드 N, M은 어디에서도 이어지지 않습니다.`를 알린다.
- 마지막 카드로 표시한 카드의 선택지는 저장할 때 보내지 않는다.
- 서버가 거절하면 그 문장을 알림 칸에 보인다(지금은 `showError`).
- 고친 내용이 있는데 `취소`를 누르면 `appConfirm`으로 묻는다.
- 저장에 성공하면 지금처럼 창을 닫고 목록을 다시 읽는다.

### 나-6. 모양
- 이 파일의 `<style>`에만 더한다. `--tg-*` 토큰과 `color-mix()`만 쓴다. `#hex`와 `rgb()`는 쓰지 않는다.
- 고치는 칸은 한 줄에 하나씩 세로로 놓는다. 390px 폭에서 가로로 넘치지 않는다.
- 버튼과 입력 칸의 높이는 44px 이상.

## 테스트 (나)
- `tests/test_menu_m11.js`에 더한다:
  1. 새 퀘스트는 카드 둘로 시작한다. '예시 불러오기'를 누르면 카드 셋이 된다(고친 내용이 있으면 먼저 묻는다).
  2. 카드 추가·고치기·지우기: 추가하면 id가 겹치지 않는다. 고친 제목·본문·선택지가 저장 값에 들어간다. 지우면 그 카드를 가리키던 연결이 비고 알림에 수가 나온다. 시작 카드는 지우기 버튼이 없다. 30장이면 추가할 수 없다. 선택지는 6개까지다.
  3. 고치기 취소는 그 카드를 되돌린다.
  4. 저장 전 확인 여섯 가지가 각각 서버에 보내지 않고 문장을 보인다. 닿지 않는 카드는 저장은 되고 알린다.
  5. 마지막 카드의 선택지는 저장 값에 없다.
  6. `grade_band`가 저장 값에 들어가고, 고칠 때 지금 값이 골라져 있다.
  7. 서버가 거절하면 그 문장이 창 안에 보이고 창이 닫히지 않는다.
  8. 화면에 내부 id(`n1`)가 보이지 않는다.
- 실행:
  - `node --test tests/test_menu_m11.js tests/test_firebase_cloud_ui.js tests/test_prod_bugfix_ui.js tests/test_app_dialog.js`
  - `python -B -m unittest discover -s tests -p "test_utility_modules_x2.py"`, `-p "test_teacher_copy_x4.py"`, `-p "test_interactive_materials.py"`
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.

## 완료 조건 (나)
- 선생님이 편집 창에서 카드를 더하고, 제목·본문·선택지·정답·이동·힌트·마지막 카드를 고치고, 카드를 지울 수 있다.
- 끝낼 수 없는 퀘스트는 저장 전에 이유와 함께 막힌다.
- 저장해도 학년군이 '공통'으로 바뀌지 않는다.
- 서버와 학생 화면은 (나)에서 바뀌지 않았다.
