# STAB-W0B-FIXTURE-20261109 결과

## 근거와 한계

`graphify query "fixture startup readiness device_server foundation curriculum browser runner"`를 먼저 실행했다. `tests/device_server.py`는 합성 DB와 fixture 생성 및 서버 바인딩 후 flush한 `TEST_READY`를 stdout으로 출력한다. 기존 foundation/curriculum 러너와 성공한 별도 진단은 각각 수신된 개별 stdout chunk에 마커 전체가 있는지만 검사했다. 따라서 마커가 chunk 경계에 걸리면 준비된 서버를 놓칠 수 있다. 단, 실제 실패 당시 chunk 기록이 없어 과거 30/45초 timeout이 이 결함 때문인지는 확인되지 않았다. 이 셀에서는 소켓이나 브라우저를 실행하지 않았으므로 실제 startup 시간과 end-to-end 복구는 root 검증이 필요하다.

총괄의 별도 합성 port 0 측정에서 준비까지 20.135초, 마커는 하나의 완전한 stdout chunk, 프로세스 종료 코드는 0이었다. 이는 해당 측정의 결과이며 이전 timeout이 chunk 분할로 생겼다는 증거는 아니다. 총괄의 foundation 실행은 8개 검사 후 수업 종료 클릭 다음 완료 문구를 기다리다가 timeout했다. `학생용_프로그램/essay-foundation.js`는 종료 요청 전에 `appConfirm`과 `종료하기` 버튼을 요구하므로 테스트에 해당 사용자 확인 단계를 추가했다. 수정 후 브라우저 재실행은 총괄이 담당한다.

총괄이 이후 두 러너를 재실행한 결과 foundation 30.011초, curriculum 45.015초에 stderr 없이 startup timeout하고 각각 checks 0이었다. 따라서 marker 분할 처리만으로 해당 실패는 해결되지 않았다. 원인 추적을 위해 이 셀의 `trace_device_server.py`와 `trace_startup.js`를 작성했다. 두 합성 경로에서 순차 실행하며 Python stack을 10초마다 기록하도록 구성했고 구문만 검증했다. 실행과 해석은 총괄이 담당한다.

총괄이 실행한 추적의 결과(`.mece/runs/STAB-W0B-FIXTURE-20261109/trace-startup/result.json`)는 `.mece/runs`와 `tests/tmp` 경로에서 각각 24.295초, 27.528초에 준비됐고 양쪽 모두 정상 종료했다. 스택 샘플은 `EssayService`의 `game_content_local initialize_features`, 학생 credential digest, `essay_store` connection commit 등 초기화 지점을 보여준다. 단일 실행에서 진행 중인 스택이므로 앞선 timeout의 원인이나 특정 단계의 병목으로 확정할 수 없다.

후속 제안: 지연이 반복되면 `device_server.py`에 명시적으로 켜는 startup 단계별 경과 시간 진단을 추가하는 것이 유용하다. 기본 출력과 동작은 유지하고 합성 초기화 단계명과 경과 시간만 기록하여 느린 단계의 반복 여부를 비교한다. 보안 해시나 학생 수를 줄이거나 timeout만 늘리는 방식은 사용하지 않는다. 이 제안은 아직 구현하지 않았다.

총괄의 동일 foundation spawn 인자·포트·30초 제한 진단(`.mece/runs/STAB-W0B-FIXTURE-20261109/exact-trace-foundation/foundation-browser.json`)에서는 10초 스택이 `GameContentLocal.initialize_features`, 20초와 30초 스택이 `EssayStore.connection`의 commit 및 `EssayService.student`를 거쳐 35명 fixture 생성 중이었다. 준비 전 초기화·생성 지연을 직접 관측했으나 스택 표본만으로 단일 원인을 확정할 수 없다. 이는 의도적으로 faulthandler 진단 stderr를 러너의 `errors`에 모으는 진단용 실행이며, 해당 stderr를 제품 오류로 판정하지 않는다.

좁은 코드 검토: 학생 1명 생성은 서비스의 소유권 검사, 고유 ID·무작위 자격증명 생성 및 실제 digest, 사용자·학급 소속·감사 기록을 하나의 `BEGIN IMMEDIATE` 트랜잭션에서 커밋한다. 현행 테스트 fixture도 실제 `EssayService.student`를 호출한다. 안전한 첫 후보는 총괄이 진행 중인 OS 임시 디렉터리와 저장소 경로 실측 결과를 바탕으로 **합성 fixture DB 위치만** 조정하는 것이다. 그러면 제품 코드, 학생 수, 해시, 서비스 트랜잭션은 유지된다. 다만 프로필/fixture 파일과 checkpoint·정리·백업 경로 및 격리 범위의 호환성 검증이 필요하므로 실측 전에는 제안에 그친다. raw SQL 일괄 삽입이나 service connection monkeypatch는 실제 서비스의 소유권/감사/트랜잭션 경계를 우회하므로 권하지 않는다. 병목을 입증하지 않은 병렬 처리나 임의 timeout 확대도 제안하지 않는다. 이 검토에서는 DB 내용을 열거나 시험을 실행하지 않았다.

