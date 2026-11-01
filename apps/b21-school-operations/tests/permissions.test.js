import assert from 'node:assert/strict';
import { test } from 'node:test';
import { makeClient, startApp } from './support.js';

function scheduleBody(overrides = {}) {
  return {
    title: '가을 운동회',
    date: '2026-10-28',
    startTime: '09:00',
    endTime: '12:00',
    category: 'event',
    note: '운동장',
    ...overrides
  };
}

test('학교 ID와 역할은 세션에서만 결정되고 요청 본문 값은 무시된다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    await client.login('admin.alpha');

    const created = await client.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ schoolId: 'school-beta', school_id: 'school-beta', role: 'school_admin' })
    });
    assert.equal(created.status, 201);
    assert.equal(created.data.item.schoolId, 'school-alpha');

    const list = await client.request('/api/schedules?month=2026-10&school_id=school-beta');
    assert.equal(list.status, 200);
    assert.equal(list.data.items.length, 1);
    assert.equal(list.data.items[0].schoolId, 'school-alpha');
    assert.equal(list.data.permissions.canWrite, true);
  } finally {
    await app.close();
  }
});

test('다른 학교 관리자는 해당 학교 자료를 읽거나 수정할 수 없다', async () => {
  const app = await startApp();
  try {
    const alpha = makeClient(app.base);
    await alpha.login('admin.alpha');
    const created = await alpha.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ title: '알파 일정' })
    });
    const id = created.data.item.id;

    const beta = makeClient(app.base);
    await beta.login('admin.beta');

    const list = await beta.request('/api/schedules?month=2026-10');
    assert.equal(list.status, 200);
    assert.equal(list.data.items.length, 0);

    const read = await beta.request(`/api/schedules/${id}`);
    assert.equal(read.status, 404);
    assert.equal(read.data.error.code, 'SCHEDULE_NOT_FOUND');

    const update = await beta.request(`/api/schedules/${id}`, {
      method: 'PATCH',
      body: { title: '가로채기' }
    });
    assert.equal(update.status, 404);

    const remove = await beta.request(`/api/schedules/${id}`, { method: 'DELETE' });
    assert.equal(remove.status, 404);

    const stillThere = await alpha.request(`/api/schedules/${id}`);
    assert.equal(stillThere.status, 200);
    assert.equal(stillThere.data.item.title, '알파 일정');
  } finally {
    await app.close();
  }
});

test('위임된 교직원은 읽기만 가능하고 쓰기는 거부된다', async () => {
  const app = await startApp();
  try {
    const admin = makeClient(app.base);
    await admin.login('admin.alpha');
    const created = await admin.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ title: '열람 대상 일정' })
    });
    const id = created.data.item.id;
    const meal = await admin.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-28', mealType: 'lunch', menu: '현미밥, 된장국' }
    });
    assert.equal(meal.status, 201);

    await app.store.addStaffGrant({
      schoolId: 'school-alpha',
      userId: 'staff.delegated',
      grantedBy: 'admin.alpha',
      createdAt: '2026-10-28T00:00:00.000Z'
    });

    const staff = makeClient(app.base);
    const login = await staff.login('staff.delegated');
    assert.equal(login.status, 200);
    assert.equal(login.data.access.canRead, true);
    assert.equal(login.data.access.canWrite, false);

    const schedules = await staff.request('/api/schedules?month=2026-10');
    assert.equal(schedules.status, 200);
    assert.equal(schedules.data.items.length, 1);
    assert.equal(schedules.data.permissions.canWrite, false);

    const meals = await staff.request('/api/meals?month=2026-10');
    assert.equal(meals.status, 200);
    assert.equal(meals.data.items.length, 1);

    const readOne = await staff.request(`/api/schedules/${id}`);
    assert.equal(readOne.status, 200);

    const createSchedule = await staff.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody()
    });
    assert.equal(createSchedule.status, 403);
    assert.equal(createSchedule.data.error.code, 'WRITE_NOT_ALLOWED');

    const updateSchedule = await staff.request(`/api/schedules/${id}`, {
      method: 'PATCH',
      body: { title: '교직원 수정 시도' }
    });
    assert.equal(updateSchedule.status, 403);

    const deleteSchedule = await staff.request(`/api/schedules/${id}`, { method: 'DELETE' });
    assert.equal(deleteSchedule.status, 403);

    const createMeal = await staff.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-28', mealType: 'dinner', menu: '저녁' }
    });
    assert.equal(createMeal.status, 403);
  } finally {
    await app.close();
  }
});

test('여러 학교 관리자의 자료는 활성 학교별로 분리된다', async () => {
  const app = await startApp();
  try {
    const alpha = makeClient(app.base);
    await alpha.login('admin.alpha');
    await alpha.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ title: '알파 일정', date: '2026-10-05' })
    });
    await alpha.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-05', mealType: 'lunch', menu: '알파 중식' }
    });

    const beta = makeClient(app.base);
    await beta.login('admin.beta');
    await beta.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ title: '베타 일정', date: '2026-10-06' })
    });
    await beta.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-06', mealType: 'lunch', menu: '베타 중식' }
    });

    const multi = makeClient(app.base);
    await multi.login('admin.multi');

    const alphaSchedules = await multi.request('/api/schedules?month=2026-10');
    assert.equal(alphaSchedules.data.items.length, 1);
    assert.equal(alphaSchedules.data.items[0].title, '알파 일정');

    const alphaMeals = await multi.request('/api/meals?month=2026-10');
    assert.equal(alphaMeals.data.items[0].menu, '알파 중식');

    await multi.request('/api/auth/school', { method: 'POST', body: { schoolId: 'school-beta' } });

    const betaSchedules = await multi.request('/api/schedules?month=2026-10');
    assert.equal(betaSchedules.data.items.length, 1);
    assert.equal(betaSchedules.data.items[0].title, '베타 일정');

    const betaMeals = await multi.request('/api/meals?month=2026-10');
    assert.equal(betaMeals.data.items[0].menu, '베타 중식');

    const betaScheduleId = betaSchedules.data.items[0].id;
    const alphaRead = await alpha.request(`/api/schedules/${betaScheduleId}`);
    assert.equal(alphaRead.status, 404);
  } finally {
    await app.close();
  }
});
