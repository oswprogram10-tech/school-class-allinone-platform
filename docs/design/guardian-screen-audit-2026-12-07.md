# 보호자(학부모) 화면 점검 — 2026-12-07

이 문서는 디자인을 바꾸기 전에 지금 상태를 기록한 것입니다. 코드는 바꾸지 않았습니다.

- 대상: 보호자 포털 `/guardian.html`과 그 안의 다섯 메뉴(홈·주간 기록·메시지·가정통신문·내 정보), 대화상자, 빈 상태, 오류 상태. 보호자가 거쳐 가는 공용 페이지 두 개(알림 설정, 이메일 인증)도 함께 찍었습니다.
- 기준 코드: `main` e6056775 (2026-12-07 배포본 28fc2f5e 이후).
- 스크린샷: [guardian-screens-2026-12-07/](guardian-screens-2026-12-07/) — 기기 크기별 폴더, webp 246장(약 6.4MB).

## 1. 점검 방법

| 항목 | 내용 |
|---|---|
| 실행 환경 | `python -B scripts/firebase_local.py start` (API 5200 + Firebase 데모 에뮬레이터 `demo-think-grow`). 운영 사이트와 실데이터에는 접속하지 않았습니다. |
| 데이터 | 직접 만든 합성 데이터만 썼습니다(`tmp/`에 둔 시드 스크립트, 커밋하지 않음). 교사 4명·학급 4개·학생 10명, 이메일은 모두 `@example.invalid`. |
| 보호자 종류 | ① 자녀 2명(다른 학급)·내용 가득 ② 자녀 4명(1명 승인 대기) ③ 교사 승인 대기만 ④ 승인됐지만 공유된 것 없음 ⑤ 이메일 인증 전 |
| 채운 내용 | 주간 요약(학습 기록·교사 관찰 기록 포함), 마음 지원 요약, 교사↔보호자 메시지(안 읽음 포함), 가정통신문(동의 요청·안내, 회신 완료 1건), 출결(결석·지각·조퇴), 알림장·과제, 보호자가 보낸 지각 알림 |
| 기기 크기 | 휴대폰 390×844, 태블릿 768×1024(둘 다 터치 기기로 흉내), 노트북 1280×800, 큰 화면 1920×1080(문서용으로 1440 폭으로 줄임) |
| 찍는 방법 | 포털은 가로로 넘기는 덱이라, 휴대폰·태블릿은 열린 장의 `.gp-sec .gp-scroll`, 959px 이상(펼친 책)은 왼쪽 면 `.gp-pl`·오른쪽 면 `.gp-pr`을 함께, 대화상자는 `.gp-panel-body`를 내려가며 타일로 찍었습니다. 로그인 화면은 페이지 전체를 한 장으로 찍었습니다. |
| 자동 점검 | 화면마다 ① 가로 넘침 ② 화면 밖으로 나간 요소 ③ 13px 미만 글자 ④ 44×44px 미만 누름 영역 ⑤ 말줄임으로 잘린 글 ⑥ 색 대비(axe-core 4.x `color-contrast`, 보이는 첫 화면 기준)를 쟀습니다. |
| 오류 상태 | 브라우저에서 `guardian/inbox`, `guardian/attendance` 응답만 503으로 바꿔 끼워 보았습니다(서버·데이터는 그대로). |

주의: 컨테이너에 있는 한글 글꼴로 그려서 실제 휴대폰(애플 산돌고딕·삼성 글꼴 등)과 줄바꿈 위치가 조금 다를 수 있습니다. 날짜가 미래 주간(12-07~12-11)이거나 일요일 출결이 있는 것은 합성 데이터 때문입니다.

## 2. 한눈에 보기

- 어느 화면에서도 페이지 전체가 가로로 넘치지는 않았습니다. 어두운 화면도 다섯 메뉴 모두 무너지지 않았습니다.
- 가장 큰 문제는 **오류가 "없음"처럼 보이는 것**입니다. 메시지·가정통신문을 불러오지 못하면 홈은 "새로 확인할 것은 없어요", 메시지 메뉴는 "교사가 승인한 자녀 연결이 있어야…"라고 보여 줍니다.
- 휴대폰에서는 **위쪽 자녀 칩 줄이 잘리고**(자녀 2명일 때 두 번째 칩이 화면 밖), **알림(토스트)이 화면 절반 폭으로 눌려** 4줄로 접힙니다.
- 자녀 동그라미(아바타)가 **성 첫 글자**라서 형제는 모두 "김"으로 보이고 색으로만 구분됩니다.
- 이메일 인증 페이지에 **"교사 배움터로 돌아가기"** 같은 교사용 문구가 보입니다(보호자 로그인 화면에서 연결되는 공용 페이지).
- 주황·파랑 알약(‘동의 요청’, ‘안내’, ‘조퇴’ 등) 글자는 색 대비가 기준(4.5:1)에 못 미치고, 작은 글자(11~12px)와 44px보다 작은 누름 영역이 여러 곳에 있습니다.

## 3. 화면 목록(기능별)

숫자는 타일 번호입니다(1이 맨 위). 휴대폰은 끝까지, 다른 크기는 앞부분 몇 장만 찍었습니다. `—`는 그 크기에서 나오지 않는 화면입니다(예: 자녀 고르기 시트는 959px 이하에서만, 표지는 PC에서만).

