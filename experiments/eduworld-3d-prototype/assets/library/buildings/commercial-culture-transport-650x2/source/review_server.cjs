'use strict';
// Synthetic, loopback-only review fixture. Serves generated gallery files and the
// established map editor; no persistent store or user-account data is opened.
const fs=require('node:fs'),path=require('node:path'),http=require('node:http');
const root=path.resolve(__dirname,'..'),game=path.resolve(root,'../../../..');
const{createApplication}=require(path.join(game,'server.cjs')),{Store}=require(path.join(game,'server/store.cjs'));
const prefix='/assets/library/buildings/commercial-culture-transport-650x2/';
(async()=>{
 const app=createApplication({store:new Store(null,{memory:true}),setupToken:'synthetic-cct-review-only'});
 await app.listen(0,'127.0.0.1');
 const handler=app.server.listeners('request')[0];
 const server=http.createServer((req,res)=>{
  let url;try{url=new URL(req.url,'http://127.0.0.1')}catch{res.writeHead(400);res.end();return}
  if(url.pathname.startsWith(prefix)){
   if(!['GET','HEAD'].includes(req.method)){res.writeHead(405);res.end();return}
   let relative;try{relative=decodeURIComponent(url.pathname.slice(prefix.length))}catch{res.writeHead(400);res.end();return}
   if(!relative||relative.includes('\\')||relative.split('/').some(x=>x==='..'||x==='.')||relative.startsWith('source/')||!/\.(html|png|jpg|glb|json|md|csv)$/.test(relative)){res.writeHead(404);res.end();return}
   const file=path.resolve(root,...relative.split('/')),within=path.relative(root,file);
   if(within.startsWith('..')||path.isAbsolute(within)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);res.end();return}
   const mime={'.html':'text/html; charset=utf-8','.png':'image/png','.jpg':'image/jpeg','.glb':'model/gltf-binary','.json':'application/json; charset=utf-8','.md':'text/plain; charset=utf-8','.csv':'text/csv; charset=utf-8'};
   res.writeHead(200,{'Content-Type':mime[path.extname(file)],'Cache-Control':'no-store'});if(req.method==='HEAD')res.end();else fs.createReadStream(file).pipe(res);return;
  }
  handler(req,res);
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 console.log(JSON.stringify({reviewBase:'http://127.0.0.1:'+server.address().port,gallery:prefix+'gallery.html',editor:'/map-lab.html',persistentData:false}));
 const close=async()=>{server.closeAllConnections();await new Promise(resolve=>server.close(resolve));await app.close();process.exit(0)};
 process.stdin.resume();process.stdin.once('data',close);process.once('SIGINT',close);process.once('SIGTERM',close);
})().catch(e=>{console.error(e.stack);process.exitCode=1});
