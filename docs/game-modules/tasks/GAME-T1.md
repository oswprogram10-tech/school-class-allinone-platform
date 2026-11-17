# GAME-T1 — drawer-sort를 게임 저장소 패키지로 옮겨 전 과정 통과

관련 계획: `docs/game-modules/game-platform-plan-2026-11-15.md` 7장 T 1번(한 개 먼저: drawer-sort).
앞 작업: GAME-TP(manifest 받기, 업로드 게임 강한 CSP, 게임 사이트 rewrite). 게임 저장소 `oswprogram10-tech/thinkgrow-games`(SDK v1, 패키저, 가짜 실행 화면).

이 카드는 **저장소 두 곳**을 고친다. 작업 폴더 두 개를 Opus가 만들어 알려 준다.
- 게임 저장소 작업 폴더(브랜치 `task/GAME-T1-sonnet`): 게임 소스, 빌드, 패키지
- 앱 저장소 작업 폴더(브랜치 `task/GAME-T1-sonnet`): 패키지로 전 과정을 확인하는 테스트

## 목표
1. drawer-sort가 게임 저장소의 패키지(zip)가 된다. 강한 CSP와 sandbox 아래에서 돌고, SDK로 진행도와 결과를 보낸다.
2. 앱에서 그 패키지가 제출 → 검사 → 검토·승인 → 설치 → 방 열기 → 학생 실행(게임 사이트) → 결과 저장 → 교사 결과 보기 → 회수까지 통과한다. 이것을 테스트로 확인한다.
3. 앱의 기본 게임 drawer-sort(`/play/drawer-sort/`, `BUILTIN_GAMES`)는 **그대로 둔다**. 6개가 모두 옮겨진 뒤 바꾼다(계획 7장 4번).

## 지금 상태 (코드로 확인함)
- 소스: 앱 저장소 `게임_서버/source_games/drawer-sort/` (React 18 + Vite 6 + Tailwind 3, `vite.config.ts`에 `base: './'`).
  - 빌드본: `서버/installed_modules/drawer-sort/`(약 640KB). 앱 `/play/drawer-sort/`는 이것을 복사하고, 저장소 대체 스크립트와 나가기 링크를 넣은 것이다.
- `index.html`이 Google Fonts(`fonts.googleapis.com`)를 부른다.
  - 앱 `/play/**` CSP(`default-src 'self' …`)에서도 이미 막혀 있다. 그래서 지금도 시스템 글꼴로 보인다.
  - 게임 저장소 패키저는 외부 주소를 거부한다.
- 게임은 네트워크·저장소를 쓰지 않는다(`localStorage`·`fetch` 없음). 결과도 어디에도 보내지 않는다.
- 첫 화면은 `viewMode='DASHBOARD'`(교사용 대시보드: 참여 코드·QR, 단계 편집기 `TeacherCMS`, 학생 참여 창). 단계를 고르면 `GAME`으로 간다.
- 단계를 깨면 `checkStageClear`가 `stageProgress[stage_id]`에 별 1~2개를 남긴다. 단계 수는 `STAGES_DATA.length`.
- 게임 저장소 규칙:
  - `games/<id>/` 폴더 전체가 패키지가 된다(점 파일·`node_modules`만 빠짐).
  - manifest 원본 형식은 `tools/manifest.schema.json`. id는 `^[a-z0-9][a-z0-9_-]{1,31}$`.
  - 패키저(`tools/package.js`)가 SDK 파일 `thinkgrow-game-sdk.js`를 패키지 맨 위에 넣고, 앱 호환 필드를 더한다. 인라인 스크립트, `javascript:`, 외부 주소는 패키저가 거부한다(`tools/lib/content-rules.js`).
- 앱 쪽:
  - 기본 게임 id(`drawer-sort`)로는 제출할 수 없다(`BUILTIN_CANNOT_BE_REPLACED`, 그대로 둠).
  - 업로드 게임은 `/api/games/<id>/content/g/<grant>/…`로 나간다. 게임 사이트 주소가 있으면 셸이 게임 사이트에서 sandbox로 띄운다(GAME-TP).