| 기능 | 화면·상태 | 휴대폰 390 | 태블릿 768 | 노트북 1280 | 큰 화면 1920 |
|---|---|---|---|---|---|
| 로그인·가입 | `01-login` 로그인 첫 화면 | [1](guardian-screens-2026-12-07/phone/01-login-1.webp) | [1](guardian-screens-2026-12-07/tablet/01-login-1.webp) | [1](guardian-screens-2026-12-07/laptop/01-login-1.webp) | [1](guardian-screens-2026-12-07/desktop/01-login-1.webp) |
| 로그인·가입 | `02-register` 초대 코드로 가입 탭 | [1](guardian-screens-2026-12-07/phone/02-register-1.webp) | [1](guardian-screens-2026-12-07/tablet/02-register-1.webp) | [1](guardian-screens-2026-12-07/laptop/02-register-1.webp) | [1](guardian-screens-2026-12-07/desktop/02-register-1.webp) |
| 로그인·가입 | `03-login-error` 오류: 이메일·비밀번호 불일치 | [1](guardian-screens-2026-12-07/phone/03-login-error-1.webp) | [1](guardian-screens-2026-12-07/tablet/03-login-error-1.webp) | [1](guardian-screens-2026-12-07/laptop/03-login-error-1.webp) | [1](guardian-screens-2026-12-07/desktop/03-login-error-1.webp) |
| 로그인·가입 | `04-login-unverified` 오류: 이메일 인증 전 로그인 | [1](guardian-screens-2026-12-07/phone/04-login-unverified-1.webp) | [1](guardian-screens-2026-12-07/tablet/04-login-unverified-1.webp) | [1](guardian-screens-2026-12-07/laptop/04-login-unverified-1.webp) | [1](guardian-screens-2026-12-07/desktop/04-login-unverified-1.webp) |
| 로그인·가입 | `06-email-verification` 인증 메일 다시 보내기 페이지(공용) | [1](guardian-screens-2026-12-07/phone/06-email-verification-1.webp) | [1](guardian-screens-2026-12-07/tablet/06-email-verification-1.webp) | [1](guardian-screens-2026-12-07/laptop/06-email-verification-1.webp) | [1](guardian-screens-2026-12-07/desktop/06-email-verification-1.webp) |
| 로그인·가입 | `05-cover` PC 첫 로그인 표지(중간 장면) | — | — | [1](guardian-screens-2026-12-07/laptop/05-cover-1.webp) | [1](guardian-screens-2026-12-07/desktop/05-cover-1.webp) |
| 01 홈 | `10-home` 자녀 2명, 확인할 것 4개 | [1](guardian-screens-2026-12-07/phone/10-home-1.webp) [2](guardian-screens-2026-12-07/phone/10-home-2.webp) [3](guardian-screens-2026-12-07/phone/10-home-3.webp) | [1](guardian-screens-2026-12-07/tablet/10-home-1.webp) [2](guardian-screens-2026-12-07/tablet/10-home-2.webp) | [1](guardian-screens-2026-12-07/laptop/10-home-1.webp) [2](guardian-screens-2026-12-07/laptop/10-home-2.webp) | [1](guardian-screens-2026-12-07/desktop/10-home-1.webp) [2](guardian-screens-2026-12-07/desktop/10-home-2.webp) |
| 01 홈 | `12-home-one-kid` 자녀 한 명만 골라 보기 | [1](guardian-screens-2026-12-07/phone/12-home-one-kid-1.webp) [2](guardian-screens-2026-12-07/phone/12-home-one-kid-2.webp) | [1](guardian-screens-2026-12-07/tablet/12-home-one-kid-1.webp) [2](guardian-screens-2026-12-07/tablet/12-home-one-kid-2.webp) | [1](guardian-screens-2026-12-07/laptop/12-home-one-kid-1.webp) [2](guardian-screens-2026-12-07/laptop/12-home-one-kid-2.webp) | [1](guardian-screens-2026-12-07/desktop/12-home-one-kid-1.webp) |
| 01 홈 | `80-many-home` 자녀 4명(1명 승인 대기) | [1](guardian-screens-2026-12-07/phone/80-many-home-1.webp) [2](guardian-screens-2026-12-07/phone/80-many-home-2.webp) [3](guardian-screens-2026-12-07/phone/80-many-home-3.webp) | [1](guardian-screens-2026-12-07/tablet/80-many-home-1.webp) [2](guardian-screens-2026-12-07/tablet/80-many-home-2.webp) | [1](guardian-screens-2026-12-07/laptop/80-many-home-1.webp) [2](guardian-screens-2026-12-07/laptop/80-many-home-2.webp) | [1](guardian-screens-2026-12-07/desktop/80-many-home-1.webp) [2](guardian-screens-2026-12-07/desktop/80-many-home-2.webp) |
| 01 홈 | `81-many-kid-sheet` 대화상자: 자녀 고르기 시트 | [1](guardian-screens-2026-12-07/phone/81-many-kid-sheet-1.webp) | [1](guardian-screens-2026-12-07/tablet/81-many-kid-sheet-1.webp) | — | — |
| 01 홈 | `85-pending-home` 빈 상태: 교사 승인 대기만 | [1](guardian-screens-2026-12-07/phone/85-pending-home-1.webp) [2](guardian-screens-2026-12-07/phone/85-pending-home-2.webp) | [1](guardian-screens-2026-12-07/tablet/85-pending-home-1.webp) | [1](guardian-screens-2026-12-07/laptop/85-pending-home-1.webp) | [1](guardian-screens-2026-12-07/desktop/85-pending-home-1.webp) |
| 01 홈 | `90-blank-home` 빈 상태: 공유된 것 없음 | [1](guardian-screens-2026-12-07/phone/90-blank-home-1.webp) [2](guardian-screens-2026-12-07/phone/90-blank-home-2.webp) | [1](guardian-screens-2026-12-07/tablet/90-blank-home-1.webp) | [1](guardian-screens-2026-12-07/laptop/90-blank-home-1.webp) | [1](guardian-screens-2026-12-07/desktop/90-blank-home-1.webp) |
| 01 홈 | `70-error-inbox-home` 오류: 메시지·가정통신문 불러오기 실패 | [1](guardian-screens-2026-12-07/phone/70-error-inbox-home-1.webp) | [1](guardian-screens-2026-12-07/tablet/70-error-inbox-home-1.webp) | [1](guardian-screens-2026-12-07/laptop/70-error-inbox-home-1.webp) | [1](guardian-screens-2026-12-07/desktop/70-error-inbox-home-1.webp) |
| 02 주간 기록 | `20-records` 주간 요약·학습 기록·관찰 기록(학교생활 칸 접힘) | [1](guardian-screens-2026-12-07/phone/20-records-1.webp) [2](guardian-screens-2026-12-07/phone/20-records-2.webp) [3](guardian-screens-2026-12-07/phone/20-records-3.webp) [4](guardian-screens-2026-12-07/phone/20-records-4.webp) [5](guardian-screens-2026-12-07/phone/20-records-5.webp) | [1](guardian-screens-2026-12-07/tablet/20-records-1.webp) [2](guardian-screens-2026-12-07/tablet/20-records-2.webp) [3](guardian-screens-2026-12-07/tablet/20-records-3.webp) [4](guardian-screens-2026-12-07/tablet/20-records-4.webp) | [1](guardian-screens-2026-12-07/laptop/20-records-1.webp) [2](guardian-screens-2026-12-07/laptop/20-records-2.webp) [3](guardian-screens-2026-12-07/laptop/20-records-3.webp) [4](guardian-screens-2026-12-07/laptop/20-records-4.webp) | [1](guardian-screens-2026-12-07/desktop/20-records-1.webp) [2](guardian-screens-2026-12-07/desktop/20-records-2.webp) [3](guardian-screens-2026-12-07/desktop/20-records-3.webp) |
| 02 주간 기록 | `21-records-school-life` 출결·알림장·과제·결석 알리기 펼침 + 마음 지원 요약 | [1](guardian-screens-2026-12-07/phone/21-records-school-life-1.webp) [2](guardian-screens-2026-12-07/phone/21-records-school-life-2.webp) [3](guardian-screens-2026-12-07/phone/21-records-school-life-3.webp) [4](guardian-screens-2026-12-07/phone/21-records-school-life-4.webp) [5](guardian-screens-2026-12-07/phone/21-records-school-life-5.webp) [6](guardian-screens-2026-12-07/phone/21-records-school-life-6.webp) [7](guardian-screens-2026-12-07/phone/21-records-school-life-7.webp) [8](guardian-screens-2026-12-07/phone/21-records-school-life-8.webp) | [1](guardian-screens-2026-12-07/tablet/21-records-school-life-1.webp) [2](guardian-screens-2026-12-07/tablet/21-records-school-life-2.webp) [3](guardian-screens-2026-12-07/tablet/21-records-school-life-3.webp) [4](guardian-screens-2026-12-07/tablet/21-records-school-life-4.webp) [5](guardian-screens-2026-12-07/tablet/21-records-school-life-5.webp) | [1](guardian-screens-2026-12-07/laptop/21-records-school-life-1.webp) [2](guardian-screens-2026-12-07/laptop/21-records-school-life-2.webp) [3](guardian-screens-2026-12-07/laptop/21-records-school-life-3.webp) [4](guardian-screens-2026-12-07/laptop/21-records-school-life-4.webp) [5](guardian-screens-2026-12-07/laptop/21-records-school-life-5.webp) [6](guardian-screens-2026-12-07/laptop/21-records-school-life-6.webp) | [1](guardian-screens-2026-12-07/desktop/21-records-school-life-1.webp) [2](guardian-screens-2026-12-07/desktop/21-records-school-life-2.webp) [3](guardian-screens-2026-12-07/desktop/21-records-school-life-3.webp) [4](guardian-screens-2026-12-07/desktop/21-records-school-life-4.webp) [5](guardian-screens-2026-12-07/desktop/21-records-school-life-5.webp) [6](guardian-screens-2026-12-07/desktop/21-records-school-life-6.webp) |
| 02 주간 기록 | `82-many-records` 자녀 4명(공유 없음·승인 대기 섞임) | [1](guardian-screens-2026-12-07/phone/82-many-records-1.webp) [2](guardian-screens-2026-12-07/phone/82-many-records-2.webp) [3](guardian-screens-2026-12-07/phone/82-many-records-3.webp) [4](guardian-screens-2026-12-07/phone/82-many-records-4.webp) | [1](guardian-screens-2026-12-07/tablet/82-many-records-1.webp) [2](guardian-screens-2026-12-07/tablet/82-many-records-2.webp) [3](guardian-screens-2026-12-07/tablet/82-many-records-3.webp) | [1](guardian-screens-2026-12-07/laptop/82-many-records-1.webp) [2](guardian-screens-2026-12-07/laptop/82-many-records-2.webp) [3](guardian-screens-2026-12-07/laptop/82-many-records-3.webp) | [1](guardian-screens-2026-12-07/desktop/82-many-records-1.webp) [2](guardian-screens-2026-12-07/desktop/82-many-records-2.webp) [3](guardian-screens-2026-12-07/desktop/82-many-records-3.webp) |
| 02 주간 기록 | `86-pending-records` 빈 상태: 승인 대기 | [1](guardian-screens-2026-12-07/phone/86-pending-records-1.webp) [2](guardian-screens-2026-12-07/phone/86-pending-records-2.webp) | [1](guardian-screens-2026-12-07/tablet/86-pending-records-1.webp) | [1](guardian-screens-2026-12-07/laptop/86-pending-records-1.webp) | [1](guardian-screens-2026-12-07/desktop/86-pending-records-1.webp) |
| 02 주간 기록 | `91-blank-records` 빈 상태: 공유된 기록 없음 | [1](guardian-screens-2026-12-07/phone/91-blank-records-1.webp) [2](guardian-screens-2026-12-07/phone/91-blank-records-2.webp) | [1](guardian-screens-2026-12-07/tablet/91-blank-records-1.webp) | [1](guardian-screens-2026-12-07/laptop/91-blank-records-1.webp) | [1](guardian-screens-2026-12-07/desktop/91-blank-records-1.webp) |
| 02 주간 기록 | `72-error-attendance` 오류: 출결 불러오기 실패 | [1](guardian-screens-2026-12-07/phone/72-error-attendance-1.webp) | [1](guardian-screens-2026-12-07/tablet/72-error-attendance-1.webp) | [1](guardian-screens-2026-12-07/laptop/72-error-attendance-1.webp) | [1](guardian-screens-2026-12-07/desktop/72-error-attendance-1.webp) |
| 03 메시지 | `30-messages` 자녀별 대화 목록(안 읽음 표시) | [1](guardian-screens-2026-12-07/phone/30-messages-1.webp) | [1](guardian-screens-2026-12-07/tablet/30-messages-1.webp) | [1](guardian-screens-2026-12-07/laptop/30-messages-1.webp) | [1](guardian-screens-2026-12-07/desktop/30-messages-1.webp) |
| 03 메시지 | `31-thread` 대화상자: 담당 교사와 대화 + 답장 입력 | [1](guardian-screens-2026-12-07/phone/31-thread-1.webp) [2](guardian-screens-2026-12-07/phone/31-thread-2.webp) | [1](guardian-screens-2026-12-07/tablet/31-thread-1.webp) | [1](guardian-screens-2026-12-07/laptop/31-thread-1.webp) [2](guardian-screens-2026-12-07/laptop/31-thread-2.webp) | [1](guardian-screens-2026-12-07/desktop/31-thread-1.webp) |
| 03 메시지 | `87-pending-messages` 빈 상태: 승인 대기 | [1](guardian-screens-2026-12-07/phone/87-pending-messages-1.webp) | [1](guardian-screens-2026-12-07/tablet/87-pending-messages-1.webp) | [1](guardian-screens-2026-12-07/laptop/87-pending-messages-1.webp) | [1](guardian-screens-2026-12-07/desktop/87-pending-messages-1.webp) |
| 03 메시지 | `92-blank-messages` 빈 상태: 주고받은 메시지 없음 | [1](guardian-screens-2026-12-07/phone/92-blank-messages-1.webp) | [1](guardian-screens-2026-12-07/tablet/92-blank-messages-1.webp) | [1](guardian-screens-2026-12-07/laptop/92-blank-messages-1.webp) | [1](guardian-screens-2026-12-07/desktop/92-blank-messages-1.webp) |
| 03 메시지 | `93-blank-thread` 대화상자: 빈 대화 | [1](guardian-screens-2026-12-07/phone/93-blank-thread-1.webp) | [1](guardian-screens-2026-12-07/tablet/93-blank-thread-1.webp) | [1](guardian-screens-2026-12-07/laptop/93-blank-thread-1.webp) | [1](guardian-screens-2026-12-07/desktop/93-blank-thread-1.webp) |
| 03 메시지 | `71-error-inbox-messages` 오류: 불러오기 실패 | [1](guardian-screens-2026-12-07/phone/71-error-inbox-messages-1.webp) | [1](guardian-screens-2026-12-07/tablet/71-error-inbox-messages-1.webp) | [1](guardian-screens-2026-12-07/laptop/71-error-inbox-messages-1.webp) | [1](guardian-screens-2026-12-07/desktop/71-error-inbox-messages-1.webp) |
| 04 가정통신문 | `40-notices` 목록(전체) | [1](guardian-screens-2026-12-07/phone/40-notices-1.webp) [2](guardian-screens-2026-12-07/phone/40-notices-2.webp) | [1](guardian-screens-2026-12-07/tablet/40-notices-1.webp) | [1](guardian-screens-2026-12-07/laptop/40-notices-1.webp) | [1](guardian-screens-2026-12-07/desktop/40-notices-1.webp) |
| 04 가정통신문 | `41-notices-done` 거르기: 회신 완료 | [1](guardian-screens-2026-12-07/phone/41-notices-done-1.webp) | — | [1](guardian-screens-2026-12-07/laptop/41-notices-done-1.webp) | — |
| 04 가정통신문 | `42-notice-consent` 대화상자: 동의 요청 통신문 | [1](guardian-screens-2026-12-07/phone/42-notice-consent-1.webp) | [1](guardian-screens-2026-12-07/tablet/42-notice-consent-1.webp) | [1](guardian-screens-2026-12-07/laptop/42-notice-consent-1.webp) | [1](guardian-screens-2026-12-07/desktop/42-notice-consent-1.webp) |
| 04 가정통신문 | `43-notice-reply-form` 대화상자: "동의" 고른 뒤 회신 입력 | [1](guardian-screens-2026-12-07/phone/43-notice-reply-form-1.webp) [2](guardian-screens-2026-12-07/phone/43-notice-reply-form-2.webp) | [1](guardian-screens-2026-12-07/tablet/43-notice-reply-form-1.webp) | [1](guardian-screens-2026-12-07/laptop/43-notice-reply-form-1.webp) [2](guardian-screens-2026-12-07/laptop/43-notice-reply-form-2.webp) | [1](guardian-screens-2026-12-07/desktop/43-notice-reply-form-1.webp) |
| 04 가정통신문 | `44-notice-replied` 대화상자: 회신 완료된 안내 | [1](guardian-screens-2026-12-07/phone/44-notice-replied-1.webp) | [1](guardian-screens-2026-12-07/tablet/44-notice-replied-1.webp) | [1](guardian-screens-2026-12-07/laptop/44-notice-replied-1.webp) | [1](guardian-screens-2026-12-07/desktop/44-notice-replied-1.webp) |
| 04 가정통신문 | `94-blank-notices` 빈 상태: 받은 통신문 없음 | [1](guardian-screens-2026-12-07/phone/94-blank-notices-1.webp) | [1](guardian-screens-2026-12-07/tablet/94-blank-notices-1.webp) | [1](guardian-screens-2026-12-07/laptop/94-blank-notices-1.webp) | [1](guardian-screens-2026-12-07/desktop/94-blank-notices-1.webp) |
| 05 내 정보 | `50-me` 보호자 정보·연결된 자녀·설정 | [1](guardian-screens-2026-12-07/phone/50-me-1.webp) [2](guardian-screens-2026-12-07/phone/50-me-2.webp) | [1](guardian-screens-2026-12-07/tablet/50-me-1.webp) [2](guardian-screens-2026-12-07/tablet/50-me-2.webp) | [1](guardian-screens-2026-12-07/laptop/50-me-1.webp) [2](guardian-screens-2026-12-07/laptop/50-me-2.webp) | [1](guardian-screens-2026-12-07/desktop/50-me-1.webp) |
| 05 내 정보 | `51-me-invite-error` 알림(토스트): 잘못된 초대 코드 | [1](guardian-screens-2026-12-07/phone/51-me-invite-error-1.webp) [2](guardian-screens-2026-12-07/phone/51-me-invite-error-2.webp) | [1](guardian-screens-2026-12-07/tablet/51-me-invite-error-1.webp) [2](guardian-screens-2026-12-07/tablet/51-me-invite-error-2.webp) | [1](guardian-screens-2026-12-07/laptop/51-me-invite-error-1.webp) [2](guardian-screens-2026-12-07/laptop/51-me-invite-error-2.webp) | [1](guardian-screens-2026-12-07/desktop/51-me-invite-error-1.webp) |
| 05 내 정보 | `83-many-me` 자녀 4명 + 승인 진행 단계 | [1](guardian-screens-2026-12-07/phone/83-many-me-1.webp) [2](guardian-screens-2026-12-07/phone/83-many-me-2.webp) [3](guardian-screens-2026-12-07/phone/83-many-me-3.webp) | [1](guardian-screens-2026-12-07/tablet/83-many-me-1.webp) [2](guardian-screens-2026-12-07/tablet/83-many-me-2.webp) | [1](guardian-screens-2026-12-07/laptop/83-many-me-1.webp) [2](guardian-screens-2026-12-07/laptop/83-many-me-2.webp) | [1](guardian-screens-2026-12-07/desktop/83-many-me-1.webp) [2](guardian-screens-2026-12-07/desktop/83-many-me-2.webp) |
| 05 내 정보 | `88-pending-me` 승인 대기 진행 단계(1~4) | [1](guardian-screens-2026-12-07/phone/88-pending-me-1.webp) [2](guardian-screens-2026-12-07/phone/88-pending-me-2.webp) | [1](guardian-screens-2026-12-07/tablet/88-pending-me-1.webp) [2](guardian-screens-2026-12-07/tablet/88-pending-me-2.webp) | [1](guardian-screens-2026-12-07/laptop/88-pending-me-1.webp) [2](guardian-screens-2026-12-07/laptop/88-pending-me-2.webp) | [1](guardian-screens-2026-12-07/desktop/88-pending-me-1.webp) |
| 05 내 정보 | `55-notification-settings` 알림 설정 페이지(공용, 보호자로 로그인) | [1](guardian-screens-2026-12-07/phone/55-notification-settings-1.webp) | [1](guardian-screens-2026-12-07/tablet/55-notification-settings-1.webp) | [1](guardian-screens-2026-12-07/laptop/55-notification-settings-1.webp) | [1](guardian-screens-2026-12-07/desktop/55-notification-settings-1.webp) |
| 어두운 화면 | `60-dark-me` 내 정보(어두운 화면 켬) | [1](guardian-screens-2026-12-07/phone/60-dark-me-1.webp) [2](guardian-screens-2026-12-07/phone/60-dark-me-2.webp) | [1](guardian-screens-2026-12-07/tablet/60-dark-me-1.webp) [2](guardian-screens-2026-12-07/tablet/60-dark-me-2.webp) | [1](guardian-screens-2026-12-07/laptop/60-dark-me-1.webp) [2](guardian-screens-2026-12-07/laptop/60-dark-me-2.webp) | [1](guardian-screens-2026-12-07/desktop/60-dark-me-1.webp) |
| 어두운 화면 | `61-dark-home` 홈 | [1](guardian-screens-2026-12-07/phone/61-dark-home-1.webp) [2](guardian-screens-2026-12-07/phone/61-dark-home-2.webp) [3](guardian-screens-2026-12-07/phone/61-dark-home-3.webp) | [1](guardian-screens-2026-12-07/tablet/61-dark-home-1.webp) [2](guardian-screens-2026-12-07/tablet/61-dark-home-2.webp) | [1](guardian-screens-2026-12-07/laptop/61-dark-home-1.webp) [2](guardian-screens-2026-12-07/laptop/61-dark-home-2.webp) | [1](guardian-screens-2026-12-07/desktop/61-dark-home-1.webp) [2](guardian-screens-2026-12-07/desktop/61-dark-home-2.webp) |
| 어두운 화면 | `62-dark-records` 주간 기록 | [1](guardian-screens-2026-12-07/phone/62-dark-records-1.webp) [2](guardian-screens-2026-12-07/phone/62-dark-records-2.webp) | [1](guardian-screens-2026-12-07/tablet/62-dark-records-1.webp) [2](guardian-screens-2026-12-07/tablet/62-dark-records-2.webp) | [1](guardian-screens-2026-12-07/laptop/62-dark-records-1.webp) [2](guardian-screens-2026-12-07/laptop/62-dark-records-2.webp) | [1](guardian-screens-2026-12-07/desktop/62-dark-records-1.webp) [2](guardian-screens-2026-12-07/desktop/62-dark-records-2.webp) |
| 어두운 화면 | `63-dark-notice` 대화상자: 가정통신문 | [1](guardian-screens-2026-12-07/phone/63-dark-notice-1.webp) [2](guardian-screens-2026-12-07/phone/63-dark-notice-2.webp) | [1](guardian-screens-2026-12-07/tablet/63-dark-notice-1.webp) | [1](guardian-screens-2026-12-07/laptop/63-dark-notice-1.webp) [2](guardian-screens-2026-12-07/laptop/63-dark-notice-2.webp) | [1](guardian-screens-2026-12-07/desktop/63-dark-notice-1.webp) |

