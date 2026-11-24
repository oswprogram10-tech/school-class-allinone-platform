// node --test tests/test_game_shell_core.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import {createShellCore} from '../cloud/site/game-shell-core.mjs';

const START = {runId: 'run_1', alias: '플레이어-ab12', lang: 'ko', mode: 'play', config: {}, gameId: 'tiny-game', gameVersion: '1.0.0'};
const msg = (type, payload = {}, id = 'm1', v = 1) => ({sdk: 'thinkgrow', v, id, type, payload});
function make(permissions = ['result', 'progress', 'save'], clock = {t: 10000}) {
 const core = createShellCore({permissions, startInfo: START, now: () => clock.t});
 return {core, clock};
}
function ready(core) {return core.receive(msg('ready', {sdkVersion: '1.0.0'}, 'r1'));}

test('normal flow: ready -> progress -> result', () => {
 const {core, clock} = make();
 const r = ready(core);
 assert.equal(r.accepted, true);
 assert.equal(r.type, 'ready');
 assert.equal(r.reply.payload.ok, true);
 const info = r.reply.payload.data;
 assert.deepEqual(info.permissions, ['result', 'progress', 'save']);
 assert.equal(info.shellMajor, 1);
 assert.equal(info.gameId, 'tiny-game');
 assert.equal(r.reply.id, 'r1');
 const p = core.receive(msg('progress', {value: 0.5, stage: 'a'}, 'p1'));
 assert.equal(p.accepted, true);
 assert.equal(p.type, 'progress');
 assert.deepEqual(p.payload, {value: 0.5, stage: 'a'});
 assert.equal(p.reply, null);
 clock.t += 1000;
 const res = core.receive(msg('result', {score: 5, maxScore: 10, durationMs: 1000, correct: 5, total: 10}, 'x1'));
 assert.equal(res.accepted, true);
 assert.equal(res.type, 'result');
 assert.equal(res.payload.score, 5);
 assert.equal(core.replyOk(res.request, {saved: true}).payload.data.saved, true);
});

test('gameId that does not match the schema pattern is left out', () => {
 const core = createShellCore({permissions: [], startInfo: {...START, gameId: 'A'}});
 const r = core.receive(msg('ready', {sdkVersion: '1.0.0'}, 'r1'));
 assert.equal(r.accepted, true);
 assert.equal('gameId' in r.reply.payload.data, false);
});

test('non-ThinkGrow messages are ignored without reply', () => {
 const {core} = make();
 for (const data of [null, 'x', 5, [], {}, {sdk: 'other', v: 1}]) {
  const r = core.receive(data);
  assert.equal(r.ignored, true);
  assert.equal(r.code, 'NOT_THINKGROW');
  assert.equal(r.reply, null);
 }
});

test('invalid envelope, unknown type, unsupported v', () => {
 const {core} = make();
 let r = core.receive({sdk: 'thinkgrow', v: 1, id: 'a1', type: 'ready'});
 assert.equal(r.code, 'INVALID_MESSAGE');
 assert.equal(r.reply.payload.error.code, 'INVALID_MESSAGE');
 r = core.receive(msg('ready', {sdkVersion: '1.0.0'}, 'bad id!'));
 assert.equal(r.code, 'INVALID_MESSAGE');
 assert.equal(r.reply, null, 'no usable id: no reply');
 r = core.receive(msg('weird', {}, 'a2'));
 assert.equal(r.code, 'UNKNOWN_TYPE');
 r = core.receive(msg('end', {}, 'a3'));
 assert.equal(r.code, 'UNKNOWN_TYPE', 'shell-only message from a game');
 r = core.receive(msg('ready', {sdkVersion: '1.0.0'}, 'a4', 2));
 assert.equal(r.code, 'VERSION_UNSUPPORTED');
 assert.equal(r.reply.v, 2);
 r = core.receive(msg('ready', {sdkVersion: '1.0.0'}, 'a5', 0));
 assert.equal(r.code, 'VERSION_UNSUPPORTED');
 r = core.receive(msg('ready', {sdkVersion: '1.0.0', junk: 1}, 'a6'));
 assert.equal(r.code, 'INVALID_PAYLOAD');
});

test('requests before ready are NOT_READY', () => {
 const {core} = make();
 for (const type of ['progress', 'result', 'save', 'load', 'error']) {
  const payload = type === 'progress' ? {value: 0.1} : type === 'result' ? {score: 1, maxScore: 2, durationMs: 1} : type === 'save' ? {state: {}} : type === 'error' ? {code: 'E1', message: 'x'} : {};
  const r = core.receive(msg(type, payload, 'n1'));
  assert.equal(r.code, 'NOT_READY', type);
 }
});

