# 작업 카드 SHOWSTACK — 전시실 원통 돌리기를 세로 쌓기 슬라이더로 (교사만)

근거: `docs/design/ui-plan-requests-2026-11-22.md` 6번 6-1과 '정한 것(6번 남은 결정)'.
레퍼런스는 snapblocks의 stack-slider 영상이다. 유료 부품이므로 코드를 사거나 베끼지 않고 느낌만 참고해 새로 만든다. WebGL·외부 라이브러리는 쓰지 않는다.
사용자 결정(2026-11-22):
- 처음에는 원형 바퀴를 그대로 두고, 펼치면 세로 쌓기 슬라이더가 된다.
- 교사만 바꾼다. 학생 전시실은 지금 원통 그대로다.

## 지금 상태
- `cloud/site/cloud-exhibition-wheel.js`: `TGExhibitionWheel.mount(host, items, opts)`
  - 값 하나(`progress`)로 그린다. `N = clamp(progress,0,1)`은 원이 풀린 정도, `O = progress-1`은 앞 전시회다.
  - `frame()`(53행)이 카드마다 `transform`을 만든다. 원(`rotateZ`·`translateY(-ringR)`) → 원통(`rotateX(k*40°)`·`translateZ(drumR)`)이다.
  - 왼쪽 `.tgx-label`(달·상태·제목 h3·작품 수·들어가기), 오른쪽 `.tgx-toc`(월별 목차), 좁은 화면 `n / total`
  - 조작: 휠, 끌기, 위·아래·Home·End·Enter
  - 테마 색 `THEMES`(26행)와 `.tgx-theme-*`(116~123행)
  - 시험 `grep -rl "exhibition-wheel\|TGExhibitionWheel" tests`
- `cloud/site/cloud-class-showcase-ui.js` 1108행 부근에서 `mount`한다. `createExhibitionApp({teacher})`에 교사 여부가 있다.

## 목표 (교사)
- 원형 바퀴에서 시작하는 것은 같다. 펼치면(`N→1`) 카드들이 원통이 아니라 **세로로 쌓인 슬라이드**가 된다.
  - 앞 전시회 표지 한 장은 또렷하고 크다.
  - 위·아래 이웃은 크게 잘린 채 작아지고 흐리다(블러).
- 앞 전시회가 바뀔 때
  - 무대 바탕이 그 전시회 색(`theme`)으로 부드럽게 물든다.
  - 왼쪽 전시회 이름이 한 글자씩 위아래로 굴러 바뀐다.
- 위·아래 둥근 버튼과 번호('2 / 6')가 PC에서도 보인다. 오른쪽 월별 목차는 그대로다.

## 구현 결정

### 1. 방식 선택
- `mount` 옵션에 `mode: 'drum' | 'stack'`을 더한다. 기본은 `'drum'`(지금 그대로)이다.
- `cloud-class-showcase-ui.js`의 `mount` 호출에서 `mode: teacher ? 'stack' : 'drum'`을 넘긴다.
  - 학생은 `'drum'`이므로 바뀌는 것이 없다. 학생 쪽 코드 경로와 시험 결과가 그대로여야 한다.
- 시험할 수 있게 `frame(progress, index, count, dims, mode)`의 다섯째 인자로 방식을 받는다(기본 `'drum'`). 지금 내보내기(`api.frame`)는 유지한다.

### 2. 쌓기 배치 (`mode === 'stack'`)
- `k = index - O`(앞이 0), `a = |k|`
  - 세로 간격 `gap = cardH * .62`
  - 크기 `s = 1 - min(a, 2) * .16`
  - 흐림 `blur = min(a, 2) * 5px`
  - 투명도 `1 - max(0, a - 1) * .6`
  - `a > 2.2`면 숨김(지금 `hidden`처럼 `opacity 0`, `pointer-events none`)
- `transform`은 원에서 쌓기로 `N`에 따라 이어지게 한 식으로 만든다.
  - `translateY(N*k*gap) rotateZ((1-N)*k*360/count) translateY(-(1-N)*ringR) scale(lerp(ringScale, s, N))`
  - `rotateX`·`translateZ`는 쓰지 않는다. `plate` 변형은 `none`이다.
