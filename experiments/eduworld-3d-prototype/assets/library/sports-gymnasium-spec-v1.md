# EduWorld 건물 3D 에셋 사양서 — 실내 체육관 & 수영장 (Town Sports Gymnasium & Swimming Pool)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-edu-gymnasium-001`
- **건물 이름**: 실내 체육관 & 수영장 (`Town Sports Gymnasium & Swimming Pool`)
- **분류(Category)**: `building.education.sports_gymnasium` (체육 교육·수영 아레나 랜드마크)
- **버전**: `v1.0.0` (`2026-10-24`)
- **선택 이유 및 디자인 의도**:
  - 코발트 블루 리브 아치 배럴볼트 지붕 위에 **초대형 황금 우승 트로피(Championship Trophy Cup) 조형물(`Y = 5.42`)**을 세우고, 우측에는 **다이빙대와 출발대·레인 로프를 갖춘 야외 3레인 수영장**, 좌측에는 **시상대(Podium)**를 배치해 스포츠 복합 센터를 생동감 있게 구현했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.2 × 4.9 × 5.42`** |
| **삼각형 / 정점 수** | **`458`개** / `1374`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`SportsGymnasiumStoneAndWall`, `SportsGymnasiumRoofAndMetalAccents`, `SportsGymnasiumGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-edu-gymnasium-001-v1.glb`
- 미리보기 이미지: `outputs/sports-gymnasium-mesh-preview-v1.png`
- 사양 문서: `outputs/sports-gymnasium-spec-v1.md`
