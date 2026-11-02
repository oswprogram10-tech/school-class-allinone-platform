# G4 클라우드 실검수와 개별 패키지 진행 기록

작성일: 2026-11-02. 범위: 사용자 승인에 따른 schoolclassscorecheck / us-central1 전용 시험 자원. 운영 API 배포·실제 학생 자료 변경은 제외했다. 아래 성공은 개발 후보의 시험 결과이며 G4 전체 완료나 공개 배포 승인이 아니다.

## 합성 컨테이너 실검수

전용 비공개 풀(NO_PUBLIC_EGRESS), 제한된 빌더 계정과 digest 고정 미러를 이용한 빌드 b840b360-b622-49f4-8f4e-4fda306b28c4가 성공했다. 결과 이미지 digest는 sha256:803e4e7c3a7ee7b089d19313acf2305afa8d814b8759a15f5003bf1957f1b476이다.

- 익명 직접 호출 403, 허가된 합성 건강 검사 200, 권한 없는 게임 신원의 호출 403을 확인했다.
- 외부 example.com 연결 실패, 합성 Firestore 문서/GCS 빌드 원본 접근 403, 데이터·토큰 발급 권한 조회 결과 빈 목록을 확인했다. 실제 학생 문서나 Secret 값은 읽지 않았다.
- own metadata endpoint 도달 가능성은 확인했다. 플랫폼 키는 전달하지 않았지만 모든 클라우드 신원 접근이 불가능하다고 표현하지 않는다. 조직·폴더 부모 없음, 프로젝트·시험 자원 정책과 런타임 신원에 대한 Cloud Asset IAM 검색 결과를 함께 기록했다.
- 서로 다른 두 실제 프로세스에서 반별 진행이 분리됐고, 외부 반의 restore 및 오래된 fence를 거절했다.
- 동일 digest의 새 리비전이 복구 전 게임 접속에 503을 반환한 뒤 이전 진행을 복구했고 프로세스 ID가 달라졌다.
- 30개 동시 HTTPS 요청이 성공했다(p50 0.562초, p95 0.704초). 한 운영자 신원의 합성 연결 30개이며 독립 학생 계정 30개 또는 실제 기기 30대 검수가 아니다.
- 합성 제어부 저장은 메모리와 시험 JSON이다. 실제 분산 Firestore 트랜잭션·Scheduler·운영 게이트웨이 전체의 실검수와 구분한다.

원문: .mece/runs/g4-recovery-20261101/live-security-results.json(11개), live-recovery-results.json(9개), live-build-result.json, live-image-inspection.json, live-cleanup.json. 실패한 최초 Firestore 경로 요청과 수정 후 결과는 별도로 보존했다.

## 발견하여 수정한 사항

1. Cloud Run이 자동 주입하는 PORT를 명시하면 서비스 생성이 거절됐다. 템플릿에서 명시 설정을 제거했다.
2. 실제 API는 false인 invokerIamDisabled와 0인 minInstanceCount를 생략한다. 생략을 올바른 기본값으로 정규화하되 명시된 비정상 값은 계속 거절한다.
3. 게임 ID·반·회차 정보를 명시하고, 설치 별칭과 원본 게임 ID를 구분해 공통 어댑터가 교차 반/회차 요청을 거절하도록 연결했다.
4. 독립 어댑터의 표시 이름 누락으로 러너의 교사 API가 실패할 수 있어 가명 표시 이름과 기본값을 넣었다. 학생의 교사 API 거절 응답은 401도 허용하며 실제 상태 코드를 기록한다.
5. 러너의 클라우드 상태에 DB가 들어 있어도 rooms만 복구하던 누락을 수정했다. gzip SQLite snapshot과 무결성/필수 스키마 검사를 거친 복구를 연결했다. 압축 해제 한도 8MiB, 상태 전송 한도 128KiB를 유지하며 초과 시 실패한다. 로컬 교사 DB는 메모리 체크포인트로 되돌리지 않는다.

