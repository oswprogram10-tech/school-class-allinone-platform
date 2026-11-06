# UI-PLT-11 마켓 확인 창을 화면 안 창으로, "앱 종류" 남은 값 정리

## 목표
1. **마켓의 브라우저 기본 확인 창을 화면 안 확인 창으로 바꾼다.**
   - 마켓은 내려받기, 게시 철회, 문제은행으로 가져오기, 게임 설치, 삭제, 환불 같은 중요한 동작 앞에서 `window.confirm`으로 묻는다. 그런 곳이 `cloud/site/marketplace.js`에 12곳, `cloud/site/app-converter.js`에 1곳 있다.
   - 오류는 `popup(…, true)` 안의 `window.alert`로 띄운다.
   - 기본 창은 다른 화면과 모양이 다르다. 앱 안 브라우저(웹뷰)에서는 막히거나 화면 전체를 멈출 수 있다.
2. **"앱 종류" 남은 값.** 하위 유형을 "애플리케이션"에서 다른 것으로 바꾸면 검색 값(`state.app_kind`)은 비워진다. 하지만 숨겨진 `#filter-app-kind` 선택값은 남아 있다. 그래서 다시 "애플리케이션"을 고르면 이전 앱 종류가 저절로 다시 적용된다(UI-PLT-10에서 남은 것).

**`codex/app-converter-release-20261104`에서 갈라진다.**

먼저 읽을 것: `docs/design/design-system.md`, `.mece/cells/UI-PLT-09/TASK.md`, `.mece/cells/UI-PLT-10/TASK.md`.

## 대상과 위치
| 부분 | 위치 |
|---|---|
| 확인 창 호출 | `cloud/site/marketplace.js` 721, 728, 766, 780, 786, 797, 808, 900, 961, 1220, 1254, 1287행 근처(`window.confirm(`), `cloud/site/app-converter.js` 34행(`confirm(`) |
| 오류 알림 | `cloud/site/marketplace.js` 40행 `popup()` 안 `window.alert` |
| 기존 창 모양 | `cloud/site/marketplace.html`의 `<dialog class="market-dialog">`들, `cloud/site/marketplace.css`의 `.market-dialog`, `.dialog-head`, `.dialog-body`, `.dialog-actions` |
| 스크립트 순서 | `cloud/site/marketplace.html` 308~309행 |
| 앱 종류 | `cloud/site/marketplace.js` 공통 필터 `change` 처리(약 1160행, `materialFilterState`) |

## 구현 결정

1. **새 파일 `cloud/site/market-confirm.js`.** 마켓과 앱 변환기가 함께 쓴다. `cloud/site/` 폴더 전체가 배포 빌드에 들어간다(`scripts/firebase_prepare.py` 301행).
   - 시험할 수 있게 만드는 함수와 붙이는 부분을 나눈다.
     - `function createMarketConfirm(parts)`: `parts = { dialog, title, message, ok, cancel }`(요소들)을 받아 `ask(message, options)`를 돌려준다.
     - 파일 끝에서 `window.createMarketConfirm = createMarketConfirm;`
     - 이어서, 요소가 있으면 `window.marketConfirm = createMarketConfirm({...})`와 `window.marketAlert = (message) => window.marketConfirm(message, { alertOnly: true, title: '알림', okLabel: '확인' })`를 둔다. 요소는 `document.getElementById('confirm-dialog')` 등으로 찾는다.
   - `ask(message, { title = '확인', okLabel = '확인', danger = false, alertOnly = false } = {})`는 `Promise<boolean>`을 돌려준다.
     - 제목·문장·확인 버튼 글자를 채우고 `dialog.showModal()`을 부른다. 이미 열려 있으면 다시 열지 않는다.
     - `alertOnly`면 취소 버튼을 `hidden`으로 한다.
     - `danger`면 확인 버튼에 `pill-danger` class를 더하고, 아니면 뺀다.
     - 확인 → `true`. 취소 버튼, Esc(`cancel` 이벤트), 창 닫힘 → `false`.
     - 한 번 답하면 리스너를 모두 떼고 `dialog.close()`. 열기 전에 포커스가 있던 요소로 포커스를 돌려준다.
     - 처음 포커스: `danger`면 취소 버튼, 아니면 확인 버튼.
   - 다른 마켓 창(상세 등)이 열린 위에서도 뜬다. `showModal`은 맨 위 층에 쌓이므로 그대로 된다.

