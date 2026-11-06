# UI-PLT-10 작업 보고

- 브랜치: `task/UI-PLT-10-opencode`
- 갈라진 곳: `codex/app-converter-release-20261104` (`e5530779`)
- 작업 폴더: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-10-opencode`
- 바꾼 파일: `cloud/site/marketplace.js`, `cloud/site/school-admin.html`, `cloud/site/guardian.html`, `cloud/site/apps.html`, `tests/test_marketplace_ui.js`, `tests/test_public_korean_labels.js`, `tests/capture_ui_screens_edge.cjs`, `docs/ui-screens/UI-PLT-10/`(사진 21장), 이 보고서
- 바꾸지 않은 것: 마켓의 다른 필터 동작·UI-PLT-09에서 만든 접는 필터판·필터 수·"미기록" 처리, 서버 코드(`cloud/marketplace.py` 등), `학생용_프로그램/essay.js`의 `resize` 처리, 위에 적은 네 줄 밖의 공개 페이지 문구·구조, 다른 `cloud/site/` 파일, `:root` 토큰, `tokens.css`, `public-home.css`, `docs/design/*`, `graphify-out/`, `.superdesign/`

## 구현 내용

### 1. 수업 자료 필터가 검색 상태에 반영되도록 고침

- `marketplace.js`에 순수 함수 `materialFilterState(subtype, appKind)`를 두었다.
  - `material_subtype`은 받은 하위 유형 그대로, `app_kind`는 하위 유형이 `app`일 때만 받은 앱 종류를 쓴다.
  - 앱이 아닌 하위 유형이면 `app_kind`를 빈 글자로 비운다.
- 공통 필터 `change` 처리에서 기존 값을 읽은 뒤 `Object.assign(state, materialFilterState($('filter-material-subtype')?.value, $('filter-app-kind')?.value));`를 실행한다.
  - 요소가 없어도 `?.`로 안전하게 넘어간다.
  - 그 뒤 기존처럼 `writeHash(); updateFilterCount(); search(true);`를 부르고, `syncControls()` 대신 `applyFilterVisibility()`만 다시 부른다. 입력칸 값을 덮어쓰지 않기 위해서다.
- `applyFilterVisibility()`의 수업 자료 분기에서 `#filter-app-kind-wrap`만 `state.material_subtype !== 'app'`일 때 숨긴다. 즉 "앱 종류"는 하위 유형이 "애플리케이션"일 때만 보인다.
- `searchParams()`의 `subtype`·`app_kind`, `writeHash()`의 `material_subtype`·`app_kind` 키 이름은 그대로다.

### 2. 공개 페이지 영문 머리말을 한국어로

`p.eyebrow` 글자만 바꿨다. class와 위치는 그대로다.

- `school-admin.html`: "SCHOOL ADMINISTRATOR" → "학교 관리자", "SCHOOL OVERVIEW" → "학교 현황"
- `guardian.html`: "FAMILY PORTAL" → "보호자 포털"
- `apps.html`: "THINKGROW APPS" → "생각쑥쑥 앱"

기존 `.eyebrow` 자간은 같은 페이지에 이미 한국어 라벨("보호자 계정", "내 보호자 포털")이 쓰고 있어 그대로 두었다.

### 3. 상단 메뉴가 열린 채 찍히도록 캡처 스크립트 수정

`tests/capture_ui_screens_edge.cjs`만 고쳤다.

- `spec.nav`가 있는 화면은 `Page.captureScreenshot`에 `captureBeyondViewport: false`를 쓴다. 보이는 화면만 찍어 크기 변경(`resize`)을 피한다.
- 기존 "메뉴 열기 → 메뉴 높이가 0보다 클 때까지 기다리기" 코드를 `ensureNavMenuOpen(spec)`로 뺐다. 이미 열려 있으면 다시 누르지 않는다.
- 테마를 바꾼 뒤(`window.ThinkGrowTheme.set`) 메뉴가 닫혔으면 `ensureNavMenuOpen(spec)`로 다시 연다.
- 찍기 직전에 `navMenuOpen(spec)`로 다시 확인하고, 닫혀 있으면 화면 이름과 함께 `throw`한다. 닫힌 사진을 조용히 저장하지 않는다.
- 다른 화면의 캡처 방식(전체 페이지)은 그대로다.

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --test tests/test_marketplace_ui.js` | 10 tests / 10 pass / 0 fail (새 시험 2개 포함) |
| `node --test tests/test_public_korean_labels.js` | 3 tests / 3 pass / 0 fail (새 파일) |
| `node tests/test_firebase_cloud_ui.js` | exit 0, `"passed": true`, checks 28 (`firebaseEmulatorsStarted` 0, `networkRequests` 0, `physicalDevicesTested` 0) |
| `node tests/verify_app_converter_ui.mjs` | exit 0, `{"status":"passed","checks":9,"synthetic_only":true}` |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_design_tokens.py"` | Ran 6 tests, OK |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_marketplace.py"` | Ran 54 tests, OK (시험이 의도적으로 남기는 `marketplace_request_failed action=search` 로그 1줄 외 실패 없음) |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "test_school_admin_dashboard.py"` | Ran 26 tests, OK |

새로 넣은 시험:
- `Marketplace: material subtype and app kind reach the search state`
  - `materialFilterState('pdf','web_app')` → `{material_subtype:'pdf', app_kind:''}`
  - `materialFilterState('app','web_app')` → `{material_subtype:'app', app_kind:'web_app'}`
  - `materialFilterState('', '')` → 둘 다 빈 글자
  - 공통 `change` 처리 소스에 `materialFilterState(`가 있음
- `Marketplace: app kind is shown only for the app subtype`
  - `applyFilterVisibility` 소스에 `filter-app-kind-wrap`과 `material_subtype !== 'app'`이 있음
- `Public page <파일>: eyebrow labels stay Korean` (3개)
  - `school-admin.html`, `guardian.html`, `apps.html`의 모든 `class="eyebrow"` 글자에 `/\b[A-Z]{3,}\b/`가 없음

## 화면 사진

### 상단 메뉴 열림

`node tests/capture_ui_screens_edge.cjs --card UI-PLT-10 --screens teacher-nav-open`

- `docs/ui-screens/UI-PLT-10/teacher-nav-open-light-1280.png`
- `docs/ui-screens/UI-PLT-10/teacher-nav-open-dark-1280.png`
- `docs/ui-screens/UI-PLT-10/teacher-nav-open-light-390.png`
- `docs/ui-screens/UI-PLT-10/teacher-nav-open-dark-390.png`

네 장 모두 "수업하기" 메뉴가 펼쳐진 상태(과제·제출·채점, 수업 설계·공개, 주간 수업 달력, 수업·공동 운영, 일반 과제·알림장, 기존 학급 화면)로 찍혔다.

### 공개 페이지

`node tests/capture_public_screens_edge.cjs --card UI-PLT-10 --pages school-admin,guardian,apps,marketplace`

- `school-admin-{light,dark}-{1280,390}.png`
- `guardian-{light,dark}-{1280,390}.png`
- `apps-{light,dark}-{1280,390}.png`
- `marketplace-{light,dark}-{1280,390}.png`

`school-admin-light-1280.png`에서 "학교 관리자", `guardian-light-1280.png`에서 "보호자 포털", `apps-light-1280.png`에서 "생각쑥쑥 앱"을 확인했다. "학교 현황"은 로그인 뒤 대시보드에 나오므로 정적 시험으로 함께 확인했다.

### 마켓 수업 자료 "애플리케이션" 필터 사진

`docs/ui-screens/UI-PLT-10/marketplace-material-app-light-390.png`

캡처 스크립트에 옵션을 더하지 않고, 같은 Edge CDP 방식의 임시 스크립트를 저장소 밖(임시 폴더)에 만들어 찍은 뒤 지웠다. 이 스크립트는 `tests/capture_public_screens_edge.cjs`와 같은 합성 API 응답(교사 세션, 빈 검색 결과, 결제 꺼짐)을 쓰고, 390×844에서 `#more-filters`를 연 뒤 "수업 자료" 탭 → 하위 유형 "애플리케이션" → 앱 종류 "웹 앱"을 선택하고 보이는 화면만 찍었다.

## 완료 확인

- [x] 시험 통과(실패는 원인과 함께 보고) — 위 표, 실패 0.
- [x] `teacher-nav-open-<light|dark>-<1280|390>.png` 네 장 모두에서 "수업하기" 메뉴가 펼쳐져 보임 — 네 장 직접 확인.
- [x] 마켓 수업 자료 탭에서 하위 유형을 바꾸면 주소에 `material_subtype=`이 생기고 검색 요청에 `subtype=`이 붙음 — 임시 CDP 스크립트로 확인.
  - `#tab=class_material&material_subtype=app`
  - 검색 요청: `/api/marketplace/search?type=class_material&subtype=app&sort=newest&page_size=20`
  - 앱 종류 선택 뒤: `#tab=class_material&material_subtype=app&app_kind=web_app`, 검색 요청에 `app_kind=web_app` 포함
- [x] 하위 유형이 "애플리케이션"일 때만 "앱 종류"가 보임 — 같은 스크립트에서 하위 유형 선택 전 `#filter-app-kind-wrap.hidden=true`, "애플리케이션" 선택 뒤 `false`, "PDF"로 바꾸면 다시 `true`. 사진에도 "하위 유형: 애플리케이션"과 "앱 종류: 웹 앱"이 함께 보임.
- [x] 공개 페이지 세 곳의 머리말이 한국어 — 사진과 `test_public_korean_labels.js`로 확인.
- [x] `.mece/cells/UI-PLT-10/REPORT.md`, 커밋 1개 — 이 문서와 아래 커밋.

## 참고

- `학생용_프로그램/essay.js` 527행의 `resize` 처리는 그대로 두고, 사진 스크립트에서 `captureBeyondViewport: false`로 피했다.
- 서버 코드와 마켓의 다른 필터 동작, 접는 필터판, 필터 수, "미기록" 처리, 결제·공유·컬렉션·변환기 창은 건드리지 않았다.
- `graphify-out/`은 카드의 "건드리지 말 것"에 따라 갱신하지 않았다.
