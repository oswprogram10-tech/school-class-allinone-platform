# EduWorld 거리 시설물 3D 에셋 32종 전체 제작 사양서 (Street Furniture 32-Prop Collection Specification)

## 1. 프로젝트 개요 및 제작 원칙

- **프로젝트 명**: EduWorld 거리 시설물 3D 에셋 컬렉션 (총 32종: 8개 기본 카테고리 × 각 4개 고유 배리에이션)
- **버전**: `v2.0.0` (2026-10-25)
- **저장 위치**: `C:\Users\oswtv\Documents\Codex\2026-10-24\eduworld-asset-modeling\outputs\street-furniture`
- **디자인 및 조형 핵심 원칙**:
  1. **EduWorld 건물과의 비례 조화**: 기존 건물(중앙 크기 바닥 약 5.2 × 4.8, 높이 약 5.84 게임 단위)과 어울리도록 모든 시설물의 높이를 3.85 이하로 엄격히 제한하여 거리에서의 자연스러운 위계감과 스케일 유지.
  2. **직접 접지(Direct Ground Contact) 원칙**: 바닥에 큰 정사각형 받침대(플린스 슬래브)를 강제로 붙이지 않고, 기둥 플랜지와 다리 프레임이 지면(`Y = 0`)에 직접 닿도록 설계.
  3. **좌표계 및 피벗**: `+Y` 위쪽, 바닥면 중심 `(0, 0, 0)` 피벗 정렬.
  4. **단색 PBR 재질**: 텍스처 이미지 없이 모델당 2~4개의 단색 PBR 재질 슬롯과 정점 컬러(`COLOR_0`)를 적용하여 맑고 선명한 로우폴리 비주얼 구현.
  5. **기호 기반 직관적 시인성**: 작은 텍스트 대신 명확한 입체 픽토그램과 색면 기호 적용.
  6. **동일 평면 겹침 0건 검증**: 2D SAT(분리축 정리) 검사를 통해 32종 전 모델 Z-fighting 유발 겹침 0건 달성.

---

## 2. 32종 에셋 종합 일람표

