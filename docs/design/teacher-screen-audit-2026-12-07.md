# 교사 화면 디자인 점검 (2026-12-07)

교사 화면의 기능별 캡처와 분석입니다. **이 문서는 점검 결과만 담고, 화면은 아직 아무것도 바꾸지 않았습니다.** 무엇을 어떻게 바꿀지는 사용자가 정한 뒤에 시작합니다.

> **의도된 디자인 (바꾸지 않음, 사용자 확인 2026-12-07)**
> 교사 배움터, 게임 관제실, 마켓플레이스는 **일부러 서로 다른 디자인**을 씁니다.
> - 교사 배움터: 어두운 유리 카드 + 3D 들판 배경
> - 게임 관제실: 검은 3D 복도(동작 줄이기·저사양 기기에서는 크림색 목록)
> - 마켓플레이스: 크림색·주황 종이 카드
>
> 세 공간의 색·배경·카드 모양·글꼴 분위기를 하나로 맞추는 것은 개선 대상이 아닙니다. 이 점검과 이후의 교사 화면 설명·수정 문서는 모두 이 원칙을 전제로 합니다. 개선 후보로 남는 것은 공간 사이를 **오가는 길**(머리글에서 교사 배움터로 돌아가는 버튼의 이름·위치)뿐입니다(5-7 참고).

## 1. 점검 방법

| 항목 | 내용 |
|---|---|
| 기준 코드 | `main` 커밋 `e6056775` (2026-12-07 배포본 `28fc2f5e` 이후) |
| 실행 환경 | 로컬 `python -B scripts/firebase_local.py start` (API 5200 + Firebase 데모 에뮬레이터 `demo-think-grow`). 운영 사이트·실데이터에는 접속하지 않음 |
| 데이터 | 직접 만든 합성 데이터만 사용: 합성 교사 3명(정상·학급 없음·처음 설정 전), 학급 1개(4학년 1반), 학생 8명, 과제 5개(서술형·선택형·진위형·단답형·연결형), 제출 18건, 채점 3건(공개 2건), 모둠 탐구 3개(대기·진행 중·종료), 투표 2개, 수업 설계 2개 |
| 기기 크기 | 휴대폰 390×844, 태블릿 768×1024, 노트북 1280×800, 큰 화면 1920×1080 (Chromium, 한국어, 서울 시간) |
| 캡처 방식 | 로그인 뒤 잎→들판 연출이 끝나길 11초 기다린 뒤, 3D 배경이 고정이라 화면 높이 단위로 스크롤하며 찍어 세로로 이어 붙임. 아주 긴 화면은 앞부분만(노트북 7장, 휴대폰 6장, 태블릿·큰 화면 5장까지) |
| 캡처 시각 | 2026-12-07 서울 오전 8시 45분~10시 무렵. 들판 장면은 기기 시계로 낮·밤이 바뀌므로 **모든 캡처는 낮 장면** 기준 |
| 자동 측정 | 화면마다 ① 가로 스크롤 ② 12px·14px 미만 글자 수 ③ 24px·44px 미만 누름 영역 수 ④ 글자 대비를 셌습니다. 대비는 글자를 숨긴 화면을 한 번 더 찍어 **실제 글자 뒤 픽셀**과 글자색을 비교했습니다(배경 중 글자색과 가장 가까운 15% 기준, 기준값 4.5:1, 큰 글자 3:1) |
| 스크린샷 | `docs/design/teacher-screens-2026-12-07/<기기>/<화면>.webp` (휴대폰·노트북 원래 크기, 태블릿 75%, 큰 화면 67%로 줄임) |

측정의 한계:
- 대비 측정은 반투명 카드 뒤 배경(나무·하늘)이 움직이므로 값이 조금씩 달라집니다. 숫자보다 "어느 글자가 낮게 나오는가"를 보세요.
- 접힌 상자 안 요소가 대비 1.0으로 잡히는 오탐이 있어(예: 학생 명단의 '이 학급 보관') 표에는 넣었지만 아래 분석에서는 뺐습니다.
- 학생 접속 코드는 캡처하지 않았습니다. 화면에 보이는 학생 ID, 투표 참여 코드, QR은 일회용 에뮬레이터의 합성 값입니다.
- 로컬 에뮬레이터에는 기본 제공 게임 콘텐츠가 없어 학급에 게임을 설치할 수 없었습니다. 그래서 게임 관제실의 "열린 방"과 "이 학급에서 바로 실행"은 빈 상태로만 확인했습니다.

## 2. 한눈에 보기

잘 된 점:
- 네 기기 크기 모두에서 **화면 전체가 가로로 넘치는 곳은 없었습니다**.
- 학생 QR 대화상자는 크고 명확하며, 인쇄·주소 복사·명단 이동 버튼이 한 줄에 있습니다.
- 학급이 없는 교사가 잠긴 메뉴를 누르면 "먼저 할 일이 있어요" 안내가 다음 순서(교육과정 자료)로 바로 데려갑니다.
- 마켓 자료 상세, 새 탐구 활동 만들기 같은 대화상자는 정돈돼 있습니다.

가장 먼저 볼 문제(자세한 내용은 5장):
1. **낮 장면에서 글자가 안 읽히는 곳**: '오늘' 화면 왼쪽 소개 글과 왼쪽 목록, "진행 중인 탐구 활동" 초록 띠(흰 글자 대비 약 2.3:1), 마감 시각 칩(약 2.1~2.5:1). 휴대폰에서는 1.5~1.7:1까지 떨어집니다. 밤 장면에서는 잘 읽혀 시간대에 따라 품질이 달라집니다.
2. **큰 화면에서 본문이 1180px로 묶여 있음**: 1920 화면의 약 40%가 사진만 보이고, 글자·표 크기와 페이지 길이가 노트북과 똑같습니다. 교사가 가장 많이 쓰는 환경인데 이득이 없습니다.
3. **교사 배움터로 돌아가는 길이 공간마다 다름**: 게임 관제실 첫 화면은 오른쪽 위 '교사 화면' 버튼, 관제실 안쪽 화면은 왼쪽 위 '쑥 생각쑥쑥' 로고, 마켓은 '더 보기' 메뉴 안 '교사 화면으로'. (세 공간의 디자인이 서로 다른 것 자체는 의도된 것이라 문제에서 뺐습니다.)
4. **빈 상태·오류 상태 안내 부족**: 학급 없는 교사의 '오늘' 화면이 "학급 권한이 없습니다"로 읽히고, 서버 오류·인터넷 끊김 때 본문이 빈 채로 "확인이 필요합니다" 팝업만 뜹니다(인터넷 끊김은 영어 "Failed to fetch").
5. **노트북(1280)에서 위쪽 메뉴의 '설정'이 메뉴 띠 밖으로 밀려 '학생 QR' 버튼에 닿습니다.**

## 3. 화면 목록

### 3-1. 메뉴별 기본 화면

