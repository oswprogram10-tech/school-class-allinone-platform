# 작업 카드 LOGINFAST — 교사 로그인 뒤 들판 전환 시간 줄이기

근거: `docs/design/ui-issues-2026-11-21.md` 5번 셋째 줄(로그인 전환 5~9초).
사용자 결정(2026-11-22): 방안 1(두 번째 로그인부터 대시보드 먼저) + 방안 2(장면 미리 만들기)로 줄인다. 착륙 연출 길이(2.1초)는 바꾸지 않는다.

## 지금 상태 (검수자 측정, 로컬, 1280×800, 창 있는 Chrome)
- 로그인 버튼부터 대시보드가 보일 때까지: 첫 로그인 6.5초, 파일이 캐시에 있으면 5.3초.

| 구간 | 걸린 시간 | 내용 |
|---|---|---|
| 로그인 카드 | 0 → 약 2.7초 | 서버 응답 0.1초, 대시보드 자료 1.3초에 준비. 이후 "로그인했어요"와 카드 키우기(`login-leaf.js` success) |
| 장면 만들기 | 약 2.7 → 4.4초 | `play()` → `ensureWorld()` → `createMeadowScene()` 동기 실행(긴 작업 약 840ms) + 첫 그리기(셰이더 컴파일 등, 긴 작업 약 850ms) |
| 착륙 연출 | 4.4 → 6.5초 | `meadow-scene.js` `T.reveal = 2.1`초에 대시보드 공개 |

- 측정 스크립트: `tmp/ui-shots/_scripts/time_login.cjs`(검수자가 돌린다).

## 목표
- 그 기기에서 **그날 첫 로그인**은 지금처럼 전체 연출을 보여 준다. 다만 장면을 미리 만들어 대시보드가 약 5초 안에 보이게 한다.
- **같은 날 두 번째 로그인부터**는 연출 없이 대시보드를 바로 보여 준다(목표 2초 이하). 들판은 준비되는 대로 대시보드 뒤에서 서서히 나타난다.

## 구현 결정

### 1. 빠른 입장 (같은 날 두 번째부터)
- `학생용_프로그램/teacher-meadow.js`
  - 새 함수 `introDue()`를 `window.TeacherMeadow`에 내보낸다. 아래를 모두 만족할 때만 `true`다.
    - `enabled()`가 참이다(3D 사용 가능, 끄기·고대비 아님).
    - `pref() === 'on'`이다('still'·'off'면 연출하지 않는다).
    - `prefers-reduced-motion: reduce`가 아니다.
    - `localStorage['thinkgrow-meadow-intro-day']`가 오늘(기기 시계 기준 `YYYY-MM-DD`)이 아니다.
  - localStorage를 읽지 못하면(예외) `true`를 돌려준다. 지금처럼 연출하는 쪽으로 둔다.
  - `play()`에서 실제로 `w.playLanding(...)`을 부르기 직전에 오늘 날짜를 저장한다. 저장 실패는 무시한다. 3D가 없어 사진으로 떨어지는 경로에서는 저장하지 않는다.
- `학생용_프로그램/essay.js` 로그인 처리(`$('login-form').onsubmit`, 6343행 부근)
  - 교사 연출 조건(`leaf && !resumeSession && authenticated?.role === 'teacher'`)에서 `TeacherMeadow.introDue?.()`가 `false`이면 빠른 입장을 쓴다. `TeacherMeadow`가 없으면 대시보드 자료가 준비되는 즉시 화면을 넘긴다.
  - 빠른 입장은 `loginIntro = { reveal: Promise.resolve(), leaf }`다.
    - `playTeacherLoginSuccess`와 `TeacherMeadow.play()`를 부르지 않는다.
    - 그러면 기존 `finishLoginView`가 자료가 준비된 뒤 로그인 화면을 감춘다. 이어서 `leaf.close()`, 대시보드 등장 효과(`auth-reveal`), `TeacherMeadow.resume()`으로 배경 시작이 그대로 일어난다.
    - "로그인 중" 화면은 대시보드가 뜰 때까지 남는다. 빈 로그인 칸이 잠깐 다시 보이면 안 된다.
