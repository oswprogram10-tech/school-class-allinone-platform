# EduWorld 건물 3D 에셋 사양서 — 마을 기차역 (Town Train Depot & Clock Platform)

- **에셋 이름**: 마을 기차역 (`Town Train Depot & Clock Platform`)
- **에셋 ID**: `ew3d-bld-trn-station-001`
- **버전**: `v1.0.0` (`2026-10-24`)
- **검토 상태**: 사용자 검토 대기 (`ready for user review`)

## 1. 산출물 파일 목록

| 구분 | 파일명 | 크기 / 해상도 |
| :--- | :--- | :--- |
| GLB 3D 모델 | [`ew3d-bld-trn-station-001-v1.glb`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/outputs/ew3d-bld-trn-station-001-v1.glb) | `149,648 bytes` (`146.1 KiB`) |
| 미리보기 이미지 | [`town-station-mesh-preview-v1.png`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/outputs/town-station-mesh-preview-v1.png) | `1024 × 1024 px` (2× 슈퍼샘플링 Z-버퍼 렌더) |
| 생성 스크립트 | [`build_town_station.py`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/work/build_town_station.py) | 절차적 건축 메시 및 GLB/PNG 생성기 |

---

## 2. 건물 유형 선택 및 디자인 의도

### 왜 일곱 번째 에셋으로 '마을 기차역 (Town Train Depot & Clock Platform)'을 선택했는가?
1. **교통 거점 랜드마크(`station`) 확보 및 기존 6종과의 완벽한 조형 차별화**:
   - **#1 마을 도서관**(`ew3d-bld-civ-library-001`): 대칭 십자 박공 테라코타 지붕 + 채광창 + 2기둥 포티코 (`5.0 × 4.8 × 5.2`)
   - **#2 코너 베이커리 상점**(`ew3d-bld-com-bakery-001`): 비대칭 2층 상가 + 2단 슬레이트 블루 맨사드 지붕 + 스트라이프 어닝 (`4.8 × 4.7 × 5.0`)
   - **#3 자연사·과학 박물관**(`ew3d-bld-civ-museum-001`): 중앙 정팔각형 청동 녹청(Verdigris) 돔 + 평지붕 난간·트윈 천창 (`5.2 × 4.9 × 5.4`)
   - **#4 정원 단독주택**(`ew3d-bld-res-cottage-001`): L자형 주거 평면 + 우드싱글 교차 박공지붕 + 3면 베이 윈도우 + 파고라 정원 (`4.9 × 4.7 × 4.4`)
   - **#5 마을 소방서**(`ew3d-bld-civ-firestation-001`): 4층 호스·사이렌 망루 탑 + 2연속 소방차 차고 + 톱니형 채광창 (`5.2 × 4.9 × 5.75`)
   - **#6 유리 보타니컬 온실**(`ew3d-bld-edu-conservatory-001`): 헌터 그린 주철 리브 골조 + 2단 꺾임 유리 볼트 + 중앙 유리 랜턴 쿠폴라 (`5.1 × 4.8 × 4.85`)
   - **#7 마을 기차역**(`ew3d-bld-trn-station-001`): 프로토타입 수업 데이터에서 주요 교통 거점으로 등장하는 기차역(`station`)을 위해, **전면 자갈 도상(Ballast)·11개 침목(Sleepers)·강철 복선 레일(Steel Rails) + 단차형 석조 승강장과 노란 안전선 + 주철 브래킷 승강장 캐노피 + 버건디 플럼(Burgundy-Plum) 박공지붕 위 4면 시계탑(Clock Turret, `Y = 5.35`) + 완목 신호기(Semaphore Signal Post)**를 결합한 클래식 철도역 컨셉으로 설계했습니다.
2. **비스듬한 상단 시점(Oblique 3/4 Top-Down View)에서의 식별성**:
   - **전면 철도 선로(Steel Rails & Timber Sleepers)와 승강장 안전선**: 부지 전면(`+Z`)을 가로지르는 화강암 자갈 도상 위 11개의 짙은 침목과 은빛 강철 레일 2줄, 그리고 승강장 연석 안쪽의 선명한 노란색 안전선(`#EDC048`)이 상단 시점에서 기차역의 정체성을 즉각 보여줍니다.
   - **중앙 루프탑 4면 역 시계탑(4-Face Clock Turret)**: 따뜻한 버건디 플럼 슬레이트 지붕(`#7A424D`) 중앙에 솟은 사각 시계탑(`Y: 3.48 .. 5.35`)의 4면 모두에 황금 베젤과 시침·분침을 갖춘 입체 아이보리 시계판(Clock Dial)을 부착하여 어느 방향에서 보아도 기차역 시계탑이 읽힙니다.
   - **승강장 캔틸레버 캐노피·매표소 돌출창·완목 신호기**:
     - 주철 기둥 4기와 경사 브래킷이 받치는 버건디 승강장 캐노피와 전면 행잉 **역명판(Station Nameboard)**,
     - 승강장 우측 끝단에 높이 솟은 **철도 완목 신호기(Semaphore Signal Post, 적·백색 신호 날개 및 녹색 신호등)**,
     - 승강장 위 원목 대합실 벤치와 여행용 트렁크 더미가 기차역 특유의 생동감을 전달합니다.

