# PLT-SUB-01 설치판 학생 제출 수신 API (온라인 직접 전송)

설계 원문: 오프라인 앱 저장소 `docs/submission-delivery-design-2026-11-04.md` (짝 카드 `docs/tasks/OFF-SUB-01.md`).

## 목표
설치판 학생 앱이 기기에 고정해 둔 제출본(`Envelope`)을 받아 기존 답안 저장 경로로 저장하고, 서명된 receipt를 돌려준다. 같은 제출을 여러 번 보내도 한 번만 저장된다.

## 현재 상태
- 운영에서 `/api/offline/**`는 별도 서비스 `thinkgrow-offline-api`(`cloud/offline_api_server.py`)가 처리한다. 라우팅은 `cloud/offline_device_routes.py` `dispatch_offline_device_route`.
- 자격 서명키: `cloud/offline_devices.py` `OfflineDeviceService.__init__`(환경 변수 `THINKGROW_OFFLINE_CREDENTIAL_KEY(_ID)`), `capabilities()`.
- 서명 요청 인증의 참고 구현: `cloud/offline_lessons.py` `authenticate` (자격 검증 → 기기 proof → `offlineDevices` 대조 → `devices.current`).
- 오프라인 중복 장부의 참고 구현: `cloud/assessment_data.py` `grade(..., offline=...)` (`offlineGradingOperations`).
- 답안 저장: `cloud/assessment_data.py` `save_answer` (998~1192줄).
- 계약: 오프라인 앱 저장소 `contracts/README.md`, `contracts/offline-v1.schema.json`, `contracts/fixtures/python-signed-v1.json`, Rust 원본 `crates/offline-core/src/contract.rs`.
- 시험 참고: `tests/test_offline_lessons.py`, `tests/test_offline_roles.py`, `tests/test_offline_devices.py`.

## 구현 결정

### 1. 라우트
- `offline_device_routes.py`에 `POST /api/offline/v1/submissions`. 다른 메서드는 405. `Origin`이 있으면 `settings.public_origin`만 허용(`roles/exchange`와 같음). 본문 상한 2.5MiB(`handler.read_json(2621440)`).
- 서비스는 새 파일 `cloud/offline_submissions.py`의 `receive(devices, payload)`. `roles/exchange`처럼 `role_provider`와 같은 방식으로 주입해도 되고 `service_provider()`(=`OfflineDeviceService`)를 넘겨도 된다.
- 예외 처리: `IdentityError` → `handler.identity_error`. 그 밖의 예외 → 503 `OFFLINE_SUBMISSION_UNAVAILABLE`, 로그에는 예외 종류만.

### 2. 요청 검증 (`receive`)
- 본문 `{"credential": Signed, "envelope": {"operation": {...}, "proof": str}}`. 키 집합이 정확히 일치하지 않으면 400 `INVALID_REQUEST`.
- 자격: `offline_lessons.authenticate`와 같은 방식(키 ID, `thinkgrow.credential.v1`, `app_id`=학생, `issued_ms ≤ now < expires_ms`, 7일 이하). 만료·서명 오류 → **401** `OFFLINE_AUTH_REQUIRED`.
- Operation 필드 (Rust 선언 순서): `protocol, operation_id, origin_device_id, device_seq, subject_id, app_id, credential_epoch, kind, answer{school_id, class_id, assignment_id, package_revision, base_answer_revision, body, blobs}, draft_revision, payload_hash`, 그리고 protocol 2에서만 마지막에 `created_ms`.
  - protocol 1: `created_ms` 없어야 함. protocol 2: `created_ms` 정수 필수. 그 밖의 필드나 다른 protocol → 400.
