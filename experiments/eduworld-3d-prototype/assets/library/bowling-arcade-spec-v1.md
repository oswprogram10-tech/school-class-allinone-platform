# EduWorld 건물 3D 에셋 사양서 — 볼링장 & 아케이드 홀 (Town Bowling Alley & Retro Arcade Hall)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-cul-bowling-001`
- **건물 이름**: 볼링장 & 아케이드 홀 (`Town Bowling Alley & Retro Arcade Hall`)
- **분류(Category)**: `building.cultural.bowling_arcade` (여가·스포츠 엔터테인먼트 시설)
- **버전**: `v1.0.0` (`2026-10-24`)
- **선택 이유 및 디자인 의도**:
  - 3연속 톱니형 구기(Googie) 레트로 지붕과 네온 터쿼이즈 파일런 사인탑, 옥상 정중앙의 **초대형 볼링핀(`Y = 5.88`, 붉은 2줄 넥 스트라이프)과 터쿼이즈 볼링공 조형물**, 우측 야외의 **메이플 우드 미니 볼링 레인·6핀 세트·볼 리턴기**를 배치하여 한눈에 볼링장임을 알아볼 수 있게 설계했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.3 × 4.9 × 5.88`** |
| **삼각형 / 정점 수** | **`1346`개** / `4038`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`BowlingArcadeStoneAndWall`, `BowlingArcadeRoofAndMetalAccents`, `BowlingArcadeGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-cul-bowling-001-v1.glb`
- 미리보기 이미지: `outputs/bowling-arcade-mesh-preview-v1.png`
- 사양 문서: `outputs/bowling-arcade-spec-v1.md`
