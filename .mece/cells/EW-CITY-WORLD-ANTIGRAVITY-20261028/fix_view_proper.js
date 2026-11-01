const fs = require('fs');
const path = require('path');

const filePath = path.resolve(__dirname, '../../../experiments/eduworld-3d-prototype/src/view.js');
let code = fs.readFileSync(filePath, 'utf8');

const normCode = code.replaceAll('\r\n', '\n');

// Find where terrain starts and ends
const terrainStart = normCode.indexOf('  terrain(world){\n   const terrain=world.terrain,');
if (terrainStart === -1) {
  console.error('terrainStart not found');
  process.exit(1);
}

// Find buildSeafloor
const seafloorStart = normCode.indexOf('  buildSeafloor(world){');
if (seafloorStart === -1) {
  console.error('seafloorStart not found');
  process.exit(1);
}

// In current code, terrain(world) extends until right before buildSeafloor
// We want terrain(world) to be clean, and buildBridgeStructures(world) to be its own method
const newTerrainAndBridge = `  terrain(world){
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
   this.mesh(vertices,colors,new T.MeshStandardMaterial({vertexColors:true,roughness:1}));this.mesh(walls,null,this.mat(0x9c9879));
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
  }\n`;

let updated = normCode.slice(0, terrainStart) + newTerrainAndBridge + normCode.slice(seafloorStart);

// Also make sure build(lesson, hash) calls buildBridgeStructures
const buildTarget = 'const ground=(x,z)=>M.heightAt(world,x,z);if(world.terrain)this.terrain(world);';
const buildReplacement = 'const ground=(x,z)=>M.heightAt(world,x,z);if(world.terrain)this.terrain(world);this.buildBridgeStructures(world);';
if (!updated.includes(buildTarget)) {
  console.error('buildTarget not found');
  process.exit(1);
}
updated = updated.replace(buildTarget, buildReplacement);

// Also update camera focus calculation in frame(time)
const focusTarget = `   const procFocus=this.state?.run?.process?.focus;
   const focus=procFocus?new T.Vector3(procFocus.x,ground(procFocus.x,procFocus.z),procFocus.z):(this.overview?new T.Vector3(bounds?(bounds.minX+bounds.maxX)/2:0,ground(0,0),bounds?(bounds.minZ+bounds.maxZ)/2:0):new T.Vector3(self.x,self.y,self.z-2));
   const size=(procFocus?34:(this.overview?extent*.50:21))*this.zoom,aspect=this.width/this.height,distance=procFocus?68:(this.overview?extent*1.4:62);`;

const focusReplacement = `   const procFocus=this.state?.run?.process?.focus;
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
   const size=(procFocus?34:(this.overview&&!isFollowing?extent*.50:21))*this.zoom,aspect=this.width/this.height,distance=procFocus?68:(this.overview&&!isFollowing?extent*1.4:62);`;

if (!updated.includes(focusTarget)) {
  console.error('focusTarget not found');
  process.exit(1);
}
updated = updated.replace(focusTarget, focusReplacement);

fs.writeFileSync(filePath, updated.replaceAll('\n', '\r\n'), 'utf8');
console.log('Successfully updated view.js');
