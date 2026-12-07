# 작업 카드: 들판 배경 창유리 날씨 효과 (MEADOW-GLASS)

## 목표
교사 대시보드 뒤 3D 들판 장면을 "창문 너머 풍경"처럼 보이게 한다.
- 비(약한 비·강한 비·뇌우): 화면 유리에 물방울이 맺히고, 커지면 아래로 흘러내리며 가는 물줄기 자국과 잔방울을 남긴다. 잔방울은 천천히 마른다.
- 눈: 눈송이가 유리에 붙어 몇 초 머문 뒤 가장자리부터 투명해지며 작은 물방울로 녹아 사라진다. 화면 가장자리에 서리가 살짝 낀다.
- 맑음·흐림·안개·강풍·무지개: 효과 없음. 날씨가 바뀌면 새 방울이 더 생기지 않고 있던 것은 흘러가거나 말라 서서히 사라진다.
- 대시보드 첫 화면(body.dashboard-view)의 카드 위에도 **살짝만** 맺힌다(작고 드문 방울, 낮은 불투명도, 짧게만 흐름).

## 건드리지 말 것
- 나무·잎·풀·소품·하늘·비/눈 입자(장면 속) 등 기존 장면 구성과 그 모양. `buildTree` 등 기존 함수의 난수 순서.
- 로그인 전환(줄기 → 잎 → 전체) 흐름과 시간. 전환 중(`is-intro`)에는 유리 효과를 켜지 않는다.
- `experiments/meadow-3d/meshy/`, `experiments/meadow-3d/models/` (추적 안 되는 큰 파일. 커밋 금지).
- 다른 화면(학생 화면, 교사 업무 화면 `teacher-app-view`의 카드)에는 카드 방울을 얹지 않는다. 배경 유리는 들판 장면이 보이는 곳 어디서나 보여도 된다.

## 조사 결과 (AGENTS.md "익숙하지 않은 기능 구현 전 조사")
- codrops/RainEffect (Lucas Bebber): CPU에서 물방울을 시뮬레이션해 "물 지도" 캔버스(법선·두께)를 그리고 WebGL 셰이더로 배경을 굴절시키는 방식. 라이선스가 분명하지 않아 **코드는 가져오지 않고 방식만 참고**한다.
- raindrop-fx (npm, MIT, WebGL2): 위 방식을 최적화한 파생. 역시 코드는 가져오지 않는다.
- BigWings "Heartfelt"(Shadertoy, CC BY-NC-SA): 순수 셰이더 방식. 비상업 조건이라 쓰지 않는다.
- 선택: 물 지도 방식(작은 2D 캔버스 시뮬레이션 + 굴절 합성). 이유: 방울 합쳐짐·흘러내림·자국을 자연스럽게 다룰 수 있고, 같은 시뮬레이션을 카드 오버레이(2D 캔버스)에도 쓸 수 있다. 새 의존성 없음(three r170 그대로).

## 구현 결정

### 1. `학생용_프로그램/meadow-scene.js` (제품) — 새 코드는 이 파일 안에만
파일은 CRLF 줄바꿈이다. 편집 후에도 CRLF를 유지한다.

