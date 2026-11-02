import { AppError } from '../errors.js';

const STORAGE_METHODS = [
  'createSession', 'getSession', 'updateSession', 'deleteSession',
  'listSchedules', 'getSchedule', 'insertSchedule', 'replaceSchedule', 'deleteSchedule',
  'listMeals', 'getMeal', 'findMealSlot', 'insertMeal', 'replaceMeal', 'deleteMeal',
  'getNeisSchool', 'setNeisSchool',
  'hasStaffGrant', 'addStaffGrant', 'listStaffGrants',
  'appendAudit', 'listAudit'
];

/**
 * 운영 저장소 자리. 실제 데이터베이스와 연결 설정이 마련되기 전에는 모든
 * 호출이 503 STORAGE_NOT_CONFIGURED로 실패한다. 메모리나 파일 저장으로
 * 대체하지 않는다.
 */
export function createUnconfiguredStore() {
  const store = { mode: 'not_configured' };
  for (const name of STORAGE_METHODS) {
    store[name] = async () => {
      throw new AppError(503, 'STORAGE_NOT_CONFIGURED',
        '운영 저장소가 아직 연결되지 않았습니다. B21 운영 데이터베이스 설정이 필요합니다.');
    };
  }
  return store;
}
