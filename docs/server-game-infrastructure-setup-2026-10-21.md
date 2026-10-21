# 서버형 게임 빌드 인프라 준비안 — 안전 우선

작성일: 2026-10-21  
범위: Cloud Build 격리 빌드 기반과 전용 저장소 준비. 2026-10-21 실제 자원 생성은 완료했지만, 빌드 격리 검증·운영 API 연결·게임 기능 활성화는 하지 않았다.

## 변경 요약

서버형 게임 제출 ZIP은 기존 학생 자료/미디어 버킷에 그대로 둔다. API 서버가 해당 ZIP을 generation 조건으로 읽고 다시 검사한 뒤, 신뢰된 Dockerfile만 포함한 빌드 컨텍스트를 **별도 전용 버킷**으로 복사한다. Cloud Build 입력은 전용 버킷에서만 읽게 하고, 빌드 서비스 계정에는 기존 미디어 버킷 권한을 주지 않는다. 빌드가 종료 상태로 확인되면 업로드한 객체 generation만 조건부 삭제한다. 호출 또는 대기 시간이 만료되어 빌드 상태가 불분명하면 소스를 지우지 않고 7일 전용 버킷 수명주기 규칙이 정리하도록 둔다.

Node/Python 패키지, 베이스 이미지, Google 빌드 도구는 비공개 Artifact Registry 원격 미러를 경유한다. Cloud Build 풀은 `NO_PUBLIC_EGRESS`로 구성하며, 미러 인증은 빌드 시 발급한 단기 토큰을 BuildKit secret mount로만 전달한다. 토큰을 Docker 이미지 레이어·빌드 컨텍스트에 저장하지 않으며, 업로드된 `.npmrc`, pip 설정 파일은 컨텍스트에서 제외한다. Node lockfile의 `resolved` 주소가 npmjs 이외를 가리키면 빌드를 거부한다.

## 생성된 자원

프로젝트 `schoolclassscorecheck`, 리전 `us-central1`에서 `scripts/provision_server_game_infra.ps1`을 실행해 아래 자원을 생성했다. 후속 재실행은 같은 이름의 기존 자원 설정을 비교하며, 예상과 다르면 기존 자원을 수정·삭제하지 않고 중단하도록 설계했다.

- 전용 Cloud Storage 버킷 `schoolclassscorecheck-server-game-build`: Uniform bucket-level access, Public Access Prevention, soft delete 0초, `server-game-builds/` 객체만 7일 후 정리
- 비공개 Artifact Registry: `server-game-images` 결과 이미지 저장소, `server-game-npm`·`server-game-python`·`server-game-base`·`server-game-tools` 원격 미러
- Cloud Build private pool `thinkgrow-server-game-build`: `e2-medium`, 100GB 작업 디스크, `NO_PUBLIC_EGRESS`, 상태 `RUNNING`
- 빌드 계정 `tg-server-game-build`, 운영자 계정 `tg-server-game-ops`, 게임 런타임 계정 `tg-game-runtime`
- 버킷·저장소·빌드 계정 단위 권한을 연결했다. API 서비스 계정에는 `cloudbuild.builds.create`, Cloud Run 서비스 관리 또는 IAM 변경 권한을 부여하지 않았다.

실행 결과는 0으로 끝났으며, 생성된 버킷·풀·저장소·서비스 계정을 이후 Cloud CLI 읽기 전용 조회로 확인했다. 기존 Cloud Run API 서비스는 건드리지 않았다.

## 아직 하지 않은 일과 차단 조건

