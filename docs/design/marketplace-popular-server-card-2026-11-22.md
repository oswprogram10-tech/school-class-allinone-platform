# 작업 카드 MKPOP — 마켓플레이스 인기 자료 서버: 사용 기록, 자동 순위, 운영자 추천, 섞기

근거: `docs/design/ui-plan-requests-2026-11-22.md` 8번 '인기 자료를 정하는 방법', '정할 것' 1번(사용자 답 "자동+운영자 섞기"), 8-2 머리의 '인기순'.
화면은 바꾸지 않는다. 이 카드는 서버와 시험만 만든다. 화면 카드(MKMAIN·MKFLOOR)가 이 응답을 쓴다.

## 지금 상태
- `cloud/marketplace.py` `MarketplaceService`
  - `search(actor, query)`(763행 부근): `type` ∈ {all, problem, game, class_material, game_content}, `sort`는 `newest`만 받는다(아니면 400). 커서는 (published_at, id) 표시다.
  - 줄 만들기: `_problem_row`, `_game_row`, `_server_game_row`, `_game_content_row`, 기본 제공 게임 `_builtin_row`.
  - 사용이 일어나는 곳: `download`(1171행 부근), `copy_and_assign`(2327행 부근), `add_collection_item`(1821행 부근, 내 컬렉션에 담기).
  - 게임 자료 가져오기는 `cloud/game_content_shares.py`(661·681행 부근)에서 `import_count`를 올린다.
  - 검토자: `self.games._reviewer_uid(actor)` — 검토자가 아니면 403 `GAME_REVIEWER_REQUIRED`. `AdminReviewer`도 통과한다.
  - 감사 기록: `auditLogs`에 sha256 문서 id로 남기는 방식이 이미 있다(1271행 부근).
- 라우트: `dispatch_marketplace_route`(2380행 부근). 시험: `tests/test_marketplace.py`, `tests/test_marketplace_materials.py`, `tests/test_marketplace_payments.py`.

## 목표
- 담기·가져오기·내려받기·복사해 배정하기가 일어나면 "어느 교사가 어느 자료를 언제 썼는지"를 자료·교사 한 쌍마다 한 문서로 남긴다.
- 인기 10개를 주는 새 요청 `marketplace-popular`가 있다. 자동 순위와 운영자 추천을 정한 규칙대로 섞는다.
- 검토자만 추천을 넣고·고치고·뺄 수 있고, 기록이 `auditLogs`에 남는다.
- `search`가 `sort=popular`도 받는다.

## 구현 결정

### 1. 사용 기록 `marketplaceUsage`
- 새 파일 `cloud/marketplace_popular.py`에 순수 함수와 작은 도움 클래스를 둔다. `marketplace.py`는 부르기만 한다.
- 문서 id: `sha256(f"{kind}:{share_id}:{teacher_id}")[:32]`. 필드 `{kind, share_id, teacher_id, first_used_at, last_used_at, actions: ["download", …]}`.
  - `kind`는 검색의 `type` 값과 같은 이름이다(problem, game, class_material, game_content). 서버형 게임·기본 제공 게임은 지금 행의 `type`/`id` 그대로 쓴다.
  - 같은 교사가 여러 번 써도 문서 하나다(`last_used_at`만 새로).
  - 자료 주인이 자기 자료를 쓴 것은 남기지 않는다.
- 남기는 곳: `download` 성공 뒤, `copy_and_assign` 성공 뒤, `add_collection_item` 성공 뒤, 게임 자료 가져오기 성공 뒤(`game_content_shares.py`, `import_count`를 올리는 바로 그곳).
  - 기록 실패는 원래 동작을 막지 않는다(`try/except` + `_LOG.warning("marketplace_usage_failed")`, 개인 값은 로그에 쓰지 않음).
  - 수업 자료(class_material) 담기·내려받기 경로도 찾아서 같은 함수를 부른다. 찾은 곳을 보고한다.
- 교사 id는 응답·로그·화면 어디에도 나가지 않는다. 수만 나간다.

