# EduWorld 건물 3D 에셋 사양서 — 열기구 비행장 & 버너 런칭 타워 (Hot-Air Balloon Port & Launch Tower)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-trn-balloonport-001`
- **건물 이름**: 열기구 비행장 & 버너 런칭 타워 (`Hot-Air Balloon Port & Launch Tower`)
- **분류(Category)**: `building.transport.balloon_port` (열기구 비행장·스카이 투어 런칭 터미널)
- **버전**: `v1.0.0` (`2026-10-25`)
- **선택 이유 및 디자인 의도**:
  - 스카이 시안·선샤인 골드 띠를 두른 비행 터미널 옥상에 **등나무 바구니(Wicker Gondola), 타오르는 오렌지 버너 불꽃, 레드·골드·시안 줄무늬의 초대형 열기구 구피(`Y = 5.92`)**를 세우고, 우측 잔디 필드에 **원형 이착륙 패드와 윈드삭(풍향자루) 타워**를 배치해 하늘로 떠오르는 설렘을 표현했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.2 × 4.8 × 5.92`** |
| **삼각형 / 정점 수** | **`726`개** / `2178`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`BalloonPortStoneAndWall`, `BalloonPortRoofAndMetalAccents`, `BalloonPortGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-trn-balloonport-001-v1.glb`
- 미리보기 이미지: `outputs/balloon-port-mesh-preview-v1.png`
- 사양 문서: `outputs/balloon-port-spec-v1.md`
