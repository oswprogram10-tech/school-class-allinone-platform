# EduWorld 건물 3D 에셋 사양서 — 언덕 천문대 (Hilltop Astronomical Observatory)

- **에셋 이름**: 언덕 천문대 (`Hilltop Astronomical Observatory`)
- **에셋 ID**: `ew3d-bld-sci-observatory-001`
- **버전**: `v1.0.0` (`2026-10-24`)
- **검토 상태**: 사용자 검토 대기 (`ready for user review`)

## 1. 산출물 파일 목록

| 구분 | 파일명 | 크기 / 해상도 |
| :--- | :--- | :--- |
| GLB 3D 모델 | [`ew3d-bld-sci-observatory-001-v1.glb`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/outputs/ew3d-bld-sci-observatory-001-v1.glb) | `151,640 bytes` (`148.1 KiB`) |
| 미리보기 이미지 | [`hilltop-observatory-mesh-preview-v1.png`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/outputs/hilltop-observatory-mesh-preview-v1.png) | `1024 × 1024 px` (2× 슈퍼샘플링 Z-버퍼 렌더) |
| 생성 스크립트 | [`build_hilltop_observatory.py`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/work/build_hilltop_observatory.py) | 절차적 건축 메시 및 GLB/PNG 생성기 |

---

## 2. 건물 유형 선택 및 디자인 의도

### 왜 아홉 번째 에셋으로 '언덕 천문대 (Hilltop Astronomical Observatory)'를 선택했는가?
1. **기존 8개 에셋과 완전히 다른 12각 원통형 로툰다 + 개방형 은백색 반구 돔 + 돌출 망원경 실루엣**:
   - **#1 마을 도서관**(`ew3d-bld-civ-library-001`): 대칭 십자 박공 테라코타 지붕 + 채광창 + 포티코 (`5.0 × 4.8 × 5.2`)
   - **#2 코너 베이커리 상점**(`ew3d-bld-com-bakery-001`): 비대칭 2층 상가 + 2단 슬레이트 블루 맨사드 지붕 (`4.8 × 4.7 × 5.0`)
   - **#3 자연사·과학 박물관**(`ew3d-bld-civ-museum-001`): 중앙 정팔각형 청동 녹청 돔 + 평지붕 난간·트윈 천창 (`5.2 × 4.9 × 5.4`)
   - **#4 정원 단독주택**(`ew3d-bld-res-cottage-001`): L자형 주거 평면 + 우드싱글 교차 박공지붕 + 3면 베이 윈도우 (`4.9 × 4.7 × 4.4`)
   - **#5 마을 소방서**(`ew3d-bld-civ-firestation-001`): 4층 호스·사이렌 망루 탑 + 2연속 소방차 차고 + 톱니형 채광창 (`5.2 × 4.9 × 5.75`)
   - **#6 유리 보타니컬 온실**(`ew3d-bld-edu-conservatory-001`): 주철 리브 골조 + 2단 꺾임 유리 볼트 + 중앙 유리 랜턴 쿠폴라 (`5.1 × 4.8 × 4.85`)
   - **#7 마을 기차역**(`ew3d-bld-trn-station-001`): 전면 복선 철도·침목 + 석조 승강장 캐노피 + 버건디 플럼 시계탑 (`5.3 × 4.8 × 5.35`)
   - **#8 네덜란드식 풍차 방앗간**(`ew3d-bld-ind-windmill-001`): 3단 체감 정팔각 스모크 풍차 타워 + 4날개 대각선 캔버스 블레이드 + 황금 짚단 창고 (`5.1 × 4.7 × 5.859`)
   - **#9 언덕 천문대**(`ew3d-bld-sci-observatory-001`): 천문·우주·지구과학 학습 시나리오의 핵심 랜드마크로, **12각 원통형 관측 로툰다(Rotunda Drum) + 상부 360° 관측 캣워크 회랑 + 개방형 슬릿(Shutter Slot)이 열린 실버 티타늄 반구형 회전 돔 + 34° 상향 각도로 돌출된 황동·미드나잇 네이비 대구경 굴절 망원경 경통 + 우측 옥상 야외 성좌 관측 데크 및 전면 광장 혼천의/해시계 조형물**을 결합했습니다.
2. **비스듬한 상단 시점(Oblique 3/4 Top-Down View)에서의 식별성**:
   - **개방된 관측 슬릿과 돌출된 대구경 굴절 망원경(Protruding Refracting Telescope)**: 은백색 반구형 회전 돔(`#DEE4EC`) 전면 우측(방위각 `30°`)에 열린 짙은 남색 관측 슬릿(`#1B2636`)과 양옆 슬라이딩 셔터 아치 리브 사이로, 황동 경통 링과 밝은 시안색 대물렌즈(`#7AD4DC`)를 갖춘 대구경 망원경이 하늘을 향해 뻗어 나와 상단 시점에서 즉각 천문대임을 알 수 있습니다.
   - **12각 로툰다 타워 & 상부 관측 캣워크 회랑**: 부드러운 파우더 블루(`#C2D2E2`) 12각 원통 타워 상단에 돌출된 아이보리 캣워크 데크(`Y = 3.16`)와 미드나잇 네이비 난간이 회전 돔의 기하학적 입체감을 강조합니다.
   - **우측 연구동 옥상 야외 관측 데크 & 전면 혼천의(Armillary Sundial) 광장**: 우측(`+X`) 천체투영관·연구동 옥상 데크(`Y = 2.70`)에 설치된 **보조 황동 피어 망원경**과 천창, 그리고 전면 광장 좌측(`-X/+Z`)에 세워진 **황동 적도환 해시계/혼천의 기념비**가 작은 맵 크기에서도 선명한 과학 랜드마크 인상을 남깁니다.

