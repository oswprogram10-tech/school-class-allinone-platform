# 학교 관리자 화면 분석 (2026-12-07)

학교 관리자 화면(`/school-admin.html`)과 학교 등록 신청 화면(`/school-apply.html`)을 기능별로 캡처하고 문제를 정리했습니다. **디자인은 아직 고치지 않았습니다.** 무엇을 바꿀지는 이 문서를 보고 정해 주세요.

- 기준 코드: `main` 39431fe3 (e6056775 포함)
- 대상 파일: `cloud/site/school-admin.html` · `school-admin.js` · `school-admin.css`, `cloud/site/school-apply.html` · `school-apply.js`
- 스크린샷: [`school-admin-screens-2026-12-07/`](school-admin-screens-2026-12-07/) 아래 기기별 폴더(`phone` 390×844, `tablet` 768×1024, `laptop` 1280×800, `desktop` 1920×1080). 화면 34개 × 기기 4종 = 136장, webp 축소본.
- 측정값: [`school-admin-screens-2026-12-07/metrics.json`](school-admin-screens-2026-12-07/metrics.json) (가로 넘침, 44px보다 작은 버튼, 글자 크기 분포, 색 대비)

## 어떻게 찍었나

- 로컬 데모 에뮬레이터(`python -B scripts/firebase_local.py start`, 프로젝트 `demo-think-grow`)에서만 실행했습니다. 운영 사이트와 실데이터에는 접속하지 않았습니다.
- 모든 자료는 합성입니다. 학교 2곳(자료가 있는 「가상초등학교」, 빈 「빈가상초등학교」), 학교 관리자 2명, 교사 4명(1명 비활성), 학급 4개, 학생 76명, 좌석 배치 2개, 외부 사이트 요청 4건을 넣었습니다.
- 교사 가입 신청은 원래 별도 등록 서버(thinkgrow-admin)에 있습니다. 로컬에는 그 서버가 없어서, 합성 신청 6건(대기 3, 승인 1, 가입 완료 1, 반려 1)을 돌려주는 **로컬 가짜 등록 서버**를 띄웠습니다. 일부러 오류를 내서 오류 화면도 찍었습니다.
- 점검 모드는 같은 에뮬레이터에 붙인 두 번째 API 서버(`THINKGROW_SERVICE_STATE=maintenance`)로 찍었습니다.
- 확인 대화상자가 뜨는 동작(승인 취소, 교사 비활성화, 다시 활성화, 사이트 사용 중지)은 대화상자까지만 찍고 취소했습니다. 확인 대화상자가 없는 교사 가입 승인·반려만 합성 자료에서 끝까지 눌렀습니다.
- 시드 스크립트와 캡처 스크립트는 커밋하지 않는 `tmp/sa-audit/`에 두었습니다.

## 1. 화면 목록 (기능별)

링크는 노트북(laptop) 캡처입니다. 같은 파일 이름이 `phone/`, `tablet/`, `desktop/` 폴더에도 있습니다.

