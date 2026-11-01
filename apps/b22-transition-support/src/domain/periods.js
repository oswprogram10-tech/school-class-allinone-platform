/**
 * Transition Periods & School Assignment States
 *
 * Scoped strictly to:
 * - Elementary 6th Grade Term 2 (초6 2학기: 중학교 준비)
 * - School Assignment Pre/Post (학교 배정 전·후)
 * - Middle School 1st Grade Term 1 (중1 1학기: 입학 후 적응)
 *
 * High-school and university career exploration is strictly out of scope.
 */

const PERIODS = {
  ELEM_6_TERM_2: 'ELEM_6_TERM_2',
  MID_1_TERM_1: 'MID_1_TERM_1',
};

const ASSIGNMENT_STATUS = {
  PRE_ASSIGNMENT: 'PRE_ASSIGNMENT',   // 학교 배정 전 (공통 안내만 열람 가능)
  POST_ASSIGNMENT: 'POST_ASSIGNMENT', // 학교 배정 후 (검증된 배정 중학교 안내 열람 가능)
};

const PERIOD_LABELS = {
  [PERIODS.ELEM_6_TERM_2]: '초등학교 6학년 2학기 (중학교 준비)',
  [PERIODS.MID_1_TERM_1]: '중학교 1학년 1학기 (입학 후 적응)',
};

function isValidPeriod(period) {
  return period === PERIODS.ELEM_6_TERM_2 || period === PERIODS.MID_1_TERM_1;
}

function isValidAssignmentStatus(status) {
  return status === ASSIGNMENT_STATUS.PRE_ASSIGNMENT || status === ASSIGNMENT_STATUS.POST_ASSIGNMENT;
}

module.exports = {
  PERIODS,
  ASSIGNMENT_STATUS,
  PERIOD_LABELS,
  isValidPeriod,
  isValidAssignmentStatus,
};
