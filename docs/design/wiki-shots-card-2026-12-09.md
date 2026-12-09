# WIKI-4 위키 사진 카드 (2026-12-09)

계획: `docs/design/guide-wiki-plan-2026-12-08.md` 4장 WIKI-4, 3-4장 '지킬 것'.
사용자 결정(12-09): 사진 자리 135개를 **한 번에 전부** 찍는다. 제가(Opus) 한 장씩 보고, 모아서 사용자에게 보여 준 뒤 넣는다. 배포·푸시는 사용자가 말할 때만.

## 목표
위키 mdx에 있는 사진 자리 주석 135개를 실제 화면 사진으로 바꾼다.
```
{/* 사진: <id> | <노트북|휴대폰> | <무엇이 보여야 하는지> */}
```
사진은 **로컬 데모 에뮬레이터 + 합성 데이터**로만 찍는다. 스크립트는 커밋해서, 화면이 바뀌면 다시 돌려 전부 새로 찍을 수 있게 한다.

## 할 일
1. **사진 목록** `wiki/shots/shots.mjs`
   - 사진 자리마다 한 항목: `id`, `device`(`laptop` 1280×800 / `phone` 390×844), 어느 계정으로, 어느 주소를 열고, 무엇을 누르고, 무엇이 보일 때까지 기다리는지, 가릴 요소.
   - 주석의 세 번째 칸(무엇이 보여야 하는지)이 사진에 실제로 보여야 한다.
2. **합성 데이터** `wiki/shots/seed.py` (또는 .mjs)
   - 로컬 API(127.0.0.1:5200)와 에뮬레이터에만 넣는다. 운영 주소(thinkgrow.kr, *.web.app, run.app)는 코드에 넣지도 말 것.
   - 학교 「가상초등학교」, 교사·학교 관리자·학생·보호자 계정, 학급(초등 학년만), 과제(문항 종류 여러 개)·제출·채점, 알림장, 탐구, 수업·차시, 영상 질문, 투표, 보호자 연결·메시지·가정통신문 등 사진에 필요한 만큼.
   - 이메일은 모두 `@example.invalid`. 이름은 지어낸 이름.
   - 기존 브라우저 시험 러너(`tests/run_foundation_browser.js`, `tests/run_online_stage2_browser.js`, `tests/run_roster_csv_browser.js`, `tests/browser_fixture_server.js` 등)의 시드·로그인 방법을 가져다 쓴다.
   - 학교 관리자 '교사 가입 신청'은 원래 별도 등록 서버(thinkgrow-admin)에 있다. 로컬에는 그 서버가 없으므로, 합성 신청을 돌려주는 **로컬 가짜 등록 서버**를 `wiki/shots/` 안에 둔다(12-07 학교 관리자 점검이 쓴 방법).
3. **찍기** `wiki/shots/capture.mjs` (Playwright, 루트 `node_modules`에 있음)
   - Chromium, `ko-KR`, `Asia/Seoul`. 가능하면 `page.clock`으로 날짜를 고정해 미래 주간·일요일 같은 어색한 날짜가 나오지 않게 한다.
   - 화면 한 장 크기만 찍는다(fullPage 아님). 필요한 부분이 아래에 있으면 그 요소로 스크롤한다.
   - 교사 첫 화면은 로그인 뒤 나무→풀밭 카메라 전환이 5~9초 있다. 끝날 때까지 기다린다(3D 배경이 사진에 섞이는 것은 괜찮음).
   - **가리기(공개 페이지)**: 학생 접속 코드, 초대 코드(보호자·교사), 학교 코드, 투표 참여 코드, QR 그림은 찍기 직전에 DOM에서 바꾼다. 글자는 `예시-0000` 같은 가짜 모양, QR은 회색 상자에 'QR' 글자. 실제 운영 값처럼 보이는 코드 모양(`SGI1.`, `sch_`)이 사진에 남지 않게 한다.
   - 저장: `wiki/src/assets/shots/<id>.webp`. 휴대폰 사진은 `<id>--phone.webp`. webp 품질 80 안팎, 한 장 300KB 이하, 전체 25MB 이하. png→webp 변환은 `wiki/node_modules`의 sharp를 쓴다.
   - 역할별로 나눠 돌릴 수 있게 한다: `ONLY=teacher` 같은 필터, `IDS=a,b` 같은 개별 지정.
   - 찍기 실패한 항목은 멈추지 말고 목록에 모은 뒤 끝에 출력한다.
