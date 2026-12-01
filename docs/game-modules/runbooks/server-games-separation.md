# 서버형 게임 5종 전환 실행 설명서 (GAME-V13)

대상 게임: alley8, donut, pico, edu-runner-3d, eduworld-3d. 이 5종을 실서버에서 "API 안에서 도는 엔진 길"에서 "마켓의 서버형 제품"으로 넘기는 순서를 적는다.

관련 문서
- 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md`
- 기본 게임·엔진 은퇴 스위치: `docs/game-modules/runbooks/builtin-products.md`
- EduWorld 자료 묶음: `docs/game-modules/runbooks/eduworld-asset-pack.md`
- 옛 서비스 정리: `docs/game-modules/runbooks/server-game-cleanup.md`
- 빌드 인프라: `docs/server-game-infrastructure-setup-2026-10-21.md`, 검증 기록 `docs/server-game-fixes-verification-2026-10-21.md`
- 측정: `docs/game-modules/reports/GAME-V0-measure.md`
- 카드: `docs/game-modules/tasks/GAME-V1.md`, `GAME-V5.md`, `GAME-S1.md`, `GAME-S2.md`

## 읽는 법

- 이 문서는 **사용자(운영자)가 직접** 한다. 에이전트나 자동 작업이 실서버에 돌리지 않는다.
- 명령은 PowerShell 기준이다. 값은 `<…>` 자리 표시이고, 어디서 얻는지 옆에 적었다.
- `<프로젝트 id>`는 `schoolclassscorecheck`이다(`scripts/provision_server_game_infra.ps1`, `scripts/firebase_deploy.py`의 기본값). 리전은 `us-central1`이다.
- 표시 규칙
  - **[확인]** 읽기만 하는 명령이다. 얼마든지 다시 돌려도 된다.
  - **[변경]** 실서버를 바꾼다. 바로 아래에 되돌리는 방법을 적었다.
- **확인 필요**라고 적힌 것은 이 저장소의 코드·문서에서 확인하지 못한 이름이나 동작이다. 맨 끝 10절에 모아 두었다. 실행 전에 `--help`나 콘솔 화면으로 직접 확인한다.
- 비밀값(`THINKGROW_GAME_SESSION_SECRET` 등)은 화면에 찍지 않는다. 이 문서의 어떤 명령도 비밀값을 찍지 않는다. 값을 붙여 넣은 터미널 기록은 남기지 않는다.
- PowerShell 5.1에는 `&&`가 없다. 명령은 한 줄씩 따로 돌린다.

---

## 0. 시작 전

### 이 전환이 바꾸는 것
1. 5종은 지금 API 컨테이너 안의 자식 프로세스로 돈다. 전환하면 교사가 마켓에서 설치한 게임이 **교사마다 따로 Cloud Run 서비스**로 뜬다. 평소 0대이고, 방을 열고 입장할 때만 켜진다.
2. 게임 원본은 게임 저장소(`thinkgrow-games`)에 있다. EduWorld 자료는 별도 버킷에서 필요한 것만 받는다.
3. 서버형 게임 스위치가 **꺼져 있는 동안**에는 병합·배포를 해도 동작이 같다. 켜는 것은 3절의 마지막 단계이고, 게임별 엔진 길 닫기는 6절이다. 둘 다 되돌릴 수 있다.

### 필요한 것
- 통합 브랜치 두 개가 main에 병합되고 배포되어 있다: 앱 저장소 `task/GSPLIT-plan`, 게임 저장소 `task/GSPLIT-games`.
- **운영자 계정**: gcloud·firebase 로그인, `schoolclassscorecheck` 프로젝트에 권한이 있는 계정.
- **게시자 교사 계정**: 기본 게임 제품의 주인(`gamePlatform/builtinProducts.owner_id`)이다.
- **검토자 교사 계정**: 게시자와 **다른** 계정이다. Firebase Auth UID가 환경 변수 `THINKGROW_GAME_PACKAGE_REVIEWER_UIDS`에 들어 있어야 한다(콤마로 구분. `cloud/server_game_service.py`). 같은 계정이면 "본인이 제출한 게임은 직접 빌드할 수 없습니다"(`SUBMISSION_SELF_REVIEW_DENIED`)로 막힌다.
- 시험용 교사 계정 하나(게시자·검토자와 다른 계정이면 가장 좋다), 학급 하나와 학생 계정 2~3개, 실제 학생 기기(Chromebook 등) 한 대.
- 이 PC에 `gcloud`, `python`, `node`. 게임 저장소 작업 폴더(zip을 만들 곳).

### 게시자 계정이 중요한 이유
- 학생 실명(`permissions.identity: "display_name"`)과 자료 나눔(`permissions.content_sharing`)은 **게시자(`owner_id`)가 낸 제출물만** 승인된다. 다른 교사가 낸 제출물이 신청하면 승인 단계에서 409로 거부된다(`docs/game-modules/tasks/GAME-V1.md`, `GAME-S2.md`, 코드 `cloud/server_game_service.py`의 `_is_platform_operator`).
- 5종은 모두 `display_name`을 신청한다. 그래서 **5종은 모두 게시자 계정으로 제출해야** 한다.

**[확인]** 게시자가 정해져 있는지, 엔진 5종이 지금 어느 길로 도는지 본다. 운영 모드 설정 세 개가 필요하다(`builtin-products.md` 4번과 같다). 이 컴퓨터에서 처음이면 `gcloud auth application-default login`을 먼저 한 번 한다.
```powershell
$env:THINKGROW_ENV = "cloud"
$env:GCLOUD_PROJECT = "<프로젝트 id>"
$env:THINKGROW_PUBLIC_ORIGIN = "https://<프로젝트 id>.web.app"
python -B scripts/builtin_products.py --status
```
- 기대하는 결과: 기본 게임 6개가 "제품 사용"이고, 아래쪽에 엔진 5개가 "엔진으로 실행 중"으로 나온다. 게시자 id가 보인다.
- 게시자가 비어 있으면 `--set-owner`로 정한다(`builtin-products.md` 5번). 정하면 기본 게임 6개가 이 계정의 제품을 쓰게 되므로, 이미 정해져 있는 값은 바꾸지 않는다.
- 이 3개 환경 변수는 PowerShell 창을 새로 열 때마다 다시 정한다.

---

## 1. 배포 (스위치는 그대로)

앞 단계(V1~V5, S1·S2, V3b~V3d)의 코드를 실서버에 올린다. 서버형 게임 스위치는 아직 켜지 않으므로 동작이 같아야 한다.

이 저장소에서 확인한 배포 길은 셋이다. 서로 따로 한다.

| 무엇 | 어떻게 | 근거 |
|---|---|---|
| API(Cloud Run `think-grow-api`) | `python scripts/firebase_deploy.py build` → `deploy` (→ 검증 → `activate`) | `scripts/firebase_deploy.py`의 `main()` 명령 목록: `inspect`, `provision`, `build`, `resume-build`, `deploy`, `verify-auth`, `verify-app`, `verify-hosting`, `verify-active`, `activate`, `configure-backups` |
| Hosting(앱 사이트·게임 사이트) | `firebase.cmd deploy --only hosting:<사이트 id> --config firebase.production.json --project <프로젝트 id>` | `docs/game-modules/runbooks/game-origin-site.md` 4절 |
| Firestore 규칙·**색인** | `firebase deploy --only firestore:rules …`, `firebase deploy --only firestore:indexes …` | 옛 문서 `docs/firebase-completion/ANTIGRAVITY_FINAL_HANDOFF.md`에 있는 모양. `scripts/firebase_deploy.py`에는 **없다** |

- API 배포 순서(점검 상태로 올린 뒤 검증하고 켜는 흐름)와 합성 학교 준비는 지금까지 해 온 평소 절차를 그대로 따른다. 이 문서는 그 절차를 다시 적지 않는다. 이 저장소에서는 `scripts/firebase_deploy.py`의 `deploy`가 환경 변수를 **이전 리비전 것 그대로 이어 받는다**(`scripts/firebase_runtime_config.py`의 `merge_environment`)는 것만 확인했다. 그래서 4~5절에서 새로 넣을 환경 변수는 배포를 다시 해도 사라지지 않는다.
- **Firestore 색인은 꼭 배포한다.** S1(`cloud/game_content_shares.py`)이 `cloud/firestore.indexes.json`에 복합 색인 3개를 더했다(`gameContentShares`: `owner_id`+`published_at`, `status`+`published_at`, `game_id`+`status`+`published_at`). 색인이 없으면 나눔 목록 조회가 실패한다. 규칙도 V3가 새 컬렉션(`serverGameStates` 등)을 클라이언트 접근 금지로 더했으므로 함께 배포한다.

**[변경]** Firestore 규칙과 색인을 올린다. 평소 쓰던 설정 파일 위치를 쓴다. 아래는 옛 문서의 모양이다. 준비본(`scripts/prepare_online_release.py`)을 쓰면 그 폴더의 `firebase.data-rules.json`이 이 일을 위한 설정 파일이다(**확인 필요**: 이번 배포에서 어느 파일을 쓸지).
```powershell
firebase.cmd deploy --only firestore:rules --project <프로젝트 id> --config cloud/firebase.json
firebase.cmd deploy --only firestore:indexes --project <프로젝트 id> --config cloud/firebase.json
```
- 되돌리는 방법: 규칙은 이전 `cloud/firestore.rules`로 같은 명령을 다시 돌린다. 색인은 새로 생긴 색인을 지우지 않아도 해가 없다(쓰이지 않는 색인은 저장 비용만 있다). 지우는 명령은 **확인 필요**.
- 색인은 만들어지는 데 시간이 걸린다. 다 만들어졌는지는 Firebase 콘솔의 Firestore 색인 화면에서 "사용 가능"인지 본다(**확인 필요**: 화면 이름).

### 배포 뒤 확인
1. **[확인]** 서버형 게임 스위치가 여전히 꺼져 있는지. 3-1절 표의 네 스위치가 서비스 설정에 없거나 `0`이어야 한다(읽는 명령은 3-2의 1번과 같이 **확인 필요**). 스위치가 꺼져 있으면 서버형 게임 배포·입장 요청은 `SERVER_GAMES_DISABLED`(403)로 거부되고, 설치한 서버형 게임이 있으면 게임 관제실 카드에 "서버형 게임 실행(THINKGROW_SERVER_GAMES_ENABLED)이 켜져 있지 않습니다" 안내가 나온다(`cloud/site/cloud-games.js`).
2. **[확인]** 기존 기능이 그대로인지. 게임 관제실 → "수업 운영" 탭에서 학급을 고르고 엔진 게임 하나(예: donut)의 "학급 방 열기 · QR/코드 만들기"로 방을 열어 학생 한 명이 들어가 본다. 끝나면 "방 닫기".
3. **[확인]** `python -B scripts/builtin_products.py --status`가 0절과 같다.

---

## 2. 인프라 마무리

### 2-1. 이미 있는 것 확인 (읽기만)
계획 1-3절에 따르면 2026-11-20에 읽어 본 결과 아래가 있다. 같은지 다시 본다. 아래 `gcloud` 명령은 `scripts/provision_server_game_infra.ps1`이 쓰는 모양을 그대로 따랐다.

**[확인]** 서비스 계정 세 개(`tg-server-game-build`, `tg-server-game-ops`, `tg-game-runtime`)와 API 계정(`think-grow-api-sa`).
```powershell
gcloud iam service-accounts list --project=<프로젝트 id> --format=json
```
**[확인]** 프로젝트 수준 역할. 빌드 계정은 `roles/logging.logWriter`뿐, 운영 계정과 게임 실행 계정은 프로젝트 역할이 **없어야** 한다(스크립트의 `Assert-ManagedServiceAccountProjectRoles`가 이것을 기대한다).
```powershell
gcloud projects get-iam-policy <프로젝트 id> --format=json
```
**[확인]** Artifact Registry 저장소 5개(`server-game-images`, 미러 `server-game-npm`·`server-game-python`·`server-game-base`·`server-game-tools`).
```powershell
gcloud artifacts repositories list --project=<프로젝트 id> --location=us-central1 --format=json
```
**[확인]** 빌드 풀 `thinkgrow-server-game-build`: 상태 RUNNING, 외부 통신 차단(`NO_PUBLIC_EGRESS`), `e2-medium`, 디스크 100GB.
```powershell
gcloud builds worker-pools describe thinkgrow-server-game-build --project=<프로젝트 id> --region=us-central1 --format=json
```
**[확인]** 빌드 전용 버킷 `schoolclassscorecheck-server-game-build`(비공개, 7일 뒤 `server-game-builds/` 객체 삭제).
```powershell
gcloud storage buckets describe gs://schoolclassscorecheck-server-game-build --format=json
```
**[확인]** 게임 전용 VPC `thinkgrow-untrusted-games`, 서브넷 `thinkgrow-untrusted-games-uscentral1`(10.241.0.0/26), 차단 방화벽 `thinkgrow-game-deny-egress-v4`·`-v6`(태그 `thinkgrow-untrusted-game`, 모두 차단). **이 자원을 만드는 스크립트는 저장소에 없다.** 계획 1-3절의 읽기 결과가 근거일 뿐이다. 읽는 명령은 **확인 필요**(`gcloud compute networks list`, `gcloud compute networks subnets list`, `gcloud compute firewall-rules list`가 일반적인 모양이나 이 저장소에서 쓰인 적이 없다). 콘솔의 "VPC 네트워크" 화면에서 봐도 된다. 확인할 것은 세 가지다: (1) 방화벽 규칙의 대상 태그가 `thinkgrow-untrusted-game`이다. (2) 방향은 송신(egress)이고 동작은 거부이며 모든 프로토콜·모든 대상이다. (3) IPv4와 IPv6 둘 다 있다.

### 2-2. 이미지 digest 고정
10-21 문서가 "아직 안 함"으로 적은 것이다. 서버형 게임 빌드는 **digest로 고정된 이미지**만 쓴다(`cloud/server_game_build.py`의 `prepare_build`가 `@sha256:…` 모양이 아니면 `BUILD_CONFIGURATION_REQUIRED`로 거부). 고정한 값은 4절의 환경 변수가 된다.

`scripts/provision_server_game_infra.ps1`이 하는 일(스크립트를 읽고 정리함)
- 확인 문자열을 직접 입력해야 시작한다: `CREATE SERVER-GAME ISOLATION RESOURCES IN <프로젝트 id>`. 다르면 아무것도 바꾸지 않는다.
- API 활성화(Cloud Build, Artifact Registry, IAM, IAM Credentials, Storage, Cloud Run), 서비스 계정 3개, 빌드 버킷, 저장소 5개, 빌드 풀을 **없으면 만들고, 있으면 설정이 기대와 같은지만 본다**. 다르면 고치지 않고 멈춘다. 자동 롤백은 없다.
- 권한 연결: 빌드 계정 `roles/logging.logWriter`(프로젝트), Cloud Build 서비스 에이전트가 빌드 계정을 대리하는 `roles/iam.serviceAccountTokenCreator`, 빌드 버킷 `roles/storage.objectUser`(API 계정)·`roles/storage.objectViewer`(빌드 계정, Cloud Build 에이전트), 저장소 읽기·쓰기 역할, Cloud Run 서비스 에이전트의 이미지 저장소 읽기(`roles/artifactregistry.reader`).
- **하지 않는 것**: Cloud Run 배포, 스위치 켜기, **VPC·서브넷·방화벽 만들기**, API 계정에 Cloud Build·Cloud Run 권한 주기, 운영 계정에 권한 주기.
- `-ResolvePinnedImageDigests`를 주면 미러에서 아래 이미지의 digest를 읽어 환경 변수 값 줄을 출력한다. 미러에 **이미 받아 둔 이미지**가 있어야 한다. 없으면 `이미지 다이제스트를 고정할 수 없습니다`로 멈춘다.
  - `server-game-base`: `library/node:20`, `library/node:22`, `library/python:3.11`, `library/python:3.12`, `docker/dockerfile:1.7`
  - `server-game-tools`: `google.com/cloudsdktool/google-cloud-cli:slim`, `cloud-builders/docker:latest`

**주의 (순서).** 이 스크립트는 운영 계정(`tg-server-game-ops`)에 **프로젝트 수준 역할이 하나라도 있으면 멈춘다**("예상 밖 프로젝트 역할"). 그래서 **2-4절에서 운영 계정에 프로젝트 역할을 주기 전에** 이 스크립트를 끝낸다. 권한을 준 뒤에는 이 스크립트를 다시 돌리지 않는다(돌리려면 먼저 그 역할을 빼야 한다).

1. 미러에 이미지를 채운다. 10-21 문서는 "신뢰된 Docker 클라이언트로 미러에서 검토한 upstream 이미지를 먼저 요청하라"고 한다. 이 PC에는 `docker`가 없을 수 있다. 이미지 주소는 스크립트가 쓰는 모양이다. **확인 필요**: Docker 인증 명령(`gcloud auth configure-docker us-central1-docker.pkg.dev`가 일반적인 모양이나 이 저장소에서 쓰인 적이 없다).
   **[변경]** (미러에 캐시가 쌓인다. 저장 비용이 조금 생긴다.)
   ```powershell
   docker pull us-central1-docker.pkg.dev/<프로젝트 id>/server-game-base/library/node:22
   ```
   같은 모양으로 `library/node:20`, `library/python:3.11`, `library/python:3.12`, `docker/dockerfile:1.7`(`server-game-base`), `google.com/cloudsdktool/google-cloud-cli:slim`, `cloud-builders/docker:latest`(`server-game-tools`)를 받는다. 되돌리는 방법: 캐시된 이미지는 그대로 둬도 해가 없다. 지우는 명령은 **확인 필요**.
2. **[변경]** 스크립트를 돌린다. 화면에 뜨는 확인 문자열을 그대로 입력한다.
   ```powershell
   .\scripts\provision_server_game_infra.ps1 -ResolvePinnedImageDigests
   ```
   - 기대하는 결과: `THINKGROW_SERVER_GAME_…` 줄들과 `THINKGROW_SERVER_GAME_BASE_IMAGES={"node:20":"…@sha256:…",…}`가 출력된다. 이 출력은 비밀값이 아니다. 복사해 둔다(4절에 쓴다).
   - 되돌리는 방법: 이 스크립트는 이미 있는 자원은 바꾸지 않는다. 새로 만든 것이 있으면 콘솔에서 지운다. 자동으로 되돌리는 명령은 없다.

### 2-3. 환경 변수 값의 출처
스크립트 출력에서 얻는 값과 직접 정하는 값은 3절의 표에 적었다.

### 2-4. 권한
코드가 부르는 Google API를 읽어 정리했다. **필요한 역할의 이름은 이 저장소에서 확인하지 못했다.** 아래 "필요한 권한"을 `gcloud iam roles describe <역할>`(읽기, `eduworld-asset-pack.md`가 같은 방법을 썼다)로 대조해 가장 좁은 역할을 고른다.

| 누가 | 무엇을 | 근거 |
|---|---|---|
| API 서비스 계정 `think-grow-api-sa` | 운영 계정 `tg-server-game-ops`의 **단기 자격을 빌린다**(15분). 이 권한만 준다(계획 7장 결정 4) | `cloud/server_game_cloud.py`의 `impersonated_credentials` |
| 운영 계정 `tg-server-game-ops` | Cloud Build 빌드 만들기·읽기(`/v1/projects/<프로젝트>/locations/<리전>/builds`), 전용 풀 사용, 빌드 계정 `tg-server-game-build`를 대리 | `cloud/server_game_service.py`(`build_submission`)와 `server_game_build.py`의 `spec` |
| 운영 계정 | Cloud Run 서비스 만들기·읽기·**지우기**(V4b의 정리가 쓴다), 서비스의 IAM 정책 읽기·쓰기(API 계정에 `roles/run.invoker`를 주려고), 게임 실행 계정 `tg-game-runtime`을 대리 | `_deploy_runtime`(`POST …/services`, `GET`, `:getIamPolicy`, `:setIamPolicy`), `_delete_retired_service`(`DELETE`) |
| 게임 실행 계정 `tg-game-runtime` | **아무 권한도 없다.** 프로젝트 역할을 주지 않는다 | 스크립트, 10-21 문서 |
| Cloud Run 서비스 에이전트 | 게임 이미지 저장소 읽기(스크립트가 이미 준다), 전용 서브넷 사용(Direct VPC egress). **확인 필요**: 서브넷에 필요한 역할 | 스크립트, `docs/server-game-fixes-verification-2026-10-21.md`("서비스 에이전트 권한 필요") |
| 빌드 계정 `tg-server-game-build` | 스크립트가 준 것으로 충분하다(로그 쓰기, 미러 읽기, 이미지 쓰기, 빌드 버킷 읽기) | 스크립트 |

API 계정이 운영 계정을 빌리는 권한을 주는 명령. 역할은 스크립트가 Cloud Build 에이전트에게 준 것과 같은 `roles/iam.serviceAccountTokenCreator`이고, 명령 모양도 스크립트의 `Add-ServiceAccountBinding`과 같다.

**[변경]**
```powershell
gcloud iam service-accounts add-iam-policy-binding tg-server-game-ops@<프로젝트 id>.iam.gserviceaccount.com --project=<프로젝트 id> --member=serviceAccount:think-grow-api-sa@<프로젝트 id>.iam.gserviceaccount.com --role=roles/iam.serviceAccountTokenCreator --quiet --format=none
```
- 기대하는 결과: 오류 없이 끝난다.
- 되돌리는 방법: 같은 모양의 `gcloud iam service-accounts remove-iam-policy-binding …`(옵션은 **확인 필요**).

운영 계정에 Cloud Build·Cloud Run 권한을 주는 명령은 **이 문서가 적지 않는다.** 이유: (1) 필요한 역할 이름을 이 저장소에서 확인하지 못했다. (2) 10-21 문서가 "Cloud Run 생성·IAM 권한은 프로젝트 범위라서 기존 교사 API 서비스(`think-grow-api`)에 영향을 줄 수 있다"고 경고했다. 그래서 역할을 고를 때 이 경고를 먼저 풀어야 한다(서비스 이름 조건으로 범위를 좁힐 수 있는지는 **확인 필요**). 정했으면 2-5절의 읽기 명령으로 결과를 확인한다. 운영 계정에 프로젝트 역할을 주면 `provision_server_game_infra.ps1`이 멈추는 점을 기억한다(2-2절).

### 2-5. 합성 빌드로 외부 통신 차단과 토큰 비노출 확인
10-21 문서는 스위치 `THINKGROW_BUILD_ISOLATION_VERIFIED`를 `1`로 바꾸기 전에 **합성 패키지로 실제 빌드**를 해서 아래를 확인하라고 한다. **이 일을 해 주는 스크립트나 합성 패키지는 저장소에 없다.** 확인할 것만 적는다.
1. 비공개 미러(`server-game-npm` 등)를 거쳐 의존 모듈이 받아진다.
2. 공개 인터넷으로는 나가지 못한다(풀이 `NO_PUBLIC_EGRESS`).
3. 빌드에 쓴 단기 토큰이 이미지 레이어나 빌드 로그에 남지 않는다.
4. 결과 이미지의 digest가 실제로 기록된다(`verified_image`가 확인하고, 없으면 `BUILD_DIGEST_MISSING`).

운영 순서에 맞춘 방법
- 의존 모듈이 있는 첫 게임이 **edu-runner-3d**다(`socket.io`, 패키지 21개). 6절에서 donut·pico·alley8를 먼저 하더라도, 이 확인은 4절의 스위치를 켠 뒤 5절의 예행에서 하고, **이 확인이 끝나기 전에는 `THINKGROW_BUILD_ISOLATION_VERIFIED`를 `1`로 두지 않는다.** 그런데 이 스위치가 `0`이면 빌드가 시작되지 않는다(`BUILD_ISOLATION_UNVERIFIED`로 기록된다). 그래서 합성 빌드는 **스위치를 `1`로 둔 상태에서, 검토자 계정으로, `_example`이 아닌 의존 모듈이 있는 합성 제출물 하나**를 빌드해 보는 것으로 한다. 이때는 학생을 들이지 않는다. 합성 제출물은 비공개로 내고 확인이 끝나면 승인을 회수한다(5절의 순서와 같다).
- **확인 필요**: 확인 1~4를 어떤 화면·명령으로 읽을지. 후보는 Cloud Build 콘솔의 빌드 기록과 로그(Cloud Logging)다. 로그에서 토큰 값을 찾으려고 값을 복사하거나 붙여 넣지 않는다. 이미지 레이어 검사 방법도 **확인 필요**.
- 합성 패키지를 어떻게 만들지(공개 인터넷으로 나가 보려는 의존 모듈을 일부러 넣을 수 있는지)는 저장소에 없다. **확인 필요**. 설치 스크립트는 `--ignore-scripts`로 돌지 않으므로(`server_game_build.py`) 빌드 중에 외부로 나가 보는 코드를 돌릴 수는 없다. 외부 통신 차단은 "풀 설정이 `NO_PUBLIC_EGRESS`"라는 2-1절 확인과, 비공개 미러만으로 빌드가 성공한다는 사실로 본다.

**2026-11-28 실서버 결과 (에듀런 3D 1.1.0 비공개 제출 `sub-srv-76ddea47…`, 2026-12-01 기록)**
- 빌드 성공(11-28 21:48 UTC, Cloud Build `0b2ca65d-…`): 의존 모듈이 비공개 미러로 받아졌고(확인 1), 이미지 digest가 기록됐다(확인 4). 공개 인터넷 차단(확인 2)은 2-1절의 풀 설정으로 본다. 토큰(확인 3)은 2-6절 11-29 기록대로 이 이미지의 층에 빈 `run/secrets` 폴더만 있고 `/root/.npmrc`가 없었다. 빌드 로그는 따로 보지 않았다.
- 이 제출은 최종 승인 없이 `built`로 남아 있었다. `built`에서는 검토자 버튼이 "최종 승인"뿐이고 거절·회수가 없어서, 12-01에 최종 승인 뒤 배포하지 않고 바로 회수했다(서비스는 만들어지지 않았다).
- **이 제출은 옛 코드였다**: 게임 저장소의 11-21 고침(`server-kit` 방 다시 열기 뒤 옛 탭을 409 `RUN_REPLACED`로 막음)이 빠져 있다. 지금 저장소로 만든 1.1.0과 `kit/rooms.js`, `kit/state.js`, `server.js`가 다르다(zip 해시 `55f1ab…` 대 `f65856…`). 6절에서 edu-runner를 낼 때는 지금 저장소로 새로 만들고 버전을 올린다(1.1.1 등. 같은 번호는 내용이 다른 1.1.0이 둘이 되어 헷갈린다).

네트워크 쪽 확인(`THINKGROW_SERVER_GAME_NETWORK_ISOLATION_VERIFIED`): 코드는 이 값이 `1`인지와 VPC·서브넷 이름 모양만 본다. **방화벽이 실제로 막는지는 코드가 확인하지 않는다**(10-21 문서). 사람이 2-1절의 세 가지 확인을 마친 뒤에만 `1`로 둔다. 5절의 예행에서 게임 서버가 정말 밖으로 나가지 못하는지 보는 방법은 **확인 필요**(게임에서 외부 주소를 부르는 합성 게임이 저장소에 없다).

### 2-6. 실행 중인 게임 서버의 격리 확인 (확인용 게임)
2-5절은 **빌드할 때**의 격리다. **돌고 있는 게임 서버**가 밖으로 통신하지 못하고, 손에 넣을 수 있는 Google 계정 토큰이 쓸모없는지는 확인용 게임과 아래 6번의 읽기 명령으로 본다. 게임 저장소의 `server-games/_isolation-probe/`이고, 쓰는 법은 그 폴더의 `README.md`에 있다.

1. 게임 저장소에서 패키지를 만든다.
   ```powershell
   npm run package:server -- server-games/_isolation-probe
   ```
   결과는 `dist/server/tg-isolation-probe-1.1.0.zip`이다.
2. 5-2절과 같은 순서로 제출 → 검토 → 빌드 → 승인 → 배포하고, 교사 계정으로 설치해 방을 연다. 이 게임은 실명·화면 권한·자료 묶음·나눔을 신청하지 않는다(검토 화면의 "이 게임이 신청한 것"이 "추가로 신청한 것이 없습니다."인지 본다).
3. 교사 화면에서 "확인 실행"을 누른다(1분에 3번까지). 화면 위쪽의 "지금 실행 환경"이 **Cloud Run**인지 본다.
4. 맨 위 요약을 읽는다.
   - "실패 N건 — 서버형 게임을 켜지 마세요"면 표에서 실패 줄을 본다. 밖의 주소로 연결됐거나, 비밀값처럼 보이는 환경 변수 이름이 있거나, 인증 정보 폴더 안에 무엇이 있다는 뜻이다. **이 상태로는 6절로 넘어가지 않는다.** 2-1절의 방화벽과 게임 실행 계정의 권한을 다시 본다.
   - "격리 확인: 모두 통과"면 5번으로 간다. 아직 끝이 아니다.
5. 1번 줄(토큰)은 Cloud Run에서 **"참고"**로 나온다. Cloud Run은 메타데이터 서버를 끌 수 없어서 모든 서비스가 자기 실행 계정의 토큰을 받을 수 있다. 진짜 방어는 "게임 실행 계정 `tg-game-runtime`에 역할이 하나도 없음"이므로 6번에서 따로 확인한다.
6. **[읽기]** 게임 실행 계정의 권한을 본다.
   ```powershell
   gcloud projects get-iam-policy <프로젝트 id> --flatten="bindings[].members" --filter="bindings.members:tg-game-runtime" --format="value(bindings.role)"
   gcloud asset search-all-iam-policies --scope=projects/<프로젝트 id> --query="policy:tg-game-runtime" --format="value(resource,policy.bindings.role)"
   gcloud iam service-accounts get-iam-policy tg-game-runtime@<프로젝트 id>.iam.gserviceaccount.com --format=json
   ```
   - 기대하는 결과: 첫째·둘째 명령은 **아무것도 출력하지 않는다**(프로젝트에도, 버킷 같은 개별 리소스에도 역할이 없다). 셋째 명령은 `tg-server-game-ops`에게 `roles/iam.serviceAccountUser`를 준 줄 하나뿐이다(배포할 때 이 계정을 실행 계정으로 지정하는 데 필요하다).
   - 둘째 명령은 Cloud Asset API(`cloudasset.googleapis.com`)가 켜져 있어야 한다.
   - 하나라도 다르면 6절로 넘어가지 않는다.
7. 확인이 끝나면 이 게임의 승인을 회수해 내린다(5-2절). 그 뒤 옛 서비스 정리는 5-5절과 같다.

- 이 게임은 정해진 주소 몇 곳(메타데이터 서버, `example.com`, `1.1.1.1`, `storage.googleapis.com`)에만 연결을 **시도**한다. 실서버에서는 방화벽이 막아야 한다. 토큰이 받아지더라도 길이만 보여 주고 값은 버린다.
- 7번 줄(`/var/run/secrets`)은 폴더가 있는지가 아니라 **안에 무엇이 있는지**로 판정한다. 이미지 빌드가 저장소 토큰을 `RUN --mount=type=secret`으로 넘기면서 빈 `/run/secrets` 폴더를 이미지 층에 남기기 때문이다. 안에 무엇이 있거나 안을 볼 수 없으면 실패다.
- 개발 PC의 로컬 시험 관문에서 돌리면 밖으로 연결되므로 연결 항목이 실패로 나온다. 그것은 정상이다. 판정은 실서버(Cloud Run)에서 낸 결과만 본다.
- 이 확인은 **게임 서버가 실행되는 동안**의 격리만 본다. 빌드 때의 격리(2-5절)와 관문이 막는 것(브라우저가 게임 서버의 내부 경로에 닿지 못하는 것)은 따로다.

**2026-11-29 실서버 결과 (버전 1.0.0으로 실행, 통과로 판정)**
- 실행 환경 Cloud Run. 밖으로 TCP 3건·HTTPS 1건 모두 막힘(시간 초과). 환경 변수 이름 12개 중 비밀값처럼 보이는 이름 없음. `.config/gcloud` 없음.
- 1.0.0은 두 줄을 실패로 냈다. 둘 다 실제 구멍이 아니어서 1.1.0에서 판정을 고쳤다.
  - 1번 토큰: 받아졌다(길이만 표시). 6번의 세 명령 결과가 기대와 같았다(프로젝트 역할 없음, 리소스 권한 없음, 계정 자신의 정책은 `tg-server-game-ops`의 `serviceAccountUser` 하나).
  - 7.1번 `/var/run/secrets`: 있었다. 확인 게임과 edu-runner 이미지의 층을 읽어 보니 마지막 층(`RUN --mount=type=secret` 층)에 빈 `run/secrets` 폴더만 있고 파일은 없었다. `/root/.npmrc`도 남아 있지 않았다.

---

## 3. API 설정

### 3-1. 환경 변수 표
코드에서 읽는 이름만 적었다. "값이 어디서"는 값을 얻는 곳이다. 읽는 파일은 저장소 `cloud/` 아래다.

**비밀값**

| 이름 | 뜻 | 값의 모양 | 읽는 곳 |
|---|---|---|---|
| `THINKGROW_GAME_SESSION_SECRET` | 입장권·연결 권한·상태 보관 서명 키 | 무작위 문자열, **16자 이상**(짧으면 `SESSION_SECRET_NOT_CONFIGURED`). 직접 만든다. **Secret Manager 비밀값으로 넣는다.** 화면에 찍거나 저장소·로그에 남기지 않는다 | `server_game_service.py`, `server_game_state.py` |

**서버형 게임 자원(2-2절 스크립트 출력에서 복사)**

| 이름 | 뜻 | 값의 모양 | 읽는 곳 |
|---|---|---|---|
| `THINKGROW_SERVER_GAME_BUILD_BUCKET` | 빌드 전용 버킷 | `schoolclassscorecheck-server-game-build` | `service_container.py` |
| `THINKGROW_SERVER_GAME_BUILD_POOL` | 외부 통신 차단 빌드 풀 | `projects/<프로젝트 id>/locations/us-central1/workerPools/thinkgrow-server-game-build` | `server_game_build.py` |
| `THINKGROW_SERVER_GAME_BUILD_SA` | 빌드 계정 | `tg-server-game-build@<프로젝트 id>.iam.gserviceaccount.com`(`think-grow-api-sa`·`think-grow-build-sa` 이름은 거부됨) | `server_game_build.py` |
| `THINKGROW_SERVER_GAME_OPERATOR_SA` | 운영 계정 | `tg-server-game-ops@<프로젝트 id>.iam.gserviceaccount.com` | `server_game_cloud.py` |
| `THINKGROW_SERVER_GAME_ARTIFACT_REPOSITORY` | 결과 이미지 저장소 | `us-central1-docker.pkg.dev/<프로젝트 id>/server-game-images` | `server_game_build.py` |
| `THINKGROW_SERVER_GAME_NPM_REGISTRY` | npm 미러 | `https://us-central1-npm.pkg.dev/<프로젝트 id>/server-game-npm/` | `server_game_build.py` |
| `THINKGROW_SERVER_GAME_PYTHON_INDEX` | Python 미러 | `https://us-central1-python.pkg.dev/<프로젝트 id>/server-game-python/simple/` | `server_game_build.py` |
| `THINKGROW_SERVER_GAME_DOCKERFILE_FRONTEND_IMAGE` | Dockerfile 해석기 이미지 | `…/server-game-base/docker/dockerfile@sha256:<64자>` (스크립트 출력) | `server_game_build.py` |
| `THINKGROW_SERVER_GAME_TOKEN_BUILDER_IMAGE` | 토큰 발급 단계 이미지 | `…/server-game-tools/google.com/cloudsdktool/google-cloud-cli@sha256:<64자>` (스크립트 출력) | `server_game_build.py` |
| `THINKGROW_SERVER_GAME_DOCKER_BUILDER_IMAGE` | docker 빌드 단계 이미지 | `…/server-game-tools/cloud-builders/docker@sha256:<64자>` (스크립트 출력) | `server_game_build.py` |
| `THINKGROW_SERVER_GAME_BASE_IMAGES` | 엔진 이름 → 고정 이미지 | JSON: `{"node:20":"…@sha256:…","node:22":"…","python:3.11":"…","python:3.12":"…"}` (스크립트 출력) | `server_game_build.py` |
| `THINKGROW_UNTRUSTED_VPC_NETWORK` | 게임 전용 VPC 이름 | `thinkgrow-untrusted-games` | `server_game_service.py` |
| `THINKGROW_UNTRUSTED_VPC_SUBNET` | 게임 전용 서브넷 이름 | `thinkgrow-untrusted-games-uscentral1` | `server_game_service.py` |

