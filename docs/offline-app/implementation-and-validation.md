# 배치·개발·검수 계획

> 현행 기준(2026-11-01): [사용자 답변](decisions-2026-11-01.md)이 이전 권고에 우선한다. 두 GitHub 저장소·역할별 독립앱·학부모 Android/iPhone 전기능·게임 기본0/무료 마켓·자격만료 읽기/복구만·약30명/공개배포를 적용한다.

2026-10-30. 이 파일은 계획이며 아래 소스·테스트는 미구현이다. 업무소스변경·온라인배포 권한을 확대하지 않는다.

## 배치·공통화

| 제안경로 | 책임 |
|---|---|
| packages/offline-contracts | JSONSchema·패키지/전송·goldenfixtures |
| packages/learning-core | 순수문항/평가규칙·JSrenderer |
| packages/offline-core | Rust저장·outbox·receipt·암호·transfer |
| apps/offline-teacher | WindowsTauri·교사capability·runtime supervisor |
| apps/offline-student | Windows/Android/iOS Tauri·학생capability |
| adapters/offline-classroom | 기존Python서비스·SQLite·Node엔진연결 |
| adapters/offline-cloud | 미래온라인통합제안·온라인담당소유 |
| runtimes/offline-bundles | version/hash/license manifest, 바이너리는배포산출물 |
| tests/offline, docs/offline-app | 합성/nativetest·본설계문서 |

cloud/site·cloud API·서버/·교사/학생용 기존경로·B21/B22 appID는 유지한다. 온라인전체복사fork 금지. 공유체크아웃 브랜치전환금지·후속구현은 별도worktree와 허용파일범위를 명시한다.

공통추출 순서: (1) cloud/question_types와 서버/essay_questions를 fixture비교 후 순수Python 권위규칙 하나로 추출하고 두서버는wrapper. (2) 기존JS의 renderer를 fetch/auth/storage에서분리, native/교실/온라인어댑터구현. Python을iOS에 통째이식하지 않음. 클라이언트필수형식은 schema/fixture 공유, 정답평가는교사/온라인. (3) 채점/게임/전송상태·ID·판본은 공통계약·Rust/Python동일fixture. (4) 게임원본에서빌드·서명/hash manifest로 installed_modules/온라인파생본결속, 수동복사본을새원본으로만들지않음.

새teacher supervisor는 별도app데이터/설정으로 고정Python/Node를시작한다. START.bat/launch.py는 기존사용자용유지. launch의 자동npm설치를 수업중호출하지않는다. 기존DB/env/cert를자동연결하지않고 별도DB를준비패키지로채운다. 기존essay_service mixins·검증·game manifest/installer/gateway를재사용하되 기기자격→actor어댑터가 기존권한검사를통과해야한다. 쿠키복사금지·기존사용자DB자동마이그레이션금지. 과거자료는v3별도명시복원.

README는Python3.10+/Node22.5+를요구하며 launch의Node18안내는충분조건아니다. 모든엔진lockfile·native/Prisma/node:sqlite/Socket.IO를 조사해 유지보수버전고정·Windows빌드검증. pip/npm/CDN/폰트/필수자산을수업중받지않는다. 온라인 SOURCE_FILES/Hosting/Docker경계 변경은온라인담당회귀후별도수행.

## 온라인 B09 분리 인계

대상: 학생용_프로그램/essay-offline.js·essay.js·sw.js·essay.html, scripts/firebase_prepare.py essay_bundle/web_files, cloud/site/online-scope.html, 관련시험. 온라인화면일부가학생소스로빌드되므로cloud/site만고치면끝이아니다.

1. 원래온라인담당이 SWscope/cache·IndexedDBschema·암호키복구·TTL/로그아웃/계정전환삭제경로를확인. 미전송수/회수가능성부터검사, 실제자료는사용자선택없이전송하지않음.
2. 일반쿠키/HTTPcache와의도적업무DB를구분. 신규업무DB생성중단전환을설계하되기존자료부터복구.
3. 같은origin브라우저에서인증·소유자확인후 서버receipt 또는사용자선택암호화export. native가타originIndexedDB/nonextractable키를자동읽는다고가정금지. 쿠키/데이터키복사대신내용별도봉인패키지.
4. receipt/export검증/사용자확인전 SWunregister/cachepurge/DBdelete/key제거금지. 회수전TTL실행방지도필요. 이번세션은수정안함.
5. 회수확인후 온라인B09호출/등록/DB분리·native어댑터독립. 로그인/QR/저장/제출/재인증/공개회귀 후원래세션배포.

