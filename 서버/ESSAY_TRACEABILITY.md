# 명세서 v1.0 구현 추적표

“구현”은 코드가 추가되었다는 의미다. 실제 브라우저·학교 네트워크 검증이 완료되었다는 뜻은 아니다.
P1 일부가 구현되어도 P1 전체 완료로 표시하지 않는다.

| ID | 현재 구현 | 근거 |
|---|---|---|
| T01 | 실제 학급 학생 수·과제별 제출 대상 집계 분리, 필터 이동·과제 상태 표시 | 학생용_프로그램/essay.js dashboard |
| T02 | 학급 생성·학생 등록·정보 수정·접속 코드 | essay.js classView, 서버/essay_service.py |
| T03 | 문제 목록·검색·복제·수정. 삭제는 보존 정책 확정 후 | essay.js problemView |
| T04 | 서버 임시저장·복원, 수준별 판단 근거, 교사용 메모·힌트 공개·글자 수 제한·저장 후 배포. 첨부 P1 | essay.js problemView |
| T05 | 전체/개별 배포, 임시저장·배포예정·진행·마감·종료, 여러 문항과 순서 | essay.js assignmentView |
| T06 | 제출·채점 상태 필터·이름/번호 검색·기한 연장·CSV. 8초 간격 자동 갱신 (입력 중 제외) | essay.js openReport |
| T07 | 직접 채점·범위 검증·합산·임시저장·피드백·공개·이력 조회·이전/다음 학생·이동 전 저장 | essay.js gradeView |
| T08 | 학습 이력 제공. 역량 성장 그래프·통계 P1/P2 | 서버/essay_service.py detail |
| T09 | CSV·비밀번호 변경·복구 코드·세션 폐기. 개인정보 삭제 정책 UI 후속 | essay.js recordsView |
| S01 | 전체·오늘·진행 중·완료 필터와 과제/답안/채점 상태 | essay.js studentHome |
| S02 | 문제·힌트·답안·글자 수·5초/30초 저장·확인 제출·복원 | essay.js studentAnswer |
| S03 | 공개한 본인 항목별 점수/수준/피드백 | essay_service.py detail |
| S04 | 최초·수정 제출 원문 및 해당 버전의 공개 피드백 조회 | essay.js studentAnswer |
| FR01 | 독립 계정·학생 코드·세션 쿠키·서버 역할 검증 | essay_service.py login/authenticate |
| FR02 | 학급명·학년·반·담당 교사 | new_class |
| FR03 | 학생·학급 소속·개별 접속 정보 | student |
| FR04 | 담당 학생 이름·번호 수정 | student |
| FR05 | 제목·교과·단원·질문 저장 | problem |
| FR06 | 수정 시 새 버전, 복제 | problem |
| FR07 | 요소·배점·판단 근거, 점수/수준/피드백 평가 | problem/grade |
| FR08 | 전체 학급 또는 학생별 배정 | assignment |
| FR09 | 시작·마감·늦은 제출 설정 | assignment/save |
| FR10 | 본인에게 배정한 과제만 반환 | assignments/assigned |
| FR11 | 서술형 텍스트, 원문 보존 | save |
| FR12 | 5초 지연/30초 주기 서버 저장·복원·실패/재시도 | essay.js studentAnswer |
| FR13 | 확인·시각·버전·중복 방지·수정 잠금 | save + essay_receipts |
| FR14 | 미시작 포함 대상 학생별 제출 상태 | submissions |
| FR15 | 항목 점수·합산·임시저장·확정·변경 이력 | grade |
| FR16 | 학생별 교사 피드백 | grade/feedback |
| FR17 | 별도 공개 승인·서버 응답 필터 | publish/detail |
| FR18 | 과제별 영구 답안·평가·버전 기록 | SQLite + detail |
| FR19 | 학급별 답안·결과 CSV | export_csv |
| FR20 | 제목·학년·교과·단원 검색. 고급 분류 후속 P1 | problemView |
| FR21 | 미구현 P1 | 후속 |
| FR22 | 학생별 재제출 허용·원문 보존. 과제 전체 일괄 허용 후속 P1 | exception/save |
| FR23 | 버전별 원문 조회. 나란히 차이 강조 후속 P1 | detail/history |
| FR24 | 제출 집계만 제공. 학습 점수·역량 통계 P1 | dashboard |
| FR25 | 미구현 P1 | 후속 |
| FR26 | 새 경로 미구현 P2. 기존 Code.gs 보존 | 교사용_프로그램/Code.gs |
| FR27 | 미구현 P2 | 후속 |
| FR28 | 미구현 P2 | 후속 |

## 수용 테스트

| ID | 자동화 근거 | 남은 검증 |
|---|---|---|
| AT01 | test_AT01_classes_students_and_corrections | 브라우저 화면 |
| AT02 | test_AT02_targeted_assignments_and_membership | 배정 화면 |
| AT03 | test_AT03_draft_restores_after_restart + 35개 실제 Chromium 세션 저장/새로고침 복원, 세션 쿠키 제거 후 재로그인 | 실물 기기 |
| AT04 | test_AT04_duplicate_submit_and_write_after_submit | 최종 확인 UI |
| AT05 | test_AT05_roster_includes_nonstarters | 제출 현황 UI |
| AT06 | test_AT06_scores_are_integers_within_ranges | 채점 UI |
| AT07 | test_AT07_AT08_publication_and_correction_hide_old_result + 실제 HTTP 공개 전/후 학생 화면 | 교사 채점 UI 전체 흐름·실물 기기 |
| AT08 | 위 테스트 및 AT09 + 서로 다른 독립 Chromium 학생 세션의 공개 범위 | 실물 기기 |
| AT09 | test_AT09_teacher_and_student_access_is_scoped + HTTP 세션 위조 테스트 | 실제 네트워크 |
| AT10 | test_AT10_csv_escapes_formulas_and_contains_results | Excel/한글 CSV 표시 |
| AT11 | test_AT11_conflict_is_recoverable_and_preserves_first_save + Node 저장 오류/재시도 + Chromium 오프라인/두 탭 충돌/재로그인 | 실물 Wi-Fi 단절, 서버 재시작과 응답 유실의 종합 시험 |
| AT12 | test_AT12_35_parallel_service_submissions + run_browser_35.js의 35개 독립 세션·실제 HTTP/SQLite 저장·제출·지연 측정 | 학교 Wi-Fi·35대 실물·게임 병행·CPU/메모리, 동시 로그인 진입 성능 |

2026-10-14 CI: Python 45건·Node 14건과 실제 Chromium 기능 시험 통과.
증거·측정 정의·남은 범위는 [ESSAY_P0_TEST_RESULTS.md](ESSAY_P0_TEST_RESULTS.md)를 참조한다.
10번째 P0 보완 단위 테스트는 이전 버전 2 구조의 합성 DB에서 기존 행/원문/평가·업그레이드 전 백업 보존을 확인한다.
기능 시험 성공과 3초 성능 합격은 별개이며, 실물 화면 시험은 아직 완료하지 않았다.

기존 인증·경로·게임·WebSocket 테스트는 삭제하지 않고 유지한다.
MVP의 수업 운영 최종 승인은 실제 브라우저와 학교 네트워크에서 위 검증을 마친 뒤 판단해야 한다.
