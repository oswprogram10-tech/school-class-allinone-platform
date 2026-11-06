# UI-PLT-07 결과 보고

## 요약

- 설정을 한 번도 저장하지 않은 교사만 설정 마법사로 보내고, 임시 저장한 교사는 다음 로그인부터 대시보드로 들어오게 했다.
- 대시보드 맨 위에 설정을 이어서 할 수 있는 안내 띠(`section.setup-callout`)를 넣었다. 버튼은 보조 버튼 하나뿐이라 대시보드의 칠한 기본 버튼 수는 그대로다.
- "자료·운영 설정" 화면을 01 계정·보안, 02 자료 내보내기, 03 AI·개인정보, 04 기록·백업 네 묶음으로 나눴다. 온라인 "내 이메일 인증" 카드는 제목으로 찾아 01 맨 앞으로 옮긴다.
- AI 운영 상태의 `store=false` 같은 서버 경고를 교사용 고정 문장으로 바꾸고, 모델 줄을 "사용할 모델 · …"로 정리했다. 변경 안내 문구도 지웠다.
- 설정 마법사에 4단계 표시(`ol.setup-steps`)를 넣고, 기존 `role=status` 진행 글자는 화면에서만 숨겨 계속 갱신한다.
- `field()`가 만드는 체크박스를 글자 왼쪽에 두고 `label.check-field`로 묶었다(앱 전체).
- 작업 위치: `D:/ThinkGrow-Work/thinkgrow-platform-UI-PLT-07-opencode`
- 브랜치: `task/UI-PLT-07-opencode` (갈라진 기준: `codex/app-converter-release-20261104`, HEAD `679dce3c`)
- 단일 커밋으로 기록했다. `main` 병합·푸시는 하지 않았다.

## 바뀐 파일

| 파일 | 내용 |
|---|---|
| `학생용_프로그램/essay.js` | `start()`의 마법사 진입 조건, `field()` 체크박스 순서, `render()`의 `teacher-work-view` toggle에 `records`·`setup` 추가, `dashboard()` 안내 띠, `recordsView()` 네 묶음·이메일 카드 이동 |
| `학생용_프로그램/essay-extra.js` | `operationsView(parent, groups)`로 묶음 host 지원, AI 고정 문장·모델 `span`, 변경 이력 `foldCard`, 정책·요청·백업·문구 카드 host 배치 |
| `학생용_프로그램/essay-setup.js` | `ol.setup-steps` 4단계 표시, `setup-progress-text` 숨김 진행 글자, 오른쪽 정렬 `setup-controls`, 임시 저장 알림 문구 |
| `학생용_프로그램/essay.css` | `label.check-field` 공통 규칙, 끝에 `/* UI-PLT-07 setup flow, grouped records and setup wizard */` 블록(안내 띠·바로가기 알약·묶음 머리·단계 표시·390px 규칙) |
| `tests/test_essay_browser.js` | 새 시험 5개, 체크박스 시험에 글자 순서 확인 추가 |
| `tests/capture_ui_screens_edge.cjs` | 체크박스 확인용 `teacher-setup-checks`·`teacher-assignments-form` 화면 추가 |
| `scripts/firebase_prepare.py` | 바뀐 임시 저장 알림 문구에 맞춰 build patch anchor 갱신 |
| `docs/ui-screens/UI-PLT-07/*.png` | 화면 6개 × 밝게/어둡게 × 1280/390 = 24장 |
| `.mece/cells/UI-PLT-07/REPORT.md` | 이 보고서 |

## 구현 결정 대응

