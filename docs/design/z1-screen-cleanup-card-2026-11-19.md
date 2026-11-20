# 카드 Z1 — 화면 정리 묶음 (2026-11-19)

근거: `docs/design/backlog-z-plan-2026-11-19.md`의 Z1.
- 브랜치: `task/Z-sonnet`. `task/X-int` dc5d37db에서 갈라졌습니다.
- 앱은 초등 전용입니다. 게임 파일, 서버 API, 데이터 형식은 바꾸지 않습니다. 화면만 바꿉니다.

## 목표
1. 390px 화면에서 학생 명부 CSV 파일 칸이 카드 밖으로 넘치지 않게 합니다.
2. '학급 외부 수업 링크'를 우리 반 → 학생 명단 맨 아래에서 꺼내, **수업 자료** 메뉴의 도구 화면으로 옮깁니다(온라인 전용).
3. 숨은 기능에 입구를 만듭니다.
   - 직소 협동학습: 수업 메뉴
   - 익명 비교: 과제 줄 바로가기
   - 종이 카드 스캔: 설정 → 과제·평가로 옮김

## 구현 결정

### 1. CSV 파일 칸 (`학생용_프로그램/essay.js` classView, 2840·2853행 근처)
- 원인
  - `field(importer,'CSV 파일','rosterCsv','','file')`는 label 안에 input을 넣어 importer에 붙입니다.
  - 그런데 2853행 `add(importer,fileInput,previewBtn,…)`가 input을 label 밖으로 다시 옮깁니다.
  - 그래서 "CSV 파일" 이름표만 혼자 남고, 밖으로 나온 input은 `width:100%`에 여백이 더해져 넘칩니다.
- 고치기
  - `add(...)`에서 `fileInput`만 뺍니다. → `add(importer,previewBtn,importStatus,previewBox,confirmWrap,applyBtn)`
  - 결과 순서: 파일 선택(label 안) → 이름 열·번호 열 → 미리보기 버튼 → …
- `학생용_프로그램/essay.css`에 보호 규칙 하나를 더합니다. 같은 뜻의 규칙이 이미 있으면 그 규칙을 고칩니다.
  ```css
  input[type=file]{max-width:100%;box-sizing:border-box}
  ```

### 2. 외부 수업 링크를 수업 자료 도구 화면으로 (`cloud/site/cloud-external-links-ui.js`)
- 지금은 `classView`를 감싸 학생 명단 끝에 카드를 붙입니다(102~120행). 이 감싸기를 **없앱니다**.
- 대신 다른 도구 모듈과 같은 틀(X2)을 씁니다. 본보기는 `cloud/site/cloud-class-showcase-ui.js` 55~100행입니다.
  - `teacherNavGroups`를 감싸 `prepare` 묶음에 항목을 하나 더합니다. 이미 있으면 다시 넣지 않습니다.
    ```js
    {utility:'external-links', label:'외부 수업 링크', description:'학교가 승인한 외부 사이트 링크 게시·만료'}
    ```
  - `openUtilityPanel`을 감쌉니다. kind가 `'external-links'`가 아니면 원래 함수로 넘깁니다. 맞으면 다음 순서로 그립니다.
    1. `await leaveCurrentView()`
    2. `content = mountUtilityShell(group,label,{className:'external-links-page'})`
    3. 지금 카드의 도움말 두 줄(help·warning)을 그대로 씁니다. 카드 제목은 '학급 외부 수업 링크'를 유지합니다.
    4. `drawTeacher(body, classId)`
    5. `watchClassChange(content, id => …)`: 학급이 바뀌면 body를 다시 그립니다.
    6. 학급이 없으면 `empty(body,'위쪽에서 학급을 골라 주세요.')`
    7. 마지막에 `renderPrimaryNav()`
