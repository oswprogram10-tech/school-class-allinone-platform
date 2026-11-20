# 카드 Y1~Y3 — 개선 목록 중 작은 것 (2026-11-19)

출처: 남은 작업 문서의 "파트별 개선 백로그". X1~X5 위(`task/X-int`, 7da4f774)에서 이어서 한다.
앱은 초등 전용이다(학년은 초1~초6만). 게임 파일(`cloud/site/cloud-games.js`, `교사용_프로그램/edu-runner-3d/` 등)은 건드리지 않는다.
운영 데이터를 바꾸는 이전(migration)은 하지 않는다. 이미 저장된 값은 그대로 읽히게 한다.

## 공통 주의
- 교사 화면 소스는 `학생용_프로그램/essay*.js`이다. LAN과 온라인이 같이 쓴다. 온라인은 `cloud/site/*.js`가 더해진다.
- `scripts/firebase_prepare.py`의 `essay_bundle()`이 `must_replace`로 소스 문자열을 고친다. 그 문자열이 든 줄을 바꾸면 같은 커밋에서 `firebase_prepare.py`도 고친다. `python -B -m unittest discover -s tests -p "test_build_patch_anchors.py"`와 `test_firebase_foundation.py`로 확인한다.
  - essay-setup.js 쪽 고정 문자열: `학교 표시 이름 (선택)`, `policyApproved.checked=savedSetup.policy.approved===true;`(뒤에 `cloudApprovalFields(pages[2],savedSetup)`를 붙임), `complete,document:{`, 저장 notice 문장.
- 전역 상수 `GRADE_OPTIONS`(초1~초6), `SUBJECT_OPTIONS`(13개 교과)는 `학생용_프로그램/essay.js:13-14`에 있다. 다른 스크립트에서도 그대로 쓸 수 있다.
- 새 화면 문구는 X4 규칙을 따른다: 개발 용어 없이 쉬운 말, 이모지 없음.
- Python 시험: `python -B -m unittest discover -s tests -p "<파일>"`. node 시험: `node --test <파일>`.

---

## Y1 — 금방 고칠 것 6가지

### Y1-1 교과 목록
- `학생용_프로그램/essay-stage4.js` 308~314행 성장 기록 "교과 필터": 고정 6개 대신 `SUBJECT_OPTIONS`를 돌며 넣는다. 그 뒤에 기존 기록이 쓰는 `일반`(라벨 '일반 (과제)')과 `공통`을 그대로 붙인다. '전체 교과'는 맨 앞에 둔다.
- `cloud/site/cloud-classroom-diagnostics-ui.js` `DIAGNOSTIC_SUBJECTS`: 도덕(`moral`)·실과(`practical`)·음악(`music`)·미술(`art`)·체육(`pe`)을 `english` 다음, `integrated` 앞에 더한다. 각각 초등에 맞는 기본 질문 한 문장을 붙인다(예: 도덕 "오늘 배운 내용과 관련해 내가 실천하고 싶은 일과 그 까닭을 써 보세요."). 먼저 서버(`cloud/` 아래 실시간 진단 처리)가 교과 키를 목록으로 막는지 확인한다. 막으면 같은 5개를 서버 목록에도 더한다.
- `cloud/site/cloud-interactive-materials-ui.js` 243·247행 근처 교과 자유 입력: 입력칸은 그대로 두고, `SUBJECT_OPTIONS`로 만든 `datalist`를 붙인다. 문항 편집기(`essay.js:3068-3071`)와 같은 방식이다.
- 건드리지 않는 것: `교사용_프로그램/index.html`의 옛 분석 화면, 게임 쪽 교과 칸, 공동 교사 권한의 교과 칸(쉼표 입력).

### Y1-2 학급 만들 때 학년 고르기
- `essay.js` 2806행 근처 `classForm`: `grade`를 `field(form,'학년','grade','','select')`로 바꾼다.
  - 첫 선택지는 `['','선택 안 함']`, 그 뒤 `GRADE_OPTIONS`이다. 값은 '1'~'6', 라벨은 '초1'~'초6'이다.
- 서버는 바꾸지 않는다. LAN과 온라인 모두 30자 문자열을 받는다. 옛 학급의 자유 입력 값은 그대로 남는다.
- 다른 곳의 학년 자유 입력(게임 쪽, 학습 과정의 학년군 datalist)은 이번 범위가 아니다.

