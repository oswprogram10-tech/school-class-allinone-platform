# 보호자 화면 고침 결과 (2026-12-07)

[보호자 화면 점검](guardian-screen-audit-2026-12-07.md)의 개선 후보 중 사용자가 고르거나 맡긴 것을 고친 결과입니다.

- 검증 환경: 로컬 에뮬레이터(127.0.0.1:5200)와 합성 데이터만 썼습니다. 실제 운영 사이트와 실데이터에는 접속하지 않았습니다.
- 바꾼 파일:
  - 보호자 화면: `cloud/site/guardian*.js`, `guardian*.css`, `guardian.html`
  - 공용 파일 두 개(보호자일 때만 달라지게): `email-verification.html/.js`, `notifications.js`
  - 위에 맞춘 테스트와 기준 기록

## 1. 사용자 결정에 따른 고침

| 번호 | 결정 | 한 일 |
|---|---|---|
| 1 | 문구를 새로 쓰기 | 메시지·가정통신문을 불러오지 못하면 아래처럼 바뀝니다.<br>• 홈 제목: "소식을 **불러오지 못했어요**"<br>• 숫자 칸: '–'<br>• 할 일, 메시지, 가정통신문 칸: 빨간 오류 상자와 **'다시 시도'** 버튼<br>• 상자 문구: "받은 소식이 없는 것이 아니라, 가져오는 중에 연결이 끊겼어요. … 주간 기록과 내 정보는 그대로 볼 수 있어요."<br>• 다시 시도가 성공하면 "다시 불러왔어요", 실패하면 "아직 불러오지 못했어요"를 알립니다.<br>• "교사가 승인한 연결이 있어야…" 문구는 실제로 연결이 없을 때만 나옵니다.<br>• 불러오는 중에는 "불러오는 중이에요"가 나옵니다. |
| 2 | 휴대폰 크기에 맞게 바뀌기 | 자녀 칩을 고정 기준(959px 이하·3명 이상)으로 접던 방식을 바꿨습니다.<br>• 이제는 **위 띠에 실제로 다 들어가는지**를 재서 정합니다. 다 들어가면 칩을 늘어놓고, 넘치면 '모두 보기 ▾ 바꾸기' 버튼 하나로 접습니다.<br>• 창 크기가 바뀔 때마다 다시 잽니다. 그래서 휴대폰에서 2명일 때도, PC에서 4명일 때도 잘리지 않습니다.<br>• '모두 보기'는 시트 맨 위에 항상 있습니다.<br>• '모두'를 뜻하는 동그라미에 들어가던 글자 "모"는 두 사람 그림으로 바꿨습니다. |
| 3 | 휴대폰 크기에 맞게 바뀌기 | 알림(토스트)을 화면 폭에 맞췄습니다.<br>• 휴대폰은 좌우 12px만 남기고 꽉 차게, 넓은 화면은 가운데 최대 560px입니다.<br>• 아래 메뉴 바로 위에 뜹니다.<br>• 오류는 빨간 테두리, ! 아이콘, ✕ 표시로 따로 보입니다. 누르거나 Esc를 누르면 닫히고, 그대로 두면 12초 동안 보입니다. 완료 안내는 5초입니다.<br>• 오류를 끝까지 남기지 않은 까닭: 아래 '다시 시도' 버튼을 가렸기 때문입니다. |
| 4 | 이름 글자는 그대로, 부모가 사진을 바꿀 수 있게 | '내 정보 → 연결된 자녀'에서 자녀마다 **사진 넣기 / 사진 바꾸기 / 기본으로**를 누를 수 있습니다.<br>• 고른 사진은 가운데를 정사각형으로 잘라 160px로 줄인 뒤 **이 기기(브라우저 저장소)에만** 저장합니다. 학교 서버나 선생님께는 보내지 않습니다.<br>• 다른 기기에서는 이름 글자로 보이고, 화면에도 그렇게 적었습니다.<br>• 사진은 위 띠, 홈, 목록, 주간 기록 등 동그라미가 나오는 모든 곳에 함께 보입니다. |
| 5 | 고치기 | 보호자 로그인 화면의 '인증 메일 다시 보내기' 링크에 `?from=guardian`을 붙였습니다.<br>• 이 링크로 들어온 공용 인증 페이지는 보호자용 문구를 보여 주고, **'보호자 포털로 돌아가기'**(`/guardian.html`)로 돌아갑니다.<br>• 인증이 끝난 뒤 문구도 "보호자 포털로 돌아가 로그인해 주세요"입니다.<br>• 교사·학생이 보는 같은 페이지는 바뀌지 않습니다(확인함). |