| 번호 | 분류 | 모델 명칭 (국문 / 영문) | GLB 파일명 | 크기 (X × Z × Y) | 폴리곤 (Tris) | 파일 크기 |
| :---: | :---: | :--- | :--- | :---: | :---: | :---: |
| **1** | streetlight | **가로등**<br>`Street Light` | `ew3d-prop-street-streetlight-001-v1.glb` | `0.42 × 0.4772 × 3.8` | `372` | 50.9 KB |
| **2** | streetlight | **트윈 헤리티지 가로등**<br>`Twin Heritage Street Light` | `ew3d-prop-street-streetlight-002-v1.glb` | `0.6 × 0.42 × 3.85` | `512` | 68.1 KB |
| **3** | streetlight | **모던 솔라 LED 가로등**<br>`Modern Minimalist Solar LED Mast` | `ew3d-prop-street-streetlight-003-v1.glb` | `0.3 × 0.48 × 3.72` | `96` | 16.9 KB |
| **4** | streetlight | **트리플 글로브 산책로 가로등**<br>`Triple Globe Promenade Lamp` | `ew3d-prop-street-streetlight-004-v1.glb` | `0.475 × 0.4858 × 3.65` | `440` | 59.3 KB |
| **5** | bench | **공원 벤치**<br>`Park Bench` | `ew3d-prop-street-bench-001-v1.glb` | `1.8 × 0.56 × 1.0` | `362` | 49.5 KB |
| **6** | bench | **모던 콘크리트 산책로 벤치**<br>`Modern Promenade Backless Bench` | `ew3d-prop-street-bench-002-v1.glb` | `1.76 × 0.56 × 0.64` | `134` | 20.8 KB |
| **7** | bench | **수목 라운드 곡면 벤치**<br>`Curved Tree-Surround Park Bench` | `ew3d-prop-street-bench-003-v1.glb` | `1.76 × 0.64 × 1.0` | `414` | 56.1 KB |
| **8** | bench | **파고라 트렐리스 가든 벤치**<br>`Pergola Trellis Garden Bench` | `ew3d-prop-street-bench-004-v1.glb` | `2.0 × 0.64 × 2.15` | `428` | 57.8 KB |
| **9** | trashbin | **쓰레기통**<br>`Dual-Stream Waste & Recycling Bin` | `ew3d-prop-street-trashbin-001-v1.glb` | `0.55 × 0.55 × 1.05` | `370` | 50.6 KB |
| **10** | trashbin | **3색 분리수거 스테이션**<br>`Tri-Sort Civic Recycling Station` | `ew3d-prop-street-trashbin-002-v1.glb` | `0.52 × 0.53 × 1.05` | `354` | 48.7 KB |
| **11** | trashbin | **헤리티지 목재 슬랫 공원 쓰레기통**<br>`Heritage Slatted Park Bin` | `ew3d-prop-street-trashbin-003-v1.glb` | `0.5 × 0.53 × 1.02` | `406` | 55.1 KB |
| **12** | trashbin | **스마트 솔라 압축 쓰레기통**<br>`Smart Solar-Compactor Station` | `ew3d-prop-street-trashbin-004-v1.glb` | `0.49 × 0.535 × 1.06` | `134` | 21.6 KB |
| **13** | signpost | **방향 안내 표지판**<br>`Directional Wayfinding Signpost` | `ew3d-prop-street-signpost-001-v1.glb` | `0.78 × 0.32 × 2.2` | `258` | 36.9 KB |
| **14** | signpost | **시빅 웨이파인딩 토템**<br>`Civic Wayfinding Monolith` | `ew3d-prop-street-signpost-002-v1.glb` | `0.48 × 0.225 × 2.2` | `140` | 22.3 KB |
| **15** | signpost | **보태니컬 트레일 박공 표지판**<br>`Gabled Nature Trail Sign` | `ew3d-prop-street-signpost-003-v1.glb` | `0.5 × 0.46 × 2.2` | `152` | 23.1 KB |
| **16** | signpost | **타운 스퀘어 시계 핑거포스트**<br>`Town Clock Fingerpost` | `ew3d-prop-street-signpost-004-v1.glb` | `0.52 × 0.52 × 2.3` | `332` | 45.2 KB |
| **17** | fence | **울타리 모듈**<br>`Modular Park Fence Unit` | `ew3d-prop-street-fence-001-v1.glb` | `2.4 × 0.16 × 1.15` | `520` | 68.3 KB |
| **18** | fence | **모던 슬랫 케이블 울타리**<br>`Modern Slat Cable Fence` | `ew3d-prop-street-fence-002-v1.glb` | `2.4 × 0.14 × 1.15` | `172` | 26.2 KB |
| **19** | fence | **클래식 화이트 피켓 가든 울타리**<br>`Classic White Picket Fence` | `ew3d-prop-street-fence-003-v1.glb` | `2.4 × 0.15 × 1.15` | `332` | 44.4 KB |
| **20** | fence | **공원 보우탑 라운드 루프 울타리**<br>`Bow-Top Park Hoop Fence` | `ew3d-prop-street-fence-004-v1.glb` | `2.4 × 0.15 × 1.12` | `640` | 83.1 KB |
| **21** | busshelter | **버스 정류장 쉼터**<br>`Bus Stop Transit Shelter` | `ew3d-prop-street-busshelter-001-v1.glb` | `3.2 × 1.61 × 2.6` | `394` | 53.6 KB |
| **22** | busshelter | **에코 그린루프 목조 쉼터**<br>`Eco Green-Roof Timber Shelter` | `ew3d-prop-street-busshelter-002-v1.glb` | `3.2 × 1.5 × 2.6` | `318` | 44.2 KB |
| **23** | busshelter | **헤리티지 벽돌 주철 가제보 쉼터**<br>`Heritage Gazebo Shelter` | `ew3d-prop-street-busshelter-003-v1.glb` | `3.2 × 1.5 × 2.72` | `286` | 40.3 KB |
| **24** | busshelter | **미래형 스마트 트랜짓 팟**<br>`Smart Aerodynamic Transit Pod` | `ew3d-prop-street-busshelter-004-v1.glb` | `3.1 × 1.37 × 2.54` | `208` | 30.8 KB |
| **25** | trafficlight | **신호등**<br>`Traffic Signal & Pedestrian Module` | `ew3d-prop-street-trafficlight-001-v1.glb` | `0.43 × 0.54 × 3.2` | `376` | 51.4 KB |
| **26** | trafficlight | **캔틸레버 오버헤드 교차로 신호등**<br>`Cantilever Mast-Arm Signal` | `ew3d-prop-street-trafficlight-002-v1.glb` | `0.96 × 0.49 × 3.5` | `390` | 53.2 KB |
| **27** | trafficlight | **횡단보도 전용 카운트다운 신호등**<br>`Pedestrian Crossing Signal` | `ew3d-prop-street-trafficlight-003-v1.glb` | `0.32 × 0.48 × 3.1` | `264` | 37.7 KB |
| **28** | trafficlight | **헤리티지 4방향 교차로 신호탑**<br>`Heritage 4-Way Signal Tower` | `ew3d-prop-street-trafficlight-004-v1.glb` | `0.44 × 0.44 × 3.35` | `528` | 70.1 KB |
| **29** | hydrant | **소화전**<br>`Civic Fire Hydrant` | `ew3d-prop-street-hydrant-001-v1.glb` | `0.64 × 0.4602 × 0.9` | `430` | 58.0 KB |
| **30** | hydrant | **고압 스토츠 듀얼 펌퍼 소화전**<br>`High-Pressure Storz Hydrant` | `ew3d-prop-street-hydrant-002-v1.glb` | `0.58 × 0.4992 × 0.92` | `358` | 49.2 KB |
| **31** | hydrant | **유럽 고전 스탠드파이프 소화전**<br>`European Pillar Standpipe Hydrant` | `ew3d-prop-street-hydrant-003-v1.glb` | `0.55 × 0.36 × 0.95` | `292` | 40.3 KB |
| **32** | hydrant | **모던 로우프로파일 소화전**<br>`Modern Low-Profile Compact Hydrant` | `ew3d-prop-street-hydrant-004-v1.glb` | `0.56 × 0.4145 × 0.85` | `207` | 29.8 KB |

