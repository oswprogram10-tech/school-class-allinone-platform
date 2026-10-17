# 온라인 전환 잔여 작업 — 병렬 구현 공통 계약

작성일: 2026-10-17. 사용자는 남은 기능 구현과 검증 후 GitHub 업로드를 승인했다. 외부 도구에는 아래의 한정된 구현만 맡기며, 실제 배포·Git 작업·자료 변경은 Codex가 통합 검토 후 수행한다.

## 저장소와 실행 위치

```text
C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01
```

Git 기준 HEAD는 `4e5abdb4c83301b80ba70d26d9f30110d580af5a`다. 현재 미커밋 변경과 untracked 파일이 많으며 사용자의 기존 작업이므로 초기화·이동·삭제하지 않는다. 현재 작업 트리의 실제 파일이 구현 기준이다. 다른 폴더에 새 저장소를 만들거나 Git HEAD만 복사하면 클라우드 작업이 누락된다.

운영 프로젝트 ID는 `schoolclassscorecheck`, 표시 이름은 `thinkgrowing`, 실제 주소는 https://schoolclassscorecheck.web.app 이다. 이 정보는 **배포 허가나 운영 시험 대상 지정이 아니다**. 외부 도구는 운영 서비스·계정·자료를 조회/수정하지 않는다. 설정·토큰·키를 출력하거나 복사하지 않는다.

## 파일 소유권 — 같은 파일 동시 수정 금지

| 담당 | 직접 수정/생성 가능 | 다른 담당에게 제안만 할 것 |
|---|---|---|
| Antigravity | `cloud/learning_extensions.py`, 필요시 새 `cloud/learning_extensions_*.py`, `tests/test_firebase_learning_extensions*.py`, `docs/firebase-completion/ANTIGRAVITY_RESULT.md` | 공통 API·기존 서비스·UI·의존성·배포/테스트 실행기에 필요한 연결 |
| 오픈코어 | `cloud/backup_service.py`, 필요시 새 `cloud/backup_*.py`, `scripts/firebase_backup.py`, `tests/test_firebase_backup*.py`, `docs/firebase-completion/OPENCORE_RESULT.md` | 공통 API·교사 최초 설정 UI·IAM·실제 Scheduler/Storage/DB 자원 연결 |
| Codex | 위 두 담당 전용 파일을 제외한 API 통합·기존 서비스 수정·게임 실행 서버·공통 UI·빌드·테스트 실행기·문서·GitHub·실제 배포 | 검토 때 두 담당 전용 파일도 조정 가능 |

파일 수정 범위를 넓혀야 하면 결과 문서에 제안 패치를 적고 멈춘다. 다른 담당 파일을 대신 수정하지 않는다. 분리할 수 없는 문제가 있으면 해당 항목만 미완료로 보고하고 독립 작업을 진행한다.

## 공통 보안·데이터 규칙

- 모든 변경은 기존 로컬 SQLite 및 기능을 보존하는 추가 구현이다. 클라우드 영속 데이터는 Firestore/비공개 Storage를 이용한다. SQLite 임시 복제본을 클라우드의 원장으로 삼지 않는다.
- actor는 서버에서 검증한 `{'id': ..., 'role': 'teacher'|'student', ...}`다. payload의 사용자·소유자·역할을 신뢰하지 않는다.
- 기존 `IdentityService.authorize_teacher_class()` / `authorize_student_class()` 및 평가 서비스의 과제 권한 검사를 재사용한다. 교과별 권한, 즉시 철회, 학급 소유자의 학교 확인 철회, 학생 본인 범위를 보존한다.
- 다중 문서 변경+감사 기록은 원자 트랜잭션/배치로 처리한다. 외부 업로드와 Firestore 커밋은 저널/멱등성/사전 읽기 검증으로 부분 실패를 드러낸다. 원자성 없는 작업을 원자적이라고 쓰지 않는다.
- 개인정보·답안·비밀번호·쿠키·AI 키·복구 코드·서명 토큰을 로그나 결과 문서에 넣지 않는다. 예외를 삼키거나 빈 성공/가짜 결과를 반환하지 않는다.
- 기존 학교 확인·외부 AI 동의·보존 삭제 안전 장치를 완화하지 않는다. 전역 Bucket Lock과 임의 보유 기간을 설정하지 않는다.
- 설치/신규 의존성이 필요하면 먼저 결과 문서에 제안한다. 유료 AI 호출·클라우드 자원 생성·업로드·배포·커밋·브랜치·PR·push·운영 전체 초기화는 외부 담당 작업에서 금지한다.

