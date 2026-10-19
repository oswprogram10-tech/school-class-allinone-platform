# 생각쑥쑥 3.1 · Stable 1.0 — 4B 공통 문항 게임 구현 결과

- **작성일**: 2026-10-19
- **작업 범위**: 기존 문제은행의 문항으로 운영하는 공통 문항 퀴즈와 학급 공동 목표 게임
- **판정**: 배포 보류. 2026-10-19 후속 검증에서 온라인 문항 게임의 학급 전환 잠금 결함을 재현했다. 최신 시험 결과와 접근 권한 확인은 `04b-deployment-readiness-review.md`를 우선한다. 아래 최초 검증의 네트워크 제한은 후속 검증에서 해소되었다.
- **제품 버전**: `version.json`의 공식 버전·Stable 1.0 표시를 변경하지 않음.

## 1. 구현 요약

기존 문제은행에서 교사가 문항을 골라 **불변 문항 세트**로 저장하고, 다음 두 수업 모드에서 같은 문항을 재사용할 수 있도록 구현했다.

1. **공통 문항 퀴즈 (`question-quiz`)**: 학생별 풀이와 점수를 제공하며 교사는 진행 중인 방을 종료할 수 있다.
2. **학급 공동 목표 (`class-goal`)**: 학생의 정답 기여를 학급 공동 목표에 누적한다. 같은 학생·문항의 반복 기여는 한 번만 인정한다.

자동 채점 문항은 진위형, 선다형, 연결형, 배열형, 단답형, 괄호형의 6종이다. 서술형은 자동 채점 세트에 포함하지 않으며 기존 서술형 평가 흐름과 분리했다. 점수와 게임 결과는 공식 성적이나 기존 학급 경제·게임 재화에 반영하지 않는다.

## 2. 데이터 경로와 보존

| 실행 경로 | 저장 위치 | 변경 방식 |
|---|---|---|
| 교사 PC·학교망 | 기존 SQLite DB에 `game_content_sets`, `game_content_sessions`, `game_content_participants`, `game_content_progress`, `game_content_attempts` 테이블을 추가 | `CREATE TABLE IF NOT EXISTS` 기반 추가형 초기화. 기존 사용자·학급·문항·평가 행은 덮어쓰거나 재배치하지 않음 |
| 온라인판 | Firestore `gameContentSets`, `gameContentSessions`, `gameContentAttempts`, `gameContentProgress` 컬렉션과 기존 `gameRooms` 방 문서 | 새 기능이 사용할 문서만 생성. 기존 게임 문서·로컬 SQLite와 별도 유지 |

- 문항 세트는 원본 문제를 복사한 스냅샷이므로 이후 원본 편집이 이미 만든 세트의 내용을 바꾸지 않는다.
- 학생 기록은 종료 세션이며 확정 보존기간이 지난 경우에만 기존 보존 절차(미리보기 해시, 2인 승인, 삭제 전 보호 백업)를 거쳐 대상이 된다. 활성 세션·재사용 문항 세트·원본 문제·잠금 백업은 삭제 대상에서 제외한다.
- Cloud 보존 대상에 만료된 문항 게임 세션과 명시적으로 연결된 `gameRooms` 참여 정보도 포함했다. 해당 방의 학생 표시명은 재접속에 사용되므로 대상 세션이 만료된 경우 함께 정리한다. 독립 게임방은 선택되지 않는다.
- 게임 학습 결과는 종료된 세션의 검증된 진행 기록에 한해 성장 타임라인에 `verified_game_content`로 표시한다. 학생의 답안 원문은 타임라인 항목에 복사하지 않는다.

## 3. 인증·권한·안전 계약

- 교사 기능은 기존 교사 인증과 학급 소유·공동교사 권한을 사용한다. 학생은 기존 학생 로그인 및 학급 소속을 확인하고 교사가 발급한 수업 QR/방 코드로 입장한다.
- 정답·점수는 서버에서 채점한다. 학생 응답에는 정답 키를 노출하지 않으며 연결형 식별자는 학생별·세션별 투영으로 원본 정답 ID 노출을 줄인다.
- 요청 ID 기반 재시도 멱등성, 답안 구조 검증, 학생의 학급 경계, 풀이 시도 제한을 적용한다. 공동 목표의 학생별·문항별 중복 기여도 차단한다.
- 교사 PC판과 Cloud판은 각각 기존 인증 계약을 재사용하며 DB를 공유하거나 자동 이관하지 않는다.

## 4. 주요 구현 파일

### 공통·Cloud

- `cloud/game_content.py`, `cloud/game_content_routes.py`: 문항 세트, 세션, 학생 풀이, 서버 채점 및 API 라우팅
- `cloud/game_service.py`, `cloud/service_container.py`, `cloud/api_server.py`: 기존 게임 관제·서비스 등록과 콘텐츠 게임 진입 통합
- `cloud/site/game-content-teacher.html`, `cloud/site/cloud-game-content-teacher.js`: 교사용 문항 세트·방·QR 관리
- `cloud/site/game-content-student.html`, `cloud/site/cloud-game-content-student.js`: 학생 게임 화면
- `cloud/site/cloud-games.html`, `cloud/site/cloud-games.js`, `cloud/site/game-entry.js`: 온라인 관제실 및 학생 게임 진입 통합
- `cloud/backup_scope.py`, `cloud/evaluation_materials.py`, `cloud/evaluation_retention_logic.py`, `cloud/growth_timeline.py`: 백업, 보존 삭제, 타임라인 연동

