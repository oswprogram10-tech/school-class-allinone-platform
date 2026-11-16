# GAME-P2 — 교사 화면 버전 선택, 이전 안전장치, 실행 절차서

관련 계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 4장(단계 P). 앞 카드: `docs/game-modules/tasks/GAME-P1.md`.

P1은 서버 쪽 핵심(제품·버전·공유 산출물·포인터 설치·버전 고정 API·이전 스크립트)을 만들었다. 이번 카드는 아래 세 가지를 한다.
1. 교사 화면에서 버전을 보고 고를 수 있게 한다.
2. 이전 스크립트에 되돌리기와 보고 항목을 더해, 실제 데이터에 돌려도 안전하게 만든다.
3. 사용자가 실제 데이터에 이전을 돌릴 때 따를 실행 절차서를 쓴다.

**옛 경로 제거는 이번에 하지 않는다.** 사용자가 배포하고 실제 데이터에 이전을 돌린 뒤 따로 한다(나중 카드 P3). 이번 카드는 실제 데이터를 건드리지 않는다.

## 지금 상태 (P1 브랜치 기준, 코드로 확인함)
- `GET /api/games/{id}/versions` → `{module_id, follow, pinned_version, versions:[{version, approved_at, file_count}]}`
  - 포인터 설치에만 동작한다. 아니면 `_owned_pointer_module`이 오류를 낸다.
- `POST /api/games/{id}/version`, 본문 `{"follow":"latest"}` 또는 `{"pin":"1.2.0"}`
  - 방이 열려 있으면 409.
  - 승인되지 않은 버전이면 404 `VERSION_NOT_FOUND`.
- `GET /api/games/status`의 게임 항목
  - 포인터 설치이면 `follow`, `pinned_version`이 있다.
  - `version`은 지금 실제로 실행되는 버전이다(`_resolve_pointer` 결과).
  - 포인터에서는 `has_rollback`이 항상 false다.
- 교사 화면 `cloud/site/cloud-games.js`의 설치 목록(약 333~345행)은 다음을 보여 준다.
  - "상태 · 버전"
  - 이전 버전 복원 버튼(`has_rollback`일 때)
  - 내 설치본 제거 버튼
  - 버전 선택 기능은 없다.
- `scripts/migrate_game_products.py`는 `--apply`일 때 `gameModules` 문서를 포인터로 **덮어쓴다**.
  - `storage_prefix`, `package_bytes`를 지운다.
  - 되돌리는 방법이 없다.

## 범위 밖 (건드리지 말 것)
- 옛 복사 설치 경로(`install_module` 직접 경로, 제출 없는 공유의 복사 설치)의 제거나 동작 변경
- 서버형 게임, 엔진 게임, `BUILTIN_GAMES`, `/play/**`·`/games/**`
- 게임 출처 분리(S1), 셸 샌드박스(S2), CSP(S3), SDK(R)
- `cloud/firebase.json`, `학생용_프로그램/`, `서버/`
- Storage의 옛 파일 삭제
- 실제 Firebase 프로젝트에 이전 스크립트 실행 (사용자가 직접 한다)

## 구현 결정

### 1. 교사 화면: 버전 보기·고르기 (`cloud/site/cloud-games.js`, 필요하면 `cloud-games.css`)
설치 목록 카드(`installedGrid`)를 바꾼다. 아래는 포인터 설치(`game.follow`가 `'latest'` 또는 `'pinned'`)일 때만 적용한다.

- 상태 줄 아래에 한 줄을 더한다.
  - `follow==='latest'`: "최신 승인 버전을 따라갑니다 · 지금 버전 X"
  - `follow==='pinned'`: "버전 X에 고정되어 있습니다"
- 버튼 "버전 관리"를 더한다. 누르면 그 카드 안에 버전 패널을 연다(다시 누르면 닫힘).
  - 패널을 열 때 `GET /api/games/{id}/versions`를 부른다. 기존 `api`/`call` 도우미 중 GET에 맞는 것을 쓴다.
  - 라디오 목록을 보여 준다.
    - 첫 줄: "항상 최신 승인 버전 (권장)"
    - 다음 줄들: 각 승인 버전 "버전 X · 승인 날짜(`fmtDate`) · 파일 N개"
  - 지금 상태에 맞는 항목을 미리 고른다.
  - "적용" 버튼을 누르면 `POST /api/games/{id}/version`에 `{"follow":"latest"}` 또는 `{"pin": version}`을 보낸다.
    - 성공하면 `refreshStatus()`를 부르고 `note('버전 설정을 바꿨습니다.')`를 띄운다.
    - 409(방이 열려 있음)이면 서버 메시지를 그대로 보여 준다. 기존 `call` 오류 처리를 따른다.
  - 승인 버전이 0개이면 "선택할 수 있는 승인 버전이 없습니다."를 보여 주고, 적용 버튼은 만들지 않는다.