## 4. 화면별 문제

표기: **잘림**(글·요소가 보이지 않음) · **겹침** · **가로 스크롤** · **글자** · **터치**(누름 영역) · **대비** · **일관성** · **내용**(문구·상태 표현).

### 4-1. 로그인·가입
- **내용** 로그인 오류("로그인 정보가 일치하지 않습니다", "이메일 인증이 필요합니다")가 일반 글자와 같은 굵기·색으로 '비밀번호를 잊으셨나요?' 아래에 한 줄 나올 뿐, 입력칸 테두리나 아이콘으로 표시되지 않습니다. 휴대폰에서는 안내 문장들 사이에 묻힙니다. ([휴대폰 04](guardian-screens-2026-12-07/phone/04-login-unverified-1.webp))
- **터치** '로그인/초대 코드로 가입' 탭 높이 38px, '비밀번호를 잊으셨나요?'·'인증 메일 다시 보내기' 글자 링크 높이 22px.
- **글자** 로그인 탭의 이메일·비밀번호 칸 이름이 모든 크기에서 숨겨져 있어(글자 크기 0, 칸 안 안내 글로만 보임) 입력을 시작하면 무슨 칸인지 사라집니다. 가입 탭은 칸 위에 이름이 보여 두 탭의 방식이 다릅니다.
- **일관성·내용(공용 페이지)** '인증 메일 다시 보내기 / 인증 확인'을 누르면 가는 `email-verification.html`은 초록 버튼·테두리 상자 등 보호자 포털과 전혀 다른 모양이고, "기존 배움터 로그인은 유지됩니다", **"교사 배움터로 돌아가기"** 링크가 보입니다. 보호자가 교사 화면으로 안내됩니다. ([휴대폰 06](guardian-screens-2026-12-07/phone/06-email-verification-1.webp)) — 이 파일은 교사·학생과 같이 쓰므로 바꾸려면 범위 결정이 필요합니다.
- 태블릿·큰 화면에서는 로그인 내용이 세로 가운데에 있어 위쪽 빈 공간이 큽니다(문제라기보다 여백 취향).

