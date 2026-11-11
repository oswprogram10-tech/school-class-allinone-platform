# 게임 통합 격리와 CI·패키지 검증

2026-11-10. 기준 커밋은 `dcb1cbc736580bb5de5738b5ab13362d6049a668`이다. 총괄은 Terra 6.1 High의 격리·검사 변경과 보고서를 검수한 뒤, 제품과 검사 파일만 골라 비공개 [초안 PR #10](https://github.com/oswprogram10-tech/school-class-allinone-platform/pull/10)에 반영했다. 첫 커밋에 14개 파일을 넣었고 두 번째 커밋에 브라우저 러너 2개의 수정만 추가했다. 기존 작업 트리의 다른 변경과 생성 증거는 후보 커밋에 포함하지 않았다.

## 격리 실행

두 게임 러너는 일회용 Linux 복사본에서 합성 essay와 vote DB를 별도로 만든다. 백업과 비밀 저장소도 합성 essay DB의 부모 경로를 사용한다. 고정 포트 충돌을 먼저 검사하고 8000번 리스너의 소유권을 확인한다. 자동 설치 기능이 있는 launcher 대신 같은 서버 모듈을 직접 시작하며, 허브의 무조건적인 HTTP 종료 요청을 제거했다.

| 검사 | 결과 | 증거 |
|---|---|---|
| Linux 격리 가드 | 통과 | 네트워크 인터페이스가 loopback만 존재. 합성 보호 경로 파일과 끊어진 심볼릭 링크 거부, 상속 DB·클라우드 설정 제외, 점유 포트 및 소유 PID 판정 확인 |
| 4.1 배포 ZIP 게임 허브 | 9개 시나리오 통과, 브라우저 오류 0, 팝업 0 | [합성 허브 결과](evidence/package-game-tmpfs/game-hub-results.json) |
| 4.1 배포 ZIP 게임 스택 | 7개 시나리오 통과, 측정 샘플 9 | [합성 스택 결과](evidence/package-game-tmpfs/game-stack-results.json) |

위 게임 실행은 `--network none` 컨테이너의 고유 볼륨에서 수행했다. 첫 실행은 허브 8단계 후 계정 등록과 스택 초기 요청에서 시간 초과했다. 같은 코드와 검사 한도에서 합성 `/tmp`를 tmpfs로 제공한 실행이 통과했다. DB 초기화와 백업을 수행하는 요청에서 지연을 관측했으며, 시간 초과의 단일 원인까지 확정하지는 못했다. 스택의 35개는 하나의 합성 계정에서 연 WS 연결 수다.

## CI와 패키지

초기 후보 `aca1ca30ec77f98add818743961e43d92a978f47`은 Classroom의 채점 메뉴 포인터 경로와 Firebase의 공개 홈 로그인 경로에서 실패했다. Classroom의 선행 전체 Python·Node·TLS 검사는 통과했고, Firebase 에뮬레이터와 번들 엔진·게이트웨이 검사도 통과했다. 실패 뒤 단계의 skip은 성공으로 계산하지 않았다. [초기 Classroom](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42649084144) · [초기 Firebase](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42649084134)

수정 후보 `3a3f6a23263834fb83e7aa97c826bb943be5f795`에서 Classroom의 35 브라우저 검사가 통과했다. 이후 foundation 교사 로그인 화면 종료 대기에서 실패했다. Firebase의 공개 홈과 교사 로그인 진입은 통과했고, 이후 구 학생 게임 로그인 문구를 기다리다 실패했다. 이후 단계는 두 워크플로 모두 미실행이다. [Classroom](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42652533621) · [Firebase](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42652533656)

후속 Linux 합성 실행은 fixture import 전에 DB 경로를 지정하도록 고친 뒤 오프라인과 계정 격리 등 6개 검사를 통과했다. 교사 로그인 재현에서 시작 API는 200을 반환했고 5초 assertion이 끝난 직후 로그인 화면이 숨겨졌음을 확인했다. 권한 검사는 교사 화면에 Playwright의 기본 대기와 사용자 동작 줄이기 설정을 적용한다. Firebase 미리보기에서 학생 게임 진입 차단과 미승인 교사의 개인 백업 정책 저장을 확인했다. 미승인 설정에서 학생·학급 자료, 백업 실행·기록·복구 요청이 없었다. 교사 게임의 다음 실패는 번들 엔진 준비 플래그가 누락된 합성 응답에서 나타났다.

교사 합성 프로필에 기존 배경 효과 끄기 설정을 적용한 Linux Chromium foundation의 10개 시나리오가 통과했다. 오류 0건. 외부 통신이 없는 Docker 내부 네트워크를 사용했다. 기본 3D 렌더링과 학교 환경의 로그인 성능은 이 실행의 범위 밖이다. [Foundation 증거](evidence/foundation-v3/foundation-browser.json) · [교사 로그인 진단](evidence/auth-probe/teacher-auth-probe.json)

후보 `81de36f1`에 적용한 미리보기 브라우저 초기화가 URL의 출처를 기준으로 합성 설정을 저장하면서 opaque-origin 게임에서 브라우저 보안 예외를 발생시켰다. 후속 `e7aa14da6b4c023b6a001f423374bcd4b2866a5c`는 실제 보안 출처가 일치하는 문서에만 설정을 적용한다. 이 러너는 네트워크가 없는 Linux Docker에서 전체 미리보기를 통과했다. 정적 게임 4개는 각각 opaque origin과 임시 저장을 유지했다. 게임 방·티켓, 투표 및 개인 백업 정책은 브라우저에서 합성 API로 확인했고, 번들 엔진 자체의 통신은 별도 통합 검사 범위다. [미리보기 증거](evidence/preview-v9/firebase-preview-browser.json)

후보 `e7aa14da`의 PR merge checkout은 `b9060fe726e93ab6f4d70ffa0dc23795d9428546`이었다. Classroom 35 브라우저까지, Firebase 에뮬레이터와 게임 게이트웨이까지 성공했다. 두 작업 모두 러너 시작 약 15분 뒤 검사 중 취소됐다. Classroom은 foundation 도중, Firebase는 미리보기 도중이며 이후 Docker·패키지 단계는 실행되지 않았다. 개별 assertion 실패를 나타내는 로그는 없었다. [Classroom](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42659500872) · [Firebase](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42659501089)

후보 `7c67575c96d58ec4bf4d1cf371ae0e739c7e859f`는 두 검증 작업의 전체 한도만 15분에서 30분으로 바꿨다. 기존 코드와 개별 검사 한도 및 배포 조건은 그대로다. 이 후보의 PR merge checkout `0bd655f42425e9b394793cfc0efe101c4b460360`을 호스팅 결과에 대조한다. [Classroom](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42662386393) · [Firebase](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42662386534)

위 후보에서 Classroom은 35 브라우저와 foundation을 통과한 뒤 curriculum의 교사 로그인 화면 종료 대기에서 실패했다. Firebase는 에뮬레이터·게임 게이트웨이 및 미리보기의 정적 게임을 통과한 뒤 교사 설정 화면 복귀 대기에서 실패했다. 두 실패 뒤의 필수 단계는 실행되지 않았다.

후보 `99778d78aa39ecc9117944764997bdddfd78ad29`는 curriculum의 합성 교사 프로필에 foundation과 같은 배경 효과 끄기 설정을 적용했다. 미리보기는 키보드 메뉴를 열기 전 포인터를 이동하고 설정 복귀 실패에 한해 요청·응답 상태와 표시된 화면을 기록한다. 저장소와 요청 본문은 기록하지 않는다. 두 러너를 외부 통신이 없는 Linux 내부 네트워크에서 실행해 curriculum 4개와 미리보기 전체가 통과했다. [교육과정 증거](evidence/curriculum-final-local/curriculum-browser.json) · [미리보기 증거](evidence/preview-v10/firebase-preview-browser.json)

위 후보의 PR merge checkout은 `4526f882bf449cc0a7130d055dc324d16cd9d707`이다. [Classroom](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42664888001) · [Firebase](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42664888116)

후보 6에서 Classroom은 교육과정까지 통과했다. 게임 허브가 기본 위치의 `서버/data/vote.sqlite3`를 발견해 보호 규칙대로 실행을 거부했다. 앞선 TLS 검사의 서버 시작 경로는 합성 essay DB만 지정했으며 투표 서비스는 기본 DB를 사용할 수 있었다. 후보 7은 TLS의 기존 임시 폴더에 합성 vote DB를 별도로 지정한다. 보호 파일을 삭제하거나 가드에서 예외 처리하지 않았다. 로컬 TLS 시도는 인증서 로딩 이후 고정 시작 대기에서 실패했고, 진단 복사본에서 기본 자료 경로가 실행 전후 모두 없었음을 확인했다. [TLS 진단](evidence/tls-data-isolation-probe.log)

후보 6 Firebase의 미리보기는 통과했고 Docker 빌드 구간에서 job이 실패했다. GitHub 로그 다운로드가 `BlobNotFound`를 반환해 상세 원인은 확인되지 않았다. 로컬 Docker 입력 준비 역시 호스트 메모리 오류로 중단됐다. 후보 7은 Docker 빌드와 상태 검사만 새 Ubuntu runner로 분리하고 빌드 로그를 독립 artifact에 저장한다.

후보 7 `da162a997f508fa6dd87782ed996ccbed046fd61`의 PR merge checkout은 `9b4d7386b48e86f82136318e64f0f3933ae720f2`다. [Classroom](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42667970646) · [Firebase](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42667970645)

| 최종 CI | 실제 실행 결과 |
|---|---|
| Classroom | Runner 7/7, Node 94/94, Python discover 1,545건 중 환경 조건으로 149건 제외, 별도 TLS 통과. 35 브라우저, foundation, curriculum, 게임 허브·스택, 패키지 생성·보관 성공. 릴리스 발행 job은 PR 트리거에서 대상이 아니다. |
| Firebase | 로컬 Auth·Firestore·Storage·Hosting 에뮬레이터, 번들 게임 게이트웨이, 실제 Chromium 미리보기 성공. 독립 Ubuntu job에서 Docker 이미지 생성, healthz 응답, 초기 readyz 503 확인. 에뮬레이터 결과 22 checks, 세션 폐기 관련 항목 1건은 에뮬레이터 한계로 미확인. |

세 CI job의 실제 checkout은 모두 위 merge SHA다. Python discover의 149건은 Firebase 에뮬레이터 전제 147건, pytest 전제 1건, TLS 전제 1건으로 집계했다. 별도 에뮬레이터 검사가 147개와 일대일로 대응한다고 집계하지 않았다. 학교 실기기와 Wi-Fi는 검증 범위 밖이다. [CI 셀 보고서](../../cells/STAB-W0C-CI-20261110/REPORT.md)

로컬 4.1 ZIP은 `aca1ca30`의 커밋 트리에서 공식 빌더로 생성했다. 797개 파일의 ZIP 내용, manifest SHA-256, Git blob 객체 ID를 전수 대조했다. 내부·외부 manifest와 ZIP 체크섬이 일치했고, LFS 포인터·중복 경로·허용 목록 밖의 파일이 없었다. 크기는 44,719,563바이트이며 SHA-256은 `c4a36a4369b583d180c7d5199b04f50c82c434f1c75ba68611da453260307409`이다. 후보 `da162a99`의 ZIP 대상 경로와 blob을 다시 비교한 결과 모두 일치했다. [전수 검증 결과](package-head/package-verification.json)

최종 CI artifact `think-grow-4.1-package`를 내려받아 GitHub 외부 아카이브 SHA-256 `cc03039c1c515bb24052a85b79903ceb37d058df1f04da32552c48fadfbb15c5`를 검증했다. 내부 배포 ZIP은 44,719,563바이트이며 SHA-256 `bcfb791ca05f8a82d3d0584322b44fc7112c91273ecb58ab3e90110ae6369259`가 CI 로그와 일치한다. 내부·외부 manifest와 checkout SHA를 대조했고, 배포 파일 797개의 SHA-256과 최종 후보 Git blob이 전부 일치했다. [CI 패키지](https://github.com/oswprogram10-tech/school-class-allinone-platform/actions/runs/42667970646/artifacts/13697339359) · [로컬 전수 검증](ci-package-final/package-verification.json)

## 코드 그래프

첫 갱신에서 격리 helper와 두 게임 러너를 실제 질의로 확인했다. 후속 변경까지 반영한 `graphify update .`도 정상 완료됐다. 최종 노드 42,467개, 연결 91,052개, 커뮤니티 1,864개다. 중복 ID와 끊어진 연결은 각각 0이며, 게임 격리 helper와 교육과정·미리보기·TLS 검사의 노드를 대조했다. SQL 파서가 없는 2개 파일과 추출 심볼이 없는 35개 파일은 그래프 한계로 기록한다. [최종 갱신 로그](evidence/graphify-browser-final.log)
