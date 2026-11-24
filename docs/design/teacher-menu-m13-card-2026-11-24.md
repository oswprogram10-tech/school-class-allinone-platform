# 카드 MENU-M13 — 로그인 주소가 인증돼 있으면 알림 이메일을 인증번호 없이 켜기

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 M7에서 남겨 둔 일. 사용자 결정(2026-11-24): "이메일 인증을 정말 한 번으로 줄인다"에 "응".
교사만 해당한다. 온라인판만 해당한다. 학생·보호자의 알림 설정 동작은 바꾸지 않는다.

## 목표
- 교사가 로그인 주소를 이미 인증했으면, 알림 요약 이메일을 그 주소로 **6자리 인증번호 없이** 켤 수 있다.
- 다른 주소로 받고 싶을 때는 지금처럼 인증번호로 확인한다.

## 지금 상태 (조사한 사실)
- 계정 이메일 인증: `cloud/site/email-verification.js`가 브라우저에서 Firebase에 직접 인증 메일을 요청한다. 결과는 Firebase 사용자 기록(`email_verified`)에만 남는다. 서버는 교사의 이 값을 어디에서도 읽지 않는다.
  - 서버가 Firebase 사용자 기록을 읽는 선례: `cloud/guardian_portal.py`의 `self.identity.auth.get_user(uid, app=self.identity.app).email_verified`.
- 알림 이메일 인증: `cloud/notifications.py`의 `NotificationService`.
  - `request_email_verification(actor, payload)`: 수신 동의(`email_consent`)와 요약 수신 선택(`email_digest_enabled`)이 참이어야 하고, 메일 설정과 인증번호용 비밀값이 있어야 한다. 6자리 번호를 그 주소로 보낸다(1분·1시간 3회 제한, 5분 유효).
  - `verify_email(actor, payload)`: 번호가 맞으면 `notificationSettings`에 `verified_email`, `email_verified:true`, `email_verified_at`, `email_consent:true`, `email_consent_at`, `email_digest_enabled:true`를 쓴다.
  - 설정 문서의 열쇠는 역할과 아이디로 만든다(`_owner_key`). 교사 actor의 `id`는 교사 문서 id다. Firebase uid는 `teachers/{id}`의 `uid`에 있다.
  - 주소 형식 검사는 `_email()`.
- 길: `cloud/notifications_routes.py`의 `ROUTES`(`settings`, `push-subscribe`, `push-unsubscribe`, `preferences`, `email-request`, `email-verify`). 쓰기는 POST이고 Origin을 검사한다.
- 화면:
  - 알림 설정 페이지 `cloud/site/notifications.html` + `notifications.js`(교사·학생·보호자 공용). 이메일 카드에 동의 체크(`#email-consent`), 주소 칸(`#email`), '인증번호 받기'(`#request-code`), 번호 칸과 '확인'이 있다. `render(data)`가 `data.role`로 안내 문장만 바꾼다.
  - 계정 화면(`학생용_프로그램/essay.js`의 `recordsView`)의 '알림' 구역(M7): 푸시·이메일 요약 상태 두 줄, '알림 설정 열기' 버튼, 안내 한 줄("위의 '내 이메일 인증'은 로그인 주소를 확인하고 … 같은 주소여도 한 번씩 필요합니다.").

## 범위
- 고칠 파일:
  - `cloud/notifications.py`, `cloud/notifications_routes.py`
  - `cloud/site/notifications.html`, `cloud/site/notifications.js`(교사에게만 보이는 버튼 하나)
  - `학생용_프로그램/essay.js`: `recordsView`의 알림 구역 안내 문장
  - 시험: 아래
- 건드리지 말 것:
  - 인증번호로 확인하는 지금의 흐름(`request_email_verification`, `verify_email`)과 그 제한
  - 학생·보호자에게 보이는 알림 설정 화면과 동작
  - `cloud/site/email-verification.*`(계정 이메일 인증 페이지)
  - 보호자 포털(`cloud/guardian_portal.py`)
  - 알림을 실제로 보내는 코드

## 구현 결정

### 1. 새 쓰기 동작 `notifications/email-use-account` (서버)
- 길: `POST /api/essay/notifications/email-use-account`. `ROUTES`에 넣고, 다른 쓰기와 같은 검사(Origin 등)를 거친다.
- `NotificationService.use_account_email(actor, payload)`:
  1. 교사가 아니면 403(`ACCESS_DENIED`, "교사 계정에서만 쓸 수 있습니다.").
  2. `payload.email_consent`가 참이 아니면 400(`EMAIL_CONSENT_REQUIRED`), `payload.email_digest_enabled`가 참이 아니면 400(`EMAIL_DIGEST_CONSENT_REQUIRED`). 문장은 `request_email_verification`의 것을 그대로 쓴다.
  3. 메일을 보낼 설정이 안 돼 있으면(`_mail_ready()`가 거짓) 503(`EMAIL_NOT_CONFIGURED`). 인증번호용 비밀값은 요구하지 않는다(번호를 쓰지 않는다).
  4. 교사 문서에서 `uid`를 읽고 Firebase 사용자 기록을 읽는다(`self.identity.auth.get_user(uid, app=self.identity.app)`). 읽지 못하면 503(`ACCOUNT_LOOKUP_FAILED`, "계정 정보를 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.").
  5. 사용자 기록의 `email_verified`가 참이 아니면 409(`ACCOUNT_EMAIL_NOT_VERIFIED`, "로그인 주소 인증을 먼저 마쳐 주세요."). 주소가 비었거나 `_email()` 검사에 걸리면 같은 409.
  6. 통과하면 `notificationSettings`에 `verify_email`이 쓰는 것과 **같은 칸**을 쓴다: `verified_email`(사용자 기록의 주소), `email_verified:true`, `email_verified_at`, `email_consent:true`, `email_consent_at`, `email_digest_enabled:true`, `role`, `updated_at`. 더해서 `email_verified_by:'account'`를 적는다.
  7. 남아 있는 인증번호 요청(`notificationEmailChallenges`의 그 계정 문서)을 지운다.
  8. `self.settings(actor)`를 돌려준다.
