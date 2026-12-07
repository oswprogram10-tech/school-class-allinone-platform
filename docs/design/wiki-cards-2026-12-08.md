# 기능 안내 위키 작업 카드 (2026-12-08)

계획: `docs/design/guide-wiki-plan-2026-12-08.md`. 5개 세션(W1~W5)이 **같은 작업 폴더·같은 브랜치**에서 동시에 일한다.
작업 폴더 `D:\ThinkGrow-Work\thinkgrow-school-apply-WIKI`, 브랜치 `task/WIKI-opencode`.

## 모든 세션 공통 규칙

### 절대 하지 말 것
- **git 명령으로 바꾸는 일 금지**: commit, add, stash, reset, checkout, switch, branch, merge, rebase, push, clean 모두 금지. 읽기(`git log`, `git show`, `git diff`, `git grep`)만 된다. 커밋은 검수자(Claude)가 한다.
- **자기 담당 경로 밖의 파일 수정 금지.** 다른 세션이 동시에 쓰고 있다. 남의 경로에서 고칠 것이 보이면 보고서에 적기만 한다.
- **서버·에뮬레이터·브라우저·테스트 실행 금지**(W1만 예외, W1 카드 참고). 이 PC는 느려서 여럿이 동시에 돌리면 멈춘다.
- `.env`, 키, 인증서, `cloud/deployment-state.json`, 데이터베이스 파일 열기 금지. 운영 사이트 접속 금지.
- 실제 이름·이메일·학생 접속 코드·초대 코드·학교 코드를 쓰지 않는다. 예시가 필요하면 `○○초등학교`, `김바다`, `SCH-예시` 같은 누가 봐도 가짜인 값.

### 내용 규칙
- **앱에 실제로 있는 기능만 쓴다.** 반드시 앱 코드와 화면 점검 문서를 읽고 쓴다. 지어내지 않는다. 동작이 확실하지 않으면 그 문장 뒤에 `{/* 확인 필요: 무엇이 불확실한지 */}` 를 남긴다(.mdx).
- 온라인판(`https://schoolclassscorecheck.web.app`) 기준. **교실 PC판(오프라인판)과 학생 설치판은 쓰지 않는다**(다시 만들 예정).
- 초등 전용(초1~초6). **나이스(NEIS) 연결·내보내기는 쓰지 않는다**(없는 기능).
- 운영자 관리자 콘솔(thinkgrow-admin)은 쓰지 않는다.
- 문체: 한국어 존댓말 "~해요". 짧은 문장, 쉬운 말. 개발 용어(API, 서버, 토큰, 세션, 프런트 등) 대신 쉬운 말. 학생 쪽은 초등학생이 읽을 수 있게 더 쉽게.
- 버튼·메뉴 이름은 앱 화면에 쓰인 그대로 『』가 아니라 **굵게** 쓴다. 메뉴 경로는 `우리 반 › 학생 명단·로그인` 꼴.

### 파일 형식
- 위치: `wiki/src/content/docs/<경로>.mdx` (모든 쪽을 .mdx로).
- 맨 위 머리말:
  ```
  ---
  title: 과제 내고 채점하기
  description: 한 줄 설명(검색 결과와 링크 미리보기에 쓰임)
  sidebar:
    order: 10
  ---
  ```
- 쪽 안 차례(이 제목을 이 순서로, 내용이 없는 칸은 빼도 됨):
  1. 첫 문단(제목 없이): 이 기능이 무엇을 하는지 1~2문장
  2. `## 누가, 어디서 여나요`
  3. `## 이렇게 해요` — 번호 목록 단계. 갈래가 여럿이면 `###`로 나눔
  4. `## 알아 두세요` — 누가 볼 수 있는지, 무엇이 저장되는지, 되돌릴 수 있는지
  5. `## 자주 묻는 것` — `### 질문` + 답
  6. `## 함께 보면 좋아요` — 다른 위키 쪽 링크
