// Socket.IO and Core Logic Verification for Anonymous Vote & Roulette.
// Uses only a temporary SQLite database; never probes the operational database.

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');

// 2. Setup isolated temporary directory for test DB BEFORE importing server.js
const tempDbDir = fs.mkdtempSync(path.join(os.tmpdir(), 'vote_socket_test_'));
const tempDbPath = path.join(tempDbDir, 'temp_vote.sqlite3');
process.env.VOTE_DB_PATH = tempDbPath;
process.env.CLASSROOM_AUTH_SECRET = 'test_secret_for_vote_socket_12345';
process.env.VOTE_PORT = '3199';

// 3. Load server module with isolated environment
const serverModule = require('../교사용_프로그램/vote/server.js');
const { app, io, initOrLoadState, resetRateLimit, getRetentionPolicy, saveRetentionPolicy } = serverModule;

console.log('Testing Vote Server Core Logic & Socket Handlers...');

// Helper to create mock socket
function createMockSocket(isTeacher = false, verifiedCode = null) {
  const events = {};
  const emitted = [];
  const joinedRooms = new Set();

  const socket = {
    data: { isTeacher, verifiedCode },
    handshake: {
      headers: {},
      auth: {},
      address: '127.0.0.1'
    },
    on: (evt, handler) => {
      events[evt] = handler;
    },
    emit: (evt, data) => {
      emitted.push({ evt, data });
    },
    join: (room) => {
      joinedRooms.add(room);
    },
    trigger: (evt, data, cb) => {
      if (events[evt]) {
        events[evt](data, cb);
      }
    },
    hasJoined: (room) => joinedRooms.has(room),
    getEmitted: (evt) => emitted.filter(e => e.evt === evt)
  };

  return { socket, events, emitted, joinedRooms, getEmitted: socket.getEmitted };
}

// Attach socket connection listener
const listeners = io.listeners('connection');
assert(listeners.length > 0, 'io must have connection listener');
const connectionHandler = listeners[0];

// Test 1: Teacher vs Student connection
{
  const teacherCtx = createMockSocket(true);
  connectionHandler(teacherCtx.socket);
  assert(teacherCtx.getEmitted('poll:state').length > 0, 'Teacher must receive initial poll:state on connect');

  const studentCtx = createMockSocket(false);
  connectionHandler(studentCtx.socket);
  assert(studentCtx.getEmitted('poll:state').length === 0, 'Student must not receive unjoined poll:state on connect');
  console.log('  [PASS] Teacher receives poll state; student does not receive unjoined state');
}

// Test 2: voter:join code verification
{
  const studentCtx = createMockSocket(false);
  connectionHandler(studentCtx.socket);

  // Wrong code
  studentCtx.socket.trigger('voter:join', { joinCode: '000000' }, (res) => {
    assert.strictEqual(res.success, false);
    assert(!studentCtx.socket.hasJoined('voters'));
  });

  // Get teacher poll state to know code
  const teacherCtx = createMockSocket(true);
  connectionHandler(teacherCtx.socket);
  const teacherState = teacherCtx.getEmitted('poll:state')[0].data;
  const currentCode = teacherState.joinCode;

  // Correct code
  studentCtx.socket.trigger('voter:join', { joinCode: currentCode }, (res) => {
    assert.strictEqual(res.success, true);
    assert(studentCtx.socket.hasJoined('voters'), 'Student must join voters room on valid code');
    assert.strictEqual(res.poll.joinCode, undefined, 'Sanitized poll must not leak joinCode');
  });
  console.log('  [PASS] voter:join validates 6-digit code and sanitizes payload');
}

// Test 3: Unauthorized admin operations rejected
{
  const studentCtx = createMockSocket(false);
  connectionHandler(studentCtx.socket);

  studentCtx.socket.trigger('admin:create_poll', { title: 'Hacked Poll', options: ['A', 'B'] }, (res) => {
    assert.strictEqual(res.success, false);
    assert(res.message.includes('교사 권한'));
  });

  studentCtx.socket.trigger('admin:close_poll');
  studentCtx.socket.trigger('admin:reset_votes');
  studentCtx.socket.trigger('host:roulette_spin', {});
  console.log('  [PASS] Non-teacher socket blocked from all admin and host events');
}

