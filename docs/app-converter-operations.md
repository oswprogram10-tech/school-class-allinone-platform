# 앱 모듈 변환·검토·실행 운영

구현: ZIP, 공개 GitHub HTTPS 저장소(브랜치/커밋 지정), 공개 HTTPS 웹 주소를 받는다. ZIP은 32 MB, 512개 파일, 압축 해제 64 MB까지다. 비밀 환경 파일, 의존성 폴더, 경로 이탈, 입력 심볼릭 링크를 거부한다. Git 토큰이나 개인 저장소 자격 증명은 수집하지 않는다. 교사당 하루 10회 요청으로 제한한다.

정적 HTML 앱과 out/dist/build 결과를 표준 ZIP으로 만든다. Vite 등 package.json이 있는 소스와 Next.js는 잠금 파일 기준 Node 빌드로 분류한다. 웹 주소는 정적 복사와 외부 연결을 선택할 수 있다. 정적 복사는 공개 정적 파일과 모듈 참조를 수집하며 로그인 세션·서버·데이터베이스를 복제하지 않는다. 별도 API가 필요한 앱을 오프라인 앱으로 표시하지 않는다. 지원하지 않는 빌드·동적 의존성은 `needs_attention`에 구체적인 원인을 표시한다.

## 표준 ZIP 계약

루트 `thinkgrow.app.json`: `schema_version:1`, `name`, `version`, `host_api:1`, `entry`, `runtime:static|hosted`, `network:offline|online`, `allowed_origins`, `permissions:[]`, `files:{경로:SHA256}`. 서버형 연결에는 `hosted_url`을 기록한다. 허용 주소는 정확한 HTTPS/WSS origin만 받는다. 임의 운영체제 권한은 지원하지 않는다. 버전·파일·검토 해시는 바꿔치기를 허용하지 않는다.

변환 결과는 `ready`로 남고 게시되지 않는다. 다른 교사가 현재 해시의 결과를 미리보기해야 승인할 수 있다. 작성자 자기 승인을 거부하며 재시도·동시 승인에도 같은 자료 ID를 사용한다. 미리보기는 동일 출처 권한이 없는 iframe에서 실행한다. 저장소와 로그인이 필요한 앱은 미리보기에서 기능이 제한될 수 있다. 외부 서비스의 iframe 차단 정책도 그대로 적용된다.

교사·학생 앱은 ZIP을 메모리에서 검사하고 계정·학생 배정·원본 해시를 확인한 뒤 기존 loopback 격리 실행기에서 실행한다. 운영체제로 ZIP을 넘기지 않는다. 온라인 전용 앱은 서버의 기기·사용자·epoch·만료 시각에 묶인 서명 티켓을 요구한다. 연결이 끊어지면 온라인 실행을 중지한다. 실기기 검증은 사용자의 지시에 따라 제외했다.

## 소스 빌드와 플랫폼 호스팅

`cloud.conversion_worker`는 신뢰된 제어 작업기다. 기본 운영 backend는 `cloud-run-job`이다. 각 소스 빌드는 새로운 Cloud Run Job 실행에서 수행한다. `tg-app-builder`와 `tg-app-runtime` 계정에는 프로젝트·Firestore·Storage·Artifact Registry 권한을 부여하지 않는다. 소스 빌드에는 해당 작업의 원본 다운로드와 결과 업로드에 한정된 30분 서명 URL만 제공한다. npm 스크립트는 UID 10001로 실행하며 부모의 URL·운영 자격 증명을 환경에 전달하지 않는다. 분리된 빌드 프로세스를 종료한 후 결과를 회수한다.

정적 결과는 다시 검사하여 표준 모듈로 만든다. 서버형 결과는 신뢰된 레시피의 COPY 단계만 있는 Cloud Build로 이미지에 포장한다. 사용자가 올린 Dockerfile은 실행하지 않는다. 관리 실행은 `npm start`, PORT=8080, 비관리자 UID, 고정 이미지 digest, 최대 인스턴스 2개, 512 MiB, 60초 요청 제한이다. 교사의 서버에 비밀 키나 데이터베이스가 필요하면 직접 호스팅 주소를 사용하거나 별도 환경 구성이 필요하다. 기존 플랫폼의 학생 데이터·교사 키를 앱에 자동 제공하지 않는다.