- **사진 자리**: 사진은 나중에 한꺼번에 찍는다. 넣을 자리에 이 줄만 둔다:
  `{/* 사진: <id> | <기기: 노트북/휴대폰> | <무엇이 보여야 하는지> */}`
  id는 `<역할>-<쪽이름>-<번호>` (예: `teacher-assignments-01`). 사진 자리는 쪽마다 1~3개.
- **링크**: 위키 안은 `/wiki/teacher/assignments/` 꼴 절대 주소(끝에 `/`). 앱 화면은 링크하지 않고 메뉴 경로로 말한다(로그인 화면만 예외로 링크 가능).
- 각 세션은 끝나면 `wiki/notes/<세션>.md` 에 보고서를 쓴다: 만든 쪽 목록, `확인 필요` 목록, 사진 자리 목록, 남의 경로에서 본 문제.

### 참고 자료(읽기 전용)
- 화면 점검 문서: `docs/design/teacher-screen-audit-2026-12-07.md`, `student-…`, `guardian-…`, `school-admin-screen-audit-2026-12-07.md` (기능과 화면 목록, 메뉴 경로)
- 앱 코드: 교사 `교사용_프로그램/`, 학생 `학생용_프로그램/`, 온라인 화면 `cloud/site/` (`guardian*.js`, `school-admin.*`, `school-apply.*`, `cloud-*-ui.js` 등), 서버 동작 `cloud/*.py`
- 온라인 범위: `cloud/site/online-scope.html`, 랜딩 `cloud/site/index.html`

## 쪽 지도와 담당

| 세션 | 담당 경로(이 밖은 수정 금지) | 쪽 |
|---|---|---|
| W1 | `wiki/` 뼈대 전체(아래 W2~W5 경로 제외), `wiki/src/content/docs/index.mdx`, `scripts/firebase_prepare.py`, `scripts/wiki_build.py`(새), 관련 시험 `tests/test_wiki_*.py`(새), `.gitignore` | 위키 첫 화면 |
| W2 | `wiki/src/content/docs/start/`, `…/school-admin/`, `…/about/`, `wiki/notes/W2.md` | 처음 시작하기, 학교 관리자, 알아 두기 |
| W3 | `wiki/src/content/docs/teacher/index.mdx`, `…/teacher/lessons/`, `…/teacher/assignments/`, `wiki/notes/W3.md` | 교사 첫 쪽, 수업, 과제·평가 |
| W4 | `wiki/src/content/docs/teacher/materials/`, `…/teacher/my-class/`, `…/teacher/records/`, `…/teacher/settings/`, `wiki/notes/W4.md` | 수업 자료, 우리 반, 기록·분석, 설정 |
| W5 | `wiki/src/content/docs/student/`, `…/guardian/`, `…/faq.mdx`, `…/glossary.mdx`, `wiki/notes/W5.md` | 학생, 보호자, 자주 묻는 것, 낱말 풀이 |

각 폴더에는 `index.mdx`(그 갈래 첫 쪽: 무엇이 있는지 한눈에 + 각 쪽 링크)를 둔다. 폴더 이름(영어 소문자)과 쪽 이름은 아래를 따른다. 기능이 코드에 없으면 쪽을 만들지 말고 보고서에 적는다. 코드에 있는데 목록에 없는 기능은 가장 가까운 쪽에 넣고 보고서에 적는다.

### W2
- `start/`: `index`(처음 시작하기 순서 한눈에), `school-apply`(학교 등록 신청), `school-admin-setup`(학교 관리자가 첫 로그인·교사 승인 준비), `teacher-signup`(학교 코드로 교사 가입→승인→첫 로그인, 이메일 인증), `first-class`(학급 만들기, 학생 등록, 학생 로그인 안내), `invite-guardians`(보호자 초대)
- `school-admin/`: `index`, `dashboard`(학교 학습 현황), `classes`(학급 명단·좌석 보기), `teacher-requests`(교사 가입 신청 승인·반려·승인 취소), `teachers`(교사 목록, 비활성화·다시 활성화), `external-sites`(학급 외부 수업 링크 사이트 승인·사용 중지)
- `about/`: `index`, `privacy`(개인정보·저장 위치·백업·보존), `maintenance`(점검 중일 때 보이는 것), `accessibility`(화면 맞춤: 글자 크기·줄 간격·고대비·어두운 화면 — 역할마다 어디 있는지), `browsers`(지원 기기·브라우저, 로그인 유지·만료)

