# 게임 전용 사이트(게임 출처) 만들기·배포·되돌리기

대상: 계획서 `docs/game-modules/game-platform-plan-2026-11-15.md` S1(게임 전용 출처)·S3(강한 CSP).
코드와 설정은 저장소에 준비되어 있습니다. **사이트 만들기와 배포는 사용자가 직접** 합니다.

## 무엇이 바뀌나

| 사이트 | 내용 | 바뀌는 점 |
|---|---|---|
| 앱 사이트 `schoolclassscorecheck` | 앱 화면과 API. 기본 게임 복사본(`/play/<4개>/**`, `/games/**`)과 옛 쿠키 SDK(`/game_sdk.js`)는 T5에서 지웠습니다 | 복사본 없음 |
| 게임 사이트 `games-<프로젝트>` (새로 만듦) | **`404.html` 하나만**(스크립트 없음, "게임 주소가 올바르지 않습니다."). 게임 콘텐츠는 `/api/games/*/content/**` rewrite로 API가 내보냅니다 | 강한 CSP, 앱 쿠키·앱 화면 없음 |

- 게임 사이트 파일은 `python scripts/firebase_prepare.py`가 `dist/firebase/games-hosting/`에 따로 만듭니다.
  이제 이 폴더에는 `404.html` 한 개만 있고(T5 전에는 정적 게임 복사본과 helper 스크립트가 있었습니다), 앱 페이지·앱 스크립트는 들어가지 않습니다(빌드와 테스트가 검사함).
- 게임 사이트 응답 헤더(모든 경로):
  - `Content-Security-Policy: sandbox allow-scripts allow-forms; default-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'none'; frame-ancestors <앱 출처>; object-src 'none'; base-uri 'none'`
  - `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-cache`
  - `Access-Control-Allow-Origin: *` (샌드박스 페이지는 출처가 `null`이라, 게임 자신의 `type="module" crossorigin` 스크립트를 받으려면 필요)
- 샌드박스 페이지(`allow-same-origin` 없음)는 출처가 항상 `"null"`입니다. 그래서 S2·R의 실행 셸은 게임이 보낸 `postMessage`를
  `event.origin`으로 확인할 수 **없고**, `event.source === iframe.contentWindow`(자기가 띄운 iframe인지)로 확인해야 합니다.
  셸이 게임에 답할 때도 대상 출처를 지정할 수 없어 `'*'`로 보내므로, 답에는 세션 같은 오래가는 비밀을 넣지 않고 짧은 실행 토큰만 넣습니다.
- 게임 사이트 응답의 `Access-Control-Allow-Origin: *`은 빼면 안 됩니다. 출처가 `null`인 페이지에서 게임 자신의
  `<script type="module" crossorigin>`이 CORS 요청이 되어, 이 헤더가 없으면 게임이 실행되지 않습니다(테스트가 확인함).
- 학생 실행 화면(`game-play.html`)은 게임 제품(업로드 게임과 기본 게임 6개)의 콘텐츠 경로만 띄웁니다. 게임 사이트 주소가 설정되어 있으면 그 주소로, 아니면 앱 출처에서 같은 강한 CSP로 띄웁니다.

## 설정 파일 하나: `cloud/game_origin.json`

```json
"production": {
  "app_site": "schoolclassscorecheck",
  "game_site": "games-<프로젝트>",
  "app_origins": ["https://schoolclassscorecheck.web.app"]
},
"local": { "app_site": "demo-think-grow", "game_site": "games-demo-think-grow",
           "app_origins": ["http://127.0.0.1:5100", "http://localhost:5100"] }
```

- `app_origins`: 게임을 iframe으로 띄울 수 있는 앱 주소(`frame-ancestors`). 맨 앞 값은 게임의 "← 학생 배움터" 버튼이 돌아갈 기본 주소입니다.
- 값을 바꾸면 반드시 아래 명령으로 두 Firebase 설정을 다시 만듭니다. 손으로 `firebase*.json`의 헤더를 고치지 않습니다.

```powershell
python scripts/game_origin.py --write
python scripts/game_origin.py --check
```

`--check`는 설정과 두 파일이 어긋나면 실패합니다(테스트도 같은 검사를 함).

## 1. Firebase 콘솔에서 게임 사이트 만들기

1. Firebase 콘솔 → 프로젝트 `schoolclassscorecheck` → **Hosting** → 아래쪽 **고급** 영역의 **다른 사이트 추가**.
2. 사이트 ID 입력. 권장: `games-<프로젝트 ID>` 형태 (예: `games-schoolclassscorecheck`).
   - 사이트 ID는 전 세계에서 하나뿐이어야 해서, 이미 쓰이고 있으면 콘솔이 거절합니다. 그때는 다른 이름(`games-…-2` 등)을 고릅니다.
   - 이 단계에서는 아무것도 배포되지 않습니다. 새 사이트 주소는 `https://<사이트 ID>.web.app`입니다.
