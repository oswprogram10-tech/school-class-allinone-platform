# GAME-M — 업로드 게임 악성코드 검사 (ClamAV, YARA-X, GuardDog, retire.js)

계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 3장. 선행: GAME-S0·S4S5(병합됨, main `aed89dbe`).

## 목표
교사가 올리는 정적 게임 패키지(zip)를 4개 도구로 검사한다.
- **올릴 때(차단):** ClamAV(파일마다) + YARA-X(HTML/JS 등, 우리 규칙). 걸리면 거부.
- **승인할 때(증거 + 차단 조건):** ClamAV·YARA-X 재검사(최신 DB) + GuardDog + retire.js. 결과를 검토 화면용 API에 증거로 붙이고, 도구가 하나라도 돌지 않거나 심각한 결과가 있으면 승인하지 않는다.
- 검사 결과는 `scan_report`로 저장한다.

## 범위 밖
- 서버 게임(`server_game_*`) 경로, 설치 파일(.exe/.msi/.apk) 검사(`verify_installer` 동작 변경 금지).
- 관리자 사이트(별도 저장소) 화면. 이 카드는 API에 내려 주는 것까지.
- 외부 YARA 규칙 세트(signature-base 등) 가져오기, 규칙 갱신 시 기존 승인본 재검사, clamd 데몬 전환.

## 구현 결정

### 1. 새 모듈 `cloud/game_scanning.py`
공개 함수:
```python
def scan_package(source_bytes: bytes, *, stage: str, settings) -> dict   # stage: "upload" | "review"
```
- zip을 `tempfile.TemporaryDirectory()`에 푼다. 경로 안전 규칙은 `cloud/game_package.py`의 `_zip_content_items`와 같은 것을 재사용(직접 호출 가능하면 호출, 아니면 같은 규칙을 공용 함수로 뽑아 둘 다 쓰게). 디렉터리 항목은 건너뛰고, 심볼릭 링크·암호화·`..`·`:`는 거부(이미 inspect 단계에서 걸러지지만 방어적으로 한 번 더).
- `stage == "upload"`: ClamAV + YARA-X. `stage == "review"`: ClamAV + YARA-X + GuardDog + retire.js.
- 반환 `scan_report` 모양(그대로 Firestore에 저장 가능해야 함 — 값은 str/int/bool/list/dict만):
```json
{
  "stage": "upload",
  "mode": "enforce" | "off",
  "package_sha256": "...",
  "scanned_at": "ISO",
  "verdict": "clean" | "blocked" | "unavailable" | "skipped",
  "tools": {
    "clamav":   {"status": "clean|malicious|unavailable", "version": "...", "db_updated_at": "ISO|null", "findings": [{"path": "...", "signature": "..."}]},
    "yara_x":   {"status": "clean|blocked|warn|unavailable", "version": "...", "rules_sha256": "...", "findings": [{"path": "...", "rule": "...", "severity": "high|low"}]},
    "guarddog": {"status": "clean|warn|unavailable", "version": "...", "findings": [{"path": "...", "rule": "...", "message": "..."}]},
    "retire":   {"status": "clean|vulnerable|warn|unavailable", "version": "...", "repo_updated_at": "ISO|null", "findings": [{"path": "...", "component": "...", "version": "...", "severity": "...", "identifiers": ["CVE-..."]}]}
  }
}
```
- verdict 규칙:
  - 어떤 도구라도 `unavailable` → `unavailable`(fail closed).
  - ClamAV `malicious` 또는 YARA-X `blocked`(high 규칙 적중) → `blocked`.
  - review 단계에서 retire `vulnerable`(severity high 또는 critical 하나 이상) → `blocked`.
  - 그 밖(경고만) → `clean`. 경고(YARA low, GuardDog 적중, retire medium/low)는 findings에 남는다.
  - findings 목록은 도구마다 최대 50개로 자르고 `truncated: true`를 단다(문서 크기 제한).
- 모드: `THINKGROW_GAME_SCAN_MODE` 환경변수 `enforce`|`off`. 없으면 `settings.mode == "emulator"`일 때 `off`, 그 밖에는 `enforce`. **`settings.mode == "cloud"`이면 값과 상관없이 `enforce`.** `off`이면 도구를 돌리지 않고 `verdict: "skipped"`(tools는 빈 dict) 반환.

