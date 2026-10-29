# 직접 이관 v3 구현·검증 결과

날짜: 2026-10-29

작업 위치: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`

브랜치: `codex/integrate-remote-main-20261019`

판정: **로컬 구현 및 합성 검증 완료. 운영 배포·실제 자료 이관·GitHub push는 수행하지 않음.**

## 결과

- 로컬 교사 계정에서 명시적으로 실행하는 직접 전송 마법사를 추가했다. 읽기 스냅샷, 온라인 승인 코드 비교, 메모리 내 단기 전송 자격, 분할 업로드, 기존/새 학급·학생 연결, 미리보기, 확정, 재개, 취소, 결과 확인과 임시본 정리를 연결했다.
- 답안·판본·채점·피드백·첨부는 일반 온라인 평가 구조로 복원한다. 당시 배포본과 현재 문제은행을 분리하고, 동일 시각의 채점 순서를 원본 순서로 보존한다. 원본 시각과 이관 시각, 검증되지 않은 로컬 출처를 구분한다.
- 학생 열람은 과제별 교사 검토 후 허용한다. 점수·피드백 공개와 보호자 공유는 각각 기존 절차를 유지한다. 미검토 자료의 직접 열람·첨부·포트폴리오·성장 화면·학급 작품 전시·보호자 공유 우회를 차단했다.
- 단계별 처리 커서와 임대, 원본 해시·대상 ID 대응표를 서버에 저장한다. 전송 임시본 정리 후에도 대응표와 실제 복원 자료는 보존한다.
- 기존 v1·v2 파일 가져오기를 유지하고, 기존 EduWorld·B21·B22·푸시/이메일 변경을 초기화하지 않았다. 다른 게임 실행·완전 오프라인·외부 연동·결제 구현은 진행하지 않았다.

자료별 변환표, API 계약, 사용 순서, 상태 및 정리 정책은 `docs/local-online-direct-migration-v3.md`에 기록했다.

## 실행한 검증

| 명령 | 결과 | 실행 범위 |
|---|---|---|
| `python -B scripts/test_direct_migration_local.py` | **14/14 통과**, 최종 실행 26.235초 | 별도 `demo-think-grow-migration` Auth/Firestore/Storage + 합성 SQLite + 실제 루프백 HTTP 전송 + 로컬 HTTP 어댑터 |
| `node --test tests/test_direct_migration_ui.js` | **3/3 통과** | 통제 DOM/VM에서 동의·매핑·확정·교사 역할·승인 코드·비밀값 비노출 |
| `python -B -m unittest discover -s tests -p test_migration_bundle.py -v` | **7/7 통과** | 기존 v1·v2 파일 이관·격리 게임 제출·보관 기록·중복 방지 |
| `python -B -m unittest discover -s tests -p test_game_migration_phase5.py -v` | **12/12 통과** | 기존 게임 레지스트리·게이트웨이·역할·학급 분리 회귀 |
| `python -B -m unittest discover -s tests -p test_essay_workflow.py -v` | **19/19 통과** | 기존 SQLite 평가·HTTP 인증·채점·판본·CSV·동시 제출 회귀 |
| `node --test tests/test_essay_browser.js tests/test_firebase_cloud_ui.js` | **33/33 통과** | 기존 교사·학생 UI와 온라인 UI 통제 DOM 회귀 |

합계: 테스트 러너 기준 **88개 통과**. 단순 합성 기대값 대조만으로 판정하지 않고, 실제 로컬 HTTP 요청과 별도 Firebase 에뮬레이터 저장·조회·Storage 다운로드를 실행했다. 전체 앱 시험이나 실사용 학교 검증을 의미하지 않는다.

추가 검사: 관련 Python 소스 13개 AST 구문 확인, JavaScript 3개 구문 확인, Firestore 인덱스 JSON 파싱, `git diff --check` 통과. 기존 파일의 LF→CRLF 경고와 Firestore 위치 인자 사용 경고가 있었으나 시험 실패는 없었다.

### 신규 합성 시험에서 확인한 시나리오

1. 원본 SQLite 파일 해시가 스냅샷 전후 동일하고, 다른 교사의 학급 내보내기는 거부된다.
2. 로컬 앱을 다시 구성해도 스냅샷은 읽을 수 있고 전송 자격은 디스크에 남지 않는다.
3. 새 학급·학생 생성 및 기존 학생 연결, 미리보기 변경 후 이전 확인값 거부.
4. 일회용 승인 교환·재사용 거부·만료 토큰 거부·잘못된 소유자 거부.
5. 실제 브리지→HTTP API→Firestore/Storage 전송, 위조 Origin 거부, 일반 API에서 이관 토큰 사용 거부.
6. 전송 중복 항목은 유지하고 내용 변경은 거부한다. 누락된 원본·첨부는 미리보기에서 차단한다.
7. 1MiB 경계의 첨부 청크 중단·복귀, 잘못된 짧은 청크와 변조 파일 차단.
8. 답안·판본·채점·피드백·첨부·음성을 기존 제출 현황·이력·다운로드 API에서 조회한다.
9. 작업 처리기는 전체 원본을 다시 읽는 `data()` 호출 없이 개별·관련 항목 조회로 진행한다.
10. 미검토 학생 직접 열람·포트폴리오·성장 화면·전시·보호자 공유를 차단한다. 승인된 합성 보호자 연결에서도 별도 공유 전에는 보고서가 생기지 않는다.
11. 검토한 과제의 학생 읽기, 기존 결과 공개, 보호자에게 교사가 선택한 작품 공유를 확인한다. 과거 답안에 새 제출은 거부한다.
12. 동일 시각에 수정한 채점의 순서와, 수정된 현재 문제은행과 다른 과거 배포본을 보존한다.
13. 반복 확정·유효한 작업 임대의 중복 처리 거부·임대 만료 후 재개·취소 후 처리 거부.
14. 온라인 전송 임시본 정리 후 실제 첨부·결과·대응표 유지, 로컬 임시본 삭제 후 로컬 원본 유지.
15. 로컬 HTTP 어댑터에서 실제 교사 쿠키만 허용하고 학생 쿠키·원격 주소·다른 Origin은 거부한다.

위 항목은 여러 테스트 안의 세부 단언을 묶어 설명한 것이며 테스트 러너의 개수를 추가로 부풀려 계산하지 않았다. 보호자 계정·승인 연결은 에뮬레이터에서 합성 fixture로 준비했으며 보호자 가입 UI 전 과정을 재검증한 것은 아니다.

## 환경과 실패 처리

- 처음에는 기본 에뮬레이터 포트가 이미 사용 중이었다. 기존 프로세스를 중지하지 않고 테스트 전용 프로젝트·포트로 분리했다.
- 제한된 실행 환경에서 에뮬레이터 소켓 시작이 시간 초과되어, 허용된 별도 데모 시험을 실행할 수 있는 권한으로 다시 실행했다. 이후 최종 시험은 정상 종료했고 시험 전용 에뮬레이터만 종료했다.
- 개발 중 발견한 로컬 SQLite 정수형 불리언·로컬 문항 ID 혼입·로컬 HTTP 어댑터 삽입 위치·시험 fixture의 중복 접속 정보 설정을 수정했다. 위 표는 수정 후 실제 통과 결과다.
- 실제 운영 Firebase 프로젝트, 실제 학생/교사 기록, 실제 이메일·푸시 발송, 결제, 외부 자원 생성은 사용하지 않았다.

## 변경 파일

신규 핵심 구현:

- `cloud/direct_migration.py`
- `cloud/direct_migration_routes.py`
- `서버/direct_migration.py`
- `학생용_프로그램/direct-migration-ui.js`
- `cloud/site/migration-connect.html`
- `cloud/site/migration-connect.js`

기존 연결·권한·변환·빌드 관련 수정:

- `cloud/api_server.py`, `cloud/service_container.py`
- `cloud/classroom_data.py`, `cloud/assessment_data.py`
- `cloud/evaluation_media.py`, `cloud/evaluation_growth.py`, `cloud/growth_timeline.py`, `cloud/class_showcase.py`
- `cloud/firestore.indexes.json`, `scripts/firebase_deploy.py`
- `서버/essay_api.py`, `서버/essay_service.py`, `학생용_프로그램/essay.js`

시험·문서:

- `tests/test_direct_migration.py`, `tests/test_direct_migration_ui.js`
- `scripts/test_direct_migration_local.py`
- `docs/local-online-direct-migration-v3.md`, `docs/local-online-migration-v2.md`, `README.md`

공유 파일의 작업 트리 차이에는 이전 B23 등의 변경도 포함된다. 이번 작업에서 기존 변경을 커밋·되돌리기·초기화하지 않았다.

## 제한과 남은 출시 작업

- 운영판에 이 코드를 배포하지 않았다. 실제 사용하려면 로컬 앱·백엔드·Hosting과 신규 복합 인덱스/TTL을 함께 반영해야 한다.
- 실제 학교 기기·실제 자료·운영 계정·인터넷 전송·실제 브라우저 육안 검사·최대 규모 자료의 성능 시험은 하지 않았다. 이번 UI 시험은 통제 DOM/VM 시험이다.
- 실물 PC의 강제 전원 종료 시험은 하지 않았다. 저장 상태·새 브리지 구성·새 전송 자격·만료 임대 재개로 복구 계약을 검증했다.
- 게임·탐구·투표·정책·감사 자료는 허용된 유형의 조회용 보존이다. 기존 설치형 게임 패키지의 v2 격리 제출은 유지하지만, v3 직접 전송이 게임 설치나 실행까지 완료하지는 않는다.
- 취소 시 새로 만들어진 업무 자료는 교사 전용 초안 등으로 보존한다. 수정·사용·참조 가능성이 있는 자료를 추정하여 자동 삭제하지 않는다.
- 자동·양방향 동기화는 없다. 같은 원본·대상에 내용이 달라진 새 작업은 덮어쓰기 대신 충돌로 처리한다.
- 인덱스·TTL 및 보존 정책의 실제 운영 반영, 운영 비용·대량 처리 성능·현장 검증은 별도 출시 단계다.