3. 커스텀 도메인은 쓰지 않습니다(게임 출처는 `*.web.app`으로 충분).

> CLI로 만들 수도 있습니다: `firebase.cmd hosting:sites:create <사이트 ID> --project schoolclassscorecheck`

## 2. 사이트 ID(대상) 설정

`firebase.production.json`의 게임 항목은 `site` 값으로 사이트를 고릅니다(따로 `firebase target:apply`는 필요 없음).

1. `cloud/game_origin.json`의 `production.game_site`를 1단계에서 만든 사이트 ID로 바꿉니다.
2. `python scripts/game_origin.py --write` → `firebase.production.json`의 게임 항목 `site`가 바뀝니다.
3. 자리표시자(`games-<프로젝트>`)가 남아 있으면 게임 사이트 배포 명령이 실패합니다(의도된 안전장치).

## 3. 앱 출처 값 설정

- 지금 앱 주소는 `https://schoolclassscorecheck.web.app` 하나입니다(`firebaseapp.com` 주소는 앱이 `web.app`으로 옮겨 보냄).
- 커스텀 도메인을 추가했다면 `production.app_origins`에 `https://…` 형태로 **출처만**(경로·끝 `/` 없이) 추가하고 `--write`를 다시 실행합니다.
- 로컬 미리보기 출처(`local.app_origins`)는 에뮬레이터 앱 사이트(포트 5100)용이며, 운영 설정에는 들어가지 않습니다.

## 4. 빌드와 배포 순서

1. 변경 확인 (로컬):
   ```powershell
   python scripts/game_origin.py --check
   $env:PYTHONUTF8=1; python -B -m unittest discover -s tests -p test_game_sandbox_policy.py
   node tests/run_game_sandbox_browser.js
   ```
2. 빌드: `python scripts/firebase_prepare.py` → `dist/firebase/hosting`(앱) + `dist/firebase/games-hosting`(게임).
   온라인 준비본(`scripts/prepare_online_release.py`)을 쓰면 준비본 폴더의 `firebase/games-hosting`과 `firebase.production.json`을 씁니다.
3. **게임 사이트 먼저** 배포 (앱은 아직 게임 사이트를 쓰지 않으므로 학생 화면에 영향 없음):
   ```powershell
   firebase.cmd deploy --only hosting:<게임 사이트 ID> --config firebase.production.json --project schoolclassscorecheck
   ```
4. 5장의 curl 확인을 통과한 뒤에만 앱 사이트를 배포합니다. 앱 사이트 배포는 이제 **사이트를 지정**합니다:
   ```powershell
   firebase.cmd deploy --only hosting:schoolclassscorecheck --config firebase.production.json --project schoolclassscorecheck
   ```
   `--only hosting`만 쓰면 두 사이트가 함께 배포되니, 습관적으로 사이트를 붙입니다.
5. S2(실행 셸이 게임 사이트를 띄우도록 전환)는 별도 PR·별도 배포입니다.

## 5. curl로 헤더 확인

```powershell
curl.exe -sI https://<게임 사이트 ID>.web.app/404.html
curl.exe -s -o NUL -w "%{http_code}`n" https://<게임 사이트 ID>.web.app/play/drawer-sort/index.html
```

확인할 것:
- `HTTP/… 200`
- `content-security-policy:`가 위 값과 같고, `sandbox allow-scripts allow-forms`로 시작하며 `allow-same-origin`이 **없음**
- `frame-ancestors https://schoolclassscorecheck.web.app` (설정한 앱 출처만)
- `connect-src 'none'`, `script-src 'self'`
- `x-content-type-options: nosniff`, `referrer-policy: no-referrer`
- 앱 페이지가 없는지: 아래는 **404**여야 합니다.
  ```powershell
  curl.exe -s -o NUL -w "%{http_code}`n" https://<게임 사이트 ID>.web.app/학생용_프로그램/essay.html
  curl.exe -s -o NUL -w "%{http_code}`n" https://<게임 사이트 ID>.web.app/game_sdk.js
  ```
- 앱 사이트에 복사본이 없는지: `curl.exe -s -o NUL -w "%{http_code}`n" https://schoolclassscorecheck.web.app/play/drawer-sort/index.html`가 **404**여야 합니다(`/games/fraction_blitz/index.html`, `/game_sdk.js`도 404).

브라우저 확인(선택): 학급에서 기본 게임 하나를 열고 학생 화면이 게임 사이트에서 뜨는지, 개발자 도구 콘솔에 CSP 위반이 게임 동작을 막지 않는지 봅니다.
외부 글꼴(Google Fonts)은 새 CSP에서 막혀 기본 글꼴로 보일 수 있습니다(T단계에서 글꼴을 패키지에 넣음).

