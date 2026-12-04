// O26: the teacher inquiry card disables "수정" for a finished activity (and nothing opens or is sent), other statuses unchanged.
// Same harness as tests/test_inquiry_subject_form.js (real inquiry.js in a page, recorded fetch).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');
const browserOptions = require('./browser_launch_options');

const root = path.resolve(__dirname, '..');
const inquirySource = fs.readFileSync(path.join(root, '교사용_프로그램', 'inquiry.js'), 'utf8');
const essaySource = fs.readFileSync(path.join(root, '학생용_프로그램', 'essay.js'), 'utf8');
const subjectLine = essaySource.match(/^const SUBJECT_OPTIONS = \[[^\]]*\];$/m)[0];
const REASON = '종료된 활동은 수정할 수 없습니다.';
const STATUSES = ['waiting', 'in_progress', 'paused', 'finished'];

async function openPage(browser) {
  const page = await browser.newPage();
  await page.setContent('<body><div id="root"></div></body>');
  await page.evaluate(statuses => {
    window.__posts = [];
    window.appConfirm = async () => true;
    window.classId = 'c1';
    const base = { class_id: 'c1', class_name: '1반', learning_goal: '목표', expected_duration: 40,
      group_count: 0, member_count: 0, entry_code: 'ABC123', stages: ['a', 'b'], current_stage_index: 0, mission_config: {} };
    const activities = statuses.map((status, i) => ({ ...base, id: `act_${status}`, status, title: `${status} 탐구`, created_at: String(9 - i) }));
    window.fetch = async (url, options = {}) => {
      const u = String(url);
      if (options.method === 'POST') window.__posts.push({ url: u, body: JSON.parse(options.body) });
      const body = u.startsWith('/api/inquiry/classes') ? [{ id: 'c1', name: '1반', student_count: 3 }]
        : u.startsWith('/api/inquiry/available-resources') ? { quizzes: [], games: [] }
        : u.startsWith('/api/inquiry/activities') ? activities : {};
      return { ok: true, status: 200, json: async () => body };
    };
  }, STATUSES);
  await page.addScriptTag({ content: subjectLine });
  await page.addScriptTag({ content: inquirySource });
  await page.evaluate(() => window.ThinkGrowInquiryTeacher.mount(document.getElementById('root'), {}));
  await page.waitForSelector('.btn-edit-act[data-id="act_finished"]');
  return page;
}

const modalOpen = page => page.evaluate(() => {
  const form = document.querySelector('#inq-activityForm');
  return !!form && form.offsetParent !== null;
});

test('finished card: edit button disabled with reason; other buttons stay enabled', async () => {
  const browser = await chromium.launch(browserOptions);
  try {
    const page = await openPage(browser);
    const state = await page.evaluate(() => {
      const edit = document.querySelector('.btn-edit-act[data-id="act_finished"]');
      const sel = cls => document.querySelector(`.${cls}[data-id="act_finished"]`);
      return {
        editDisabled: edit.disabled, title: edit.getAttribute('title'),
        open: sel('btn-open-workspace').disabled, clone: sel('btn-clone-act').disabled, del: sel('btn-delete-act').disabled,
        sameParent: [sel('btn-open-workspace'), sel('btn-clone-act'), sel('btn-delete-act')].every(b => b.parentElement === edit.parentElement),
      };
    });
    assert.equal(state.editDisabled, true);
    assert.equal(state.title, REASON);
    assert.equal(state.open, false);
    assert.equal(state.clone, false);
    assert.equal(state.del, false);
    assert.equal(state.sameParent, true);
  } finally {
    await browser.close();
  }
});

test('waiting / in_progress / paused cards: edit button enabled and has no title', async () => {
  const browser = await chromium.launch(browserOptions);
  try {
    const page = await openPage(browser);
    for (const status of ['waiting', 'in_progress', 'paused']) {
      const state = await page.evaluate(id => {
        const edit = document.querySelector(`.btn-edit-act[data-id="${id}"]`);
        return { disabled: edit.disabled, hasTitle: edit.hasAttribute('title') };
      }, `act_${status}`);
      assert.deepEqual(state, { disabled: false, hasTitle: false }, status);
    }
  } finally {
    await browser.close();
  }
});

test('finished card: clicking edit (even forced) opens no form and sends no activity-update; other statuses open it', async () => {
  const browser = await chromium.launch(browserOptions);
  try {
    const page = await openPage(browser);
    await page.click('.btn-edit-act[data-id="act_finished"]', { force: true, timeout: 2000 }).catch(() => {});
    await page.evaluate(() => document.querySelector('.btn-edit-act[data-id="act_finished"]').click());
    assert.equal(await modalOpen(page), false, 'no edit form for a finished activity');
    assert.equal(await page.evaluate(() => window.__posts.length), 0, 'nothing was sent');

    for (const status of ['waiting', 'in_progress', 'paused']) {
      await page.click(`.btn-edit-act[data-id="act_${status}"]`);
      assert.equal(await modalOpen(page), true, `edit form opens for ${status}`);
      assert.equal(await page.inputValue('#inq-formTitle'), `${status} 탐구`);
      await page.click('#inq-btnCancelModal');
      assert.equal(await modalOpen(page), false);
    }
    assert.equal(await page.evaluate(() => window.__posts.length), 0);
  } finally {
    await browser.close();
  }
});
