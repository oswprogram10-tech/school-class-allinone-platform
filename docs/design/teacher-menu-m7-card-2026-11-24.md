# 카드 MENU-M7 — 설정 정리: '처음 설정'은 끝내기 전까지만, 알림 설정은 계정 화면 안으로

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M7('3. 통합'의 알림 설정, '4. 다른 기능의 하위로'의 운영 준비). M6까지 들어 있는 작업 브랜치 `task/MENU-M2-M12-sonnet`에서 이어서 한다.
교사 화면만 바꾼다. 서버, 학생·보호자 화면, `notifications.html`은 건드리지 않는다. 앱은 초등 전용이다.

## 목표
- 메뉴 '운영 준비·학교 확인'을 **'처음 설정'**으로 바꾸고, 설정을 끝낸 뒤에는 메뉴에서 뺀다. 끝낸 뒤에는 '계정·데이터·백업' 화면에서 '내 운영 설정'으로 들어간다.
- 메뉴 '알림 설정'을 빼고, '계정·데이터·백업' 화면의 '계정·보안' 구역에 알림 상태와 '알림 설정 열기' 버튼을 둔다.
- 계정 이메일 인증과 알림 이메일을 같은 구역에 나란히 보여 주고, 둘이 어떻게 다른지 한 줄로 알린다.
- 설정 묶음의 메뉴는 (처음 설정) / 계정·데이터·백업 / 화면 맞춤·접근성이 된다.

## 지금 상태 (조사한 사실)
- 운영 준비 화면은 `학생용_프로그램/essay-setup.js`의 `onboardingView` 하나다. 온라인판은 배포 스크립트(`scripts/firebase_prepare.py`)가 문자열을 바꿔 넣고, `cloud-backup-ui.js`가 뒤에 카드를 붙인다.
- 끝냈는지는 전역 `teacherSetup`으로 안다(`essay-setup.js` 3행의 `let teacherSetup=null`). `start()`가 첫 화면을 그리기 전에 `teacher-setup`을 읽어 넣는다.
  - `teacherSetup.completed`: '설정 저장 후 시작'으로 저장했으면 참.
  - `teacherSetup.cloud.data_access_allowed`(온라인만): 학교 확인 세 가지까지 갖춰야 참. 거짓이면 배포 스크립트가 넣은 코드가 `records`를 뺀 모든 화면을 `setup`으로 돌린다. 그래서 `setup` 화면 이름과 화면은 그대로 있어야 한다.
- 계정 화면 `recordsView`(`essay.js`)의 첫 카드 '자료·운영 설정'에 이미 '내 운영 설정 열기' 버튼이 있다(`render('setup')`). 그 아래에 번호 카드 넷(01 계정·보안, 02 자료 내보내기, 03 AI·개인정보, 04 기록·백업)이 있다. 온라인 모듈이 '내 이메일 인증' 카드를 그려 01 머리 바로 아래로 옮긴다.
- 알림 설정 메뉴 항목은 `essay.js`의 `teacherNavGroups`가 온라인일 때 직접 넣는다(`{href:'/notifications.html', …}`). 누르면 앱을 떠나 `notifications.html`로 간다. 그 페이지의 스크립트는 페이지의 고정 id에 묶여 있어 다른 화면에서 다시 쓸 수 없다. 페이지는 학생·보호자도 쓰고, 알림 메일 본문이 이 주소를 링크한다.
- 알림 상태는 `GET /api/essay/notifications/settings`로 읽을 수 있다(화면에서는 `api('notifications/settings')`). 응답에 `push_enabled`, `push_subscription_count`, `email_digest_enabled`, `email_verified`, `email_masked`가 있다.
- 이메일 인증은 두 가지이고 서로 다른 것을 확인한다. 계정 이메일 인증은 로그인 주소가 내 것인지(Firebase), 알림 이메일 인증은 알림 받을 주소가 내 것인지(6자리 번호)를 본다. 알림 주소는 계정 주소와 달라도 된다. 서버에서 둘은 서로의 결과를 모른다.
- 배포 스크립트가 기준 문자열로 쓰는 줄(바꾸면 배포가 멈춘다): `essay.js`의 `async function render(view=currentView) {`, `async function recordsView(parent) {`, `$('workspace').hidden=false; await refresh();`, `essay-setup.js`의 `학교 표시 이름 (선택)`, `policyApproved.checked=savedSetup.policy.approved===true;`, `complete,document:{`, 저장 알림 문구 전체.
- 메뉴 표를 잘라 돌리는 시험이 여럿 있다(`test_menu_m1.js`, `test_menu_m2.js`, `test_cross_screen_x3.js`, `test_z1_screen_cleanup.js`, `test_inquiry_teacher_x5.js`, `test_z6_coteacher_view.js`). 이 시험들에는 `teacherSetup`이 없다.