2. **HTML (`cloud/site/marketplace.html`).**
   - `</main>` 바로 앞, 다른 `dialog`들 뒤에 아래를 둔다.
     ```html
     <dialog id="confirm-dialog" class="market-dialog confirm-dialog" aria-labelledby="confirm-title" aria-describedby="confirm-message">
       <div class="dialog-head"><h2 id="confirm-title">확인</h2></div>
       <div class="dialog-body">
         <p id="confirm-message"></p>
         <div class="dialog-actions">
           <button class="pill pill-ghost" type="button" id="confirm-cancel">취소</button>
           <button class="pill pill-solid" type="button" id="confirm-ok">확인</button>
         </div>
       </div>
     </dialog>
     ```
   - `<script src="/market-confirm.js"></script>`를 `marketplace.js`보다 **앞**에 넣는다.

3. **CSS (`cloud/site/marketplace.css`).**
   - `.confirm-dialog { max-width: 440px; }`
   - `.confirm-dialog .dialog-actions { justify-content: flex-end; }`
   - `.pill-danger`: 배경과 테두리는 `--tg-danger`, 글자는 `--tg-on-accent`. 이미 같은 이름이 있으면 그것을 쓴다.
   - 버튼 높이는 44px 이상이다. 색은 `--tg-*` 토큰만 쓴다.

4. **바꾸기.** 모든 `window.confirm(x)`를 `await marketConfirm(x, {…})`로 바꾼다. 호출부는 모두 이미 `async` 함수 안이다. 문장은 그대로 두고, 확인 버튼 글자와 `danger`만 정한다.
   | 행(근처) | okLabel | danger |
   |---|---|---|
   | 721 수업 자료 내려받기 | 내려받기 | |
   | 728 게시 철회 | 게시 철회 | ✓ |
   | 766 문제은행으로 가져오기 | 가져오기 | |
   | 780 서버형 설치·배정 | 설치하고 배정 | |
   | 786 게임 복사 | 복사하기 | |
   | 797 게시 버전 내려받기 | 내려받기 | |
   | 808 검토 요청 | 검토 요청 | |
   | 900, 1254 컬렉션 삭제 | 삭제 | ✓ |
   | 961 컬렉션에서 빼기 | 빼기 | ✓ |
   | 1220 테스트 결제 환불 | 환불하기 | ✓ |
   | 1287 신규 조회·다운로드 막기 | 막기 | ✓ |
   | app-converter.js 34 게시 승인 | 게시 승인 | |
   - `app-converter.js`는 `marketConfirm`이 없을 때를 대비하지 않는다. 같은 페이지에서 앞서 불러오므로 항상 있다.
   - `popup(message, true)`의 `window.alert(message)`는 `window.marketAlert?.(message)`로 바꾼다. 기다리지 않는다. 상태 줄 표시는 그대로 둔다.
   - 바꾼 뒤 두 파일에 `window.confirm`, `window.alert`, 맨 `confirm(`, 맨 `alert(` 호출이 하나도 남지 않아야 한다.

5. **앱 종류 남은 값.** 공통 필터 `change` 처리에서 `materialFilterState(...)`를 적용한 직후에 넣는다: `if (state.material_subtype !== 'app' && $('filter-app-kind')) $('filter-app-kind').value = '';`

