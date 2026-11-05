# UI-PLT-03 작업 보고서

## 요약

학생이 태블릿·크롬북에서 로그인하고 과제를 골라 글을 써서 내는 흐름을 CSS 우선으로 정리했다. 로그인은 입력칸 두 개와 `로그인` 버튼이 먼저 보이고, 900px 이하에서는 로그인 폼이 이야기 패널보다 위에 온다. 과제 목록은 카드 하나에 제목·마감·상태 배지가 보이게 하고 1280px 2열, 700px 이하 1열로 바꿨다. 글쓰기 화면은 문제 → 입력칸 → 저장 상태 줄 → `제출하기` 순으로 재배치했고, 본문 18px·버튼 16px/600·터치 대상 48px 이상을 적용했다. 밝게·어둡게 양쪽에서 읽히지 않던 4단계 진행 막대와 기본 버튼 색도 토큰으로 바로잡았다.

## 브랜치·커밋

- 브랜치: `task/UI-PLT-03-opencode` (분기 기준 `task/UI-PLT-02-opencode` / `9902502b71a52f6e12c1137bd176196d0bd2c7ac`)
- 커밋: `UI-PLT-03: tidy student screens with design tokens` 단일 커밋 (해시는 `git rev-parse HEAD`)

## 바꾼 파일

- `학생용_프로그램/essay.css`: 학생 화면 전용 절 추가(로그인 순서·48px 입력/버튼·개인정보 접기, 과제 카드 2열/1열·상태 배지, 코스 단원·차시 구분, 글쓰기 입력칸 40vh·18px·1.7, 저장 상태 줄·제출 우선 버튼 줄, 도움 요청 위젯, 선택형 56px). 4단계 진행 막대(`.student-step-bar`, `.step-item`)와 기본 `button`/입력칸 색을 `--tg-*` 토큰으로 바꿔 어두운 화면 대비를 확보.
- `학생용_프로그램/essay.js`: 과제 카드에 `data-activity-state`(pending/submitted/revision/past/scheduled) 추가. 글쓰기 화면의 저장 상태·글자 수를 `student-answer-status`, 버튼을 `student-answer-actions`로 묶고 `제출하기`를 맨 앞에 배치. 이벤트·API·상태 변수는 그대로.
- `학생용_프로그램/essay.html`: 로그인 화면 개인정보 문단을 `<details class="login-privacy-details">개인정보 안내</details>`로 접음. 문구·id·class는 유지.
- `tests/capture_ui_screens.js`: `SCREENS`에 `student-picture-login`, `student-home`, `student-courses`, `student-answer` 추가. 로그인 부팅 오버레이가 사라진 뒤 촬영하도록 대기.
- `tests/capture_ui_screens_edge_student.cjs` (새 파일): Playwright가 없을 때 쓰는 Edge CDP 대체 촬영 스크립트. 합성 `tests/device_server.py` 픽스처만 사용.
- `.mece/cells/UI-PLT-03/REPORT.md` (이 문서), `docs/ui-screens/UI-PLT-03/*.png` 20장.

## Audit 요약 (impeccable, Operate)

`/impeccable audit`에 해당하는 CLI 하위 명령이 이 환경에 없어(`detect`만 제공) 스킬의 참조 문서 기준으로 수동 점검했다.

- **고친 것**: 로그인 화면에서 입력·버튼 외 설명을 접고(`개인정보 안내`), 900px 이하에서 폼을 먼저 보이게 함. 과제 카드의 상태를 색만이 아니라 `data-activity-state`와 배지 문구로 함께 전달. 제출 화면의 행동 순서를 문제 → 답안 → 저장 상태 → 제출로 정리하고 제출 버튼 하나만 채움. 390px에서 버튼을 세로로 쌓고 페이지 가로 스크롤을 없앰. 어두운 화면에서 흰 배경 위 흰 글자로 읽히지 않던 진행 막대 4단계와 기본 버튼/입력칸을 토큰으로 교체.
- **남긴 것**: 그림판 캔버스의 흰 배경은 펜 가시성을 위해 유지. 고대비(`theme-high-contrast`) 예외와 인쇄 전용 규칙은 이 카드 범위 밖이라 유지. 교사 화면·공개 페이지·서비스 워커·오프라인 저장 로직은 건드리지 않았다.
- **스킬 제안과 충돌**: 스킬은 pill형 기본 버튼을 줄이라고 제안하지만 `docs/design/design-system.md`가 기본 버튼을 accent pill로 정하고 있어 디자인 시스템을 따랐다. 카드가 요구한 48px 터치 대상과 큰 본문 글씨도 스킬의 조밀한 기본값보다 우선했다.
- 정적 기준 자체 점수: 접근성 4, 성능 4, 테마 4, 반응형 4, 구현 일관성 3 → 19/20. 렌더링 대비는 Edge 사진으로 확인했다.

## 검증

| 명령 | 결과 |
|---|---|
| `test_firebase_foundation.py` | 15 tests, OK |
| `test_build_patch_anchors.py` | 3 tests, OK |
| `test_design_tokens.py` | 3 tests, OK |
| `node tests/test_essay_browser.js` | 33 pass, 0 fail |
| `node tests/test_picture_password_ui.js` | OK (exit 0) |
| `node tests/test_student_service_worker.js` | OK (exit 0) |
| `node --check` (essay.js, capture 스크립트 2개) | 통과 |
| `node tests/run_online_stage2_browser.js` | 실행 불가: `MODULE_NOT_FOUND playwright` |
| `node tests/run_foundation_browser.js` | 실행하지 않음(서버·Playwright 준비 필요) |