## 범위
- 고칠 파일:
  - `학생용_프로그램/essay.js`: 메뉴 항목, `TEACHER_NAV_LAYOUT.settings`, `teacherViewMeta`, `TEACHER_HERO_COPY.settings`, `recordsView`, '오늘' 화면의 글자 한 곳
  - `cloud/site/cloud-learning-ui.js` 220행 근처의 안내 문장
  - `학생용_프로그램/essay.css`: 필요하면 알림 상태 줄의 간격만
  - 시험: 아래 '테스트'
- 건드리지 말 것:
  - 위에 적은 배포 스크립트의 기준 문자열과 `scripts/firebase_prepare.py`
  - `essay-setup.js`의 마법사 내용과 저장 동작
  - `cloud/site/notifications.html`, `notifications.js`, `cloud/notifications*.py`
  - `cloud/site/email-verification.*`, `cloud-email-verification-ui.js`가 `recordsView`를 감싸는 방식
  - 서버 코드
  - 학생 메뉴의 알림 설정 항목
  - M2의 잠금 표

## 구현 결정

### 1. 설정을 끝냈는지 판정 `teacherSetupDone()` (`essay.js`)
```js
function teacherSetupDone(){
  const setup = typeof teacherSetup === 'undefined' ? null : teacherSetup;
  if(!setup || setup.completed !== true) return false;
  return !(setup.cloud && setup.cloud.data_access_allowed === false);
}
```
- 모르면(아직 못 읽었거나 읽기에 실패했으면) 끝내지 않은 것으로 본다. 그러면 메뉴에 '처음 설정'이 그대로 보인다(숨기는 쪽으로 틀리지 않는다).
- 온라인에서 저장은 끝냈지만 학교 확인이 남아 자료 접근이 막힌 선생님에게도 '처음 설정'이 보인다.

### 2. 메뉴 (`essay.js`)
- 설정 묶음:
```js
{ id:'settings', label:'설정', items:[
  ...(teacherSetupDone() ? [] : [{view:'setup', label:'처음 설정', description:'학교·개인정보·AI 설정을 한 번 마치기'}]),
  {view:'records', label:'계정·데이터·백업', description:'계정 인증, 알림, AI 연결, 백업'},
  {utility:'settings', label:'화면 맞춤·접근성', description:'글자 크기·고대비·줄 간격 바꾸기'}
]},
```
  - `{href:'/notifications.html', …}` 교사 항목을 지운다. 학생 메뉴의 같은 항목은 그대로 둔다.
- `TEACHER_NAV_LAYOUT.settings`: `['setup','records','u:settings']`.
- `teacherViewMeta.setup`: `['설정','처음 설정']`. 화면 제목을 정하는 곳에서, 설정을 끝냈으면 둘째 값을 `내 운영 설정`으로 쓴다(표는 그대로 두고 읽는 쪽에서 바꾼다).
- `TEACHER_HERO_COPY.settings`: `계정과 알림, AI 연결, 백업을 한곳에서 정해요.`
- '오늘' 화면 설정 창의 글자 `운영 준비`(`settings:[['운영 준비', …]]`)를 `처음 설정`으로 바꾼다. 값('완료' / '이어서 하기')은 그대로다.
- 설정을 저장하면 지금처럼 `render('dashboard')`로 가므로 메뉴가 다시 그려진다. 따로 다시 그리는 코드는 넣지 않는다.

### 3. 계정 화면의 첫 카드 (`recordsView`)
- 지금 있는 '내 운영 설정 열기' 버튼 앞에 상태 한 줄을 둔다.
  - 끝냈으면: `내 운영 설정: 마침` + 버튼 `내 운영 설정 열기`.
  - 끝내지 않았으면: `처음 설정이 아직 남아 있어요.` + 버튼 글자를 `처음 설정 이어서 하기`로.
