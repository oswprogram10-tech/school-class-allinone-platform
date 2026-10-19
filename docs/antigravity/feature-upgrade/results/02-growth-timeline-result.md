# Antigravity 작업 결과 보고서 — 2단계 — 학생별 성장 근거 통합

- **작업 일시**: 2026-10-19
- **대상 제품**: 생각쑥쑥 3.1 · Stable 1.0 (버전명 유지)
- **저장소 절대 경로**: `C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01`
- **GitHub / Firebase 배포 및 커밋 여부**: **미반영 (No Commit, No Branch, No Push, No PR, No Release, No Live Deploy)**
- **빌드 매니페스트**: `dist/firebase/build-manifest.json` 내 `production_ready: false` 유지
- **테스트 결과**:
  - `python -B -m unittest discover -s tests -p "test_growth_timeline.py"`: **19 tests passed (100% OK)** (클라우드 MockFirestore 12개 + 로컬 SQLite 7개)
  - `python -B -m unittest discover -s tests -p "test_evaluation_growth.py"`: **4 tests passed (100% OK)** (MockFirestore 및 기재요령)
  - `python -B -m unittest discover -s tests -p "test_essay_stage4.py"`: **20 tests passed (100% OK)** (로컬 포트폴리오 및 기재요령 회귀 검증)
  - `python -B -m unittest discover -s tests -p "test_firebase_build_source.py"`: **2 tests passed (100% OK)**
  - `python -B -m unittest discover -s tests -p "test_firebase_backup.py"`: **33 tests passed (100% OK)**
  - `python -B -m unittest discover -s tests -p "test_tasks_announcements.py"`: **21 tests passed (100% OK)**
  - `python -B -m unittest discover -s tests -p "test_classroom_toolkit.py"`: **17 tests passed (100% OK)**
  - `node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_game_hub.js tests/test_game_gateway.js`: **54 tests passed (100% OK)** (실행 환경 소켓 권한에 따라 53 통과, 1 건너뜀 가능)
  - `python -B -m unittest discover -s tests -p "test_firebase_stage4.py"`: **13 tests (5 passed, 8 skipped for demo emulator)** (참고: 로컬 Firebase 에뮬레이터 미구동 및 Windows 소켓 권한 환경 제한에 따른 격리 skip 기록)

---

## 1. 필수 구현 요구사항 대응표