### 2. 자동 순위 (하루 한 번 묶어 계산)
- `marketplacePopular/current` 문서에 `{computed_at, window_days: 30, counts: [{kind, share_id, teachers}]}`를 저장한다.
- `marketplace-popular` 요청 때 `computed_at`이 24시간보다 오래됐거나 없으면 다시 계산한다.
  - `marketplaceUsage.where("last_used_at", ">=", now - 30일)`을 읽어 자료별 서로 다른 교사 수를 센다.
  - 계산 함수는 순수 함수 `count_recent_teachers(rows, now, days=30)`로 둔다.
- 자동 순위에 오르려면 교사 3명 이상(`POPULAR_MIN_TEACHERS = 3`)이다. 수가 같으면 최근 `last_used_at`이 앞이다.
- 막힌 자료·철회된 자료·검토 '거절' 자료는 뺀다. 판단은 따로 만들지 않고, 그 자료를 지금 `search`/`item`이 다른 교사에게 보여 주는지와 같은 판단(줄 만들기 함수와 공개 조건)을 그대로 써서 보이지 않으면 뺀다.

### 3. 운영자 추천 `marketplaceFeatured`
- 문서 id: `sha256(f"{kind}:{share_id}")[:32]`. 필드 `{kind, share_id, order:int, ends_at|None, added_by, added_at, updated_at}`.
- 새 요청(모두 검토자만, 아니면 403)
  - `marketplace-featured` (GET): 추천 목록(제목 포함, 끝난 것도 `expired: true`로 보임)
  - `marketplace-featured-save` (POST `{kind, share_id, order?, ends_at?}`): 넣기·고치기. 자료가 없거나 보이지 않으면 404. `ends_at`은 지난 시각이면 400.
  - `marketplace-featured-remove` (POST `{kind, share_id}`)
- 넣기·고치기·빼기마다 `auditLogs`에 `{action: "marketplace_featured_add|update|remove", kind, share_id, reviewer_uid, at}`을 남긴다.
- 끝나는 날짜가 지난 추천은 인기 목록에서 저절로 빠진다(문서는 남김).

### 4. 섞는 규칙 — 순수 함수 `mix_popular(auto, featured, limit=10)`
- `auto`: 자동 순위 순서 목록, `featured`: 추천 순서 목록(끝난 것·안 보이는 것은 이미 뺌). 둘 다 `(kind, share_id)` 열쇠를 가진다.
- 같은 열쇠가 양쪽에 있으면 자동 순위 자리에 한 번만 두고 `featured: true` 표시를 단다. 추천 목록에서는 뺀다.
- `g = min(3, len(featured))`
  - `len(auto) >= limit - g`이면: `auto[:limit-g]`를 놓고, 추천 앞 `g`개를 0부터 센 자리 3·6·9(4·7·10번째)에 끼운다.
  - 아니면: `auto` 뒤에 추천을 순서대로 붙여 `limit`까지 자른다.
- 결과 줄마다 `{kind, share_id, rank(1부터), teachers:int|None, featured:bool, source:"auto"|"featured"}`.

### 5. 응답 `marketplace-popular` (교사 로그인 필요, GET)
- `{items: [<search 줄과 같은 모양> + popular: {rank, teachers, featured}], computed_at, count}`.
  - 줄 모양이 검색 결과와 같아야 화면이 같은 포스터를 그릴 수 있다. 지금 줄 만들기 함수를 쓴다.
  - 자동 순위 자료는 `teachers`가 수, 추천만인 자료는 `teachers: None`.
  - 출처: 줄에 `source_label`을 더한다. 교사 공유는 '선생님 공유', 기본 제공은 '생각쑥쑥 기본 제공'. 이름은 넣지 않는다(지금 `item` 상세의 '올린 사람'은 그대로 둔다).
- 0개면 `items: []`다.

