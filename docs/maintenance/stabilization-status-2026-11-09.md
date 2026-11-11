# 안정화 1차 실행·검수 기록

이 문서는 1차 실행 당시의 기록이다. 이후 수정과 재검증은 [후속 기록](stabilization-followup-2026-11-09.md)을 확인한다.

기준 HEAD: `dcb1cbc736580bb5de5738b5ab13362d6049a668`. 아래 변경은 작업 트리에 있으며 원격 CI 성공 또는 배포 완료를 뜻하지 않는다. 사용자 요청에 따라 Codex 네이티브 **Terra 6.1 High** 에이전트 3개가 분담했고 총괄이 범위·diff·실행 결과를 검수했다. OpenCode runner는 사용하지 않았다.

## 확인하고 수정한 문제

- 학생 로그인: `student-launch.js`가 보조 보기 버튼을 앞에 삽입한 뒤, `essay.js`의 초기화가 첫 버튼만 활성화했다. 실제 제출 버튼이 disabled로 남는 현상을 브라우저에서 재현했다. 제출 용도의 버튼을 명시적으로 활성화하도록 수정했다. 앞에 보조 버튼이 있어도 제출 버튼이 활성화되는 회귀를 추가했다.
- 교사 메뉴 검사: 도구 패널로 이동하며 하향 스크롤하면 대시보드 메뉴가 화면 밖으로 숨겨진다. 테스트가 사용자처럼 Home 키로 돌아와 메뉴 노출을 기다리도록 수정했다. 기존 메뉴 닫힘·inert·focus·짧은 화면 스크롤 검증은 보존했다.
- 로그인·화면 진입 검사: 보조 버튼 추가 이후의 모호한 선택자를 수정하고 학생 Metro 시작화면에서 과제 목록으로 들어가는 실제 경로를 사용한다. 교육과정 검사는 설정 저장 완료 이후에 이동하고 현재 문제 행의 수정 버튼을 사용한다.
- 후속 runner 4개에 기존 기본값을 유지하는 `TEST_RESULT_DIRECTORY`를 적용했다. 이번 결과는 새 `.mece/runs/` 하위에 기록해 기존 증거를 보존한다.

제품 변경은 [essay.js](../../학생용_프로그램/essay.js)의 인증 폼 활성화에 한정한다. DB·인증 계약·기능 모듈·배포 설정을 변경하지 않았다. 새로운 패키지는 설치하지 않았다.

## 직접 확인한 결과

로컬: Windows, Node 24.16.0, Python 3.12.9, Codex 번들 Playwright 1.62.1, Chrome 157.0.8103.38. CI의 Linux·Playwright 1.64.0 환경과 구분한다. 샌드박스에서 loopback 접속이 차단되어 허용된 외부 실행 환경에서 합성 데이터·격리 프로필로 확인했다.

| 검사 | 결과 | 근거 / 한계 |
|---|---|---|
| 원본 browser35 | 기존 CI와 동일한 메뉴 outside viewport 실패 재현 | [원본 결과](../../.mece/runs/STAB-W0-CI-20261109/repro-permitted/results/browser-35-results.json) |
| 수정 browser35 | 35명, 19단계 통과, 브라우저 런타임 오류 0 | [최종 결과](../../.mece/runs/STAB-W0-CI-20261109/fixed-submit/results/browser-35-results.json); 실물 35대·학교망 검증 아님 |
| README Node 9파일 | 122/122 통과, 실패·skip 0 | 아래 명령. 새 로그인 회귀를 포함한 55개 화면 검사는 이 수치에 포함되며 중복 합산하지 않음 |
| 후속 foundation | 전체 미완료 | 최초 2단계 후 수동 복원 버튼을 찾지 못함. 보완본의 두 재실행은 모두 fixture startup timeout, checks 0. [마지막 결과](../../.mece/runs/STAB-W0-FOLLOW-20261109/foundation-final/foundation-browser.json) |
| 후속 curriculum | 전체 미완료 | 설정 저장 경합·숨겨진 메뉴·현재 확인 대화상자 경로를 보완했으나 최종 실행은 fixture startup timeout, checks 0. [마지막 결과](../../.mece/runs/STAB-W0-FOLLOW-20261109/curriculum-final/curriculum-browser.json) |
| game hub / game stack | 미실행 | vote의 socket.io·express·qrcode 의존성 없음. launch.py가 누락 시 설치를 시도하므로 실행하지 않음 |
| 전체 Python·Firebase emulator·Docker·최종 SHA 패키지·원격 CI | 이번 실행에서 미완료 | 이전 설계 단계 선별 검사와 이번 결과를 혼동하지 않음 |