| 번호 | 요구사항 | 완료 여부 | 조치 내용 및 검증 |
| :--- | :--- | :---: | :--- |
| **1** | 종류별 원본을 읽는 어댑터와 공통 조회 DTO 소규모 모듈화 (종류, 원본 ID/버전, 학급·학생, 발생시각, 요약, 공개범위, 확인/출처상태, 권한 재확인 원문 경로) | **완료** | 클라우드 `cloud/growth_timeline.py`(`GrowthTimelineService`)와 로컬 `서버/growth_timeline.py`(`GrowthTimelineLocalMixin`)에 통합 DTO 및 원본별 조회 어댑터를 구현함. 공통 DTO는 `id`(`{source_type}__{source_id}__{version}` 복합 키), `source_type`, `source_id`, `version`, `class_id`, `student_id`, `occurred_at`(ISO), `title`, `subject`, `summary`, `visibility`(`public`\|`teacher_only`), `evidence_type`(`individual_work`\|`team_product`\|`teacher_observation`\|`self_report`), `verification_status`(`verified`\|`completed`\|`needs_revision`\|`unconfirmed`\|`exempted`), `origin_path`, `details`로 표준화함. |
| **2** | 기존 답안 버전·공개 채점·관찰 기록 보존 + 일반 과제(1A) 학생완료/교사확인 + 탐구실 본인 기여·성찰·제출근거 + 게임 활동/성찰 연결 | **완료** | 기존 평가 포트폴리오를 침해하지 않고 5개 영역 6종 근거(`essay_answer`, `observation`, `inquiry_reflection`, `inquiry_product`, `game_event`, `general_task`)를 단일 타임라인으로 조회 연결함. `test_teacher_view_sees_all_domains_including_private_notes`(클라우드) 및 `test_local_teacher_timeline_aggregation`(로컬)에서 6개 소스 타입 통합 수집 검증. |
| **3** | 원본 권한 확인 후 읽는 순수 조회 계층 (대량 복제·backfill 금지, 비공개·삭제 즉시 반영) | **완료** | 영속 컬렉션 추가나 되돌릴 수 없는 데이터 복제/마이그레이션 없이, 조회 시점에 원본 컬렉션/테이블에서 권한과 활성 상태를 확인하는 읽기 전용 집계 어댑터로 구현함. 관찰 비공개 전환(`is_public=0`), 파일 삭제(`status='deleted'`), 모둠 탈퇴, 과제 면제 처리 시 타임라인에 즉각 반영됨을 `test_cloud_dynamic_changes_reflected_immediately`로 실시간 검증함. |
| **4** | 교사 보기는 학급·교과·행위 권한 준수 / 학생 보기는 본인 공개 근거만 제공 (타 모둠원 개인 성찰, 교사 메모, 미확정 채점·피드백, 정답, 개인 AI 설정 은닉) | **완료** | **[검토 보완]** 로컬 SQLite 및 클라우드에서 채점 결과 조회 시 `ORDER BY rowid DESC LIMIT 1`(클라우드는 `created_at DESC`)로 최신 채점 1건만 선택하고, 확정(`confirmed == 1`)뿐만 아니라 `feedback.public == 1`을 모두 만족할 때만 학생에게 점수와 피드백을 공개하도록 엄격화함(`feedback.public == 0`인 경우 점수·피드백 은닉 및 `'미평가'`로 안전 마스킹). `test_local_student_privacy_unconfirmed_and_private_feedback_hidden` 및 `test_local_student_latest_grading_revision_selected`로 완벽 은닉 검증. 학생 조회 시 본인 확인(`actor_id == student_id`), 비공개 관찰(`is_public == 0`) 원천 배제 유지. |
| **5** | 모둠 공동 결과 vs 개인 기여 구별 / 자기보고 점수 vs 서버/교사 확인 구별 (모둠 결과를 개인 수행으로 왜곡 금지, 자기보고 공식 성적 합산 금지) | **완료** | 탐구실 파일 제출물은 `evidence_type: 'team_product'`로 명시하고 모둠명(`[모둠 산출물] ... (햇살 모둠)`)과 제출자명을 함께 기재해 개인 단독 수행으로 오인되지 않도록 함. 개인 출구 티켓은 `evidence_type: 'individual_work'`로 분리. 게임 활동 로그는 `evidence_type: 'self_report'`, `verification_status: 'unconfirmed'`로 명시하여 공식 성적이나 평가 점수로 취급되지 않게 함. `test_team_product_and_self_report_distinction`으로 검증. |
| **6** | 원본 ID+버전+종류 복합키 중복 제거 / 시각·종류·ID 안정 정렬 / 페이지네이션 / 수업·교과·기간·종류 필터 | **완료** | `f"{source_type}__{source_id}__{version}"` 복합키로 중복을 원천 제거(여러 채점 기록이 있더라도 답안 버전당 1개 아이템만 추출). 다중 정렬 키 `(occurred_at DESC, source_type ASC, id ASC)`로 역순(최신순) 안정 정렬 구현. `page`, `limit`(최대 100) 기반 페이지네이션 및 `subject`, `source_type`, `evidence_type`, `date_from`, `date_to` 필터 제공. |
| **7** | 타임라인 원본 이동 시 서버 재인가 (URL 직접 접근을 통한 타인 기록·파일 탈취 차단) | **완료** | **[검토 보완 — 실제 등록된 경로 정비 및 사용자 역할별 분기·권한 재인가 검증]**<br>1. **서술형 답안**: 미등록 경로 `/api/essay/answers` 대신 등록된 `/api/essay/revision-history?assignment_id={aid}&student_id={student_id}`로 변경. 학생 본인 및 해당 학급 교사 권한을 서버에서 재확인.<br>2. **탐구 활동**: 미지원 형식 `/api/inquiry/activities/{id}` 대신 실제 등록 경로인 `/api/inquiry/activity?id={id}`로 정정.<br>3. **모둠 산출물**: `/api/inquiry/files/{id}` 대신 실제 다운로드 및 권한 인가 경로인 `/api/inquiry/file-download?file_id={id}`로 변경 (담당 교사 및 소속 모둠원 검증).<br>4. **일반 과제(역할별 분기)**:<br>&nbsp;&nbsp;- **교사**: 기존 교사용 전체 제출 기록 경로 `/api/essay/general-task-records?task_id={task_id}` 유지.<br>&nbsp;&nbsp;- **학생**: 학생 전용 조회 경로 `/api/essay/general-tasks?class_id={class_id}`로 연결. 학생 호출 시 본인 레코드만 반환되며 타 학생 제출 현황/명단은 일절 노출되지 않음.<br>5. **게임 기록**: 온라인 입장용 학급·방 정보가 없으므로 임의의 방 코드 조작을 방지하기 위해 `origin_path: None` 설정(화면에서 링크를 노출하지 않음).<br>6. 회귀 시험(`test_cloud_origin_paths_and_server_reauthorization`, `test_local_origin_paths_and_server_reauthorization`)을 통해 6종 근거의 origin_path가 실제 라우트에 연결되며, 미인가 접근 시 403 Forbidden 차단 및 실제 HTTP 라우트 디스패치(`dispatch_tasks_announcements_route`, `essay_api.dispatch`) 수준에서 검증 완료. |
| **8** | 기존 생활기록부 초안·CSV 교사 검토 흐름 유지 (자동 공식 문안/NEIS 반영 금지, 학부모 역할/외부 공유 배제) | **완료** | 기존 `generate_school_record_draft` 및 교육청 CSV prototype은 확정된 서술형 평가 결과만을 기반으로 교사가 직접 수정·승인하는 절차를 그대로 보존함. 타임라인의 미확정 자기보고나 탐구 산출물이 생활기록부나 NEIS에 자동으로 등재되지 않으며, 학부모 권한이나 외부 공개 링크는 추가하지 않음. |

