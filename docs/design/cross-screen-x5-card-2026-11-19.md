# 카드 X5 — 함께 탐구실·익명 투표를 교사 앱 안으로

계획: `docs/design/cross-screen-ui-plan-2026-11-18.md`의 "카드 X5". X1~X4가 합쳐진 `task/X-int` 위에서 한다.
앱은 초등 전용이다. 게임 파일은 건드리지 않는다.

## 나눔 (같은 브랜치 `task/X5-sonnet`에 순서대로)
- **X5a 함께 탐구실**
  - 교사 쪽 `교사용_프로그램/inquiry.js`·`inquiry.css`·`inquiry.html`
  - 번들 목록 `서버/essay_bundle_manifest.py`
  - `학생용_프로그램/essay.js`(메뉴·시작 주소 처리)와 `essay.css`
- **X5b 익명 투표·룰렛**
  - 새 `cloud/site/cloud-vote-ui.js`
  - `cloud/site/vote.html`·`cloud-vote.js`
  - `scripts/firebase_prepare.py`(모듈 목록)
  - essay.js 메뉴 항목

## 건드리지 말 것
- 학생 쪽 탐구실: `학생용_프로그램/inquiry.*`, 학생 essay 화면의 `navigateTo('inquiry.html?activity_id=…')`. 학생 쪽 inquiry.html을 가리키며 지금처럼 동작해야 한다.
- 교실 서버(LAN)의 투표: Express/Socket.IO `교사용_프로그램/vote/`. 참고만 하고 바꾸지 않는다.
- 서버 API(`cloud/*.py`, `서버/*` 라우트). 화면만 옮긴다.
- 게임 파일

## X5a 구현 결정 — 함께 탐구실

1. **inquiry.js를 띄울 수 있는 화면으로**
   - 지금은 IIFE가 `DOMContentLoaded`에서 `init()`을 부르고, inquiry.html의 DOM(id)을 직접 찾는다.
   - 이것을 `window.ThinkGrowInquiryTeacher = { mount(root, {activityId}), unmount() }`로 바꾼다. 자동 시작(`DOMContentLoaded`)은 지운다.
   - `mount`는 지금 inquiry.html `<main>` 안의 `activitiesSection`·`workspaceSection` 마크업을 JS 템플릿으로 `root`에 그린다.
     - `authSection`(자체 로그인 폼)과 페이지 머리글은 만들지 않는다. 교사 앱이 이미 로그인 상태다.
     - 마크업은 DOM API로 만든다. 사용자 값이 들어가는 곳은 textContent를 쓰고 innerHTML을 쓰지 않는다. 정적 템플릿 문자열은 innerHTML이어도 된다.
   - 템플릿 안의 id는 모두 `inq-` 접두를 붙여 교사 앱 id(`notice`, `identity`, `logout` 등)와 겹치지 않게 한다. 안에서 쓰는 `$`는 `id => root.querySelector('#inq-' + id)` 꼴로 root 안에서만 찾는다.
   - 안내 메시지는 교사 앱 전역 `notice()`/`showError()`를 쓴다.
   - `unmount`는 폴링 타이머(`pollInterval`)와 붙인 리스너를 모두 정리한다.
2. **교사 앱에 넣기**
   - `서버/essay_bundle_manifest.py`의 `TEACHER_ONLY`에서 `qrcode.min.js` 뒤에 `"교사용_프로그램/inquiry.js"`를 넣는다. LAN 서버와 온라인 빌드가 같은 목록을 쓴다.
   - firebase_prepare가 inquiry.js의 PDF 경로를 바꾸는 치환(`pdfFrame.src = …`)이 계속 맞는지 확인한다. 치환 대상 문자열이 바뀌면 치환 코드도 함께 고친다.
   - essay.js 메뉴의 `{href:'inquiry.html', label:'함께 탐구실', …}`를 `{utility:'inquiry', label:'함께 탐구실', description:'모둠 탐구 활동'}`로 바꾼다. 교사 메뉴(`teacherNavGroups`)만 바꾸고, 학생 메뉴 항목은 그대로 둔다.
   - `TEACHER_NAV_LAYOUT.live`의 `'inquiry.html'`은 `'u:inquiry'`로 바꾼다. 아이콘 표(`'inquiry.html':['wide','search','purple']`)도 교사 쪽 키에 맞게 `'u:inquiry'`를 더한다. 학생용 키는 남긴다.
   - essay.js의 `openUtilityPanel`에 `kind === 'inquiry'`를 더한다.
     - `mountUtilityShell(group, label, {className:'inquiry-view'})` 뒤에 `ThinkGrowInquiryTeacher.mount(content, {activityId})`를 부른다.
     - 정리는 `cleanup`에 `unmount`를 감싼다.
     - 학급이 바뀌면 `watchClassChange(content, () => openUtilityPanel('inquiry', group, label))`로 다시 연다.
   - 학급은 전역 `classId`를 쓴다. 지금 화면의 "모든 학급" 보기가 꼭 필요하면, 화면 안의 "모든 학급 보기" 체크칸으로 남긴다. 기본은 꺼짐이다.
