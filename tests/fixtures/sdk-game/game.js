// Synthetic SDK test game for tests/run_game_sandbox_browser.js. No inline script, no network.
// It runs the whole SDK flow once and reports what it saw to the parent page with a non-SDK message
// ({probe:'sdk-game', phase, log}); the shell ignores that message, the test harness collects it.
// thinkgrow-game-sdk.js is a copy of sdk/thinkgrow-game-sdk.js from the games repository (1fa08d5).
import * as sdk from './thinkgrow-game-sdk.js';

const log = [];
const report = (phase) => parent.postMessage({ probe: 'sdk-game', phase, log: JSON.parse(JSON.stringify(log)) }, '*');
const code = (err) => (err && err.code) || String(err);

// Raw (non-SDK-client) message, to prove the shell itself refuses a second result.
function rawRequest(type, payload, id) {
  return new Promise((resolve) => {
    const onMessage = (event) => {
      if (event.source !== parent || !event.data || event.data.id !== id) return;
      removeEventListener('message', onMessage);
      resolve({ origin: event.origin, payload: event.data.payload });
    };
    addEventListener('message', onMessage);
    parent.postMessage({ sdk: 'thinkgrow', v: 1, id, type, payload }, '*');
    setTimeout(() => resolve({ timeout: true }), 4000);
  });
}

async function run() {
  sdk.onEnd((payload) => { log.push({ step: 'end', payload }); report('end'); });
  try {
    const info = await sdk.ready();
    log.push({ step: 'ready', info });
  } catch (err) {
    log.push({ step: 'ready', error: code(err) });
    report('flow');
    return;
  }
  try { log.push({ step: 'progress', data: await sdk.reportProgress(0.5, 'half') }); } catch (err) { log.push({ step: 'progress', error: code(err) }); }
  try {
    log.push({ step: 'result', data: await sdk.submitResult({ score: 3, maxScore: 5, correct: 3, total: 5, durationMs: 1234 }) });
  } catch (err) { log.push({ step: 'result', error: code(err) }); }
  log.push({ step: 'second-result', reply: await rawRequest('result', { score: 5, maxScore: 5, durationMs: 1 }, 'raw-second') });
  try { await sdk.saveState({ a: 1 }); log.push({ step: 'save', ok: true }); } catch (err) { log.push({ step: 'save', error: code(err) }); }
  try { await sdk.loadState(); log.push({ step: 'load', ok: true }); } catch (err) { log.push({ step: 'load', error: code(err) }); }
  report('flow');
}
run();
