# B23 푸시·이메일 알림 구현 메모

작성일: 2026-10-29. 사용자 요청에 따라 SMS 기능과 전화번호 수집·인증, SENS 연결을 제거하고 이메일로 교체했다. 아직 로컬 구현 상태이며 배포·실제 메일 전송은 수행하지 않았다.

## 동작

- 교사·학생·승인된 보호자가 기기별 푸시와 이메일 요약을 각각 선택한다.
- 새 과제·공지·메시지는 푸시 즉시 알림. 과제 마감 24시간 전 알림도 예약한다.
- 이메일은 본인 주소 입력 → 수신 동의 → 메일로 받은 6자리 인증번호 확인 후에만 켜진다. 로그인 이메일이 없는 학생도 별도로 인증한 주소로 선택할 수 있다. 이메일은 학생 로그인 필수 조건이 아니다.
- 인증번호 유효기간 5분, 5회 입력 제한, 재요청 간격 60초, 계정당 시간당 3회 요청 제한. 코드는 독립 비밀값으로 해시해 저장한다.
- 한국 시간 오후 6시 하루 1회 요약. 18시 이후 이벤트는 다음 날 요약에 포함한다. 주소 변경은 새 주소 인증 후 적용한다.
- 이메일 동의를 철회하면 저장된 인증 주소와 미사용 인증 코드를 삭제한다. 이미 대기 중인 요약도 발송 직전에 동의를 다시 확인한다.
- 푸시·메일에는 알림 종류·건수만 표시한다. 이름·과제 제목·점수·답안·상담 내용·메시지 본문은 제외한다.
- TLS 인증 SMTP를 사용하고 수신자별로 따로 전송한다. 응답이 불확실한 발송은 자동 재시도하지 않는다.

## 구현 위치

`cloud/notifications.py`, `cloud/notifications_routes.py`, `cloud/api_server.py`, `cloud/service_container.py`가 인증·설정·전송·예약을 처리한다. 과제·공지·보호자 메시지 서비스에서 이벤트를 연결한다.

`cloud/site/notifications.html`, `notifications.js`, `notifications.css`, `push-sw.js`가 알림 설정과 푸시 표시를 담당한다. 교사·학생·보호자 메뉴에서 알림 설정으로 이동한다.

SMS API, 전화번호 인증 화면, SENS HTTP 호출은 제거했다. 이번 SMS 코드는 아직 배포되지 않아 운영 데이터 정리는 필요하지 않다. 이메일 예약은 별도 `notificationEmailDigests`, 인증은 `notificationEmailChallenges` 컬렉션을 사용한다.

## 외부 설정

서버 비밀 설정으로 다음을 등록한다. 저장소에 비밀값을 적지 않는다.

- `THINKGROW_PUSH_VAPID_PUBLIC_KEY`, `THINKGROW_PUSH_VAPID_PRIVATE_KEY`, `THINKGROW_PUSH_VAPID_SUBJECT`: 브라우저 푸시.
- `THINKGROW_MAIL_HOST`, `THINKGROW_MAIL_PORT`: SMTP 서버와 TLS 포트(465 또는 STARTTLS 587, 기본 465).
- `THINKGROW_MAIL_USERNAME`, `THINKGROW_MAIL_PASSWORD`, `THINKGROW_MAIL_FROM`: 발송 계정 인증 및 허용된 발신 이메일 주소.
- `THINKGROW_NOTIFICATION_OTP_PEPPER`: 이메일 인증번호 해시용 비밀값.
- `THINKGROW_NOTIFICATIONS_AUDIENCE`, `THINKGROW_NOTIFICATIONS_SCHEDULER_EMAIL`: 예약 실행 OIDC 검증.

이메일 설정이 없으면 인증과 메일 발송을 비활성화한다. 실제 발송 계정과 공급자는 아직 선택하지 않았다. 선택한 메일 서비스의 무료 한도·발송 제한·발신 주소 인증 조건에 따른다. 이메일 전체 운영비가 무조건 무료라고 보장하지 않는다. 별도 도메인 구매를 전제로 하지 않는다.

Cloud Scheduler가 `/internal/notifications/run-due`를 5분마다 OIDC 인증 POST로 호출하도록 설정해야 한다. Firestore 복합 인덱스와 TTL은 `cloud/firestore.indexes.json` 배포가 필요하다. 키 등록·스케줄러 생성·배포·실제 전송은 아직 수행하지 않았다.

## 근거와 선택

메일 전송은 Python 표준 라이브러리 `smtplib`와 `EmailMessage`를 사용한다. 외부 소스 복사나 새 의존성은 없다. Python 공식 저장소의 표준 구현 패턴과 TLS 연결 예제를 참고했다. SMTP 공급자별 SDK에 종속되지 않고 기존 Python 런타임에서 동작한다.

- [Python smtplib 공식 문서 및 CPython 소스 링크](https://docs.python.org/3/library/smtplib.html)
- [EmailMessage 공식 예제](https://docs.python.org/3/library/email.examples.html)
- [pywebpush](https://github.com/web-push-libs/pywebpush): 기존 푸시 의존성을 유지한다.

네트워크 발송 없이 SMTP 호출 모의 검사와 이메일 검증·수신 동의 분기 검사를 수행한다. 실사용 배포 후 전달 성공 여부는 별도로 검증해야 한다.
