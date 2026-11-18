# Read-only inventory: teacher cloud build (no edits made)

Scope: `학생용_프로그램/essay*.js` and `app-dialog.js`, `교사용_프로그램/essay.html`, and the `cloud/site/cloud-*-ui.js` modules appended by `scripts/firebase_prepare.py:96-170`.
graphify was installed, but its query results were irrelevant (Edu-Runner and Eduworld nodes), so I used grep and read.
Per-line counts are exact; the long-notice counts in point 6 are a floor, because the regex misses strings built with `+` or containing apostrophes.

## 1. Overlay pages, class select, duplicated helpers

**Global class selection**
- The variable is the top-level `let classId` in `essay.js:4`. It is a script-scope `let`, not a `window` property, so cloud modules read it as bare `classId`.
- `refresh()` (`essay.js:1135-1139`) keeps it valid: `if(!classes.some(c=>c.id===classId)) classId = classes[0]?.id`.
- The top-bar select is built at `essay.js:~1509-1511`, inside the toolbar that `render()` creates, with `ariaLabel 'class select'`.
  - `select.onchange` runs `beforeNavigate(); classId=select.value; await render();`.
  - The only "hook" is that full re-render. There is no event, subscriber list or callback anywhere (no CustomEvent, no `onClassChange`).
  - To make views subscribe, add a dispatch at `essay.js:~1511` and in the two other writers: `essay.js:2118` and `openDashboardReport` (~line 1999, `classId=a.class_id`).
- On the dashboard, `teacherSiteHero` (`essay.js:~1571`) moves that picker into the hero top bar via `document.querySelector('#workspace .workspace-toolbar .class-picker')`.
- **Root cause of the duplicate selects:** `openUtilityPanel` (`essay.js:895-915`) runs `root.replaceChildren()`. Every `u:` page therefore loses the toolbar and class picker, and each module re-adds its own select.
- `window.selectedClassId` is read at `cloud-class-focus-ui.js:109`, `cloud-class-showcase-ui.js:115` and `cloud-interactive-materials-ui.js:381`, but it is never defined anywhere. It is dead.

**(a) Own `<style>` with hardcoded light colors, and (b) own class select**

Style counts are hex colors inside the style block. `bg#fff` means `background:#fff`. Light bg means light backgrounds in the `#d`–`#f` range. Gray text is `color:#xxxxxx`.

| File (`cloud/site/`) | `<style>` block | Hex colors | bg#fff | Light bg | Text hex | Own class select (teacher side) |
|---|---|---|---|---|---|---|
| cloud-adaptive-diagnostics-ui | :9-32 | 36 | 3 | 11 | 19 | :129 roomSelect (:133 pathSelect is not a class select) |
| cloud-ai-tutoring-ui | :8-29 | 19 | 1 | 5 | 8 | :121-124 "학급 선택 및 AI 튜터링 관리" |
| cloud-attendance-teacher-ui | :5-16 | 3 | 0 | 1 | 1 | :67-71 `classSelect`, listener :150 |
| cloud-class-focus-ui | :8-23 | 21 | 2 | 5 | 8 | :109-114 teacher; :221-227 student |
| cloud-class-points-ui | :10-29 | 20 | 2 | 6 | 9 | :131-137 "학급 선택" |
| cloud-class-showcase-ui | :8-28 | 45 | 7 | 19 | 17 | :115-120 teacher; :382-388 student |
| cloud-external-links-ui | :10-30 | 17 | 1 | 5 | 8 | :293-306 |
| cloud-guardian-teacher-ui | :5-27 | 3 | 0 | 1 | 1 | :88-90 `gSelect` |
| cloud-interactive-materials-ui | :8-37 | 28 | 1 | 6 | 8 | :353-355 (assign), :381-382 |
| cloud-seating-ui | :11-36 | 28 | 2 | 9 | 11 | :158-165 |
| cloud-wellbeing-ui | :12-37 | 8 | 0 | 3 | 3 | :81-90 `classSelector` (:161, :243) |
| cloud-learning-ui | :2 style marks, 0 hex | 0 | 0 | 0 | 0 | :491 and :846 select a class inside forms; template editor |

