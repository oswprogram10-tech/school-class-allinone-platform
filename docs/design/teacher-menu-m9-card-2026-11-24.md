# 카드 MENU-M9 — 수업 열고 마치기를 '오늘' 화면으로, 진행 중인 탐구 활동 바로가기

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M9('4. 다른 기능의 하위로'의 수업 운영 기록, '1. 순서 있는 기능'의 탐구실 바로가기). M6이 들어 있는 작업 브랜치 `task/MENU-M2-M12-sonnet`에서 이어서 한다(M6 뒤에 해야 한다).
교사 화면만 바꾼다. 서버와 학생 화면은 건드리지 않는다. 앱은 초등 전용이다.

## 목표
- '수업 운영 기록' 화면에 남은 수업 전 점검과 수업 마무리를 '오늘' 화면의 카드 **'수업 열고 마치기'**로 옮긴다.
- 메뉴 '수업 운영 기록'을 없앤다. 우리 반 묶음은 학생 명단·로그인 / 자리 배치 / 보호자 연결·주간 공유 / 출결 참고 / 마음 체크인·지원 / 우리 반 상점 / 학급 작품 전시실이 된다.
- '오늘' 화면에 진행 중인 탐구 활동으로 바로 가는 띠를 둔다.

## 지금 상태 (조사한 사실)
- `foundationView`는 두 벌이다: 교실 PC판 `학생용_프로그램/essay-foundation.js`, 온라인판 `cloud/site/cloud-learning-ui.js`(통째로 덮어쓴다). M6 뒤에는 옮긴 곳 안내와 수업 구역만 남는다.
  - 교실 PC판 수업 구역(카드 '수업 전 점검과 간편 입장'): `lesson-preflight`를 읽고 학생 주소·학생 수·저장 공간·최근 백업을 보인다. 칸 `lessonMinutes`, 버튼 '수업 열기·일회용 QR 카드 발급'(`lesson-open`, 학생별 입장 카드), '입장 카드 인쇄'. 열린 수업마다 '수업 종료·일관된 백업 저장'(`lesson-close`). 끝나면 `render('foundation')`.
  - 온라인판 수업 구역('수업 전 점검과 학생 로그인'): `lesson-preflight`, 학생 로그인 주소 확인, '학생 명단·로그인 열기', 칸 `lessonMinutes`, 버튼 '수업 운영 기록 시작'(`lesson-open {class_id, minutes, issue_cards:false}`), 수업마다 '종료 백업 다시 확인·진행'·'수업 종료'(`lesson-close`). 끝나면 `render('foundation')`. 이 파일 안에서만 쓰는 도우미(`list`, `query`, `when`, `backupLabel`, `section`, `studentLoginPageUrl`)를 쓴다.
  - 두 판 모두 학급을 고르지 않았으면 안내만, 학급 주인이 아니면 '공동 학급 권한' 카드만 보이고 서버에 묻지 않는다. 서버도 수업 열기·닫기·점검을 학급 주인에게만 허용한다.
  - `essay-foundation.js`의 뒤쪽(학생의 `#token=` 수업 카드 입장)은 학생 기능이다. 건드리지 않는다.
- '오늘' 화면(`dashboard`, `essay.js`): 교사는 히어로(`teacherSiteHero`) 안의 `more` 칸에 본문이 그려진다. 순서는 받은 초대 띠·보호자 알림 띠(온라인, 늦게 끼어든다) → '지금 처리할 일' 카드(`actionCard`, 맨 앞으로 옮겨진다) → 설정 안내 → 전체 현황 → 요약 … 이다. 띠는 `actionCard` 바로 위에 끼워 넣는다.
  - 학급을 바꾸면 화면 전체를 다시 그린다.
  - 이 화면에서 `setInterval`을 새로 쓰면 안 된다(`tests/test_essay_browser.js`가 본다). 교사 화면 시험은 모든 요청에 `{}`를 돌려준다.
  - 학생 역할로 `dashboard`를 그리는 시험이 카드 순서와 숫자 표시를 정확히 본다. 새 구역은 교사일 때만 그려야 한다.
