# EXHIBIT — 한 해 전시회: 전시회 고르기 바퀴 · 작품 벽 · 작품 관람 (2026-11-19)

학급 전시실을 '한 주제 목록'에서 '한 해 동안 여러 전시회'로 넓힌다. 방식 A(Opus 카드·검수, 소넷 구현).
**선행:** SHOW(미디어 첨부·교사 직접 작성·보관함)는 검수를 통과해 `task/X-int`에 병합되었다(281a6cfa). 브랜치 `task/EXHIBIT-sonnet`은 `task/X-int` 281a6cfa에서 갈라지고, 작업 폴더는 `D:\ThinkGrow-Work\thinkgrow-school-apply-EXHIBIT-sonnet`이다.
참고: `docs/design/showcase-gallery-refs-2026-11-19.md`(작품 벽·관람 모드), 21st.dev crafterui "works-wheel"(전시회 고르기 애니메이션. 코드는 가져오지 않고 움직임만 다시 만든다).

## 사용자 결정 (2026-11-19)
- 세 단계로 들어간다: **전시회 목록 → 고른 전시회의 작품 벽 → 작품 하나 관람**.
- 전시회 목록은 works-wheel처럼 **원형 → 굴리면 세로 원통(줄)**으로 펼쳐진다.
- **차례(오른쪽 전시회 목록)는 원형일 때 보이지 않고, 줄로 펼쳐질 때 나타난다.**
- 작품 벽·관람 모드는 Refero 참고안('흰 벽 갤러리 + 작품 라벨')을 따른다. 좋아요·순위 없음.

## 하지 않을 것
다른 반·학년 공동 전시, 공개 링크, 보호자 노출, 좋아요·순위·인기순, 학년도 넘기기(학급이 해마다 새로 생기므로 '이 학급의 전시회'만 다룬다), 주소(URL·hash) 바꾸기, 새 웹 글꼴 내려받기, 게임 파일·운영 데이터, 배포·푸시.

## 공유 파일 규칙
`essay.js`, `essay.css`, `classroom_data.py`, `backup_scope.py`, `firebase_prepare.py`는 목록에 **줄을 더하는 것만** 한다.

---

## 1. 데이터

### 1-1. 새 컬렉션 `classExhibitions`
문서 ID = 32자 hex.
```
{id, class_id, title (1~40자), description (0~300자),
 starts_on, ends_on ("YYYY-MM-DD" 또는 None, ends_on >= starts_on),
 theme ("violet"|"pink"|"coral"|"green"|"blue"|"amber"|"teal"|"gray"),
 cover_media_id (classShowcaseMedia id 또는 None),
 status: "draft" | "open" | "closed" | "archived",
 archived_from, archived_at, created_by, created_at, updated_at}
```
- 화면 이름: draft = **준비 중**, open = **진행 중**, closed = **끝남**, archived = 보관함.
- 학급당 보관 포함 **최대 24개**. 넘으면 409 `EXHIBITION_LIMIT`.
- 정렬: `starts_on` 오름차순(None은 맨 뒤), 같으면 `created_at`. 카드의 '3월' 같은 표시는 `starts_on`의 달에서 만든다(없으면 표시 없음).

### 1-2. `classShowcaseItems`에 더하는 필드
- `exhibition_id`: 같은 학급의 전시회 id. 기존 문서처럼 필드가 없거나 None이면 **가상 전시회 `"unsorted"`(이름 "모아 둔 작품")**에 속한 것으로 본다. 이 가상 전시회는 그 사용자에게 보이는 작품이 있을 때만 목록 맨 끝에 나온다. 저장하지 않으며 상태는 open으로 취급한다.
- 새로 저장하는 작품은 `exhibition_id`가 반드시 있어야 한다(보관된 전시회는 불가, 400 `EXHIBITION_REQUIRED` / 409 `EXHIBITION_ARCHIVED`).

