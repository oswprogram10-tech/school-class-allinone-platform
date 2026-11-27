# LOADFEEL — 로딩 중 표시와 화면 바뀜 없애기 (2026-11-27)

## 왜

실서버(Hosting)에서 0.05초 간격으로 화면을 기록했더니, 세 곳에서 "옛 화면 → 새 화면"으로 바뀌어 보이거나, 아무 표시 없이 빈 화면으로 기다렸다. 사용자 요청: 세 곳을 고치고, 로딩하는 동안 **돌아가는 로딩 아이콘이나 로딩 화면**을 보여 로딩 중임을 알 수 있게 한다.

기록(1280×800, 로그인한 교사, 새로고침):

| 화면 | 기록 |
|---|---|
| 교사 대시보드 `교사용_프로그램/essay.html` | 0.3초 '교사 배움터를 준비하고 있습니다'(아이콘 없음) → 7.5초 안내가 사라지며 대시보드(남색 단색 배경, 불투명 카드) → 8.1초에야 들판 장면 만들기 시작 → 9.6초 들판 배경 + 유리 카드로 바뀜 |
| 게임 관제실 `cloud/site/cloud-games.html` | 0.4~5.7초 검은 빈 화면(표시 없음) → 5.7초 옛 목록 화면('수업 운영', '현재 열린 방')이 0.25초 보임 → 5.95초 복도 메뉴만 → 7.0초 3D 복도 |
| 마켓플레이스 `cloud/site/marketplace.html` | 0.55초 머리글 → 2.8초까지 빈칸 → 줄이 하나씩 끼어들고, 3.2초에 맨 위 줄이 '새로 올라온 문항'→'새 게임'으로 밀림 |

원인:
- 대시보드: 새로고침·같은 날 두 번째 로그인은 `finishLoginView()`(`학생용_프로그램/essay.js` 157줄)에서 `TeacherMeadow.resume()`을 부른 뒤에야 three.js·장면·날씨를 받기 시작한다. 그 사이 `teacher-meadow-on`이 없어 배경과 카드 모양이 다르다.
- 게임 관제실: `games-hall.js` `boot()`(686~702줄)가 `ops.whenReady()` 뒤 `hall-pending`을 먼저 걷고 `hall.enter()`를 부른다. 그 틈에 `#dashboard`(옛 목록)가 드러난다. 복도 장면 `import('/games-corridor.js')`도 그 뒤에야 시작한다.
- 마켓플레이스: `searchRows()`(`marketplace.js` 641줄)가 줄마다 따로 채우고, 실패·빈 줄을 그때그때 숨겨서 줄 순서가 밀린다. 첫 검색 전 빈칸에는 표시가 없다.

## 할 일

### 0. 공통 로딩 표시

- 새 파일 `학생용_프로그램/loading-spinner.css` (Hosting에는 `학생용_프로그램` 폴더가 그대로 복사된다).
  - `.tg-spinner`: 원형 고리가 도는 아이콘(지름 28px 기본, `--tg-spinner-size`로 조절). `border` 색은 `currentColor`와 반투명 `color-mix` 또는 CSS 변수로 — **고정 `rgb()`/`rgba()`/`#hex` 색을 새로 쓰지 않는다**(기존 고정색 검사 시험이 있다). 0.9초 한 바퀴, `linear infinite`.
  - `.tg-loading`: 가운데 정렬 묶음(아이콘 + 안내 문장). 전체 화면용 `.tg-loading--screen`(fixed, inset 0, 배경은 그 페이지 변수), 칸 안용 `.tg-loading--inline`.
  - `@media (prefers-reduced-motion: reduce)`: 회전 대신 천천히 밝아졌다 어두워지기(2초) — 움직임이 아주 작게 남아 로딩 중임은 알 수 있게.
  - 고대비(`body.theme-high-contrast`)에서도 보이게 `currentColor` 기반.
- 마크업 규칙: 묶음에 `role="status"` `aria-live="polite"`, 아이콘에 `aria-hidden="true"`, 문장은 화면에 보이는 한국어(예: "불러오는 중입니다").
- 세 페이지에서 링크: `교사용_프로그램/essay.html`, `cloud/site/cloud-games.html`, `cloud/site/marketplace.html`. LAN 서버(`서버/start_server.py`)와 릴리스 묶음이 이 파일을 함께 내보내는지 확인하고, 자산 목록을 검사하는 시험·스크립트가 있으면 함께 고친다.

### 1. 교사 대시보드

