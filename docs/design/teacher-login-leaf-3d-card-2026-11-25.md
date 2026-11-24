# 작업 카드 LEAF-3D — 교사 로그인 성공 뒤 3D 장면: 잎 클로즈업, 나무 반 바퀴, 착지, 2D와 잇기 (2026-11-25)

- **계획:** `docs/design/teacher-login-leaf-motion-plan-2026-11-23.md`의 '바꿀 방향' 4·5·6, '시간', '구현할 때 볼 것' (먼저 끝까지 읽는다). 카드 나누기의 L4·L5·L6이다.
- **앞 카드:** `docs/design/teacher-login-leaf-2d-card-2026-11-25.md`(LEAF-1~3, 같은 브랜치에 이미 들어 있다). `LoginLeaf.start`의 `opts.exitScale`을 이 카드에서 쓴다.
- **시안(길·카메라·시간의 기준):** `D:\ThinkGrow-Work\design-drafts\teacher-login-leaf-motion-2026-11-23.html` 537~690행.
  - `treeT`(시간표), `helix`(잎이 나무를 도는 길), `camPose(k, 'follow')`(함께 도는 카메라), `introFrame`·`leafIntro`·`introPose`(잎 클로즈업에서 물러나기), `smoother`, `K_IN`, `entryOffset`·`leafNext`
  - 시안의 나무는 원점에 있고 길이 단위가 실제 장면과 다르다. 시안의 **`mode === 'follow'`** 쪽만 쓴다.
- **정해진 것:** "카메라가 함께 도는 걸로 할게." / 나무 위치와 마지막 화면 구도는 기존 그대로(`meadow-scene.js`의 `TREE`, `WIDE`는 바꾸지 않는다) / 클로즈업 2.2초, 비행 2.6초.
- **커밋 이름:** `LEAF-4:`(3D 착륙 바꾸기), `LEAF-5:`(2D와 3D 잇기). 두 커밋으로 나눈다.

## 범위

- **바꾸는 파일:** `학생용_프로그램/meadow-scene.js`(착륙 연출 부분만), 새 파일 `학생용_프로그램/meadow-landing-path.js`, `학생용_프로그램/teacher-meadow.js`(`REVEAL_LIMIT_MS`, 확인용 훅, 잇기), `학생용_프로그램/essay.js`(`startTeacherLoginLeaf` 부근만), `학생용_프로그램/login-leaf.js`·`login-leaf.css`(잇기에 필요한 만큼), 관련 CSS(`is-intro`·`is-visible` 전환), 시험.
- **건드리지 말 것:**
  - `TREE`, `WIDE`, 나무·들판·날씨·창유리 효과를 만드는 코드. 착륙이 끝난 뒤의 장면(대시보드 뒤 배경)은 지금과 한 픽셀도 달라지면 안 된다.
  - 마지막 자세: 착륙이 끝나거나 건너뛰면(`skip()`) 지금처럼 `setCam(WIDE, WIDE, 0); heroFlight(1)`과 같은 결과여야 한다. 잎이 앉는 자리(`heroRest`)를 바꾸지 않는다.
  - 빠른 입장(같은 날 두 번째 로그인부터 연출 없음), 움직임 줄이기(`reduced`), 고대비, 3D를 못 쓸 때의 사진 대체, 클릭·Esc·Enter·Space 건너뛰기. 모두 지금 동작 그대로다.
  - 학생·학부모 화면, `scripts/firebase_prepare.py`가 찾는 문자열.

## 구현 결정

### LEAF-4: 3D 착륙 (`meadow-landing-path.js`, `meadow-scene.js`)

1. **순수 계산은 새 모듈로.** `meadow-landing-path.js`(ES 모듈, three.js에 기대지 않음, 벡터는 `[x, y, z]` 배열)에 아래를 둔다. `meadow-scene.js`가 `import`해서 쓰고, 시험은 node에서 바로 불러 쓴다.
   - `landingTimeline({intro = 2.2, fly = 2.6})` → `{in0: .25, in1, fly0, fly1, out0, out1, reveal, end}` (시안 `treeT`의 follow 식: `in1 = in0 + intro`, `fly1 = in1 + fly`, `out0 = fly1 + .3`, `out1 = fly1 + 1.2`, `reveal = fly1 + .85`, `end = fly1 + 1.45`). 대시보드는 약 5.9초에 보인다.
   - `makeLandingPath({tree, perch, rest, close, wide, sweep})` → `{leafAt(t), camAt(t), ...}`. `t`는 착륙 시작부터의 초.
   - 시안의 식을 그대로 옮기되 좌표를 실제 장면에 맞춘다: 나무 축은 `tree`(x, z), 앉는 자리의 극좌표(`RP`, `THP`, `YP`)는 실제 `rest`(= `heroRest.position`)에서 계산한다. 시안의 길이 상수(반지름 8.5·16·6.6, 높이 10.5·5.5 등)는 `RP / 3.9` 비율로 늘이거나 줄이고, 수관 가운데 높이는 실제 나무에서 잡는다.
