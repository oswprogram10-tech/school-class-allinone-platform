# Antigravity 작업 지시 — 4B단계 — 공통 문항 세트·두 가지 게임 모드

선행 조건: 4A단계 검토 통과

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

기존 문항 세트를 게임과 분리된 공통 콘텐츠 계약으로 공급하고, 같은 세트를 기본 퀴즈 모드와 학급 공동 목표 모드에서 재사용한다. 게임 설치 모듈화와 학습 콘텐츠 재사용을 구분한다.

## 먼저 확인할 소스

- cloud/game_service.py, cloud/game_routes.py, cloud/game_package.py, cloud/engine_bridge.py
- cloud/assessment_data.py, cloud/question_types.py
- 서버/game_module.py, game_registry.py, game_manifest.py, game_gateway.py, game_access.py
- 서버/essay_questions.py, 서버/essay_service.py
- 게임_서버/game_sdk.js와 실제 사용되는 게임별 어댑터
- cloud/site/cloud-games.js, game-entry.js와 교사/학생 게임 관제 화면
- scripts/firebase_prepare.py, scripts/firebase_deploy.py
- tests/test_firebase_stage5.py, tests/test_game_gateway.js, tests/test_game_security.js, tests/test_game_package.py

## 필수 구현

1. 교사가 권한 있는 기존 문제/문항 묶음을 선택하면 버전이 고정된 게임 콘텐츠 스냅샷을 만든다. 원본 문제를 게임 전용으로 수정하지 않는다. 교과별 교사 권한과 학급 대상 범위를 확인한다.
2. 게임 모드가 지원하는 문항 유형·입력 방식·채점 책임을 명시하는 capability 계약을 만든다. 문항을 지원하지 않는 모드는 시작 전에 설명하고 거부한다. 두 모드는 자동 채점 가능한 기존 6종을 처리하고 essay는 자동 정오 보상 대상으로 사용하지 않는다는 정책을 명시한다.
3. 정답·허용 답안·교사 기준은 서버에 보관하고 학생에게 기존 정답 비노출 투영을 적용한다. 연결형의 학생별 불투명 ID와 순서·보기 정책도 기존 검증을 재사용한다. 게임 클라이언트가 공식 점수나 정답 판정을 제출해 확정할 수 없게 한다.
4. 기본 퀴즈 모드와 학급 공동 목표 모드를 실제로 구현한다. 두 모드는 같은 콘텐츠 스냅샷·응답 API·서버 채점 결과를 이용한다. 모드별 고정 문제나 별도 문제은행으로 흉내 내지 않는다.
5. 학급 공동 목표는 서버에서 확인한 학생 응답으로만 진행한다. 요청 재전송·재접속·다중 탭·점수 조작이 기여를 중복 적립하지 못하게 한다. 학급 경제 화폐와 자동 성적 확정은 연결하지 않는다.
6. 교사가 학생별로 문제 난이도/대상 세트를 설정할 수 있는 경우 명시적 배정과 기여 상한·계산 규칙을 보여 준다. 학생의 능력·정서를 AI로 추정해 자동 분류하지 않는다. 최소 구현의 공통 목표 규칙은 모든 참가자에게 설명 가능해야 한다.
7. 기존 개인 인증→게임 입장→방 코드/QR→범위 잠금과 시작/중지/종료·복구 흐름을 재사용한다. 게임 ID·room ID·student ID를 바꾼 요청이 다른 학급 자료에 접근하지 못하게 한다.
8. 두 모드는 검토 가능한 내장 소스/정적 자산과 필요한 서버 어댑터로 제공한다. Hosting·서버 소스 허용 목록·서명/해시·모듈 생명주기를 맞춘다. 온라인에서 임의 외부 ZIP·실행 파일을 허용하도록 정책을 바꾸지 않는다.
9. 기존 독립 게임 전체를 강제로 같은 포맷으로 바꾸지 않는다. 공통 문항을 지원하는 모드와 독립 게임을 관제실에 구별해 표시한다. 검증된 학습 결과만 2단계 타임라인에 출처와 함께 연결하고 새 상태의 백업·보존 범위를 등록한다.

## 완료 조건과 시험

- 같은 문항 세트가 두 모드에서 동작하고 합성 학생별 실제 서버 채점 결과가 일치한다.
- 자동 채점 6종, 잘못된 답안 구조, 정답 비노출, 연결형 ID 경계와 미지원 essay 처리를 검증한다.
- 중복 응답·새로고침·다중 탭·네트워크 복구·방 종료·권한 철회·다른 학급/학생 접근을 시험한다.
- 기존 게임 설치·롤백·게이트웨이·익명 투표·탐구 미션이 유지되어야 한다.
- 동시 사용 시험은 합성 브라우저/에뮬레이터 조건을 기록하고 실물 35대·학교망 검증과 구분한다.
- 클라이언트가 보낸 점수를 신뢰해서 공동 목표가 증가하는 경로가 없어야 한다.

결과 파일: C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/docs/antigravity/feature-upgrade/results/04b-game-content-result.md

