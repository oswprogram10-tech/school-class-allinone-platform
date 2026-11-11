# STAB-W0B-HTTP-20261109 보고서

## 근거와 변경
합성 브라우저 실행에서 성공 판정 뒤 브라우저 종료 중 서버 stderr에 연결 중단 오류가 도착했다. `game_api.py:57`은 공통 `ClassroomHTTPHandler.json_response`를 호출하며 기존 응답은 `end_headers`/본문 write의 중단을 처리하지 않았다. 총괄에게 구체 diff를 사전 보고하고 승인을 받았다.

- `서버/start_server.py`의 `json_response`만 변경: JSON을 우선 직렬화하고 응답 상태·헤더·본문 출력 중 BrokenPipeError, ConnectionResetError, ConnectionAbortedError만 잡아 `close_connection=True`로 설정한다. 다른 예외는 전파한다. 직렬화 실패 시 헤더 작성 전 실패한다.
- 새 `tests/test_http_response_disconnect.py`: 서버 모듈을 import하거나 소켓을 열지 않고 실제 메서드를 AST에서 추출해 합성 handler로 실행한다. 정상 상태/추가 헤더/한글 UTF-8 본문 및 Content-Length, 상태·헤더·헤더 종료·본문 각각의 3종 연결 중단, 다른 OSError와 직렬화 TypeError 전파를 확인한다.
- `tests/run_curriculum_browser.js`: 자식 생성 직후 `close` 이벤트를 구독하고 cleanup에서 표준 스트림 종료까지 기존 10초 제한으로 기다린다. 시간 초과는 errors에 남기며 기존처럼 소유한 자식만 종료 시도한다. cleanup 후 errors가 하나라도 있으면 `passed=false` 및 실패 exitCode로 기록한다. 검사 내용을 숨기지 않는다.

## 검증과 제한
`python -B -m unittest discover -s tests -p test_http_response_disconnect.py`: 3개 테스트 통과(연결 예외 12개 subtest). `node --check tests/run_curriculum_browser.js` 통과. 추적 파일 `git diff --check` 공백 오류 없음. 신규 파일 `git diff --no-index --check`는 공백 오류 없이 새 파일 차이로 종료 코드 1 및 LF→CRLF 알림. 브라우저/서버/실제 네트워크/DB 검사는 수행하지 않았다. 브라우저 전체 재검증 및 graph 갱신은 총괄 담당이다. cleanup 시간 제한 이후에 도착할 수 있는 신호는 시험하지 않았고 제한 초과 자체를 실패로 기록한다.

## 후속: 자식 종료 상태와 기존 검사 후보
총괄 검수 후 runner의 `close(code, signal)`을 보존하도록 바꾸었다. 스트림 종료 후 code가 0이 아니거나 signal이 있으면 stderr 유무와 관계없이 errors에 기록해 실패시킨다. 기존 10초 제한을 유지한다. `node --check`와 추적 파일 `git diff --check` 통과. 이후 소스를 동결했으며 브라우저 전체 검사는 총괄 담당이다.

기존 graph query에서는 `tests/test_classroom_server.py`의 Handler와 `tests/test_server_game_pipeline.py`가 관련 후보로 나타났다. 실제 이 두 파일의 특정 테스트가 이번 `json_response` 경로를 호출하는지는 확인되지 않았으므로, 기존 HTTP 회귀라고 단정하지 않는다. 직접 근거가 있는 최소 검사는 이번 `python -B -m unittest discover -s tests -p test_http_response_disconnect.py`이며 이미 3개 통과했다. 필요 시 총괄이 위 후보 범위를 확인해 추가 실행 여부를 선택할 수 있다. 새 소스 범위를 추가 탐색하거나 추가 검사는 실행하지 않았다.
총괄 최종 실행 확인: 단위3/3 및 .mece/runs/STAB-W0B-HTTP-20261109/final-curriculum/curriculum-browser.json의4시나리오/errors0/passed=true/exit0. 실제 합성 HTTP 정상응답 및cleanup 최종판정 검증 완료.