| # | 기능 | 메뉴 위치 | 화면에 있는 것 | 스크린샷 |
|---|---|---|---|---|
| 10 | 첫 화면 | 오늘 | 오늘 처리할 일·수업 열기·요약·학생 현황·기능 영역 | [휴대폰](teacher-screens-2026-12-07/phone/10-today.webp) · [태블릿](teacher-screens-2026-12-07/tablet/10-today.webp) · [노트북](teacher-screens-2026-12-07/laptop/10-today.webp) · [큰](teacher-screens-2026-12-07/large/10-today.webp) |
| 11 | 수업 | 수업 › 시간표·달력 | 주간 달력, 시간표 등록 | [휴대폰](teacher-screens-2026-12-07/phone/11-calendar.webp) · [태블릿](teacher-screens-2026-12-07/tablet/11-calendar.webp) · [노트북](teacher-screens-2026-12-07/laptop/11-calendar.webp) · [큰](teacher-screens-2026-12-07/large/11-calendar.webp) |
| 12 | 수업 | 수업 › 생각 모으기 | 진단 질문 시작 | [휴대폰](teacher-screens-2026-12-07/phone/12-diagnostics.webp) · [태블릿](teacher-screens-2026-12-07/tablet/12-diagnostics.webp) · [노트북](teacher-screens-2026-12-07/laptop/12-diagnostics.webp) · [큰](teacher-screens-2026-12-07/large/12-diagnostics.webp) |
| 13 | 수업 | 수업 › 수업 집중 모드 | 집중 세션 설정 | [휴대폰](teacher-screens-2026-12-07/phone/13-class-focus.webp) · [태블릿](teacher-screens-2026-12-07/tablet/13-class-focus.webp) · [노트북](teacher-screens-2026-12-07/laptop/13-class-focus.webp) · [큰](teacher-screens-2026-12-07/large/13-class-focus.webp) |
| 14 | 수업 | 수업 › 영상 질문 활동 | 영상 활동 만들기 | [휴대폰](teacher-screens-2026-12-07/phone/14-videos.webp) · [태블릿](teacher-screens-2026-12-07/tablet/14-videos.webp) · [노트북](teacher-screens-2026-12-07/laptop/14-videos.webp) · [큰](teacher-screens-2026-12-07/large/14-videos.webp) |
| 20 | 과제 만들기·채점 | 과제·평가 › 과제 | 과제 목록, 새 과제 배포, 생각 한 스푼, 맞춤 보충 과제 | [휴대폰](teacher-screens-2026-12-07/phone/20-assignments.webp) · [태블릿](teacher-screens-2026-12-07/tablet/20-assignments.webp) · [노트북](teacher-screens-2026-12-07/laptop/20-assignments.webp) · [큰](teacher-screens-2026-12-07/large/20-assignments.webp) |
| 21 | 과제·평가 | 과제·평가 › 알림장 | 알림장 작성·목록 | [휴대폰](teacher-screens-2026-12-07/phone/21-notices.webp) · [태블릿](teacher-screens-2026-12-07/tablet/21-notices.webp) · [노트북](teacher-screens-2026-12-07/laptop/21-notices.webp) · [큰](teacher-screens-2026-12-07/large/21-notices.webp) |
| 22 | 과제·평가 | 과제·평가 › 적응형 진단·학습 경로 | 진단 경로(빈 상태) | [휴대폰](teacher-screens-2026-12-07/phone/22-adaptive.webp) · [태블릿](teacher-screens-2026-12-07/tablet/22-adaptive.webp) · [노트북](teacher-screens-2026-12-07/laptop/22-adaptive.webp) · [큰](teacher-screens-2026-12-07/large/22-adaptive.webp) |
| 23 | 과제·평가 | 과제·평가 › AI 약속·학생 AI 튜터 | AI 약속, 동의 현황, 튜터 활동 | [휴대폰](teacher-screens-2026-12-07/phone/23-ai-tutoring.webp) · [태블릿](teacher-screens-2026-12-07/tablet/23-ai-tutoring.webp) · [노트북](teacher-screens-2026-12-07/laptop/23-ai-tutoring.webp) · [큰](teacher-screens-2026-12-07/large/23-ai-tutoring.webp) |
| 30 | 수업 자료 | 수업 자료 › 교육과정 자료 | 교육과정 파일 가져오기·성취기준 검색 | [휴대폰](teacher-screens-2026-12-07/phone/30-curriculum.webp) · [태블릿](teacher-screens-2026-12-07/tablet/30-curriculum.webp) · [노트북](teacher-screens-2026-12-07/laptop/30-curriculum.webp) · [큰](teacher-screens-2026-12-07/large/30-curriculum.webp) |
| 31 | 문제 은행 | 수업 자료 › 문제은행·출제 | 문제 목록·검색·공유 | [휴대폰](teacher-screens-2026-12-07/phone/31-problems.webp) · [태블릿](teacher-screens-2026-12-07/tablet/31-problems.webp) · [노트북](teacher-screens-2026-12-07/laptop/31-problems.webp) · [큰](teacher-screens-2026-12-07/large/31-problems.webp) |
| 32 | 모둠 탐구 | 수업 자료 › 함께 탐구실 | 탐구 활동 카드(대기·진행 중·종료) | [휴대폰](teacher-screens-2026-12-07/phone/32-inquiry.webp) · [태블릿](teacher-screens-2026-12-07/tablet/32-inquiry.webp) · [노트북](teacher-screens-2026-12-07/laptop/32-inquiry.webp) · [큰](teacher-screens-2026-12-07/large/32-inquiry.webp) |
| 33 | 코스 설계 | 수업 자료 › 수업 설계 | 새 수업 만들기, 내 수업 | [휴대폰](teacher-screens-2026-12-07/phone/33-courses.webp) · [태블릿](teacher-screens-2026-12-07/tablet/33-courses.webp) · [노트북](teacher-screens-2026-12-07/laptop/33-courses.webp) · [큰](teacher-screens-2026-12-07/large/33-courses.webp) |
| 34 | 수업 자료 | 수업 자료 › 외부 링크·앱 | 외부 링크, 학교 앱 | [휴대폰](teacher-screens-2026-12-07/phone/34-external-links.webp) · [태블릿](teacher-screens-2026-12-07/tablet/34-external-links.webp) · [노트북](teacher-screens-2026-12-07/laptop/34-external-links.webp) · [큰](teacher-screens-2026-12-07/large/34-external-links.webp) |
| 40 | 학급·학생 관리 | 우리 반 › 학생 명단·로그인 | 학년 정보, 학생 등록·목록, 학생 QR | [휴대폰](teacher-screens-2026-12-07/phone/40-classes.webp) · [태블릿](teacher-screens-2026-12-07/tablet/40-classes.webp) · [노트북](teacher-screens-2026-12-07/laptop/40-classes.webp) · [큰](teacher-screens-2026-12-07/large/40-classes.webp) |
| 41 | 학급·학생 관리 | 우리 반 › 자리 배치 | 좌석 격자, 모둠, 저장 | [휴대폰](teacher-screens-2026-12-07/phone/41-seating.webp) · [태블릿](teacher-screens-2026-12-07/tablet/41-seating.webp) · [노트북](teacher-screens-2026-12-07/laptop/41-seating.webp) · [큰](teacher-screens-2026-12-07/large/41-seating.webp) |
| 42 | 보호자 연결 | 우리 반 › 보호자 연결·주간 공유 | 초대, 연결 요청, 주간 요약, 메시지 | [휴대폰](teacher-screens-2026-12-07/phone/42-guardian.webp) · [태블릿](teacher-screens-2026-12-07/tablet/42-guardian.webp) · [노트북](teacher-screens-2026-12-07/laptop/42-guardian.webp) · [큰](teacher-screens-2026-12-07/large/42-guardian.webp) |
| 43 | 학급·학생 관리 | 우리 반 › 출결 참고 | 출결 참고 기록 | [휴대폰](teacher-screens-2026-12-07/phone/43-attendance.webp) · [태블릿](teacher-screens-2026-12-07/tablet/43-attendance.webp) · [노트북](teacher-screens-2026-12-07/laptop/43-attendance.webp) · [큰](teacher-screens-2026-12-07/large/43-attendance.webp) |
| 44 | 학급·학생 관리 | 우리 반 › 마음 체크인·지원 | 체크인·지원 기록 | [휴대폰](teacher-screens-2026-12-07/phone/44-wellbeing.webp) · [태블릿](teacher-screens-2026-12-07/tablet/44-wellbeing.webp) · [노트북](teacher-screens-2026-12-07/laptop/44-wellbeing.webp) · [큰](teacher-screens-2026-12-07/large/44-wellbeing.webp) |
| 45 | 학급·학생 관리 | 우리 반 › 우리 반 상점 | 상점 설정·보상·포인트 | [휴대폰](teacher-screens-2026-12-07/phone/45-points.webp) · [태블릿](teacher-screens-2026-12-07/tablet/45-points.webp) · [노트북](teacher-screens-2026-12-07/laptop/45-points.webp) · [큰](teacher-screens-2026-12-07/large/45-points.webp) |
| 46 | 학급·학생 관리 | 우리 반 › 학급 작품 전시실 | 전시회(빈 상태) | [휴대폰](teacher-screens-2026-12-07/phone/46-showcase.webp) · [태블릿](teacher-screens-2026-12-07/tablet/46-showcase.webp) · [노트북](teacher-screens-2026-12-07/laptop/46-showcase.webp) · [큰](teacher-screens-2026-12-07/large/46-showcase.webp) |
| 50 | 기록·분석 | 기록·분석 › 학습 분석 | 문항별 응답·채점 결과 | [휴대폰](teacher-screens-2026-12-07/phone/50-statistics.webp) · [태블릿](teacher-screens-2026-12-07/tablet/50-statistics.webp) · [노트북](teacher-screens-2026-12-07/laptop/50-statistics.webp) · [큰](teacher-screens-2026-12-07/large/50-statistics.webp) |
| 51 | 기록·분석 | 기록·분석 › 성장 기록·생기부 | 근거 검색, AI 제안, 생기부 문안 | [휴대폰](teacher-screens-2026-12-07/phone/51-stage4.webp) · [태블릿](teacher-screens-2026-12-07/tablet/51-stage4.webp) · [노트북](teacher-screens-2026-12-07/laptop/51-stage4.webp) · [큰](teacher-screens-2026-12-07/large/51-stage4.webp) |
| 60 | 백업·자료 보존·설정 | 설정 › 계정·데이터·백업 | 계정·보안, 내보내기, AI·개인정보, 백업 | [휴대폰](teacher-screens-2026-12-07/phone/60-records-backup.webp) · [태블릿](teacher-screens-2026-12-07/tablet/60-records-backup.webp) · [노트북](teacher-screens-2026-12-07/laptop/60-records-backup.webp) · [큰](teacher-screens-2026-12-07/large/60-records-backup.webp) |
| 61 | 설정 | 설정 › 화면 맞춤·접근성 | 글자 크기·줄 간격·고대비 | [휴대폰](teacher-screens-2026-12-07/phone/61-view-settings.webp) · [태블릿](teacher-screens-2026-12-07/tablet/61-view-settings.webp) · [노트북](teacher-screens-2026-12-07/laptop/61-view-settings.webp) · [큰](teacher-screens-2026-12-07/large/61-view-settings.webp) |
| 70 | 게임 관제실 | 수업 › 게임 관제실 (/cloud-games.html) | 3D 복도 첫 화면 | [휴대폰](teacher-screens-2026-12-07/phone/70-cloud-games.webp) · [태블릿](teacher-screens-2026-12-07/tablet/70-cloud-games.webp) · [노트북](teacher-screens-2026-12-07/laptop/70-cloud-games.webp) · [큰](teacher-screens-2026-12-07/large/70-cloud-games.webp) |
| 71 | 게임 관제실 | 게임 관제실 › 공유·관리 | 게임 공유·제출(별도 디자인) | [휴대폰](teacher-screens-2026-12-07/phone/71-cloud-games-manage.webp) · [태블릿](teacher-screens-2026-12-07/tablet/71-cloud-games-manage.webp) · [노트북](teacher-screens-2026-12-07/laptop/71-cloud-games-manage.webp) · [큰](teacher-screens-2026-12-07/large/71-cloud-games-manage.webp) |
| 72 | 투표 | 수업 › 익명 투표·룰렛 | 투표 만들기·진행 중 투표·룰렛 | [휴대폰](teacher-screens-2026-12-07/phone/72-vote.webp) · [태블릿](teacher-screens-2026-12-07/tablet/72-vote.webp) · [노트북](teacher-screens-2026-12-07/laptop/72-vote.webp) · [큰](teacher-screens-2026-12-07/large/72-vote.webp) |
| 73 | 마켓 | 수업 자료 › 마켓플레이스 | 자료 목록(별도 디자인) | [휴대폰](teacher-screens-2026-12-07/phone/73-marketplace.webp) · [태블릿](teacher-screens-2026-12-07/tablet/73-marketplace.webp) · [노트북](teacher-screens-2026-12-07/laptop/73-marketplace.webp) · [큰](teacher-screens-2026-12-07/large/73-marketplace.webp) |

