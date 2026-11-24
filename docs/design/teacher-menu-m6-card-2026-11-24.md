# 카드 MENU-M6 — 우리 반 정리: 공동 교사와 학생별 처리 기록을 학생 명단 화면으로, 보호자 연결 안내

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M6('4. 다른 기능의 하위로'의 공동 교사·수업 운영 기록, '2. 단계가 열리는 방식'의 보호자 연결). M5까지 들어 있는 작업 브랜치 `task/MENU-M2-M12-sonnet`에서 이어서 한다.
교사 화면만 바꾼다. 학생·보호자 화면과 서버는 건드리지 않는다. 앱은 초등 전용이다.

## 목표
- 메뉴 '공동 교사'를 없애고, 그 기능을 '학생 명단·로그인' 화면의 '학급 관리' 안으로 옮긴다.
- '수업 운영 기록' 화면의 '학생별 처리 근거와 허용 기록'을 학생 명단 화면으로 옮긴다.
- 출결 화면의 '보호자 알림'과 마음 체크인의 '보호자 마음 지원 요약'에, 승인된 보호자 연결이 없을 때 여는 조건 한 줄과 '보호자 연결 열기' 버튼을 둔다.

## 지금 상태 (조사한 사실)
- 공동 교사 화면은 `학생용_프로그램/essay.js`의 `// z6-start` ~ `// z6-end` 사이에 하나뿐이다(온라인판·교실 PC판 공용). `coteacherView`가 차례로 그린다: 안내 카드, 받은 초대(`coteacherReceivedInvites`, 온라인만, 없으면 그리지 않음), 내가 주인인 학급마다 접는 카드(`coteacherClassCard`), 나와 공유된 학급(`coteacherSharedClasses`).
  - 이 안에서 다시 그릴 때 `render('coteachers')`를 네 곳에서 부른다.
  - 서버의 공동 교사 목록(`class-grants`)은 학급 주인만 읽을 수 있다.
- 학생 명단 화면(`classView`, `essay.js`)은 주인일 때 학생 등록 → 학생 목록 → (온라인) 명부 CSV → 새 학급 만들기 → '학급 관리'(접는 카드: 학급 정보 / 이 학급 보관 / 보관된 학급) 순서다. 공동 교사 학급이면 읽기 전용 명단과 안내 글만 그리고 끝난다. 학급을 고르지 않았으면 새 학급 만들기와 보관된 학급만 그린다.
  - 온라인 모듈 둘이 `classView`를 감싼다: `cloud-learning-ui.js`(뒤에 학생 로그인 QR 구역), `cloud-class-academic-ui.js`(맨 앞에 학년 정보 카드). 원래 함수를 먼저 부르므로 원래 함수 안의 순서만 바꾸면 된다.
  - 명단 화면에는 지금 공동 교사 화면으로 가는 버튼이 없다. 공동 학급일 때 "우리 반 → 공동 교사에서 확인하세요"라는 글만 있다.
- 수업 운영 기록 화면(`foundationView`)은 두 벌이다: 교실 PC판 `학생용_프로그램/essay-foundation.js`, 온라인판 `cloud/site/cloud-learning-ui.js`(446행 근처, 통째로 덮어쓴다). 구역은 공동 교사 안내(버튼 '공동 교사 화면 열기'), 학생별 처리 근거와 허용 기록, 수업 전 점검, 수업 마무리다. 구역끼리 변수를 나눠 쓰지 않는다.
  - '학생별 처리 근거와 허용 기록'은 학생별 개인정보 처리 근거 확인 기록이다(외부 AI·사진·음성·동료 공유). `processing-permissions`로 읽고 `processing-save`로 저장한 뒤 `render('foundation')`으로 다시 그린다. 화면은 학급 주인에게만 보여 준다.
