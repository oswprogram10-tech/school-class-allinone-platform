# GAME-P1 — 게임 제품·버전과 공유 산출물 (교사별 파일 복사 없애기)

관련 계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 4장(단계 P). 진행 순서 4번.
완료 기준(계획): "업로드→검사→검토→승인→실행이 새 구조로 동작, 교사별 복사본 없음".

이번 카드는 **서버 쪽 핵심(P1)** 이다. 아래는 다음 카드(P2)로 넘긴다.
- 기존 데이터 이전 실행
- 옛 경로 제거
- 교사 화면의 버전 선택 UI

## 지금 상태 (코드로 확인함, main 0b9b8177 기준)

**정적 게임의 흐름**
1. 제출: `submit_game_package`가 제출 하나마다 `gameSubmissions/{sub-…}` 문서를 만든다. zip은 `game-submissions/{id}/{package_hash}/package.zip`에 둔다.
   - 상태는 `pending_review → approved | rejected → revoked`.
   - 검사 결과는 `scan_report.upload`(GAME-M)에 남는다.
2. 승인: `approve_submission`이 다시 검사한 결과를 `scan_report.review`에 남긴다. 공개 제출이면 `_publish_approved_game_share`가 `gameShares` 스냅샷 zip을 따로 만든다.
3. 설치: 교사가 설치할 때마다 zip을 **풀어 교사별로 복사**한다. `install_module`이 `_stage_package_bytes`로 파일을 `game-modules/{install_id}/versions/{version}/{package_hash}/…`에 쓴다. 설치 경로는 세 가지다.
   - 제출자 본인: `install_submission`
   - 다른 교사: `install_game_share`
   - 교사가 직접 올린 zip: `install_module`(제출 없음)
4. 실행: 방·콘텐츠 입장권·결과는 모두 `gameModules/{install_id}`의 id를 게임 id로 쓴다. 콘텐츠는 `serve_module_content`가 `_module_storage_prefix(module_doc)`로 찾는다.

**구멍**
- `revoke_submission`은 제출 상태와 `gameShares`만 바꾼다. 이미 설치된 교사별 복사본은 계속 실행된다.
  - `_moderation_block`은 공유가 신고 처리(`withdrawn_reason == "moderated_report"`)된 경우만 막는다.
- 같은 게임의 새 버전을 올려도, 이미 설치한 교사는 다시 설치해야만 받는다.

## 범위 밖 (건드리지 말 것)
- 서버형 게임(`runtime_type == "server"`), 엔진 게임, `BUILTIN_GAMES`, `/play/**`·`/games/**` Hosting 복사본
- 교사가 직접 올린 zip을 제출 없이 설치하는 경로(`install_module` 직접 경로)
  - 그 교사 한 명만 쓰는 사본이라 이번에는 그대로 둔다. 응답에 `legacy_private: true` 표시만 더한다.
- 제출 없이 만들어진 기존 공유(`gameShares`에 `source_submission_id` 없음): 설치는 옛 복사 방식 그대로 둔다(P2에서 정리).
- `학생용_프로그램/`, `서버/`, `cloud/firebase.json`, 게임 출처 분리(S1)
- 기존 Storage 파일 삭제: 옛 파일은 지우지 않는다.

## 구현 결정

### 1. 데이터 모델 (Firestore, 새 컬렉션 2개)

**`gameProducts/{product_id}`**
- `product_id = "prd-" + sha256(owner_id + "\0" + source_module_id).hexdigest()[:32]`
  - 같은 교사가 같은 manifest id로 다시 제출하면 같은 제품이 된다.
- 필드:
  - `id`, `owner_id`, `source_module_id`, `title`, `category`
  - `latest_version`: 가장 최근에 승인되고 회수되지 않은 버전 문자열, 없으면 `None`
  - `latest_version_id`: 같은 버전의 문서 id
  - `status`: `"active"`
  - `created_at`, `updated_at`

**`gameVersions/{product_id}__{version}`**
- 버전 문서는 **불변**이다. 아래 필드 중 `status`·`approval`·`revoked_*`·`scan_report.review`·`artifact_*`만 바뀐다.
- 필드:
  - `id`, `product_id`, `version`
  - `submission_id`: 이 버전을 만든 `gameSubmissions` id
  - `package_hash`, `content_hash`, `entry_file`, `manifest`(제출 문서의 `manifest_summary` 그대로)
  - `file_count`, `unpacked_bytes`, `scan_report`
  - `status`: `"in_review" | "approved" | "rejected" | "revoked"`
  - `artifact_prefix`: 승인 전 `None`
  - `artifact_files`: 쓴 파일 수
  - `approval`, `revoked_at`, `revoke_reason`, `created_at`, `updated_at`
