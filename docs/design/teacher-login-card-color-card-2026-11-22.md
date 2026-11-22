# 작업 카드 LOGINCARD — 교사 로그인 카드 색 + 휴대폰 테마 버튼 겹침

근거: `docs/design/ui-plan-requests-2026-11-22.md` 1번(카드 색), 2번(휴대폰 '어두운 화면' 버튼 겹침).
사용자 결정(2026-11-22): "카드 색만 바꾸는 거야. 교사만 바꾸는 거고." 학생·학부모·교사는 각자 다른 디자인을 유지한다.

## 지금 상태
- 교사 로그인 카드(`#auth.login-shell .login-panel-inner`)는 밝은 반투명 유리다.
  - 색 변수는 `학생용_프로그램/essay.css` 6438행 부근 `body[data-role="teacher"]:not(.theme-high-contrast) #auth.login-shell`이다.
  - 어두운 화면용은 6455행 부근 `:root[data-theme="dark"] ...`이다.
  - 카드 모양은 6551행 부근 `.login-panel-inner`(모서리 34px, `backdrop-filter: blur(28px) saturate(185%)`, `::before`·`::after` 하이라이트)다.
- 대시보드 카드 `.teacher-hero-window`(essay.css 6182행 부근)의 색:
  - 바탕 `rgba(18,20,24,.52)`
  - 테두리 `1px solid var(--dusk-hair)`, 곧 `rgba(229,229,229,.22)`
  - 밝은 화면과 어두운 화면에서 같다.
- 로그인 중 머리줄은 `body.auth-view .app-header`(essay.css 918~945행 부근)가 `position: fixed; inset: 0 0 auto auto`이다.
  - 그래서 `#theme-toggle`이 오른쪽 위에 떠 있고, 휴대폰 390에서는 카드 오른쪽 위 모서리를 덮는다.
  - 반응형 로그인 규칙은 2095~2150행 부근(900px·600px·460px)이다.
- 참고 화면: `tmp/ui-shots/교사화면-20261122/PC-1280/00-로그인-1280.png`, `휴대폰-390/00-로그인-390.png`, `PC-1280/01-오늘-대시보드-1280-1.png`('지금 처리할 일' 카드).

## 목표
1. 교사 로그인 카드의 색을 대시보드 카드 색으로 바꾼다. 밝은 화면·어두운 화면 둘 다 같은 어두운 반투명 카드다.
2. 휴대폰·태블릿 폭에서 '어두운 화면' 버튼이 카드와 겹치지 않는다. PC 배치는 그대로다.

## 구현 결정

### 1. 카드 색 (essay.css, 교사 로그인 블록 안에서만)
- 밝은 화면 블록(`body[data-role="teacher"]:not(.theme-high-contrast) #auth.login-shell`)의 변수를 바꾼다.
  - `--login-glass`: `rgba(18, 20, 24, .52)`(대시보드 카드 바탕과 같은 값)
  - 카드 테두리: `rgba(229, 229, 229, .22)`. 가능하면 `var(--dusk-hair)`를 쓴다. 이 변수가 로그인 화면 범위에서 정의돼 있지 않으면 같은 값을 그대로 쓴다. 새 색은 만들지 않는다.
  - 글자·입력칸·구분선·주 버튼 변수(`--login-text`, `--login-muted`, `--login-field`, `--login-field-line`, `--login-rule`, `--login-primary`, `--login-primary-text`)는 지금 어두운 화면 블록의 값을 그대로 쓴다. 카드가 어두워졌으므로 밝은 화면에서도 밝은 글자를 쓴다.
  - `--login-glass-edge`, `--login-glass-shade`도 어두운 화면 블록 값을 쓴다.
  - `--login-veil`은 카드 밖 배경에 쓰이면 그대로 둔다. 카드 안에만 쓰이면 어두운 화면 값을 쓴다. 어디에 쓰이는지 확인하고 보고한다.
- 어두운 화면 블록은 같은 값으로 맞춘다. 두 블록 값이 같아지면 어두운 화면 블록에서는 겹치는 줄을 지워도 된다.
- `.login-panel-inner`의 `::before`·`::after` 하이라이트가 어두운 카드에서 하얗게 뿌옇게 보이면 세기만 줄인다. 모양·크기·모서리·blur는 바꾸지 않는다.
- 카드 안에서 위 변수를 쓰지 않고 색을 직접 적은 곳이 있으면 찾아서 맞춘다. 대상은 오류·안내 문구, '온라인 제공 기능과 주의 사항' 링크, 입력칸 안내 글자(placeholder), 포커스 테두리, 보조 버튼(QR·다른 로그인 방법 등)이다. 명암비는 본문 글자 4.5:1, 테두리·아이콘 3:1 이상이다. 카드 바탕은 실제 뒤 배경과 겹친 색으로 잰다.
- 고대비(`.theme-high-contrast`)는 지금처럼 이 블록에서 빠진다. 바꾸지 않는다.

