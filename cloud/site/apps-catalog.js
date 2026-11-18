'use strict';
// Common app catalog. This is the single place where an app's public
// entry address and readiness are declared. Do not duplicate these URLs in
// other screens or scripts.
//
// Rules enforced by apps.js (and its tests):
//   * entryUrl is empty until the app is actually deployed.
//   * status "available" is shown only when entryUrl is an absolute HTTPS URL
//     without embedded credentials. Anything else falls back to "준비 중".
//   * A "paused" app never renders a link, even if an old URL is still set.
//   * eligibleRoles only lists roles that this session actually proves.
//     It is a display filter, never an authorization decision.
//
// When an app is deployed, change only its status/entryUrl here, keep the
// stable id, and update docs/app-integration-contract.md.
window.THINK_GROW_APP_CATALOG = Object.freeze({
  version: 1,
  updated: '2026-10-29',
  apps: Object.freeze([
    Object.freeze({
      id: 'b21-school-operations',
      code: 'B21',
      name: '학교 운영',
      summary: '학교 일정을 관리하고 날짜별 급식 정보를 확인하는 앱입니다.',
      detail: '학교 관리자 로그인으로 학교 일정과 급식 정보를 관리합니다.',
      audience: '학교 관리자',
      audienceRoles: Object.freeze(['school_admin']),
      eligibleRoles: Object.freeze(['school_admin']),
      eligibilityNote: '학교 관리자 계정에만 표시합니다.',
      status: 'available',
      entryUrl: 'https://b21-school-operations-hsadavgjkq-uc.a.run.app',
      period: '',
      dataBoundary: '이 앱은 따로 운영됩니다. 생각쑥쑥의 학급·평가 자료를 자동으로 넘기지 않습니다.'
    }),
    Object.freeze({
      id: 'b22-transition-support',
      code: 'B22',
      name: '초6 진학 준비',
      summary: '초6 2학기부터 중학교 1학기까지, 진학 준비와 적응을 돕는 앱입니다.',
      detail: '선생님은 학급을 연결하고, 학생은 자기 계정으로 준비 활동에 참여합니다.',
      audience: '초6 학생과 담당 선생님',
      audienceRoles: Object.freeze(['student', 'teacher']),
      eligibleRoles: Object.freeze(['student', 'teacher']),
      eligibilityNote: '선생님이 학급 정보를 확인하고 학생을 그룹에 배정해야 활동할 수 있습니다.',
      status: 'available',
      entryUrl: 'https://b22-transition-support-hsadavgjkq-uc.a.run.app',
      period: '초등학교 6학년 2학기 ~ 중학교 1학년 1학기',
      dataBoundary: '이 앱은 따로 운영됩니다. 생각쑥쑥의 학급·평가 자료를 자동으로 넘기지 않습니다.'
    })
  ])
});
