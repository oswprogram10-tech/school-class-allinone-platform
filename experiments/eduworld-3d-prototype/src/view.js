(() => {
 'use strict';const T=window.THREE;
 class WorldView{
  constructor(canvas){this.canvas=canvas;this.low=false;this.overview=false;this.hash=null;this.positions=new Map();this.targets=[];this.frames=[];this.started=performance.now();this.firstFrame=null;this.raf=null;
   this.box=new T.BoxGeometry(1,1,1);this.sphere=new T.SphereGeometry(1,10,8);this.tree=new T.IcosahedronGeometry(1,0);this.geo=new Set([this.box,this.sphere,this.tree]);
   this.renderer=new T.WebGLRenderer({canvas,antialias:true});this.renderer.outputEncoding=T.sRGBEncoding;this.renderer.toneMapping=T.ACESFilmicToneMapping;this.renderer.toneMappingExposure=.95;
   this.camera=new T.OrthographicCamera(-30,30,30,-30,.1,220);this.dummy=new T.Object3D();this.previous=null;this.frame=this.frame.bind(this);this.resize=this.resize.bind(this);window.addEventListener('resize',this.resize);this.resize();this.raf=requestAnimationFrame(this.frame);
  }
  mat(color){return new T.MeshStandardMaterial({color:new T.Color(color).convertSRGBToLinear(),roughness:1});}
  resize(){this.renderer.setPixelRatio(this.low?.8:Math.min(devicePixelRatio||1,1.5));this.renderer.setSize(innerWidth,innerHeight,false);}
  disposeScene(){if(!this.scene)return;const mats=new Set(),geos=new Set();this.scene.traverse(item=>{if(item.material)mats.add(item.material);if(item.geometry&&!this.geo.has(item.geometry))geos.add(item.geometry);if(item.isInstancedMesh&&typeof item.dispose==='function')item.dispose();});mats.forEach(item=>{item.map?.dispose();item.dispose();});geos.forEach(item=>item.dispose());}
  build(lesson,hash){
   this.disposeScene();this.hash=hash;this.scene=new T.Scene();this.scene.background=new T.Color(0xdce5d4);this.scene.add(new T.HemisphereLight(0xfff5e0,0x8ca178,.9));const sun=new T.DirectionalLight(0xffefd2,.65);sun.position.set(-20,40,20);this.scene.add(sun);
   const batches=new Map(),add=(shape,color,x,y,z,sx,sy,sz)=>{const key=shape+':'+color;if(!batches.has(key))batches.set(key,{shape,color,rows:[]});batches.get(key).rows.push({x,y,z,sx,sy,sz});};
   add('box',0xb8ca9e,0,-.2,0,84,.2,84);
   const world=window.EduLessons.worldFor(lesson);
   for(const line of world.roads){add('box',0xd9d2bd,line,-.08,0,6.4,.1,84);add('box',0xd9d2bd,0,-.08,line,84,.1,6.4);add('box',0x7d897e,line,0,0,4.6,.08,84);add('box',0x7d897e,0,0,line,84,.08,4.6);}
   for(const b of world.buildings){if(lesson.assets.some(a=>a.type==='building'&&Math.hypot(a.x-b.x,a.z-b.z)<5))continue;add('box',b.color,b.x,b.height/2,b.z,b.width,b.height,b.depth);add('box',0xe4ddca,b.x,b.height+.1,b.z,b.width+.2,.2,b.depth+.2);add('box',0x7f9c94,b.x,1.7,b.z+b.depth/2,.6*b.width,.7,.1);}
   for(const item of [...world.trees,...lesson.assets.filter(a=>a.type==='tree').map(a=>({...a,scale:.8,color:0x799969}))]){add('box',0x9e805c,item.x,.5,item.z,.25,1,.25);add('tree',item.color,item.x,1.8*item.scale,item.z,1.3*item.scale,1.6*item.scale,1.3*item.scale);}
   for(const asset of lesson.assets){if(asset.type==='building')add('box',0x93a7a2,asset.x,2,asset.z,4.5,4,4.5);if(asset.type==='sign'){add('box',0xa48e67,asset.x,1.2,asset.z,.18,2.4,.18);add('box',0xe3d6b1,asset.x,2.2,asset.z,1.6,.7,.12);}}
   for(const edge of lesson.closures){const x=(edge.a.x+edge.b.x)/2,z=(edge.a.z+edge.b.z)/2,vertical=edge.a.x===edge.b.x;add('box',0xb17b5d,x,.55,z,vertical?6.3:.5,1.1,vertical?.5:6.3);}
   for(const batch of batches.values()){const item=new T.InstancedMesh(this[batch.shape],this.mat(batch.color),batch.rows.length);item.frustumCulled=false;batch.rows.forEach((row,index)=>{this.dummy.position.set(row.x,row.y,row.z);this.dummy.rotation.set(0,0,0);this.dummy.scale.set(row.sx,row.sy,row.sz);this.dummy.updateMatrix();item.setMatrixAt(index,this.dummy.matrix);});this.scene.add(item);}
   for(const point of lesson.landmarks)this.label(point.name,point.x,3.5,point.z);
   this.bodies=new T.InstancedMesh(this.sphere,this.mat(0x4c805f),30);this.heads=new T.InstancedMesh(this.sphere,this.mat(0xd4ab7d),30);this.bodies.frustumCulled=this.heads.frustumCulled=false;this.scene.add(this.bodies,this.heads);
   this.voxels=new T.InstancedMesh(this.box,this.mat(0xc8a16a),27);this.voxels.frustumCulled=false;this.scene.add(this.voxels);
   this.marker=new T.Mesh(new T.TorusGeometry(.8,.06,6,30),new T.MeshBasicMaterial({color:0xb28a31}));this.marker.rotation.x=Math.PI/2;this.scene.add(this.marker);
   this.me=new T.Mesh(new T.TorusGeometry(.6,.055,6,24),new T.MeshBasicMaterial({color:0x447f79}));this.me.rotation.x=Math.PI/2;this.scene.add(this.me);
  }
  label(text,x,y,z){const canvas=document.createElement('canvas');canvas.width=256;canvas.height=64;const ctx=canvas.getContext('2d');ctx.fillStyle='#fffdf0';ctx.fillRect(0,0,256,64);ctx.fillStyle='#6d805d';ctx.font='700 26px sans-serif';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(text,128,32);const map=new T.CanvasTexture(canvas);map.encoding=T.sRGBEncoding;const sprite=new T.Sprite(new T.SpriteMaterial({map,depthTest:false,depthWrite:false}));sprite.position.set(x,y,z);sprite.scale.set(5.8,1.45,1);this.scene.add(sprite);}
  update(state){this.state=state;if(!state.run)return;if(this.hash!==state.run.hash)this.build(state.run.lesson,state.run.hash);this.targets=state.run.players;this.selfId=state.actor.id;const pair=state.run.pair;this.goal=pair?.role==='navigator'?(pair.task?.target||null):(pair?.phase==='checkpoint'?pair.checkpoint:null);this.work=pair?.kind==='voxels'?pair.work:[];this.overview=state.actor.role==='teacher'||pair?.role==='navigator';}
  setLow(value){this.low=value;this.resize();}
  frame(time){this.raf=requestAnimationFrame(this.frame);const rawDelta=this.previous===null?0:(time-this.previous)/1000,delta=Math.min(rawDelta,.1);this.previous=time;if(!this.scene)return;
   this.targets.slice(0,30).forEach((target,index)=>{let current=this.positions.get(target.id);if(!current){current=new T.Vector3(target.x,0,target.z);this.positions.set(target.id,current);}current.lerp(new T.Vector3(target.x,0,target.z),1-Math.exp(-18*delta));this.dummy.rotation.set(0,0,0);this.dummy.position.set(current.x,1.1,current.z);this.dummy.scale.set(.45,.65,.35);this.dummy.updateMatrix();this.bodies.setMatrixAt(index,this.dummy.matrix);this.dummy.position.y=1.95;this.dummy.scale.set(.33,.33,.33);this.dummy.updateMatrix();this.heads.setMatrixAt(index,this.dummy.matrix);});
   this.bodies.count=this.heads.count=Math.min(this.targets.length,30);this.bodies.instanceMatrix.needsUpdate=this.heads.instanceMatrix.needsUpdate=true;
   const self=this.positions.get(this.selfId)||new T.Vector3();this.me.position.set(self.x,.15,self.z);
   this.marker.visible=Boolean(this.goal);if(this.goal)this.marker.position.set(this.goal.x,.18,this.goal.z);
   const cells=this.work||[];this.voxels.count=cells.length;cells.forEach((cell,index)=>{const [x,y,z]=cell.split(',').map(Number);this.dummy.position.set((x-1)*1.15,.6+y*1.15,6+(z-1)*1.15);this.dummy.rotation.set(0,0,0);this.dummy.scale.set(1,1,1);this.dummy.updateMatrix();this.voxels.setMatrixAt(index,this.dummy.matrix);});this.voxels.instanceMatrix.needsUpdate=true;
   const focus=this.overview?new T.Vector3():new T.Vector3(self.x,0,self.z-2);this.camera.position.set(focus.x,this.overview?75:32,focus.z+(this.overview?45:24));this.camera.lookAt(focus);const size=this.overview?47:18,aspect=innerWidth/innerHeight;Object.assign(this.camera,{left:-size*aspect,right:size*aspect,top:size,bottom:-size});this.camera.updateProjectionMatrix();this.renderer.render(this.scene,this.camera);
   if(this.firstFrame===null){this.firstFrame=performance.now()-this.started;this.pageFirstFrame=performance.now();}if(rawDelta>0)this.frames.push(rawDelta*1000);if(this.frames.length>1800)this.frames.shift();
  }
  metrics(){const sorted=[...this.frames].sort((a,b)=>a-b),mean=sorted.reduce((a,b)=>a+b,0)/(sorted.length||1);return {sampleFrames:sorted.length,rendererFirstFrameMs:this.firstFrame,pageFirstFrameMs:this.pageFirstFrame,fps:mean?1000/mean:0,frameP95Ms:sorted[Math.floor(sorted.length*.95)]||null,drawCalls:this.renderer.info.render.calls,triangles:this.renderer.info.render.triangles,geometries:this.renderer.info.memory.geometries,textures:this.renderer.info.memory.textures,heapBytes:performance.memory?.usedJSHeapSize??null,physicalDeviceVerified:false,schoolNetworkVerified:false};}
  dispose(){cancelAnimationFrame(this.raf);window.removeEventListener('resize',this.resize);this.disposeScene();this.geo.forEach(g=>g.dispose());this.renderer.dispose();}
 }
 window.EduWorldView=WorldView;
})();
