# EduWorld 건물 3D 에셋 사양서 — 마을 중앙은행 (Town Bank & Gold Bullion Vault)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-com-bank-001`
- **건물 이름**: 마을 중앙은행 (`Town Bank & Gold Bullion Vault`)
- **분류(Category)**: `building.commercial.bank` (경제·금융 교육 랜드마크)
- **버전**: `v1.0.0` (`2026-10-24`)
- **선택 이유 및 디자인 의도**:
  - 트래버틴 대리석 열주 본관과 **에메랄드 3단 계단식 피라미드 지붕 위에 솟은 초대형 입체 황금 주화(Gold Coin) 조형물(`Y = 5.48`)**, 우측 강철 금고 별관 정면의 **대형 원형 금고 다이얼 도어와 골드바 피라미드**, 좌측 ATM 부스를 결합하여 금융·경제 랜드마크의 성격을 명확히 드러냈습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.2 × 4.9 × 5.48`** |
| **삼각형 / 정점 수** | **`614`개** / `1842`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`TownBankStoneAndWall`, `TownBankRoofAndMetalAccents`, `TownBankGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-com-bank-001-v1.glb`
- 미리보기 이미지: `outputs/town-bank-mesh-preview-v1.png`
- 사양 문서: `outputs/town-bank-spec-v1.md`
