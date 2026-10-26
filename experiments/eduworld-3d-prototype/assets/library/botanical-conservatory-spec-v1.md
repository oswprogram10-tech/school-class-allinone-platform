# EduWorld 건물 3D 에셋 사양서 — 유리 보타니컬 온실 (Botanical Conservatory Greenhouse)

- **에셋 이름**: 유리 보타니컬 온실 (`Botanical Conservatory Greenhouse`)
- **에셋 ID**: `ew3d-bld-edu-conservatory-001`
- **버전**: `v1.0.0` (`2026-10-24`)
- **검토 상태**: 사용자 검토 대기 (`ready for user review`)

## 1. 산출물 파일 목록

| 구분 | 파일명 | 크기 / 해상도 |
| :--- | :--- | :--- |
| GLB 3D 모델 | [`ew3d-bld-edu-conservatory-001-v1.glb`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/outputs/ew3d-bld-edu-conservatory-001-v1.glb) | `182,316 bytes` (`178.0 KiB`) |
| 미리보기 이미지 | [`botanical-conservatory-mesh-preview-v1.png`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/outputs/botanical-conservatory-mesh-preview-v1.png) | `1024 × 1024 px` (2× 슈퍼샘플링 Z-버퍼 렌더) |
| 생성 스크립트 | [`build_botanical_conservatory.py`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/work/build_botanical_conservatory.py) | 절차적 건축 메시 및 GLB/PNG 생성기 |

---

## 2. 건물 유형 선택 및 디자인 의도

### 왜 여섯 번째 에셋으로 '유리 보타니컬 온실 (Botanical Conservatory Greenhouse)'을 선택했는가?
1. **기존 5개 에셋과의 구조·재질·실루엣 차별화**:
   - **#1 마을 도서관**(`ew3d-bld-civ-library-001`): 대칭 십자 박공 테라코타 지붕 + 채광창 + 2기둥 포티코 (`5.0 × 4.8 × 5.2`)
   - **#2 코너 베이커리 상점**(`ew3d-bld-com-bakery-001`): 비대칭 2층 상가 + 2단 슬레이트 블루 맨사드 지붕 + 스트라이프 어닝 (`4.8 × 4.7 × 5.0`)
   - **#3 자연사·과학 박물관**(`ew3d-bld-civ-museum-001`): 중앙 정팔각형 청동 녹청(Verdigris) 돔 + 평지붕 난간·트윈 천창 (`5.2 × 4.9 × 5.4`)
   - **#4 정원 단독주택**(`ew3d-bld-res-cottage-001`): L자형 주거 평면 + 우드싱글 교차 박공지붕 + 3면 베이 윈도우 + 파고라 정원 (`4.9 × 4.7 × 4.4`)
   - **#5 마을 소방서**(`ew3d-bld-civ-firestation-001`): 4층 호스·사이렌 망루 탑 + 2연속 소방차 차고 + 톱니형 채광창 (`5.2 × 4.9 × 5.75`)
   - **#6 유리 보타니컬 온실**(`ew3d-bld-edu-conservatory-001`): 불투명 조적 벽체가 주를 이루던 이전 건물들과 달리, **낮은 테라코타 벽돌 허리벽(Plinth) 위에 헌터 그린(Hunter-Green) 주철 리브 골조와 다층 유리면이 결합된 빅토리안 갬브럴 볼트(Gambrel Vault) 유리 온실 + 중앙 솟음 유리 랜턴 쿠폴라(Lantern Cupola) + 외부 육묘 온상(Cold-Frame)·열대 화단·동제 빗물 저수조**를 결합하여 생태·식물·환경 교육 공간으로 즉시 식별되는 에셋을 설계했습니다.
2. **비스듬한 상단 시점(Oblique 3/4 Top-Down View)에서의 식별성**:
   - **헌터 그린 주철 아치 리브(Wrought-Iron Ribs)와 2단 꺾임 유리 지붕(Gambrel Glazed Vault)**: 5열의 짙은 녹색 주철 구조 리브(`#2E5444`)와 크림색 중간 서까래가 스카이 아쿠아(`#78C8CE`)·시폼 민트(`#5EB2AC`)·제이드(`#489690`) 3톤 유리면을 격자 형태로 구획하여, 상단 시점에서 온실 특유의 투명하고 규칙적인 골조 리듬을 보여줍니다.
   - **중앙 유리 랜턴 쿠폴라 및 개방형 환기 천창(Ridge Vents)**: 지붕 중앙에 솟은 유리 쿠폴라(`Y: 3.36 .. 4.85`) 상부에 비스듬히 들어 올려진 크림색 환기 루버 플랩 2쌍과 황금빛 나뭇잎 피니얼(`Y = 4.85`)이 온실의 기능적 디테일을 명확히 전달합니다.
   - **전면 돌출 박공 유리 현관(Glazed Vestibule)과 좌우 비대칭 외부 원예 요소**:
     - 정면 중앙(`+Z`)의 유리 박공 포티코와 프렌치 양개 유리문, 입구 양옆 테라코타 화분 속 둥근 토피어리 나무,
     - 전면 좌측(`-X/+Z`)의 시더우드 경사 유리 뚜껑 **외부 육묘 온상 박스(Cold-Frame Seedling Box)**,
     - 전면 우측(`+X/+Z`)의 코럴·골드·오키드 열대 화초가 만개한 벽돌 화단,
     - 좌측(`-X`) 테라스의 황동 후프가 둘러진 **브러시드 코퍼(구리) 빗물 집수 탱크(Rainwater Cistern)**가 작은 맵 크기에서도 풍성하게 읽힙니다.

