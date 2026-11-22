# 작업 카드 QRBTN — 위쪽 막대 '학생 QR' 버튼 + 칠판용 화면 가득 보기

근거: `docs/design/ui-plan-requests-2026-11-22.md` 9번(학생 로그인 QR을 바로 열 수 있게).
사용자 결정(2026-11-22): 위쪽 막대 버튼만 둔다. 대시보드 카드·메뉴 항목·단축키는 만들지 않는다.
앞 카드 NAVLENS(트랙), NAVMORPH(하위 메뉴), THEMESW(테마 스위치)가 main에 들어간 뒤 시작한다.

## 지금 상태
- QR은 우리 반 → 학생 명단·로그인(`view:'classes'`) 화면 맨 아래 '학생 로그인 · QR과 반 로그인 링크' 칸에만 있다.
  - 코드: `cloud/site/cloud-learning-ui.js` 255행 `studentSigninTools(box)`, 305행 `signinClassView`
  - 학생 로그인 주소: 같은 파일 `studentLoginPageUrl()`. `/api/status`의 `student_direct_url`로 만들고, 없거나 다른 출처면 오류를 낸다.
  - 학생 로그인 QR: 주소만 담고 늘 같다. `new QRCode(div, {text, width, height, correctLevel: QRCode.CorrectLevel.M})`로 그린다.
  - 반 로그인 링크: `api('class-signin-link', {class_id, op:'status'})`가 `{active, token}`을 돌려준다. QR 주소는 `학생로그인주소#class=<token>`이다. 만들기·바꾸기·멈추기는 `op:'issue'|'stop'`이다.
- 머리줄: 교사 `교사용_프로그램/essay.html` 23행 `.header-user` 순서는 `#identity`, `#theme-toggle`, `#logout`이다.

## 목표
- 교사로 로그인하면 머리줄 오른쪽 묶음의 순서가 **'학생 QR' 버튼 → 테마 스위치 → 교사 이름 → 로그아웃**이 된다. 대시보드 아래 막대(dock), 안쪽 화면 위 막대, 휴대폰이 모두 같다.
- 버튼을 한 번 누르면 칠판(TV·프로젝터)용 화면 가득 보기가 열리고, 큰 QR이 보인다.
- 그 화면에서는 링크를 만들거나 바꾸거나 멈출 수 없다. 학생 ID·접속 코드도 절대 보이지 않는다.

## 구현 결정

### 1. 버튼
- 교사 `essay.html` `.header-user`를 아래 순서로 바꾼다. 학생 html은 바꾸지 않는다.
  - `<button id="student-qr" class="student-qr-button" type="button" hidden aria-label="학생 로그인 QR 띄우기" title="학생 로그인 QR 띄우기">`
  - `#theme-toggle`(THEMESW 부품, 속성 그대로)
  - `#identity`
  - `#logout`
- 버튼 안쪽: QR 모양 아이콘(인라인 SVG, `aria-hidden`, 18px)과 `<span class="student-qr-text">학생 QR</span>`
- 모양: 로그아웃과 같은 유리 알약이다(NAVLENS 값과 같은 높이 50px, 휴대폰 44px).
  - 휴대폰(≤700px)에서는 글자를 숨기고 아이콘만 둔다. 정사각형 44×44로 하고, 읽기 이름은 `aria-label`이다.
  - 고대비에서는 지금 고대비 버튼 규칙(테두리·글자)을 따르고 글자를 보인다.
  - 모든 규칙은 `body[data-role="teacher"]` 범위다.
- 보이는 때: 교사로 로그인했고 학생 로그인 주소를 만들 수 있을 때만 `hidden`을 푼다.
  - 로그인 화면(`auth-view`)에서는 숨긴다. 이때 테마 스위치만 오른쪽 위에 있다. LOGINCARD 휴대폰 여백이 그대로 맞아야 한다.
  - 주소 확인은 `studentLoginPageUrl()`을 한 번 부르고 결과를 기억한다. 실패하면 버튼을 숨긴 채 두고, 오류는 보이지 않는다.
  - 로그아웃하면 다시 숨긴다.
  - 로컬 모드처럼 주소가 없으면 숨김이다.
- 이 버튼과 보기 코드는 `cloud/site/cloud-learning-ui.js`에 둔다. 같은 파일의 `studentLoginPageUrl`, `api`, `classId`, `classes`, `render`, `el`, `button`을 쓰기 위해서다.
  - 버튼 연결은 교사 작업 공간이 열린 뒤에 한 번만 한다. 지금 이 파일이 덮어쓰는 함수 안이나 로그인 후 처리 흐름 중 알맞은 곳을 찾아 쓴다.
  - 여러 번 연결되지 않게 `dataset.bound`를 둔다.
