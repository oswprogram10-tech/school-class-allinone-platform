# -*- coding: utf-8 -*-
p='experiments/eduworld-3d-prototype/src/view.js'
s=open(p,encoding='utf-8').read()

# 1. build(): also build cave interior when cave layer features exist
old="""   this.mesh(ribbon(6.4,.08),null,this.mat(0xd9d2bd));this.mesh(ribbon(4.6,.115),null,this.mat(0x7d897e));
  }"""
new="""   this.mesh(ribbon(6.4,.08),null,this.mat(0xd9d2bd));this.mesh(ribbon(4.6,.115),null,this.mat(0x7d897e));
   this.buildCaveInterior(world);
  }"""
assert old in s; s=s.replace(old,new,1)

# 2. update(): cave view mode joins the rebuild key
old2="""  update(state){this.state=state;if(!state.run)return;const layerKey=(state.run.layers?.sea?'S':'')+(state.run.layers?.cave?'C':'');const processKey=state.run.process?(state.run.process.processId+':'+state.run.process.stepIndex):'none';if(this.hash!==state.run.hash||this.layerKey!==layerKey||this.processKey!==processKey){this.layerKey=layerKey;this.processKey=processKey;this.build(state.run.lesson,state.run.hash);}"""
new2="""  update(state){this.state=state;if(!state.run)return;const layerKey=(state.run.layers?.sea?'S':'')+(state.run.layers?.cave?'C':'')+'V'+(state.run.viewMode||'surface')+'K'+(state.run.caveStation??'');const processKey=state.run.process?(state.run.process.processId+':'+state.run.process.stepIndex):'none';if(this.hash!==state.run.hash||this.layerKey!==layerKey||this.processKey!==processKey){this.layerKey=layerKey;this.processKey=processKey;this.build(state.run.lesson,state.run.hash);}"""
assert old2 in s; s=s.replace(old2,new2,1)

# 3. update(): cave view mode + visibility
old3="""   this.work=pair?.kind==='voxels'?pair.work:[];this.overview=state.actor.role==='teacher'||pair?.role==='navigator';}"""
new3="""   this.work=pair?.kind==='voxels'?pair.work:[];this.overview=state.actor.role==='teacher'||pair?.role==='navigator';this.caveViewMode=state.run.viewMode==='cave'&&state.run.layers?.cave!==false;if(this.caveInterior)this.caveInterior.visible=this.caveViewMode;}"""
assert old3 in s; s=s.replace(old3,new3,1)

# 4. frame(): cave interior camera overrides the orbit camera; surface return is the default
old4="""   const bounds=this.world.bounds,extent=bounds?Math.max(bounds.maxX-bounds.minX,bounds.maxZ-bounds.minZ):84;"""
new4="""   if(this.caveViewMode&&this.caveCamera()){for(const label of this.labels)label.scale.set(5.8,1.45,1);this.renderer.render(this.scene,this.camera);if(this.firstFrame===null){this.firstFrame=performance.now()-this.started;this.pageFirstFrame=performance.now();}if(rawDelta>0)this.frames.push(rawDelta*1000);if(this.frames.length>1800)this.frames.shift();return;}
   const bounds=this.world.bounds,extent=bounds?Math.max(bounds.maxX-bounds.minX,bounds.maxZ-bounds.minZ):84;"""
assert old4 in s; s=s.replace(old4,new4,1)

# 5. build(): reset cave station per rebuild
old5="""   this.disposeScene();this.hash=hash;this.lesson=lesson;const baseWorld=window.EduLessons.worldFor(lesson);let world=baseWorld,derived=null;"""
new5="""   this.disposeScene();this.hash=hash;this.lesson=lesson;this.caveInterior=null;this.caveStations=null;const baseWorld=window.EduLessons.worldFor(lesson);let world=baseWorld,derived=null;"""
assert old5 in s; s=s.replace(old5,new5,1)
open(p,'w',encoding='utf-8').write(s)
print('view2 ok')
