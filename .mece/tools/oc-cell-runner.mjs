// Runs MECE cells with OpenCode on a xingchi model, the same way as the eduworld-3d analysis session.
//   node .mece/tools/oc-cell-runner.mjs <slots> <CELL-ID>...
// env: OC_CONFIG (an opencode.json; default .mece/tools/opencode.xingchi.json), OC_MODEL (default xingchi/gpt-6.1-sol),
//      OC_BIN (default: opencode on PATH). The API key is not stored anywhere: the session's proxy adds it.
// Each cell reads .mece/cells/<ID>/TASK.md and must write .mece/cells/<ID>/REPORT.md. Logs: .mece/runs/<ID>/log.txt.
// A cell with a REPORT.md is skipped (resumable). Upstream/rate-limit/stall errors retry up to 4 times;
// an account error (balance, key, permission) stops every cell at once, since retrying cannot help.
import { readFileSync, writeFileSync, existsSync, mkdirSync, appendFileSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { resolve, dirname } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const slots = +process.argv[2] || 5, cells = process.argv.slice(3);
const CONFIG = process.env.OC_CONFIG || ROOT + '/.mece/tools/opencode.xingchi.json';
const MODEL = process.env.OC_MODEL || 'xingchi/gpt-6.1-sol', BIN = process.env.OC_BIN || 'opencode';
const RETRY = /upstream|stream was interrupted|response\.failed|rate_limit|stalled: no output/i;
const FATAL = /insufficient (dedicated )?balance|invalid api key|unauthorized|client_not_allowed|model_not_found/i;
// OpenCode's own data (sessions, snapshots) stays outside the repo: inside it, its snapshots would track themselves.
const DATA = process.env.OC_DATA || tmpdir() + '/oc-cells-data';
const STALL = 10 * 60e3, JOB_MAX = 60 * 60e3;
let fatal = '';
mkdirSync(ROOT + '/.mece/runs', { recursive: true });
const log = (m) => { const l = new Date().toISOString().slice(11, 19) + ' ' + m; console.log(l); appendFileSync(ROOT + '/.mece/runs/oc-runner.log', l + '\n'); };

const PREAMBLE = `You are a non-interactive worker: nobody will read questions or wait for you. Do not ask anything; decide and keep going.
Work only inside this repository (cwd). Follow AGENTS.md. Read the task below completely and do exactly it.
The ONLY file you may create or change is the cell's REPORT.md named in the task. Do not edit any other file, run tests,
start servers, install packages, call the network, commit or push. Write the report in Korean. Finish by writing REPORT.md.
When graphify-out/graph.json exists you may run \`graphify query "<question>"\` to locate code before reading it.

`;

function runOnce(prompt, logFile, id) {
  const env = { ...process.env, OPENCODE_CONFIG: CONFIG, XDG_DATA_HOME: DATA + '/' + id, OPENCODE_DISABLE_CLAUDE_CODE: '1' };
  return new Promise((res) => {
    const p = spawn(BIN, ['run', '--print-logs', '--log-level', 'WARN', '--model', MODEL, prompt], { cwd: ROOT, env, stdio: ['ignore', 'pipe', 'pipe'] });
    let last = Date.now();
    const on = (d) => { appendFileSync(logFile, d); last = Date.now(); if (FATAL.test(String(d))) { fatal = String(d).match(FATAL)[0]; p.kill('SIGTERM'); } };
    p.stdout.on('data', on); p.stderr.on('data', on);
    const cap = setTimeout(() => { appendFileSync(logFile, '\ntimed out\n'); p.kill('SIGTERM'); }, JOB_MAX);
    const idle = setInterval(() => { if (Date.now() - last > STALL) { appendFileSync(logFile, '\nstalled: no output for 10 minutes\n'); p.kill('SIGTERM'); } }, 30e3);
    p.on('close', (c) => { clearTimeout(cap); clearInterval(idle); res(c); });
  });
}

async function job(id) {
  const task = ROOT + '/.mece/cells/' + id + '/TASK.md', report = ROOT + '/.mece/cells/' + id + '/REPORT.md';
  const dir = ROOT + '/.mece/runs/' + id, logFile = dir + '/log.txt';
  mkdirSync(dir, { recursive: true });
  const prompt = PREAMBLE + `Cell: ${id}\nTask file: .mece/cells/${id}/TASK.md\nReport file: .mece/cells/${id}/REPORT.md\n\n` + readFileSync(task, 'utf8');
  log('start ' + id); const t0 = Date.now();
  let code = await runOnce(prompt, logFile, id);
  for (let tries = 1; tries <= 4 && !fatal && !existsSync(report) && RETRY.test(readFileSync(logFile, 'utf8').slice(-4000)); tries++) {
    const wait = /rate_limit/i.test(readFileSync(logFile, 'utf8').slice(-4000)) ? 120e3 * tries : 10e3;
    log(`${id} upstream error, retry ${tries} after ${wait / 1e3}s`);
    await new Promise((r) => setTimeout(r, wait));
    code = await runOnce(prompt + '\n\nNOTE: an earlier attempt stopped part-way (an API error). Continue; finish REPORT.md.\n', logFile, id);
  }
  const result = { id, model: MODEL, code, mins: Math.round((Date.now() - t0) / 60e3), report: existsSync(report), fatal: fatal || undefined };
  writeFileSync(dir + '/result.json', JSON.stringify(result, null, 1) + '\n');
  log(`done ${id} report=${result.report} exit=${code}${fatal ? ' fatal=' + fatal : ''}`);
}

const todo = cells.filter((id) => existsSync(ROOT + '/.mece/cells/' + id + '/TASK.md') && !existsSync(ROOT + '/.mece/cells/' + id + '/REPORT.md'));
log(`cell runner: ${todo.length} cells, ${slots} slots, ${MODEL}`);
let next = 0;
await Promise.all(Array.from({ length: slots }, async (_, slot) => {
  await new Promise((r) => setTimeout(r, slot * 5e3));
  while (next < todo.length && !fatal) { const id = todo[next++]; try { await job(id); } catch (e) { log(id + ' failed: ' + e.message); } }
}));
log(fatal ? 'stopped: account error "' + fatal + '" (fix the xingchi account, then run again)' : 'cell runner finished');
process.exit(fatal ? 2 : 0);
