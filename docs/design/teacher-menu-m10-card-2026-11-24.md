# 카드 MENU-M10 — 탐구실 '자리 배치 모둠 가져오기', 게임 문항 세트의 '문제은행에서 만들기'

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M10('3. 통합'의 자리 배치 모둠, '1. 순서 있는 기능'의 게임 문항). 작업 브랜치 `task/MENU-M2-M12-sonnet`에서 이어서 한다.
교사 화면만 바꾼다. 서버와 학생 화면은 건드리지 않는다. 앱은 초등 전용이다.

## 목표
- 함께 탐구실의 수동 모둠 편성 창에 '자리 배치 모둠 가져오기' 버튼을 둔다(온라인판, 직소가 아닌 활동).
- 게임 문항 세트 화면에서 쓸 수 있는 문항이 없을 때 '문제은행에서 만들기'로 문제은행에 갔다가 돌아올 수 있게 한다(온라인판·교실 PC판).

## 지금 상태 (조사한 사실)

### 탐구실 모둠
- 교사 탐구실 화면은 `교사용_프로그램/inquiry.js` 하나다(온라인판·교실 PC판 공용). 템플릿의 id는 모두 `inq-`로 시작해야 하고, 색을 직접 적거나 `confirm`·`alert`·`prompt`를 쓰면 안 된다(`tests/test_inquiry_teacher_x5.js`가 본다).
- 이 파일에는 자체 `api(path, options)`가 있고 절대 주소로 부른다(전역 `api`를 가린다).
- 수동 편성 창(`inq-manualAssignModal`): '생성할 모둠 수'(`inq-manualGroupCount`, 1~12), '모둠 선택지 갱신', 학생 표(번호·이름·배정 모둠·역할), '취소', '모둠 배정 저장'.
  - `openManualAssignModal`이 학급 학생을 읽고, `renderManualAssignTable`이 줄마다 모둠 고르기와 역할 고르기를 그린다. '미배정' 선택지는 없다.
  - `saveManualAssignment`가 `POST /api/inquiry/groups-manual {activity_id, groups:[{name:'1모둠', members:[{student_id, role}]}]}`를 보낸다. 모둠 이름은 화면이 `n모둠`으로 고정해 보낸다. 서버는 이름을 아무 글자나 받는다.
- 직소 활동(`act.mode==='jigsaw'`)은 모둠 구조가 다르다(모집단·전문가 모둠을 서버가 만든다). 자리 배치 모둠을 그대로 넣을 수 없다.
- 자리 배치(`cloud/site/cloud-seating-ui.js`, 온라인만)의 모둠은 `GET /api/essay/seating-state?class_id=`의 `groups:[{id, name, student_ids:[…]}]`로 읽는다. 모둠이 없으면 빈 목록이다. 학급 주인과 읽기 권한이 있는 공동 교사가 읽을 수 있다. 학생 id는 탐구실이 쓰는 것과 같다. 모둠은 12개까지다.
- 교실 PC판에는 자리 배치가 없다. 온라인인지는 전역 `isCloudMode()`로 안다.

### 게임 문항 세트
- 문항 세트 화면은 앱과 따로 뜨는 페이지다. 온라인판 `cloud/site/game-content-teacher.html` + `cloud-game-content-teacher.js`, 교실 PC판 `교사용_프로그램/game-content.html` + `game-content.js`.
- 문항 목록(`content-library`)은 교사 본인의 문항 가운데 그 학급에서 쓸 수 있는 것을 준다. 줄마다 `eligible`(자동 채점 문항이고 첨부가 없으면 참)과, 아니면 그 이유가 붙는다.
- 줄이 하나도 없으면 `#problem-list`에 '이 학급에 사용할 수 있는 내 문항이 없습니다.'만 보인다. 줄은 있는데 모두 쓸 수 없으면 꺼진 체크박스와 이유만 보인다. 두 경우 모두 문제은행으로 가는 길이 없다.
- 교사 앱(`essay.js`)은 주소의 `?view=`를 `TEACHER_URL_VIEWS`에 있는 값만 받는다. 지금은 `inquiry`와 `vote`뿐이고, `openRequestedTeacherView`는 유틸리티 화면만 연다. 처리한 뒤 주소에서 지운다. 돌아갈 곳을 기억하는 기능은 없다.

## 범위
- 고칠 파일:
  - `교사용_프로그램/inquiry.js`: 수동 편성 창
  - `cloud/site/cloud-game-content-teacher.js`, `교사용_프로그램/game-content.js`: 쓸 수 있는 문항이 없을 때의 안내
  - `학생용_프로그램/essay.js`: `?view=problems` 받기, 문제은행 화면의 돌아가기 띠
  - `학생용_프로그램/essay.css`: 필요하면 띠의 모양(지금 있는 `.coteacher-banner`를 다시 쓸 수 있으면 새 규칙을 만들지 않는다)
  - 시험: 아래 '테스트'
- 건드리지 말 것:
  - 서버 코드
  - 자리 배치 화면(`cloud-seating-ui.js`)
  - 직소 모둠 배정
  - 무작위 자동 배정, 역할 순환, 편성 이력
  - 문항 세트의 저장·게임 방 만들기 동작
  - M2의 잠금 표

