# 작업 카드 GUARDPC — 보호자 포털 PC 빈 띠·내 정보 이름

근거: `docs/design/ui-issues-2026-11-21.md` 7번. 사용자 결정(2026-11-21): 포털 디자인은 그대로 두고 작은 문제만 고친다.

## 1. PC 위쪽 빈 띠 (자녀 1명일 때)
**증상**
- 960px 이상에서 모든 메뉴 화면 맨 위에 높이 72px의 빈 띠와 밑줄이 있다(`tmp/ui-shots/학부모화면-20261121/PC-1280/G01-…-1.png`).

**원인**
- `.gp-top`(`cloud/site/guardian.css` 111행)은 PC에서 로고를 숨기고(264행) 자녀 고르기 칸 `#gp-kids`만 남긴다.
- `renderKids()`(`guardian.js` 207행)는 자녀가 2명 미만이면 아무것도 넣지 않는다. 그래서 빈 띠만 남는다.

**구현 결정**
- `renderKids()`에서 `document.body.classList.toggle('gp-one-kid', links.length < 2)`를 한다. 함수 맨 앞, `return` 전에 둔다.
- `guardian.css`의 데스크톱 블록(`@media (min-width: 960px)`, 261행 부근)에 아래 규칙을 넣는다.
  - `body.gp-one-kid { --gp-top-h: 0px; }`
  - `body.gp-one-kid .gp-top { display: none; }`
- 960px 미만(휴대폰)은 바꾸지 않는다. 휴대폰에서는 `.gp-top`에 로고가 있어 띠가 필요하다.
- `--gp-top-h`를 쓰는 다른 곳(`.gp-deck` top 등)이 0에서 어긋나지 않는지 확인한다. 상세 판(`#gp-panel`), 자녀 시트, 알림 글(`#portal-status`)도 확인한다.

## 2. 내 정보에 보호자 이름 표시
**증상**
- 내 정보 카드에는 이메일만 크게 나오고 아바타는 "보" 한 글자다. 가입 때 받은 이름이 안 보인다.
- 서버 `home` 응답에는 이미 `guardian.name`이 있다(`cloud/guardian_portal.py` 840행).

**구현 결정**
- `cloud/site/guardian.html` 내 정보의 `.welcome-row`를 아래처럼 바꾼다.
  - `<p class="eyebrow">내 보호자 포털</p>` 뒤에 `<p id="guardian-name"></p>`를 추가한다.
  - `#guardian-email`은 그 아래 작은 글씨로 둔다.
- `guardian.js` `renderMe()`:
  - `$('guardian-name').textContent = home?.guardian?.name || '보호자'`
  - 아바타 `.gp-av-me`의 글자 = 이름 첫 글자, 없으면 '보'.
- `guardian.css`:
  - `#guardian-name`은 지금 `#guardian-email`의 굵고 큰 스타일을 이어받는다.
  - `#guardian-email`은 `var(--tg-text-muted)`, 보통 크기(`var(--tg-text-sm)` 또는 14px 토큰)로 낮춘다.
  - 새 16진수 색은 쓰지 않는다.
- 이름은 반드시 `textContent`로 넣는다(사용자 입력이므로 `innerHTML` 금지).

## 3. 보완(2026-11-22): 서버가 이름을 채운다
**발견(검수자 브라우저 확인)**
- 2번을 넣은 뒤에도 내 정보에 "보호자"가 나온다. 서버가 실제 이름을 주지 않기 때문이다.
  - 보호자 actor(`cloud/guardian_portal.py` 65행)는 이름을 `"보호자"`로 고정한다.
  - `home()`(840행)은 `guardian.get("name", "보호자")`를 돌려준다.
  - 가입 때 받은 이름은 `guardianLinks` 문서의 `guardian_name`에만 있다(164행).
- 그래서 "서버 코드는 건드리지 말 것"을 이 항목에 한해 푼다.

**구현 결정**
- `home()`이 `guardianLinks`를 도는 반복에서, 상태 거르기(`continue`) **전에** 그 보호자 문서의 `guardian_name`을 본다. 앞뒤 공백을 뺀 값이 비어 있지 않은 첫 값을 이름으로 쓴다.
- 돌려줄 때 `"name": 찾은 이름 or guardian.get("name", "보호자")`.
- actor(65행)와 다른 응답은 바꾸지 않는다.
- 테스트: `tests/test_guardian_engagement_attendance.py`(또는 `home()`을 부르는 가장 가까운 기존 시험)에 두 가지를 더한다.
  - 연결 문서에 `guardian_name`이 있으면 `home()["guardian"]["name"]`이 그 이름이다.
  - 없거나 공백이면 "보호자"다.

## 테스트
- `tests/test_z7_guardian_school_life.js`, `tests/z7_guardian_site.js`, `tests/test_public_korean_labels.js` 중 guardian 화면을 VM/정적 검사하는 곳에 아래를 더한다.
  - 자녀 1명이면 `body`에 `gp-one-kid`, 2명이면 없음.
  - `renderMe` 뒤 `#guardian-name`에 이름이 들어가고, 이름이 없으면 '보호자'.
  - 이름에 `<b>` 같은 문자가 있어도 글자 그대로 나온다.
- 돌릴 검사:
  - `node tests/test_z7_guardian_school_life.js`
  - `node tests/test_public_korean_labels.js`
  - `python -m unittest discover -s tests -p test_design_tokens.py`
  - `python -m unittest discover -s tests -p test_guardian_engagement_attendance.py`
  - `tests/z7_guardian_site.js`는 사용법을 파일 머리에서 확인해 돌릴 수 있으면 돌린다.
- 전체 CI는 돌리지 않는다. 브라우저 확인은 검수자가 한다.

## 건드리지 말 것
- 포털의 전체 디자인(편집 디자인, 형광펜 강조), 휴대폰 배치, 서버 코드.
- `학생용_프로그램/`, 다른 `cloud/site` 파일.
- `dist/`, `graphify-out/`, `tmp/`.

## 완료 조건
- 위 검사 통과.
- PC에서 자녀 1명일 때 빈 띠가 없다.
- 내 정보에 보호자 이름이 크게, 이메일이 작게 나온다.
