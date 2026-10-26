# A10 엣지 요청 제한 및 A06·A07 재검증 보고서

확인일: 2026-10-25
상태: A06·A07 합성 재검증 통과. A10 엣지 제한은 현재 운영 경로에 안전하게 붙일 수 없어 정확한 설정과 운영 인계 조건을 기록했다. 실제 GCP 설정·DNS·배포는 변경하지 않았다.

## A10 엣지 제한

### 현재 구조

- 루트 firebase.production.json은 /api/**를 us-central1의 think-grow-api Cloud Run 서비스로 직접 rewrite한다.
- 익명 답안 비교 페이지는 현재 같은 웹 출처에서 /api/essay/public-anonymous-compare를 호출한다.
- 현재 Cloud Run 기본 서비스 URL도 공개 접근 경로다. 최신 엣지 설정·인그레스 상태는 이 검토에서 운영 프로젝트에 접속해 확인하지 않았다.
- 앱 내부에는 이미 공유 Firestore rateLimits를 쓰는 제한이 있다. 요청은 IP 기준 300초에 180회, 실패는 별도 600초에 40회이며, 키 원문은 저장하지 않는다.

### 지금 설정만 붙여서는 보호되지 않는 이유

Cloud Armor 정책은 외부 Application Load Balancer의 백엔드 서비스에 붙인다. Cloud Run은 서버리스 NEG로 연결할 수 있지만, Google 문서에 따르면 Cloud Run 기본 URL로 직접 접근하는 경로도 Cloud Armor를 거치게 해야 한다. 그렇지 않으면 공격자가 로드 밸런서를 우회할 수 있다.

기존 Firebase Hosting rewrite는 Cloud Run 서비스에 직접 연결되어 있다. 기존 서비스의 인그레스를 internal-and-cloud-load-balancing으로 바로 바꾸면 현재 Hosting rewrite가 계속 작동한다고 보장할 수 없고, 프로젝트의 배포 게이트 문서는 이 경로의 중단 위험을 명시한다. 그러므로 현재 서비스에 LB와 Cloud Armor만 추가하거나 기존 서비스 인그레스만 변경하는 방식은 안전한 완료가 아니다.

### 권장 규칙

전용 엣지 경로를 설계할 때 아래 값을 초기 후보로 사용한다.

- 대상 호스트: 운영자가 소유·관리하는 API 전용 사용자 도메인. web.app 하위 도메인은 DNS를 새 로드 밸런서로 이동할 수 없다.
- 백엔드: Cloud Run 서버리스 NEG에 연결된 외부 Application Load Balancer 백엔드 서비스의 Cloud Armor backend security policy.
- 일치 조건: request.path == "/api/essay/public-anonymous-compare" 이고 request.method가 GET 또는 HEAD.
- 동작: IP별 throttle, 300초에 180회까지 허용, 초과 시 429.
- 출시 순서: preview에서 최소 하루의 정상 트래픽과 학교 NAT 영향을 로그로 점검한 뒤에만 enforce 여부를 결정한다. 대량 차단(ban)은 시작 설정으로 사용하지 않는다.
- 앱 내부 제한: 기존 Firestore 기반 180/300초 및 실패 40/600초 규칙을 유지한다. 엣지 제한은 앱의 유효 토큰 검사나 실패 집계를 대체하지 않는다.

180회/300초는 현재 앱의 요청 창과 맞춘 초기 설정 제안이며 엄격한 사용량 보증이 아니다. Cloud Armor의 한도는 근사치로 집행되고 backend별로 적용된다. 학교망처럼 여러 사용자가 같은 공인 IP를 공유할 수 있으므로 로그와 실제 정상 트래픽을 보고 조정해야 한다.

### 권장 이행 방식

1. 운영자가 API 전용 하위 도메인과 DNS 관리자를 확정한다.
2. 기존 로그인 API와 별도인 익명 비교 전용 Cloud Run 서비스/경로를 준비한다. 해당 서비스에는 익명 비교 GET/HEAD만 허용하고, 공유 Firestore에서 유효한 만료 전 세션을 읽는다.
3. 해당 Cloud Run 서비스에 서버리스 NEG, HTTPS Load Balancer, Cloud Armor backend policy를 붙인다. 서비스 직접 URL 우회는 Cloud Armor 문서가 안내하는 방식대로 인그레스 제한 또는 기본 URL 비활성화로 막는다.
4. 기존 think-grow-api의 익명 비교 경로는 거부하도록 하고, anonymous-display.html은 새 API 전용 호스트로 요청하게 한다. 공개 페이지가 credentials: omit으로 요청하므로 교사 세션 쿠키는 이동시키지 않는다. 허용 Origin은 현재 학생용 웹 호스트로 제한한다.
5. preview 로그로 교실 NAT에서의 정상 요청을 확인한 다음, 운영자가 승인한 시간에 제한을 적용한다. 기존 Firebase Hosting API rewrite와 다른 API 경로의 인증·세션은 유지되는지 별도 회귀 검증한다.

이 경로는 코드, Cloud Run 서비스, LB, Cloud Armor, DNS, 인증서 설정을 포함하는 후속 구현이다. 현재 승인 범위와 저장소에서 이를 운영 프로젝트에 생성하거나 전환하지 않았다.

### 담당자와 필요한 결정

- 인프라 결정 및 롤아웃 책임: schoolclassscorecheck GCP 프로젝트 소유자 또는 지정된 인프라 운영자.
- Cloud Armor 정책 생성·수정: roles/compute.securityAdmin. 백엔드 서비스에 정책 연결: roles/compute.networkAdmin. 로드 밸런서 구성은 roles/compute.loadBalancerAdmin 또는 roles/compute.networkAdmin, NEG 생성·수정에는 roles/compute.instanceAdmin 권한이 필요할 수 있다. 프로젝트 소유자는 최소 권한 역할을 지정한다.
- 전용 호스트 DNS: 해당 도메인의 DNS 관리자.
- Cloud Run 전용 서비스와 기존 경로의 변경: 애플리케이션 배포 담당자.
- 로드 밸런서·보안 정책 비용: 프로젝트 결제/예산 책임자의 사전 확인.
- 시작 전 확인할 사항: 사용할 소유 도메인, API 전용 호스트 이름, 비용 담당자, preview 로그를 확인할 운영자, 시행 가능 시간.

프로젝트 문서에는 월 예산 알림이 기록되어 있으나, 예산 알림은 자동 비용 상한이 아니다. 비용 판단은 결제 책임자가 해야 한다.

## A06·A07 재검증 결과

합성 SQLite/Firestore fixture 및 통제된 DOM 검증만 실행했다. 실제 Firebase, 운영 자료, 교사·학생 계정, 브라우저 세션은 사용하지 않았다.

- A06 로컬: tests/test_essay_stage2.py, 27 tests OK.
- A06·A07 Cloud: tests/test_firebase_learning_extensions.py, 57 tests OK. A06 성취기준 증거 집계 및 A07 선택 분포 시나리오가 포함된다.
- A07 로컬 형식 집계: tests/test_essay_extensions.py 전체 28 tests OK. 별도 직접 선택 실행한 핵심 분포·문항 버전·참/거짓·연결·순서·단답·빈칸·서술형 5개도 모두 OK.
- 온라인 UI 회귀: node --test tests/test_essay_browser.js, 31 passed.
- Cloud UI 통제 smoke: tests/test_firebase_cloud_ui.js, 18 checks passed. A06 학생별 근거와 A07 선택 분포/문항 형식별 요약을 포함한다.
- 상세 수치와 범위: .mece/runs/a06-a07-recheck-20261025/verification.json.

검증은 합성 데이터와 테스트 대역 기준이며 라이브 트래픽의 성능, 실제 tablet UI, Firebase 운영 권한·정책, GCP 엣지 제한 적용은 입증하지 않는다.

## 변경 및 제한

- 이 셀에서는 제품 소스, Firebase 설정, Cloud Run, IAM, DNS, Firestore 자료를 변경하지 않았다.
- 저장소 지침의 .mece/Run-Cell.ps1은 현재 저장소에서 찾지 못해 지정된 합성 검증 명령을 직접 실행했다.
- Cloud Armor 공식 근거: [요청 제한 개요](https://docs.cloud.google.com/armor/docs/rate-limiting-overview), [요청 제한 설정과 IAM 역할](https://docs.cloud.google.com/armor/docs/configure-rate-limiting), [Cloud Run과 통합 및 직접 URL 우회](https://docs.cloud.google.com/armor/docs/integrating-cloud-armor?hl=en), [Cloud Run 인그레스](https://docs.cloud.google.com/run/docs/securing/ingress?hl=en), [정책이 연결되는 보호 지점](https://docs.cloud.google.com/armor/docs/security-policy-overview), [로드 밸런서 IAM 역할](https://docs.cloud.google.com/load-balancing/docs/access-control).

미해결 항목은 도메인·비용·운영 책임자가 확정된 뒤 별도 구현 및 출시 승인을 받아야 한다.

## 2026-10-26 진행 확인

사용자가 현재 보유한 사용자 소유 도메인이 없다고 확인했다. 따라서 API 전용 호스트와 TLS 인증서를 준비할 수 없어 Cloud Armor 엣지 제한 구현·운영 적용은 도메인 확보 전까지 대기한다. 기존 Firebase 기본 호스트와 Cloud Run 직접 경로를 임의로 바꾸지 않는다. Firestore 기반 앱 요청 제한은 계속 사용한다.