| 기능 | 화면 | 캡처 |
|---|---|---|
| 로그인 | 빈 로그인 화면 | [01](school-admin-screens-2026-12-07/laptop/01-login.webp) |
| | 빈칸으로 로그인 누름 | [02](school-admin-screens-2026-12-07/laptop/02-login-empty-submit.webp) |
| | 비밀번호 틀림 | [03](school-admin-screens-2026-12-07/laptop/03-login-wrong-password.webp) |
| 첫 화면(학교 학습 현황) | 첫 화면(스크롤 전) | [04](school-admin-screens-2026-12-07/laptop/04-dashboard-first-screen.webp) |
| | 전체 페이지 | [05](school-admin-screens-2026-12-07/laptop/05-dashboard-full.webp) |
| | 요약 지표·학급별 현황·주별 게시 과제 | [06](school-admin-screens-2026-12-07/laptop/06-overview-panel.webp) |
| 학급 명단·좌석(읽기 전용) | 좌석 배치가 있는 학급 | [07](school-admin-screens-2026-12-07/laptop/07-class-detail-with-seating.webp) |
| | 좌석 배치가 없는 학급(빈 상태) | [08](school-admin-screens-2026-12-07/laptop/08-class-detail-no-seating.webp) |
| 교사 가입 신청 | 승인 대기 목록 | [09](school-admin-screens-2026-12-07/laptop/09-teacher-requests-pending.webp) |
| | 승인됨(가입 전) | [10](school-admin-screens-2026-12-07/laptop/10-teacher-requests-approved.webp) |
| | 가입 완료 | [11](school-admin-screens-2026-12-07/laptop/11-teacher-requests-completed.webp) |
| | 반려됨(반려 사유 표시) | [12](school-admin-screens-2026-12-07/laptop/12-teacher-requests-rejected.webp) |
| | 승인 취소(빈 상태) | [13](school-admin-screens-2026-12-07/laptop/13-teacher-requests-revoked-empty.webp) |
| | 승인 취소 확인 대화상자 | [14](school-admin-screens-2026-12-07/laptop/14-dialog-revoke-approval.webp) |
| | 승인 직후 | [20](school-admin-screens-2026-12-07/laptop/20-teacher-request-approved-message.webp) |
| | 반려 직후 | [21](school-admin-screens-2026-12-07/laptop/21-teacher-request-rejected-message.webp) |
| | 등록 서버 오류 | [22](school-admin-screens-2026-12-07/laptop/22-teacher-requests-error.webp) |
| 교사 목록 | 활성·비활성 교사 목록 | [15](school-admin-screens-2026-12-07/laptop/15-teacher-list.webp) |
| | 비활성화 확인 대화상자 | [16](school-admin-screens-2026-12-07/laptop/16-dialog-deactivate-teacher.webp) |
| | 다시 활성화 확인 대화상자 | [17](school-admin-screens-2026-12-07/laptop/17-dialog-reactivate-teacher.webp) |
| 학급 외부 수업 링크 사이트 승인 | 승인 대기·승인된 사이트 | [18](school-admin-screens-2026-12-07/laptop/18-external-hosts.webp) |
| | 사용 중지 확인 대화상자 | [19](school-admin-screens-2026-12-07/laptop/19-dialog-host-revoke.webp) |
| 화면 모드 | 어두운 화면(첫 화면 / 전체) | [23](school-admin-screens-2026-12-07/laptop/23-dark-first-screen.webp) · [24](school-admin-screens-2026-12-07/laptop/24-dark-full.webp) |
| 세션 | 로그인 만료 후 동작 | [25](school-admin-screens-2026-12-07/laptop/25-session-expired.webp) |
| | 로그아웃 직후 | [26](school-admin-screens-2026-12-07/laptop/26-logged-out.webp) |
| 빈 학교 | 학급·교사·신청·사이트가 모두 없는 학교 | [27](school-admin-screens-2026-12-07/laptop/27-empty-school-full.webp) |
| 점검 모드 | 점검 중 첫 화면 | [28](school-admin-screens-2026-12-07/laptop/28-maintenance-first-screen.webp) |
| | 점검 중 사이트 승인을 누름(거절됨) | [29](school-admin-screens-2026-12-07/laptop/29-maintenance-write-refused.webp) |
| 학교 등록 신청 | 빈 신청서 | [30](school-admin-screens-2026-12-07/laptop/30-apply-form.webp) |
| | 빈칸으로 신청 누름 | [31](school-admin-screens-2026-12-07/laptop/31-apply-empty-submit.webp) |
| | 입력 완료 | [32](school-admin-screens-2026-12-07/laptop/32-apply-filled.webp) |
| | 신청 성공 | [33](school-admin-screens-2026-12-07/laptop/33-apply-success.webp) |
| | 신청 실패(서버 오류) | [34](school-admin-screens-2026-12-07/laptop/34-apply-error.webp) |

### 요청 목록에 있었지만 화면에 없는 기능

