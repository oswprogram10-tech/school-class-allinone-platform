const fail = (code, message) => Object.assign(new Error(message), {code, statusCode: /FORBIDDEN|DENIED/.test(code) ? 403 : 409});

function sourceClasses(user, now = Date.now()) {
  if (user?.role !== 'staff') throw fail('ROSTER_FORBIDDEN', '담당 교사만 학급을 연결할 수 있습니다.');
  const snapshot = user.roster_snapshot;
  if (!snapshot || !Number.isFinite(Date.parse(snapshot.expires_at)) || Date.parse(snapshot.expires_at) <= now) {
    throw fail('ROSTER_REFRESH_REQUIRED', '최신 학급 정보를 확인하려면 ThinkGrow로 다시 연결해 주세요.');
  }
  return snapshot.classes.filter(room => room.school_id === user.school_id);
}

function sourceClass(user, id) {
  const room = sourceClasses(user).find(item => item.id === id);
  if (!room) throw fail('ROSTER_CLASS_DENIED', '학년을 확인한 본인 학급을 선택해 주세요.');
  return room;
}

async function fetchSourceRoster(issuer, token, subject, fetcher = fetch) {
  if (!token) throw fail('ROSTER_UNAVAILABLE', '학급 연결에 필요한 로그인을 다시 진행해 주세요.');
  const response = await fetcher(issuer.replace(/\/$/, '') + '/b22-roster', {
    headers: {Authorization: 'Bearer ' + token}, redirect: 'error', signal: AbortSignal.timeout(15000)
  });
  if (!response.ok) throw fail('ROSTER_UNAVAILABLE', 'ThinkGrow 학급 정보를 확인하지 못했습니다. 다시 연결해 주세요.');
  const result = await response.json();
  if (result.sub !== subject || !Array.isArray(result.classes) || result.classes.length > 20) {
    throw fail('ROSTER_UNAVAILABLE', '학급 연결 응답을 확인하지 못했습니다.');
  }
  for (const room of result.classes) {
    if (!room.id || !room.school_id || !Array.isArray(room.students) || room.students.length > 100
        || !['ELEM_6_TERM_2', 'MID_1_TERM_1'].includes(room.period)
        || !room.academic_revision || !Number.isInteger(room.academic_year)
        || room.students.some(student => typeof student.id !== 'string' || !student.id || typeof student.name !== 'string')) {
      throw fail('ROSTER_UNAVAILABLE', '학급 연결 응답을 확인하지 못했습니다.');
    }
  }
  return result.classes;
}
module.exports = {sourceClasses, sourceClass, fetchSourceRoster};
