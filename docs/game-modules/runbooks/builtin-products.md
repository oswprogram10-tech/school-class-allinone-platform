# 기본 게임 6개를 플랫폼 제품으로 돌리기 실행 절차서 (GAME-T4, GAME-T5)

기본 게임 6개(`drawer-sort`, `shape-clippers`, `edu-road`, `colorful-lab`, `fraction_blitz`, `word_match`)를 게임 저장소의 패키지(`tg-drawer-sort`, `tg-shape-clippers`, `tg-edu-road`, `tg-colorful-lab`, `tg-fraction-blitz`, `tg-word-match`)로 돌리는 절차입니다. 관련 계획은 `docs/game-modules/game-platform-plan-2026-11-15.md` 7장, 카드는 `docs/game-modules/tasks/GAME-T4.md`와 `GAME-T5.md`입니다.

**GAME-T5부터 복사본(`/play/<4개>/**`, `/games/**`)과 옛 쿠키 SDK가 없습니다. 기본 게임 6개는 제품으로만 돕니다.** 게시자가 없거나 제품이 없거나 승인된 버전이 없으면 그 게임은 "준비 중"이라 열 수 없습니다(`BUILTIN_PRODUCT_UNAVAILABLE`, "기본 게임을 준비 중입니다. 잠시 뒤 다시 시도해 주세요.").

- 아래 `<프로젝트 id>`는 실제 Firebase 프로젝트 id로 바꿔 쓰세요. 이 문서에는 실제 id를 적지 않습니다.
- 스크립트는 **사용자가 직접** 실행합니다. 에이전트나 자동 작업이 실제 프로젝트에 돌리지 않습니다.
- **T5 코드를 배포하기 전에** 제품 6개가 모두 "제품 사용"인지 확인합니다(아래 "T5 배포 전 확인"). T5 이후에는 제품이 없는 게임을 열 수 없습니다.

## 어떻게 고르는가

- 게시자는 Firestore 문서 `gamePlatform/builtinProducts`의 `owner_id`(교사 계정 id)입니다. 앱 API로는 쓰지 않고 `scripts/builtin_products.py`로만 씁니다(Firestore 규칙이 클라이언트 접근을 모두 막습니다).
- 게임별 제품은 `게시자 + 위 제품 이름`으로 정해집니다. 다른 교사가 같은 이름의 게임을 올려도 쓰이지 않습니다.
- 게시자의 그 제품에 **승인된 최신 버전**이 있으면 그 게임은 제품으로 돕니다(입장권 → 콘텐츠 → 게임 사이트 sandbox → SDK 결과).
- 방을 열 때 그 순간의 승인 최신 버전이 방에 고정됩니다. 방이 열려 있는 동안 설정을 바꾸거나 새 버전을 승인해도 그 방은 고정된 버전으로 계속 돕니다. T5 이전에 복사본으로 열어 고정 버전이 없는 방은 T5부터 학생 입장·입장권·결과가 `GAME_ROOM_REOPEN_REQUIRED`("이 방은 이전 방식으로 열렸습니다. 선생님이 게임을 닫고 다시 열어 주세요.")로 막힙니다. 교사의 방 닫기는 그대로 됩니다.

## 순서

1. 게임 저장소에서 패키지를 만듭니다: `npm run package -- --all`.
2. 플랫폼 게시자로 쓸 교사 계정으로 zip 6개를 제출합니다(공개 여부는 비공개로 충분).
   - 제출 화면: 교사 화면 → "마켓플레이스(문항·게임 검색·공유)" → "게임 관제실"(`/cloud-games.html`) → "교사 제작 게임 제출". 정적 ZIP, 비공개로 하나씩 올립니다.
3. 관리자가 관리 콘솔 "게임 검토" 탭에서 승인합니다.
   - 검토자는 `games.review` 권한이 있는 관리 콘솔 관리자이며, **게시자 교사 계정과 다른 Firebase 계정**이어야 합니다(같으면 본인 제출로 거부됩니다).
   - 관리 콘솔은 첫 화면에서 학교·가입 요청 목록을 함께 불러오므로, 검토 전용 관리자에게도 지금은 `schools.read`, `join_requests.read`가 필요합니다.
   - 게시자 교사 id는 Firestore `(default)` 데이터베이스의 `gameSubmissions` 문서 `owner_id`에서 확인합니다(`source_module_id`로 필터).
