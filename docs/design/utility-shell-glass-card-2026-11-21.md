# 작업 카드 UTILSHELL — 대시보드에서 연 도구 화면이 밝은 기본 스타일로 나오는 문제

근거: `docs/design/ui-issues-2026-11-21.md` 2번.

## 증상
교사가 대시보드(오늘)에서 바로 도구 화면을 열면 화면 전체가 흰 머리글·흰 카드의 기본 스타일로 나온다. 도구 화면은 수업 집중 모드, 익명 투표·룰렛, 함께 탐구실(관제실) 등이다.
같은 화면을 다른 업무 화면(예: 과제 내기)에서 열면 들판 배경·반투명 유리 카드로 제대로 나온다.

## 원인 (확인함)
- 유리 스타일은 `body`의 클래스에 달려 있다(`학생용_프로그램/essay.css` 5743행부터).
  - 대시보드: `dashboard-view`
  - 그 밖의 화면: `teacher-app-view`
- `teacher-app-view`는 `render(view)`만 켜고 끈다(`학생용_프로그램/essay.js` 2007행).
- 도구 화면은 `openUtilityPanel` → `mountUtilityShell`(1566행)로 열린다. 이 경로는 `render`를 거치지 않는다.
- 대시보드에서 도구 화면을 열면 `leaveCurrentView()`가 대시보드 정리 함수를 부른다(2223행). 이 함수가 `dashboard-view`를 지운다.
- 그런데 `teacher-app-view`는 아무도 켜지 않는다. 그래서 두 클래스가 다 없는 상태가 되어 기본(밝은) 스타일로 나온다.
- 업무 화면에서 열면 이전 `render`가 켜 둔 `teacher-app-view`가 남아 있어서 우연히 맞게 나온다.

## 구현 결정
1. `mountUtilityShell`의 교사 분기(`role !== 'student'`)에서 머리글·도구막대를 그리기 전에 아래 두 가지를 한다.
   - `document.body?.classList?.add('teacher-app-view')`
   - `document.body?.classList?.remove('teacher-work-view')`
   - 도구 화면은 `render`의 업무 화면 목록(`classes`, `problems`…)에 들지 않는다. 그래서 `teacher-work-view`는 꺼 두는 것이 `render`와 같은 규칙이다.
   - 학생 분기는 건드리지 않는다.
2. `render(view)`의 기존 토글(2005~2007행)은 그대로 둔다. 대시보드로 돌아가면 `render('dashboard')`가 `teacher-app-view`를 끄고 대시보드가 `dashboard-view`를 다시 켠다. 이 흐름이 지금처럼 동작하는지 테스트로 확인한다.
3. CSS는 바꾸지 않는다. 이미 `body.teacher-app-view` 규칙이 도구 화면 카드까지 덮는지는 업무 화면에서 연 스크린샷으로 확인했다(`PC-1280/04-…`, `09-…`).
4. 파일 줄바꿈(CRLF 등)은 원래대로 유지한다.

## 테스트
- 새 테스트를 둔다. 이미 essay.js와 도구 모듈을 싣는 node harness를 쓰고, 위치는 `tests/test_firebase_cloud_ui.js` 또는 같은 harness를 쓰는 기존 파일이다.
  - 교사 harness에서 `document.body`에 `dashboard-view`만 둔 상태로 시작한다.
  - `openUtilityPanel('vote', …)` 또는 다른 교사 도구 하나를 열면 `teacher-app-view`가 있고 `dashboard-view`, `teacher-work-view`는 없어야 한다.
    - 실제 대시보드 정리 함수가 돌게 하려면 `cleanup`에 `dashboard-view` 제거를 넣어 흉내 내도 된다.
  - 이어서 `render('dashboard')`를 부르면 `teacher-app-view`가 없어야 한다.
  - 학생 harness에서 도구 화면을 열면 `teacher-app-view`가 생기지 않는다.
  - harness의 `document.body`에 classList가 없으면 그 harness에 최소한으로 추가한다.
- 돌릴 검사:
  - `node tests/test_firebase_cloud_ui.js`
  - `node tests/test_prod_bugfix_ui.js`
  - `node tests/test_app_dialog.js`
  - `python -m unittest discover -s tests -p test_utility_modules_x2.py`
  - `python -m unittest discover -s tests -p test_teacher_copy_x4.py`
- 전체 CI와 브라우저 촬영은 하지 않는다. 브라우저 확인은 검수자가 한다.

## 건드리지 말 것
- `essay.css`, 서버 코드, 학생 화면 경로, 다른 모듈.
- `dist/`, `graphify-out/`, `tmp/`.

## 완료 조건
- 위 검사 통과.
- 대시보드에서 바로 연 도구 화면에서 `body.teacher-app-view`가 켜진다.
