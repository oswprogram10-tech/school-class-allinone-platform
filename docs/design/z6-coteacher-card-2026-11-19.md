# 카드 Z6 — 공동 교사 관리 화면과 초대·수락 (2026-11-19)

근거: `docs/design/backlog-z-plan-2026-11-19.md`의 Z6과 결정 D2.
- D2: 공동 교사 화면을 따로 만들고 초대·수락 단계를 넣습니다. 다른 학교 교사도 초대할 수 있습니다.
- 받은 교사가 수락해야 권한이 생깁니다. 이미 있는 권한은 수락한 것으로 봅니다. `status`가 없으면 active로 읽습니다.
- 초대 화면에 받는 교사의 학교 이름을 보이고, 다른 학교면 한 줄 안내를 붙입니다. 막지는 않습니다.
- 브랜치: `task/Z-sonnet`. Z5 뒤에서 이어 갑니다.
- 앱은 초등 전용입니다. 게임 파일은 건드리지 않습니다.
- **이미 있는 운영 자료를 바꾸는 이전(migration) 작업은 하지 않습니다.** 새 필드가 없는 옛 문서는 기본값으로 읽습니다.

## 지금 상태 (2026-11-19 조사)
- 온라인
  - 권한 문서: `classTeacherGrants/{class_id}__{teacher_id}`
    - 필드: actions, subjects, expires_at, revoked, revision, updated_by, updated_at
  - 저장: `cloud/learning_extensions.py`의 `save_class_grant`(`class-grant-save`), 목록 `get_class_grants`(`class-grants`)
    - 이메일(로그인)만 넣으면 바로 권한이 생깁니다.
  - 검사: `cloud/identity.py`의 `authorize_teacher_class`. 그런데 이 함수를 거치지 않고 권한 문서를 **직접 읽는 곳**이 여럿 있습니다.
    - `assessment_data.py` 732행
    - `evaluation_media.py` 418행
    - `growth_timeline.py` 65행
    - `learning_extensions.py` 1492·2264행
    - `learning_peer_review.py` 97·311행
    - `server_game_service.py` 1290행
    - `wellbeing.py`(문서 설명)
  - `vote` 권한은 `identity.authorize_teacher_class`가 받아 주지만, 권한 목록 `CLASS_ACTIONS`(`classroom_data.py` 19행, `learning_extensions.py` 305행)에 없습니다. 그래서 공동 교사에게 줄 수 없습니다.
- LAN
  - 권한은 `class_teacher_grants` 표(`서버/essay_foundation.py`)에 있고, 저장은 `grant_save`입니다.
  - 같은 교사용 PC 서버 안의 교사 계정끼리만 줄 수 있습니다. LAN에는 투표 기능이 없습니다.
- 화면: 우리 반 → '공동 교사·수업 기록'(view `foundation`)
  - LAN: `학생용_프로그램/essay-foundation.js`
  - 온라인: `cloud/site/cloud-learning-ui.js` 320~350행
  - 선택한 학급 하나만 다룹니다. 권한 체크박스와 쉼표로 쓰는 교과 칸이 수업 기록과 섞여 있습니다.

## 구현 결정

### 1. 온라인 서버: 초대 상태
- 권한 문서에 새 필드를 둡니다.
  - `status`: `"pending"` | `"active"` | `"declined"`. **없으면 `"active"`로 읽습니다.**
  - `invited_at`, `invited_by`, `responded_at`
- `cloud/identity.py`에 모듈 함수 `grant_is_active(grant, now_ts=None)`를 만듭니다.
  - 참이 되는 조건: 문서가 있고, `revoked`가 참이 아니며, 만료 전이고, `grant.get("status","active")=="active"`
  - `authorize_teacher_class`가 이 함수를 씁니다.
- **권한 문서를 직접 읽는 모든 곳**이 같은 함수를 쓰게 고칩니다.
  - 위 목록부터 고치고, `cloud/` 안 `classTeacherGrants` 읽기를 모두 찾아(graphify, 그다음 `cloud` 폴더 grep) 빠짐없이 점검합니다.
  - 보고에 위치 목록과 처리 방법을 적습니다.
  - pending·declined 권한으로는 어디에서도 학급이나 자료에 접근할 수 없어야 합니다.
  - 쿼리에 `where("revoked","==",False)` 같은 조건이 있는 곳은, 가져온 뒤 `grant_is_active`로 한 번 더 거릅니다.