"생각 한 스푼"(게임 연계 성찰 과제 배포)은 독립 메뉴가 아니라 **과제·평가 › 과제** 화면 안의 상자입니다(20번, x22번).

### 3-2. 안쪽 화면(대화상자·빈 상태·오류 상태)

| # | 안쪽 화면·상태 | 스크린샷 |
|---|---|---|
| x01 | 로그인 화면 | [휴대폰](teacher-screens-2026-12-07/phone/x01-login.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x01-login.webp) · [노트북](teacher-screens-2026-12-07/laptop/x01-login.webp) · [큰](teacher-screens-2026-12-07/large/x01-login.webp) |
| x02 | 로그인 실패(오류 대화상자) | [휴대폰](teacher-screens-2026-12-07/phone/x02-login-error.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x02-login-error.webp) · [노트북](teacher-screens-2026-12-07/laptop/x02-login-error.webp) · [큰](teacher-screens-2026-12-07/large/x02-login-error.webp) |
| x03 | 로그인 직후 2.5초(잎→들판 연출 중) | [휴대폰](teacher-screens-2026-12-07/phone/x03-login-transition.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x03-login-transition.webp) · [노트북](teacher-screens-2026-12-07/laptop/x03-login-transition.webp) · [큰](teacher-screens-2026-12-07/large/x03-login-transition.webp) |
| x04 | 없는 주소(오류 상태) | [휴대폰](teacher-screens-2026-12-07/phone/x04-404.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x04-404.webp) · [노트북](teacher-screens-2026-12-07/laptop/x04-404.webp) · [큰](teacher-screens-2026-12-07/large/x04-404.webp) |
| x10 | 메뉴 펼침(수업 자료) | [휴대폰](teacher-screens-2026-12-07/phone/x10-menu-open.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x10-menu-open.webp) · [노트북](teacher-screens-2026-12-07/laptop/x10-menu-open.webp) · [큰](teacher-screens-2026-12-07/large/x10-menu-open.webp) |
| x11 | 학생 QR 대화상자 | [휴대폰](teacher-screens-2026-12-07/phone/x11-student-qr.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x11-student-qr.webp) · [노트북](teacher-screens-2026-12-07/laptop/x11-student-qr.webp) · [큰](teacher-screens-2026-12-07/large/x11-student-qr.webp) |
| x20 | 제출 현황·채점(서술형) | [휴대폰](teacher-screens-2026-12-07/phone/x20-grading.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x20-grading.webp) · [노트북](teacher-screens-2026-12-07/laptop/x20-grading.webp) · [큰](teacher-screens-2026-12-07/large/x20-grading.webp) |
| x21 | 익명 답안 비교 | [휴대폰](teacher-screens-2026-12-07/phone/x21-anon-compare.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x21-anon-compare.webp) · [노트북](teacher-screens-2026-12-07/laptop/x21-anon-compare.webp) · [큰](teacher-screens-2026-12-07/large/x21-anon-compare.webp) |
| x22 | 새 과제 배포 펼침 · 생각 한 스푼 | [휴대폰](teacher-screens-2026-12-07/phone/x22-new-assignment.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x22-new-assignment.webp) · [노트북](teacher-screens-2026-12-07/laptop/x22-new-assignment.webp) · [큰](teacher-screens-2026-12-07/large/x22-new-assignment.webp) |
| x23 | 일반 과제 탭 | [휴대폰](teacher-screens-2026-12-07/phone/x23-general-tab.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x23-general-tab.webp) · [노트북](teacher-screens-2026-12-07/laptop/x23-general-tab.webp) · [큰](teacher-screens-2026-12-07/large/x23-general-tab.webp) |
| x24 | 퀘스트 탭 | [휴대폰](teacher-screens-2026-12-07/phone/x24-quest-tab.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x24-quest-tab.webp) · [노트북](teacher-screens-2026-12-07/laptop/x24-quest-tab.webp) · [큰](teacher-screens-2026-12-07/large/x24-quest-tab.webp) |
| x30 | 문제은행 상단 | [휴대폰](teacher-screens-2026-12-07/phone/x30-problems-top.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x30-problems-top.webp) · [노트북](teacher-screens-2026-12-07/laptop/x30-problems-top.webp) · [큰](teacher-screens-2026-12-07/large/x30-problems-top.webp) |
| x31 | 새 탐구 활동 만들기(대화상자) | [휴대폰](teacher-screens-2026-12-07/phone/x31-inquiry-create.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x31-inquiry-create.webp) · [노트북](teacher-screens-2026-12-07/laptop/x31-inquiry-create.webp) · [큰](teacher-screens-2026-12-07/large/x31-inquiry-create.webp) |
| x32 | 탐구 관제실(진행 중) | [휴대폰](teacher-screens-2026-12-07/phone/x32-inquiry-room.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x32-inquiry-room.webp) · [노트북](teacher-screens-2026-12-07/laptop/x32-inquiry-room.webp) · [큰](teacher-screens-2026-12-07/large/x32-inquiry-room.webp) |
| x33 | 탐구 관제실(종료됨) | [휴대폰](teacher-screens-2026-12-07/phone/x33-inquiry-finished.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x33-inquiry-finished.webp) · [노트북](teacher-screens-2026-12-07/laptop/x33-inquiry-finished.webp) · [큰](teacher-screens-2026-12-07/large/x33-inquiry-finished.webp) |
| x34 | 수업 설계 열기(편집) | [휴대폰](teacher-screens-2026-12-07/phone/x34-course-open.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x34-course-open.webp) · [노트북](teacher-screens-2026-12-07/laptop/x34-course-open.webp) · [큰](teacher-screens-2026-12-07/large/x34-course-open.webp) |
| x40 | 서버 오류 때 학습 분석 | [휴대폰](teacher-screens-2026-12-07/phone/x40-error-500.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x40-error-500.webp) · [노트북](teacher-screens-2026-12-07/laptop/x40-error-500.webp) · [큰](teacher-screens-2026-12-07/large/x40-error-500.webp) |
| x41 | 서버 오류 때 학생 명단 | [휴대폰](teacher-screens-2026-12-07/phone/x41-error-500-classes.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x41-error-500-classes.webp) · [노트북](teacher-screens-2026-12-07/laptop/x41-error-500-classes.webp) · [큰](teacher-screens-2026-12-07/large/x41-error-500-classes.webp) |
| x42 | 인터넷 끊김 때 알림장 | [휴대폰](teacher-screens-2026-12-07/phone/x42-offline.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x42-offline.webp) · [노트북](teacher-screens-2026-12-07/laptop/x42-offline.webp) · [큰](teacher-screens-2026-12-07/large/x42-offline.webp) |
| x48 | 게임 관제실 첫 화면(3D 복도, 진입 1.5초 뒤) | [휴대폰](teacher-screens-2026-12-07/phone/x48-games-intro.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x48-games-intro.webp) · [노트북](teacher-screens-2026-12-07/laptop/x48-games-intro.webp) · [큰](teacher-screens-2026-12-07/large/x48-games-intro.webp) |
| x49 | 게임 관제실 목록형(동작 줄이기·저사양 기기) | [휴대폰](teacher-screens-2026-12-07/phone/x49-games-home.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x49-games-home.webp) · [노트북](teacher-screens-2026-12-07/laptop/x49-games-home.webp) · [큰](teacher-screens-2026-12-07/large/x49-games-home.webp) |
| x50 | 게임 관제실 › 전체 게임 | [휴대폰](teacher-screens-2026-12-07/phone/x50-games-all.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x50-games-all.webp) · [노트북](teacher-screens-2026-12-07/laptop/x50-games-all.webp) · [큰](teacher-screens-2026-12-07/large/x50-games-all.webp) |
| x51 | 게임 관제실 › 학습 리포트 | [휴대폰](teacher-screens-2026-12-07/phone/x51-games-report.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x51-games-report.webp) · [노트북](teacher-screens-2026-12-07/laptop/x51-games-report.webp) · [큰](teacher-screens-2026-12-07/large/x51-games-report.webp) |
| x52 | 게임 관제실 › 수업 도구 | [휴대폰](teacher-screens-2026-12-07/phone/x52-games-tools.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x52-games-tools.webp) · [노트북](teacher-screens-2026-12-07/laptop/x52-games-tools.webp) · [큰](teacher-screens-2026-12-07/large/x52-games-tools.webp) |
| x60 | 투표 결과 공개 상태 | [휴대폰](teacher-screens-2026-12-07/phone/x60-vote-detail.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x60-vote-detail.webp) · [노트북](teacher-screens-2026-12-07/laptop/x60-vote-detail.webp) · [큰](teacher-screens-2026-12-07/large/x60-vote-detail.webp) |
| x61 | 룰렛 | [휴대폰](teacher-screens-2026-12-07/phone/x61-roulette.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x61-roulette.webp) · [노트북](teacher-screens-2026-12-07/laptop/x61-roulette.webp) · [큰](teacher-screens-2026-12-07/large/x61-roulette.webp) |
| x70 | 마켓 자료 상세(대화상자) | [휴대폰](teacher-screens-2026-12-07/phone/x70-market-item.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x70-market-item.webp) · [노트북](teacher-screens-2026-12-07/laptop/x70-market-item.webp) · [큰](teacher-screens-2026-12-07/large/x70-market-item.webp) |
| x80 | 빈 상태: 학급 없는 교사 · 오늘 | [휴대폰](teacher-screens-2026-12-07/phone/x80-empty-home.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x80-empty-home.webp) · [노트북](teacher-screens-2026-12-07/laptop/x80-empty-home.webp) · [큰](teacher-screens-2026-12-07/large/x80-empty-home.webp) |
| x81 | 빈 상태: 과제(잠김 안내) | [휴대폰](teacher-screens-2026-12-07/phone/x81-empty-assignments.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x81-empty-assignments.webp) · [노트북](teacher-screens-2026-12-07/laptop/x81-empty-assignments.webp) · [큰](teacher-screens-2026-12-07/large/x81-empty-assignments.webp) |
| x82 | 빈 상태: 학생 명단 | [휴대폰](teacher-screens-2026-12-07/phone/x82-empty-classes.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x82-empty-classes.webp) · [노트북](teacher-screens-2026-12-07/laptop/x82-empty-classes.webp) · [큰](teacher-screens-2026-12-07/large/x82-empty-classes.webp) |
| x83 | 빈 상태: 함께 탐구실 | [휴대폰](teacher-screens-2026-12-07/phone/x83-empty-inquiry.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x83-empty-inquiry.webp) · [노트북](teacher-screens-2026-12-07/laptop/x83-empty-inquiry.webp) · [큰](teacher-screens-2026-12-07/large/x83-empty-inquiry.webp) |
| x84 | 빈 상태: 학습 분석 | [휴대폰](teacher-screens-2026-12-07/phone/x84-empty-statistics.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x84-empty-statistics.webp) · [노트북](teacher-screens-2026-12-07/laptop/x84-empty-statistics.webp) · [큰](teacher-screens-2026-12-07/large/x84-empty-statistics.webp) |
| x85 | 빈 상태: 수업 설계 | [휴대폰](teacher-screens-2026-12-07/phone/x85-empty-courses.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x85-empty-courses.webp) · [노트북](teacher-screens-2026-12-07/laptop/x85-empty-courses.webp) · [큰](teacher-screens-2026-12-07/large/x85-empty-courses.webp) |
| x86 | 빈 상태: 문제은행 | [휴대폰](teacher-screens-2026-12-07/phone/x86-empty-problems.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x86-empty-problems.webp) · [노트북](teacher-screens-2026-12-07/laptop/x86-empty-problems.webp) · [큰](teacher-screens-2026-12-07/large/x86-empty-problems.webp) |
| x87 | 빈 상태: 투표 | [휴대폰](teacher-screens-2026-12-07/phone/x87-empty-vote.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x87-empty-vote.webp) · [노트북](teacher-screens-2026-12-07/laptop/x87-empty-vote.webp) · [큰](teacher-screens-2026-12-07/large/x87-empty-vote.webp) |
| x88 | 빈 상태: 게임 관제실 | [휴대폰](teacher-screens-2026-12-07/phone/x88-empty-games.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x88-empty-games.webp) · [노트북](teacher-screens-2026-12-07/laptop/x88-empty-games.webp) · [큰](teacher-screens-2026-12-07/large/x88-empty-games.webp) |
| x90 | 처음 설정(운영 설정 전 교사) | [휴대폰](teacher-screens-2026-12-07/phone/x90-setup.webp) · [태블릿](teacher-screens-2026-12-07/tablet/x90-setup.webp) · [노트북](teacher-screens-2026-12-07/laptop/x90-setup.webp) · [큰](teacher-screens-2026-12-07/large/x90-setup.webp) |

