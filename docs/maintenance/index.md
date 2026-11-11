# 유지보수 기능 기준선

최근 작업과 실제 검증 범위: [안정화 후속 실행·검수 기록](stabilization-followup-2026-11-09.md), [1차 기록](stabilization-status-2026-11-09.md).

기준: 2026-11-09, HEAD `dcb1cbc736580bb5de5738b5ab13362d6049a668`과 당시 작업 트리의 [구조 안정화 감사](../architecture-stabilization-plan-2026-11-09.md). 이 문서는 탐색 지도이지 전체 기능의 시험 통과 인증이 아니다. 문서 작성 시 graphify 조회만으로 현재 코드를 완전히 검증한 것은 아니다. 변경 전 graphify 조회와 해당 구현·계약을 다시 확인하고 카드의 검토 기준을 갱신한다. 실제 운영 상태는 확인하지 않았다.

저장 위치(2026-11-11, W5): 이 폴더의 문서와 [구조 안정화 감사](../architecture-stabilization-plan-2026-11-09.md)는 처음에 원래 작업 폴더에만 있었고 W5에서 main에 올렸다. 카드·기록이 링크한 셀 보고서와 실행 결과도 함께 올렸다. 그 보고서 안에서 다시 가리키는 실행 증거 일부(git에서 제외된 로그, `STAB-W0C` 세부 증거)와 W3·W4 셀 보고서는 원래 작업 폴더에만 있다. 앞으로 카드와 index는 저장소 안의 이 파일을 고친다.

