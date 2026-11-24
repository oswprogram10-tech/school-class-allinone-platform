# 작업 카드 LEAF-6 — 로그인 착륙 연출 동안 먼 나무를 사방에 (2026-11-25)

- **요청(2026-11-25):** "로그인 애니메이션이 나올 때 먼 곳에서 보이는 나무들을 전방향에서 렌더링되도록 하고, 이후 화면이 고정되면 전면에만 나무가 렌더링되도록 해줄 수 있어?"
- **앞 카드:** `docs/design/teacher-login-leaf-3d-card-2026-11-25.md`(LEAF-4·5, 이미 main에 병합됨). 그 카드의 "장면에 물체를 더하지 않는다"는 이 요청으로 먼 나무에 한해 바뀐다.
- **커밋 이름:** `LEAF-6:` 하나.

## 지금 모습

- 먼 나무 줄(`farTrees`, `meadow-scene.js` 1271~1298행 부근)은 고정 화면(`WIDE`)의 앞 방향을 가운데로 한 부채꼴에만 있다: 각도 `(r() - 0.5) * 2.3`(±1.15rad, 약 ±66도), 거리 230~400, 최대 340그루.
- 착륙 연출에서 카메라가 나무를 반 바퀴 도는 동안(약 2.3~4.5초)에는 그 부채꼴 밖을 보게 되어 지평선에 나무가 없다.

## 구현 결정 (`학생용_프로그램/meadow-scene.js`)

1. **둘레 나무를 따로 만든다.** `farTrees`는 한 줄도 바꾸지 않는다(난수 씨앗 73, 자리, 색 모두 그대로 — 고정 화면이 달라지면 안 된다). 그 아래에 두 번째 묶음 `farRing`(`THREE.InstancedMesh`)을 만든다.
   - 모양과 재질은 `farTrees`와 **같은 객체를 함께 쓴다**(`farTrees.geometry`, `farTrees.material`). 날씨·안개·계절 색이 똑같이 먹는다.
   - 자리: 같은 가운데(`WIDE.pos`), 같은 거리(230~400), 같은 심는 조건(숲 덩어리 `grove > 0.18` 또는 생울타리 `hedge < 0.025`, `|x|`·`|z|` 440 이하), 같은 크기·색 식. 각도만 부채꼴의 **바깥**(`|a| > 1.15`, 곧 1.15~π와 −π~−1.15)에서 뽑는다. 숲 덩어리가 같은 잡음에서 나오므로 경계에서 자연스럽게 이어진다.
   - 그루 수: 부채꼴과 같은 촘촘함. 최대 `Math.round(340 * (2π − 2.3) / 2.3)` = 589그루. 난수 씨앗은 73이 아닌 다른 값(예: 74)을 쓴다.
   - 만들 때 `farRing.visible = false`, `farRing.userData.n = n`.
2. **보이는 때.** 착륙 연출 동안에만 보인다.
   - 켜기: `playLanding`이 연출을 시작할 때, `debugLanding(seconds)`로 한 장면을 그릴 때.
   - 끄기: 연출이 끝날 때(`runAnim`의 `t >= T.end`, `onDone`을 부르기 전), `skip()`, `setView(...)`, `debugLanding(null)`로 돌아갈 때, 움직임 줄이기(`reduced`) 경로(처음부터 켜지 않는다).
   - 끄는 때 카메라는 `WIDE`에 와 있다. `WIDE`의 가로 시야는 16:9에서 ±47도쯤이라 ±66도 부채꼴 안이다. 둘레 나무는 화면 밖에 있으므로 꺼져도 보이지 않는다. 이것을 계산해 보고에 적는다(21:9처럼 더 넓은 화면에서도 부채꼴 안인지).
   - 켜고 끄는 것은 함수 하나(`setFarRing(on)`)로 모아 위 자리들에서 부른다.
3. **성능 단계.** `applyTier()`에서 `farTrees.count`를 정하는 줄 아래에 `farRing.count = Math.floor(farRing.userData.n * t.leaf)`를 넣는다. 연출이 끝나면 `visible = false`라 그리는 비용이 없다.
4. **만드는 시간.** 장면을 만드는 시간(`prepare()`가 로그인 대기 중에 끝나야 한다)이 눈에 띄게 늘지 않아야 한다. `farTrees`와 같은 반복 한 번(되풀이 상한 `guard`도 비율대로)으로 만들고, 따로 `await step()`을 더 넣지 않는다.
5. **그 밖의 것은 건드리지 않는다.** 풀잎, 뭉게구름, 무지개, 카메라 길, 시간표, `TREE`, `WIDE`는 그대로다. `teacher-meadow.js`, `meadow-landing-path.js`도 고치지 않는다(둘레 나무를 켜고 끄는 것은 모두 `meadow-scene.js` 안에서 한다).
6. **정리.** `dispose()`가 장면을 돌며 모양·재질을 치울 때 함께 쓰는 모양·재질을 두 번 치워도 문제가 없는지 확인한다(문제가 있으면 `farRing`은 건너뛰게 한다).

## 시험

- `tests/test_meadow_landing_path.js`의 '장면 코드 정적 확인'에 더한다:
  - `farTrees`를 만드는 블록(씨앗 73, `(r() - 0.5) * 2.3`, `230 + r() * 170`, `farMax = 340`)이 그대로 있다.
  - `farRing`이 `farTrees.geometry`와 `farTrees.material`을 쓰고, 만들 때 `visible = false`다.
  - `setFarRing(true)`가 `playLanding`과 `debugLanding`에서, `setFarRing(false)`가 연출 끝·`skip`·`setView`·`debugLanding(null)` 쪽에서 불린다.
  - `applyTier`에 `farRing.count` 줄이 있다.
- 돌릴 것(하나씩): `node --test --test-concurrency=1 tests/test_meadow_landing_path.js tests/test_teacher_meadow_reveal.js tests/test_meadow_glass_drops.js` (`$env:NODE_PATH = "D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules"`)
- 화면 확인은 검수자가 `?meadow-debug=1`의 `TeacherMeadow.debugLanding(초)`로 한다(2.3초, 3.0초, 3.4초 장면에 지평선 나무가 있는지, 끝난 뒤 고정 화면이 전과 같은지). 서버와 브라우저를 띄우지 않는다.

## 완료 조건

- 착륙 연출 동안 카메라가 어느 쪽을 봐도 지평선에 먼 나무가 있다.
- 연출이 끝나거나 건너뛰면 둘레 나무는 그려지지 않고, 고정 화면의 먼 나무는 전과 똑같다.
- 위 시험이 통과한다.
