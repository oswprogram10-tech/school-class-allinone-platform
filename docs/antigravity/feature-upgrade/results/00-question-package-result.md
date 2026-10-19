# Antigravity 작업 결과 보고서 — 0단계 — 문항 7종 공유 패키지 보강

- **작업 일시**: 2026-10-19
- **대상 제품**: 생각쑥쑥 3.1 · Stable 1.0
- **저장소 절대 경로**: `C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01`
- **GitHub / Firebase 배포 및 커밋 여부**: **미반영 (No Commit, No Branch, No Push, No Live Deploy)**
- **빌드 매니페스트**: `dist/firebase/build-manifest.json` 내 `production_ready: false` 유지
- **에뮬레이터 실행 여부**: 실제 Firebase 에뮬레이터(`firebase-tools`) 프로세스는 구동하지 않았으며, 합성 인메모리 `MockFirestore` 기반으로 클라우드 단위·통합 시험을 격리 수행함.

---

## 1. 요구사항별 구현 결과

| 번호 | 요구사항 | 완료 여부 | 설명 |
| :--- | :--- | :---: | :--- |
| **REQ-1** | 7종 문항(`essay`, `true_false`, `multiple_choice`, `matching`, `ordering`, `short_answer`, `fill_in_blank`) 교사용 공유 DTO 정립 및 양방향 왕복 보존 | **완료** | `question_type` 및 `question_config`를 정규화하여 패키지에 포함. 정답, 허용 답안, 배점, 설명 보존. 민감 정보(`teacher_memo`, 학생 개인정보)는 제외 원칙 준수. 기존 `model_answer` 정책(로컬 제외, 클라우드 포함)을 임의 변경 없이 보존. |
| **REQ-2** | 교사 간 패키지 정답 설정과 학생용 API 투영 분리 (보안 격리) | **완료** | 학생 및 타 교사 내보내기 403 차단. 패키지를 가져와 과제로 배포 시 `sanitize_question_for_student`를 통해 정답/해설/매칭 정답 쌍이 학생 화면에 노출되지 않도록 원천 차단. |
| **REQ-3** | 4방향 왕복 계약 일치 (로컬↔로컬, 클라우드↔클라우드, 로컬→클라우드, 클라우드→로컬) | **완료** | 동일한 `think-grow-package/v1` 계약을 공유하며, 저장소는 SQLite와 Firestore로 완전 분리 유지 (자동 합병/이관 없음). Canonical JSON 기반 SHA256 해시 검증이 교차 환경에서 100% 일치. |
| **REQ-4** | `think-grow-package/v1` 호환 및 무결성 검증/엄격한 에러 처리 | **완료** | 구버전(타입 없는 패키지)은 `essay`로 정상 하위 호환. 신버전의 미지원 유형, 손상된 설정, 변조된 해시, 미지원 버전(>7), 스크립트 주입(`<script>`, `javascript:`)은 400 에러로 즉시 거부하며 `essay`로 조용히 폴백하지 않음. |
| **REQ-5** | 수입 문제의 안전한 초안(Draft) 등록 및 새 소유권 부여 | **완료** | 수입 시 기존 검증 함수(`validate_question_config`) 재사용. 신규 UUID/ID 생성, 원본 배포 상태 미계승, 신규 `author_id` 부여, 미배포 초안(`status: 'draft'`)으로 안전 격리 등록. |
| **REQ-6** | 연결형(Matching) 정답 쌍 및 학생용 불투명 ID 보호 & 미리보기 원본 불변성 보장 | **완료** | 패키지 내 정답 쌍 보존. 학생 투영 시 불투명 ID 매핑 및 비상관 난수 ID 적용. `cloud/question_types.py` 및 `서버/essay_questions.py`에서 중첩 딕셔너리 deepcopy를 적용하여 검증 과정의 입력 변조를 원천 차단. 상관된 ID(`ml_1`/`mr_1`) 패키지의 미리보기 전후 해시 무결성 유지. |
| **REQ-7** | 교사용 UI(가져오기/미리보기/내보내기) 유형 배지 및 메타데이터 지원 | **완료** | 내보내기 선택창에 문항 유형 배지 표기, 가져오기 미리보기 모달에 문항 유형 배지, 총 배점, 루브릭 수 표기. `scripts/firebase_prepare.py`를 통해 Hosting 번들 갱신. |

