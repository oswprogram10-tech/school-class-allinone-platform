# UI-PLT-04 작업 보고서

## 요약

`cloud/site/`의 공개 페이지 9개를 하나의 토큰 파일로 통일하고 밝게·어둡게 전환을 넣었다. 새 `cloud/site/tokens.css`에 `tokens.json`의 토큰 전부와 공통 기본 요소(body·버튼·입력칸·카드·알림·표·초점·`.theme-toggle`)를 두고, 9개 페이지가 기존 CSS보다 먼저 이 파일을 읽는다. 페이지별 CSS 11개는 색·글꼴·간격을 `--tg-*` 토큰으로 바꾸거나 읽기 쉽게 다시 썼다. 대상 CSS의 하드코딩 색은 16진수 309개 / `rgba()` 11개 / 색 이름 2개에서 6개 / 0개 / 0개로 줄었고, 남은 6개는 `cloud-games.css`의 고대비 테마 예외다. 빈 상태 카드의 테두리, 어두운 화면에서 보이지 않던 활성 탭, 모바일 헤더 넘침도 함께 고쳤다.

## 브랜치·커밋

- 브랜치: `task/UI-PLT-04-opencode` (분기 기준 `task/UI-PLT-01-opencode` / `0391ffa8c54701eee219adc111c4324eacec780d`)
- 커밋: `UI-PLT-04: unify public pages on shared design tokens` 단일 커밋 (해시는 `git rev-parse HEAD`)

## 바꾼 파일

- `cloud/site/tokens.css` (새 파일, 216줄): `tokens.json`의 고정 토큰·`themed.light` 전체, `:root[data-theme="dark"]` 어두운 값, 공통 기본 요소(body·제목·링크·버튼·입력칸·카드·알림·표·`:focus-visible`), `[hidden]`, `::placeholder`, `.theme-toggle`. `essay.css`(UI-PLT-01)와 같은 값.
- `cloud/site/school-admin.css`: 토큰 기반으로 다시 씀. 헤더·표·상태 배지·빈 상태·폼·버튼. `.status`는 알림 테두리를 물려받지 않도록 기본 알림 규칙에서 제외(빈 상태 pill 테두리 제거).
- `cloud/site/guardian.css`, `cloud/site/guardian-extra.css`: 토큰 기반으로 다시 씀. 활성 탭에 inset 선을 넣어 어두운 화면에서도 구분되게 하고, 메시지 말풍선·가정통신문 카드·초대 폼을 정리.
- `cloud/site/notifications.css`: 토큰 기반으로 다시 씀. 비활성 버튼은 `surface-2`/`muted`로 읽히게 하고, 표·빈 상태·필터 행을 정리.
- `cloud/site/public-home.css`: 레거시 변수(`--ink`, `--peach`, `--sienna`, `--font-serif` 등)를 `--tg-*`로 연결. Noto Serif KR 제거. 헤더·히어로·카드 간격 유지.
- `cloud/site/marketplace.css`: 토큰화. `.market-status`를 muted로, 480px 이하에서 세션 pill을 작게, `[hidden]` 기본 규칙으로 숨겨진 “다음 페이지”·“자료 신고 검토”가 보이지 않게 함.
- `cloud/site/offline-register.css`, `cloud/site/cloud-preview.css`, `cloud/site/apps.css`: 토큰화. 오프라인 등록 상단 여백으로 고정 토글을 피하고, 앱 빈 상태 pill을 왼쪽 정렬.
- `cloud/site/cloud-games.css`: 토큰화. 모바일(600px 이하) 헤더를 grid로 바꿔 링크 3개와 토글이 겹치지 않게 함. 고대비 예외 6개는 유지.
- HTML 9개(`school-admin`, `guardian`, `notifications`, `downloads`, `marketplace`, `offline-register`, `online-scope`, `apps`, `cloud-games`): `<head>`에 `/tokens.css`(cloud-games 제외)와 `/학생용_프로그램/theme.js`를 기존 CSS보다 먼저 넣고, `#theme-toggle` 버튼을 추가. `cloud-games.html`은 카드 지시대로 `essay.css` 토큰을 그대로 쓰고 토글만 추가.
- `tests/test_design_tokens.py`: `test_public_tokens_match`, `test_public_pages_load_tokens_first`, `test_cloud_games_uses_essay_tokens_and_theme` 추가(총 6개).
- `tests/capture_public_screens.js` (새 파일): Playwright 촬영 스크립트. 다이얼로그 자동 닫기, `/api/essay/session`·`/api/marketplace/*` 합성 응답.
- `tests/capture_public_screens_edge.cjs` (새 파일): Playwright가 없을 때 쓰는 Edge CDP 대체 촬영 스크립트. 같은 합성 응답·다이얼로그 처리.
- `.mece/cells/UI-PLT-04/REPORT.md` (이 문서), `docs/ui-screens/UI-PLT-04/*.png` 36장.

