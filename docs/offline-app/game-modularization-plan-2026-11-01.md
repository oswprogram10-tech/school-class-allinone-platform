# GitHub 최신 코드 기준 게임 모듈화 분석·구현 계획

작성: 2026-11-01 KST. 상태: 분석·계획 완료, 구현 전. 사용자 요청은 게임 모듈화 분석과 계획까지다. 기존 설치형 앱 전체 개발의 착수 조건은 별도 유지한다.

## 1. 기준과 핵심 결론

- GitHub: `oswprogram10-tech/school-class-allinone-platform`(비공개). 기본 브랜치 main의 최신 SHA는 `32ad886e5493b6e070666cef3cc955f9f8dbbe69`(2026-11-01 13:46:09 KST)다. 이하 `main 기준`은 이 고정 커밋을 뜻한다.
- 실제 로컬 저장소: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`, 브랜치 `codex/integrate-remote-main-20261019`, HEAD `9f3cceeed91b213a7bb729c0662fbea8d4997a06`. 기존 B21·설계·graphify 변경을 보존했다.
- GitHub 비교는 diverged, 공통 조상 `8e270f302ae7aa07bf990bb310f0080d39eaabb3`, main 고유9커밋·통합 고유38커밋이다. main이 최신이라고 통합 브랜치의 모든 기능을 포함하는 것은 아니다. 비교 API의 파일 목록은 대형 변경에서 제한될 수 있어 특정 기능의 존재는 개별 immutable-ref 파일 조회로 확인했다.
- local graphify는 탐색에만 썼다. 원격 main 분석 근거는 GitHub connector로 읽은 SHA 고정 파일이다. [기계 판독 근거](game-modularization-github-evidence-2026-11-01.json)에 blob ID와 조회 범위를 기록했다.

**현재는 게임별 소스와 설치 기반이 있으나, 모든 게임이 무료 마켓에서 독립적으로 설치·수정·배포되는 구조는 아니다.** 내장 게임 예외, 중앙 실행 map, 앱 이미지/호스팅 번들, 게임별 통신·저장 차이가 남아 있다. 첫 구현은 브랜치 기능 보존 기준 확정부터 시작해야 한다.

[원격 main](https://github.com/oswprogram10-tech/school-class-allinone-platform/tree/32ad886e5493b6e070666cef3cc955f9f8dbbe69), [브랜치 비교](https://github.com/oswprogram10-tech/school-class-allinone-platform/compare/9f3cceeed91b213a7bb729c0662fbea8d4997a06...32ad886e5493b6e070666cef3cc955f9f8dbbe69).

## 2. 먼저 보존할 두 브랜치의 차이

| 영역 | 최신 main | 통합 브랜치 | 계획 |
|---|---|---|---|
| 내장 게임 목록 | 12종: 정적6·문항형2·서버형4 | EduWorld 포함13종 | 합집합13종을 보존 대상 인벤토리로 확정. 실제 지원은 게임/모드별 검수 후 표시 |
| 마켓 | game_service의 게임 공유/검토/설치 UI·API 있음. `cloud/marketplace.py`는404이며 tree에도 없음 | 별도 unified marketplace·컬렉션·게임 결제 분기 있음 | 기존 gameShares/gameModules를 재사용해 무료 게임 카탈로그를 구성. 통합 마켓 기능 보존 여부를 G0에서 명시하고 후속 통합 계획에 포함 |
| EduWorld | runtime SPECS·원격 tree에서 부재 | experiments/eduworld-3d-prototype/server.cjs와 runtime SPECS 존재 | source/archive·필수 자산·라이선스를 보존해 별도 모듈로 추출. main으로 변경하는 과정에서 누락 금지 |
| 최근 결함 수정 | main PR8의29건: 정적자산 단기 접근/CORS, EduRunner cookie·HTTP, lease갱신, Pico 입장, 게임3종 소스/빌드 등 | main 고유 수정이 일부 없음 | `docs/reviews/REVIEW_FIXES_4.0.md`와 관련 회귀를 보존 기준에 포함 |
| 예제 카탈로그 | quiz-cards·speed-math는 제목 HTML 수준인데 can_install=True | 앞선 조사에서 미완성 예제로 can_install=False | 별도 미완성 상태·설치불가. 실제 게임 구현으로 세지 않음 |
| 배포 기록 | main 보고서2026-11-01: API00058-976·Hosting298파일 | 통합 보고서는2026-10-31·별도 마켓/알림 등 이력 | 소스 존재·GitHub 게시·실제 운영 버전을 구분. 이번 작업은 운영 재확인/배포 안 함 |

한쪽 폴더를 덮어쓰거나 브랜치를 즉시 병합하지 않는다. 후속 구현용 별도 worktree에서 baseline manifest(기능/소스/산출물/회귀)를 먼저 만들고, main 수정과 통합 추가 기능을 선택적으로 결합한다. 두 소스 계열을 영구 독립 원본으로 유지하지 않는다.

## 3. 게임별 상태와 추출 단위

| ID | 원본/현재 실행 경계 | 필요한 작업 |
|---|---|---|
| drawer-sort | source_games/drawer-sort(React18/Vite6), installed_modules 배포본 | 한 원본에서 개별 build·manifest 생성. 최신 main의3-3완료/CMS UUID 수정 유지. 교사 이벤트 브리지 추가 |
| shape-clippers | source_games/shape-clippers·installed_modules | 독립 번들/그림·단계 기록 연결. main Canvas 재시작 수정·격리 자산 로딩 유지 |
| edu-road | source_games/edu-road·installed_modules | 자산/단계/진행 모델·이벤트 schema·단독 저장 검수 |
| colorful-lab | source_games/colorful-lab·installed_modules | 실험/진행/완료 이벤트·저장 경계. 다른 앱의 React/디자인 의존 강요 금지 |
| fraction_blitz | 게임_서버/games/fraction_blitz, 공용 SDK | standalone module manifest·SDK 호환 wrapper. main 동치분수 수정 유지·문항응답/오답 정의 |
| word_match | 게임_서버/games/word_match, 공용 SDK | 상대경로 SDK를 host 제공 계약으로 바꾸고 매칭응답/진행/완료 정의 |
| question-quiz | cloud/game_content.py+공통 content-game 화면 | 게임 규칙/화면을 모듈로. 권위 정오판정·정답 비공개·문항셋 소유권은 공통 서비스 유지 |
| class-goal | 같은 content-game engine의 별도 mode | 목표 집계·게임정의 모듈화. 공통 문항 서비스를 복사하지 않음 |
| alley8 | 교사server+학생화면이 별도 폴더, builtin manifest | 한 game root·서버/클라이언트 산출물·권한/health adapter·checkpoint |
| donut | 교사server/학생화면·SSE | 독립 runtime/클라이언트·SSE·재접속/명단·단계 이벤트 |
| pico | 교사server/학생화면·WS·의존 lock | 독립 runtime·그룹/입장/제어 이벤트. main joinCode 수정과 통합 phase2 제어/종료 기능 모두 보존 |
| edu-runner-3d | source_games와 교사폴더에 중복 원본, React19/Vite8·Prisma·Socket.IO | source 한 곳으로 지정. client/server/data schema 분리. Prisma/Windows native 의존성은 플랫폼별 빌드. cookie/HTTP/CSV 수정 유지 |
| eduworld-3d | 통합 branch experiments prototype·서버·대형GLB | 정식 game root·수업별 자산 closure·큰 asset pack 분할. 낡은 브라우저/ZIP한도로 무조건 묶지 않음 |

이13종은 보존/모듈화 대상이며 품질·플랫폼·실행모드 완료 목록이 아니다. 추가2개 예제는 미완성 항목으로 유지한다. 이후 새 게임도 같은 manifest·빌드·검수 흐름으로 추가한다. 임의 업로드 서버 게임의 격리 실행 차단은 유지한다.

## 4. 소스에서 확인한 장애물

1. `cloud/game_service.py:180` BUILTIN_GAMES, `:602` get_status가 설치와 무관하게 기본 목록을 합친다. `:765` start_game은 builtin에 설치 검사를 생략한다. `:1484` 공유·`:2586` 설치·`:2795` rollback에 builtin 예외/금지가 있다. 목록만 숨기면 직접URL/기존티켓/실행API로 우회하거나 업데이트가 불가능하다.
2. `scripts/firebase_prepare.py:12,198~210`이 정적4종과 게임_서버/games를 공개 번들에 복사한다. `scripts/firebase_deploy.py:51~78`, `cloud/Dockerfile`은4개 서버 게임을 API/gateway 이미지에 함께 복사한다. 게임별 업데이트에 본체/전체 이미지를 다시 배포해야 한다.
3. `cloud/games_runtime.js:7` SPECS, `서버/game_registry.py:86` builtin definitions·`:296` reload, `서버/game_runtime.py:30` GAMES에 게임 목록이 결합된다. 로컬 registry는 동적 모듈/port 기능이 있어 재사용하되 builtin fallback은 새 설치판에서 제거해야 한다.
4. 설치/공유 모듈에는 owner별 설치 ID·hash·버전·backup·rollback이 이미 있다. 기존 gameModules/gameModuleBackups/gameShares와 권한 검사에 이어 붙이는 편이 낫다. 무관한 두 번째 설치 DB를 만들지 않는다.
5. `cloud/site/game-sdk-cloud.js:5`는2개 미니게임만 지원하고 `:8,46` queue는 메모리다. 로컬 SDK는 URL/sessionStorage의 학생값·광범위 postMessage·직접 API 전송 방식이다. 새 계약에서 host가 인증 context를 제공하고 source/channel·run·release를 검증해야 한다. 온라인 의도적 로컬업무DB를 추가하는 방식으로 해결하지 않고 native host에만 영속 outbox를 둔다.
6. 정적4종의 App.tsx entry 조사에서는 공통 SDK 연결을 확인하지 못했다. shape-clippers는 localStorage 완료값을 사용한다. 기존 온라인 STORAGE_SHIM은 메모리여서 영속 학습기록의 증거가 아니다. 전체 게임을 실제 이벤트별로 계측해야 한다.
7. v1 manifest는 static/node_builtin/node_packaged, schema1.0·파일1000/해제200MiB·로컬ZIP50MiB 한도다. cloud 정적 install은 static만 허용한다. server_game_service는 별도 build/deploy/digest 계약이지만 실행은 비활성이다. 무조건 한 installer에 통합하거나 서명만으로 임의 코드 격리가 된다고 해석하지 않는다.
8. 에듀런 원본 package는 React19/Vite8, 정리퍼즐은 React18/Vite6다. 브라우저 번들을 격리하고 각 lockfile로 빌드하면 호스트 UI에 같은 React 버전을 강제하지 않아도 된다. 사용자 기기에서 npm/pip install·Prisma generate를 수업 중 실행하지 않게 완성 산출물을 제공한다.

위 줄 번호는 main 고정 SHA 기준이며 원격 blob 근거에 연결된다. 핵심 소스: [game_service](https://github.com/oswprogram10-tech/school-class-allinone-platform/blob/32ad886e5493b6e070666cef3cc955f9f8dbbe69/cloud/game_service.py), [빌드](https://github.com/oswprogram10-tech/school-class-allinone-platform/blob/32ad886e5493b6e070666cef3cc955f9f8dbbe69/scripts/firebase_prepare.py), [런타임](https://github.com/oswprogram10-tech/school-class-allinone-platform/blob/32ad886e5493b6e070666cef3cc955f9f8dbbe69/cloud/games_runtime.js).

## 5. 목표 구조와 소스 소유권

온라인 repo와 설치판 repo는 두 개로 유지한다. 게임 원본·스키마·SDK의 단일 원본은 우선 온라인 repo에서 소유하고, 설치판 repo는 서명된 release package·공통 패키지의 고정 버전을 소비하도록 권고한다. 게임마다 GitHub repo를 더 만들지 않고, 게임별 빌드/태그/출시 단위를 독립화한다. 교사·학생·학부모 설치앱은 계속 독립 프로그램이다.

```text
온라인 repo
  packages/game-contracts/         schema·types·golden fixtures
  packages/game-sdk/               host bridge, auth·DB 접근 없음
  modules/games/<game-id>/         단일 편집 원본
    module.json
    client/                       teacher/student/game UI
    server/                       해당 게임만 (선택)
    assets/ + asset-index.json
    tests/ + LICENSE/NOTICE
    build-config/                 플랫폼·lockfile·image/package recipe
  cloud/game_catalog/             카탈로그·릴리스·설치·권한 서비스
  cloud/runtime_providers/         승인 image 세션 실행·health·teardown
  scripts/game_modules/           inspect/build/package/release 검사