---

## 2. 변경된 소스 파일 목록 및 상세 사유

### 1) `cloud/question_types.py` (온라인 문항 유형 도메인 공통 로직)
- `validate_question_config`:
  - 연결형(`matching`) 검증 시 `left_items`, `right_items`, `pairs`를 `copy.deepcopy`하여 검증 및 ID 난수화 과정에서 호출자의 인자 딕셔너리가 in-place로 변조되는 현상을 원천 방지.
  - 저장된 정답 ID 난수화와 학생용 정답 비노출 동작은 그대로 유지하면서 입력 패키지의 불변성을 보장.

### 2) `cloud/learning_extensions.py` (온라인 서버 백엔드)
- `export_problem_package`:
  - `question_type` 및 `question_config` 복제 추가.
  - 기존 클라우드 정책에 따라 `model_answer`는 포함 유지.
- `preview_problem_package`:
  - `manifest.schema_version` 검증.
  - `question_type` 및 `question_config` 검증 및 에러 발생(`IdentityError(..., 400)`).
  - 검증 시 `copy.deepcopy(problem.get("question_config"))`를 전달하여 이중 방어 적용.
  - 스크립트 주입 방지 및 반환 메타데이터에 `question_type`, `question_type_label`, `max_score` 포함.
- `import_problem_package`:
  - `question_type` 및 `question_config` 검증 후 `save_problem` 페이로드에 포함하여 Firestore에 저장.
  - `rubrics` 원본 형식을 유지하여 `assessment_data.save_problem`의 strict type 검증 통과.

### 3) `서버/essay_questions.py` (로컬 문항 유형 도메인 공통 로직)
- `validate_question_config`:
  - 연결형(`matching`) 검증 시 `left_items`, `right_items`, `pairs`를 `copy.deepcopy`하여 검증 및 ID 난수화 과정에서 호출자의 인자 딕셔너리가 in-place로 변조되는 현상을 원천 방지.

### 4) `서버/essay_stage2.py` (로컬 서버 백엔드)
- `export_problem_package`:
  - `question_type` 및 `question_config` 추출 및 복제.
  - `essay`인 경우 빈 dict, 객관식/자동채점 문항인 경우 검증된 `question_config`를 패키지 `problem`에 포함.
  - 기존 로컬 정책(`tests/test_essay_stage2.py` 계약)에 따라 `model_answer`, `teacher_memo`, 학생 기록 제외 유지.
- `import_package_preview`:
  - 패키지 `manifest.schema_version` 범위 검증 (1~STAGE2_SCHEMA_VERSION).
  - `question_type` 필드 명시적 검증: 비어있거나 누락된 구버전은 `essay`로 처리, `QUESTION_TYPES`에 없는 신규 유형은 `지원하지 않는 문항 유형입니다` 400 에러 발생.
  - `question_config` 검증: `validate_question_config(q_type, copy.deepcopy(raw_cfg), body)`를 호출하여 설정 누락/손상 시 400 에러로 엄격 거부.
  - 스크립트 태그 주입(`<script`, `javascript:`) 감지 및 400 거부.
  - 반환 딕셔너리에 `question_type`, `question_type_label`, `max_score` 추가.
- `import_problem_package`:
  - `question_type` 및 `question_config`를 검증하고, 새 문제 ID 생성 시 `question_type`, `question_config`를 포함하여 `self.problem(...)`으로 저장.
  - 루브릭 점수 강제 형변환(int)을 제거하고 원본 값을 보존하여 상위 `save_problem`의 엄격한 타입 검증 규칙(`type is int`) 준수.

