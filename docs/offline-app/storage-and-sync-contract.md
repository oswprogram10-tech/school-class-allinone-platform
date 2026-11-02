# 저장·계정·전송 공통 계약 v0.1

> 현행 기준(2026-11-01): [사용자 답변](decisions-2026-11-01.md)이 이전 권고에 우선한다. 두 GitHub 저장소·역할별 독립앱·학부모 Android/iPhone 전기능·게임 기본0/무료 마켓·자격만료 읽기/복구만·약30명/공개배포를 적용한다.

2026-10-30. 아래 /api/offline/v1은 제안이며 미구현·미배포다. 기존 쿠키/Origin 기반 /api/essay/answer나 과거복원 /api/migration/v3을 동기화로 재사용하지 않는다. 온라인 담당과 계약시험 합의 후 구현한다.

## 준비·세 환경

온라인준비→교실망→단독→교실망/온라인복귀에서 school/class/student/course/offering/assignment canonical ID를 유지한다. 이름·학번·코드로 자동연결하지 않는다. legacy ID는 namespace와 명시대응표를 둔다. 최초준비는 인터넷·유효계정·등록기기·교사권한·필수자료검증이 필요하다. 준비 후 교실망만으로 허용자료를 받을 수 있다. 인터넷/교사PC 모두 없으면 미준비수업을 새로 받을 수 없다.

준비상태는 `설정 필요/받는 중/용량 부족/다시 확인 필요/준비 완료`다. 자료·자격·실행조건을 모두 검사하며 필수누락을 완료로 표시하지 않는다. 인터넷연결·교실연결·자격·로컬저장·교실수신·온라인반영은 각각 표시한다.

학생 표시: `제출 대기—이 기기에 보관됨`, `교실 서버 수신 완료—온라인 전달 대기`, `온라인 수신 완료`, `오프라인 지연 도착—교사 확인 대기`, `판본 충돌—두 답안 보존`, `다시 로그인 필요—답안 보관됨`, `전송 실패—재시도 가능`. 네트워크연결만으로 제출완료를 표시하지 않는다.

## 수업 패키지

서명 manifest: schema_version·protocol_min/max·package_id·content_revision·issuer/key_id·school/class/course/offering·recipient/role·학생별배정·membership/assignment/base_answer revisions·created_server_at·credential_not_after·파일sha256/bytes/MIME/필수여부·게임id/version/digest/mode/필수자산dependency closure·최소앱버전·라이선스/출처·누락사유. canonical JSON과 서명·키회전을 고정하고 중복key·경로탈출·미지원version 거부.

교사 패키지에만 허용명부·평가기준/정답·수합자료를 recipient key로 봉인한다. 학생은 본인 과제·자료·공개지원/결과만 허용목록으로 받으며 정답·교사메모·다른학생답안/명부·비공개채점은 제외한다. 학생이 정답 없이 공식 단독자동채점한다고 주장하지 않는다.

임시분할다운로드→chunk/전체해시·형식검사→필수목록검사→원자활성화. 실패시 기존 활성본 유지. 판본은 불변이며 새판본을 나란히 저장해 작성중답안의 배포본을 바꾸지 않는다. 앱이 필수자료를 선택자료로 바꾸지 않는다. 현행 서버첨부/미디어한도를 유지하고 native녹음포맷 호환은 별도 검수한다.

## 영속 저장·백업

앱/OS사용자별 app-private SQLite·암호화첨부·OS vault를 쓰고 기존 서버/data와 분리한다. 학생별 account partition과 권한검사를 둔다.

| 테이블군 | 필수 불변조건 |
|---|---|
| schema_migrations | version/checksum/성공상태·업데이트전snapshot |
| device_accounts/credentials | device+subject·publickey·epoch·server_time_anchor, 비밀은vault |
| packages/package_files | package+revision·verified/active·불변hash |
| drafts/draft_revisions | assignment+student+branch·증가revision |
| submissions | submission_id·frozen_revision·본문/파일hash·base판본, 내용불변 |
| outbox/delivery_attempts | operation_id유일·device_seq·payload_hash·대상별상태/retry |
| inbox/receipts | origin_operation+destination유일·receipt·server_received_at |
| conflicts | 양쪽전체판본참조·어느쪽도삭제안함 |
| grades/feedback/game_runs/checkpoints | source·base_version·pending_review·publish |
| review_batches/audit | preview_hash·expected_versions·검토/확정·결과 |

