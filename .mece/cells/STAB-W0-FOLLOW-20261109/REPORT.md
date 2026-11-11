# STAB-W0-FOLLOW-20261109 보고서

## 최종 변경

- 네 후속 runner (`tests/run_foundation_browser.js`, `tests/run_curriculum_browser.js`, `tests/run_game_hub_browser.js`, `tests/run_game_stack.js`)가 browser35와 같이 `TEST_RESULT_DIRECTORY`를 결과 디렉터리로 사용한다. 미설정 또는 빈 문자열이면 기존 `tests/device-results`이며, 상대 경로는 실행 작업 디렉터리 기준이고 절대 경로도 지원한다. 기존 mkdir은 선택한 결과 경로를 생성한다.
- foundation/curriculum은 로그인 폼 내부 role/name `로그인`을 선택한다. 총괄이 browser35에서 기존 `#login-form button`이 보기 보조 버튼과 로그인에 모두 일치하는 strict failure를 재현했다.
- foundation의 학생 로그인·재로그인·일회용 QR 입장 및 curriculum의 학생 로그인과 새로고침 후 browser35의 `goStudentHome` 패턴으로 Metro 시작화면 또는 과제 목록을 기다리고, 필요한 경우 실제 `과제 목록` 타일을 클릭해 기존 heading을 확인한다.
- curriculum의 기존 문제 재수정은 `학생용_프로그램/essay.js`의 `problemView()`가 제목을 `strong`으로 표시하고 행의 별도 `수정` 버튼을 제공하는 현행 UI에 맞춰, 제목이 있는 `.problem-row`의 `수정` 버튼을 클릭한다. 기존 과제 스냅샷 assertion은 유지한다.

fixture 임시 경로, 포트, 제품 코드, assertion은 변경하지 않았다. force, DOM click, timeout 증가는 없다. 게임 runner에는 해당 로그인 폼 선택자가 없었다.

## 근거와 검증

`graphify query`로 runner 경로와 `problemView()`를 찾고 해당 선언 및 UI를 읽기 확인했다. browser35의 결과 경로, 학생 화면 및 문제 수정 접근 패턴을 대조했다. 최초 출력 격리만 수행했을 때 diff는 네 줄이었으며, 이후 승인된 로그인·화면 진입 대응을 추가했다. 실제 브라우저 실행은 총괄 담당으로 이 셀에서는 실행하지 않았다. 실제 경로 및 시나리오 결과, 의존성·포트 가용성은 총괄 검증 대상이다. graph 갱신은 총괄이 수행한다. 설치, 운영 데이터 접근, 배포, commit, push는 하지 않았다.

## curriculum 미리보기 실행 실패 조사

총괄 실행 결과 `curriculum-browser.json`은 미리보기 클릭 때 버튼 불안정·DOM 분리 후 timeout, checks 빈 목록이었다. `essay-curriculum.js`의 파일 `change`는 미리보기 영역만 비우며 버튼을 제거하지 않는다. 반면 `essay-setup.js`의 임시 저장은 비동기 저장 뒤 `render('dashboard')`를 완료하고 알림을 표시한다. 테스트는 이전에 저장 클릭 직후 메뉴 이동을 시작해, 늦은 대시보드 렌더가 교육과정 화면을 교체할 수 있다. 이는 관찰 및 소스에 근거한 유력한 경합 가설이며 실행으로 확정되지는 않았다. 테스트에 저장 완료 알림 대기를 추가해 실제 사용자 완료 상태 뒤 메뉴로 이동한다. 미리보기, 두 동의, 출처, 스냅샷 검증 및 기존 assertion을 유지하며 force·skip·timeout 증가는 없다. 수정 후 실행은 총괄 담당이다.

총괄의 curriculum 재실행에서 임시 저장 이후 대시보드 메뉴가 viewport 밖이어서 첫 메뉴 클릭이 실패했다. foundation/curriculum의 `openTeacherMenuItem`은 `body.teacher-dock`이 있을 때만 사용자의 Home 키 입력 후 `scrollY===0`과 dock 숨김 해제를 기다린다. 편집 화면에서는 Home을 누르지 않는다. browser35와 동일한 사용자 경로이며 강제 클릭이나 시간 연장은 없다. 재실행은 총괄 담당이다.

총괄의 foundation 진단을 반영해 오프라인 안내를 닫고 입력값 일치와 해당 과제의 비어 있지 않은 ciphertext 레코드를 확인한다. 수동 보관본 복원과 충돌 비교 저장은 실제 확인 대화상자를 승인한다. 응답 유실은 서버에 기록된 본문·버전과 pending 기록 존재를 확인한 뒤 재시작 자동 동기화에서 pending 제거, 동일 서버 버전·본문과 화면 본문을 검증한다. 원래 복원·충돌·암호화 검증 목적은 유지한다. 진단 및 전체 재실행은 총괄이 수행하며 이 셀은 미실행이다.

진단4에서 pending 없는 초안과 pending 실패 초안 모두 재시작 후 자동 동기화됨을 확인하여 첫 초안은 보관본 제거·서버 version 1/본문·화면 본문으로 검증하도록 갱신했다. 앞 절의 수동 복원 확인은 충돌 시나리오로 이동했다. 409 후 pending 없는 로컬 초안의 존재를 확인하고 재시작한 다음 서버의 다른 창 version/body가 유지됨을 검사하며, 보관본 불러오기 확인 후 다시 409를 발생시켜 오류 안내를 닫고 비교·명시적 rebase를 수행한다. 최종 version `writtenVersion+2` 및 본문 검사는 유지한다. 이 충돌 재시작 경로는 코드 기반 설계이며 총괄 실행 전이다.

curriculum의 개정판 보관은 `essay-curriculum.js`의 앱 확인 대화상자에서 `보관` 승인이 필요하므로 이를 실제로 누른 다음 다시 사용 버튼과 기존 snapshot assertion을 확인하도록 보완했다. 총괄이 실행한다.

## 총괄 실행 현황

- 최초 foundation 실행은 2개 checks 후 수동 복원 버튼을 찾지 못해 실패했다. 별도 합성 diagnostic4는 안내 확인 후 초안과 pending 응답 유실의 재시작 시 서버 본문·version 1 보존 및 자동 동기화를 확인했다. 이 진단은 전체 foundation 통과가 아니다.
- 수정 후 총괄의 `foundation-fixed`, `foundation-final` 두 재실행은 모두 fixture startup timeout으로 checks 0, 미완료다. 기존 30초 기준을 늘리지 않았으며 no-heavy 재시도도 같았다. 수정된 foundation 전체 통과는 확인되지 않았다.
- `curriculum-final`은 이 기록 시점에 실행 중으로 결과 대기다. 최종 결과와 통합 판단은 총괄이 기록한다.

## 최종 총괄 실행 결과 추가

curriculum-final도 fixture startup timeout(checks 0)으로 종료됐다. 결과는 `.mece/runs/STAB-W0-FOLLOW-20261109/curriculum-final/curriculum-browser.json`. foundation-final과 함께 전체 실행 검증 미완료로 유지한다. 총괄은 마지막 수정본 runner 5개의 `node --check`와 diff whitespace 검사를 통과시켰다. 구문 성공은 브라우저 시나리오 통과를 뜻하지 않는다. 최종 판정 및 다음 조건은 `docs/maintenance/stabilization-status-2026-11-09.md`와 `.mece/SYNTHESIS.md`를 따른다.
