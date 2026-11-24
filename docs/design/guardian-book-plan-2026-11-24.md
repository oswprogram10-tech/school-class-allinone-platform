# 보호자 포털 PC 화면을 '펼친 책'으로 — 계획과 카드 GBOOK-1·GBOOK-2

## 사용자 결정 (2026-11-24)
- 레퍼런스: Scrolltide 템플릿 'The Long Light'(책상 위의 책. 양쪽 끝 긴 화살표, 아래 가운데에 색이 다른 점 줄, 종이가 말리며 넘어가는 장 넘김, 처음에는 닫힌 표지).
  미리보기 영상: `https://pub-1e5b4001b36b47e28e6a2fb775966a79.r2.dev/previews/the-long-light.mp4`(유료 템플릿이라 코드는 없다. 모양과 움직임만 참고한다).
- "지금 디자인은 유지하되 메뉴가 이렇게 생기도록". 교정지·형광펜 디자인, 글꼴, 색 토큰, 카드 모양은 그대로 둔다.
- **펼친 책 모양까지**: 메뉴 다섯 개(홈·주간 기록·메시지·가정통신문·내 정보)가 책의 다섯 펼침면이다. 펼침면마다 왼쪽 면과 오른쪽 면에 내용을 나눠 담는다.
- **PC만 바꾼다**(960px 이상). 959px 이하(휴대폰·작은 태블릿)는 지금 화면(위 로고 띠, 세로 덱, 아래 아이콘 막대) 그대로.
- **표지 연출은 짧게 넣는다**: 로그인 뒤 닫힌 책 표지가 약 1초 동안 펼쳐지며 홈이 나온다. 누르면 건너뛰고, 동작 줄이기 설정이면 생략한다.
- 역할별 디자인은 따로다. 교사·학생 화면은 건드리지 않는다.

## 조사 (AGENTS.md '익숙하지 않은 기능')
- StPageFlip(`page-flip`, MIT): HTML 장 넘김을 지원하지만 2021년 이후 릴리스가 없고, 페이지를 자기 구조로 감싸서 지금 덱·대화 상자·폼과 섞기 어렵다.
- turn.js: 4판은 비상업 라이선스라 쓸 수 없다.
- 결론: 의존성을 들이지 않는다. CSS 3D(`perspective` + `rotateY` + 그림자 띠)로 한 장을 넘기는 방식을 직접 만든다. 진짜 종이 말림(WebGL)은 하지 않고, 접히는 쪽 그림자와 바닥 그림자로 휘는 느낌만 낸다.

## 나눈 카드
- **GBOOK-1**: 책 배치(책상·책·두 면), 위 띠, 점 줄, 화살표, 키보드·휠·밀기 넘김. 넘김은 바로 바뀐다(연출 없음).
- **GBOOK-2**: 장 넘김 연출, 표지 연출, 동작 줄이기 처리.
- 같은 작업 폴더·브랜치(`task/GBOOK-sonnet`)에서 1 → 2 차례로 하고, 둘 다 검수한 뒤 main에 한 번 병합한다.

---

# 카드 GBOOK-1 — 보호자 포털 PC '펼친 책' 배치

## 범위
- 고칠 파일: `cloud/site/guardian.html`, `cloud/site/guardian.js`, `cloud/site/guardian.css`, `cloud/site/guardian-extra.css`, `tests/test_z7_guardian_school_life.js`(그리고 필요하면 `tests/z7_guardian_site.js`의 합성 자료만).
- 건드리지 말 것: 서버 코드(`cloud/*.py`), 다른 `cloud/site` 파일, `학생용_프로그램/`, `교사용_프로그램/`, 로그인·가입 화면(`#auth-panel`), 959px 이하 화면, 상세 판(`#gp-panel`)과 자녀 시트(`#gp-kid-sheet`)의 모양, `dist/`, `graphify-out/`, `tmp/`.

