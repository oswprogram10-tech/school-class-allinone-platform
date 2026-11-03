'use strict';
const fs = require('fs');
const path = require('path');

const mapPath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/map.js');
let code = fs.readFileSync(mapPath, 'utf8');

// normalizeRoadGraph and normalizeRoadGraphV2
const normRoadRegex = /function normalizeRoadGraph\(graph\)\{[\s\S]*?return \{version,nodes,segments\};\s*\}/;
const newNormRoad = `function normalizeRoadGraph(graph, options={}){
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
 }`;
if(!normRoadRegex.test(code)) throw new Error('normalizeRoadGraph not matched');
code = code.replace(normRoadRegex, newNormRoad);

// In normalize(input): use normalizeRoadGraph or normalizeRoadGraphV2
code = code.replace(
  "map.roadGraph=normalizeRoadGraph(rawGraph);",
  "map.roadGraph=rawGraph.version===2?normalizeRoadGraphV2(rawGraph):normalizeRoadGraph(rawGraph);"
);

// Update export object
if(!code.includes('normalizeRoadGraphV2')){
  code = code.replace(
    'normalizeRoadGraph,',
    'normalizeRoadGraph,normalizeRoadGraphV2,'
  );
}

fs.writeFileSync(mapPath, code, 'utf8');
console.log('src/map.js updated with normalizeRoadGraphV2.');
