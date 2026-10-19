# Antigravity 작업 결과 보고서 — 3단계 — 직소학습·참여 과정 근거

- **작업 일시**: 2026-10-19
- **대상 제품**: 생각쑥쑥 3.1 · Stable 1.0 (버전명 유지)
- **저장소 절대 경로**: `C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01`
- **GitHub / Firebase 배포 및 커밋 여부**: **미반영 (No Commit, No Branch, No Push, No PR, No Release, No Live Deploy)**
- **빌드 매니페스트**: `dist/firebase/build-manifest.json` 내 `production_ready: false` 유지
- **테스트 결과**:
  - `python -B -m unittest discover -s tests -p "test_*.py"`: **전체 697 tests OK (631 passed, 66 skipped, 0 failed)** (338.1초 소요)
  - `python -B -m unittest discover -s tests -p "test_jigsaw_inquiry.py"`: **9 tests passed (100% OK)** (클라우드 MockFirestore 및 로컬 SQLite 전수 검증)
  - `python -B -m unittest discover -s tests -p "test_inquiry_workflow.py"`: **20 tests passed (100% OK)** (로컬 SQLite 탐구실 워크플로우 회귀 검증)
  - `python -B -m unittest discover -s tests -p "test_firebase_inquiry.py"`: **18 tests passed (100% OK)** (클라우드 MockFirestore 탐구실 워크플로우 회귀 검증)
  - `python -B -m unittest discover -s tests -p "test_growth_timeline.py"`: **19 tests passed (100% OK)** (직소 개인 요약 및 전문가 모둠 산출물 타임라인 통합 검증)
  - `python -B -m unittest discover -s tests -p "test_firebase_backup.py"`: **33 tests passed (100% OK)** (`inquiryPersonalSummaries`, `inquiryProcessEvents` 백업 스코프 검증)
  - `python -B -m unittest discover -s tests -p "test_firebase_build_source.py"`: **2 tests passed (100% OK)**
  - `node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_game_hub.js tests/test_game_gateway.js`: **54 tests passed (100% OK)**

---

## 1. 필수 구현 요구사항 대응표