## 범위 밖 (건드리지 말 것)
- 앱의 `/play/drawer-sort/`, `서버/installed_modules/drawer-sort/`, `게임_서버/source_games/drawer-sort/`, `BUILTIN_GAMES` 항목.
- 다른 5개 게임.
- SDK 자체(`sdk/`), 메시지 스키마, 앱 셸(`game-play.js`, `game-shell-core.mjs`), 서버 API. 고칠 곳이 보이면 고치지 말고 보고한다.
- 게임 저장(save/load).
- 배포, 실제 업로드.

## 구현 결정

### A. 게임 저장소

#### A1. 폴더 구조
- 소스 `sources/drawer-sort/`: 앱 저장소 `게임_서버/source_games/drawer-sort/`를 복사한다. `node_modules`, `dist`, `게임_실행하기.bat`은 빼고, `package-lock.json`은 넣는다.
- 빌드본 `games/drawer-sort/`: Vite 빌드 결과와 `manifest.json`. 빌드본도 커밋한다(빌드 없이 같은 패키지를 다시 만들 수 있게).
- `tools/build-source.js <이름>`(새 파일)이 하는 일:
  - `sources/<이름>`에서 `npm ci`와 `npm run build`를 돌린다.
  - `games/<id>/`에서 `manifest.json`을 뺀 나머지를 지우고, `dist/` 내용을 복사한다.
  - `package.json` scripts에 `"build:source": "node tools/build-source.js"`를 더한다.
- `.gitignore`에 `sources/*/node_modules`, `sources/*/dist`를 더한다.
- README 구성 표와 빠른 시작에 `sources/`와 `npm run build:source -- drawer-sort`를 적는다.

#### A2. manifest (`games/drawer-sort/manifest.json`)
```json
{"id":"tg-drawer-sort","name":"정리 퍼즐","version":"1.0.0","entry":"index.html","sdk":"1",
 "permissions":["result","progress"],"author":"ThinkGrow",
 "description":"물건과 낱말을 살펴보고 규칙에 맞게 분류하며 관찰력과 어휘력을 기르는 단계형 퍼즐입니다.",
 "category":"국어/창의"}
```
id는 기본 게임과 겹치지 않게 `tg-` 접두사를 쓴다. 나머지 5개도 같은 규칙(`tg-<원래 id>`, `_`는 `-`로).

#### A3. CSP에 맞추기
- `index.html`에서 Google Fonts `<link>` 3줄을 지운다. Tailwind 설정의 글꼴 목록 끝에 시스템 글꼴(`"Malgun Gothic"`, `"Apple SD Gothic Neo"`, `sans-serif`)이 있는지 확인하고, 없으면 더한다(지금 화면과 같게 보이게).
- 빌드본에 인라인 스크립트나 외부 주소가 없어야 한다. `npm run package -- games/drawer-sort`가 통과해야 한다.
- 파비콘 `data:` SVG는 그대로 둔다(`default-src … data:` 허용).
- `alert`/`confirm`/`window.open`을 쓰는 곳이 있으면 화면 안의 안내로 바꾼다. sandbox에서는 동작하지 않는다.

#### A4. SDK 연결 (`sources/drawer-sort/src/thinkgrow.ts`, 새 파일)
- SDK는 번들에 넣지 않는다. 패키지 맨 위의 `thinkgrow-game-sdk.js`를 실행 때 불러온다.
  - `import(/* @vite-ignore */ new URL('thinkgrow-game-sdk.js', document.baseURI).href)`
  - 불러오기나 `ready()`가 실패하거나 시간이 넘으면(셸 없음: Vite 개발 서버, 파일로 열기) **SDK 없이** 지금처럼 동작한다.
