/**
 * B22 Transition Support App - Authentication Interface & Providers
 *
 * This module defines the B22 independent authentication contract:
 * 1. AuthProviderInterface: Base contract that all auth providers must satisfy.
 * 2. UnconfiguredAuthProvider: Safe fail-closed provider for unconfigured or production environments.
 * 3. MockDevelopmentAuthProvider: Local development and test provider using unpredictable random tokens.
 * 4. FutureOIDCAuthProvider: Legacy fail-closed placeholder retained for compatibility.
 *    Production OIDC uses src/auth/thinkgrow-oidc.js when explicitly configured.
 *
 * Security Requirements:
 * - URL token parameters ('mock_token') are strictly rejected.
 * - Only 'Authorization: Bearer <token>' headers are accepted.
 * - Mock tokens are cryptographically unpredictable (crypto.randomBytes) with TTL expiration.
 * - Client-supplied grade, role, or eligibility claims are strictly rejected.
 */

const crypto = require('node:crypto');

class AuthProviderInterface {
  /**
   * Extract and authenticate the user from incoming request context.
   * @param {object} req - HTTP request object or header map
   * @returns {Promise<{ id: string, name: string, role: 'student'|'staff'|'school_liaison', school_id?: string|null }>}
   */
  async authenticateUser(req) {
    throw new Error('authenticateUser() must be implemented by subclass');
  }

  /**
   * Create an authentication session / token for a verified user (for local dev / login).
   * @param {object} user - User entity
   * @returns {Promise<string>} Token string
   */
  async createSession(user) {
    throw new Error('createSession() must be implemented by subclass');
  }

  /**
   * Revoke an active session.
   * @param {string} token
   * @returns {Promise<boolean>}
   */
  async revokeSession(token) {
    throw new Error('revokeSession() must be implemented by subclass');
  }
}

/**
 * UnconfiguredAuthProvider
 * Fail-closed default provider when operating in unconfigured production mode.
 */
class UnconfiguredAuthProvider extends AuthProviderInterface {
  async authenticateUser(req) {
    throw new Error('AUTH_UNCONFIGURED: 운영 인증 체계(OIDC/SSO)가 아직 구성되지 않았습니다.');
  }

  async createSession(user) {
    throw new Error('AUTH_UNCONFIGURED: 세션 생성 기능이 비활성화되어 있습니다.');
  }

  async revokeSession(token) {
    throw new Error('AUTH_UNCONFIGURED: 세션 폐기 기능이 비활성화되어 있습니다.');
  }
}

/**
 * MockDevelopmentAuthProvider
 * Implements synthetic authentication for local development, demo, and automated tests.
 * Only activated in development environment with explicit flag.
 */
class MockDevelopmentAuthProvider extends AuthProviderInterface {
  constructor(options = {}) {
    super();
    this.sessionTtlMs = options.sessionTtlMs || 2 * 60 * 60 * 1000; // 2 hours default TTL

    // Synthetic test users clearly marked as mock data
    this.users = new Map([
      ['student_01', { id: 'student_01', name: '[모의] 김민준', role: 'student', school_id: 'elem_school_01' }],
      ['student_02', { id: 'student_02', name: '[모의] 이서연', role: 'student', school_id: 'elem_school_01' }],
      ['student_03', { id: 'student_03', name: '[모의] 박도윤', role: 'student', school_id: 'elem_school_02' }],
      ['staff_01', { id: 'staff_01', name: '[모의] 강선생', role: 'staff', school_id: 'elem_school_01' }],
      ['staff_02', { id: 'staff_02', name: '[모의] 윤선생', role: 'staff', school_id: 'mid_school_01' }],
      ['liaison_mid01', { id: 'liaison_mid01', name: '[모의] 정담당', role: 'school_liaison', school_id: 'mid_school_01' }],
      ['liaison_mid02', { id: 'liaison_mid02', name: '[모의] 최담당', role: 'school_liaison', school_id: 'mid_school_02' }],
      ...Object.entries(options.initialUsers || {}),
    ]);

    // Active sessions: token -> { userId, expiresAt }
    // Note: NO static pre-populated tokens are created. Sessions must be issued via createSession().
    this.sessions = new Map();
  }

  async authenticateUser(req) {
    const authHeader = (req.headers && (req.headers['authorization'] || req.headers['Authorization'])) || '';
    if (!authHeader.startsWith('Bearer ')) {
      // Security: URL query tokens are strictly prohibited.
      return null;
    }

    const token = authHeader.slice(7).trim();
    if (!token || !this.sessions.has(token)) {
      return null;
    }

    const session = this.sessions.get(token);
    // Enforce TTL expiration
    if (Date.now() > session.expiresAt) {
      this.sessions.delete(token);
      return null;
    }

    const user = this.users.get(session.userId);
    if (!user) return null;

    // Return sanitized auth identity (never allowing client grade injection)
    return {
      id: user.id,
      name: user.name,
      role: user.role,
      school_id: user.school_id || null,
    };
  }

  async createSession(user) {
    if (!user || !user.id) throw new Error('VALIDATION_ERROR: 유효한 사용자 객체가 필요합니다.');
    if (!this.users.has(user.id)) {
      this.users.set(user.id, {
        id: user.id,
        name: user.name || user.id,
        role: user.role || 'student',
        school_id: user.school_id || null,
      });
    }

    // Generate cryptographically unpredictable random token
    const token = `b22dev_${crypto.randomBytes(32).toString('hex')}`;
    const now = Date.now();
    this.sessions.set(token, {
      userId: user.id,
      createdAt: now,
      expiresAt: now + this.sessionTtlMs,
    });
    return token;
  }

  async revokeSession(token) {
    return this.sessions.delete(token);
  }

  getSyntheticUsers() {
    return Array.from(this.users.values()).map(u => ({ ...u }));
  }
}

/**
 * FutureOIDCAuthProvider
 * Legacy fail-closed placeholder. Production runtime selects the implemented
 * ThinkGrow OIDC provider instead when B22_AUTH_MODE=thinkgrow_oidc is configured.
 */
class FutureOIDCAuthProvider extends AuthProviderInterface {
  constructor(config = {}) {
    super();
    this.clientId = config.clientId || null;
    this.issuerUrl = config.issuerUrl || null;
    this.audience = 'b22-transition-support';
    this.redirectUri = config.redirectUri || null;
  }

  /**
   * In production, this validates incoming Bearer JWT signed by the ThinkGrow OIDC Provider.
   * Required claims:
   * - sub: stable user ID (e.g. app_user_id)
   * - aud: 'b22-transition-support'
   * - iss: verified ThinkGrow issuer
   * - role: 'student' | 'teacher' | 'school_admin'
   * Note: 'grade' or 'transition_stage' is NOT accepted from OIDC token.
   */
  async authenticateUser(req) {
    throw new Error(
      'FutureOIDCAuthProvider: This legacy placeholder is not the production OIDC provider. ' +
      'Refer to docs/app-integration-contract.md §4.2 for required conditions.'
    );
  }

  async createSession(user) {
    throw new Error('FutureOIDCAuthProvider: Direct session creation without IdP token exchange is disallowed.');
  }

  async revokeSession(token) {
    throw new Error('FutureOIDCAuthProvider: Not implemented.');
  }
}

module.exports = {
  AuthProviderInterface,
  UnconfiguredAuthProvider,
  MockDevelopmentAuthProvider,
  FutureOIDCAuthProvider,
};
