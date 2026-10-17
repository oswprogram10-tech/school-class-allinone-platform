# CELL FIX-AUDIO-DUE — Report

- CELL: FIX-AUDIO-DUE
- INPUT: `.mece/cells/FIX-AUDIO-DUE/INPUT.txt`
- Agent: OpenCode (separate run, not Codex's default subagent)
- Scope: 두 리뷰 지적 수정 — (1) 음성 피드백 오디오 크기 한도 불일치, (2) 개별 마감 연장이 지원 프로필(supportProfiles)에 저장되어 학생의 모든 과제에 영향을 주는 문제
- Status: 코드 변경 및 Codex 검증 완료. OpenCode는 테스트를 실행하지 않았고, 아래 결과는 Codex가 별도로 확인했습니다.

## Changed files

| File | Change |
| --- | --- |
| `cloud/api_server.py` | `extension_route`의 `voice-feedback-save` JSON 요청 상한을 `8 * 1024 * 1024` → `12 * 1024 * 1024`로 상향. 디코딩된 미디어는 여전히 8 MiB로 제한된다는 주석 추가. 다른 액션은 512 KiB 유지. |
| `cloud/learning_extensions.py` | `MAX_VOICE_MEDIA_BYTES = 8 * 1024 * 1024` 상수와 `_decoded_audio_within_cap(audio_base64)` 헬퍼 추가(base64 검증 → 디코딩 → 8 MiB 초과 시 `413 MEDIA_TOO_LARGE`). `save_voice_feedback`에서 `upload_answer_media` 호출 **전에** 이 검사를 수행. |
| `cloud/assessment_data.py` | `supportProfiles.extended_due_at` 폴백 3곳 제거(`get_assignment_detail`, `save_answer`, `submit_revision`). `exception()`을 트랜잭션 내부에서 기존 예외 문서를 읽고, `allow_resubmission`은 페이로드가 실제로 전달한 경우에만 덮어쓰도록 재작성. |
| `cloud/site/cloud-learning-ui.js` | 클라이언트의 `extended_due_at` → `due_at` 승격 제거. 지원 프로필 카드에서 마감 연장 컨트롤을 분리해 새 "이 과제의 개별 마감 연장" 카드에서 `assignmentExceptions` + `/api/essay/exception`(`assignment_id`/`student_id`/`due_at`)로 저장. 지원 프로필 저장은 불러온 `extended_due_at` 값을 그대로 되돌려 보내 레거시 데이터를 보존하되 연장에는 사용하지 않음. |
| `tests/test_firebase_learning_extensions.py` | 오프라인(mock) 회귀 테스트 4개 추가 + `MAX_VOICE_MEDIA_BYTES` import. |
| `tests/test_firebase_assessment_data.py` | 에뮬레이터 HTTP 회귀 테스트 2개 추가 + `import base64`. |
| `tests/test_firebase_cloud_ui.js` | 지원/음성 UI 시나리오에 개별 마감 연장 흐름 검증 추가. |

## Implementation summary

### 1) 오디오 크기 한도 (리뷰 지적 1)
- 근본 원인: UI는 디코딩된 오디오를 8 MiB로 제한하지만, `voice-feedback-save`는 **base64로 인코딩된 전체 JSON 본문**에 8 MiB 상한을 적용했다. 8 MiB 파일의 base64는 약 10.7 MiB이므로 한도 근처 파일이 디코딩 검증에 도달하기도 전에 `413 REQUEST_TOO_LARGE`로 실패했다.
- 수정: HTTP 계층은 base64 봉투 + 제한된 메타데이터/텍스트 오버헤드를 담을 수 있도록 12 MiB로 올리고, 디코딩된 원본 오디오 상한은 8 MiB로 유지한다.
- 검증 위치: `learning_extensions._decoded_audio_within_cap`가 `upload_answer_media` 이전에 디코딩 크기를 확인한다. 초과 시 `IdentityError(413, "MEDIA_TOO_LARGE")`. 잘못된 base64는 `400 INVALID_REQUEST`.
- 8 MiB 정확히 일치하는 페이로드는 허용(> 비교), 8 MiB + 1 바이트는 거부.

### 2) 개별 마감 연장 (리뷰 지적 2)
- 근본 원인: 마감 연장 날짜가 `supportProfiles/{class_id}__{student_id}.extended_due_at`에 저장되어 학급+학생 단위였다. 해당 학생의 모든 과제 상세/답안 저장/수정 제출에서 `extended_due_at`을 폴백으로 사용해 다른 과제까지 연장됐다.
- 수정: 세 곳(`get_assignment_detail`, `save_answer`, `submit_revision`)의 지원 프로필 폴백을 제거했다. 이제 마감 연장은 `assignmentExceptions/{assignment_id}__{student_id}`(과제+학생 단위)로만 적용되며, `get_assignment_detail`은 `has_extension` / `exception` 필드를 이 문서에서 채운다.
- `exception()` 재작성: 트랜잭션 안에서 기존 예외 문서를 먼저 읽고(`reads-before-writes` 준수), `allow_resubmission`은 페이로드에 키가 있을 때만 갱신한다. 따라서 **연장 마감일만 바꾸는 업데이트가 기존 `allow_resubmission`을 초기화하지 않는다**. `allow_resubmission`이 참이면 기존 제출 답안을 `revision_allowed`로 전환하는 로직은 유지.
- 데이터 보존: `supportProfiles` 문서의 `extended_due_at` 필드는 삭제/재작성하지 않는다. `save_support_profile`은 여전히 값을 저장하되 더 이상 과제 마감에 사용하지 않는다. 기존 지원 환경설정(응답 방식/TTS/사전)과 기존 예외 권한은 보존된다.
- UI: 연장 컨트롤을 지원 프로필 카드에서 별도 카드로 옮기고, `localDate()`로 변환한 `due_at`과 함께 `assignment_id`/`student_id`를 `exception` 액션으로 전송. 지원 프로필 저장 시 `extended_due_at`은 불러온 값을 그대로 반영(레거시 보존).
- 권한/검증: `exception`은 기존대로 교사 `assign` 권한과 학급 소속 활성 학생 검증을 수행하고, 날짜는 기존 `_date()` 규칙으로 검증한다.

## Tests added and verification

OpenCode는 테스트를 실행하지 않았습니다. Codex가 목(mock) 호환성을 보완한 뒤 다음 검증을 직접 실행했습니다.

`tests/test_firebase_learning_extensions.py` (오프라인 mock, `MockFirestore`/`MockTransaction`):
- `test_extension_is_scoped_to_one_assignment_and_preserves_resubmission`
  - 레거시 `supportProfiles.extended_due_at`이 더 이상 과제 상세 마감일을 연장하지 않음
  - `assign_1` 연장이 같은 학생의 `assign_b`에 영향 없음(과제 단위 격리)
  - 마감일만 갱신해도 기존 `allow_resubmission`이 유지됨
  - 지원 프로필 저장이 `assignmentExceptions`를 변경하지 않음
- `test_legacy_support_due_no_longer_bypasses_answer_deadline` — 지원 프로필 연장으로 `save_answer`가 `DEADLINE_EXCEEDED`를 우회하지 못함; 명시적 예외는 해당 과제만 연장
- `test_legacy_support_due_no_longer_bypasses_revision_deadline` — `submit_revision`도 지원 프로필 폴백을 사용하지 않음
- `test_voice_feedback_decoded_size_cap` — 8 MiB 초과 시 `413 MEDIA_TOO_LARGE` 및 미디어 미저장, 정확히 8 MiB는 저장 성공

`tests/test_firebase_assessment_data.py` (Firebase 에뮬레이터 `demo-think-grow` 필요):
- `test_assignment_exception_is_scoped_to_one_assignment` — A 연장이 B에 영향 없음; 마감일만 갱신해도 `allow_resubmission` 유지; A 제출 성공/B는 `DEADLINE_EXCEEDED`
- `test_voice_feedback_base64_envelope_allows_capped_payload` — 8 MiB 초과 base64(요청 상한 미만)가 요청 상한이 아니라 디코딩 검증에서 `413 MEDIA_TOO_LARGE`로 처리됨

`tests/test_firebase_cloud_ui.js` (제어 DOM/VM 목 API):
- `support/voice` 시나리오에서 `이 과제의 마감 연장 저장` 버튼이 `assignment_id='a1'`, `student_id='s1'`, `due_at`(2099-05-04…)를 `exception`으로 전송하는지 검증. 지원 프로필 저장은 `extended_due_at` 레거시 값을 그대로 되돌려 보내는지 확인.

### Codex verification results

- `node tests/test_firebase_cloud_ui.js`: **13개 시나리오 통과**.
- `python -B -m unittest discover -s tests -p "test_firebase_learning_extensions.py" -v`: **38개 통과**. 신규 transaction 테스트를 지원하도록 `MockBatch.set(..., merge=True)` 목 동작을 보완했습니다.
- `python -B scripts/firebase_local.py test`: **전체 실행 테스트 통과**. 스위트 합계 190개, 실패/오류/건너뜀 0개. 평가 HTTP 회귀 11개 중 신규 과제별 예외 및 오디오 base64 경계 테스트도 통과했습니다.
- 사전 점검은 `passed: 22`, `unverified: 1`, `production_ready: false`였습니다. Auth Emulator가 `revoke_refresh_tokens` 이후 세션 쿠키를 허용한 검사는 로컬 에뮬레이터 한계로 미검증이며 실제 운영 인증 결과로 해석하지 않습니다.
- 에뮬레이터는 `demo-think-grow` 데모 프로젝트로 시작·종료했으며 운영 Firebase 프로젝트나 자료는 변경하지 않았습니다.

## Recommended Codex verification commands

프로젝트 문서에 명시된 검증 절차와 실행 환경을 먼저 확인한 뒤 사용하세요. (아래 명령은 저장소 관례에 따른 제안이며, README의 정식 절차가 우선합니다.)

```powershell
# 1) 오프라인 학습 확장 회귀 (에뮬레이터 불필요)
python -B -m unittest discover -s tests -p "test_firebase_learning_extensions.py" -v

# 2) 제어 DOM/VM UI 스모크 (목 API만, 네트워크/Firebase 미사용)
node tests/test_firebase_cloud_ui.js

# 3) 평가 HTTP 회귀 (demo-think-grow Auth+Firestore 에뮬레이터가 필요하며,
#    저장소 실행기가 로컬 에뮬레이터를 준비하고 전체 회귀도 실행)
python -B scripts/firebase_local.py test
```

세부 확인 포인트:
- `voice-feedback-save` 요청 상한이 12 MiB이고, 디코딩 결과 > 8 MiB만 `MEDIA_TOO_LARGE`가 되는지
- `assessment_data.py`에 `extended_due_at` 참조가 완전히 제거됐는지
- `exception()`이 마감일만 갱신할 때 `allow_resubmission`을 보존하는지
- UI가 연장 시 `assignment_id`를 `exception` 엔드포인트로 전송하는지

## Remaining risks / notes

- **실제 브라우저/기기 미시험**: UI 검증은 목 API 기반이며 실제 브라우저와 기기에서의 오디오 업로드는 별도 확인이 필요하다.
- **JSON 상한 근거**: base64(8 MiB)≈11,184,812바이트. 12 MiB는 여유가 있으나, 별도 메타데이터/텍스트(`text_alternative` 최대 2000자 등)가 추가되면 이론상 초과 가능. 필요 시 실제 인코딩 오버헤드 측정으로 상한을 확정할 것.
- **레거시 데이터**: `supportProfiles.extended_due_at`는 삭제하지 않고 저장/반환만 유지한다. 이 값은 어떤 마감 연장에도 사용되지 않지만, 기존에 이 필드에 의존하던 외부 클라이언트(있다면)는 영향받을 수 있다.
- **UI 회귀 범위**: UI 테스트는 목 API 기반 제어 DOM 스모크로, 실제 브라우저/서버 통합을 검증하지 않는다. 실제 업로드/다운로드 엔드투엔드는 별도 수동/통합 확인이 필요하다.
- **원본 데이터/배포**: 이 셀은 실제 데이터 변경, 배포, 푸시, 패키지 설치, DB 마이그레이션을 수행하지 않았다. 소스 코드 변경에는 해당 작업에 대한 사람의 승인이 전제되어야 한다.