```powershell
node --test tests/test_game_security.js tests/test_essay_browser.js tests/test_essay_offline.js tests/test_student_service_worker.js tests/test_picture_password_ui.js tests/test_firebase_cloud_ui.js tests/test_app_launcher.js tests/test_game_hub.js tests/test_game_gateway.js
```

browser35의 기능 검사는 통과했지만 로컬 3초 목표는 모두 미달했다. 저장 HTTP p95 4.36초, 인증된 홈 재로딩 p95 12.15초였다. 이 실행은 성능 개선 완료나 학교 실환경 벤치마크가 아니다. 일부 요청 종료 시 서버 `WinError 10053` traceback도 관측했으며 별도 진단 항목으로 남긴다.

[별도 오프라인 진단 4](../../.mece/runs/STAB-W0-CI-20261109/foundation-diagnostic-4/diagnostic.json)에서는 알림을 닫지 않으면 테스트 입력 자체가 적용되지 않았고, 알림을 닫고 입력한 두 합성 경로는 재시작 후 서버와 입력란에 본문이 보존됐다. 첫 초안의 전송 시점은 미확정이다. 이 결과는 foundation 전체, 특히 재시작 후 충돌 수동 복원 검증을 대체하지 않는다. 진단 3의 recordObserved 값은 진단 코드 반환값 오류로 무효이며 근거로 사용하지 않는다.

수정한 runner의 JavaScript 구문, `git diff --check` 및 유지보수 문서 9개의 상대 링크를 확인했다. `graphify update .`는 일반 환경과 샌드박스 밖에서 각각 시도했으나 장시간 완료되지 않아 해당 실행을 중단했다. 최신 그래프 확보는 미완료이며, 다음 작업 전에 갱신 원인을 확인해야 한다. 원인이나 잠금 소유자를 확인하지 않은 채 기존 잠금·그래프를 삭제하지 않았다.

## 문서와 다음 경계

[기능 지도와 모듈 카드](index.md), [검증 기준](validation.md), [병합·릴리스 기준](merge-release.md)를 작성했다. 카드별로 실제 편집 원본·함수·계약·검사·패키징을 연결해 다음 작업의 읽기 범위를 좁히도록 돕는다. 실제 토큰 절감률은 아직 측정하지 않았다.

W0-b 문서와 W0-c 절차 정리는 준비됐지만, W0-a 전체 검사·최종 SHA의 CI와 산출물 확인은 남아 있다. 따라서 W0 전체 완료와 W1 시작을 선언하지 않는다. GitHub 서버 보호·요금제·공개 범위는 변경하지 않았고 4.1 artifact 정책을 유지한다.

문항 규칙 중복 추출은 [기존 안정화 계획](../architecture-stabilization-plan-2026-11-09.md)의 다음 단계다. 새 `shared/`는 Cloud Run source 목록·Docker context/COPY·로컬 ZIP 허용 목록에 함께 등록해야 한다. 역할별 bundle, EduRunner 복제 경로와 EduWorld 런타임은 사용 경계가 있으므로 삭제하지 않았다.

셀 보고서: [CI 수정](../../.mece/cells/STAB-W0-CI-20261109/REPORT.md), [기능 기준선](../../.mece/cells/STAB-W0-MAP-20261109/REPORT.md), [검증 정책](../../.mece/cells/STAB-W0-GATE-20261109/REPORT.md), [후속 runner](../../.mece/cells/STAB-W0-FOLLOW-20261109/REPORT.md).