## 구현 결정

### 1. 자리 배치 모둠 가져오기 (`inquiry.js`)
- 수동 편성 창의 '모둠 선택지 갱신' 버튼 옆에 버튼 `자리 배치 모둠 가져오기`(id `inq-btnImportSeating`)를 둔다.
- 보이는 조건: `typeof isCloudMode === 'function' && isCloudMode()`이고, 지금 활동이 직소가 아닐 때. 아니면 버튼을 숨긴다(`hidden`).
- 누르면:
  1. 이 파일의 `api`로 `GET /api/essay/seating-state?class_id=<활동의 학급>`을 읽는다.
  2. 실패하면 창 안에 "자리 배치 모둠을 불러오지 못했습니다."를 알리고 표는 그대로 둔다.
  3. `groups`가 비었거나 모든 모둠에 학생이 없으면 "자리 배치에 모둠이 없습니다. 우리 반 → 자리 배치에서 모둠을 먼저 만들어 주세요."를 알리고 표는 그대로 둔다.
  4. 학생이 한 명 이상 있는 모둠만 순서대로 쓴다. '생성할 모둠 수'를 그 수로 바꾸고 표를 다시 그린다. 학생마다 자기 자리 배치 모둠이 골라져 있다.
  5. 자리 배치 모둠에 없는 학생(나중에 온 학생 등)은 그때 인원이 가장 적은 모둠에 차례로 넣는다.
  6. 역할은 지금 표가 기본으로 주는 방식 그대로, 모둠 안 순서대로 돌려 준다.
  7. 모둠 이름은 자리 배치의 이름을 쓴다. 표의 '배정 모둠' 선택지에도 그 이름이 보인다. 저장할 때 `name`으로 그 이름을 보낸다.
  8. 창 안에 결과 한 줄을 알린다: `자리 배치 모둠 4개를 가져왔습니다. 저장하기 전에 확인해 주세요.` 자리 배치에 없던 학생이 있으면 `(자리 배치 모둠에 없던 학생 2명은 인원이 적은 모둠에 넣었습니다.)`를 덧붙인다.
- 가져온 뒤 '모둠 선택지 갱신'을 누르면 이름은 다시 `n모둠`이 된다(지금 동작).
- 저장은 지금의 '모둠 배정 저장' 그대로다. 가져오기만으로는 아무것도 저장하지 않는다.
- 알림 줄은 창 안의 글자 칸(id `inq-manualAssignNotice`, `role="status"`)에 쓴다. 창을 열 때마다 비운다.
- 가져온 이름을 담는 변수는 창을 열 때와 '모둠 선택지 갱신' 때 비운다.

### 2. 문항 세트 화면의 '문제은행에서 만들기' (두 파일)
- 쓸 수 있는 문항이 없다 = 받은 줄 가운데 `eligible`이 참인 것이 하나도 없다(줄이 0개인 경우 포함).
- 그럴 때 `#problem-list` 아래에 안내와 링크를 더한다.
  - 줄이 0개: 지금 문장 뒤에 링크.
  - 줄은 있지만 모두 쓸 수 없음: 한 줄 "게임에는 자동 채점 문항(선택형·OX·단답형 등)만 쓸 수 있습니다." 뒤에 링크.
  - 링크 글자: `문제은행에서 만들기`.
  - 주소: 온라인판 `/교사용_프로그램/essay.html?view=problems&from=game-content&class_id=<학급>`, 교실 PC판 `essay.html?view=problems&from=game-content&class_id=<학급>`. 학급 값은 `encodeURIComponent`로 넣는다. 학급을 고르지 않았으면 `class_id`를 뺀다.
- 쓸 수 있는 문항이 하나라도 있으면 아무것도 더하지 않는다.
- 학급을 바꿔 목록을 다시 그리면 안내도 다시 판단한다(전에 붙인 안내가 남지 않게).

### 3. `?view=problems` 받기와 돌아가기 띠 (`essay.js`)
- `TEACHER_URL_VIEWS`에 `problems`를 더한다. 이 값은 유틸리티가 아니라 화면이다.
  - `parseTeacherViewParam`: `view=problems`이면 `{view:'problems', from, classId}`를 돌려준다. `from`은 `'game-content'`일 때만 남기고 다른 값은 버린다. `class_id`는 `^[A-Za-z0-9_-]{1,128}$`일 때만 남긴다.
  - 주소에서 지우는 것은 지금처럼 한다(`view`, `from`, `class_id`를 함께 지운다. 다른 인자는 남긴다).
  - `openRequestedTeacherView`: `problems`이면 `class_id`가 내 학급 목록에 있을 때 `setClassId`로 고르고, `openTeacherView('문제은행·출제', 'problems')`로 연다(M2의 잠금 안내를 그대로 따른다).
