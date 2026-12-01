# EduWorld 자료 묶음 만들기·올리기 (GAME-V12)

관련: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 4장, 카드 `docs/game-modules/tasks/GAME-V12.md`.

`scripts/eduworld_asset_pack.py`는 파일을 만들고(`build`), 비교하고(`plan`), 확인(`verify`)만 한다. **버킷을 만들거나 올리는 일은 도구가 하지 않는다. 아래 2·3번은 사용자가 직접 한다.** 도구는 표준 라이브러리만 쓴다(`pip install` 필요 없음).

값 자리 표시: `<버킷>` = 새로 만들 자료 버킷 이름(전 세계에서 유일해야 한다), `<앱 주소>` = 학급 앱 주소(CORS에 허용할 주소), `<API 주소>` = API 주소.

## 0. 지켜야 할 규칙
- **자료를 지우지 않는다.** 한 번 올린 `blobs/**`는 옛 맵이 가리킬 수 있어서 지우거나 덮어쓰지 않는다. 못 쓰게 된 자료는 나중에 목록 원본에 `deprecated` 열을 만들어 "숨긴다"(이번 도구에는 아직 없다).
- 새 버전은 이전 버전의 `assetId`와 `files` 경로를 모두 포함해야 한다(`build --previous`가 검사한다).
- 올리는 것은 `.glb`와 `.json`뿐이다. `.png` 미리보기와 그 밖의 파일은 올리지 않는다.
- 한도(도구가 검사, 넘으면 실패): 파일 하나 20MB(압축 전), 묶음 전체 5GB(압축 전).
- 자료를 만들고 올리는 것은 운영자뿐이다. 교사 업로드 기능은 없다.

## 1. build 돌리기
```
# 저장소 루트(작업 폴더)에서. 원본 자료 폴더는 읽기만 한다.
python scripts/eduworld_asset_pack.py build ^
  --assets D:\ThinkGrow-Work\thinkgrow-school-apply\experiments\eduworld-3d-prototype\assets ^
  --out    D:\eduworld-pack\out ^
  --version 1 ^
  --game-out D:\eduworld-pack\game
```
(PowerShell이면 줄 끝의 `^` 대신 백틱을 쓰거나 한 줄로 쓴다.) 한글 출력이 깨지면 `PYTHONIOENCODING=utf-8`.

- `--out`은 비어 있어야 한다. 다시 만들 때는 `--force`(그 폴더에 `upload-manifest.json`이 있을 때만 지운다). `--out`은 `--assets` 안에 둘 수 없다.
- 이전 버전이 있으면 `--previous <이전 build 출력 폴더>`를 준다(6번).
- 같은 입력이면 출력이 바이트까지 같다(gzip 6단계, `mtime=0`, 시각·환경 값 없음).

### 실제 측정값 (2026-11-20, 버전 `1`, 이 컴퓨터)
| 항목 | 값 |
|---|---|
| 걸린 시간 | 약 504초(8분 24초). 원본이 D: 드라이브라 읽기가 느리다 |
| GLB 파일 | 6,070개 = 목록 6,031개 + 목록에 없는 `files` 39개 |
| 고유 조각 | 6,059개(내용이 같아서 합쳐진 것 11개) |
| 압축 전 | 1,974,060,792 B (1,882.61 MiB) — 5GB 한도의 약 37% |
| 압축 후 | 289,438,138 B (276.03 MiB), 원본의 14.7% (V0 추정 약 270MB와 맞는다) |
| 출력 폴더 전체 | 291,582,961 B (약 278 MiB), 파일 6,074개(올릴 파일 6,073 + `upload-manifest.json`) |
| `pack.json` | 8,494 B, 압축 안 함 |
| `upload-manifest.json` | 약 1.5MB(버킷에 올리지 않는다) |
| `--game-out` | `asset-catalog.json` 3,697,485 B(전체 목록 한 파일), `asset-pack.json` 5,870 B |