### 4-2. 위 띠(로고·자녀 고르기)
- **잘림·가로 스크롤(휴대폰, 높음)** 자녀 2명일 때 칩 줄이 `모두 보기 / 김바다 / 김하늘` 순서인데 세 번째 칩이 x=351~450px에 놓여 오른쪽 40%가 화면 밖으로 잘립니다. 칩 줄은 가로로 밀 수 있지만 스크롤바·흐림 표시가 없어 알아채기 어렵습니다. ([휴대폰 10-1](guardian-screens-2026-12-07/phone/10-home-1.webp))
- **잘림(휴대폰)** 한 자녀를 고르면 칩 줄이 밀려 '모두 보기' 칩이 로고 뒤로 사라집니다. 다시 '모두 보기'로 돌아가려면 칩 줄을 손가락으로 밀어야 합니다. ([휴대폰 12-1](guardian-screens-2026-12-07/phone/12-home-one-kid-1.webp))
- **잘림(노트북)** 자녀 4명이면 PC에서는 칩을 모두 늘어놓는데, 1280px에서 마지막 칩 '서지안 · 확인 중'이 화면 오른쪽에서 잘립니다. 959px 이하에서만 '바꾸기' 시트로 접히기 때문입니다. ([노트북 80-1](guardian-screens-2026-12-07/laptop/80-many-home-1.webp))
- **터치** 칩 높이 38px, 로고 링크 31px.
- **일관성** '바꾸기' 버튼과 시트의 '모두 보기' 동그라미에 글자 "모"가 들어가 있어 자녀 이름처럼 읽힙니다. ([휴대폰 81](guardian-screens-2026-12-07/phone/81-many-kid-sheet-1.webp))

