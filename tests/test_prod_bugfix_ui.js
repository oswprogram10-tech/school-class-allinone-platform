// BUGFIX-A (2026-11-18): production screen bugs in the teacher app.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Normalise CRLF so the slicing below works on Windows checkouts too.
const read = file => fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n');

// Minimal DOM: enough to build screens and inspect the result.
class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this._text = ''; this.value = ''; }
  set textContent(value) { this._text = String(value); }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener() {}
  get firstChild() { return this.children[0]; }
  find(predicate, found = []) {
    if (predicate(this)) found.push(this);
    this.children.forEach(child => child.find && child.find(predicate, found));
    return found;
  }
}
function el(tag, value, props = {}) {
  const node = new Node(tag);
  if (value !== undefined && value !== null) node.textContent = value;
  Object.assign(node, props);
  return node;
}
function option(select, value, label) { select.append(el('option', label, {value})); }

function baseContext(extra = {}) {
  const styles = [];
  const context = {
    el, option, console, URLSearchParams, Promise, Date, Array, Object, String,
    add(parent, ...nodes) { parent.append(...nodes); return parent; },
    card(parent, title) { const box = el('section', null, {className: 'card'}); if (title) box.append(el('h2', title)); parent.append(box); return box; },
    button(label, action) { return el('button', label, {action}); },
    teacherNavGroups: () => [{id: 'learn', items: []}, {id: 'settings', items: []}],
    studentNavGroups: () => [],
    openUtilityPanel: async () => {},
    beforeNavigate: async () => {}, cleanup: () => {}, showError: error => { throw error; },
    notice() {}, appConfirm: async () => true, render: async () => {},
    classes: [], classId: '', navContext: {group: '', label: ''},
    setNavContext(group, label) { context.navContext = {group, label}; },
    $: () => context.workspace,
    workspace: el('div'),
    renderPrimaryNav() {},
    api: async () => ({}),
    document: {createElement: () => ({}), head: {append: style => styles.push(style)}},
    styles,
    // Stand-ins for the shared helpers essay.js provides (X1/X2).
    leaveCurrentView: async () => {},
    mountUtilityShell(group, label, {className = ''} = {}) {
      context.setNavContext(group, label);
      const root = context.workspace;
      root.replaceChildren();
      const crumb = el('div', null, {className: 'page-context'});
      crumb.append(el('span', group), el('span', '/'), el('strong', label));
      const content = el('div', null, {className: ('utility-view ' + className).trim()});
      root.append(crumb, content);
      return content;
    },
    watchClassChange: () => () => {},
    section(parent, title, description) { const box = context.card(parent, title); if (description) box.append(el('p', description, {className: 'utility-help'})); return box; },
    labelled(text, control) { const label = el('label', text, {className: 'utility-field'}); label.append(control); return label; },
    empty(parent, message) { parent.append(el('p', message)); },
    statusText: value => value || '',
    ...extra,
  };
  return context;
}

