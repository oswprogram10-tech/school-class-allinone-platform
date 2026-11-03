import assert from 'node:assert/strict';
import { test } from 'node:test';
import { makeClient, startApp } from './support.js';

const school = {
  ATPT_OFCDC_SC_CODE: 'J10',
  ATPT_OFCDC_SC_NM: '경기도교육청',
  SD_SCHUL_CODE: '1234567',
  SCHUL_NM: '합성초등학교',
  SCHUL_KND_SC_NM: '초등학교',
  LCTN_SC_NM: '경기',
  ORG_RDNMA: '합성로',
  ORG_RDNDA: '1',
  ORG_TELNO: '000-0000-0000',
  HMPG_ADRES: 'https://example.invalid',
  COEDU_SC_NM: '남녀공학',
  FOND_SC_NM: '공립',
  FOND_YMD: '20000101',
  FOAS_MEMRD: '0501',
  LOAD_DTM: '20261031000000'
};

function payload(dataset, rows) {
  return { [dataset]: [{ head: [{ RESULT: { CODE: 'INFO-000' } }] }, { row: rows }] };
}

function syntheticFetch({ invalidKey = false } = {}) {
  const calls = [];
  const fetchImpl = async input => {
    const url = new URL(String(input));
    calls.push(url);
    assert.equal(url.protocol, 'https:');
    assert.equal(url.hostname, 'open.neis.go.kr');
    let body;
    if (invalidKey) {
      body = { RESULT: { CODE: 'ERROR-290', MESSAGE: 'invalid key' } };
    } else if (url.pathname.endsWith('/schoolInfo')) {
      body = payload('schoolInfo', [school]);
    } else if (url.pathname.endsWith('/elsTimetable')) {
      body = payload('elsTimetable', [{
        ALL_TI_YMD: '20261031', GRADE: '3', CLASS_NM: '2', PERIO: '1', ITRT_CNTNT: '국어', CLRM_NM: '3-2'
      }]);
    } else if (url.pathname.endsWith('/SchoolSchedule')) {
      body = payload('SchoolSchedule', [{
        AA_YMD: '20261003', EVENT_NM: '개교기념일', EVENT_CNTNT: '합성 행사', SBTR_DD_SC_NM: '휴업일',
        ONE_GRADE_EVENT_YN: 'Y', SIX_GRADE_EVENT_YN: 'N', LOAD_DTM: '20261001000000'
      }]);
    } else if (url.pathname.endsWith('/mealServiceDietInfo')) {
      body = payload('mealServiceDietInfo', [{
        MLSV_YMD: '20261031', MMEAL_SC_CODE: '2', MMEAL_SC_NM: '중식',
        DDISH_NM: '밥<br/>국<br/>김치(1,2)', LOAD_DTM: '20261030000000'
      }]);
    } else {
      throw new Error(`Unexpected synthetic NEIS path: ${url.pathname}`);
    }
    return new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } });
  };
  return { calls, fetchImpl };
}

