# EduWorld 건물 3D 에셋 사양서 — 수력 에너지 센터 & 댐 제어소 (Hydroelectric Dam & Turbine Powerhouse)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-sci-hydrodam-001`
- **건물 이름**: 수력 에너지 센터 & 댐 제어소 (`Hydroelectric Dam & Turbine Powerhouse`)
- **분류(Category)**: `building.science.hydro_dam` (친환경 수력 발전·댐 수문 제어 시설)
- **버전**: `v1.0.0` (`2026-10-24`)
- **선택 이유 및 디자인 의도**:
  - 상류 저수조와 3개의 수문에서 폭포수가 쏟아져 내리는 **경사형 콘크리트 중력식 댐 방수로(3-Chute Spillway)와 하류 감세지(Tailrace Basin)**, 좌측 발전동 옥상의 **초대형 적·금색 펠톤 수력 터빈 러너 휠** 및 댐 정상의 **고압 송전 철탑(`Y = 5.88`)**을 결합해 역동적인 수력 발전소를 구현했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.3 × 4.9 × 5.88`** |
| **삼각형 / 정점 수** | **`628`개** / `1884`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`HydroDamStoneAndWall`, `HydroDamRoofAndMetalAccents`, `HydroDamGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-sci-hydrodam-001-v1.glb`
- 미리보기 이미지: `outputs/hydro-dam-mesh-preview-v1.png`
- 사양 문서: `outputs/hydro-dam-spec-v1.md`