- 휴대폰 머리줄이 넘치지 않는지 본다. 360px에서 브랜드, QR(44), 스위치(약 76), 이름, 로그아웃이 한 줄에 들어가야 한다.
  - 넘치면 휴대폰에서 교사 이름(`#identity`)을 숨긴다(`display:none`). 이름은 이미 다른 곳(대시보드 인사 등)에 있다. 어떻게 했는지 보고한다.

### 2. 화면 가득 보기 (칠판용)
- 구조: `body`에 붙이는 `<div class="student-qr-stage" role="dialog" aria-modal="true" aria-labelledby="student-qr-title">` 하나다. 열 때 만들고 닫을 때 없앤다.
- 배치(1920×1080 기준)
  - 바탕: `rgba(8, 10, 14, .96)`
  - 위쪽: 학급 이름 제목(`#student-qr-title`). 학급이 여럿이면 옆에 학급 고르기 `select`를 둔다(`classes` 목록, 지금 `classId`가 기본).
  - 위쪽 가운데: 두 칸 전환 `role="tablist"`. 탭은 '학생 로그인'(기본)과 '반 로그인 링크'다.
    - '반 로그인 링크'는 고른 학급의 `op:'status'`가 `active`일 때만 보인다.
    - 학급이 없으면(아직 안 고름) '학생 로그인'만 둔다.
  - 가운데: **흰 바탕 칸** 안에 검은 QR. 칸은 어두운 테마·고대비 모두 흰색이다(찍히기 쉽게).
    - QR 크기는 `Math.floor(Math.min(innerHeight * .6, innerWidth * .8))` px이다.
    - 창 크기가 바뀌면 다시 그린다.
    - `correctLevel`은 `M`이다.
  - QR 아래: 주소를 큰 글자(`clamp(20px, 2.6vw, 40px)`, 고정폭 아님)로 쓴다. `https://`는 빼고 보인다.
    - 반 로그인 링크 탭에서는 주소를 보이지 않는다. 토큰이 칠판에 글자로 보이지 않게 하려는 것이다. 대신 '이 QR을 교실 기기로 찍어 주세요.'라고 쓴다.
  - 반 로그인 링크 탭 위에 한 줄 경고: '이 QR을 찍은 기기는 우리 반을 기억합니다. 교실 기기에서만 찍게 해 주세요.'
  - 아래쪽 버튼: '인쇄', '주소 복사', '학생 명단·로그인으로', 닫기(X, 오른쪽 위, `aria-label="닫기"`)
    - '주소 복사'는 학생 로그인 탭에서만 보인다.
    - 복사는 `navigator.clipboard.writeText`를 쓰고, 실패하면 주소 글자를 선택해 둔다.
    - 결과는 기존 `notice()`로 알린다.
    - '학생 명단·로그인으로'는 닫고 `render('classes')`다.
- 이 화면에는 만들기·바꾸기·멈추기 버튼이 없다. `op:'issue'`·`'stop'`을 부르는 코드가 이 보기 안에 없어야 한다(시험으로 확인).
- 학생 ID·이름·접속 코드는 가져오지도 보이지도 않는다.
- 닫기: Esc, 바깥(흰 칸·버튼 밖 어두운 곳) 누르기, X.
  - 닫으면 포커스를 '학생 QR' 버튼으로 돌린다.
  - 열려 있는 동안 Tab이 보기 안에서만 돈다. 열 때 포커스는 X 버튼이다.
  - 뒤 화면은 `inert`(`#workspace`, `header.app-header`, `footer`)로 하고, 닫으면 푼다.
- 인쇄
  - 지금 `print-entry` 방식처럼 `body`에 클래스(예: `print-student-qr`)를 붙이고 `window.print()`를 부른다.
  - `@media print`에서는 이 보기의 QR·제목·주소만 보인다.
  - 반 로그인 링크 탭에서 인쇄해도 된다(지금 관리 화면에도 QR이 있음).
- 열고 닫는 연출: 바탕 `opacity` 0→1, QR 칸 `scale(.96)→1`, 200ms. 움직임 줄이기면 바로 바뀐다.
- 학생 명단·로그인 화면의 지금 칸은 그대로 둔다(링크 관리 장소). 칸 맨 위에 '칠판에 띄우기' 버튼 하나를 더해 같은 보기를 연다.