목록 조각은 편집기(`map-editor.js`)가 "모델 종류" 선택 상자를 만들 때 쓰는 `libraryGroup` 열로 나눴다(13개. 계획과 같다).
| 종류 | 개수 | 압축 전 | 압축 후 |
|---|---|---|---|
| 거리 시설물 | 156 | 86,758 B | 16,075 B |
| 건물 | 1,971 | 1,141,649 B | 215,197 B |
| 계절 보상 소품 | 24 | 14,159 B | 2,827 B |
| 교육용 소품 | 203 | 116,559 B | 20,285 B |
| 길 모듈 | 24 | 12,379 B | 2,682 B |
| 동물 | 172 | 98,021 B | 18,533 B |
| 실내 가구·소품 | 752 | 461,747 B | 68,450 B |
| 이동 수단 | 312 | 191,938 B | 28,458 B |
| 인물 | 276 | 168,377 B | 27,429 B |
| 임무 소품 | 24 | 13,278 B | 2,825 B |
| 자연물 | 2,068 | 1,369,816 B | 216,592 B |
| 지형 요소 | 25 | 13,571 B | 2,894 B |
| 테마 소품 | 24 | 13,113 B | 2,716 B |

출력 구조(`<out>`):
```
blobs/<해시 앞 2자>/<sha256>.glb      gzip 6단계. 해시는 압축 전 내용 기준
blobs/<해시 앞 2자>/<sha256>.json     목록 조각(gzip)
packs/eduworld-library/<버전>/pack.json   압축 안 함
upload-manifest.json                  올릴 파일마다 경로·Content-Type·Content-Encoding·Cache-Control (올리지 않는다)
```
`--game-out`의 두 파일은 게임 저장소 `server-games/tg-eduworld-3d/`에 복사해 넣는다(V11 이후 작업).

## 2. 버킷 만들기 (사용자가 직접)
정해 둔 값: 프로젝트 `schoolclassscorecheck`, 지역 서울 `asia-northeast3`, 균일 접근 제어, `allUsers`에 객체 읽기만(`roles/storage.legacyObjectReader`), 목록 보기는 주지 않는다, CORS는 앱 주소와 API 주소의 GET만.

```
gcloud storage buckets create gs://<버킷> --project=schoolclassscorecheck --location=asia-northeast3 --uniform-bucket-level-access
gcloud storage buckets add-iam-policy-binding gs://<버킷> --member=allUsers --role=roles/storage.legacyObjectReader
```
`cors.json`(GET만):
```json
[{"origin": ["<앱 주소>", "<API 주소>"], "method": ["GET"], "responseHeader": ["Content-Type", "Content-Length", "Content-Encoding", "ETag"], "maxAgeSeconds": 3600}]
```
```
gcloud storage buckets update gs://<버킷> --cors-file=cors.json
```
- 역할은 `roles/storage.legacyObjectReader`를 쓴다. 이 역할의 권한은 `storage.objects.get` 하나뿐이라 주소를 아는 파일만 읽을 수 있고 목록은 볼 수 없다. `roles/storage.objectViewer`는 쓰지 않는다(`storage.objects.list`가 들어 있어 누구나 버킷 목록을 볼 수 있게 된다). 두 역할의 권한은 2026-11-20에 `gcloud iam roles describe`로 확인했다(검수 세션). 카드는 처음에 `objectViewer`로 적었으나 "목록 보기 금지"와 맞지 않아 바꿨다.
- 공개 접근 방지(public access prevention)가 조직 정책으로 켜져 있으면 `allUsers`를 못 준다. **확인 필요**(조직 정책 여부).
- 쓰기 권한은 운영자 계정에만 둔다. `allUsers`·`allAuthenticatedUsers`에는 읽기 말고 아무것도 주지 않는다.