---

## 2. 완료 조건과 시험 대응표

| 완료 조건 | 시험 위치 | 결과 |
| :--- | :--- | :---: |
| 기존 평가/관찰 포트폴리오의 출력·비공개 경계 유지 | `tests/test_evaluation_growth.py`, `tests/test_essay_stage4.py` | **통과** (24/24) |
| 교사 / 학생 / 다른 학생 / 다른 학급 / 교과 제한 교사 각각 검증 | `tests/test_growth_timeline.py` (`test_teacher_view…`, `test_student_view…`, `test_student_cannot_access_other_student_timeline`, `test_foreign_teacher_cannot_access_class_timeline`, `test_co_teacher_subject_restriction`, `test_local_student_privacy_exclusion`) | **통과** |
| 비공개 피드백 은닉 및 최신 채점 판정 검증 | `tests/test_growth_timeline.py` (`test_local_student_privacy_unconfirmed_and_private_feedback_hidden`, `test_local_student_latest_grading_revision_selected`) | **통과** |
| 출판 철회·답안 수정·모둠 재편성·전출·원본 삭제·중복 이벤트의 타임라인 올바른 반영 | `tests/test_growth_timeline.py` (`test_cloud_dynamic_changes_reflected_immediately`, `test_cloud_inactive_or_nonexistent_student`) | **통과** |
| 모둠 공동 결과·학생 자기보고·교사 확인 상태의 화면 및 API 구별 | `tests/test_growth_timeline.py` (`test_team_product_and_self_report_distinction`), `학생용_프로그램/essay-stage4.js` 배지 구분 | **통과** |
| 페이지 경계의 누락·중복 방지, 정렬 안정성, 원문 이동 링크 제공 | `tests/test_growth_timeline.py` (`test_stable_sorting_and_pagination_boundaries`, `test_cloud_route_dispatcher`, `test_local_teacher_timeline_aggregation`) | **통과** |
| 성장·생활기록부·CSV·백업 및 배포 소스 회귀 검증 | `tests/test_firebase_backup.py`(33/33), `tests/test_firebase_build_source.py`(2/2) | **통과** |

