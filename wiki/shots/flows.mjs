// Reusable page flows for the wiki photos (local demo emulator only).

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function waitIdle(page, ms = 800) {
  await page.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {});
  await page.waitForTimeout(ms);
}

// ---- school admin -----------------------------------------------------------
export async function schoolAdminLogin(h, base = h.BASE) {
  const { page, fx } = h;
  await page.goto(base + '/school/');
  const form = page.locator('#login-email');
  await page.waitForTimeout(1500);
  if (await form.isVisible()) {
    await form.fill(fx.schoolAdmin.login);
    await page.locator('#login-password').fill(fx.schoolAdmin.password);
    await page.locator('#login-submit').click();
  }
  await page.locator('li[data-node="stats"]').waitFor({ state: 'attached', timeout: 20000 });
  await page.waitForTimeout(2000);
}
export async function schoolAdminNode(h, node) {
  const { page } = h;
  await page.locator(`li[data-node="${node}"] > .sa-node`).first().click();
  await page.locator('#dashboard').waitFor({ state: 'visible', timeout: 15000 });
  await page.waitForTimeout(1800);
}

// ---- teacher ----------------------------------------------------------------
export async function teacherLogin(h, key = 'main') {
  const { page, fx, BASE } = h;
  const account = fx.teachers[key];
  await page.goto(BASE + '/teacher');
  await page.locator('#login-form input[name=login]').waitFor({ state: 'visible', timeout: 20000 });
  await page.locator('#login-form input[name=login]').fill(account.login);
  await page.locator('#login-form input[name=password]').fill(account.password);
  await page.locator('#login-form button').first().click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 10000 }).catch(() => {});
  await page.locator('button.nav-trigger, #primary-nav a, #primary-nav button').first().waitFor({ state: 'visible', timeout: 30000 });
  await page.waitForTimeout(8500); // the tree -> meadow camera move
}

// Opens "<group> > <item>" in the teacher menu the same way a keyboard user does.
export async function teacherMenu(h, group, item) {
  const { page } = h;
  const phone = await page.evaluate(() => document.body.classList.contains('teacher-dock'));
  if (phone) {
    for (let i = 0; i < 8; i++) {
      await page.keyboard.press('Home');
      if (await page.waitForFunction(() => window.scrollY === 0, null, { timeout: 2500 }).then(() => true, () => false)) break;
    }
  }
  const trigger = page.locator('button.nav-trigger').filter({ hasText: new RegExp('^' + group + '$') });
  await trigger.waitFor({ state: 'visible', timeout: 15000 });
  await trigger.focus();
  await trigger.press('ArrowDown');
  await page.waitForFunction((el) => el.getAttribute('aria-expanded') === 'true', await trigger.elementHandle());
  const menu = page.locator('#' + (await trigger.getAttribute('aria-controls')));
  const target = menu.getByRole('button', { name: new RegExp('^' + item) }).first();
  await target.waitFor({ state: 'visible', timeout: 10000 });
  const count = await menu.getByRole('button').count();
  for (let i = 0; i < count + 1 && !(await target.evaluate((el) => document.activeElement === el)); i++) await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await page.waitForTimeout(1800);
}

export async function selectClass(h, name) {
  const select = h.page.locator('select').filter({ has: h.page.locator('option', { hasText: name }) }).first();
  await select.selectOption({ label: name });
  await h.page.waitForTimeout(1500);
}

// ---- student ----------------------------------------------------------------
export async function studentLogin(h, student) {
  const { page, BASE } = h;
  await page.goto(BASE + '/student');
  await page.locator('#login-form input[name=login]').waitFor({ state: 'visible', timeout: 20000 });
  await page.locator('#login-form input[name=login]').fill(student.login);
  await page.locator('#login-form input[name=password]').fill(student.code);
  await page.locator('#login-form').getByRole('button', { name: '로그인', exact: true }).click();
  await page.locator('#workspace').waitFor({ state: 'visible', timeout: 30000 });
  await page.locator('#auth').waitFor({ state: 'hidden', timeout: 10000 }).catch(() => {});
  await page.waitForTimeout(2500);
}

// ---- guardian ---------------------------------------------------------------
export async function guardianLogin(h, account) {
  const { page, BASE } = h;
  await page.goto(BASE + '/parent/');
  await page.waitForTimeout(1500);
  await page.locator('input[type=email], input[name=login], input[name=email]').first().fill(account.login);
  await page.locator('input[type=password]').first().fill(account.password);
  await page.locator('form button[type=submit]').first().click();
  await page.waitForTimeout(3000);
}

// Scrolls the first visible element that contains `text` (or matches `selector`) near the top.
export async function scrollTo(h, target, offset = 110) {
  const { page } = h;
  let loc = typeof target === 'string' && target.startsWith('css=')
    ? page.locator(target.slice(4)).first()
    : page.locator('h1, h2, h3, summary, legend').filter({ hasText: target }).first();
  if (!(typeof target === 'string' && target.startsWith('css=')) && !(await loc.count())) loc = page.getByText(target, { exact: false }).first();
  await loc.waitFor({ state: 'attached', timeout: 15000 });
  await loc.evaluate((el, off) => {
    el.scrollIntoView({ block: 'start' });
    let node = el.parentElement;
    // the teacher workspace can scroll inside a container
    while (node) { if (node.scrollHeight > node.clientHeight + 4 && getComputedStyle(node).overflowY !== 'visible' && node !== document.body && node !== document.documentElement) { node.scrollTop -= off; break; } node = node.parentElement; }
    window.scrollBy(0, -off);
  }, offset);
  await page.waitForTimeout(700);
}

export async function openMenuOnly(h, group) {
  const { page } = h;
  const trigger = page.locator('button.nav-trigger').filter({ hasText: new RegExp('^' + group + '$') });
  await trigger.focus();
  await trigger.press('ArrowDown');
  await page.waitForFunction((el) => el.getAttribute('aria-expanded') === 'true', await trigger.elementHandle());
  await page.waitForTimeout(900);
}

export async function saySelectClass(h, label) {
  const sel = h.page.locator('select').filter({ has: h.page.locator('option', { hasText: label }) }).first();
  await sel.selectOption({ label });
  await h.page.waitForTimeout(1500);
}

export async function studentHome(h, student) {
  const { page, BASE } = h;
  if (!h.context.__studentReady) { await studentLogin(h, student); h.context.__studentReady = true; }
  await page.goto(BASE + '/student');
  await page.locator('[title="과제 목록"], .metro-start-title').first().waitFor({ state: 'visible', timeout: 20000 });
  await page.waitForTimeout(3500);
}
export async function studentTile(h, student, title) {
  await studentHome(h, student);
  await h.page.locator(`[title="${title}"]`).first().click();
  await h.page.waitForTimeout(2500);
}
export async function guardianTab(h, account, tab) {
  const { page, BASE } = h;
  if (!h.context.__guardianReady) { await guardianLogin(h, account); h.context.__guardianReady = true; }
  await page.goto(BASE + '/parent/?v=' + tab + '#' + tab);
  await page.waitForTimeout(3500);
}
export async function registryRequests(base = 'http://127.0.0.1:5290') {
  const r = await fetch(base + '/__control/requests');
  return r.json();
}
