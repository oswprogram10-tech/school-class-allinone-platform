'use strict';

// Exercise the real classView CSV controls with synthetic files in a browser.
// API calls are replaced with local in-memory responses; no school data is used.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '..', '학생용_프로그램', 'essay.js'), 'utf8');
function section(start, end) {
  const from = source.indexOf(start), to = source.indexOf(end, from);
  assert(from >= 0 && to > from, 'expected application functions are present');
  return source.slice(from, to);
}

async function main() {
  const browser = await chromium.launch(require('./browser_launch_options'));
  try {
    const page = await browser.newPage();
    await page.setContent('<!doctype html><html><body><main id="root"></main></body></html>');
    const helpers = section('function el(tag, value, props = {}) {', 'function notice(')
      + section('function field(parent, label, name, value =', 'function stamp(');
    // End marker: the pointer comment essay.js keeps where problemView() was; the function moved to essay-problem.js (plan 5-3).
    const classView = section('async function classView(parent) {', "// problemView(parent), the teacher's problem authoring screen, lives in essay-problem.js");
    await page.addScriptTag({content: `
      const classId = 'synthetic-class';
      const classes = [{id: classId, owner: true}];
      const GRADE_OPTIONS = [['1','초1'],['2','초2'],['3','초3'],['4','초4'],['5','초5'],['6','초6']];
      const status = value => value;
      const calls = window.testCalls = [];
      function isCloudMode(){ return true; }
      function showError(error){ window.testErrors.push(String(error)); }
      window.testErrors = [];
      function credentialModal(){}
      function notice(){}
      async function api(route, data){
        calls.push({route, data});
        if(route.startsWith('students?')) return [];
        if(route === 'roster-import-preview') return {
          total_rows: 1, new_rows: 1, existing_rows: 0, conflict_rows: 0,
          error_rows: 0, mapping: {name: '이름', number: '번호'},
          preview_rows: [{line: 2, name: '합성학생', number: '1', status: 'new'}],
          errors: [], preview_digest: 'synthetic'
        };
        throw new Error('unexpected synthetic API call: ' + route);
      }
      ${helpers}
      ${classView}
      window.ready = classView(document.getElementById('root'));
    `});
    await page.evaluate(() => window.ready);
    const card = page.locator('section').filter({has: page.getByRole('heading', {name: '학생 명부 CSV 가져오기'})});
    // The import card is a collapsed fold card; open it like a teacher would.
    await card.locator('summary').click();
    const input = card.locator('input[name="rosterCsv"]');
    const preview = card.getByRole('button', {name: '명부 미리보기'});
    const apply = card.getByRole('button', {name: '명부에 반영'});
    const message = card.locator('[role="status"]');

    await input.setInputFiles({name: 'synthetic-utf8.csv', mimeType: 'text/csv',
      buffer: Buffer.from('이름,번호\n합성학생,1\n', 'utf8')});
    await message.filter({hasText: '열 이름을 확인하고 미리보기를 눌러 주세요.'}).waitFor();
    await preview.click();
    await message.filter({hasText: '미리보기를 확인한 뒤 아래 확인란을 선택하고 반영해 주세요.'}).waitFor();
    assert.equal(await apply.isEnabled(), true);
    assert.equal(await page.evaluate(() => window.testCalls.filter(x => x.route === 'roster-import-preview').length), 1);

    // CP949 (EUC-KR) bytes for a header row and one student row: invalid UTF-8 but valid EUC-KR,
    // so the file is read and the Korean headers are selected correctly.
    await input.setInputFiles({name: 'synthetic-cp949.csv', mimeType: 'text/csv',
      buffer: Buffer.from([0xc0,0xcc,0xb8,0xa7,0x2c,0xb9,0xf8,0xc8,0xa3,0x0a,0xb0,0xa1,0xb3,0xaa,0x2c,0x31,0x0a])});
    await message.filter({hasText: '한글(EUC-KR) 파일로 읽었습니다.'}).waitFor();
    assert.equal(await card.locator('select[name="rosterNameColumn"]').inputValue(), '이름');
    assert.equal(await card.locator('select[name="rosterNumberColumn"]').inputValue(), '번호');
    assert.equal(await apply.isDisabled(), true, 'a previous preview is invalidated');
    await preview.click();
    await message.filter({hasText: '미리보기를 확인한 뒤 아래 확인란을 선택하고 반영해 주세요.'}).waitFor();
    const lastCall = await page.evaluate(() => window.testCalls.filter(x => x.route === 'roster-import-preview').pop());
    assert.equal(JSON.stringify(lastCall.data).includes('이름,번호'), true, 'EUC-KR text is decoded before the request');
    assert.equal(await page.evaluate(() => window.testCalls.filter(x => x.route === 'roster-import-preview').length), 2);

    // Bytes that are neither valid UTF-8 nor valid EUC-KR are rejected and clear the preview.
    await input.setInputFiles({name: 'synthetic-broken.csv', mimeType: 'text/csv',
      buffer: Buffer.from([0x6e,0x61,0x6d,0x65,0x0a,0xff,0xff,0xfe,0x2c,0x31])});
    await message.filter({hasText: "CSV 파일을 읽지 못했습니다. 엑셀에서 'CSV UTF-8'로 다시 저장해 보세요."}).waitFor();
    assert.equal(await apply.isDisabled(), true, 'a previous preview is invalidated');
    await preview.click();
    await message.filter({hasText: '먼저 CSV 파일을 선택해 주세요.'}).waitFor();
    assert.equal(await page.evaluate(() => window.testCalls.filter(x => x.route === 'roster-import-preview').length), 2);
    assert.equal(await page.evaluate(() => window.testCalls.filter(x => x.route === 'roster-import-apply').length), 0);
    assert.deepEqual(await page.evaluate(() => window.testErrors), []);
    console.log('Synthetic browser CSV checks passed.');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
