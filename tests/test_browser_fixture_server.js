'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {EventEmitter} = require('node:events');
const {waitForFixture} = require('./browser_fixture_server');

function child() {
  const process = new EventEmitter();
  process.stdout = new EventEmitter();
  process.stderr = new EventEmitter();
  process.exitCode = null;
  process.signalCode = null;
  return process;
}
function assertClean(process) {
  for (const [emitter, event] of [[process.stdout, 'data'], [process.stderr, 'data'], [process, 'error'], [process, 'exit']]) {
    assert.equal(emitter.listenerCount(event), 0, event);
  }
}
test('first output chunk can contain the marker', async () => {
  const process = child(), ready = waitForFixture(process, 1000);
  process.stdout.emit('data', Buffer.from('TEST_READY http://127.0.0.1\n'));
  await ready; assertClean(process);
});
test('marker split into individual chunks is recognized', async () => {
  const process = child(), ready = waitForFixture(process, 1000);
  for (const part of ['noise ', 'T', 'EST_', 'REA', 'DY']) process.stdout.emit('data', Buffer.from(part));
  await ready; assertClean(process);
});
test('exit and spawn errors reject promptly with diagnostics', async () => {
  const exited = child(), exitResult = waitForFixture(exited, 1000);
  exited.stderr.emit('data', 'synthetic error'); exited.emit('exit', 2, null);
  await assert.rejects(exitResult, /fixture exit code=2 signal=null.*synthetic error/); assertClean(exited);
  const failed = child(), errorResult = waitForFixture(failed, 1000);
  failed.emit('error', new Error('synthetic spawn failure'));
  await assert.rejects(errorResult, /fixture error synthetic spawn failure/); assertClean(failed);
});
test('already exited process and timeout reject and release listeners', async () => {
  const exited = child(); exited.exitCode = 3;
  await assert.rejects(waitForFixture(exited, 1000), /fixture exit code=3/); assertClean(exited);
  const pending = child();
  await assert.rejects(waitForFixture(pending, 10), /fixture startup timeout/); assertClean(pending);
});
