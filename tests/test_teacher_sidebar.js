'use strict';
// Contract checks for the teacher section menu (teacher-sidebar.js / teacher-sidebar.css):
// the top menu stays; beside the page a list of this screen's cards, one card shown at a time.
// Static reads only: no browser, network, account or deployment.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const read = rel => fs.readFileSync(path.join(root, rel), 'utf8');

const js = read('학생용_프로그램/teacher-sidebar.js');
const css = read('학생용_프로그램/teacher-sidebar.css');
const essay = read('학생용_프로그램/essay.js');
const teacherPage = read('교사용_프로그램/essay.html');

test('only the teacher page loads the sidebar', () => {
  assert.match(teacherPage, /<link rel="stylesheet" href="\/학생용_프로그램\/teacher-sidebar\.css">/);
  assert.match(teacherPage, /<script defer src="\/학생용_프로그램\/teacher-sidebar\.js"><\/script>/);
  // It loads before the app bundle, so window.TeacherSidebar exists when the menu is first drawn.
  assert.ok(teacherPage.indexOf('teacher-sidebar.js') < teacherPage.indexOf('essay-app.js'));
  for (const rel of ['학생용_프로그램/essay.html', '학생용_프로그램/guardian.html']) {
    if (!fs.existsSync(path.join(root, rel))) continue;
    assert.doesNotMatch(read(rel), /teacher-sidebar/, rel + ' must not load the teacher sidebar');
  }
});

test('every style rule is scoped to the teacher page', () => {
  const body = css.replace(/\/\*[\s\S]*?\*\//g, '');
  const selectors = [];
  const walk = text => {
    let depth = 0, start = 0;
    for (let i = 0; i < text.length; i++) {
      if (text[i] === '{') {
        const head = text.slice(start, i).trim();
        if (depth === 0) {
          if (head.startsWith('@media')) {
            let level = 1, j = i + 1;
            for (; j < text.length && level; j++) level += text[j] === '{' ? 1 : text[j] === '}' ? -1 : 0;
            walk(text.slice(i + 1, j - 1));
            i = j - 1; start = j;
            continue;
          }
          selectors.push(head);
        }
        depth++;
      } else if (text[i] === '}') { depth--; start = i + 1; }
    }
  };
  walk(body);
  assert.ok(selectors.length > 20);
  for (const group of selectors) {
    // Split on top-level commas only (not the ones inside :is(...)).
    const parts = []; let level = 0, from = 0;
    for (let i = 0; i < group.length; i++) {
      if (group[i] === '(') level++; else if (group[i] === ')') level--;
      else if (group[i] === ',' && level === 0) { parts.push(group.slice(from, i)); from = i + 1; }
    }
    parts.push(group.slice(from));
    for (const selector of parts) {
      assert.match(selector.trim(), /^body\[data-role="teacher"\]/, 'unscoped selector: ' + selector.trim());
    }
  }
  // Shown only on the menu screens (not '오늘') whose page has two or more cards; the top menu is never hidden.
  assert.match(css, /body\[data-role="teacher"\] \.tsb \{ display: none; \}/);
  assert.match(css, /\.teacher-app-view\.tsb-ready #workspace \.tsb-off \{ display: none !important; \}/);
  assert.doesNotMatch(css, /#primary-nav/);
  assert.doesNotMatch(css, /header-inner|app-header/);
});

test('essay.js calls the section menu for teachers only, with the current screen', () => {
  const start = essay.indexOf('function renderPrimaryNav(');
  const end = essay.indexOf('\nfunction ', start + 10);
  const block = essay.slice(start, end);
  const call = block.indexOf('TeacherSidebar?.render({context:navContext})');
  assert.ok(call > 0);
  assert.ok(block.lastIndexOf("if(role === 'teacher'){", call) > 0, 'render() is called inside the teacher branch');
  assert.match(essay, /if\(role === 'teacher'\) window\.TeacherSidebar\?\.hide\(\);/);
});

test('only top-level cards are split, and the page is left alone when nothing changed', () => {
  assert.match(js, /const OFF = 'tsb-off';/);
  // Cards are the children of the screen's card box; headings inside a card stay with it.
  const cardsIn = js.slice(js.indexOf('function cardsIn('), js.indexOf('function cardBox()'));
  assert.match(cardsIn, /Array\.from\(box\.children\)/);
  assert.match(js, /querySelectorAll\('\.workspace-content, \.utility-view'\)/);
  // A lone card gets no menu.
  assert.match(js, /if \(next\.length < 2\) \{ release\(\); return; \}/);
  // A card this menu hid still counts when the cards are read again.
  assert.match(js, /!!h\.closest\('\.' \+ OFF\)/);
  // No class churn when the cards are the same (a timer redraw inside a card).
  assert.match(js, /if \(sameCards\(next, blocks\) && body\(\)\.classList\.contains\('tsb-ready'\)\) \{ paintCounts\(\); return; \}/);
  // A card that just appeared on the same screen (an editor) is shown.
  assert.match(js, /if \(fresh >= 0 && !readAll\(\)\) show\(fresh, \{ scroll: true \}\);/);
  // Only after the teacher pressed something in the page since the screen was listed: a card the server fills in a
  // moment after the screen loads only joins the list (the backup card on 처음 설정).
  assert.match(js, /if \(lastScreen !== context\.label\) screenAt = now\(\);/);
  assert.match(js, /const acted = actedAt > screenAt && now\(\) - actedAt < ACT_MS;/);
  assert.match(js, /const fresh = before\.length && acted \? next\.findIndex/);
  assert.match(js, /event\.target\.closest\('#workspace'\)\) actedAt = now\(\);/);
  // Cards are sorted out in the mutation callback, before the browser draws them (no flash of a hidden card).
  assert.match(js, /paint\(\);\n\s+schedule\(\);\n\s+\}\);/);
  // ...but not with '전체 보기' on: that would hide the other cards and turn '전체 보기' off (run_browser_35 regression).
  assert.match(js, /else if \(fresh >= 0 && !readAll\(\)\) show\(fresh, \{ scroll: true \}\);\n\s+else if \(readAll\(\)\) show\(-1\);/);
  // The same card stays chosen when the screen redraws; '전체 보기' is kept in this browser.
  assert.match(js, /chosen\.get\(context\.label\)/);
  assert.match(js, /const STORE = 'thinkgrow-teacher-cards';/);
  assert.match(js, /'전체 보기'/);
  // hide() (logout, menu hidden) shows every card again.
  const release = js.slice(js.indexOf('function release()'), js.indexOf('function paint()'));
  assert.match(release, /classList\.remove\(OFF\)/);
  // The menu never takes ids or buttons from the top menu.
  assert.doesNotMatch(js, /primary-nav|nav-item|nav-trigger/);
});