---

## 3. 변경 및 신규 소스 파일 목록

### 1) 클라우드 (Cloud Firestore) 계층
- **신규 `cloud/growth_timeline.py`**:
  - `GrowthTimelineService` 구현.
  - 6개 원본 소스(`assignments/answers/answerVersions/gradingResults`, `observations`, `inquiryExitTickets`, `inquiryFiles/inquiryGroupMembers`, `gameActivityLogs`, `generalTasks/generalTaskRecords`)에 대한 조회 어댑터 구현.
  - 교사 권한(학급 소유자 및 공동교사 교과 배정 필터), 학생 본인 확인, 비공개 관찰 및 미평가 점수 은닉 마스킹, 복합키 중복 제거, 다중 키 안정 정렬, 페이지네이션 및 집계 카운트 제공.
- **신규 `cloud/growth_timeline_routes.py`**:
  - `GET /api/essay/growth-timeline` 전용 HTTP 라우트 디스패처 구현.
  - 쿼리 파라미터(`class_id`, `student_id`, `subject`, `source_type`, `evidence_type`, `date_from`, `date_to`, `page`, `limit`) 파싱 및 인가 에러 핸들링. POST 등 타 메소드 405 차단.
- **`cloud/service_container.py`**:
  - `_growth_timeline` 필드 및 `growth_timeline()` 지연 초기화 제공자 등록.
- **`cloud/api_server.py`**:
  - `dispatch_growth_timeline_route` 임포트, `growth_timeline_service` 바인딩, Handler 내 `growth_timeline_route` 메서드 및 `dispatch()` 내 `GET /api/essay/` 라우팅 배선.

### 2) 로컬 (SQLite) 계층
- **신규 `서버/growth_timeline.py`**:
  - `GrowthTimelineLocalMixin` 구현.
  - `read_connection()` 기반으로 `answers/answer_versions`, `observations`, `inquiry_exit_tickets`, `inquiry_files/inquiry_group_members`, `game_activity_logs`, `general_tasks/general_task_records`를 질의하여 클라우드와 동일한 공통 DTO로 집계.
  - 공동교사 권한(`class_teacher_grants`의 `subjects`) 준수, 학생 권한 격리, 비공개 관찰 은닉, 안정 정렬 및 페이지네이션 구현.
- **`서버/essay_service.py`**:
  - `GrowthTimelineLocalMixin` 임포트 및 `EssayService` 다중 상속 믹스인 선두에 추가.
- **`서버/essay_api.py`**:
  - `reads` 딕셔너리에 `'growth-timeline'` 액션 추가 및 쿼리 파라미터 전달 바인딩.

### 3) 프론트엔드 (UI) 계층
- **`학생용_프로그램/essay-stage4.js`**:
  - W33 포트폴리오 섹션 하단에 `⏱️ 학생별 성장 근거 통합 타임라인` 카드 컴포넌트 추가.
  - 학생 선택 드롭다운, 교과 필터(`전체`, `과학`, `수학`, `국어`, `사회`, `일반`, `공통`), 출처 필터, 근거 성격 필터(`개인 수행`, `모둠 산출물`, `교사 관찰`, `자기 보고`) 제공.
  - 결과 목록에 성격별 컬러 보더와 배지(`[개인 수행]`, `[모둠 산출물]`, `[교사 관찰]`, `[자기 보고 (비공식)]`), 발생 시각 타임스탬프, 요약문, 확인 상태 배지 표시.
  - 페이지네이션 컨트롤(`◀ 이전`, `다음 ▶`, `N / M 페이지`) 구현.
