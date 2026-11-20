# GAME-S1 — 게임 자료 나눔: 앱 API와 저장

관련 계획: `docs/game-modules/server-games-separation-plan-2026-11-20.md` 9장(게임 자료 나눔). 본보기: 문항 공유(`cloud/learning_extensions.py`의 `publish_problem_share`·`list_problem_shares`·`get_problem_share`·`withdraw_problem_share`)와 마켓의 종류 추가 방식(`cloud/marketplace.py`에서 `class_material`이 `search`·`item`·`download`·신고에 들어간 방법).

## 작업 폴더와 브랜치
- 작업 폴더: `D:\ThinkGrow-Work\thinkgrow-school-apply-GV12`
- 브랜치: `task/GAME-S1-opus` (`task/GSPLIT-plan` 9c0199d6에서 가름)
- 이 폴더에는 `experiments/eduworld-3d-prototype/assets/`와 `graphify-out/cache/`가 없다(일부러 뺌).

## 목표
교사가 서버형 게임 안에서 만든 자료(에듀런의 문제 세트, 에듀월드의 수업)를 다른 교사와 나눌 수 있게, 앱에 **게임 자료** 나눔을 만든다. 규칙은 이미 있는 문항 공유와 같다. 이 카드는 앱의 저장과 API까지다. 게임 화면이 이 API를 부르는 길(관문 연결)은 다음 카드 GAME-S2, 마켓 화면은 GAME-S5다.

서버형 게임 스위치가 꺼진 지금 실서버에서는, 이 카드가 병합·배포되어도 기존 동작(문항·게임·학급 자료 공유, 마켓 검색)이 달라지지 않아야 한다.

## 고칠 파일
- 새 파일 `cloud/game_content_shares.py`. `scripts/firebase_deploy.py`의 `SOURCE_FILES`와 `.dockerignore`(허용 목록)에 더한다.
- `cloud/marketplace.py`(검색·상세·신고·검토에 종류 `game_content` 추가), 서비스 조립 코드(`cloud/service_container.py`), `cloud/api_server.py`와 경로 표(교사용 API)
- `cloud/backup_scope.py`(새 컬렉션 등록), 필요하면 `cloud/backup_service.py`(본문 객체가 백업에 들어가게. 문항 공유·게임 공유의 본문이 백업에서 받는 취급과 같게)
- 시험: 새 `tests/test_game_content_shares.py`, `tests/test_marketplace.py`

## 구현 결정

### 저장
- Firestore `gameContentShares/<id>`: `owner_id`, `author_name`(올린 교사의 표시 이름, 올릴 때의 값), `game_id`(예: `tg-edu-runner-3d`), `kind`(예: `question_set`, `lesson`), `title`, `description`, `subject`, `grade_band`, `tags`, `bytes`, `content_sha256`, `object`(본문 객체 경로), `generation`, `status`(`published`·`withdrawn`·`hidden`), `published_at`, `withdrawn_at`, `search_blob`, `rights_confirmed`·`privacy_reviewed`(올릴 때 동의했다는 기록), `game_version`(올린 게임의 버전), `import_count`.
- Cloud Storage `game-content-shares/<id>/<content_sha256>.json`: 본문. 게임이 내보낸 JSON 객체 그대로이고 앱은 뜻을 해석하지 않는다. 직렬화는 키 순서를 고정한 JSON이고 **1MB까지**다. 올린 뒤 다시 읽어 해시를 확인한다(문항 공유·상태 보관과 같은 방식).
- 문서 id: 같은 교사가 같은 게임·종류로 같은 내용을 다시 올리면 같은 id가 나오게 한다(`owner_id`, `game_id`, `kind`, `content_sha256`의 해시). 동시에 두 번 올려도 하나만 생긴다. 이미 `published`면 그 문서를 그대로 돌려준다. `withdrawn`이면 다시 `published`로 살린다. `hidden`(운영자가 숨김)이면 다시 올릴 수 없다(409).
- 클라이언트는 새 컬렉션과 객체에 직접 닿을 수 없다(`cloud/firestore.rules`·`cloud/storage.rules`가 모든 경로를 막고 있는지 확인만 한다).