- Light-color examples, the same palette in every file: `#dfe7ec`, `#d7e0e6`, `#687985`, `#455762`, `#243440`, `#e2e8f0`, `#f8fafc`, `#fff8e8`, `#1e40af`.
- Modules with no own style and no own select: backup, network-diagnostics, email-verification, signup, account-setup, app-launcher, class-academic, classroom-diagnostics.
- Modules that start from the global `classId` instead of `rooms[0]`: wellbeing (`initialClassId`, :92-94), points, seating, attendance, guardian.
- The student-side selects in focus and showcase are student pages, not teacher pages.
- Modules that use `window.selectedClassId` (dead) so they always start on `rooms[0]` instead of the top-bar class: focus, showcase, interactive-materials.
- Essay views with inline light styles but no `<style>` block:
  - `essay-extra.js`: :785 (`#f8fafc` box), :896, :904, :905, :974-978
  - `essay-stage4.js`: :85, :101, :146, :204, :356, :412, :460, :496, :638, :658 (`#fdfefe`, `#f8fafc`, `#fff8e1`, `#fdf2f2`)
  - `essay-stage3.js`: :19
  - `essay-stage2.js:306` and `:402` have an own "대상 학급" select (`flowTargetClass`) using `api('classes')`, not the global `classId`.
- `essay-toolkit.js:110-118` `resolveClassId()` reads global `classId`, falling back to the DOM ids `classSelect`, `gameHubClass` and `formClassId`.

**(c) Duplicated card/field helpers**

`essay.js:1092` is `field()` and `essay.js:1103` is `card(parent,title,index)`.

| File | Own helper | Lines |
|---|---|---|
| adaptive-diagnostics | `section`, notice | :38, :45 |
| ai-tutoring | `labelled`, `section`, notice | :36, :41, :48 |
| attendance-teacher | `card()` shadowing the global, with its own markup | :53 |
| class-focus | `section`, notice | :28, :35 |
| class-points | `section`, `labelled` | :45, :55 |
| class-showcase | `section` | :34 |
| external-links | `help`, `labelled` | :39, :49 |
| guardian-teacher | `gCard`, `gSelect`, `g()` | :62, :68 |
| interactive-materials | `labelled`, `section` | :44, :49 |
| seating | `section`, `labelled` | :61, :76 |
| wellbeing | `section`, `labelled`, `selectOf`, `badge` | :48, :58, :64, :78 |

- Most `section()` helpers are thin wrappers that call `card()` and then add a description paragraph.
- `attendance-teacher` and `guardian-teacher` bypass the global `card()` entirely.

## 2. Separate pages: inquiry and vote

**`교사용_프로그램/inquiry.html` (+ `inquiry.js`, `inquiry.css`)**
- Size: html 478 lines, js 1681, css 389.
- Reached via nav item `essay.js:222` (and student nav `essay.js:318`). The click calls `navigateTo('inquiry.html')` (`essay.js:886-894`), which does `window.location.assign`, so it is a full page load.
  - Other entry points: `essay.js:4212` and `:4466` (`inquiry.html?activity_id=`), and `inquiry.html:23` links back to `vote.html`.
  - The inquiry page links back to `essay.html`.
- The build ships it unchanged except for PDF viewer URL rewrites (`firebase_prepare.py:~271`).
- APIs:
  - `/api/inquiry/*`: classes, class-students, activities, activity-create/update/delete/clone/status/stage, summary, groups-auto/manual/history/restore, roles-rotate, notes-sync, teacher-note-save, file-slides, file-delete, jigsaw-* (assign, stage, gate, exemption, explain-confirm), available-resources.
  - `/api/session`, `/api/essay/login`, `/api/essay/logout`, `/api/essay/offline-key`, `/api/essay/students`.
  - Cloud counterparts are in `cloud/inquiry_routes.py` and `cloud/inquiry_service.py`.
- Globals: no clash. The whole file is one IIFE with `'use strict'` (starts at `inquiry.js:2`, ends with `})();`), so its `$`, `api`, `el`, `card` and `notice` are local.
- Own copy of a class select: `inquiry.html:~39-42` `#classSelect`, with an extra option "모든 학급". It has its own login form (`inquiry.html:~45-56`).
  - It loads `essay-toolkit.js`, which looks for `#classSelect` (`essay-toolkit.js:112`).
  - It loads `essay.css` plus `inquiry.css`.
- Auth: plain `fetch(path)` with no `credentials` option (`inquiry.js:30`). That means same-origin cookies, the same teacher session cookie as `essay.js`. It authenticates by trying `/api/inquiry/classes` and shows its login form on failure (`inquiry.js:47-69`).

