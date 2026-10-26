'use strict';
// A13 paper-card prototype — pure parsing/validation/tally helpers.
// No network calls live here or in the page that loads this file.
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.PaperCardCore = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  const MAX_FIELD = 40;
  const MAX_TOKEN = 200;
  const KINDS = new Set(['student', 'answer']);

  function clean(value) {
    return typeof value === 'string' ? value.trim() : '';
  }

  function makeStudentPayload(label) {
    const student = clean(label);
    if (!student) throw new Error('학생 카드 이름이 필요합니다.');
    if (student.length > MAX_FIELD) throw new Error('학생 카드 이름은 40자 이내로 입력해 주세요.');
    return { v: 1, kind: 'student', student };
  }

  function makeAnswerPayload(answer) {
    const value = clean(answer);
    if (!value) throw new Error('답 카드 값이 필요합니다.');
    if (value.length > MAX_FIELD) throw new Error('답 카드 값은 40자 이내로 입력해 주세요.');
    return { v: 1, kind: 'answer', answer: value };
  }

  /**
   * A13 server card: the QR contains only an opaque token minted by the server.
   * It never carries the student name or student ID.
   */
  function makeTokenPayload(token) {
    const value = clean(token);
    if (!value) throw new Error('학생 카드 토큰이 필요합니다.');
    if (value.length < 20 || value.length > MAX_TOKEN) {
      throw new Error('학생 카드 토큰 형식을 확인해 주세요.');
    }
    return { v: 2, kind: 'student', t: value };
  }

  function encodePayload(payload) {
    return JSON.stringify(payload);
  }

  function parsePayload(text) {
    const raw = clean(text);
    if (!raw) return { ok: false, error: '카드 내용이 비어 있습니다.' };
    let value;
    try {
      value = JSON.parse(raw);
    } catch (error) {
      return { ok: false, error: 'QR 내용이 이 프로토타입의 카드 형식이 아닙니다.' };
    }
    if (!value || typeof value !== 'object' || Array.isArray(value)) {
      return { ok: false, error: '카드 형식을 확인해 주세요.' };
    }
    if (value.v === 2) {
      if (value.kind !== 'student') return { ok: false, error: '알 수 없는 카드 종류입니다.' };
      const token = clean(value.t);
      if (!token || token.length < 20 || token.length > MAX_TOKEN) {
        return { ok: false, error: '학생 카드 토큰을 확인해 주세요.' };
      }
      return { ok: true, value: { v: 2, kind: 'student', token } };
    }
    if (value.v !== 1) return { ok: false, error: '지원하지 않는 카드 버전입니다.' };
    if (!KINDS.has(value.kind)) return { ok: false, error: '알 수 없는 카드 종류입니다.' };
    if (value.kind === 'student') {
      const student = clean(value.student);
      if (!student || student.length > MAX_FIELD) {
        return { ok: false, error: '학생 카드 이름을 확인해 주세요.' };
      }
      return { ok: true, value: { v: 1, kind: 'student', student } };
    }
    const answer = clean(value.answer);
    if (!answer || answer.length > MAX_FIELD) {
      return { ok: false, error: '답 카드 값을 확인해 주세요.' };
    }
    return { ok: true, value: { v: 1, kind: 'answer', answer } };
  }

  function duplicateKey(record) {
    return clean(record && record.student) + '|' + clean(record && record.answer);
  }

  /**
   * Confirmed records only. A record is {student, answer, at?}; the caller is
   * responsible for teacher confirmation before passing records here.
   */
  function tally(records) {
    const list = Array.isArray(records) ? records : [];
    const students = new Map();
    const counts = {};
    const seen = new Set();
    list.forEach(record => {
      const student = clean(record && record.student);
      const answer = clean(record && record.answer);
      if (!student || !answer) return;
      const key = duplicateKey({ student, answer });
      const duplicate = seen.has(key);
      seen.add(key);
      if (!students.has(student)) students.set(student, { student, answers: [], duplicates: 0, lastAnswer: '' });
      const row = students.get(student);
      if (duplicate) row.duplicates += 1;
      else row.answers.push(answer);
      row.lastAnswer = answer;
      counts[answer] = (counts[answer] || 0) + (duplicate ? 0 : 1);
    });
    return {
      total: list.filter(record => clean(record && record.student) && clean(record && record.answer)).length,
      students: [...students.values()].sort((a, b) => a.student.localeCompare(b.student)),
      counts
    };
  }

  function makeCardSet(count, prefix) {
    const total = Math.max(1, Math.min(60, Number(count) || 1));
    const base = clean(prefix) || 'S';
    const cards = [];
    for (let index = 1; index <= total; index += 1) {
      const label = base + String(index).padStart(2, '0');
      cards.push({ label, payload: makeStudentPayload(label) });
    }
    return cards;
  }

  return {
    MAX_FIELD,
    MAX_TOKEN,
    makeStudentPayload,
    makeAnswerPayload,
    makeTokenPayload,
    encodePayload,
    parsePayload,
    duplicateKey,
    tally,
    makeCardSet
  };
});
