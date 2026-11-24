# 카드 MENU-M8 — '외부 링크·앱' 한 항목

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M8('3. 통합'의 셋째 항목). M7까지 들어 있는 작업 브랜치 `task/MENU-M2-M12-sonnet`에서 이어서 한다.
온라인판 교사 화면만 바꾼다(교실 PC판에는 외부 링크도 앱 목록도 없다). 학생·보호자·학교 관리자 화면, `apps.html`, 서버는 건드리지 않는다.

## 목표
- 교사 메뉴 '수업 자료'의 '외부 수업 링크'와 '앱 목록'을 **'외부 링크·앱'** 한 항목으로 합친다.
- 그 화면에 구역 둘을 둔다: 학급 외부 수업 링크(지금 화면 그대로), 학교에서 함께 쓰는 앱(앱 목록으로 가는 구역).

## 지금 상태 (조사한 사실)
- 외부 수업 링크: `cloud/site/cloud-external-links-ui.js`가 메뉴 항목(`{utility:'external-links', label:'외부 수업 링크', …}`)을 수업 자료 묶음에 넣고, `openUtilityPanel`을 감싸 화면을 그린다(`openExternalLinksUtilityPanel` → 카드 '학급 외부 수업 링크' → `drawTeacher(root, 학급)`). `drawTeacher`는 `root.replaceChildren()`으로 그 카드 안을 통째로 다시 그린다. 같은 파일이 학생 홈에 링크 카드도 붙인다(건드리지 않는다).
- 앱 목록: `cloud/site/cloud-app-launcher-ui.js`가 교사 메뉴(수업 자료 묶음 끝)와 학생 메뉴('앱' 묶음)에 `{href:'/apps.html', label:'앱 목록', …}`을 넣는다. 한 파일에 교사·학생 처리가 같이 있다.
- `apps.html`은 앱과 따로 뜨는 페이지다. 교사·학생·보호자·학교 관리자가 함께 쓰고, 학교 관리자 화면과 로그인 연동 안내 화면도 이 주소를 링크한다. 맨 위에 '교사 화면으로 돌아가기'가 있다. 앱 정보는 `apps-catalog.js`의 정적 목록이고, 교사에게 보이는 앱은 지금 하나다.
- 앱 카드를 그리는 스크립트(`apps.js`)와 모양(`apps.css`)은 교사 앱 묶음에 들어 있지 않다. `apps.css`에는 `body`, `a`, `.panel` 같은 전역 규칙이 있어 그대로 가져오면 교사 화면과 부딪친다.
- `TEACHER_NAV_LAYOUT.prepare`(`학생용_프로그램/essay.js`)의 끝 두 키가 `'u:external-links'`, `'/apps.html'`이다.

## 범위
- 고칠 파일:
  - `cloud/site/cloud-external-links-ui.js`: 메뉴 항목의 이름·설명, 화면에 앱 구역 더하기
  - `cloud/site/cloud-app-launcher-ui.js`: 교사 메뉴에 넣는 부분만 지우기
  - `학생용_프로그램/essay.js`: `TEACHER_NAV_LAYOUT.prepare`에서 `'/apps.html'` 지우기
  - 시험: 아래 '테스트'
- 건드리지 말 것:
  - `cloud/site/apps.html`, `apps.js`, `apps.css`, `apps-catalog.js`
  - 학생 메뉴의 '앱' 묶음, 학생 홈의 외부 링크 카드
  - 외부 링크 화면의 폼 칸 이름·버튼 글자·서버 동작, 카드 제목 '학급 외부 수업 링크'
  - 유틸리티 이름 `external-links`(메뉴 키 `u:external-links`)
  - `scripts/firebase_prepare.py`(묶음에 파일을 더하지 않는다)
  - 서버

## 구현 결정

### 1. 메뉴
- `cloud-external-links-ui.js`의 교사 항목: `{utility:'external-links', label:'외부 링크·앱', description:'외부 수업 링크 게시, 학교 앱 열기'}`.
- `cloud-app-launcher-ui.js`: 교사 메뉴에 넣는 함수와 `teacherNavGroups`를 감싸는 부분을 지운다. 학생 쪽은 그대로 둔다. 파일 맨 위의 실행 조건이 `teacherNavGroups`를 요구하면 학생 쪽에 필요한 것만 요구하게 고친다.
- `essay.js`: `TEACHER_NAV_LAYOUT.prepare`에서 `'/apps.html'`을 지운다.

### 2. 화면
- `openExternalLinksUtilityPanel`이 그리는 순서:
  1. 카드 '학급 외부 수업 링크'(지금 그대로. 학급을 고르지 않았으면 지금의 안내).
  2. 새 카드 `학교에서 함께 쓰는 앱`.
