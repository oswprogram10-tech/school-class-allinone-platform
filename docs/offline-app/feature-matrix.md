# 기능 대응표

> 현행 기준(2026-11-01): [사용자 답변](decisions-2026-11-01.md)이 이전 권고에 우선한다. 두 GitHub 저장소·역할별 독립앱·학부모 Android/iPhone 전기능·게임 기본0/무료 마켓·자격만료 읽기/복구만·약30명/공개배포를 적용한다.

2026-10-30. 아래 가능성은 새 앱의 설계 판단이며 설치형 구현·실기기 통과를 뜻하지 않는다. 교실망은 인터넷 없이 교사 PC에 연결한 경우, 단독은 모든 네트워크가 없는 학생 앱이다. 첫 출시는 준비한 수업 운영, 나머지는 장기 동등성 대상이다.

| 기능 | 온라인 구현·서버 의존성 | 기존 로컬·재사용 근거 | 교실망 / 단독·누락·출시 |
|---|---|---|---|
| 가입·초대·학교 승인·정책 | identity/account_setup routes, Firebase Auth/Firestore | essay_foundation·security | 최초 인터넷 필요. 등록 기기 제한 자격 신규. 로컬 계정=온라인 계정 가정 금지 |
| 학급·학생·명부·공동교사·교과권한 | classroom_routes, learning_extensions class grants | essay_foundation/stage2 | 준비 명부·권한만 교실 사용, 학생은 본인 자료만. canonical ID·membership epoch 신규 |
| ID·숫자코드·QR·그림 비밀번호 | identity·학생 UI | 기존 ID/코드 UI | 등록 기기 로컬 잠금만 가능. 첫 출시 숫자 방식. QR은 진입만, 그림 자격 후속 |
| 수업·단원·차시·학생별배정·진도 | learning_extensions course offerings | essay_stage2·essay-stage2.js | 준비 자료는 양쪽 가능. 첫 출시 공개·진행·마감, 진도는 수신확인 제출 기준. 새 제작 후속 |
| 템플릿·복수활동흐름·시간표 | learning_extensions lesson flows/schedules | essay_stage2 | 준비 정의 열람 가능, 제작·예약 후속. 실행중 crash·단계별 재시도 한계 별도 검수 |
| 문제은행·7종문항·루브릭·교육과정·검수 | assessment/curriculum/teacher_tools, question_types | essay_questions/curriculum/stage2 | 준비 문항 렌더 양쪽, 교사 평가. 학생에 정답 배포 금지. 새 제작 후속 |
| 과제·묶음·연장·공개취소·예외 | assessment_routes | essay_service/stage2 | 교실 준비 과제 제어, 단독 준비판본 유지. 제어 authority epoch 신규 |
| 초안·자동저장·구조화답안 | assessment_data, B09 IndexedDB | essay-offline.js/essay.js | 첫 출시 native 영속 DB 신규. B09 초안 재전송만 참고 |
| 제출·이력·재제출·고쳐쓰기·성찰 | assessment_routes | essay_stage2/3 | 교실 영속 수신 / 단독 고정 제출대기. 취소경합·receipt·온라인 중복방지 신규 |
| 수동채점·비공개초안·피드백·별도공개 | assessment/evaluation/learning | essay_service/stage2/3 | 첫 출시 교사 앱 가능, 학생 공개본만. 온라인 반영은 교사 검토·확정 |
| 객관문항 자동평가 | question_types | essay_questions | 교사/온라인 공통 규칙. 학생 정답 미보유이므로 단독 공식 자동채점 불가 |
| 문제첨부·그림·사진·음성·무결성 | evaluation_media, Storage | essay_materials/stage4 | 첫 출시 양쪽 로컬 저장 신규. 포맷·실제 녹음·용량 검증 필요 |
| OCR·전사 | evaluation_ocr, Tesseract/kor | essay_stage4 | 교사 엔진 동봉 조건부, 학생 기본 불가. 후속. 인쇄체 합성시험은 손글씨 보증 아님 |
| AI 제작·협의·묶음평가·비용·동의 | ai_authoring/evaluation_ai/_workflow, 외부 제공자 | 로컬 일부 모의결과·설정 | 인터넷 필요, 후속. 서버 비밀키 복사 금지·모의결과를 실제평가로 표시 금지 |
| 지원프로필·비계·관찰·음성피드백 | learning_extensions/evaluation_growth | essay_stage3/4 | 본인 준비 지원/피드백 열람. 고급 운영 후속 |
| 동료피드백·신고·교사검토 | learning_peer_review | essay_stage3 | 교실 배정·권한 재설계, 단독 다인 연결 불가. 후속 |
| 비교·공통피드백·익명투사·통계 | learning_extensions | essay_stage2/3 | 교사 로컬 집계 가능, 학생 공개본만. 후속·익명 재식별 방지 유지 |
| 포트폴리오·타임라인·생활기록부·CSV | evaluation_growth/exports/growth_timeline | essay_stage4/growth_timeline | 로컬 범위 가능, AI는 연결 필요. 후속·지침 검토/CSV 안전화 유지 |
| 진단·적응형진단·종이카드스캔 | classroom_diagnostics/adaptive_diagnostics·UI | 기존 진단/카드 UI 일부 | 교실 운영 가능성, 단독 별도설계. 후속·카메라/정확도 실검증 필요 |
| 출결참고·일반할일·알림장·면제/재개 | attendance/tasks_announcements | 로컬 동등 서비스 미확인 | 새 로컬 어댑터 필요. 학생 본인 목록만. 후속 |
| 타이머·집중·판서·뽑기 | classroom_toolkit | essay_toolkit·essay-toolkit.js | 교실 공유서버 / 개인 기능 가능성. 후속 |
| 투표·룰렛·익명표출 | vote_routes·실시간 런타임 | 교사용_프로그램/vote Node | 교실 가능성, 단독 다인투표 불가. 후속. node:sqlite 의존 |
| 탐구실·직소·PDF/PPTX·협업 | inquiry_service/routes·Storage·SSE | inquiry_service/jigsaw_inquiry | 교실 서버 / 준비 읽기만. 협업 단독 불가·후속 |
| 자료실·컬렉션·검색·복사배정 | marketplace/learning_extensions | 패키지 import/export stage2, 로컬 marketplace 없음 | 준비 사본 사용 가능. 검색/검토/게시/철회 온라인 필요·후속 |
| QTI3·외부LMS·외부링크 | QTI export·external_links | 자체 문제패키지 있음, 동일 외부기능 미확인 | 파일 가능성, 외부서버 불가. QTI는 LTI/성적전송 검증 아님·후속 |
| 정적게임4종 | game_routes/game_content/catalog | installed_modules drawer-sort/shape-clippers/edu-road/colorful-lab | 첫 출시 교실/단독 후보. 버전별 외부요청0·결과영속·native 입력검수 전 |
| Alley8·Donut·Pico·Edu-Runner3D·EduWorld3D | games_runtime·내장 엔진 | 기존 교사 Python/Node 런타임 | 첫 출시 교실 후보. 현재 다인모드 단독 불가. 앱·인터넷차단·재부팅 검수 필요 |
| 모듈서명·설치·관제·버전복원 | game_service·Storage | game_manifest/installer/runtime/gateway | 첫 출시 고정 승인번들, 설치관리 후속. 게임 원본과 배포본 해시 결속 |
| 임의 업로드 서버게임 | server_game_service/routes·격리 빌드 | 실제 격리 런타임 미입증 | 양쪽 차단. mock 승인/티켓 시험≠실제 코드 격리 |
| 보호자·관여·공유 | guardian_portal/engagement | 동등 로컬 포털 미확인 | 온라인 필요·후속. 학생 기기 자격으로 보호자/관리자 권한 불가 |
| 푸시·이메일·알림 | notifications·외부발송 | 동등 로컬 발송 미확인 | UI/API 배포됐으나 발송키 없어 비활성. 앱내 알림은 별도 권한 |
| 백업·복원·보존·2인승인·개인정보요청 | backup/evaluation_retention·Storage/IAM | SQLite 백업·stage4 보존복구 | 첫 출시 앱 DB+첨부+저널 백업 신규. 미전송 TTL 삭제 금지, 학교삭제 정책 별도 |
| 운영자·학교관리·네트워크진단 | admin_directory/school_admin/network_diagnostics | 일부 운영도구 | 로컬 진단 가능성, 학교/계정 승인은 온라인·후속 |
| 직접이관v3 | direct_migration routes/service | 서버/direct_migration | 과거 읽기전용 복원·명시 학생연결. 현재 수업 동기화 아님 |
| B21·B22·SSO | 독립 Cloud Run/DB·apps catalog | 별도 앱 | 온라인 필요·별도 제품 협의. 링크만 넣고 오프라인 지원으로 세지 않음 |