---

## 3. 치수, 축, 피벗 및 단위 메타데이터

- **단위 체계**: EduWorld 게임 단위 그대로 저장 (`1` 맵 셀 = `12` 게임 단위)
- **미터 변환값**: 가정하지 않음 (`metersPerGameUnit: null`)
- **기준 원점 (Pivot / Origin)**: 바닥 중앙 `(0, 0, 0)` (최하단 `Y = 0.0`)
- **축 기준**: 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y`
- **기본 크기 (Bounding Box)**:
  - **폭 (`X`)**: `5.30` 게임 단위 (`-2.65` ~ `+2.65`)
  - **깊이 (`Z`)**: `4.80` 게임 단위 (`-2.40` ~ `+2.40`)
  - **높이 (`Y`)**: `5.35` 게임 단위 (`0.00` ~ `+5.35`, 주 지붕 용마루 `Y = 3.96`, 시계탑 첨탑 `Y = 5.18`, 황금 피니얼 최상단 `Y = 5.35`)
  - 요구 범위(폭·깊이 `4.5~5.5`, 높이 `2.7~6.0` 게임 단위) 내에 정확히 부합합니다.

---

## 4. 폴리곤(삼각형) 및 메시 구조 점검

- **총 삼각형(Triangles) 수**: **`1,267`개** (제한 `2,500`개 이하 충족, 여유율 `49.3%`)
- **총 정점(Vertices) 수**: **`3,801`개**
- **메시/노드 구성**: 단일 루트 노드(`TownTrainStation`) 아래 3개 재질 프리미티브로 분할
  - 프리미티브 0 (`StationWallPlatformAndBallast`): 골든 오커 역사 외벽, 샌드스톤 하단 웨인스콧, 크림 창틀·처마·시계판·역명판, 석조 승강장, 화강암 자갈 도상
  - 프리미티브 1 (`StationRoofRailsAndTimber`): 버건디 플럼 슬레이트 지붕·시계탑 첨탑·승강장 캐노피, 월넛 목재 기둥·벤치·트렁크, 11개 철도 침목, 복선 강철 레일, 주철 캐노피 기둥·시계 바늘, 완목 신호기, 황금 안전선·시계 베젤
  - 프리미티브 2 (`StationWindowGlass`): 매표소 전면 창, 대합실 출입문 상단 창, 좌우 박공 다락 창, 측면·후면 창유리
- **표면 겹침(Z-fighting) 방지 점검**:
  - 침목(`Y: 0.24..0.29`) 위 강철 레일(`Y: 0.29..0.36`), 승강장(`Y = 0.42`) 위 안전선(`Y: 0.42..0.435`), 시계탑 베젤·시계판·시침의 법선 방향 레이어를 분리하고 2D SAT 공면 삼각형 교차 전수 검사를 수행하여 **공면 겹침 `0`건**을 검증했습니다.

---

## 5. 색상·재질·텍스처 구성

- **텍스처 이미지**: 사용하지 않음 (`textures: none`)
- **표현 방식**: 3개의 PBR 재질 슬롯(`baseColorFactor = [1, 1, 1, 1]`) + 선형 공간으로 변환된 정점 색상(`COLOR_0`, `VEC3` float32) 조합

| 슬롯 | 재질 이름 | Roughness | Metallic | 주요 적용 부위 및 색상 팔레트 (sRGB Hex) |
| :---: | :--- | :---: | :---: | :--- |
| `0` | `StationWallPlatformAndBallast` | `0.91` | `0.00` | 골든 오커 벽체 (`#E5CA8E`, `#DEC080`), 샌드스톤 웨인스콧 (`#A88672`), 크림 트림·시계판 (`#F4F0E6`), 석조 승강장 (`#D6CFC2`, `#EAE4D7`), 화강암 자갈 도상 (`#8E8982`), 기초 슬래브 (`#B6B0A4`) |
| `1` | `StationRoofRailsAndTimber` | `0.66` | `0.16` | 버건디 플럼 지붕·첨탑 (`#7A424D`, `#63333D`), 용마루 캡 (`#9E626C`), 월넛 목재 기둥·벤치 (`#7A4D36`), 철도 침목 (`#5E4030`), 강철 레일·신호기 기둥 (`#B8C0C8`), 주철 캐노피·시침 (`#3A424A`), 안전선·시계 베젤 (`#EDC048`), 신호기 적·녹 (`#D44438`, `#4CA868`) |
| `2` | `StationWindowGlass` | `0.18` | `0.10` | 창문 상부 스카이 반사면 (`#68B5BD`), 창문 하부 청록 유리면 (`#4B939B`) |

---

## 6. 출처 및 라이선스

- **출처 (Source)**: 외부 3D 모델이나 이미지 텍스처를 일체 가져오지 않고, 작업 공간 내 [`build_town_station.py`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/work/build_town_station.py) 스크립트로 직접 설계·생성한 오리지널 절차적 에셋입니다.
- **라이선스 (License)**: 프로젝트 내부 전용 에셋 (`internal project asset; not assigned for public redistribution`).
