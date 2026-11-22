# 작업 카드 MKMAIN — 마켓플레이스 본 메뉴(모든 자료 찾기) 새 디자인

근거: `docs/design/ui-plan-requests-2026-11-22.md` 8-2 전체('고칠 방향', '정할 것' 1·2·3번 — 사용자 답 "종류별 줄로", "벽돌 쌓기", "새 스위치 쓰기"), 8번 '정할 것' 5번('선생님 공유'만).
레퍼런스: Refero의 SAVEE(포스터 격자), Stocksy(조건 칩), Resend(큰 제목 + 칩 뼈대), Miroverse(종류별 줄), Cosmos(벽돌 쌓기). 느낌만 참고한다. 외부 라이브러리는 쓰지 않는다.
앞 카드 THEMESW·MKPOP·MKCOVER가 main에 들어간 뒤 시작한다(테마 스위치 부품, `sort=popular`, `cover` 크기, `MarketPoster`를 쓴다).
인기 자료 장면(첫 화면)은 다음 카드 MKFLOOR가 한다. 이 카드에서 '인기 자료' 알약 버튼은 만들어 두되 `hidden`이다.

## 지금 상태
- `cloud/site/marketplace.html`(324행), `marketplace.js`(1655행), `marketplace.css`(145행). `public-home.css`를 같이 쓴다.
- 머리 `.market-head`(제목·설명·'앱 변환기·교사 화면으로·게임 관제실'), 도구 `.market-toolbar`(검색 폼 `#search-form`, 탭 `.tab-row`/`data-tab`, `.sort-note` '최신순', `<details id="more-filters">` 조건들, `.head-actions` 공유·컬렉션·결제 내역·내 자료·신고 검토), 결과 `#result-grid`, `#more-button` '다음 페이지', 상세 `#detail-dialog`.
- 위쪽 막대 `.site-header`: 서비스 홈·교사 화면 링크, `#theme-toggle`, `#session-state`.
- 시험: `tests/test_marketplace_ui.js`, `tests/test_marketplace_game_content_browser.js`(id·글자에 기대는 곳이 있다).

## 목표
- 위쪽 막대·큰 제목 '모든 자료'·알약 검색·종류 칩·정렬(최신순·인기순)·조건 판·고른 조건 칩으로 머리를 다시 짠다.
- 검색어·조건 없이 '전체'면 종류별 가로 줄 네 개, 그 밖에는 포스터 벽돌 쌓기 격자다.
- 상세는 '집어 든 판'(왼쪽 큰 포스터, 오른쪽 설명·사양 표·버튼, 아래 '다음 자료')이다.
- 테마 버튼은 THEMESW의 새 스위치다.
- 검색·조건·커서·담기·내려받기·신고·철회·결제 동작과 서버 요청은 그대로다(인기순 정렬만 새로).

## 구현 결정

### 1. 지킬 것
- `marketplace.js`가 쓰는 id(`search-form`, `search-input`, 조건 입력 id 전부, `reset-filters`, `open-share`, `open-collections`, `open-payment-orders`, `open-mine`, `open-reports`, `open-converter`, `result-grid`, `more-button`, `market-status`, `detail-dialog`, `detail-body`, 각 대화 상자 id)는 그대로 둔다. 자리만 옮긴다.
- 조건 입력 칸·선택지·검사 문구는 그대로다.
- 바꾸는 모양은 모두 `marketplace.css`에서 `body.market-page`(새로 붙이는 class) 아래로 덮어써 `public-home.css`를 쓰는 서비스 홈에 번지지 않게 한다. `public-home.css`는 고치지 않는다.
- 새 16진수 색은 MKCOVER가 정한 종류 색 4개·종이 바탕 말고는 없다. 그 밖은 `tokens.css` 값이다.

