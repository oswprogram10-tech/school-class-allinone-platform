# 오픈코어 결과 — 클라우드 백업·복구의 비파괴적 구현

작성일: 2026-10-17. 담당: 오픈코어(백업·복구 구현). 기준 문서: `docs/firebase-completion/OPENCORE_BACKUP.md`, `docs/firebase-completion/INTEGRATION_CONTRACT.md`.

실제 운영 프로젝트(`schoolclassscorecheck`)·운영 DB·Storage·Secret Manager·Auth는 조회/수정하지 않았다. 새 클라우드 자원·Scheduler·유료 API·배포·Git 작업을 만들지 않았다. `.git`, 기존 DB, 원본 게임, 다른 담당 파일을 변경하지 않았다. 데모 에뮬레이터 기반 통합 테스트는 실행하지 않았고(공유 에뮬레이터 미기동), 오프라인 단위 테스트는 실제로 실행해 통과시켰다(아래 9절).

---

## 1. 변경/신규 파일

신규 생성만 했고 기존 파일은 수정하지 않았다.

| 파일 | 역할 |
|---|---|
| `cloud/backup_manifest.py` | manifest/fragment/plan 스키마, 정규 JSON, SHA-256, 객체 경로, 상한, 손상 검증(순수 함수, 연결 없음) |
| `cloud/backup_scope.py` | 컬렉션별 소유 규칙·포함/제외 선언 레지스트리와 누락 검사 |
| `cloud/backup_oidc.py` | Cloud Scheduler OIDC 요청의 fail-closed 검증 |
| `cloud/backup_service.py` | `BackupService`(백업·미리보기·리허설·정기 실행)와 `validate_restore_target` |
| `scripts/firebase_backup.py` | 운영자 CLI(기본 inspect/preview, 쓰기는 격리 namespace + 확인 인수 필수) |
| `tests/test_firebase_backup.py` | 오프라인 단위 테스트 28건(Firestore/Storage 인메모리 대역) |
| `tests/test_firebase_backup_emulator.py` | demo 에뮬레이터 통합 시나리오(에뮬레이터 미기동 시 자동 skip) |
| `docs/firebase-completion/OPENCORE_RESULT.md` | 이 문서 |

`cloud/api_server.py`, `account_setup.py`, `evaluation_materials.py`, 게임/학습 서비스, Dockerfile·requirements·배포 스크립트·워크플로·공통 UI는 수정하지 않았다. 필요한 연결은 8절의 "Codex 연결 제안"으로만 남긴다.

---

## 2. 공개 인터페이스

`cloud.backup_service`:

```python
class BackupService:
    def __init__(self, identity, materials=None): ...
    def get_policy(self, actor) -> dict
    def save_policy(self, actor, payload) -> dict
    def list_backups(self, actor) -> list[dict]
    def create_backup(self, actor, payload) -> dict           # 40초 이내 청크, 재개 가능
    def run_due(self, *, deadline_seconds=40) -> dict         # 운영자(Scheduler) 전용
    def restore_preview(self, actor, payload) -> dict         # 쓰기 없음
    def rehearse_restore(self, actor, payload) -> dict        # 격리 namespace 실제 복원 + 검증 + 정리

def validate_restore_target(target) -> str                    # 운영/기본 대상 거부
def verify_scheduler_request(authorization, expected_audience, expected_email, *, verifier=None) -> dict
```

`restore_preview`/`rehearse_restore`는 `payload`에서 `run_id`(그리고 리허설의 `target_namespace`)만 받는다. 버킷 이름·객체 경로·URL은 **입력으로 받지 않고** Firestore 실행 문서에서만 유도한다. `run_id`는 `^[0-9a-f]{32}$`만 허용한다.

`create_backup` 반환: `{run_id, status: running|complete|stale, phase, documents, media_objects, manifest_sha256, error_code, resumable}`. `status == "running"`이면 같은 `run_id`(또는 같은 `idempotency_key`)로 다시 호출해 이어서 진행한다.

---

## 3. 정책 JSON (`backupPolicies/{teacher_id}`)

교사 앱 ID를 문서 키로 쓴다(타 교사가 남의 정책을 읽거나 쓸 수 없다). 낙관적 revision으로 동시 수정 충돌을 막는다.

```json
{
  "owner_id": "<teacher app id>",
  "revision": 1,
  "enabled": false,
  "retention": {"status": "undecided", "days": null, "basis": "", "manual_hold": false},
  "privacy_basis": {"status": "undecided", "note": ""},
  "school_confirmation": {"status": "unknown", "confirmed_at": null, "source": ""},
  "updated_at": "<server time>"
}
```