### 로컬 SQLite

- `서버/game_content_local.py`, `서버/essay_service.py`, `서버/essay_api.py`: 로컬 서비스·기존 인증 기반 API
- `서버/essay_stage4.py`, `서버/essay_ops.py`, `서버/growth_timeline.py`: 로컬 보존 삭제, 백업 점검, 타임라인 연동
- `교사용_프로그램/game-content.html`, `교사용_프로그램/game-content.js`: 로컬 교사 관리 화면
- `학생용_프로그램/game-content.html`, `학생용_프로그램/game-content.js`: 로컬 학생 풀이 화면
- `교사용_프로그램/game-hub.html`: 기존 게임 관제실과 나란히 문항 게임 화면으로 연결
- `scripts/firebase_prepare.py`: 로컬 전용 페이지는 Cloud 호스팅 산출물에서 제외하고 검토된 Cloud 버전을 사용
- `서버/ESSAY_RETENTION_POLICY_DESIGN.md`: 새 학생 기록의 보존 범위와 제외 사항

### 테스트

- `tests/test_game_content.py`, `tests/test_game_content_local.py`: Cloud·SQLite 양쪽 문항 세트, 권한, 채점, 보존 경계 검증
- 기존 게임·평가·백업·타임라인 회귀 테스트는 별도 기존 파일에서 실행

## 5. 검증 결과

| 검증 | 결과 |
|---|---:|
| `tests/test_game_content_local.py` | **5/5 통과** |
| `tests/test_game_content.py` | **6/6 통과** |
| `tests/test_essay_stage4.py` | **20/20 통과** |
| `tests/test_growth_timeline.py` | **19/19 통과**. Windows 기본 임시 경로가 제한되어 저장소 내부 격리 임시 경로를 지정해 실행 |
| `tests/test_firebase_backup.py` | **33/33 통과** |
| `tests/test_evaluation_retention_logic.py` | **4/4 통과** |
| `tests/test_firebase_build_source.py` | **2/2 통과** |
| 게임·브라우저 회귀 Node 묶음 | **55 통과, 0 실패, 1 건너뜀**. 로컬 OS가 `127.0.0.1` 소켓 연결을 거부해 실제 Pico HTTP/WebSocket 인증 1건은 실행되지 않음 |
| 신규 Cloud·로컬 교사/학생 JavaScript 구문 검사 | **4개 파일 통과** |
| 관련 변경 파일 `git diff --check` | **공백 오류 없음**. Git의 LF/CRLF 경고만 표시됨 |

## 6. 전체 시험의 환경 제한 및 미확인 사항

- 전체 Python 테스트는 704개를 검색했고 **18개 오류, 66개 건너뜀**으로 끝났다. 관찰된 오류는 Windows 샌드박스의 localhost TCP 차단(`WinError 10013`) 및 관련 게임 소켓 시험의 포트 바인딩 시간 초과다. 그러므로 전체 회귀 통과로 판정하지 않는다.
- 필수 명령 `python -B scripts/firebase_local.py test`는 Firebase CLI와 에뮬레이터 설정을 확인한 뒤 `Local TCP loopback is unavailable (WinError 10013)`로 중단됐다. 에뮬레이터는 시작되지 않았고 운영 Firebase에는 접속하지 않았다.
- Node 통합 시험의 1개 건너뜀도 위 OS 소켓 제한과 같은 제약이다.
- 실제 교사 PC·스마트폰, 학교 Wi-Fi, QR 카메라 흐름, 35대 동시 접속 시험은 수행하지 않았다.
- 운영 Firestore 규칙·백업 복원·실사용 부하를 에뮬레이터에서 검증하지 못했으므로 Cloud 출시 준비 완료를 뜻하지 않는다.
- 교사/학생 화면은 새로 추가했지만, 이 환경에서는 브라우저에서 실제 계정으로 종단간 조작 검증을 하지 않았다.

## 7. 형상·운영 상태 및 다음 승인 전 점검

- 코드와 보고서만 로컬 워킹 트리에 반영했다. **커밋·푸시·PR·Firebase 배포·실제 DB 변경은 수행하지 않았다.**
- 작업 전부터 다수의 선행 기능 변경이 워킹 트리에 있었으므로, 해당 변경을 되돌리거나 스테이징하지 않았다.
- 다음 단계에서는 localhost 사용이 허용되는 승인된 환경에서 Firebase 에뮬레이터 기반 Cloud 라우트·보존·백업 회귀와 전체 Python 회귀를 수행하고, 이어서 교사/학생 QR 흐름을 별도 합성 계정으로 종단간 점검해야 한다. 이 검증 결과를 확인한 후에만 별도의 사용자 승인에 따라 배포·GitHub 반영을 진행한다.