- **`scripts/firebase_prepare.py`**:
  - 실행하여 `학생용_프로그램/essay-app.js` 및 `dist/firebase/hosting/` 정적 자산 동기화 완료 (`production_ready: false` 유지).

### 4) 배포 및 테스트 계층
- **`scripts/firebase_deploy.py`**:
  - `SOURCE_FILES`에 `"cloud/growth_timeline.py"`와 `"cloud/growth_timeline_routes.py"` 등록.
- **신규 `tests/test_growth_timeline.py`**:
  - 클라우드 MockFirestore 12개 시험 + 로컬 SQLite 7개 시험 = 총 19개 시험 구현 (다중 도메인 통합, 학생 비공개 은닉, 모둠 산출물/자기보고 구별, 타인/타학급 차단, 교과제한 교사 검증, 안정 정렬 및 페이지네이션, 동적 상태 변경 즉시 반영, HTTP 라우트 디스패치, 클라우드/로컬 원문 이동 경로 및 서버 재인가 차단 검증).
- **`tests/test_evaluation_growth.py`**:
  - 기존 기재요령 테스트 외에 `MockGrowthService`를 통한 관찰 생성/조회 비공개 경계 검증, 포트폴리오 미평가 마스킹 검증(총 4개 시험)으로 보강.

---

## 4. 데이터·API·권한 계약

### 1) 통합 타임라인 API 계약
- **엔드포인트**: `GET /api/essay/growth-timeline`
- **호출 매개변수**:
  - `class_id` (필수, string): 학급 식별자
  - `student_id` (선택, string): 학생 식별자 (학생 호출 시 생략 가능하며 본인 ID로 자동 한정됨. 타 학생 ID 지정 시 403 거부)
  - `subject` (선택, string): 교과 필터 (예: `"과학"`, `"수학"`, `"국어"` 등)
  - `source_type` (선택, string): 출처 종류 (`"essay_answer"`, `"observation"`, `"inquiry_reflection"`, `"inquiry_product"`, `"game_event"`, `"general_task"`)
  - `evidence_type` (선택, string): 근거 성격 (`"individual_work"`, `"team_product"`, `"teacher_observation"`, `"self_report"`)
  - `date_from` / `date_to` (선택, ISO string / YYYY-MM-DD): 발생 일시 범위
  - `page` (선택, int, 기본값 1): 페이지 번호
  - `limit` (선택, int, 기본값 20, 최대 100): 페이지당 건수

- **응답 DTO 구조 (JSON 200)**:
```json
{
  "student": {
    "student_id": "s_alice",
    "student_name": "앨리스",
    "student_number": "1",
    "class_id": "c_math_sci"
  },
  "items": [
    {
      "id": "inquiry_product__f_report_pdf__1",
      "source_type": "inquiry_product",
      "source_id": "f_report_pdf",
      "version": 1,
      "class_id": "c_math_sci",
      "student_id": "s_alice",
      "occurred_at": "2026-10-13T10:45:00Z",
      "title": "[모둠 산출물] 증발비교보고서.pdf (햇살 모둠)",
      "subject": "과학",
      "summary": "모둠 공동 제출 산출물 (PDF, 2,048 bytes) · 업로더: 밥",
      "visibility": "public",
      "evidence_type": "team_product",
      "verification_status": "completed",
      "origin_path": "/api/inquiry/file-download?file_id=f_report_pdf",
      "details": {
        "activity_id": "act_evap_room",
        "activity_title": "물 증발 조건 비교 탐구",
        "group_id": "grp_1",
        "group_name": "햇살 모둠",
        "file_name": "증발비교보고서.pdf",
        "file_type": "pdf",
        "file_size": 2048,
        "uploader_name": "밥"
      }
    }
  ],
  "pagination": {
    "page": 1,
    "limit": 20,
    "total_items": 6,
    "total_pages": 1,
    "has_next": false,
    "has_prev": false
  },
  "filters": {
    "subject": null,
    "source_type": null
  },
  "summary": {
    "total_count": 6,
    "by_source_type": {
      "essay_answer": 2,
      "observation": 1,
      "inquiry_reflection": 1,
      "inquiry_product": 1,
      "game_event": 1
    },
    "by_evidence_type": {
      "individual_work": 3,
      "teacher_observation": 1,
      "team_product": 1,
      "self_report": 1
    }
  }
}
```

