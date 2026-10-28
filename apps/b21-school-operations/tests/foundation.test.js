import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { mkdtemp, rm } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { loadConfig } from '../src/config.js';
import { AppError } from '../src/errors.js';
import { createRuntime } from '../src/runtime.js';
import { createDevFileStore } from '../src/storage/dev-file-store.js';
import { createStateStore } from '../src/storage/state-store.js';
import { createUnconfiguredStore } from '../src/storage/unconfigured-store.js';
import {
  daysInMonth,
  firstWeekdayOfMonth,
  kstMonth,
  kstParts,
  kstToday,
  shiftMonth
} from '../src/time.js';
import { isIsoDate, isIsoMonth, isIsoTime } from '../src/validation.js';

test('한국 시간 기준 오늘·이번 달을 계산한다', () => {
  assert.equal(kstToday(new Date('2026-10-27T14:59:00.000Z')), '2026-10-27');
  assert.equal(kstToday(new Date('2026-10-27T15:00:00.000Z')), '2026-10-28');
  assert.equal(kstMonth(new Date('2026-10-31T15:00:00.000Z')), '2026-11');
  assert.deepEqual(kstParts(new Date('2026-10-27T15:05:00.000Z')), {
    date: '2026-10-28',
    time: '00:05'
  });

  assert.equal(shiftMonth('2026-12', 1), '2027-01');
  assert.equal(shiftMonth('2026-01', -1), '2025-12');
  assert.equal(daysInMonth('2024-02'), 29);
  assert.equal(daysInMonth('2026-02'), 28);
  assert.equal(firstWeekdayOfMonth('2026-10'), 4);
});

test('날짜·시간 형식 검증은 실제 달력과 범위를 확인한다', () => {
  assert.equal(isIsoDate('2024-02-29'), true);
  assert.equal(isIsoDate('2026-02-29'), false);
  assert.equal(isIsoDate('2026-02-30'), false);
  assert.equal(isIsoDate('2026-1-01'), false);
  assert.equal(isIsoDate('1999-12-31'), false);
  assert.equal(isIsoMonth('2026-10'), true);
  assert.equal(isIsoMonth('2026-13'), false);
  assert.equal(isIsoMonth('2026-1'), false);
  assert.equal(isIsoTime('00:00'), true);
  assert.equal(isIsoTime('23:59'), true);
  assert.equal(isIsoTime('24:00'), false);
  assert.equal(isIsoTime('9:00'), false);
});

test('환경 변수가 없으면 운영 fail-closed 기본값으로 시작한다', () => {
  const defaults = loadConfig({});
  assert.equal(defaults.environment, 'production');
  assert.equal(defaults.production, true);
  assert.equal(defaults.auth.mode, 'not_configured');
  assert.equal(defaults.storage.mode, 'not_configured');
  assert.deepEqual(defaults.devDelegatedStaff, []);
  assert.equal(defaults.port, 4100);
  assert.equal(defaults.host, '127.0.0.1');
});

test('Cloud Run PORT uses the assigned port and listens on all interfaces', () => {
  const cloudRun = loadConfig({ B21_ENV: 'production', PORT: '8080' });
  assert.equal(cloudRun.port, 8080);
  assert.equal(cloudRun.host, '0.0.0.0');

  const platformPortWins = loadConfig({ B21_ENV: 'production', PORT: '8080', B21_PORT: '4100' });
  assert.equal(platformPortWins.port, 8080);
});

test('개발 모드와 개발용 파일 저장은 각각 명시적으로 켜야 한다', () => {
  const envOnly = loadConfig({ B21_ENV: 'development' });
  assert.equal(envOnly.auth.mode, 'not_configured');
  assert.equal(envOnly.storage.mode, 'not_configured');

  const authOnly = loadConfig({ B21_ENV: 'development', B21_DEV_AUTH: '1' });
  assert.equal(authOnly.auth.mode, 'development');
  assert.equal(authOnly.storage.mode, 'not_configured');
  assert.deepEqual(authOnly.devDelegatedStaff, []);

  const storageOnly = loadConfig({ B21_ENV: 'development', B21_DEV_STORAGE: 'file' });
  assert.equal(storageOnly.auth.mode, 'not_configured');
  assert.equal(storageOnly.storage.mode, 'development-file');

  const full = loadConfig({
    B21_ENV: 'development',
    B21_DEV_AUTH: '1',
    B21_DEV_STORAGE: 'file',
    B21_DEV_DATA_FILE: 'dev-data.json',
    B21_DEV_DELEGATED_STAFF: 'staff.delegated, admin.alpha'
  });
  assert.equal(full.auth.mode, 'development');
  assert.equal(full.storage.mode, 'development-file');
  assert.equal(full.storage.file, 'dev-data.json');
  assert.deepEqual(full.devDelegatedStaff, ['staff.delegated', 'admin.alpha']);

  const testEnvironment = loadConfig({
    B21_ENV: 'test',
    B21_DEV_AUTH: '1',
    B21_DEV_STORAGE: 'file'
  });
  assert.equal(testEnvironment.auth.mode, 'development');
  assert.equal(testEnvironment.storage.mode, 'development-file');
  assert.equal(testEnvironment.production, false);
});

