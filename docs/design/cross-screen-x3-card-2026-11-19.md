# 카드 X3 — '오늘' 화면 순서·메뉴·앱 목록

계획: `docs/design/cross-screen-ui-plan-2026-11-18.md`의 "카드 X3". X1·X2가 합쳐진 `task/X-int` 위에서 한다.
앱은 초등 전용이다. 게임 파일은 건드리지 않는다. 메뉴에서 게임 링크의 위치만 옮길 수 있다.

## 범위
- 고칠 파일:
  - `학생용_프로그램/essay.js`: `teacherSiteHero`, `dashboard`의 준비 상태·안내 문구, `TEACHER_NAV_LAYOUT`
  - `학생용_프로그램/essay.css`: hero·dock 부분만
  - `cloud/site/cloud-app-launcher-ui.js`
  - `cloud/site/apps.html`, `apps.js`, `apps.css`, `apps-catalog.js`
  - 관련 시험
- 건드리지 말 것:
  - X2가 고친 모듈들
  - 다른 essay-*.js(X4 몫)
  - inquiry·vote(X5 몫)
  - 학생 메뉴(`studentNavGroups`)와 학생 화면
  - 게임 파일
  - 서버

## 구현 결정

### 1. '오늘' 순서 (`teacherSiteHero`)
- 지금 `panel` 안 순서는 [메뉴 묶음 소개 01~06] → `more`(전체 현황, 대시보드 카드가 들어감)다. 이것을 **`more` 먼저, 묶음 소개 나중**으로 바꾼다.
- 메뉴 묶음 소개는 **접기**로 둔다(계획의 열린 결정. 사용자 확인 전 기본안).
  - 묶음 소개 `article`들을 `<details class="teacher-hero-groups">` 하나에 넣는다.
  - `<summary>`는 "메뉴별 바로가기"로 한다.
  - 처음에는 닫혀 있다.
- 왼쪽 행 목록(`teacher-hero-rows`)의 순서는 '지금 할 일'이 맨 위이고, 묶음 이름들이 뒤에 온다.
  - '전체 현황' 행의 글자를 '지금 할 일'로 바꾼다.
  - 묶음 행을 누르면 details를 연 뒤 그 묶음 `article`로 스크롤한다.
  - 스크롤에 따라 활성 행을 바꾸는 기존 observer 동작은 유지한다. 닫힌 details 안의 article은 화면에 없으므로 observer가 고르지 않는 것이 정상이다.
- 번호:
  - hero 쪽 번호(`String(index+1).padStart(2,'0')`로 만든 eyebrow 앞 번호와 `teacher-hero-row-num`)를 없앤다.
  - eyebrow는 묶음 이름만 남긴다.
  - 대시보드 카드의 "01 · 처리 대기열"~"05 · 바로가기"는 그대로 둔다. 그래서 번호는 한 벌만 남는다.
- 완료 조건: 1280×800에서 '오늘'을 열면 첫 화면 안에 '지금 처리할 일' 카드 머리가 보인다. hero 윗부분 높이 때문에 안 보이면 hero 윗부분(인사·시계·상태 줄)의 세로 여백을 줄여서 맞춘다. 기능은 빼지 않는다.

### 2. "운영 준비 상태" 카드 (`renderReadiness`, 그리고 `dashboard`의 `readinessCard`)
- 지울 것:
  - '로그인 측정'(p95) 항목
  - '35명 동시 접속' 항목
  - `is-mono` 분기
- 남길 것: 교사가 할 일만 쉬운 말로 남긴다.
  - 개인 설정
  - 실물 기기 확인
  - 학교망 확인
  - 개인정보 정책
  - AI 연결 상태: 지금 카드 안에 있으면 남긴다. 없으면 새로 만들지 않는다.
- detail 문구 중 "자동 인증하지 않습니다", "자가 보고" 같은 운영 점검 말투를 바꾼다.
  - 예: '학교망 확인' 미시험 → "학교 와이파이에서 한 번 열어 보고 '확인함'으로 저장해 주세요."
  - 이미 확인했으면 "확인함 · 날짜".
- 카드 제목은 "처음 설정 남은 일"로, 부제는 "04 · 설정"으로 바꾼다.
- `dashboardNote`의 긴 설명에서 "35명 동시 접속" 같은 점검 문구를 지운다.
- 모든 항목이 끝났으면 카드 본문을 "처음 설정을 모두 마쳤습니다." 한 줄로 줄인다.