---

## 3. 치수, 축, 피벗 및 단위 메타데이터

- **단위 체계**: EduWorld 게임 단위 그대로 저장 (`1` 맵 셀 = `12` 게임 단위)
- **미터 변환값**: 가정하지 않음 (`metersPerGameUnit: null`)
- **기준 원점 (Pivot / Origin)**: 바닥 중앙 `(0, 0, 0)` (최하단 `Y = 0.0`)
- **축 기준**: 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y`
- **기본 크기 (Bounding Box)**:
  - **폭 (`X`)**: `5.10` 게임 단위 (`-2.55` ~ `+2.55`)
  - **깊이 (`Z`)**: `4.80` 게임 단위 (`-2.40` ~ `+2.40`)
  - **높이 (`Y`)**: `4.85` 게임 단위 (`0.00` ~ `+4.85`, 주 볼트 용마루 `Y = 3.69`, 랜턴 쿠폴라 지붕 `Y = 4.56`, 황금 피니얼 최상단 `Y = 4.85`)
  - 요구 범위(폭·깊이 `4.5~5.5`, 높이 `2.7~6.0` 게임 단위) 내에 정확히 부합합니다.

---

## 4. 폴리곤(삼각형) 및 메시 구조 점검

- **총 삼각형(Triangles) 수**: **`1,553`개** (제한 `2,500`개 이하 충족, 여유율 `37.9%`)
- **총 정점(Vertices) 수**: **`4,659`개**
- **메시/노드 구성**: 단일 루트 노드(`BotanicalConservatory`) 아래 3개 재질 프리미티브로 분할
  - 프리미티브 0 (`ConservatoryStoneBrickAndFlora`): 라임스톤 테라스 기단, 자갈 보더, 테라코타 벽돌 허리벽(Plinth) 및 화단, 시더우드 육묘 온상, 토피어리 및 열대 식물·꽃 군락
  - 프리미티브 1 (`ConservatoryIronFrameAndCopper`): 헌터 그린 주철 기둥·아치 리브·코니스·용마루, 크림 창살(Sash/Muntin)·환기 루버, 브러시드 코퍼 빗물 탱크, 황금 피니얼·손잡이
  - 프리미티브 2 (`ConservatoryGlazingGlass`): 스카이 아쿠아·시폼 민트·제이드 3톤 온실 벽체·갬브럴 볼트 지붕·랜턴 쿠폴라·육묘 온상 유리면
- **표면 겹침(Z-fighting) 방지 점검**:
  - 주철 리브와 크림 창살을 유리면 법선 방향으로 계단식 오프셋(`+0.018` ~ `+0.032`) 배치하고, 현관문 허리벽·코핑·처마 코니스의 평면 간섭을 전수 검사(2D SAT 삼각형 교차 검사)하여 **공면 겹침 `0`건**을 확인했습니다.

---

## 5. 색상·재질·텍스처 구성

- **텍스처 이미지**: 사용하지 않음 (`textures: none`)
- **표현 방식**: 3개의 PBR 재질 슬롯(`baseColorFactor = [1, 1, 1, 1]`) + 선형 공간으로 변환된 정점 색상(`COLOR_0`, `VEC3` float32) 조합

| 슬롯 | 재질 이름 | Roughness | Metallic | 주요 적용 부위 및 색상 팔레트 (sRGB Hex) |
| :---: | :--- | :---: | :---: | :--- |
| `0` | `ConservatoryStoneBrickAndFlora` | `0.90` | `0.00` | 테라코타 벽돌 허리벽 (`#B86452`), 샌드스톤 코핑 (`#EAE3D2`), 라임스톤 테라스 (`#CFC8BA`), 자갈 (`#DED8CA`), 시더우드 온상 (`#966042`), 보타니컬 그린 (`#427A4E`, `#68A364`), 코럴·골드·오키드 화초 (`#E87A68`, `#F2C65A`, `#C27EB8`) |
| `1` | `ConservatoryIronFrameAndCopper` | `0.58` | `0.22` | 빅토리안 헌터 그린 주철 골조 (`#2E5444`, `#213E32`), 크림 창살·환기창 (`#F2EFE6`), 구리 빗물 탱크 (`#B87352`), 황금 피니얼·후프 (`#E8B84E`) |
| `2` | `ConservatoryGlazingGlass` | `0.16` | `0.12` | 상부 스카이 아쿠아 유리 (`#78C8CE`), 중단 시폼 민트 유리 (`#5EB2AC`), 하단 제이드 그린 유리 (`#489690`) |

---

## 6. 출처 및 라이선스

- **출처 (Source)**: 외부 3D 모델이나 이미지 텍스처를 일체 가져오지 않고, 작업 공간 내 [`build_botanical_conservatory.py`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/work/build_botanical_conservatory.py) 스크립트로 직접 설계·생성한 오리지널 절차적 에셋입니다.
- **라이선스 (License)**: 프로젝트 내부 전용 에셋 (`internal project asset; not assigned for public redistribution`).
