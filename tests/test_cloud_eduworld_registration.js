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
  const html = '<!doctype html><head></head><script src="./src/app.js"></script>';
  const engine = {id:'eduworld-3d', instance:'instance-a', port:13866,
    scope:{class_id:'class-a'}, secret:'synthetic-secret-for-eduworld'};
  assert.equal(rewriteHtml(html, engine, 'https://school.invalid', 'https://school.invalid', {role:'student'}), html);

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
