# Antigravity 작업 지시 — 1B단계 — 공통 수업 도구

선행 조건: 1A단계 검토 통과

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

교사가 평가·탐구실·게임·투표 관리 화면에서 타이머·학생 뽑기·집중 안내·간단 판서를 사용할 수 있도록 공통 도구를 구성한다.

## 먼저 확인할 소스

- 교사용_프로그램/essay.html, inquiry.html/inquiry.js, game-hub.html/game-hub.js
- 학생용_프로그램/essay.js, inquiry.js와 기존 자동 저장
- cloud/site/cloud-games.js, cloud-vote.js, cloud-learning-ui.js
- cloud/vote_service.py, cloud/inquiry_service.py, cloud/game_service.py
- 서버/game_gateway.py, 서버/game_access.py, 서버/essay_api.py
- scripts/firebase_prepare.py, cloud/service_container.py, cloud/backup_scope.py
- 기존 브라우저·게임 게이트웨이·학급 권한 테스트

## 필수 구현

1. 로그인한 교사만 보는 재사용 가능한 도구 패널을 만든다. 현재 선택 학급을 명시하고 현재 작업·학생 답안을 보존한 채 열고 닫는다.
2. 타이머는 서버 기준 종료 시각과 revision을 사용해 시작/일시정지/재개/종료/초기화를 지원한다. 늦게 입장하거나 새로고침한 기기도 같은 상태를 복원한다. 매초 DB에 쓰지 말고 클라이언트가 표시만 계산한다.
3. 학생 뽑기는 현재 활성 명단을 사용하고 중복 제외/다시 포함/다시 뽑기를 지원한다. 결과는 기본 교사용이며 반영 시점을 교사가 정한다. 기존 익명 투표·룰렛은 재사용하며 별도 중복 투표 엔진을 만들지 않는다.
4. 집중 안내는 교사가 선택한 학급의 지원 페이지에 일시적인 시각 안내를 띄우고 수동 종료·만료 복귀를 제공한다. 브라우저 오디오 정책을 존중하고 소리가 안 나도 기능을 사용할 수 있게 한다. 답안·파일·판서 데이터를 삭제하거나 입력을 잃게 하지 않는다.
5. 평가·탐구실 등 1차 서비스 페이지에 공통 안내 수신기를 연결한다. 게임 iframe은 기존 명시적 어댑터/인증 경계를 통과하는 지원 게임만 연결하고 지원 범위를 표시한다. 전체 게임을 제어한다는 이유로 iframe sandbox·Origin 검사·게이트웨이 권한을 완화하지 않는다.
6. 교사용 간단 판서는 펜·지우개·되돌리기·명시적 비우기와 재열기 시 상태 보존을 지원한다. 학생 카메라·마이크를 새로 요구하지 않는다.
7. 권한·상태는 학급 단위다. 학생은 조회 가능한 상태만 받고 제어할 수 없다. 권한 철회·학급 전환·세션 만료 시 다른 학급 도구 상태를 제어하거나 읽지 못하게 한다.
8. 새 상태의 수명과 저장 필요성을 문서화한다. 일시적 안내와 보존하는 판서 자료를 구분하고 백업·보존 범위를 명시한다.

## 완료 조건과 시험

- 교사 두 명·학급 두 개의 상태 격리, 학생 제어 거부, 타이머 갱신 경합을 검증한다.
- 새로고침·늦은 입장·네트워크 단절 후 복구와 만료된 집중 안내 자동 해제를 확인한다.
- 타이머 작동 중에도 답안 자동 저장·탐구실 편집 충돌 처리가 유지되어야 한다.
- 초 단위 화면 갱신 때문에 Firestore 쓰기가 계속 발생하지 않는지 확인한다.
- 지원 페이지·게임 어댑터별 성공/미지원 범위를 결과 보고서에 구분한다.

결과 파일: C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/docs/antigravity/feature-upgrade/results/01b-classroom-toolkit-result.md

