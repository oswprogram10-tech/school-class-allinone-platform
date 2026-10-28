import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { createFirestoreStore } from '../src/storage/firestore-store.js';

const clone = value => JSON.parse(JSON.stringify(value));
const digest = value => createHash('sha256').update(String(value)).digest('hex');

class Snapshot {
  constructor(value) { this.value = value ? clone(value) : null; this.exists = Boolean(value); }
  data() { return this.value ? clone(this.value) : undefined; }
  get(field) { return this.value?.[field]; }
}

class FakeFirestore {
  constructor() { this.databaseId = 'b21-school-operations'; this.rows = new Map(); }
  bucket(name) {
    if (!this.rows.has(name)) this.rows.set(name, new Map());
    return this.rows.get(name);
  }
  collection(name) {
    const db = this;
    return {
      doc(id) { return new Reference(db, name, id); },
      where(field, operator, value) {
        assert.equal(operator, '==');
        return { get: async () => ({ docs: [...db.bucket(name).entries()
          .filter(([, row]) => row[field] === value)
          .map(([id, row]) => ({ id, data: () => clone(row) }))] }) };
      }
    };
  }
  async runTransaction(work) {
    const operations = [];
    const tx = {
      get: ref => ref.get(),
      create: (ref, value) => operations.push({ type: 'create', ref, value: clone(value) }),
      set: (ref, value) => operations.push({ type: 'set', ref, value: clone(value) }),
      delete: ref => operations.push({ type: 'delete', ref })
    };
    const result = await work(tx);
    for (const operation of operations) {
      if (operation.type === 'create' && operation.ref.exists()) throw new Error('already exists');
    }
    for (const operation of operations) {
      if (operation.type === 'delete') operation.ref.remove();
      else operation.ref.write(operation.value);
    }
    return result;
  }
}

class Reference {
  constructor(db, collection, id) { this.db = db; this.collection = collection; this.id = id; this.path = `${collection}/${id}`; }
  exists() { return this.db.bucket(this.collection).has(this.id); }
  async get() { return new Snapshot(this.db.bucket(this.collection).get(this.id)); }
  async create(value) { if (this.exists()) throw new Error('already exists'); this.write(value); }
  async set(value) { this.write(value); }
  async delete() { this.remove(); }
  write(value) { this.db.bucket(this.collection).set(this.id, clone(value)); }
  remove() { this.db.bucket(this.collection).delete(this.id); }
}

test('Firestore schedule delete and audit snapshot commit together in the dedicated database', async () => {
  const firestore = new FakeFirestore();
  const store = createFirestoreStore({ projectId: 'synthetic-project', databaseId: firestore.databaseId, firestore });
  const schedule = { id: 'synthetic-schedule', schoolId: 'school-a', title: '합성 일정', date: '2026-10-28' };
  await store.insertSchedule(schedule);
  const audit = { id: 'audit-synthetic-1', schoolId: 'school-a', collection: 'schedules', recordId: schedule.id, action: 'deleted' };

  assert.equal(await store.deleteScheduleWithAudit('school-b', schedule.id, audit), false);
  assert.ok(await store.getSchedule('school-a', schedule.id));
  assert.equal(await store.deleteScheduleWithAudit('school-a', schedule.id, audit), true);
  assert.equal(await store.getSchedule('school-a', schedule.id), null);
  assert.deepEqual(await store.listAudit('school-a'), [{ ...audit, snapshot: schedule }]);
});

test('Firestore meal updates move the unique slot atomically and deletion includes its audit snapshot', async () => {
  const firestore = new FakeFirestore();
  const store = createFirestoreStore({ projectId: 'synthetic-project', databaseId: firestore.databaseId, firestore });
  const meal = { id: 'synthetic-meal', schoolId: 'school-a', date: '2026-10-28', mealType: 'lunch', menu: '합성 메뉴' };
  await store.insertMeal(meal);
  const next = { ...meal, date: '2026-10-29', menu: '수정된 합성 메뉴' };
  await store.replaceMeal('school-a', meal.id, next);

  assert.equal(await store.findMealSlot('school-a', meal.date, meal.mealType), null);
  assert.deepEqual(await store.findMealSlot('school-a', next.date, next.mealType), next);
  const audit = { id: 'audit-synthetic-2', schoolId: 'school-a', collection: 'meals', recordId: meal.id, action: 'deleted' };
  assert.equal(await store.deleteMealWithAudit('school-a', meal.id, audit), true);
  assert.equal(await store.getMeal('school-a', meal.id), null);
  assert.equal(await store.findMealSlot('school-a', next.date, next.mealType), null);
  assert.deepEqual(await store.listAudit('school-a'), [{ ...audit, snapshot: next }]);
});
