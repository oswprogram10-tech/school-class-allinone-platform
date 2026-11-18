# 문항·자료 만들기 화면 개선 계획 (AUTH-UI)

기준일: 2026-11-17. 근거: 운영 사이트 교사 화면 스크린샷 18장(`tmp/screens-3-authoring-20261117/`, 커밋 안 함)과 아래 코드 위치.

대상 화면: 수업 자료 → 문제은행·출제, 교육과정 자료, 수업 템플릿·AI 약속(문제 공유 부분), 마켓플레이스의 문항 공유 진입.

## 1. 문제와 원인

| # | 화면에서 보인 문제 | 원인 위치 |
|---|---|---|
| 1 | 문제은행에 들어가면 '새 문제' 입력 칸이 항상 펼쳐져 화면이 약 3,100px | `학생용_프로그램/essay.js` `problemView()` 끝의 `editor()` 호출(3222행) |
| 2 | 문항 유형을 거의 맨 아래에서 고름 | `editor()` 입력 순서(2891~2901행): 제목·학년·교과·단원·내용·모범답안·힌트·메모·글자수·평가방식 다음에 유형 |
| 3 | 학년·교과·단원이 자유 입력이라 분류가 섞임 | 2891행 `'text'` 입력, 2873행 필터도 자유 입력. AI 창 3248~3249행도 같음 |
| 4 | 평가 기준 아래 버튼이 많고 맨 아래 버튼 6개가 한 줄 | 3131~3138행(템플릿·단계별 예시·템플릿 저장), 3210~3212행 |
| 5 | 새 문제에는 첨부를 못 함 | `essay-extra.js` `attachmentEditor()` 22행: id가 없으면 안내만 |
| 6 | AI 창이 화면 맨 아래에 붙어 열리고 화면이 아래로 뜀 | `openAIAuthoringModal()` 3560행 `root.append(backdrop, dialog)`. 창이 배경(가운데 정렬 상자) 안이 아니라 형제로 붙음. 같은 파일 980행 자격 창은 `backdrop.append(dialog)`로 정상 |
| 7 | AI 창 제목·버튼에 개발 표기 "(4A)"와 🤖 | 3221, 3236행 |
| 8 | 교육과정 자료가 없으면 AI 문항 만들기를 쓸 수 없음 | 서버 `cloud/ai_authoring.py` 308행: 성취기준 0개면 `STANDARDS_REQUIRED` |
| 9 | 교육과정 자료를 교사가 JSON 파일로 직접 만들어 올려야 함. 자료가 없어도 검색 칸이 그대로 보임 | `essay-curriculum.js` `curriculumView()`. 공식 자료 기본 탑재는 A05에서 출처·이용 허락·검수 권한 문제로 보류(`.mece/cells/A05-CURRICULUM-GOVERNANCE-20261025/TASK.md`) |
| 10 | '보관된 문제·이전 버전'이 페이지 맨 아래에 붙고, 누를 때마다 같은 카드가 하나씩 더 생김 | 2886행: 매번 `card(parent,'보관된 문제')` 새로 추가 |
| 11 | 문제 내보내기·QTI·패키지 가져오기·교사 자료실 게시가 '수업 템플릿·AI 약속' 안에 있음. 패키지 JSON 붙여넣기 칸이 그대로 보임 | 온라인판 `cloud/site/cloud-learning-ui.js` 562~700행대. 교사판(LAN)은 `essay-stage2.js` 658행 |
| 12 | 마켓플레이스 '문항 공유 화면 열기'가 위 템플릿 화면으로 이동 | `?marketplace-share=problem` 처리(`cloud-learning-ui.js` 596행) |
| 13 | 탭 제목이 "생각쑥쑥 3.1 · Stable 1.0" | `교사용_프로그램/essay.html`, `학생용_프로그램/essay.html` 6행 |

## 2. 결정 (2026-11-17 사용자)