### 무엇을 올릴 수 있나 (서버가 강제)
- 교사만. 학생·보호자는 모두 거부.
- `game_id`는 **그 교사가 설치한 서버형 게임**이어야 하고, 그 게임의 승인 기록에 이 `kind`가 `content_sharing`으로 들어 있어야 한다. 승인 기록의 이 항목은 다음 카드 S2가 만든다. 이 카드에서는 "그 게임이 이 종류를 나눌 수 있는가"를 묻는 함수 하나(`_sharing_kinds(teacher_id, game_id) → set`)를 두고, 설치 문서의 `content_sharing` 배열을 읽게 한다(지금은 어떤 설치에도 없으므로 실서버에서는 아무도 올릴 수 없다). 시험은 그 칸을 직접 넣은 설치 문서로 한다.
- `kind`는 `[a-z][a-z0-9_]{1,30}`. `game_id`는 기존 게임 id 규칙.
- `rights_confirmed`와 `privacy_reviewed`가 모두 참이어야 한다(문항 공유와 같은 오류 코드 `SHARE_REVIEW_REQUIRED`와 같은 문구 방식).
- `title` 필수(1~80자), `description`(0~500자), `subject`·`grade_band`는 **문항 공유가 받는 초등 값과 같은 목록**만(그 목록을 가져다 쓴다. 중·고등 값은 받지 않는다), `tags`는 10개까지 각 20자까지.
- 본문은 JSON 객체여야 한다(배열·문자열·`null` 거부). 1MB 초과는 413.
- 게시자가 검토자 확인 정보(`reviewer_id` 등)를 넣으면 거부한다(문항 공유와 같게).
- 교사 한 명이 올려 둔(published) 게임 자료는 200개까지. 하루에 올릴 수 있는 수는 50개까지(넘으면 429).

### API (교사 세션 필수, 문항 공유의 경로 모양을 따른다)
- 올리기 `publish`, 내 것 `mine`, 목록 `list`, 상세 `get`, 철회 `withdraw`, 신고 `report`.
- 목록: `game_id`(필수), `kind`(선택), 검색어 `q`, `subject`, `grade_band`, 커서. 그 게임을 **설치한 교사**만 볼 수 있다(설치하지 않은 게임의 목록은 403). 최근 순, 한 번에 30개까지. 응답에는 공개 정보만(`object`·`generation`·`owner_id` 같은 내부 값은 내보내지 않는다. `is_owner`는 준다).
- 상세: 공개 정보 + 본문(`data`). `published`만. 올린 사람은 자기 것이면 `withdrawn`도 볼 수 있다. 설치한 교사만.
- 가져갔다는 기록: 상세를 `purpose=import`로 부르면 `import_count`를 1 올린다(같은 교사가 같은 자료를 여러 번 가져가도 하루에 한 번만 센다). 가져가는 행위 자체는 게임 안에서 일어나므로 앱은 사본을 만들지 않는다.
- 내려받기 한도: 교사의 하루 내려받기 한도(게임 공유가 쓰는 `_record_game_download` 방식)가 본문을 주는 상세에도 적용되는지 정한다. 본문이 1MB 이하라 한도가 걸릴 일은 드물지만, 무한히 긁어 가는 것을 막기 위해 **교사당 상세 호출 하루 500번**의 간단한 한도를 둔다(넘으면 429).
- 철회: 올린 사람만. 철회하면 목록·상세에서 사라진다. 본문 객체는 지우지 않는다(신고 검토와 백업을 위해 남긴다. 문항 공유가 철회 때 본문을 어떻게 하는지 보고 같게 맞춘다. 다르면 보고).
- 마켓 접근 확인(`require_marketplace_access`)이 문항·게임 공유의 목록·상세에 걸려 있으면 같은 자리에 건다.

### 신고와 검토
- 마켓의 신고·검토(`report_problem_share`, `review_problem_share_report` 등)와 같은 방식으로 종류 `game_content`를 더한다. 신고 컬렉션은 기존 방식(종류별 컬렉션이면 `gameContentShareReports`)을 따른다.
- 운영자가 검토에서 "숨김"으로 정하면 `status`가 `hidden`이 되고 목록·상세에서 사라진다. 올린 사람의 `mine`에는 숨겨졌다고 보인다.
- 본문은 다른 교사가 만든 자료다. 앱은 뜻을 해석하지 않지만, 응답에 넣을 때 JSON 그대로 넣고 HTML로 쓰지 않는다(화면 쪽 주의는 S5).

