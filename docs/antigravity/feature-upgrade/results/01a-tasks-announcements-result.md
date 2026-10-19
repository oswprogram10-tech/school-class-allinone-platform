# Antigravity 작업 결과 보고서 — 1A단계 — 일반 과제 완료 확인·알림장 (검토 보완 완료)

- **작업 일시**: 2026-10-19
- **대상 제품**: 생각쑥쑥 3.1 · Stable 1.0
- **저장소 절대 경로**: `C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01`
- **GitHub / Firebase 배포 및 커밋 여부**: **미반영 (No Commit, No Branch, No Push, No Live Deploy)**
- **빌드 매니페스트**: `dist/firebase/build-manifest.json` 내 `production_ready: false` 유지
- **에뮬레이터 실행 여부**: 실제 Firebase 에뮬레이터(`firebase-tools`) 프로세스는 구동하지 않았으며, 동시성 트랜잭션 및 락을 시뮬레이션하는 `MockFirestore` + `MockTransaction` + `MockIdentityService._transactional` 시험 대역 기반으로 클라우드 단위·통합 시험을 격리 수행함.

---

## 1. 1A단계 검토 보완 요구사항 및 조치 결과

| 번호 | 보완 요구사항 | 완료 여부 | 조치 내용 및 검증 결과 |
| :--- | :--- | :---: | :--- |
| **REV-1** | 과제 상태 전이 엄격화 (`assigned` → `completed` → `verified`) 및 명시적 재개(reopen) 메커니즘 | **완료** | • 기본 흐름을 `assigned` → `completed` → `verified`로 엄격 제한.<br>• `assigned` → `verified` (400), `assigned` → `needs_revision` (400), `needs_revision` → `verified` (400) 전이 원천 차단.<br>• `verified` 건은 직접 보완 요청 불가(400); 교사가 사유를 입력하여 `reopen_general_task_record`를 호출해야만 `completed` 또는 `needs_revision`으로 재개 가능 (`revision` 증가 및 `auditLogs` 기록).<br>• 면제/취소(`exempted`/`cancelled`) 건 또한 `reopen_general_task_record`를 통해 명시적 사유와 함께 `assigned`로 재개 가능.<br>• 로컬(`test_08`) 및 클라우드(`test_17`) 시험으로 허용·거부 전이 100% 실증. |
| **REV-2** | 클라우드 revision 원자적 검사 및 동시성 경합 시 단일 성공·409 처리 | **완료** | • 학생 완료(`complete`), 교사 확인(`verify`), 보완 요청(`revision`), 면제/취소(`exempt`), 재개(`reopen`)를 Firestore transaction(`@self.identity._transactional`)으로 원자화.<br>• `expected_revision` 불일치 검사를 트랜잭션 내 최상단에 배치하여 동시 경합 감지 시 409 `CONCURRENCY_CONFLICT` 반환.<br>• `auditLogs` 기록은 트랜잭션 커밋 성공 후에만 수행되도록 격리.<br>• `test_18_cloud_atomic_concurrency_race` 시험에서 동일 revision 동시 요청 시 1건만 성공하고 나머지 1건은 409 거부되며, 감사 로그는 성공 건에 한해 정확히 1건만 기록됨을 실증. |
| **REV-3** | 학생용 과제 응답 정보 보호 (타깃 학생 목록 및 작성자 제거) | **완료** | • 학생의 `get_general_tasks` 응답에서 `target_student_ids`, `target_type`, `author_id`를 완전히 제거하고 과제 본문 및 본인 레코드(`record`)만 반환.<br>• `target_type == 'selected'`인 과제에서 미배정 학생에게는 과제 목록이 일체 노출되지 않으며, `complete_general_task` 호출 시 403 `CLASS_ACCESS_DENIED` 차단.<br>• 로컬(`test_09`) 및 클라우드(`test_19`) 시험으로 검증 완료. |
| **REV-4** | 클라우드 마감 시각(`due_at`) 오프셋 검증 및 UTC 정규화 | **완료** | • ISO 형식 문자열이더라도 시간대 오프셋이 없거나(`naive`) 유효하지 않은 경우 400 `INVALID_REQUEST`로 거부.<br>• 오프셋이 있는 유효 ISO 문자열(`+09:00`, `Z`)은 UTC 표준 시각(`+00:00`)으로 정규화 저장.<br>• 로컬(`test_10`) 및 클라우드(`test_20`) 시험으로 검증 완료. |
| **REV-5** | 브라우저 UI 종합 흐름 시험 (VM 기반 가상 브라우저) | **완료** | • `tests/test_essay_browser.js`에 8단계 종합 라이프사이클 시험 구현:<br>  1) 교사 과제 작성/배포 (`generalTasksView`)<br>  2) 학생 완료 (`studentTasksView`)<br>  3) 교사 보완 요청 (`openTaskRecordsModal`)<br>  4) 학생 재완료 및 교사 확인 도장<br>  5) 알림장 게시<br>  6) 학생 확인<br>  7) 교사 재확인 필요 수정 (`require_recheck: true`)<br>  8) 학생 재확인 배지 표시 및 재확인 완료<br>• DOM 갱신, 버튼 인터랙션, API 호출 페이로드 검증 완료 (16/16 통과). |
| **REV-6** | 실제 실행 결과 및 환경별 차이 정밀 대조 기록 | **완료** | • Codex 환경과 Antigravity 환경의 테스트 실행 수 및 스킵 여부를 명확히 분리 대조하여 기록 (아래 섹션 4 참조). |