- 탐구 활동 목록: `GET /api/inquiry/activities`(배열, 본인이 만든 활동만). 항목에 `id`, `class_id`, `title`, `status`(`waiting`/`in_progress`/`paused`/`finished`)가 있다. `class_name`은 교실 PC판에만 있다. 전역 `api()`는 `/api/essay/`를 붙이므로 `fetch('/api/inquiry/activities', {cache:'no-store'})`로 읽는다(학생 홈이 쓰는 방식).
- 특정 활동 바로 열기: 전역 `inquiryStartActivityId`에 id를 넣고 `openUtilityPanel('inquiry', 묶음 이름, 항목 이름)`을 부른 뒤 값을 비운다(`openRequestedTeacherView`가 하는 방식).
- `TEACHER_URL_VIEWS.inquiry.group`이 아직 `'수업'`이다. M1에서 함께 탐구실을 '수업 자료'로 옮겼다.
- `teacherReadiness.inquiry`는 탐구 활동이 하나라도 있으면 참이다(M2).

## 범위
- 고칠 파일:
  - `학생용_프로그램/essay.js`: `dashboard`, 메뉴 항목·`TEACHER_NAV_LAYOUT.class`·`teacherViewMeta`, `render()`의 화면 이름 표, `TEACHER_URL_VIEWS`
  - `학생용_프로그램/essay-foundation.js`, `cloud/site/cloud-learning-ui.js`: `foundationView`를 구역 함수로 바꾸기
  - `cloud/site/cloud-backup-ui.js` 42행 근처의 안내 문장
  - `학생용_프로그램/essay.css`: 필요하면 카드 안 간격만
  - 시험: 아래 '테스트'
- 건드리지 말 것:
  - 서버 코드
  - `essay-foundation.js`의 학생 수업 카드 입장 부분
  - 수업 구역의 칸 이름·버튼 글자·알림 문구·보내는 값
  - '오늘' 화면의 다른 카드와 띠, 히어로의 연출
  - `scripts/firebase_prepare.py`가 기준으로 쓰는 `async function render(view=currentView) {` 줄
  - M2의 잠금 표

## 구현 결정

### 1. 수업 구역 함수 `lessonRunSection(host)`
- 교실 PC판 `essay-foundation.js`에 전역 함수로 만든다. 온라인판 `cloud-learning-ui.js`는 같은 이름에 온라인판 내용을 넣는다(지금 `foundationView`를 덮어쓰는 방식).
- 하는 일: `host.replaceChildren()` 뒤 지금의 수업 구역 내용을 `host` 안에 그린다(카드를 새로 만들지 않는다. 온라인판의 `section()`도 쓰지 않고 `host`에 바로 그린다).
- 학급은 전역 `classId`를 쓴다.
  - 학급을 고르지 않았으면: `위쪽에서 학급을 고르면 수업을 열 수 있어요.` 한 줄만. 서버에 묻지 않는다.
  - 학급 주인이 아니면: `수업 열기와 마무리는 대표 교사가 합니다.` 한 줄만. 서버에 묻지 않는다.
- 수업을 열거나 닫은 뒤: `render('foundation')` 대신 `lessonRunSection(host)`를 다시 부른다(이 구역만 다시 그린다. '오늘' 화면 전체를 다시 읽지 않는다).
- 읽기에 실패하면 `host` 안에 오류 글(`p.error`)만 보인다.
- 응답에 `lessons`가 없어도 오류가 나지 않게 한다.
- 온라인판의 '학생 명단·로그인 열기' 버튼은 그대로 둔다.
- 교실 PC판의 '입장 카드 인쇄'가 '오늘' 화면에서도 입장 카드만 인쇄하는지 모양 규칙(`print-entry`)을 읽어 확인한다. 화면 구조에 기대는 규칙이 있으면 '오늘' 화면에서도 맞게 고친다.
- `foundationView`는 두 판 모두 지운다. M6에서 넣은 '옮긴 곳 안내'도 같이 없어진다.