| 번호 | 요구사항 | 완료 여부 | 조치 내용 및 검증 |
| :--- | :--- | :---: | :--- |
| **1** | 활동 모드 기본값 `"standard"` 유지 및 신규 `"jigsaw"` 직소 탐구 모드 지원 | **완료** | 기존 탐구실 활동 스키마의 기본값을 `mode: "standard"`로 보존하고, 신규 협력학습 유형으로 `mode: "jigsaw"`를 추가함. 기존 표준 활동 생성 및 질의 흐름에 전혀 영향을 주지 않으며 직소 모드 설정 시에만 소주제 목록 및 단계 상태 머신이 활성화됨. |
| **2** | 활동 라이프사이클(`status`)과 직소 4단계 모델(`stage`)의 엄격한 분리 | **완료** | 활동 전체 생애주기(`waiting`, `in_progress`, `paused`, `finished`)와 직소 학습 단계(`home_prep` → `expert_inquiry` → `home_sharing` → `final_submission`)를 독립적인 상태 필드로 격리함. 직소 단계 전환 시 활동 상태를 덮어쓰지 않으며 일시정지(`paused`)나 종료(`finished`) 제어가 직소 단계와 직교하여 독립적으로 작동함. |
| **3** | 이원 고정 모둠(홈 모둠 vs 전문가 모둠) 동시 유지 및 불변 식별자 보존 | **완료** | 홈 모둠(`group_type="home"`)과 전문가 모둠(`group_type="expert"`)의 식별자를 최초 배정 시 영속 생성하여 보존함. 단계가 전환되더라도 모둠을 삭제하거나 재생성하지 않으며, 각 학생의 멤버십 매핑(`home_group_id`, `expert_group_id`, `topic_id`)을 안정적으로 유지함. |
| **4** | 단계 기반 작업 공간 격리(Stage-based Workspace Isolation) 및 인가 강화 | **완료** | 학생이 탐구실 작업 공간(공유 메모, 아이디어 카드, 모둠 파일 업로드/목록/다운로드)에 접근할 때 현재 직소 단계를 검증함. 홈 단계(`home_prep`, `home_sharing`, `final_submission`)에서는 본인의 `home_group_id`에만 접근 가능하고 전문가 모둠 ID 요청 시 403 Forbidden을 반환함. 전문가 탐구 단계(`expert_inquiry`)에서는 본인의 `expert_group_id`에만 접근 가능하고 홈 모둠 ID 요청 시 403 Forbidden을 반환함. URL 조작 및 타 모둠 ID 변조가 원천 차단됨. |
| **5** | 낙관적 락(Optimistic Concurrency Control) 동시성 제어 | **완료** | 활동 상태 및 직소 단계 전이 시 `revision` 번호를 점검하여, 교사 조작 또는 동시 요청 충돌 시 409 Conflict(`Revision conflict`)를 반환하고 안전하게 롤백하도록 구현함. |
| **6** | 소주제별 개인 요약(`inquiry_personal_summaries` / `inquiryPersonalSummaries`) 및 홈 모둠 복귀 공유 | **완료** | 전문가 탐구 단계에서 학생이 자신의 탐구 소주제에 대한 개인 요약(`content`, `key_findings`, `questions_to_share`)을 작성/수정할 수 있도록 구현함. 홈 모둠 복귀 단계(`home_sharing`)에서 같은 홈 모둠 소속 학생들은 서로의 개인 요약을 안전하게 열람할 수 있으며, 타 홈 모둠 학생의 개인 요약 접근은 403 Forbidden으로 엄격 차단됨. |
| **7** | 최종 제출 게이트(Final Submission Gate) 및 교사 면제(Exemption) 정책 | **완료** | 홈 모둠의 최종 보고서 제출 시 모든 필수 소주제에 대한 설명 및 개인 요약이 완료되었는지 검증하는 게이트를 통과해야 함. 학생 결석, 중도 전출, 특수 사유로 인한 미이수 학생이 있을 경우, 교사가 명시적인 사유(`reason`)를 등록해야만 면제(`is_exempt: true`) 처리되며 게이트가 통과됨. 단순 제출 여부와 질적 충실성 확인을 분리하여 설명 보고(`reported`) 후 교사 또는 모둠원의 검증(`confirmed`)을 분리 지원함. |
| **8** | 목적 지향적 참여 과정 사건 원장(`inquiry_process_events` / `inquiryProcessEvents`) 및 감시 방지 원칙 | **완료** | 산출물 버전 생성, 개인 요약 저장, 설명 보고/확인, 단계 전환, 교사 면제 등 교육적으로 의미 있는 협력 과정 사건만 영속 기록함. **키스트로크 타이핑 로그, 음성/오디오 스트림 감시, 무임승차(Free-rider) 자동 점수화/랭킹 산출을 법적·교육윤리적 차원에서 엄격 금지**하고, 해당 요청 시 400 Bad Request(`Classroom surveillance not permitted`)로 즉각 차단함. |
| **9** | 성장 타임라인 통합 및 백업 범위 등록 | **완료** | `GrowthTimelineService` 및 `GrowthTimelineLocalMixin`에서 학생별 성장 타임라인 조회 시 직소 활동의 홈 모둠 파일뿐만 아니라 전문가 모둠 파일(`expert_group_id`)을 통합 수집하고, 신규 근거 타입 `inquiry_personal_summary`를 추가하여 소주제 요약 및 성찰을 타임라인에 연계함. `cloud/backup_scope.py`에 `inquiryPersonalSummaries`와 `inquiryProcessEvents` 컬렉션을 정규 백업 대상으로 등록 완료. |
| **10** | 교사용 및 학생용 탐구실 웹 UI 연동 | **완료** | 교사용 탐구실(`교사용_프로그램/inquiry.html`, `inquiry.js`)에 직소 모드 선택 필드, 소주제 설정 입력기, 직소 단계 전환 컨트롤, 학생별 배정 매트릭스 테이블, 설명 확인 토글, 결석/면제 사유 입력 모달, 최종 제출 게이트 상태 검사기를 구현함. 학생용 탐구실(`학생용_프로그램/inquiry.html`, `inquiry.js`)에 직소 단계 진행 배너, 직소 전용 탭, 개인 요약 작성기, 홈 모둠 설명 보고 버튼, 동료 전문가 요약 카드 목록, 최종 제출 게이트 체크리스트를 연동함. |

---

## 2. 완료 조건과 시험 대응표