- `drawTeacher`는 전역 `classId` 대신 인자로 받은 학급 ID를 씁니다. 저장·취소 뒤 다시 그릴 때도 같은 인자를 넘깁니다.
- 학생 화면(`studentHome` 감싸기, 258행~)은 **그대로** 둡니다.
- 메뉴 자리: `essay.js`의 `TEACHER_NAV_LAYOUT.prepare`에서 `'u:interactive-materials'` 바로 뒤에 `'u:external-links'`를 넣습니다. LAN에는 이 모듈이 없어서 항목이 생기지 않습니다. 그래도 괜찮습니다.
- 맨 앞의 조건 검사(7행 `typeof classView …`)도 새 의존에 맞게 고칩니다: `teacherNavGroups`, `openUtilityPanel`, `mountUtilityShell`, `studentHome`.

### 3-1. 직소 협동학습 입구
- `essay.js` `teacherNavGroups()`의 `live` 묶음에서 `inquiry` 항목 바로 뒤에 넣습니다.
  ```js
  {utility:'inquiry-jigsaw', label:'직소 협동학습', description:'함께 탐구실에서 직소 모드 새 활동 만들기'}
  ```
  `TEACHER_NAV_LAYOUT.live`에도 `'u:inquiry'` 뒤에 `'u:inquiry-jigsaw'`를 넣습니다. LAN과 온라인 모두 보입니다.
- `openUtilityPanel(kind,…)`
  - `kind==='inquiry-jigsaw'`이면 함께 탐구실과 같은 화면을 씁니다. `className:'inquiry-view'`도 같습니다.
  - `ThinkGrowInquiryTeacher.mount(content,{activityId:'',create:'jigsaw'})`로 엽니다.
  - 학급이 바뀌면 일반 `openUtilityPanel('inquiry', group, '함께 탐구실')`로 다시 엽니다. 이때는 새 활동 창 없이 엽니다.
  - `kind==='inquiry'` 분기와 코드를 나눠 쓰도록 정리합니다. 같은 코드를 복사하지 않습니다.
- `교사용_프로그램/inquiry.js`의 `mount`
  - 활동 목록을 불러온 뒤, `activityId`가 없고 `options.create==='jigsaw'`이면 다음을 합니다.
    1. `openModal(null)`
    2. `$('formMode').value='jigsaw'`
    3. `$('jigsawTopicsConfigField').hidden=false`
    4. `$('formTitle')`에 focus
  - 그 밖의 `create` 값은 무시합니다.
  - 서버, 저장 형식, 직소 진행 화면은 바꾸지 않습니다.

### 3-2. 익명 비교 바로가기
- `essay.js` 과제 목록의 `assignmentRow`(3858행 근처)
  - `actions`의 '제출 현황·채점' 다음에 보조 버튼을 하나 더합니다.
    ```js
    button('익명 비교 화면',()=>openReport(parent,a.id,reportFilter,{focus:'anonymous'}),true)
    ```
  - 390px에서 버튼이 줄바꿈되어도 넘치지 않는지 확인합니다. `.assignment-actions`에 `flex-wrap`이 없으면 더합니다.
- `openReport(parent,id,preset='',opts={})`
  - `reportExtras`까지 끝난 뒤, `opts.focus==='anonymous'`이면 `parent.querySelector('[data-panel="anonymous-compare"]')`를 찾아 다음을 합니다.
    1. `scrollIntoView({block:'start'})`
    2. 그 카드 제목(h2/h3)에 `tabIndex=-1`을 주고 focus
  - 카드가 없으면(학급 없는 과제) 아무것도 하지 않습니다.
  - '현황 새로고침' 같은 다시 부르기는 지금처럼 opts 없이 둡니다.
- `학생용_프로그램/essay-extra.js` `anonymousDisplayPanel`: `card(...)`로 만든 box에 `box.dataset.panel='anonymous-compare'`를 붙입니다.