- 버튼의 동작(`render('setup')`)은 그대로다.

### 4. 계정 화면의 알림 구역 (`recordsView`, 온라인만)
- 위치: '01 계정·보안' 카드 안, 비밀번호·세션 버튼들 다음. 제목(h3) `알림`.
  - 이메일 인증 카드를 01 머리 바로 아래로 옮기는 지금 코드와 그 순서는 건드리지 않는다.
  - 새 구역에 id를 달지 않는다(`tests/test_essay_browser.js`가 id 있는 구역 넷을 정확히 센다).
- `isCloudMode()`가 아니면 그리지 않는다.
- 내용:
  - `api('notifications/settings')`를 읽어 두 줄을 보인다.
    - `푸시 알림: 켜짐` / `푸시 알림: 꺼짐` (`push_enabled`)
    - `이메일 요약: 켜짐 · k•••@example.com` / `이메일 요약: 꺼짐` (`email_digest_enabled`가 참이고 `email_verified`가 참일 때 켜짐, 주소는 `email_masked`)
  - 읽기에 실패하면 두 줄 대신 `알림 상태를 불러오지 못했습니다.`만 보이고 버튼은 그대로 둔다. 화면의 나머지는 영향을 받지 않는다.
  - 버튼 `알림 설정 열기`: `navigateTo('/notifications.html')`(메뉴 항목이 하던 것과 같다).
  - 안내 한 줄(`p.utility-help`): `위의 '내 이메일 인증'은 로그인 주소를 확인하고, 이메일 요약은 알림 받을 주소를 따로 확인합니다. 같은 주소여도 한 번씩 필요합니다.`
- 이 구역을 읽느라 화면 전체가 늦어지지 않게, 구역의 틀과 버튼을 먼저 그리고 상태 두 줄은 읽은 뒤 채운다(기다리지 않는다). 채우는 동안 화면을 떠나면 아무것도 하지 않는다.

### 5. 그 밖의 표기
- `cloud/site/cloud-learning-ui.js` 220행 근처: '백업 설정과 실행 기록은 내 운영 설정에서 확인하세요.' → '백업 설정과 실행 기록은 설정 → 계정·데이터·백업에서 확인하세요.'
- 화면 글자에 메뉴 이름 '운영 준비·학교 확인'이 남은 곳이 있으면 '처음 설정'(끝내기 전) 또는 '내 운영 설정'(끝낸 뒤)으로 맞춘다. `essay-setup.js`의 카드 제목('내 운영 설정', '처음 사용하기 · 교사 개인 운영 설정')은 그대로 둔다.

## 사용자에게 알릴 것 (검수자가 보고한다)
- 계획은 "이메일 인증을 한 번으로 줄인다"였지만, 두 인증은 서로 다른 주소를 확인하고 서버에서 서로의 결과를 모른다. 이 카드에서는 같은 구역에 모으고 차이를 알리는 데까지만 한다.
- 정말 한 번으로 줄이려면 "알림 주소가 로그인 주소와 같고 로그인 주소가 이미 인증됐으면 6자리 번호를 건너뛴다"를 서버에 넣어야 한다. 인증을 다루는 서버 변경이라 사용자가 정한 뒤에 한다.

## 테스트
- 고칠 시험:
  - `tests/test_firebase_cloud_ui.js` 1346행 근처: 설정 묶음에 `setup`·`records`·`settings`가 있다는 단언은 `teacherSetup`이 없는 준비 코드에서 그대로 통과해야 한다. 알림 항목을 기대하는 단언이 있으면 뺀다.
  - `tests/test_menu_m1.js`: 설정 묶음의 키 목록과 이름·설명.
  - `tests/test_essay_browser.js` 2154~2219행 근처: 시작할 때 `setup`으로 보내는 규칙과 계정 화면의 id 구역 넷, 이메일 카드 위치는 그대로 통과해야 한다. 버튼 글자가 바뀐 곳만 맞춘다.
  - `tests/run_browser_35.js` 329행, `tests/run_firebase_preview.js` 226~233행: 메뉴 이름 '운영 준비·학교 확인'을 누르는 줄. 끝내기 전이면 '처음 설정', 끝낸 뒤면 계정 화면의 '내 운영 설정 열기'로 고친다. 그 흐름이 어느 쪽인지 앞뒤를 읽고 정한다. 실행하지는 않는다.
  - `tests/test_cross_screen_x3.js` 72~74행이 `essay.js`에 없어야 한다고 보는 글자를 새로 넣지 않는다.
