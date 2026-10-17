# 통합 검토 결과와 다음 작업 지시 — 2026-10-17

> 이후 사용자의 작업 재개 요청으로 추가 보강·검증을 진행했다. 다시 사용자가 Antigravity로 나머지를 이관하도록 요청했으므로, **최신 상태와 실행 지시는 같은 폴더의 `ANTIGRAVITY_REMAINING_WORK_PROMPT.md`를 우선한다.** 아래 초기 실패/미지원 설명 일부는 해결됐다. 최신 전체 에뮬레이터 147개 및 점검 22개 통과, 후속 백업 단위 89개·UI VM 13개·실제 게임 브라우저 검사 통과. 다만 최신 ZIP 백업의 실제 통합 검사와 UI 번들 연결·운영 배포·GitHub 업로드는 남아 있다.

## 판정

외부 두 작업은 코드가 실제로 존재하지만 **전체 완료·배포 가능 판정은 아니다**. 검토 과정에서 수정했고, 추가 통합 검증 및 UI/배포 작업이 남았다. 사용자의 5시간 한도 잔여 10% 마무리 지시에 따라 현재 작업을 저장한다. 마지막 확인은 잔여 4%였다. 실제 운영 사이트·클라우드 자원·GitHub는 이번 검토에서 변경하지 않았다.

저장소:

```text
C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01
```

브랜치 main, 기준 HEAD `4e5abdb4c83301b80ba70d26d9f30110d580af5a`. 기존 tracked 변경과 많은 untracked 파일은 모두 보존한다. reset/checkout/clean으로 정리하지 않는다. cloud 전체가 아직 untracked이므로 HEAD만 복사하면 작업이 사라진다.

## 검토·수정한 사항

### 학습 기능

`cloud/learning_extensions.py`와 해당 단위 테스트를 검토·보강했다.

- 암호화 실패 시 약한 대체 암호화를 사용하는 경로를 제거했다.
- 공통 피드백 중복 방지와 변경을 트랜잭션으로 보강했다.
- 실제 UUID 답안 버전 조회, 동료 평가의 동의·현재 소속·익명 응답을 보강했다.
- 학생 지원 프로필의 다른 학급 자료로 대체하는 경로를 차단했다.
- AI 사용 약속의 학급 접근 검사, 음성 피드백 공개·미디어 검사, 문제 패키지의 정식 검증·미확인 초안 저장을 보강했다.
- 수업 종료 시 실제 백업을 만들지 않았는데 `saved`라고 표시하던 것을 `not_created`로 고쳤다. 클라우드 디스크 여유 공간의 가짜 수치를 없앴다.
- `cloud/api_server.py`에서 학습 확장 API를 기존 서비스 뒤에 연결했다.

**여전히 중요:** `cloud/evaluation_materials.py:get_answer_media()`의 학생 본인 미디어 다운로드 경로에는 음성 피드백 채점 공개 여부를 검사하는 교차 서비스 보강이 필요하다. 서비스 목록만 숨겨서는 충분하지 않다. 동료 평가·음성 피드백 경쟁 상황과 철회에 대한 실제 통합 테스트도 필요하다.

### 백업·복구

`cloud/backup_service.py`, `backup_scope.py`, `backup_manifest.py`, 새 `backup_snapshot.py`와 테스트를 보강했다.

- 정책 revision 충돌을 트랜잭션 내부에서 검사한다.
- 고정된 Firestore 제공자 read_time으로 RunQuery/BatchGet을 수행하고 재개 시 같은 시점을 사용한다. 1시간 초과는 거부한다. 실제 SDK에서 live 조회로 조용히 대체하지 않는다.
- 내용 전체의 지문, 복구 대상 비어 있음, 생성 전용 쓰기와 읽기 검증, 관계 검사, 실제로 생성한 문서·미디어만 조건부 정리하도록 보강했다.
- 학습 확장 컬렉션을 범위에 추가했다. 임시 게임 입장권·실행 세션·lease는 명시적으로 제외했다.
- **게임 엔진 상태의 Storage 원본을 백업하는 기능은 아직 없다.** 소유 학급에 engineStates가 있으면 `BACKUP_ENGINE_STATE_UNSUPPORTED`로 완성을 막는다. 문서 포인터만 저장하고 완전 백업이라고 표시하지 않는다.
- 보존 기간이 미정이므로 Bucket Lock과 영구 삭제 안전 장치를 완화하지 않았다.
- 백업 정책/생성/목록/미리보기/격리 복구 API와 Scheduler OIDC 전용 내부 API를 연결했다. 실제 Scheduler와 최초 설정 UI는 아직 연결하지 않았다.