## 4. 자동 측정 결과

"페이지 길이"는 픽셀(화면 높이 몇 장 분량), "대비 부족 글자"는 기준 미달 글자 요소 수입니다. 24px 미만 누름 영역은 노트북 기준이며 세 기기 모두 같은 값이었습니다.

| 화면 | 페이지 길이(화면 수) 휴대폰 / 노트북 / 큰 화면 | 가로 스크롤 | 12px 미만 글자 | 14px 미만 글자 비율(노트북) | 24px 미만 누름 영역 | 44px 미만 누름 영역 휴대폰 | 대비 부족 글자 휴대폰 / 노트북 / 큰 화면 |
|---|---|---|---|---|---|---|---|
| 10-today 오늘 | 7,608(9.0) / 6,151(7.7) / 6,132(5.7) | 없음 | 13 | 34% | 0 | 12/84 | 35 / 62 / 47 |
| 11-calendar 시간표·달력 | 3,365(4.0) / 2,629(3.3) / 2,629(2.4) | 없음 | 0 | 55% | 0 | 4/39 | 6 / 9 / 5 |
| 12-diagnostics 생각 모으기 | 1,065(1.3) / 897(1.1) / 1,080(1.0) | 없음 | 0 | 20% | 0 | 1/16 | 1 / 1 / 1 |
| 13-class-focus 수업 집중 모드 | 1,519(1.8) / 1,322(1.7) / 1,322(1.2) | 없음 | 0 | 32% | 0 | 5/19 | 1 / 1 / 1 |
| 14-videos 영상 질문 활동 | 1,489(1.8) / 1,210(1.5) / 1,210(1.1) | 없음 | 0 | 16% | 1 | 2/18 | 1 / 1 / 1 |
| 20-assignments 과제 | 3,095(3.7) / 2,638(3.3) / 2,638(2.4) | 없음 | 0 | 15% | 9 | 15/72 | 1 / 1 / 1 |
| 21-notices 알림장 | 1,167(1.4) / 1,060(1.3) / 1,080(1.0) | 없음 | 0 | 18% | 1 | 2/17 | 1 / 1 / 1 |
| 22-adaptive 적응형 진단·학습 경로 | 1,030(1.2) / 879(1.1) / 1,080(1.0) | 없음 | 0 | 25% | 0 | 2/15 | 1 / 1 / 1 |
| 23-ai-tutoring AI 약속·학생 AI 튜터 | 2,269(2.7) / 1,881(2.4) / 1,881(1.7) | 없음 | 0 | 17% | 0 | 1/16 | 1 / 1 / 1 |
| 30-curriculum 교육과정 자료 | 2,339(2.8) / 1,871(2.3) / 1,871(1.7) | 없음 | 0 | 16% | 0 | 2/23 | 4 / 4 / 3 |
| 31-problems 문제은행·출제 | 1,720(2.0) / 1,195(1.5) / 1,195(1.1) | 없음 | 0 | 10% | 4 | 5/56 | 4 / 2 / 2 |
| 32-inquiry 함께 탐구실 | 1,450(1.7) / 800(1.0) / 1,080(1.0) | 없음 | 0 | 36% | 1 | 2/26 | 5 / 2 / 2 |
| 33-courses 수업 설계 | 1,834(2.2) / 1,613(2.0) / 1,613(1.5) | 없음 | 0 | 12% | 0 | 1/24 | 1 / 2 / 1 |
| 34-external-links 외부 링크·앱 | 1,703(2.0) / 1,213(1.5) / 1,213(1.1) | 없음 | 0 | 25% | 0 | 1/13 | 2 / 1 / 1 |
| 40-classes 학생 명단·로그인 | 4,514(5.3) / 3,748(4.7) / 3,748(3.5) | 없음 | 0 | 19% | 1 | 11/109 | 8 / 14 / 16 |
| 41-seating 자리 배치 | 3,549(4.2) / 2,582(3.2) / 2,582(2.4) | 없음 | 0 | 68% | 30 | 57/108 | 13 / 2 / 2 |
| 42-guardian 보호자 연결·주간 공유 | 2,682(3.2) / 2,072(2.6) / 2,072(1.9) | 없음 | 0 | 28% | 0 | 3/16 | 1 / 1 / 1 |
| 43-attendance 출결 참고 | 2,574(3.0) / 1,847(2.3) / 1,847(1.7) | 없음 | 0 | 31% | 0 | 1/24 | 2 / 1 / 1 |
| 44-wellbeing 마음 체크인·지원 | 3,249(3.8) / 2,431(3.0) / 2,431(2.3) | 없음 | 0 | 29% | 0 | 3/26 | 1 / 2 / 1 |
| 45-points 우리 반 상점 | 4,596(5.4) / 3,018(3.8) / 3,018(2.8) | 없음 | 0 | 45% | 1 | 5/33 | 1 / 1 / 2 |
| 46-showcase 학급 작품 전시실 | 978(1.2) / 800(1.0) / 1,080(1.0) | 없음 | 0 | 24% | 0 | 3/16 | 1 / 1 / 1 |
| 50-statistics 학습 분석 | 9,341(11.1) / 5,571(7.0) / 5,571(5.2) | 없음 | 8 | 9% | 0 | 1/45 | 1 / 3 / 3 |
| 51-stage4 성장 기록·생기부 | 4,346(5.1) / 3,248(4.1) / 3,248(3.0) | 없음 | 0 | 7% | 1 | 2/36 | 1 / 1 / 4 |
| 60-records-backup 계정·데이터·백업 | 8,007(9.5) / 6,594(8.2) / 6,594(6.1) | 없음 | 0 | 2% | 3 | 8/63 | 0 / 0 / 0 |
| 61-view-settings 화면 맞춤·접근성 | 1,089(1.3) / 800(1.0) / 1,080(1.0) | 없음 | 0 | 16% | 1 | 1/17 | 1 / 1 / 1 |
| 70-cloud-games 게임 관제실 (/cloud-games.html) | 844(1.0) / 800(1.0) / 1,080(1.0) | 없음 | 0 | 62% | 0 | 1/7 | 0 / 0 / 0 |
| 71-cloud-games-manage 공유·관리 | 1,755(2.1) / 1,467(1.8) / 1,467(1.4) | 없음 | 0 | 51% | 5 | 9/15 | 0 / 0 / 0 |
| 72-vote 익명 투표·룰렛 | 2,410(2.9) / 2,159(2.7) / 2,159(2.0) | 없음 | 0 | 17% | 1 | 5/24 | 2 / 4 / 3 |
| 73-marketplace 마켓플레이스 | 941(1.1) / 925(1.2) / 1,080(1.0) | 없음 | 0 | 43% | 0 | 2/21 | 0 / 0 / 0 |

