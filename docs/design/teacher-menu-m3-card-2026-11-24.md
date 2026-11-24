# 카드 MENU-M3 — 'AI 약속·학생 AI 튜터' 단계 화면

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M3('1. 순서 있는 기능을 한 메뉴로'의 첫 항목). M2까지 들어 있는 작업 브랜치 `task/MENU-M2-M12-sonnet`에서 이어서 한다.
교사 화면만 바꾼다. 학생 화면과 학생에게 보이는 문구는 그대로 둔다. 앱은 초등 전용이다. 온라인판만 해당한다(교실 PC판에는 튜터도, 학급 AI 약속을 고치는 화면도 없다).

## 목표
- 학급 AI 사용 약속을 '수업 템플릿' 화면에서 떼어 학생 AI 튜터 화면의 1단계로 옮긴다.
- 튜터 화면이 ① 학급 AI 약속 정하기 → ② 학생 동의 현황 → ③ 튜터 활동 열기 순서로 보인다.
- 메뉴 이름을 '학생 AI 튜터'에서 'AI 약속·학생 AI 튜터'로, '수업 템플릿·AI 약속'에서 '수업 템플릿'으로 바꾼다.

## 지금 상태 (조사한 사실)
- 약속 편집은 `cloud/site/cloud-learning-ui.js` 664~669행에 한 덩어리로 들어 있다. 글 상자 하나(한 줄에 규칙 하나)와 '학급 약속 저장' 버튼이다. `ai-promise`로 읽고 `ai-promise-save`로 저장한다. 저장 권한은 학급의 `assign`이다.
- 저장한 적이 없으면 서버가 기본 규칙 4개와 `updated_at: null`을 돌려준다. 지금 화면은 저장한 약속과 기본 약속을 구분해 보여 주지 않는다.
- 학생은 학생 첫 화면의 '학급 AI 사용 약속' 구역에서 읽고 '약속을 읽고 확인 기록 남기기'를 누른다. 저장 전이어도 기본 규칙에 동의할 수 있다.
- 동의에 걸린 기능은 튜터뿐이다(`cloud/ai_tutoring.py`의 `_check_ai_promise`). 다른 학생 AI 기능은 걸려 있지 않다.
- 학급에서 누가 동의했는지 돌려주는 읽기 동작은 없다.
- 템플릿마다 있는 `ai_promise` 규칙은 학급 약속과 별개다. 이 카드에서 건드리지 않는다.
- 튜터 화면의 '일시 중지'·'다시 시작'은 `expected_revision: 0`을 고정으로 보낸다(`cloud/site/cloud-ai-tutoring-ui.js` 171~189행). 서버는 저장할 때마다 revision을 올리고 다르면 409를 낸다. 같은 활동을 두 번째로 바꿀 때 실패한다.

## 범위
- 고칠 파일:
  - `cloud/site/cloud-ai-tutoring-ui.js`: 교사 화면(`renderTeacher`)과 메뉴 등록(52~64행)
  - `cloud/site/cloud-learning-ui.js`: 템플릿 화면의 약속 편집 제거(664~669행), 카드 제목(644행), 기록 화면 버튼 글자(207행)
  - `cloud/learning_extensions.py`: 새 읽기 동작 하나
  - `학생용_프로그램/essay.js`: 템플릿 메뉴 항목의 이름·설명(242행 근처), `teacherViewMeta`의 templates(195행 근처)
  - `학생용_프로그램/essay-stage2.js`: 교실 PC판 템플릿 화면의 안내 문구 가운데 '학급 AI 약속을 여기서 정한다'는 뜻의 글자만(589·604·620행 근처)
  - `cloud/site/online-scope.html` 27행: 기능 이름 표기
  - 시험: `tests/test_firebase_cloud_ui.js`, `tests/run_online_stage2_browser.js`, 새 시험
- 건드리지 말 것:
  - 학생 화면(`renderStudent`, 학생 첫 화면의 약속 구역)과 학생 메뉴 항목
  - 서버의 동의 검사(`_check_ai_promise`), `ai-promise`·`ai-promise-save`·`ai-promise-ack`의 동작과 권한
  - 템플릿의 `ai_promise` 규칙과 '상세 보기 (차시별 계획·AI 약속)' 버튼
  - `TEACHER_NAV_LAYOUT`, M2의 잠금 표
  - 교실 PC 서버
  - 튜터 화면의 대화 검토·삭제 동작(자리만 ③ 아래로 간다)

## 구현 결정

