# 과제 내기·채점 화면 개선 계획 (ASSIGN-UI)

기준일: 2026-11-17. 앞선 작업: 문항·자료 만들기 개편(AUTH-UI, 브랜치 `task/AUTH-UI-int`, 아직 PR 전).

근거 화면(커밋 안 함):
- 운영 사이트 15장: `tmp/screens-4-5-live-20261117/`
- 교사 PC판 시험 서버 8장(가상 학생 3명 제출): `tmp/screens-5-local-20261117/`

## 1. 문제와 원인

### 3번 → 5번 연결

| # | 화면에서 보인 문제 | 원인 위치 |
|---|---|---|
| L1 | `저장 후 과제 내기`가 과제 화면으로 이동만 함. 배포 칸은 맨 아래에 접혀 있음(5L-06) | `essay.js` 문제 편집기 저장 줄(`render('assignments')`만 호출), `assignmentView()`의 `foldCard(parent,'새 과제 배포',!classAssignments.length)` |
| L2 | 배포할 문제를 제목만 보고 고름. 검색 없음 | `assignmentView()`의 `option(problem,p.id,p.title)`, `option(extra,p.id,p.title)` |
| L3 | 문제를 만들 때 쓴 '수준별 판단 근거'가 채점 화면에 안 나옴(5L-05) | `gradeView()`가 `r.level_guide`를 읽지 않음. 점수 칸 이름표는 `r.label+' (0~'+max+'점) '+r.description`만 씀 |
| L4 | 여러 문항 묶음: 1번은 '배포 문제', 2번부터는 '추가 문항'에서 따로 고름. '여러 문항 과제 제목'은 문항이 하나여도 늘 보임(5L-08) | `assignmentView()` 배포 칸 |
| L5 | 묶음 과제가 문항마다 따로 한 줄씩 나와 같은 제목이 반복됨(5L-06) | `assignmentView()` 목록이 `a.bundle`을 묶지 않음 |

### 5번 자체

| # | 문제 | 원인 위치 |
|---|---|---|
| G1 | 결과 공개를 학생마다 따로 눌러야 함(35명이면 35번) | 공개는 `gradeView()`의 `api('publish',{grading_id})`뿐 |
| G2 | 채점 화면에 과제 제목과 진행 순서가 없음 | `gradeView()` 제목이 `student.name+' · 답안 채점'` |
| G3 | 제출 막대(초록·빗금·주황)에 범례가 없음 | `openReport()`의 `report-progress` |
| G4 | 화면에 개발용 이름과 이모지: "(A10)", "(require_recheck)", 🔄📝🎙️🎤🎧⚡ | `essay-extra.js:107`, `essay-extra.js:836`, `essay-stage2.js:251,272`, `essay-stage3.js:778,782,809`, `essay.js` `gradeView()`의 ⚡ 배지 |

### 4번(이번에 고칠 작은 것만)

| # | 문제 | 원인 위치 |
|---|---|---|
| C1 | 주간 달력 일정 등록 칸의 이름표 4개가 위에 몰리고 입력 칸에는 이름표가 없음(4-04) | `essay.js` 달력 편집기: `field()`가 이름표 안에 입력 칸을 넣어 붙인 뒤, `add(editor,…,editorClass,editorKind,editorName,…,editorNotes,…)`가 입력 칸만 다시 옮김 |
| C2 | 수업 설계에서 게임을 'alley8' 같은 ID로 직접 입력 | `cloud-learning-ui.js` `addItemBuilder()`의 `field(refBox,'게임 ID',…)` |
| C3 | 수업 설계의 교과·학년군이 자유 입력 | `cloud-learning-ui.js` `coursesView()` 새 수업 만들기 |
| C4 | 단원·차시의 위로·아래로가 진하게, 단원 추가·차시 추가가 약하게 보임 | `cloud-learning-ui.js` `renderUnits()`의 `button(…)` 세 번째 인자 |

## 2. 정할 것

- **E1 학급 일괄 공개 방식.** 기본안: 화면에서 '채점 완료(공개 전)' 학생의 `grading_id`마다 기존 `publish`를 차례로 부릅니다. 서버는 바꾸지 않습니다. 대안: 서버에 일괄 공개 API를 새로 만듭니다(교사 PC판·온라인 둘 다 바꿔야 함).
- **E2 4번 구조 개편은 다음으로 미룸.** 이번에는 C1~C4만 고칩니다. '수업 설계'와 '수업 템플릿' 메뉴 정리, 단원·차시 편집기 접기, 수업 공개 과제의 시작·마감일은 따로 계획합니다.
- **E3 브랜치.** 이번 카드는 `task/AUTH-UI-int`에서 갈라집니다(3번 개편의 학년·교과 목록을 다시 씀). 끝나면 다시 `task/AUTH-UI-int`에 합쳐 PR 하나로 냅니다.

