---
feature_id: shell-navigation
reviewed_commit: 177c82a99e95bf41a1396ef5c2501c2d6796aeb4
environments: [local, cloud, offline-conditional]
entrypoints: [학생용_프로그램/essay.js, 서버/essay_bundle_manifest.py, 서버/start_server.py, scripts/firebase_prepare.py, cloud/site/cloud-learning-ui.js]
public_contracts: [leaveCurrentView, navigateTo, essay_script_paths, mountPicturePasswordScreen, serve_essay_bundle, essay_bundle]
read_first:
  - 학생용_프로그램/essay.js에서 작업할 화면 함수와 leaveCurrentView
  - 서버/essay_bundle_manifest.py
  - tests/test_essay_browser.js
allowed_edits:
  - 학생용_프로그램/essay*.js 원본(산출물 essay-app.js는 제외)
  - 학생용_프로그램/teacher-meadow.js, meadow-scene.js
  - 학생용_프로그램/teacher-sidebar.js, teacher-sidebar.css
  - 서버/essay_bundle_manifest.py
  - cloud/site/cloud-learning-ui.js
  - 아래 related_checks의 시험
invariants:
  - 역할별 essay-app.js는 산출물이라 직접 고치지 않는다
  - 화면은 서버 인가를 대신하지 않는다
  - 로컬과 온라인의 시작 스크립트 순서가 같다(온라인 추가분은 뒤에)
  - beforeNavigate가 실패하면 이동·cleanup·화면 교체를 하지 않는다
deploy_paths:
  - "로컬: 서버/start_server.py serve_essay_bundle"
  - "Hosting: scripts/firebase_prepare.py essay_bundle"
  - "학생 오프라인: 학생용_프로그램/essay-offline.js, service worker 캐시"
quick_checks:
  - node --test tests/test_essay_browser.js tests/test_picture_password_ui.js tests/test_teacher_meadow_reveal.js
  - python -B -m unittest discover -s tests -p test_essay_assets.py
related_checks: [tests/test_essay_browser.js, tests/test_teacher_sidebar.js, tests/test_essay_assets.py, tests/test_picture_password_ui.js, tests/test_teacher_meadow_reveal.js, tests/test_essay_offline.js, tests/test_student_service_worker.js, tests/test_firebase_cloud_ui.js, tests/run_browser_35.js]
---

# 공통 화면·내비게이션

