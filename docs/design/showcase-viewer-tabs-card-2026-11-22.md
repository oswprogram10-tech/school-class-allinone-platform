# 작업 카드 SHOWVIEW — 전시실 작품 하나 보기: 왼쪽 목록 탭 + 오른쪽 큰 액자 (교사만)

근거: `docs/design/ui-plan-requests-2026-11-22.md` 6번 6-2와 '정한 것(6번 남은 결정)'.
레퍼런스는 Scrolltide의 Hover Tabs 영상이다. 유료 부품이므로 코드를 사거나 베끼지 않고 느낌만 참고해 새로 만든다.
사용자 결정(2026-11-22):
- 긴 목록은 목록 안에서 스크롤한다.
- 휴대폰은 액자 아래 가로 목록으로 한다.
- 교사만 바꾼다.

앞 카드 SHOWSTACK·SHOWENTER가 main에 들어간 뒤 시작한다.

## 지금 상태
- `cloud/site/cloud-class-showcase-ui.js` `showItem(index)`(1282행 부근)는 작품마다 무대를 통째로 다시 만든다.
  - 왼쪽 `.showcase-viewer-main`: 본문 글, 첨부 갤러리(`renderMediaGallery`)
  - 오른쪽 `.showcase-viewer-label`: 제목, 작성자, 상태, 전시회 설명, 선생님 말씀, 이전·다음·번호
  - 아래: 댓글
  - 넘길 때 연출은 없다. 화면을 40px 넘게 옆으로 밀면 넘어간다.
- 작품 목록 `state.items`(작품 벽에서 불러온 것)의 각 항목
  - `title`, `author_label`/`student_name`, `cover`(`{id}`), `media_kinds`, `content_preview`, `status`
  - 그림 주소는 `mediaUrl({classId, showcaseId:item.id}, item.cover.id)`이다.
- 자세한 내용은 작품마다 `api('showcase-item-detail?…')`로 가져온다.

## 목표 (교사)
- 작품 하나 보기가 **왼쪽 작품 목록 + 오른쪽 큰 액자** 배치가 된다.
- 목록에서 마우스를 올리거나 고른 줄이 액자와 같은 색의 탭으로 열린다.
  - 탭은 아래로 열리며 작성자와 짧은 소개(본문 첫 줄 또는 선생님 말씀)를 보인다.
  - 탭은 오목한 모서리로 액자와 이어진다.
- 액자 그림은 크로스페이드로 바뀐다. 이전·다음 버튼과 밀어 넘기기도 같은 크로스페이드를 쓴다.
- 여러 장 그림·영상·소리·문서 첨부·본문·댓글은 액자 아래에 지금처럼 둔다.
- 휴대폰은 액자 아래에 가로로 밀리는 작은 그림+제목 줄이 있다.

## 구현 결정

### 1. 화면 뼈대를 한 번만 만들기 (교사)
- 교사일 때 `toViewer()`는 뼈대를 한 번 만든다.
  ```
  .showcase-view2
    .showcase-view2-list   (role="listbox", aria-label="작품 목록")   ← 왼쪽(PC) / 액자 아래 가로 줄(휴대폰)
    .showcase-view2-frame  (액자: 겹친 그림 두 장으로 크로스페이드)
    .showcase-view2-info   (제목·작성자·상태·선생님 말씀·이전·번호·다음)
    .showcase-view2-body   (본문 글, 첨부 갤러리)
  .showcase-viewer-comments
  ```
- `showItem(index)`는 교사일 때 뼈대를 다시 만들지 않는다.
  - 목록의 고른 줄, 액자 그림(크로스페이드), 정보·본문·댓글만 바꾼다.
  - 자세한 내용을 불러오는 동안 액자는 목록의 작은 그림(`cover`)을 먼저 크로스페이드로 보인다.
  - 정보 칸에는 '불러오는 중'을 작게 보인다.
- 학생(`teacher:false`)은 지금 `showItem` 그대로다. 두 경로를 함수로 나눈다(`showItemTeacher`).
- 빵부스러기, 키보드 처리(`onKey`), 이전·다음(`step`), 밀어 넘기기(40px)는 지금 그대로 쓴다.