3. **옛 주소**
   - `교사용_프로그램/inquiry.html`은 작은 이동 페이지로 바꾼다.
   - `location.replace('essay.html?view=inquiry' + (activity_id ? '&activity_id=' + encodeURIComponent(activity_id) : ''))`. activity_id는 `[A-Za-z0-9_-]`만 허용한다.
   - essay.js는 교사 로그인 뒤 첫 화면을 고를 때 `?view=inquiry`를 읽어 그 화면을 연다(activity_id가 있으면 그 활동을 연다). 처리한 뒤 `history.replaceState`로 주소에서 지운다. 이 처리는 작은 함수 하나로 두고, 모르는 view 값은 무시한다.
4. **CSS**
   - `inquiry.css`의 규칙을 `.inquiry-view` 아래로 범위를 좁혀 essay.css 끝에 옮긴다. `.card`, `.chip`, `.grid` 같은 이름이 교사 앱과 겹치므로 범위 없는 규칙을 남기지 않는다.
   - 고정 색은 모두 `--tg-*` 토큰으로 바꾼다. inquiry.js의 인라인 `style.background = '#…'` 등도 클래스와 토큰으로 바꾼다.
   - `inquiry.css` 파일은 이동 페이지만 남으면 필요 없으니 지운다. 다른 곳(학생 쪽, 시험)이 참조하면 남기고 보고한다.
5. **아이콘만 있는 버튼**(✏️ 📋 🗑️ 등)에 글자를 붙인다. 예: "수정", "복사본 만들기", "삭제". 제목·버튼 맨 앞 이모지는 뺀다(X4 규칙).
6. **LAN 확인(중요)**
   - 교실 서버에서도 교사 앱 로그인 세션으로 `/api/inquiry/*`가 열리는지 확인한다. `tests/device_server.py` 합성 교사로 로그인 → 함께 탐구실 열기 → 활동 목록 요청이 200인지 본다.
   - 안 열리면 거기서 멈추고 보고한다. 우회 인증을 만들지 않는다.

## X5b 구현 결정 — 익명 투표·룰렛 (온라인 전용)

1. 새 `cloud/site/cloud-vote-ui.js`
   - 다른 cloud 모듈처럼 `openUtilityPanel`을 감싸 `kind === 'vote'`를 연다.
     - `leaveCurrentView` → `mountUtilityShell(group, label, {className:'vote-view'})` → 그리기 → `watchClassChange`
   - 학급은 전역 `classId`. 자체 학급 select는 없다.
   - 기능(지금 `cloud-vote.js` 교사 부분과 같음):
     - 투표 만들기(제목·설명·선택지 2~20개·여러 개 선택)
     - 참여 코드·QR(`QRCode`가 번들에 있음)
     - 결과 공개 전환·투표 종료·다시 열기·참여 코드 바꾸기
     - 10초 새로고침(화면을 떠나면 멈춤)
     - 룰렛
   - API 경로는 그대로 쓴다: `/api/vote/poll`, `create`, `toggle-results`, `close`, `reopen`, `refresh-code`, `roulette-spin`.
   - 교사 앱 전역 `api()`가 같은 경로를 부를 수 있는지 확인하고, 안 되면 모듈 안 fetch를 쓴다.
   - 모듈 IIFE 안에 넣어 전역 이름(`api`, `button`, `input`)과 겹치지 않게 한다.
   - `scripts/firebase_prepare.py`의 cloud 모듈 목록에 넣는다. 게임 링크와 같은 조건(`THINK_GROW_CLOUD_GAME_LINKS`)이 지금 메뉴에 걸려 있으니, 메뉴 노출 조건은 지금과 같게 둔다.
2. **룰렛 판**
   - 서버 `roulette-spin` 결과(`winner.id`)를 받은 **뒤에** 판을 돌린다. 결과는 서버가 정하고, 화면은 그 칸에 멈추기만 한다.
   - SVG 원판에 선택지 수만큼 같은 크기의 칸을 그린다. 칸 이름은 textContent로 넣는다. 색은 토큰을 돌려 쓴다(`--tg-accent`, `--chart-*`, `--tg-surface-2` 등). 위쪽 고정 바늘을 둔다.
   - 순수 함수 `rouletteTargetAngle(optionIds, winnerId, turns)`를 둔다. 바늘 아래에 winner 칸 가운데가 오도록 최종 회전 각을 돌려준다. `transition: transform 3.5s cubic-bezier(.17,.67,.21,1)`.
   - `prefers-reduced-motion: reduce`면 애니메이션 없이 바로 최종 각과 결과 글을 보인다.
   - 멈춘 뒤 "결과: ○○"를 큰 글자와 `aria-live="polite"`로 알린다.
   - 내부망 `교사용_프로그램/vote/public/roulette.js`는 참고만 한다. 복사하지 않는다.
