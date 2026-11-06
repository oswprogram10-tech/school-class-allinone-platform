# UI-PLT-09 마켓플레이스 필터 접기와 개발용 표기 정리

## 목표
교사가 마켓에 들어오면 검색칸과 종류 탭, 그리고 결과가 바로 보이게 한다.
- 지금은 필터 13개가 한 번에 펼쳐진다(점검 10번). 390px에서는 결과가 화면 두세 장 아래로 밀려난다.
- 개발용 표기가 보인다(점검 6번 중 마켓 부분): "테스트 결제 내역", 입력칸의 "(미기록=unknown)".

먼저 읽을 것:
- `docs/design/design-system.md`
- `docs/design/ui-audit-2026-11-06.md` (이 카드는 점검 10번과 6번의 마켓 줄을 다룬다)
- 지금 화면 사진: `docs/ui-screens/UI-AUDIT-20261106/marketplace-{light,dark}-{1280,390}.png`

**`codex/app-converter-release-20261104`에서 갈라진다.**

## 대상과 위치
| 부분 | 파일 |
|---|---|
| 검색칸·탭·필터·버튼 | `cloud/site/marketplace.html` 약 41~108행 |
| 탭에 따라 필터 숨기기 | `cloud/site/marketplace.js` `syncControls()` 약 238행, `applyFilterVisibility()` 약 257행 |
| 주소(hash) 읽기 | 같은 파일 `readHash()` 약 140~170행 |
| 필터 바뀔 때 | 같은 파일 약 1088~1125행(검색 제출, 탭 클릭, 필터 `change`), 1129행 `reset-filters` |
| 결제 설정 읽기 | 같은 파일 약 216행 `paymentConfig = await call('/api/marketplace/payments/config')` |
| 결제 내역 창 | 같은 파일 약 1148행 `open-payment-orders`, HTML 약 262행 `payment-orders-dialog` |
| CSS | `cloud/site/marketplace.css` (`.filter-row` 약 17~22행, 760px 이하 미디어 쿼리) |
| 화면 사진 스크립트 | `tests/capture_public_screens_edge.cjs` (카드 이름이 `UI-PLT-04`로 고정돼 있다) |

이 카드는 `cloud/site/`의 **마켓 파일 세 개만** 고친다. 다른 `cloud/site/` 파일은 건드리지 않는다.

## 구현 결정

1. **필터를 접는다.**
   - 검색 줄(`#search-form`)과 종류 탭(`.tab-row`)은 그대로 위에 둔다.
   - 그 아래에 `<details class="more-filters" id="more-filters">`를 새로 두고, 안에 기존 `#filter-row`와 `#fit-row`를 **그대로 옮긴다**. 안의 `id`, `data-filter`, `option` 값과 순서는 바꾸지 않는다.
   - `<summary>` 글자는 "필터 더 보기"이고, 뒤에 `span.filter-count`를 둔다.
     - 적용된 필터가 있으면 "· 2개 적용"처럼 보인다.
     - 없으면 `hidden`이다.
   - 처음에는 닫혀 있다. 단, 주소(hash)에서 읽은 필터가 하나라도 있으면 `syncControls()`가 열어 둔다(`details.open = true`). 사용자가 닫은 뒤에 다시 강제로 열지는 않는다. 페이지를 처음 그릴 때 한 번만 연다.
   - 두 묶음에 작은 제목을 붙인다. `#filter-row` 앞에 `p.filter-group-title` "자료 조건", `#fit-row` 앞에 같은 class로 "수업 적합 조건"이다.
   - "조건 지우기"(`#reset-filters`)는 펼친 판 맨 아래 `div.more-filters-actions` 안으로 옮긴다. `id`와 동작(검색어까지 모두 지움)은 그대로다.

2. **적용된 필터 수를 센다.**
   - `marketplace.js`에 순수 함수 `activeFilterCount(s)`를 둔다.
   - 세는 키: `subject`, `grade`, `bundle`, `qtype`, `category`, `runtime`, `ready`, `standard`, `duration`, `device`, `material`, `review` 중 비지 않은 것.
   - `s.tab === 'class_material'`이면 `material_subtype`, `app_kind`도 센다. 이것은 `searchParams()`와 같은 규칙이다.
   - 검색어 `q`와 `tab`은 세지 않는다.
   - `syncControls()`와 필터 `change`, `reset-filters` 뒤에 `.filter-count` 글자를 고친다. 이를 위해 함수 `updateFilterCount()`를 하나 두고, 이 세 곳에서 부른다.

