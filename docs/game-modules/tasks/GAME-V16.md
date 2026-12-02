# GAME-V16 — 문서 정리

- 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 5장 GAME-V16
- 앞 작업: 전환(2026-12-01, 런북 6-5), V15(2026-12-02, 로컬 main `6acae6f3`).
- 브랜치: 앱 저장소 `task/GAME-V16`(작업 폴더 `D:\ThinkGrow-Work\thinkgrow-school-apply-LOADFEEL-sonnet`), 게임 저장소 `task/GAME-V16`(`D:\ThinkGrow-Work\thinkgrow-games`).
- 담당: Haiku. 검수: Opus. 문서만 바꾼다. 코드·시험은 바꾸지 않는다.

## 목표

다섯 게임(alley8, donut, pico, edu-runner-3d, eduworld-3d)의 운영 구조가 바뀐 것을 문서에 반영한다.
- 온라인: 마켓 서버형 제품(`tg-alley8`, `tg-donut`, `tg-pico`, `tg-edu-runner-3d`, `tg-eduworld-3d`)이다. 교사가 마켓에서 설치하고 방을 열 때만 그 교사 전용 Cloud Run 서비스가 뜬다(인스턴스 0에서 시작, 첫 열기에 몇 초). API 이미지에는 게임 코드가 없고, 관문(`cloud/games_runtime.js` + `cloud/server_game_gateway.js`)만 있다.
- 원본: 게임 저장소 `thinkgrow-games`의 `server-games/tg-*`.
- LAN(설치판): 앱 저장소의 사본(`교사용_프로그램/{alley8,donut,pico,edu-runner-3d}`, `학생용_프로그램/{alley8,donut,pico}`, `experiments/eduworld-3d-prototype`, `서버/`, `게임_서버/`)을 그대로 쓴다. 사본을 다루는 규칙은 계획 3-7절.

## 쓸 때 지킬 것

- **사실은 아래 출처에서만 가져온다.** 출처에 없는 것은 쓰지 말고 보고에 "출처 없음"으로 적는다.
  - 계획 문서 3-2(계약 v1), 3-3(상태 보관), 3-5(게임 저장소 배치), 3-6(켜지고 꺼지는 흐름), 3-7(LAN), 4장(EduWorld 자료), 8장 진행 기록 끝부분.
  - 런북 `docs/game-modules/runbooks/server-games-separation.md`(특히 6-5 기록), `docs/game-modules/runbooks/eduworld-asset-pack.md`, `docs/game-modules/runbooks/builtin-products.md`.
  - 카드 `docs/game-modules/tasks/GAME-V15.md`.
  - 게임 저장소 `README.md`, `server-games/README.md`, `tools/`의 실제 파일 이름.
- 문체: 지금 문서들처럼 짧은 한국어 문장, 쉬운 말. 날짜는 절대 날짜.
- 개인정보·비밀값·계정 id·이메일·실제 서비스 주소 해시를 쓰지 않는다. 서비스 이름은 접두사(`tg-game-`)까지만.
- 기존 내용 중 지금도 맞는 것(LAN 설명 등)은 지우지 않는다. 틀려진 것만 고친다.

## 고칠 파일과 내용

### 앱 저장소
1. `docs/game-modules/game-platform-plan-2026-11-15.md`: 끝에 "## 10. 완료 기록(2026-12-02)" 절을 더한다. 브라우저형 6종(단계 T)은 이 문서대로 플랫폼 제품이 됐고, 서버형 5종은 별도 계획(`server-games-separation-plan-2026-11-20.md`)으로 마켓 서버형 제품이 됐다는 것을 3~6줄로. 날짜와 근거 문서 링크.
2. `docs/maintenance/modules/game-runtime.md`: 첫 문단 아래에 "온라인과 설치판" 짧은 문단을 넣는다.
   - 온라인은 엔진을 띄우지 않는다. 서버형 제품만 쓰고 관문 파일은 `cloud/games_runtime.js`, `cloud/server_game_gateway.js`.
   - 이 문서의 표는 설치판(`서버/`) 기준이다.
   - "`experiments/eduworld-3d-prototype`도 런타임 패키징 참조가 있어"라는 문장은 V15 뒤 틀렸다. "온라인 빌드에는 더 들어가지 않지만 LAN 사본이고 자료 묶음 도구(`scripts/eduworld_asset_pack.py`)의 원본이라 지우지 않는다"로 고친다.
3. `README.md`(앱): "주요 기능" 또는 "실행" 근처, 온라인 시범판 설명 가까이에 2~4줄. 온라인에서는 다섯 게임을 마켓에서 설치해 쓰고, 교사 PC판은 지금처럼 내장 사본을 쓴다는 것. 링크: 계획 문서, 런북.
4. `docs/game-modules/server-games-separation-plan-2026-11-20.md`:
   - 맨 위 "0. 한눈에 보기" 바로 아래에 상태 줄 하나: "상태(2026-12-02): 전환 끝남, V15 끝남, V16 끝남. 남은 것: 학생 기기 확인(런북 6-4), 배포." (V14는 건너뜀.)
   - 8장 진행 기록 끝에 V16 한 줄.
5. 새 절 또는 새 문서: **자료 묶음 새 버전 내는 법.** `docs/game-modules/runbooks/eduworld-asset-pack.md`에 이미 있으면 거기에 "새 버전" 절이 있는지만 확인하고, 없으면 그 문서에 절을 더한다. 순서는 계획 4-5(버전과 옛 맵)와 그 런북의 `build`·`plan`·`verify` 명령, `cloud/asset_packs.json`의 `versions`에 버전을 더하는 PR, 게임 manifest의 `asset_packs` 버전, 다시 제출·승인. 명령은 런북에 이미 있는 것만 옮겨 쓴다.

### 게임 저장소 (`D:\ThinkGrow-Work\thinkgrow-games`)
6. `README.md`의 "## 서버형 게임" 절: 다섯 게임이 2026-12-01부터 온라인에서 이 저장소의 `server-games/tg-*`로 운영된다는 것, 새 버전 내는 순서(버전 올리기 → `tools/` 패키지 도구로 zip → 게시자 계정으로 제출 → 다른 계정으로 검토·빌드·승인·배포)를 짧게. 계약 v1은 앱 저장소 계획 3-2를 가리키는 문장으로(이 저장소에 이미 계약 설명이 있으면 그것을 가리킨다). LAN 사본은 앱 저장소에 있고 여기서 고친 것이 LAN에 자동으로 가지 않는다는 한 줄(계획 3-7).
   - 패키지 도구 이름·명령은 실제 파일(`tools/package-server.js` 등)과 `package.json` scripts를 열어 확인한 것만.

## 커밋
- 저장소마다 커밋 하나씩. 명령: `git -c user.name=oswprogram10-tech -c user.email=252700324+oswprogram10-tech@users.noreply.github.com commit`. 메시지 끝에 빈 줄 뒤 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- 앱 작업 폴더의 `.mece/runs/**` 수정 파일, `graphify-out/`, `cloud/deployment-state.json`은 커밋하지 않는다. `git add`는 고친 문서 경로만 하나씩.

## 완료 조건
- 위 6곳이 고쳐졌다. 링크가 실제 파일을 가리킨다(상대 경로 확인).
- 보고에: 고친 파일별 바뀐 줄 요약, "출처 없음"으로 뺀 것, 확인한 링크 수.