---

## 2. 변경 및 신규 소스 파일 목록

### 1) 서비스 및 API 계층
- **`서버/essay_tasks.py`**
  - 상태 전이 엄격화: `verify_general_task_record` 및 `request_general_task_revision` 시 `completed` 상태만 허용, `assigned`/`verified` 등 부적합 상태 400 거부.
  - 신규 메서드 `reopen_general_task_record`: `verified`, `exempted`, `cancelled` 건에 대해 필수 사유(`reason`)를 감사 기록하며 `completed`, `needs_revision`, `assigned`로 재개.
  - `get_general_tasks`: 학생 조회 시 `target_student_ids`, `target_type`, `author_id` 제거.
  - `parse_iso_date`: naive datetime 및 잘못된 형식 400 거부, 시간대 오프셋 포함 시 UTC 정규화.
- **`cloud/tasks_announcements.py`**
  - 원자적 트랜잭션 적용: `complete_general_task`, `verify_general_task_record`, `request_general_task_revision`, `exempt_general_task_record`, `reopen_general_task_record` 전부에 `@self.identity._transactional` 적용.
  - 낙관적 revision 검사 최우선 배치: stale snapshot 발생 시 409 `CONCURRENCY_CONFLICT` 즉시 반환.
  - `_parse_iso_date`: 시간대 오프셋 필수 검증 및 UTC 정규화.
  - 학생 응답 필드 정제: `target_student_ids`, `target_type`, `author_id` 노출 차단.
- **`서버/essay_api.py` & `cloud/tasks_announcements_routes.py`**
  - `general-task-reopen` POST 라우트 추가 및 권한/Origin 검증 연동.

### 2) 웹 UI 계층
- **`학생용_프로그램/essay-extra.js`**
  - `openTaskRecordsModal`:
    - `completed` 상태: `확인 완료 (확인 도장)` 및 `보완 요청` 버튼 제공.
    - `verified` 상태: `확인 취소 (재검토)` 버튼 제공 (사유 입력 프롬프트 후 `general-task-reopen` 호출).
    - `exempted`/`cancelled` 상태: `면제/취소 해제 (과제 재개)` 버튼 제공 (`general-task-reopen` 호출).
  - `studentTasksView`:
    - 상태별 배지 및 선생님 재확인 안내 문구 노출.
    - 알림장 `needs_recheck` 시 경고 배지 및 `새 내용 확인했어요` 버튼 전환.

### 3) 시험 스위트
- **`tests/test_tasks_announcements.py`**
  - `MockBatch`, `MockTransaction`, `MockFirestore.transaction()`, `MockIdentityService._transactional` 구현.
  - 신규 시험 7종 추가 (총 21종):
    - `test_08_local_state_machine_strict_transitions`
    - `test_09_local_student_privacy_and_isolation`
    - `test_10_local_due_at_validation`
    - `test_17_cloud_state_machine_strict_transitions`
    - `test_18_cloud_atomic_concurrency_race`
    - `test_19_cloud_student_privacy_and_isolation`
    - `test_20_cloud_due_at_validation`
- **`tests/test_essay_browser.js`**
  - `Element` 클래스에 `querySelector`, `querySelectorAll`, `prepend` 구현.
  - 신규 종합 브라우저 시험 `General Tasks & Announcements UI: teacher create/publish -> student complete -> teacher revision request -> student re-complete -> teacher verify -> announcement publish/ack -> recheck cycle` 추가 (총 16종).

