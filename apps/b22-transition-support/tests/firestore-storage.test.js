const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const { FirestoreStorageAdapter } = require('../src/storage/firestore-storage');

const copy = value => JSON.parse(JSON.stringify(value));

class Snapshot {
  constructor(value) { this.value = value ? copy(value) : null; this.exists = Boolean(value); }
  data() { return this.value ? copy(this.value) : undefined; }
  get(field) { return this.value?.[field]; }
}

class FakeFirestore {
  constructor() { this.databaseId = 'b22-transition-support'; this.rows = new Map(); }
  bucket(name) {
    if (!this.rows.has(name)) this.rows.set(name, new Map());
    return this.rows.get(name);
  }
  collection(name) {
    const db = this;
    return {
      doc(id) { return new Reference(db, name, id); },
      async get() { return { docs: [...db.bucket(name).entries()].map(([id, row]) => ({ id, data: () => copy(row) })) }; },
      where(field, operator, value) {
        return { get: async () => ({ docs: [...db.bucket(name).entries()
          .filter(([, row]) => operator === 'array-contains'
            ? Array.isArray(row[field]) && row[field].includes(value)
            : row[field] === value)
          .map(([id, row]) => ({ id, data: () => copy(row) }))] }) };
      }
    };
  }
  async runTransaction(work) {
    const operations = [];
    const tx = {
      get: ref => ref.get(),
      create: (ref, value) => operations.push({ type: 'create', ref, value: copy(value) }),
      set: (ref, value) => operations.push({ type: 'set', ref, value: copy(value) }),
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
  constructor(db, collection, id) { this.db = db; this.collection = collection; this.id = id; }
  exists() { return this.db.bucket(this.collection).has(this.id); }
  async get() { return new Snapshot(this.db.bucket(this.collection).get(this.id)); }
  async create(value) { if (this.exists()) throw new Error('already exists'); this.write(value); }
  async set(value) { this.write(value); }
  async delete() { this.remove(); }
  write(value) { this.db.bucket(this.collection).set(this.id, copy(value)); }
  remove() { this.db.bucket(this.collection).delete(this.id); }
}

test('B22 membership reservation rejects a second group atomically and release preserves learning records', async () => {
  const firestore = new FakeFirestore();
  const storage = new FirestoreStorageAdapter({projectId:'synthetic-project',databaseId:firestore.databaseId,firestore});
  await storage.createGroup({id:'first'}); await storage.createGroup({id:'second'});
  await storage.addMembership({group_id:'first',student_id:'student-a'});
  await storage.saveProgress({student_id:'student-a',activity_id:'activity-a',checked_items:['item-a']});
  await assert.rejects(storage.addMembership({group_id:'second',student_id:'student-a'}),/이미 다른 전환 그룹/);
  assert.equal(await storage.getMembership('second','student-a'),null);
  await storage.removeMembership('first','student-a');
  assert.equal(await storage.getStudentGroup('student-a'),null);
  assert.deepEqual((await storage.getProgress('student-a','activity-a')).checked_items,['item-a']);
  await storage.addMembership({group_id:'second',student_id:'student-a'});
  assert.equal((await storage.getStudentGroup('student-a')).id,'second');
});

test('an empty production database has neutral activities and no fictional school guides', async () => {
  const firestore = new FakeFirestore();
  const storage = new FirestoreStorageAdapter({projectId:'synthetic-project',databaseId:firestore.databaseId,firestore});
  const activities=await storage.listActivitiesByPeriod('ELEM_6_TERM_2');
  assert.equal(activities.length,2);
  assert.equal((await storage.getActivity(activities[0].id)).id,activities[0].id);
  assert.equal(await storage.getActivity('nonexistent'),null);
  assert.match((await storage.getCommonGuide()).summary,/公式|공식 안내가 아니/);
  assert.deepEqual(await storage.listPublishedSchoolGuides(),[]);
});

test('B22 Firestore adapter isolates data and stores one-time flows and hashed app sessions', async () => {
  const firestore = new FakeFirestore();
  const storage = new FirestoreStorageAdapter({
    projectId: 'synthetic-project', databaseId: firestore.databaseId, firestore
  });
  const group = { id: 'synthetic-group', assigned_staff_ids: ['synthetic-teacher'] };
  await storage.createGroup(group);
  assert.deepEqual(await storage.listGroupsForStaff('synthetic-teacher'), [group]);
  await storage.addMembership({ group_id: group.id, student_id: 'synthetic-student' });
  assert.equal((await storage.getStudentGroup('synthetic-student')).id, group.id);

  const flow = { id: 'synthetic-flow', state: 'state', nonce: 'nonce', verifier: 'verifier',
    expiresAt: new Date(Date.now() + 60_000).toISOString() };
  await storage.createAuthFlow(flow);
  assert.equal((await storage.consumeAuthFlow(flow.id)).state, 'state');
  assert.equal(await storage.consumeAuthFlow(flow.id), null);

  const rawToken = 'synthetic-app-session-token';
  const session = { id: 'synthetic-teacher', name: '합성 교사', role: 'staff',
    expires_at: new Date(Date.now() + 60_000).toISOString() };
  await storage.createAppSession(rawToken, session);
  assert.equal((await storage.getAppSession(rawToken)).id, 'synthetic-teacher');
  const hashedId = crypto.createHash('sha256').update(rawToken).digest('hex');
  assert.ok(firestore.bucket('authSessions').has(hashedId));
  assert.ok(!firestore.bucket('authSessions').has(rawToken));
  assert.equal(await storage.deleteAppSession(rawToken), true);
  assert.equal(await storage.getAppSession(rawToken), null);
});
