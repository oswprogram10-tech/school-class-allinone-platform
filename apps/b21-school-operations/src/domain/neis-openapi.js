import { AppError } from '../errors.js';
import { isIsoDate } from '../validation.js';

const BASE_URL = 'https://open.neis.go.kr/hub/';
const CACHE_TTL_MS = 5 * 60 * 1000;
const CACHE_LIMIT = 100;
const RESPONSE_LIMIT_BYTES = 2 * 1024 * 1024;
const MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/;

function fail(status, code, message) {
  throw new AppError(status, code, message);
}

function resultCode(payload, dataset) {
  return payload?.RESULT?.CODE
    || payload?.[dataset]?.flatMap(item => Array.isArray(item?.head) ? item.head : []).find(item => item?.RESULT)?.RESULT?.CODE
    || '';
}

function rowsFrom(payload, dataset) {
  const code = resultCode(payload, dataset);
  if (code === 'INFO-200') return [];
  if (code && code !== 'INFO-000' && code !== 'INFO-100') {
    if (code === 'ERROR-290') fail(503, 'NEIS_KEY_INVALID', '나이스 인증키를 확인해 주세요.');
    if (code === 'ERROR-337') fail(429, 'NEIS_DAILY_LIMIT', '나이스 공개자료의 오늘 이용 한도에 도달했습니다.');
    fail(502, 'NEIS_UPSTREAM_ERROR', '나이스 공개자료 요청을 처리하지 못했습니다.');
  }

  const data = payload?.[dataset];
  if (!Array.isArray(data)) fail(502, 'NEIS_UPSTREAM_ERROR', '나이스 공개자료 응답 형식이 올바르지 않습니다.');
  const rows = data.find(item => Array.isArray(item?.row))?.row;
  return Array.isArray(rows) ? rows : [];
}

function normalizedText(value, max = 500) {
  return String(value ?? '').trim().slice(0, max);
}

function formatDate(date) {
  return String(date || '').replaceAll('-', '');
}

function monthRange(month) {
  if (!MONTH_RE.test(month)) fail(400, 'VALIDATION_ERROR', '월은 YYYY-MM 형식으로 입력해 주세요.');
  const [year, monthNumber] = month.split('-').map(Number);
  const lastDay = new Date(Date.UTC(year, monthNumber, 0)).getUTCDate();
  return { from: `${month}01`.replace('-', ''), to: `${month}${String(lastDay).padStart(2, '0')}`.replace('-', '') };
}

function cleanMenu(value) {
  return String(value ?? '')
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<[^>]*>/g, '')
    .trim()
    .slice(0, 5000);
}

function mapSchool(row) {
  return {
    officeCode: normalizedText(row.ATPT_OFCDC_SC_CODE, 12),
    officeName: normalizedText(row.ATPT_OFCDC_SC_NM, 80),
    schoolCode: normalizedText(row.SD_SCHUL_CODE, 16),
    name: normalizedText(row.SCHUL_NM, 120),
    schoolKind: normalizedText(row.SCHUL_KND_SC_NM, 60),
    location: normalizedText(row.LCTN_SC_NM, 60),
    address: [row.ORG_RDNMA, row.ORG_RDNDA].map(value => normalizedText(value, 250)).filter(Boolean).join(' '),
    phone: normalizedText(row.ORG_TELNO, 40),
    homepage: normalizedText(row.HMPG_ADRES, 300),
    coeducation: normalizedText(row.COEDU_SC_NM, 40),
    foundation: normalizedText(row.FOND_SC_NM, 40),
    openingDate: normalizedText(row.FOND_YMD, 12),
    anniversary: normalizedText(row.FOAS_MEMRD, 12),
    sourceUpdatedAt: normalizedText(row.LOAD_DTM, 40)
  };
}

function schoolDataset(kind) {
  const normalized = String(kind || '');
  if (normalized.includes('초등')) return 'elsTimetable';
  if (normalized.includes('중학')) return 'misTimetable';
  if (normalized.includes('고등')) return 'hisTimetable';
  if (normalized.includes('특수')) return 'spsTimetable';
  fail(422, 'NEIS_TIMETABLE_UNSUPPORTED', '이 학교 유형의 나이스 시간표 조회는 아직 지원하지 않습니다.');
}

function requiredCode(value, name, pattern) {
  const text = String(value || '').trim();
  if (!pattern.test(text)) fail(400, 'VALIDATION_ERROR', `${name} 값이 올바르지 않습니다.`);
  return text;
}