완료근거: 실패/만료/다른계정/키손상/중복receipt회수시험·온라인신규업무DB없음·쿠키허용·rollout/fallback기록. 앱출시가B09삭제승인은아니다.

## 게임 운영

첫출시 목표는 정적4종의단독모드와 내장Alley8/Donut/Pico/Edu-Runner/EduWorld의교실망모드를각각검증하는것이다. gameID/version/digest/platform/mode/검수기록에지원표결속. 모든게임단독가능주장금지·실패게임조건표시. 외부요청/CDN/npm/pip/telemetry의필수의존을인터넷차단계측한다. EduWorld는선택수업자산dependency closure·누락검사, 전체수GB자동배포금지. 임의업로드서버게임은차단유지.

교사는 제출/채점/라운드완료/checkpoint영속후수신확인. PC재부팅후완료기록/자격복구·진행게임은마지막checkpoint에서교사재개/라운드재시작. 물리전체상태복원약속금지. 기존83/83은설치형/학교망/재부팅성공증거아님. 게임source는교실서버/단독으로구분.

## 단계와 완료 기준

인력/기기/계정미확인으로 기간확정하지않는다. 단계마다source·fixture·명령·결과보고서. UI스텁/mockreceipt/하드코딩성공은완료아님.

| 단계 | 산출물 | 통과기준 |
|---|---|---|
| 0조사 | 기능표·기술·API·검수계획 | 조사/미검증구분·앱완료아님 |
| 1native검증 | 3OS최소앱·DB/vault/TLS/media/WS/업데이트 | kill복구·키·연결·실서명검수. iPad불가시전체게이트보류·Windows/Android진행가능. 실패시Capacitor비교 |
| 2공통형식/규칙 | schema/fixtures·Python순수규칙·JSrenderer·adapters | 7종문항·projection·평가/재제출동일·기존회귀. 온라인변경은담당협의 |
| 3단독학생 | 등록→준비→전망단절→자료/첨부→초안/고정제출/취소→재실행/backup | 유실0·불완전준비거부·만료보존·파일/DB복구. 실제Windows/Android, iPad별도대기 |
| 4교사/교실 | 고정런타임·pairing·공개/진행/마감·수합/수동채점/별도공개·게임 | 인터넷차단·교사+학생앱·PCkill후receipt/답안/채점/완료복구 |
| 5환경전환/온라인 | 새API·blobresume·dedupe/conflict/late·교사preview/commit | 가상/에뮬레이터직접+relay중복0·양쪽보존·답안자동·교사확정전반영0. 운영미배포명시 |
| 6배포/현장 | 서명설치/업데이트·권한·학교/개인·접근성·약30대 | 실제OS별설치/복구·학교약30대별도. iPad미검수면전플랫폼완료금지 |
| 7동등성 | 제작·고급평가·탐구/진단·출결/할일·통계·자료실·보호자 | 기능별계약·코드공유·검수. AI/B21/B22/발송/임의게임외부조건별도 |

## 합성 자동검증 계획

가짜학교/35학생·임시앱DB·합성첨부·가상시각/테스트키만사용. 운영Firestore·서버/data실DB·기기실자료금지. DBunit→contractfixture→fakeHTTP→필요시격리FirebaseEmulator→nativeUI 순서. 실제없는새시험통과주장금지.