- 상태 이름 대응:

  | 계획의 상태 | 이번 구현 |
  |---|---|
  | `uploaded`·`scanning` | 문서에 남기지 않는다. 검사는 제출 요청 안에서 동기로 끝나므로, 검사를 통과한 버전만 `in_review`로 생긴다. |
  | `in_review` | 제출의 `pending_review`와 같다. |

  이 차이를 카드 결과 보고에 적는다.
- **같은 버전 문자열 재제출**
  - 같은 제품에 같은 `version` 문서가 이미 있고 `package_hash`가 다르면, `submit_game_package`가 409 `GAME_VERSION_EXISTS`("이미 있는 버전입니다. manifest의 version을 올려 주세요.")를 낸다. 검사 전에 확인한다.
  - 해시가 같으면 기존 제출을 그대로 돌려준다(멱등).
  - 예외: 기존 버전이 `rejected`이면 같은 버전 문자열로 다시 낼 수 있다. 이때 버전 문서를 새 제출로 덮어쓰고 상태를 `in_review`로 되돌린다.
- **`gameSubmissions`는 그대로 둔다.** 검토 대기열과 기존 API·화면이 계속 쓴다. 제출 문서에 `product_id`, `version_id` 두 필드만 더한다.
  - 상태를 바꾸는 모든 곳(제출·승인·거절·철회)에서 버전 문서 상태를 **같은 트랜잭션 안에서** 함께 바꾼다.
  - 기존 `_mark_approved` 같은 트랜잭션 함수에 `transaction.update(version_ref, …)`를 더하면 된다.

### 2. 공유 산출물 (Storage)
- 경로: `game-artifacts/{product_id}/{version}/{content_hash}/` + zip 안의 상대 경로
- **쓰는 시점은 승인뿐**이다. `approve_submission`이 다음 순서로 처리한다.
  1. 검사를 다시 하고(이미 있음),
  2. 승인 트랜잭션 **전에** zip을 풀어 산출물을 쓴다.
     - 파일 이름 검사·풀기는 `_stage_package_bytes`의 규칙을 그대로 쓴다. 공통 부분을 `_extract_package_files(source_bytes, entry_file) -> [(path, bytes, content_type)]`로 뽑아 두 곳이 같이 쓴다.
     - 각 객체를 `if_generation_match=0`으로 만든다. 이미 있으면 내용 해시를 비교해 같을 때만 통과(재시도 안전)하고, 다르면 503 `ARTIFACT_WRITE_FAILED`.
  3. 트랜잭션 안에서 버전을 `approved`로 바꾸고 `artifact_prefix`를 기록한다.
  4. 제품의 `latest_version`을 이 버전으로 바꾼다. 승인 시각이 가장 늦은 것이 최신이다.
- 산출물 쓰기에 실패하면 승인하지 않는다(제출은 `pending_review` 그대로). 이미 쓴 객체는 지우지 않는다(불변 경로라 다음 시도에 재사용).
- 저장 용량 할당(`_enforce_game_storage_quota`)은 **제품 소유자에게 한 번만** 센다. 포인터 설치는 할당에 넣지 않는다.

### 3. 설치 = 포인터 (교사별 파일 복사 없음)
`install_submission`과 `install_game_share`(공유 문서에 `source_submission_id`가 있을 때)는 파일을 복사하지 않는다. 대신 `gameModules/{install_id}` 문서만 만든다. `install_id`는 지금 규칙(`_install_id` / `_shared_install_id`)을 그대로 써서 방·결과 id가 바뀌지 않게 한다.

```
storage_layout: "product-pointer-v1"
product_ref: {product_id, follow: "latest" | "pinned", pinned_version: str|None}
version: <지금 해석된 버전>          # 화면 표시용
package_hash / content_hash: 그 버전 값
status: "installed", owner_id, name, entry_file, shared_from(공유 설치일 때 지금처럼)
```

- 새 설치의 기본값은 `follow: "latest"`다.
- `install_module`은 손대지 않는다. 다만 문서를 쓰는 부분이 `assessment_override` 경로에서 포인터를 만들도록 갈라야 한다. 함수가 너무 길어지면 `_install_pointer(actor, install_id, product, version_doc, extra_fields, guard_ref, guard_ok)`로 따로 뺀다.
- **이미 같은 `install_id`에 옛 복사본이 있을 때(재설치)**
  - 지금처럼 방이 멈춰 있는지 확인한다(`_require_module_stopped`).
  - 문서를 포인터로 바꾸고 옛 버전 정보를 `previous_version`에 남긴다. 옛 파일은 지우지 않는다.

### 4. 버전 해석과 즉시 회수
새 모듈 수준 도우미 `_resolve_pointer(db, module_doc, tx=None) -> version_doc` 하나로 모은다.
- `follow == "latest"`: 제품의 `latest_version_id` 문서를 읽는다.
- `pinned`: `gameVersions/{product_id}__{pinned_version}`을 읽는다.
- 버전 문서가 없거나 `status != "approved"`이면 403 `GAME_REVOKED`(메시지는 `GAME_REVOKED_MESSAGE`).
- 제품에 `latest_version`이 없으면 403 `GAME_REVOKED`.