---

## 3. 분류별 상세 조형 및 사양

### 1. 가로등 (Street Light)

#### • 가로등 (Street Light)
- **GLB 파일**: `ew3d-prop-street-streetlight-001-v1.glb` (52,072 bytes)
- **미리보기**: `ew3d-prop-street-streetlight-001-v1-preview.png`
- **치수**: 폭(X) `0.42`, 깊이(Z) `0.4772`, 높이(Y) `3.8` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.21, 0.0, -0.21]` ~ Max `[0.21, 3.8, 0.2672]`
- **폴리곤 수**: 삼각형 `372`개 / 정점 `1,116`개
- **디자인 특징**: Heritage charcoal cast-iron post, polished brass collars, swan-neck arm & luminous amber lantern glass
- **PBR 재질 슬롯**:
  - Slot `0`: `StreetIronMatte` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `StreetBrassTrim` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `StreetLampGlow` (Roughness: `0.5`, Metallic: `0.0`)

#### • 트윈 헤리티지 가로등 (Twin Heritage Street Light)
- **GLB 파일**: `ew3d-prop-street-streetlight-002-v1.glb` (69,752 bytes)
- **미리보기**: `ew3d-prop-street-streetlight-002-v1-preview.png`
- **치수**: 폭(X) `0.6`, 깊이(Z) `0.42`, 높이(Y) `3.85` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.3, 0.0, -0.21]` ~ Max `[0.3, 3.85, 0.21]`
- **폴리곤 수**: 삼각형 `512`개 / 정점 `1,536`개
- **디자인 특징**: Symmetrical dual swan-neck arms, twin lanterns, hanging floral planter baskets & brass peak spire
- **PBR 재질 슬롯**:
  - Slot `0`: `StreetIronMatte` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `StreetBrassTrim` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `StreetLampGlow` (Roughness: `0.5`, Metallic: `0.0`)

#### • 모던 솔라 LED 가로등 (Modern Minimalist Solar LED Mast)
- **GLB 파일**: `ew3d-prop-street-streetlight-003-v1.glb` (17,352 bytes)
- **미리보기**: `ew3d-prop-street-streetlight-003-v1-preview.png`
- **치수**: 폭(X) `0.3`, 깊이(Z) `0.48`, 높이(Y) `3.72` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.15, 0.0, -0.14]` ~ Max `[0.15, 3.72, 0.34]`
- **폴리곤 수**: 삼각형 `96`개 / 정점 `288`개
- **디자인 특징**: Slate square column, cantilever luminaire head, top solar panel, linear LED diffuser & pedestrian downlight
- **PBR 재질 슬롯**:
  - Slot `0`: `StreetSteelMatte` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `StreetSolarAndSilver` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `StreetLedGlow` (Roughness: `0.5`, Metallic: `0.0`)

#### • 트리플 글로브 산책로 가로등 (Triple Globe Promenade Lamp)
- **GLB 파일**: `ew3d-prop-street-streetlight-004-v1.glb` (60,740 bytes)
- **미리보기**: `ew3d-prop-street-streetlight-004-v1-preview.png`
- **치수**: 폭(X) `0.475`, 깊이(Z) `0.4858`, 높이(Y) `3.65` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.21, 0.0, -0.2429]` ~ Max `[0.265, 3.65, 0.2429]`
- **폴리곤 수**: 삼각형 `440`개 / 정점 `1,320`개
- **디자인 특징**: Fluted forest-green cast-iron post, 3 radial bracket arms, glowing opal globes & acorn finials
- **PBR 재질 슬롯**:
  - Slot `0`: `StreetIronGreen` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `StreetBrassTrim` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `StreetGlobeGlow` (Roughness: `0.5`, Metallic: `0.0`)

### 2. 공원 벤치 (Park Bench)

#### • 공원 벤치 (Park Bench)
- **GLB 파일**: `ew3d-prop-street-bench-001-v1.glb` (50,712 bytes)
- **미리보기**: `ew3d-prop-street-bench-001-v1-preview.png`
- **치수**: 폭(X) `1.8`, 깊이(Z) `0.56`, 높이(Y) `1.0` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.9, 0.0, -0.28]` ~ Max `[0.9, 1.0, 0.28]`
- **폴리곤 수**: 삼각형 `362`개 / 정점 `1,086`개
- **디자인 특징**: Warm honey cedar wooden slats, dark forest-green cast-iron contoured legs & brass bolt accents
- **PBR 재질 슬롯**:
  - Slot `0`: `BenchWoodMat` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `BenchCastIronMat` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `BenchHardwareMat` (Roughness: `0.5`, Metallic: `0.0`)

#### • 모던 콘크리트 산책로 벤치 (Modern Promenade Backless Bench)
- **GLB 파일**: `ew3d-prop-street-bench-002-v1.glb` (21,320 bytes)
- **미리보기**: `ew3d-prop-street-bench-002-v1-preview.png`
- **치수**: 폭(X) `1.76`, 깊이(Z) `0.56`, 높이(Y) `0.64` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.88, 0.0, -0.28]` ~ Max `[0.88, 0.64, 0.28]`
- **폴리곤 수**: 삼각형 `134`개 / 정점 `402`개
- **디자인 특징**: Architectural concrete end plinths, floating thick honey cedar beam slats & center stainless skate-stop divider
- **PBR 재질 슬롯**:
  - Slot `0`: `BenchWoodBeams` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `BenchConcretePlinth` (Roughness: `0.5`, Metallic: `0.0`)