### Y1-3 학생 명부 CSV: CP949(EUC-KR)도 읽기
- `essay.js` 2926~2955행 `fileInput.onchange` 순서:
  1. 먼저 `new TextDecoder('utf-8',{fatal:true})`로 읽는다.
  2. 실패하면 `new TextDecoder('euc-kr',{fatal:true})`로 다시 읽는다. 브라우저는 이 이름을 CP949(windows-949)로 처리한다.
  3. 둘 다 실패할 때만 지금처럼 미리보기를 지우고 오류를 보인다. 오류 문구: "CSV 파일을 읽지 못했습니다. 엑셀에서 'CSV UTF-8'로 다시 저장해 보세요."
  4. EUC-KR로 읽었으면 상태줄에 "한글(EUC-KR) 파일로 읽었습니다."를 한 줄 보인다.
- 2838행 근처 안내 문구에서 "CP949는 지원하지 않음"을 지우고 "UTF-8과 한글(EUC-KR) CSV를 읽을 수 있습니다."로 바꾼다.
- 서버는 바꾸지 않는다. 서버는 이미 문자열을 받는다.
- 시험
  - `tests/test_roster_csv_import.py` `test_client_decodes_csv_as_strict_utf8_before_any_request`(460~475행 근처): 새 순서를 확인하게 고친다. utf-8 fatal 다음에 euc-kr fatal이 오고, 둘 다 실패할 때만 오류를 낸다.
  - `tests/run_roster_csv_browser.js` 65~68행 근처: CP949 바이트가 이제 미리보기를 만들고 이름이 바르게 보이는지 확인하게 바꾼다. "어느 쪽으로도 못 읽는 바이트"(예: `0xFF 0xFF 0xFE`가 섞인 파일)가 오류를 내는 경우를 하나 더한다. Playwright가 있으면 돌린다.

### Y1-4 같은 반에서 번호 중복 막기 (직접 등록·수정)
- 서버 두 곳에 같은 규칙을 넣는다.
  - LAN: `서버/essay_service.py` `student()`(366~387행)
  - 온라인: `cloud/classroom_data.py` `save_student()`(246~313행)
- 규칙
  - 번호가 빈칸이면 검사하지 않는다.
  - 비교 값: 앞뒤 공백을 뺀다. 숫자로만 된 값이면 `int`로 바꿔 비교한다('03'과 '3'은 같은 번호).
  - 같은 학급의 다른 학생(수정할 때는 자기 자신 제외) 중 번호가 같은 학생이 있으면 거절한다. 명부 목록이 지금 보여 주는 학생만 센다. 그 목록에서 빼는 상태(보관·삭제 등)는 각 모듈의 기존 학생 목록 조회와 같은 조건을 쓴다.
  - 오류: 409, 코드 `STUDENT_NUMBER_TAKEN`, 문구 "같은 반에 {번호}번 학생이 이미 있습니다. 다른 번호를 넣어 주세요."
    - LAN은 `essay_service`가 이미 쓰는 오류 방식을 따른다. 상태 코드를 줄 수 없으면 기존 입력 오류와 같은 방식으로 문구만 맞춘다.
  - 온라인 `save_student(..., migration_id=...)`(옛 자료 옮기기)는 검사하지 않는다. 옛 자료에 이미 중복이 있을 수 있다.
  - 이미 저장된 중복은 그대로 둔다. 한 학생의 이름만 고치고 번호는 그대로 둘 때는 막지 않는다. 즉 수정에서는 번호를 바꿀 때만 검사한다.
- 화면은 그대로 둔다. 오류는 기존 `showError`로 보인다.
- 시험: 새 `tests/test_student_number_unique.py`
  - LAN 서비스와 온라인 `ClassroomStore`(기존 `test_firebase_class_store.py`가 쓰는 가짜 Firestore 방식) 각각:
    - 새 학생 중복 → 거절
    - '03' 대 '3' → 거절
    - 빈 번호 둘 → 허용
    - 자기 번호 그대로 수정 → 허용
    - 다른 학생 번호로 수정 → 거절
    - migration → 허용
  - 기존 `test_firebase_class_store.py`, `test_direct_migration.py`, `test_roster_csv_import.py`도 통과해야 한다.

