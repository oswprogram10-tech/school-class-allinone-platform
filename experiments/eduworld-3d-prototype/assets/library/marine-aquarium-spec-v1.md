# EduWorld 건물 3D 에셋 사양서 — 해양 아쿠아리움 (Marine Aquarium & Wave Hall)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-sci-aquarium-001`
- **건물 이름**: 해양 아쿠아리움 (`Marine Aquarium & Wave Hall`)
- **분류(Category)**: `building.science.aquarium` (해양 과학·생태 전시관 랜드마크)
- **버전**: `v1.0.0` (`2026-10-24`)
- **선택 이유 및 디자인 의도**:
  - 물결치는 **파도형 곡면 볼트 지붕(Undulating Ocean Wave Roof)**과 우측 후면의 **원통형 심해 수조 타워(`Y = 5.48`)**, 정면 파노라마 수조 창과 해저 터널형 입구, 우측 앞마당의 고래 꼬리 조형 수조를 결합하여 해양 생태 과학관의 역동적인 실루엣을 구현했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.2 × 4.9 × 5.48`** |
| **삼각형 / 정점 수** | **`695`개** / `2085`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`MarineAquariumStoneAndWall`, `MarineAquariumRoofAndMetalAccents`, `MarineAquariumGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-sci-aquarium-001-v1.glb`
- 미리보기 이미지: `outputs/marine-aquarium-mesh-preview-v1.png`
- 사양 문서: `outputs/marine-aquarium-spec-v1.md`