- 서명 바이트: 위 순서로 다시 만든 dict를 `json.dumps(..., ensure_ascii=False, separators=(",", ":"))`. 받은 JSON을 그대로 다시 직렬화하지 말고 순서를 고정해 새로 만든다.
- 기기 proof: `grant["device_public_key"]`로 `b"thinkgrow.operation.v1\0" + 바이트` 검증. `payload_hash` = `answer`를 같은 규칙으로 직렬화한 바이트의 SHA-256 소문자 hex. 실패 → 403 `OFFLINE_DEVICE_PROOF_REJECTED`.
- 결속: `origin_device_id == grant.device_id`, `subject_id == grant.subject_id`, `app_id == grant.app_id`, `credential_epoch ≤ grant.epoch`, `kind == "submission"`, `operation_id` UUID, `device_seq ≥ 1`, `draft_revision ≥ 1`. `answer.blobs`가 비어 있지 않으면 400 `OFFLINE_ATTACHMENT_UNSUPPORTED`.
- 기기: `offlineDevices/{device_id}` 미철회, `app_id`·`subject_id`·`public_key`·`epoch`가 자격과 일치(`offline_lessons.authenticate`와 같음). 아니면 403 `OFFLINE_DEVICE_REVOKED`.
- 학생: `devices.current("student", grant.subject_id)` (온보딩 게이트 포함).
- 범위: `answer.assignment_id`가 `grant.scopes`에 있고, `devices.scopes(actor, [assignment_id])[0]`이 `{school_id, class_id, assignment_id}`와 같아야 함. 아니면 403 `OFFLINE_SCOPE_DENIED`.
- `answer.body`는 JSON 문자열 `{"format":1,"body":str,"structured_answer":dict|null}`. 아니면 400.
- `package_revision`이 현재 수업 판본과 다르면 409 `OFFLINE_CONFLICT`. 현재 판본은 `offline_lessons.prepare`가 만드는 `public`의 SHA-256과 같은 방식으로 계산한다. 계산 부분을 `offline_lessons.py`에 함수로 뽑아 두 곳이 같이 쓴다.

### 3. 마감 판정 (protocol 2만)
- 상수 `OFFLINE_LATE_GRACE_MS = 72 * 3600 * 1000` (`offline_submissions.py`).
- `created_ms` 조건: `lesson.issued_ms` 이후일 필요는 없지만, `grant.issued_ms - 5분 ≤ created_ms ≤ now + 5분`. 어긋나면 400 `OFFLINE_CLOCK_REJECTED`.
- 판정 시각 `effective`: `created_ms ≤ due` 이고 `now ≤ due + 유예`이면 `created_ms`, 그 밖에는 `now`. 학생별 예외 마감(`assignmentExceptions`)이 있으면 그 `due_at` 기준.
- `status == "closed"`인 과제는 `effective`가 마감 이전일 때만 받는다.
- protocol 1은 기존과 같이 `now`로 판정.

### 4. 저장 (`save_answer`에 `offline=None` 키워드 인자)
- `offline`이 주어지면 `{"device_id", "operation_id", "epoch", "payload_hash", "created_ms"(또는 None), "effective_at"(datetime), "receipt_builder"(callable)}`.
- 마감 검사(1038~1062줄)에서 `now` 대신 `offline["effective_at"]`을 쓴다. 저장되는 `saved_at`·`submitted_at`은 실제 수신 시각(`now`) 그대로 둔다.
- 트랜잭션 안에서 (채점 `grade(offline=...)`와 같은 순서):
  1. 장부 `offlineSubmissionOperations/{device_id}__{operation_id}`를 읽는다. 있고 hash가 같으면 저장된 `receipt`를 그대로 반환. hash가 다르면 409 `OFFLINE_CONFLICT`.
  2. `offlineDevices/{device_id}` 재확인(미철회, epoch).
  3. `expected_version` 검사는 오프라인에서는 하지 않는다(학생 앱은 서버 판본을 모른다. `base_answer_revision`은 항상 0). 대신 기존 답안이 `submitted`·`resubmission_complete`이면 기존 규칙대로 같은 내용이면 기존 결과, 다르면 409 `ALREADY_SUBMITTED`.
  4. 버전 문서 `input_mode`는 `"student_offline"`. 답안 문서에 `offline_submitted_at`(created_ms를 ISO로, 없으면 None), `offline_arrived_late`(created_ms ≤ due < now 이면 True).
  5. receipt를 만들어(`receipt_builder(server_received_ms)`) 장부에 `{"payload_hash", "receipt", "answer_id", "version", "created_at"}`로 `tx.create`.
- 반환값에 `receipt`를 포함한다. 웹 경로(`offline=None`)의 동작은 바꾸지 않는다.