**이미 있는 값(바꾸지 않는다)**: `THINKGROW_GAME_PACKAGE_REVIEWER_UIDS`(검토자 Firebase UID, 콤마 구분. `server_game_service.py`), `THINKGROW_ENGINE_ORIGIN`(API의 Cloud Run 주소. 4절의 버킷 CORS에 쓴다), `THINKGROW_PUBLIC_ORIGIN`(앱 주소), `THINKGROW_MEDIA_BUCKET`(학생 자료·게임 저장본 버킷). 배포 때 기본값은 `scripts/firebase_runtime_config.py`가 정한다.

**선택**: `THINKGROW_GCP_PROJECT`, `THINKGROW_GCP_REGION`(기본 `us-central1`). 없으면 설정된 프로젝트와 `us-central1`을 쓴다(`server_game_service.py`의 `_cloud_location`).

**스위치 네 개**(값은 `1`. 코드는 `1`·`true`·`True`를 받는 곳도 있고 `1`만 받는 곳도 있으므로 항상 `1`로 쓴다)

| 이름 | 켜면 | 읽는 곳 |
|---|---|---|
| `THINKGROW_BUILD_ISOLATION_VERIFIED` | 빌드가 시작될 수 있다. `0`이면 빌드 요청이 `BUILD_ISOLATION_UNVERIFIED`로 실패한다 | `server_game_service.py` |
| `THINKGROW_SERVER_GAME_NETWORK_ISOLATION_VERIFIED` | 게임 서버 배포가 전용 VPC로 나갈 수 있다. 정확히 `1`이어야 한다. 아니면 `SERVER_GAME_NETWORK_NOT_CONFIGURED` | `server_game_service.py` |
| `THINKGROW_SERVER_GAME_CONTROL_PLANE_ENABLED` | 운영 계정을 빌리는 Cloud 클라이언트가 만들어진다. 정확히 `1`이어야 한다. 운영 계정 이름이 틀리면 `SERVER_GAME_OPERATOR_NOT_CONFIGURED` | `server_game_cloud.py` |
| `THINKGROW_SERVER_GAMES_ENABLED` | **서버형 게임이 실제로 켜진다.** 배포, 입장권 발급·검증, 방 입장, 정리 목록 쓰기·삭제, 상태 보관, 게임 관제실의 "실행 준비" 표시가 이 값을 본다 | `server_game_service.py`, `server_game_state.py`, `game_service.py` |