4. 상태를 확인합니다. 6개 모두 승인 버전이 보여야 합니다.
   - 운영 프로젝트에 붙으려면 **운영 모드 설정 세 개**가 모두 필요합니다. `THINKGROW_ENV`가 없으면 에뮬레이터 모드로 시작해 "Local execution requires a demo- project"로 멈춥니다. PowerShell 창을 새로 열 때마다 다시 설정합니다.
   - 운영 모드는 Google 기본 인증 정보(ADC)로 Firestore에 붙습니다. 이 컴퓨터에서 처음이면 `gcloud auth application-default login`을 먼저 한 번 실행합니다.
   ```powershell
   $env:THINKGROW_ENV = "cloud"
   $env:GCLOUD_PROJECT = "<프로젝트 id>"
   $env:THINKGROW_PUBLIC_ORIGIN = "https://<프로젝트 id>.web.app"
   python -B scripts/builtin_products.py --status
   ```
   - 게시자를 정하기 전에는 `owner_id`가 비어 있어 6개 모두 "준비 중(실행 불가)"으로 나옵니다. 게시자로 쓸 계정의 제품이 올라갔는지만 확인하려면 5번의 `--set-owner`를 먼저 하고 6번처럼 확인합니다.
5. 게시자를 정합니다. 계정 id는 `teachers` 문서 id(앱 안의 교사 id)입니다. 교사가 아니거나 비활성이면 거부됩니다. 쓰기 전에 현재 값과 바뀔 값이 출력됩니다.
   ```powershell
   python -B scripts/builtin_products.py --set-owner <교사 계정 id> --project-confirm <프로젝트 id>
   ```
   - `--project-confirm` 값이 `GCLOUD_PROJECT`와 다르면 아무것도 쓰지 않고 종료 코드 2로 끝납니다.
6. 4번을 다시 실행해 6개가 "제품 사용"인지 확인합니다. 그 다음 학급에서 게임 하나를 열고 학생 화면이 게임 사이트에서 뜨는지 봅니다.
7. 문제가 있으면 **이전 승인 버전으로 되돌립니다.** 복사본이 없으므로 `--clear-owner`는 되돌림이 아닙니다.
   - 문제가 있는 새 버전을 관리 콘솔 "게임 검토"에서 **회수**하면, 새로 여는 방은 그 이전 승인 버전으로 열립니다(이전 승인 버전이 하나도 없으면 열 수 없습니다). 이미 그 버전으로 열린 방은 `GAME_REVOKED`로 막힙니다.
   - `python -B scripts/builtin_products.py --clear-owner --project-confirm <프로젝트 id>`는 **기본 게임 6개를 모두 중지**합니다(실행 불가, 경고가 출력됩니다). 새로 여는 방과 교사 미리보기·입장권이 `BUILTIN_PRODUCT_UNAVAILABLE`로 막히고, 이미 제품 버전으로 열린 방만 닫을 때까지 돕니다. 점검 때 게임을 잠시 막으려는 경우에만 씁니다.

## T5 배포 전 확인

1. `python -B scripts/builtin_products.py --status`에서 6개가 모두 "제품 사용"이어야 합니다. "준비 중(실행 불가)"이 하나라도 있으면 배포하지 않습니다.
2. 배포하면 복사본으로 열려 있던 방은 학생이 들어갈 수 없게 됩니다. 수업 시간이 아닐 때 배포하고, 배포 뒤 교사가 열려 있던 게임을 닫고 다시 열도록 안내합니다.
3. 배포 뒤 앱 사이트의 `/play/drawer-sort/index.html`, `/games/fraction_blitz/index.html`, `/game_sdk.js`가 404인지 확인합니다.

## 알아 둘 것

- **게임 사이트 주소**가 아직 자리표시자(`game-origin-site.md` 참고)라면, 제품 콘텐츠는 별도 사이트가 아니라 앱 출처에서 강한 CSP로 뜹니다. 게임은 동작하지만 사이트 분리 효과는 사이트를 설정한 뒤부터입니다.
- **버전 갱신**: 같은 게시자 계정으로 새 버전을 제출하고 관리자가 승인하면 됩니다. 새로 여는 방부터 새 버전이 쓰입니다.
- **회수**: 방이 고정한 버전을 회수하면 그 게임의 열려 있는 방은 `GAME_REVOKED`로 막힙니다. 새로 여는 방은 그다음 승인 버전으로 열리고, 승인 버전이 하나도 없으면 `BUILTIN_PRODUCT_UNAVAILABLE`로 열 수 없습니다.
- 제품으로 도는 `fraction_blitz`, `word_match`는 점수가 SDK 결과(교사 "SDK 결과" 화면)로 기록됩니다. 옛 "미니게임 점수" 화면과 서버 경로(`mini-session`/`mini-score`/`mini-scores`)는 T5에서 지웠습니다.
- 제품으로 받는 콘텐츠의 다운로드 용량은 교사의 하루 다운로드 한도에 합산하지 않습니다.
- 복사본 삭제와 S0의 "T 알려진 구멍" 닫기는 T5에서 했습니다(`tests/test_game_sandbox_policy.py`에 알려진 구멍이 더 이상 없습니다). LAN(설치판) 앱의 원본 폴더는 지우지 않았습니다.