### 2. 위쪽 막대
- 왼쪽: '생각쑥쑥 마켓플레이스' + 한 줄 소개(작게).
- 오른쪽 알약 버튼(반투명 테두리): '인기 자료'(`#open-popular`, 이 카드에서는 `hidden`), '자료 공유하기'(`#open-share`를 여기로), '내 자료'(누르면 작은 메뉴: 내 자료 `#open-mine`, 내 컬렉션 `#open-collections`, 결제 내역 `#open-payment-orders`), 테마 스위치, '더 보기'(작은 메뉴: 앱 변환기 `#open-converter`, 교사 화면으로, 게임 관제실, 서비스 홈, 자료 신고 검토 `#open-reports`(검토자만, 지금 보이기 조건 그대로)).
- 메뉴는 `<button aria-haspopup="menu" aria-expanded>` + `role="menu"` 목록. Esc로 닫고 포커스를 버튼으로 되돌린다. 바깥 누르면 닫힌다.
- `#session-state`는 막대 오른쪽 끝에 작게 그대로 둔다.
- 테마 스위치: `marketplace.html`에 `/학생용_프로그램/theme-switch.css`·`theme-switch.js`를 불러오고 `#theme-toggle`에 `data-theme-switch`를 단다. 둘레는 알약 버튼과 같은 반투명 테두리 작은 트랙(로그인 화면의 '작은 트랙'과 같은 방식, 높이 44px)이다. 저장은 지금처럼 `theme.js`다.
- 휴대폰(≤700px): 왼쪽 이름만, 오른쪽은 스위치와 '메뉴' 버튼 하나(위 버튼들을 모두 담은 아래에서 올라오는 판). 가로 스크롤이 생기면 안 된다.

### 3. 머리
- 왼쪽 큰 제목 '모든 자료'(`h1`, `clamp(36px, 6vw, 72px)`, 굵게). 오른쪽 알약 검색(검색 폼을 여기로, 버튼 '검색'은 돋보기 아이콘 + 숨은 글자). 휴대폰은 검색이 제목 아래 한 줄이다.
- 칩 줄: 종류 탭을 칩으로(`role="tablist"`·`data-tab` 그대로). 고른 칩은 밝게 채운다. 줄 끝에 '조건' 알약(`#open-filters`, 고른 조건 수 배지)과 정렬 칸.
- 정렬: '최신순 · 인기순' 두 칸 알약(`role="radiogroup"`). 인기순이면 검색 요청에 `sort=popular`를 붙인다. 응답에 `popular_window_days`가 있으면 결과 위에 '최근 30일 동안 쓰인 자료만 보입니다'를 작게 알린다. 커서는 응답의 `next_cursor`를 그대로 쓴다.
- 고른 조건 칩: 머리 아래 '과학 ×', '5학년 ×'처럼. 누르면 그 조건만 지우고 다시 찾는다. 칩 줄 끝 '조건 지우기'(`#reset-filters`를 여기로 옮기거나 같은 동작의 새 버튼이 그것을 누름).
- 설명 문단 '교사가 게시한 문항과 …'은 제목 아래 작은 글로 남긴다(로그인 필요 안내가 들어 있음).

### 4. 조건 판
- `<details id="more-filters">`를 `<dialog id="filter-panel">`(PC: 오른쪽에서 밀려 나오는 판, 폭 360px / 휴대폰: 아래에서 올라오는 판)으로 바꾼다. 안의 `filter-row`·`fit-row`·제목은 그대로 옮긴다.
- 판 아래 '결과 보기'(닫고 찾기)와 '조건 지우기'. 입력 바뀔 때마다 찾지 않고 '결과 보기'에서 찾는다(지금 동작이 바뀌면 그때 맞춘다 — 지금 `marketplace.js`가 입력마다 찾는지 먼저 보고 같은 시점을 유지한다).
- `data-filter` 종류별 보이기 규칙은 그대로다.
- 시험이 `#more-filters`에 기대면 시험을 새 판에 맞추고 보고한다.

### 5. 종류별 줄 (검색어 없음 + '전체' + 조건 없음 + 최신순)
- 줄 순서: '새로 올라온 문항'(problem), '새 게임'(game), '수업 자료'(class_material), '게임 자료'(game_content). 인기 자료는 넣지 않는다.
- 줄마다 지금 검색 요청을 종류별로 한 번(`type`, `sort=newest`, `page_size=12`). 넷을 같이 부르고 온 줄부터 그린다. 기다리는 동안 회색 포스터 자리 6개.
- 줄 모양: `<section aria-labelledby>`, 왼쪽 큰 줄 제목, 오른쪽 '모두 보기 →'. 카드는 가로로 놓이고 높이가 같다(카드 폭이 비율대로 다름). PC는 양 끝 화살표 버튼(읽기 이름 '새 게임 다음 카드'·'이전 카드')과 가로 스크롤, 휴대폰은 손가락으로 민다(`scroll-snap-type: x proximity`).
- 줄 안 키보드: 왼쪽·오른쪽 화살표로 카드 포커스를 옮긴다(로빙 tabindex, 줄 하나가 Tab 한 번).
- '모두 보기': 그 종류 칩을 고른 격자(최신순). 주소에 `?tab=game`을 `history.pushState`로 남긴다. 뒤로 가기(`popstate`)면 줄 화면으로 돌아온다. 처음 들어올 때 `?tab=`이 있으면 그 격자로 연다.
- 빈 줄은 숨긴다. 모두 비면 '아직 공유된 자료가 없습니다'와 '자료 공유하기' 버튼.