- 포인터 설치에서 `module_status==='revoked'`이면 다음과 같이 한다.
  - 문구: "이 버전은 검토 결과 사용이 중단되었습니다. 다른 승인 버전을 고르거나 최신 버전 따라가기를 선택해 주세요."
  - "버전 관리" 버튼은 그대로 둔다(다른 버전으로 옮길 수 있게).
- 공유받은 포인터 설치이면 기존 문구 "독립 설치본으로 저장되어 있습니다"가 틀린 말이 된다. 바꿔 쓴다.
  - 새 문구: "공유 받은 게임입니다. 승인된 공용 파일을 함께 씁니다."
  - 포인터가 아닌 옛 설치는 지금 문구를 그대로 둔다.
- `legacy_private`(제출 없이 직접 올린 사본)인 경우, 카드에 "예전 방식 설치본(내 계정 전용 사본)" 한 줄을 더한다.
  - `get_status`에 이 값이 없으면 서버에서 넣는다. 아래 2번 참고.
- DOM은 `node()`/`action()`·`textContent`로만 만든다. `innerHTML` 금지. 서버 값은 모두 텍스트로만 넣는다.
- 버튼·라디오는 키보드로 쓸 수 있어야 한다.
  - 라디오는 `<label>` 안에 `<input type=radio name=...>`을 둔다.
  - 이름은 카드마다 달라야 한다(`'ver-'+game.id`).
- 화면 폭 360px에서도 줄바꿈되며 가로 스크롤이 생기지 않아야 한다.

### 2. 서버 응답 보강 (`cloud/game_service.py` `get_status`)
- 설치 항목에 `"legacy_private": True`를 넣는다. 조건은 둘 다 맞을 때다.
  - 설치 문서에 `legacy_private`가 있거나, 포인터가 아니고 `submission_id`가 없으며 `shared_from`도 없다.
  - `runtime_type`이 static이다.
  - 다른 경우에는 키를 넣지 않는다.
- 포인터 설치 항목에 `"latest_version"`(제품의 최신 승인 버전 문자열, 없으면 None)을 더한다.
  - 화면에서 고정된 교사에게 "새 버전 X가 있습니다" 한 줄을 보여 주는 데 쓴다(1번에 추가).
  - 값은 `_pointer_cached`를 거친 제품 문서의 `latest_version_id`로 버전 문서 상태를 읽어 얻는다. 이미 있는 `_version_state`를 쓴다. 새 Firestore 읽기는 캐시를 거친다.
  - 승인 상태가 아니면 None.

### 3. 이전 스크립트 안전장치 (`scripts/migrate_game_products.py`)
- **되돌리기 정보 저장**: `--apply`로 포인터를 쓸 때, 지워지는 옛 필드를 포인터 문서의 `legacy_copy` 맵에 보관한다.
  - 대상 필드: `storage_layout`, `storage_prefix`, `package_bytes`, `package_hash`, `version`, `entry_file`, `endpoints`
  - 없던 필드는 넣지 않는다.
  - 옛 Storage 파일은 그대로 있으므로 이 정보만으로 되돌릴 수 있다.
- **`--revert` 모드**: `migrated_from_layout`이 있는 포인터 문서만 대상으로 한다.
  - `legacy_copy` 필드를 다시 펴서 옛 문서 모양으로 되돌린다.
  - 지우는 필드: `product_ref`, `migrated_from_layout`, `migrated_at`, `legacy_copy`. `storage_layout`은 옛 값으로 되돌린다.
  - `legacy_copy`가 없는 문서는 되돌리지 않고 `skipped`에 `no_legacy_copy`로 남긴다.
  - 기본은 dry-run이다. `--revert --apply`일 때만 쓴다.
  - 제품·버전·산출물 문서는 되돌리지 않는다. 보고서에 "남겨 둠"으로 적는다. 다시 이전할 때 재사용된다.
  - 끝나면 `gs._clear_pointer_cache()`를 부른다.
- **보고 항목 추가**
  - `shares.legacy_without_submission`: `gameShares` 중 `source_submission_id`가 없는 문서 수와 id 목록. 이 공유에서 설치한 교사 수는 이번에 세지 않는다.
  - `modules.legacy_private`: 제출 없이 직접 올린 정적 설치 수.
  - id와 개수만 낸다. 학생·교사 이름은 넣지 않는다.
- **실행 대상 확인 강화**: `GCLOUD_PROJECT`로 실제 프로젝트에 쓸 때(`--apply`이고 `FIRESTORE_EMULATOR_HOST`가 없을 때)는 `--project-confirm <프로젝트 id>`가 `GCLOUD_PROJECT`와 같아야 한다.
  - 다르거나 없으면 쓰지 않고 종료 코드 2를 낸다.
  - dry-run에는 필요 없다.
- `--apply`와 `--revert`를 함께 주는 것은 허용한다(되돌리기 실행). 다른 조합 규칙은 argparse로 분명히 한다.

