# GAME-V12 — EduWorld 자료 묶음 도구

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 4장(4-1~4-6), 5장 GAME-V12, 7장 결정 2·5. 근거 숫자: `docs/game-modules/reports/GAME-V0-measure.md` 4절.

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV12`
- 브랜치: `task/GAME-V12-sonnet` (`task/GSPLIT-plan` 7a556256에서 가름)
- 이 폴더에는 `experiments/eduworld-3d-prototype/assets/`와 `graphify-out/cache/`가 없다(일부러 받지 않음). 실제 자료는 `D:\ThinkGrow-Work\thinkgrow-school-apply\experiments\eduworld-3d-prototype\assets`를 **읽기만** 한다.

## 목표
EduWorld 3D 자료(GLB 6천여 개, 1.9GB)를 앱 이미지에서 떼어 공개 버킷에 올릴 수 있는 모양으로 만드는 도구를 만든다. 도구는 파일을 만들고 비교하고 확인만 한다. 버킷을 만들거나 올리는 일은 사용자가 한다.

## 만들 파일
- `scripts/eduworld_asset_pack.py` (표준 라이브러리만)
- `tests/test_eduworld_asset_pack.py`
- `docs/game-modules/runbooks/eduworld-asset-pack.md` (사용자가 따라 할 실행 설명서)

## 구현 결정

### 출력 구조 (`build`)
```
<out>/
  blobs/<해시 앞 2자>/<sha256>.glb      gzip 6단계로 압축한 바이트. 해시는 압축 전 내용 기준
  blobs/<해시 앞 2자>/<sha256>.json     목록 조각(gzip). 해시는 압축 전 내용 기준
  packs/eduworld-library/<버전>/pack.json   압축하지 않음
  upload-manifest.json                  올릴 파일마다 경로·Content-Type·Content-Encoding·Cache-Control (버킷에 올리지 않는 파일)
```
- gzip은 6단계, `mtime=0`으로 해서 같은 입력이면 같은 바이트가 나오게 한다. 출력 전체가 실행마다 같아야 한다(시각·실행 환경을 넣지 않는다. 키 순서 고정).
- 내용이 같은 GLB는 조각 하나로 합쳐진다(해시 주소라서 자연히 그렇게 된다). 합쳐진 수를 보고한다.
- `pack.json` 모양:
```json
{
  "schema": 1,
  "id": "eduworld-library",
  "version": "<버전>",
  "blob_count": 0, "raw_bytes": 0, "stored_bytes": 0,
  "catalog": {
    "fields": ["…원래 목록의 열…", "hash", "bytes"],
    "parts": [{"key": "<종류>", "count": 0, "hash": "<조각 json의 sha256>", "bytes": 0}]
  },
  "files": {"<assets 폴더 기준 상대 경로>": {"hash": "<sha256>", "bytes": 0}}
}
```
  - `catalog.parts`의 조각 하나는 `{"fields": […], "assets": [[…행…], …]}` — 원래 `asset-catalog.json`과 같은 행 모양에 `hash`, `bytes`(압축 전 크기) 두 열을 붙인 것.
  - 조각을 나누는 기준: 편집기 화면이 자료 목록을 탭·분류로 나눠 보여 줄 때 쓰는 열을 `experiments/eduworld-3d-prototype/src/`에서 찾아 그 열로 나눈다(계획은 13개 종류로 적었다). 찾지 못하면 `category` 열(4개)로 나누고 그렇게 했다고 보고한다.
  - `files`: 목록(`asset-catalog.json`)에 없는 GLB(게임 코드가 경로로 직접 쓰는 내장 모델 등). `assets/` 아래의 모든 `.glb`가 `catalog`나 `files` 중 한 곳에는 나와야 한다.
- 목록의 `path` 열 값은 그대로 둔다(게임 저장소가 옮겨 올 때 쓴다). 화면은 `hash`로 받는다.
- 올리지 않는 것: `.png` 미리보기와 `.glb`·목록 밖의 모든 파일. 출력에 `.glb`·`.json` 말고 다른 확장자가 생기면 실패.
- 한도(넘으면 실패): 파일 하나 20MB(압축 전), 묶음 전체 5GB(압축 전).
- `upload-manifest.json`의 헤더 값
  - `blobs/**`: `Cache-Control: public, max-age=31536000, immutable`, `Content-Encoding: gzip`, `Content-Type: model/gltf-binary`(`.glb`) 또는 `application/json`(`.json`)
  - `packs/**/pack.json`: `Cache-Control: public, max-age=3600`, `Content-Type: application/json`, 압축 없음

### 버전 규칙 (4-5절)
- `--version <값>`은 필수이고 `[A-Za-z0-9._-]{1,32}`만 받는다.
- `--previous <이전 pack.json과 그 조각들이 있는 build 출력 폴더>`를 주면, 이전 버전의 목록에 있던 `assetId`가 새 버전에 하나라도 빠지면 실패하고 빠진 id를 보여 준다. `files`의 경로가 빠진 것도 같다.
- 지우는 대신 숨기는 `deprecated` 표시는 이번에 만들지 않는다(목록 원본에 그 열이 생길 때 한다). 실행 설명서에 "자료를 지우지 않는다"는 규칙만 적는다.

### 명령
| 명령 | 하는 일 |
|---|---|
| `build --assets <폴더> --out <폴더> --version <값> [--previous <폴더>] [--game-out <폴더>]` | 위 출력을 만든다. 원본은 읽기만. 끝에 요약(개수, 압축 전·후 크기, 합쳐진 수, 종류별 조각 크기)을 찍는다 |
| `plan --out <build 출력 폴더> --bucket-listing <파일> --plan-out <파일>` | 사용자가 `gcloud storage ls --recursive gs://<버킷>/`로 뽑은 목록과 비교해, 버킷에 없는 파일만 적은 목록을 만든다. 직접 올리지 않는다 |
| `verify --out <build 출력 폴더> --base <공개 주소> [--sample 50] [--seed N]` | 공개 주소에서 무작위로 받아 해시·헤더(`immutable`, `Content-Encoding: gzip`, CORS)를 확인한다. 읽기만. 주소는 `https://storage.googleapis.com/`으로 시작해야 한다(시험용으로 `http://127.0.0.1` 허용) |