2. **도는 방향과 끝 자세.** 카메라가 도는 방향은 끝에서 지금의 `CLOSE` 자리에 닿는 쪽으로 정한다(실제 `CLOSE`의 방위각이 앉는 자리보다 어느 쪽인지 보고 부호를 고른다). 비행이 끝나는 순간(`t = fly1`) 카메라는 지금의 `CLOSE`(위치·시선·화각 26)와 **정확히 같아야 한다.** 그래야 확대 화면에서 가리는 잎을 뺀 처리(`blocksView`)가 그대로 맞고, 그 뒤 `CLOSE → WIDE`로 물러나는 지금 코드를 그대로 쓴다.
3. **도는 양.** `sweep` 기본값은 `Math.PI`(반 바퀴)다. 지금 장면은 고정 카메라 기준으로 만들었다. 먼저 장면 코드를 읽어, 도는 동안 카메라가 보게 되는 방향에 무엇이 있는지 확인해 보고한다: 땅과 풀의 범위, 먼 산·나무·구름·하늘 돔이 360도인지, 해·달 방향, 카메라 쪽에서만 맞게 보이는 것(빌보드, 한쪽만 그린 면, 시야 밖이라 뺀 것). 빈 곳이 보이는 구간이 있으면 `sweep`을 그 직전까지 줄이고, 줄인 값과 이유를 보고한다. 장면에 물체를 더하지 않는다.
4. **잎 클로즈업에서 물러나기(`in0`~`in1`, 2.2초).** 시안 `introPose`·`leafIntro`. 카메라는 잎 바로 뒤·바깥쪽·조금 아래에서 시작하고, 잎은 화면 왼쪽 아래 바깥에서 들어와 약 0.65초에 가운데에 온다. 그때 잎이 화면 높이의 3분의 1쯤 되도록 처음 거리를 실제 잎 크기(`heroLeaf`의 크기 × `scale 0.6`)와 화각에서 계산한다. 나머지 시간 동안 카메라가 잎과 함께 날면서 거리만 같은 비율로 벌린다. 물러난 끝이 도는 카메라의 시작 자리(`camAt(fly0)`)와 이어진다.
5. **나무를 돌며 착지(`fly0`~`fly1`, 2.6초).** 시안 `helix`·`camPose`. 처음에 빠르고 점점 느려진다. 좌우 흔들림은 가지에 가까울수록 준다. 앞 절반은 나무 전체가 보이고 뒤 절반에서 가지로 다가간다. 끝에서 한 번 떠올랐다 내려앉는다(시안 `helix`의 마지막 14%).
6. **잎의 자세.** 나는 동안 잎끝이 진행 방향을 향하고, 길이 휘는 쪽으로 기운다. 지금의 휘청임(`heroShape`)은 나는 동안 약하게 유지한다. 앉은 뒤 0.5초 안팎 동안 잎이 한두 번 흔들리다 멎는다(감쇠 흔들림). 끝 자세는 `heroRest`와 같다. 가지 흔들림은 장면에 가지별 흔들림 값이 이미 있을 때만 쓰고, 없으면 잎만 흔든다(보고).
7. **`meadow-scene.js` 쪽.** `T`, `heroFlight`, `runAnim`의 `landing` 분기를 새 길로 바꾼다. 카메라는 프레임마다 `camAt(t)`로 직접 놓고, `out0`부터는 지금처럼 `setCam(CLOSE, WIDE, easeInOut(...))`. 전환은 지금처럼 실제 시간(`dtRaw`)으로 진행한다. `playLanding`, `skip`, `setView`의 약속은 그대로다.
8. **확인용 훅.** `world.debugLanding(seconds)`: 착륙 연출을 그 시각의 한 장면으로 멈춰 그린다(`onReveal`·`onDone`을 부르지 않는다). `teacher-meadow.js`에는 주소에 `?meadow-debug=1`이 있을 때만 `window.TeacherMeadow.debugLanding(seconds)`를 연다(장면을 만들고 캔버스를 보이게 한 뒤 그 장면을 그린다). 주소에 그 값이 없으면 이 함수는 없어야 한다.
9. **`REVEAL_LIMIT_MS`:** 4000 → 8500(`reveal` 5.9초 + 여유). 주석의 '2.6초'도 고친다.
10. **성능.** 프레임마다 새 객체를 만들지 않는다(벡터를 다시 쓴다). 낮은 성능 단계에서도 연출 시간은 같아야 한다.

### LEAF-5: 2D와 3D 잇기 (`essay.js`, `teacher-meadow.js`, `login-leaf.js`, CSS)