### Codex 담당: 실제 게임 서버 기반

- 새 `cloud/engine_bridge.py`: 60초 일회용 입장권, 해시 저장, POST 교환, 권한·학급·참여자·인증 철회 재검사, 실행 lease/fence, 비공개 Storage 체크포인트 무결성 검증.
- 새 `cloud/games_runtime.js`: Python API 앞 Node 게이트웨이, 신뢰된 내장 게임 4개만 실행, 서버 전용 임의 키로 서명한 역할 정보, HTTP/WebSocket 중계, 주기적 권한 확인, 상태 저장·복구.
- 새 `cloud/engine_state.js`: 실행 서버와 상태를 주고받는 전용 훅.
- alley8/donut/pico 서버에는 클라우드 전용 상태 훅과 포트 설정을 추가했다. 로컬 단독 실행에서는 cloud 모듈을 불러오지 않는다.
- edu-runner-3d에는 중앙 교사 신원 연결, 중앙 계정 사용 시 자체 가입/로그인 차단, 교사/학생 소켓 역할 확인, SQLite VACUUM INTO 일관 스냅샷과 방/플레이어 복구를 추가했다.
- 공통 서명 신원 헬퍼를 export했다.
- `cloud/game_service.py`에서 참여자 전체를 덮어쓰던 join/sync/leave를 본인 필드만 갱신하도록 바꿨다. **이는 실물 35명 동시 접속 시험 완료를 뜻하지 않는다.**
- `/api/games/{id}/engine-ticket` 연결. 아직 UI와 운영 이미지가 연결되지 않았으므로 실제 사이트에서는 사용할 수 없다.

## 확인한 시험

- 학습 확장 단위 시험: 16/16 통과.
- 백업 단위 시험: 28/28 통과.
- `node --test tests/test_cloud_games_runtime.js`: 2/2 통과. 실제 alley8/donut/pico/edu-runner-3d 자식 서버를 띄워 익명 차단, 교사/학생 HTTP 입장, 세 게임의 교사 페이지 학생 차단, 입장 교환, 상태 저장·서버 재시작 복구를 검사했다. Runner SQLite 스냅샷과 donut 방 제목 보존도 검사했다. 이 시험의 중앙 인증/Storage는 합성 대역이며 실제 Firebase 통합과 WebSocket 게임 진행 전체를 증명하지 않는다.
- Python 구문 검사: 당시 cloud 및 주요 통합 테스트 22개 파일 통과.
- 최종 전체 로컬 Firebase 통합 회귀 시험은 **실패로 종료**했다. 교육과정 11개, 평가·평가 자료·게임/투표·최초 설정의 기존 회귀 묶음과 새 학습 16개·백업 단위 28개를 통과한 뒤 백업 에뮬레이터 3개 중 1개에서 실패했다. `test_full_backup_preview_and_rehearsal`의 실제 백업/검증/격리 복구와 `test_foreign_target_rejected`는 통과했다. `test_policy_defaults_then_full_configuration`의 118행에서 schedulable 기본 false 기대가 true였다. 클래스 단위 공통 계정/정책을 앞선 전체 백업 시험에서 설정한 상태를 다음 초기값 시험이 공유하기 때문이다. `setUp`에서 해당 합성 계정의 backupPolicies 문서만 초기화하거나 시험별 계정/범위를 분리하고 재시험해야 한다. 기대값을 true로 바꾸어 통과시키면 안 된다.
- 해당 실패로 실행기가 중단되어 새 `test_firebase_completion.py`의 3개 실제 API/입장권 통합 시험은 **아직 실행되지 않았다**. 최초 두 실행은 기존 미구현 기대값과 테스트 import 누락으로 교육과정 시험에서 멈췄고 수정 후 최종 실행에서는 해당 묶음이 통과했다. 보안 차단 검사는 유지·추가했다. 최종 실행 종료와 에뮬레이터 종료를 확인했으며 현재 백그라운드 시험이나 보조 작업자는 남아 있지 않다.

## 이어서 작업할 프롬프트

현재 폴더의 코드와 이 문서를 먼저 읽고, 진행 중이거나 마지막에 기록된 테스트 결과부터 확인하라. 사용자 요청은 남은 기능 전체 완성 후 검증·배포·GitHub 업로드다. 두 외부 결과 문서의 완료 주장만 믿지 말고 실제 코드와 검증 결과를 기준으로 한다.

