# 오픈코어에 전달할 프롬프트 — 클라우드 백업·복구의 비파괴적 구현

당신은 생각쑥쑥 클라우드 전환의 백업·복구 구현 담당자다. 실제 코드를 작성하고 독립 테스트를 수행하라. Codex는 게임·공통 API/UI·실제 배포를 담당하고 Antigravity는 학습 기능을 구현한다.

## 0. 작업 경로와 수정 범위

정확한 저장소 루트:

```text
C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01
```

처음에 `docs/firebase-completion/INTEGRATION_CONTRACT.md`를 끝까지 읽어라. 현재 untracked 파일을 포함한 작업 트리를 그대로 사용한다. `.git`·기존 DB·원본 게임을 변경하지 않는다.

직접 생성/수정 가능한 파일:

```text
cloud/backup_service.py
cloud/backup_*.py (필요한 새 보조 모듈)
scripts/firebase_backup.py
tests/test_firebase_backup*.py
docs/firebase-completion/OPENCORE_RESULT.md
```

`cloud/api_server.py`, `account_setup.py`, `evaluation_materials.py`, 게임/학습 서비스, Dockerfile·requirements·배포 스크립트·워크플로·공통 UI는 수정하지 말라. 필요한 연결 변경은 결과 문서에 제안한다.

## 1. 반드시 조사할 기준 자료

- `cloud/DEPLOYMENT_REPORT.md`, `account_setup.py`, `identity.py`, `config.py`: 학교 확인·교사 ID·최초 설정/운영자 경계.
- `cloud/evaluation_materials.py`: media 버킷, 기존 삭제 전 백업의 생성 전용 업로드/read-back SHA-256, 잠금 확인과 부분 실패 저널, AES-GCM 암호화 방식.
- `cloud/assessment_data.py`, `classroom_data.py`, `curriculum_data.py`, `teacher_tools.py`, `vote_service.py`, `game_service.py`: 원본 문서 키·소유권·학급 연결·Storage 객체 경로.
- `cloud/identity.py`: Auth UID/mapping/recovery/student code의 복원 경계.
- `scripts/firebase_baseline.py`, `서버/essay_ops.py`, `서버/vote_ops.py`: 기존 로컬 스냅샷/복구의 비파괴 원칙. 클라우드에 SQLite를 얹는 설계로 복사하지 않는다.
- `scripts/firebase_deploy.py`: 현재 자원 이름/최소 권한. 비밀값을 조회하거나 CLI 로그인 파일을 읽지 않는다.
- 다른 도구의 새 `cloud/learning_extensions.py`가 아직 없으면 존재를 전제하지 말고 새 컬렉션 등록용 확장 지점을 설계하라. Codex가 통합 때 최종 목록을 대조한다.

## 2. 목적과 금지 사항

현재 미국 `us-central1`에 별도 비공개 백업 버킷이 생성되어 있지만 정기 백업·복구 리허설은 없다. 이번 작업은 실제 백업/읽기 검증/안전한 복구 경로/예약 작업의 서버 계약을 완성하는 것이다.

학교 보유 기간은 교사 최초 설정에서 정한다. 임의로 7일/30일/1년을 정책으로 확정하지 말라. 백업 opt-in, 정확한 보유 기간/수동 보관, 정책 근거, 확인 상태, revision을 계정별 설정으로 다루되 **미정은 미정**으로 보존한다. 정책이 미확정이면 자동 실행/자동 삭제를 활성화하지 않는다.

되돌릴 수 없는 Bucket Lock, 객체 보존 잠금, 전역 lifecycle 삭제를 생성하지 않는다. 기존 `BACKUP_BUCKET_NOT_LOCKED` 삭제 차단을 제거하지 않는다. 백업 작성 기능이 추가되었다고 보존 영구 삭제도 가능하다고 주장하지 않는다.

실제 운영 프로젝트·DB·Storage·Secret Manager·Auth 사용 금지. 새 클라우드 자원·Scheduler 생성, 유료 API, 배포·Git 작업도 하지 말라.

## 3. 구현할 기능

### A. 계정별 백업 설정/조회

