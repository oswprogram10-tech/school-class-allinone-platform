# UI-PLT-07 설정 흐름 정리: 설정 마법사, 자료·운영 설정, 체크박스

## 목표
교사가 설정 때문에 길을 잃지 않게 한다.
- 설정 마법사가 로그인할 때마다 뜨지 않게 하고, 대시보드에서 이어서 할 수 있게 한다.
- "자료·운영 설정" 한 화면에 섞여 있던 것을 성격별 묶음으로 나눈다.
- 화면에 보이는 개발용 표기를 교사가 읽을 수 있는 문장으로 바꾼다.
- 체크박스를 글자 왼쪽에 맞춘다(앱 전체).
- 두 설정 화면에도 UI-PLT-06 설계도 스타일을 입힌다.

먼저 읽을 것:
- `docs/design/design-system.md`
- `docs/design/ui-audit-2026-11-06.md` (이 카드는 점검 5·6·8·9번을 다룬다. 6번 중 마켓플레이스 표기는 제외)
- `.mece/cells/UI-PLT-06/TASK.md`, `.mece/cells/UI-PLT-06/REPORT.md` (설계도 스타일과 `foldCard()`)
- 지금 화면 사진: `docs/ui-screens/UI-AUDIT-20261106/teacher-{setup,records}-light-{1280,390}.png`
- 완성된 작업 화면 사진: `docs/ui-screens/UI-PLT-06/teacher-classes-light-1280.png`

**`codex/app-converter-release-20261104`에서 갈라진다.**

## 대상과 위치 (`학생용_프로그램/` 기준)

| 부분 | 그리는 곳 |
|---|---|
| 로그인 뒤 첫 화면 고르기 | `start()` essay.js 740행 |
| 화면 전환·작업 화면 class | `render()` essay.js 973행 (`teacher-work-view` toggle) |
| 대시보드 시작 | `dashboard()` essay.js 976행. 설정 상태 `setup` 994행 |
| 체크박스 | `field()` essay.js 688행, CSS `essay.css` 84행 `input[type=checkbox]` |
| 자료·운영 설정 | `recordsView()` essay.js 3035행 |
| 운영 패널들 | `operationsView()` essay-extra.js 696행 |
| 설정 마법사 | `onboardingView()` essay-setup.js 5행 |
| 이메일 인증 카드(온라인) | `cloud/site/cloud-email-verification-ui.js`가 `recordsView`·`onboardingView` 앞에 "내 이메일 인증" 카드를 붙인다. **이 파일은 고치지 않는다.** |
| CSS | `essay.css` 끝의 `/* UI-PLT-06 teacher work views */` 블록 뒤 |

## 구현 결정

1. **설정 마법사 자동 이동 (점검 5번).**
   - `start()` 740행의 조건을 바꾼다. 설정을 한 번도 저장하지 않은 교사만 마법사로 보낸다:
     `if(!teacherSetup.completed && !teacherSetup.revision) currentView='setup';`
   - `revision`은 로컬(`서버/essay_setup.py`)과 온라인(`cloud/account_setup.py`) 모두 저장할 때마다 1씩 오른다. 처음 가입한 교사는 0이다. 서버 코드는 바꾸지 않는다.
   - 따라서 "임시 저장하고 나중에 설정"을 한 번 누른 교사는 다음 로그인부터 대시보드로 간다.
   - `onboardingView`의 임시 저장 알림 문구에서 "다음 로그인에서 이어서 설정할 수 있습니다"를 "대시보드의 '설정 이어서 하기'에서 이어서 설정할 수 있습니다."로 바꾼다.