#### • 수목 라운드 곡면 벤치 (Curved Tree-Surround Park Bench)
- **GLB 파일**: `ew3d-prop-street-bench-003-v1.glb` (57,400 bytes)
- **미리보기**: `ew3d-prop-street-bench-003-v1-preview.png`
- **치수**: 폭(X) `1.76`, 깊이(Z) `0.64`, 높이(Y) `1.0` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.88, 0.0, -0.15]` ~ Max `[0.88, 1.0, 0.49]`
- **폴리곤 수**: 삼각형 `414`개 / 정점 `1,242`개
- **디자인 특징**: Faceted semi-hexagonal radial curved profile, dark teak slats, 3 pairs of scroll iron legs & brass finials
- **PBR 재질 슬롯**:
  - Slot `0`: `BenchTeakSlats` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `BenchIronLegs` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `BenchBrassFinials` (Roughness: `0.5`, Metallic: `0.0`)

#### • 파고라 트렐리스 가든 벤치 (Pergola Trellis Garden Bench)
- **GLB 파일**: `ew3d-prop-street-bench-004-v1.glb` (59,144 bytes)
- **미리보기**: `ew3d-prop-street-bench-004-v1-preview.png`
- **치수**: 폭(X) `2.0`, 깊이(Z) `0.64`, 높이(Y) `2.15` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-1.0, 0.0, -0.32]` ~ Max `[1.0, 2.15, 0.32]`
- **폴리곤 수**: 삼각형 `428`개 / 정점 `1,284`개
- **디자인 특징**: Overhead timber pergola trellis roof, garden bench interior, climbing vine planter boxes & floral accents
- **PBR 재질 슬롯**:
  - Slot `0`: `BenchPergolaTimber` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `BenchIronAndPlants` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `BenchFloralAccent` (Roughness: `0.5`, Metallic: `0.0`)

### 3. 쓰레기통 (Waste & Recycling Bin)

#### • 쓰레기통 (Dual-Stream Waste & Recycling Bin)
- **GLB 파일**: `ew3d-prop-street-trashbin-001-v1.glb` (51,848 bytes)
- **미리보기**: `ew3d-prop-street-trashbin-001-v1-preview.png`
- **치수**: 폭(X) `0.55`, 깊이(Z) `0.55`, 높이(Y) `1.05` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.275, 0.0, -0.275]` ~ Max `[0.275, 1.05, 0.275]`
- **폴리곤 수**: 삼각형 `370`개 / 정점 `1,110`개
- **디자인 특징**: Dual-stream blue recycling & green waste bodies, stainless bumper trim, embossed white sorting icons & rain canopy
- **PBR 재질 슬롯**:
  - Slot `0`: `BinPaintedShell` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `BinMetalFrame` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `BinChuteInterior` (Roughness: `0.5`, Metallic: `0.0`)

#### • 3색 분리수거 스테이션 (Tri-Sort Civic Recycling Station)
- **GLB 파일**: `ew3d-prop-street-trashbin-002-v1.glb` (49,840 bytes)
- **미리보기**: `ew3d-prop-street-trashbin-002-v1-preview.png`
- **치수**: 폭(X) `0.52`, 깊이(Z) `0.53`, 높이(Y) `1.05` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.26, 0.0, -0.265]` ~ Max `[0.26, 1.05, 0.265]`
- **폴리곤 수**: 삼각형 `354`개 / 정점 `1,062`개
- **디자인 특징**: 3-sector body (Yellow, Blue, Green) with stainless steel dome canopy and 3 circular aperture bezels
- **PBR 재질 슬롯**:
  - Slot `0`: `BinPaintedShell` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `BinMetalFrame` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `BinChuteInterior` (Roughness: `0.5`, Metallic: `0.0`)