- `save_class_grant` 바꾸기
  - 문서가 없거나 이전 문서가 `revoked`·`declined`이면 **새 초대**입니다.
    - `status="pending"`, `invited_at=now`, `invited_by=actor`, `responded_at=None`
  - 이전 문서가 active이면 권한, 교과, 만료일만 바꾸고 status는 active 그대로 둡니다. status 필드가 없던 옛 문서도 active입니다.
  - 이전 문서가 pending이면 pending 그대로 내용만 바꿉니다.
  - `revoked=True` 요청이면 지금처럼 철회합니다. pending 초대를 취소할 때도 같은 요청을 씁니다.
  - 감사 기록 action
    - 새 초대: `class_grant_invite`
    - 내용 변경: `class_grant_update`
    - 철회: `class_grant_revoke`
- `get_class_grants` 응답에 더할 것
  - `status`(없으면 active)
  - `school_name`: 받는 교사의 소속 학교 이름. `teachers/{id}`의 `school_id` → `schools/{id}.name`. `identity.py` 190~255행의 방식을 따릅니다.
  - `same_school`: 학급 학교와 받는 교사 학교가 같은지. 두 값 중 하나라도 없으면 `None`입니다.
  - `invited_at`, `responded_at`
- 새 읽기 `my-class-invites` → `get_my_class_invites(actor)`
  - 내게 온 pending 초대 목록입니다. revoked나 만료된 것은 뺍니다.
  - 각 항목: `class_id`, `class_name`, `owner_name`, `owner_school_name`, `actions`, `subjects`, `expires_at`, `invited_at`, `revision`
- 새 쓰기 `class-invite-respond` → `respond_class_invite(actor, {class_id, accept: bool, revision})`
  - transaction 안에서 문서를 다시 읽습니다.
    - `teacher_id==actor`, `status=="pending"`, revoked 아님, 만료 전이어야 하고, `revision`이 같아야 합니다.
    - 아니면 409 `GRANT_CONFLICT`, 메시지 "초대가 바뀌었거나 취소되었습니다. 다시 확인해 주세요."
  - 수락하면 `status="active"`, 거절하면 `status="declined"`입니다. 두 경우 모두 `responded_at=now`, `revision+1`을 씁니다.
  - 감사 기록: `class_grant_accept` / `class_grant_decline`(actor는 받는 교사)
- `learning_extensions.py`의 읽기·쓰기 action 목록(89·153행 근처)과 분기에 위 두 action을 더합니다.
- `vote`: `classroom_data.CLASS_ACTIONS`와 `learning_extensions.CLASS_ACTIONS`에 `"vote"`를 더합니다.
  - 투표 모듈(`cloud-vote-ui.js`와 서버)이 공동 교사에게 `vote`를 검사하는지 확인합니다. 소유자만 허용하는 코드가 있으면 `authorize_teacher_class(..., "vote")`를 쓰게 바꿉니다.
  - 바꾼 곳은 보고합니다.
- `classroom_data.list_classes`: 공동 학급 줄에 `expires_at`과 `owner_name`을 더합니다. '나와 공유된 학급'에 씁니다.
- 백업: `classTeacherGrants`는 이미 백업 범위입니다. 새 필드는 같은 문서 안이라 할 일이 없습니다. 복원할 때 pending 초대가 그대로 돌아와도 괜찮은지만 확인하고 보고합니다.

### 2. LAN 서버
- **초대 단계는 넣지 않습니다.** LAN은 한 교사용 PC 서버 안의 계정끼리라 지금처럼 바로 줍니다. 서버, 표 구조, `grant_save`는 바꾸지 않습니다.
- LAN `grants` 응답에 `status:'active'`를 붙여 화면이 같은 코드를 쓰게 합니다. 응답을 만드는 곳에서 한 줄입니다.

