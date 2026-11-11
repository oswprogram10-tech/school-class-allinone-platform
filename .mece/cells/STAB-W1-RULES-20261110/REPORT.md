# STAB-W1-RULES-20261110 · 문항 규칙 단일 원본 (B안)

- 작업자: Claude Code (Opus 5.5), 2026-11-10 KST
- 기준 SHA: `da162a997f508fa6dd87782ed996ccbed046fd61` (PR #10 head, 미병합). 원격 `main`은 `dcb1cbc7…`로 변동 없음
- 작업 위치: `D:/ThinkGrow-Work/thinkgrow-w1-question-rules`, 브랜치 `claude/w1-question-rules-20261110` → PR #11로 main 병합(`27c25f04`), 최종 main `f5c414f2`에서 Classroom CI #84 통과
- 원래 작업 폴더의 미커밋 변경과 실행 증거는 건드리지 않음

## 선택한 설계

`cloud/question_types.py`를 편집 원본으로 두고 `서버/essay_questions.py`는 기존 이름을 그대로 다시 내보낸다. A안(`shared/`)은 인수인계 문서에 없던 오프라인 이미지(`cloud/Dockerfile.offline`, `scripts/offline_device_rollout.py`가 `cloud/*.py`만 묶음)와 `scripts/prepare_online_release.py` import 검사까지 바꿔야 해서 제외했다.

## 커밋 (되돌릴 단위)

| 커밋 | 내용 |
|---|---|
| `b4def346` | 이동 전 코드로 만든 고정 기대값 107건(`tests/fixtures/question_rules_golden_w1.json`)과 양쪽 경로 대조 테스트 |
| `69aef07e` | `서버/essay_questions.py` → `cloud.question_types` 재노출, `cloud/question_types.py` 설명문 갱신과 로컬 쪽 주석 보존 |
| `a9fc3000` | `scripts/build_release.py`에 `cloud/__init__.py`, `cloud/question_types.py` 파일 단위 포함·필수화, ZIP 격리 import 테스트 |

## 보존한 계약

- 함수 본문 AST 동일(모듈 설명문 제외). 오류 메시지·순서·매칭 ID·배점·마스킹 변경 없음
- 공개 이름 10개와 `_stable_shuffle`을 기존 경로에서 import 가능. 두 경로의 객체가 동일(`is`)
- `QuestionValidationError`는 두 경로에서 같은 클래스가 되어 기존 `except`가 그대로 동작
- 기존 코드에서 이 모듈을 `mock.patch`하는 곳은 없음(조사 완료)
- Cloud Run 이미지, 오프라인 이미지, `.dockerignore`, `firebase_deploy.SOURCE_FILES` 변경 없음

## 검사 결과 (로컬, Windows, Python 3.12)

| 검사 | 결과 |
|---|---|
| `test_essay_question_types.py` | 35건 OK (고정 기대값: 로컬·온라인 경로 각각 107건 일치, `PYTHONHASHSEED` 0·1·2·3·12345·random에서 동일) |
| `test_release.py` | 6건 OK. ZIP 압축 해제 후 `python -I`에서 `서버.essay_questions`·`cloud.question_types` import, `__file__`이 압축 해제 폴더, 채점 5점·마스킹 확인, manifest SHA-256 일치, `cloud/`에서는 두 파일만 포함 |
| `test_question_package_sharing`, `test_game_content_local`, `test_game_content`, `test_ai_authoring`, `test_qti_export`, `test_offline_lessons`, `test_essay_store` | 모두 OK, skip 0 |
| `test_firebase_build_source`, `test_unified_hub`, `test_prepare_online_release` | 모두 OK |
| `python -B scripts/firebase_local.py test` (demo-think-grow 에뮬레이터) | exit 0. 22 통과·1 미확인(W0와 동일한 Auth 세션 폐기 한계). `assessment_tests` 14 실행·skip 0 |
| Cloud Run 소스 선택 | `build_source_files()`에 `cloud/question_types.py` 포함. 표준 라이브러리 외 import 없음 |
| 오프라인 이미지 상당 | `cloud/*.py`만 복사한 폴더에서 `python -I`로 `cloud.assessment_data` import 성공 |
| Docker 이미지 빌드 | 로컬 미실행. 이미지 입력 중 바뀐 것은 `cloud/question_types.py` 설명문·주석뿐이며 Firebase CI `container-smoke`에서 확인 예정 |
| 두 필수 CI | PR #11에서 Classroom #79·Firebase #28 통과, 병합 후 main #80 통과 |

에뮬레이터 실행을 위해 원래 폴더의 `cloud/node_modules`(Firebase CLI 15.19.1)를 W1 worktree에 junction으로 연결하고 에뮬레이터 jar 2개를 복사했다. 새로 설치하거나 내려받은 것은 없다.

## 기록할 기존 문제 (W1에서 바꾸지 않음)

- `fill_in_blank` 검증에서 빈칸이 여러 개 빠지면 오류 메시지가 가리키는 토큰이 `set` 순회 순서(`PYTHONHASHSEED`)에 따라 달라진다. 고정 기대값은 빈칸 하나만 빠진 입력으로 기록했다.
- `multiple_choice`에서 `max_score: None`과 `points`를 함께 주면 검증 오류가 난다(기존 동작으로 기록).
- `docs/offline-app/source-evidence.json`의 두 파일 해시는 이제 과거 값이다. 코드가 읽지 않는 증거 문서라 범위 밖으로 둔다.
- 로컬 모듈의 `except ImportError` 단독(flat) import 경로는 저장소 루트가 `sys.path`에 없으면 `cloud`를 찾지 못한다. 현재 실행 진입점(`launch.py`, `start_server.py`, 테스트)은 모두 루트를 넣으므로 사용되지 않는다.

## 측정

| 항목 | 이전 | 이후 |
|---|---|---|
| 문항 규칙 편집 원본 | 2개 파일 | 1개 파일 |
| 규칙 관련 제품 코드 줄 수 | 1,674줄 (840 + 834) | 881줄 (845 + 재노출 36) |
| 규칙 변경 시 수정할 제품 파일 | 2 | 1 |
| 실제 수정 파일 (이 PR) | — | 제품 3개, 테스트 2개, fixture 1개 |
| 회귀 실패 | — | 0 (위 표) |

읽은 파일 수·입력 토큰은 이 세션에서 직접 셀 수단이 없어 기록하지 않았다. 개선율은 같은 종류 작업 3~5건을 비교한 뒤 산정한다(인수인계 §8).

## 병합 전 남은 일

1. PR #10 병합 후 새 `main`에 rebase하거나 그대로 PR 생성(사용자 승인 필요)
2. 최종 SHA에서 Classroom, Firebase 두 workflow 성공 확인
3. 병합 후 `docs/maintenance/modules/assessment-rules.md` 카드의 편집 원본·검토 SHA 갱신
