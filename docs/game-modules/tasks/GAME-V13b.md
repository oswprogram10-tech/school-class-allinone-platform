# GAME-V13b — 전환 전에 코드로 고칠 두 가지 (실행 설명서를 쓰다가 찾음)

관련 문서: `docs/game-modules/runbooks/server-games-separation.md` 3-4절과 5-2절·6-1절, 계획 `docs/game-modules/server-games-separation-plan-2026-11-20.md` 6장 위험 2, 카드 `GAME-V1.md`·`GAME-V5.md`·`GAME-S2.md`.

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV0`
- 브랜치: `task/GAME-V13b-sonnet` (`task/GSPLIT-plan` aeb6e712에서 가름)

## 1. 배포 스크립트가 API 동시 요청을 80으로 되돌린다
- `scripts/firebase_deploy.py`의 배포가 Cloud Run 서비스 정의에 `"maxInstanceRequestConcurrency": 80`을 고정해 넣는다(528행쯤). 운영자가 게임 연결 때문에 값을 올려도(실행 설명서 3-4절) 다음 배포에서 80으로 돌아간다.
- 고친다: 배포할 때 **지금 실서버 서비스의 값을 이어받는다.** 이 스크립트는 환경 변수를 이미 그런 방식으로 이어받는다(`merge_environment`). 같은 자리에서 현재 서비스의 `maxInstanceRequestConcurrency`를 읽어, 정수이고 80 이상 1000 이하이면 그 값을 쓰고, 아니면(읽지 못함, 서비스가 아직 없음, 범위 밖) 80을 쓴다. 값을 낮추는 방향(80 미만)은 이어받지 않는다.
- 배포 출력에 "동시 요청: N (실서버 값을 이어받음 / 기본값)" 한 줄을 찍는다.
- 메모리(2Gi)·CPU·인스턴스 수 등 다른 값은 건드리지 않는다.
- 시험: 이 스크립트의 기존 시험 방식(`tests/test_firebase_stage*.py` 등에서 배포 정의를 만드는 함수를 부르는 시험을 찾는다)으로 — 현재 값 250이면 250, 값이 없으면 80, 79면 80, 1001이면 80, 문자열이면 80. 실서버를 부르지 않는다(가짜 응답).
- 실행 설명서 3-4절의 "배포를 다시 돌리면 80으로 돌아온다" 문단을 고친 동작에 맞게 바꾼다(올린 값이 유지된다. 처음 올리는 방법은 그대로 "확인 필요").

## 2. 검토 화면이 신청한 권한을 보여 주지 않는다
- 서버형 게임 제출물을 검토·승인하는 화면(`cloud/site/cloud-games.js` 635행쯤의 제출물 미리보기와 검토자용 상세)은 엔진·포트·진입점·자원 한도만 보여 준다. manifest의 `permissions.identity`, `ui`, `asset_packs`, `permissions.content_sharing`은 보이지 않는다. 지금은 검토자가 zip을 열어 `manifest.json`을 직접 봐야 한다.
- 이 네 항목은 검토자가 알고 승인해야 하는 것이다(학생 실명이 게임 서버로 감, iframe에 권한이 열림, 외부 자료 묶음을 받음, 교사 자료가 다른 교사에게 나뉨).
- 고친다: 검토자가 보는 제출물 상세(와 제출자 자신의 미리보기)에 **"이 게임이 신청한 것"** 구역을 넣는다.

| manifest | 화면에 보일 말 |
|---|---|
| `permissions.identity == "display_name"` | "학생·교사의 실제 이름을 게임 서버가 받습니다" (기본값 `alias`면 "별명만 받습니다") |
| `ui.modals` | "브라우저 알림 창(alert·confirm)을 띄울 수 있습니다" |
| `ui.pointer_lock` | "마우스 포인터를 잠글 수 있습니다" |
| `ui.fullscreen` | "전체 화면으로 바꿀 수 있습니다" |
| `ui.downloads` | "파일을 내려받게 할 수 있습니다" |
| `asset_packs` | "자료 묶음을 받습니다: <id>@<버전>, …" |
| `permissions.content_sharing` | "교사가 만든 자료를 다른 교사와 나눌 수 있습니다: <종류>, …" |
| `resources.timeout_seconds > 300` | "연결을 최대 N분 유지합니다" |
| `storage.persists_data` | "학급별 데이터를 서버에 보관합니다" |

  - 아무것도 신청하지 않았으면 "추가로 신청한 것이 없습니다."
  - 실명과 나눔은 **운영자가 낸 게임만 승인된다.** 제출자가 운영자가 아닌데 이 둘을 신청했으면 그 줄 옆에 "운영자가 낸 게임만 승인됩니다. 승인하면 거부됩니다."를 보여 준다. 운영자인지 화면이 알 수 없으면(응답에 그 정보가 없으면) 이 문구는 항상 "운영자가 낸 게임만 승인됩니다."로만 보여 준다. 서버 응답에 칸을 더하지 않는다.
  - 값은 서버가 주는 제출물의 manifest(이미 응답에 들어 있는지 확인한다. V1의 보고는 "검토자가 보는 상세는 manifest 전체를 보여 준다"고 했다. 응답에는 있고 화면이 그리지 않는 것이다. 응답에 없으면 서버를 고치지 말고 보고한다)에서 읽는다.
  - 모든 값은 `textContent`로 넣는다(제출자가 쓴 글이다).
- 승인 버튼 옆에 요약을 한 번 더 보여 준다: "실제 이름 전달, 포인터 잠금, 자료 나눔(question_set)을 신청한 게임입니다." 승인 확인 방식은 기존 그대로 둔다(체크박스나 확인 창을 새로 만들지 않는다).
- 시험: 화면의 기존 시험 방식(`tests/test_cloud_game_console_browser.js` 등 교사 게임 화면 시험을 찾는다)으로 — 네 항목을 모두 신청한 제출물, 아무것도 신청하지 않은 옛 제출물, 값에 `<script>`가 든 `asset_packs`·`content_sharing`(글자로 보이고 실행되지 않음).
- 실행 설명서 5-2절·6-1절의 "검토자가 zip의 `manifest.json`을 직접 열어 대조한다"를 "검토 화면의 '이 게임이 신청한 것'을 6-1절의 표와 대조한다"로 바꾼다(zip을 여는 방법은 화면이 이상할 때의 대안으로 한 줄 남긴다).

## 고칠 파일
`scripts/firebase_deploy.py`, `cloud/site/cloud-games.js`(필요하면 `cloud-games.css`·`cloud-games-ui.js`), `docs/game-modules/runbooks/server-games-separation.md`(위 두 군데), 시험 파일.

## 실행 방법
- 관련 시험: 배포 스크립트 시험, `node tests/test_cloud_game_console_browser.js`(`NODE_PATH=D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules`, `TEST_BROWSER_EXECUTABLE=C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe`), `node tests/test_server_install_progress_browser.js`, `python -B -m unittest discover -s tests -p "test_server_game_*.py"`.
- 화면 파일을 고치면 화면 파일의 고정 문자열을 보는 시험(`tests/test_build_patch_anchors.py` 등)을 돌린다.
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 않는다.
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: `test_firebase_build_source`·`test_prepare_online_release`(EduWorld 자료 폴더 없음), `test_game_execution_status`(`dist/` 없음), pdf.mjs 크기(CRLF), Linux 전용 시험, 에뮬레이터가 필요한 시험(건너뜀).

## 건드리지 말 것
- 서버 코드(`cloud/*.py`, 관문). 배포 스크립트의 다른 값. `cloud/deployment-state.json`, `graphify-out/`.

## 하지 않을 것
- 배포 스크립트를 실제 프로젝트로 실행하지 않는다. `gcloud`·`firebase` 실행 금지. `npm ci`, `npm install`, `pip install`. live 시험. 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-V13b-sonnet`에 한다.

## 사용자 할 일
- 없음.