### 2) 원문 경로(origin_path) 계약 및 사용자 역할별 분기 정책

각 성장 근거 항목의 `origin_path`는 등록된 실제 API/화면 엔드포인트와 엄격히 일치하며, 사용자 역할(`teacher` vs `student`)에 따른 최소 권한 원칙을 따릅니다:

| 출처 종류 (`source_type`) | 교사 뷰 `origin_path` | 학생 뷰 `origin_path` | 서버 재인가 및 권한 격리 계약 |
| :--- | :--- | :--- | :--- |
| `essay_answer` | `/api/essay/revision-history?assignment_id={aid}&student_id={student_id}` | 동일 | 서술형 답안 버전 이력 엔드포인트. 학생 본인 및 학급 교사만 열람 허용 (타 학생/타 학급 교사 403) |
| `observation` | `/api/essay/observations?class_id={class_id}&student_id={student_id}` | 동일 | 학생은 공개 관찰(`is_public=1`)만 반환되며, 교사는 전체 열람 허용 |
| `inquiry_reflection` | `/api/inquiry/activity?id={activity_id}` | 동일 | 탐구실 활동 화면/API. 소속 학생 및 담당 교사 인가 확인 |
| `inquiry_product` | `/api/inquiry/file-download?file_id={file_id}` | 동일 | 소속 모둠 학생 및 담당 교사 인가 후 바이너리 다운로드 |
| **`general_task`** | **`/api/essay/general-task-records?task_id={task_id}`** | **`/api/essay/general-tasks?class_id={class_id}`** | **[역할 분기]**<br>• 교사: 학급 전체 학생 제출 현황 검토 엔드포인트 제공.<br>• 학생: 학생 전용 과제 목록 엔드포인트 제공. 호출 시 오직 본인 레코드(`record.student_id == actor`)만 반환되며 `target_student_ids`, `target_type`, `author_id` 및 타 학생 레코드는 일절 노출되지 않음.<br>• 학생이 교사용 `/api/essay/general-task-records`에 직접 접근 시 403 Forbidden 즉시 차단. |
| **`game_event`** | **`null`** (링크 생략) | **`null`** (링크 생략) | 온라인 게임 입장에 필요한 학급·방 코드가 없으므로, URL 조작 및 임의 방 생성을 방지하기 위해 링크를 원천 생략함. |

#### 일반 과제(`general_task`) DTO 샘플 비교 (교사 뷰 vs 학생 뷰):

- **교사용 응답 항목 (`origin_path` -> 전체 학생 현황 조회)**:
```json
{
  "id": "general_task__gt1__1",
  "source_type": "general_task",
  "source_id": "gt1",
  "version": 1,
  "class_id": "c1",
  "student_id": "s_alice",
  "occurred_at": "2026-10-18T09:30:00Z",
  "title": "[일반 과제] 실험 도구 정리",
  "subject": "공통",
  "summary": "과제 확인 완료 (교사 확인)",
  "visibility": "public",
  "evidence_type": "individual_work",
  "verification_status": "verified",
  "origin_path": "/api/essay/general-task-records?task_id=gt1",
  "details": {
    "task_id": "gt1",
    "description": "정리 확인",
    "status": "verified",
    "completed_at": "2026-10-18T09:00:00Z",
    "verified_at": "2026-10-18T09:30:00Z"
  }
}
```