- `retention.status`: `undecided` | `confirmed`. **기본은 `undecided`이고 `days`는 `null`로 보존한다.** 7일/30일/1년 같은 값을 임의 기본값으로 확정하지 않는다.
- `confirmed`로 저장하려면 `days`(1 이상 정수)와 `basis`(정책 근거)가 필수다. 교사 최초 설정에서 학교 보유 기간이 정해질 때만 채운다.
- `enabled=true`는 `retention=confirmed` **그리고** `privacy_basis=confirmed`(근거 문구 필수) **그리고** `school_confirmation=confirmed`일 때만 허용한다. 아니면 `BACKUP_POLICY_NOT_CONFIRMED`로 거부한다.
- `get_policy`는 위 값에서 파생한 `schedulable`과 `schedule.status`(`enabled`/`disabled`)를 함께 돌려준다. **정책이 미확정이면 자동 실행 대상에서 빠지고, 자동 삭제 동작은 존재하지 않는다.**

정기 실행(`run_due`)은 `enabled=true`인 정책을 스캔하되 `schedulable=false`면 건너뛴다. `settings.onboarding_required`가 켜져 있으면 `AccountSetupService.require_owners([owner])`로 학교 확인을 다시 검사하고, 철회 상태면 건너뛴다(철회·미승인 시 예약 잠김).

---

## 4. 백업 범위: Firestore·Storage·Auth·Secret Manager

### 4.1 소유 모델

- 교사가 소유한 학급(`classes.owner_id == 교사`)과 그 학급에 매달린 과제·답안·미디어·관찰·설문·게임 세션·보존 정책을 대상으로 한다.
- 교사가 직접 소유한 작업물(`problems.author_id`, 초안·템플릿·교육과정 릴리스·AI 제안·감사 로그 등)을 대상으로 한다.
- 신원 문서(`teachers`, `uidMappings`, `teacherEmails`, `teacherRecovery`, `teacherSetups`, `teacherPolicies`, `teacherAIAccounts`)를 교사 uid/email 해시로 대상에 넣는다.
- **공동(위임) 학급은 확장하지 않는다.** `classTeacherGrants` 자체(소유자 측 + 위임받은 측 관계 문서)만 복사하고, 다른 교사가 소유한 학급의 학생 자료는 가져오지 않는다. 남의 학급 자료가 섞이지 않는다.
- Firestore 하위 컬렉션은 코드 전체에 존재하지 않는다(모두 평면 최상위 컬렉션). 그래서 "최상위 문서만 백업" 누락 위험이 구조적으로 없다. `backup_scope.validate_coverage()`가 이 사실을 강제한다.

### 4.2 포함 컬렉션(47)과 Storage

| 구분 | 컬렉션 | 소유 연결 |
|---|---|---|
| 신원 | `teachers`, `teacherSetups`, `teacherPolicies`, `teacherAIAccounts` | 문서 키 = 교사 앱 ID |
| 신원 | `teacherEmails` (email 해시), `teacherRecovery`(uid), `uidMappings`(교사·학생 uid) | 문서 키 = uid/email 해시 |
| 교사 소유 | `problems`(author_id), `attachments`(owner_id, **객체 포함**), `aiProposals`(owner_id), `aiRequestMetrics`(actor_id), `teacherDrafts`/`teacherLibraries`(owner_id), `localEvidenceRecords`(author_id), `observations`(teacher_id), `curriculumReleases`/`curriculumStandards`(owner_id), `auditLogs`(actor_id) | 필드 = 교사 ID |
| 학급 소유 | `classes`(문서 키=학급), `classMemberships`, `classTeacherGrants`, `assignments`, `assignmentBundles`, `studentProcessingPermissions`, `studentPortfolios`, `schoolRecordDrafts`, `lessons`, `polls`, `pollVoterHashes`, `retentionDeletionLogs`, `gameScopes`(런타임), `gameRooms`(런타임) | 필드 = 학급 ID |
| 학급 문서 키 | `retentionPolicies`, `pollRetentionPolicies` | 문서 키 = 학급 ID |
| 과제 하위 | `assignmentExceptions`, `answers`, `answerVersions`, `answerRevisions`, `answerMedia`(**객체 포함**), `answerTranscripts`, `selfReflections` | 필드 = 과제 ID |
| 답안 버전 하위 | `gradingResults`, `answerVersionMedia`, `aiVirtualDeliberations` | 필드 = 버전 ID |
| 미디어 하위 | `teacherVoiceFeedbacks` | 필드 = 미디어 ID |
| 학생 신원 | `students`(문서 키=학생), `studentLogins`(student_id) | 학급 구성원에서 유도 |