3. **정렬 표시.** `span.sort-note`("최신순")는 `#filter-row`에서 빼서 `.tab-row` 맨 끝으로 옮긴다. CSS로 오른쪽 끝에 붙인다(`margin-left: auto`). 문구와 `aria-label`은 그대로다.

4. **펼친 필터판 모양.**
   - 판은 `display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px 14px;`이다.
   - 각 `label`은 글자 위·입력칸 아래 세로 배치이고, 입력칸은 칸 너비를 꽉 채운다(`max-width` 200px 해제).
   - 760px 이하에서는 1열이다.
   - `label[hidden]`은 지금처럼 `display: none`이다.
   - `summary`는 높이 44px 이상의 알약 버튼 모양이다(`.pill-ghost`와 같은 테두리). 열림·닫힘 화살표를 둔다.
   - 기본 삼각형 표시는 숨긴다(`list-style: none`, `::-webkit-details-marker { display: none }`).
   - 모든 색은 `--tg-*` 토큰만 쓴다. 16진 색 금지(`tests/test_design_tokens.py`가 검사한다).

5. **390px 검색 줄.** 검색칸은 한 줄 전체를 쓰고 "검색" 버튼은 그 오른쪽에 둔다. "조건 지우기"가 판 안으로 갔으므로 검색 줄은 두 개만 남는다.
   - 가로 스크롤이 없어야 한다.
   - 처음 화면(390×844)에서 결과 안내 문장(`#market-status`)이나 첫 결과가 보여야 한다.

6. **"미기록=unknown" 표기를 없앤다.**
   - 기기·준비물 `placeholder`는 "예: 태블릿", "예: 모눈종이"로 줄인다.
   - 각 입력칸 아래에 `small.filter-hint` "기록이 없는 자료만 보려면 '미기록'을 입력하세요."를 둔다. `label` 안에 넣는다.
   - 서버는 `device=unknown`, `material=unknown`을 "기록 없음"으로 받는다(`cloud/marketplace.py` 약 454~465행). 그래서 화면 글자와 서버 값 사이를 순수 함수 두 개로 바꾼다.
     - `fitFilterValue(text)`: 앞뒤 공백을 지우고, 결과가 "미기록"이면 `'unknown'`, 아니면 그 글자.
     - `fitFilterLabel(value)`: `'unknown'`이면 "미기록", 아니면 그대로.
   - 쓰는 곳:
     - `filter-device`·`filter-material` 값을 `state`에 넣는 모든 곳(약 1099~1100행, 1122행)은 `fitFilterValue`를 쓴다.
     - `syncControls()`에서 입력칸에 넣을 때는 `fitFilterLabel`을 쓴다.
   - 주소(hash)와 서버로 가는 값은 지금처럼 `unknown`이다.
   - 소요 시간·검토 상태 `select`의 "미기록"·"확인 불가" 옵션은 이미 한국어이므로 그대로 둔다.

7. **"테스트 결제 내역" 버튼.**
   - 버튼 글자와 창 제목(`#payment-orders-title`)을 "결제 내역"으로 바꾼다. `id`는 그대로다.
   - 버튼은 처음에 `hidden`이다. 216행에서 결제 설정을 읽은 뒤 `paymentConfig.enabled === true`일 때만 보인다. 지금 운영 결제는 꺼져 있고 PortOne 시험 결제만 켤 수 있다.
   - 창을 열 때 "결제 내역을 불러오는 중입니다…"를 보인다.
   - 결제 확인 실패 안내(약 123행)는 "결제 확인 정보가 돌아오지 않았습니다. 결제 내역에서 상태를 확인해 주세요."로 바꾼다.
   - 창 안의 안내 "이 내역은 PortOne 테스트 결제입니다. 실제 판매 대금이나…"와 "테스트 결제 환불" 버튼은 **그대로 둔다**. 시험 결제라는 사실은 내역을 볼 때 알려야 한다.

