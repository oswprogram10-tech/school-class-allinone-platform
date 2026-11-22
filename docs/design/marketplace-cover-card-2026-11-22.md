# 작업 카드 MKCOVER — 마켓플레이스 자료 표지 올리기 + 자동 포스터 부품

근거: `docs/design/ui-plan-requests-2026-11-22.md` 8번 '정할 것' 4번(사용자 답 "표지 올리기도"), 5번('선생님 공유'만), 8-2 '정할 것' 2번(비율 2:3~4:3, 자동 포스터 비율).
앞 카드 MKPOP가 main에 들어간 뒤 시작한다(같은 `marketplace.py`를 고치므로).
화면 전체 새 디자인은 다음 카드 MKMAIN이 한다. 이 카드는 표지 저장·올리기 칸과, 표지가 없을 때 쓰는 자동 포스터 그리기 부품을 만든다.

## 지금 상태
- 표지 방식의 본: `cloud/class_exhibitions.py` `set_cover`(301행 부근)·`read_cover`
  - 브라우저에서 webp로 줄여 base64로 보낸다. 300KB 제한, `validate_media_content`로 형식 검사, sha256·크기 무결성 검사, `clear: true`로 지우기, `_audit` 기록.
- 공유 화면 네 곳
  - 문항·문항 묶음: `cloud/site/cloud-learning-ui.js` 문제은행 공유 칸(596행 부근)
  - 자작 게임: `/cloud-games.html#share`(게임 공유 화면)
  - 수업 자료: `cloud/site/marketplace.html` `#material-upload-dialog`와 `marketplace.js`
  - 게임 자료: `cloud/game_content_shares.py`의 공유 절차와 그 화면
- 자료 저장소: `problemShares`, `gameShares`, 수업 자료 저장소(`class_materials` 서비스), `gameContentShares`. 철회는 `status: withdrawn`.
- 검색 줄에는 표지 정보가 없다.

## 목표
- 교사가 자기 자료에 표지 그림(선택)을 올리고, 바꾸고, 지울 수 있다. 네 공유 화면과 마켓플레이스 '내 자료'에서 된다.
- 검색·상세·인기 응답 줄에 `cover: {w, h, v}`가 있어 화면이 그림 높이를 미리 잡을 수 있다.
- 표지가 없는 자료는 자동 포스터를 그리는 부품(`marketplace-poster.js`)으로 그린다.
- 검토자는 자료는 두고 표지만 내릴 수 있다. 철회·삭제하면 표지도 지운다.

## 구현 결정

### 1. 서버: 공통 표지 도움 `cloud/marketplace_covers.py`
- `MarketplaceCovers(db, storage)` 하나를 네 종류가 같이 쓴다. 저장소 쓰기·읽기는 지금 마켓플레이스·수업 자료가 쓰는 저장소 도움 함수를 그대로 쓴다(어느 것을 썼는지 보고).
- 문서 `marketplaceCovers/<sha256(kind:share_id)[:32]>`: `{kind, share_id, owner_id, media_path, byte_size, sha256, width, height, status: active|removed, created_at, updated_at, removed_by?}`. 파일 경로 `marketplace-covers/<uuid>.webp`.
- `save(actor, payload)` — POST `marketplace-cover-save`
  - `{kind, share_id, data_base64, width, height}` 또는 `{kind, share_id, clear: true}`
  - 자료 주인만(종류마다 지금 주인 판단 그대로). 기본 제공 자료는 400.
  - 300KB(`MAX_COVER_BYTES = 300*1024`) 넘으면 413, webp가 아니면 400(`validate_media_content(…, "cover.webp", "image/webp", "image")`).
  - `width`·`height`는 정수, 긴 변 ≤ 960, 비율 `h/w`가 2:3(세로 1.5) ~ 4:3(세로 0.75) 사이. 벗어나면 400. 실제 webp 머리의 크기를 읽을 수 있으면 그것과 맞는지도 본다(못 읽으면 넘김).
  - 바꾸면 옛 파일을 지운다. `auditLogs`에 `marketplace_cover_set|clear`.