**(a) `class GlassDrops` — three에 의존하지 않는 순수 2D 시뮬레이션 (파일 위쪽 도우미 영역, `mulberry32` 아래)**
- `constructor({ seed = 1, maxDrops, maxFlakes, scale })`: 난수는 `mulberry32(seed)`. `scale` = 시뮬레이션 픽셀 / CSS 픽셀.
- 상태: `drops[] {x, y, r, vy, slide(bool), trail(타이머), age}`, `flakes[] {x, y, s, rot, sprite, stay, melt(0~1)}`.
- `resize(cssW, cssH)`: 시뮬레이션 크기 = CSS 크기 × scale. 기존 방울은 비율대로 옮긴다.
- `step(dt, { rain, snow, wind, still, spawn = true })`
  - `rain`: 0~2 (장면의 `cur.rain`, 전환 중 보간값), `snow`: 0~1 (`cur.snow`), `wind`: 0~1.
  - 비: 초당 생성 수 ∝ rain (강한 비가 약한 비의 약 2.5배). 새 방울 반지름 CSS 1.2~5px(강한 비일수록 큰 쪽). 가끔 큰 방울(6~9px).
  - 합쳐짐: 겹친 두 방울은 면적을 더해 하나로(큰 쪽 위치 유지).
  - 흘러내림: 반지름이 문턱(CSS 약 5px)을 넘으면 `slide`. 속도는 크기에 비례 + 무작위로 멈칫거림. 바람만큼 옆으로 기운다(최대 약 20°, +x 쪽).
  - 흐르는 방울은 지나간 자리에 작은 잔방울(CSS 0.8~2px)을 띄엄띄엄 남기고 그만큼 작아진다. 경로 위 정지 방울을 흡수한다.
  - 증발: 정지한 작은 방울은 천천히 작아져 사라진다(약 8~20초). `rain`이 0이면 증발을 2배 빠르게.
  - 눈: 초당 생성 수 ∝ snow. 송이 크기 CSS 4~11px, 미리 그린 송이 모양 4가지(6갈래 가지 별, 뭉친 송이 등)를 회전해 쓴다. 3~7초 머문 뒤 2~3초에 걸쳐 녹는다(melt 0→1: 불투명도 내려가고 가장자리부터 줄어듦). 녹기 시작할 때 그 자리에 작은 물방울(r ≈ 송이 크기 × 0.3)을 남긴다.
  - `still`(움직임 줄이기·정지 배경): 처음 한 번 정해진 수만큼 고정 배치하고 흐르기·녹기·증발 없음. 날씨가 바뀌면 다시 배치.
  - `spawn: false`면 새로 만들지 않는다(카드 밖 등).
  - 상한: `maxDrops`, `maxFlakes`. 넘으면 가장 작은/오래된 것부터 버린다.
- `draw(waterCtx, snowCtx)` 또는 내부 캔버스 두 개(`this.water`, `this.snow`)에 그린다.
  - 물 지도(RGBA): R·G = 법선 x·y를 0.5 중심으로 부호화, B = 두께, A = 덮임. 미리 그린 방울 스프라이트(반구 법선) 하나를 `drawImage`로 크기만 바꿔 찍는다. 흐르는 방울은 아래로 조금 늘린 타원.
  - 눈 지도: 흰 송이 스프라이트를 불투명도 `(1 - melt)`로 찍는다.
- `empty()`: 방울·송이가 하나도 없으면 true (합성 생략 판단용).
- `count()`: `{ drops, flakes }`.

**(b) 장면 합성 — `createMeadowScene` 안**
- 단계별 방식 (`TIERS`에 `glass` 필드 추가):
  - high: `'refract'` — 장면을 `WebGLRenderTarget`(HalfFloatType, `samples: 4`, 크기 = 그리기 버퍼 크기)에 그리고, 화면 전체 사각형 셰이더로 합성한다. 물 지도의 법선 × 두께만큼 UV를 밀어 굴절(세기는 화면 짧은 변의 약 3%), 방울 테두리를 살짝 어둡게, 해 방향 쪽 작은 반사광, 방울 안은 아주 약간 밝게.
  - medium: `'overlay'` — 렌더 타깃 없이 장면을 그린 뒤 `autoClear=false`로 투명 사각형을 한 번 더 그린다(굴절 없이 테두리 어둡게 + 반사광 + 눈). 그린 뒤 `autoClear` 원상 복구.
  - low: `'off'` — 시뮬레이션도 돌리지 않는다.
- 렌더 타깃에 그리면 r170은 톤 매핑·sRGB 변환을 하지 않는다. 그러므로 합성 셰이더(`ShaderMaterial`, `toneMapped: true`)의 끝에 `#include <tonemapping_fragment>`와 `#include <colorspace_fragment>`를 넣어 화면 출력이 지금과 똑같은 밝기·색이 되게 한다(맑은 날 유리 없이 그린 것과 비교해 눈으로 같아야 함). 정사영 카메라, `depthTest/depthWrite: false`.
- 눈: 합성 셰이더에서 눈 지도 불투명도만큼 흰색(약 0.92, 하늘빛 조금)을 섞는다. 가장자리 서리: 화면 가장자리 거리 + 값 노이즈로 만든 마스크 × `uFrost`(눈 내림 정도에 따라 0→0.35로 천천히)만큼 하얗게.
- 세기 `uGlass`는 `cur.rain`/`cur.snow`를 따라 이미 보간되므로 따로 전환을 만들지 않는다. `GlassDrops.empty()`이고 서리도 0이면 합성 단계를 통째로 건너뛰고 지금처럼 `renderer.render(scene, camera)` 한 번만 한다(맑은 날 비용 0).
- 물 지도 해상도: CSS 크기 × 0.5, 긴 변 최대 960. `CanvasTexture`(색 공간 없음, LinearFilter, 밉맵 없음), 효과가 있는 프레임에만 `needsUpdate = true`.
- 상한: high 방울 420·송이 160, medium 방울 260·송이 100.
- 새 API (반환 객체):
  - `setGlass(on)`: 기본은 꺼짐. 켜면 위 단계 규칙대로 돈다. 꺼지면 시뮬레이션을 비우고 합성하지 않는다.
  - `info()`에 `glass: { mode, drops, flakes }` 추가.