### W3
- `teacher/index`: 교사 화면 둘러보기(위쪽 메뉴, 옆 메뉴, 첫 화면 '오늘')
- `teacher/lessons/`: `index`, `today`(첫 화면 오늘), `calendar`(시간표·달력), `diagnostics`(생각 모으기), `class-focus`(수업 집중 모드), `video-questions`(영상 질문 활동), `games`(게임 관제실: 게임 열기·학생 참여·결과), `vote`(익명 투표·룰렛)
- `teacher/assignments/`: `index`, `create`(과제 만들기·배포, 문항 종류), `grading`(채점·결과 공개), `thinking-spoon`(생각 한 스푼), `remedial`(맞춤 보충 과제), `notices`(알림장), `adaptive`(적응형 진단·학습 경로), `ai-tutor`(AI 약속·동의·학생 AI 튜터)

### W4
- `teacher/materials/`: `index`, `curriculum`(교육과정 자료·성취기준 검색), `question-bank`(문제은행·출제·공유), `inquiry`(함께 탐구실), `course-design`(수업 설계), `external-links`(외부 링크·학교 앱), `marketplace`(마켓플레이스)
- `teacher/my-class/`: `index`, `roster`(학생 명단·로그인·QR·접속 코드 다시 만들기), `seating`(자리 배치·모둠), `guardians`(보호자 연결·주간 공유·메시지), `attendance`(출결 참고), `wellbeing`(마음 체크인·지원), `shop`(우리 반 상점·포인트), `showcase`(학급 작품 전시실)
- `teacher/records/`: `index`, `analytics`(학습 분석), `growth`(성장 기록·생기부 문안 — 문안을 돕는 기능까지만, 나이스로 보내는 기능 없음)
- `teacher/settings/`: `index`, `account`(계정·보안·비밀번호·복구 코드), `data`(내보내기·백업·자료 보존·AI·개인정보 설정), `display`(화면 맞춤·접근성)

### W5
- `student/`: `index`, `login`(ID·숫자 코드, 그림 비밀번호), `home`(시작 판·내 메뉴), `assignments`(과제 풀기: 문항 종류별, 힌트·글쓰기 도움, 제출, 결과 보기), `todo`(내 할 일·알림장), `schedule`(주간 일정), `lessons`(수업·차시), `video-questions`(영상 질문), `games`(학급 게임 참여), `inquiry`(함께 탐구실), `portfolio`(성장 포트폴리오), `help-request`(수업 중 도움 요청), `more`(설정 타일: 마음 체크인·내 자리·내 포인트·개인 배움 단계·AI 튜터·퀘스트·전시실·지금 집중할 활동·앱 목록·개인정보 요청·알림·그림 비밀번호 설정·화면 맞춤 — 각 한 문단), `offline`(인터넷이 끊겼을 때 보이는 것 — 온라인판 화면의 연결 끊김 안내만, 설치판 이야기 금지)
- `guardian/`: `index`, `signup`(초대 코드로 가입·이메일 인증·교사 승인 대기), `home`(홈·자녀 고르기), `records`(주간 기록·학교생활·결석 알리기), `messages`(선생님과 메시지), `letters`(가정통신문), `settings`(내 정보·알림 설정)
- `faq.mdx`: 역할별로 자주 묻는 것 15~25개(로그인 안 될 때, 코드 잊었을 때, 승인 안 될 때 등), 답마다 해당 쪽 링크
- `glossary.mdx`: 낱말 풀이(학교 코드, 초대 코드, 접속 코드, 학교 관리자, 승인, 알림장, 생각 한 스푼 등 앱에서 쓰는 말)