- 내보낼 것(모두 실패해도 예외를 밖으로 던지지 않는다):
  - `connect(): Promise<{mode: string} | null>`
  - `progress(cleared: number, total: number, stageId: string)` → `reportProgress(cleared/total, stageId)`
  - `finish(score, maxScore, cleared, total, durationMs)` → `submitResult({score, maxScore, correct: cleared, total, durationMs})`. 그다음 `exit('completed')`. 한 번만 보낸다(두 번째 호출은 무시).
  - `onEnd(fn)` → 교사가 끝냈을 때 화면에 "선생님이 게임을 끝냈습니다"를 띄울 수 있게 넘긴다.
- `App.tsx` 바꿀 곳:
  - 시작할 때 `connect()`. 결과가 있고 `mode==='play'`이면(학생 실행):
    - 첫 화면을 `GAME`(첫 단계)으로 둔다.
    - 교사용 화면(대시보드로 돌아가기, `TeacherCMS`, 참여 코드·QR, 학생 참여 창)을 숨긴다.
  - SDK가 없으면 지금 동작 그대로.
  - 단계를 깰 때(`checkStageClear`에서 처음 깬 단계일 때): `progress(깬 단계 수, 전체 단계 수, stage_id)`.
  - 결과 점수
    - score = 모든 단계 별 합
    - maxScore = 2 × 전체 단계 수
    - correct = 깬 단계 수
    - total = 전체 단계 수
    - durationMs = 시작부터 지금까지
  - 결과를 보내는 때:
    - 모든 단계를 깼을 때 자동으로
    - 학생 실행일 때 상단 HUD에 보이는 "게임 끝내기" 버튼을 눌렀을 때(확인 창 없이, 화면 안의 "결과를 보냈습니다" 안내 뒤 `exit`)
  - 점수 계산은 순수 함수(`src/result.ts`)로 둔다.

#### A5. 테스트 (게임 저장소, `node --test`)
- `tests/drawer-sort.test.js`(새 파일)
  - `games/drawer-sort`가 manifest 검사와 패키지 빌드를 통과한다.
  - 빌드본 HTML에 인라인 스크립트나 외부 주소가 없다.
  - zip 안에 `thinkgrow-game-sdk.js`가 있다.
- 점수 계산 순수 함수 테스트: `sources/drawer-sort` 안에서 `node --test`로 돌릴 수 있게 `.mjs`로 둔다. 또는 빌드 없이 확인할 수 있게 `result.ts`를 JS 모듈로 둔다. 어느 쪽이든 `npm test`에서 돈다.
  - 빈 진행
  - 일부 단계
  - 모든 단계, 별 2개 섞임
- 브라우저(`browser:` 접두사, `TG_SKIP_BROWSER=1`이면 건너뜀). 가짜 실행 화면에서 zip을 띄운다. 확인할 것:
  - 게임이 `ready`를 보낸다.
  - 첫 화면이 게임 화면이고, 교사 대시보드 문구가 없다.
  - 콘솔에 CSP 위반이나 페이지 오류가 없다.
  - "게임 끝내기"를 누르면 `result`(score 0, maxScore=2×단계 수, correct 0)와 `exit`가 셸에 닿는다.

### B. 앱 저장소

#### B1. 패키지로 전 과정 확인 (`tests/test_game_package_e2e.py`, 새 파일, 에뮬레이터 필요)
- 패키지 zip 경로는 환경변수 `THINKGROW_GAME_PACKAGE`에서 받는다. 없으면 테스트 전체를 skip한다. 앱 CI는 게임 저장소에 기대지 않는다.
- 순서는 기존 테스트 도우미(`test_firebase_game_submissions.py`, `test_game_products.py`, `test_game_sdk_bridge.py`, `test_game_tp.py`)를 본떠 서비스 계층으로 진행한다.
  1. 교사가 zip을 제출한다.
  2. 검사를 통과한다. 검사 도구는 기존 테스트처럼 가짜로 둔다.
  3. 관리자가 승인한다.
  4. 교사가 설치하고 학급에 방을 연다.
  5. 학생이 참가해 입장권을 받는다. 입장권 경로로 콘텐츠 `index.html`과 JS 파일 하나를 받는다. 응답 헤더에 강한 CSP가 있는지 본다.
  6. `play-session` → `sdk-progress` → `sdk-result`. 교사 `sdk-results`에 그 결과가 보인다.
  7. 관리자가 그 버전을 회수한다. 같은 입장권의 콘텐츠 요청이 막히고, 새 실행도 막힌다.