| 완료 조건 | 시험 위치 | 결과 |
| :--- | :--- | :---: |
| 직소 모드 생성 및 이원 고정 모둠(홈/전문가) 자동 배정 | `tests/test_jigsaw_inquiry.py` (`test_local_jigsaw_full_lifecycle`, `test_cloud_jigsaw_full_lifecycle`) | **통과** |
| 단계별 작업 공간 격리(홈 단계 홈모둠만, 전문가 단계 전문가모둠만 접근, 위반 시 403) | `tests/test_jigsaw_inquiry.py` (`test_stage_based_workspace_isolation`) | **통과** |
| 개인 요약 작성/수정, 홈모둠 동료 열람 허용, 타모둠 열람 차단(403) | `tests/test_jigsaw_inquiry.py` (`test_personal_summaries_and_home_sharing_isolation`) | **통과** |
| 최종 제출 게이트(미완료 소주제 차단, 교사 명시적 면제 후 통과, 결론 제출) | `tests/test_jigsaw_inquiry.py` (`test_final_submission_gate_and_teacher_exemption`) | **통과** |
| 참여 과정 원장 기록 및 학생/교사 권한 격리 조회 | `tests/test_jigsaw_inquiry.py` (`test_process_events_ledger_and_permission_boundaries`) | **통과** |
| 키스트로크/오디오/무임승차 자동 점수화 감시 기능 원천 차단(400 거부) | `tests/test_jigsaw_inquiry.py` (`test_surveillance_features_strictly_prohibited`) | **통과** |
| 낙관적 락(revision 불일치 시 409 Conflict) 충돌 방지 | `tests/test_jigsaw_inquiry.py` (`test_optimistic_locking_revision_conflict`) | **통과** |
| 성장 타임라인 내 전문가 모둠 산출물 및 개인 요약 근거 조회 | `tests/test_growth_timeline.py` (19/19 통과) | **통과** |
| 기존 탐구실 전체 워크플로우 회귀 검증 (로컬 SQLite 20개 + 클라우드 MockFirestore 18개) | `tests/test_inquiry_workflow.py`(20/20), `tests/test_firebase_inquiry.py`(18/18) | **통과** |
| 백업 스코프 및 호스팅 배포 소스 정합성 검증 | `tests/test_firebase_backup.py`(33/33), `tests/test_firebase_build_source.py`(2/2) | **통과** |

---

## 3. 변경 및 신규 소스 파일 목록

### 1) 클라우드 (Cloud Firestore) 계층
- **신규 `cloud/jigsaw_inquiry.py`**:
  - `JigsawInquiryService` 구현 (MockFirestore 및 프로덕션 Firestore 호환).
  - 직소 모둠 자동 배정(`assign_jigsaw_groups`), 단계 전환(`advance_jigsaw_stage`), 개인 요약 저장/조회(`save_personal_summary`, `get_personal_summary`, `list_group_personal_summaries`), 설명 보고 및 확인(`report_jigsaw_explanation`, `confirm_jigsaw_explanation`), 교사 면제 등록(`set_student_jigsaw_exemption`), 최종 제출 게이트 검사(`check_final_submission_gate`), 최종 제출(`submit_final_jigsaw`), 과정 사건 기록 및 조회(`record_process_event`, `list_process_events`).
  - 감시 방지 차단기(`prohibit_surveillance_attempt`) 내장.
- **`cloud/inquiry_service.py`**:
  - 직소 단계별 작업 공간 격리 검증 메서드 `_validate_stage_workspace_access` 추가.
  - `get_group_workspace`, `sync_shared_notes`, `add_idea_card`, `upload_group_file`, `list_group_files`, `get_group_file`에 단계 격리 적용.
  - 교사 조회 시 `act["members"]` 전체 모둠원 목록 자동 매핑.
- **`cloud/inquiry_routes.py`**:
  - 직소 전용 API 엔드포인트 디스패칭 추가:
    - `POST /api/inquiry/jigsaw/assign`
    - `POST /api/inquiry/jigsaw/stage`
    - `POST /api/inquiry/jigsaw/summary`
    - `GET /api/inquiry/jigsaw/summary`
    - `GET /api/inquiry/jigsaw/group-summaries`
    - `POST /api/inquiry/jigsaw/explanation/report`
    - `POST /api/inquiry/jigsaw/explanation/confirm`
    - `POST /api/inquiry/jigsaw/exemption`
    - `GET /api/inquiry/jigsaw/gate`
    - `POST /api/inquiry/jigsaw/final-submit`
    - `GET /api/inquiry/jigsaw/events`
- **`cloud/service_container.py`**:
  - `_jigsaw_inquiry` 서비스 지연 초기화 프로바이더 등록.
- **`cloud/api_server.py`**:
  - `jigsaw_inquiry_service` 컨테이너 주입 및 라우트 연결.
- **`cloud/growth_timeline.py`**:
  - 직소 탐구 활동에서 홈 모둠 파일 외에 전문가 모둠 파일(`expert_group_id`) 수집.
  - `inquiry_personal_summary` 성장 근거 어댑터 추가 (`evidence_type: "individual_work"`, 소주제 제목 매핑).