Cloud Run의 쓰기 가능한 임시 파일시스템을 읽기 전용 rootfs라고 표현하지 않는다. 이미지 실행 UID 10001:10001을 확인했으며 별도 PID 한도까지 증명한 것은 아니다. Direct VPC egress는 firewall rule logging을 지원하지 않아 로그 부재를 차단 증거로 쓰지 않았다. 실제 목적지 요청 결과와 네트워크·IAM 설정을 구분해 기록했다.

공식 근거: [컨테이너 계약](https://docs.cloud.google.com/run/docs/container-contract), [Direct VPC egress 제한](https://docs.cloud.google.com/run/docs/configuring/vpc-direct-vpc), [서비스 신원](https://docs.cloud.google.com/run/docs/securing/service-identity).

## 개별 게임 후보

scripts/build_server_game_bundle.py는 저장소가 소유한 고정 recipe로 client.zip과 windows-server.zip을 만든다. 게임별 서버 실행 프로그램을 다시 만들지 않고 공통 워커와 공통 클라우드 어댑터를 사용한다. 기존 DB·기록·백업은 복사 대상에서 제외한다. 골목길 기본 문제 seed만 명시적으로 허용한다.

골목길·도넛·피코·러너의 추출된 Windows 후보를 임시 설치 위치에 시험용 키로 서명하여 실행했다. 동적 포트, 원본 엔진 경로 불사용, 공유 플랫폼 비밀/TLS 개인키 미전달, 교사 앱 위임, 실제 자식 강제 종료 후 복구를 확인했다. 설치 모듈이 내장 게임과 같은 ID여도 설치본 entry/포트를 사용한다. 버전·패키지 digest·반별 데이터 경로와 실행 직전 재검증을 적용했다. 설치 목록이 비어 있으면 내장 목록을 자동 복구하지 않는다.

후보의 production_trusted는 false, 모든 실행 모드 availability는 unverified다. 실제 운영 서명·release-lock·저작권·브라우저·설치 호스트 수용 조건을 충족하기 전에는 지원 완료로 표시하지 않는다. 명칭 signed_windows_bundle은 목표 artifact 형식이며 이 개발 후보가 실제 배포 서명을 받았다는 뜻이 아니다.

개별 클라우드 빌드/접근 제어/상태 왕복 결과는 per-game-cloud/<game>/result.json과 build-result.json에 기록한다. 공통 합성 컨테이너 검사와 게임별 실제 컨테이너 검사를 합산해 동일 검사를 중복 집계하지 않는다. 러너 Linux 클라이언트는 6.19.3 생성기를 임시 폴더에서 실행해 준비했고, 공식 Prisma 엔진 해시 a2924eab1c78a0a7bb67edac5738939fa10589ef073af5542f53812a22e4a7d8과 대조했다. 원본 Windows 생성기/DB/환경 파일은 변경하지 않았다.

## 로컬 Firebase 검수

demo-think-grow 전용 Auth/Firestore/Storage 에뮬레이터에서 test_firebase_completion.py 4/4가 통과했다. 원래 운영 자격 증명과 환경변수를 전달하지 않았고 종료 후 에뮬레이터도 중지했다. Firebase CLI 15.34.0을 사용했으며 CI 고정 15.19.1과 버전 차이가 있다. 예전 스킵 96개 전체를 검증했다는 뜻은 아니다.

## 자원 정리와 남은 조건

합성 시험용 Cloud Run 두 개와 정확한 generation의 빌드 자료를 삭제했고 임시 런타임 신원 가장 권한도 제거했다. 개별 게임 테스트 서버/빌드 자료는 각 finally에서 정리하며 최종 집계는 verification.json에 기록한다. 이미지·미러 캐시·기존 전용 풀/버킷 및 신규 전용 VPC/서브넷·IPv4/IPv6 차단 규칙은 유지한다. 저장 등 잔여 비용이 생길 수 있다.

자동 운영 제어 계정에 프로젝트 전체 builds.create, run.services.setIamPolicy 또는 Editor/Owner를 주지 않았다. 이번 실검수는 목적지와 이름이 제한된 운영자 시험 도구로 실행했다. 자동 운영 배포 권한·분산 Scheduler 경로는 별도 미완료다.

에듀월드 자산팩 계약·설치 연결, 게임별 최종 신뢰 릴리스 통합, 브라우저 쿠키/CORS/WS·55분 재인증 실검수와 학교 LAN/기기 수용 조건이 남았다. 교사/학생/학부모 앱 전체 패키징과 별도 설치판 저장소 출하는 후속 범위다. G4 전체 완료 후에만 사용자 지시에 따라 6단계를 시작한다.

## 시험 도구 보정 이력

ready_service 인자 누락, SQLite 검수의 기본 키/명시적 close, 401/403 예상 차이는 시험 도구 보정으로 별도 보존했다. 러너 g4.5의 실패를 통과로 바꾸지 않고 수정본 g4.6을 새 폴더/새 digest로 검수한다. 원문은 per-game-cloud/harness-corrections.json 및 각 버전 결과다. 자산 직접 제작·무료 공개 배포 허용은 2026-11-02 사용자 답변으로 확인해 에듀월드 자원팩 계획에 반영했다.

## 최신 집계

골목길·도넛·피코 각 14개, 러너 g4.6 15개의 실제 클라우드 검사가 통과했다. 각 이미지 digest와 빌드 ID는 verification.json에 기록했다. 실패한 러너 g4.5를 이 통과 목록에 포함하지 않는다. 재조회에서 시험용 게임 서비스는 0개이며 운영 API는 00058-976 / 트래픽 100%다. 관련 Python 201개·Node 31개·별도 Firebase completion 4개가 통과했고 건너뜀은 없다.

에듀월드 자원 계획기는 6,031개 카탈로그 모델 외에 비공개 카탈로그 항목이 아닌 실내 모델 등을 포함해 추적 GLB 6,070개 전부와 참조/메타자료를 조사했다. 11,866파일 / 1,990,128,131바이트를 32MiB·800파일 이내의 61팩으로 계획했다. 이는 실행에 필요한 모델 자원 계획이며 3.1GB 개발 자료 전체의 배포를 뜻하지 않는다. 아직 ZIP 생성·서명·설치·mount는 하지 않았고 production_trusted=false, installable=false다. 계획기의 5개 합성 검사가 누락·경로 이탈·외부 참조·손상·크기·변조를 검증했다.


## 2026-11-02 실제 자원 저장소 후속 검수

사용자가 승인한 시험 자원 범위에서 `schoolclassscorecheck-server-game-build` 버킷의 고유 `g4-resource-validation/<run>/` 경로와 `g4ResourcePackValidation/<run>/gameResourcePackReleases` 하위 문서만 사용했다. 기존 운영 릴리스·계정·수업 자료는 읽거나 수정하지 않았다. 임의 생성한 메모리 내 시험 서명키의 공개키를 이 시험 publisher에만 주입했으며, 앱 신뢰키와 실제 후보 서명은 변경하지 않았다.

실제 후보의 최소/최대 크기 자원 ZIP 2개(합계 8,134,761 bytes)로 10개 검사가 통과했다: 미검증 모드 활성화 거절, 실제 서명 릴리스 등록, 동일 릴리스 재등록, 두 팩의 generation 고정 range read와 SHA 확인, HEAD, 잘못된 세션 거절, 미등록 경로 거절, 캐시된 index 사용 중에도 철회 재확인, 활성 포인터 미변경. 세션 인증 자체는 합성 주입이므로 실제 Firebase 계정·HTTPS 쿠키·브라우저·Cloud Run 전체 검수를 대신하지 않는다. 61팩 전체 업로드 검수도 아니다.

최초 실검수는 Firestore SDK의 `Transaction not in progress`로 실패했다. 실패 기록은 `live-resource-results-attempt1.json`에 보존했다. `cloud/resource_pack_release.py`를 SDK `transactional` 실행 방식으로 수정해 자동 시작·재시도를 적용했다. 수정 후 결과는 `live-resource-results.json`이며 시험 GCS 객체 3개와 격리 문서를 정리했고 남은 객체 0개를 확인했다.

배포 준비에서도 누락을 수정했다. `scripts/firebase_deploy.py`의 명시적 압축 목록에 `cloud/resource_pack_store.py`, `cloud/resource_pack_service.py`, `서버/game_resource_packs.py`를 추가했다. GLB가 기본 컨테이너에 다시 포함되던 선택 규칙과 Docker 예외를 제거해 모델은 자원팩 제공 경로를 사용하도록 했다. 기본 catalog는 계속 포함한다. 자원팩 자동 검사 9개와 배포 범위 검사 4개가 통과했다.

사용자는 기존 서명 도구/키 위치를 모른다고 답했다. 현재 저장소의 배포 자동화에도 게임 서명 생성 경로를 찾지 못했다. 기존 공개키만으로 개인키를 복원할 수 없으므로 새 서명 수단 설정에 관한 사용자 결정을 요청했다. 후보는 여전히 unsigned/unverified이며 정식 등록·활성화·Cloud Run 배포·브라우저 실검수는 남아 있다. `phase5_complete=false`; `phase6_started=false`.


## 2026-11-02 새 서명 수단과 전체 팩 실검수

사용자가 기존 서명 수단을 모른다고 답한 뒤 새 Windows 보호 키 생성과 공개키 추가를 승인했다. `scripts/sign_game_release_windows.py`를 구현했고 기존 프로젝트 공개키를 보존했다. 개인키는 Windows current-user DPAPI로 저장소 밖에 암호화 보관했다. `docs/game-modules/windows-game-signing-2026-11-02.md`에 경로·공개키·복구 제한·연구 근거를 기록했다. 61팩 후보의 `package.sig`를 생성하고 신뢰키 검증을 통과했다. 기본 팩 생성/후보 준비 도구는 이 새 게임 릴리스 키 ID를 사용한다.

서명된 61팩 전체(299,405,205 archive bytes)를 격리된 실제 GCS/Firestore 경로에 등록했다. 각 팩마다 파일 1개를 generation 고정 range read로 취득해 SHA를 대조했으며, 활성화 거절·HEAD·잘못된 세션·미등록 경로·철회·활성 포인터 보존을 포함한 68개 검사가 통과했다. 각 ZIP의 모든 파일 검사는 로컬 G1/아카이브 검사와 업로드 검증에서 수행했고, 온라인 조회는 팩별 대표 파일 61개다. `live-resource-full-results.json`에 원문과 객체 62개 삭제/남은 객체 0개/격리 문서 삭제를 기록했다. 운영 릴리스 목록은 수정하지 않았다.

실제 Chrome CDP에서 loopback 게이트웨이→실제 `cloud/api_server.py`→자원 제공기→GCS 경로를 확인했다. 파일 SHA, HEAD 원래 크기/빈 본문, private cache, CORS 헤더 미허용, 비로그인 401, 다른 반 403, 미등록 자원 404를 검사했다. 신원 인증은 합성 세션이며 실제 Firebase 계정 검수가 아니다. Playwright 미설치에 따른 최초 하네스 실패를 보존하고 기존 Chrome CDP 방식으로 전환했다. 후속 통과 결과는 `live-resource-results.json`과 `live-resource-browser-bridge-results.json`에 있다. 첫 실제 API 하네스에서 favicon 경로에 fixture 설정 필드가 없던 오류도 기록했으며 Settings dataclass를 사용하도록 보정했다.

HTTP HEAD의 내부 POST 응답에서 빈 본문에 원래 에셋 Content-Length를 붙이던 오류를 수정했다. 내부 Content-Length는 실제 전송 바이트로, X-Resource-Content-Length는 원본 크기로 분리하고 게이트웨이가 최종 HEAD 헤더를 복원한다. 과거 통합 패치 생성 도구도 GLB를 기본 이미지에 다시 포함하지 않도록 맞췄다.

검증: 자원팩 관련 기존 회귀 42개, Cloud 자원 제공기 9개, Windows 서명 3개, 게임 계약 10개, 배포 범위 4개, Node 게이트웨이 2개가 통과했다. 서명 자체가 Cloud mode 검증을 뜻하지 않으므로 정식 후보의 mode는 계속 unverified이며 운영 등록/활성화하지 않았다. 별도 Cloud Run 시험 서비스에서 HTTPS 경로를 검수 중이다. `phase5_complete=false`; `phase6_started=false`.


## 2026-11-02 Cloud Run 자원팩 HTTPS 실검수 완료

전용 비공개 시험 서비스 `tg-g4-resource-d500ac09837c`에서 실제 Cloud Run → 기존 Node gateway → 실제 Python API 처리 함수 → 자원 제공기 → GCS의 Chrome HTTPS 검수가 통과했다. 전용 풀 빌드 `93030de4-8e94-4e16-b505-19110375f39b`, 이미지 `us-central1-docker.pkg.dev/schoolclassscorecheck/server-game-images/tg-g4-resource-d500ac09837c@sha256:759a21c7a131fb9ab7a4e0444b80dedca710a786092c4d1fa8045696921694f2`다. 익명 Cloud Run 호출을 거절했고 허용된 운영자 신원 아래에서 합성 게임 세션으로 파일 SHA·HEAD·private cache·CORS 미허용·비로그인/다른 반/미등록 자원 차단을 확인했다.

시험 서비스의 게임 신원은 합성이며 registry는 공개 메타데이터의 읽기 전용 시험 스냅샷이다. 실제 Firestore 등록·트랜잭션·철회 검사는 앞의 독립 실검수로 확인했다. 이 결과를 실제 Firebase 교사/학생 로그인이나 55분 이후 재인증을 검증한 것으로 해석하지 않는다. 시험 이미지는 기존 운영 이미지의 digest를 기반으로 현재 provider/API/gateway 코드를 덧붙이고 전용 합성 진입점만 실행한 검수 이미지이며 정식 게임 배포 이미지가 아니다.

시험 서비스·전용 런타임 계정·조건부 GCS 읽기 권한·임시 빌더 저장소 읽기 권한·빌드 원본을 정리했다. 해당 시험 팩/인덱스 객체 3개도 삭제했고 남은 객체는 0개다. 시험 이미지와 기존 전용 풀·캐시는 유지해 저장 등의 잔여 비용 가능성이 있다. 운영 `think-grow-api`를 배포하거나 정식 자원 릴리스를 등록/활성화하지 않았다. 검수 도구/결과는 `.mece/runs/g4-resource-pack-install-20261102/cloudrun/` 및 `live-resource-cloudrun-results.json`에 보존한다.

남은 G4 조건: 서명된 현재 후보는 실행 게임이 없는 자원 전용 G1 후보다. 실행 가능한 EduWorld 게임 릴리스와 연결하지 않고 검수 이미지 digest로 Cloud mode를 지원 완료로 바꾸지 않는다. G4 계획에 있는 실제 Firebase 입장/권한 철회/55분 재인증·최종 게임별 릴리스/lock·설치/LAN/기기 수용 조건은 별도 미완료로 유지한다. 이들 전체 완료 전에는 5단계 완료나 6단계 착수로 표시하지 않는다. 기계 판독 상태는 `PHASE5-STATUS-20261102.json`에 기록했다.


## 2026-11-02 에듀월드 실행 모듈과 통합 후보 후속 완료

`build_server_game_bundle.py`에 EduWorld의 고정 실행 파일/catalog 목록 기반 recipe를 추가했다. 실행 코드/Windows 서버 ZIP은 각각 약 1MiB 이내이며 모델은 ZIP에 포함하지 않는다. 공통 Cloud entry와 Windows worker에 체크포인트 훅을 연결했고, 교사 전용 HTML을 학생에게 거절한다. 공통 위임 토큰 API에 인증된 actor를 전달하여 설치형 EduWorld에도 개인별 신원이 유지된다. 기존 내장/설치 모듈의 비밀 선택을 공통 런타임이 맡고 게이트웨이의 별도 HMAC 생성 코드를 제거했다.

Windows 별도 추출 위치에서 실제 공통 워커 실행/강제 종료/복구를 검수했고, 공통 서버 번들 10개·계정/실행 15개·Node 워커/게이트웨이 8개·자원팩 회귀 42개가 통과했다. 익명 건강 검사 401과 합성 클래스 owner 정보, 하네스 정리 순서 보정은 실패/수정 이력으로 보존했다. G4.2의 실제 Cloud 검수 실패를 통과로 바꾸지 않고 별도 G4.3 후보로 다시 검수했다. G4.3의 Cloud Run 실행/상태 복구/교사 화면/다른 반·회차·학생 권한/오래된 fence 거절 14개가 통과했고 시험 서비스/빌드 원본을 정리했다. 이미지: `us-central1-docker.pkg.dev/schoolclassscorecheck/server-game-images/g-be1d1f454ed7be75c77fccc5@sha256:e8dd5a6309480e20f05cd712b0bd7ada09f3cf466ff9e614906b6dfec981a920`.

`assemble_eduworld_game_release.py`로 실행 가능한 G1 후보와 61팩을 `artifacts/game-modules/thinkgrow/eduworld-3d/1.0.0-g4.3`에 조립했다. 별도 client.zip에도 Three.js 라이선스를 보존했다. 서명·아카이브·G1 계약 검사 통과, package SHA-256 `34dce959231835702ed50b6033e51d20e69cb46221ca508d26c03905fb35b839`다. Cloud mode는 이 제한된 합성 actor 실검수 근거로 supported/verified이며 classroom mode는 최종 통합 설치 수용 검수를 하지 않아 unverified다. 실제 계정·기기 검증 완료를 뜻하지 않는다.

공개되지 않은 대용량 artifact를 기본 release-lock에 추가하면 새 checkout의 검사가 깨질 수 있어 기존 기본 lock은 변경하지 않았다. 별도 후보 lock `.mece/runs/g4-resource-pack-install-20261102/eduworld-game-candidate-lock.json`으로 G1 검사를 완료했다. `publishable=true`는 이 후보 lock에 대한 형식/서명 검사 결과이며 실제 마켓 공개·운영 활성화를 뜻하지 않는다.

이 통합 후보를 고유 시험 Firestore/GCS namespace에서 활성화했다. 실제 EngineBridge의 활성 버전 고정, 모든 61팩 대표 파일 해시, 실제 API/게이트웨이를 거친 Chrome 파일 조회, HEAD, 비로그인·다른 반·미등록 자원, 철회 반영을 포함한 69개 검사가 통과했다. 시험 객체 62개와 시험 포인터/버전/마커를 삭제했고 남은 객체는 0개다. 원문 `live-game-release-results.json`과 `eduworld-game-contract-check.json`에 보존했다.

남은 5단계 조건: 이 통합 G1 후보 자체를 최종 교사 호스트로 설치·실행하는 검수(실행 ZIP 선택/분리 팩 전송 및 업로드 상한 포함), 실제 Firebase 교사/학생 입장·철회·55분 재인증, 다른 게임 최종 신뢰 릴리스/lock, 계획된 LAN/기기 수용 조건. 기존 별도 추출 v1 서버 번들 실행 검사를 통합 G1 설치 완료로 간주하지 않는다. 운영 배포·운영 자원 활성화·커밋/푸시는 하지 않았다. `phase5_complete=false`; `phase6_started=false`.

## 2026-11-02 실제 서명 G1 로컬 설치·실행 후속 결과

앞 문단의 통합 후보 최종 교사 호스트 설치 조건은 후속 검수에서 해소됐다. EduWorld `1.0.0-g4.3`의 실제 서명 패키지와 61개 개별 자원팩을 임시 Windows 호스트에 설치했고, 서명 루트 밖의 버전 고정 실행 폴더에서 게임 서버를 시작했다. 학생·교사 라우트, 미인증 차단, 자식 종료 후 checkpoint 복구까지 8개 검사가 통과했다. 11,866개 파일 / 1,990,128,131바이트를 설치한 뒤 임시 폴더와 데이터는 삭제했다.

세부 설치·보안 경계는 `docs/game-modules/g1-windows-runtime-installation-2026-11-02.md`, 실행 결과는 `.mece/runs/g4-resource-pack-install-20261102/final-teacher-host-install-results.json`이다. 실제 Firebase 교사/학생 입장·철회·55분 재인증, 다른 게임 신뢰 릴리스/lock, 학교 LAN/기기 수용은 계속 남아 있다. 운영 배포나 실사용 학생 자료 변경은 하지 않았다. `phase5_complete=false`; `phase6_started=false`.

## 2026-11-02 서명 우회 방지 회귀 검사와 임시 설치 정리

`validate_module_files`의 외부 `signature_verified` 단축 입력을 제거해 모듈 검증 경로가 매번 서명 검사를 수행하도록 고정했다. 서버 번들·설치기·매니페스트·등록부 회귀 검사 50건이 모두 통과했고 실패·건너뜀은 없었다. 설치 검수 결과를 다시 점검하는 중 11,914개 파일, 약 1.99GB의 임시 교사 호스트 사본이 실행 기록 폴더 안에 남아 있음을 찾아 해당 폴더만 제거했다. 검수 JSON과 로그는 그대로 보존했으며 다른 작업 결과는 변경하지 않았다.

## 2026-11-02 최신 Phase 5 상태

- 통합 EduWorld G1 서명 후보의 Windows 교사 호스트 설치·실행·복구 8/8 검사가 통과했다. 61개 자원팩은 개별 ZIP으로 전달했고 임시 설치물은 정리했다.
- Alley8, Donut, Pico 및 Edu Runner 후보 잠금 검사는 4/4 유효·서명 확인을 통과했다. Edu Runner g4.7 Windows 호스트 검사는 8/8 통과했다. 운영 release lock은 바꾸지 않았다.
- 별도 Cloud 검수와 통합 EduWorld 후보 검수는 각각 기록된 HTTPS/엔진 경계 검사에서 통과했다. 실제 운영 API 배포나 운영 자료 변경은 없었다.
- 사용자는 학교 LAN 및 실제 기기 검수를 5단계 필수 조건에서 제외했다. 이 항목은 미검수가 아니라 승인된 범위 제외로 기록한다.
- 첫 Firebase Emulator 기동 시 hub 포트가 준비되지 않았으나 재시도에서 정상 기동했다. 합성 Auth/Firestore 기반 identity·snapshot·revocation 및 engine admission/replay/scope/fencing 검사가 2/2 통과했다. 실제 Cloud HTTPS 쿠키·철회·55분 초과 재인증은 아직 미검증이다. 따라서 phase5_complete=false, phase6_started=false다.

## 2026-11-02 현재 남은 Phase 5 검수

이 문서의 앞선 미완료 문구는 각 검수 시점의 기록이다. 최신 기준에서 실제 남은 일은 격리된 Firebase Auth + Cloud Run HTTPS 브라우저 통합 검수다. 합성 교사/학생 계정만 사용하며 운영 API 배포와 실제 학생 자료 변경은 범위에 넣지 않는다.

- [ ] 교사/학생 로그인, HTTPS 세션 쿠키, 역할·학급 범위, Origin/CORS
- [ ] HTTPS 게임 WebSocket 연결·끊김·재연결
- [ ] 세션/refresh token 철회 후 기존 API·티켓·게이트웨이 접근 차단
- [ ] 55분 초과 재인증
- [ ] 합성 계정·시험 자원 정리

학교 LAN 및 실제 기기 검수는 사용자가 2026-11-02에 필수 조건에서 제외했다. 30개 동시 연결은 합성 용량 검수다. 현재 5단계 미완료, 6단계 미착수다.