### 2. 휴대폰 테마 버튼 (교사 로그인에서만)
- 범위 선택자는 `body[data-role="teacher"].auth-view`로 한다. 학생 로그인과 보호자 화면은 바뀌면 안 된다.
- 600px 이하에서 머리줄 버튼이 차지할 자리를 카드 위에 따로 둔다.
  - 방법: `#auth.login-shell`의 위쪽 안쪽 여백을 버튼 높이(`.theme-toggle` 최소 높이 44px) + 머리줄 여백(`var(--tg-space-2)`) 두 번 + 간격 8px 정도로 늘린다. 머리줄은 지금처럼 fixed로 둔다.
  - 여백 값은 CSS 변수(예: `--login-top-reserve`)로 한 번만 적는다.
  - 실제 버튼 아래 끝이 카드 위 끝보다 위에 있어야 한다. 360·390에서 둘의 `getBoundingClientRect()`로 확인한다.
- 601~900px(태블릿 768 포함)에서도 겹치는지 먼저 확인한다. 겹치면 같은 여백을 그 폭에도 적용하고, 겹치지 않으면 손대지 않는다.
- PC(901px 이상)는 바꾸지 않는다.
- 버튼 모양·문구·동작은 그대로다. 어두운 카드 위가 아니라 카드 밖 배경 위에 있으므로 지금 버튼 색을 유지한다. 단, 밝은 화면 배경에서 버튼 테두리가 3:1 이하로 안 보이면 보고만 한다(3번 카드에서 스위치를 새로 만든다).
- 휴대폰 높이가 낮을 때(390×700 정도) 로그인 버튼이 아래로 밀려 안 보여도 스크롤로 닿을 수 있어야 한다. 잘려서 못 누르는 상태가 되면 안 된다.

### 3. 공통
- 고칠 파일은 `학생용_프로그램/essay.css` 하나다. HTML·JS는 바꾸지 않는 것을 기본으로 한다. 꼭 필요하면 이유를 보고한다.
- 잎사귀 연출(`login-leaf.js`·`login-leaf.css`)과 LOGINFAST 빠른 입장은 그대로 동작해야 한다. 카드가 커지는 성공 연출에서 색이 갑자기 바뀌지 않는지 본다.
- 새 16진수 색 금지. 새 문구 없음. 파일 줄바꿈은 원래대로.

## 테스트
- 시험을 더한다. 기존 CSS 정적 시험 방식(`tests/test_design_tokens.py` 등)을 따른다.
  - 교사 로그인 블록의 `--login-glass`가 `rgba(18, 20, 24, .52)`(또는 같은 값)이다.
  - 600px 이하 교사 로그인 규칙에 위 여백 변수가 있고, 선택자가 `data-role="teacher"`로 묶여 있다.
  - 학생 로그인 쪽 규칙(`data-role="student"` 또는 교사 범위 밖)에 새 여백이 없다.
- 돌릴 검사:
  - `python -m pytest tests/test_design_tokens.py tests/test_firebase_foundation.py -q`
  - `node tests/test_login_next.js`, `node tests/test_email_verification_ui.js` (파일 머리의 실행법이 다르면 그것을 따른다)
  - `grep -rlE "login-panel|login-shell|theme-toggle|--login-" tests`로 찾은 나머지 시험
  - `node tests/test_firebase_cloud_ui.js`
- 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 로컬 서버는 메인 체크아웃(`D:/ThinkGrow-Work/thinkgrow-school-apply`)에서 아래를 백그라운드로 실행한다.
  - `TG_ROOT='<이 작업 폴더>' python -u tmp/ui-shots/_scripts/run_local_root.py < /dev/null`
  - 표준입력은 꼭 닫는다. 주소는 http://127.0.0.1:5200 이다.
- 로그인 화면은 로그인하지 않아도 보인다. `/교사용_프로그램/essay.html`을 연다.
- Playwright로 아래를 찍어 작업 폴더 밖 임시 폴더(스크래치)에 둔다. 저장소에 넣지 않는다.
  - PC 1280×800, 휴대폰 390×844·360×780, 태블릿 768×1024
  - 각각 밝은 화면·어두운 화면(`#theme-toggle`을 누르거나 `localStorage` 테마 값)
  - 학생 로그인(`/학생용_프로그램/...` 로그인 화면) 390 한 장: 바뀌지 않았는지 비교용
- 휴대폰 360·390에서 버튼과 카드의 사각형 좌표를 보고에 적는다.
- 끝나면 서버를 끈다. 비밀번호 같은 값은 보고에 적지 않는다.

## 건드리지 말 것
- 학생 로그인, 보호자 화면, `student-launch.js`, 고대비 화면.
- 로그인 배경 그라데이션, 왼쪽 소개 문구·기능 칸, 카드 크기·배치·모서리, 버튼 모양, 로그인 동작·문구.
- `login-leaf.js`·`teacher-meadow.js` 등 연출 코드, 서버 코드.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 밝은 화면·어두운 화면 모두 교사 로그인 카드가 대시보드 카드와 같은 어두운 반투명 색이고, 카드 안 글자·입력칸·링크·오류 문구가 읽힌다(명암비 보고).
- 휴대폰 360·390(필요하면 768)에서 버튼이 카드와 겹치지 않는다(좌표 보고). PC 1280은 바뀌기 전과 같은 배치다.
- 학생 로그인 화면은 바뀌지 않았다.