### 1-3. 표지
- 표지는 SHOW의 `classShowcaseMedia` 줄을 그대로 쓴다: `kind:"image"`, `source:"cover"`, `exhibition_id` 기록, `showcase_id: None`, `status:"active"`. 그래서 백업은 SHOW에서 넣은 classShowcaseMedia 가족으로 함께 처리되고, 백업 코드를 새로 고칠 필요가 없다. 혹시 SHOW 백업 코드가 `showcase_id`가 있는 줄만 바이트를 담는다면, `source=="cover"`도 담도록 **조건만 넓힌다**.
- 서버에 이미지 처리 라이브러리(Pillow)가 없으므로, **교사 브라우저가 표지를 만든다.** 교사가 그 전시회의 작품 그림 하나를 고르거나 새 그림 파일을 고르면, canvas로 긴 변 480px webp(품질 0.8)로 줄여 base64로 보낸다.
- 서버 검사:
  - 디코드한 크기가 **300KB 이하**여야 한다.
  - 그 결과를 `validate_media_content(content, "cover.webp", "image/webp", "image")`로 검사한다.
  - 저장 경로는 `showcase-media/{media_id}`이다.
  - 예전 표지 줄은 `status:"deleted"`로 바꾸고 바이트를 지운다.
- 표지가 없으면 화면은 `theme` 색 바탕에 첫 글자 또는 아이콘을 보여 준다.
- 학급 미디어 한도(200MB, 300MB)에는 표지 크기도 더한다.

### 1-4. 백업 범위
`backup_scope.py`: `classExhibitions` 규칙을 더한다(WHERE_CLASS, storage=False, privacy class_content). 목록에 줄만 더하고 `KNOWN_COLLECTIONS`에도 넣는다. 복원 시험에서 전시회와 작품의 `exhibition_id` 연결이 살아 있어야 한다.

## 2. 권한 (서버가 판단 — 가장 중요)
| | 교사(그 학급) | 학생(그 학급 활성 구성원) |
|---|---|---|
| 전시회 목록 | 모든 상태(보관은 `view=archived`일 때만) | **open·closed만**. draft·archived는 없는 것처럼 404 |
| 전시회 안 작품 | SHOW 규칙 그대로 | 전시회가 open/closed이고 작품이 published일 때만 |
| 작품 상세·미디어 내려받기·PPTX 슬라이드 | SHOW 규칙 | 위 조건에 **전시회 상태 검사를 더한다**(`get_showcase_item`, `showcase-media`, `showcase-media-slides` 모두) |
| 표지 내려받기 | 가능 | 전시회가 open/closed일 때만 |
| 댓글 쓰기 | — | **open 전시회에서만**. closed는 409 `EXHIBITION_CLOSED` |
- `item_count`는 **요청한 사람에게 보이는 작품 수**로 센다. 학생에게 숨김 작품 수가 새지 않게 한다.

## 3. API (`/api/essay/<action>`, learning_extensions의 READ/WRITE 목록에 줄 추가)
| 종류 | action | 입력 | 출력·규칙 |
|---|---|---|---|
| READ | `showcase-exhibitions` | `class_id`, `view`(active\|archived, 교사만) | `[{id,title,description,starts_on,ends_on,month_label,theme,status,item_count,has_cover}]` + 조건이 맞으면 가상 `unsorted` |
| READ | `showcase-items` | 기존 + `exhibition_id`(필수, `"unsorted"` 허용) | SHOW 목록 형식 + `exhibition_id` |
| READ | `showcase-exhibition-cover` (바이너리 GET, SHOW `showcase-media`와 같은 특수 분기) | `class_id`, `exhibition_id` | image/webp, nosniff, CSP sandbox, `Cache-Control: private, max-age=300` |
| WRITE | `showcase-exhibition-save` | `class_id`, `exhibition_id`?(없으면 새로 만듦), `title`, `description`, `starts_on`, `ends_on`, `theme` | 새로 만들면 status=draft |
| WRITE | `showcase-exhibition-status` | `class_id`, `exhibition_id`, `status`: draft\|open\|closed\|archived\|restore | archive는 `archived_from`을 기록하고, restore는 그 상태로(없으면 draft) 되돌린다. 보관된 전시회에 다른 변경을 하면 409 |
| WRITE | `showcase-exhibition-cover` | `class_id`, `exhibition_id`, `data_base64` 또는 `clear:true` | 1-3 규칙. payload 512KB 한도 안 |
| WRITE | `showcase-exhibition-delete` | `class_id`, `exhibition_id` | 작품이 하나도 없을 때만(보관 작품 포함). 아니면 409 `EXHIBITION_NOT_EMPTY` |
| WRITE | `showcase-item-move` | `class_id`, `showcase_id`, `exhibition_id` | 같은 학급, 보관되지 않은 전시회로만 옮긴다. `"unsorted"`로 옮기기는 불가 |
| WRITE | `showcase-item-save`(SHOW) | 기존 + `exhibition_id` 필수 | |

