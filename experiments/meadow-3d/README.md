# 들판 나무 3D 시험판 (로그인 전환 1단계)

계획: `docs/design/login-leaf-transition-plan.md`의 5장 1단계.

## 띄우는 법
사용자 사진 비교 기능을 쓰려면 `D:\ThinkGrow-Work`를 웹 루트로 띄운다(사진은 저장소 밖 `design-drafts/login-leaf/weather-photos/`에 있음).

```bash
cd /d/ThinkGrow-Work && python -m http.server 8770 --bind 127.0.0.1
```

열기: `http://127.0.0.1:8770/thinkgrow-converter-release-20261104/experiments/meadow-3d/index.html`

주소 뒤 옵션:
- `?w=날씨`: sunny, partly_cloudy, overcast, light_rain, heavy_rain, thunderstorm, fog, windy, snow, rainbow
- `&h=시각`: 0~24, 없으면 지금 시각
- `&tier=단계`: high, medium, low, 없으면 자동
- `&view=close`: 줄기 확대 장면에서 시작
- `&dash=1`: 대시보드 글자를 얹어서 보기
- `&panel=0`: 조절판을 접은 채로 시작

## 파일
- `meadow-scene.js`: 장면 본체. 3단계에서 `학생용_프로그램/meadow-scene.js`로 옮긴다.
  - 공개 함수: `setWeather`, `setHour`, `setTier`, `setFpsCap`, `setPaused`, `setView`, `playLanding({onReveal,onDone})`, `dispose`.
  - `debug*`로 시작하는 함수는 시험용이며, 옮길 때 뺀다.
- `main.js`, `index.html`, `meadow.css`: 시험용 조절판.
- `vendor/three/`: three.js r170 (MIT, `LICENSE` 포함).
  - 함께 둔 예제 모듈: `objects/Sky.js`, `math/ImprovedNoise.js`, `utils/BufferGeometryUtils.js`.
  - CDN 없이 로컬 파일로만 쓴다.

## 오픈소스 비교와 선택 (AGENTS.md 조사 규칙)
| 후보 | 판단 |
|---|---|
| three.js r170 (MIT, 활발히 유지보수) | **채택**. 저장소에 r128이 있지만 오래됐다. r170은 ES 모듈과 색 관리 기본값이 정리돼 있다. 2024-10 릴리스로 충분히 안정적이다. |
| three.js 예제 `Sky` (Preetham 하늘 모델, MIT) | **채택**. 시각에 따른 해 높이와 하늘색을 맡는다. |
| EZ-Tree (절차적 나무 생성기) | **참고만 함**. 의존성을 늘리지 않으려고 같은 방식(재귀 가지 + 끝에 잎 뭉치)을 직접 짰다. 코드는 복사하지 않았다. |
| 인스턴싱 잔디 + 바람 셰이더 (공개 예제 여럿) | 패턴만 참고하고 `MeshLambertMaterial.onBeforeCompile`로 직접 구현했다. |

## 알려진 한계 (다음 단계에서 다룰 것)
- 하늘이 실사 사진보다 단순하다.
  - 맑은 날의 진한 파랑은 반투명 하늘층으로 덧칠했다.
  - 구름은 캔버스로 만든 평면 그림이다.
- 노을 시간대 색이 약하다. 해가 카메라 뒤쪽에 있기 때문이다.
- 안개를 판단할 시정 값이 동네예보에 없다(계획서 3-3).
- 확대 장면은 왼쪽 잎 뭉치가 커서, 잎이 날아 들어오는 앞부분이 잎에 가린다.
- 잎 모양은 한 종류다. 사진 속 나무(밤나무 계열의 큰 잎)와는 다르다.