### 5. receipt
- 필드 순서 `protocol(1), operation_id, origin_device_id, subject_id, payload_hash, destination("online"), receipt_id(uuid4 hex), server_received_ms` compact JSON을 `b"thinkgrow.receipt.v1\0"`로 서명. 응답 `200 {"receipt": {"key_id", "payload", "signature"}}`.
- 서명키는 새 환경 변수 `THINKGROW_OFFLINE_RECEIPT_KEY`(32바이트 seed base64), `THINKGROW_OFFLINE_RECEIPT_KEY_ID`. 자격 키와 같은 검증 규칙. 둘 중 하나라도 없으면 수신 API는 503 `OFFLINE_NOT_CONFIGURED`(등록·수업 준비는 계속 동작).
- `capabilities()`에 `"online_receipt_keys": {key_id: 공개키 base64}` 추가(키 없으면 빈 객체).

### 6. 오류 응답 표 (앱 쪽 카드와 같은 값)
| 상황 | 상태·코드 | 응답 본문 |
|---|---|---|
| 성공·재전송 | 200 | `{"receipt": Signed}` |
| 자격 만료·서명 오류 | 401 `OFFLINE_AUTH_REQUIRED` | |
| 기기 proof·철회·범위 | 403 | |
| 이미 제출됨, 판본 변경, 같은 ID 다른 내용, 마감 | 409 | `remote_snapshot`: `{"code", "status"?, "version"?}` 문자열(JSON). 답안 본문은 넣지 않는다 |
| `CONCURRENT_MODIFICATION` | 409 대신 **503** + `Retry-After: 2` | |
| 형식 오류 | 400 | |

### 7. 배포 스크립트
- `scripts/offline_device_rollout.py`: receipt 키 Secret 이름·버전을 받아 위 두 환경 변수를 Cloud Run에 넣도록 확장. 키 생성·Secret 등록은 하지 않는다(스크립트 인자와 계획 출력만). 실행하지 않는다.

## 건드리지 말 것
- 웹 답안 저장 동작, `grade`의 오프라인 경로
- 자격 서명 형식, 기기 등록(`issue_code`, `redeem`)
- `cloud/deployment-state.json`, `cloud/offline-deployment-state.json`, `graphify-out/`
- 배포·키 생성·Secret 등록·푸시

## 테스트 (`tests/test_offline_submissions.py` 새 파일, 기존 오프라인 시험의 가짜 DB·합성 키 방식 사용)
- `test_receives_protocol2_submission_and_signs_receipt`: receipt 서명 검증, 필드·순서, 답안 버전 `input_mode == "student_offline"`
- `test_retry_returns_identical_receipt`: 같은 요청 두 번 → 같은 receipt 원문, 답안 버전 1개
- `test_same_operation_different_payload_conflicts`
- `test_protocol1_operation_without_created_ms_is_accepted`
- `test_unknown_or_reordered_fields_and_bad_proof_rejected`: 필드 추가, 서명 위조, payload_hash 불일치
- `test_revoked_device_and_out_of_scope_assignment_rejected`
- `test_late_arrival_within_grace_is_on_time`: created_ms < due < now < due+72h → 저장, `offline_arrived_late` True
- `test_late_arrival_after_grace_is_rejected`, `test_created_after_due_is_rejected`
- `test_existing_web_submission_conflicts`
- `test_missing_receipt_key_returns_503`, `test_capabilities_lists_online_receipt_key`
- `test_rust_fixture_operation_verifies`: 오프라인 앱 저장소 `contracts/fixtures/python-signed-v1.json`을 `tests/fixtures/offline-signed-v1.json`으로 복사해 그 envelope의 proof와 payload_hash가 2번 규칙으로 검증되는지 확인(protocol 1 바이트 호환 확인)

## 완료 확인
- [ ] `python -m unittest discover -s tests -p "test_offline_*.py"` 통과
- [ ] `python -m unittest discover -s tests -p "test_firebase_assessment*.py"` 등 `save_answer` 기존 시험 통과(파일명은 `grep -l save_answer tests/*.py`로 확인)
- [ ] 위 테스트 존재·통과
- [ ] 커밋 1개