총괄의 동일 35명·30초 제한 OS 임시 디렉터리 측정(`.mece/runs/STAB-W0B-FIXTURE-20261109/trace-system-temp/result.json`)은 준비 8.927초와 정상 종료였다. 앞선 D 경로 측정 24.295/27.528초 및 실제 30초 초과와 비교하여, 승인에 따라 foundation/curriculum의 고유 fixture 및 브라우저 profile 디렉터리를 OS 임시 디렉터리 아래에 생성하도록 바꿨다. 결과 경로, device_server 및 checkpoint, 학생 수, 해시, 트랜잭션, timeout, assertion은 유지했다. 기존 임시 폴더는 삭제하지 않았다. 변경 후 실제 브라우저 검증은 총괄에게 남았다.

총괄의 OS 임시 경로 foundation 재실행은 startup 통과 후 두 검사에서 성공했으나, 재시작 후 textarea가 기대 답안이 아니라 빈 문자열이어서 실패했다. 서버 상태가 그 전에 조회되지 않았으므로 유실 여부는 미확정이다. 관련 코드에서 `ready()`는 키 준비 여부이고, 시작 시 pending 동기화는 화면 렌더와 별도로 실행되며, 응답 성공 후 revision 일치 로컬 기록을 제거한다. `list()==0`만으로 화면과 서버의 상태를 단정할 수 없다. 셀 전용 `diagnose_restart.js`는 원본 runner를 메모리에서 계측하여 종료 전, 재시작, 빈 목록, 답안 열기 시점의 로컬·서버·화면 일치 여부를 기록한다. 구문 검사만 마쳤으며 root가 실행한다. 계측 자체가 타이밍을 바꿀 수 있다.

총괄 계측에서는 종료 전 입력과 일치하는 로컬 초안의 pending이 false였고, 재시작 시 서버 version 1·답안 일치·동기화 알림과 빈 로컬 목록이 관측됐으며 답안 화면 입력도 일치했다. 중간 API 조회가 타이밍에 영향을 줄 수 있다. 코드상 입력은 로컬 초안을 즉시 보관하지만 5초 debounce 후 `save()`가 pending 요청을 생성한다. 시작 시 자동 동기화는 pending 초안만 대상으로 하므로 아직 pending이 없는 보관본은 복구 UI에서 제공된다. 자동 동기화와 화면 렌더는 독립적이고 답안 화면은 열 때 서버 detail 스냅샷을 사용하므로, 동기화 중 과제 진입 시 오래된 내용을 표시할 가능성이 있지만 이번 자료만으로 최초 실패의 원인으로 확정되지 않는다. 자동 동기화 시험에서 pending을 확인하려면 pending 없는 초안의 재시작 복구를 별도로 보존해야 시나리오가 사라지지 않는다. 소스 수정은 하지 않았다.

승인에 따라 자동 전송 큐 재시작 시나리오는 암호문 확인 후 해당 과제와 원문이 pending에 들어갔음을 조건 대기한다. 최초 암호화 초안은 제출이 아님을 주석으로 명시했고, 목록 제거·화면/서버 원문·버전 1 검증과 이후 충돌 시 pending 없는 초안의 프로필 재시작·복구 UI·원문 검증은 보존했다. `node --check`, `git diff --check`, 진단 anchor 검사가 통과했다. 전체 브라우저 재검증은 총괄 담당이다.

계측 실행의 교사 메뉴 실패는 setup 초기 화면 및 메뉴 상태를 함께 확인해야 한다. 실제 `start()`는 workspace 표시 뒤 설정을 조회하고 최초 계정을 setup으로 전환한다. `teacher-dock`은 dashboard hero에서 설정되며 메뉴 배치는 열리는 순간의 class를 사용하고, pointerleave 후 메뉴가 닫힐 수 있다. 기존 helper의 1회 class 검사는 최종 화면 안정성을 보장하지 않지만 이것이 실제 가림의 원인인지는 확정되지 않았다. 제안은 setup의 사용자용 임시 저장 버튼과 완료 안내로 dashboard에 진입한 후 메뉴의 실제 키보드 탐색을 이용하는 것이다. helper 수정 전 총괄 검토를 요청했다.

총괄 승인에 따라 최초 합성 교사 로그인은 초기 설정의 임시 저장과 완료 안내를 거치고, 메뉴 helper는 보이는 trigger의 실제 포커스, ArrowDown으로 열림(`aria-expanded`), 보이는 대상과 방향키 포커스, Enter 선택을 확인한다. 강제 클릭이나 대기시간 증가는 사용하지 않았다. foundation은 권한·복구 흐름을 검증하며 포인터와 dock 회귀는 기존 browser35 범위다. 수정 후 구문·diff·진단 anchor 검사는 통과했으며 실제 재실행은 총괄이 담당한다.

