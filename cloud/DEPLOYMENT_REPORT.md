# 생각쑥쑥 온라인 시범 운영 배포 결과

확인일: 2026-11-04 (한국 시간)
최신 전체 소스 배포·실사이트 검증: 2026-11-01 (한국 시간)
프로젝트: `thinkgrowing` / `schoolclassscorecheck` / `633953503766`  
접속: **https://schoolclassscorecheck.web.app**  
판정: **온라인 시범 운영 배포 완료. 기존 로컬 버전의 모든 기능을 옮긴 정식 완전 전환판은 아님.**
최신 실사이트·백업 점검 세부 결과: [온라인 통합 반영 7단계 결과](../docs/online-stage7-results-2026-10-20.md)
최신 수업 종료 백업·실제 파일 무결성·격리 복원 결과: [수업 종료 백업 검증](../docs/lesson-close-backup-verification-2026-10-20.md). 이전 단계에서 미검증으로 기록했던 실제 백업·복원과 버킷 보존 상태는 이 최신 결과로 갱신한다.
운영 자료 복원 검증: [합성 교사 백업의 실제 복원](../docs/backup-restore-live-verification-2026-10-21.md). 누락된 합성 문항 1건을 덮어쓰기 없이 복구했고 시험 계정·학급·문항·정책을 정리했다. 백업 객체 68개는 2026-10-22 04:27:18.993 KST 보존 만료 전까지 유지한다.

2026-10-22 이전 배포 기록: Cloud Run 활성 리비전 `think-grow-api-00027-q4s`, 이미지 digest `sha256:94895ce5994e69034a582a302e9f4024172a671ea5697dfc07e57b993c4b732f`; Firebase Hosting 출시 `1792609251624000` (UTC `2026-10-21T19:00:51.624Z`, KST `2026-10-22 04:00:51`). 배포 소스는 GitHub `main` 커밋 `90d3bbf`이다. 서버형 게임은 계속 비활성 상태다.

## 2026-11-18 게임 플랫폼(T1–T4)·게임 사이트 배포

- 배포 소스: `main` `1e227d45`. 전체 로컬 CI는 돌리지 않고 배포했다(사용자 결정). "교사 앱 기능 정리" 작업은 들어 있지 않다.
- 교사 API: `think-grow-api-00081-9n5` (점검 `00080-k69`, 되돌림 `00079-qv2`). 합성 학교 가입 검증 63개 통과, 합성 문서 14개 정리 확인 ([기록](../docs/live-school-signup-release-2026-11-18.json)).
- 게임 사이트: `games-schoolclassscorecheck.web.app` 새로 배포. 모든 응답에 `sandbox allow-scripts allow-forms`(same-origin 없음), `frame-ancestors https://schoolclassscorecheck.web.app`, `connect-src 'none'`, `nosniff`, `no-referrer`. 게임 내용은 `/api/games/*/content/**`로만 API에 연결되고 그 밖의 경로는 404.
- 교사 화면 Hosting: 버전 `a62833aef9e5037c` (원본 `bb514e8505839de2`, 경로 17개 중 새로 올린 6개), `/game-origin-config.mjs`가 게임 사이트 주소를 가리킨다 ([기록](../docs/releases/branch-web-ui-hosting-release-2026-11-18.json)).
- 다음 배포 때 주의:
  - 합성 학교의 **학교 관리자를 확인(probe) 전에 지정**해 둔다. 점검 중에는 관리자 지정이 막혀 있어(`cloud/school_admin_routes.py`), 확인을 취소하고 다시 배포해야 했다.
  - 디스크가 느리면 `firebase-tools`를 처음 불러오는 데 45초를 넘겨 배포 스크립트의 토큰 단계가 시간 초과로 끝난다. 같은 명령을 한 번 더 실행하면 된다.
  - 게임 사이트는 앱 화면보다 먼저 배포한다(`/game-origin-config.mjs`가 그 주소를 가리킴).

## 2026-11-04 수업 자료·앱 변환·설치판 연결 배포

- API `think-grow-api-00063-bct`, 이미지 `sha256:9d9cd99c1798a93a913ee9ad56fd79a93978fcb387e138991d3cb34e99c57c00`를 활성화했다. 정상 관리자 화면의 합성 가입 승인과 직접/Hosting 경로의 로그인·검색·접근 차단·세션 철회 등 63개 검사를 통과하고 합성 Auth·학교·초대·신청 자료를 정리했다. [실운영 검증](../docs/live-school-signup-release-2026-11-04.json).
- 기기 연결 전용 API `thinkgrow-offline-api-00006-f5x`는 기존 발급 키를 유지하며 자료 조각 전송에 파일 판본 고정·최초 스트림 무결성 검사·최대 512 KiB 응답을 적용했다. [실제 보관소 검사](../docs/material-range-live-verification-2026-11-04.json).
- 마켓플레이스 네 파일을 Hosting 버전 `f0045f1aca9fe7f4`에 게시하고 실제 바이트를 확인했다. 다른 파일·연결·보안 헤더는 보존했다. [게시 근거](../docs/app-converter-hosting-release-2026-11-04.json).
- ZIP·공개 GitHub·정적 웹 복사·외부 연결·Next.js 관리 호스팅의 실제 변환과 독립 미리보기/승인을 합성 자료로 확인했다. 관리 호스팅은 개별 서비스 권한을 부여한 20개 전용 공간을 사용한다. 제어기의 프로젝트 전체 서비스 생성·수정 권한 및 업로드 코드 실행 계정의 프로젝트 역할은 없다. [변환 검증](../docs/app-converter-live-verification-2026-11-04.json), [권한 확인](../docs/app-converter-cloud-boundary-2026-11-04.json).
- 배포 이미지의 서명 검증 도구·최신 백신 정의·일반 파일 통과·무해한 EICAR 차단을 확인했다. APK 발급자 지문은 실제 게시자에 맞게 운영자가 등록해야 한다. [도구 검증](../docs/installer-toolchain-verification-2026-11-04.json).
- 교사·학생·학부모 Windows 실행 파일 3개는 최신 설치판 메인 소스로 release 빌드했다. 실기기 실행은 사용자 요청에 따라 생략했고 개발 실행 파일은 비공개다. [전체 근거와 제한](../docs/app-converter-verification-2026-11-04.json), [운영 방법](../docs/app-converter-operations.md).

## 2026-11-01 검토 수정분 배포

