# UI-PLT-10 남은 작은 것: 수업 자료 필터, 영문 표기, 메뉴 열림 사진

## 목표
본 앱 UI 점검(`docs/design/ui-audit-2026-11-06.md`)에서 남은 작은 항목과, UI-PLT-09를 만들며 찾은 버그를 정리한다.
1. **마켓 "수업 자료" 탭 필터가 검색에 반영되지 않는다(버그).**
   - "하위 유형"(PDF·한글·PPT…)이나 "앱 종류"를 바꿔도 `state.material_subtype`, `state.app_kind`가 바뀌지 않는다.
   - 공통 `change` 처리(`cloud/site/marketplace.js` 약 1149~1161행)가 이 두 칸을 듣기는 하지만 값을 읽지 않는다. 지금은 주소(hash)로 들어온 값만 쓰인다.
2. **공개 페이지의 영문 머리말(점검 14번).** 다른 화면은 모두 한국어인데 몇 곳만 영문이다.
   - `cloud/site/school-admin.html`: 27행 "SCHOOL ADMINISTRATOR", 46행 "SCHOOL OVERVIEW"
   - `cloud/site/guardian.html`: 24행 "FAMILY PORTAL"
   - `cloud/site/apps.html`: 32행 "THINKGROW APPS"
3. **상단 메뉴 열림 사진이 메뉴가 닫힌 채 찍힌다(점검 15번).**
   - 원인: `tests/capture_ui_screens_edge.cjs`가 `captureBeyondViewport: true`로 찍는다. 이때 화면 크기가 바뀌어 `resize`가 일어나고, `학생용_프로그램/essay.js` 527행이 열린 메뉴를 닫는다(`closePrimaryNav`).
   - 테마를 바꾸는 단계에서도 메뉴가 닫힐 수 있다.

**`codex/app-converter-release-20261104`에서 갈라진다.**

먼저 읽을 것: `docs/design/design-system.md`, `docs/design/ui-audit-2026-11-06.md`, `.mece/cells/UI-PLT-09/TASK.md`(마켓 필터 구조).

## 구현 결정

1. **수업 자료 필터 (`cloud/site/marketplace.js`만).**
   - 순수 함수 `materialFilterState(subtype, appKind)`를 둔다. 돌려주는 값은 `{ material_subtype: subtype || '', app_kind: subtype === 'app' ? (appKind || '') : '' }`이다. 앱이 아닌 하위 유형이면 앱 종류는 의미가 없으므로 비운다.
   - 공통 `change` 처리 안에서 기존 줄들 뒤에 아래를 넣는다. `filter-material-subtype`·`filter-app-kind` 요소가 없을 때를 대비해 지금처럼 `$(id)`가 있는지 확인한다.
     ```js
     Object.assign(state, materialFilterState($('filter-material-subtype')?.value, $('filter-app-kind')?.value));
     ```
     그 뒤에는 지금처럼 `writeHash(); updateFilterCount(); search(true);`를 부른다.
   - `#filter-app-kind-wrap`("앱 종류")은 수업 자료 탭에서 하위 유형이 `app`일 때만 보인다.
     - `applyFilterVisibility()`의 수업 자료 분기에서 `label.id === 'filter-app-kind-wrap'`이면 `label.hidden = state.material_subtype !== 'app'`로 한다.
     - `change` 처리에서 `state`를 바꾼 뒤 `syncControls()` 대신 `applyFilterVisibility()`만 다시 부른다. `syncControls`는 입력칸 값을 덮어쓰므로 쓰지 않는다.
   - `searchParams()`(`subtype`, `app_kind`)와 `writeHash()`(`material_subtype`, `app_kind`)의 키 이름은 바꾸지 않는다.

2. **영문 머리말을 한국어로.** `p.eyebrow` 글자만 바꾼다. class와 위치는 그대로다.
   - "SCHOOL ADMINISTRATOR" → "학교 관리자"
   - "SCHOOL OVERVIEW" → "학교 현황"
   - "FAMILY PORTAL" → "보호자 포털"
   - "THINKGROW APPS" → "생각쑥쑥 앱"
   - eyebrow CSS에 `text-transform: uppercase`나 넓은 자간이 있어 한글이 어색하면, 그 페이지 CSS에서 `letter-spacing`만 한글에 맞게 줄인다. 공통 토큰은 건드리지 않는다.