- 움직임 줄이기(`reduced`)·정지(`setPaused(true)`): `still` 모드. 정지 상태에서 날씨가 바뀌면 다시 배치하고 한 번 그린다.
- `resize()`·`applyTier()`에서 렌더 타깃·물 지도 크기 갱신. `dispose()`에서 렌더 타깃·텍스처·합성 재질·사각형 해제.
- 프레임 예산: 대시보드는 30fps 제한. 시뮬레이션 + 업로드가 high에서 프레임당 약 2ms 이하가 되게 한다(`performance.now()`로 확인해 보고서에 적기).

**(c) `export function createCardGlass(canvas, { getRects, reduced = false })` — 카드 위 방울 (2D 캔버스, WebGL 아님)**
- 같은 `GlassDrops`를 카드마다 하나씩(카드 좌표계, 스크롤해도 카드와 함께 움직임) 쓴다. 카드 수가 바뀌면 새로 만든다.
- "살짝": 면적당 방울 수는 배경의 약 1/6, 반지름 CSS 1~3.5px, 흐르는 방울은 전체의 약 15% 이하이고 카드 높이의 30% 이상 흐르지 않는다(그 뒤엔 멈춰 마른다). 눈송이는 CSS 3~7px, 카드 윗변 근처(위 35%)에 더 많이.
- 그리기: 2D로 직접. 방울 = 아주 옅은 그림자(아래쪽 반달, rgba(0,0,0,0.18)) + 흰 반사점(위 왼쪽, 불투명도 0.45) + 테두리 0.5px 흰선(0.15). 눈송이 = 흰색 불투명도 0.6×(1-melt). 각 카드의 둥근 모서리(반지름 24px) 사각형으로 잘라 그린다.
- `devicePixelRatio`는 최대 1.5. 30fps 상한의 자체 `requestAnimationFrame`. 날씨가 비·눈이 아니고 모두 사라졌거나, 카드가 없거나, `document.hidden`이면 루프를 멈춘다.
- 반환: `{ setWeather(preset, wind), setRunning(on), setReduced(on), dispose(), info() }`. `preset`은 `WEATHER` 키(비: light_rain=1, heavy_rain/thunderstorm=2, 눈: snow=1).
- `getRects()`는 `[{ x, y, w, h, r }]`(뷰포트 CSS px)를 돌려준다. 프레임마다 부른다.

> 2026-12-07 추가(리퀴드 글래스 B1·B3·B4·B5): 같은 합성 셰이더가 유리판 가장자리 굴절(high만), 방울 속 뒤집힌 풍경과 비·흐린 날의 옅은 김, 안개 날 대시보드 결로와 닦기, 완료 물결을 함께 그립니다. 판·결로·물결이 있으면 방울이 없어도 합성 단계가 돕니다. 자세한 값과 확인은 [리퀴드 글래스 분석 보고서](liquid-glass-reference-analysis-2026-12-07.md)의 "B1~B6 큰 단계".

### 2. `학생용_프로그램/teacher-meadow.js`
- 장면을 대시보드 배경으로 내릴 때(`is-background`를 다는 곳) `world.setGlass?.(true)`. 전환(`is-intro`) 중에는 부르지 않는다.
- 카드 오버레이: 3D 장면(`world`)이 있고 모듈에 `createCardGlass`가 있을 때만 만든다(사진 대체 화면·`off`·고대비에서는 만들지 않음).
  - `<canvas class="meadow-card-glass" aria-hidden="true">`를 `body`에 붙인다.
  - `getRects`: `body.dashboard-view`일 때만 다음 요소의 보이는 사각형(뷰포트와 겹치고 너비·높이 > 0) — `.teacher-hero-window`, `#workspace .teacher-hero-more > :is(.dashboard-intro, section.card, .dashboard-split, .setup-callout)`. 반지름 24. `dashboard-view`가 아니면 빈 배열.
  - body 클래스 변화(이미 있는 고대비 감시 MutationObserver를 넓히거나 하나 더)로 `dashboard-view`·고대비를 따라 `setRunning`.
  - `applyWeather`에서 `cardGlass?.setWeather(weather.preset, weather.wind_level)`.
  - 설정 '배경 움직임'이 `still`이면 `setReduced(true)`, 운영체제 움직임 줄이기도 같음.
  - 장면을 치울 때(기존 정리 함수들) `dispose()` + 캔버스 제거.
