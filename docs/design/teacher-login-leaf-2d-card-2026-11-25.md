# 작업 카드 LEAF-2D — 교사 로그인 중 화면: 잎 움직임, 카드 확대, 선 그림 배경 (2026-11-25)

- **계획:** `docs/design/teacher-login-leaf-motion-plan-2026-11-23.md`의 '바꿀 방향' 1·2·3 (먼저 끝까지 읽는다). 카드 나누기의 L1·L2·L3이다.
- **시안(움직임·그림의 기준):** `D:\ThinkGrow-Work\design-drafts\teacher-login-leaf-motion-2026-11-23.html`
  - 187~416행: 잎 SVG, 카드 크기(`RECT`), 선 그림 조각 함수(`hanok`, `choga`, `doldam`, `sonamu`, `gamnamu`, `jangdok`, `sotdae`, `jeongja`, `tap`, `dari`, `kiteKid`, `boat`, `galdae`, `ridge`)와 `buildScene()`
  - 449~523행: '바꾼 뒤' 잎(`wander`, `guideEnter`, `stepNext`). 이 식을 옮기는 것이 L1이다.
  - `<style>` 안의 선 그림·층·낮밤(`data-time`) 규칙
- **요청(2026-11-25):** "버튼 유리와 로그인 잎 연출의 구현이 아직 안 된 거라고? 그럼 지금 해줄 수 있어?"
- **정해진 것(2026-11-25):** 배경의 낮·밤은 "1번" = 들판 시각에 맞춘다. 배경 속 사람은 시안 그대로(연 날리는 아이, 사공)만 둔다.
- **커밋 이름:** `LEAF-1:`(잎 움직임), `LEAF-2:`(카드 확대), `LEAF-3:`(선 그림 배경). 세 커밋으로 나눈다.

## 범위

- **바꾸는 파일:** `학생용_프로그램/login-leaf.js`, `학생용_프로그램/login-leaf.css`, 새 파일 `학생용_프로그램/login-leaf-scene.js`, `교사용_프로그램/essay.html`(새 파일을 `login-leaf.js` 바로 앞에 `defer`로 넣는다), 시험 파일.
- **건드리지 말 것:**
  - 학생·학부모 로그인. `login-leaf.js`는 교사 페이지만 싣는다(`교사용_프로그램/essay.html`). 학생·학부모 페이지에 싣지 않는다.
  - `teacher-meadow.js`, `meadow-scene.js`(3D 쪽은 다음 카드 LEAF-3D에서 한다).
  - `essay.js`의 `startTeacherLoginLeaf`가 쓰는 약속: `LoginLeaf.start({host, onRetry, onForgot, onResubmit})` → `{host, success(), fail(error), close()}`, `LoginLeaf.MIN_WAIT_MS`. 이름과 뜻을 바꾸지 않는다. 옵션을 더하는 것은 된다.
  - 안내 글자와 버튼('로그인 중', '로그인했어요', '로그인하지 못했어요', '다시 입력하기', '비밀번호를 잊었어요', '다시 시도하기', 느린 연결 안내)과 실패 뒤 초점·Esc 동작.
  - 움직임 줄이기·고대비의 지금 모습(`still`): 카드 확대도, 배경도, 잎 비행도 없다. 지금 코드의 `still` 경로를 그대로 둔다.

## 구현 결정

### LEAF-1: 잎 움직임 (`login-leaf.js`)

1. **속도를 가진 잎 하나.** 잎이 위치 `p`와 속도 `v`를 갖고, 길잡이 점 `g`를 감쇠 스프링으로 따라간다(시안 508~512행: 강성 `om`=11, 감쇠 `1.8*om`, 8ms 이하로 나눠 적분). `enter`·`hover`·`exit`·`fall`은 길잡이만 바꾼다. 단계가 바뀔 때 `p`와 `v`를 다시 정하지 않는다.
2. **단위:** 시안의 `W`·`H`는 화면 크기다. 실제 코드에서는 `innerWidth`·`innerHeight`, `sc = W / 1280`. `s`는 지금의 `stageBox()`에 해당한다. 시간은 초, `dt`는 `Math.min(.05, …)`로 자른다.
3. **들어올 때:** 화면 왼쪽 바깥(`x = -.05*W`)에서 이미 속도를 가진 채 들어온다(시안 461~464행). 0.95초 안팎.
4. **나는 동안:** `wander()` 자리에서 위아래로 출렁인다. 기울기는 속도에서 계산하고(513~519행), 폭을 좁혔다 넓혀 뒤집히는 모습을 낸다(520행). 잎끝은 오른쪽.
5. **성공(`exit`):** 0.16초 살짝 내려앉았다가, 움직이던 방향에서 이어 오른쪽 위로 나간다(479~491행). 나가는 데 걸리는 시간은 0.9초 안팎.
   - **나가며 크기:** 새 옵션 `opts.exitScale`(기본값 1). 1이면 크기를 바꾸지 않는다. 다음 카드(LEAF-3D)에서 1.5를 넘긴다. 이 카드에서는 `essay.js`를 고치지 않는다.
