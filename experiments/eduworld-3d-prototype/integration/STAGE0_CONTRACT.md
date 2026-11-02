# EduWorld 3D 단계 0 — 기준선과 데이터 계약

상태: 확정·구현됨 (2026-10-24 기준). 이 문서는 단계 0 완료본이며, 단계 4·5 이후 기능은 이 계약을 따라야 한다.

## 1. 기준 호출 경로

### 수업 편집·저장·실행

- 교사 화면 `src/teacher.js`가 편집 중인 수업 초안을 소유한다. `src/map-editor.js`의 `commit()`은 `Lessons.validate()`를 거친 복사본을 편집기에 반영하고 교사 화면에 전달한다.
- 교사가 명시적으로 저장하면 `src/api.js`와 `server.cjs`의 수업 API가 `server/classroom.cjs`의 `createLesson()` 또는 `saveLesson()`을 호출한다. 서버도 `Lessons.validate()`를 실행하고 `server/store.cjs`의 `Store.save()`에 초안을 기록한다. 저장 버전이 다르면 `EDIT_CONFLICT`로 거부한다.
- 발행은 저장된 초안을 복사해 `revisions[]`에 추가한다. 회차 시작은 선택한 초안 또는 판본을 `runs[].lesson`에 복제해 고정한다. 시작 후 초안 수정은 실행 중인 회차의 사본을 바꾸지 않는다.
- `Store.load()`는 저장 JSON을 읽어 상태에 배정하며 그 자체로 저장이나 수업 마이그레이션을 하지 않는다. 회차 시작은 저장된 레슨을 검증 없이 실행 사본으로 복제한다. 회차 상태를 보존하려고 전체 저장소 JSON은 정상 저장될 수 있지만, 이때 기존 초안의 필드나 정규화 상태는 바뀌지 않는다.

주요 파일: `src/teacher.js`, `src/map-editor.js`, `src/api.js`, `src/lessons.js`, `server.cjs`, `server/classroom.cjs`, `server/store.cjs`.

### 지도 생성과 서버 경로 판정

- `Lessons.defaultLesson()`은 새 schema 2 수업을 만들며 `MapGen.defaults()`의 설정을 사용한다.
- `Lessons.validate()`는 schema 1 기존 지도와 schema 2 지형 지도를 구분한다. schema 2 지도는 `MapGen.normalize()`와 `MapGen.generate(seed, map)`을 사용한다.
- `src/map.js`가 설정·시드·생성기 버전을 바탕으로 셀, 고도, 도로망을 결정적으로 계산한다. 경로 검사와 실제 이동은 서버가 `Lessons.path()`, `walkable()`, `canStep()`을 사용해 판정한다.
- 자동 도로는 시드 기반으로 만들고 수동 도로는 `roadGraph.version: 1`의 노드·구간을 사용한다. 지도 경계·물·경사 및 목적지 도달 가능성을 검증한다.

주요 파일: `src/lessons.js`, `src/map.js`, `server/classroom.cjs`.

### 에셋 배치와 렌더링

- 배치 데이터는 수업의 `assets[]`가 소유한다. schema 2의 항목은 에셋 ID와 위치·회전·크기를 가진다.
- `Lessons.validate()`가 `src/assets.js`의 레지스트리를 기준으로 에셋 ID, 배치 가능 지형, 도로 회피와 충돌을 검사한다. `src/view.js`와 `src/glb-loader.js`가 등록된 모델을 렌더링한다.
- GLB 파일을 `assets/`에 추가하면 배포 파일 탐색에 포함되지만, 교사가 선택할 수 있게 하려면 별도로 `src/assets.js` 레지스트리에 항목을 등록해야 한다.

주요 파일: `src/map-editor.js`, `src/lessons.js`, `src/assets.js`, `src/glb-loader.js`, `src/view.js`.

### 지형 과정 편집·미리보기·실행

