# STAB-W0B-CURRICULUM-20261109 보고서

## 원인 및 변경
`학생용_프로그램/essay.js:3191–3193`에서 '단계별 예시 적용'은 `appConfirm`으로 기존 평가 항목을 바꿀지 묻고 '바꾸기'를 승인한 뒤에야 템플릿을 적용한다. 앞선 합성 브라우저 실행은 이 대화상자를 닫지 않아 뒤의 성취기준 검색 클릭이 차단됐다. 테스트에 `#app-dialog`의 정확한 질문을 기다리고 '바꾸기'를 클릭하는 실제 사용자 조작 한 줄을 추가했다. 템플릿 적용을 보장한 뒤 교사용 기준을 입력한다.

## 검증 및 범위
- `graphify query` 후 runner와 그래프가 지목한 UI/대화상자 테스트 위치를 읽었다.
- `node --check tests/run_curriculum_browser.js` 통과. `git diff --check -- tests/run_curriculum_browser.js` 통과.
- 본 셀 runner 변경은 확인 문구 대기와 '바꾸기' 클릭 한 줄이다. git diff에는 본 셀 이전 fixture 작업의 OS 임시 경로, 결과 경로 및 기존 UI 보정도 포함되며 보존했다. 기존 assertion, 시간 제한, 학생 수, 부모 수명 제어는 바꾸지 않았다. force/DOM click/sleep 추가 없음.
- 브라우저·소켓 검사는 수행하지 않았다(총괄 담당). 따라서 전체 시나리오 통과는 미확인이다. 설치·운영 DB·배포·커밋·푸시 및 그래프 갱신을 수행하지 않았다.

## W0C 후속: 교사 기능 검사 환경
총괄이 Candidate5 원격에서 35-browser와 foundation 통과 후 curriculum 교사 `#auth` hidden 5초 실패를 확인했다. 교사 context에만 지원되는 `reducedMotion:'reduce'`와 `window.origin` 확인 후 `thinkgrow-meadow=off` 설정을 적용했다. teacher auth hidden은 Playwright 표준 대기이며 student는 기존 5초를 유지한다. 실제 로그인 및 auth hidden 확인, 온보딩과 모든 기능 검사는 유지한다. 3D 배경과 기본 모션은 이 검사로 검증하지 않는다. `node --check`, `git diff --check` 통과; 로컬 브라우저와 push는 실행하지 않았고 Linux 재검증은 총괄 담당이다.
