# EduWorld 건물 3D 에셋 사양서 — 마을 소방서 (Town Fire Station & Hose Tower)

- **에셋 이름**: 마을 소방서 (`Town Fire Station & Hose Tower`)
- **에셋 ID**: `ew3d-bld-civ-firestation-001`
- **버전**: `v1.0.0` (`2026-10-24`)
- **검토 상태**: 사용자 검토 대기 (`ready for user review`)

## 1. 산출물 파일 목록

| 구분 | 파일명 | 크기 / 해상도 |
| :--- | :--- | :--- |
| GLB 3D 모델 | [`ew3d-bld-civ-firestation-001-v1.glb`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/outputs/ew3d-bld-civ-firestation-001-v1.glb) | `140,408 bytes` (`137.1 KiB`) |
| 미리보기 이미지 | [`town-firestation-mesh-preview-v1.png`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/outputs/town-firestation-mesh-preview-v1.png) | `1024 × 1024 px` (2× 슈퍼샘플링 Z-버퍼 렌더) |
| 생성 스크립트 | [`build_town_firestation.py`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/work/build_town_firestation.py) | 절차적 건축 메시 및 GLB/PNG 생성기 |

---

## 2. 건물 유형 선택 및 디자인 의도

### 왜 다섯 번째 에셋으로 '마을 소방서 (Town Fire Station & Hose Tower)'를 선택했는가?
1. **기존 4개 에셋과의 명확한 용도·조형·실루엣 차별화**:
   - **#1 마을 도서관**(`ew3d-bld-civ-library-001`): 대칭 십자 박공 테라코타 지붕 + 중앙 채광창 + 2기둥 포티코 (`5.0 × 4.8 × 5.2`)
   - **#2 코너 베이커리 상점**(`ew3d-bld-com-bakery-001`): 비대칭 2층 상가 + 2단 슬레이트 블루 맨사드 지붕 + 스트라이프 어닝 (`4.8 × 4.7 × 5.0`)
   - **#3 자연사·과학 박물관**(`ew3d-bld-civ-museum-001`): 중앙 정팔각형 청동 녹청(Verdigris) 돔 + 평지붕 난간·트윈 천창 (`5.2 × 4.9 × 5.4`)
   - **#4 정원 단독주택**(`ew3d-bld-res-cottage-001`): L자형 주거 평면 + 우드싱글 교차 박공지붕 + 3면 베이 윈도우 + 파고라 정원 (`4.9 × 4.7 × 4.4`)
   - **#5 마을 소방서**(`ew3d-bld-civ-firestation-001`): **4층 높이의 수직 호스 건조·사이렌 망루 탑(`Y = 5.75`) + 우측 2연속 대형 소방차 차고(Apparatus Bay) + 톱니형(Sawtooth) 경사 채광 모니터 지붕 + 전면 아스팔트 출동 에이프런(Driveway Apron)과 소화전(Fire Hydrant)**을 결합하여, 마을 안전·공공서비스 교육 시나리오에서 즉시 식별되는 긴급 출동 거점 건물을 구현했습니다.
2. **비스듬한 상단 시점(Oblique 3/4 Top-Down View)에서의 식별성**:
   - **좌후방 4층 호스 건조·사이렌 망루 탑(`-X/-Z`)**: 건물 전체에서 수직으로 가장 높이 솟은 사각 탑(`Y = 5.75`) 상단에 개방형 4기둥 망루(Belfry Gallery), 황동 경보 종·사이렌 비콘, 적색 띠가 둘러진 급경사 사각뿔 차콜 징크 지붕을 배치해 어느 각도에서도 소방서 랜드마크임을 알아볼 수 있습니다.
   - **2연속 버밀리언 레드 소방차 셔터 문(Twin Roll-Up Apparatus Bay Doors)**: 정면 우측(`+X/+Z`)에 나란히 배치된 2개의 대형 적색 오버헤드 셔터 문과 아노다이징 실버 문틀, 문마다 3개씩 뚫린 수평 시야창(Vision Lites), 상단 **입체 황금 십자 소방 마크(Maltese Cross Emblem)**와 양측 적색 경광등이 소방차 출동구임을 직관적으로 보여줍니다.
   - **출동 에이프런·안전 볼라드·소화전**: 차고 앞 아스팔트 출동로에 도색된 노란색 유도선 3줄, 노란색·적색 충돌 방지 볼라드 3기, 좌측 전면 보도블록 코너의 **적색·노란색 소화전(Fire Hydrant)**이 지상 디테일을 완성합니다.
   - **톱니형(Sawtooth) 루프탑 채광창 및 외벽 훈련 사다리**: 차고 평지붕 위 전면 지향 경사 채광창(3분할 유리)과 우측(`+X`) 외벽의 실버 스틸 점검·훈련 사다리가 상단 시점의 입체감을 풍부하게 만듭니다.

---

## 3. 치수, 축, 피벗 및 단위 메타데이터

