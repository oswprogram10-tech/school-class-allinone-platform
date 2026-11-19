# 카드 Z7 — 보호자: 출결·알림장 보기와 결석·지각·조퇴 알리기 (2026-11-19)

근거: `docs/design/backlog-z-plan-2026-11-19.md`의 Z7과 결정 D3.
- D3: 출결·알림장(과제 안내) 보기와 결석·조퇴 알리기까지 합니다. 보호자가 알리면 교사가 확인하고, 출결 기록에는 교사가 확인할 때만 반영합니다.
- 브랜치: `task/Z-sonnet`. Z6 뒤에서 이어 갑니다.
- 앱은 초등 전용입니다. 게임 파일은 건드리지 않습니다.
- 보호자 포털은 **온라인 전용**입니다. LAN은 바꾸지 않습니다.
- 이미 있는 운영 자료를 바꾸는 이전(migration) 작업은 하지 않습니다.

## 지금 상태 (2026-11-19 조사)
- 보호자 화면(`cloud/site/guardian.html`·`guardian.js`, 서버 `cloud/guardian_portal.py`·`guardian_engagement.py`·`guardian_routes.py`)
  - 있는 것: 홈, 주간 기록, 메시지, 가정통신문, 내 정보
  - 링크(`guardianLinks`)는 교사가 승인한 active 링크만 자료를 봅니다. `guardian_engagement._require_guardian_link`가 링크, 학급, 학생, 소속이 모두 살아 있는지 확인합니다.
- 출결(`cloud/attendance.py`)
  - 교사가 직접 입력하는 **내부 참고 기록**입니다(공식 출결 아님).
  - 문서: `attendanceRecords/{class}__{date}__{student}`
  - 상태: present·absent·late·early_leave
  - 사유나 증빙은 저장하지 않는다는 원칙이 파일 머리말에 있습니다.
- 알림장
  - `announcements`(class_id, status draft·published·archived, published_at)
  - 일반 과제 `generalTasks`와 학생별 `generalTaskRecords`
  - 둘 다 `cloud/tasks_announcements.py`에 있습니다.

## 구현 결정

### 1. 새 서버 모듈 `cloud/guardian_school_life.py` (`GuardianSchoolLifeService`)
- 생성자는 `identity`, `guardian_engagement`(링크 확인용)를 받습니다. `service_container.py`에 연결합니다.
- 보호자 쪽 읽기는 모두 `_require_guardian_link(guardian, link_id)`로 시작합니다. link는 active이고, 그 링크의 class_id·student_id만 씁니다.

#### 1-1. 보호자: 출결 보기 `GET /api/essay/guardian/attendance?link_id=&month=YYYY-MM`
- `month`가 없으면 이번 달(KST)입니다. 이번 달부터 6개월 전까지만 받고, 그 밖은 400입니다.
- 결과
  - `{"month", "days":[{"date","status","status_label"}], "counts":{absent,late,early_leave,present}, "disclaimer"}`
  - 그 달 `attendanceRecords` 가운데 `class_id`·`student_id`가 같고 `teacher_id == link.teacher_id`인 것만 씁니다.
  - 쿼리는 `where("class_id","==")` 하나로 가져와 메모리에서 거릅니다. 새 복합 색인을 만들지 않습니다. 학급 한 달 문서 수는 학생 30명 × 23일 정도입니다.
- 사유, 기록자, 변경 이력은 보이지 않습니다. `disclaimer`는 `attendance.DISCLAIMER`를 그대로 씁니다.

#### 1-2. 보호자: 알림장·과제 보기 `GET /api/essay/guardian/class-notes?link_id=`
- 알림장
  - 그 학급의 `announcements` 가운데 `status=="published"`이고 published_at이 30일 안인 것, 최신순 30개입니다.
  - 항목: title, body(앞 2000자), published_at