서버 코드는 새 파일 `cloud/class_exhibitions.py`(`ClassExhibitionService`)에 두고, `ClassShowcaseService`가 '학생에게 이 전시회가 보이는가'를 이 서비스에 묻는다. 상수(24개, 300KB, 테마 목록)는 새 파일 맨 위에 모은다.

## 4. 화면

### 4-0. 파일
- 새 파일 `cloud/site/cloud-exhibition-wheel.js`: 바퀴 부품만 담는다. `window.TGExhibitionWheel = { mount(el, items, {onEnter, onChange, reducedMotion}) → {setItems, focus, destroy} }`. DOM과 transform만 다루고 서버 호출은 하지 않는다.
- `scripts/firebase_prepare.py`: `cloud-class-showcase-ui.js` 바로 **앞에** 이 파일을 싣는 `modules.append` 한 줄을 더한다.
- 세 단계 흐름은 `cloud-class-showcase-ui.js`에서 다룬다. 기존 grid 목록을 2단계 작품 벽으로 바꾼다.

### 4-1. 1단계: 전시회 고르기 바퀴 (works-wheel의 움직임을 다시 만든다)
- **상태값 하나로 움직인다.** `progress`는 0부터 n까지다.
  - 0~1 구간: 원형에서 원통으로 바뀌는 정도 `N = clamp(progress, 0, 1)`.
  - 1 이상: 지금 앞에 나온 전시회 위치 `O = max(0, progress-1)`.
  - 매 프레임 `cur += (target-cur)*0.12`로 따라가고, 차이가 0.0005보다 작으면 멈춘다.
- **카드 위치:** 각 카드 k = i - O에 대해
  - `translateX(N·bow(k·40°)) rotateZ((1-N)·k·360/n) translateY(-(1-N)·ringR) rotateX(N·k·40°) translateZ(N·drumR)`
  - 여기서 `bow(a) = -bowR·(1-cos a)`이고, 바깥 판은 `translateZ(-N·drumR)`.
  - 카드 안쪽은 `scale(lerp(ringScale, 1, N))`.
  - N>0.5에서 |k|>1.6인 카드는 opacity 0, z-index는 `100-|k|·2`.
- **크기:**
  - `cardW = min(h·0.38·1.45, w·0.34)`, `cardH = cardW/1.45`, `ringR = cardH·1.02`, `drumR = cardH·2.22`, `bowR = cardH·1.82`.
  - perspective는 `cardH·2.7`, `ringScale = clamp(2π·ringR/n·0.82/cardW, 0.16, 1)`.
  - **폭 600px 미만**에서는 `cardW = w·0.6`으로 하고, `ringR`은 원이 화면 폭 안(양옆 16px)에 들어오도록 줄인다.
- **글자:**
  - 원형일 때 가운데에 "4학년 2반 · 2026 전시회"(학급 이름 + 학년도)를 둔다. opacity는 `1-N`.
  - 줄일 때 왼쪽 라벨에 달, 상태, 제목, 작품 수, '들어가기' 버튼을 둔다. opacity는 `N`, N≤0.5에서는 누를 수 없다.
- **차례(사용자 결정):**
  - opacity는 `clamp((N-0.5)·2, 0, 1)`이고 오른쪽에서 12px 미끄러져 들어온다. N≤0.5에서는 누를 수 없고 `aria-hidden="true"`이다.
  - 맨 위 '원형으로 모아 보기'를 누르면 progress가 0으로 간다. 지금 위치는 진하게 보인다. 24개를 넘어가면 높이 80% 안에서 스크롤된다.
  - 폭 600px 미만에서는 차례 대신 위쪽에 "n / 전체"를 두고, 라벨은 카드 아래로 옮긴다.
