# 카드 MENU-M2 — 교사 메뉴 단계 번호와 잠금

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M2. 그 문서의 '2. 단계가 열리는 방식 (잠금)'을 먼저 읽는다. M1(`teacher-menu-m1-card-2026-11-24.md`)이 main에 병합된 뒤에 한다.
시안: `D:\ThinkGrow-Work\design-drafts\teacher-menu-restructure-2026-11-23.html`(읽기만). 상태 표시의 모양과 문구는 이 시안의 1번 구역을 따른다.
교사 메뉴만 바꾼다. 앱은 초등 전용이다.

## 목표
- '수업 자료' 묶음의 교육과정 자료·문제은행·함께 탐구실에 ①②③ 번호와 상태(완료 / 할 차례 / 나중에 / 잠김)를 보여 준다.
- 앞 단계가 끝나지 않은 항목은 메뉴에서 잠김으로 보이고, 누르면 화면 대신 '먼저 할 일' 안내가 뜬다.
- 판정은 저장된 자료로 한다. 이미 자료가 있는 선생님에게는 잠금이 하나도 보이지 않아야 한다.

## 범위
- 고칠 파일:
  - `학생용_프로그램/essay.js`: 잠금 표와 판정 함수, 상태 읽기, `primaryNavItem`, '오늘' 화면의 묶음 바로가기(`paintWindow`·`teacherHeroOpen`)와 윗부분 알약 버튼
  - `학생용_프로그램/essay.css`: 메뉴 항목의 번호·상태 표시, 잠긴 모양
  - `학생용_프로그램/essay-curriculum.js`: '나중에 하기' 안내 카드, 저장 뒤 상태 다시 읽기
  - 교실 PC 서버: `서버/essay_api.py`의 읽기 표에 새 동작 하나, 그 구현(교육과정·채점 자료가 있는 모듈)
  - 온라인 서버: `cloud/learning_extensions.py`의 읽기 동작 표에 새 동작 하나(같은 파일의 다른 읽기 동작과 같은 방식)
  - 새 시험, `docs/maintenance/modules/shell-navigation.md`
- 건드리지 말 것:
  - 학생 메뉴와 학생 화면
  - `TEACHER_NAV_LAYOUT`의 값, 항목 이름·설명(M1에서 정함)
  - `teacher-nav-lens.js`, `teacher-nav-morph.js`
  - 서버의 기존 거절 규칙과 권한 검사. 잠금은 화면 안내일 뿐이다.
  - `teacher-setup-save`와 그 저장 문서
  - 화면 안의 단계 표시(AI 약속·튜터, 출결의 보호자 알림, 게임 문항 세트). M3·M6·M10 몫이다.
  - 버튼의 유리 재질(12번 계획). 이 카드에서는 지금 토큰만 쓴다.

## 구현 결정

### 1. 판정에 쓰는 사실 네 가지
| 이름 | 뜻 | 어디서 |
|---|---|---|
| `problems` | 보관하지 않은 내 문항 수 | 이미 메모리에 있는 `problems.length` |
| `curriculum` | 검수 기록이 있는(미확인이 아닌) 내 교육과정 자료가 1개 이상 | 새 읽기 동작 |
| `graded` | 내가 확정한 채점이 1건 이상 | 새 읽기 동작 |
| `later` | 교육과정 단계를 '나중에 하기'로 건너뜀 | 이 기기의 localStorage |

- 선생님 기준이다. 공동 교사도 자기 자료로 판정한다.
- `later`는 서버에 저장하지 않는다. localStorage 키는 `thinkgrow-curriculum-later:<user.id>`이고 값은 `'1'`이다. 읽기·쓰기가 실패해도 화면이 깨지지 않게 try로 감싼다.
  - 이유: `teacher-setup-save`가 문서를 통째로 다시 써서 새 칸이 지워진다. 그리고 문항이 하나라도 있으면 이 값은 판정에 쓰이지 않는다.

