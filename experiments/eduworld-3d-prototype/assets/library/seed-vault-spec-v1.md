# EduWorld 건물 3D 에셋 사양서 — 식물 종자 보존소 & 크라이오 뱅크 (Argon v2)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-sci-seedvault-001` (`v2` Argon Edition)
- **건물 이름**: 식물 종자 보존소 & 크라이오 뱅크 (`Global Seed Vault & Cryo-Bank`)
- **분류(Category)**: `building.science.seed_vault`
- **버전**: `v2.0.0` (`2026-10-24`)
- **선택 이유 및 디자인 의도**:
  - 스발바르 국제종자저장고 특유의 **전면 상향 경사형 모놀리식 웨지 포털(Upward-Sloped Svalbard Wedge Portal)**과 오로라 조명 아트월, 원형 방폭 에어락 해치 도어를 입체적으로 구현했습니다.
  - 본관 지붕 위에는 **반투명 크라이오 포드 컵과 황금 씨앗 코어에서 좌우로 펼쳐지는 한 쌍의 초록 떡잎(Cotyledon Sprout Leaves, `Y = 5.88`)**, 4개의 냉각 콘덴서 타워, 우측의 철골 리브 유리 온실 및 **트윈 액체질소(LN2) 저장 탱크**를 배치해 직관성과 디테일을 극대화했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.3 × 4.9 × 5.88`** |
| **삼각형 / 정점 수** | **`1240`개** / `3720`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`SeedVaultArgonStoneAndWall`, `SeedVaultArgonRoofAndMetalAccents`, `SeedVaultArgonGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-sci-seedvault-001-v2.glb`
- 미리보기 이미지: `outputs/seed-vault-argon-preview-v2.png`
- 사양 문서: `outputs/seed-vault-argon-spec-v2.md`