- **입력:**
  - 휠: `deltaY/900`. 범위 안일 때만 `preventDefault`한다. 0.14초 멈추면 반올림한다.
  - 위아래 끌기: `/420`. 놓으면 반올림한다. 6px 이하로 움직였으면 클릭으로 본다.
  - 키: ↑↓, Home, End, Enter(들어가기).
  - 카드 클릭: 원형이거나 앞 카드가 아니면 그 카드로 이동하고, 앞 카드면 들어가기.
- **전시회 수에 따른 처리:**
  - 2개 이하이면 원형 단계 없이 줄(progress 1)로 시작한다.
  - 0개이면 빈 화면이다. 교사에게는 "첫 전시회 만들기", 학생에게는 "아직 열린 전시회가 없어요"를 보인다.
- **움직임 줄이기:** `prefers-reduced-motion: reduce`이면 따라가기 비율을 1로 둔다(바로 이동). 그리고 '목록으로 보기' 버튼으로 바퀴 대신 평범한 목록(같은 데이터, `<ul>`)을 볼 수 있다. 이 버튼은 늘 보인다.
- **성능:**
  - transform과 opacity만 바꾼다.
  - 멈추면 requestAnimationFrame을 끊고 입력이 들어오면 다시 건다. 화면이 숨겨지면(다른 단계·패널 닫힘) 끊는다.
  - 표지 `<img loading="lazy" decoding="async">`.
- **교사:** 위에 '새 전시회'를 둔다. 왼쪽 라벨에는 상태 배지와 '편집'을 둔다. 보관함 탭에서 보관한 전시회를 목록으로 보고 복원한다.
- **접근성:** `role="listbox"`, 카드 `role="option"`, `aria-activedescendant`. 바뀔 때 `aria-live="polite"`로 "3월 나를 소개해요, 작품 8점"이라고 읽어 준다.

### 4-2. 2단계: 전시회 안 작품 벽
- 머리: 경로 "전시회 › 봄을 그리다", 달·상태, 제목(큰 글씨), 기간, 작품 수, 설명.
- 벽(masonry):
  - CSS grid `grid-auto-rows: 8px`. 각 칸의 `grid-row-end: span ⌈(보이는 높이+라벨)/8⌉`는 표지 그림이 로드될 때 계산한다. 로드 전에는 4:3으로 둔다.
  - DOM 순서는 정렬 순서 그대로 둔다(키보드·화면읽기 순서 유지). CSS columns는 쓰지 않는다.
  - 열 수: 폭 ≥900px이면 4열, ≥600px이면 3열, 그보다 좁으면 2열.
- 칸 모양: 그림·영상은 원래 비율로 보이고 영상에는 ▶와 길이를 붙인다. 글만 있으면 종이 카드(제목 + 2줄). 문서·소리는 종류 아이콘 카드. 그 아래 작은 라벨 "제목 · 작성자"(교사 작성은 "선생님").
- 교사:
  - 칸에 상태 배지를 단다.
  - '작품 걸기'를 누르면 SHOW 만들기 창이 열리고 `exhibition_id`가 미리 채워진다.
  - 전시 중/보관함 탭은 이 전시회 안에서만 동작한다.
  - 칸 메뉴에 '다른 전시회로 옮기기'가 있다.
  - 머리에는 '전시회 편집'과 '표지 정하기'를 둔다.
- 빈 전시회: "아직 걸린 작품이 없어요"(교사에게는 '작품 걸기' 버튼).

### 4-3. 3단계: 작품 관람
- 넓은 화면: 왼쪽에 큰 작품, 오른쪽에 라벨(제목, 작성자, 설명, 선생님 말씀), 이전/다음, "n / 전체".
- 폭 600px 미만: 위에 작품, 아래에 라벨이 온다.
- 첨부가 여러 개면 작품 아래 필름 띠를 둔다(SHOW `renderMediaGallery` 재사용).
- 넘기기: ←/→, 좌우 스와이프(가로 이동 40px 이상, 세로보다 클 때), 버튼. 같은 전시회 안에서만 넘긴다.
- 댓글은 그 아래에 둔다. closed 전시회에서는 "끝난 전시회라 댓글을 더 쓸 수 없어요."