## 1. 마크업: 펼침면마다 왼쪽 면·오른쪽 면
`guardian.html`의 `.gp-sec` 다섯 개는 그대로 두고, 각 `.gp-in` 안을 두 칸으로 나눈다.

```html
<section class="gp-sec" aria-label="홈"><div class="gp-scroll"><div class="gp-in" id="home-panel">
  <div class="gp-pl" data-page="l"></div>
  <div class="gp-pr" data-page="r"></div>
</div></div></section>
```

- `.gp-pl`·`.gp-pr`은 휴대폰에서는 그냥 위아래로 이어지는 블록이다(지금과 같은 세로 한 줄). PC에서만 두 면이 된다.
- 렌더 함수는 지금 `xxxPanel.append(...)`로 넣던 것을 아래 표대로 두 칸에 나눠 넣는다. 순서를 위→아래로 읽으면 지금 화면과 같은 순서가 되게 한다(휴대폰 화면이 바뀌지 않아야 한다).

| 메뉴 | 왼쪽 면 `.gp-pl` | 오른쪽 면 `.gp-pr` |
|---|---|---|
| 01 홈 | `head(0…)`, `.gp-stats` | `.gp-home-grid`(할 일 카드, 최근 메시지 카드), `nextButton(0)` |
| 02 주간 기록 | `[data-head="records"]`(head + `.gp-mini`) | `#children-list`, `[data-next="records"]` |
| 03 메시지 | `head(2…)`, `.gp-guide` | `.gp-list`(또는 빈 안내), `nextButton(2)` |
| 04 가정통신문 | `head(3…)`, `.gp-filters` | 빈 안내, `.gp-list`, `nextButton(3)` |
| 05 내 정보 | `[data-head="me"]`, `.welcome-row`, '연결된 자녀' 카드(초대 코드 폼 포함) | `.settings` 카드, `footer`, `[data-next="me"]` |

- 홈의 `.gp-home-grid`는 PC 책에서는 두 카드가 오른쪽 면에 위아래로 쌓인다(`grid-template-columns: 1fr`). 지금의 `@media (min-width:960px) .gp-home-grid { 1.15fr .85fr }` 규칙은 책 배치에 맞게 한 줄로 바꾼다.
  - 홈의 왼쪽 면이 비어 보이지 않게, 최근 메시지 카드는 왼쪽 면 `.gp-stats` 아래로 옮긴다. 할 일 카드만 오른쪽 면. 휴대폰 순서는 head → stats → 최근 메시지 → 할 일이 된다(이 한 가지만 휴대폰 순서가 바뀌어도 된다).
- 02·05처럼 HTML에 이미 있는 자리(`data-head`, `#children-list`, `.welcome-row` 등)는 HTML에서 두 칸으로 옮겨 놓는다. id는 바꾸지 않는다.
- `secs`, `TABS`, `state.i`, `goTo()`의 뜻은 그대로다.

## 2. PC 배치(≥960px)
### 책상과 위 띠
- `.gp-rail`(왼쪽 메뉴)은 PC에서 숨긴다. 마크업은 지우지 않아도 되지만, 안의 `.portal-tabs`·`.gp-hint`·`.gp-progress`가 더는 보이지 않으므로 지워도 된다. 지운다면 `renderNav()`의 `gp-progress-now` 줄도 정리한다.
- 바탕(책상)은 `var(--tg-bg)`. 새 16진수 색 금지. 책상 무늬는 넣지 않는다.
- `.gp-top`은 PC에서 높이 `56px`, 테두리 없음, 배경 투명. 가운데에 `.brand`(생각쑥쑥 보호자)를 보이게 하고, 자녀 고르기 `#gp-kids`는 오른쪽 끝에 둔다(자녀 1명이면 빈 칸).
  - 지금 PC의 `body.gp-one-kid .gp-top { display:none }`과 `--gp-top-h: 0` 규칙은 없앤다. 책 배치에서는 띠에 로고가 늘 있으므로 자녀 수와 관계없이 띠를 보인다.
  - 이에 따라 시험 'PC: the empty top band is removed with one child only…'를 새 규칙에 맞게 고친다: PC에서 자녀 1명이어도 `.gp-top`과 `.brand`가 보이고, `#gp-kids`는 비어 있다. 휴대폰 쪽 시험은 그대로 통과해야 한다.