- 출결 화면(`cloud/site/cloud-attendance-teacher-ui.js`, 온라인만, 학급 주인 전용)의 '보호자 알림' 카드는 보호자가 **보낸** 결석·지각·조퇴를 받는 칸이다. 연결이 없으면 '지금 확인할 보호자 알림이 없습니다.'만 보인다.
- 마음 체크인(`cloud/site/cloud-wellbeing-ui.js`)의 `renderGuardian`은 승인된 연결이 없으면 '승인된 보호자 연결이 있어야 마음 지원 요약을 공유할 수 있습니다.'를 보이고 끝난다. 보호자 연결 화면으로 가는 버튼은 없다.
- 승인된 연결은 이미 있는 읽기 `guardian/links?class_id=`로 알 수 있다(배열, `status==='active'`). 학급 주인만 읽을 수 있다. 마음 체크인은 이미 이 읽기를 쓴다.
- 교실 PC판에는 보호자 연결·출결·마음 체크인이 없다.
- `scripts/firebase_prepare.py`가 `essay.js`의 `async function render(view=currentView) {` 줄을 기준 문자열로 쓴다. 이 줄은 바꾸지 않는다.

## 범위
- 고칠 파일:
  - `학생용_프로그램/essay.js`: 공동 교사 블록(z6), `classView`, 메뉴 항목·`TEACHER_NAV_LAYOUT.class`·`teacherViewMeta`·`TEACHER_HERO_COPY.class`, `render()`의 화면 이름 표, 대시보드의 받은 초대 띠
  - `학생용_프로그램/essay-foundation.js`, `cloud/site/cloud-learning-ui.js`: 수업 운영 기록 화면에서 두 구역을 떼어 내기
  - `cloud/site/cloud-attendance-teacher-ui.js`, `cloud/site/cloud-wellbeing-ui.js`: 보호자 연결 안내
  - `cloud/site/cloud-backup-ui.js` 42행 근처: 옛 메뉴 이름
  - `학생용_프로그램/essay.css`: 필요하면 '학급 관리' 안 공동 교사 구역의 간격만
  - 시험: 아래 '테스트'
- 건드리지 말 것:
  - 서버 코드와 권한 검사
  - 공동 교사 초대·권한 폼(`drawCoteacherForm`)의 칸 이름·버튼 글자·보내는 값
  - 처리 기록 폼의 칸 이름·버튼 글자·보내는 값
  - 수업 전 점검과 수업 마무리 구역(M9 몫). 메뉴 '수업 운영 기록'도 M9까지 남긴다.
  - `classView`를 감싸는 두 온라인 모듈, `tests/test_student_qr_stage.js`가 기준으로 쓰는 `  const baseClassView = classView;` 줄
  - 학생·보호자 화면
  - M2의 잠금 표(`TEACHER_NAV_NEEDS` 등)

## 구현 결정

### 1. 메뉴와 화면 이름 (`essay.js`)
- 우리 반 묶음에서 `{view:'coteachers', …}` 항목을 지운다.
- `{view:'foundation', …}`의 설명을 `수업 전 점검과 수업 마무리 기록`으로 바꾼다. 이름은 그대로다.
- `TEACHER_NAV_LAYOUT.class`: `['classes','u:seating','u:guardian-sharing','u:attendance','u:wellbeing','u:points','u:class-showcase','foundation']`.
- `teacherViewMeta.coteachers`: `['우리 반','학생 명단·로그인']`.
- `TEACHER_HERO_COPY.class`: `학생 명단과 접속 코드, 보호자 연결, 출결과 마음 체크인을 관리해요.`
- `render()`의 화면 이름 표에서 `coteachers`: `parent => { classManageRequest = 'coteachers'; return classView(parent); }`. `classView`는 **이름으로** 부른다(온라인 모듈이 전역을 다시 지정한다).
- `teacher-work-view`를 붙이는 화면 목록은 그대로 둔다(`coteachers`가 남아 있어도 된다).