- Artifact Registry 원격 미러는 최초 요청 전이므로 이미지가 캐시되어 있지 않다. `docker` 클라이언트도 이 PC에 없어 신뢰된 이미지의 태그 해석·digest 고정이 완료되지 않았다.
- 비공개 미러를 통한 합성 Node/Python 빌드, 공개 egress 차단, 토큰 비노출, 산출물 digest 검증을 Cloud Build에서 아직 실행하지 않았다.
- `THINKGROW_SERVER_GAMES_ENABLED`, `THINKGROW_SERVER_GAME_CONTROL_PLANE_ENABLED`, `THINKGROW_BUILD_ISOLATION_VERIFIED`, `THINKGROW_SERVER_GAME_NETWORK_ISOLATION_VERIFIED`는 계속 꺼져 있다. 현재 운영 Cloud Run에는 해당 기능의 격리 실행을 허용하지 않는다.
- 별도 게임 런타임 VPC·서브넷·deny-all egress 방화벽 및 전용 Cloud Run invoker 경계를 아직 만들거나 검증하지 않았다. 업로드된 서버형 게임을 실행·게시하지 않는다.
- 따라서 현재 결과는 **빌드 인프라 자원 생성 완료**이지, 서버형 게임 기능의 배포·보안 승인·실행 가능 판정이 아니다.

스크립트는 앱 운영 계정에 Cloud Build 제출 권한이나 Cloud Run 서비스/IAM 변경 권한을 부여하지 않는다. Google은 `cloudbuild.builds.create`가 프로젝트 기본 Cloud Build 계정으로 실행하는 빌드를 허용할 수 있다고 경고한다. 또한 Cloud Run 생성·IAM 권한은 프로젝트 범위로 기존 교사 API 서비스에 영향을 줄 수 있다. 그래서 이번 준비만으로는 앱의 서버형 게임 빌드·배포가 불가능하며, 이 제한은 보안 경계를 정한 뒤 별도 권한 변경으로 풀어야 한다.

스크립트는 기존 학생 자료 버킷, Firestore, Cloud Run 서비스, 백업 버킷, Firebase Hosting, 방화벽·게임 런타임 VPC를 변경하지 않는다. `THINKGROW_BUILD_ISOLATION_VERIFIED`, `THINKGROW_SERVER_GAMES_ENABLED`, `THINKGROW_SERVER_GAME_CONTROL_PLANE_ENABLED`를 켜거나 배포하지 않는다. 스크립트는 정확한 프로젝트 확인과 아래 입력 문자열을 요구한다.

같은 이름의 빌드 버킷이 이미 있으면 소유 라벨·접근 설정·보존·수명주기를 비교한다. 기존 객체가 있을 수 있는 버킷에 새 자동 삭제 규칙을 덧붙이지 않으며, 기존 서비스 계정에 예상하지 못한 프로젝트 권한이 있으면 이를 제거하지 않고 중단한다. 부분 실행으로 만든 자원은 자동 롤백하지 않으므로 실패 지점을 확인한 뒤 재실행하거나 관리자 검토를 받아야 한다.

```text
CREATE SERVER-GAME ISOLATION RESOURCES IN schoolclassscorecheck
```

재검증·멱등 확인용 실행 예시(이미 생성한 현재 운영 자원에는 별도 검토 없이 다른 프로젝트나 이름을 지정하지 않음):

```powershell
.\scripts\provision_server_game_infra.ps1
```

다른 프로젝트/버킷을 지정할 때는 다음처럼 명시한다.

```powershell
.\scripts\provision_server_game_infra.ps1 -ProjectId schoolclassscorecheck -Region us-central1 -ApiServiceAccount think-grow-api-sa@schoolclassscorecheck.iam.gserviceaccount.com -BuildContextBucket schoolclassscorecheck-server-game-build
```

실행 전 `gcloud auth list`와 프로젝트 선택을 확인한다. 이 스크립트는 Firebase CLI 인증을 사용하지 않는다. Google Cloud IAM 권한이 부족하면 권한을 넓히지 말고 오류를 관리자에게 전달한다. 스크립트는 자원 생성 중 일부 단계에서 실패할 수 있으며, 삭제/롤백을 시도하지 않는다. 설정이 일치하는 상태에서 다시 실행하면 생성된 항목을 확인해 이어가도록 설계했다.

## 구현에서 계속 꺼 둔 항목