### 4-3. 01 홈
- **순서(휴대폰, 중간)** 휴대폰에서는 '최근 메시지' 카드가 '할 일' 카드보다 먼저 나와, 회신이 필요한 가정통신문 목록이 두 번째 화면으로 밀립니다(코드에서 최근 메시지는 왼쪽 면, 할 일은 오른쪽 면에 있어 세로로 이으면 이 순서가 됨). ([휴대폰 10-1](guardian-screens-2026-12-07/phone/10-home-1.webp), [10-2](guardian-screens-2026-12-07/phone/10-home-2.webp))
- **내용** '최근 7일 새 기록'은 공유한 날 기준이라 2주 전 주간(11-23~11-27)도 '새 기록'으로 들어갑니다. 항목 제목이 모두 '주간 배움 요약'이라 구분은 날짜로만 합니다. ([휴대폰 10-3](guardian-screens-2026-12-07/phone/10-home-3.webp))
- **내용(승인 대기, 중간)** 큰 제목 "새로 확인할 것은 없어요", 할 일 카드 "지금은 확인할 일이 없어요" 바로 아래 "연결 확인 중 · 1"이 이어져 서로 어긋납니다. 승인 진행 단계(1 가입 → 4 연결 완료)는 '내 정보' 안쪽에만 있습니다. ([휴대폰 85-1](guardian-screens-2026-12-07/phone/85-pending-home-1.webp), [88-1](guardian-screens-2026-12-07/phone/88-pending-me-1.webp))
- **내용** 같은 반 형제 두 명이면 학급 전체 가정통신문이 자녀마다 한 번씩 두 번 뜹니다(자녀별로 따로 회신하는 구조). ([휴대폰 80-2](guardian-screens-2026-12-07/phone/80-many-home-2.webp))
- **글자** 숫자 카드 이름이 휴대폰에서 두 줄로 접힘('회신할 / 가정통신문').
- 공유된 것이 없는 보호자의 홈은 0·0·0 카드와 빈 카드 두 장만 있어 다음에 무엇을 기대하면 되는지 알기 어렵습니다. ([휴대폰 90-1](guardian-screens-2026-12-07/phone/90-blank-home-1.webp))