#### • 헤리티지 목재 슬랫 공원 쓰레기통 (Heritage Slatted Park Bin)
- **GLB 파일**: `ew3d-prop-street-trashbin-003-v1.glb` (56,376 bytes)
- **미리보기**: `ew3d-prop-street-trashbin-003-v1-preview.png`
- **치수**: 폭(X) `0.5`, 깊이(Z) `0.53`, 높이(Y) `1.02` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.25, 0.0, -0.25]` ~ Max `[0.25, 1.02, 0.28]`
- **폴리곤 수**: 삼각형 `406`개 / 정점 `1,218`개
- **디자인 특징**: Vertical teak wood slats, dark green cast-iron hoops, swing-door dome hood & brass foot pedal
- **PBR 재질 슬롯**:
  - Slot `0`: `BinWoodSlats` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `BinIronHood` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `BinBrassPedal` (Roughness: `0.5`, Metallic: `0.0`)

#### • 스마트 솔라 압축 쓰레기통 (Smart Solar-Compactor Station)
- **GLB 파일**: `ew3d-prop-street-trashbin-004-v1.glb` (22,168 bytes)
- **미리보기**: `ew3d-prop-street-trashbin-004-v1-preview.png`
- **치수**: 폭(X) `0.49`, 깊이(Z) `0.535`, 높이(Y) `1.06` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.245, 0.0, -0.245]` ~ Max `[0.245, 1.06, 0.29]`
- **폴리곤 수**: 삼각형 `134`개 / 정점 `402`개
- **디자인 특징**: Titanium white & slate teal housing, top solar panel, hopper handle, 3-tier LED fill indicator & foot pedal
- **PBR 재질 슬롯**:
  - Slot `0`: `BinSmartHousing` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `BinSolarAndSteel` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `BinLedIndicators` (Roughness: `0.5`, Metallic: `0.0`)

### 4. 방향 안내 표지판 (Directional Signpost)

#### • 방향 안내 표지판 (Directional Wayfinding Signpost)
- **GLB 파일**: `ew3d-prop-street-signpost-001-v1.glb` (37,756 bytes)
- **미리보기**: `ew3d-prop-street-signpost-001-v1-preview.png`
- **치수**: 폭(X) `0.78`, 깊이(Z) `0.32`, 높이(Y) `2.2` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.39, 0.0, -0.16]` ~ Max `[0.39, 2.2, 0.16]`
- **폴리곤 수**: 삼각형 `258`개 / 정점 `774`개
- **디자인 특징**: Staggered multi-color arrow boards (Civic Blue, Park Green, Station Coral) with bold landmark pictograms & brass finial
- **PBR 재질 슬롯**:
  - Slot `0`: `SignpostBoardFaces` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `SignpostPoleMetal` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `SignpostGoldEmblem` (Roughness: `0.5`, Metallic: `0.0`)

#### • 시빅 웨이파인딩 토템 (Civic Wayfinding Monolith)
- **GLB 파일**: `ew3d-prop-street-signpost-002-v1.glb` (22,836 bytes)
- **미리보기**: `ew3d-prop-street-signpost-002-v1-preview.png`
- **치수**: 폭(X) `0.48`, 깊이(Z) `0.225`, 높이(Y) `2.2` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.24, 0.0, -0.105]` ~ Max `[0.24, 2.2, 0.12]`
- **폴리곤 수**: 삼각형 `140`개 / 정점 `420`개
- **디자인 특징**: Monolith column, deep navy district header banner, color-coded transit line directory & map graphic
- **PBR 재질 슬롯**:
  - Slot `0`: `SignpostTotemFace` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `SignpostTrimAndCap` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `SignpostPinAccent` (Roughness: `0.5`, Metallic: `0.0`)

#### • 보태니컬 트레일 박공 표지판 (Gabled Nature Trail Sign)
- **GLB 파일**: `ew3d-prop-street-signpost-003-v1.glb` (23,604 bytes)
- **미리보기**: `ew3d-prop-street-signpost-003-v1-preview.png`
- **치수**: 폭(X) `0.5`, 깊이(Z) `0.46`, 높이(Y) `2.2` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.25, 0.0, -0.23]` ~ Max `[0.25, 2.2, 0.23]`
- **폴리곤 수**: 삼각형 `152`개 / 정점 `456`개
- **디자인 특징**: Rustic timber post, shingle gabled roof cap, 4 whimsical nature trail arrows with trail/mountain/lake/picnic symbols
- **PBR 재질 슬롯**:
  - Slot `0`: `SignpostTimberLog` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `SignpostStoneAndPlaque` (Roughness: `0.5`, Metallic: `0.0`)

#### • 타운 스퀘어 시계 핑거포스트 (Town Clock Fingerpost)
- **GLB 파일**: `ew3d-prop-street-signpost-004-v1.glb` (46,268 bytes)
- **미리보기**: `ew3d-prop-street-signpost-004-v1-preview.png`
- **치수**: 폭(X) `0.52`, 깊이(Z) `0.52`, 높이(Y) `2.3` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.26, 0.0, -0.26]` ~ Max `[0.26, 2.3, 0.26]`
- **폴리곤 수**: 삼각형 `332`개 / 정점 `996`개
- **디자인 특징**: Victorian cast-iron mast, 4 ornate directional finger-arms, illuminated double-faced round town clock & spire
- **PBR 재질 슬롯**:
  - Slot `0`: `SignpostClockDial` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `SignpostIronAndBrass` (Roughness: `0.5`, Metallic: `0.0`)

### 5. 울타리 모듈 (Fence Module)