### 6. `search`의 `sort=popular`
- `sort` ∈ {newest, popular}. popular면
  - `marketplacePopular/current`(필요하면 다시 계산)의 `counts`에서 교사 1명 이상 쓴 자료만 교사 수 순서로 뽑는다(3명 기준은 첫 장면용이고 여기서는 쓰지 않음).
  - 같은 종류·검색어·조건 거르기를 지금 검색과 같은 방식으로 적용한다.
  - 커서는 `p:<offset>` 형식의 위치 커서다(최신순 커서와 섞이지 않음). 줄에 `popular: {teachers}`를 단다.
  - 최근 30일에 쓰인 기록이 없는 자료는 인기순 결과에 없다. 응답에 `popular_window_days: 30`을 넣어 화면이 '최근 30일 동안 쓰인 자료만 보입니다'를 알릴 수 있게 한다.
- `class_material` 종류도 같은 방식으로 걸러 낸다.

### 7. 공통
- 새 컬렉션 세 개(`marketplaceUsage`, `marketplacePopular`, `marketplaceFeatured`)는 서버만 읽고 쓴다. Firestore 규칙 파일이 있으면 클라이언트 접근을 막는 줄을 더한다(지금 다른 서버 전용 컬렉션 방식과 같게). 색인이 필요하면 `firestore.indexes.json`에 더한다.
- 개인정보: 교사 id·이메일·이름은 응답에 없다. 시험에서 확인한다.
- 새 라우트는 지금 라우트 목록·권한 표 방식 그대로 더한다. API 설명 문서가 있으면 함께 고친다.

## 테스트
- 새 `tests/test_marketplace_popular.py`
  - `count_recent_teachers`: 같은 교사 중복은 1, 30일 경계(정확히 30일 전은 포함, 30일 + 1초 전은 제외), 자료별 분리.
  - 3명 미만 자료는 자동 순위에 없다.
  - `mix_popular`: 자동 0·5·12개 × 추천 0·2·5개에서 자리와 순서, 겹친 자료가 한 번만 + `featured: true`, 10개 제한.
  - 끝난 추천은 빠진다. 막힌·철회된·거절된 자료는 자동·추천 모두에서 빠진다.
  - 검토자가 아닌 교사는 추천 save/remove/list가 403이다. 넣고·고치고·뺀 기록이 `auditLogs`에 남는다.
  - 다운로드·복사 배정·컬렉션 담기·게임 자료 가져오기가 사용 기록을 남기고, 주인 자신의 사용은 남기지 않는다. 기록이 실패해도 원래 요청은 성공한다.
  - `marketplace-popular` 응답에 교사 id·이름이 없다. `source_label`이 맞다.
  - `search?sort=popular`: 교사 수 순서, 조건 거르기, `p:` 커서 다음 쪽, 알 수 없는 정렬은 400.
- 지금 시험이 그대로 통과: `tests/test_marketplace.py`, `tests/test_marketplace_materials.py`, `tests/test_marketplace_payments.py`, 게임 자료 공유 시험(`grep -l game_content_shares tests/*.py`로 찾은 것).
- 돌릴 검사: 위 시험들(`PYTHONPATH=. python -m pytest <파일들> -q` 또는 그 파일들이 쓰는 방식), `PYTHONPATH=. python tests/test_firebase_foundation.py`. 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 화면은 바뀌지 않으므로 서버 시험과 로컬 서버 요청으로 본다.
- 로컬 서버(메인 체크아웃에서 `TG_ROOT='<이 작업 폴더>' python -u tmp/ui-shots/_scripts/run_local_root.py < /dev/null`, 백그라운드, 표준입력 닫기)에 저장소 밖 임시 스크립트로 합성 교사 여러 명과 자료를 만들고, 담기·내려받기를 한 뒤 `marketplace-popular` 응답을 본다(10개·3개·0개 경우).
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다. 로그인 값은 보고에 적지 않는다.

## 건드리지 말 것
- 마켓플레이스 화면(`cloud/site/marketplace.*`), 결제·신고·철회 처리, 지금 검색의 최신순 결과와 커서.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 사용 기록이 정한 네 곳(+수업 자료 경로)에서 남고, 인기 10개가 규칙대로 섞여 나온다.
- 검토자만 추천을 다룰 수 있고 기록이 남는다. 응답에 교사 신원이 없다.