2026-11-10 갱신: [문항 규칙](modules/assessment-rules.md), [화면](modules/shell-navigation.md), [패키징](modules/packaging.md) 카드는 main `f5c414f2a0243e0932d38145f09b287614163974` 기준이다(PR #10, #13, #11 W1, #12 W2, #14 병합 후 Classroom CI #84 통과). [학습 서비스](modules/learning-services.md) 카드의 W3 기록은 W3 5단계 병합 후 main `0368e41716abdfdbb59f4bd1a915f6a7e6d754e5`까지다(PR #15 그래프 갱신, #16 W3 응답 분석 분리 — Classroom run `42776620181`·Firebase run `42776620314` 통과, #17 W3 공유 문제·패키지·루브릭 분리 — Classroom run `42792575432`·Firebase run `42792575976` 통과, #18 W3 수업 흐름 판단 분리 — Classroom run `42843602328`·Firebase run `42843602507` 통과, #19 W3 도움 요청 규칙 분리 — Classroom run `42872510682`·Firebase run `42872511354` 통과, #20 W3 성찰 요약·지원 프로필 분리 — Classroom run `42898687506`·Firebase run `42898687479` 통과). [학습 서비스](modules/learning-services.md)·[게임](modules/game-runtime.md) 카드는 W4 정리 병합 후 main `68c0cf64d600c85a4636b5ddbdbb4e46166d2ffe` 기준이다(PR #21 `game_module` 제거: Classroom run `42909767871`, Firebase run `42909768076` 통과. PR #22 EduRunner 사본 시험·명부·응답 분석·AI 문항 정규화 공유: Classroom run `42932233846`, Firebase run `42932233633` 통과). [게임](modules/game-runtime.md) 카드는 이어서 main `586cdb4b3cf2e832fe77d17244c5634cb2bd773b` 기준이다(PR #23 정적 게임 엔트리 누락 시 `missing_entry`: Classroom run `42957652084`, Firebase run `42957652086` 통과. PR #24 옛 EduRunner 사본 제거: Classroom run `42968536948`, Firebase run `42968536687` 통과). 그 뒤 PR #25(그래프 갱신만, 코드 변경 없음: Classroom run `42976029286`, Firebase run `42976029379` 통과)로 main은 `4d57419b`이다. 문항 규칙·패키징 카드는 학교 패키지 공유 파일 행만 W4에 맞춰 고쳤다. 나머지 카드는 위 2026-11-09 기준 그대로다.

확정 기준(2026-11-10): main `f5c414f2a0243e0932d38145f09b287614163974`. Classroom run `42739181259`(#84, push) 성공. Firebase run `42742126406`(#31, 수동 실행) 성공, `local-cloud-checks`·`container-smoke` 각각 통과. 4.1 패키지는 #84의 `think-grow-4.1-package` artifact `13728588159`: `think-grow-4.1.zip`, SHA-256 `ce78da17b1a3903a6795fe8df79b3167a9d4054fddbdbb7b5f1995e46d6f8866`, 파일 801개. 빌드 출력의 manifest `commit`이 위 main SHA와 같다(artifact를 내려받아 대조하지는 않음). 파일 수는 W0 기준 797개에서 `cloud/__init__.py`, `cloud/question_types.py`, `서버/essay_bundle_manifest.py`, `학생용_프로그램/essay-picture-password.js` 4개가 늘었다.

| 기능 / 역할 | 로컬 교사·학생 | 온라인 교사·학생 | 오프라인 / 제한 | 먼저 볼 카드 |
|---|---|---|---|---|
| 평가 문항·배포·답안·채점 | 교사 작성·배포·채점·공개, 학생 작성·제출·확인 | 핵심 평가 제공, 로컬 전체와 동일하다고 가정하지 않음 | 학생 기기 보관·복구는 조건부, 동기화·충돌 확인 필요 | [문항 규칙](modules/assessment-rules.md), [화면](modules/shell-navigation.md) |
| 학습 확장·학급 도구 | 역할별 기존 서비스 | 역할별 기존 action·서비스 | 기능별 가능 범위 미확인; 서버 권한·연결을 전제하는 작업을 오프라인 가능으로 간주하지 않음 | [학습 서비스](modules/learning-services.md) |
| 게임 | 교사 관제·학생 인증 게이트웨이 | 별도 온라인 게임 경계 | 게임별 실행·연결 의존; 일괄 오프라인 보장 없음 | [게임](modules/game-runtime.md) |
| 이관·백업·복구 | 로컬 자료·백업 경계 | 명시적 계정 연결·검토·확정 이관 | 자동 이관 없음; 실패·재시도와 충돌을 보존 | [학습 서비스](modules/learning-services.md), [패키징](modules/packaging.md) |
| 독립 앱 B21/B22 | 별도 앱 계약 | B22 교사·학생, B21 학교 관리자에게 표시 | 실제 학교 관리자·학생 로그인은 README에서 미검증 | [앱 연동 계약](../app-integration-contract.md) |

근거: [README 기능·실행·제한](../../README.md), [감사 §3, §8](../architecture-stabilization-plan-2026-11-09.md), [온라인 범위](../../cloud/README.md). 역할 표시와 인가는 별도다. 각 기능의 서버 측 역할·학급·소유권 검사 및 오류 계약을 구현과 시험에서 확인한다. OCR·실제 기기·학교 Wi-Fi 등 현장 제한도 README를 따른다.

작업 순서: 카드 → graphify query/path → 해당 구현과 계약·시험만 읽기 → 승인된 변경 → 관련 검사 → 코드 변경 시 graphify 갱신 → 카드 갱신. 다른 영역으로 확장할 때는 영향과 이유를 기록한다. 검사의 조건·결과는 [검증 안내](validation.md), 병합·릴리스는 [병합과 릴리스](merge-release.md)를 확인한다. W1(문항 규칙 단일 원본)과 W2(번들 순서·화면 전환·그림 비밀번호 화면 분리)는 2026-11-10 병합됐다. W3 첫 단계(응답 분석을 `cloud/learning_analysis.py`로 분리)와 2단계(공유 문제·패키지·루브릭 변환을 `cloud/problem_packages.py`로 분리)도 같은 날 병합됐고, 3단계(수업 흐름의 순수 판단을 `cloud/lesson_flows.py`로 분리)와 4단계(도움 요청 규칙을 `cloud/help_requests.py`로 분리)는 2026-11-11 병합됐다. 다음 단계(W3~W5)는 인수인계 문서 순서를 따른다.