설치판 repo
  apps/teacher, apps/student, apps/parent
  packages/game-host/             native 저장/교실 통신 어댑터
  runtime-providers/classroom/    받은 승인 모듈의 로컬 실행
  lock된 공통 contracts/sdk 의존
```

계획 경로이며 아직 생성한 업무 소스가 아니다. 기존 디렉터리의 이동은 import·빌드·상대경로·게임저장 경로·허용 목록을 함께 교체하는 단계에서만 진행한다. game root별 원본만 편집하고 installed_modules/호스팅/서버 이미지는 생성물로 취급한다. 본체는 공통 host·인증·SDK·결과 기록을 제공하고 어떤 특정 게임도 기본 활성화/동봉하지 않는다.

```mermaid
flowchart LR
  S[게임별 단일 원본] --> B[게임별 빌드·검수]
  B --> R[불변 릴리스·서명·호환 정보]
  R --> M[무료 마켓 카탈로그]
  M --> I[교사 선택 설치·수업 배정]
  I --> C[온라인 승인 런타임]
  I --> L[교사 PC 로컬 런타임]
  I --> P[학생 로컬 정적 게임]
  C --> E[공통 이벤트·영속 수신]
  L --> E
  P --> E
```

온라인 마켓에 게시된 패키지/서버 image는 배포 저장소에 존재해야 한다. 이것과 신규 교사/학급의 설치0개·본체에 게임 payload0개를 구분한다. 카탈로그 설명·썸네일은 게임 실행파일이 아니다. 첫 다운로드는 인터넷 또는 교사 PC의 사전 준비본이 필요하고, 모든 망이 없을 때 미설치 게임을 받을 수는 없다.

## 6. 모듈 계약 v2 초안

v1은 adapter로 읽고 새 v2로 검증·정규화한다. 기존 패키지 호환을 즉시 끊지 않는다.

| 필드군 | 요구 |
|---|---|
| identity | schema_version, publisher/game_id, semver, release_id, content_sha256, signing_key_id·signature. 동일id/version은 동일내용, 변경은 새판본 |
| compatibility | host_api·sdk·event_schema 범위, 지원 OS/CPU/WebView·runtime 버전. 지원 안 되면 설치불가 사유 |
| modes | cloud/classroom/solo 각각 지원·검수 상태. 정적=solo가능으로 자동판정 금지 |
| artifacts | client/staticZIP, cloud image@digest, Windows local server bundle, asset packs의 파일목록/hash/bytes·빌드출처/SBOM |
| entrypoints | teacher/student/static/server·health·transports·포트협상. manifest에 임의명령줄/호스트경로 금지 |
| capabilities | 수업context·문항조회·답안제출·진행/결과이벤트·허용파일. host는 요청 범위를 다시 인가 |
| persistence | settings/content/run/student-data schema·upgrade/restore 호환. 실행코드/설정/학습기록을 별도로 보존 |
| lifecycle | install→verify→ready→assigned→running→finished, staging-update/activate/failed/rollback/remove. running은 pinnedrelease |
| rights | 코드·자산·음원·모델 라이선스/출처, 배포허용·privacy age metadata, 무료 가격0 |

host API는 initialize(context), start/pause/resume/stop, emitEvent, saveCheckpoint/loadCheckpoint 정도의 역할을 제공한다. 인증 쿠키·DB·AI키·전체native API는 게임에 주지 않는다. sandbox 자산 토큰·범위별 CORS·CSP와 main의 보안 수정을 유지하고 channel/source 검증으로 통신한다. 문항 정답·채점은 권한이 있는 서버/교사 서비스에서 수행한다. 게임 코드가 학생보고 점수를 공식 평가로 바꾸지 못하게 한다.

공통 context는 host가 확인한 class/student/install_id/game_release/run_id·scope/credential epoch다. 게임이 보내는 user ID·client시각은 권위 근거로 채택하지 않는다. 게임 조작을 실시간으로 전부 저장할 필요는 없으며 학습 event만 정의한다.

## 7. 카탈로그·설치·판본·학습기록

- 신규 gameCatalogItems(원본 publisher/game ID·설명·무료0·준비상태)와 immutable gameReleases(판본·hash·지원환경·승인)를 제안한다. 기존 gameModules는 teacher install ID·선택 release·설치상태의 권위로 유지/확장한다. gameShares는 게시 스냅샷/출처로 연결하고 중복 카탈로그를 만들지 않는다.
- gameScopes/수업배정은 설치된 정확한 release를 참조한다. 모든 launch·playasset·WS/SSE·문항게임 시작에서도 서버측 설치/교사/학급/학생배정을 재검사한다. 마켓 목록 권한과 게임 실행 권한은 다르다.
- 무료는 모든 게임 유형에 적용한다. 문제 자료 등 다른 상품의 결제 정책을 이 작업으로 변경하지 않는다. 과거 게임 결제·구매 기록은 보존하고 전환 시 검토한다. 새 무료 설치에 cash purchase/결제 entitlement를 요구하지 않되 학교·로그인·승인·정상설치는 요구한다.
- 업데이트는 신규 release로 staged download→검사→교사 확인→원자 활성화. 진행중 run은 이전 hash에 고정하고 새run만 새판본을 선택한다. old/new를 나란히 유지하고 다른 교사·다른 게임에 영향이 없어야 한다.
- 코드 rollback은 DB downgrade와 다르다. 기록 schema가 호환되면 되돌리고, 비호환이면 snapshot복구/이전runtime의 readonly 열람 또는 명확한 차단을 제공한다. 수신된 답안·미전송기록을 되감거나 덮어쓰지 않는다.
- 제거는 설치상태/실행권한만 제거한다. 게임별 진행·수업·학생 기록·미전송 outbox는 별도 정책으로 보존한다. active session은 새실행을 차단한 뒤 교사에게 종료/보류를 선택하게 한다. 복구자료와 다른 사용자의 공유 사본도 보존한다.

## 8. 실시간 교사 현황과 오프라인 기록

이벤트 공통필드: event_id·run_id·sequence·install_id·release/hash·actor scope·event_type·payload_schema·client_claimed_at·receiver_received_at·source(cloud_server/classroom_server/device_solo). 종류: started, stage_changed, question_answered, score_updated, paused/resumed, checkpoint_saved, completed, heartbeat. question_answered는 문항ID/판본·attempt·응답·검증주체/정오여부·시도이력을 포함한다. 개인 게임에 문항이 없으면 해당없음, 계측안됨/미수신은 별도상태다.

교사 화면은 시작/단계/점수/완료/연결·문항별응답·오답이력을 모두 제공한다. 수신기가 영속 저장한 event ID/sequence만 ACK하고 재전송은 멱등 처리한다. last_received_at·stale/disconnected·지연수신을 표시한다. heartbeat는 세션연결 상태이며 학습완료 증거가 아니다.

온라인은 서버에 기록하고 설치판의 학생앱/native outbox는 먼저 기기에 기록한다. 전체 온라인판에 의도적 수업/답안 로컬 DB를 다시 추가하지 않는다. 교실 PC의 receipt와 온라인 receipt는 별도다. 완전단독 때는 실시간관찰 불가능, 복귀후전달. 단독기기점수는 서버권위검증점수가 아니며 교사 검토 뒤 온라인반영한다. 7일 자격만료 뒤 읽기·복구만·미전송보존이라는 결정도 game host에 적용한다.

## 9. 실행 환경

온라인 서버형은 본체API 이미지에서 특정 엔진을 제거하고 runtime provider가 서명/검토된 image digest를 launch/lease/checkpoint/stop 하도록 한다. 권고는 게임별 release image와 bounded session worker의 분리다. 실제 Cloud Run 서비스 수·최대인스턴스·TTL·CPU/메모리·네트워크·비용은 해당 단계의 설계/부하 시험으로 정한다. 매 클릭 무제한 자원생성은 금지하고 이미지 변경만으로 API본체 재배포가 필요 없어야 한다. class/run/fence 기반 lease수정은 보존한다.

교사PC는 미리 받은 승인 Windows bundle의 server를 제한된 작업 디렉터리·기기/학급범위·포트풀·소유프로세스 supervisor로 실행한다. 원본DB나 OS전체에 접근하는 명령은 manifest에 허용하지 않는다. 서명된 first-party 모듈도 OS수준 격리가 자동 보장되는 것은 아니다. 승인 엔진의 필요한 권한·데이터경로와 경계 시험을 문서화한다. 사용자 업로드 서버게임의 실제 non-root/read-only/network/자원제한 입증은 별도 차단 조건으로 유지한다.

학생Windows/Android/iPad는 서버 bundle을 실행하지 않는다. 모드별 정적/client 자산과 제한된 bridge를 받는다. [Apple 2.5.2/4.7](https://developer.apple.com/app-store/review/guidelines/)의 HTML5/JS mini-game과 추가 의무·native API제한을 충족하는지 검토하며 임의 native plugin을 다운로드하는 구조로 확장하지 않는다. 스토어승인/실기기검증은 아직 없다.

## 10. 단계별 구현 계획과 완료 기준

각 단계는 변경 경로·기능보존표·시험결과·남은제약을 보고한다. 전체 앱개발과 운영배포 완료로 뭉뚱그리지 않는다. 순서는 의존성이므로 G0/1을 건너뛰어 게임을 옮기지 않는다.

| 단계 | 변경 단위·주요경로 | 구체 완료 조건 |
|---|---|---|
| G0 기준 통합 | 두 remote commit·main29수정·통합마켓/EduWorld/phase2 등, 별도worktree | 13종+2미완성 인벤토리, 원본/생성물/기록경계·보존회귀 manifest. 양쪽기능을 잃지 않는 구현 baseline 확정 |
| G1 공통계약·개발도구 | packages/contracts·sdk, v1adapter, game manifest/checker·게임별 build recipe | 동일id/version 내용불변·hash/서명·host범위·플랫폼·부당경로/권한 거부. 1게임만 build해 다른게임 hash 불변 |
| G2 작은정적게임 세로흐름 | fraction_blitz/word_match부터 sample. 추가4종과 module registry/SDK | 무료설치→학급배정→교사현황→업데이트/실패rollback→제거/기록보존을 실제한게임에서 통과. 단순제목예제완료금지 |
| G3 마켓·기본0전환 | unified marketplace 보존/연결·game_service/status/start·cloud-games·firebase_prepare·downloadauth | 신규teacher/class 설치0·본체gamepayload0·미설치직접URL/구티켓실행거부·무료설치결제0·학생배정경계. 기존데이터 전환preview/멱등 대응 |
| G4 서버형모듈 | alley8/donut/pico/runner·EduWorld, games_runtime·enginebridge·Docker/deploy allowlist·runtimeprovider | 모든 엔진 개별releaseimage/Windowsbundle·class lease/checkpoint·서버제어·교사현황·서명·teardown. 게임교체에 API본체재배포0. 임의서버코드차단유지 |
| G5 문항형2종 | game_content 공통평가port·question-quiz/class-goal 모듈 | 설치·배정 없이 시작불가·7종지원문항규칙/정답비공개·응답판본/시도/정오·목표합계 중복0 |
| G6 설치판 host 연계 | 두repo공통packages·teacher/student 앱adapter, localregistry/installer/gateway | 기기단독 저장/재실행·교실LAN만·복귀전송/중복0·만료읽기/복구. 앱미완성이면 계약시험까지만 완료, 설치형완료로세지않음 |
| G7 전체회귀·전환검수 | UI/권한/backup·패키지/CI·13종matrix·약30명 | 아래 검수표 통과·기기/교실망/스토어별미검증표시·기존데이터/플래그보존·운영release plan/rollback 준비. 공개는별도승인 |

G2~G5에서 게임별 완성 산출물을 검토할 수 있다. 신규 게임은 G1도구에 등록해 같은 흐름으로 추가한다. 후속 게임 내용 수정은 modules/games/<id>에서만 수행하고 공통 host API 변경이 필요할 때만 본체 변경을 검토한다. 첫 차례 G0의 범위는 코드를 수정하기 전에 구체 diff로 확정해야 한다.

## 11. 검수 계획

| 영역 | 시나리오·통과 기준 |
|---|---|
| 브랜치 보존 | main의 asset token/CORS·lease fence·cookie/HTTP·Pico·분수/Canvas/CMS/완료결함 수정, 통합 EduWorld/마켓/서버게임제한·게임보고 보존. 누락0 |
| 설치0·무료 | 신규계정·새학급·설치파일 검사, 기본게임/서버엔진payload0. 마켓13종상태/준비구분, 무료게임결제요구0 |
| 호환/서명 | v1import·v2manifest, 같은버전다른hash/잘못된키·위험경로·과대압축·미지원host/OS/CPU·dependency누락 거부 |
| 업데이트 | run진행중old/new병행·교사확인·download/rename/DBcommit단절·rollback·다른게임hash불변·다른교사설치불변 |
| 기록 | 제거/실패업데이트/재부팅 후 본인답안·게임진행·미전송/receipt보존. code rollback이 기록version을 훼손하지않음 |
| 권한 | teacher설치목록/공동교사game grant·학생assignment·미설치URL·expired/reusedticket·타학급WS/SSE·위조SDK event 거부 |
| 정적sandbox | 최신 main의 단기자산/CORS회귀·opaque iframe·ESmodule/상대자산·CSP·hostmessage/source/session validation |
| realtime | 13종 지원모드별시작/단계/점수/완료/질문응답오답·sequence·ACK·재전송·응답유실·지연표시. 미계측/해당없음구분 |
| runtime | 동시학급·slot초과·비정상종료회수·run/fence재시작·teardown·학급상태복구. 전체물리좌표복원보장금지 |
| offline | WAN만차단/LAN만/전망단절·학생앱kill·교사PCkill·7일만료·충돌·코드변경·용량부족·파일손상. 유실/중복0 |
| 현장 | 교사1+학생약30명. Windows/Android emulator·AppleSimulator와 실제기기·학교망을 별도검수. CPU/GPU/저장·p50/p95 기록 |

기존 main의 .github/workflows/essay-regression.yml·firebase-foundation.yml와 game manifest/registry/package/runtime/gateway, cloud games/sharing/submissions/SDK/content, review_game_regressions 테스트를 변경영역에 맞춰 보존한다. 기존 합성/CI보고서는 재실행 근거가 아니다. 새로운 module build workflow는 game 경로+공통contract 의존변경을 감지하고 game별 artifact/privacy/hash/license 검사를 수행한다. 공통contract변경은 모든게임계약시험, 개별game변경은 해당게임+관련host회귀로 범위를 정한다. 설치/삭제/배포를 수행하는 job은 분석용CI에서 자동 실행하지 않는다.

이번에는 문서/소스정적분석만 수행했으며 제품 시험·game build·컨테이너·에뮬레이터/실기기·운영접속은 실행하지 않았다.

## 12. 유사 오픈소스 조사와 채택 판단

2026-11-01 GitHub metadata·최근release·issue와 공식문서 확인. 코드복사/패키지설치 없음. 라이선스는 repository metadata이며 적용시 실제파일/전이의존성 고지 검토가 필요하다.

| 프로젝트 | 활동/라이선스 | 참고·선택 |
|---|---|---|
| [H5P PHP library](https://github.com/h5p/h5p-php-library) | push10-30, GPL-3.0 metadata, GitHubrelease목록없음. 최근 maintenance-mode install/ZIP directory 관련이슈활동 | [library.json](https://h5p.org/library-definition)의 이름/판본/core API/dependencies 구분을참고. PHP/GPL계열과현재Python/Node/JS가달라 core도입/코드복사하지않음. 자동patch업데이트규칙도 수업판본고정요구에그대로도입안함 |
| [JupyterLab](https://github.com/jupyterlab/jupyterlab) | push10-31, BSD-3-Clause, 안정4.6.5(10-29),4.7beta별도 | [prebuilt extension](https://jupyterlab.readthedocs.io/en/stable/extension/extension_dev.html)의 host재빌드없는 독립bundle·호환버전상한패턴 참고. 시스템전체/의존성공유·ModuleFederation을그대로추가할필요는없음. 현재게임은자체Reactbundle격리 |
| [VS Code](https://github.com/microsoft/vscode) | push11-01, MIT,1.144.0(10-28),runtime/contentpinning 관련이슈활동 | [extension manifest](https://code.visualstudio.com/api/references/extension-manifest)의 publisher/name/version·hostengine범위·capability를참고. VSIX서비스·VSCode런타임/확장코드를게임에직접도입하지않음 |

선택은 기존 모듈 기반을 보완하는 얇은 공통계약+prebuilt artifact 방식이다. 게임엔진을 새 프레임워크로 전면재작성하지 않는다. 새의존성 도입은 G1 proof와 lock/runtime 검증 뒤 별도목록에기록한다.

## 13. 이번 산출물·후속 착수

[결정표](decisions-2026-11-01.md)와 사용자 확정범위 유지. 이번 보고서가 앞선 로컬 기준 모듈화 조사를 대체하는 **최신 GitHub 기준**이다. 특히12종/13종·마켓파일존재·예제설치상태는 두branch차이를명시한다. 다음 구현의첫단위는 G0(두소스계열보존목록/별도worktree baseline)와 G1(모듈계약·빌드도구)다. 운영자료·키·인증서·배포플래그·기존checkout·GitHub repo를 바꾸지 않았고, source수정/merge/push/deploy는 아직 수행하지 않았다.


## 14. OpenCode 브랜치 통합 점검 검토 (2026-11-01)

OpenCode 보고서에서 확인한 원격 main SHA, 통합 브랜치 HEAD, 공통 조상, 양쪽 고유 커밋 수는 앞선 조사와 일치한다. 보고서가 제시한 8개 충돌 경로도 계획의 보존 대상과 대체로 맞는다. 단, 아래 보완을 반영하기 전에는 G0 병합 지시로 사용하지 않는다.

- OpenCode는 main을 fetch했다. 제품 소스와 작업 트리는 바뀌지 않았지만, fetch는 로컬 Git 객체와 원격 추적 참조를 갱신할 수 있으므로 이번 조사는 엄밀히 말해 저장소 메타데이터까지 완전한 무변경은 아니다.
- 기존 작업 트리에 B21 및 오프라인 문서의 미커밋 변경이 있다. 새 worktree는 커밋된 HEAD에서 생성되므로 이 변경을 자동 포함하지 않는다. G0 전에 보존 목록을 만들고, 해당 변경을 별도 확인·이관해야 한다. 원본 트리를 정리하거나 덮어쓰지 않는다.
- deployment-state.json과 배포 보고서는 브랜치 승자를 정하는 코드 설정으로 취급하지 않는다. main의 릴리스 4.0을 기본 운영상태로 삼는다고 단정하지 말고, 환경·서비스·revision·확인시각별 배포 사실을 출처와 함께 보존한다. 확인되지 않은 상태는 미확인으로 둔다.
- Firestore index 파일은 텍스트 줄 단위로 합치지 않는다. 인덱스 정의를 파싱해 collection group, query scope, field 경로·순서·방향 등 전체 키로 중복 및 충돌을 판별하고, 필요한 모든 정의와 JSON 유효성을 확인한다.
- EduWorld의 기존 소스와 런타임은 보존 대상이지만, 사용자 결정에 따라 기본 내장 게임으로 활성화하지 않는다. 배포 가능한 게임은 모두 무료로 개별 설치하며 신규 기본 설치 수는 0개다. 마켓 API와 실행 권한에서도 게임별 결제 요구 및 미완성 게임 실행을 막는다.
- B21/B22, EduWorld, 마켓플레이스 등 브랜치에 코드가 있다는 사실은 완성·운영 검증을 뜻하지 않는다. 각 기능의 상태와 테스트 결과를 분리해 표시한다.
- 게임 gateway/runtime와 학생 essay/inquiry 충돌에 대한 보고서의 코드 수준 해결안은 가설로 취급한다. 특히 protocol 분기 한 줄 변경이나 생성된 drawer-sort 산출물만의 교체를 바로 적용하지 않는다. 원본 게임 소스·manifest·빌드 산출물의 대응을 확인하고, 양쪽 회귀 조건을 통합 후 검증한다. merge-tree 충돌 목록도 실제 통합 worktree의 기준 커밋에서 다시 계산한다.

### G0 실행 순서 보완

1. 원본 작업 트리의 미커밋 변경과 문서를 경로별로 보존·대조하고, 새 worktree에 포함할 것과 별도 이관할 것을 기록한다.
2. 현재 기준 커밋을 고정한 별도 worktree에서 main의 커밋 이력을 통합 브랜치에 한 번 병합한다. 9개 커밋을 기능 단위로 다시 cherry-pick해 중복 이력을 만들지 않는다.
3. 충돌을 기능 경계별로 해결한다. 배포 스크립트와 gateway/runtime은 양쪽 보호 조건을 합치고, 인덱스는 구조적으로 합치며, 배포 상태 문서는 시간순 증거로 보존한다.
4. 게임 무료·기본 0개·미완성 실행 차단 조건을 서버 API, 마켓 UI, 설치·시작 경로 전체에서 확인한다.
5. 실제 병합 결과에서 영향받은 기존 회귀 테스트를 선택해 실행하고, 결과·미실행 항목·기기 검수 제한을 기록한다. 이번 보고서 검토에서는 코드 병합과 테스트를 수행하지 않았다.



## 15. OpenCode 후속 보존·충돌 조사 검토 (2026-11-01)

후속 보고서는 미커밋 파일 목록, Firestore 인덱스 구조 비교, 소스·manifest·빌드 산출물 차이를 추가로 확인했다. 아래 값은 OpenCode 조사 보고의 근거이며, 이 세션에서 라이브 Cloud Console이나 제품 회귀를 다시 검증한 결과는 아니다.

### 추가 확인 결과와 처리

- 보고서 기준 Firestore 복합 인덱스는 integration 43개, main 44개이며 integration 전용 정의는 없고 main에만 aiAuthoringJobs 정의 1개가 있다. fieldOverrides는 integration 10개, main 12개이며 main에 OIDC 만료 필드 2개가 추가되어 있다. 두 파일의 나머지 43개 정의는 __name__ 정규화 차이를 제외하고 일치한다고 보고되었다. 따라서 최종 병합에서는 main 파일을 기준으로 삼을 수 있다. 수동 줄 합집합은 하지 않고, 최종 JSON과 Firebase 배포 명세를 검증한다.
- 이 인덱스 분석의 결과는 인덱스 파일에 대한 것이며 운영 배포 권한을 의미하지 않는다. Cloud Console READY 상태는 보고서에 기재된 확인 기록으로 인용하되, 현재 라이브 상태로 새로 단정하지 않는다.
- 배포 보고서의 여러 revision/Hosting 번호와 검증 영수증은 해당 커밋·환경의 과거 증거로 보존한다. deployment-state.json에 서로 다른 환경의 과거 상태를 새 임의 스키마로 합치지 않는다. 현재 활성 운영 상태를 별도로 확인하지 않았다면 문서상 최신 기록과 실제 활성 상태를 구분한다.
- 미커밋 변경 목록은 B21 소스·문서·테스트와 offline-app 문서·증거 파일을 포함한다. 이 목록을 보존 단위로 사용하되, graphify-out은 tracked/untracked가 섞였을 수 있으므로 전체를 무시하거나 옮기지 않는다고 가정하지 않는다. Git 추적 여부와 변경 범위를 파일 단위로 확인하고 기존 자료를 삭제하지 않는다.

### G0 분기 기반 수정

후속 보고서의 새 worktree 지시는 main을 기준으로 브랜치를 만든 다음 B21 및 문서 변경만 이관하도록 적혀 있다. 이 순서만 따르면 통합 브랜치 고유의 38개 커밋을 가져오는 단계가 명시되지 않아 해당 코드가 누락될 수 있다. 실행 절차는 다음 둘 중 하나를 명시해야 한다.

- 권고 경로: 통합 HEAD 9f3cceee에서 새 G0 worktree 브랜치를 만들고, origin/main 32ad886e의 전체 이력을 한 번 merge한다.
- 대안 경로: main에서 새 G0 worktree 브랜치를 만들 경우, 통합 브랜치 전체를 반드시 한 번 merge한다. 미커밋 변경 보존용 checkpoint도 출처와 범위를 명확히 한 뒤 반영한다.

두 경우 모두 새 worktree에는 원래 checkout의 미커밋 변경이 자동 포함되지 않는다는 점을 전제로 한다. 38개 통합 커밋을 파일별로 선택하거나 일부만 옮기는 방식은 전체 기능 보존 기준에 맞지 않는다. 그래프 캐시와 문서까지 포함해 보존 목록을 검토한 뒤 진행한다. 실제 branch 이동·commit·worktree·merge는 별도 구현 착수 전까지 수행하지 않는다.

### 구현 검수 보강

- drawer-sort는 두 브랜치의 원본 소스 수정이 서로 보완될 수 있으므로 source를 통합한 후 다시 build하고, output 경로와 manifest hash를 함께 확인한다.
- shape-clippers도 source의 재시작 키 수정과 배포 번들의 대응을 함께 확인한다.
- gateway/runtime 및 essay/inquiry 해결은 기존 가설을 유지하며, 수정 후 관련 기존 회귀 테스트의 결과로 판정한다.
- EduWorld의 자산 용량과 현재 설치 한도는 완성·설치 가능 판정과 분리한다. prototype/asset-splitting 상태가 해소되기 전에는 설치 가능 카탈로그에 공개하지 않는다.



## 16. OpenCode graphify 및 G0 보완 검토 (2026-11-01)

이번 후속 조사에서는 G0 권고 경로 A가 통합 브랜치 9f3cceee에서 시작해 main 32ad886e를 명시적으로 merge하도록 분명해졌다. 이 경로는 통합 브랜치의 38개 커밋 이력을 보존한다. 단, 미커밋 파일은 commit history에 포함되지 않으므로 별도로 보존·적용한다.

- graphify-out에는 통합 브랜치에서 tracked 7,544개가 있고 main에는 해당 디렉터리가 없는 것으로 보고되었다. 따라서 해당 커밋 이력을 유지하는 G0 병합에서는 추적 파일이 보존된다. graphify-out 전체를 .gitignore에 넣거나 삭제하지 않는다.
- 작업 트리의 graphify-out 변경은 tracked 수정 14개, tracked 삭제 1개, untracked 29개로 보고되었다. B21 16개와 offline 문서 15개를 포함해 미커밋 경로는 총 75개로 보고되었다. tracked diff는 별도 patch/checkpoint로 보존하고 untracked 파일은 별도 경로 목록과 복사본으로 보존한다. 일반 git diff만으로 untracked 파일이 보존된다고 가정하지 않는다.
- 경로 A의 안전한 순서는 보존 사본과 파일 목록을 먼저 확정하고, integration HEAD에서 격리 worktree를 생성한 뒤 main 전체를 merge하는 것이다. 이후 보존한 미커밋 변경을 적용한다. 원본 checkout에서 branch 이동·commit·stash·삭제는 사용자 지시 전 수행하지 않는다.
- 배포 표의 revision 번호는 서로 다른 날짜의 기록으로 제시됐지만, think-grow-api-00058-976을 11월 1일 현재 active로, think-grow-api-00084-vom을 10월 29일 B21/B22 배포로 함께 표기한 이유가 설명되어 있지 않다. 서비스 식별자, 리비전 생성 시각, 트래픽 배분, 소스 commit을 대조하기 전에는 둘 중 어느 것도 현재 운영 상태로 단정하거나 deployment-state.json의 루트값으로 채택하지 않는다. 확정되지 않은 값은 보고서가 기록한 주장/과거 receipt로만 표시한다.
- Windows 회귀 결과 “794/892 통과, 실패 0”은 나머지 98건의 상태가 불명확하다. pass/fail 외에 skipped, not-run, 제외 목록을 구분한 원본 결과를 확인해야 한다. 이번 세션에서 해당 테스트나 live deployment를 재실행하지 않았다.
- 이번 결과는 graphify 추적 상태와 G0 절차를 보완하지만 제품 기능 결정을 바꾸지 않는다. 게임 기본 설치 0개, 무료 개별 설치, 미완성 게임 비공개 정책을 그대로 유지한다.



## 17. Cloud Run·회귀 결과 후속 보고 검토 (2026-11-01)

Cloud Run 공식 문서는 새 revision을 --no-traffic 및 tag로 배포해 트래픽 없이 직접 검증하고, 이후 특정 revision으로 트래픽을 이동하거나 이전 revision으로 되돌릴 수 있다고 설명한다. 따라서 더 큰 revision 번호가 존재해도 더 작은 revision이 100% 트래픽을 받을 수 있다. 참고: https://docs.cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration

다만 후속 보고서 안에는 00084-vom을 10월 29일 무트래픽 staging 후보로 설명하는 부분과, 같은 리비전이 당시 활성 트래픽을 받다가 10월 30일 내려왔다고 설명하는 부분이 함께 있다. 두 설명은 실제 traffic allocation 증거 없이는 동시에 확정할 수 없다. “previous_ready_revision” 기록만으로 이전 100% 트래픽 리비전이었다고 해석하지 않는다. 현 단계에서는 00084를 main branch 문서의 역사적 candidate/ready 기록으로 분류하고, 활성 트래픽 여부는 당시 service traffic 명세가 확인될 때까지 미확정으로 둔다.

보고서의 시간 값도 서로 분리한다. 2026-11-01 13:46:09 KST는 04:46:09 UTC에 해당하지만, 같은 표의 04:25:09Z는 13:25:09 KST다. 04:25:09Z는 Hosting release ID 1793507109085000의 기록으로 별도 제시되었다. Git commit timestamp, Cloud Run revision create time, traffic update time, Hosting release time을 하나의 시각으로 합치지 않는다. 00058의 실제 생성·트래픽 변경 시각은 원본 deployment receipt 또는 Cloud Run service/revision metadata로 확인될 때까지 미확정이다. 00058의 100% traffic도 main branch 문서의 기록이지 현재 live 상태를 이 세션에서 확인한 결과가 아니다.

Windows 회귀 결과는 원본 REVIEW_FIXES_4.0.md의 기록으로 892개 중 794 pass, 98 skipped, 0 failed/error로 정리한다. 보고서상 skipped는 emulator 조건 96건, 격리 TLS 1건, Windows IANA tzdata 1건이다. 이는 해당 시점의 로컬 기록이며 이번 세션에서 재실행하지 않았다. Emulator 기반 96건을 운영 Firebase나 실기기 검증으로 간주하지 않는다.



## 18. G0 격리 worktree 생성 완료 (2026-11-01)

사용자 요청으로 G0 2단계만 수행했다. 코드 병합, 테스트, 미커밋 파일 이관은 수행하지 않았다.

- 새 worktree: C:/Users/oswtv/Documents/Codex/thinkgrow-g0-integration-20261101
- 새 브랜치: codex/g0-integration-20261101
- 기준 HEAD: 9f3cceeed91b213a7bb729c0662fbea8d4997a06
- 새 worktree 상태: 깨끗함. integration HEAD에 있는 tracked 파일을 체크아웃했다.
- 원본 worktree는 branch codex/integrate-remote-main-20261019 및 같은 HEAD 9f3cceeed91b213a7bb729c0662fbea8d4997a06를 유지한다. 미커밋 변경은 원본에 남아 있다.
- 생성 후 원본 git status --porcelain은 76개 항목이었다. 이전 OpenCode 보고서의 75개 집계와 1개 차이가 있으므로, 이후 보존 단계에서는 현재 status를 파일별로 다시 인벤토리한다. untracked 디렉터리가 porcelain 출력에서 단일 항목으로 표시될 수 있어 항목 수를 실제 파일 수와 혼동하지 않는다.

다음 단계는 미커밋 tracked diff와 untracked 파일을 각각 보존·대조하는 것이다. 그 전에는 이 worktree에서 main merge나 충돌 해결을 시작하지 않는다.



## 19. Antigravity 정적 게임 사전 점검 검토 (2026-11-01)

Antigravity는 G0 worktree의 branch/HEAD/clean status를 재확인하고 drawer-sort와 shape-clippers의 source·manifest·index.html 차이를 읽기 전용으로 분석했다. 제품 코드 및 게임 패키지는 수정·빌드·테스트하지 않았다.

- drawer-sort는 integration의 CanvasViewport flexShrink 수정과 main의 requiredItems 완료 판정·TeacherCMS UUID 수정이 모두 필요하다. 기존 hashed JS 어느 쪽만 채택하지 말고, source를 합친 뒤 새 bundle과 index.html을 생성해 installed_modules 쪽으로 동기화한다. manifest는 두 브랜치에서 같다고 보고되었다.
- shape-clippers는 integration에서 공통 조상 이후 수정이 없고, main이 restartGeneration source와 새 bundle 경로를 추가했다. main 산출물이 수정된 source와 정확히 일치한다는 점은 별도 bundle 내용/해시 검증 전까지 확정하지 않는다.
- Antigravity 보고에 따르면 scripts/firebase_prepare.py의 STATIC_MODULES에 drawer-sort, shape-clippers, edu-road, colorful-lab 네 게임이 하드코딩되어 Firebase Hosting 패키지에 포함된다. 이는 목표인 게임 기본 설치/포함 0개와 다르다. G0 병합은 현행 baseline을 보존하는 단계로 한정하고 배포하지 않는다. G3에서 하드코딩된 기본 패키징을 제거하고 무료 마켓플레이스의 명시적 개별 선택·다운로드 경로로 전환한 뒤에만 목표를 충족한 것으로 본다.
- main의 두 index.html에 Google Fonts CDN 참조가 추가된 것으로 보고되었다. 오프라인 실행에서 외부 CDN 연결을 요구하지 않도록 폰트를 모듈 자산으로 포함하거나 로컬 대체 글꼴을 제공하고, 네트워크 차단 상태의 레이아웃을 확인한다.
- drawer-sort의 node_modules는 worktree에 없다고 보고되었다. 실제 재빌드 전에는 고정 lockfile과 확보된 Node 의존성 환경을 확인하며, 설치·빌드 산출물 갱신은 별도 승인된 구현 작업에서 수행한다.
- Antigravity가 제시한 firebase_prepare 및 test 명령은 실행 후보일 뿐이며 이번에는 실행하지 않았다. 특히 shape-clippers bundle/source 일치와 두 게임의 offline font fallback은 후속 구현 검수에서 확인한다.


## 20. G0 main 병합 및 충돌 해결 완료 (2026-11-01)

사용자 지시에 따라 격리된 G0 worktree에서 integration 기준선과 최신 main을 병합하고, 결과를 커밋했다. 원래 작업 트리의 미커밋 변경은 가져오거나 수정하지 않았다.

- worktree/branch: `C:/Users/oswtv/Documents/Codex/thinkgrow-g0-integration-20261101`, `codex/g0-integration-20261101`
- 병합 커밋: `75196d32f05b66efca38fd569b0103727f9e62dc` (`merge: integrate latest online main into G0 baseline`)
- 부모: integration `9f3cceeed91b213a7bb729c0662fbea8d4997a06`, main `32ad886e5493b6e070666cef3cc955f9f8dbbe69`
- 원본 트리의 tracked 변경 patch와 untracked 파일 42개는 `C:/Users/oswtv/Documents/Codex/g0-preserve-before-merge-20261101`에 보존했다. 병합 뒤 설계 문서만 보존 사본에도 동기화했다.

### 충돌 해결 기록

- `cloud/firestore.indexes.json`: 구조를 비교한 조사 결과에 따라 main 정의를 채택했다. main의 복합 인덱스 44개와 field override 12개를 보존했다. JSON 구문을 확인했다.
- `cloud/deployment-state.json`: main의 최신 기록을 채택했다. `cloud/DEPLOYMENT_REPORT.md`에는 main의 최신 기록과 integration의 과거 배포 이력을 함께 보존했다. 문서상의 기록을 현재 라이브 상태로 단정하지 않았고, byte 수 등 서로 다른 역사 기록도 임의로 맞추지 않았다.
- `서버/game_gateway.py`, `서버/game_runtime.py`: 기존 EduRunner 정적 게임 보호와 EduWorld token 경로를 유지하고, runtime upstream protocol 판정을 양쪽 게임에 맞게 합쳤다.
- `학생용_프로그램/essay.js`: main의 인증 UI 및 임시 미디어 상태 처리를 유지하면서 integration의 오프라인 제출 보존 흐름을 합쳤다.
- `학생용_프로그램/inquiry.js`: integration 도움말 위젯 상태와 main 결론 편집 상태를 함께 유지했다.
- `서버/installed_modules/drawer-sort`: 양쪽 source 수정(CanvasViewport 크기 처리, requiredItems 완료 판정, TeacherCMS UUID)을 통합해 재빌드하고 hashed bundle과 index 참조를 갱신했다. 빌드는 성공했다. 기존 빌드 의존성은 offline npm cache에서 설치했다.
- `서버/installed_modules/shape-clippers`: main의 source 및 산출물 경로를 반영했다. 별도 재빌드나 제품 회귀 테스트는 하지 않았다.

### 검수 범위와 후속 작업

- 충돌 파일 8개 경로를 모두 해결했다. unresolved 경로가 없고, 커밋 후 G0 worktree의 `git status`는 깨끗하다.
- `cloud/firestore.indexes.json`, `cloud/deployment-state.json` JSON 파싱, drawer-sort의 `npm run build`, 빌드 산출물의 index 참조, staged diff 공백 검사를 확인했다.
- 제품 회귀 테스트는 실행하지 않았다. 실제 Firebase/Cloud Run 확인, push, deploy도 하지 않았다. 따라서 병합은 코드 통합 기준선이지 기능 검증 또는 배포 승인이 아니다.
- 프로젝트 지침에 따라 `graphify update .`를 실행했고, 새 graph 결과와 캐시를 병합 커밋에 포함했다. Graphify가 SQL parser 부재를 경고했으나 업데이트는 완료됐다.
- G3 후속: `scripts/firebase_prepare.py`의 `STATIC_MODULES`에 있는 drawer-sort, shape-clippers, edu-road, colorful-lab 하드코딩을 제거하고, 기본 포함 0개 및 마켓플레이스의 개별 무료 설치 경로를 구현·검증한다.
- 오프라인 패키징 후속: drawer-sort 및 shape-clippers HTML의 Google Fonts CDN 의존을 제거하거나 로컬 fallback을 포함해 네트워크 차단 상태에서 확인한다.
- 원래 작업 트리의 76개 porcelain 항목은 이 병합에 자동 포함되지 않았다. G0 이후 별도 단계에서 보존 사본과 대조해 선택적으로 이관해야 한다.

## 21. G1 공통 계약·개발 도구 완료 (2026-11-01)

G0 기준 통합 커밋 75196d32f05b66efca38fd569b0103727f9e62dc에서 새 G1 브랜치를 만들고 공통 계약과 개발 도구를 추가했다. 원래 작업 폴더의 미커밋 B21·오프라인 변경은 이번 단계에 포함하지 않았다.

- G1 worktree: C:/Users/oswtv/Documents/Codex/thinkgrow-g1-contract-20261101
- G1 branch: codex/g1-game-contract-20261101
- 새 공통 계약은 packages/contracts/game-module-v2.schema.json이다. publisher/game/version의 고유 ID, host/SDK/event schema와 runtime/platform 호환 범위, 실행 모드별 검증 상태, 파일 artifact hash/크기, entrypoint, 권한, checkpoint 접근, 저장 데이터 판본, 라이선스, 가격 0원을 표현한다. manifest에 임의 shell 명령이나 호스트 파일 경로를 둘 수 없도록 strict schema와 경로 검사를 적용했다.
- packages/contracts/v1_adapter.py는 기존 v1 manifest를 변경하지 않고 감사용 legacy view로 투영한다. publishable은 항상 false이며 정적 게임의 solo/오프라인 지원을 추정하지 않는다.
- packages/contracts/release-lock.json은 G0 기준의 colorful-lab, drawer-sort, edu-road, shape-clippers 각 1.0.0 패키지 전체 digest를 고정한다. 같은 id/version의 바이트가 달라지면 검사에 실패하며, 새로운 판본 항목은 사람이 검토해 잠금 파일에 추가해야 한다.
- scripts/check_game_modules.py는 v1 기존 패키지와 v2 manifest를 검사한다. v2는 schema, 경로·ZIP 안전성, artifact 및 payload 해시, 신뢰 키의 Ed25519 package.sig, release lock을 확인한다. JSON Schema 검증 의존성 jsonschema 4.26.0은 requirements-game-tools.txt에만 고정해 제품 런타임에는 포함하지 않았다.
- packages/sdk/game-sdk.mjs는 현재 legacy SDK를 대체하지 않는 새 host bridge다. 정확한 HTTP(S) origin과 parent window에서 온 단일 MessagePort handshake를 요구하고, host-issued scope/release/run identity와 명시된 event·checkpoint 권한만 사용한다. wildcard postMessage, cookie/API key, 임의 파일·프로세스·native 권한을 제공하지 않는다.
- scripts/game_build_recipes.json에 정적 게임 4개의 저장소 소유 recipe를 등록하고 scripts/build_game_module.py가 승인된 offline npm ci와 npm run build만 호출하도록 했다. manifest 제공 명령은 실행하지 않으며 설치된 게임을 자동 덮어쓰지 않는다.

### G1 검증 결과

- drawer-sort만 npm ci --offline 후 npm run build했다. 의존성 172개 설치가 끝났고 Vite 6.4.4가 1,993개 모듈을 빌드해 index.html, JS, CSS 3개 파일을 생성했다.
- 빌드 후 --all 검사가 4개 설치 패키지를 모두 통과했다. 각 package digest는 G0 release-lock과 그대로 일치하며 다른 게임의 설치 파일도 변경되지 않았다.
- Python contract tests 10개 통과, Node SDK tests 5개 통과, v2 schema-only example 검사 통과.
- 추가 참고: TUF의 서명된 target hash 확인 원칙과 VS Code manifest의 publisher/host-engine 호환성 필드를 설계 참고로 사용했다. 전체 TUF update 역할이나 VS Code 코드를 가져오지 않았다. TUF specification: https://github.com/theupdateframework/specification/blob/master/tuf-spec.md ; VS Code manifest reference: https://github.com/Microsoft/vscode-docs/blob/main/api/references/extension-manifest.md

### 적용 범위와 다음 단계

G1은 계약과 개발 도구를 제공한다. 현재 서버 registry, installer, marketplace는 기존 v1만 실행하며 새 SDK를 게임에 연결하지 않았다. 따라서 v2 패키지를 아직 설치·게시할 수 없고, 게임별 실제 설치·배정·교사현황·업데이트 흐름은 G2 이후다. 이 단계는 push나 deploy를 수행하지 않았다.

## 22. G4 서버형 게임 런타임 격리 경계 미완료 현황 및 잔여 과제 (2026-11-01)

G4 작업은 `C:/Users/oswtv/Documents/Codex/thinkgrow-g4-boundary-20261101` (`codex/g4-server-game-runtime-boundary-20261101`)에서 진행되었으며, 조사 및 점검 결과 **현재 G4는 미완료(Incomplete)** 상태로 정리합니다.
상위 설계 문서의 "설계 초안", 오프라인 런타임의 "경계 모델(설계)", 실제 Cloud Run의 "미검증(BLOCKED)" 기준과 일치하도록 미완료 상태 및 잔여 핵심 과제를 명시합니다. 기능 플래그는 `SERVER_GAMES_ENABLED = False`로 엄격히 잠겨 있습니다.

### 22.1 확인된 사전 점검 및 모의 인터페이스 규격

1. **게임 메타데이터 및 권한 스키마 검사**:
   - `pico`, `edu-runner-3d`: `manifest.json`에 `permissions.events` 4~5종 최소 권한 선언 및 패키지 검사기 정규화 확인.
   - `alley8`, `donut`: 서버 컨테이너가 불필요한 클라이언트 정적 모듈로 분리 경계 확인.
   - `eduworld-3d`: 대용량 자산(5,400+ 파일, >50MB) 및 컨테이너 규격 부재로 현 단계 서버화 불가 사유 확정.
2. **수명주기 상태 머신 및 게이트웨이 즉시 종료 제어 엔드포인트**:
   - 단일 임대(lease, 15s TTL), 단조 증가 펜스(fence), 128KB 체크포인트 상한 인터페이스 구현.
   - Node 게이트웨이(`cloud/server_game_gateway.js`)에 회차별 웹소켓 추적(`sessionRunMap`) 및 내부 제어 엔드포인트(`POST /api/games/server-sessions/control/terminate-run`) 구비.
3. **개인정보 보호 및 공식 성적 격리 스키마**:
   - Upstream 컨테이너 전달 시 HMAC 가명(`actor-<hash>`) 변환 (`X-Classroom-Actor`).
   - 교사용 활동 내역 조회 시 raw `actor_id` 및 내부 `payload` 객체 필터링 로직 구현.
   - `gameActivityRecords` 컬렉션에 `record_type: "learning_activity"`, `is_official_grade = False` 고정 및 Firestore 백업 스코프 격리 완료.

### 22.2 G4 미완료 사유 및 남은 핵심 구현·검증 과제

1. **선택 게임의 G1 이벤트 송신 어댑터 연결 완료, 실환경 검증 잔여**:
   - edu-runner-3d 브라우저 게임과 pico 학생 화면에서 G1 SDK 이벤트 송신을 연결함. pico는 서버가 승인한 단계 완료만 학생 화면에 확인 이벤트로 전달함. Cloud Run 게이트웨이는 SDK와 host bootstrap을 세션 인증 경로로 제공하며, iframe의 로드 감시기를 먼저 설치한 뒤 게임을 연다.
   - 실제 브라우저의 opaque-origin cookie/CORS 동작, 교사 활동 화면까지의 운영 end-to-end 기록, Cloud Run 배포 후 검증은 아직 수행하지 않았다. 이 연결만으로 G4 완료로 간주하지 않는다.
2. **소켓 종료 재검증은 구현됨, 실환경 fan-out 및 워커 관리자 잔여**:
   - 게이트웨이 내부 제어 엔드포인트는 별도 비밀키 인증을 요구하고 같은 인스턴스의 회차 소켓을 즉시 닫는다. 각 활성 HTTP/WebSocket 연결도 5초마다 API에서 세션·회차 상태를 재검증하므로 다른 게이트웨이 인스턴스의 정지는 다음 재검증 때 반영된다. 이는 즉시 fan-out이 아니며 100ms 종료를 보장하지 않는다.
   - 현재 테스트는 단일 게이트웨이 프로세스의 철회 재검증과 내부 즉시 종료를 확인한다. 실제 다중 인스턴스·Cloud Run 배포와 재시작 복구는 검증하지 않았다. 회차별 Cloud Run 서버 생성·비동기 확인·정지·삭제 재시도를 구현했다(경계 문서 §6.3). 교사 화면 준비 확인과 ready 전 티켓 거절을 연결했다. 신뢰 번들 게임과 로컬 관리자의 체크포인트 복구·회차 분리는 경계 문서 §6.5에서 구현했다. 교사 업로드 비신뢰 컨테이너의 worker heartbeat/fence 및 상태 어댑터 연결은 아직 남아 있다. Scheduler 및 추가 인덱스는 실제 GCP에 적용하지 않았다.
3. **GCP 실환경 microVM 격리 미검증**:
   - 설정 사전 점검(Preflight)은 통과했으나, 실제 Cloud Build/Run 배포, 유효 IAM 역할, VPC Direct egress 방화벽 패킷 차단은 환경 정책상 미수행(`BLOCKED`) 상태임.
4. **기존 로컬 공통 관리자 확인 및 통합 전환, 설치 앱 연결 잔여**:
   - 이전 '실행 코드가 없다'는 조사는 부정확했다. 현재 저장소에 서버/game_runtime.py, game_ports.py, game_registry.py와 Windows Job Object·부모 파이프 기반 종료 처리가 이미 있었다. 이를 재사용하고 공통 Node 워커를 추가했다. 별도 설치판 저장소 및 교사 앱 패키지로의 연결은 아직 확인하지 않았다.
5. **실환경 수용 검증 미수행**:
   - 단위 테스트의 30명 부하 검사는 메모리 기반 이벤트 제출 시뮬레이션일 뿐이며, 실제 30대 단말 접속, 물리 학교 LAN, 실기기(iOS/Android) 검수는 미수행 상태임.


## 23. 사용자 결정: 게임 서버 실행·관리를 교사용 앱 하나로 통합 (2026-11-01)

교사가 게임별 서버 프로그램을 따로 켜거나 종료하지 않는다. 공통 관리자 GameRuntime → 서버/game_worker.js → 게임 프로토콜 모듈 구조를 사용한다. 온라인 번들 게임 게이트웨이도 같은 워커를 사용한다. 학급/게임 상태 격리를 위해 내부 자식 프로세스는 게임별로 둘 수 있으나 교사에게 별도 실행 프로그램으로 노출하지 않는다.

적용:
- 게임별 실행 배치 5개, 별도 8001 정적 게임 서버를 삭제했다. 사용자 진입점은 START.bat → launch.py → 교사용 앱 게임 관제실로 정리했다.
- 골목·도넛·피코·에듀런의 서버 파일은 listen하지 않는 프로토콜 모듈로 바꿨다. 에듀월드도 공통 워커의 관리형 초기화를 제공한다. 직접 실행은 안내 후 거절한다.
- 공통 워커만 루프백에서 포트를 열고, 준비 완료·시그널·부모 IPC 단절·종료 제한 시간을 관리한다. 기존 GameRuntime의 소유 프로세스 추적, 학급 권한, 상태 조회 및 Windows Job 처리를 보존한다.
- 통합 앱 시작 때 게임 3종을 무조건 켜던 동작과 학생/교사/SDK의 localhost:8001 재시도를 제거했다. 정적 게임 콘텐츠는 공통 웹 서버에서 제공한다.
- source_games/edu-runner-3d/server.js의 중복 구현을 정식 프로토콜 모듈 참조로 교체했다. Git 원본의 REST 경로·소켓 이벤트 이름이 정식 모듈에 모두 존재함을 확인했다. 기존 DB와 게임 데이터는 이동하거나 삭제하지 않았다.
- 이번 작업은 실행 경로 통합이다. 전체 게임을 신규 마켓플레이스 패키지로 옮기고 기본 게임 0개를 보장하는 설치판 출하 검증, 게임별 상태 복원 및 앱 패키징은 별도 잔여 항목이다.

최종 통합 검증: 로컬 Python 관련 65건(수명주기 15, 모듈 런타임 20, 등록부 9, 파일 정리 4, 공통 HTTP 13, 배포 소스 4), Node 관련 23건, 실제 자식 프로세스를 사용하는 루프백 용량·격리 검사 15건이 모두 통과했다. 별도의 온라인 회차 관리 경계 검사 32건도 통과했다. GCP 실환경 및 실제 학생 기기/LAN 검증은 포함하지 않는다.

## 24. 5단계 후속: 게임 진행 상태 복구와 실환경 현황 (2026-11-01)

공통 상태 훅과 로컬 SQLite 체크포인트를 연결하여 골목·도넛·피코·에듀런의 메모리 상태를 저장·복원한다. 에듀런의 기존 DB는 덮어쓰지 않는다. 다른 교사/학급·서버 버전, 손상된 저장본은 자동 복원하지 않는다. 새 관리자가 저장 권한을 인수하면 이전 관리자는 상태를 덮어쓰지 못한다.

온라인 신뢰 번들도 새 실행 회차의 이전 프로세스 재사용을 막고, 체크포인트를 run_id·서버 코드 버전별로 분리했다. 저장 확정 시 현재 방·실행 펜스를 다시 확인한다. 실제 자식 프로세스를 사용하는 복원·격리 검증은 통과했다.

gcloud 읽기 조회로 현재 API 리비전 think-grow-api-00058-976의 트래픽 100%를 확인했다. 조회 범위에서 격리 게임 서비스·게임 정리 Scheduler·thinkgrow-untrusted-game 태그 방화벽 규칙은 발견되지 않았다. 실환경 격리 검수 완료로 판단하지 않는다.

2026-11-02 후속 구현: 업로드 컨테이너 heartbeat·제어 잠금·lease/fence·상태 SDK, 복원 전 접속 차단, 55분 이후 원래 회차 재인증과 원래 계정 철회 검사를 연결했다. 로컬 체크포인트는 원본 보존형 backup/restore에 포함하며, 옛 평가 전용 백업을 복구할 때 다른 게임 저장본을 채택하지 않는다.

5단계 전체는 미완료다. G4의 엔진별 불변 이미지/Windows bundle·설치 모듈 어댑터·버전/학급별 데이터 경로와 실제 GCP 격리/복구 검수가 남았다. 별도 설치판 저장소·세 종류 앱 전체의 패키징/출하와 물리 기기/학교망은 후속 G6/G7 범위를 구분해 추적한다. Cloud Run 자체 metadata 신원이 노출될 수 있으므로 '모든 클라우드 자격 증명 접근 없음'을 약속하지 않으며 상속·자원별 IAM을 포함한 실검수가 필요하다. 게임 실행 경계 문서 §6.5–6.8과 [실검수 계획](../game-modules/g4-live-validation-plan-2026-11-02.md)을 따른다.

사용자 지시: 5단계 전체 완료 후 추가 재확인 없이 6단계 콘텐츠형 게임 전환·정답 보호·공통 기록·전체 회귀를 이어서 진행한다. 검수 미완료를 5단계 완료로 처리하지 않는다.

2026-11-02 추가 검토: 설치본이 내장 게임과 같은 ID여도 설치본 entry/포트/manifest를 우선하고 공유 플랫폼 비밀을 전달하지 않도록 수정했다. 설치 모듈 런타임 검사 21건을 포함해 관련 Python 175건·Node 32건을 통과했다. 원본 통합 worktree에 남아 있던 사용자 결정표와 GitHub 분석 근거 2개를 내용 변경 없이 이 문서 폴더에 복원했다. 엔진별 release image/Windows bundle 완성·설치판 앱 출하와 실검수는 별도로 남아 있다.


## 2026-11-02 승인 후 실제 클라우드·설치 모듈 검수 갱신

앞선 자원 미존재·미실행 기록은 당시 시점이다. 승인 후 전용 빌드/네트워크에서 실제 합성 서버를 실행해 IAM 차단·외부 연결 차단·반 분리·새 리비전 복구를 검수하고 서버와 원본을 정리했다. 30개 합성 연결을 실제 30대 기기 검수로 표현하지 않는다. Windows 독립 후보 네 개의 실제 프로세스 복구와 버전/반/digest 데이터 분리도 검수했다. 러너는 클라우드 DB 복구 누락을 수정했으며 로컬 기존 DB는 보존한다. 개별 게임 실제 이미지·후보 서명 상태·에듀월드 자원팩·기기 등 잔여 조건은 [최신 결과](../game-modules/g4-cloud-validation-results-2026-11-02.md)를 기준으로 한다. G4 전체는 미완료, 6단계는 미착수다. 운영 배포/플래그 변경은 하지 않았다.


## 2026-11-02 Firebase HTTPS 실검수 후속

격리 프로젝트 tg-g4-auth-20261102의 합성 교사/학생으로 실제 로그인, Secure/HttpOnly/SameSite=Lax 쿠키, 역할·학급 범위, Origin 차단, Firebase 철회 후 기존 API 401을 확인했다. Hosting rewrite의 쿠키 전달도 HTTP 클라이언트에서 확인했다. 게임 티켓 교환·페이지 진입, 교사 WebSocket 연결·끊김 후 재접속을 통과했다. 실제 브라우저 UI 수용 검수는 아니며 CUA는 Work 설정에서 로컬 브라우저 사용 비활성화를 보고했다.

체크포인트 업로드 응답 유실에 대비해 SHA-256 경로의 멱등 저장 및 generation 고정 재검증을 추가했다. 집중 회귀 5건 통과, 빌드 37dc62fd-e8c0-490a-bb8b-0ee1fc146e96를 전용 시험 서비스에만 반영했다. Node/Python sidecar 준비 차이로 초기 503이 관찰되어 시험 CPU 지속 할당으로 초기화했다. 이를 운영 cold-start 해결로 간주하지 않는다.

55분 초과 재인증·게이트웨이 철회·수정본 실검수·합성 자원 정리는 진행 중이다. PHASE5-STATUS-20261102.json을 따른다. phase5_complete=false, phase6_started=false. 운영 배포나 실제 학생 자료 변경은 없다.


## 2026-11-02 Phase 5 이번 검수 종료 기록

수정본 시험 리비전 g4-auth-api-00004-9l6에서 SHA-256 객체 경로의 체크포인트 포인터 생성을 확인했다. 실제 Firebase 철회 전 게임 페이지 200, 철회 후 기존 API·신규 게임 티켓·기존 게이트웨이 모두 401을 확인했고 합성 학급 소유자를 복원했다. 기존 WebSocket 연결/재접속 검수와 함께 결과를 firebase-cloud-https-final-results.json에 기록했다.

56분 대기 검사는 프로세스 시작 후 62분 이상 결과가 없어 종료했으며 판정 불가다. 이를 55분 재인증 통과로 세지 않는다. CUA 브라우저는 Work 설정에서 비활성화되어 UI 수용 검수가 남았다. 시험 중 CPU 지속 할당으로 cold-start를 우회했으므로 CPU 제한 상태의 Node/Python readiness 문제도 해결/재검증이 필요하다. Graphify update .는 출력 없이 멈춰 취소한 이력이 있어 갱신 완료로 표시하지 않는다.

합성 Firebase Auth/Firestore/Cloud Run/GCS/이미지를 포함한 전용 프로젝트 tg-g4-auth-20261102 삭제를 요청했다. 이는 프로젝트 삭제 대기 상태의 논리적 정리이며 최종 물리 삭제 완료를 뜻하지 않는다. 운영 프로젝트와 실제 학생 자료는 변경하지 않았다. phase5_complete=false, phase6_started=false를 유지한다.


## 2026-11-02 Phase 5 완료 판정 — 사용자 검수 범위 변경 반영

사용자가 실제 브라우저 수용 검수와 55분 이후 재인증 검수를 Phase 5 필수 항목에서 제외했다. 두 항목은 미검증 상태를 보존하며 통과로 바꾸지 않는다. 기존 학교 LAN·물리 기기 검수 제외 결정도 유지한다. 이 변경은 검수 범위의 조정이며 인증·철회·재인증 기능을 제거하거나 완화하지 않는다.

Cloud Run 초기 503 원인은 Node 게이트웨이가 Python API보다 먼저 외부 포트를 열어 TCP startup probe를 통과하던 순서였다. games_runtime.js는 이제 Python /health 200을 확인한 뒤 외부 포트를 연다. 최대 180초의 준비 대기와 자식 프로세스 종료·기동 실패 처리를 적용했다. API 미준비 중 포트 차단·시간 초과와 기존 실제 게임 프로세스 통합 회귀를 포함한 Node 4건이 통과했다.

전용 격리 프로젝트 tg-g4-cold-20261102에서 실제 수정 게이트웨이와 8초 지연 합성 API로 검수했다. CPU throttling=true·min instances=0 상태에서 리비전 g4-cold-start-00002-hxx의 인스턴스 시작 04:32:17.851919Z 이후 TCP startup probe가 04:32:27.188651Z에 성공했고 HTTPS 요청 3건 모두 200이었다. 이는 실제 Python/Firebase 전체 cold-start 재실행이 아닌 게이트웨이 준비 순서의 실환경 검증이다. 최초 합성 실행 파일의 CRLF shebang 실패와 LF 수정 이력도 보존한다. 결과는 cold-start-readiness-results.json에 기록했다.

시험 프로젝트 삭제 상태 DELETE_REQUESTED 확인. 운영 API 배포는 하지 않았다. Graphify update .는 실행했으나 출력 없이 멈춰 취소했으므로 그래프 갱신 완료는 주장하지 않는다. 사용자 지정 검수 범위의 남은 조건이 해소되어 phase5_complete=true, phase6_started=false로 갱신했다. Phase 6는 안티그래비티 인계 대상으로 유지한다.

## 2026-11-02 6단계 완료 — 문항형 게임(question-quiz, class-goal) G1 v2 계약 모듈화

사용자의 지시에 따라 Phase 5 게이트 제외 항목을 반영한 후, 6단계 문항형 게임 모듈화 작업을 진행하여 완료했다.

1. **G1 v2 패키지 및 계약 규격 완결**:
   - `question-quiz` 및 `class-goal`을 G1 v2 스키마(`schema_version: "2.0.0"`)로 패키징.
   - DPAPI Ed25519 서명 키(`thinkgrow-content-game-2026-11-02`)로 서명 생성 및 검증 통과.
   - `artifacts/game-modules/thinkgrow/question-quiz/1.0.0` 및 `artifacts/game-modules/thinkgrow/class-goal/1.0.0` 빌드 완료 및 `packages/contracts/release-lock.json`에 락 등록.
2. **0 기본 번들 게임 원칙 준수**:
   - 앱 코어에 기본 번들링하지 않고 `is_builtin: False`로 관리.
   - 미설치 상태 실행 시 `404` / `MODULE_NOT_INSTALLED` 차단.
   - `APPROVED_CATALOG`에서 1-클릭 무료 설치, 버전 롤백, 데이터 보존 제거(`keep_data=True`) 지원.
3. **정답 및 루브릭 비밀 보호**:
   - 클라이언트 패키지(`client.zip`)에 정답/루브릭 키 0 노출.
   - 학생용 문항 투영 시 정답 키 박탈 및 연결형 문항의 고유 좌우 ID 암호학적 난수화.
   - 서버 신뢰 경계 내부에서만 자동 채점 수행 및 `official_grade: False` 강제 유지.
4. **멱등적 답안 기록, 점수 단조 증가, 3회 재도전 상한**:
   - 중복 `request_id` 제출 시 멱등 재생, 충돌 시 `409` 거부, 최대 3회 재도전 제한 적용.
5. **실시간 교사 관제 및 학급 공동 목표 협동 달성**:
   - `teacher_session` 실시간 관제 및 목표 도달 시 자동 완료 전환.
6. **오프라인 로컬 호스트 실행 및 온라인 클라우드 기록 동기화**:
   - 교사 PC 오프라인 실행 및 SQLite 저장, `game_content_export_records` -> `/api/games/content-sync` (`sync_records`) 연계 완료.
7. **테스트 검증**:
   - `tests/test_phase6_content_game_modularization.py` 7개 전 항목 통과 (OK).


## 2026-11-02 Phase 6 완료 상태 동기화

사용자 확인에 따라 Phase 6까지 완료된 상태를 기계 판독 상태 파일에 반영했다. question-quiz와 class-goal의 G1 v2 서명 후보, 공통 기록·정답 보호·로컬 호스트/동기화 구현 근거는 앞선 본 문서의 Phase 6 완료 보고를 따른다. 이번 재확인에서는 두 게임 모듈 계약·서명 검사와 Phase 6 전용 테스트 7건 및 검증 테스트 8건을 다시 실행해 모두 통과했다. 종합 보고서가 기록한 더 넓은 회귀 검사는 이번 재확인에서 전부 재실행하지 않았으며, 온라인 운영 배포·기기 검수 완료를 뜻하지 않는다. `PHASE5-STATUS-20261102.json`의 `phase6_started`를 true로 정리하고 `phase6_complete=true`를 추가했다. 상세 기계 판독 결과는 `PHASE6-STATUS-20261102.json`에 기록했다.


## 2026-11-02 Phase 6 추가 회귀 확인

사용자가 Phase 6 완료 여부를 확인해달라고 요청하여 문항형 전용 7건, 보안·수명주기 검증 8건에 더해 콘텐츠 8건, 로컬 콘텐츠 5건, 실행 상태 8건, EduWorld 카탈로그 1건, 모듈 런타임 23건, 설치기 15건, 매니페스트 15건, 등록부 9건을 다시 실행했다. 합계 84건 모두 통과했다. `scripts/check_game_modules.py --all --json`은 설치된 레거시 모듈 4개를 release lock과 대조해 valid=true를 반환했고, Phase 6 후보 두 개는 각각 별도 계약·서명 검사를 통과했다. Phase 6 상태 파일에 세부 결과를 기록했다.