1. **즉시 다음 작업: 실패한 통합 시험부터 수정.** 위 백업 시험의 합성 정책 상태 공유를 시험별로 격리한 다음 `python -B scripts/firebase_local.py test`를 실행하되 실서비스가 아닌 demo-think-grow 에뮬레이터만 사용하라. `tests/test_firebase_completion.py`의 새 학습/백업 API 및 게임 입장권·재사용 차단·실행 fence·소속 철회 검사가 실제로 실행되고 생략되지 않았는지 확인하라. 백업의 새 read_time SDK 변환 코드와 격리 복구는 정상 경로가 통과했으나 동시 변경/실패 경로의 추가 시험이 필요하다. 실패를 숨기거나 성공 응답 대역으로 바꾸지 말라.
2. 음성 피드백의 직접 미디어 다운로드 경로를 공개 상태와 답안 버전에 묶고, 학급·교과 권한과 동의 철회/학생 본인/다른 학급에 대한 음성·동료 평가 부정 시험을 추가하라. 공통 피드백 동시 요청, 교사 권한 철회, 학습 패키지 검증·초안/배포 계약을 실제 평가 모델로 검증하라. 수업 open/close 동시성과 소유 학급 권한도 검토하라.
3. 백업에서 실제 소스 컬렉션 목록의 누락을 조사하고 게임 체크포인트 Storage 객체의 generation/hash/bytes까지 복제·검증·격리 복구하도록 구현하라. 엔진 상태 미지원 차단을 먼저 제거하지 말라. 동시 변경 시 동일 시점 스냅샷, 타 교사/기존 문서 비덮어쓰기, 실패 정리 후 잔여 표시와 재개를 시험하라. Auth/SecretManager 운영 복구의 별도 절차와 한계를 명시하라.
4. 게임 QR은 직접 Cloud Run 게임 페이지로 미인증 학생을 보내지 말고 Hosting의 중앙 로그인/학급/방 참여를 거쳐 입장권을 POST하게 연결하라. 교사 게임 관제 페이지와 학생 입장 버튼을 연결하고 현재 중복된 중앙 방 코드/엔진 방 코드 흐름을 정리하라. 실제 WebSocket/Socket.IO/SSE, 연결 철회, 재접속, 게임 진행·정답/점수 판정, 클래스 전환·배포 겹침을 검증하라. Pico 스튜디오 지도 등 파일 저장 데이터 누락 여부, alley 학생 연결 종료 시 상태 삭제, donut의 클라이언트 학생 ID 신뢰를 검토·수정하라. 외부 임의 실행 파일/ZIP 런타임은 허용하지 말라.
5. 최초 설정에서 개인별 백업 정책과 학교 확인을 실제 API로 저장하고 검증하라. `cloud/site/cloud-ui-scope.js`와 `scripts/firebase_prepare.py`가 숨긴 기능은 실제 기능/검증이 갖춰진 것만 복구하라. `/api/status` 등 수업 운영 UI의 로컬 전용 가정과 여유 공간 null 처리를 정리하라.
6. Dockerfile/.dockerignore/배포 소스 allowlist에 검증된 Node 런타임, 게임 의존성/원본/학생 정적 파일/공통 보안/새 cloud 모듈을 정확히 포함하라. 자격증명·실제 DB·node_modules 전체·첨부파일을 실수로 공개하지 말라. 현재 이미지의 Python 전용 CMD는 아직 바꾸지 않았다. 학교 정책 미정 상태에서 Bucket Lock/유료 AI/자동 삭제를 임의 실행하지 말라.
7. 모든 기능 검증 후 Firebase 대상 프로젝트 `schoolclassscorecheck`의 최소 권한 Scheduler OIDC/게임 실행 origin과 실제 배포를 진행하라. 기존 pilot의 버전·회귀·롤백을 보존하고 https://schoolclassscorecheck.web.app 의 실제 API/브라우저 흐름을 확인하라. 비용 한도가 실제 사용 상한은 아니라는 기존 안내를 유지하라.
8. 최종 보고서/사용설명/기능 범위를 갱신한 뒤 보안 점검한 변경을 GitHub에 올려라. 원격은 `https://github.com/oswprogram10-tech/school-class-allinone-platform`. 기존 git credential helper가 sandbox에서 실패했으므로 네트워크/쓰기 권한과 안전한 인증 경로를 확인하라. 키·토큰을 출력하지 말라. PR을 만들면 앱에 attach하라. 운영 시험 미완료를 완료라고 쓰지 말라.

오래 걸리는 작업 전에 사용량을 다시 확인하고, 5시간 잔여 10% 기준에 도달하면 현재 작업을 안전하게 마무리하고 이 문서에 실제 결과와 다음 작업을 갱신하라.