- 흐림은 카드 안쪽(`.tgx-card-inner`)에 `filter: blur(N*blur)`로 준다. 앞 카드(`a < .5`)는 `blur(0)`이다.
- 쌓기 무대
  - 위아래 이웃 카드가 무대 위·아래 끝에서 잘려 보이게 한다(무대는 이미 `overflow:hidden`).
  - 앞 카드 크기는 지금 `layout()`의 `cardW/cardH`를 쓴다.
- `zIndex`는 앞 카드가 가장 위(지금 식 그대로)다.
- 원 단계(`N < .5`)의 모습과 휠·끌기로 펼치는 연출은 지금 그대로다. 쌓기 쪽으로 풀린다는 것만 다르다.

### 3. 바탕 물들기
- 쌓기 방식에서 무대(`.tgx-stage`) 바탕을 앞 전시회 색으로 바꾼다.
  - `--tgx-stage-bg: color-mix(in srgb, <THEMES[theme]> 22%, var(--tg-surface))`
  - `background-color` 전환 0.5s
- 바탕 색은 이미 있는 `THEMES` 값만 쓴다(새 색 없음). `N < .5`(원)에서는 지금 바탕이다.
- 글자 대비: 왼쪽 이름·목차 글자는 지금 `--tg-text`를 쓴다. 22% 섞은 바탕에서 4.5:1을 넘는지 8개 테마 모두 재서 보고한다. 넘지 못하면 섞는 비율을 낮춘다.

### 4. 제목 글자 굴리기
- 쌓기 방식의 `.tgx-label-title`(h3)
  - 글자마다 `<span class="tgx-ch" aria-hidden="true">`로 나눈다. 공백은 그대로 둔다.
  - h3에는 `aria-label`로 전체 제목을 단다. 읽기 프로그램은 지금처럼 한 번 읽는다.
- 앞 전시회가 바뀌면
  - 옛 글자는 위(아래로 돌릴 때) 또는 아래(위로 돌릴 때)로 `translateY(∓100%)`·`opacity 0` 하며 나간다.
  - 새 글자는 반대쪽에서 들어온다.
  - 글자마다 25ms씩 늦게, 각 260ms, `cubic-bezier(.3,.7,.2,1)`. 줄 높이 칸은 `overflow:hidden`이다.
- 지금 `buildLabel`이 앞 전시회가 바뀔 때마다 라벨을 다시 만든다.
  - 쌓기 방식에서는 제목 칸만 굴리고, 나머지(달·상태·작품 수·버튼)는 지금처럼 바꾼다.
  - '들어가기' 버튼에 포커스가 있었다면 다시 그 버튼에 둔다.
- 끌기·휠로 여러 장을 빨리 넘기면 마지막 제목만 굴린다. 진행 중 굴림은 취소한다.

### 5. 위·아래 버튼과 번호
- 쌓기 방식에서는 PC에서도 무대 오른쪽 아래(목차와 겹치지 않는 곳)에 둔다. 위 버튼 `aria-label="이전 전시회"`, 번호 `2 / 6`, 아래 버튼 `aria-label="다음 전시회"`.
  - 둥근 40px 버튼이고, 모양은 `.tgx-btn`을 따른다.
  - 위·아래 화살표 아이콘은 CSS 삼각형이나 인라인 SVG다.
- 처음·끝에서는 해당 버튼을 `disabled`로 한다.
- 원 단계(`N < .5`)에서는 숨긴다. 좁은 화면은 지금 `tgx-count`를 이 줄로 대신한다.

### 6. 움직임 줄이기·고대비
- 움직임 줄이기: 흐림·글자 굴림·바탕 전환 없이 바로 바뀐다(지금 `reduced` 경로). 쌓기 배치 자체는 쓴다.
- 고대비(`body.theme-high-contrast`): 흐림과 바탕 물들기를 끈다. 이웃 카드는 흐림 대신 `opacity .5`다.
- 모든 새 CSS는 `.tgx-root[data-mode="stack"]` 아래에 둔다. `mount`가 `rootEl.dataset.mode`를 붙인다.