- 과제 안내
  - 그 학급의 `generalTasks` 가운데 published이고, 대상이 all이거나 selected에 이 학생이 있는 것입니다.
  - 마감이 없거나 마감이 14일 전 이후인 것, 마감 가까운 순으로 30개입니다.
  - 항목: title, description(앞 1000자), due_at, `student_state`
    - `student_state`는 그 학생 record의 상태를 한국어로 줄인 것입니다: '해야 함' / '완료' / '다시 하기' / '면제'
    - 점수, 교사 피드백, 다른 학생 정보는 넣지 않습니다.
- 서술형 평가 과제(assignments)는 이 카드 범위가 아닙니다.

#### 1-3. 보호자의 결석·지각·조퇴 알림: 새 모음 `guardianAbsenceNotices`
- 문서 필드
  - `id`, `link_id`, `link_revision`, `guardian_uid`, `class_id`, `student_id`, `teacher_id`(link.teacher_id)
  - `kind`: `absent` | `late` | `early_leave`
  - `date`: `YYYY-MM-DD`(KST). 오늘−7일부터 오늘+30일까지만 받습니다.
  - `time`: `HH:MM`. late·early_leave에서만 받고, 그 밖에는 None입니다. late·early_leave에서도 선택입니다.
  - `note`: 선택, 200자 이하. 제어문자는 거절합니다.
  - `status`: `submitted` | `acknowledged` | `applied` | `cancelled`
  - `revision`, `created_at`, `updated_at`, `acknowledged_at`, `acknowledged_by`, `applied_at`, `applied_by`, `cancelled_at`
- 보호자 화면에 경고문을 둡니다: "아픈 곳·진료 내용 같은 건강 정보는 적지 마세요. 자세한 사정은 선생님과 따로 이야기해 주세요."
  - 서버는 내용을 걸러 내지 않습니다. 길이만 막습니다.
- 보호자 쪽
  - `POST /api/essay/guardian/absence-notice` {link_id, kind, date, time?, note?}
    - 같은 링크로 하루(KST) 최대 5건까지 받습니다. 넘으면 429 `NOTICE_RATE_LIMIT`입니다.
    - 같은 link·date·kind로 submitted·acknowledged 상태인 알림이 이미 있으면 409입니다. 메시지: "같은 날 같은 알림이 이미 있습니다."
  - `GET /api/essay/guardian/absence-notices?link_id=`: 최근 60일 내 내 알림, 최신순
  - `POST /api/essay/guardian/absence-notice-cancel` {id, revision}
    - submitted·acknowledged만 취소할 수 있고, applied는 409입니다. 메시지: "선생님이 이미 출결에 반영했습니다. 메시지로 알려 주세요."
- 교사 쪽(학급 **대표 교사만**. `attendance._teacher_class`와 같은 기준을 씁니다. 출결은 대표 교사만 다룹니다.)
  - `GET /api/essay/absence-notices?class_id=&from=&to=`
    - 기본 범위는 오늘−7일부터 오늘+30일까지이고, 최대 62일입니다.
    - 항목: id, student_id, student_name, kind, kind_label, date, time, note, status, created_at, revision
  - `POST /api/essay/absence-notice-ack` {id, revision}: submitted → acknowledged
  - `POST /api/essay/absence-notice-apply` {id, revision, attendance_revision}
    - **출결 반영**입니다. `date <= 오늘(KST)`일 때만 됩니다. 아니면 409, 메시지: "알림 날짜가 지나야 출결에 반영할 수 있습니다."
    - 한 transaction 안에서 다음을 합니다.
      1. 알림을 다시 읽고 revision과 상태(submitted·acknowledged)를 확인합니다.
      2. 그날 출결 문서의 revision을 `attendance_revision`과 비교합니다(출결 화면이 읽은 값).
      3. 출결을 `kind`로 씁니다. `attendance.py`의 저장 규칙(문서 모양, `attendanceChanges` 한 줄, revision+1)을 그대로 따릅니다. 가능하면 `AttendanceService`에 `_write_status_tx(tx, …)` 같은 내부 함수를 떼어 `save`와 함께 씁니다.
      4. 알림을 applied로 바꿉니다.
    - 감사 기록: `absence_notice_applied`
  - 교사는 알림을 지우거나 내용을 고치지 않습니다.
