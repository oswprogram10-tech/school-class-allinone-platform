# B15 학생과 직접 대화하는 소크라테스식 AI 튜터 구현 기록 (2026-10-28)

## 1. 목적과 경계

B15는 교사가 활동 목적, 학습 주제, 최대 대화 턴 수(3~15턴, 기본 10턴)를 통제하고, 학생이 스스로 생각하여 문제를 해결할 수 있도록 **3단계 소크라테스식 발문 사다리**로 안내하는 학생 AI 튜터링 기능이다.

- **정답 대행 및 대리 작성 엄격 방지 (Anti-solution / Anti-ghostwriting)**:
  - 학생이 "정답 알려줘", "과제 대신 써줘", "답 뭐야" 등 직접적인 풀이나 정답을 요구하면 이를 거부하고, 문제의 조건이나 궁금한 점을 되묻는 생각 유도 질문으로 전환한다.
  - 3단계 소크라테스식 발문 사다리를 통해 사고 과정을 단계별로 지원한다:
    - 1단계 (1~2턴): 문제의 조건과 단서를 묻는 유도 질문
    - 2단계 (3~4턴): 단원에서 배운 핵심 개념과 원리를 상기시키는 단서 제공
    - 3단계 (5턴 이상): 구체적인 해결 전략과 절차를 스스로 정리하도록 유도
- **사후 이해도 성찰 (Post-Tutoring Reflection)**:
  - 대화 종료 시(또는 최대 턴 수 도달 시) 학생은 오늘 대화에서 새롭게 배운 점을 1~2문장의 '배움 성찰'로 작성하여 제출해야 세션이 완료된다.
  - 교사는 대화 내역 전체와 성찰을 함께 검토하여 학생의 실제 이해도를 확인하고 피드백 코멘트를 남길 수 있다.
- **개인정보 보호 및 모의 응답 우선 원칙**:
  - 학생의 실명, 학번, 학교명, 학급명 등 개인식별정보(PII)는 프롬프트와 외부 요청에서 일체 배제된다.
  - 사용자 승인 전에는 외부 유료 API나 실제 자격증명을 호출하지 않으며, 내장된 안전한 모의 소크라테스 튜터(`MockSocraticTutor`)로 동작한다.
- **교사 통제권 (Kill Switch 및 즉시 영구 삭제)**:
  - 교사는 진행 중인 튜터링 활동을 언제든지 일시 중지(`paused`)하거나 종료(`closed`)할 수 있으며, 이 경우 학생의 추가 질문 전송이 즉시 차단된다.
  - 대화 내역은 교사의 학습 검토 목적으로 학급 내 비공개 보존되며, 교사는 언제든지 특정 학생의 대화 기록을 **즉시 영구 삭제**할 수 있다.
- **AI 약속 게이트 (AI Promise Gate)**:
  - 학급 AI 약속(`classroomAiPromises`)을 확인·서약하지 않은 학생은 튜터 세션을 시작할 수 없다(`AI_PROMISE_REQUIRED`).
- **금지 기능 준수**:
  - 진단명, 우울/위험 점수, 자동 위기 감지, 긴급 알림은 일체 제작하지 않았다.

---

## 2. 사용자가 확정한 범위

| 항목 | 확정 결정 |
|---|---|
| **AI 제공자 연동 및 전송** | **교사 등록 키 기반 익명 전송 + 초기 모의 응답**: 학생 실명·학번·학교 정보를 일체 제외하고 익명 학습자 역할과 과제 주제, 대화 내용만 전송하며, 사용자 승인 전에는 외부 호출 없이 안전한 모의 튜터(Mock)로 동작 |
| **대화 기록 저장 및 보존** | **수업 확인용 세션 보존 (교사 검토 및 즉시 삭제 지원)**: 대화 기록(최대 10턴)을 학급 내 비공개 저장하여 교사가 학생의 이해 과정을 확인하며, 교사가 언제든 즉시 삭제 가능하고 학기 종료 시 파기됨 |
| **정답 대행 방지 및 발문** | **3단계 소크라테스식 발문 사다리 (Anti-solution)**: 질문 유도 → 개념 단서 제공 → 풀이 전략 제안 단계로 안내하며, 직접적인 정답 제공이나 과제 대리 작성을 엄격히 차단 |

---

## 3. 비교 참고 (구현 전 조사)

