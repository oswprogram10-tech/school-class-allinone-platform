# UI-PLT-03 학생 웹 화면 정리

## 목표
학생이 태블릿·크롬북에서 로그인하고, 과제를 고르고, 글을 써서 내는 흐름을 큰 글씨·큰 버튼으로 단순하게 정리한다. 밝게·어둡게 모두. `docs/design/design-system.md`를 먼저 읽는다. **UI-PLT-02 브랜치에서 갈라진다**(같은 `essay.css`를 쓰므로 순서대로).

## 대상 화면과 위치 (`학생용_프로그램/` 기준)
| 화면 | 그리는 곳 |
|---|---|
| 로그인(학생 ID + 6자리 접속 코드) | `essay.html`의 `#login-form` (클라우드 빌드에서 `cloud_student_page`가 문구·입력칸을 바꿈) |
| 그림 비밀번호 로그인 | `#picture-login`, `initPictureLogin` essay.js 787행, 화면 844행 |
| 과제 목록(학생 첫 화면) | `studentHome` essay.js 2861행 |
| 코스 | `studentCoursesView` essay.js 3155행 |
| 글쓰기·제출 | `studentAnswer` essay.js 3910행 |
| 오프라인 임시 저장 | essay.js 622~741행, `essay-offline.js` |
| 도움 요청 | `help-request-widget.js` |

## 구현 결정
1. UI-PLT-02의 구현 결정 1·2(CSS 우선, 허용·금지 마크업 변경)를 그대로 따른다.
2. 학생 화면 글자: 본문 18px, 버튼 글자 16px 600, 버튼·선택지 높이 48px 이상.
3. 로그인: 입력칸 두 개와 "로그인" 버튼만 먼저 보이게. 안내 문단은 입력칸 아래 `--tg-text-muted` 한 줄, 그 밖의 설명은 `<details>`로 접는다. 그림 비밀번호는 보조 버튼으로 전환.
4. 과제 목록: 과제마다 카드 하나(제목, 마감, 상태 배지). 상태 배지 색: 제출 전 `--tg-warning-soft`, 제출함 `--tg-accent-soft`, 마감 지남 `--tg-danger-soft`. 1280px 2열, 390px 1열.
5. 글쓰기: 문제·지시문 → 입력칸 → 저장 상태 줄 → "제출" 기본 버튼 순. 입력칸 최소 높이 40vh, 글자 18px, 줄 간격 1.7. 오프라인 임시 저장 상태는 저장 상태 줄에 같은 자리로 표시(새 위치를 만들지 않는다).
6. 선택형(객관식·순서·짝짓기·빈칸) 요소의 id·class는 그대로, 크기와 간격만 키운다.

## 건드리지 말 것
- UI-PLT-01 보존 목록, `firebase_prepare.py`가 찾는 문자열(특히 학생 `essay.html`의 "선생님이 알려준 학생 ID와 접속 코드를 입력하세요.", 접속 코드 `<label>` 전체, "로그인 버튼이 계속 비활성 상태라면…" 문단).
- `tests/run_online_stage2_browser.js`, `tests/run_firebase_preview.js`, `tests/run_foundation_browser.js`, `tests/run_curriculum_browser.js`가 찾는 id·class(`#student-login`, `.choice-btn`, `.ordering-item`, `.file-item-card`, `#my-submissions`, `.entry-card`, `[data-assignment-id]` 등).
- `tests/test_picture_password_ui.js`, `tests/test_student_service_worker.js`가 찾는 문구.
- `sw.js`(서비스 워커)와 오프라인 저장 로직, 교사 화면 규칙(UI-PLT-02 몫), 공개 페이지, 배포·푸시.

## 테스트
- Python: `test_firebase_foundation.py`, `test_build_patch_anchors.py`, `test_design_tokens.py` (실행 방법은 UI-PLT-01과 같음)
- node: `node tests/test_picture_password_ui.js`, `node tests/test_student_service_worker.js`, `node tests/run_online_stage2_browser.js`, `node tests/run_foundation_browser.js`(서버·브라우저 준비가 안 되면 보고)
- 화면 사진: `SCREENS`에 `student-login`, `student-picture-login`, `student-home`, `student-courses`, `student-answer`를 추가하고
  `node tests/capture_ui_screens.js --card UI-PLT-03 --screens student-login,student-picture-login,student-home,student-courses,student-answer`

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] `docs/ui-screens/UI-PLT-03/`에 20장
- [ ] 390px에서 버튼·선택지 높이 48px 이상, 가로 스크롤 없음
- [ ] `.mece/cells/UI-PLT-03/REPORT.md`, 커밋 1개
