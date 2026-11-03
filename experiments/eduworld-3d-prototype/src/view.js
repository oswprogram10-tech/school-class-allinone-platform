(() => {
 'use strict';const T=window.THREE,M=window.EduMap,X=window.EduTerrain;
 class WorldView{
  constructor(canvas,{editor=false,onAssetError=()=>{}}={}){
   this.canvas=canvas;this.editor=editor;this.onAssetError=onAssetError;this.models=new Map();this.pendingModels=new Map();this.assetErrors=new Set();this.modelTimings=new Map();this.sharedMaterials=new Set();this.modelUseClock=0;this.disposed=false;this.low=false;this.overview=false;this.hash=null;this.layerKey='';this.processKey='none';this.positions=new Map();this.targets=[];this.frames=[];this.started=performance.now();this.firstFrame=null;this.raf=null;this.zoom=1;this.yaw=0;this.tilt=.72;this.drag=null;this.labels=[];this.followTeacher=false;this.editorWalk=false;this.editorWalkPos=null;
   this.box=new T.BoxGeometry(1,1,1);this.sphere=new T.SphereGeometry(1,10,8);this.tree=new T.IcosahedronGeometry(1,0);this.cone=new T.ConeGeometry(1,1,9);this.pyr=new T.ConeGeometry(1,1,4);this.geo=new Set([this.box,this.sphere,this.tree,this.cone,this.pyr]);
   this.renderer=new T.WebGLRenderer({canvas,antialias:true});this.renderer.outputEncoding=T.sRGBEncoding;this.renderer.toneMapping=T.ACESFilmicToneMapping;this.renderer.toneMappingExposure=.95;
   this.camera=new T.OrthographicCamera(-30,30,30,-30,.1,1800);this.dummy=new T.Object3D();this.previous=null;this.frame=this.frame.bind(this);this.resize=this.resize.bind(this);window.addEventListener('resize',this.resize);
   this.wheel=event=>{event.preventDefault();this.zoom=Math.max(.22,Math.min(4,this.zoom*Math.exp(event.deltaY*.001)));};
   this.down=event=>{if(this.placementMode&&event.button===0&&!event.altKey)return;this.drag={id:event.pointerId,x:event.clientX,y:event.clientY,pan:event.button===1||event.button===2||event.shiftKey};canvas.setPointerCapture(event.pointerId);};
   this.move=event=>{if(this.drag?.id!==event.pointerId)return;const dx=event.clientX-this.drag.x,dy=event.clientY-this.drag.y;if(this.drag.pan){const k=(this.camera.right-this.camera.left)/this.width;this.panX=(this.panX||0)+(-dx*Math.cos(this.yaw)-dy*Math.sin(this.yaw))*k;this.panZ=(this.panZ||0)+(dx*Math.sin(this.yaw)-dy*Math.cos(this.yaw))*k;}else{this.yaw-=dx*.007;this.tilt=Math.max(.35,Math.min(1.4,this.tilt+dy*.005));}this.drag.x=event.clientX;this.drag.y=event.clientY;};
   this.up=()=>{this.drag=null;};
   canvas.addEventListener('wheel',this.wheel,{passive:false});canvas.addEventListener('pointerdown',this.down);canvas.addEventListener('pointermove',this.move);for(const name of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(name,this.up);canvas.style.touchAction='none';
   this.observer=typeof ResizeObserver==='function'?new ResizeObserver(this.resize):null;this.observer?.observe(canvas);this.resize();this.raf=requestAnimationFrame(this.frame);
  }
  mat(color){return new T.MeshStandardMaterial({color:new T.Color(color).convertSRGBToLinear(),roughness:1});}
  resize(){const bounds=this.canvas.getBoundingClientRect();this.width=Math.max(1,bounds.width);this.height=Math.max(1,bounds.height);this.renderer.setPixelRatio(this.low?.8:Math.min(devicePixelRatio||1,1.5));this.renderer.setSize(this.width,this.height,false);}
  disposeScene(){this.hidePlacement();if(!this.scene)return;const mats=new Set(),geos=new Set();this.scene.traverse(item=>{if(item.material)mats.add(item.material);if(item.geometry&&!this.geo.has(item.geometry))geos.add(item.geometry);if(item.isInstancedMesh&&typeof item.dispose==='function')item.dispose();});mats.forEach(item=>{if(this.sharedMaterials.has(item))return;item.map?.dispose();item.dispose();});geos.forEach(item=>item.dispose());this.labels=[];}
  mesh(positions,colors,material){const geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.Float32BufferAttribute(positions,3));if(colors)geometry.setAttribute('color',new T.Float32BufferAttribute(colors,3));geometry.computeVertexNormals();const mesh=new T.Mesh(geometry,material);this.scene.add(mesh);return mesh;}
  terrain(world){
   const terrain=world.terrain,{minX,minZ}=world.bounds,w=terrain.width,h=terrain.depth,preset=world.map.terrain,vertices=[],colors=[],walls=[];const color=new T.Color();
   const point=(i,j)=>[minX+i*M.CELL,terrain.heights[j*(w+1)+i],minZ+j*M.CELL];
   const append=(a,b,c,sand)=>{vertices.push(...a,...b,...c);for(const p of [a,b,c]){const style=sand?null:M.groundStyle(preset,p[1]);
    if(sand)color.setHSL(.125,.42,.68+Math.min(p[1]/32,1)*.05);
    else if(style)color.setHSL(style.hue/360,style.sat/100,Math.min(style.light,96)/100);
    else color.setHSL(.255-Math.min(p[1]/32,.8)*.055,.19,.63+p[1]/32*.12);
    color.convertSRGBToLinear();colors.push(color.r,color.g,color.b);}};
   const active=(i,j)=>i>=0&&j>=0&&i<w&&j<h&&terrain.cells[j*w+i];
   const wall=(a,b)=>{const floor=-.8;walls.push(...a,a[0],floor,a[2],...b,...b,a[0],floor,a[2],b[0],floor,b[2]);};
   for(let j=0;j<h;j++)for(let i=0;i<w;i++)if(active(i,j)){const a=point(i,j),b=point(i+1,j),c=point(i,j+1),d=point(i+1,j+1),sandy=!active(i,j-1)||!active(i,j+1)||!active(i-1,j)||!active(i+1,j);append(a,c,b,sandy);append(b,c,d,sandy);if(!active(i,j-1))wall(b,a);if(!active(i,j+1))wall(c,d);if(!active(i-1,j))wall(a,c);if(!active(i+1,j))wall(d,b);}
   this.groundMesh=this.mesh(vertices,colors,new T.MeshStandardMaterial({vertexColors:true,roughness:1}));this.mesh(walls,null,this.mat(0x9c9879));
   const waterMat=this.mat(0x94bcc0);waterMat.transparent=true;waterMat.opacity=.72;const water=new T.Mesh(new T.PlaneGeometry((w+5)*M.CELL,(h+5)*M.CELL),waterMat);water.rotation.x=-Math.PI/2;water.position.set((world.bounds.minX+world.bounds.maxX)/2,-.65,(world.bounds.minZ+world.bounds.maxZ)/2);this.scene.add(water);
   if(world.seafloor)this.buildSeafloor(world);
   this.buildCaveInterior(world);
   const ribbon=(width,offset)=>{const positions=[];for(const edge of world.segments){if(edge.type==='bridge'||edge.type==='ramp')continue;const pts=(edge.points&&edge.points.length>=2)?edge.points:[edge.a,edge.b];const w=edge.width?(width*edge.width/6.4):width;for(let s=0;s+1<pts.length;s++){const pA=pts[s],pB=pts[s+1],length=Math.hypot(pB.x-pA.x,pB.z-pA.z);if(length<1e-6)continue;const dx=(pB.x-pA.x)/length,dz=(pB.z-pA.z)/length,n=Math.ceil(length/1.5);const p=(along,across)=>{const x=pA.x+dx*along-dz*across,z=pA.z+dz*along+dx*across;return [x,M.heightAt(world,x,z)+offset,z];};for(let i=0;i<n;i++)for(const [left,right]of [[-w/2,0],[0,w/2]]){const a=p(length*i/n,left),b=p(length*(i+1)/n,left),c=p(length*i/n,right),d=p(length*(i+1)/n,right);positions.push(...a,...c,...b,...b,...c,...d);}}}return positions;};
   this.mesh(ribbon(6.4,.08),null,this.mat(0xd9d2bd));this.mesh(ribbon(4.6,.115),null,this.mat(0x7d897e));
  }
  buildBridgeStructures(world){
   if(!world.segments||!world.segments.length)return;
   const deckPositions=[],railingPositions=[],pillarPositions=[];
   const addBox=(positions,cx,cy,cz,sx,sy,sz,rotY=0)=>{
     const hx=sx/2,hy=sy/2,hz=sz/2,c=Math.cos(rotY),s=Math.sin(rotY);
     const rot=(lx,lz)=>[cx+lx*c+lz*s,cz-lx*s+lz*c];
     const p000=[...rot(-hx,-hz),cy-hy],p100=[...rot(hx,-hz),cy-hy],p010=[...rot(-hx,-hz),cy+hy],p110=[...rot(hx,-hz),cy+hy];
     const p001=[...rot(-hx,hz),cy-hy],p101=[...rot(hx,hz),cy-hy],p011=[...rot(-hx,hz),cy+hy],p111=[...rot(hx,hz),cy+hy];
     const v=(p,y)=>[p[0],y,p[1]];
     const quad=(pA,pB,pC,pD)=>{positions.push(...pA,...pB,...pC,...pA,...pC,...pD);};
     quad(v(p010,cy+hy),v(p110,cy+hy),v(p111,cy+hy),v(p011,cy+hy));
     quad(v(p000,cy-hy),v(p001,cy-hy),v(p101,cy-hy),v(p100,cy-hy));
     quad(v(p001,cy-hy),v(p011,cy+hy),v(p111,cy+hy),v(p101,cy-hy));
     quad(v(p000,cy-hy),v(p100,cy-hy),v(p110,cy+hy),v(p010,cy+hy));
     quad(v(p000,cy-hy),v(p010,cy+hy),v(p011,cy+hy),v(p001,cy-hy));
     quad(v(p100,cy-hy),v(p101,cy-hy),v(p111,cy+hy),v(p110,cy+hy));
   };
   const elevatedRibbon=(width,offset)=>{
     const positions=[];
     for(const edge of world.segments){
       if(edge.type!=='bridge'&&edge.type!=='ramp')continue;
       const pts=(edge.points&&edge.points.length>=2)?edge.points:[edge.a,edge.b];
       const w=edge.width?(width*edge.width/6.4):width;
       for(let s=0;s+1<pts.length;s++){
         const pA=pts[s],pB=pts[s+1],length=Math.hypot(pB.x-pA.x,pB.z-pA.z);
         if(length<1e-6)continue;
         const dx=(pB.x-pA.x)/length,dz=(pB.z-pA.z)/length,n=Math.ceil(length/1.5);
         const yA=pA.y!==undefined?pA.y:M.heightAt(world,pA.x,pA.z);
         const yB=pB.y!==undefined?pB.y:M.heightAt(world,pB.x,pB.z);
         const p=(along,across)=>{
           const x=pA.x+dx*along-dz*across,z=pA.z+dz*along+dx*across;
           const t=along/length,y=yA+(yB-yA)*t+offset;
           return [x,y,z];
         };
         for(let i=0;i<n;i++)for(const [left,right]of [[-w/2,0],[0,w/2]]){
           const a=p(length*i/n,left),b=p(length*(i+1)/n,left),c=p(length*i/n,right),d=p(length*(i+1)/n,right);
           positions.push(...a,...c,...b,...b,...c,...d);
         }
       }
     }
     return positions;
   };
   for(const edge of world.segments){
     if(edge.type!=='bridge'&&edge.type!=='ramp')continue;
     const pts=(edge.points&&edge.points.length>=2)?edge.points:[edge.a,edge.b];
     const w=edge.width||6.4;
     for(let s=0;s+1<pts.length;s++){
       const pA=pts[s],pB=pts[s+1],dx=pB.x-pA.x,dz=pB.z-pA.z,len=Math.hypot(dx,dz);
       if(len<1e-6)continue;
       const angle=Math.atan2(dx,dz);
       const yA=pA.y!==undefined?pA.y:M.heightAt(world,pA.x,pA.z);
       const yB=pB.y!==undefined?pB.y:M.heightAt(world,pB.x,pB.z);
       const cx=(pA.x+pB.x)/2,cz=(pA.z+pB.z)/2,cy=(yA+yB)/2;
       addBox(deckPositions,cx,cy-0.2,cz,w+0.3,0.4,len,angle);
       const nx=-Math.cos(angle)*(w/2+0.05),nz=Math.sin(angle)*(w/2+0.05);
       addBox(railingPositions,cx+nx,cy+0.28,cz+nz,0.18,0.55,len,angle);
       addBox(railingPositions,cx-nx,cy+0.28,cz-nz,0.18,0.55,len,angle);
     }
     if(edge.type==='bridge'){
       const pts=(edge.points&&edge.points.length>=2)?edge.points:[edge.a,edge.b];
       const pillarStep=12;
       for(let s=0;s+1<pts.length;s++){
         const pA=pts[s],pB=pts[s+1],len=Math.hypot(pB.x-pA.x,pB.z-pA.z);
         const yA=pA.y!==undefined?pA.y:M.heightAt(world,pA.x,pA.z);
         const yB=pB.y!==undefined?pB.y:M.heightAt(world,pB.x,pB.z);
         const count=Math.max(1,Math.round(len/pillarStep));
         for(let k=0;k<=count;k++){
           const t=k/count,px=pA.x+(pB.x-pA.x)*t,pz=pA.z+(pB.z-pA.z)*t;
           const topY=(yA+(yB-yA)*t)-0.4,bottomY=M.heightAt(world,px,pz);
           const pillarHeight=topY-bottomY;
           if(pillarHeight>0.6){
             addBox(pillarPositions,px,bottomY+pillarHeight/2,pz,1.1,pillarHeight,1.1,0);
           }
         }
       }
     }
   }
   if(deckPositions.length)this.mesh(deckPositions,null,this.mat(0xb5a995));
   const borderPos=elevatedRibbon(6.4,0.02),asphaltPos=elevatedRibbon(4.6,0.04);
   if(borderPos.length)this.mesh(borderPos,null,this.mat(0xd9d2bd));
   if(asphaltPos.length)this.mesh(asphaltPos,null,this.mat(0x7d897e));
   if(railingPositions.length)this.mesh(railingPositions,null,this.mat(0x5a6358));
   if(pillarPositions.length)this.mesh(pillarPositions,null,this.mat(0x9a8f7c));
  }
  buildSeafloor(world){
   // Depth field over water cells only; contour lines via marching squares on the
   // same depth function the 2D editor uses, so both views share one criterion.
   const terrain=world.terrain,{minX,minZ}=world.bounds,w=terrain.width,h=terrain.depth;
   const depthAt=(x,z)=>M.seafloorDepthAt(world,x,z);
   const vertices=[],colors=[],color=new T.Color();
   const dCorner=(i,j)=>depthAt(minX+i*M.CELL,minZ+j*M.CELL);
   for(let j=0;j<h;j++)for(let i=0;i<w;i++){
    const c00=dCorner(i,j),c10=dCorner(i+1,j),c01=dCorner(i,j+1),c11=dCorner(i+1,j+1);
    if(c00===null||c10===null||c01===null||c11===null)continue;
    const x0=minX+i*M.CELL,z0=minZ+j*M.CELL,x1=x0+M.CELL,z1=z0+M.CELL;
    const a=[x0,-c00,z0],b=[x1,-c10,z0],c=[x0,-c01,z1],d=[x1,-c11,z1];
    for(const p of [a,b,c,d]){const shade=Math.min(p[1]/world.seafloor.maxDepth,1);color.setHSL(.55,.55,.62-shade*.4);color.convertSRGBToLinear();colors.push(color.r,color.g,color.b);}
    vertices.push(...a,...c,...b,...b,...c,...d);
   }
   if(vertices.length)this.mesh(vertices,colors,new T.MeshStandardMaterial({vertexColors:true,roughness:1,side:T.DoubleSide}));
   // Contour lines: sample the depth field on a fine grid, connect marching-squares
   // crossings for each interval multiple.
   const interval=world.seafloor.contourInterval,step=M.CELL/4,segments=[];
   const sample=[];
   const cols=Math.ceil(w*M.CELL/step)+1,rows=Math.ceil(h*M.CELL/step)+1;
   for(let r=0;r<rows;r++){sample[r]=[];for(let c=0;c<cols;c++){const x=minX+c*step,z=minZ+r*step;const d=depthAt(x,z);sample[r][c]=d===null?null:d;}}
   const maxDepth=world.seafloor.maxDepth;
   for(let level=interval;level<=maxDepth;level+=interval){
    for(let r=0;r+1<rows;r++)for(let c=0;c+1<cols;c++){
     const v=[[sample[r][c],c*step,r*step],[sample[r][c+1],(c+1)*step,r*step],[sample[r+1][c+1],(c+1)*step,(r+1)*step],[sample[r+1][c],c*step,(r+1)*step]];
     if(v.some(p=>p[0]===null))continue;
     const crossings=[];
     for(let k=0;k<4;k++){const p0=v[k],p1=v[(k+1)%4];
      if((p0[0]-level)*(p1[0]-level)<0){const t=(level-p0[0])/(p1[0]-p0[0]);crossings.push([p0[1]+(p1[1]-p0[1])*t,p0[2]+(p1[2]-p0[2])*t]);}}
     if(crossings.length>=2){segments.push(crossings[0][0],-level,crossings[0][1],crossings[1][0],-level,crossings[1][1]);}
    }
   }
   if(segments.length){const geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.Float32BufferAttribute(segments,3));const lines=new T.LineSegments(geometry,new T.LineBasicMaterial({color:0xbfe3ef}));this.scene.add(lines);this.seafloorLines=lines;}
  }
  buildCaveTubes(world){
   // Interior geometry derived from the existing cave-line features: rings along
   // the centerline, radius from the line width. No new stored data.
   const tubes=[];
   for(const f of world.features||[]){
    if(f.type!=='line'||f.kind!=='cave'||!f.points||f.points.length<2)continue;
    const rings=[];
    for(let s=0;s<f.points.length;s++){
     const p=f.points[s],surface=M.heightAt(world,p.x,p.z),radius=(f.width||6)/2,height=radius*1.6;
     rings.push({x:p.x,y:surface-height*.5,z:p.z,radius,height});
    }
    tubes.push({id:f.id,rings});
   }
   return tubes;
  }
  buildCaveInterior(world){
   const tubes=this.buildCaveTubes(world);
   if(!tubes.length)return;
   const positions=[],colors=[],color=new T.Color();
   for(const tube of tubes){
    for(let s=0;s+1<tube.rings.length;s++){
     const a=tube.rings[s],b=tube.rings[s+1],sides=10;
     for(let k=0;k<sides;k++){
      const a0=k/sides*Math.PI*2,a1=(k+1)/sides*Math.PI*2;
      const pa0=[a.x+Math.cos(a0)*a.radius,a.y+Math.sin(a0)*a.radius*.5,a.z+Math.sin(a0)*a.radius];
      const pa1=[a.x+Math.cos(a1)*a.radius,a.y+Math.sin(a1)*a.radius*.5,a.z+Math.sin(a1)*a.radius];
      const pb0=[b.x+Math.cos(a0)*b.radius,b.y+Math.sin(a0)*b.radius*.5,b.z+Math.sin(a0)*b.radius];
      const pb1=[b.x+Math.cos(a1)*b.radius,b.y+Math.sin(a1)*b.radius*.5,b.z+Math.sin(a1)*b.radius];
      const shade=.32+.1*((s%2)===0);
      color.setHSL(.08,.28,shade);color.convertSRGBToLinear();
      for(const p of [pa0,pb0,pa1,pa1,pb0,pb1]){positions.push(...p);colors.push(color.r,color.g,color.b);}
     }
    }
   }
   if(!positions.length)return;
   const geometry=new T.BufferGeometry();
   geometry.setAttribute('position',new T.Float32BufferAttribute(positions,3));
   geometry.setAttribute('color',new T.Float32BufferAttribute(colors,3));
   geometry.computeVertexNormals();
   this.caveInterior=new T.Mesh(geometry,new T.MeshStandardMaterial({vertexColors:true,roughness:1,side:T.BackSide}));
   this.caveInterior.visible=this.caveViewMode==='cave';
   this.scene.add(this.caveInterior);
   this.caveStations=[];
   for(const tube of tubes)for(let s=0;s<tube.rings.length;s++)this.caveStations.push({tube,ring:tube.rings[s],next:tube.rings[Math.min(s+1,tube.rings.length-1)]});
   if(this.caveStation==null||this.caveStation>=this.caveStations.length)this.caveStation=0;
  }
  caveCamera(){
   // Predictable interior camera: pinned to the passage centerline, never inside
   // a wall, never falling — position and target are both derived from samples.
   const station=this.caveStations[this.caveStation];
   if(!station)return false;
   const {ring,next}=station;
   this.camera.position.set(ring.x,ring.y+ring.height*.18,ring.z);
   this.camera.lookAt(next.x,next.y+next.height*.18,next.z);
   Object.assign(this.camera,{left:-9*this.zoom,right:9*this.zoom,top:9*this.zoom,bottom:-9*this.zoom});
   this.camera.updateProjectionMatrix();
   return true;
  }
  setCaveStation(index){
   if(!this.caveStations||!this.caveStations.length)return;
   const count=this.caveStations.length;
   this.caveStation=((index%count)+count)%count;
   if(this.state)this.frame(performance.now());
  }
  caveStationCount(){return this.caveStations?this.caveStations.length:0;}
  requestModel(spec){
   if(this.models.has(spec.id)||this.pendingModels.has(spec.id)||this.assetErrors.has(spec.id))return;
   const started=performance.now();
   const pending=window.EduGLBLoader.load(spec.glb.url).then(model=>{
    this.pendingModels.delete(spec.id);
    this.modelTimings.set(spec.id,{loadMs:performance.now()-started,byteLength:model.byteLength||0,failed:false});
    if(this.disposed){for(const mesh of model.meshes){mesh.geometry.dispose();mesh.material.map?.dispose();mesh.material.dispose();}return;}
    model.lastUsed=++this.modelUseClock;this.models.set(spec.id,model);
    for(const mesh of model.meshes){this.geo.add(mesh.geometry);this.sharedMaterials.add(mesh.material);}
    if(this.state?.run&&this.state.run.hash===this.hash){const state=this.state;this.hash=null;this.update(state);}
   }).catch(error=>{
    this.pendingModels.delete(spec.id);this.assetErrors.add(spec.id);this.modelTimings.set(spec.id,{loadMs:performance.now()-started,byteLength:0,failed:true});
    console.warn('EduWorld GLB load failed:',spec.id,error);
    if(!this.disposed)this.onAssetError(spec.name,error);
   });
   this.pendingModels.set(spec.id,pending);
  }
  build(lesson,hash){
   this.disposeScene();this.hash=hash;this.lesson=lesson;this.walkRoofBatches=[];this.walkRoofFocus=null;this.caveInterior=null;this.caveStations=null;const baseWorld=window.EduLessons.worldFor(lesson);let world=baseWorld,derived=null;
   if(this.state?.run?.process&&window.EduProcess?.deriveScene){
    derived=window.EduProcess.deriveScene(baseWorld,this.state.run.process);
    if(derived){
     if(derived.heightEdits?.length){
      const newHeights=new Float32Array(baseWorld.terrain.heights),w=baseWorld.terrain.width;
      for(const edit of derived.heightEdits)newHeights[edit.j*(w+1)+edit.i]=edit.height;
      world={...world,terrain:{...world.terrain,heights:newHeights}};
     }
     if(derived.water){
      world={...world,water:{rivers:[...(derived.water.rivers||[]),...(baseWorld.water?.rivers||[])],lakes:[...(derived.water.lakes||[]),...(baseWorld.water?.lakes||[])]}};
     }
    }
   }
   this.derived=derived;this.world=world;this.scene=new T.Scene();this.scene.background=new T.Color(0xdce5d4);this.scene.add(new T.HemisphereLight(0xfff5e0,0x8ca178,1.1));const sun=new T.DirectionalLight(0xffefd2,1.0);sun.position.set(-80,130,60);this.scene.add(sun);
   const batches=new Map(),glbBatches=new Map(),add=(shape,color,x,y,z,sx,sy,sz,rotation=0)=>{const key=shape+':'+color;if(!batches.has(key))batches.set(key,{shape,color,rows:[]});batches.get(key).rows.push({x,y,z,sx,sy,sz,rotation});};
   const ground=(x,z)=>M.heightAt(world,x,z);if(world.terrain){this.terrain(world);this.buildBridgeStructures(world);}else{add('box',0xb8ca9e,0,-.2,0,84,.2,84);for(const line of world.roads){add('box',0xd9d2bd,line,-.08,0,6.4,.1,84);add('box',0xd9d2bd,0,-.08,line,84,.1,6.4);add('box',0x7d897e,line,0,0,4.6,.08,84);add('box',0x7d897e,0,0,line,84,.08,4.6);}}
   const foundation=(x,z,width,depth,base,rotation=0)=>{if(!world.terrain)return;const bottom=Math.min(...[-1,1].flatMap(dx=>[-1,1].map(dz=>ground(x+dx*width/2*Math.cos(rotation)+dz*depth/2*Math.sin(rotation),z-dx*width/2*Math.sin(rotation)+dz*depth/2*Math.cos(rotation)))));if(base-bottom>.03)add('box',0xb7af98,x,(base+bottom)/2,z,width,base-bottom+.08,depth,rotation);};
   for(const b of world.buildings){if(lesson.assets.some(a=>{if(a.type!=='building')return false;const spec=window.EduAssets?.get(a.assetId||'builtin:building'),width=spec?.collision?.width||4.5,depth=spec?.collision?.depth||4.5;return Math.abs(a.x-b.x)<(width+b.width)/2&&Math.abs(a.z-b.z)<(depth+b.depth)/2;}))continue;const base=b.baseY||0;foundation(b.x,b.z,b.width,b.depth,base);add('box',b.color,b.x,base+b.height/2,b.z,b.width,b.height,b.depth);add('box',0xe4ddca,b.x,base+b.height+.1,b.z,b.width+.2,.2,b.depth+.2);add('box',0x7f9c94,b.x,base+1.7,b.z+b.depth/2,.6*b.width,.7,.1);}
   const cleared=new Set(lesson.clearedTrees||[]);const activeTrees=(world.trees||[]).filter(t=>!cleared.has(t.id));
    for(const item of [...activeTrees,...lesson.assets.filter(a=>a.type==='tree').map(a=>({...a,baseY:ground(a.x,a.z),scale:.8*(a.scale||1),color:0x799969}))]){const base=item.baseY||0;add('box',0x9e805c,item.x,base+.5,item.z,.25,1,.25);add('tree',item.color,item.x,base+1.8*item.scale,item.z,1.3*item.scale,1.6*item.scale,1.3*item.scale);}
   for(const asset of lesson.assets){
    const scale=asset.scale||1,rotation=(asset.rotation||0)*Math.PI/180,groundY=ground(asset.x,asset.z),spec=window.EduAssets?.get(asset.assetId||'builtin:'+asset.type);
    if(spec?.glb){
     const model=this.models.get(spec.id);
     if(!model){this.requestModel(spec);continue;}
     const width=spec.collision.width*scale,depth=spec.collision.depth*scale,c=Math.cos(rotation),s=Math.sin(rotation);
     const base=Math.max(...[-1,1].flatMap(dx=>[-1,1].map(dz=>ground(asset.x+dx*width/2*c+dz*depth/2*s,asset.z-dx*width/2*s+dz*depth/2*c))))+.02;
     foundation(asset.x,asset.z,width,depth,base,rotation);
     model.lastUsed=++this.modelUseClock;const modelScale=scale*(spec.glb.modelScale||spec.modelScale||1),placement=new T.Matrix4().compose(new T.Vector3(asset.x,base,asset.z),new T.Quaternion().setFromEuler(new T.Euler(0,rotation,0)),new T.Vector3(modelScale,modelScale,modelScale));
     for(const mesh of model.meshes){if(!glbBatches.has(mesh))glbBatches.set(mesh,[]);const matrix=placement.clone().multiply(mesh.matrixWorld);if(spec.walkSurface?.roofNode===mesh.parent?.name)matrix.walkInstanceId=asset.id;glbBatches.get(mesh).push(matrix);}
     continue;
    }
    if(asset.assetId==='blockout:community_center'){
     const base=Math.max(...[-1,1].flatMap(dx=>[-1,1].map(dz=>ground(asset.x+3.0*scale*(dx*Math.cos(rotation)-dz*Math.sin(rotation)),asset.z+3.0*scale*(dx*Math.sin(rotation)+dz*Math.cos(rotation))))))+.02;foundation(asset.x,asset.z,6.0*scale,6.0*scale,base,rotation);add('box',0x8d9e96,asset.x,base+1.8*scale,asset.z,5.8*scale,3.6*scale,5.8*scale,rotation);add('pyr',0xb86b53,asset.x,base+4.3*scale,asset.z,5.0*scale,1.8*scale,5.0*scale,rotation);const c=Math.cos(rotation),s=Math.sin(rotation),px=asset.x-s*2.8*scale,pz=asset.z+c*2.8*scale;add('box',0xe4decb,px,base+1.6*scale,pz,2.6*scale,0.25*scale,1.2*scale,rotation);add('box',0x5a6760,px-c*1.0*scale,base+0.8*scale,pz-s*1.0*scale,0.3*scale,1.6*scale,0.3*scale,rotation);add('box',0x5a6760,px+c*1.0*scale,base+0.8*scale,pz+s*1.0*scale,0.3*scale,1.6*scale,0.3*scale,rotation);add('box',0x4a3b32,asset.x-s*2.75*scale,base+0.9*scale,asset.z+c*2.75*scale,1.6*scale,1.8*scale,0.15*scale,rotation);
    }else if(asset.assetId==='blockout:clock_tower'){
     const base=ground(asset.x,asset.z);foundation(asset.x,asset.z,2.4*scale,2.4*scale,base,rotation);add('box',0x7a6d5d,asset.x,base+0.6*scale,asset.z,2.4*scale,1.2*scale,2.4*scale,rotation);add('box',0xa08e7a,asset.x,base+3.2*scale,asset.z,1.8*scale,4.0*scale,1.8*scale,rotation);add('box',0xd9ceb8,asset.x,base+5.6*scale,asset.z,2.1*scale,1.2*scale,2.1*scale,rotation);add('box',0x2b3842,asset.x,base+5.6*scale,asset.z,0.9*scale,0.9*scale,2.18*scale,rotation);add('box',0x2b3842,asset.x,base+5.6*scale,asset.z,2.18*scale,0.9*scale,0.9*scale,rotation);add('pyr',0x537482,asset.x,base+6.7*scale,asset.z,1.8*scale,1.5*scale,1.8*scale,rotation);
    }else if(asset.type==='building'){
     const width=spec?.collision?.width||4.5,depth=spec?.collision?.depth||4.5,c=Math.cos(rotation),s=Math.sin(rotation),w=width*scale,d=depth*scale,base=Math.max(...[-1,1].flatMap(dx=>[-1,1].map(dz=>ground(asset.x+dx*w/2*c-dz*d/2*s,asset.z+dx*w/2*s+dz*d/2*c))))+.02;foundation(asset.x,asset.z,w,d,base,rotation);add('box',0x93a7a2,asset.x,base+2*scale,asset.z,w,4*scale,d,rotation);
    }else if(asset.type==='sign'){
     add('box',0xa48e67,asset.x,groundY+1.2*scale,asset.z,.18*scale,2.4*scale,.18*scale,rotation);add('box',0xe3d6b1,asset.x,groundY+2.2*scale,asset.z,1.6*scale,.7*scale,.12*scale,rotation);
    }
   }
   for(const edge of lesson.closures){const x=(edge.a.x+edge.b.x)/2,z=(edge.a.z+edge.b.z)/2,rotation=Math.atan2(edge.b.x-edge.a.x,edge.b.z-edge.a.z);add('box',0xb17b5d,x,ground(x,z)+.7,z,6.3,1.4,.5,rotation);}
   // Terrain features: all rivers and lakes merge into two shared water meshes; dunes and
   // waterfalls reuse the instanced batches so feature counts stay bounded on 30-student maps.
   const waters=world.water||{rivers:[],lakes:[]};
   if(waters.rivers.length){const surface=[],stripe=[];
    for(const river of waters.rivers)for(let s=0;s+1<river.points.length;s++){
     const a=river.points[s],b=river.points[s+1],length=Math.hypot(b.x-a.x,b.z-a.z);if(length<1e-6)continue;
     const dx=(b.x-a.x)/length,dz=(b.z-a.z)/length,steps=Math.ceil(length/1.5),corner=(t,across)=>{const x=a.x+dx*length*t-dz*across,z=a.z+dz*length*t+dx*across;return [x,M.heightAt(world,x,z)+.13,z];};
     for(let n=0;n<steps;n++)for(const [left,right] of [[-river.width/2,0],[0,river.width/2]]){
      const p=corner(n/steps,left),q=corner((n+1)/steps,left),r=corner(n/steps,right),u=corner((n+1)/steps,right);
      surface.push(...p,...r,...q,...q,...r,...u);
      const sp=corner(n/steps,left*.4),sq=corner((n+1)/steps,left*.4),sr=corner(n/steps,right*.4),su=corner((n+1)/steps,right*.4);
      stripe.push(...sp,...sr,...sq,...sq,...sr,...su);}}
    this.mesh(surface,null,this.mat(0x5d9dc4));this.mesh(stripe,null,this.mat(0x9ed2e4));}
   if(world.wadis?.length){const dry=[];
    for(const wadi of world.wadis)for(let s=0;s+1<wadi.points.length;s++){
     const a=wadi.points[s],b=wadi.points[s+1],length=Math.hypot(b.x-a.x,b.z-a.z);if(length<1e-6)continue;
     const dx=(b.x-a.x)/length,dz=(b.z-a.z)/length,steps=Math.ceil(length/1.5),corner=(t,across)=>{const x=a.x+dx*length*t-dz*across,z=a.z+dz*length*t+dx*across;return [x,M.heightAt(world,x,z)+.1,z];};
     for(let n=0;n<steps;n++){const p=corner(n/steps,-wadi.width/2),q=corner((n+1)/steps,-wadi.width/2),r=corner(n/steps,wadi.width/2),u=corner((n+1)/steps,wadi.width/2);dry.push(...p,...r,...q,...q,...r,...u);}}
    this.mesh(dry,null,this.mat(0xd9bb8d));}
   if(waters.lakes.length){const lake=[];
    for(const item of waters.lakes){
     let level=Infinity;for(let n=0;n<12;n++){const a=n/12*Math.PI*2;level=Math.min(level,M.heightAt(world,item.x+Math.cos(a)*item.radius,item.z+Math.sin(a)*item.radius));}
     level+=.14;const center=[item.x,level,item.z];
     if(item.shape==='oxbow'){const turn=(item.rotation||0)*Math.PI/180,span=Math.PI*10/9,rIn=item.radius*.52,at=(angle,r)=>[item.x+Math.cos(angle)*r,level,item.z+Math.sin(angle)*r];
      for(let n=0;n<18;n++){const a0=turn-span/2+span*n/18,a1=turn-span/2+span*(n+1)/18,p=at(a0,rIn),q=at(a1,rIn),r=at(a0,item.radius),u=at(a1,item.radius);lake.push(...p,...r,...q,...q,...r,...u);}}
     else for(let n=0;n<16;n++){const a0=n/16*Math.PI*2,a1=(n+1)/16*Math.PI*2,p=[item.x+Math.cos(a0)*item.radius,level,item.z+Math.sin(a0)*item.radius],q=[item.x+Math.cos(a1)*item.radius,level,item.z+Math.sin(a1)*item.radius];lake.push(...center,...q,...p);}
    }
    this.mesh(lake,null,this.mat(0x6fa7bf));}
   // Generic terrain features: non-water lines and surfaces merge into shared meshes per
   // surface color; point kinds reuse the instanced batches. Classroom runs show both
   // shared layers by default; the editor passes explicit checkbox values to preview them.
   const layers={sea:this.state?.run?.layers?.sea??true,cave:this.state?.run?.layers?.cave??true};
   const colorOf=hex=>parseInt((hex||'#8a8a7a').slice(1),16);
   const lineStrips=new Map(),discs=new Map();
   const ribbonInto=(map,points,width,offset,color)=>{if(points.length<2)return;if(!map.has(color))map.set(color,[]);const target=map.get(color);
    for(let s=0;s+1<points.length;s++){const a=points[s],b=points[s+1],length=Math.hypot(b.x-a.x,b.z-a.z);if(length<1e-6)continue;
     const dx=(b.x-a.x)/length,dz=(b.z-a.z)/length,steps=Math.ceil(length/1.5),corner=(t,across)=>{const x=a.x+dx*length*t-dz*across,z=a.z+dz*length*t+dx*across;return [x,M.heightAt(world,x,z)+offset,z];};
     for(let n=0;n<steps;n++){const p=corner(n/steps,-width/2),q=corner((n+1)/steps,-width/2),r=corner(n/steps,width/2),u=corner((n+1)/steps,width/2);target.push(...p,...r,...q,...q,...r,...u);}}};
   const discInto=(map,x,z,radius,offset,color)=>{if(!map.has(color))map.set(color,[]);const target=map.get(color),center=[x,M.heightAt(world,x,z)+offset,z];
    for(let n=0;n<16;n++){const a0=n/16*Math.PI*2,a1=(n+1)/16*Math.PI*2,x0=x+Math.cos(a0)*radius,z0=z+Math.sin(a0)*radius,x1=x+Math.cos(a1)*radius,z1=z+Math.sin(a1)*radius;
     target.push(...center,x1,M.heightAt(world,x1,z1)+offset,z1,x0,M.heightAt(world,x0,z0)+offset,z0);}};
   for(const f of (this.derived?.features?[...this.derived.features,...(lesson.features||[])]:(lesson.features||[]))){
    const kind=f.type==='river'?'river':f.type==='lake'?(f.shape==='oxbow'?'oxbow':'lake'):f.type==='waterfall'?'waterfall':f.type==='dune'?'dune':f.type==='tidalflat'?'tidalflat':f.type==='braided'?'braided':f.kind;
    const spec=f.type==='line'?X.LINES[kind]:f.type==='braided'?X.BRAIDED[kind]:['area','lake','dune','tidalflat'].includes(f.type)?X.AREAS[kind]:X.POINTS[kind];
    if(!spec)continue;
    if(f.layer==='sea'&&!layers.sea)continue;if(f.layer==='cave'&&!layers.cave)continue;
     if(spec.assetId){
      const modelSpec=window.EduAssets?.get(spec.assetId);
      if(modelSpec?.glb){
       const model=this.models.get(modelSpec.id);
       if(!model){this.requestModel(modelSpec);continue;}
       const modelScale=spec.modelScale||6.5,scale=(f.size||modelScale)/modelScale,rotation=(f.rotation||0)*Math.PI/180;
       const placement=new T.Matrix4().compose(new T.Vector3(f.x,ground(f.x,f.z),f.z),new T.Quaternion().setFromEuler(new T.Euler(0,rotation,0)),new T.Vector3(scale,scale,scale));
       for(const mesh of model.meshes){if(!glbBatches.has(mesh))glbBatches.set(mesh,[]);glbBatches.get(mesh).push(placement.clone().multiply(mesh.matrixWorld));}
       continue;
      }
     }
    if(f.type==='braided'){for(const branch of M.braidedRivers(f,lesson.seed))ribbonInto(lineStrips,branch.points,branch.width,.13,X.SURFACE_2D.water);continue;}
    if(f.points){if(f.type==='river'||spec.surface==='water')continue;ribbonInto(lineStrips,f.points,f.width,spec.layer==='cave'?.3:.12,X.SURFACE_2D[spec.surface]);}
    else if(['area','lake','dune','tidalflat'].includes(f.type)){
     if(f.type==='lake'||spec.blocks)continue;
     discInto(discs,f.x,f.z,f.radius,.09,X.SURFACE_2D[spec.surface]);
     if(spec.relief){const height=Math.min(3,Math.max(1.2,f.radius*.5));add('sphere',colorOf(X.SURFACE_2D[spec.surface]),f.x,ground(f.x,f.z)+height*.2,f.z,f.radius,height,f.radius);}
    }else{
     const s=f.size||3,color=colorOf(X.POINT_2D[kind]),y0=ground(f.x,f.z),rot=(f.rotation||0)*Math.PI/180;
     if(kind==='waterfall'){
      let best=null;for(const river of waters.rivers)for(let s=0;s+1<river.points.length;s++){const a=river.points[s],b=river.points[s+1],length=Math.hypot(b.x-a.x,b.z-a.z);if(length<1e-6)continue;
       for(let t=0;t<=8;t++){const x=a.x+(b.x-a.x)*t/8,z=a.z+(b.z-a.z)*t/8,d=Math.hypot(x-f.x,z-f.z);if(!best||d<best.d)best={d,ox:(b.x-a.x)/length,oz:(b.z-a.z)/length};}}
      if(best){const angle=Math.atan2(best.ox,best.oz);
       for(let step=0;step<3;step++){const x=f.x+best.ox*1.15*(step+1),z=f.z+best.oz*1.15*(step+1);add('box',0x9ed2e4,x,ground(x,z)+.5-.15*step,z,1.5,.85-.15*step,1.35,angle);}
       const bx=f.x+best.ox*4.2,bz=f.z+best.oz*4.2;add('box',0xf2f7f4,bx,ground(bx,bz)+.09,bz,2,.16,1.5,angle);}}
     else if(kind==='pothole'){add('box',0x2e4a5f,f.x,y0+.07,f.z,s*1.2,.12,s*1.2);add('box',color,f.x,y0+.12,f.z,s*.7,.1,s*.7);}
     else if(spec.form==='pool')add('box',color,f.x,y0+.08,f.z,s*2,.14,s*2,rot);
     else if(spec.form==='cone')add('cone',color,f.x,y0+s*.5,f.z,s*.8,s,s*.8);
     else if(spec.form==='pyramid')add('pyr',color,f.x,y0+s*.5,f.z,s*.7,s,s*.7,rot);
     else if(spec.form==='pillar')add('box',color,f.x,y0+s*.8,f.z,s*.35,s*1.6,s*.35);
     else if(spec.form==='ice')add('sphere',color,f.x,y0+s*.3,f.z,s*.8,s*.6,s*.8);
     else if(spec.form==='mushroom'){add('box',color,f.x,y0+s*.5,f.z,s*.22,s,s*.22);add('box',color,f.x,y0+s*1.02,f.z,s,s*.3,s);}
     else if(spec.form==='holes'){for(const [dx,dz] of [[-.8,.5],[.9,.2],[.1,-.9]])add('box',0x6b5b4a,f.x+dx,y0+.06,f.z+dz,1.1,.1,1.1);}
     else if(spec.form==='cluster'){for(const [dx,dz,sc] of [[-.8,.3,.7],[.7,.5,.8],[.1,-.7,.6]])add('sphere',color,f.x+dx*s*.4,y0+sc*s*.45,f.z+dz*s*.4,sc*s*.5,sc*s*.45,sc*s*.5);}
     else if(spec.form==='columns'){for(let n=0;n<5;n++){const a=n/5*Math.PI*2;add('box',color,f.x+Math.cos(a)*s*.5,y0+s*.7,f.z+Math.sin(a)*s*.5,s*.16,s*1.4,s*.16);}}
     else if(spec.form==='arch'){add('box',color,f.x-s*.4,y0+s*.7,f.z,s*.25,s*1.4,s*.25,rot);add('box',color,f.x+s*.4,y0+s*.7,f.z,s*.25,s*1.4,s*.25,rot);add('box',color,f.x,y0+s*1.45,f.z,s*1.15,s*.25,s*.3,rot);}
     else if(spec.form==='seamount')add('cone',color,f.x,-1.4+s*.55,f.z,s*.9,s*1.1,s*.9);
     else if(kind==='bluehole')add('box',0x1d3d52,f.x,-.55,f.z,s*1.6,.1,s*1.6);
     else if(spec.form==='icepeak')add('pyr',color,f.x,y0+s*.7,f.z,s*.5,s*1.4,s*.5,rot);
     else if(spec.form==='boulders'){for(const [dx,dz,sc] of [[-.7,.4,.8],[.8,.1,.6],[.1,-.8,.7],[.5,.7,.5]])add('sphere',color,f.x+dx*s*.4,y0+sc*s*.3,f.z+dz*s*.4,sc*s*.5,sc*s*.35,sc*s*.5);}
     else if(spec.form==='weathered'){for(const [dx,dz,sc] of [[-.6,.2,.9],[.7,-.3,.7]])add('sphere',color,f.x+dx*s*.4,y0+sc*s*.35,f.z+dz*s*.4,sc*s*.55,sc*s*.4,sc*s*.55);}
     else if(spec.form==='cape')add('cone',color,f.x,y0+s*.16,f.z,s*1.2,s*.32,s*1.2,rot);
     else if(spec.form==='stalagmite')add('cone',color,f.x,y0+s*.4,f.z,s*.4,s*.8,s*.4);
     else if(spec.form==='stalactite')add('cone',color,f.x,y0+s*1.4,f.z,s*.4,s*.8,s*.4);
     else if(spec.form==='columnpillar')add('cone',color,f.x,y0+s*.5,f.z,s*.45,s,s*.45);
     else add('sphere',color,f.x,y0+s*.3,f.z,s*.5,s*.4,s*.5);
    }}
   for(const [color,positions] of lineStrips)this.mesh(positions,null,this.mat(color));
   for(const [color,positions] of discs)this.mesh(positions,null,this.mat(color));
   for(const binding of window.EduSpaces?.bindingList(lesson)||[]){for(let i=1;i<binding.approach.length;i++){const a=binding.approach[i-1],b=binding.approach[i],dx=b.x-a.x,dz=b.z-a.z,length=Math.hypot(dx,dz);add('box',0xd4c5a6,(a.x+b.x)/2,ground((a.x+b.x)/2,(a.z+b.z)/2)+.055,(a.z+b.z)/2,1.8,.06,length,Math.atan2(dx,dz));}}
   for(const b of window.EduSpaces?.bindingList(lesson)||[]){const r=window.EduSpaces.resolve(lesson,b.instanceId);if(r)add('box',0xc9ad69,r.outside.x,ground(r.outside.x,r.outside.z)+.09,r.outside.z,.7,.09,.7);}
   for(const batch of batches.values()){const item=new T.InstancedMesh(this[batch.shape],this.mat(batch.color),batch.rows.length);item.frustumCulled=false;batch.rows.forEach((row,index)=>{this.dummy.position.set(row.x,row.y,row.z);this.dummy.rotation.set(0,row.rotation,0);this.dummy.scale.set(row.sx,row.sy,row.sz);this.dummy.updateMatrix();item.setMatrixAt(index,this.dummy.matrix);});this.scene.add(item);}
    for(const [mesh,matrices] of glbBatches){const item=new T.InstancedMesh(mesh.geometry,mesh.material,matrices.length);item.frustumCulled=false;matrices.forEach((matrix,index)=>item.setMatrixAt(index,matrix));item.instanceMatrix.needsUpdate=true;this.scene.add(item);if(matrices.some(m=>m.walkInstanceId))this.walkRoofBatches.push({item,matrices});}
   this.trimModels(lesson);
   for(const b of window.EduSpaces?.bindingList(lesson)||[]){const r=window.EduSpaces.resolve(lesson,b.instanceId);if(r)this.label('출입 · '+r.spec.name,r.outside.x,ground(r.outside.x,r.outside.z)+3.1,r.outside.z);}
   for(const point of lesson.landmarks)this.label(point.name,point.x,ground(point.x,point.z)+3.5,point.z);
   this.bodies=new T.InstancedMesh(this.sphere,this.mat(0x4c805f),30);this.heads=new T.InstancedMesh(this.sphere,this.mat(0xd4ab7d),30);this.bodies.frustumCulled=this.heads.frustumCulled=false;this.scene.add(this.bodies,this.heads);
    this.teacherGroup=new T.Group();
    const tBody=new T.Mesh(this.sphere,this.mat(0x845ec2));tBody.position.set(0,1.2,0);tBody.scale.set(.48,.7,.38);
    const tHead=new T.Mesh(this.sphere,this.mat(0xd4ab7d));tHead.position.set(0,2.1,0);tHead.scale.set(.35,.35,.35);
    this.teacherGroup.add(tBody,tHead);
    this.teacherGroup.visible=false;this.scene.add(this.teacherGroup);
    this.teacherLabelSprite=this.createTeacherSprite();
    this.teacherGroup.add(this.teacherLabelSprite);
   this.voxels=new T.InstancedMesh(this.box,this.mat(0xc8a16a),27);this.voxels.frustumCulled=false;this.scene.add(this.voxels);this.workBase=Math.max(...[-2,2].flatMap(x=>[4,8].map(z=>ground(x,z))))+.15;
   this.marker=new T.Mesh(new T.TorusGeometry(.8,.06,6,30),new T.MeshBasicMaterial({color:0xb28a31}));this.marker.rotation.x=Math.PI/2;this.scene.add(this.marker);this.me=new T.Mesh(new T.TorusGeometry(.6,.055,6,24),new T.MeshBasicMaterial({color:0x447f79}));this.me.rotation.x=Math.PI/2;this.scene.add(this.me);
  }
  createTeacherSprite(){
   const canvas=document.createElement('canvas');canvas.width=256;canvas.height=64;
   const ctx=canvas.getContext('2d');ctx.fillStyle='#fffdf0';ctx.fillRect(0,0,256,64);ctx.fillStyle='#65459a';ctx.font='700 28px sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(this.editor?'걸어보기':'선생님',128,32);
   const map=new T.CanvasTexture(canvas);map.encoding=T.sRGBEncoding;
   const sprite=new T.Sprite(new T.SpriteMaterial({map,depthTest:false,depthWrite:false}));sprite.position.set(0,3,0);sprite.scale.set(3.2,.8,1);return sprite;
  }
  trimModels(lesson){
   const active=new Set((lesson.assets||[]).map(a=>window.EduAssets?.get(a.assetId)?.id).filter(Boolean));
   for(const [kind,spec] of Object.entries(X.POINTS))if(spec.assetId&&lesson.features?.some(feature=>feature.kind===kind)){const model=window.EduAssets?.get(spec.assetId);if(model)active.add(model.id);}
   const ceiling=Math.max(80,active.size);
   while(this.models.size>ceiling){const entry=[...this.models.entries()].filter(([id])=>!active.has(id)).sort((a,b)=>(a[1].lastUsed||0)-(b[1].lastUsed||0))[0];if(!entry)break;this.models.delete(entry[0]);for(const mesh of entry[1].meshes){this.geo.delete(mesh.geometry);this.sharedMaterials.delete(mesh.material);mesh.geometry.dispose();mesh.material.map?.dispose();mesh.material.dispose();}}
  }
  label(text,x,y,z){const canvas=document.createElement('canvas');canvas.width=256;canvas.height=64;const ctx=canvas.getContext('2d');ctx.fillStyle='#fffdf0';ctx.fillRect(0,0,256,64);ctx.fillStyle='#6d805d';ctx.font='700 26px sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(text,128,32);const map=new T.CanvasTexture(canvas);map.encoding=T.sRGBEncoding;const sprite=new T.Sprite(new T.SpriteMaterial({map,depthTest:false,depthWrite:false}));sprite.position.set(x,y,z);sprite.scale.set(5.8,1.45,1);this.labels.push(sprite);this.scene.add(sprite);}
  update(state){this.state=state;if(!state.run)return;const layerKey=(state.run.layers?.sea?'S':'')+(state.run.layers?.cave?'C':'')+'V'+(state.run.viewMode||'surface')+'K'+(state.run.caveStation??'');const processKey=state.run.process?(state.run.process.processId+':'+state.run.process.stepIndex):'none';if(this.hash!==state.run.hash||this.layerKey!==layerKey||this.processKey!==processKey){this.layerKey=layerKey;this.processKey=processKey;this.build(state.run.lesson,state.run.hash);}this.displaySpace=state.actor.role==='teacher'?(this.observedSpace||'outdoor'):(state.run.players.find(p=>p.id===state.actor.id)?.spaceId||'outdoor');if(this.lastDisplaySpace!==this.displaySpace){this.positions.clear();this.lastDisplaySpace=this.displaySpace;}this.targets=state.run.players.filter(p=>(p.spaceId||'outdoor')===this.displaySpace);this.selfId=state.actor.id;const pair=state.run.pair;this.goal=pair?.role==='navigator'?(pair.task?.target||null):(pair?.phase==='checkpoint'?pair.checkpoint:null);this.work=pair?.kind==='voxels'?pair.work:[];this.overview=state.actor.role==='teacher'||state.run.mode!=='explore'&&pair?.role==='navigator';if(state.run.mode==='explore')this.goal=null;this.caveViewMode=state.run.viewMode==='cave'&&state.run.layers?.cave!==false;if(this.caveInterior)this.caveInterior.visible=this.caveViewMode;}
  prepareInterior(profileId){if(!this.interiorView)this.interiorView=new window.EduInteriorView();return this.interiorView.prepare(profileId);}
  interiorError(profileId){return this.interiorView?.errors.get(profileId)||null;}
  setLow(value){this.low=value;this.resize();}
  resetCamera(){this.zoom=1;this.yaw=0;this.tilt=.72;this.panX=0;this.panZ=0;}
  pickGround(clientX,clientY){
   if(!this.groundMesh||!this.camera)return null;
   const r=this.canvas.getBoundingClientRect(),ray=new T.Raycaster();
   this.scene.updateMatrixWorld(true);this.camera.updateMatrixWorld(true);
   ray.setFromCamera(new T.Vector2((clientX-r.left)/r.width*2-1,-(clientY-r.top)/r.height*2+1),this.camera);
   const hit=ray.intersectObject(this.groundMesh,false)[0];return hit?{x:hit.point.x,y:hit.point.y,z:hit.point.z}:null;
  }
  showPlacement(point,{width=2,depth=2,rotation=0,points=[],spec=null,scale=1}={}){
   this.hidePlacement();if(!point||!this.scene)return;
   const group=new T.Group(),material=new T.MeshBasicMaterial({color:0x68e7d0,transparent:true,opacity:.35,depthWrite:false,side:T.DoubleSide});
   const box=new T.Mesh(new T.BoxGeometry(width,.25,depth),material);box.position.set(point.x,point.y+.3,point.z);box.rotation.y=rotation;group.add(box);
   if(points.length>1){const positions=points.map(p=>new T.Vector3(p.x,p.y??M.heightAt(this.world,p.x,p.z)+.35,p.z));group.add(new T.Line(new T.BufferGeometry().setFromPoints(positions),new T.LineBasicMaterial({color:0x68ffe0,depthTest:false})));const ribbon=[];for(let i=1;i<positions.length;i++){const a=positions[i-1],b=positions[i],length=Math.hypot(b.x-a.x,b.z-a.z);if(length<.01)continue;const dx=-(b.z-a.z)/length*width/2,dz=(b.x-a.x)/length*width/2;const p=[a.x-dx,a.y,a.z-dz],q=[a.x+dx,a.y,a.z+dz],r=[b.x-dx,b.y,b.z-dz],s=[b.x+dx,b.y,b.z+dz];ribbon.push(...p,...q,...r,...q,...s,...r);}const geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.Float32BufferAttribute(ribbon,3));group.add(new T.Mesh(geometry,new T.MeshBasicMaterial({color:0x53d8b9,transparent:true,opacity:.5,side:T.DoubleSide,depthWrite:false})));}
   if(spec?.glb){this.requestModel(spec);const model=this.models.get(spec.id);if(model){const placement=new T.Matrix4().compose(new T.Vector3(point.x,point.y+.05,point.z),new T.Quaternion().setFromEuler(new T.Euler(0,rotation,0)),new T.Vector3(scale*(spec.glb.modelScale||spec.modelScale||1),scale*(spec.glb.modelScale||spec.modelScale||1),scale*(spec.glb.modelScale||spec.modelScale||1)));for(const source of model.meshes){const mesh=new T.Mesh(source.geometry,source.material.clone());mesh.material.transparent=true;mesh.material.opacity=.65;mesh.material.depthWrite=false;mesh.matrix.copy(placement).multiply(source.matrixWorld);mesh.matrixAutoUpdate=false;mesh.userData.sharedGeometry=true;group.add(mesh);}}}
   this.placementPreview=group;this.scene.add(group);
  }
  hidePlacement(){if(!this.placementPreview)return;this.placementPreview.traverse(item=>{if(!item.userData.sharedGeometry)item.geometry?.dispose();item.material?.dispose();});this.placementPreview.parent?.remove(this.placementPreview);this.placementPreview=null;}
  frame(time){
   this.raf=requestAnimationFrame(this.frame);const rawDelta=this.previous===null?0:(time-this.previous)/1000,delta=Math.min(rawDelta,.1);this.previous=time;if(!this.scene||this.width<2||this.height<2)return;
   if(this.suspended)return;
   if(this.displaySpace&&this.displaySpace!=='outdoor'){if(!this.interiorView)this.interiorView=new window.EduInteriorView();if(this.interiorView.frame(this,this.displaySpace,delta))return;}
   const ground=(x,z)=>M.heightAt(this.world,x,z);this.targets.slice(0,30).forEach((target,index)=>{const y=Number.isFinite(target.y)?target.y:ground(target.x,target.z);let current=this.positions.get(target.id);if(!current){current=new T.Vector3(target.x,y,target.z);this.positions.set(target.id,current);}current.lerp(new T.Vector3(target.x,y,target.z),1-Math.exp(-18*delta));this.dummy.rotation.set(0,target.heading||0,0);this.dummy.position.set(current.x,current.y+1.2,current.z);this.dummy.scale.set(.45,.65,.35);this.dummy.updateMatrix();this.bodies.setMatrixAt(index,this.dummy.matrix);this.dummy.position.y=current.y+2.05;this.dummy.scale.set(.33,.33,.33);this.dummy.updateMatrix();this.heads.setMatrixAt(index,this.dummy.matrix);});
   const focusId=this.state?.actor.role==='student'?window.EduSpaces?.walkFocus(this.lesson,this.world,this.targets.find(t=>t.id===this.selfId)):null;
   if(focusId!==this.walkRoofFocus){this.walkRoofFocus=focusId;for(const batch of this.walkRoofBatches||[]){const visible=batch.matrices.filter(m=>m.walkInstanceId!==focusId);batch.item.count=visible.length;visible.forEach((matrix,i)=>batch.item.setMatrixAt(i,matrix));batch.item.instanceMatrix.needsUpdate=true;}}
   this.bodies.count=this.heads.count=Math.min(this.targets.length,30);this.bodies.instanceMatrix.needsUpdate=this.heads.instanceMatrix.needsUpdate=true;
    const teacherDemo=this.state?.run?.teacherDemo;
    if(this.teacherGroup){
      if(teacherDemo&&teacherDemo.active){
        this.teacherGroup.visible=true;
        const ty=Number.isFinite(teacherDemo.y)?teacherDemo.y:ground(teacherDemo.x,teacherDemo.z);
        let curT=this.positions.get('teacher_demo');
        if(!curT){curT=new T.Vector3(teacherDemo.x,ty,teacherDemo.z);this.positions.set('teacher_demo',curT);}
        curT.lerp(new T.Vector3(teacherDemo.x,ty,teacherDemo.z),1-Math.exp(-18*delta));
        this.teacherGroup.position.set(curT.x,curT.y,curT.z);
        this.teacherGroup.rotation.set(0,teacherDemo.heading||0,0);
      }else if(this.editorWalk&&this.editorWalkPos){
        this.teacherGroup.visible=true;
        this.teacherGroup.position.set(this.editorWalkPos.x,this.editorWalkPos.y,this.editorWalkPos.z);
        this.teacherGroup.rotation.set(0,this.editorWalkPos.heading||0,0);
      }else{
        this.teacherGroup.visible=false;
      }
    }
   const self=this.positions.get(this.selfId)||new T.Vector3(0,ground(0,0),0);this.me.visible=!this.editor;this.me.position.set(self.x,self.y+.2,self.z);this.marker.visible=Boolean(this.goal);if(this.goal)this.marker.position.set(this.goal.x,ground(this.goal.x,this.goal.z)+.22,this.goal.z);
   const cells=this.work||[];this.voxels.count=cells.length;cells.forEach((cell,index)=>{const [x,y,z]=cell.split(',').map(Number);this.dummy.position.set((x-1)*1.15,this.workBase+.6+y*1.15,6+(z-1)*1.15);this.dummy.rotation.set(0,0,0);this.dummy.scale.set(1,1,1);this.dummy.updateMatrix();this.voxels.setMatrixAt(index,this.dummy.matrix);});this.voxels.instanceMatrix.needsUpdate=true;
   if(this.caveViewMode&&this.caveCamera()){for(const label of this.labels)label.scale.set(5.8,1.45,1);this.renderer.render(this.scene,this.camera);if(this.firstFrame===null){this.firstFrame=performance.now()-this.started;this.pageFirstFrame=performance.now();}if(rawDelta>0)this.frames.push(rawDelta*1000);if(this.frames.length>1800)this.frames.shift();return;}
   const bounds=this.world.bounds,extent=bounds?Math.max(bounds.maxX-bounds.minX,bounds.maxZ-bounds.minZ):84;
   const procFocus=this.state?.run?.process?.focus;
   let focus;
   const isFollowing=Boolean((this.editorWalk&&this.editorWalkPos)||(this.followTeacher&&teacherDemo&&teacherDemo.active));
   if(this.editorWalk&&this.editorWalkPos){
     focus=new T.Vector3(this.editorWalkPos.x,this.editorWalkPos.y,this.editorWalkPos.z);
   }else if(this.followTeacher&&teacherDemo&&teacherDemo.active){
     const curT=this.positions.get('teacher_demo');
     const ty=Number.isFinite(teacherDemo.y)?teacherDemo.y:ground(teacherDemo.x,teacherDemo.z);
     focus=curT?new T.Vector3(curT.x,curT.y,curT.z):new T.Vector3(teacherDemo.x,ty,teacherDemo.z);
   }else if(procFocus){
     focus=new T.Vector3(procFocus.x,ground(procFocus.x,procFocus.z),procFocus.z);
   }else if(this.overview){
     focus=new T.Vector3(bounds?(bounds.minX+bounds.maxX)/2:0,ground(0,0),bounds?(bounds.minZ+bounds.maxZ)/2:0);
   }else{
     focus=new T.Vector3(self.x,self.y,self.z-2);
   }
   if(!isFollowing){focus.x+=this.panX||0;focus.z+=this.panZ||0;}
   const size=(procFocus?34:(this.overview&&!isFollowing?extent*.50:21))*this.zoom,aspect=this.width/this.height,distance=procFocus?68:(this.overview&&!isFollowing?extent*1.4:62);
   this.camera.position.set(focus.x+Math.sin(this.yaw)*Math.cos(this.tilt)*distance,focus.y+Math.sin(this.tilt)*distance,focus.z+Math.cos(this.yaw)*Math.cos(this.tilt)*distance);this.camera.lookAt(focus);Object.assign(this.camera,{left:-size*aspect,right:size*aspect,top:size,bottom:-size});this.camera.updateProjectionMatrix();
   const labelScale=Math.max(1,Math.min(2.5,size/35));for(const label of this.labels)label.scale.set(5.8*labelScale,1.45*labelScale,1);this.renderer.render(this.scene,this.camera);
   if(this.firstFrame===null){this.firstFrame=performance.now()-this.started;this.pageFirstFrame=performance.now();}if(rawDelta>0)this.frames.push(rawDelta*1000);if(this.frames.length>1800)this.frames.shift();
  }
  metrics(){const sorted=[...this.frames].sort((a,b)=>a-b),mean=sorted.reduce((a,b)=>a+b,0)/(sorted.length||1),glbLoads=[...this.modelTimings.values()].filter(item=>!item.failed).map(item=>item.loadMs).sort((a,b)=>a-b);return {sampleFrames:sorted.length,rendererFirstFrameMs:this.firstFrame,pageFirstFrameMs:this.pageFirstFrame,fps:mean?1000/mean:0,frameP95Ms:sorted[Math.floor(sorted.length*.95)]||null,drawCalls:this.renderer.info.render.calls,triangles:this.renderer.info.render.triangles,geometries:this.renderer.info.memory.geometries,textures:this.renderer.info.memory.textures,heapBytes:performance.memory?.usedJSHeapSize??null,loadedGlbModels:this.models.size,pendingGlbModels:this.pendingModels.size,failedGlbModels:this.assetErrors.size,glbLoadedBytes:[...this.modelTimings.values()].reduce((sum,item)=>sum+item.byteLength,0),glbLoadP95Ms:glbLoads.length?glbLoads[Math.floor(glbLoads.length*.95)]:null,physicalDeviceVerified:false,schoolNetworkVerified:false};}
  dispose(){this.interiorView?.dispose();this.disposed=true;cancelAnimationFrame(this.raf);window.removeEventListener('resize',this.resize);this.observer?.disconnect();this.canvas.removeEventListener('wheel',this.wheel);this.canvas.removeEventListener('pointerdown',this.down);this.canvas.removeEventListener('pointermove',this.move);for(const name of ['pointerup','pointercancel','lostpointercapture'])this.canvas.removeEventListener(name,this.up);this.disposeScene();this.geo.forEach(g=>g.dispose());for(const material of this.sharedMaterials){material.map?.dispose();material.dispose();}this.renderer.dispose();}
 }
 window.EduWorldView=WorldView;
})();
