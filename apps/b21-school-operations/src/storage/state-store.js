import { randomUUID } from 'node:crypto';

const COLLECTIONS = ['sessions', 'schedules', 'meals', 'neisSchools', 'grants', 'audit'];
const MEAL_ORDER = { breakfast: 0, lunch: 1, dinner: 2, snack: 3 };

function blankState() {
  return { sessions: [], schedules: [], meals: [], neisSchools: [], grants: [], audit: [] };
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function normalizeState(initial) {
  const state = blankState();
  if (!initial || typeof initial !== 'object') return state;
  for (const name of COLLECTIONS) {
    if (Array.isArray(initial[name])) state[name] = initial[name].filter(item => item && typeof item === 'object');
  }
  return state;
}

function compareSchedules(a, b) {
  const byDate = String(a.date).localeCompare(String(b.date));
  if (byDate) return byDate;
  const byTime = String(a.startTime || '00:00').localeCompare(String(b.startTime || '00:00'));
  if (byTime) return byTime;
  return String(a.title || '').localeCompare(String(b.title || ''), 'ko');
}

function compareMeals(a, b) {
  const byDate = String(a.date).localeCompare(String(b.date));
  if (byDate) return byDate;
  return (MEAL_ORDER[a.mealType] ?? 9) - (MEAL_ORDER[b.mealType] ?? 9);
}

function matchesMonth(item, month) {
  return item.date.slice(0, 7) === month;
}

/**
 * 저장소의 공통 구현. persist를 넘기면 변경 때마다 초안을 먼저 저장하고,
 * 저장이 성공한 뒤에만 메모리 상태를 교체한다(실패 시 이전 상태 유지).
 * 이 파일은 저장소 인터페이스의 기준 구현이며, 운영 DB 어댑터도 같은
 * 메서드 계약을 구현해야 한다.
 */
export function createStateStore({ initial = null, persist = null, mode = 'memory' } = {}) {
  let state = normalizeState(initial);

  async function commit(mutate) {
    const draft = clone(state);
    const result = mutate(draft);
    if (persist) await persist(draft);
    state = draft;
    return result;
  }

  return {
    mode,

    async createSession(session) {
      return commit(draft => {
        draft.sessions = draft.sessions.filter(item => item.token !== session.token);
        draft.sessions.push(clone(session));
        return clone(session);
      });
    },
    async getSession(token) {
      const found = state.sessions.find(item => item.token === token);
      return found ? clone(found) : null;
    },
    async updateSession(session) {
      return commit(draft => {
        const index = draft.sessions.findIndex(item => item.token === session.token);
        if (index < 0) return null;
        draft.sessions[index] = clone(session);
        return clone(session);
      });
    },
    async deleteSession(token) {
      return commit(draft => {
        const before = draft.sessions.length;
        draft.sessions = draft.sessions.filter(item => item.token !== token);
        return draft.sessions.length !== before;
      });
    },

    async listSchedules(schoolId, { month, date } = {}) {
      return state.schedules
        .filter(item => item.schoolId === schoolId)
        .filter(item => (date ? item.date === date : matchesMonth(item, month)))
        .sort(compareSchedules)
        .map(clone);
    },
    async getSchedule(schoolId, id) {
      const found = state.schedules.find(item => item.schoolId === schoolId && item.id === id);
      return found ? clone(found) : null;
    },
    async insertSchedule(record) {
      return commit(draft => {
        draft.schedules.push(clone(record));
        return clone(record);
      });
    },
    async replaceSchedule(schoolId, id, record) {
      return commit(draft => {
        const index = draft.schedules.findIndex(item => item.schoolId === schoolId && item.id === id);
        if (index < 0) return null;
        draft.schedules[index] = clone(record);
        return clone(record);
      });
    },
    async deleteSchedule(schoolId, id) {
      return commit(draft => {
        const before = draft.schedules.length;
        draft.schedules = draft.schedules.filter(item => !(item.schoolId === schoolId && item.id === id));
        return draft.schedules.length !== before;
      });
    },

    async listMeals(schoolId, { month, date } = {}) {
      return state.meals
        .filter(item => item.schoolId === schoolId)
        .filter(item => (date ? item.date === date : matchesMonth(item, month)))
        .sort(compareMeals)
        .map(clone);
    },
    async getMeal(schoolId, id) {
      const found = state.meals.find(item => item.schoolId === schoolId && item.id === id);
      return found ? clone(found) : null;
    },
    async findMealSlot(schoolId, date, mealType, excludeId = '') {
      const found = state.meals.find(item => item.schoolId === schoolId
        && item.date === date && item.mealType === mealType && item.id !== excludeId);
      return found ? clone(found) : null;
    },
    async insertMeal(record) {
      return commit(draft => {
        draft.meals.push(clone(record));
        return clone(record);
      });
    },
    async replaceMeal(schoolId, id, record) {
      return commit(draft => {
        const index = draft.meals.findIndex(item => item.schoolId === schoolId && item.id === id);
        if (index < 0) return null;
        draft.meals[index] = clone(record);
        return clone(record);
      });
    },
    async deleteMeal(schoolId, id) {
      return commit(draft => {
        const before = draft.meals.length;
        draft.meals = draft.meals.filter(item => !(item.schoolId === schoolId && item.id === id));
        return draft.meals.length !== before;
      });
    },

    async getNeisSchool(schoolId) {
      const found = state.neisSchools.find(item => item.schoolId === schoolId);
      return found ? clone(found) : null;
    },
    async setNeisSchool(schoolId, record) {
      return commit(draft => {
        draft.neisSchools = draft.neisSchools.filter(item => item.schoolId !== schoolId);
        draft.neisSchools.push(clone({ ...record, schoolId }));
        return clone({ ...record, schoolId });
      });
    },

    async hasStaffGrant(schoolId, userId) {
      return state.grants.some(item => item.schoolId === schoolId && item.userId === userId);
    },
    async addStaffGrant({ schoolId, userId, grantedBy = '', createdAt = '' }) {
      return commit(draft => {
        if (draft.grants.some(item => item.schoolId === schoolId && item.userId === userId)) return false;
        draft.grants.push({
          id: 'grant_' + randomUUID(),
          schoolId,
          userId,
          grantedBy,
          createdAt: createdAt || new Date().toISOString()
        });
        return true;
      });
    },
    async listStaffGrants(schoolId) {
      return state.grants.filter(item => item.schoolId === schoolId).map(clone);
    },

    async appendAudit(entry) {
      return commit(draft => {
        draft.audit.push(clone(entry));
        return clone(entry);
      });
    },
    async listAudit(schoolId) {
      return state.audit.filter(item => item.schoolId === schoolId).map(clone);
    }
  };
}
