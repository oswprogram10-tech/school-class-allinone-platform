# B14 성취기준 연계 적응형 진단·개인 학습 경로 구현 기록 (2026-10-28)

## 1. 목적과 경계

B14는 교육과정 성취기준과 문항별 난이도(1~3단계: 기초·기본·심화)를 바탕으로 진단 평가를 실시하고, 학생 응답에 따른 **성취기준별 관찰 근거와 추천 배움 단계(보충/심화)**를 도출하되, **교사가 반드시 사전 검토·승인(Teacher Gate)**해야 학생에게 개별 과제가 배정되는 적응형 학습 경로 지원 기능이다.

- **성취기준·선수개념 기반 규칙형 분기**:
  - 문항 정답률 하나나 클릭 수, 체류 시간만으로 학생의 능력을 확정하지 않는다(C03 준수).
  - 성취기준별 관찰 근거(문항 정답/오답, 학생의 '도움 요청(□)' 성찰 등)를 바탕으로, 선수 개념 보충(기초) 또는 심화 탐구(심화)를 추천한다.
  - 추천 이유를 교사와 학생에게 100% 투명하게 서술형 근거로 제공한다.
- **교사 사전 승인 필수 (Teacher Gate)**:
  - 진단 완료 시 시스템은 추천 단계와 근거를 도출하여 '대기(pending)' 상태로 둔다.
  - 교사가 추천을 확인하고 [승인], [문제 변경], [제외/해제] 결정을 내리기 전까지는 학생에게 개별 과제가 배정되지 않는다.
  - 학생을 고정된 수준별 그룹(우열반 등)에 자동 배치하거나 서열화하지 않는다.
- **중립적 개념 중심 학생 경험**:
  - 학생 화면에는 상/중/하, 수준별 그룹, 백분위, 타 학생과의 비교를 일체 표시하지 않는다.
  - "성취기준별 개념 다지기", "다음에 풀어볼 배움 활동" 등 중립적·성장 지향적 표현만 사용한다.
  - 학생 API는 오직 본인의 진단 상태와 승인된 다음 배움 활동만 반환하며 타 학생 데이터는 원천 차단된다.
- **실제 학생 데이터 비접근 및 격리**:
  - 실제 학생·보호자·운영 데이터에는 접근하지 않으며, 합성 데이터 및 인메모리 에뮬레이터 환경에서만 검증한다.

---

## 2. 사용자가 확정한 범위

| 항목 | 확정 결정 |
|---|---|
| **분기 및 추천 모델** | **성취기준·선수개념 규칙 기반 분기**: 문항별 성취기준과 난이도(기초·기본·심화) 근거에 따라 보충 또는 심화 추천 경로를 제시하고, 추천 이유를 100% 투명하게 교사와 학생에게 설명 |
| **교사 개입 방식** | **교사 사전 승인 필수 (Teacher Gate)**: 진단 완료 후 추천 경로와 근거가 교사에게 먼저 제시되며, 교사가 검토·수정·승인해야 학생에게 다음 개별 과제가 활성화됨 |
| **학생 화면 표현** | **중립적 개념 중심 안내**: '성취기준별 개념 다지기' 등 배움 내용 중심으로 안내하며, 수준(상/중/하)·점수·비교 표기를 완전히 배제 |

---

## 3. 비교 참고 (구현 전 조사)