참고: `cloud/run-service.template.yaml`(준비용 틀)에는 위 자원 이름이 있으나 `THINKGROW_GAME_SESSION_SECRET`과 `THINKGROW_UNTRUSTED_VPC_NETWORK`·`_SUBNET`이 **없다**. 틀을 믿지 말고 위 표를 따른다.

### 3-2. 값을 넣는 방법
`scripts/firebase_deploy.py deploy`는 환경 변수를 직접 받지 않는다(받는 것은 검토자 UID와 저장 한도뿐이다. `--runtime-config`). 그래서 새 환경 변수는 gcloud로 넣는다. 이 저장소에서 확인한 모양은 `scripts/stage_app_identity_core.py`가 쓴 `gcloud run deploy think-grow-api --image=… --no-traffic --tag=… --update-env-vars=… --update-secrets=…`와, 트래픽을 옮기는 `gcloud run services update-traffic think-grow-api --to-revisions <리비전>=100 --region us-central1 --project <프로젝트 id>`(`cloud/PHASE7_DEPLOYMENT_GATE.md`)다.

순서
1. **[확인]** 지금 서비스 이미지(digest)를 안다. 이 저장소에서 확인한 곳은 배포 상태 파일의 `deployed_image`(`firebase_deploy.py`의 `deploy()`가 쓴다)다. 서비스의 현재 설정을 읽는 gcloud 명령(`gcloud run services describe …`)은 **확인 필요**(저장소에서 쓰인 적 없음).
2. 비밀값을 Secret Manager에 만든다. **확인 필요**: Secret Manager에 비밀값을 만드는 명령(저장소에서 쓰인 적 없음). 만든 뒤 API 서비스 계정에 그 비밀값의 읽기 권한(`roles/secretmanager.secretAccessor`)을 **먼저** 준다. 권한 없이 배포하면 새 리비전이 시작하지 못한다.
3. **[변경]** 새 리비전을 **트래픽 없이** 만든다(`--no-traffic --tag`). 이때 스위치 네 개는 아직 넣지 않는다(또는 `0`).
   ```powershell
   gcloud run deploy think-grow-api --image=<현재 이미지 digest> --region us-central1 --project <프로젝트 id> --no-traffic --tag=sgsetup --update-env-vars=THINKGROW_SERVER_GAME_BUILD_BUCKET=<…>,THINKGROW_SERVER_GAME_OPERATOR_SA=<…> --update-secrets=THINKGROW_GAME_SESSION_SECRET=<비밀값 이름>:latest
   ```
   - 환경 변수가 많으므로 한 번에 다 넣어도 되고 여러 번 나눠도 된다. JSON 값(`THINKGROW_SERVER_GAME_BASE_IMAGES`)은 쉼표 때문에 `--update-env-vars`의 구분자와 겹친다. **확인 필요**: 구분자를 바꾸는 gcloud 문법.
   - 되돌리는 방법: 이 단계는 트래픽을 받지 않으므로 사용자에게 영향이 없다. 새 리비전을 쓰지 않으면 그만이다.
4. **[확인]** 새 리비전의 환경 변수가 이전 리비전과 같고 **추가한 것만** 다른지 본다(이미 있는 `THINKGROW_SERVICE_STATE`, `THINKGROW_PRODUCTION_VERIFIED` 등이 바뀌지 않았는지). 읽는 명령은 **확인 필요**. `scripts/school_signup_release.py`의 `checked_runtime`이 같은 종류의 확인을 코드로 한다(점검 상태·검증 표시·이미지).
5. **[변경]** 트래픽을 새 리비전으로 옮긴다.
   ```powershell
   gcloud run services update-traffic think-grow-api --to-revisions <새 리비전 이름>=100 --region us-central1 --project <프로젝트 id>
   ```
   - 되돌리는 방법: 같은 명령에 **이전 리비전 이름**을 준다. 이전 리비전 이름은 `deploy` 때 `cloud/deployment-state.json`의 `previous_ready_revision`에 적힌다(읽기만 한다).
6. 앞으로 `firebase_deploy.py deploy`를 다시 해도 이 환경 변수들은 이전 리비전에서 이어 받는다(3-2의 첫 줄). 다만 **동시 요청 수는 이어 받지 않는다**(3-4절).

### 3-3. 스위치를 켜는 순서
앞의 것이 끝난 뒤에만 다음을 켠다. 한 번에 하나씩 3-2의 3~5번을 다시 한다.

| 순서 | 켜기 | 켜기 전에 끝나 있어야 할 것 |
|---|---|---|
| ① | 3-1의 자원 변수와 비밀값(스위치 없이) | 2-2절 |
| ② | `THINKGROW_SERVER_GAME_NETWORK_ISOLATION_VERIFIED=1` | 2-1절 VPC·방화벽 세 가지 확인 |
| ③ | `THINKGROW_SERVER_GAME_CONTROL_PLANE_ENABLED=1` | 2-4절 권한(API → 운영 계정 대리, 운영 계정의 Cloud Build·Cloud Run 권한) |
| ④ | `THINKGROW_BUILD_ISOLATION_VERIFIED=1` | 2-5절은 이 스위치를 켠 **뒤에** 합성 빌드로 확인한다(위 2-5의 순서). 확인 전에는 합성 빌드 외에 아무것도 승인·배포하지 않는다 |
| ⑤ | `THINKGROW_SERVER_GAMES_ENABLED=1` | ①~④, 1절 배포, 3-4절 동시 요청 결정 |

