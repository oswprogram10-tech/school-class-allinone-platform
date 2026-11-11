# STAB-W0B-GAME-20261109 보고서

## 판단
현재 두 통합 검사는 기존 저장 자료 및 설치 금지 조건을 충족한다고 판정할 수 없어 실행 보류를 권한다. `launch.py` 일반 실행은 vote 의존성이 없으면 `npm install`을 수행한다(87–103행). 입력에서 해당 의존성 누락이 이미 보고됐다. 두 테스트의 합성 `ESSAY_DB_PATH`만으로 vote와 게임 자료가 격리되지는 않는다.

## 저장 경로와 시작 범위
- 두 테스트(`tests/run_game_hub_browser.js:13–15`, `tests/run_game_stack.js:24–26`)는 임시 합성 essay DB를 설정하고 환경을 상속한다. `start_server.py:82–83`의 게임 학급 예약 저장소 역시 그 경로를 사용한다. 다른 DB 설정은 두 테스트가 지정하지 않는다.
- `start_server.py:708`은 vote를 자동 시작한다. `vote_runtime.py:111–122`는 상속된 `VOTE_DB_PATH`가 없으면 `서버/data/vote.sqlite3`을 선택한다. `교사용_프로그램/vote/server.js:81–89`는 이 경로로 SQLite를 연다. 따라서 기존 vote 자료 접근 가능성이 명확하다. 안전한 별도 합성 경로를 `VOTE_DB_PATH`로 명시해야 한다. 부모 환경에 이미 설정된 값도 신뢰하지 말아야 한다. 파일 존재나 내용은 검사하지 않았다.
- `start_server.py:705–708`의 자동 시작은 alley8/donut/pico 및 vote다. 에듀런은 자동 시작 목록에 없고 두 테스트에서 명시적으로 시작하지 않는다. 하지만 일반 게임 시작 시 `game_runtime.py:423–436`은 상속 환경을 덮어 `CLASSROOM_GAME_DATA_DIR=서버/data/modules/<id>`로 강제한다. 에듀런 서버 `server.js:17–23`은 이를 우선하여 `서버/data/modules/edu-runner-3d/edu-runner.sqlite`를 연다. 상위 환경의 `DATABASE_URL`이나 `CLASSROOM_GAME_DATA_DIR` 지정만으로는 이 경로를 바꿀 수 없다. 에듀런 시작을 배제하거나 격리된 별도 작업 복사본/승인된 코드 변경이 필요하다.
- 세 자동 게임의 서버 엔트리에서 검토한 파일 접근과 DB 관련 키에는 모듈 DB 접근이 발견되지 않았다. 다만 alley8 `server.js:35,44–47`은 시작 때 `교사용_프로그램/alley8/data/default_quizzes.json`을 읽는다. 그 파일의 성격과 내용은 확인하지 않았으므로 실제 자료가 아니라고 단정할 수 없다. 또한 세 서버는 상속된 `THINKGROW_CLOUD_RUNTIME=1`이면 `cloud/engine_state`를 활성화한다. 합성 실행 환경은 이를 제거해야 한다. 이 검토는 모든 동적 로드 및 모든 유입 환경에 대한 증명이 아니다.

## 실행 전제 및 정리
- `launch.py:68–84,87–103,112–130`은 부족한 Pico/vote/runner 의존성에 대해 일반 실행 시 설치할 수 있다. 설치를 허용하지 않는 현재 조건에서는 필요한 의존성이 이미 갖춰졌는지 안전하게 확인하고, 충족되지 않으면 실행하지 않는다. Playwright/browser 등 검사 자체의 의존성도 별도 확인해야 한다. 이 셀은 의존성 확인 명령을 실행하지 않았다.
- 두 테스트 포트 8000/8080/3000/5000 외에도 vote 기본 포트 3100(`start_server.py:86`)이 있다. 상속된 `VOTE_PORT`도 변수가 될 수 있다. stack은 네 포트만 접속 사전검사(`run_game_stack.js:22,44`)하며 hub에는 그러한 사전검사가 없다. 확인 후 점유 경합은 여전히 가능하다. 특히 hub는 8000의 기존 서버에 요청하거나 finally에서 stop 요청을 보낼 수 있으므로 소유 검증 전 실행해서는 안 된다.
- `CLASSROOM_PUBLIC_HOST=127.0.0.1`은 표시 주소 설정이고 주 서버 바인딩은 `start_server.py:704`의 `""`다. 네트워크 격리도 별도 확인이 필요하다.
- 두 스크립트는 자신이 생성한 launch 핸들에 종료 신호를 보내며, stack의 Linux 자식 kill 분기는 PID와 부모를 확인한다(`run_game_stack.js:100–105`). Hub finally는 소유 확인 없이 HTTP stop을 보내므로 포트 선점과 충돌에 특히 취약하다. 정상 종료 확인 후에도 식별되지 않은 PID를 강제 종료하지 않는다. test temp 디렉터리 삭제 및 결과 파일 작성은 두 스크립트 자체의 동작이다.

## 방법과 한계
- 코드 질문 전 `graphify query`를 수행하고 지시된 테스트·런처·서버 및 그래프가 가리킨 런타임/레지스트리, 런타임이 가리킨 게임 엔트리와 vote 서버를 정적으로 검토했다. 데이터 파일, DB, 비밀, 설정 내용은 열지 않았다.
- 실제 통합 검사·서버 실행, 설치, 네트워크/포트 확인, 수정 또는 운영 자료 접근은 하지 않았다. 이 보고서만 작성했다. 입력상 의존성 상태나 현재 포트 상태를 독립 검증하지 않았다.