- [cloud/run-service.template.yaml](../cloud/run-service.template.yaml)의 서버형 게임 설정은 자리표시자이며 기능 플래그는 `0`이다. Dockerfile frontend도 Artifact Registry Docker Hub 미러에서 digest-pinned 상태로 가져오도록 설정해야 한다.
- `cloudbuild.builds.create`, `run.services.create`, `run.services.setIamPolicy`는 앱 운영 계정에 부여되지 않는다. 서버형 게임 기능을 연결하기 전에 전용 빌드/런타임 프로젝트를 두는 방안이 우선이다. Organization Policy 제약은 프로젝트의 모든 빌드/서비스에 영향을 줄 수 있으므로 적용 전 범위 분석과 dry-run 검토가 필요하다.
- 스크립트는 전용 버킷·풀·계정·저장소 URL을 출력한다. 원격 미러의 태그는 최초 요청 전에 캐시되지 않으므로, 신뢰된 Docker 클라이언트로 합성 검증에 필요한 upstream 이미지를 먼저 요청한 다음 `-ResolvePinnedImageDigests` 옵션으로 고정 다이제스트를 조회해야 한다. JSON 환경 변수는 YAML에서 작은따옴표로 감싼 문자열로 지정한다.
- Cloud Build에서 Node와 Python 합성 패키지 각각을 실제로 빌드해, 토큰 접근·미러 캐시·공개 egress 차단·이미지 다이제스트·로그에 토큰이 노출되지 않음을 검증해야 한다.
- 기존 별도 런타임 VPC, Direct VPC egress, `thinkgrow-untrusted-game` deny-all egress 방화벽, Cloud Run IAM invoker가 별도로 검증되기 전에는 게임 런타임 배포를 허용하지 않는다.
- 실험 빌드가 성공해도 그 결과만으로 외부 교사 게임을 공개하면 안 된다. 정적 검사, 독립 검토, digest 승인, 운영자 배포 단계는 그대로 유지한다.

## 비용과 주의사항

이 구성은 “무료 보장”이 아니다. Google Cloud의 현재 Cloud Build 가격표에서 `e2-medium` private pool은 빌드 분당 미화 `$0.003`이며, 안내된 월 무료 2,500분은 기본 풀의 `e2-standard-2`에 적용된다고 명시되어 있다. Artifact Registry는 결제 계정 전체 0.5 GiB까지 무료이며 그 이상 저장은 시간 기준 과금이다. 미러에 이미지 레이어와 패키지가 캐시되면 무료 저장량을 넘을 수 있다. Cloud Storage 저장·요청 비용도 별도다. 사용량이 작더라도 첫 빌드의 원격 이미지 캐시가 비용을 만들 수 있다.

- [Cloud Build 가격](https://cloud.google.com/build/pricing)
- [Artifact Registry 가격](https://cloud.google.com/artifact-registry/pricing)
- [Cloud Storage 가격](https://cloud.google.com/storage/pricing)
- [Cloud Build private pool의 egress 설정](https://docs.cloud.google.com/build/docs/private-pools/use-in-private-network)
- [Cloud Build IAM 경고 및 권한](https://docs.cloud.google.com/build/docs/iam-roles-permissions)
- [Cloud Build Build 리소스용 Organization Policy 제약](https://docs.cloud.google.com/build/docs/custom-constraints)
- [Dockerfile frontend와 secret mount 문법](https://docs.docker.com/reference/dockerfile)
- [Artifact Registry remote repository 동작](https://docs.cloud.google.com/artifact-registry/docs/repositories/remote-repo)
- [Artifact Registry Python access token](https://docs.cloud.google.com/artifact-registry/docs/python/authentication)

실제 egress 차단/Artifact Registry 접근 여부는 private pool 생성만으로 증명되지 않는다. 반드시 합성 게임 패키지로 실제 빌드 시험을 하고 Cloud Build 로그·산출물·IAM을 확인해야 하며, 그 확인 전에는 격리 검증 환경변수를 `1`로 바꾸지 않는다.
