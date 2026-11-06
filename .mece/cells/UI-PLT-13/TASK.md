# UI-PLT-13 학생 앱 나머지 파일의 기본 창 바꾸기

## 목표
UI-PLT-12가 만든 `appConfirm`/`appAlert`/`appPrompt`로 `학생용_프로그램/`의 나머지 기본 창 27곳을 바꾼다.

| 파일 | confirm | alert | prompt |
|---|---|---|---|
| `학생용_프로그램/essay-extra.js` | 6 | | 4 |
| `학생용_프로그램/essay-stage2.js` | 2 | 1 | |
| `학생용_프로그램/essay-stage3.js` | 2 | | 2 |
| `학생용_프로그램/essay-foundation.js` | 2 | | |
| `학생용_프로그램/inquiry.js` | 3 | | 1 |
| `학생용_프로그램/worksheet.js` | 1 | | |

**`task/UI-PLT-12-opencode`에서 갈라진다**(UI-PLT-12가 끝나 커밋된 뒤 시작). UI-PLT-12 커밋이 없으면 이 카드는 건너뛴다.

먼저 읽을 것: `.mece/cells/UI-PLT-12/TASK.md`, `학생용_프로그램/app-dialog.js`.

## 구현 결정
- 바꾸는 규칙은 UI-PLT-12의 4번과 같다.
  - `confirm(x)` → `await appConfirm(x, { okLabel, danger })`
  - `alert(x)` → `appAlert(x)`
  - `prompt(a, b)` → `await appPrompt(a, { value: b, okLabel })`. `null` 확인, 빈 값 확인, 길이 확인 같은 뒤 처리는 그대로 둔다.
  - okLabel은 문장의 동작을 2~6자 동사로, danger는 삭제·지우기·정지·되돌리기 어려운 것만.
  - 호출부가 `async` 함수 밖이면 그 함수를 `async`로 바꾼다. 그 함수의 반환값을 다른 곳이 동기로 쓰면 바꾸지 말고 멈춰서 보고한다.
- `inquiry.html`, `worksheet.html`에는 UI-PLT-12가 이미 `app-dialog.js`·`app-dialog.css`를 연결했다. 빠져 있으면 UI-PLT-12 방식대로 더한다.
- `worksheet.html`은 `--tg-*` 토큰이 없다. 창이 시스템 색 대체값으로 읽을 수 있게 보이는지 사진으로 확인한다.

## 건드리지 말 것
- 각 동작의 API 호출, 확인 뒤의 동작, 안내 문장.
- `학생용_프로그램/game-entry.js` 등 게임 화면, `학생용_프로그램/essay.js`(UI-PLT-12 몫), `cloud/site/`(UI-PLT-14 몫).
- `app-dialog.js`·`app-dialog.css`는 버그가 있을 때만 고치고 REPORT에 이유를 적는다.
- 서버 코드, `:root` 토큰, `docs/design/*`, `graphify-out/`, `.superdesign/`, 배포·푸시.

## 테스트
- `tests/test_app_dialog.js`의 `CONVERTED` 목록에 위 여섯 파일을 더한다. `node --test tests/test_app_dialog.js`
- 기존 시험이 `confirm`/`prompt` 흉내를 쓰면 UI-PLT-12처럼 `appConfirm`/`appAlert`/`appPrompt` 흉내를 더한다(`tests/test_essay_browser.js` 1064행 근처 `h.context.prompt` 흉내는 `appPrompt`도 같은 답을 내게 한다).
- 실행해서 통과할 것:
  - `node --test tests/test_app_dialog.js`
  - `node tests/test_essay_browser.js`, `node tests/test_inquiry_student_entry.js`, `node tests/test_student_inquiry_home.js`, `node tests/test_picture_password_ui.js`, `node tests/test_essay_offline.js` (파일이 `node --test` 방식이면 그렇게)
  - Python: `test_design_tokens.py`, `test_essay_workflow.py`, `test_jigsaw_inquiry.py`, `test_essay_stage4.py`
- 화면 사진: `docs/ui-screens/UI-PLT-13/`에 `worksheet-dialog-light-390.png`(활동지 화면에서 확인 창), `inquiry-prompt-dark-390.png`(탐구 화면에서 입력 창). 개발자 도구에서 불러 찍어도 된다. 방법은 REPORT에 적는다.

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] 여섯 파일에 기본 창 호출이 없음
- [ ] 활동지 화면(토큰 없음)에서도 창 글자·버튼이 읽힘
- [ ] `.mece/cells/UI-PLT-13/REPORT.md`, 커밋 1개