### 책
- `.gp-deck`이 책이다. PC 크기:
  - 가로 `min(1200px, 100vw - 176px)`(양옆 화살표 자리 각 88px), 가운데 정렬.
  - 위 `56px`(띠) + `8px`, 아래는 점 줄 자리 `72px`를 비운다. 세로 = 남은 높이.
- 책 모양(이 화면 머리 주석의 '그림자·그라디언트 쓰지 않음' 규칙은 책 테두리에 한해 푼다. 머리 주석도 그렇게 고쳐 적는다):
  - 두 면 바탕 `var(--tg-surface)`, 둘레 모서리 `6px`.
  - 책 그림자: `box-shadow: 0 24px 48px -28px rgba(0,0,0,.45), 0 2px 0 var(--tg-line), 0 4px 0 var(--tg-surface-2), 0 5px 0 var(--tg-line);`(아래에 종이 몇 장이 겹쳐 보이게). 어두운 화면에서도 이 값 그대로 두되, 바탕과 구분되는지 사진으로 확인한다.
  - 가운데 제본선: 두 면 사이 세로 띠. `linear-gradient(to right, transparent, rgba(0,0,0,.10) 48%, rgba(0,0,0,.16) 50%, rgba(0,0,0,.10) 52%, transparent)`, 폭 `48px`, 두 면 위에 겹쳐 놓는 장식 요소(`pointer-events:none`, `aria-hidden`).
- 덱 구조: PC에서는 `.gp-track`의 세로 이동(`translate`)을 쓰지 않는다. 다섯 `.gp-sec`을 책 안에 겹쳐 놓고(`position:absolute; inset:0`) 지금 장만 보인다(`visibility`/`hidden` 또는 `display`). 휴대폰은 지금처럼 `translate`로 세로 이동한다.
  - 방법: `goTo()`에서 `secs.forEach((sec,k)=> sec.classList.toggle('is-open', k===n))`, CSS `@media (min-width:960px) { .gp-sec { position:absolute; inset:0; visibility:hidden } .gp-sec.is-open { visibility:visible } .gp-track { translate:none } }`. `inert` 처리는 지금대로 둔다.
- 펼침면 안:
  - `.gp-scroll`은 PC에서 스크롤하지 않는다(`overflow:visible; height:100%; padding:0`).
  - `.gp-in`은 PC에서 `display:grid; grid-template-columns:1fr 1fr; height:100%; max-width:none; margin:0`.
  - `.gp-pl`, `.gp-pr`이 각자 세로 스크롤 칸이다: `overflow-y:auto; overscroll-behavior:contain; scrollbar-width:thin; padding: 44px 48px 40px`. 제본선 쪽 안쪽 여백은 `56px`로 조금 더 준다(왼쪽 면의 오른쪽, 오른쪽 면의 왼쪽).
  - 면마다 머리글(쪽 위 작은 글씨) 하나: 왼쪽 면 위 왼쪽에 "생각쑥쑥 보호자", 오른쪽 면 위 오른쪽에 "01 홈"처럼 번호·이름. 쪽 아래 바깥 모서리에 쪽 번호(왼쪽 면 `1`, 오른쪽 면 `2`, 다음 장은 `3`·`4` …). 크기 `12px`, `var(--tg-text-muted)`, `aria-hidden="true"`. 스크롤과 함께 움직이지 않게 면 테두리 안에 고정한다(면을 `position:relative`로 하고 스크롤은 안쪽 한 겹에서 해도 되고, 머리글을 `position:sticky`로 해도 된다. 구현자가 고르되 글을 가리지 않을 것).
  - 큰 제목 `.gp-head h3`는 면 폭에 맞게 `font-size: clamp(30px, 3.4vw, 52px)`(PC만).
  - 홈 `.gp-stats`와 주간 기록 `.gp-mini`는 PC에서 `repeat(auto-fit, minmax(120px, 1fr))`.
  - `.gp-next`(다음 메뉴 버튼)는 PC에서 숨긴다. 휴대폰에서는 지금대로.