- 들판이 대시보드 뒤에서 나타날 때(`startBackground` → `toBackground`)는 캔버스가 갑자기 뜨지 않게 한다.
  - 불투명도 0에서 1로 약 0.6초 동안 서서히 바뀌게 한다.
  - `login-leaf.css`의 `.teacher-meadow-canvas` 규칙 옆에 새 클래스(예: `is-fading-in`)를 둔다. 움직임 줄이기에서는 전환 없이 바로 보인다.
  - 전체 연출 경로(`play()` → `toBackground`)는 지금처럼 바로 바뀐다.

### 2. 장면 미리 만들기와 끊김 줄이기
**2-1. 먼저 잰다 (커밋하지 않음)**
- `createMeadowScene` 안 큰 덩어리마다 `performance.now()`로 시간을 잰다. 덩어리는 하늘·구름, 땅, 먼 나무, 나무·잎, 내 잎, 소품, 잔디·들꽃, 비·눈, 첫 그리기다.
- 결과 표를 보고에 넣는다.
- 브라우저는 로컬 서버가 필요하다. 아래 "확인 방법"을 본다.

**2-2. 장면 만들기를 쪼갠다**
- `meadow-scene.js`의 `createMeadowScene(canvas, opts)`를 `async`로 바꿔 `Promise<world>`를 돌려준다.
- 2-1에서 잰 덩어리 경계마다 `await yieldTask()`를 넣는다. 목표는 한 번에 막는 시간이 이 PC에서 약 150ms 이하가 되는 것이다.
  - `yieldTask = () => new Promise(r => setTimeout(r, 0))`.
  - `requestAnimationFrame`은 쓰지 않는다. 숨은 탭에서 멈추기 때문이다.
- 고리 안(풀 배치 등)을 쪼개는 것은 경계만으로 150ms를 못 맞출 때만 한다. 그때도 결과 모양(배치·난수 순서)이 바뀌면 안 된다.
- 렌더 루프를 시작하기 전(`loopState()` 직전)에 `await renderer.compileAsync?.(scene, camera)`를 try/catch로 부른다. 실패하면 넘어간다. 첫 그리기의 긴 작업이 줄었는지 2-1처럼 재서 보고한다.
- 만드는 도중 취소될 수 있다. `opts.signal`(AbortSignal) 또는 `opts.isCancelled()`를 받아 매 `await` 뒤에 확인한다. 취소되면 지금까지 만든 것을 정리(`renderer.dispose()`, 만든 geometry·material dispose)하고 `null`을 돌려준다.

**2-3. teacher-meadow.js가 미리 만든다**
- `ensureWorld(mod)`를 비동기로 바꾼다.
  - 한 번만 만들도록 `worldPromise`를 공유한다. `prepare()`·`play()`·`startBackground()`가 같은 약속을 기다린다.
  - 캔버스는 `is-preparing` 클래스로 넣는다. `login-leaf.css`에서 `opacity: 0; z-index: -1; pointer-events: none`이다. `play()`에서 `is-preparing`을 빼고 `is-intro`를 붙인다.
- 새 함수 `prepare()`를 `TeacherMeadow`에 내보낸다.
  - `introDue()`가 참일 때만 `preload()` → `ensureWorld()`를 시작하고, 날씨 요청(`fetchWeather()`)도 미리 시작해 저장한다.
  - 다 만들면 `world.setPaused(true)`로 멈춰 둔다(`playLanding`이 다시 움직인다).
  - `play()`는 미리 시작한 날씨 약속이 있으면 그것을 쓴다.