| 참고 프로젝트/서비스 | 확인 내용 | 생각쑥쑥 적용 / 배제 |
|---|---|---|
| [benrosche/socratic-tutor](https://github.com/benrosche/socratic-tutor) | Socratic 프로그래밍 튜터. 정답 누출 방지 escalation ladder 및 힌트 제공. | 힌트 단계적 심화(ladder) 패턴 참고. 스택이 달라 코드 미사용. |
| [junli-cuny/Socrates](https://github.com/junli-cuny/Socrates) | 학생이 자신의 생각을 먼저 적어야 AI 피드백을 언락하는 guardrail. | 질문 전 생각 유도 및 사후 성찰 제출 필수화 패턴 적용. |
| Khanmigo & SchoolAI | 초등 튜터링에서의 anti-solution 프롬프트 가드 및 교사용 모니터링 대시보드. | 정답 요구 시 차단 안내 및 교사 Kill Switch(일시중지/종료) 패턴 적용. |

---

## 4. 데이터 모델

| 컬렉션 | 문서 ID | 내용 |
|---|---|---|
| `aiTutoringActivities` | `{activity_id}` | 교사 개설 활동. 학급 ID, 교사 ID, 제목, 학습 주제, 안내, 최대 턴 수(3~15), 상태(`active`/`paused`/`closed`), revision |
| `aiTutoringSessions` | `{activity_id}__{student_id}` | 학생별 튜터링 세션. 학생 ID, 턴 수, 메시지 목록(`[{role, text, created_at}]`), 상태(`in_progress`/`completed`), 배움 성찰, 교사 검토 여부, 교사 코멘트, revision |

### 불변식 (Invariants)
1. **정답 대행 거부 불변식**: 학생 메시지에 정답 요구 키워드가 포함된 경우 정답 대신 스스로 생각하도록 유도하는 안내를 반환한다.
2. **턴 수 제한 불변식**: `turn_count >= max_turns`일 때 추가 질문은 `400 MAX_TURNS_REACHED`로 거부되고 성찰 작성으로 전환된다.
3. **학생 격리 불변식**: 학생 역할(`role == "student"`)은 오직 본인의 세션(`{activity_id}__{student_id}`)만 조회할 수 있으며, 타인의 세션 조회를 시도하면 `403 SESSION_ACCESS_DENIED`로 거부된다.
4. **AI 약속 선행 불변식**: `studentAiAcknowledgments`에 서약 기록이 없는 학생은 세션을 시작할 수 없다(`403 AI_PROMISE_REQUIRED`).
5. **교사 제어(Kill Switch) 불변식**: 활동이 `paused`이거나 `closed`인 경우 학생의 질문 전송이 즉시 차단된다.

---

## 5. API와 권한

| 액션 | HTTP | 역할/권한 | 설명 |
|---|---|---|---|
| `ai-tutoring-activities` | GET | 교사 (`read`) / 학생 (본인 학급) | 튜터링 활동 목록 조회 |
| `ai-tutoring-activity-detail` | GET | 교사 (`read`) / 학생 (본인 학급) | 활동 상세 및 세션 진행 요약 조회 |
| `ai-tutoring-activity-save` | POST | 교사 (`assign`) | 튜터링 활동 생성 또는 수정 (상태 변경: active/paused/closed) |
| `ai-tutoring-session-start` | POST | 학생 (본인 학급) | 세션 시작 및 환영 메시지 수신 (AI 약속 검증) |
| `ai-tutoring-chat` | POST | 학생 (본인 세션) | 질문 전송 및 소크라테스식 답변 수신 |
| `ai-tutoring-reflection-submit` | POST | 학생 (본인 세션) | 배움 성찰 제출 및 세션 완료 |
| `ai-tutoring-session-detail` | GET | 교사 (`analyze`) / 학생 (본인 세션) | 특정 학생의 전체 대화 및 성찰 조회 |
| `ai-tutoring-session-review` | POST | 교사 (`grade`) | 교사 검토 완료 표시 및 피드백 코멘트 저장 |
| `ai-tutoring-session-delete` | POST | 교사 (`assign`) | 학생 대화 기록 즉시 영구 삭제 |

---

## 6. 검증 결과

- **단위 테스트**: `tests/test_ai_tutoring.py` (13개 시나리오 100% 통과, 실행 시간 0.011s)
  1. 활동 생성, 유효성 검사, 턴 수 범위 제약 (`test_activity_creation_and_validation`)
  2. 활동 수정 시 revision 충돌 409 검증 (`test_activity_update_revision_conflict`)
  3. AI 약속 미확인 시 학생 접근 차단 검증 (`test_ai_promise_gate_blocks_unacknowledged_student`)
  4. 세션 시작 및 환영 메시지 수신 검증 (`test_session_start_and_welcome_message`)
  5. 1~3단계 소크라테스식 발문 사다리 진행 검증 (`test_socratic_ladder_step_1_2_3`)
  6. 정답 요구 시 정답 대행 거부 및 사고 유도 발문 검증 (`test_anti_solution_guardrail_demanding_answers`)
  7. 최대 대화 턴 수 도달 시 추가 대화 차단 (`test_max_turns_limit_enforced`)
  8. 배움 성찰 제출 및 세션 완료 전환 (`test_reflection_submission_and_completion`)
  9. 교사 대화 검토 및 피드백 코멘트 저장 (`test_teacher_review_and_feedback`)
  10. 교사 일시중지/종료 시 학생 대화 즉시 차단 (Kill Switch) (`test_teacher_kill_switch_pause_and_close`)
  11. 교사의 세션 즉시 영구 삭제 검증 (`test_immediate_deletion_by_teacher`)
  12. 학생 데이터 격리 및 타인 세션 열람 차단 검증 (`test_student_privacy_isolation`)
  13. `LearningExtensionsService` 디스패처 통합 검증 (`test_dispatcher_integration`)
- **전체 통합 회귀 테스트**:
  - `tests/test_ai_tutoring.py`: 13개 통과
  - `tests/test_adaptive_diagnostics.py`: 14개 통과
  - `tests/test_firebase_learning_extensions.py`: 58개 통과
- **정적 번들링 검증**: `scripts/firebase_prepare.py` 실행 완료 (333개 파일, 12,177,428 바이트).