- `cloud/firestore.rules`는 그대로입니다(모두 거부, 서버만 씁니다).
- **백업 범위**: `cloud/backup_scope.py`에 `CollectionRule("guardianAbsenceNotices", ((WHERE_CLASS,"class_id"),), privacy="student_work", note=…)`을 더합니다.
  - note: "guardian-submitted absence/late/early-leave notices; archived but excluded from active restore; attendance is changed only by the teacher's apply step"
  - 복원 정책은 `guardianMessages`처럼 active restore에서 뺍니다. 이 정책을 정하는 목록(같은 파일 518행 근처의 목록들, `backup_service.py`의 restore 제외 목록)을 찾아 맞춥니다.
  - 백업 범위 시험(`tests/test_firebase_backup*.py`, `test_backup_scope*.py`)이 "모든 컬렉션이 규칙을 가진다"를 검사하면 그에 맞춥니다.
- 보존: 새 모음도 학급 보존 정책을 따릅니다. 보존 정리 코드가 컬렉션 목록을 쓰면 더합니다(찾아서 보고).

#### 1-4. 경로
- 보호자 경로는 `guardian_routes.py`의 보호자 세션 쪽(GUARDIAN_GETS·보호자 POST 목록)에 더합니다.
- 교사 경로 `/api/essay/absence-notices`, `-ack`, `-apply`는 출결 경로(`cloud/attendance_routes.py`)에 같은 방식(Origin 검사, 크기 제한)으로 더합니다.

### 2. 보호자 화면 (`cloud/site/guardian.js`, `guardian.css`)
- 자녀 카드마다 탭(또는 접기) 세 개를 둡니다. 지금 보호자 화면이 쓰는 구조를 따릅니다.
  1. **출결**
     - 달 이동(이전·다음, 6개월 안)
     - 그 달의 기록 목록(날짜·상태). 결석·지각·조퇴는 강조합니다. 출석은 숫자만 요약합니다.
     - 아래에 disclaimer를 둡니다.
  2. **알림장·과제**
     - 알림장 목록(제목, 날짜, 펼치면 본문)
     - 과제 안내(제목, 마감, 아이 상태)
  3. **결석·지각·조퇴 알리기**
     - 폼
       - 종류: 라디오
       - 날짜: 기본 오늘, min·max는 서버 규칙과 같습니다.
       - 시각: 지각·조퇴일 때만 보입니다.
       - 메모: 200자, 글자 수 표시, 건강 정보 경고
     - 보내기 버튼. 성공 안내: "선생님께 알렸습니다. 선생님이 확인하면 상태가 바뀝니다."
     - 아래에 내가 보낸 알림 목록과 상태를 둡니다.
       - 상태 문구: 보냄 / 선생님 확인 / 출결 반영됨 / 취소함
       - 취소 버튼은 보냄·선생님 확인 상태에서만 보입니다.
- 링크가 pending인 자녀에게는 이 세 칸이 없습니다(지금 규칙과 같음).
- 390px 기준으로 만들고, 가로 넘침은 0이어야 합니다. 색은 guardian.css의 기존 변수나 토큰을 씁니다.

### 3. 교사 화면
- **출결 화면**(`cloud/site/cloud-attendance-teacher-ui.js`)
  - 맨 위에 '보호자 알림' 칸을 둡니다. 오늘−7일부터 오늘+30일까지의 submitted·acknowledged 알림 목록입니다.
    - 한 줄 내용: 학생, 종류, 날짜, 시각, 메모, 상태
    - 버튼: '확인'(submitted일 때) → `absence-notice-ack`
    - 버튼: '출결에 반영'(날짜가 오늘 이전일 때) → `absence-notice-apply`
      - `attendance_revision`은 그날 출결을 불러와(`attendance-day`) 그 학생의 revision을 씁니다.
      - 반영한 뒤 출결 표를 다시 불러옵니다.
  - 그날 출결 표의 학생 줄에 그날 알림이 있으면 '보호자 알림: 결석(확인 전)' 같은 작은 배지를 붙입니다.
  - 버튼을 누르기 전에는 **출결 값을 자동으로 바꾸지 않습니다.**