test('undeclared permission is PERMISSION_DENIED', () => {
 const {core} = make(['progress']);
 ready(core);
 let r = core.receive(msg('result', {score: 1, maxScore: 2, durationMs: 1}, 'x1'));
 assert.equal(r.code, 'PERMISSION_DENIED');
 r = core.receive(msg('save', {state: {a: 1}}, 'x2'));
 assert.equal(r.code, 'PERMISSION_DENIED', 'permission is checked before NOT_AVAILABLE');
 r = core.receive(msg('load', {}, 'x3'));
 assert.equal(r.code, 'PERMISSION_DENIED');
 r = core.receive(msg('progress', {value: 0.2}, 'x4'));
 assert.equal(r.accepted, true);
});

test('progress under 900 ms is RATE_LIMITED, exactly 900 ms passes', () => {
 const {core, clock} = make();
 ready(core);
 assert.equal(core.receive(msg('progress', {value: 0.1}, 'p1')).accepted, true);
 clock.t += 899;
 assert.equal(core.receive(msg('progress', {value: 0.2}, 'p2')).code, 'RATE_LIMITED');
 clock.t += 1;
 assert.equal(core.receive(msg('progress', {value: 0.3}, 'p3')).accepted, true);
 assert.equal(core.receive(msg('progress', {value: 1.5}, 'p4')).code, 'INVALID_PAYLOAD');
});

test('second result is ALREADY_SUBMITTED; resetResult allows one retry', () => {
 const {core} = make();
 ready(core);
 const first = core.receive(msg('result', {score: 1, maxScore: 2, durationMs: 5}, 'x1'));
 assert.equal(first.accepted, true);
 assert.equal(core.receive(msg('result', {score: 1, maxScore: 2, durationMs: 5}, 'x2')).code, 'ALREADY_SUBMITTED');
 core.resetResult();
 assert.equal(core.receive(msg('result', {score: 1, maxScore: 2, durationMs: 5}, 'x3')).accepted, true);
});

test('score > maxScore and correct > total are INVALID_PAYLOAD and do not use up the result', () => {
 const {core} = make();
 ready(core);
 assert.equal(core.receive(msg('result', {score: 3, maxScore: 2, durationMs: 5}, 'x1')).code, 'INVALID_PAYLOAD');
 assert.equal(core.receive(msg('result', {score: 1, maxScore: 2, durationMs: 5, correct: 3, total: 2}, 'x2')).code, 'INVALID_PAYLOAD');
 assert.equal(core.receive(msg('result', {score: 2, maxScore: 2, durationMs: 5, correct: 2, total: 2}, 'x3')).accepted, true);
 const {core: c2} = make();
 ready(c2);
 assert.equal(c2.receive(msg('result', {score: 0, maxScore: 0, durationMs: 5}, 'x4')).code, 'INVALID_PAYLOAD', 'maxScore must be > 0');
 assert.equal(c2.receive(msg('result', {score: 1, maxScore: 2, durationMs: 1.5}, 'x5')).code, 'INVALID_PAYLOAD');
});

test('save and load answer NOT_AVAILABLE', () => {
 const {core} = make();
 ready(core);
 for (const m of [msg('save', {state: {a: 1}}, 's1'), msg('load', {}, 's2')]) {
  const r = core.receive(m);
  assert.equal(r.code, 'NOT_AVAILABLE');
  assert.equal(r.reply.payload.ok, false);
  assert.equal(r.reply.payload.error.code, 'NOT_AVAILABLE');
  assert.match(r.reply.payload.error.message, /저장/);
 }
});

test('messages over 64 KB are ignored', () => {
 const {core} = make();
 ready(core);
 const big = msg('error', {message: 'x'.repeat(70000)}, 'e1');
 const r = core.receive(big);
 assert.equal(r.ignored, true);
 assert.equal(r.reply, null);
 const cyc = {sdk: 'thinkgrow', v: 1, id: 'c1', type: 'error', payload: {}};
 cyc.payload.self = cyc;
 assert.equal(core.receive(cyc).ignored, true);
});

test('error messages are answered, limited to 20 per run', () => {
 const {core} = make();
 ready(core);
 for (let i = 0; i < 20; i++) assert.equal(core.receive(msg('error', {code: 'E1', message: 'boom ' + i}, 'e' + i)).accepted, true);
 assert.equal(core.receive(msg('error', {code: 'E1', message: 'again'}, 'e99')).code, 'RATE_LIMITED');
});

