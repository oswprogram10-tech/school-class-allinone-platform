# 작업 카드 SHOWENTER — 전시실 들어가기 연출: 처음은 인트로, 그 뒤는 확대 (교사만)

근거: `docs/design/ui-plan-requests-2026-11-22.md` 6번 6-3의 '정한 것'과 '범위: 교사만'.
레퍼런스는 Scrolltide의 Intro Loader와 Zoom Reveal 영상이다. 유료 부품이므로 코드를 사거나 베끼지 않고 느낌만 참고해 새로 만든다. WebGL·외부 라이브러리는 쓰지 않는다.
앞 카드 SHOWSTACK(교사 쌓기 슬라이더)이 main에 들어간 뒤 시작한다.

## 지금 상태
- `cloud/site/cloud-class-showcase-ui.js` `createExhibitionApp`
  - '들어가기'(`onEnter`) → `openExhibition(row)` → `toWall()`
  - `enterStage('wall')`이 무대를 비우고 `showcase-stage-in`(0.35초, 97%에서 커지기)을 붙인다.
- 작품 벽 머리(`showcase-wall-head`)에는 달·제목(h2)·기간·설명이 있다. 머리 그림은 없다.
  - 전시회 표지 주소는 `exCoverUrl(cId, row.id)`(`row.has_cover`일 때)다.
- 작품 벽 칸 그림은 `cardThumb(item, cId)`로 만든다.

## 목표 (교사)
- **로그인 뒤 처음 들어갈 때 → 인트로**(약 2~2.5초)
  1. 어두운 막 위 가운데에 전시회 이름이 낱말씩 나타난다.
  2. 그 전시회 작품 그림 최대 6점이 양옆에서 흘러 올라간다.
  3. 화면이 가운데 세로선에서 좌우로 갈라지며 작품 벽이 열린다.
  - 누르거나 Esc·Enter·Space를 누르면 바로 작품 벽으로 건너뛴다.
- **그 뒤 → 확대**(약 0.7초): 슬라이더 앞 표지 카드가 커지며 작품 벽 머리 그림 자리로 가고, 그대로 작품 벽이 된다.
- 학생은 지금처럼 `showcase-stage-in`만 쓴다.

## 구현 결정

### 1. '이번 로그인에서 처음'을 판단하기
- `학생용_프로그램/essay.js` 로그인 성공 처리에서 교사이고 새 로그인일 때(`resumeSession`이 아닐 때, LOGINFAST와 같은 조건) 아래를 저장한다.
  - `sessionStorage['thinkgrow-login-at'] = String(Date.now())`
  - 로그아웃 처리에서는 이 값을 지운다.
  - 실패(저장소 막힘)는 무시한다. essay.js 변경은 이 두 곳뿐이다.
- 전시실은 들어갈 때 `loginAt = sessionStorage['thinkgrow-login-at'] || 'tab'`과 `sessionStorage['thinkgrow-showcase-intro']`를 비교한다.
  - 다르면 인트로를 보이고, 끝(또는 건너뜀) 뒤 `thinkgrow-showcase-intro = loginAt`으로 적는다.
  - 같으면 확대를 쓴다.
  - 그래서 새로 로그인하면 다시 인트로가 나온다. 새로 고침이나 메뉴 이동 뒤에는 확대가 나온다. 새 탭은 한 번 인트로가 나올 수 있다(계획에서 괜찮다고 정함).
- 저장소를 읽지 못하면 확대를 쓴다(인트로를 매번 보이지 않게).

### 2. 들어가기 흐름 바꾸기 (교사만)
- `onEnter`가 앞 카드 DOM과 사각형을 넘길 수 있게 한다.
  - 바퀴 쪽에서 `opts.onEnter(item, index, {card, rect})`를 보낸다. 셋째 인자는 덧붙이는 것이라 기존 호출은 그대로 된다.
  - 쌓기 방식에서만 쓴다.