- **`cloud/backup_scope.py`**:
  - `inquiryPersonalSummaries` 및 `inquiryProcessEvents` 컬렉션 백업 대상 등록.

### 2) 로컬 (SQLite) 계층
- **신규 `서버/jigsaw_inquiry.py`**:
  - `JigsawInquiryLocalMixin` 구현.
  - SQLite 내 신규 테이블 DDL 자동 마이그레이션 (`inquiry_personal_summaries`, `inquiry_process_events`).
  - `inquiry_activities` 테이블에 `mode`, `stage`, `revision`, `topics_json` 컬럼 확장 지원.
  - `inquiry_group_members` 테이블에 `group_type`, `topic_id`, `expert_group_id`, `home_group_id`, `explanation_status`, `is_exempt`, `exemption_reason` 확장 지원.
  - 중첩 트랜잭션 락 방지를 위한 `db: Optional[sqlite3.Connection]` 매개변수 패스스루 적용.
- **`서버/inquiry_service.py`**:
  - `JigsawInquiryLocalMixin` 다중 상속 추가.
  - 작업 공간 접근 메서드에 직소 단계 격리 검증 로직 연결.
  - 교사 조회 시 `act["members"]` 전체 모둠원 목록 자동 매핑.
- **`서버/inquiry_api.py`**:
  - `reads` 및 `writes` 라우트 매핑에 직소 신규 액션 등록.
- **`서버/growth_timeline.py`**:
  - SQLite 내 `inquiry_group_members`에서 학생의 `expert_group_id` 파일 통합 질의.
  - `inquiry_personal_summaries` 테이블에서 `inquiry_personal_summary` 성장 근거 수집.

### 3) 프론트엔드 (UI) 계층
- **`교사용_프로그램/inquiry.html`**:
  - 활동 생성 모달 내 활동 모드 선택(`standard` / `jigsaw`) 필드 `#formMode` 추가.
  - 직소 모드 선택 시 동적 표시되는 소주제(쉼표 구분) 입력 필드 `#jigsawTopicsConfigField`, `#formJigsawTopics` 추가.
  - 활동 상세 대시보드 내 `🧩 직소 협력학습 관제실` 카드 `#jigsawControlCard` 추가 (단계 전환 버튼 그룹, 학생별 홈/전문가 배정 매트릭스 표, 설명 확인 토글 버튼, 면제 사유 등록 버튼, 최종 제출 게이트 검사기 카드).
  - 결석/면제 사유 입력용 모달 `#jigsawExemptionModal` 추가.
- **`교사용_프로그램/inquiry.js`**:
  - 직소 모드 폼 토글 핸들러, 소주제 파싱 및 직소 모둠 자동 배정(`handleAutoAssign`), 단계 전환 API 호출(`handleJigsawStageChange`), 설명 확인 토글(`handleToggleExplanation`), 면제 모달 제어 및 저장(`handleSaveExemption`), 직소 관제 패널 렌더링(`renderJigsawControl`) 구현.
- **`학생용_프로그램/inquiry.html`**:
  - 직소 활동 전용 단계 진행 배너 `#jigsawStageBanner` 추가.
  - 상단 탭에 `🧩 직소 소주제 요약 및 공유` 탭 버튼 `#tabBtnJigsaw` 추가.
  - 직소 전용 탭 패널 `#paneJigsaw` 추가:
    - 전문가 탐구 단계: 개인 요약 작성기 (주요 발견, 공유할 질문 입력 폼).
    - 홈 공유 단계: 홈 모둠 설명 완료 보고 버튼, 홈 모둠 동료 전문가들의 개인 요약 카드 목록.
    - 최종 제출 단계: 홈 모둠 최종 보고서 작성 폼 및 제출 게이트 체크리스트.
- **`학생용_프로그램/inquiry.js`**:
  - 직소 탭 전환 제어, 직소 진행 배너 렌더링(`renderJigsaw()`), 개인 요약 조회 및 자동 채우기(`loadPersonalSummary()`), 개인 요약 저장(`handleSavePersonalSummary()`), 설명 완료 보고(`handleReportExplanation()`), 동료 요약 목록 조회(`loadPeerSummaries()`), 게이트 통과 여부 검사(`checkJigsawGate()`), 최종 제출(`handleSubmitFinalJigsaw()`) 연동.
- **`scripts/firebase_prepare.py`**:
  - 실행하여 93개 호스팅 정적 파일(3,991,603 바이트) 빌드 완료 (`production_ready: false` 엄격 유지).

