/**
 * Role & Permission Enforcement for B22 Transition Support
 */

const ROLES = {
  STUDENT: 'student',
  STAFF: 'staff',
  SCHOOL_LIAISON: 'school_liaison',
};

/**
 * Validates whether the role is one of the supported B22 roles.
 * Guardians ('guardian') and unsupported roles are rejected.
 */
function isValidRole(role) {
  return role === ROLES.STUDENT || role === ROLES.STAFF || role === ROLES.SCHOOL_LIAISON;
}

/**
 * Check if the user is staff or school liaison.
 */
function isStaffOrLiaison(user) {
  if (!user || !user.role) return false;
  return user.role === ROLES.STAFF || user.role === ROLES.SCHOOL_LIAISON;
}

/**
 * Check if user is authorized as liaison for a specific school.
 */
function isDesignatedLiaisonForSchool(user, schoolId) {
  if (!user || !schoolId) return false;
  return user.role === ROLES.SCHOOL_LIAISON && user.school_id === schoolId;
}

/**
 * Guard against client-injected grade / stage tampering.
 * Checks request payload and strips any unauthorized grade or role claims.
 */
function sanitizeClientPayload(payload) {
  if (!payload || typeof payload !== 'object') return {};
  const sanitized = { ...payload };
  delete sanitized.role;
  delete sanitized.grade;
  delete sanitized.stage;
  delete sanitized.period;
  delete sanitized.is_admin;
  delete sanitized.verified_by;
  delete sanitized.verified_at;
  delete sanitized.published;
  return sanitized;
}

module.exports = {
  ROLES,
  isValidRole,
  isStaffOrLiaison,
  isDesignatedLiaisonForSchool,
  sanitizeClientPayload,
};
