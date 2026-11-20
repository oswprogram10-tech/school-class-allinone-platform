# 카드 X2 — 추가 화면 11개 정리 (학급 선택 하나로, 디자인 토큰)

계획: `docs/design/cross-screen-ui-plan-2026-11-18.md`의 "카드 X2".
X1(`docs/design/cross-screen-x1-card-2026-11-19.md`, 커밋 39c36bf0)이 만든 공통 바탕 위에서 한다.
앱은 초등 전용이다. 게임 파일은 건드리지 않는다.

## 나눔
한 작업 폴더에서 순서대로 두 번에 나눠 한다. 같은 브랜치 `task/X2-sonnet`에 커밋한다.
- **X2a**
  - essay.js에 `watchClassChange`를 더한다(아래 1번).
  - 모듈 5개: class-focus, class-points, class-showcase, external-links, seating. 고정 색이 가장 많은 쪽이다.
- **X2b**
  - 모듈 6개: adaptive-diagnostics, ai-tutoring, attendance-teacher, guardian-teacher, interactive-materials, wellbeing.
  - BUGFIX-A·C에서 색은 대부분 토큰으로 바꿨고, 학급 선택 정리가 중심이다.

모듈 파일은 `cloud/site/cloud-<이름>-ui.js`이다.

## 건드리지 말 것
- 메뉴·'오늘' 대시보드 코드(X3), 다른 essay-*.js(X4), inquiry·vote(X5)
- 게임 파일
- 학생 쪽 화면 코드: focus·showcase의 학생 select, `renderStudent` 계열. 학생 화면은 이번 범위가 아니다.
- 서버 코드(`cloud/*.py`)

## 구현 결정

### 1. essay.js에 하나 더: `watchClassChange(content, fn)` (X2a에서)
X1의 `CLASS_CHANGE_EVENT` 옆, `mountUtilityShell` 아래에 둔다.
```js
// Calls fn(classId) on thinkgrow:classchange while `content` is still on screen.
// Removes itself once the screen is gone, so a module never redraws a screen the teacher left.
function watchClassChange(content, fn){
  const handler = event => {
    if(!content || !content.isConnected){ document.removeEventListener(CLASS_CHANGE_EVENT, handler); return; }
    Promise.resolve().then(() => fn(event?.detail?.classId ?? classId)).catch(showError);
  };
  if(typeof document !== 'undefined' && typeof document.addEventListener === 'function') document.addEventListener(CLASS_CHANGE_EVENT, handler);
  return () => document.removeEventListener?.(CLASS_CHANGE_EVENT, handler);
}
```
- `tests/test_utility_shell.js`에 시험을 더한다.
  - 붙어 있으면 fn이 한 번 불린다.
  - `isConnected=false`면 불리지 않고 리스너가 빠진다.
  - 돌려준 함수로 뺄 수 있다.

### 2. 모듈마다 화면 틀을 공통으로 (11개 모두)
지금 각 모듈의 `openUtilityPanel` 감싸개는 `beforeNavigate`·`cleanup` 처리, `#workspace` 비우기, `page-context` 만들기를 직접 한다. 이것을 아래 모양으로 바꾼다.
```js
openUtilityPanel = async function openXxxUtilityPanel(kind, group, label) {
  if (kind !== 'xxx') return baseOpenPanel(kind, group, label);
  try { await leaveCurrentView(); } catch (error) { showError(error); return; }
  const content = mountUtilityShell(group, label, {className: 'xxx-page'});
  if (!content) return;
  try {
    if (role === 'student') await renderStudent(content);   // 학생 쪽이 있는 모듈만, 그대로
    else {
      await renderTeacher(content);
      const stop = watchClassChange(content, () => openUtilityPanel(kind, group, label));
      const own = cleanup; cleanup = () => { stop(); own(); };
    }
  } catch (error) {
    showError(error);
    empty(content, error.message || '…');                    // 모듈의 기존 문구 유지
  }
  renderPrimaryNav();
};
```
- 학급이 바뀌면 화면을 통째로 다시 연다. `leaveCurrentView`가 타이머·리스너 정리를 맡으므로 모듈 안에 따로 다시 그리기 코드를 만들지 않는다.
- `leaveCurrentView`가 없는 옛 코드처럼 `beforeNavigate()`·`cleanup()`을 손으로 부르는 부분은 지운다.
- 모듈이 renderTeacher 안에서 `cleanup`을 정하면, 위처럼 그 뒤에 감싼다. 순서가 바뀌면 리스너가 남는다. `watchClassChange`가 화면이 사라지면 스스로 빠지므로 남아도 화면을 잘못 그리지는 않는다.
- 학생 역할이면 `mountUtilityShell`이 학급 선택 없이 경로만 그린다(X1). 학생 쪽 내용은 바꾸지 않는다.

### 3. 학급 선택을 하나로
- 모듈 안에서 교사용 학급 select(`classSelect`, `roomSelect`, `classPicker` 등)를 만드는 코드를 지우고 전역 `classId`를 쓴다.
- 학급 목록이 필요한 계산(활성 학급 확인 등)은 전역 `classes`를 쓴다.
- `classId`가 비었거나 활성 학급이 아니면 `empty(content, '위쪽에서 학급을 골라 주세요.')`를 보이고 끝낸다. 학급이 하나도 없으면 각 모듈의 기존 "학급이 없습니다" 안내를 유지한다.
- `window.selectedClassId` 읽기를 모두 `classId`로 바꾼다: class-focus 109행 근처, class-showcase 115행 근처, interactive-materials 381행 근처, external-links 4곳.
- 학생 select(학생 고르기, 예: guardian의 학생 선택)는 학급 선택이 아니므로 그대로 둔다.
- **예외: 마음 체크인(wellbeing)**
  - 마음 체크인 학급 목록에는 "지원 담당으로 허용된 학급"처럼 전역 `classes`에 없는 학급이 섞일 수 있다.
  - 그 목록에 전역 `classes`에 없는 학급이 하나라도 있을 때만, 화면 안에 학급 선택칸을 남긴다. 그 위에 한 줄 안내 "지원 담당으로 허용된 학급도 있어 이 화면에서 학급을 따로 고릅니다."를 붙인다.
  - 기본 선택은 전역 `classId`가 목록에 있으면 그것, 없으면 첫 학급이다.
  - 그런 학급이 없으면 다른 모듈처럼 위쪽 학급만 쓴다.