test('나이스 공개자료 검색·학교 연결·정보·시간표·학사일정·급식이 서버 인증키로 동작한다', async () => {
  const upstream = syntheticFetch();
  const app = await startApp({
    env: { NEIS_OPENAPI_KEY: 'synthetic-neis-key' },
    neisFetchImpl: upstream.fetchImpl
  });
  try {
    const anonymous = makeClient(app.base);
    const blocked = await anonymous.request('/api/neis/schools?query=합성');
    assert.equal(blocked.status, 401);
    assert.equal(blocked.data.error.code, 'AUTH_REQUIRED');

    const admin = makeClient(app.base);
    assert.equal((await admin.login('admin.alpha')).status, 200);
    const config = await admin.request('/api/config');
    assert.equal(JSON.stringify(config.data).includes('synthetic-neis-key'), false);

    const search = await admin.request('/api/neis/schools?query=합성');
    assert.equal(search.status, 200);
    assert.equal(search.data.items[0].name, '합성초등학교');

    const linked = await admin.request('/api/neis/school', {
      method: 'PUT',
      body: { schoolId: 'school-beta', officeCode: 'J10', schoolCode: '1234567' }
    });
    assert.equal(linked.status, 200);
    assert.equal(linked.data.item.name, '합성초등학교');
    assert.equal((await app.store.getNeisSchool('school-alpha')).schoolKind, '초등학교');
    assert.equal(await app.store.getNeisSchool('school-beta'), null);
    const mapping = await app.store.getNeisSchool('school-alpha');
    assert.deepEqual(Object.keys(mapping).sort(), ['linkedAt', 'officeCode', 'schoolCode', 'schoolId', 'schoolKind'].sort());

    const info = await admin.request('/api/neis/school-info');
    assert.equal(info.status, 200);
    assert.equal(info.data.item.address, '합성로 1');

    const timetable = await admin.request('/api/neis/timetable?date=2026-10-31&grade=3&class=2');
    assert.equal(timetable.status, 200);
    assert.equal(timetable.data.items[0].subject, '국어');
    assert.equal(timetable.data.items[0].period, '1');

    const calendar = await admin.request('/api/neis/calendar?month=2026-10');
    assert.equal(calendar.status, 200);
    assert.equal(calendar.data.items[0].name, '개교기념일');
    assert.deepEqual(calendar.data.items[0].grades, ['1']);

    const meals = await admin.request('/api/neis/meals?date=2026-10-31');
    assert.equal(meals.status, 200);
    assert.equal(meals.data.items[0].menu, '밥\n국\n김치(1,2)');
    assert.equal(JSON.stringify(meals.data).includes('<br'), false);
    assert.equal(upstream.calls.every(url => url.searchParams.get('KEY') === 'synthetic-neis-key'), true);

    await app.store.addStaffGrant({ schoolId: 'school-alpha', userId: 'staff.delegated', grantedBy: 'admin.alpha' });
    const staff = makeClient(app.base);
    assert.equal((await staff.login('staff.delegated')).data.access.canRead, true);
    assert.equal((await staff.request('/api/neis/school-info')).status, 200);
    const writeDenied = await staff.request('/api/neis/school', {
      method: 'PUT', body: { officeCode: 'J10', schoolCode: '1234567' }
    });
    assert.equal(writeDenied.status, 403);
    assert.equal(writeDenied.data.error.code, 'WRITE_NOT_ALLOWED');
  } finally {
    await app.close();
  }
});

test('기존 학교 연결에 유형이 없어도 나이스 학교정보에서 유형을 확인해 시간표를 조회한다', async () => {
  const upstream = syntheticFetch();
  const app = await startApp({
    env: { NEIS_OPENAPI_KEY: 'synthetic-neis-key' },
    neisFetchImpl: upstream.fetchImpl
  });
  try {
    await app.store.setNeisSchool('school-alpha', {
      schoolId: 'school-alpha', officeCode: 'J10', schoolCode: '1234567', linkedAt: '2026-10-01T00:00:00.000Z'
    });
    const admin = makeClient(app.base);
    await admin.login('admin.alpha');
    const timetable = await admin.request('/api/neis/timetable?date=2026-10-31&grade=3&class=2');
    assert.equal(timetable.status, 200);
    assert.equal(timetable.data.items[0].subject, '국어');
    assert.equal(upstream.calls.some(url => url.pathname.endsWith('/schoolInfo')), true);
    assert.equal(upstream.calls.some(url => url.pathname.endsWith('/elsTimetable')), true);
  } finally {
    await app.close();
  }
});

test('인증키가 없거나 유효하지 않은 경우 닫힌 응답을 준다', async () => {
  const noKeyApp = await startApp({ neisFetchImpl: async () => { throw new Error('should not call upstream'); } });
  try {
    const admin = makeClient(noKeyApp.base);
    await admin.login('admin.alpha');
    const unavailable = await admin.request('/api/neis/schools?query=합성');
    assert.equal(unavailable.status, 503);
    assert.equal(unavailable.data.error.code, 'NEIS_NOT_CONFIGURED');
  } finally {
    await noKeyApp.close();
  }

  const upstream = syntheticFetch({ invalidKey: true });
  const invalidKeyApp = await startApp({
    env: { NEIS_OPENAPI_KEY: 'synthetic-invalid-key' },
    neisFetchImpl: upstream.fetchImpl
  });
  try {
    const admin = makeClient(invalidKeyApp.base);
    await admin.login('admin.alpha');
    const invalid = await admin.request('/api/neis/schools?query=합성');
    assert.equal(invalid.status, 503);
    assert.equal(invalid.data.error.code, 'NEIS_KEY_INVALID');
  } finally {
    await invalidKeyApp.close();
  }
});