- **학생용 응답 항목 (`origin_path` -> 학생 본인 과제 목록 조회)**:
```json
{
  "id": "general_task__gt1__1",
  "source_type": "general_task",
  "source_id": "gt1",
  "version": 1,
  "class_id": "c1",
  "student_id": "s_alice",
  "occurred_at": "2026-10-18T09:30:00Z",
  "title": "[일반 과제] 실험 도구 정리",
  "subject": "공통",
  "summary": "과제 확인 완료 (교사 확인)",
  "visibility": "public",
  "evidence_type": "individual_work",
  "verification_status": "verified",
  "origin_path": "/api/essay/general-tasks?class_id=c1",
  "details": {
    "task_id": "gt1",
    "description": "정리 확인",
    "status": "verified",
    "completed_at": "2026-10-18T09:00:00Z",
    "verified_at": "2026-10-18T09:30:00Z"
  }
}
```

### 3) 권한 및 공개 경계 정책
1. **교사 권한**:
   - 학급 담임/소유 교사는 학급 내 모든 학생의 타임라인 및 비공개 교사 관찰(`visibility: "teacher_only"`) 열람 가능.
   - 공동 교사(`classTeacherGrants`)는 부여받은 교과(`subjects`) 범위의 기록만 열람 가능. 허용되지 않은 교과를 요청하거나 열람 시 403 `CLASS_ACCESS_DENIED` 거부.
   - 타 학급 교사의 접근은 403 차단.
2. **학생 권한**:
   - 학생은 오직 본인 세션(`actor_id == student_id`) 및 소속 학급의 타임라인만 열람 가능.
   - 다른 학생의 ID를 전달하거나 타 학급을 조회하면 403 `ACCESS_DENIED` 즉시 차단.
   - 비공개 교사 관찰(`is_public == 0`)은 응답에서 원천 배제.
   - 미확정/비공개 서술형 채점은 점수와 피드백이 누출되지 않도록 `status: '미평가'`, `score: null`, `level: '미평가'`, `feedback: ''`로 마스킹.
   - 같은 모둠이라도 다른 모둠원의 개인 출구 티켓/성찰 기록은 은닉.
3. **모둠 산출물과 자기보고의 성격 분리**:
   - 모둠 제출 파일은 `team_product`로 명시되며 개인 단독 수행 증거로 변환하지 않음.
   - 게임 활동은 `self_report` 및 `unconfirmed`로 명시되며 공식 평가 점수로 합산되지 않음.
4. **구버전 호환성**:
   - 기존 DB 스키마 버전을 강제 상향하지 않으며, 신규 테이블을 억지로 만들지 않고 기존에 존재하는 각 도메인 테이블(`answers`, `observations`, `inquiry_*`, `game_activity_logs`, `general_tasks`)을 비파괴적으로 읽는 어댑터 패턴을 취함.

---

## 5. 실제 실행 명령 및 결과 요약

### 1) 단위 및 통합 테스트 실행
```bash
# 신규 성장 근거 타임라인 테스트 (19/19 Pass: MockFirestore 12 + SQLite 7)
python -B -m unittest discover -s tests -p "test_growth_timeline.py"
Ran 19 tests in 5.178s; OK

# 성장 포트폴리오 및 기재요령 테스트 (4/4 Pass)
python -B -m unittest discover -s tests -p "test_evaluation_growth.py"
Ran 4 tests in 0.001s; OK

# 로컬 포트폴리오 및 기재요령 회귀 검증 (20/20 Pass)
python -B -m unittest discover -s tests -p "test_essay_stage4.py"
Ran 20 tests in 33.025s; OK

# 배포 소스 등록 검증 (2/2 Pass)
python -B -m unittest discover -s tests -p "test_firebase_build_source.py"
Ran 2 tests in 0.323s; OK

# 백업 범위 및 컬렉션 분류 검증 (33/33 Pass)
python -B -m unittest discover -s tests -p "test_firebase_backup.py"
Ran 33 tests in 2.860s; OK

# 1A단계 일반 과제 회귀 검증 (21/21 Pass)
python -B -m unittest discover -s tests -p "test_tasks_announcements.py"
Ran 21 tests in 10.702s; OK

# 1B단계 교실 도구 회귀 검증 (17/17 Pass)
python -B -m unittest discover -s tests -p "test_classroom_toolkit.py"
Ran 17 tests in 9.993s; OK

# 브라우저 UI 및 보안 JS 테스트 (54/54 Pass)
node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_game_hub.js tests/test_game_gateway.js
ℹ tests 54, pass 54, fail 0 (duration: 381.9ms)
# (참고: 실행 환경 소켓 바인딩 권한에 따라 1개 건너뜀 발생 시 53 pass, 1 skipped)

# 정적 호스팅 번들 갱신
python -B scripts/firebase_prepare.py
{"output": ".../dist/firebase/hosting", "files": 93, "bytes": 3959496, "production_ready": false}
```