### 5) `학생용_프로그램/essay-stage2.js` (교사용 웹 UI)
- 내보내기 모달:
  - `loadExportProblems`: 각 문제 option에 문항 유형 라벨 배지(`[서술형]`, `[진위형 (O/X)]`, `[선다형]` 등) 표기.
- 가져오기 미리보기 모달:
  - `renderPackagePreview`: 문제 제목 상단에 문항 유형 뱃지(`badge-qtype`), 총 배점, 평가 루브릭 수 표시.

### 6) `tests/test_question_package_sharing.py` (신규 종합 합성 시험)
- 총 13개 테스트 케이스 구현:
  1. `test_roundtrip_local_to_local_all_7_types`: 7종 문항 로컬→로컬 내보내기/가져오기 왕복 검증.
  2. `test_roundtrip_cloud_to_cloud_all_7_types`: 7종 문항 클라우드→클라우드 왕복 검증.
  3. `test_roundtrip_local_to_cloud_all_7_types`: 7종 문항 로컬→클라우드 이기종 왕복 검증.
  4. `test_roundtrip_cloud_to_local_all_7_types`: 7종 문항 클라우드→로컬 이기종 왕복 검증.
  5. `test_imported_problem_assignment_and_student_isolation`: 가져온 문제로 과제 배포 후 학생 화면 투영 격리(정답/해설/매칭 불투명 ID 비노출) 및 학생 풀이 후 서버 사이드 자동 채점/교사 채점 검증.
  6. `test_backward_compatibility_legacy_package`: `question_type` 없는 구버전 패키지가 `essay`로 정상 수입되는 하위 호환성 검증.
  7. `test_reject_unknown_question_type_no_silent_fallback`: 미지원 유형 패키지 수입 시 조용히 서술형으로 바뀌지 않고 400 에러로 즉시 거부되는지 검증.
  8. `test_reject_corrupted_or_incomplete_question_config`: 필수 정답이 누락된 손상 설정 패키지가 400 에러로 거부되는지 검증.
  9. `test_reject_tampered_package_manifest`: 패키지 본문 변조 시 SHA256 해시 불일치로 거부되는지 검증.
  10. `test_reject_unsupported_schema_version`: 상위 미래 버전(schema_version=99) 패키지 거부 검증.
  11. `test_reject_script_injection_in_config`: 정답 및 텍스트 내 `<script>` 태그 주입 거부 검증.
  12. `test_export_authorization_isolation`: 학생 및 비소유 교사의 내보내기 403 권한 차단 검증.
  13. `test_cloud_matching_preview_does_not_mutate_package_and_allows_import`: 상관된 ID(`ml_1`/`mr_1`)를 가진 합성 연결형 패키지가 클라우드 미리보기 전후 해시가 보존되고, 수입에 성공하며, 변조 시 400 거부되는 회귀 시험.

### 7) `tests/test_firebase_learning_extensions.py` (클라우드 확장 회귀 시험 스위트)
- `test_scenario_07b_matching_package_preview_integrity_with_correlated_ids` 추가:
  - 디스패처(`package-preview`, `package-import`) 경로를 통해 상관된 ID 연결형 패키지의 원본 불변성, SHA-256 해시 일치, 정상 수입, 변조 거부를 검증.

---

## 3. 데이터 / API / 권한 계약 및 구버전 호환 방식

