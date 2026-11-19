# 카드 Z3 — 관찰 기록 입력 화면 (2026-11-19)

근거: `docs/design/backlog-z-plan-2026-11-19.md`의 Z3, 결정 D4(관찰 기록은 기본 비공개, 교사가 체크할 때만 공개).
- 브랜치: `task/Z-sonnet`. Z2 커밋 6b0c6567 위에서 이어 갑니다.
- 앱은 초등 전용입니다. 게임 파일은 건드리지 않습니다.

## 지금 상태 (2026-11-19 조사)
- 서버의 관찰 기록 기능은 이미 있습니다.
  - 온라인: `cloud/evaluation_growth.py`의 `create_observation`·`list_observations`. 경로는 `cloud/evaluation_materials_routes.py`의 `/api/essay/observation-create`·`/api/essay/observations`입니다.
  - LAN: `서버/essay_stage4.py`의 `create_observation`·`list_observations`. 경로는 `서버/essay_api.py`의 `observation-create`·`observations`입니다.
  - 권한은 두 쪽 모두 이미 `grade`입니다. 계획서에 적은 "LAN은 analyze"는 지금 코드와 다릅니다. 그래서 권한 맞추기는 할 일이 없습니다.
- 그런데 이 기능을 부르는 화면이 없습니다. 그래서 성장 근거 타임라인의 '교사 관찰'이 늘 비어 있습니다.
- 두 쪽 모두 `observed_at`과 `standard_id`를 검사하지 않습니다. 아무 문자열이나 저장됩니다.
- 공개(`is_public=1`) 기록은 학생 포트폴리오와 보호자 화면(`cloud-guardian-teacher-ui.js`의 `public_observations`)에 나갑니다.

## 구현 결정

### 1. 서버 입력 검사 (온라인·LAN 같은 규칙)
- `observed_at`
  - 비어 있으면 지금처럼 지금 시각(UTC ISO)을 씁니다.
  - 값이 있으면 `YYYY-MM-DD`이거나 `datetime.fromisoformat`으로 읽히는 ISO 문자열이어야 합니다.
  - 날짜가 2000-01-01보다 앞서거나, 오늘(UTC)+1일보다 뒤면 400입니다.
  - 메시지: "관찰 날짜를 확인해 주세요."
  - `YYYY-MM-DD`만 오면 그대로 저장합니다. 정렬은 문자열 비교라서 ISO 형식과 섞여도 날짜 순서가 맞습니다.
- `standard_id`
  - `None`, `""`, 공백만 있으면 `None`으로 저장합니다.
  - 값이 있으면 문자열이어야 하고, 앞뒤 공백을 지운 뒤 64자 이하여야 합니다.
  - 허용 문자는 `^[\[\]0-9A-Za-z가-힣\-_. ]{1,64}$`입니다. 예: `[4국01-01]`
  - 어기면 400, 메시지: "성취기준 코드를 확인해 주세요."
- 공통 검사 함수 위치
  - 온라인: `cloud/evaluation_growth.py` 안 모듈 함수 `_observation_date(value)`, `_standard_code(value)`
  - LAN: `서버/essay_stage4.py` 안 같은 이름의 작은 함수(또는 메서드)
  - 두 쪽 모두 `IdentityError(…, 400, "INVALID_REQUEST")` / `self.Error(…, 400)`처럼 그 파일의 오류 방식을 따릅니다.
- 나머지(권한, 학생 소속 확인, 2000자 제한, 감사 기록, 돌려주는 값)는 바꾸지 않습니다.

### 2. 공용 입력 폼 `observationForm` (`학생용_프로그램/essay.js`)
- 전역 함수 `observationForm(parent, {classId, studentId, studentLabel, onSaved})`를 만듭니다.
  - `studentId`는 문자열 또는 문자열을 돌려주는 함수입니다. 성장 기록 화면에서는 학생 select 값을 읽습니다.
  - LAN과 온라인이 같은 코드를 씁니다. essay.js는 둘 다에 실립니다.
