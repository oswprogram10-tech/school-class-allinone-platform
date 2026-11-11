# STAB-W0-CI-20261109 보고서

상태: 합성 브라우저 회귀 통과. 총괄이 샌드박스 외부에서 원본 CI 실패를 재현하고 수정본을 검증했다.

## 조사

- `graphify query "tests run_browser_35 browser launch options viewport click failure"`를 먼저 실행했다.
- CI 입력에 기록된 오류는 `tests/run_browser_35.js:112`의 `과제·평가` 버튼이 뷰포트 밖에 있다는 것이다. 총괄의 원본 실행에서도 같은 위치와 메시지로 실패했다.
- 현재 `학생용_프로그램/essay.js`의 `teacherSiteHero` 스크롤 핸들러는 아래로 스크롤하면 `teacher-dock-hidden`을 추가한다. `학생용_프로그램/essay.css:6241`은 이 상태의 교사 헤더를 화면 아래로 이동하고 입력을 차단한다. 검사에서 대시보드 하단의 도구 버튼을 클릭한 직후 메뉴를 클릭하므로 이 동작이 원인일 가능성이 있다. 실제 렌더링 확인이 필요하며 확정된 원인이 아니다.

## 실행과 결과

- `TEST_RESULT_DIRECTORY=.mece/runs/STAB-W0-CI-20261109/repro/results`, `TEST_FIXTURE_DIRECTORY=.mece/runs/STAB-W0-CI-20261109/repro/fixture`, `TEST_PORT=18766`으로 `node tests/run_browser_35.js`: Playwright 모듈을 찾지 못해 서버 시작 전 종료.
- 설치 없이 Codex 번들 Node 패키지 경로를 `NODE_PATH`에 지정해 같은 명령을 재실행: Chromium 157.0.8103.38이 시작됐으나 교사 로그인 페이지에서 `net::ERR_NETWORK_ACCESS_DENIED`. 결과는 `.mece/runs/STAB-W0-CI-20261109/repro/results/browser-35-results.json`. 합성 서버와 독립 fixture만 사용했다.
- 샌드박스 외부 재실행은 총괄에 요청했다. 설치, 운영 데이터 접근, 배포, push, commit은 하지 않았다.
- 총괄이 격리 포트 18767과 `.mece/runs/STAB-W0-CI-20261109/repro-permitted/{fixture,results}`를 사용해 원본을 재실행: exit 1, 112행 버튼이 뷰포트 밖이라는 재시도 55회, 완료 단계 없음.
- 테스트에서 도구 패널을 닫고 키보드 Home으로 대시보드 상단에 돌아가 독이 표시될 때까지 기다리도록 했다. 기존 메뉴 클릭, 닫힘·inert·초점 및 짧은 화면 검사는 유지했다. `git diff --check -- tests/run_browser_35.js` 통과.
- 총괄의 첫 수정본 실행에서 교사 메뉴 단계는 통과했으나 학생 로그인 시 기존 `#login-form button`이 접속 코드 표시 버튼과 로그인 버튼 둘에 일치해 strict violation이 발생했다. 학생·교사 공통 로그인과 재인증 선택자를 정확한 `로그인` 버튼으로 좁히고 유사한 계정 생성 선택자도 정확한 `계정 만들기` 버튼으로 명시했다. 실제 HTML의 이름을 확인했으며 `git diff --check`는 다시 통과했다. 후속 실행 진행 중이다.
- 총괄의 다음 실행은 정확한 로그인 버튼이 disabled여서 실패했다. `student-launch.js`가 `essay-app.js`보다 먼저 실행되어 접속 코드 입력 label에 `type=button` 표시 버튼을 추가하며, `essay.js` 초기화의 첫 button 선택이 이 버튼을 잡아 로그인 제출 버튼을 활성화하지 않는 제품 결함이다. 총괄이 제품 파일과 회귀 시험 범위를 승인해 제출 버튼만 선택하도록 수정했다. 기존 HTML은 type을 생략하므로 기본 submit과 명시 submit을 모두 허용한다.
- `node --test tests/test_essay_browser.js`: 추가 회귀 포함 55개 통과, 실패/skip 0. 총괄의 README Node 9파일 묶음은 122/122 통과, skip 0이며 이 55개와 중복된다. 총괄의 runner 구문 및 diff 검증도 통과했다.
- 총괄의 최종 `node tests/run_browser_35.js` 격리 실행: exit 0, passed true, 학생 35명, 19단계 통과, 브라우저 오류 0. 로그인·저장·새로고침·오프라인 복구·충돌·재인증·제출·채점 공개·P1·초기 설정을 포함한다. 결과 `.mece/runs/STAB-W0-CI-20261109/fixed-submit/results/browser-35-results.json`.
- 이 합성 실행의 3초 목표는 모두 미달: 저장 HTTP p95 4363ms, 인증된 홈 p95 12148ms, 로그인 여정 p95 25866ms. 서버 연결 종료 과정의 WinError 10053 traceback 일부가 있었으며 기능 성공과 별도로 원인 진단이 남는다.

