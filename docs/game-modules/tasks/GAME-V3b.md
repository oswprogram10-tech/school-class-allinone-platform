# GAME-V3b — 서버형 게임 저장본을 백업에 넣는다

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 3-3절, 5장 GAME-V3b. 앞 카드: `docs/game-modules/tasks/GAME-V3.md`(상태 보관 계약), 그 구현 `cloud/server_game_state.py`.

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV0`
- 브랜치: `task/GAME-V3b-sonnet` (`task/GSPLIT-plan` 7a3307bb에서 가름)
- 같은 시각에 다른 카드(V5)가 `thinkgrow-school-apply-GV12`에서 `cloud/server_game_gateway.js`·`server_game_package.py`·`server_game_service.py`를 고치고 있다. 이 카드는 그 파일들을 건드리지 않는다.

## 목표
V3은 서버형 게임이 남기는 데이터를 이렇게 둔다.
- 포인터: Firestore `serverGameStates/<설치 id>__<학급>` (`object`, `generation`, `sha256`, `bytes`, `class_id`, `owner_id`, `game_id` …)
- 본문: Cloud Storage `server-game-states/<설치 id>/<학급>/<무작위>.json`

V3은 포인터 문서만 백업 범위에 넣었다. 본문 객체는 백업에 복사되지 않는다. 이 데이터에는 EduWorld 수업·맵과 문제 세트처럼 교사가 만든 자료가 들어가므로, 엔진 경로의 저장본(`engineStates` 문서 + `engines/` 객체)이 백업에서 받는 취급과 **같게** 만든다.

## 고칠 파일
- `cloud/backup_scope.py`: `engine_state_source`와 짝이 되는 `server_game_state_source`(포인터 문서에서 본문 객체의 경로·generation·해시를 꺼내고, 경로가 그 문서의 `server-game-states/<설치 id>/<학급>/` 아래인지 확인).
- `cloud/backup_service.py`: `engineStates`를 다루는 곳마다(백업 수집 1031행쯤, 미디어 작업 1142행쯤, 복사 1341행쯤, 검증·복원 2489~2570행쯤) `serverGameStates`를 같은 방식으로 다룬다. `MAX_TASKS` 주석의 숫자(지금 "158 structural links, 6 spare"로 남아 있다. 실제는 159 / 5)를 맞춘다. 이 카드로 구조 링크 수가 또 바뀌면 그 숫자와 시험의 단정값을 같이 고치고, 여유가 시험이 요구하는 값 아래로 내려가면 멈추고 보고한다.
- 시험: `tests/test_firebase_backup.py`와 그 주변(`test_firebase_backup_modules.py`, `test_firebase_backup_consistency.py`, `test_firebase_backup_media.py`). 엔진 상태를 다루는 기존 시험을 찾아 같은 모양으로 더한다.

## 구현 결정
- 엔진 경로가 하는 것을 그대로 따른다. `engineStates`와 `serverGameStates`의 처리가 갈라지는 곳이 없어야 한다. 같은 코드를 두 컬렉션에 쓰게 묶을 수 있으면 묶는다(동작을 바꾸지 않는 범위에서).
- 본문 객체는 포인터 문서가 가리키는 **그 generation**과 **그 sha256**으로 복사·검증한다. 포인터가 본문 없는 문서(`object`가 비어 있음: 복원만 받고 아직 저장한 적 없는 경우)면 객체 없이 문서만 다룬다.
- 포인터의 `object`가 그 문서의 접두 밖을 가리키면 그 항목은 엔진 경로가 같은 경우에 하는 대로(거부 또는 건너뛰고 기록) 한다.
- 복원: 엔진 경로와 같다. 이 컬렉션은 `runtime=True`라서 복원 때 자동으로 되살리지 않는 규칙이 있다. `engineStates`가 복원에서 어떻게 되는지(되살리는지, 되살리지 않고 백업에만 남는지) 읽고 같은 취급으로 한다. **무엇이 되살아나고 무엇이 안 되는지 보고에 분명히 적는다.** 교사가 만든 수업·맵이 백업에서 되살아나지 않는 취급이라면 그 사실을 굵게 적는다(검수 세션이 사용자에게 묻는다).
- `boot_id`·`rev`·`fence`는 실행 중인 인스턴스에 딸린 값이다. 복원된 포인터에 옛 값이 남아 있어도 안전한지 확인한다(`cloud/server_game_state.py`의 `state_load`는 새 인스턴스가 복원받을 때 이 값들을 새로 쓴다). 문제가 있으면 보고한다.
- **학급 삭제·보존 기간 흐름은 이 카드에서 고치지 않는다.** 그 흐름이 `engines/`와 `engineStates`를 어떻게 다루는지, `server-game-states/`와 `serverGameStates`는 지금 어떻게 되는지(남는지, 지워지는지)를 읽어서 보고만 한다. 지워야 하는데 남는다면 어느 함수에 무엇을 더하면 되는지 적는다.

## 시험
1. `serverGameStates` 문서와 그 본문 객체가 백업에 들어간다(해시·generation 일치).
2. 본문 없는 포인터는 문서만 들어간다.
3. 접두 밖을 가리키는 포인터, 해시가 맞지 않는 객체, 사라진 객체가 엔진 경로의 같은 경우와 같은 결과를 낸다.
4. 다른 학급·다른 교사의 저장본이 섞여 들어가지 않는다.
5. 백업 검증(매니페스트)과 복원 경로에서 `engineStates`와 같은 취급을 받는다.
6. 기존 백업 시험이 그대로 통과한다(`test_firebase_backup.py` 46개, `_modules` 26개, `_consistency` 24개, `_media` 10개, `_showcase_media` 6개, `_schedule` 20개, `_iam` 4개, `test_backup_schedule.py`).

실행 방법
- `python -B -m unittest discover -s tests -p "test_firebase_backup*.py"`, `-p "test_backup_schedule.py"`, `-p "test_server_game_*.py"`. `test_firebase_backup.py`는 1분 넘게 걸린다. 뒤에서 돌린다.
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: 전체 백업 25초 제한 시험, pdf.mjs 크기(CRLF), TLS 5초 제한. 이 밖의 실패는 이 카드가 만든 것인지 가려서 보고한다.
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 말고 `git checkout -- .mece/runs`로 되돌린다.

## 건드리지 말 것
- `cloud/server_game_state.py`와 관문 쪽 코드(읽기만), `cloud/engine_bridge.py`, 엔진 저장본의 기존 동작.
- 학급 삭제·보존 기간 흐름(보고만), `cloud/firestore.rules`, `cloud/storage.rules`, `cloud/deployment-state.json`, `graphify-out/`.

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`. live 시험. 실서버 호출과 변경. 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-V3b-sonnet`에 한다. `tests/tmp_*`, `.mece/runs`는 올리지 않는다.

## 사용자 할 일
- 없음.
