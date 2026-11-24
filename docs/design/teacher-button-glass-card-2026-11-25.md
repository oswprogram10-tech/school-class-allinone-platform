# 작업 카드 TGLASS — 교사 버튼을 유리 느낌으로 (2026-11-25)

- **계획:** `docs/design/teacher-button-glass-plan-2026-11-23.md` (먼저 끝까지 읽는다)
- **시안(값의 기준):** `D:\ThinkGrow-Work\design-drafts\teacher-button-glass-2026-11-23.html`의 `.g`, `.g-primary`, `.g-danger`, `.g-float`, `.reduce` 규칙
- **요청(2026-11-25):** "버튼 유리와 로그인 잎 연출의 구현이 아직 안 된 거라고? 그럼 지금 해줄 수 있어?"
- **정해진 것(2026-11-23):** 주 버튼 물든 정도 '중간'(초록 32%), 목록에서 반복되는 버튼은 보조로 내린다.
- **커밋 이름:** `TGLASS-1:`(CSS), `TGLASS-2:`(목록 버튼 내리기). 두 커밋으로 나눈다.

## 목표

교사 화면(로그인 뒤 어두운 유리 화면)의 버튼을 불투명 초록 채움에서 유리 느낌으로 바꾼다. 초록으로 물든 주 버튼은 화면·카드당 1~2개만 남긴다.

## 범위

- **바꾸는 곳:** 교사 화면만. 범위 선택자는 지금 쓰는 것을 그대로 쓴다.
  `body[data-role="teacher"]:is(.teacher-app-view, .dashboard-view):not(.theme-high-contrast)` (아래에서 **S**라고 부른다)
- **건드리지 말 것:**
  - 학생·학부모 화면의 모습. `essay.css`의 기본 규칙(`button,.button` 80행·1044행 부근)과 `body[data-role="student"]` 규칙은 고치지 않는다.
  - 고대비 화면(`.theme-high-contrast`) 규칙.
  - 로그인 화면(`.login-panel`)의 버튼.
  - 마켓플레이스, 게임 관제실, 투표 화면(각자 스타일).
  - 메뉴 막대와 렌즈(`.nav-lens`, 메뉴 항목 버튼), 달력의 오늘 날짜 동그라미.
  - `scripts/firebase_prepare.py`가 찾는 문자열(`async function render(view=currentView) {` 등).

## 구현 결정

### TGLASS-1: CSS (`학생용_프로그램/essay.css`)

1. **놓는 자리:** S의 버튼 규칙(`... button.secondary:hover { background: rgba(255, 255, 255, .12); }`, 6007행 부근) 바로 아래에 새 구역 `/* Teacher glass buttons (TGLASS) */`를 만든다.
   - `/* Student QR (QRBTN`과 `/* Z6:` 사이에는 넣지 않는다(그 구역을 통째로 검사하는 시험이 있다). `/* Z6:` 아래에도 넣지 않는다(거기는 `#hex`·`rgb()` 금지).
   - 같은 구역 안에서 색을 여러 번 쓰므로 S에 변수로 둔다: `--tgl-green: 56 201 138`(= `--tg-accent`의 지금 값), `--tgl-green-edge`, `--tgl-red`는 시안의 `--green-edge`, `--red` 값을 그대로 옮긴다. 새 색은 만들지 않는다.
2. **주 버튼(초록으로 물든 유리):** 대상은 아래 세 가지다.
   - `S .button-primary` (`essay.js`의 `button()`이 주 버튼에 붙이는 클래스)
   - `S a.button:not(.secondary)`
   - `S #workspace button:not([class])`, `S dialog button:not([class])` (클래스 없이 만든 버튼. 지금 기본 규칙 때문에 초록 채움으로 보인다)
   - 모습: 시안 `.g` + `.g-primary`. 채움 초록 32%, 위쪽 흰 빛, 초록 계열 안쪽 테두리, **흰 글자**, `border: 0`(또는 투명 테두리), `backdrop-filter` 없음.
   - 이미 있는 `body[data-role="teacher"] #workspace .button-primary`(3255행 부근)가 배경·테두리·글자색을 정하므로 새 규칙이 이기는지 명시도와 순서를 확인한다. 필요하면 선택자에 `#workspace`를 넣는다. `!important`는 쓰지 않는다(이미 `!important`인 규칙을 이겨야 할 때만 예외, 이유를 주석으로).