- 960~1100px처럼 좁은 PC: 면 하나의 글 폭이 360px 아래로 내려가면 안 된다. 그 구간에서는 면 안쪽 여백을 `28px`/`36px`로 줄인다.

### 점 줄과 화살표 (새 마크업, `#portal-content` 안, `.gp-deck` 뒤)
```html
<nav class="gp-book-nav" aria-label="보호자 포털 메뉴">
  <button class="gp-turn prev" type="button" data-turn="-1" aria-label="이전 장"><svg …긴 왼쪽 화살표…/></button>
  <div class="gp-dots">
    <button type="button" data-guardian-tab="home" style="--dot: var(--gp-mark-yellow)"><span class="sr-only">01 홈</span></button>
    … records(--gp-mark-green), messages(--gp-mark-blue), notices(--gp-mark-orange), me(--gp-mark-pink)
  </div>
  <p class="gp-dots-now" aria-hidden="true"><b>01</b> 홈</p>
  <button class="gp-turn next" type="button" data-turn="1" aria-label="다음 장"><svg …긴 오른쪽 화살표…/></button>
</nav>
```
- 화살표: 책 양옆 가운데 높이(`position:fixed`, 세로 가운데). 글자 대신 가는 선 화살표 SVG(가로 40px, 선 1.5px, `currentColor`). 누를 자리 `48×48px`. 처음 장에서 이전, 마지막 장에서 다음은 `disabled`(흐리게 `opacity:.25`).
  - `aria-label`은 `renderNav()`가 갈 곳 이름으로 바꾼다: "이전 장: 홈", "다음 장: 메시지".
  - 누르면 `goTo(state.i ± 1, {focus:true})`.
- 점: 책 아래 가운데. 보이는 점 `8px`, 사이 `14px`, 누를 자리 `32×32px`. 색은 `--dot`. 지금 장의 점은 `14px`에 `2px` 고리(`box-shadow: 0 0 0 2px var(--tg-bg), 0 0 0 4px var(--tg-text)`).
  - 점은 `data-guardian-tab`을 가진 버튼이므로 지금 `renderNav()`가 `aria-current`와 확인할 것 수(`.gp-count`)를 넣는다. 점 위 수는 `16px` 크기로 점의 오른쪽 위에 붙인다.
  - 마우스를 올리면 이름이 뜬다: `title` 대신 CSS 말풍선(`::after`에 `attr(data-name)`)이나 작은 글씨. 키보드 초점에서도 보이게.
  - 점 오른쪽에 지금 장 표시 `.gp-dots-now`("01 홈"). `renderNav()`가 채운다.
- 점 줄 아래(또는 위) 아주 작은 안내 한 줄: "화살표·점을 누르거나 ← → 키, 끝까지 굴리면 다음 장으로 넘어가요". `12px`, muted. 959px 이하에서는 숨긴다.
- 휴대폰(≤959px)에서는 `.gp-book-nav` 전체를 숨기고 지금 `.gp-dock`을 쓴다.

## 3. 넘기는 방법 (PC)
- 화살표·점: 위 설명대로.
- 키보드: `←`/`→`로 이전/다음 장. 조건은 지금 `keydown` 처리와 같다(포털이 보이고, 열린 대화 상자가 없고, 입력칸·버튼·선택 상자에 초점이 없을 때). `PageUp/PageDown/Space` 규칙은 그대로 두되, 스크롤 칸은 아래 '지금 스크롤 칸' 규칙을 따른다.
- 휠: "끝까지 본 뒤 한 번 더 굴리면 다음 장"을 그대로 쓴다. PC에서 `scroller()`는 마우스가 올라간 면(`event.target.closest('.gp-pl, .gp-pr')`)이다. 마우스가 면 밖(책상)에 있으면 오른쪽 면을 기준으로 한다. 키보드 경우는 초점이 있는 면, 없으면 오른쪽 면.
- 밀기(터치 PC·태블릿 가로): 책 위에서 가로로 60px 넘게, 세로보다 1.5배 넘게 밀면 장을 넘긴다(왼쪽으로 밀면 다음). 휴대폰의 세로 밀기 규칙은 그대로.
- 넘긴 뒤 새 장의 두 면은 맨 위부터 보인다(`scrollTop = 0`). 같은 장을 다시 그릴 때(`renderAll`)는 스크롤 위치를 지키도록 지금처럼 둔다.

