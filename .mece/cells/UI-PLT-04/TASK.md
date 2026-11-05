# UI-PLT-04 공개 페이지 통일

## 목표
`cloud/site/`의 공개 페이지들이 지금은 페이지마다 색·글꼴이 다르다. 하나의 토큰 파일로 통일하고 밝게·어둡게 전환을 넣는다. `docs/design/design-system.md`를 먼저 읽는다. **UI-PLT-01 브랜치에서 갈라진다**(`theme.js`와 `test_design_tokens.py`가 필요). UI-PLT-02·03과 파일이 겹치지 않으므로 그것들과 동시에 해도 된다.

## 대상
| 페이지 | 지금 CSS |
|---|---|
| school-admin.html | school-admin.css |
| guardian.html | guardian.css, guardian-extra.css |
| notifications.html | notifications.css |
| downloads.html | public-home.css, downloads.css |
| marketplace.html | public-home.css, marketplace.css |
| offline-register.html | public-home.css, offline-register.css |
| online-scope.html | cloud-preview.css |
| apps.html | apps.css |
| cloud-games.html | essay.css(UI-PLT-01이 처리) + cloud-games.css |

## 구현 결정
1. 새 `cloud/site/tokens.css`: design-system.md 2절 형식 그대로 `tokens.json`의 토큰 전부. 공통 기본 요소(body 배경·글자, 버튼·입력칸·카드·알림·표·초점, `.theme-toggle`)도 여기에 둔다. essay.css와 값이 같아야 한다.
2. 위 페이지마다 `<head>`에 `<link rel="stylesheet" href="/tokens.css">`를 **기존 CSS보다 먼저**, 그 다음 줄에 `<script src="/학생용_프로그램/theme.js"></script>`. cloud-games.html은 이미 essay.css가 토큰을 주므로 tokens.css는 넣지 않고 theme.js만 UI-PLT-01에서 들어갔는지 확인한다.
3. 페이지마다 머리글 오른쪽에 `<button id="theme-toggle" class="theme-toggle" type="button" aria-pressed="false">어두운 화면</button>`. 머리글이 없는 페이지는 본문 오른쪽 위.
4. 각 페이지 CSS의 색·글꼴·모서리를 토큰으로 바꾼다. 압축(한 줄)된 CSS(guardian, notifications, school-admin)는 읽기 쉽게 풀어서 다시 쓴다. `public-home.css`의 자체 토큰(`--ink`, `--paper`, `--mist`, `--peach`, `--sienna`, `--font-serif` 등)은 새 토큰을 가리키게 바꾸고 Noto Serif KR 사용은 없앤다.
5. 마크업 변경은 1~3번과, 정리에 꼭 필요한 class 추가만. 문구·id·`data-` 속성은 그대로.
6. 화면 사진 스크립트 `tests/capture_public_screens.js`(Playwright): `scripts/firebase_prepare.prepare()`로 만든 `dist/` 산출물을 `python -m http.server`로 띄워 위 페이지를 찍는다. API가 없어 빈 상태로 나오는 것은 괜찮다. 결과 `docs/ui-screens/UI-PLT-04/<페이지>-<light|dark>-<1280|390>.png`.

## 건드리지 말 것
- `cloud/site/index.html`(공개 홈, 이미 완성), `cloud/site/vendor/`, `essay.css`·`학생용_프로그램/`·`교사용_프로그램/`(UI-PLT-01~03 몫), `tests/capture_ui_screens.js`.
- `tests/test_guardian_engagement_attendance.py`가 찾는 것: `data-guardian-tab="records|messages|notices"`, `#messages-panel`, `#notices-panel`, guardian.js 안의 함수·문구.
- `tests/verify_app_converter_ui.mjs`: `#open-converter`, `#converter-*`. `tests/verify_offline_registration_ui.mjs`: `registration-form`, `registration-code`, `code-panel`, `issue`, `copy`, `account-state`, `#assignments-list`. `tests/test_marketplace_ui.js`, `tests/test_app_launcher.js`, `tests/test_cloud_game_console_browser.js`가 찾는 문구.
- 페이지 JS의 동작, 배포·푸시, `graphify-out/`.

## 테스트
- `tests/test_design_tokens.py`에 `test_public_tokens_match`(tokens.css가 tokens.json과 같음)와 `test_public_pages_load_tokens_first`(대상 페이지마다 tokens.css가 다른 CSS보다 앞)를 추가.
- Python: `test_design_tokens.py`, `test_guardian_engagement_attendance.py`, `test_firebase_foundation.py`
- node: `node tests/verify_app_converter_ui.mjs`, `node tests/verify_offline_registration_ui.mjs`, `node tests/test_marketplace_ui.js`, `node tests/test_app_launcher.js`(브라우저 준비가 안 되면 보고)
- 화면 사진: `node tests/capture_public_screens.js`

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] `docs/ui-screens/UI-PLT-04/`에 페이지 9개 × 4장
- [ ] 대상 CSS에 남은 하드코딩 색 개수(전·후)를 REPORT에 기록
- [ ] `.mece/cells/UI-PLT-04/REPORT.md`, 커밋 1개