- D1 = **가) 성취기준 필수 유지.** 서버 `ai_authoring.py`는 바꾸지 않는다.
- D2 = **가) 교사가 직접 올림.** 화면만 쉽게 만든다.
- D3 = **기본안.** 문제은행 화면은 두 판이 함께 바뀌고, 공유·내보내기 이동은 온라인판만.

아래는 결정 전에 적은 선택지다(기록용).

- **D1. AI 문항 만들기에 성취기준이 꼭 있어야 하나?**
  - 가) 지금처럼 필수. 대신 창 맨 위에서 "교육과정 자료가 없어 지금은 쓸 수 없음"을 먼저 알리고 등록 화면으로 가는 단추를 둔다. 서버 변경 없음.
  - 나) 선택으로 바꾼다. 성취기준 없이 학년·교과·단원·지시문만으로도 초안을 만들고, 결과에 "성취기준 미연결"로 표시한다. 서버 `ai_authoring.py`와 시험 수정이 필요하다.
- **D2. 교육과정 자료를 어떻게 채우나?**
  - 가) 지금처럼 교사가 직접 올린다. 화면만 쉽게 만든다(예시 파일, 빈 상태 안내).
  - 나) 운영자가 2022 개정 성취기준 공용 자료를 한 번 준비해 모든 교사가 쓰게 한다. A05에서 막힌 출처·이용 허락·검수 책임을 먼저 정해야 하는 별도 작업이라, 이번 계획에는 넣지 않고 따로 조사 카드로 뺀다.
- **D3. 교사 PC판(LAN)도 같이 바꾸나?** 문제은행 화면(`essay.js`)은 두 판이 같이 쓰므로 함께 바뀐다. 공유·내보내기 이동(카드 C)은 온라인판만 하고, LAN의 `essay-stage2.js` 패키지 칸은 그대로 두는 것을 기본안으로 한다.

## 3. 작업 카드

파일 범위가 겹치지 않게 나눴다. A와 B는 같은 `essay.js`를 건드리므로 **A → B 순서**로 한다. C, D는 A와 동시에 해도 된다.

### 카드 A — 문제은행 화면 정리 (`essay.js` `problemView()`·`editor()`, `essay-extra.js` `attachmentEditor()`, `essay.css`)
1. **목록 먼저:** 들어가면 목록과 검색만 보인다. 목록 위에 주 단추 '새 문제 만들기'. 새 문제나 '수정'을 누르면 편집 칸이 열리고 그 위치로 스크롤한다. '닫기'로 접는다.
2. **입력 순서:** ① 기본 정보(제목, 학년, 교과, 단원) → ② 문항 유형과 배점 → ③ 문제 내용 → ④ 유형별 정답 설정 → ⑤ 모범 답안·힌트·교사 메모(접힘) → ⑥ 평가 기준 → ⑦ 첨부 → 저장 줄. 글자 수 제한과 평가 방식은 '더 많은 설정' 접힘에 둔다.
3. **학년·교과 고르기:** 학년은 초1~고3 선택 목록, 교과는 기본 교과 목록에 '직접 입력'을 더한다. 저장 값은 지금과 같은 글자이므로 서버·기존 자료 변경은 없다. 기존 값이 목록에 없으면 '직접 입력'에 그대로 보여 준다. 위쪽 필터도 같은 목록과 저장된 값으로 고르게 한다. 단원은 자유 입력으로 둔다.
4. **평가 기준 도구 정리:** 템플릿 적용·단계별 예시·템플릿으로 저장을 '기준 불러오기·저장' 접힘 하나로 묶는다. '평가 항목 추가'는 평가 기준 목록 바로 아래로 옮긴다.
5. **저장 줄:** 주 단추 '문제 저장' 하나. 보조로 '저장 후 과제 내기'. '임시 저장', '미리보기', '새 문제로 복제'는 '더보기'에 넣는다. 화면 아래에 붙는 저장 줄은 이번에 하지 않는다.
6. **새 문제 첨부:** 새 문제에서도 파일을 고를 수 있게 하고, 처음 저장할 때 문제가 만들어진 뒤 이어서 올린다(온라인 `save_problem`은 새 `id`를 돌려준다. LAN 응답도 확인해 보고하고, id가 없으면 저장 뒤 그 문제를 다시 열어 첨부를 이어 가게 한다).
7. **보관된 문제:** 목록 카드 안의 접힘으로 열고, 다시 눌러도 카드가 늘지 않게 한다.

