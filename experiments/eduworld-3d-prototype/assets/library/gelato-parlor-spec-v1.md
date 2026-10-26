# EduWorld 건물 3D 에셋 사양서 — 젤라토 아이스크림 가게 (Gelato & Ice Cream Parlor)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-com-icecream-001`
- **건물 이름**: 젤라토 아이스크림 가게 (`Gelato & Ice Cream Parlor`)
- **분류(Category)**: `building.commercial.gelato_parlor` (상업·디저트 카페 랜드마크)
- **버전**: `v1.0.0` (`2026-10-24`)
- **선택 이유 및 디자인 의도**:
  - 파스텔 피스타치오 민트·스트로베리 핑크·바닐라 크림 외벽 위에 **초대형 와플콘 & 3단 젤라토 스쿱(체리·웨이퍼 스틱 포함) 옥상 조형물(`Y = 5.38`)**을 올리고, 정면 쇼케이스와 파라솔 테라스를 배치해 상단 시점에서 한눈에 디저트 숍임을 알아볼 수 있게 설계했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.0 × 4.8 × 5.38`** |
| **삼각형 / 정점 수** | **`990`개** / `2970`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`GelatoParlorStoneAndWall`, `GelatoParlorRoofAndMetalAccents`, `GelatoParlorGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-com-icecream-001-v1.glb`
- 미리보기 이미지: `outputs/gelato-parlor-mesh-preview-v1.png`
- 사양 문서: `outputs/gelato-parlor-spec-v1.md`