## 업로드 게임 콘텐츠도 게임 사이트에서 (GAME-TP)

- 게임 사이트(운영 설정 `firebase.production.json`의 게임 항목)에 rewrite가 **하나** 있습니다:
  `/api/games/*/content/**` → 앱 사이트 `/api/**`와 같은 Cloud Run 서비스. 서비스 이름은 `scripts/game_origin.py`가 앱 사이트 `/api/**` rewrite에서 복사하므로 `--write`만 다시 실행하면 따라갑니다(못 찾으면 오류로 끝남).
  - 게임 사이트는 이 경로**만** API로 넘깁니다. 그 밖의 `/api/**`는 게임 사이트에서 404입니다.
  - 콘텐츠는 쿠키가 아니라 경로 안의 입장권(grant)으로 확인하므로, 게임 사이트 출처에서 불러도 됩니다.
  - 로컬 `cloud/firebase.json`에는 넣지 않습니다(로컬에는 Cloud Run이 없음).
- 실행 셸(`game-play.js`)은 게임 사이트 주소가 정해져 있으면(`GAME_ORIGIN`이 null이 아니면) 업로드 게임도 `<게임 사이트>/api/games/<id>/content/g/<입장권>/…`로 `sandbox="allow-scripts allow-forms"` iframe에 띄웁니다. 주소가 없으면 지금처럼 앱 출처에서 띄웁니다.
- 콘텐츠 응답 헤더(`cloud/game_routes.py` `game_content_headers`)는 게임 사이트와 같은 강한 정책입니다:
  `sandbox allow-scripts allow-forms; default-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'none'; frame-ancestors <앱 출처>; object-src 'none'; base-uri 'none'`
  (`frame-ancestors`는 서버 설정 `public_origin`. 형식이 틀리면 `'none'`).
- **주의: 이미 승인된 업로드 게임 중 인라인 스크립트(`<script>코드</script>`, `onclick=`, `javascript:`)가 있는 것은 이 배포 뒤 돌지 않습니다.**
  강한 CSP가 인라인 코드를 막기 때문입니다. 새로 제출·설치하는 패키지는 인라인 스크립트가 있으면 `INLINE_SCRIPT_NOT_ALLOWED`(400)로 거부되지만,
  이미 승인된 버전과 설치본은 다시 검사하지 않습니다. 해당 제작자에게 스크립트를 `.js` 파일로 빼서 **다시 올리도록** 안내해야 합니다.
- 배포 확인: 입장권 경로를 하나 받아 `curl.exe -sI https://<게임 사이트 ID>.web.app/api/games/<게임 ID>/content/g/<입장권>/index.html`로
  위 CSP와 `frame-ancestors https://schoolclassscorecheck.web.app`을 확인합니다.

## 6. 되돌리기

- 게임 사이트만 되돌리기: Firebase 콘솔 → Hosting → 게임 사이트 → **출시 기록**에서 이전 버전의 메뉴 → **롤백**.
  (Firebase CLI 15.19.1에는 롤백 명령이 없어 콘솔에서 합니다.)
- 게임 사이트를 아예 내리기: `firebase.cmd hosting:disable --site <게임 사이트 ID> --project schoolclassscorecheck`
  → 그 주소가 404가 됩니다. 앱 사이트는 영향 없지만, 게임 사이트 주소를 쓰는 제품 게임은 앱 출처 경로로 돕니다(`game-origin-config.mjs`가 null일 때와 같음).
- 앱 사이트 배포 뒤 문제가 생기면: 앱 사이트 출시 기록에서 이전 버전으로 롤백. 이번 변경은 앱 사이트 내용을 바꾸지 않습니다.
- 설정 되돌리기: 이 PR을 되돌리면(`git revert`) `firebase.production.json`이 사이트 하나짜리로 돌아갑니다. 게임 사이트 자체는 콘솔에 남으니 필요하면 위 `hosting:disable`.

## 7. 로컬 에뮬레이터

- `cloud/firebase.json`도 사이트 두 개입니다. 에뮬레이터는 앱 사이트를 `http://127.0.0.1:5100`, 게임 사이트를 그 다음 빈 포트(보통 `http://127.0.0.1:5105`)에 띄웁니다.
- 게임 사이트의 `frame-ancestors`는 로컬 앱 출처(`127.0.0.1:5100`, `localhost:5100`)만 허용합니다.
- `node tests/run_game_sandbox_browser.js`는 에뮬레이터 없이, 앱 출처와 게임 출처를 서로 다른 로컬 포트로 띄워 같은 헤더로 확인합니다.

- 앱 화면 게시 스크립트(`scripts/publish_branch_web_ui.py`)는 운영 Hosting 설정을 그대로 두므로, 설정의 `/play/**` 헤더 블록은 남습니다. 파일이 없어서 해는 없으며, 설정 정리는 별도 작업입니다.