### 카드 B — AI 문항 만들기 창 (`essay.js` `openAIAuthoringModal()`, `essay.css`) — 카드 A 다음
1. 창을 배경 안에 넣어 화면 가운데에 띄운다(980행 방식). 바깥 클릭·Esc로 닫고, 닫으면 원래 단추로 초점을 돌린다. 창 안에서만 스크롤한다.
2. 이름을 'AI로 문항 초안 만들기'로 바꾸고 "(4A)"와 이모지를 뺀다(단추와 제목 모두).
3. 학년군·교과를 카드 A와 같은 선택 목록으로 하고, 편집 중인 문제의 값으로 미리 채운다.
4. D1 결과에 따라
   - 가) 교육과정 자료가 없으면 창 맨 위에 안내와 '교육과정 자료 등록하기' 단추를 두고, 만들기 단추를 끈다.
   - 나) 서버 성취기준 필수 검사를 풀고, 성취기준 칸을 '선택'으로 표시한다.

### 카드 C — 문제 공유·내보내기를 문제은행으로 옮기기 (`cloud/site/cloud-learning-ui.js`, `essay.js` 메뉴 설명 한 줄)
1. 패키지 내보내기, QTI 내보내기, 패키지 가져오기, 교사 자료실 게시·공유 중 목록을 '수업 템플릿·AI 약속'에서 빼서 문제은행 화면 아래 '공유·내보내기' 접힘으로 옮긴다. 연결 방식: `cloud-learning-ui.js`가 함수를 내놓고 `problemView()`가 있으면 부른다(`learningEditor`와 같은 방식). 이 연결 한 줄만 `essay.js`에 넣는다(카드 A 범위와 겹치므로 A가 끝난 뒤 넣거나 A에 포함).
2. 패키지 가져오기는 파일 선택이 기본이고, JSON 붙여넣기는 접힘 '직접 붙여넣기'로 둔다.
3. 마켓플레이스 `?marketplace-share=problem`은 문제은행으로 열고 공유 부분을 펼친 뒤 그 위치로 스크롤한다.
4. 메뉴 설명 '수업 흐름 템플릿, 학급 AI 약속, 문제 공유'에서 '문제 공유'를 빼고, 문제은행 설명에 '공유·내보내기'를 넣는다.

### 카드 D — 교육과정 자료 화면 빈 상태 (`essay-curriculum.js`)
1. 등록한 자료가 없으면 성취기준 검색 카드를 숨기고, 안내 한 덩어리와 '파일 올리기'만 보여 준다.
2. 파일 형식 예시(성취기준 2~3개짜리 JSON)를 내려받는 단추를 둔다. 예시에는 '예시용, 공식 자료 아님'을 적는다.
3. 교사 책임 안내 문구와 저장 전 확인 두 개는 A05 결정이므로 그대로 둔다.

### 카드 E — 작은 수정 (`교사용_프로그램/essay.html`, `학생용_프로그램/essay.html`)
- 탭 제목을 현재 제품 이름(`서버/app_version.py`의 표시명)과 맞춘다. 다른 카드와 함께 넣어도 된다.

## 4. 이번에 하지 않는 것
- 공식 교육과정 공용 자료 탑재(D2-나). 따로 조사 카드로 다룬다.
- 미리보기를 학생 화면 그대로 보여 주는 기능(지금은 알림 글로만 보여 줌). 필요하면 다음 묶음.
- 문제은행 화면 위의 학급 선택 상자. AI 초안 이력이 학급에 연결되므로 그대로 둔다.
- 서버 저장 구조·DB 변경(D1-나를 고르면 `ai_authoring.py`만 바뀜).