### 사진 기능 조사(프로젝트 규칙)

| 후보 | 라이선스 | 최근 활동 | 판단 |
|---|---|---|---|
| fengyuanchen/cropperjs | MIT | 2026-11 | 자르기 화면이 풍부하지만, 동그라미 하나에는 과합니다. 새 의존성이기도 합니다. |
| nodeca/pica | MIT | 2026-08 | 고품질 축소용입니다. 160px 동그라미에는 필요 없습니다. |
| Donaldcwl/browser-image-compression | MIT | 2024-03 | 유지가 뜸합니다. |

- 결론: 새 의존성 없이 브라우저 기본 기능(`Image.decode` + `canvas`)으로 가운데를 정사각형으로 자르고 JPEG로 저장했습니다. 코드를 가져오지 않았습니다.
- 알려진 제한:
  - 사진은 기기와 브라우저마다 따로입니다.
  - 브라우저 데이터를 지우면 사진이 사라집니다.
  - 공용 기기에서 다른 보호자가 로그인해도 자녀 연결 번호가 달라 서로의 사진은 보이지 않습니다. 다만 사진 자체는 그 기기에 남으므로, 공용 기기에서는 '기본으로'를 눌러 지우는 것이 안전합니다.

## 2. 그 밖에 고친 것(점검 번호)

| 번호 | 한 일 |
|---|---|
| 6 | 홈 순서와 승인 대기 화면을 고쳤습니다.<br>• 휴대폰 홈 순서: 제목 → 숫자 → **할 일** → 최근 메시지<br>• PC 펼친 책: 왼쪽 면에 최근 메시지, 오른쪽 면에 할 일을 두어 두 면의 무게를 맞췄습니다.<br>• 승인 대기일 때: 홈 제목이 "선생님이 연결을 **확인하고 있어요**"이고, 할 일에 진행 단계(1 가입 → 4 연결 완료)가 바로 보입니다. |
| 7 | 색 알약(동의 요청·안내·결석·조퇴)을 형광펜 칠 + 검정 글자로 바꿔 대비를 맞췄습니다.<br>출결 표시는 결석 주황, 지각 노랑, 조퇴 파랑으로, 모두 같은 칠 방식입니다. |
| 8 | 누름 영역을 44px 이상으로 넓혔습니다. 대상: 자녀 칩, 로그인 탭, 거르기, 닫기, 이전/다음 달, 취소, 글자 링크, 마음 지원 요약 접기, PC 점, 로고, 사진 버튼 |
| 9 | 13px보다 작은 글자를 없앴습니다. 대상: 아래 메뉴 이름, 알약, 메시지 시각, 출결 안내, 면책 문구, 글자 수, PC 안내, 숫자 표시 |
| 10 | 대화 창을 정리했습니다.<br>• 머리와 본문에서 반복되던 이름·학급을 없앴습니다.<br>• 시각은 날짜 묶음('오늘', '12월 5일 (금)') + '오전 8:45'로 바꿨습니다.<br>• '새 메시지 N개 · 이 대화를 읽음으로 표시'를 대화 **위쪽**으로 옮겼습니다.<br>• 답장 칸: 한 줄 입력과 '보내기' 버튼을 옆에 두고, 입력하면 칸이 늘어납니다. 안내 글은 "선생님께 보낼 메시지"로 줄여 잘리지 않습니다.<br>• 읽음 처리 방식(열면 자동 읽음인지)은 정책이라 그대로 두었습니다. |
| 11 | 가정통신문을 정리했습니다.<br>• 안 읽음 점이 제목 앞 같은 줄에 붙습니다.<br>• 목록 알약은 '동의 회신 필요 / 확인 회신 필요'로 나눴습니다.<br>• 상세에서 반복되던 제목과 "읽음만으로…" 중복을 없앴습니다.<br>• '1차' 표시는 지우고, 수정본만 '내용 수정됨 (2차)'로 보입니다.<br>• 이미 보낸 회신은 눌린 상태로 보입니다. |
| 12 | 노트북(1280×800)을 고쳤습니다.<br>• 면 안에 더 내려 볼 내용이 있으면 아래를 흐리게 하고 스크롤 막대를 진하게 했습니다.<br>• 초대 코드 버튼이 카드 밖으로 넘치던 것을 고쳤습니다.<br>• 자녀 4명이면 칩을 접습니다(2번). |
| 13 | 주간 기록을 자녀별로 보기 쉽게 했습니다.<br>• 자녀가 둘 이상이면 머리에 **바로 가기** 칩이 있습니다(누르면 그 자녀로 내려감).<br>• 자녀마다 '학교생활'과 '주간 배움 요약' 소제목으로 나눴습니다. |
| 14 | 출결, 알림장, 보낸 알림을 불러오지 못하면 칸 안에 '다시 시도' 버튼이 생깁니다. |
| 15 | 로그인을 고쳤습니다.<br>• 이메일·비밀번호 칸 이름이 보입니다.<br>• 오류는 빨간 상자와 ! 아이콘으로 나오고, 해당 입력칸도 빨갛게 표시됩니다(다시 입력하면 풀림). |
| 16 | 숫자 카드를 휴대폰에서도 3칸 한 줄로 바꾸고, 0은 작고 흐리게 했습니다. 이름도 짧게 바꿨습니다('회신할 통신문', '안 읽은 대화', '최근 7일 기록'). |
| 17 | 빈 상태 문구에 다음에 할 일을 적었습니다(예: 초대 코드 입력하러 가기, 연결 진행 상황 보기, 메시지 보내러 가기, 먼저 메시지 보내 보기). |
| 19 | 태블릿 아래 메뉴는 최대 560px로 가운데에 둡니다. |
| 20 | '내 정보'를 정리했습니다.<br>• 제목 반복을 정리했습니다("내 **정보**", 카드 안은 "보호자 계정").<br>• '홈으로'는 사이트 첫 화면 대신 **보호자 포털 첫 장(홈)**으로 갑니다.<br>• 알림 설정 페이지에 보호자로 들어가면 '홈으로'가 '보호자 포털로'(`/guardian.html#me`)로 바뀝니다. |
| 21 | '최근 7일 새 기록'은 공유한 날이 아니라 **그 주의 마지막 날**로 정합니다. 항목 제목은 '12월 7일 ~ 12월 11일 배움 요약'처럼 주간 날짜로 바꿨습니다. |

