# PUBLIC-HOME-20261024 task record

- 지시 근거: `C:\Users\oswtv\Documents\Codex\2026-10-22\thinkgrow-handoff-2026-10-22\outputs\zcode-public-home-prompt-20261024.md`
- 설계 근거: `outputs\thinkgrow-public-home-design-20261024.md`, `C:\Users\oswtv\Desktop\DESIGN.md`
- 영상 참고: `Desktop\58dae4b0-22f8-4d2b-8916-76eb92a961ee.mp4` / 추출 프레임 `landing-reference\contact-sheet.jpg`
- 작업 에이전트: Zcode (Codex 최종 검수 대기)
- 범위: 신규 `cloud/site/index.html`, `cloud/site/public-home.css`, `cloud/site/public-home.js`, `scripts/firebase_prepare.py` 루트 진입점 최소 변경, `tests/test_firebase_foundation.py` 루트 페이지 기대값 조정.
- 금지: 커밋·푸시·배포·실제 데이터 변경·패키지 설치·기존 인증/QR/자동 저장/재로그인 팝업 로직 변경.

## 시작 시점 기존 미커밋 변경 (보존 대상)

`git status` 기준 23개 수정 + 미추적 3개 폴더. 전체 스냅샷: `.mece/runs/public-home-20261024/pre-existing-changes-20261024.txt`

주요 보존 대상: 학생 ID·6자리 코드 관련 `cloud/identity*.py`, `cloud/site/student-entry.*`, 게임·투표 UI(`cloud-games.js`, `game-entry.*`, `cloud-game-content-student.js`), 교사·학생 재로그인 팝업(`essay.js`, `essay.css`), 배포 기록(`cloud/deployment-state.json`, `docs/live-school-signup-release-2026-10-22.json`), `scripts/firebase_prepare.py` 기존 수정분.

이번 셀은 `scripts/firebase_prepare.py`에서 루트 `index.html` 생성 부분만 추가 편집하고 나머지 기존 차이는 건드리지 않는다. reset/clean/stash/브랜치 전환/임의 커밋 없음.