---

## 3. 치수, 축, 피벗 및 단위 메타데이터

- **단위 체계**: EduWorld 게임 단위 그대로 저장 (`1` 맵 셀 = `12` 게임 단위)
- **미터 변환값**: 가정하지 않음 (`metersPerGameUnit: null`)
- **기준 원점 (Pivot / Origin)**: 바닥 중앙 `(0, 0, 0)` (최하단 `Y = 0.0`)
- **축 기준**: 위쪽 `+Y`, 정면 `+Z`, 회전축 `+Y`
- **기본 크기 (Bounding Box)**:
  - **폭 (`X`)**: `5.10` 게임 단위 (`-2.55` ~ `+2.55`)
  - **깊이 (`Z`)**: `4.80` 게임 단위 (`-2.40` ~ `+2.40`)
  - **높이 (`Y`)**: `5.45` 게임 단위 (`0.00` ~ `+5.45`, 연구동 옥상 데크 `Y = 2.70`, 회전 돔 정점 `Y = 5.08`, 상단 기상·천문 마스트 피니얼 최고점 `Y = 5.45`)
  - 요구 범위(폭·깊이 `4.5~5.5`, 높이 `2.7~6.0` 게임 단위) 내에 정확히 부합합니다.

---

## 4. 폴리곤(삼각형) 및 메시 구조 점검

- **총 삼각형(Triangles) 수**: **`1,284`개** (제한 `2,500`개 이하 충족, 여유율 `48.6%`)
- **총 정점(Vertices) 수**: **`3,852`개**
- **메시/노드 구성**: 단일 루트 노드(`HilltopObservatory`) 아래 3개 재질 프리미티브로 분할
  - 프리미티브 0 (`ObservatoryStoneAndStucco`): 트래버틴 석조 테라스·광장, 언덕 잔디 보더, 12각 로툰다 및 연구동 파우더 블루 외벽, 애슐러 석조 기단, 아이보리 벨트 코스·캣워크·포티코 기둥
  - 프리미티브 1 (`ObservatoryDomeBrassAndMetal`): 4단 실버 티타늄 반구형 회전 돔, 관측 슬릿 및 슬라이딩 셔터 아치 리브, 미드나잇 네이비·황동 대구경 굴절 망원경 및 보조 망원경, 광장 황동 혼천의/해시계, 옥상 난간·별 엠블럼
  - 프리미티브 2 (`ObservatoryLensAndGlass`): 주 망원경 및 보조 망원경 대물렌즈(`#7AD4DC`), 연구동 옥상 천창, 로툰다 및 연구동 창유리
- **표면 겹침(Z-fighting) 방지 점검**:
  - 12각 로툰다 몰딩 링과 연구동 벨트 코스·파라펫의 교차 구간을 분리하고, 돔 표면 위 슬라이딩 셔터 리브를 반경 방향(`+0.04`)으로 오프셋 배치했습니다. 2D SAT 공면 삼각형 교차 전수 검사 결과 **공면 겹침 `0`건**을 확인했습니다.

---

## 5. 색상·재질·텍스처 구성

- **텍스처 이미지**: 사용하지 않음 (`textures: none`)
- **표현 방식**: 3개의 PBR 재질 슬롯(`baseColorFactor = [1, 1, 1, 1]`) + 선형 공간으로 변환된 정점 색상(`COLOR_0`, `VEC3` float32) 조합

| 슬롯 | 재질 이름 | Roughness | Metallic | 주요 적용 부위 및 색상 팔레트 (sRGB Hex) |
| :---: | :--- | :---: | :---: | :--- |
| `0` | `ObservatoryStoneAndStucco` | `0.90` | `0.00` | 파우더 블루 외벽 (`#C2D2E2`, `#B6C8DA`), 아이보리 트래버틴 트림 (`#F2EFE6`), 석조 기단 (`#9A958C`), 광장 바닥 (`#D6CFC2`, `#BEB7A9`), 잔디 보더 (`#7EA472`) |
| `1` | `ObservatoryDomeBrassAndMetal` | `0.48` | `0.28` | 실버 티타늄 회전 돔 (`#DEE4EC`, `#C6D0DC`), 미드나잇 네이비 셔터·경통 (`#2E425C`), 관측 슬릿 내부 (`#1B2636`), 폴리시드 브라스 골드 (`#E8B84E`), 옥상 슬레이트 데크 (`#526070`) |
| `2` | `ObservatoryLensAndGlass` | `0.14` | `0.14` | 망원경 대물렌즈·상부 유리 (`#7AD4DC`), 하부 청록 유리 (`#4C949E`) |

---

## 6. 출처 및 라이선스

- **출처 (Source)**: 외부 3D 모델이나 이미지 텍스처를 일체 가져오지 않고, 작업 공간 내 [`build_hilltop_observatory.py`](file:///C:/Users/oswtv/Documents/Codex/2026-10-24/eduworld-asset-modeling/work/build_hilltop_observatory.py) 스크립트로 직접 설계·생성한 오리지널 절차적 에셋입니다.
- **라이선스 (License)**: 프로젝트 내부 전용 에셋 (`internal project asset; not assigned for public redistribution`).