### 3. 메뉴
- "앱" 묶음을 없앤다. `cloud-app-launcher-ui.js`의 `addAppGroup`을 교사용과 학생용으로 나눈다.
  - 교사용: 새 묶음을 만들지 않고, `prepare`(수업 자료) 묶음 `items` 끝에 `{href:'/apps.html', label:'앱 목록', description:'학교에서 함께 쓰는 다른 앱 열기'}`를 넣는다. 중복이면 넣지 않는다.
  - 학생용: 지금 동작을 그대로 둔다. 설명 문구의 B21·B22만 지워 "함께 쓰는 다른 앱 열기"로 한다.
- `TEACHER_NAV_LAYOUT.prepare` 끝에 `'/apps.html'`을 더한다. 그래야 `arrangeTeacherNav`가 다른 곳으로 옮기지 않는다.
- dock 8개 한계: `paintWindow`의 `group.items.slice(0, 8)`을 지우고 모든 항목을 보인다.
  - CSS에서 dock이 줄바꿈되게 한다(`flex-wrap: wrap` 또는 grid `auto-fill`).
  - '우리 반' 묶음 8개 이상이 390px에서 넘치지 않게 한다.
- 교사 메뉴 description 안에 개발 코드(B21 등)가 있으면 지운다. `teacherNavGroups` 안의 description만 대상이다.

### 4. 앱 목록 페이지 (`cloud/site/apps.*`, `apps-catalog.js`)
- 머리글:
  - 교사 앱(`교사용_프로그램/essay.html`과 essay.css의 `.app-header`/`.header-inner` 계열)과 같은 모양·색을 토큰으로 맞춘다.
  - 왼쪽에 브랜드, 오른쪽에 "교사 화면으로 돌아가기" 버튼(`/교사용_프로그램/essay.html`)을 둔다.
  - 기존 `topnav`의 "학생 화면" 링크는 교사 머리글에서 뺀다. 학생으로 로그인된 경우는 apps.js가 이미 정체를 알면 "학생 화면으로 돌아가기"로 바꾼다. 모르면 교사 버튼만 둔다.
- 카드: 교사 앱 `.card`와 같은 모서리·테두리·그림자 토큰을 쓴다. apps.css의 고정 색은 모두 토큰으로 바꾼다(`#hex`, `rgb(` 0건).
- 문구:
  - 화면에 보이는 B21·B22 코드를 모두 지운다. meta description도 포함한다.
  - "B22은" 같은 맞춤법 문제는 코드가 사라지면서 없어지게 한다.
  - 개발 메모 "보호자 접근 권한은 아직 결정되지 않아…" 류 문장을 지운다.
  - 언급만 되고 카드가 없는 앱 문구를 지운다.
  - '앱 준비 상태' 패널이 위 카드와 같은 말을 되풀이하면 패널을 없앤다.
- `apps-catalog.js`:
  - 앱 이름·설명에서 코드를 지운다.
  - 데이터 키(id)는 서버·시험과 맞물릴 수 있으니 바꾸지 않는다. 화면 글자만 바꾼다.
- 초등 전용: "중학교 전환 지원"은 초6 2학기용 안내라 남겨도 된다. 다만 "초6 진학 준비"처럼 초등 쪽 말로 쓴다.

## 테스트
- 기존 시험 중 hero·dashboard·메뉴·apps를 보는 것을 찾아 새 모양에 맞게 고친다. 예: `tests/test_essay_browser.js`, `tests/test_firebase_cloud_ui.js`, `tests/test_essay_polish.py`, apps 관련 시험. `grep -l "apps.html\|teacher-hero\|운영 준비 상태\|로그인 측정" tests/*`로 찾는다.
- 새 시험(node 또는 unittest):
  - 교사 메뉴 묶음이 '오늘' 제외 6개이고 'apps' 묶음이 없다. '앱 목록'은 prepare 끝에 있다.
  - hero panel에서 `more`가 묶음 소개보다 앞에 있고, 묶음 소개는 닫힌 details 안에 있다.
  - readiness 항목에 '로그인 측정'·'35명 동시 접속'·'p95'가 없다.
  - dock은 항목 수만큼 그린다(9개 넣으면 9개).
  - apps.html·apps.js·apps.css·apps-catalog.js·cloud-app-launcher-ui.js의 화면 문자열에 `B21`·`B22`가 0건이다. 주석은 지워도 된다. apps.css에 고정 색이 0건이다.
- 실행:
  - `node --test tests/test_essay_browser.js tests/test_firebase_cloud_ui.js tests/test_utility_shell.js`와 새 시험
  - `python -B -m unittest discover -s tests -p "test_essay_polish.py"`
  - 새로 고친 Python 시험

## 완료 조건
- '오늘' 첫 화면(1280×800)에 처리할 일이 보인다.
- 교사 메뉴 묶음이 6개다('오늘' 제외).
- 앱 목록이 교사 앱처럼 보인다. 스크린샷 확인은 검수 단계에서 Opus가 한다.
