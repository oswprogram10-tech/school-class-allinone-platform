# SGASYNC — 서버형 게임 빌드·배포를 기다리지 않게 바꾸기 (2026-11-28)

## 배경 (운영에서 확인한 사실)
- 2026-11-28 01:41 UTC 에듀런 3D 제출(`sub-srv-76ddea47…`)에서 "제한된 환경에서 컨테이너 빌드 실행"을 눌렀다.
- Cloud Build `61b047e7-…`는 전용 풀에서 **성공**했다(약 2분 12초, 이미지 해시 기록됨).
- 그런데 API는 제출을 `build_failed`(`SERVER_GAME_CLOUD_ERROR`)로 기록했다. 원인은 `ServerGameCloudClient.wait()`가 빌드 생성 응답의 `operations/build/<project>/<b64>` 이름을 전역 주소 `GET /v1/operations/...`로 물은 것이다. 지역 빌드는 이 주소에서 **404**가 난다. 지역 작업 주소(`/v1/projects/p/locations/r/operations/...`)도 400이다. 되는 주소는 `GET /v1/projects/{p}/locations/{r}/builds/{build_id}` 하나다. `cloud/converter_cloud.py`의 `wait_build`가 이미 같은 방식으로 고쳐져 있다.
- 오류가 `dispatch_server_game_route` 밖으로 그대로 새서 요청 스레드가 죽었다. 그래서 앞단 프록시(`cloud/games_runtime.js` 150줄)가 "서비스를 준비 중입니다."만 돌려줬다. 서버형 게임 경로는 `dispatch_game_route`의 try/except보다 먼저 return해서 오류 처리가 없다.
- 화면 요청은 Firebase Hosting 재작성(`firebase.production.json` `/api/**` → `think-grow-api`)을 거치고, 이 길은 **60초에 끊긴다**. 빌드는 2분이 넘게 걸리고 Cloud Run 서비스 생성도 60초 가까이 걸릴 수 있다. 그래서 한 요청 안에서 끝날 때까지 기다리는 방식으로는 고칠 수 없다.

## 목표
1. 빌드: "빌드 실행"은 Cloud Build를 **시작만** 하고 바로 응답한다. 화면이 몇 초마다 상태를 물어 끝나면 `built` 또는 `build_failed`로 바뀐다.
2. 배포(검토자의 "격리된 Cloud Run 샌드박스에 배포"): 같은 방식으로 시작과 확인을 나눈다.
3. 서버형 게임 요청의 모든 오류가 실제 문구와 코드로 화면에 나온다.
4. `build_failed` 제출은 검토자가 **다시 빌드**할 수 있다(지금 막힌 에듀런 3D 제출을 다시 쓸 수 있게).

## 구현 결정

### A. `cloud/server_game_service.py` — 빌드
- `build_submission(actor, id, payload)`
  - 맨 앞에 `self._require_teacher(actor)`를 둔다(actor가 None이면 403. 지금은 AttributeError).
  - 허용 상태: `pending_build` 또는 `build_failed`. 그 밖은 지금처럼 409 `SUBMISSION_NOT_PENDING_BUILD`(문구: "빌드 대기 또는 빌드 실패 상태의 제출물만 빌드할 수 있습니다.").
  - 격리 확인(`BUILD_ISOLATION_VERIFIED`)과 `cloud_client` 확인은 지금과 같다.
  - `prepare_build(...)` → `POST .../builds` 다음에 **기다리지 않는다**.
    - 응답의 `metadata.build.id`를 꺼내 `^[a-f0-9-]{36}$`로 검사한다. 없으면 `cleanup_build_context` 후 502 `BUILD_ID_MISSING`.
    - 문서 업데이트:
      ```
      status: "building", updated_at,
      build_operation: <op name>,
      build_job: {build_id, image_tag, dockerfile, started_at,
                  context_object: <context blob name>, context_generation: <int>}
      ```
      `build` 필드는 `{"builder": "isolated-sandbox-builder", "started_at": ..., "success": None}`로 둔다(이전 실패 기록을 덮어씀).
    - 감사 기록 `server_game_build_started`(build_id만, dockerfile 빼고).
    - 반환은 `_submission_view(..., reviewer_view=True, detail=True)`.
  - `prepare_build`나 POST가 예외를 내면 지금처럼 `build_failed`로 기록하고 IdentityError를 낸다. POST가 실패했으면 컨텍스트를 지운다.