| 시험 | 장애주입 | 판정 |
|---|---|---|
| T01 | download절반중단·hash/MIME변조·traversal·version불일치 | 기존활성본유지·가짜준비완료0 |
| T02 | autosave/submit전후kill·rename/DBcommit사이kill | 저장성공revision복구·orphan정리·missingblob탐지 |
| T03 | 응답유실·100회재전송·직접/relay동시·순서역전 | 원operation반영1·동일receipt |
| T04 | 온라인/타기기답안·문항변경·공개취소 | conflict/review·양쪽보존·덮어쓰기0 |
| T05 | pending/lease/수신전후취소·relay역전 | 장부직렬화·새제출새ID·가짜취소0 |
| T06 | 7일만료·시각앞뒤조작·재부팅·코드변경/차단/탈퇴 | 새확정제한·자료보존·재인증재개·client시각판정0 |
| T07 | diskfull·Dblocked/corrupt·blob누락·pause/kill | 실패표시·복구경로·미전송회수0 |
| T08 | 타학생/학급/역할·위조credential/manifest·nonce재생·같은ID다른hash | 차단·답안/정답노출0 |
| T09 | 교실receipt직후kill·게임종료직후kill·재입장 | receipt대응자료/채점/완료영속·checkpoint범위명시 |
| T10 | teacherpreview후온라인변경·commit중복·결과공개 | CAS재검토·중복0·별도공개전노출0 |
| T11 | 마감후도착·client날짜속임·teacher시각오차 | late review·교사결정·원본시각보존 |
| T12 | encryptedbackup→새위치복원·key회복·업데이트중단/schema실패 | DB/blob/outbox/receipt/conflict일치·원본보존 |
| T13 | 인터넷/DNS차단·LAN만·전망차단·재실행 | 모드정확·외부필수요청0·준비자료실행 |
| T14 | 약30합성·복수게임·slot초과·serverrestart·retry부하 | 손실/중복0·지연/용량측정. 실제30대주장금지 |

공통화때 README Pythonunittest와변경관련Node/게임/빌드회귀를실행한다. 핵심: questiontypes·stage2/3/4·firebase도메인·essaybrowser/offline/SW·gamegateway/hub·phase2엔진·firebasebuildsource허용목록. 이번은문서만이라제품전체회귀미실행.

## 실제 기기 검수와 현 상태

| 대상 | 가용성 | 직접확인 | 상태 |
|---|---|---|---|
| 교사Windows | 보유·모델/OS미확인 | 깨끗한설치/서명/firewall/TLS/엔진·재부팅·업데이트·backup | 미실행 |
| 학생Windows | Windows보유·역할/대수미확인 | 학생설치·단독·전망단절재실행·계정전환/한글/media | 미실행 |
| Android | 보유·모델/OS미확인 | APK/Play업데이트·강제중지/절전·Keystore·녹음/LAN/터치/보조공학 | 미실행 |
| iPad | 보유하나당장사용불가 | Mac/Xcode/서명·설치/업데이트·Keychain/LAN/ATS/TLS/녹음·재시작 | 기기대기/미검증 |
| 학교지급/개인 | 관리환경미확인 | MDM/설치정책·공유기기격리·분실/잠금·uninstall·학교filter | 미실행 |
| 교사1+학생약30대 | LAN사용 가능을 계획 전제로 채택·실제 AP 미검수 | APisolation/DHCP/IP변경·동시수합·인터넷차단·게임별GPU/전송·PCrestart | 미실행 |

검수기록: 날짜·앱/게임digest·OS/model·관리유형·AP/network·학생대수·자료MiB·예상/실제·p50/p95·손실/중복·비식별로그/화면·재현절차. 성능/용량목표는실측후합의. 기존합의대로로그인3초를임의출시차단기준으로재도입하지않는다.

출시완료는세학생플랫폼실설치+교사Windows+학부모Android/iPhone·지원게임버전·장애/충돌/만료보존·서명/배포경로준비가필요하다. iPad미검수는해당플랫폼미완료. 기존35명합성자료와신규약30명목표·실제기기검수는별도다. 실제자료는검수뒤교사가고른학급부터명시적적용하며자동이관하지않는다.

## 역할별 앱 구현·검수 추가 기준 (2026-11-01)

| 산출물 | 별도 앱 ID·인증 | 설치 기능 범위 | 현 상태 |
|---|---|---|---|
| 교사 앱 | 교사 전용 | Windows; 수업 준비·교실 서버·수합·수동 채점 | 설계, 구현 전 |
| 학생 앱 | 학생 전용 | Windows/Android/iPad; 준비 수업·단독 작성·교실 접속 | 설계, 구현 전 |
| 학부모 앱 | 학부모 전용 | Android/iPhone, 공지·일정·공개평가/피드백·성장·확인 | 범위 확정, 구현·검수 전 |
| 관리자 | 설치 앱 없음 | 온라인 관리자 서비스만 | 설치판에서 제외 확정 |

세 앱을 하나의 멀티역할 로그인 앱으로 합치지 않는다. 공통 라이브러리를 공유하더라도 별도 앱 ID, 최소 권한, 자격 namespace, 인증 테스트, 앱별 OS 저장소와 패키지를 유지한다. 학생 앱에서 교사 자료·타 학생 정보 접근, 학부모 앱에서 서버가 연결 승인하지 않은 자녀 자료 접근, 어느 설치 앱에서든 관리자 로그인 시도가 거부되는 통합 보안 검수를 포함한다. 관리자 흐름은 온라인 웹의 별도 검수 대상이다.

