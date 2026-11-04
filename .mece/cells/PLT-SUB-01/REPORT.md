# PLT-SUB-01 작업 보고서

## 요약

설치판 학생 앱이 보낸 서명된 제출본(`Envelope`, protocol 1/2)을 `POST /api/offline/v1/submissions`에서 받아 기존 `AssessmentDataService.save_answer` 경로로 저장하고, 서명된 online receipt를 돌려준다. 같은 operation을 다시 보내면 장부(`offlineSubmissionOperations`)에서 같은 receipt를 그대로 반환하며 답안 버전은 늘지 않는다.

- 새 파일: `cloud/offline_submissions.py` (검증·판정·receipt), `tests/test_offline_submissions.py` (13개), `tests/fixtures/offline-signed-v1.json` (오프라인 앱 저장소 fixture 복사)
- 수정: `cloud/offline_device_routes.py`, `cloud/offline_api_server.py`, `cloud/offline_devices.py`, `cloud/offline_lessons.py`, `cloud/assessment_data.py`, `scripts/offline_device_rollout.py`
- 배포·키 생성·Secret 등록·푸시·마이그레이션은 하지 않았다.

## 구현 메모

### 라우트

- `POST /api/offline/v1/submissions`만 받는다. 다른 메서드는 405 `METHOD_REJECTED`.
- `Origin`이 있으면 `settings.public_origin`만 허용(없으면 통과). 본문 상한 `read_json(2621440)` = 2.5MiB.
- `IdentityError`는 `handler.identity_error`로, 409는 `remote_snapshot` 문자열을 함께 반환. `CONCURRENT_MODIFICATION`은 503 + `Retry-After: 2`. 그 밖의 예외는 503 `OFFLINE_SUBMISSION_UNAVAILABLE`이며 로그에는 예외 종류만 남긴다.
- `offline_api_server.send_json`에 `headers=()` 인자를 추가했다. 메인 `api_server`의 `send_json`은 이미 같은 인자를 지원한다.

### 검증 (`receive`)

- 요청 키 집합을 정확히 검사한다(`credential`, `envelope`).
- 자격: 키 ID, `thinkgrow.credential.v1`, 학생 앱, `issued_ms ≤ now < expires_ms`, 유효기간 7일 이하. 실패는 401 `OFFLINE_AUTH_REQUIRED`.
- Operation은 받은 JSON을 재직렬화하지 않고 Rust 선언 순서로 새 dict를 만든 뒤 `compact()`로 서명 바이트를 재구성한다. protocol 1은 `created_ms` 금지, protocol 2는 마지막 정수 필수.
- proof는 `grant.device_public_key`로 `b"thinkgrow.operation.v1\0" + bytes` 검증. `payload_hash`도 `answer`를 같은 규칙으로 직렬화해 SHA-256 hex로 대조. 실패는 403 `OFFLINE_DEVICE_PROOF_REJECTED`.
- 결속 검사(기기·학생·앱·epoch·kind·UUID·seq·revision), 기기 재확인, 범위 재확인은 카드 2절 그대로다. `answer.blobs`가 비어 있지 않으면 400 `OFFLINE_ATTACHMENT_UNSUPPORTED`.
- `answer.body`는 JSON 문자열 `{"format":1,"body":str,"structured_answer":dict|null}`만 허용.
- `package_revision`은 `offline_lessons.package_public`/`package_revision`으로 `prepare`와 같은 방식으로 계산해 비교한다. 다르면 409 `OFFLINE_CONFLICT`.

### 마감 판정

- `OFFLINE_LATE_GRACE_MS = 72 * 3600 * 1000`, `CLOCK_SKEW_MS = 5분`.
- protocol 2 `created_ms`는 `grant.issued_ms - 5분 ≤ created_ms ≤ now + 5분`. 벗어나면 400 `OFFLINE_CLOCK_REJECTED`.
- `effective_at`: `created_ms ≤ due`(학생별 예외 마감 반영)이고 `now ≤ due + 유예`이면 `created_ms`, 그 밖에는 `now`. protocol 1과 웹 경로는 기존처럼 `now`.
- `status == "closed"`는 `effective`가 예외 마감 이전일 때만 통과.

### 저장 (`save_answer(..., offline=None)`)

- 트랜잭션 안에서 장부 → 기기 → 답안 순으로 읽는다. 장부 hash가 같으면 저장된 receipt를 반환, 다르면 409 `OFFLINE_CONFLICT`.
- 오프라인 경로는 `expected_version`을 검사하지 않는다. 기존 답안이 `submitted`/`resubmission_complete`이면 같은 내용은 새 operation이라도 버전을 만들지 않고 장부만 추가해 receipt를 발급하고, 다른 내용은 409 `ALREADY_SUBMITTED`(+`version`).
- 버전 문서 `input_mode`는 `student_offline`. 답안 문서에 `offline_submitted_at`(created_ms ISO, protocol 1은 null), `offline_arrived_late`(created_ms ≤ due < now)를 merge한다.
- 장부는 `offlineSubmissionOperations/{device_id}__{operation_id}`에 `{payload_hash, receipt, answer_id, version, created_at}`로 `tx.create`.
- 저장 시각 `saved_at`·`submitted_at`은 실제 수신 시각(`now`)이다.