### 1. 새 읽기 동작 `ai-promise-status` (온라인 서버)
- 요청: `GET /api/essay/ai-promise-status?class_id=<id>`
- 권한: 그 학급의 학생 명단을 읽을 수 있는 교사. 같은 파일에서 학급 학생 명단을 돌려주는 읽기 동작(`students`)이 쓰는 검사와 같게 한다. 그 동작이 다른 모듈에 있으면 그 모듈의 검사를 그대로 불러 쓴다.
- 응답:
```json
{"class_id": "...", "updated_at": "2026-11-24T01:02:03+00:00" 또는 null,
 "total": 24, "acknowledged": 18,
 "students": [{"student_id": "...", "name": "김하늘", "number": "1", "acknowledged_at": "..." 또는 null}]}
```
- `updated_at`은 `classroomAiPromises/{class_id}`의 값이다. 없으면 null.
- `students`는 그 학급의 지금 학생만 담는다(보관·삭제된 학생은 뺀다. 명단 읽기와 같은 기준). 번호 순서로 정렬한다.
- 동의 기록은 `studentAiAcknowledgments`에서 `class_id`가 같은 것을 한 번에 읽어 맞춘다.
- 자료를 바꾸지 않는다. 감사 기록도 남기지 않는다(읽기다).
- `READ_ACTIONS`와 `read()`에 넣는 방식은 M2의 `teacher-readiness`와 같다.

### 2. 튜터 교사 화면 (`renderTeacher`)
- 학급이 없거나 고르지 않았을 때의 안내는 지금 그대로 둔다.
- 화면 제목 구역('AI 튜터링 관리')의 제목을 'AI 약속·학생 AI 튜터'로 바꾼다. 개인정보 안내 문구는 그대로 둔다.
- 그 아래에 단계 세 개를 차례로 그린다. 각 단계는 번호 동그라미, 제목, 상태 글자, 내용으로 이루어진다.

**① 학급 AI 약속 정하기**
- `ai-promise`로 읽는다. 내용은 템플릿 화면에서 쓰던 것과 같다: 글 상자 하나(레이블 '규칙 (한 줄에 하나, 각 300자 이내)'), '학급 약속 저장' 버튼. `assign` 권한이 없으면 글 상자는 읽기 전용이고 버튼이 없다(지금과 같은 기준).
- 상태 글자:
  - `updated_at`이 있으면 `저장함 · 2026. 11. 24.`(그 날짜)
  - 없으면 `저장 전` + 한 줄 안내 "아래는 기본 약속입니다. 학급에 맞게 고쳐 저장해 주세요."
- 저장: 줄바꿈으로 나누고, 앞뒤 공백을 지우고, 빈 줄을 뺀다(지금과 같다). 규칙이 하나도 없으면 서버에 보내지 않고 "규칙을 한 줄 이상 적어 주세요."를 알린다. 저장에 성공하면 '학급 약속을 저장했습니다.'를 알리고 세 단계를 다시 그린다.
- 저장해도 이미 한 학생 동의는 그대로 남는다(서버가 그렇게 동작한다). 저장 버튼 아래에 한 줄을 둔다: "약속을 고쳐도 이미 한 동의는 그대로 남습니다. 크게 바꿨다면 학생들에게 다시 읽어 보라고 알려 주세요."

**② 학생 동의 현황**
- `ai-promise-status`로 읽는다.
- 한 줄 요약: `24명 중 18명 동의`. 학생이 없으면 "이 학급에 학생이 없습니다."
- 아직 동의하지 않은 학생이 있으면 접힌 목록(`<details>`, 요약 글자 `아직 동의하지 않은 학생 6명`) 안에 번호와 이름을 보여 준다. 동의한 학생 목록은 보여 주지 않는다.
- 한 줄 안내: "학생은 학생 화면의 '학급 AI 사용 약속'에서 읽고 확인 기록을 남깁니다. 동의하지 않은 학생은 튜터를 시작할 수 없습니다."
- 읽기에 실패하면 이 단계에만 "동의 현황을 불러오지 못했습니다."를 보이고 나머지 단계는 그대로 그린다.
- 상태 글자: `18/24명`.

**③ 튜터 활동 열기**
- 지금 있는 '개설된 튜터링 활동 목록', '새 AI 튜터링 활동 만들기', '학생 참여 및 대화·성찰 검토'를 이 단계 안으로 옮긴다. 동작은 바꾸지 않는다(아래 4번의 수정만 한다).
- 약속이 저장 전(`updated_at`이 null)이고 개설된 활동이 하나도 없으면:
  - '새 AI 튜터링 활동 만들기' 버튼에 `aria-disabled="true"`를 주고(`disabled`는 쓰지 않는다), 누르면 활동을 만들지 않고 "먼저 ①에서 학급 AI 약속을 저장해 주세요."를 알린 뒤 ①의 글 상자로 초점을 옮긴다.
  - 상태 글자: `잠김 · 약속을 저장하면 열려요`