| 참고 프로젝트/서비스 | 확인 내용 | 생각쑥쑥 적용 / 배제 |
|---|---|---|
| [CAHLR/pyBKT](https://github.com/CAHLR/pyBKT) (MIT) | UC 버클리의 Bayesian Knowledge Tracing 라이브러리. 잠재 숙달 확률 추정 및 적응형 테스트. | 확률적 은닉 마르코프 모델은 많은 연속 문항 수를 요구하고 초등 교실에서 교사·학생에게 "왜 이 과제가 배정되었는가"를 직관적으로 설명하기 어려움. B14에서는 **성취기준·선수개념 명시적 규칙 그래프** 방식을 적용. |
| [bkshgtm/PersonalizedAdaptiveLearning](https://github.com/bkshgtm/PersonalizedAdaptiveLearning) | Django 기반 개인화 적응형 학습. 동적 지식 그래프와 커리큘럼 경로 매핑. | 선수 지식 그래프와 커리큘럼 노드 연결 구조 아이디어 참고. 소스 코드는 스택이 달라 미사용. |
| IXL Analytics & DreamBox Math | 학생 응답 분석 및 맞춤형 추천. | 관찰된 근거 중심 추천 UX 참고. 그러나 자동 고정 트랙 배치는 **배제**하고 교사 사전 승인 게이트를 엄격히 적용. |
| Singapore SLS (Student Learning Space) | 성취기준 연계 형성평가 및 적응형 추천. | 개념 중심 표현 및 성취기준 기반 진단 리포트 패턴 참고. |

---

## 4. 데이터 모델

Firestore 컬렉션 3개로 구성된다:

| 컬렉션 | 문서 ID | 내용 |
|---|---|---|
| `adaptiveDiagnosticPaths` | `{path_id}` | 교사 작성 진단 경로. 성취기준 목록, 진단 문항 목록, 보충 노드 매핑, 심화 노드 매핑, revision, 생성·수정 시각 |
| `adaptivePathRuns` | `{class_id}__{path_id}` | 학급별 진단 실행 상태, 교사 ID, 상태(`active`), 생성·수정 시각 |
| `adaptiveStudentProgress` | `{class_id}__{path_id}__{student_id}` | 학생별 진단 진행 상태, 성취기준별 관찰 근거, 추천 다음 단계(`target_type`, `suggested_problem_id`, `reason`), 교사 결정(`status: pending/approved/modified/dismissed`, `assigned_problem_id`, `assigned_assignment_id`, `teacher_note`), revision |

### 불변식 (Invariants)
1. **Teacher Gate 불변식**: `adaptiveStudentProgress.teacher_decision.status`가 `approved` 또는 `modified`로 전환되지 않는 한, 개별 과제(`assignments`) 문서는 생성되지 않는다.
2. **학생 격리 불변식**: 학생 역할(`role == "student"`) 요청 시, `adaptive-path-state`는 반드시 요청자 본인의 문서(`{class_id}__{path_id}__{student_id}`)만 읽고 반환하며, 타 학생의 데이터, 학급 통계, 등수, 백분위는 응답 객체에 일체 포함되지 않는다.
3. **낙관적 동시성 불변식**: 경로 수정 및 교사 결정 시 클라이언트가 제시한 `expected_revision`이 저장된 문서의 `revision`과 일치해야 하며, 불일치 시 `409 ADAPTIVE_REVISION_CONFLICT`를 반환한다.
4. **투명한 사유 불변식**: 추천 생성 시 난이도/정답 수치만 제공하는 것이 아니라, 성취기준 코드와 노드 제목을 포함하는 사람이 읽을 수 있는 서술형 추천 사유(`reason`)를 생성한다.

---

## 5. API와 권한

기존 학습 확장 라우터(`/api/essay/*`)에 안전하게 등록되었다.

| 액션 | HTTP 방식 | 역할/권한 | 설명 |
|---|---|---|---|
| `adaptive-paths` | GET | 교사 (`read`) | 본인이 작성한 진단 경로 목록 조회 |
| `adaptive-path-detail` | GET | 교사 (`read`) | 진단 경로 상세 및 성취기준/노드 구성 조회 |
| `adaptive-path-state` | GET | 교사 (`analyze`) / 학생 (본인 학급) | 교사는 학급 전체 학생의 진단 현황·근거·추천·결정 조회, 학생은 본인의 개념 진도 및 승인된 과제만 조회 |
| `adaptive-path-save` | POST | 교사 (작성자) | 진단 경로 생성 또는 수정 (낙관적 락 검사) |
| `adaptive-path-launch` | POST | 교사 (`assign`) | 학급에 진단 경로 시작 및 진단 평가 과제 일괄 배포 |
| `adaptive-path-sync` | POST | 교사 (`assign`/`analyze`) | 학생 진단 응답 기반 성취기준 관찰 근거 및 추천 경로 산출 |
| `adaptive-path-decide` | POST | 교사 (`assign`) | 추천 경로 승인(`approve`), 문제 변경(`modify`), 제외(`dismiss`) 및 개별 과제 배정 |

---

## 6. 검증 결과

- **단위 테스트**: `tests/test_adaptive_diagnostics.py` (14개 시나리오 100% 통과, 실행 시간 0.018s)
  1. 진단 경로 작성 및 성취기준/노드 검증 (`test_path_authoring_and_validation`)
  2. 잘못된 입력(빈 제목, 빈 성취기준, 미존재 문제) 차단 (`test_path_validation_errors`)
  3. 경로 수정 시 revision 충돌 409 검증 (`test_path_update_revision_conflict`)
  4. 학급 진단 개시 및 진단 과제 배정 (`test_launch_run_and_diagnostic_assignments`)
  5. 성취기준 기반 보충 분기 추천 및 **Teacher Gate 대기 상태 유지, 과제 미생성 검증** (`test_sync_evaluations_remedial_branching_and_teacher_gate`)
  6. 성취기준 충족 시 심화 분기 추천 (`test_sync_evaluations_advanced_branching`)
  7. 교사 승인(`approve`) 시 개별 맞춤 과제 즉시 생성 검증 (`test_teacher_gate_approve_flow`)
  8. 교사 문제 변경(`modify`) 시 변경된 문제로 개별 과제 생성 (`test_teacher_gate_modify_custom_problem`)
  9. 교사 제외(`dismiss`) 시 과제 미생성 및 제외 처리 (`test_teacher_gate_dismiss_flow`)
  10. 교사 결정 시 revision 충돌 409 검증 (`test_decision_revision_conflict`)
  11. 학생 조회 시 본인 데이터만 노출 및 중립적 개념 안내 검증 (`test_student_state_privacy_and_neutral_framing`)
  12. 교사/학생 권한 경계 및 타 학급/타 교사 접근 차단 (`test_permission_boundaries`)
  13. 감사 로그(`auditLogs`) 기록 확인 (`test_audit_logs_recorded`)
  14. `LearningExtensionsService` read/write 디스패처 통합 검증 (`test_learning_extensions_dispatcher_integration`)
- **기존 테스트 회귀 점검**: `tests/test_firebase_learning_extensions.py` (58개 테스트 전원 통과)
- **번들링 검증**: `python -B scripts/firebase_prepare.py` 실행 완료 (332개 파일, 12,119,861 바이트 정상 번들링)

---

## 7. 미완료 사항 및 운영상 제한

- **자동 채점이 지원되지 않는 서술형 문항**: 교사의 서술형 채점 결과(`gradingResults`)가 등록되기 전까지는 진단 동기화 시 '응답 대기'로 처리된다.
- **외부 LMS 연동 없음**: LTI, SCORM 등 외부 LMS로의 적응형 진단 결과 전송은 포함하지 않으며 생각쑥쑥 플랫폼 내부 학급 과제로만 연동된다.
- **라이브 Firebase 배포**: 본 작업은 로컬 인메모리 합성 데이터 검증으로 진행되었으며, 운영 환경 배포는 사용자 요청 전까지 수행하지 않는다.