### Y1-5 수업 집중 모드: 시작·종료 버튼 하나만
- `cloud/site/cloud-class-focus-ui.js` `renderTeacher`(90~201행)
  - `loadStatus()`가 `st.active`를 받은 뒤 버튼과 설정 칸을 고친다.
    - 진행 중: 시작 버튼 `hidden=true`, 종료 버튼 `hidden=false`. 시간·설정 입력칸은 `disabled=true`.
    - 진행 중이 아님: 반대로 한다.
  - 상태를 받기 전 처음 그릴 때는 둘 다 숨긴다(깜빡임 방지).
  - 시작·종료가 성공하면 `loadStatus()`를 다시 불러 버튼을 바꾼다.
- 시험: `tests/test_firebase_cloud_ui.js` 1056행 근처에 하나를 더한다. 합성 `focus-session-state`가 `active:true`면 시작 버튼이 숨고 종료 버튼이 보이며, `active:false`면 반대인지 확인한다.

### Y1-6 수업 도구 타이머가 00:00으로 보이는 것
- `학생용_프로그램/essay-toolkit.js`
  - `timerSection()`(189~205행): 처음 표시는 `'00:00'` 대신 분 입력값으로 만든 시간이다(5분이면 '05:00').
  - `renderPanel()`(420~426행)
    - 타이머가 `idle`이거나 없으면: 분 입력값으로 만든 시간을 보인다.
    - 분 입력칸 `input` 이벤트가 오면 idle일 때만 표시를 바로 바꾼다.
    - `running`이고 남은 시간이 0 이하이면: '시간 끝'을 보이고 `.done` 클래스를 붙인다.
    - `paused`는 지금 그대로 둔다.
  - 분 값이 비었거나 잘못되면 '00:00'을 보인다.
- 서버는 바꾸지 않는다.
- 시험: `tests/test_essay_browser.js` 1380~1402행 근처 타이머 시험은 실행 중 값('01:00', '00:30')이라 그대로 통과해야 한다. idle일 때 '05:00'이 보이는지 확인하는 것을 하나 더한다.

### Y1 시험 목록
- node: `tests/test_essay_browser.js`, `tests/test_firebase_cloud_ui.js`, `tests/test_utility_shell.js`, `tests/test_app_dialog.js`
- Python: `test_roster_csv_import.py`, `test_student_number_unique.py`(새로 만듦), `test_firebase_class_store.py`, `test_direct_migration.py`, `test_classroom_toolkit.py`, `test_class_focus_mode.py`, `test_utility_modules_x2.py`, `test_teacher_copy_x4.py`, `test_build_patch_anchors.py`, `test_firebase_foundation.py`
- `tests/run_roster_csv_browser.js`(Playwright가 있으면)

---

## Y2 — 백업 화면 (온라인)

### Y2-1 백업 기록 목록 줄이기
- `cloud/site/cloud-backup-ui.js` `refreshRuns`(89~111행)
  - 처음에는 최근 10개만 그린다.
  - 더 있으면 목록 아래에 버튼 "이전 기록 10개 더 보기 (남은 N개)"를 두고, 누를 때마다 10개씩 더 그린다.
  - 목록 위에 "백업 기록 M개 · 최근 순" 한 줄을 둔다.
  - 진행 중이거나 실패한 기록은 10개 밖에 있어도 맨 위로 올리지 않는다. 서버가 주는 최근 순서를 그대로 쓴다.
- 서버는 바꾸지 않는다. 화면에서만 나눠 보인다.
- 시험: 새 `tests/test_backup_ui_y2.js`(node, 가짜 DOM). 기존 `tests/test_cloud_backup_settings_home.js`가 가짜 DOM을 어떻게 만드는지 참고한다.
  - 25개를 주면 10개 → 20개 → 25개로 늘어난다.
  - 마지막에는 버튼이 사라진다.
  - 5개를 주면 버튼이 없다.