#### • 울타리 모듈 (Modular Park Fence Unit)
- **GLB 파일**: `ew3d-prop-street-fence-001-v1.glb` (69,892 bytes)
- **미리보기**: `ew3d-prop-street-fence-001-v1-preview.png`
- **치수**: 폭(X) `2.4`, 깊이(Z) `0.16`, 높이(Y) `1.15` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-1.2, 0.0, -0.08]` ~ Max `[1.2, 1.15, 0.08]`
- **폴리곤 수**: 삼각형 `520`개 / 정점 `1,560`개
- **디자인 특징**: Dark forest wrought-iron posts and pickets with polished brass spear finials & center medallion
- **PBR 재질 슬롯**:
  - Slot `0`: `FenceWroughtIron` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `FenceGoldFinials` (Roughness: `0.5`, Metallic: `0.0`)

#### • 모던 슬랫 케이블 울타리 (Modern Slat Cable Fence)
- **GLB 파일**: `ew3d-prop-street-fence-002-v1.glb` (26,844 bytes)
- **미리보기**: `ew3d-prop-street-fence-002-v1-preview.png`
- **치수**: 폭(X) `2.4`, 깊이(Z) `0.14`, 높이(Y) `1.15` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-1.2, 0.0, -0.07]` ~ Max `[1.2, 1.15, 0.07]`
- **폴리곤 수**: 삼각형 `172`개 / 정점 `516`개
- **디자인 특징**: Square steel posts, 5 horizontal brushed steel slats, architectural honey timber handrail cap
- **PBR 재질 슬롯**:
  - Slot `0`: `FenceSteelPosts` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `FenceSilverCables` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `FenceWoodCap` (Roughness: `0.5`, Metallic: `0.0`)

#### • 클래식 화이트 피켓 가든 울타리 (Classic White Picket Fence)
- **GLB 파일**: `ew3d-prop-street-fence-003-v1.glb` (45,456 bytes)
- **미리보기**: `ew3d-prop-street-fence-003-v1-preview.png`
- **치수**: 폭(X) `2.4`, 깊이(Z) `0.15`, 높이(Y) `1.15` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-1.2, 0.0, -0.075]` ~ Max `[1.2, 1.15, 0.075]`
- **폴리곤 수**: 삼각형 `332`개 / 정점 `996`개
- **디자인 특징**: Crisp white finish, square posts with ball finials, 10 scalloped pickets with pointed dog-ear tips
- **PBR 재질 슬롯**:
  - Slot `0`: `FenceWhiteWood` (Roughness: `0.5`, Metallic: `0.0`)

#### • 공원 보우탑 라운드 루프 울타리 (Bow-Top Park Hoop Fence)
- **GLB 파일**: `ew3d-prop-street-fence-004-v1.glb` (85,084 bytes)
- **미리보기**: `ew3d-prop-street-fence-004-v1-preview.png`
- **치수**: 폭(X) `2.4`, 깊이(Z) `0.15`, 높이(Y) `1.12` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-1.2, 0.0, -0.075]` ~ Max `[1.2, 1.12, 0.075]`
- **폴리곤 수**: 삼각형 `640`개 / 정점 `1,920`개
- **디자인 특징**: Municipal forest-green finish, spherical brass post finials, 8 interlocking child-safe rounded bow-top hoops
- **PBR 재질 슬롯**:
  - Slot `0`: `FenceGreenIron` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `FenceBrassFinials` (Roughness: `0.5`, Metallic: `0.0`)

### 6. 버스 정류장 쉼터 (Bus Stop Shelter)

#### • 버스 정류장 쉼터 (Bus Stop Transit Shelter)
- **GLB 파일**: `ew3d-prop-street-busshelter-001-v1.glb` (54,856 bytes)
- **미리보기**: `ew3d-prop-street-busshelter-001-v1-preview.png`
- **치수**: 폭(X) `3.2`, 깊이(Z) `1.61`, 높이(Y) `2.6` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-1.6, 0.0, -0.77]` ~ Max `[1.6, 2.6, 0.84]`
- **폴리곤 수**: 삼각형 `394`개 / 정점 `1,182`개
- **디자인 특징**: Transit teal arched canopy, tinted cyan tempered safety glass, integrated timber bench & route timetable display
- **PBR 재질 슬롯**:
  - Slot `0`: `ShelterFrameMetal` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `ShelterWoodAndSign` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `ShelterSafetyGlass` (Roughness: `0.5`, Metallic: `0.0`)

#### • 에코 그린루프 목조 쉼터 (Eco Green-Roof Timber Shelter)
- **GLB 파일**: `ew3d-prop-street-busshelter-002-v1.glb` (45,280 bytes)
- **미리보기**: `ew3d-prop-street-busshelter-002-v1-preview.png`
- **치수**: 폭(X) `3.2`, 깊이(Z) `1.5`, 높이(Y) `2.6` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-1.6, 0.0, -0.75]` ~ Max `[1.6, 2.6, 0.75]`
- **폴리곤 수**: 삼각형 `318`개 / 정점 `954`개
- **디자인 특징**: Glulam timber posts and beams, living sedum green turf roof, rear privacy louvers & safety glass panel
- **PBR 재질 슬롯**:
  - Slot `0`: `ShelterGlulamTimber` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `ShelterSedumGreen` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `ShelterSafetyGlass` (Roughness: `0.5`, Metallic: `0.0`)

