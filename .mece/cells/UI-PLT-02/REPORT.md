# UI-PLT-02 작업 보고서

## 요약

UI-PLT-01의 토큰 위에서 교사가 매일 쓰는 일곱 화면(대시보드·학급/학생·문제은행·과제·채점/피드백·기록·처음 설정)을 CSS 우선으로 정리했다. 화면마다 제목 → 설명 → 기본 버튼 하나가 먼저 보이게 하고, 대시보드 바로가기는 지표 아래로 모았으며, 채점 화면은 1280px에서 읽기/쓰기 두 열, 390px에서 위아래로 쌓이게 했다. 밝게·어둡게 양쪽에서 읽히도록 화면별 하드코딩 색을 `--tg-*` 토큰으로 바꿨다.

## 브랜치·커밋

- 브랜치: `task/UI-PLT-02-opencode` (분기 기준 `task/UI-PLT-01-opencode` / `0391ffa8c54701eee219adc111c4324eacec780d`)
- 커밋: `task/UI-PLT-02-opencode`의 단일 커밋 `UI-PLT-02: tidy teacher screens with design tokens` (해시는 `git rev-parse HEAD`)

## 바꾼 파일

- `학생용_프로그램/essay.css`: 대시보드·학급/학생·문제은행·과제·채점·기록·설정·도움 요청·알림·분석 규칙을 토큰으로 전환. 교사 화면 기본/보조 버튼 규칙, 지표 4열(1280px)/2열(390px) 격자, 채점 2열 레이아웃, 표 가로 스크롤 래퍼, 동료 평가·음성·OCR 컴포넌트 클래스 추가.
- `학생용_프로그램/essay.js`: `button()`이 기본 버튼에만 `button-primary` 클래스를 붙이도록 변경. 대시보드 바로가기를 지표 아래로 이동. 학급/학생·문제은행·과제·채점·기록 화면의 기본 버튼을 하나만 남기고 나머지를 보조로 전환. 채점 화면 미디어 영역 인라인 스타일 제거.
- `학생용_프로그램/essay-stage2.js`, `essay-stage3.js`: 교사 도구·음성 피드백·OCR·동료 평가의 인라인 하드코딩 색/여백을 클래스로 옮김. 그림판 캔버스의 흰 배경(`#ffffff`)만 펜 가시성을 위해 유지.
- `tests/capture_ui_screens.js`: `SCREENS`에 `teacher-classes`, `teacher-problems`, `teacher-assignments`, `teacher-grading`, `teacher-records`, `teacher-setup` 추가, 합성 제출 seeding(`seedSubmission`)과 교사 화면 이동 도우미 추가.
- `tests/capture_ui_screens_edge.cjs` (새 파일): Playwright가 없을 때 쓰는 Edge CDP 대체 촬영 스크립트. 합성 `tests/device_server.py` 픽스처만 사용.
- `.mece/cells/UI-PLT-02/REPORT.md` (이 문서), `docs/ui-screens/UI-PLT-02/*.png` 28장.

## Audit 요약 (impeccable, Operate)

`/impeccable audit`에 해당하는 CLI 하위 명령이 이 환경에 없어(`detect`만 제공) 스킬의 참조 문서 기준으로 수동 점검했다.

- **고친 것**: 화면별로 흩어져 있던 고정 회색·파랑·노랑을 `--tg-*` 토큰으로 통일. 여러 개가 동시에 채워져 있던 기본 버튼을 화면당 하나로 줄임(대시보드 `수업 도구`/`현황 새로고침`은 둘 다 보조, 학급 `학급 저장`, 문제은행 `문제 저장`, 과제 `배포 확정`, 채점 `채점 완료 저장`, 설정 `다음 단계`/`설정 저장 후 시작` 중 현재 단계 하나). 대시보드 바로가기를 지표 아래 한 묶음으로 이동. 채점 화면을 1280px 좌우 2열·390px 상하 1열로 바꾸고 학생 글 18px/줄간격 1.7 적용. 긴 안내 문단은 위계를 낮추고, 표는 390px에서 표만 가로 스크롤되게 감쌈.
- **남긴 것**: `theme-high-contrast` 블록, 주간 달력, 공통 수업 도구, 학생 도움 상태 색은 이 카드 범위(교사 화면) 밖이거나 고대비 예외라 남겼다. 학생 화면 규칙은 UI-PLT-03 몫이라 건드리지 않았다.
- **스킬 제안과 충돌**: 스킬은 pill 형태 기본 버튼과 eyebrow 라벨을 줄이라고 제안하지만, `docs/design/design-system.md`가 기본 버튼을 accent pill로 정하고 있고 기존 문구·구조 보존이 카드 규칙이므로 디자인 시스템을 따랐다.
- 정적 기준 자체 점수: 접근성 3, 성능 4, 테마 4, 반응형 4, 구현 일관성 3 → 18/20. 렌더링 대비는 Edge 사진으로 확인했다.

## 검증