### 2. '오늘' 화면의 카드 '수업 열고 마치기'
- 교사일 때만(`role==='teacher'`) 그린다.
- 위치: '지금 처리할 일' 카드 바로 다음. 히어로가 있으면 `actionCard`를 맨 앞으로 옮긴 뒤 그 뒤에 붙인다.
- `card(parent, '수업 열고 마치기', '오늘 · 수업')`. 안에 내용 칸 하나를 두고 `lessonRunSection(내용 칸)`을 부른다.
  - `typeof lessonRunSection !== 'function'`이면 카드를 그리지 않는다.
  - 기다리지 않는다(다른 카드가 이 요청 때문에 늦어지지 않게). 화면을 떠났으면(`stopped`) 아무것도 하지 않는다.
- 카드 순서를 세는 시험이 있으면 교사일 때의 순서에 맞춘다. 학생 역할 시험은 그대로 통과해야 한다.

### 3. 메뉴와 화면 이름
- 우리 반 묶음에서 `{view:'foundation', …}` 항목을 지운다.
- `TEACHER_NAV_LAYOUT.class`: `['classes','u:seating','u:guardian-sharing','u:attendance','u:wellbeing','u:points','u:class-showcase']`.
- `teacherViewMeta.foundation`을 지운다.
- `render()`의 화면 이름 표에서 `foundation`을 지운다(옛 이름으로 들어오면 '오늘' 화면이 뜬다).
- `cloud/site/cloud-backup-ui.js` 42행 근처: '수업별 상태는 우리 반 → …에서 확인할 수 있습니다.' → `수업별 상태는 오늘 화면의 '수업 열고 마치기'에서 확인할 수 있습니다.`

### 4. 진행 중인 탐구 활동 띠
- 교사일 때만. `teacherReadiness`를 읽었고 `teacherReadiness.inquiry === false`이면 요청하지 않는다(탐구 활동이 없는 선생님).
- `fetch('/api/inquiry/activities', {cache:'no-store'})`를 읽는다. 배열이 아니거나 실패하면 아무것도 그리지 않는다.
- `status === 'in_progress'`인 활동을 고른다. 지금 고른 학급의 활동을 앞에 놓는다.
- 띠는 받은 초대 띠와 같은 모양(`.coteacher-banner`에 `inquiry-live-banner`를 더한다)으로, `actionCard` 바로 위에 끼워 넣는다.
  - 활동마다 한 줄: `진행 중인 탐구 활동: <제목> · <학급 이름>` + 버튼 `탐구실 열기`.
  - 학급 이름은 `class_name`이 있으면 그것, 없으면 전역 `classes`에서 `class_id`로 찾는다. 못 찾으면 학급 이름을 뺀다.
  - 세 개까지만 보이고, 더 있으면 마지막 줄에 `그 밖에 N개가 더 진행 중이에요.`를 둔다.
- '탐구실 열기': `findTeacherNavTarget('u:inquiry')`로 메뉴 항목을 찾아, `inquiryStartActivityId`에 활동 id를 넣고 `openUtilityPanel('inquiry', 묶음 이름, 항목 이름)`을 부른 뒤 값을 비운다(`openRequestedTeacherView`와 같은 `try … finally`). 메뉴 항목을 못 찾으면 버튼을 그리지 않는다.
- 응답을 받았을 때 화면을 떠났으면 아무것도 하지 않는다. `setInterval`은 쓰지 않는다.
- `TEACHER_URL_VIEWS.inquiry.group`을 `'수업 자료'`로 고친다.