test('운영 모드는 어떤 개발용 플래그도 무시한다', () => {
  const production = loadConfig({
    B21_ENV: 'production',
    B21_DEV_AUTH: '1',
    B21_DEV_STORAGE: 'file',
    B21_DEV_DATA_FILE: 'should-not-be-used.json',
    B21_DEV_DELEGATED_STAFF: 'staff.delegated'
  });
  assert.equal(production.production, true);
  assert.equal(production.auth.mode, 'not_configured');
  assert.equal(production.storage.mode, 'not_configured');
  assert.deepEqual(production.devDelegatedStaff, []);

  // 운영에서는 개발용 값을 파싱하지 않으므로 잘못된 값도 무시된다.
  const invalidDevFlags = loadConfig({
    B21_ENV: 'production',
    B21_DEV_AUTH: 'yes',
    B21_DEV_STORAGE: 'bogus'
  });
  assert.equal(invalidDevFlags.auth.mode, 'not_configured');
  assert.equal(invalidDevFlags.storage.mode, 'not_configured');
});

test('잘못된 환경 설정은 시작 전에 명확한 오류로 거부된다', () => {
  assert.throws(() => loadConfig({ B21_ENV: 'staging' }), /B21_ENV "staging"/);
  assert.throws(() => loadConfig({ B21_ENV: 'development', B21_DEV_AUTH: 'true' }), /B21_DEV_AUTH/);
  assert.throws(() => loadConfig({ B21_ENV: 'development', B21_DEV_STORAGE: 'memory' }), /B21_DEV_STORAGE/);
  assert.throws(() => loadConfig({ B21_PORT: '0' }), /B21_PORT/);
  assert.throws(() => loadConfig({ B21_PORT: '70000' }), /B21_PORT/);
  assert.throws(() => loadConfig({ B21_PUBLIC_ORIGIN: 'https://app.example/path' }), /B21_PUBLIC_ORIGIN/);
});

test('서버 런타임은 기본 설정에서 미설정 어댑터를 선택한다', async () => {
  const runtime = await createRuntime({
    config: loadConfig({}),
    logger: { log() {}, warn() {}, error() {} }
  });
  assert.equal(runtime.config.production, true);
  assert.equal(runtime.auth.mode, 'not_configured');
  assert.equal(runtime.store.mode, 'not_configured');
  assert.deepEqual(runtime.seededDelegatedStaff, []);
  await assert.rejects(runtime.store.listSchedules('school-alpha', { month: '2026-10' }), error => {
    assert.equal(error.code, 'STORAGE_NOT_CONFIGURED');
    return true;
  });
});

