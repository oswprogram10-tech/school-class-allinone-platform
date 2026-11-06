# UI-PLT-14 교사 앱 클라우드 모듈의 기본 창 바꾸기

## 목표
교사 앱 번들에 함께 들어가는 `cloud/site/cloud-*-ui.js` 모듈의 기본 창 43곳을 UI-PLT-12의 `appConfirm`/`appAlert`/`appPrompt`로 바꾼다. 이 모듈들은 `scripts/firebase_prepare.py`의 `essay_bundle()`로만 불러오고, 번들 맨 앞에 `app-dialog.js`가 있다(UI-PLT-12).

| 파일 | confirm | alert | prompt |
|---|---|---|---|
| `cloud/site/cloud-learning-ui.js` | 10 | | 2 |
| `cloud/site/cloud-guardian-teacher-ui.js` | 6 | | |
| `cloud/site/cloud-ai-tutoring-ui.js` | 1 | 1 | 3 |
| `cloud/site/cloud-wellbeing-ui.js` | 3 | | |
| `cloud/site/cloud-seating-ui.js` | 3 | | |
| `cloud/site/cloud-backup-ui.js` | 3 | | |
| `cloud/site/cloud-adaptive-diagnostics-ui.js` | 2 | | 1 |
| `cloud/site/cloud-network-diagnostics-ui.js` | 2 | | |
| `cloud/site/cloud-class-showcase-ui.js` | 1 | 1 | |
| `cloud/site/cloud-class-points-ui.js` | 1 | | 1 |
| `cloud/site/cloud-class-focus-ui.js` | | 2 | |

**`task/UI-PLT-13-opencode`에서 갈라진다**(UI-PLT-13 커밋 뒤). UI-PLT-13이 없고 UI-PLT-12만 있으면 `task/UI-PLT-12-opencode`에서 갈라지고 REPORT에 적는다. UI-PLT-12도 없으면 건너뛴다.

먼저 읽을 것: `.mece/cells/UI-PLT-12/TASK.md`, `학생용_프로그램/app-dialog.js`, `scripts/firebase_prepare.py`의 `essay_bundle()`.

## 구현 결정
- 바꾸는 규칙은 UI-PLT-12의 4번과 같다(`confirm` → `await appConfirm(x,{okLabel,danger})`, `alert` → `appAlert(x)`, `prompt(a,b)` → `await appPrompt(a,{value:b,okLabel})`, 뒤 처리 유지, okLabel 2~6자 동사, danger는 되돌리기 어려운 것만, `async` 아닌 함수는 반환값을 동기로 쓰지 않을 때만 `async`로).
- 이 모듈들이 번들 밖에서 단독으로 불러와지는 페이지가 있는지 `cloud/site/*.html`에서 확인한다. 있으면 그 페이지에도 `app-dialog.js`·`app-dialog.css`를 연결해야 하므로 멈춰서 보고한다(지금 확인으로는 없다).
- `cloud/site/market-confirm.js`와 마켓 파일은 건드리지 않는다.

## 건드리지 말 것
- 각 동작의 API 호출, 확인 뒤의 동작, 안내 문장.
- `cloud/site/cloud-games.js` 등 게임 화면, 마켓 파일, `학생용_프로그램/`(UI-PLT-12·13 몫; 버그 수정만 예외로 REPORT에 이유).
- 서버 코드, `:root` 토큰, `docs/design/*`, `graphify-out/`, `.superdesign/`, 배포·푸시.

## 테스트
- `tests/test_app_dialog.js`의 `CONVERTED` 목록에 위 열한 파일을 더한다.
- 기존 시험 흉내 정리: `tests/test_firebase_cloud_ui.js` 58행(`confirm:()=>true,prompt:()=> '검토 메모'`)에 `appConfirm:async()=>true, appAlert(){}, appPrompt:async()=> '검토 메모'`를 더한다. `tests/test_network_diagnostics_ui.js` 등 다른 시험도 같은 방식. 시험이 `confirm` 호출 횟수를 셌다면 `appConfirm`을 세게 바꾼다.
- 실행해서 통과할 것:
  - `node --test tests/test_app_dialog.js`
  - `node tests/test_firebase_cloud_ui.js`, `node tests/test_network_diagnostics_ui.js`, `node tests/test_essay_browser.js`
  - `tests/` 안에서 위 열한 파일 이름을 담은 다른 `.js` 시험도 모두(`grep -l`로 찾아 목록을 REPORT에)
  - Python: `test_design_tokens.py`, `test_firebase_backup_modules.py`, `test_firebase_foundation.py`(실패하면 두 번 더 돌려 보고)
- 화면 사진은 필요 없다(창 모양은 UI-PLT-12와 같다). 대신 REPORT에 파일별 바꾼 곳과 okLabel·danger 표를 적는다.

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] 열한 파일에 기본 창 호출이 없음
- [ ] `.mece/cells/UI-PLT-14/REPORT.md`(파일별 표 포함), 커밋 1개
