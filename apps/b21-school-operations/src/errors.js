// 앱 전용 오류 형식. HTTP 상태와 안정적인 코드를 함께 전달해 화면이
// "로그인 필요", "권한 없음", "설정 미완료"를 구분할 수 있게 한다.
export class AppError extends Error {
  constructor(status, code, message, details) {
    super(message);
    this.name = 'AppError';
    this.status = status;
    this.code = code;
    this.details = details || null;
  }
}

export function assert(condition, status, code, message, details) {
  if (!condition) throw new AppError(status, code, message, details);
}