교사·학생 화면은 공통 classic script `학생용_프로그램/essay.js`를 사용한다. 시작 스크립트 순서는 `서버/essay_bundle_manifest.py`의 `essay_script_paths(teacher)` 한 곳에 있고, 로컬 `serve_essay_bundle`과 온라인 `essay_bundle`이 같이 쓴다(W2, PR #12). 역할별 `essay-app.js`는 산출물이므로 직접 수정하지 않는다. 온라인 어댑터 `cloud/site/cloud-learning-ui.js`는 전역 화면 함수를 재할당·래핑하고 빌드 때 문자열을 치환하므로 순서와 환경 차이를 확인한다. 근거: [W2 보고서](../../../.mece/cells/STAB-W2-SHELL-20261110/REPORT.md), [감사 §4, §5.2, §6.1](../../architecture-stabilization-plan-2026-11-09.md).

화면을 떠날 때는 `leaveCurrentView()`를 쓴다. `beforeNavigate`를 기다리고, 실패하면 이동·`cleanup`·화면 교체를 하지 않으며 두 훅을 남긴다. 성공하면 `cleanup`을 한 번 실행하고 훅을 초기화한다(`studentAnswer`만 `keepCleanup`). 학급 선택, 이전 학생 버튼, `essay-extra.js`, `cloud/site/*-ui.js`의 비슷한 코드는 의미가 달라 아직 이 함수를 쓰지 않는다. 기존 URL, 세션·API·오류, 늦은 응답의 학급 격리, 저장 중 이동·재인증·오프라인 복구·revision 충돌을 보존한다. 서버 인가를 화면으로 옮기지 않는다. 관련 시험은 front matter와 [검증 안내](../validation.md).

| 작업 유형 | 편집 원본·심볼 | 함께 확인할 경계 / 검사 |
|---|---|---|
| 메뉴 구성 | [essay.js](../../../학생용_프로그램/essay.js) `teacherNavGroups`, `studentNavGroups`, `renderPrimaryNav` | 양 역할 메뉴 및 [화면 시험](../../../tests/test_essay_browser.js). 열린 위쪽 메뉴는 창 스크롤·크기 변경 시 닫힘 |
| 교사 메뉴 단계·잠금 | [essay.js](../../../학생용_프로그램/essay.js) `TEACHER_NAV_STEPS`·`TEACHER_NAV_NEEDS`·`teacherNavGate`, `loadTeacherReadiness`, `primaryNavItem` | 판정은 저장된 자료(`teacher-readiness`: 교실 PC `essay_curriculum.py`, 온라인 `learning_extensions.py`)와 문항 수로만 한다. 읽기 전·실패 때는 잠그지 않는다. '나중에 하기'는 localStorage `thinkgrow-curriculum-later:<user.id>`에만 둔다. 이미 만든 문항·과제·탐구 활동·수업·학습 경로가 있거나 공동 교사 학급이 있으면 잠그지 않는다(`TEACHER_NAV_OPEN_IF`, `facts.shared`). 잠금은 화면 안내이며 서버 거절 규칙은 그대로다. 메뉴 판이 열려 있으면 다시 그리기는 닫힐 때 한다. [시험](../../../tests/test_menu_m2.js) |
| 교사 화면 항목 메뉴 | [teacher-sidebar.js](../../../학생용_프로그램/teacher-sidebar.js)·[teacher-sidebar.css](../../../학생용_프로그램/teacher-sidebar.css), essay.js `renderPrimaryNav`·`hidePrimaryNav` | 교사 페이지(`교사용_프로그램/essay.html`)만 읽는다. 위쪽 메뉴는 그대로 두고, ‘오늘’을 뺀 화면에서 `.workspace-content`/`.utility-view`의 맨 바깥 카드(`h2`를 가진 자식)가 2개 이상이면 그 목록을 옆(1100px 이상)이나 위 칩 줄(그보다 좁을 때)에 보이고, 고른 카드만 보이게 한다(나머지에 `tsb-off`). 다시 그려지면 같은 제목의 카드를, 같은 화면에 새 카드가 생기면 그 카드를 보인다. ‘전체 보기’는 localStorage `thinkgrow-teacher-cards=all`. 브라우저 회귀 시험은 교사 쪽을 이 값으로 시작한다. CSS는 모두 `body[data-role="teacher"]` 범위. 카드에 `h2`가 없으면 목록에 나오지 않고 늘 보인다. 숨은 카드 안으로 가는 `focus()`·`scrollIntoView()`·`#` 링크·코드로 연 `<details>`는 그 카드를 먼저 보인다. 줄마다 제목 낱말로 고른 아이콘(같은 목록에서 겹치면 첫 글자)과 개수(제목의 개수 표시, 또는 `LISTS`에 적은 목록 카드의 항목 수)가 붙고, 넓은 화면에서는 `.tsb-fold`로 아이콘 기둥(`body.tsb-rail`, `--tsb-w: 68px`)으로 접는다(localStorage `thinkgrow-teacher-card-rail`). 목록 카드의 항목 표시가 바뀌면 `LISTS`의 선택자도 같이 고친다. 결과를 다른 카드 목록에 남기는 교사 동작은 `globalThis.TeacherSidebar?.choose('<카드 제목>')`을 부른다(학생 페이지에서는 아무 일도 하지 않음). 새 동작을 더할 때도 같은 방식으로. [시험](../../../tests/test_teacher_sidebar.js), [설계 메모](../../design/teacher-sidebar-card-2026-12-07.md) |
| 화면 전환 | 같은 파일 `leaveCurrentView`, `render`, `navigateTo` | 위 계약; 학급 변경과 저장 실패 경로 |
| 답안·채점 이탈 | 같은 파일 `studentAnswer`, `gradeView` | 저장 guard·타이머/리스너 정리; [오프라인 시험](../../../tests/test_essay_offline.js) |
| 분리된 화면 | [essay-picture-password.js](../../../학생용_프로그램/essay-picture-password.js) `mountPicturePasswordScreen` | 의존성은 인자로만 받고 `{dispose, ready}` 반환; 떠난 뒤 늦은 응답 무시. [시험](../../../tests/test_picture_password_ui.js) |
| 스크립트 추가·순서 | [essay_bundle_manifest.py](../../../서버/essay_bundle_manifest.py) `essay_script_paths` | 로컬·온라인 순서 일치 [시험](../../../tests/test_essay_assets.py); 온라인 추가분은 공통 순서 뒤 |
| 온라인 번들·어댑터 | [firebase_prepare.py](../../../scripts/firebase_prepare.py) `essay_bundle`, [cloud-learning-ui.js](../../../cloud/site/cloud-learning-ui.js) | 문자열 치환·추가 스크립트와 [cloud UI 시험](../../../tests/test_firebase_cloud_ui.js) |
| 교사 로그인 전환 | [teacher-meadow.js](../../../학생용_프로그램/teacher-meadow.js) `play`, [meadow-scene.js](../../../학생용_프로그램/meadow-scene.js) `playLanding` | 전환은 실제 시간 기준, 4초 안에 대시보드 표시(PR #13). [시험](../../../tests/test_teacher_meadow_reveal.js) |
| 교사 유리 단계·메뉴 렌즈 | [teacher-meadow.js](../../../학생용_프로그램/teacher-meadow.js) `markGlassTier`, [teacher-nav-lens.js](../../../학생용_프로그램/teacher-nav-lens.js) `slide`, `essay.css`의 교사 유리 토큰(`--glass-blur*`, `--glass-sat*`, `--glass-frost`) | 들판이 가장 낮은 단계(또는 사진 대체)면 `body[data-glass-tier="low"]`, 배경을 걷으면 뗌. 렌즈는 폭을 한 번만 바꾸고 미끄러짐은 transform만. [렌즈 시험](../../../tests/test_teacher_nav_lens.js), [토큰 시험](../../../tests/test_design_tokens.py) |
| 들판 유리 굴절·결로·물결 (리퀴드 글래스 B1~B6) | [meadow-scene.js](../../../학생용_프로그램/meadow-scene.js) 합성 셰이더 `readPanels`·`stampWipe`·`readRipples`, [teacher-meadow.js](../../../학생용_프로그램/teacher-meadow.js) `panelRects`·`condenseOn`·`ripple`, [teacher-glass-lens.js](../../../학생용_프로그램/teacher-glass-lens.js), `essay.css` `.teacher-hero-fade` | 판 굴절·물결 셰이더는 high(`refract`)만. 판 목록은 고대비·투명도 줄이기·대비 높이기에서 빈 목록. SVG 렌즈는 크롬 계열에서만 스크립트로 붙임(CSS에 `url()` 금지). 결로는 대시보드 첫 화면·안개 날만. 물결은 `essay.js`의 4곳에서 `TeacherMeadow.ripple`. [닦기·물결 시험](../../../tests/test_meadow_glass_wipe.js), [렌즈 시험](../../../tests/test_teacher_glass_lens.js), 기록: [분석 보고서](../../design/liquid-glass-reference-analysis-2026-12-07.md) |
| 교사 조작 부품 (단추 누름·스위치·슬라이더·길게 누르기 메뉴, G1~G4) | [teacher-controls.js](../../../학생용_프로그램/teacher-controls.js) `makeSwitch`·`makeSlider`·`menuTarget`·`openMenu`·`animator`, [teacher-controls.css](../../../학생용_프로그램/teacher-controls.css), `essay.css` TGLASS 채움 색 | 교사 화면(`교사용_프로그램/essay.html`)에서만 불러옴. 확인 체크는 스위치로 안 바꿈(`isConfirmation`). 슬라이더는 숫자 칸의 보조라서 숫자 칸에 input 이벤트를 냄. 메뉴 항목은 원래 단추의 `click()`을 부름. 접힌 칸 안 단추·입력칸·링크는 메뉴에서 뺌. 고대비는 원래 부품 [시험](../../../tests/test_teacher_controls.js), 기록: [glisse 분석](../../design/glisse-components-analysis-2026-12-07.md) |
| 교사 위쪽 메뉴 맞추기 (설정·학생 QR 겹침) | [teacher-header-fit.js](../../../학생용_프로그램/teacher-header-fit.js) `fit`, `essay.css` "Header fit"(1100px 교사 규칙 바로 뒤) | 1100px보다 넓을 때 메뉴가 가운데 칸보다 넓으면(`scrollWidth > clientWidth`) 먼저 `.header-inner.thdr-tight`로 로고 옆 "교사 배움터"를 숨기고, 그래도 넘치면 `.thdr-wrap`으로 메뉴를 둘째 줄로 내린다(1100px 이하 규칙과 같은 배치). 너비를 미리 정하지 않고 재므로 이름 길이·글자 크기(화면 맞춤)가 바뀌어도 맞음. 메뉴가 이미 자기 줄에 있으면(1100px 이하·휴대폰 띠) 손대지 않음. 클래스는 body가 아니라 `.header-inner`에 붙임(body 클래스 감시와 맞물려 되풀이되지 않게). [시험](../../../tests/test_teacher_header_fit.js) |
| 교사 유리 부품 (탭 렌즈·학생 찾기·점수 −/+·아래 채점 판, H1~H4) | [teacher-glass-parts.js](../../../학생용_프로그램/teacher-glass-parts.js) `makeSegment`·`makeCombo`·`makeSheet`·`detents`·`settle`, [teacher-controls.js](../../../학생용_프로그램/teacher-controls.js) `stepper`·`stepValue`, [teacher-controls.css](../../../학생용_프로그램/teacher-controls.css) | 교사 화면에서만 불러옴(`teacher-controls.js` 다음). 학생 찾기는 숨긴 `select`(`.tc-combo-native`)가 값을 그대로 지니고 change를 냄. 탭 줄은 다시 그려지므로 렌즈 위치를 `memory`에 기억. 채점 판이 켜지면(`body.tc-sheet-on`, 760px 이하) `#workspace`의 흐림은 `::before`로 옮김(고정 판이 `#workspace` 안에 갇히지 않게). 판 손잡이 제목은 `data-title`(CSS `::after`). [시험](../../../tests/test_teacher_glass_parts.js) |
| 교사 글 칸 (`/`로 검색 칸 찾기, 한 줄 칸 지우기 ×, K1·K2) | [teacher-fields.js](../../../학생용_프로그램/teacher-fields.js) `isSearchBox`·`isClearable`·`typing`·`placeAfter`, [teacher-controls.css](../../../학생용_프로그램/teacher-controls.css) `.tc-slash`·`.tc-clear` | 교사 화면에서만 불러옴(`teacher-glass-parts.js` 다음). 검색 칸은 칸 이름(라벨·aria-label·placeholder)에 "검색·찾기"가 있거나 `type="search"`이거나 학생 찾기 칸. 새 검색 칸을 만들 때 이름에 "검색"을 넣으면 `/`가 그 칸으로 감. × 표시는 하나만 있고 쓰는 칸의 뒤(라벨이 있으면 라벨 뒤)로 옮겨 다님. 지우기는 `execCommand('delete')`(안 되면 값 비우고 input·change). 지우면 안 되는 칸에는 `data-no-clear`. [시험](../../../tests/test_teacher_fields.js) |
| 오프라인 자산 | [essay-offline.js](../../../학생용_프로그램/essay-offline.js) | 학생 번들·[service worker 시험](../../../tests/test_student_service_worker.js), HTTPS·재연결 조건 |

현재 공통 순서: `app-dialog.js` → (학생만 `essay-offline.js`) → `essay.js`, `essay-dashboard.js`, `essay-weekly-calendar.js`, `essay-problem.js`, `essay-ai-authoring.js`, `essay-student-answer.js`, `essay-student-home.js`, `essay-student-courses.js`, `essay-extra.js`, `essay-toolkit.js`, `essay-picture-password.js` → (교사만 `essay-setup.js`, `qrcode.min.js`) → `essay-foundation.js`, `essay-curriculum.js`, `essay-stage2.js`, `essay-stage3.js`, `essay-stage4.js`. 온라인은 그 뒤 cloud 전용 스크립트를 붙이고 일부 원본 문자열을 치환한다.

다음 화면 분리 후보는 `cloud-learning-ui.js`가 재할당하는 `coursesView`이며, 명시적 어댑터를 함께 도입한다.