### 2. 왼쪽 목록과 탭 (PC, 701px 이상)
- 배치: `grid-template-columns: minmax(220px, 300px) minmax(0, 1fr)`. 목록 | 액자이고, 정보·본문은 액자 아래 같은 열이다.
- 목록 칸
  - 높이를 액자 높이에 맞추고(`max-height`: 액자 높이), 그 안에서 스크롤한다(사용자 결정).
  - 지금 고른 줄은 바뀔 때마다 `scrollIntoView({block:'nearest'})`로 늘 보이게 한다. 움직임 줄이기면 `behavior:'auto'`다.
- 줄 하나는 `<button role="option" aria-selected>`다.
  - 안에 번호(작게), 제목(한 줄 말줄임), 탭으로 열리는 칸(`.showcase-view2-tab`)이 있다.
- 탭(고른 줄, 그리고 마우스를 올린 줄)
  - 줄 바탕이 액자 바탕과 같은 색이 된다.
  - 아래로 열리며 작성자와 짧은 소개 한두 줄을 보인다.
    - 소개는 `content_preview`(목록 값)를 쓴다. 고른 작품은 자세한 내용의 `teacher_note`가 있으면 '선생님 말씀: …'으로 바꾼다.
  - 열림은 `grid-template-rows: 0fr → 1fr`, 220ms다.
- 오목한 모서리: 탭의 오른쪽 위·아래에 `::before`/`::after` 작은 사각형(12px)을 액자 쪽으로 붙인다. `radial-gradient(circle at …, transparent 12px, <액자 색> 12.5px)`로 오목하게 깎아 탭과 액자가 이어져 보이게 한다.
- 마우스를 올리면 그 줄이 탭으로 열린다(미리 보기). 이때 액자도 그 그림으로 크로스페이드한다. 마우스가 목록을 떠나면 고른 작품으로 돌아간다.
  - 누르면 그 작품을 고른다(`showItem`).
  - 미리 보기는 그림만 바꾸고 자세한 내용은 불러오지 않는다.
- 액자·탭 색은 무대 바탕보다 한 단계 밝은 기존 값(`var(--tg-surface-2)`)을 쓴다. 새 색은 없다.

### 3. 액자와 크로스페이드
- 액자: 모서리 16px, `aspect-ratio`는 그림 비율이다. 그림이 없으면 4:3이고 `max-height: 70vh`다. `object-fit: contain`, 바탕 `var(--tg-surface-2)`.
- 그림 두 장(`img.a`, `img.b`)을 겹쳐 두고, 새 그림은 숨은 쪽에 넣는다.
  - `decode()`가 끝나면 `opacity 0→1`(320ms)이고, 옛 그림은 `1→0`이다.
  - 빨리 여러 번 넘기면 마지막 것만 보인다.
- 그림이 없는 작품(글·영상·소리·문서만): 작품 벽 칸과 같은 종이·아이콘 모양(제목과 `content_preview` 또는 '▶'·'소리'·'문서')을 액자 안에 그린다. 같은 크로스페이드를 쓴다.
- 여러 장 그림·영상·소리·문서 첨부는 지금 `renderMediaGallery`를 액자 아래 `.showcase-view2-body`에 그대로 둔다. 액자는 대표 그림(`cover`) 한 장이다.

### 4. 휴대폰 (700px 이하)
- 배치는 위에서부터 액자, 가로 목록 줄, 정보, 본문, 댓글이다.
- 가로 목록 줄
  - 칸마다 64×64 작은 그림과 한 줄 제목(80px 폭 말줄임)이 있다.
  - `overflow-x: auto`, `scroll-snap-type: x mandatory`
  - 고른 칸은 테두리 2px(`var(--tg-accent-text)`)로 표시하고, `scrollIntoView({inline:'center'})`로 가운데에 둔다.
