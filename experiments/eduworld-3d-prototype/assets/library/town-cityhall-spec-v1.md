# EduWorld 건물 3D 에셋 사양서 — 마을 시청사 (Town City Hall & Rotunda Dome)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-civ-cityhall-001`
- **건물 이름**: 마을 시청사 (`Town City Hall & Rotunda Dome`)
- **분류(Category)**: `building.civic.city_hall` (행정 중심·공공 랜드마크)
- **버전**: `v1.0.0` (`2026-10-24`)
- **선택 이유 및 디자인 의도**:
  - 좌우 대칭 2층 네오클래식 석회암 본관 중앙에 **청동 파티나(Verdigris Copper) 로툰다 돔과 황금 랜턴 첨탑(`Y = 5.80`)**을 올리고, 정면에는 **4기둥 삼각 페디먼트 포르티코**와 **8각 시청 분수대**를 배치하여 마을 행정 중심지의 위엄 있는 실루엣을 완성했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.2 × 4.9 × 5.8`** |
| **삼각형 / 정점 수** | **`1202`개** / `3606`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`CityHallStoneAndWall`, `CityHallRoofAndMetalAccents`, `CityHallGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-civ-cityhall-001-v1.glb`
- 미리보기 이미지: `outputs/town-cityhall-mesh-preview-v1.png`
- 사양 문서: `outputs/town-cityhall-spec-v1.md`
