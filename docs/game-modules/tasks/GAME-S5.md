# GAME-S5 — 마켓 화면에 게임 자료 나눔을 보여 준다

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 9장. 앞 카드: `docs/game-modules/tasks/GAME-S1.md`(앱 API. 응답 모양과 경로가 거기와 `cloud/game_content_shares.py`·`cloud/marketplace.py`에 있다).

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV0`
- 브랜치: `task/GAME-S5-sonnet` (`task/GSPLIT-plan` 9e908590에서 가름)

## 목표
교사가 마켓에서 다른 교사가 나눈 게임 자료(에듀런의 문제 세트, 에듀월드의 수업)를 **찾아볼** 수 있게 한다. 마켓에서는 공개 정보만 보이고, 가져오는 것은 그 게임 안에서 한다(게임의 저장본은 게임만 쓸 수 있다). 신고는 마켓에서도 할 수 있다.

## 서버가 이미 주는 것 (S1)
- 검색 `GET /api/marketplace/search?type=game_content`(`type=all`에도 섞여 나온다). 항목: `{type: 'game_content', id, title, description, subject, grade_band, tags, game_id, kind, bytes, published_at, is_owner}`.
- 상세 `GET /api/marketplace/item?type=game_content&id=`: 위에 `author_name`, `game_version`, `content_sha256`, `import_count`, `can_download: false`, `import_guide`를 더한 것. 본문은 주지 않는다.
- 내려받기 `GET /api/marketplace/download?type=game_content`는 항상 409 `GAME_CONTENT_IMPORT_IN_GAME`.
- 신고 `POST /api/marketplace/game_content/<id>/report`. 신고 목록 항목의 `report_type`은 `"game_content"`이고, 검토에서 내리면 그 자료는 숨김이 된다.
- 내 것 `GET /api/essay/my-game-content-shares`, 철회 `POST /api/essay/game-content-share-withdraw` `{id}`.

## 고칠 파일
`cloud/site/marketplace.js`, `cloud/site/marketplace.html`, `cloud/site/marketplace.css`, 시험 `tests/test_marketplace_ui.js`(와 마켓 화면을 다루는 기존 브라우저 시험이 있으면 거기). 신고 검토 화면이 이 저장소에 있으면 그 파일도. 서버 코드는 고치지 않는다(모자란 것이 있으면 보고).

## 구현 결정
- 마켓의 종류 탭·필터에 **게임 자료**를 더한다(기존 `class_material`이 더해진 방식을 따른다: 탭 값, 주소의 `tab`·`type` 값, 필터 표시). "전체"에도 섞여 나온다.
- 카드: 배지 "게임 자료", 제목, 설명, 교과, 학년군, 태그, 어느 게임의 무엇인지("에듀런 3D · 문제 세트", "EduWorld 3D · 수업"). 게임 이름과 종류 이름은 화면의 작은 표로 둔다(`tg-edu-runner-3d` → "에듀런 3D", `tg-eduworld-3d` → "EduWorld 3D", `question_set` → "문제 세트", `lesson` → "수업"). 표에 없는 값은 id를 그대로 보여 준다.
- 상세: 공개 정보, 올린 사람 이름, 가져간 횟수, 올린 날. **내려받기·복사 버튼은 없다.** 대신 안내: "이 자료는 게임 안에서 가져옵니다. 마켓에서 〈게임 이름〉을 설치한 뒤, 게임의 교사 화면 '나눔' 탭에서 이 제목을 찾아 가져오세요." 서버가 준 `import_guide`가 있으면 그것을 쓴다. 그 게임의 마켓 항목으로 가는 링크가 만들 수 있으면 건다(서버형 게임의 마켓 상세 주소 규칙을 기존 코드에서 찾는다. 못 찾으면 링크 없이 안내만).
- 내 것이면 "철회" 버튼(기존 문항 공유 철회와 같은 확인 방식). 남의 것이면 "신고" 버튼(기존 신고 창을 그대로 쓴다).
- "내가 올린 자료" 목록이 마켓 화면에 있으면(문항·게임 공유의 내 것 목록) 게임 자료도 거기에 나온다. 숨김 상태는 "운영자가 숨김"으로 표시한다.
- **다른 교사가 쓴 글이다.** 제목·설명·태그·올린 사람 이름을 `innerHTML`로 넣지 않는다(`textContent`나 기존 화면의 이스케이프 함수). 링크 주소에 넣는 값은 `encodeURIComponent`.
- 게임 자료가 하나도 없을 때(지금 실서버) 기존 화면이 달라지지 않아야 한다. 탭은 보이되 "아직 나눈 게임 자료가 없습니다."를 보여 준다.
- 문구에 중·고등 표현을 넣지 않는다. `alert`·`confirm`을 새로 쓰지 않는다.
- 신고 검토 화면: 문항·게임 공유 신고를 검토하는 화면이 **이 저장소**(`cloud/site/**`)에 있으면 `report_type: "game_content"`가 제대로 보이게(종류 이름, 숨김으로 내리는 버튼의 문구) 맞춘다. 다른 저장소(`thinkgrow-admin`)에 있으면 건드리지 말고 무엇을 고쳐야 하는지 보고한다.

## 시험
1. 검색 응답에 `game_content` 항목이 있으면 카드가 그려지고 배지·게임 이름·종류 이름이 맞다. 표에 없는 `game_id`·`kind`도 깨지지 않는다.
2. 상세에 내려받기·복사 버튼이 없고 안내가 보인다.
3. 제목·설명·태그·이름에 `<img src=x onerror=…>`·`<script>`가 들어 있어도 실행되지 않고 글자로 보인다.
4. 내 것이면 철회, 남의 것이면 신고가 보이고 각각 맞는 경로를 부른다.
5. 게임 자료가 없으면 빈 안내가 보이고, 기존 탭(문항·게임·수업 자료)의 동작과 기존 시험이 그대로다.
6. 주소의 `tab=game_content`·`type=game_content&id=`로 바로 열린다(로그인 뒤 돌아오는 주소 검사에 걸리지 않는지 확인).

실행 방법
- `node tests/test_marketplace_ui.js`와 마켓 화면의 기존 브라우저 시험(이름을 찾아서. `NODE_PATH=D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules`, `TEST_BROWSER_EXECUTABLE=C:\Users\oswtv\AppData\Local\ms-playwright\chromium-1248\chrome-win64\chrome.exe`), `python -B -m unittest discover -s tests -p "test_marketplace.py"`.
- 화면 파일을 고치면 온라인 빌드 산출물 검사(`tests/test_build_patch_anchors.py` 등 화면 파일의 고정 문자열을 보는 시험)를 찾아 돌린다.
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 않는다.
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: `test_firebase_build_source`·`test_prepare_online_release`(EduWorld 자료 폴더 없음), `test_game_execution_status`(`dist/` 없음), pdf.mjs 크기(CRLF), Linux 전용 시험, 에뮬레이터가 필요한 시험(건너뜀).

## 건드리지 말 것
- 서버 코드(`cloud/*.py`, 관문), 다른 화면, LAN 사본, `cloud/deployment-state.json`, `graphify-out/`. 다른 저장소.

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`. live 시험. 실서버 호출과 변경. 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-S5-sonnet`에 한다. `tests/tmp_*`, `.mece/runs`는 올리지 않는다.

## 사용자 할 일
- 없음.
