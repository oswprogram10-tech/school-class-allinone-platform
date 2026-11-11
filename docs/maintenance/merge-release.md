# 병합과 릴리스 기준

기준: 2026-11-09 제공 스냅샷 및 현재 workflow/README. 이 문서는 설정 변경이나 배포를 실행하지 않는다. 검증 상세는 [검증 기준](validation.md)을 따른다.

## 병합

1. 작은 범위로 작업하고 작업 지시, 실제 diff, 셀 보고서, 해당 기능의 계약·권한·저장 경계 및 관련 회귀를 총괄이 대조한다. 실패·skip·미실행은 이유와 영향까지 기록한다.
2. PR 최종 후보 SHA에서 Classroom regression과 Firebase foundation 필수 결과를 확인한다. downstream skipped 또는 필수 시나리오 skipped는 통과가 아니다. 실제 run ID·SHA·결과를 남긴다. 로컬 검증은 CI와 별도다.
3. 병합 시 SHA가 바뀌면 최종 main에서 regression을 확인하고 Firebase foundation은 main push 자동 트리거가 없으므로 필요한 경우 수동 실행해 최종 SHA를 확인한다. 실패하거나 결과가 없으면 W0 완료·배포 후보로 표시하지 않는다.

제공된 스냅샷에서 main은 `protected: false`, required status contexts는 비어 있었고 rulesets 조회는 403 및 Pro/공개 저장소 전환 안내를 반환했다. ruleset 목록은 읽을 수 없었으므로 존재 여부를 단정하지 않는다. 임시 절차는 PR 경유, 직접 main push 금지, 최종 SHA의 필수 결과 확인이다. 이는 사람이 따르는 우회 가능한 절차이며 서버 강제가 아니다. 보호 설정 변경, 요금제 변경, 공개 전환은 이 작업 범위가 아니다. 추후 적용 가능하면 실제 check 이름·트리거·skip 조건을 확인한 구체적인 설정을 별도로 승인받는다.

## 4.1 산출물

현재 `version.json`은 4.1이며 README 정책은 해당 4.1 커밋에서 성공한 GitHub Actions의 `think-grow-4.1-package` artifact를 받는 것이다. `Classroom and essay regression`은 성공 시 커밋된 트리로 데이터 없는 ZIP과 `SHA256SUMS.txt`, `release-manifest.json`을 만들고 보관한다. 후보의 run ID, 최종 SHA, 버전, manifest의 commit과 ZIP 해시·보관 위치를 대조한다. 작업 트리의 미커밋 내용은 이 패키지에 포함되지 않는다. artifact 보관 성공과 별도로 학교 설치·현장 검증이 필요하다.

`publish_release` job은 regression 성공에 의존하고 main push에서 버전 2.0, 3.0, 3.1에만 조건이 맞는다. 따라서 4.1은 regression이 성공하더라도 현재 자동 GitHub Release 게시 대상이 아니다. 제공된 실패 run에서 그 job의 skip은 선행 실패 영향도 있으므로 버전 조건만이 원인이라고 단정하지 않는다. 4.1 artifact 정책을 유지하며 자동 게시 조건을 확대하지 않는다. 정식 Release 게시가 나중에 필요하면 버전/tag/릴리스 노트/패키지 및 해시와 테스트 SHA 대응, 기존 `scripts/publish_release.py`의 main SHA 확인과 기존 tag/Release 덮어쓰기 방지를 함께 검토하고 별도 승인한다.