### 6. 포스터 카드와 벽돌 쌓기 격자
- 카드: 위에 포스터(표지 `marketplace-cover?…&v=` 또는 `MarketPoster.thumbUrl`), 그 위 작은 표 하나(태그 대신 상태 표 하나만, 예: '게임 관제실에 아직 없음'), 아래 정보 한 줄(종류 색 점 + '게임 · 수학 · 5학년'), 굵은 제목(두 줄 말줄임), 출처('선생님 공유' / '생각쑥쑥 기본 제공'. 인기순이면 '담은 선생님 12명'). 카드 전체가 하나의 버튼(누르면 상세). 이름은 쓰지 않는다.
- 포스터 칸 높이는 `aspect-ratio`(표지 `cover.w/h` 또는 `MarketPoster.ratio`)로 그림 오기 전부터 잡는다. 그림은 `loading="lazy"`.
- 마우스 올리기: 포스터가 `translateY(-4px) rotate(-.6deg)`, 그림자가 길어진다(0.2초). 움직임 줄이기면 그림자만.
- 벽돌 쌓기: 새 `cloud/site/marketplace-masonry.js`의 `MarketMasonry.place(container, cards, columnCount)`.
  - 열 수 PC(≥1024) 4, 태블릿(701~1023) 3, 휴대폰 2. `ResizeObserver`로 열 수가 바뀔 때만 다시 놓는다.
  - 정렬 순서대로 가장 짧은 열에 넣는다. 열 높이는 카드 비율로 계산한다(그림이 와도 다시 놓지 않음).
  - DOM 순서는 정렬 순서 그대로 두고(Tab·읽기 순서), 자리만 CSS 격자(`grid-row: span n`, 행 높이 4px 방식) 또는 절대 위치로 정한다. CSS `columns`는 쓰지 않는다.
  - '더 보기'(`#more-button`, 글자를 '더 보기'로)는 새 카드만 이어서 가장 짧은 열부터 붙이고, 이미 놓인 카드는 움직이지 않는다.
  - 카드마다 숨은 글자 '3번째 자료'.
  - 순수 계산(`columnsFor(width)`, `assign(ratios, columnCount, prevHeights)`)은 Node 시험용으로 `module.exports`도 낸다.

### 7. 상세 '집어 든 판'
- 지금 `#detail-dialog`·`#detail-body`를 쓰고 안의 배치를 바꾼다. 버튼·동작·문구는 지금 것 그대로다(담기, 내려받기, 실행, 신고, 철회, 검토자 '표지만 내리기' 등).
- PC: 왼쪽 큰 포스터(최대 높이 `min(70vh, 640px)`), 오른쪽 설명 판(종류 색 점 + '게임 · 2026', 큰 제목, 설명, 사양 표, 버튼). 휴대폰: 전체 화면 판, 포스터 위·설명 아래.
- 사양 표(`<dl>`): 지금 대화 상자의 수업 적합 정보(성취기준, 소요 시간, 기기, 준비물, 검토 상태), 교과, 학년, 버전, 게시일, 실행 방식(게임) 또는 문항 수(문항), 담은 선생님 수(있으면). 지금 상세의 '올린 사람' 칸은 그대로 둔다.
- 판 아래 '다음 자료: 이름' 버튼 — 지금 격자(또는 그 줄) 순서의 다음 자료로 넘긴다. 끝이면 숨긴다.
- 열 때 포스터가 카드 자리에서 커지는 작은 연출(FLIP, 0.25초). 움직임 줄이기면 없음.
- 검토자 '추천에 넣기·빼기' 버튼(MKPOP API)은 MKFLOOR에서 넣는다. 이 카드에서는 넣지 않는다.