- 폼 내용
  1. **관찰 내용**: `field(form,'관찰 내용','observationNote','','textarea')`
     - `maxLength=2000`, `rows=4`
     - 아래에 글자 수 `0 / 2000`을 보입니다(`utility-help`).
     - placeholder: "예: 모둠 토의에서 친구의 의견을 정리해 다시 말해 주었다."
  2. **관찰 날짜**: `type="date"`. 기본값은 오늘(교사 PC 기준 지역 날짜 `YYYY-MM-DD`)입니다. `max`도 오늘입니다.
  3. **성취기준 (선택)**: 한 줄 입력. `maxLength=64`, placeholder "예: [4국01-01]"
  4. **학생·보호자에게 공개**: 체크박스. **기본은 꺼짐**입니다.
     - 아래 안내: "체크하지 않으면 교사만 봅니다. 체크하면 학생 성장 포트폴리오와 보호자 화면에 보입니다."
  5. 버튼 '관찰 기록 저장'(주 버튼)
     1. 학생이 없으면 `notice('학생을 선택해 주세요.')`를 보이고 멈춥니다.
     2. 내용이 비면 `notice('관찰 내용을 입력해 주세요.')`를 보이고 멈춥니다.
     3. 보내기: `api('observation-create',{class_id, student_id, note_text, observed_at, standard_id: 값 또는 null, is_public: checkbox.checked})`
     4. 성공하면
        - 내용과 성취기준을 비우고, 공개 체크는 끕니다. 날짜는 그대로 둡니다.
        - `notice(is_public ? '관찰 기록을 저장했습니다. 학생·보호자에게 공개됩니다.' : '관찰 기록을 저장했습니다. 교사만 볼 수 있습니다.')`
        - `onSaved?.(result)`
- 입력칸 id가 같은 화면에 여러 번 생겨도 겹치지 않게 합니다. `field`가 id를 쓰면, 부른 곳마다 접미사를 줍니다(예: 학생 id).
- 390px에서 넘치지 않아야 합니다. textarea와 date는 `max-width:100%`입니다.

### 3. 붙일 자리
1. **성장 기록·생기부** (`학생용_프로그램/essay-stage4.js` `stage4View`의 '학생별 성장 근거 통합 타임라인' 카드)
   - 학생 select(`tl_student`) 바로 아래, 필터 줄 위에 `foldCard`(또는 `details`) '관찰 기록 쓰기'를 둡니다. 처음에는 접혀 있습니다.
   - 안에 `observationForm(…, {classId: currentClassId, studentId: () => tlStudentPicker.value, onSaved: () => loadTimeline(1)})`를 둡니다.
     - `loadTimeline`은 학생이 선택된 경우에만 다시 불러옵니다(지금 함수가 학생이 없으면 notice만 보이니 그대로 써도 됩니다).
   - 학급이 없으면(`!currentClassId`) 이 칸을 만들지 않습니다.
   - 타임라인 항목이 `source_type==='observation'`이면 제목 옆에 배지를 하나 더합니다.
     - `item.visibility==='public'`이면 '학생·보호자 공개', 아니면 '교사만'입니다.
     - `item.details?.standard_id`가 있으면 '성취기준 ' + 코드 배지도 붙입니다.