### Y2-2 자동 백업 시각을 한국 시간으로, 1시간 단위로
- 같은 파일 18~31행
  - 시간대 select(`cloudBackupTimezone`)를 화면에서 없앤다. 저장할 때는 항상 `timezone:'UTC+09:00'`을 보낸다. 서버 `validate_schedule`이 이미 받는 값이다.
  - 실행 시각 select: 24개, 값 '00:00'~'23:00'이다.
    - 라벨: '오전 0시(자정)', '오전 1시' … '오전 11시', '오후 12시(정오)', '오후 1시' … '오후 11시'.
    - 이름표: '자동 백업 시각 (한국 시간)'
  - 저장된 일정을 화면에 보일 때는 한국 시간으로 바꿔 보인다.
    - `timezone`이 'UTC+09:00' 또는 'Asia/Seoul': 그대로.
    - 'UTC'이거나 비었음: 9시간을 더한다.
    - 그 밖의 'UTC±HH:MM': 그 차이만큼 바꾼다.
    - 모르는 IANA 이름: 바꾸지 않는다. 이름표 아래에 "저장된 시간대: {이름}. 저장하면 한국 시간으로 바뀝니다." 한 줄을 보인다.
    - 바꾼 결과가 정각이 아니면(예: 14:30): 가장 가까운 앞 정각으로 보인다. 같은 한 줄 안내로 "저장하면 정각으로 맞춰집니다."를 붙인다.
    - 날짜를 넘어가면(UTC 15:00 → 한국 00:00) 매주 일정의 요일도 하루 뒤로 옮겨 보인다.
  - 상태 문장(52행 근처): "자동 백업은 매일 오전 2시(한국 시간)에 실행됩니다."처럼 한국 시간 라벨과 한글 요일('매주 월요일')로 보인다. 저장된 값이 UTC여도 바꿔서 보인다.
  - 기본값(저장된 일정이 없을 때 서버 기본 UTC 00:00)은 위 규칙대로 '오전 9시'로 보인다. 서버 기본값은 바꾸지 않는다.
- 변환은 작은 순수 함수 `backupScheduleToKst(schedule)` → `{time_of_day, weekday, note}`로 만든다. 시험할 수 있게 `window.ThinkGrowBackupUi={backupScheduleToKst, kstTimeLabel}`로 내보낸다.
- 서버(`cloud/backup_schedule.py`)는 바꾸지 않는다.
- 시험: `tests/test_backup_ui_y2.js`에 더한다.
  - UTC 15:00 mon → 00:00 tue
  - UTC+09:00 02:00 → 그대로
  - UTC 00:00 → 09:00
  - 'UTC+05:30' 10:00 → 13:30 → 13:00과 정각 안내
  - 'America/New_York' → 그대로와 안내
  - 라벨 0·12·13시
  - 저장 payload의 timezone이 'UTC+09:00'
- 기존 `tests/test_backup_schedule.py`, `test_firebase_backup_schedule.py`, `test_cloud_backup_settings_home.js`, `test_firebase_build_source.py`도 통과해야 한다.

---

## Y3 — 시작·설정