### 8. 다른 대화 상자·바탕
- '자료 공유하기', '수업 자료 공유하기', '내 컬렉션', '내 자료', 결제·신고 대화 상자는 같은 색·글자·알약 버튼으로 맞춘다(CSS만). 안의 절차·문구는 바꾸지 않는다.
- 바탕: 어두운 화면은 따뜻한 짙은 갈색·검정, 밝은 화면은 미색. `tokens.css`에 맞는 값이 없으면 `marketplace.css`에 `--mk-bg`·`--mk-bg-dark` 두 개를 정하고 보고한다(새 색은 이 둘과 MKCOVER 것뿐).
- 마루 나뭇결 옅은 바탕은 MKFLOOR가 만든다. 이 카드에서는 하지 않는다.

### 9. 접근성·고대비
- 칩·정렬은 키보드로 다룰 수 있다. 메뉴·판·대화 상자는 포커스를 가두고 닫으면 되돌린다.
- 고대비(`body.theme-high-contrast`)에서는 반투명·그림자 대신 테두리를 쓴다.

## 테스트
- `tests/test_marketplace_ui.js`에 더한다.
  - 검색어·조건 없음 + '전체' → 종류별 줄 네 개 요청(`type`별, `page_size=12`), 빈 줄 숨김, 모두 빔 → 빈 안내.
  - 검색어 있음 또는 칩 고름 → 격자, '모두 보기' → `?tab=` + 격자, 뒤로 가기 → 줄 화면.
  - 인기순 → 요청에 `sort=popular`, 30일 안내.
  - 고른 조건 칩 × → 그 조건만 지워짐.
  - 카드 글에 사람 이름이 없고 출처가 맞다.
  - 상세 '다음 자료'가 격자 순서대로 넘어간다.
- 새 `tests/test_marketplace_masonry.js`: `columnsFor`(경계 700/701/1023/1024), `assign`(가장 짧은 열, 정렬 순서, 이어 붙일 때 이미 놓인 것 그대로).
- 지금 시험 그대로 통과(id 이동에 맞춘 고침은 보고): `tests/test_marketplace_ui.js` 기존 시험, `tests/test_marketplace_game_content_browser.js`, `tests/test_marketplace_poster.js`, 서버 시험 `tests/test_marketplace.py` 등은 영향 없음을 확인.
- 서비스 홈(`/`)이 그대로인지: `public-home.css`가 바뀌지 않았음을 diff로, 그리고 사진으로.
- 브라우저 시험은 `NODE_PATH=D:/ThinkGrow-Work/thinkgrow-school-apply/node_modules`. 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 같은 로컬 서버·합성 교사. 저장소 밖 임시 스크립트로 자료 0개, 3개, 40개 넘게(표지 있는 것·없는 것 섞어서, 네 종류) 만든다.
- 사진(저장소 밖 `…\scratchpad\shots-mkmain\`): PC 1280·태블릿 768·휴대폰 390, 밝은·어두운 화면에서 종류별 줄, 격자(최신순·인기순), 조건 판, 고른 조건 칩, 상세 판, '내 자료' 메뉴, 휴대폰 메뉴 판. 지금 사진 `tmp/ui-shots/교사화면-20261122/PC-1280/15-수업자료-마켓플레이스-1280-1.png`와 나란히 비교. 서비스 홈 한 장.
- 키보드만으로 검색·칩·조건 판·격자·상세·다음 자료를 다뤄 본다.
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다. 로그인 값은 보고에 적지 않는다.

## 건드리지 말 것
- 서버 API(인기순은 MKPOP에서 이미 됨), 결제·신고·철회·다운로드 절차, 공유 절차 안의 단계와 문구.
- 서비스 홈과 `public-home.css`, 교사 대시보드, 학생 화면.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 위쪽 막대·큰 제목·칩·정렬·조건 판·조건 칩이 있고, 줄 화면과 벽돌 쌓기 격자가 조건에 따라 바뀐다(주소·뒤로 가기 포함).
- 포스터 카드가 그림 전에도 높이를 잡고, '더 보기'에 기존 카드가 움직이지 않는다.
- 상세가 집어 든 판 모양이고 기존 버튼이 모두 있다. 테마 스위치가 새 부품이다. 서비스 홈은 그대로다.