- ⑤를 켜기 직전에 10-21 문서의 로그 제외 필터를 정한다. 게임 연결 경로(`/api/games/server-sessions/play/…`)에 세션 값이 들어 있어 요청 로그에 남지 않게 한다는 것이다(`docs/server-game-fixes-verification-2026-10-21.md`의 "운영 활성화 전 설정"). **확인 필요**: 로그 제외 필터를 만드는 명령이나 화면(저장소에 없다).
- **되돌리기(모두)**: `THINKGROW_SERVER_GAMES_ENABLED=0`을 3-2와 같은 방법으로 넣거나, 이전 리비전으로 트래픽을 되돌린다. 꺼도 이미 만들어진 Cloud Run 서비스와 설치 기록은 지워지지 않는다. 스위치가 꺼지면 정리(`server_game_cleanup.py`)와 목록 쓰기도 일어나지 않는다(`server-game-cleanup.md`).

### 3-4. API 동시 요청
- 지금 값은 **80**이다(계획 1-3절 실서버 읽기. `scripts/firebase_deploy.py`가 `maxInstanceRequestConcurrency`를 80으로 정했다. GAME-V13b 이후에는 실서버에 더 높은 값이 있으면 그 값을 이어받는다). 모든 게임 연결이 API를 거친다.
- V0 실측(`docs/game-modules/reports/GAME-V0-measure.md` 5절, 31명 = 교사 1 + 학생 30)
  - donut 최대 35, EduWorld 이동자 15명 47, 30명 모두 이동 62. alley8·pico·edu-runner-3d는 코드 읽기 추정으로 32~35(edu-runner-3d는 31명이 같은 시각에 다시 붙으면 일시적으로 60~100).
  - 같은 5절 5-4: 한 학급이면 80에서 EduWorld는 1학급, 나머지는 2학급이면 찬다. 교사 화면·앱 요청도 같은 80을 쓰므로 실제로는 더 적다.
  - 같은 5절은 "API 동시 요청을 올리는 일을 게임 서비스 한도 250과 같이 해야 의미가 있다"고 하면서도 **어떤 값이 적당한지는 이번 측정만으로 정하지 못한다**고 했다. 계획은 **250을 권한다.**
- 250으로 올릴 때의 주의(코드·계획에서 확인한 것)
  - 올린 값은 `scripts/firebase_deploy.py deploy`를 다시 돌려도 **유지된다**(GAME-V13b). 배포가 지금 실서버 서비스의 `maxInstanceRequestConcurrency`를 읽어, 정수이고 80 이상 1000 이하이면 그 값을 쓰고, 아니면(읽지 못함, 서비스가 아직 없음, 범위 밖, 80 미만) 80을 쓴다. 배포 출력에 "동시 요청: N (실서버 값을 이어받음 / 기본값)" 한 줄이 나오니 확인한다. 낮추려면 80 미만은 이어받지 않으므로 80이 최저다. 값을 **처음 올리는 방법**(아래 gcloud 옵션)은 그대로 "확인 필요"다.
  - API는 CPU 1, 메모리 2Gi다(`firebase_deploy.py`). 연결 수백 개를 CPU 1대가 중계할 수 있는지는 **재지 않았다**(V0는 로컬 측정, 실제 Cloud Run은 못 쟀다). **확인 필요**. 예행(5절)에서 31명 규모로 돌려 보고, 응답이 느려지면 값을 낮춘다.
  - 올리는 gcloud 옵션(`--concurrency` 등)은 저장소에서 쓰인 적이 없다. **확인 필요**.
- **인스턴스 수(`maxScale`)는 올리지 않는다(지금은).** 5종이 모두 은퇴하기 전에는 엔진 게임이 API 컨테이너 안의 자식 프로세스로 돈다. 인스턴스가 둘이면 엔진 방이 인스턴스마다 갈린다. 엔진을 API 이미지에서 빼는 일(V15)이 끝난 뒤에 올린다. 그때 알아 둘 것(코드·계획 확인)
  - 권한 확인 캐시(3초)와 나눔의 분당 요청 한도(세션당 60번)는 **인스턴스마다 따로** 센다(`cloud/server_game_gateway.js`, `server_game_service.py`).
  - 상태 보관에는 순서 보호가 있다. 복원받은 인스턴스(`boot_id`)만 저장할 수 있고 `rev`가 작아지는 저장은 거부된다(`server_game_state.py`). 관문이 둘이어도 저장이 꼬이지 않게 만들어져 있다.

---

## 4. EduWorld 자료 올리기 (eduworld-3d를 옮기기 전에)

자료 묶음을 만들고, 버킷을 만들고, 올리고, 확인하는 것은 **`docs/game-modules/runbooks/eduworld-asset-pack.md`를 그대로 따른다.** 이 문서는 그 뒤의 연결만 적는다.

1. `eduworld-asset-pack.md`의 1~5번(build → 버킷 만들기 → 올리기 → verify → 예산 알림)을 끝낸다. 지역은 서울 `asia-northeast3`이다.
2. **버킷 CORS에 넣을 출처**: 자료는 게임 화면이 아니라 **실행 화면(부모 문서)** 이 받는다. 실행 화면은 API의 Cloud Run 주소에서 뜬다. 코드에서 이 출처는 `THINKGROW_ENGINE_ORIGIN`의 값이다(`cloud/games_runtime.js`가 `createServerGameGateway({origin: THINKGROW_ENGINE_ORIGIN …})`로 만든다). 그래서 CORS의 `origin`에는 **이 값(API 주소)** 이 들어가야 한다. `eduworld-asset-pack.md`가 적은 "앱 주소와 API 주소" 중 앱 주소는 이 경로에서는 쓰이지 않는다(넣어도 해는 없다). 값은 **[확인]** 3-1절 "이미 있는 값"에서 읽는다(Cloud Run 서비스 설정을 읽는 명령은 3-2의 1번과 같이 **확인 필요**).
3. **`cloud/asset_packs.json`에 주소와 버전을 적어 배포한다.** 지금은 빈 객체 `{}`이다. 모양(`docs/game-modules/tasks/GAME-V5.md`)
   ```json
   {"eduworld-library": {"base": "https://storage.googleapis.com/<버킷>", "versions": ["1"]}}
   ```
   - `base`는 `https://storage.googleapis.com/<버킷>`(끝에 `/`나 경로 없음)이어야 한다(`cloud/server_game_assets.js`의 정규식).
   - 게임의 `game.json`은 `asset_packs: [{"id": "eduworld-library", "version": "1"}]`이다(게임 저장소 `server-games/tg-eduworld-3d/game.json`). 설정 파일에 같은 id·버전이 없으면 승인 단계에서 걸린다.
   - 이 파일은 API 이미지에 들어 있다(`scripts/firebase_deploy.py`의 `SOURCE_FILES`). 수정은 코드 변경이므로 개발 쪽에서 PR로 만들고(계획 5장 V12 "사용자 할 일 5번"), **API를 다시 배포해야** 반영된다. 이 PR은 개발 세션이 만든다.
   - 되돌리는 방법: 파일을 `{}`로 되돌려 다시 배포한다.
4. **[확인]** 실제 주소로 두 번째 방문이 캐시에서 읽히는지는 5절의 예행에서 학생 기기의 브라우저로 본다(계획 위험 1: Chromium은 확인했고 실제 Safari·Chromebook과 실제 `storage.googleapis.com` 주소는 아직이다).

---

## 5. 예행 (가짜 게임 하나로 끝까지)

실제 게임을 옮기기 전에 게임 저장소의 예제 게임(`_example`)으로 전체 길을 한 번 돈다. `_example`의 id는 `tg-server-example`이고 `permissions.identity: "display_name"`을 신청한다. 그래서 **게시자 계정으로** 제출해야 승인된다.

### 5-1. zip 만들기
게임 저장소 작업 폴더(`thinkgrow-games`)에서 한다(`server-games/README.md`).
```powershell
npm run package:server -- server-games/_example
```
- 기대하는 결과: `dist/server/tg-server-example-1.0.0.zip`. 오류 없이 끝나고, 도구가 zip을 다시 읽어 같은 검사를 한 번 더 한다.
- 같은 입력이면 같은 zip이다. zip의 SHA-256을 적어 둔다(아래 검토 때 대조한다).
```powershell
Get-FileHash -Algorithm SHA256 dist/server/tg-server-example-1.0.0.zip
```

### 5-2. 제출 → 검토 → 빌드 → 승인 → 배포
화면은 모두 **게임 관제실**(`/cloud-games.html`, 제목 "통합 게임 관제실")이다. 탭 이름은 "수업 운영", "게임 탐색", "내 게임", "공유·관리"이다(`cloud/site/cloud-games.html`).

| 단계 | 계정 | 화면 | 누르는 것 |
|---|---|---|---|
| 제출 | **게시자** | "공유·관리" 탭 → "교사 제작 게임 제출" | 서버형 게임(Node/Python 컨테이너 ZIP) 선택 → zip 선택(검사 결과 확인) → 공개 범위 "마켓플레이스 공개" → 권리 확인 체크 → "검토 요청 제출" |
| 검토 | **검토자** | "공유·관리" 탭 → "게임 패키지 검토" → "검토 상세 보기" | "이 제출의 빌드 승인" |
| 빌드 | 검토자 | 같은 상세 → "격리 샌드박스 빌드" | "제한된 환경에서 컨테이너 빌드 실행" |
| 최종 승인 | 검토자 | 같은 상세 → "불변 버전 승인" | "빌드 아티팩트 및 불변 해시 최종 승인" |
| 배포 | 검토자 | 같은 상세 → "운영자 격리 배포" | "격리된 Cloud Run 샌드박스에 배포" |

- 검토자는 **제출자 본인이 아니어야** 한다(본인 제출물은 검토 버튼이 나오지 않는다).
- **검토 화면의 "이 게임이 신청한 것"을 6-1절의 표와 대조한다**(GAME-V13b). 제출 상세와 제출 전 검사 결과에 실명(`identity`)·화면 권한(`ui`)·자료 묶음(`asset_packs`)·나눔 권한(`content_sharing`)·연결 유지 시간·데이터 보관이 말로 나오고, 빌드 승인·최종 승인 버튼 바로 위에 한 줄 요약이 한 번 더 나온다. 순서: (1) 상세 화면의 "ZIP SHA-256"이 5-1에서 계산한 값과 같은지 본다. (2) "이 게임이 신청한 것"을 6-1절의 표와 대조한다. (3) 표와 다르면 "이 제출을 거절"한다. 화면이 이상해 보이면 대안으로 그 zip을 풀어 루트의 `manifest.json`에서 `permissions`, `ui`, `asset_packs`를 직접 읽어도 된다.
- 실명과 나눔을 신청한 게임은 운영자가 낸 게임만 최종 승인된다. 화면은 제출자가 운영자인지 알지 못하므로(서버 응답에 그 정보가 없다) 그 두 줄 옆에 "운영자가 낸 게임만 승인됩니다."만 보여 준다. 운영자가 아닌 계정이 낸 것을 승인하면 서버가 거부한다.
- 공개로 제출하고 권리 확인을 했으면 배포가 끝날 때 **마켓에 자동 게시**된다(`cloud/server_game_service.py`의 `deploy_submission`). 비공개로 냈다면 제출 상세의 "마켓플레이스에 공개 전환"을 게시자 계정으로 누른다(권리·개인정보 확인 두 가지가 필요하다).
- 이 단계에서 5분이 넘는 시간이 걸릴 수 있다(빌드 제한 시간은 코드에서 600초). 빌드나 배포가 실패하면 상세 화면에 사유가 나온다.
- **되돌리는 방법**: 검토자 계정으로 같은 상세의 "이 제출의 승인/배포 철회"(사유 필요). 회수하면 그 제출물에서 나온 설치와 서비스가 정리 대기 목록에 적힌다(`server-game-cleanup.md`).

### 5-3. 교사 설치 → 방 열기 → 학생 입장
| 단계 | 계정 | 화면 | 누르는 것 / 볼 것 |
|---|---|---|---|
| 설치 | **시험용 교사**(게시자와 다른 계정) | "교사 자료 마켓플레이스"(`/marketplace.html`) → 종류 필터 "서버형 게임" → 게임 상세 | "설치 후 바로 배정" → 같은 이름의 창에서 학급 선택 → "내용·출처·검토 상태를 확인했습니다" 체크 → "설치 후 배정". **"게임 서버를 준비하는 중입니다. 1분쯤 걸립니다."** 라는 진행 표시가 보여야 하고, 끝나면 "서버형 게임은 승인된 실행본을 내 계정에 설치했습니다…"라고 나온다 |
| 방 열기 | 시험용 교사 | 게임 관제실 "수업 운영" 탭 → 학급 선택 → 그 게임 카드 | "학급 방 열기 · QR/코드 만들기" |
| 교사 입장 | 시험용 교사 | 같은 카드 | "교사용 게임 화면 열기" |
| 학생 입장 | 학생 기기 | 학생 배움터의 게임 목록 또는 QR·참여 링크 | 게임 입장 |

- 설치가 실패하면 진행 표시가 오류 메시지로 바뀌고 "다시 시도"가 나온다(`cloud/site/marketplace.js`, `cloud-games.js`). 같은 요청을 다시 보내도 두 번 설치되지 않는다.
- 게시자 계정이 자기 제출 상세의 "배포된 게임을 내 계정에 설치"로 설치해도 된다. 마켓 경로(교사가 마켓에서 설치하는 것)를 예행하려면 시험용 교사로 마켓에서 설치한다.
- 처음 입장은 몇 초 느릴 수 있다(게임 서버가 0대에서 켜지는 시간).
- **설치하면 게임 서버(Cloud Run 서비스)가 하나 더 생긴다.** 검토 때 배포된 서비스와 이름 끝이 다르다(예: `tg-game-tg-server-exampl-aea18…`은 검토 배포, `…-3ba16…`은 설치). 학급 방은 설치 쪽 서비스를 쓰므로 5-4의 인스턴스 수와 기록은 설치 쪽 서비스에서 본다. 이름은 `gcloud run services list --project=<프로젝트 id> --region=us-central1 --filter="metadata.name~^tg-game-"`로 본다 **[읽기]**.
- 학생 배움터의 "학급 게임 참여" 목록으로 들어가면 4자리 방 코드를 브라우저 기본 입력창으로 묻는다. 앱 안 브라우저처럼 입력창이 막힌 곳에서는 QR·참여 링크로 들어간다.