test('attendance and guardian cards use the card class, theme tokens, and the real menu group in the breadcrumb', async () => {
  for (const [file, kind, cardClass] of [
    ['cloud/site/cloud-attendance-teacher-ui.js', 'attendance', 'card attendance-card'],
    ['cloud/site/cloud-guardian-teacher-ui.js', 'guardian-sharing', 'card guardian-share-card']]) {
    const source = read(file);
    assert.ok(source.includes(cardClass), file + ' must add the card class');
    const css = source.slice(source.indexOf('style.textContent = `'), source.indexOf('`;'));
    assert.ok(!/background:#fff(?![0-9a-fA-F])/.test(css), file + ' still hardcodes a white background');
    for (const color of ['#687985', '#455762', '#243440', '#d7e0e6', '#dfe7ec']) assert.ok(!css.includes(color), file + ' still hardcodes ' + color);
    assert.ok(css.includes('var(--tg-text)') && css.includes('var(--tg-line)'), file + ' uses the --tg-* tokens');
    assert.ok(!/var\(--(muted|ink|line|surface|surface-muted)/.test(css), file + ' still uses the old tokens');
    assert.ok(!/setNavContext\('/.test(source), file + ' must not hardcode the breadcrumb');

    const context = baseContext();
    vm.runInNewContext(source, context);
    try { await context.openUtilityPanel(kind, '우리 반', '메뉴 이름'); } catch (_) { /* later rendering is not under test */ }
    assert.deepEqual(context.navContext, {group: '우리 반', label: '메뉴 이름'});
    const crumb = context.workspace.children[0];
    assert.equal(crumb.children[0].textContent, '우리 반');
    assert.equal(crumb.children[2].textContent, '메뉴 이름');
  }
});

const wbRows = [{class_id: 'c1', name: '3학년 1반', role: 'owner'}, {class_id: 'c2', name: '3학년 2반', role: 'owner'}];
async function openWellbeing({classId, known, rows = wbRows}) {
  const calls = [];
  const context = baseContext({
    classId,
    classes: known,
    api: async route => { calls.push(route); return route === 'wellbeing-classes' ? {classes: rows} : {students: [], history: [], class_name: 'x'}; },
  });
  vm.runInNewContext(read('cloud/site/cloud-wellbeing-ui.js'), context);
  try { await context.openUtilityPanel('wellbeing', '수업하기', '마음 체크인·지원'); } catch (_) { /* later rendering is not under test */ }
  return {context, calls, selects: context.workspace.find(node => node.tag === 'select'),
    text: context.workspace.textContent};
}
const NOTE = '지원 담당으로 허용된 학급도 있어 이 화면에서 학급을 따로 고릅니다.';

test('wellbeing: every listed class is in the top-bar list -> no own picker, top-bar class is used', async () => {
  const {calls, selects, text} = await openWellbeing({classId: 'c2', known: [{id: 'c1'}, {id: 'c2'}]});
  assert.equal(selects.length, 0, 'no class select');
  assert.ok(!text.includes(NOTE));
  assert.ok(calls.some(route => route.includes('class_id=c2')), 'state is read for the top-bar class');
  assert.ok(!calls.some(route => route.includes('class_id=c1')));
});

test('wellbeing: a listed class missing from the top-bar list keeps a picker, one-line note, and starts on the top-bar class', async () => {
  const {selects, text} = await openWellbeing({classId: 'c2', known: [{id: 'c1'}]});
  assert.ok(selects.length >= 1, 'class select is rendered');
  assert.deepEqual(selects[0].children.map(item => item.textContent), ['3학년 1반', '3학년 2반']);
  assert.equal(selects[0].value, 'c2');
  assert.ok(text.includes(NOTE));
  // A top-bar class that is not in the list falls back to the first class.
  const other = await openWellbeing({classId: 'zzz', known: [{id: 'c1'}]});
  assert.equal(other.selects[0].value, 'c1');
});

test('wellbeing: a single support-only class still shows the picker and note', async () => {
  const {selects, text} = await openWellbeing({classId: 'c9', known: [{id: 'c1'}],
    rows: [{class_id: 'c9', name: '지원 학급', role: 'support'}]});
  assert.equal(selects.length, 1);
  assert.ok(text.includes(NOTE));
});

test('wellbeing: no picker and a top-bar class outside the list asks for a class', async () => {
  const {selects, text} = await openWellbeing({classId: 'zzz', known: [{id: 'c1'}, {id: 'c2'}]});
  assert.equal(selects.length, 0);
  assert.ok(text.includes('위쪽에서 학급을 골라 주세요.'));
});

test('el(label, text, control) misuse is gone: controls are appended inside the label', () => {
  const skip = new Set(['cloud-adaptive-diagnostics-ui.js']); // card C owns this file
  const files = fs.readdirSync('cloud/site').filter(name => name.endsWith('.js') && !skip.has(name)).map(name => 'cloud/site/' + name)
    .concat(fs.readdirSync('학생용_프로그램').filter(name => name.endsWith('.js')).map(name => '학생용_프로그램/' + name));
  // These files define their own el(tag, className, text) helper, where a third argument is the text.
  const ownEl = new Set(['migration-connect.js', 'help-request-widget.js', 'login-leaf.js']);
  // Later files with the same helper (games hall, games collage, popular marketplace) are recognised by it.
  const ownHelper = /(?:function\s+el\s*|(?:const|let)\s+el\s*=\s*)\(\s*tag\s*,\s*className\s*,\s*text\s*\)/;
  const bad = [];
  for (const file of files) {
    if (ownEl.has(path.basename(file))) continue;
    const source = read(file);
    if (ownHelper.test(source)) continue;
    const pattern = /\bel\(\s*'(?:label|div|p|span|section|fieldset|button|a)'\s*,\s*(?:'[^']*'|"[^"]*"|`[^`]*`|[\w.$]+)\s*,\s*([^{\s][^\n]{0,30})/g;
    let match;
    while ((match = pattern.exec(source))) bad.push(file + ': ' + match[0]);
  }
  assert.deepEqual(bad, []);
  // The shared labelled(text, control) in essay.js replaced the per-module copies.
  for (const file of ['cloud/site/cloud-ai-tutoring-ui.js', 'cloud/site/cloud-interactive-materials-ui.js']) {
    assert.ok(!read(file).includes('function labelled('), file);
  }
});

test('labelled() helper keeps the control inside the label', () => {
  const source = read('학생용_프로그램/essay.js');
  const start = source.indexOf('function labelled(text,control)');
  assert.ok(start >= 0);
  const code = source.slice(start, source.indexOf('\n}\n', start) + 3);
  const context = {el};
  vm.runInNewContext(code + '\nthis.labelled = labelled;', context);
  const select = el('select');
  const label = context.labelled('학급', select);
  assert.equal(label.tag, 'label');
  assert.ok(label.children.includes(select));
  assert.equal(label.textContent, '학급');
});
test('teacher footer is written for teachers; the student page keeps its own wording', () => {
  const teacher = read('교사용_프로그램/essay.html');
  assert.match(teacher, /<footer>학생 답안과 평가 결과는 해당 학생과 담당 교사만 볼 수 있습니다\. 개인정보 처리 문의는 학교 개인정보 담당자에게 해 주세요\.<\/footer>/);
  assert.match(read('학생용_프로그램/essay.html'), /<footer>답안과 평가 결과는 본인과 담당 선생님만/);
});

test('teacher login note and tutoring module use teacher wording and theme tokens', () => {
  assert.ok(!read('교사용_프로그램/essay.html').includes('본인과 담당 선생님만'));
  assert.match(read('교사용_프로그램/essay.html'), /login-privacy">학생 답안과 평가 결과는 해당 학생과 담당 교사만/);
  const source = read('cloud/site/cloud-ai-tutoring-ui.js');
  const css = source.slice(source.indexOf('style.textContent = `'), source.indexOf('`;'));
  for (const color of ['#687985', '#455762', '#243440', '#d7e0e6', '#dfe7ec']) assert.ok(!css.includes(color), color);
  assert.ok(!/var\(--(muted|ink|line|surface|surface-muted)/.test(css), 'old tokens are gone');
});