## 3. 카드

| 카드 | 내용 | 파일 | 순서 |
|---|---|---|---|
| F | L1, L2, L4: 3번에서 과제 내기까지 한 번에 | `학생용_프로그램/essay.js`(problemView 목록 줄, 편집기 저장 줄, assignmentView 배포 칸), `essay.css` | 먼저 |
| G | L3, L5, G1, G2, G3, ⚡ 배지: 채점·공개 | `학생용_프로그램/essay.js`(assignmentView 목록 부분, openReport, gradeView), `essay.css` | F 다음(같은 함수 근처를 고침) |
| H | G4(⚡ 제외), C1~C4 | `essay-extra.js`, `essay-stage2.js`, `essay-stage3.js`, `essay.js` 달력 편집기, `cloud/site/cloud-learning-ui.js` | F와 함께 시작 가능 |

## 4. 하지 않을 것

- 서버 API, 데이터 형식, 권한 규칙 변경(E1 기본안 기준)
- 배정 대상 여러 명 고르기(서버가 학생 한 명 또는 학급 전체만 받음). 다음 계획 후보
- 4번 구조 개편(E2)
- 고쳐쓰기 비교, PDF 주석, OCR, 음성 답안 화면(이번에 화면 확인을 못 함)
- '과제 내기·채점'과 '알림장·일반 과제' 메뉴 이름 정리

## 5. 확인 방법

- `node --test tests/test_essay_browser.js tests/test_firebase_cloud_ui.js`
- `python -B -m unittest discover -s tests -p "test_essay*.py"` (교사 PC판 서비스 회귀)
- 브라우저: `NODE_PATH=…/thinkgrow-school-apply/node_modules` 로 `tests/run_browser_35.js`(시험 자료 폴더는 `TEST_FIXTURE_DIRECTORY`로 C: 임시 폴더 지정), `tests/run_curriculum_browser.js`
- 전후 화면: 스크래치 스크립트 `auth-5-shots.js`를 고쳐 1280px·390px로 다시 찍기

## 6. 카드별 구현 결정

### F. 3번 → 과제 내기