- 개설된 활동이 이미 있으면 약속이 저장 전이어도 잠그지 않는다(이미 있는 자료와 그 운영을 막지 않는다).
- 활동 목록과 대화 검토는 어떤 경우에도 잠그지 않는다.

### 3. 단계 표시의 모양
- 이 파일이 넣는 `<style>`(8~35행) 안에 `.tutor-step`, `.tutor-step-num`, `.tutor-step-head`, `.tutor-step-state` 규칙을 더한다. `--tg-*` 토큰만 쓴다. `#hex`와 `rgb()`는 쓰지 않는다(`tests/test_prod_bugfix_ui.js`가 본다).
- 번호 동그라미와 상태 글자의 색 규칙은 M2의 메뉴 표시와 같게 한다: 끝난 단계는 `--tg-accent-soft` 바탕에 `--tg-accent-text`, 할 차례는 글자색 바탕에 반전 글자, 잠김은 테두리만 있고 흐린 글자.
- 각 단계는 지금 화면의 구역(`section`)처럼 카드 하나로 그린다. 단계 사이에 선이나 화살표는 넣지 않는다.
- 390px 폭에서 제목과 상태 글자가 넘치면 상태 글자가 아래 줄로 내려간다.

### 4. 일시 중지·다시 시작 고치기
- `expected_revision`에 고정값 0 대신 그 활동의 지금 revision을 보낸다. 값은 `ai-tutoring-activities`가 돌려주는 활동에서 읽는다. 응답에 revision이 없으면 서버가 어떤 이름으로 돌려주는지 확인해 그 값을 쓴다.
- 저장에 성공하면 목록을 다시 읽는다(지금도 그렇게 하면 그대로 둔다).
- 409가 오면 "다른 곳에서 먼저 바뀌었습니다. 목록을 다시 불러옵니다."를 알리고 목록을 다시 읽는다.

### 5. 메뉴와 이름
- `cloud-ai-tutoring-ui.js`의 교사 메뉴 등록: label `AI 약속·학생 AI 튜터`, description `학급 AI 약속 정하고 튜터 열기·대화 검토`. 학생 메뉴 항목은 그대로 둔다.
- `essay.js`의 템플릿 항목: label `수업 템플릿`, description `수업 흐름 틀 고르고 다시 쓰기`. `teacherViewMeta`의 `templates:['수업 자료','수업 템플릿']`.
- 모든 설명은 한 줄이고 30자 이하다(`tests/test_menu_m1.js`가 본다).

### 6. 템플릿 화면에서 떼어 내기 (`cloud-learning-ui.js`)
- 664~669행의 '학급 AI 사용 약속' 구역을 지운다.
- 그 자리에 한 줄 안내와 버튼을 둔다: "학급 AI 사용 약속은 'AI 약속·학생 AI 튜터'에서 정합니다." + 버튼 `AI 약속·학생 AI 튜터 열기`. 버튼은 지금 메뉴(`arrangeTeacherNav(teacherNavGroups())`)에서 `u:ai-tutoring` 항목을 찾아 메뉴에서 눌렀을 때와 같은 방식으로 연다. 항목이 없으면(모듈이 없는 경우) 안내와 버튼을 그리지 않는다.
- 644행의 카드 제목 '수업 템플릿·학급 AI 약속'을 '수업 템플릿'으로 바꾼다.
- 207행의 버튼 글자 '수업 템플릿·학급 약속'을 '수업 템플릿'으로 바꾼다.
- 647행의 '상세 보기 (차시별 계획·AI 약속)'은 템플릿의 규칙을 가리키므로 그대로 둔다.

### 7. 그 밖의 표기
- `cloud/site/online-scope.html` 27행의 '수업 템플릿·학급 AI 약속'을 새 이름에 맞게 고친다. 그 줄이 기능을 나열하는 문장이면 '수업 템플릿'과 'AI 약속·학생 AI 튜터'로 나눠 적는다. 문맥을 읽고 뜻이 달라지지 않게 한다.
- `essay-stage2.js`(교실 PC판 템플릿 화면)의 안내 문구에 '학급 AI 약속'을 이 화면에서 정한다는 뜻의 글자가 있으면 지운다. 템플릿 자체의 AI 약속 규칙을 보여 주는 부분은 그대로 둔다.

