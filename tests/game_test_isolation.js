'use strict';
// The caller must provision a disposable, network-isolated Linux checkout.
const fs=require('node:fs'),path=require('node:path');
function checkDir(root,relative,allowed=[]) {
  const parts=relative.split('/');let current=root;
  for(const part of parts){current=path.join(current,part);let stat;try{stat=fs.lstatSync(current);}catch(error){if(error.code==='ENOENT')return;throw error;}if(stat.isSymbolicLink())throw Error('Symlink in protected path: '+relative);}
  if(!fs.statSync(current).isDirectory())throw Error('Expected directory: '+relative);
  for(const name of fs.readdirSync(current)){
    const item=path.join(current,name),stat=fs.lstatSync(item);
    if(stat.isSymbolicLink()||!allowed.includes(name)||!stat.isFile()||stat.nlink!==1)throw Error('Unexpected data in protected directory: '+relative+'/'+name);
  }
}
function verifyCheckout(root){
  if(process.platform!=='linux')throw Error('Game integration requires an isolated Linux environment');
  const real=fs.realpathSync(root);
  const same=value=>{try{return !!value&&path.isAbsolute(value)&&fs.realpathSync(value)===real;}catch{return false;}};
  const disposable=same(process.env.GAME_INTEGRATION_DISPOSABLE_ROOT);
  const gha=process.env.CI==='true'&&process.env.GITHUB_ACTIONS==='true'&&same(process.env.GITHUB_WORKSPACE);
  if(!disposable&&!gha)throw Error('Set GAME_INTEGRATION_DISPOSABLE_ROOT to this disposable checkout, or run in its GitHub Actions workspace');
  checkDir(real,'서버/data');
  checkDir(real,'교사용_프로그램/alley8/data',['default_quizzes.json']);
}
function environment(temp){
  const env={};
  for(const key of ['PATH','LANG','LC_ALL','TZ','NODE_PATH'])if(process.env[key])env[key]=process.env[key];
  return {...env,HOME:temp,TMPDIR:temp,CLASSROOM_PUBLIC_HOST:'127.0.0.1',CLASSROOM_NO_BROWSER:'1',ESSAY_AI_ENABLED:'0',ESSAY_DB_PATH:path.join(temp,'essay.sqlite3'),VOTE_DB_PATH:path.join(temp,'vote.sqlite3'),VOTE_PORT:'3100'};
}
function listening(port){
  const inodes=new Set(),hex=port.toString(16).toUpperCase().padStart(4,'0');
  for(const name of ['tcp']){
    for(const line of fs.readFileSync('/proc/net/'+name,'utf8').trim().split('\n').slice(1)){
      const cols=line.trim().split(/\s+/);
      if(cols[1].split(':')[1]===hex&&cols[3]==='0A')inodes.add(cols[9]);
    }
  }
  return inodes;
}
async function portFree(port){if(listening(port).size)throw Error('Test port already occupied: '+port);}
async function checkPorts(){for(const port of [8000,8080,3000,5000,3100])await portFree(port);}
function ownsMainPort(child){
  if(!child||!child.pid||child.exitCode!==null||child.signalCode!==null)return false;
  const inodes=listening(8000);
  if(!inodes.size)return false;
  try{return fs.readdirSync('/proc/'+child.pid+'/fd').some(fd=>{try{const link=fs.readlinkSync('/proc/'+child.pid+'/fd/'+fd);return link.startsWith('socket:[')&&inodes.has(link.slice(8,-1));}catch{return false;}});}catch{return false;}
}
function requireOwner(child){if(!ownsMainPort(child))throw Error('Owned process does not hold port 8000; refusing HTTP access');}
async function stopOwned(child){
  if(!child||!child.pid||child.exitCode!==null||child.signalCode!==null)return;
  function exitedWithin(ms){return new Promise(resolve=>{let timer;const done=value=>{clearTimeout(timer);child.removeListener('exit',onExit);resolve(value);};const onExit=()=>done(true);child.once('exit',onExit);timer=setTimeout(()=>done(false),ms);if(child.exitCode!==null||child.signalCode!==null)done(true);});}
  child.kill('SIGINT');
  if(!await exitedWithin(12000)){
    child.kill('SIGKILL');await exitedWithin(2000);
    throw Error('Owned server required forced termination');
  }
}
module.exports={verifyCheckout,environment,checkPorts,portFree,ownsMainPort,requireOwner,stopOwned};