1. **넘겨줄 문제 기억.** `essay.js` 위쪽 상태 변수 근처에 `let assignPreset=null;` 를 둡니다. 형태: `{problemId:string}`.
2. **편집기 `저장 후 과제 내기`.** `save()`가 성공하면 저장된 문제 id를 돌려주게 바꿉니다(지금은 `true`). 새 문제면 `saved.id`, 수정이면 `id`. 첨부 실패 때는 지금처럼 `false`. 버튼 동작: `const id=await save(p.id); if(id){assignPreset={problemId:id}; await render('assignments');}`. `문제 저장` 버튼과 다른 호출부는 반환값을 진릿값으로만 쓰는지 확인하고 그대로 둡니다.
3. **문제 목록 줄에 `과제로 내기` 추가.** `problemView()` 목록 각 줄의 `수정`·`보관` 옆에 보조 버튼 `과제로 내기`: `assignPreset={problemId:p.id}; render('assignments')`. 보관된 문제 줄에는 넣지 않습니다.
4. **`assignmentView()`에서 받기.** 함수 시작에서 `const preset=assignPreset; assignPreset=null;`. 배포 칸은 `foldCard(parent,'새 과제 배포',!classAssignments.length||!!preset)`로 엽니다. 문제 선택 칸을 채운 뒤 `preset.problemId`가 `problems` 안에 있으면 그 값을 고르고, `box.scrollIntoView?.({block:'start'})`, `target.focus?.()`. 그 문제가 목록에 없으면(보관됨 등) 고르지 않고 `notice('고른 문제를 찾지 못했습니다. 목록에서 다시 골라 주세요.')`. 학급이 선택되지 않은 경우(`!classId`)는 지금 안내를 그대로 둡니다.
5. **문제 이름 옆에 교과·학년.** `problemOptionLabel(p)` 함수를 새로 만듭니다: `p.title` 뒤에 `' · '+p.subject`(있을 때), `' · '+학년 라벨`(GRADE_OPTIONS에 있으면 '초4' 같은 라벨, 없으면 원래 값). 배포 문제·추가 문항 두 선택 칸 모두 이 라벨을 씁니다.
6. **문제 찾기.** 배포 칸 맨 위에 `field(box,'문제 찾기 (제목·교과·학년)','problemSearch')`. 입력하면 두 선택 칸의 `option.hidden`을 라벨 포함 여부로 바꿉니다. 지금 선택된 항목은 숨기지 않습니다. 새 의존성 없이 직접 씁니다.
7. **여러 문항 묶음 다시 배치.** 순서: 문제 찾기 → 배포 문제(라벨 '1번 문항') → 문항 목록(`orderBox`, 2번부터, 위로·아래로·빼기 유지) → `<details class="assign-bundle-fold">` '문항 더 넣기' 안에 '추가 문항' 선택 칸과 `문항 넣기` 보조 버튼 → '여러 문항 과제 제목'(문항이 2개 이상일 때만 보임: `drawOrder()`에서 `bundleTitle.closest('label').hidden=!ordered.length`) → 대상·시작일·마감일·마감 후 제출 → `배포 임시 저장`, `배포 확정`. 문항을 넣으면 접힌 칸은 열린 채로 둡니다. 2개 이상인데 제목이 비었으면 배포 때 `'여러 문항 과제 제목을 입력해 주세요.'` 오류. 필드 `name`(`problem`, `extra`, `bundleTitle`, `target`, `starts`, `due`, `late`)과 버튼 문구 `배포 확정`·`배포 임시 저장`은 그대로 둡니다(브라우저 시험이 씀). `선택 문항 추가`는 `문항 넣기`로 바꾸고 시험에서 쓰는 곳이 있으면 함께 고칩니다.
8. **CSS.** `.assign-bundle-fold`는 3번의 접힘 칸 스타일과 같은 규칙을 씁니다. 새 색은 만들지 않고 기존 `--tg-*` 변수만 씁니다.
9. **시험(`tests/test_essay_browser.js`).** (a) `저장 후 과제 내기` 뒤 배포 칸이 열리고 문제 선택 값이 저장한 id. (b) 목록의 `과제로 내기`도 같음. (c) 선택지 라벨에 교과·학년이 붙음. (d) 문제 찾기가 선택지를 숨김. (e) 문항 1개일 때 묶음 제목 칸이 숨겨지고 2개면 보임. (f) 2개 이상, 제목 없음 → 오류.

### G. 채점·공개

1. **채점 화면 제목.** `card(parent, report.problem.title+' · '+student.name)`, 그 아래 작은 줄 `'제출 '+순서+' / '+제출 수+'번째'`. 순서는 `report.students` 중 제출한 학생(`submitted`, `resubmission_complete`)을 번호순으로 정렬한 목록에서의 위치입니다. '저장 후 다음 학생'이 쓰는 목록과 같은 기준인지 확인하고 맞춥니다.
2. **수준별 판단 근거.** 점수 칸마다 `r.level_guide`가 있으면(객체 또는 JSON 문자열, 편집기 3189행 근처의 읽는 방식과 같게) 점수 칸 아래에 `<details class="grade-level-guide"><summary>수준별 판단 근거</summary><ul><li>4점: …</li></ul></details>`를 붙입니다. 점수가 높은 쪽부터 보여 줍니다. 비었으면 아무것도 붙이지 않습니다. 기본은 접힘입니다. 온라인판 제출 현황 응답에 `level_guide`가 오는지 `cloud/assessment_data.py`에서 확인하고, 안 오면 이 항목은 교사 PC판에서만 보인다고 보고합니다(서버는 고치지 않음).
3. **학급 일괄 공개(E1 기본안).** `openReport()`의 필터 줄 아래에 `결과 한꺼번에 공개` 버튼을 둡니다. 대상: `grading_status==='graded'`이고 `grade?.id`가 있는 학생. 대상이 0명이면 버튼을 끕니다(`disabled`). 누르면 `appConfirm('채점 완료한 '+n+'명의 결과를 학생에게 공개할까요? 공개 뒤에는 학생이 점수와 피드백을 볼 수 있습니다.',{okLabel:'공개하기'})`. 차례로 `api('publish',{grading_id})`를 부르고, 실패가 있으면 멈추지 않고 모은 뒤 `'n명 공개, m명 실패: 이름…'`으로 알립니다. 끝나면 `openReport(parent,id)`로 다시 그립니다. 권한: `selectedClassPermission('publish')`가 거짓이면 버튼을 끕니다(gradeView와 같은 규칙).
4. **제출 막대 범례.** 막대 바로 아래에 `<p class="report-progress-legend">`로 세 항목: 색 점 + `제출 n명`, `미제출 n명`, `채점 대기 n명`. 색 점은 막대와 같은 클래스 색을 씁니다. 숫자는 `draw()`에서 막대와 함께 갱신합니다.
5. **묶음 과제 목록 묶기.** `assignmentView()` 목록에서 `a.bundle`이 있는 과제는 `a.bundle.id`(없으면 `a.bundle.title`)로 묶어 카드 하나로 보입니다. 카드 제목은 `묶음 제목 · n문항`, 안에 문항별 줄(`1번 · 문제 제목`, 상태, `제출 현황·채점`, `상태 변경`)을 둡니다. 묶음이 아닌 과제는 지금 그대로입니다. 순서는 원래 목록에서 묶음이 처음 나온 자리를 따릅니다. `section[data-assignment-id]` 속성은 문항 줄마다 그대로 둡니다(브라우저 시험이 씀).
6. **⚡ 배지.** 문구를 `'자동 채점 결과가 들어 있습니다. 확인한 뒤 채점 완료·공개를 해 주세요.'`로 바꾸고 이모지를 지웁니다.
7. **시험.** (a) 채점 제목에 과제 제목과 'n / m번째'. (b) level_guide가 있는 기준 아래에 근거 목록, 없으면 없음. (c) 일괄 공개: graded 2명·ungraded 1명 → 확인창에 2명, `publish` 두 번 호출, 다시 그림. 0명이면 버튼 꺼짐, 권한 없음이면 꺼짐. 실패 1건이 있어도 나머지는 호출. (d) 범례 숫자. (e) 묶음 2문항 + 일반 1개 → 카드 2개, 묶음 카드 안 줄 2개.

