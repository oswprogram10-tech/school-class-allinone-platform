# EduWorld 건물 3D 에셋 사양서 — 운하 수문 & 페리 선착장 대기실 (Canal Lock & Ferry Terminal Pier)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-trn-ferrypier-001`
- **건물 이름**: 운하 수문 & 페리 선착장 대기실 (`Canal Lock & Ferry Terminal Pier`)
- **분류(Category)**: `building.transport.ferry_pier` (수상 페리 여객 터미널·운하 선착장)
- **버전**: `v1.0.0` (`2026-10-25`)
- **선택 이유 및 디자인 의도**:
  - 목재 부두 데크와 푸른 운하 수로가 나란히 놓인 마리타임 여객 대기실 지붕 위에 **황동 스포크가 돋보이는 초대형 원목 조타 휠(Ship's Helm, `Y = 5.86`)과 닻(Anchor)**을 세우고, 우측 수로에 **계선주(Bollard)와 정박 중인 레드·화이트 여객 페리선**을 배치해 수상 교통 허브의 정체성을 완성했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.2 × 4.8 × 5.86`** |
| **삼각형 / 정점 수** | **`814`개** / `2442`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`FerryPierStoneAndWall`, `FerryPierRoofAndMetalAccents`, `FerryPierGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-trn-ferrypier-001-v1.glb`
- 미리보기 이미지: `outputs/ferry-pier-mesh-preview-v1.png`
- 사양 문서: `outputs/ferry-pier-spec-v1.md`