## 5. 진행과 확인
- 방식 A: Opus가 카드별 구현 결정을 채우고 소넷(card-implementer)이 작업 폴더·브랜치에서 구현, 끝나면 검수.
- 카드마다: 관련 시험(`tests/test_essay_browser.js`, `tests/test_firebase_cloud_ui.js`, 문항·교육과정 브라우저 시험)과 R07·F05 UI 계약 시험을 돌린다. 문제은행 화면을 바꾸면 `tests/run_browser_35.js`의 교사 흐름도 확인한다.
- 화면 확인: 1280px·390px에서 전후 스크린샷을 찍어 이번 18장과 비교한다.
- 배포 전 전체 로컬 CI 1회. 운영 반영(Hosting 게시)은 사용자가 실행한다.

## 6. 구현 결정 (Opus, 2026-11-17)

공통 규칙
- 한국어 소스는 PowerShell `Get-Content/Set-Content`로 다시 쓰지 않는다(A05 사고). 편집 도구만 쓴다.
- 커밋 작성자: `252700324+oswprogram10-tech@users.noreply.github.com`. 푸시·병합·브랜치 전환 금지.
- 이번에 손대는 화면 문구에 이모지나 개발 표기("(4A)", "(A04)" 같은 단계 번호)를 새로 넣지 않는다.
- 단추 도우미: `button(label, action, secondary)` — 한 덩어리에 주 단추(`secondary=false`)는 하나만. 접힘은 `foldCard(parent,title,open)`(반환값은 `<details>`) 또는 `el('details')`.
- 화면 폭: 1280px와 390px에서 가로 스크롤 없이, 단추 줄은 줄바꿈 허용.
- 수정 후 `graphify update .`를 실행하고 그래프 변경도 커밋한다.

### 카드 A 구현 결정 — 브랜치 `task/AUTH-UI-A-sonnet`
파일: `학생용_프로그램/essay.js`(`problemView`, `editor`, 1149행 근처 시작 화면 선택, 메뉴 설명 235~237행), `학생용_프로그램/essay-extra.js`(`attachmentEditor`), `학생용_프로그램/essay.css`, 시험 `tests/test_essay_browser.js`(문제은행 시험들), `tests/run_browser_35.js`(256~261행 근처), `tests/run_curriculum_browser.js`(37~64행 근처의 문제은행 부분만).
1. 상수 두 개를 `essay.js` 위쪽 공용 자리에 둔다(카드 B도 씀).
   - `GRADE_OPTIONS`: 값 `'1'`~`'12'`, 표시 `초1`~`초6`, `중1`~`중3`, `고1`~`고3`. 저장 값은 지금처럼 숫자 글자.
   - `SUBJECT_OPTIONS`: 국어, 수학, 사회, 과학, 영어, 도덕, 실과, 체육, 음악, 미술, 바른 생활, 슬기로운 생활, 즐거운 생활, 역사, 기술·가정, 정보, 한문, 한국사, 통합사회, 통합과학.