## 직접 확인·재사용 제한

`cloud/question_types.py`와 `서버/essay_questions.py`는 essay/true_false/multiple_choice/matching/ordering/short_answer/fill_in_blank를 선언한다. 유사한 두 구현을 동일하다고 가정하지 말고 golden fixture로 비교한 뒤 순수 Python 규칙을 하나로 추출한다.

`cloud/evaluation_media.py`: 문제첨부2MiB PNG/JPEG/PDF, 답안파일5MiB·전체15MiB, image PNG/JPEG/WebP와 audio WebM/WAV/OGG/MP4/M4A/MP3 계열의 MIME/확장자/magic 검사. `cloud/inquiry_file_validation.py`: 파일20MiB·압축해제60MiB. 새 앱이 서버한도를 임의로 늘리지 않는다. iPad 녹음 호환은 미검증이다.

B09 `essay-offline.js`는 IndexedDB v3 drafts/snapshots/courseSnapshots/courseFiles/deviceKeys, AES-GCM·소유자 경계·첨부 해시·학생 projection을 구현한다. `sw.js`는 essay.html/essay.css/essay-app.js/help-request-widget.js만 network-first로 보관한다. API/교사 화면 캐시가 아니다. `scripts/firebase_prepare.py:essay_bundle`은 학생 번들에 essay-offline.js를 합치며 web_files로 sw.js도 포함한다. 온라인 화면 일부가 로컬 학생 소스에서 생성된다.

