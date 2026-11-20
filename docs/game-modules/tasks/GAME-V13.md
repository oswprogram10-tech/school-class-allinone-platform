# GAME-V13 — 전환 실행 설명서

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 전체, 특히 1-3절(실서버 상태), 3-6절, 5장 GAME-V13, 6장(위험), 8장(진행 기록 — "실행 설명서에 넣는다"고 적힌 항목이 흩어져 있다), 9장(나눔).

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV3D`
- 브랜치: `task/GAME-V13-sonnet` (`task/GSPLIT-plan` 9e908590에서 가름)
- 게임 저장소는 `D:\ThinkGrow-Work\thinkgrow-games-GV6`(통합 브랜치 `task/GSPLIT-games`)를 **읽기만** 한다.

## 목표
서버에서 도는 게임 5종을 실서버에서 엔진 길 → 마켓의 서버형 제품으로 넘기는 일은 **사용자가 직접** 한다(배포, 설정 변경, 권한 변경 모두). 그 순서를 한 문서로 쓴다. 이 카드는 문서만 만든다. 실서버를 부르지도 바꾸지도 않는다.

## 만들 파일
`docs/game-modules/runbooks/server-games-separation.md` 하나. 코드와 다른 문서는 고치지 않는다(기존 실행 설명서 `builtin-products.md`, `eduworld-asset-pack.md`, `server-game-cleanup.md`는 링크로 가리킨다. 그 문서에서 틀린 곳을 찾으면 고치지 말고 보고한다).

## 쓰는 규칙
- 독자는 이 프로젝트의 운영자 한 사람이다(개발자지만 이 작업을 직접 하지 않았다). 단계마다 **무엇을 하는지 한 줄, 명령, 기대하는 결과, 되돌리는 방법**을 적는다.
- 명령은 PowerShell 기준으로 한 줄씩 코드 블록에 넣는다. 값은 자리 표시(`<…>`)로 두고 어디서 얻는지 적는다.
- **확인 명령(읽기만)과 변경 명령을 눈에 띄게 구분한다.** 변경 명령 앞에는 "변경"이라고 적고, 바로 아래에 되돌리는 명령이나 방법을 적는다.
- **지어내지 않는다.** 스크립트 이름·옵션·환경 변수 이름·경로는 모두 이 저장소의 코드에서 확인한 것만 적는다(`scripts/*.py`, `scripts/*.ps1`, `cloud/server_game_*.py`, `cloud/games_runtime.js`, `cloud/Dockerfile`, 기존 실행 설명서). `gcloud` 명령의 옵션은 이 저장소의 스크립트·문서에 이미 쓰인 모양만 쓰고, 확인하지 못한 옵션에는 "확인 필요"라고 적는다. 확인하지 못한 것은 문서 끝 "확인하지 못한 것"에 모은다.
- 비밀값은 문서에 적지 않는다. 비밀값을 화면에 찍는 명령도 적지 않는다.
- 문체: 평서문, 짧게. 중·고등 표현 없음.

## 문서에 들어갈 것 (순서대로)

### 0. 시작 전
- 이 전환이 무엇을 바꾸는지 세 줄. 스위치가 꺼져 있는 동안에는 병합·배포해도 동작이 같다는 것.
- 필요한 것: 통합 브랜치 두 개가 main에 병합되고 배포됨(앱 저장소 `task/GSPLIT-plan`, 게임 저장소 `task/GSPLIT-games`), 운영자 계정, 검토자 계정(게시자와 다른 계정), 시험용 교사 계정과 학생 기기.
- 게시자 계정은 기본 게임 제품의 주인(`gamePlatform/builtinProducts.owner_id`)이어야 한다. 실명 권한과 나눔 권한은 이 계정이 낸 게임만 승인된다(`docs/game-modules/tasks/GAME-V1.md`, `GAME-S2.md`). 확인 방법은 `scripts/builtin_products.py --status`.

### 1. 배포 (스위치는 그대로)
- API·Hosting·Firestore 규칙·**Firestore 색인**(S1이 `cloud/firestore.indexes.json`에 복합 색인 3개를 더했다) 배포. 평소 배포 명령과 색인 배포가 거기에 들어 있는지를 `scripts/firebase_deploy.py`에서 확인해 적는다.
- 배포 뒤 확인: 기존 기능이 그대로인지(게임 방 하나 열어 보기), 서버형 게임 스위치가 여전히 꺼져 있는지.

### 2. 인프라 마무리
- 계획 1-3절에 적힌 이미 있는 자원(Artifact Registry 저장소, 빌드 풀, VPC·서브넷·차단 방화벽, 서비스 계정)을 확인하는 읽기 명령.
- `scripts/provision_server_game_infra.ps1`이 하는 일과 남은 단계(이미지 digest 고정 등)를 그 스크립트를 읽고 적는다.
- 권한: API 서비스 계정이 운영 계정(`tg-server-game-ops`)을 대리하는 권한, 운영 계정이 Cloud Run 서비스를 만들고 **지우는** 권한(V4b의 정리가 쓴다), 빌드 계정, 게임 실행 계정(`tg-game-runtime`). 필요한 역할은 코드(`cloud/server_game_cloud.py`, `server_game_build.py`)와 스크립트에서 확인한다.
- 합성 빌드로 외부 통신 차단과 토큰 비노출을 확인하는 절차(스크립트나 기존 문서에 있는 것).

### 3. API 설정
- 환경 변수 목록을 코드에서 뽑아 표로: 이름, 뜻, 값의 모양, 어디서 읽는지(파일). 비밀값(`THINKGROW_GAME_SESSION_SECRET`)은 Secret Manager로.
- 스위치 네 개(`THINKGROW_SERVER_GAMES_ENABLED`, `THINKGROW_SERVER_GAME_CONTROL_PLANE_ENABLED`, `THINKGROW_BUILD_ISOLATION_VERIFIED`, `THINKGROW_NETWORK_ISOLATION_VERIFIED` — 정확한 이름은 코드에서 확인)와 켜는 순서.
- API 동시 요청: 지금 80. V0 실측으로 31명 학급 하나가 게임 하나에 35~62개를 잡는다. 올리기를 권한다(값의 근거를 `docs/game-modules/reports/GAME-V0-measure.md` 5절에서 가져온다). 인스턴스 수를 늘릴 때의 주의(권한 캐시와 나눔의 분당 한도가 인스턴스마다 따로라는 것, 상태 보관은 순서 보호가 있다는 것).

### 4. EduWorld 자료 올리기
- `docs/game-modules/runbooks/eduworld-asset-pack.md`를 가리키고, 그 뒤에 `cloud/asset_packs.json`에 주소와 버전을 적어 배포해야 한다는 것(파일 모양은 `docs/game-modules/tasks/GAME-V5.md`). 버킷 CORS에 넣을 출처가 무엇인지(실행 화면이 뜨는 출처 = 관문 출처. `cloud/server_game_gateway.js`와 `cloud/games_runtime.js`에서 확인).

### 5. 예행 (가짜 게임 하나로 끝까지)
- 게임 저장소에서 `_example`을 패키지하는 명령(`server-games/README.md`에서 확인).
- 제출 → 다른 계정으로 검토·빌드·승인·배포 → 교사 계정으로 마켓에서 설치(진행 표시가 보이는지) → 방 열기 → 학생 입장 → 15분 유지(5분에 끊기지 않는지) → 게임 서버를 내렸다 올렸을 때 상태가 돌아오는지(인스턴스가 0이 됐다가 다시 뜨는 것으로 확인) → 방 닫기 → 인스턴스 0대 확인.
- 정리 확인: `scripts/server_game_cleanup.py --status`(`docs/game-modules/runbooks/server-game-cleanup.md`).
- 화면에서 어느 메뉴를 누르는지는 화면 코드(`cloud/site/cloud-games*.js`, `marketplace.js`, 검토 화면)에서 확인한 이름으로 적는다. 확인하지 못한 화면 이름은 지어내지 않는다.

### 6. 게임별 전환 (donut → pico → alley8 → edu-runner-3d → eduworld-3d)
게임마다 같은 순서:
1. 게임 저장소에서 패키지(edu-runner-3d는 의존 모듈이 있어 잠금 파일이 들어 있다. eduworld-3d는 4번이 끝나 있어야 한다).
2. 게시자 계정으로 제출 → 다른 계정으로 검토(실명 권한 `identity: display_name`, 화면 권한 `ui`, 자료 묶음 `asset_packs`, 나눔 권한 `content_sharing`이 신청한 대로인지 확인할 표를 게임별로 싣는다. 값은 게임 저장소의 각 `game.json`에서 가져온다) → 빌드 → 승인 → 배포.
3. 교사 계정으로 마켓에서 설치 → 실제 기기로 한 판.
4. 게임별로 꼭 눌러 볼 것(계획 8장의 검수 기록에서 가져온다): alley8의 포인터 잠금(자동 시험이 확인하지 못했다), pico·edu-runner·eduworld의 내려받기, edu-runner의 전체 화면, eduworld의 자료 받기와 두 번째 입장 때 다시 받지 않는지, 31명 이상 학급이면 eduworld의 30명 제한.
5. `scripts/builtin_products.py --retire-engine <id> --project-confirm <프로젝트>`로 엔진 길을 닫는다(`docs/game-modules/runbooks/builtin-products.md`). 닫기 전에 교사에게 알릴 것.
6. 확인: 기본 게임 목록에서 빠졌는지, 마켓에서 설치한 것으로 방이 열리는지.
- 되돌리기: `--restore-engine <id>`. 마켓 제품을 내리려면 승인 회수.

### 7. 나눔 켜기
- 에듀런·에듀월드의 manifest에 `content_sharing`이 들어 있고 운영자 게임으로 승인되면 게임 안에 나눔이 나타난다는 것, 신고 검토는 어디서 하는지(화면 코드에서 확인. 못 찾으면 "확인 필요").

### 8. 운영 중 점검
- 옛 게임 서버 정리(`server_game_cleanup.py`), 설치 기록 없이 남은 서비스 찾는 법(라벨 `thinkgrow-runtime=isolated-server-game`으로 서비스 목록을 보고 `--status`와 맞춰 본다), 리전당 서비스 1,000개 한도, 전용 서브넷 /26.
- 비용을 볼 곳: 게임 서버(쓸 때만), 자료 버킷 전송, API 전송. 계획 4-7절의 추정을 한 줄로.
- 백업·복원·보존 기간 삭제가 게임 저장본을 어떻게 다루는지 세 줄(V3b·V3c·V3d).

### 9. 알려진 한계
계획 8장에서 모은다: 되돌리기로 돌아갈 옛 버전의 서비스가 지워졌으면 다시 설치, 서비스 생성 중 실패의 주인 없는 서비스, 저장 직전 1~10초의 변경 손실, 상태가 학급별, eduworld 학급당 30명, alley8·pico 원본의 문제(유턴 골목은 옮긴 쪽만 고침, pico 편집기 맵이 게임에 쓰이지 않음, pico 문 열기), API 동시 요청.

### 10. 확인하지 못한 것
코드에서 확인하지 못해 "확인 필요"로 남긴 항목을 모은다.

## 시험 (스스로 확인하고 보고에 적는다)
- 문서의 스크립트 이름·옵션·환경 변수 이름을 하나씩 코드에서 다시 찾아 맞는지 본다(틀린 것 0개).
- 확인 명령이 모두 읽기 전용인지, 변경 명령마다 되돌리는 방법이 있는지.
- 문서 안의 링크가 실제 파일을 가리키는지.

## 건드리지 말 것
- 문서 하나 외의 모든 파일. 실서버(`gcloud`·`firebase`·스크립트를 실제 프로젝트로 실행하지 않는다. `--help`도 네트워크를 쓰지 않는 것만).

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`. live 시험. 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 문서가 있고 위 확인을 마쳤다. 커밋은 `task/GAME-V13-sonnet`에 한다(문서와 이 카드만).

## 사용자 할 일
- 이 문서대로 전환한다.