#### • 헤리티지 벽돌 주철 가제보 쉼터 (Heritage Gazebo Shelter)
- **GLB 파일**: `ew3d-prop-street-busshelter-003-v1.glb` (41,280 bytes)
- **미리보기**: `ew3d-prop-street-busshelter-003-v1-preview.png`
- **치수**: 폭(X) `3.2`, 깊이(Z) `1.5`, 높이(Y) `2.72` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-1.6, 0.0, -0.75]` ~ Max `[1.6, 2.72, 0.75]`
- **폴리곤 수**: 삼각형 `286`개 / 정점 `858`개
- **디자인 특징**: Terracotta brick plinth piers, fluted cast-iron columns, hipped green slate canopy & brass ridge cresting
- **PBR 재질 슬롯**:
  - Slot `0`: `ShelterIronAndSlate` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `ShelterBrickAndWood` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `ShelterBrassRidge` (Roughness: `0.5`, Metallic: `0.0`)

#### • 미래형 스마트 트랜짓 팟 (Smart Aerodynamic Transit Pod)
- **GLB 파일**: `ew3d-prop-street-busshelter-004-v1.glb` (31,512 bytes)
- **미리보기**: `ew3d-prop-street-busshelter-004-v1-preview.png`
- **치수**: 폭(X) `3.1`, 깊이(Z) `1.37`, 높이(Y) `2.54` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-1.55, 0.0, -0.58]` ~ Max `[1.55, 2.54, 0.79]`
- **폴리곤 수**: 삼각형 `208`개 / 정점 `624`개
- **디자인 특징**: Aerodynamic monocoque canopy in titanium white & electric cyan, frameless glass windscreen, under-glow bench & digital kiosk
- **PBR 재질 슬롯**:
  - Slot `0`: `ShelterPodMonocoque` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `ShelterPodTrim` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `ShelterCyanGlowGlass` (Roughness: `0.5`, Metallic: `0.0`)

### 7. 신호등 (Traffic Light Signal)

#### • 신호등 (Traffic Signal & Pedestrian Module)
- **GLB 파일**: `ew3d-prop-street-trafficlight-001-v1.glb` (52,660 bytes)
- **미리보기**: `ew3d-prop-street-trafficlight-001-v1-preview.png`
- **치수**: 폭(X) `0.43`, 깊이(Z) `0.54`, 높이(Y) `3.2` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.18, 0.0, -0.18]` ~ Max `[0.25, 3.2, 0.36]`
- **폴리곤 수**: 삼각형 `376`개 / 정점 `1,128`개
- **디자인 특징**: Dark slate mast, high-visibility yellow border backplate, red/amber/green vehicular lenses & pedestrian crosswalk box
- **PBR 재질 슬롯**:
  - Slot `0`: `TrafficMastAndHousing` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `TrafficVisorsAndTrim` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `TrafficIlluminatedLenses` (Roughness: `0.5`, Metallic: `0.0`)

#### • 캔틸레버 오버헤드 교차로 신호등 (Cantilever Mast-Arm Signal)
- **GLB 파일**: `ew3d-prop-street-trafficlight-002-v1.glb` (54,464 bytes)
- **미리보기**: `ew3d-prop-street-trafficlight-002-v1-preview.png`
- **치수**: 폭(X) `0.96`, 깊이(Z) `0.49`, 높이(Y) `3.5` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.51, 0.0, -0.16]` ~ Max `[0.45, 3.5, 0.33]`
- **폴리곤 수**: 삼각형 `390`개 / 정점 `1,170`개
- **디자인 특징**: Outreach cantilever mast arm, primary horizontal 3-aspect vehicular signal, secondary vertical mast signal & button box
- **PBR 재질 슬롯**:
  - Slot `0`: `TrafficMastAndYellow` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `TrafficHousings` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `TrafficLenses` (Roughness: `0.5`, Metallic: `0.0`)

#### • 횡단보도 전용 카운트다운 신호등 (Pedestrian Crossing Signal)
- **GLB 파일**: `ew3d-prop-street-trafficlight-003-v1.glb` (38,588 bytes)
- **미리보기**: `ew3d-prop-street-trafficlight-003-v1-preview.png`
- **치수**: 폭(X) `0.32`, 깊이(Z) `0.48`, 높이(Y) `3.1` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.16, 0.0, -0.16]` ~ Max `[0.16, 3.1, 0.32]`
- **폴리곤 수**: 삼각형 `264`개 / 정점 `792`개
- **디자인 특징**: Red standing & green walk pedestrian silhouettes, middle digital amber countdown module, flashing beacon dome & push button
- **PBR 재질 슬롯**:
  - Slot `0`: `TrafficMastSlate` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `TrafficHousings` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `TrafficPedLenses` (Roughness: `0.5`, Metallic: `0.0`)

#### • 헤리티지 4방향 교차로 신호탑 (Heritage 4-Way Signal Tower)
- **GLB 파일**: `ew3d-prop-street-trafficlight-004-v1.glb` (71,828 bytes)
- **미리보기**: `ew3d-prop-street-trafficlight-004-v1-preview.png`
- **치수**: 폭(X) `0.44`, 깊이(Z) `0.44`, 높이(Y) `3.35` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.22, 0.0, -0.22]` ~ Max `[0.22, 3.35, 0.22]`
- **폴리곤 수**: 삼각형 `528`개 / 정점 `1,584`개
- **디자인 특징**: Fluted dark-green cast-iron pillar, 4-sided 360-degree signal housing, hooded brass visors & crown finial
- **PBR 재질 슬롯**:
  - Slot `0`: `TrafficPillarGreen` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `TrafficBrassHoods` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `TrafficSignalLenses` (Roughness: `0.5`, Metallic: `0.0`)