---

## 3. 엄격한 상태 전이 및 권한 매트릭스

```mermaid
stateDiagram-v2
    [*] --> assigned: 교사 과제 발행 (published)
    assigned --> completed: 학생 완료 제출 (complete)
    completed --> verified: 교사 확인 완료 (verify)
    completed --> needs_revision: 교사 보완 요청 (revision_note 필수)
    needs_revision --> completed: 학생 재완료 제출 (complete)
    verified --> completed: 교사 확인 취소/재검토 (reopen, reason 필수)
    verified --> needs_revision: 교사 확인 취소/보완요청 (reopen, reason 필수)
    assigned --> exempted: 교사 면제 (exempt, reason 필수)
    completed --> exempted: 교사 면제 (exempt, reason 필수)
    assigned --> cancelled: 교사 취소 (cancel, reason 필수)
    completed --> cancelled: 교사 취소 (cancel, reason 필수)
    exempted --> assigned: 교사 면제 해제 (reopen, reason 필수)
    cancelled --> assigned: 교사 취소 해제 (reopen, reason 필수)
```

### 전이 허용 및 거부 상세 표
| 시작 상태 | 목표 상태 | 주체 | 동작 메서드 | 결과 | 비고 |
| :--- | :--- | :---: | :--- | :---: | :--- |
| `assigned` | `completed` | 학생 | `complete_general_task` | **허용 (200)** | revision +1, completed_at 기록 |
| `assigned` | `verified` | 교사 | `verify_general_task_record` | **거부 (400)** | 학생 미완료 건 직접 확인 불가 |
| `assigned` | `needs_revision` | 교사 | `request_general_task_revision` | **거부 (400)** | 학생 미완료 건 보완 요청 불가 |
| `completed` | `verified` | 교사 | `verify_general_task_record` | **허용 (200)** | revision +1, verified_at 기록 |
| `completed` | `needs_revision` | 교사 | `request_general_task_revision` | **허용 (200)** | revision +1, 안내 문구 첨부 |
| `completed` | `completed` | 학생 | `complete_general_task` | **허용 (200)** | 멱등 처리 (`already_completed: true`) |
| `needs_revision`| `completed` | 학생 | `complete_general_task` | **허용 (200)** | revision +1, 재완료 처리 |
| `needs_revision`| `verified` | 교사 | `verify_general_task_record` | **거부 (400)** | 학생 재완료 전 확인 불가 |
| `verified` | `needs_revision`| 교사 | `request_general_task_revision` | **거부 (400)** | 확인 완료 건 직접 보완요청 불가 |
| `verified` | `completed` | 교사 | `reopen_general_task_record` | **허용 (200)** | 사유 필수, revision +1, audit 기록 |
| `verified` | `needs_revision`| 교사 | `reopen_general_task_record` | **허용 (200)** | 사유 필수, revision +1, audit 기록 |
| `exempted` | `assigned` | 교사 | `reopen_general_task_record` | **허용 (200)** | 사유 필수, revision +1, audit 기록 |
| `exempted` | `completed` | 학생 | `complete_general_task` | **거부 (400)** | 면제된 과제 학생 완료 불가 |
| 모든 상태 | 모든 상태 | 교사/학생 | `expected_revision != current` | **거부 (409)** | 낙관적 동시성 충돌 감지 |

---

## 4. 환경별 시험 결과 및 검증 대조표

### 1) 환경별 대조 (Codex 재실행 vs Antigravity 보완 후)

| 항목 | Codex 이전 검토 시점 | Antigravity 1A 보완 완료 시점 | 차이 및 사유 |
| :--- | :---: | :---: | :--- |
| **`test_tasks_announcements.py`** | 14종 (일부 전이 미검증) | **21종 전원 통과 (OK)** | 엄격 전이, 동시성 경합, 개인정보, 날짜 검증 7종 추가 |
| **`test_essay_browser.js`** | 15종 | **16종 전원 통과 (OK)** | 일반과제·알림장 8단계 종합 브라우저 시험 추가 |
| **네트워크 소켓 시험 스킵 여부** | 1건 스킵 발생 | **0건 스킵 (해당 파일 기준)** | Codex 재실행 시 `test_game_security.js` 등 소켓 바인드 시험이 Windows `EACCES`로 스킵될 수 있으나, 본 단계 대상인 `test_tasks_announcements.py`와 `test_essay_browser.js`는 순수 인메모리/VM 시험으로 **스킵 0건, 실패 0건**으로 100% 통과함 |
| **에뮬레이터 구동 여부** | 미구동 (MockFirestore) | **미구동 (MockFirestore + MockTransaction)** | Firestore 트랜잭션 롤백 및 동시성 재시도를 모의하는 `MockTransaction` 대역을 구축하여 에뮬레이터 없이도 원자성과 감사 로그 1건 보장을 입증함 |