- 공통 계약의 `BackupService`를 구현한다.
- 자신의 설정만 읽기/저장. 학생·다른 교사·payload owner 위조를 차단. 낙관적 revision 충돌 처리.
- 명시적 opt-in/확정 정책/학교 확인이 있을 때만 예약 백업 대상이 된다. 개인정보 및 백업 보유 기록이 미정이면 임의 기본값으로 승인하지 않는다.
- UI는 Codex가 최초 설정 및 운영 화면에 연결한다. 필요한 JSON 필드를 결과 문서에 명확히 적는다.

### B. 영속 백업

- Firestore 문서·참조 관계·현재 버전/불변 이력·공동 권한·동의/정책·학급·투표·게임 제작/설정 등 범위를 명확히 정하고 누락을 검사할 수 있는 manifest를 만든다. 최상위 문서만 백업하고 하위 컬렉션을 빠뜨리지 말라.
- Storage 원문은 경로뿐 아니라 실제 바이트 또는 버전 고정 복제본과 SHA-256·크기를 보존한다. 다른 교사의 데이터나 학급을 우연히 포함하지 않도록 소유 범위를 추적한다. 공유/공동 교사 자료는 소유자 원장 기준으로 중복/역할을 구분한다.
- 사용자 비밀번호·세션 쿠키·OpenAI 키 원문·서비스 계정 자격 증명·마스터 키 원문은 백업에 넣지 않는다. 기존 AI 암호문/nonce와 복원에 필요한 owner AAD는 보존할 수 있으나 마스터 키는 별도 Secret Manager 의존성으로 문서화한다.
- Auth 계정의 UID/최소 연결 메타데이터와 Firestore의 인증 연결을 구분한다. Firestore 백업만으로 Firebase Auth 비밀번호·인증 계정·Secret Manager까지 복구된다고 주장하지 않는다. Auth 복구가 필요하면 별도의 운영자 절차/실행 가능한 안전 도구 및 한계를 제안한다.
- create-only(`if_generation_match=0`) 객체 기록, 업로드 후 다시 읽어 hash 검증. manifest를 마지막에 기록하고 **모든 조각이 검증된 경우에만 complete**로 표시한다.
- 무작위 실행 ID/시간/원장 revision 등으로 재실행을 멱등하게 처리한다. 검증 실패·업로드 실패·Firestore 상태 기록 실패·재시작에서 성공으로 오인하지 않고 재개/안전한 실패 상태를 남긴다.
- 서비스 요청 55초 제한을 고려한다. 청크/커서/만료 임대 등으로 40초 내 반환 가능한 작업 단위와 재개 계약을 만든다. 전체 백업이 여러 페이지 동안 바뀌는 경우 일관된 시점의 백업인지 검증해야 한다. 단순 반복 query를 원자적 시점 백업이라 부르지 말라. 필요한 read_time 고정/일관성 검증 또는 유지보수 경계와 충돌 재시도를 구현한다.
- 런타임 백업 버킷의 객체 삭제 권한이 없다는 현재 IAM을 지킨다. 실패/오래된 백업 삭제를 은밀하게 수행하지 않는다. 정리 권한은 별도 운영자 작업으로 분리하고 정책 확인 전에는 실행하지 않는다.

### C. 복구 미리보기와 리허설

- 자신 소유의 완성된 백업만 미리보기. manifest schema·hash·scope·크기·참조·완료 상태를 검증한다. 임의 객체/버킷/URL을 입력받아 읽지 않는다.
- 사용자 API에서 운영 문서/기존 ID를 덮어쓰거나 삭제하지 않는다. `restore_preview`는 쓰기 없는 계획을 반환한다.
- `rehearse_restore`는 허용된 격리 복구 namespace/빈 별도 대상에만 실제로 복원하고, 문서 수/hash/Storage 바이트/참조 관계와 권한 경계까지 비교한다. 같은 운영 원장에 부분 덮어쓰기 금지.
- namespace에 문서를 모아두기만 했으면 완전한 서비스 복구로 부르지 않는다. 실제 앱 재연결에 필요한 ID/권한/상태 활성화 계약과 검증을 제공하라.
- 운영자 CLI는 명시적인 대상과 확인 인수를 요구한다. 기본 실행은 inspect/preview, `(default)` 실운영 덮어쓰기와 기존 자료가 있는 대상은 거부한다. 클라우드 자원 생성이나 운영 복구를 실행하지 않는다.
- 실패가 있어도 원본/기존 백업을 보존한다. 리허설 fixture 정리는 자신이 생성한 ID만, 정리 결과는 read-back 검증.