## 4. 시험
`tests/test_z7_guardian_school_life.js`(실제 브라우저 + `z7_guardian_site.js` 합성 서버)에 더한다. 폭 1280×900, 그리고 필요한 곳은 390×800.
1. PC: `.gp-rail`이 안 보이고 `.gp-book-nav`가 보인다. 휴대폰: 반대로 `.gp-dock`이 보이고 `.gp-book-nav`는 안 보인다.
2. PC: 각 장에서 `.gp-pl`과 `.gp-pr`이 나란히 있다(두 면의 `getBoundingClientRect().top`이 같고, 왼쪽 면의 `right` ≤ 오른쪽 면의 `left`+1).
3. PC: 홈에서 `→` 키 → `#records`, 다음 화살표 → `#messages`, 점(가정통신문) → `#notices`, 마지막 장에서 다음 화살표는 `disabled`, 처음 장에서 이전 화살표는 `disabled`.
4. PC: 화살표의 `aria-label`이 갈 곳 이름을 담는다("다음 장: 주간 기록").
5. PC: 메시지 점에 읽지 않은 수(`.gp-count`)가 붙는다(합성 자료에 읽지 않은 메시지가 있을 때).
6. PC: 오른쪽 면을 끝까지 스크롤한 뒤 휠을 한 번 더 굴리면 다음 장. 끝이 아니면 장이 그대로.
7. 휴대폰 390px: 지금 시험들이 그대로 통과하고, 각 장 내용 순서가 위 표의 순서(왼쪽 면 → 오른쪽 면)다.
8. 기존 'PC: the empty top band…' 시험은 2절대로 고친다.
- 돌릴 검사:
  - `node --test tests/test_z7_guardian_school_life.js`
  - `node tests/test_public_korean_labels.js`
  - `python -m unittest discover -s tests -p test_design_tokens.py`
- 전체 CI는 돌리지 않는다.

## 5. 화면 확인 (처음 구현이므로 사진)
- `tests/z7_guardian_site.js`의 합성 서버로 띄워 Playwright 사진을 찍는다(에뮬레이터는 쓰지 않는다). 사진은 `tmp/ui-shots/GBOOK-1/`에.
  - 1280×800 밝은 화면: 다섯 장 모두.
  - 1280×800 어두운 화면: 홈, 가정통신문.
  - 1024×768: 홈, 주간 기록.
  - 1440×900: 홈.
  - 390×844: 홈, 메시지(휴대폰이 그대로인지).
- 사진을 보고 두 면에 글이 잘리거나 겹치지 않는지, 제본선이 글을 가리지 않는지, 화살표·점이 책과 겹치지 않는지 직접 확인하고 보고에 적는다.

## 완료 조건
- 위 시험 통과, 사진 확인.
- 959px 이하 화면이 바뀌지 않았다(홈의 '최근 메시지' 위치만 예외).
- 새 16진수 색 없음, 새 의존성 없음.

---

# 카드 GBOOK-2 — 장 넘김과 표지 연출

GBOOK-1 위에서 한다(같은 작업 폴더·브랜치).

## 범위
- 고칠 파일: `cloud/site/guardian.js`, `cloud/site/guardian.css`(또는 `guardian-extra.css`), `cloud/site/guardian.html`(표지 마크업), `tests/test_z7_guardian_school_life.js`.
- 건드리지 말 것: GBOOK-1과 같다. 휴대폰(≤959px) 화면과 움직임은 바꾸지 않는다.

