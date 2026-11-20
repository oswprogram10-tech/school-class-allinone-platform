# 카드 Z2 — 학급 관리 (2026-11-19)

근거: `docs/design/backlog-z-plan-2026-11-19.md`의 Z2, 그리고 결정 D5("학년 두 개는 합치지 않는다. 학년을 고치면 온라인에서는 `grade`와 학사 정보 `grade_level`을 함께 맞춘다").
- 브랜치: `task/Z-sonnet`. 281a6cfa(SHOW 병합 뒤) 위에서 이어 갑니다.
- 앱은 초등 전용입니다. 게임 파일은 건드리지 않습니다.

## 목표
1. 대표 교사가 학급 이름, 학년, 반을 고칠 수 있습니다. 온라인과 LAN 모두 새 서버 기능 `class-update`를 씁니다.
2. 우리 반 → 학생 명단·로그인 화면에 **'학급 관리' 접기 카드**를 둡니다. 이 카드에서 학급 정보 고치기, 이 학급 보관, 보관된 학급 복원을 모두 합니다.
3. 설정 → 기록 화면에 있던 보관·복원 버튼 자리에는 이 카드로 가는 안내만 남깁니다.

## 구현 결정

### 1. 온라인 서버 (`cloud/classroom_data.py`, `cloud/classroom_routes.py`)
- `ClassroomDataService.update_class(self, actor, payload)`를 새로 만듭니다.
  - 권한 확인
    - `uid = self._teacher_uid(actor)`
    - `class_id = _safe_id(payload.get("class_id"), "학급")`
    - `self.identity.authorize_teacher_class(uid, class_id, "read", roster=True)`
  - 입력 확인
    - `name = _text(payload.get("name"), "학급명", 100)`: 필수입니다.
    - `section = _text(payload.get("section", ""), "반", 30, False)`
    - `grade = _text(payload.get("grade", ""), "학년", 30, False)`
    - `grade`는 `""` 또는 `"1"`~`"6"`이어야 합니다. 저장된 값과 **같은** 값(옛 자유 입력값)이면 그대로 둘 수 있습니다. 그 밖에는 `IdentityError("학년을 확인해 주세요.", 400, "INVALID_REQUEST")`입니다.
  - 저장은 `save_academic_profile`처럼 `@transactional` 안에서 합니다.
    - 다시 읽은 학급이 `active is True`이고 `owner_id == actor["id"]`가 아니면 `IdentityError("대표 교사만 학급 정보를 고칠 수 있습니다.", 403, "CLASS_ACCESS_DENIED")`입니다. 보관된 학급도 여기서 막힙니다.
    - 기본 값: `values = {name, section, grade, "updated_at": now, "updated_by": actor["id"]}`
    - **D5 학년 맞추기**: 아래 세 조건이 모두 맞으면 values에 다음을 더합니다.
      - 조건: `grade`가 `"1"`~`"6"`이고, `current.get("academic_revision", 0) > 0`(학사 정보를 저장한 적 있음)이며, `current.get("grade_level") != int(grade)` 또는 `current.get("school_level") != "elementary"`
      - 더할 값: `grade_level=int(grade)`, `school_level="elementary"`, `academic_revision=revision+1`, `academic_updated_by=actor["id"]`, `academic_updated_at=now.isoformat()`
      - 학사 정보를 저장한 적이 없으면(`revision 0`) `grade`만 바꿉니다. 학년도·학기가 없는 반쪽 학사 정보는 만들지 않습니다.
      - `grade`를 `""`로 비우면 학사 정보는 건드리지 않습니다.
    - 감사 기록(`auditLogs`)을 하나 만듭니다.
      - `action="class-update"`, `target_type="class"`, `target_id=class_id`
      - `details={"before": {바뀐 필드의 옛 값}, "after": {바뀐 필드의 새 값}, "academic_synced": bool}`
    - 바뀐 것이 하나도 없으면 쓰지 않고 지금 값을 돌려줍니다. 감사 기록도 만들지 않습니다.
  - 돌려주는 값: `{"id", "name", "grade", "section", "grade_level", "school_level", "academic_revision", "academic_synced"}`(갱신 뒤 값)