**`교사용_프로그램/vote.html`**
- 14-line redirect stub to `/vote/`.
- The cloud build skips the whole `교사용_프로그램/vote/` folder (`firebase_prepare.py:~259`) and replaces `vote.html` with `cloud/site/vote.html` (5 lines) plus `cloud/site/cloud-vote.js` (57 lines).
- LAN-only `vote/` folder: `server.js` 1173 lines; `public/` app.js 571, roulette.js 408, confetti.js 81, student.js 268, index.html 321, student.html 94, vote.html 14, style.css 868.
  - It uses Express + socket.io at `/vote/socket.io` and `/vote/api/*`.
  - It has no teacher session cookie.
  - `app.js` is not a global-clash risk (indented, IIFE-style).
- Reached via nav `essay.js:226` (`id:'cloud-vote-link'`, `href:'vote.html'`), shown only when `window.THINK_GROW_CLOUD_GAME_LINKS` is true (set by the patch at `firebase_prepare.py:~103`). Also linked from `inquiry.html:23`.
- Cloud vote APIs: `/api/essay/session`, `/api/essay/classes`, `/api/vote/create`, `/api/vote/poll`, `/api/vote/verify-code`, `/api/vote/submit`, `/api/vote/toggle-results`, `/api/vote/close`, `/api/vote/reopen`, `/api/vote/roulette-spin`.
  - Routes are in `cloud/vote_routes.py` and `cloud/vote_service.py`.
- Auth: `cloud-vote.js` calls `/api/essay/session` with default same-origin fetch, so it uses the same cookie. Students join by code, with no login.
- Globals: `cloud-vote.js` declares top-level `dom`, `notice`, `button`, `input` and `api` at file scope. It is a separate page, so there is no clash today. If it were merged into the essay bundle, `button`, `input` and `api` would collide with essay.js's `button`, `field` and `api`.
- It has its own `<select>` for class (`cloud-vote.js:~40`), not the global one.
- Roulette:
  - Production: `cloud/vote_service.py:515` `roulette_spin`, route `vote_routes.py:68`. The UI is one button "룰렛 돌리기" in `cloud-vote.js:~31` that shows text only ("룰렛 결과: …"), with no wheel animation.
  - The wheel UI exists only in the LAN-only `vote/public/roulette.js` (408 lines), which is excluded from the cloud build.

## 3. Menu vs "오늘" hero

**Nav definition**
- `teacherNavGroups()` is at `essay.js:214-263`. `arrangeTeacherNav()` (`essay.js:281`) re-files every item by `TEACHER_NAV_LAYOUT` (`:267-274`) and `TEACHER_NAV_RENAME` (`:276`).
  - Renames: `u:attendance` → "출결 참고", `u:interactive-materials` → "퀘스트 제작기".
- Base groups:
  - 오늘 — top-level button, no items.
  - 수업 (`live`)
  - 과제·평가 (`learn`)
  - 수업 자료 (`prepare`)
  - 우리 반 (`class`)
  - 기록·분석 (`records`)
  - 설정 (`settings`)
- Cloud modules wrap `teacherNavGroups` and push items:

| Item | Group | Where pushed |
|---|---|---|
| 적응형 진단·학습 경로 | learn | adaptive-diagnostics:55 |
| 학생 AI 튜터 | learn | ai-tutoring:58 |
| 출결 | learn | attendance-teacher:24 |
| 수업 집중 모드 | live | class-focus:45 |
| 우리 반 상점 | learn | points:78 |
| 학급 작품 전시실 | learn | showcase:51 |
| 보호자 연결·주간 공유 | settings | guardian-teacher:35 |
| 퀘스트 제작기 | learn | interactive-materials:66 |
| 자리 배치 | learn | seating:104 |
| 마음 체크인·지원 | learn | wellbeing:104 |
| 앱 목록 (`/apps.html`) | its own group "앱" | app-launcher:19-27 |

- The "앱" group is not in `TEACHER_NAV_LAYOUT`, so `arrangeTeacherNav` leaves it as a seventh group. Its description is "B21 학교 운영·B22 중학교 전환 지원 앱 진입과 준비 상태", which is jargon.
- `arrangeTeacherNav` then moves those items into `live`, `learn`, `prepare`, `class`, `records` and `settings`.
- Final cloud menu per `TEACHER_NAV_LAYOUT`:
  - live: calendar, diagnostics, class-focus, inquiry.html, videos, game, vote
  - learn: assignments, tasks, adaptive, ai-tutoring
  - prepare: marketplace, courses, templates, problems, curriculum, interactive-materials
  - class: classes, seating, attendance, wellbeing, points, showcase, guardian, foundation
  - records: statistics, stage4
  - settings: setup, records, `/notifications.html`, `u:settings`, `paper-card-scan.html`
