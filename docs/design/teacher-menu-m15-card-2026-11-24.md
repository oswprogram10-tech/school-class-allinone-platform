# 카드 MENU-M15 — '외부 링크·앱' 화면 안에 앱 카드를 바로 그리기

계획: `docs/design/teacher-menu-restructure-plan-2026-11-23.md`의 M8에서 남겨 둔 일. 사용자 결정(2026-11-24): "나중에 추가할 수도 있으니, 지금 작업하자. 화면 안에 그려줘."
온라인판 교사 화면만 바꾼다. 앱 목록 페이지(`apps.html`)와 학생·보호자·학교 관리자 화면은 건드리지 않는다. 서버는 건드리지 않는다.

## 목표
- 교사 메뉴 '외부 링크·앱' 화면의 '학교에서 함께 쓰는 앱' 카드 안에, 교사가 쓸 수 있는 앱 카드를 바로 보여 준다(앱 목록 페이지를 거치지 않는다).
- 앱 목록에 앱이 늘어나면 이 화면에도 저절로 늘어난다(같은 목록 파일을 읽는다).

## 지금 상태 (조사한 사실)
- '학교에서 함께 쓰는 앱' 카드는 `cloud/site/cloud-external-links-ui.js`의 `openExternalLinksUtilityPanel`이 만든다(M8). 안내 한 줄과 버튼 '앱 목록 열기'(`navigateTo('/apps.html')`)만 있다. 클래스 `external-links-apps`.
- 앱 목록: `cloud/site/apps-catalog.js`가 `window.THINK_GROW_APP_CATALOG`(얼린 객체, `version`, `apps`)를 둔다. 앱마다 `eligibleRoles`, `status`, `entryUrl`(HTTPS) 등이 있다. 교사에게 보이는 앱은 지금 하나다.
- 앱 카드: `cloud/site/apps.js`(IIFE)가 `window.ThinkGrowApps`를 내놓는다: `catalog`, `validateEntryUrl`, `effectiveStatus`, `eligibleApps`, `renderApps(doc, root, user, apps)` 등.
  - `renderApps`는 `root`를 비우고 `user.role`에 맞는 앱마다 `article.app-card`를 붙인다. 없으면 `p.empty-state`("이 계정으로 지금 이용할 수 있는 앱이 없습니다.")를 붙인다.
  - 카드의 '앱 열기'는 새 탭 링크(`a.app-open`, `rel="noopener noreferrer"`)다. 주소는 `validateEntryUrl`을 통과한 HTTPS만 쓴다. 준비 중·일시 중지면 꺼진 버튼이다.
  - 파일 끝에서 `document.getElementById('apps-list')`가 있으면 `init()`을 부른다. 교사 앱 화면에는 그 id가 없으므로 실리기만 하면 아무것도 하지 않는다. **교사 화면에 `apps-list`라는 id를 만들면 안 된다.**
- 모양: `cloud/site/apps.css`. 앱 카드 규칙(`.app-grid`, `.app-card*`, `.app-summary`, `.app-detail`, `.app-status*`, `.app-meta*`, `.app-note`, `.app-boundary`, `.app-action*`, `.app-open*`, `.empty-state`)과 함께 `:root`, `*`, `body`, `a`, `h1, h2, h3, p`, `.panel`, `.status`, `.pill` 같은 화면 전체 규칙이 있다. 교사 앱 화면은 이 파일을 싣지 않는다.
- 교사 앱 묶음: `scripts/firebase_prepare.py`의 `essay_bundle()`이 `modules` 목록의 파일을 차례로 실어 준다. `/cloud-external-links-ui.js`는 교사·학생 공통 자리에 있고, 교사에게만 싣는 파일은 `if teacher:` 안에 있다. `apps.js`와 `apps-catalog.js`는 목록에 없다.
- 이 모듈의 규칙(`tests/test_utility_modules_x2.py`): 색을 직접 적지 않는다, `section(`·`labelled(` 함수를 새로 만들지 않는다.

## 범위
- 고칠 파일:
  - `scripts/firebase_prepare.py`: 교사 묶음에 두 파일 더하기
  - `cloud/site/cloud-external-links-ui.js`: 앱 카드 그리기와 그 모양
  - 시험: 아래
- 건드리지 말 것:
  - `cloud/site/apps.html`, `apps.js`, `apps.css`, `apps-catalog.js`(읽기만 한다)
  - 학생 묶음(학생에게는 두 파일을 싣지 않는다), 학생 메뉴의 '앱' 묶음
  - 외부 수업 링크 카드와 그 동작
  - 서버

## 구현 결정

### 1. 교사 묶음에 싣기 (`firebase_prepare.py`)
- `essay_bundle()`에서 `/cloud-external-links-ui.js`를 싣는 줄 **앞에**, 교사일 때만(`if teacher:`) `/apps-catalog.js`와 `/apps.js`를 이 순서로 싣는다(다른 모듈과 같은 방식: `{"path": …, "source": 파일 내용}`).
- 다른 바꿔치기나 기준 문자열은 건드리지 않는다.

