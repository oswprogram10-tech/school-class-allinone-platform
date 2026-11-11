---
feature_id: learning-services
reviewed_commit: 177c82a99e95bf41a1396ef5c2501c2d6796aeb4
environments: [local, cloud]
entrypoints: [cloud/learning_routes.py, cloud/learning_extensions.py, cloud/learning_analysis.py, cloud/problem_packages.py, cloud/lesson_flows.py, cloud/help_requests.py, cloud/student_support.py, cloud/class_roster.py, 서버/essay_service.py, 서버/essay_features.py]
public_contracts: [dispatch_learning_route, READ_ACTIONS, WRITE_ACTIONS, "LearningExtensionsService.read(actor, action, query)", "LearningExtensionsService.write(actor, action, payload)", CloudServices._get]
read_first:
  - 아래 표에서 작업 유형에 맞는 모듈 하나와 그 고정 기대값 시험
  - cloud/learning_extensions.py에서 그 모듈에 위임하는 메서드만
allowed_edits:
  - 표의 순수 모듈(cloud/learning_analysis.py, problem_packages.py, lesson_flows.py, help_requests.py, student_support.py, class_roster.py)
  - cloud/learning_extensions.py의 해당 위임 메서드
  - 서버/essay_features.py의 응답 분석 위임
  - 해당 모듈의 tests/test_*.py와 tests/fixtures/*_golden_w3.json(바뀐 케이스만)
invariants:
  - 교사·학생 확인, 학급·소유권 권한, 저장·트랜잭션, 감사는 서비스에 남기고 순수 모듈로 옮기지 않는다
  - 순수 모듈은 시험이 정한 import만 쓴다(각 시험의 test_module_has_no_storage_* 등)
  - action 이름·입출력·오류를 바꾸지 않는다
  - SQLite와 Firestore를 합치지 않고, 이관은 사용자 확정이 필요한 별도 흐름으로 둔다
deploy_paths:
  - "Cloud Run: scripts/firebase_deploy.py SOURCE_FILES, .dockerignore, tests/test_firebase_build_source.py"
  - "학교 zip: SHARED_FILES(cloud/learning_analysis.py만)"
quick_checks:
  - python -B -m unittest discover -s tests -p "test_learning_analysis*.py"
  - python -B -m unittest discover -s tests -p test_cloud_service_container.py
  - python -B -m unittest discover -s tests -p test_write_route_dispatch.py
related_checks: [tests/test_learning_analysis.py, tests/test_learning_analysis_local.py, tests/test_class_roster.py, tests/test_problem_packages.py, tests/test_lesson_flows.py, tests/test_help_requests.py, tests/test_help_request_queue.py, tests/test_student_support.py, tests/test_cloud_service_container.py, tests/test_write_route_dispatch.py, tests/test_firebase_learning_extensions.py]
---

# 학습 서비스·데이터 경계

온라인은 기존 route → `LearningExtensionsService` facade → 기능별 서비스·Firestore 경계를 유지한다. 로컬은 `EssayService`의 다중 상속 및 SQLite 경계를 유지한다. `read(actor, action, query)`, `write(actor, action, payload)`와 직접 호출, action 이름·입출력·오류를 바꾸지 않고 관련 구현의 실제 소유자를 확인한다. `CloudServices._get` 지연 생성·동시성, 초기화 및 복구 부작용도 계약이다. 근거: [감사 §3, §4, §5.1](../../architecture-stabilization-plan-2026-11-09.md).

W3(2026-11-10, PR #16) 기록: 서비스 밖 직접 호출은 `cloud/marketplace.py`(`learning.db`, `_teacher`, `get_problem_share`, `_read_problem_attachment`)와 `cloud/evaluation_media.py`(`_current_answer_version`)뿐이다. 이 이름들은 분리할 때 서비스에 남기거나 위임으로 유지한다. 로컬 `서버/essay_features.py`에 있던 응답 분석 사본은 W4(PR #22)에서 이 모듈에 위임하도록 바꿨다. W3 2단계(PR #17)에서 공유 문제·패키지·루브릭의 순수 변환을 옮겼다. 그 서비스 밖 호출자는 `cloud/marketplace.py`(`get_problem_share`, `preview_problem_package`, `import_problem_package`)와 `cloud/migration.py`(`preview_problem_package`)이며 메서드 이름·서명은 그대로다. W3 3단계(PR #18, A안)에서 수업 흐름의 순수 판단만 옮겼다. 실행 루프·단계별 저장·재개 트랜잭션·학급 권한·과제·탐구·게임 호출·감사는 서비스에 남았고 서비스 밖 호출자는 없다. 수업 과정 게시(B08)는 `_run_lesson_flow_step`, `_lesson_flow_stale`을 이름으로 부른다. W3 4단계(PR #19)에서 도움 요청 대기열의 순수 규칙을 옮겼다. 저장소 읽기·권한·진행 중 게임 확인·두 트랜잭션·감사는 서비스에 남았고 서비스 밖 호출자는 없다. 로컬 `서버/essay_stage2.py`에 같은 규칙의 SQLite 사본이 있다(W4 후보). W3 5단계(PR #20)에서는 성찰 요약·지원 프로필의 순수 규칙을 옮겼다. 교사·학생 확인, 과제·학급 권한, 학급 구성원·성찰·학생 이름·프로필 읽기, 프로필 저장, 감사는 서비스에 남았고 서비스 밖 호출자는 없다. 이것으로 계획한 W3 분리가 끝났다(`learning_extensions.py` 7,163줄 → 6,002줄, 새 모듈 5개). 수업 열기·닫기·보존·복구는 위험이 커서 별도 승인과 재현 근거가 먼저 있어야 한다.

교사·학생 역할, 학급·명부·소유권, 마스킹·감사, 각 업무의 트랜잭션·재시도를 함께 유지한다. 분석·content·lesson flow를 분리할 경우 기존 facade 뒤에서 한 묶음씩 검토하며 이미 분리된 서비스는 재작성하지 않는다. SQLite와 Firestore를 통합하지 않는다. 이관은 사용자 연결·검토·확정이 필요한 별도 흐름이며 자동 이관이 아니다. 실제 action별 오프라인 지원과 오류 상세는 해당 구현·시험에서 확인해야 한다. 관련 시험은 위 목록과 [검증 안내](../validation.md).

| 작업 유형 | 편집 원본·심볼 | 함께 확인할 경계 / 검사 |
|---|---|---|
| action 등록·HTTP | [learning_routes.py](../../../cloud/learning_routes.py) `dispatch_learning_route`, [learning_extensions.py](../../../cloud/learning_extensions.py) `READ_ACTIONS`, `WRITE_ACTIONS` | GET/HEAD·POST, 세션·Origin·요청 크기, 404/400; [dispatch 시험](../../../tests/test_write_route_dispatch.py) |
| 공통 학습 action | [learning_extensions.py](../../../cloud/learning_extensions.py) `read`, `write` 및 해당 메서드 | 예: `learning-analysis` → `get_learning_analysis`; [서비스 시험](../../../tests/test_firebase_learning_extensions.py) |
| 응답 분석(선택지·응답 정규화·선택 집계) | [learning_analysis.py](../../../cloud/learning_analysis.py) `question_config`, `choice_options`, `choice_selection`, `response_snapshot`, `choice_summary` | 서비스의 같은 이름 메서드는 위임만 한다(`get_statistics`가 유일한 호출자). import는 `json`·`question_types`만 허용; [고정 기대값 447건](../../../tests/fixtures/learning_analysis_golden_w3.json)과 [분석 시험](../../../tests/test_learning_analysis.py). Cloud Run `SOURCE_FILES`·`.dockerignore`에 등록돼 있으니 새 파일을 만들면 두 곳과 [포함 시험](../../../tests/test_firebase_build_source.py)도 함께 고친다. W4(PR #22)부터는 로컬 `서버/essay_features.py`의 같은 이름 메서드도 이 모듈에 위임한다. 이 파일은 학교 패키지(`build_release.py` `SHARED_FILES`)에도 들어가며, [로컬 재생 시험](../../../tests/test_learning_analysis_local.py)이 같은 기대값으로 로컬 쪽을 확인한다 |
| 공유 문제·패키지·루브릭 변환 | [problem_packages.py](../../../cloud/problem_packages.py) `publish_author_metadata`, `build_problem_package`, `package_rubrics`, `build_problem_bundle`, `validate_problem_package`, `share_attachment_groups`, `import_save_payload`, `rubric_templates`, `canonical_json`; 상수 `LEVEL_TEMPLATES`, `PROBLEM_BUNDLE_*`, `PROBLEM_SHARE_MAX_ATTACHMENT_BYTES` | 교사 확인·문제 소유권·첨부 읽기·복사·보상 삭제·`problemShares` 저장·마켓 접근·감사는 서비스에 남는다. 서비스의 상수와 `_canonical_json`은 이 모듈 것을 가리킨다. import는 표준 라이브러리·`IdentityError`·`learning_common.text`·`assessment_data.REVIEW_KEYS`·`question_types`만 허용; [고정 기대값 164건](../../../tests/fixtures/problem_packages_golden_w3.json)과 [패키지 시험](../../../tests/test_problem_packages.py), [공유 시험](../../../tests/test_question_package_sharing.py), [마켓 시험](../../../tests/test_marketplace.py) |
| 수업 흐름 검증·실행 기록 | [lesson_flows.py](../../../cloud/lesson_flows.py) `normalize_lesson_flow`, `is_stale`, `step_key`, `run_key_from`, `run_id_for`, `new_run_document`, `run_context`, `prior_by_position`, `final_status`, `run_response`, `run_list_entry`; 상수 `LESSON_FLOW_MAX_STEPS`, `LESSON_FLOW_STALE_AFTER`, `RESUMABLE_STATUSES`, `LEGACY_RUN_MESSAGE` | 문제·탐구 원본 읽기는 서비스가 조회 함수로 넘기고 시각은 인자로 받는다. 실행 루프(`_lesson_flow_execute`, `_run_lesson_flow_step`, `_lesson_flow_launch_room`), 단계마다 `lessonFlowRuns` 저장, 재개 트랜잭션, 학급 권한·수업 자료 접근, 과제·탐구·게임 호출, 감사는 서비스에 남고 서비스의 같은 이름 메서드는 위임한다. import는 `hashlib`·`re`·`datetime`·`IdentityError`·`learning_common`의 `iso`·`text`만 허용; [고정 기대값 147건](../../../tests/fixtures/lesson_flows_golden_w3.json)(저장 순서·다른 서비스 호출 포함)과 [수업 흐름 시험](../../../tests/test_lesson_flows.py), [서비스 시험](../../../tests/test_firebase_learning_extensions.py) |
| 도움 요청 대기열 | [help_requests.py](../../../cloud/help_requests.py) `request_id`, `request_key`, `request_identity`, `request_ref`, `context_type_from`, `status_target_from`, `status_label`, `public_view`, `queue_view`, `latest_need_help`, `legacy_assignment_usable`, `legacy_request`, `student_request`, `status_change`; 상수 `HELP_CONTEXT_TYPES`, `HELP_ACTIVE_STATUSES`, `HELP_STATUS_LABELS`, `HELP_ID_PREFIX` | 상태 순서는 요청 → 확인함 → 지원 완료이고 완료된 요청은 같은 학생의 다음 요청으로 다시 열린다. 학생·교사 확인, 과제·탐구·학급 권한(공동 교사는 읽기 권한으로 상태 변경 가능), 진행 중 게임 확인, `helpRequests`·`selfReflections` 등 읽기, 두 트랜잭션, 감사, 현재 시각은 서비스에 남고 서비스의 `_help_*` 메서드는 위임한다. 서비스의 `HELP_*`는 이 모듈 것을 가리킨다. import는 `base64`·`json`·`IdentityError`·`learning_common`의 `iso`·`text`만 허용; [고정 기대값 238단계](../../../tests/fixtures/help_requests_golden_w3.json)(쓰기 순서·감사 포함)와 [도움 요청 시험](../../../tests/test_help_requests.py), [대기열 시험](../../../tests/test_help_request_queue.py). 대기열 시험은 에뮬레이터 목록에 없다 |
| 성찰 요약·지원 프로필 | [student_support.py](../../../cloud/student_support.py) `latest_reflection_per_student`, `reflection_summary`, `profile_id`, `check_no_clinical_label`, `response_mode_from`, `profile_document`, `saved_response`, `profile_view`; 상수 `ALLOWED_RESPONSE_MODES`, `FORBIDDEN_CLINICAL_TERMS`, `UNDERSTANDING_CHOICES` | 학생별 최신 성찰은 `created_at` 문자열로 비교하며 시각이 같으면 먼저 읽은 것을 쓴다(도움 요청과 기준이 다름). 저장 검사 순서는 교사 → 학급 ID → 학생 ID → 진단명 → 응답 방식 → 교사 학급 권한 → 학생 학급 → 힌트 ID다. 교사·학생 확인, 과제·학급 권한, 읽기, `supportProfiles` 저장, 감사, 현재 시각은 서비스에 남는다. 서비스의 두 상수는 이 모듈의 상수를 그대로 가리킨다. 모듈 import는 `IdentityError`, `learning_common`의 `iso`·`text`만 허용한다. 검사: [고정 기대값 76단계](../../../tests/fixtures/student_support_golden_w3.json), [지원 시험](../../../tests/test_student_support.py) |
| 포인트·좌석 | [class_point_store.py](../../../cloud/class_point_store.py), [seating_chart.py](../../../cloud/seating_chart.py); 공통 명부 읽기 [class_roster.py](../../../cloud/class_roster.py) `active_roster`(W4, 두 서비스의 `_roster`가 위임) | facade의 `self.points`, `self.seating` 위임과 학급 인가. [명부 시험](../../../tests/test_class_roster.py). `wellbeing.py`·`classroom_toolkit.py`의 명부 함수는 반환 모양이 달라 합치지 않는다 |
| 정서·진단 | [wellbeing.py](../../../cloud/wellbeing.py), [adaptive_diagnostics.py](../../../cloud/adaptive_diagnostics.py) | facade의 `self.wellbeing`, `self.adaptive`; [진단 시험](../../../tests/test_adaptive_diagnostics.py) |
| 튜터·상호작용 | [ai_tutoring.py](../../../cloud/ai_tutoring.py), [interactive_materials.py](../../../cloud/interactive_materials.py) | 해당 action 위임 및 [튜터 시험](../../../tests/test_ai_tutoring.py) |
| 서비스 생성 | [service_container.py](../../../cloud/service_container.py) `CloudServices._get` | 지연 생성·provider 참조; [컨테이너 시험](../../../tests/test_cloud_service_container.py) |