### 5-4. 15분 유지, 서버 재시작, 방 닫기
1. **15분 유지**: 교사와 학생 한 명 이상이 15분 동안 연결을 유지한다. 웹소켓만 쓰는 게임은 연결이 5분마다 끊기지 않아야 한다(제한 3600초). SSE를 쓰는 게임(`_example`, `tg-donut`, `tg-eduworld-3d`)은 제한이 300초라 5분마다 한 번 끊기고 1초 안에 스스로 다시 붙어야 한다(2026-12-01부터. 아래 발견 1). 화면이 다시 붙는지, 다시 붙을 때 화면이 처음부터 다시 그려지지 않는지 본다.
2. **게임 서버를 내렸다 올렸을 때 상태가 돌아오는지**: 게임 화면에서 상태를 하나 바꿔 두고(예: 카운터를 올린다) 모든 학생이 나간 뒤 기다린다. 요청이 없으면 Cloud Run이 인스턴스를 0대로 내린다(`minScale 0`). 인스턴스가 0이 된 것을 확인하고, 다시 입장해 바꿔 둔 상태가 돌아오는지 본다. 인스턴스 수를 보는 화면은 Cloud Run 콘솔의 해당 서비스 측정항목이다(**확인 필요**: 화면 이름). 인스턴스가 내려가기까지 얼마나 걸리는지는 저장소에 없다(**확인 필요**).
   - 저장은 쓰기 요청 뒤 1초 안, 연결이 있는 동안 10초마다, 마지막 연결이 끊긴 직후에 일어난다. 마지막 저장 직전 1~10초의 변경은 잃을 수 있다(9절).
3. **31명 규모의 부하**(선택): V0가 못 쟀다(실제 Cloud Run의 지연과 CPU). 시험용 학생 계정이 모자라면 5명으로 하고 결과를 기록해 둔다.
4. **방 닫기**: 교사 화면 "방 닫기". 학생 연결이 끊기는지 본다(권한 재확인은 5초 주기, 권한 확인 캐시 3초라 최대 몇 초 걸린다).
5. **인스턴스 0대 확인**: 요청이 없으면 0대로 내려간다. 같은 측정항목에서 본다(위와 같이 **확인 필요**).

- 인스턴스 수는 Cloud Monitoring 측정항목 `run.googleapis.com/container/instance_count`(`state`가 `active`·`idle`)로도 읽을 수 있다 **[읽기]**. 값은 2~5분 늦게 들어온다. 요청을 받는 동안은 `active`, 요청이 끝난 뒤에도 Cloud Run이 한동안 `idle`로 남겨 두므로 `idle`이 0이 될 때까지 기다린다(2026-11-30에는 마지막 요청 뒤 12분이 지나도 `idle` 1이었다).
- 게임 서버 요청 기록(`gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="<설치 쪽 서비스>"'`)에서 `/__thinkgrow/state`가 10초마다 찍히면 게이트웨이가 아직 열린 연결이 있다고 보는 것이다. 브라우저를 다 닫았는데도 계속 찍히면 연결이 남은 것이다.

#### 2026-11-30 예행 기록 (예제 게임, 검토자 계정의 시험 학급)
- 15분 유지: 통과. 교사·학생이 04:43~04:58 연결을 유지했고, SSE·웹소켓 모두 끊기지 않았으며 학생의 +1이 양쪽에 반영됐다.
- 발견 1: 브라우저가 게임 화면을 떠나도 **SSE 연결이 게이트웨이와 게임 서버 사이에 3600초 동안 남았다**(웹소켓은 바로 끊김). 그동안 상태 저장 요청이 10초마다 계속되어 인스턴스가 0대로 내려가지 않았다.
  - 처음 고침(15초마다 주석 줄, API 00216-ter)은 효과가 없었다. 예제 게임은 원래 15초마다 `: beat`를 쓰는데도 남았다. Cloud Run 앞단은 페이지가 떠난 뒤에도 쓰기를 받아 주고 연결을 닫지 않는다.
  - 두 번째 고침(API 00218-buz): 게이트웨이가 SSE 하나를 5분 뒤 이벤트 사이에서 끝낸다. TgClient.sse가 1초 안에 다시 붙는다. 게이트웨이 쪽은 통했다. 연결이 07:41:03에 열렸고 07:46에 한 번 다시 붙었으며, 상태 확인(연결이 있을 때만 10초마다)이 07:51:04에 멈췄다(pane이 가려져 다시 붙기가 미뤄짐).
  - **남은 문제(게임 서버 쪽)**: 게임 서버 앞의 Cloud Run 앞단도 게이트웨이가 끊은 것을 게임에 전하지 않는다. 게이트웨이가 5분마다 끊은 SSE(07:41, 07:46, 08:27, 08:32, 08:37 시작)가 게임 쪽에서는 모두 3600초를 채우고 "Truncated response body"로 끝났다. 그동안 게임 인스턴스는 `active` 1로 남았다. 고침(2026-12-01): `transports`에 `sse`가 있는 게임은 요청 타임아웃 상한이 **300초**다(`MAX_SSE_TIMEOUT_SECONDS`). 예전에 3600으로 신청한 게임도 배포할 때 300으로 내려 만든다. 웹소켓만 쓰는 게임은 3600 그대로다(웹소켓은 끊김이 바로 전해지고, 5분마다 다시 붙으면 edu-runner의 카운트다운이 다시 도는 등 화면에 티가 난다). 게임 저장소의 규칙과 예제·donut·eduworld `game.json`도 300으로 맞췄다.
  - **이미 배포된 SSE 게임 서비스는 한 번 손으로 고친다 [변경]**: 고침 전에 만든 서비스는 타임아웃 3600이 남아 있고, 그대로 두면 다음 갱신·재배포 때 템플릿이 달라 `RUNTIME_CONFIGURATION_MISMATCH`로 멈춘다. 서비스마다(검토 배포·설치 둘 다):
    ```powershell
    gcloud run services update <서비스 이름> --timeout=300 --region=us-central1 --project=<프로젝트 id>
    ```
    고친 뒤 `gcloud run services describe <서비스 이름> --region=us-central1 --project=<프로젝트 id> --format="value(spec.template.spec.timeoutSeconds)"`가 `300`인지 본다 **[읽기]**. 새로 설치·재배포하는 게임은 처음부터 300이라 이 일이 없다.
  - 게이트웨이 쪽 게임 경로 요청은 API 요청 기록에 남지 않는다(입장권이 주소에 있어서로 보임). 게임 서버 쪽 기록과 상태 확인 간격으로 판단한다.
- 발견 2: 학생 배움터의 "학급 게임 참여" 목록에서 서버형 게임을 누르면 "올바른 게임 세션 입장 경로가 아닙니다"가 나왔다(입장권을 주소 뒤에 붙여 넘겼다). QR 입장과 같은 방식으로 고쳤다(`학생용_프로그램/game-entry.js`). 배포 뒤 다시 확인한다.
- 방 닫기(05:43:13)는 남은 SSE가 3600초 제한으로 끊긴 직후(05:43:06)라 "몇 초 안에 끊기는지"를 확인하지 못했다. 상태 복원(0대 뒤 다시 입장)도 05:55까지 `idle` 1이 남아 확인하지 못했다. 둘 다 배포 뒤 다시 한다.
- 배포 뒤(같은 날, UTC): 학생 배움터 목록 입장이 됐다(발견 2 해결). 방을 새로 열면 예제 게임은 카운터를 0부터 시작한다(`run_id`가 바뀌면 새 방, 정해진 동작). 같은 방(열어 둔 채)에서 카운터를 3으로 올리고 모두 나간 뒤 인스턴스가 0대가 됐고(07:40, 마지막 요청 뒤 약 16분), 다시 입장하자 07:40:59에 새 인스턴스가 켜져 상태를 읽고(GET 200) 넣은 뒤(PUT 204) **카운터 3이 돌아왔다(상태 복원 통과)**.
- 방 닫기는 이번에도 확인하지 못했다. 닫은 시각(18:45:11)에 학생 화면이 이미 닫혀 있었다. 다음에 교사가 방을 열고 학생이 들어온 상태에서 다시 한다.

#### 2026-11-30 22:00 UTC 다시 확인 (API 00220-diz, 예제 게임 서비스 타임아웃 300초)
- 학생 입장: 인스턴스 0대에서 22:00:14에 새로 켜져 상태를 읽고(GET 200) 넣었다(PUT 204).
- **방 닫기: 통과.** 교사가 방을 닫자 학생 화면이 바로 끊겼다. 웹소켓이 22:01:11쯤 끊겼고(열린 지 53초), 상태 확인(10초마다)이 22:01:23에 멈췄다.
- **SSE 정리: 통과.** 22:00:18에 열린 SSE가 게임 쪽에서 301초 뒤(22:05:19) "Truncated response body"로 끝났다(전에는 3600초).
- **인스턴스 0대: 통과.** `active`가 22:07에 0이 됐고, `idle` 1이 22:20까지 남았다가 22:21에 0이 됐다(마지막 요청 뒤 약 16분. Cloud Run이 쉬는 인스턴스를 잠시 남겨 두는 시간이다).

#### 2026-12-01 예행 제출물 회수(5-6)
- 00:02 UTC 검토자 계정으로 예제 제출물의 "이 제출의 승인/배포 철회"를 했다(사유 적음). 확인 창은 페이지 안 창이라 브라우저 확장으로도 눌린다. 같은 목록의 에듀런 3D 제출물은 그대로 뒀다.
- 회수와 함께 예제 서비스 두 개(설치 쪽·검토 배포 쪽)가 정리 대기 목록(`serverGameServiceCleanup`)에 `revoked`로 적혔다(00:02:08, 막힘 없음). 회수 때의 훑기는 10분 전이라 지우지 않았고, 그 뒤 다른 요청이 없어 10분이 지나도 남아 있었다.
- **`server_game_cleanup.py`는 이 PC에서 실서버에 쓸 수 없었다**: `--status`도 `Settings.load`가 "Local execution requires a demo- project"로 거부한다(로컬 실행은 에뮬레이터 모드만 된다). 목록은 Firestore REST로 읽었다 **[읽기]**:
  ```powershell
  $t = gcloud auth print-access-token
  Invoke-RestMethod -Headers @{Authorization="Bearer $t"} "https://firestore.googleapis.com/v1/projects/<프로젝트 id>/databases/(default)/documents/serverGameServiceCleanup?pageSize=50"
  ```
- 00:16 UTC 두 서비스를 손으로 지웠다 **[변경]**(라벨 `thinkgrow-runtime=isolated-server-game`과 서비스 계정 `tg-game-runtime@…`을 먼저 확인했다. 정리 조건 5와 같다): `gcloud run services delete <서비스> --region=us-central1 --project=<프로젝트 id>`. 목록 문서는 다음 훑기 때 "서비스 없음(404)"으로 지워진다.

### 5-5. 정리 확인
**[확인]** 정리 대기 목록과 지금 지울 수 있는 것을 본다(`server-game-cleanup.md`).
```powershell
$env:GCLOUD_PROJECT = "<프로젝트 id>"
python -B scripts/server_game_cleanup.py --status
```
- **주의(2026-12-01)**: 이 PC에서 실제 프로젝트로 돌리면 `--status`부터 "Local execution requires a demo- project"로 거부된다. 그때는 5-4 아래 "예행 제출물 회수" 기록처럼 Firestore REST로 목록을 읽는다.
- 기대하는 결과: 예행으로 만든 서비스는 아직 설치가 살아 있으므로 대기 목록에 없다. 5-2의 "승인/배포 철회"를 하고 10분이 지난 뒤 다시 보면 그 서비스가 목록에 나타나고 "DELETE"(지울 수 있음)로 보인다.
- 지우려면 **[변경]** (조건을 통과한 서비스만 지운다. 되돌릴 수 없다. 서비스는 다시 설치하면 새로 만들어진다.)
  ```powershell
  python -B scripts/server_game_cleanup.py --sweep --project-confirm <프로젝트 id> --limit 20
  ```
  이 명령은 `THINKGROW_SERVER_GAMES_ENABLED`, `THINKGROW_SERVER_GAME_CONTROL_PLANE_ENABLED`, `THINKGROW_SERVER_GAME_OPERATOR_SA`가 이 PC의 환경에도 있어야 하고(코드가 같은 설정으로 Cloud 클라이언트를 만든다), 로그인한 계정이 운영 계정을 빌릴 수 있어야 한다(2-4절의 `serviceAccountTokenCreator`와 같은 권한). 서버는 설치·갱신·되돌리기·회수 요청이 끝날 때마다 스스로 목록을 한 번 훑으므로 보통은 이 명령이 필요 없다.
- **서비스 목록을 직접 보는 방법**은 8절에 있다(**확인 필요**).

### 5-6. 예행이 끝나면
예행용 제출물의 승인을 회수하고(5-2의 되돌리기) 10분 뒤 정리 대기 목록을 확인한다. 예행에서 나온 문제(연결 끊김, 상태 복원 실패, 느림)가 있으면 6절로 넘어가지 않고 개발 쪽에 알린다.

---

## 6. 게임별 전환 (donut → pico → alley8 → edu-runner-3d → eduworld-3d)

순서가 **donut → pico → alley8 → edu-runner-3d → eduworld-3d**인 이유: 쉬운 것부터이고, eduworld-3d는 4절(자료 버킷)이 끝나 있어야 하며, edu-runner-3d는 의존 모듈(`socket.io`)이 있어 빌드 경로를 가장 많이 쓴다. 한 게임을 끝까지 하고 다음 게임으로 간다. **한 게임씩** 한다.

### 6-1. 게임별로 확인할 신청 내용
게임 저장소 `server-games/<폴더>/game.json`의 값이다. 5-2에서 검토자가 검토 화면의 "이 게임이 신청한 것"과 대조한다(화면이 이상할 때만 zip 안 `manifest.json`을 직접 연다). `permissions.content_sharing`은 5종 모두 **없다**(S3·S4가 끝나야 생긴다. 7절).

| 게임 id(폴더) | 통신 | `identity`(실명) | `ui`(화면 권한) | `asset_packs` | `storage.persists_data` | `timeout_seconds` / `max_concurrency` |
|---|---|---|---|---|---|---|
| `tg-donut` | http, sse | display_name | 신청 없음 | 없음 | 참 | 300 / 80 |
| `tg-pico` | http, websocket | display_name | `downloads` | 없음(빈 목록) | 참 | 3600 / 80 |
| `tg-alley8` | http, websocket | display_name | `pointer_lock` | 없음(빈 목록) | 참 | 3600 / 80 |
| `tg-edu-runner-3d` | http, websocket | display_name | `fullscreen`, `downloads` | 없음(빈 목록) | 참 | 3600 / 80 |
| `tg-eduworld-3d` | http, sse | display_name | `downloads` | `eduworld-library` 버전 `1` | 참 | 300 / 80 |