test('서버 런타임은 두 개발 플래그가 모두 있을 때만 파일 저장과 합성 위임을 켠다', async () => {
  const directory = await mkdtemp(path.join(os.tmpdir(), 'b21-runtime-'));
  const file = path.join(directory, 'dev-data.json');
  const silent = { log() {}, warn() {}, error() {} };
  try {
    const full = await createRuntime({
      config: loadConfig({
        B21_ENV: 'development',
        B21_DEV_AUTH: '1',
        B21_DEV_STORAGE: 'file',
        B21_DEV_DATA_FILE: file,
        B21_DEV_DELEGATED_STAFF: 'staff.delegated'
      }),
      logger: silent
    });
    assert.equal(full.auth.mode, 'development');
    assert.equal(full.store.mode, 'development-file');
    assert.equal(await full.store.hasStaffGrant('school-alpha', 'staff.delegated'), true);
    assert.deepEqual(full.seededDelegatedStaff, ['staff.delegated']);

    const authOnly = await createRuntime({
      config: loadConfig({
        B21_ENV: 'development',
        B21_DEV_AUTH: '1',
        B21_DEV_STORAGE: '',
        B21_DEV_DELEGATED_STAFF: 'staff.delegated'
      }),
      logger: silent
    });
    assert.equal(authOnly.auth.mode, 'development');
    assert.equal(authOnly.store.mode, 'not_configured');
    assert.deepEqual(authOnly.seededDelegatedStaff, []);

    const storageOnly = await createRuntime({
      config: loadConfig({
        B21_ENV: 'development',
        B21_DEV_AUTH: '',
        B21_DEV_STORAGE: 'file',
        B21_DEV_DATA_FILE: path.join(directory, 'storage-only.json'),
        B21_DEV_DELEGATED_STAFF: 'staff.delegated'
      }),
      logger: silent
    });
    assert.equal(storageOnly.auth.mode, 'not_configured');
    assert.equal(storageOnly.store.mode, 'development-file');
    assert.deepEqual(storageOnly.seededDelegatedStaff, []);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test('운영 런타임은 개발 플래그가 있어도 파일을 만들지 않고 미설정으로 남는다', async () => {
  const directory = await mkdtemp(path.join(os.tmpdir(), 'b21-runtime-prod-'));
  const file = path.join(directory, 'must-not-exist.json');
  try {
    const runtime = await createRuntime({
      config: loadConfig({
        B21_ENV: 'production',
        B21_DEV_AUTH: '1',
        B21_DEV_STORAGE: 'file',
        B21_DEV_DATA_FILE: file,
        B21_DEV_DELEGATED_STAFF: 'staff.delegated'
      }),
      logger: { log() {}, warn() {}, error() {} }
    });
    assert.equal(runtime.auth.mode, 'not_configured');
    assert.equal(runtime.store.mode, 'not_configured');
    assert.deepEqual(runtime.seededDelegatedStaff, []);
    assert.equal(existsSync(file), false);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test('개발용 JSON 파일 저장소는 다시 열어도 자료를 유지한다', async () => {
  const directory = await mkdtemp(path.join(os.tmpdir(), 'b21-store-'));
  const file = path.join(directory, 'dev-data.json');
  try {
    const store = await createDevFileStore(file);
    await store.insertSchedule({
      id: 'sch_1',
      schoolId: 'school-alpha',
      title: '파일 저장 일정',
      date: '2026-10-28',
      startTime: '09:00',
      endTime: '10:00',
      category: 'academic',
      note: '',
      createdAt: '2026-10-28T00:00:00.000Z',
      createdBy: 'admin.alpha',
      updatedAt: '2026-10-28T00:00:00.000Z',
      updatedBy: 'admin.alpha',
      history: []
    });

    const reopened = await createDevFileStore(file);
    const items = await reopened.listSchedules('school-alpha', { month: '2026-10' });
    assert.equal(items.length, 1);
    assert.equal(items[0].title, '파일 저장 일정');

    await reopened.insertMeal({
      id: 'meal_1',
      schoolId: 'school-alpha',
      date: '2026-10-28',
      mealType: 'lunch',
      menu: '현미밥',
      note: '',
      history: []
    });
    const reopenedAgain = await createDevFileStore(file);
    const meals = await reopenedAgain.listMeals('school-alpha', { month: '2026-10' });
    assert.equal(meals.length, 1);
    assert.equal(meals[0].menu, '현미밥');
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test('저장 실패 시 메모리 상태를 바꾸지 않는다', async () => {
  let fail = false;
  const store = createStateStore({
    persist: async () => {
      if (fail) throw new Error('disk full');
    }
  });
  const record = {
    id: 'sch_1',
    schoolId: 'school-alpha',
    title: '실패 테스트',
    date: '2026-10-28',
    startTime: '',
    endTime: '',
    category: 'other',
    note: '',
    history: []
  };
  await store.insertSchedule(record);
  fail = true;
  await assert.rejects(store.insertSchedule({ ...record, id: 'sch_2' }), /disk full/);
  assert.equal((await store.listSchedules('school-alpha', { month: '2026-10' })).length, 1);
});

test('미설정 운영 저장소는 503 STORAGE_NOT_CONFIGURED로 닫힌다', async () => {
  const store = createUnconfiguredStore();
  assert.equal(store.mode, 'not_configured');
  await assert.rejects(store.listSchedules('school-alpha', { month: '2026-10' }), error => {
    assert.ok(error instanceof AppError);
    assert.equal(error.status, 503);
    assert.equal(error.code, 'STORAGE_NOT_CONFIGURED');
    return true;
  });
});