- 새 시험 `tests/test_menu_m7.js`(node):
  1. `teacherSetupDone()`: `teacherSetup`이 없음 → 거짓, `null` → 거짓, `{completed:false}` → 거짓, `{completed:true}` → 참, `{completed:true, cloud:{data_access_allowed:false}}` → 거짓, `{completed:true, cloud:{data_access_allowed:true}}` → 참.
  2. 메뉴: 끝내지 않았으면 설정 묶음이 처음 설정, 계정·데이터·백업, 화면 맞춤·접근성. 끝냈으면 뒤의 둘만. 어느 경우에도 교사 메뉴에 `/notifications.html` 항목이 없다. 학생 메뉴에는 그대로 있다. 설명이 30자 이하다.
  3. `teacherSetup`이 선언되지 않은 환경에서 `teacherNavGroups()`가 오류 없이 돌고 '처음 설정'이 있다.
  4. 계정 화면 첫 카드: 끝냈으면 '내 운영 설정: 마침'과 버튼 '내 운영 설정 열기', 아니면 남았다는 문장과 '처음 설정 이어서 하기'. 둘 다 누르면 `setup`으로 간다.
  5. 알림 구역(온라인): 응답에 따라 푸시·이메일 요약 줄이 맞게 나온다(켜짐/꺼짐 네 조합 가운데 둘 이상). 주소는 가려진 값만 보인다. 버튼을 누르면 `/notifications.html`로 간다. 읽기에 실패하면 오류 문장과 버튼이 남고 계정 화면의 다른 카드가 그대로 그려진다.
  6. 교실 PC판(`isCloudMode()` 거짓)에서는 알림 구역이 없고 `notifications/settings`를 부르지 않는다.
  7. 배포 스크립트의 기준 문자열 셋(`async function render(view=currentView) {`, `async function recordsView(parent) {`, `$('workspace').hidden=false; await refresh();`)이 `essay.js`에 한 번씩 그대로 있다.
- 실행:
  - `node --test tests/test_menu_m7.js tests/test_menu_m6.js tests/test_menu_m4.js tests/test_menu_m2.js tests/test_menu_m1.js tests/test_essay_browser.js tests/test_firebase_cloud_ui.js tests/test_setup_wizard_y3.js tests/test_backup_ui_y2.js tests/test_cloud_backup_settings_home.js tests/test_email_verification_ui.js tests/test_cross_screen_x3.js tests/test_z1_screen_cleanup.js tests/test_z6_coteacher_view.js tests/test_inquiry_teacher_x5.js tests/test_utility_shell.js tests/test_prod_bugfix_ui.js`
  - `python -B -m unittest discover -s tests -p "test_firebase_build_source.py"` (배포 스크립트의 문자열 바꾸기가 그대로 되는지 본다. 5분쯤 걸린다. 기다린다.)
  - 실행 전에 `tests` 폴더에서 `운영 준비`, `알림 설정`, `notifications.html`, `teacherSetup`을 찾아 이 목록에 없는 관련 시험이 있으면 함께 돌린다.
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다. 화면 확인은 검수자가 한다.

## 완료 조건
- 설정을 끝내지 않은 선생님의 메뉴 '설정'에 '처음 설정'이 맨 위에 있고, 끝낸 선생님에게는 없다.
- 끝낸 선생님은 계정·데이터·백업 화면의 '내 운영 설정 열기'로 같은 화면에 들어간다.
- 교사 메뉴에 '알림 설정' 항목이 없고, 계정 화면의 계정·보안 구역에 알림 상태와 '알림 설정 열기' 버튼이 있다.
- 온라인에서 자료 접근이 막힌 선생님이 `setup` 화면으로 가는 동작은 그대로다.
- 서버, 학생·보호자 화면, `notifications.html`은 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