### 4-4. 단계 이동 공통
- 경로 표시 "전시회 › {전시회} › {작성자}의 작품". 앞 단계를 누르면 돌아간다. Esc는 한 단계 위로 간다.
- 단계 전환은 opacity와 scale(0.97→1)을 0.35초 동안 바꾼다. 움직임 줄이기에서는 opacity만 바꾼다.
- 1단계로 돌아오면 바퀴는 **떠날 때의 위치**를 유지한다.
- 주소는 바꾸지 않는다. 패널을 닫았다 열면 1단계부터 시작한다.

## 5. 디자인
- 앱 토큰(`docs/design/tokens.json`, 글꼴 `--tg-font`)을 쓴다.
- 제목만 세리프 느낌을 낸다: `font-family: "Noto Serif KR", "AppleMyungjo", "Batang", serif`(설치된 글꼴만 쓰고 내려받지 않는다).
- 바탕은 흰색, 칸막이는 연회색이다. 작품에는 테두리 0.5px만 두고 그림자는 아주 약하게 한 겹만 쓴다.
- 테마 8색은 tokens의 보조색에서 고르고, 글자는 같은 색 계열의 진한 색을 쓴다.
- 390px에서 가로 넘침이 없어야 한다(세 단계 모두).

## 6. 시험 (합성 데이터만)
**단위 시험:** `tests/test_class_exhibitions.py` 새 파일. MockFirestore를 재사용한다.
1. 교사가 만들면 draft로 생긴다. 제목 길이, 날짜 순서, 테마 값을 검사한다.
2. 학생 목록에는 open·closed만 나오고, draft·archived는 404이다.
3. 학생이 draft 전시회에 속한 published 작품의 상세·미디어·슬라이드를 받으면 모두 404이다.
4. 학생 `item_count`에 숨김·초안 작품이 들어가지 않는다.
5. closed 전시회에 댓글을 쓰면 409 `EXHIBITION_CLOSED`이다.
6. 보관하면 `archived_from`이 기록되고, 복원하면 그 상태로 돌아간다. 보관 중에 다른 변경을 하면 409이다.
7. 25번째 전시회는 409 `EXHIBITION_LIMIT`이다.
8. 작품이 있는 전시회를 지우면 409 `EXHIBITION_NOT_EMPTY`이다.
9. 작품 옮기기는 다른 학급이나 보관된 전시회로 갈 수 없고, `unsorted`로도 갈 수 없다.
10. `exhibition_id`가 없는 기존 작품은 `unsorted`로 나오고, 보이는 작품이 없으면 `unsorted`가 목록에 없다.
11. 표지:
    - 300KB를 넘으면 거부하고, SVG나 깨진 webp도 거부한다.
    - 표지를 바꾸면 예전 표지 줄이 deleted가 된다.
    - 표지 크기가 한도 계산에 들어간다.
    - 학생은 draft 전시회의 표지를 받을 수 없다.
12. `exhibition_id` 없이 새 작품을 저장하면 400이다.

**경로 시험:** 새 action 각각의 READ/WRITE 등록과, 표지 GET 응답 헤더를 검사한다.

**백업 시험:** `classExhibitions` 범위에 들고 `validate_coverage`를 통과한다. 표지 줄의 바이트가 백업에 담긴다.

**브라우저 시험:** `tests/run_showcase_exhibition_browser.js` 새 파일(Playwright, 합성 데이터).
- 원형에서는 차례가 `opacity:0`이고 `aria-hidden`이다. 휠로 펼치면 차례가 보인다.
- ↓ 키로 다음 전시회로 가고 Enter로 들어가 작품 벽이 나온다.
- 작품 하나를 열고 → 키로 다음 작품으로 간다. Esc를 두 번 누르면 1단계로 돌아오고, 바퀴 위치가 그대로이다.
- 학생 화면에 draft 전시회가 없다.
- `prefers-reduced-motion`에서 바로 이동하고, '목록으로 보기'가 있다.
- 390px와 1280px에서 세 단계 모두 `scrollWidth <= clientWidth`이다.
- 바퀴가 멈춘 뒤 requestAnimationFrame이 돌지 않는다(1초 동안 프레임 수를 세어 0~2).