### 1) 패키지 JSON DTO 구조 (`think-grow-package/v1`)
```json
{
  "format": "think-grow-package/v1",
  "exported_at": "2026-10-19T02:00:00Z",
  "problem": {
    "title": "식물의 광합성 기체",
    "subject": "과학",
    "unit": "1단원",
    "grade_band": "3~4학년군",
    "grade": "3~4학년군",
    "body": "광합성에 필요한 기체는 무엇일까요?",
    "hint": "",
    "show_hint": false,
    "evaluation_mode": "score",
    "question_type": "multiple_choice",
    "question_config": {
      "options": [
        {"id": "opt_co2", "text": "이산화탄소"},
        {"id": "opt_o2", "text": "산소"}
      ],
      "correct_option_id": "opt_co2",
      "explanation": "이산화탄소를 흡수합니다.",
      "max_score": 5
    }
  },
  "rubrics": [
    {
      "label": "문항 배점",
      "max_score": 5,
      "description": "자동 채점",
      "level_guide": {},
      "student_description": ""
    }
  ],
  "learning_spec": null,
  "manifest": {
    "sha256": "4a5c... (canonical_json(package - manifest)의 SHA-256)",
    "schema_version": 7
  }
}
```

### 2) 환경별 `model_answer` 정책 차이 및 상호 호환 원칙
- **로컬(`서버/essay_stage2.py`) 정책**: 로컬 패키지 내보내기 시 `model_answer`를 제외(`self.assertNotIn('model_answer', pkg['problem'])` 계약 준수).
- **클라우드(`cloud/learning_extensions.py`) 정책**: 클라우드 패키지 내보내기 시 `model_answer`를 포함(기존 클라우드 정책 보존).
- **상호 수입 호환성**:
  - 로컬 및 클라우드의 수입(`import_problem_package`) 루틴 모두 패키지에 `model_answer`가 존재하면 이를 취하고, 누락되어 있으면 기본값(`""`)으로 안전하게 처리.
  - 이를 통해 각 환경의 기존 내보내기 정책을 임의로 변경하지 않으면서도 로컬↔클라우드 상호 수입이 매끄럽게 동작하도록 보장함.

### 3) 호환성 및 거부 정책
- **구버전 패키지**: `question_type` 필드가 누락되었거나 빈 문자열인 경우, 기존 서술형 문제로 인식하여 `question_type = "essay"`, `question_config = {}`로 자동 폴백하여 완벽하게 하위 호환.
- **신버전 손상/미지원 패키지**: `question_type`이 존재하지만 7종에 포함되지 않거나 `question_config`의 정답·선택지·배점 형식이 어긋난 경우, 절대로 `essay`로 침묵 전환(silent fallback)하지 않고 `400 Bad Request` 에러를 반환.
- **해시 무결성 검증**: UTF-8 Canonical JSON(`sort_keys=True, separators=(',', ':')`)을 사용하여 Python 로컬 환경과 클라우드 환경 간에 100% 동일한 SHA-256 다이제스트를 도출하여 위·변조를 엄격하게 차단.

---

## 4. 실제 테스트 실행 명령 및 결과

모든 테스트는 실제 터미널 환경에서 재실행되었으며, 통과/실패/건너뜀 수치는 실제 실행 결과와 100% 일치합니다.

| 테스트 스위트 | 실행 명령 | 통과 | 실패 | 건너뜀 | 비고 |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **신규 패키지 공유 종합 시험** | `python -B -m unittest discover -s tests -p "test_question_package_sharing.py"` | **13** | **0** | **0** | 7종 문항 4방향 왕복, 학생 격리/자동채점, 거부 정책, 연결형 불변성 회귀 시험 포함 (MockFirestore 기반) |
| **클라우드 확장 회귀 시험** | `python -B -m unittest discover -s tests -p "test_firebase_learning_extensions.py"` | **39** | **0** | **0** | 패키지 공유 디스패처, 연결형 ID 불변성 회귀 시험(07b), AI 약속, 음성 피드백 등 (MockFirestore 기반) |
| **문항 7종 도메인 회귀 시험** | `python -B -m unittest discover -s tests -p "test_essay_question_types.py"` | **31** | **0** | **0** | 도메인 검증, 프로젝션 소독, 자동 채점, SQLite 통합 워크플로 |
| **Stage 2 회귀 시험** | `python -B -m unittest discover -s tests -p "test_essay_stage2.py"` | **23** | **0** | **0** | 기존 패키지 내보내기/가져오기, 루브릭 검증, 로컬 SQLite 워크플로 |
| **브라우저/보안 회귀 시험** | `node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_game_hub.js tests/test_game_gateway.js` | **49** | **0** | **0** | UI 렌더링, 정답 비노출 소독, 웹소켓/게이트웨이 보안 |
| **Hosting 프리뷰 동기화** | `python -B scripts/firebase_prepare.py` | **성공** | - | - | 92개 파일 정적 에셋 준비 완료, `production_ready: false` 정상 유지 |