그대로 재사용하지 않을 것: 7일 만료 삭제, 사용자 변경/로그아웃 삭제, 서버 offline-key 의존, 브라우저 profile 귀속, submit=false 초안만 전달, 자동 자료 갱신으로 판본 변경. 새 앱은 자격기간과 데이터 보존을 분리한다.

## 검증 근거와 한계

- docs/research/b09-lesson-offline-2026-10-27.md: 기존 보고서상 offline21·SW8 시험과 로컬 Edge 재실행. 실제 태블릿/학교망/설치형 시험 아님.
- docs/game-modules/phase2-completion-report-2026-10-30.md: 내장5종83/83, 슬롯15/15, 캐시3/3, 서버게임 mock/게이트웨이 검증. 임의 코드 실제 격리는 차단/미검증. 전체 물리상태·재부팅 복원 보장 아님. EduWorld 전체자산 약3.39GB·선택GLB 약1.98GB.
- docs/local-online-direct-migration-v3.md의 미배포 문구보다 최신 cloud/DEPLOYMENT_REPORT.md의 10월30일 배포 기록을 우선한다. 실제 교사자료 이관은 미수행이다.
- 현재 소스의 27개 *_routes.py, 주요 서비스 메서드, README·architecture와 대조했다. 표는 정적 경계 조사이며 모든 경로 실행시험이 아니다. 이번 문서 작업에서 제품시험을 재실행하지 않았다.
- 후속 회귀 근거: test_essay_question_types.py, test_essay_stage2/3/4.py, test_essay_offline.js, test_student_service_worker.js, test_tasks_announcements.py, test_firebase_inquiry.py, test_paper_card_scan.js, phase2 게임 러너. 기존 보고서 통과 수를 이번 성공으로 주장하지 않는다.

## 역할별 앱 배치 추가 결정 (2026-11-01)

| 앱 | 설치형 역할 | 범위 |
|---|---|---|
| 교사용 앱 | 교사 전용, Windows | 기존 교사 PC/교실 서버 운영 범위 |
| 학생용 앱 | 학생 전용, Windows/Android/iPad | 기존 학생 단독 학습·교실망 범위 |
| 학부모 앱 | 학부모 전용, Android/iPhone | 공지·일정·공개평가/피드백·성장기록·공지확인 모두 목표. 요약/공지 기본·공개 상세/첨부 선택 다운로드 |
| 관리자 | 설치형 앱 없음 | 온라인판에서만 운영. 관리자 계정으로 교사/학생/학부모 앱 로그인 금지 |

