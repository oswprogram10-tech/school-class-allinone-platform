# GAME-V4b — 마켓 설치 진행 표시와 옛 게임 서비스 정리

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 1-2절, 3-4절 표 8·10번, 5장 GAME-V4, 6장 위험 4(리전당 Cloud Run 서비스 1,000개).

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV0`
- 브랜치: `task/GAME-V4b-sonnet` (`task/GSPLIT-plan` 68442016에서 가름. V1~V5, V3b, V4a, V12가 들어 있다)

## 배경
- 서버형 게임은 **설치하는 교사마다 Cloud Run 서비스가 하나** 생긴다(`cloud/server_game_service.py`의 `_deploy_runtime`, 이름 `tg-game-<모듈 id 앞부분>-<해시>`). 해시에 이미지가 들어가서, 게임 버전이 오르면 교사마다 **새 서비스**가 생기고 옛 서비스는 남는다. 지우는 코드가 없다.
- 리전당 서비스는 1,000개까지다. 교사 200명이 5종을 설치하면 찬다. 옛 서비스를 지우지 않으면 훨씬 빨리 찬다.
- 설치는 서비스를 만드느라 30~90초 걸린다. 화면에는 진행 표시가 없다.
- 서버형 게임 스위치는 실서버에서 꺼져 있다. 이 카드가 병합·배포되어도 동작은 지금과 같아야 한다.

## 고칠 파일
- `cloud/server_game_service.py`(설치·버전 교체·삭제·승인 회수에서 정리 대상을 적는 부분, 정리 실행), `cloud/server_game_cloud.py`(서비스 읽기·삭제), `cloud/api_server.py`와 경로 표(필요하면), `cloud/backup_scope.py`(새 컬렉션 등록)
- 새 파일 `scripts/server_game_cleanup.py`(운영자가 직접 돌리는 정리 명령)
- 화면: 마켓에서 서버형 게임을 설치하는 곳(`cloud/site/marketplace*.js`의 `install_server_game` 처리와 그 화면). 교사 게임 화면(`cloud/site/cloud-games*.js`)에 서버형 게임 설치·갱신 버튼이 있으면 거기도.
- 시험: `tests/test_server_game_pipeline.py`·`tests/test_server_game_lifecycle_phase2.py`와 화면 시험(`tests/test_marketplace_ui.js` 등 기존 것에 더한다)
- 문서: `docs/game-modules/runbooks/`에 정리 명령 설명(짧게. 기존 서버형 게임 실행 설명서가 있으면 거기에 절을 더한다)

## 구현 결정

### 1. 정리 대상을 적어 두고 나중에 지운다
바로 지우지 않는다. 방은 열 때의 실행 정보(`runtime_snapshot`, 서비스 주소 포함)를 고정하므로, 교사가 수업 중에 새 버전으로 갱신하면 옛 서비스에 학생들이 붙어 있을 수 있다.

- 새 컬렉션 `serverGameServiceCleanup`. 문서 id는 서비스 이름. 내용: `service_name`, `owner_id`, `module_id`, `reason`(`updated`·`uninstalled`·`revoked`·`rolled_back`), `queued_at`, 시도 횟수, 마지막 오류 코드.
- 적는 때
  - 설치를 새 버전으로 바꿔 서비스 이름이 달라졌을 때: 그 교사의 옛 서비스.
  - 설치를 지울 때: 그 서비스. (설치를 지우는 기능이 지금 없으면 만들지 않는다. 있는 경로만 다루고 없다고 보고한다.)
  - 승인이 회수될 때: 그 제출물에서 나온 모든 설치의 서비스.
  - 되돌리기(`rollback_server_game`)로 서비스가 바뀔 때: 바뀌기 전 서비스.
- 클라이언트는 이 컬렉션에 닿을 수 없다(`cloud/firestore.rules`가 모든 경로를 막고 있는지 확인만 한다).

### 2. 지우는 조건 (하나라도 어긋나면 지우지 않는다)
`sweep_retired_services(limit)`가 대기 문서를 오래된 것부터 본다.
1. 적은 지 10분이 지났다.
2. 이름이 `tg-game-`으로 시작하고, 설정된 프로젝트·리전의 서비스다. 이름은 Cloud Run 서비스 이름 형식(`[a-z][a-z0-9-]{0,62}`)이어야 한다.
3. 지금 그 이름을 가리키는 설치 문서가 **하나도 없다**(같은 교사가 같은 이미지로 다시 설치했거나 되돌린 경우를 지킨다).
4. 열려 있는(`status == running`) 방 중 `runtime_snapshot.service_name`이 그 이름인 것이 **하나도 없다**.
5. Cloud Run에서 그 서비스를 읽었을 때 라벨 `thinkgrow-runtime=isolated-server-game`이 있다(서비스를 만들 때 붙이는 라벨이 맞는지 `server_game_cloud.py`·`_deploy_runtime`에서 확인하고, 다르면 실제 라벨에 맞춘다). 서비스 계정이 게임 실행 계정(`tg-game-runtime…`)인 것도 확인한다.
- 3·4가 걸리면 대기 문서를 그대로 두고 다음 기회에 다시 본다. 3이 걸린 채 24시간이 지나면 대기 문서를 지운다(다시 쓰이고 있으므로 정리 대상이 아니다).
- 2·5가 어긋나면 지우지 않고 대기 문서에 이유를 적어 둔다(사람이 본다). 다시 시도하지 않는다.
- 서비스가 이미 없으면(404) 성공으로 보고 대기 문서를 지운다.
- 삭제 요청이 성공하면 대기 문서를 지우고 감사 기록(기존 서버형 게임 감사 기록 방식)에 남긴다. 실패하면 시도 횟수와 오류 코드를 적는다. 5번 실패하면 더 시도하지 않고 남겨 둔다.
- **지우는 것은 Cloud Run 서비스뿐이다.** 게임 저장본(`serverGameStates`, `server-game-states/`), 이미지, 제출물, 설치 문서는 건드리지 않는다.

### 3. 언제 정리가 도나
- 설치·갱신·삭제·되돌리기·승인 회수 요청이 끝날 때 `sweep_retired_services(limit=2)`를 한 번 부른다. 실패해도 그 요청의 결과는 바뀌지 않는다(오류는 삼키고 감사 기록에만 남긴다). 요청 응답을 눈에 띄게 늦추지 않게 삭제는 "요청만 보내고 완료를 기다리지 않는" 방식으로 한다.
- 운영자 명령 `scripts/server_game_cleanup.py`
  - `--status`: 대기 목록과 각 항목이 지금 지워질 수 있는지(조건 1~4, 읽기만).
  - `--sweep --project-confirm <프로젝트>`: 조건을 통과한 것을 지운다. `--limit`(기본 20).
  - `--project-confirm` 없이는 아무것도 지우지 않는다(`scripts/builtin_products.py`와 같은 안전장치와 문체).
- 서버형 게임 스위치가 꺼져 있으면 sweep은 아무것도 하지 않는다.

### 4. 서비스를 만들 때 쓰는 값
- `_deploy_runtime`이 자원 한도(`resources`)를 승인 기록(`approval.resources`)이 아니라 manifest에서 읽는다. 승인 기록에서 읽게 바꾼다(값은 같지만, 실행은 승인된 값만 믿는다는 원칙에 맞춘다). 승인 기록에 값이 없으면 지금처럼 manifest에서 읽는다.

### 5. 마켓 설치 진행 표시
- 서버형 게임 설치(와 새 버전으로 갱신) 버튼을 누르면 화면 안에 진행 표시를 보여 준다: "게임 서버를 준비하는 중입니다. 1분쯤 걸립니다." 버튼은 그동안 다시 눌리지 않는다.
- `_deploy_runtime`에 진행 기록(`progress_ref`)이 이미 있다. 화면이 그 진행을 읽을 길이 있으면 단계를 보여 주고(예: 서비스 만드는 중 → 준비 확인 중), 없으면 시간이 걸린다는 안내와 돌아가는 표시만으로 충분하다. 새 API를 만들지 않아도 된다.
- 실패하면 이유(서버가 준 한국어 메시지)와 "다시 시도" 버튼을 보여 준다. 다시 시도는 같은 설치 요청을 한 번 더 보내는 것이고, 서버 쪽 설치는 여러 번 불러도 같은 결과여야 한다(지금 그런지 확인하고 아니면 보고).
- 요청이 화면 쪽 제한 시간에 걸려 끊겼는데 서버에서는 설치가 끝난 경우: 다시 시도했을 때 "이미 설치됨"으로 자연스럽게 끝나야 한다.
- `alert`·`confirm`을 새로 쓰지 않는다. 기존 화면의 알림 방식을 따른다.
- 문구에 중·고등 표현을 넣지 않는다(초등 전용 앱).

## 시험
1. 버전 교체로 서비스 이름이 바뀌면 옛 이름이 대기 목록에 들어간다. 같은 이미지로 다시 설치하면(이름이 같음) 들어가지 않는다.
2. 승인 회수 → 그 제출물의 설치들의 서비스가 대기 목록에 들어간다. 되돌리기도 같다.
3. sweep 조건: 10분 전이면 안 지움, 설치 문서가 가리키면 안 지움, 열린 방이 가리키면 안 지움, 이름 접두가 다르면 안 지움(그리고 다시 시도하지 않음), 라벨이 없으면 안 지움, 서비스 계정이 다르면 안 지움, 404면 대기 문서만 지움.
4. 조건을 모두 통과하면 삭제 요청이 정확히 그 서비스 주소로 한 번 간다. 다른 서비스로는 요청이 가지 않는다(가짜 Cloud 클라이언트의 호출 기록으로 확인).
5. sweep이 예외를 던져도 설치·갱신 요청은 성공한다. 5번 실패하면 더 시도하지 않는다.
6. 스위치가 꺼져 있으면 sweep과 대기 목록 쓰기가 일어나지 않는다.
7. 스크립트: `--status`는 읽기만, `--project-confirm` 없이는 지우지 않음, `--limit`.
8. `_deploy_runtime`이 승인 기록의 자원 값을 쓴다(manifest와 승인 기록을 다르게 만든 시험).
9. 화면: 설치 중 진행 표시가 보이고 버튼이 잠긴다, 실패하면 메시지와 다시 시도가 보인다, 다시 시도로 성공한다(기존 화면 시험 방식으로).
10. 기존 서버형 게임 시험과 V1~V5 시험이 그대로 통과한다.

실행 방법
- `python -B -m unittest discover -s tests -p "test_server_game_*.py"`, `test_marketplace.py`, `test_game_engine_retire.py`, 백업 범위 시험(`test_firebase_backup_modules.py`, 컬렉션을 더했으므로 `test_firebase_backup.py`의 구조 링크 수 단정값과 `cloud/backup_service.py`의 `MAX_TASKS` 여유도 확인한다. 여유가 시험이 요구하는 값 아래로 내려가면 멈추고 보고한다).
- 화면 시험: `node tests/test_marketplace_ui.js` 등(`NODE_PATH=D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules`, `TEST_BROWSER_EXECUTABLE=C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe`).
- 관문 시험(`node --test tests/test_server_game_gateway.js`, `NODE_PATH`에 `D:\ThinkGrow-Work\thinkgrow-school-apply\교사용_프로그램\pico\node_modules`도)은 이 카드가 관문을 고치지 않으므로 끝에 한 번만 돌린다.
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 않는다(되돌릴 수 있으면 `git checkout -- .mece/runs`, 막히면 그대로 두고 보고).
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: `run_server_game_lifecycle_browser.js`, `test_cloud_games_runtime.js`, `test_firebase_build_source`·`test_prepare_online_release`(EduWorld 자료 폴더가 이 작업 폴더에 없음), pdf.mjs 크기(CRLF), TLS 5초 제한, Linux 전용 게임 허브·게임 스택 시험, Docker 컨테이너 smoke.

## 건드리지 말 것
- 관문(`cloud/server_game_gateway.js`, `server_game_state_sync.js`, `server_game_assets.js`), 상태 보관(`cloud/server_game_state.py`), 엔진 경로, 은퇴 스위치(V4a), LAN 사본, `cloud/deployment-state.json`, `graphify-out/`.
- 게임 저장본·이미지·제출물을 지우는 코드를 만들지 않는다.

## 하지 않을 것
- 실서버의 서비스를 지우거나 읽지 않는다. 스크립트를 실제 프로젝트로 실행하지 않는다(시험은 가짜 클라이언트로).
- `npm ci`, `npm install`, `pip install`. live 시험. 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-V4b-sonnet`에 한다. `tests/tmp_*`, `.mece/runs`는 올리지 않는다.

## 사용자 할 일
- 없음. 서비스를 지울 권한(운영 계정의 Cloud Run 서비스 삭제)은 전환 실행 설명서(V13)에서 확인한다.