읽는 법:
- 대비 부족이 많은 화면은 **오늘(10)**, 학생 명단(40), 시간표·달력(11)입니다. 나머지 화면의 1~2건은 대부분 화면 맨 아래 개인정보 안내 문구(들판 위 3.5:1)입니다.
- 24px 미만 누름 영역은 자리 배치(41)의 '빈 좌석' 체크 상자(18×18, 30개), 과제·문제은행 목록의 체크 상자(폭 20px), 게임 공유·관리(71)의 선택 단추(20×20)입니다.
- 14px 미만 글자 비율이 높은 화면은 자리 배치(41, 68%), 시간표·달력(11, 55%), 게임 공유·관리(71, 51%), 마켓(73, 43%)입니다.

## 5. 화면별 문제

심각도: **높음**은 읽기·조작이 실제로 어렵거나 여러 화면에 걸친 문제, **중간**은 불편하거나 헷갈리는 문제, **낮음**은 다듬기입니다.

### 5-1. 공통(교사 배움터 전체)

| 심각도 | 문제 | 어디서 | 근거 |
|---|---|---|---|
| 높음 | 3D 들판 위 반투명 카드라 **낮·맑은 날**에 흰 글자 대비가 떨어짐. 같은 화면이 밤에는 잘 읽힘 | 오늘 화면 전체, 카드 바깥 글자 | 오늘(10) 노트북 대비 부족 62건, 휴대폰 35건(그중 3:1 미만 16건). 밤 캡처와 비교 |
| 높음 | 큰 화면에서 본문 폭이 1180px 고정, 양옆 약 370px씩 비어 사진만 보임. 글자 크기·페이지 길이 노트북과 동일 | 모든 메뉴 화면 | `essay.css` `body[data-role="teacher"].teacher-app-view main{max-width:1180px}`. 노트북·큰 화면 페이지 길이 동일(예: 오늘 6,151 vs 6,132px) |
| 중간 | 화면 맨 아래 개인정보 안내 문구가 들판 사진 위에 바로 놓여 대비 3.5:1 | 거의 모든 화면 | 측정값 3.53~3.56:1 |
| 중간 | 카드 안에 카드, 그 안에 또 상자(3중 테두리)가 반복돼 여백이 줄고 무엇이 제목인지 흐림 | 생각 모으기, 수업 설계, 탐구 관제실, 학습 분석, 마음 체크인 | 12·33·44·50번, x32 |
| 중간 | 같은 '열기' 동작의 버튼 이름과 모양이 제각각: '기존 화면 열기', '관제실 열기', '탐구실 열기', '수업 설계 열기'. 주요 버튼 색도 초록 채움·짙은 초록·회색 유리가 섞임 | 오늘, 함께 탐구실, 수업 설계, 과제 | 10·32·33·20번 |
| 중간 | '자세히'가 초록 글씨 알약 버튼인 곳과 '▸ 자세히' 접기 링크인 곳이 섞임 | 오늘 vs 수업 집중 모드·교육과정 자료 | 10·13·30번 |
| 중간 | 날짜·시각에 초까지 표시("마감 2026. 12. 10. 오전 8:45:23") | 오늘, 채점, 학습 분석, 달력 | 10·50번, x20 |
| 낮음 | 작은 상태 숫자·배지가 11~11.8px | 오늘 필터 숫자(11.2px), '대상 8명'(11px), 설정 준비 설명(11.8px), 학습 분석 '정답·오답' 배지(11.8px) | 자동 측정 |
| 낮음 | 모든 화면 위쪽에 '메뉴 위치 / 화면 이름' 표시와 학급 선택이 있지만, 오늘 화면만 학급 선택이 위 띠에 따로 있음 | 오늘 vs 나머지 | 10번 |