### 2. 새 읽기 동작 `teacher-readiness`
- 요청: `GET /api/essay/teacher-readiness` (보내는 값 없음). 교사만 부를 수 있다. 그 밖의 역할은 같은 서버의 다른 교사 전용 읽기 동작과 같은 방식으로 거절한다.
- 응답: `{"curriculum": true|false, "graded": true|false}`
- `curriculum`: 내가 가져온 교육과정 자료 가운데 보관되지 않았고 `review_status`가 `'unverified'`가 아닌 것이 하나라도 있으면 참.
  - 온라인: `curriculumReleases`에서 `owner_id`가 나인 것. 같은 걸러내기가 `cloud/learning_extensions.py`의 적응형 진단 쪽에 이미 있다(`archived is not True`이고 `review_status != 'unverified'`). 그 규칙과 같게 한다.
  - 교실 PC: `curriculum_releases`에서 `owner_id`가 나인 것. `review_status`는 `document` JSON 안에 있다(`서버/essay_curriculum.py`).
- `graded`: 내가 채점해 확정한 결과가 하나라도 있으면 참.
  - 온라인: `gradingResults`에서 `grader_id`가 나이고 `confirmed`가 참인 것을 1건만 찾는다(`limit(1)`).
  - 교실 PC: `grading_results`에서 `confirmed`가 참이고 내 과제에 딸린 것을 1건만 찾는다. 표 사이 연결은 학습 분석(`서버/essay_features.py`의 통계)이 쓰는 방식을 따른다.
- 자료를 바꾸지 않는다. 문서 전체를 읽어 돌려주지 않는다.
- 두 서버의 응답 모양과 뜻을 같게 한다.

### 3. 잠금 표와 판정 함수 (`essay.js`, `TEACHER_NAV_LAYOUT` 바로 아래)
```js
// 단계 번호: '수업 자료' 묶음의 준비 순서
const TEACHER_NAV_STEPS = { curriculum:1, problems:2, 'u:inquiry':3 };
// 이 항목이 열리려면 필요한 것. 키는 TEACHER_NAV_LAYOUT 과 같은 방식.
const TEACHER_NAV_NEEDS = {
  problems:['curriculumOrLater'],
  'u:inquiry':['problems'],
  courses:['problems'],
  assignments:['problems'],
  'u:adaptive-diagnostics':['curriculum','problems'],
  statistics:['graded']
};
```
- 순수 함수 `teacherNavGate(keys, facts)`를 만든다. `keys`는 `teacherNavKeys(item)`의 결과, `facts`는 `{loaded, problems, curriculum, graded, later}`다. 돌려주는 값:
  - `step`: 1·2·3 또는 `null`
  - `state`: `'done' | 'todo' | 'later' | 'locked' | null`
  - `reason`: 잠겼을 때 한 줄 이유, 아니면 `''`
  - `needKey`: 잠겼을 때 먼저 열 항목의 키(`'curriculum'`, `'problems'`, `'assignments'`), 아니면 `null`
- 규칙:
  - `facts.loaded`가 거짓이면 아무것도 잠그지 않는다(`state`는 `null`, 번호만 준다). 읽기가 실패했을 때도 같다. 잠금 때문에 일을 못 하게 되는 쪽보다 안 잠기는 쪽으로 틀린다.
  - 필요한 것의 뜻:
    - `curriculumOrLater`: `curriculum`이 참이거나, `later`가 참이거나, `problems`가 1 이상이면 채워진 것이다.
    - `problems`: `problems`가 1 이상.
    - `curriculum`: `curriculum`이 참.
    - `graded`: `graded`가 참.
  - 필요한 것 가운데 표에 적힌 순서로 처음 안 채워진 것이 이유가 된다.