**기존 시험:** `test_class_showcase.py`, SHOW 브라우저 시험, `test_firebase_cloud_ui.js`의 전시 부분, 백업 시험이 통과해야 한다.

## 7. 소넷에게 줄 주의
- 권한 검사(2절)를 화면이 아니라 서버의 모든 학생 경로에 넣는다. 특히 작품 상세, 미디어, 슬라이드, 표지이다.
- works-wheel의 코드나 이미지를 복사하지 않는다. 위 수식으로 직접 만든다.
- 공유 파일은 줄 추가만 한다. 브라우저 시험은 `node_modules` junction을 쓰고 npm 설치는 하지 않는다.

## 8. 추가: 영상 길이 (2026-11-19, 사용자 요청)
작품 벽의 영상 칸에 "▶ 길이"를 붙이려면 길이를 저장해야 한다. 서버에는 영상을 읽을 도구가 없으므로 **브라우저가 잰 값을 보기용으로만** 저장한다(권한·한도 판단에는 쓰지 않는다).

- **브라우저(교사 올리기):** 영상·소리 파일을 고르면 `<video preload="metadata">`(소리는 `<audio>`)에 object URL을 물려 `duration`을 읽는다. 5초 안에 못 읽거나 값이 유한한 양수가 아니면 보내지 않는다. URL은 다 읽은 뒤 `revokeObjectURL`한다. 앱 CSP는 `media-src data: blob:`이라 blob URL로 된다.
- **upload-start:** 선택 필드 `duration_seconds`를 받는다. kind가 video·audio일 때만 쓰고, 다른 kind면 무시한다. bool이 아닌 int·float이어야 하고, 유한하며 0 < 값 ≤ 21600(6시간)이어야 한다. 아니면 400 `INVALID_DURATION`. 저장 값은 `max(1, round(값))` 정수 초다. 세션 문서에 넣는다.
- **upload-complete:** 세션의 값을 `classShowcaseMedia` 행의 `duration_seconds`로 복사한다(없으면 필드를 두지 않는다).
- **작품에 붙일 때:** 올린 첨부 항목(`source:"upload"`)에 행의 `duration_seconds`가 있으면 그대로 복사한다. 작품을 고칠 때 남겨 두는 기존 항목에서도 값이 유지되어야 한다. 답안 미디어(`source:"answer"`)는 길이가 없다.
- **응답:** `_public_media`는 값이 있을 때만 `duration_seconds`를 넣는다. 작품 목록(교사·학생)의 각 행에 `video_seconds`를 더한다. 첫 번째 영상 항목의 `duration_seconds`이고, 없으면 `null`이다.
- **화면:** 벽의 영상 칸은 `video_seconds`가 있으면 "▶ 1:23"(1시간 이상이면 "1:02:03")이고, 없으면 지금처럼 ▶만 둔다. 3단계 관람의 영상·소리 항목 이름 옆에도 같은 형식으로 길이를 둔다. 시각 형식은 함수 하나(`formatDuration`)로 쓰고 node 시험을 붙인다.
- **시험:**
  - 단위: 올바른 값의 저장과 반올림. bool·음수·0·문자열·21601·NaN 대신 문자열 "nan"은 400. 그림에서는 무시. complete에서 복사. 작품에 붙일 때 복사, 고칠 때 유지. 목록의 `video_seconds`(영상 없음, 길이 없는 영상, 두 영상 중 첫 번째).
  - node: `formatDuration` 0:05·1:23·59:59·1:00:00·1:02:03.
  - 브라우저: 합성 목록 행 `video_seconds:42`가 벽에 "▶ 0:42"로 보인다.
  - 기존 백업 시험이 그대로 통과해야 한다.