`run_online_stage2_browser.js`는 이 저장소에 Playwright가 없어 시작 단계에서 멈췄다. 새 패키지를 설치하지 않는 규칙에 따라 설치하지 않았고, 같은 픽스처를 쓰는 `test_essay_browser.js`와 Edge 촬영으로 학생 화면 로직·레이아웃을 확인했다.

### 하드코딩 색 전·후 (`essay.css`)

| 종류 | 전 | 후 |
|---|---|---|
| 16진수 | 268 | 263 |
| `rgb()/rgba()` | 15 | 13 |
| `white`/`black` 이름 | 3 | 3 |

줄어든 값은 진행 막대의 `#ffffff`, 기본 버튼 hover `#2a2b2e`, 입력칸 테두리 `#bcbdb6`, `#fff` 등 이번에 토큰으로 바꾼 자리다. 남은 값은 고대비 예외, 그림판 캔버스, 인쇄·게임 등 카드 범위 밖 규칙이다.

## 화면 사진

Playwright가 없어(`Cannot find module 'playwright'`) `tests/capture_ui_screens.js`는 실행할 수 없었다. 같은 합성 픽스처를 쓰는 Edge CDP 대체 스크립트로 촬영했다.

```
node tests/capture_ui_screens_edge_student.cjs
```

- 결과: `docs/ui-screens/UI-PLT-03/`에 **20장** (5화면 × 밝게/어둡게 × 1280/390)
- 화면: `student-login`, `student-picture-login`, `student-home`, `student-courses`, `student-answer`
- 데이터: `tests/device_server.py` 픽스처의 합성 학생 `phone-test`와 합성 과제·답안만 사용. 실제 학생 기록·운영 DB를 열지 않았다.
- 촬영 보정: 로그인 애니메이션이 끝나고 부팅 오버레이가 사라진 뒤 촬영. 그림 비밀번호 화면은 픽스처에 `picture-catalog` 경로가 없어 합성 그림 12개를 DOM에 넣어 촬영. 코스 화면도 픽스처에 공개 수업이 없어 `offeringCard()`와 같은 class로 합성 수업 한 개를 넣어 촬영. 두 경우 모두 화면 코드·API를 바꾸지 않았다.
- 확인: 1280px 과제 카드 2열·390px 1열, 390px 페이지 가로 스크롤 없음, 로그인 폼이 이야기 패널보다 위, 입력·버튼 48px 이상, 글쓰기 본문 18px·줄간격 1.7·입력칸 40vh, 저장 상태 줄 아래에 `제출하기` 우선, 밝게/어둡게에서 읽히지 않는 글자 없음.

## 완료 확인

- [x] Python 시험 3종, node 시험 3종, `node --check` 통과 (Playwright 시험은 미설치로 실행 불가 보고)
- [x] `docs/ui-screens/UI-PLT-03/`에 20장
- [x] 390px에서 버튼·선택지 높이 48px 이상, 페이지 가로 스크롤 없음
- [x] `.mece/cells/UI-PLT-03/REPORT.md`, 커밋 1개

## 카드와 다르게 한 것

- **개인정보 문단 접기**: 카드 3의 "그 밖의 설명은 `<details>`로 접는다"에 따라 로그인 폼의 개인정보 문단을 `<details class="login-privacy-details">`로 감쌌다. 문구와 기존 `.login-privacy` class는 그대로 두었다.
- **모바일 순서**: 900px 이하에서 `.login-panel`을 `order:-1`로 올려 폼을 먼저 보이게 했다. 마크업 순서는 바꾸지 않았다.
- **상태 배지**: 카드가 지정한 세 상태(제출 전·제출함·마감 지남)를 CSS만으로 구분하려고 `data-activity-state`를 추가했다. 기존 `data-activity-kind`·`data-activity-id`·`data-assignment-id`는 유지했고, 상태 계산은 기존 변수(`submitted`, `past`, `scheduled`, `revision`)를 그대로 읽는다.
- **진행 막대·기본 버튼 토큰화**: 어두운 화면에서 `.step-item`의 `rgba(255,255,255,.55)`·`#ffffff`와 기본 버튼의 `#fff`/`#2a2b2e`가 흰 글자와 겹쳐 읽히지 않았다. 카드의 "밝게·어둡게 모두" 조건을 지키려고 `--tg-*` 토큰으로 바꿨다. 이 기본 버튼 규칙은 학생 로그인·그림 로그인·일부 보조 화면에도 적용되지만, UI-PLT-02의 기본/보조 버튼 체계와 같은 accent 색이라 화면 간 충돌은 없다.
- **화면 사진 경로**: Playwright 미설치로 `tests/capture_ui_screens.js` 대신 `tests/capture_ui_screens_edge_student.cjs`를 추가해 촬영했다. Playwright 스크립트에도 같은 5개 화면을 추가하고 `node --check`를 통과시켰다.
- **그림 비밀번호·코스 합성 데이터**: 픽스처에 해당 API/공개 수업이 없어 촬영용으로만 합성 그림·합성 수업을 DOM에 넣었다. 제품 코드와 API 응답은 바꾸지 않았다.
- **graphify**: `graphify update .`는 이 저장소 규모(약 3.4만 파일) 때문에 오래 걸려, 카드의 "건드리지 말 것" 목록에 따라 `graphify-out/` 변경은 커밋하지 않았다.