6. **실패(`fall`):** 멈칫 → 시듦 → 좌우로 미끄러지며 떨어진다(493~501행). 바닥에 닿은 뒤 지금처럼 `is-landed`로 카드 안에 붙고 먼지(`dust`)가 인다.
7. **`success()`가 끝나는 때:** 지금은 `EXPAND_MS`(520ms)와 `exit`가 모두 끝날 때 resolve한다. 바꾼 뒤에는 잎이 화면 밖으로 나가고 카드가 화면을 다 채운 때 resolve한다. 걸리는 시간을 보고에 적는다(지금 약 0.64초 → 바꾼 뒤 몇 초인지).
8. **시험용 내보내기:** DOM 없이 돌릴 수 있게 순수 계산을 `LoginLeaf._test`로 내보낸다: 스프링 한 걸음, 각 단계의 길잡이 함수, 폭·기울기 계산. `MIN_WAIT_MS`는 그대로 둔다.

### LEAF-2: 카드 확대 (`login-leaf.js`, `login-leaf.css`)

1. **로그인 버튼을 누르면** 입력 화면이 사라진 뒤(`SWAP_MS`) 카드가 화면 가까이 커진다. 여백은 PC 20px, 너비 700px 이하 12px. 둥근 모서리는 유지한다. 커지는 시간 0.36초, `cubic-bezier(.7, 0, .3, 1)`.
   - 방법은 지금 `success()`가 쓰는 것과 같다: 카드를 지금 자리에 `position: fixed`로 띄운 뒤 `top/left/width/height`를 바꾼다. `HOST_STYLE_KEYS`로 원래 값을 되돌린다.
   - 카드가 빠진 자리가 접히지 않게 한다(자리 지킴 요소를 넣거나 부모 높이를 고정). `close()`에서 함께 치운다.
2. **무대:** 큰 카드 전체가 잎의 무대다. '로그인 중' 글자는 카드 아래쪽 가운데에 둔다.
3. **성공하면** 남은 여백만 채운다(0.3초, 모서리 0). 지금의 `is-expanding` 빛 번짐은 그대로 쓴다.
4. **실패하면** 큰 카드 안에서 안내와 버튼이 나온다. 안내 묶음은 카드 가운데에 두고 너비는 지금 카드 너비(최대 420px)로 제한한다.
5. **'다시 입력하기'·Esc·'비밀번호를 잊었어요'·'다시 시도하기':** 카드가 0.22초에 원래 자리·크기로 줄어든 뒤 `close()`한다. 그 뒤에 `onRetry`/`onForgot`/`onResubmit`을 부른다. 줄어드는 동안 두 번 눌러도 한 번만 동작한다.
6. **창 크기가 바뀌면** 큰 카드가 여백을 다시 맞춘다.

### LEAF-3: 선 그림 배경 (`login-leaf-scene.js`, `login-leaf.css`)

1. **새 파일 `login-leaf-scene.js`:** `window.LoginLeafScene = { build(time), dayOrNight(hour) }`.
   - `build(time)`은 시안 `buildScene()`의 결과(층으로 나뉜 SVG 묶음)를 담은 요소 하나를 돌려준다. 조각 함수들을 그대로 옮긴다.
   - **`el`이라는 이름의 함수를 만들지 않는다**(`tests/test_prod_bugfix_ui.js`가 파일별로 `el(` 쓰임을 검사한다). 시안처럼 `pth`, `h` 같은 다른 이름을 쓴다.
   - `LoginLeafScene`이 없으면 `login-leaf.js`는 배경 없이 지금처럼 동작한다(파일이 늦게 오거나 빠져도 로그인은 된다).