## 테스트
- 고칠 시험:
  - `tests/test_menu_m1.js`, `tests/test_menu_m6.js`: 우리 반 묶음의 키 목록(끝의 `foundation`이 없다).
  - `tests/test_firebase_cloud_ui.js`: 메뉴 시험의 `['foundation','class']`를 뺀다. 'foundation: …' 시험(160~191행 근처)은 `lessonRunSection(mount)`를 부르는 것으로 바꾼다('수업 운영 기록 시작', `lesson-open` 값, '수업 종료', '학생 명단·로그인 열기', 공동 교사·학급 없음이면 요청 0건). 끝난 뒤 `foundation`이 아니라 구역만 다시 그리는지(다시 `lesson-preflight`를 읽는지) 확인한다.
  - `tests/test_z6_coteacher_view.js`: `foundation` 메뉴·표·화면 이름을 기대하는 단언을 새 모습에 맞춘다.
  - `tests/test_teacher_copy_x4.py`: 대상 파일에 `'||statusText(value)'`가 있어야 한다는 단언은 그대로 통과해야 한다(그 코드를 구역 함수로 옮길 때 지우지 않는다). 새 문장도 한 글자열이 120자를 넘지 않게 한다.
  - `tests/run_foundation_browser.js`: 메뉴 '수업 운영 기록'으로 가는 줄을 '오늘' 화면의 카드로 고친다. 실행하지는 않는다.
- 새 시험 `tests/test_menu_m9.js`(node):
  1. 우리 반 묶음에 '수업 운영 기록'이 없다. `render` 표에 `foundation`이 없다.
  2. 교사 '오늘' 화면에 카드 '수업 열고 마치기'가 '지금 처리할 일' 바로 다음에 있다. 학생 역할로 그리면 없다. `lessonRunSection`이 없으면 없다.
  3. `lessonRunSection`(두 판 각각): 학급 없음과 공동 교사는 한 줄 안내와 요청 0건. 주인은 `lesson-preflight`를 읽고 버튼이 있다. 수업을 열면 `lesson-open`이 지금과 같은 값으로 가고 구역만 다시 그려진다(`render`가 불리지 않는다). 응답이 `{}`여도 오류가 없다. 읽기에 실패하면 오류 글만 보인다.
  4. 탐구 띠: 진행 중인 활동 둘과 대기 중 하나 → 띠에 두 줄, 지금 고른 학급의 활동이 먼저. 다섯 개 → 세 줄과 '그 밖에 2개'. `teacherReadiness.inquiry===false`이면 요청하지 않는다. 응답이 `{}`이거나 실패하면 띠가 없다.
  5. '탐구실 열기'를 누르면 `openUtilityPanel('inquiry', …)`이 불릴 때 `inquiryStartActivityId`가 그 활동 id이고, 끝난 뒤 비어 있다.
  6. `setInterval`이 불리지 않는다.
  7. `TEACHER_URL_VIEWS.inquiry.group`이 '수업 자료'다.
- 실행:
  - `node --test tests/test_menu_m9.js tests/test_menu_m6.js tests/test_menu_m4.js tests/test_menu_m2.js tests/test_menu_m1.js tests/test_essay_browser.js tests/test_firebase_cloud_ui.js tests/test_z6_coteacher_view.js tests/test_cross_screen_x3.js tests/test_inquiry_teacher_x5.js tests/test_z1_screen_cleanup.js tests/test_prod_bugfix_ui.js tests/test_utility_shell.js`
  - `python -B -m unittest discover -s tests -p "test_teacher_copy_x4.py"`, `-p "test_essay_foundation.py"`
  - 실행 전에 `tests` 폴더에서 `foundationView`, `수업 운영 기록`, `lesson-preflight`, `lesson-open`을 찾아 이 목록에 없는 관련 시험이 있으면 함께 돌린다.
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다.

## 완료 조건
- 교사 메뉴 '우리 반'에 '수업 운영 기록'이 없다.
- '오늘' 화면의 '수업 열고 마치기'에서 수업 전 점검을 보고, 수업을 열고, 닫을 수 있다(온라인판·교실 PC판 각각 지금과 같은 내용).
- 진행 중인 탐구 활동이 있으면 '오늘' 화면에 띠가 보이고, '탐구실 열기'로 그 활동이 바로 열린다.
- 학생의 수업 카드 입장은 그대로 된다.
- 서버와 학생 화면은 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
