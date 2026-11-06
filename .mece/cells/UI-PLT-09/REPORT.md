# UI-PLT-09 작업 보고

- 브랜치: `task/UI-PLT-09-opencode`
- 갈라진 곳: `codex/app-converter-release-20261104`
- 작업 폴더: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-09-opencode`
- 바꾼 파일: `cloud/site/marketplace.html`, `cloud/site/marketplace.js`, `cloud/site/marketplace.css`, `tests/test_marketplace_ui.js`, `tests/capture_public_screens_edge.cjs`, `docs/ui-screens/UI-PLT-09/`(사진 5장), 이 보고서
- 바꾸지 않은 것: 서버 코드(`cloud/marketplace.py`, `cloud/marketplace_payments.py`), 다른 `cloud/site/` 파일, `학생용_프로그램/`, `교사용_프로그램/`, `:root` 토큰, `tokens.css`, `public-home.css`, `docs/design/tokens.json`, `docs/design/design-system.md`, `graphify-out/`, `.superdesign/`

## 구현 내용

### 1. 필터를 접는다
- 검색 줄(`#search-form`)과 종류 탭(`.tab-row`)은 툴바 위에 그대로 두었다.
- 그 아래 `<details class="more-filters" id="more-filters">`를 두고 기존 `#filter-row`와 `#fit-row`를 그대로 옮겼다. 안의 `id`, `data-filter`, `option` 값·순서는 바꾸지 않았다.
- `<summary>`는 "필터 더 보기" + `span.filter-count`이며 처음에는 닫혀 있다.
- `#filter-row` 앞에 `p.filter-group-title` "자료 조건", `#fit-row` 앞에 "수업 적합 조건"을 두었다.
- `#reset-filters`("조건 지우기")는 판 맨 아래 `div.more-filters-actions`로 옮겼다. `id`와 검색어까지 지우는 동작은 그대로다.
- hash에서 읽은 필터가 하나라도 있으면 첫 `syncControls()`에서 `details.open = true`로 한 번만 연다. `filtersInitialized` 플래그로 첫 렌더에만 동작하므로, 사용자가 닫은 뒤 hash가 바뀌어도 강제로 다시 열지 않는다.

### 2. 적용된 필터 수
- `activeFilterCount(s)`를 추가했다. `subject`, `grade`, `bundle`, `qtype`, `category`, `runtime`, `ready`, `standard`, `duration`, `device`, `material`, `review` 중 비어 있지 않은 값을 세고, `s.tab === 'class_material'`이면 `material_subtype`, `app_kind`도 센다. `q`와 `tab`은 세지 않는다(`searchParams()`와 같은 규칙).
- `updateFilterCount()`가 `.filter-count`에 "· 2개 적용"을 쓰고, 0개면 `hidden`으로 숨긴다.
- 호출 위치: `syncControls()`, 필터 `change` 핸들러(카테고리 포함), `reset-filters`.

### 3. 정렬 표시
- `span.sort-note`("최신순")를 `#filter-row`에서 `.tab-row` 맨 끝으로 옮기고 `margin-left: auto`로 오른쪽에 붙였다. 문구와 `aria-label`은 그대로다.

### 4. 펼친 필터판 모양
- `.filter-row`를 `display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px 14px;`로 바꿨다. 760px 이하에서는 1열이다.
- 각 `label`은 글자 위·입력칸 아래 세로 배치이고, 입력칸은 칸 너비를 꽉 채운다(기존 `max-width: 200px` 해제).
- `label[hidden]`은 지금처럼 `display: none`이다.
- `summary`는 높이 44px 이상의 알약 모양(1px `--tg-line-strong` 테두리)이고 `::after` 화살표가 열림 상태에서 180도 회전한다. 기본 삼각형은 `list-style: none`과 `::-webkit-details-marker`로 숨겼다.
- 새로 쓴 색은 모두 `--tg-*` 토큰이다. 16진 색은 쓰지 않았다(`test_design_tokens.py` 통과).

### 5. 390px 검색 줄
- 검색칸은 남는 폭을 모두 쓰고 "검색" 버튼이 오른쪽에 붙는다. "조건 지우기"가 판 안으로 가서 검색 줄은 입력칸·버튼 두 개만 남았다.
- 390px에서 문서 `scrollWidth`가 390으로 가로 스크롤이 없고, 첫 화면에 검색칸·탭·"필터 더 보기"·`#market-status`가 모두 보인다(사진 확인).

### 6. "미기록=unknown" 표기 제거
- 기기·준비물 `placeholder`를 "예: 태블릿", "예: 모눈종이"로 줄였다.
- 각 입력칸 아래 `small.filter-hint` "기록이 없는 자료만 보려면 '미기록'을 입력하세요."를 `label` 안에 두었다.
- `fitFilterValue(text)`(앞뒤 공백 제거, "미기록" → `unknown`)와 `fitFilterLabel(value)`(`unknown` → "미기록")를 추가했다.
- 값을 `state`에 넣는 곳(검색 제출, 필터 `change`)은 `fitFilterValue`를, `syncControls()`에서 입력칸에 넣을 때는 `fitFilterLabel`을 쓴다. hash와 서버로 가는 값은 지금처럼 `unknown`이다.
- 소요 시간·검토 상태 `select`의 "미기록"·"확인 불가" 옵션은 그대로 두었다.

