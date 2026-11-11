---
feature_id: assessment-question-rules
reviewed_commit: 177c82a99e95bf41a1396ef5c2501c2d6796aeb4
environments: [local, cloud, offline-image]
entrypoints: [cloud/question_types.py, 서버/essay_questions.py]
public_contracts: [validate_question_config, sanitize_question_for_student, auto_grade_answer, get_matching_student_id_maps, normalize_authoring_item, QuestionValidationError]
read_first:
  - cloud/question_types.py
  - tests/test_essay_question_types.py
  - tests/fixtures/question_rules_golden_w1.json
allowed_edits:
  - cloud/question_types.py
  - cloud/authoring_items.py
  - 서버/essay_questions.py (새 공개 이름의 재수출만)
  - tests/test_essay_question_types.py
  - tests/test_authoring_items.py
invariants:
  - 학생에게 가는 문항에 정답·교사 전용 자료를 넣지 않는다
  - 함수 서명, QuestionValidationError, 반환 형식, 매칭 ID를 바꾸지 않는다
  - 원본은 표준 라이브러리 외 import를 두지 않는다
  - 고정 기대값은 일괄 재생성하지 않고 바뀐 케이스만 이유와 함께 고친다
deploy_paths:
  - "학교 zip: scripts/build_release.py SHARED_FILES"
  - "Cloud Run: scripts/firebase_deploy.py SOURCE_FILES, .dockerignore"
  - "오프라인 이미지: cloud/*.py"
quick_checks:
  - python -B -m unittest discover -s tests -p test_essay_question_types.py
  - python -B -m unittest discover -s tests -p test_authoring_items.py
  - python -B -m unittest discover -s tests -p test_release.py
related_checks: [tests/test_essay_question_types.py, tests/fixtures/question_rules_golden_w1.json, tests/test_authoring_items.py, tests/test_release.py, tests/test_firebase_assessment_data.py, tests/test_firebase_build_source.py]
---

# 평가 문항 규칙

편집 원본은 `cloud/question_types.py` 하나다(W1, PR #11, 2026-11-10 병합). `서버/essay_questions.py`는 같은 객체를 그대로 다시 내보내는 호환 모듈이라 기존 `from 서버.essay_questions import ...`와 `except QuestionValidationError`가 그대로 동작한다. 규칙은 원본에서만 고친다. 근거: [W1 보고서](../../../.mece/cells/STAB-W1-RULES-20261110/REPORT.md), [감사 §4, §5.3, §6.1](../../architecture-stabilization-plan-2026-11-09.md).

문항 검증·정규화·자동 채점·학생용 정답 마스킹·매칭 ID, 함수 서명·오류·반환 형식을 함께 보존한다. 평가 배포 스냅샷, 자동저장·제출, 비공개 채점과 별도 공개는 서비스 계약이다. 동작을 바꾸면 고정 기대값 107건(`tests/fixtures/question_rules_golden_w1.json`)이 깨진다. 의도한 변경이면 바뀐 케이스만 이유와 함께 갱신하고 일괄 재생성하지 않는다. 원본은 표준 라이브러리 외 import를 두지 않는다(로컬 ZIP·오프라인 이미지에서 그대로 실행). [패키징](packaging.md), [검증 안내](../validation.md).

| 작업 유형 | 편집 원본·심볼 | 함께 확인할 경계 / 검사 |
|---|---|---|
| 설정 검증 | [question_types.py](../../../cloud/question_types.py) `validate_question_config` | `QuestionValidationError`, 정규화·[문항 시험](../../../tests/test_essay_question_types.py) |
| 학생 표시 | 같은 파일 `sanitize_question_for_student` | 정답·교사 전용 데이터 마스킹과 평가 서비스 |
| 매칭 ID | 같은 파일 `get_matching_student_id_maps`, `canonicalize_matching_pairs`, `project_matching_pairs_for_student` | 학생 투영과 서버의 정답 매칭 계약 |
| 자동 채점 | 같은 파일 `auto_grade_answer`, `normalize_text` | 배점·응답 구조 및 고정 기대값 |
| 새 공개 이름 | 원본에 추가 후 [essay_questions.py](../../../서버/essay_questions.py) import·`__all__`에 추가 | 두 경로 동일 객체 시험(`is`) |
| 로컬 배포 포함 | [build_release.py](../../../scripts/build_release.py) `SHARED_FILES` | [ZIP 격리 실행 시험](../../../tests/test_release.py). `cloud/`에서는 `__init__.py`, `question_types.py`, 그리고 W4(PR #22)에서 더한 `learning_analysis.py`, `authoring_items.py` 네 파일만 들어간다 |
| AI 문항 정규화 | [authoring_items.py](../../../cloud/authoring_items.py) `normalize_authoring_item` | 온라인 `cloud/ai_authoring.py`와 로컬 `서버/essay_ai_authoring.py`가 옛 이름 `_normalize_authoring_item`으로 import한다(W4). import는 `json`·`typing`·`question_types`만 허용한다. [고정 기대값 26건](../../../tests/fixtures/authoring_item_golden_w4.json), [정규화 시험](../../../tests/test_authoring_items.py) |

알려진 기존 동작(바꾸지 않음): `fill_in_blank`에서 빈칸이 여러 개 빠지면 오류가 가리키는 토큰이 `set` 순서(`PYTHONHASHSEED`)에 따라 달라진다. `multiple_choice`에 `max_score: None`과 `points`를 함께 주면 검증 오류가 난다.