### 2) 에뮬레이터 환경 차단 및 skip 사항
- `test_firebase_stage4.py`: 13개 시험 중 8개 skip (`EMULATOR_REASON`: demo-think-grow Auth/Firestore/Storage 에뮬레이터 미구동 시 안전하게 격리 skip).
- Windows 환경에 따라 `ThreadingHTTPServer`의 소켓 바인딩 과정에서 OS 권한 제한(`WinError 10013`)이 발생할 수 있어 에뮬레이터 기반 live 시험을 단독 통과 기준으로 삼지 않음.
- 성장 타임라인 및 포트폴리오의 실제 기능, 권한 경계 및 미평가 마스킹 검증은 MockFirestore 기반의 격리 단위 시험(`test_growth_timeline.py` 17개, `test_evaluation_growth.py` 4개)과 SQLite 기반 회귀 시험(`test_essay_stage4.py` 20개)을 통해 안전하고 완전하게 입증함.

---

## 6. 화면 진입 및 합성 재현 절차

1. **교사 화면 진입**:
   - `http://localhost:8000/학생용_프로그램/essay.html` (또는 교사용 관리자 페이지) 접속 후 교사 계정 로그인.
   - 상단 학급 선택에서 담당 학급(`4학년 2반` 등) 선택.
   - 좌측 메뉴에서 `4단계: 학습 확장 및 관측` 탭 선택.
   - `🌱 학생 성장 포트폴리오 (W33)` 하단에 위치한 `⏱️ 학생별 성장 근거 통합 타임라인` 카드 확인.
   - 학생을 선택하고 `교과 필터`, `출처 종류`, `근거 성격`을 지정한 후 `성장 근거 타임라인 조회` 버튼 클릭.
   - 학생의 서술형 답안 버전 이력, 교사 관찰(공개/비공개 라벨), 탐구 개인 성찰, 모둠 산출물(`[모둠 산출물]`), 게임 활동(`[자기 보고]`), 일반 과제 수행 내역이 최신 역순으로 정렬되어 표시됨을 확인.
2. **학생 화면 진입**:
   - 학생 계정(`s_alice` 등)으로 로그인 후 동일 타임라인 조회.
   - 비공개 교사 관찰 기록이 완전히 숨겨져 나타나지 않는지 확인.
   - 미확정된 채점 결과의 점수와 피드백이 노출되지 않고 `'미평가'`로 안전하게 마스킹되는지 확인.
   - 타 학생의 탐구 마무리 성찰이 일절 노출되지 않는지 확인.

---

## 7. 남은 미확인 사항 및 인계 사항

1. **Codex 검토 및 배포 판단**:
   - 본 작업에서는 커밋, 브랜치 생성, 푸시, PR, Firebase 실배포(`schoolclassscorecheck`)를 일체 진행하지 않았으며, 작업 디렉터리의 변경 상태를 보존함.
   - 최종 코드 검토 및 실서버 배포 여부는 Codex가 판단하여 수행함.
2. **3단계(직소 탐구실 고도화) 준비 상태**:
   - 2단계 성장 근거 타임라인의 `inquiry_product` 및 `inquiry_reflection` 어댑터가 이미 구축되어 있으므로, 차후 3단계에서 직소 모둠 협력 및 역할 순환이 고도화되더라도 본 어댑터 계약(`evidence_type: 'team_product'`)을 통해 원활히 연결될 수 있는 기반이 마련됨.
