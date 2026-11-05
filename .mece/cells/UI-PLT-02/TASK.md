# UI-PLT-02 교사 웹 화면 정리

## 목표
UI-PLT-01이 만든 토큰·공통 요소 위에서, 교사가 매일 쓰는 화면을 "한 화면에 할 일 하나가 먼저 보이게" 정리하고 밝게·어둡게 모두에서 읽히게 한다. `docs/design/design-system.md`를 먼저 읽는다. **UI-PLT-01 브랜치에서 갈라진다.**

## 대상 화면과 위치 (모두 `학생용_프로그램/` 기준)
| 화면 | 그리는 곳 |
|---|---|
| 대시보드 | `essay.js` 956행 근처 (`render()` 927행의 화면 표 954행) |
| 학급·학생 | `classView` essay.js 1787행 |
| 문제은행 | `problemView` essay.js 1955행 |
| 과제 | `assignmentView` essay.js 2640행 |
| 채점·피드백 | `gradeView` essay.js 2711행, 동료 평가 `essay-stage3.js` 621·706행, 음성 피드백 595행 |
| 기록 | `recordsView` essay.js 2827행 |
| 처음 설정 | `essay-setup.js` 5행, `cloud/site/cloud-account-setup.js` |
| 메뉴 구성 | `teacherNavGroups()` essay.js 164행 |

## 구현 결정
1. **CSS 우선.** 먼저 `essay.css`의 위 화면 규칙을 토큰으로 바꾸고 간격·위계를 정리한다. 마크업을 바꿔야만 정리되는 곳만 JS의 템플릿을 고친다.
2. 마크업을 고칠 때 허용되는 것: 감싸는 요소 추가, class 추가·변경(아래 보존 목록 제외), 요소 순서 변경, 긴 안내 문단을 `<details>`로 접기. 허용되지 않는 것: 이벤트 연결 방식, 상태 변수, API 호출, 보존 목록의 id·class·문구.
3. 각 화면 머리: 제목 → 한 줄 설명 → 기본 버튼 1개(예: 과제 화면은 "과제 만들기"). 기존에 기본 버튼처럼 칠해진 버튼이 여러 개면 하나만 남기고 보조 버튼으로 바꾼다. 어느 버튼이 기본인지 애매하면 멈추고 묻는다.
4. 대시보드: 지표(`.dashboard-metric`)는 한 줄 격자(1280px에서 4열, 390px에서 2열). 바로가기(`.dashboard-toolkit-action`)는 지표 아래 한 묶음.
5. 메뉴: `teacherNavGroups()`의 그룹·항목 **이름과 id는 그대로**, 그룹 안 항목 순서만 자주 쓰는 순으로 바꿀 수 있다. 바꾸면 REPORT에 전후 순서를 적는다.
6. 표(학생 명단, 제출 목록): 390px에서 표만 가로 스크롤(`overflow-x:auto` 감싸기), 페이지 전체는 가로 스크롤 없음.
7. 채점 화면: 학생 글(읽기)과 채점·피드백 입력(쓰기)을 1280px에서 좌우 두 열, 390px에서 위아래. 학생 글 본문은 18px, 줄 간격 1.7.

## 건드리지 말 것
- UI-PLT-01 카드의 보존 목록 전부, 그리고 `firebase_prepare.py`가 찾는 문자열(UI-PLT-01 구현 결정 6). UI-PLT-01이 만든 `must_replace` 덕분에 바꾸면 빌드가 실패한다. 실패하면 문자열을 되돌린다.
- `tests/run_stage05_browser.js`가 찾는 문구: "처음 사용하기", "다음 단계", "설정 저장 후 시작", "학급·학생 관리", "학급 만들기", "학급 저장".
- `tests/run_online_stage2_browser.js`가 찾는 것: `#my-submissions`, `#review-submissions`, `#submission`, `#submission-detail`, `.choice-btn`, `.ordering-item`, `.file-item-card`.
- 학생 화면 규칙(`studentHome`, `studentAnswer` 등)은 UI-PLT-03 몫이다. 이 카드는 건드리지 않는다.
- `cloud/site/`의 공개 페이지 CSS(UI-PLT-04 몫), `cloud/site/index.html`, `graphify-out/`, 배포·푸시.

## 테스트
- `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "<파일명>.py"`: `test_firebase_foundation.py`, `test_build_patch_anchors.py`, `test_design_tokens.py`
- node: `node tests/test_firebase_cloud_ui.js`, `node tests/run_browser_35.js`, `node tests/run_stage05_browser.js`(서버·브라우저 준비가 안 되면 고치지 말고 보고)
- 화면 사진: `tests/capture_ui_screens.js`의 `SCREENS`에 `teacher-dashboard`, `teacher-classes`, `teacher-problems`, `teacher-assignments`, `teacher-grading`, `teacher-records`, `teacher-setup`를 추가(이미 있으면 그대로)하고
  `node tests/capture_ui_screens.js --card UI-PLT-02 --screens teacher-dashboard,teacher-classes,teacher-problems,teacher-assignments,teacher-grading,teacher-records,teacher-setup`

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] `docs/ui-screens/UI-PLT-02/`에 28장
- [ ] 화면마다 칠해진 기본 버튼이 하나
- [ ] 390px에서 페이지 가로 스크롤 없음, 어두운 화면에서 안 읽히는 글자 없음
- [ ] `essay.css`의 남은 하드코딩 색 개수(전·후)를 REPORT에 기록
- [ ] `.mece/cells/UI-PLT-02/REPORT.md`, 커밋 1개
