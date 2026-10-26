# PUBLIC-HOME-20261024 report

작성: Zcode (2026-10-24) · 상태: 로컬 구현·검증 완료, 커밋·배포 없음. 최종 검수는 Codex.

## 1. 변경 파일과 이유, 기존 변경 보존

### 신규 파일

| 파일 | 내용 |
|---|---|
| `cloud/site/index.html` | 로그인 전 공개 홈페이지. 시맨틱 섹션 6개, 합성 화면 예시(모두 `예시 화면` 태그), 알약 버튼 2종, 모바일 메뉴, 기능 탭 마크업. |
| `cloud/site/public-home.css` | 홈페이지 전용 스타일. DESIGN.md 토큰(흰 배경, `#17191c`, mist `#f2f2f3`, fog `#fafafb`, 복숭아색 `#fbe1d1` 1곳, 카드 24px, 버튼 9999px)과 3단계 반응형, 등장 효과, `prefers-reduced-motion` 대응. 기존 공유 스타일은 건드리지 않음. |
| `cloud/site/public-home.js` | 머리글 스크롤 배경, 1회성 스크롤 리빌(IntersectionObserver), 모바일 메뉴(Escape 닫기·포커스 복귀), 기능 탭(클릭·화살표/Home/End 키). 외부 API 호출 없음. |

`cloud/site/public-home-assets/`는 만들지 않았음 — 필요한 그래프·링 차트를 인라인 SVG로 해결해 자산 파일 추가가 불필요했기 때문.

### 기존 파일 수정

| 파일 | 변경 | 이유 |
|---|---|---|
| `scripts/firebase_prepare.py` | (1) `cloud/site` 순회에서 `index.html` 건너뛰기 해제 (2) 루트 `add("index.html", canonical_cloud_page(teacher_entry_page))` 삭제 — 교사 페이지 존재 검증(`teacher_entry_page is None` 검사)은 유지 | Hosting 루트가 신규 홈페이지를 서빙하게 하기 위한 최소 변경. `canonical_cloud_page()`의 firebaseapp.com 도메인 리다이렉트 처리는 그대로 적용됨(순회 안의 `.html` 변환 경로). 교사용·학생용 페이지 생성 로직과 기존 미커밋 수정분은 건드리지 않음. |
| `tests/test_firebase_foundation.py` | (1) `test_private_files_traversal_and_listing_are_not_served`: 루트 응답 검증을 공개 홈페이지 마커(`id="hero-title"`)·양 앱 링크 포함으로 변경하고, 교사 로그인 화면 검증은 percent-encoding된 `/교사용_프로그램/essay.html` 요청으로 이동 (2) `test_root_teacher_navigation_…`를 `test_home_entry_and_teacher_navigation_resolve_to_hosted_pages`로 개편: 루트는 홈페이지 링크·안내·운영자 도메인을, 교사 네비게이션(`primary-nav`, `brand-home`, `cloud-signup-ui` 등)은 교사 호스팅 페이지에서 검증. `urllib.parse.quote` 임포트 추가 | 루트 화면이 교사 로그인 복사본에서 공개 홈페이지로 바뀌었기 때문. 기대값 이동이지 완화가 아님(교사 페이지 검증은 유지·강화). |

### 기존 변경 보존

- 시작 시점 미커밋 상태 스냅샷: `.mece/runs/public-home-20261024/pre-existing-changes-20261024.txt` (수정 23개 파일 + 미추적 3개 폴더).
- 학생 ID·6자리 코드, QR 진입, 게임·투표 UI, 재로그인 팝업, 배포 기록 등 기존 미커밋 차이는 하나도 되돌리거나 덮지 않았음. reset·clean·stash·브랜치 전환·커밋 없음.
- `thinkgrow-admin` 별도 저장소는 열지도 touch하지도 않음.

## 2. 구현 결과와 설계 조정

### 페이지 구성 (설계안 순서 그대로)