export function createNeisOpenApi({ apiKey = '', store, fetchImpl = globalThis.fetch, now = () => new Date() }) {
  const secret = String(apiKey || '').trim();
  const cache = new Map();

  async function requestRows(dataset, params = {}, { pSize = 100 } = {}) {
    if (!secret) fail(503, 'NEIS_NOT_CONFIGURED', '나이스 공개자료 연결 설정이 아직 완료되지 않았습니다. 운영자가 서버에 인증키를 설정해야 합니다.');

    const query = new URLSearchParams({ KEY: secret, Type: 'json', pIndex: '1', pSize: String(pSize) });
    for (const [name, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && String(value) !== '') query.set(name, String(value));
    }
    const cacheKey = `${dataset}?${[...query.entries()].filter(([key]) => key !== 'KEY').sort(([a], [b]) => a.localeCompare(b)).map(([key, value]) => `${key}=${value}`).join('&')}`;
    const cached = cache.get(cacheKey);
    if (cached && cached.expiresAt > now().getTime()) return cached.rows.map(row => ({ ...row }));
    if (cached) cache.delete(cacheKey);

    let response;
    let payload;
    try {
      response = await fetchImpl(`${BASE_URL}${dataset}?${query.toString()}`, {
        method: 'GET',
        headers: { Accept: 'application/json' },
        signal: AbortSignal.timeout(8000)
      });
      const length = Number(response.headers?.get?.('content-length') || 0);
      if (length > RESPONSE_LIMIT_BYTES) fail(502, 'NEIS_RESPONSE_TOO_LARGE', '나이스 응답이 허용 크기를 초과했습니다.');
      const text = await response.text();
      if (Buffer.byteLength(text, 'utf8') > RESPONSE_LIMIT_BYTES) fail(502, 'NEIS_RESPONSE_TOO_LARGE', '나이스 응답이 허용 크기를 초과했습니다.');
      try { payload = JSON.parse(text); } catch { fail(502, 'NEIS_UPSTREAM_ERROR', '나이스 공개자료 응답을 읽지 못했습니다.'); }
    } catch (error) {
      if (error instanceof AppError) throw error;
      if (error?.name === 'TimeoutError' || error?.name === 'AbortError') {
        fail(504, 'NEIS_TIMEOUT', '나이스 응답이 지연되고 있습니다. 잠시 후 다시 시도해 주세요.');
      }
      fail(502, 'NEIS_UNAVAILABLE', '나이스 공개자료에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.');
    }

    if (!response?.ok) fail(502, 'NEIS_UPSTREAM_ERROR', '나이스 공개자료 서버가 요청을 처리하지 못했습니다.');
    const rows = rowsFrom(payload, dataset);
    if (cache.size >= CACHE_LIMIT) cache.delete(cache.keys().next().value);
    cache.set(cacheKey, { rows: rows.map(row => ({ ...row })), expiresAt: now().getTime() + CACHE_TTL_MS });
    return rows;
  }

  async function getLinkedSchool(schoolId) {
    return store.getNeisSchool(schoolId);
  }

  async function requireLinkedSchool(schoolId) {
    const linked = await getLinkedSchool(schoolId);
    if (!linked) fail(409, 'NEIS_SCHOOL_NOT_LINKED', '학교 관리자가 나이스 학교를 먼저 연결해 주세요.');
    return linked;
  }

  async function findSchoolByCodes(officeCode, schoolCode) {
    const rows = await requestRows('schoolInfo', {
      ATPT_OFCDC_SC_CODE: officeCode,
      SD_SCHUL_CODE: schoolCode
    }, { pSize: 10 });
    const exact = rows.find(row => String(row.ATPT_OFCDC_SC_CODE) === officeCode
      && String(row.SD_SCHUL_CODE) === schoolCode);
    return exact ? mapSchool(exact) : null;
  }

  return {
    async searchSchools({ query }) {
      const text = String(query || '').trim();
      if (text.length < 2 || text.length > 60) fail(400, 'VALIDATION_ERROR', '학교명은 2~60자로 입력해 주세요.');
      const rows = await requestRows('schoolInfo', { SCHUL_NM: text }, { pSize: 20 });
      return rows.slice(0, 20).map(mapSchool);
    },

    async getLinkedSchool({ schoolId }) {
      return getLinkedSchool(schoolId);
    },

    async linkSchool({ schoolId, officeCode, schoolCode }) {
      const office = requiredCode(officeCode, '교육청 코드', /^[A-Z0-9]{2,12}$/);
      const school = requiredCode(schoolCode, '학교 코드', /^\d{4,16}$/);
      const official = await findSchoolByCodes(office, school);
      if (!official) fail(404, 'NEIS_SCHOOL_NOT_FOUND', '나이스에서 해당 학교를 찾지 못했습니다. 검색 결과를 다시 선택해 주세요.');
      const record = {
        schoolId,
        officeCode: office,
        schoolCode: school,
        schoolKind: official.schoolKind,
        linkedAt: now().toISOString(),
      };
      await store.setNeisSchool(schoolId, record);
      return { ...official, schoolId, officeCode: office, schoolCode: school, linkedAt: record.linkedAt };
    },

    async getSchoolInfo({ schoolId }) {
      const linked = await requireLinkedSchool(schoolId);
      const official = await findSchoolByCodes(linked.officeCode, linked.schoolCode);
      if (!official) fail(404, 'NEIS_SCHOOL_NOT_FOUND', '연결된 학교가 나이스에서 조회되지 않습니다. 학교 연결을 다시 확인해 주세요.');
      return { ...official, checkedAt: now().toISOString() };
    },

    async getCalendar({ schoolId, month }) {
      const linked = await requireLinkedSchool(schoolId);
      const range = monthRange(month);
      const rows = await requestRows('SchoolSchedule', {
        ATPT_OFCDC_SC_CODE: linked.officeCode,
        SD_SCHUL_CODE: linked.schoolCode,
        AA_FROM_YMD: range.from,
        AA_TO_YMD: range.to
      });
      return rows.map(row => ({
        date: normalizedText(row.AA_YMD, 8),
        name: normalizedText(row.EVENT_NM, 180),
        content: normalizedText(row.EVENT_CNTNT, 1000),
        instructionDay: normalizedText(row.SBTR_DD_SC_NM, 80),
        grades: [
          ['1', row.ONE_GRADE_EVENT_YN], ['2', row.TW_GRADE_EVENT_YN],
          ['3', row.THREE_GRADE_EVENT_YN], ['4', row.FR_GRADE_EVENT_YN],
          ['5', row.FIV_GRADE_EVENT_YN], ['6', row.SIX_GRADE_EVENT_YN]
        ].filter(([, value]) => String(value || '').toUpperCase() === 'Y').map(([grade]) => grade),
        sourceUpdatedAt: normalizedText(row.LOAD_DTM, 40)
      })).filter(item => /^\d{8}$/.test(item.date));
    },

    async getMeals({ schoolId, date }) {
      const linked = await requireLinkedSchool(schoolId);
      if (!isIsoDate(String(date || ''))) {
        fail(400, 'VALIDATION_ERROR', '날짜는 YYYY-MM-DD 형식으로 입력해 주세요.');
      }
      const rows = await requestRows('mealServiceDietInfo', {
        ATPT_OFCDC_SC_CODE: linked.officeCode,
        SD_SCHUL_CODE: linked.schoolCode,
        MLSV_YMD: formatDate(date)
      });
      return rows.map(row => ({
        date: normalizedText(row.MLSV_YMD, 8),
        mealCode: normalizedText(row.MMEAL_SC_CODE, 4),
        mealName: normalizedText(row.MMEAL_SC_NM, 30),
        menu: cleanMenu(row.DDISH_NM),
        sourceUpdatedAt: normalizedText(row.LOAD_DTM, 40)
      }));
    },

    async getTimetable({ schoolId, date, grade, className }) {
      const linked = await requireLinkedSchool(schoolId);
      if (!isIsoDate(String(date || ''))) {
        fail(400, 'VALIDATION_ERROR', '날짜는 YYYY-MM-DD 형식으로 입력해 주세요.');
      }
      const gradeValue = requiredCode(grade, '학년', /^(?:[1-9]|1[0-2])$/);
      const classValue = requiredCode(className, '반', /^[0-9A-Za-z가-힣 -]{1,20}$/);
      // Older school mappings may not yet have the school kind. Resolve it from
      // NEIS on demand so those mappings continue to support timetable lookups.
      const official = linked.schoolKind ? null : await findSchoolByCodes(linked.officeCode, linked.schoolCode);
      if (!linked.schoolKind && !official) {
        fail(404, 'NEIS_SCHOOL_NOT_FOUND', '연결된 학교가 나이스에서 조회되지 않습니다. 학교 연결을 다시 확인해 주세요.');
      }
      const dataset = schoolDataset(linked.schoolKind || official.schoolKind);
      const rows = await requestRows(dataset, {
        ATPT_OFCDC_SC_CODE: linked.officeCode,
        SD_SCHUL_CODE: linked.schoolCode,
        ALL_TI_YMD: formatDate(date),
        GRADE: gradeValue,
        CLASS_NM: classValue
      });
      return rows.map(row => ({
        date: normalizedText(row.ALL_TI_YMD, 8),
        grade: normalizedText(row.GRADE, 4),
        className: normalizedText(row.CLASS_NM, 20),
        period: normalizedText(row.PERIO, 4),
        subject: normalizedText(row.ITRT_CNTNT, 120),
        classroom: normalizedText(row.CLRM_NM, 60),
        sourceUpdatedAt: normalizedText(row.LOAD_DTM, 40)
      })).sort((a, b) => Number(a.period) - Number(b.period));
    }
  };
}
