import assert from 'node:assert/strict';
import { test } from 'node:test';
import { makeClient, startApp } from './support.js';

function scheduleBody(overrides = {}) {
  return {
    title: '학부모 상담 주간',
    date: '2026-10-28',
    startTime: '14:00',
    endTime: '16:00',
    category: 'academic',
    note: '교실에서 진행',
    ...overrides
  };
}

test('일정 입력 검증은 필드별 오류를 돌려준다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    await client.login('admin.alpha');

    const missing = await client.request('/api/schedules', {
      method: 'POST',
      body: { title: '  ', date: '2026-10-28' }
    });
    assert.equal(missing.status, 400);
    assert.equal(missing.data.error.code, 'VALIDATION_ERROR');
    assert.ok(missing.data.error.details.fields.title);

    const impossibleDate = await client.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ date: '2026-02-30' })
    });
    assert.equal(impossibleDate.status, 400);
    assert.ok(impossibleDate.data.error.details.fields.date);

    const badTime = await client.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ startTime: '25:00' })
    });
    assert.equal(badTime.status, 400);
    assert.ok(badTime.data.error.details.fields.startTime);

    const reversed = await client.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ startTime: '16:00', endTime: '09:00' })
    });
    assert.equal(reversed.status, 400);
    assert.ok(reversed.data.error.details.fields.endTime);

    const endWithoutStart = await client.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ startTime: '', endTime: '10:00' })
    });
    assert.equal(endWithoutStart.status, 400);
    assert.ok(endWithoutStart.data.error.details.fields.startTime);

    const badCategory = await client.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ category: 'private' })
    });
    assert.equal(badCategory.status, 400);
    assert.ok(badCategory.data.error.details.fields.category);

    const longNote = await client.request('/api/schedules', {
      method: 'POST',
      body: scheduleBody({ note: 'x'.repeat(2001) })
    });
    assert.equal(longNote.status, 400);
    assert.ok(longNote.data.error.details.fields.note);

    const list = await client.request('/api/schedules?month=2026-10');
    assert.equal(list.data.items.length, 0);
  } finally {
    await app.close();
  }
});

test('월간 목록과 날짜 목록을 구분해 조회한다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    await client.login('admin.alpha');

    for (const date of ['2026-10-01', '2026-10-31', '2026-11-01']) {
      const result = await client.request('/api/schedules', {
        method: 'POST',
        body: scheduleBody({ date, title: `일정 ${date}` })
      });
      assert.equal(result.status, 201);
    }

    const october = await client.request('/api/schedules?month=2026-10');
    assert.equal(october.status, 200);
    assert.equal(october.data.items.length, 2);
    assert.deepEqual(october.data.items.map(item => item.date), ['2026-10-01', '2026-10-31']);

    const oneDay = await client.request('/api/schedules?date=2026-10-31');
    assert.equal(oneDay.data.items.length, 1);
    assert.equal(oneDay.data.items[0].date, '2026-10-31');

    const november = await client.request('/api/schedules?month=2026-11');
    assert.equal(november.data.items.length, 1);

    const invalidMonth = await client.request('/api/schedules?month=2026-13');
    assert.equal(invalidMonth.status, 400);

    const invalidDate = await client.request('/api/schedules?date=2026-02-30');
    assert.equal(invalidDate.status, 400);
  } finally {
    await app.close();
  }
});

test('일정 수정은 변경 이력과 수정자 정보를 남기고 삭제는 감사 기록을 남긴다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    await client.login('admin.alpha');

    const created = await client.request('/api/schedules', { method: 'POST', body: scheduleBody() });
    assert.equal(created.status, 201);
    const item = created.data.item;
    assert.equal(item.createdBy, 'admin.alpha');
    assert.equal(item.updatedBy, 'admin.alpha');
    assert.equal(item.history.length, 1);
    assert.equal(item.history[0].action, 'created');

    const updated = await client.request(`/api/schedules/${item.id}`, {
      method: 'PATCH',
      body: { title: '학부모 상담 주간(변경)', note: '강당으로 이동', schoolId: 'school-beta' }
    });
    assert.equal(updated.status, 200);
    assert.equal(updated.data.item.title, '학부모 상담 주간(변경)');
    assert.equal(updated.data.item.schoolId, 'school-alpha');
    assert.equal(updated.data.item.history.length, 2);
    const change = updated.data.item.history[1];
    assert.equal(change.action, 'updated');
    assert.equal(change.by, 'admin.alpha');
    assert.equal(change.changes.title.from, '학부모 상담 주간');
    assert.equal(change.changes.title.to, '학부모 상담 주간(변경)');
    assert.ok(change.changes.note);
    assert.ok(change.at);

    const noChange = await client.request(`/api/schedules/${item.id}`, {
      method: 'PATCH',
      body: { title: '학부모 상담 주간(변경)' }
    });
    assert.equal(noChange.status, 200);
    assert.equal(noChange.data.item.history.length, 2);

    const removed = await client.request(`/api/schedules/${item.id}`, { method: 'DELETE' });
    assert.equal(removed.status, 200);
    assert.equal(removed.data.result.deletedBy, 'admin.alpha');

    const gone = await client.request(`/api/schedules/${item.id}`);
    assert.equal(gone.status, 404);

    const audit = await app.store.listAudit('school-alpha');
    assert.equal(audit.length, 1);
    assert.equal(audit[0].action, 'deleted');
    assert.equal(audit[0].collection, 'schedules');
    assert.equal(audit[0].by, 'admin.alpha');
    assert.equal(audit[0].snapshot.title, '학부모 상담 주간(변경)');
  } finally {
    await app.close();
  }
});