3. **보조 버튼(무색 유리):** `S button.secondary`, `S .button.secondary`. 시안 `.g` 그대로(흰색 7% 채움, 위쪽 흰 빛, 옅은 흰 안쪽 테두리). 지금 6000~6007행 규칙을 이 모습으로 바꾼다.
4. **위험 버튼(붉게 물든 유리):** 지금 위험 버튼이 쓰는 클래스를 찾아(`button.secondary.danger-action`, 그 밖에 `danger` 계열) 시안 `.g-danger`로 맞춘다. 주 버튼보다 약하게(빨강 14%).
5. **올림·누름·끔:** 올리면 채움이 밝아진다(시안 값). 누르면 안쪽 그림자 + `scale(.98)`. `:disabled`는 `opacity:.45`, 누름 효과 없음. `@media (prefers-reduced-motion: reduce)`에서 전환과 `transform`을 끈다.
6. **카드 안 버튼에는 `backdrop-filter`를 쓰지 않는다.** `#workspace`가 이미 흐림 유리판이다.
7. **떠 있는 버튼(진짜 유리):** `.toolkit-launcher`('수업 도구')만 S에서 시안 `.g-float.g-primary`(흐림 8px, 채도 160%, 밝기 110%, 초록 44%)로 바꾼다. 막대의 화면 전환·로그아웃 버튼은 지금 모습을 먼저 확인하고, 이미 어두운 알약이면 시안 `.g-float`(무색)로 맞춘다. 메뉴 항목과 렌즈는 건드리지 않는다.
8. **달력 보기 전환의 고른 칸:** `body[data-role="teacher"] .tcal-switch-button[aria-checked="true"]`(7251행 부근)를 S에서 밝은 무색 유리 칸으로 바꾼다. 렌즈와 같은 표현: `background: rgba(255,255,255,.14)`, 안쪽 흰 테두리와 위쪽 빛, 글자는 흰색, `backdrop-filter` 없음. 이 규칙이 `/* Z6:` 위에 있는지 확인하고, 아래에 있으면 색을 새 구역(Z6 위)에서 정한다. 고대비 규칙(7333행 부근)은 그대로 둔다.
9. **읽기 쉬움 설정:** `@media (prefers-reduced-transparency: reduce), (prefers-contrast: more)`에서 시안 `.reduce` 값처럼 불투명 채움으로 바꾼다(주·보조·위험·떠 있는 버튼, 달력 고른 칸). `backdrop-filter`와 `text-shadow`를 끈다.
10. **키보드 선택 테두리:** 지금 `:focus-visible` 규칙이 그대로 보이는지 확인한다. `box-shadow`로 테두리를 그리는 규칙이 있으면 새 `box-shadow`가 덮지 않게 한다.
11. **밝은 화면:** S는 테마와 상관없이 어두운 값으로 고정돼 있다(`color-scheme: dark`, 5777행 부근). 로그인 뒤 교사 화면에 밝은 변형이 실제로 있는지 확인해 보고한다. 없으면 따로 할 일이 없다. 있으면 그 범위에서는 글자를 어두운 색으로 두고 채움 비율만 맞춘다.
12. **대비:** 주 버튼 흰 글자가 초록 32% 채움 위에서 4.5:1 이상인지 계산해 보고한다(가장 밝은 바탕은 `#workspace` 위 카드 = 어두운 바탕 위 흰 4%).