## 3. 올리기 (사용자가 직접)
이미 gzip으로 만든 파일이므로 **올릴 때 다시 압축하지 않는다**. `--gzip-local-all`·`--gzip-in-flight-all` 같은 압축 옵션을 주지 않는다. 아래 명령의 `--content-type`, `--content-encoding`, `--cache-control`, `--no-clobber`는 이 PC의 Google Cloud SDK 590.0.0 도움말(`gcloud storage cp --help`)에 있는 옵션이다(2026-11-20 검수 세션 확인). 2절의 `--location`, `--uniform-bucket-level-access`, `--cors-file`, `--member`, `--role`도 같은 방법으로 확인했다. 옵션이 있다는 것만 확인했고 실제로 올려 보지는 않았다.

파일 종류마다 헤더가 다르므로 폴더(해시 앞 2자) 단위로 `.glb`와 `.json`을 나눠 올린다. 대상 주소 끝의 `/`가 폴더라는 뜻이다. **확인 필요: 이 방식(와일드카드 여러 파일 → 대상 폴더)의 동작은 작은 폴더 하나로 먼저 시험한다.**

PowerShell (`<out>`에서 실행):
```powershell
cd D:\eduworld-pack\out
$B = "gs://<버킷>"
Get-ChildItem blobs -Directory | ForEach-Object {
  $d = $_.Name
  gcloud storage cp "blobs/$d/*.glb" "$B/blobs/$d/" --no-clobber --content-type=model/gltf-binary --content-encoding=gzip --cache-control="public, max-age=31536000, immutable"
  gcloud storage cp "blobs/$d/*.json" "$B/blobs/$d/" --no-clobber --content-type=application/json --content-encoding=gzip --cache-control="public, max-age=31536000, immutable"
}
# pack.json은 맨 마지막에: 가리키는 조각이 모두 올라간 뒤에 공개한다
gcloud storage cp "packs/eduworld-library/1/pack.json" "$B/packs/eduworld-library/1/pack.json" --content-type=application/json --cache-control="public, max-age=3600"
```
- 호출은 폴더 256개 × 2번(해시 첫 두 글자에 따라 `.json`이 없는 폴더도 있다. 그때는 "일치하는 파일 없음" 오류가 나도 괜찮다)이다. 6,073개를 한꺼번에 올리므로 몇 분~수십 분 걸릴 수 있다. 예상 시간은 재지 않았다.
- `blobs/**`에는 `--no-clobber`로 같은 이름이 이미 있으면 건너뛴다(내용이 해시 이름과 같으므로 덮어쓸 이유가 없다).
- `pack.json`은 `immutable`을 주지 않는다(3,600초). 같은 버전 폴더를 다시 올리지 않는다.
- 헤더를 잘못 올렸다면 `blobs/**`는 새 이름으로 바뀌지 않으므로, 헤더만 `gcloud storage objects update gs://<버킷>/blobs/... --cache-control=... --content-encoding=...`로 고친다(두 옵션은 `gcloud storage objects update --help`에 있다).
- 용량: 올리는 크기는 약 278 MiB(1번 표). 요금 단가는 이 문서에 적지 않았다. **확인 필요**: Cloud Storage 요금표(서울 지역 저장·송신).

## 4. verify 돌리기 (읽기만)
```
python scripts/eduworld_asset_pack.py verify --out D:\eduworld-pack\out ^
  --base https://storage.googleapis.com/<버킷>/ --origin <앱 주소> --sample 50
```
- `pack.json`과 무작위 조각 50개를 받아 (1) 풀었을 때 sha256이 파일 이름과 같은지, (2) `Cache-Control`에 `immutable`, `Content-Encoding: gzip`이 있는지, (3) `--origin`을 준 경우 `Access-Control-Allow-Origin` 헤더가 오는지 본다. `--seed N`으로 같은 표본을 다시 볼 수 있다. 실패가 하나라도 있으면 종료 코드 1.
- `--base`는 `https://storage.googleapis.com/`으로 시작해야 한다. 리다이렉트는 따라가지 않는다.
- 자료 목록(버킷 전체 열람)은 막혀 있어야 한다. `https://storage.googleapis.com/<버킷>/` 주소를 브라우저로 열어 파일 목록이 나오지 않는지 직접 본다.