### Y3-1 처음 설정 도우미를 3단계로
- `학생용_프로그램/essay-setup.js` `onboardingView`
  - 단계: `['학교·기기','개인정보','AI·마무리']`. 진행 문구는 'N / 3 단계'이다.
  - **1단계 학교·기기**
    - 학교 표시 이름은 맨 위에 그대로 둔다. 고정 문자열 `학교 표시 이름 (선택)`도 그대로 둔다.
    - 그 아래 기기 수, 실물 기기 확인, 학교망 확인, Wi-Fi 이름, 시험한 기기 수, `cloudNetworkDiagnosticsPanel`, 35명 안내 문장을 모두 `<details class="setup-optional">` 하나 안에 넣는다. `<summary>`는 '기기·학교망 확인 기록 (선택)'이다.
    - 저장된 확인 상태가 '아직 시험하지 않음'이 아니면 처음부터 펼쳐 둔다.
    - `h3`의 '1. 실물 기기·학교망 확인'은 지운다. summary가 대신한다.
  - **로그인 목표 단계는 화면에서 없앤다.**
    - payload의 `login_target_seconds`는 저장된 값(`doc.login_target_seconds`)을 그대로 보낸다. 서버 검사(0.5~30)가 있으니 값이 없으면 3을 보낸다.
    - p95·측정 횟수 문구도 없앤다. 로그인 측정을 보내는 코드는 건드리지 않는다.
  - **2단계 개인정보**: 내용은 그대로 둔다. 학생 자료 이용 허가에 꼭 필요하다(`cloud/account_setup.py` `data_allowed`).
    - 제목은 '2. 내 학급 개인정보 처리 설정'이다.
    - `pages[2]`가 `pages[1]`이 되므로, `firebase_prepare.py`의 `cloudApprovalFields(pages[2],savedSetup)` 치환도 `pages[1]`로 고친다.
  - **3단계 AI·마무리**
    - LAN(`!isCloudMode()`): 지금 4단계의 AI 계정 칸을 그대로 둔다. LAN에서 키를 넣는 곳은 여기 하나다.
    - 온라인(`isCloudMode()`)
      - 키·제공자·모델·사용·제거 칸을 그리지 않는다.
      - 대신 `api('ai-settings')`로 상태 한 줄('AI 연결됨 · 제공자' 또는 'AI는 아직 연결하지 않았습니다')과 안내 "AI 연결 키는 설정 → AI·개인정보 → AI 연결 상태에서 넣고 바꿉니다. 지금 하지 않아도 됩니다."를 보인다.
      - payload에 `ai_account`를 넣지 않는다. 서버는 `account is None`이면 AI 계정을 건드리지 않는다.
    - 확인 체크(`setupAcknowledged`)는 두 경우 모두 이 단계 맨 아래에 둔다.
  - `draw()`: 마지막 단계 번호를 2로 바꾼다(`next.hidden=step===2`, `finish.hidden=step!==2`). `pages`는 3개다.
- `firebase_prepare.py` 고정 문자열을 모두 다시 확인한다. 바뀐 것은 같은 커밋에서 고친다.
- 시험
  - `tests/test_essay_setup.py`, `tests/test_firebase_account_setup.py`, `tests/test_essay_browser.js`, `tests/test_firebase_cloud_ui.js`에서 4단계·로그인 목표를 기대하는 곳을 3단계에 맞게 고친다. 고친 곳은 보고서에 적는다.
  - 새 확인 두 가지
    - 온라인 모드 payload에 `ai_account`가 없다.
    - LAN 모드 payload에 `ai_account`가 있고, `login_target_seconds`가 저장된 값이다.

### Y3-2 AI 연결 카드 겹침 정리 (온라인)
- `essay.js` 4163행 `stage4AiProviderCard(ai)`를 `!isCloudMode()`일 때만 붙인다. 온라인에서는 `cloud-learning-ui.js`의 'AI 연결 상태' 카드에 이미 제공자 선택, 키, 연결 시험이 있다.
- `cloud-learning-ui.js` 'AI 연결 상태' 카드
  - 제공자 select 바로 아래에 지금 고른 제공자의 '키 등록됨/키 없음'을 그대로 보인다(이미 option 라벨에 있음).
  - 문구를 쉬운 말로 짧게 줄인다. 첫 줄은 "AI 연결 키는 여기에서만 넣고 바꿉니다."이다.
- LAN `stage4AiProviderCard`의 안내 "키 추가·교체·삭제는 내 운영 설정에서"는 맞으므로 그대로 둔다.
- 시험
  - 온라인 설정 화면 합성 렌더에서 'AI 연결 설정' 카드가 없고 'AI 연결 상태' 카드가 하나인지 확인한다. `tests/test_firebase_cloud_ui.js` 또는 X 시험 방식으로 한다.
  - `tests/test_firebase_stage4.py`, `tests/test_ai_accounts.py`, `tests/test_essay_extensions.py`가 통과해야 한다.

---

## 완료 조건
- Y1·Y2·Y3를 각각 따로 커밋한다(필요하면 Y1a·Y1b처럼 나눠도 된다).
- 위 시험이 모두 통과한다. 원래부터 실패하던 것은 main에서도 같은지 확인해 보고한다.
- 화면 확인(1280px·390px, 밝은·어두운 화면)은 Opus가 검수할 때 한다.
  - 소넷은 Y1·Y2·Y3마다 X5와 같은 방식의 캡처 스크립트를 하나씩 만든다: `tests/capture_backlog_y1.js`, `_y2.js`, `_y3.js`.
  - 합성 데이터만 쓴다. 실서버에 닿지 않는다.