1. 부팅 안내 `#auth-boot`(교사용 `essay.html`)의 문장 위나 아래에 `.tg-spinner`를 넣는다. 문장은 그대로.
2. 들판 장면 미리 준비: `teacher-meadow.js`에 `prepareBackground()`를 새로 둔다.
   - 하는 일: `allowed()`이고 `world`·`worldPromise`가 없으면 `preload()` → `ensureWorld(mod, { keepPaused: true })`(보이지 않는 `is-preparing` 캔버스), 날씨도 미리 받아 둔다(`preparedWeather`/`lastWeather` 재사용).
   - 부르는 곳: `essay.js` 7265줄 `api('session').then(...)`에서 `user.role==='teacher'`이고 `TeacherMeadow` 가 있으면 `start()` 전에 `TeacherMeadow.prepareBackground?.()`. 데이터 불러오기(약 5초)와 장면 만들기가 겹치게.
   - 로그인 화면에서 처음 로그인하는 흐름(`prepare()`·`play()`·로그인 잎 연출)은 바꾸지 않는다.
3. `resume()`(=`startBackground()`)이 불렸을 때:
   - 장면이 이미 준비됐으면 곧바로 배경으로(`toBackground`). 페이드는 짧게(현재 값 유지 가능).
   - 아직이면 **자리 사진**을 곧바로 깐다: 날씨 사진(`meadow-photos/<날씨>.webp`, 날씨를 모르면 `sunny`)을 `teacher-meadow-photo is-placeholder`로 보이고, `body.teacher-meadow-on`도 바로 붙인다 → 대시보드가 처음부터 들판 배경 + 유리 카드 모양.
   - 장면이 다 되면 캔버스를 자리 사진 위로 서서히 나타내고(`is-fading-in`), 다 나타난 뒤 자리 사진을 지운다.
   - 장면을 못 만들면(WebGL 없음·실패·느림) 자리 사진이 그대로 기존 '사진 대체 화면'이 된다.
   - 자리 사진은 기존 `photo`(대체 모드)와 구분한다: `startBackground()`의 `if (... photo ...) return` 가드와 `mode` getter가 자리 사진 때문에 'photo'로 오인하지 않게.
   - `pref()==='off'`, 고대비, `cancel()`, `teardown()`에서 자리 사진도 함께 걷는다.
4. 결과 조건: 들판을 쓸 수 있는 교사가 새로고침하면, 대시보드가 보이는 첫 프레임부터 `body.teacher-meadow-on`이 있다.

### 2. 게임 관제실

1. 로딩 화면: `cloud-games.html`에 정적 로딩 화면(`#console-loading.tg-loading.tg-loading--screen`, 문장 "게임 관제실을 여는 중입니다")을 넣고 **처음부터 보이게** 한다(스크립트가 돌기 전 0.4초부터). 배경은 복도와 같은 `--hall-black`.
2. 로딩 화면은 아래 중 하나가 될 때만 걷는다:
   - 복도로 시작: `hall.enter()`가 복도 메뉴·화면을 그린 뒤(그다음 애니메이션 프레임). `hall-pending`도 이때 함께 걷어 옛 `#dashboard`가 한 프레임도 보이지 않게.
   - 복도가 아닌 탭으로 시작하거나 복도를 못 쓰는 경우(`boot()`의 이른 `return`, `ok === false`, 25초 시간 초과): 그 화면이 그려지면 곧바로.
   - 오류가 나도 로딩 화면이 화면을 막고 남지 않게 한다(어느 길로 끝나든 걷기, 안전 시간 상한).
3. 복도 장면 미리 받기: `boot()` 시작에서 `import('/games-corridor.js')`를 바로 시작해 약속을 기억하고, `create({ loadScene })`에 그 약속을 쓴다.
4. 복도 메뉴는 떴는데 3D 복도 캔버스가 아직이면 복도 무대(`#hall-host` 근처)에 `.tg-loading--inline`("복도를 준비하는 중입니다")을 두고, 캔버스가 보이면 걷는다. 장면을 못 불러오면 기존 대체 동작 그대로 두고 로딩 표시만 걷는다.

### 3. 마켓플레이스

