# UI-PLT-12 작업 보고

- 브랜치: `task/UI-PLT-12-opencode`
- 시작점: `codex/app-converter-release-20261104` (`84b6d9b2`)
- 작업 폴더: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-12-opencode`
- 커밋: 이 보고서를 포함한 커밋 1개 (푸시·병합·배포 없음)

## 구현 요약

1. **`학생용_프로그램/app-dialog.js` (신규)**
   - `cloud/site/market-confirm.js`와 같은 동작(확인 `true`, 취소·Esc·닫힘 `false`, `alertOnly`, `danger`, `prompt`)을 옮겼다.
   - `createAppDialog({dialog,title,message,field,input,ok,cancel})`가 `ask`를 돌려주고, `window.createAppDialog`로 노출한다.
   - 창은 HTML에 넣지 않고 `appConfirm`/`appAlert`/`appPrompt`를 처음 부를 때 한 번만 `document.createElement`로 만들어 `document.body`에 붙인다. `innerHTML`은 쓰지 않는다.
   - 전역: `window.appConfirm`, `window.appAlert`, `window.appPrompt` (prompt는 글 또는 `null`).
2. **`학생용_프로그램/app-dialog.css` (신규)**
   - 최대 440px, 화면 폭 - 32px, textarea 최소 88px, 오른쪽 정렬 버튼, 44px 높이, `.app-dialog-ok.is-danger` 빨간 계열, `::backdrop`.
   - 색은 `--tg-*` 토큰만 쓰고, 토큰이 없는 `worksheet.html`을 위해 `Canvas`·`CanvasText`·`ButtonFace`·`ButtonText`·`GrayText`만 대체값으로 썼다. 16진 색 없음.
3. **연결**
   - `학생용_프로그램/essay.html`, `교사용_프로그램/essay.html`, `학생용_프로그램/inquiry.html`, `학생용_프로그램/worksheet.html` head에 `app-dialog.css` 링크.
   - `inquiry.html`·`worksheet.html`에 `app-dialog.js` defer 스크립트를 페이지 스크립트보다 앞에 둠.
   - `scripts/firebase_prepare.py`의 `essay_bundle()`와 `서버/start_server.py`의 `serve_essay_bundle()`에서 교사·학생 목록 맨 앞에 `학생용_프로그램/app-dialog.js`를 넣었다.
4. **`학생용_프로그램/essay.js` 20곳**
   - 19개 `confirm` → `await appConfirm(x,{okLabel,danger})`, 1개 `alert` → `appAlert(x)`.
   - 문장·API 호출·확인 뒤 동작은 그대로. `async`가 아니던 `단계별 예시 적용` 콜백만 `async`로 바꿨다.
   - 표:

| 행(근처) | 동작 | okLabel | danger |
|---|---|---|---|
| 2044 | CSV 명부 추가 | 추가하기 | |
| 2098 | 접속 코드 변경 | 코드 변경 | ✓ |
| 2104 | 로그인 종료·코드 재발급 | 재발급 | ✓ |
| 2110 | 학생 로그인 정지 | 정지 | ✓ |
| 2136 | 문제 보관 | 보관 | |
| 2389 | 평가 항목을 단계별 예시로 바꾸기 | 바꾸기 | |
| 2566 | 성취기준 5개 초과 알림 | (appAlert) | |
| 2847 | 과제 배포 | 배포하기 | |
| 3417 | 기기 오프라인 보관본 삭제 | 삭제 | ✓ |
| 3623 | 기기 수업·첨부 삭제 | 삭제 | ✓ |
| 3670 | 기기 수업·첨부 삭제 | 삭제 | ✓ |
| 3906 | 일정 삭제 | 삭제 | ✓ |
| 4218 | 기기 오프라인 보관본 삭제 | 삭제 | ✓ |
| 4649 | 답안 제출 | 제출하기 | |
| 4659 | 기기 답안 새 버전 저장 | 저장하기 | |
| 4670 | 기기 보관 답안 불러오기 | 불러오기 | |
| 4671 | 기기 보관본 지우기 | 지우기 | ✓ |
| 4723 | 오프라인 자료 지우고 로그아웃 | 지우고 로그아웃 | ✓ |
| 4723 | 현재 입력 저장 후 로그아웃 | 로그아웃 | ✓ |
| 4723 | 공동 기기 답안·보관본 지우기 | 지우기 | ✓ |

## 바꾼 파일

- `학생용_프로그램/app-dialog.js` (신규)
- `학생용_프로그램/app-dialog.css` (신규)
- `학생용_프로그램/essay.js`
- `학생용_프로그램/essay.html`, `학생용_프로그램/inquiry.html`, `학생용_프로그램/worksheet.html`
- `교사용_프로그램/essay.html`
- `scripts/firebase_prepare.py`, `서버/start_server.py`
- `tests/test_app_dialog.js` (신규)
- 기존 시험 흉내 보강: `tests/test_essay_browser.js`, `test_essay_offline.js`, `test_week_calendar.js`, `test_firebase_cloud_ui.js`, `test_picture_password_ui.js`, `test_student_inquiry_home.js`
- `docs/ui-screens/UI-PLT-12/` 사진
- `.mece/cells/UI-PLT-12/REPORT.md`

`학생용_프로그램/game-entry.js`, `cloud/site/cloud-games.js` 등 게임 화면, `cloud/site/market-confirm.js`, 마켓 파일, 서버 API 코드, 토큰, `graphify-out/`, `.superdesign/`은 건드리지 않았다.

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --test tests/test_app_dialog.js` | 5 tests, 5 pass, 0 fail |
| `node tests/test_essay_browser.js` | 47 tests, 47 pass |
| `node tests/test_essay_offline.js` | 21 tests, 21 pass |
| `node tests/test_week_calendar.js` | 8 tests, 8 pass |
| `node tests/test_firebase_cloud_ui.js` | `passed: true`, `checks: 28` |
| `node tests/test_student_inquiry_home.js` | 6 tests, 6 pass (추가 확인) |
| `node tests/test_picture_password_ui.js` | 통과 (추가 확인) |
| `python ... test_design_tokens.py` | Ran 6 tests, OK |
| `python ... test_essay_workflow.py` | Ran 19 tests, OK (594.380s; 첫 실행은 600s 제한에 걸려 중단됐으나 -v 재실행에서 전체 통과) |
| `python ... test_firebase_foundation.py` | Ran 15 tests, OK (34.363s) |
| `python scripts/firebase_prepare.py --output dist/firebase-UI-PLT-12` | 365 files, build OK |

