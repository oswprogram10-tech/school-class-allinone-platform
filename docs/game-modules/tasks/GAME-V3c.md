# GAME-V3c — 운영 복원이 서버형 게임 저장본을 되살린다

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 3-3절, 5장 GAME-V3c(사용자 결정 2026-11-20). 앞 카드: `docs/game-modules/tasks/GAME-V3.md`(상태 보관), `GAME-V3b.md`(저장본을 백업에 넣음).

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV0`
- 브랜치: `task/GAME-V3c-sonnet` (`task/GSPLIT-plan` 4f6c5d04에서 가름)
- 같은 시각에 다른 카드(S2)가 `thinkgrow-school-apply-GV12`에서 서버형 게임 관문과 `cloud/server_game_service.py`를 고치고 있다. 이 카드는 그 파일들을 건드리지 않는다.

## 배경
- 서버형 게임이 남기는 데이터: 포인터 문서 `serverGameStates/<설치 id>__<학급>`과 본문 객체 `server-game-states/<설치 id>/<학급>/<무작위>.json`. 교사가 만든 수업·맵·문제 세트가 여기에 들어간다.
- V3b로 백업에는 문서와 본문이 들어간다. 그런데 "빠진 것 채우기" 운영 복원(`cloud/backup_service.py`의 `restore_missing`, 대상 목록 `RESTORE_COLLECTIONS`)에는 없어서 되살아나지 않는다. 리허설 복원(`rehearse_restore`)은 이미 문서와 본문을 격리 공간에 되살린다.
- 사용자 결정: 운영 복원이 이 저장본을 되살리게 한다.

## 고칠 파일
`cloud/backup_service.py`(`RESTORE_COLLECTIONS`, `restore_missing`과 그 미리보기, 복원 때 본문 객체를 다루는 부분), 필요하면 `cloud/backup_scope.py`·`cloud/backup_manifest.py`, 시험(`tests/test_firebase_backup*.py` 중 운영 복원을 다루는 파일에 더한다).

## 구현 결정
- **대상은 `serverGameStates`뿐이다.** `engineStates`는 넣지 않는다(엔진 경로는 없어질 예정이고 그 데이터는 다른 카드가 옮긴다).
- **운영 복원의 원칙은 그대로다: 운영 데이터에 그 포인터 문서가 없을 때만 채운다.** 문서가 있으면 건드리지 않는다. 본문이 없는 포인터(`object`가 비어 있음)도 "있는 문서"다. 덮어쓰지 않는다.
- 되살릴 때
  1. 백업의 본문을 읽어 백업 매니페스트의 sha256·크기와 맞는지 확인한다. 맞지 않으면 그 항목은 되살리지 않고 결과에 실패로 적는다(다른 항목은 계속한다. 기존 복원이 항목 실패를 다루는 방식을 따른다).
  2. 본문을 **새 객체**로 올린다: `server-game-states/<설치 id>/<학급>/<새 무작위 32hex>.json`, `if_generation_match=0`, 올린 뒤 다시 읽어 해시 확인(`cloud/server_game_state.py`의 `state_save`와 리허설 복원이 하는 방식). 백업 때의 옛 경로를 다시 쓰지 않는다.
  3. 포인터 문서를 만든다(이미 있으면 실패하는 생성으로. 그 사이에 게임이 문서를 만들었으면 건드리지 않고 "이미 있음"으로 센다. 그때 방금 올린 객체는 지운다). 내용은 백업의 문서에서 `object`·`generation`을 새 객체 것으로 바꾸고, `boot_id`는 `None`, `rev`는 -1, `retired_objects`는 빈 배열, `fence`는 백업의 값 그대로, `updated_at`은 지금.
  4. 본문이 없는 포인터가 백업에 있으면(문서만 있음) 문서만 같은 방식으로 되살린다.
- **소유 확인**: 그 학급이 지금도 복원을 요청한 교사의 것이고(기존 복원이 학급 소유를 확인하는 방식), 포인터의 `owner_id`가 그 교사일 때만 되살린다. 문서 id가 `<install_id>__<class_id>`와 맞고 객체 경로가 그 접두 아래인지 `backup_scope.server_game_state_source`로 확인한다.
- 미리보기(복원 전에 무엇이 되살아날지 보여 주는 응답)에 이 컬렉션의 개수가 나오게 한다. 응답 모양은 기존 컬렉션과 같은 방식으로.
- 복원 뒤 게임이 그 저장본을 받는지: `cloud/server_game_state.py`의 `state_load`가 되살린 포인터(`boot_id` 없음, `rev` -1)에서 본문을 정상으로 돌려주는지 시험으로 확인한다. `server_game_state.py`는 고치지 않는다(고쳐야 하면 보고).
- 감사 기록: 기존 복원이 남기는 기록에 이 컬렉션의 개수가 들어가게 한다.

## 시험
1. 운영 데이터에 포인터가 없으면 문서와 본문이 되살아난다. 새 객체의 경로가 그 접두 아래이고 해시가 맞다. `state_load`로 읽으면 백업 때의 상태가 나온다.
2. 포인터가 있으면(본문이 있든 없든) 문서도 본문도 건드리지 않는다.
3. 백업 본문의 해시가 맞지 않으면 그 항목은 되살리지 않고 실패로 적힌다. 운영 데이터에 반쪽짜리 문서나 객체가 남지 않는다.
4. 다른 교사의 것, 지금은 그 교사의 것이 아닌 학급의 것은 되살리지 않는다.
5. 되살린 문서의 `boot_id`가 없고 `rev`가 -1이며, 그 뒤 새 게임 인스턴스가 복원받고 저장하는 흐름(`state_load` → `state_save`)이 정상이다.
6. 생성 직전에 게임이 포인터를 만든 경우: 게임의 문서가 남고, 복원이 올린 객체는 지워진다.
7. 본문 없는 포인터는 문서만 되살아난다.
8. `engineStates`는 여전히 운영 복원 대상이 아니다.
9. 미리보기에 개수가 나온다. 기존 복원 시험이 그대로 통과한다.

실행 방법
- `python -B -m unittest discover -s tests -p "test_firebase_backup*.py"`(5분 넘게 걸린다. 뒤에서 돌린다), `-p "test_server_game_state.py"`, `-p "test_backup_schedule.py"`.
- 다른 시험과 겹쳐 돌면 엔진 상태 백업 시험 몇 개가 시간 제한으로 실패하는 일이 있었다. 실패하면 그 시험 파일만 따로 다시 돌려 가린다.
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 않는다.

## 건드리지 말 것
- `cloud/server_game_state.py`, 관문, `cloud/server_game_service.py`, `cloud/engine_bridge.py`, 다른 컬렉션의 복원 동작, 리허설 복원의 동작.
- `cloud/firestore.rules`, `cloud/storage.rules`, `cloud/deployment-state.json`, `graphify-out/`.

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`. live 시험. 실서버 호출과 변경. 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-V3c-sonnet`에 한다. `tests/tmp_*`, `.mece/runs`는 올리지 않는다.

## 사용자 할 일
- 없음.