1. **설정 마법사 자동 이동** — `start()`는 `if(!teacherSetup.completed && !teacherSetup.revision) currentView='setup';`로 바꿨다. `revision`이 1 이상이면(임시 저장 포함) 대시보드로 들어온다. `onboardingView`의 임시 저장 알림은 "대시보드의 '설정 이어서 하기'에서 이어서 설정할 수 있습니다."로 바꿨다.
2. **대시보드 안내 띠** — `dashboard()`가 첫 패널을 그리기 전에 `setup.completed!==true`일 때만 `section.setup-callout`을 넣는다. 제목·문장은 카드 그대로이고, `button('설정 이어서 하기',()=>render('setup'),true)` 보조 버튼 하나만 둔다. 닫기 버튼은 없다. 모양은 1px `--bp-ink` 테두리, 왼쪽 4px `--tg-warning` 띠, 그림자 없음이며 선택자는 `body.dashboard-view #workspace .setup-callout`이다. 기존 "운영 준비" 패널은 그대로다.
3. **두 설정 화면 작업 화면 스타일** — `render()` toggle 목록에 `records`, `setup`을 더했다. 새 CSS는 `body.teacher-work-view #workspace …` 아래와 `body.dashboard-view #workspace .setup-callout`에만 있다.
4. **자료·운영 설정 네 묶음** — 맨 위 `card(parent,'자료·운영 설정')`에 `p.muted` 안내, `nav.settings-jump` 링크 4개, "내 운영 설정 열기" 보조 버튼을 두었다. 그 아래 `01`~`04` 묶음을 순서대로 만들고 각 `section.id`를 `settings-account`, `settings-data`, `settings-ai`, `settings-records`로 주었다. 비밀번호·복구 코드·모든 세션 종료는 01, CSV·자료 이관·문구 템플릿은 02, AI 상태·정책·개인정보 요청은 03, 변경 이력(`foldCard`, 닫힘)·백업은 04에 넣었다. 기존 변경 안내 문장은 지웠다. 이메일 인증 카드는 `recordsView` 끝에서 `h2` 글자로 찾아 01 맨 앞으로 옮긴다(없으면 아무것도 하지 않음).
5. **`operationsView(parent, groups)`** — `groups={data,ai,records}`가 있으면 각 host에, 없으면 기존처럼 모두 `parent`에 붙인다. `node tests/test_firebase_cloud_ui.js`가 부르는 `operationsView(mount)` 동작은 그대로다.
6. **개발용 표기** — `settings.warning` 대신 "AI 제공자에게 보낸 답안은 제공자 쪽에 일정 기간 보관될 수 있습니다. 학교의 외부 전송 승인과 계약 조건을 먼저 확인해 주세요."를 보여 준다. 모델은 "사용할 모델 · {모델}"이고 값이 없으면 "아직 정하지 않음"이며 `span.settings-model-name`에 `--tg-mono`를 준다. `ai-settings` 오류 표시 동작은 바꾸지 않았다.
7. **체크박스 위치** — `field()`가 `type==='checkbox'`이면 `label.check-field`를 만들고 `[input, textNode(label)]` 순서로 넣는다. 다른 입력 종류는 기존 `label` 구조 그대로다. 반환값과 `name`은 같다. CSS는 공통 규칙 근처에 `label.check-field` flex/gap과 `input[type=checkbox]` 20px·margin 0 규칙을 두었다.
8. **설정 마법사 모양** — `ol.setup-steps`에 "기기·학교망", "로그인 목표", "개인정보", "AI 계정"을 두고 현재 단계에 `is-current`·`aria-current="step"`, 지난 단계에 `is-done`을 준다. `role=status` 진행 글자는 `setup-progress-text`로 시각적으로만 숨기고 글자는 계속 갱신한다. 버튼 줄은 오른쪽 정렬이며 390px에서 한 열이 된다. 단계 안의 긴 안내 문단은 줄이지 않았다. 단계 표시는 390px에서 번호만 보이고 현재 단계 이름만 보인다.