- `classroom_routes.py`
  - `writes`에 `"/api/essay/class-update"`를 더합니다.
  - 분기 `elif path == "/api/essay/class-update": result = data.update_class(actor, payload)`를 `/api/essay/class` 분기 바로 뒤에 둡니다.
  - Origin 검사와 16KB 제한은 지금처럼 그대로 적용됩니다.
- `archive_class`, `get_archived_classes`(`cloud/learning_extensions.py`)는 바꾸지 않습니다. `active`·`status`의 뜻도 바꾸지 않습니다.

### 2. LAN 서버 (`서버/essay_service.py`, `서버/essay_api.py`)
- `new_class` 바로 아래에 `update_class(self, actor, payload)`를 만듭니다.
  - `with self.connection() as db:` 안에서 `self.role(db, actor, 'teacher')`를 부릅니다.
  - `class_id = text(payload.get('class_id'), '학급', 128)`
  - 이름·반·학년 검사는 온라인과 같은 규칙입니다. `text()`와 `EssayError(..., 400)`를 씁니다.
  - `SELECT * FROM classes WHERE id=? AND teacher_id=? AND status='active'`로 찾습니다. 없으면 `EssayError('대표 교사만 학급 정보를 고칠 수 있습니다.', 403)`입니다.
    - 이 파일에서 쓰는 오류 함수 이름은 확인해서 같은 것을 씁니다.
    - LAN `classes`에 `status` 열이 없을 수 있습니다. `archive_class`가 `UPDATE classes SET status=?`를 쓰니 있을 것입니다. 스키마를 확인하세요.
  - `UPDATE classes SET name=?, grade=?, section=? WHERE id=?`
  - `self._audit(db, actor, 'class_update', 'class', class_id, {"before":…, "after":…})`. `_audit`의 실제 시그니처를 확인해서 맞춥니다.
  - 바뀐 것이 없으면 쓰지 않습니다.
  - 돌려주는 값: `{"id", "name", "grade", "section"}`
- `essay_api.py`의 `writes`에 `'class-update':lambda:service.update_class(actor,payload)`를 `'class'` 바로 뒤에 더합니다.
- LAN에는 학사 정보(`grade_level`)가 없으므로 맞출 것이 없습니다.

### 3. 화면: '학급 관리' 접기 카드 (`학생용_프로그램/essay.js` `classView`)
- 새 함수 `classManageCard(parent, room)`를 `classView` 안(또는 바로 위)에 둡니다. LAN과 온라인이 같은 코드를 씁니다.
- 언제 보이는가
  - 대표 교사(`room.owner !== false`)가 학급을 고른 경우: `classView` **맨 끝**에 `foldCard(parent,'학급 관리',false)`로 접어서 둡니다.
  - 공동 교사 학급: 보이지 않습니다.
  - 학급이 하나도 없거나 고르지 않은 경우(`!classId`): `classForm(true)` 아래에 '보관된 학급' 부분만 보입니다. 보관된 학급이 없으면 아무것도 붙이지 않습니다.
  - 지금은 학급이 없으면 복원할 길이 없습니다. 이 경우를 꼭 막아야 합니다.
