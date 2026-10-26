# EduWorld 건물 3D 에셋 사양서 — 그랜드 오페라 & 발레 극장 (Grand Opera House & Ballet Theater)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-cul-opera-001`
- **건물 이름**: 그랜드 오페라 & 발레 극장 (`Grand Opera House & Ballet Theater`)
- **분류(Category)**: `building.culture.opera_house` (클래식 오페라 하우스·발레 공연 극장)
- **버전**: `v1.0.0` (`2026-10-25`)
- **선택 이유 및 디자인 의도**:
  - 파리 가르니에 오페라 극장에서 영감을 받은 보자르(Beaux-Arts) 양식 대리석·골드 파사드와 청록빛 동판 돔 위로 **발끝으로 선 핑크 새틴 발레 토슈즈(Pointe Shoe, `Y = 5.88`)와 황금 리라(Lyre) 하프**를 세우고, 우측 광장에 **백조의 호수(Swan Lake) 분수대**를 배치하여 고전 무대예술의 우아함을 구현했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.3 × 4.9 × 5.88`** |
| **삼각형 / 정점 수** | **`722`개** / `2166`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`OperaHouseStoneAndWall`, `OperaHouseRoofAndMetalAccents`, `OperaHouseGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-cul-opera-001-v1.glb`
- 미리보기 이미지: `outputs/opera-house-mesh-preview-v1.png`
- 사양 문서: `outputs/opera-house-spec-v1.md`