### 3. 화면: 우리 반 → '공동 교사' (새 view `coteachers`)
- 메뉴
  - `essay.js` `teacherNavGroups()`의 `class` 묶음에 `{view:'coteachers', label:'공동 교사', description:'내 학급의 공동 교사 초대·권한, 나와 공유된 학급'}`을 더합니다.
  - `TEACHER_NAV_LAYOUT.class`에서 `'foundation'` 바로 앞에 `'coteachers'`를 둡니다.
  - 기존 `foundation`의 이름은 '수업 운영 기록'으로 바꾸고, 설명에서 공동 교사를 뺍니다.
  - `foundation` 화면(LAN `essay-foundation.js`, 온라인 `cloud-learning-ui.js`)에서 공동 교사 권한 칸을 지우고, 안내 한 줄과 '공동 교사 화면 열기' 버튼을 둡니다.
  - 공동 교사 학급의 안내문(`essay.js` 2906행 근처 "공동 권한은 우리 반 → 공동 교사·수업 기록에서")도 새 이름으로 고칩니다.
  - 공용 화면 이름 표(`essay.js` 198행 근처 `foundation:['우리 반','공동 교사·수업 기록']`)에 `coteachers`를 더하고, foundation의 이름도 맞춥니다.
- 화면 함수: `essay.js`에 `coteacherView(parent)`를 두고 render 표에 연결합니다. 온라인만의 차이는 `isCloudMode()`로 나눕니다.
- 화면 구성(위에서 아래)
  1. **받은 초대** (온라인만): `my-class-invites` 목록입니다. 없으면 이 칸을 숨깁니다.
     - 한 줄 내용: 학급 이름, 보낸 교사와 학교, 받을 권한(아래 묶음 이름 또는 권한 이름들), 교과, 종료일
     - 버튼: '수락', '거절'
     - 거절은 `appConfirm`으로 확인합니다.
     - 수락한 뒤 `refresh()`를 불러 위쪽 학급 목록에 그 학급이 보이게 합니다.
  2. **내 학급의 공동 교사**: 내가 대표 교사인 **모든 활성 학급**을 학급별 접기 카드로 보입니다. 위쪽에서 고른 학급은 펼쳐 둡니다.
     - 공동 교사 한 줄 내용
       - 이름, 로그인(이메일)
       - 상태 칩: 초대 보냄 / 수락함 / 거절함 / 철회됨 / 만료됨
       - 학교 줄(온라인): `school_name` 또는 '학교 정보 없음'. `same_school===false`이면 "다른 학교 선생님입니다. 학생 정보 공유가 학교 방침에 맞는지 확인해 주세요."
       - 권한 묶음 이름, 교과, 종료일
     - 줄 버튼
       - '권한 바꾸기': 같은 폼을 펼칩니다.
       - '초대 취소'(pending) 또는 '권한 철회'(active): 둘 다 `appConfirm` 뒤 `revoked:true`로 보냅니다.
       - '다시 초대'(declined·revoked): 새 초대로 보냅니다.
     - **초대 폼**('공동 교사 초대' 버튼으로 펼침)
       - 로그인(온라인: 이메일, LAN: 교사 로그인 ID)
       - **권한 묶음** select
         - '열람만': `[read]`
         - '보조': `[read, assign, grade]`, 온라인은 `vote`도 넣습니다.
         - '교과 전담': `[read, assign, grade, publish, analyze]`, 교과를 하나 이상 골라야 합니다.
         - '직접 고르기': 권한 체크박스가 보입니다. 이름은 화면의 기존 권한 이름표를 씁니다.
       - 교과: 쉼표 입력 대신 `SUBJECT_OPTIONS` 체크박스(초등 교과만)
       - 종료일(선택): date
       - 보내기 버튼: 온라인은 '초대 보내기', LAN은 '권한 주기'
         - 성공 안내: 온라인 "초대를 보냈습니다. 상대 선생님이 수락하면 권한이 생깁니다.", LAN "권한을 주었습니다."
       - 지금 있는 권한을 바꿀 때는 그 권한에 맞는 묶음이 미리 골라져 있습니다. 맞는 묶음이 없으면 '직접 고르기'입니다.
       - `revision`은 지금처럼 보냅니다.
  3. **나와 공유된 학급**: `classes.filter(c=>c.owner===false)` 목록입니다.
     - 한 줄 내용: 학급 이름, 대표 교사(`owner_name`, 있으면), 내 권한 묶음 이름, 교과, 종료일(`expires_at`, 있으면)
     - 버튼: '이 학급 열기'(`setClassId`, `render('dashboard')`)
     - 없으면 "공유받은 학급이 없습니다."