총괄의 후속 두 실행(`queued-foundation`, `.mece/runs/STAB-W0B-HTTP-20261109/final-foundation`)은 모두 6개 검사 후 첫 교사 로그인에서 `#auth` 숨김 5초 대기 실패했다. 메뉴 helper나 설정 조작 전에 발생했으며 원인은 미확정이다. 셀 전용 `diagnose_teacher_login.js`는 기존 러너를 메모리에서만 계측하고 검사를 보존하며, 교사 로그인 응답 상태와 실패 메시지, 실패 시 화면 상태와 입력 마스킹 스크린샷을 지정된 결과 디렉터리에 기록한다. 자격증명 및 토큰은 기록하지 않도록 마스킹하며 URL의 query/fragment를 제거한다. 구문과 anchor만 검사했고 실제 브라우저 실행은 총괄이 담당한다.

총괄의 설치 Playwright 소스 검토에서 `waitForFunction`의 predicate 반환 Promise를 조건 판단 전에 await하지 않을 가능성이 드러났다. foundation에는 Promise를 반환하는 해당 대기 7곳이 있다. 셀 전용 `wait_for_function_probe.js`는 제품/서버 없이 about:blank에서 async 및 sync 조건이 각각 false 후 true가 될 때 반환값과 호출 횟수를 비교한다. 이 셀에서는 구문 검사만 수행했다. 설치된 `playwright/test`의 `expect.poll` export는 require로 확인했지만 실제 async polling은 미검증이다. 교사 진단 실행은 앞선 오프라인 2개 검사 직후 실패해 교사 로그인까지 도달하지 못했다.

총괄이 실행한 로컬 Playwright 1.62.1 about:blank 재현에서는 비동기 조건이 false, 1회 호출로 종료하고 동기 조건은 true, 2회 호출이었다(`.mece/runs/STAB-W0B-FIXTURE-20261109/async-wait-probe/wait-for-function-probe.json`). CI의 Playwright 1.64.0에서는 이 현상을 재현하지 않았으므로 동일 동작이라고 단정하지 않는다. 승인에 따라 foundation의 Promise 반환 대기 7개를 `expect.poll(()=>page.evaluate(...),{timeout:30000}).toBe(true)` 공통 helper로 전환했다. 동기 대기, 기존 조건과 assertion, pending 전제 및 학생 수는 유지했다. [Playwright 공식 expect.poll 문서](https://playwright.dev/docs/test-assertions#expectpoll)는 비동기 함수를 반복 평가하는 사용법과 timeout을 설명한다. 기존 설치의 `playwright/test`를 사용했고 설치는 하지 않았다. probe에 `expect.poll` 비교도 추가했으며 실제 실행은 총괄이 담당한다. `node --check`, diff 확인 및 두 진단 wrapper anchor 확인은 통과했다.

## 변경

- `tests/browser_fixture_server.js`: 한정된 tail로 분할 marker를 판독하고, 실패에 경과 시간과 최대 4096자의 stderr 및 exit/error 정보를 포함한다. 준비/실패 후 타이머와 임시 리스너를 해제한다.
- `tests/run_foundation_browser.js`, `tests/run_curriculum_browser.js`: 기존 startup 대기를 공통 helper로 교체했다. 각 제한 시간 30초/45초, 기존 stderr 기록 정책, 종료 절차 및 브라우저 assertion은 유지했다. 기존 다른 변경은 보존했다.
- foundation 러너에서 실제 수업 종료 확인 대화상자의 문구와 `종료하기`를 확인·클릭한 뒤 기존 완료 및 백업 검증을 계속한다.
- `tests/test_browser_fixture_server.js`: 소켓 없는 합성 이벤트로 첫 chunk, 분할 marker, child exit/error, 이미 종료된 child, timeout 및 리스너 해제를 검증했다.
- 총괄이 범위를 확대한 후 `.github/workflows/essay-regression.yml`의 기존 Node 검사 목록과 `README.md` 개발 검증 Node 명령에 새 단위검사를 등록했다. CI 잡, 권한, 게시 조건 및 버전은 변경하지 않았다.
- `tests/device_server.py`는 변경하지 않았다.

## 수행 검증

- `node --test tests/test_browser_fixture_server.js`: 4/4 통과.
- `node --check tests/browser_fixture_server.js`, `node --check tests/run_foundation_browser.js`, `node --check tests/run_curriculum_browser.js`: 통과.
- `git diff --check -- tests/run_foundation_browser.js tests/run_curriculum_browser.js tests/browser_fixture_server.js tests/test_browser_fixture_server.js`: 통과. 신규 미추적 파일은 해당 명령의 diff 검사 대상이 아니므로 위 구문/단위검사와 함께 확인했다.

이 셀에서 브라우저와 실제 child를 실행하지 않았으며, 수정된 수업 종료 확인 흐름의 브라우저 재검증은 미완료다. graphify 갱신은 지시에 따라 root에 위임했다. 설치, 운영 데이터 접근, 배포, 커밋, 푸시는 하지 않았다.
총괄 최종 실행 확인: async-wait-probe-fixed에서 expect.poll true/2회, 원래 runner verified-async-foundation에서10시나리오/errors0/exit0. README Node126/126/skip0. 상세 결과 경로는 docs/maintenance/stabilization-followup-2026-11-09.md 참조. 제품 수정 없이 조건대기7곳을 실제 비동기 polling으로 보완했으며 앞선 실패원인 모두를 개별 인과로 확정한 것은 아니다.