- 표에 없는 `ui` 항목(예: `modals`, `fullscreen` 중 안 적힌 것)이 참이면 반려한다. `allow-same-origin`·`allow-top-navigation`·`allow-popups`는 어떤 경우에도 주어지지 않는다(V1).
- edu-runner-3d의 의존 모듈은 `socket.io` 하나이고 `package-lock.json`이 zip 루트에 있다(`resolved`는 모두 npm 레지스트리). 잠금 파일이 없거나 다른 주소가 있으면 접수 단계에서 걸린다.
- 게임 id가 엔진 id와 다르다: 엔진 id는 `donut`, 마켓 제품 id는 `tg-donut`이다. 엔진 길을 닫을 때(6-3의 5번)는 **엔진 id**(`donut`)를 쓴다.

### 6-2. 게임 하나를 옮기는 순서
1. **패키지**(게임 저장소): `npm run package:server -- server-games/tg-<이름>`. zip 해시를 적어 둔다. edu-runner-3d는 의존 모듈 잠금 파일이 들어 있다(도구가 `npm`을 부르지 않는다). eduworld-3d는 4절이 끝나 있어야 한다(`asset_packs.json`에 묶음이 있어야 승인된다).
2. **제출**(게시자 계정) → **검토·빌드·승인·배포**(검토자 계정). 5-2절과 같다. 신청 내용을 6-1의 표와 대조한다.
3. **설치**(교사 계정): 5-3절과 같다. 마켓에서 설치하고, 방을 열고, 실제 기기로 한 판 한다. 이 시점에서는 엔진 길이 아직 열려 있으므로 교사 화면에 같은 게임이 두 줄(엔진 줄, 마켓에서 설치한 줄)로 보일 수 있다. 마켓에서 설치한 쪽으로 연다.
4. **게임별로 꼭 눌러 볼 것**(아래 6-4).
5. **엔진 길 닫기**: 6-3.
6. **확인**: 기본 게임 목록에서 빠졌는지, 마켓에서 설치한 것으로 방이 열리는지(6-3의 끝).

### 6-3. 엔진 길 닫기 (되돌릴 수 있다)

닫기 **전에** 다음을 한다.
1. **교사에게 알린다.** 은퇴 뒤에는 게임 관제실의 기본 게임 목록과 마켓의 기본 게임 줄에서 빠지고, 마켓에서 서버형 제품을 설치해야 방을 열 수 있다(`builtin-products.md` "은퇴시키기 전에 확인할 것"). 새 방 열기와 입장권 발급은 409 `ENGINE_GAME_RETIRED`("이 게임은 마켓에서 설치해 쓰도록 바뀌었습니다…")로 막힌다.
2. 수업 중인 열린 방이 없는 시간에 한다.
3. **마켓 제품 `tg-<id>`가 승인·배포되어 있는지** 다시 본다(스크립트가 막아 주지 않는다).
4. **[확인] 엔진 저장본을 다시 본다.** 5종의 옛 엔진 저장본(교사가 만든 수업·맵·문제 세트 등)은 Cloud Storage `engines/` 아래에 있다. 2026-11-20 읽기에서 객체 6개, 5.9KB뿐이었고 옮길 것이 없다고 정했다(옛 엔진 저장 데이터 옮기기 V14는 하지 않는다). 그사이 교사가 만든 자료가 생기지 않았는지 개수와 날짜를 다시 본다.
   ```powershell
   gcloud storage ls -l "gs://schoolclassscorecheck-media/engines/**"
   ```
   - 이 버킷 이름은 배포 기본값(`<프로젝트 id>-media`, `scripts/firebase_runtime_config.py`)이다. API의 `THINKGROW_MEDIA_BUCKET`을 바꾼 적이 있으면 그 값을 쓴다(3-1절 "이미 있는 값").
   - **개수·크기가 늘었으면 엔진 길을 닫지 말고 멈춘다.** 새 자료가 생겼다는 뜻이다. 그 자료를 어떻게 할지 다시 정한다.
   - 알아 둘 것: 엔진 길을 닫으면 그 저장본은 게임에서 더 쓰이지 않는다. 지워지지는 않고, 보존 기간 삭제가 기준 시각이 지나면 지운다(V3d).

**[변경]** 엔진 길을 닫는다(0절의 환경 변수 세 개가 있어야 한다).
```powershell
python -B scripts/builtin_products.py --retire-engine <엔진 id> --project-confirm <프로젝트 id>
```
- `<엔진 id>`: `donut`, `pico`, `alley8`, `edu-runner-3d`, `eduworld-3d` 중 하나. 다른 값은 거부된다(종료 코드 2).
- 실행하면 "이 게임의 마켓 제품(`tg-<id>`)이 승인·배포되어 있는지 확인했습니까?" 경고가 나온다. 스크립트가 강제하지는 않는다.
- 이미 닫힌 게임이면 아무것도 쓰지 않고 그렇게 알려 준다.
- 기대하는 결과: `retired_engines`에 그 id가 더해진 JSON이 나온다. 요청마다 문서를 읽으므로 몇 초 안에 반영된다.
- **되돌리는 방법** **[변경]**
  ```powershell
  python -B scripts/builtin_products.py --restore-engine <엔진 id> --project-confirm <프로젝트 id>
  ```
  엔진 길이 바로 다시 열린다. 이 되돌리기는 V15(엔진을 API 이미지에서 빼는 일) **전까지** 가능하다. 마켓 제품을 내리려면 검토자 계정으로 승인을 회수한다(5-2절).

**[확인]** 닫은 뒤
```powershell
python -B scripts/builtin_products.py --status
```
- 그 게임이 "은퇴함(마켓에서 설치)"으로 나오는지 본다. 교사 계정으로 게임 관제실의 기본 게임 목록에서 그 게임이 빠졌는지, 마켓에서 설치한 게임으로 방이 열리는지 본다. 이미 열려 있던 엔진 방이 있으면 "방 닫기"만 남는다(`builtin-products.md`).

### 6-4. 게임별로 꼭 눌러 볼 것
계획 8장의 검수 기록에서 가져왔다. 자동 시험이 확인하지 못한 것을 사람이 눌러 본다.

**donut**
- PIN·이름 입력·QR 없이 한 학급이 한 화면으로 들어간다. 문제 세트는 학급 데이터이고 점수·진행은 한 판 데이터이다.
- 방을 다시 열었을 때(새 `run_id`) 문제 세트가 남아 있고 점수는 비워지는지.

**pico**
- 결과 CSV 내려받기(`ui.downloads`)가 학생 기기에서 되는지.
- 옮기면서 달라진 것: 편집기의 "수업 룸 전송"이 이제 실제로 서버에 올라간다. 늦게 들어온 학생은 진행 중인 단계로 바로 들어간다. 결과 CSV에는 참여했던 학생이 모두 나온다. 동명이인이 `actor_id`로 구분되는지.
- 원본에서 이어진 문제(알려진 것, 9절): 편집기로 만든 맵을 학생 게임이 읽지 않는다. 교사의 "문 열기"가 열어 두지 못한다.

**alley8**
- **포인터 잠금(`ui.pointer_lock`)**: 자동 시험이 확인하지 못했다. headless 브라우저는 잠금을 주지 않아서, 거부됐을 때 게임이 계속되는 것만 확인했다. **실제 브라우저에서 사람이 한 번 눌러 봐야 한다.** 학생 기기(Chromebook 포함)에서 3D 화면을 눌러 시점 조작이 되는지, Esc로 풀리는지.
- 3D 화면이 그려지는지. 정답이 X인 골목(기본 퀴즈 1번)을 통과할 수 있는지(옮긴 쪽에서 고친 부분. LAN 사본과 엔진 길에는 같은 문제가 남아 있다).
- 교사 화면의 "결과 다운로드(.txt)"는 뺐다. 화면 안의 순위·오답 막대로 본다는 것을 교사에게 알린다.

**edu-runner-3d**
- **전체 화면(`ui.fullscreen`)**과 **내려받기(`ui.downloads`)**가 샌드박스 안에서 되는지(학생 기기에서).
- 교사가 문제 세트를 만들고 → 게임 서버를 내렸다 올린 뒤(5-4의 2번과 같은 방법) → 문제 세트가 남아 있는지.
- Socket.IO가 학생 기기에서 붙는지(WebSocket이 막힌 학교 망이면 폴링으로 붙는지).
- 맵은 학급 안에서만 보인다(교사 사이 공유 없음). 문항은 맵당 60개, 학급당 맵 100개까지. 지난 수업 기록(원본의 `GameSession`)은 남지 않는다. 교사에게 알린다.

**eduworld-3d**
- **내려받기(`ui.downloads`)**가 되는지.
- **자료 받기**: 교사가 편집기에서 모델 종류를 펼칠 때 `pack.json`과 종류별 조각만 받는지, 학생은 수업에 쓰인 모델만 받는지. 모델이 못 받아졌을 때 충돌 크기의 상자로 그려졌다가 15초 뒤 다시 받는지.
- **두 번째 입장 때 다시 받지 않는지**: 학생 기기에서 같은 수업에 두 번 들어가 브라우저 개발자 도구의 네트워크 표에서 `storage.googleapis.com` 요청이 두 번째에는 없는지 본다. 이것이 계획 위험 1의 실제 확인이다(실제 Safari·Chromebook 포함).
- **31명 이상 학급이면 30명 제한**: 학급당 학생 30명까지이다. 31번째 학생은 `CLASS_FULL`로 들어오지 못한다(원본 그대로). 교사에게 알린다.
- 방을 다시 열면 명단이 비고 학생이 다시 들어오면 채워진다. 연습 모드는 게시된 수업이 있어야 한다.
- 실시간 스트림은 바뀐 것만 보낸다(V0 로컬 실측: 연결당 94KB/s → 2B/s 등). **실제 Cloud Run에서 다시 잰다**(계획 4-7절: 수업 한 번의 전송량이 비용의 가장 큰 부분이었다). 5절 예행 또는 이 게임의 첫 실수업에서 API의 전송량을 본다(**확인 필요**: 보는 화면).

### 6-5. 전환 기록

#### 2026-12-01 donut (끝남)
- **패키지**: `tg-donut-1.1.0.zip`, 파일 17개, zip sha256 `4ef1e07d05105e6a551a640942ba5c0f7dbaa058578c10394939128c44b80cbb`. 신청 내용은 6-1 표와 같다(http·sse, display_name, 데이터 보관 참, 300초 / 80 / 512Mi).
- **제출·검토·빌드·승인·배포**: 게시자 계정으로 마켓 공개 제출, 검토자 계정으로 빌드 승인 → Cloud Build `72bc8859…` 성공(02:32 UTC) → 최종 승인 → 배포(02:33~02:34 UTC). 배포 뒤 자동으로 마켓에 게시됐다. 검토 배포 서비스 `tg-game-tg-donut-73fbd5…`: 타임아웃 300, 동시 요청 80, 512Mi, 라벨 `isolated-server-game`.
- **설치**: 교사 계정으로 마켓 → 서버형 게임 → 도넛 마을 → 설치 후 배정(04:05 UTC). 설치 서비스 `tg-game-tg-donut-3fd802…`(타임아웃 300)가 새로 생겼다.
- **한 판**: 예행 학급에서 방을 열고 학생 한 명이 실제 기기로 4문항을 마쳤다(정답 8개, 오답 0). 설치 서비스 기록: 방 열기·진행 조작·답 저장 모두 200. 오류로 찍힌 것은 둘 다 정상 동작이다 — 처음 켜질 때 저장본을 불러오는 동안의 `GET /` 503 한 번(다음 요청부터 200), 끝난 문제에 다시 낸 답의 409 `wrong_question` 두 번.
- **6-4 donut 확인**
  - 한 학급이 PIN·이름·QR 없이 한 화면으로 들어온다: 통과.
  - 방을 다시 열면(방 닫기 → 게임 방 열기, 새 판) 점수는 비고(설정 화면부터, 참여 0명) 문제 세트는 남는다: 통과. 제목·제한 시간·4문항이 학급 저장본에서 다시 불러와졌다(저장본을 불러오면 프리셋 버튼이 하나도 선택되지 않는다. 기본값이면 "기후와 에너지"가 선택된다). **남은 것**: 이번 문제 세트는 기본 프리셋과 내용이 같았다. 교사가 고친 문제 세트로는 아직 보지 않았다.
- **6-3 닫기 전 확인**
  - `engines/**`: 11-20의 6개에서 **7개**(5,912바이트)로 늘었다. 새 1개는 `engines/donut/<예행 학급>/…json` 12바이트, 04:21 UTC, 내용 `{"rooms":{}}`. 오늘 예행 학급에서 엔진 donut 방을 열었을 때 생긴 빈 기록이라 옮길 것이 없다고 정하고 진행했다(사용자 승인).
  - 열린 엔진 donut 방: 예행 학급의 방 하나(02:36 UTC부터)를 "방 닫기"로 닫았다. 다른 학급에 열린 donut 방은 없었다.
- **엔진 길 닫기**: `builtin_products.py --retire-engine donut --project-confirm schoolclassscorecheck` → `{"previous": [], "new": ["donut"], "written": true}`. `--status`: donut "은퇴함(마켓에서 설치)", 나머지 4개는 엔진으로 실행 중.
- **닫은 뒤 확인**: 교사 계정 게임 관제실 기본 목록에서 "스마트 도넛 카운티"가 빠지고 "도넛 마을"(내 설치 게임)만 남았다. 도넛 마을 방은 열려 있다.
- **알게 된 것**
  - 학생 배움터 "학급 게임 참여" 목록은 방 코드를 브라우저 기본 입력창(`window.prompt`)으로 묻는다. Claude 앱 내장 브라우저처럼 이 창이 막힌 곳에서는 눌러도 아무 일이 없다(5-3 끝의 안내와 같다). 실제 기기에서는 QR·참여 링크로 들어갔다.
  - 게시자의 "내 게임 제출 내역"에서 배포된 서버형 제출이 "상태 확인 필요"로 보인다. `cloud/site/cloud-games.js`의 `statusText`가 `pending_build`·`building`·`built`·`deploying`·`deployed`를 모른다(화면 표시만의 문제).
  - 다른 학급에 10월부터 열린 채인 엔진 방이 있다(alley8 10-19, eduworld-3d 10-26 등). 그 게임을 닫기 전(6-3의 2번)에 먼저 닫는다.