- 새 `check_build(actor, id)` — POST `<id>/build-status`
  - 교사 확인 → 검토자 확인(`_require_reviewer`) → 상태가 `building`이 아니면 **그냥 현재 view를 반환**한다(오류 아님: 화면이 늦게 물어도 괜찮게).
  - `GET /v1/projects/{p}/locations/{r}/builds/{build_id}`를 **한 번만** 부른다(반복 없음).
    - `status`가 `STATUS_UNKNOWN`, `PENDING`, `QUEUED`, `WORKING`이면 그대로 둔다. 반환 view에 `build_progress: <status>`를 넣는다.
    - `SUCCESS`면 `verified_image(result, image_tag)`로 다이제스트를 얻고, 지금 성공 때와 같은 `build` 기록을 만들어 `built`로 바꾼다. 기록 필드는 builder, built_at, engine, entrypoint, dockerfile, build_artifact_digest, success True, isolation_verified True, operation을 쓰고, `build_id`를 추가한다. `build_job`은 지운다(`firestore.DELETE_FIELD` 또는 `None`. 테스트 가짜 DB가 받는 쪽을 쓴다). 감사 `server_game_build_success`.
    - 그 밖의 상태(FAILURE, INTERNAL_ERROR, TIMEOUT, CANCELLED, EXPIRED)나 `verified_image` 실패는 `status: build_failed`로 바꾼다. 기록은 `build: {success False, error_code: "BUILD_NOT_SUCCESSFUL" 또는 verified_image의 code, cloud_status: <status>}`이다. 감사 `server_game_build_failed`. **예외를 내지 않고** view를 반환한다.
    - 끝난 경우(성공·실패 모두)에만 빌드 컨텍스트를 지운다. `self.build_bucket.blob(context_object)`에 `if_generation_match=context_generation`으로 지우고, 실패해도 무시한다(기존 `cleanup_build_context`의 dict 모양 `{"blob":..., "generation":...}`을 만들어 넘겨도 된다).
    - 빌드 조회 자체가 Cloud API 오류(IdentityError 502/404)면 상태를 바꾸지 않고 그 오류를 낸다(일시 오류일 수 있음).
- 큐 목록(840줄 근처 `list_pending_submissions`)의 상태 목록에 `building`, `build_failed`, `deploying`, `deploy_failed`를 넣는다.

### B. `cloud/server_game_service.py` — 배포
- `_deploy_runtime(doc, owner_id, progress_ref=None, wait=True)`
  - `wait=True`(기본)는 지금과 같다. `install_server_game`이 이대로 쓴다. 이 경로는 이번에 바꾸지 않는다.
  - `wait=False`일 때 서비스가 없으면 생성 POST만 하고 `{"pending": True, "operation": <name>, "service_name": ...}`를 반환한다. 서비스가 이미 있으면 지금처럼 확인·IAM까지 하고 완료 기록을 반환한다.
- `deploy_submission`
  - 허용 상태: `approved` 또는 `deploy_failed`.
  - `_deploy_runtime(..., wait=False)`를 부른다.
    - pending이면 `status: deploying`, `deployment_operation`, `deploy_started_at`을 저장하고 view를 반환한다.
    - 완료면 지금과 같은 마무리를 한다(deployed + 공개 제출이면 마켓 게시 + 감사). 이 마무리는 `_finish_deploy(actor, snap, doc, record)` 같은 공통 함수로 빼서 확인 경로와 같이 쓴다.
- 새 `check_deploy(actor, id)` — POST `<id>/deploy-status`
  - 교사·검토자 확인. 상태가 `deploying`이 아니면 현재 view를 반환한다.
  - `self.cloud_client.request("run.googleapis.com", "/v2/" + deployment_operation)`을 한 번 부른다.
    - `done`이 아니면 그대로 두고 view를 반환한다(`deploy_progress: "running"`).
    - `done`이고 `error`가 있으면 `status: deploy_failed`, `deployment_error: {code: "SERVER_GAME_OPERATION_FAILED"}`를 기록하고 view를 반환한다.
    - `done`이면 `_deploy_runtime(doc, owner, wait=False)`를 다시 부른다(이제 서비스가 있어 확인·IAM 경로로 간다). 성공하면 `_finish_deploy`로 마무리하고, 확인에서 IdentityError가 나면 `deploy_failed`와 그 code를 기록한 뒤 view를 반환한다.
