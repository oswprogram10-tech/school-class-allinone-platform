# UI-PLT-12 교사·학생 앱 공통 화면 안 확인 창 + essay.js 바꾸기

## 목표
교사·학생 앱(`학생용_프로그램/essay.js` 등)은 삭제·정지·제출 같은 중요한 동작 앞에서 브라우저 기본 창 `confirm`/`alert`/`prompt`를 띄운다. 기본 창은 다른 화면과 모양이 다르고, 앱 안 브라우저(웹뷰)에서는 막히거나 화면 전체를 멈출 수 있다. UI-PLT-11에서 마켓은 화면 안 창으로 바꿨다(`cloud/site/market-confirm.js`). 이 카드는 교사·학생 앱이 함께 쓰는 같은 방식의 창을 만들고, `essay.js`의 20곳을 바꾼다. 나머지 파일은 UI-PLT-13·14가 바꾼다.

**`codex/app-converter-release-20261104`에서 갈라진다.**

먼저 읽을 것: `docs/design/design-system.md`, `.mece/cells/UI-PLT-11/TASK.md`, `cloud/site/market-confirm.js`, `tests/test_marketplace_ui.js`의 확인 창 시험 두 개.

## 구현 결정

1. **새 파일 `학생용_프로그램/app-dialog.js`.**
   - `cloud/site/market-confirm.js`와 같은 동작을 한다(확인 → `true`, 취소·Esc·닫힘 → `false`, `alertOnly`, `danger`, `prompt: { value }` 입력 모드 → 글 또는 `null`, 이미 열려 있으면 다시 열지 않음, 처음 포커스, 포커스 되돌리기). 배포 위치가 달라 파일을 공유할 수 없으므로 같은 논리를 옮겨 온다. 파일 머리 주석에 "market-confirm.js와 같은 동작"이라고 적는다.
   - `function createAppDialog(parts)`: `parts = { dialog, title, message, field, input, ok, cancel }`를 받아 `ask(message, options)`를 돌려준다. 시험용으로 `window.createAppDialog`에 둔다.
   - 창 요소는 HTML에 넣지 않는다. 처음 부를 때 한 번만 `document.createElement`로 만들어 `document.body`에 붙인다. 구조:
     ```
     dialog#app-dialog.app-dialog[aria-labelledby=app-dialog-title][aria-describedby=app-dialog-message]
       h2#app-dialog-title
       p#app-dialog-message
       label#app-dialog-field.app-dialog-field[hidden] > textarea#app-dialog-input[rows=3][maxlength=500][aria-label=입력]
       div.app-dialog-actions > button#app-dialog-cancel.app-dialog-cancel[type=button]{취소} + button#app-dialog-ok.app-dialog-ok[type=button]
     ```
     `innerHTML`은 쓰지 않는다(`textContent`만).
   - 전역: `window.appConfirm(text, { title='확인', okLabel='확인', danger=false })` → `Promise<boolean>`, `window.appAlert(text)` → `alertOnly`, 제목 '알림'(기다리지 않아도 됨), `window.appPrompt(text, { value='', title='입력', okLabel='확인', danger=false })` → `Promise<string|null>`.

2. **새 파일 `학생용_프로그램/app-dialog.css`.**
   - `.app-dialog`(최대 폭 440px, 화면 폭 - 32px 이하), 제목·문장 간격, `.app-dialog-field textarea`(폭 100%, 최소 높이 88px), `.app-dialog-actions`(오른쪽 정렬, 간격), 버튼 높이 44px 이상, `.app-dialog-ok.is-danger`(빨간 계열), `::backdrop`.
   - 색은 `var(--tg-*)` 토큰만 쓴다. 토큰이 없는 페이지(`worksheet.html`)를 위해 대체값은 CSS 시스템 색(`Canvas`, `CanvasText`, `ButtonFace`, `ButtonText`, `GrayText`)만 쓴다. 예: `background: var(--tg-surface, Canvas)`. 16진 색 금지. 빨간 계열 대체값이 필요하면 `var(--tg-danger, CanvasText)`처럼 둔다.
   - danger는 class `is-danger`로 켜고 끈다(`market-confirm.js`의 `pill-danger` 대신).

3. **연결.**
   - CSS: `학생용_프로그램/essay.html`, `교사용_프로그램/essay.html`, `학생용_프로그램/inquiry.html`, `학생용_프로그램/worksheet.html`의 `<head>`에 `<link rel="stylesheet" href="/학생용_프로그램/app-dialog.css">`.
   - 스크립트(번들): `scripts/firebase_prepare.py`의 `essay_bundle()`과 `서버/start_server.py`의 `serve_essay_bundle()`에서 교사·학생 목록 **맨 앞**에 `학생용_프로그램/app-dialog.js`를 넣는다. 두 목록의 다른 순서는 바꾸지 않는다.
   - 스크립트(단독 페이지): `inquiry.html`, `worksheet.html`에 `<script defer src="/학생용_프로그램/app-dialog.js"></script>`를 그 페이지 스크립트보다 앞에 둔다(이 카드에서는 연결만, 바꾸기는 UI-PLT-13).
   - `학생용_프로그램/` 폴더는 배포 빌드에 통째로 복사된다(`scripts/firebase_prepare.py` 248행). 새 파일을 따로 목록에 넣을 필요는 없다.

