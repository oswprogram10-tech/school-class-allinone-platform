# 카드 X4 — 개발용 말·이모지·긴 글

계획: `docs/design/cross-screen-ui-plan-2026-11-18.md`의 "카드 X4".
조사 목록: `docs/research/cross-screen-survey-2026-11-18.md`의 4·5·6절.
- 그 조사의 줄 번호는 2026-11-18 main 기준이라 지금은 어긋날 수 있다. **문자열로 찾는다.**
- X1~X3이 합쳐진 `task/X-int` 위에서 한다.
- 앱은 초등 전용이다. 게임 파일은 건드리지 않는다.

## 나눔 (같은 브랜치 `task/X4-sonnet`에 순서대로)
- **X4a**: `학생용_프로그램/essay-stage2.js`, `essay-stage3.js`, `essay-stage4.js`, `essay-setup.js`, `essay-extra.js`, `essay-toolkit.js`, `essay-curriculum.js`, `essay-foundation.js`
- **X4b**:
  - cloud 모듈: `cloud/site/cloud-backup-ui.js`, `cloud-learning-ui.js`, `cloud-class-academic-ui.js`, `cloud-network-diagnostics-ui.js`, `cloud-adaptive-diagnostics-ui.js`(Teacher Gate), `cloud-interactive-materials-ui.js`(Clone·유료 과금), `cloud-class-focus-ui.js`(🔔 제목), `cloud-guardian-teacher-ui.js`(긴 글)
  - `학생용_프로그램/essay.js` 안의 남은 문구
- 계획 문서는 essay.js 문구를 X3 몫으로 남기라고 했다. 이번에는 X3이 먼저 합쳐지므로 X4b가 맡는다. 단, X3이 바꾼 '오늘'·메뉴·준비 상태 부분은 다시 건드리지 않는다.

## 건드리지 말 것
- 학생 화면 제목의 이모지, 그림판 도구 버튼(✏️ 펜·🧹 지우개 등), 학생용 ⭕/❌ 버튼, 녹음 🎤/⏹️ 버튼. 모두 아이콘 역할이다.
- inquiry.html·inquiry.js·vote(X5 몫)
- 로그인 화면(`essay.html`)
- 게임 파일, 서버 코드
- 코드 주석 안의 A04·B21 같은 코드. 화면에 안 보이니 그대로 둔다.
- 데이터 값·키·API 경로. 화면 글자만 바꾼다.

## 구현 결정

### 1. 개발용 말 (조사 4절)
조사 4절의 화면 문구를 아래 원칙으로 바꾼다. 계획 문서의 예시는 그대로 따른다.
- 괄호 속 작업 코드 `(A11)` `(A04)` `(A17)` `(W19)` `(W26)` `(Teacher Gate)`는 괄호째 지운다.
- "교육청 CSV 연계 시제품" → "교육청 CSV 내보내기(시험 중)". 설명의 "범용 매핑 시제품… 수식 인젝션 방어 및 표준 RFC 4180"은 "엑셀에서 열 수 있는 CSV 파일로 내보냅니다." 한 문장으로 바꾼다.
- "AI 제공자 설정 및 어댑터 격리" → "AI 연결 설정". 배지 "격리/미지원 어댑터" → "지원하지 않는 AI".
- "RPM 제한" → "분당 요청 수 제한".
- 백업 화면
  - "격리 영역에서 복구 시험" → "복구 미리 해 보기"
  - "격리 복구 시험은…" 설명 → "실제 자료는 그대로 두고, 백업이 제대로 복구되는지 따로 열어 확인합니다."
- interactive-materials 설명: "사본 복제(Clone)" → "복사본 만들기". "유료 과금…" 문장은 지운다.
- "프롬프트 인젝션 방어 안내" → "AI에 보내는 글 안전 안내". "비실행 분석 데이터로 격리되어"는 "학생 글은 AI에게 명령으로 전달되지 않고 읽을 자료로만 쓰입니다."로 바꾼다.
- "명세서의 주요 화면 3초 기준", "p95", "개인 N초 목표", "개인 로그인 목표" 문구는 설정 화면에서 지운다. 운영 점검 수치는 관리자 콘솔 몫이다.
- "게이트웨이·어댑터·iframe sandbox 경계" → "외부 도구는 생각쑥쑥 안에서 안전하게 분리해 엽니다."
- "점수형"(`score`)은 그대로 둔다. 화면에 영어 `score`가 보이면 "점수"로 바꾼다.
- "문항 버전" → "같은 문항(수정본 포함)". "답안 버전"은 "답안 고친 횟수"처럼 뜻이 통하게 바꾼다.
- "메뉴 방문·사용 이벤트 API가 없어 임의 수치를 만들지 않습니다" → 지운다.
- "관리형 클라우드 저장소의 남은 디스크 공간은 이 화면에서 측정하지 않습니다." → 지운다.
- "API 키/모델 설정" → "AI 연결 설정". "실제 API"/"모의 시뮬레이션" → "실제 AI"/"연습 모드".
- "토큰 사용량" → "AI 사용량". "비용/토큰 관측 대시보드" → "AI 사용량".
- "JSON 파일", "패키지 JSON 붙여넣기" → "공유 파일", "공유 파일 내용 붙여넣기". `JSON.stringify` 결과를 그대로 화면에 찍는 곳은 사람이 읽는 목록(키: 값)으로 바꾸거나 "자세히" 접기 안에 넣는다.
- "Web Speech API" → "브라우저 음성 인식". "Tesseract" → "글자 인식". "SSID" → "와이파이 이름".
- 클라우드에서 틀린 말
  - "처리 위치: 교사 PC 로컬 서버 (외부 클라우드 전송 없음)" → `isCloudMode()`일 때 "처리 위치: 생각쑥쑥 서버"
  - "SQLite", "essay_ops" 문구 → 클라우드 모드에서는 보이지 않게 한다.
  - 교실 서버 모드 문구는 그대로 둔다.
