// O8: the teacher inquiry activity form chooses a subject and sends it.
// Same harness as tests/test_inquiry_teacher_x5.js (real inquiry.js in a page, recorded fetch),
// with essay.js's SUBJECT_OPTIONS line loaded first as in the teacher bundle.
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
const SUBJECTS = ['국어', '수학', '사회', '과학', '영어', '도덕', '실과', '체육', '음악', '미술', '바른 생활', '슬기로운 생활', '즐거운 생활'];
// Keys handleSaveActivity sent before O8, in order.
const OLD_KEYS = ['class_id', 'title', 'learning_goal', 'guide', 'expected_duration', 'stages', 'mission_config', 'mode'];

test('template: subject select sits right under the activity title', () => {
  const template = inquirySource.slice(inquirySource.indexOf('const TEMPLATE = `'), inquirySource.indexOf('// Mount / unmount'));
  const title = template.indexOf('id="inq-formTitle"');
  const subject = template.indexOf('<select id="inq-formSubject"');
  const mode = template.indexOf('id="inq-formMode"');
  assert.ok(title > 0 && subject > title && subject < mode, 'formSubject between formTitle and formMode');
  assert.match(template.slice(title, subject), /<\/label>\s*<label>교과\s*$/);
  assert.match(inquirySource, /\[과학\] 물의 증발과 우리 생활 속 활용/, 'title placeholder unchanged');
});

async function openPage(browser) {
  const page = await browser.newPage();
  await page.setContent('<body><div id="root"></div></body>');
  await page.evaluate(() => {
    window.__posts = [];
    window.appConfirm = async () => true;
    window.classId = 'c1';
    const base = { class_id: 'c1', class_name: '1반', learning_goal: '목표', status: 'waiting', expected_duration: 40,
      group_count: 0, member_count: 0, entry_code: 'ABC123', stages: ['a', 'b'], current_stage_index: 0, mission_config: {} };
    const activities = [
      { ...base, id: 'act_social', title: '사회 탐구', subject: '사회', created_at: '3' },
      { ...base, id: 'act_old', title: '옛 탐구', created_at: '2' },
      { ...base, id: 'act_odd', title: '이상한 교과', subject: '물리학', created_at: '1' },
    ];
    window.fetch = async (url, options = {}) => {
      const u = String(url);
      if (options.method === 'POST') window.__posts.push({ url: u, body: JSON.parse(options.body) });
      const body = u.startsWith('/api/inquiry/classes') ? [{ id: 'c1', name: '1반', student_count: 3 }]
        : u.startsWith('/api/inquiry/available-resources') ? { quizzes: [], games: [] }
        : u.startsWith('/api/inquiry/activities') ? activities : {};
      return { ok: true, status: 200, json: async () => body };
    };
  });
  await page.addScriptTag({ content: subjectLine });
  await page.addScriptTag({ content: inquirySource });
  await page.evaluate(() => window.ThinkGrowInquiryTeacher.mount(document.getElementById('root'), {}));
  return page;
}

const selectState = page => page.evaluate(() => {
  const select = document.querySelector('#inq-formSubject');
  return { value: select.value, values: [...select.options].map(o => o.value), labels: [...select.options].map(o => o.textContent) };
});

async function submit(page) {
  const count = await page.evaluate(() => window.__posts.length);
  await page.evaluate(() => document.querySelector('#inq-activityForm').requestSubmit());
  await page.waitForFunction(n => window.__posts.length > n, count);
  return page.evaluate(() => window.__posts[window.__posts.length - 1]);
}

test('create: 13 options, default 과학, payload carries subject after the old keys', async () => {
  const browser = await chromium.launch(browserOptions);
  try {
    const page = await openPage(browser);
    await page.click('#inq-btnOpenCreateModal');
    const state = await selectState(page);
    assert.deepEqual(state.values, SUBJECTS);
    assert.deepEqual(state.labels, SUBJECTS);
    assert.equal(state.value, '과학');
    await page.fill('#inq-formTitle', '합성 탐구');
    await page.fill('#inq-formGoal', '합성 목표');
    let post = await submit(page);
    assert.equal(post.url, '/api/inquiry/activity-create');
    assert.deepEqual(Object.keys(post.body), [...OLD_KEYS, 'subject']);
    assert.equal(post.body.subject, '과학');

    await page.click('#inq-btnOpenCreateModal');
    assert.equal((await selectState(page)).value, '과학', 'a new form starts at 과학 again');
    assert.equal((await selectState(page)).values.length, 13, 'options are not added twice');
    await page.fill('#inq-formTitle', '합성 탐구 2');
    await page.fill('#inq-formGoal', '합성 목표');
    await page.selectOption('#inq-formSubject', '사회');
    post = await submit(page);
    assert.equal(post.body.subject, '사회');
  } finally {
    await browser.close();
  }
});

test('reopening the create form resets the subject to 과학 (after cancel, and after an edit form)', async () => {
  const browser = await chromium.launch(browserOptions);
  try {
    const page = await openPage(browser);
    const cancel = () => page.click('#inq-btnCancelModal');
    await page.click('#inq-btnOpenCreateModal');
    await page.selectOption('#inq-formSubject', '사회');
    assert.equal((await selectState(page)).value, '사회');
    await cancel();
    await page.click('#inq-btnOpenCreateModal');
    assert.equal((await selectState(page)).value, '과학', 'create form after cancel');
    await cancel();
    await page.click('.btn-edit-act[data-id="act_social"]');
    assert.equal((await selectState(page)).value, '사회');
    await cancel();
    await page.click('#inq-btnOpenCreateModal');
    assert.equal((await selectState(page)).value, '과학', 'create form after an edit form');
    assert.equal(await page.evaluate(() => window.__posts.length), 0, 'nothing was saved');
  } finally {
    await browser.close();
  }
});

test('edit: stored subject is selected, old or unknown subject shows 과학', async () => {
  const browser = await chromium.launch(browserOptions);
  try {
    const page = await openPage(browser);
    const edit = id => page.click(`.btn-edit-act[data-id="${id}"]`);
    await edit('act_social');
    assert.equal((await selectState(page)).value, '사회');
    const post = await submit(page);
    assert.equal(post.url, '/api/inquiry/activity-update');
    assert.deepEqual(Object.keys(post.body), [...OLD_KEYS, 'subject', 'activity_id']);
    assert.equal(post.body.subject, '사회');
    assert.equal(post.body.activity_id, 'act_social');

    await edit('act_old');
    assert.equal((await selectState(page)).value, '과학');
    await edit('act_odd');
    assert.equal((await selectState(page)).value, '과학');
    await edit('act_social');
    assert.equal((await selectState(page)).value, '사회');
  } finally {
    await browser.close();
  }
});