3. **메뉴와 옛 주소**
   - 같은 메뉴 항목이 교실 서버(LAN)에서도 보이고, LAN에서는 `vote.html`이 `서버/vote_gateway.py`를 거쳐 교실 서버 투표로 간다. 그러므로 **온라인에서 모듈이 실려 있을 때만** 바꾼다.
     - 예: `...(isCloudMode() && window.ThinkGrowVoteUi ? {utility:'vote'} : {href:'vote.html'})`
     - 모듈은 실릴 때 `window.ThinkGrowVoteUi = {rouletteTargetAngle}`처럼 표시를 남긴다(시험에서도 이 함수를 쓴다).
     - LAN의 메뉴·`교사용_프로그램/vote.html`·vote_gateway는 그대로 둔다.
   - 메뉴의 id `cloud-vote-link`·글자 '익명 투표·룰렛'·`TEACHER_NAV_LAYOUT`의 `'#cloud-vote-link'` 자리는 유지된다. utility 항목에서도 id로 자리를 찾는지 확인하고, 안 되면 배치 키를 `'u:vote'`로 더한다.
   - `cloud/site/vote.html`과 `cloud-vote.js`는 **학생 참여 페이지로 남긴다**(코드·QR로 들어오는 경로).
     - 교사 세션이고 참여 코드가 없으면 `/교사용_프로그램/essay.html?view=vote`로 보낸다. X5a의 `?view=` 처리에 `vote`를 더한다. 온라인에서만 열리고, 모듈이 없으면 무시한다.
     - cloud-vote.js에서 교사용 코드는 지운다. 학생 참여 부분은 그대로 둔다.
4. 학생 참여 페이지의 QR 주소 모양(`/vote.html#class_id=…&code=…`)은 바꾸지 않는다.

## 테스트
- X5a
  - node 시험:
    - `ThinkGrowInquiryTeacher.mount`가 root 안에만 그리고, id에 `inq-` 접두가 있다.
    - `unmount`가 타이머를 지운다.
    - `?view=inquiry&activity_id=` 처리 함수: 허용 문자만 통과, 모르는 view는 무시.
  - 기존 시험을 새 구조에 맞춘다: `test_inquiry_workflow.py`, `test_jigsaw_inquiry.py`, `test_firebase_inquiry.py`, `test_student_inquiry_home.js`, `test_inquiry_student_entry.js`, `test_essay_assets.py`, `test_build_patch_anchors.py`, `test_firebase_foundation.py`. 지우거나 건너뛰게 하지 않는다.
  - 화면 확인: device_server(LAN) 합성 교사로 교사 앱 → 함께 탐구실을 열어 활동 목록이 나오는 스크린샷 1280·390.
- X5b
  - node 시험:
    - `rouletteTargetAngle`이 2~20칸 모두에서 winner 칸 가운데를 바늘 아래에 둔다(경계값 포함).
    - reduced-motion이면 transition 없이 끝난다.
    - 모듈이 `mountUtilityShell`·`watchClassChange`를 쓴다.
  - `tests/test_utility_modules_x2.py`의 검사 목록에 `cloud-vote-ui.js`를 더한다: 고정 색 0, 자체 section·labelled 없음.
  - `test_vote_service.py`, `test_firebase_foundation.py`(모듈 목록) 통과
  - 화면 확인: `tests/capture_cross_screen_x2.js` 방식(합성 api)으로 투표 화면과 룰렛 멈춘 뒤 스크린샷
- 공통: `node --test tests/test_essay_browser.js tests/test_firebase_cloud_ui.js tests/test_utility_shell.js`, `python -B -m unittest discover -s tests -p "test_teacher_copy_x4.py"`

## 완료 조건
- 두 화면이 위쪽 메뉴·학급 선택을 유지한 채 교사 앱 안에서 열린다.
- 옛 주소(`inquiry.html?activity_id=`, 교사의 `vote.html`)로 들어와도 교사 앱의 그 화면이 열린다. 학생 참여 경로는 그대로다.
- 룰렛이 서버 결과와 같은 칸에 멈춘다(시험).
- LAN에서 함께 탐구실이 열린다(확인 결과 보고).