- Because items are filed by key, `attendance` is placed under "우리 반" and not "과제·평가", even though it is pushed into learn. `guardian` (settings) is filed under "우리 반".

**Hero ("오늘")**
- `teacherSiteHero` is at `essay.js:1539`. It builds its section list from the same `arrangeTeacherNav(teacherNavGroups())`, filtered to non-empty groups (`:1540`).
- Each group becomes `teacher-hero-section-<id>` (`:1624`). Its "dock" lists `group.items.slice(0, 8)` (`:1605`), and each dock item opens through `teacherHeroOpen` (`:~1500`).
- Copy per group is in `TEACHER_HERO_COPY` (`~:1528`).
- **Result: no hero item lacks a nav entry.** 함께 탐구실, 게임 관제실, 익명 투표·룰렛, 마켓플레이스, 알림 설정 and 종이 카드 스캔 are all in nav because they are `href` items in `teacherNavGroups` (`essay.js:222`, `:225-226`, `:236`, `:257`, `:258`).
  - Both the nav and the hero show 게임 관제실, 익명 투표·룰렛 and 마켓플레이스 only when `window.THINK_GROW_CLOUD_GAME_LINKS` is true. The cloud bootstrap sets it (`firebase_prepare.py:~103`).
- The real gaps are different:
  - The `class` group has exactly 8 items, so the `slice(0,8)` cap in the dock (`essay.js:1605`) is at its limit; one more item would be dropped.
  - The "앱" group has no `TEACHER_HERO_COPY`, so its hero section has an empty description.
  - The two hero pills at `essay.js:~1556` (과제 내기·채점, 학생 명단) are extra, not nav.
  - The hero rows list is titled "생각쑥쑥이 맡는 일" (`~:1559`).
- Order on the "오늘" page:
  1. Sky and intro, with the class picker moved into the hero top bar.
  2. One hero section per group, numbered `01 · 수업` … `06 · 설정`, plus `07 · 앱` if the app group is present.
  3. Then "전체 현황".
- "전체 현황" is rendered in `div.teacher-hero-more` (`essay.js:1579`; header text `NN · 전체 현황` at `:1635`; `labels` at `:1639`).
  - `dashboard()` (`essay.js:~1725-1730`) does `parent = hero.more`, so everything below appends to that container.
  - Its internal order is:
    1. setup callout "운영 설정이 아직 끝나지 않았어요" (`:1750`, only when setup is incomplete)
    2. intro "프로그램 전체 현황" (`:1755-1757`)
    3. 핵심 요약 (`:1801`)
    4. 01 · 처리 대기열 "지금 처리할 일" (`:1805`)
    5. split row with 02 · 과제 "과제 진행" (`:1811`) and 03 · 결과 "학습 결과" (`:1815`)
    6. 04 · 운영 "운영 준비 상태" (`:1819`)
    7. 05 · 바로가기 "기능 영역" (`:1823`, built in `renderFeatures`, `:2514`)
  - The numbering is confusing: "01 · 처리 대기열" through "05" sit inside the hero's "07 · 전체 현황", and the hero sections also use 01–06.

## 4. Developer jargon visible to teachers

Types: H = heading or title, HT = help text, B = button or label, S = status or data value.

**p95 / 명세서 / 어댑터 / 격리 / RPM / RFC / 인젝션 / 시제품**
- `essay.js:2142` S: "로그인 측정 … p95 …초" (dashboard readiness card)
- `essay-setup.js:38` HT: "명세서의 주요 화면 3초 기준…"
- `essay-setup.js:41` S: "…교사 브라우저 기록 p95: …"
- `essay-setup.js:42` S: "개인 N초 목표: …"
- `essay-setup.js:79` S: "개인 로그인 목표 …"
- `essay-stage4.js:543` H: "📁 교육청 CSV 연계 시제품"
- `essay-stage4.js:544` HT: "…범용 매핑 시제품… 수식 인젝션 방어 및 표준 RFC 4180 …"
- `essay-stage4.js:573` H: "🔒 AI 제공자 설정 및 어댑터 격리"
- `essay-stage4.js:583` S: badge "격리/미지원 어댑터"
- `essay-stage4.js:587` S: "RPM 제한: …"
- `essay.js:3506` H: "개인정보 보호 및 프롬프트 인젝션 방어 안내:"
- `essay.js:3508` HT: "…비실행 분석 데이터로 격리되어…"
- `cloud-backup-ui.js:62` HT: "격리 복구 시험은…"
- `cloud-backup-ui.js:96` B and confirm text: "격리 영역에서 복구 시험"

