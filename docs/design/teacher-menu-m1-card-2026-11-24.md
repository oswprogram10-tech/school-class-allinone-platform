# 카드 MENU-M1 — 교사 메뉴 재배치 (순서·이름·설명)

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 카드 M1. 그 문서의 '1. 순서 있는 기능을 한 메뉴로'와 '다시 분석한 결과'를 먼저 읽는다.
교사 메뉴만 바꾼다. 화면은 새로 만들지 않는다. 앱은 초등 전용이다.

사용자 결정(2026-11-24): 달력 이름은 **'시간표·달력'**, 진단 이름은 **'생각 모으기'**.

## 범위
- 고칠 파일:
  - `학생용_프로그램/essay.js`: `teacherViewMeta`(두 줄), `teacherNavGroups`, `TEACHER_NAV_LAYOUT`, `TEACHER_HERO_COPY`(live·prepare 두 줄)
  - `cloud/site/cloud-classroom-diagnostics-ui.js`: 교사 화면 카드 제목 두 곳
  - `tests/test_z1_screen_cleanup.js`, `tests/run_browser_35.js`, `tests/run_firebase_preview.js`: 아래 '테스트'에 적은 줄만
  - 새 시험 `tests/test_menu_m1.js`
  - `docs/maintenance/modules/shell-navigation.md`: 메뉴 순서나 항목 이름을 적은 곳이 있으면 맞춘다. 없으면 건드리지 않는다.
- 건드리지 말 것:
  - 학생 메뉴(`studentNavGroups`)와 학생 화면, 학생에게 보이는 문구
  - `arrangeTeacherNav`·`teacherNavKeys`의 동작
  - `openUtilityPanel`의 `inquiry-jigsaw` 처리(967·975~984행). 그대로 둔다.
  - `교사용_프로그램/inquiry.js`, `teacher-nav-lens.js`, `teacher-nav-morph.js`, `essay.css`
  - 다른 cloud 모듈이 메뉴 항목을 넣는 자리(`learn.items.push` 등). 자리는 `TEACHER_NAV_LAYOUT`이 옮긴다.
  - 서버 코드
  - 단계 번호·자물쇠·잠금 안내(M2 몫), 항목 합치기(M3~M11 몫)

## 구현 결정

### 1. `TEACHER_NAV_LAYOUT` (이 값 그대로)
```js
const TEACHER_NAV_LAYOUT = {
  live:['calendar','diagnostics','u:class-focus','videos','#cloud-game-link','#cloud-vote-link','./'],
  learn:['assignments','tasks','u:adaptive-diagnostics','u:ai-tutoring','paper-card-scan.html'],
  prepare:['curriculum','problems','u:inquiry','courses','templates','#marketplace-link','u:interactive-materials','u:external-links','/apps.html'],
  class:['classes','u:seating','u:guardian-sharing','u:attendance','u:wellbeing','u:points','u:class-showcase','coteachers','foundation'],
  records:['statistics','stage4'],
  settings:['setup','records','/notifications.html','u:settings']
};
```
- 바뀌는 것은 세 가지다.
  - 함께 탐구실(`u:inquiry`)이 `live`에서 `prepare`의 셋째 자리로 간다. `prepare`는 교육과정 자료 → 문제은행 → 함께 탐구실 → 수업 설계 순서다.
  - `u:inquiry-jigsaw` 키를 지운다.
  - 보호자 연결(`u:guardian-sharing`)이 출결·마음 체크인 앞으로 온다.
- `learn`, `records`, `settings`는 그대로다.

### 2. `teacherNavGroups`
- 항목 글자를 아래처럼 바꾼다. 적지 않은 항목은 그대로 둔다.

| 항목 | label | description |
|---|---|---|
| `view:'calendar'` | 시간표·달력 | 주·월·학년도 보기, 과제 마감과 학사 일정 |
| `view:'diagnostics'` | 생각 모으기 | (그대로) 수업 중 학생 생각 바로 확인 |
| `utility:'inquiry'` | (그대로) 함께 탐구실 | 모둠 탐구 활동방, 직소 협동학습 포함 |
| `id:'cloud-game-link'` | (그대로) 게임 관제실 | 수업 게임 방 열기, 전체 게임, 공유·관리 |
| `id:'marketplace-link'` | (그대로) 마켓플레이스 | 인기 자료와 게임·문항·수업 자료 찾고 올리기 |

- `{utility:'inquiry-jigsaw', label:'직소 협동학습', …}` 항목을 지운다. 직소 활동은 함께 탐구실의 새 활동 창에서 방식으로 고른다(이미 있는 기능).
- 소스의 항목 순서도 `TEACHER_NAV_LAYOUT`과 같게 맞춘다.
  - `{utility:'inquiry', …}` 글자를 `live` 배열에서 `prepare` 배열로 옮긴다.
  - `prepare` 배열은 교육과정 자료, 문제은행·출제, 함께 탐구실, 수업 설계·학급 공개(조건부 그대로), 수업 템플릿·AI 약속, 마켓플레이스(조건부 그대로) 순서로 적는다.
  - 조건(`typeof coursesView==='function'`, `!isCloudMode() || window.THINK_GROW_CLOUD_GAME_LINKS === true`)은 바꾸지 않는다.
- `{utility:'inquiry', label:'함께 탐구실'` 로 시작하는 글자 모양은 유지한다(`tests/test_inquiry_teacher_x5.js`가 본다).
- 교실 PC판(온라인이 아닐 때)에 `live` 끝에 넣는 '기존 학급 화면'(`./`)은 그대로 둔다.
- 설명은 모두 한 줄이고 30자를 넘지 않는다(메뉴 판에서 한 줄 말줄임으로 그린다).
- 함수 위 주석(184~185행, 212~214행)과 배열 안 주석은 새 순서에 맞게 고친다.