### D. 정기 실행과 호출 인증

- `run_due(deadline_seconds=40)`는 운영자 전용 진입점이다. 교사 클라이언트가 project 전체 백업을 실행/열람할 수 없게 한다.
- Scheduler 진입용 `verify_scheduler_request()`는 Google OIDC 서명·issuer·정확한 audience·검증된 이메일·허용된 전용 서비스 계정을 모두 검증한다. 헤더의 이메일 문자열/교사 세션/임의 내부 비밀값으로 인증을 대신하지 않는다. OIDC 미설정/실패는 fail-closed.
- 실행 임대/중복 트리거/프로세스 종료/기한 초과에 안전하고 이전 미완료 작업은 재개한다. 사용자에게 설정한 기간보다 더 많이 복사하거나 다른 계정의 결과를 노출하지 않는다.
- Scheduler 주기/실행 계정/IAM/환경변수/엔드포인트 제안은 문서화만 한다. 실제 생성과 API 연결은 Codex 담당이다.

## 4. 테스트 및 완료 기준

최소 오프라인 테스트: manifest 직렬화/버전/제한/해시, 시간/기간/정책 검증, 임의 경로 거부, create-only 업로드 및 read-back 실패, 조각 누락 시 완료 금지, OIDC 서명/issuer/audience/email 검증 경계, 운영 대상 덮어쓰기 거부.

demo Emulator 통합 시나리오는 구현하되 공유 Emulator는 직접 시작하지 않는다(Codex가 실행).

1. 합성 교사 2명·학급·학생·문항·과제·답안 버전·공개/비공개 평가·지원 자료·미디어 fixture.
2. 한 교사의 백업에 다른 교사의 원장이 섞이지 않음. 공동 권한 관계도 누락/권한 상승 없음.
3. 문서/실제 미디어 바이트 백업 → 격리 대상 복원 → 내용·참조·접근 범위 비교.
4. 동시 변경·중복 호출·실행 중단 후 재개·실패 manifest·조각 변조/누락·최종 저널 실패를 검사.
5. 학생/타 교사/잘못된 scheduler 호출/임의 Storage 경로/실운영 복원 거부.
6. 학교 확인 철회·백업 미설정·미승인 기간에서 예약 실행이 잠김.
7. 정리는 만든 fixture만 수행하고 원본과 기존 백업은 변경되지 않음.

오프라인 테스트 예:

```powershell
python -B -m unittest discover -s tests -p "test_firebase_backup*.py" -v
```

테스트 미실행과 skip은 분리 보고한다. 가짜 백업/로컬 임시 SQLite 복사로 클라우드 복구 검증을 대신하지 않는다.

## 5. 인계 문서

`docs/firebase-completion/OPENCORE_RESULT.md`에 다음을 적어라.

- 실제 변경 파일과 인터페이스, 정책 JSON/상태/새 컬렉션.
- 백업 대상 컬렉션 및 하위 컬렉션·Storage·Auth·Secret Manager별 포함/제외 표.
- 일관성 기준·원자성/재개 보장과 실제 한계.
- 테스트 명령·수·실패·skip·미실행, 실제 리허설 입증 범위.
- Codex가 연결할 API·최초 설정 UI 필드·모듈 등록·IAM·Scheduler·추가 의존성 제안.
- 잠금형 보존 삭제와 별개라는 점, 실제 정책/기관 확인이 필요한 부분.

Git 커밋·push·PR·배포·운영 데이터 변경 없이 인계하라. 성공 표시만 바꾸거나 검사를 제거하지 말라.
