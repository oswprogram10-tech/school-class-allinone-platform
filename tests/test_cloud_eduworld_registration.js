'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const {route, rewriteHtml, childHeaders} = require('../cloud/games_runtime');

test('Thinkgrow cloud gateway registers EduWorld at the class-scoped student and teacher paths', () => {
  assert.deepEqual(route('/play/eduworld-3d/class/class-a/student.html?mode=room'), {
    id: 'eduworld-3d', class_id: 'class-a', legacy: false,
    upstream: '/student.html?mode=room'
  });
  assert.equal(route('/play/eduworld-3d/teacher.html').id, 'eduworld-3d');
  assert.equal(route('/play/unknown/index.html'), null);
});

test('EduWorld keeps relative HTML and receives a class-, actor-, role-, method-, and path-bound claim', () => {
  const html = '<!doctype html><head></head><body><script src="./src/app.js"></script></body>';
  const engine = {id:'eduworld-3d', instance:'instance-a', port:13866,
    scope:{class_id:'class-a'}, secret:'synthetic-secret-for-eduworld'};
  const studentHtml = rewriteHtml(html, engine, 'https://school.invalid', 'https://school.invalid', {role:'student'});
  assert.match(studentHtml, /id="thinkgrow-student-exit"/);
  assert.match(studentHtml, /href="https:\/\/school\.invalid\/학생용_프로그램\/essay\.html"/);
  assert.ok(studentHtml.includes('<script src="./src/app.js"></script>'));
  assert.equal(rewriteHtml(html, engine, 'https://school.invalid', 'https://school.invalid'), html);

  const headers = childHeaders({method:'POST', headers:{cookie:'private', authorization:'bearer', 'x-forwarded-host':'forged'}},
    engine, {role:'student', actor_id:'student-a', display_name:'합성 학생'}, '/api/connect');
  assert.equal(headers.cookie, undefined);
  assert.equal(headers.authorization, undefined);
  assert.equal(headers['x-forwarded-host'], undefined);
  const [encoded, signature] = headers['x-classroom-proxy'].split('.');
  const expected = crypto.createHmac('sha256', engine.secret).update(encoded).digest('hex');
  assert.equal(signature, expected);
  assert.deepEqual(JSON.parse(Buffer.from(encoded,'base64url').toString('utf8')), {
    game:'eduworld-3d', instance:'instance-a', method:'POST', path:'/api/connect',
    expires: JSON.parse(Buffer.from(encoded,'base64url').toString('utf8')).expires,
    scope:{class_id:'class-a'}, role:'student', actor_id:'student-a', display_name:'합성 학생'
  });
});

test('engine HTML exit links follow the signed role and never appear without one', () => {
  const html = '<!doctype html><head></head><body class="game"><div id="app"></div></body>';
  const engine = {id:'alley8', instance:'instance-b', port:13080, roomCode:'4321',
    scope:{class_id:'class-b'}, secret:'synthetic-secret-for-alley8'};
  const teacher = rewriteHtml(html, engine, 'https://school.invalid', 'https://school.invalid', {role:'teacher'});
  assert.match(teacher, /id="thinkgrow-teacher-exit"/);
  assert.match(teacher, /href="https:\/\/school\.invalid\/cloud-games\.html\?class_id=class-b"/);
  assert.doesNotMatch(teacher, /id="thinkgrow-student-exit"/);
  const student = rewriteHtml(html, engine, 'https://school.invalid', 'https://school.invalid', {role:'student'});
  assert.match(student, /id="thinkgrow-student-exit"/);
  assert.doesNotMatch(student, /id="thinkgrow-teacher-exit"/);
  const anonymous = rewriteHtml(html, engine, 'https://school.invalid', 'https://school.invalid');
  assert.doesNotMatch(anonymous, /id="thinkgrow-(?:student|teacher)-exit"/);
});