4. **위키에 넣기**
   - 각 주석을 마크다운 그림으로 바꾼다: `![<주석의 세 번째 칸>](<mdx에서 상대 경로>/assets/shots/<id>.webp)`. 대체 글은 그 설명을 그대로 쓴다.
   - 휴대폰 사진이 본문 폭 전체로 커지지 않게 `wiki/src/styles/custom.css`에 `img[src*="--phone"]` 최대 폭(예: 320px)과 가운데 정렬. 사진에 얇은 테두리·둥근 모서리 정도만(밝은·어두운 화면 모두).
   - 찍을 수 없는 사진은 주석을 그대로 두고 보고서에 이유를 쓴다.
5. **설명서** `wiki/shots/README.md`: 순서(에뮬레이터 켜기 → 시드 → 찍기 → 위키 빌드), 필터 사용법, 가리기 규칙.
6. **시험** `tests/test_wiki_content.py`에 추가
   - mdx가 가리키는 사진 파일이 모두 있다.
   - `wiki/src/assets/shots/`의 파일은 모두 어딘가에서 쓰인다.
   - 남은 사진 자리 주석은 보고서의 '못 찍은 것' 목록과 같은 수 이하(목록은 `wiki/shots/skipped.json` 같은 파일로).
   - 한 장 300KB 이하, 전체 25MB 이하.
   - `shots.mjs`의 id와 mdx의 사진 id가 1:1.

## 건드리지 말 것
- 앱 화면 코드(`cloud/site/`, `교사용_프로그램/`, `학생용_프로그램/` 등)와 서버 코드. 사진을 위해 화면을 고치지 않는다. 화면 문제를 발견하면 보고서에만 적는다.
- 위키 글 내용(사진 주석 말고는). 운영자 관리자 콘솔(thinkgrow-admin) 화면은 찍지 않는다.
- 운영 사이트·실데이터 접속 금지. `.env`, 키, 실명·실제 이메일, `cloud/deployment-state.json`.
- 중·고 학년, 나이스, 교실 PC판 화면 금지.

## 무거운 PC
- 에뮬레이터 하나, 브라우저 하나만. 역할별로 차례로 찍는다. 끝나면 에뮬레이터를 끄고 남은 포트(5200, 8085, 9099, 9150 등)를 확인한다.
- `scripts/firebase_local.py start`는 표준 입력을 닫고 띄운다(`< /dev/null`). 안 그러면 Firebase CLI가 조용히 멈춘다.
- 오래 걸리는 Chromium은 중간에 죽을 수 있다. 역할별로 브라우저를 새로 연다.

## 완료 조건
- 135개 중 찍을 수 있는 것은 모두 webp로 들어가고, 못 찍은 것은 이유와 함께 `skipped.json`·보고서에.
- `python scripts/wiki_build.py` 성공, `python -B -m unittest tests.test_wiki_content tests.test_wiki_prepare` 통과.
- 사진 목록 페이지 `wiki/shots/contact-sheet.html`(git 무시 또는 커밋 안 함)을 만들어 id·설명·사진을 한눈에 보이게 → 검수용.

## 커밋
- 작업 폴더 `D:\ThinkGrow-Work\thinkgrow-school-apply-DOMAIN`, 브랜치 `task/WIKI-4-shots`. 커밋만(푸시·병합·브랜치 전환 금지).
- 커밋 이메일: `GIT_AUTHOR_EMAIL`·`GIT_COMMITTER_EMAIL`=`252700324+oswprogram10-tech@users.noreply.github.com`. 끝줄 `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- 스크립트·시험 커밋과 사진 커밋을 나눈다(역할별로 나눠도 좋음).