1. **나가며 커지기.** `startTeacherLoginLeaf`에서 `LoginLeaf.start`에 `exitScale`을 넘긴다: 3D 연출을 할 때(`TeacherMeadow.introDue()`가 참이고 움직임 줄이기·고대비가 아니고 3D를 쓸 수 있을 때) 1.5, 아니면 1.
2. **빈 시간 0.3초 안팎.** 지금은 2D 잎이 나간 뒤 흰 빛 0.52초, 장면이 떠오르는 0.35초, 잎이 보이기까지 0.5초가 이어진다. 바꾼 뒤에는 2D 잎이 화면 밖으로 나간 때부터 3D 잎이 화면에 들어오는 때까지가 0.35초 이하가 되게 한다(장면이 미리 준비된 경우). 흰 빛이 걷히는 중에 잎이 먼저 보여도 된다.
   - 먼저 `success()` → `TeacherMeadow.play()` → `playLanding()` → 캔버스 `is-visible` 전환의 지금 순서와 시간을 읽고, 어디를 겹치거나 줄일지 정한다. 흰 빛을 더 오래 두는 것보다 잎 없는 시간을 줄이는 쪽을 먼저 찾는다.
   - 재려면: `performance.mark('tg-leaf-2d-out')`(2D 잎이 화면 밖으로 나간 때), `performance.mark('tg-leaf-3d-in')`(3D 잎이 처음 그려진 프레임)을 남긴다.
   - 장면이 아직 준비되지 않았으면(`prepare()`가 덜 끝남) 지금처럼 기다린다. 이때 잎 없는 시간이 길어지는 것은 받아들인다(보고에 적는다).
3. **들어오는 자리와 빠르기.** 3D 잎은 화면 바깥(왼쪽 아래)에서 들어온다. 화면 안에서 갑자기 나타나지 않는다. 2D 잎이 나갈 때의 화면상 빠르기와 비슷하게 들어온다(LEAF-4의 4번 값으로 맞춘다).
4. **색과 크기.** 2D 잎이 나갈 때의 화면상 크기(1.5배)와 3D 잎의 처음 크기(화면 높이의 3분의 1)가 크게 어긋나지 않는지 계산해 보고한다. 낮의 3D 잎 색(`heroLeaf` 재질 색)과 2D 잎의 초록이 크게 다르면 2D 잎의 색을 3D 쪽에 가깝게 맞춘다(`login-leaf.js`의 `COLORS[0]`). 시든 색은 그대로 둔다.
5. **빠른 입장.** 같은 날 두 번째 로그인부터는 3D 연출이 없다. 이때 `exitScale`은 1이고 나머지는 지금과 같다.

## 시험

- 새 시험 `tests/test_meadow_landing_path.js` (node:test, `meadow-landing-path.js`를 직접 불러 쓴다. 장면 값은 실제와 비슷한 숫자를 넣는다):
  - `landingTimeline()`의 값: `in0 .25`, `in1 2.45`, `fly1 5.05`, `reveal 5.9`, `end 6.5`.
  - `t`를 16ms씩 올릴 때 잎 위치와 카메라 위치가 한 걸음에 튀지 않는다(구간이 바뀌는 `in1`, `fly1` 앞뒤 포함).
  - `camAt(fly1)`이 `close`와 같다(위치·시선·화각, 오차 1e-6). `leafAt(fly1)`과 그 뒤가 `rest`와 같다.
  - 클로즈업 구간(`in0 + .65` ~ `in1`)과 비행 구간 내내 잎이 카메라 화면 안에 있다(투영한 좌표가 가로·세로 ±1 안, 화면비 16:9와 9:19.5 둘 다).
  - 클로즈업에서 잎이 가장 클 때 화면 높이의 25~45%다.
  - `sweep`을 줄여도 위 조건이 지켜진다.
- 고칠 시험: `tests/test_teacher_meadow_reveal.js`(시간·한도 값이 바뀐다. 시험을 지우지 않고 새 값에 맞춘다), `tests/test_login_leaf_motion.js`(`exitScale` 넘기기 정적 확인 추가).
- 돌릴 것(하나씩, 겹치지 않게):
  - `node --test --test-concurrency=1 tests/test_meadow_landing_path.js tests/test_teacher_meadow_reveal.js tests/test_login_leaf_motion.js tests/test_meadow_glass_drops.js`
  - `meadow-scene`·`teacher-meadow`·`playLanding`을 찾는 다른 시험이 있으면 함께 돌린다.
  - `python -B -m unittest discover -s tests -p "test_design_tokens.py"` (알려진 무관한 실패: `test_cloud_games_uses_essay_tokens_and_theme`)
- 새 파일 `meadow-landing-path.js`는 `meadow-scene.js`가 들어 있는 배포·캐시 목록과 같은 자리에 넣는다.
- 화면 확인(로컬 서버, 장면 캡처)은 검수자가 `?meadow-debug=1`로 한다. 서버와 브라우저를 띄우지 않는다.

## 완료 조건

- 로그인 성공 뒤 잎이 크게 보였다가 카메라가 물러나며 나무 전체가 보이고, 잎이 카메라와 함께 나무를 돌아 가지에 앉은 뒤, 지금과 같은 구도로 물러나 대시보드가 뜬다(약 5.9초).
- 2D 잎이 나간 뒤 3D 잎이 0.35초 안에 화면 바깥에서 들어온다(장면이 준비된 경우).
- 건너뛰기·움직임 줄이기·고대비·빠른 입장·사진 대체는 지금과 같다.
- 위 시험이 통과한다(알려진 실패 제외).