다음은 학교 관리자 화면에 **아예 없습니다.** 그래서 캡처하지 못했습니다.

- **초대 코드 만들기·철회**: 교사 가입 신청 설명에는 "학교 초대 코드로 가입을 신청한 교사"라고 쓰여 있습니다. 그런데 학교 관리자가 그 코드를 보거나 새로 만들거나 철회할 곳이 없습니다. 지금은 운영자 쪽(thinkgrow-admin)에서 관리하는 것으로 보입니다.
- **학교 정보·설정**: 학교 이름은 상단바에 글자로만 나옵니다. 학교 정보를 보거나 바꾸는 화면은 없습니다.
- **자료 보존 정책**: 학교 관리자 화면에는 없습니다.

이 기능들을 새로 만들지는 디자인 범위를 넘는 결정이라 질문으로 남깁니다(맨 아래 참고).

## 2. 개선 후보 (심각도 순)

### 심각: 휴대폰에서 쓰기 어렵거나 잘못 누를 수 있음

**S1. 휴대폰 상단바가 깨짐** ([phone/04](school-admin-screens-2026-12-07/phone/04-dashboard-first-screen.webp), [phone/30](school-admin-screens-2026-12-07/phone/30-apply-form.webp))
- 「로그아웃」 버튼이 한 글자씩 세로로 쌓입니다(로/그/아/웃).
- 학교 이름이 첫 글자 「ㄱ」만 남고 잘립니다(`.school-label` 말줄임).
- 「생각쑥쑥」 로고가 두 줄(「생각 / 쑥쑥」, 신청 화면은 「생각쑥 / 쑥」)로 갈라집니다.
- 원인: 버튼 4개(어두운 화면, 앱 목록, 학교 이름, 로그아웃)를 한 줄에 억지로 넣고, 버튼에 `white-space: nowrap`이 없습니다.

**S2. 휴대폰 첫 화면에 가로 스크롤이 생기고 오른쪽이 잘림** ([phone/04](school-admin-screens-2026-12-07/phone/04-dashboard-first-screen.webp), [phone/05](school-admin-screens-2026-12-07/phone/05-dashboard-full.webp))
- 페이지가 화면보다 81px 넓습니다(학급 명단을 열면 90px). 요약 카드 오른쪽 열과 각 패널 끝이 화면 밖으로 나갑니다.
- 원인: 학급별 현황 표(5칸, 줄바꿈 금지)의 최소 폭이 405px입니다. 바깥 레이아웃(`.shell`, `.overview-panel`이 grid)이 `min-width: 0` 없이 그 폭을 따라 넓어집니다. 그래서 표를 감싼 `.table-wrap`의 가로 스크롤이 작동하지 않습니다.
- 태블릿·노트북·큰 화면에서는 가로 넘침이 없습니다.

**S3. 승인·반려·비활성화 뒤 결과 안내가 바로 사라짐** ([laptop/20](school-admin-screens-2026-12-07/laptop/20-teacher-request-approved-message.webp), [21](school-admin-screens-2026-12-07/laptop/21-teacher-request-rejected-message.webp))
- 「가입 신청을 승인했습니다.」라는 안내를 띄운 직후 목록을 다시 불러옵니다. 이때 안내 칸이 「불러오는 중」을 거쳐 빈칸이 됩니다. 관리자는 해당 줄이 사라진 것만 보고, 처리가 잘 됐는지 확인할 문구를 보지 못합니다.
- 교사 비활성화와 다시 활성화도 같은 구조(`loadTeachers`가 안내를 지움)입니다.

**S4. 교사 가입 승인·반려는 확인 없이 바로 처리되고, 버튼이 붙어 있음** ([laptop/09](school-admin-screens-2026-12-07/laptop/09-teacher-requests-pending.webp), [phone/09](school-admin-screens-2026-12-07/phone/09-teacher-requests-pending.webp))
- 「승인」(초록), 반려 사유 입력칸, 「반려」가 한 줄에 붙어 있습니다. 한 번 누르면 확인 대화상자 없이 바로 처리됩니다. 승인 취소와 비활성화에는 확인 대화상자가 있어서 서로 일관되지 않습니다.
- 휴대폰에서는 「반려」가 다음 줄로 떨어집니다. 사유 입력칸이 승인 버튼 바로 옆에 있어서 잘못 누르기 쉽습니다.