- `openExhibition(row, from)`
  - 교사이고 움직임 줄이기가 아니면, 작품 목록을 먼저 불러오면서 연출을 시작한다.
  - 둘 다 끝나면 작품 벽을 그린다.
  - 연출이 목록보다 먼저 끝나면 '작품을 불러오는 중입니다.'를 지금처럼 보인다.
- `enterStage('wall')`의 `showcase-stage-in`은 이 두 연출을 쓸 때 붙이지 않는다(겹치지 않게).

### 3. 인트로 (`showcase-intro`)
- `document.body`에 고정 막 `<div class="showcase-intro" role="presentation">`을 붙인다.
  - 바탕 `rgba(10, 12, 16, .96)`
  - 그 위에 아래를 둔다.
    - 가운데 이름: 전시회 제목, 명조 글꼴, `clamp(28px, 5vw, 64px)`
    - 양옆 그림 칸 기둥 두 개
    - 왼쪽·오른쪽 반쪽 막(갈라짐용)
  - 연출 동안 `aria-live="polite"` 숨김 칸에 '「<제목>」 전시회에 들어갑니다'를 한 번 읽힌다.
- 시간표(합 약 2.3초, WAAPI)
  - 0~0.8초: 이름 낱말마다 아래에서 올라오며 나타난다(낱말 간격 120ms).
  - 0.3~1.7초: 그림 칸들이 양옆 기둥에서 아래에서 위로 흘러 올라간다.
    - 작품 벽 목록의 앞 6점 그림을 쓴다. 작은 그림 주소는 `cardThumb`와 같은 출처다.
    - 그림이 없으면 기둥을 비운다.
  - 1.7~2.3초: 이름이 흐려지고, 반쪽 막 둘이 `translateX(∓100%)`로 갈라지며 뒤의 작품 벽이 보인다.
- 작품 벽은 1.7초 시점에 막 뒤에서 이미 그려져 있어야 한다. 목록이 늦으면 막 뒤에 '불러오는 중'이 보여도 된다.
- 건너뛰기: 막을 누르거나 Esc·Enter·Space면 모든 애니메이션을 `finish()`하고 막을 없앤다.
  - 키 처리기는 막이 있는 동안만 둔다.
  - 끝나면 포커스를 작품 벽 제목(h2, `tabIndex=-1`)으로 옮긴다.
- 작품이 0점이면 그림 기둥 없이 이름과 갈라짐만 쓴다(약 1.6초).

### 4. 확대 (`showcase-zoom`)
- 시작 사각형은 바퀴가 넘긴 앞 카드 `rect`다. `rect`가 없으면(목록으로 보기 등) 무대 가운데 작은 사각형에서 시작한다.
- 고정 위치 복제 `<div class="showcase-zoom">`를 시작 사각형에 놓는다.
  - 안에 표지 그림(`exCoverUrl`)을 `object-fit: cover`로 넣는다.
  - 표지가 없으면 그 전시회 색(`.tgx-theme-*`와 같은 색, 새 색 없음)으로 채운 칸에 첫 글자를 둔다.
- 작품 벽 머리에 **머리 그림 칸**(`.showcase-wall-cover`)을 새로 둔다.
  - 교사만, 표지가 있을 때만이다.
  - 가로 전체·높이 `clamp(120px, 22vw, 220px)`·모서리 16px, `object-fit: cover`다.
  - 제목 위에 둔다. 학생 작품 벽은 그대로다.
- 움직임
  - 0.7초, `cubic-bezier(.2,.8,.2,1)`. 복제가 시작 사각형에서 머리 그림 칸 사각형으로 커지며 간다(`transform: translate+scale`, FLIP 방식).
  - 동시에 바퀴 무대는 `opacity 0`으로 흐려진다.
  - 작품 벽 나머지(제목·칸들)는 0.35초부터 `opacity 0→1`, `translateY(8px)→0`이다.
  - 끝나면 복제를 없애고 진짜 머리 그림을 보인다.
- 표지가 없는 전시회는 머리 그림 칸이 없다. 그 경우 복제는 작품 벽 제목 자리로 줄어들며 흐려진다.

