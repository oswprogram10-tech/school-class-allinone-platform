# 학생 화면 점검 보고서 (2026-12-07)

> 범위: 학생이 쓰는 화면만. 교사·학부모 화면은 보지 않았습니다.
> 환경: `python -B scripts/firebase_local.py start` 로 띄운 **로컬 데모 에뮬레이터**(`demo-think-grow`, 127.0.0.1:5200)와 합성 데이터. 운영 사이트·실제 학생 자료에는 접속하지 않았습니다.
> 기준 코드: `main` e6056775. 1~7장은 바꾸기 전 분석입니다. 학생 화면을 고친 결과는 **0장**에 있습니다.

## 0. 바꾼 뒤 결과 (2026-12-07 2차)

> 아래 3장 이후의 내용은 **바꾸기 전** 점검 기록입니다. 이 장은 그 점검을 바탕으로 학생 화면만 고친 결과입니다.
> 같은 로컬 데모 에뮬레이터·합성 데이터로 다시 찍었습니다. 바꾼 뒤 화면은 [student-screens-2026-12-07-after/](student-screens-2026-12-07-after/)에 있습니다.

### 0-1. 무엇을 바꿨나

| 번호 | 바꾼 내용 | 학생 전용으로 묶은 방법 |
|---|---|---|
| H1 | 과제 풀이의 아래 단추 묶음을 화면 아래에 붙이지 않고 답 칸 바로 뒤에 둠(모든 기기). 휴대폰은 '제출하기' 한 줄 전체 + '지금 저장·재시도'·'과제 목록' 한 줄(전에는 세로 세 줄 181px로 화면을 가림). 태블릿에서 참/거짓 단추를 가리던 문제도 함께 해결. | 새 `student-tile.css` (`body.student-tile`) |
| H2 | 서버 오류(500 등)일 때 '오프라인 모드' 대신 **"서버에 잠시 연결할 수 없어요(인터넷 문제는 아니에요)"** 를 보라색 띠로 안내. 인터넷이 정말 끊겼을 때만 '인터넷 연결이 끊겼어요'(노란 띠). | `essay.js`의 학생 분기(`role==='student'`) |
| H3 | 결과 화면 '동료 피드백'에서 권한 오류 원문(빨간 글씨) 대신 "이 과제에서는 친구 도움말을 주고받지 않아요." | `cloud-learning-ui.js`의 학생 결과 카드(`renderPeerReviewCard`)만 |
| H4 | 모든 학생 화면을 **시작 타일 판과 같은 색 타일 모양**으로 통일(주간 일정·수업·차시처럼 화면을 다시 그리는 곳 포함). 누른 타일 색이 화면 위쪽 색 띠가 되고(예: 과제 목록=남색, 주간 일정=노랑), 띠 안에 큰 화면 제목과 **'뒤로' 네모 단추**. 카드·단추·입력칸은 모서리 없는 각진 모양, 주 단추는 먹색. | `student-tile.css` + 학생 페이지 머리 띠 `student-page.js` |
| H4 | 따로 열리던 페이지(함께 탐구실·영상 질문 활동·학급 게임 참여·기존 학급·게임 화면)에도 같은 색 띠와 '뒤로' 단추. 알림 설정·앱 목록은 교사·보호자도 쓰는 페이지라 **학생이 시작 판에서 열었을 때(`?from=student`)만** 띠를 붙임. | `student-page.js`가 학생 페이지에서만 동작 |
| H4 | 기존 학급·게임 화면(`index.html`)을 검은 유리 모양에서 밝은 타일 모양으로. 영어 문구('Classroom Access Gate', 'Student Workspace', 'Live Sync Active', 'LIVE/PLAY', '수학 (math)')를 우리말로, 학생에게 보이던 '시연 프리셋'(예시 답 넣기) 단추는 숨김. | 학생용 `index.html` + `student-legacy.css` |
| H5 | '설정' 칸에는 **화면 맞춤·알림 설정·그림 비밀번호·개인정보 안내** 네 가지만. 나머지 9개(마음 체크인, 내 자리, 내 포인트, 개인 배움 단계, AI 튜터, 퀘스트 탐구, 작품 전시실, 집중 활동, 앱 목록)는 시작 판 아래 **'더 많은 활동' 타일 줄**로 옮김. 시작 판 맨 아래 '더 많은 활동 ⌄' 띠를 누르면 그쪽으로 내려감. | `essay.js` 시작 판(학생 전용 함수) |
| M1 | 어두운 화면을 켜면 로그인 판·시작 판 바탕도 함께 어두워짐(전에는 단추 글자만 바뀜). 그림 비밀번호 안내 글자 대비 문제도 함께 해결. | `student-launch.css` |
| M2·M3 | 학생 화면 전체에 낱말 단위 줄바꿈(`keep-all`). 휴대폰 제목 단계 축소(화면 제목 28px, 카드 제목 21px, 소제목 18px). | `student-tile.css` |
| M4 | 연결 끊김·오프라인 제출 실패·연결 없이 과제 열기('Failed to fetch' 영어 대화상자)를 막는 대화상자 대신 화면 위쪽 띠로 안내(확인을 누르지 않아도 계속 쓸 수 있음). 시작 판에서는 띠가 화면 아래쪽에 뜸. | `essay.js`·`essay-student-answer.js` 학생 분기 |
| M5 | 1600px 이상 큰 화면에서 본문 폭 1600px, 기본 글자 18px. 설정 목록은 넓은 화면에서 두 칸. | `student-tile.css` |
| M6 | 학생 화면 단추·입력칸 최소 높이 48px, 머리 단추 44px. 시작 판 '해야 할 과제가 N개 있어요' 11px → 13px(휴대폰)·15px(그 밖). 고대비 작은 타일 이름 11px → 13px. | `student-tile.css`·`student-launch.css`·`student-metro.css` |
| M7 | 로그인 단추 초록을 짙게(#1f9d5c → #14703f, 흰 글씨 대비 3.48:1 → 약 6.2:1). 학생 대화상자의 위험 단추(로그아웃 등) #b3261e(대비 약 6.5:1). | `student-launch.css`·`student-tile.css` |
| L1 | 주간 일정 안내·요약을 쉬운 말로("이번 주 일정 7개 · 마감 5개"), 단계 이름 '피드백·성찰' → '돌아보기', '글쓰기 도움 받기 (비계 단계)' → '글쓰기 도움 받기', 할 일 상태 '[미완료]' → 노란 칸 '아직 안 했어요', 참/거짓 단추의 영어 '(True)/(False)' 삭제, 수업·차시 저장 안내 단순화. | 학생 분기(`role !== 'teacher'`)·학생 전용 함수만 |
| L2 | 빈 상태를 회색 한 줄 대신 새싹 그림이 있는 점선 칸으로. 문구도 "선생님이 낸 할 일이 아직 없어요."처럼. 영상 활동 빈 화면에도 '뒤로' 단추가 생겨 돌아갈 길이 있음. | `student-tile.css`·학생 전용 함수 |
| L3 | 빈 칸으로 로그인을 누를 때 브라우저 기본 말풍선(영어)이 "로그인 ID를 적어 주세요."로 나옴. | `student-launch.js` |
| L4 | 가운데 '내 메뉴'에 **닫기** 단추와 설명 말풍선(이름·화면 밝기·로그아웃) 추가. | `student-launch.js`·`essay.js` |
| L5 | 고대비 모드 큰 숫자를 칸 안에 들어가게 줄임. | `student-metro.css` |

### 0-2. 자동 측정값 비교 (바꾸기 전 → 바꾼 뒤, 모든 학생 화면 합계)

| 기기 | 찍은 화면 | 14px 미만 글자 수 (전→후) | 44px 미만 터치 영역 (전→후) | 대비 부족 글자 (전→후) | 가로 스크롤 |
|---|---|---|---|---|---|
| phone | 67→67 | 421→353 | 115→18 | 45→14 | 0→0 |
| tablet | 67→67 | 439→415 | 101→11 | 34→5 | 0→0 |
| laptop | 67→67 | 443→413 | 97→7 | 38→6 | 0→0 |
| desktop | 67→67 | 443→326 | 97→7 | 38→6 | 0→0 |

- 단추 아이콘을 바꾼 뒤(3차) 모든 화면을 다시 찍고 다시 잰 값입니다. '찍은 화면' 수는 같지만, '더 많은 활동'(12)이 새로 생기고 메뉴에서 뺀 '기존 학급·게임 화면'(51)이 빠졌습니다. 가로 스크롤은 전과 같이 0입니다.
- 3차에서 함께 고친 것: 탐구실 '카드 종류' 단추 글자가 흰 바탕에 흰 글자로 안 보이던 것, 참/거짓·번호 고르기·이해도 신호등 단추에 마우스를 올리면 글자가 바탕과 같은 색이 되던 것(둘 다 2차 색 타일 작업에서 생긴 문제).
- 남은 44px 미만 터치 영역은 대부분 탐구실 안쪽·주간 일정 칸 안의 작은 링크입니다. 남은 대비 부족은 탐구실 본문·앱 목록 본문(교사와 함께 쓰는 CSS)의 연한 글씨입니다.
- 바꾼 뒤 모아 보기: [휴대폰](student-screens-2026-12-07-after/_overview-phone.webp) · [태블릿](student-screens-2026-12-07-after/_overview-tablet.webp) · [노트북](student-screens-2026-12-07-after/_overview-laptop.webp) · [큰 화면](student-screens-2026-12-07-after/_overview-desktop.webp)
- 대표 화면: [시작 판](student-screens-2026-12-07-after/10-start-tiles--laptop--1.webp) · [더 많은 활동](student-screens-2026-12-07-after/12-start-more--laptop--1.webp) · [설정](student-screens-2026-12-07-after/50-settings-hub--laptop--1.webp) · [과제 목록](student-screens-2026-12-07-after/20-home-assignments--laptop--1.webp) · [휴대폰 과제 풀이 단추](student-screens-2026-12-07-after/22-assign-true-false--phone--2.webp) · [동료 피드백 안내](student-screens-2026-12-07-after/21-assign-essay-result--phone--4.webp) · [서버 오류 띠](student-screens-2026-12-07-after/73-api-error--laptop--1.webp) · [어두운 로그인](student-screens-2026-12-07-after/09-login-dark--laptop--1.webp) · [함께 탐구실](student-screens-2026-12-07-after/47-inquiry--laptop--1.webp) · [빈 할 일](student-screens-2026-12-07-after/84-empty-tasks--phone--1.webp)
- 화면 이름의 'settings-'는 바꾸기 전 이름을 그대로 쓴 것입니다. 52~54·62~67번은 이제 '설정'이 아니라 '더 많은 활동' 타일에서 엽니다.

### 0-3. 교사 화면이 그대로인지 확인한 방법

- 같은 합성 교사 계정으로 교사 첫 화면·주간 일정·과제·할 일·알림 설정·앱 목록을 노트북·휴대폰 크기에서 **바꾸기 전 코드와 바꾼 뒤 코드로 각각 찍어 픽셀 비교**했습니다. 12장 중 8장은 완전히 같았고, 나머지 4장의 차이는 화면 위 시계(10:30 → 10:31)와 움직이는 배경(3D 숲·하늘)뿐이었습니다.
- 교사도 쓰는 파일(`essay.js`, `essay-weekly-calendar.js`, `essay-stage2.js`, `cloud-learning-ui.js`, `notifications.html`, `apps.html`)의 바뀐 부분은 모두 `role==='student'` 분기, 학생 전용 함수, 또는 `?from=student`가 붙은 경우에만 동작합니다. 새 CSS는 학생 페이지만 읽습니다.
- 자동 시험: 자바스크립트 시험 1,198개 중 1,193개 통과. 실패 5개(피코 웹소켓, 게임 게이트웨이, 투표 소켓, `pad` 정의 개수, `el(label…)` 검사)는 **바꾸기 전 코드에서도 똑같이 실패**합니다. 관련 파이썬 시험(자산 묶음·빌드·디자인 토큰 등 53개)은 모두 통과.
- 학생 화면 동작이 바뀌어 고친 시험: 오프라인 안내가 대화상자에서 띠로 바뀐 것(`run_browser_35.js`, `run_foundation_browser.js`, `test_essay_browser.js`), 할 일 상태 문구, 참/거짓 단추 이름(`run_online_stage2_browser.js`). 이 브라우저 통합 시험 두 개(`run_*`)는 이 환경에서 돌리지 않았습니다.

### 0-4. 남은 것·사람이 정할 것

- (결정 반영) '기존 학급·게임 화면'(`index.html`)은 학생 메뉴에서 뺐습니다. 시작 판 '더 많은 활동', 함께 탐구실·학급 게임 참여 머리줄의 링크를 모두 지웠습니다. 파일 자체는 지우지 않았고, 교사 화면(교실 PC 모드)의 '기존 학급 화면' 링크도 그대로입니다. 그래서 51번 바꾼 뒤 화면은 없습니다(모아 보기 그림에는 지우기 전 모습이 남아 있습니다).
- (결정 반영) 앱 목록의 '초6 진학 준비'는 그대로 둡니다.
- 오프라인으로 시작했을 때의 수업·차시 화면은 시작 판이 없어서 '뒤로'가 시작 판 대신 앞 화면으로 갑니다.
- 알림 설정·앱 목록 페이지 안쪽 본문(카드 모양)은 교사와 함께 쓰는 CSS라 손대지 않고, 머리 띠와 '뒤로' 단추만 붙였습니다.

### 0-5. 단추 아이콘 바꾸기 (2026-12-07 3차)

- 학생 화면의 모든 단추 아이콘(시작 판 타일, '뒤로', 접속 코드 보기, 단추 글자 앞 그림 문자)을 참고 영상과 같은 **선 아이콘**(Lucide, 24칸·굵기 2·둥근 끝)으로 바꿨습니다.
- **마우스를 단추 위에 올렸을 때와 누를 때만** 한 번 움직입니다. 가만히 있을 때와 '동작 줄이기'를 켰을 때는 움직이지 않습니다.
- 자세한 내용(쓴 아이콘, 라이선스, 아이콘별 움직임, 교사 화면 확인): [icon-motion-reference-2026-12-07.md](icon-motion-reference-2026-12-07.md) 6장.
- 바꾼 뒤 화면(`student-screens-2026-12-07-after/`)은 아이콘을 바꾼 뒤 다시 찍었습니다.

### 0-6. 학생 화면 글꼴 바꾸기 (2026-12-07 4차)

- 학생 화면 글꼴을 **Asta Sans**(Google Fonts, 42dot, SIL Open Font License 1.1)로 바꿨습니다. 교사·보호자 화면은 그대로입니다(`body.student-tile`이 있는 화면만, 고대비 화면 제외).
- **외부 글꼴 서버를 부르지 않습니다.** 글꼴 파일을 저장소 안 `학생용_프로그램/vendor/fonts/asta-sans-5.3.1/`에 넣었습니다. 디자인 기준([design-system.md](design-system.md) 6장)의 "외부 글꼴·CDN을 새로 불러오지 않는다"를 지키고, 학생 접속 정보(IP 등)가 Google에 가지 않게 하려는 것입니다.
- 한글 11,172자 전체가 93개 조각(합계 약 2.1MB)에 나뉘어 있고, 브라우저는 **화면에 나온 글자가 든 조각만** 받습니다(측정: 로그인 화면 9조각 약 160KB, 과제 목록 15조각 약 260KB).
- **오프라인**: 학생 앱(서비스 워커)이 설치된 뒤 조각 전체를 뒤에서 한 번 받아 둡니다(기기마다 처음 한 번 약 2.1MB). 인터넷을 끊고 다시 열어도 같은 글꼴로 나오는 것을 확인했습니다(실패 0). 받기 전이거나 실패하면 예전 글꼴 순서(Pretendard → Noto Sans KR → Apple SD Gothic Neo → 맑은 고딕)로 보입니다.

**후보 비교** (Google Fonts에서 한글을 지원하는 글꼴 38개 중 굵기를 여러 단계로 쓸 수 있는 고딕 계열을 추림, 비교 그림: [student-font-candidates-2026-12-07.webp](student-font-candidates-2026-12-07.webp))

| 글꼴 | 굵기 | 판단 |
|---|---|---|
| **Asta Sans** (42dot, 2025) | 300~800 가변 | **선택.** 획이 곧고 폭이 약간 좁아 색 타일의 짧은 이름과 큰 숫자(과제 수)가 또렷함. 가는 굵기의 큰 제목이 타일 디자인과 잘 맞음. 1·l·I, 0·O가 구별됨. |
| Noto Sans KR (Google) | 100~900 가변 | 가장 무난하고 안정적인 대안. 글자 폭이 넓고 인상이 평범해 이번 디자인에는 덜 맞음. |
| IBM Plex Sans KR | 100~700 고정 | 기술 문서 느낌이 강함. |
| Gothic A1 | 100~900 고정 | 폭이 넓고 다소 예스러운 인상. |
| Sunflower | 300·500·700 | 개성이 강해 긴 본문을 읽기 어려움. |
| Gowun Dodum | 400 하나 | 부드럽지만 굵은 글씨가 없어 타일 이름·단추에 못 씀. |
| Jua·Do Hyeon 등 | 400 하나 | 제목용 글꼴이라 본문·입력칸에 맞지 않음. |

- **가져온 방법(오픈소스 비교)**: Google Fonts CSS를 직접 부르는 방법은 외부 서버 금지 기준에 어긋나서 뺐습니다. 대신 [Fontsource](https://fontsource.org)(글꼴을 직접 올려 쓰도록 나눠 주는 오픈소스 프로젝트, npm 묶음 2026-12-06 갱신)가 Google Fonts 파일을 유니코드 구간별로 나눈 `@fontsource-variable/asta-sans` 5.3.1 묶음을 썼습니다. 이 묶음을 의존성으로 설치하지 않고, `scripts/build_student_font.js`가 파일만 복사해 넣습니다(다시 만들 때 쓰는 법은 스크립트 첫머리에 있음).
- 라이선스: 글꼴은 SIL OFL 1.1이라 앱에 넣어 배포해도 되며, 고지 전문을 같은 폴더 `OFL.txt`와, 배포 때 글꼴과 늘 함께 실리는 `asta-sans.css` 머리 주석에 넣었습니다(배포 빌드는 `.txt`를 싣지 않음). 원본 저장소: [42dot/Asta-Sans](https://github.com/42dot/Asta-Sans).
- 확인: 휴대폰·태블릿·노트북·큰 화면의 학생 화면을 모두 다시 찍었고, 가로 스크롤·화면 밖 요소·잘린 글자 수가 글꼴을 바꾸기 전과 같았습니다. 교사 화면·보호자 화면·`?from=student` 없이 연 공유 화면은 글꼴 파일을 아예 받지 않습니다.
- 알려진 한계: 고대비 화면은 학생 색 타일 규칙과 같게 예전 글꼴을 그대로 씁니다. 한자·일본어는 이 글꼴에 없어 시스템 글꼴로 보입니다.

## 1. 한눈에 보기

- 학생 화면 **66개**를 기기 4종(휴대폰 390×844, 태블릿 768×1024, 노트북 1280×800, 큰 화면 1920×1080)으로 찍었습니다. 스크린샷 547장(화면 높이 단위로 최대 4장씩 나눠 찍음, webp, 약 11MB).
- **가로 스크롤은 어느 화면·어느 기기에서도 없었습니다.** 글자가 상자 밖으로 잘리는 화면도 거의 없습니다.
- 가장 큰 문제는 디자인이 **세 갈래로 갈라져 있다는 점**입니다: ① 색 타일 시작 판, ② 회색·흰색 카드형 안쪽 화면, ③ 머리 메뉴와 뒤로 가기 단추가 없는 별도 페이지(탐구실·영상·게임·알림 설정·앱 목록), 거기에 ④ 완전히 다른 어두운 예전 화면(`index.html`)까지 '설정' 안에서 열립니다.
- 휴대폰에서 과제를 풀 때 **아래쪽에 붙은 단추 묶음이 화면의 약 21%(181px)** 를 가립니다. 이 때문에 '도움 요청 보내기' 단추가 가려져 자동 클릭이 실패했습니다.
- '설정' 타일 안에 설정이 아닌 **학습 기능 6개**(AI 튜터, 퀘스트 탐구, 작품 전시실, 집중 활동, 개인 배움 단계, 앱 목록)가 숨어 있습니다.

전체 모아 보기: [휴대폰](student-screens-2026-12-07/_overview-phone.webp) · [태블릿](student-screens-2026-12-07/_overview-tablet.webp) · [노트북](student-screens-2026-12-07/_overview-laptop.webp) · [큰 화면](student-screens-2026-12-07/_overview-desktop.webp)

## 2. 어떻게 찍고 쟀는가

- 합성 데이터: 교사 1명, 학급 2개(4학년 1반·2반), 학생 10명. 1반에 7가지 문항 유형(서술·참거짓·선택·선 잇기·순서·단답·빈칸) 과제와 긴 제목 과제, 일반 과제 2개, 알림장 1개, 탐구 활동 1개(모둠 자동 편성), 수업·차시 1개(2단원 3차시), 영상 질문 활동 1개. 학생 1명은 서술형을 제출하고 교사가 채점·공개함. 2반 학생 1명은 아무것도 배정되지 않아 **빈 상태** 확인용. 시드 스크립트는 `tmp/`(커밋 안 함)에 있습니다.
- 학생 로그인은 교사와 다른 브라우저 컨텍스트에서 했습니다(같은 브라우저면 교사 세션이 끊김).
- 휴대폰·태블릿·노트북·큰 화면 각각 새 브라우저로 같은 순서를 밟았습니다. 움직임 줄이기(reduced motion)를 켜서 전환 애니메이션 중간 장면이 찍히지 않게 했습니다.
- 화면마다 자동으로 잰 값: 세로 길이, 가로 스크롤, 화면 밖으로 나간 요소, 상자 안에서 잘린 글자, 가장 작은 글자 크기·14px 미만 글자 수, 44px보다 작은 터치 영역, 글자와 배경의 명암 대비(WCAG 기준 4.5:1, 큰 글자 3:1), 겹친 단추. 숫자 표는 맨 아래 [부록](#부록-화면별-자동-측정값)에 있습니다.
- 측정의 한계: 명암 대비는 배경색만 보고 계산했습니다(배경 그림·3D 장면 위 글자는 실제와 다를 수 있음). '겹침'은 위에 붙은 머리 메뉴가 스크롤된 내용 위에 놓인 경우도 잡혀서, 그런 것은 빼고 판단했습니다.

## 3. 개선 후보 (심각도 순)

심각도: **높음** = 학생이 기능을 못 쓰거나 잘못 이해할 수 있음 · **중간** = 쓰기 불편하거나 눈에 띄게 어색함 · **낮음** = 다듬기.

### 높음

**H1. 휴대폰 과제 풀이 화면에서 아래 단추 묶음이 내용을 가림**
- 위치: 모든 과제 풀이 화면(21~31, 59, 17). `essay.css`의 `.student-answer-actions`가 `position: sticky`이고, 휴대폰에서는 '제출하기 / 지금 저장·재시도 / 과제 목록' 세 단추가 세로로 쌓여 **181px(화면의 21%)** 를 차지합니다.
- 결과: 제출이 끝난 과제에서도 흐린 단추 세 개가 계속 자리를 차지하고, 그 밑의 '도움 요청 보내기' 단추가 가려져 눌리지 않았습니다(자동 클릭 30초 시간 초과, 네 기기 모두). 태블릿에서도 참/거짓 단추가 이 띠와 겹쳤습니다.
- 보기: [휴대폰 21-1](student-screens-2026-12-07/21-assign-essay-result--phone--1.webp), [휴대폰 26-1](student-screens-2026-12-07/26-assign-short-answer--phone--1.webp), [태블릿 22-1](student-screens-2026-12-07/22-assign-true-false--tablet--1.webp)
- 후보: 휴대폰에서는 '제출하기' 하나만 붙여 두고 나머지는 본문 끝으로, 또는 세 단추를 한 줄로. 제출 완료 후에는 띠를 숨기기.

**H2. 서버 오류를 '오프라인 모드'라고 안내함**
- 위치: [73 오류 상태](student-screens-2026-12-07/73-api-error--laptop--1.webp). 과제 목록 요청이 서버 오류(500)를 받으면 노란 띠로 "오프라인 모드입니다. 저장한 수업 열람과 답안 초안 작성만…"이 뜹니다. 실제로는 인터넷이 아니라 서버 문제입니다.
- 학생·교사가 와이파이를 의심하게 되어 원인 찾기가 늦어집니다. 후보: '서버에 잠시 연결할 수 없어요(인터넷은 정상)'처럼 원인을 나눠 안내.

**H3. 결과 화면에 학생과 무관한 권한 오류 문구가 빨간 글씨로 나옴**
- 위치: 채점이 공개된 서술형 결과([휴대폰 21-4](student-screens-2026-12-07/21-assign-essay-result--phone--4.webp)) '친구에게 받은 도움말' 칸에 "동료 공유 처리 권한을 확인해 주세요."(서버의 `PEER_CONSENT_REQUIRED` 오류 문구)가 그대로 빨갛게 표시됩니다.
- 학생은 할 수 있는 일이 없는 교사·관리자용 문구입니다. 후보: 학생에게는 칸을 숨기거나 '아직 친구 도움말이 없어요'로 바꾸기. (합성 데이터에 동료 공유 동의가 없어서 생긴 상태라, 실제 학급에서도 동의 전이면 똑같이 보입니다.)

**H4. 화면 디자인이 네 갈래로 갈라져 있음 (일관성)**
- ① 시작 타일 판: 꽉 찬 원색 타일, 머리 메뉴 없음.
- ② 안쪽 화면(과제·일정·수업·할 일·포트폴리오·설정): 흰 머리 메뉴 + 원형 뒤로 가기 + 회색 바탕 흰 카드.
- ③ 별도 페이지: [탐구실 47](student-screens-2026-12-07/47-inquiry--laptop--1.webp), [영상 43](student-screens-2026-12-07/43-video-activity--laptop--1.webp), [게임 45](student-screens-2026-12-07/45-game-entry--laptop--1.webp), [알림 설정 56](student-screens-2026-12-07/56-settings-notifications--laptop--1.webp), [앱 목록 67](student-screens-2026-12-07/67-settings-apps--laptop--1.webp). 머리 메뉴 모양이 제각각이고 **뒤로 가기 단추가 없습니다**(밑줄 글자 링크 '생각쑥쑥', '기존 학급 화면' 등으로만 이동). 탐구실은 머리에 '로그아웃'이 초록 단추라 가장 눈에 띕니다.
- ④ 예전 화면: '설정 → 기존 학급·게임 화면'([51](student-screens-2026-12-07/51-settings-old-screen--laptop--1.webp))과 `index.html`([07](student-screens-2026-12-07/07-index-loggedout--phone--1.webp))은 검은 바탕에 영어 'Classroom Access Gate', 'Live Sync Active', '시연 프리셋' 같은 시연용 문구가 남아 있고, 10~11px 글자와 31px 이하 단추가 많습니다.
- 후보: ②의 머리 메뉴·뒤로 가기·카드 모양을 ③에도 같게 맞추기. ④는 학생 메뉴에서 빼거나 같은 디자인으로 다시 만들기.

**H5. '설정' 타일에 학습 기능이 숨어 있음 (메뉴 구성)**
- [설정 목록 50](student-screens-2026-12-07/50-settings-hub--desktop--1.webp)에 14개가 한 줄로 늘어서 있고, 그중 **AI 튜터와 생각 나누기, 인터랙티브 퀘스트 탐구, 우리 반 작품 전시실, 지금 집중할 수업 활동, 개인 배움 단계, 앱 목록**은 설정이 아니라 학습 기능입니다. 마음 체크인·내 자리·내 포인트도 학급 생활 기능입니다.
- 학생이 이 기능들을 찾기 어렵습니다. 후보: 시작 판에 '학습 더 보기' 타일을 두거나, 설정 목록을 '학습 / 학급 생활 / 내 설정'으로 묶어 제목 달기.

### 중간

**M1. '어두운 화면'이 로그인 화면에서는 단추만 바뀜**
- [09 어두운 로그인](student-screens-2026-12-07/09-login-dark--laptop--1.webp): 단추 글자만 '밝은 화면'으로 바뀌고 화면은 흰색 그대로입니다. 그 상태에서 그림 비밀번호 안내 글자가 연한 색으로 바뀌어 흰 바탕 위 대비가 2.3:1로 떨어집니다. 반대로 안쪽 화면은 어둡게 바뀌고, 시작 타일 판은 그대로라 같은 설정에서도 화면마다 결과가 다릅니다([15](student-screens-2026-12-07/15-start-dark--laptop--1.webp) / [16](student-screens-2026-12-07/16-home-dark--laptop--1.webp)).

**M2. 휴대폰에서 한글 낱말이 중간에서 끊김**
- 과제 제목 같은 큰 제목(h2 28px)에 `word-break: keep-all`이 없어 "물이 줄어든 까닭 설명하 / 기", "이번 글에서 확인해 볼 / 것"처럼 끊깁니다([휴대폰 21-1](student-screens-2026-12-07/21-assign-essay-result--phone--1.webp), [28](student-screens-2026-12-07/28-assign-long-title--phone--1.webp)). 시작 판의 "해야 할 과제가 10개 / 있어요"도 마지막 낱말만 아래로 떨어집니다.
- 후보: 학생 화면 제목·본문에 `word-break: keep-all` (학생 전용 CSS에서).

**M3. 휴대폰 제목이 지나치게 크고 많음**
- 휴대폰 과제 풀이에서 '과제 풀기'(약 30px) 아래 과제 제목 28px, '이번 글에서 확인해 볼 것' 28px, '평가 결과' 28px이 연달아 나와 첫 화면에 실제 문제 내용이 거의 안 보입니다. 과제 목록도 휴대폰에서 세로 6,700px(화면 8장 분량)입니다.
- 후보: 휴대폰 제목 단계를 2~3단계로 줄이기(예: 화면 제목 22px, 카드 제목 18px), 과제 목록은 '지금 할 일'을 기본 보기로.

**M4. 연결 끊김 안내가 화면 전체를 막는 대화상자**
- [70](student-screens-2026-12-07/70-offline-start--phone--1.webp)·[71](student-screens-2026-12-07/71-offline-home--phone--1.webp)·[72](student-screens-2026-12-07/72-offline-submit-blocked--phone--1.webp): 화면 전체가 흐려지고 '확인이 필요합니다' 대화상자가 뜹니다. '확인'을 눌러야만 계속할 수 있어, 연결이 자주 끊기는 교실에서는 반복해서 막힙니다. 후보: 화면 위쪽 띠(지금 '오류 상태'에서 쓰는 노란 띠)처럼 방해하지 않는 안내로.

**M5. 큰 화면에서 내용이 좁게 몰리고 빈 곳이 큼**
- 1920 화면에서 로그인 카드는 가운데 좁은 칸([01](student-screens-2026-12-07/01-login--desktop--1.webp)), 설정 목록은 왼쪽 40%만([50](student-screens-2026-12-07/50-settings-hub--desktop--1.webp)), 게임·영상·탐구실은 작은 글자가 넓은 바탕에 흩어져 있습니다([45](student-screens-2026-12-07/45-game-entry--desktop--1.webp)). 반대로 시작 타일 판은 화면 전체를 채워 타일 하나가 매우 크고, 타일 이름(14px)은 왼쪽 위에 작게 붙어 있습니다([10](student-screens-2026-12-07/10-start-tiles--desktop--1.webp)).
- 학급 TV·전자칠판으로 띄우는 경우를 생각하면 큰 화면에서 글자와 내용 폭을 키우는 편이 좋습니다.

**M6. 작은 글자와 작은 터치 영역**
- 시작 판 '해야 할 과제가 10개 있어요' 11px(모든 기기), 고대비 모드 작은 타일 이름 11px, 주간 일정 휴대폰에서 14px 미만 글자 59개.
- 44px보다 작은 터치 영역: 탐구실·게임 머리의 글자 링크(높이 26px), 알림 설정 '홈으로'(42×22px), 로그인 '개인정보 안내'(높이 16px), 영상 활동 '영상 열기'(높이 20px), 화면 맞춤의 고대비 체크(높이 31px). 초등 저학년 손가락에는 작습니다.

**M7. 명암 대비 부족**
- 로그인 '로그인' 단추: 초록 바탕 흰 글씨 3.48:1 (16px 굵은 글씨 기준 4.5:1 필요).
- 로그아웃 확인 대화상자의 빨간 '로그아웃' 단추 3.01:1.
- 머리 경로의 '/' 구분자 3.42:1(장식이라 영향 작음).

### 낮음

**L1. 안내 문구가 어른·개발자 말투**
- 주간 일정: "저장되지 않은 날짜나 교시는 임의로 만들지 않습니다", "이번 주 저장된 일정 14개 · 과제 시작 7 · 과제 마감 5 · …"([40](student-screens-2026-12-07/40-calendar--phone--1.webp)). 수업·차시의 오프라인 용량 안내(50MB·150MB). 과제 단계 표시 '피드백·성찰', '비계 단계'. 일반 과제 이름 뒤 '[미완료]'(대괄호·파란 글씨).
- 후보: 초등학생 눈높이로 짧게("이번 주 할 일 7개").

**L2. 빈 상태 화면이 밋밋함**
- [빈 상태 80~88](student-screens-2026-12-07/_overview-phone.webp): 대부분 회색 한 줄("배정된 일반 과제가 없습니다.")입니다. 영상 활동 빈 화면은 단추가 하나도 없어 돌아갈 길이 없습니다([87](student-screens-2026-12-07/87-empty-video--phone--1.webp)). 후보: 그림 하나 + "선생님이 과제를 내면 여기에 보여요" + 시작으로 돌아가기 단추.

**L3. 로그인 오류 표시가 두 군데**
- [04](student-screens-2026-12-07/04-login-error--phone--1.webp): 입력칸이 빨갛게 바뀌고, 단추 아래 빨간 글씨, 그리고 브라우저 기본 말풍선(영어 'Please fill out this field')이 겹쳐 나올 수 있습니다.

**L4. 시작 판 가운데 '내 메뉴' 팝업이 타일 위에 겹침**
- [11](student-screens-2026-12-07/11-start-center-menu--laptop--1.webp): 이름·어두운 화면·로그아웃이 검은 상자로 '주간 일정' 타일 위에 뜹니다. 바깥을 눌러 닫는 것 외에 닫기 단추가 없습니다. 가운데 작은 초록 칸이 메뉴 단추라는 것도 알기 어렵습니다.

**L5. 고대비 모드 큰 숫자 잘림**
- [13](student-screens-2026-12-07/13-start-high-contrast--phone--1.webp): 과제 수 '10'이 상자 안에서 잘림으로 잡혔습니다(눈으로 보기엔 거의 문제 없음).

**참고(디자인 밖, 사람 판단 필요)**: 앱 목록의 '초6 진학 준비' 앱 설명에 이용 기간이 "초등학교 6학년 2학기 ~ 중학교 1학년 1학기"로 적혀 있습니다. 초등 전용 원칙과 맞는지 확인이 필요합니다.

## 4. 기기 크기별 차이

| 기기 | 좋은 점 | 문제 |
|---|---|---|
| 휴대폰 390×844 | 가로 스크롤 없음. 시작 판 9칸이 한 화면에 들어감. | 아래 단추 묶음 181px(H1). 큰 제목과 낱말 끊김(M2·M3). 과제 목록 6,700px. |
| 태블릿 768×1024 | 과제 풀이 아래 단추가 한 줄로 바뀌어 덜 가림. 시작 판 균형이 가장 좋음. | 타일 이름 글자(약 12~14px)가 큰 타일에 비해 작음. 참/거짓 단추가 아래 띠와 겹침. |
| 노트북 1280×800 | 안쪽 화면 카드 폭이 적당함. | 시작 판 타일 이름이 작고 타일 대부분이 빈 색면. |
| 큰 화면 1920×1080 | 모든 화면이 깨지지 않음. | 내용 폭·글자가 작아 빈 곳이 큼(M5). 설정 목록은 왼쪽에 몰림. |

## 5. 이번에 보지 못한 것

- 실제 게임 플레이: 합성 학급에 열린 게임이 없어 '게임 없음' 상태만 찍었습니다.
- 영상 재생: 합성 영상 주소(example.invalid)라 영상은 재생되지 않고 질문 칸까지만 확인했습니다.
- QR 입장 카드 화면(`lesson-entry.html`): 온라인판에서는 곧바로 로그인 화면(`essay.html`)으로 넘어가 별도 화면이 없습니다.
- 그림 비밀번호 설정 끝까지 진행, 도움 요청을 실제로 보낸 뒤의 화면(휴대폰에서는 아래 띠에 가려 클릭 실패), 푸시 알림 받기, 교사가 탐구 활동을 다음 단계로 넘긴 뒤 화면.
- 학생 첫 로그인 때의 시작 애니메이션(움직임 줄이기 설정으로 건너뜀).
- 숨은 주 메뉴(`#primary-nav`): 학생에게는 숨겨져 있고, 강제로 펼쳐도 보이는 내용이 없어 따로 싣지 않았습니다.

## 6. 나중에 고칠 때 주의할 점

- `학생용_프로그램/essay.css`·`essay.js`·`app-dialog.css`는 교사 화면도 씁니다. 학생만 바꾸려면 이미 학생 전용으로 범위가 나뉜 `student-metro.css`(`body[data-role="student"]`), `student-launch.css`(`body.student-launch`)에 규칙을 넣거나, 새 규칙에 `body[data-role="student"]`를 붙이세요.
- 탐구실(`inquiry.html`/`inquiry.css`)과 게임 입장(`game-entry.html`)은 교사용 페이지와 파일을 나눠 쓰는지 먼저 확인해야 합니다.

## 7. 화면 목록 (기능별)

숫자 링크는 화면 높이 단위로 나눠 찍은 순서입니다(1 = 맨 위).

| 번호 | 기능 | 화면 | 상태 | 휴대폰 | 태블릿 | 노트북 | 큰 화면 |
|---|---|---|---|---|---|---|---|
| 01 | 로그인 | 학생 로그인(숫자 접속 코드) | 기본 진입 | [1](student-screens-2026-12-07/01-login--phone--1.webp) | [1](student-screens-2026-12-07/01-login--tablet--1.webp) | [1](student-screens-2026-12-07/01-login--laptop--1.webp) | [1](student-screens-2026-12-07/01-login--desktop--1.webp) |
| 03 | 로그인 | 그림 비밀번호 로그인 펼침 | 대화상자형 | [1](student-screens-2026-12-07/03-login-picture--phone--1.webp) | [1](student-screens-2026-12-07/03-login-picture--tablet--1.webp) | [1](student-screens-2026-12-07/03-login-picture--laptop--1.webp) | [1](student-screens-2026-12-07/03-login-picture--desktop--1.webp) |
| 04 | 로그인 | 틀린 ID·코드 입력 후 오류 | 오류 상태 | [1](student-screens-2026-12-07/04-login-error--phone--1.webp) | [1](student-screens-2026-12-07/04-login-error--tablet--1.webp) | [1](student-screens-2026-12-07/04-login-error--laptop--1.webp) | [1](student-screens-2026-12-07/04-login-error--desktop--1.webp) |
| 07 | 로그인 | 기존 화면(index.html) 비로그인 | 예전 디자인 | [1](student-screens-2026-12-07/07-index-loggedout--phone--1.webp) | [1](student-screens-2026-12-07/07-index-loggedout--tablet--1.webp) | [1](student-screens-2026-12-07/07-index-loggedout--laptop--1.webp) | [1](student-screens-2026-12-07/07-index-loggedout--desktop--1.webp) |
| 09 | 로그인 | '어두운 화면' 누른 로그인 | 테마 | [1](student-screens-2026-12-07/09-login-dark--phone--1.webp) | [1](student-screens-2026-12-07/09-login-dark--tablet--1.webp) | [1](student-screens-2026-12-07/09-login-dark--laptop--1.webp) | [1](student-screens-2026-12-07/09-login-dark--desktop--1.webp) |
| 10 | 첫 화면 | 시작 타일 판 | 기본 | [1](student-screens-2026-12-07/10-start-tiles--phone--1.webp) | [1](student-screens-2026-12-07/10-start-tiles--tablet--1.webp) | [1](student-screens-2026-12-07/10-start-tiles--laptop--1.webp) | [1](student-screens-2026-12-07/10-start-tiles--desktop--1.webp) |
| 11 | 첫 화면 | 가운데 '내 메뉴' 펼침 | 팝업 | [1](student-screens-2026-12-07/11-start-center-menu--phone--1.webp) | [1](student-screens-2026-12-07/11-start-center-menu--tablet--1.webp) | [1](student-screens-2026-12-07/11-start-center-menu--laptop--1.webp) | [1](student-screens-2026-12-07/11-start-center-menu--desktop--1.webp) |
| 13 | 첫 화면 | 고대비 모드 시작 화면 | 접근성 | [1](student-screens-2026-12-07/13-start-high-contrast--phone--1.webp) [2](student-screens-2026-12-07/13-start-high-contrast--phone--2.webp) [3](student-screens-2026-12-07/13-start-high-contrast--phone--3.webp) | [1](student-screens-2026-12-07/13-start-high-contrast--tablet--1.webp) [2](student-screens-2026-12-07/13-start-high-contrast--tablet--2.webp) | [1](student-screens-2026-12-07/13-start-high-contrast--laptop--1.webp) [2](student-screens-2026-12-07/13-start-high-contrast--laptop--2.webp) | [1](student-screens-2026-12-07/13-start-high-contrast--desktop--1.webp) [2](student-screens-2026-12-07/13-start-high-contrast--desktop--2.webp) |
| 14 | 과제 | 글자 '아주 크게'+넓은 줄 간격 | 접근성 | [1](student-screens-2026-12-07/14-home-large-font--phone--1.webp) [2](student-screens-2026-12-07/14-home-large-font--phone--2.webp) [3](student-screens-2026-12-07/14-home-large-font--phone--3.webp) [4](student-screens-2026-12-07/14-home-large-font--phone--4.webp) | [1](student-screens-2026-12-07/14-home-large-font--tablet--1.webp) [2](student-screens-2026-12-07/14-home-large-font--tablet--2.webp) [3](student-screens-2026-12-07/14-home-large-font--tablet--3.webp) [4](student-screens-2026-12-07/14-home-large-font--tablet--4.webp) | [1](student-screens-2026-12-07/14-home-large-font--laptop--1.webp) [2](student-screens-2026-12-07/14-home-large-font--laptop--2.webp) [3](student-screens-2026-12-07/14-home-large-font--laptop--3.webp) [4](student-screens-2026-12-07/14-home-large-font--laptop--4.webp) | [1](student-screens-2026-12-07/14-home-large-font--desktop--1.webp) [2](student-screens-2026-12-07/14-home-large-font--desktop--2.webp) [3](student-screens-2026-12-07/14-home-large-font--desktop--3.webp) [4](student-screens-2026-12-07/14-home-large-font--desktop--4.webp) |
| 15 | 첫 화면 | 어두운 화면 시작 판 | 테마 | [1](student-screens-2026-12-07/15-start-dark--phone--1.webp) | [1](student-screens-2026-12-07/15-start-dark--tablet--1.webp) | [1](student-screens-2026-12-07/15-start-dark--laptop--1.webp) | [1](student-screens-2026-12-07/15-start-dark--desktop--1.webp) |
| 16 | 과제 | 어두운 화면 과제 목록 | 테마 | [1](student-screens-2026-12-07/16-home-dark--phone--1.webp) [2](student-screens-2026-12-07/16-home-dark--phone--2.webp) [3](student-screens-2026-12-07/16-home-dark--phone--3.webp) [4](student-screens-2026-12-07/16-home-dark--phone--4.webp) | [1](student-screens-2026-12-07/16-home-dark--tablet--1.webp) [2](student-screens-2026-12-07/16-home-dark--tablet--2.webp) [3](student-screens-2026-12-07/16-home-dark--tablet--3.webp) [4](student-screens-2026-12-07/16-home-dark--tablet--4.webp) | [1](student-screens-2026-12-07/16-home-dark--laptop--1.webp) [2](student-screens-2026-12-07/16-home-dark--laptop--2.webp) [3](student-screens-2026-12-07/16-home-dark--laptop--3.webp) [4](student-screens-2026-12-07/16-home-dark--laptop--4.webp) | [1](student-screens-2026-12-07/16-home-dark--desktop--1.webp) [2](student-screens-2026-12-07/16-home-dark--desktop--2.webp) [3](student-screens-2026-12-07/16-home-dark--desktop--3.webp) [4](student-screens-2026-12-07/16-home-dark--desktop--4.webp) |
| 17 | 과제 | 어두운 화면 과제 풀이 | 테마 | [1](student-screens-2026-12-07/17-assign-dark--phone--1.webp) [2](student-screens-2026-12-07/17-assign-dark--phone--2.webp) [3](student-screens-2026-12-07/17-assign-dark--phone--3.webp) [4](student-screens-2026-12-07/17-assign-dark--phone--4.webp) | [1](student-screens-2026-12-07/17-assign-dark--tablet--1.webp) [2](student-screens-2026-12-07/17-assign-dark--tablet--2.webp) [3](student-screens-2026-12-07/17-assign-dark--tablet--3.webp) | [1](student-screens-2026-12-07/17-assign-dark--laptop--1.webp) [2](student-screens-2026-12-07/17-assign-dark--laptop--2.webp) [3](student-screens-2026-12-07/17-assign-dark--laptop--3.webp) | [1](student-screens-2026-12-07/17-assign-dark--desktop--1.webp) [2](student-screens-2026-12-07/17-assign-dark--desktop--2.webp) [3](student-screens-2026-12-07/17-assign-dark--desktop--3.webp) |
| 18 | 설정 | 어두운 화면 설정 목록 | 테마 | [1](student-screens-2026-12-07/18-settings-hub-dark--phone--1.webp) [2](student-screens-2026-12-07/18-settings-hub-dark--phone--2.webp) [3](student-screens-2026-12-07/18-settings-hub-dark--phone--3.webp) | [1](student-screens-2026-12-07/18-settings-hub-dark--tablet--1.webp) [2](student-screens-2026-12-07/18-settings-hub-dark--tablet--2.webp) | [1](student-screens-2026-12-07/18-settings-hub-dark--laptop--1.webp) [2](student-screens-2026-12-07/18-settings-hub-dark--laptop--2.webp) | [1](student-screens-2026-12-07/18-settings-hub-dark--desktop--1.webp) [2](student-screens-2026-12-07/18-settings-hub-dark--desktop--2.webp) |
| 20 | 과제 | 과제 목록(할 일 10개) | 기본 | [1](student-screens-2026-12-07/20-home-assignments--phone--1.webp) [2](student-screens-2026-12-07/20-home-assignments--phone--2.webp) [3](student-screens-2026-12-07/20-home-assignments--phone--3.webp) [4](student-screens-2026-12-07/20-home-assignments--phone--4.webp) | [1](student-screens-2026-12-07/20-home-assignments--tablet--1.webp) [2](student-screens-2026-12-07/20-home-assignments--tablet--2.webp) [3](student-screens-2026-12-07/20-home-assignments--tablet--3.webp) [4](student-screens-2026-12-07/20-home-assignments--tablet--4.webp) | [1](student-screens-2026-12-07/20-home-assignments--laptop--1.webp) [2](student-screens-2026-12-07/20-home-assignments--laptop--2.webp) [3](student-screens-2026-12-07/20-home-assignments--laptop--3.webp) [4](student-screens-2026-12-07/20-home-assignments--laptop--4.webp) | [1](student-screens-2026-12-07/20-home-assignments--desktop--1.webp) [2](student-screens-2026-12-07/20-home-assignments--desktop--2.webp) [3](student-screens-2026-12-07/20-home-assignments--desktop--3.webp) [4](student-screens-2026-12-07/20-home-assignments--desktop--4.webp) |
| 21 | 과제 | 서술형 — 채점·공개된 결과 보기 | 결과 | [1](student-screens-2026-12-07/21-assign-essay-result--phone--1.webp) [2](student-screens-2026-12-07/21-assign-essay-result--phone--2.webp) [3](student-screens-2026-12-07/21-assign-essay-result--phone--3.webp) [4](student-screens-2026-12-07/21-assign-essay-result--phone--4.webp) | [1](student-screens-2026-12-07/21-assign-essay-result--tablet--1.webp) [2](student-screens-2026-12-07/21-assign-essay-result--tablet--2.webp) [3](student-screens-2026-12-07/21-assign-essay-result--tablet--3.webp) [4](student-screens-2026-12-07/21-assign-essay-result--tablet--4.webp) | [1](student-screens-2026-12-07/21-assign-essay-result--laptop--1.webp) [2](student-screens-2026-12-07/21-assign-essay-result--laptop--2.webp) [3](student-screens-2026-12-07/21-assign-essay-result--laptop--3.webp) [4](student-screens-2026-12-07/21-assign-essay-result--laptop--4.webp) | [1](student-screens-2026-12-07/21-assign-essay-result--desktop--1.webp) [2](student-screens-2026-12-07/21-assign-essay-result--desktop--2.webp) [3](student-screens-2026-12-07/21-assign-essay-result--desktop--3.webp) [4](student-screens-2026-12-07/21-assign-essay-result--desktop--4.webp) |
| 22 | 과제 | 참/거짓 풀이 | 풀이 | [1](student-screens-2026-12-07/22-assign-true-false--phone--1.webp) [2](student-screens-2026-12-07/22-assign-true-false--phone--2.webp) [3](student-screens-2026-12-07/22-assign-true-false--phone--3.webp) [4](student-screens-2026-12-07/22-assign-true-false--phone--4.webp) | [1](student-screens-2026-12-07/22-assign-true-false--tablet--1.webp) [2](student-screens-2026-12-07/22-assign-true-false--tablet--2.webp) [3](student-screens-2026-12-07/22-assign-true-false--tablet--3.webp) | [1](student-screens-2026-12-07/22-assign-true-false--laptop--1.webp) [2](student-screens-2026-12-07/22-assign-true-false--laptop--2.webp) [3](student-screens-2026-12-07/22-assign-true-false--laptop--3.webp) | [1](student-screens-2026-12-07/22-assign-true-false--desktop--1.webp) [2](student-screens-2026-12-07/22-assign-true-false--desktop--2.webp) [3](student-screens-2026-12-07/22-assign-true-false--desktop--3.webp) |
| 23 | 과제 | 선택형 풀이 | 풀이 | [1](student-screens-2026-12-07/23-assign-multiple-choice--phone--1.webp) [2](student-screens-2026-12-07/23-assign-multiple-choice--phone--2.webp) [3](student-screens-2026-12-07/23-assign-multiple-choice--phone--3.webp) [4](student-screens-2026-12-07/23-assign-multiple-choice--phone--4.webp) | [1](student-screens-2026-12-07/23-assign-multiple-choice--tablet--1.webp) [2](student-screens-2026-12-07/23-assign-multiple-choice--tablet--2.webp) [3](student-screens-2026-12-07/23-assign-multiple-choice--tablet--3.webp) | [1](student-screens-2026-12-07/23-assign-multiple-choice--laptop--1.webp) [2](student-screens-2026-12-07/23-assign-multiple-choice--laptop--2.webp) [3](student-screens-2026-12-07/23-assign-multiple-choice--laptop--3.webp) | [1](student-screens-2026-12-07/23-assign-multiple-choice--desktop--1.webp) [2](student-screens-2026-12-07/23-assign-multiple-choice--desktop--2.webp) [3](student-screens-2026-12-07/23-assign-multiple-choice--desktop--3.webp) |
| 24 | 과제 | 선 잇기 풀이 | 풀이 | [1](student-screens-2026-12-07/24-assign-matching--phone--1.webp) [2](student-screens-2026-12-07/24-assign-matching--phone--2.webp) [3](student-screens-2026-12-07/24-assign-matching--phone--3.webp) [4](student-screens-2026-12-07/24-assign-matching--phone--4.webp) | [1](student-screens-2026-12-07/24-assign-matching--tablet--1.webp) [2](student-screens-2026-12-07/24-assign-matching--tablet--2.webp) [3](student-screens-2026-12-07/24-assign-matching--tablet--3.webp) | [1](student-screens-2026-12-07/24-assign-matching--laptop--1.webp) [2](student-screens-2026-12-07/24-assign-matching--laptop--2.webp) [3](student-screens-2026-12-07/24-assign-matching--laptop--3.webp) | [1](student-screens-2026-12-07/24-assign-matching--desktop--1.webp) [2](student-screens-2026-12-07/24-assign-matching--desktop--2.webp) [3](student-screens-2026-12-07/24-assign-matching--desktop--3.webp) |
| 25 | 과제 | 순서 맞추기 풀이 | 풀이 | [1](student-screens-2026-12-07/25-assign-ordering--phone--1.webp) [2](student-screens-2026-12-07/25-assign-ordering--phone--2.webp) [3](student-screens-2026-12-07/25-assign-ordering--phone--3.webp) [4](student-screens-2026-12-07/25-assign-ordering--phone--4.webp) | [1](student-screens-2026-12-07/25-assign-ordering--tablet--1.webp) [2](student-screens-2026-12-07/25-assign-ordering--tablet--2.webp) [3](student-screens-2026-12-07/25-assign-ordering--tablet--3.webp) | [1](student-screens-2026-12-07/25-assign-ordering--laptop--1.webp) [2](student-screens-2026-12-07/25-assign-ordering--laptop--2.webp) [3](student-screens-2026-12-07/25-assign-ordering--laptop--3.webp) [4](student-screens-2026-12-07/25-assign-ordering--laptop--4.webp) | [1](student-screens-2026-12-07/25-assign-ordering--desktop--1.webp) [2](student-screens-2026-12-07/25-assign-ordering--desktop--2.webp) [3](student-screens-2026-12-07/25-assign-ordering--desktop--3.webp) |
| 26 | 과제 | 단답형 풀이 | 풀이 | [1](student-screens-2026-12-07/26-assign-short-answer--phone--1.webp) [2](student-screens-2026-12-07/26-assign-short-answer--phone--2.webp) [3](student-screens-2026-12-07/26-assign-short-answer--phone--3.webp) | [1](student-screens-2026-12-07/26-assign-short-answer--tablet--1.webp) [2](student-screens-2026-12-07/26-assign-short-answer--tablet--2.webp) [3](student-screens-2026-12-07/26-assign-short-answer--tablet--3.webp) | [1](student-screens-2026-12-07/26-assign-short-answer--laptop--1.webp) [2](student-screens-2026-12-07/26-assign-short-answer--laptop--2.webp) [3](student-screens-2026-12-07/26-assign-short-answer--laptop--3.webp) | [1](student-screens-2026-12-07/26-assign-short-answer--desktop--1.webp) [2](student-screens-2026-12-07/26-assign-short-answer--desktop--2.webp) [3](student-screens-2026-12-07/26-assign-short-answer--desktop--3.webp) |
| 27 | 과제 | 빈칸 채우기 풀이 | 풀이 | [1](student-screens-2026-12-07/27-assign-fill-blank--phone--1.webp) [2](student-screens-2026-12-07/27-assign-fill-blank--phone--2.webp) [3](student-screens-2026-12-07/27-assign-fill-blank--phone--3.webp) | [1](student-screens-2026-12-07/27-assign-fill-blank--tablet--1.webp) [2](student-screens-2026-12-07/27-assign-fill-blank--tablet--2.webp) [3](student-screens-2026-12-07/27-assign-fill-blank--tablet--3.webp) | [1](student-screens-2026-12-07/27-assign-fill-blank--laptop--1.webp) [2](student-screens-2026-12-07/27-assign-fill-blank--laptop--2.webp) [3](student-screens-2026-12-07/27-assign-fill-blank--laptop--3.webp) | [1](student-screens-2026-12-07/27-assign-fill-blank--desktop--1.webp) [2](student-screens-2026-12-07/27-assign-fill-blank--desktop--2.webp) [3](student-screens-2026-12-07/27-assign-fill-blank--desktop--3.webp) |
| 28 | 과제 | 긴 제목 서술형 | 경계 상황 | [1](student-screens-2026-12-07/28-assign-long-title--phone--1.webp) [2](student-screens-2026-12-07/28-assign-long-title--phone--2.webp) [3](student-screens-2026-12-07/28-assign-long-title--phone--3.webp) [4](student-screens-2026-12-07/28-assign-long-title--phone--4.webp) | [1](student-screens-2026-12-07/28-assign-long-title--tablet--1.webp) [2](student-screens-2026-12-07/28-assign-long-title--tablet--2.webp) [3](student-screens-2026-12-07/28-assign-long-title--tablet--3.webp) | [1](student-screens-2026-12-07/28-assign-long-title--laptop--1.webp) [2](student-screens-2026-12-07/28-assign-long-title--laptop--2.webp) [3](student-screens-2026-12-07/28-assign-long-title--laptop--3.webp) [4](student-screens-2026-12-07/28-assign-long-title--laptop--4.webp) | [1](student-screens-2026-12-07/28-assign-long-title--desktop--1.webp) [2](student-screens-2026-12-07/28-assign-long-title--desktop--2.webp) [3](student-screens-2026-12-07/28-assign-long-title--desktop--3.webp) |
| 29 | 과제 | 힌트·글쓰기 도움 모두 펼침 | 펼침 | [1](student-screens-2026-12-07/29-assign-help-scaffold-open--phone--1.webp) [2](student-screens-2026-12-07/29-assign-help-scaffold-open--phone--2.webp) [3](student-screens-2026-12-07/29-assign-help-scaffold-open--phone--3.webp) [4](student-screens-2026-12-07/29-assign-help-scaffold-open--phone--4.webp) | [1](student-screens-2026-12-07/29-assign-help-scaffold-open--tablet--1.webp) [2](student-screens-2026-12-07/29-assign-help-scaffold-open--tablet--2.webp) [3](student-screens-2026-12-07/29-assign-help-scaffold-open--tablet--3.webp) | [1](student-screens-2026-12-07/29-assign-help-scaffold-open--laptop--1.webp) [2](student-screens-2026-12-07/29-assign-help-scaffold-open--laptop--2.webp) [3](student-screens-2026-12-07/29-assign-help-scaffold-open--laptop--3.webp) [4](student-screens-2026-12-07/29-assign-help-scaffold-open--laptop--4.webp) | [1](student-screens-2026-12-07/29-assign-help-scaffold-open--desktop--1.webp) [2](student-screens-2026-12-07/29-assign-help-scaffold-open--desktop--2.webp) [3](student-screens-2026-12-07/29-assign-help-scaffold-open--desktop--3.webp) |
| 30 | 과제 | 제출 확인 대화상자 | 대화상자 | [1](student-screens-2026-12-07/30-submit-confirm--phone--1.webp) [2](student-screens-2026-12-07/30-submit-confirm--phone--2.webp) [3](student-screens-2026-12-07/30-submit-confirm--phone--3.webp) | [1](student-screens-2026-12-07/30-submit-confirm--tablet--1.webp) [2](student-screens-2026-12-07/30-submit-confirm--tablet--2.webp) [3](student-screens-2026-12-07/30-submit-confirm--tablet--3.webp) | [1](student-screens-2026-12-07/30-submit-confirm--laptop--1.webp) [2](student-screens-2026-12-07/30-submit-confirm--laptop--2.webp) [3](student-screens-2026-12-07/30-submit-confirm--laptop--3.webp) | [1](student-screens-2026-12-07/30-submit-confirm--desktop--1.webp) [2](student-screens-2026-12-07/30-submit-confirm--desktop--2.webp) [3](student-screens-2026-12-07/30-submit-confirm--desktop--3.webp) |
| 31 | 과제 | 제출 완료 직후 | 완료 상태 | [1](student-screens-2026-12-07/31-submit-done--phone--1.webp) [2](student-screens-2026-12-07/31-submit-done--phone--2.webp) [3](student-screens-2026-12-07/31-submit-done--phone--3.webp) | [1](student-screens-2026-12-07/31-submit-done--tablet--1.webp) [2](student-screens-2026-12-07/31-submit-done--tablet--2.webp) [3](student-screens-2026-12-07/31-submit-done--tablet--3.webp) | [1](student-screens-2026-12-07/31-submit-done--laptop--1.webp) [2](student-screens-2026-12-07/31-submit-done--laptop--2.webp) [3](student-screens-2026-12-07/31-submit-done--laptop--3.webp) | [1](student-screens-2026-12-07/31-submit-done--desktop--1.webp) [2](student-screens-2026-12-07/31-submit-done--desktop--2.webp) [3](student-screens-2026-12-07/31-submit-done--desktop--3.webp) |
| 32 | 과제 | 일반 과제(할 일) 화면 | 기본 | [1](student-screens-2026-12-07/32-general-task-open--phone--1.webp) [2](student-screens-2026-12-07/32-general-task-open--phone--2.webp) | [1](student-screens-2026-12-07/32-general-task-open--tablet--1.webp) [2](student-screens-2026-12-07/32-general-task-open--tablet--2.webp) | [1](student-screens-2026-12-07/32-general-task-open--laptop--1.webp) [2](student-screens-2026-12-07/32-general-task-open--laptop--2.webp) | [1](student-screens-2026-12-07/32-general-task-open--desktop--1.webp) [2](student-screens-2026-12-07/32-general-task-open--desktop--2.webp) |
| 40 | 주간 일정 | 주간 일정 달력 | 기본 | [1](student-screens-2026-12-07/40-calendar--phone--1.webp) [2](student-screens-2026-12-07/40-calendar--phone--2.webp) [3](student-screens-2026-12-07/40-calendar--phone--3.webp) [4](student-screens-2026-12-07/40-calendar--phone--4.webp) | [1](student-screens-2026-12-07/40-calendar--tablet--1.webp) [2](student-screens-2026-12-07/40-calendar--tablet--2.webp) [3](student-screens-2026-12-07/40-calendar--tablet--3.webp) | [1](student-screens-2026-12-07/40-calendar--laptop--1.webp) [2](student-screens-2026-12-07/40-calendar--laptop--2.webp) [3](student-screens-2026-12-07/40-calendar--laptop--3.webp) | [1](student-screens-2026-12-07/40-calendar--desktop--1.webp) [2](student-screens-2026-12-07/40-calendar--desktop--2.webp) |
| 41 | 수업·차시 | 수업 목록 | 기본 | [1](student-screens-2026-12-07/41-courses--phone--1.webp) [2](student-screens-2026-12-07/41-courses--phone--2.webp) [3](student-screens-2026-12-07/41-courses--phone--3.webp) | [1](student-screens-2026-12-07/41-courses--tablet--1.webp) [2](student-screens-2026-12-07/41-courses--tablet--2.webp) | [1](student-screens-2026-12-07/41-courses--laptop--1.webp) [2](student-screens-2026-12-07/41-courses--laptop--2.webp) [3](student-screens-2026-12-07/41-courses--laptop--3.webp) | [1](student-screens-2026-12-07/41-courses--desktop--1.webp) [2](student-screens-2026-12-07/41-courses--desktop--2.webp) |
| 42 | 수업·차시 | 차시 펼침→문항 열기 | 안쪽 | [1](student-screens-2026-12-07/42-courses-expanded--phone--1.webp) [2](student-screens-2026-12-07/42-courses-expanded--phone--2.webp) [3](student-screens-2026-12-07/42-courses-expanded--phone--3.webp) [4](student-screens-2026-12-07/42-courses-expanded--phone--4.webp) | [1](student-screens-2026-12-07/42-courses-expanded--tablet--1.webp) [2](student-screens-2026-12-07/42-courses-expanded--tablet--2.webp) [3](student-screens-2026-12-07/42-courses-expanded--tablet--3.webp) | [1](student-screens-2026-12-07/42-courses-expanded--laptop--1.webp) [2](student-screens-2026-12-07/42-courses-expanded--laptop--2.webp) [3](student-screens-2026-12-07/42-courses-expanded--laptop--3.webp) | [1](student-screens-2026-12-07/42-courses-expanded--desktop--1.webp) [2](student-screens-2026-12-07/42-courses-expanded--desktop--2.webp) [3](student-screens-2026-12-07/42-courses-expanded--desktop--3.webp) |
| 43 | 영상 질문 | 영상 활동 목록 | 기본 | [1](student-screens-2026-12-07/43-video-activity--phone--1.webp) | [1](student-screens-2026-12-07/43-video-activity--tablet--1.webp) | [1](student-screens-2026-12-07/43-video-activity--laptop--1.webp) | [1](student-screens-2026-12-07/43-video-activity--desktop--1.webp) |
| 44 | 영상 질문 | 영상 활동 열기(질문 2개) | 안쪽 | [1](student-screens-2026-12-07/44-video-activity-open--phone--1.webp) [2](student-screens-2026-12-07/44-video-activity-open--phone--2.webp) | [1](student-screens-2026-12-07/44-video-activity-open--tablet--1.webp) | [1](student-screens-2026-12-07/44-video-activity-open--laptop--1.webp) [2](student-screens-2026-12-07/44-video-activity-open--laptop--2.webp) | [1](student-screens-2026-12-07/44-video-activity-open--desktop--1.webp) |
| 45 | 게임 | 학급 게임 참여(열린 게임 없음) | 빈 상태 | [1](student-screens-2026-12-07/45-game-entry--phone--1.webp) | [1](student-screens-2026-12-07/45-game-entry--tablet--1.webp) | [1](student-screens-2026-12-07/45-game-entry--laptop--1.webp) | [1](student-screens-2026-12-07/45-game-entry--desktop--1.webp) |
| 46 | 할 일·알림장 | 내 할 일·알림장 | 기본 | [1](student-screens-2026-12-07/46-tasks-notices--phone--1.webp) [2](student-screens-2026-12-07/46-tasks-notices--phone--2.webp) | [1](student-screens-2026-12-07/46-tasks-notices--tablet--1.webp) [2](student-screens-2026-12-07/46-tasks-notices--tablet--2.webp) | [1](student-screens-2026-12-07/46-tasks-notices--laptop--1.webp) [2](student-screens-2026-12-07/46-tasks-notices--laptop--2.webp) | [1](student-screens-2026-12-07/46-tasks-notices--desktop--1.webp) [2](student-screens-2026-12-07/46-tasks-notices--desktop--2.webp) |
| 47 | 탐구실 | 함께 탐구실 입장(코드 입력) | 기본 | [1](student-screens-2026-12-07/47-inquiry--phone--1.webp) | [1](student-screens-2026-12-07/47-inquiry--tablet--1.webp) | [1](student-screens-2026-12-07/47-inquiry--laptop--1.webp) | [1](student-screens-2026-12-07/47-inquiry--desktop--1.webp) |
| 48 | 탐구실 | 탐구 활동 안(모둠·단계) | 안쪽 | [1](student-screens-2026-12-07/48-inquiry-activity--phone--1.webp) [2](student-screens-2026-12-07/48-inquiry-activity--phone--2.webp) [3](student-screens-2026-12-07/48-inquiry-activity--phone--3.webp) | [1](student-screens-2026-12-07/48-inquiry-activity--tablet--1.webp) [2](student-screens-2026-12-07/48-inquiry-activity--tablet--2.webp) | [1](student-screens-2026-12-07/48-inquiry-activity--laptop--1.webp) [2](student-screens-2026-12-07/48-inquiry-activity--laptop--2.webp) | [1](student-screens-2026-12-07/48-inquiry-activity--desktop--1.webp) [2](student-screens-2026-12-07/48-inquiry-activity--desktop--2.webp) |
| 49 | 포트폴리오 | 내 성장 포트폴리오 | 기본 | [1](student-screens-2026-12-07/49-portfolio--phone--1.webp) [2](student-screens-2026-12-07/49-portfolio--phone--2.webp) | [1](student-screens-2026-12-07/49-portfolio--tablet--1.webp) | [1](student-screens-2026-12-07/49-portfolio--laptop--1.webp) [2](student-screens-2026-12-07/49-portfolio--laptop--2.webp) | [1](student-screens-2026-12-07/49-portfolio--desktop--1.webp) |
| 50 | 설정 | '설정' 타일 목록(14개) | 기본 | [1](student-screens-2026-12-07/50-settings-hub--phone--1.webp) [2](student-screens-2026-12-07/50-settings-hub--phone--2.webp) [3](student-screens-2026-12-07/50-settings-hub--phone--3.webp) | [1](student-screens-2026-12-07/50-settings-hub--tablet--1.webp) [2](student-screens-2026-12-07/50-settings-hub--tablet--2.webp) | [1](student-screens-2026-12-07/50-settings-hub--laptop--1.webp) [2](student-screens-2026-12-07/50-settings-hub--laptop--2.webp) | [1](student-screens-2026-12-07/50-settings-hub--desktop--1.webp) [2](student-screens-2026-12-07/50-settings-hub--desktop--2.webp) |
| 51 | 설정 | 기존 학급·게임 화면 | 예전 디자인 | [1](student-screens-2026-12-07/51-settings-old-screen--phone--1.webp) | [1](student-screens-2026-12-07/51-settings-old-screen--tablet--1.webp) | [1](student-screens-2026-12-07/51-settings-old-screen--laptop--1.webp) | [1](student-screens-2026-12-07/51-settings-old-screen--desktop--1.webp) |
| 52 | 설정 | 마음 체크인 | 기본 | [1](student-screens-2026-12-07/52-settings-checkin--phone--1.webp) [2](student-screens-2026-12-07/52-settings-checkin--phone--2.webp) [3](student-screens-2026-12-07/52-settings-checkin--phone--3.webp) | [1](student-screens-2026-12-07/52-settings-checkin--tablet--1.webp) [2](student-screens-2026-12-07/52-settings-checkin--tablet--2.webp) | [1](student-screens-2026-12-07/52-settings-checkin--laptop--1.webp) [2](student-screens-2026-12-07/52-settings-checkin--laptop--2.webp) | [1](student-screens-2026-12-07/52-settings-checkin--desktop--1.webp) [2](student-screens-2026-12-07/52-settings-checkin--desktop--2.webp) |
| 53 | 설정 | 내 자리 | 빈 상태 | [1](student-screens-2026-12-07/53-settings-seat--phone--1.webp) [2](student-screens-2026-12-07/53-settings-seat--phone--2.webp) | [1](student-screens-2026-12-07/53-settings-seat--tablet--1.webp) | [1](student-screens-2026-12-07/53-settings-seat--laptop--1.webp) | [1](student-screens-2026-12-07/53-settings-seat--desktop--1.webp) |
| 54 | 설정 | 내 포인트 | 빈 상태 | [1](student-screens-2026-12-07/54-settings-points--phone--1.webp) [2](student-screens-2026-12-07/54-settings-points--phone--2.webp) | [1](student-screens-2026-12-07/54-settings-points--tablet--1.webp) | [1](student-screens-2026-12-07/54-settings-points--laptop--1.webp) [2](student-screens-2026-12-07/54-settings-points--laptop--2.webp) | [1](student-screens-2026-12-07/54-settings-points--desktop--1.webp) |
| 55 | 설정 | 개인정보 안내·내 요청 | 기본 | [1](student-screens-2026-12-07/55-settings-privacy--phone--1.webp) [2](student-screens-2026-12-07/55-settings-privacy--phone--2.webp) [3](student-screens-2026-12-07/55-settings-privacy--phone--3.webp) | [1](student-screens-2026-12-07/55-settings-privacy--tablet--1.webp) [2](student-screens-2026-12-07/55-settings-privacy--tablet--2.webp) | [1](student-screens-2026-12-07/55-settings-privacy--laptop--1.webp) [2](student-screens-2026-12-07/55-settings-privacy--laptop--2.webp) | [1](student-screens-2026-12-07/55-settings-privacy--desktop--1.webp) [2](student-screens-2026-12-07/55-settings-privacy--desktop--2.webp) |
| 56 | 설정 | 알림 설정(별도 페이지) | 기본 | [1](student-screens-2026-12-07/56-settings-notifications--phone--1.webp) [2](student-screens-2026-12-07/56-settings-notifications--phone--2.webp) | [1](student-screens-2026-12-07/56-settings-notifications--tablet--1.webp) | [1](student-screens-2026-12-07/56-settings-notifications--laptop--1.webp) [2](student-screens-2026-12-07/56-settings-notifications--laptop--2.webp) | [1](student-screens-2026-12-07/56-settings-notifications--desktop--1.webp) |
| 57 | 설정 | 그림 비밀번호 설정 | 기본 | [1](student-screens-2026-12-07/57-settings-picture--phone--1.webp) [2](student-screens-2026-12-07/57-settings-picture--phone--2.webp) | [1](student-screens-2026-12-07/57-settings-picture--tablet--1.webp) [2](student-screens-2026-12-07/57-settings-picture--tablet--2.webp) | [1](student-screens-2026-12-07/57-settings-picture--laptop--1.webp) [2](student-screens-2026-12-07/57-settings-picture--laptop--2.webp) | [1](student-screens-2026-12-07/57-settings-picture--desktop--1.webp) |
| 58 | 설정 | 화면 맞춤·접근성 설정 | 기본 | [1](student-screens-2026-12-07/58-settings-view--phone--1.webp) [2](student-screens-2026-12-07/58-settings-view--phone--2.webp) | [1](student-screens-2026-12-07/58-settings-view--tablet--1.webp) | [1](student-screens-2026-12-07/58-settings-view--laptop--1.webp) | [1](student-screens-2026-12-07/58-settings-view--desktop--1.webp) |
| 59 | 과제 | 수업 중 도움 요청 보내기 | 안쪽 | [1](student-screens-2026-12-07/59-help-request-widget--phone--1.webp) [2](student-screens-2026-12-07/59-help-request-widget--phone--2.webp) [3](student-screens-2026-12-07/59-help-request-widget--phone--3.webp) [4](student-screens-2026-12-07/59-help-request-widget--phone--4.webp) | [1](student-screens-2026-12-07/59-help-request-widget--tablet--1.webp) [2](student-screens-2026-12-07/59-help-request-widget--tablet--2.webp) [3](student-screens-2026-12-07/59-help-request-widget--tablet--3.webp) [4](student-screens-2026-12-07/59-help-request-widget--tablet--4.webp) | [1](student-screens-2026-12-07/59-help-request-widget--laptop--1.webp) [2](student-screens-2026-12-07/59-help-request-widget--laptop--2.webp) [3](student-screens-2026-12-07/59-help-request-widget--laptop--3.webp) [4](student-screens-2026-12-07/59-help-request-widget--laptop--4.webp) | [1](student-screens-2026-12-07/59-help-request-widget--desktop--1.webp) [2](student-screens-2026-12-07/59-help-request-widget--desktop--2.webp) [3](student-screens-2026-12-07/59-help-request-widget--desktop--3.webp) [4](student-screens-2026-12-07/59-help-request-widget--desktop--4.webp) |
| 60 | 공통 | 로그아웃 확인 대화상자 | 대화상자 | [1](student-screens-2026-12-07/60-logout-confirm--phone--1.webp) [2](student-screens-2026-12-07/60-logout-confirm--phone--2.webp) [3](student-screens-2026-12-07/60-logout-confirm--phone--3.webp) [4](student-screens-2026-12-07/60-logout-confirm--phone--4.webp) | [1](student-screens-2026-12-07/60-logout-confirm--tablet--1.webp) [2](student-screens-2026-12-07/60-logout-confirm--tablet--2.webp) [3](student-screens-2026-12-07/60-logout-confirm--tablet--3.webp) [4](student-screens-2026-12-07/60-logout-confirm--tablet--4.webp) | [1](student-screens-2026-12-07/60-logout-confirm--laptop--1.webp) [2](student-screens-2026-12-07/60-logout-confirm--laptop--2.webp) [3](student-screens-2026-12-07/60-logout-confirm--laptop--3.webp) [4](student-screens-2026-12-07/60-logout-confirm--laptop--4.webp) | [1](student-screens-2026-12-07/60-logout-confirm--desktop--1.webp) [2](student-screens-2026-12-07/60-logout-confirm--desktop--2.webp) [3](student-screens-2026-12-07/60-logout-confirm--desktop--3.webp) [4](student-screens-2026-12-07/60-logout-confirm--desktop--4.webp) |
| 62 | 설정 | 개인 배움 단계 | 빈 상태 | [1](student-screens-2026-12-07/62-settings-learning-stage--phone--1.webp) | [1](student-screens-2026-12-07/62-settings-learning-stage--tablet--1.webp) | [1](student-screens-2026-12-07/62-settings-learning-stage--laptop--1.webp) | [1](student-screens-2026-12-07/62-settings-learning-stage--desktop--1.webp) |
| 63 | 설정 | AI 튜터와 생각 나누기 | 빈 상태 | [1](student-screens-2026-12-07/63-settings-ai-tutor--phone--1.webp) | [1](student-screens-2026-12-07/63-settings-ai-tutor--tablet--1.webp) | [1](student-screens-2026-12-07/63-settings-ai-tutor--laptop--1.webp) | [1](student-screens-2026-12-07/63-settings-ai-tutor--desktop--1.webp) |
| 64 | 설정 | 인터랙티브 퀘스트 탐구 | 빈 상태 | [1](student-screens-2026-12-07/64-settings-quest--phone--1.webp) | [1](student-screens-2026-12-07/64-settings-quest--tablet--1.webp) | [1](student-screens-2026-12-07/64-settings-quest--laptop--1.webp) | [1](student-screens-2026-12-07/64-settings-quest--desktop--1.webp) |
| 65 | 설정 | 우리 반 작품 전시실 | 빈 상태 | [1](student-screens-2026-12-07/65-settings-gallery--phone--1.webp) [2](student-screens-2026-12-07/65-settings-gallery--phone--2.webp) | [1](student-screens-2026-12-07/65-settings-gallery--tablet--1.webp) | [1](student-screens-2026-12-07/65-settings-gallery--laptop--1.webp) [2](student-screens-2026-12-07/65-settings-gallery--laptop--2.webp) | [1](student-screens-2026-12-07/65-settings-gallery--desktop--1.webp) |
| 66 | 설정 | 지금 집중할 수업 활동 | 빈 상태 | [1](student-screens-2026-12-07/66-settings-focus--phone--1.webp) | [1](student-screens-2026-12-07/66-settings-focus--tablet--1.webp) | [1](student-screens-2026-12-07/66-settings-focus--laptop--1.webp) | [1](student-screens-2026-12-07/66-settings-focus--desktop--1.webp) |
| 67 | 설정 | 앱 목록(별도 페이지) | 기본 | [1](student-screens-2026-12-07/67-settings-apps--phone--1.webp) [2](student-screens-2026-12-07/67-settings-apps--phone--2.webp) | [1](student-screens-2026-12-07/67-settings-apps--tablet--1.webp) | [1](student-screens-2026-12-07/67-settings-apps--laptop--1.webp) [2](student-screens-2026-12-07/67-settings-apps--laptop--2.webp) | [1](student-screens-2026-12-07/67-settings-apps--desktop--1.webp) |
| 70 | 오프라인 | 연결 끊김 — 시작 판 | 오프라인 | [1](student-screens-2026-12-07/70-offline-start--phone--1.webp) | [1](student-screens-2026-12-07/70-offline-start--tablet--1.webp) | [1](student-screens-2026-12-07/70-offline-start--laptop--1.webp) | [1](student-screens-2026-12-07/70-offline-start--desktop--1.webp) |
| 71 | 오프라인 | 연결 끊김 — 과제 열기 | 오프라인 | [1](student-screens-2026-12-07/71-offline-home--phone--1.webp) [2](student-screens-2026-12-07/71-offline-home--phone--2.webp) [3](student-screens-2026-12-07/71-offline-home--phone--3.webp) [4](student-screens-2026-12-07/71-offline-home--phone--4.webp) | [1](student-screens-2026-12-07/71-offline-home--tablet--1.webp) [2](student-screens-2026-12-07/71-offline-home--tablet--2.webp) [3](student-screens-2026-12-07/71-offline-home--tablet--3.webp) [4](student-screens-2026-12-07/71-offline-home--tablet--4.webp) | [1](student-screens-2026-12-07/71-offline-home--laptop--1.webp) [2](student-screens-2026-12-07/71-offline-home--laptop--2.webp) [3](student-screens-2026-12-07/71-offline-home--laptop--3.webp) [4](student-screens-2026-12-07/71-offline-home--laptop--4.webp) | [1](student-screens-2026-12-07/71-offline-home--desktop--1.webp) [2](student-screens-2026-12-07/71-offline-home--desktop--2.webp) [3](student-screens-2026-12-07/71-offline-home--desktop--3.webp) [4](student-screens-2026-12-07/71-offline-home--desktop--4.webp) |
| 72 | 오프라인 | 연결 끊김 — 제출 시도 | 오프라인 | [1](student-screens-2026-12-07/72-offline-submit-blocked--phone--1.webp) [2](student-screens-2026-12-07/72-offline-submit-blocked--phone--2.webp) [3](student-screens-2026-12-07/72-offline-submit-blocked--phone--3.webp) [4](student-screens-2026-12-07/72-offline-submit-blocked--phone--4.webp) | [1](student-screens-2026-12-07/72-offline-submit-blocked--tablet--1.webp) [2](student-screens-2026-12-07/72-offline-submit-blocked--tablet--2.webp) [3](student-screens-2026-12-07/72-offline-submit-blocked--tablet--3.webp) [4](student-screens-2026-12-07/72-offline-submit-blocked--tablet--4.webp) | [1](student-screens-2026-12-07/72-offline-submit-blocked--laptop--1.webp) [2](student-screens-2026-12-07/72-offline-submit-blocked--laptop--2.webp) [3](student-screens-2026-12-07/72-offline-submit-blocked--laptop--3.webp) [4](student-screens-2026-12-07/72-offline-submit-blocked--laptop--4.webp) | [1](student-screens-2026-12-07/72-offline-submit-blocked--desktop--1.webp) [2](student-screens-2026-12-07/72-offline-submit-blocked--desktop--2.webp) [3](student-screens-2026-12-07/72-offline-submit-blocked--desktop--3.webp) [4](student-screens-2026-12-07/72-offline-submit-blocked--desktop--4.webp) |
| 73 | 오류 | 서버가 과제 목록에서 500 오류 | 오류 상태 | [1](student-screens-2026-12-07/73-api-error--phone--1.webp) | [1](student-screens-2026-12-07/73-api-error--tablet--1.webp) | [1](student-screens-2026-12-07/73-api-error--laptop--1.webp) | [1](student-screens-2026-12-07/73-api-error--desktop--1.webp) |
| 80 | 빈 상태 | 과제 없는 학생 — 시작 판 | 빈 상태 | [1](student-screens-2026-12-07/80-empty-start--phone--1.webp) | [1](student-screens-2026-12-07/80-empty-start--tablet--1.webp) | [1](student-screens-2026-12-07/80-empty-start--laptop--1.webp) | [1](student-screens-2026-12-07/80-empty-start--desktop--1.webp) |
| 81 | 빈 상태 | 과제 목록 비어 있음 | 빈 상태 | [1](student-screens-2026-12-07/81-empty-home--phone--1.webp) [2](student-screens-2026-12-07/81-empty-home--phone--2.webp) [3](student-screens-2026-12-07/81-empty-home--phone--3.webp) [4](student-screens-2026-12-07/81-empty-home--phone--4.webp) | [1](student-screens-2026-12-07/81-empty-home--tablet--1.webp) [2](student-screens-2026-12-07/81-empty-home--tablet--2.webp) [3](student-screens-2026-12-07/81-empty-home--tablet--3.webp) | [1](student-screens-2026-12-07/81-empty-home--laptop--1.webp) [2](student-screens-2026-12-07/81-empty-home--laptop--2.webp) [3](student-screens-2026-12-07/81-empty-home--laptop--3.webp) | [1](student-screens-2026-12-07/81-empty-home--desktop--1.webp) [2](student-screens-2026-12-07/81-empty-home--desktop--2.webp) |
| 82 | 빈 상태 | 주간 일정 비어 있음 | 빈 상태 | [1](student-screens-2026-12-07/82-empty-calendar--phone--1.webp) [2](student-screens-2026-12-07/82-empty-calendar--phone--2.webp) | [1](student-screens-2026-12-07/82-empty-calendar--tablet--1.webp) [2](student-screens-2026-12-07/82-empty-calendar--tablet--2.webp) | [1](student-screens-2026-12-07/82-empty-calendar--laptop--1.webp) [2](student-screens-2026-12-07/82-empty-calendar--laptop--2.webp) | [1](student-screens-2026-12-07/82-empty-calendar--desktop--1.webp) |
| 83 | 빈 상태 | 수업·차시 비어 있음 | 빈 상태 | [1](student-screens-2026-12-07/83-empty-courses--phone--1.webp) | [1](student-screens-2026-12-07/83-empty-courses--tablet--1.webp) | [1](student-screens-2026-12-07/83-empty-courses--laptop--1.webp) | [1](student-screens-2026-12-07/83-empty-courses--desktop--1.webp) |
| 84 | 빈 상태 | 할 일·알림장 비어 있음 | 빈 상태 | [1](student-screens-2026-12-07/84-empty-tasks--phone--1.webp) | [1](student-screens-2026-12-07/84-empty-tasks--tablet--1.webp) | [1](student-screens-2026-12-07/84-empty-tasks--laptop--1.webp) | [1](student-screens-2026-12-07/84-empty-tasks--desktop--1.webp) |
| 85 | 빈 상태 | 탐구실 비어 있음 | 빈 상태 | [1](student-screens-2026-12-07/85-empty-inquiry--phone--1.webp) | [1](student-screens-2026-12-07/85-empty-inquiry--tablet--1.webp) | [1](student-screens-2026-12-07/85-empty-inquiry--laptop--1.webp) | [1](student-screens-2026-12-07/85-empty-inquiry--desktop--1.webp) |
| 86 | 빈 상태 | 포트폴리오 비어 있음 | 빈 상태 | [1](student-screens-2026-12-07/86-empty-portfolio--phone--1.webp) | [1](student-screens-2026-12-07/86-empty-portfolio--tablet--1.webp) | [1](student-screens-2026-12-07/86-empty-portfolio--laptop--1.webp) | [1](student-screens-2026-12-07/86-empty-portfolio--desktop--1.webp) |
| 87 | 빈 상태 | 영상 활동 비어 있음 | 빈 상태 | [1](student-screens-2026-12-07/87-empty-video--phone--1.webp) | [1](student-screens-2026-12-07/87-empty-video--tablet--1.webp) | [1](student-screens-2026-12-07/87-empty-video--laptop--1.webp) | [1](student-screens-2026-12-07/87-empty-video--desktop--1.webp) |
| 88 | 빈 상태 | 게임 비어 있음 | 빈 상태 | [1](student-screens-2026-12-07/88-empty-game--phone--1.webp) | [1](student-screens-2026-12-07/88-empty-game--tablet--1.webp) | [1](student-screens-2026-12-07/88-empty-game--laptop--1.webp) | [1](student-screens-2026-12-07/88-empty-game--desktop--1.webp) |

## 부록: 화면별 자동 측정값

- '44px 미만 터치 영역'은 '작은 것/전체 누를 수 있는 것' 개수입니다. 줄 글 안 링크·입력칸 안 아이콘 단추도 포함됩니다.
- 21·30·31의 '가장 작은 글자 0'은 단계 표시 숫자를 의도적으로 숨긴 것(체크 표시로 대체)이라 문제가 아닙니다.

| 화면 | 기기 | 세로 길이(px) | 가로 스크롤 | 가장 작은 글자 | 14px 미만 글자 수 | 44px 미만 터치 영역 | 대비 부족 글자 |
|---|---|---:|:-:|---:|---:|---:|---:|
| 01-login | phone | 844 | 없음 | 12 | 5 | 3/11 | 1 |
| 01-login | tablet | 1024 | 없음 | 12 | 5 | 3/11 | 1 |
| 01-login | laptop | 800 | 없음 | 12 | 6 | 2/11 | 2 |
| 01-login | desktop | 1080 | 없음 | 12 | 6 | 2/11 | 2 |
| 03-login-picture | phone | 844 | 없음 | 12 | 4 | 2/27 | 1 |
| 03-login-picture | tablet | 1024 | 없음 | 12 | 4 | 2/27 | 1 |
| 03-login-picture | laptop | 800 | 없음 | 12 | 5 | 1/27 | 2 |
| 03-login-picture | desktop | 1080 | 없음 | 12 | 5 | 1/27 | 2 |
| 04-login-error | phone | 844 | 없음 | 12 | 6 | 3/11 | 2 |
| 04-login-error | tablet | 1024 | 없음 | 12 | 6 | 3/11 | 2 |
| 04-login-error | laptop | 800 | 없음 | 12 | 7 | 2/11 | 3 |
| 04-login-error | desktop | 1080 | 없음 | 12 | 7 | 2/11 | 3 |
| 07-index-loggedout | phone | 844 | 없음 | 10 | 18 | 15/21 | 5 |
| 07-index-loggedout | tablet | 1024 | 없음 | 10 | 17 | 9/21 | 4 |
| 07-index-loggedout | laptop | 800 | 없음 | 10 | 17 | 9/21 | 4 |
| 07-index-loggedout | desktop | 1080 | 없음 | 10 | 17 | 9/21 | 4 |
| 09-login-dark | phone | 844 | 없음 | 12 | 5 | 3/11 | 5 |
| 09-login-dark | tablet | 1024 | 없음 | 12 | 5 | 3/11 | 5 |
| 09-login-dark | laptop | 800 | 없음 | 12 | 6 | 2/11 | 6 |
| 09-login-dark | desktop | 1080 | 없음 | 12 | 6 | 2/11 | 6 |
| 10-start-tiles | phone | 844 | 없음 | 11 | 1 | 0/10 | 0 |
| 10-start-tiles | tablet | 1024 | 없음 | 11 | 1 | 0/10 | 0 |
| 10-start-tiles | laptop | 800 | 없음 | 13 | 1 | 0/10 | 0 |
| 10-start-tiles | desktop | 1080 | 없음 | 13 | 1 | 0/10 | 0 |
| 11-start-center-menu | phone | 844 | 없음 | 11 | 1 | 0/12 | 0 |
| 11-start-center-menu | tablet | 1024 | 없음 | 11 | 1 | 0/12 | 0 |
| 11-start-center-menu | laptop | 800 | 없음 | 13 | 1 | 0/12 | 0 |
| 11-start-center-menu | desktop | 1080 | 없음 | 13 | 1 | 0/12 | 0 |
| 13-start-high-contrast | phone | 2015 | 없음 | 11 | 15 | 0/25 | 0 |
| 13-start-high-contrast | tablet | 1166 | 없음 | 12 | 17 | 0/25 | 0 |
| 13-start-high-contrast | laptop | 1166 | 없음 | 12 | 17 | 0/25 | 0 |
| 13-start-high-contrast | desktop | 1166 | 없음 | 12 | 17 | 0/25 | 0 |
| 14-home-large-font | phone | 6722 | 없음 | 13 | 16 | 5/29 | 0 |
| 14-home-large-font | tablet | 6060 | 없음 | 13 | 16 | 5/29 | 0 |
| 14-home-large-font | laptop | 5925 | 없음 | 13 | 16 | 5/29 | 0 |
| 14-home-large-font | desktop | 5905 | 없음 | 13 | 16 | 5/29 | 0 |
| 15-start-dark | phone | 844 | 없음 | 11 | 1 | 0/10 | 0 |
| 15-start-dark | tablet | 1024 | 없음 | 11 | 1 | 0/10 | 0 |
| 15-start-dark | laptop | 800 | 없음 | 13 | 1 | 0/10 | 0 |
| 15-start-dark | desktop | 1080 | 없음 | 13 | 1 | 0/10 | 0 |
| 16-home-dark | phone | 6695 | 없음 | 13 | 17 | 5/29 | 0 |
| 16-home-dark | tablet | 6036 | 없음 | 12 | 19 | 5/29 | 0 |
| 16-home-dark | laptop | 5903 | 없음 | 12 | 19 | 5/29 | 0 |
| 16-home-dark | desktop | 5883 | 없음 | 12 | 19 | 5/29 | 0 |
| 17-assign-dark | phone | 2625 | 없음 | 12 | 6 | 0/14 | 0 |
| 17-assign-dark | tablet | 2343 | 없음 | 12 | 3 | 0/14 | 0 |
| 17-assign-dark | laptop | 2343 | 없음 | 12 | 3 | 0/14 | 0 |
| 17-assign-dark | desktop | 2343 | 없음 | 12 | 3 | 0/14 | 0 |
| 18-settings-hub-dark | phone | 1693 | 없음 | 13.44 | 1 | 0/18 | 0 |
| 18-settings-hub-dark | tablet | 1308 | 없음 | 12 | 3 | 0/18 | 0 |
| 18-settings-hub-dark | laptop | 1308 | 없음 | 12 | 3 | 0/18 | 0 |
| 18-settings-hub-dark | desktop | 1308 | 없음 | 12 | 3 | 0/18 | 0 |
| 20-home-assignments | phone | 6695 | 없음 | 13 | 17 | 5/29 | 0 |
| 20-home-assignments | tablet | 6036 | 없음 | 12 | 19 | 5/29 | 0 |
| 20-home-assignments | laptop | 5903 | 없음 | 12 | 19 | 5/29 | 0 |
| 20-home-assignments | desktop | 5883 | 없음 | 12 | 19 | 5/29 | 0 |
| 21-assign-essay-result | phone | 3648 | 없음 | 0 | 6 | 0/18 | 3 |
| 21-assign-essay-result | tablet | 3255 | 없음 | 12 | 3 | 0/18 | 0 |
| 21-assign-essay-result | laptop | 3134 | 없음 | 12 | 3 | 0/18 | 0 |
| 21-assign-essay-result | desktop | 3246 | 없음 | 12 | 3 | 0/18 | 0 |
| 22-assign-true-false | phone | 2570 | 없음 | 12 | 6 | 0/13 | 0 |
| 22-assign-true-false | tablet | 2212 | 없음 | 12 | 3 | 0/13 | 0 |
| 22-assign-true-false | laptop | 2212 | 없음 | 12 | 3 | 0/13 | 0 |
| 22-assign-true-false | desktop | 2212 | 없음 | 12 | 3 | 0/13 | 0 |
| 23-assign-multiple-choice | phone | 2625 | 없음 | 12 | 6 | 0/14 | 0 |
| 23-assign-multiple-choice | tablet | 2343 | 없음 | 12 | 3 | 0/14 | 0 |
| 23-assign-multiple-choice | laptop | 2343 | 없음 | 12 | 3 | 0/14 | 0 |
| 23-assign-multiple-choice | desktop | 2343 | 없음 | 12 | 3 | 0/14 | 0 |
| 24-assign-matching | phone | 2693 | 없음 | 12 | 6 | 0/13 | 0 |
| 24-assign-matching | tablet | 2380 | 없음 | 12 | 3 | 0/13 | 0 |
| 24-assign-matching | laptop | 2380 | 없음 | 12 | 3 | 0/13 | 0 |
| 24-assign-matching | desktop | 2380 | 없음 | 12 | 3 | 0/13 | 0 |
| 25-assign-ordering | phone | 2879 | 없음 | 12 | 6 | 0/17 | 0 |
| 25-assign-ordering | tablet | 2470 | 없음 | 12 | 3 | 0/17 | 0 |
| 25-assign-ordering | laptop | 2470 | 없음 | 12 | 3 | 0/17 | 0 |
| 25-assign-ordering | desktop | 2470 | 없음 | 12 | 3 | 0/17 | 0 |
| 26-assign-short-answer | phone | 2532 | 없음 | 12 | 6 | 0/12 | 0 |
| 26-assign-short-answer | tablet | 2250 | 없음 | 12 | 3 | 0/12 | 0 |
| 26-assign-short-answer | laptop | 2250 | 없음 | 12 | 3 | 0/12 | 0 |
| 26-assign-short-answer | desktop | 2250 | 없음 | 12 | 3 | 0/12 | 0 |
| 27-assign-fill-blank | phone | 2500 | 없음 | 12 | 6 | 0/12 | 0 |
| 27-assign-fill-blank | tablet | 2207 | 없음 | 12 | 3 | 0/12 | 0 |
| 27-assign-fill-blank | laptop | 2207 | 없음 | 12 | 3 | 0/12 | 0 |
| 27-assign-fill-blank | desktop | 2207 | 없음 | 12 | 3 | 0/12 | 0 |
| 28-assign-long-title | phone | 2993 | 없음 | 12 | 6 | 0/16 | 0 |
| 28-assign-long-title | tablet | 2631 | 없음 | 12 | 3 | 0/16 | 0 |
| 28-assign-long-title | laptop | 2494 | 없음 | 12 | 3 | 0/16 | 0 |
| 28-assign-long-title | desktop | 2606 | 없음 | 12 | 3 | 0/16 | 0 |
| 29-assign-help-scaffold-open | phone | 3557 | 없음 | 12 | 6 | 0/16 | 0 |
| 29-assign-help-scaffold-open | tablet | 3073 | 없음 | 12 | 3 | 0/16 | 0 |
| 29-assign-help-scaffold-open | laptop | 2936 | 없음 | 12 | 3 | 0/16 | 0 |
| 29-assign-help-scaffold-open | desktop | 3048 | 없음 | 12 | 3 | 0/16 | 0 |
| 30-submit-confirm | phone | 2532 | 없음 | 0 | 6 | 0/14 | 1 |
| 30-submit-confirm | tablet | 2250 | 없음 | 12 | 3 | 0/14 | 0 |
| 30-submit-confirm | laptop | 2250 | 없음 | 12 | 3 | 0/14 | 0 |
| 30-submit-confirm | desktop | 2250 | 없음 | 12 | 3 | 0/14 | 0 |
| 31-submit-done | phone | 2532 | 없음 | 0 | 6 | 0/12 | 2 |
| 31-submit-done | tablet | 2250 | 없음 | 12 | 3 | 0/12 | 0 |
| 31-submit-done | laptop | 2250 | 없음 | 12 | 3 | 0/12 | 0 |
| 31-submit-done | desktop | 2250 | 없음 | 12 | 3 | 0/12 | 0 |
| 32-general-task-open | phone | 1496 | 없음 | 13.44 | 1 | 0/8 | 1 |
| 32-general-task-open | tablet | 1344 | 없음 | 12 | 3 | 0/8 | 1 |
| 32-general-task-open | laptop | 1344 | 없음 | 12 | 3 | 0/8 | 1 |
| 32-general-task-open | desktop | 1344 | 없음 | 12 | 3 | 0/8 | 1 |
| 40-calendar | phone | 2704 | 없음 | 12.16 | 59 | 0/21 | 0 |
| 40-calendar | tablet | 2455 | 없음 | 12 | 61 | 0/21 | 0 |
| 40-calendar | laptop | 2204 | 없음 | 12 | 61 | 0/21 | 0 |
| 40-calendar | desktop | 2098 | 없음 | 12 | 61 | 0/21 | 0 |
| 41-courses | phone | 2348 | 없음 | 13.44 | 1 | 0/9 | 0 |
| 41-courses | tablet | 1969 | 없음 | 12 | 3 | 0/9 | 0 |
| 41-courses | laptop | 1907 | 없음 | 12 | 3 | 0/9 | 0 |
| 41-courses | desktop | 1907 | 없음 | 12 | 3 | 0/9 | 0 |
| 42-courses-expanded | phone | 2570 | 없음 | 12 | 6 | 0/13 | 0 |
| 42-courses-expanded | tablet | 2212 | 없음 | 12 | 3 | 0/13 | 0 |
| 42-courses-expanded | laptop | 2212 | 없음 | 12 | 3 | 0/13 | 0 |
| 42-courses-expanded | desktop | 2212 | 없음 | 12 | 3 | 0/13 | 0 |
| 43-video-activity | phone | 844 | 없음 | 14.4 | 0 | 1/1 | 0 |
| 43-video-activity | tablet | 1024 | 없음 | 14.4 | 0 | 1/1 | 0 |
| 43-video-activity | laptop | 800 | 없음 | 14.4 | 0 | 1/1 | 0 |
| 43-video-activity | desktop | 1080 | 없음 | 14.4 | 0 | 1/1 | 0 |
| 44-video-activity-open | phone | 1158 | 없음 | 14.4 | 0 | 8/10 | 0 |
| 44-video-activity-open | tablet | 1024 | 없음 | 14.4 | 0 | 8/10 | 0 |
| 44-video-activity-open | laptop | 886 | 없음 | 14.4 | 0 | 8/10 | 0 |
| 44-video-activity-open | desktop | 1080 | 없음 | 14.4 | 0 | 8/10 | 0 |
| 45-game-entry | phone | 844 | 없음 | 14 | 0 | 2/3 | 0 |
| 45-game-entry | tablet | 1024 | 없음 | 14 | 0 | 2/3 | 0 |
| 45-game-entry | laptop | 800 | 없음 | 14 | 0 | 2/3 | 0 |
| 45-game-entry | desktop | 1080 | 없음 | 14 | 0 | 2/3 | 0 |
| 46-tasks-notices | phone | 1496 | 없음 | 13.44 | 1 | 0/8 | 1 |
| 46-tasks-notices | tablet | 1344 | 없음 | 12 | 3 | 0/8 | 1 |
| 46-tasks-notices | laptop | 1344 | 없음 | 12 | 3 | 0/8 | 1 |
| 46-tasks-notices | desktop | 1344 | 없음 | 12 | 3 | 0/8 | 1 |
| 47-inquiry | phone | 844 | 없음 | 14 | 0 | 3/6 | 0 |
| 47-inquiry | tablet | 1024 | 없음 | 14 | 0 | 3/6 | 0 |
| 47-inquiry | laptop | 800 | 없음 | 14 | 0 | 3/6 | 0 |
| 47-inquiry | desktop | 1080 | 없음 | 14 | 0 | 3/6 | 0 |
| 48-inquiry-activity | phone | 1925 | 없음 | 13 | 8 | 3/18 | 0 |
| 48-inquiry-activity | tablet | 1621 | 없음 | 13 | 8 | 3/18 | 0 |
| 48-inquiry-activity | laptop | 1597 | 없음 | 13 | 8 | 3/18 | 0 |
| 48-inquiry-activity | desktop | 1597 | 없음 | 13 | 8 | 3/18 | 0 |
| 49-portfolio | phone | 1068 | 없음 | 13.44 | 1 | 0/7 | 1 |
| 49-portfolio | tablet | 1024 | 없음 | 12 | 3 | 0/7 | 1 |
| 49-portfolio | laptop | 948 | 없음 | 12 | 3 | 0/7 | 1 |
| 49-portfolio | desktop | 1080 | 없음 | 12 | 3 | 0/7 | 1 |
| 50-settings-hub | phone | 1693 | 없음 | 13.44 | 1 | 0/18 | 0 |
| 50-settings-hub | tablet | 1308 | 없음 | 12 | 3 | 0/18 | 0 |
| 50-settings-hub | laptop | 1308 | 없음 | 12 | 3 | 0/18 | 0 |
| 50-settings-hub | desktop | 1308 | 없음 | 12 | 3 | 0/18 | 0 |
| 51-settings-old-screen | phone | 844 | 없음 | 10 | 18 | 15/21 | 5 |
| 51-settings-old-screen | tablet | 1024 | 없음 | 10 | 17 | 9/21 | 4 |
| 51-settings-old-screen | laptop | 800 | 없음 | 10 | 17 | 9/21 | 4 |
| 51-settings-old-screen | desktop | 1080 | 없음 | 10 | 17 | 9/21 | 4 |
| 52-settings-checkin | phone | 1734 | 없음 | 13 | 7 | 4/11 | 1 |
| 52-settings-checkin | tablet | 1534 | 없음 | 12 | 9 | 4/11 | 1 |
| 52-settings-checkin | laptop | 1534 | 없음 | 12 | 9 | 4/11 | 1 |
| 52-settings-checkin | desktop | 1504 | 없음 | 12 | 9 | 4/11 | 1 |
| 53-settings-seat | phone | 864 | 없음 | 12 | 3 | 0/5 | 1 |
| 53-settings-seat | tablet | 1024 | 없음 | 12 | 5 | 0/5 | 1 |
| 53-settings-seat | laptop | 800 | 없음 | 12 | 5 | 0/5 | 1 |
| 53-settings-seat | desktop | 1080 | 없음 | 12 | 5 | 0/5 | 1 |
| 54-settings-points | phone | 1121 | 없음 | 12 | 4 | 0/5 | 1 |
| 54-settings-points | tablet | 1024 | 없음 | 12 | 6 | 0/5 | 1 |
| 54-settings-points | laptop | 869 | 없음 | 12 | 6 | 0/5 | 1 |
| 54-settings-points | desktop | 1080 | 없음 | 12 | 6 | 0/5 | 1 |
| 55-settings-privacy | phone | 1693 | 없음 | 13.44 | 1 | 0/9 | 1 |
| 55-settings-privacy | tablet | 1628 | 없음 | 12 | 3 | 0/9 | 1 |
| 55-settings-privacy | laptop | 1598 | 없음 | 12 | 3 | 0/9 | 1 |
| 55-settings-privacy | desktop | 1598 | 없음 | 12 | 3 | 0/9 | 1 |
| 56-settings-notifications | phone | 1209 | 없음 | 12 | 8 | 3/7 | 0 |
| 56-settings-notifications | tablet | 1024 | 없음 | 12 | 8 | 3/7 | 0 |
| 56-settings-notifications | laptop | 924 | 없음 | 12 | 8 | 3/7 | 0 |
| 56-settings-notifications | desktop | 1080 | 없음 | 12 | 8 | 3/7 | 0 |
| 57-settings-picture | phone | 1196 | 없음 | 13.44 | 1 | 0/23 | 1 |
| 57-settings-picture | tablet | 1076 | 없음 | 12 | 3 | 0/23 | 1 |
| 57-settings-picture | laptop | 1015 | 없음 | 12 | 3 | 0/23 | 1 |
| 57-settings-picture | desktop | 1080 | 없음 | 12 | 3 | 0/23 | 1 |
| 58-settings-view | phone | 955 | 없음 | 13.44 | 1 | 1/9 | 1 |
| 58-settings-view | tablet | 1024 | 없음 | 12 | 3 | 0/9 | 1 |
| 58-settings-view | laptop | 800 | 없음 | 12 | 3 | 0/9 | 1 |
| 58-settings-view | desktop | 1080 | 없음 | 12 | 3 | 0/9 | 1 |
| 59-help-request-widget | phone | 3648 | 없음 | 0 | 6 | 0/18 | 3 |
| 59-help-request-widget | tablet | 3255 | 없음 | 12 | 3 | 0/18 | 0 |
| 59-help-request-widget | laptop | 3134 | 없음 | 12 | 3 | 0/18 | 0 |
| 59-help-request-widget | desktop | 3246 | 없음 | 12 | 3 | 0/18 | 0 |
| 60-logout-confirm | phone | 7594 | 없음 | 13 | 17 | 5/35 | 1 |
| 60-logout-confirm | tablet | 6662 | 없음 | 12 | 19 | 5/35 | 1 |
| 60-logout-confirm | laptop | 6467 | 없음 | 12 | 19 | 5/35 | 1 |
| 60-logout-confirm | desktop | 6448 | 없음 | 12 | 19 | 5/35 | 1 |
| 62-settings-learning-stage | phone | 844 | 없음 | 13.44 | 1 | 0/5 | 1 |
| 62-settings-learning-stage | tablet | 1024 | 없음 | 12 | 3 | 0/5 | 1 |
| 62-settings-learning-stage | laptop | 800 | 없음 | 12 | 3 | 0/5 | 1 |
| 62-settings-learning-stage | desktop | 1080 | 없음 | 12 | 3 | 0/5 | 1 |
| 63-settings-ai-tutor | phone | 844 | 없음 | 13.44 | 1 | 0/5 | 1 |
| 63-settings-ai-tutor | tablet | 1024 | 없음 | 12 | 3 | 0/5 | 1 |
| 63-settings-ai-tutor | laptop | 800 | 없음 | 12 | 3 | 0/5 | 1 |
| 63-settings-ai-tutor | desktop | 1080 | 없음 | 12 | 3 | 0/5 | 1 |
| 64-settings-quest | phone | 844 | 없음 | 13.44 | 1 | 0/4 | 1 |
| 64-settings-quest | tablet | 1024 | 없음 | 12 | 3 | 0/4 | 1 |
| 64-settings-quest | laptop | 800 | 없음 | 12 | 3 | 0/4 | 1 |
| 64-settings-quest | desktop | 1080 | 없음 | 12 | 3 | 0/4 | 1 |
| 65-settings-gallery | phone | 978 | 없음 | 13 | 3 | 1/5 | 1 |
| 65-settings-gallery | tablet | 1024 | 없음 | 12 | 5 | 1/5 | 1 |
| 65-settings-gallery | laptop | 890 | 없음 | 12 | 5 | 1/5 | 1 |
| 65-settings-gallery | desktop | 1080 | 없음 | 12 | 5 | 1/5 | 1 |
| 66-settings-focus | phone | 844 | 없음 | 13 | 2 | 1/5 | 1 |
| 66-settings-focus | tablet | 1024 | 없음 | 12 | 4 | 1/5 | 1 |
| 66-settings-focus | laptop | 800 | 없음 | 12 | 4 | 1/5 | 1 |
| 66-settings-focus | desktop | 1080 | 없음 | 12 | 4 | 1/5 | 1 |
| 67-settings-apps | phone | 1214 | 없음 | 12 | 7 | 2/5 | 0 |
| 67-settings-apps | tablet | 1024 | 없음 | 12 | 7 | 1/5 | 0 |
| 67-settings-apps | laptop | 926 | 없음 | 12 | 7 | 1/5 | 0 |
| 67-settings-apps | desktop | 1080 | 없음 | 12 | 7 | 1/5 | 0 |
| 70-offline-start | phone | 844 | 없음 | 11 | 1 | 0/11 | 0 |
| 70-offline-start | tablet | 1024 | 없음 | 11 | 1 | 0/11 | 0 |
| 70-offline-start | laptop | 800 | 없음 | 13 | 1 | 0/11 | 0 |
| 70-offline-start | desktop | 1080 | 없음 | 13 | 1 | 0/11 | 0 |
| 71-offline-home | phone | 6670 | 없음 | 13 | 17 | 5/30 | 0 |
| 71-offline-home | tablet | 6033 | 없음 | 12 | 19 | 5/30 | 0 |
| 71-offline-home | laptop | 5900 | 없음 | 12 | 19 | 5/30 | 0 |
| 71-offline-home | desktop | 5880 | 없음 | 12 | 19 | 5/30 | 0 |
| 72-offline-submit-blocked | phone | 6670 | 없음 | 13 | 17 | 5/30 | 0 |
| 72-offline-submit-blocked | tablet | 6033 | 없음 | 12 | 19 | 5/30 | 0 |
| 72-offline-submit-blocked | laptop | 5900 | 없음 | 12 | 19 | 5/30 | 0 |
| 72-offline-submit-blocked | desktop | 5880 | 없음 | 12 | 19 | 5/30 | 0 |
| 73-api-error | phone | 844 | 없음 | 13.44 | 1 | 0/5 | 0 |
| 73-api-error | tablet | 1024 | 없음 | 12 | 3 | 0/5 | 0 |
| 73-api-error | laptop | 800 | 없음 | 12 | 3 | 0/5 | 0 |
| 73-api-error | desktop | 1080 | 없음 | 12 | 3 | 0/5 | 0 |
| 80-empty-start | phone | 844 | 없음 | 11 | 1 | 0/10 | 0 |
| 80-empty-start | tablet | 1024 | 없음 | 11 | 1 | 0/10 | 0 |
| 80-empty-start | laptop | 800 | 없음 | 13 | 1 | 0/10 | 0 |
| 80-empty-start | desktop | 1080 | 없음 | 13 | 1 | 0/10 | 0 |
| 81-empty-home | phone | 2565 | 없음 | 13 | 2 | 5/15 | 0 |
| 81-empty-home | tablet | 2058 | 없음 | 12 | 4 | 5/15 | 0 |
| 81-empty-home | laptop | 1953 | 없음 | 12 | 4 | 5/15 | 0 |
| 81-empty-home | desktop | 1953 | 없음 | 12 | 4 | 5/15 | 0 |
| 82-empty-calendar | phone | 1333 | 없음 | 12.48 | 24 | 0/7 | 0 |
| 82-empty-calendar | tablet | 1093 | 없음 | 12 | 26 | 0/7 | 0 |
| 82-empty-calendar | laptop | 933 | 없음 | 12 | 26 | 0/7 | 0 |
| 82-empty-calendar | desktop | 1080 | 없음 | 12 | 26 | 0/7 | 0 |
| 83-empty-courses | phone | 844 | 없음 | 13.44 | 1 | 0/5 | 0 |
| 83-empty-courses | tablet | 1024 | 없음 | 12 | 3 | 0/5 | 0 |
| 83-empty-courses | laptop | 800 | 없음 | 12 | 3 | 0/5 | 0 |
| 83-empty-courses | desktop | 1080 | 없음 | 12 | 3 | 0/5 | 0 |
| 84-empty-tasks | phone | 844 | 없음 | 13.44 | 1 | 0/5 | 1 |
| 84-empty-tasks | tablet | 1024 | 없음 | 12 | 3 | 0/5 | 1 |
| 84-empty-tasks | laptop | 800 | 없음 | 12 | 3 | 0/5 | 1 |
| 84-empty-tasks | desktop | 1080 | 없음 | 12 | 3 | 0/5 | 1 |
| 85-empty-inquiry | phone | 844 | 없음 | 14 | 0 | 3/6 | 0 |
| 85-empty-inquiry | tablet | 1024 | 없음 | 14 | 0 | 3/6 | 0 |
| 85-empty-inquiry | laptop | 800 | 없음 | 14 | 0 | 3/6 | 0 |
| 85-empty-inquiry | desktop | 1080 | 없음 | 14 | 0 | 3/6 | 0 |
| 86-empty-portfolio | phone | 844 | 없음 | 13.44 | 1 | 0/7 | 1 |
| 86-empty-portfolio | tablet | 1024 | 없음 | 12 | 3 | 0/7 | 1 |
| 86-empty-portfolio | laptop | 800 | 없음 | 12 | 3 | 0/7 | 1 |
| 86-empty-portfolio | desktop | 1080 | 없음 | 12 | 3 | 0/7 | 1 |
| 87-empty-video | phone | 844 | 없음 | 14.4 | 0 | 0/0 | 0 |
| 87-empty-video | tablet | 1024 | 없음 | 14.4 | 0 | 0/0 | 0 |
| 87-empty-video | laptop | 800 | 없음 | 14.4 | 0 | 0/0 | 0 |
| 87-empty-video | desktop | 1080 | 없음 | 14.4 | 0 | 0/0 | 0 |
| 88-empty-game | phone | 844 | 없음 | 14 | 0 | 2/3 | 0 |
| 88-empty-game | tablet | 1024 | 없음 | 14 | 0 | 2/3 | 0 |
| 88-empty-game | laptop | 800 | 없음 | 14 | 0 | 2/3 | 0 |
| 88-empty-game | desktop | 1080 | 없음 | 14 | 0 | 2/3 | 0 |