### 2. ClamAV (`cloud/installer_security.py` 재사용)
- 새 함수 `clamscan_directory(path) -> dict`(위 `tools.clamav` 모양). `_tool("THINKGROW_CLAMSCAN")`, DB 경로·48시간 신선도 확인, `_run`을 재사용한다. 신선도 확인은 `_clamav_database_ready(db) -> (bool, newest_mtime_iso)` 같은 작은 도우미로 뽑아 `verify_installer`도 그 도우미를 쓰게 하되 **`verify_installer`의 결과는 바뀌지 않아야 한다**(`tests/test_app_converter.py` 그대로 통과).
- 명령: `[clamscan, "-r", "--no-summary", "--infected", "--alert-exceeds-max=yes", "--max-filesize=300M", "--max-scansize=600M", f"--database={db}", path]`. 종료 코드 0 → clean, 1 → malicious(출력의 `<path>: <Sig> FOUND` 줄을 파싱해 findings, 경로는 임시 폴더 기준 상대 경로), 그 밖 → unavailable.
- 동시 실행: 게임용 세마포어를 따로 두고(`BoundedSemaphore(1)`) 최대 60초 기다린다. 못 잡으면 unavailable. `_run`의 시간 제한은 이 호출에서 300초로(인자로 받게 확장, 기본값 기존과 동일).
- 버전: `clamscan --version` 첫 줄(실패해도 검사 결과에는 영향 없음, version은 빈 문자열).

### 3. YARA-X
- `cloud/requirements.txt`에 `yara-x==<버전>` 고정. **버전은 PyPI에서 지금으로부터 14일 이상 전에 올라온 최신 릴리스**로 고르고 보고서에 적는다. 리눅스·윈도 휠이 있어야 한다.
- 규칙: `cloud/scan_rules/game_js.yar`(새 파일, 우리가 작성). 각 규칙은 `meta: severity = "high"` 또는 `"low"`, `description`. 컴파일은 프로세스당 1회(모듈 캐시). `rules_sha256`는 규칙 파일 바이트의 sha256.
- 검사 대상 확장자: `.html .htm .js .mjs .cjs .json .svg .css .txt .xml`. 파일당 최대 10MB(넘으면 그 파일은 `low` 경고 `file_too_large_for_yara`).
- 첫 규칙 세트(오탐을 줄이기 위해 high는 명백한 것만):
  - high: EICAR 문자열, 브라우저 채굴기 흔적(`coinhive`, `CoinHive.Anonymous`, `coin-hive.com`, `cryptonight`, `stratum+tcp://`, `webminepool`, `crypto-loot`).
  - low: Dean Edwards packer `eval(function(p,a,c,k,e,`, `eval(atob(`, `eval(unescape(`, `document.write(unescape(`, `<input` + `type="password"`/`type='password'`, `navigator.sendBeacon(`, `document.cookie`와 `new Image` 또는 `fetch(`가 함께, `String.fromCharCode(` 30회 이상, `WebSocket("ws://`·`wss://` 외부 주소, 숨은 iframe.
- **오탐 시험:** 저장소에 있는 기본 게임 파일(브라우저 게임 6개 drawer-sort, shape-clippers, edu-road, colorful-lab, fraction_blitz, word_match의 원본 폴더 — 위치를 찾아 보고)을 전부 YARA-X로 돌려 **high 적중이 0**이어야 한다(단위 테스트). low 적중은 보고서에 목록으로.

### 4. GuardDog (review 단계)
- API 의존성과 충돌하지 않게 **이미지 안 별도 가상환경** `/opt/guarddog`에 설치(`python -m venv /opt/guarddog && /opt/guarddog/bin/pip install guarddog==<버전>`), `ENV THINKGROW_GUARDDOG=/opt/guarddog/bin/guarddog`. 버전 선택 규칙은 YARA-X와 같다(14일 이상 된 최신).
- 실행: `guarddog npm scan <임시폴더> --output-format json`(실제 CLI 인자는 고정한 버전의 `--help`로 확인해 맞출 것). 패키지에 `package.json`이 없으면 임시 폴더에만 합성 `package.json`(`{"name": "<manifest id 소문자>", "version": "<manifest version>"}`)을 만들어 넣는다. 네트워크가 필요한 메타데이터 규칙은 끈다(로컬 소스 규칙만).
- 시간 제한 180초. 실행 불가·JSON 파싱 실패·0이 아닌 예상 밖 종료 → unavailable. 적중은 모두 경고(`warn`)이며 단독으로 차단하지 않는다.
- 윈도에서 설치가 안 되면 로컬 테스트는 가짜 실행으로만 하고, 실제 실행은 컨테이너 시험(7)에서 확인.