- 탭(아래로 열림)은 쓰지 않는다. 작성자·소개는 정보 칸에 보인다.
- 액자를 옆으로 밀어 넘기기는 지금처럼 된다(40px).

### 5. 접근성·움직임 줄이기·고대비
- 목록 키보드
  - 목록에 포커스가 있으면 위·아래(휴대폰 줄은 왼쪽·오른쪽) 화살표로 줄을 옮긴다(`aria-activedescendant` 또는 로빙 tabindex).
  - Enter·Space로 고른다. Home·End도 된다.
- 고른 작품이 바뀌면 숨은 `aria-live`로 '3 / 12, <제목>, <작성자>'를 읽힌다.
- 움직임 줄이기: 크로스페이드·탭 열림·부드러운 스크롤 없이 바로 바뀐다.
- 고대비: 탭 오목 모서리 장식을 끄고 고른 줄은 테두리로 표시한다. 크로스페이드는 그대로 써도 된다(색 변화 아님).

### 6. 공통
- 교사만 바꾼다. 학생 작품 보기는 지금 그대로다.
- 댓글 승인·상태 배지·편집 등 교사 기능은 정보 칸·댓글에 지금처럼 그대로 있다. 빠지는 기능이 없어야 한다.
- 새 16진수 색 금지. 새 문구는 '작품 목록'(목록 이름)과 읽기 문구뿐이다. 파일 줄바꿈은 원래대로.
- 새 CSS는 이 파일의 지금 스타일 문자열 안 `.showcase-view2…` 아래에 둔다. 함수 머리 주석에 레퍼런스(느낌만)를 적는다.

## 테스트
- 전시실 시험(`grep -rlE "cloud-class-showcase-ui|showcase" tests`로 찾은 것)에 더한다.
  - 교사: 작품 넘기기 때 뼈대(`.showcase-view2`)가 다시 만들어지지 않는다. 같은 DOM 노드가 유지되고, 고른 줄 `aria-selected`·번호가 바뀐다.
  - 목록 키보드: 아래 화살표 + Enter로 다음 작품을 고른다.
  - 그림 없는 작품은 종이 모양 액자다.
  - 학생: 지금 `.showcase-viewer` 구조 그대로다.
  - 교사 기능(댓글 영역, 상태 배지)이 있다.
- 돌릴 검사
  - 위 시험, 바퀴 시험
  - `PYTHONPATH=. python tests/test_design_tokens.py`, `node --test tests/test_firebase_cloud_ui.js`
  - 브라우저 시험은 `NODE_PATH=D:/ThinkGrow-Work/thinkgrow-school-apply/node_modules`
- 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- SHOWSTACK 카드와 같은 서버·합성 전시회 준비를 한다(`seed_teacher.py`, `seed_showcase.py`). 진행 중 전시회는 작품이 8점이다.
- 긴 목록을 보려면 저장소 밖 임시 스크립트로 한 전시회에 합성 작품을 30점까지 더한다. `seed_showcase.py`의 `upload`·`showcase-item-save` 호출 방식을 따른다.
- 사진·녹화(저장소 밖 `…\scratchpad\shots-showview\`)
  - PC 1280×800: 목록 탭 열림, 마우스 올려 미리 보기, 이전·다음 크로스페이드(녹화)
  - 30점 목록 스크롤, 휴대폰 390 가로 줄
  - 밝은·어두운 화면, 학생 작품 보기 한 장(그대로인지)
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다. 로그인 값은 보고에 적지 않는다.

## 건드리지 말 것
- 학생 작품 보기, 작품 벽 배치, 바퀴·쌓기 슬라이더, 들어가기 연출, 댓글 처리 로직, 서버 API.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 교사 작품 보기가 왼쪽 목록 + 큰 액자이고, 탭이 오목한 모서리로 액자와 이어진다. 그림은 크로스페이드로 바뀐다(녹화).
- 30점 목록이 목록 안에서 스크롤되고, 고른 작품이 늘 보인다. 휴대폰은 액자 아래 가로 줄이다.
- 키보드로 목록을 다룰 수 있다. 학생 화면은 그대로다.