### 5-2. 첫 화면 · 메뉴 (10, x10, x11)

| 심각도 | 문제 | 근거 |
|---|---|---|
| 높음 | 낮 장면에서 왼쪽 소개 영역(체크 3줄, '학생 명단' 버튼, '지금 할 일·수업·…' 목록)이 나뭇잎 위에 놓여 거의 안 읽힘. 휴대폰 1.5~2.2:1 | 10번 휴대폰·노트북 |
| 높음 | "진행 중인 탐구 활동" 초록 띠: 흰 글자 약 2.3:1, '탐구실 열기' 약 2.0:1 | 10번 노트북 첫 장 |
| 중간 | 화면이 매우 길다: 노트북 6,151px(7.7장), 휴대폰 7,608px(9장). 상단 상태칩·핵심 요약·기능 영역이 같은 숫자(진행 중 과제 5·채점 대기 15)를 세 번 보여 줌 | 10번 |
| 중간 | 섹션 번호가 01→02→03→04→**06→05** 순서로 놓임 | 10번 노트북 5·6장 |
| 중간 | 아래 고정 메뉴 독이 목록 마지막 줄 버튼을 가림(노트북 첫 장의 '기존 화면 열기'). 오늘 화면만 메뉴가 아래, 다른 화면은 위라서 메뉴 위치가 바뀜 | 10번 vs 11번 이후 |
| 중간 | 휴대폰에서 첫 화면 한 장이 전부 소개 글·왼쪽 목록이라 '지금 처리할 일'은 두 번째 장부터 보임 | 10번 휴대폰 |
| 낮음 | 왼쪽 소개 열이 노트북에서 화면 폭의 약 1/3을 계속 차지해 처리 목록 열이 900px 정도로 좁아짐 | 10번 노트북 |
| 낮음 | '기능 영역' 카드의 숫자 문구가 양쪽 정렬처럼 글자 사이가 벌어져 보임("5개 문제은행 자료") | 10번 노트북 6장 |

### 5-3. 위쪽 메뉴(모든 메뉴 화면)

| 심각도 | 문제 | 근거 |
|---|---|---|
| 중간 | 노트북 1280에서 '설정 ⌄'가 메뉴 띠 밖으로 나와 '학생 QR' 버튼과 닿음 | 11~61번 노트북 첫 장 상단 |
| 중간 | 휴대폰에서 메뉴 그룹 7개가 가로로 한 줄이라 '우리 반'부터 잘리고 넘길 수 있다는 표시가 없음. 기록·분석·설정을 찾기 어려움. 머리글이 두 줄로 약 100px 차지 | 11번 이후 휴대폰 첫 장 |
| 낮음 | 메뉴 펼침 설명 글이 길면 말줄임(…)으로 잘림('인기 자료와 게임·문항·수업 자료 찾고 올리…') | x10 |

### 5-4. 학급·학생 관리 (40~46)

| 심각도 | 문제 | 근거 |
|---|---|---|
| 중간 | 학생 로그인 주소가 `http://127.0.0.1:5200/%ED%95%99...` 처럼 **퍼센트 기호로 바뀐 긴 주소**로 보임. 칠판에 적거나 읽어 줄 수 없음(QR 대화상자는 한글 주소로 잘 보임) | 40번 큰 화면 4장 |
| 중간 | 학생 목록 한 줄 카드가 약 100px 높이인데 내용은 윗줄뿐이라 빈 공간이 큼. 번호가 카드 왼쪽 테두리에 붙고, '관리' 버튼만 세로 가운데 | 40번 노트북 2·3장 |
| 중간 | '학생 로그인 QR 인쇄' 버튼이 QR 높이만큼 늘어난 세로 알약 모양 | 40번 큰 화면 4장 |
| 중간 | 자리 배치 휴대폰: '아직 자리 없음(8명)' 상자가 화면 아래에 붙어 좌석 격자를 가림. 좌석 6열 중 4열만 보이고 넘김 표시 없음. 칸 안 '비어 있음'이 두 줄로 꺾임 | 41번 휴대폰 |
| 중간 | 자리 배치 '빈 좌석' 체크 상자 18×18px(30개), 글자 69%가 14px 미만 | 41번 측정 |
| 낮음 | 학년 정보 카드에서 이미 4학년으로 만든 학급인데 '학년' 칸이 비어 있고 "학년 정보 미확인"으로 표시 | 40번 첫 장 |
| 판단 필요 | 학년 정보 카드의 학교급에 **'중학교'** 선택지가 있음(초6 진학 준비 앱용 '중1 1학기' 때문). 초등 전용 원칙과 맞지 않아 디자인과 별개로 정책 판단이 필요 | 40번, `cloud/site/cloud-class-academic-ui.js` |
| 낮음 | 마음 체크인·보호자 연결·상점 화면의 설명 글이 주로 13~13.4px(상점은 13px 글자 48개)이고, 짙은 검정 안내 상자가 유리 카드 위에 섞임 | 42·44·45번, 글자 크기 측정 |

### 5-5. 과제 만들기·채점 · 문제 은행 (20~23, 30, 31, x20~x24)

| 심각도 | 문제 | 근거 |
|---|---|---|
| 중간 | 과제 목록 한 줄에 '제출 현황·채점', '익명 비교 화면'이 오른쪽, '상태 변경'이 아래 줄에 따로 떨어져 있어 줄마다 버튼 위치가 다름 | 20번 |
| 중간 | 채점 화면의 학생 카드마다 '기한·재제출' 작은 버튼이 별도 줄을 차지해 학생 8명 목록이 화면 3장 넘게 길어짐 | x20 |
| 중간 | 과제 화면 하나에 과제 목록, 새 과제 배포, 생각 한 스푼, 맞춤 보충 과제가 모두 세로로 이어져 2,638px. '생각 한 스푼'과 '맞춤 보충 과제'는 과제 목록과 같은 무게로 보여 무엇이 주 기능인지 흐림 | 20번 |
| 낮음 | 문제은행 목록의 '보관' 버튼만 붉은 채움이라 줄마다 눈에 가장 먼저 띔 | 31번 |
| 낮음 | 교육과정 자료의 노란 경고 상자·자료 상태 줄 글자가 13px 안팎이고 노란 테두리 상자가 두 번 나와 경고가 반복됨 | 30번 |

### 5-6. 모둠 탐구 · 코스 설계 (32, 33, x31~x34)

| 심각도 | 문제 | 근거 |
|---|---|---|
| 중간 | 탐구 관제실 안쪽 상자들이 짙은 단색(거의 검정) 상자라 바깥 유리 카드와 다른 디자인. 역할 배지(발표자·기록자·진행자)가 12px(`--tg-text-xs`) | x32 |
| 중간 | 탐구 카드의 '관제실 열기'만 밝은 초록 채움, 나머지 '수정·복사본 만들기·삭제'는 회색. 종료된 활동은 '수정'이 흐리게만 보이고 이유 설명이 없음 | 32번 |
| 낮음 | 수업 설계를 열면 목록 안에서 편집 상자가 펼쳐져 다른 수업 카드와 경계가 흐림 | x34 |

### 5-7. 게임 관제실 · 투표 · 마켓 (70~73, x48~x70)

