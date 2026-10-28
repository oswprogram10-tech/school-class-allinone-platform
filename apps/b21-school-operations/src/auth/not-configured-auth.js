import { AppError } from '../errors.js';

const message = 'ThinkGrow SSO와 B21 운영 인증이 아직 연결되지 않았습니다. 운영 로그인 설정이 필요합니다.';

/**
 * 운영 인증 자리. ThinkGrow SSO 어댑터가 준비되면 이 모듈을 대체하되,
 * 아래 계약을 지켜야 한다.
 *
 *   resolve(req) -> { userId, name, role, schoolIds, activeSchoolId, schools }
 *
 * - 사용자·역할·학교는 서명된 세션을 서버에서 검증해 결정한다.
 * - URL 파라미터, 요청 본문, 화면 입력의 user_id/role/school_id를 신뢰하지 않는다.
 * - 세션은 짧은 만료, 대상 앱 제한, 재사용 방지를 갖춘다.
 * - 검증에 실패하면 null(미로그인) 또는 503(설정 미완료)으로 닫는다.
 */
export function createNotConfiguredAuth() {
  return {
    mode: 'not_configured',
    accounts: [],
    async resolve() {
      throw new AppError(503, 'AUTH_NOT_CONFIGURED', message);
    },
    async login() {
      throw new AppError(503, 'AUTH_NOT_CONFIGURED', message);
    },
    async switchSchool() {
      throw new AppError(503, 'AUTH_NOT_CONFIGURED', message);
    },
    async logout() {
      throw new AppError(503, 'AUTH_NOT_CONFIGURED', message);
    }
  };
}