### 3. 공통
- 교사만 바꾼다. 학생·보호자 화면과 학생 html은 바꾸지 않는다.
- 새 16진수 색 금지(rgba와 흰색 `rgba(255,255,255,1)`·검정은 QR 라이브러리 기본). 새 문구는 위에 적은 것뿐이다. 파일 줄바꿈은 원래대로.
- `QRCode`가 없으면 QR 대신 '학생 로그인 화면 열기' 링크와 지금 오류 문구를 쓴다.

## 테스트
- 새 시험 `tests/test_student_qr_stage.js`(node, VM과 가짜 DOM. 기존 cloud-*-ui 시험이 쓰는 방식을 찾아 따른다. `grep -rl "cloud-learning-ui" tests`)
  - 주소를 만들 수 있으면 버튼이 보이고, 실패하면 숨는다.
  - 보기를 열면 학생 로그인 탭이 기본이다. `status.active=false`면 반 로그인 탭이 없고, `true`면 있다.
  - 반 로그인 탭에서 주소 글자가 보이지 않고 경고 문구가 있다.
  - 보기 코드에서 `op:'issue'`·`op:'stop'` 호출이 일어나지 않는다(가짜 `api` 기록).
  - Esc로 닫히고 포커스가 버튼으로 돌아간다.
- 정적 시험(`tests/test_design_tokens.py`)
  - 교사 html 머리줄 순서는 `student-qr` → `theme-toggle` → `identity` → `logout`이다. 학생 html은 그대로다.
  - 새 CSS가 교사 범위이고 새 16진수 색이 없다.
- 돌릴 검사
  - 위 새 시험
  - `grep -rlE "cloud-learning-ui|studentSigninTools|class-signin-link|header-user" tests`로 찾은 test_ 시험
  - `node --test tests/test_theme_switch.js tests/test_teacher_nav_lens.js tests/test_teacher_nav_morph.js`
  - `PYTHONPATH=. python tests/test_design_tokens.py`, `PYTHONPATH=. python tests/test_firebase_foundation.py`
  - `node --test tests/test_firebase_cloud_ui.js tests/test_login_next.js`
  - 브라우저 시험은 `NODE_PATH=D:/ThinkGrow-Work/thinkgrow-school-apply/node_modules`
- 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 로컬 서버는 메인 체크아웃 `D:/ThinkGrow-Work/thinkgrow-school-apply`에서 백그라운드로 실행한다.
  - `TG_ROOT='<이 작업 폴더>' python -u tmp/ui-shots/_scripts/run_local_root.py < /dev/null`
  - 표준입력은 꼭 닫는다. 합성 교사는 `python tmp/ui-shots/_scripts/seed_teacher.py`로 만들고, 로그인 값은 보고에 적지 않는다.
  - 바꾸면 서버를 다시 띄운다. `dist/`에 직접 복사하지 않는다.
- 반 로그인 링크가 켜진 학급을 보려면 학생 명단·로그인 화면에서 합성 학급에 '반 로그인 링크 만들기'를 한 번 누른다(로컬 에뮬레이터 합성 데이터라 괜찮음).
- 찍을 화면(저장소 밖 임시 폴더 `…\scratchpad\shots-qrbtn\`)
  - 머리줄: dock, 위 막대, 휴대폰 390·360
  - 보기: 1920×1080 학생 로그인 탭, 반 로그인 탭(경고 보임)
  - 휴대폰 390 보기, 어두운 화면 한 장, 고대비 한 장
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다.

## 건드리지 말 것
- 학생·보호자 화면, 학생 html, 학생 로그인 화면.
- 반 로그인 링크 서버 API와 관리 화면의 만들기·바꾸기·멈추기 동작.
- 테마 스위치·트랙·렌즈·하위 메뉴 동작.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- dock·위 막대·휴대폰에서 '학생 QR' 버튼이 같은 순서·같은 유리 모양으로 있고, 한 번 누르면 칠판용 보기가 열린다(사진).
- 1920×1080에서 QR이 화면 높이의 약 60%이고, 반 로그인 탭은 링크가 켜진 학급에서만 보이며 경고가 있다.
- 보기에 링크 관리 버튼·학생 정보가 없다(시험).
- Esc·바깥·X로 닫히고 포커스가 돌아온다. 로그인 화면과 로컬 모드에서는 버튼이 없다.
