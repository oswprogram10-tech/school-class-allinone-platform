import { createHash } from 'node:crypto';
import { Firestore } from '@google-cloud/firestore';
import { AppError } from '../errors.js';

const DATABASE_ID = 'b21-school-operations';
const COLLECTIONS = ['sessions', 'schedules', 'meals', 'mealSlots', 'neisSchools', 'grants', 'audit', 'authFlows'];
const MEAL_ORDER = { breakfast: 0, lunch: 1, dinner: 2, snack: 3 };
const digest = value => createHash('sha256').update(String(value)).digest('hex');
const clean = value => JSON.parse(JSON.stringify(value));
const timestampMillis = value => value?.toDate ? value.toDate().getTime() : Date.parse(value);
const toStoredSession = session => {
  const { token, ...stored } = clean(session);
  if (stored.expiresAt) stored.expiresAt = new Date(stored.expiresAt);
  return { token, stored };
};
const fromStoredSession = (session, token) => {
  if (!session) return null;
  const expiry = session.expiresAt ? timestampMillis(session.expiresAt) : NaN;
  return {
    ...session,
    token,
    ...(session.expiresAt ? { expiresAt: Number.isFinite(expiry) ? new Date(expiry).toISOString() : '' } : {})
  };
};

function assertConfig({ projectId, databaseId }) {
  if (!projectId || databaseId !== DATABASE_ID) {
    throw new Error(`B21 Firestore requires an explicit project and databaseId=${DATABASE_ID}`);
  }
}

function compareSchedules(a, b) {
  return String(a.date).localeCompare(String(b.date))
    || String(a.startTime || '00:00').localeCompare(String(b.startTime || '00:00'))
    || String(a.title || '').localeCompare(String(b.title || ''), 'ko');
}

function compareMeals(a, b) {
  return String(a.date).localeCompare(String(b.date))
    || (MEAL_ORDER[a.mealType] ?? 9) - (MEAL_ORDER[b.mealType] ?? 9);
}

