// Shared course and scoring rules. The server owns the official player state.
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.EduRules = factory();
})(globalThis, function () {
  const SPEED = { SLOW: 9, NORMAL: 12, FAST: 15 };
  const COUNTDOWN_MS = 2650;
  function createCourse(map, random = Math.random) {
    const base = SPEED[map.rules.speed] || 12;
    const gap = map.rules.timeLimit * base * 1.4 + 38;
    const gateDist = map.questions.map((_, i) => 65 + i * gap);
    const finishDist = gateDist[gateDist.length - 1] + 50;
    const objects = [];
    const add = x => objects.push({ id: 'track-' + objects.length, ...x });
    for (let d = 28; d < finishDist - 25;) {
      const at = d;
      d += 12 + random() * 10;
      if (gateDist.some(g => at > g - 32 && at < g + 16)) continue;
      const lane = Math.floor(random() * 3) - 1;
      const roll = random();
      if (roll < 0.15) add({ type: 'item', d: at, lane, itemType: ['SHIELD', 'MAGNET', 'HINT', 'BOOST'][Math.floor(random() * 4)] });
      else if (roll < 0.60) {
        const low = random() < 0.52;
        add({ type: 'obstacle', d: at, lane, subType: low ? (random() < 0.5 ? 'log' : 'stones') : 'arch' });
      } else for (let i = 0; i < 4; i++) add({ type: 'coin', d: at + i * 2.2, lane });
    }
    return { base, gateDist, finishDist, objects };
  }
  function createProgress(rules) {
    return { qIndex: 0, lives: rules.maxLives, score: 0, combo: 0, answers: [], coinCount: 0,
      shield: false, hintActive: false, boostUntil: 0, magnetUntil: 0, invUntil: 0,
      timeMs: 0, distance: 0, consumed: new Set(), finished: false, eliminated: false, endReason: null };
  }
  function snapshot(p) {
    return { qIndex: p.qIndex, lives: p.lives, score: p.score, combo: p.combo, answers: p.answers,
      coinCount: p.coinCount, shield: p.shield, hintActive: p.hintActive, timeMs: p.timeMs, distance: p.distance,
      boostTimer: Math.max(0, p.boostUntil - p.timeMs) / 1000,
      magnetTimer: Math.max(0, p.magnetUntil - p.timeMs) / 1000,
      inv: Math.max(0, p.invUntil - p.timeMs) / 1000,
      finished: p.finished, eliminated: p.eliminated, endReason: p.endReason,
      consumed: [...p.consumed] };
  }
  function movementError(course, p, event, now) {
    const { timeMs, distance } = event;
    if (!Number.isFinite(timeMs) || !Number.isFinite(distance) || timeMs < p.timeMs || distance < p.distance || distance > course.finishDist + 2) return '진행 정보가 올바르지 않습니다.';
    if (!p.startedAt || timeMs > Math.max(0, now - p.startedAt) + 1500) return '진행 시간이 올바르지 않습니다.';
    if (distance > course.base * 1.4 * 1.55 * timeMs / 1000 + 2) return '이동 거리가 올바르지 않습니다.';
    if (distance - p.distance > course.base * 1.4 * 1.55 * (timeMs - p.timeMs) / 1000 + 2) return '이동 거리가 올바르지 않습니다.';
    return null;
  }
  function applyEvent(map, course, p, kind, event, now = Date.now()) {
    if (p.finished || p.eliminated || p.endReason) return '이미 종료된 플레이입니다.';
    const error = movementError(course, p, event, now);
    if (error) return error;
    if (kind === 'gate') {
      if (!Number.isInteger(event.qIndex) || event.qIndex !== p.qIndex || event.qIndex >= map.questions.length || !['O', 'X'].includes(event.choice)) return '문항 순서 또는 답이 올바르지 않습니다.';
      if (Math.abs(event.distance - course.gateDist[p.qIndex]) > 2) return '게이트 위치가 올바르지 않습니다.';
      const isCorrect = event.choice === map.questions[p.qIndex].correctAnswer;
      p.answers.push({ choice: event.choice, isCorrect, timeMs: event.timeMs });
      p.qIndex++;
      p.hintActive = false;
      if (isCorrect) {
        p.combo++;
        p.score += 100 + Math.min(p.combo, 5) * 20;
      } else if (p.shield) p.shield = false;
      else {
        p.combo = 0;
        p.invUntil = event.timeMs + 2000;
        if (map.rules.maxLives > 0) p.lives--;
      }
    } else if (kind === 'interaction') {
      const object = course.objects.find(x => x.id === event.objectId);
      if (!object || p.consumed.has(object.id)) return '이미 처리되었거나 존재하지 않는 오브젝트입니다.';
      const radius = object.type === 'coin' && p.magnetUntil > event.timeMs ? 17 : 2;
      if (Math.abs(object.d - event.distance) > radius) return '오브젝트 위치가 올바르지 않습니다.';
      if (object.type === 'obstacle') {
        if (p.boostUntil > event.timeMs) p.score += 25;
        else {
          if (p.invUntil > event.timeMs) return '무적 상태의 충돌입니다.';
          if (p.shield) p.shield = false;
          else {
            if (map.rules.maxLives > 0) p.lives--;
            p.invUntil = event.timeMs + 1300;
          }
        }
      } else if (object.type === 'coin') {
        p.coinCount++;
        p.score += 10;
        if (p.coinCount % 15 === 0 && map.rules.maxLives > 0) p.lives++;
      } else if (object.itemType === 'SHIELD') p.shield = true;
      else if (object.itemType === 'HINT') p.hintActive = true;
      else if (object.itemType === 'MAGNET') p.magnetUntil = event.timeMs + 8000;
      else if (object.itemType === 'BOOST') {
        p.boostUntil = event.timeMs + 5000;
        p.invUntil = Math.max(p.invUntil, p.boostUntil + 500);
      }
      p.consumed.add(object.id);
    } else if (kind === 'finish') {
      if (p.qIndex !== map.questions.length || event.distance < course.finishDist) return '아직 결승선을 통과하지 않았습니다.';
      p.finished = true;
      p.endReason = 'completed';
    } else return '알 수 없는 이벤트입니다.';
    p.timeMs = event.timeMs;
    p.distance = event.distance;
    if (map.rules.maxLives > 0 && p.lives <= 0) {
      p.eliminated = true;
      p.endReason = 'eliminated';
    }
    return null;
  }
  return { COUNTDOWN_MS, createCourse, createProgress, snapshot, applyEvent };
});
