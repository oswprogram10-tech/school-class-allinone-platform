'use strict';

// Wait for the owned fixture's stdout marker, including markers split across chunks.
function waitForFixture(server, timeoutMs) {
  return new Promise((resolve, reject) => {
    const marker = 'TEST_READY';
    const started = Date.now();
    let tail = '', stderr = '';
    const cleanup = () => {
      clearTimeout(timer);
      server.stdout.removeListener('data', onData);
      server.stderr.removeListener('data', onStderr);
      server.removeListener('error', onError);
      server.removeListener('exit', onExit);
    };
    const fail = message => {
      cleanup();
      reject(new Error(`${message} after ${Date.now() - started}ms${stderr ? ': ' + stderr : ''}`));
    };
    const onData = chunk => {
      const text = tail + String(chunk);
      if (text.includes(marker)) { cleanup(); resolve(); return; }
      tail = text.slice(-(marker.length - 1));
    };
    const onStderr = chunk => { stderr = (stderr + String(chunk)).slice(-4096); };
    const onError = error => fail(`fixture error ${error.message}`);
    const onExit = (code, signal) => fail(`fixture exit code=${code} signal=${signal}`);
    const timer = setTimeout(() => fail('fixture startup timeout'), timeoutMs);
    server.stdout.on('data', onData);
    server.stderr.on('data', onStderr);
    server.once('error', onError);
    server.once('exit', onExit);
    if (server.exitCode !== null || server.signalCode != null) onExit(server.exitCode, server.signalCode);
  });
}

module.exports = {waitForFixture};