### W1 (뼈대·디자인·배포 연결)
1. `wiki/`에 Astro + Starlight 프로젝트(npm). 최신 안정판, 버전 고정(`package-lock.json` 커밋 대상). 의존성 라이선스는 MIT/Apache/OFL 등 허용형만.
2. 설정: `base: '/wiki'`, `trailingSlash: 'always'`, 기본 언어 한국어 하나만(`defaultLocale: 'root'`, `locales.root = { label: '한국어', lang: 'ko' }`), 사이트 제목 '생각쑥쑥 기능 안내'.
3. 옆 메뉴 순서: 처음 시작하기(start) / 교사(teacher: 수업 lessons, 과제·평가 assignments, 수업 자료 materials, 우리 반 my-class, 기록·분석 records, 설정 settings) / 학생(student) / 보호자(guardian) / 학교 관리자(school-admin) / 알아 두기(about) / 자주 묻는 것(faq) / 낱말 풀이(glossary). 폴더별 `autogenerate` 사용(내용은 다른 세션이 채움).
4. 디자인: 랜딩(`cloud/site/index.html`)의 색·로고 느낌에 맞춘 `wiki/src/styles/custom.css`. 글꼴은 외부 서버 없이(@fontsource 등으로 저장소에 포함) Noto Sans KR. 밝은·어두운 화면 둘 다. 휴대폰 390px에서 가로 스크롤 없음.
5. 위키 첫 화면 `index.mdx`: 역할 네 갈래(교사·학생·보호자·학교 관리자)와 처음 시작하기로 가는 카드, 검색 안내. 랜딩으로 돌아가는 링크(머리 로고 또는 링크).
6. 검색: Starlight 내장 Pagefind. 한국어 검색어가 잘 걸리는지 빌드 결과로 확인.
7. 외부 요청 없음: 빌드 결과 HTML이 외부 주소(구글 글꼴, CDN, 분석 도구)를 부르지 않게.
8. `scripts/wiki_build.py`: `wiki/`에서 `npm ci` → `npm run build`, 결과 `wiki/dist/`, 그리고 위키 원본 파일(node_modules·dist 제외)의 해시를 `wiki/dist/.source-hash`에 기록.
9. `scripts/firebase_prepare.py`: `wiki/dist/`가 있으면 Hosting의 `wiki/` 아래로 복사. 원본 해시가 다르면(빌드가 낡았으면) 멈추고 "wiki_build.py를 다시 실행" 오류. 복사하는 파일 종류는 위키 전용 허용 목록(html, css, js, mjs, svg, png, webp, jpg, ico, woff2, Pagefind 색인 파일들). 심볼릭 링크·폴더 밖 경로 거부는 기존 방식 그대로. 위키가 없으면 지금처럼 동작.
10. `.gitignore`: `wiki/node_modules/`, `wiki/dist/`, `wiki/.astro/`.
11. 시험 `tests/test_wiki_prepare.py`(기존 tests 형식 따름): 위키 복사, 낡은 빌드 거부, 허용 안 된 파일 종류 제외, 위키 없을 때 그대로.
12. 시험 `tests/test_wiki_content.py`: 모든 .mdx에 title·description이 있는지, 위키 안 링크가 실제 쪽을 가리키는지(빌드 결과 기준), 공개 금지 모양(이메일 주소, `SGI1.`로 시작하는 초대 코드, `sch_`로 시작하는 학교 코드, `@`가 들어간 실제 주소 모양)이 없는지, 카드의 쪽 지도에 있는 쪽이 모두 있는지.
13. W1만 실행해도 되는 것: `npm ci`, `npm run build`, `npm run preview`(짧게 확인 후 끔), `python -B -m unittest tests.test_wiki_prepare tests.test_wiki_content`. 다른 세션이 쓰는 도중이라 내용 시험은 실패할 수 있다 — 뼈대 시험만 통과시키고, 내용 시험 결과는 보고서에 적는다.
14. 보고서 `wiki/notes/W1.md`: 만든 것, 버전과 라이선스, 실행 결과, 남은 문제.