**Clone / 유료 과금 / 게이트웨이 / iframe / sandbox**
- `cloud-interactive-materials-ui.js:122` HT: "…사본 복제(Clone)하여 … 일체의 유료 과금은 발생하지 않습니다."
- `essay-toolkit.js:393` HT: "…기존 게이트웨이·어댑터·iframe sandbox 경계…"
- `inquiry.html:468-469` is code (a PDF iframe with sandbox), not visible text.

**score**
- Visible `score` is mostly code or ids. Teacher-visible mentions: `essay-stage4.js:184`, `:270` (use "점").
- Raw `score` as an option value (labelled "점수형") at `essay.js:3176-3179`.

**문항 버전**
- `essay-extra.js:452` H: "… · 같은 문항 버전"
- `essay-extra.js:454` S: "문항 버전 …"
- `essay-extra.js:456` HT: "같은 문항 버전의 최신 제출 응답만…"
- `essay.js:3983` S: "답안 버전 …"

**B/W/A codes**
- Visible title or button text:
  - `essay-extra.js:254` H "영상 질문 활동 (A11)"
  - `essay-stage2.js:320` H, `:649` B "수업 흐름 저장·재실행 (A04)"
  - `essay-stage2.js:466` H "수업자료 편집 (A17)"
  - `essay-stage2.js:515` H "공동 편집자·버전 기록 (A17)"
  - `essay-stage2.js:650` B "제목·개요 편집 (A17)"
  - `essay-stage2.js:651` B "공동 편집자·버전 기록 (A17)"
  - `essay-stage3.js:628` H "…(동료 피드백 W19)"
  - `cloud-learning-ui.js:427` H and `:555` B "…(A04)"
  - `cloud-learning-ui.js:1262` B "학급 전체 답안 일괄 AI 제안 실행 (W26)"
  - `cloud-class-academic-ui.js:12` HT "B22는 초6 2학기…"
  - `cloud-app-launcher-ui.js:18` HT "B21 학교 운영·B22 중학교 전환 지원 앱 진입과 준비 상태"
- `Teacher Gate`: `cloud-adaptive-diagnostics-ui.js:147` H "진단 현황 및 추천 검토 (Teacher Gate)"
- Code comments only (not visible), listed so nobody chases them: `essay-stage2.js:132`, `:187`, `:270`, `:298`, `:463`, `:600`, `:657`; `essay-stage3.js:3-8`, `:253`, `:380`, `:560`, `:593`, `:619`; `essay-stage4.js:4-6`, `:24`, `:54`, `:141`, `:237`, `:455`, `:541`, `:571`, `:604`, `:731`; `essay-curriculum.js:3`, `:120`; `essay.js:2194`, `:4384`, `:4634`; and the file-header comments of the B11 to B20 modules.

**ThinkGrow / 이벤트 API / 디스크 공간**
- `essay.js:12` is a comment only. No visible "ThinkGrow" text in the teacher build, but there are `window.ThinkGrowDirectMigration` (`essay.js:4023`), `thinkgrow-*` ids and the "thinkgrow-vote-" localStorage key.
- `essay.js:2528` HT: "메뉴 방문·사용 이벤트 API가 없어 임의 수치를 만들지 않습니다" (feature card 활동·기록)
- `cloud-learning-ui.js:374` HT: "관리형 클라우드 저장소의 남은 디스크 공간은 이 화면에서 측정하지 않습니다."

**Other developer words that also show (beyond your list)**
- Raw status values:
  - `essay-extra.js:428` `p.kind+' · '+p.state`
  - `essay-extra.js:754` and `:766` `r.kind+' · '+r.status`
  - `essay-stage3.js:734` `상태: [${r.status}]`
  - `essay-stage4.js:222` `el('td', m.status)`
  - `cloud-backup-ui.js:92` `run.status` (shows `complete`, `failed`, `pending`)
  - `essay-foundation.js:7` `backupLabel` falls back to the raw value
  - `essay.js:4237` `activity.status`
  - `cloud-class-showcase-ui.js:237` falls back to `c.status`