### 4-4. 02 주간 기록(학교생활 포함)
- **배치(휴대폰)** 숫자 카드 3개가 2열이라 세 번째 '최근 7일' 카드가 혼자 한 줄을 차지합니다. 승인 대기·빈 상태에서도 0이 크게 세 번 나옵니다. ([휴대폰 20-1](guardian-screens-2026-12-07/phone/20-records-1.webp), [86-1](guardian-screens-2026-12-07/phone/86-pending-records-1.webp))
- **일관성(높음)** 자녀 동그라미가 이름 첫 글자, 곧 **성**이라서 형제(김바다·김하늘)가 모두 "김"입니다. 구분은 동그라미 색(초록·하늘)뿐입니다. 메시지·가정통신문 목록, 내 정보에서도 같습니다. ([휴대폰 20-3](guardian-screens-2026-12-07/phone/20-records-3.webp), [40-1](guardian-screens-2026-12-07/phone/40-notices-1.webp))
- **길이(휴대폰)** 자녀 한 명에 학교생활 칸 3개 + 주간 요약 여러 장 + 마음 지원 요약이 이어져, 두 자녀면 학교생활을 펼쳤을 때 8화면이 넘습니다. 둘째 자녀를 보려면 첫째를 끝까지 내려야 합니다. ([휴대폰 21-1~8](guardian-screens-2026-12-07/phone/21-records-school-life-1.webp))
- **일관성** 출결 표시가 세 가지 방식입니다: 결석=주황 글자, 지각=노란 형광 칠, 조퇴=파란 글자. 위 요약 알약도 결석(주황 테두리)·지각(노랑 채움)·조퇴(파랑 테두리)·출석(회색)으로 제각각입니다. ([휴대폰 21-3](guardian-screens-2026-12-07/phone/21-records-school-life-3.webp))
- **터치** 이전 달/다음 달 40px, '결석·지각·조퇴' 고르기 42px, 보낸 알림 '취소' 36px, '마음 지원 요약' 접기 줄 29px.
- **글자** 출결 안내 문구 12px, 글자 수 표시 '0/200자' 10.8px.
- **오류** 출결 불러오기 실패 시 빨간 테두리 안내만 있고 '다시 시도' 버튼이 없습니다(칸을 접었다 펴야 다시 불러옴). ([휴대폰 72](guardian-screens-2026-12-07/phone/72-error-attendance-1.webp))
- 학습 기록의 '과목 · 내용'이 모두 회색 글자라 본문보다 흐리게 읽힙니다(대비 기준은 통과).

### 4-5. 03 메시지(목록·대화상자)
- **잘림** 목록의 마지막 메시지 미리보기는 한 줄 말줄임(…)입니다. 의도된 것이지만 휴대폰에서는 15자 남짓만 보입니다. ([휴대폰 30](guardian-screens-2026-12-07/phone/30-messages-1.webp))
- **내용(중간)** 대화상자 머리에 "김하늘 담당 교사 / 3학년 2반", 본문 첫 줄에 또 "김하늘 · 3학년 2반"이 반복됩니다. 메시지마다 "2026. 12. 7. 오전 8:45:38"처럼 초까지 전체 날짜가 12px로 붙습니다. ([휴대폰 31-1](guardian-screens-2026-12-07/phone/31-thread-1.webp))
- **흐름(중간)** 새 메시지는 '이 대화를 읽음으로 표시' 버튼을 눌러야 읽음이 됩니다("열어 보기만 해서는 읽음으로 바뀌지 않아요"). 버튼이 대화 맨 아래에 있어 휴대폰에서는 끝까지 내려야 보입니다. ([휴대폰 31-2](guardian-screens-2026-12-07/phone/31-thread-2.webp))
- **공간(휴대폰)** 아래 답장 영역(이름 + 2줄 입력칸 + 전체 폭 버튼)이 약 190px, 화면의 23%를 차지합니다. 키보드가 올라오면 대화가 거의 보이지 않을 것입니다.
- **잘림(태블릿·PC)** 입력칸 안내 글 "담당 교사에게 보낼 내용을 2000자 이내로 적어 주세요."가 두 줄인데 칸 높이는 한 줄이라 둘째 줄이 반쯤 잘립니다. ([태블릿 31](guardian-screens-2026-12-07/tablet/31-thread-1.webp), [큰 화면 31](guardian-screens-2026-12-07/desktop/31-thread-1.webp))
- **터치** 닫기(✕) 40×40px.
- **내용** 빈 대화도 같은 틀이라 "아직 주고받은 메시지가 없습니다." 한 줄만 있고 무엇을 보내면 좋을지 안내가 없습니다. ([휴대폰 93](guardian-screens-2026-12-07/phone/93-blank-thread-1.webp))

