# FIX-PLT-01 앱 변환 작업 목록 조건 조회 — 2026-11-04

## Outcome

`appConversions` 컬렉션 전체 읽기 3곳을 단일 필드 Firestore 조건 조회로 바꿨습니다.

| 위치 | 변경 전 | 변경 후 |
| --- | --- | --- |
| `converter/mine` | 전체 `stream()` 후 Python `owner_id` 필터 | `.where("owner_id", "==", actor["id"]).stream()` |
| `converter/pending` | 전체 `stream()` 후 Python `status`/`owner_id` 필터 | `.where("status", "==", "ready").stream()` 후 Python `owner_id != actor["id"]` 필터 |
| 작업기 | 전체 `stream()` 후 Python `status` 필터 | `.where("status", "in", ["queued", "awaiting_build"]).stream()` |

응답 형식 `{"jobs": [...]}`와 `created_at` 정렬, `--job` 필터는 그대로 유지했습니다. 복합 인덱스가 필요한 조건이 아니므로 `firestore.indexes.json` 등 인덱스 파일은 수정하지 않았습니다.

## Files

- `cloud/class_materials_routes.py` — `converter/mine`, `converter/pending` 조건 조회
- `cloud/conversion_worker.py` — 작업기 조건 조회, 테스트 가능한 `run_next_job()` 추출
- `tests/test_class_materials.py` — 가짜 Firestore `where`에 `in` 연산과 `query_calls` 기록 추가
- `tests/test_converter_queries.py` — 새 테스트 3개
- `.mece/cells/FIX-PLT-01/REPORT.md` — 이 보고서

## Verification

| Check | Result | Evidence |
| --- | --- | --- |
| `test_class_materials.py` | PASS | 15 tests, OK |
| `test_app_converter.py` | PASS | 15 tests, OK |
| `test_converter_cloud.py` | PASS | 3 tests, OK |
| `test_write_route_dispatch.py` | PASS | 4 tests, OK |
| `test_converter_queries.py` | PASS | 3 tests, OK |
| `test_converter_mine_queries_by_owner` | PASS | `owner_id ==` 조회 호출 확인, 다른 교사 작업 제외 |
| `test_converter_pending_excludes_own_and_non_ready` | PASS | `status == ready` 조회 호출 확인, 본인/비-ready 제외 |
| `test_worker_queries_only_runnable_statuses` | PASS | `status in` 조회 호출 확인, `ready`/`failed` 미실행, 가장 오래된 `queued` 1건만 실행 |

실행 명령(모두 이 PC의 `tests` 패키지 충돌을 피하려고 discover 사용):

```powershell
python -m unittest discover -s tests -p "test_class_materials.py"
python -m unittest discover -s tests -p "test_app_converter.py"
python -m unittest discover -s tests -p "test_converter_cloud.py"
python -m unittest discover -s tests -p "test_write_route_dispatch.py"
python -m unittest discover -s tests -p "test_converter_queries.py"
```

## Task differences

1. 작업기 조회를 `main()` 안에 직접 두지 않고 `run_next_job(converter, job_id=None)`로 추출했습니다. 카드의 테스트 요구(`run_job`을 가짜로 바꿔 작업기 조회만 검증)를 Firebase 초기화 없이 수행하기 위해서입니다. `main()`은 이 함수를 호출하며 전역 락·임대 시간·종료 정리 로직은 바꾸지 않았습니다.
2. 가짜 Firestore의 `where`에 `in` 지원과 호출 기록(`query_calls`)을 추가했습니다. 카드가 요구한 `in` 확장이며, 호출 기록은 새 테스트의 조회 조건 검증에 사용했습니다.
3. `.mece`/`graphify-out` 규칙에 따라 `graphify update .`는 실행하지 않았습니다. 코드 변경은 AST상 단순 쿼리 교체이고, `graphify-out/` 수정 금지 조건을 우선했습니다.

## Completion

- [x] `test_class_materials.py`, `test_app_converter.py`, `test_converter_cloud.py`, `test_write_route_dispatch.py`, 새 테스트 통과
- [x] `.mece/cells/FIX-PLT-01/REPORT.md` 기록
- [x] 커밋 1개
- [x] `cloud/deployment-state.json`, `graphify-out/`, 인덱스 파일, 전역 락/임대 시간 미변경
