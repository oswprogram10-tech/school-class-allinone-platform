# LANRM-2c 온라인 개별 연장·묶음 문항 이동 고치기 (S) — 카드 (2026-12-09)

- 출처: LANRM-2b(`task/LANRM-2b`)에서 35대 브라우저 실행기를 온라인 구성으로 옮기다 찾은 온라인판 문제 두 개. 교실 PC판에서는 되던 기능이다.
- 이 카드가 `main`에 병합되기 전에는 LANRM-2b의 `run_browser_35.js`가 이 두 확인에서 실패한다(CI `Classroom and essay regression`). **LANRM-2b PR보다 먼저 병합**하거나, 같은 차례에 띄운 뒤 LANRM-2b를 이 카드 뒤의 `main`에 맞춘다.
- 계획 문서(`task/LAN-REMOVE-plan`의 `docs/design/lan-removal-and-offline-app-restart-plan-2026-12-09.md`) 3절에 옮겨 넣을 카드 원문이다.

## 무엇이 잘못됐나

1. **마감된 과제에 개별 연장을 줘도 학생이 답을 쓸 수 없다.**
   - 학생 화면 `학생용_프로그램/essay-student-answer.js` 394줄은 `detail.assignment.status==='closed'&&!detail.assignment.deadline_extended`이면 입력 칸을 잠근다.
   - 교실 PC판 서버는 `deadline_extended`를 보냈다(`서버/essay_service.py` 1008줄: 개별 마감일이 있고 지금이 그 전이면 true).
   - 온라인 서버 `cloud/assessment_data.py` `get_assignment_detail`(847줄~, 예외 처리 896~908줄)은 `has_extension`·`original_due_at`·`exception`만 보내고 `deadline_extended`는 보내지 않는다.
   - 서버 저장은 이미 연장을 인정한다(`_answer_submit_window` 1261줄~; `tests/test_firebase_assessment_data.py` 943~952줄 부근 "The student may submit to A"). 막히는 곳은 화면 잠금뿐이다.
2. **두 문항 묶음이 1문항으로 보이고 이전·다음 문제 단추가 없다.**
   - 학생 화면 489~490줄은 `detail.navigation`(`[{assignment_id, position}]`)으로 "전체 N문항 · 현재 n번"과 이전·다음 단추를 만든다. 없으면 1문항으로 그린다.
   - 교실 PC판 서버는 `navigation`을 보냈다(`서버/essay_service.py` 1009~1010줄, 묶음 순서대로, 묶음이 아니면 자기 하나).
   - 온라인 서버는 묶음 과제마다 `bundle_id`·`bundle_index`를 저장하지만(`_build_bundle_assignment_docs` 603~631줄) `detail` 응답에 `navigation`이 없다.

## 고칠 것 (서버만)

1. `cloud/assessment_data.py` `get_assignment_detail`:
   - 개별 예외의 `due_at`이 있고 지금이 그 전이면 `a_clean["deadline_extended"] = True`, 아니면 `False`. 교실 PC판과 같은 규칙. 기존 `has_extension`·`original_due_at`·`exception`은 그대로 둔다(`학생용_프로그램/essay-offline.js` 212줄과 기존 시험이 쓴다).
   - 응답에 `"navigation"`을 더한다. 과제에 `bundle_id`가 있으면 같은 `bundle_id`의 과제 중 **이 학생이 열 수 있는 것만**(같은 학급, `student_id`가 없거나 이 학생, 학생이 여는 상태 — `_authorize_student_assignment`와 같은 기준) `bundle_index` 순서로 `[{"assignment_id", "position"}]`. 묶음이 아니면 `[{"assignment_id": 자기, "position": 0}]`. 같은 묶음 조회는 1662줄처럼 `where("bundle_id", "==", …)` 하나로 한다(새 색인 없이).
2. 시험 `tests/test_firebase_assessment_data.py`(기존 연장 시험 옆):
   - 앞으로의 개별 마감일 → `deadline_extended` true, 지난 마감일·예외 없음 → false.
   - 2문항 묶음 → 두 과제의 `navigation`이 같은 순서로 2개, 다른 학생 대상 과제는 들어가지 않음, 묶음 아닌 과제 → 자기 하나.

화면 원본(`학생용_프로그램/`, `교사용_프로그램/`, `cloud/site/`)은 고치지 않는다. 서버가 교실 PC판과 같은 이름으로 보내면 지금 화면이 그대로 동작하고, Hosting 결과도 바뀌지 않는다.

## 완료 조건

- `python -B -m unittest tests.test_firebase_assessment_data tests.test_firebase_learning_extensions tests.test_firebase_foundation` 통과.
- `python -B scripts/firebase_prepare.py` 결과(`dist/firebase/hosting`·`games-hosting` 파일 목록과 SHA-256)가 카드 전과 같다.
- `task/LANRM-2b`의 `node tests/run_browser_35.js`를 이 카드 위에서 돌리면 `failedChecks`가 비고 `"passed": true`(지금은 17단계 통과 뒤 `closed assignment individual extension`, `ordered multi-question navigation` 두 개만 실패).
- 합성 자료만 쓴다.

## 건드리지 말 것

- 화면 원본 파일, `tests/run_*_browser.js`·`tests/online_browser_stack.js`(LANRM-2b), `서버/`, `scripts/firebase_prepare.py`, 게임 시험, 배포, `.env`·키·DB·학생/교사 기록.
- 파일이 LANRM-1(`firebase_prepare.py`·에세이 묶음 목록·에세이 시험), LANRM-2a(게임 서명·게임 시험·`ws`), LANRM-2b(브라우저 실행기 4개·CI)와 겹치지 않는다.

## 이 카드에 넣지 않은 것 (사용자 판단 필요)

- 온라인 답안 저장(`save_answer`, 1067줄~)은 일반 저장의 `request_id`를 기억하지 않는다(교실 PC판은 같은 요청을 다시 보내면 같은 영수증을 돌려줬다). 그래서 응답이 사라진 뒤 다시 보내거나, 다시 연결될 때 자동 저장과 오프라인 보관본 재전송이 겹치면 "다른 창에서 답안이 변경되었습니다"(409)로 거절되고, 기기 보관본이 남아 충돌 알림이 뜬다. 답안은 한 번만 저장되고 잃지 않는다. LANRM-2b 실행기는 이 동작에 맞춰 확인하도록 해 두었다. 고칠지 정하면 별도 카드로 한다.