## 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --check` (`essay.js`, `essay-extra.js`, `essay-setup.js`, `test_essay_browser.js`, `capture_ui_screens_edge.cjs`) | 모두 exit 0 |
| `node --test tests/test_essay_browser.js` | **46 tests, 46 pass, 0 fail** |
| `node tests/test_firebase_cloud_ui.js` | exit 0 (`passed: true`, `firebaseEmulatorsStarted: 0`, `networkRequests: 0`, `physicalDevicesTested: 0`) |
| `node --test tests/test_email_verification_ui.js` | **8 tests, 8 pass, 0 fail** |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p test_build_patch_anchors.py` | **3 tests OK** |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p test_design_tokens.py` | **6 tests OK** |
| `$env:PYTHONPATH='.'; python -m unittest discover -s tests -p test_branch_web_ui_release.py` | **3 tests OK** |
| `node tests/run_browser_35.js` | **실행 불가 — `Error: Cannot find module 'playwright'`** |

`run_browser_35.js`는 카드 지침대로 고치지 않고 보고한다. 이 환경에는 Playwright가 없어 Edge 캡처 대체 경로로 브라우저 확인을 했다.

추가한 시험 5개:

- `Setup flow: saved but unfinished setup does not force the wizard` — `{completed:false, revision:2}`이면 `start()` 뒤 `currentView`가 `setup`이 아니다.
- `Setup flow: never-saved setup still opens the wizard once` — `{completed:false, revision:0}`이면 `currentView`가 `setup`이다.
- `Setup flow: dashboard shows the continue-setup callout until setup is completed` — 미완료면 `.setup-callout`과 "설정 이어서 하기" 버튼이 있고, 완료면 없다.
- `Settings view: records view groups panels in four numbered sections` — 네 `id`가 순서대로 있고 비밀번호 버튼은 01, "AI 연결·운영 상태"는 03에 있으며 `store=false`와 옛 변경 안내가 없다.
- `Form fields: checkbox comes before its label text` — `label.check-field`의 첫 자식이 `input`, 다음 자식이 글자다.

## 화면 사진과 눈검사

`docs/ui-screens/UI-PLT-07/`에 24장을 만들었다.

| 화면 | 파일 |
|---|---|
| 설정 마법사 1단계 | `teacher-setup-{light,dark}-{1280,390}.png` |
| 자료·운영 설정 | `teacher-records-{light,dark}-{1280,390}.png` |
| 대시보드(안내 띠) | `teacher-dashboard-{light,dark}-{1280,390}.png` |
| 과제·제출·채점 | `teacher-assignments-{light,dark}-{1280,390}.png` |
| 설정 마법사 3단계(체크박스 확인) | `teacher-setup-checks-{light,dark}-{1280,390}.png` |
| 펼친 새 과제 배포(체크박스 확인) | `teacher-assignments-form-{light,dark}-{1280,390}.png` |

- 1280 캡처 PNG는 세로 스크롤바 15px 때문에 1265px 폭이고 내용은 1280px 기준이다.
- 390 캡처 12장은 모두 **정확히 390px 폭**이다. `captureBeyondViewport`가 가로로 넓어지지 않았으므로 390px에서 페이지 가로 스크롤이 없다.
- 대시보드: 안내 띠가 첫 패널 앞에 있고 "설정 이어서 하기"는 테두리만 있는 보조 버튼이다. 기존 대시보드의 칠한 버튼 수는 늘지 않았다.
- 자료·운영 설정: 01~04 번호 머리와 알약 바로가기가 보이고, 02 안의 자료 이관 동의 체크박스가 글자 왼쪽에 있다. `store=false`와 "학습 분석·첨부·문구 관리가 추가되었습니다"는 화면에 없다.
- 설정 마법사: 4단계 표시가 한 줄로 보이고 현재 단계만 `--tg-accent` 테두리·굵게다. 390px에서는 번호만 보이고 현재 단계 이름("기기·학교망")만 아래에 붙는다. 3단계 체크박스 2개가 글자 왼쪽에 있다.
- 과제 배포: "새 과제 배포"를 펼쳤을 때 "마감 후 제출 허용" 체크박스가 글자 왼쪽에 있다.
- 어두운 화면에서도 패널 테두리·번호 머리·단계 표시·체크박스가 읽힌다.