- 화면에 그대로 찍히는 상태 값(조사 4절 "Raw status values" 목록)은 X1의 전역 `statusText(value)`로 감싼다.
  - 목록: `p.state`, `r.status`, `m.status`, `run.status`, `activity.status`, `backupLabel` 대체값
  - 이미 자기 이름표가 있는 곳(예: `backupLabel`)은 모르는 값일 때만 `statusText`로 넘긴다.

### 2. 이모지 (조사 5절)
- 교사 화면의 카드·섹션 제목과 버튼 글자 맨 앞 이모지를 뺀다. 조사 5절 표에서 "Student-side" 아래 목록을 뺀 것이 대상이다.
- 목록 줄 앞머리 기호(🎯 ❓ 📦 💡 👍 🚨 ⭐ 🤝 ✏️)는 글자로 바꾼다. 예: "목표:", "질문:", "자료:", "생각:", "좋은 점:", "제안:", "확인 필요:". 역할 이름(⭐/🤝/✏️)은 "주 담당"/"공동"/"편집" 같은 말로 바꾼다.
- 수업 도구(essay-toolkit) 제목의 이모지를 뺀다.
  - 🔔/🔕 알림음 버튼은 "알림음 켜기"/"알림음 끄기" 글자로 바꾼다.
  - ⏸️/⏱️ 카운트다운 접두는 "멈춤"/"남은 시간"으로 바꾼다.
- 단, `essay-stage3.js:628` 학생용 카드 제목의 "W19"는 지운다(코드라서). 이모지는 학생 화면이라 그대로 둔다.

### 3. 긴 글 (조사 6절)
- 120자가 넘는 안내 문구는 X1의 `helpNote(parent, 첫문장, 나머지)`로 바꾼다. 첫 문장만 보이고 나머지는 '자세히' 안에 둔다.
  - 한 문단이 120자를 넘으면 첫 문장에서 끊는다.
  - 대상: 조사 6절 표의 25개와 "regex가 못 센" 대시보드 외 긴 글
  - X3이 이미 처리한 대시보드 카드 '자세히'는 제외
  - 로그인 화면은 제외
- 확인 대화상자(`confirm`/앱 대화상자) 문구는 접지 않는다. 꼭 필요한 두 문장 이하로 줄인다.
  - 예: 백업 삭제 확인 → "보유 기간이 지난 백업 N개를 지웁니다. 지운 백업은 되돌릴 수 없습니다."
  - 법으로 꼭 보여야 하는 개인정보·보존 고지는 줄이지 말고 그대로 둔다. 판단이 어려우면 그대로 두고 보고서에 적는다.

## 테스트
- 새 `tests/test_teacher_copy_x4.py`(unittest). 교사 빌드 파일(위 X4a·X4b 파일 전부와 essay.js)의 **문자열 리터럴**을 읽어 확인한다. 주석은 정규식으로 대충 빼거나, 확인 단어를 따옴표 안에서만 찾는다.
  - 다음 단어 0건: `(A11)` `(A04)` `(A17)` `W19` `W26` `Teacher Gate` `시제품` `어댑터` `RPM` `p95` `Clone` `유료 과금` `인젝션` `게이트웨이` `iframe sandbox` `Web Speech API` `Tesseract` `SSID` `이벤트 API` `토큰 사용량`
  - 교사 카드 제목 이모지 목록(조사 5절 교사 쪽) 0건
- 문구가 바뀌어 깨지는 기존 시험은 새 문구에 맞게 고친다. 시험을 지우거나 건너뛰게 하지 않는다. 깨진 시험과 고친 내용은 보고서에 적는다.
- 실행:
  - `node --test tests/test_essay_browser.js tests/test_firebase_cloud_ui.js tests/test_utility_shell.js tests/test_prod_bugfix_ui.js`
  - `python -B -m unittest discover -s tests -p "<파일>"`로 다음을 돌린다: `test_essay_stage2.py`, `test_essay_stage3.py`, `test_essay_stage4.py`, `test_essay_setup.py`, `test_essay_extensions.py`, `test_essay_foundation.py`, `test_essay_curriculum.py`, `test_essay_polish.py`, 새 시험, 그리고 `grep -l`로 찾은 백업·학습 UI 시험

## 완료 조건
- 교사 빌드에서 위 단어 검색이 0건이다(시험으로 고정).
- 화면 문구 변경에 걸린 기존 시험을 함께 고쳤다.
