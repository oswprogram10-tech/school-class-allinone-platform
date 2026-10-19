# Antigravity 작업 지시 — 2단계 — 학생별 성장 근거 통합

선행 조건: 0·1A·1B단계 검토 통과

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

기존 성장 포트폴리오를 확장해 평가·교사 관찰·탐구실·게임·일반 과제 근거를 한 학생의 타임라인에서 확인하게 한다. 원본별 공개·권한 정책을 유지한다.

## 먼저 확인할 소스

- cloud/evaluation_growth.py, cloud/evaluation_exports.py, cloud/evaluation_materials_routes.py
- cloud/inquiry_service.py: get_activity_summary, 개인 마무리 기록·모둠 산출물
- cloud/learning_extensions.py: log_game_event, assign_game_reflection
- cloud/learning_peer_review.py, cloud/assessment_data.py
- 서버/essay_stage4.py, 서버/inquiry_service.py, 서버/essay_stage2.py
- 1A단계 일반 과제 서비스·알림장 코드와 결과
- 학생용_프로그램/essay-stage4.js, cloud/site/cloud-learning-ui.js
- tests/test_evaluation_growth.py, tests/test_firebase_stage4.py, tests/test_firebase_inquiry.py

## 필수 구현

1. 종류별 원본을 읽는 어댑터와 공통 조회 DTO를 작은 모듈로 만든다. 종류, 원본 ID/버전, 학급·학생, 발생 시각, 요약, 공개 범위, 확인/출처 상태, 권한을 재확인하는 원문 경로를 갖는다.
2. 기존 답안 버전·공개 채점·관찰 기록을 보존하면서 일반 과제의 학생 완료/교사 확인, 탐구실의 본인 기여·성찰·제출 근거, 게임 활동/성찰을 연결한다.
3. 최초 구현은 원본을 권한 확인 후 읽는 조회 계층으로 한다. 실제 기존 자료를 대량 복제하거나 되돌릴 수 없는 backfill을 실행하지 않는다. 캐시가 필요하면 비공개 전환·삭제·권한 철회 즉시 효력을 반영한다.
4. 교사 보기는 현재 학급·교과·행위 권한에 따른다. 학생 보기는 본인에게 공개된 근거만 제공한다. 다른 모둠원 개인 마무리 기록, 교사 메모, 미확정 채점·비공개 피드백, 정답, 개인 AI 설정을 숨긴다.
5. 모둠 공동 결과와 개인 기여를 구별한다. 같은 모둠 결과를 개인이 직접 수행한 증거로 변환하지 않는다. 자기보고 점수와 서버 확인/교사 확인 결과를 구별하고 자기보고를 공식 성적으로 합산하지 않는다.
6. 원본 ID+버전+종류로 중복을 제거하고 시각/종류/ID의 안정 정렬 및 페이지네이션을 구현한다. 수업·교과·기간·종류 필터를 제공한다.
7. 타임라인에서 원본으로 이동해도 서버가 다시 인가한다. URL을 안다고 파일·타 학생 기록을 열 수 없어야 한다.
8. 기존 생활기록부 초안·CSV는 교사 검토 흐름을 유지한다. 새 기록이 자동으로 공식 문안이나 NEIS에 반영되지는 않게 한다. 학부모 역할·외부 공유 링크는 이번 범위에 없다.

## 완료 조건과 시험

- 기존 평가/관찰 포트폴리오의 출력·비공개 경계가 유지된다.
- 교사/학생/다른 학생/다른 학급/교과 제한 교사를 각각 검증한다.
- 출판 철회·답안 수정·모둠 재편성·전출·원본 삭제·중복 이벤트가 타임라인에 올바르게 반영된다.
- 모둠 공동 결과·학생 자기보고·교사 확인 상태가 화면과 API에서 구별된다.
- 페이지 경계의 누락·중복, 정렬 안정성, 원문·파일 직접 접근 차단을 검증한다.
- 성장·생활기록부·CSV·백업 및 새 도메인 회귀를 실행한다.

결과 파일: C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/docs/antigravity/feature-upgrade/results/02-growth-timeline-result.md

