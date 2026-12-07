// The online backup card has one home (설정 → 계정·데이터·백업); onboarding only points there.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..');

test('onboarding shows a pointer to settings instead of the backup form', async () => {
  const calls = [], rendered = [], scrolled = [];
  function element(tag, text, attrs) { return { tag, text, ...attrs, children: [], append(...c) { this.children.push(...c); } }; }
  const ctx = vm.createContext({
    el: element,
    card: (parent, title) => { const box = element('section', title); parent.push(box); return box; },
    button: (label, action) => ({ tag: 'button', text: label, click: action }),
    render: async view => { rendered.push(view); },
    api: async action => { calls.push(action); throw new Error('no network in this test'); },
    onboardingView: async parent => { parent.push('original-onboarding'); },
    document: { getElementById: id => ({ scrollIntoView: options => scrolled.push([id, options.block]) }) }
  });
  vm.runInContext(fs.readFileSync(path.join(root, 'cloud/site/cloud-backup-ui.js'), 'utf8'), ctx);
  const page = [];
  await ctx.onboardingView(page);
  assert.equal(page[0], 'original-onboarding');
  assert.equal(page[1].text, '온라인 백업·이메일 인증');
  assert.deepEqual(calls, [], 'onboarding must not load the backup policy any more');
  const open = page[1].children.find(child => child.tag === 'button');
  await open.click();
  assert.deepEqual(rendered, ['records']);
  // It lands on the '기록·백업' card, which the teacher card menu then shows (it shows one card at a time).
  assert.deepEqual(scrolled, [['settings-records', 'start']]);
  assert.equal(typeof ctx.cloudBackupPanel, 'function', 'the settings page still renders the backup form');
});