- `essay.js:2168`, `essay-setup.js:52-64`, `essay-extra.js:423`, `:744`: "API 키/모델 설정".
- `essay-stage4.js:221`: "실제 API" / "모의 시뮬레이션".
- `essay.js:3509`, `:3543`: "토큰 사용량".
- `essay-stage2.js:673`, `:697`: "JSON 파일", "패키지 JSON 붙여넣기".
- `essay-curriculum.js:57`: "JSON".
- `essay-extra.js:429`, `essay-stage4.js:129`, `:171`: raw `JSON.stringify` blocks.
- `essay-extra.js:756`: "SQLite", "essay_ops".
- `essay-stage3.js:260`: "Web Speech API".
- `essay-stage3.js:392`: "Tesseract".
- `essay-stage3.js:391`: "처리 위치: 교사 PC 로컬 서버 (외부 클라우드 전송 없음)", which is wrong in cloud mode.
- `essay-stage4.js:143`: "비용/토큰 관측 대시보드".
- `cloud-network-diagnostics-ui.js:5`: "SSID".

## 5. Emoji at the start of titles or button labels

Teacher-visible, with student-side items marked.

| File:line | Text |
|---|---|
| `essay-curriculum.js:121` | 💡 글쓰기 비계 설정 |
| `essay-toolkit.js:155` | 🧰 수업 도구 (launcher) |
| `essay-toolkit.js:191` | ⏱️ 타이머 |
| `essay-toolkit.js:220` | 📣 집중 안내 |
| `essay-toolkit.js:258` | 🎲 학생 뽑기 |
| `essay-toolkit.js:295` | ✏️ 간단 판서 |
| `essay-toolkit.js:494`, `:503` | 🔔 알림음 / 🔕 알림음 끄기 |
| `essay-toolkit.js:544-545` | ⏸️ / ⏱️ countdown prefix |
| `essay-stage2.js:603` | 📚 3차시 수업 템플릿 · 공유 패키지 관리 |
| `essay-stage2.js:658` | 📦 문제 공유 패키지 가져오기 및 내보내기 |
| `essay-stage2.js:735` | 🎮 게임 연계 성찰 과제 배포 — "생각 한 스푼" |
| `essay-stage2.js:614-615` | ⭐ / 🤝 / ✏️ role labels |
| `essay-stage2.js:626-631` | 🎯 / ❓ / 📦 / 💡 line prefixes |
| `essay-stage3.js:706` | 🤝 동료 피드백 관리 및 검토 |
| `essay-stage3.js:735-738` | 👍 / 💡 / 🚨 row prefixes |
| `essay-stage3.js:757` | ⭐ 모범 피드백 지정 |
| `essay-stage4.js:26` | 🔍 근거 자료 검색 및 출처 앵커 |
| `essay-stage4.js:56` | ⚖️ AI 가상 협의 및 복수 관점 피드백 비교 |
| `essay-stage4.js:143` | 📊 AI 일괄 제안 및 비용/토큰 관측 대시보드 |
| `essay-stage4.js:239` | 🌱 학생 성장 포트폴리오 |
| `essay-stage4.js:298` | ⏱️ 학생별 성장 근거 통합 타임라인 |
| `essay-stage4.js:457` | 📝 학교생활기록부 교과학습발달상황 문안 생성 |
| `essay-stage4.js:468` | 💡 교육부 기재요령 원칙 |
| `essay-stage4.js:543` | 📁 교육청 CSV 연계 시제품 |
| `essay-stage4.js:573` | 🔒 AI 제공자 설정 및 어댑터 격리 |
| `essay-stage4.js:606` | 🛡️ 데이터 보유·삭제 정책 및 2인 승인 안전 삭제 |
| `essay-stage4.js:659` | ⚠️ 보존 기간 경과 데이터 안전 삭제 실행 |
| `cloud-class-focus-ui.js:249` | 🔔 지금은 수업 집중 시간입니다 |
| `inquiry.html:~17` | 🤝 함께 탐구실 (h1) |
| `inquiry.html:~37` | ➕ 새 탐구 활동 만들기 |
| `inquiry.js:316` | 📋 clone button |