- manifest의 `sdk_major==1`, `sdk_permissions==["result","progress"]`가 버전 문서에 남는지 본다.

#### B2. 브라우저: 패키지를 게임 사이트로 띄우기 (`tests/run_game_package_browser.js <zip>`, 새 파일)
- `tests/run_game_sandbox_browser.js`의 가짜 앱·게임 출처 서버를 재사용한다. 필요하면 함수로 빼서 공유하고, 기존 확인은 그대로 둔다.
  - 가짜 게임 출처는 zip 내용을 `/api/games/<id>/content/g/<token>/…`로 내보낸다. 헤더는 `game_content_headers`와 같은 값이다.
  - 셸 playTarget은 그 경로다.
- 확인할 것:
  - iframe이 게임 출처에서 sandbox로 뜬다.
  - 프레임 안 `#root`가 비어 있지 않다.
  - 프레임 콘솔에 CSP 위반이나 오류가 없다.
  - 선택 인자 `--click "<버튼 글자>"`가 있으면 그 버튼을 누른다. 그러면 가짜 `sdk-result`에 결과가 닿고, 셸이 "게임을 마쳤습니다"를 보인다.
- 인자가 없으면 사용법을 출력하고 0이 아닌 코드로 끝난다. 앱 CI 목록에는 넣지 않는다(게임 저장소 zip이 필요).
- 스크린샷 하나를 `tmp/`(gitignored)에 남긴다. 나중에 화면 판정 시험에 쓴다.

## 완료 조건
- 게임 저장소: `npm test`가 통과한다(브라우저 포함). `npm run package -- games/drawer-sort`가 `dist/tg-drawer-sort-1.0.0.zip`을 만든다.
- 앱 저장소: 그 zip으로 다음이 통과한다.
  - `THINKGROW_GAME_PACKAGE=<zip>`과 에뮬레이터로 `tests/test_game_package_e2e.py`
  - `node tests/run_game_package_browser.js <zip> --click "게임 끝내기"`
- 앱 기존 검사 `test_game_tp.py`, `test_game_sandbox_policy.py`, `run_game_sandbox_browser.js`가 그대로 통과한다.
- 보고에 다음을 적는다.
  - 빌드본 크기, zip 크기
  - 화면이 지금 앱 `/play/drawer-sort/`와 달라진 점(글꼴 등)

## 작업 규칙
- 게임 저장소 `npm ci`·`npm run build`에 필요한 npm 패키지 설치는 해도 된다. 새 의존성은 더하지 않는다.
- 커밋
  - 게임 저장소 커밋 1: A1·A2·A3. 소스 복사, 빌드 도구, 빌드본.
  - 게임 저장소 커밋 2: A4·A5. SDK 연결과 테스트, 빌드본 갱신.
  - 앱 저장소 커밋 1: B1·B2와 이 카드.
- 테스트 실행
  - `PYTHONUTF8=1 python -B -m unittest discover -s tests -p <파일>.py`
  - 에뮬레이터: `npx --no-install firebase emulators:exec --config cloud/firebase.json --project demo-think-grow --only auth,firestore,storage --non-interactive "<명령>"`
    - 포트 8085·9099·9199·9150이 쓰이고 있으면 기다렸다 다시 시도한다. 그래도 막히면 `cloud/` 안에 포트만 바꾼 임시 설정 파일을 만들어 쓰고, 끝나면 지운다(커밋하지 않음).
    - 에뮬레이터를 띄운 명령이 비정상으로 끝나면 남은 java 프로세스를 보고에 적는다.
- 커밋 작성자·커미터: `oswprogram10-tech` / `252700324+oswprogram10-tech@users.noreply.github.com`
  - 전역 git 설정이 gmail이므로 `GIT_AUTHOR_*`·`GIT_COMMITTER_*` 환경변수를 함께 준다.
- 푸시·병합·브랜치 전환은 하지 않는다.