### 마켓 검색
- `search`의 종류에 `game_content`를 더한다(`type=all`에도 포함). 항목은 `{type: 'game_content', id, title, description, subject, grade_band, tags, game_id, kind, bytes, published_at, is_owner}`.
- 검색은 설치 여부와 상관없이 **공개 정보만** 보여 준다(무엇이 있는지 알아야 게임을 설치할 이유가 생긴다). 본문은 주지 않는다. `item`도 공개 정보만 주고 `download`는 이 종류를 받지 않는다(가져오기는 게임 안에서 한다. 409와 안내 문구).
- 기존 종류(문항, 게임, 학급 자료)의 검색 결과·커서·정렬이 달라지지 않아야 한다. 커서에 새 종류의 자리를 더하되 옛 커서도 그대로 통해야 한다.

### 백업
- `gameContentShares`를 `problemShares`·`gameShares`가 백업 범위에서 받는 취급과 같게 등록한다(올린 교사의 자료). 신고 컬렉션도 기존 신고 컬렉션과 같게. 본문 객체도 같은 취급으로 백업에 들어가게 한다. 구조 링크 수가 늘면 `cloud/backup_service.py`의 `MAX_TASKS` 주석과 `tests/test_firebase_backup.py`의 단정값을 같이 고치고, 여유가 시험이 요구하는 값 아래로 내려가면 **멈추고 보고**한다(지금 159 / 164, 여유 5).

## 시험
1. 올리기: 두 가지 동의가 없으면 거부, 설치하지 않은 게임·나눔 권한이 없는 종류 거부, 학생 거부, 본문이 객체가 아니면 거부, 1MB 초과 413, 초등 밖의 학년·교과 거부, 검토자 정보 거부.
2. 같은 내용을 두 번 올리면 같은 문서(동시에 올려도 하나), 철회 뒤 다시 올리면 살아남, 숨겨진 것은 다시 못 올림.
3. 목록·상세: 설치한 교사만, `published`만, 내부 값이 응답에 없음, 다른 게임의 자료가 섞이지 않음, 검색어·교과·학년 필터, 커서로 넘기기.
4. 철회: 올린 사람만. 철회 뒤 목록·상세에서 사라짐.
5. 신고 → 검토에서 숨김 → 목록·상세에서 사라지고 `mine`에 표시.
6. 본문: 저장한 것과 받은 것이 같다(키 순서와 상관없이 같은 내용이면 같은 해시). 저장 객체의 해시가 깨져 있으면 상세가 오류로 끝나고 깨진 내용을 주지 않는다.
7. 한도: 200개, 하루 50개, 상세 하루 500번, `import_count`는 하루 한 번.
8. 마켓 검색: `game_content`가 나오고 본문은 없음. 기존 종류의 결과와 옛 커서가 그대로 통함(기존 `tests/test_marketplace.py`가 그대로 통과).
9. 백업 범위에 새 컬렉션이 있고, 클라이언트 규칙이 막고 있고, 새 파일이 배포 목록에 있다.

실행 방법
- `python -B -m unittest discover -s tests -p "test_game_content_shares.py"`, `-p "test_marketplace.py"`, `-p "test_server_game_*.py"`, 백업 시험(`test_firebase_backup*.py`. 5분 넘게 걸린다. 뒤에서 돌린다. 다른 시험과 겹치면 엔진 상태 백업 시험이 시간 제한으로 실패하는 일이 있었다. 실패하면 그 시험만 다시 돌려 가린다).
- 일부 시험이 `.mece/runs/...` 기록 파일을 다시 쓴다. 커밋하지 않는다(되돌릴 수 있으면 `git checkout -- .mece/runs`).
- 이 PC에서 환경 때문에 실패하는 것으로 알려진 시험: `test_firebase_build_source`·`test_prepare_online_release`(EduWorld 자료 폴더가 이 작업 폴더에 없음), `test_game_execution_status`(`dist/` 없음), pdf.mjs 크기(CRLF), TLS 5초 제한, Linux 전용 시험, Docker smoke, 에뮬레이터가 필요한 시험(건너뜀).

## 건드리지 말 것
- 문항 공유·게임 공유·학급 자료의 기존 동작과 응답 모양. 관문(`cloud/server_game_gateway.js` 등)과 화면(`cloud/site/**`)은 이 카드에서 고치지 않는다.
- `cloud/deployment-state.json`, `graphify-out/`, LAN 사본.

## 하지 않을 것
- `npm ci`, `npm install`, `pip install`. live 시험. 실서버 호출과 변경. 푸시, 병합, 브랜치 전환. `graphify update .`.

## 끝났다고 볼 조건
- 위 시험이 통과한다. 커밋은 `task/GAME-S1-opus`에 한다. `tests/tmp_*`, `.mece/runs`는 올리지 않는다.

## 사용자 할 일
- 없음.
