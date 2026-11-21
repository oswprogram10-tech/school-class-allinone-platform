# 작업 카드 FORMHINT — 빈 칸 확인을 알림창 대신 칸 옆 안내로

근거: `docs/design/ui-issues-2026-11-21.md` 5번(작은 사용성 문제) 중 앞의 두 줄.

## 목표
교사 화면 세 곳에서 필수 칸을 비우고 버튼을 누르면 지금은 가운데 알림창(모달)이 뜬다. 이것을 해당 칸 바로 아래의 안내 글로 바꾸고, 그 칸으로 초점을 옮긴다.
- 수업 집중 모드 시작 — `cloud/site/cloud-class-focus-ui.js` 140~143행
  - `appAlert('과제를 선택해 주세요.')`
  - `appAlert('활동 제목을 입력해 주세요.')`
- 새 투표 열기 — `cloud/site/cloud-vote-ui.js` 138~141행
  - `throw new Error('투표 제목을 적어 주세요.')`
  - 선택지 2~20개
- 수업 만들기 — `cloud/site/cloud-learning-ui.js` 758~759행
  - `throw new Error('수업 이름을 입력해 주세요.')`

또 수업 집중 모드에서 고를 수 있는 과제가 **딱 하나**면 그 과제를 미리 골라 둔다.

## 구현 결정
1. 공통 도우미는 `학생용_프로그램/app-dialog.js`에 둔다.
   - 이 파일은 교사·학생 두 번들에서 가장 먼저 실리고, 알림창 대신 쓰는 화면 안 안내를 이미 맡고 있다.
   - 새 전역 함수:
     ```js
     window.appFieldError = (input, message) => { ... }   // 안내를 달고 input에 초점, true 반환
     window.appFieldErrorClear = input => { ... }
     ```
   - `appFieldError` 동작:
     - `input`에 `aria-invalid="true"`를 단다.
     - 안내 요소 `<p class="app-field-error" role="alert" id="…">`를 만들거나 이미 있으면 글만 바꾼다.
       - 위치: `input`을 감싼 `label`이 있으면 그 label 바로 뒤, 없으면 `input` 바로 뒤.
     - `input.setAttribute('aria-describedby', id)`를 단다. 기존 값이 있으면 공백으로 이어 붙이고 중복은 넣지 않는다.
     - `input.focus()`를 한다.
     - 사용자가 그 칸을 고치면(`input` 또는 `change` 이벤트, 한 번만 등록) 안내를 지우고 `aria-invalid`와 그 id를 뺀다.
   - `input`이 없거나 DOM에 없으면 아무것도 하지 않고 `false`를 반환한다. 이때 부르는 쪽은 기존처럼 `appAlert`로 대신한다.
   - id는 겹치지 않게 만든다. 예: `'app-field-error-' + 증가 번호`.
2. 스타일은 `학생용_프로그램/app-dialog.css`에 둔다.
   - `.app-field-error { margin: 6px 0 0; font-size: 13px; font-weight: 600; color: var(--tg-danger-text, #c0392b); }`
     - 토큰 이름은 `docs/design/tokens.json`에서 실제 위험(오류) 글자색 토큰을 찾아 쓴다. 대체 16진수에는 주석으로 이유를 단다.
   - 들판 유리 화면(어두운 반투명 카드)에서도 읽히는지 확인한다. 어두운 배경용 색이 토큰에 있으면 `:root[data-theme="dark"]`와 `body[data-role="teacher"]:is(.teacher-app-view,.dashboard-view)`에서 그 색을 쓴다.
   - `[aria-invalid="true"]` 칸에는 테두리 색만 위험색으로 준다.
3. 세 화면 고치기:
   - **수업 집중 모드**
     - 과제 미선택이면 `appFieldError(assignmentSelect, '과제를 선택해 주세요.')`, 제목이 비었으면 `appFieldError(titleInput, '활동 제목을 입력해 주세요.')` 후 `return`.
     - `refreshAssignmentOptions()`에서 실제 과제 선택지가 1개면 그 값을 `assignmentSelect.value`로 둔다. 빈 "과제를 선택해 주세요" 항목은 남긴다.
   - **새 투표**
     - 제목이 비었으면 `title`에, 선택지 개수가 틀리면 `optionsText`에 `appFieldError` 후 `return`.
     - `throw`는 쓰지 않는다. 서버 오류는 기존처럼 `throw`/`showError`로 간다.
   - **수업 만들기**: 이름이 비었으면 `newTitle`에 `appFieldError` 후 `return`.
   - 각 화면에서 `window.appFieldError`가 없을 때(옛 번들)를 대비해 `typeof appFieldError === 'function'`이 아니면 기존 동작(appAlert / throw)으로 떨어지게 한다.
4. 서버 쪽 확인, 다른 화면의 오류 처리, `showError`의 모달 동작은 바꾸지 않는다.
5. 파일 줄바꿈은 원래대로 유지한다.

## 테스트
- `tests/test_app_dialog.js`에 `appFieldError` 테스트를 더한다(VM에 최소 DOM 흉내).
  - 안내 요소가 생기고 `role="alert"`, `aria-invalid`, `aria-describedby`가 맞다.
  - 같은 칸에 두 번 부르면 안내가 하나만 있다.
  - 고치면(입력 이벤트) 안내와 속성이 사라진다.
  - DOM에 없는 input이면 `false`를 반환한다.
- `tests/test_firebase_cloud_ui.js`(또는 투표·집중 모듈을 싣는 기존 harness):
  - 투표: 빈 제목으로 '새 투표 열기' → `/api/vote/create` 호출이 없고 안내 글 "투표 제목을 적어 주세요."가 화면에 있다. `appAlert`·`showError` 모달이 쓰이지 않는다.
  - 집중 모드: 과제가 하나뿐이면 미리 선택돼 있다. 과제가 둘이고 고르지 않았으면 시작 API 호출이 없고 안내가 있다.
  - 수업 만들기: harness에서 다루기 어려우면 건너뛰고 보고한다.
  - harness에 투표·집중 모듈이 없으면, 앞 카드 STUCLASS처럼 인자로 필요한 테스트에서만 싣는다.
- 돌릴 검사:
  - `node tests/test_app_dialog.js`
  - `node tests/test_firebase_cloud_ui.js`
  - `node tests/test_prod_bugfix_ui.js`
  - `python -m unittest discover -s tests -p test_utility_modules_x2.py`
  - `python -m unittest discover -s tests -p test_teacher_copy_x4.py`
  - `grep -rln "cloud-vote-ui\|cloud-class-focus-ui" tests`로 찾은 node 테스트
- 전체 CI는 돌리지 않는다.

## 건드리지 말 것
- `학생용_프로그램/essay.css`, `학생용_프로그램/essay.js`. 다른 카드(UTILSHELL, NAVPHONE)가 같은 시기에 고친다.
- 서버 코드, 학생 화면, 다른 모듈의 오류 처리.
- `dist/`, `graphify-out/`, `tmp/`.

## 완료 조건
- 위 검사 통과.
- 세 화면의 빈 칸 확인이 알림창 없이 칸 아래 안내로 나온다.
- 과제가 하나뿐인 집중 모드는 그 과제가 미리 골라져 있다.
