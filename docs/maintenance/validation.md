# 검증 기준과 실행 범위

기준: 2026-11-09 작업 트리와 `.github/workflows/essay-regression.yml`, `firebase-foundation.yml`, 루트 `README.md`. 이 문서는 실행 계획이지 실행 성공 기록이 아니다. 실제 결과는 SHA·환경·명령·실행 ID·통과/실패/skip 및 이유와 함께 남긴다. 학생·교사 실자료가 아닌 합성 입력과 격리 DB를 사용한다.

## 검증 매트릭스

| 범위 | 실제 연결 및 조건 | 의미와 제한 |
| --- | --- | --- |
| README 개발 검증 | Python `unittest discover -s tests -p "test_*.py"`, Node 10개 파일, `node tests/run_browser_35.js`, `node tests/run_edge_offline_service_worker.js` | 로컬에서 각각 실행해야 하는 명령. Python은 Pillow, 실제 OCR은 Tesseract `kor`(시험용 한글 글꼴은 `tests/fixtures/fonts/`에 포함), 브라우저는 Playwright가 필요하다. Edge 오프라인 검사는 Windows의 Microsoft Edge·loopback·임시 프로필 필요. 전체를 실행하지 않았다면 선별 결과만 보고한다. |
| Classroom and essay regression | main push, PR, 수동 실행. Ubuntu, Python 3.11, Node 24 | Pico/vote/runner 의존성 및 runner `npm test`, 전체 Python discover, Node 5파일(`test_game_security.js`, `test_essay_browser.js`, `test_game_hub.js`, `test_game_gateway.js`, `test_browser_fixture_server.js`), TLS HTTPS/WSS/SSE(`RUN_CLASSROOM_TLS_INTEGRATION=1`), Chromium 35 브라우저, foundation, curriculum, game hub(`RUN_GAME_HUB_INTEGRATION=1`), game stack(`RUN_GAME_STACK_INTEGRATION=1`), 패키지 빌드와 artifact를 순서대로 실행한다. 스크린샷 업로드는 `always()`이므로 앞 단계의 성공 증거가 아니다. |
| Firebase foundation | PR, 수동 실행만; main push 자동 실행 아님. Ubuntu, Python 3.12, Node 24, Java 21 | Hosting preview 빌드, foundation 및 release snapshot/runtime config/online release Python 테스트, Node cloud UI·game sharing·minigame SDK, `firebase_local.py test`의 Auth/Firestore/Storage/Hosting 에뮬레이터, 번들 게임·gateway, Chromium preview, Docker 빌드 및 healthz/readyz 확인. 실제 운영 배포 검증이 아니다. |
| Windows Edge offline | README 별도 명령 | 두 workflow에 직접 연결되지 않는다. Windows Edge, loopback 환경과 합성 수업으로 별도 확인하고 결과를 구분한다. |
| 현장·운영 | 실제 35대 기기와 학교 Wi-Fi, 실제 계정·배포 | 별도 승인 및 현장 검증. Chromium 35 컨텍스트/반응형 에뮬레이션을 실제 기기 시험으로 표현하지 않는다. |

README Node 묶음은 CI의 Node 5파일과 같지 않다. `test_essay_offline.js`, `test_student_service_worker.js`, `test_picture_password_ui.js`, `test_firebase_cloud_ui.js`, `test_app_launcher.js`는 README 묶음에 있고, cloud UI는 Firebase workflow에도 직접 연결된다. 다른 테스트가 runner나 Python에서 간접 호출될 수 있으므로 workflow에 이름이 없다는 사실만으로 전부 미실행이라 단정하지 않는다. 반대로 이름만 존재한다고 실행을 주장하지 않는다. 실행 로그에서 실제 명령과 개별 skip을 확인한다.

## 게임 통합 로컬 실행

신뢰할 수 있는 일회용 Linux 체크아웃에 의존성을 준비하고 운영 데이터와 자격 증명을 연결하지 않는다. 외부 네트워크를 차단한 실행 환경에서만 체크아웃의 절대 경로를 `GAME_INTEGRATION_DISPOSABLE_ROOT`로 지정한다. 이 값은 실행자가 환경을 준비했다는 표시다. 러너는 경로 일치와 보호 디렉터리, 포트 점유 및 서버 프로세스 소유권을 확인하며 네트워크 격리는 실행 환경이 제공한다.

- 허브는 `RUN_GAME_HUB_INTEGRATION=1 node tests/run_game_hub_browser.js`로 실행한다.
- 스택은 `RUN_GAME_STACK_INTEGRATION=1 node tests/run_game_stack.js`로 실행한다.
- 각 실행은 별도 임시 essay 및 vote DB를 만든다. `TEST_RESULT_DIRECTORY`를 지정하면 기본 결과 경로를 보존할 수 있다. 포트를 공유하므로 두 러너를 같은 네트워크에서 병렬 실행하지 않는다.

## W0 완료 및 이후 변경 게이트

- W0-a: 최종 후보 SHA에서 Classroom regression의 필수 단계가 모두 성공해야 한다. 특히 35 browsers와 뒤의 foundation·curriculum·game hub·game stack 및 패키지 빌드/보관이 skipped이면 미완료다. 테스트 내부의 필수 시나리오 skip도 통과로 계산하지 않는다. 환경 의존 선택 검사는 전제·skip 이유와 영향, 대체 증거를 기록한다.
- W0-b: 기능별 진입점·계약·지원 환경·회귀·패키징 경계를 검토한다. W0-c: [병합·릴리스 기준](merge-release.md)의 적용 방식을 확정한다. 이 세 조건을 갖추기 전 W1 추출을 시작하지 않는다.
- PR 최종 SHA에서 두 workflow를 확인한다. Firebase workflow는 main push가 트리거가 아니므로 PR 결과를 확인하고 필요 시 최종 main SHA에서 수동 실행해 일치 여부를 기록한다. 병합으로 SHA가 바뀌면 main에서 regression과 필요한 Firebase 검증을 다시 확인한다. 로컬 성공은 원격 CI 성공으로 대체하지 않는다.
- 작은 셀마다 범위·계약·diff·보고서를 대조하고 관련 순수 규칙, 서비스 권한/상태 전이, HTTP 계약, UI 및 실패 복구를 변경 영향에 맞춰 확인한다. 공통 자산/새 모듈은 로컬 패키지와 cloud source·Docker·Hosting의 해당 경로를 점검한다. 관련 검사 선통과가 필수 전체 CI를 대체하지 않는다.
- UI 재현 시 실제 사용자 경로와 접근성을 지킨다. `force:true`, DOM 직접 클릭, 무조건적인 timeout 연장만으로 실패를 감추지 않는다. 원인과 수정의 관계를 기록한다.

## 알려진 스냅샷과 한계

제공된 2026-11-09 스냅샷에서 main `dcb1cbc7`의 run `42550814735`는 `tests/run_browser_35.js:112`에서 실패했고 뒤의 주요 브라우저 단계와 패키지 생성/보관은 skipped였다. 이것은 과거 스냅샷이며 현재 성공 여부가 아니다. 이 문서 작성 셀은 원격 조회 또는 테스트를 실행하지 않았다. 실제 실행 결과는 총괄 보고서에서 별도로 확인한다.