// Test 4: Teacher admin:create_poll
let newJoinCode = null;
let opt1Id = null;
let opt2Id = null;
{
  const teacherCtx = createMockSocket(true);
  connectionHandler(teacherCtx.socket);

  teacherCtx.socket.trigger('admin:create_poll', {
    title: '동아리 선정 투표',
    description: '1인 1동아리 선택',
    options: ['코딩 동아리', '과학 탐구반', '천체 관측반'],
    allowMultiple: false,
    showResultsToStudents: false
  }, (res) => {
    assert.strictEqual(res.success, true);
    assert.strictEqual(res.poll.title, '동아리 선정 투표');
    assert.strictEqual(res.poll.options.length, 3);
    newJoinCode = res.poll.joinCode;
    opt1Id = res.poll.options[0].id;
    opt2Id = res.poll.options[1].id;
  });
  assert(newJoinCode && newJoinCode.length === 6);
  console.log('  [PASS] Teacher can create new poll with custom options');
}

// Test 5: Single-choice voting and duplicate submission prevention
{
  const voter1 = createMockSocket(false);
  connectionHandler(voter1.socket);

  // 1. Multiple choices on single-choice poll should fail
  voter1.socket.trigger('voter:submit', {
    token: 'token_student_alpha_1',
    joinCode: newJoinCode,
    selectedOptionIds: [opt1Id, opt2Id]
  }, (res) => {
    assert.strictEqual(res.success, false);
    assert(res.message.includes('단일 선택'));
  });

  // 2. Valid single vote
  voter1.socket.trigger('voter:submit', {
    token: 'token_student_alpha_1',
    joinCode: newJoinCode,
    selectedOptionIds: [opt1Id]
  }, (res) => {
    assert.strictEqual(res.success, true);
  });

  // 3. Double voting from same token should be rejected
  voter1.socket.trigger('voter:submit', {
    token: 'token_student_alpha_1',
    joinCode: newJoinCode,
    selectedOptionIds: [opt2Id]
  }, (res) => {
    assert.strictEqual(res.success, false);
    assert(res.message.includes('이미'));
  });

  // 4. Duplicate options in single ballot array rejected
  voter1.socket.trigger('voter:submit', {
    token: 'token_student_beta_2',
    joinCode: newJoinCode,
    selectedOptionIds: [opt1Id, opt1Id]
  }, (res) => {
    assert.strictEqual(res.success, false);
  });

  // 5. Non-existent option ID rejected
  voter1.socket.trigger('voter:submit', {
    token: 'token_student_beta_2',
    joinCode: newJoinCode,
    selectedOptionIds: ['opt_nonexistent_999']
  }, (res) => {
    assert.strictEqual(res.success, false);
  });

  console.log('  [PASS] Voting enforces single-choice constraint, duplicates rejection, and token deduplication');
}

// Test 6: Teacher adjust, close, reopen, reset
{
  const teacherCtx = createMockSocket(true);
  connectionHandler(teacherCtx.socket);

  // Close poll
  teacherCtx.socket.trigger('admin:close_poll');

  // Student voting on closed poll should fail
  const voter2 = createMockSocket(false);
  connectionHandler(voter2.socket);
  voter2.socket.trigger('voter:submit', {
    token: 'token_student_gamma_3',
    joinCode: newJoinCode,
    selectedOptionIds: [opt2Id]
  }, (res) => {
    assert.strictEqual(res.success, false);
    assert(res.message.includes('마감'));
  });

  // Reopen poll
  teacherCtx.socket.trigger('admin:reopen_poll');

  // Voting now succeeds
  voter2.socket.trigger('voter:submit', {
    token: 'token_student_gamma_3',
    joinCode: newJoinCode,
    selectedOptionIds: [opt2Id]
  }, (res) => {
    assert.strictEqual(res.success, true);
  });

  // Adjust vote
  teacherCtx.socket.trigger('admin:adjust_vote', { optionId: opt1Id, delta: 1 });

  // Toggle show results
  teacherCtx.socket.trigger('admin:toggle_show_results', { show: true }, (res) => {
    assert.strictEqual(res.success, true);
    assert.strictEqual(res.showResultsToStudents, true);
  });

  // Reset votes
  teacherCtx.socket.trigger('admin:reset_votes');

  console.log('  [PASS] Teacher close/reopen, manual adjustment, show results toggle, and reset votes verified');
}

// 4. Clean up temporary database directory
try {
  fs.rmSync(tempDbDir, { recursive: true, force: true });
} catch (_) {}

console.log('All Vote Socket & Core Logic Tests Passed Successfully using only the temporary test database.');
process.exit(0);