- **알림**(온라인): '오늘' 화면 01 처리 대기열 카드 위에 받은 초대가 있을 때만 한 줄 띠를 둡니다.
  - 문구: "공동 교사 초대 n건이 있습니다." + '확인하기' 버튼(`render('coteachers')`)
  - `my-class-invites` 실패는 조용히 무시합니다(띠만 안 보임).
- 390px에서 넘치지 않아야 합니다. 색은 `var(--tg-…)` 토큰만 씁니다.

## 건드리지 말 것
- 게임 파일, `cloud/deployment-state.json`, `graphify-out/`
- Firestore 규칙(모두 거부 그대로), `backup_scope.py`
- LAN 서버 권한 로직, LAN 표 구조
- 기존 권한 문서 일괄 변경

## 시험
- Python `tests/test_coteacher_invites.py`(새 파일, 온라인 가짜 Firestore)
  - 새 초대는 pending입니다. pending 상태에서 `authorize_teacher_class`는 403입니다. 직접 읽는 곳 가운데 최소 3곳(예: growth_timeline, assessment_data 목록, learning_peer_review)도 403이거나 결과에서 빠집니다.
  - 수락하면 active가 되고 접근됩니다. 거절하면 declined가 되고 접근이 안 됩니다. revision이 다르면 409입니다.
  - status 필드가 없는 옛 문서는 active로 접근됩니다.
  - active 권한의 내용을 바꿔도 active가 유지됩니다. declined 뒤 다시 초대하면 pending입니다.
  - `my-class-invites`에는 내 pending만 나오고, revoked·만료된 것은 빠집니다.
  - 다른 학교 교사 초대는 막지 않고 `same_school=False`입니다.
  - `vote`를 줄 수 있고, `authorize(..., "vote")`가 통과합니다.
  - 남의 초대에 응답하면 403 또는 409입니다.
- 기존 권한 시험(찾아서: `tests/test_*grant*`, `test_learning_extensions*`, `test_firebase_learning_extensions.py` 등)을 다시 돌립니다.
  - 새 초대가 pending이 되어 "저장 즉시 접근"을 기대하던 시험이 깨지면, 수락 단계를 거치게 고치고 보고합니다.
- node `tests/test_z6_coteacher_view.js`
  - 묶음 → actions 변환이 맞습니다.
  - 교과 전담은 교과가 없으면 api를 부르지 않습니다.
  - 지금 있는 권한 → 묶음 미리 고르기가 맞습니다.
  - 메뉴에 coteachers가 있습니다.
  - foundation에서 권한 칸이 빠졌습니다.
  - 상태 칩 문구가 맞습니다.
- 화면 캡처 `tests/capture_z6.js`
  - 온라인 화면을 합성 데이터로 띄우는 기존 방식을 따릅니다. 실서버 요청은 0개입니다.
  - 1280px과 390px에서 찍습니다.
  - 화면
    - `coteachers-owner`: 학급 2개, 초대 보냄 1, 수락함 1, 다른 학교 안내
    - `coteachers-invite-form`
    - `coteachers-received`: 받은 초대 1, 공유받은 학급 1
    - `dashboard-invite-banner`
  - 확인 항목: 넘침 0, 상태 칩 문구, 다른 학교 안내 문구
  - LAN 화면 `coteachers-lan`도 하나 찍습니다. 받은 초대 칸이 없고, 버튼이 '권한 주기'여야 합니다.
- 기존 시험 다시 돌리기
  - `test_firebase_cloud_ui.js`, `test_essay_browser.js`, `test_z2_class_manage.js`
  - `test_utility_modules_x2.py`, `test_firebase_build_source.py`, `test_essay_assets.py`
  - 백업 시험(`test_firebase_backup.py`)

## 완료 조건
- 위 시험과 캡처가 모두 통과합니다. 390px 넘침은 0입니다.
- 권한 문서를 직접 읽는 곳을 모두 점검하고, 그 목록을 보고에 적습니다.
- 커밋은 `task/Z-sonnet`에 합니다. 푸시, 병합, 브랜치 전환은 하지 않습니다.