### H. 표기 정리·달력 버그·4번 작은 것

1. **개발 표기 지우기.** `'익명 답안 비교·큰 화면 (A10)'` → `'익명 답안 비교·큰 화면'`. `'내용 수정 시 학생 다시 확인 필수 (require_recheck)'` → `'내용을 고치면 학생이 다시 확인하게 하기'`. stage2·stage3의 제목 앞 이모지를 지웁니다(문구는 그대로). 시험에서 옛 문구를 찾는 곳이 있으면 함께 고칩니다.
2. **달력 이름표(C1).** `add(editor,editorHeading,editorHelp,editorClass,…)` 대신, 제목과 안내를 먼저 붙이고 그다음 `field(editor,…)`를 부르는 순서로 바꿉니다. 그러면 이름표와 입력 칸이 같이 붙습니다. `timetableFields`, `datedFields`, `editorActions`는 지금처럼 순서대로 붙입니다. `role !== 'teacher'`일 때 비우는 줄은 그대로입니다. 시험: 각 입력 칸의 부모가 그 이름표(`label`)인지 확인합니다.
3. **게임 선택(C2).** `addItemBuilder()`의 게임 ID 입력 칸을 선택 칸으로 바꿉니다. 선택지는 같은 파일 707행 근처 '연계 게임' 목록과 같은 배열을 함수 밖 상수(`COURSE_GAME_OPTIONS`)로 빼서 둘 다 쓰게 합니다. 저장 값(`game_id`)은 그대로입니다. 이미 저장된 수업에 목록에 없는 ID가 있으면 그 ID를 선택지로 하나 더 넣어 보존합니다.
4. **교과·학년군(C3).** 새 수업 만들기의 교과는 `SUBJECT_OPTIONS`로 만든 `datalist`(직접 입력 가능), 학년군은 `['초등 1~2학년','초등 3~4학년','초등 5~6학년','중학교','고등학교']`로 만든 `datalist`(AI 창의 학년군 목록과 같은 값인지 확인해 맞춤). 저장 형식은 그대로 글자입니다.
5. **버튼 강조(C4).** 단원·차시의 `위로`·`아래로`·`단원 삭제`·`차시 삭제`·`삭제`는 보조(`true`), `단원 추가`·`차시 추가`·`수업 설계 저장`은 기본(강조)으로 바꿉니다.
6. **시험(`tests/test_firebase_cloud_ui.js`).** 게임 선택 칸 존재, 목록 밖 ID 보존, 교과·학년 datalist, 버튼 강조.