2. **대시보드 안내 띠.**
   - `dashboard()`가 첫 패널을 그리기 전에, `setup`이 있고 `setup.completed!==true`이면 `section.setup-callout`을 맨 위에 넣는다.
     - 제목 `h2`: "운영 설정이 아직 끝나지 않았어요"
     - 문장: "기기·학교망 확인, 개인정보 처리, AI 연결을 정해 두면 수업 준비가 편해집니다. 지금 하지 않아도 앱은 그대로 쓸 수 있어요."
     - 버튼: `button('설정 이어서 하기',()=>render('setup'),true)` (보조 버튼. 대시보드의 칠한 버튼을 늘리지 않는다)
   - 닫기 버튼은 두지 않는다. 설정을 완료하면 사라진다.
   - 모양: 대시보드 패널과 같은 1px `--bp-ink` 테두리, 왼쪽 4px `--tg-warning` 띠, 그림자 없음. 선택자는 `body.dashboard-view #workspace .setup-callout`.
   - 기존 대시보드 "운영 준비" 패널(`renderReadiness`)은 그대로 둔다.

3. **두 설정 화면에도 작업 화면 스타일.**
   - `render()`의 toggle 목록에 `'records'`, `'setup'`을 더한다: `['classes','problems','assignments','records','setup']`.
   - UI-PLT-06 패널 규칙이 그대로 적용된다. 새 CSS는 `body.teacher-work-view #workspace …` 아래에만 쓴다.

4. **자료·운영 설정 화면을 네 묶음으로 (점검 8번).**
   - 화면 맨 위 `card(parent,'자료·운영 설정')` 패널에 다음을 둔다:
     - 짧은 안내 `p.muted`: "계정, 자료, AI·개인정보, 기록을 나눠 두었습니다."
     - 묶음으로 가는 링크 줄 `nav.settings-jump`: "계정·보안", "자료 내보내기", "AI·개인정보", "기록·백업". 각 링크는 아래 묶음의 `id`(`settings-account`, `settings-data`, `settings-ai`, `settings-records`)로 이동한다. 알약 모양 보조 링크.
     - `button('내 운영 설정 열기',()=>render('setup'),true)` (지금 `operationsView` 맨 앞의 "내 운영 설정 · 기기·학교망·로그인 목표·개인정보" 버튼을 이 버튼으로 옮긴다)
   - 그 아래 네 묶음을 순서대로 그린다. 묶음 제목은 `card(parent,title,'01')`처럼 번호 머리(`dashboard-card-head`)를 쓴다. 묶음 `section`에 위 `id`를 준다.
     - **01 계정·보안**: 현재 비밀번호·새 비밀번호, "비밀번호 변경·모든 세션 종료", "복구 코드 발급", "내 모든 세션 종료"(`danger-action`). 안내 문장 "접속 코드는 학생에게 개별 전달해 주세요. 인터넷 공개 운영은 HTTPS 설정과 학교 개인정보 처리 안내를 완료한 뒤 진행해 주세요."는 여기 `p.muted`로.
       - 온라인에서 이메일 인증 카드("내 이메일 인증")가 화면 맨 앞에 붙어 있으면, `recordsView` 끝에서 그 `section`을 찾아 01 묶음 안 맨 앞으로 옮긴다(제목 `h2` 글자로 찾는다). 없으면 아무것도 하지 않는다.
     - **02 자료 내보내기**: "선택 학급 답안·평가 CSV 다운로드", 온라인 자료 이관(로컬 모드에서만, 지금 조건 그대로), "저장한 문구·평가 기준 템플릿". 안내 "학생 기록은 과제별 제출 현황과 학생 홈에서 확인합니다. 점수 수정과 공개 작업은 변경 이력으로 보관합니다."는 여기 `p.muted`로.
     - **03 AI·개인정보**: "AI 연결·운영 상태", "학교 개인정보 처리 안내·승인 설정", "개인정보 요청 처리".
     - **04 기록·백업**: "관리·평가 변경 이력 (최근 200건)"은 `foldCard`로 접는다(닫힘). "백업·복구·보존"은 펼친 채로.
   - 묶음 안의 기존 카드는 지금처럼 `card()`로 만들되 묶음 `section` 안에 넣는다(UI-PLT-06 규칙대로 안쪽 카드는 구분선만).
   - `operationsView(parent, groups)`로 인자를 하나 더한다. `groups`는 `{data, ai, records}` 묶음 요소이고, 없으면(기존 시험처럼 `operationsView(mount)`로 부르면) 지금처럼 모두 `parent`에 붙인다.
   - 지운다: 맨 끝 "학습 분석·첨부·문구 관리가 추가되었습니다. AI 제안은 교사 검토와 별도 공개 승인이 필요합니다." (변경 안내 문구라 설정 화면에 필요 없다)