학부모 Android/iPhone과 승인 정보 범위는 확정됐으나 구현·기기 검수·배포가 완료되기 전까지 지원 완료로 처리하지 않는다. 다음 범위 결정 시 교사/학생 결정과 섞지 않고 별도 기능·데이터 계약을 작성한다.

## 온라인/교실 게임 실행과 교사 현황 추가 결정 (2026-11-01)

온라인판의 서버 의존 게임은 온라인 게임 관제/gateway가 세션 실행 환경을 마련하고 관리한다. 오프라인 교실판은 교사 앱 supervisor가 승인된 게임 엔진을 교사 PC에서 로컬로 시작하고, teardown 뒤 포트를 닫는다. 학생 앱은 등록된 교실망 연결로만 참여한다. 한 게임당 공개 인터넷 서버를 새로 만들 필요는 없다. 동일 게임 ID·버전·digest·세션/event 계약을 쓰되 cloud adapter와 classroom adapter를 분리한다.

정적 게임은 로컬에서 실행하면서 연결된 경우 교사 수신기로 실시간 진행 이벤트를 보낼 수 있다. 모든 네트워크가 끊기면 기기에 저장 후 연결 복구 때 전송하며, 그 기간 동안 실시간 교사 현황은 제공되지 않는다. 게임 실행이 서버 불필요하다는 사실만으로 현황 전송이 자동 구현되는 것은 아니다. 화면/키입력 스트리밍은 범위에 두지 않는다.

추가 검수: (a) 온라인 세션과 교실 세션의 이벤트가 올바른 학급/학생에 격리, (b) 교사 PC가 이벤트를 저장한 뒤에만 교실 수신 표시, (c) WAN 없이 실시간 LAN 수신, (d) LAN 단절 중 학생 outbox 보존·복귀 후 중복 없는 재전송, (e) 앱 heartbeat 지연 시 현황 stale 표시, (f) 기기 단독 기록이 서버 검증 점수로 표시되지 않음. 게임별 이벤트 브리지는 구현 전이며 이 검수 결과도 미실행이다.

## GitHub 저장소 관련 권고 (2026-11-01)

2026-11-01 후속 답변으로 온라인판/설치판 GitHub 저장소 두 개 분리가 확정되어 이전 단일 저장소 권고를 대체했다. 설치판에는 교사·학생·학부모 독립 앱을 둔다. 공통 규칙·스키마는 하나의 원본에서 버전 고정 패키지로 공급한다. 실제 저장소 생성·추출·push는 수행하지 않았다.

## 착수 시점에 대한 사용자 결정

사용자는 기존 기능 중 미완성인 부분을 먼저 구현한 뒤 다시 요청하기로 했다. 그 요청이 오면 당시 저장소·브랜치·미커밋 변경·배포 보고서를 새로 확인하고 설계를 갱신한 뒤 구현한다. 이 문서는 조사·계획 완료 기준이며 오프라인 앱 구현을 지금 시작하라는 뜻이 아니다.

## 현행 소스 배치·출시 조건 (이전 단일 저장소 권고 대체)

온라인 GitHub repo: 서버/웹/마켓/API·공통규칙 원본과 versioned artifacts. 설치판 GitHub repo: apps/teacher(Windows), apps/student(Windows/Android/iPad), apps/parent(Android/iPhone), offline-core·교실어댑터. 별도3개 앱·관리자 설치제외. 공통원본 전체복사 대신 고정버전 package·schema·게임 digest로 연결한다. repo생성/이동/push는 향후 작업이며 지금 수행 안 함.

이전 최소 첫출시/기본번들게임 목표는 내부 구현 순서의 역사 기록이다. 모든 게임 기본0/무료마켓·개별배포를 온라인과 설치판에서 검수한다. Windows/Android 내부 검수 후 Apple Simulator/실기기 검수, 약30명 교실 실측. 공개는 기능 목표를 최대한 구현한 뒤 진행하며 미검증 기능을 완료로 세지 않는다. 에뮬레이터만으로 실제기기·학교망·스토어배포본 검수 완료를 선언하지 않는다.