### 3-3. 종이 카드 스캔 메뉴 자리
- `essay.js` `teacherNavGroups()`
  - `settings` 묶음의 `paper-card-scan.html` 항목을 `learn` 묶음 끝으로 옮깁니다.
    ```js
    {href:'paper-card-scan.html', label:'종이 카드 스캔 (시험 중)', description:'인쇄 카드의 QR로 학생 응답 모으기'}
    ```
  - `TEACHER_NAV_LAYOUT`
    - `settings`에서 `'paper-card-scan.html'`을 지웁니다.
    - `learn` 끝(`'u:ai-tutoring'` 뒤)에 넣습니다.
- 계획에 있던 "카메라 인식이 안 됩니다" 안내는 **하지 않습니다**. dc5d37db에서 대체 QR 인식이 들어가 학교 PC에서도 읽힙니다. `paper-card-scan.*` 파일은 건드리지 않습니다.

## 건드리지 말 것
- 게임 파일
- 서버(`서버/`, `cloud/*.py`)
- `paper-card-scan*` 파일, `vendor/`
- `cloud/deployment-state.json`
- `graphify-out/`
- 학생 쪽 외부 링크 카드
- 직소 진행 로직

## 시험
- 새 파일 `tests/test_z1_screen_cleanup.js` (`node --test`, vm·문자열 검사)
  - 외부 링크 모듈
    - `classView`를 감싸지 않습니다.
    - `prepare` 묶음에 `external-links`가 한 번만 들어갑니다(두 번 불러도 한 번).
    - 다른 kind는 원래 `openUtilityPanel`로 넘어갑니다.
    - `drawTeacher`가 인자로 받은 학급 ID로 요청합니다.
  - `TEACHER_NAV_LAYOUT`
    - `prepare`에 `u:external-links`가 있습니다.
    - `live`에서 `u:inquiry-jigsaw`가 `u:inquiry` 바로 뒤에 있습니다.
    - `learn`에 `paper-card-scan.html`이 있고, `settings`에는 없습니다.
  - classView 소스에서 `add(importer,fileInput`이 사라졌습니다.
  - 과제 줄에 '익명 비교 화면' 버튼이 있고 `focus:'anonymous'`를 넘깁니다.
  - `anonymousDisplayPanel` box에 `data-panel="anonymous-compare"`가 있습니다.
- 화면 캡처 `tests/capture_z1.js`
  - 본보기: `tests/capture_backlog_y1.js`. 합성 데이터와 격리된 `tests/device_server.py` fixture를 쓰고, 실서버 요청은 0개입니다.
  - 1280px과 390px에서 찍고, `--quick`이면 1280px만 찍습니다.
  - 화면: `roster-csv`, `external-links`, `jigsaw-create`, `assignment-row`, `anonymous-focus`, `nav-learn`
  - 확인 항목(assert)
    - 390px에서 `document.documentElement.scrollWidth <= innerWidth`
    - CSV 파일 input이 label 안에 있습니다.
    - 직소 창의 `formMode` 값이 `jigsaw`이고, 주제 칸이 보입니다.
    - 익명 비교 카드가 화면 위쪽에 있고 focus를 받았습니다.
  - 느린 D: 디스크에서는 `TEST_FIXTURE_DIRECTORY`를 C: 쪽으로 줍니다.
- 기존 시험 다시 돌리기
  - `node --test`: `tests/test_firebase_cloud_ui.js`, `tests/test_app_dialog.js`, `tests/test_cross_screen_x3.js`, `tests/test_inquiry_teacher_x5.js`, `tests/test_stage6_ui_assets.js`, `tests/test_paper_card_scan.js`
  - `python -B -m unittest discover -s tests -p "<file>"`: `test_utility_modules_x2.py`, `test_firebase_build_source.py`, `test_build_patch_anchors.py`, `test_essay_assets.py`
  - 이 시험들이 옛 자리(학생 명단 안의 외부 링크 카드, 설정 안의 종이 스캔)를 기대하면, 새 자리에 맞게 고치고 보고에 적습니다.

## 완료 조건
- 위 시험과 캡처 확인이 모두 통과합니다.
- 390px 넘침이 0입니다.
- 커밋은 `task/Z-sonnet`에 합니다. 푸시, 병합, 브랜치 전환은 하지 않습니다.
