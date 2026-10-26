# EduWorld 건물 3D 에셋 사양서 — 인형극 & 마리오네트 시어터 (Marionette & Puppetry Theater)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-cul-marionette-001`
- **건물 이름**: 인형극 & 마리오네트 시어터 (`Marionette & Puppetry Theater`)
- **분류(Category)**: `building.culture.marionette_theater` (마리오네트 인형극장·전통 인형 예술관)
- **버전**: `v1.0.0` (`2026-10-25`)
- **선택 이유 및 디자인 의도**:
  - 동화 속 인형의 집을 닮은 하프팀버(Half-Timbered) 극장 지붕 위로 **대형 목재 십자 조종대(Crossbar Control, `Y = 5.88`)와 은빛 줄에 매달려 춤추는 피노키오 마리오네트 목각인형**을 배치하고, 우측 마당에 **야외 손인형극 부스(Puppet Booth)와 관람 벤치**를 설치해 인형극장만의 독창적인 실루엣을 완성했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.1 × 4.7 × 5.88`** |
| **삼각형 / 정점 수** | **`536`개** / `1608`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`MarionetteTheaterStoneAndWall`, `MarionetteTheaterRoofAndMetalAccents`, `MarionetteTheaterGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-cul-marionette-001-v1.glb`
- 미리보기 이미지: `outputs/marionette-theater-mesh-preview-v1.png`
- 사양 문서: `outputs/marionette-theater-spec-v1.md`
