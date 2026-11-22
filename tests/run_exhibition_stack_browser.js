'use strict';
// SHOWSTACK: synthetic Chrome checks for the exhibition wheel stack mode (teacher) and its untouched default (student).
// Run: node tests/run_exhibition_stack_browser.js  (Playwright + an installed Chromium; node_modules is a junction).
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require('playwright');

const SCRIPT = path.join(__dirname, '../cloud/site/cloud-exhibition-wheel.js');
const ITEMS = [
  {id: 'a', title: '봄을 그리다', month_label: '3월', status: 'open', item_count: 3, theme: 'green'},
  {id: 'b', title: '나를 소개해요', month_label: '4월', status: 'open', item_count: 2, theme: 'pink'},
  {id: 'c', title: '우리 반 여행', month_label: '5월', status: 'closed', item_count: 5, theme: 'blue'},
  {id: 'd', title: '여름 이야기', month_label: '6월', status: 'draft', item_count: 0, theme: 'amber'}
];

(async () => {
  const executablePath = process.env.THINKGROW_TEST_BROWSER || undefined;
  const browser = await chromium.launch({headless: true, executablePath, args: ['--no-sandbox']});
  try {
    async function open(options, {width = 1280, height = 800, reducedMotion = 'no-preference', bodyClass = ''} = {}) {
      const page = await browser.newPage({viewport: {width, height}, reducedMotion});
      page.on('pageerror', error => { throw error; });
      await page.setContent(`<!doctype html><html><head><meta charset="utf-8"><style>:root{--tg-surface:#fff;--tg-surface-2:#f2f4f3;--tg-text:#121614;--tg-text-muted:#4a524e;--tg-line:#c8d0cc}body{margin:0}</style></head><body class="${bodyClass}"><div id="host" style="width:${width - 40}px;margin:0 auto"></div></body></html>`);
      await page.addScriptTag({path: SCRIPT});
      await page.evaluate(({items, opts}) => {
        window.entered = [];
        window.wheel = window.TGExhibitionWheel.mount(document.getElementById('host'), items, Object.assign({onEnter: item => window.entered.push(item.id)}, opts));
      }, {items: ITEMS, opts: options});
      return page;
    }
    const front = page => page.locator('.tgx-label-title').getAttribute('aria-label');
    const stageBg = page => page.locator('.tgx-stage').evaluate(node => node.style.getPropertyValue('--tgx-stage-bg'));

    // ---- stack mode
    const page = await open({mode: 'stack', reducedMotion: false});
    assert.equal(await page.locator('.tgx-root').getAttribute('data-mode'), 'stack');
    assert.equal(await page.locator('.tgx-nav').isHidden(), true, 'hidden in the ring');
    await page.evaluate(() => window.wheel.setProgress(1));
    assert.equal(await page.locator('.tgx-nav').isVisible(), true);
    assert.equal(await page.getByRole('button', {name: '이전 전시회'}).count(), 1);
    assert.equal(await page.getByRole('button', {name: '다음 전시회'}).count(), 1);
    assert.equal((await page.locator('.tgx-nav-num').textContent()).trim(), '1 / 4');
    assert.equal(await page.getByRole('button', {name: '이전 전시회'}).isDisabled(), true);
    assert.equal(await page.getByRole('button', {name: '다음 전시회'}).isDisabled(), false);
    assert.equal(await front(page), '봄을 그리다');
    // the h3 is read once; its letters are hidden from readers
    assert.equal(await page.locator('.tgx-label-title .tgx-ch:not([aria-hidden="true"])').count(), 0);
    assert.equal(await page.evaluate(() => document.querySelector('.tgx-label-title').textContent), '봄을 그리다');
    // the stage takes the front exhibition colour (only the THEMES value is used, no new hex colour)
    assert.match(await stageBg(page), /color-mix\(in srgb, #2f9e6a 22%, var\(--tg-surface\)\)/);
    // the button moves to the next exhibition; the title rolls and settles on the new one
    await page.getByRole('button', {name: '다음 전시회'}).click();
    await page.waitForFunction(() => document.querySelector('.tgx-nav-num').textContent.trim() === '2 / 4');
    assert.equal(await front(page), '나를 소개해요');
    await page.waitForFunction(() => document.querySelector('.tgx-label-title').textContent === '나를 소개해요');
    assert.match(await stageBg(page), /#d6558f 22%/);
    // the cards: the front one is sharp, a neighbour is blurred
    await page.waitForFunction(() => document.querySelector('.tgx-card-inner').style.filter === 'blur(5px)', null, {timeout: 5000});
    const filters = await page.locator('.tgx-card-inner').evaluateAll(nodes => nodes.map(node => node.style.filter));
    assert.equal(filters[1], 'blur(0px)');
    assert.equal(filters[0], 'blur(5px)');
    // focus on the enter button survives a change of the front exhibition
    await page.locator('.tgx-label .tgx-btn', {hasText: '들어가기'}).focus();
    await page.evaluate(() => window.wheel.setProgress(3));
    assert.equal(await page.evaluate(() => document.activeElement && document.activeElement.textContent), '들어가기');
    assert.equal(await front(page), '우리 반 여행');
    // many quick steps: only the last title is left in the heading after the animation
    await page.evaluate(() => { window.wheel.setProgress(1); window.wheel.setProgress(2); window.wheel.setProgress(3); window.wheel.setProgress(4); });
    await page.waitForFunction(() => document.querySelector('.tgx-label-title').textContent === '여름 이야기', null, {timeout: 5000});
    assert.equal(await page.locator('.tgx-roll-old').count(), 0);
    // end of the list: the next button is disabled, the previous one works
    assert.equal(await page.getByRole('button', {name: '다음 전시회'}).isDisabled(), true);
    await page.getByRole('button', {name: '이전 전시회'}).click();
    await page.waitForFunction(() => document.querySelector('.tgx-nav-num').textContent.trim() === '3 / 4');
    // keyboard still works
    await page.locator('.tgx-stage').focus();
    await page.keyboard.press('ArrowDown');
    await page.waitForFunction(() => document.querySelector('.tgx-nav-num').textContent.trim() === '4 / 4');
    // the buttons do not sit over the table of contents
    const nav = await page.locator('.tgx-nav').boundingBox();
    const toc = await page.locator('.tgx-toc').boundingBox();
    assert.ok(nav.y >= toc.y + toc.height || nav.x >= toc.x + toc.width || nav.x + nav.width <= toc.x, 'nav overlaps the table of contents');
    await page.close();

    // ---- default (drum): nothing of the stack is there
    const drum = await open({});
    assert.equal(await drum.locator('.tgx-root').getAttribute('data-mode'), 'drum');
    assert.equal(await drum.locator('.tgx-nav').count(), 0);
    assert.equal(await drum.locator('.tgx-nav-btn').count(), 0);
    assert.equal(await drum.locator('.tgx-ch').count(), 0);
    await drum.evaluate(() => window.wheel.setProgress(1));
    assert.match(await drum.locator('.tgx-card').nth(1).evaluate(node => node.style.transform), /rotateX\(40deg\) translateZ/);
    assert.equal(await stageBg(drum), '');
    assert.equal(await drum.locator('.tgx-card-inner').first().evaluate(node => node.style.filter), '');
    await drum.close();

    // ---- reduced motion: no roll, no transitions, still stacked
    const calm = await open({mode: 'stack'}, {reducedMotion: 'reduce'});
    await calm.evaluate(() => window.wheel.setProgress(1));
    await calm.evaluate(() => window.wheel.setProgress(2));
    assert.equal(await calm.locator('.tgx-roll-old').count(), 0);
    assert.equal(await calm.locator('.tgx-label-title').getAttribute('aria-label'), '나를 소개해요');
    assert.equal(await calm.locator('.tgx-stage').evaluate(node => getComputedStyle(node).transitionDuration), '0s');
    assert.equal(await calm.locator('.tgx-card-inner').first().evaluate(node => getComputedStyle(node).transitionDuration), '0s');
    await calm.close();

    // ---- high contrast: no blur, no tinted stage, neighbours at .5
    const high = await open({mode: 'stack', reducedMotion: false}, {bodyClass: 'theme-high-contrast'});
    await high.evaluate(() => window.wheel.setProgress(1));
    assert.equal(await stageBg(high), '');
    assert.equal(await high.locator('.tgx-card-inner').nth(1).evaluate(node => getComputedStyle(node).filter), 'none');
    assert.equal(await high.locator('.tgx-card').nth(1).evaluate(node => node.style.opacity), '0.5');
    assert.equal(await high.locator('.tgx-card').first().evaluate(node => node.style.opacity), '1');
    await high.close();

    // ---- phone: the number is between the buttons, the toolbar count is hidden, nothing overflows
    const phone = await open({mode: 'stack', reducedMotion: false}, {width: 390, height: 844});
    await phone.evaluate(() => window.wheel.setProgress(2));
    assert.equal((await phone.locator('.tgx-nav-num').textContent()).trim(), '2 / 4');
    assert.equal(await phone.locator('.tgx-count').isHidden(), true);
    assert.ok(await phone.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth));
    await phone.close();
    console.log('SHOWSTACK synthetic Chrome checks passed: stack mode, default drum, reduced motion, high contrast, 390px');
  } finally { await browser.close(); }
})().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