1. `marketplace.html`의 결과 자리(`#row-view` 근처)에 정적 로딩 표시(`.tg-loading--inline`, "자료를 불러오는 중입니다")를 처음부터 둔다. 첫 검색이 시작되면 아래 뼈대로 바뀐다.
2. 줄 모드(`searchRows`): 네 줄(`ROW_KINDS` 순서) 껍데기에 회색 뼈대 카드(줄마다 4~6개, 실제 카드와 같은 크기)를 넣는다. 뼈대는 은은하게 반짝이고(움직임 줄이기면 멈춤), `aria-hidden`.
3. 줄 순서 고정: 각 줄은 받아오는 대로 채우되, **비었거나 실패한 줄을 숨기는 일은 네 줄이 다 끝난 뒤 한 번에** 한다(그 전에는 뼈대를 유지). 그래서 위 줄이 갑자기 사라져 아래가 밀려 올라오지 않는다.
4. 상태 줄 `statusLine`의 '불러오는 중' 문구 앞에 작은 `.tg-spinner`(16px)를 붙이고, 다 되면 뗀다. 격자 모드(`search`)의 처음 불러오기에도 같은 상태 표시.

## 건드리지 말 것

- 교사 첫 로그인 연출(로그인 잎, `prepare()`/`play()`, `login-leaf*.js`)과 학생·보호자·학교 관리자 화면.
- 서버(Python) 코드, Firestore 규칙, 배포 스크립트의 동작(자산 목록 추가만 예외).
- 새 외부 의존성 금지. 화면 문구는 한국어.
- 교사·학생·보호자 디자인은 각각 유지한다. 로딩 표시는 각 페이지의 기존 색 변수를 쓴다.

## 테스트

- 새 시험(Node `node --test` 또는 Python `unittest`, 기존 형식에 맞춰):
  - `loading-spinner.css`가 있고 `.tg-spinner`·`prefers-reduced-motion` 규칙이 있으며, 세 페이지가 링크한다.
  - 교사 `essay.html` `#auth-boot`에 `.tg-spinner`(aria-hidden)가 있다. `essay.js`가 세션 확인 뒤 `start()` 전에 `prepareBackground`를 부른다. `teacher-meadow.js`가 `prepareBackground`를 내보낸다.
  - `teacher-meadow.js`: 가짜 장면 모듈로 `prepareBackground()` → `resume()` 순서면 자리 사진 없이 바로 배경, `resume()` 먼저면 자리 사진 + `teacher-meadow-on`이 즉시 붙고, 장면이 된 뒤 자리 사진이 지워진다. 기존 시험 방식(`tests/test_teacher_meadow*.js` 등)이 있으면 그 틀을 따른다.
  - 게임 관제실: 로딩 화면이 처음 HTML에 보이는 상태로 있고, `games-hall.js`가 `hall.enter()` 뒤에 로딩 화면과 `hall-pending`을 걷는다(가짜 ops로 순서 확인). 이른 `return`·`ok===false` 길에서도 걷힌다. 복도 장면 import가 `whenReady` 전에 시작된다.
  - 마켓플레이스: `searchRows`가 끝나기 전에는 줄을 숨기지 않고, 한 줄이 실패·빈 줄이어도 네 줄이 끝난 뒤에만 숨긴다.
- 기존 시험 중 관련 것 모두 통과: `tests/test_firebase_cloud_ui.js`, `tests/test_firebase_game_sharing_ui.js`, `tests/test_essay_browser.js`, `tests/test_teacher_meadow_reveal.js`, 마켓플레이스·게임 관제실·디자인 토큰·고정색·자산 목록 관련 Python 시험(`tests/test_*market*`, `tests/test_*game*hall*`, `tests/test_design_tokens.py`, `tests/test_essay_assets.py`, `tests/test_utility_modules_x2.py` 등 — 바뀐 파일 이름으로 찾아 돌린다). 이미 실패하던 3건(`test_cloud_games_uses_essay_tokens_and_theme`, `test_no_fixed_colors`, `test_pinned_upstream_assets_match_provenance`)은 바뀐 파일과 무관하면 그대로 두되, 새로 실패가 늘면 안 된다.
- `python -B scripts/firebase_prepare.py`가 성공하고, 결과 `dist/firebase/hosting`에 `학생용_프로그램/loading-spinner.css`가 있다.

## 작업 방식

- 작업 폴더 `D:\ThinkGrow-Work\thinkgrow-school-apply-LOADFEEL-sonnet`, 브랜치 `task/LOADFEEL-sonnet`.
- 커밋만 한다. 푸시·main 병합·브랜치 전환 금지.
- 코드 질문은 먼저 `graphify query`로 찾고, 다 고친 뒤 `graphify update .`를 한 번 돌린다.
- PC가 약하다: 개발 서버·브라우저 시험을 동시에 여러 개 띄우지 않는다. 화면 확인은 Opus가 검수 때 한다.