이 도우미를 아래 네 곳에서 부른다. 포인터가 아닌 문서는 지금 동작 그대로다.
1. `_moderation_block`: 포인터 문서면 `_resolve_pointer`가 실패할 때 True. 기존 공유 신고 확인도 그대로 유지한다. 이 함수를 이미 부르는 곳(방 시작·입장·방 상태·콘텐츠 제공·상태 목록)이 모두 따라온다.
2. `start_game`: 방을 열 때 해석한 `version_id`와 `artifact_prefix`를 방 문서에 `content_version: {version_id, artifact_prefix}`로 적는다.
   - 진행 중에 최신 버전이 바뀌어도 그 방은 같은 버전을 쓴다.
   - 방을 다시 열면 새로 해석한다.
3. `issue_content_grant`:
   - 학생 입장권에는 방의 `content_version`을 복사한다.
   - 교사 미리보기 입장권은 그 시점에 해석한 값을 쓴다.
4. `serve_module_content`:
   - 포인터 모듈이면 입장권의 `content_version.artifact_prefix`로 파일을 찾는다.
   - **매 요청마다** 그 `version_id` 문서가 아직 `approved`인지 확인한다(읽기 1회). 아니면 403 `GAME_REVOKED`.
   - 다운로드 사용량은 지금처럼 모듈 `owner_id`(설치한 교사)에게 센다.

**회수(`revoke_submission`)**
- 같은 트랜잭션에서 버전 상태를 `revoked`로 바꾼다.
- 그 버전이 제품의 최신이었으면, 남은 `approved` 버전 중 승인 시각이 가장 늦은 것으로 `latest_version`을 바꾼다. 없으면 `None`.
  - 트랜잭션 안에서 쿼리가 어려우면 트랜잭션 뒤에 다시 계산한다. 그 사이에 실행되는 일은 매 요청 상태 확인이 막는다.
- 결과적으로:
  - `latest`를 따르는 교사는 이전 승인 버전으로 자동으로 내려간다. 이전 버전이 없으면 막힌다.
  - 이 버전에 고정한 교사는 막힌다.
  - 진행 중인 학생은 다음 파일 요청에서 끊긴다.
  - GAME-STOP 실행 화면은 다음 방 상태 확인에서 `GAME_REVOKED`로 "검토 결과 이 게임의 사용이 중단되었습니다."를 띄운다.

### 5. 버전 고정 API
`POST /api/games/{id}/version`, 본문은 `{"follow": "latest"}` 또는 `{"pin": "<version>"}`.
- 교사 본인 모듈만 바꿀 수 있고, 포인터가 아니면 409 `NOT_PRODUCT_POINTER`.
- 고정할 버전은 같은 제품의 `approved` 버전이어야 한다. 아니면 404 `VERSION_NOT_FOUND`.
- 방이 열려 있으면 409. `_require_module_stopped`를 그대로 쓴다.
- `rollback_module`은 포인터 모듈에서 409 `USE_VERSION_PIN`을 낸다(옛 복사본 롤백은 그대로).
- 읽기용 `GET /api/games/{id}/versions`는 그 제품의 `approved` 버전 목록을 준다(`version`, `approved_at`, `file_count`). 이 응답에 검사 결과·제출자 정보는 넣지 않는다.
- `cloud/game_routes.py`에 두 경로를 추가한다. 로그인·CSRF 처리는 같은 파일의 기존 POST·GET 라우트를 따른다.

### 6. 이전 스크립트 (만들기만, 실행은 P2)
`scripts/migrate_game_products.py`
- 기본값은 **dry-run**이다. `--apply`가 있을 때만 쓴다. 에뮬레이터 또는 `GCLOUD_PROJECT`가 명시된 경우에만 동작한다.
- 하는 일:
  1. `approved`·`revoked` 제출마다 제품·버전 문서와 산출물을 만든다(위 2번과 같은 함수 재사용).
  2. `submission_id`가 있거나 `shared_from.share_id`의 공유에 `source_submission_id`가 있는 `gameModules` 문서를 포인터로 바꾼다. 이때 `follow: "pinned"`로 **지금 설치된 버전에 고정**해서, 이전 때문에 교사 화면의 버전이 몰래 바뀌지 않게 한다.
- 출력은 바꿀 문서 수, 건너뛸 문서와 이유 목록이다. 여러 번 실행해도 같은 결과여야 한다.
- 학생 이름·답안 같은 개인 자료는 읽지도 출력하지도 않는다.