## 1. 장 넘김 (PC, 동작 줄이기 아닐 때)
- 언제: `goTo(n)`에서 `n !== state.i`이고, `matchMedia('(min-width: 960px)').matches`이고, `matchMedia('(prefers-reduced-motion: reduce)').matches`가 아닐 때. 첫 화면을 띄울 때(`goTo`를 처음 부를 때, 포털이 아직 숨어 있을 때)는 넘기지 않는다.
- 앞으로(n > i): 오른쪽 면이 제본선을 축으로 왼쪽으로 넘어간다.
  - 바닥: 왼쪽 반은 지금 장의 왼쪽 면, 오른쪽 반은 새 장의 오른쪽 면이 보인다. 지금 장 `.gp-sec`은 `clip-path: inset(0 50% 0 0)`, 새 장은 `clip-path: inset(0 0 0 50%)`로 둘 다 보이게 한다.
  - 넘어가는 장(`.gp-leaf`): 책 오른쪽 반 크기, `transform-origin: left center`. 앞면 = 지금 장 오른쪽 면의 복제, 뒷면 = 새 장 왼쪽 면의 복제(`backface-visibility:hidden`, 뒷면은 `rotateY(180deg)`).
  - 움직임: `rotateY(0) → rotateY(-180deg)`, 시간 `700ms`, `cubic-bezier(.45,.05,.25,1)`. 책에 `perspective: 2400px`.
  - 휘는 느낌: 앞면 위에 그림자 띠(`linear-gradient(to left, rgba(0,0,0,.0), rgba(0,0,0,.18))`)가 90°에 가까울수록 진해지고, 뒷면은 반대로 옅어진다. 넘어가는 장 아래 바닥(새 장의 오른쪽 면)에 장이 지나가는 그림자가 왼쪽에서 오른쪽으로 옅어지며 지나간다. Web Animations API(`element.animate`)로 각 겹의 투명도를 같은 시간에 바꾼다.
- 뒤로(n < i): 거울처럼. 왼쪽 면이 오른쪽으로 넘어간다(`transform-origin: right center`, `rotateY(0) → 180deg`). 앞면 = 지금 장 왼쪽 면, 뒷면 = 새 장 오른쪽 면. 바닥은 왼쪽 반 = 새 장 왼쪽 면, 오른쪽 반 = 지금 장 오른쪽 면.
- 점으로 두 장 이상 건너뛸 때도 한 장만 넘긴다(앞면 = 지금 장, 뒷면 = 갈 장).
- 복제: `cloneNode(true)` 뒤 복제 안의 모든 `id` 속성을 지우고, 복제 전체에 `inert`와 `aria-hidden="true"`. 복제한 면의 스크롤 칸 `scrollTop`을 원래 값으로 맞춘다(넣은 뒤에). 새 장은 맨 위(0)부터.
- 끝나면(`animation.finished`) 넘어가는 장을 지우고, 두 장의 `clip-path`를 풀고, 새 장만 보이게 한 뒤 초점을 옮긴다(`focus:true`일 때 새 장 `h3`).
- 넘기는 동안 다른 넘김 요청: 지금 넘김을 바로 끝 상태로 마치고(`finish()`) 새 넘김을 시작한다. 휠의 `lockUntil`은 지금처럼 750ms.
- 넘기는 동안 화면을 다시 그리는 일(`renderAll`)이 와도 깨지지 않아야 한다(복제는 이미 떠 있으므로 그대로 두고, 끝날 때 원래 면을 보인다).
- 동작 줄이기이거나 959px 이하: 지금처럼 바로 바뀐다(PC는 GBOOK-1의 즉시 전환, 휴대폰은 세로 이동).