- `read(actor, kind, share_id)` — GET `marketplace-cover?kind=…&id=…`
  - 교사 로그인. 그 자료를 지금 검색/상세가 이 교사에게 보여 줄 때만 준다(아니면 404). 무결성 검사는 `read_cover`와 같다.
  - 응답 머리 `Cache-Control: private, max-age=86400`, 주소에 `v`(문서 `updated_at` 짧은 값)를 붙여 바뀌면 새로 받는다.
- `remove_by_reviewer(actor, payload)` — POST `marketplace-cover-remove` (검토자만, `self.games._reviewer_uid`)
  - `status: removed`, 파일 지움, `removed_by`, `auditLogs`에 `marketplace_cover_moderated`. 주인이 새로 올리면 다시 쓸 수 있다.
- 철회·삭제 연결: 네 종류의 철회(주인 철회, 검토자 'withdrawn' 결정)·삭제 경로에서 `covers.drop(kind, share_id)`를 부른다. 실패해도 철회는 막지 않는다(경고 로그). 찾은 경로를 보고한다.
- 줄에 표지 정보: `search`·`item`·`marketplace-popular` 줄 만들기에서 `cover: {w, h, v} | None`을 단다. 한 쪽(page)마다 표지 문서를 한 번에 묶어 읽는다(`get_all` 또는 `in` 조회, 줄마다 따로 읽지 않음).

### 2. 브라우저: 자동 포스터 부품 `cloud/site/marketplace-poster.js`
- `window.MarketPoster = { ratio(row), draw(canvas, row, {theme}), thumbUrl(row, size) }`, Node 시험용 `module.exports`도 낸다(순수 부분 `ratio`, `layoutTitle`).
- 비율(가로:세로): 문항 3:4, 게임 4:5, 수업 자료 2:3, 게임 자료 1:1. 제목이 18자를 넘으면 같은 종류 안에서 한 단계 길게(3:4→2:3, 4:5→3:4, 2:3 그대로, 1:1→4:5). 표지가 있으면 `cover.h/cover.w`가 비율이다.
- 그림: 2D 캔버스. 종이 바탕(살짝 바랜 색 + 미세한 결 무늬), 종류별 바탕색·무늬(문항: 줄 공책 줄, 게임: 점 격자, 수업 자료: 큰 원 두 개, 게임 자료: 사선), 큰 제목(줄 바꿈·말줄임 `layoutTitle`), 아래 작은 줄 '교과 · 학년', 출처('선생님 공유' 또는 '생각쑥쑥 기본 제공'). 이름은 그리지 않는다.
- 색: 마켓플레이스 CSS 사용자 속성(`--mk-kind-problem` 등)에서 읽는다. 이 카드에서 `marketplace.css`에 종류 색 4개를 사용자 속성으로 정한다(밝은·어두운 테마 각각). 이 넷과 종이 바탕 두 개 말고 새 색은 없다.
- 글꼴: 페이지가 쓰는 한국어 글꼴(`document.fonts.ready` 뒤 그림). 캔버스에 한글이 제대로 찍히는지 사진으로 확인한다.
- `thumbUrl`: 같은 줄·크기는 한 번만 그려 `Map`에 담아 둔다(blob URL).

### 3. 브라우저: 표지 고르기 부품 `cloud/site/marketplace-cover.js`
- `window.MarketCover.open({row, onSaved})`: 대화 상자(`<dialog>`, 지금 `market-dialog` 모양).
  - 파일 고르기(`accept="image/*"`) → 캔버스로 읽기 → '원래 비율'(2:3~4:3로 맞춤)과 '세로 포스터(3:4)' 중 고르기 → 자르는 틀을 끌어서 위치 맞추기(마우스·터치·화살표 키) → 긴 변 960px webp(`toBlob('image/webp', q)`). 300KB를 넘으면 품질을 .85→.7→.55로 낮춰 다시 만들고, 그래도 넘으면 알린다.
  - 오른쪽에 같은 크기의 자동 포스터를 나란히 보이고, '이 표지 쓰기' / '자동 포스터 쓰기(표지 없음)'를 고른다.
  - 권리 확인 체크: '표지 그림도 내가 쓸 권리가 있습니다'. 안내: '학생 얼굴·이름처럼 개인정보가 보이는 그림은 쓰지 마세요.' 체크해야 저장된다.
  - 브라우저에서 다시 그리므로 EXIF는 빠진다.
