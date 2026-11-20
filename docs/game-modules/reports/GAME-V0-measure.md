# GAME-V0 측정 보고서

카드: `docs/game-modules/tasks/GAME-V0.md`. 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` (4-4절, 3-4절 표 4번, 6장 위험 1·2·8).
측정 1·4와 틀은 Sonnet, 측정 2·3의 스크립트와 실행은 Haiku가 했다. 검수 세션(Fable)이 네 스크립트를 다시 돌려 같은 숫자를 확인하고 측정 2·3 절을 채웠다.

## 1. 요약

| # | 결론 |
|---|---|
| 측정 1 | **부모 중계 설계(경우 c)는 캐시를 탄다.** Chromium에서 샌드박스 iframe이 직접 받으면(a) 같은 문서에서 두 번 받아도 서버에 2번 가고, 페이지를 다시 열거나 브라우저를 껐다 켜도 매번 다시 받는다. 부모 문서가 받으면(b)·부모가 받아 넘기면(c) 처음 1번만 가고 그 뒤는 0번이다. 넘긴 바이트는 원본과 SHA-256이 같다. |
| 측정 2 | LAN 사본 5종은 **크기 한도(파일 수·푼 크기·zip 크기·압축률)를 모두 통과하고 비밀값 패턴 오탐은 0건**이다. 걸리는 것은 세 가지뿐이다: 루트에 `manifest.json`이 없다, 루트에 `package-lock.json`이 없다(alley8·donut·eduworld-3d는 잠금 파일이 아예 없다), 실행용 `.bat` 1개와 `.cmd` 2개가 금지 확장자다. 모두 V6 패키지 도구가 처리할 일이다. |
| 측정 3 | GLB는 gzip으로 **원본의 14.7%**가 된다(표본 175개, 42.65MB → 6.25MB). 종류별 비율을 전체 자료에 곱하면 1,884MB → 약 270MB(추정). 6단계와 9단계는 차이가 0.1%p라 6단계로 충분하다. 자료 목록은 3.25MB → 0.32MB. |
| 측정 4 | 학생 30명 + 교사 1명이 게임 하나를 할 때 관문을 동시에 지나는 요청은 **donut 약 35(실측 최대), EduWorld 약 47~62(실측 최대, 15초마다 스트림이 끊기는 서버형 동작 포함), alley8·pico·edu-runner-3d 약 32~35(코드 읽기 추정)**. API 동시 80은 한 학급(EduWorld)~두 학급(donut)이면 찬다. 게임 서비스 상한 100은 한 학급에는 충분하고, 250은 교사 한 명이 학급 4개를 한 서비스로 돌릴 때까지 받는다. |

계획에서 바꿔야 할 것:
- 6장 위험 8("30명이면 초당 300건이 API를 지난다")은 표현을 고친다. 그 300건은 **이미 열려 있는 31개 연결에 실려 가는 조각**이다(실측: 연결당 초당 9개, 한 조각 약 10KB). 새 요청이 아니라서 동시 요청 수를 늘리지 않는다. 대신 **연결당 약 94KB/s, 학급 전체 약 2.9MB/s의 바이트**가 관문을 지난다(아래 5절). 비용·대역 쪽 문제다.
- 같은 위험 8에 **15초마다 연결이 끊기는 동작**을 넣는다. 서버형(proxy) 경로의 EduWorld는 15초마다 스트림을 끝내고(`server.cjs`) 화면이 `connect` + `state` + 새 스트림 3건을 다시 보낸다. 학급당 초당 약 6건의 짧은 요청이 늘어난다.
- 3-4절 표 4번(동시 요청 한도 250)은 근거가 생겼다. 다만 이 250은 **게임 서비스 하나(교사 한 명)의 한도**이고, 위험 2의 **API 동시 80** 문제는 따로 남는다(5절 마지막).
- 4-7절 비용 추정의 자료 크기를 gzip 뒤 크기(약 270MB, 원본의 14.7%)로 다시 계산한다(4절).
- V6 패키지 도구가 할 일이 정해졌다: 루트 `manifest.json`, 루트 `package-lock.json`(의존 모듈이 없는 게임도 필요), `.bat`·`.cmd` 제외(3절).
- V11(EduWorld)에 **실시간 스트림의 바이트를 줄이는 일**을 넣는다. 바뀐 것이 없어도 100ms마다 약 10KB를 31개 연결에 보낸다(5절).

## 2. 측정 1 — 샌드박스 iframe의 HTTP 캐시

### 방법
- `cache_probe.js`: Node `http` 서버 둘을 127.0.0.1의 서로 다른 포트에 띄운다.
  - A(앱·관문 역할): `/parent.html`(부모)과 `/frame.html`(게임). 부모는 `<iframe sandbox="allow-scripts allow-forms">`를 둔다. `Cache-Control: no-store`.
  - B(자료 버킷 역할): `/blob/<이름>.bin` 300KB. `Cache-Control: public, max-age=31536000, immutable`, `Access-Control-Allow-Origin: *`, `ETag`. 경로별 요청 수(조건부 `If-None-Match` 포함)를 센다.
- `page.route`는 쓰지 않았다. iframe 안의 `self.origin`이 `"null"`임을 확인했다(`location.origin`은 이 환경에서 URL 출처를 그대로 보여 주므로 쓰지 않았다).
- 경우: a = iframe 안에서 `fetch(B)`, b = 부모에서 `fetch(B)`, c = 부모가 `fetch(B)` → `arrayBuffer()` → `postMessage(buf, '*', [buf])`로 iframe에 전달, iframe이 길이와 SHA-256을 돌려줌.
- 시점: 1 = 같은 문서에서 두 번 받기(표는 B가 받은 요청 수, 이상적 값 1), 2 = 같은 브라우저 컨텍스트에서 페이지를 닫고 다시 연 뒤 받기, 3 = `launchPersistentContext`를 닫고 같은 프로필로 다시 띄운 뒤 받기. 2·3은 그 시점에 B가 받은 요청 수(이상적 값 0).
- 경우마다 이름이 다른 자료를 쓰고(실행마다 무작위 접두사), 실행 시작 때 프로필을 비운다.

### 결과 (B가 받은 요청 수, 마지막 전체 실행)
| 브라우저 | 경우 | 1 같은 문서 두 번 | 2 페이지 다시 열기 | 3 브라우저 재시작 |
|---|---|---|---|---|
| Chromium 156 | a 샌드박스 iframe이 받음 | **2** | **1** | **1** |
| Chromium 156 | b 부모가 받음 | 1 | 0 | 0 |
| Chromium 156 | c 부모가 받아 넘김 | 1 | 0 | 0 |
| Firefox 157 (Playwright) | a | 1 | 0 | 0 |
| Firefox 157 (Playwright) | b | 1 | 0 | 1 (아래 참고) |
| Firefox 157 (Playwright) | c | 1 | 0 | 1 (아래 참고) |
| WebKit 27.2 (Playwright) | a | 1 | 0 | 0 |
| WebKit 27.2 (Playwright) | b | 1 | 0 | 0 |
| WebKit 27.2 (Playwright) | c | 1 | 0 | 0 |

- 조건부 요청(304)은 어느 칸에서도 0건이었다. 캐시가 안 맞을 때는 조건부 확인이 아니라 전체(300KB)를 다시 받는다.
- 경우 c에서 iframe이 받은 바이트: 모든 브라우저·모든 시점에서 길이 300KB, SHA-256이 서버가 만든 원본과 같았다(`bytesMatch: true`). 버퍼는 전송(transfer)으로 넘겼다.
- Chromium은 전체 실행을 5번 되풀이했고 칸마다 같은 값이 나왔다.
- **Firefox·WebKit의 시점 3은 믿을 수 없다.** 실행마다 "마지막으로 시험한 경우"의 3이 1이 되는 일이 있었고, 경우 순서를 거꾸로(`--cases c,b,a`) 돌리자 1이 되는 칸이 새로 마지막이 된 경우로 옮겨 갔다. 샌드박스 때문이 아니라 Playwright의 Firefox·WebKit이 닫을 때 마지막 캐시 기록을 내보내지 못하는 것으로 보인다(원인은 확인 못 함). 시점 1·2는 두 브라우저 모두 샌드박스 iframe(a)도 캐시를 쓴다.
- Playwright의 WebKit이지 **실제 Safari가 아니다.** Safari(특히 iPad)는 실제 기기에서 확인해야 한다(계획 6장 위험 1에 이미 적혀 있음).

### 결론
**부모 중계 설계는 캐시를 탄다.** 출처가 없는(`null`) 샌드박스 iframe이 직접 받으면 Chromium에서는 같은 문서 안에서도 캐시가 안 되므로, 4-4절의 "실행 화면(부모)이 대신 받는다"를 그대로 둔다.

### 재현 명령
```
# PowerShell (저장소 루트에서)
$env:NODE_PATH='D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules'
$env:TEST_BROWSER_EXECUTABLE='C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe'
node docs/game-modules/reports/GAME-V0/cache_probe.js                      # 세 브라우저, 약 70초
node docs/game-modules/reports/GAME-V0/cache_probe.js --browsers chromium  # Chromium만
node docs/game-modules/reports/GAME-V0/cache_probe.js --cases c,b,a        # 순서 바꾸기
```
결과: `tests/tmp_game_v0/cache_probe.json`(커밋하지 않음). `--repo <저장소 루트>`로 다른 작업 폴더를 가리킬 수 있다.

### 못 잰 것
- A와 B가 둘 다 `127.0.0.1`(포트만 다름)이라 출처는 다르지만 같은 사이트다. 실서버는 앱 주소와 `storage.googleapis.com`이 서로 다른 사이트다. Chromium의 캐시 구분은 "맨 위 문서의 사이트 + 프레임의 사이트 + 주소"라서 부모가 받는 경우(b·c)의 결과는 달라지지 않을 것으로 보지만, 실제 주소로는 재지 않았다(V5의 브라우저 시험과 V13 예행에서 확인).
- 실제 Safari(iPad 포함)와 실제 Chromebook. Firefox·WebKit의 브라우저 재시작 후 캐시(위 설명).
- 서버가 `Cache-Control`을 다르게 줄 때(`no-cache`, 해시 주소가 아닌 경우)와 Cloud Storage 실제 응답 헤더. 이 측정은 로컬 서버 흉내다.
- 캐시 용량 압박(자료 수백 개를 받을 때 브라우저가 내쫓는지).

## 3. 측정 2 — LAN 사본을 패키지 검사에 넣기

### 방법
- `pkg_check.py`: 게임마다 지금 API 이미지에 들어가는 폴더(`cloud/Dockerfile` 기준)를 메모리에서 zip으로 묶어 `cloud/server_game_package.py`의 `inspect_server_package`에 넣는다. 게임 파일은 읽기만 한다.
- zip 안 경로는 최상위 폴더만 영문으로 바꿨다: `교사용_프로그램/<게임>` → `teacher/`, `학생용_프로그램/<게임>` → `student/`, `experiments/eduworld-3d-prototype` → `game/`. `node_modules/`, `.git/`은 뺐다. eduworld-3d는 자료 폴더 `assets/`를 뺐다(이 작업 폴더에 없다).
- 게임마다 두 번 넣었다: 있는 그대로, 그리고 최소 manifest(`tests/test_server_game_pipeline.py`의 `valid_server_manifest` 형식, 엔진 `node:20`, 진입 명령 `npm start`)를 zip 루트에만 넣어서.
- `inspect_server_package`는 첫 문제에서 멈추는 항목이 있으므로, 같은 모듈의 상수(`PROHIBITED_EXTENSIONS`, `SENSITIVE_FILENAMES`, `SECRET_SCAN_PATTERNS`)를 가져다 파일마다 전부 셌다. 비밀값 패턴에 걸린 문자열은 출력도 저장도 하지 않는다.

### 결과
| 게임 | 파일 (한도 500) | 푼 크기 (한도 100MB) | zip (한도 16MB) | 압축률 (한도 10배) | 있는 그대로 | manifest를 넣으면 |
|---|---|---|---|---|---|---|
| alley8 | 11 | 0.74MB | 0.19MB | 3.9배 | 거부: manifest 없음 | 거부: 잠금 파일 없음 |
| donut | 9 | 0.10MB | 0.03MB | 3.1배 | 거부: manifest 없음 | 거부: 잠금 파일 없음 |
| pico | 9 | 0.12MB | 0.04MB | 3.4배 | 거부: manifest 없음 | 거부: 잠금 파일 없음 |
| edu-runner-3d | 36 | 0.78MB | 0.24MB | 3.3배 | 거부: `.bat`, manifest 없음 | 거부: `.bat`, 잠금 파일 없음 |
| eduworld-3d (자료 제외) | 92 | 1.77MB | 0.54MB | 3.3배 | 거부: `.cmd` 2개, manifest 없음 | 거부: `.cmd` 2개, 잠금 파일 없음 |

규칙별로 걸린 파일
- 금지 확장자: `교사용_프로그램/edu-runner-3d/게임 실행.bat`, `experiments/eduworld-3d-prototype/Open game.cmd`, `experiments/eduworld-3d-prototype/Start classroom.cmd`. 셋 다 LAN에서 더블클릭으로 띄우는 실행 파일이다.
- 민감한 파일 이름: 0건.
- 비밀값 패턴: 5종 모두 0건(오탐 없음). 검사기가 도는지는 합성 문자열로 따로 확인했다.

알게 된 것
- manifest는 zip **루트**의 `manifest.json`만 본다. alley8·donut·pico·edu-runner-3d의 게임 폴더 안에 있는 `manifest.json`은 LAN 모듈용(키가 `$schema`, `schema_version`, `runtime` …)이고 하위 폴더에 들어가므로 패키지 manifest로 읽히지 않는다. eduworld-3d에는 manifest가 없다.
- 잠금 파일도 **루트**의 `package-lock.json`(또는 `npm-shrinkwrap.json`)만 인정한다. alley8·donut·eduworld-3d는 의존 모듈이 없어 잠금 파일이 아예 없다. pico·edu-runner-3d는 `teacher/` 아래에만 있다. pico는 그 잠금 파일을 루트에 복사해 넣으면(진단용) 검사를 통과했다.
- 한글 파일 이름(`게임 실행.bat`)은 이름 때문에 걸린 것이 아니라 확장자 때문에 걸렸다.

### 계획에 주는 뜻 (V6·V7~V11)
- 패키지 도구(V6)는 루트에 `manifest.json`, `package.json`, `package-lock.json`을 두는 배치로 zip을 만들어야 한다. 의존 모듈이 없는 게임도 잠금 파일이 있어야 한다.
- `.bat`·`.cmd`는 게임 저장소로 옮길 때 넣지 않는다(LAN 사본에만 남는다).
- 크기 한도는 여유가 크다. 가장 큰 eduworld-3d도 한도의 2%쯤이다.

### 재현 명령
```
# 저장소 루트에서. 표준 라이브러리만 쓴다.
$env:PYTHONIOENCODING='utf-8'
python docs/game-modules/reports/GAME-V0/pkg_check.py
```
결과: `tests/tmp_game_v0/pkg_check.json`(커밋하지 않음). `--repo <저장소 루트>`, `--out <json 경로>`.

### 못 잰 것
- 게임에 맞춘 실제 manifest(진입 파일, 포트, 상태 확인 경로). 최소 템플릿 하나만 썼다. 검사 함수는 진입 파일이 실제로 있는지 보지 않는다.
- 빌드 단계(`npm ci --ignore-scripts --omit=dev`)와 컨테이너 실행. 이 측정은 접수 검사까지만이다.
- eduworld-3d의 자료를 넣은 경우(자료는 묶음으로 따로 나간다. 계획 4장).

## 4. 측정 3 — GLB gzip 압축률

### 방법
- `glb_gzip.py`: `asset-catalog.json`에서 종류(`category`)별 GLB 목록을 얻어 종류마다 50개를 `random.Random(20261120)`로 뽑았다. terrain은 25개뿐이라 전부. 원본 폴더(`thinkgrow-school-apply\experiments\eduworld-3d-prototype\assets`)는 읽기만 했다.
- 파일마다 gzip 6단계와 9단계로 압축해 크기와 시간을 쟀다.

### 결과
| 종류 | 전체 개수 | 표본 | 원본 | gzip 6단계 | gzip 9단계 | 남는 비율(6단계) | 파일별 최소 / 중앙 / 최대 |
|---|---|---|---|---|---|---|---|
| nature | 2,068 | 50 | 27.17MB | 4.46MB | 4.44MB | 16.4% | 12.5% / 17.4% / 25.7% |
| building | 1,971 | 50 | 7.64MB | 0.76MB | 0.75MB | 10.0% | 8.6% / 10.4% / 12.9% |
| prop | 1,967 | 50 | 6.50MB | 0.79MB | 0.78MB | 12.2% | 9.8% / 12.5% / 18.5% |
| terrain | 25 | 25 | 1.34MB | 0.24MB | 0.24MB | 17.7% | 12.7% / 18.4% / 24.6% |
| 전체 표본 | 6,031 | 175 | 42.65MB | 6.25MB | 6.21MB | 14.7% | 8.6% / 13.1% / 25.7% |

- 압축 시간: 175개에 6단계 0.6초, 9단계 0.8초. 6,070개 전체도 1분 안쪽이다.
- 자료 목록 `asset-catalog.json`: 3,252,661B → 6단계 321,355B(9.9%), 9단계 306,085B(9.4%).
- 전체 자료 추정(잰 값 아님): 종류별 전체 크기(nature 1,207MB, building 357MB, prop 314MB)에 종류별 비율을 곱하면 약 198 + 36 + 38 = **약 270MB**(원본 1,884MB의 14%쯤). 정확한 값은 V12의 `build`가 낸다.

### 계획에 주는 뜻 (4장, V12)
- 4-2절의 "gzip으로 저장"은 효과가 크다. 저장 용량과 내려받는 바이트가 약 1/7이 된다.
- 6단계와 9단계의 차이가 0.6%라서 6단계를 쓴다.
- 목록은 종류별로 나누지 않아도 압축하면 0.32MB다. 4-3절의 "목록 나누기"는 받는 바이트보다 화면에서 푸는 시간(JSON 3.25MB) 때문에 할지 말지를 V12에서 다시 본다.

### 재현 명령
```
$env:PYTHONIOENCODING='utf-8'
python docs/game-modules/reports/GAME-V0/glb_gzip.py     # 약 20초
```
결과: `tests/tmp_game_v0/glb_gzip.json`(커밋하지 않음). `--assets <자료 폴더>`, `--out <json 경로>`.

### 못 잰 것
- Brotli, Draco·meshopt 같은 3D 전용 압축(표준 라이브러리에 없고, 화면 쪽 코드가 바뀌어야 한다).
- 브라우저가 gzip을 푸는 시간. 미리보기 PNG(게임이 쓰지 않는다).

## 5. 측정 4 — 30명일 때 게임 하나가 잡는 동시 요청

### 방법
- 다섯 게임 모두 클라이언트 코드를 읽어 표를 만들었다. donut과 eduworld-3d는 `load_probe.js`로 가짜 사용자 31명(교사 1 + 학생 30)을 직접 흉내 냈다(브라우저 없음, 127.0.0.1만, 학생마다 60초 측정).
- "동시 요청"은 **열려 있는 연결(SSE·WebSocket)과 아직 응답이 끝나지 않은 짧은 요청의 합**이다. 클라이언트 쪽에서 요청을 보낸 시각과 응답이 끝난 시각으로 센다(최대는 사건마다, 평균은 시간 가중).
- 로컬에는 관문이 없다. 짧은 요청이 몇 ms에 끝나므로 짧은 요청의 동시 수는 실제 관문(왕복 지연이 있음)보다 작게 나온다. 그래서 **추정 행**을 따로 둔다: 긴 연결 + (짧은 요청 초당 건수 × 지연 150ms). 추정 행은 잰 값이 아니다.
- 로컬 실행은 두 게임 모두 **독립 실행(LAN) 모드**로 했다. 서명 헤더 없이 돌고, donut은 127.0.0.1에 묶이게 했다(`-r` 보조 파일로 `0.0.0.0`을 `127.0.0.1`로 바꿈). 서버형(proxy) 모드의 15초 스트림 끊김은 EduWorld에서 **클라이언트가 같은 순서로 흉내 냈다**(0.5초 쉬고 `connect`{recover} → `state` → 새 스트림, `src/room.js`와 같은 순서). 이 흉내는 잰 값이지만 "서버가 끊는 것"이 아니라 "클라이언트가 끊는 것"이다.
- EduWorld는 `assets/`가 이 작업 폴더에 없어서 코드 폴더를 `tests/tmp_game_v0/eduworld-copy/`로 복사하고, 목록 파일 `assets/asset-catalog.json` 하나만 원본(`thinkgrow-school-apply`)에서 읽어 복사했다. 상태 파일은 `tests/tmp_game_v0/eduworld-data-*`에 썼다. 원본 폴더에는 쓰지 않았다.

### 5-1. 게임별 클라이언트 모델 (코드 읽기)
| 게임 | 오래 가는 연결 | 플레이 중 짧은 요청 | 재연결 | 근거 |
|---|---|---|---|---|
| alley8 | 클라이언트당 WebSocket 1 (`/ws/student`, 교사 `/ws/teacher`) | `GET /api/status` 1.8초마다 (멈추지 않음) → 학생 30명이면 초당 약 17건. 진행 보고는 WebSocket으로 보냄 | 학생: 자동 재접속 없음. 교사: 2.5초마다 재시도 | `학생용_프로그램/alley8/js/game.js` 1298행, `교사용_프로그램/alley8/js/teacher.js` 95행 |
| donut | 클라이언트당 SSE 1 (`/api/stream`) | `GET /api/status` 3.5초마다 (멈추지 않음), 답할 때마다 `POST /api/student/update` | `EventSource` 기본 재연결(서버가 끊지 않음, 연결 시간 제한 300초가 걸리면 그때 끊김) | `학생용_프로그램/donut/index.html` 323·414·720행 |
| pico | 클라이언트당 WebSocket 1 | `GET /api/status` 3.5초마다 (멈추지 않음) → 초당 약 9건. 스테이지 클리어는 WebSocket | 자동 재접속 없음 | `학생용_프로그램/pico/index.html` 452·488·512행 |
| edu-runner-3d | Socket.IO 클라이언트당 1. 기본 전송 순서라 처음 3~4건의 짧은 요청(긴 폴링)을 거쳐 WebSocket으로 올라감 | 문서·맵 1~2건(`/api/maps/…`), 게임 이벤트는 소켓으로 | Socket.IO 자동 재연결(1~5초 무작위 지연), 다시 `room:join` 보냄 | `교사용_프로그램/edu-runner-3d/public/js/game.js` 1633~1656행 |
| eduworld-3d | 클라이언트당 SSE 1 (`/api/events`, 서버가 100ms마다 전체 상태 한 조각). 서버형 경로에서는 **15초마다 서버가 끊음** | 이동하는 학생: `POST /api/command` 100ms마다 한 건씩(앞 요청이 끝나야 다음을 보냄). 교사: `GET /api/state` 1.5초마다 | 끊긴 뒤 0.5초 쉬고 `connect`+`state`+새 스트림 3건 (실패하면 지연이 8초까지 두 배씩) | `server.cjs`(`began>15000`), `src/room.js` 541~563·613행, `src/teacher.js` 61행 |

- Cloud Run 요청 시간 제한(지금 한도 300초) 때문에 WebSocket·SSE는 5분마다 끊긴다. 31명이 거의 같은 시각에 들어왔으면 재연결도 거의 같은 시각에 몰린다. 이 부분은 흉내 내지 않았다(계획 2-2절 6번).

### 5-2. 실측 (donut, EduWorld, 31명 = 교사 1 + 학생 30, 60초)
| 게임 / 장면 | 동시 요청 최대 | 동시 요청 평균 | 짧은 요청 동시 최대 | 짧은 요청 초당(평균/최대) | 연결당 초당 받은 바이트 |
|---|---|---|---|---|---|
| donut (학생 5초에 한 번 답함) | **35** | 31.0 | 4 | 14.5 / 25 | 약 0.9KB (학생 평균) |
| eduworld 수업 모드, 이동자 15명 | **47** | 37.8 | 46 | 82.7 / 169 | 약 52KB (학급 평균) |
| eduworld 최악, 30명 모두 이동 시도 | **62** | 44.7 | 49 | 168.1 / 316 | 약 54KB |
| eduworld 이동자 0명(30초) | 32 | 30.0 | 1 | 4.6 / 33 | 약 94KB, 연결당 초당 9조각, 한 조각 약 10.3KB |
| eduworld 이동자 5명(30초) | 37 | 32.5 | 21 | 31.9 / 74 | 약 53KB, 초당 5조각 |

- 추정(잰 값 아님, 지연 150ms 가정): donut 평균 약 33, EduWorld 15명 이동 평균 약 43, 최악 약 56.
- 입장 순간(학생 50ms 간격으로 입장)에는 donut·EduWorld 모두 최대 31(연결 31개 + 짧은 요청 1개 이하)이었다. 30명이 동시에 누르는 경우는 흉내 내지 않았다.
- eduworld 최악 장면에서 응답 403이 약 4,900건(전체의 절반)이다. 이동자 역할이 아닌 학생(안내자)의 `move`를 서버가 거절한 것이다. 요청은 그래도 서버를 지나므로 부하에는 넣었다.
- **서버(또는 이 흉내 프로그램)가 100ms 주기를 못 지킨다.** 이동자가 0명이면 연결당 초당 9조각이 나오지만, 이동자가 5명만 되어도 5조각, 15명이면 4.8조각으로 떨어진다. 원인이 EduWorld 서버(Node 한 스레드로 연결 31개에 10KB를 매번 JSON으로 만듦)인지 이 흉내 프로그램(같은 컴퓨터, 같은 Node 한 스레드)인지 가려내지 못했다. 실제 Cloud Run에서 다시 재야 한다.
- 이동자가 한 명이 초당 10번 보내면 분당 600건이다. EduWorld 서버에는 사용자당 분당 600건 제한(`rate('actor:'…,600)`)이 있다. 이번 측정은 서버가 느려서 도달하지 못했다(429 0건). 서버가 더 빠르면 키를 오래 누른 학생은 이 제한에 걸릴 수 있다. 확인하지 못했다.

### 5-3. 코드 읽기 추정 (alley8, pico, edu-runner-3d, 31명)
이 표는 **추정**이다. 실행하지 않았다.
| 게임 | 긴 연결 | 짧은 요청 초당 | 동시 요청 추정(지연 150ms) |
|---|---|---|---|
| alley8 | 31 | 약 17 | 약 34 |
| pico | 31 | 약 9 | 약 32 |
| edu-runner-3d | 31 | 평소 0, 연결·재연결 때만 학생당 3~4건 | 평소 약 31, 31명이 같은 시각에 재연결하면 일시적으로 60~100 가능(추정, 위 5분 끊김) |

### 5-4. 결론과 의견
- **31명일 때 동시 요청 최대값**(잰 값): donut 35, EduWorld 47(이동자 15명)~62(최악). 나머지 셋은 추정 32~35(edu-runner-3d는 재연결 순간 더 큼).
- **API 동시 80으로 몇 학급까지**: 같은 시각에 도는 학급만 센다. 한 학급이 EduWorld면 최대 47~62이므로 1학급(두 번째 학급이 들어오면 안 맞음). donut·alley8·pico면 32~35이므로 2학급(80 ÷ 35 ≈ 2.3). 교사 화면·앱 요청이 같은 80을 쓰므로 실제로는 이보다 적다. 지금도 같은 문제다(계획 위험 2).
- **계획의 상한 250에 대한 의견**: 이 상한은 3-4절 표 4번의 `resources.max_concurrency` 상한, 즉 **게임 서비스 하나**(교사 한 명)다. 한 학급에는 지금 상한 100으로 충분하다(최악 62). 한 교사가 학급을 여러 개 동시에 열면 서비스 하나가 합쳐서 받는다. 250이면 EduWorld는 4학급(250 ÷ 62), 나머지는 7학급(250 ÷ 35)까지 받는다. 따라서 **250은 맞다고 본다. 더 올릴 근거는 없다.** 다만 두 가지를 덧붙인다.
  1. 위 62는 "이동자 30명 모두 키를 계속 누름"인 최악이고, 서버가 100ms 주기를 못 지키는 환경에서 잰 값이다. 실제 Cloud Run에서는 짧은 요청 지연이 더 길어 동시 수가 더 커질 수 있다(추정 56은 지연 150ms 가정). V13 예행에서 다시 잰다.
  2. 풀어야 할 병목은 게임 서비스가 아니라 **API 쪽 80**이다. 모든 게임 연결이 API를 거치므로, 게임 서비스 상한을 250으로 올려도 API가 80이면 한두 학급에서 막힌다. API 동시 요청을 올리는 일(계획 5장 V13)을 250 상한과 같이 해야 의미가 있다. 어떤 값이 적당한지는 이번 측정만으로 정하지 못한다(학교 한 곳에서 동시에 도는 학급 수를 모른다).
- 위험 8("초당 300건")은 새 요청이 아니라 열린 연결 위의 조각이라 **동시 요청 수에는 영향이 없다**(1절). 문제는 바이트다(학급당 약 2.9MB/s, 수업 한 시간이면 약 10GB). 간격을 늘리면 줄어든다(예: 200ms면 절반).

### 재현 명령
```
# PowerShell (저장소 루트에서). playwright는 필요 없다. 외부 패키지를 쓰지 않는다.
node docs/game-modules/reports/GAME-V0/load_probe.js                      # donut + eduworld 두 장면, 약 4분
node docs/game-modules/reports/GAME-V0/load_probe.js --games donut --seconds 30
node docs/game-modules/reports/GAME-V0/load_probe.js --games eduworld --seconds 30 --scenarios idle-0-movers:0,runners-5:5
# 옵션: --repo <저장소 루트>, --students 30, --eduworld-sse-cycle-ms 15000 (0이면 끊김 흉내 끔),
#       --gateway-latency-ms 150, --eduworld-source <assets/asset-catalog.json이 있는 eduworld 폴더>
```
결과: `tests/tmp_game_v0/load_probe.json`(커밋하지 않음). 시작할 때 `tests/tmp_game_v0/eduworld-copy/`를 한 번 만들고, 끝나면 자기가 띄운 엔진 프로세스를 모두 끈다.
숫자는 컴퓨터 성능에 따라 달라진다. 특히 EduWorld의 "초당 조각 수"와 짧은 요청 수는 같은 컴퓨터에서 흉내 프로그램과 서버가 CPU를 나눠 쓰는 영향이 있다.

### 못 잰 것, 하지 않은 것
- alley8·pico·edu-runner-3d 실행(코드 읽기 추정으로 남김). 시간 문제가 아니라 범위를 donut·EduWorld에 두라는 카드 지시를 따랐다.
- 서명 헤더가 붙는 서버형(proxy) 실행과 실제 관문·Cloud Run 지연. 학생 기기(브라우저) 부하와 Wi-Fi.
- 30명이 한꺼번에 입장하는 순간, 5분 요청 시간 제한 때문에 31명이 함께 재연결하는 순간.
- 학생의 실제 답 속도(donut은 5초에 한 번을 가정했다), 키를 계속 누르는 비율(EduWorld는 100%로 가정).
- EduWorld 탐험(explore) 모드(건물 안 이동). 수업(lesson) 모드 기본 수업만 시험했다.

## 6. 환경
- OS: Windows 11 Home 10.0.26200. 날짜: 2026-11-20.
- Node v24.16.0. Python 3.12.9(측정 1·4는 쓰지 않음).
- Playwright 1.64.0(`thinkgrow-school-apply\node_modules`). Chromium 156.0.8078.4(`chromium-1248`), Firefox 157.0(`firefox-1555`), WebKit 27.2(`webkit-2370`, Safari 아님).
- 기준 커밋: `805c2c3f`(`task/GSPLIT-plan`). 작업 브랜치 `task/GAME-V0-sonnet`.
