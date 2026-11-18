# 운영 버그 수정 계획 (2026-11-18)

2026-11-18 운영 사이트(schoolclassscorecheck.web.app) 화면 분석에서 나온 "지금 깨져 있는 것" 7개를 고친다.
기준 브랜치: `task/AUTH-UI-int` (PR #71, 아직 main 미병합). 세 카드는 파일이 겹치지 않아 동시에 진행한다.

전체 CI는 돌리지 않는다(배포 직전 사용자 요청 때). 카드마다 관련 테스트만 돌린다.
앱은 초등 전용이다. 학년·교과·학년군 선택지는 초1~초6, 초등 교과, 초등 1~2/3~4/5~6학년만 쓴다.

## 원인 요약

| # | 증상 | 원인 | 카드 |
|---|------|------|------|
| 1 | 출결 참고·보호자 연결 화면 제목이 안 보임 | 두 모듈이 카드 배경을 `#fff`로 고정. 교사 앱 CSS(`essay.css` 5858행 근처)는 `#workspace h1~h3`을 `#fff`로 강제 → 흰 바탕에 흰 글씨. 입력칸도 같은 규칙으로 반투명 흰색 | A |
| 2 | 마음 체크인 학급 선택이 모두 "학급" | `cloud-wellbeing-ui.js` `classSelector`가 `{value,label,role}`로 바꾼 행에 `row => row.name` 라벨 함수를 씀 → `name`이 없어 항상 "학급" | A |
| 3 | 영상 질문 활동 "인증 서비스를 사용할 수 없습니다" | `learning_extensions.py` `list_video_activities` 교사 쿼리 `where(owner_id) + order_by(created_at desc)`에 필요한 복합 색인이 운영에 없음(FailedPrecondition, 응답 code 400). `api_server.identity_error`가 IdentityError가 아닌 예외를 모두 "인증 서비스…"로 바꿔 503으로 냄 | B |
| 4 | 적응형 진단 학급·경로 선택칸 없음, 경로 만들 곳 없음 | `el('label', '학급', roomSelect)` — `el`의 세 번째 인자는 속성 객체라 select가 붙지 않음. 같은 실수가 `cloud-ai-tutoring-ui.js`, `cloud-interactive-materials-ui.js`(퀘스트 제작기)에도 있음. 경로 저장 API(`adaptive-path-save`)는 있으나 화면이 없음 | A(다른 모듈), C(적응형) |
| 5 | 백업 실패 `BACKUP_SNAPSHOT_EXPIRED` | 최근 30회 중 5회(10-28, 10-29, 11-04, 11-07, 11-08 UTC 15:00 실행) 모두 `plan` 단계에서 실패. 해당 시각부터 한 시간 동안 `/internal/backup/run-due`가 매 틱 503 → 1시간 뒤 고정 시점 만료로 failed. IdentityError가 아닌 예외가 `_advance_run`과 `run_due`를 그대로 빠져나가 틱 전체가 503이 되고, 로그에 원인이 남지 않음 | B |
| 6 | 학교 개인정보 안내에 항목 이름 없이 값만 | `cloud-learning-ui.js` 190·233행, `essay-extra.js` 753행이 값만 `<p>`로 출력. 이름표는 `essay-setup.js`의 `setupPolicyLabels`에 이미 있음 | A |
| 7 | 교사 화면에 학생용 안내 문구 | `교사용_프로그램/essay.html` 66행 footer가 학생 문구 그대로 | A |

---

## 카드 BUGFIX-A — 화면 버그 묶음 (테마·선택칸·이름표·문구)

**목표**: 1·2·4(적응형 제외)·6·7번을 고친다.

**할 일**
1. 출결 참고(`cloud/site/cloud-attendance-teacher-ui.js`)·보호자 연결(`cloud/site/cloud-guardian-teacher-ui.js`)
   - 카드(section)가 교사 앱 기본 카드 모양을 따르게 한다. 각 section에 기존 클래스와 함께 `card` 클래스를 붙이고, 모듈 CSS의 고정 색(`background:#fff`, `#687985`, `#455762`, 입력칸 `#fff` 배경 등)을 테마 토큰(`var(--surface)`, `var(--ink)`, `var(--muted)`, `var(--line)`)으로 바꾸거나 지운다. 고대비 테마(`theme-high-contrast`)에서도 읽혀야 한다.
   - 상단 경로 표시가 메뉴와 다르다: 출결은 "수업하기 / 오늘 출결 참고", 보호자는 "학급·설정 /"로 나오는데 둘 다 메뉴에서는 "우리 반" 묶음 아래 있다. 경로 표시가 실제 메뉴 묶음 이름을 따르게 고친다(경로를 만드는 코드를 찾아 원인을 고친다. 두 메뉴만 예외 처리하지 말 것).
2. 마음 체크인(`cloud/site/cloud-wellbeing-ui.js`)
   - `classSelector`의 라벨이 학급 이름을 보여 주게 고친다.
   - 처음 열 때 선택 학급: 상단 전역 학급(`classId`)이 목록에 있으면 그것, 없으면 첫 학급.
3. 라벨 안에 입력칸이 안 붙는 문제
   - `cloud/site/cloud-ai-tutoring-ui.js` 122행, `cloud/site/cloud-interactive-materials-ui.js` 130·252·253·254·349·380·383행의 `el('label', 글자, 컨트롤)`을 "라벨을 만들고 컨트롤을 append" 하는 방식으로 고친다(모듈 안에 작은 helper를 두어도 됨). 같은 패턴이 다른 `cloud/site/*.js`, `학생용_프로그램/*.js`에 더 있으면 같이 고치고 보고한다. `cloud-adaptive-diagnostics-ui.js`는 카드 C 소관이니 건드리지 않는다.
4. 학교 개인정보 안내 이름표
   - `cloud/site/cloud-learning-ui.js` 190행(교사)·233행(학생), `학생용_프로그램/essay-extra.js` 753행: 각 값 앞에 이름표를 붙여 "이름 / 값" 목록(`dl` 또는 굵은 이름 + 값)으로 보이게 한다. 이름은 `essay-setup.js`의 `setupPolicyLabels`를 그대로 쓴다(전역에서 접근 가능한지 확인. 안 되면 같은 목록을 한 곳에 두고 함께 쓴다).
5. 교사 화면 footer
   - `교사용_프로그램/essay.html` footer 문구를 교사용으로 바꾼다: "학생 답안과 평가 결과는 해당 학생과 담당 교사만 볼 수 있습니다. 개인정보 처리 문의는 학교 개인정보 담당자에게 해 주세요."
   - 운영 Hosting 빌드(`scripts/firebase_prepare*`, `publish_branch_web_ui.py` 등)가 이 파일을 그대로 쓰는지, 학생 페이지에서 다시 만드는지 확인하고 실제 배포되는 교사 페이지에 반영되게 한다.

**건드리지 말 것**: `cloud-adaptive-diagnostics-ui.js`(카드 C), `cloud/*.py`(카드 B), 다른 화면의 디자인 통일(이번 범위 아님), 게임 관련 파일.

**완료 조건**
- 교사 앱(초원 배경 켬/끔, 고대비)에서 출결 참고·보호자 연결 제목·안내·입력칸이 읽힌다(스크린샷).
- 마음 체크인 학급 선택에 학급 이름이 나온다.
- AI 튜터링·퀘스트 제작기의 선택칸·입력칸이 라벨 안에 보인다.
- 개인정보 안내에 항목 이름이 붙는다.
- 관련 테스트(아래) 통과.

**구현 결정**
- 테스트: 새 node 테스트 파일 `tests/test_prod_bugfix_ui.js`를 만들어 위 5가지를 문자열/DOM 수준으로 검사한다(기존 공유 테스트 파일은 꼭 필요할 때만 고친다. footer 문구를 검사하는 기존 테스트가 있으면 함께 고친다). 관련 기존 node UI 테스트와 화면을 건드린 브라우저 러너를 돌린다.
- 스크린샷: 로컬 교사 빌드(합성 데이터)로 출결 참고·보호자 연결·마음 체크인·퀘스트 제작기를 찍어 `docs/design/screens/prod-bugfix-2026-11-18/`에 둔다. 1280px와 390px.

---

## 카드 BUGFIX-B — 서버: 영상 활동 색인, 오류 메시지, 백업 정기 실행

**목표**: 3·5번을 고친다. 원인을 모르는 서버 예외가 "인증 서비스" 문구로 숨지 않게 한다.

**할 일**
1. 영상 활동 목록(`cloud/learning_extensions.py` `list_video_activities` 교사 분기)
   - 복합 색인 없이 동작하게 한다: `where("owner_id","==",teacher_id)`만 쓰고, 받은 문서를 `created_at` 내림차순으로 Python에서 정렬한 뒤 50개로 자른다. `created_at`이 없거나 형식이 다른 문서도 오류 없이 맨 뒤로.
   - `firestore.indexes.json`은 고치지 않는다(색인 배포는 따로 해야 해서 이번 배포에 묶지 않는다).
2. 색인 누락 점검
   - `cloud/*.py`에서 `.where(...)`와 다른 필드의 `.order_by(...)`를 함께 쓰거나, 여러 필드 조건을 함께 쓰는 쿼리를 모두 찾고 `cloud/firestore.indexes.json`과 대조한다. 색인이 없는 쿼리 목록을 보고서에 표로 남긴다.
   - 그중 교사·학생 화면이 부르는 것은 1번과 같은 방식(단일 조건 + Python 정렬/필터)으로 고친다. 결과가 학급·교사 단위로 작지 않을 수 있는 쿼리는 고치지 말고 표에 "색인 추가 필요"로 남긴다.
   - 표를 기준으로 "쿼리-색인 대조" 테스트를 추가할 수 있으면 추가한다(필수 아님).
3. 알 수 없는 서버 예외 처리(`cloud/api_server.py` `identity_error`)
   - IdentityError(`status` 속성 있음)는 지금과 같다.
   - 그 밖의 예외는 표준 오류로 traceback과 요청 경로·예외 클래스를 로그에 남기고, 응답은 503 `{"error": "서버에서 요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.", "code": "SERVER_ERROR"}`로 한다. `code`는 언제나 문자열이어야 한다(지금은 google 예외의 숫자 code가 그대로 나감).
   - 로그에 비밀번호·토큰·요청 본문을 남기지 않는다.
   - 기존 문구("인증 서비스를 사용할 수 없습니다")를 기대하는 테스트는 실제로 인증 실패를 다루는 경우만 남기고 맞게 고친다. 인증 제공자 자체를 만들 수 없을 때의 안내는 그대로 둔다.
4. 백업 정기 실행(`cloud/backup_service.py`)
   - `_advance_run`: IdentityError가 아닌 예외가 나면 traceback, run_id, phase를 로그에 남기고 IdentityError(503, `BACKUP_STEP_FAILED`)로 바꿔 다시 던진다. 이때 run을 failed로 바꾸지 않는다(다음 틱에 다시 시도).
   - `run_due`: 교사 한 명의 실행에서 어떤 예외가 나도 `skipped`에 `{"owner_id", "run_id", "reason": 코드}`를 남기고 다음 교사로 넘어간다. 틱 전체가 503이 되지 않게 한다.
   - 고정 시점 만료 처리: run이 아직 `plan` 단계이고 문서 조각을 하나도 쓰지 않았으면(`counts.documents == 0`, `touched` 비어 있음, plan 미저장), 만료 시 실패로 끝내지 말고 고정 시점(`consistency.epoch`)을 새 읽기 시점으로 다시 잡아 이어간다. 재시작 횟수를 run에 기록하고(`consistency.restarts`), 같은 run에서 3회를 넘으면 지금처럼 `BACKUP_SNAPSHOT_EXPIRED`로 실패. `documents` 단계 이후의 만료는 지금처럼 실패(일관성 보장 유지). 모듈 docstring도 맞게 고친다.

**건드리지 말 것**: `cloud/site/*`, `학생용_프로그램/*`(카드 A·C), 색인 파일, 배포 스크립트, 운영 설정.

**완료 조건**
- 교사 계정 영상 활동 목록이 색인 없이 동작(Firestore 에뮬레이터 또는 기존 테스트 더블로 확인).
- 알 수 없는 예외가 `SERVER_ERROR` 문자열 코드로 응답하고 로그가 남는다(테스트).
- 백업: plan 단계 만료 → 새 시점으로 이어서 complete, documents 단계 만료 → failed, run_due에서 한 교사 예외 → 다른 교사는 계속 진행(테스트).
- 관련 Python 테스트(learning_extensions, api_server, backup 관련, F06 에뮬레이터 테스트가 영향받으면 그것도) 통과.

**구현 결정**
- 새 테스트는 `tests/test_prod_bugfix_server.py`에 둔다. 기존 백업 테스트에서 "plan 단계 만료 = 실패"를 기대하는 것이 있으면 문서 조각이 있는 경우로 바꾼다.
- 로그는 `logging.getLogger(__name__).exception(...)` 사용(Cloud Run이 stderr를 수집함).

---

## 카드 BUGFIX-C — 적응형 진단: 선택칸 고치기 + 진단 경로 만들기 화면

**목표**: 4번 중 적응형 진단을 고치고, 막다른 화면이 되지 않게 진단 경로를 만들고 고치는 화면을 추가한다(사용자 결정 2026-11-18: "이번에 같이 만들기").

**할 일**
1. `cloud/site/cloud-adaptive-diagnostics-ui.js` 137·138행의 `el('label', …, select)` 버그를 고친다(라벨 만들고 append).
2. 교사 화면 맨 위 "학급 및 진단 경로 선택" 카드에 `진단 경로 만들기` 버튼, 경로가 있으면 `선택한 경로 수정` 버튼.
3. 경로가 없을 때 안내: "아직 진단 경로가 없습니다. 진단 경로를 만들면 학급에 배정할 수 있습니다." + `진단 경로 만들기` 버튼(주 버튼).
4. 만들기·수정 화면(같은 화면, 접이식 또는 패널)
   - 제목(필수, 100자), 교과(select: 국어·수학·사회·과학·영어·도덕·실과·체육·음악·미술·바른 생활·슬기로운 생활·즐거운 생활), 학년군(select: 초등 1~2학년·초등 3~4학년·초등 5~6학년), 설명(선택, 500자).
   - 성취기준(1~20개): 문제 편집 화면과 같은 방식으로 `api('curriculum?' + new URLSearchParams({query, subject}))` 검색 → `이 기준 연결`. 검수 미확인(`release.review_status==='unverified'`)은 연결 불가. 교육과정 자료가 하나도 없으면 "교육과정 자료가 없어 성취기준을 고를 수 없습니다" + 교육과정 자료 메뉴로 가는 버튼. 서버 형식 `{id, code, body}`.
   - 진단 문항(1~30개): 문제은행 목록에서 체크로 고른다(본인 문제 또는 공개 문제). 제목·교과로 걸러 보는 검색칸. 문제은행 목록은 문제은행 화면이 쓰는 기존 API·전역 상태를 그대로 쓴다.
   - 보충·심화 문항(선택, 접어 둠 `details`): 줄마다 성취기준(위에서 고른 것 중 select)·문항(select)·제목(기본 "맞춤 학습 과제")·추천 사유(선택). 줄 추가/삭제. 각 50개 이하.
   - 저장: `api('adaptive-path-save', {title, subject, grade_band, description, standards, diagnostic_problem_ids, remedial_nodes, advanced_nodes, path_id?, expected_revision?})`. 수정은 `adaptive-path-detail`로 불러와 채우고 `path_id`·`expected_revision`(현재 revision)을 보낸다. 409 `ADAPTIVE_REVISION_CONFLICT`는 서버 문구 그대로 알림.
   - 저장 후 목록을 다시 불러오고 방금 저장한 경로를 선택.
   - 클라이언트 검사: 제목·교과·성취기준 1개 이상·진단 문항 1개 이상이 없으면 저장 버튼 옆에 무엇이 빠졌는지 표시(서버 호출 전에).
5. 이 모듈의 카드·입력칸 고정 흰색이 교사 앱 테마에서 읽히는지 확인하고, 안 읽히면 카드 A와 같은 방식(테마 토큰)으로 이 모듈 안에서만 고친다.

**건드리지 말 것**: 서버(`cloud/adaptive_diagnostics.py` 등) — 저장 API는 그대로 쓴다. 다른 `cloud/site/*` 모듈(카드 A). 학생용 적응형 화면은 기존 동작 유지.

**완료 조건**
- 학급·진단 경로 선택칸이 보인다.
- 경로가 없을 때 만들기로 이어진다. 만들기 → 저장 → 목록에 나타남 → 학급 배정 버튼까지 이어짐(로컬 합성 데이터).
- 수정 저장이 revision을 올린다.
- 영어 개발 용어 없이 한국어 화면 문구. 학년·교과 선택지는 초등만.
- 관련 테스트 통과.

**구현 결정**
- 새 node 테스트 `tests/test_adaptive_path_editor.js`: 저장 payload 모양, 빈 값 검사, 초등 선택지만 있는지.
- 로컬 교사 빌드(합성 데이터)로 만들기 화면·빈 경로 안내·저장 후 화면을 1280px·390px로 찍어 `docs/design/screens/prod-bugfix-2026-11-18/`에 둔다(카드 A와 파일 이름이 겹치지 않게 `C-` 접두).
- 로컬 서버에 adaptive 경로 API가 없으면(클라우드 전용) 서버 테스트 더블이나 클라우드 에뮬레이터 경로로 확인하고, 화면 확인이 불가능하면 그렇게 보고한다.

---

## 배포 메모 (구현 후)
- A·C는 Hosting(교사 화면) 변경, B는 API 서버 변경이라 둘 다 배포해야 운영에 반영된다. API 배포는 점검 모드가 잠깐 켜진다.
- 배포 명령은 사용자가 실행한다. 배포 전 전체 로컬 CI는 사용자 요청 때 돌린다.
