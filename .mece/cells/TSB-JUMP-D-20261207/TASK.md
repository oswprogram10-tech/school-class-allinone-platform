# TSB-JUMP-D-20261207 숨겨진 카드로 데려가는 버튼 찾기 (읽기 전용 조사)

## 배경
교사 화면(‘오늘’을 뺀 메뉴 화면)에 카드 메뉴가 생겼다(`학생용_프로그램/teacher-sidebar.js`, 커밋 8130868d).
- 한 화면의 **맨 바깥 카드** = `#workspace` 안의 `.workspace-content` 또는 `.utility-view` 상자에서, `h2`를 가진 **직계 자식** 요소. 가장 안쪽에 있는, 카드가 2개 이상인 상자를 쓴다.
- 교사가 옆 메뉴에서 카드 하나를 고르면 **나머지 맨 바깥 카드에는 `tsb-off` 클래스가 붙고 `display:none`**이 된다. 처음에는 첫 카드만 보인다.
- 숨겨진 카드 안의 요소는 `focus()`, `scrollIntoView()`, `location.hash` 이동, `details.open = true` 같은 것으로도 **보이지 않는다**.
- 같은 화면에 새 맨 바깥 카드가 **새로 생기면** 메뉴가 그 카드로 바꿔 준다. 이미 있던(숨겨진) 카드를 보이게 하는 것은 하지 않는다.

## 할 일
아래 파일에서, 교사 화면 안의 버튼·링크·자동 동작이 **같은 화면의 다른 맨 바깥 카드에 있는 요소로 사용자를 데려가거나, 그 요소를 열거나, 거기에 결과를 보여 주는** 경우를 **모두** 찾는다.

찾을 표시(이것만이 아니다. 비슷한 것은 다 본다):
- `scrollIntoView`, `.focus(`, `scrollTo`, `location.hash`, `#`로 시작하는 `href`
- `.open = true` / `setAttribute('open'`, `hidden = false`, `classList.remove('hidden'`
- 다른 카드의 요소를 `querySelector`/`getElementById`로 찾아 값을 넣거나 클릭하는 코드(`.click()`, `.value =`, `dispatchEvent`)
- 한 카드의 버튼이 다른 카드의 목록·상태 문구만 다시 그리는 경우(결과가 숨은 카드에 나타나 사용자가 못 봄)

각 경우에 대해 **코드를 읽고**, 출발 요소와 도착 요소가 어느 맨 바깥 카드에 있는지(그 카드의 `h2` 제목 또는 만드는 함수 이름) 판단한다. 같은 카드 안에서 움직이는 것, 대화상자(`dialog`)·새 창·다른 화면(`render(view)`/`openUtilityPanel`)으로 가는 것은 **해당 없음**으로 따로 적는다.

조사할 파일(이 파일만 범위다. 다른 파일은 필요할 때 참고로 읽기만 한다):
- `cloud/site/apps-catalog.js`
- `cloud/site/apps.js`
- `cloud/site/cloud-account-setup.js`
- `cloud/site/cloud-adaptive-diagnostics-ui.js`
- `cloud/site/cloud-ai-tutoring-ui.js`
- `cloud/site/cloud-app-launcher-ui.js`
- `cloud/site/cloud-attendance-teacher-ui.js`
- `cloud/site/cloud-backup-ui.js`
- `cloud/site/cloud-class-academic-ui.js`
- `cloud/site/cloud-class-focus-ui.js`
- `cloud/site/cloud-class-points-ui.js`
- `cloud/site/cloud-classroom-diagnostics-ui.js`
- `cloud/site/cloud-email-verification-ui.js`
- `cloud/site/cloud-exhibition-wheel.js`
- `cloud/site/cloud-external-links-ui.js`
- `cloud/site/cloud-guardian-teacher-ui.js`
- `cloud/site/cloud-interactive-materials-ui.js`
- `cloud/site/cloud-network-diagnostics-ui.js`
- `cloud/site/cloud-seating-ui.js`
- `cloud/site/cloud-signup-ui.js`
- `cloud/site/cloud-ui-scope.js`
- `cloud/site/cloud-vote-ui.js`
- `cloud/site/cloud-wellbeing-ui.js`
- `cloud/site/marketplace-cover.js`
- `cloud/site/marketplace-poster.js`

## 건드리지 말 것
- **어떤 파일도 고치지 않는다.** 이 셀이 쓰는 파일은 `.mece/cells/TSB-JUMP-D-20261207/REPORT.md` 하나뿐이다.
- 시험·서버 실행, 패키지 설치, 네트워크 호출, 커밋·푸시를 하지 않는다. 비밀 값·학생 자료를 열지 않는다.
- 질문하지 않는다. 확신이 없으면 ‘확인 필요’로 적고 이유를 쓴다.

## 보고서 형식 (`.mece/cells/TSB-JUMP-D-20261207/REPORT.md`)
1. 요약: 다른 카드로 데려가는 경우 수, 해당 없음 수, 확인 필요 수
2. 표 — 다른 카드로 데려가는 경우:
   | 파일:줄 | 화면(view 또는 utility 이름) | 출발(버튼 글자·함수) | 도착 요소·하는 일 | 출발 카드 h2 | 도착 카드 h2 | 근거(코드 한 줄 인용) |
3. 표 — 확인 필요
4. 표 — 해당 없음(같은 카드·대화상자·다른 화면), 줄 번호와 한 줄 이유
5. 살펴본 검색어와 각 검색 결과 수(빠짐없이 봤다는 근거)