### 8. 소화전 (Fire Hydrant)

#### • 소화전 (Civic Fire Hydrant)
- **GLB 파일**: `ew3d-prop-street-hydrant-001-v1.glb` (59,348 bytes)
- **미리보기**: `ew3d-prop-street-hydrant-001-v1-preview.png`
- **치수**: 폭(X) `0.64`, 깊이(Z) `0.4602`, 높이(Y) `0.9` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.32, 0.0, -0.1902]` ~ Max `[0.32, 0.9, 0.27]`
- **폴리곤 수**: 삼각형 `430`개 / 정점 `1,290`개
- **디자인 특징**: Vivid vermilion red body, safety yellow bonnet cap, silver threaded nozzle caps & brass operating nuts
- **PBR 재질 슬롯**:
  - Slot `0`: `HydrantRedEnamel` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `HydrantCastIronBase` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `HydrantBrassCaps` (Roughness: `0.5`, Metallic: `0.0`)

#### • 고압 스토츠 듀얼 펌퍼 소화전 (High-Pressure Storz Hydrant)
- **GLB 파일**: `ew3d-prop-street-hydrant-002-v1.glb` (50,400 bytes)
- **미리보기**: `ew3d-prop-street-hydrant-002-v1-preview.png`
- **치수**: 폭(X) `0.58`, 깊이(Z) `0.4992`, 높이(Y) `0.92` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.29, 0.0, -0.2092]` ~ Max `[0.29, 0.92, 0.29]`
- **폴리곤 수**: 삼각형 `358`개 / 정점 `1,074`개
- **디자인 특징**: High-visibility sunshine yellow body, vermilion red bonnet cap, twin 45-degree angled Storz pumper ports & square nut
- **PBR 재질 슬롯**:
  - Slot `0`: `HydrantYellowAndRed` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `HydrantIronAndStorz` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `2`: `HydrantBrassNuts` (Roughness: `0.5`, Metallic: `0.0`)

#### • 유럽 고전 스탠드파이프 소화전 (European Pillar Standpipe Hydrant)
- **GLB 파일**: `ew3d-prop-street-hydrant-003-v1.glb` (41,272 bytes)
- **미리보기**: `ew3d-prop-street-hydrant-003-v1-preview.png`
- **치수**: 폭(X) `0.55`, 깊이(Z) `0.36`, 높이(Y) `0.95` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.275, 0.0, -0.18]` ~ Max `[0.275, 0.95, 0.18]`
- **폴리곤 수**: 삼각형 `292`개 / 정점 `876`개
- **디자인 특징**: Royal crimson fluted pillar, top brass wheel operating valve, twin downward-curving discharge spouts & brass caps
- **PBR 재질 슬롯**:
  - Slot `0`: `HydrantCrimsonBody` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `HydrantBrassValves` (Roughness: `0.5`, Metallic: `0.0`)

#### • 모던 로우프로파일 소화전 (Modern Low-Profile Compact Hydrant)
- **GLB 파일**: `ew3d-prop-street-hydrant-004-v1.glb` (30,544 bytes)
- **미리보기**: `ew3d-prop-street-hydrant-004-v1-preview.png`
- **치수**: 폭(X) `0.56`, 깊이(Z) `0.4145`, 높이(Y) `0.85` (EduWorld 게임 단위)
- **바운딩 박스**: Min `[-0.28, 0.0, -0.1645]` ~ Max `[0.28, 0.85, 0.25]`
- **폴리곤 수**: 삼각형 `207`개 / 정점 `621`개
- **디자인 특징**: Hexagonal signal red body, dual white reflective safety bands, compact flush-mount nozzles & low-drag bonnet
- **PBR 재질 슬롯**:
  - Slot `0`: `HydrantSignalRed` (Roughness: `0.5`, Metallic: `0.0`)
  - Slot `1`: `HydrantSilverTrim` (Roughness: `0.5`, Metallic: `0.0`)

---

## 4. 검증 및 품질 보증 요약

- **전수 동일 평면 겹침 검사(SAT 2D Overlap Test)**: 32개 전 모델 **0건 (Zero Coplanar Overlaps)** 검증 완료.
- **렌더링 미리보기**: 모든 모델에 대해 1024×1024 해상도의 안티에일리어싱 래스터라이징 PNG가 생성되어 GLB와 1:1 대응 완료.
- **EduWorld 메타데이터 규격**: 모든 GLB 2.0 바이너리 내부 `asset.extras`에 `units: "EduWorld game units"`, `metersPerGameUnit: null`, `origin: "bottom-center (0, 0, 0)"` 정상 주입 완료.