2. **학생 명단의 '관리'** (`essay.js` `classView`, 학생 줄의 `details.roster-manage`)
   - `actions`에 보조 버튼 '관찰 기록 쓰기'를 더합니다. '수정 저장' 다음에 둡니다.
   - 처음 누르면 그 학생 전용 폼을 `manage` 안 맨 아래에 만들고, 다시 누르면 접습니다(`hidden` 토글). 학생 35명 분량을 미리 만들지 않습니다.
   - `observationForm(holder,{classId, studentId:s.id, studentLabel:s.number+'번 '+s.name})`
   - 폼 위에 "s.number번 s.name 학생 관찰 기록" 한 줄을 보입니다.
   - 저장한 뒤 안내 끝에 " 성장 기록·생기부 → 근거 타임라인에서 볼 수 있습니다."를 붙입니다. `onSaved`로 `notice`를 다시 부릅니다.
   - 공동 교사 학급의 읽기 전용 명단(`owner===false`)에는 붙이지 않습니다. 지금 그 경로는 '관리'가 없습니다.

## 건드리지 말 것
- 게임 파일, `cloud/deployment-state.json`, `graphify-out/`
- 관찰 기록의 저장 형식(필드 이름), `list_observations`, 포트폴리오·보호자 화면의 공개 규칙
- Firestore 규칙, `backup_scope.py`: `observations`가 이미 백업 범위인지 **확인만** 하고 보고하세요. 없어도 이 카드에서는 고치지 않습니다.
- 생기부 문안(W34) 쪽

## 시험
- Python `tests/test_observation_input.py`(새 파일)
  - 온라인은 `tests/test_evaluation_growth.py`의 가짜 Firestore 방식, LAN은 `tests/test_essay_stage4.py` 방식을 따릅니다.
  - 확인할 것
    - 날짜 `2026-11-19` 통과, 빈 값이면 지금 시각
    - `1999-12-31` 400, 내일+2일 400, `"어제"` 400
    - 성취기준 `[4국01-01]` 통과, `""`이면 None, 65자 400, `<script>` 400
    - 기본 비공개(`is_public` 없음 → 0)
    - 공개 체크하면 학생 `list_observations`에 보이고, 비공개는 안 보임(기존 동작 회귀 확인)
  - 같은 확인을 온라인과 LAN 두 쪽에서 합니다.
- node `tests/test_z3_observation_form.js` (vm·문자열 검사)
  - `observationForm`이 `observation-create`에 `is_public:false`를 기본으로 보냅니다.
  - 학생이 없거나 내용이 비면 api를 부르지 않습니다.
  - 저장 뒤 내용이 비워집니다.
  - `essay-stage4.js`에 '관찰 기록 쓰기'와 `observationForm(` 호출이 있고, 공개/교사만 배지 코드가 있습니다.
  - classView 학생 줄에 '관찰 기록 쓰기' 버튼이 있습니다.
- 화면 캡처 `tests/capture_z3.js`
  - 본보기: `tests/capture_z2.js`. LAN 실제 서버 경로로 합성 데이터만 씁니다.
  - 1280px과 390px에서 찍고, `--quick`이면 1280px만 찍습니다.
  - 화면
    - `timeline-form`: 성장 기록 화면에서 폼을 펼친 모습
    - `timeline-after-save`: 비공개 1건, 공개 1건 저장 뒤 타임라인에 '교사만'·'학생·보호자 공개' 배지가 보이는 모습
    - `roster-form`: 학생 명단 관리에서 폼을 연 모습
  - 확인 항목(assert)
    - 390px에서 넘침 0
    - 저장 뒤 타임라인 '교사 관찰' 수가 2
    - 격리 서버 밖 요청 0
- 기존 시험 다시 돌리기
  - Python: `test_evaluation_growth.py`, `test_essay_stage4.py`, `test_essay_stage2.py`, `test_growth_timeline.py`, `test_firebase_build_source.py`, `test_essay_assets.py`
  - node: `test_z2_class_manage.js`, `test_firebase_cloud_ui.js`, `test_essay_browser.js`
  - 옛 동작을 기대해서 실패하면 고치고 보고에 적습니다.

## 완료 조건
- 위 시험과 캡처가 모두 통과합니다. 390px 넘침은 0입니다.
- 커밋은 `task/Z-sonnet`에 합니다. 푸시, 병합, 브랜치 전환은 하지 않습니다.
