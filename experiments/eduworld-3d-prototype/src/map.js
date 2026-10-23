(function(root,factory){const api=factory(typeof module==='object'&&module.exports?require('./core.js'):root.EduWorldCore);if(typeof module==='object'&&module.exports)module.exports=api;else root.EduMap=api;})(typeof globalThis!=='undefined'?globalThis:this,function(Core){
 'use strict';
 const VERSION='0.4.0',CELL=12,HALF_ROAD=3.05,MAX_GRADE=.55;
 const SHAPES={rectangle:'직사각형',island:'섬',peninsula:'반도',bay:'만이 있는 해안'};
 const RELIEFS={flat:'평지',hills:'완만한 언덕',ridge:'산등성이',terraces:'층이 있는 지형'};
 const LAYOUTS={town:'마을 길',branches:'갈래 길',loops:'순환 길'};
 const round=n=>Math.round(n*1000)/1000,key=(x,z)=>x+','+z;
 const fail=code=>{throw Error(code);},clamp=(n,a,b)=>Math.max(a,Math.min(b,n));
 function defaults(){return {version:VERSION,width:20,depth:20,cellSize:CELL,shape:'island',relief:'hills',elevation:8,layout:'town',cellEdits:[],heightEdits:[]};}
 function normalize(input){
  if(!input||input.version!==VERSION||input.cellSize!==CELL)fail('MAP_VERSION');
  if(!Number.isInteger(input.width)||!Number.isInteger(input.depth)||input.width<6||input.depth<6||input.width>20||input.depth>20)fail('MAP_SIZE');
  if(!Object.hasOwn(SHAPES,input.shape)||!Object.hasOwn(RELIEFS,input.relief)||!Object.hasOwn(LAYOUTS,input.layout)||!Number.isFinite(input.elevation)||input.elevation<0||input.elevation>24)fail('MAP_SETTINGS');
  const map={version:VERSION,width:input.width,depth:input.depth,cellSize:CELL,shape:input.shape,relief:input.relief,elevation:round(input.elevation),layout:input.layout,cellEdits:[],heightEdits:[]};
  if(!Array.isArray(input.cellEdits)||input.cellEdits.length>400||!Array.isArray(input.heightEdits)||input.heightEdits.length>441)fail('MAP_EDITS');
  for(const [field,vertices]of [['cellEdits',false],['heightEdits',true]]){
   const seen=new Set();for(const item of input[field]){if(!item||!Number.isInteger(item.i)||!Number.isInteger(item.j)||item.i<0||item.j<0||item.i>=map.width+(vertices?1:0)||item.j>=map.depth+(vertices?1:0)||seen.has(key(item.i,item.j)))fail('MAP_EDIT_POSITION');seen.add(key(item.i,item.j));if(vertices){if(!Number.isFinite(item.height)||item.height<.6||item.height>32)fail('MAP_HEIGHT');map[field].push({i:item.i,j:item.j,height:round(item.height)});}else{if(typeof item.land!=='boolean')fail('MAP_LAND');map[field].push({i:item.i,j:item.j,land:item.land});}}
   map[field].sort((a,b)=>a.j-b.j||a.i-b.i);
  }return map;
 }
 function noise(seed,x,z){const ix=Math.floor(x),iz=Math.floor(z),sx=x-ix,sz=z-iz,ease=v=>v*v*(3-2*v);const value=(a,b)=>{let n=(seed^Math.imul(a,374761393)^Math.imul(b,668265263))>>>0;n=Math.imul(n^(n>>>13),1274126177);return ((n^(n>>>16))>>>0)/4294967295;};const a=ease(sx),b=ease(sz);return (value(ix,iz)*(1-a)+value(ix+1,iz)*a)*(1-b)+(value(ix,iz+1)*(1-a)+value(ix+1,iz+1)*a)*b;}
 function pointDistance(x,z,a,b){const dx=b.x-a.x,dz=b.z-a.z,l=dx*dx+dz*dz,t=l?clamp(((x-a.x)*dx+(z-a.z)*dz)/l,0,1):0;return {distance:Math.hypot(x-a.x-t*dx,z-a.z-t*dz),x:a.x+t*dx,z:a.z+t*dz,t};}
 function edgeKey(a,b){return [key(a.x,a.z),key(b.x,b.z)].sort().join('|');}
 function heightAt(world,x,z){
  const {terrain}=world;if(!terrain)return 0;const gx=(x-world.bounds.minX)/CELL,gz=(z-world.bounds.minZ)/CELL,i=clamp(Math.floor(gx),0,terrain.width-1),j=clamp(Math.floor(gz),0,terrain.depth-1),tx=clamp(gx-i,0,1),tz=clamp(gz-j,0,1),stride=terrain.width+1,a=terrain.heights[j*stride+i],b=terrain.heights[j*stride+i+1],c=terrain.heights[(j+1)*stride+i],d=terrain.heights[(j+1)*stride+i+1];return tx+tz<=1?a+(b-a)*tx+(c-a)*tz:d+(c-d)*(1-tx)+(b-d)*(1-tz);
 }
 function onLand(world,x,z){if(!world.terrain)return Math.abs(x)<=39.2&&Math.abs(z)<=39.2;const i=Math.floor((x-world.bounds.minX)/CELL),j=Math.floor((z-world.bounds.minZ)/CELL);return i>=0&&j>=0&&i<world.terrain.width&&j<world.terrain.depth&&world.terrain.cells[j*world.terrain.width+i];}
 function nearby(world,x,z){const bins=world.roadIndex;if(!bins)return world.segments;return bins.get(key(Math.floor(x/CELL),Math.floor(z/CELL)))||[];}
 function closed(segment,closures){return closures.some(edge=>edgeKey(edge.a,edge.b)===segment.id);}
 function closureCollision(x,z,closures){return closures.some(edge=>{const a=edge.a,b=edge.b,mid={x:(a.x+b.x)/2,z:(a.z+b.z)/2},length=Math.hypot(b.x-a.x,b.z-a.z),along=length?((x-mid.x)*(b.x-a.x)+(z-mid.z)*(b.z-a.z))/length:0,across=length?Math.abs((x-mid.x)*(b.z-a.z)-(z-mid.z)*(b.x-a.x))/length:0;return Math.abs(along)<3.8&&across<3.15;});}
 function walkable(world,x,z,closures=[]){return Number.isFinite(x)&&Number.isFinite(z)&&onLand(world,x,z)&&!closureCollision(x,z,closures)&&nearby(world,x,z).some(edge=>pointDistance(x,z,edge.a,edge.b).distance<=HALF_ROAD);}
 function canStep(world,from,to,closures=[]){if(!walkable(world,to.x,to.z,closures))return false;const distance=Math.hypot(to.x-from.x,to.z-from.z);return distance<1e-8||Math.abs(heightAt(world,to.x,to.z)-heightAt(world,from.x,from.z))<=distance*MAX_GRADE+.002;}
 function path(world,from,to,closures=[]){
  if(!walkable(world,from.x,from.z,closures)||!walkable(world,to.x,to.z,closures))return null;
  const connectors=point=>nearby(world,point.x,point.z).filter(edge=>!closed(edge,closures)&&pointDistance(point.x,point.z,edge.a,edge.b).distance<=HALF_ROAD);
  const starts=connectors(from),ends=connectors(to);if(!starts.length||!ends.length)return null;
  const endIds=new Set(ends.flatMap(e=>[e.from,e.to])),queue=[],parent=new Map();for(const e of starts)for(const id of [e.from,e.to])if(!parent.has(id)){queue.push(id);parent.set(id,null);}
  for(let n=0;n<queue.length;n++){const id=queue[n];if(endIds.has(id)){const route=[];let cursor=id;while(cursor!==null){const node=world.nodeById.get(cursor);route.unshift({x:node.x,z:node.z});cursor=parent.get(cursor);}return [from,...route,to].map(p=>({x:p.x,y:heightAt(world,p.x,p.z),z:p.z}));}for(const edge of world.adjacency.get(id)||[]){if(closed(edge,closures))continue;const next=edge.from===id?edge.to:edge.from;if(!parent.has(next)){parent.set(next,id);queue.push(next);}}}return null;
 }
 const cache=new Map();
 function generate(seedValue,input){
  const seed=Core.parseSeed(seedValue),map=normalize(input),cacheKey=seed+':'+JSON.stringify(map);if(cache.has(cacheKey))return cache.get(cacheKey);
  const {width:w,depth:h}=map,minX=-Math.floor(w/2)*CELL,minZ=-Math.floor(h/2)*CELL,random=Core.randomFor(seed),cells=[],heights=[],phase=random()*Math.PI*2;
  for(let j=0;j<h;j++)for(let i=0;i<w;i++){
   const nx=(i+.5-w/2)/(w/2),nz=(j+.5-h/2)/(h/2),jitter=(noise(seed+919,i*.32,j*.32)-.5)*.14;let land=true;
   if(map.shape==='island')land=nx*nx+nz*nz<.92+jitter;
   if(map.shape==='peninsula')land=nx*nx/(.4+.55*(nz+1)/2)+nz*nz<1.04+jitter;
   if(map.shape==='bay')land=nx*nx+nz*nz<1.18+jitter&&!(nx>.24&&Math.hypot(nx-.78,nz-.28)<.49+jitter);
   // Keep a small teaching plaza and its first turns available in every generated preset.
   if(Math.abs(minX+(i+.5)*CELL)<=30&&Math.abs(minZ+(j+.5)*CELL)<=30)land=true;cells.push(land);
  }
  for(const edit of map.cellEdits)cells[edit.j*w+edit.i]=edit.land;
  const land=(i,j)=>i>=0&&j>=0&&i<w&&j<h&&cells[j*w+i];
  for(let j=0;j<=h;j++)for(let i=0;i<=w;i++){
   const nx=i/w,nz=j/h;let value=0;
   if(map.relief==='hills')value=.15+.6*noise(seed+173,nx*3.4,nz*3.4)+.2*noise(seed+903,nx*7,nz*7);
   if(map.relief==='ridge')value=.18+.65*Math.max(0,1-Math.abs(nx-.5-Math.sin(nz*5+phase)*.13)*2)+.12*noise(seed+71,nx*4,nz*4);
   if(map.relief==='terraces')value=Math.floor((.2+.7*noise(seed+37,nx*3,nz*3))*4)/4;
   heights.push(round(.8+map.elevation*value));
  }
  // Generated terrain keeps slopes gradual even in a small map at high relief strength.
  for(let pass=0;pass<3;pass++)for(const reverse of [false,true])for(let n=0;n<heights.length;n++){const index=reverse?heights.length-1-n:n,i=index%(w+1),j=Math.floor(index/(w+1));for(const other of [i>0?index-1:-1,i<w?index+1:-1,j>0?index-w-1:-1,j<h?index+w+1:-1])if(other>=0&&heights[index]>heights[other]+5.4)heights[index]=round(heights[other]+5.4);}
  for(const edit of map.heightEdits)heights[edit.j*(w+1)+edit.i]=edit.height;
  const eligible=new Map();for(let j=1;j<h;j++)for(let i=1;i<w;i++)if(land(i-1,j-1)&&land(i,j-1)&&land(i-1,j)&&land(i,j)){const x=minX+i*CELL,z=minZ+j*CELL;eligible.set(key(x,z),{id:key(x,z),x,z,y:heights[j*(w+1)+i]});}
  const spawn=eligible.get('0,0');if(!spawn)fail('MAP_SPAWN_REMOVED');
  // Select the connected land component containing the spawn, using coordinates rather than cell IDs downstream.
  const nodes=[],seen=new Set([spawn.id]),queue=[spawn];for(let n=0;n<queue.length;n++){const node=queue[n];nodes.push(node);for(const [dx,dz]of [[CELL,0],[0,CELL],[-CELL,0],[0,-CELL]]){const next=eligible.get(key(node.x+dx,node.z+dz));if(next&&!seen.has(next.id)){seen.add(next.id);queue.push(next);}}}
  const nodeById=new Map(nodes.map(n=>[n.id,n])),candidates=[];for(const node of nodes)for(const [dx,dz]of [[CELL,0],[0,CELL]]){const other=nodeById.get(key(node.x+dx,node.z+dz));if(other)candidates.push({id:edgeKey(node,other),from:node.id,to:other.id,a:{x:node.x,z:node.z},b:{x:other.x,z:other.z},width:6.4});}
  const selected=new Map(),union=new Map(nodes.map(n=>[n.id,n.id])),find=id=>{let current=id;while(union.get(current)!==current)current=union.get(current);while(union.get(id)!==id){const next=union.get(id);union.set(id,current);id=next;}return current;},add=edge=>{selected.set(edge.id,edge);const a=find(edge.from),b=find(edge.to);if(a!==b)union.set(a,b);};
  // Seeded edge order generates different connected streets; preserve only the small lesson core.
  for(const edge of candidates)if([edge.a,edge.b].every(p=>Math.abs(p.x)<=24&&Math.abs(p.z)<=24))add(edge);
  const ranked=candidates.map(edge=>({edge,rank:random()})).sort((a,b)=>a.rank-b.rank);for(const {edge}of ranked)if(find(edge.from)!==find(edge.to))add(edge);
  for(const edge of candidates){const horizontal=edge.a.z===edge.b.z,coordinate=horizontal?edge.a.z:edge.a.x,ring=Math.max(Math.abs(edge.a.x),Math.abs(edge.a.z));const chance=map.layout==='branches'?.055:map.layout==='loops'?.20:.46;if(random()<chance||(map.layout==='town'&&Math.abs(Math.round(coordinate/CELL))%3===0)||(map.layout==='loops'&&ring>=Math.min(w,h)*CELL*.28&&random()<.7))add(edge);}
  const segments=[...selected.values()].sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0),roadIndex=new Map(),adjacency=new Map(nodes.map(n=>[n.id,[]]));for(const segment of segments){adjacency.get(segment.from).push(segment);adjacency.get(segment.to).push(segment);for(let bz=Math.floor((Math.min(segment.a.z,segment.b.z)-3.2)/CELL);bz<=Math.floor((Math.max(segment.a.z,segment.b.z)+3.2)/CELL);bz++)for(let bx=Math.floor((Math.min(segment.a.x,segment.b.x)-3.2)/CELL);bx<=Math.floor((Math.max(segment.a.x,segment.b.x)+3.2)/CELL);bx++){const id=key(bx,bz);if(!roadIndex.has(id))roadIndex.set(id,[]);roadIndex.get(id).push(segment);}}
  const world={seed,generatorVersion:VERSION,map,bounds:{minX,minZ,maxX:minX+w*CELL,maxZ:minZ+h*CELL},terrain:{width:w,depth:h,cellSize:CELL,cells,heights},nodes,segments,nodeById,adjacency,roadIndex,spawn:{x:0,z:0},buildings:[],trees:[]};
  for(const edge of segments){const samples=12;for(let n=0;n<samples;n++){const a={x:edge.a.x+(edge.b.x-edge.a.x)*n/samples,z:edge.a.z+(edge.b.z-edge.a.z)*n/samples},b={x:edge.a.x+(edge.b.x-edge.a.x)*(n+1)/samples,z:edge.a.z+(edge.b.z-edge.a.z)*(n+1)/samples};if(Math.abs(heightAt(world,b.x,b.z)-heightAt(world,a.x,a.z))>MAX_GRADE+.001)fail('MAP_ROAD_TOO_STEEP');}}
  const palette=[0xc69780,0xc5b17c,0x91ada0,0xb0a2bd,0xd3a27a,0x95a9b9,0xb4b69a];for(let j=0;j<h;j++)for(let i=0;i<w;i++)if(cells[j*w+i]){
   const x=minX+(i+.5)*CELL,z=minZ+(j+.5)*CELL;if((x===6&&z===-18)||(x===-18&&z===-18)||(x===-6&&z===6))continue;
   const adjacent=nearby(world,x,z).some(edge=>pointDistance(x,z,edge.a,edge.b).distance<7),density=map.layout==='branches'?.36:.68;
   if(adjacent&&random()<density){const width=4.5+random()*.4,depth=4.5+random()*.4,baseY=Math.max(...[-1,1].flatMap(dx=>[-1,1].map(dz=>heightAt(world,x+dx*width/2,z+dz*depth/2))));world.buildings.push({x,z,width,depth,height:2.7+random()*3.3,color:palette[Math.floor(random()*palette.length)],baseY});}
   if(random()<.40){const tx=x+2.4,tz=z-2.4;world.trees.push({x:tx,z:tz,baseY:heightAt(world,tx,tz),scale:.65+random()*.25,color:0x789968});}
  }
  world.terrainHash=Core.fingerprint({seed,map,cells,heights,roads:segments});if(cache.size>=20)cache.delete(cache.keys().next().value);cache.set(cacheKey,world);return world;
 }
 return Object.freeze({VERSION,CELL,HALF_ROAD,MAX_GRADE,SHAPES,RELIEFS,LAYOUTS,defaults,normalize,generate,heightAt,onLand,walkable,canStep,path,pointDistance,edgeKey,closureCollision});
});