### 4-6. 04 가정통신문(목록·대화상자)
- **겹침/배치** 제목이 두 줄이 되면 안 읽음 주황 점(●)이 혼자 윗줄에 남고 제목은 아랫줄로 내려갑니다. 휴대폰·노트북 모두 보입니다. ([휴대폰 40-1](guardian-screens-2026-12-07/phone/40-notices-1.webp) '12월 현장체험학습', [노트북 40](guardian-screens-2026-12-07/laptop/40-notices-1.webp))
- **내용** '안내' 통신문도 '회신 필요'(노란 알약)로 표시됩니다. 확인 회신을 받는 설계이지만 목록만 봐서는 왜 회신이 필요한지 알기 어렵습니다.
- **내용(중간)** 상세에서 제목이 머리와 본문에 두 번, "읽음만으로는 동의가 되지 않습니다"가 두 번(안내 + 맨 아래 면책 문구) 나옵니다. '1차'라는 표시는 보호자에게 낯선 말입니다. ([휴대폰 42](guardian-screens-2026-12-07/phone/42-notice-consent-1.webp))
- **흐름** '읽음 확인' 버튼과 '회신 고르기'가 따로 있어 동의 요청 하나에 두 번 눌러야 합니다(읽음과 동의를 분리한 의도된 설계).
- **내용** 회신을 마친 안내의 '회신 바꾸기'에는 선택지가 '확인' 하나뿐이고 지금 고른 값이 눌린 상태로 표시되지 않습니다. ([휴대폰 44](guardian-screens-2026-12-07/phone/44-notice-replied-1.webp))
- **터치** 거르기 칩(전체·회신 필요·회신 완료) 36px.
- **대비** '동의 요청'(주황 #d84a24)·'안내'(파랑 #0097e6) 알약 12px 글자의 대비가 각각 3.96~4.26, 2.97~3.19로 4.5 미만입니다.

### 4-7. 05 내 정보·알림 설정
- **가로 넘침(노트북, 중간)** 1280px 펼친 책 왼쪽 면에서 '초대 코드 연결 요청' 버튼이 카드 오른쪽 테두리 밖으로 15px 나갑니다(카드 오른쪽 584px, 버튼 599px). 1920px에서는 괜찮습니다. ([노트북 50-1](guardian-screens-2026-12-07/laptop/50-me-1.webp))
- **잘림(노트북)** 같은 면에서 '연결된 자녀' 카드 아래쪽이 면 밖으로 잘려(왼쪽 면 31px 넘침) 초대 코드 칸 아래가 보이지 않는데, 면이 스크롤된다는 표시가 없습니다.
- **내용** 큰 제목 "내 보호자 포털"과 카드 안 작은 제목 "내 보호자 포털"이 반복됩니다. 머리 설명 문장이 비어 있습니다.
- **일관성** '홈으로'(내 정보)와 알림 설정 페이지의 '홈으로'는 보호자 포털이 아니라 사이트 첫 화면(`/`)으로 갑니다. 알림 설정 페이지에서 보호자 포털로 돌아가는 길이 없습니다. ([휴대폰 55](guardian-screens-2026-12-07/phone/55-notification-settings-1.webp))
- **일관성(공용 페이지)** 알림 설정 페이지는 초록 소제목·아이콘 카드·회색 버튼으로, 보호자 포털의 '교정지 위 형광펜' 모양과 다릅니다.
- 승인 진행 단계(1~4)는 보기 좋게 정리돼 있으나 '내 정보'에만 있습니다(4-3 참고).

### 4-8. 알림(토스트)
- **겹침·잘림(휴대폰, 높음)** 아래쪽 검은 알림이 `left:50%` 기준으로 놓여 폭이 화면의 절반(약 195px)으로 눌립니다. "초대 코드가 만료되었거나 현재 이메일과 일치하지 않습니다." 한 문장이 4줄로 접히고, 알약 모양 모서리와 어울리지 않으며, 아래 '처음으로 · 01 홈' 버튼과 할 일 목록을 가립니다. ([휴대폰 51-2](guardian-screens-2026-12-07/phone/51-me-invite-error-2.webp), [70](guardian-screens-2026-12-07/phone/70-error-inbox-home-1.webp))
- **내용** 오류와 완료 알림이 같은 모양(검은 바탕)이고 5초 뒤 사라집니다. 노트북에서는 한 줄로 잘 보입니다. ([노트북 51-1](guardian-screens-2026-12-07/laptop/51-me-invite-error-1.webp))

### 4-9. 오류 상태
- **내용(높음)** 메시지·가정통신문을 불러오지 못하면
  - 홈 큰 제목이 "새로 확인할 것은 **없어요**", 회신·대화 숫자 카드가 0으로 나옵니다.
  - 메시지 메뉴는 "교사가 승인한 자녀 연결이 있어야 메시지를 주고받을 수 있습니다." — 연결이 없는 것처럼 읽힙니다.
  - 가정통신문 메뉴도 같은 방식이고, 아래 메뉴의 빨간 숫자도 사라집니다.
  - 실패 안내는 5초짜리 알림 하나뿐이고 '다시 시도' 버튼이 없습니다.
  ([휴대폰 70](guardian-screens-2026-12-07/phone/70-error-inbox-home-1.webp), [71](guardian-screens-2026-12-07/phone/71-error-inbox-messages-1.webp))

### 4-10. PC 펼친 책(노트북·큰 화면)
- **잘림(노트북 1280×800)** 책 높이가 낮아 면마다 내용이 아래에서 잘리는 일이 잦습니다(홈 왼쪽 면 '최근 메시지'의 두 번째 '대화 열기', 내 정보 '연결된 자녀'). 면 안 스크롤은 되지만 스크롤바가 얇아 거의 보이지 않고 다른 표시도 없어 내용이 끝난 것처럼 보입니다. ([노트북 10-1](guardian-screens-2026-12-07/laptop/10-home-1.webp))
- **균형** 주간 기록·메시지·가정통신문은 왼쪽 면에 제목과 숫자만 있고 대부분 비어 있으며, 실제 내용은 오른쪽 면에만 길게 쌓입니다. 큰 화면에서 특히 눈에 띕니다. ([큰 화면 21-1](guardian-screens-2026-12-07/desktop/21-records-school-life-1.webp), [노트북 40](guardian-screens-2026-12-07/laptop/40-notices-1.webp))
- **터치·글자** 아래 점 메뉴(32×32px, 이름은 마우스를 올려야 보임), 안내 '화살표·점을 누르거나 ← → 키…' 12px, 점 위 숫자 10px.
- 대화상자(620px)가 오른쪽에서 책을 덮습니다. 정상 동작이며 뒤 배경은 어둡게 처리됩니다.
- 표지 애니메이션은 탭(세션)마다 한 번, 아무 곳이나 누르면 건너뛰고 '동작 줄이기' 설정을 따릅니다. ([노트북 05](guardian-screens-2026-12-07/laptop/05-cover-1.webp))

### 4-11. 어두운 화면
- 다섯 메뉴와 대화상자 모두 글자·카드·형광펜이 무너지지 않았습니다. 색 대비 자동 점검에서도 새 문제는 나오지 않았습니다. ([휴대폰 61-1](guardian-screens-2026-12-07/phone/61-dark-home-1.webp), [63-1](guardian-screens-2026-12-07/phone/63-dark-notice-1.webp))
- 알림 설정 페이지는 이번에 밝은 화면만 찍었습니다.

## 5. 기기 크기별 차이

| 항목 | 휴대폰 390×844 | 태블릿 768×1024 | 노트북 1280×800 | 큰 화면 1920×1080 |
|---|---|---|---|---|
| 기본 구조 | 메뉴 한 장씩 세로로 넘김 + 아래 5칸 메뉴 | 휴대폰과 같음 | 펼친 책: 왼쪽·오른쪽 면이 각자 스크롤, 양옆 화살표 + 아래 점 | 노트북과 같음, 책 폭 1200px 고정 |
| 자녀 고르기 | 칩 줄(2명이면 잘림), 3명 이상이면 '바꾸기' 시트 | 칩 2명은 다 보임, 3명 이상 시트 | 칩을 모두 늘어놓음(4명이면 오른쪽 잘림) | 칩을 모두 늘어놓음 |
| 홈 순서 | 최근 메시지 → 할 일 | 같음 | 왼쪽 면 최근 메시지, 오른쪽 면 할 일 | 같음 |
| 대화상자 | 화면 전체 | 오른쪽 620px | 오른쪽 620px | 오른쪽 620px(화면 1/3) |
| 답장 입력 | 입력칸·버튼 위아래 | 옆으로, 안내 글 잘림 | 옆으로, 안내 글 잘림 | 옆으로, 안내 글 잘림 |
| 알림(토스트) | 폭 절반으로 눌려 여러 줄, 내용 가림 | 비교적 넓음 | 책 아래쪽 한 줄 | 한 줄 |
| 페이지 넘김 | 끝까지 밀면 다음 장 | 같음 | 화살표·점·←→ 키, 넘김 애니메이션 | 같음 |
| 표지 | 없음 | 없음 | 첫 로그인 때 | 첫 로그인 때 |
| 눈에 띄는 문제 | 칩 잘림, 토스트, 답장 영역 큼, 작은 글자 | 아래 메뉴가 744px로 지나치게 넓음, 빈 여백 | 면 높이 부족으로 잘림, 초대 버튼 넘침 | 왼쪽 면이 비어 균형 어긋남 |

## 6. 자동 점검 요약

- 페이지 가로 넘침: 0건(네 크기 모두). 화면 밖 요소: 휴대폰 자녀 칩(위 4-2)만.
- 색 대비(axe-core, AA 4.5:1 기준) 미달: 주황 알약 `#d84a24`(3.96~4.26), 파랑 알약 `#0097e6`(2.97~3.19), 모두 12px 굵은 글자. 해당: '동의 요청', '안내', '조퇴', '결석' 알약, 상세 판 머리 알약.
- 13px 미만 글자(보호자용으로 작다고 본 기준):
  - 11px: 휴대폰·태블릿 아래 메뉴 이름(홈·주간 기록·메시지·가정통신문·내 정보), 메뉴 위 숫자
  - 12px: 상태 알약 전부, 메시지 시각·'담당 교사'·'보호자(나)', 출결 안내, 가정통신문 면책 문구, 가입 '12자 이상' 안내, PC 넘김 안내
  - 10~10.8px: PC 점 위 숫자, 결석 알림 글자 수
- 44×44px 미만 누름 영역: 자녀 칩 38px, 로그인/가입 탭 38px, 거르기 칩 36px, 닫기 40px, 이전/다음 달 40px, 어두운 화면 40px, 결석 알림 '취소' 36px, 글자 링크(대화 열기·비밀번호 찾기·인증 메일) 22px, 마음 지원 요약 접기 29px, PC 점 32px, 로고 31px.

## 7. 개선 후보(심각도 순)

심각도: **높음** = 잘못 이해하게 하거나 쓰기 어려움 / **중간** = 불편·가독성 저하 / **낮음** = 다듬기. "범위" 열의 '공용'은 교사·학생과 같이 쓰는 파일이라 바꾸기 전에 결정이 필요하다는 뜻입니다.

| # | 심각도 | 개선 후보 | 근거 | 범위 |
|---|---|---|---|---|
| 1 | 높음 | 메시지·가정통신문 불러오기 실패를 "없음"과 구분: 홈·메시지·가정통신문에 오류 상자 + '다시 시도' 버튼, 숫자는 '–'로 | 4-9 | 보호자 |
| 2 | 높음 | 휴대폰 위 띠 자녀 고르기 다시 설계: 2명부터 '바꾸기' 시트로 접거나 칩 줄을 띠 아래 한 줄로 내리기, 고른 뒤에도 '모두 보기'가 보이게 | 4-2 | 보호자 |
| 3 | 높음 | 알림(토스트) 폭을 화면 기준으로(좌우 16px 여백), 오류는 다른 색·아이콘, 아래 메뉴·버튼을 가리지 않는 위치, 오류는 사용자가 닫을 때까지 | 4-8 | 보호자 |
| 4 | 높음 | 자녀 동그라미를 성 대신 이름 첫 글자(하늘→"하")로, 색 외에 글자로도 구분 | 4-4 | 보호자 |
| 5 | 높음 | 보호자용 이메일 인증 안내: 공용 페이지에서 보호자일 때 문구·돌아가기 링크를 보호자 포털로, 또는 보호자 포털 안에 인증 안내 넣기 | 4-1 | 공용 |
| 6 | 중간 | 휴대폰 홈 순서를 '할 일' 먼저로, 승인 대기일 때는 홈에 진행 단계(1~4)를 바로 보여 주고 "없어요" 문구와 충돌하지 않게 | 4-3 | 보호자 |
| 7 | 중간 | 상태 알약 색 대비 올리기(주황·파랑 글자 진하게 또는 채움형으로), 출결 결석·지각·조퇴 표시 방식 하나로 통일 | 4-4, 4-6, 6 | 보호자 |
| 8 | 중간 | 누름 영역 44px 이상으로(칩·탭·거르기·닫기·이전/다음 달·취소·글자 링크) | 6 | 보호자 |
| 9 | 중간 | 글자 크기 최소 13px(아래 메뉴 이름·알약·시각), 보호자 대상 본문 16~17px 유지 | 6 | 보호자 |
| 10 | 중간 | 대화상자 정리: 제목·학급 반복 없애기, 메시지 시각은 날짜 묶음 + '오전 8:45'만, 휴대폰 답장 영역 줄이기, 입력칸 안내 글 짧게(잘림 해결), 대화를 열면 읽음 처리할지 결정 | 4-5 | 보호자(읽음 방식은 정책 판단) |
| 11 | 중간 | 가정통신문 목록에서 안 읽음 점을 제목 앞 같은 줄에 고정, '안내 · 확인 회신 필요'처럼 왜 회신이 필요한지 표시, 상세의 중복 문구 줄이기, 회신한 값은 눌린 상태로 | 4-6 | 보호자 |
| 12 | 중간 | 노트북(1280×800) 펼친 책: 면 높이 부족 대응(면 안 스크롤 표시·아래 흐림, 또는 1366px 이하는 한 면 보기), 초대 코드 버튼 넘침 고치기, 자녀 4명 이상 칩 잘림 | 4-7, 4-10 | 보호자 |
| 13 | 중간 | 주간 기록을 자녀별로 나눠 보기(자녀 탭·접기), 학교생활 세 칸과 주간 요약 구분 | 4-4 | 보호자 |
| 14 | 중간 | 출결 등 칸 안 오류에 '다시 시도' 버튼 | 4-4 | 보호자 |
| 15 | 중간 | 로그인 오류를 입력칸 가까이, 오류 색·아이콘으로 표시하고 휴대폰 로그인 칸 이름 보이기 | 4-1 | 보호자 |
| 16 | 낮음 | 휴대폰 숫자 카드 3개를 한 줄 3칸 또는 가로 목록으로, 0일 때는 작게 | 4-4 | 보호자 |
| 17 | 낮음 | 빈 상태 문구에 다음 행동 안내(예: "선생님이 이번 주 기록을 공유하면 금요일쯤 여기에 보여요") | 4-3, 4-5 | 보호자 |
| 18 | 낮음 | PC 펼친 책 왼쪽 면 활용(주간 기록 목록·필터를 왼쪽에, 상세를 오른쪽에) | 4-10 | 보호자 |
| 19 | 낮음 | 태블릿 아래 메뉴 폭 제한(예: 최대 520px 가운데) | 5 | 보호자 |
| 20 | 낮음 | '내 정보' 제목 반복 정리, '홈으로'·알림 설정에서 보호자 포털로 돌아오는 길 | 4-7 | 보호자 / 공용 |
| 21 | 낮음 | '최근 7일 새 기록' 기준을 주간 날짜로, '주간 배움 요약' 항목에 주간 날짜를 제목으로 | 4-3 | 보호자 |
| 22 | 낮음 | 같은 반 형제의 같은 가정통신문을 하나로 묶어 보여 주기(회신은 자녀별 유지) | 4-3 | 보호자(서버 응답 구조 확인 필요) |

## 8. 이번 점검에서 다루지 않은 것

- 실제 휴대폰 기기(iOS Safari·삼성 인터넷)의 글꼴·주소창 높이·키보드가 올라온 상태. 이번 캡처는 Chromium 흉내입니다.
- 비밀번호 재설정 메일, 푸시 알림 실제 수신, 가정통신문 수정본(2차) 표시, 번역된 메시지 표시(교사 쪽 번역 기능이 필요).
- 화면 읽기 프로그램으로 직접 읽어 보는 점검(자동 점검은 색 대비만 돌림).
- 교사·학생 화면(각자 다른 세션 담당).