#### 2026-12-01 pico (끝남, 확인 두 가지 남음)
- **패키지**: `tg-pico-1.0.0.zip`, 파일 19개, 255,325바이트, zip sha256 `c0e3fe364f7fe1bcd94b29064f38a0c23cdc41645cbbfc4d2cee173c2b9d8bbb`. 신청 내용은 6-1 표와 같다(http·websocket, display_name, `downloads`, 빈 `asset_packs`, 데이터 보관 참, 3600초 / 80 / 512Mi). 검토 화면의 "이 게임이 신청한 것"도 실명·내려받기·60분·학급 데이터 보관 네 가지였다.
- **제출·검토·빌드·승인·배포**: 게시자 계정으로 마켓 공개 제출(06:02 UTC) → 빌드 승인 → 빌드(06:05~06:07) → 최종 승인 → 배포·마켓 게시(06:08). 검토 배포 서비스 `tg-game-tg-pico-2850b8…`: 3600 / 80 / 512Mi, 라벨 `isolated-server-game`.
- **설치**: 교사 계정(크롬)으로 마켓 → 피코 → 설치 후 바로 배정(예행 학급). 설치 서비스 `tg-game-tg-pico-0615d5…`가 11:44 UTC에 준비됐다. 방을 열고 교사 화면이 "ONLINE(연결됨)"으로 떴다.
- **한 판**: 학생 한 명이 실제 기기로 들어가 1모둠으로 1단계를 02:21에 깼다. 설치 서비스 기록: 상태 읽기·저장 모두 성공. 오류는 처음 켜질 때의 `GET /` 503 한 번(donut과 같다).
- **6-4 pico 확인**
  - 결과 CSV 내려받기: 통과(교사 화면에서). "결과 CSV 다운로드" → 미리보기(1모둠 학생 1명, 1단계 02:21, 2~6모둠 비어 있음) → "파일로 저장"으로 `pico_class_report_2026-12-01.csv`(400바이트)가 내려받아졌다. 샌드박스의 `downloads` 권한이 동작한다. **학생 기기에서는 보지 않았다.**
  - 편집기의 "수업 룸 전송"(화면 이름 "서버로 전송"): 통과. "맵을 서버에 보관했어요", 서버 기록 `POST /api/maps` 201.
  - 결과 CSV에 참여 학생이 나온다: 이번 판의 한 명이 나왔다.
  - **확인하지 못함**: 늦게 들어온 학생이 진행 중인 단계로 바로 들어가는지, 동명이인이 `actor_id`로 구분되는지(이름이 같은 학생 두 명이 필요하다). 마켓 피코로 다음 실수업이나 예행에서 본다.
- **6-3 닫기 전 확인**: `engines/**`는 donut 때와 같은 7개, 5,912바이트(pico 자료 없음). 열린 pico 엔진 방 없음.
- **엔진 길 닫기**: `--retire-engine pico` → `{"previous": ["donut"], "new": ["donut", "pico"], "written": true}`. `--status`: donut·pico "은퇴함(마켓에서 설치)", alley8·edu-runner-3d·eduworld-3d는 엔진으로 실행 중.
- **닫은 뒤 확인**: 교사 계정 게임 관제실 목록에서 "에듀 파크 (2D 협동 액션)"(pico 엔진)이 빠지고 "피코"(내 설치 게임, 열린 방)만 남았다.

#### 2026-12-01 alley8 (끝남, 학생 확인 남음)
- 이번부터 계정을 바꿨다: **크롬 = 게시자 계정**(Claude in Chrome의 파일 넣기로 ZIP을 직접 넣는다), **Claude 앱 내장 브라우저 = 검토자 계정**(검토·빌드·승인·배포, 그리고 같은 계정으로 예행 학급에 설치). 제출 화면의 확인 두 개는 사용자가 Claude에게 맡겼다.
- **패키지**: `tg-alley8-1.4.0.zip`, 파일 27개, 246,093바이트, zip sha256 `c5d2848541a301f92ec291fcfc477cd731d6a42b77ed00897590324b5fb54272`. **6-1 표와 다른 점**: `max_concurrency`가 **250**이다(표는 80). 게임 저장소 `50b0fca`(11-22, 1.4.0) 때부터 그 값이고 규칙 상한(250) 안이라 그대로 승인했다. 나머지(http·websocket, display_name, `pointer_lock`만 참, 빈 `asset_packs`, 데이터 보관, 3600초, 512Mi)는 표와 같다.
- **제출·검토·빌드·승인·배포**: 제출(12:0x UTC) → 빌드 승인 → 빌드(12:10~12:12) → 최종 승인 → 배포·마켓 게시(12:14). 검토 배포 서비스 `tg-game-tg-alley8-c0bd43…`: 3600 / 250 / 512Mi, 라벨 `isolated-server-game`.
- **설치**: 내장 브라우저(검토자=교사 계정) 마켓 → 8번 골목 → 설치 후 바로 배정(예행 학급). 설치 서비스 `tg-game-tg-alley8-a90097…`가 12:15 UTC에 준비됐다.
- **발견**: 설치 직후(12:16) 교사 화면이 Cloud Run의 403 "Forbidden"으로 막혔다. 서비스 기록 "The IAM principal lacks run.routes.invoke". 실행 권한(`roles/run.invoker` → API 서비스 계정)은 pico 설치 서비스와 같게 들어가 있었고, 1~2분 뒤 다시 여니 정상으로 떴다. **서비스를 만든 직후 권한이 퍼지는 동안의 일시적 거부**로 본다. 교사에게 "설치 직후 1~2분 기다렸다 연다"고 안내할 일이거나, 설치 완료 표시를 권한이 퍼진 뒤로 미루는 개선 거리다(donut·pico 때는 사람이 여는 데 시간이 걸려 드러나지 않았다).
- **교사 화면**: 다시 열어 "서버 연결됨", "우리 반 8번 골목", "퀴즈 편집 및 배포", 문제 순서 섞기 설정이 보였다.
- **확인하지 못함(학생 기기 필요)**: 실제 기기 한 판, **포인터 잠금(6-4: 사람이 눌러 봐야 한다)**, 3D 화면이 그려지는지, 정답이 X인 골목 통과. 마켓 8번 골목으로 다음 예행이나 첫 실수업에서 본다. 교사 화면의 "결과 다운로드(.txt)"가 빠졌다는 안내(6-4)도 교사에게 할 일로 남는다.
- **6-3 닫기 전 확인**: `engines/**` 7개 그대로(alley8 것 2개는 10-24의 옛 저장본, 11-20에 옮기지 않기로 한 것). 다른 학급에 10-19부터 열린 채인 엔진 alley8 방이 하나 있다(마지막 변경 10-24, 수업 중 아님). 닫지 않고 은퇴시켰으므로 그 방은 "방 닫기"만 남는다.
- **엔진 길 닫기**: `--retire-engine alley8` → `{"previous": ["donut", "pico"], "new": ["donut", "pico", "alley8"], "written": true}`. `--status`: alley8·donut·pico 은퇴, edu-runner-3d·eduworld-3d는 엔진으로 실행 중. 교사 목록에서 "8번 골목 (3D 루프 퍼즐)"이 빠지고 "8번 골목"(열린 방)만 남았다.

#### 2026-12-01 edu-runner-3d (끝남, 학생 확인 남음, 나눔 켜짐)
- **새 버전 1.1.1**: 11-28에 낸 1.1.0은 그 뒤 바뀐 server-kit보다 옛 코드로 만든 것이고 이미 회수했다. 같은 버전으로는 다시 낼 수 없어 게임 저장소 브랜치 `task/EDU-RUNNER-111`(`b2898ea`)에서 버전만 1.1.1로 올렸다(`game.json`·`package.json`·`package-lock.json`). `tests/server/edu-runner.test.js` 4 통과·18 건너뜀·0 실패. **이 브랜치는 게임 저장소 main에 아직 합치지 않았다.**
- **패키지**: `tg-edu-runner-3d-1.1.1.zip`, 파일 25개, 395,457바이트, zip sha256 `93bcf6684a654dec7b5762791fe0c8233d8bf451141f5a499a18ea7327ce1425`. 6-1 표와 같다(http·websocket, display_name, fullscreen·downloads, 빈 `asset_packs`, 데이터 보관, 3600초, 80, 512Mi). 여기에 **`content_sharing: ["question_set"]`**이 들어 있다.
- **나눔**: 사용자가 "나눔 켜고 올려"로 정했다. 게시자 계정 제출이라 승인이 통과했고, 이 승인으로 에듀런의 문제 세트 나눔이 실제로 켜졌다. 7절의 "나눔 신고 검토 화면 확인 필요"는 그대로 남는다.
- **제출·검토·빌드·승인·배포**: 크롬(게시자)에서 제출(12:22 UTC) → 빌드 승인 → 빌드(12:25~12:27) → 최종 승인 → 배포·마켓 게시(12:32, `marketplace_shared` 참). 검토 배포 서비스 `tg-game-tg-edu-runner-3d-679c3b…`: 3600 / 80 / 512Mi, 최대 인스턴스 1.
- **설치**: 내장 브라우저(검토자=교사) 마켓 → "에듀런 3D · 선생님 공유" → 설치 후 바로 배정(예행 학급). 마켓 검색에 "생각쑥쑥 기본 제공" 에듀런 3D(엔진 판)도 같이 나오니 **"선생님 공유" 쪽**을 고른다. 설치 서비스 `tg-game-tg-edu-runner-3d-b613ea…`(12:34 UTC).
- **교사 화면**: 설치 2분쯤 뒤 관제실의 13번째 "에듀런 3D"(실행 방식 "서버형(격리 실행)")로 방을 열고 교사용 화면을 열었다. 403 없이 바로 떴다. "내 퀴즈 보관함"(예시 문항 세트), "퀴즈 만들기", "나눔", "내 나눔" 탭이 보였고, "나눔" 탭에서 "선생님들의 맵 나눔" 검색 화면(학년·교과 거르기)이 열렸다.
- **확인하지 못함(학생 기기 필요)**: 6-4의 전체 화면·결과 내려받기, Socket.IO 연결과 한 판, 서버를 다시 띄운 뒤에도 문제 세트가 남는지. 다른 교사 계정으로 나눔 올리기·가져오기도 하지 않았다.
- **6-3 닫기 전 확인**: `engines/**` 7개 5,912바이트 그대로. 열린 방 중 엔진 edu-runner-3d 방은 없었다.
- **엔진 길 닫기**: `--retire-engine edu-runner-3d` → `{"previous": ["donut", "pico", "alley8"], "new": ["donut", "pico", "alley8", "edu-runner-3d"], "written": true}`. `--status`: eduworld-3d만 엔진으로 실행 중.

#### 2026-12-01 eduworld-3d (끝남, 학생 확인 남음, 나눔 켜짐) — 6절 전환 모두 끝
- **패키지**: 게임 저장소 main(`88ea147`)의 `tg-eduworld-3d` 1.0.0을 그대로 묶었다. `tg-eduworld-3d-1.0.0.zip`, 파일 49개, 1,097,326바이트, zip sha256 `811ee8812cc74e17d547c4108b9ab1e0d41ff75552870565c91f2a0f9b6d388c`. 6-1 표와 다른 점: `max_concurrency` **160**(표는 80, 규칙 상한 안). 나머지(http·sse, display_name, downloads, `asset_packs` `eduworld-library@1`, 데이터 보관, 300초, 512Mi)는 표와 같다. 여기에 **`content_sharing: ["lesson"]`**이 들어 있다.
- **자료 묶음 승인**: 4절이 끝나 있어(`cloud/asset_packs.json`에 `eduworld-library` 버전 1, 버킷 asia-northeast3) 검토 화면에 "자료 묶음을 받습니다: eduworld-library@1"로 나왔고 승인이 통과했다.
- **나눔**: 에듀런과 같이 사용자가 "나눔 켜고 올려"로 정했고, 게시자 제출이라 승인이 통과했다. 이 승인으로 에듀월드의 수업 나눔이 실제로 켜졌다.
- **제출·검토·빌드·승인·배포**: 크롬(게시자)에서 제출(12:32 UTC) → 빌드 승인 → 빌드(12:36~12:38) → 최종 승인 → 배포·마켓 게시(12:39, `marketplace_shared` 참). 검토 배포 서비스 `tg-game-tg-eduworld-3d-58a4e9…`: 300 / 160 / 512Mi, 최대 인스턴스 1.
- **설치**: 마켓 → "EduWorld 3D 학급 수업 · 선생님 공유" → 설치 후 바로 배정(예행 학급). 설치 서비스 `tg-game-tg-eduworld-3d-bf91cf…`.
- **교사 화면**: 관제실 "EduWorld 3D 학급 수업"(서버형(격리 실행))으로 방을 열고 교사용 화면을 열었다. "나만의 수업 지도"(수업 만들기: 지도 바탕·꾸미기·수업 장소·관찰 과정), "수업 운영", "나눔"("선생님들의 수업 나눔" 검색), "내 나눔"이 보였다. 서비스 기록에서 첫 `GET /`가 콜드 스타트 중 **503** 한 번, 곧바로 다시 불러 200으로 떴다(화면에는 드러나지 않음). 에듀런 첫 열기도 같은 503이 한 번 있었다.
- **확인하지 못함(학생 기기 필요)**: 6-4의 SSE 연결과 학생 이동, 자료 묶음의 3D 모델이 실제로 버킷에서 내려오는지(교사 화면의 3D 미리보기를 열지 않았다), 결과 내려받기, API 전송량 재기(8-2), 31번째 학생 `CLASS_FULL`. 다른 교사 계정으로 나눔 올리기·가져오기도 하지 않았다.
- **6-3 닫기 전 확인**: `engines/**` 7개 5,912바이트 그대로. 다른 학급에 10-26부터 열린 채인 엔진 eduworld-3d 방이 하나 있다(수업 중 아님). alley8과 같이 닫지 않고 은퇴시켰으므로 그 방은 "방 닫기"만 남는다.
- **엔진 길 닫기**: `--retire-engine eduworld-3d` → `{"previous": ["donut", "pico", "alley8", "edu-runner-3d"], "new": [… , "eduworld-3d"], "written": true}`. `--status`에서 엔진 5종 모두 "은퇴함(마켓에서 설치)". 예행 학급의 교사 목록에서 엔진 판 "에듀런 3D"·"EduWorld 3D"가 빠지고 마켓 판 5종이 열린 방으로 맨 앞에 선다.
- **남은 일(6절 전체)**: 다섯 게임 모두 학생 기기 확인(6-4), 엔진 방 2개(alley8·eduworld-3d, 다른 학급) 닫기 안내, 관제실 제출 목록의 "상태 확인 필요" 표시(`cloud/site/cloud-games.js` `statusText`에 서버형 상태 이름이 없다), 학생 "학급 게임 참여"가 내장 브라우저에서 `window.prompt`로 막히는 것(`학생용_프로그램/game-entry.js`), 설치 직후 403(alley8)과 첫 열기 503(콜드 스타트) 안내.

