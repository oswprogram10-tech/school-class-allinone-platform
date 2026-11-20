# 서버형 게임 옛 서비스 정리 (GAME-V4b)

서버형 게임은 설치하는 교사마다 Cloud Run 서비스가 하나 생기고, 게임 버전이 오르면 새 서비스가 생긴다. 지우지 않으면 리전당 1,000개 한도에 빨리 닿는다. 그래서 쓰이지 않게 된 서비스를 목록에 적어 두었다가 나중에 지운다.

## 어떻게 도나
- 목록은 Firestore 컬렉션 `serverGameServiceCleanup`(문서 id = 서비스 이름). 클라이언트는 닿을 수 없다. 백업 대상에서는 뺐다(복원하면 다시 쓰이는 서비스를 지우려 들 수 있어서).
- 서비스가 목록에 적히는 때: 설치를 새 버전으로 바꿨을 때(`updated`), 설치를 제거했을 때(`uninstalled`), 승인이 회수됐을 때(`revoked`: 그 제출물에서 나온 모든 설치와 제출물 자신의 배포 서비스), 되돌리기로 서비스가 바뀌었을 때(`rolled_back`).
- 설치·갱신·되돌리기·승인 회수 요청이 끝날 때 서버가 목록을 한 번 훑는다(최대 2개). 실패해도 그 요청의 결과는 바뀌지 않는다. 설치 제거(`uninstall_module`)는 목록에 적기만 한다. 훑기는 다음 요청이나 이 명령이 한다.
- `THINKGROW_SERVER_GAMES_ENABLED`가 꺼져 있으면 목록 쓰기도 지우기도 일어나지 않는다.

## 지우는 조건 (하나라도 어긋나면 지우지 않는다)
1. 적은 지 10분이 지났다.
2. 이름이 `tg-game-`로 시작하는 Cloud Run 이름 형식이고, 설정된 프로젝트·리전의 서비스다.
3. 그 이름을 가리키는 설치(`installed`, 철회되지 않은 제출물), 배포된 제출물이 없다.
4. 그 이름을 가리키는 열린(`running`) 방이 없다.
5. 실제 서비스에 라벨 `thinkgrow-runtime=isolated-server-game`이 있고 서비스 계정이 `tg-game-runtime@<프로젝트>`이다.

- 3·4에 걸리면 목록에 그대로 두고 다음에 다시 본다. 3·4에 24시간 걸린 채면 목록에서만 뺀다(다시 쓰이는 중).
- 2·5가 어긋나면 지우지 않고 목록 문서의 `blocked_reason`에 이유를 적는다. 다시 시도하지 않는다. 사람이 본다.
- 서비스가 이미 없으면(404) 목록 문서만 지운다. 삭제 요청이 실패하면 `attempts`와 `last_error_code`를 적고, 5번 실패하면 더 시도하지 않는다.
- 지우는 것은 Cloud Run 서비스뿐이다. 게임 저장본, 이미지, 제출물, 설치 문서는 건드리지 않는다.
- 감사 기록(`auditLogs`)에 `server_game_service_retired`, `..._cleanup_failed`, `..._cleanup_refused`가 남는다.

## 운영자 명령 `scripts/server_game_cleanup.py`
```
python scripts/server_game_cleanup.py --status
python scripts/server_game_cleanup.py --sweep --project-confirm <프로젝트> [--limit 20]
```
- `--status`: 읽기만 한다. 대기 목록과 각 항목이 지금 지워질 수 있는지(조건 1~4)를 보여 준다.
- `--sweep`: 조건을 통과한 것을 지운다. `--project-confirm`이 설정된 Cloud 프로젝트와 같아야 한다(Firestore 에뮬레이터를 써도 같다. 삭제는 Cloud Run으로 가기 때문). 없거나 다르면 종료 코드 2로 거부한다.
- 실제 프로젝트에서는 의도한 프로젝트일 때만 돌린다. 이 카드(V4b)의 시험은 가짜 Cloud 클라이언트로만 했고, 실서버 서비스를 지우거나 읽은 적이 없다.
- 운영 계정(`THINKGROW_SERVER_GAME_OPERATOR_SA`)에 Cloud Run 서비스 삭제 권한이 있어야 한다. 권한 확인은 전환 실행 설명서(V13)에서 한다.

## 알아 둘 것
- 되돌리기로 돌아간 옛 버전의 서비스가 이미 정리됐으면(10분 뒤) 설치 문서가 없는 서비스를 가리킨다. 그 버전을 다시 설치하면 서비스를 새로 만든다.
- 설치 확인과 삭제 사이에 새 설치가 끼어드는 경우는 "먼저 표시(claim) → 설치·방 다시 확인 → 삭제" 순서와, 설치 쪽의 "설치 문서 쓰기 → 표시 확인" 순서로 막는다. 설치 쪽이 방금 표시된 항목을 만나면 설치를 되돌리고 409(`SERVER_GAME_CLEANUP_IN_PROGRESS`)로 다시 시도를 요청한다.