## 2. 표지 (PC, 동작 줄이기 아닐 때, 탭 한 번에 한 번)
- 언제: 포털이 처음 보일 때(`loadHome()`이 포털을 보이게 한 직후) 한 번. `sessionStorage['gp-cover-seen']`이 있으면 생략. `sessionStorage` 읽기·쓰기는 `try/catch`로 감싸고 실패하면 표지를 그냥 보여 준다. 959px 이하, 동작 줄이기면 생략. 주소에 `#records`처럼 다른 장이 적혀 있어도 표지는 보이고, 펼쳐진 뒤 그 장이 나온다.
- 모양(`#gp-cover`, `aria-hidden="true"`, 책 위에 겹침):
  - 닫힌 책: 크기 = 책 한 면(오른쪽 반) 크기, 위치 = 책 가운데(가로로 책 폭의 25%만큼 왼쪽으로 옮겨 화면 가운데에 놓인다).
  - 바탕 `var(--tg-text)`, 글자 `var(--gp-on-ink)`, 안쪽 테두리 선 `1px`(글자색 40% 투명) 하나, 모서리 `6px`, 책과 같은 그림자.
  - 가운데: 새싹 선 그림 SVG(새로 그린다, 선 `var(--gp-mark-yellow)`), 그 아래 "생각쑥쑥" 큰 글씨(`44px`, 800), 그 아래 "보호자 포털"(형광펜 `.hl y`, 검정 글씨), 아래쪽에 작게 "{보호자 이름}님의 배움 책"(`home.guardian.name`, 없으면 "보호자님의 배움 책"). 이름은 `textContent`로 넣는다.
- 움직임(전체 약 1.1초):
  1. 0~250ms: 닫힌 표지가 그대로 보인다(책 본문은 숨김).
  2. 250~1050ms: 표지가 왼쪽 가장자리(제본선)를 축으로 `rotateY(0 → -180deg)` 넘어가고, 동시에 표지와 책이 가운데에서 원래 자리로 옮겨 간다(`translateX(-25%) → 0`). 표지 뒷면은 `var(--tg-surface)`(빈 면지). 책 본문(홈 또는 주소의 장)은 250ms부터 보인다.
  3. 끝나면 표지를 지우고 `sessionStorage['gp-cover-seen']='1'`, 지금 장 `h3`에 초점.
- 건너뛰기: 표지가 떠 있는 동안 아무 곳이나 누르거나 아무 키나 누르면 바로 끝 상태로.
- 표지가 떠 있는 동안 포털 본문은 `inert`.
- 로그아웃하면 `sessionStorage['gp-cover-seen']`을 지워 다음 로그인 때 다시 보이게 한다.

## 3. 시험
1. PC 1280: 홈에서 다음 화살표를 누르면 `.gp-leaf`가 생기고, 그 안에 `id` 속성을 가진 요소가 없고, 1초 안에 사라지며, 끝나면 `#messages`가 아니라 `#records`이고 보이는 `.gp-sec`이 하나다.
2. PC: 넘기는 중에 다시 다음 화살표를 누르면 `.gp-leaf`가 둘 이상 남지 않고 최종 장이 두 칸 뒤다.
3. 동작 줄이기(`page.emulateMedia({reducedMotion:'reduce'})`): 다음 화살표 → `.gp-leaf`가 생기지 않고 바로 바뀐다. 표지도 생기지 않는다.
4. 표지: 새 탭에서 포털을 열면 `#gp-cover`가 보이고 1.5초 안에 사라진다. 다시 불러오면(같은 탭) 생기지 않는다. 표지 위를 누르면 바로 사라진다. 이름에 `<b>` 같은 글자가 있어도 글자 그대로.
5. 휴대폰 390: 장을 바꿔도 `.gp-leaf`, `#gp-cover`가 생기지 않는다.
6. GBOOK-1 시험이 모두 그대로 통과한다(기존 시험이 표지 때문에 막히면, 시험 쪽 `addInitScript`에서 `sessionStorage['gp-cover-seen']='1'`을 넣어 표지를 끈다. 표지 시험만 켠다).
- 돌릴 검사: GBOOK-1과 같다.