Storage 객체: `attachments/{id}`와 `media/{id}` 두 종류만 원문 바이트를 버킷에 create-only로 복제하고 SHA-256·크기를 기록한다. 경로 문자열만 적는 것이 아니라 **실제 바이트를 버전 고정 복제본으로** 옮긴다.

### 4.3 제외 컬렉션(5)과 사유

| 컬렉션 | 사유 |
|---|---|
| `lessonEntryTokens` | 일회용 수업 입장 capability. 백업에 넣으면 입장 재현 위험이 있어 제외(세션 쿠키 성격) |
| `rateLimits` | 휘발성 공유 레이트리밋 원장 |
| `gameModules`, `gameModuleBackups` | 플랫폼 전역 설치 모듈 레지스트리(교사 소유 아님) |
| `standards` | 공용 교육과정 기준 카탈로그(교사별 자료 아님) |

### 4.4 비밀값 처리

- 사용자 비밀번호·세션 쿠키·OpenAI 키 원문·서비스 계정 자격 증명·마스터 키 원문은 백업에 넣지 않는다(해당 값은 애초에 저장되지 않는다).
- `teacherRecovery`는 salt+hash+revision만 존재하며 그대로 복사한다(원문 복구 코드는 서버에 없다).
- `students`는 salt+code_hash(해시)만 복사한다. 평문 접속 코드는 없다.
- `teacherAIAccounts`는 AES-GCM 암호문·nonce·owner AAD만 복사한다. **마스터 키는 Secret Manager 의존성이며 Firestore 백업으로 복구되지 않는다**(미리보기·경고·활성화 계약에 명시).
- **Firebase Auth 계정·비밀번호·세션은 Firestore 백업으로 절대 복구되지 않는다.** `restore_preview`/리허설 보고서에 이 한계를 경고로 넣고, 별도 운영자 절차가 필요하다고 표시한다.

---

## 5. 저장 구조와 객체 경로

백업 버킷(운영: `{PROJECT}-retention-backups`, 환경변수 `THINKGROW_RETENTION_BACKUP_BUCKET`; 신규 `THINKGROW_BACKUP_BUCKET`로 분리 가능. 클라우드 모드에서는 미디어 버킷과 달라야 하며 아니면 `BACKUP_BUCKET_MUST_BE_SEPARATE`):

```text
backups/runs/{run_id}/plan.json
backups/runs/{run_id}/fragments/{seq:05d}.json
backups/runs/{run_id}/media/{collection}/{media_id}
backups/runs/{run_id}/manifest.json
```

Firestore 서비스 상태: `backupPolicies/{owner}`(정책), `backupRuns/{run_id}`(실행 원장 — 조각/미디어 index, cursor, lease, manifest 해시), `backupRehearsals/{namespace}`(리허설 namespace 점유 표식). `run_id = sha256(owner + "|" + idempotency_key)[:32]`(기본 idempotency_key는 시간 단위).

IAM 제약(운영 배포 `thinkgrowBackupWriter`: `storage.buckets.get`, `storage.objects.create`, `storage.objects.get` — **list·delete 없음**)에 맞춰, 매니페스트는 버킷 listing이 아니라 **Firestore 실행 문서**로 찾는다. 런타임은 백업 버킷에서 삭제를 시도하지 않는다. 리허설 정리 삭제는 **미디어 버킷**(objectUser)의 `rehearsal/{namespace}/...` 객체에만 발생한다.

---

## 6. 무결성·재개·일관성 계약