2. **낮·밤 = 들판 시각.** 3D 들판은 기기 시각으로 해 높이를 정한다(`meadow-scene.js`의 `sunState`: `elev = 60 * sin(π (h - 6) / 12)`). 같은 식으로 `elev >= 0`이면 낮, 아니면 밤이다. 곧 `6 <= h < 18`이 낮이다. `dayOrNight(hour)`는 `'day'` 또는 `'night'`를 돌려주고, 배경 요소에 `data-time`으로 붙인다. `LoginLeaf.start`는 시험·확인을 위해 `opts.hour`를 받으면 그 시각을 쓴다.
3. **화풍:** 시안 그대로. 낮은 한지색 바탕에 가는 먹선과 몇 가지 색 점, 밤은 남색 바탕에 밝은 선과 불 켜진 창·달.
4. **흐름:** 층마다 가로로 이어 붙은 조각을 `transform: translate3d`로만 옮긴다(먼 산 느리게, 마을 중간, 앞쪽 갈대·장독 빠르게, 하늘의 바람 줄기 빠르게). 빠르기는 잎 단계에 맞춘다(시안 `setScroll`): 들어오는 동안 0→1, 나는 동안 1, 성공하면 1.6까지, 실패하면 0.45초에 0으로 멈추고 색이 바랜다.
5. **작은 움직임:** 초롱·연 흔들림, 새 날갯짓, 배 까딱임, 굴뚝 연기, 갈대 눕기. CSS 애니메이션으로 하고 `transform`·`opacity`만 쓴다.
6. **놓는 자리:** 큰 카드 안, 잎과 글자 아래 층. 카드 밖으로 넘치지 않는다(`overflow: hidden`). `aria-hidden="true"`.
7. **성능:** 탭이 가려지면(`document.hidden`) 멈춘다. `close()`에서 요소와 타이머를 모두 치운다. SVG 요소 수와 층 수를 보고에 적는다. `filter`, `backdrop-filter`는 배경에 쓰지 않는다.
8. **색:** `login-leaf.css`에 색 규칙을 검사하는 시험이 있는지 먼저 확인한다. 있으면 그 규칙을 따르고, 선 그림 색은 `login-leaf.css` 맨 위에 `--lls-*` 변수로 모은다.
9. **배포 파일 목록:** `login-leaf.js`가 들어 있는 목록(오프라인 캐시, 묶음, 호스팅 준비 스크립트, 교실 PC판 서버의 정적 파일 목록)을 찾아 새 파일도 같은 자리에 넣는다. `scripts/firebase_prepare.py`가 찾는 문자열은 바꾸지 않는다.

## 시험

- 새 시험 `tests/test_login_leaf_motion.js` (node:test, DOM 없이 `vm`으로 `login-leaf.js`·`login-leaf-scene.js`를 불러 `_test`와 `dayOrNight`만 쓴다):
  - 단계를 `enter → hover → exit`로 바꾸며 16ms씩 돌릴 때, 한 걸음의 위치 변화가 바로 앞 걸음의 3배를 넘지 않는다(덜컥임 없음). `hover → fall`도 같다.
  - `exit`가 끝나면 잎이 화면 오른쪽 바깥·위쪽에 있다. `fall`이 끝나면 바닥 높이에 있고 속도가 거의 0이다.
  - `exitScale` 기본값에서 크기가 1로 남는다. 1.5를 주면 끝에서 1.5다.
  - `dayOrNight(5.9)='night'`, `(6)='day'`, `(17.9)='day'`, `(18)='night'`.
  - `교사용_프로그램/essay.html`에서 `login-leaf-scene.js`가 `login-leaf.js`보다 먼저 나오고, 학생·학부모 페이지에는 둘 다 없다.
  - `login-leaf.js`에 `prefers-reduced-motion`과 `theme-high-contrast` 확인이 남아 있고, `still`일 때 카드 확대·배경을 만들지 않는 분기가 있다(정적 확인).
- 돌릴 것(하나씩, 겹치지 않게):
  - `node --test --test-concurrency=1 tests/test_login_leaf_motion.js tests/test_teacher_meadow_reveal.js`
  - `node --test --test-concurrency=1 tests/test_prod_bugfix_ui.js` (알려진 무관한 실패: 'el(label, text, control) misuse is gone')
  - `python -B -m unittest discover -s tests -p "test_design_tokens.py"` (알려진 무관한 실패: `test_cloud_games_uses_essay_tokens_and_theme`)
  - `leaf-login`·`login-leaf`·`LoginLeaf`를 찾는 다른 시험이 있으면 함께 돌리고, 바뀐 약속에 맞게 고친다(시험을 지우지 않는다).
- 화면 확인(로컬 서버, 녹화·스크린샷)은 검수자가 한다. 서버와 브라우저를 띄우지 않는다.

## 완료 조건

- 로그인 버튼을 누르면 카드가 커지고, 그 안에서 선 그림 배경이 흐르며 잎이 속도가 끊기지 않고 난다.
- 성공하면 잎이 이어서 오른쪽 위로 나가고 카드가 화면을 채운다. 실패하면 배경이 멈추고 잎이 시들어 떨어지며, '다시 입력하기'로 카드가 원래 크기로 돌아온다.
- 낮·밤이 기기 시각(6시~18시 낮)에 따라 바뀐다.
- 움직임 줄이기·고대비에서는 지금과 같다.
- 위 시험이 통과한다(알려진 실패 제외).