### 7. 공통
- 이 파일의 지금 머리 주석 형식을 따라 쌓기 방식 식을 적는다. 레퍼런스는 느낌만 참고했다고 적는다.
- 새 16진수 색 금지(`THEMES` 재사용만). 새 문구는 버튼 이름 두 개뿐이다. 파일 줄바꿈은 원래대로.

## 테스트
- 바퀴 시험(`grep -rl "exhibition-wheel\|TGExhibitionWheel" tests`로 찾은 것)에 더한다.
  - `frame(..., 'stack')`
    - `N=1`에서 앞 카드는 `translateY(0)`·`scale(1)`이고 흐림이 없다.
    - `k=±1`은 위·아래로 `gap`만큼 가고 작고 흐리다.
    - `|k|>2.2`는 숨는다.
    - `N=0`에서는 지금 원과 같은 회전·`translateY(-ringR)`이다.
  - `frame(..., 'drum')`과 기본 인자 결과는 지금과 같다(지금 시험이 그대로 통과).
  - `mount(…, {mode:'stack'})`
    - `data-mode="stack"`이고 위·아래 버튼과 번호가 있다.
    - 버튼으로 앞 전시회가 바뀐다.
    - 제목 h3 `aria-label`이 전체 제목이다.
  - `mode`가 없으면 버튼이 없다(학생 그대로).
- 돌릴 검사
  - 위 시험
  - `grep -rlE "cloud-class-showcase-ui|showcase" tests`로 찾은 test_ 시험
  - `PYTHONPATH=. python tests/test_design_tokens.py`, `node --test tests/test_firebase_cloud_ui.js`
  - 브라우저 시험은 `NODE_PATH=D:/ThinkGrow-Work/thinkgrow-school-apply/node_modules`
- 전체 CI는 돌리지 않는다.

## 확인 방법 (작성자)
- 로컬 서버는 메인 체크아웃 `D:/ThinkGrow-Work/thinkgrow-school-apply`에서 백그라운드로 실행한다.
  - `TG_ROOT='<이 작업 폴더>' python -u tmp/ui-shots/_scripts/run_local_root.py < /dev/null`
  - 표준입력은 꼭 닫는다.
- 준비되면 메인 체크아웃에서 `python tmp/ui-shots/_scripts/seed_teacher.py`, 이어서 `python tmp/ui-shots/_scripts/seed_showcase.py`(합성 전시회 6개)를 실행한다.
- 녹화는 `node tmp/ui-shots/_scripts/record_showcase.cjs <저장소 밖 폴더> 1280 800`이다. 휴대폰은 `390 844`다. 녹화본은 `…\scratchpad\shots-showstack\`에 둔다.
- 사진: 원 단계, 반쯤 풀린 단계, 쌓기 단계(밝은·어두운). 테마 색이 다른 전시회 두 개, 휴대폰 390, 학생 전시실 한 장(원통 그대로인지).
- 학생으로 보려면 합성 학생 로그인이 필요하다. 안 되면 `mount`에 `mode`가 안 넘어가는 것을 코드·시험으로 보이고 보고한다.
- 끝나면 서버·에뮬레이터(4401·4501·8085·9099·9199·5100·5200·9150)를 모두 끄고 꺼졌는지 보고한다. 로그인 값은 보고에 적지 않는다.

## 건드리지 말 것
- 학생 전시실 모습(원통), 작품 벽·작품 하나 보기·들어가기 연출(다음 카드들), 서버 API.
- 원 단계의 모양과 펼치기 조작, 오른쪽 목차, 목록으로 보기.
- `dist/`, `graphify-out/`, `tmp/`(서버·스크립트 실행만 허용).

## 완료 조건
- 위 검사 통과.
- 교사 전시실이 원에서 시작해 펼치면 세로 쌓기 슬라이더가 되고, 앞 카드는 또렷하고 이웃은 흐리다. 바탕이 전시회 색으로 물들고 제목이 글자씩 굴러 바뀐다(녹화).
- 위·아래 버튼·번호·휠·끌기·키보드로 넘어간다.
- 학생 전시실은 지금 그대로다. 움직임 줄이기·고대비에서는 흐림·굴림이 없다.
