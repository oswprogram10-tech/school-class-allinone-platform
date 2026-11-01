# EduWorld 건물 3D 에셋 사양서 — 우주 천체투영관 (Town Planetarium & Space Science Center)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-sci-planetarium-001`
- **건물 이름**: 우주 천체투영관 (`Town Planetarium & Space Science Center`)
- **분류(Category)**: `building.science.planetarium` (우주 과학·천체 교육 랜드마크)
- **버전**: `v1.0.0` (`2026-10-24`)
- **선택 이유 및 디자인 의도**:
  - 미드나잇 블루·티타늄 화이트 본관 지붕 위에 **기울어진 황금 토성 고리(Tilted Golden Saturn Ring)가 감싸는 코발트 구형 천체투영 돔**을 올리고, 우측 발사대에는 **적·백 3단 우주 로켓과 발사 갠트리 타워(`Y = 5.75`)**를 배치해 상단 시점에서 한눈에 우주 과학관임을 알 수 있도록 설계했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.2 × 4.9 × 5.75`** |
| **삼각형 / 정점 수** | **`796`개** / `2388`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`SpacePlanetariumStoneAndWall`, `SpacePlanetariumRoofAndMetalAccents`, `SpacePlanetariumGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-sci-planetarium-001-v1.glb`
- 미리보기 이미지: `outputs/space-planetarium-mesh-preview-v1.png`
- 사양 문서: `outputs/space-planetarium-spec-v1.md`