초안변경과 dirty/outbox를 같은 SQLite transaction으로 commit한다. 첨부는 temp쓰기→flush→hash→원자rename→DBreference commit. 파일/DB는 한 transaction이 아니므로 startup journal로 pendingimport/orphan/missingblob 복구한다. 실패시 저장됨/제출성공 표시금지. power loss 보장범위는 filesystem 실검수로 기록한다.

제출은 그 시점 텍스트/구조화답안/첨부의 불변snapshot과 outbox를 한 transaction으로 만든 뒤 대기표시한다. 이후수정은 별도초안이다. debounce만으로 종료복구 보장하지 않으며 저장중/저장됨/실패·화면이동전flush·pause저장과 kill시험이 필요하다.

백업은 [SQLite Backup API](https://www.sqlite.org/backup.html) 또는 일관snapshot+첨부manifest+outbox+receipt+충돌을 함께 암호화·검증한다. 실행중 DB파일만 복사하지 않는다. 새위치 복원리허설·원본미덮어쓰기를 기본으로 한다. OS키는 타기기에 자동이동하지 않으므로 승인된 복구key wrapping·별도보호매체·재인증을 설계한다. 6자리코드를 백업암호로 쓰지 않는다. OS자동클라우드백업 범위를 검사한다. logout잠금과 기기제거를 구분하고 미전송수/backup을 안내한다. 만료·철회·계정전환·로그아웃·용량부족으로 미전송을 자동삭제하지 않는다. 물리분실/앱제거까지 무손실이라 약속하지 않는다.

## 계정·기기·7일 자격

1. 최초 인터넷에서 기존계정으로 검증하고 시스템브라우저 승인+짧은일회기기코드 교환을 기기공개키/challenge에 결속한다. 학생은 ID·숫자코드 UI유지. 온라인쿠키·비밀번호·서버코드해시·마스터키를 복사하지 않는다.
2. 서명자격은 device/subject/role·class/offering/assignment scopes·publickey·issued/not_after(기본7일)·membership/credential epochs·issuer/key_id. nonce와 기기서명proof로 bearer복제 방지. 일반계정관리·명부수정·보호자/관리자 권한 없음.
3. 정상인증 과정에서 사용자가 입력한 코드를 기기에서 별도salt/KDF/device-bound pepper의 로컬검증자료로 만든다. 서버해시를 받는 것이 아니다. 낮은엔트로피 숫자코드 하나로 data key를 보호하지 않고 OSvault·영속실패횟수·지연·기기잠금과 결합한다. root/admin 완전방어 아님. 실패제한 수치는 실측/보안검토 후 확정.
4. 단절중 마지막확인 ID/코드로 등록기기 잠금해제만 가능. 새기기등록·새계정인증 불가. 연결시 코드epoch·차단·탈퇴·학교정책/권한 재검사. 단절중 전역철회를 즉시 알 수 없는 한계 표시.
5. 만료후 새제출·채점/게임결과확정을 제한하되 자료/작성본은 보존한다. 복구·export·재인증후전송 경로를 남긴다. 만료와 복호화키폐기를 묶어 자료를 복구불능으로 만들지 않는다.
6. 마지막서명server_now·monotonic elapsed·관측wallclock으로 rollback탐지. 재부팅/조작으로 불확실하면 다시확인필요와 보존. 학생시각만으로 마감전제출을 확정하지 않는다.

교실신뢰는 등록시 확인한 CA/공개키/serverID, native TLS의 정상체인·주소·유효기간/용도·기기proof로 구성한다. QR은 경로만, 신뢰/로그인자격의 원천이 아니다. 인증서검증해제 금지. OS별 TLS/WS/SSE는 핵심 기술검증 대상이다.

## 전송·수신·중복·충돌

모든 envelope: protocol_version·operation_id(UUID)·origin_device_id·device_seq·actor/role·class/assignment·package_revision·base_answer/grade revisions·operation_type·canonical payload_hash·blobhashes·client_claimed_at(참고)·credential/epoch·signature. 같은ID 다른payload 거부. 순번gap/재정렬을 기록하되 한 누락이 다른과제를 영구차단하지 않게 한다.

학생직접온라인과 교사relay는 **같은 origin operation_id·원본서명**을 유지한다. 교사는 학생대신 새제출을 만들지 않는다. 온라인의 유일장부가 둘을dedupe한다. 교실은 DB+필수blob+inbox commit 후 signed receipt, 온라인은 dedupe장부+답안판본+receipt를 원자commit한다. 응답유실재전송은 같은receipt. TCP200/queued/교실receipt를 온라인완료로 표시금지. 학생원본은 온라인receipt와 보존정책 확인 전 남긴다.

임시실패는 backoff+jitter·항목별chunkresume. 401재인증대기,403권한확인,409충돌보존,422자료확인,429/503 Retry-After. 앱실행/foreground/연결복귀/재시도에서 이어가며 모바일상시백그라운드 전송은 보장하지 않는다.

학생의 충돌없는답안은 인증·현재배정·문항판본·base판본 검사후 자동반영한다. 다른기기/온라인수정·문항변경은 conflict로 양쪽전체보존, last-write-wins/자동병합금지. 해결은 새operation이며 이력을 숨기지 않는다.

마감후도착은 offline_late_pending_review로 원본보존·교사수락/거절. client시각만으로 마감전으로 바꾸지 않는다. 교실receipt시각도 PC시각 신뢰수준을 표시하며 서버정책을 우회하지 않는다.

채점/피드백/게임결과는 staging업로드→온라인현재판본·diff·source미리보기→교사 preview_hash/expected_versions 명시확정→반영. 확정전판본변경은 재검토. 결과공개는 별도기존절차. 게임source=classroom_server/device_solo를 표시하고 solo를 온라인서버검증점수로 취급하지 않는다.

취소: 미송신은 transaction으로 pending→cancelled tombstone, 고정본이력보존·새제출새ID. 송신lease/수신불명은 cancel_requested와 status조회. 서버는 receive/cancel을 같은장부에서직렬화한다. 취소선행이면 이후수신cancelled, 수신선행이면 already_received+receipt 후 기존재제출규칙. 교실만취소로 이미온라인수신을 취소했다고 표시금지. relay취소도 originID유지, 확인전 취소확인대기.

## 최소 API 제안

JSON메타·별도chunk blob. batch100/chunk1MiB는 초기제안으로 실측후확정이며 media5/15MiB정책과 별개. per-item상태를 반환한다.

| /api/offline/v1 메서드·경로 | 요청→결과·조건 |
|---|---|
| POST /device-authorizations | role/publickey/challenge→requestID·verificationURI·usercode·expiry. 공개rate제한·URL비밀없음 |
| POST /device-authorizations/{id}/approve | 기존온라인재인증·기기지문확인→일회승인·CSRF경계 |
| POST /devices/register | 승인proof→deviceID·signed자격·server_now·trustbundle |
| POST /devices/{id}/renew 또는 /revoke | freshauth/proof·현재권한→새epoch/expiry 또는철회. 삭제명령아님 |
| GET /capabilities | deviceproof→protocol/limits/game modes/server_now |
| POST /preparations | class/offering/student scopes·expected판본→불변manifest. 학생본인projection |
| GET /packages/{id}/manifest | revision→서명manifest/ETag. recipient검사 |
| GET /blobs/{hash} | Range/package참조→bytes/hash. 임의hash열람금지 |
| POST /blob-uploads | hash/size/MIME/owner→uploadID/missingranges/quota |
| PUT /blob-uploads/{id}/chunks/{index} | bytes/chunkhash→persistedranges. 멱등·다른내용거부 |
| POST /blob-uploads/{id}/complete | totalhash→형식/무결성확인된blob참조 |
| POST /operations | signedenvelopes/blobrefs→항목receipt/state. 원자dedupe/write |
| GET /operations/{origin_device}/{operation_id} | proof→영속상태/receipt/conflict/late. 본인/허용교사 |
| POST 동일경로 /cancel | cancelop/targethash→cancelled/already_received/needs_online_check |
| GET /changes | scopedcursor→receipt/공개결과/package·권한변경/nextcursor·tombstone |
| GET /conflicts/{id}, POST /resolve | 허용양쪽판본→expectedcase판본/선택→새receipt. 원본유지 |
| POST /teacher-reviews/preview | stagedIDs→diff/preview_hash/baseversions |
| POST /teacher-reviews/commit | hash/expectedversions/idempotencykey→itemresults·변경시409 |
| POST /late-arrivals/{id}/decision | 담당교사accept/reject/reason/expected판본→reviewreceipt |

교실은 같은envelope/수신/상태계약을 제공하되 사전온라인위임 밖의 등록/자격갱신·계정관리권한을 생성하지 않는다. relayactor와 학생원본서명을 둘 다 확인한다. native추가를 위해 기존Origin검사를 완화하지 않고 별도proof인증경계를 만든다. 기존도메인의 ownership/과제상태/재제출/transaction검사를 호출한다.

오류구조: code/message/operation_id/retryable/required_action/허용current_revisions/receipt/conflictID/server_now. 로그에 답안·자격원문 금지. version불일치도 미전송보존·업데이트필요 상태다.

## 설치 앱 간 역할 경계 결정 (2026-11-01)

교사·학생·학부모는 별도 앱 ID·인증 진입점·자격 namespace·OS 저장소 partition을 사용한다. 한 설치 앱에서 역할 계정 전환을 제공하지 않는다. 공통 operation/package schema를 공유해도 role scope와 recipient proof를 매 작업 검증한다. 교사 앱의 명부/채점 저장소, 학생 앱의 개인 답안 저장소, 학부모 앱의 승인된 자녀 보기 저장소를 합치지 않는다. 학부모는 Android/iPhone이며 승인된 요약·공지와 선택 다운로드한 공개 상세/첨부만 사용한다. 학생/교사 권한을 자동 상속하지 않는다. 관리자 역할·자격은 설치형 API에서 거부하고 온라인 서비스에만 둔다.

## 게임 실시간 이벤트와 전송 수신 확인 추가 결정 (2026-11-01)

게임 실행과 현황 전송은 별도다. 정적 게임은 로컬 실행 중이어도 교사가 실시간 현황을 받으려면 온라인 수신기 또는 교사 PC의 교실망 수신기가 살아 있어야 한다. WAN/LAN이 모두 없으면 이벤트를 로컬 `game_event_outbox`에 저장하고 복귀 후 재전송하며, 교사는 그동안 현황을 실시간으로 볼 수 없다.

게임 이벤트 envelope는 `game_run_id`, `event_id`(고유), `sequence`, `game_id/version/digest`, `mode`(`cloud_server`/`classroom_server`/`device_solo`), `student_id` 범위, `event_type`, 허용된 진행 요약, `base_session_revision`, `client_claimed_at`(표시 참고), signature를 포함한다. 서버는 수신·영속 저장한 뒤 event receipt/마지막 sequence를 반환한다. 재전송은 멱등 처리하고 같은 ID에 다른 내용이면 거부한다. 클라이언트 시각을 공식 제출/마감 시각으로 사용하지 않는다. 원시 화면·키 입력을 보내지 않는다.

교사 현황 화면은 수신 영수증이 있는 최근 이벤트만 보여주고 `last_received_at`과 `fresh/stale/disconnected` 상태를 분리한다. LAN 복구 후 pending 이벤트가 도착해도 실시간 발생한 것처럼 가장하지 않고 지연 수신으로 표시한다. 교실 PC 저장 receipt와 온라인 서버 receipt를 별도로 유지한다. 단독 점수는 온라인 서버 검증 점수가 아니다. 이벤트 내용과 빈도는 학생에게 안내하고, 교사가 보는 요약 범위를 최소화한다.

## 2026-11-01 반영: 자격 만료·마켓 게임

7일 만료 후 기존 자료 읽기·복구만 허용한다. 새 초안 작성/편집·게임 진행·확정/제출은 제한하고 자격 갱신 후 재개한다. 만료 직전 편집 내용과 outbox/첨부는 안전 저장·보존한다. 복구·백업·재인증 경로를 막지 않는다.

게임은 기본 설치0개이며 마켓 설치ID/판본·class assignment를 검증한다. 수업 패키지는 선택 게임의 정확한 digest·필수자산·라이선스를 참조한다. 게임 삭제/업데이트와 기록 수명은 분리한다. 정적 게임을 포함해 모든 제공 가능한 단계/점수/문항별응답·오답 이벤트를 보관·전송하되 없는 정보는 해당 없음, 미수신은 미수신으로 표시한다.