- 새 카드는 '학급 외부 수업 링크' 카드와 따로 만든다(`drawTeacher`가 앞 카드 안을 다시 그려도 지워지지 않게). 학급을 고르지 않았어도 보인다.
- 새 카드의 내용:
  - 안내 한 줄: `학교에서 함께 쓰는 다른 앱은 앱 목록에서 엽니다. 앱 목록 맨 위의 '교사 화면으로 돌아가기'로 돌아올 수 있습니다.`
  - 버튼 `앱 목록 열기`: `navigateTo('/apps.html')`(메뉴 항목이 하던 것과 같다).
- 이 파일의 다른 규칙을 지킨다(`tests/test_utility_modules_x2.py`): 색을 직접 적지 않는다, `section(`·`labelled(` 함수를 새로 만들지 않는다.

## 사용자에게 알릴 것 (검수자가 보고한다)
- 앱 카드를 이 화면 안에 바로 그리지는 않았다. 앱 카드 스크립트와 모양이 교사 앱 묶음에 없고, 모양 파일에 전역 규칙이 있어 그대로 가져올 수 없기 때문이다. 지금은 구역에서 앱 목록 페이지로 간다. 화면 안에 바로 그리려면 묶음에 파일을 더하고 모양을 떼어 내는 일이 따로 필요하다.

## 테스트
- 고칠 시험:
  - `tests/test_z1_screen_cleanup.js` 73~105행 근처: 항목 이름 '외부 링크·앱', 수업 자료 묶음에서의 위치(퀘스트 제작기 바로 다음, 묶음의 마지막).
  - `tests/test_cross_screen_x3.js` 33~43행: 교사 수업 자료 묶음이 `/apps.html` 항목으로 끝난다는 단언을 "교사 메뉴에 `/apps.html` 항목이 없다, 마지막은 외부 링크·앱이다"로 바꾼다. 학생 '앱' 묶음 단언(50~55행)은 그대로 통과해야 한다.
  - `tests/test_app_launcher.js` 434~454행: 교사 쪽 단언을 "교사 메뉴에 넣지 않는다"로 바꾸고 학생 쪽 단언은 그대로 둔다.
  - `tests/test_firebase_cloud_ui.js`의 B20(1350행 근처): 그대로 통과해야 한다. 새 카드 확인을 여기에 더한다.
  - `tests/capture_z1.js`, `tests/capture_cross_screen_x3.js`: 메뉴 이름을 누르는 줄이 있으면 새 이름으로. 실행하지는 않는다.
- 새 확인(위 시험 파일들에 더한다):
  1. 교사 메뉴에 '외부 링크·앱'이 하나 있고 '외부 수업 링크', '앱 목록' 항목이 없다. 설명이 30자 이하다.
  2. 화면에 카드 '학급 외부 수업 링크'와 '학교에서 함께 쓰는 앱'이 이 순서로 있다.
  3. 링크를 저장해 '학급 외부 수업 링크' 카드가 다시 그려져도 앱 카드가 남아 있다.
  4. 학급을 고르지 않았을 때도 앱 카드와 버튼이 있다.
  5. '앱 목록 열기'를 누르면 `/apps.html`로 간다.
  6. 학생 메뉴의 '앱' 묶음과 학생 홈의 외부 링크 카드는 그대로다.
- 실행:
  - `node --test tests/test_z1_screen_cleanup.js tests/test_cross_screen_x3.js tests/test_app_launcher.js tests/test_firebase_cloud_ui.js tests/test_menu_m1.js tests/test_menu_m2.js tests/test_utility_shell.js tests/test_app_dialog.js tests/test_public_korean_labels.js tests/test_prod_bugfix_ui.js`
  - `python -B -m unittest discover -s tests -p "test_utility_modules_x2.py"` (원래 실패하던 `test_no_fixed_colors`는 `cloud-class-showcase-ui.js` 때문이다. 이번에 고친 파일이 목록에 없는지만 본다.)
  - 실행 전에 `tests` 폴더에서 `외부 수업 링크`, `앱 목록`, `apps.html`, `external-links`를 찾아 이 목록에 없는 관련 시험이 있으면 함께 돌린다.
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다.

## 완료 조건
- 교사 메뉴 '수업 자료'에 '외부 링크·앱'이 하나 있고 '외부 수업 링크'·'앱 목록'이 없다.
- 그 화면에 학급 외부 수업 링크와 '학교에서 함께 쓰는 앱' 구역이 있고, '앱 목록 열기'로 앱 목록 페이지에 간다.
- 학생 메뉴와 `apps.html`은 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