| 심각도 | 문제 | 근거 |
|---|---|---|
| 중간 | 교사 배움터로 돌아가는 길이 화면마다 다름(아래 표). 같은 곳으로 가는데 이름은 '교사 화면'·'교사 화면으로'·로고로, 위치는 오른쪽 위 끝·왼쪽 위·'더 보기' 메뉴 안으로 바뀜. 관제실 안쪽의 '수업 운영' 버튼은 교사 배움터가 아니라 관제실 첫 화면으로 가서, 처음 쓰는 교사는 이것을 돌아가기 버튼으로 오해하기 쉬움. *디자인(색·배경) 차이는 의도된 것이라 대상 아님* | 70·71·73번, x49·x50, `cloud/site/cloud-games.html`, `cloud/site/marketplace.html` |
| 중간 | 목록형 화면에서 떠 있는 '수업 도구' 버튼이 리포트 본문 글자를 가림(노트북) | x49 노트북 |
| ~~중간~~ 고침 | 제목 글자 사이를 넓혀 '현 재 열 린 방', '게 임 관 제 실'처럼 띄어 읽힘. **의도한 것이 아님(사용자 확인)** → 10장에서 고침 | 70·71번, x49 |
| 중간 | 3D 복도 첫 화면에는 "전체 게임에서 게임을 담아 주세요"와 버튼 하나뿐이라, 열린 방·리포트·공유 같은 관제 기능은 스크롤하거나 위 버튼을 눌러야 보임 | 70번, x48 |
| 중간 | '전체 게임'이 카드를 흩어 놓은 콜라주라 카드끼리 겹치고 제목 일부가 가려짐('정리해 보기'를 눌러야 목록) | x50 |
| 중간 | 마켓 카드 위 '게임 관제실에 아직 없음' 배지가 길어 다섯째 카드에서 잘림 | 73번 |
| 낮음 | 투표 화면은 교사 배움터 디자인을 따르지만 오른쪽 아래 '수업 도구' 떠 있는 버튼이 붙음. 이 버튼은 투표·게임 관제실과, 그 뒤에 연 일부 화면(수업 설계 편집, 오류 화면)에서만 보여 나타나는 규칙이 분명하지 않음 | 72번, x34, x40 |
| 낮음 | 게임 공유·관리의 선택 단추 20×20px, 글자 51%가 14px 미만 | 71번 측정 |

'머리글과 돌아가기 버튼이 다르다'의 구체적인 내용:

| 화면 | 왼쪽 위 | 오른쪽 위 | 교사 배움터로 가는 방법 | 로그아웃 |
|---|---|---|---|---|
| 교사 배움터(메뉴 화면) | '생각쑥쑥 교사 배움터' 로고 | 메뉴 7개, 학생 QR, 밝기 전환, 교사 이름, 로그아웃 | (현재 위치) | 있음 |
| 교사 배움터 '오늘' | 소개 글 | 메뉴가 화면 **아래** 독으로 내려감 | (현재 위치) | 있음(아래 독) |
| 게임 관제실 첫 화면(3D 복도·목록형) | '게임 관제실' 글자(로고 없음) | 학급 선택, 전체 게임, 학습 리포트, 마켓플레이스, **'교사 화면'** | 오른쪽 끝 '교사 화면' 버튼 | 없음 |
| 게임 관제실 안쪽(전체 게임·공유·관리) | **'쑥 생각쑥쑥' 로고** + '수업 운영' 버튼 | 전체 게임/조건, 공유·관리, 마켓플레이스 | 왼쪽 로고(글자 설명 없음). '수업 운영'은 관제실 첫 화면으로 감 | 없음 |
| 마켓플레이스 | '생각쑥쑥 마켓플레이스' 제목과 설명 | 자료 공유하기, 내 자료, 밝기 전환, 더 보기, '○○ 선생님 · 로그인됨' | **'더 보기' 메뉴를 열어야** '교사 화면으로'가 보임 | 없음 |

정리하면 세 공간의 모습(디자인)은 의도대로 다르게 두되, "교사 배움터로 돌아가기"만은 어느 공간에서나 **같은 자리·같은 이름**으로 보이게 하자는 것이 개선 후보입니다. 이름도 '교사 배움터'(로그인 화면·브라우저 탭 제목)와 '교사 화면'(관제실·마켓)이 섞여 있습니다.

→ 사용자가 추천안을 따르기로 해 10장에서 고쳤습니다. 위 표는 고치기 전 상태입니다.

### 5-8. 로그인 · 빈 상태 · 오류 상태 (x01~x04, x40~x42, x80~x90)

| 심각도 | 문제 | 근거 |
|---|---|---|
| 높음 | 학급 없는 새 교사의 '오늘' 화면: "처리 목록을 확인할 수 있는 **학급 권한이 없습니다**" — 권한 문제처럼 읽힘. 학급 만들기 바로가기 없이 '다시 확인'만 있음 | x80 |
| 높음 | 서버 오류·인터넷 끊김 때 본문이 빈 채로 "확인이 필요합니다" 팝업만 뜸. 문구가 모든 오류에 같고, 인터넷 끊김은 영어 원문 "Failed to fetch". 다시 시도 버튼 없음 | x40~x42 |
| 중간 | 없는 주소로 가면 `{"error": "Not found"}` 글자만 보임(로컬 서버 기준. 운영 호스팅의 404 화면은 따로 확인 필요) | x04 |
| 중간 | 로그인 실패 대화상자는 명확하지만 뒤 배경이 서당 그림으로 바뀌어 로그인 화면(파란 그라데이션)과 다른 장면 | x02 |
| 낮음 | 노트북 로그인 화면에서 '교사 로그인' 제목이 화면 위에 붙고, 아래 '이메일 인증 메일 보내기 / 재전송' 버튼이 화면 밖으로 잘림. 로그인 전 화면에 인증 메일 버튼이 있는 것도 어색 | x01 노트북 |
| 낮음 | 처음 설정 화면은 단계 표시(1 학교·기기 › 2 개인정보 › 3 AI·마무리)가 있어 좋지만 아래 '온라인 백업·이메일 인증' 카드가 같은 무게로 붙어 있어 지금 할 일이 흐림 | x90 |

## 6. 기기 크기별 차이

| 기기 | 특징 | 주요 문제 |
|---|---|---|
| 휴대폰 390 | 메뉴가 위 두 줄(로고·QR·테마·로그아웃 / 그룹 가로 넘김). 카드가 한 열 | 메뉴 그룹 잘림(넘김 표시 없음), 오늘 화면 9장 분량·첫 장이 소개 글, 자리 배치 하단 고정 상자가 격자를 가림, 44px 미만 누름 영역(자리 배치 57/108) |
| 태블릿 768 | 휴대폰과 노트북 사이. 오늘 화면은 소개 영역이 위에, 상태칩·학급 선택·날씨가 사진 위에 떠 있는 줄로 놓임 | 상태칩 줄이 화면 가운데 떠 보임, 노트북과 거의 같은 글자 크기에 한 열 배치라 길이가 김 |
| 노트북 1280 | 교사 주 사용. 오늘 화면은 왼쪽 소개 열 + 오른쪽 목록 + 아래 독, 다른 화면은 위 메뉴 | '설정' 메뉴가 '학생 QR'과 닿음, 오늘 화면의 독이 목록을 가림, 게임 목록형의 '수업 도구'가 글자를 가림 |
| 큰 화면 1920 | 노트북과 같은 1180px 본문이 가운데 | 양옆 빈 공간, 정보 밀도·글자 크기 이득 없음, 오늘 화면 오른쪽이 비어 사진만 보임 |

## 7. 개선 후보 (심각도 순)

수정할 때 지킬 범위: 교사 화면은 `학생용_프로그램/essay.css`, `essay.js`, `teacher-meadow.js` 등을 학생 화면과 함께 씁니다. 스타일은 이미 쓰이는 `body[data-role="teacher"]` 범위 안에서만 바꾸고, 게임 관제실(`cloud/site/cloud-games*.{css,js}`)·마켓(`cloud/site/marketplace*`)은 학생·학부모 화면과 공유하는 부분이 있는지 먼저 확인해야 합니다.

