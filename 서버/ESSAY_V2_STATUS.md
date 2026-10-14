# 잔여 계획 v2.0 — 구현·검증·운영 상태

작성: 2026-10-14. 사용자 선택: OpenAI API, 교사 PC 학교 내부망, 실제 Sheets 기록 없음, 학교 보유/삭제/백업 정책 미정. 이 문서는 원래 v2.0 계획서를 대체하거나 실제 운영 승인을 선언하지 않는다.

## 구현 범위와 근거

| 계획 | 현재 상태 | 코드/검증 근거 또는 남은 조건 |
|---|---|---|
| R01 | P0 기준선 보존, 기존 검토 브랜치에 후속 반영 | 원격은 expected SHA로 갱신, tree 대조, force/main 변경 없음 |
| R02~05 | 이전 P0 구현 유지, P1 화면 확장 | essay.js, test_essay_polish.py, run_browser_35.js |
| R06 | 저장·세션·오프라인·충돌·중복 요청 자동 시험 | test_essay_workflow.py/test_essay_browser.js/Chromium. 실제 Wi-Fi·재시작 종합 시험 남음 |
| R07 | 코드 재발급/정지·교사 복구·세션 폐기 유지 | essay_service.py, P0 회귀. 학교 복구 담당자 지정 남음 |
| R08 | 요소명 CSV·한글/수식 방지 유지 | export_csv. 실제 Excel/한글 표시 수동 확인 남음 |
| R09 | 반응형·터치 에뮬레이션 자동 시험 | 실물 PC/스마트폰·크롬북/태블릿 결과는 미확인 |
| R10 | 실제 Chromium 독립 35세션 자동 시험·지연 측정 | 학교 Wi-Fi/35대·게임 병행·CPU/메모리·3초 전체 합격은 남음 |
| R11 | 4포트 직접 HTTPS·Secure·Origin·WSS/SSE 코드/시험 | classroom_tls.py/classroom_security.js. 실제 학교 인증서/각 기기 신뢰 남음 |
| R12 | 정책 안내/승인·열람/정정/삭제 요청·감사·비파괴 보관 | essay_features.py/essay-extra.js. 정책 미정, 영구 삭제 및 실제 적합성 승인 보류 |
| R13 | 읽기 전용 점검·새 파일 백업/복구/리허설·세션 폐기 | essay_ops.py/test_essay_operations.py. 학교 별도 보관·용량·실제 복구 리허설 남음 |
| R14 | 실제 이관 대상 없음 확인 | 이관/시트 쓰기 없음. 기존 Code.gs/원본 유지 |
| R15 | 필터/검색·템플릿·보관/복원·첨부 포함 문제 복제 | essay_features.py, essay.js |
| R16 | 개인 문구·공통 피드백 비공개 초안/중복 방지 | essay_features.py/common_feedback, essay-extra.js |
| R17 | 전체/학생별 허용·재채점 여부·차이 비교/공개 이력 | essay_features.py/retake/save/compare |
| R18 | 학생/학급/기간·요소 통계·성장·수준/피드백 분리 | statistics/essay-extra.js. 서로 다른 문제 난이도 동등화는 아님 |
| R19 | 서명/MIME/크기 제한·권한 첨부·스냅샷·DB 보존 | attachment* / test_essay_extensions.py |
| R20~22 | OpenAI 교사 검토형 초안/오개념/추천 코드·모의 응답 시험 | essay_ai.py, policy/preview/strict schema/idempotency/review. 키·모델·예산·실제 품질/비용 승인 남음 |
| R23 | 기존 초안 PR #1에 검토본 반영 | 최신 CI 후 검토. main 병합은 별도 승인 |
| R24 | 미실행 | 제한 학급 시범 운영·배포·운영 인수 승인 필요 |

## 데이터·기능 보존

SQLite 구조 4는 기존 표/원문을 삭제하지 않고 부가 표를 추가한다. 이전 구조는 업그레이드 직전 별도 고유 백업을 생성한다. 테스트는 이전 구조 2 합성 DB의 행/원문/평가와 백업 보존을 확인한다. 구조 4를 이전 코드로 직접 열지 않는다.
과제 스냅샷·최초 제출·수정 답안·채점/공개 이력, 기존 세 게임/미니게임·퀴즈·Code.gs를 보존한다. Sheets 이관·실제 DB 복구/삭제·외부 AI 호출은 실행하지 않았다.
미사용 원본 77개는 프로젝트 밖 outputs/미사용파일_보관_20261014_01에 해시와 함께 복구 보관했다. 영구 삭제하지 않았다. 기존 접속 HTML/배치 별칭은 유지한다. 복구함은 Git/공개 파일/패키지에 포함하지 않는다.

## 검증 기록과 해석

후속 로컬 테스트: 확장 기능 16건, 운영/복구 4건 성공. 전체 로컬 실행의 실제 HTTP/WS 연결은 환경의 WinError 10013/EACCES 제한 때문에 완료할 수 없다. 이 실패를 기능 성공으로 계산하지 않고 GitHub의 격리된 CI에서 동일 테스트를 실행한다.
현재 CI는 Python 전체 회귀, Node 기존 게임 보안/화면 로직, 실제 CA·호스트 검증 HTTPS/WSS/SSE, 실제 35 Chromium 세션 및 P1 사용자 흐름을 포함한다. 인증서·데이터·AI 응답은 합성/모의 자료만 사용한다. 최신 실행 URL/건수/측정은 PR #1의 결과와 작업 완료 보고서에 기록한다. 이전 P0 성공을 후속 코드 성공으로 대체하지 않는다.

## 아직 필요한 외부 조건

- 학교 확정 보유 기간·삭제 승인 담당자·백업 기간·동의/국외 AI 전송 절차 및 연락 창구
- 실제 LAN 주소/학교 승인 인증서, 각 기기 신뢰와 실제 암호화 접속/전체 게임
- PC·스마트폰 실물 시험과 학교 Wi-Fi 35명 성능, 가능한 크롬북/태블릿·3초 목표
- 저장소 밖 보호된 OpenAI API 키·명시적 모델·예산·교사 평가 기준으로 실제 품질 시험
- 운영 별도 백업/복구 리허설, PR 검토 후 main/배포/시범 수업 승인

정책 미정 상태는 삭제·외부 AI 전송 허가로 간주하지 않는다. OpenAI Docs에 따라 strict schema/store:false와 교사 검토 관문을 적용했지만 완전 익명화·0일 보관·AI 정확도를 보장하지 않는다. 운영 상세는 [ESSAY_OPERATIONS.md](ESSAY_OPERATIONS.md)를 참조한다.