**S5. 점검 모드라는 안내가 없음** ([laptop/28](school-admin-screens-2026-12-07/laptop/28-maintenance-first-screen.webp), [29](school-admin-screens-2026-12-07/laptop/29-maintenance-write-refused.webp))
- 점검 중에도 화면은 평소와 똑같습니다. 버튼도 모두 눌리는 모양입니다. 사이트 「승인」을 누른 뒤에야 작은 빨간 글씨로 「서비스 점검 중입니다. 학교 설정과 로그인은 이용할 수 있습니다.」가 나옵니다.
- 그런데 이 문구와 달리 학교 관리자의 사이트 승인과 교사 비활성화는 점검 중에 막힙니다(교사 가입 승인·반려만 허용). 문구가 실제 동작과 맞지 않습니다.
- 등록 신청 화면도 점검 안내가 없습니다.

**S6. 가장 급한 일(가입 신청 대기)이 첫 화면에 안 보임** ([laptop/04](school-admin-screens-2026-12-07/laptop/04-dashboard-first-screen.webp))
- 첫 화면은 통계 카드와 학급 표가 차지합니다. 「교사 가입 신청」은 노트북에서 약 1,800px 아래(세 번째 화면)에 있습니다. 대기 건수 배지나 요약도 없습니다.
- 학교 관리자에게 실제로 할 일이 있는 곳은 가입 신청과 사이트 승인입니다. 그런데 화면 순서는 읽기 전용 통계가 먼저입니다.

### 보통: 읽기 어렵거나 일관되지 않음

**M1. 요약 카드 설명에 개발용 용어가 그대로 보임** ([laptop/04](school-admin-screens-2026-12-07/laptop/04-dashboard-first-screen.webp), [tablet/04](school-admin-screens-2026-12-07/tablet/04-dashboard-first-screen.webp))
- 「active=true이고」, 「schoolMemberships.state=active이고 teachers.active=true인」, 「gameActivityLogs에 기록된」, 「published·active·closed인」처럼 데이터베이스 필드 이름이 나옵니다(서버 `METRIC_DEFINITIONS` 문구). 비개발자인 학교 관리자는 읽기 어렵습니다.
- 태블릿에서는 「schoolMemberships.state=ac / tive」처럼 단어 중간이 끊깁니다. 설명이 길어서 카드 높이도 들쭉날쭉합니다.
- 고치려면 서버 문구(`cloud/school_admin.py`)를 바꾸거나, 화면에서 설명을 숨기거나 「자세히」로 접어야 합니다.

**M2. 학급 이름이 중복됨**: 「3학년 1반 (3 1)」, 「1학년 늘봄반 (1)」처럼 이름 뒤에 학년·반 숫자를 괄호로 또 붙입니다(`className()`).

**M3. 버튼 색의 뜻이 섞여 있음** ([laptop/18](school-admin-screens-2026-12-07/laptop/18-external-hosts.webp))
- 되돌리기 어려운 「사용 중지」가 「승인」과 같은 초록 기본 버튼입니다.
- 같은 성격인 교사 「비활성화」는 흰 테두리 버튼입니다. 위험한 동작과 긍정 동작의 구분이 없습니다.

**M4. 누를 영역이 작은 버튼** (측정: metrics.json의 `targetsUnder44`)
- 목록 안의 버튼(승인·반려·사용 중지·비활성화)은 높이 36px입니다(`.host-actions button { min-height: 36px }`).
- 상단 「어두운 화면」은 38px입니다.
- 로그인 화면의 「학교 이용 신청」 글자 링크는 높이 15px입니다(휴대폰에서는 줄바꿈 때문에 35px).
- 다른 기본 버튼은 44px인데 목록 버튼만 작습니다.