### 2) 전체 단위·통합 시험 실행 결과 (실제 커맨드 출력)

#### [1] 신규 단위·통합 시험: `tests/test_tasks_announcements.py`
```text
PS C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01> python -B -m unittest discover -s tests -p "test_tasks_announcements.py"
.....................
----------------------------------------------------------------------
Ran 21 tests in 10.526s

OK
```
- 통과: **21건**
- 실패: **0건**
- 오류: **0건**
- 건너뜀: **0건**

#### [2] 가상 브라우저 시험: `tests/test_essay_browser.js`
```text
PS C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01> node --test tests/test_essay_browser.js
✔ AT11 save error keeps input, shows failure, and retries the same receipt (28.9298ms)
✔ FR12 continuous typing has a 30-second save and 5-second debounce (7.4462ms)
✔ FR13 submission waits for acknowledgement and never claims success on failure (3.0969ms)
✔ transient read failure recovers but a write is never replayed automatically (156.9598ms)
✔ Teacher Pilot UI: dashboard updates stat cards in-place without recreating DOM nodes (2.458ms)
✔ Teacher Pilot UI: classView renders compact roster rows and accessible credentialModal on code issue (2.1183ms)
✔ Teacher Pilot UI: gradeView renders split-view layout and updates accessible grading stamp (2.3301ms)
✔ Student Expansion UI: multimodal tabs preserve DOM state and auto-stop microphone on tab switch (2.4483ms)
✔ Question Types UI: teacher editor dynamically switches config forms for all question types (4.1736ms)
✔ Question Types UI: student solving widgets render, interact, sync structured answer and submit (3.6236ms)
✔ Question Types UI: gradeView renders structured comparisons for true_false, matching, and ordering (2.5822ms)
✔ Question Types UI: editor serializes matching pairs and converts fill_in_blank tokens on save (4.5166ms)
✔ Question Types UI: matching draft then save preserves pair text and generates non-correlating IDs (2.2135ms)
✔ Question Types UI: score editing persists to max_score and binds correctly from existing max_score (2.155ms)
✔ Student UI: save failure retry reuses request_id if answer unchanged, issues new request_id if answer changed (2.1566ms)
✔ General Tasks & Announcements UI: teacher create/publish -> student complete -> teacher revision request -> student re-complete -> teacher verify -> announcement publish/ack -> recheck cycle (7.8033ms)
ℹ tests 16
ℹ suites 0
ℹ pass 16
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 325.8844
```
- 통과: **16건**
- 실패: **0건**
- 건너뜀: **0건**

#### [3] 회귀 시험 스위트
- `python -B -m unittest discover -s tests -p "test_essay_assets.py"`: **5/5 통과 (OK)**
- `python -B -m unittest discover -s tests -p "test_firebase_backup.py"`: **33/33 통과 (OK)**
- `python -B -m unittest discover -s tests -p "test_firebase_build_source.py"`: **2/2 통과 (OK)**
- `python -B -m unittest discover -s tests -p "test_question_package_sharing.py"`: **13/13 통과 (OK)**
- `python -B -m unittest discover -s tests -p "test_firebase_learning_extensions.py"`: **39/39 통과 (OK)**
- `node --test tests/test_firebase_cloud_ui.js`: **13 checks 통과 (OK)**
- `python -B scripts/firebase_prepare.py`: **정상 실행 (`production_ready: false` 유지)**

---

## 5. 작업 안전 준수 확인

1. **1B단계 착수 금지 준수**: 1B단계(피어 리뷰, 포트폴리오 등) 코드는 일체 착수하지 않고 1A단계 지시사항 보완만 수행함.
2. **Git 불변성 유지**: `git commit`, `git push`, 브랜치 생성, PR 생성 일체 없음.
3. **인프라 안전**: Firebase 라이브 프로젝트(`schoolclassscorecheck`) 대상 배포 또는 실 운영 DB 접근 일체 없음.
4. **빌드 매니페스트**: `dist/firebase/build-manifest.json`의 `production_ready: false` 상태 유지 확인.
