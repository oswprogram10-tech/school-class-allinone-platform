import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { test } from 'node:test';
import { appRoot } from './support.js';

function read(relative) {
  return readFileSync(path.join(appRoot, relative), 'utf8');
}

test('화면 골격은 일정·급식·로그인·권한·다이얼로그 영역을 갖춘다', () => {
  const html = read('public/index.html');
  for (const id of [
    'status', 'login-panel', 'dev-accounts', 'app-panel', 'no-access',
    'schedules-view', 'meals-view', 'schedule-calendar', 'schedule-list',
    'schedule-empty', 'schedule-loading', 'meal-list', 'meal-empty',
    'meal-loading', 'meal-date-filter', 'schedule-dialog', 'meal-dialog'
  ]) {
    assert.match(html, new RegExp(`id="${id}"`), id);
  }
  assert.match(html, /<html lang="ko">/);
  assert.match(html, /학교 일정/);
  assert.match(html, /급식 정보/);
  assert.match(html, /알레르기·건강 정보와 확인되지 않은 영양 정보는 입력하지 않습니다/);
  assert.match(html, /시간은 한국 시간 기준입니다/);
  assert.match(html, /src="\/app\.js"/);
  assert.match(html, /href="\/styles\.css"/);
});

test('화면에는 인라인 스크립트·핸들러와 브라우저 저장소 사용이 없다', () => {
  const html = read('public/index.html');
  const js = read('public/app.js');
  assert.doesNotMatch(html, /<script(?![^>]*\bsrc=)/i);
  assert.doesNotMatch(html, /\son(click|submit|change|load)=/i);
  assert.doesNotMatch(html, /localStorage|sessionStorage|indexedDB/);
  assert.doesNotMatch(js, /localStorage|sessionStorage|indexedDB/);
  assert.doesNotMatch(js, /admin\.(alpha|beta|multi)|staff\.(alpha|delegated)/);
  assert.match(js, /credentials: 'same-origin'/);
  assert.match(js, /\/api\/session/);
  assert.match(js, /devAccounts/);
});

test('반응형 스타일과 접근성 기본 요소가 있다', () => {
  const css = read('public/styles.css');
  assert.match(css, /@media \(max-width: 900px\)/);
  assert.match(css, /@media \(max-width: 600px\)/);
  assert.match(css, /\.skip-link/);
  assert.match(css, /:focus-visible/);

  const html = read('public/index.html');
  assert.match(html, /class="skip-link" href="#main"/);
  assert.match(html, /aria-live="polite"/);
  assert.match(html, /role="tablist"/);
  assert.match(html, /role="alert"/);
});