- **create-only**: 모든 조각·미디어·manifest는 `if_generation_match=0`으로 업로드한다. 같은 경로에 다른 내용을 쓰려 하면 실패한다.
- **read-back 검증**: 업로드 후 `reload()`로 크기·generation을, `download_as_bytes()`로 내용을 다시 읽어 SHA-256을 대조한다. 불일치면 `BACKUP_UPLOAD_FAILED`/`BACKUP_VERIFICATION_FAILED`.
- **멱등 재실행**: 같은 idempotency_key에 대해 완료된 실행이 있으면 그대로 반환한다. 중단 후 재개 시 같은 조각(같은 내용·같은 seq)이면 read-back 대조 후 재사용하고, 다른 내용이면 거부한다. 실패/재시작을 성공으로 오인하지 않는다.
- **complete 조건**: 모든 조각·미디어가 write+read-back 검증을 통과하고 manifest를 create-only로 기록한 뒤에만 `status=complete`. `verify` 단계에서 전 조각·미디어를 다시 읽어 SHA-256을 재대조한다. 하나라도 없거나 다르면 complete가 되지 않는다.
- **40초/재개**: `create_backup`(기본 25초)·`run_due`(기본 40초, 최대 55초)는 deadline마다 `running`으로 반환하고 cursor(task/chunk/media/verify)를 `backupRuns`에 저장한다. 반환 시 lease를 놓아 같은 클라이언트가 즉시 이어서 호출할 수 있다. 동시 실행은 트랜잭션 lease로 직렬화한다(`BACKUP_BUSY`). 조각 seq는 plan에서 결정적으로 유도해 재개·중복에도 안전하다.
- **일관성(정직한 한계)**: 단순 반복 query를 원자적 시점 백업이라 부르지 않는다. 각 읽기 묶음을 **곧바로 다시 읽어 지문(문서 ID + updated_at/created_at 해시)을 대조**하고, 값이 바뀌었으면 실행을 `stale`로 표시하고 manifest를 만들지 않는다. 모드 이름은 `read_once_and_reverify`로 기록한다. Firestore read-time 고정 트랜잭션이 아니라 "읽고 재확인한 스냅샷"이며, 이 한계를 manifest에 남긴다.

---

## 7. 복구 미리보기와 리허설

- `restore_preview`: 완료 실행의 manifest를 읽어 해시를 검증하고 형식을 검사한 뒤, 컬렉션별 문서 수·미디어 목록·총계·일관성 정보·활성화 계약·경고를 **쓰기 없이** 돌려준다. `verify_hashes=true`면 전 조각·미디어를 다운로드해 SHA-256까지 재검증한다.
- `rehearse_restore`: `target_namespace`(안전 패턴, `(default)`/운영 컬렉션 거부)로 **격리 컬렉션 `reh_{namespace}__{collection}`** 과 미디어 버킷 `rehearsal/{namespace}/...`에 실제로 복원한다. 원본 ID를 유지하고, 복원 후 컬렉션별 문서 수·총계·미디어 바이트 해시를 manifest와 대조하며, 소유 경계(교사 소유/위임 학급 밖 학급 혼입 없음)를 확인한다. namespace가 비어 있지 않거나 이미 점유됐으면 거부한다. `cleanup=true`(기본)면 **자신이 만든 ID만** 삭제하고 read-back으로 부재를 검증해 `cleanup.verified=true`를 보고한다. 불일치가 있으면 `REHEARSAL_MISMATCH`로 실패한다.
- namespace 적재만으로 "완전 복구"라 부르지 않는다. `_activation_contract()`가 Auth·Secret Manager·런타임 상태의 활성화 조건과 한계를 명시한다.

---

## 8. Codex 연결 제안 (직접 수정하지 않음)

1. **API 라우트**(`cloud/api_server.py`) — 교사 세션:
   - `GET /api/essay/backup/policy`, `PUT /api/essay/backup/policy` → `get_policy`/`save_policy`
   - `GET /api/essay/backup/runs`, `POST /api/essay/backup/runs` → `list_backups`/`create_backup`(running이면 같은 run_id 재호출)
   - `POST /api/essay/backup/preview`, `POST /api/essay/backup/rehearse` → `restore_preview`/`rehearse_restore`
   - 운영자 전용 `POST /internal/backup/run-due` → 아래 OIDC 검증 통과 시에만 `run_due(deadline_seconds=40)`