- **테스트 총합**: **155개 테스트 전체 통과 (Python 106개 + Node.js 49개, 0 failed, 0 error, 0 skipped)**
- **환경 차단 (Skipped/Blocked)**: 0건.

> **[중요] 에뮬레이터 실행 여부 구분**:
> 신규 클라우드 왕복 및 공유 패키지 시험(`test_question_package_sharing.py`, `test_firebase_learning_extensions.py`)은 격리된 인메모리 대역(`MockFirestore`, `MockIdentityService`, `MockAssessmentService`, `MockMaterialsService`) 환경에서 실행되었습니다.
> 실제 네트워크 포트 바인딩 및 백그라운드 Java 프로세스를 필요로 하는 Firebase Tools 로컬 에뮬레이터(`python -B scripts/firebase_local.py test`)와 명확히 구분되며, 이번 작업에서는 외부 자원이나 라이브 프로젝트 변경 없이 대역 기반으로 안전하게 100% 검증을 완료했습니다.

---

## 5. 화면 진입 및 재현 절차

1. **교사용 패키지 내보내기**:
   - 교사 로그인 후 `문제 보관함` -> 문제 우측의 `공유 패키지 내보내기` 클릭.
   - 드롭다운 목록에 각 문제의 문항 유형 라벨(`[서술형]`, `[진위형 (O/X)]`, `[선다형]`, `[연결형]`, `[배열형]`, `[단답형]`, `[괄호형 빈칸]`)이 배지로 표기됨을 확인.
   - 문제 선택 후 내보내기 시 `think-grow-package/v1` 규격의 JSON 파일이 다운로드됨.
2. **교사용 패키지 가져오기**:
   - `공유 패키지 가져오기` 클릭 후 JSON 파일 선택.
   - 가져오기 미리보기 모달에서 문항 유형 배지, 총 배점, 평가 루브릭 개수 확인.
   - `검토 완료 및 문제 보관함에 추가` 버튼 클릭 시 새 ID의 초안(Draft) 문제로 안전하게 저장됨.
3. **과제 배포 및 학생 풀이**:
   - 수입된 문제를 학급에 과제로 배포(`assignment`).
   - 학생 계정으로 접속 시 정답/해설/매칭 정답 쌍이 제거된 채 문항이 정상 노출됨.
   - 학생이 답안 제출 시 서버에서 자동으로 채점되어 교사용 채점 화면에 자동 채점 점수(Draft)로 표시됨.

---

## 6. 미확인 사항 및 인계

- **미확인 사항**:
  - 실제 운영 배포 및 라이브 Firebase 배포는 원칙에 따라 수행하지 않았습니다 (`production_ready: false` 유지).
- **인계 및 다음 단계**:
  - 클라우드 연결형 문항 검증 시 입력 패키지 불변성 보장, 상관된 ID 회귀 시험 2종 추가, `model_answer` 정책 차이 문서화, MockFirestore 실행 여부 명시가 완료되었습니다.
  - Git 커밋, 푸시, 브랜치 생성 및 라이브 Firebase 배포는 수행하지 않고 현재 상태에서 정지합니다. 최종 코드 검토 및 배포 판단은 Codex가 수행합니다.
