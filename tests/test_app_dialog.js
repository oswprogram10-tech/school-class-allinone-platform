'use strict';
// Static and VM checks for the shared teacher/student app dialog. Synthetic
// values only; no browser, network, or student data.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.join(__dirname, '..');
const dialogScript = fs.readFileSync(path.join(root, '학생용_프로그램', 'app-dialog.js'), 'utf8');
const CONVERTED = [
  '학생용_프로그램/essay.js',
  '학생용_프로그램/essay-extra.js',
  '학생용_프로그램/essay-stage2.js',
  '학생용_프로그램/essay-stage3.js',
  '학생용_프로그램/essay-foundation.js',
  '학생용_프로그램/inquiry.js',
  '교사용_프로그램/inquiry.js',
  '학생용_프로그램/worksheet.js',
  'cloud/site/cloud-learning-ui.js',
  'cloud/site/cloud-guardian-teacher-ui.js',
  'cloud/site/cloud-ai-tutoring-ui.js',
  'cloud/site/cloud-wellbeing-ui.js',
  'cloud/site/cloud-seating-ui.js',
  'cloud/site/cloud-backup-ui.js',
  'cloud/site/cloud-adaptive-diagnostics-ui.js',
  'cloud/site/cloud-network-diagnostics-ui.js',
  'cloud/site/cloud-class-showcase-ui.js',
  'cloud/site/cloud-class-points-ui.js',
  'cloud/site/cloud-class-focus-ui.js',
  'cloud/site/cloud-attendance-teacher-ui.js',
  'cloud/site/cloud-classroom-diagnostics-ui.js',
  'cloud/site/cloud-external-links-ui.js',
  'cloud/site/cloud-interactive-materials-ui.js',
  'cloud/site/cloud-signup-ui.js',
  '학생용_프로그램/essay-curriculum.js',
  '학생용_프로그램/essay-setup.js',
  'cloud/site/school-admin.js',
];

function fakeElement() {
  const handlers = new Map();
  return {
    hidden: false, textContent: '', open: false, focused: 0, closeCalls: 0, value: '',
    classList: {
      values: new Set(),
      add(name) { this.values.add(name); },
      remove(name) { this.values.delete(name); },
      contains(name) { return this.values.has(name); },
    },
    addEventListener(type, handler) {
      const list = handlers.get(type) || [];
      list.push(handler);
      handlers.set(type, list);
    },
    removeEventListener(type, handler) {
      const list = handlers.get(type) || [];
      const index = list.indexOf(handler);
      if (index > -1) list.splice(index, 1);
    },
    emit(type, event = { preventDefault() {} }) {
      for (const handler of [...(handlers.get(type) || [])]) handler(event);
    },
    showModal() { this.open = true; },
    close() { this.open = false; this.closeCalls += 1; },
    focus() { this.focused += 1; },
    append() {},
    setAttribute() {},
  };
}

function dialogParts() {
  return { dialog: fakeElement(), title: fakeElement(), message: fakeElement(),
    field: fakeElement(), input: fakeElement(), ok: fakeElement(), cancel: fakeElement() };
}

function loadCreateAppDialog() {
  const context = { window: {}, document: { activeElement: null, getElementById: () => null } };
  vm.runInNewContext(dialogScript, context);
  return context.window.createAppDialog;
}

test('App dialog: confirm resolves true on OK and false on cancel or Esc', async () => {
  const createAppDialog = loadCreateAppDialog();
  const parts = dialogParts();
  const ask = createAppDialog(parts);

  let answer = ask('삭제할까요?', { okLabel: '삭제', danger: true });
  assert.equal(parts.title.textContent, '확인');
  assert.equal(parts.message.textContent, '삭제할까요?');
  assert.equal(parts.ok.textContent, '삭제');
  assert.equal(parts.ok.classList.contains('is-danger'), true);
  assert.equal(parts.cancel.focused, 1);
  parts.ok.emit('click');
  assert.equal(await answer, true);
  assert.equal(parts.dialog.closeCalls, 1);

  answer = ask('취소할까요?');
  assert.equal(parts.ok.classList.contains('is-danger'), false);
  parts.cancel.emit('click');
  assert.equal(await answer, false);

  answer = ask('Esc로 닫을까요?');
  parts.dialog.emit('cancel');
  assert.equal(await answer, false);

  answer = ask('알림입니다.', { alertOnly: true, okLabel: '확인' });
  assert.equal(parts.cancel.hidden, true);
  parts.ok.emit('click');
  assert.equal(await answer, true);
});