4. **`학생용_프로그램/essay.js` 20곳 바꾸기.**
   - `confirm(x)` → `await appConfirm(x, { okLabel, danger })`. `alert(x)` → `appAlert(x)`. 문장은 그대로 둔다.
   - okLabel은 문장의 동작을 2~6자 동사로 쓴다(예: 학생 추가 → "추가하기", 코드 변경 → "코드 변경", 재발급 → "재발급", 로그인 정지 → "정지", 보관 → "보관", 기기 보관본 삭제 → "삭제", 일정 삭제 → "삭제", 답안 제출 → "제출하기", 불러오기 → "불러오기", 로그아웃·기기 자료 지우기 → "지우고 로그아웃").
   - danger: 삭제·지우기·정지·로그인 종료·코드 무효화처럼 되돌리기 어려운 것만 `true`.
   - 호출부가 `async` 함수 밖이면 그 함수를 `async`로 바꾼다. 단, 그 함수의 반환값을 다른 곳이 동기로 쓰면 바꾸지 말고 멈춰서 보고한다.
   - 바꾼 뒤 `essay.js`에 맨 `confirm(`/`alert(`/`prompt(`와 `window.` 붙은 것이 하나도 없어야 한다(주석 제외).

## 건드리지 말 것
- 각 동작의 API 호출, 확인 뒤의 동작, 안내 문장.
- `학생용_프로그램/game-entry.js`, `cloud/site/cloud-games.js` 등 게임 화면(다른 세션이 작업 중).
- 이 카드에서 바꾸는 파일 외의 `confirm`/`alert`/`prompt` 호출(UI-PLT-13·14 몫).
- `cloud/site/market-confirm.js`, 서버 API 코드, `:root` 토큰, `tokens.css`, `docs/design/*`, `graphify-out/`, `.superdesign/`, 배포·푸시.

## 테스트
- 새 `tests/test_app_dialog.js` (`node --test tests/test_app_dialog.js`):
  - `App dialog: confirm resolves true on OK and false on cancel or Esc` — `tests/test_marketplace_ui.js`의 가짜 요소 방식으로 `createAppDialog`를 시험(확인/취소/`cancel` 이벤트, `danger`면 `is-danger`, `alertOnly`면 취소 숨김, 답한 뒤 `close`).
  - `App dialog: prompt mode resolves the text or null` — 입력값, 취소 → `null`, 일반 확인 때 입력칸 숨김.
  - `App dialog: creates its dialog once on first use` — 가짜 `document.createElement`/`body.append`로 두 번 불러도 창이 한 번만 만들어진다.
  - `App dialog: converted files have no native dialogs` — 파일 목록 `CONVERTED = ['학생용_프로그램/essay.js']`(UI-PLT-13·14가 늘린다)에서 주석을 빼고 `/\b(window\.)?(confirm|alert|prompt)\(/`가 없다.
  - `App dialog: bundles and pages load app-dialog first` — `firebase_prepare.py`, `start_server.py` 목록 맨 앞, 네 HTML의 CSS 링크, `inquiry.html`·`worksheet.html` 스크립트 순서.
- 기존 시험이 `confirm:()=>true` 같은 흉내를 쓰면 같은 자리에 `appConfirm:async()=>true, appAlert(){}, appPrompt:async(_m,o)=>o?.value??''`를 더한다. 원래 흉내는 지우지 않아도 된다. 시험이 `confirm`이 불렸는지 셌다면 `appConfirm`을 세도록 바꾼다.
- 실행해서 통과할 것:
  - `node --test tests/test_app_dialog.js`
  - `node tests/test_essay_browser.js`, `node tests/test_essay_offline.js`, `node tests/test_week_calendar.js`, `node tests/test_firebase_cloud_ui.js`
  - Python: `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "<파일명>.py"`로 `test_design_tokens.py`, `test_firebase_foundation.py`(실패하면 두 번 더 돌려 보고; 이 시험은 가끔 실패한다), `test_essay_workflow.py`
  - 번들 확인(빌드만, 배포 금지): `python scripts/firebase_prepare.py --output tmp/firebase-UI-PLT-12` 뒤 `tmp/firebase-UI-PLT-12/hosting/교사용_프로그램/essay-app.js`와 `학생용_프로그램/essay-app.js`에서 첫 모듈 경로가 `/학생용_프로그램/app-dialog.js`인지 본다. `tmp/`는 커밋하지 않는다.
- 화면 사진: `node tests/capture_ui_screens_edge.cjs --card UI-PLT-12`(기본 화면). 확인 창 사진 2장 `app-dialog-light-390.png`(일반), `app-dialog-danger-dark-1280.png`(danger)을 `docs/ui-screens/UI-PLT-12/`에 둔다. 개발자 도구에서 `appConfirm('…', {okLabel:'삭제', danger:true})`처럼 불러 찍어도 된다. 방법은 REPORT에 적는다.

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] `essay.js`에 기본 창 호출이 없음
- [ ] 확인 창: 390px에서 가로 스크롤 없음, 버튼 높이 44px 이상, Esc로 닫으면 동작하지 않음
- [ ] danger 버튼이 밝은·어두운 화면 모두에서 빨간 계열로 구분됨
- [ ] `.mece/cells/UI-PLT-12/REPORT.md`, 커밋 1개