- `essay.js`: 전체 연출 경로에서 `api('login')` 성공 직후(`playTeacherLoginSuccess` 부르기 전)에 `TeacherMeadow.prepare?.()`를 부른다. 이렇게 하면 장면 만들기가 대시보드 자료를 기다리는 시간, 카드 연출 시간과 겹친다.
- `cancel()`·`teardown()`은 만드는 중인 장면도 취소한다(2-2의 취소 신호). 그 뒤 캔버스가 남지 않아야 한다.
- 기존 동작은 그대로 둔다: 4초 상한(`REVEAL_LIMIT_MS`), 건너뛰기(클릭·Esc·Enter·Space), 사진 대체, 성능 단계 감시.

### 3. 공통
- 새 16진수 색은 쓰지 않는다. 새 문구는 없다.
- `teacher-meadow.js` 맨 위 주석에 빠른 입장과 `prepare()`를 한 줄씩 적는다.
- 파일 줄바꿈은 원래대로 둔다.

## 테스트
- `tests/test_teacher_meadow_reveal.js`(가짜 장면 VM)에 더한다.
  - `introDue()`: 처음 `true` → 착륙 시작 뒤 같은 날 `false` → 날짜가 바뀌면 `true`. 'still'이면 `false`. localStorage 예외면 `true`.
  - `prepare()` 뒤 `play()`: `createMeadowScene`이 한 번만 불린다.
  - 만드는 중 `cancel()`: 장면이 정리되고 캔버스에 `is-intro`·`is-background`가 붙지 않는다.
  - 가짜 `createMeadowScene`이 약속을 돌려줘도(비동기) 기존 두 시험이 통과한다.
- `tests/test_meadow_glass_drops.js`: `createMeadowScene`이 async로 바뀐 것에 맞춘다.
- 로그인 처리를 VM으로 다루는 시험이 있으면(`grep -rln "playTeacherLoginSuccess\|startTeacherLoginLeaf\|LoginLeaf" tests`) 빠른 입장 경우를 하나 더한다.
  - `introDue()`가 `false`면 `TeacherMeadow.play`를 부르지 않는다.
  - `leaf.close`는 대시보드가 뜬 뒤 불린다.
  - 다루기 어려우면 건너뛰고 보고한다.
- 돌릴 검사:
  - `node --test tests/test_teacher_meadow_reveal.js` (파일 머리의 실행법이 다르면 그것을 따른다)
  - `node tests/test_meadow_glass_drops.js` (같음)
  - `grep -rln "teacher-meadow\|meadow-scene\|login-leaf" tests`로 찾은 나머지 node·python 시험
  - `node tests/test_firebase_cloud_ui.js`
- 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 2-1 측정에 브라우저가 필요하다. 로컬 서버를 띄우려면 메인 체크아웃에서 아래를 백그라운드로 실행한다.
  - `TG_ROOT='<이 작업 폴더>' python -u tmp/ui-shots/_scripts/run_local_root.py < /dev/null`
  - 표준입력은 꼭 닫는다.
  - 준비되면 `python tmp/ui-shots/_scripts/seed_teacher.py`로 합성 교사를 만든다.
- 측정은 `node tmp/ui-shots/_scripts/time_login.cjs headed`다. 끝나면 서버를 끈다.
  - 장면 안 구간 시간은 임시 `console.log`로 재고, 커밋 전에 지운다.
- 비밀번호 같은 값은 보고에 적지 않는다.

## 건드리지 말 것
- 착륙 연출 시간표(`T`), 로그인 잎 연출 시간(`MIN_WAIT_MS` 등), 학생 로그인(`student-launch.js`).
- 장면의 모양(배치, 색, 난수 순서).
- `essay.css`, 다른 화면, 서버 코드.
- `dist/`, `graphify-out/`, `tmp/`(측정 스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 같은 날 두 번째 로그인: 연출 없이 대시보드가 약 2초 안에 뜨고, 들판이 뒤에서 서서히 나타난다(검수자 측정).
- 그날 첫 로그인: 연출은 그대로이고 대시보드가 지금(6.5초)보다 1초 이상 빨리 뜬다(검수자 측정).
- 보고에 2-1·2-2 측정 표가 있다.