test('App dialog: prompt mode resolves the text or null', async () => {
  const createAppDialog = loadCreateAppDialog();
  const parts = dialogParts();
  const ask = createAppDialog(parts);

  let answer = ask('이유를 입력하세요.', { title: '입력', prompt: { value: '처음 값' } });
  assert.equal(parts.title.textContent, '입력');
  assert.equal(parts.field.hidden, false);
  assert.equal(parts.input.value, '처음 값');
  assert.equal(parts.input.focused, 1);
  parts.input.value = '새 값';
  parts.ok.emit('click');
  assert.equal(await answer, '새 값');

  answer = ask('취소하면 null', { prompt: { value: '버릴 값' } });
  parts.cancel.emit('click');
  assert.equal(await answer, null);

  answer = ask('일반 확인');
  assert.equal(parts.field.hidden, true);
  parts.ok.emit('click');
  assert.equal(await answer, true);
});

test('App dialog: creates its dialog once on first use', () => {
  const created = [];
  const body = { appended: 0, append() { this.appended += 1; } };
  const context = {
    window: {},
    document: {
      activeElement: null,
      body,
      createElement(tag) {
        const element = fakeElement();
        created.push({ tag, element });
        return element;
      },
    },
  };
  vm.runInNewContext(dialogScript, context);
  context.window.appConfirm('첫 번째');
  const afterFirst = created.length;
  context.window.appConfirm('두 번째');
  assert.equal(created.length, afterFirst, 'no second dialog is built');
  assert.equal(created.filter(item => item.tag === 'dialog').length, 1);
  assert.equal(body.appended, 1);
});

test('App dialog: converted files have no native dialogs', () => {
  const stripComments = source => source.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
  for (const file of CONVERTED) {
    const source = fs.readFileSync(path.join(root, file), 'utf8');
    assert.doesNotMatch(stripComments(source), /\b(window\.)?(confirm|alert|prompt)\(/, file);
  }
});

test('App dialog: bundles and pages load app-dialog first', () => {
  const pages = [
    '학생용_프로그램/essay.html', '교사용_프로그램/essay.html',
    '학생용_프로그램/inquiry.html', '학생용_프로그램/worksheet.html',
  ];
  for (const page of pages) {
    const html = fs.readFileSync(path.join(root, page), 'utf8');
    assert.match(html, /<link rel="stylesheet" href="\/학생용_프로그램\/app-dialog\.css">/, page);
  }
  const inquiry = fs.readFileSync(path.join(root, '학생용_프로그램/inquiry.html'), 'utf8');
  assert.ok(inquiry.indexOf('/학생용_프로그램/app-dialog.js') > -1);
  assert.ok(inquiry.indexOf('/학생용_프로그램/app-dialog.js') < inquiry.indexOf('inquiry.js'));
  const schoolAdmin = fs.readFileSync(path.join(root, 'cloud/site/school-admin.html'), 'utf8');
  assert.match(schoolAdmin, /<link rel="stylesheet" href="\/학생용_프로그램\/app-dialog\.css">/);
  assert.ok(schoolAdmin.indexOf('/학생용_프로그램/app-dialog.js') > -1);
  assert.ok(schoolAdmin.indexOf('/학생용_프로그램/app-dialog.js') < schoolAdmin.indexOf('/school-admin.js'));
  const worksheet = fs.readFileSync(path.join(root, '학생용_프로그램/worksheet.html'), 'utf8');
  assert.ok(worksheet.indexOf('/학생용_프로그램/app-dialog.js') > -1);
  assert.ok(worksheet.indexOf('/학생용_프로그램/app-dialog.js') < worksheet.indexOf('worksheet.js'));

  // One script order for both bundles: the dialog loads first; offline storage
  // and the class game signal (installed version) are for students only.
  const manifest = fs.readFileSync(path.join(root, '서버/essay_bundle_manifest.py'), 'utf8');
  assert.match(manifest, /DIALOG = \(STUDENT_DIR \+ "app-dialog\.js",\)/);
  assert.match(manifest, /STUDENT_ONLY = \(STUDENT_DIR \+ "essay-offline\.js", STUDENT_DIR \+ "class-game-signal\.js"\)/);
  assert.equal((manifest.match(/class-game-signal\.js/g) || []).length, 1, 'class-game-signal.js only in STUDENT_ONLY');
  assert.match(manifest, /return DIALOG \+ COMMON \+ TEACHER_ONLY/);
  assert.match(manifest, /return DIALOG \+ STUDENT_ONLY \+ COMMON/);

  const prepare = fs.readFileSync(path.join(root, 'scripts/firebase_prepare.py'), 'utf8');
  const bundle = prepare.slice(prepare.indexOf('def essay_bundle'), prepare.indexOf('\ndef ', prepare.indexOf('def essay_bundle') + 1));
  assert.match(bundle, /paths = list\(essay_script_paths\(teacher\)\)/);

  const server = fs.readFileSync(path.join(root, '서버/start_server.py'), 'utf8');
  assert.match(server, /sources = essay_script_paths\(teacher\)/);
});
