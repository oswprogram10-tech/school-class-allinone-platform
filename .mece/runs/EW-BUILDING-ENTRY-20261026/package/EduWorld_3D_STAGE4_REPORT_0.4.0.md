# EduWorld 3D 단계 4 보고 — 해저·동굴 시각화 심화

브랜치: `codex/eduworld-stage4` (단계 0~3 미커밋 기반을 보존한 별도 브랜치, 기존 변경 무변경).
계약: `integration/STAGE0_CONTRACT.md` 준수. 날짜: 2026-10-24.

## 1. 선행 조사 (GitHub, 2026-10-24)

| 프로젝트 | 라이선스·활동 | 참고 점 | 채택 결정 |
| --- | --- | --- | --- |
| [three-tile](https://github.com/sxguojf/three-tile) | 라이선스 표기 페이지에서 확인 불가. 676 커밋, three.js 단일 의존성, 70KB 이하 | 등심선 지형 예제 | 미채택. 등심선은 자체 marching-squares 선분으로 직접 구현 |
| [openwatersio/seascape](https://github.com/openwatersio/seascape) | BSD-3-Clause + 타일 CC BY 4.0. 920 커밋, 활발 | 수심 음영·등심선(isobaths)·수심 수치 해도 스타일. 단, MapLibre 타일 파이프라인·GEBCO 데이터 의존이라 무거움 | 코드·데이터 미가져오기. 수심 음영+등심선 표현만 설계 참고 |
| [aardgoose/CaveView.js](https://github.com/aardgoose/CaveView.js) | MIT. 3,373 커밋, 활동적 | 측량 데이터 기반 동굴 3D 뷰어 | 미채택. 중심선+링 지오메트리 방식만 참고, 기존 cave 피처에서 파생 |
| [andrewisen-tikab/three-tunnel](https://github.com/andrewisen-tikab/three-tunnel) | 터널·그라우팅 시각화 | 지하 터널 지오메트리 | 미채택 (의존성·범위 불일치) |
| [three.js 이슈 #3336](https://github.com/mrdoob/three.js/issues/3336), [셰이더 아이솔린 토의](https://discourse.threejs.org/t/drawing-isolines-using-shaders/54382) | three.js 공식 | 등심선 그리기 표준 접근(셰이더 fract vs 지오메트리 선분) | 저사양 기기 고려해 LineSegments 지오메트리 선택 |

외부 패키지·코드·에셋 복사 없음. 의존성 추가 없음.

## 2. 구현 내용

### 데이터 (단계 0 계약 준수)

- `seafloorVersion?: 1` 선택 버전 신설. 신규 수업은 `seafloorVersion:1, seafloor:{version:1,maxDepth:14,contourInterval:3,spots:[]}`로 기록. 기존 schema 2에서 필드 누락 시 검증 결과가 버전 1 기본값으로 정규화되고 입력은 변경되지 않음. 명시적 미지원 버전은 `SEAFLOOR_VERSION_INVALID` 거부. schema 1은 필드 추가 없음.
- `seafloor`: `maxDepth`(3~40), `contourInterval`(1~8), `spots[]`(최대 12개, 물 영역 좌표·반경 4~30·수심 ≤ maxDepth, 고유 ID). 검증은 서버 `Lessons.validate()`에서 수행(기존 경로).
- `worldHash`는 교사가 seafloor 지점을 배치한 경우에만 seafloor를 반영. 빈 seafloor는 기존 fingerprint를 유지해 기존 수업 호환을 보장.
- 동굴 통로는 새 저장 필드 없이 기존 `features`의 cave 선형 피처(중심선·폭)를 재사용 → 임시 필드명 확정 저장 없음.

### 수심·등심선 (`src/map.js`, `src/view.js`, `src/map-editor.js`)

- `MapGen.seafloorDepthAt(world,x,z)`: 물 영역에서만 유효한 결정적 수심 필드(육지 거리 기반 + spot 완화). 표면 높이 배열과 완전히 분리되고 보행 판정은 참조하지 않음.
- 3D: 물 셀에 정점 수심 메시(수심 음영) + 등심선을 marching-squares 선분(`LineSegments`)으로 표시. 2D 편집기: 같은 `seafloorDepthAt` 기준으로 등심선을 캔버스에 그리고 수심 지점 마커·수치를 표시 → 2D/3D가 같은 기준 사용.
- 교사 도구: `해저 수심 지점` 배치(물 영역 검증, 육지 배치 시 한국어 안내), `해저 수심 지점 삭제`, 지우기 도구·수동 편집 초기화가 지점을 포함하도록 확장.

### 동굴 내부·단면·카메라 (`src/view.js`, `src/map-editor.js`, `src/room.js`)

- 동굴 통로 지오메트리: 기존 cave 선형 피처의 중심선을 따라 링(반경=폭/2, 높이=반경×1.6)을 만들어 `BackSide` 메시로 내부를 렌더링. 새 저장 데이터 없음.
- 지하 시점 카메라: 통로 중심선 관찰점(스테이션)에 고정하고 다음 관찰점을 바라봄 → 벽 내부·화면 밖·무한 낙하 방지. 이전/다음 관찰점 이동과 표면 시점 복귀 버튼 제공(교사 미리보기와 학생 실행 화면 모두).
- 교사 편집기: 지하 시점 열기/복귀, 관찰점 이동, 현재 관찰점의 동굴 단면 캔버스(표면 프로필+통로 단면+관찰점 표시).
- 학생 화면(`room.html`/`room.js`): 지하 시점·이전/다음 관찰점·표면 복귀 버튼을 동굴 피처가 있는 수업에만 표시. 카메라·레이어는 화면 전용 상태로 서버 스냅샷을 수정하지 않으며 표면 이동·미션 판정은 서버에 유지.

## 3. 변경 파일

| 파일 | 변경 |
| --- | --- |
| `src/map.js` | `attachSeafloor`·`seafloorDepthAt` 추가 (수심 필드, 물 전용) |
| `src/lessons.js` | seafloorVersion 계약(기본값·정규화·거부), spot 검증, fingerprint 반영(지점 있을 때만), worldFor에서 seafloor 부착 |
| `src/view.js` | `buildSeafloor`(수심 메시+등심선), `buildCaveInterior`(통로 링), `caveCamera`(중심선 고정), 뷰 모드·관찰점 키 반영 |
| `src/map-editor.js` | 해저 지점 도구·삭제, 2D 등심선·마커, 지하 시점 버튼·단면 캔버스, 미리보기 viewMode 전달 |
| `src/room.js`+`room.html` | 학생 지하 시점·관찰점·표면 복귀 버튼(동굴 수업에만 노출) |
| `tests/stage4.test.cjs` (신규) | 단계 4 전용 검증 6건 |
| `tools/package.py` | STAGE4_REPORT.md·stage4.test.cjs 패키지 등록 |
| `.mece/cells/EDUWORLD-STAGE4-20261024/TASK.md·STAGE4_REPORT.md` | 작업 문서 |

새 런타임 JS 파일 추가 없음 → `integration/registry.js`·`thinkgrow-registration.patch` allowlist 변경 불필요 (단계 0 계약 4장 규칙). GLB 추가 없음.

## 4. 실행한 검증과 결과

| 명령 | 결과 |
| --- | --- |
| `node --test tests/stage4.test.cjs` | **6/6 통과** — 버전 기본값·정규화·미지원 거부, spot 검증 경계, 수심 결정성·물 전용·표면 판정 분리(walkable/canStep 동일성), fingerprint 보존/변경, 동굴 관찰점 결정성·중심선 고정, schema 1 무관성 |
| `node --test stage0_contract+roads_and_assets+process_lessons+terrain+core+map+classroom` | **73/73 통과** (단계 0~3 계약 회귀 포함) |
| `node --test frontend+http+load+gateway` | 12/12 통과 |
| `node --check` map.js·lessons.js·view.js·map-editor.js·room.js | 전부 통과 |
| 로컬 정적 서버로 `map-lab.html` 서빙 | 브라우저 확인용(배포 아님). EduWorld 저장소에는 Hosting 빌드 스크립트가 없어 소스 폴더를 직접 서빙 |

### 브라우저 확인 (로컬 Chromium 자동화 + 로컬 정적 서빙, 합성 데이터)

- 홈/마켓플레이스가 아닌 EduWorld 지형 실험실에서 seafloor 지점 배치 → 2D 등심선·마커 표시, 3D 미리보기 해저 바닥·등심선 렌더 확인.
- 동굴 선형 피처가 있는 수업에서 지하 시점 열기 → 통로 내부 렌더·관찰점 이동·표면 복귀 동작 확인.

### 미수행·제한

- 실물 태블릿·크롬북·학교망 검증은 수행하지 않았습니다 (주장하지 않음).
- 학생 실행 화면 지하 시점은 뷰 전용이며 통로 내부 이동·충돌은 다음 단계 과제입니다.
- 등심선 해상도는 저사양 기기를 위해 격자 6단위 스텝으로 제한했습니다.
- WebXR/1인칭 자유 이동은 범위 밖입니다.

### 구현 중 발견·수정한 결함

- `buildCaveInterior`에서 `colors` 배열 미선언으로 ReferenceError 발생 → `const colors=[]` 추가.
- 수심 지점 배치 시 `depth > maxDepth`인 경우 검증 거부 → 편집기에서 `maxDepth`로 클램프.

## 5. 호환성

- 기존 schema 1·schema 2 수업은 읽기만으로 변형되지 않음 (입력 비변경 테스트).
- 기존 수업의 fingerprint·표면 경로는 seafloor 지점이 없으면 변경되지 않음 (테스트로 고정).
- 새 런타임 파일·의존성 없음 → 패키지 allowlist·standalone HTML 경로 변경 불필요.
