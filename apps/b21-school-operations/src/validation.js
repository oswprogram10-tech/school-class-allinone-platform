import { AppError } from './errors.js';

export const SCHEDULE_CATEGORIES = Object.freeze([
  'academic', 'event', 'exam', 'holiday', 'other'
]);

export const MEAL_TYPES = Object.freeze(['breakfast', 'lunch', 'dinner', 'snack']);

const YEAR_MIN = 2000;
const YEAR_MAX = 2100;
const MONTH_PATTERN = /^(\d{4})-(0[1-9]|1[0-2])$/;
const DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;
const TIME_PATTERN = /^([01]\d|2[0-3]):[0-5]\d$/;

function text(value) {
  return typeof value === 'string' ? value.trim() : '';
}

function yearInRange(year) {
  return Number.isInteger(year) && year >= YEAR_MIN && year <= YEAR_MAX;
}

export function isIsoMonth(value) {
  if (typeof value !== 'string') return false;
  const match = MONTH_PATTERN.exec(value);
  return Boolean(match) && yearInRange(Number(match[1]));
}

export function isIsoDate(value) {
  if (typeof value !== 'string') return false;
  const match = DATE_PATTERN.exec(value);
  if (!match) return false;
  const [year, month, day] = match.slice(1).map(Number);
  if (!yearInRange(year)) return false;
  const at = new Date(Date.UTC(year, month - 1, day));
  return at.getUTCFullYear() === year
    && at.getUTCMonth() === month - 1
    && at.getUTCDate() === day;
}

export function isIsoTime(value) {
  return typeof value === 'string' && TIME_PATTERN.test(value);
}

function requireMonth(value, field = 'month') {
  if (!isIsoMonth(value)) {
    throw new AppError(400, 'VALIDATION_ERROR', '조회할 월을 YYYY-MM 형식으로 지정해 주세요.', {
      fields: { [field]: '연월은 YYYY-MM 형식이어야 합니다.' }
    });
  }
  return value;
}

function requireDate(value, field = 'date') {
  if (!isIsoDate(value)) {
    throw new AppError(400, 'VALIDATION_ERROR', '날짜를 YYYY-MM-DD 형식으로 지정해 주세요.', {
      fields: { [field]: '날짜는 실제 달력에 있는 YYYY-MM-DD 값이어야 합니다.' }
    });
  }
  return value;
}

export function parseMonthQuery(value) {
  return value ? requireMonth(value) : '';
}

export function parseDateQuery(value) {
  return value ? requireDate(value) : '';
}

export function validateScheduleFields(input = {}) {
  const fields = {};
  const data = {};

  const title = text(input.title);
  if (!title) fields.title = '일정 제목을 입력해 주세요.';
  else if (title.length > 80) fields.title = '일정 제목은 80자 이내로 입력해 주세요.';
  else data.title = title;

  if (isIsoDate(input.date)) data.date = input.date;
  else fields.date = '날짜를 YYYY-MM-DD 형식으로 입력해 주세요.';

  for (const key of ['startTime', 'endTime']) {
    const value = text(input[key]);
    if (value && !isIsoTime(value)) {
      fields[key] = '시간을 HH:MM 형식으로 입력해 주세요.';
    } else {
      data[key] = value;
    }
  }

  if (data.endTime && !data.startTime) {
    fields.startTime = '종료 시각이 있으면 시작 시각도 입력해 주세요.';
  }
  if (data.startTime && data.endTime && data.endTime <= data.startTime) {
    fields.endTime = '종료 시각은 시작 시각보다 늦어야 합니다.';
  }

  const category = text(input.category) || 'other';
  if (!SCHEDULE_CATEGORIES.includes(category)) {
    fields.category = '분류를 목록에서 선택해 주세요.';
  } else {
    data.category = category;
  }

  const note = text(input.note);
  if (note.length > 2000) fields.note = '안내 내용은 2000자 이내로 입력해 주세요.';
  else data.note = note;

  if (Object.keys(fields).length) {
    throw new AppError(400, 'VALIDATION_ERROR', '입력 내용을 확인해 주세요.', { fields });
  }
  return data;
}

export function validateMealFields(input = {}) {
  const fields = {};
  const data = {};

  if (isIsoDate(input.date)) data.date = input.date;
  else fields.date = '날짜를 YYYY-MM-DD 형식으로 입력해 주세요.';

  const mealType = text(input.mealType);
  if (!MEAL_TYPES.includes(mealType)) {
    fields.mealType = '급식 구분을 목록에서 선택해 주세요.';
  } else {
    data.mealType = mealType;
  }

  const menu = text(input.menu);
  if (!menu) fields.menu = '식단 내용을 입력해 주세요.';
  else if (menu.length > 2000) fields.menu = '식단 내용은 2000자 이내로 입력해 주세요.';
  else data.menu = menu;

  const note = text(input.note);
  if (note.length > 1000) fields.note = '안내는 1000자 이내로 입력해 주세요.';
  else data.note = note;

  if (Object.keys(fields).length) {
    throw new AppError(400, 'VALIDATION_ERROR', '입력 내용을 확인해 주세요.', { fields });
  }
  return data;
}

// 부분 수정 요청은 허용된 필드만 골라 기존 값과 합친 뒤 전체 검증을 한다.
export function pickScheduleInput(body) {
  const picked = {};
  for (const key of ['title', 'date', 'startTime', 'endTime', 'category', 'note']) {
    if (Object.hasOwn(body, key)) picked[key] = body[key];
  }
  return picked;
}

export function pickMealInput(body) {
  const picked = {};
  for (const key of ['date', 'mealType', 'menu', 'note']) {
    if (Object.hasOwn(body, key)) picked[key] = body[key];
  }
  return picked;
}