| 안 채워진 것 | 이유 문구 | 먼저 열 항목 |
|---|---|---|
| `curriculumOrLater` | 교육과정 자료를 넣거나 '나중에 하기'를 누르면 열려요 | 교육과정 자료 |
| `problems` | 문항을 1개 이상 만들면 열려요 | 문제은행·출제 |
| `curriculum` | 교육과정 자료를 넣으면 열려요 | 교육과정 자료 |
| `graded` | 채점을 1건 이상 확정하면 열려요 | 과제 내기·채점 |

  - 번호가 있는 세 항목의 상태(잠기지 않았을 때):
    - 교육과정 자료: `curriculum`이 참이면 `done`, 아니고 `later`가 참이면 `later`, 아니면 `todo`.
    - 문제은행·출제: `problems`가 1 이상이면 `done`, 아니면 `todo`.
    - 함께 탐구실: `null`(열려 있고 표시 없음).
  - 번호가 없는 항목은 잠기지 않았으면 `state`가 `null`이다.

### 4. 상태 읽기
- 모듈 변수 `teacherReadiness = {loaded:false, curriculum:false, graded:false}`를 둔다.
- `loadTeacherReadiness()`:
  - 교사일 때만 `api('teacher-readiness')`를 부른다.
  - 성공하면 값을 넣고 `loaded`를 참으로 한다. 실패하면 `loaded`를 거짓으로 두고 오류를 화면에 띄우지 않는다.
  - 값이 바뀌었으면 메뉴를 다시 그린다. 메뉴 판이 열려 있으면(`primaryNavOpen`) 지금 다시 그리지 않고, 닫힐 때 한 번 그린다(판 크기를 열 때 한 번만 재기 때문이다).
- 부르는 때:
  - `start()`에서 `refresh()` 뒤(교사). 메뉴를 처음 그리기 전에 끝나도록 기다린다. 2초 안에 안 오면 기다리지 않고 진행한다.
  - `render(view)`로 화면을 옮길 때, 마지막으로 읽은 지 15초가 넘었으면 다시 읽는다(기다리지 않는다).
  - 교육과정 자료를 저장·보관·되살린 직후(`essay-curriculum.js`).
- `facts`는 `{loaded, problems: problems.length, curriculum, graded, later}`로 만든다.

### 5. 메뉴 그리기 (`primaryNavItem`, 교사만)
- 번호가 있으면 이름 앞에 `<span class="nav-item-step">1</span>`을 넣는다.
- 상태가 있으면 이름 뒤에 `<span class="nav-item-state is-done">완료</span>`처럼 넣는다. 글자는 완료 / 할 차례 / 나중에 / 잠김이다.
- 잠긴 항목:
  - 요소에 `is-locked` 클래스와 `aria-disabled="true"`를 준다. `disabled`는 쓰지 않는다(방향키 이동이 `button:not([disabled])`만 따라간다).
  - 설명 줄의 글자를 이유로 바꾼다: `잠김 · 문항을 1개 이상 만들면 열려요`. 줄 수는 늘리지 않는다(메뉴 판이 한 줄 말줄임으로 그린다). `title`도 이유로 한다.
  - `aria-label`은 항목 이름 그대로 둔다(시험과 화면 읽기가 이름으로 찾는다). 이유는 `aria-describedby`가 가리키는 설명 줄로 읽힌다.
  - 누르면 화면을 열지 않는다. 메뉴를 닫고 안내 창을 띄운다.
- 안내 창: 교사 앱의 확인 창(`app-dialog.js`의 `createAppDialog`로 만든 것. essay.js가 이미 쓰는 그 창)을 쓴다.
  - 제목: `먼저 할 일이 있어요`
  - 본문: `'과제 내기·채점'은 아직 잠겨 있어요. 문항을 1개 이상 만들면 열려요.`(항목 이름과 이유를 넣는다)
  - 확인 버튼 글자: `문제은행·출제 열기`(먼저 열 항목의 이름). 누르면 그 항목을 연다. 취소하면 아무 일도 없다.
  - 먼저 열 항목은 지금 메뉴(`arrangeTeacherNav(teacherNavGroups())`)에서 `needKey`로 찾아, 메뉴에서 눌렀을 때와 같은 방식으로 연다.
