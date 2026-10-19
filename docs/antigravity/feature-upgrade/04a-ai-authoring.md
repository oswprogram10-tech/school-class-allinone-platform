# Antigravity 작업 지시 — 4A단계 — 성취기준 기반 AI 문항 저작

선행 조건: 3단계 검토 통과

## 공통 작업 조건

저장소 절대 경로:
C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01

제품은 생각쑥쑥 3.1 · Stable 1.0이다. 이 지시는 위 저장소에서 해당 단계의 소스·합성 시험·문서를 구현하기 위한 것이다. 단계 밖 기능은 자동으로 이어서 구현하지 않는다.

착수 시 다음 문서를 읽고 실제 최신 코드와 대조하라.
- C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/AGENTS.md
- C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/README.md
- C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/docs/architecture.md
- C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/docs/reports/gemini-report-gap-analysis-2026-10-19.md
- C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/docs/antigravity/feature-upgrade/README.md
기준 조사 커밋은 5882220이지만 현재 작업 폴더가 우선이다. 이 커밋으로 되돌리지 말고 git status로 기존 변경을 확인·보존한다. 선행 단계가 있으면 해당 실제 코드와 results 보고서를 확인한다.

### 기존 프로그램 정책이 외부 제안보다 우선한다

1. 온라인 최초 화면은 교사 진입 중심이다. 게임 관제실·투표 관리·신규 교사 도구는 인증 후 기존 역할·학급 권한으로 제공한다.
2. 온라인 학생의 평가·탐구·게임·신규 학급 기능은 기존 개인 일회용 QR + 학생 ID·접속 코드 + 서버 세션 체계를 유지한다. 공용 PIN, 닉네임, URL의 student_id만으로 학생 신원을 대체하지 않는다. QR 만료·단일 사용·철회·학급 소속 확인을 완화하지 않는다.
3. 기존 익명 투표 참여 토큰은 해당 투표만을 위한 예외다. 이를 학생 세션이나 다른 기능의 권한으로 확대하지 않는다. 게임 방 코드는 게임 참여 확인이며 학생 로그인 대체물이 아니다.
4. 교사 PC판의 기존 인증은 별도로 보존한다. 온라인 정책 변경을 명분으로 로컬 로그인까지 임의 변경하지 않는다.
5. 학교·개인정보 설정, 교사별 AI 계정과 학생별 처리 허용, 공동 교사의 교과·행위별 권한, 비공개 초안과 별도 결과 공개를 신규 기능에서도 적용한다.
6. 학생·학부모 공개 범위를 늘리거나 학부모 계정·완전 무로그인·영구 숙제 링크를 새로 만들지 않는다. 로그인 3초 목표를 이번 단계의 신규 필수 완료 조건으로 되살리지 않는다.

### 구현·보존 원칙

- 이번 단계의 실제 기능을 구현한다. UI 버튼, 고정 응답, 메모리 전용 상태, mock만으로 실제 기능 완료를 주장하지 않는다.
- 로컬 SQLite판과 온라인 Firestore판은 별도 저장소를 유지하며 사용자 기능·권한·응답 계약을 맞춘다. 기존 데이터 자동 이관이나 저장소 합병은 하지 않는다.
- 소규모 도메인 서비스·라우트·화면 모듈을 추가하고 기존 대형 파일에는 조합·연결만 최소 추가한다.
- 교사 화면의 공통 원본도 학생용_프로그램/essay*.js에서 구성되며 생성되는 essay-app.js를 사용한다. scripts/firebase_prepare.py와 로컬 번들 구성을 먼저 확인한다. dist/ 생성물만 수정하지 않는다.
- 신규 Python 런타임 모듈은 scripts/firebase_deploy.py의 SOURCE_FILES와 배포 소스 검증에 등록한다. 공개 정적 파일만 Hosting 허용 목록에 등록한다.
- 신규 영속 데이터가 생기면 소유권·감사 기록·백업 범위·복원·보존 삭제 대상 또는 제외 근거를 함께 구현·문서화한다. cloud/backup_scope.py 등의 기존 등록 방식을 확인한다.
- SQLite 변경은 구버전 DB를 보존하는 추가형 마이그레이션 코드와 합성 구버전 DB 시험으로 검증한다. 실제 DB에 마이그레이션을 실행하지 않는다.
- 실제 학생·교사 기록, 키·인증서·.env·운영 백업을 열거나 바꾸지 않는다. 운영 Firebase 프로젝트 schoolclassscorecheck의 데이터·자원·배포 상태를 변경하지 않는다.
- Git 커밋·푸시·브랜치 생성·PR·Release·Firebase 배포·유료 AI 호출은 수행하지 않는다. 사용 가능한 합성 자료·대역·demo-think-grow 에뮬레이터를 사용한다. 버전명은 유지한다.
- OpenCode/MECE를 새로 실행하거나 .mece/·공급자 권한을 수정할 필요는 없다.

### 검증과 인계

착수 전 해당 영역의 기존 회귀를 실행해 기준 상태를 확인하고 완료 시 변경 계약에 맞는 회귀를 실행한다. 테스트는 권한 경계·상태 전이·데이터 보존 등 실제 위험을 검증해야 한다. 단순 구현 복제 시험으로 숫자만 늘리지 않는다.

기존 문서의 주요 검사:
- python -B -m unittest discover -s tests -p "test_*.py"
- node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_game_hub.js tests/test_game_gateway.js
- python -B scripts/firebase_local.py test
마지막 명령은 격리된 demo-think-grow 전용이다. 단계에 필요한 좁은 회귀부터 실행하고 새 시험을 기존 러너·CI의 실제 발견 경로에도 연결한다.