- 카드 내용(위에서 아래 순서)
  1. **학급 정보**
     - 입력칸: `field(box,'학급명','manageName',room.name)`, 학년 select(`manageGrade`), `field(box,'반','manageSection',room.section||'')`
     - 학년 select의 선택지는 `'' → '선택 안 함'`과 `GRADE_OPTIONS`(초1~초6)입니다.
     - 지금 값이 이 선택지에 없으면(옛 자유 입력값) `option(grade, room.grade, room.grade+' (지금 값)')`을 하나 더하고 그 값을 고릅니다.
     - 온라인이고 `room.academic_revision`이 있으면 안내를 한 줄 붙입니다(`utility-help` 또는 `helpNote`): "학년을 바꾸면 위 '학교급·학년·학기'의 학년도 같이 바뀝니다."
     - 버튼 '학급 정보 저장'
       1. `await api('class-update',{class_id:room.id,name,grade,section})`
       2. `await refresh(); await render('classes'); notice('학급 정보를 저장했습니다.')`
       3. 실패하면 `notice(error.message)`를 보입니다. 이 화면의 다른 버튼과 같은 방식으로 합니다.
  2. **이 학급 보관**
     - 설명 한 줄: "보관하면 답안·기록은 그대로 남고, 학생 접속과 열린 수업이 멈춥니다. 보관된 학급은 아래에서 다시 복원할 수 있습니다."
     - 버튼 '이 학급 보관'
       1. `appConfirm('「'+room.name+'」 학급을 보관할까요? 답안은 삭제되지 않으며 학생 접속이 중단됩니다.',{okLabel:'보관하기'})`
       2. 확인하면 `api('class-archive',{class_id:room.id})`
       3. `setClassId('')`(또는 이 파일에서 선택을 비우는 실제 방법), `await refresh()`, `render('classes')`, `notice('학급을 보관했습니다.')`
  3. **보관된 학급**
     - `await api('archived-classes')`의 목록을 한 줄씩 보입니다: 이름 + '복원' 버튼.
     - 복원 순서
       1. `api('class-archive',{class_id:c.id,restore:true})`
       2. `await refresh(); setClassId(c.id); render('classes'); notice('「'+c.name+'」 학급을 복원했습니다.')`
     - 목록이 비면 `empty(box,'보관된 학급이 없습니다.')`를 보입니다. 단, `!classId` 경우에는 이 부분 자체를 붙이지 않습니다.
     - `archived-classes`를 불러오지 못하면 그 부분에 오류 문구만 보이고, 카드의 나머지는 그대로 동작해야 합니다.
- 버튼과 입력칸은 390px에서 넘치지 않아야 합니다. 기존 `inline-form`·`fold-card` 규칙을 쓰고, 새 CSS는 꼭 필요할 때만 `essay.css`에 더합니다.
- `cloud/site/cloud-class-academic-ui.js`(학교급·학년·학기 카드)는 **그대로** 둡니다. 이 카드는 `parent.prepend`로 맨 위에 붙으므로 학급 관리 카드(맨 끝)와 겹치지 않습니다.

### 4. 설정 쪽 보관 칸을 안내로 바꾸기
- 온라인 `cloud/site/cloud-learning-ui.js`(222~228행 근처의 `section(recordsHost,'학급 보관·복원',…)`)
  - 보관 버튼과 복원 버튼 목록을 지웁니다.
  - 대신 안내 문구 하나와 버튼 하나를 둡니다.
    - 안내: "학급 보관·복원은 우리 반 → 학생 명단·로그인 → 학급 관리에서 합니다."
    - 버튼: `button('학급 관리 열기',()=>render('classes'),true)`
  - 기존 안내문(상점·좌석표 정리, 백업 설정 위치)은 남깁니다.
- LAN `학생용_프로그램/essay-extra.js` 764·765행
  - 보관 버튼과 복원 버튼 줄을 위와 같은 안내 한 줄과 '학급 관리 열기' 버튼으로 바꿉니다.
  - 백업 안내(`helpNote`)는 그대로 둡니다.
- 이 버튼이 실제로 '우리 반 → 학생 명단·로그인' 화면을 여는지 확인합니다(`render('classes')`가 메뉴 표시를 맞추는지).

## 건드리지 말 것
- 게임 파일, `cloud/deployment-state.json`, `graphify-out/`
- Firestore 규칙, `backup_scope.py`
  - `classes`는 이미 백업 범위입니다. 새 필드 `updated_by`·`updated_at`는 같은 문서 안이라 할 일이 없습니다.
- `save_academic_profile`, `archive_class`, `get_archived_classes`, `list_classes`의 동작
- 학사 정보 카드의 학교급 선택지(B22 중1 연결 때문에 지금 그대로 둡니다)
- 다른 화면의 학급 이름 표시: 같은 필드를 읽으니 고칠 것이 없습니다.

