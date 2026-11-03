(function(root,factory){const api=factory(typeof module==='object'&&module.exports?require('./core.js'):root.EduWorldCore);if(typeof module==='object'&&module.exports)module.exports=api;else root.EduMap=api;})(typeof globalThis!=='undefined'?globalThis:this,function(Core){
 'use strict';
 const VERSION='0.4.0',CELL=12,HALF_ROAD=3.05,MAX_GRADE=.55;
 const SHAPES={rectangle:'직사각형',island:'섬',peninsula:'반도',bay:'만이 있는 해안'};
 const RELIEFS={flat:'평지',hills:'완만한 언덕',ridge:'산등성이',terraces:'층이 있는 지형'};
 const LAYOUTS={town:'마을 길',branches:'갈래 길',loops:'순환 길'};
 const TERRAINS={standard:'기본 지형',river:'강 계곡형',coast:'해안형',arid:'건조형',glacial:'빙하형',karst:'카르스트형',volcanic:'화산형',structural:'구조형',icesheet:'빙상형',archipelago:'군도형',rias:'리아스 해안형',plains:'초원형'};
 const round=n=>Math.round(n*1000)/1000,key=(x,z)=>x+','+z;
 const fail=code=>{throw Error(code);},clamp=(n,a,b)=>Math.max(a,Math.min(b,n));
 function sampleCurve(a,b,controlPoints=[],samples=12){
  if(!Array.isArray(controlPoints)||controlPoints.length===0){
   const pts=[];for(let i=0;i<=samples;i++){const t=i/samples;pts.push({x:round(a.x+(b.x-a.x)*t),z:round(a.z+(b.z-a.z)*t)});}
   return pts;
  }
  const pts=[];
  if(controlPoints.length===1){
   const c=controlPoints[0];
   for(let i=0;i<=samples;i++){const t=i/samples,it=1-t;pts.push({x:round(it*it*a.x+2*it*t*c.x+t*t*b.x),z:round(it*it*a.z+2*it*t*c.z+t*t*b.z)});}
  }else{
   const c1=controlPoints[0],c2=controlPoints[1];
   for(let i=0;i<=samples;i++){const t=i/samples,it=1-t;pts.push({x:round(it*it*it*a.x+3*it*it*t*c1.x+3*it*t*t*c2.x+t*t*t*b.x),z:round(it*it*it*a.z+3*it*it*t*c1.z+3*it*t*t*c2.z+t*t*t*b.z)});}
  }
  return pts;
 }
 function defaults(){return {version:VERSION,width:20,depth:20,cellSize:CELL,shape:'island',terrain:'standard',relief:'hills',elevation:8,layout:'town',roadMode:'auto',buildMode:'town',cellEdits:[],heightEdits:[]};}
 function normalizeRoadGraph(graph, options={}){
  if(!graph||typeof graph!=='object')fail('ROAD_GRAPH_INVALID');
  if(graph.version!==1)fail('ROAD_GRAPH_INVALID');
  const minNodes = options.allowEmpty ? 0 : 1;
  if(!Array.isArray(graph.nodes)||graph.nodes.length<minNodes||graph.nodes.length>100)fail('ROAD_GRAPH_INVALID');
  if(!Array.isArray(graph.segments)||graph.segments.length>120)fail('ROAD_GRAPH_INVALID');
  const nodes=[],nodeIds=new Set();
  for(const n of graph.nodes){
   if(!n||typeof n.id!=='string'||!/^[A-Za-z0-9_-]{1,32}$/.test(n.id)||nodeIds.has(n.id))fail('ROAD_GRAPH_INVALID');
   if(!Number.isFinite(n.x)||!Number.isFinite(n.z))fail('ROAD_GRAPH_INVALID');
   nodeIds.add(n.id);nodes.push({id:n.id,x:round(n.x),z:round(n.z)});
  }
  nodes.sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
  const segments=[],segIds=new Set(),edgePairs=new Set();
  for(const s of graph.segments){
   if(!s||typeof s.id!=='string'||!/^[A-Za-z0-9_-]{1,40}$/.test(s.id)||segIds.has(s.id))fail('ROAD_GRAPH_INVALID');
   if(!nodeIds.has(s.from)||!nodeIds.has(s.to)||s.from===s.to)fail('ROAD_GRAPH_INVALID');
   const pair=[s.from,s.to].sort().join('|');
   if(edgePairs.has(pair))fail('ROAD_GRAPH_INVALID');
   edgePairs.add(pair);segIds.add(s.id);
   const width=s.width!==undefined?Number(s.width):6.4;
   if(!Number.isFinite(width)||width<4||width>12)fail('ROAD_GRAPH_INVALID');
   const fn=nodes.find(n=>n.id===s.from),tn=nodes.find(n=>n.id===s.to);
   if(fn&&tn&&fn.y!==undefined&&tn.y!==undefined){
    const len=Math.hypot(tn.x-fn.x,tn.z-fn.z);
    if(len>1e-4&&Math.abs(tn.y-fn.y)/len>MAX_GRADE+.002)fail('ROAD_TOO_STEEP');
   }
   const seg={id:s.id,from:s.from,to:s.to,width:round(width)};
   if(Array.isArray(s.controlPoints)&&s.controlPoints.length>0){
    if(s.controlPoints.length>2)fail('ROAD_GRAPH_INVALID');
    const cps=[];
    for(const cp of s.controlPoints){
     if(!cp||!Number.isFinite(cp.x)||!Number.isFinite(cp.z))fail('ROAD_GRAPH_INVALID');
     cps.push({x:round(cp.x),z:round(cp.z)});
    }
    seg.controlPoints=cps;
   }
   segments.push(seg);
  }
  segments.sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
  return {version:1,nodes,segments};
 }
 function normalizeRoadGraphV2(graph, options={}){
  if(!graph||typeof graph!=='object')fail('ROAD_GRAPH_INVALID');
  if(graph.version!==2)fail('ROAD_GRAPH_INVALID');
  const minNodes = options.allowEmpty ? 0 : 0; // v2 can have 0 nodes in empty road network
  if(!Array.isArray(graph.nodes)||graph.nodes.length<minNodes||graph.nodes.length>100)fail('ROAD_GRAPH_INVALID');
  if(!Array.isArray(graph.segments)||graph.segments.length>120)fail('ROAD_GRAPH_INVALID');
  const nodes=[],nodeIds=new Set();
  for(const n of graph.nodes){
   if(!n||typeof n.id!=='string'||!/^[A-Za-z0-9_-]{1,32}$/.test(n.id)||nodeIds.has(n.id))fail('ROAD_GRAPH_INVALID');
   if(!Number.isFinite(n.x)||!Number.isFinite(n.z))fail('ROAD_GRAPH_INVALID');
   nodeIds.add(n.id);
   const nodeItem={id:n.id,x:round(n.x),z:round(n.z)};
   if(Number.isFinite(n.y))nodeItem.y=round(n.y);
   nodes.push(nodeItem);
  }
  nodes.sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
  const segments=[],segIds=new Set(),edgePairs=new Set();
  for(const s of graph.segments){
   if(!s||typeof s.id!=='string'||!/^[A-Za-z0-9_-]{1,40}$/.test(s.id)||segIds.has(s.id))fail('ROAD_GRAPH_INVALID');
   if(!nodeIds.has(s.from)||!nodeIds.has(s.to)||s.from===s.to)fail('ROAD_GRAPH_INVALID');
   const pair=[s.from,s.to].sort().join('|');
   if(edgePairs.has(pair))fail('ROAD_GRAPH_INVALID');
   edgePairs.add(pair);segIds.add(s.id);
   const width=s.width!==undefined?Number(s.width):6.4;
   if(!Number.isFinite(width)||width<4||width>12)fail('ROAD_GRAPH_INVALID');
   const fn=nodes.find(n=>n.id===s.from),tn=nodes.find(n=>n.id===s.to);
   if(fn&&tn&&fn.y!==undefined&&tn.y!==undefined){
    const len=Math.hypot(tn.x-fn.x,tn.z-fn.z);
    if(len>1e-4&&Math.abs(tn.y-fn.y)/len>MAX_GRADE+.002)fail('ROAD_TOO_STEEP');
   }
   const seg={id:s.id,from:s.from,to:s.to,width:round(width)};
   seg.type=['ground','bridge','ramp'].includes(s.type)?s.type:'ground';
   if(s.heightProfile&&Number.isFinite(s.heightProfile.fromY)&&Number.isFinite(s.heightProfile.toY)){
    seg.heightProfile={fromY:round(s.heightProfile.fromY),toY:round(s.heightProfile.toY)};
   }
   if(Array.isArray(s.controlPoints)&&s.controlPoints.length>0){
    if(s.controlPoints.length>2)fail('ROAD_GRAPH_INVALID');
    const cps=[];
    for(const cp of s.controlPoints){
     if(!cp||!Number.isFinite(cp.x)||!Number.isFinite(cp.z))fail('ROAD_GRAPH_INVALID');
     cps.push({x:round(cp.x),z:round(cp.z)});
    }
    seg.controlPoints=cps;
   }
   segments.push(seg);
  }
  segments.sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
  return {version:2,nodes,segments};
 }
 function normalize(input){
  if(!input||input.version!==VERSION||input.cellSize!==CELL)fail('MAP_VERSION');
  if(!Number.isInteger(input.width)||!Number.isInteger(input.depth)||input.width<6||input.depth<6||input.width>20||input.depth>20)fail('MAP_SIZE');
  const preset=input.terrain??'standard';
  if(!Object.hasOwn(SHAPES,input.shape)||!Object.hasOwn(RELIEFS,input.relief)||!Object.hasOwn(LAYOUTS,input.layout)||!Object.hasOwn(TERRAINS,preset)||!Number.isFinite(input.elevation)||input.elevation<0||input.elevation>24)fail('MAP_SETTINGS');
  const buildMode=input.buildMode==='nature'?'nature':'town';
  let roadMode=input.roadMode==='manual'?'manual':'auto';
  if(buildMode==='nature'&&!input.roadMode)roadMode='manual';
  const map={version:VERSION,width:input.width,depth:input.depth,cellSize:CELL,shape:input.shape,terrain:preset,relief:input.relief,elevation:round(input.elevation),layout:input.layout,roadMode,buildMode,cellEdits:[],heightEdits:[]};
  if(roadMode==='manual'){
   const rawGraph=input.roadGraph||(buildMode==='nature'?{version:2,nodes:[],segments:[]}:null);
   if(rawGraph){
    map.roadGraph=rawGraph.version===2?normalizeRoadGraphV2(rawGraph):normalizeRoadGraph(rawGraph);
    const minX=-Math.floor(map.width/2)*CELL,minZ=-Math.floor(map.depth/2)*CELL,maxX=minX+map.width*CELL,maxZ=minZ+map.depth*CELL;
    const inBounds=p=>p.x>=minX&&p.x<=maxX&&p.z>=minZ&&p.z<=maxZ;
    if(map.roadGraph.nodes.some(n=>!inBounds(n)))fail('ROAD_NODE_OUT_OF_BOUNDS');
    for(const segment of map.roadGraph.segments)if(segment.controlPoints?.some(p=>!inBounds(p)))fail('ROAD_CONTROL_OUT_OF_BOUNDS');
   }
  }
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
 function polylineDistance(x,z,points){let best=Infinity;for(let n=0;n+1<points.length;n++){const d=pointDistance(x,z,points[n],points[n+1]).distance;if(d<best)best=d;}return best;}
 function signedPolylineDistance(x,z,points){let best=Infinity,sign=1;for(let n=0;n+1<points.length;n++){const a=points[n],b=points[n+1],dx=b.x-a.x,dz=b.z-a.z,l=dx*dx+dz*dz,t=l?clamp(((x-a.x)*dx+(z-a.z)*dz)/l,0,1):0,d=Math.hypot(x-a.x-dx*t,z-a.z-dz*t);if(d<best){best=d;sign=(x-a.x)*dz-(z-a.z)*dx>=0?1:-1;}}return sign*best;}
 function presetPolyline(seed,random,w,h,minX,minZ,minLateral){
  const vertical=random()<.5,options=[];
  for(let k=0;k<=(vertical?w:h);k++){const c=vertical?minX+k*CELL:minZ+k*CELL;if(Math.abs(c)>=minLateral)options.push(c);}
  const lateral=options.length?options[Math.floor(random()*options.length)]:(vertical?minX+w*CELL/2:minZ+h*CELL/2),sign=lateral>=0?1:-1,amplitude=5+random()*5,points=[];
  for(let s=0;s<=(vertical?h:w)+2;s++){const t=(vertical?minZ:minX)+(s-1)*CELL,wobble=(noise(seed+647,t*.05,3.7)-.5)*2*amplitude,off=sign*Math.max(minLateral,Math.abs(lateral+wobble));points.push(vertical?{x:round(off),z:round(t)}:{x:round(t),z:round(off)});}
  return points;
 }
 function groundStyle(preset,height){
  if(preset==='arid')return {hue:38-Math.min(height*.8,12),sat:34,light:60+height*.8};
  if(preset==='glacial')return height>=10?{hue:205,sat:8,light:91}:{hue:165-height*1.2,sat:10,light:60+height*.9};
  if(preset==='karst')return {hue:95-height,sat:11,light:68+height*.55};
  if(preset==='volcanic')return {hue:16,sat:16,light:26+Math.min(height,18)*1.5};
  if(preset==='structural')return {hue:55-height*.8,sat:20,light:54+height*.9};
  if(preset==='icesheet')return height>=7?{hue:205,sat:8,light:93}:{hue:195,sat:12,light:74+Math.min(height,8)*1.2};
  if(preset==='archipelago')return {hue:100-height,sat:26,light:64+height*.8};
  if(preset==='plains')return {hue:70-height*.6,sat:28,light:64+height*.7};
  return null;
 }
 function waterAt(areas,x,z){
  if(!areas)return false;
  for(const river of areas.rivers||[])if(polylineDistance(x,z,river.points)<=river.width/2)return true;
  for(const lake of areas.lakes||[]){
   const dx=x-lake.x,dz=z-lake.z,d=Math.hypot(dx,dz);
   if(lake.shape==='oxbow'){if(d>=lake.radius*.5&&d<=lake.radius){const center=(lake.rotation||0)*Math.PI/180;let delta=Math.abs(Math.atan2(dz,dx)-center);delta=Math.min(delta,Math.PI*2-delta);if(delta<=Math.PI*5/9)return true;}}
   else if(d<=lake.radius)return true;
  }
  return false;
 }
 function inWater(world,x,z){return world.water?waterAt(world.water,x,z):false;}
 function distanceToWater(world,x,z){if(!world.terrain)return Infinity;const {width:w,depth:h}=world.terrain;let best=Infinity;for(let j=0;j<h;j++)for(let i=0;i<w;i++){if(world.terrain.cells[j*w+i])continue;const d=Math.hypot(world.bounds.minX+(i+.5)*CELL-x,world.bounds.minZ+(j+.5)*CELL-z);if(d<best)best=d;}return best;}
 function attachSeafloor(world,config){
  if(!config||config.version!==1){world.seafloor=null;return world;}
  const spots=Array.isArray(config.spots)?config.spots:[];
  world.seafloor={maxDepth:config.maxDepth,contourInterval:config.contourInterval,spots};
  return world;
}
function seafloorDepthAt(world,x,z){
  // Deterministic depth field over water only: deeper away from land, shaped by
  // teacher-placed spots. Surface walking never reads this.
  if(!world||!world.seafloor||!world.terrain)return null;
  if(onLand(world,x,z))return null;
  const cfg=world.seafloor,maxDepth=cfg.maxDepth;
  let depth=Math.min(maxDepth,2+distanceToWater(world,x,z)*.3);
  for(const spot of cfg.spots){
    const d=Math.hypot(spot.x-x,spot.z-z);
    if(d>=spot.radius)continue;
    const t=1-d/spot.radius,smooth=t*t*(3-2*t);
    depth=Math.max(depth,depth+(spot.depth-depth)*smooth);
  }
  return Math.round(depth*100)/100;
}
function attachWater(world,areas){
  const rivers=areas?.rivers||(world.generatedRiver?[{generated:true,points:world.generatedRiver.points,width:world.generatedRiver.width}]:[]),lakes=areas?.lakes||[];
  const water={rivers,lakes};world.water=water;
  const blocked=new Set();
  if(rivers.length||lakes.length)for(const edge of world.segments){
   const pts=edge.points||[edge.a,edge.b];
   if(pts.length>2){for(const pt of pts){if(waterAt(water,pt.x,pt.z)){blocked.add(edge.id);break;}}}
   else for(let n=0;n<=12;n++){if(waterAt(water,edge.a.x+(edge.b.x-edge.a.x)*n/12,edge.a.z+(edge.b.z-edge.a.z)*n/12)){blocked.add(edge.id);break;}}
  }
  world.waterSegments=blocked;return world;
 }
 function braidedRivers(feature,seed){
  const [a,b]=feature.points,random=Core.randomFor((seed^0x3ad2b)^Math.imul(Math.abs(a.x)*31+1,Math.abs(a.z)*17+1)),length=Math.hypot(b.x-a.x,b.z-a.z);
  if(length<1e-6)return [];
  const dx=(b.x-a.x)/length,dz=(b.z-a.z)/length,branches=feature.branches||3,width=feature.width||8,center=[];
  for(let n=0;n<=12;n++){const t=n/12,wobble=(noise(seed+471,a.x+dx*length*t,a.z+dz*length*t)-.5)*8;center.push({x:round(a.x+dx*length*t-dz*wobble),z:round(a.z+dz*length*t+dx*wobble)});}
  const spread=Math.min(34,Math.max(14,length*.16)),rivers=[];
  for(let k=0;k<branches;k++){
   const lane=branches>1?(k/(branches-1)-.5)*2:0,laneOffset=lane*(width/2+spread*(k%2?1:.6)),points=[];
   for(let n=0;n<=12;n++){
    const t=n/12,taper=Math.sin(t*Math.PI),off=laneOffset*taper*(.5+.5*Math.sin(t*Math.PI*2+k*1.7)),cx=a.x+dx*length*t,cz=a.z+dz*length*t;
    points.push({x:round(cx-dz*off),z:round(cz+dx*off)});
   }
   rivers.push({points,width:round(width*(1-Math.abs(lane)*.4))});
  }
  return rivers;
 }
 function edgeDistance(x,z,edge){return edge.points&&edge.points.length>2?polylineDistance(x,z,edge.points):pointDistance(x,z,edge.a,edge.b).distance;}
 function edgeHalfRoad(edge){return edge.width?edge.width/2-.15:HALF_ROAD;}
 function nearby(world,x,z){const bins=world.roadIndex;if(!bins)return world.segments;return bins.get(key(Math.floor(x/CELL),Math.floor(z/CELL)))||[];}
 function closed(segment,closures){return closures.some(edge=>edgeKey(edge.a,edge.b)===segment.id||edgeKey(edge.a,edge.b)===edgeKey(segment.a,segment.b));}
 function closureCollision(x,z,closures){return closures.some(edge=>{const a=edge.a,b=edge.b,mid={x:(a.x+b.x)/2,z:(a.z+b.z)/2},length=Math.hypot(b.x-a.x,b.z-a.z),along=length?((x-mid.x)*(b.x-a.x)+(z-mid.z)*(b.z-a.z))/length:0,across=length?Math.abs((x-mid.x)*(b.z-a.z)-(z-mid.z)*(b.x-a.x))/length:0;return Math.abs(along)<3.8&&across<3.15;});}

 function edgeElevation(world,edge,x,z){
  if(edge.type==='bridge'||edge.type==='ramp'){
   const pts=edge.points||[edge.a,edge.b];
   if(pts.length>=2){
    let bestDist=Infinity,bestY=pts[0].y??heightAt(world,pts[0].x,pts[0].z);
    for(let i=0;i+1<pts.length;i++){
     const a=pts[i],b=pts[i+1],pd=pointDistance(x,z,a,b);
     if(pd.distance<bestDist){
      bestDist=pd.distance;
      const ay=a.y!==undefined?a.y:(edge.heightProfile?edge.heightProfile.fromY+(edge.heightProfile.toY-edge.heightProfile.fromY)*(i/(pts.length-1)):heightAt(world,a.x,a.z));
      const by=b.y!==undefined?b.y:(edge.heightProfile?edge.heightProfile.fromY+(edge.heightProfile.toY-edge.heightProfile.fromY)*((i+1)/(pts.length-1)):heightAt(world,b.x,b.z));
      bestY=round(ay+(by-ay)*pd.t);
     }
    }
    return bestY;
   }
   const fn=world.nodeById?.get(edge.from),tn=world.nodeById?.get(edge.to);
   const fromY=edge.heightProfile?.fromY??fn?.y??heightAt(world,edge.a.x,edge.a.z);
   const toY=edge.heightProfile?.toY??tn?.y??heightAt(world,edge.b.x,edge.b.z);
   const pd=pointDistance(x,z,edge.a,edge.b);
   return round(fromY+(toY-fromY)*pd.t);
  }
  return heightAt(world,x,z);
 }

 function roadSurfaceAt(world,x,z,currentY=null,closures=[]){
  if(!Number.isFinite(x)||!Number.isFinite(z))return null;
  const edges=nearby(world,x,z);
  const candidates=[];
  for(const edge of edges){
   if(closed(edge,closures))continue;
   if(edgeDistance(x,z,edge)>edgeHalfRoad(edge))continue;
   const isBridge=edge.type==='bridge'||edge.type==='ramp';
   if(!isBridge){
    if(!onLand(world,x,z)||inWater(world,x,z)||closureCollision(x,z,closures))continue;
   }else{
    if(x<world.bounds.minX||x>world.bounds.maxX||z<world.bounds.minZ||z>world.bounds.maxZ)continue;
   }
   const elev=edgeElevation(world,edge,x,z);
   candidates.push({edge,height:elev,type:edge.type||'ground',surfaceId:edge.id});
  }
  if(!candidates.length)return null;
  if(currentY!==null&&Number.isFinite(currentY)){
   candidates.sort((a,b)=>Math.abs(a.height-currentY)-Math.abs(b.height-currentY));
   if(Math.abs(candidates[0].height-currentY)<=3.5)return candidates[0];
  }
  return candidates.sort((a,b)=>a.height-b.height)[0];
 }

 function walkable(world,x,z,closures=[],currentY=null){
  if(!Number.isFinite(x)||!Number.isFinite(z))return false;
  const surface=roadSurfaceAt(world,x,z,currentY,closures);
  if(surface)return true;
  return onLand(world,x,z)&&!inWater(world,x,z)&&!closureCollision(x,z,closures)&&nearby(world,x,z).some(edge=>edgeDistance(x,z,edge)<=edgeHalfRoad(edge));
 }

 function canStep(world,from,to,closures=[]){
  const fromSurface=roadSurfaceAt(world,from.x,from.z,from.y??null,closures);
  const toSurface=roadSurfaceAt(world,to.x,to.z,fromSurface?.height??from.y??null,closures);
  const fromY=fromSurface?.height??from.y??heightAt(world,from.x,from.z);
  const toY=toSurface?.height??heightAt(world,to.x,to.z);
  if(!walkable(world,to.x,to.z,closures,fromY))return false;
  const distance=Math.hypot(to.x-from.x,to.z-from.z);
  return distance<1e-8||Math.abs(toY-fromY)<=distance*MAX_GRADE+.002;
 }

 function path(world,from,to,closures=[]){
  if(!walkable(world,from.x,from.z,closures,from.y??null)||!walkable(world,to.x,to.z,closures,to.y??null))return null;
  const blocked=edge=>{
   if(closed(edge,closures))return true;
   if(edge.type==='bridge'||edge.type==='ramp')return false;
   return world.waterSegments?.has(edge.id)===true;
  };
  const connectors=point=>nearby(world,point.x,point.z).filter(edge=>{
   if(blocked(edge))return false;
   if(edgeDistance(point.x,point.z,edge)>edgeHalfRoad(edge))return false;
   if(Number.isFinite(point.y)){
    const elev=edgeElevation(world,edge,point.x,point.z);
    if(Math.abs(elev-point.y)>1.5)return false;
   }
   return true;
  });
  const starts=connectors(from),ends=connectors(to);if(!starts.length||!ends.length)return null;
  const endIds=new Set(ends.flatMap(e=>[e.from,e.to])),queue=[],parent=new Map();for(const e of starts)for(const id of [e.from,e.to])if(!parent.has(id)){queue.push(id);parent.set(id,null);}
  for(let n=0;n<queue.length;n++){
   const id=queue[n];
   if(endIds.has(id)){
    const route=[];let cursor=id;
    while(cursor!==null){
     const prev=parent.get(cursor);
     const node=world.nodeById.get(cursor);
     if(!prev){route.unshift({x:node.x,y:node.y!==undefined?node.y:heightAt(world,node.x,node.z),z:node.z});break;}
     const edge=prev.edge;
     if(edge&&edge.points&&edge.points.length>2){
      const pts=edge.points;
      if(prev.from===edge.from){for(let k=pts.length-1;k>=1;k--)route.unshift({x:pts[k].x,y:pts[k].y!==undefined?pts[k].y:heightAt(world,pts[k].x,pts[k].z),z:pts[k].z});}
      else{for(let k=0;k<pts.length-1;k++)route.unshift({x:pts[k].x,y:pts[k].y!==undefined?pts[k].y:heightAt(world,pts[k].x,pts[k].z),z:pts[k].z});}
     }else{route.unshift({x:node.x,y:node.y!==undefined?node.y:heightAt(world,node.x,node.z),z:node.z});}
     cursor=prev.from;
    }
    return [from,...route,to].map(p=>({x:p.x,y:p.y!==undefined?p.y:heightAt(world,p.x,p.z),z:p.z}));
   }
   for(const edge of world.adjacency.get(id)||[]){if(blocked(edge))continue;const next=edge.from===id?edge.to:edge.from;if(!parent.has(next)){parent.set(next,{from:id,edge});queue.push(next);}}
  }
  return null;
 }
 function coastProfile(seed,w,h){
  const side=Math.floor(noise(seed+557,.13,.7)*4)%4,alongExtent=(side<2?w:h)*CELL/2,room=Math.max(0,alongExtent-52);
  return {side,base:Math.min(40+(room?noise(seed+559,.3,.3)*room:0),Math.max(40,alongExtent-12))};
 }
 const cache=new Map();
 function generate(seedValue,input){
  const seed=Core.parseSeed(seedValue),map=normalize(input),cacheKey=seed+':'+JSON.stringify(map);if(cache.has(cacheKey))return cache.get(cacheKey);
  const {width:w,depth:h}=map,minX=-Math.floor(w/2)*CELL,minZ=-Math.floor(h/2)*CELL,random=Core.randomFor(seed),cells=[],heights=[],phase=random()*Math.PI*2;
  const coast=map.terrain==='coast'?coastProfile(seed,w,h):null,rias=map.terrain==='rias',archipelago=map.terrain==='archipelago'?3+Math.floor(Core.randomFor(seed^0x51ed270b)()*3):0;
  const islands=[];
  if(archipelago){
   islands.push({x:0,z:0,r:34});
   const scattered=Core.randomFor(seed^0x2b992dd5);
   for(let n=1;n<archipelago;n++){
    const angle=scattered()*Math.PI*2,distance=52+scattered()*(Math.min(w,h)*CELL/2-52);
    islands.push({x:Math.round(Math.cos(angle)*distance),z:Math.round(Math.sin(angle)*distance),r:22+scattered()*16});
   }
  }
  for(let j=0;j<h;j++)for(let i=0;i<w;i++){
   const cx=minX+(i+.5)*CELL,cz=minZ+(j+.5)*CELL,nx=(i+.5-w/2)/(w/2),nz=(j+.5-h/2)/(h/2),jitter=(noise(seed+919,i*.32,j*.32)-.5)*.14;let land=true;
   if(map.shape==='island')land=nx*nx+nz*nz<.92+jitter;
   if(map.shape==='peninsula')land=nx*nx/(.4+.55*(nz+1)/2)+nz*nz<1.04+jitter;
   if(map.shape==='bay')land=nx*nx+nz*nz<1.18+jitter&&!(nx>.24&&Math.hypot(nx-.78,nz-.28)<.49+jitter);
   if(archipelago)land=islands.some(island=>Math.hypot(cx-island.x,cz-island.z)<island.r+(noise(seed+733,cx*.06,cz*.06)-.5)*10);
   if(coast){const along=coast.side<2?cx:cz,across=coast.side<2?j:i,threshold=coast.base+(noise(seed+561,across*.37,coast.side*1.3)-.5)*16,keepLow=coast.side===0||coast.side===2;land=land&&(keepLow?along<threshold:along>-threshold);}
   if(rias){const threshold=80+(noise(seed+563,j*.21,.5)*2-1)*44;land=land&&cx<threshold;}
   if(Math.abs(cx)<=30&&Math.abs(cz)<=30)land=true;cells.push(land);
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
  const relax=()=>{for(let pass=0;pass<3;pass++)for(const reverse of [false,true])for(let n=0;n<heights.length;n++){const index=reverse?heights.length-1-n:n,i=index%(w+1),j=Math.floor(index/(w+1));for(const other of [i>0?index-1:-1,i<w?index+1:-1,j>0?index-w-1:-1,j<h?index+w+1:-1])if(other>=0&&heights[index]>heights[other]+5.4)heights[index]=round(heights[other]+5.4);}};
  relax();
  let generatedRiver=null,wadis=null;
  if(map.terrain==='river'){
   const points=presetPolyline(seed,random,w,h,minX,minZ,36);
   generatedRiver={points,width:7};
   for(let j=0;j<=h;j++)for(let i=0;i<=w;i++){const d=polylineDistance(minX+i*CELL,minZ+j*CELL,points);if(d<28){const index=j*(w+1)+i;heights[index]=round(Math.max(.15,heights[index]-4.6*Math.pow(1-d/28,1.5)));}}
   relax();
  }
  if(map.terrain==='arid'){
   const points=presetPolyline(seed,random,w,h,minX,minZ,36);
   wadis=[{points,width:14}];
   for(let j=0;j<=h;j++)for(let i=0;i<=w;i++){const d=polylineDistance(minX+i*CELL,minZ+j*CELL,points);if(d<14){const index=j*(w+1)+i;heights[index]=round(Math.max(.15,heights[index]-2*Math.pow(1-d/14,1.2)));}}
   for(let n=0;n<heights.length;n++){const i=n%(w+1),j=Math.floor(n/(w+1));heights[n]=round(heights[n]+1.3*(noise(seed+811,i*.6,j*.6)-.5)*2);}
   relax();
  }
  if(map.terrain==='glacial'){
   const points=presetPolyline(seed,random,w,h,minX,minZ,42);
   generatedRiver={points,width:3};
   for(let j=0;j<=h;j++)for(let i=0;i<=w;i++){const d=polylineDistance(minX+i*CELL,minZ+j*CELL,points);let delta=0;
    if(d<30)delta-=5*Math.pow(1-d/30,1.5);
    if(d>=14&&d<=30)delta+=1.6*(1-Math.pow((d-22)/8,2));
    if(delta){const index=j*(w+1)+i;heights[index]=round(Math.max(.15,heights[index]+delta));}}
   relax();
  }
  if(map.terrain==='karst'){
   const count=4+Math.floor(random()*3);
   for(let n=0;n<count;n++){
    const angle=random()*Math.PI*2,distance=42+random()*36,r=10+random()*7,x=clamp(Math.round(Math.cos(angle)*distance),minX+12,minX+w*CELL-12),z=clamp(Math.round(Math.sin(angle)*distance),minZ+12,minZ+h*CELL-12);
    for(let j=0;j<=h;j++)for(let i=0;i<=w;i++){const d=Math.hypot(minX+i*CELL-x,minZ+j*CELL-z);if(d<r){const index=j*(w+1)+i;heights[index]=round(Math.max(.15,heights[index]-2.2*(1-Math.pow(d/r,2))));}}
   }
   relax();
  }
  if(map.terrain==='volcanic'){
   const spots=[];
   for(let cx=-96;cx<=96;cx+=12)for(let cz=-96;cz<=96;cz+=12)if(Math.hypot(cx,cz)>=66&&cx>=minX+18&&cx<=minX+w*CELL-18&&cz>=minZ+18&&cz<=minZ+h*CELL-18)spots.push({x:cx,z:cz});
   const spot=spots.length?spots[Math.floor(random()*spots.length)]:{x:minX+w*CELL-18,z:minZ+h*CELL-18},radius=44+random()*12,peak=round(radius*.27),crater=radius*.32;
   for(let j=0;j<=h;j++)for(let i=0;i<=w;i++){const d=Math.hypot(minX+i*CELL-spot.x,minZ+j*CELL-spot.z);let rise=d<radius?peak*Math.pow(1-d/radius,1.5):0;
    if(d<crater)rise=peak*Math.pow(1-crater/radius,1.5)-2.6*(1-d/crater);
    if(rise){const index=j*(w+1)+i;heights[index]=round(heights[index]+rise);}}
   relax();
  }
  if(map.terrain==='structural'){
   const points=presetPolyline(seed,random,w,h,minX,minZ,36),band=12;
   for(let j=0;j<=h;j++)for(let i=0;i<=w;i++){const sd=signedPolylineDistance(minX+i*CELL,minZ+j*CELL,points);
    if(sd>-band&&sd<band){const t=(sd+band)/(band*2);heights[j*(w+1)+i]=round(heights[j*(w+1)+i]+6.5*t*t*(3-2*t));}}
   relax();
  }
  if(map.terrain==='icesheet'||map.terrain==='plains'){
   let mean=0;for(const value of heights)mean+=value;mean/=heights.length;
   const factor=map.terrain==='icesheet'?.4:.3;
   for(let n=0;n<heights.length;n++)heights[n]=round(mean+(heights[n]-mean)*factor);
   if(map.terrain==='icesheet')for(let n=0;n<heights.length;n++){const i=n%(w+1),j=Math.floor(n/(w+1));heights[n]=round(heights[n]+.8*(noise(seed+821,i*.5,j*.5)-.5)*2);}
   relax();
  }
  for(const edit of map.heightEdits)heights[edit.j*(w+1)+edit.i]=edit.height;
  let nodes,nodeById,segments=[],adjacency=new Map(),roadIndex=new Map();
  if(map.roadMode==='manual'&&map.roadGraph){
   nodes=map.roadGraph.nodes.map(n=>({id:n.id,x:n.x,z:n.z,y:n.y!==undefined?n.y:round(heights[Math.round((n.z-minZ)/CELL)*(w+1)+Math.round((n.x-minX)/CELL)]||0)}));
   nodeById=new Map(nodes.map(n=>[n.id,n]));
   for(const s of map.roadGraph.segments){
    const fn=nodeById.get(s.from),tn=nodeById.get(s.to);
    if(!fn||!tn)fail('ROAD_SEGMENT_INVALID');
    const a={x:fn.x,z:fn.z,y:fn.y},b={x:tn.x,z:tn.z,y:tn.y};
    const controlPath=[a,...(s.controlPoints||[]),b];let estimate=0;for(let i=0;i+1<controlPath.length;i++)estimate+=Math.hypot(controlPath[i+1].x-controlPath[i].x,controlPath[i+1].z-controlPath[i].z);
    const count=Math.max(12,Math.min(240,Math.ceil(estimate/3)));
    const pts=sampleCurve(a,b,s.controlPoints,count);
    const fromY=s.heightProfile?.fromY??fn.y??0,toY=s.heightProfile?.toY??tn.y??0;
    for(let i=0;i<pts.length;i++){
     const t=i/(pts.length-1);
     pts[i].y=s.type==='bridge'||s.type==='ramp'?round(fromY+(toY-fromY)*t):round(heightAt({bounds:{minX,minZ,maxX:minX+w*CELL,maxZ:minZ+h*CELL},terrain:{width:w,depth:h,cellSize:CELL,cells,heights}},pts[i].x,pts[i].z));
    }
    segments.push({id:s.id,from:s.from,to:s.to,a,b,width:s.width||6.4,points:pts,controlPoints:s.controlPoints||[],type:s.type||'ground',heightProfile:s.heightProfile||null});
   }
   for(const n of nodes)adjacency.set(n.id,[]);
   for(const segment of segments){
    adjacency.get(segment.from).push(segment);
    adjacency.get(segment.to).push(segment);
    const minBx=Math.min(...segment.points.map(p=>p.x))-(segment.width||6.4)/2;
    const maxBx=Math.max(...segment.points.map(p=>p.x))+(segment.width||6.4)/2;
    const minBz=Math.min(...segment.points.map(p=>p.z))-(segment.width||6.4)/2;
    const maxBz=Math.max(...segment.points.map(p=>p.z))+(segment.width||6.4)/2;
    for(let bz=Math.floor(minBz/CELL);bz<=Math.floor(maxBz/CELL);bz++)for(let bx=Math.floor(minBx/CELL);bx<=Math.floor(maxBx/CELL);bx++){
     const id=key(bx,bz);if(!roadIndex.has(id))roadIndex.set(id,[]);roadIndex.get(id).push(segment);
    }
   }
  }else{
   const eligible=new Map();for(let j=1;j<h;j++)for(let i=1;i<w;i++)if(land(i-1,j-1)&&land(i,j-1)&&land(i-1,j)&&land(i,j)){const x=minX+i*CELL,z=minZ+j*CELL;eligible.set(key(x,z),{id:key(x,z),x,z,y:heights[j*(w+1)+i]});}
   const spawn=eligible.get('0,0');if(!spawn)fail('MAP_SPAWN_REMOVED');
   nodes=[];const seen=new Set([spawn.id]),queue=[spawn];for(let n=0;n<queue.length;n++){const node=queue[n];nodes.push(node);for(const [dx,dz]of [[CELL,0],[0,CELL],[-CELL,0],[0,-CELL]]){const next=eligible.get(key(node.x+dx,node.z+dz));if(next&&!seen.has(next.id)){seen.add(next.id);queue.push(next);}}}
   nodeById=new Map(nodes.map(n=>[n.id,n]));const candidates=[];const riverClear=point=>!generatedRiver||polylineDistance(point.x,point.z,generatedRiver.points)>generatedRiver.width/2+1.5;
   for(const node of nodes)for(const [dx,dz]of [[CELL,0],[0,CELL]]){const other=nodeById.get(key(node.x+dx,node.z+dz));if(other&&[0,1/6,2/6,3/6,4/6,5/6,1].every(t=>riverClear({x:node.x+(other.x-node.x)*t,z:node.z+(other.z-node.z)*t})))candidates.push({id:edgeKey(node,other),from:node.id,to:other.id,a:{x:node.x,z:node.z},b:{x:other.x,z:other.z},width:6.4});}
   const selected=new Map(),union=new Map(nodes.map(n=>[n.id,n.id])),find=id=>{let current=id;while(union.get(current)!==current)current=union.get(current);while(union.get(id)!==id){const next=union.get(id);union.set(id,current);id=next;}return current;},add=edge=>{selected.set(edge.id,edge);const a=find(edge.from),b=find(edge.to);if(a!==b)union.set(a,b);};
   for(const edge of candidates)if([edge.a,edge.b].every(p=>Math.abs(p.x)<=24&&Math.abs(p.z)<=24))add(edge);
   const ranked=candidates.map(edge=>({edge,rank:random()})).sort((a,b)=>a.rank-b.rank);for(const {edge}of ranked)if(find(edge.from)!==find(edge.to))add(edge);
   for(const edge of candidates){const horizontal=edge.a.z===edge.b.z,coordinate=horizontal?edge.a.z:edge.a.x,ring=Math.max(Math.abs(edge.a.x),Math.abs(edge.a.z));const chance=map.layout==='branches'?.055:map.layout==='loops'?.20:.46;if(random()<chance||(map.layout==='town'&&Math.abs(Math.round(coordinate/CELL))%3===0)||(map.layout==='loops'&&ring>=Math.min(w,h)*CELL*.28&&random()<.7))add(edge);}
   segments=[...selected.values()].sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
   adjacency=new Map(nodes.map(n=>[n.id,[]]));
   for(const segment of segments){adjacency.get(segment.from).push(segment);adjacency.get(segment.to).push(segment);for(let bz=Math.floor((Math.min(segment.a.z,segment.b.z)-3.2)/CELL);bz<=Math.floor((Math.max(segment.a.z,segment.b.z)+3.2)/CELL);bz++)for(let bx=Math.floor((Math.min(segment.a.x,segment.b.x)-3.2)/CELL);bx<=Math.floor((Math.max(segment.a.x,segment.b.x)+3.2)/CELL);bx++){const id=key(bx,bz);if(!roadIndex.has(id))roadIndex.set(id,[]);roadIndex.get(id).push(segment);}}
  }
  const world={seed,generatorVersion:VERSION,map,bounds:{minX,minZ,maxX:minX+w*CELL,maxZ:minZ+h*CELL},terrain:{width:w,depth:h,cellSize:CELL,cells,heights},nodes,segments,nodeById,adjacency,roadIndex,spawn:{x:0,z:0},buildings:[],trees:[]};
  if(wadis)world.wadis=wadis;
  if(generatedRiver){world.generatedRiver=generatedRiver;world.water={rivers:[{generated:true,points:generatedRiver.points,width:generatedRiver.width}],lakes:[]};}
  if(map.roadMode==='manual'&&map.roadGraph){
   for(const node of nodes){
    if(node.y===undefined||node.y<=heightAt(world,node.x,node.z)+.25){
     if(!onLand(world,node.x,node.z))fail('ROAD_NODE_OFF_LAND');
     if(inWater(world,node.x,node.z))fail('ROAD_NODE_IN_WATER');
    }
   }
   for(const edge of segments){
    const isBridge=edge.type==='bridge'||edge.type==='ramp';
    const pts=edge.points;
    for(let n=0;n<pts.length;n++){
     const p=pts[n];
     if(!isBridge){
      if(!onLand(world,p.x,p.z))fail('ROAD_SEGMENT_OFF_LAND');
      if(inWater(world,p.x,p.z))fail('ROAD_SEGMENT_IN_WATER');
     }else{
      if(p.x<minX||p.x>minX+w*CELL||p.z<minZ||p.z>minZ+h*CELL)fail('ROAD_SEGMENT_OFF_LAND');
      const groundH=heightAt(world,p.x,p.z);
      if(p.y<groundH-.08)fail('ROAD_TOO_STEEP');
     }
     if(n>0){
      const prev=pts[n-1],step=Math.hypot(p.x-prev.x,p.z-prev.z);
      const dy=Math.abs((p.y!==undefined?p.y:heightAt(world,p.x,p.z))-(prev.y!==undefined?prev.y:heightAt(world,prev.x,prev.z)));
      if(step>1e-4&&dy/step>MAX_GRADE+.002)fail('MAP_ROAD_TOO_STEEP');
     }
    }
   }
  }else{
   for(const edge of segments){const samples=12;for(let n=0;n<samples;n++){const a={x:edge.a.x+(edge.b.x-edge.a.x)*n/samples,z:edge.a.z+(edge.b.z-edge.a.z)*n/samples},b={x:edge.a.x+(edge.b.x-edge.a.x)*(n+1)/samples,z:edge.a.z+(edge.b.z-edge.a.z)*(n+1)/samples};if(Math.abs(heightAt(world,b.x,b.z)-heightAt(world,a.x,a.z))>MAX_GRADE+.001)fail('MAP_ROAD_TOO_STEEP');}}
  }
  const palette=[0xc69780,0xc5b17c,0x91ada0,0xb0a2bd,0xd3a27a,0x95a9b9,0xb4b69a];
  const isNature = map.buildMode === 'nature';
  for(let j=0;j<h;j++)for(let i=0;i<w;i++)if(cells[j*w+i]){
   const x=minX+(i+.5)*CELL,z=minZ+(j+.5)*CELL;if((x===6&&z===-18)||(x===-18&&z===-18)||(x===-6&&z===6))continue;
   const adjacent=nearby(world,x,z).some(edge=>pointDistance(x,z,edge.a,edge.b).distance<7),density=map.layout==='branches'?.36:.68;
   if(adjacent&&random()<density){
     const width=4.5+random()*.4,depth=4.5+random()*.4,baseY=Math.max(...[-1,1].flatMap(dx=>[-1,1].map(dz=>heightAt(world,x+dx*width/2,z+dz*depth/2))));
     const bHeight=2.7+random()*3.3, bColor=palette[Math.floor(random()*palette.length)];
     if(!isNature) world.buildings.push({x,z,width,depth,height:bHeight,color:bColor,baseY});
   }
   if(random()<.40){
     const tx=x+2.4,tz=z-2.4;
     const treeScale=.65+random()*.25;
     const treeId='tree_'+Math.round(tx*10)+'_'+Math.round(tz*10);
     world.trees.push({id:treeId,x:tx,z:tz,baseY:heightAt(world,tx,tz),scale:treeScale,color:0x789968});
   }
  }
  if(isNature){
   world.buildings=[];
   if(map.roadMode!=='manual'){
     world.segments=[];
     world.nodes=[];
     world.adjacency=new Map();
     world.roadIndex=new Map();
   }
  }
  const hashMap={...map};
  if(map.terrain==='standard')delete hashMap.terrain;
  if(map.roadMode==='auto')delete hashMap.roadMode;if(map.buildMode==='town'||!map.buildMode)delete hashMap.buildMode;
  world.terrainHash=Core.fingerprint({seed,map:hashMap,cells,heights,roads:segments});world.fingerprint=world.terrainHash;if(cache.size>=20)cache.delete(cache.keys().next().value);cache.set(cacheKey,world);return world;
 }
 return Object.freeze({VERSION,CELL,HALF_ROAD,MAX_GRADE,SHAPES,RELIEFS,LAYOUTS,TERRAINS,defaults,normalize,normalizeRoadGraph,normalizeRoadGraphV2,sampleCurve,edgeDistance,edgeHalfRoad,generate,heightAt,onLand,walkable,canStep,path,pointDistance,polylineDistance,signedPolylineDistance,distanceToWater,attachWater,attachSeafloor,seafloorDepthAt,inWater,braidedRivers,groundStyle,edgeKey,closureCollision,roadSurfaceAt,edgeElevation});
});
