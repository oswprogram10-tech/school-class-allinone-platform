# GAME-V3d — 보존 기간 삭제가 게임 저장본도 지운다

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 3-3절, 5장 GAME-V3d. 앞 카드: `docs/game-modules/tasks/GAME-V3.md`(상태 보관), `GAME-V3b.md`(V3b의 보고에서 이 문제를 확인함).

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV3D`
- 브랜치: `task/GAME-V3d-sonnet` (`task/GSPLIT-plan` e0f83e1c에서 가름)
- 이 폴더에는 `experiments/eduworld-3d-prototype/assets/`와 `graphify-out/cache/`가 없다(일부러 뺌).
- 같은 시각에 다른 카드가 `cloud/backup_service.py`(V3c)와 서버형 게임 관문·`cloud/server_game_service.py`(S2)를 고치고 있다. 이 카드는 그 파일들을 건드리지 않는다.

## 배경
학급의 보존 기간이 지나면 교사가 보존 기간 삭제를 실행한다(`cloud/evaluation_materials.py`의 `preview_retention_deletion`과 `execute_retention_deletion`, 만료 기록을 모으는 `_expired_*` 함수들, 객체를 지우는 `_delete_retention_blob`, 기록 `retentionDeletionLogs`). 이 흐름이 게임 저장본을 지우지 않는다. 지금 남는 것:

| 종류 | Firestore | Cloud Storage |
|---|---|---|
| 서버형 게임 저장본 | `serverGameStates/<설치 id>__<학급>` | `server-game-states/<설치 id>/<학급>/…json` (포인터의 `object`, 그리고 `retired_objects`에 적힌 직전 본문들) |
| 엔진 게임 저장본 | `engineStates/<게임>__<학급>` | `engines/<게임>/<학급>/…json` (저장할 때마다 새 파일이 생기고 옛 파일을 지우지 않는다) |

이 데이터에는 학생 이름과 진행·작업물이 들어갈 수 있다. 보존 기간 삭제의 다른 대상과 같은 규칙으로 지운다.

## 고칠 파일
`cloud/evaluation_materials.py`, 시험(보존 기간 삭제를 다루는 기존 시험 파일에 더한다. 이름을 찾아서).

## 구현 결정
- **무엇이 만료인가**: 기존 대상이 쓰는 기준(그 학급의 기준 시각 `cutoff`보다 오래된 것)을 그대로 쓴다. 게임 저장본은 포인터 문서의 `updated_at`이 기준이다. 기준 시각보다 **최근에 저장된** 저장본은 지우지 않는다(학급이 아직 그 게임을 쓰고 있다).
  - 기존 `_expired_*` 함수들이 문서마다 만료를 어떻게 판정하는지 먼저 읽고 같은 모양으로 `_expired_game_states(db, class_id, cutoff_iso)`를 만든다.
- **지우는 것**: 만료된 포인터 문서 하나마다
  - 서버형: 포인터의 `object`, `retired_objects`의 각 `object`, 그리고 그 학급 접두(`server-game-states/<설치 id>/<학급>/`) 아래에 남은 객체. 그다음 포인터 문서.
  - 엔진: 그 학급 접두(`engines/<게임>/<학급>/`) 아래의 모든 객체(옛 체크포인트 포함). 그다음 `engineStates` 문서. `engineLeases`의 같은 id 문서도 지운다.
  - 접두는 **문서 id와 문서 안의 값이 서로 맞을 때만** 만든다(서버형: id == `<install_id>__<class_id>`, 엔진: id == `<game_id>__<class_id>`, 그리고 `class_id`가 지금 지우는 학급). 맞지 않으면 그 문서는 건드리지 않고 결과에 "확인 필요"로 적는다. 접두 문자열에 `..`이나 빈 조각이 들어갈 수 없게 id 형식을 확인한다(`cloud/backup_scope.py`의 `server_game_state_source`·`engine_state_source`가 쓰는 형식 검사와 같게).
  - 객체는 기존 `_delete_retention_blob`을 쓴다(그 함수가 실패·없는 객체를 다루는 방식을 따른다).
- **순서**: 객체를 먼저 지우고 문서를 나중에 지운다. 객체 삭제가 실패하면 문서를 남긴다(다음 실행에서 다시 시도할 수 있게). 기존 대상이 같은 문제를 어떻게 다루는지 보고 같게 한다.
- **미리보기**: `preview_retention_deletion`의 응답에 게임 저장본의 개수(서버형·엔진 따로)가 나오게 한다. 응답 모양은 기존 항목과 같은 방식으로 더한다(화면이 모르는 항목을 만나 깨지지 않는지 화면 코드를 읽어 확인만 한다. 화면은 고치지 않는다. 화면에 보이게 하려면 무엇을 더해야 하는지 보고에 적는다).
- **기록**: 삭제 기록(`retentionDeletionLogs`)에 지운 문서 수와 객체 수가 들어간다. 상태 내용이나 학생 이름은 기록에 넣지 않는다.
- **실행 중인 게임과의 관계**: 지우는 순간 게임 인스턴스가 떠 있으면 다음 저장(`state_save`)이 포인터가 없어서 409로 거부된다(`cloud/server_game_state.py`). 그 인스턴스가 다시 복원을 요청하면 빈 상태로 시작한다. 이 동작이 맞는지 `state_save`·`state_load`를 읽어 확인만 하고 고치지 않는다(다르면 보고).
- 엔진 경로는 나중 카드에서 없어지지만(V15) 그 전까지의 데이터가 남으므로 이 카드에서 같이 다룬다.

## 시험
1. 만료된 서버형 저장본: 포인터의 본문, `retired_objects`의 본문, 접두 아래의 남은 객체, 포인터 문서가 지워진다.
2. 만료된 엔진 저장본: 접두 아래의 모든 객체와 `engineStates`·`engineLeases` 문서가 지워진다.
3. 기준 시각보다 최근에 저장된 저장본은 남는다.
4. 다른 학급·다른 교사의 저장본은 건드리지 않는다. id와 문서 안의 값이 맞지 않는 문서는 건드리지 않고 "확인 필요"로 적힌다.
5. 객체 삭제가 실패하면 문서가 남고, 다시 실행하면 지워진다.
6. 미리보기에 개수가 나오고, 미리보기는 아무것도 지우지 않는다.
7. 삭제 기록에 개수가 있고 상태 내용이 없다.
8. 기존 보존 기간 삭제 시험이 그대로 통과한다.

실행 방법
- 보존 기간 삭제 시험 파일(`graphify query`나 `tests/`에서 `execute_retention_deletion`을 부르는 파일을 찾는다), `python -B -m unittest discover -s tests -p "test_server_game_state.py"`.
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 않는다.
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: `test_firebase_build_source`·`test_prepare_online_release`(EduWorld 자료 폴더 없음), `test_game_execution_status`(`dist/` 없음), pdf.mjs 크기(CRLF), TLS 5초 제한, Linux 전용 시험, Docker smoke, 에뮬레이터가 필요한 시험(건너뜀).

## 건드리지 말 것
- `cloud/server_game_state.py`, `cloud/engine_bridge.py`, `cloud/backup_service.py`, `cloud/backup_scope.py`(읽기만), 다른 대상의 보존 기간 삭제 동작, 화면(`cloud/site/**`).
- `cloud/deployment-state.json`, `graphify-out/`.

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`. live 시험. 실서버 호출과 변경. 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-V3d-sonnet`에 한다. `tests/tmp_*`, `.mece/runs`는 올리지 않는다.

## 사용자 할 일
- 없음.
