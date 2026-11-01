# Bundled engine phase-2 run

Started: 2026-10-30T02:10:03.400Z

## alley8 — passed

- PASS teacher launch redirects to class-scoped real page
- PASS teacher WebSocket server_info issues 4-digit room code — 2171
- PASS student launch redirects to class-scoped real page
- PASS student WebSocket join appears on teacher roster — 합 합성 학생 현재 튜토리얼 | 시도: 0회 진행 중
- PASS real WASD/Shift input moves the 3D player and clears tutorial corridor — {"before":{"x":0,"z":-10,"stage":0},"after":{"x":-7.062363918693576e-15,"z":18.166450000000008,"stage":1}}
- PASS progress_update reflected as stage 1 on teacher view — 합 합성 학생 현재 1번 골목 | 시도: 1회 진행 중
- PASS engine cookie is issued to student browser — tg_engine_alley8_synthetic-class-a=***
- PASS student session cannot open the teacher page — 403 {"error":"교사 PC의 localhost에서 교사용 화면을 열어주세요."}
- PASS class A student cookie is rejected for class B — 401 {"error":"학생 또는 교사 화면에서 게임 입장을 눌러 주세요.","code":"ENGINE_UNAVAILABLE"}
- PASS reconnect re-joins the running engine session — client stage after reconnect=1
- PASS teacher UI stop ends the session on the student screen
- PASS student return link points to hosting student hub — {"href":"http://127.0.0.1:53119/학생용_프로그램/essay.html","text":"← 학생 배움터"}
- PASS teacher return link points to hosting game console — {"href":"http://127.0.0.1:53119/cloud-games.html?class_id=synthetic-class-a","text":"← 게임 관제실"}
- PASS teacher return link navigates to the game console
- PASS teacher-stopped room rejects a new join after reload — {"error":"입장 실패: 선생님이 이 게임 세션을 종료했습니다. 새 룸 코드가 나오면 다시 접속해 주세요.","gameStarted":false}
- PASS return + stop flow leaves no uncaught page error — {"error":"입장 실패: 선생님이 이 게임 세션을 종료했습니다. 새 룸 코드가 나오면 다시 접속해 주세요.","gameStarted":false}
- PASS student return link navigates to the student hub

## donut — passed

- PASS teacher UI creates an HTTP room with 6-digit PIN — 594428
- PASS student HTTP/SSE join shown in teacher lobby — 👤 합성 학생 준비완료
- PASS student reload re-joins the same SSE room without a duplicate roster row
- PASS teacher start signal reaches student over SSE
- PASS real pointer movement moves the donut hole — {"target":{"x":864.9803323157846,"y":420.8858646232641},"moved":{"x":863.8336619919528,"y":419.9851483921386}}
- PASS swallowing a correct prop increments real game state — {"initial":{"correct":0,"wrong":0,"hud":"0 / 2개"},"after":{"correct":2,"wrong":0}}
- PASS student progress reflected on teacher leaderboard — 🥇 합성 학생 크기: 52px (Q2) 정답: 2개
- PASS HTTP session cookie is issued — tg_engine_donut_synthetic-class-a=***
- PASS student cookie cannot load teacher page — 403
- PASS class A cookie rejected for class B — 401 {"error":"학생 또는 교사 화면에서 게임 입장을 눌러 주세요.","code":"ENGINE_UNAVAILABLE"}
- PASS teacher UI end reaches student result overlay
- PASS student return link present — http://127.0.0.1:53119/학생용_프로그램/essay.html
- PASS return link reaches student hub
- PASS teacher return link reaches the game console

## pico — passed