### 7. 화면
- 이번에는 새 UI를 만들지 않는다.
- 교사 게임 목록 응답(`get_status`)의 포인터 모듈에 `version`, `follow`, `pinned_version`을 넣어 둔다. 화면에서 보이게 하는 일은 P2에서 한다.

## 테스트
새 파일 `tests/test_game_products.py`. 가짜 Firestore 단위 테스트와 에뮬레이터 통합 테스트를 둔다. 에뮬레이터 클래스는 `FIRESTORE_EMULATOR_HOST`가 없으면 건너뛴다(기존 파일들과 같은 방식).

**단위 테스트**
1. `product_id`가 결정적이고 소유자·모듈 id가 다르면 달라진다.
2. 같은 버전·다른 해시 → 409 `GAME_VERSION_EXISTS`(검사 도구는 호출되지 않음). 같은 해시 → 같은 제출. `rejected` 버전은 재제출 가능.
3. 승인
   - 산출물 경로가 `game-artifacts/{pid}/{ver}/{content_hash}/`로 생긴다.
   - 버전 `approved`, 제품 `latest_version` 갱신.
   - 산출물 쓰기 실패를 흉내 내면 제출이 `pending_review`로 남는다.
4. 두 교사가 같은 공유를 설치 → `game-modules/` 아래 새 객체 0개, `gameModules` 문서 2개(포인터).
5. 버전 1.0.0 승인 → 설치(`latest`) → 1.1.0 승인 → 설치 문서는 그대로인데 해석 결과는 1.1.0. 열린 방은 1.0.0 유지, 다시 열면 1.1.0.
6. 1.1.0 회수 → `latest` 설치는 1.0.0으로 해석. 1.1.0 고정 설치는 `GAME_REVOKED`. 진행 중 입장권으로 1.1.0 파일 요청 → 403.
7. 유일한 승인 버전 회수 → 모든 포인터 설치가 방 시작·콘텐츠·방 상태에서 `GAME_REVOKED`.
8. 버전 고정 API
   - 남의 모듈 403
   - 포인터 아님 409
   - 없는 버전 404
   - 방 열림 409
   - 정상 고정·해제
9. `rollback_module`을 포인터에 쓰면 409 `USE_VERSION_PIN`. 옛 복사본 롤백은 기존 테스트 그대로 통과.
10. `/versions` 응답에 `scan_report`·`owner_id`·제출 id가 없다.
11. 이전 스크립트
    - dry-run은 아무것도 쓰지 않는다.
    - `--apply`를 두 번 실행해도 결과가 같다.
    - 옮긴 설치는 `pinned`로 지금 버전에 고정된다.

**에뮬레이터 통합 테스트(실제 라우트)**
- 제출 → 검토자 승인 → 다른 교사 공유 설치 → 방 시작 → 학생 입장권 → 콘텐츠 200 → 회수 → 같은 입장권 콘텐츠 403, `room-status` 403 `GAME_REVOKED`
- 검사 도구는 기존 테스트처럼 `THINKGROW_GAME_SCAN_MODE`를 끄거나 대역을 쓴다.

**기존 테스트(모두 통과해야 함)**
- `test_firebase_game_sharing`, `test_game_room_stop`, `test_game_scanning`, `test_game_visibility_integration`, `test_game_content`, `test_review_game_regressions`, `test_firebase_completion`, `test_game_sandbox_policy`
- 이 중 설치 결과의 Storage 경로를 고정한 단언이 있으면, **동작이 바뀐 것이 맞는지 확인하고** 고친 이유를 커밋 메시지에 적는다.

## 환경 주의
- 테스트 실행은 `python -B -m unittest discover -s tests -p <파일>.py`로 한다(이 PC에 다른 `tests` 패키지가 있음).
- 에뮬레이터 환경 변수:
  `THINKGROW_ENV=emulator GCLOUD_PROJECT=demo-think-grow FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 FIREBASE_STORAGE_EMULATOR_HOST=127.0.0.1:9199 STORAGE_EMULATOR_HOST=http://127.0.0.1:9199 PYTHONUTF8=1`
- `firestore.indexes.json`에 새 복합 색인이 필요하면 추가한다. 예: `gameVersions`의 `product_id` + `status` + `approval.approved_at`.
- 새 파일이 배포 이미지에 들어가야 하면 `.dockerignore`와 `scripts/firebase_deploy.py`의 `SOURCE_FILES`에 추가한다(GAME-M 때와 같음). 이전 스크립트는 이미지에 넣지 않는다.

## 완료 조건
- 위 테스트 전부 통과
- 공유 게임을 여러 교사가 설치해도 `game-modules/` 아래 새 파일이 생기지 않음
- 버전 회수가 진행 중인 실행까지 다음 요청에서 막음
- 커밋 작성자: `oswprogram10-tech` / `252700324+oswprogram10-tech@users.noreply.github.com`. 푸시·병합·브랜치 전환은 하지 않음.