### 7. "테스트 결제 내역" 표기
- 버튼 글자와 창 제목(`#payment-orders-title`)을 "결제 내역"으로 바꿨다. `id`는 그대로다.
- 버튼은 HTML에서 처음부터 `hidden`이고, 결제 설정을 읽은 뒤 `$('open-payment-orders').hidden = paymentConfig.enabled !== true;`로 결제가 켜졌을 때만 보인다.
- 창을 열 때 "결제 내역을 불러오는 중입니다…"를 보인다.
- 결제 확인 실패 안내를 "결제 확인 정보가 돌아오지 않았습니다. 결제 내역에서 상태를 확인해 주세요."로 바꿨다.
- 창 안의 "이 내역은 PortOne 테스트 결제입니다…" 안내와 "테스트 결제 환불" 버튼은 그대로 두었다.

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --test tests/test_marketplace_ui.js` | 8 tests / 8 pass / 0 fail (새 시험 4개 포함) |
| `node tests/test_firebase_cloud_ui.js` | exit 0, `"passed": true` (`firebaseEmulatorsStarted` 0, `networkRequests` 0, `physicalDevicesTested` 0) |
| `node tests/verify_app_converter_ui.mjs` | exit 0, `{"status":"passed","checks":9,"synthetic_only":true}` |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_design_tokens.py"` | Ran 6 tests, OK |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_marketplace.py"` | Ran 54 tests, OK (시험이 의도적으로 남기는 `marketplace_request_failed action=search` 로그 1줄 외 실패 없음) |

새로 넣은 시험 4개:
- `Marketplace: search and type tabs stay outside the folded filters`
- `Marketplace: active filter count follows the search params rules`
- `Marketplace: '미기록' is sent as unknown and shown back as 미기록`
- `Marketplace: no developer wording on the main screen`

정적 시험에서 순수 함수는 소스의 함수 본문을 정규식으로 잘라 `new Function`으로 실행해 확인한다.

## 화면 사진

`node tests/capture_public_screens_edge.cjs --card UI-PLT-09 --pages marketplace`로 캡처했다. 카드 이름을 인자로 받도록 `tests/capture_public_screens_edge.cjs`의 `const card`를 `arg('--card', 'UI-PLT-04')`로 바꾸고, `arg` 함수 정의를 그 위로 옮겼다. 다른 동작은 그대로다.

- `docs/ui-screens/UI-PLT-09/marketplace-light-1280.png`
- `docs/ui-screens/UI-PLT-09/marketplace-dark-1280.png`
- `docs/ui-screens/UI-PLT-09/marketplace-light-390.png`
- `docs/ui-screens/UI-PLT-09/marketplace-dark-390.png`
- `docs/ui-screens/UI-PLT-09/marketplace-filters-open-light-390.png`

### 펼친 필터판 사진을 찍은 방법
캡처 스크립트에 옵션을 더하지 않고, 같은 Edge CDP 방식의 임시 스크립트(`tests/tmp_capture_filters_open.cjs`)를 따로 만들어 찍은 뒤 삭제했다. 이 스크립트는 `tests/capture_public_screens_edge.cjs`와 같은 합성 API 응답(교사 세션, 빈 검색 결과, 결제 꺼짐)을 재사용하고, 390×844에서 `#more-filters`를 연 뒤 `Page.captureScreenshot`으로 전체 높이를 찍었다. 저장소에는 PNG만 남기고 임시 스크립트는 남기지 않았다.

## 390px 확인

같은 임시 CDP 스크립트로 390×844에서 측정했다.

- 닫힌 상태: `innerWidth=390`, `document.documentElement.scrollWidth=390`, `#more-filters.open=false`, 결제 버튼 `hidden=true`, `#market-status`에 "검색 조건에 맞는 게시 자료가 없습니다. 검색어나 필터를 바꿔 보세요." 표시.
- 펼친 상태: `innerWidth=390`, `scrollWidth=390`, `open=true` → 가로 스크롤 없음.
- hash `#subject=과학&device=unknown`으로 진입: `details.open=true`, `.filter-count`는 "· 2개 적용"(hidden=false), 기기 입력칸 값은 "미기록" → hash 값은 `unknown`으로 유지되고 화면에는 한국어로만 보인다.

## 완료 확인

- [x] 시험 통과(실패는 원인과 함께 보고) — 위 표, 실패 0.
- [x] `docs/ui-screens/UI-PLT-09/marketplace-<light|dark>-<1280|390>.png` — 2테마 × 2폭 = 4장.
- [x] 390px 첫 화면에 검색칸, 종류 탭, "필터 더 보기", 결과 안내 문장이 모두 보임 — `marketplace-light-390.png`, `marketplace-dark-390.png`.
- [x] 390px 가로 스크롤 없음 — 닫힘·펼침 모두 `scrollWidth = 390`.
- [x] 화면 어디에도 "unknown", "테스트 결제 내역"이 보이지 않음 — 결제 설정이 꺼진 사진에서 결제 버튼도 숨김. HTML/JS에도 "테스트 결제 내역" 문자열 없음(시험으로 검사).
- [x] 펼친 필터판 사진 1장 추가 — `marketplace-filters-open-light-390.png`, 방법은 위에 적음.
- [x] `.mece/cells/UI-PLT-09/REPORT.md`, 커밋 1개 — 이 문서와 아래 커밋.

## 참고

- `searchParams()`, `readHash()`/`writeHash()`의 키 이름, 탭을 바꿀 때 지우는 필터, API 주소·파라미터는 바꾸지 않았다.
- 필터 `id`, `data-filter`, `option` 값, 탭 `data-tab`, 결과 카드·상세·컬렉션·공유·변환기 창, 결제 흐름(구매·환불 동작과 안내 문구)은 그대로다.
- `window.confirm` 사용은 이번 카드에서 바꾸지 않았다.