- 배포 소스: GitHub `main` 커밋 `1fd27db46b02530e0c2396b4b42642a1c99c916f` (PR #8 병합), 트리 `dd476d55fe7b10fe35c329375f43805770b4a475`.
- Cloud Build 이미지: `us-central1-docker.pkg.dev/schoolclassscorecheck/thinkgrowing/api@sha256:e74902aba433328a2f74430d190a1f2c8e3e5040348d048bf69f9ef48813d144`. 활성 Cloud Run 리비전 `think-grow-api-00058-976`, 트래픽 100%, 상태 `active`.
- Firebase Hosting 출시 `1793507109085000` (UTC `2026-11-01T04:25:09.085Z`, KST `2026-11-01 13:25:09.085`), 298개 파일·10,329,385바이트. 생성 manifest SHA-256은 `7973b6172baea78d1fc27716de62b9ad373d9c2dacb31ff726c66da16cb166a1`이다.
- 운영과 저장소의 Firestore 인덱스 명세를 맞췄다. 복합 인덱스 44개와 필드 재정의 12개가 있으며, `aiAuthoringJobs(owner_id ASC, created_at ASC)`가 `READY`다. 기존 운영 인덱스는 삭제하지 않았다.
- `verify-auth`, Cloud Run 직접 경로, Hosting 경유 경로, 활성 상태 검증이 통과했다. 검증용 합성 계정과 소유 기록은 각 검사 뒤 삭제 확인했다. 읽기 전용 실사이트 브라우저 검사도 통과했고, 정적 게임 4종이 표시되며 출처가 분리됨을 확인했다.
- PR 및 메인 푸시 CI가 통과했다. 최종 Windows Python 회귀는 892건 중 794건 통과·98건 환경 조건으로 건너뜀·실패 0건이며, JavaScript 회귀 45건도 통과했다.
- 학교·학생 자료를 만들거나 수정하는 DB 마이그레이션은 수행하지 않았다. 현재 서비스는 `limited_online_pilot`, `legacy_feature_parity=false`다. 실제 학교 Wi-Fi와 물리 기기 검증은 이번 배포에 포함되지 않는다.

## 2026-10-31 PortOne 테스트 결제 경로 배포

- PortOne V2 테스트 결제의 가격 등록, 서버 측 결제 검증, 구매 권한, 전액 환불·서명 웹훅 처리를 GitHub 통합 브랜치 `codex/integrate-remote-main-20261019`에 커밋 `becc38b5`로 푸시했다. 이 배포에 필요한 Cloud Run/Docker 허용 목록 보완도 포함한다. 합성 출시 검증 도구의 학교 허용 항목은 `e6b8b4e4`로 추가 푸시했다.
- Cloud Build 불변 이미지 `sha256:c7524de3117f2c82a3549dbeebb7cb06dd71ec71372681e37572f553479d6e70`를 Cloud Run 리비전 `think-grow-api-00056-kk8`에 활성화했다. 점검 리비전 `think-grow-api-00055-w5g`에서 검증을 마친 뒤 운영 트래픽을 전환했다. `/ready`는 Hosting·직접 API 양쪽에서 HTTP 200을 반환했다.
- Firebase Hosting 출시 `1793450792478000` (UTC `2026-10-31T12:46:32.478Z`)에 350개 파일, 12,535,477바이트를 게시했다. 마켓플레이스 화면과 스크립트는 HTTP 200이며 새 테스트 결제 UI가 포함된 것을 확인했다.
- 운영자 승인으로 새 합성 가입·로그인·세션 복원·마켓 검색·미확정 학교 데이터 차단·Origin 검사·세션 철회 등 63개 출시 검사가 통과했다. 합성 교사·학교·초대·신청 관련 문서 14건과 합성 Auth 계정을 정리했고, 감사·멱등성·해시 TTL 기록은 보존했다. 상세 검증 영수증은 [2026-10-31 출시 검증](../docs/live-school-signup-release-2026-10-31.json)이다.
- PortOne 환경은 현재 `off`이며 테스트 상점/API/웹훅 키도 Cloud Run에 등록되지 않았다. 따라서 게시자 가격 설정과 구매는 비활성이고 실제 결제는 발생하지 않았다. 결제 모듈은 합성 PortOne 응답 테스트로 검증했으며, PortOne 샌드박스 거래 자체는 키가 없어 미실행이다. 설정·제한은 [PortOne 테스트 결제 안내](../docs/portone-marketplace-test-payments.md)를 참고한다.

## 2026-10-30 자료 이관·알림·게임 업데이트 배포

- GitHub 통합 브랜치 `codex/integrate-remote-main-20261019`에 관련 변경을 커밋하고 푸시했다. API 이미지 빌드는 커밋 `a539c397`의 코드로 생성됐다. 출시 검증 도구가 합성 학교 `합성 운영검증 학교 20261030-출시검증`을 정확히 인식하도록 한 별도 도구 수정은 `e0528077`이다.
- Cloud Run 활성 리비전은 `think-grow-api-00049-hqw`, 이미지 digest는 `sha256:1cf5f6da66622dd05b327f5ffc79dfe82748197259bf42c967f935646c4ca2b3`이며 트래픽 100%를 받는다. 직접 주소 `/ready`에서 `ready=true`, `production_ready=true`, `service_state=active`를 확인했다. 서비스 범위는 `limited_online_pilot`이다.
- Firebase Hosting 출시 `1793319106448000` (UTC `2026-10-30T00:11:46.448Z`)에 350개 파일, 12,512,492바이트를 게시했다. 알림, 이관 연결, 게임 관제실, 마켓플레이스 페이지가 HTTP 200으로 응답한다.
- Firestore 설정 파일에서 누락된 기존 복합 인덱스 11개를 보존하도록 먼저 보완했다. 운영에 이미 있던 38개 인덱스는 유지됐고, 자료 이관·알림에 필요한 5개 인덱스를 추가해 모두 `READY` 상태임을 확인했다. 총 43개다.
- 새 합성 초대·운영자 승인으로 직접 Cloud Run과 Hosting 경로를 모두 검증했다. 가입·로그인·세션 복원·마켓 검색·학교 미확정 쓰기 차단·학생 자료 접근 차단·Origin 검사 등 63개 출시 검사가 통과했다. 활성 계정 세션 철회 후 재사용 요청은 `401`로 차단됐다. 합성 교사·학교·초대·신청에 해당하는 문서 14건을 정리했고, 감사·멱등성·해시 TTL 기록은 보존했다. 상세 결과는 [실운영 출시 검증 영수증](../docs/live-school-signup-release-2026-10-30.json)이다.
- 자료 이관 v3는 별도 격리 에뮬레이터 합성 시험 14/14 통과 후 서버와 연결 화면을 배포했으며, 실제 교사 자료 이관은 수행하지 않았다. 푸시·이메일 발송 키가 운영 Cloud Run에 없어 알림 전송은 비활성이다. 교사 업로드 게임을 실행하는 격리 런타임은 검증되지 않아 계속 비활성으로 유지한다.

## 2026-10-26 마켓플레이스 로그인 후 검색 오류 수정

- 로그인된 교사의 마켓플레이스 요청이 503 `IDENTITY_UNAVAILABLE`로 실패했다. API의 마켓플레이스 팩토리가 `LearningExtensionsService`와 `GameService` 인스턴스 대신 생성 메서드를 전달해, 인증이 성공한 뒤 서비스 접근에서 예외가 발생하는 연결 오류였다.
- 팩토리가 두 실제 서비스를 생성해 전달하도록 고쳤다. 예상하지 못한 마켓플레이스 처리 오류는 `MARKETPLACE_UNAVAILABLE`로 안내하고, 요청 동작 종류·예외 유형만 기록한다. 인증·권한·입력 오류의 원래 상태 코드는 유지한다.
- 수정 전 실제 API 핸들러 연결을 사용하는 합성 회귀 4개가 실패하는 것을 확인했다. 수정 후 마켓플레이스 Python 53개와 UI 검사 3개가 통과했다. 문항·승인 게임의 검색·상세, 컬렉션, 검토 접근, 비로그인·학생 접근 거부, 일반 예외 응답을 포함한다.
- 실운영 릴리스 검사에 로그인 후 전체·문항·게임 검색을 추가했다. Cloud Run 직접 주소와 Hosting 경유에서 점검·활성 모드를 모두 확인한 63개 검사가 통과했고, 합성 계정·학교·초대·신청 자료의 정리도 재확인했다.
- 활성 리비전은 `think-grow-api-00041-kk8`, 이미지 digest는 `sha256:5e25d41e7988c61f7f2af787bbaa3c6d9b57ec0df34d2c2af37b429b398f5fd0`이다. 기존 교사 브라우저 세션에서도 오류가 사라지고 정상 빈 검색 결과가 표시됨을 확인했다. 이번 수정은 서버 변경으로 기존 Hosting 출시를 유지했다.
- 수정 커밋 `1f1ec8ad`를 원격 통합 브랜치에 푸시했다. 근거: [수정 검증 보고서](../.mece/runs/marketplace-auth-fix-20261026/REPORT.md), [실운영 가입·검색·정리 검증](../docs/live-school-signup-release-2026-10-22.json).

## 2026-10-26 최신 EduWorld·보호자 포털 통합 배포

- GitHub 통합 브랜치 `codex/integrate-remote-main-20261019`에 통합 커밋 `15664751`과 점검 모드 트래픽 전환 보완 커밋 `61564fc6`을 푸시했다.
- Cloud Build 성공 이미지 `us-central1-docker.pkg.dev/schoolclassscorecheck/thinkgrowing/api@sha256:2d8c083b6167de06a496dcfcc3aa0a6e93f13ff510d73d9f8a9ccd07c7057661`를 Cloud Run 리비전 `think-grow-api-00039-nj8`에 활성화했다. `/health`, `/ready`는 200이고 `/ready`의 `production_ready`는 true다.
- Firebase Hosting 출시 `1793008291702000` (UTC `2026-10-26T09:51:31.702Z`)에 323개 파일, 11,422,855바이트를 게시했다. 메인, 보호자, 마켓플레이스, 게임 관제실 페이지가 각각 HTTP 200으로 응답한다.
- EduWorld 최신 에셋 카탈로그와 건물 진입 편집 흐름을 포함해 GLB 모델 4,082개를 컨테이너 빌드 소스에 포함했다. 교사 게임 카탈로그·서버 실행 경로에 `eduworld-3d`가 등록되어 있고 미인증 게임 경로는 401로 차단된다. 학급 방을 통한 실제 교사·학생 게임 플레이와 다인 플레이는 이번 가입 릴리스 검사 범위에 포함하지 않았다.
- 보호자 포털 백엔드·교사 UI와 필요한 Firestore 인덱스를 추가했다. 관련 복합 인덱스 4개 모두 `READY`이며, 설정 파일에 없는 기존 인덱스 11개는 이번 배포에서 삭제하지 않았다.
- Cloud Run 직접 주소와 Firebase Hosting 경유로 합성 가입·관리자 승인·로그인·세션 복원·학교 미확정 정책 차단·Origin 차단·세션 철회 등 51개 검사를 통과했다. 정확히 소유가 확인된 합성 계정·교사 프로필·가입 요청·학교·초대는 삭제를 재확인했다. 감사·멱등성·해시 TTL 기록은 보존했다.
- 근거: [이번 가입·정리 검증](../docs/live-school-signup-release-2026-10-22.json), `cloud/deployment-state.json`, EduWorld [대량 건물 진입 보고서](../experiments/eduworld-3d-prototype/integration/BULK_BUILDING_ENTRY_REPORT.md).

2026-10-22 배포 이력: Cloud Run 활성 리비전 `think-grow-api-00027-q4s`, 이미지 digest `sha256:94895ce5994e69034a582a302e9f4024172a671ea5697dfc07e57b993c4b732f`; Firebase Hosting 출시 `1792609251624000` (UTC `2026-10-21T19:00:51.624Z`, KST `2026-10-22 04:00:51`). 당시 배포 소스는 GitHub `main` 커밋 `90d3bbf`이다.

## 2026-10-24 게임 입장 출처 검사 오류 수정

- 실제 8번 골목 교사 입장에서 `허용되지 않은 접속 주소입니다.` 오류가 확인됐다. Hosting의 `no-referrer` 정책 때문에 다른 출처로 제출하는 게임 입장 폼의 Origin이 `null`이 되는 브라우저 동작을 합성 루프백 서버에서 재현했다.
- `cloud-games.html`과 `game-entry.html`에 `strict-origin` 문서 정책을 적용했다. 브라우저가 출처 도메인만 전달하며 전체 경로·쿼리는 전달하지 않는다. 관제실에서 생성되는 `교사용_프로그램/game-hub.html` 별칭에도 같은 정책이 반영됐다. 나머지 웹 파일 304개는 직전 준비 묶음과 일치했다.
- Hosting 출시 `sites/schoolclassscorecheck/releases/1792819259820000`에 반영했다. Cloud Run 활성 리비전은 `think-grow-api-00037-6dp` 그대로다. 변경된 공개 파일 3개의 해시·크기를 대조했다.
- 기존 foundation 검사 14개 통과. 운영 서버는 null/외부 Origin을 계속 403으로 거부하며, 정상 Origin의 잘못된 입장 티켓도 401로 거부한다. 서버의 출처·티켓 검사는 변경하지 않았다.
- 사용자가 열어 둔 기존 8번 골목 방에서 교사용 화면 진입과 `서버 연결됨` 표시를 실제 브라우저에서 확인했다. 방 다시 열기·코드 변경은 하지 않았다. 학생 입장 페이지 정책도 수정했지만 실제 학생 입장·다인 플레이는 이번 수정 검증에 포함하지 않았다.
- 근거: [입장 오류 수정 검증](../.mece/runs/engine-origin-20261024/verification.json), [원인·재현 기록](../.mece/runs/engine-origin-20261024/REPORT.md).

## 2026-10-24 EduWorld·마켓플레이스 통합 배포 완료

- 사용자가 운영 검증 중 전체 사용자에게 생기는 일시 중단, 합성 신청 승인, 검증 후 활성화·배포·정리를 명시 승인했다. 승인 대기에는 기존 정상 리비전으로 트래픽을 복원했다.
- 활성 리비전은 `think-grow-api-00037-6dp`이며 준비된 불변 이미지에 운영 트래픽 100%가 배정됐다. `/health`와 `/ready`는 200이다.
- Hosting 출시는 `sites/schoolclassscorecheck/releases/1792818016990000`, UTC `2026-10-24T05:00:16.990Z`이다. 준비한 웹 파일 307개(10,757,016바이트) 전체의 공개 응답 크기와 SHA-256이 일치했다. Firebase 관리 파일 `__/firebase/init.js`, `__/firebase/init.json`은 별도다.
- 합성 학교의 정상 관리자 승인 절차를 통해 운영 가입·로그인·세션 복원·Origin 차단·미확정 학교 정책 접근 차단·세션 폐기 등 51개 검사를 통과했다. Cloud Run 직접 주소와 Hosting 주소에서 점검 모드와 활성 모드를 모두 확인했다.
- 합성 Auth 계정, 교사 프로필, 가입 요청, 학교, 초대를 정확한 ID와 소유권 확인 후 정리하고 재조회했다. 감사·멱등성·해시 TTL 기록은 유지했다. 학교 정책 승인을 합성하거나 실제 학생 자료를 사용하지 않았다.
- `problemShares(owner_id, published_at)`, `serverGameSubmissions(marketplace_shared, marketplace_published_at)`, `classroomDiagnosticEvents(session_id, sequence)` 인덱스를 추가했고 모두 READY를 확인했다. 기존 인덱스와 문서는 변경·삭제하지 않았다.
- EduWorld가 게임 관제실 카탈로그와 런타임 경로에 포함되며 12개 GLB가 서버 묶음에 포함됐다. 운영 게임 경로의 비인증 요청은 401이다. 실제 학급의 다인 게임 플레이와 운영 마켓플레이스 게시·다운로드 종단간 시험은 이번 검증에 포함하지 않았다. 관련 기능의 로컬 합성 회귀 결과와 운영 릴리스 검증을 구분한다.
- 배포 소스는 EduWorld 병합 커밋 `2e876d0`에 현재 작업 폴더의 선택된 미커밋 변경을 포함한 준비 묶음 `dist/online-release/20261024-134028-26325a98`이다. 마켓플레이스 서버 파일의 배포 목록·Docker 허용 목록 누락을 보완했다. Git 커밋이나 푸시는 하지 않았다.
- 근거: [최종 운영 검증](../.mece/runs/release-verification-20261024/final-live-verification.json), [가입·정리 검증](../docs/live-school-signup-release-2026-10-22.json), `cloud/deployment-state.json`의 `eduworld_marketplace_release`.

## 2026-10-23 교사·학생 UI 변경 출시 상태

- UI 변경 커밋 `62a9b63acaefdfc5fd360ce81449ea753120b191`을 원격 작업 브랜치 `codex/integrate-remote-main-20261019`에 푸시했다.
- `python -B scripts/firebase_prepare.py`로 Hosting 산출물 302개(10,660,341바이트)를 생성했다. 이번 변경은 운영 사이트에 아직 배포하지 않았다.
- 배포 스크립트의 `verify-app`은 실제 합성학교 1석 초대 발급과 실제 관리자 승인 후 `scripts/live_school_signup_probe.py --verify-release --activate-after` 검증을 요구한다. 그 승인 입력 없이 Hosting만 직접 출시하지 않았다.
- 점검 결과: UI Node 테스트 36/36 통과, `test_essay_assets.py` 통과, Firebase foundation 14/14 통과(로컬 루프백 허용 후). 전체 Node 묶음은 로컬 `ws` 모듈 부재로 1건 실패했고, 전체 Python discovery는 샌드박스 루프백 차단 오류가 확인되어 완료하지 않았다.

## 1. 사용자가 직접 할 일

1. 프로젝트 소유자는 [Secret Manager 초대 코드](https://console.cloud.google.com/security/secret-manager/secret/thinkgrow-signup-invite/versions?project=schoolclassscorecheck)에서 활성 버전 값을 확인한다. 이를 교사에게만 비공개로 전달한다. 키·코드를 Git이나 채팅에 올리지 않는다.
2. 웹의 **교사 로그인 → 교사 계정 만들기**에서 이름·이메일·12자 이상 비밀번호·초대 코드를 입력한다. 표시되는 일회성 복구 코드를 안전하게 따로 보관한다.
3. 첫 로그인에서 학교 표시명, 실물 기기·학교망 시험 기록, 개인 로그인 목표, 개인정보 처리 정책, 학교 처리·미국 저장·공개 서비스 이용 확인을 기록한다. 실제 확인 담당자와 근거가 필요하다. 확인이 안 된 사항은 미정/거부로 저장할 수 있다.
4. 정책/학교 확인이 완료되지 않은 계정은 학생 자료를 조회·생성하지 못한다. 앱의 체크박스가 실제 학교 승인이나 법적 적합성 검토를 대신하지 않는다. 미국 저장이 허용되지 않으면 학생 자료를 입력하지 않는다.
5. AI는 선택이다. 교사는 OpenAI·Claude·Gemini 중 본인의 제공자·키·모델을 첫 설정에 등록할 수 있다. 키는 제공자별로 암호화하고 원문을 다시 반환하지 않는다. 실제 답안 전송에는 외부 전송 확인·학급 정책·동의 등의 별도 조건이 적용된다. 유료 API는 이번 배포 시험에서 호출하지 않았다.

계정 화면은 서버 전체 결제·IAM·저장 위치를 변경하지 않는다. 개인 정책이 다른 교사에게 적용되지 않으며, 학생에게는 자신의 소속 학급 정책 안내만 표시한다. 학교 확인 철회 시 자료는 보존하고 다음 요청의 접근을 차단한다. 공동 교사도 학급 소유자의 철회를 우회할 수 없다.

## 2. 생성·배포한 자원

| 자원 | 실제 결과 |
|---|---|
| Firebase Hosting | 최신 출시 `1792609251624000`, UTC `2026-10-21T19:00:51.624Z`; 허용 목록 298개 파일, 10,335,925바이트; manifest SHA-256 `b92dbe63eeaafd90333c03559ef38d5d72a3fb5240fe5b5c79bf35bec9b211c0` |
| Cloud Run | `think-grow-api`, `us-central1`, 활성 리비전 `think-grow-api-00027-q4s`, 최신 리비전 트래픽 100% |
| 컨테이너 | Cloud Build 성공, 불변 이미지 SHA-256 `94895ce5994e69034a582a302e9f4024172a671ea5697dfc07e57b993c4b732f`; 소스 아카이브 SHA-256 `b796fe57d5ef8f84cffc604779054e0df56e675ff2310291fc634c19df590575` |
| Firestore | Native `(default)`, `us-central1`, DB 삭제 보호 활성화. 클라이언트 직접 접근 거부 규칙은 변경하지 않음. 복합 인덱스 8개(기존 5 + 신규 3) 모두 `READY` |
| Auth | 웹 앱 등록, 이메일/비밀번호 활성화, Hosting 도메인 등록. 학생은 기존 앱 코드 로그인과 서버 발급 토큰 사용 |
| 비공개 Storage | `schoolclassscorecheck-media`, `schoolclassscorecheck-retention-backups`, `schoolclassscorecheck-builds`, 미국 `us-central1`. 균일 권한·공개 접근 방지 적용 |
| 실행 계정 | 전용 런타임/빌드 서비스 계정 분리, 런타임의 백업 버킷 삭제 권한 제외, 학생 토큰 서명용 자기 계정 권한 구성 |
| 비밀값 | 마스터 키·교사 가입 초대 코드·인증 웹 키를 Secret Manager에 생성하고 런타임에 주입. 평문 값은 보고서/공개 산출물에 포함하지 않음 |
| 비용 | 결제 연결 확인. 월 **10,000원** 예산의 50/90/100% 알림. 알림은 지출 상한·자동 차단이 아님 |
| 실행 규모 | 최소 0대·최대 1대, 1 CPU, 1GiB, 동시 요청 80, 요청 제한 3,600초. 콜드 스타트·부하로 3초 목표를 보장하지 않음 |

## 2026-10-22 통합 변경 재배포 검증

- GitHub 원격 `main`을 포함한 통합 커밋 `90d3bbf`를 일반 fast-forward로 푸시했다. 그 커밋에서 Cloud Build 이미지와 Hosting 허용 목록을 새로 만들고, Cloud Run을 점검 모드로 배포한 후 Hosting을 출시했다.
- `verify-auth`, `verify-app`, `verify-hosting`, `verify-active`가 모두 통과했다. 합성 Auth/교사 계정과 정확히 소유 확인된 설정·연결 문서는 정리·부재 확인했다. 실제 학생 계정·답안·학급 자료는 만들거나 변경하지 않았다.
- 최신 `node tests/run_firebase_live.js`: 공개 `/ready`, 인증 경계, 교사 진입 화면, 정적 게임 4종을 읽기 전용으로 확인했다. 네 게임 모두 표시·불투명 출처 격리가 통과했다. 응답은 `production_ready=true`, `service_state=active`, `release_scope=limited_online_pilot`, `legacy_feature_parity=false`다.
- 최신 `python -B scripts/firebase_local.py test`: 22개 통합 점검 그룹 통과, 실패 0. 하위 Python·Firebase 에뮬레이터 시험도 통과했으며 Auth Emulator의 세션 폐기 한계 1건은 계속 미확인이다. 실제 Auth에서의 폐기 검사는 별도로 통과했다. Hosting 빌드 계약 시험 12개도 통과했다.
- PR CI: Python **878개 중 781개 통과·97개 건너뜀**, 브라우저 UI 계약 **57/57 통과**, 35명 합성 브라우저 흐름, Firebase demo 에뮬레이터 브라우저 흐름, 격리 정적 게임 빌드·컨테이너 준비 검증이 모두 성공했다. 97개는 에뮬레이터·환경 의존 시험으로 이 CI 실행에서 skip 처리됐으며 운영 성공을 뜻하지 않는다.
- 로컬 35명 합성 브라우저 시험도 통과했으나 보고된 로그인 p95 약 11.8초와 인증 홈 p95 약 6.8초는 3초 기준을 충족하지 않았다. 사용자 합의대로 3초는 이번 완료/배포 차단 기준에서 제외한다. 이 시험은 실제 기기 0대·학교 Wi‑Fi 미시험이다.
- 온라인 평가의 실제 학생 흐름, PDF/PPT 업로드와 재접속까지의 운영 종단 간 시험은 완료로 간주하지 않는다. 서버형 게임의 전용 빌드 인프라는 생성됐지만 미러·격리 빌드·런타임 네트워크가 운영 검증되지 않아 관련 기능 플래그는 계속 비활성 상태다.

최신 Hosting 웹 산출물은 허용 목록 298개, 합계 10,335,925바이트다. 상세 이미지·revision은 `deployment-state.json`에 기록하고, Hosting 출시 ID와 manifest SHA-256은 위 표에 기록했다. 서버 코드·DB·환경파일·키·node_modules는 Hosting에 넣지 않았다. 소스 빌드 버킷만 7일 수명주기를 적용했으며 학생 미디어/백업의 자동 삭제 규칙은 추가하지 않았다. 백업 버킷에는 사용자가 승인한 공통 최소 1일 영구 잠금을 적용했다.

## 3. 실제 확인한 것

- `python -B scripts/firebase_local.py test`: 기반 통합 21 + 교육과정 11 + 평가 9 + 평가 자료 12 + 투표/게임 8 + 최초 설정 7 = **68개 통과**, 실패·오류·건너뜀 0개. 합성 학생의 정책 안내 범위도 포함한다.
- 기반 단위/HTTP·빌드 경계 검사 **10개**, 비파괴적 포트 검사 **4개** 통과. 로컬 demo 설정에 운영 재작성 경로가 섞이지 않는지 검사했다.
- Chromium 로컬 미리보기: 실제 정적 게임 4종 실행·격리, PC/모바일 화면 크기, 최초 설정 미정 저장, 승인 전 자료 요청 없음. 게임 방 QR/투표 QR/익명 제출 화면은 모의 backend로 추가 확인했다.
- 실제 Firebase Auth에서 세션 쿠키를 발급·검증하고 `revoke_refresh_tokens()` 뒤 거부됨을 확인했다. 로컬 에뮬레이터가 철회 쿠키를 받아들이는 한계와 별개의 실제 증거다.
- 실제 Cloud Run 직접 주소 **및 Hosting 경유**에서 가입·로그인·`__session` 세션 복원·초기 설정 조회/저장·잘못된 Origin 403·미승인 자료 409·점검 모드 자료 쓰기 503을 확인했다. 임시 합성 교사와 해당 ID의 설정만 삭제했다. 학교 승인을 가정한 실제 학생 자료는 만들지 않았다.
- 활성화 후 `GET /health`와 `/ready` 200, 미인증 `/api/essay/classes` 401을 확인했다.
- `verify-active`로 활성화된 Hosting에서 별도 합성 교사로 가입·로그인·미승인 쓰기 409를 확인하고, 최초 설정 미완료 상태에서도 자신의 세션 종료 기능이 동작하며 기존 세션으로 다시 요청하면 실제 API가 **401**을 반환함을 확인했다. Auth·프로필·설정·UID/이메일 연결을 삭제한 뒤 부재를 재조회했다.
- `node tests/run_firebase_live.js`: 2026-10-18 공개 주소 재검증 통과. PC/모바일 크기 화면·교사 로그인/가입 초대 입력·정적 게임 4종 실제 실행/불투명 출처 격리·로그인 전 관제실/투표 차단·투표 참여 초기 화면을 읽기 전용으로 확인했다. 실제 스마트폰/학교망 시험은 아니다.
- 2026-10-18 읽기 전용 재대조: 공개된 범위 안내, 게임 관제실, 학습 도구 스크립트, 교사·학생 앱 번들 등 6개 파일의 SHA-256이 현재 로컬 Firebase 산출물과 일치했다. 미인증 상태에서 통계·개인정보 요청·수업 전 점검·동료 피드백·음성 피드백 API 조회는 모두 401로 거부됐다. 이는 공개 자산 일치와 인증 경계만 확인한 것이며 로그인 후 기능 성공이나 종단 간 수업 검증을 의미하지 않는다.
- 2026-10-18 안내 갱신 배포: 배포 전 공개 정적 파일 84개 중 83개가 산출물과 일치하고 `online-scope.html`만 변경되는 것을 확인한 뒤 Hosting만 갱신했다(Cloud Run/API는 배포하지 않음). 공개 URL이 HTTP 200을 반환하고 응답 SHA-256이 로컬 산출물과 일치하는 것을 재확인했다. Firebase CLI는 `release complete`를 출력한 뒤 인증/update-check 관련 오류와 비정상 종료 코드를 남겼지만, 공개 URL의 독립 확인으로 Hosting 반영을 검증했다.
- 2026-10-18 로그인 경계·학생 QR·게임 카탈로그 배포: GitHub `main`의 최신 소스를 기준으로 Hosting 허용 목록 86개(3,517,139바이트)를 검사했다. 배포 전 16개 파일만 달랐고 Hosting만 갱신했다(학생·게임·투표의 로그인 전 직접 진입 차단, 학생 QR 입장, 승인된 정적 게임 카탈로그 화면 포함). Firebase Hosting API의 최신 출시 `1792270858165000`(2026-10-17T21:00:58.165Z)을 확인했고, 공개 파일 86/86의 SHA-256이 로컬 산출물과 일치했다. CLI는 배포 완료를 출력했지만 뒤이어 업데이트 확인 오류와 종료 코드 1을 반환했다. 공개 URL·파일 해시·실사이트 브라우저 검사로 출시 여부를 독립 확인했다.
- 2026-10-18 서버 API 갱신: 기존 활성 리비전보다 최신 GitHub `main`의 게임 카탈로그·학생 입장·교사 백업 정책 서버 코드가 새로워 불변 이미지를 빌드했다. 새 Cloud Run 리비전을 점검 모드로 배포한 뒤 직접 주소와 Hosting 경유로 합성 교사만 가입·로그인·세션 복원·설정/쓰기 차단 검증하고, 임시 Auth·Firestore 자료를 정리했다. 같은 이미지를 활성화하고 세션 철회 후 401을 확인했다. 활성 리비전은 `think-grow-api-00010-bqc`, 이미지 SHA-256은 `71ee1bffae3a67f2a1b0f7a74b85384608c998916ac21ac817126f829d582abe`다. 기존 Firestore 스키마·자료는 변경하지 않았고(검증용 임시 합성 기록만 생성 후 확인 삭제), Storage 객체, Auth 설정, IAM, 백업 일정은 변경하지 않았다.
- 2026-10-18 최신 전체 소스 배포: GitHub `main`의 배포 대상과 비교해 직전 Cloud Run 빌드 아카이브에서 서버 파일 9개, Hosting에서 정적 파일 14개가 달라진 것을 확인한 뒤 반영했다. 새 이미지는 먼저 유지보수 모드로 배포하고 Hosting을 갱신한 다음, 실제 Firebase Auth 세션 철회·직접 API·Hosting 경유 가입/로그인/초기 설정/학교 미승인 쓰기 차단/Origin 검증을 통과시켰다. 활성 리비전은 `think-grow-api-00014-jj8`, 이미지 SHA-256은 `47b506c6b30081d267d285c683ed8d217fc8e6ffca746776b7c65404c993204d`다. 최신 Hosting 출시 `1792306333378000` 뒤 공개 정적 파일 92/92의 SHA-256이 로컬 산출물과 일치했고, 읽기 전용 Chromium 검사에서 로그인 전 교사 전용 메뉴·학생 QR 입장 경계·게임/투표 접근 차단과 정적 게임 4종을 확인했다. `/ready`는 `production_ready: true`, `release_scope: limited_online_pilot`, `legacy_feature_parity: false`를 반환한다. 합성 계정·자료는 정확한 ID로 삭제 확인했다. 기존 학생 자료, Firestore 스키마, Storage 객체, Auth 설정, IAM, 백업 일정은 변경하지 않았다. Firebase CLI는 Hosting `release complete` 이후 로컬 업데이트 확인 오류와 종료 코드 1을 남겼지만, Firebase API·공개 파일 해시·실사이트 점검으로 반영을 확인했다.
- 2026-10-18 로컬 에뮬레이터 회귀: `python -B scripts/firebase_local.py test` 성공(격리된 `demo-think-grow`만 사용), 기반 확인 22개 통과/에뮬레이터 인증 철회 1개 미검증, 교육과정 11·평가 11·4단계 12·5단계 8·최초 설정 9·학습/백업 153 등 **204개 테스트 통과**, 실패·오류·생략 0. 이 에뮬레이터의 `production_ready: false`는 로컬 demo 상태이며, 실제 운영 서비스의 `/ready`는 이번 배포에서 별도로 `production_ready: true`로 확인했다.
- 2026-10-20 후속 기능 전체 배포: GitHub `main` 코드 트리와 일치하는 로컬 통합 소스에서 Cloud Build 불변 이미지(`98d5cf37…`, 이미지 SHA-256 `5ba1fe1c…`)를 생성했다. Cloud Run을 먼저 유지보수 모드로 배포하고 실제 Firebase Auth 세션 철회, 직접 API 가입·로그인·초기 설정·학교 승인 전 쓰기 차단·Origin 검사를 통과시켰다. Hosting 새 출시 `1792424929499000`에는 허용 목록 97개, 4,076,850바이트를 반영했다. Hosting 경유 시험 후 Cloud Run 리비전 `think-grow-api-00016-qfx`를 활성화했고, 최종 세션 철회 시 기존 세션 401을 확인했다. 공개 파일 97/97의 바이트 수와 SHA-256이 산출물 manifest와 일치했으며 `/ready`는 200, `production_ready: true`, `release_scope: limited_online_pilot`, `legacy_feature_parity: false`를 반환했다. 합성 계정·임시 설정은 정확한 ID로 삭제를 재확인했다. 기존 학생 데이터·Firestore 스키마·Storage 객체·Auth 설정·IAM·백업 일정은 변경하지 않았다. 기능별 수업 사용과 실물 기기/35명 동시 사용은 이번 배포 점검 범위에 포함하지 않았다. Firebase CLI는 Hosting `release complete`와 `Deploy complete!` 뒤 로컬 update-check 오류로 종료 코드 1을 반환했지만 Firebase API·실제 Hosting 경유 테스트·97개 파일 해시로 출시를 독립 확인했다.
- 2026-10-20 로컬 회귀: 전체 Python **728개 테스트 발견, 66개 건너뜀, 나머지 통과**; 기능 집중 테스트 138개 통과/1개 건너뜀; 핵심 브라우저·게임 Node 테스트 55개 통과/1개 환경 제한 건너뜀. 격리된 Firebase demo 에뮬레이터 회귀는 교육과정·평가·학습·백업을 포함해 213개 통과, 기반 점검 22개 통과, Auth Emulator 세션 철회 동작 1개는 미검증으로 남았다. 운영 프로젝트의 실제 Auth 철회는 위 배포 전후 테스트에서 별도로 통과했다.
- 2026-10-20 단계 6~7 최신 반영: Cloud Run 리비전 `think-grow-api-00018-6g8`의 불변 이미지 `35d773e1…`을 활성화했고 `/health`·`/ready` 200, Hosting 경유 가입·로그인·설정 경계·Origin 차단·세션 철회 401을 다시 검증했다. 공개 범위의 백업 주의 안내도 갱신해 Hosting 출시 `1792479873944000`으로 게시했다. 공개 산출물 292/292가 HTTP 200이며 `dist/firebase/build-manifest.json`과 크기·SHA-256이 모두 일치한다(10,206,051바이트; manifest 파일 SHA-256 `3ed027dbd27513a85692e12896767cbc224946c6fdb759695345bda3f5ae5705`). Cloud Run 서버 입력 113개도 GitHub `main`의 기준 커밋 `7f7f335b2a4185339874230d0522dfd091b0f343`과 파일 blob SHA 전부 일치했다.
- 백업 단계 7 검증: `test_firebase_backup.py` 33개, `test_firebase_backup_modules.py` 23개, demo Auth·Firestore·Storage 에뮬레이터의 `test_firebase_backup_emulator.py` 6개 통과. 합성 게임 제출물의 실제 SDK 기반 백업·해시 확인·격리 namespace 복원·정리와 모듈 공유/제출 소유권 검사를 확인했다. 이 에뮬레이터는 운영 Cloud Storage가 아니므로 운영 저장소에 대한 실제 복원 검증을 의미하지 않는다.
- Cloud Scheduler `think-grow-account-backups`는 `*/5 * * * *`로 활성화되어 있으며 2026-10-20T07:05:04Z 호출이 활성 리비전에서 HTTP 200을 반환했다. 점검 모드 전환 중 옛 리비전에서 HTTP 503이 발생한 뒤 복구된 이력도 확인했다. HTTP 200은 스케줄러 호출 성공이지 개별 교사의 백업 파일 생성·복구 성공을 증명하지 않는다. 실제 교사 정책/자료를 시험용으로 변경하지 않았고, 운영 Cloud Storage·Firestore 복원 리허설은 보존 정책 미확정으로 수행하지 않았다.
- Hosting CLI는 새 버전을 `release complete`로 게시했지만 로컬 인증/update-check 오류로 종료 코드 1을 반환했다. Firebase Hosting API 출시 정보, 공개 파일 292개 해시, 활성 서비스 시험으로 반영을 독립 확인했다. 다음 CLI 사용 전 Firebase CLI 재인증이 필요할 수 있다.
- `node tests/run_firebase_preview.js`: 실제 Chromium + 모의 API로 정적 게임 4개 격리, 교사만 관제실 접근, 승인 카탈로그 설치, 본인 설치 모듈 상태, 내장·설치형 게임 QR, 학생 세션·설치형 서버 경로, 익명 투표를 통과했다. 실물 기기·실운영 API 검증은 아니다.
- 추가 로컬 회귀: `node tests/test_firebase_cloud_ui.js` 13개, `node --test tests/test_game_gateway.js` 9개, `node --test tests/test_cloud_games_runtime.js` 2개, `node --test tests/test_game_hub.js` 11개, `node tests/run_cloud_engines_browser.js` 4개 엔진/실제 WebSocket(합성 신원·저장소), `RUN_GAME_HUB_INTEGRATION=1 node tests/run_game_hub_browser.js` 9개 화면 단계가 모두 통과했다. 모든 장비 시험은 에뮬레이션/합성 기반이며 실물 기기는 0대다.
- 2026-12-02 GAME-V15: 엔진 게임 5종(alley8, donut, pico, edu-runner-3d, eduworld-3d)과 엔진 브리지(`cloud/engine_bridge.py`)·`/internal/engines/`·엔진 입장권 경로를 API 이미지에서 제거했다(마켓 서버형 제품으로 운영). 위 줄의 `test_cloud_games_runtime.js`·`run_cloud_engines_browser.js` 기록은 제거 전의 것이다.
- 2026-10-18 전체 Python 회귀 보충: 임시 폴더를 저장소 내 허용 경로로 지정해 전체 발견 검사를 실행했다(510개, 59개 skip). 유일한 실패는 기존 루트 구조 허용 목록에서 이미 추적 중인 `AGENTS.md`, `.mece`, `.opencode`, `firebase.production.json`이 빠진 검사 명세 불일치였다. 허용 목록을 보완한 뒤 `test_unified_hub.py` 4개 전체 통과를 확인했다. 전체 510개 재실행은 아직 하지 않았다.
- 2026-10-18 배포 패키지 빌드 점검: `scripts/build_release.py`가 버전 3.0, 325개 파일 패키지를 생성했다. 로컬 산출물 manifest는 작업 전 HEAD를 가리키므로 GitHub 릴리스 자산으로 사용하지 않았다. 온라인 Firebase 갱신은 별도 허용 목록 Hosting 산출물 및 불변 Cloud Run 이미지로 수행했다.
- 로컬 Docker CLI는 없지만 Cloud Build로 불변 이미지를 성공적으로 빌드했다. `scripts/firebase_deploy.py inspect`로 Firebase Hosting과 활성 Cloud Run 리비전을 읽기 전용 확인했다. Hosting CLI는 출시 완료 뒤 업데이트 확인 오류와 종료 코드 1을 남겼으나, Firebase Hosting API·공개 파일 해시·실사이트 브라우저 시험으로 반영을 확인했다.
- 증거: `deployment-state.json`, `tests/device-results/firebase-emulator-smoke.json`, `firebase-preview-browser.json`, `firebase-live-browser.json`. 브라우저 증거와 캡처는 Git에서 제외한다.

`/ready`의 `production_ready: true`는 이 배포 이미지의 서비스 활성화·인증 경계 확인을 의미한다. 동시에 `release_scope: limited_online_pilot`, `legacy_feature_parity: false`를 반환한다. 모든 기능·실제 수업 품질·기관 적법성을 인증한 것으로 해석하지 않는다.

## 4. 남아 있는 범위와 제한

- **기능 동등성·안내 정정:** 온라인 화면과 서버 코드에는 학습 통계, 수업 템플릿·일회용 QR 입장, 동료 피드백, 학생 맞춤 지원, 음성 피드백, 문제 패키지 교환, 개인정보 요청함과 함께 과제·공지, 교실 도구, 성장 기록, 직소 탐구, AI 문항 작성, 게임 콘텐츠 관리가 배포되어 있다. 이전 범위 안내 중 이들 기능이 없다고 적은 부분은 부정확했다. 이번 온라인 검증은 배포 이미지·인증 경계·유지보수/학교 승인 쓰기 차단·정적 파일 해시를 확인했으나, 기능별 로그인 후 실제 수업 흐름과 권한별 종단 간 동작까지 인증한 것은 아니다. 온라인판은 여전히 제한 시범판이며 로컬 전체 기능 동등성을 뜻하지 않는다.
- **게임:** 실제 Hosting에서 정적 게임 4종을 각각 독립 경로로 제공하며 진행 기록은 평가 자료에 저장하지 않는다. 게임 관제실에 방 코드·QR 발급 화면이 있어도 실제 엔진 실행과 다인용 플레이를 보증하지 않는다. 8번 골목·에듀 파크·도넛 등 기존 엔진의 전용 온라인 실행 서버 연결과 실제 동시 플레이 검증은 남아 있다.
- **새 온라인 화면의 검증 범위:** 승인된 정적 카탈로그·계정별 게임 표시/복원 UI와 학생 QR 입장 화면이 Hosting에 반영됐고 대응 Cloud Run 소스도 갱신됐다. 로그인 전 차단과 정적 자산·게임 실행은 실사이트에서 확인했다. 실제 교사 계정으로 게임 설치/복원, 실제 학급·학생 QR 사용은 검증하지 않았다. 카탈로그 밖 ZIP/실행 코드는 제공하지 않는다.
- **백업/영구 삭제:** 수업 종료 선택·영속 요청·정기점검 재개를 배포했고, 전용 합성 계정의 실제 문서·첨부 백업과 무결성·격리 복원·정리를 검증했다. 백업 버킷의 공통 최소 1일 영구 잠금은 사용자의 별도 승인을 받아 적용했다. 교사별 보유 기간과 공통 잠금은 별개이며 자동 만료 삭제나 운영 자료 덮어쓰기 복구는 제공하지 않는다. 2026-10-21 소스에는 누락 자료만 create-only로 복구하는 기능을 추가해 demo 에뮬레이터에서 시험했으나, 아직 GitHub·Cloud Run·Hosting에 반영하지 않았고 운영 계정에서 실행하지 않았다. 이번 실제 시험에 없는 게임 ZIP 등 자료 유형은 demo 검증과 구분한다.
- **실물/성능/AI:** 실제 스마트폰·학교 Wi-Fi·35명 동시 수업·로그인 3초 p95·실제 유료 AI 품질은 미검증이다. 교사 개인 설정 기록은 자가 보고이며 이러한 시험을 자동 충족시키지 않는다. Tesseract 한국어 패키지를 이미지에 포함했지만 실제 수업 손글씨 OCR 품질은 별도 확인한다.
- **보안 경계:** Hosting 연동을 위해 Run 호출 권한은 공개다. 직접 Run URL도 인터넷에서 호출할 수 있으나 자료는 앱 인증·권한·학교 확인으로 보호한다. WAF/IP 제한·운영 부하/침투 시험은 별도다.
- **기존 자료/형상:** 기존 SQLite 및 로컬 원본은 자동 이관·변경·삭제하지 않았다. Hosting 안내 변경 외에 운영 자료를 수정하지 않았다. Cloud Run에 포함된 서버 파일 113개는 배포 준비 당시 GitHub `main` 기준 커밋 `7f7f335b2a4185339874230d0522dfd091b0f343`과 blob SHA가 모두 일치했다. 최신 Hosting 출시·검증과 백업 범위는 [7단계 결과](../docs/online-stage7-results-2026-10-20.md)에 기록했다.

## 5. 재현·점검·복구

작업 위치는 저장소 루트다. 아래 운영 명령은 실제 프로젝트를 변경하므로 운영자가 의도한 때에만 실행한다. 동시에 여러 배포 단계를 실행하지 않는다.

```powershell
# 로컬 전용 검증: 실제 프로젝트를 사용하지 않음
python -B scripts/firebase_local.py test
node tests/run_firebase_preview.js

# 읽기 전용 실제 상태/브라우저 점검
python -B scripts/firebase_deploy.py inspect
node tests/run_firebase_live.js

# 새 코드 배포: 먼저 점검 모드, 불변 이미지와 양쪽 경로 검증 후 활성화
python -B scripts/firebase_deploy.py build
python -B scripts/firebase_deploy.py deploy
python -B scripts/firebase_prepare.py
node cloud/node_modules/firebase-tools/lib/bin/firebase.js deploy --only hosting --config firebase.production.json --project schoolclassscorecheck --non-interactive
python -B scripts/firebase_deploy.py verify-app
python -B scripts/firebase_deploy.py verify-hosting
python -B scripts/firebase_deploy.py activate
python -B scripts/firebase_deploy.py verify-active
```

빌드 뒤 연결이 끊기면 새 빌드를 중복 생성하지 말고 `resume-build`로 기존 빌드를 재조회한다. 인증 철회 시험을 다시 할 때는 `verify-auth`를 사용한다. 이 시험 명령은 고유한 합성 교사/인증 fixture를 잠시 생성·정리하므로 읽기 전용 점검과 구분한다.

장애 시 먼저 운영 상태와 직전 정상 이미지/리비전을 확인한다. 긴급 쓰기 중지는 `deploy`로 같은 이미지를 점검 모드로 되돌린다. 더 빠른 공개 차단이 필요하면 운영자가 Cloud Run의 공개 호출 권한을 회수한다(Hosting API도 멈춤). 자료/버킷/프로젝트를 삭제하거나 결제를 바로 끊지 않는다. 화면 문제는 Firebase Hosting의 이전 출시 버전으로 복구할 수 있다. 이미지 복구는 Cloud Run의 검증된 이전 리비전으로 트래픽을 전환하되 **자료 스키마 하위 호환성을 먼저 확인**한다. 2026-10-30 배포 직전 정상 활성 리비전은 `think-grow-api-00084-vom`, 현재 활성 리비전은 `think-grow-api-00049-hqw`다. 각 리비전의 상태·이미지를 먼저 대조한 뒤 복구한다. 직전 Hosting 출시는 `1793232984689000`, 현재 출시는 `1793319106448000`이다.

상태 주소에 `/healthz`를 쓰면 Google 공개 프런트엔드의 예약 경로와 충돌할 수 있어 `/health`를 사용한다. [공식 Cloud Run 제한](https://docs.cloud.google.com/run/docs/known-issues#reserved-url-paths). 비용 알림은 차단이 아니므로 [결제 예산 콘솔](https://console.cloud.google.com/billing?project=schoolclassscorecheck)과 사용량을 정기 확인한다.