## 시험
- 새 Python 시험 `tests/test_class_update.py`
  - 온라인 쪽은 `tests/test_class_academic_profile.py`의 가짜 Firestore 방식을 그대로 씁니다.
    - 대표 교사가 이름·반·학년을 바꾸면 문서와 감사 기록이 생기고, 돌려준 값이 맞습니다.
    - 공동 교사(권한 있는 다른 교사)는 403입니다.
    - 보관된 학급은 403입니다.
    - 빈 이름, 101자 이름, 학년 `"7"`·`"중1"`은 400입니다. 저장된 옛 학년 값을 그대로 보내면 통과합니다.
    - `academic_revision=2`, `grade_level=5`인 학급에서 학년 `"6"`으로 바꾸면 `grade_level=6`, `school_level="elementary"`, `academic_revision=3`, `academic_synced=True`입니다.
    - `academic_revision=0`이면 `grade_level`을 만들지 않습니다.
    - 학년을 `""`로 바꾸면 학사 정보는 그대로입니다.
    - 바뀐 것이 없으면 쓰기와 감사 기록이 0입니다.
    - 경로 `/api/essay/class-update`가 `classroom_routes`의 writes에 있습니다(소스 또는 dispatch 시험).
  - LAN 쪽은 임시 SQLite로 `EssayService`를 띄우는 기존 시험 방식을 찾아 따릅니다.
    - 대표 교사 수정과 감사 기록
    - 다른 교사는 403
    - 보관된 학급은 403
    - `essay_api` writes에 `class-update`가 있음
- 새 node 시험 `tests/test_z2_class_manage.js` (vm·문자열 검사)
  - classView 소스에 '학급 관리' 카드와 `class-update` 호출이 있습니다.
  - `!classId`일 때도 보관된 학급 복원 버튼이 생깁니다(가짜 api가 보관 학급 1개를 돌려줄 때).
  - 공동 교사 학급에는 카드가 없습니다.
  - 학년 select에 중·고 선택지가 없습니다.
  - `cloud-learning-ui.js`와 `essay-extra.js`에 `'class-archive'` 호출이 더는 없고, '학급 관리 열기' 버튼이 있습니다.
- 화면 캡처 `tests/capture_z2.js`
  - 본보기: `tests/capture_z1.js`. 합성 데이터와 격리된 `device_server` fixture를 쓰고, 실서버 요청은 0개입니다.
  - 1280px과 390px에서 찍고, `--quick`이면 1280px만 찍습니다.
  - 화면
    - `class-manage-open`: 카드를 펼친 모습
    - `class-manage-saved`: 이름을 바꾸고 저장한 뒤 위쪽 학급 선택에 새 이름이 보이는 모습
    - `class-manage-archived`: 보관 뒤 학급 없음 화면에 복원 버튼이 있는 모습
    - `records-archive-guide`: 설정 쪽 안내
  - 확인 항목(assert)
    - 390px에서 `scrollWidth <= innerWidth`
    - 저장 뒤 상단 학급 이름이 바뀝니다.
    - 복원 뒤 그 학급이 다시 선택됩니다.
  - 이 캡처가 LAN 서버를 쓰는지 온라인 흉내를 쓰는지는 `capture_z1.js`를 따릅니다. 가능하면 LAN 실제 서버 경로(`class-update`, `class-archive`, `archived-classes`)를 끝까지 지나게 합니다.
  - 느린 D: 디스크에서는 `TEST_FIXTURE_DIRECTORY`를 C: 쪽으로 줍니다.
- 기존 시험 다시 돌리기
  - `node --test`: `tests/test_class_academic_ui.js`, `tests/test_firebase_cloud_ui.js`, `tests/test_z1_screen_cleanup.js`, `tests/test_cross_screen_x3.js`, `tests/test_essay_browser.js`(돌릴 수 있으면)
  - Python: `test_class_academic_profile.py`, `test_utility_modules_x2.py`, `test_firebase_build_source.py`, `test_essay_assets.py`, 그리고 LAN 학급 보관을 다루는 기존 시험(찾아서)
  - 이 시험들이 설정 화면의 옛 보관 버튼을 기대하면 새 안내에 맞게 고치고 보고에 적습니다.
  - `tests/run_firebase_preview.js`는 돌리지 않습니다. 대신 이 파일이 옛 보관 버튼 문구를 기대하는지 보고, 기대하면 고치고 보고에 적습니다.

## 완료 조건
- 위 시험과 캡처 확인이 모두 통과합니다. 390px 넘침은 0입니다.
- 커밋은 `task/Z-sonnet`에 합니다. 푸시, 병합, 브랜치 전환은 하지 않습니다.