## 엔진 게임 은퇴 스위치 (GAME-V4a)

서버에서 도는 엔진 게임 5개(`alley8`, `donut`, `pico`, `edu-runner-3d`, `eduworld-3d`)는 마켓의 서버형 제품(`tg-alley8`, `tg-donut`, `tg-pico`, `tg-edu-runner-3d`, `tg-eduworld-3d`)이 준비되면 **한 게임씩** 엔진 길을 닫을 수 있습니다(`server-games-separation-plan-2026-11-20.md` 3-1절). 스위치는 같은 문서 `gamePlatform/builtinProducts`의 `retired_engines` 필드(게임 id 배열)입니다. `owner_id` 등 다른 필드는 바뀌지 않고, `--set-owner`·`--clear-owner`도 이 필드를 지우지 않습니다. 문서에 이 필드가 없거나 비어 있거나 이상한 값이면 은퇴한 게임이 없는 것이라 동작은 전과 같습니다.

명령은 위 `--status`와 같은 환경 설정(`THINKGROW_ENV` 등)에서 사용자가 직접 실행합니다.

- 상태 보기(읽기만): `python -B scripts/builtin_products.py --status` (`--json`도 됨). 제품 6개 표 아래에 엔진 5개가 "엔진으로 실행 중" 또는 "은퇴함(마켓에서 설치)"으로 한 줄씩 나옵니다.
- 은퇴시키기: `python -B scripts/builtin_products.py --retire-engine <게임 id> --project-confirm <프로젝트 id>`. 5개 밖의 id는 거부(종료 코드 2). 이미 은퇴한 게임이면 아무것도 쓰지 않고 그렇게 알려 줍니다. 실행하면 "이 게임의 마켓 제품(`tg-<id>`)이 승인·배포되어 있는지 확인했습니까?" 경고가 나옵니다. 스크립트가 강제하지는 않으니 사람이 확인합니다.
- 되돌리기: `python -B scripts/builtin_products.py --restore-engine <게임 id> --project-confirm <프로젝트 id>`. 엔진 길이 바로 다시 열립니다(캐시 없이 요청마다 문서를 읽습니다).

### 은퇴시키기 전에 확인할 것

1. 마켓 제품 `tg-<id>`가 승인되어 있고 서버형 게임으로 배포되어 있는지(관리 콘솔 "게임 검토"). 없으면 교사가 설치할 게임이 없어 그 게임을 쓸 수 없게 됩니다.
2. 교사에게 안내했는지: 은퇴 뒤에는 "게임 관제실의 기본 게임 목록"과 마켓의 기본 게임 줄에서 빠지고, 마켓에서 서버형 제품을 설치해야 방을 열 수 있습니다.
3. 수업 중인 열린 방이 없는 시간에 하는 것이 좋습니다(아래 "열려 있던 방").
4. 저장된 엔진 데이터(`engineStates`, `engines/`)는 이 스위치가 건드리지 않습니다. 옮기는 일은 GAME-V14입니다.

### 은퇴 뒤 화면과 동작

- 교사: 게임 관제실의 기본 게임 목록과 방 열기 대상, 마켓의 기본 게임 줄(`builtin-<id>`)에서 그 게임이 사라집니다. 이미 열린 방이 있을 때만 그 게임이 목록에 "진행 중"으로 남아 `방 닫기`를 쓸 수 있고, "교사용 게임 화면 열기"·"학급 방 다시 열기" 대신 마켓 안내 문구가 나옵니다.
- 새 방 열기와 기본 게임 담기: 409 `ENGINE_GAME_RETIRED`("이 게임은 마켓에서 설치해 쓰도록 바뀌었습니다. 마켓에서 설치한 뒤 방을 다시 열어 주세요.").
- 열려 있던 엔진 방: 입장권 발급과 엔진 쪽 확인(`authorize`·`lease`)이 같은 409로 거부됩니다. 이미 연결된 학생은 엔진 게이트웨이의 기존 재확인에서 끊깁니다. 교사가 방을 닫는 것은 그대로 됩니다. 학생 쪽 게임 목록에서는 바로 빠집니다.
- 마켓에서 설치한 같은 게임(`tg-donut` 등, 다른 id)은 은퇴와 상관없이 목록에 있고 방도 열립니다. 브라우저형 6개와 `owner_id`는 바뀌지 않습니다.
- 알아 둘 것: 요청마다 `gamePlatform/builtinProducts`를 한 번 읽습니다(기본 게임 목록·학생 참여 목록·방 열기·엔진 입장 확인). 읽기가 실패하면 은퇴로 보지도 않고 숨기지도 않고 오류로 올라갑니다(기존 기본 제품 읽기와 같음).
