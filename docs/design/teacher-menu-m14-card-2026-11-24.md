# 카드 MENU-M14 — 수업 설계의 차시에 퀘스트 넣기

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 M11에서 뺀 일. 사용자 결정(2026-11-24): "넣어".
온라인판만 해당한다(수업 설계와 퀘스트는 교실 PC판에 없다). 앱은 초등 전용이다.

## 목표
- 수업 설계 편집기에서 차시에 연결하는 자료 종류에 **퀘스트**를 더한다.
- 수업을 학급에 공개하면 그 퀘스트가 학급에 나간다(M11의 '학급에 내기'와 같은 배정).
- 학생의 수업·차시 화면에서 퀘스트를 바로 연다.

## 지금 상태 (조사한 사실)
- 차시 자료의 종류: `cloud/learning_extensions.py`의 `COURSE_ITEM_KINDS = {"assignment","inquiry","game","material"}`.
  - `_normalize_course_item`: 종류마다 필요한 값을 확인한다. 과제는 `problem_id`(수업 작성자의 문제), 탐구는 `activity_id`(작성자의 활동), 게임은 `game_id`와 선택 `reflection_problem_id`, 그 밖(=교육과정 자료)은 `standard_id`. 공통으로 `label`(100자).
  - `_course_item_signature`: 같은 차시에 같은 자료를 두 번 넣지 못하게 하는 서명. 마지막 else가 `"material|"+standard_id`다. **새 종류에 가지를 더하지 않으면 서명이 부딪친다.**
  - `_course_item_step`: 공개할 때 쓸 단계로 바꾼다. 과제·탐구·게임만 안다. 그 밖은 `INVALID_COURSE_ITEM`.
  - `_run_lesson_flow_step`: 학급에 실물을 만든다. `if kind == "assignment"` / `"inquiry"` / 그 밖(=게임)이다. **새 종류가 오면 게임 길로 잘못 빠진다.**
  - `_course_artifact_ready`: 다시 공개할 때 이미 만든 실물을 다시 쓸 수 있는지 본다. 과제·게임은 과제 문서, 탐구는 활동의 학급. **그 밖의 종류는 무조건 참이다.**
  - `_course_units_snapshot`: 교육과정 자료는 실물 없이 `ready`. 다른 종류는 실물을 찾고 없으면 `_run_lesson_flow_step`, 결과를 `artifacts`에 둔다.
  - `_student_course_offering`: 학생에게 줄 때 과제는 상태와 진도 수, 탐구는 `inquiry_status`, 게임은 `game_status`를 붙인다. 그 밖은 그대로 내보낸다.
  - `lesson_template_materials`: 편집기에 줄 재료(`problems`, `activities`)를 돌려준다. 공동 편집자에게는 자기 것과 수업 주인의 것을 준다.
  - 수업 흐름(`cloud/lesson_flows.py`)의 종류는 과제·탐구·게임뿐이다. 차시 자료와 별개다.
- 퀘스트(M11): `cloud/interactive_materials.py`의 `InteractiveMaterialsService`. `learning_extensions.py`에서는 `self.interactive`로 쓴다.
  - 자료 `interactiveMaterials/{id}`(`owner_id`, `title`, `subject`, `nodes`, `archived` …).
  - 학급에 내기 `assign_to_class(actor, {class_id, material_id})`: 배정 문서 `interactiveMaterialRuns/{학급}__{자료}`에 자료의 복사본과 `status:'active'`를 쓰고 `{run_id, status}`를 돌려준다. 자기 자료나 공유된 자료를 낼 수 있다. 학급의 `assign` 권한이 필요하다. 다시 내면 덮어쓴다.
  - 배정 취소는 `status:'closed'`. 닫힌 것은 학생이 열 수 없다.
  - 학생 진행 `interactiveStudentProgress/{학급}__{자료}__{학생}`의 `status`(`in_progress`/`completed`).
  - 날짜는 없다.
- 편집기: `cloud/site/cloud-learning-ui.js`의 `courseEditor`. `addItemBuilder`의 '자료 종류'(`course_kind`) 선택지 넷, 종류별 칸은 `drawRef`(`course_problem`, `course_activity`, `course_game_id`·`course_reflection`, `course_standard`), 줄 요약 `itemSummary`, 중복 검사 서명(`problem_id||activity_id||game_id||standard_id`). 공개 현황의 종류 이름표도 넷으로 고정이다.
- 학생: `학생용_프로그램/essay.js`의 `studentCoursesView` 안 `itemCard`. 과제는 '문제·답안 열기', 탐구는 '탐구실 열기', 게임은 입장·성찰 버튼. 그 밖은 교육과정 자료처럼 글만 보인다. 종류 이름표도 넷으로 고정이다.
  - 퀘스트를 바로 여는 함수: `openStudentQuest(classId, materialId)`(M11, `cloud/site/cloud-interactive-materials-ui.js`가 전역으로 내놓는다).