2. 목록 먼저: `problemView`는 목록 카드(검색·필터·목록·임시저장 불러오기·AI 단추·보관된 문제 접힘)와 숨긴 편집 카드를 그린다. 목록 카드 머리에 주 단추 `새 문제 만들기`. 맨 끝의 `editor()` 자동 호출을 없앤다. `editor(p)`가 불리면 편집 카드를 보이고 `scrollIntoView({block:'start'})`. 편집 카드 맨 위의 `닫기`(보조)로 다시 숨긴다. 편집 칸 제목은 `새 문제`/`문제 수정 (배포 기록 유지)` 그대로.
3. 입력 순서와 묶음
   - 기본 정보: 제목 / 학년(select: 빈 값 `선택 안 함` + `GRADE_OPTIONS`. 기존 값이 목록에 없으면 그 값을 option으로 추가해 선택) / 교과(text input + `<datalist>` `SUBJECT_OPTIONS`, `list` 속성 연결) / 단원(text).
   - 문항 유형(select, 기존 값 그대로)과 유형별 설정 상자(`qtypeBox`, 배점 포함).
   - 문제 내용.
   - `<details>` '답안·힌트·메모': 모범 답안, 학생용 힌트, 학생에게 힌트 공개, 교사용 메모.
   - `<details>` '더 많은 설정': 글자 수 제한, 평가 방식.
   - 학습 연결(`learningEditor`)과 평가 기준(지금 위치 관계 유지). '평가 항목 추가'는 평가 기준 목록 바로 아래.
   - `<details>` '기준 불러오기·저장': 평가 기준 템플릿 select+적용, 단계별 예시 select+적용(학습 연결 있을 때만), 템플릿 이름+저장.
   - 첨부.
   - 저장 줄: `문제 저장`(주), `저장 후 과제 내기`(보조, 기존 '저장 후 배포'와 같은 동작), `<details>` '더보기' 안에 `임시 저장`, `미리보기`, `새 문제로 복제`. 단추 이름은 이 글자 그대로(시험이 이름으로 찾음).
   - `name` 속성(`title`,`grade`,`subject`,`unit`,`body`,`model_answer`,`hint`,`teacher_memo`,`show_hint`,`char_limit`,`evaluation_mode`,`question_type`)과 `document()`가 만드는 저장 데이터 모양은 바꾸지 않는다.
4. 필터: 학년 분류는 select(전체 + 목록에 있는 학년 값), 교과 분류는 select(전체 + 목록에 있는 교과 값), 단원 분류와 검색은 text 그대로. 비교 방식(학년은 같음, 교과·단원은 포함)은 유지.
5. 보관된 문제: 목록 카드 안 `<details>` '보관된 문제·이전 버전'. 처음 펼칠 때 한 번만 `archived-problems`를 불러 그 안에 그린다. 다시 눌러도 카드가 늘지 않는다.
6. 새 문제 첨부: `attachmentEditor(parent, problem)`는 id가 없으면 파일 선택(최대 5개, 각 2MB, 형식 동일)을 받아 대기 목록으로 보여 주고, 대기 파일을 꺼낼 수 있는 값을 돌려준다. `save()`는 새 문제 저장 응답에 `id`가 있으면 대기 파일을 `attachment-add`로 차례로 올린 뒤 알린다. 온라인 `save_problem`은 `{...,id}`를 돌려준다. LAN(`서버/`) 응답에 id가 없으면 LAN에서는 대기 파일 기능을 끄고 지금 안내를 보이며, 그 사실을 보고한다. 올리기가 실패하면 문제는 저장된 채로 두고 오류를 보여 준다.
7. 시작 화면: 1149행의 `marketplace-share=problem` 조건을 `typeof problemShareSections==='function'`일 때 `currentView='problems'`로 바꾼다. `problemView` 끝에서 `if(typeof problemShareSections==='function') await problemShareSections(parent);`를 부른다(온라인 카드 C가 정의).
8. 메뉴 설명: `templates` → '수업 흐름 템플릿, 학급 AI 약속', `problems` → '문항·평가 기준 관리, 공유·내보내기'.
9. AI 단추는 이 카드에서 이름·동작을 바꾸지 않는다(카드 B). 다만 `openAIAuthoringModal(parent, editor, current)`로 세 번째 인자 `current = () => ({grade, subject})`(편집 칸이 열려 있으면 그 값, 아니면 빈 값)를 넘긴다. 받는 쪽은 아직 무시해도 된다.
10. 시험: 위 시험 파일들을 새 흐름에 맞춘다(먼저 `새 문제 만들기` 또는 `수정`, Playwright는 `임시 저장` 전에 '더보기' 펼치기). 새 시험: 처음엔 편집 칸이 숨겨짐, 보관된 문제를 두 번 펼쳐도 카드 1개, 기존 비표준 학년 값 보존, 새 문제의 대기 첨부가 저장 후 `attachment-add`로 올라감.
11. 실행: `node --test tests/test_essay_browser.js tests/test_firebase_cloud_ui.js`, `python -B -m unittest tests.test_essay_workflow -v`. Playwright가 있으면 `node tests/run_curriculum_browser.js`, `node tests/run_browser_35.js`(없으면 실행 못 했다고 보고).