## Audit 요약 (impeccable, Operate)

`/impeccable audit`·`/impeccable polish`에 해당하는 CLI 하위 명령이 이 환경에 없어(`detect`만 제공) 스킬의 참조 문서 기준으로 수동 점검했다. 모든 화면은 Operate 모드로 봤다.

- **고친 것**
  - 페이지마다 다르던 색·글꼴·버튼 모양을 `tokens.css` 하나로 모음. 밝게/어둡게 양쪽에서 본문·보조 글자 대비 확보.
  - 상태를 색만으로 전달하지 않도록 기존 문구(`상태`, `세션 만료`, `교사 로그인 필요` 등)를 그대로 두고 대비만 조정.
  - 빈 상태 카드가 알림 스타일을 물려받아 빈 테두리 pill처럼 보이던 문제 수정(`.status` 분리).
  - `[hidden]`이 페이지 CSS에 덮여 숨겨진 컨트롤이 보이던 문제 수정(marketplace의 “다음 페이지”, “자료 신고 검토”).
  - 어두운 화면에서 활성 탭이 배경과 붙어 보이던 문제를 inset 선으로 해결.
  - 390px에서 헤더 링크가 넘치던 marketplace·cloud-games·online-scope 헤더 정리.
  - 키보드 초점을 `:focus-visible` + `--tg-focus`로 통일.
- **남긴 것**
  - `cloud-games.css`의 고대비 테마 `#000/#fff/#ddd/#ff0` 6개는 사용자가 고른 고대비 모드의 정의라 유지(보고서에 예외로 기록).
  - `cloud/site/index.html`은 카드 지시대로 수정하지 않음(`public-home.css` 변경으로 모양은 함께 바뀜).
  - `essay.css`(UI-PLT-01)는 이 카드에서 건드리지 않음. `cloud-games.html`도 토큰 파일을 새로 읽지 않고 기존 `essay.css`를 그대로 씀.
  - 인쇄 전용 규칙, 게임 캔버스 색, 서비스 워커·오프라인 저장 로직은 범위 밖이라 유지.
- **스킬 제안과 충돌**
  - 스킬은 pill 버튼을 줄이고 조밀한 간격을 권하지만, `docs/design/design-system.md`가 기본 버튼을 accent pill로 정하고 카드가 토큰 값을 그대로 요구해 디자인 시스템을 따랐다.
  - 스킬의 “빈 상태에 큰 일러스트” 제안은 카드의 “모양·배치만, 문구 유지” 조건과 맞지 않아 넣지 않았다.
- 정적 기준 자체 점수: 접근성 4, 성능 4, 테마 4, 반응형 4, 구현 일관성 3 → 19/20. 렌더링 대비는 Edge 사진으로 확인.

## 검증

| 명령 | 결과 |
|---|---|
| `test_design_tokens.py` | 6 tests, OK |
| `test_firebase_foundation.py` | 15 tests, OK |
| `test_guardian_engagement_attendance.py` | 63 tests, 1 failure (`test_indexes_cover_attendance_and_expire_translation_drafts`, UI-PLT-01 브랜치에서도 동일하게 실패하는 기존 문제) |
| `node tests/verify_app_converter_ui.mjs` | 9 checks, passed |
| `node tests/verify_offline_registration_ui.mjs` | 9 checks, passed |
| `node tests/test_marketplace_ui.js` | 4 pass, 0 fail |
| `node tests/test_app_launcher.js` | 통과 (exit 0) |
| `node --check tests/capture_public_screens.js`, `node --check tests/capture_public_screens_edge.cjs` | 통과 |
| `scripts/firebase_prepare.prepare()` | 성공, `dist/firebase/hosting`에 `tokens.css`·`학생용_프로그램/theme.js` 포함 |
| `node tests/capture_public_screens_edge.cjs` | 36장 촬영, exit 0 |

`test_guardian_engagement_attendance.py`의 남은 실패는 `cloud/firestore.indexes.json`의 `attendanceRecords` 색인이 시험 기대값과 다른 문제로, 이 카드에서 색인 파일을 바꾸지 않았고 UI-PLT-01 브랜치(`0391ffa8`)에서도 똑같이 재현된다. 이 카드가 건드린 `guardian-extra.css`의 미디어 쿼리 표기는 시험의 리터럴 기대값(`@media(max-width:760px)`)에 맞춰 두어 해당 UI 시험은 통과한다.

### 하드코딩 색 전·후 (대상 CSS 11개)

| 종류 | 전 | 후 |
|---|---|---|
| 16진수 | 309 | 6 |
| `rgb()/rgba()` | 11 | 0 |
| `white`/`black` 이름 | 2 | 0 |