## 남은 작업

실제 기기와 학교 Wi-Fi는 검사하지 않았다. 위 성능 수치는 한 로컬 합성 실행에 한정되며 성능 문제와 연결 종료 traceback의 추가 진단은 이 셀에서 수행하지 않았다. graphify 갱신과 전체 통합 검수는 총괄이 수행한다.

## Foundation 후속 진단

- 총괄의 foundation 실행은 no-script 인증 보호와 암호문 검사 이후 재시작 복원 버튼을 찾지 못했다. 원본의 오프라인 알림 미확인 여부와 저장 요청의 자동 동기화가 검사 전제에 미치는 영향을 합성 프로필로 조사 중이다.
- 진단 1의 저장 실패 pending 초안은 재시작 후 서버 version 1에 저장되고 로컬 목록에서 사라졌다. 자동 동기화 동작에 부합한다. 즉시 재시작 결과는 기록 대기 검증이 불충분해 결론을 내릴 수 없다.
- 진단 3에서 알림 미확인 시 입력값 불일치와 알림 표시, 알림 확인 뒤 입력값 일치와 알림 미표시가 관찰됐다. 다만 진단 runner의 함수가 성공 시 true를 반환하지 않는 오류로 `recordObserved:false` 판정은 세 시나리오 모두 무효다. 이를 고친 독립 진단 4를 준비했다. Promise 대기 동작에 관한 가설은 확인되지 않았다.
- 총괄이 수정된 진단 4를 실행해 exit 0을 확인했다. 알림 미확인 경로는 입력값 불일치 및 기록 없음이었다. 알림 확인 후 즉시 재시작 경로는 종료 전 21ms에 본문 일치·pending false 초안이 있었고, 재시작 후 로컬 기록 0·서버 version 1 및 본문 일치·입력란 본문 일치·복원 버튼 0이었다. 별도의 저장 실패 pending 경로도 종료 전 87ms에 본문 일치·pending true였고, 재시작 후 서버 version 1과 본문 및 입력란이 일치했다. 결과: `.mece/runs/STAB-W0-CI-20261109/foundation-diagnostic-4/diagnostic.json`.
- 이 두 합성 사용자 경로에서는 본문이 보존되어 서버에 저장됐다. 따라서 재시작 후 언제나 수동 복원 버튼이 있다고 가정하는 foundation 시험 전제는 현재 동작과 다르다. 즉시 경로에서 pending false 관측 후 서버 저장에 이르는 정확한 시점과 원인은 확정하지 않았다. 제품 소스 추가 변경은 하지 않았다. 충돌 시 수동 복원과 다른 오프라인 사례의 전체 동작을 이 진단만으로 보장하지 않는다.