**하지 않은 것**
- 18(PC 왼쪽 면 활용): 책 바깥·장 넘김을 다시 만드는 일과 묶여 있어 미뤘습니다.
- 22(형제 같은 통신문 묶기): 서버 응답 구조를 바꿔야 해서 하지 않았습니다.
- 공용 페이지(이메일 인증·알림 설정)의 모양(초록 버튼 등): 교사·학생과 같이 쓰는 파일이라 문구·링크만 바꿨습니다.

## 3. 다시 찍은 결과

자동 점검을 네 크기, 145장 화면에 다시 돌렸습니다.

| 항목 | 고치기 전 | 고친 뒤 |
|---|---|---|
| 가로 넘침·화면 밖 요소 | 자녀 칩 | **0건** |
| 색 대비(AA) 미달 | 주황·파랑 알약 | **0건** |
| 13px 미만 글자 | 아래 메뉴·알약 등 | **0건** |
| 44px 미만 누름 영역 | 칩·탭·링크 등 | **0건** |

### 휴대폰(390×844)

| 화면 | 고치기 전 | 고친 뒤 |
|---|---|---|
| 불러오기 실패(홈) | ![](guardian-screens-2026-12-07/phone/70-error-inbox-home-1.webp) | ![](guardian-screens-2026-12-07-after/phone/70-error-inbox-home-1.webp) |
| 불러오기 실패(메시지) | ![](guardian-screens-2026-12-07/phone/71-error-inbox-messages-1.webp) | ![](guardian-screens-2026-12-07-after/phone/71-error-inbox-messages-1.webp) |
| 홈(자녀 2명, 할 일 먼저) | ![](guardian-screens-2026-12-07/phone/10-home-1.webp) | ![](guardian-screens-2026-12-07-after/phone/10-home-1.webp) |
| 자녀 고르기(한 명 골랐을 때 → 시트) | ![](guardian-screens-2026-12-07/phone/12-home-one-kid-1.webp) | ![](guardian-screens-2026-12-07-after/phone/81-many-kid-sheet-1.webp) |
| 오류 알림(토스트) | ![](guardian-screens-2026-12-07/phone/51-me-invite-error-2.webp) | ![](guardian-screens-2026-12-07-after/phone/51-me-invite-error-2.webp) |
| 내 정보 + 자녀 사진 | ![](guardian-screens-2026-12-07/phone/50-me-1.webp) | ![](guardian-screens-2026-12-07-after/phone/50-me-1.webp) |
| 이메일 인증(보호자) | ![](guardian-screens-2026-12-07/phone/06-email-verification-1.webp) | ![](guardian-screens-2026-12-07-after/phone/06-email-verification-1.webp) |
| 알림 설정(보호자) | ![](guardian-screens-2026-12-07/phone/55-notification-settings-1.webp) | ![](guardian-screens-2026-12-07-after/phone/55-notification-settings-1.webp) |
| 승인 대기 홈 | ![](guardian-screens-2026-12-07/phone/85-pending-home-1.webp) | ![](guardian-screens-2026-12-07-after/phone/85-pending-home-1.webp) |
| 대화 창 | ![](guardian-screens-2026-12-07/phone/31-thread-1.webp) | ![](guardian-screens-2026-12-07-after/phone/31-thread-1.webp) |
| 빈 대화 | ![](guardian-screens-2026-12-07/phone/93-blank-thread-1.webp) | ![](guardian-screens-2026-12-07-after/phone/93-blank-thread-1.webp) |
| 동의 요청 통신문 | ![](guardian-screens-2026-12-07/phone/42-notice-consent-1.webp) | ![](guardian-screens-2026-12-07-after/phone/42-notice-consent-1.webp) |
| 가정통신문 목록 | ![](guardian-screens-2026-12-07/phone/40-notices-1.webp) | ![](guardian-screens-2026-12-07-after/phone/40-notices-1.webp) |
| 주간 기록(바로 가기) | ![](guardian-screens-2026-12-07/phone/20-records-1.webp) | ![](guardian-screens-2026-12-07-after/phone/20-records-1.webp) |
| 출결 표시 통일 | ![](guardian-screens-2026-12-07/phone/21-records-school-life-3.webp) | ![](guardian-screens-2026-12-07-after/phone/21-records-school-life-3.webp) |
| 출결 불러오기 실패 | ![](guardian-screens-2026-12-07/phone/72-error-attendance-1.webp) | ![](guardian-screens-2026-12-07-after/phone/72-error-attendance-1.webp) |
| 로그인 오류 | ![](guardian-screens-2026-12-07/phone/03-login-error-1.webp) | ![](guardian-screens-2026-12-07-after/phone/03-login-error-1.webp) |
| 빈 홈 | ![](guardian-screens-2026-12-07/phone/90-blank-home-1.webp) | ![](guardian-screens-2026-12-07-after/phone/90-blank-home-1.webp) |