- 모든 새 호출은 `?.`로 감싸 장면 모듈이 옛것이거나 가짜일 때도 깨지지 않게 한다. `tests/test_teacher_meadow_reveal.js`(가짜 장면·가짜 DOM, `getContext`가 `{}`를 돌려줌)가 그대로 통과해야 한다.

### 3. `학생용_프로그램/login-leaf.css`
- `.meadow-card-glass { position: fixed; inset: 0; width: 100vw; height: 100vh; pointer-events: none; z-index: ?; }`
  - z-index는 대시보드 카드보다 위, 머리글 메뉴·펼침 메뉴·대화상자·도구 패널·`.meadow-place`(40)보다 아래가 되게 실제 쌓임 순서를 확인해 정한다. 고른 값과 이유를 주석으로.
- `body.theme-high-contrast .meadow-card-glass { display: none; }`

### 4. 시험판 `experiments/meadow-3d/`
- `meadow-scene.js` 사본 동기화(규칙): 시험판 파일 = 지금 시험판 파일의 첫 줄 + 제품 파일의 4번째 줄부터, 줄바꿈 LF, 가져오기 경로를 `'./vendor/three/three.module.min.js'`→`'three'`, `'./vendor/three/addons/`→`'three/addons/'`로 바꾼다.
  ```bash
  P=학생용_프로그램/meadow-scene.js; E=experiments/meadow-3d/meadow-scene.js
  { git show HEAD:$E | head -1; tail -n +4 $P | tr -d '\r' | sed "s#'./vendor/three/three.module.min.js'#'three'#; s#'./vendor/three/addons/#'three/addons/#"; } > $E.tmp && mv $E.tmp $E
  ```
- `main.js`·`index.html`: 체크박스 "창유리 효과"(기본 켬 → `world.setGlass`)를 넣고, 기존 "대시보드 글자 얹어보기"를 켜면 그 위 가짜 카드(둥근 반투명 사각형 2개)에 `createCardGlass`를 붙인다. `window.meadow`로 `setGlass`를 부를 수 있어야 한다.

## 테스트
- 새 파일 `tests/test_meadow_glass_drops.js` (node:test). `meadow-scene.js`는 three를 가져오므로 직접 import하지 말고, 소스에서 `class GlassDrops` 블록과 `mulberry32`를 잘라 `new Function`/`vm`으로 평가한다(기존 `test_teacher_meadow_reveal.js`의 방식 참고). 2D 캔버스는 가짜(`drawImage` 등 기록만)로.
  1. 같은 seed → 같은 결과(결정적).
  2. rain=2에서 일정 시간 step 후 방울 수 > rain=1일 때, 둘 다 `maxDrops` 이하.
  3. rain=0으로 바꾼 뒤 충분히 step하면 `empty()`가 된다.
  4. 큰 방울은 아래로(y 증가) 움직이고, wind=1이면 x도 증가한다.
  5. 눈: 송이가 머문 뒤 녹기 시작하면 그 자리 근처에 방울이 생기고, 송이는 결국 사라진다.
  6. still: step을 여러 번 해도 위치가 변하지 않는다.
  7. `spawn: false`면 새 방울이 생기지 않는다.
- 기존 `node --test tests/test_teacher_meadow_reveal.js` 통과.
- 시험판(아래)에서 눈으로 확인 + 스크린샷: `?` 없이 시험판 열고 날씨 칩으로 약한 비·강한 비·눈·맑음 전환, 성능 단계 high·medium·low, "배경 움직임 끄기", "대시보드 글자 얹어보기". 콘솔 오류 없음. high에서 맑은 날 화면 밝기·색이 이 작업 전과 같음.

## 완료 조건
- 위 테스트 통과, 콘솔 오류 없음, 맑은 날 비용 0(합성 건너뜀)을 `info().glass`로 확인.
- 보고서에 단계별 프레임당 추가 시간(ms), 고른 z-index와 이유, 남은 문제를 적는다.
