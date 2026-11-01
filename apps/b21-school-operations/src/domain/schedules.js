import { randomUUID } from 'node:crypto';
import { AppError } from '../errors.js';
import { pickScheduleInput, validateScheduleFields } from '../validation.js';

const EDITABLE_FIELDS = ['title', 'date', 'startTime', 'endTime', 'category', 'note'];

function assertRead(access) {
  if (!access?.canRead) {
    throw new AppError(403, access?.reason || 'READ_NOT_ALLOWED',
      '이 학교의 일정을 볼 권한이 없습니다. 학교 관리자에게 열람 권한을 요청해 주세요.');
  }
}

function assertWrite(access) {
  if (!access?.canWrite) {
    throw new AppError(403, access?.reason || 'WRITE_NOT_ALLOWED',
      '이 학교의 일정을 수정할 권한이 없습니다.');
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

export function createScheduleService({ store, now = () => new Date() }) {
  async function findOrThrow(schoolId, id) {
    const record = await store.getSchedule(schoolId, id);
    if (!record) throw new AppError(404, 'SCHEDULE_NOT_FOUND', '일정을 찾을 수 없습니다.');
    return record;
  }

  return {
    async list({ access, month, date }) {
      assertRead(access);
      const items = await store.listSchedules(access.schoolId, { month, date });
      return items;
    },

    async get({ access, id }) {
      assertRead(access);
      return findOrThrow(access.schoolId, id);
    },

    async create({ access, session, input }) {
      assertWrite(access);
      const data = validateScheduleFields(input);
      const timestamp = now().toISOString();
      const record = {
        id: 'sch_' + randomUUID(),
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
      await store.insertSchedule(record);
      return record;
    },

    async update({ access, session, id, input }) {
      assertWrite(access);
      const existing = await findOrThrow(access.schoolId, id);
      const merged = { ...existing, ...pickScheduleInput(input) };
      const data = validateScheduleFields(merged);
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
      await store.replaceSchedule(access.schoolId, id, record);
      return record;
    },

    async remove({ access, session, id }) {
      assertWrite(access);
      const existing = await findOrThrow(access.schoolId, id);
      const timestamp = now().toISOString();
      const audit = {
        id: 'audit_' + randomUUID(),
        schoolId: access.schoolId,
        collection: 'schedules',
        recordId: id,
        action: 'deleted',
        by: session.userId,
        at: timestamp
      };
      if (typeof store.deleteScheduleWithAudit === 'function') {
        const deleted = await store.deleteScheduleWithAudit(access.schoolId, id, audit);
        if (!deleted) throw new AppError(404, 'SCHEDULE_NOT_FOUND', '일정을 찾을 수 없습니다.');
      } else {
        const deleted = await store.deleteSchedule(access.schoolId, id);
        if (!deleted) throw new AppError(404, 'SCHEDULE_NOT_FOUND', '일정을 찾을 수 없습니다.');
        await store.appendAudit({ ...audit, snapshot: existing });
      }
      return { id, deletedAt: timestamp, deletedBy: session.userId };
    }
  };
}