## 건드리지 말 것
- 각 동작의 API 호출, 확인 뒤의 동작, 문장. 위 표의 버튼 글자만 새로 정한다.
- 결제 흐름, 상세·공유·컬렉션·변환기 창의 구조, 필터 규칙(UI-PLT-09·10).
- 서버 코드, 다른 `cloud/site/` 파일(이 카드의 네 파일 `marketplace.html`·`.js`·`.css`, `app-converter.js`와 새 `market-confirm.js`만 고친다), `학생용_프로그램/`.
- `:root` 토큰, `tokens.css`, `public-home.css`, `docs/design/*`, `graphify-out/`, `.superdesign/`, 배포·푸시.

## 테스트
- `tests/test_marketplace_ui.js`에 시험 세 개를 더한다. 실행: `node --test tests/test_marketplace_ui.js`
  - `Marketplace: no browser confirm or alert dialogs remain`
    - `marketplace.js`, `app-converter.js` 소스에서 주석을 빼고 `/\b(window\.)?(confirm|alert)\(/`가 없다.
    - `marketConfirm(` 호출이 13개 이상이다(두 파일 합).
    - HTML에 `id="confirm-dialog"`, `id="confirm-ok"`, `id="confirm-cancel"`이 있다.
    - `market-confirm.js` 스크립트 태그가 `marketplace.js`와 `app-converter.js` 태그보다 앞에 있다.
  - `Marketplace: confirm dialog resolves true on OK and false on cancel or Esc`
    - `market-confirm.js`를 `vm`으로 실행한다. 가짜 요소에는 `addEventListener`/`removeEventListener`/`showModal`/`close`/`focus`/`classList`/`hidden`/`textContent`만 둔다.
    - `document.getElementById`는 `null`을 돌려주게 해서 자동 연결을 건너뛴다.
    - `createMarketConfirm`으로 `ask`를 만든다.
      - 확인 클릭은 `true`, 취소 클릭은 `false`, `cancel` 이벤트는 `false`.
      - `danger: true`면 확인 버튼에 `pill-danger`가 붙는다.
      - `alertOnly: true`면 취소 버튼이 `hidden`이다.
      - 답한 뒤 `close`가 불렸다.
  - `Marketplace: app kind select is cleared when the subtype is not app`
    - 공통 `change` 처리 소스에 `$('filter-app-kind').value = ''`가 있다.
- `tests/verify_app_converter_ui.mjs`를 고친다(브라우저 검사).
  - 시험 서버의 허용 파일 목록에 `market-confirm.js`를 더한다.
  - `window.confirm=()=>true` 흉내를 뺀다.
  - 게시 승인 버튼을 누른 뒤 `#confirm-dialog`가 열릴 때까지 기다린다. 그다음 `#confirm-ok`를 누르고, 기존처럼 `approve` 호출을 기다린다.
  - 검사 수(`checks`)가 늘면 그대로 보고한다.
- 기존 시험:
  - `node --test tests/test_marketplace_ui.js` 전체
  - `node tests/verify_app_converter_ui.mjs`
  - `node tests/test_firebase_cloud_ui.js`
  - Python: `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "<파일명>.py"`로 `test_design_tokens.py`, `test_marketplace.py`
- 화면 사진:
  - `node tests/capture_public_screens_edge.cjs --card UI-PLT-11 --pages marketplace`
  - 확인 창을 띄운 사진 2장: `marketplace-confirm-light-390.png`(일반), `marketplace-confirm-danger-dark-1280.png`(danger). 개발자 도구에서 `marketConfirm('…', {okLabel:'삭제', danger:true})`처럼 불러 찍어도 된다. 방법은 REPORT에 적는다.

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] 두 파일에 브라우저 기본 확인·알림 창 호출이 없음
- [ ] 확인 창: 390px에서 가로 스크롤 없음, 버튼 높이 44px 이상, Esc로 닫으면 동작하지 않음
- [ ] danger 확인 버튼이 밝은·어두운 화면 모두에서 빨간 계열로 구분됨
- [ ] 하위 유형을 "애플리케이션" → "PDF" → "애플리케이션"으로 바꾸면 "앱 종류"가 "전체 앱"으로 돌아와 있음
- [ ] `.mece/cells/UI-PLT-11/REPORT.md`, 커밋 1개