### 5. 움직임 줄이기·고대비
- 움직임 줄이기: 인트로·확대 둘 다 쓰지 않고 지금 `showcase-stage-fade`만 쓴다. 인트로 본 표시도 적지 않는다.
- 고대비: 인트로·확대는 그대로 쓰되 흐림·반투명 대신 불투명 색을 쓴다(`rgba(0,0,0,1)` 막).

### 6. 공통
- 교사만 바꾼다(`teacher` 값으로 나눔). 학생 전시실의 들어가기는 지금 그대로다.
- 새 16진수 색 금지. 새 문구는 위 읽기 문구 하나다. 파일 줄바꿈은 원래대로.
- 연출 코드는 `cloud-class-showcase-ui.js` 안에 작은 함수(`playIntro`, `playZoom`)로 둔다. 함수 머리 주석에 레퍼런스(느낌만)를 적는다.
- 전시실을 나가거나(`destroy`) 다른 화면으로 가면 진행 중 연출과 막을 정리한다. 막이 남으면 안 된다.

## 테스트
- 전시실 시험(`grep -rlE "cloud-class-showcase-ui|createExhibitionApp|showcase" tests`로 찾은 것)에 더한다.
  - 처음 판단: `thinkgrow-login-at`과 `thinkgrow-showcase-intro`가 다르면 인트로, 같으면 확대다. 저장소 예외면 확대다. 움직임 줄이기면 둘 다 아니다.
  - 인트로 건너뛰기(Esc) 뒤 막이 없고 표시가 적힌다.
  - 학생(`teacher:false`)은 인트로·확대 함수가 불리지 않는다.
  - `destroy` 뒤 막이 남지 않는다.
- `essay.js` 로그인·로그아웃에서 `thinkgrow-login-at`이 적히고 지워진다. 로그인 처리를 VM으로 다루는 기존 시험이 있으면 거기에 더하고, 없으면 보고한다.
- 돌릴 검사
  - 위 시험, 바퀴 시험
  - `node --test tests/test_login_next.js tests/test_teacher_meadow_reveal.js`
  - `PYTHONPATH=. python tests/test_design_tokens.py`, `node --test tests/test_firebase_cloud_ui.js`
  - 브라우저 시험은 `NODE_PATH=D:/ThinkGrow-Work/thinkgrow-school-apply/node_modules`
- 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- SHOWSTACK 카드와 같은 서버·합성 전시회 준비를 한다(`seed_teacher.py`, `seed_showcase.py`).
- 녹화(저장소 밖 `…\scratchpad\shots-showenter\`, 1280×800·390×844)
  1. 로그인 → 전시실 → 들어가기(인트로)
  2. 빵부스러기로 돌아와 다른 전시회 들어가기(확대)
  3. 새로 고침 뒤 들어가기(확대)
  4. 로그아웃·다시 로그인 뒤 들어가기(인트로)
  - `record_showcase.cjs`를 고쳐 쓰지 말고, 필요하면 저장소 밖 임시 스크립트로 녹화한다.
- 건너뛰기(Esc) 한 번, 표지 없는 전시회 한 번, 작품 0점 전시회 한 번(`seed_showcase.py`의 '겨울 준비'는 준비 중 전시)을 본다.
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다. 로그인 값은 보고에 적지 않는다.

## 건드리지 말 것
- 학생 전시실, 바퀴·쌓기 슬라이더 모양(SHOWSTACK), 작품 하나 보기(다음 카드), 서버 API.
- 로그인 연출(LOGINFAST·잎·들판)과 그 저장 값(`thinkgrow-meadow-intro-day`).
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 교사: 로그인 뒤 처음 들어가면 인트로(약 2.3초, 건너뛰기 됨), 그 뒤로는 표지가 커지며 작품 벽 머리 그림이 되는 확대(약 0.7초)가 나온다(녹화).
- 새로 로그인하면 다시 인트로가 나온다. 움직임 줄이기에서는 지금처럼 서서히 나타나기만 한다.
- 학생은 지금 그대로다. 연출 뒤 막이 남지 않는다.