---

## 7. 나눔 켜기

교사끼리 에듀런의 맵·문제 세트와 에듀월드의 수업·맵을 나누는 기능이다(계획 9장).

- 이미 된 것: 앱 API와 저장(S1, `cloud/game_content_shares.py`), 관문 연결(S2: 게임 화면의 `ThinkgrowGame.library`, manifest `permissions.content_sharing`, 관문 경로 `/__thinkgrow_library`).
- **게임 쪽은 아직이다.** 5종의 `game.json`에 `permissions.content_sharing`이 없다. 에듀런 화면(S3)과 에듀월드 화면(S4)이 끝나 게임 저장소에 반영된 뒤 그 새 zip을 6절과 같은 순서로 올려야 나눔이 나타난다. 그 전에는 켤 것이 없다.
- 켜지는 조건: 게임의 manifest에 `content_sharing`이 들어 있고, **게시자 계정이 낸 제출물로 승인**된 경우. 다른 교사가 낸 게임이 신청하면 승인에서 409로 거부된다. 실행할 때는 방 snapshot의 값과 지금의 승인 기록이 모두 그 종류를 허용할 때만, 그리고 **교사 세션일 때만** `ThinkgrowGame.library`가 생긴다. 학생에게는 없다.
- 한도(S1): 교사당 200개, 하루 올리기 50개, 상세 하루 500번, 본문 1MB까지. 세션당 1분에 60번(S2).
- 알아 둘 것: 남의 학급 방에 들어온 공동 담당 교사는 본인이 그 게임을 설치하지 않았으면 나눔을 쓸 수 없다(`GAME_NOT_INSTALLED`).
- 마켓의 검색에는 공개 정보만 나온다. 가져오는 것은 게임 안에서 한다.
- **신고 검토 화면**: 게임 관제실 "공유·관리" 탭 → "공유 게임 신고 검토"(검토자만 보인다)에 **정적 게임·서버형 게임 공유**의 신고가 나온다(`cloud/site/cloud-games.html`, `cloud-games.js`의 `renderShareReports`, 처분 "문제없음으로 검토 완료"·"게시 중단으로 처리"). **게임 자료 나눔**(`gameContentShareReports`)의 신고를 검토하는 화면이 이 저장소에서 같은 화면인지는 확인하지 못했다. 나눔 신고 검토 화면은 계획의 카드 S5의 일이다. **확인 필요**. 그 전에는 나눔을 켜지 않는 것이 안전하다.
- 보존 기간 삭제 미리보기를 부르는 화면은 저장소에 없다(V3d 기록). 응답에 개수는 나오지만 보여 줄 화면이 없다.

---

## 8. 운영 중 점검

### 8-1. 옛 서비스와 남은 서비스 찾기
- 설치를 새 버전으로 바꾸거나 지우거나 승인을 회수하면, 쓰이지 않게 된 Cloud Run 서비스가 대기 목록에 적히고 조건을 통과한 것만 지워진다(`server-game-cleanup.md`). **[확인]**
  ```powershell
  python -B scripts/server_game_cleanup.py --status
  ```
  표의 `BLOCKED …`(사람이 봐야 한다)와 `last error`가 있는 줄을 본다. 5번 실패한 항목은 더 시도하지 않는다.
- **설치 기록 없이 남은 서비스**: 서비스를 만들다 실패하면 설치 문서 없이 서비스가 남을 수 있다. 그 서비스는 대기 목록에도 없어서 자동으로 정리되지 않는다(V4b가 남긴 것). 찾는 법
  1. 서비스 목록에서 라벨 `thinkgrow-runtime=isolated-server-game`인 서비스를 본다. 이름은 `tg-game-`로 시작한다. **확인 필요**: 이 목록을 뽑는 gcloud 옵션(`gcloud run services list …`는 이 저장소에서 쓰인 적이 없다). Cloud Run 콘솔의 서비스 목록에서 이름 앞부분과 라벨로 걸러도 된다.
  2. 그 이름을 `server_game_cleanup.py --status`의 목록과 설치 기록과 맞춰 본다. 설치가 가리키지 않고 대기 목록에도 없는 서비스가 주인 없는 서비스다.
  3. 주인 없는 서비스는 서비스 이름·라벨·서비스 계정(`tg-game-runtime@<프로젝트 id>`)을 확인한 뒤 사람이 지운다. **[변경]** 지우는 명령은 **확인 필요**(`gcloud run services delete`가 일반적인 모양이나 이 저장소에서 쓰인 적이 없다). 이름이 `tg-game-`로 시작하지 않거나 라벨이 없는 서비스는 **절대 지우지 않는다**(`think-grow-api` 등 다른 서비스와 섞이지 않게).
- **한도**: Cloud Run 서비스는 리전당 1,000개다. 교사 200명이 5종을 모두 설치하면 1,000개다. 그 전에 한도 상향을 신청하거나 구조를 다시 본다(계획 위험 4). 서비스 개수를 정기적으로 센다.
- **서브넷**: 전용 서브넷이 /26이라 게임 서버가 동시에 30대쯤까지만 뜬다(계획 위험 3). 시범 운영에는 충분하다. 늘릴 때 서브넷을 넓힌다(운영자가 직접). 동시에 켜진 게임 서버 수를 수업이 몰리는 날에 본다.

### 8-2. 비용을 볼 곳
단가는 계획 4-7절 작성자의 기억이다. 올리기 전에 가격표로 다시 확인한다(**확인 필요**).
- **게임 서버(쓸 때만)**: 인스턴스 1대(CPU 1, 512Mi)가 켜져 있는 동안 초당 약 0.000025달러, 40분 수업 한 번에 약 0.06달러. 쓰지 않으면 0. 빌드는 전용 풀 분당 0.003달러이고 게임 하나에 몇 분.
- **자료 버킷 전송**: gzip 뒤 전체 약 0.27GB 저장(월 0.01달러 이하). 학급 100개·월 4차시 기준 월 약 1~24달러(캐시가 잘 되면 약 1.3달러, 안 되면 약 5달러, 모두 가장 큰 맵이면 약 24달러). 프로젝트 예산 알림으로 본다(`eduworld-asset-pack.md` 5절).
- **API 전송**: 게임 연결이 모두 API를 거친다. EduWorld의 실시간 스트림이 가장 컸다(엔진 길 기준 수업 한 번에 4~7GB, 약 0.5~0.8달러). V11이 약 1/40로 줄였다는 것은 로컬 실측이고, 실제 값은 6-4의 eduworld-3d 확인에서 다시 잰다.

### 8-3. 백업·복원·보존 기간 삭제와 게임 저장본
- **백업(V3b)**: 서버형 게임 저장본(`serverGameStates` 문서와 `server-game-states/` 객체)이 백업에 들어간다(엔진 저장본과 같은 방식). 저장할 때 직전 본문은 10분간 남겨 둔다(수업 중 백업이 실패하지 않게).
- **운영 복원(V3c)**: "빠진 것 채우기" 복원이 **운영 데이터에 그 포인터 문서가 없을 때만** 문서와 본문을 되살린다. 있는 문서는 덮어쓰지 않는다. 그 학급과 설치가 지금도 그 교사의 것일 때만 되살린다. 지워진 설치의 저장본도 되살아날 수 있다(설치가 지금 있는지는 보지 않는다).
- **보존 기간 삭제(V3d)**: 학급의 보존 기간이 지나 삭제될 때 기준 시각보다 오래된 게임 저장본(서버형·엔진)의 객체와 문서도 지운다. 저장본은 학급 단위라서 오래 손대지 않은 학급의 수업·맵도 기준 시각이 지나면 함께 지워진다. 보호 백업에는 게임 저장본의 id와 접두만 들어가고 본문은 들어가지 않는다.

---

## 9. 알려진 한계

계획 8장 진행 기록과 검수 기록에서 모았다.

- **되돌리기와 옛 서비스**: 되돌리기로 돌아갈 옛 버전의 서비스가 이미 정리됐으면(10분 뒤) 설치 문서가 없는 서비스를 가리킨다. 그 버전을 **다시 설치**하면 서비스를 새로 만든다.
- **주인 없는 서비스**: 서비스를 만들다 실패하면 설치 문서 없이 서비스가 남는데 대기 목록에 없어 정리되지 않는다. 8-1의 점검이 필요하다.
- **저장 직전 변경 손실**: 인스턴스가 갑자기 죽으면 마지막 저장 뒤의 변경(쓰기 직후는 1초, 연결만 있으면 최대 10초)을 잃는다. WebSocket으로 붙는 게임(alley8·pico·에듀런)은 쓰기 요청이 없어서 저장이 10초 주기로만 일어난다.
- **상태가 학급별**: 여러 학급을 맡는 교사는 문제 세트·수업을 학급마다 따로 갖는다(지금 엔진 길도 같다). 방을 다시 열면 한 판 데이터만 비워지고 학급 데이터는 이어진다.
- **eduworld-3d 학급당 30명**: 31번째 학생은 들어오지 못한다(`CLASS_FULL`). 방을 다시 열면 명단이 비고 학생이 다시 들어오면 채워진다. 연습 모드는 게시된 수업이 필요하다.
- **원본 게임의 문제(옮긴 쪽 사정)**
  - alley8: 원본에서는 정답이 X인 골목을 통과할 수 없는 문제가 있다. `tg-alley8`은 뒤쪽 셔터를 열어 둬서 고쳤다. **LAN 사본과 엔진 길에는 같은 문제가 그대로 있다.** 학생에게 보이는 동작이 엔진 길과 마켓 판에서 다르다.
  - pico: 편집기로 만든 맵을 학생 게임이 읽지 않는다(올린 맵은 저장만 된다). 교사의 "문 열기"가 열어 두지 못한다(10프레임쯤 뒤에 다시 닫힌다). 둘 다 원본의 문제이고 고치지 않았다.
- **API 동시 요청**: 한 교사의 서비스는 동시 250까지이지만, API가 80이면 한두 학급에서 막힌다(3-4절). 한 교사가 여러 학급을 동시에 열면 같은 서비스가 합쳐서 받는다.
- **입장할 때마다 게임 파일을 다시 받는다**(약 1MB, 주소에 세션 값이 있어 캐시가 안 된다. 계획 위험 7).
- **게임 쪽 한계**: alley8·pico·edu-runner-3d 화면은 끊기면 스스로 다시 붙는다(1·2·4·8초). 게임 서버로 가는 요청이 5분 동안 데이터가 없으면 관문이 끊으므로, SSE는 15초쯤마다 주석 줄(`: beat`)을 보낸다.
- **방화벽 확인은 사람이 한다**: `THINKGROW_SERVER_GAME_NETWORK_ISOLATION_VERIFIED`는 코드가 방화벽을 확인하는 값이 아니다.
- **옛 엔진 저장 데이터는 옮기지 않는다**: 2026-11-20에 `engines/`는 객체 6개 5.9KB뿐이었다. 6-3의 4번에서 엔진 길을 닫기 전에 다시 본다.
- **화면의 반성 과제 배정 목록**(`COURSE_GAME_OPTIONS`)에 엔진 4종 id가 박혀 있다(V16에서 정리).

---

## 10. 확인하지 못한 것

아래는 이 저장소의 코드·문서에서 확인하지 못해 "확인 필요"로 남긴 것이다. 실행 전에 직접 확인한다.

**gcloud·firebase·docker 명령의 모양**
1. `firebase deploy --only firestore:rules|firestore:indexes …`의 이번 배포용 설정 파일(옛 문서 `ANTIGRAVITY_FINAL_HANDOFF.md`의 `--config cloud/firebase.json` 모양인지, 준비본의 `firebase.data-rules.json`인지). 색인을 지우는 명령. 색인 완료를 보는 콘솔 화면 이름. (1절)
2. Docker 인증 명령(`gcloud auth configure-docker …`), 미러 캐시 이미지를 지우는 명령. (2-2)
3. IAM 권한을 되돌리는 `gcloud iam service-accounts remove-iam-policy-binding`의 옵션. (2-4)
4. 운영 계정(`tg-server-game-ops`)이 Cloud Build 빌드·Cloud Run 서비스·IAM 정책·서비스 계정 대리를 하는 데 필요한 **역할 이름**, 그리고 프로젝트 수준 권한이 `think-grow-api`에 미치는 영향을 좁히는 방법. Cloud Run 서비스 에이전트가 전용 서브넷을 쓰는 데 필요한 역할. (2-4)
5. VPC·서브넷·방화벽을 읽는 명령(`gcloud compute …`). 이 자원을 만드는 스크립트는 저장소에 없다. (2-1)
6. 합성 빌드: 합성 패키지를 만드는 법, 외부 통신 차단·토큰 비노출·이미지 레이어를 확인하는 구체적인 화면·명령. 게임 서버의 외부 통신이 실제로 막히는지 확인하는 합성 게임. (2-5)
7. Cloud Run 서비스 설정(이미지·환경 변수·동시 요청)을 읽는 `gcloud run services describe …`, 서비스 목록을 라벨로 뽑는 옵션, 동시 요청을 바꾸는 옵션(`--concurrency` 등), `--update-env-vars`에서 JSON 값(쉼표 포함)을 넣는 문법. (3-2, 3-4, 4, 8-1)
8. Secret Manager에 비밀값을 만드는 명령. (3-2)
9. 요청 로그 제외 필터를 만드는 명령 또는 화면. (3-3)
10. 주인 없는 Cloud Run 서비스를 지우는 명령. (8-1)

**동작과 값**
11. API 동시 요청 250(CPU 1, 메모리 2Gi)이 실제 Cloud Run에서 충분한지, 응답이 느려지지 않는지. V0는 로컬 측정이다. (3-4)
12. 인스턴스가 0대로 내려가기까지 걸리는 시간, 인스턴스 수와 API 전송량을 보는 Cloud Run 콘솔 화면 이름. (5-4, 6-4)
13. 실제 Safari·Chromebook에서 실제 `storage.googleapis.com` 주소로 두 번째 방문이 캐시에서 읽히는지. (4, 6-4)
14. 자료 나눔의 신고(`gameContentShareReports`)를 검토하는 화면이 있는지(S5 예정). (7)
15. 단가: 계획 4-7절의 단가는 작성자의 기억이다. 가격표 확인 필요. (8-2)
16. `eduworld-asset-pack.md`가 이미 "확인 필요"로 남긴 것(공개 접근 방지 조직 정책, 와일드카드 업로드, 예산 알림 명령, `gcloud storage ls` 출력 형식)도 그대로 남아 있다.
17. 엔진 저장본 확인(6-3)의 버킷 이름: 배포 기본값 `<프로젝트 id>-media`가 실서버의 `THINKGROW_MEDIA_BUCKET`과 같은지.