- 오프라인 보관: `학생용_프로그램/essay-offline.js`(505~515행 근처). 과제만 담고 탐구·게임에는 `offline='online_only'`를 붙인다. 그 밖의 종류는 표시 없이 지나간다.

## 범위
- 고칠 파일:
  - `cloud/learning_extensions.py`(차시 자료의 여섯 함수와 `lesson_template_materials`)
  - `cloud/site/cloud-learning-ui.js`(`courseEditor`, 공개 현황의 이름표)
  - `학생용_프로그램/essay.js`(`studentCoursesView`의 `itemCard`와 이름표)
  - `학생용_프로그램/essay-offline.js`(퀘스트를 온라인 전용으로 표시)
  - 시험: 아래
- 건드리지 말 것:
  - `cloud/interactive_materials.py`(지금 있는 함수를 부르기만 한다)
  - 수업 흐름(`lesson_flows.py`, 흐름 편집기)
  - 과제·탐구·게임·교육과정 자료의 지금 동작
  - 학생 수업·차시 화면의 다른 모양과 문구
  - 교실 PC 서버
  - M2의 잠금 표

## 구현 결정

### 1. 서버: 종류 `quest`
- `COURSE_ITEM_KINDS`에 `"quest"`를 더한다.
- `_normalize_course_item`의 `quest` 가지:
  - `material_id`가 꼭 있어야 한다(안전한 id 형식).
  - `interactiveMaterials`에서 그 문서를 읽는다. 없거나 `archived`면 거절(`INVALID_COURSE_ITEM`, "퀘스트를 찾을 수 없습니다.").
  - `owner_id`가 허용된 작성자(수업 작성자, 공동 편집이면 수업 주인도. 지금 과제·탐구가 쓰는 `allowed_authors`)가 아니면 거절("내 퀘스트만 연결할 수 있습니다. 자료실의 퀘스트는 먼저 복제해 주세요.").
  - 저장하는 값: `{kind:'quest', material_id, title(자료의 제목), label(있으면)}`.
- `_course_item_signature`: `quest`이면 `"quest|"+material_id`. 마지막 else(교육과정 자료)보다 앞에 둔다.
- `_course_item_step`: `quest`이면 `{"kind":"quest","material_id":…}`.
- `_run_lesson_flow_step`: **맨 앞쪽에** `quest` 가지를 둔다(게임 길로 빠지지 않게).
  - `self.interactive.assign_to_class(actor, {"class_id": class_id, "material_id": step["material_id"]})`를 부른다.
  - 돌려주는 값: `{"kind":"quest","material_id":…,"run_id":…}`.
  - 날짜와 초안 여부는 쓰지 않는다(퀘스트 배정에는 날짜가 없다).
- `_course_artifact_ready`: `quest`이면 `interactiveMaterialRuns/{run_id}`를 읽어, 있고 `class_id`가 같고 `status`가 `active`일 때만 참. (닫혔거나 없으면 거짓 → 다시 공개할 때 다시 낸다.)
- `_student_course_offering`: `quest` 가지.
  - 배정 문서가 없거나 `active`가 아니면 그 자료를 학생에게 내보내지 않는다(과제에서 초안·보관된 것을 빼는 것과 같은 방식).
  - 있으면 `quest_status`를 붙인다: 그 학생의 진행 기록이 없으면 `not_started`, 있으면 그 값.
  - 진도 수(과제 제출 수)에는 넣지 않는다.
  - 카드 내용이나 정답 표시를 넣지 않는다. 제목과 `material_id`, `quest_status`만 나간다.
- `lesson_template_materials`: 응답에 `quests: [{id, title, subject, nodes_count}]`를 더한다. 보관되지 않은 것만, 과제·탐구와 같은 작성자 기준으로.

### 2. 편집기 (`courseEditor`)
- '자료 종류'에 `퀘스트`(값 `quest`)를 더한다. 순서: 과제, 탐구 활동, 게임, 퀘스트, 교육과정 자료.
- 종류가 퀘스트일 때의 칸: 고르기 `연결할 퀘스트`(이름 `course_quest`). 선택지는 `quests`(제목 · 교과 · 카드 N장). 하나도 없으면 선택지 `먼저 과제 화면의 퀘스트 탭에서 퀘스트를 만들어 주세요`와 함께 '이 자료 연결'을 누를 수 없다.
- 줄 요약: `퀘스트 · <제목>`.
- 중복 검사 서명에 `material_id`를 더한다.
- 공개 현황의 종류 이름표(`{assignment:'과제', …}`)에 `quest:'퀘스트'`를 더한다. 이 파일 안에서 같은 이름표가 여러 곳에 있으면 모두.
- 공개 창의 안내 문장 "… 탐구 활동에는 날짜가 없습니다."를 `… 탐구 활동과 퀘스트에는 날짜가 없습니다.`로 바꾼다.