- 학생 메뉴에는 아무것도 더하지 않는다.

### 6. '오늘' 화면
- 묶음 바로가기(`paintWindow`의 `teacher-hero-dock-item`): 잠긴 항목에 `is-locked`와 `aria-disabled="true"`를 주고, 지금 있는 배지 자리(`teacher-hero-badge`)에 `잠김`을 넣는다. 번호와 완료·할 차례는 여기에 넣지 않는다.
- 누르면 5번과 같은 안내 창이 뜬다. `teacherHeroOpen`에 들어가기 전에 같은 판정 함수를 거치게 한다.
- 윗부분 알약 버튼 '과제 내기·채점'도 같은 판정을 거친다. 모양은 바꾸지 않는다.
- 그 밖에 코드 안에서 직접 `render('assignments')` 등을 부르는 곳은 건드리지 않는다. 그 화면들은 자료가 없을 때의 안내를 이미 갖고 있다.

### 7. 교육과정 자료 화면 (`essay-curriculum.js`)
- 화면 맨 위에 안내 카드를 하나 둔다. `teacherReadiness.loaded`가 참이고 `curriculum`이 거짓이고 `problems.length`가 0일 때만 보인다.
  - `later`가 거짓일 때: "교육과정 자료는 나중에 넣어도 됩니다. 건너뛰면 적응형 진단과 성취기준별 분석만 잠기고, 문항을 만들면 나머지는 열립니다." + 버튼 `나중에 하기`.
    - 누르면 `later`를 저장하고, 메뉴를 다시 그리고, 문제은행·출제 화면을 연다.
  - `later`가 참일 때: "교육과정 자료를 건너뛴 상태입니다. 여기서 자료를 넣으면 적응형 진단과 성취기준별 분석이 열립니다." 버튼 없음.
- 교육과정 자료를 저장한 직후: 상태를 다시 읽는다. 그리고 `problems.length`가 1 이상이면 저장 완료 알림 뒤에 한 줄을 더한다: "이미 만든 문항에 성취기준을 연결하면 학습 분석에 잡힙니다."
- 보관·되살린 직후에도 상태를 다시 읽는다.

### 8. 모양 (`essay.css`)
- 새 색을 만들지 않는다. 지금 토큰만 쓴다.
- `.nav-item-step`: 지름 22px쯤의 동그라미에 숫자. 상태에 따라 완료는 `--tg-accent-soft` 바탕에 `--tg-accent-text`, 할 차례는 글자색 바탕에 반전 글자, 나중에는 `--tg-warning-soft` 바탕에 `--tg-warning`.
- `.nav-item-state`: 작은 알약(글자 12px). 색은 번호와 같은 규칙. 잠김은 테두리만 있고 흐린 글자.
- `.nav-item.is-locked`: 이름과 설명을 흐리게 한다. 가리키는 손 모양은 그대로 둔다(누르면 안내가 뜬다).
- 교사 어두운 유리 화면, 밝은 화면, 고대비(지금 고대비 규칙의 노랑·검정) 세 가지에서 읽히게 한다.
- 메뉴 항목의 높이를 늘리지 않는다. 번호와 상태는 이름과 같은 줄에 둔다.
- 휴대폰 폭(390px)에서 이름·상태가 넘치면 상태 알약이 다음 줄로 내려가지 않게 이름을 말줄임한다.
- 묶음 바로가기의 잠긴 항목은 흐리게 하고 배지에 `잠김`만 보인다.

### 9. 검수 뒤 더한 규칙 (2026-11-24) — 이미 있는 자료를 잠그지 않는다
첫 구현을 검수하다가 카드의 빈틈을 찾았다. 잠금이 이미 만든 자료나 공동 교사의 일을 막을 수 있었다. 아래 규칙을 더한다. 위 1~3번과 어긋나는 곳은 이 절이 우선한다.