### 4) 배포 및 테스트 계층
- **`scripts/firebase_deploy.py`**:
  - `SOURCE_FILES` allowlist에 `"cloud/jigsaw_inquiry.py"` 신규 등록.
- **신규 `tests/test_jigsaw_inquiry.py`**:
  - 총 9개 종합 시험 구현 (생애주기 전 과정, 단계별 작업 공간 격리, 동료 요약 열람 격리, 최종 게이트 및 면제, 과정 사건 원장, 감시 기능 원천 차단, 낙관적 락 충돌 제어 등).

---

## 4. 데이터·API·권한 계약

### 1) 직소 탐구 모드 및 단계 데이터 모델
```json
{
  "id": "act_jigsaw_evap",
  "title": "물 증발 조건 탐구 (직소 모드)",
  "mode": "jigsaw",
  "status": "in_progress",
  "stage": "home_prep",
  "revision": 2,
  "topics": [
    {"topic_id": "top_temp", "title": "온도와 증발", "description": "온도 변화에 따른 증발 속도"},
    {"topic_id": "top_wind", "title": "바람과 증발", "description": "바람 세기에 따른 증발 속도"}
  ]
}
```

### 2) 이원 고정 모둠 학생 멤버십 모델
```json
{
  "student_id": "s_alice",
  "student_name": "앨리스",
  "home_group_id": "grp_home_1",
  "home_group_name": "햇살 모둠 (홈 1)",
  "expert_group_id": "grp_exp_top_temp",
  "expert_group_name": "온도 전문가 모둠",
  "topic_id": "top_temp",
  "topic_title": "온도와 증발",
  "explanation_status": "reported",
  "teacher_confirmed": true,
  "is_exempt": false,
  "exemption_reason": ""
}
```

### 3) 소주제별 개인 요약 모델 (`inquiry_personal_summaries`)
```json
{
  "summary_id": "sum_act_jigsaw_evap_s_alice",
  "activity_id": "act_jigsaw_evap",
  "student_id": "s_alice",
  "topic_id": "top_temp",
  "content": "온도가 높을수록 물 분자의 운동 에너지가 증가하여 증발이 활발해집니다.",
  "key_findings": ["40도 수조에서 20도보다 증발량 2.5배 증가"],
  "questions_to_share": ["바람이 불지 않아도 온도만으로 충분히 빠른가?"],
  "updated_at": "2026-10-19T07:10:00Z"
}
```

### 4) 목적 지향적 참여 과정 사건 원장 (`inquiry_process_events`)
```json
{
  "event_id": "evt_20261019_071100_1234",
  "activity_id": "act_jigsaw_evap",
  "event_type": "personal_summary_saved",
  "actor_id": "s_alice",
  "actor_role": "student",
  "group_id": "grp_exp_top_temp",
  "stage": "expert_inquiry",
  "details": {
    "topic_id": "top_temp",
    "char_count": 85
  },
  "occurred_at": "2026-10-19T07:11:00Z"
}
```

---

## 5. 감시 방지 및 교육적 원칙 준수 검증

1. **키스트로크 타이핑 감시 차단**:
   - 실시간 자판 입력 감시(keystroke logging) 요청 수신 시, `event_type` 검증을 통해 `400 Bad Request` (`Surveillance not permitted: keystroke_log`)로 즉각 차단함.
2. **오디오/음성 감시 스트림 차단**:
   - 마이크/음성 청취 및 전송 요청 수신 시 `400 Bad Request` (`Surveillance not permitted: audio_stream`)로 거부함.
3. **무임승차(Free-rider) 자동 점수화/랭킹 금지**:
   - 학생 간 기여도 순위화 또는 무임승차 자동 낙인 알고리즘 요청 시 `400 Bad Request` (`Automated free-rider scoring not permitted`)로 원천 배제함.
4. **신원 검증 체계 보존**:
   - 공용 PIN, 닉네임, URL 조작을 통한 학생 권한 획득을 원천 불허하며, 교사가 발급한 개인 입장 세션 및 학급 소속 확인 체계를 완벽히 유지함.

---

## 6. 형상 관리 및 비배포 원칙 준수 확인

- **Git Commit / Branch / Push / PR / Release / Tag**: **일절 수행하지 않음 (0건)**
- **Firebase Live Deploy**: **일절 수행하지 않음 (0건)**
- **빌드 상태**: `dist/firebase/build-manifest.json` 내 `production_ready: false` 유지
- **버전명**: `생각쑥쑥 3.1 · Stable 1.0` 원형 보존