세 앱은 독립된 app ID·권한표·인증 진입점·설치/업데이트 단위·로컬 데이터 경계를 갖는다. 공통 패키지는 역할 제한이 없는 순수 규칙과 스키마만 공유한다. 하나의 앱 셸에 여러 역할 로그인·역할 전환을 넣지 않는다. 온라인 B21/B22 등 별도 서비스의 앱 ID와도 혼동하지 않는다.

학부모 앱이 별도라는 결정은 학부모가 오프라인에서 모든 학생 자료를 볼 수 있다는 뜻이 아니다. 자녀 연결·보호자 권한은 서버가 확인한 범위로 제한하고, Android/iPhone과 요약·공지/선택 공개자료의 범위를 적용하며, 기존 보호자 연결·교사 공개 정책을 유지한다. 관리자 기능은 설치판 기능표에서 제외하고 온라인 전용으로 표시한다.

## 게임 서버 배치와 실시간 교사 현황 결정 (2026-11-01)

“정적 게임”은 별도 게임 서버 없이 게임 규칙·자산을 기기에서 실행할 수 있다는 뜻이다. 실시간 현황 전송까지 서버 없이 된다는 뜻은 아니다.

| 모드 | 게임 실행 | 현황/기록 수신 | 네트워크가 없을 때 |
|---|---|---|---|
| 온라인판 | 온라인 서비스의 게임 관제/gateway가 게임 세션 실행 환경을 할당·관리 | 온라인 서비스가 이벤트를 저장하고 교사 화면에 전달 | 적용 안 됨; 온라인판의 게임 운영에는 연결 필요 |
| 오프라인 교실 | 교사 앱이 승인된 로컬 게임 서버/엔진을 교사 PC에서 시작·종료, 학생 앱은 교실망으로 참여 | 교사 PC가 이벤트를 영속 저장·확인한 뒤 교사 화면에 표시. 인터넷 불필요 | 학생-교사 LAN이 끊기면 기기에 보관 후 재전송, 실시간 표시는 중단 |
| 정적 단독 게임 + 교사 연결 | 게임 로직·필수 자산은 학생 기기에서 실행 | 연결이 있으면 온라인 서버 또는 교사 PC 수신기로 진행 이벤트를 실시간 전송 | 이벤트를 기기 outbox에 보관, 이후 전송. 실시간 교사 확인 불가 |
| 완전 단독 게임 | 지원되는 개인 게임을 학생 기기에서 실행 | 해당 시점에는 교사 수신기 없음 | 결과를 기기에 보관하고 나중에 수신/검토 |

실시간 현황 후보: 세션 참가/시작, 현재 단계·라운드, 제출/응답 요약, 점수/진행, 일시정지·완료와 heartbeat. 실제 화면·영상 스트리밍은 요구하지 않는다. 교사 화면에는 서버가 저장·확인한 이벤트와 마지막 수신 시각을 보여주며, 오래된 heartbeat면 `연결 끊김/현황 오래됨`으로 표시한다. 네트워크 연결만으로 기록 수신 완료로 보지 않는다.

온라인은 기존 게임 관제/gateway 아래 허용된 세션 실행 환경을 제공하고, 오프라인은 교사 PC가 승인된 엔진을 실행하는 adapter를 둔다. 공통 game ID/version/digest, 이벤트 형식과 상태 규칙을 공유한다. 임의 업로드 서버 게임은 실제 코드 격리가 입증될 때까지 두 실행 모드 모두 제외한다. 정적 게임 실시간 이벤트 브리지도 게임별로 구현·검수해야 하므로 현재 지원 완료가 아니다.

## 현재 결정에 따른 기능표 보정

학부모 Android/iPhone 앱의 공지·일정·공개 평가/피드백·성장기록·공지확인은 모두 목표다. 온라인 조회와 승인 자료의 오프라인 읽기를 분리한다. 위 표의 학부모 미정·온라인 포털만이라는 표기는10월30일 구현조사 기준이며 새 앱 기능 배제 의미가 아니다. 게임군 전체는 기본 제공 대신 마켓 선택 설치로 전환해야 하며 [게임 조사](research-games-modularity-2026-11-01.md)에 실제 누락을 기록한다.