### 3. `teacherViewMeta`
- `calendar:['수업','시간표·달력']`
- `diagnostics:['수업','생각 모으기']`
- 함께 탐구실은 이 표에 없다. 도구 판의 묶음 이름은 메뉴에서 넘겨받으므로 '수업 자료'로 저절로 바뀐다. 따로 고칠 곳이 없는지만 확인한다.

### 4. `TEACHER_HERO_COPY`
- `live:'수업 시간에 바로 꺼내 쓰는 시간표·생각 모으기·영상·게임 도구예요.'`
- `prepare:'교육과정 자료, 문항, 탐구 활동과 수업 설계를 순서대로 준비해요.'`
- 나머지 네 줄은 그대로 둔다.

### 5. 생각 모으기 화면 제목
- `cloud/site/cloud-classroom-diagnostics-ui.js` 18행과 21행의 카드 제목 `'실시간 생각 진단'`을 `'생각 모으기'`로 바꾼다. 메뉴와 화면 위 경로 표시가 같은 이름이 되게 하려는 것이다.
- 이 파일의 학생 쪽 문구와 다른 문구는 바꾸지 않는다.

### 6. '오늘' 화면
- 묶음별 바로가기는 같은 메뉴 결과(`arrangeTeacherNav(teacherNavGroups())`)를 읽으므로 따로 고칠 것이 없다. 코드를 읽어 그런지 확인하고, 다르면 고치지 말고 보고한다.

## 테스트
- 새 시험 `tests/test_menu_m1.js`. `tests/test_cross_screen_x3.js`의 `navContext`처럼 `vm`으로 `teacherNavGroups`·`TEACHER_NAV_LAYOUT`·`teacherNavKeys`·`arrangeTeacherNav`를 잘라 실행한다. 파일 끝의 실행 방식도 그 파일을 따른다.
  1. 온라인(`THINK_GROW_CLOUD`와 `THINK_GROW_CLOUD_GAME_LINKS`가 참, `classroomDiagnosisView`와 `coursesView`가 정의됨)에서 정리한 결과:
     - `live`의 키 순서가 calendar, diagnostics, videos, #cloud-game-link, #cloud-vote-link다.
     - `prepare`의 키 순서가 curriculum, problems, u:inquiry, courses, templates, #marketplace-link다.
  2. 가짜 항목(`u:seating`, `u:attendance`, `u:wellbeing`, `u:points`, `u:class-showcase`를 `learn`에, `u:guardian-sharing`을 `settings`에, `u:class-focus`를 `live`에)을 넣고 정리하면:
     - `class`가 classes, u:seating, u:guardian-sharing, u:attendance, u:wellbeing, u:points, u:class-showcase, coteachers, foundation 순서다.
     - `live`에서 u:class-focus가 diagnostics 바로 뒤다.
  3. 어느 묶음에도 `utility:'inquiry-jigsaw'` 항목이 없고, `TEACHER_NAV_LAYOUT` 어디에도 `'u:inquiry-jigsaw'`가 없다.
  4. 이름과 설명이 위 표와 같다. `teacherViewMeta`의 두 줄도 정규식으로 본다.
  5. 교실 PC판(`THINK_GROW_CLOUD`가 거짓)에서 `live`의 마지막이 `./`이고, 함께 탐구실은 `prepare`에 있다.
  6. 교사 메뉴의 모든 description에 줄바꿈이 없고 30자 이하다.
  7. `TEACHER_HERO_COPY.live`에 '탐구'가 없고 `prepare`에 '탐구'가 있다.
  8. `cloud-classroom-diagnostics-ui.js`에 `'실시간 생각 진단'`이 0건이다.
- 고칠 시험:
  - `tests/test_z1_screen_cleanup.js`의 'TEACHER_NAV_LAYOUT places the new entries': 106행(직소가 탐구실 바로 뒤)과 110행(직소 메뉴 항목 글자)을 "직소 메뉴 항목과 배치 키가 없다"로 바꾼다. 128행(`inquiryKind` 처리)은 그대로 둔다.
  - `tests/run_browser_35.js` 121행, `tests/run_firebase_preview.js` 198행: `aria-label="실시간 생각 진단"`을 `aria-label="생각 모으기"`로 바꾼다.
- 실행:
  - `node --test tests/test_menu_m1.js tests/test_z1_screen_cleanup.js tests/test_cross_screen_x3.js tests/test_z6_coteacher_view.js tests/test_inquiry_teacher_x5.js tests/test_essay_browser.js tests/test_utility_shell.js tests/test_firebase_cloud_ui.js`
  - `python -B -m unittest discover -s tests -p "test_essay_polish.py"`
  - 위 시험 가운데 이 카드와 무관하게 원래 실패하던 것이 있으면 고치지 말고 보고한다(main에서 같은 명령으로 실패하는지 확인해서).
- 화면 사진과 녹화는 찍지 않는다. 화면 확인은 검수자가 몇 카드 뒤에 몰아서 한다.

## 완료 조건
- 교사 메뉴가 위 순서와 이름으로 나온다. 직소 협동학습 항목이 메뉴에 없다.
- 함께 탐구실이 '수업 자료' 묶음의 셋째 항목이다.
- 보호자 연결·주간 공유가 출결 참고 앞이다.
- 생각 모으기 화면의 카드 제목이 '생각 모으기'다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
- `AGENTS.md`의 graphify 규칙을 따른다(코드를 고친 뒤 `graphify update .`).