사용자가 승인한 전용 서비스 `tg-app-slot-01`~`20`을 미리 구성하고 각 서비스에만 제어기의 조회·수정·공개 권한을 부여한다. 프로젝트 전체 서비스 수정·공개 권한은 부여하지 않는다. Firestore 트랜잭션으로 앱별 공간을 고정 배정하고 재시도에는 같은 공간을 사용한다. 이미 배정된 주소는 다른 앱에 자동 재사용하지 않는다. 20개가 채워지면 `HOSTING_CAPACITY_FULL`로 안내하며 운영자의 공간 추가 또는 직접 호스팅 주소가 필요하다. 정적 앱과 외부 연결 앱은 이 공간을 소비하지 않는다.

검토 대기 서버 앱은 전용 HTTPS 주소에서 미리보기한다. 주소를 아는 사람은 접근할 수 있으므로 실제 학생 데이터로 미리보기하지 않는다. 승인된 결과만 마켓플레이스에 표시한다. 플랫폼 호스팅 비용과 앱 동작은 변환 성공 여부와 별도로 운영해야 한다.

## 실제 구성 스크립트와 승인 범위

`scripts/provision_app_converter.ps1`로 사용자가 승인한 schoolclassscorecheck/us-central1 전용 계정·역할·버킷·이미지 저장소·빌드/제어 작업·5분 스케줄을 구성했다. 전용 버킷 메타데이터 조회 보완 권한도 별도 승인을 받아 적용했다. 정적 ZIP과 공개 GitHub 합성 입력의 실제 변환을 확인했다. 본 API와 마켓플레이스 화면은 2026-11-04 게시했으며, 정상 관리자 화면의 합성 가입 승인·활성화·세션 폐기·시험 자료 정리 검증을 통과했다. 서버형 앱의 전체 검증 결과는 `app-converter-verification-2026-11-04.json`을 기준으로 한다.

생성/사용 대상:

- API: Cloud Run, Cloud Build, Artifact Registry, IAM Credentials, Cloud Scheduler 활성화.
- 계정: tg-app-operator, tg-app-packager, tg-app-builder, tg-app-runtime.
- 전용 bucket: schoolclassscorecheck-app-converter.
- 전용 repository: thinkgrow-apps.
- 작업: thinkgrow-converter-build, thinkgrow-app-converter.
- 스케줄: 변환 작업기 실행(5분마다).
- 실행 서비스: 승인된 `tg-app-slot-01`~`20`. 기존 API·관리자·B21·B22 서비스 설정은 구성 스크립트의 대상에 포함하지 않는다.

정확한 IAM 범위:

| 계정 | 권한 | 목적·범위 |
|---|---|---|
| tg-app-operator | 프로젝트 roles/datastore.user | 신뢰된 작업기가 변환 상태·자료 메타데이터 처리. IAM상 공유 Firestore 전체 접근이 가능하므로 이 계정 코드는 운영 신뢰 경계에 속한다. |
| tg-app-operator | 사용자 정의 tgAppCreate: run.operations.get | 작업 상태 확인만. 서비스 생성 권한은 실행 공간 20개 방식으로 전환하면서 제거했다. 서비스 생성은 운영자 구성 도구만 수행한다. |
| tg-app-operator | 사용자 정의 tgAppPublisher: run.services.get/update/setIamPolicy, 실행 공간 20개에 각각 직접 바인딩 | 변환된 앱 서비스만 조회·공개 미리보기 설정. Cloud Run의 프로젝트 resource.name 조건은 서비스 관리에서 동작하지 않아 제거했다. 기존 API 서비스의 수정·공개 정책 변경 권한은 없다. |
| tg-app-operator | 사용자 정의 tgAppBuildSubmit: cloudbuild.builds.create/get, cloudbuild.operations.get | 결과 이미지 포장 작업 제출과 상태 확인. 기존 빌드 취소·트리거 변경 없음. |
| tg-app-operator | thinkgrow-converter-build 작업의 roles/run.jobsExecutorWithOverrides | 해당 소스 빌드 작업에 URL 전달·실행. 다른 작업 실행 권한 없음. |
| tg-app-operator, tg-app-packager | 프로젝트 roles/logging.logWriter | 제어·포장 로그. |
| 두 계정 | 전용 repo roles/artifactregistry.writer, 전용 bucket roles/storage.objectAdmin | 변환·이미지 전용 리소스. |
| 두 계정 | 전용 bucket roles/storage.legacyBucketReader | Cloud Build가 소스 버킷 메타데이터를 확인하는 데 필요. 다른 버킷에는 적용하지 않는다. |
| 두 계정 | 프로젝트 roles/serviceusage.serviceUsageConsumer | 구성한 Google API 사용. |
| tg-app-operator | media bucket roles/storage.objectAdmin, app-conversions/와 class-materials/ 경로 조건 | 변환 원본·결과 및 게시 자료만. 다른 미디어 경로 제외. |
| tg-app-operator | runtime/builder/packager 계정의 roles/iam.serviceAccountUser, 자신의 roles/iam.serviceAccountTokenCreator | 실행 계정 지정 및 작업 한정 URL 서명. |
| tg-app-operator | 변환 작업의 roles/run.invoker | Scheduler가 작업 실행. |
| tg-app-builder, tg-app-runtime | 위 데이터·프로젝트 역할 없음 | 업로드 코드에서 플랫폼 데이터 권한 차단. |