**M5. 글자가 전반적으로 작음**
- 첫 화면 글자 요소 약 130개 가운데 약 80개가 13px 이하입니다(11px 5개, 12px 20개, 12.5px 13개, 13px 42개). 본문 설명, 표, 날짜, 상태 문구가 모두 12~13px입니다.
- 작은 제목(「학교 현황」, 「학교 관리자」)은 11px이고 자간이 `.16em`이라 「학 교 현 황」처럼 띄어 보입니다. 같은 문제를 교사 화면은 최근에 고쳤습니다.

**M6. 확인 대화상자의 빨간 확인 버튼 글자 대비 부족**
- 「비활성화」, 「승인 취소」 등 빨간 버튼의 글자는 짙은 초록·검정입니다. 대비는 3.0:1로 기준 4.5:1에 못 미칩니다.
- 이 부분은 공용 파일(`학생용_프로그램/app-dialog.css`)이라 고치려면 먼저 승인이 필요합니다.

**M7. 교사·신청 줄 정보 배치** ([phone/16](school-admin-screens-2026-12-07/phone/16-dialog-deactivate-teacher.webp))
- 「이름 · 이메일」을 한 줄로 붙였고, 이메일이 이름과 같은 굵은 글씨라 더 눈에 띕니다.
- 긴 이메일은 휴대폰에서 이름과 다른 줄로 갈라지고, 화면 오른쪽에서 잘립니다(S2와 같은 원인).
- 상태(「활성」/「비활성」)는 작은 회색 글자뿐이고 색 표시나 배지가 없습니다.

**M8. 「불러왔습니다」 류 안내가 늘 떠 있음**
- 「집계를 갱신했습니다.」, 「사이트 승인 목록을 갱신했습니다.」가 화면을 열 때마다 초록 글씨로 남습니다.
- 반대로 정말 필요한 처리 결과 안내는 사라집니다(S3).

**M9. 학급 명단·좌석 패널** ([phone/07](school-admin-screens-2026-12-07/phone/07-class-detail-with-seating.webp))
- 좌석 배치에 교탁 위치 표시가 화면에 없습니다(읽어 주기용 설명에만 「교탁 쪽이 위」).
- 휴대폰에서는 학생 22명 명단이 좌석표 위에 길게 나와서, 좌석을 보려면 한참 내려야 합니다.
- 패널은 학급 표 바로 아래가 아니라 통계 패널 전체가 끝난 뒤에 열려서, 화면이 크게 이동합니다.

**M10. 태블릿 요약 카드 배치가 3+2라 빈칸이 생김** ([tablet/04](school-admin-screens-2026-12-07/tablet/04-dashboard-first-screen.webp))

**M11. 학교 등록 신청 화면** ([phone/30](school-admin-screens-2026-12-07/phone/30-apply-form.webp), [laptop/31](school-admin-screens-2026-12-07/laptop/31-apply-empty-submit.webp), [33](school-admin-screens-2026-12-07/laptop/33-apply-success.webp))
- 필수 칸 표시가 없습니다(선택 칸에만 「(선택)」).
- 빈칸으로 제출하면 브라우저 기본 말풍선이 첫 칸에만 잠깐 뜹니다(캡처에는 남지 않음). 화면 안에 오류 문구는 없습니다.
- 성공하면 양식을 비우고 아래에 초록 문장 한 줄만 나옵니다. 「신청 완료」 화면으로 바뀌지 않아 또 신청하기 쉽습니다.

### 낮음: 다듬기