2. **Scheduler/OIDC**: Cloud Scheduler가 전용 서비스 계정으로 OIDC 토큰을 붙여 호출. 라우트에서 `verify_scheduler_request(request.headers.get("Authorization"), expected_audience, expected_email)`를 **먼저** 호출하고 실패 시 401/403으로 즉시 종료(fail-closed). `expected_audience`(운영 URL)·`expected_email`(전용 SA)은 환경변수로 주입하고, 미설정이면 `SCHEDULER_NOT_CONFIGURED`로 거부. 헤더 문자열·세션 쿠키·임의 공유 비밀값으로 대체하지 말 것.
3. **환경변수·IAM**: 백업 버킷은 `THINKGROW_BACKUP_BUCKET`(없으면 `THINKGROW_RETENTION_BACKUP_BUCKET`). 런타임 권한은 create/get(+buckets.get)만 유지하고 **객체 삭제 권한을 주지 말 것**. 정리 권한은 별도 운영자 작업으로 분리. Bucket Lock/객체 보존 잠금/전역 lifecycle 삭제는 만들지 말 것. `BACKUP_BUCKET_NOT_LOCKED` 삭제 차단은 그대로 유지.
4. **Firestore 규칙·인벤토리**: `backupPolicies`/`backupRuns`/`backupRehearsals`와 `reh_*` 컬렉션을 클라이언트에서 차단(서버 전용)하고, `cloud/PHASE3_CONTRACT_INVENTORY.md` 컬렉션 목록에 추가. 새 컬렉션이 추가되면 `backup_scope.KNOWN_COLLECTIONS`도 갱신해야 누락 검사가 유지된다.
5. **테스트 러너**: `scripts/firebase_emulator_smoke.py`의 discovery에 `test_firebase_backup.py`(오프라인)와 `test_firebase_backup_emulator.py`(demo)를 추가하고, 후자는 실패/스킵을 구분 보고하도록 배선. 현재 오프라인 테스트는 프로젝트 없이 어디서나 실행된다.
6. **문서**: `cloud/DEPLOYMENT_REPORT.md`·`PHASE6/7` 문서에 백업 버킷 env·스케줄러 잡·OIDC 대상 값(비밀 아님)을 기록.

---

## 9. 테스트 결과 (실행/미실행 구분)

| 항목 | 상태 | 근거 |
|---|---|---|
| `python -B -m py_compile` (신규 4개 모듈 + CLI + 2개 테스트) | **실행·통과** | exit 0 |
| `tests/test_firebase_backup.py` 오프라인 28건 | **실행·통과** | `Ran 28 tests ... OK`, exit 0 |
| `tests/test_firebase_backup_emulator.py` 3건 | **미실행(스킵 확인)** | 에뮬레이터 미기동으로 `OK (skipped=3)`, exit 0. 실제 통과 여부는 Codex가 데모 에뮬레이터에서 실행해 확인 필요 |
| 실제 운영 프로젝트·Scheduler·배포 | **미실행(금지)** | 자원 생성·운영 접근 금지 |

오프라인 테스트가 실제로 검증한 것: create-only 업로드 후 멱등 재시도와 내용 충돌 거부, manifest 손상/타 컬렉션 경로/미완료 상태 거부, 조각 누락·변조 시 preview 실패 및 리허설 거부, 교사 소유 범위(타 교사 학급 미포함), 정책 미확정 시 백업 거부·전체 확인 시 예약 가능, revision 충돌, 중단 후 재개(`running`→`complete`), 완료 키 멱등 반환, 동시 변경 시 `stale` 전이와 manifest 미생성, `restore_preview` 무쓰기, `rehearse_restore` 검증·정리, 운영/기본 복구 대상 거부, OIDC 서명/audience/issuer/email/email_verified/sub 실패 케이스.

---

## 10. 남은 한계와 후속

- **에뮬레이터 검증 필요**: Storage 에뮬레이터의 `if_generation_match=0`(create-only) 지원 여부와, 동일 버킷을 미디어·백업에 함께 쓰는 에뮬레이터 경로를 Codex가 실제 에뮬레이터에서 확인해야 한다. 미지원이면 에뮬레이터 한정 우회가 아니라 테스트 환경 문제로 보고하고 create-only 계약을 유지한다.
- **일관성**: `read_once_and_reverify`는 항목별 재확인 스냅샷이며 전역 원자 시점이 아니다. 매우 큰 학급에서 provider read-time 고정이 필요하면 후속 과제로 분리한다.
- **Auth/Secret Manager 복구**: 별도 운영자 절차(도구·권한·검증) 설계가 필요하다. 이 백업은 Firestore 문서·Storage 바이트·신원 연결만 보존한다.
- **정리(보존 기간 경과 삭제)**: 백업 버킷에는 삭제 권한이 없으므로 정리 도구는 별도 운영자 작업이며, 학교 정책 확정 전에는 실행하지 않는다.
- **컬렉션 확장**: Antigravity가 `cloud/learning_extensions.py` 등으로 새 컬렉션을 추가하면 `KNOWN_COLLECTIONS`·규칙을 함께 갱신해야 누락 검사가 유지된다(해당 파일은 존재를 전제하지 않았다).