## 5. 프로젝트 예산 알림 (사용자가 직접)
공개 버킷은 누가 받아 가도 송신 요금이 나온다. 교사별로 셀 수 없으므로 프로젝트 예산 알림으로 본다.
- 콘솔: 결제 → 예산 및 알림 → 예산 만들기 → 대상 프로젝트 `schoolclassscorecheck`, 월 예산 금액, 알림 기준(예: 50%, 90%, 100%), 알림 받을 메일.
- 명령으로 하려면 `gcloud billing budgets create`를 쓴다. **확인 필요: 옵션 이름(`--billing-account`, `--budget-amount`, `--threshold-rule` 등)과 필요한 권한.**
- 월 예산 금액은 사용자가 정한다(이 문서는 금액을 정하지 않는다).

## 6. 다음 버전을 낼 때
1. 새 자료를 `assets` 폴더에 반영한다(기존 자료는 지우지 않는다).
2. 새 출력 폴더에 build:
   ```
   python scripts/eduworld_asset_pack.py build --assets <assets> --out D:\eduworld-pack\out2 --version 2 ^
     --previous D:\eduworld-pack\out --game-out D:\eduworld-pack\game2
   ```
   이전 버전에 있던 `assetId`나 `files` 경로가 하나라도 빠지면 실패하고 빠진 것을 보여 준다. `--previous`에는 이전 버전의 build 출력 폴더(`pack.json`과 조각이 있는 폴더, 버전 하나만)를 준다.
3. 버킷 목록을 뽑아 새 파일만 고른다:
   ```
   gcloud storage ls --recursive gs://<버킷>/ > D:\eduworld-pack\bucket-listing.txt
   python scripts/eduworld_asset_pack.py plan --out D:\eduworld-pack\out2 --bucket-listing D:\eduworld-pack\bucket-listing.txt --plan-out D:\eduworld-pack\plan2.json
   ```
   `plan2.json`의 `upload`에 버킷에 없는 파일만, 경로·헤더와 함께 들어 있다. 도구는 올리지 않는다. (PowerShell의 `>`는 UTF-16으로 쓸 수 있는데, 도구는 UTF-8과 UTF-16을 모두 읽는다. **확인 필요: `ls` 출력 형식이 버전마다 같은지** — 도구는 `gs://…` 주소가 든 줄과 `gs://…:` 폴더 줄만 가려낸다.)
4. `plan2.json`의 `upload` 항목마다 `path`를 `<out2>`에서 `gs://<버킷>/<path>`로 올린다. 헤더는 항목의 `content_type`, `content_encoding`, `cache_control` 값을 3번과 같은 옵션으로 준다. 새 파일이 몇 개 안 될 때 쓰는 방법이다. `pack.json`을 맨 마지막에 올린다.
5. `verify`를 새 `pack.json` 기준으로 돌린다. 옛 버전 `packs/eduworld-library/<옛 버전>/pack.json`과 옛 조각은 그대로 둔다.
6. 게임 저장소에는 `--game-out`의 두 파일을 복사한다. 그다음 두 곳을 고친다.
   - 앱 `cloud/asset_packs.json`의 `eduworld-library`에 `versions`로 새 버전을 더하는 PR을 내고 재배포한다. 설정에 같은 버전이 없으면 게임 승인 단계에서 걸린다(계획 8장 2026-11-20 기록).
   - 게임 저장소 `server-games/tg-eduworld-3d/game.json`의 `asset_packs`를 새 버전으로 바꾼다. zip 내용이 바뀌므로 게임 `version`도 올린다. 같은 버전은 다시 낼 수 없다(`runbooks/server-games-separation.md` 6-5절).
7. 게임 zip을 게시자 계정으로 제출하고, 검토자 계정으로 검토·빌드·승인·배포한다(`runbooks/server-games-separation.md` 5-2절).