- **'오늘' 화면 01 처리 대기열**(온라인)
  - submitted 알림이 있으면 대기열 위에 한 줄 띠를 둡니다: "보호자 결석·지각·조퇴 알림 n건" + '출결 화면 열기'
  - Z6의 초대 띠와 같은 모양입니다.
  - 학급마다 부르지 말고, 위쪽에서 고른 학급 하나만 부릅니다. 실패하면 조용히 무시합니다.

## 건드리지 말 것
- 게임 파일, `cloud/deployment-state.json`, `graphify-out/`
- LAN 전부, Firestore 규칙
- 출결의 기존 문서 모양과 의미, 공식 출결이 아니라는 안내
- 보호자 링크 승인 규칙, 기존 보호자 화면(홈·주간 기록·메시지·가정통신문)

## 시험
- Python `tests/test_guardian_school_life.py`(새 파일). 보호자 쪽 시험(`tests/test_guardian_*.py`)의 가짜 Firestore 방식을 따릅니다.
  - 출결
    - 내 아이 기록만 나옵니다. 다른 아이와 다른 학급 기록은 빠집니다.
    - pending·revoked 링크는 403입니다.
    - 7개월 전 달은 400입니다.
  - 알림장
    - published 30일 안 것만 나옵니다. draft와 archived는 빠집니다.
    - 과제는 selected 대상에 내 아이가 없으면 빠집니다.
    - 점수와 피드백 필드가 응답에 없습니다.
  - 알림
    - 만들기, 날짜 범위(−8일, +31일은 400), time은 absent일 때 None, note 201자는 400
    - 하루 6번째는 429, 같은 날 같은 종류 중복은 409
    - 취소, applied 뒤 취소는 409
  - 교사
    - 대표 교사만 목록과 ack·apply를 할 수 있습니다. 공동 교사와 다른 교사는 403입니다.
    - apply는 미래 날짜면 409입니다.
    - apply하면 출결 문서가 kind로 바뀌고 revision이 1 늘며 `attendanceChanges`가 한 줄 생깁니다.
    - `attendance_revision`이 틀리면 409이고, 출결과 알림 모두 바뀌지 않습니다(원자성).
  - 백업 범위에 `guardianAbsenceNotices`가 있습니다.
- node `tests/test_z7_guardian_school_life.js`
  - guardian.js의 폼: 지각·조퇴일 때만 시각칸이 보입니다. 메모 글자 수가 표시됩니다. 취소 버튼은 상태에 맞을 때만 보입니다.
  - 출결 화면의 보호자 알림 칸이 버튼을 누르기 전에는 출결 값을 바꾸지 않습니다.
- 화면 캡처 `tests/capture_z7.js`
  - 보호자 화면과 교사 출결 화면을 합성 데이터로 띄웁니다. 기존 보호자 화면 캡처나 시험 방식을 찾아 따르고, 실서버 요청은 0개입니다.
  - 보호자 화면은 390px과 1280px, 교사 화면은 1280px과 390px에서 찍습니다.
  - 화면
    - `guardian-attendance`
    - `guardian-class-notes`
    - `guardian-absence-form`
    - `guardian-absence-list`
    - `teacher-attendance-notices`
    - `teacher-attendance-applied`
  - 확인 항목: 넘침 0, 반영 전후 출결 값, 상태 문구
- 기존 시험 다시 돌리기
  - 보호자 시험 전부(`tests/test_guardian*.py`, `tests/*guardian*.js`)
  - 출결 시험(`tests/test_attendance*.py`, js)
  - 백업 시험(`test_firebase_backup.py` 등 관련된 것)
  - `test_firebase_build_source.py`, `test_firebase_cloud_ui.js`, `test_utility_modules_x2.py`

## 완료 조건
- 위 시험과 캡처가 모두 통과합니다. 390px 넘침은 0입니다.
- 커밋은 `task/Z-sonnet`에 합니다. 푸시, 병합, 브랜치 전환은 하지 않습니다.