이 표의 권한과 빌드·호스팅 비용 발생을 포함한 승인이 있어야 실제 구성한다. 구성이 승인되면 합성 정적/서버 앱으로 빌드→미리보기→별도 승인→설치 경로를 운영 환경에서 확인한 뒤 본 서비스에 연결한다.

## 설치 파일 서명과 백신 검사

EXE/MSI: osslsigncode가 서명·파일 내용·운영자 CA 신뢰를 검증한다. APK: Android apksigner가 패키지 서명을 검증하고 `THINKGROW_APK_SIGNER_SHA256`의 허용 발급자 지문과 비교한다. APK 지문은 실제 승인하려는 발급자 인증서에서 별도로 확인한 값을 설정한다.

환경 변수: THINKGROW_OSSLSIGNCODE, THINKGROW_CODE_SIGNING_CA, THINKGROW_APKSIGNER, THINKGROW_APK_SIGNER_SHA256, THINKGROW_CLAMSCAN, THINKGROW_CLAMAV_DATABASE. 모두 운영자가 지정한 절대 경로/발급자 목록이다. 업로드 요청으로 도구·신뢰 경로를 지정할 수 없다. 최신 daily ClamAV 정의(48시간 이내)가 없거나 도구 오류·시간 초과·스캔 한도 초과이면 clean으로 처리하지 않는다. 문자열 휴리스틱은 보조 차단이며 백신 검사 결과를 대신하지 않는다.

독립 승인 시 원본 해시와 실제 검사를 다시 확인한다. 사람의 verdict 입력은 scanner_verdict를 덮어쓰지 못한다. 이전 인증서 추출 검사로 승인된 설치 파일은 새 정책 검증 전 검색·배정·학생 다운로드·네이티브 실행에서 차단한다. Dockerfile에 검증 도구와 정의 갱신 실행기를 포함했다. 배포 이미지에서 실제 도구 실행·최신 정의 다운로드·일반 파일 clean·무해한 EICAR 차단을 확인했고(`installer-toolchain-verification-2026-11-04.json`), 본 서비스 메모리는 2 GiB로 구성했다. APK 발급자 지문은 실제 허용할 발급자를 확인해 설정해야 한다.

## 참고한 유지보수 도구

- osslsigncode: https://github.com/mtrojnar/osslsigncode — 기존 PE/MSI Authenticode 검증을 재구현하지 않고 별도 실행 파일의 검증 결과 사용. GPL 패키지의 배포 고지는 배포 이미지의 패키지 고지를 유지한다.
- Android apksigner: https://developer.android.com/tools/apksigner — APK v1/v2/v3 실제 서명 검증.
- ClamAV: https://docs.clamav.net/manual/Usage/Scanning.html — 휴리스틱만으로 clean을 부여하지 않기 위한 별도 엔진.
- Cloud Run Job 실행/변수 덮어쓰기: https://cloud.google.com/run/docs/execute/jobs
- 지역 Cloud Build 결과 조회: https://docs.cloud.google.com/build/docs/api/reference/rest/v1/projects.locations.builds/create — 반환 operation의 Build ID로 같은 지역의 builds.get을 조회한다. 레거시 operations/build 이름을 지역 operation 경로로 해석하지 않는다.
- Storage V4 서명 URL: https://cloud.google.com/storage/docs/access-control/signing-urls-with-helpers
- 화면 기준은 기존 marketplace.html의 공유·컬렉션 대화상자/폼과 Refero craft-details의 라벨·키보드 초점 지침이다. 기존 pill/market-dialog/collection-form 스타일을 재사용했다.
