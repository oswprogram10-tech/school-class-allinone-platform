(() => {
 'use strict';
 const T=window.THREE,S=window.EduSpaces;
 class InteriorView{
  constructor(){this.cache=new Map();this.pending=new Map();this.controllers=new Map();this.errors=new Map();this.scene=null;this.camera=new T.OrthographicCamera(-5,5,5,-5,.05,100);this.players=new Map();this.lastSpace=null;this.used=0;this.disposed=false;}
  prepare(profileId){
   const p=S.PROFILES[profileId];if(!p)return Promise.reject(Error('INTERIOR_NOT_READY'));
   if(this.cache.has(profileId)){this.cache.get(profileId).used=++this.used;return Promise.resolve(this.cache.get(profileId));}
   if(this.pending.has(profileId))return this.pending.get(profileId);
   const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),8000);this.controllers.set(profileId,controller);
   const task=window.EduGLBLoader.load(p.glb,{signal:controller.signal}).then(model=>{
    if(this.disposed){this.release(model);throw Error('INTERIOR_VIEW_DISPOSED');}
    if(model.extras.profileId!==profileId||model.extras.profileVersion!==1){this.release(model);throw Error('INTERIOR_MODEL_MISMATCH');}
    model.used=++this.used;this.cache.set(profileId,model);this.errors.delete(profileId);
    this.trim(profileId);return model;
   }).catch(error=>{const message=error.name==='AbortError'?'실내 불러오기 시간이 지났습니다. 다시 시도해 주세요.':'실내를 불러오지 못했습니다. 연결을 확인하고 다시 시도해 주세요.';if(!this.disposed)this.errors.set(profileId,message);throw Error(message);}).finally(()=>{clearTimeout(timer);this.pending.delete(profileId);this.controllers.delete(profileId);});
   this.pending.set(profileId,task);return task;
  }
  release(model){const g=new Set(),m=new Set();for(const part of model.meshes||[]){g.add(part.geometry);m.add(part.material);}g.forEach(x=>x.dispose());m.forEach(x=>{x.map?.dispose();x.dispose();});}
  trim(keep){while(this.cache.size>2){const victim=[...this.cache.entries()].filter(([id])=>id!==keep&&id!==this.activeProfile).sort((a,b)=>a[1].used-b[1].used)[0];if(!victim)break;this.release(victim[1]);this.cache.delete(victim[0]);}}
  clearScene(){if(!this.scene)return;for(const player of this.players.values()){player.traverse(o=>{o.geometry?.dispose();o.material?.dispose();});}this.players.clear();for(const model of this.cache.values())if(model.scene.parent===this.scene)this.scene.remove(model.scene);this.scene=null;}
  mount(entry,host){
   const model=this.cache.get(entry.profile.id);if(!model)return false;
   this.clearScene();this.scene=new T.Scene();this.scene.background=new T.Color(0xe6e5d9);
   this.scene.add(new T.HemisphereLight(0xfff8e9,0x9eaa9a,.8));const sun=new T.DirectionalLight(0xffffff,.45);sun.position.set(-4,9,5);this.scene.add(sun);
   this.scene.add(model.scene);this.lastSpace=entry.spaceId;this.activeProfile=entry.profile.id;this.zoomBase=host?.zoom||1;this.trim(entry.profile.id);return true;
  }
  avatar(id){
   const material=color=>new T.MeshStandardMaterial({color:new T.Color(color).convertSRGBToLinear(),roughness:1});
   const group=new T.Group(),body=new T.Mesh(new T.BoxGeometry(.45,.65,.35),material(0x4c805f));body.position.y=1.2;group.add(body);
   const head=new T.Mesh(new T.SphereGeometry(.33,10,8),material(0xd4ab7d));head.position.y=2.05;group.add(head);
   for(const x of [-.12,.12]){const leg=new T.Mesh(new T.BoxGeometry(.16,.65,.18),material(0x657d7f));leg.position.set(x,.55,0);group.add(leg);}
   this.players.set(id,group);this.scene.add(group);return group;
  }
  frame(host,spaceId,delta){
   const state=host.state,entry=S.bySpace(state.run.lesson,spaceId);if(!entry)return false;
   const p=entry.profile;
   if(!this.cache.has(p.id)){
    if(!this.pending.has(p.id)&&!this.errors.has(p.id))this.prepare(p.id).catch(()=>{});
    if(this.lastSpace!==spaceId){this.clearScene();this.scene=new T.Scene();this.scene.background=new T.Color(0xe6e5d9);this.lastSpace=spaceId;}
    host.renderer.render(this.scene,this.camera);return true;
   }
   if(this.activeProfile!==p.id||!this.scene||this.lastSpace!==spaceId||this.scene.children.length===0)this.mount(entry,host);
   // A loading scene has no loaded model yet; mount it when loading completes.
   if(!this.scene.children.some(child=>child===this.cache.get(p.id).scene))this.mount(entry,host);
   const targets=state.run.players.filter(a=>(a.spaceId||'outdoor')===spaceId),visible=new Set(targets.map(x=>x.id));
   for(const [id,mesh]of this.players)mesh.visible=visible.has(id);
   for(const target of targets){const mesh=this.players.get(target.id)||this.avatar(target.id),epoch=target.spaceEpoch||0;
    if(mesh.userData.epoch!==epoch){mesh.position.set(target.x,target.y||0,target.z);mesh.userData.epoch=epoch;}
    mesh.position.lerp(new T.Vector3(target.x,target.y||0,target.z),1-Math.exp(-18*delta));mesh.rotation.y=target.heading||0;mesh.visible=true;
   }
   const aspect=host.width/host.height,yaw=host.yaw,tilt=Math.max(.7,Math.min(1.3,host.tilt));
   const centerY=p.height/2;this.camera.position.set(Math.sin(yaw)*Math.cos(tilt)*15,centerY+Math.sin(tilt)*15,Math.cos(yaw)*Math.cos(tilt)*15);this.camera.lookAt(0,centerY,0);this.camera.updateMatrixWorld(true);
   let halfX=0,halfY=0;for(const x of [-p.width/2,p.width/2])for(const y of [0,p.height])for(const z of [-p.depth/2,p.depth/2]){const v=new T.Vector3(x,y,z).applyMatrix4(this.camera.matrixWorldInverse);halfX=Math.max(halfX,Math.abs(v.x));halfY=Math.max(halfY,Math.abs(v.y));}
   const size=Math.max(halfY,halfX/aspect)*1.13*Math.max(.7,Math.min(1.8,host.zoom/(this.zoomBase||1)));
   Object.assign(this.camera,{left:-size*aspect,right:size*aspect,top:size,bottom:-size});this.camera.updateProjectionMatrix();
   for(const part of this.cache.get(p.id).meshes){const name=part.parent?.name||'';part.visible=!((name.startsWith('wall-south')||name==='door-lintel')&&Math.cos(yaw)>.25)&&!(name.startsWith('wall-north')&&Math.cos(yaw)<-.25)&&!(name.startsWith('wall-east')&&Math.sin(yaw)>.25)&&!(name.startsWith('wall-west')&&Math.sin(yaw)<-.25);}
   host.renderer.render(this.scene,this.camera);return true;
  }
  dispose(){this.disposed=true;for(const controller of this.controllers.values())controller.abort();this.controllers.clear();this.clearScene();for(const model of this.cache.values())this.release(model);this.cache.clear();this.errors.clear();}
 }
 window.EduInteriorView=InteriorView;
})();