### 2. 한 번 쓰고 지우는 요청 `classManageRequest`
- `essay.js`의 모듈 변수(처음 값 `null`). 값은 `'coteachers'` 또는 `'processing'`.
- `classView`가 시작할 때 읽고 바로 `null`로 되돌린다.
- `openClassManage(what)`: 값을 넣고 `render('classes')`를 부른다.
- `'coteachers'`이면 '학급 관리'를 펼치고 공동 교사 구역이 보이게 한다(`scrollIntoView?.({block:'start'})`). `'processing'`이면 처리 기록 접는 카드를 펼치고 보이게 한다.

### 3. 공동 교사 블록 고치기 (`essay.js` z6 구역)
- `coteacherClassCard(parent, room, open)`를 `coteacherClassBody(host, room)`로 바꾼다. 접는 카드를 만들지 않고, 받은 `host`에 지금의 내용(공동 교사 줄, '공동 교사 초대' 버튼, 폼 자리)을 그린다. 내용과 서버 동작은 그대로다.
- `coteacherView`를 지운다. '내 학급의 공동 교사' 제목(h2)도 없어진다.
- 다시 그리는 곳:
  - 초대 수락·거절 뒤(`coteacherReceivedInvites`): `render('classes')`.
  - 초대 취소·권한 철회 뒤, 폼 저장 뒤: `openClassManage('coteachers')`.
- `coteacherSharedClasses(parent)`는 공유받은 학급이 없으면 아무것도 그리지 않게 한다(빈 카드를 남기지 않는다).
- 대시보드의 받은 초대 띠 버튼 '확인하기': `render('classes')`.

### 4. 학생 명단 화면 (`classView`)
- **받은 초대**: 화면 맨 처음에 `await coteacherReceivedInvites(parent)`를 부른다. 세 경우(학급 없음, 공동 학급, 내 학급) 모두에서 부른다. 받은 초대가 없거나 교실 PC판이면 아무것도 그리지 않는다(지금 함수가 그렇게 한다).
- **'학급 관리' 안 공동 교사 구역**: `classManageCard`에서 '학급 정보' 다음, '이 학급 보관' 앞에 구역(`div.class-manage-section`)을 하나 넣는다.
  - 제목(h3) `공동 교사`.
  - 안내 글: 지금 `coteacherView`가 쓰던 두 문장(온라인판·교실 PC판 각각)을 그대로 쓴다.
  - 내용: `coteacherClassBody(구역, room)`.
  - 내용은 '학급 관리'가 처음 펼쳐질 때 읽는다(아래 6번의 `lazyFold`). `classManageRequest==='coteachers'`이면 처음부터 펼쳐서 바로 읽는다.
- **학생별 처리 근거와 허용 기록**: 내 학급일 때, 학생 목록(온라인은 명부 CSV) 다음, '새 학급 만들기' 앞에 접는 카드 `foldCard(parent,'학생별 처리 근거와 허용 기록',false)`를 둔다.
  - 내용은 `processingPermissionsSection(접는 카드)`(5번)가 그린다. 처음 펼쳐질 때 읽는다. `classManageRequest==='processing'`이면 처음부터 펼친다.
  - `typeof processingPermissionsSection==='function'`이 아니면 이 카드를 그리지 않는다.
  - 읽다가 실패하면 그 카드 안에만 오류 글(`p.error`)을 보이고 화면의 나머지는 그대로 둔다.
- **나와 공유된 학급**: 세 경우 모두 화면 끝에 `coteacherSharedClasses(parent)`를 부른다(공유받은 학급이 있을 때만 카드가 생긴다).
- **공동 학급일 때의 안내 글**: `학생 계정과 명부 변경은 대표 교사가 관리합니다. 내 권한은 아래 '나와 공유된 학급'에서 확인하세요.`
- 시험이 `classView` 원본만 잘라 돌리는 경우가 있다(`tests/test_z2_class_manage.js`). `classView`가 새로 부르는 바깥 함수(`coteacherReceivedInvites`, `coteacherClassBody`, `coteacherSharedClasses`, `lazyFold`)는 그 시험의 준비 코드에 흉내 함수로 넣는다. `classView` 안에서 `typeof`로 피하지 않는다(처리 기록 함수만 예외다. 그 함수는 다른 파일에 있다).