### 4. 실행 절차서 (새 파일 `docs/game-modules/runbooks/game-products-migration.md`)
사용자가 실제 프로젝트에서 그대로 따라 할 수 있게 한국어로 쓴다. 넣을 것:
1. 전제: P1·P2가 들어간 서버가 Cloud Run에 배포되어 있어야 한다. 배포 전에 이전하면 옛 서버가 포인터 문서를 못 읽는다.
2. 백업: 이전 직전에 기존 백업 기능으로 전체 백업을 만든다. 실제 화면·명령 이름은 저장소에서 확인해 적는다.
3. dry-run 명령과, 출력에서 확인할 것(바뀔 수, 건너뛸 이유별 수, 예전 방식 공유 수)
4. `--apply --project-confirm` 명령
5. 확인
   - 교사 화면의 버전 표시
   - 학생 실행 1회
   - 방 열기·닫기
6. 문제 시 되돌리기: `--revert` dry-run → `--revert --apply --project-confirm`
7. 하지 말 것
   - 옛 Storage 파일 삭제(P3 전까지)
   - 이전 중 게임 업로드·승인
8. 명령마다 개인 정보가 출력되지 않음을 적는다.

명령 예시에 실제 프로젝트 id를 쓰지 말고 `<프로젝트 id>`로 둔다.

## 테스트
- `tests/test_game_products.py`에 추가한다(가짜 Firestore 단위 테스트, 그리고 에뮬레이터가 있을 때 통합 테스트).
  1. `--apply` 뒤 포인터 문서에 `legacy_copy`가 옛 필드 그대로 있다.
  2. `--revert`(dry-run)는 아무것도 쓰지 않고 되돌릴 수를 낸다.
  3. `--revert --apply` 뒤 문서가 이전 전 문서와 같다. 비교할 때 `migrated_*`, `product_ref`, `legacy_copy` 키는 없어야 한다.
     - 되돌린 설치가 옛 경로로 콘텐츠를 다시 낸다(에뮬레이터 테스트, `serve_module_content`).
  4. `legacy_copy` 없는 포인터(설치 때 처음부터 포인터)는 `--revert`에서 건너뛴다.
  5. 실제 프로젝트 쓰기에 `--project-confirm`이 없거나 다르면 종료 코드 2이고 아무것도 쓰지 않는다. `main()`을 환경변수와 함께 직접 부른다. Firestore 클라이언트는 만들기 전에 막혀야 한다.
  6. 보고서에 `shares.legacy_without_submission`, `modules.legacy_private`가 맞게 나온다.
  7. `get_status`
     - 포인터 항목에 `latest_version`이 있다.
     - 직접 올린 정적 설치에 `legacy_private: True`가 있다.
     - 제출 기반 옛 설치에는 그 키가 없다.
- `tests/test_firebase_game_sharing_ui.js`(또는 cloud-games 화면 계약을 보는 기존 파일)에 정적 계약을 더한다.
  - `cloud-games.js`가 `/version`·`/versions`를 부른다.
  - `innerHTML`을 새로 쓰지 않는다.
  - 라디오 이름이 게임마다 다르다.
- 브라우저 확인: `tests/run_firebase_preview.js`의 교사 설치 목록 확인 부분에 가짜 포인터 게임 하나를 더한다.
  - 상태 응답에 `follow:'pinned'`, `pinned_version:'1.0.0'`, `latest_version:'1.1.0'`을 넣는다.
  - 순서: 버전 관리 열기 → 목록 2개 → "항상 최신" 선택 → 적용
  - 확인할 것: `POST .../version` 본문이 `{"follow":"latest"}`이다. 360px 폭에서 `document.documentElement.scrollWidth <= innerWidth`이다.
  - 백엔드는 다른 부분처럼 `page.route`로 가짜로 둔다.

## 완료 조건
- 위 테스트가 모두 통과한다.
  - 기존 `test_game_products.py`, `test_firebase_backup_modules.py`, `test_firebase_game_sharing.py`, `test_firebase_game_submissions.py`, `test_game_room_stop.py`
  - R07(`node --test tests/test_game_security.js …`), F05(`node --test tests/test_firebase_cloud_ui.js tests/test_firebase_game_sharing_ui.js tests/test_firebase_minigame_sdk.js`), `tests/run_firebase_preview.js`
- 실행 절차서가 저장소의 실제 명령·화면 이름과 맞다.

## 작업 규칙
- 작업 폴더 `D:\ThinkGrow-Work\thinkgrow-school-apply-GAME-P2-sonnet`, 브랜치 `task/GAME-P2-sonnet` (P1 브랜치에서 갈라짐).
- 테스트 실행
  - `PYTHONUTF8=1 python -B -m unittest discover -s tests -p <파일>.py`
  - 에뮬레이터 테스트는 `npx --no-install firebase emulators:exec --config cloud/firebase.json --project demo-think-grow --only auth,firestore,storage --non-interactive "<명령>"`
  - `run_firebase_preview.js`는 먼저 `python -B scripts/firebase_prepare.py`로 `dist/firebase/hosting`을 만든다.
- 커밋 작성자: `oswprogram10-tech` / `252700324+oswprogram10-tech@users.noreply.github.com`. 푸시·병합·브랜치 전환은 하지 않음.