| 명령 | 결과 |
|---|---|
| `test_firebase_foundation.py` | 15 tests, OK |
| `test_build_patch_anchors.py` | 3 tests, OK |
| `test_design_tokens.py` | 3 tests, OK |
| `node tests/test_essay_browser.js` | 33 pass, 0 fail |
| `node tests/test_firebase_cloud_ui.js` | OK (exit 0) |
| `node tests/test_picture_password_ui.js` | OK (exit 0) |
| `node --check` (essay.js, essay-stage2.js, essay-stage3.js, capture 스크립트 2개) | 통과 |

`test_firebase_foundation.py`는 15개, 나머지 Python 시험도 모두 통과했다. `run_browser_35.js`·`run_stage05_browser.js`는 서버·브라우저 준비가 필요한 시험이라 이 환경에서 실행하지 않았고, 대신 같은 픽스처를 쓰는 `test_essay_browser.js`로 화면 로직을 확인했다.

### 하드코딩 색 전·후 (`essay.css`)

| 종류 | 전 | 후 |
|---|---|---|
| 16진수 | 385 | 268 |
| `rgb()/rgba()` | 17 | 15 |
| `white`/`black` 이름 | 11 | 3 |

남은 값은 대부분 `theme-high-contrast` 예외, 주간 달력, 공통 수업 도구, 학생 도움 상태처럼 이 카드 범위 밖이거나 고대비용이다. 이 카드가 정리한 교사 화면 규칙에는 새 16진수를 쓰지 않았다.

## 화면 사진

`tests/capture_ui_screens.js`는 이 저장소에 Playwright가 없어(`Cannot find module 'playwright'`) 실행할 수 없었다. 새 패키지를 설치하지 않는 규칙에 따라 설치하지 않고, 같은 합성 픽스처를 쓰는 Edge CDP 대체 스크립트로 촬영했다.

```
node tests/capture_ui_screens_edge.cjs
```

- 결과: `docs/ui-screens/UI-PLT-02/`에 **28장** (7화면 × 밝게/어둡게 × 1280/390)
- 화면: `teacher-dashboard`, `teacher-classes`, `teacher-problems`, `teacher-assignments`, `teacher-grading`, `teacher-records`, `teacher-setup`
- 데이터: `tests/device_server.py` 픽스처의 합성 교사·학생 계정과 합성 답안만 사용. 실제 학생 기록·운영 DB를 열지 않았다.
- 확인: 1280/390, 밝게/어둡게에서 화면마다 채워진 기본 버튼 하나, 어두운 화면에서 읽히지 않는 글자 없음, 390px 페이지 가로 스크롤 없음(표는 표 내부만 스크롤), 채점 화면 390px 상하 배치.

## 완료 확인

- [x] Python 시험 3종, node 시험 3종, `node --check` 통과
- [x] `docs/ui-screens/UI-PLT-02/`에 28장
- [x] 화면마다 칠해진 기본 버튼 하나
- [x] 390px 페이지 가로 스크롤 없음, 어두운 화면에서 안 읽히는 글자 없음
- [x] `essay.css` 하드코딩 색 전·후 기록
- [x] `.mece/cells/UI-PLT-02/REPORT.md`, 커밋 1개

## 카드와 다르게 한 것

- **기본 버튼 판정**: 카드 예시는 화면별로 하나를 지정하지만 실제 마크업에는 기본으로 칠해진 버튼이 여러 개였다. `button()`이 기본값(`secondary=false`) 버튼에 `button-primary`를 붙이고, 화면에서 업무상 대표 동작 하나만 기본으로 남기고 나머지를 `secondary`로 바꿨다. 목록 행(`teacher-action-row`), 필터 칩(`teacher-action-filter`), 정렬 컨트롤은 `button()`을 쓰지 않거나 자체 클래스로 칠해져 영향받지 않는다.
- **기록 화면**: 카드 예시의 "저장" 대신, 이 화면에서 실제로 강조할 동작인 `선택 학급 답안·평가 CSV 다운로드`(`a.button`)를 기본으로 두고 이관·비밀번호 버튼은 보조로 내렸다.
- **설정 화면**: `다음 단계`와 `설정 저장 후 시작`은 동시에 보이지 않고 단계에 따라 하나만 노출되므로 화면당 기본 버튼 하나 규칙을 만족한다.
- **화면 사진 경로**: Playwright 미설치로 `tests/capture_ui_screens.js` 대신 `tests/capture_ui_screens_edge.cjs`를 추가해 촬영했다. Playwright 스크립트도 같은 화면 목록으로 확장해 두었고 `node --check`를 통과했다.
- **graphify**: `graphify update .`는 900초 제한을 넘겨 한 번 중단됐고, 잠금 파일을 지운 뒤 백그라운드로 다시 실행해 완료했다(exit 0). 카드의 "건드리지 말 것" 목록에 `graphify-out/`이 있어 그래프 산출물은 커밋하지 않았고, 작업 트리에는 갱신된 캐시만 남아 있다.
- **impeccable 명령**: 이 환경의 CLI는 `detect`만 지원해 `audit`/`polish` 하위 명령을 실행하지 못했다. 스킬 참조 문서의 점검 항목을 수동 적용하고 결과를 위 Audit 요약에 기록했다.