남은 6개는 `cloud-games.css`의 고대비 테마(`#000`, `#fff`, `#ddd`, `#ff0`) 예외다. 대상 CSS: `school-admin.css`, `guardian.css`, `guardian-extra.css`, `notifications.css`, `public-home.css`, `downloads.css`, `marketplace.css`, `offline-register.css`, `cloud-preview.css`, `apps.css`, `cloud-games.css`.

## 화면 사진

Playwright가 없어(`Cannot find module 'playwright'`) `tests/capture_public_screens.js`는 실행할 수 없었다. 같은 합성 응답을 쓰는 Edge CDP 대체 스크립트로 촬영했다.

```
node tests/capture_public_screens_edge.cjs
```

- 결과: `docs/ui-screens/UI-PLT-04/`에 **36장** (9페이지 × 밝게/어둡게 × 1280/390)
- 화면: `school-admin`, `guardian`, `notifications`, `downloads`, `marketplace`, `offline-register`, `online-scope`, `apps`, `cloud-games`
- 데이터: 정적 빌드(`dist/firebase/hosting`)만 로컬로 띄우고, 로그인·마켓 API는 합성 응답으로 대체. 실제 학생·교사 기록, 운영 DB, 운영 서버를 열지 않았다.
- 촬영 보정: 마켓플레이스·앱 화면이 로그인으로 튕기지 않도록 `/api/essay/session`(합성 교사), `/api/marketplace/search`(빈 목록), `/api/marketplace/payments/config`, `/api/marketplace/reports`만 응답을 대체했다. `alert`/`confirm` 다이얼로그는 자동으로 닫는다. 제품 코드·API는 바꾸지 않았다.
- 확인: 1280/390 모두 가로 스크롤 없음, 밝게/어둡게 본문·보조 글자 대비 확보, 활성 탭·상태 배지 구분, 빈 상태 카드에 불필요한 테두리 없음, 모바일 헤더 링크 겹침 없음.

## 완료 확인

- [x] `tokens.css`에 `tokens.json`의 토큰 전부와 공통 기본 요소, `.theme-toggle`
- [x] 9개 페이지 모두 기존 CSS보다 먼저 토큰을 읽고, 8개는 `/tokens.css`, `cloud-games.html`은 `essay.css` 사용
- [x] 9개 페이지 모두 밝게·어둡게 전환(`#theme-toggle`) 동작
- [x] Python 시험 2종 통과, guardian 시험은 기존 색인 실패 1건만 남음
- [x] node 시험 4종 통과, `node --check` 2건 통과
- [x] `docs/ui-screens/UI-PLT-04/`에 36장
- [x] `.mece/cells/UI-PLT-04/REPORT.md`, 커밋 1개

## 카드와 다르게 한 것

- **화면 사진 경로**: Playwright 미설치로 `tests/capture_public_screens.js` 대신 `tests/capture_public_screens_edge.cjs`를 추가해 촬영했다. Playwright 스크립트에도 같은 9페이지·합성 응답을 넣고 `node --check`를 통과시켰다.
- **cloud-games.html 토큰 파일**: 카드 3이 “`essay.css`가 이미 토큰을 가지므로 `tokens.css`를 넣지 않는다”고 정해, 이 페이지만 `/tokens.css` 없이 `theme.js`와 토글만 넣었다.
- **미디어 쿼리 표기**: `guardian-extra.css`의 두 `@media`를 기존 시험이 요구하는 리터럴 `@media(max-width:760px)`로 되돌렸다. 화면 동작은 같고, 시험을 위해 파일 안에서 이 두 곳만 공백 없는 표기를 쓴다.
- **빈 상태 테두리**: `tokens.css`의 공통 알림 규칙에서 `.status`를 제외해, 상태 문구만 있는 빈 pill에 테두리가 생기지 않게 했다. 클래스 이름과 문구는 그대로다.
- **고대비 예외**: `cloud-games.css`의 고대비 테마 6개 색은 토큰으로 바꾸지 않았다. 사용자가 고른 고대비 모드의 정의이기 때문이다.
- **`[hidden]`·placeholder**: 페이지 CSS가 `display`를 덮어 숨김 속성이 무시되던 곳이 있어 `tokens.css`에 `[hidden] { display: none !important; }`를 넣었다. `::placeholder` 색도 토큰으로 통일했다.
- **레거시 변수**: `public-home.css`·`apps.css`의 기존 변수 이름(`--ink`, `--peach`, `--sienna`, `--font-serif` 등)은 지우지 않고 `--tg-*`를 가리키게 했다. 다른 페이지·스크립트가 변수 이름을 참조해도 깨지지 않게 하기 위함이다.
- **배포 산출물**: `scripts/firebase_prepare.py`로 `dist/firebase`를 만들어 촬영에만 썼고, `dist/`는 커밋하지 않았다. 운영 배포·푸시는 하지 않았다.
- **graphify**: `graphify update .`를 실행했지만 `graphify-out/` 변경은 카드의 “건드리지 말 것” 목록에 따라 커밋하지 않았다.
