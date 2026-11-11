# 안정화 후속 실행·검수 기록

기준 HEAD는 `dcb1cbc736580bb5de5738b5ab13362d6049a668`이며 변경은 작업 트리에 있다. 앞선 [1차 결과](stabilization-status-2026-11-09.md)를 보존하고, 이번 후속 결과를 구분한다. Codex Terra 6.1 High가 파일 범위를 나눠 작업했고 총괄이 변경과 실행 결과를 검수했다.

## 확인한 원인과 변경

- Foundation/curriculum의 준비 신호 대기를 `tests/browser_fixture_server.js`로 통합했다. 분할된 stdout의 `TEST_READY`를 인식하고 종료·실패·시간 초과 정보를 기록하며 임시 리스너를 정리한다. 실제 이전 시간 초과가 신호 분할 때문이었다는 증거는 없다.
- 시간 초과 실행의 Python 스택에서 준비 전 DB 초기화·학생 생성이 계속되고 있음을 확인했다. 같은 35명 fixture가 작업 드라이브의 두 경로에서는 24.295/27.528초, OS 임시 경로에서는 8.927초에 준비됐다. 한 번씩의 측정이므로 일반적인 성능 비율을 보장하지 않는다. 두 러너의 고유 fixture/프로필만 `os.tmpdir()`로 이동했다. 학생 수·해시·서비스 트랜잭션·30/45초 제한·결과 경로는 유지했다.
- Foundation의 수업 종료, curriculum의 단계별 예시 적용에 필요한 앱 확인 대화상자 조작을 테스트에 추가했다. 화면의 실제 확인 동작을 따르며 검사 조건은 유지한다.
- 루트 `.graphifyignore`에 생성 산출물 `/.mece/runs/`만 제외했다. 도구의 실제 제외 판정으로 프로필·생성 HTML 제외와 셀 작업 지시 유지를 확인했다. 코드·런타임 자산은 제외하지 않았다.
- 첫 오프라인 자동 전송 시나리오는 암호화 초안이 실제 전송 대기 상태가 된 것을 확인한 뒤 브라우저를 재시작한다. pending 없는 초안의 수동 복원 시나리오는 유지한다. 교사 초기 설정과 키보드 메뉴 탐색을 명시해 foundation의 복구·권한 검사 진입을 안정화했다. 포인터 메뉴 검사는 browser35의 별도 책임으로 유지한다.
- 비동기 대기 결함을 빈 브라우저 페이지에서 확인했다. 로컬 Playwright 1.62.1의 `waitForFunction`은 Promise를 반환하는 조건이 첫 평가에서 false여도 결과 false로 끝났다(호출 1회). 동일 조건의 `expect.poll`은 2회 확인 후 true로 완료됐다. Foundation의 해당 7곳을 기존 30초 제한의 비동기 polling으로 교체했다. CI 1.64.0에서 동일 결함을 재현한 것은 아니다. [최소 재현](../../.mece/runs/STAB-W0B-FIXTURE-20261109/async-wait-probe-fixed/wait-for-function-probe.json), [공식 비동기 polling 안내](https://playwright.dev/docs/test-assertions#expectpoll).
- 브라우저 종료 시 재현된 JSON 응답의 연결 중단은 `서버/start_server.py`에서 `BrokenPipeError`·`ConnectionResetError`·`ConnectionAbortedError`만 처리한다. 일반 I/O와 직렬화 오류는 전파하며 정상 응답의 헤더·한글 본문 길이를 유지한다. Curriculum은 자식 `close`와 stderr 종료까지 기다리고, 늦은 오류·비정상 종료도 최종 실패에 반영한다.
- 새 준비 신호 단위검사를 README 및 기존 CI Node 단계에 연결했다. 제품 변경은 위 응답 처리에 한정한다. 새 패키지 설치, 운영 자료 접근, 배포·커밋·푸시는 하지 않았다.

## 검증 결과

환경은 Windows, Node 24.16.0, Python 3.12.9, 번들 Playwright 1.62.1, Chrome 157.0.8103.38이다. Linux CI의 결과와 구분한다. 브라우저는 합성 계정과 별도 DB/프로필만 사용한다.

| 검사 | 결과 | 증거 |
|---|---|---|
| README Node 10파일 | 126/126 통과, 실패·skip 0 | 최종 로그 `.mece/runs/STAB-W0B-FIXTURE-20261109/node-suite-permitted.log`(로그 파일은 git에서 제외되어 원래 작업 폴더에만 있음). 샌드박스 실행의 125 통과·1 소켓 제한 skip 후 허용된 환경에서 재검증 |
| 작업 경로 fixture 추적 | 24.295/27.528초 준비, 정상 종료 | [두 경로 측정](../../.mece/runs/STAB-W0B-FIXTURE-20261109/trace-startup/result.json) |
| OS 임시 경로 fixture 추적 | 8.927초 준비, 정상 종료 | [측정 결과](../../.mece/runs/STAB-W0B-FIXTURE-20261109/trace-system-temp/result.json) |
| HTTP 응답 단위검사 | 3/3 통과 | 실제 응답 메서드에 합성 handler 적용. 연결 종료 12개 subtest, 정상 응답·예상 밖 오류 전파 포함. 전체 네트워크 통합을 대체하지 않음 |
| Foundation | 원래 runner에서 10개 시나리오 통과, 오류 0 | [최종 결과](../../.mece/runs/STAB-W0B-FIXTURE-20261109/verified-async-foundation/foundation-browser.json). 계측 실행의 10개 통과와 중복 합산하지 않음 |
| Curriculum | 4개 시나리오 통과, 종료 후 오류 0 | [최종 결과](../../.mece/runs/STAB-W0B-HTTP-20261109/final-curriculum/curriculum-browser.json) |
| graphify 갱신 | 최종 코드 반영 및 HTML 복구 정상 종료 | [검증 기록](../../.mece/runs/STAB-W0B-GRAPH-20261109/recovery-result.json): 42,373 nodes / 90,947 edges / 1,809 communities, 중복 노드 ID·끊어진 참조 0 |

다음 명령은 새 helper 회귀를 포함한다. helper의 4개 검사는 126개에 포함되며 중복 합산하지 않는다.

```powershell
node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_essay_offline.js tests/test_student_service_worker.js tests/test_picture_password_ui.js tests/test_firebase_cloud_ui.js tests/test_app_launcher.js tests/test_game_hub.js tests/test_game_gateway.js tests/test_browser_fixture_server.js
```

35-browser의 19단계 통과는 1차 실행 결과이며 이번 실행에서 다시 수행하지 않았다. README가 제외한 3초 로그인 성능 목표를 W0 완료의 추가 차단 조건으로 삼지 않는다.

초기 추적은 초기화 지연, 대화상자 누락, 실제 비동기 대기가 아닌 검사 코드를 단계별로 구분했다. 비동기 대기 교체 전 foundation의 일부 실행은 첫 복구 값 또는 교사 로그인 전환에서 실패했다. 이 기록은 보존하며 그때의 결과를 제품 데이터 유실로 단정하지 않는다. 최종 실행에서는 전송 대기·복구·서버 버전·화면 본문을 모두 확인했다. 교사 로그인 실패의 개별 인과까지 독립적으로 재현한 것은 아니다.

수정된 JavaScript 구문, diff 공백, 유지보수 문서 10개의 로컬 링크를 확인했다. 서버 단위검사는 실제 메서드를 추출해 실행하며 소켓이나 실제 데이터를 열지 않는다. 정상 HTTP 경로는 합성 서버를 사용하는 최종 교육과정 브라우저 검사에서 함께 확인했다.

그래프는 첫 정상 갱신 뒤 마지막 수정 반영 중 Windows 종료 코드 `-1073741819`로 중단됐다. 진단 추적을 뺀 기본 `graphify update .`를 허용된 일반 실행 환경에서 다시 실행해 종료 코드 0과 오래된 HTML 복구를 확인했다. 새 HTTP 검사 노드 13개와 `waitForAsync()` 노드가 포함되고 실제 query가 해당 소스 위치를 반환한다. 설치된 SQL parser 부재로 SQL 2개와 도구가 심볼을 모델링하지 않은 코드 35개는 심볼이 나오지 않았다. 이를 미사용 코드의 증거로 취급하지 않으며 추가 설치·LLM 의미 분석은 하지 않았다.

## 남은 경계

게임 통합 검사는 의존성 누락 외에도 자료·프로세스 격리 문제가 확인됐다. `VOTE_DB_PATH`가 없으면 기존 투표 DB를 사용할 수 있고, 일부 게임 자료 경로도 저장소 하위로 지정된다. 자동 설치, 상속된 cloud 환경, 고정 포트와 종료 요청의 소유권을 포함해 격리된 실행본에서 검증해야 한다. 실제 자료는 열지 않았다. [게임 조사 보고서](../../.mece/cells/STAB-W0B-GAME-20261109/REPORT.md)를 따른다.

전체 Python·TLS·Firebase emulator·Docker·최종 후보 SHA의 패키지와 원격 CI 검증은 이 후속 실행의 성공으로 대체하지 않는다. W0 전체 완료 전 W1 문항 규칙 추출과 사용 여부가 확정되지 않은 코드 삭제는 시작하지 않는다.

셀 근거: [fixture](../../.mece/cells/STAB-W0B-FIXTURE-20261109/REPORT.md), [curriculum](../../.mece/cells/STAB-W0B-CURRICULUM-20261109/REPORT.md), [HTTP 종료 처리](../../.mece/cells/STAB-W0B-HTTP-20261109/REPORT.md), [graph](../../.mece/cells/STAB-W0B-GRAPH-20261109/REPORT.md).