| 순위 | 후보 | 효과 | 범위 |
|---|---|---|---|
| 1 | 3D 배경 위 글자 가독성 확보: 카드 바깥 글자에 받침 면(불투명도 높인 유리) 깔기, 낮 장면에서 카드 불투명도 자동 상향, '진행 중인 탐구 활동' 띠와 마감 칩 색 재지정 | 낮 시간 대비 문제 대부분 해결 | 교사 전용 CSS, `teacher-meadow.js` 낮 정도 값 활용 |
| 2 | 빈 상태·오류 상태 문구와 행동 버튼 정리: 학급 없음 → '학급 만들기', 오류 → 한국어 원인 + '다시 시도', 인터넷 끊김 안내, 404 화면 | 새 교사·장애 상황에서 막힘 해소 | 교사 화면 JS 문구, (404는 호스팅 확인 후) |
| 3 | 큰 화면 배치: 1440px 이상에서 본문 폭 확대 또는 2열(목록+상세) 배치, 오늘 화면 목록 열 넓히기 | 1920 화면 활용, 스크롤 감소 | 교사 전용 CSS 미디어 쿼리 |
| 4 | 노트북 위 메뉴 간격 조정('설정'과 '학생 QR' 겹침), 휴대폰 메뉴 넘김 표시 또는 '더보기' | 메뉴 찾기 쉬움 | 교사 전용 CSS(`teacher-nav-*`) |
| 5 | ~~게임 관제실·마켓에서 교사 배움터로 돌아가는 버튼의 이름·위치만 통일(디자인은 그대로 둠)~~ (10장에서 완료), '수업 도구' 버튼 겹침 해소 | 공간 사이 이동이 쉬워짐 | `cloud/site/cloud-games.html`, `marketplace.html` (학생 공유 여부 확인 필요) |
| 6 | 오늘 화면 정리: 중복 숫자 줄이기, 섹션 순서 바로잡기(05·06), 휴대폰에서 소개 영역 접기, 독이 목록을 가리지 않게 아래 여백 | 첫 화면 길이 절반 가까이 감소 예상 | 교사 대시보드 JS·CSS |
| 7 | 학생 명단 다듬기: 학생 줄 높이 줄이기·번호 여백, 로그인 주소 한글로 표시, QR 인쇄 버튼 모양 | 명단 화면 길이 감소, 주소 안내 가능 | 교사 화면 JS·CSS |
| 8 | 자리 배치 휴대폰·태블릿: 하단 고정 상자 접기, 좌석 칸 최소 폭과 넘김 표시, 체크 상자 44px 누름 영역 | 휴대폰 조작 가능 | 교사 전용 CSS |
| 9 | 버튼 규칙 하나로: 주요 행동 1개만 초록 채움, '열기' 이름 통일, '자세히' 모양 통일, 날짜에서 초 빼기 | 화면 간 일관성 | 교사 화면 공통 |
| 10 | 카드 3중 테두리 줄이기, 작은 배지·설명 글자 13px 이상 | 여백·위계 개선 | 교사 전용 CSS |
| 판단 필요 | 학년 정보의 '중학교' 학교급 선택지를 둘지 | 초등 전용 원칙과의 충돌 정리 | 정책 결정 후 |

## 8. 확인하지 못한 것

- 3D 들판의 **밤·비·눈 장면**별 대비(이번 캡처는 낮·날씨 정보 없음 기본 장면).
- 게임 관제실의 3D 복도에서 스크롤로 문을 지나가는 연출. 게임을 설치한 학급의 "열린 방" 화면.
- '오늘 › 지금 처리할 일 › 자세히'를 펼친 화면(버튼을 자동으로 누르지 못해 빠짐).
- 학생 '관리' 상세(접속 코드가 보일 수 있어 열지 않음), 학생 답안 상세 채점 대화상자.
- 고대비 모드·글자 크기 확대(화면 맞춤·접근성 설정)를 켰을 때의 배치.
- 운영 호스팅의 404 화면.

## 9. 다시 찍는 방법

합성 시드와 캡처 스크립트는 커밋하지 않는 `tmp/`에 두었습니다(세션이 끝나면 사라짐). 순서만 적어 둡니다.

1. `python -B scripts/firebase_local.py start < /dev/null` (백그라운드)
2. 합성 시드: 교사 등록 → 운영 설정 저장 → 학급·학생 → 교육과정 합성 패키지 → 문제·과제 → 수업 열기 후 학생 QR 로그인으로 답안 제출 → 채점·공개 → 모둠 탐구 3개 상태 → 투표·수업 설계
3. Playwright로 `/교사용_프로그램/essay.html` 로그인, 11초 대기, 메뉴 버튼(`#primary-nav .nav-item`)을 눌러 화면 높이 단위 스크롤 캡처

## 10. 변경 기록

### 2026-12-07 · 공간 사이 이동 정리와 글자 간격 (사용자 승인: "헷갈릴 수 있는 점은 추천에 따름", "글자 간격은 의도 아님")

세 공간의 디자인(색·배경·카드)은 그대로 두고, 오가는 길과 글자 간격만 바꿨습니다. 바꾼 파일은 모두 교사만 여는 화면(`/cloud-games.html`, `/marketplace.html`)이라 학생·학부모 화면에는 영향이 없습니다.

| 바꾼 것 | 전 | 후 | 파일 |
|---|---|---|---|
| 교사 배움터로 가는 버튼 이름 | '교사 화면', '교사 화면으로', 로고만 | 모두 **'교사 배움터'** | `cloud/site/cloud-games.html`, `cloud/site/marketplace.html` |
| 버튼 위치 | 관제실 첫 화면: 오른쪽 끝 / 관제실 안쪽: 왼쪽 로고 / 마켓: '더 보기' 메뉴 안 | 세 곳 모두 **머리글 오른쪽 버튼 줄 끝**. 휴대폰 마켓은 원래처럼 '메뉴' 안이되 **목록 맨 위** | 같음 |
| 관제실 안쪽의 '수업 운영' 버튼 | '수업 운영'(교사 배움터로 오해하기 쉬움) | **'게임 관제실'**(관제실 첫 화면 제목과 같은 이름, 누르면 첫 화면으로). 화면 읽기 프로그램 안내도 '게임 관제실, 1번째, …'로 맞춤 | `cloud/site/cloud-games.html`, `cloud/site/games-hall.js` |
| 관제실 안쪽 휴대폰 머리글 | '쑥' 로고 + 버튼이 390px를 넘어 '게임 관제실'과 '조건'이 겹침 | 휴대폰(700px 이하)에서는 같은 곳으로 가는 '쑥' 로고를 숨기고 버튼 여백을 줄여 겹침 없음 | `cloud/site/cloud-games.css` |
| 한글 글자 간격 | 제목·버튼·표시에 0.04~0.28em 넓힘('게 임 관 제 실') | 한글이 들어가는 곳은 모두 **보통 간격**. 숫자만 있는 번호('01 / 09')만 넓은 간격 유지 | `cloud/site/cloud-games.css` (14곳) |

확인:
- 로컬 데모 서버에서 휴대폰·태블릿·노트북·큰 화면으로 관제실 첫 화면(3D·목록형), 전체 게임, 공유·관리, 마켓을 열어 '교사 배움터' 버튼이 보이고 머리글 버튼끼리 겹치거나 화면 밖으로 나가지 않는 것을 확인했습니다(휴대폰 마켓은 '메뉴' 안).
- 관련 자동 시험: `tests/test_marketplace_ui.js`, `test_games_collage.js`, `test_games_hall_ui.js`, `test_games_door.js`, `test_cloud_game_console_browser.js`, `test_cloud_game_console_boot.js`, `test_marketplace_popular_ui.js`, `test_marketplace_cover_ui.js`, `test_marketplace_poster.js`, `test_loading_feel.js`, `test_login_next.js` 170개 통과, `tests/test_design_tokens.py` 31개 통과. 시험 중 바뀐 이름을 확인하던 3곳(마켓 '더 보기'·메뉴 시트, 화면 읽기 안내 문구)은 새 이름으로 고쳤습니다.
- 이 문서 3~7장의 스크린샷과 표는 **고치기 전** 상태입니다.


### 2026-12-07 · 교사 화면 항목 메뉴(옆 메뉴) (사용자 요청: "기존 메뉴는 유지하고 세부 메뉴만 옆에, 누르면 그 내용만")

위쪽 메뉴는 그대로 두고, 카드가 여러 개 이어진 교사 화면 옆에 **그 화면의 카드 목록**을 더했습니다. 목록에서 고른 카드만 보이고 나머지는 숨겨져, 아래로 내려 다음 카드를 찾지 않아도 됩니다. 옆 메뉴는 밝은 서리 유리, 본 화면은 지금의 어두운 유리라 둘이 구분됩니다(glisse Sidebar·Glass 참고, MIT, 코드는 가져오지 않음). 노트북·큰 화면은 왼쪽 판, 태블릿·휴대폰은 본 화면 위 가로 칩 줄입니다. 교사 페이지만 읽는 새 파일(`학생용_프로그램/teacher-sidebar.js`, `teacher-sidebar.css`)과 `essay.js`의 교사 분기 두 줄만 바꿔 학생·학부모 화면에는 영향이 없습니다. 자세한 내용·스크린샷·제한은 [교사 화면 항목 메뉴 설계 메모](teacher-sidebar-card-2026-12-07.md).

- 이 문서 3~7장의 스크린샷과 표(특히 '페이지 길이')는 **고치기 전** 상태입니다. 예: 노트북 학생 명단·로그인 약 3,700px → 고친 뒤 첫 카드 1,133px.