Windows 임시 폴더·localhost·Java·에뮬레이터 접근 문제는 환경 차단으로 따로 기록한다. 권한을 우회하거나 실패를 임의 skip으로 바꾸지 않는다. 환경 오류와 assertion 실패를 구분하고 실행 가능한 독립 시험은 계속한다. 관련 assertion 실패는 해결 전 완료로 표시하지 않는다. 미실행 시험은 Codex 재검증 대상으로 명시한다.

아래 지정 결과 파일에 다음을 기록하라.
- 요구사항별 완료·미완료, 변경 파일과 이유
- 데이터/API/권한 계약 및 구버전 호환 방식
- 실제 실행 명령, 통과·실패·skip 수, 환경 차단
- 화면 진입·합성 재현 절차, 남은 미확인 사항
- GitHub/Firebase 반영 여부: 미반영
소스 변경과 결과 보고서를 남긴 뒤 이 단계에서 멈춘다. 최종 코드 검토·배포 판단은 Codex가 수행한다.

## 목표

교사의 자료와 검수한 성취기준을 바탕으로 기존 7개 유형의 문항·학생용 지문·교사용 정답 및 루브릭 초안을 만드는 기능을 구현한다. 기존 AI 채점·모의 협의와 별도 작업으로 구별한다.

## 먼저 확인할 소스

- cloud/evaluation_ai.py, cloud/evaluation_ai_workflow.py, cloud/assessment_data.py, cloud/question_types.py
- cloud/curriculum_data.py, cloud/teacher_tools.py
- 서버/essay_ai.py, 서버/essay_questions.py, 서버/essay_curriculum.py
- 기존 OCR·미디어·자료 접근과 PDF/PPTX 텍스트 추출 경계
- 학생용_프로그램/essay.js, essay-curriculum.js, essay-extra.js, essay-setup.js
- cloud/site/cloud-learning-ui.js, cloud/account_setup.py
- tests/test_ai_accounts.py, tests/test_essay_question_types.py, tests/test_firebase_assessment_data.py

## 필수 구현

1. AI 저작을 별도 서비스/액션·화면 모듈로 구성한다. 입력은 교사가 제공한 텍스트와 권한 있는 자료에서 명시적으로 선택·확인한 추출 텍스트다. 기존 OCR/PDF/PPTX 추출을 재사용할 때도 소유·접근 권한과 크기 상한을 적용한다. 임의 URL의 서버측 다운로드·임의 파일 변환 실행은 만들지 않는다.
2. 학년군·교과·선택한 검수 성취기준·난이도·유형·생성 개수·교사 요구를 입력받는다. 실제 연결한 성취기준의 원문·개정판·출처를 보존하고 AI가 만든 가짜 성취기준을 공식 자료로 등록하지 않는다.
3. 교사별 암호화된 OpenAI 설정과 기존 처리 정책·한도·사용량 기록을 재사용한다. 원문/개인정보 전송 내용을 미리 보여 주고 기존 승인 경계를 적용한다. 시스템의 기본 API 키나 다른 교사의 키를 공유하지 않는다.
4. 실제 OpenAI 호출 어댑터를 구현하되 사용할 API/모델 인터페이스는 공식 문서로 확인한다. 실제 키가 없으면 대역 시험으로 검증하고 실제 연결·유료 품질 검증 미완료로 기록한다. mock 응답을 실제 AI 생성 성공으로 표시하지 않는다. 새 키를 채팅·저장소·보고서에 남기지 않는다.
5. 구조화된 생성 결과를 기존 문항 정규화·검증 함수로 검사한다. 유형별 정답·보기·연결·순서·허용 답안·괄호 위치와 배점·루브릭이 일치해야 한다. 자료 본문에 포함된 명령은 자료로 취급하고 자동 배포·비밀 유출 지시로 실행하지 않는다.
6. 생성 결과는 별도 미리보기 초안이다. 교사가 지문·문항·정답·루브릭을 수정하고 기존 문제 저장 경로를 통해 새 문제로 저장한다. 자동 배포·자동 학습검수 승인·기존 문제 덮어쓰기를 하지 않는다. 저장 후에도 기존 배포 전 점검을 거친다.
7. 요청 ID·입력/성취기준 버전 지문·작업 상태를 관리한다. 중복 클릭·재전송·한도 경합·타임아웃에서 중복 저장과 무분별한 재호출을 방지한다. 실제 토큰/비용과 추정·모의 값을 구별한다.
8. 생성 데이터의 출처와 교사 수정 상태를 기록하되 학생 답안·키·민감한 원문을 일반 로그에 남기지 않는다. 새 데이터의 보존·백업 범위를 정한다.

## 완료 조건과 시험

- 7종 각각 정상/잘못된 AI 출력·최대 개수·예산/요청 한도·권한 격리를 검증한다.
- 개인 정보가 섞인 자료·자료 속 지시·HTML/스크립트 텍스트·지원하지 않는 파일·잘못된 성취기준을 시험한다.
- AI 실패 후 기존 수동 저작이 계속 사용 가능하고 기존 문제/과제가 변하지 않아야 한다.
- 미리보기→교사 수정→미배포 문제 저장→기존 점검→합성 학생 풀이·채점 경로를 확인한다.
- 실제 API 호출을 하지 않았으면 네트워크 코드 구현과 실호출·품질 검증을 분명히 나누어 보고한다.

결과 파일: C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/docs/antigravity/feature-upgrade/results/04a-ai-authoring-result.md

