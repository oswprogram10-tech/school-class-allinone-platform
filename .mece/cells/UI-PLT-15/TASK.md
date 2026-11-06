# UI-PLT-15 설치판 기기 등록 화면에 실제 거절 이유 보이기

## 목표
`cloud/site/offline-register.js`는 등록 코드 요청이 실패하면 거의 모든 경우 "기기 등록 서비스를 아직 이용할 수 없습니다."만 보여 준다. 서버는 이유를 코드로 돌려준다. 특히 학교에 연결되지 않은 학급(이전 방식 교사 계정)의 수업을 고르면 서버가 `409 {"error":"학교에 연결된 수업만 설치판으로 준비할 수 있습니다.","code":"OFFLINE_CLASS_NOT_READY"}`를 보내는데(`cloud/offline_devices.py` 130행, `cloud/offline_api_server.py` 36행), 교사는 무엇을 고쳐야 할지 알 수 없다.

**`codex/app-converter-release-20261104`에서 갈라진다.** UI-PLT-12~14와 파일이 겹치지 않는다.

## 구현 결정
- `offline-register.js` 9행 `response()`의 오류 문구 고르기에 코드를 더한다. 기존 두 코드(`RATE_LIMITED`, `AUTH_REQUIRED`)와 기본 문구는 그대로 둔다.
  - `OFFLINE_CLASS_NOT_READY` → "고른 수업 중 학교에 연결되지 않은 학급의 수업이 있습니다. 학교 관리자에게 학급을 학교에 연결해 달라고 요청하거나, 수업 선택을 빼고 기기만 등록하세요."
- 서버의 `error` 글을 그대로 화면에 넣지는 않는다(알려진 코드만 우리 문구로).
- 다른 오류 코드가 이 경로에서 나올 수 있는지 `cloud/offline_devices.py`의 등록 코드 발급 흐름(`IdentityError(..., "<CODE>")`)에서 찾아 REPORT에 표로 적는다. 교사가 스스로 고칠 수 있는 코드가 더 있으면 같은 방식으로 문구를 더하되, 문구 후보를 REPORT에 먼저 적고 넣는다. 확신이 없으면 넣지 말고 보고만 한다.
- 화면 구조와 CSS는 바꾸지 않는다.

## 건드리지 말 것
- 서버 코드(`cloud/*.py`), 다른 `cloud/site/` 파일, `학생용_프로그램/`, 배포·푸시, `graphify-out/`, `.superdesign/`.

## 테스트
- `tests/verify_offline_registration_ui.mjs`에 경우를 하나 더한다: `scenario.classNotReady`면 `/api/offline/v1/devices/code`가 `409 {"error":"…","code":"OFFLINE_CLASS_NOT_READY"}`를 돌려주고, 수업 하나를 고른 뒤 코드 요청 → `#status`에 "학교에 연결되지 않은 학급" 글이 있고 코드 칸은 숨겨져 있다. 검사 수(`checks`)가 늘면 그대로 보고한다.
- 실행해서 통과할 것: `node tests/verify_offline_registration_ui.mjs`, Python `test_design_tokens.py`, `test_offline_devices.py`가 있으면 그것도.

## 완료 확인
- [ ] 시험 통과
- [ ] `OFFLINE_CLASS_NOT_READY`에서 안내 문구가 보임, 기존 코드 문구는 그대로
- [ ] REPORT에 등록 코드 발급 경로의 오류 코드 표
- [ ] `.mece/cells/UI-PLT-15/REPORT.md`, 커밋 1개