- 수업의 과정 정의는 schema 2의 `processLessons[]`다. 편집기는 초안 사본을 수정하고 `commit()` 시 검증한다.
- `src/process.js`의 `deriveScene()`은 과정·단계에 따른 지형·물·오버레이를 파생 장면으로 계산한다. 미리보기는 저장된 초안이나 기본 월드를 직접 덮어쓰지 않는다.
- 수업 실행 중 과정 시작·단계 변경은 교사 요청을 `Classroom.control()`이 실행 수업의 과정 정의와 대조해 결정한다. 학생 응답은 활성 회차의 과정·단계 ID에 묶어 서버가 저장한다. 학생 스냅샷에는 본인 응답만 포함한다.

주요 파일: `src/map-editor.js`, `src/process.js`, `src/room.js`, `server/classroom.cjs`.

### 학급 실시간 운영과 재접속

- 회차 수업·학생 위치·도움 표시·짝·역할·완료 기록은 `runs[id]`가 소유하고 `Store`가 저장한다. 교사 제어와 학생 명령은 `Classroom.control()`·`command()`가 회차·학급·역할·탭을 확인한 뒤 갱신한다.
- 교사·학생 화면은 API 전체 스냅샷과 SSE를 사용한다. 재접속 시 브라우저 표시 상태를 복원 원본으로 쓰지 않고 서버에 저장된 현재 회차 스냅샷을 다시 받는다.
- 학생 탭 임대(`actorId → tabId, seen`)는 프로세스 메모리 상태다. 첫 입장은 현재 탭을 등록하고 이전 탭을 교체한다. 연결 복구 요청은 동일한 탭 ID 또는 서버 재시작으로 임대가 사라진 경우에만 등록되며, 다른 탭이 이미 입장했으면 `TAB_REPLACED`로 거부한다.
- 서버 재시작 뒤 회차 상태는 저장본에서 복원되고 연결 임대는 복원되지 않는다. 학생 화면은 같은 탭 ID로 복구를 요청한 뒤 서버의 최신 전체 상태를 받아 이동·역할·진행을 이어간다. 연결이 끊긴 동안 이동 입력은 멈춘다.
- 회차가 `ended`이거나 `currentRun`과 요청 `runId`가 다르면 서버가 `RUN_STALE`로 명령을 거부한다. 저장된 과거 회차를 현재 수업처럼 실행하지 않는다.

주요 파일: `src/room.js`, `server/classroom.cjs`, `server.cjs`, `server/store.cjs`.

## 2. 소유 데이터와 판정 책임

| 데이터 | 저장·소유 위치 | 수정·판정 책임 |
| --- | --- | --- |
| 교사 편집 중 상태 | `teacher.js` 초안 및 `MapEditor.lesson` 사본 | 교사 편집기. 명시적 저장 전에는 서버 초안에 반영되지 않음 |
| 저장된 초안 | `Store.data.lessons[id].draft` | 소유 교사의 명시적 저장만 갱신; 서버가 버전 충돌과 수업 스키마를 판정 |
| 발행 판본 | `lessons[id].revisions[]` | 서버가 저장 초안에서 복제하며 판본 자체는 불변 |
| 실행 중 수업 | `runs[id].lesson` | `Classroom.start()`가 회차 시작 때 복제; 초안 수정과 분리 |
| 과정 진행 상태 | `runs[id].process` | 교사 제어 요청을 서버가 허용된 과정·단계와 대조해 갱신 |
| 학생 응답 | `runs[id].processResponses` | 서버가 회차·학생·과정·단계에 묶어 저장; 학생 간 비공개 |
| 학급 운영 상태 | `runs[id].actors`, `pairs`, `results`, `frozen`, `status` | 서버가 위치·도움 요청·짝 진행·정지·완료를 판정하고 저장 |
| 탭 연결 임대 | `Classroom.connections` 프로세스 메모리 | 인증된 현재 탭만 학생 명령 가능; 서버 재시작 뒤 같은 탭 복구 또는 새 탭 입장으로 다시 등록 |
| 생성 지도 | 수업 설정에서 파생되는 `world` | `MapGen`이 생성하고 서버가 이동·경로 유효성을 판정 |
| 수업 편집 원본 | 수업의 `map`, `features`, `assets`, `closures`, `seafloor`, 과정 정의 | 교사 편집기와 서버 스키마 검증 |