### TGLASS-2: 목록에서 반복되는 버튼을 보조로 (`학생용_프로그램/essay.js`, `cloud/site/cloud-*-ui.js`, `교사용_프로그램/*.js`)

1. **규칙:** 항목마다 같은 버튼이 되풀이되는 줄(목록·표·카드 묶음)의 버튼은 모두 보조다. 화면·카드에서 그 화면의 일을 끝내는 버튼(만들기, 저장, 내기, 보내기) 1~2개만 주 버튼으로 남긴다.
2. **방법:** `button(label, action)` → `button(label, action, true)`. 직접 만든 버튼은 `secondary` 클래스를 붙인다. CSS로 덮어 내리지 않는다.
3. **찾는 법:** 교사 화면을 그리는 함수에서 반복문(`for`, `forEach`, `map`) 안에서 주 버튼을 만드는 곳을 모두 찾는다. 알려진 곳: 과제 목록의 '제출 현황·채점'. 찾은 곳과 바꾼 곳을 화면별 표로 보고한다(화면, 버튼 글자, 전→후, 남긴 주 버튼).
4. **학생·학부모가 함께 쓰는 함수는 건드리지 않는다.** 함수가 교사 전용인지 확인하고, 함께 쓰면 그대로 두고 보고한다.
5. **애매한 것은 바꾸지 말고 보고한다**(예: 줄마다 하나뿐이지만 그 줄의 핵심 행동인 버튼). 검수자가 정한다.

## 시험

- 새 시험 `tests/test_teacher_glass_buttons.py`:
  - 새 구역이 `/* Student QR (QRBTN` 위, `/* Z6:` 위에 있다.
  - 새 구역의 모든 선택자가 `body[data-role="teacher"]`로 시작하고 `.theme-high-contrast`를 제외한다(미디어 쿼리 안도).
  - 새 구역에서 `button`·`.button` 규칙에 `backdrop-filter`가 있는 것은 `.toolkit-launcher`와 막대의 떠 있는 버튼뿐이다.
  - `prefers-reduced-motion`, `prefers-reduced-transparency` 구역이 있다.
  - `.tcal-switch-button[aria-checked="true"]`의 S 규칙이 `var(--tg-accent)` 배경을 쓰지 않는다.
  - 기본 규칙 `button,.button{...background:var(--tg-accent)`가 그대로 있다(학생 화면 보호).
- 돌릴 것(하나씩, 겹치지 않게):
  - `python -B -m unittest discover -s tests -p "test_design_tokens.py"`
  - `python -B -m unittest discover -s tests -p "test_teacher_glass_buttons.py"`
  - `python -B -m unittest discover -s tests -p "test_teacher_copy_x4.py"`
  - `node --test --test-concurrency=1 tests/test_menu_m4.js tests/test_menu_m6.js tests/test_menu_m11.js` (`$env:NODE_PATH = "D:\ThinkGrow-Work\thinkgrow-school-apply\node_modules"`)
  - TGLASS-2에서 고친 함수에 걸린 다른 시험(버튼 클래스를 확인하는 시험이 있으면 함께 고친다. 시험을 지우지 않는다).
- 알려진 무관한 실패: `test_design_tokens.py::test_cloud_games_uses_essay_tokens_and_theme`, `tests/test_prod_bugfix_ui.js`의 'el(label, text, control) misuse is gone'.
- 화면 확인(로컬 서버, 스크린샷)은 검수자가 한다. 서버를 띄우지 않는다.

## 완료 조건

- 교사 화면의 주·보조·위험 버튼, '수업 도구', 달력 보기 전환이 위 모습으로 바뀐다.
- 학생·학부모·고대비·로그인 화면의 규칙에 바뀐 줄이 없다.
- 목록의 반복 버튼이 보조가 되고, 바꾼 곳의 표가 보고에 있다.
- 위 시험이 통과한다(알려진 실패 제외).