### 5. 처리 기록 구역을 함수로 떼기
- 교실 PC판 `essay-foundation.js`: `foundationView` 안의 '학생별 처리 근거와 허용 기록' 카드를 전역 함수 `async function processingPermissionsSection(host)`로 뺀다. 카드를 새로 만들지 않고 받은 `host`에 내용만 그린다(제목은 접는 카드가 이미 보여 준다). 학급은 전역 `classId`를 쓴다.
- 온라인판 `cloud-learning-ui.js`: 같은 이름에 온라인판 내용을 넣는다(`foundationView`를 덮어쓰는 것과 같은 방식). 학생이 0명이면 저장 버튼을 못 누르게 하는 것도 그대로 옮긴다.
- 저장한 뒤: `render('foundation')` 대신 `openClassManage('processing')`.
- 두 `foundationView`에서 뺄 것: '공동 교사' 구역(안내와 '공동 교사 화면 열기' 버튼), '학생별 처리 근거와 허용 기록' 구역.
- 그 자리에 한 줄 안내와 버튼을 둔다: "공동 교사와 학생별 처리 기록은 우리 반 → 학생 명단·로그인으로 옮겼습니다." + 버튼 `공동 교사·처리 기록 열기`(`openClassManage('coteachers')`).
- 수업 전 점검·수업 마무리 구역과 그 안의 `render('foundation')`은 그대로 둔다.
- 주인이 아닐 때 보이는 '공동 학급 권한' 카드는 그대로 둔다.

### 6. 처음 펼칠 때 읽기 `lazyFold(details, load)`
- `essay.js`에 둔다. `details`가 이미 펼쳐져 있으면 바로 `load()`를 부르고, 아니면 처음 펼쳐질 때(`toggle` 이벤트) 한 번만 부른다.
- `load()`가 실패하면 `details` 안에 오류 글(`p.error`)을 보인다. 다시 펼쳐도 다시 읽지 않는다(화면을 다시 그리면 다시 읽는다).
- 돌려주는 값: 바로 읽었으면 그 약속, 아니면 끝난 약속. `classView`는 바로 읽는 경우에만 기다린다.

### 7. 보호자 연결 안내
- `essay.js`에 도움 함수 `guardianLinkPointer(host, message)`를 둔다.
  - `host`에 `message` 한 줄(`p.utility-help`)을 붙인다.
  - `findTeacherNavTarget('u:guardian-sharing')`으로 메뉴 항목을 찾으면 버튼 `보호자 연결 열기`를 붙인다. 누르면 `openTeacherItem(item, group)`. 항목이 없으면 버튼을 붙이지 않는다.
- **출결 화면**(`cloud-attendance-teacher-ui.js`의 `renderAttendance`):
  - `loadNotices()`와 함께 `guardian/links?class_id=`를 한 번 읽는다. 배열이 아니거나 실패하면 '모름'으로 둔다.
  - 확인할 알림이 없고(지금 '지금 확인할 보호자 알림이 없습니다.'가 나오는 경우), 연결을 읽었고, 승인된 연결(`status==='active'`)이 하나도 없으면: 그 문장 대신 `guardianLinkPointer(noticeList, '승인된 보호자 연결이 있으면 보호자가 결석·지각·조퇴를 여기로 알릴 수 있어요.')`.
  - 알림이 하나라도 있으면 지금처럼 알림을 보여 준다. '모름'이면 지금 문장을 그대로 보여 준다.
  - 학생 줄의 배지, '확인'·'출결에 반영' 동작은 바꾸지 않는다.
- **마음 체크인**(`cloud-wellbeing-ui.js`의 `renderGuardian`):
  - 승인된 연결이 없을 때의 문장을 `guardianLinkPointer(구역, '승인된 보호자 연결이 있어야 마음 지원 요약을 공유할 수 있습니다.')`로 바꾼다(문장은 같고 버튼이 생긴다). 지금 그 문장에 붙은 클래스(`wb-empty`)는 유지한다.
  - 연결을 읽지 못했을 때의 문장은 그대로 둔다.