### 3. 학생 수업·차시 화면 (`studentCoursesView`의 `itemCard`)
- 종류 이름표에 `quest:'퀘스트'`를 더한다.
- 퀘스트 줄: 제목, 상태(`아직 하지 않았어요`/`하는 중이에요`/`다 했어요`), 버튼(`퀘스트 열기`/`이어서 하기`/`다시 보기`). 누르면 `openStudentQuest(수업의 class_id, item.material_id)`.
  - `typeof openStudentQuest !== 'function'`이면 버튼 없이 제목과 상태만 보인다.
- 다른 종류의 줄은 바꾸지 않는다.

### 4. 오프라인 보관 (`essay-offline.js`)
- 탐구·게임과 같은 자리에서 퀘스트에도 `offline='online_only'`를 붙인다. 오프라인일 때 탐구·게임에 보이는 안내가 퀘스트에도 같은 방식으로 보이는지 `itemCard`를 읽어 확인하고, 종류를 따로 적은 곳이 있으면 퀘스트를 더한다.

## 테스트
- 서버 `tests/test_firebase_learning_extensions.py`(수업 설계 시험 근처. 에뮬레이터 없이 도는 쪽):
  1. 퀘스트를 차시에 넣어 저장할 수 있다. `material_id`가 없거나, 없는 자료·보관된 자료·남의 자료면 거절된다.
  2. 같은 차시에 같은 퀘스트를 두 번 넣으면 거절된다. 퀘스트와 교육과정 자료가 서명으로 부딪치지 않는다(같은 글자의 id를 써도).
  3. 공개하면 그 학급에 배정 문서가 생기고 `status`가 `active`다. 게임 성찰 과제가 만들어지지 **않는다**(게임 길로 빠지지 않았다는 확인).
  4. 다시 공개하면 배정 문서를 다시 만들지 않는다(다시 쓴다). 배정을 취소한 뒤 다시 공개하면 다시 `active`가 된다.
  5. 학생에게 주는 수업에 퀘스트가 `quest_status`와 함께 나온다(`not_started` → 풀면 `completed`). 응답에 `nodes`, `is_correct`, `choices`가 없다. 배정이 닫히면 그 줄이 빠진다. 과제 진도 수는 달라지지 않는다.
  6. `lesson-template-materials`에 `quests`가 있고 보관된 것·남의 것은 없다.
  7. 수업 흐름에는 여전히 퀘스트를 넣을 수 없다.
  8. 지금 있는 수업 설계 시험은 그대로 통과한다.
  - `tests/test_firebase_course_composition.py`(에뮬레이터가 있어야 돈다)에도 같은 뜻의 시험을 하나 더해 둔다. 돌지 않으면 그렇다고 보고한다.
- 화면 `tests/test_firebase_cloud_ui.js`(수업 설계 시험 근처)와 필요하면 새 `tests/test_menu_m14.js`:
  1. '자료 종류'에 퀘스트가 있고, 고르면 `course_quest`가 나온다. 연결하면 줄 요약이 `퀘스트 · 제목`이고 저장 값에 `{kind:'quest', material_id}`가 들어간다.
  2. 퀘스트가 하나도 없으면 안내 선택지가 보이고 연결할 수 없다.
  3. 같은 차시에 같은 퀘스트를 두 번 연결하면 화면에서 막힌다.
  4. 학생 `itemCard`: 상태별 글자와 버튼, 누르면 `openStudentQuest(학급, 자료)`가 불린다. 함수가 없으면 버튼이 없다. 다른 종류의 줄은 그대로다.
  5. 오프라인 보관에서 퀘스트에 `online_only`가 붙는다(`tests/test_essay_offline.js`에 더한다).
- 실행:
  - `python -B -m unittest discover -s tests -p "test_firebase_learning_extensions.py"`, `-p "test_interactive_materials.py"`, `-p "test_lesson_flows.py"`, `-p "test_teacher_copy_x4.py"`
  - `node --test --test-concurrency=1 tests/test_firebase_cloud_ui.js tests/test_menu_m11.js tests/test_essay_offline.js tests/test_essay_browser.js tests/test_student_inquiry_home.js`(새 시험 파일을 만들었으면 그것도)
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다.

## 완료 조건
- 수업 설계 편집기에서 차시에 내 퀘스트를 연결하고 저장할 수 있다.
- 수업을 학급에 공개하면 그 퀘스트가 그 학급에 나가고, 과제 화면의 '이 학급에 낸 퀘스트'에도 보인다.
- 학생은 수업·차시 화면에서 퀘스트를 열고, 상태가 보인다.
- 학생에게 가는 응답에 카드 내용과 정답 표시가 없다.
- 과제·탐구·게임·교육과정 자료의 동작은 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
