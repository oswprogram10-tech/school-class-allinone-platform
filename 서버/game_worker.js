'use strict';
// The teacher app and the online gateway are the only process owners.
const path = require('node:path');
const ROOT = path.resolve(__dirname, '..');
const ENGINES = Object.freeze({
  alley8: '교사용_프로그램/alley8/server.js',
  donut: '교사용_프로그램/donut/server.js',
  pico: '교사용_프로그램/pico/server.js',
  'edu-runner-3d': '교사용_프로그램/edu-runner-3d/server.js',
  'eduworld-3d': 'experiments/eduworld-3d-prototype/server.cjs'
});
async function main() {
  if (process.env.CLASSROOM_MANAGED_CHILD !== '1' && process.env.THINKGROW_CLOUD_RUNTIME !== '1')
    throw Error('게임은 생각쑥쑥 교사용 앱의 게임 관제실에서 실행해 주세요.');
  const game = process.argv[2];
  if (!Object.hasOwn(ENGINES, game)) throw Error('등록되지 않은 게임 실행 요청입니다.');
  if (process.env.CLASSROOM_GAME_ID !== game || !process.env.CLASSROOM_GAME_INSTANCE ||
      !(process.env.CLASSROOM_AUTH_SECRET || process.env.CLASSROOM_INSTANCE_TOKEN)) throw Error('게임 관리자 실행 정보가 없습니다.');
  const port = Number(process.env.CLASSROOM_GAME_PORT || process.env.PORT);
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw Error('게임 포트가 올바르지 않습니다.');
  const engine = require(path.join(ROOT, ENGINES[game]));
  const runtime = engine.createManagedRuntime ? engine.createManagedRuntime() : engine;
  if (!runtime.server || typeof runtime.server.listen !== 'function') throw Error('게임 서버 모듈 규격이 다릅니다.');
  if (process.env.CLASSROOM_MANAGED_CHILD === '1' && process.env.THINKGROW_CLOUD_RUNTIME !== '1') {
    const crypto = require('node:crypto');
    const state = require('./game_state');
    if (typeof runtime.getCheckpoint === 'function' && typeof runtime.restoreCheckpoint === 'function')
      state.attach(() => runtime.getCheckpoint(), value => runtime.restoreCheckpoint(value));
    const handlers = runtime.server.listeners('request');
    runtime.server.removeAllListeners('request');
    runtime.server.on('request', async (req,res) => {
      if (!req.url.split('?')[0].startsWith('/__thinkgrow_runtime/')) {
        for (const handler of handlers) handler.call(runtime.server,req,res);
        return;
      }
      const expected = Buffer.from(process.env.CLASSROOM_INSTANCE_TOKEN || '');
      const supplied = Buffer.from(String(req.headers['x-classroom-internal-token'] || ''));
      const valid = expected.length >= 32 && supplied.length === expected.length && crypto.timingSafeEqual(expected,supplied);
      const send=(status,value)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(value));};
      if (!valid) return send(403,{error:'CONTROL_AUTH_REQUIRED'});
      if (req.method !== 'POST') return send(405,{error:'POST_REQUIRED'});
      const chunks=[];let size=0;
      try {
        for await(const chunk of req){size+=chunk.length;if(size>1024*1024)return send(413,{error:'CHECKPOINT_TOO_LARGE'});chunks.push(chunk);}
        const action=req.url.split('?')[0];
        if(action==='/__thinkgrow_runtime/snapshot'){
          const value=await state.snapshot(),json=JSON.stringify(value);
          if(Buffer.byteLength(json)>1024*1024)return send(413,{error:'CHECKPOINT_TOO_LARGE'});
          return send(200,value);
        }
        if(action==='/__thinkgrow_runtime/restore'){
          const value=JSON.parse(Buffer.concat(chunks).toString('utf8'));
          if(!value||typeof value!=='object'||Array.isArray(value))return send(400,{error:'CHECKPOINT_INVALID'});
          await state.restore(value);return send(200,{restored:true});
        }
        send(404,{error:'CONTROL_NOT_FOUND'});
      }catch {send(503,{error:'CHECKPOINT_FAILED'});}
    });
  }
  let stopping = false;
  async function stop() {
    if (stopping) return;
    stopping = true;
    const timer = setTimeout(() => process.exit(1), 3000);
    timer.unref();
    try {
      if (runtime.close) await runtime.close();
      else await new Promise(resolve => {
        runtime.server.close(resolve);
        runtime.server.closeAllConnections?.();
      });
      process.exit(0);
    } catch { process.exit(1); }
  }
  for (const signal of ['SIGINT', 'SIGTERM', 'disconnect']) process.once(signal, stop);
  if (process.env.CLASSROOM_MANAGED_CHILD === '1') {
    process.stdin.once('end', stop);
    process.stdin.once('error', stop);
    process.stdin.resume();
  }
  if (runtime.initialize) await runtime.initialize();
  await new Promise((resolve, reject) => {
    runtime.server.once('error', reject);
    runtime.server.listen(port, '127.0.0.1', () => {
      runtime.server.off('error', reject);
      resolve();
    });
  });
  console.log(JSON.stringify({type:'game-ready', game_id:game, port}));
}
if (require.main === module) main().catch(error => { console.error(error.message); process.exit(1); });
module.exports = {ENGINES, main};