- 두 모듈에서 `guardianLinkPointer`가 없으면(있을 수 없지만) 지금 문장을 그대로 쓴다.

### 8. 그 밖의 표기
- `cloud/site/cloud-backup-ui.js` 42행 근처: '우리 반 → 공동 교사·수업 기록' → '우리 반 → 수업 운영 기록'.
- `essay-foundation.js`·`cloud-learning-ui.js`의 '우리 반 → 공동 교사 화면에서 관리합니다.' 문장은 5번에서 구역과 함께 없어진다.
- `cloud-learning-ui.js`의 '수업 카드·공동 교사·처리 기록 관리는 대표 교사 화면에서 확인하세요.'는 그대로 둔다.

### 9. 모양 (`essay.css`)
- 공동 교사 줄의 규칙(`.coteacher-*`)은 부모에 기대지 않으므로 그대로 쓴다.
- '학급 관리' 안에서 간격이 어색하면 `.class-manage-section .coteacher-class` 정도만 더한다. 파일 끝(`/* Z6:` 아래)에는 `#hex`, `rgb()`, `hsl()`을 쓸 수 없다. `--tg-*` 토큰만 쓴다.

## 테스트
- 고칠 시험:
  - `tests/test_z6_coteacher_view.js`: 메뉴 항목·`TEACHER_NAV_LAYOUT`·`teacherViewMeta`·`render` 표 단언을 새 모습에 맞춘다. `coteacherView`를 그리던 시험은 `coteacherClassBody(host, room)`, `coteacherReceivedInvites`, `coteacherSharedClasses`를 직접 부르는 것으로 바꾼다(수락 뒤 `classes`로, 저장·철회 뒤 `classes`로 다시 그리고 요청 값이 `'coteachers'`인지). 수업 운영 기록에 '공동 교사 화면 열기'가 있다는 단언은 새 안내 버튼으로 바꾼다. 색 검사는 그대로 통과해야 한다.
  - `tests/test_z2_class_manage.js`: 준비 코드에 흉내 함수를 넣는다. 학급 관리 안 버튼 목록에 공동 교사 구역이 더해진 것, 마지막 카드가 무엇인지(공유받은 학급이 없으면 '학급 관리')를 맞춘다. 공동 학급이면 '학급 관리'가 없고 `class-grants`·`archived-classes` 요청이 없음을 확인한다.
  - `tests/test_menu_m1.js` 56행 근처: 우리 반 묶음의 키 목록.
  - `tests/test_firebase_cloud_ui.js`: 'foundation: …' 시험(160~191행 근처)을 새 안내 버튼과 남은 구역에 맞춘다. 처리 기록 저장 확인은 `processingPermissionsSection`을 직접 부르는 것으로 옮긴다. 메뉴 시험(1334행 근처)에서 `['coteachers','class']`를 뺀다. 마음 체크인 시험(1055행 근처)은 그대로 통과해야 한다.
  - `tests/test_z7_guardian_school_life.js`: 출결 화면이 `guardian/links`를 더 읽는다. 준비 코드가 모르는 주소에 `{}`를 돌려주므로 '모름'으로 처리돼 지금 단언이 그대로 통과해야 한다.
  - `tests/run_foundation_browser.js`, `tests/capture_z6.js`, `tests/capture_z2.js`: 메뉴 '공동 교사'로 가는 줄을 학생 명단 화면의 '학급 관리'로 고친다. 실행하지는 않는다.
