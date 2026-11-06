# UI-PLT-11 작업 보고

- 브랜치: `task/UI-PLT-11-opencode`
- 시작점: `codex/app-converter-release-20261104` (`e19ecdff`)
- 작업 폴더: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-11-opencode`
- 커밋: 이 보고서를 포함한 커밋 1개 (푸시·main 병합 없음)

## 구현 요약

1. **새 파일 `cloud/site/market-confirm.js`**
   - `createMarketConfirm({ dialog, title, message, ok, cancel })`가 `ask(message, options)`를 돌려준다.
   - `ask`는 `Promise<boolean>`을 돌려주며, 확인 `true` / 취소·Esc(`cancel`)·창 닫힘 `false`로 끝난다.
   - 답하면 등록한 리스너를 모두 떼고 `dialog.close()`, 열기 전 포커스 요소로 포커스를 돌려준다.
   - `danger`면 확인 버튼에 `pill-danger`, `alertOnly`면 취소 버튼을 `hidden`, 처음 포커스는 danger일 때 취소 버튼, 그 외 확인 버튼이다.
   - 파일 끝에서 `window.createMarketConfirm`을 노출하고, `#confirm-dialog` 요소들이 있으면 `window.marketConfirm`·`window.marketAlert`를 만든다.
2. **`cloud/site/marketplace.html`**
   - `</main>` 앞, 기존 `dialog`들 뒤에 카드가 지정한 `#confirm-dialog`(`#confirm-title`, `#confirm-message`, `#confirm-ok`, `#confirm-cancel`)를 추가했다.
   - `/market-confirm.js`를 `marketplace.js`·`app-converter.js`보다 앞에 넣었다.
3. **`cloud/site/marketplace.css`**
   - `.confirm-dialog { max-width: 440px; }`, `.confirm-dialog .dialog-actions { justify-content: flex-end; }`
   - `.pill-danger`는 배경·테두리 `--tg-danger`, 글자 `--tg-on-accent`만 사용한다. 16진 색은 쓰지 않았다.
   - `.pill`의 기존 높이(48px, min-height 44px)를 그대로 쓴다.
4. **확인 창 호출 교체**
   - `marketplace.js` 12곳, `app-converter.js` 1곳의 `window.confirm`/`confirm`을 `await marketConfirm(...)`으로 바꿨다.
   - 문장과 확인 뒤 동작·API 호출은 그대로 두고, 카드 표의 `okLabel`과 `danger`만 지정했다.
   - `popup(message, true)`의 `window.alert`는 `window.marketAlert?.(message)`로 바꿨다. 기다리지 않으며 상태 줄 표시는 유지한다.
   - **카드 대상 표에는 없던 업로드 폼 검증의 맨 `alert()` 6곳도 `window.marketAlert?.()`로 바꿨다.** 완료 조건의 "맨 `alert(` 호출 없음"을 지키기 위한 최소 변경이며, 문장과 흐름은 그대로다.
   - `window.prompt`(검토 의견·반려 사유·환불 사유)는 카드 범위가 아니므로 건드리지 않았다.
5. **"앱 종류" 남은 값 정리**
   - 공통 필터 `change` 처리에서 `materialFilterState(...)` 적용 직후
     `if (state.material_subtype !== 'app' && $('filter-app-kind')) $('filter-app-kind').value = '';`
     를 넣었다.
   - 이후 `writeHash(); updateFilterCount(); applyFilterVisibility(); search(true);` 순서는 그대로다.

## 변경 파일

- `cloud/site/market-confirm.js` (신규)
- `cloud/site/marketplace.html`
- `cloud/site/marketplace.js`
- `cloud/site/marketplace.css`
- `cloud/site/app-converter.js`
- `tests/test_marketplace_ui.js`
- `tests/verify_app_converter_ui.mjs`
- `docs/ui-screens/UI-PLT-11/marketplace-{light,dark}-{1280,390}.png` (4장)
- `docs/ui-screens/UI-PLT-11/marketplace-confirm-light-390.png`
- `docs/ui-screens/UI-PLT-11/marketplace-confirm-danger-dark-1280.png`
- `.mece/cells/UI-PLT-11/REPORT.md`

