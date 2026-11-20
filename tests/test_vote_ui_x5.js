// X5b: online teacher vote screen. Pure roulette math, motion plan, menu switch and source rules.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-vote-ui.js'), 'utf8');

function load({cloud}) {
  const items = () => [{id: 'live', items: [{href: 'vote.html', id: 'cloud-vote-link', label: '익명 투표·룰렛', description: 'd'}]}];
  const context = {
    teacherNavGroups: items, openUtilityPanel: async () => {}, mountUtilityShell: () => null, watchClassChange: () => () => {},
    isCloudMode: () => cloud, role: 'teacher', document: {createElement: () => ({}), head: {append() {}}},
  };
  context.window = context;
  vm.createContext(context);
  vm.runInContext(source.replace(/^'use strict';/, ''), context);
  return context;
}

test('rouletteTargetAngle puts the winner slice center under the pointer for 2..20 slices', () => {
  const ui = load({cloud: true}).window.ThinkGrowVoteUi;
  for (let count = 2; count <= 20; count += 1) {
    const ids = Array.from({length: count}, (_, index) => 'o' + index);
    const slice = 360 / count;
    for (let index = 0; index < count; index += 1) {
      for (const turns of [0, 1, 5]) {
        const angle = ui.rouletteTargetAngle(ids, ids[index], turns);
        // After rotating clockwise by `angle`, the slice center sits at (center + angle) from the top, which must be 0 mod 360.
        const landed = (((index + 0.5) * slice + angle) % 360 + 360) % 360;
        assert.ok(Math.min(landed, 360 - landed) < 1e-9, `${count} slices, #${index}, turns ${turns}: ${landed}`);
        assert.ok(angle >= turns * 360 && angle < (turns + 1) * 360, 'full turns kept');
      }
    }
  }
});

test('rouletteTargetAngle boundaries and bad input', () => {
  const ui = load({cloud: true}).window.ThinkGrowVoteUi;
  assert.equal(ui.rouletteTargetAngle(['a', 'b'], 'a', 0), 270);
  assert.equal(ui.rouletteTargetAngle(['a', 'b'], 'b', 0), 90);
  assert.equal(ui.rouletteTargetAngle(['a', 'b', 'c', 'd'], 'a', 5), 1800 + 315);
  assert.throws(() => ui.rouletteTargetAngle(['a'], 'a'), {name: 'RangeError'});
  assert.throws(() => ui.rouletteTargetAngle(['a', 'b'], 'z'), {name: 'RangeError'});
  assert.throws(() => ui.rouletteTargetAngle(null, 'a'), {name: 'RangeError'});
});

test('reduced motion: no transition and no waiting', () => {
  const ui = load({cloud: true}).window.ThinkGrowVoteUi;
  assert.deepEqual({...ui.rouletteMotion(true)}, {transition: 'none', announceDelayMs: 0});
  const normal = ui.rouletteMotion(false);
  assert.match(normal.transition, /^transform 3\.5s cubic-bezier\(\.17,\.67,\.21,1\)$/);
  assert.equal(normal.announceDelayMs, 3500);
});

test('menu entry becomes a utility only online with the module loaded', () => {
  const online = load({cloud: true});
  const entry = online.teacherNavGroups()[0].items[0];
  assert.equal(entry.utility, 'vote');
  assert.equal(entry.id, 'cloud-vote-link');
  assert.equal(entry.href, undefined);
  const lan = load({cloud: false});
  const kept = lan.teacherNavGroups()[0].items[0];
  assert.equal(kept.href, 'vote.html');
  assert.equal(kept.utility, undefined);
});

test('source rules: shared shell, class watch, no fixed colors, no own class select, text only', () => {
  assert.match(source, /mountUtilityShell\(group, label, \{className: 'vote-view'\}\)/);
  assert.match(source, /watchClassChange\(content/);
  assert.match(source, /leaveCurrentView\(\)/);
  assert.match(source, /aria-live/);
  assert.match(source, /prefers-reduced-motion/);
  assert.doesNotMatch(source, /#[0-9a-fA-F]{3,8}\b|\brgba?\(/);
  assert.doesNotMatch(source, /innerHTML/);
  assert.doesNotMatch(source, /classSelect|roomSelect/);
  assert.match(source, /clearInterval\(state\.timer\)/);
});

test('student page keeps the QR link shape and has no teacher controls', () => {
  const student = fs.readFileSync(path.join(root, 'cloud', 'site', 'cloud-vote.js'), 'utf8');
  assert.doesNotMatch(student, /toggle-results|roulette-spin|refresh-code|vote\/create/);
  assert.match(student, /\/교사용_프로그램\/essay\.html\?view=vote/);
  assert.match(student, /verify-code/);
  assert.match(student, /selected_option_ids/);
});
