# EduWorld 건물 3D 에셋 사양서 — 네덜란드식 풍차 방앗간 (Windmill Grain Mill & Granary)

- **에셋 이름**: 네덜란드식 풍차 방앗간 (`Windmill Grain Mill & Granary`)
- **에셋 ID**: `ew3d-bld-ind-windmill-001`
- **버전**: `v1.0.0` (`2026-10-24`)
- **검토 상태**: 사용자 검토 대기 (`ready for user review`)

## 1. 산출물 파일 목록

| 구분 | 파일명 | 크기 / 해상도 |
| :--- | :--- | :--- |
| GLB 3D 모델 | [`ew3d-bld-ind-windmill-001-v1.glb`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/outputs/ew3d-bld-ind-windmill-001-v1.glb) | `131,564 bytes` (`128.5 KiB`) |
| 미리보기 이미지 | [`windmill-granary-mesh-preview-v1.png`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/outputs/windmill-granary-mesh-preview-v1.png) | `1024 × 1024 px` (2× 슈퍼샘플링 Z-버퍼 렌더) |
| 생성 스크립트 | [`build_windmill_granary.py`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/work/build_windmill_granary.py) | 절차적 건축 메시 및 GLB/PNG 생성기 |

---

## 2. 건물 유형 선택 및 디자인 의도

### 왜 여덟 번째 에셋으로 '네덜란드식 풍차 방앗간 (Windmill Grain Mill & Granary)'을 선택했는가?
1. **기존 7개 사각·L자형 에셋과 완전히 다른 팔각형 체감 타워 + 4날개 대각선 블레이드 실루엣**:
   - **#1 마을 도서관**(`ew3d-bld-civ-library-001`): 대칭 십자 박공 테라코타 지붕 + 채광창 + 포티코 (`5.0 × 4.8 × 5.2`)
   - **#2 코너 베이커리 상점**(`ew3d-bld-com-bakery-001`): 비대칭 2층 상가 + 2단 슬레이트 블루 맨사드 지붕 (`4.8 × 4.7 × 5.0`)
   - **#3 자연사·과학 박물관**(`ew3d-bld-civ-museum-001`): 중앙 정팔각형 청동 녹청 돔 + 평지붕 난간·트윈 천창 (`5.2 × 4.9 × 5.4`)
   - **#4 정원 단독주택**(`ew3d-bld-res-cottage-001`): L자형 주거 평면 + 우드싱글 교차 박공지붕 + 3면 베이 윈도우 (`4.9 × 4.7 × 4.4`)
   - **#5 마을 소방서**(`ew3d-bld-civ-firestation-001`): 4층 호스·사이렌 망루 탑 + 2연속 소방차 차고 + 톱니형 채광창 (`5.2 × 4.9 × 5.75`)
   - **#6 유리 보타니컬 온실**(`ew3d-bld-edu-conservatory-001`): 주철 리브 골조 + 2단 꺾임 유리 볼트 + 중앙 유리 랜턴 쿠폴라 (`5.1 × 4.8 × 4.85`)
   - **#7 마을 기차역**(`ew3d-bld-trn-station-001`): 전면 복선 철도·침목 + 석조 승강장 캐노피 + 버건디 플럼 시계탑 (`5.3 × 4.8 × 5.35`)
   - **#8 네덜란드식 풍차 방앗간**(`ew3d-bld-ind-windmill-001`): 농업·풍력 에너지·전통 생산 학습 시나리오에서 활용될 수 있도록, **3단 체감형 정팔각형 스모크 풍차 타워(Octagonal Smock Tower) + 2층 팔각 목조 회랑 발코니(Stage Gallery) + 프러시안 블루(Prussian-Blue) 오지(Ogee) 돔 캡 + 45° 대각선 4날개 캔버스 풍차 블레이드(`Y = 5.86`) + 황금 짚단(Thatch) 지붕 곡물 창고동과 맷돌·밀밭**을 결합했습니다.
2. **비스듬한 상단 시점(Oblique 3/4 Top-Down View)에서의 식별성**:
   - **45° 대각선 4날개 풍차 블레이드(4-Blade Lattice Sails)**: 전면(`+Z`) 주철 회전축 허브에서 `8°` 상향 경사로 뻗어 나온 4개의 월넛 주축(Stock)과 아이보리 캔버스 돛천(`#F7F0DE`), 테라코타 팁 페넌트(`#D66246`)가 상단 시점에서 한눈에 풍차임을 각인시킵니다.
   - **3단 체감형 정팔각형 타워 & 팔각 목조 회랑 발코니**: 백회칠(Whitewashed) 팔각 하단부 위로 넓게 돌출된 팔각 목조 작업 발코니(`Y = 1.48`, 대각선 버팀목 8개 및 난간 포함)와 시더우드 싱글 중·상부 팔각 타워, 프러시안 블루 회전 캡(`#3B556B`) 및 후면 방향 조절 테일폴(Tailpole)이 고전 풍차의 입체적 구조를 보여줍니다.
   - **황금 짚단(Thatch) 곡물 창고동 & 마당 소품**: 우측(`+X`)에 결합된 황금빛 짚단 지붕(`#CAA664`) 곡물 창고와 2층 도르래 하역 빔, 마당 전면의 **익어가는 황금 밀밭 화단(Golden Wheat Patch)**, 하역 데크 위 **곡물 마대자루 더미**, 입구 옆 **팔각 맷돌 바퀴(Carved Millstone Wheel)**가 제분소의 서사를 직관적으로 전달합니다.