- **단위 체계**: EduWorld 게임 단위 그대로 저장 (`1` 맵 셀 = `12` 게임 단위)
- **미터 변환값**: 가정하지 않음 (`metersPerGameUnit: null`)
- **기준 원점 (Pivot / Origin)**: 바닥 중앙 `(0, 0, 0)` (최하단 `Y = 0.0`)
- **축 기준**: 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y`
- **기본 크기 (Bounding Box)**:
  - **폭 (`X`)**: `5.20` 게임 단위 (`-2.60` ~ `+2.60`)
  - **깊이 (`Z`)**: `4.90` 게임 단위 (`-2.45` ~ `+2.45`)
  - **높이 (`Y`)**: `5.75` 게임 단위 (`0.00` ~ `+5.75`, 차고 파라펫 `Y = 3.24`, 상황실 파라펫 `Y = 3.52`, 톱니 채광창 `Y = 3.91`, 호스·사이렌 탑 피니얼 최상단 `Y = 5.75`)
  - 요구 범위(폭·깊이 `4.5~5.5`, 높이 `2.7~6.0` 게임 단위) 내에 정확히 부합합니다.

---

## 4. 폴리곤(삼각형) 및 메시 구조 점검

- **총 삼각형(Triangles) 수**: **`1,186`개** (제한 `2,500`개 이하 충족, 여유율 `52.6%`)
- **총 정점(Vertices) 수**: **`3,558`개**
- **메시/노드 구성**: 단일 루트 노드(`TownFireStation`) 아래 3개 재질 프리미티브로 분할
  - 프리미티브 0 (`FireStationMasonryAndLot`): 알라바스터 샌드 상부 외벽, 테라코타 벽돌 하단 웨인스콧 및 탑 코너 필라스터, 크림 스톤 벨트 코스·창틀, 콘크리트 기단·보도·아스팔트 출동 에이프런
  - 프리미티브 1 (`FireStationRoofMetalAndDoors`): 차콜 징크 지붕·코핑, 버밀리언 레드 2연속 소방차 셔터 문·프리즈·소화전, 실버 알루미늄 문틀·사다리, 안전 볼라드·유도선·황동 경보 종·소방 엠블럼
  - 프리미티브 2 (`FireStationWindowGlass`): 소방차 셔터 6개 시야창, 톱니형 루프탑 3연속 천창, 호스 건조탑 수직 슬릿 창, 상황실·측면·후면 창유리
- **표면 겹침(Z-fighting) 방지 점검**:
  - 차고동·상황실동·호스탑이 만나는 벨트 코스와 프리즈, 셔터 문과 창틀, 외벽 사다리 가로대의 평면 좌표를 분리하고 2D SAT 공면 삼각형 교차 검사를 수행하여 **공면 겹침 `0`건**을 검증했습니다.

---

## 5. 색상·재질·텍스처 구성

- **텍스처 이미지**: 사용하지 않음 (`textures: none`)
- **표현 방식**: 3개의 PBR 재질 슬롯(`baseColorFactor = [1, 1, 1, 1]`) + 선형 공간으로 변환된 정점 색상(`COLOR_0`, `VEC3` float32) 조합

| 슬롯 | 재질 이름 | Roughness | Metallic | 주요 적용 부위 및 색상 팔레트 (sRGB Hex) |
| :---: | :--- | :---: | :---: | :--- |
| `0` | `FireStationMasonryAndLot` | `0.92` | `0.00` | 알라바스터 샌드 벽체 (`#EAE2D3`), 테라코타 벽돌 웨인스콧·필라스터 (`#B55246`), 크림 스톤 벨트·창틀 (`#F3EFE6`), 콘크리트 기단 (`#B5B2AA`), 보도블록 (`#CFCBC0`), 아스팔트 에이프런 (`#8D9196`) |
| `1` | `FireStationRoofMetalAndDoors` | `0.64` | `0.14` | 버밀리언 소방 레드 (`#CF4236`, `#AD3328`), 차콜 징크 지붕·코핑 (`#4A525C`, `#5B646E`), 다크 스틸 보드 (`#383E46`), 실버 알루미늄 문틀·사다리 (`#C2C9CF`), 세이프티 옐로우/골드 (`#EFC248`) |
| `2` | `FireStationWindowGlass` | `0.20` | `0.10` | 창문 상부 스카이 반사면 (`#68B5BD`), 창문 하부 청록 유리면 (`#4B939B`) |

---

## 6. 출처 및 라이선스

- **출처 (Source)**: 외부 3D 모델이나 이미지 텍스처를 일체 가져오지 않고, 작업 공간 내 [`build_town_firestation.py`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/work/build_town_firestation.py) 스크립트로 직접 설계·생성한 오리지널 절차적 에셋입니다.
- **라이선스 (License)**: 프로젝트 내부 전용 에셋 (`internal project asset; not assigned for public redistribution`).