1. 첫 화면 — 2행 명조 제목(52px, ≥1600px 64px), 설명, `교사로 시작하기`(검정 알약) + `학생 로그인`(외곽선 알약), 주변 부유 카드 4개(우리 반 과제 / 제출 현황·복숭아색 / 성장 기록 / 오늘의 학습 활동), 각 카드 `예시 화면` 태그.
2. `우리 반의 오늘을, 한눈에.` — 대시보드 미리보기(과제 진행·제출 현황·학습 기록) + `대시보드 화면 예시 — 실제 학급 자료가 아닌 합성 예시입니다` 캡션.
3. `준비하고, 함께하고, 돌아보는 수업.` — 수업 준비 / 활동과 평가 / 성장 살펴보기 카드 3개.
4. `필요한 순간에, 필요한 기능을.` — 기능 탭(학급·학생 / 과제·평가 / 활동·게임 / 성장 기록). 선택 탭의 설명+화면이 실제로 교체되며 활동·게임 탭은 온라인 제공 범위(online-scope.html)의 정적 게임 4종·익명 투표로만 표기.
5. `우리 반에서 시작하는 방법` — 학교 초대·가입 승인 → 운영 설정·학급 등록 → 학생 ID·6자리 코드(또는 QR) 전달 → 수업 시작 4단계.
6. 마지막 시작 버튼 + 바닥글(이용 안내·개인정보 안내 → 기존 `/online-scope.html`, 운영자 로그인 → `https://thinkgrow-admin-schoolclassscorecheck.web.app/`).

로그인 연결: 교사 `/교사용_프로그램/essay.html`, 학생 `/학생용_프로그램/essay.html`, 운영자 외부 도메인. 실제 학교·학생 데이터 조회·인증 API 호출 전무. 학생 QR·북마크 직접 경로는 소스를 건드리지 않아 그대로 유지.

### 설계안 대비 조정 (근거 포함)

- **제목 크기 72px → 52px**: 설계의 "72px·너비 760px"은 한글 13자 2행(≈936px)과 물리적으로 모순되어 3행 쪼개짐과 카드 침범이 발생(1차 캡처에서 확인). 한글 명조 가독성과 무겹침을 우선해 52px(2행 완결)로 보정, ≥1600px에서 64px.
- **부유 카드 레이아웃 구간 1200px+ → 1280px+**: 1200~1279px에서는 카드와 카피 상자가 겹쳐, 해당 구간은 태블릿 2×2 격자를 적용(설계의 태블릿 배치를 확장 적용).
- **스크롤 리빌**: 설계 수치(이동 20~24px, 450~600ms, 1회, 카드 80ms 간격, 전체 1초 내) 준수. `html.js` 게이트로 JS 미실행 시 전부 즉시 표시.
- **복숭아색**: 제출 현황 카드(첫 화면) 1곳만 사용, 글자·링 차트는 `#5d2a1a`.
- **글꼴**: 외부 설치 없이 시스템 스택 — 제목 `"Noto Serif KR","나눔명조","바탕",Batang,…,serif`(Windows에서 바탕 명조로 렌더), 본문 시스템 고딕 스택.

## 3. 실행한 검증과 결과

### 빌드·테스트

- `python -B scripts/firebase_prepare.py` → 성공, 304개 파일 / 10,703,047바이트. `dist/firebase/hosting/index.html`이 신규 홈페이지(도메인 리다이렉트 스크립트 포함)로 생성됨을 확인.
- `python -B -m unittest discover -s tests -p test_firebase_foundation.py` → **13/14 통과, 1 실패(기존 문제, 아래 참조)**.
- `python -B -m unittest discover -s tests -p test_firebase_build_source.py` → **3/3 통과**.
- `git diff --check` → 경고 없음.

### 기존 실패 1건 (이번 셀과 무관, 미수정)

`test_login_screen_split_preserves_teacher_and_student_cloud_flows` — "교사 이메일과 비밀번호로 로그인합니다" 문구 부재. 원인: 작업 트리의 미커밋 `scripts/firebase_prepare.py`가 `cloud_teacher_page`의 치환 대상 문자열을 HEAD(및 교사 `essay.html` 소스)의 "학생은 선생님이 발급한 개인 입장 QR로 …"에서 옛 문구 "학생은 학생용 프로그램에서 …"으로 바꿔 놓아 치환이 더 이상 적용되지 않음. HEAD 기준으로도 동일하게 실패하는 기존 문제이며, 기존 변경을 되돌리지 말라는 지시에 따라 수정하지 않고 그대로 보고함. Codex 판단 필요(치환 문자열 원복 또는 테스트 기대값 조정).

### 브라우저 검증 (번들 Playwright + 로컬 Chrome, 합성 응답만 사용)

스크립트 `.mece/runs/public-home-20261024/verify_home.js`, 로그 `verification-log.txt` — **25/25 통과**:

- 1440×900 / 1280×800 / 1024×768 / 768×1024 / 390×844에서 히어로 렌더(제목·버튼 2개), 가로 스크롤 없음(전 해상도).
- 768px: 부유 카드가 2×2 격자로 재배치됨을 좌표 검증.
- 390px: 상단 `학생 로그인`을 메뉴 없이 클릭 가능, 시작 버튼 세로 배치, 햄버거 메뉴 열기/Escape 닫기/포커스 복귀.
- 기능 탭: 클릭 전환, ArrowRight/End 키보드 전환 및 포커스 이동, 패널 교체 확인.
- 앵커 이동(`#guide`), 히어로 버튼 href 2종 확인.
- `prefers-reduced-motion`: 콘텐츠 즉시 표시(transform none). JS 비활성화: 콘텐츠 표시.
- 200% 확대 등가(640×400): 머리글 학생 로그인·메뉴 접근, 가로 스크롤 없음.
- 교사 로그인 화면 렌더(합성 401 세션 응답): 이메일 필드·가입 신청 UI 포함 정상.
- 학생 로그인 화면 렌더 + 합성 로그인 → 첫 데이터 호출 401 → 기존 재로그인 팝업(`#app-notice-dialog`, 제목 "로그인이 필요합니다", 만료 안내) 표시 확인 — 제품 소스 수정 없이 fetch 합성 응답으로 검증.

### 미실행 항목

- 커밋·푸시·Firebase 배포·운영판 접속(지시 금지).
- 실제 스마트폰 기기·실제 학교 Wi-Fi 검증.
- `tests/run_online_stage2_browser.js` 전체 회귀(루트 페이지 변경과 무관한 앱 내부 회귀이며 서버 기동이 필요해 생략; 관련 빌드 테스트로 대체).
- 실제 학생 QR 스캔 경로(로컬 카메라 불가 — 소스 미변경으로 동작 보존됨을 코드 수준에서만 확인).

## 4. 스크린샷과 재현 절차

스크린샷(18장): `.mece/runs/public-home-20261024/screens/`

- `home-1440x900-hero.png` / `home-1440x900-full.png` / `home-1440x900-features.png` / `home-1440x900-tab-assign.png` / `home-1440x900-tab-growth.png` / `home-1440x900-reduced-motion.png`
- `home-1280x800-hero.png`·`-full.png`, `home-1024x768-hero.png`·`-full.png`
- `home-768x1024-full.png`(2×2 카드), `home-390x844-hero.png`·`-full.png`·`-menu-open.png`
- `home-640x400-zoom200.png`(200% 확대 등가)
- `teacher-login-1440x900.png`, `student-login-1440x900.png`, `student-relogin-popup-1440x900.png`

재현:

```powershell
cd C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration
python -B scripts/firebase_prepare.py          # Hosting 묶음 생성 (dist/firebase/hosting)
python .mece\runs\public-home-20261024\preview_server.py 8797   # 로컬 정적 미리보기
# 브라우저에서 http://127.0.0.1:8797/
node .mece\runs\public-home-20261024\verify_home.js             # 자동 검증 + 스크린샷 재생성
```

자동 검증 스크립트는 번들 Playwright(`C:\Users\oswtv\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules\playwright`)와 로컬 Chrome을 사용하며 외부 네트워크·패키지 설치가 없음.

## 5. 남은 문제와 후속 작업

1. **기존 테스트 실패 1건**(위 3절) — Codex가 `cloud_teacher_page` 치환 문자열 원복 여부를 판단해야 함. 이번 셀 범위 밖.
2. 첫 화면 부유 카드 레이아웃이 1280px 이상에서만 적용됨(1200~1279px는 2×2 격자). 설계 원안(1200px+)을 고집하려면 카드 축소·타이틀 추가 축소가 필요해 현재안이 안전함.
3. 운영 배포 시 `firebaseapp.com → web.app` 리다이렉트가 홈페이지에도 적용되어 있는데(`canonical_cloud_page` 경유), 운영자 확인 권장.
4. 영상 속 다색 그라데이션·다크 섹션은 DESIGN.md 색상 원칙과 충돌해 설계안대로 제외함 — 브랜드 확장은 별도 결정 필요.
5. 온라인 반영(배포)은 Codex의 최종 검수 후 배포 단계에서 진행.
