# -*- coding: utf-8 -*-
# 2D editor: seafloor contours + spot markers on water cells; erase covers spots.
p='experiments/eduworld-3d-prototype/src/map-editor.js'
s=open(p,encoding='utf-8').read()

# 1. draw(): after cave/feature drawing inside the world.terrain block, draw contours
old="""    if(['river-move','river-delete'].includes(this.$('tool').value)||(this.toolInfo()&&this.toolInfo().kind==='river'))for(const f of this.lesson.features||[])if(f.type==='river'||(f.type==='line'&&f.kind==='river'))for(const p of f.points){ctx.fillStyle='#eef6f8';ctx.strokeStyle='#2e5a75';ctx.lineWidth=1;ctx.beginPath();ctx.arc(px(p.x),pz(p.z),3.2,0,Math.PI*2);ctx.fill();ctx.stroke();}
   }"""
new="""    if(['river-move','river-delete'].includes(this.$('tool').value)||(this.toolInfo()&&this.toolInfo().kind==='river'))for(const f of this.lesson.features||[])if(f.type==='river'||(f.type==='line'&&f.kind==='river'))for(const p of f.points){ctx.fillStyle='#eef6f8';ctx.strokeStyle='#2e5a75';ctx.lineWidth=1;ctx.beginPath();ctx.arc(px(p.x),pz(p.z),3.2,0,Math.PI*2);ctx.fill();ctx.stroke();}
    if(world.seafloor&&this.$('layer-sea').checked){
     const step=6,cols=Math.ceil(240/step)+1,rows=cols,minX=world.bounds.minX,minZ=world.bounds.minZ;
     const sample=[];
     for(let r=0;r<rows;r++){sample[r]=[];for(let c=0;c<cols;c++){const d=M.seafloorDepthAt(world,minX+c*step,minZ+r*step);sample[r][c]=d;}}
     ctx.strokeStyle='#cfe9f2';ctx.lineWidth=1;
     const interval=world.seafloor.contourInterval;
     for(let level=interval;level<=world.seafloor.maxDepth;level+=interval){
      ctx.beginPath();
      for(let r=0;r+1<rows;r++)for(let c=0;c+1<cols;c++){
       const v=[[sample[r][c],c*step,r*step],[sample[r][c+1],(c+1)*step,r*step],[sample[r+1][c+1],(c+1)*step,(r+1)*step],[sample[r+1][c],c*step,(r+1)*step]];
       if(v.some(p=>p[0]===null))continue;
       const crossings=[];
       for(let k=0;k<4;k++){const p0=v[k],p1=v[(k+1)%4];
        if((p0[0]-level)*(p1[0]-level)<0){const t=(level-p0[0])/(p1[0]-p0[0]);crossings.push([p0[1]+(p1[1]-p0[1])*t,p0[2]+(p1[2]-p0[2])*t]);}}
       if(crossings.length>=2){ctx.moveTo(px(minX+crossings[0][0]),pz(minZ+crossings[0][1]));ctx.lineTo(px(minX+crossings[1][0]),pz(minZ+crossings[1][1]));}}
      ctx.stroke();}
     for(const spot of world.seafloor.spots){
      ctx.fillStyle=spot.depth>=world.seafloor.maxDepth*.8?'#2c4d66':'#4a7a96';
      ctx.beginPath();ctx.arc(px(spot.x),pz(spot.z),4,0,Math.PI*2);ctx.fill();
      ctx.fillStyle='#eaf4f8';ctx.font='8px sans-serif';ctx.fillText(String(spot.depth),px(spot.x)+5,pz(spot.z)+3);}}
   }"""
assert old in s; s=s.replace(old,new,1)

# 2. erase(): include seafloor spots
old2="""    for(const [index,feature]of (next.features||[]).entries()){if(feature.points)for(const p of feature.points)choices.push({field:'features',index,distance:Math.hypot(p.x-x,p.z-z)});else choices.push({field:'features',index,distance:Math.hypot(feature.x-x,feature.z-z)});}
    choices.sort((a,b)=>a.distance-b.distance);if(!(choices[0]?.distance<7))throw Error('직접 추가한 프롭이나 지형 요소 가까이를 눌러 주세요.');
    if(choices[0].field==='assets')next.assets.splice(choices[0].index,1);else next.features.splice(choices[0].index,1);}"""
new2="""    for(const [index,feature]of (next.features||[]).entries()){if(feature.points)for(const p of feature.points)choices.push({field:'features',index,distance:Math.hypot(p.x-x,p.z-z)});else choices.push({field:'features',index,distance:Math.hypot(feature.x-x,feature.z-z)});}
    for(const [index,spot]of ((next.seafloor||{}).spots||[]).entries())choices.push({field:'seafloor',index,distance:Math.hypot(spot.x-x,spot.z-z)});
    choices.sort((a,b)=>a.distance-b.distance);if(!(choices[0]?.distance<7))throw Error('직접 추가한 프롭이나 지형 요소 가까이를 눌러 주세요.');
    if(choices[0].field==='assets')next.assets.splice(choices[0].index,1);
    else if(choices[0].field==='seafloor')next.seafloor.spots.splice(choices[0].index,1);
    else next.features.splice(choices[0].index,1);}"""
assert old2 in s; s=s.replace(old2,new2,1)

# 3. clear(): also reset seafloor spots
old3="""      if(next.features)next.features=[];this.commit(next,'수동 지형·하천·입구·프롭·통제 편집을 초기화했습니다. 취소로 되돌릴 수 있습니다.');"""
new3="""      if(next.features)next.features=[];
      if(next.seafloor)next.seafloor={...next.seafloor,spots:[]};
      this.commit(next,'수동 지형·하천·입구·프롭·통제 편집을 초기화했습니다. 취소로 되돌릴 수 있습니다.');"""
assert old3 in s; s=s.replace(old3,new3,1)
open(p,'w',encoding='utf-8').write(s)
print('editor2d ok')