### 태블릿·노트북

| 화면 | 고치기 전 | 고친 뒤 |
|---|---|---|
| 태블릿 홈(칩 다 보임, 아래 메뉴 폭) | ![](guardian-screens-2026-12-07/tablet/10-home-1.webp) | ![](guardian-screens-2026-12-07-after/tablet/10-home-1.webp) |
| 노트북 홈(면 아래 흐림, 할 일 오른쪽) | ![](guardian-screens-2026-12-07/laptop/10-home-1.webp) | ![](guardian-screens-2026-12-07-after/laptop/10-home-1.webp) |
| 노트북 자녀 4명(칩 접힘) | ![](guardian-screens-2026-12-07/laptop/80-many-home-1.webp) | ![](guardian-screens-2026-12-07-after/laptop/80-many-home-1.webp) |
| 노트북 내 정보(초대 버튼 넘침) | ![](guardian-screens-2026-12-07/laptop/50-me-1.webp) | ![](guardian-screens-2026-12-07-after/laptop/50-me-1.webp) |

## 4. 검증

| 검증 | 결과 |
|---|---|
| `node --test tests/test_z7_guardian_school_life.js` | 29/29 통과<br>홈 순서 테스트를 '할 일 → 최근 메시지'로 고쳤습니다. |
| `node --test tests/test_guardian_portal_walkthrough.js` | 15/15 통과<br>기준 기록(`tests/fixtures/guardian_portal_walkthrough.json`)은 이번에 바뀐 화면대로 다시 만들었습니다.<br>숫자 카드 이름과 회신 시각 형식 두 줄을 맞췄습니다. |
| `test_email_verification_ui.js`, `test_menu_m13.js` | 통과<br>교사·학생 화면은 그대로입니다. |
| `node tests/test_public_korean_labels.js` | 통과 |
| `python -m unittest discover -s tests -p "test_guardian*.py"` | 100개 통과 |
| `test_design_tokens.py` | 31개 통과 |
| 이메일 인증·알림 설정·파이어베이스 관련 테스트 | 통과 |
| `tests/test_prod_bugfix_ui.js` | 1건 실패<br>바꾸기 전에도 똑같이 실패하던 교사 화면 항목입니다. 이번 변경과 관계없습니다. |