### receipt·키

- 필드 순서: `protocol(1), operation_id, origin_device_id, subject_id, payload_hash, destination("online"), receipt_id(uuid4 hex), server_received_ms`.
- `b"thinkgrow.receipt.v1\0"`로 서명해 `200 {"receipt": {key_id, payload, signature}}`로 반환.
- `OfflineDeviceService`에 `THINKGROW_OFFLINE_RECEIPT_KEY(_ID)`를 추가했다. 자격 키와 같은 검증 규칙이며, 둘 중 하나라도 없으면 수신만 503 `OFFLINE_NOT_CONFIGURED`이고 등록·수업 준비는 계속 동작한다.
- `capabilities()`에 `online_receipt_keys`를 추가했다(키 없으면 `{}`).

### 배포 스크립트

- `--receipt-secret`, `--receipt-secret-version`을 받아 계획에 `receipt_key_id`/`receipt_secret`/`receipt_secret_version`을 출력하고, 적용 시 `THINKGROW_OFFLINE_RECEIPT_KEY_ID`(값)와 `THINKGROW_OFFLINE_RECEIPT_KEY`(Secret 참조)를 Cloud Run env에 넣는다. 기존 receipt env는 제거 후 교체한다.
- 키 생성·Secret 등록은 하지 않는다. `--receipt-secret`과 `--receipt-secret-version`은 함께 줘야 한다.
- 기능 확인(`await_capability`)은 receipt 키 ID가 `online_receipt_keys`에 나타날 때까지 기다린다.
- `source_environment`는 기존 서비스의 receipt Secret 참조도 보존하되 Secret 참조가 아니면 거부한다.

## 구현 결정과의 차이 / 판단

- receipt 키 ID는 Secret 이름에서 `thinkgrow-` 접두사를 뗀 값을 쓴다(예: `thinkgrow-offline-receipt` → `offline-receipt`). 카드가 키 ID 입력을 따로 요구하지 않아 계획 출력으로 검토할 수 있게 했다.
- 카드의 `test_firebase_assessment*.py`에 해당하는 `tests/test_firebase_assessment_data.py`는 로컬 선택 의존성이 없어 14개 모두 skip된다. `save_answer`를 실제로 참조하는 기존 시험 4개 파일은 모두 통과했다.
- 오프라인 앱 fixture는 protocol 1이고 `answer.body`가 일반 문자열이지만, fixture 시험은 카드 지시대로 proof·payload_hash의 protocol 1 바이트 호환만 검증한다. 실제 수신 경로의 body 형식 검사는 별도 시험에서 다룬다.

## 검증

모든 시험은 합성 키·가짜 DB만 사용한다. Firebase 자격 증명, 네트워크, 실제 학생 데이터는 사용하지 않았다.

| 명령 | 결과 |
|---|---|
| `python -m unittest discover -s tests -p "test_offline_*.py"` | 55 tests, OK (exit 0) |
| `python -m unittest discover -s tests -p "test_offline_submissions.py"` | 13 tests, OK |
| `python -m unittest discover -s tests -p "test_ai_authoring.py"` | 18 tests, OK |
| `python -m unittest discover -s tests -p "test_direct_migration.py"` | 14 tests, OK (11 skipped) |
| `python -m unittest discover -s tests -p "test_essay_store.py"` | 3 tests, OK |
| `python -m unittest discover -s tests -p "test_firebase_learning_extensions.py"` | 58 tests, OK |
| `python -m unittest discover -s tests -p "test_firebase_assessment_data.py"` | 14 tests, OK (14 skipped) |

PowerShell가 stderr 출력 때문에 비정상 종료처럼 표시하는 경우가 있으나, 위 실행의 `$LASTEXITCODE`는 모두 0이었다.

## 완료 확인

- [x] `python -m unittest discover -s tests -p "test_offline_*.py"` 통과 (55 tests)
- [x] `save_answer` 기존 시험 통과 (`grep -l save_answer tests/*.py` → `test_ai_authoring.py`, `test_direct_migration.py`, `test_essay_store.py`, `test_firebase_learning_extensions.py`; 모두 통과)
- [x] 카드가 요구한 13개 시험 존재·통과
- [x] 커밋 1개

## 건드리지 않은 것

- 웹 답안 저장 동작(오프라인 인자 없을 때 기존과 동일), `grade`의 오프라인 경로
- 자격 서명 형식, 기기 등록(`issue_code`, `redeem`)
- `cloud/deployment-state.json`, `cloud/offline-deployment-state.json`, `graphify-out/`
- 배포·키 생성·Secret 등록·푸시
