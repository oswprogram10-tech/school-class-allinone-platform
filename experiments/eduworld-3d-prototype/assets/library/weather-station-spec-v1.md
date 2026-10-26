# EduWorld 건물 3D 에셋 사양서 — 기상 관측소 & 도플러 레이더 타워 (Town Meteorological Weather Radar Station)

## 1. 개요 및 건물 선택 이유
- **에셋 ID**: `ew3d-bld-sci-weather-001`
- **건물 이름**: 기상 관측소 & 도플러 레이더 타워 (`Town Meteorological Weather Radar Station`)
- **분류(Category)**: `building.science.weather_station` (기상 과학·예보 관측 시설)
- **버전**: `v1.0.0` (`2026-10-24`)
- **선택 이유 및 디자인 의도**:
  - 주황·흰색 안전 스트라이프 팔각 타워 위에 우뚝 솟은 **구형 도플러 기상 레이더 돔(Geodesic Radome, `Y = 5.95`)**과 옥상 3컵 풍속계, 우측 관측 잔디마당의 **백엽상(Stevenson Screen)·우량계·줄무늬 풍향자루(Windsock)**를 조합해 천문대(반구 슬릿 돔)와 명확히 구별되는 기상 관측소의 실루엣을 완성했습니다.

## 2. 치수, 축 및 피벗 사양
| 항목 | 사양 |
| :--- | :--- |
| **단위 / 미터 변환값** | EduWorld 게임 단위 (`metersPerGameUnit: null`) |
| **기준 원점 / 축** | 바닥 중앙 `(0, 0, 0)` / 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y` |
| **전체 크기 (`폭 × 깊이 × 높이`)** | **`5.3 × 4.9 × 5.95`** |
| **삼각형 / 정점 수** | **`978`개** / `2934`개 (동일 평면 겹침 `0`건) |
| **재질 슬롯** | `3`개 (`WeatherStationStoneAndWall`, `WeatherStationRoofAndMetalAccents`, `WeatherStationGlassAndWater`) |

## 3. 산출물 파일
- GLB 모델: `outputs/ew3d-bld-sci-weather-001-v1.glb`
- 미리보기 이미지: `outputs/weather-station-mesh-preview-v1.png`
- 사양 문서: `outputs/weather-station-spec-v1.md`