- 운영자 확인(`_require_reviewer`)과 `SERVER_GAMES_ENABLED` 확인은 시작과 확인 모두에서 한다.

### C. `cloud/server_game_routes.py`
- 함수 본문 전체(액터 추출 뒤부터)를 `try: ... except Exception as error: handler.identity_error(error); return True`로 감싼다.
- POST 5단 경로에 `build-status` → `svc.check_build`, `deploy-status` → `svc.check_deploy`를 넣는다.

### D. `cloud/server_game_cloud.py`
- `wait()`는 그대로 둔다(Run v2 작업에 쓰임). 빌드에서는 더 이상 부르지 않는다. 다음 사람이 빌드에 다시 쓰지 않게 `wait()` docstring에 "Cloud Build 지역 빌드 작업에는 쓰지 말 것(전역 operations 주소가 404). builds/{id}를 조회할 것" 한 줄을 넣는다.

### E. `cloud/site/cloud-games.js` (교사 화면, 디자인 바꾸지 말 것 — 문구와 동작만)
- `submissionStatusBadge`에 서버형 `build_failed` → `{text:'빌드 실패', state:'build_failed'}`, `deploying` → `{text:'배포 진행 중', state:'pending_deploy'}`를 넣는다. 기존 `building`은 `'빌드 대기·진행'` 그대로 둔다.
- 상세 화면(`openSubmissionDetail`)
  - 검토자이고 `pending_build` 또는 `build_failed`이면 버튼을 보인다. 버튼 문구는 `pending_build`면 그대로, `build_failed`면 "빌드 다시 실행"이다. `build_failed`일 때는 `item.build?.error_code`를 "지난 빌드 실패 사유: …"로 한 줄 보인다.
  - 빌드 버튼은 `/build`를 부른 뒤 `note('빌드를 시작했습니다. 보통 2~3분 걸립니다. 이 화면에서 자동으로 확인합니다.')`를 띄우고 상세를 다시 연다. `'격리 빌드가 성공적으로 완료되었습니다.'`는 여기서 띄우지 않는다.
  - 검토자이고 `building`이면 "격리 샌드박스에서 빌드 중입니다(Cloud Build 상태: …)."를 보이고, 5초 뒤 `POST /build-status`를 부른다.
    - 응답 상태가 바뀌었으면 목록과 상세를 새로 고친다. `built`면 note "격리 빌드가 완료되었습니다.", `build_failed`면 note "빌드가 실패했습니다."를 띄운다.
    - 그대로면 다시 5초 뒤에 묻는다.
  - 배포도 같다. `deploying`이면 "격리 Cloud Run 서비스를 만드는 중입니다."를 보이고 `POST /deploy-status`를 5초 간격으로 묻는다. `deploy_failed`이면 버튼 "배포 다시 실행"과 실패 코드를 보인다.
  - 타이머는 모듈 변수 하나(`submissionPollTimer`)로 둔다. `openSubmissionDetail`을 새로 부르거나 다른 화면으로 가면 `clearTimeout`한다.
    - 확인 요청이 오류를 내면 note로 오류 문구를 보이고 폴링을 멈춘다.
    - 25분이 지나도 끝나지 않으면 멈추고 "확인 시간이 지났습니다. 새로 고침해 주세요."를 보인다.
  - 소유자(검토자 아님)는 상태 문구만 보고 폴링하지 않는다.

## 테스트 (`tests/test_server_game_pipeline.py` 중심)
- `MockCloudClient`를 실제 모양에 맞춘다.
  - cloudbuild POST 응답에 `"metadata": {"build": {"id": "<36자 uuid>"}}`를 넣는다.
  - `GET .../builds/<id>`는 `self.build_status`와 images를 돌려준다(지금 `wait`가 돌려주는 모양).
  - 빌드 진행 중을 흉내 내는 값(`self.build_sequence = ["WORKING", "SUCCESS"]` 같은 것)을 둔다.
  - run v2 작업 GET(`/v2/projects/.../operations/...`)은 `{"done": True}` 또는 설정값을 돌려준다.
  - 이제 빌드는 `wait`를 부르면 안 되므로, cloudbuild로 `wait`가 불리면 테스트가 실패하게 한다.