- PASS teacher dashboard registers over WebSocket — 6
- PASS dashboard issues group join code — 2573
- PASS student WebSocket join appears in teacher group card — 1모둠 (1명) 대기 Stage 1 00:00 합성 학생 1모둠 입장 코드 2573 QR을 찍거나 숫자 코드를 입력하세요. 누적 클리어 기록: 클리어 기록 없음 💡 힌트 🚪 문 열기 ⏸ 정지 ▶ 시작 ■ 종료 2
- PASS student reload rejoins the waiting group over WebSocket without a duplicate roster row
- PASS teacher start command reaches student stage over WebSocket
- PASS teacher card shows running state
- PASS real ArrowRight input changes platformer player state — {"before":{"x":144,"y":555.4,"hud":"00:00.52"},"after":{"x":308,"y":584,"hud":"00:03.07"}}
- PASS in-game timer advances from teacher start — 00:03.07
- PASS teacher dashboard pauses the active group — 1모둠 (1명) 일시 정지 Stage 1 00:00 합성 학생 1모둠 입장 코드 2573 QR을 찍거나 숫자 코드를 입력하세요. 누적 클리어 기록: 클리어 기록 없음 💡 힌트 🚪 문 열기 ⏸ 정지 ▶ 계속 ■ 종료 2모둠 (0명) 일시 정지 Stage 1 00:00 접속자 없음 2모둠 입장 코드 6400 QR을 찍거나
- PASS teacher dashboard resumes the paused game
- PASS real KeyD input puts player two on the switch and holds the door open — {"p2x":308,"pressed":true,"doorOpen":true}
- PASS real movement and jump input clears the stage and updates teacher results — {"groups":"1모둠\n(1명)\n다음 단계 대기\nStage 2\n00:00\n합성 학생\n1모둠 입장 코드\n2573\nQR을 찍거나 숫자 코드를 입력하세요.\n누적 클리어 기록:\nStage 1\n00:09\n💡 힌트\n🚪 문 열기\n⏸ 정지\n▶ 시작\n■ 종료\n2모둠\n(0명)\n진행 중\nStage 1\n00:00\n접속자 없음\n2모둠 입장 코드\n6400\nQR을 찍거나 숫자 코드를 입력하세요.\n누적 클리어 기록:\n클리어 기록 없음\n💡 힌트\n🚪 문 열기\n⏸ 정지\n▶ 시작\n■ 종료\n3모둠\n
- PASS engine session cookie is issued — tg_engine_pico_synthetic-class-a=***
- PASS student cookie cannot open teacher dashboard — 403
- PASS class A cookie rejected for class B — 401 {"error":"학생 또는 교사 화면에서 게임 입장을 눌러 주세요.","code":"ENGINE_UNAVAILABLE"}
- PASS student return link present — http://127.0.0.1:53119/학생용_프로그램/essay.html
- PASS teacher dashboard ends the group and informs the student
- PASS ended group rejects re-entry using the old join code — 선생님이 이 모둠의 게임을 종료했습니다. 새 접속 안내를 받아 주세요.
- PASS student return link navigates to the student hub
- PASS teacher return link navigates to the game console

## edu-runner-3d — passed

- PASS teacher entry authenticates through platform proxy
- PASS synthetic map created through authenticated teacher API — 200 {"id":"5395863e-e47c-4197-805b-64be4085ed13","shareSlug":"MAP-7A647F","title":"합
- PASS teacher UI creates a six-character room — 67USWL
- PASS student Socket.IO join reflected in teacher room
- PASS student Socket.IO reconnect restores the same room session after a loopback network interruption
- PASS teacher start signal drives the 3D play page
- PASS real arrow input changes runner lane — {"before":0,"after":-1.9999999999997926}
- PASS runner reaches and answers a real O/X gate — {"state":"run","x":-2,"lane":-1,"d":67.40414399996281,"score":120,"lives":3,"answers":1,"time":5.603299999997017}
- PASS teacher dashboard receives live player progress — ← 게임 관제실 🏃 에듀런 3DTeacher CMS 내 보관함 공유 허브 퀴즈 만들기 합성 교사 로그아웃 학생 입장 화면 ● 실시간 레이스 중 룸 코드: #67USWL 합성 OX 지도 게임 강제 종료 성적표 다운로드 (Excel) 실시간 학생 완주 / 러닝 현황 완주: 0명 (0%) 
- PASS teacher UI stop ends student run
- PASS both return links injected — {"studentExit":"http://127.0.0.1:53119/학생용_프로그램/essay.html","teacherExit":"http://127.0.0.1:53119/cloud-games.html?class_id=synthetic-class-a"}
- PASS class A cookie rejected for class B — 401 {"error":"학생 또는 교사 화면에서 게임 입장을 눌러 주세요.","code":"ENGINE_UNAVAILABLE"}
- PASS student return link reaches the student hub
- PASS teacher return link reaches the game console

## eduworld-3d — failed

- PASS teacher studio auto-enters with platform identity
- PASS two synthetic students enter the proxy class room
- PASS student reload reconnects to the class room and restores the live connection
- PASS teacher default lesson saved through authenticated API
- PASS teacher publishes a reviewed lesson revision
- PASS proxy-created class appears in teacher run selector — Thinkgrow 학급
- PASS teacher UI starts a lesson run — 영어 길 안내 연습 · 진행 중 · 완료 0/2회 · 검수 판본
- PASS teacher assigns a pair and student B becomes runner
- PASS student room receives the started run over SSE
- FAIL real movement input changes the student actor state — {"before":{"x":0,"z":0,"online":true},"after":{"x":0,"z":0,"online":true}}
- ERROR [eduworld-3d] real movement input changes the student actor state: {"before":{"x":0,"z":0,"online":true},"after":{"x":0,"z":0,"online":true}}