- 주소는 요청에서 받지 않는다. 늘 Firebase 사용자 기록의 주소를 쓴다.
- 횟수 제한은 두지 않는다(메일을 보내지 않는다).
- 감사 기록: 이 파일의 다른 쓰기가 감사 기록을 남기면 같은 방식으로 남기고, 남기지 않으면 남기지 않는다(주소를 감사 기록에 적지 않는다).

### 2. 알림 설정 페이지 (`notifications.html`, `notifications.js`)
- 이메일 카드의 '인증번호 받기' 버튼 옆에 버튼 `로그인 주소로 받기`(id `use-account-email`)를 둔다. 기본은 숨김(`hidden`).
- `render(data)`에서: `data.role === 'teacher'`이고 `data.email_available`이고 아직 인증된 주소가 없을 때(또는 '주소 바꾸기'를 누른 상태일 때)만 보인다. 동의 체크가 꺼져 있으면 누를 수 없다(`disabled`).
- 버튼 아래 도움말 한 줄(교사에게만): `로그인 주소를 이미 인증했다면 인증번호 없이 그 주소로 받을 수 있습니다.`
- 누르면 `POST /api/essay/notifications/email-use-account {email_consent:true, email_digest_enabled:true}`. 성공하면 `render(결과)`와 알림 `로그인 주소로 요약 이메일을 받습니다.`. 실패하면 서버 문장을 오류로 보인다(409면 그 문장 그대로: "로그인 주소 인증을 먼저 마쳐 주세요.").
- 학생·보호자에게는 버튼과 도움말이 보이지 않는다. 그들의 화면과 동작은 그대로다.
- 이 페이지의 다른 요소 id와 동작은 바꾸지 않는다.

### 3. 계정 화면의 알림 구역 (`essay.js`의 `recordsView`)
- 안내 문장을 바꾼다: `로그인 주소를 인증했다면 알림 설정에서 '로그인 주소로 받기'를 눌러 인증번호 없이 요약 이메일을 켤 수 있습니다. 다른 주소로 받으려면 그 주소를 인증번호로 확인합니다.`
  - 한 글자열이 120자를 넘지 않게 둘로 나눠 적는다.
- 상태 두 줄과 '알림 설정 열기' 버튼은 그대로다.

## 테스트
- 서버(지금 있는 알림 서비스 시험 파일에 더한다. `tests` 폴더에서 `NotificationService`나 `email-request`를 찾아 그 파일을 쓴다):
  1. 로그인 주소가 인증된 교사: 동의·요약 선택을 보내면 `email_verified`가 참이 되고 `verified_email`이 Firebase 사용자 기록의 주소다. 응답의 `email_masked`가 그 주소를 가린 값이다. 메일을 보내지 않는다(보내는 함수가 불리지 않는다). 남아 있던 인증번호 요청이 지워진다.
  2. 로그인 주소가 인증되지 않은 교사: 409 `ACCOUNT_EMAIL_NOT_VERIFIED`, 설정이 바뀌지 않는다.
  3. 동의나 요약 선택이 없으면 400. 메일 설정이 없으면 503.
  4. 학생과 보호자: 403. 설정이 바뀌지 않는다.
  5. Firebase 사용자 기록을 읽다가 실패하면 503, 설정이 바뀌지 않는다.
  6. 요청에 다른 주소(`email`)를 넣어 보내도 무시되고 로그인 주소가 쓰인다.
  7. 지금 있는 인증번호 흐름 시험은 그대로 통과한다.
  8. 길: `POST`만 받고, 다른 쓰기와 같은 검사를 거친다(지금 있는 길 시험의 방식대로).
- 화면(node):
  - `notifications.js`를 가짜 문서로 돌리는 시험이 있으면 거기에, 없으면 새 `tests/test_menu_m13.js`에:
    1. 교사이고 메일 설정이 돼 있고 인증된 주소가 없으면 `로그인 주소로 받기`가 보인다. 동의 체크가 꺼져 있으면 누를 수 없다.
    2. 학생·보호자에게는 보이지 않는다. 이미 인증된 주소가 있으면 보이지 않고, '주소 바꾸기'를 누르면 보인다.
    3. 누르면 `email-use-account`에 `{email_consent:true, email_digest_enabled:true}`가 가고, 성공하면 인증 완료 상태로 그려진다. 409면 서버 문장이 오류로 보인다.
  - `recordsView`의 알림 구역 안내 문장(`tests/test_menu_m7.js`가 옛 문장을 기대하면 맞춘다).
- 실행:
  - 알림 서비스 Python 시험 파일, `python -B -m unittest discover -s tests -p "test_teacher_copy_x4.py"`, `-p "test_design_tokens.py"`(notifications.html을 본다. 원래 실패하던 게임 페이지 1건은 그대로다)
  - `node --test --test-concurrency=1 tests/test_menu_m13.js tests/test_menu_m7.js tests/test_essay_browser.js tests/test_firebase_cloud_ui.js`
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다.

## 완료 조건
- 로그인 주소를 인증한 교사가 알림 설정에서 `로그인 주소로 받기`를 누르면 인증번호 없이 요약 이메일이 켜진다.
- 로그인 주소를 인증하지 않은 교사는 "로그인 주소 인증을 먼저 마쳐 주세요."를 본다.
- 다른 주소로 받는 인증번호 흐름은 그대로다.
- 학생·보호자의 화면과 동작은 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