test('급식은 날짜와 구분 조합이 중복되지 않고 수정 이력을 남긴다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    await client.login('admin.alpha');

    const lunch = await client.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-28', mealType: 'lunch', menu: '현미밥, 된장국, 배추김치', note: '12:30 배식' }
    });
    assert.equal(lunch.status, 201);
    assert.equal(lunch.data.item.schoolId, 'school-alpha');
    assert.equal(lunch.data.item.history[0].action, 'created');

    const duplicate = await client.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-28', mealType: 'lunch', menu: '다른 식단' }
    });
    assert.equal(duplicate.status, 409);
    assert.equal(duplicate.data.error.code, 'DUPLICATE_MEAL');
    assert.equal(duplicate.data.error.details.fields.mealType, '이 날짜에 같은 급식 구분이 이미 등록되어 있습니다.');

    const dinner = await client.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-28', mealType: 'dinner', menu: '잡곡밥, 미역국' }
    });
    assert.equal(dinner.status, 201);

    const clash = await client.request(`/api/meals/${dinner.data.item.id}`, {
      method: 'PATCH',
      body: { mealType: 'lunch' }
    });
    assert.equal(clash.status, 409);

    const edited = await client.request(`/api/meals/${lunch.data.item.id}`, {
      method: 'PATCH',
      body: { menu: '현미밥, 콩나물국, 배추김치' }
    });
    assert.equal(edited.status, 200);
    assert.equal(edited.data.item.menu, '현미밥, 콩나물국, 배추김치');
    assert.equal(edited.data.item.history.length, 2);
    assert.equal(edited.data.item.history[1].by, 'admin.alpha');
    assert.equal(edited.data.item.history[1].changes.menu.to, '현미밥, 콩나물국, 배추김치');

    const byDate = await client.request('/api/meals?date=2026-10-28');
    assert.equal(byDate.data.items.length, 2);
    assert.deepEqual(byDate.data.items.map(item => item.mealType), ['lunch', 'dinner']);

    const byMonth = await client.request('/api/meals?month=2026-10');
    assert.equal(byMonth.data.items.length, 2);

    await client.request(`/api/meals/${lunch.data.item.id}`, { method: 'DELETE' });
    const recreated = await client.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-28', mealType: 'lunch', menu: '새 중식' }
    });
    assert.equal(recreated.status, 201);
  } finally {
    await app.close();
  }
});

test('급식 입력 검증과 없는 자료 조회를 처리한다', async () => {
  const app = await startApp();
  try {
    const client = makeClient(app.base);
    await client.login('admin.alpha');

    const emptyMenu = await client.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-28', mealType: 'lunch', menu: '   ' }
    });
    assert.equal(emptyMenu.status, 400);
    assert.ok(emptyMenu.data.error.details.fields.menu);

    const badType = await client.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-28', mealType: 'brunch', menu: '식단' }
    });
    assert.equal(badType.status, 400);
    assert.ok(badType.data.error.details.fields.mealType);

    const badDate = await client.request('/api/meals', {
      method: 'POST',
      body: { date: '2026-10-32', mealType: 'lunch', menu: '식단' }
    });
    assert.equal(badDate.status, 400);
    assert.ok(badDate.data.error.details.fields.date);

    const missingMeal = await client.request('/api/meals/meal_missing');
    assert.equal(missingMeal.status, 404);
    assert.equal(missingMeal.data.error.code, 'MEAL_NOT_FOUND');

    const missingSchedule = await client.request('/api/schedules/sch_missing');
    assert.equal(missingSchedule.status, 404);
    assert.equal(missingSchedule.data.error.code, 'SCHEDULE_NOT_FOUND');
  } finally {
    await app.close();
  }
});