---

## 3. 치수, 축, 피벗 및 단위 메타데이터

- **단위 체계**: EduWorld 게임 단위 그대로 저장 (`1` 맵 셀 = `12` 게임 단위)
- **미터 변환값**: 가정하지 않음 (`metersPerGameUnit: null`)
- **기준 원점 (Pivot / Origin)**: 바닥 중앙 `(0, 0, 0)` (최하단 `Y = 0.0`)
- **축 기준**: 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y`
- **기본 크기 (Bounding Box)**:
  - **폭 (`X`)**: `5.10` 게임 단위 (`-2.55` ~ `+2.55`)
  - **깊이 (`Z`)**: `4.70` 게임 단위 (`-2.35` ~ `+2.35`)
  - **높이 (`Y`)**: `5.859` 게임 단위 (`0.00` ~ `+5.859`, 곡물 창고 용마루 `Y = 3.44`, 풍차 캡 피니얼 `Y = 5.14`, 상단 풍차 날개 팁 최고점 `Y = 5.859`)
  - 요구 범위(폭·깊이 `4.5~5.5`, 높이 `2.7~6.0` 게임 단위) 내에 정확히 부합합니다.

---

## 4. 폴리곤(삼각형) 및 메시 구조 점검

- **총 삼각형(Triangles) 수**: **`1,108`개** (제한 `2,500`개 이하 충족, 여유율 `55.7%`)
- **총 정점(Vertices) 수**: **`3,324`개**
- **메시/노드 구성**: 단일 루트 노드(`WindmillGranary`) 아래 3개 재질 프리미티브로 분할
  - 프리미티브 0 (`WindmillMasonryCanvasAndWheat`): 석조 마당·기단, 백회칠 팔각 하부 및 곡물 창고 외벽, 아이보리 풍차 캔버스 돛·테라코타 팁, 황금 짚단 지붕, 황금 밀밭, 곡물 마대자루, 조각된 맷돌 바퀴
  - 프리미티브 1 (`WindmillTimberSmockAndCap`): 시더우드 싱글 팔각 타워, 월넛 목재 풍차 날개 주축·팔각 발코니 데크·버팀목·하역 플랫폼, 프러시안 블루 회전 돔 캡, 주철 회전 허브·하역 도르래 빔
  - 프리미티브 2 (`WindmillWindowGlass`): 팔각 타워 전면·측면 창 및 곡물 창고 측면·후면 창유리
- **표면 겹침(Z-fighting) 방지 점검**:
  - 4개의 풍차 날개 주축이 중앙 주철 허브(`r = 0.16`) 바깥에서 시작하도록 설계하고, 회전면을 `8°` 기울여 타워 및 발코니와 물리적 간격을 확보했습니다. 2D SAT 공면 삼각형 교차 전수 검사 결과 **공면 겹침 `0`건**을 확인했습니다.

---

## 5. 색상·재질·텍스처 구성

- **텍스처 이미지**: 사용하지 않음 (`textures: none`)
- **표현 방식**: 3개의 PBR 재질 슬롯(`baseColorFactor = [1, 1, 1, 1]`) + 선형 공간으로 변환된 정점 색상(`COLOR_0`, `VEC3` float32) 조합

| 슬롯 | 재질 이름 | Roughness | Metallic | 주요 적용 부위 및 색상 팔레트 (sRGB Hex) |
| :---: | :--- | :---: | :---: | :--- |
| `0` | `WindmillMasonryCanvasAndWheat` | `0.90` | `0.00` | 백회칠 외벽 (`#EFECE2`), 아이보리 풍차 캔버스 (`#F7F0DE`), 테라코타 날개 팁 (`#D66246`), 황금 짚단 지붕 (`#CAA664`, `#B28D4C`), 황금 밀밭 (`#E8BE54`), 마대자루 (`#DEC28E`), 자연석 기단·맷돌 (`#8E877D`), 마당 석재 (`#C6BFB2`) |
| `1` | `WindmillTimberSmockAndCap` | `0.72` | `0.08` | 시더우드 팔각 타워 (`#9C6848`, `#825438`), 월넛 목재 날개 주축·발코니 (`#633D2A`), 프러시안 블루 풍차 캡 (`#3B556B`, `#2C4254`), 주철 허브·도르래 (`#363C42`) |
| `2` | `WindmillWindowGlass` | `0.18` | `0.10` | 창문 상부 스카이 반사면 (`#68B5BD`), 창문 하부 청록 유리면 (`#4B939B`) |

---

## 6. 출처 및 라이선스

- **출처 (Source)**: 외부 3D 모델이나 이미지 텍스처를 일체 가져오지 않고, 작업 공간 내 [`build_windmill_granary.py`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/work/build_windmill_granary.py) 스크립트로 직접 설계·생성한 오리지널 절차적 에셋입니다.
- **라이선스 (License)**: 프로젝트 내부 전용 에셋 (`internal project asset; not assigned for public redistribution`).