### 5. retire.js (review 단계)
- Dockerfile에 빌드 단계 `node:24-bookworm-slim AS scanners`를 추가해 `npm install --prefix /opt/retire retire@<버전>`(14일 이상 된 최신, `--ignore-scripts`), 그리고 취약점 목록 `jsrepository-v4.json`(retire가 실제로 쓰는 파일명을 고정한 버전 소스에서 확인)을 빌드 때 `/opt/retire/jsrepository.json`으로 받아 둔다. 최종 이미지로 `/opt/retire`를 COPY. 최종 이미지에는 npm이 없으니 실행은 `node /opt/retire/node_modules/retire/<cli 경로>`.
- `ENV THINKGROW_RETIRE=/opt/retire/node_modules/retire/<cli 경로>`, `THINKGROW_RETIRE_REPO=/opt/retire/jsrepository.json`.
- 실행: `node <cli> --path <임시폴더> --jsrepo <repo> --outputformat json --outputpath <임시파일> --exitwith 0`(실제 옵션 이름은 고정 버전 `--help`로 확인). **런타임에 네트워크로 저장소를 받지 않는다.** `repo_updated_at`은 repo 파일 mtime. 30일 넘으면 결과는 그대로 쓰되 findings에 `low` 경고 `retire_repository_stale`.
- severity high/critical → `vulnerable`(review에서 차단), medium/low → `warn`.

### 6. 연결 지점 (`cloud/game_service.py`)
- **올릴 때(stage "upload")** — 새 바이트가 교사에게서 들어오는 곳만:
  1. `submit_game_package`(제출): `_inspect_submission_bytes` 통과 뒤, Storage에 쓰기 **전에** 검사. `blocked` → 400 `GAME_SCAN_BLOCKED`(메시지에 도구·규칙 이름 1개), `unavailable` → 503 `GAME_SCAN_UNAVAILABLE`. 통과·skipped면 제출 문서에 `scan_report: {"upload": <report>}` 저장.
  2. `install_module`에서 `package_base64`로 직접 설치할 때(카탈로그 설치는 제외).
  3. `publish_game_share`의 submission 없는 경로(설치된 모듈의 `__package.zip`을 바로 게시).
  `inspect`(드라이런) 경로와 `inspect_submission`은 검사하지 않는다(비용).
- **승인할 때(stage "review")** — `approve_submission`: 기존 재검사(`_approved_submission_assessment`) 뒤 `scan_package(stage="review")`. `blocked` → 409 `GAME_SCAN_BLOCKED`, `unavailable` → 503 `GAME_SCAN_UNAVAILABLE`, 승인하지 않는다. 통과면 `_mark_approved` 트랜잭션에서 `scan_report.review`를 함께 저장.
- 공유 설치·승인된 제출 설치에서는 다시 검사하지 않는다(해시로 묶인 승인본).
- 검사 결과는 `auditLogs`에 `game_scan` 항목(제출 id, stage, verdict, 도구별 status)으로 남긴다. findings 전문은 넣지 않는다.

### 7. API 노출
- `_submission_view`: 목록에는 `scan_status: {"upload": verdict|null, "review": verdict|null}`, `detail=True`에는 `package.scan_report` 전체. 화이트리스트 방식이므로 명시적으로 추가.
- 관리자 검토 라우트(`cloud/admin_game_review_routes.py`)는 `_submission_view`를 쓰므로 자동 반영되는지 확인만.