### 4. 디자인 토큰
- 11개 파일의 `<style>` 안 고정 색(`#hex`, `rgb(`, `rgba(`)을 모두 테마 토큰으로 바꾼다.
- 쓸 토큰: `--tg-surface`, `--tg-surface-2`, `--tg-text`, `--tg-text-muted`, `--tg-line`, `--tg-line-strong`, `--tg-accent`, `--tg-accent-soft`, `--tg-accent-text`, `--tg-on-accent`, `--tg-danger`, `--tg-danger-soft`, `--tg-radius*`, `--tg-shadow`.
  - 차트·상태 색은 `--chart-done`, `--chart-miss`, `--chart-pending`을 쓴다.
  - 반투명이 필요하면 `color-mix(in srgb, var(--tg-accent) 12%, transparent)`처럼 토큰을 섞는다.
  - `--surface`/`--ink` 대신 `--tg-surface`/`--tg-text`를 짝으로 쓴다. X1 보고: 고대비에서 `--ink`만 바뀌고 `--surface`는 안 바뀐다.
- 그라데이션 배너(class-focus의 `.focus-hud-banner` 등)는 `var(--tg-accent)` 단색과 `var(--tg-on-accent)` 글자로 바꾼다.
- 입력칸·라벨·안내 상자 규칙 중 X1 공통 클래스(`.utility-field`, `.utility-view input/select/textarea`, `.utility-help`, `.utility-notice`)와 같은 것은 지운다. 모듈에는 배치(grid·flex·간격)만 남긴다.
- JS 안에서 `style.background = '#…'`처럼 직접 넣은 색도 같은 규칙을 따른다.

### 5. 도우미를 공통으로
- 모듈 안의 `function section(`, `function labelled(`를 지우고 essay.js 전역 것을 쓴다.
- 전역 `labelled(text, control)`은 `<label class="utility-field">`를 **돌려준다**(X1).
- `labelled(parent, label, control)` 모양을 쓰던 모듈(class-points, external-links, seating, wellbeing)은 호출부를 `parent.append(labelled(label, control))`로 바꾼다. control이 필요하면 따로 잡는다.
  - 호출부가 아주 많으면 모듈 안에 `fieldIn(parent, label, control)`처럼 다른 이름의 얇은 함수를 두되, 안에서 전역 `labelled`를 쓴다.
- adaptive-diagnostics의 세 번째 인자(extraClass)는 돌려받은 label에 `classList.add`로 붙인다.
- `note`/`notice` 같은 안내 상자는 `el('div', 메시지, {className:'utility-notice'})`로 바꾼다. 전역 `notice()`(맨 위 알림줄)와 이름이 겹치지 않게 한다.
- 화면에 그대로 찍히는 상태 값(예: class-showcase 237행 근처 `c.status` 대체값)은 `statusText`를 쓴다.

## 테스트
- 새 `tests/test_utility_modules_x2.py`(unittest). 11개 파일을 읽어 확인한다.
  - `selectedClassId`가 0건
  - `<style>` 문자열과 JS 안에 `#[0-9a-fA-F]{3,8}\b`·`rgb(`·`rgba(` 0건. 주석 안의 이슈 번호 같은 오탐은 주석을 지우거나 고쳐서 피한다.
  - `function section(`, `function labelled(` 0건
  - 각 파일의 openUtilityPanel 감싸개에 `mountUtilityShell(`과 `watchClassChange(`가 있다(wellbeing 포함 11개 모두)
- `tests/test_utility_shell.js`에 `watchClassChange` 시험을 더한다(1번).
- 기존 시험 그대로 통과(문구·DOM이 바뀌어 깨지면 시험을 새 모양에 맞게 고치고 보고서에 적는다):
  - `node --test tests/test_app_dialog.js tests/test_firebase_cloud_ui.js tests/test_prod_bugfix_ui.js tests/test_adaptive_path_editor.js tests/test_utility_shell.js tests/test_essay_browser.js`
  - `python -B -m unittest discover -s tests -p "test_firebase_seating_chart.py"`, 같은 방식으로 `test_firebase_class_store.py`, `test_firebase_wellbeing.py`, `test_guardian_engagement_attendance.py`, `test_utility_modules_x2.py`
  - `tests/__init__.py`가 없으므로 `-m unittest tests.xxx` 대신 `discover -s tests -p`를 쓴다.
- 브라우저 시험 `tests/run_b17_b19_browser.js`는 Playwright가 있으면 돌린다. 시간 한도 실패는 디스크 탓일 수 있으니 그대로 보고한다.

## 완료 조건
- 11개 화면 모두에서 위쪽 학급 선택이 보이고, 바꾸면 내용이 따라 바뀐다. 마음 체크인은 위의 예외 규칙을 따른다.
- 11개 파일에 고정 색이 없다(시험).
- 자기 section·labelled 도우미가 없다(시험).
- 화면 확인(1280px·390px, 초원 켬/끔·고대비)은 검수 단계에서 Opus가 한다.