- `test_firebase_foundation.py` 첫 실행은 코드 문제가 아니라 sparse worktree에 `게임_서버/`가 없어 `game_gateway.js`를 찾지 못해 setUpClass에서 실패했다. `git sparse-checkout add "게임_서버"`로 읽기 전용 파일을 채운 뒤 15개 모두 통과했다.
- 카드가 적은 `--output tmp/firebase-UI-PLT-12`는 현재 스크립트가 "Generated in-project hosting files must be inside dist/"로 거부한다. 스크립트를 고치지 않고 `dist/firebase-UI-PLT-12`로 빌드해 확인했다.
- 번들 확인: `교사용_프로그램/essay-app.js`와 `학생용_프로그램/essay-app.js`의 첫 모듈 경로가 모두 `/학생용_프로그램/app-dialog.js`였다.
- `essay.js`의 맨 `confirm(`/`alert(`/`prompt(` 및 `window.` 붙은 호출은 0건이다(정적 시험).

## 화면 사진

- 기본 화면: `node tests/capture_ui_screens_edge.cjs --card UI-PLT-12` → `docs/ui-screens/UI-PLT-12/` 44장.
- 확인 창 2장: 저장소 밖 임시 CDP 스크립트로 `dist/firebase-UI-PLT-12/hosting`을 정적 서버에 올리고 `교사용_프로그램/essay.html`에서 `appConfirm(...)`을 호출해 `#app-dialog`가 열린 상태를 찍었다.
  - `app-dialog-light-390.png`: 보관 확인(일반), 390px.
  - `app-dialog-danger-dark-1280.png`: 일정 삭제 확인(danger), 1280px.
- 브라우저 실측: 390px `scrollWidth 390 / innerWidth 390`, 버튼 높이 44px, Esc 결과 `false`·창 닫힘, danger 버튼 밝은 화면 `rgb(180, 49, 42)`·어두운 화면 `rgb(255, 138, 125)`.

## 완료 확인

- [x] 시험 통과(위 표 참고, 실패 없음)
- [x] `essay.js`에 기본 창 호출이 없음
- [x] 확인 창: 390px에서 가로 스크롤 없음, 버튼 높이 44px 이상, Esc로 닫으면 동작하지 않음
- [x] danger 버튼이 밝은·어두운 화면 모두에서 빨간 계열로 구분됨
- [x] `.mece/cells/UI-PLT-12/REPORT.md`, 커밋 1개