### 8. 컨테이너
- `cloud/Dockerfile`: 위 4·5 추가. `scripts/firebase_deploy.py`의 이미지 소스 목록(32~40줄 부근)에 `cloud/game_scanning.py`, `cloud/scan_rules/` 추가.
- `THIRD_PARTY_NOTICES`(저장소에 있는 형식을 찾아 따름, 없으면 `docs/third-party-scanners.md`)에 4개 도구 이름·버전·라이선스(ClamAV GPL-2.0 별도 프로세스, YARA-X BSD-3, GuardDog Apache-2.0, retire.js Apache-2.0)와 retire 취약점 목록 출처 기록.
- **컨테이너 시험 스크립트** `tests/run_game_scan_container.sh`(bash, 로컬에서 Docker로 실행):
  1. `docker build -f cloud/Dockerfile -t think-grow-scan:test .`
  2. 컨테이너 안에서 `freshclam`으로 DB를 받은 뒤(네트워크 필요),
  3. `tests/fixtures/game_scan/`의 합성 zip 3개 — 깨끗한 게임, EICAR 포함, 채굴기 문자열 포함 JS — 와 `jquery-1.8.3.min.js` 같은 알려진 취약 라이브러리를 **파일 자체가 아니라 retire가 인식하는 파일명·버전 주석만 가진 합성 파일**로 넣은 zip을 `scan_package(stage="review")`로 돌려 기대 verdict(clean / blocked(clamav) / blocked(yara) / blocked(retire))를 확인.
  4. 마지막 줄 `GAME SCAN CONTAINER OK` 또는 `... FAIL`.
  zip은 테스트 안에서 만들어도 되고 fixtures에 둬도 된다. 실제 악성코드 파일은 쓰지 않는다(EICAR 문자열만).

### 9. 테스트 (`tests/test_game_scanning.py`, 도구 없이 도는 것)
- `subprocess` 실행(`_run` 등)을 가짜로 바꿔: ClamAV 0/1/2 종료 코드, FOUND 줄 파싱, DB 오래됨 → unavailable, 세마포어 시간 초과 → unavailable.
- YARA-X는 실제 라이브러리로(설치돼 있으면; 없으면 그 테스트만 skip하고 이유 표시): high·low 적중, 확장자 필터, 10MB 초과, 규칙 해시.
- GuardDog·retire 가짜 실행: JSON 파싱, 실행 불가 → unavailable, retire high → vulnerable, repo 오래됨 경고.
- verdict 조합 규칙, findings 50개 자르기, 모드 결정(`cloud`면 off 무시).
- 연결 지점(에뮬레이터 테스트, `@skipUnless` 에뮬레이터): `scan_package`를 가짜로 바꿔 제출 blocked → 400·Storage에 안 씀, unavailable → 503, 통과 → `scan_report.upload` 저장, 승인 시 review 검사 blocked → 409·상태 그대로, 통과 → `scan_report.review` 저장, `_submission_view`에 노출. 기존 `test_firebase_game_submissions.py`·`test_admin_game_review.py`의 도우미를 재사용.
- 기존 테스트는 에뮬레이터 모드 기본값이 `off`라 그대로 통과해야 한다. 기존 테스트의 기대값을 바꾸지 않는다.

## 건드리지 말 것
- `verify_installer` 결과, 서버 게임 경로, `cloud/firebase.json`, 게임 원본 파일, `cloud/site/**`.
- 실제 배포·푸시. Docker 이미지는 로컬 태그만.

## 검사 (모두 돌리고 보고)
- `python -B -m unittest discover -s tests -p test_game_scanning.py -v` (에뮬레이터 켬·끔)
- 에뮬레이터 켜고: `test_firebase_game_submissions.py`, `test_admin_game_review.py`, `test_firebase_game_sharing.py`, `test_game_sandbox_policy.py`, `test_app_converter.py`, `test_game_package.py`
- `bash tests/run_game_scan_container.sh` → `GAME SCAN CONTAINER OK` (Docker 빌드가 오래 걸리면 백그라운드로)
- 보고서: 고른 도구 버전과 릴리스 날짜, 기본 게임 6개 low 적중 목록, 컨테이너 시험 결과표, 이미지 크기 변화(`docker image ls`로 전후 비교).

## 완료 조건
- 위 검사 결과 보고. 새 커밋(브랜치 `task/GAME-M-sonnet`), 메시지 끝 `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