/** Firestore adapter pinned to B21's dedicated named database. */
export function createFirestoreStore({ projectId, databaseId, firestore } = {}) {
  assertConfig({ projectId, databaseId });
  const db = firestore || new Firestore({ projectId, databaseId });
  if (db.databaseId && db.databaseId !== DATABASE_ID) {
    throw new Error(`B21 refused Firestore database ${db.databaseId}`);
  }
  const collection = name => {
    if (!COLLECTIONS.includes(name)) throw new Error('Unknown B21 collection');
    return db.collection(name);
  };
  const recordRef = (name, id) => collection(name).doc(digest(id));
  const read = async (name, id) => {
    const snap = await recordRef(name, id).get();
    return snap.exists ? snap.data() : null;
  };
  const list = async (name, field, value) => {
    const snap = await collection(name).where(field, '==', value).get();
    return snap.docs.map(doc => doc.data());
  };
  const scopedRecord = async (name, schoolId, id) => {
    const row = await read(name, id);
    return row?.schoolId === schoolId ? row : null;
  };
  const listRecords = async (name, schoolId, { month, date }) => {
    const snap = await collection(name).where('schoolId', '==', schoolId).get();
    return snap.docs.map(doc => doc.data()).filter(row => date ? row.date === date : !month || row.date?.slice(0, 7) === month);
  };

  return {
    mode: 'firestore',
    databaseId: DATABASE_ID,
    async createSession(session) {
      const { token, stored } = toStoredSession(session);
      await recordRef('sessions', token).set(stored);
      return session;
    },
    async getSession(token) {
      const row = await read('sessions', token);
      return fromStoredSession(row, token);
    },
    async updateSession(session) {
      const ref = recordRef('sessions', session.token);
      const snap = await ref.get();
      if (!snap.exists) return null;
      const { token, stored } = toStoredSession(session);
      await ref.set(stored);
      return session;
    },
    async deleteSession(token) {
      const ref = recordRef('sessions', token);
      const snap = await ref.get();
      if (!snap.exists) return false;
      await ref.delete(); return true;
    },
    async createAuthFlow(flow) {
      await recordRef('authFlows', flow.id).create({ ...clean(flow), expiresAt: new Date(flow.expiresAt) });
      return flow;
    },
    async consumeAuthFlow(id) {
      const ref = recordRef('authFlows', id);
      return db.runTransaction(async tx => {
        const snap = await tx.get(ref);
        if (!snap.exists) return null;
        const value = snap.data();
        const expiry = timestampMillis(value.expiresAt);
        if (!Number.isFinite(expiry) || expiry <= Date.now()) { tx.delete(ref); return null; }
        tx.delete(ref);
        return value;
      });
    },
    async listSchedules(schoolId, filters = {}) {
      return (await listRecords('schedules', schoolId, filters)).sort(compareSchedules);
    },
    async getSchedule(schoolId, id) { return scopedRecord('schedules', schoolId, id); },
    async insertSchedule(record) {
      await recordRef('schedules', record.id).create(clean(record)); return record;
    },
    async replaceSchedule(schoolId, id, record) {
      const ref = recordRef('schedules', id);
      return db.runTransaction(async tx => {
        const snap = await tx.get(ref);
        if (!snap.exists || snap.get('schoolId') !== schoolId) return null;
        tx.set(ref, clean(record)); return record;
      });
    },
    async deleteSchedule(schoolId, id) {
      const ref = recordRef('schedules', id);
      return db.runTransaction(async tx => {
        const snap = await tx.get(ref);
        if (!snap.exists || snap.get('schoolId') !== schoolId) return false;
        tx.delete(ref); return true;
      });
    },
    async deleteScheduleWithAudit(schoolId, id, audit) {
      const ref = recordRef('schedules', id);
      const auditRef = recordRef('audit', audit.id);
      return db.runTransaction(async tx => {
        const snap = await tx.get(ref);
        if (!snap.exists || snap.get('schoolId') !== schoolId) return false;
        tx.delete(ref);
        tx.create(auditRef, clean({ ...audit, snapshot: snap.data() }));
        return true;
      });
    },
    async listMeals(schoolId, filters = {}) {
      return (await listRecords('meals', schoolId, filters)).sort(compareMeals);
    },
    async getMeal(schoolId, id) { return scopedRecord('meals', schoolId, id); },
    async findMealSlot(schoolId, date, mealType, excludeId = '') {
      const snap = await collection('meals').where('schoolId', '==', schoolId).get();
      const row = snap.docs.map(doc => doc.data()).find(item => item.date === date && item.mealType === mealType && item.id !== excludeId);
      return row || null;
    },
    async insertMeal(record) {
      const ref = recordRef('meals', record.id);
      const slotRef = collection('mealSlots').doc(digest(`${record.schoolId}\0${record.date}\0${record.mealType}`));
      await db.runTransaction(async tx => {
        const slot = await tx.get(slotRef);
        if (slot.exists) throw new AppError(409, 'DUPLICATE_MEAL', '같은 날짜와 급식 구분의 식단이 이미 있습니다. 기존 식단을 수정해 주세요.');
        tx.create(ref, clean(record));
        tx.create(slotRef, { mealId: record.id, schoolId: record.schoolId, date: record.date, mealType: record.mealType });
      });
      return record;
    },
    async replaceMeal(schoolId, id, record) {
      const ref = recordRef('meals', id);
      return db.runTransaction(async tx => {
        const oldRow = await tx.get(ref);
        if (!oldRow.exists || oldRow.get('schoolId') !== schoolId) return null;
        const old = oldRow.data();
        const oldSlot = collection('mealSlots').doc(digest(`${schoolId}\0${old.date}\0${old.mealType}`));
        const nextSlot = collection('mealSlots').doc(digest(`${schoolId}\0${record.date}\0${record.mealType}`));
        const oldSlotSnap = await tx.get(oldSlot);
        const nextSlotSnap = nextSlot.path === oldSlot.path ? oldSlotSnap : await tx.get(nextSlot);
        if (!oldSlotSnap.exists || oldSlotSnap.get('mealId') !== id) {
          throw new AppError(500, 'MEAL_SLOT_INCONSISTENT', '급식 중복 방지 기록을 확인할 수 없습니다. 관리자에게 문의해 주세요.');
        }
        if (nextSlot.path !== oldSlot.path && nextSlotSnap.exists) throw new AppError(409, 'DUPLICATE_MEAL', '같은 날짜와 급식 구분의 식단이 이미 있습니다. 기존 식단을 수정해 주세요.');
        tx.set(ref, clean(record));
        if (nextSlot.path !== oldSlot.path) { tx.delete(oldSlot); tx.create(nextSlot, { mealId: id, schoolId, date: record.date, mealType: record.mealType }); }
        return record;
      });
    },
    async deleteMeal(schoolId, id) {
      const ref = recordRef('meals', id);
      return db.runTransaction(async tx => {
        const snap = await tx.get(ref);
        if (!snap.exists || snap.get('schoolId') !== schoolId) return false;
        const row = snap.data();
        const slotRef = collection('mealSlots').doc(digest(`${schoolId}\0${row.date}\0${row.mealType}`));
        tx.delete(ref); tx.delete(slotRef); return true;
      });
    },
    async getNeisSchool(schoolId) {
      return scopedRecord('neisSchools', schoolId, schoolId);
    },
    async setNeisSchool(schoolId, record) {
      const ref = recordRef('neisSchools', schoolId);
      const value = clean({ ...record, schoolId });
      await ref.set(value);
      return value;
    },
    async deleteMealWithAudit(schoolId, id, audit) {
      const ref = recordRef('meals', id);
      const auditRef = recordRef('audit', audit.id);
      return db.runTransaction(async tx => {
        const snap = await tx.get(ref);
        if (!snap.exists || snap.get('schoolId') !== schoolId) return false;
        const row = snap.data();
        const slotRef = collection('mealSlots').doc(digest(`${schoolId}\0${row.date}\0${row.mealType}`));
        tx.delete(ref);
        tx.delete(slotRef);
        tx.create(auditRef, clean({ ...audit, snapshot: row }));
        return true;
      });
    },
    async hasStaffGrant(schoolId, userId) {
      return Boolean(await read('grants', `${schoolId}\0${userId}`));
    },
    async addStaffGrant(grant) {
      const id = `${grant.schoolId}\0${grant.userId}`;
      const ref = recordRef('grants', id);
      return db.runTransaction(async tx => {
        const snap = await tx.get(ref);
        if (snap.exists) return false;
        tx.create(ref, { id: `grant_${digest(id).slice(0, 24)}`, ...grant, createdAt: grant.createdAt || new Date().toISOString() });
        return true;
      });
    },
    async listStaffGrants(schoolId) { return list('grants', 'schoolId', schoolId); },
    async appendAudit(entry) {
      await recordRef('audit', entry.id).create(clean(entry)); return entry;
    },
    async listAudit(schoolId) { return list('audit', 'schoolId', schoolId); }
  };
}
