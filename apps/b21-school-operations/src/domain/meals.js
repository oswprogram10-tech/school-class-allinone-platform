import { randomUUID } from 'node:crypto';
import { AppError } from '../errors.js';
import { pickMealInput, validateMealFields } from '../validation.js';

const EDITABLE_FIELDS = ['date', 'mealType', 'menu', 'note'];

function assertRead(access) {
  if (!access?.canRead) {
    throw new AppError(403, access?.reason || 'READ_NOT_ALLOWED',
      '이 학교의 급식 정보를 볼 권한이 없습니다. 학교 관리자에게 열람 권한을 요청해 주세요.');
  }
}

function assertWrite(access) {
  if (!access?.canWrite) {
    throw new AppError(403, access?.reason || 'WRITE_NOT_ALLOWED',
      '이 학교의 급식 정보를 수정할 권한이 없습니다.');
  }
}

function diffFields(before, after) {
  const changes = {};
  for (const key of EDITABLE_FIELDS) {
    const from = before[key] ?? '';
    const to = after[key] ?? '';
    if (from !== to) changes[key] = { from, to };
  }
  return changes;
}

function duplicateError(date, mealType) {
  return new AppError(409, 'DUPLICATE_MEAL',
    '같은 날짜와 급식 구분의 식단이 이미 있습니다. 기존 식단을 수정해 주세요.',
    { fields: { mealType: '이 날짜에 같은 급식 구분이 이미 등록되어 있습니다.' }, date, mealType });
}

export function createMealService({ store, now = () => new Date() }) {
  async function findOrThrow(schoolId, id) {
    const record = await store.getMeal(schoolId, id);
    if (!record) throw new AppError(404, 'MEAL_NOT_FOUND', '급식 정보를 찾을 수 없습니다.');
    return record;
  }

  return {
    async list({ access, month, date }) {
      assertRead(access);
      return store.listMeals(access.schoolId, { month, date });
    },

    async get({ access, id }) {
      assertRead(access);
      return findOrThrow(access.schoolId, id);
    },

    async create({ access, session, input }) {
      assertWrite(access);
      const data = validateMealFields(input);
      const duplicate = await store.findMealSlot(access.schoolId, data.date, data.mealType);
      if (duplicate) throw duplicateError(data.date, data.mealType);

      const timestamp = now().toISOString();
      const record = {
        id: 'meal_' + randomUUID(),
        schoolId: access.schoolId,
        ...data,
        createdAt: timestamp,
        createdBy: session.userId,
        updatedAt: timestamp,
        updatedBy: session.userId,
        history: [{
          at: timestamp,
          by: session.userId,
          action: 'created',
          changes: null
        }]
      };
      await store.insertMeal(record);
      return record;
    },

    async update({ access, session, id, input }) {
      assertWrite(access);
      const existing = await findOrThrow(access.schoolId, id);
      const merged = { ...existing, ...pickMealInput(input) };
      const data = validateMealFields(merged);
      const duplicate = await store.findMealSlot(access.schoolId, data.date, data.mealType, id);
      if (duplicate) throw duplicateError(data.date, data.mealType);

      const changes = diffFields(existing, data);
      if (Object.keys(changes).length === 0) return existing;

      const timestamp = now().toISOString();
      const record = {
        ...existing,
        ...data,
        updatedAt: timestamp,
        updatedBy: session.userId,
        history: [
          ...(Array.isArray(existing.history) ? existing.history : []),
          { at: timestamp, by: session.userId, action: 'updated', changes }
        ]
      };
      await store.replaceMeal(access.schoolId, id, record);
      return record;
    },

    async remove({ access, session, id }) {
      assertWrite(access);
      const existing = await findOrThrow(access.schoolId, id);
      const timestamp = now().toISOString();
      const audit = {
        id: 'audit_' + randomUUID(),
        schoolId: access.schoolId,
        collection: 'meals',
        recordId: id,
        action: 'deleted',
        by: session.userId,
        at: timestamp
      };
      if (typeof store.deleteMealWithAudit === 'function') {
        const deleted = await store.deleteMealWithAudit(access.schoolId, id, audit);
        if (!deleted) throw new AppError(404, 'MEAL_NOT_FOUND', '급식 정보를 찾을 수 없습니다.');
      } else {
        const deleted = await store.deleteMeal(access.schoolId, id);
        if (!deleted) throw new AppError(404, 'MEAL_NOT_FOUND', '급식 정보를 찾을 수 없습니다.');
        await store.appendAudit({ ...audit, snapshot: existing });
      }
      return { id, deletedAt: timestamp, deletedBy: session.userId };
    }
  };
}