- 새 시험 `tests/test_menu_m6.js`(node):
  1. 우리 반 묶음이 학생 명단·로그인, 자리 배치, 보호자 연결·주간 공유, 출결 참고, 마음 체크인·지원, 우리 반 상점, 학급 작품 전시실, 수업 운영 기록 순서다(모듈이 넣는 항목은 흉내로 넣는다). '공동 교사' 항목이 없다. 설명이 30자 이하다.
  2. `render` 표의 `coteachers`가 `classView`를 이름으로 부르고 요청 값을 `'coteachers'`로 둔다(전역 `classView`를 가짜로 바꿔 확인).
  3. 내 학급: '학급 관리' 안에 제목 '공동 교사' 구역이 '학급 정보' 다음에 있다. 접힌 동안에는 `class-grants`를 읽지 않고, 펼치면 한 번 읽는다. `openClassManage('coteachers')` 뒤에는 처음부터 펼쳐져 있고 읽는다. 그 뒤 `render('classes')`는 다시 접힌 상태다(한 번 쓰고 지움).
  4. 처리 기록 접는 카드가 학생 목록 다음, '새 학급 만들기' 앞에 있다. 접힌 동안에는 `processing-permissions`를 읽지 않는다. 저장하면 `processing-save`가 지금과 같은 값으로 가고 요청 값이 `'processing'`인 채 `classes`로 다시 그린다. 함수가 없으면 카드가 없다.
  5. 공동 학급: 안내 글이 새 문장이고 '나와 공유된 학급' 카드가 있다. 학급 없음: 받은 초대가 있으면 카드가 맨 위에 있다.
  6. `lazyFold`: 닫힌 것은 `toggle` 뒤 한 번만, 열린 것은 바로 읽는다. 실패하면 오류 글이 보인다.
  7. `guardianLinkPointer`: 메뉴에 보호자 연결 항목이 있으면 버튼이 있고 누르면 그 항목을 연다. 없으면 글만 있다.
  8. 출결: 알림이 없고 승인된 연결이 없으면 새 안내와 버튼이 보인다. 승인된 연결이 있으면 지금 문장이다. 연결 읽기가 실패하면 지금 문장이다. 알림이 있으면 연결과 무관하게 알림이 보인다.
  9. 마음 체크인: 승인된 연결이 없으면 문장과 '보호자 연결 열기' 버튼이 보인다.
- 실행:
  - `node --test tests/test_menu_m6.js tests/test_z6_coteacher_view.js tests/test_z2_class_manage.js tests/test_menu_m4.js tests/test_menu_m2.js tests/test_menu_m1.js tests/test_firebase_cloud_ui.js tests/test_z7_guardian_school_life.js tests/test_essay_browser.js tests/test_class_academic_ui.js tests/test_student_qr_stage.js tests/test_z1_screen_cleanup.js tests/test_z3_observation_form.js tests/test_prod_bugfix_ui.js tests/test_cross_screen_x3.js tests/test_utility_shell.js tests/test_app_dialog.js`
  - `python -B -m unittest discover -s tests -p "test_firebase_wellbeing.py"` (화면 원본의 글자를 보는 단언이 있다)
  - 실행 전에 `tests` 폴더에서 `coteacher`, `foundationView`, `공동 교사`, `수업 운영 기록`, `processing-permissions`, `보호자 알림`을 찾아 이 목록에 없는 관련 시험이 있으면 함께 돌린다.
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다. 화면 확인은 검수자가 한다.

## 완료 조건
- 교사 메뉴 '우리 반'에 '공동 교사' 항목이 없다.
- 학생 명단 화면의 '학급 관리'를 펼치면 그 학급의 공동 교사를 보고 초대·권한 바꾸기·철회를 할 수 있다. 저장한 뒤에도 '학급 관리'가 펼쳐진 채 그 구역이 보인다.
- 받은 초대는 학생 명단 화면 맨 위에, 나와 공유된 학급은 화면 끝에 보인다(공동 교사에게도).
- 학생별 처리 근거와 허용 기록을 학생 명단 화면에서 보고 저장할 수 있다. 수업 운영 기록 화면에는 수업 전 점검과 수업 마무리만 남고, 옮긴 곳으로 가는 버튼이 있다.
- 옛 화면 이름 `coteachers`로 들어와도 학생 명단 화면의 공동 교사 구역이 열린다.
- 출결과 마음 체크인에서 승인된 보호자 연결이 없으면 안내와 '보호자 연결 열기' 버튼이 보인다.
- 학생·보호자 화면과 서버는 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