- 네 공유 화면에 '표지 그림(선택)' 칸을 하나씩 더한다. 공유가 끝나 `share_id`가 생긴 뒤 표지를 올린다(공유 절차 자체는 바꾸지 않음). 표지 올리기가 실패해도 공유는 끝난 것으로 두고 '표지는 나중에 내 자료에서 넣을 수 있습니다'를 알린다.
- 마켓플레이스 '내 자료' 줄마다 '표지 넣기·바꾸기'와 '표지 지우기'(있을 때만)를 더한다.
- 검토자에게만 상세 대화 상자에 '표지만 내리기' 버튼(확인 대화 후)을 더한다.
- 검색 결과 지금 카드 왼쪽(또는 위)에 작은 표지 칸(표지 또는 자동 포스터)을 넣어 줄을 맞춘다. 카드 전체 새 모양은 MKMAIN이 한다. 이 카드에서는 칸 하나만 넣는다.
- 스크립트는 그 화면 html에만 넣는다(`marketplace.html`, 게임 공유 화면 html, 교사 essay.html — 문항 공유가 교사 화면 안이므로). 학생 html에는 넣지 않는다.

### 4. 공통
- 새 문구: 위 칸 이름·버튼·안내·오류 문구뿐이다. 파일 줄바꿈은 원래대로.
- 새 라우트는 지금 라우트 표·권한 방식으로 더한다.
- `public-home.css`는 고치지 않는다. 마켓플레이스 쪽 CSS만 고친다.

## 테스트
- 새 `tests/test_marketplace_covers.py`
  - 네 종류 모두 주인 저장·바꾸기·지우기 성공, 남의 자료 403, 기본 제공 400.
  - 300KB 초과 413, webp 아님 400, 비율 벗어남·긴 변 960 초과 400.
  - 읽기: 보이는 자료만, 무결성 깨지면 409, 검토자 내리기 뒤 404, 검토자 아님 403, 기록 남음.
  - 철회(주인·검토자)·삭제 뒤 표지 문서·파일이 지워진다.
  - 검색 한 쪽에서 표지 문서를 묶어 읽는다(가짜 db 호출 수 확인). 줄에 `cover`가 있다.
- 새 `tests/test_marketplace_poster.js`: `ratio`(네 종류, 긴 제목 한 단계, 표지 비율 우선), `layoutTitle` 줄 나누기·말줄임.
- 지금 시험 그대로 통과: `tests/test_marketplace.py`, `tests/test_marketplace_materials.py`, `tests/test_marketplace_payments.py`, `tests/test_marketplace_popular.py`, `tests/test_marketplace_ui.js`, `tests/test_marketplace_game_content_browser.js`, 게임 자료 공유 시험.
- 브라우저 시험은 `NODE_PATH=D:/ThinkGrow-Work/thinkgrow-school-apply/node_modules`. `PYTHONPATH=. python tests/test_firebase_foundation.py`. 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 같은 로컬 서버·합성 교사. 네 공유 화면에서 표지 올리기, '내 자료'에서 바꾸기·지우기, 세로로 긴 그림·가로로 긴 그림 자르기, 검토자 내리기(합성 검토자 uid는 로컬 환경 변수로만)를 해 본다.
- 사진(저장소 밖 `…\scratchpad\shots-mkcover\`): 표지 고르기 대화(PC·휴대폰 390), 자동 포스터 네 종류(밝은·어두운), 검색 카드의 표지 칸.
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다. 로그인 값은 보고에 적지 않는다.

## 건드리지 말 것
- 공유 절차(검토·권리 확인·게시)의 기존 단계, 결제, 신고 처리, 다운로드 묶음.
- 서비스 홈(`/`)과 `public-home.css`, 학생 화면.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 네 공유 화면과 '내 자료'에서 표지를 넣고·바꾸고·지울 수 있고, 서버가 크기·형식·비율·주인을 검사한다.
- 줄에 `cover` 크기가 있고, 표지가 없으면 자동 포스터가 그려진다. 철회하면 표지가 지워지고, 검토자는 표지만 내릴 수 있다.