3. **메뉴 열림 사진 (`tests/capture_ui_screens_edge.cjs`만).**
   - `spec.nav`가 있는 화면은 `Page.captureScreenshot`에 `captureBeyondViewport: false`를 쓴다. 보이는 화면만 찍으면 크기가 바뀌지 않아 메뉴가 닫히지 않는다.
   - 테마를 바꾼 뒤(`ThinkGrowTheme.set`) 메뉴가 닫혔으면 다시 연다. 기존 "메뉴 열기 → 메뉴 높이가 0보다 클 때까지 기다리기" 코드를 함수로 빼서 테마마다 다시 부른다.
   - 찍기 직전에 메뉴가 열려 있는지 다시 확인하고, 닫혀 있으면 오류로 멈춘다(`throw`). 닫힌 사진을 조용히 저장하지 않게 하기 위해서다.
   - 다른 화면의 캡처 방식(전체 페이지)은 그대로다. `--card`·`--screens` 인자는 이미 있다.

## 건드리지 말 것
- 마켓의 다른 필터 동작, UI-PLT-09에서 만든 접는 필터판·필터 수·"미기록" 처리, 서버 코드(`cloud/marketplace.py` 등).
- `학생용_프로그램/essay.js` 527행의 `resize` 처리. 실제 사용자에게는 맞는 동작이다. 사진 스크립트 쪽에서 피한다.
- 위에 적은 네 줄 말고 공개 페이지의 문구·구조. 다른 `cloud/site/` 파일.
- `:root` 토큰, `tokens.css`, `public-home.css`, `docs/design/*`.
- `graphify-out/`, `.superdesign/`, 배포·푸시.

## 테스트
- `tests/test_marketplace_ui.js`에 시험 두 개를 더한다. UI-PLT-09처럼 함수 본문을 잘라 실행하는 방식이다. 실행: `node --test tests/test_marketplace_ui.js`
  - `Marketplace: material subtype and app kind reach the search state`
    - `materialFilterState('pdf','web_app')`는 `{material_subtype:'pdf', app_kind:''}`.
    - `materialFilterState('app','web_app')`는 `{material_subtype:'app', app_kind:'web_app'}`.
    - `materialFilterState('', '')`는 둘 다 빈 글자.
    - 공통 `change` 처리 소스에 `materialFilterState(`가 들어 있다.
  - `Marketplace: app kind is shown only for the app subtype`
    - `applyFilterVisibility` 소스에 `filter-app-kind-wrap`과 `material_subtype !== 'app'`이 있다.
- 공개 페이지 영문 표기 시험: `tests/test_public_korean_labels.js`를 새로 만든다(`node --test`).
  - `school-admin.html`, `guardian.html`, `apps.html`의 모든 `class="eyebrow"` 글자에 로마자 대문자 단어(`/\b[A-Z]{3,}\b/`)가 없다.
- 기존 시험:
  - `node --test tests/test_marketplace_ui.js` 전체
  - `node tests/test_firebase_cloud_ui.js`
  - `node tests/verify_app_converter_ui.mjs`
  - Python: `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "<파일명>.py"`로 `test_design_tokens.py`, `test_marketplace.py`, `test_school_admin_dashboard.py`
- 화면 사진:
  - `node tests/capture_ui_screens_edge.cjs --card UI-PLT-10 --screens teacher-nav-open`
  - `node tests/capture_public_screens_edge.cjs --card UI-PLT-10 --pages school-admin,guardian,apps,marketplace`
  - 마켓 수업 자료 탭에서 하위 유형 "애플리케이션"을 고른 390px 사진 1장(`marketplace-material-app-light-390.png`). 손으로 찍어도 된다. 방법은 REPORT에 적는다.
  - 두 스크립트 모두 스스로 빌드한다. 빌드나 브라우저 실행이 실패하면 고치지 말고 보고한다.

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] `teacher-nav-open-<light|dark>-<1280|390>.png` 네 장 모두에서 "수업하기" 메뉴가 펼쳐져 보임
- [ ] 마켓 수업 자료 탭에서 하위 유형을 바꾸면 주소에 `material_subtype=`이 생기고 검색 요청에 `subtype=`이 붙음(브라우저 네트워크나 시험으로 확인한 방법을 적기)
- [ ] 하위 유형이 "애플리케이션"일 때만 "앱 종류"가 보임
- [ ] 공개 페이지 세 곳의 머리말이 한국어
- [ ] `.mece/cells/UI-PLT-10/REPORT.md`, 커밋 1개