5. **개발용 표기 (점검 6번 중 이 화면 몫).**
   - "AI 연결·운영 상태" 패널(essay-extra.js 700행):
     - 서버의 `settings.warning`(지금 "store=false는…")을 그대로 보이지 않는다. 대신 고정 문장: "AI 제공자에게 보낸 답안은 제공자 쪽에 일정 기간 보관될 수 있습니다. 학교의 외부 전송 승인과 계약 조건을 먼저 확인해 주세요."
     - "모델: gpt-4o-mini" 줄은 "사용할 모델 · {모델 이름}"(없으면 "사용할 모델 · 아직 정하지 않음")으로 바꾸고 모델 이름은 `--tg-mono` 글꼴 `span`으로.
     - `ai-settings`가 오류를 돌려줄 때 오류 문장을 보이는 지금 동작은 그대로다(시험이 "학교 정책 확인 필요"를 찾는다).
   - 서버 코드(`서버/essay_ai.py`)는 바꾸지 않는다.
   - 마켓플레이스의 "테스트 결제 내역" 등은 이 카드에서 다루지 않는다.

6. **체크박스 위치 (점검 9번, 앱 전체).**
   - `field()`에서 `type==='checkbox'`이면 체크박스를 글자 **앞**에 넣고 `label`에 class `check-field`를 준다. 다른 종류는 지금 그대로다. 돌려주는 값(`input`)과 `name`은 같다.
   - CSS(파일 앞쪽 공통 규칙 근처, 범위 class 없이): `label.check-field{display:flex;align-items:flex-start;gap:10px}` `label.check-field input[type=checkbox]{flex:0 0 auto;width:20px;height:20px;margin:2px 0 0}`. 84행 `margin-right:10px`는 `check-field` 안에서는 0으로.
   - `field()`를 쓰지 않고 직접 만든 체크박스(예: 일반 과제 학생 선택)는 이 카드에서 바꾸지 않는다.

7. **설정 마법사 모양 (`onboardingView`).**
   - "1 / 4 단계" 글자 대신 단계 표시 `ol.setup-steps`를 둔다: "기기·학교망", "로그인 목표", "개인정보", "AI 계정". 지금 단계 `li`에 class `is-current`와 `aria-current="step"`. 지난 단계는 `is-done`.
     - 기존 `progress` 요소(`role=status`)는 지우지 말고 화면에서 시각적으로 숨긴 채 글자를 그대로 갱신한다(화면 낭독기용). 저장소에 공용 숨김 class가 없으므로 class `setup-progress-text`를 주고 `position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap` 규칙을 `body.teacher-work-view #workspace` 아래에 둔다. `hidden` 속성은 쓰지 않는다(낭독기도 못 읽는다).
   - 버튼 줄: "다음 단계"·"설정 저장 후 시작"만 칠한 버튼, "이전 단계"·"임시 저장하고 나중에 설정"은 보조. 지금 인자 그대로라 바꿀 것 없으면 둔다. 줄은 오른쪽 정렬, 390px에서는 한 열.
   - 단계 안의 긴 안내 문단(`empty(...)`)은 그대로 둔다. 문구를 줄이지 않는다(법적·안전 안내다).
   - 단계 표시 모양: 가로 4칸, 칸마다 번호 원 + 이름, 지금 단계는 `--tg-accent` 테두리·굵게, 390px에서는 번호만 보이고 지금 단계 이름만 보인다.