## 테스트
- 고칠 시험:
  - `tests/test_firebase_cloud_ui.js` 261~269행: 지금은 `lessonTemplatesView`에서 '학급 약속 저장'을 누른다. 약속 저장 확인을 튜터 화면 시험으로 옮기고, 템플릿 화면에는 약속 글 상자가 없고 안내 버튼이 있음을 확인한다.
  - `tests/run_online_stage2_browser.js` 169·175행: 메뉴 버튼 이름 '수업 템플릿·AI 약속'을 '수업 템플릿'으로 바꾼다. 그 흐름이 템플릿 화면에서 약속을 저장하는 단계를 포함하면 튜터 화면으로 옮긴다.
- 새 시험(화면, node): `tests/test_firebase_cloud_ui.js`의 `harness`(응답 표로 `fetch`를 대신한다) 방식으로 튜터 교사 화면을 그린다.
  1. 단계가 ①②③ 순서로 세 개 그려지고 제목이 맞다.
  2. `updated_at`이 null이면 ①의 상태가 '저장 전'이고 기본 약속 안내가 보인다. 값이 있으면 '저장함'이다.
  3. ①에서 저장하면 `ai-promise-save`에 `{class_id, rules}`가 가고(빈 줄 제외) 알림이 뜬다. 규칙이 비면 서버에 보내지 않는다.
  4. ②의 요약이 `24명 중 18명 동의`이고, 접힌 목록에 동의하지 않은 학생만 번호·이름으로 나온다. 동의한 학생 이름은 화면에 없다.
  5. ②의 읽기가 실패해도 ①과 ③이 그려진다.
  6. 약속이 저장 전이고 활동이 없으면 '새 AI 튜터링 활동 만들기'에 `aria-disabled="true"`가 있고, 눌러도 `ai-tutoring-activity-save`가 가지 않는다. 활동이 하나라도 있으면 잠기지 않는다. 약속이 저장돼 있으면 잠기지 않는다.
  7. 일시 중지가 그 활동의 revision을 `expected_revision`으로 보낸다(0이 아닌 값으로 확인).
  8. 교사 메뉴 항목의 이름·설명이 5번과 같고, 설명이 30자 이하다. 학생 메뉴 항목은 바뀌지 않았다.
- 새 시험(서버, Python): `tests/test_firebase_teacher_readiness.py` 방식으로 `ai-promise-status`를 확인한다.
  - 저장 전: `updated_at`이 null. 저장 뒤: 값이 있다.
  - 학생 3명 중 1명 동의: `total` 3, `acknowledged` 1, 그 학생만 `acknowledged_at`이 있다. 번호 순서다.
  - 다른 학급의 동의 기록은 섞이지 않는다.
  - 그 학급에 권한이 없는 교사와 학생은 거절된다.
- 실행:
  - `node --test tests/test_firebase_cloud_ui.js tests/test_menu_m2.js tests/test_menu_m1.js tests/test_prod_bugfix_ui.js tests/test_app_dialog.js tests/test_teacher_nav_morph.js tests/test_teacher_nav_lens.js tests/test_cross_screen_x3.js tests/test_z1_screen_cleanup.js tests/test_z6_coteacher_view.js tests/test_inquiry_teacher_x5.js tests/test_essay_browser.js tests/test_utility_shell.js tests/test_week_calendar.js`
  - 새 Python 시험, `python -B -m unittest discover -s tests -p "test_ai_tutoring.py"`, `-p "test_firebase_learning_extensions.py"`, `-p "test_utility_modules_x2.py"`
  - 실행 전에 `tests` 폴더에서 `AI 튜터`, `ai-promise`, `수업 템플릿`을 찾아 이 목록에 없는 관련 시험이 있으면 함께 돌린다.
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다. 화면 확인은 검수자가 한다.

## 완료 조건
- 교사 메뉴 '과제·평가'에 'AI 약속·학생 AI 튜터'가, '수업 자료'에 '수업 템플릿'이 보인다.
- 튜터 화면에 ①②③이 차례로 보이고, ①에서 약속을 저장할 수 있다.
- ②에 동의한 학생 수와 아직 동의하지 않은 학생이 보인다.
- 약속이 저장 전이고 활동이 없을 때만 새 활동 만들기가 잠긴다.
- 같은 활동을 일시 중지했다가 다시 시작할 수 있다.
- 템플릿 화면에 약속 편집이 없고, 튜터 화면으로 가는 안내 버튼이 있다.
- 학생 화면은 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