test('a jump into a hidden card shows that card first', () => {
  // focus() and scrollIntoView() on an element in a hidden card show its card, then run as usual.
  assert.match(js, /HTMLElement\.prototype\.focus = function \(\.\.\.args\) \{ reveal\(this\); return nativeFocus\.apply\(this, args\); \};/);
  assert.match(js, /Element\.prototype\.scrollIntoView = function \(\.\.\.args\) \{ reveal\(this\); return nativeScroll\.apply\(this, args\); \};/);
  // Only cards this menu hid are touched, and only while the menu is on.
  const reveal = js.slice(js.indexOf('function reveal('), js.indexOf('const nativeFocus'));
  assert.match(reveal, /el\.closest\('\.' \+ OFF\)/);
  assert.match(reveal, /classList\.contains\('tsb-ready'\)/);
  // An #anchor and a <details>/<dialog> opened by code also show their card.
  assert.match(js, /addEventListener\('hashchange', revealHash\)/);
  assert.match(js, /r\.attributeName === 'open' && r\.target\.open\) reveal\(r\.target\)/);
});

test('an action whose result lands in another card shows that card', () => {
  // TeacherSidebar.choose(title): shown now and after the redraw the action starts; it wins over a fresh card once.
  assert.match(js, /window\.TeacherSidebar = \{ render, hide, choose \};/);
  assert.match(js, /if \(asked >= 0\) show\(asked, \{ scroll: true \}\);\n\s+else if \(fresh >= 0 && !readAll\(\)\)/);
  // Picking a folded card from the menu opens it; '#…' links on the page show their target's card.
  assert.match(js, /:scope > details:not\(\[open\]\)/);
  assert.match(js, /closest\('#workspace a\[href\^="#"\]'\)/);
  const calls = {
    '학생용_프로그램/essay.js': ['나와 공유된 학급', '학생 목록', '보관된 학급', '과제·제출 현황'],
    'cloud/site/cloud-learning-ui.js': ['문제은행', '과제·제출 현황', '내 수업'],
    'cloud/site/cloud-attendance-teacher-ui.js': ['학생별 출결'],
    'cloud/site/cloud-adaptive-diagnostics-ui.js': ['진단 현황 및 추천 검토', '진단 경로 만들기', '진단 경로 수정'],
    'cloud/site/cloud-class-focus-ui.js': ['현재 집중 상태'],
    'cloud/site/cloud-interactive-materials-ui.js': ['내 퀘스트', '이 학급에 낸 퀘스트'],
    'cloud/site/cloud-guardian-teacher-ui.js': ['현재 공유 중인 요약'],
  };
  // A new poll is its own card, titled with the poll's own title.
  assert.match(read('cloud/site/cloud-vote-ui.js'), /globalThis\.TeacherSidebar\?\.choose\(title\.value\.trim\(\)\);\n\s+await refresh\(\);/);
  for (const [rel, titles] of Object.entries(calls)) {
    const source = read(rel);
    for (const title of titles) {
      assert.ok(source.includes("globalThis.TeacherSidebar?.choose('" + title + "')"), rel + ' shows ' + title);
      // The named card exists in the code (a typo would silently do nothing).
      assert.ok(/card\(|section\(|gCard\(/.test(source) && read(rel === 'cloud/site/cloud-learning-ui.js' && title === '문제은행' ? '학생용_프로그램/essay-problem.js' : rel === 'cloud/site/cloud-learning-ui.js' && title === '과제·제출 현황' ? '학생용_프로그램/essay.js' : rel).includes("'" + title + "'"), 'card title exists: ' + title);
    }
  }
});

test('rows end with a count and the wide panel folds to its icons (glisse Sidebar)', () => {
  // The count comes from the heading's badge ('8명') or, for a few list cards, from their items; none when empty.
  assert.match(js, /\[\/\^과제·제출 현황\$\/, ':scope > \.card', '개'\]/);
  assert.match(js, /\[\/\^보호자 연결 요청\$\/, '\.guardian-share-link', '건'\]/);
  assert.match(js, /return n \? \{ shown: String\(n\), said: n \+ rule\[2\] \} : null;/);
  // Counts follow the page even when its cards stay the same (a new notice, a new problem).
  assert.match(js, /\{ paintCounts\(\); return; \}/);
  // Every row has an icon; two rows of one list never share one (the folded panel shows only icons).
  assert.match(js, /if \(used\.has\(icon\)\) icon = '';/);
  assert.match(js, /box\.classList\.add\('tsb-icon-letter'\)/);
  // The fold button says what it does and is kept in this browser.
  assert.match(js, /const RAIL_STORE = 'thinkgrow-teacher-card-rail';/);
  assert.match(js, /foldButton\.setAttribute\('aria-expanded', String\(!on\)\);/);
  assert.match(js, /on \? '카드 목록 펼치기' : '카드 목록 접기'/);
  // Folded: a narrow column, the names hidden only from sight (screen readers still read them), the page wider.
  assert.match(css, /body\[data-role="teacher"\]\.tsb-rail \{ --tsb-w: 68px; \}/);
  assert.match(css, /\.tsb-rail \.tsb-label \{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset\(50%\);/);
  // Narrow screens keep the chip row: no icons, no fold button, the count stays.
  const narrow = css.slice(css.indexOf('@media (max-width: 1099.98px)'));
  assert.match(narrow, /\.tsb-icon \{ display: none; \}/);
  assert.match(css, /body\[data-role="teacher"\]\.teacher-app-view\.tsb-ready \.tsb-fold \{ display: none; \}/);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\) \{\n  body\[data-role="teacher"\]\.teacher-app-view\.tsb-ready :is\(\.tsb, main\) \{ transition: none !important; \}/);
  assert.match(css, /theme-high-contrast\.teacher-app-view\.tsb-ready :is\(\.tsb-count, \.tsb-icon-letter\)/);
});