저장소 외부 형식은 `Store`의 `schema: 1`이며 `teachers`, `sessions`, `invites`, `lessons`, `classes`, `runs`를 포함한다. 수업 형식은 schema 1(기존 평면 지도)과 schema 2(확장 지도)를 유지한다. schema 2 지도는 `map.version: "0.4.0"`, `cellSize: 12`를 사용하고 수동 도로망은 `roadGraph.version: 1`을 사용한다. 에셋 레지스트리 항목도 `version: 1`을 사용한다.

`worldHash`는 지도와 표면 지형의 지문이다. 해저 설정은 수심 지점을 하나 이상 둔 경우 `seafloor` 전체가 포함되며, 지점이 없으면 기존 지문을 유지한다. 따라서 지점이 없는 수업의 `maxDepth`·등심선 간격 변경은 현재 `worldHash`에 반영되지 않는다. 과정 수업 정의와 학생 응답의 버전/무결성 해시로 취급하면 안 된다. 실행의 전체 수업 사본은 `runs[].lesson`에 보관된다.

## 3. 확정된 schema 2 호환 계약

수업 전체 schema 번호를 올리지 않고 새로 추가된 하위 데이터마다 선택적 버전과 결정적인 기본값을 둔다.

| 필드 | 새 수업 기본값 | 기존 schema 2에서 필드 누락 시 | 명시적 미지원 버전 |
| --- | --- | --- | --- |
| `featuresVersion` | `1` | 버전 표기 누락은 1로 해석; `features` 누락은 `[]` | `FEATURES_VERSION_INVALID`로 거부 |
| `seafloorVersion` 및 `seafloor.version` | `1`; 기본 `seafloor`는 `{ version: 1, maxDepth: 14, contourInterval: 3, spots: [] }` | 상위 버전 표기 누락은 1로 해석; `seafloor` 누락은 기본 설정 | 상위 버전 오류는 `SEAFLOOR_VERSION_INVALID`, 내부 `version` 오류는 `SEAFLOOR_INVALID` |
| `processLessonsVersion` | `1` | 버전 표기 누락은 1로 해석; `processLessons` 누락은 `[]` | `PROCESS_VERSION_INVALID`로 거부 |

규칙:

1. 새 `Lessons.defaultLesson()`은 `featuresVersion`, `processLessonsVersion`, `seafloorVersion`을 `1`로 기록한다. 기본 지형 피처는 빈 배열, 표준 과정은 2종, 해저 설정은 기본값으로 시작한다.
2. 기존 schema 2에서 하위 버전 필드가 없으면 버전 1로 해석한다. 지형 피처·과정 배열이 없으면 빈 배열, 해저 설정이 없으면 기본 설정으로 검증 결과를 만든다. 기존 수업에 표준 과정이나 수심 지점을 자동 삽입하지 않는다.
3. `Lessons.validate()`는 원본 입력을 변경하지 않는다. 명시적으로 편집을 반영하거나 저장할 때 검증 결과에 버전 1과 해당 데이터의 기본값을 정규화한다.
4. 지원하지 않는 명시적 버전은 변환하거나 무시하지 않고 위 오류 코드로 거부한다.
5. schema 1은 기존 형식으로 유지하며 schema 2 전용 버전 필드, 해저 설정과 과정 정의를 추가하지 않는다.
6. 저장소 로드 자체는 기존 레슨을 변환하거나 저장하지 않는다. 회차 시작 시 전체 상태가 저장될 수 있으나 기존 초안 객체는 원형을 유지하고 실행 사본에도 그대로 복사된다. 교사가 편집한 수업을 명시적으로 저장하면 저장 API의 검증 결과가 적용된다.
7. 지도 설정·과정 초안·발행 판본·실행 회차는 서로 다른 사본 경계를 지킨다. 미리보기 파생 장면은 저장 데이터를 수정하지 않는다.
8. 이동, 미션 진행, 과정 단계와 학생 답변의 최종 판정은 서버가 한다. 클라이언트 계산 결과만으로 상태를 확정하지 않는다.