test('exit gets no reply and blocks later messages', () => {
 const {core} = make();
 ready(core);
 const r = core.receive(msg('exit', {reason: 'completed'}, 'q1'));
 assert.equal(r.accepted, true);
 assert.equal(r.type, 'exit');
 assert.equal(r.reply, null);
 assert.equal(core.receive(msg('progress', {value: 0.1}, 'q2')).code, 'EXITED');
 const bad = createShellCore({permissions: [], startInfo: START});
 assert.equal(bad.receive(msg('exit', {reason: 'nope'}, 'q3')).reply, null, 'exit is never answered, even when invalid');
});

test('after markEnded progress and result are RUN_ENDED', () => {
 const {core} = make();
 ready(core);
 core.markEnded();
 assert.equal(core.receive(msg('progress', {value: 0.1}, 'p1')).code, 'RUN_ENDED');
 assert.equal(core.receive(msg('result', {score: 1, maxScore: 2, durationMs: 1}, 'p2')).code, 'RUN_ENDED');
});

test('start info never carries session, ticket or real-name fields', () => {
 const {core} = make();
 const info = ready(core).reply.payload.data;
 assert.deepEqual(Object.keys(info).sort(), ['alias', 'config', 'gameId', 'gameVersion', 'lang', 'mode', 'permissions', 'runId', 'shellMajor']);
});

test('isQuitExit accepts only the exit/quit envelope', async () => {
 const {isQuitExit} = await import('../cloud/site/game-shell-core.mjs');
 const link = {sdk: 'thinkgrow', v: 1, id: 'exit-link', type: 'exit', payload: {reason: 'quit'}};
 assert.equal(isQuitExit(link), true);
 assert.equal(isQuitExit({...link, payload: {reason: 'completed'}}), false);
 assert.equal(isQuitExit({...link, payload: {}}), false);
 assert.equal(isQuitExit({...link, payload: {reason: 'quit', x: 1}}), false);
 assert.equal(isQuitExit({...link, id: 'bad id'}), false);
 assert.equal(isQuitExit({...link, v: 7}), false);
 assert.equal(isQuitExit({...link, v: '1'}), false);
 assert.equal(isQuitExit({...link, type: 'result'}), false);
 assert.equal(isQuitExit({...link, sdk: 'other'}), false);
 for (const junk of [null, 'quit', 5, [], {}]) assert.equal(isQuitExit(junk), false);
});

test('bridgeOffReply answers only a well-formed ready', async () => {
 const {bridgeOffReply} = await import('../cloud/site/game-shell-core.mjs');
 const reply = bridgeOffReply({sdk: 'thinkgrow', v: 1, id: 'r1', type: 'ready', payload: {sdkVersion: '1.0.0'}});
 assert.equal(reply.payload.error.code, 'SHELL_ERROR');
 assert.equal(reply.id, 'r1');
 assert.equal(bridgeOffReply({sdk: 'thinkgrow', v: 1, id: 'r1', type: 'progress', payload: {}}), null);
 assert.equal(bridgeOffReply({sdk: 'thinkgrow', v: 1, id: 'bad id', type: 'ready', payload: {}}), null);
 assert.equal(bridgeOffReply({sdk: 'x', v: 1, id: 'r1', type: 'ready'}), null);
 assert.equal(bridgeOffReply(null), null);
});

test('content and check are relayed to the server and need the content permission', () => {
 const {core} = make(['result', 'progress', 'save', 'content']);
 ready(core);
 const c = core.receive(msg('content', {}, 'c1'));
 assert.equal(c.accepted, true);
 assert.equal(c.type, 'content');
 assert.equal(c.reply, null);
 assert.equal(c.request.id, 'c1');
 const k = core.receive(msg('check', {itemId: 'p1', leftId: 'sl_a', rightId: 'sr_b'}, 'k1'));
 assert.equal(k.accepted, true);
 assert.equal(k.type, 'check');
 assert.equal(k.reply, null);
 assert.deepEqual(k.payload, {itemId: 'p1', leftId: 'sl_a', rightId: 'sr_b'});
 assert.equal(core.replyOk(k.request, {correct: true}).payload.data.correct, true);
 assert.deepEqual(core.startInfo.permissions, ['result', 'progress', 'save', 'content']);
 core.markEnded();
 const late = core.receive(msg('check', {itemId: 'p1', leftId: 'sl_a', rightId: 'sr_b'}, 'k2'));
 assert.equal(late.accepted, false);
 assert.equal(late.code, 'RUN_ENDED');
 const denied = make(['result']).core;
 ready(denied);
 assert.equal(denied.receive(msg('content', {}, 'c2')).code, 'PERMISSION_DENIED');
 assert.equal(denied.receive(msg('check', {itemId: 'p1', leftId: 'a', rightId: 'b'}, 'k3')).code, 'PERMISSION_DENIED');
});
