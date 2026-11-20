# GAME-V4a — 엔진 게임을 게임별로 은퇴시키는 스위치

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 3-1절 6번, 3-4절 표 9번, 5장 GAME-V4, 7장 결정 3("5종은 '기본 게임' 목록에서 빼고 마켓에서만 찾아 설치한다").

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV0`
- 브랜치: `task/GAME-V4a-sonnet` (`task/GSPLIT-plan` f621015b에서 가름. V1~V3이 들어 있다)

## 목표
서버에서 도는 게임 5종(alley8, donut, pico, edu-runner-3d, eduworld-3d)은 지금 '기본 게임'으로 박혀 있고 API 서버 안의 엔진으로 돈다. 마켓의 서버형 제품이 준비된 게임부터 **한 게임씩** 엔진 길을 닫을 수 있는 스위치를 만든다. 스위치를 넘기는 것은 사용자가 나중에 한다(V13). 이 카드가 병합·배포되어도 스위치가 비어 있으므로 동작은 지금과 같아야 한다.

## 고칠 파일
- `cloud/game_service.py`: 기본 게임 목록(`builtin_catalog`, `builtin_library_ids`, `builtin_in_library` 등), 방 열기에서 엔진 게임을 고르는 곳.
- `cloud/engine_bridge.py`: 엔진 입장권 발급(`issue`)과 그 뒤 확인 경로에서 은퇴한 게임 거부. 이 카드에서 이 파일은 그 거부만 넣는다.
- `scripts/builtin_products.py`: 스위치를 넘기는 명령.
- `cloud/site/cloud-games.js`·`cloud-games-ui.js`·`cloud-games.html`: 기본 게임 목록과 방 열기 화면에서 은퇴한 게임 처리(서버가 목록에서 빼면 화면이 그대로 따라가는지 확인하고, 화면에 5종 id가 박혀 있는 곳이 있으면 고친다). 학생 쪽 화면에도 같은 곳이 있으면 같이 고친다.
- `docs/game-modules/runbooks/builtin-products.md`: 새 명령과 되돌리는 방법.
- 시험: `tests/test_game_builtin_products.py`와 관련 시험, `scripts/builtin_products.py`의 시험이 있으면 거기.

## 구현 결정

### 스위치
- 위치: Firestore `gamePlatform/builtinProducts` 문서의 `retired_engines` 필드(게임 id 문자열 배열). 같은 문서의 `owner_id`(V1이 운영자 판정에 쓴다)와 다른 필드는 건드리지 않는다.
- 허용 값은 5종 id뿐이다: `alley8`, `donut`, `pico`, `edu-runner-3d`, `eduworld-3d`. 상수 하나로 두고(`cloud/engine_bridge.py`의 `ENGINES` 키와 같아야 한다. 시험으로 묶는다) 읽을 때 이 밖의 값은 무시한다.
- 읽기: 문서가 없거나, 필드가 없거나, 배열이 아니거나, 비어 있으면 "은퇴한 게임 없음"이다. 이때 모든 동작이 지금과 같다. 읽기가 실패하면(Firestore 오류) 은퇴한 것으로 보지도, 조용히 넘기지도 말고 지금의 기본 제품 코드가 읽기 실패를 다루는 방식과 같게 한다.
- 읽는 횟수: 목록·방 열기·입장마다 이 문서를 읽게 된다. 기본 제품 코드가 이미 같은 문서를 읽는 곳에서는 한 번 읽은 것을 같이 쓴다. 따로 캐시를 만들지 않는다(스위치를 넘기면 바로 반영되어야 한다).

### 은퇴한 게임의 동작
- **기본 게임 목록에서 빠진다.** 교사의 기본 게임 목록, 방 열기에서 고를 수 있는 게임, 학생에게 보이는 목록 모두.
- **엔진 길로 새 방을 열 수 없다.** 409, 코드 `ENGINE_GAME_RETIRED`, 메시지 "이 게임은 마켓에서 설치해 쓰도록 바뀌었습니다. 마켓에서 설치한 뒤 방을 다시 열어 주세요."
- **이미 열려 있던 엔진 방**: 입장권 발급과 엔진 쪽 확인(`authorize`·`lease`)이 같은 409로 거부한다. 열린 연결은 엔진 게이트웨이의 기존 재확인에서 끊긴다. 교사가 그 방을 닫는 것은 지금처럼 된다(닫지 못하게 막지 않는다).
- **같은 id의 마켓 설치와 섞이지 않는다.** 마켓 제품의 id는 `tg-` 접두가 붙은 다른 id다(`tg-donut` 등). 은퇴 판정은 엔진 id에만 적용하고, 교사가 설치한 서버형 게임의 목록·방 열기·입장에는 영향을 주지 않는다. 시험으로 확인한다.
- **저장된 엔진 데이터**(`engineStates`, `engines/`)는 건드리지 않는다. 옮기는 일은 V14다.
- 은퇴하지 않은 게임은 지금 그대로 엔진 길이다.

### 명령 (`scripts/builtin_products.py`)
- `--retire-engine <id>`: 배열에 더한다. `--restore-engine <id>`: 배열에서 뺀다. 둘 다 `--project-confirm <프로젝트>`가 있어야 쓴다(기존 `--set-owner`와 같은 안전장치). 5종 밖의 id는 거부한다. 이미 그 상태면 아무것도 쓰지 않고 그렇게 말한다.
- 쓰기는 `retired_engines` 필드만 합친다(문서의 다른 필드를 지우지 않는다. 문서가 없으면 만든다).
- `--status`: 5종마다 "엔진으로 실행 중 / 은퇴함(마켓에서 설치)"을 한 줄씩 보여 준다. `--json`에도 넣는다. 읽기만.
- 은퇴시키기 전에 마켓 제품이 준비됐는지는 사람이 확인한다(실행 설명서에 적는다). 스크립트가 강제하지는 않지만, `--retire-engine`을 실행하면 "이 게임의 마켓 제품(`tg-<id>`)이 승인·배포되어 있는지 확인했습니까?"를 한 줄 경고로 출력한다.

### 실행 설명서 (`builtin-products.md`)
- 새 명령 세 가지, 은퇴 전 확인할 것(마켓 제품 승인·배포, 교사 안내), 되돌리는 방법(`--restore-engine`), 은퇴 뒤 교사·학생 화면이 어떻게 보이는지.

## 시험
1. 스위치 문서가 없을 때·필드가 없을 때·빈 배열일 때·이상한 값(문자열, 5종 밖 id, 숫자)일 때 목록·방 열기·입장이 지금과 같다.
2. `donut`을 은퇴시키면: 기본 목록에서 빠진다(교사·학생), 엔진 방 열기가 409 `ENGINE_GAME_RETIRED`, 열려 있던 방의 입장권 발급이 409, 방 닫기는 된다. 나머지 4종은 그대로다.
3. 되돌리면 엔진 길이 살아난다.
4. 브라우저형 기본 게임 6종(`BUILTIN_PRODUCT_SOURCES`)과 `owner_id` 동작이 바뀌지 않는다.
5. 교사가 설치한 서버형 게임(`tg-donut` 같은 id)은 `donut` 은퇴와 상관없이 목록에 있고 방이 열린다.
6. 스크립트: 5종 밖 id 거부, `--project-confirm` 없이는 쓰지 않음, 다른 필드(`owner_id`) 보존, 두 번 실행해도 같음, `--status` 출력.
7. 허용 id 상수가 `ENGINES`의 키와 같다.
8. 화면: 은퇴한 게임이 교사 게임 화면의 목록에 보이지 않는다(기존 화면 시험이 있으면 거기에 더한다. 브라우저 시험을 새로 만들 필요는 없다. 서버 응답을 따르는지 코드로 확인하고 보고한다).

실행 방법
- `python -B -m unittest discover -s tests -p "test_game_builtin_products.py"`, `test_game_products.py`, `test_marketplace.py`, `test_game_visibility_integration.py`, `test_server_game_*.py`, 스크립트 시험(이름을 찾아서).
- 화면 파일을 고쳤으면 그 화면을 다루는 기존 브라우저 시험을 찾아 돌린다(`NODE_PATH=D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules`, `TEST_BROWSER_EXECUTABLE=C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe`). 에뮬레이터가 필요해서 못 돌리는 시험은 이름과 이유를 보고한다.
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 말고 `git checkout -- .mece/runs`로 되돌린다.
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: `run_server_game_lifecycle_browser.js`, `test_cloud_games_runtime.js`, pdf.mjs 크기(CRLF), TLS 5초 제한, 전체 백업 25초 제한, Linux 전용 게임 허브·게임 스택 시험, Docker 컨테이너 smoke.

## 건드리지 말 것
- 엔진 경로 코드를 지우지 않는다(`cloud/games_runtime.js`의 엔진 부분, `cloud/engine_bridge.py`의 나머지, `SPECS`). 지우는 것은 V15다.
- 브라우저형 6종의 `BUILTIN_PRODUCT_SOURCES`·`owner_id` 동작. 서버형 게임 경로(`cloud/server_game_*.py`, `cloud/server_game_gateway.js`, `cloud/server_game_state*.`)는 이 카드에서 고치지 않는다(다음 카드 V4b가 고친다).
- LAN 사본, `cloud/deployment-state.json`, `graphify-out/`.

## 하지 않을 것
- 실서버의 스위치를 넘기지 않는다. 스크립트를 실서버 프로젝트로 실행하지 않는다(시험은 가짜 Firestore로).
- `npm ci`, `npm install`, `pip install`. live 시험. 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-V4a-sonnet`에 한다. `tests/tmp_*`, `.mece/runs`는 올리지 않는다.

## 사용자 할 일
- 없음. 스위치를 넘기는 것은 V13의 실행 설명서에서 게임마다 한다.