- 기존 테스트가 `build_submission` 직후 `built`를 기대하는 곳은 `build_submission` 뒤에 `check_build`를 부르게 고친다(작은 헬퍼 `self.build_and_finish(id)`). 배포도 같다. 기존 검사의 의미(격리 설정, 레시피, IAM, 서비스 이름 등)는 그대로 유지한다.
- 새 테스트
  1. 빌드 시작 직후 상태가 `building`이고 `build_job.build_id`가 저장되며, 컨텍스트가 아직 버킷에 남아 있다.
  2. WORKING이면 check_build 뒤에도 `building`이다. SUCCESS면 `built`가 되고 다이제스트가 기록되며 컨텍스트가 지워진다.
  3. FAILURE면 `build_failed`이고, 예외 없이 view가 반환된다.
  4. `build_failed`에서 다시 build_submission을 하면 새 빌드가 시작된다(POST가 한 번 더).
  5. 다른 교사(검토자 아님)는 check_build가 403이다. 소유자 본인도 build가 403이다(기존).
  6. 빌드 생성 응답에 build id가 없으면 `BUILD_ID_MISSING`이고 컨텍스트가 지워진다.
  7. 배포: deploy_submission 직후 `deploying` → check_deploy(done) 뒤 `deployed`이고 IAM이 설정된다. 작업 error면 `deploy_failed`, 그 뒤 다시 deploy_submission이 된다.
  8. 라우트: 서비스가 IdentityError(예: 409)를 내면 `dispatch_server_game_route`가 그 status·문구·code로 `send_json`한다(MockHttpHandler에 `identity_error`가 없으면 추가). `POST .../build-status`가 `check_build`로 간다.
  9. 큐 목록에 `building`·`build_failed` 제출이 나온다.
- 기존 `test_unresolved_build_timeout_keeps_context_for_running_cloud_build`는 의미가 바뀐다. "check_build가 아직 진행 중이면 컨텍스트를 남긴다"로 바꾼다.
- 화면(JS): 기존 `tests/test_cloud_game_console_browser.js` 등 cloud-games 화면 시험이 통과해야 한다. 이 파일에 서버형 상세 화면을 흉내 내는 부분이 있으면 하나를 추가한다. `building` 상태에서 5초 타이머로 `/build-status`를 부르고, `built` 응답이 오면 폴링이 멈추는지 본다(가짜 타이머 사용). 그런 틀이 없으면 추가하지 말고 보고에 적는다.

## 건드리지 말 것
- `install_server_game`의 동기 배포 경로(다른 교사 설치). 이번 범위 밖이고, 60초 위험은 보고에 남긴다.
- 빌드 레시피(`prepare_build` 내용), 격리·IAM·네트워크 확인 규칙, 승인 기록 모양, 세션 티켓.
- `cloud/games_runtime.js`, `firebase.production.json`, 배포 스크립트, Cloud Run·Firestore 실데이터.
- 교사 화면의 디자인(CSS·레이아웃). 학생·학부모 화면.
- `graphify-out/`(훅이 바꾼 것은 커밋하지 말 것).

## 완료 조건
- 서버형 게임 관련 Python 테스트(`tests/test_server_game_pipeline.py`, `tests/test_game_execution_status.py`, `tests/test_game_builtin_products.py`, `tests/test_game_engine_retire.py`)가 모두 통과한다.
- cloud-games 화면 JS 시험(`tests/test_cloud_game_console_browser.js`, `tests/test_marketplace_ui.js`, `tests/test_firebase_game_sharing_ui.js`, `tests/test_game_execution_handoff.js`, `tests/test_marketplace_cover_ui.js`)이 통과한다.
- `cloud/server_game_service.py`에서 `cloud_client.wait("cloudbuild.googleapis.com"`가 0줄이다.
- 커밋 이메일은 `252700324+oswprogram10-tech@users.noreply.github.com`이다.