### 2. 앱 카드 그리기 (`cloud-external-links-ui.js`)
- '학교에서 함께 쓰는 앱' 카드의 내용을 이렇게 바꾼다.
  - `window.ThinkGrowApps`가 있고 `renderApps`가 함수이고 `catalog().version`이 참이면:
    - 안내 한 줄: `학교에서 함께 쓰는 다른 앱입니다. 앱은 새 탭에서 열리고, 이용 권한은 각 앱에서 다시 확인합니다.`
    - 앱 카드를 담는 칸 `div.app-grid`(id는 달지 않는다)를 만들고 `ThinkGrowApps.renderApps(document, 그 칸, {role:'teacher'}, ThinkGrowApps.catalog().apps)`를 부른다.
    - '앱 목록 열기' 버튼은 두지 않는다.
  - 아니면(파일이 안 실렸거나 목록이 비정상): 지금처럼 안내 한 줄과 '앱 목록 열기' 버튼을 보인다.
- 그리다가 오류가 나면 그 카드 안에만 지금의 안내와 '앱 목록 열기' 버튼을 보이고, 위의 외부 수업 링크 카드는 영향을 받지 않는다.
- 이 카드는 지금처럼 외부 수업 링크 카드와 따로이고, 학급을 고르지 않았어도 보인다. 학급을 바꿔도 다시 그리지 않아도 된다(학급과 무관하다).
- 역할은 늘 `'teacher'`로 넘긴다(이 카드는 교사 화면에서만 그린다).

### 3. 모양 (이 모듈이 넣는 `<style>`)
- `apps.css`의 앱 카드 규칙만, `.external-links-apps` 아래로 한정해 옮긴다: `.app-grid`, `.app-card`, `.app-card-head`, `.app-card h3`, `.app-summary`, `.app-detail`, `.app-status`와 세 상태, `.app-meta`(dt·dd), `.app-note`, `.app-boundary`, `.app-action`, `.app-open`, `.app-open:hover`, `.app-open-disabled`, `.app-action-note`, `.empty-state`.
  - 모든 선택자를 `.external-links-apps`로 시작하게 한다(교사 화면의 다른 곳에 걸리지 않게).
  - `:root`, `*`, `body`, `a`, `h1, h2, h3, p`, `.panel`, `.status`, `.pill` 등 화면 전체 규칙은 옮기지 않는다.
  - 값은 `--tg-*` 토큰 그대로다. `#hex`와 `rgb()`는 쓰지 않는다.
- '앱 열기'(`.app-open`)의 높이는 44px 이상으로 한다.
- 390px 폭에서 카드가 한 줄에 하나씩 놓이고 가로로 넘치지 않는다(`.app-grid`의 칸 폭을 `minmax(min(280px, 100%), 1fr)`로).
- 교사 어두운 유리 화면에서 글자가 읽히는지 토큰으로만 맞춘다(카드 바탕은 `--tg-surface`, 글자는 `--tg-text`).

## 테스트
- `tests/test_firebase_cloud_ui.js`의 외부 링크 시험(B20 근처)이나 `tests/test_z1_screen_cleanup.js`에 더한다:
  1. `ThinkGrowApps`와 목록이 있으면 '학교에서 함께 쓰는 앱' 카드 안에 교사 대상 앱만 카드로 나온다(학교 관리자 전용 앱은 없다). '앱 목록 열기' 버튼이 없다.
  2. '앱 열기'가 새 탭 링크이고 주소가 목록의 HTTPS 주소다.
  3. 교사 대상 앱이 하나도 없으면 "이 계정으로 지금 이용할 수 있는 앱이 없습니다."가 보인다.
  4. `ThinkGrowApps`가 없으면 지금의 안내와 '앱 목록 열기' 버튼이 보인다(누르면 `/apps.html`).
  5. 화면에 `apps-list`라는 id가 없다.
  6. 학급을 고르지 않았을 때도, 링크를 저장해 위 카드가 다시 그려진 뒤에도 앱 카드가 남아 있다.
- `tests/test_app_launcher.js`(묶음을 보는 시험 근처): `firebase_prepare.py`가 교사 묶음에 `/apps-catalog.js`와 `/apps.js`를 이 순서로, `/cloud-external-links-ui.js`보다 앞에 싣는다. 학생 묶음에는 싣지 않는다.
- 이 모듈의 `<style>`에 `.external-links-apps`로 시작하지 않는 앱 카드 선택자가 없다(문자열로 확인).
- 실행:
  - `node --test --test-concurrency=1 tests/test_firebase_cloud_ui.js tests/test_z1_screen_cleanup.js tests/test_app_launcher.js tests/test_cross_screen_x3.js tests/test_utility_shell.js`
  - `python -B -m unittest discover -s tests -p "test_utility_modules_x2.py"`(원래 실패하던 `cloud-class-showcase-ui.js` 1건은 그대로다), `-p "test_firebase_build_source.py"`(묶음이 만들어지는지. 1~5분), `-p "test_firebase_foundation.py"`(파일 목록)
  - 이 카드와 무관하게 원래 실패하던 것은 고치지 말고 보고한다.
- 화면 사진과 녹화는 찍지 않는다.

## 완료 조건
- 교사의 '외부 링크·앱' 화면에 앱 카드가 바로 보이고 '앱 열기'로 새 탭에서 앱이 열린다.
- 앱 목록 파일에 교사 대상 앱을 더하면 이 화면에도 나타난다(코드를 더 고치지 않아도).
- 앱 카드 스크립트가 실리지 않은 경우에는 지금처럼 '앱 목록 열기'가 보인다.
- 앱 목록 페이지와 학생·보호자·학교 관리자 화면은 바뀌지 않았다.
- 위 실행 명령이 모두 통과한다(원래 실패하던 것은 보고).
