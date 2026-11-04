# FIX-PLT-01 앱 변환 작업 목록 조회를 전체 읽기에서 조건 조회로

## 목표
`appConversions` 컬렉션 전체를 매번 읽는 세 곳을 Firestore 조건 조회로 바꿔, 작업 수가 늘어도 읽기 비용과 지연이 커지지 않게 한다.

## 현재 상태
- `cloud/class_materials_routes.py:51-53` `converter/mine`, `converter/pending`: `service.db.collection("appConversions").stream()` 전체를 읽고 파이썬에서 거른다.
  - mine: `owner_id == actor["id"]`
  - pending: `status == "ready" and owner_id != actor["id"]`
- `cloud/conversion_worker.py:112-116`: 전체를 읽고 `status in {'queued','awaiting_build'}`만 처리한다.
- 이 저장소의 조회 방식: `self.db.collection("classMaterials").where("owner_id", "==", teacher_id).stream()` (`cloud/class_materials.py:695`).

## 구현 결정
1. `converter/mine`: `.where("owner_id", "==", actor["id"]).stream()`.
2. `converter/pending`: `.where("status", "==", "ready").stream()` 후 파이썬에서 `owner_id != actor["id"]`만 남긴다(`!=` 조회는 쓰지 않는다).
3. 작업기: `.where("status", "in", ["queued", "awaiting_build"]).stream()` 후 기존 정렬(`created_at`)·`args.job` 필터는 그대로.
4. 모두 **단일 필드 조건**이라 새 복합 인덱스가 필요 없다. `firestore.indexes.json` 등 인덱스 파일은 수정하지 않는다.
5. 응답 형식(`{"jobs": [...]}`)과 정렬은 바꾸지 않는다.

## 건드리지 말 것
- `cloud/deployment-state.json`(커밋 안 된 운영 기록), `graphify-out/`
- 작업기의 전역 락(`worker-global`)과 임대 시간
- 배포·푸시

## 테스트
- `tests/test_class_materials.py`의 가짜 Firestore(`where`, 63줄~)가 `in` 연산을 지원하지 않으면 지원하도록 확장한다.
- 새 테스트(기존 파일이나 `tests/test_converter_queries.py`):
  - `test_converter_mine_queries_by_owner`: 가짜 DB에서 `where("owner_id","==",...)`가 호출되고, 다른 교사 작업은 응답에 없음
  - `test_converter_pending_excludes_own_and_non_ready`
  - `test_worker_queries_only_runnable_statuses`: `run_job`을 가짜로 바꿔, `ready`·`failed` 작업이 넘어가지 않고 `queued` 중 가장 오래된 것 1건만 실행됨
- 실행 방법: 이 PC에서는 `python -m unittest tests.xxx`가 다른 `tests` 패키지와 충돌한다. `python -m unittest discover -s tests -p "<파일명>.py"`로 돌린다.

## 완료 확인
- [ ] `test_class_materials.py`, `test_app_converter.py`, `test_converter_cloud.py`, `test_write_route_dispatch.py`, 새 테스트 통과
- [ ] `.mece/cells/FIX-PLT-01/REPORT.md`에 결과 기록(AGENTS.md의 MECE 규칙)
- [ ] 커밋 1개