## 판단과 편차

- **체크박스 순서 버그를 캡처에서 잡아 고쳤다.** 첫 구현은 `el('label', label)`로 글자를 먼저 넣은 뒤 `input`을 `append`해서, 실제 DOM에서는 글자 뒤에 체크박스가 붙었다. DOM 시험용 하네스는 `textContent`를 자식으로 세지 않아 시험이 통과했지만, 캡처 사진에서 오른쪽에 있는 것을 확인하고 `document.createTextNode(label)`로 `[input, 글자]` 순서를 만들었다. 시험에도 "글자가 두 번째 자식" 확인을 더했다.
- **캡처 스크립트 합성 설정 값은 바꾸지 않았다.** 기존 로그인 흐름이 첫 실행에서 "임시 저장하고 나중에 설정"을 눌러 `revision > 0`·미완료 상태를 만들므로 대시보드 안내 띠가 그대로 보인다. 대신 체크박스 증거를 위해 `teacher-setup-checks`(3단계로 이동)와 `teacher-assignments-form`(배포 양식 펼침) 화면을 추가했다.
- **`scripts/firebase_prepare.py`의 anchor 1줄을 갱신했다.** 임시 저장 알림 문구가 카드대로 바뀌면서 `test_build_patch_anchors.py`가 옛 문장을 찾지 못해 실패했다. 빌드 patch가 조용히 건너뛰지 않게 하는 시험의 취지를 유지하려면 anchor를 새 문장으로 맞춰야 했다.
- **온라인 모드의 cloud 전용 운영 패널은 묶음에 넣지 못했다.** `cloud/site/cloud-ui-scope.js`의 `operationsView(parent)`가 한 인자만 받고 `cloud/site/`는 카드에서 수정 금지다. 로컬 모드의 네 묶음과 달리 온라인 전용 패널은 기존처럼 화면 끝에 붙는다. 이번 카드 범위(로컬 화면·CSS·시험)에서는 그대로 두고 보고한다.

## 건드리지 않은 것

- API 호출, 저장 내용(`payload`), 서버 코드(`서버/`, `cloud/*.py`), 확인 창 문구.
- `cloud/site/` 전체, 게임 관련 파일, 마켓플레이스.
- 시험이 찾는 글자("자료 보관", "선택 학급 보관", "요청 처리 기록", "정책 저장", "학교 정책 확인 필요", "처음 사용하기 · 교사 개인 운영 설정", "내 운영 설정", "임시 저장하고 나중에 설정", "설정 저장 후 시작")와 입력 `name` 속성.
- `onboardingView`가 만드는 첫 `card`가 `parent`의 첫 카드라는 점.
- UI-PLT-05 대시보드 패널·그래프와 UI-PLT-06 작업 화면 규칙(안내 띠 하나만 추가).
- `:root` 토큰, `docs/design/tokens.json`, `docs/design/design-system.md`, `graphify-out/`, `.superdesign/`, 배포·푸시.

## 완료 확인

- [x] 시험 통과(실패는 원인과 함께 보고) — `run_browser_35.js`만 Playwright 부재로 실행 불가
- [x] `docs/ui-screens/UI-PLT-07/`에 화면별 `<light|dark>-<1280|390>` 사진 24장(요청 4화면 16장 + 체크박스 증거 2화면 8장)
- [x] 390px에서 페이지 가로 스크롤 없음(390 캡처 12장 모두 정확히 390px 폭)
- [x] 자료·운영 설정 화면에 `store=false`, "학습 분석·첨부·문구 관리가 추가되었습니다" 글자 없음
- [x] 체크박스가 글자 왼쪽에 있음(설정 마법사 3단계, 자료·운영 설정 02, 과제 배포)
- [x] 대시보드 칠한 버튼 수가 UI-PLT-05 사진과 같음(안내 띠 버튼은 보조)
- [x] `.mece/cells/UI-PLT-07/REPORT.md`, 커밋 1개