## 4. 변경과 패키징 규칙

- 이 단계에서 새 브라우저 런타임 정적 파일을 추가하지 않았다. `Lessons`와 `Classroom`이 이미 등록된 런타임 파일이기 때문에 런타임 allowlist나 standalone 인라인 스크립트 목록 변경은 필요하지 않다.
- 단계 계약·구현 보고서와 자동 검증 파일은 `tools/package.py`의 명시 목록과 문서 산출물 목록에 포함한다.
- 앞으로 런타임 JS/HTML/CSS를 새로 추가하면 `integration/registry.js`와 `tools/integration_patch.py`의 런타임 allowlist, `tools/package.py`의 ZIP 및 standalone HTML 포함 목록을 모두 확인한다. GLB는 `assets/` 하위 재귀 검색에 맡기고 레지스트리의 ID·출처·라이선스를 따로 등록한다.
- 기존 미커밋 변경을 초기화·덮어쓰기·일괄 스테이징하지 않는다. 기능 경계로 바뀐 파일을 확인하고 개별 변경 단위로 관리한다.

## 5. 오픈소스 선행 조사와 채택 범위

2026-10-24 기준으로 유사한 설정 검증·버전 관리 도구를 비교했다.

| 프로젝트 | 라이선스·접근 | 확인한 주의점 | 이 프로젝트에 적용한 결정 |
| --- | --- | --- | --- |
| [sindresorhus/conf](https://github.com/sindresorhus/conf) | MIT. 설정 스키마, 기본값, 마이그레이션 지원 | README가 마이그레이션의 알려진 문제를 설명한다. EduWorld의 브라우저 JS와 CommonJS 서버 경로에 불필요한 의존성과 설정 저장 규칙을 더할 수 있음 | 외부 패키지는 추가하지 않고, 선택적 버전·명시적 기본값·미지원 버전 거부 원칙만 참고 |
| [colinhacks/zod](https://github.com/colinhacks/zod) | MIT. 선언적 런타임 스키마 검증 | TypeScript 우선 생태계와 의존성/번들 비용이 현재 평문 브라우저 JS 및 CommonJS 서버에 추가됨. 자체 `Lessons.validate()`가 이미 서버·브라우저에서 공유됨 | 검증 프레임워크를 추가하지 않고 기존 검증기를 계약의 단일 지점으로 유지 |

외부 프로젝트 코드를 복사하지 않았다. 필요한 동작은 기존 검증기에 좁게 추가했다. 라이선스·유지관리·의존성에 관한 향후 변경은 도입 시점에 다시 확인한다.

## 6. 단계 0 완료 근거

- `tests/stage0_contract.test.cjs`는 신규 기능·과정 기본값, 구버전 schema 2 누락 필드의 정규화와 입력 비변경, 미지원 버전 거부, schema 1 보존, `Store.load()` 후 회차 시작까지 기존 초안의 구조 보존을 다룬다. 해저 설정 기본값과 호환성은 `tests/stage4.test.cjs`에서도 고정한다.
- 프로세스·지형·에셋의 호출 경로와 소유 데이터, 서버 판정 주체 및 정적 패키지 포함 위치는 위 표와 목록에 기록했다.
- 자동 테스트는 저장소의 `tests/README.md`에 적힌 명령으로 실행한다. 실제 학교 기기·학교망 검증과 배포는 단계 0의 범위가 아니다.