## 서비스 인터페이스

### Antigravity

```python
# cloud/learning_extensions.py
READ_ACTIONS: frozenset[str]
WRITE_ACTIONS: frozenset[str]
COLLECTIONS: tuple[str, ...]  # 새로 만든 영속 컬렉션 이름과 계약은 결과 문서에도 기록

class LearningExtensionsService:
    def __init__(self, identity, assessment, materials, curriculum, classroom): ...
    def read(self, actor, action, query): ...
    def write(self, actor, action, payload): ...
```

`query`는 `parse_qs()` 결과인 `dict[str, list[str]]`다. 반환값은 JSON 직렬화 가능한 dict/list이며 오류는 `cloud.identity.IdentityError`로 전달한다. 바이너리는 기존 평가 자료 API/Storage 접근 검사를 이용하고, 별도 반환 계약이 꼭 필요하면 결과에 정확히 제안한다. 생성자에서 외부 연결이나 쓰기를 실행하지 않는다.

### 오픈코어

```python
# cloud/backup_service.py
class BackupService:
    def __init__(self, identity, materials): ...
    def get_policy(self, actor): ...
    def save_policy(self, actor, payload): ...
    def list_backups(self, actor): ...
    def create_backup(self, actor, payload): ...
    def restore_preview(self, actor, payload): ...
    def rehearse_restore(self, actor, payload): ...
    def run_due(self, *, deadline_seconds=40): ...  # 교사 클라이언트에서 직접 호출 불가

def verify_scheduler_request(authorization, expected_audience, expected_email): ...
```

API 이름은 Codex가 연결한다. 선택한 컬렉션·저장 객체·IAM·환경변수·상태 전이·청크/재개 계약을 결과 문서에 명시한다. 운영자 전용 복구 CLI와 사용자용 API의 권한을 분리한다. 영구 삭제/실운영 덮어쓰기를 사용자 API로 제공하지 않는다.

## 테스트와 동시 실행

- 기본 단위 테스트는 실제 네트워크 없이 실행 가능해야 한다. 통합 테스트는 `demo-think-grow` 전용임을 검증하고 환경이 없으면 명확한 skip으로 표시한다.
- 두 도구가 각각 `scripts/firebase_local.py test/start` 또는 같은 포트의 Emulator를 동시에 실행하지 않는다. 공통 Emulator 전체 검사는 Codex가 순서대로 수행한다.
- 각 담당은 **자신이 추가한 오프라인 테스트**를 실행한다. Emulator를 못 돌렸으면 결과에 `미실행`이라고 적고 통과로 세지 않는다.
- 학교 실제 승인, 35명 실물 기기 시험, 학교망 성능, 유료 AI 품질을 합성 검사로 대신 완료했다고 표시하지 않는다.
- 자신이 만든 fixture의 정확한 ID만 정리하고 부재를 확인한다. 운영 프로젝트 사용 및 전체 wipe를 금지한다.

## 최종 인계 형식

각 결과 문서에는 수정 파일, 구현 항목별 실제 계약, 테스트 명령/개수/실패/skip, 미실행 검사, 기존 코드에 필요한 연결 패치, 새 컬렉션/인덱스, 실패·충돌·재시도 처리, 남은 문제를 기록한다. 문서만 작성하거나 TODO/임시 성공 반환으로 완료 처리하지 않는다.

Codex는 결과를 검토하고 공통 API 및 UI를 연결한 뒤 로컬 전체 회귀·브라우저·게임 다인 연결·백업 복구 시험을 수행한다. 통합 검증이 끝나기 전에는 완전 전환 완료 선언이나 최종 GitHub 업로드/배포를 하지 않는다.