- **공동 교사는 잠그지 않는다.** `classes`에 `owner === false`인 학급이 하나라도 있으면(`shared`) 어떤 항목도 잠그지 않는다. 번호와 완료·할 차례·나중에 표시는 그대로 계산한다.
  - 이유: 공동 교사는 대표 교사의 문항과 과제로 일한다. 자기 문항이 없어도 채점하고 분석을 본다.
- **그 화면의 자료가 이미 있으면 연다.** 필요한 것이 안 채워졌어도 아래 값이 참이면 잠그지 않는다.

| 항목 | 이미 있으면 여는 자료 | 어디서 |
|---|---|---|
| 과제 내기·채점 | 과제가 1개 이상 | 메모리의 `assignments.length` |
| 함께 탐구실 | 내가 만든 탐구 활동이 1개 이상 | 새 읽기 동작의 `inquiry` |
| 수업 설계·학급 공개 | 내가 만든 수업이 1개 이상 | 새 읽기 동작의 `courses` |
| 적응형 진단·학습 경로 | 내가 만든 학습 경로가 1개 이상 | 새 읽기 동작의 `adaptive` |

- **`teacher-readiness` 응답에 세 값을 더한다:** `{"curriculum", "graded", "inquiry", "courses", "adaptive"}`. 모두 참·거짓이고, 각각 1건만 찾는다.
  - `inquiry`: 온라인 `inquiryActivities`에서 `teacher_id`가 나, 교실 PC `inquiry_activities`에서 `teacher_id`가 나.
  - `courses`: 온라인에서 수업 설계 화면(`coursesView`)이 '내 수업'으로 읽는 자료가 1개 이상(기본 제공 템플릿은 세지 않는다). 교실 PC에는 이 화면이 없으므로 늘 거짓.
  - `adaptive`: 온라인 `adaptiveDiagnosticPaths`에서 내가 만든 것이 1개 이상. 교실 PC는 늘 거짓.
- **온라인의 `graded`를 안 잠기는 쪽으로 넓힌다.** 내가 확정한 채점이 없더라도, 내가 대표인 학급에 유효한 공동 교사 권한이 하나라도 있으면 참으로 한다. 공동 교사가 채점을 도맡은 대표 교사가 학습 분석에서 잠기지 않게 하려는 것이다. 교실 PC는 지금 구현(내 학급의 과제에 딸린 확정 채점)을 그대로 둔다.
- **안내 창은 처음 열 수 있는 단계로 보낸다.** 먼저 열 항목이 또 잠겨 있으면 그 항목의 먼저 열 항목을 따라가서, 잠기지 않은 첫 항목을 확인 버튼에 쓴다. 안내 창이 두 번 이어서 뜨지 않는다. 본문의 이유는 처음 누른 항목의 이유 그대로 둔다.
- 판정 함수의 `facts`는 `{loaded, problems, curriculum, graded, later, assignments, shared, inquiry, courses, adaptive}`가 된다.
- 시험에 더할 것: 위 네 가지 '이미 있으면 연다' 경우, 공동 교사 경우, 안내 창이 한 번만 뜨고 첫 열 수 있는 항목으로 가는 것, 두 서버의 새 값 세 개, 온라인 `graded`의 넓힌 경우.