## 건드리지 말 것
- 검색·필터 값 규칙: `searchParams()`, `readHash()`/`writeHash()`의 키 이름, 탭을 바꿀 때 지우는 필터, API 주소와 파라미터.
- 필터 `id`, `data-filter`, `option` 값, 탭 `data-tab`, `#open-converter`, `#open-share`, `#open-collections`, `#open-mine`, `#open-reports`, 결과 카드와 상세·컬렉션·공유·변환기 창.
- 결제 흐름(`finishReturnedPayment`, 구매·환불 동작과 그 안내 문구). 위 7번에서 정한 세 문구만 바꾼다.
- 기존 `window.confirm` 사용은 이번 카드에서 바꾸지 않는다.
- `cloud/marketplace.py`, `cloud/marketplace_payments.py` 등 서버 코드, 다른 `cloud/site/` 파일, `학생용_프로그램/`, `교사용_프로그램/`.
- `:root` 토큰, `tokens.css`, `public-home.css`, `docs/design/tokens.json`, `docs/design/design-system.md`.
- `graphify-out/`, `.superdesign/`, 배포·푸시.

## 테스트
- `tests/test_marketplace_ui.js`에 시험 네 개를 더한다. 이 파일은 HTML·JS를 글자로 읽는 정적 시험이다. 순수 함수는 소스에서 함수 본문을 정규식으로 잘라 `new Function`으로 실행해 확인한다. 실행: `node --test tests/test_marketplace_ui.js`
  - `Marketplace: search and type tabs stay outside the folded filters`
    - `#search-form`과 `.tab-row`는 `details#more-filters`보다 앞에 있다.
    - `#filter-row`, `#fit-row`, `#reset-filters`는 `details#more-filters` 안에 있다.
    - `details`에 `open` 속성이 없다.
  - `Marketplace: active filter count follows the search params rules`
    - 빈 상태 0.
    - `{subject:'과학', device:'unknown'}`는 2.
    - `q`만 있으면 0.
    - `tab:'problem'`에 `material_subtype:'pdf'`면 0, `tab:'class_material'`이면 1.
  - `Marketplace: '미기록' is sent as unknown and shown back as 미기록`
    - `fitFilterValue(' 미기록 ')==='unknown'`, `fitFilterValue('태블릿')==='태블릿'`.
    - `fitFilterLabel('unknown')==='미기록'`.
  - `Marketplace: no developer wording on the main screen`
    - HTML에 `미기록=unknown`이 없다.
    - `id="open-payment-orders"` 버튼 글자가 "결제 내역"이고 `hidden`이 붙어 있다.
    - JS에 `paymentConfig.enabled`로 그 버튼의 `hidden`을 푸는 줄이 있다.
- 기존 시험:
  - `node --test tests/test_marketplace_ui.js` 전체
  - `node tests/test_firebase_cloud_ui.js`
  - `node tests/verify_app_converter_ui.mjs`. 마켓 HTML을 쓴다. 브라우저가 없어 실행이 안 되면 고치지 말고 보고한다.
  - Python: `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "<파일명>.py"`로 `test_design_tokens.py`, `test_marketplace.py`
- 화면 사진:
  - `tests/capture_public_screens_edge.cjs`의 고정 카드 이름을 인자로 바꾼다: `const card = arg('--card', 'UI-PLT-04');`. `arg` 함수 정의가 위로 와야 한다. 다른 동작은 그대로다.
  - 이 스크립트는 시작할 때 `scripts.firebase_prepare.prepare`로 `dist/firebase/hosting`을 스스로 빌드한다. 빌드가 실패하면 고치지 말고 멈춰서 보고한다.
  - `node tests/capture_public_screens_edge.cjs --card UI-PLT-09 --pages marketplace`

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] `docs/ui-screens/UI-PLT-09/marketplace-<light|dark>-<1280|390>.png`
- [ ] 390px 첫 화면에 검색칸, 종류 탭, "필터 더 보기", 결과 안내 문장이 모두 보임
- [ ] 390px 가로 스크롤 없음
- [ ] 화면 어디에도 "unknown", "테스트 결제 내역"이 보이지 않음(결제 설정이 꺼진 사진 기준)
- [ ] 펼친 필터판 사진 1장 추가: `marketplace-filters-open-light-390.png`. 스크립트에 옵션을 더하지 말고, 손으로 찍어도 된다. 방법은 REPORT에 적는다.
- [ ] `.mece/cells/UI-PLT-09/REPORT.md`, 커밋 1개