- 돌아가기: 모듈 변수 `gameContentReturn`(처음 값 `null`). `from`이 `'game-content'`이면 `{classId}`를 넣는다.
  - 문제은행 화면(`problemView`)을 그릴 때 이 값이 있으면 맨 위에 띠를 둔다.
    - 글: `게임 문항 세트에 쓸 문항을 만드는 중이에요. 자동 채점 문항(선택형·OX·단답형 등)을 만든 뒤 돌아가세요.`
    - 버튼 `문항 세트로 돌아가기`: `gameContentReturn`을 비우고 `navigateTo(주소)`. 주소는 코드가 만든다: 온라인이면 `/game-content-teacher.html`, 아니면 `game-content.html`, `classId`가 있으면 `?class_id=`를 붙인다. **주소 인자에서 받은 글자로 갈 곳을 정하지 않는다.**
    - 버튼 `닫기`: `gameContentReturn`을 비우고 띠를 없앤다.
  - 띠는 문제은행 화면을 다시 그려도(문항 저장 뒤) 남는다. 다른 화면으로 가도 값은 남고, 문제은행에 다시 오면 띠가 다시 보인다. 페이지를 새로 열면 없어진다.
- 띠의 모양은 대시보드의 받은 초대 띠(`.coteacher-banner`)를 다시 쓴다.

## 테스트
- 고칠 시험:
  - `tests/test_inquiry_teacher_x5.js` 49~62행: `?view=` 파서. 모르는 값은 여전히 null이다. `problems`가 더해진 것에 맞춘다.
- 새 시험 `tests/test_menu_m10.js`(node):
  1. `parseTeacherViewParam`: `?view=problems` → 화면 `problems`. `&from=game-content&class_id=abc_1` → 둘 다 남는다. `from=evil`, `class_id=../x`, `class_id`가 129자 → 버린다. 주소의 다른 인자는 남는다.
  2. `openRequestedTeacherView`: 내 학급이면 그 학급을 고르고 문제은행을 연다. 내 학급이 아니면 학급을 바꾸지 않는다. 문제은행이 잠겨 있으면 잠금 안내가 뜬다(화면을 바로 열지 않는다).
  3. 돌아가기 띠: `gameContentReturn`이 있으면 문제은행 맨 위에 띠가 있다. '문항 세트로 돌아가기'가 온라인이면 `/game-content-teacher.html?class_id=…`, 교실 PC판이면 `game-content.html?class_id=…`로 간다. '닫기' 뒤에는 다시 그려도 띠가 없다. 값이 없으면 띠가 없다.
  4. 문항 세트 화면(두 파일 각각): 줄이 0개면 지금 문장과 링크, 모두 쓸 수 없으면 안내 한 줄과 링크, 하나라도 쓸 수 있으면 링크가 없다. 링크 주소가 위에 적은 모양이고 학급 값이 인코딩돼 있다. 학급을 바꾸면 안내가 다시 판단된다.
  5. 자리 배치 가져오기(`inquiry.js`): 온라인이고 직소가 아니면 버튼이 보인다. 교실 PC판이나 직소 활동이면 숨는다.
  6. 가져오기: 모둠 셋(한 모둠은 비어 있음)과 자리 배치에 없는 학생 하나가 있을 때, 모둠 수가 2가 되고, 학생들이 자기 모둠에 골라져 있고, 없는 학생은 인원이 적은 모둠에 들어가고, 알림 줄이 맞다. 저장하면 `groups-manual`에 자리 배치의 모둠 이름과 학생이 간다.
  7. 모둠이 없으면 안내 문장이 나오고 표가 바뀌지 않는다. 읽기에 실패해도 표가 바뀌지 않는다.
  8. 가져온 뒤 '모둠 선택지 갱신'을 누르고 저장하면 이름이 `1모둠`, `2모둠`이다.
- 실행:
  - `node --test tests/test_menu_m10.js tests/test_inquiry_teacher_x5.js tests/test_games_hall_ui.js tests/test_menu_m2.js tests/test_essay_browser.js tests/test_z6_coteacher_view.js tests/test_firebase_cloud_ui.js tests/test_prod_bugfix_ui.js tests/test_app_dialog.js`
  - `python -B -m unittest discover -s tests -p "test_game_content_local.py"`, `-p "test_firebase_foundation.py"`(파일 목록을 본다)
  - 실행 전에 `tests` 폴더에서 `manualAssign`, `game-content`, `parseTeacherViewParam`, `TEACHER_URL_VIEWS`를 찾아 이 목록에 없는 관련 시험이 있으면 함께 돌린다.
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다.

## 완료 조건
- 온라인판의 직소가 아닌 탐구 활동에서, 수동 편성 창의 '자리 배치 모둠 가져오기'로 자리 배치 모둠이 표에 채워지고, 저장하면 그 이름과 학생으로 모둠이 만들어진다.
- 교실 PC판과 직소 활동에는 그 버튼이 없다.
- 문항 세트 화면에서 쓸 수 있는 문항이 없으면 '문제은행에서 만들기'가 보이고, 누르면 교사 앱의 문제은행이 열린다(잠겨 있으면 잠금 안내).
- 문제은행 맨 위의 '문항 세트로 돌아가기'로 문항 세트 화면에 돌아간다.
- 서버와 학생 화면은 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