### 카드 C 구현 결정 — 브랜치 `task/AUTH-UI-C-sonnet`
파일: `cloud/site/cloud-learning-ui.js`, `tests/test_firebase_cloud_ui.js`만. (`essay.js` 연결은 카드 A가 한다.)
1. `lessonTemplatesView` 안의 '문제 공유 패키지'(내보내기·QTI·패키지 가져오기)와 '교사 문제 자료실 (온라인 공유)'(게시 폼·공유 중 목록·가져오기·철회) 부분을 새 함수 `problemShareSections(parent)`로 옮긴다. `lessonTemplatesView`에는 템플릿과 학급 AI 약속만 남는다. `essay.js`에서 `typeof problemShareSections==='function'`으로 보이도록, `lessonTemplatesView`가 바깥에서 보이는 것과 같은 방식으로 내놓는다(시험 harness에서도 `h.run('problemShareSections(mount)')`가 되게).
2. `problemShareSections`는 `foldCard(parent,'공유·내보내기')` 하나를 만들고 그 안에 두 덩어리를 둔다: '파일로 내보내기·가져오기'(패키지 다운로드, QTI, 가져오기), '교사 자료실 공유'(게시 폼, 공유 중 목록).
3. 패키지 가져오기: 파일 선택 `name=pkgFile`(accept `.json,application/json`, 1MB 넘으면 오류) → 읽은 글자를 `pkgJson` 칸에 넣고 '패키지 무결성 검증 및 미리보기'와 같은 처리를 한다. `pkgJson` 칸은 `<details>` '직접 붙여넣기' 안으로 옮긴다. 기존 필드 이름(`pkgJson`,`impReview`,`exportProblemSelect`,`share*`,`problemShareSearch`,`sharedProblemReview`)과 단추 이름은 유지.
4. `?marketplace-share=problem`: 접힘을 열고, 교사 자료실 공유 덩어리로 스크롤하고 `highlight-target`을 붙이고, 주소에서 매개변수를 뺀다(지금 596행 처리를 옮김).
5. 게시·철회·가져오기 뒤 `render('templates')` → `render('problems')`.
6. 시험: 기존 'templates…' 시험을 템플릿 부분(`lessonTemplatesView`)과 공유 부분(`problemShareSections`)으로 나눈다. `lessonTemplatesView` 결과에 '문제 공유 패키지'·'교사 문제 자료실'이 없다는 확인과 `pkgFile` 가져오기 시험을 더한다.
7. 실행: `node --test tests/test_firebase_cloud_ui.js`. LAN `essay-stage2.js`는 건드리지 않는다.