`graphify-out/`, `.superdesign/`, 서버 코드, 다른 `cloud/site/` 파일, `학생용_프로그램/`은 건드리지 않았다. (graphify 조회가 바꾼 stamp 파일은 되돌렸다.)

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --test tests/test_marketplace_ui.js` | 13 tests, 13 pass, 0 fail. 새 시험 3개 포함 |
| `node tests/verify_app_converter_ui.mjs` | `{"status":"passed","checks":10,"synthetic_only":true}` |
| `node tests/test_firebase_cloud_ui.js` | `passed: true`, `checks: 28`, mock API only |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_design_tokens.py"` | Ran 6 tests, OK |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_marketplace.py"` | Ran 54 tests, OK (`marketplace_request_failed action=search` 로그는 의도된 실패 경로 시험) |

- `verify_app_converter_ui.mjs`의 `checks`는 9에서 10으로 늘었다. 게시 승인 클릭 뒤 `#confirm-dialog`가 열렸는지 확인하는 assert를 하나 추가했기 때문이다.
- 새 시험:
  - `Marketplace: no browser confirm or alert dialogs remain`
  - `Marketplace: confirm dialog resolves true on OK and false on cancel or Esc`
  - `Marketplace: app kind select is cleared when the subtype is not app`

## 화면 사진과 확인 방법

- 기본 4장: `node tests/capture_public_screens_edge.cjs --card UI-PLT-11 --pages marketplace`
  - `docs/ui-screens/UI-PLT-11/marketplace-light-1280.png`
  - `docs/ui-screens/UI-PLT-11/marketplace-light-390.png`
  - `docs/ui-screens/UI-PLT-11/marketplace-dark-1280.png`
  - `docs/ui-screens/UI-PLT-11/marketplace-dark-390.png`
- 확인 창 2장: 저장소 밖 임시 CDP 스크립트(`C:/Users/oswtv/AppData/Local/Temp/opencode/ui-plt-11-confirm-capture.cjs`)로 `dist/firebase/hosting`을 정적 서버에 올리고, 합성 API(`session`·`search`·`payments/config`·`reports`)만 응답하게 한 뒤 페이지에서 `marketConfirm(...)`을 호출해 `#confirm-dialog`가 열린 상태를 찍었다.
  - `docs/ui-screens/UI-PLT-11/marketplace-confirm-light-390.png`: `marketConfirm('수업 자료 파일을 내려받을까요? …', { okLabel: '내려받기' })`
  - `docs/ui-screens/UI-PLT-11/marketplace-confirm-danger-dark-1280.png`: `marketConfirm('이 컬렉션을 삭제할까요? …', { okLabel: '삭제', danger: true })`
- 같은 방식의 브라우저 확인(합성 데이터):
  - 390px 확인 창: `scrollWidth 390 / innerWidth 390`(가로 스크롤 없음), 확인·취소 버튼 높이 48px.
  - Esc: 실제 키 이벤트 뒤 `ask` 결과 `false`, `#confirm-dialog.open === false`.
  - danger 버튼: 밝은 화면 `rgb(180, 49, 42)`, 어두운 화면 `rgb(255, 138, 125)`로 빨간 계열, `pill-danger` class 적용.
  - 하위 유형 `애플리케이션` → `PDF` → `애플리케이션`:
    - 앱 선택 시 `#filter-app-kind = web_app`, hash `material_subtype=app&app_kind=web_app`
    - PDF 전환 시 `#filter-app-kind = ''`, "앱 종류" 숨김, hash `material_subtype=pdf`
    - 다시 앱 선택 시 `#filter-app-kind = ''`("전체 앱"), "앱 종류" 보임, hash `material_subtype=app`(app_kind 없음)
    - 마지막 검색 요청: `?type=class_material&subtype=app&sort=newest&page_size=20`

## 완료 확인

- [x] 시험 통과(위 표 참고, 실패 없음)
- [x] 두 파일에 브라우저 기본 확인·알림 창 호출이 없음 — 정적 시험 통과, `window.confirm`/`window.alert`/맨 `confirm(`/맨 `alert(` 검색 결과 0, `marketConfirm(` 호출 13곳
- [x] 확인 창: 390px에서 가로 스크롤 없음, 버튼 높이 44px 이상(48px), Esc로 닫으면 동작하지 않음(`false`)
- [x] danger 확인 버튼이 밝은·어두운 화면 모두에서 빨간 계열로 구분됨
- [x] 하위 유형을 "애플리케이션" → "PDF" → "애플리케이션"으로 바꾸면 "앱 종류"가 "전체 앱"으로 돌아와 있음
- [x] `.mece/cells/UI-PLT-11/REPORT.md`, 커밋 1개