- `--game-out <폴더>`: 게임 저장소(`server-games/tg-eduworld-3d/`)에 넣을 파일 둘을 쓴다 — `asset-catalog.json`(전체 목록 한 파일, `hash`·`bytes` 열 포함)과 `asset-pack.json`(`{"id": "eduworld-library", "version": "<값>", "files": {…}}`).
- `build`는 `--out` 폴더가 비어 있지 않으면 실패한다(`--force`를 주면 그 폴더를 지우고 다시 만든다. 지우기 전에 그 폴더에 `upload-manifest.json`이 있는지 확인해서 엉뚱한 폴더를 지우지 않게 한다).
- 경로 인자는 원본 폴더(`--assets`) 안에 `--out`이 들어가면 실패한다.

### 실행 설명서 (`eduworld-asset-pack.md`)
사용자가 그대로 따라 할 수 있게 명령을 적는다. 값은 자리 표시(`<버킷>`)로 둔다.
1. `build` 돌리기(예상 시간과 출력 크기 포함).
2. 버킷 만들기: 프로젝트 `schoolclassscorecheck`, 지역 서울 `asia-northeast3`, 균일 접근 제어, `allUsers`에 객체 읽기(`roles/storage.legacyObjectReader`, 검수에서 `objectViewer`를 고침)만, 목록 보기는 주지 않음, CORS는 API 주소와 앱 주소의 GET만.
3. 올리기: `gcloud storage cp`(또는 `rsync`)로 `blobs/`와 `packs/`를 헤더와 함께 올리는 명령. 이미 gzip된 파일이므로 다시 압축하지 않게 하는 옵션을 적는다. 명령은 문서로 확인한 것만 적고, 확인하지 못한 옵션은 "확인 필요"라고 적는다.
4. `verify` 돌리기.
5. 프로젝트 예산 알림.
6. 다음 버전을 낼 때: `--previous`, `plan`으로 새 파일만 올리기, 자료를 지우지 않는 규칙.
- 비용·크기 숫자는 `build`가 낸 실제 값을 적는다.

## 시험 (`tests/test_eduworld_asset_pack.py`)
작은 가짜 자료 폴더(임시 폴더에 GLB 몇 개와 목록)를 만들어서:
1. `build`를 두 번 돌려 출력이 바이트까지 같다.
2. 조각을 풀면 원본과 같고, 파일 이름의 해시가 압축 전 내용의 sha256이다.
3. `--previous`로 id가 빠진 것을 잡는다. 빠지지 않으면 통과한다.
4. 20MB 초과와 묶음 한도 초과를 잡는다(한도 값을 시험에서 작게 바꿔서).
5. PNG 등 다른 파일이 출력에 나오지 않는다.
6. 목록에 없는 GLB가 `files`에 나온다. 목록에 있는데 파일이 없는 항목은 실패한다.
7. `plan`이 버킷 목록에 있는 파일을 빼고 없는 것만 낸다.
8. `verify`를 로컬 `http.server`(127.0.0.1)로 돌려 통과·실패(헤더 빠짐, 내용 다름)를 본다.
9. `--out`이 비어 있지 않을 때와 `--assets` 안일 때 실패한다.

실제 자료로 한 번: `build --assets D:\ThinkGrow-Work\thinkgrow-school-apply\experiments\eduworld-3d-prototype\assets --out tests/tmp_game_v12/out --version 1 --game-out tests/tmp_game_v12/game`을 뒤에서 돌리고(D: 드라이브가 느려서 몇 분~십몇 분 걸릴 수 있다), 요약 숫자를 보고와 실행 설명서에 적는다. 출력은 커밋하지 않는다.

## 건드리지 말 것
- `experiments/eduworld-3d-prototype/**`(읽기만), `scripts/firebase_deploy.py`(V15에서), `cloud/**`, LAN 사본.
- 다른 작업 폴더(`thinkgrow-school-apply`, `-GV0`, `-GSPLIT`, `-X-sonnet` 등)는 읽기만.

## 하지 않을 것
- 버킷 만들기, 올리기, `gcloud` 실행, 실서버·외부 네트워크 호출(시험은 127.0.0.1만).
- `npm ci`, `npm install`, `pip install`. live 시험. 푸시, 병합, 브랜치 전환. `graphify-out/` 커밋.

## 끝났다고 볼 조건
- 시험이 통과한다. 실제 자료 `build`가 끝나고 숫자가 실행 설명서에 있다.
- 커밋은 `task/GAME-V12-sonnet`에 한다. `tests/tmp_*`는 올리지 않는다.

## 사용자 할 일 (나중에, 실행 설명서대로)
버킷 만들기 → 올리기 → `verify` → 예산 알림. `cloud/asset_packs.json`에 주소·버전을 적는 일은 V5 뒤에 이 세션이 PR로 만든다.