## 후속 수정 (온라인 모드 자료·운영 설정 묶음)

- **문제**: 온라인 모드에서 `cloud/site/cloud-ui-scope.js`가 `operationsView`를 `CloudLearningUI.operationsView`로 바꾸면서 `groups`를 넘기지 않았다. 그래서 `recordsView`의 03 AI·개인정보와 04 기록·백업이 비고, 온라인 전용 패널이 화면 끝에 따로 붙었다.
- **수정 1** — `cloud/site/cloud-ui-scope.js`: `operationsView=async function(parent,groups){ ... CloudLearningUI.operationsView(parent,groups) ... }`로 `groups`를 전달한다.
- **수정 2** — `cloud/site/cloud-learning-ui.js`의 `operations(parent, groups)`:
  - `groups`가 있으면 `data`·`ai`·`records` host로 나누고, 맨 앞 '내 학교 확인·개인정보·AI·기기 설정' 버튼은 만들지 않는다. `groups`가 없으면 기존처럼 모두 `parent`에 붙이고 버튼도 만든다.
  - '로컬 학급 자료 이관'·'저장한 문구·평가 기준 템플릿'·'학습·피드백 도구' → `groups.data`
  - 'AI 연결 상태'·'학교 개인정보 안내'·'개인정보 요청 처리' → `groups.ai`
  - '관리·평가 변경 이력 (최근 200건)'·'학급 보관·복원' → `groups.records`
  - 변경 이력은 `foldCard`와 같은 `details`(닫힘)로 접고, 기존처럼 `section()`의 오류 표시를 유지한다. 감사 API 오류는 접힌 패널 안에 표시한다.
  - 'AI 연결 상태'의 `· 모델: …` 표기를 카드 결정 5와 같이 `사용할 모델 · {이름}`으로 바꾸고(없으면 '아직 정하지 않음'), 이름은 `span.settings-model-name`에 `--tg-mono`로 표시한다.
  - 버튼 문구·입력 `name`·API 호출·확인 창은 바꾸지 않았다.
- **수정 3** — `tests/test_firebase_cloud_ui.js`: `operations: cloud panels go into the settings groups` 시험 추가. `operationsView(mount,{data,ai,records})` 뒤 'AI 연결 상태'는 `ai`, '학급 보관·복원'은 `records`, '저장한 문구·평가 기준 템플릿'은 `data`에 있고, `mount`에 직접 붙은 패널이 없으며, 중복 설정 버튼이 없고, 변경 이력 `details.open===false`임을 확인한다. 기존 `operationsView(mount)` 시험은 그대로 통과한다.
- **온라인 화면 캡처**: 추가하지 못했다. 온라인 records 화면은 `dist/firebase/hosting` 빌드와 Firebase Auth/Firestore 에뮬레이터, 로그인된 교사·학급 데이터가 필요하다. 이 작업 환경에는 `run_firebase_preview.js`가 쓰는 Playwright가 없고 에뮬레이터/시드 구성도 실행 중이 아니며, `capture_ui_screens_edge.cjs`는 로컬 SQLite fixture와 로컬 교사 번들만 제공한다. 따라서 `teacher-records-cloud-*.png` 대신 위 묶음 배치 시험으로 검증했다.

### 후속 테스트 결과

| 명령 | 결과 |
|---|---|
| `node --test tests/test_essay_browser.js` | **46 tests, 46 pass, 0 fail** |
| `node tests/test_firebase_cloud_ui.js` | exit 0 (`passed: true`, `firebaseEmulatorsStarted: 0`, `networkRequests: 0`, `physicalDevicesTested: 0`), 새 시험 포함 |
| `node --test tests/test_email_verification_ui.js` | **8 tests, 8 pass, 0 fail** |

추가 커밋 1개로 기록했고, 푸시·main 병합은 하지 않았다.