## 테스트
- 새 시험 `tests/test_menu_m2.js`(node, `vm`으로 잘라 실행. `tests/test_menu_m1.js`·`tests/test_cross_screen_x3.js` 방식):
  1. `teacherNavGate` 판정표. 아래 다섯 경우에서 항목별 `state`·`reason`·`needKey`가 맞다.
     - 읽기 전(`loaded` 거짓): 어느 항목도 잠기지 않는다.
     - 새 선생님(문항 0, 교육과정 없음, 건너뛰지 않음, 채점 없음): 교육과정 자료 `todo`. 문제은행·함께 탐구실·수업 설계·과제·적응형 진단·학습 분석이 잠긴다. 문제은행의 먼저 열 항목은 교육과정 자료, 함께 탐구실은 문제은행이다.
     - 건너뜀(`later` 참, 문항 0): 교육과정 자료 `later`, 문제은행 `todo`. 함께 탐구실은 잠긴 채다.
     - 건너뛰고 문항 있음, 채점 있음: 교육과정 자료 `later`, 문제은행 `done`. 과제·수업 설계·함께 탐구실·학습 분석이 열린다. 적응형 진단만 잠기고 이유는 교육과정이다.
     - 모두 있음: 잠긴 항목이 없다. 교육과정 자료와 문제은행이 `done`.
  2. 문항이 1개 이상이면 `later`와 `curriculum`이 모두 거짓이어도 문제은행이 잠기지 않는다.
  3. 표에 없는 항목(예: `calendar`, `u:seating`)은 어떤 경우에도 `state`가 `null`이다.
  4. 메뉴 그리기: `tests/test_teacher_nav_morph.js`의 `essayHarness`처럼 가짜 화면에서 메뉴를 그려 확인한다.
     - 잠긴 항목에 `aria-disabled="true"`와 `is-locked`가 있고, 설명 줄 글자가 `잠김 · `으로 시작한다. `aria-label`은 항목 이름 그대로다.
     - 잠긴 항목을 누르면 `render`·`openUtilityPanel`이 불리지 않고 안내 창이 불린다. 확인하면 먼저 열 항목이 열린다.
     - 번호 1·2·3이 교육과정 자료·문제은행·함께 탐구실에만 있다.
     - 학생 메뉴에는 번호·상태·잠금이 없다.
     - 가짜 화면으로 그리기 어려운 부분은 함수 단위로 확인하고, 무엇을 못 그렸는지 보고한다.
  5. `later` 저장: localStorage 키가 사용자마다 다르고, 저장이 실패해도 예외가 밖으로 나오지 않는다.
- 서버 시험(Python, unittest):
  - 교실 PC: `tests/test_essay_setup.py` 방식으로 `teacher-readiness`를 부른다. 자료 없음 → 둘 다 거짓. 검수 기록 있는 교육과정 자료 1개 → `curriculum` 참. 미확인 자료만 있거나 보관된 자료만 있음 → 거짓. 확정한 채점 1건 → `graded` 참. 확정하지 않은 채점만 있음 → 거짓. 다른 교사의 자료는 세지 않는다. 학생이 부르면 거절된다.
  - 온라인: `tests/test_firebase_account_setup.py`나 `learning_extensions` 시험 방식으로 같은 경우를 확인한다.
- 실행:
  - `node --test tests/test_menu_m2.js tests/test_menu_m1.js tests/test_teacher_nav_morph.js tests/test_teacher_nav_lens.js tests/test_cross_screen_x3.js tests/test_z1_screen_cleanup.js tests/test_essay_browser.js tests/test_utility_shell.js tests/test_firebase_cloud_ui.js`
  - 새 Python 시험과 `python -B -m unittest discover -s tests -p "test_essay_setup.py"`, `-p "test_curriculum*.py"`, `-p "test_firebase_learning_extensions.py"`
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다. 화면 확인은 검수자가 한다.

## 완료 조건
- 자료가 모두 있는 선생님의 메뉴에는 잠김이 없고, 교육과정 자료와 문제은행에 '완료'가 보인다.
- 새 선생님의 메뉴에는 교육과정 자료 '할 차례', 문제은행·함께 탐구실·수업 설계·과제·적응형 진단·학습 분석 '잠김'이 보인다. 잠긴 항목을 누르면 안내 창이 뜨고 화면은 열리지 않는다.
- 교육과정 자료 화면에서 '나중에 하기'를 누르면 문제은행이 열리고, 메뉴의 교육과정 자료가 '나중에'로 바뀐다.
- 상태 읽기가 실패하면 잠금이 하나도 없다.
- 두 서버의 `teacher-readiness`가 같은 뜻의 값을 돌려준다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
- `AGENTS.md`의 graphify 규칙을 따른다.
