# 기본 게임 6개를 플랫폼 제품으로 돌리기 실행 절차서 (GAME-T4)

기본 게임 6개(`drawer-sort`, `shape-clippers`, `edu-road`, `colorful-lab`, `fraction_blitz`, `word_match`)를 게임 저장소의 패키지(`tg-drawer-sort`, `tg-shape-clippers`, `tg-edu-road`, `tg-colorful-lab`, `tg-fraction-blitz`, `tg-word-match`)로 돌리는 절차입니다. 관련 계획은 `docs/game-modules/game-platform-plan-2026-11-15.md` 7장, 카드는 `docs/game-modules/tasks/GAME-T4.md`입니다.

- 아래 `<프로젝트 id>`는 실제 Firebase 프로젝트 id로 바꿔 쓰세요. 이 문서에는 실제 id를 적지 않습니다.
- 스크립트는 **사용자가 직접** 실행합니다. 에이전트나 자동 작업이 실제 프로젝트에 돌리지 않습니다.
- 코드가 먼저 배포되어 있어야 합니다. **제품을 올리기 전에 배포해도 아무것도 바뀌지 않습니다.** 게시자를 정하지 않았거나, 제품이 없거나, 승인된 버전이 없는 게임은 지금처럼 복사본(`/play/**`, `/games/**`)으로 돕니다.

## 어떻게 고르는가

- 게시자는 Firestore 문서 `gamePlatform/builtinProducts`의 `owner_id`(교사 계정 id)입니다. 앱 API로는 쓰지 않고 `scripts/builtin_products.py`로만 씁니다(Firestore 규칙이 클라이언트 접근을 모두 막습니다).
- 게임별 제품은 `게시자 + 위 제품 이름`으로 정해집니다. 다른 교사가 같은 이름의 게임을 올려도 쓰이지 않습니다.
- 게시자의 그 제품에 **승인된 최신 버전**이 있으면 그 게임은 제품으로 돕니다(입장권 → 콘텐츠 → 게임 사이트 sandbox → SDK 결과).
- 방을 열 때 그 순간의 승인 최신 버전이 방에 고정됩니다. 방이 열려 있는 동안 설정을 바꾸거나 새 버전을 승인해도 그 방은 고정된 버전으로 계속 돕니다. 방에 고정 버전이 없으면(복사본으로 연 방) 끝까지 복사본으로 돕니다.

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
   - 게시자를 정하기 전에는 `owner_id`가 비어 있어 6개 모두 "복사본 사용"으로 나옵니다. 이 단계에서는 게시자로 쓸 계정의 제품이 올라갔는지만 확인하려면 5번의 `--set-owner`를 먼저 하고 6번처럼 확인한 뒤, 이상하면 7번으로 되돌립니다.
5. 게시자를 정합니다. 계정 id는 `teachers` 문서 id(앱 안의 교사 id)입니다. 교사가 아니거나 비활성이면 거부됩니다. 쓰기 전에 현재 값과 바뀔 값이 출력됩니다.
   ```powershell
   python -B scripts/builtin_products.py --set-owner <교사 계정 id> --project-confirm <프로젝트 id>
   ```
   - `--project-confirm` 값이 `GCLOUD_PROJECT`와 다르면 아무것도 쓰지 않고 종료 코드 2로 끝납니다.
6. 4번을 다시 실행해 6개가 "제품 사용"인지 확인합니다. 그 다음 학급에서 게임 하나를 열고 학생 화면이 게임 사이트에서 뜨는지 봅니다.
7. 문제가 있으면 즉시 복사본으로 돌아갑니다.
   ```powershell
   python -B scripts/builtin_products.py --clear-owner --project-confirm <프로젝트 id>
   ```
   - 새로 여는 방부터 복사본입니다. 이미 제품 버전으로 열린 방은 연 때의 방식을 유지하다가 닫을 때까지 돕니다(회수되면 막힙니다).

## 알아 둘 것

- **게임 사이트 주소**가 아직 자리표시자(`game-origin-site.md` 참고)라면, 제품 콘텐츠는 별도 사이트가 아니라 앱 출처에서 강한 CSP로 뜹니다. 게임은 동작하지만 사이트 분리 효과는 사이트를 설정한 뒤부터입니다.
- **버전 갱신**: 같은 게시자 계정으로 새 버전을 제출하고 관리자가 승인하면 됩니다. 새로 여는 방부터 새 버전이 쓰입니다.
- **회수**: 방이 고정한 버전을 회수하면 그 게임의 열려 있는 방은 `GAME_REVOKED`로 막힙니다(복사본으로 되돌아가지 않습니다). 새로 여는 방은 그다음 승인 버전으로 열리고, 승인 버전이 하나도 없으면 복사본으로 열립니다.
- 제품으로 도는 `fraction_blitz`, `word_match`는 점수가 SDK 결과(교사 "SDK 결과" 화면)로 기록됩니다. 옛 "미니게임 점수" 화면은 복사본으로 연 방에서만 값이 쌓입니다. 두 화면과 복사본의 정리는 T5에서 합니다.
- 제품으로 받는 콘텐츠의 다운로드 용량은 교사의 하루 다운로드 한도에 합산하지 않습니다.
- 복사본 삭제와 S0의 "T 알려진 구멍" 닫기는 T4에서 하지 않습니다. 제품 6개를 운영에 올린 뒤 T5에서 합니다.