- **L1. 빈 상태가 밋밋함** ([laptop/27](school-admin-screens-2026-12-07/laptop/27-empty-school-full.webp)): 빈 학교에서도 비어 있는 표 머리글과 높이 190px짜리 빈 막대 그래프가 그대로 나옵니다. 「활성 학급이 없습니다」처럼 회색 한 줄뿐이고, 다음에 할 일(교사 초대 방법 등) 안내가 없습니다.
- **L2. 큰 화면(1920)**: 내용 폭이 1120px로 고정이라 좌우에 약 400px씩 빈 공간이 생깁니다. 표·목록이 넓어져도 되는 화면입니다.
- **L3. 시각을 초까지 표시**(「오후 2:35:15」): 신청 시각, 사이트 요청 시각, 집계 기준 시각 모두 초 단위입니다.
- **L4. 상단 「앱 목록」 링크**: 학교 관리자에게 필요한 링크인지 확인이 필요합니다(상단바가 붐비는 원인 가운데 하나).
- **L5. 어두운 화면**: 대체로 괜찮습니다. 측정한 화면에서 대비 기준 미달은 없었습니다. 「밝은 화면」 버튼만 초록 테두리로 강조돼 다른 버튼과 다릅니다.
- **L6. 로그인 만료**: 만료되면 로그인 화면으로 돌아가 「로그인이 만료되었거나 권한이 없습니다」를 보여 줍니다([laptop/25](school-admin-screens-2026-12-07/laptop/25-session-expired.webp)). 동작은 맞지만 안내가 작은 13px 글씨입니다.

## 3. 기기 크기별 차이

| 항목 | 휴대폰 390 | 태블릿 768 | 노트북 1280 | 큰 화면 1920 |
|---|---|---|---|---|
| 가로 넘침 | **있음(81~90px)** | 없음 | 없음 | 없음 |
| 상단바 | **깨짐**(로그아웃 세로, 학교 이름 잘림, 로고 두 줄) | 한 줄, 정상 | 정상 | 정상 |
| 요약 카드 | 2열, 오른쪽 열 잘림 | 3+2(빈칸) | 5개 한 줄 | 5개 한 줄 |
| 학급 표 | 화면 밖으로 넘침 | 정상 | 정상 | 정상(빈 공간 많음) |
| 가입 신청 줄 | 승인·입력칸 / 반려가 두 줄 | 한 줄 | 한 줄 | 한 줄 |
| 페이지 길이(첫 화면) | 5,170px | 4,059px | 3,579px | 3,579px |
| 제목 크기 | 28px | 30.7px | 40px | 40px |
| 요약 숫자 크기 | 26px | 26px | 34px | 34px |
| 글자 링크 「학교 이용 신청」 | 높이 35px | 15px | 15px | 15px |

기기와 상관없이 같은 문제: 목록 버튼 36px, 본문 12~13px, 개발용 용어, 결과 안내 사라짐, 점검 안내 없음.

## 4. 고칠 때 범위 메모

- 학교 관리자 전용 파일만 고치면 되는 것: S1~S4, S6, M2~M5, M7~M11, L1~L4 (`school-admin.css/js/html`, `school-apply.*`).
- 서버 문구를 바꿔야 하는 것: M1(지표 설명), S5 일부(점검 문구 `cloud/api_server.py`, 공용 API 문구).
- 공용 파일이라 먼저 물어야 하는 것: M6(`app-dialog.css`), 색 토큰(`tokens.css`).
- 새 기능이라 별도 결정이 필요한 것: 초대 코드 관리, 학교 정보·설정, 자료 보존 정책 화면.

## 5. 사용자에게 물을 것

1. 어떤 부분부터 고칠까요? (추천: S1·S2 휴대폰 깨짐 → S3·S4 승인 흐름 → S6 첫 화면 순서 → M1 용어)
2. 첫 화면을 「할 일 먼저」(가입 신청·사이트 승인 대기)로 바꿔도 될까요, 아니면 지금처럼 통계를 먼저 둘까요?
3. 지표 카드의 개발용 설명은 쉬운 말로 바꿀까요, 아니면 숨길까요? (서버 문구 변경 포함)
4. 초대 코드·학교 정보·자료 보존 정책 화면을 새로 만들어야 하나요? (지금은 없음)