## 4. 화면 확인 (연출 카드라 녹화)
- 합성 서버로 띄워 `tmp/ui-shots/GBOOK-2/`에:
  - 1280×800 녹화(Playwright `recordVideo`): 표지 펼침 → 다음 화살표 2번 → 점으로 내 정보 → 이전 화살표 1번.
  - 앞으로 넘김 중간 프레임 사진 2장(약 250ms, 450ms), 뒤로 넘김 중간 1장, 표지 펼침 중간 1장.
  - 어두운 화면에서 넘김 중간 1장.
- 사진을 보고 복제 면이 실제 면과 같아 보이는지(글자 크기·여백·스크롤 위치), 넘김이 끝날 때 한 번 번쩍이거나 튀지 않는지 확인해 보고에 적는다.

## 완료 조건
- 위 시험 통과, 녹화·사진 확인.
- 넘김 중·뒤 콘솔 오류 없음, 같은 `id`가 두 개 생기지 않음.
- 새 의존성·새 16진수 색 없음.

---

# 검수 기록 (2026-11-25)
- 병합: `task/GBOOK-sonnet` → 로컬 main `c2b89507`(GBOOK-1 `20fbb3e6`, 검수 수정 `8fca6508`, GBOOK-2 `e6c8b7eb`). 푸시·배포 안 함.
- 시험: `tests/test_z7_guardian_school_life.js` 29개 통과(병합 뒤 main에서 다시 돌림). `test_public_korean_labels.js` 통과.
  - `test_design_tokens.py`의 `test_cloud_games_uses_essay_tokens_and_theme` 1건 실패는 이번 작업과 무관(`cloud-games.html`에 `theme-toggle` 없음, 이 카드들은 그 파일을 건드리지 않음).
- 검수자가 고친 것(`8fca6508`): 점 사이 32px·점 10px(읽지 않은 수가 이웃 점에 걸치던 것), 어두운 화면 책 둘레선·진한 제본선, `.gp-top`(자녀 칩 줄) 위 휠은 장을 넘기지 않음.
- 카드와 다르게 한 것
  - 960~1100px에서 화살표 자리를 88px → 56px로 줄였다. 960px에서 면 글 폭이 정확히 360px(1000px 380, 1100px 430), 가로 스크롤 없음. 화살표와 책 사이 4px.
  - 머리글·쪽 번호는 면마다 `aria-hidden` 장식 `.gp-fold`(스크롤 칸 바깥 띠)에 두었고, 넘어가는 장에도 함께 복제된다.
  - 왼쪽 메뉴 `.gp-rail`(`.portal-tabs`·`.gp-hint`·`.gp-progress`)은 마크업과 CSS 모두 지웠다.
  - PC 토스트는 점 줄과 겹치지 않게 `bottom: 84px`.
  - 시험의 `withPortal`은 기본을 동작 줄이기로 두고(넘김 중에는 `.gp-sec` 두 장이 보이므로), 연출 시험만 `motion: true`, 표지 시험만 `cover: true`로 켠다.
  - 표지 안쪽 선과 이름 글자색에 `color-mix(in srgb, var(--gp-on-ink) …, transparent)`를 쓴다(새 16진수 색 아님).
- 직접 확인한 것: 1280 밝은·어두운 화면 다섯 장, 1024·960·1440, 휴대폰 390 홈·메시지(그대로), 앞·뒤 넘김 중간 프레임, 넘김 끝 직전·직후(튐 없음), 표지 앞면·펼침 중간, 넘김 중 자녀를 바꿔 화면을 다시 그려도 끝난 뒤 한 장만 보이고 `clip-path`·중복 `id` 없음.
  - 녹화(`gbook2-flow.webm`)를 프레임별 밝기 차로 훑었다. 장 넘김 끝에 튀는 프레임은 없었다. 큰 변화는 표지가 옆으로 서며 검은 면이 줄어드는 구간뿐이다.
- 남은 것: 실제 보호자 계정 화면 확인, 배포.