- `essay-stage4.js` has 12 teacher-view card titles with emoji.
- Student-side, but in the same bundle (shown when a teacher previews them):
  - `essay-stage2.js:143` 💡 글쓰기 도움 받기 (비계 단계)
  - `essay-stage2.js:191` 🌱 배움 성찰 — 스스로 돌아보기
  - `essay-stage3.js:138-142`, `:162`, `:175` drawing buttons (✏️ 펜, 🧹 지우개, 📏 직선, ⬜ 사각형, ⚪ 원, ↩ 실행 취소, 🗑️ 전체 지우기)
  - `essay-stage3.js:309`, `:360`, `:457`, `:479`, `:507`, `:512`, `:548`, `:566`, `:572`, `:612`, `:628`, `:640-641`, `:669`, `:673-681`
  - `cloud-learning-ui.js:1040`, `:1054`, `:1058` (🎤 / ⏹️)
  - `essay.js:5340`, `:5347` (⭕ 참 (True) / ❌ 거짓 (False)), `:5390`, `:3056`, `:3402`
  - `essay-extra.js:1043` (⚠️)
- `essay-stage3.js:628` is a student-facing card title that also contains "W19".

## 6. Long notices (over 120 characters, single-line string literals, floor count)

Total: 25 strings.

| File | Count |
|---|---|
| `cloud/site/cloud-backup-ui.js` | 7 |
| `학생용_프로그램/essay.js` | 3 |
| `cloud/site/cloud-learning-ui.js` | 3 |
| `학생용_프로그램/essay-setup.js` | 2 |
| `학생용_프로그램/essay-stage3.js` | 2 |
| `essay-extra.js`, `essay-toolkit.js`, `essay-picture-password.js`, `essay-curriculum.js`, `essay-stage4.js` | 1 each |
| `cloud-network-diagnostics-ui.js`, `cloud-guardian-teacher-ui.js`, `cloud-class-focus-ui.js` | 1 each |

Ten longest, with character length:

| # | Chars | File:line | Kind |
|---|---|---|---|
| 1 | 222 | `cloud-backup-ui.js:79` | confirm dialog, "보유 기간이 지난 내 백업을 삭제할까요?…" |
| 2 | 209 | `essay.js:1806` | collapsed "자세히" help in the 처리 대기열 card |
| 3 | 205 | `cloud-backup-ui.js:39` | help text, "보유 기간과 근거는 내가 선언·확인하는 값입니다…" |
| 4 | 193 | `cloud-backup-ui.js:102` | confirm dialog, restore |
| 5 | 184 | `essay-stage3.js:260` | notice, Web Speech API |
| 6 | 181 | `cloud-network-diagnostics-ui.js:5` | help, SSID |
| 7 | 162 | `essay-setup.js:49` | help, retention period |
| 8 | 155 | `cloud-backup-ui.js:62` | help, "격리 복구 시험은…" |
| 9 | 147 | `essay.js:4009` | help, direct migration |
| 10 | 147 | `essay.js:2048` | help, bar chart ("막대를 누르면…") |

Next in line: 142 chars at `essay-extra.js:756` (SQLite backup), 139 at `essay-curriculum.js:19`, 138 at `essay-stage3.js:392`, 136 at `essay-toolkit.js:393`.

- Other long texts the regex does not count:
  - The dashboard collapsed "자세히" details for 과제 진행, 학습 결과, 운영 준비 and 기능 영역 (`essay.js:~1811-1825`, each over 120 characters).
  - `essay.js:~1790` "이 요약은 상단에서 선택한 학급만이 아니라 …" (the 집계 기준 fold), plus the hint under the 기능 영역 card (`:2531`).
  - Login-page text in `essay.html` (outside the dashboard): line 57 `login-context` (replaced by `firebase_prepare.py:183`, about 150 Korean characters), line 59 `login-privacy`, and lines 54-56 which are over 380 bytes each.
- Most of these are shown by default. Only the dashboard-card details sit inside a collapsed `<details>`.

## Notes for the implementer
- The `utility:` panels all use the same mechanism (`openUtilityPanel` replacing `#workspace`), so the least invasive fix is one shared toolbar (with the global picker) in `openUtilityPanel`, plus a `classId` getter and a change event that the modules can read.
- The `window.selectedClassId` reads in `cloud-class-focus-ui.js:109`, `cloud-class-showcase-ui.js:115` and `cloud-interactive-materials-ui.js:381` should become `classId` or the new accessor.