## 건드리지 말 것
- API 호출, 저장 내용(`payload`), 서버 코드(`서버/`, `cloud/*.py`), 확인 창 문구.
- `cloud/site/` 전체(이메일 인증 카드 파일 포함), 게임 관련 파일, 마켓플레이스.
- 시험이 찾는 글자: "자료 보관", "선택 학급 보관", "요청 처리 기록", "정책 저장", "학교 정책 확인 필요"(오류 표시), "처음 사용하기 · 교사 개인 운영 설정"(마법사 제목, Playwright 시험이 찾는다), "내 운영 설정", "임시 저장하고 나중에 설정", "설정 저장 후 시작".
- 입력의 `name` 속성(`aiProvider`, `requestStatus`, `policyApproved`, `externalAI`, `setupAcknowledged`, `migrationConsent` 등).
- `onboardingView`가 만드는 첫 `card`가 `parent`의 첫 카드라는 점(이메일 인증 시험이 `onboarding[0]`을 본다). 단계 표시는 그 카드 안에 넣는다.
- UI-PLT-05 대시보드 패널·그래프와 UI-PLT-06 작업 화면 규칙. 안내 띠 하나만 더한다.
- `:root` 토큰 블록, `docs/design/tokens.json`, `docs/design/design-system.md`.
- `graphify-out/`, `.superdesign/`, 배포·푸시.

## 테스트
- `tests/test_essay_browser.js`에 시험 다섯 개를 더한다. 실행: `node --test tests/test_essay_browser.js`
  - `Setup flow: saved but unfinished setup does not force the wizard`
    - `teacher-setup`이 `{completed:false, revision:2, ...}`이면 `start()` 뒤 `currentView`가 `'setup'`이 아니다.
  - `Setup flow: never-saved setup still opens the wizard once`
    - `{completed:false, revision:0}`이면 `currentView`가 `'setup'`이다.
  - `Setup flow: dashboard shows the continue-setup callout until setup is completed`
    - 미완료면 `.setup-callout`이 있고 그 안에 "설정 이어서 하기" 버튼이 있다. 완료면 없다.
  - `Settings view: records view groups panels in four numbered sections`
    - `recordsView` 뒤 `id`가 `settings-account`, `settings-data`, `settings-ai`, `settings-records`인 묶음이 이 순서로 있고, "비밀번호 변경·모든 세션 종료"는 01 안, "AI 연결·운영 상태"는 03 안에 있다. 화면 글자에 `store=false`가 없다.
  - `Form fields: checkbox comes before its label text`
    - `field(parent,'동의','agree','','checkbox')`의 `label`에 `check-field`가 있고 첫 자식이 `input`이다.
- 기존 시험:
  - `node --test tests/test_essay_browser.js` 전체
  - `node tests/test_firebase_cloud_ui.js` (operations·AI 설정 시험이 `operationsView(mount)`를 부른다)
  - `node --test tests/test_email_verification_ui.js`
  - Python: `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p "<파일명>.py"`로 `test_build_patch_anchors.py`, `test_design_tokens.py`, `test_branch_web_ui_release.py`
  - `node tests/run_browser_35.js`: Playwright가 없어 실행이 안 되면 고치지 말고 보고한다.
- 화면 사진: `node tests/capture_ui_screens_edge.cjs --card UI-PLT-07 --screens teacher-setup,teacher-records,teacher-dashboard,teacher-assignments`
  - `teacher-dashboard`는 안내 띠가 보이도록 설정 미완료 상태로 찍는다. 캡처 스크립트의 합성 설정 값을 바꿔야 하면 바꾸고 보고한다.
  - `teacher-assignments`는 "새 과제 배포"를 펼친 상태에서 "마감 후 제출 허용" 체크박스가 보이게 한 장 더 찍어도 된다.

## 완료 확인
- [ ] 시험 통과(실패는 원인과 함께 보고)
- [ ] `docs/ui-screens/UI-PLT-07/`에 화면별 `<light|dark>-<1280|390>` 사진
- [ ] 390px에서 페이지 가로 스크롤 없음
- [ ] 자료·운영 설정 화면에 `store=false`, "학습 분석·첨부·문구 관리가 추가되었습니다" 글자 없음
- [ ] 체크박스가 글자 왼쪽에 있음(설정 마법사, 자료·운영 설정, 과제 배포)
- [ ] 대시보드 칠한 버튼 수가 UI-PLT-05 사진과 같음(안내 띠 버튼은 보조)
- [ ] `.mece/cells/UI-PLT-07/REPORT.md`, 커밋 1개
