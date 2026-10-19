# Antigravity 작업 지시 — 0단계 — 문항 7종 공유 패키지 보강

선행 조건: 없음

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

현재 로컬·온라인 문제 공유 패키지가 새 문항 유형과 정답 설정을 보존하도록 고친다. 공개 라이브러리 신설은 범위에 포함하지 않는다.

## 먼저 확인할 소스

- 서버/essay_stage2.py: export_problem_package, import_package_preview, import_problem_package
- 서버/essay_questions.py, 서버/essay_service.py, 서버/essay_curriculum.py
- cloud/learning_extensions.py: export_problem_package, preview_problem_package, import_problem_package
- cloud/question_types.py, cloud/assessment_data.py
- 학생용_프로그램/essay-stage2.js, 학생용_프로그램/essay.js
- tests/test_essay_question_types.py, tests/test_essay_stage2.py, tests/test_firebase_learning_extensions.py, tests/test_firebase_assessment_data.py

조사 시점 두 exporter의 명시적 필드 목록에 question_type/question_config가 없다. 최신 코드에서 실제 누락 여부부터 재확인한다.

## 필수 구현

1. 기존 7종 essay/true_false/multiple_choice/matching/ordering/short_answer/fill_in_blank의 교사용 공유 DTO를 정한다. 형식별 문항 설정·정답·허용 답안·배점 정책을 왕복 보존한다. 기존에 제외하던 학생 답안·개인정보·교사 비공개 메모·키·로컬 경로는 포함하지 않는다. 기존 모범답안 공유 정책을 임의 변경하지 않는다.
2. 교사 간 교환 패키지의 정답 설정과 학생용 API 투영을 분리한다. 학생·비소유 교사는 내보내기를 할 수 없어야 하며, 가져온 자료도 학생에게 정답이 노출되지 않아야 한다.
3. 로컬→로컬, 온라인→온라인, 로컬→온라인, 온라인→로컬에 동일한 교환 계약을 적용한다. 저장소를 연결하거나 실제 데이터를 이관하지 않는다.
4. 기존 think-grow-package/v1 및 해시 검증과 호환되는 명시적 스키마 전략을 문서화한다. 구형의 유형 필드 없는 서술형 패키지는 읽는다. 신형의 알 수 없는 유형·불완전 설정·미지원 버전은 명확히 거부한다. 손상된 신형 자료를 essay로 조용히 바꾸지 않는다.
5. 수입 시 기존 정규화·문항 검증 함수를 재사용하고 새 ID·새 소유자·미배포 초안을 만든다. 원본의 승인·공개·배포 상태를 계승하지 않는다. 성취기준은 수입 환경에서 유효성과 검수 상태를 다시 확인한다.
6. 연결형의 교사용 정답 쌍과 학생용 불투명 ID를 혼동하지 않는다. 다른 학생·과제로 옮겨도 정상 매핑되며 정답 순서나 정답 ID가 학생 화면에 새지 않게 한다.
7. 기존 파일 가져오기·미리보기·내보내기 UI에서 신형 유형과 누락·오류를 확인할 수 있게 한다. 입력 원본이나 기존 문제를 덮어쓰지 않는다.

## 완료 조건과 시험

- 7종 각각의 네 방향 왕복에서 유형·설정·배점 의미가 보존된다.
- 수입 문제로 합성 과제를 배포한 뒤 학생 풀이·자동 채점 또는 서술형 교사 채점이 동작한다.
- 구형 서술형 호환, 해시 변조·미지원 유형·잘못된 설정 거부, 학생/다른 교사 차단, 학급 격리, 정답 비노출을 검증한다.
- 기존 배포 과제 스냅샷과 기존 문항·답안·채점 기록이 변하지 않음을 확인한다.
- 문항·학습 확장·배포 소스 회귀를 실행한다. 실제 에뮬레이터 왕복과 대역 시험을 구분해 기록한다.

결과 파일: C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/docs/antigravity/feature-upgrade/results/00-question-package-result.md