### 카드 D(+E) 구현 결정 — 브랜치 `task/AUTH-UI-D-sonnet`
파일: `학생용_프로그램/essay-curriculum.js`(`curriculumView`만, `learningEditor`는 건드리지 않음), `tests/run_curriculum_browser.js`(25행 근처), `tests/test_essay_browser.js`(교육과정 시험 부분만), 새 Python 시험 1개, `교사용_프로그램/essay.html`·`학생용_프로그램/essay.html`의 `<title>`.
1. `curriculumView`는 `api('curriculum')`를 먼저 부른다. 개정판(사용 중·보관 모두)이 하나도 없으면 안내 카드(설명, 교사 책임 안내, 교육부 원문 링크, `예시 파일 받기`(보조), 파일 선택, `파일 미리보기`)만 그리고 '가져온 개정판'·'성취기준 검색' 카드는 만들지 않는다. 있으면 지금과 같다.
2. 예시 파일: `essay-curriculum.js`에 `/*CURRICULUM_EXAMPLE_START*/ ... /*CURRICULUM_EXAMPLE_END*/` 사이 JSON 객체 상수. 성취기준 2~3개, 제목에 '예시 파일 · 공식 자료 아님', 코드는 `[예시01]` 형식, 본문은 형식을 설명하는 문장. `예시 파일 받기`는 Blob으로 `curriculum-example.json`을 내려받게 한다. 형식은 `cloud/curriculum_data.py` `curriculum_package()`와 `서버/essay_curriculum.py`의 검사를 읽고 둘 다 통과하게 만든다.
3. 새 Python 시험 `tests/test_curriculum_example.py`: JS 파일에서 표식 사이 JSON을 꺼내 두 검사기를 통과하는지 확인.
4. 교사 책임 안내와 저장 전 확인 두 개(A05 결정)는 그대로.
5. `run_curriculum_browser.js` 25행: 처음 기다리는 대상을 '성취기준 검색' 대신 '교육과정 자료' 제목으로 바꾸고, 가져온 뒤 검색 카드가 나타나는지 한 줄 확인.
6. 카드 E: 두 `essay.html`의 `<title>`을 `생각쑥쑥 · 교사 배움터`, `생각쑥쑥 · 학생 배움터`로(버전 표기 제거). 제목 글자를 검사하는 곳이 있으면 함께 맞춘다.
7. 실행: `node --test tests/test_essay_browser.js`, `python -B -m unittest tests.test_curriculum_example -v`, Playwright가 있으면 `node tests/run_curriculum_browser.js`.

### 카드 B 구현 결정 — 카드 A 검수 뒤, A 브랜치에서 `task/AUTH-UI-B-sonnet`
파일: `학생용_프로그램/essay.js`(`openAIAuthoringModal`과 AI 단추 이름), `essay.css`, `tests/test_essay_browser.js`(AI 시험).
1. 배치: 980행 자격 창처럼 `backdrop.append(dialog); root.append(backdrop); document.body.classList.add('credential-modal-open')`, 닫을 때 클래스 제거. 배경 클릭은 `event.target===backdrop`일 때만 닫기. Esc 닫기, Tab 초점 가두기(980행 방식), 닫으면 원래 단추로 초점. 창 너비는 지금처럼 최대 850px, 높이 90vh 안에서 창 안만 스크롤.
2. 이름: 단추·제목 `AI로 문항 초안 만들기`. 창 안 이모지(🤖🔍📋🔄) 제거. 단계 문구('1단계: …', '2단계: …')는 유지.
3. 학년군·교과: 학년군은 text + datalist(`초등 1~2학년`, `초등 3~4학년`, `초등 5~6학년`, `중학교 1~3학년`, `고등학교`), 교과는 text + datalist `SUBJECT_OPTIONS`. 열 때 `current()`의 학년(1~2/3~4/5~6/7~9/10~12 → 위 학년군)과 교과로 미리 채우고, 값이 없으면 지금 기본값.
4. 교육과정 자료 없음: 열 때 `api('curriculum')`로 개정판을 확인한다. 사용 중 개정판이 없으면 창 맨 위에 경고 상자 '교육과정 자료가 없어 지금은 문항 초안을 만들 수 없습니다. 먼저 성취기준이 담긴 교육과정 자료를 등록해 주세요.'와 주 단추 `교육과정 자료 등록하러 가기`(창 닫고 `render('curriculum')`). 성취기준 검색 단추와 1·2단계 단추는 `disabled`. 이전 이력 영역은 그대로 보인다.
5. 서버는 바꾸지 않는다(D1=가).
6. 시험: 기존 AI 시험의 단추 이름 갱신, 새 시험 3개(창이 배경 안에 있음, 자료 없으면 단추 꺼짐+등록 단추, 편집 중 값으로 미리 채움).
