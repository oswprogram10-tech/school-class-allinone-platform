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
    assert.ok(css.includes('var(--muted)') && css.includes('var(--ink)') && css.includes('var(--line)'));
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

test('wellbeing class selector shows class names and starts on the top-bar class', async () => {
  const rows = [{class_id: 'c1', name: '3학년 1반', role: 'owner'}, {class_id: 'c2', name: '3학년 2반', role: 'owner'}];
  const context = baseContext({
    classId: 'c2',
    api: async route => route === 'wellbeing-classes' ? {classes: rows} : {students: [], history: [], class_name: 'x'},
  });
  vm.runInNewContext(read('cloud/site/cloud-wellbeing-ui.js'), context);
  try { await context.openUtilityPanel('wellbeing', '수업하기', '마음 체크인·지원'); } catch (_) { /* later rendering is not under test */ }
  const selects = context.workspace.find(node => node.tag === 'select');
  assert.ok(selects.length >= 1, 'class select is rendered');
  const labels = selects[0].children.map(item => item.textContent);
  assert.deepEqual(labels, ['3학년 1반', '3학년 2반']);
  assert.equal(selects[0].value, 'c2');

  // A global class that is not in the list falls back to the first class.
  const other = baseContext({classId: 'zzz', api: async route => route === 'wellbeing-classes' ? {classes: rows} : {students: [], history: []}});
  vm.runInNewContext(read('cloud/site/cloud-wellbeing-ui.js'), other);
  try { await other.openUtilityPanel('wellbeing', '수업하기', '마음 체크인·지원'); } catch (_) {}
  assert.equal(other.workspace.find(node => node.tag === 'select')[0].value, 'c1');
});

test('el(label, text, control) misuse is gone: controls are appended inside the label', () => {
  const skip = new Set(['cloud-adaptive-diagnostics-ui.js']); // card C owns this file
  const files = fs.readdirSync('cloud/site').filter(name => name.endsWith('.js') && !skip.has(name)).map(name => 'cloud/site/' + name)
    .concat(fs.readdirSync('학생용_프로그램').filter(name => name.endsWith('.js')).map(name => '학생용_프로그램/' + name));
  // These files define their own el(tag, className, text) helper.
  const ownEl = new Set(['migration-connect.js', 'help-request-widget.js', 'login-leaf.js']);
  const bad = [];
  for (const file of files) {
    if (ownEl.has(path.basename(file))) continue;
    const source = read(file);
    const pattern = /\bel\(\s*'(?:label|div|p|span|section|fieldset|button|a)'\s*,\s*(?:'[^']*'|"[^"]*"|`[^`]*`|[\w.$]+)\s*,\s*([^{\s][^\n]{0,30})/g;
    let match;
    while ((match = pattern.exec(source))) bad.push(file + ': ' + match[0]);
  }
  assert.deepEqual(bad, []);
  for (const file of ['cloud/site/cloud-ai-tutoring-ui.js', 'cloud/site/cloud-interactive-materials-ui.js']) {
    assert.ok(read(file).includes('function labelled(text, control)'), file);
  }
});

test('labelled() helpers keep the control inside the label', () => {
  for (const file of ['cloud/site/cloud-ai-tutoring-ui.js', 'cloud/site/cloud-interactive-materials-ui.js']) {
    const source = read(file);
    const body = source.slice(source.indexOf('function labelled(text, control)'));
    const code = body.slice(0, body.indexOf('\n  }\n') + 4);
    const context = {el};
    vm.runInNewContext(code + '\nthis.labelled = labelled;', context);
    const select = el('select');
    const label = context.labelled('학급', select);
    assert.equal(label.tag, 'label');
    assert.equal(label.children[0], select);
    assert.equal(label.textContent, '학급');
  }
});

test('school privacy notice shows an item name before each value, in both student and teacher views', () => {
  const context = {el, console};
  vm.runInNewContext(read('학생용_프로그램/essay-extra.js') + '\nthis.policyNoticeList = policyNoticeList; this.labels = setupPolicyLabels;', context);
  const list = context.policyNoticeList({purpose: '학습 지원', retention: '졸업 후 1년', notice: '문의는 교무실', items: ''});
  assert.equal(list.tag, 'dl');
  assert.deepEqual(list.children.map(node => node.tag + ':' + node.textContent), [
    'dt:수집·이용 목적', 'dd:학습 지원', 'dt:개인정보 보유 기간', 'dd:졸업 후 1년', 'dt:학교 안내', 'dd:문의는 교무실']);
  assert.equal(context.policyNoticeList({}), null);
  // essay-setup.js reuses the same list instead of keeping a second copy.
  assert.ok(!read('학생용_프로그램/essay-setup.js').includes('const setupPolicyLabels'));
  assert.ok(read('학생용_프로그램/essay-setup.js').includes('setupPolicyLabels.forEach'));
  assert.equal(context.labels[0][1], '수집·이용 목적');
  for (const file of ['cloud/site/cloud-learning-ui.js', '학생용_프로그램/essay-extra.js']) {
    assert.ok(!/el\('p',\s*policy\[key\]\)/.test(read(file)) && !read(file).includes("if(policy[k])box.append(el('p',policy[k]))"), file);
    assert.ok(read(file).includes('policyNoticeList(policy)'), file);
  }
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
});
