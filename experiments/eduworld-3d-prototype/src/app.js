(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const ui = {
    seed: $('#seed-value'), progress: $('#progress-label'), fill: $('#progress-fill'),
    title: $('#mission-title'), copy: $('#mission-copy'), phrase: $('#phrase-en'),
    question: $('#question-card'), feedback: $('#answer-feedback'), toast: $('#toast'),
    park: $('#route-park'), library: $('#route-library'), complete: $('#complete-overlay'),
    dialog: $('#map-dialog'), seedInput: $('#seed-input'), seedError: $('#seed-error'),
    error: $('#render-error'), errorMessage: $('#render-error-message'),
    view: $('#toggle-view'), minimap: $('#minimap'),
  };
  $('#reload-game').addEventListener('click',()=>location.reload());
  if (!window.THREE || !window.EduWorldCore) {
    ui.error.hidden = false;
    ui.errorMessage.textContent = '게임 파일을 불러오지 못했어요. 전체 폴더를 함께 열어 주세요.';
    return;
  }
  const THREE = window.THREE;
  const Core = window.EduWorldCore;
  const canvas = $('#world');
  const geometry = {
    box: new THREE.BoxGeometry(1,1,1), sphere: new THREE.SphereGeometry(1,12,8),
    tree: new THREE.IcosahedronGeometry(1,1), trunk: new THREE.CylinderGeometry(1,1,1,8),
  };
  const sharedGeometry = new Set(Object.values(geometry));
  const keyDirections = {
    KeyW: [0,-1], ArrowUp: [0,-1], KeyS: [0,1], ArrowDown: [0,1],
    KeyA: [-1,0], ArrowLeft: [-1,0], KeyD: [1,0], ArrowRight: [1,0],
  };
  const pointerDirections = { forward: [0,-1], back: [0,1], left: [-1,0], right: [1,0] };
  const heldKeys = new Set();
  const heldPointers = new Map();
  let world, session, renderer, scene, camera, player, shadow, waypoint;
  let overview = false;
  let paused = false;
  let toastTimer;
  let previousTime = null;
  let walkTime = 0;
  let batches = new Map();
  let cameraExtent = 17;
  let failed = false;
  let lastMinimap = 0;
  const cameraTarget = new THREE.Vector3();
  const cameraPosition = new THREE.Vector3();
  const dummy = new THREE.Object3D();

  const material = color => new THREE.MeshStandardMaterial({ color: new THREE.Color(color).convertSRGBToLinear(), roughness: 1, metalness: 0 });

  function stamp(shape, color, x, y, z, sx, sy, sz, rotationX = 0, castShadow = true) {
    const key = shape + ':' + color + ':' + castShadow;
    if (!batches.has(key)) batches.set(key, { shape, color, castShadow, instances: [] });
    batches.get(key).instances.push({ x,y,z,sx,sy,sz,rotationX });
  }
  function box(x,y,z,sx,sy,sz,color,castShadow = true) {
    stamp('box',color,x,y,z,sx,sy,sz,0,castShadow);
  }
  function flushBatches() {
    for (const batch of batches.values()) {
      const mesh = new THREE.InstancedMesh(geometry[batch.shape], material(batch.color), batch.instances.length);
      mesh.castShadow = batch.castShadow;
      mesh.receiveShadow = true;
      mesh.frustumCulled = false;
      batch.instances.forEach((item,index) => {
        dummy.position.set(item.x,item.y,item.z);
        dummy.scale.set(item.sx,item.sy,item.sz);
        dummy.rotation.set(item.rotationX,0,0);
        dummy.updateMatrix();
        mesh.setMatrixAt(index,dummy.matrix);
      });
      mesh.instanceMatrix.needsUpdate = true;
      scene.add(mesh);
    }
    batches.clear();
  }
  function mesh(shape,color,x,y,z,sx,sy,sz,target = scene) {
    const item = new THREE.Mesh(shape,material(color));
    item.position.set(x,y,z);
    item.scale.set(sx,sy,sz);
    item.castShadow = true;
    item.receiveShadow = true;
    target.add(item);
    return item;
  }
  function disposeObject(root) {
    const materials = new Set();
    const geometries = new Set();
    root.traverse(object => {
      if (object.geometry && !sharedGeometry.has(object.geometry)) geometries.add(object.geometry);
      if (object.isInstancedMesh && typeof object.dispose==='function') object.dispose();
      if (object.material) (Array.isArray(object.material) ? object.material : [object.material]).forEach(item => materials.add(item));
      if (object.isLight && object.shadow && object.shadow.map) object.shadow.map.dispose();
    });
    geometries.forEach(item => item.dispose());
    materials.forEach(item => { if (item.map) item.map.dispose(); item.dispose(); });
  }
  function label(text,color,x,y,z,width = 8) {
    const image = document.createElement('canvas');
    image.width = 512;
    image.height = 128;
    const ctx = image.getContext('2d');
    ctx.fillStyle = '#fffdf5';
    ctx.fillRect(8,12,496,104);
    ctx.fillStyle = color;
    ctx.fillRect(8,12,10,104);
    ctx.font = '700 38px Arial, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text,260,66);
    const texture = new THREE.CanvasTexture(image);
    texture.encoding = THREE.sRGBEncoding;
    const item = new THREE.Sprite(new THREE.SpriteMaterial({ map:texture, depthTest:false, depthWrite:false }));
    item.position.set(x,y,z);
    item.scale.set(width,width/4,1);
    item.renderOrder = 4;
    scene.add(item);
  }
  function tree(x,z,scale = 1,color = 0x769768) {
    stamp('trunk',0x9a7b5c,x,.65*scale,z,.19*scale,1.3*scale,.19*scale);
    stamp('tree',color,x,1.75*scale,z,1.02*scale,1.3*scale,1.02*scale);
  }
  function neighborhood() {
    // Repeated geometry is drawn in batches, including every road dash and building color.
    box(0,-.2,0,84,.15,84,0xb9cba0,false);
    for (const line of world.roads) {
      box(0,-.1,line,84,.1,6.4,0xd9d2bf,false);
      box(line,-.1,0,6.4,.1,84,0xd9d2bf,false);
      box(0,-.03,line,84,.05,4.6,0x78857e,false);
      box(line,-.03,0,4.6,.05,84,0x78857e,false);
      for (let p=-39;p<=39;p+=6) {
        // Leave intersections clear so lines do not form an extra grid.
        if (world.roads.every(road => Math.abs(p-road)>2.9)) {
          box(p,.012,line,1.8,.015,.1,0xe2d4a9,false);
          box(line,.012,p,.1,.015,1.8,0xe2d4a9,false);
        }
      }
    }
    for (const b of world.buildings) {
      box(b.x,b.height/2,b.z,b.width,b.height,b.depth,b.color);
      box(b.x,b.height+.1,b.z,b.width+.15,.2,b.depth+.15,0xe5dfce);
      box(b.x,b.height+.3,b.z,b.width*.65,.2,b.depth*.65,b.roof);
      box(b.x,1.8,b.z+b.depth/2+.025,b.width*.65,.65,.05,0x789b99,false);
    }
    world.trees.forEach(t => tree(t.x,t.z,t.scale,t.color));
    // Park, with an entrance sign at its street corner.
    box(6,.04,-18,7.6,.12,7.6,0x99b87b,false);
    box(6,.12,-18,6.6,.04,1.05,0xded0ae,false);
    for (const [x,z] of [[3.5,-20.5],[8.5,-20.5],[3.5,-15.5],[8.5,-15.5]]) tree(x,z,.85);
    stamp('trunk',0x82b5ae,6,.18,-18,1.2,.12,1.2,0,false);
    box(6,.55,-21.2,1.6,.16,.45,0xa67f59);
    // Library entrance is placed on the same walkable sidewalk as the final goal.
    box(-18,2.05,-18,5.5,4.1,5.5,0xcda16d);
    box(-18,4.25,-18,5.85,.3,5.85,0x6e8c79);
    for (const x of [-19.6,-16.4]) box(x,2.4,-15.2,.9,1.2,.12,0x83aaa1,false);
    box(-18,1.1,-15.17,1.1,2.2,.16,0x7d6951);
    box(-18,.08,-14.85,2.1,.16,.55,0xdcc8a2,false);
    // The central fountain is offset from the walking line.
    stamp('trunk',0xe2d4b6,1.4,.12,.5,1.1,.24,1.1,0,false);
    stamp('trunk',0x88b8ad,1.4,.3,.5,.86,.16,.86,0,false);
    stamp('sphere',0x90c4b8,1.4,.65,.5,.22,.35,.22);
    for (const [x,z] of [[-7,5],[-5,7]]) tree(x,z,.85);
    flushBatches();
    label('TOWN SQUARE','#547d62',-4.8,3,2.8,5.7);
    label('SUNNY PARK','#547d62',6,5.4,-18,7.1);
    label('LITTLE LIBRARY','#947244',-18,6,-18,8.1);
  }
  function createPlayer() {
    player = new THREE.Group();
    mesh(geometry.sphere,0x416e59,0,1.03,0,.43,.53,.32,player);
    mesh(geometry.sphere,0xe8b78a,0,1.75,-.025,.32,.32,.31,player);
    mesh(geometry.sphere,0x54433b,0,1.97,.025,.33,.15,.31,player);
    for (const side of [-1,1]) {
      mesh(geometry.trunk,0x416e59,side*.49,1.04,0,.13,.65,.13,player).rotation.z = side*-.13;
      mesh(geometry.trunk,0x4d6173,side*.17,.4,0,.15,.6,.15,player);
      mesh(geometry.box,0xf2e9d3,side*.17,.1,-.08,.24,.15,.38,player);
    }
    scene.add(player);
    player.scale.setScalar(1.15);
    shadow = new THREE.Mesh(new THREE.CircleGeometry(.65,20),new THREE.MeshBasicMaterial({color:0x314d37,transparent:true,opacity:.18,depthWrite:false}));
    shadow.rotation.x = -Math.PI/2;
    shadow.position.y = .025;
    scene.add(shadow);
  }
  function updateWaypoint() {
    if (waypoint) { scene.remove(waypoint); disposeObject(waypoint); waypoint = null; }
    const goal = Core.activeGoal(session);
    if (!goal) return;
    waypoint = new THREE.Group();
    waypoint.position.set(goal.x,.12,goal.z);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(.85,.055,6,36),new THREE.MeshBasicMaterial({color:new THREE.Color(0xb78931).convertSRGBToLinear()}));
    ring.rotation.x = Math.PI/2;
    waypoint.add(ring);
    const tip = new THREE.Mesh(new THREE.ConeGeometry(.25,.45,4),new THREE.MeshBasicMaterial({color:new THREE.Color(0xdba848).convertSRGBToLinear()}));
    tip.rotation.x = Math.PI;
    tip.position.y = 2.5;
    waypoint.add(tip);
    scene.add(waypoint);
  }
  function createScene() {
    if (scene) disposeObject(scene);
    scene = new THREE.Scene();
    scene.background = new THREE.Color(0xdce7d7);
    scene.fog = new THREE.Fog(0xdce7d7,85,135);
    scene.add(new THREE.HemisphereLight(0xfff7e4,0x8ca27a,.8));
    const sun = new THREE.DirectionalLight(0xfff0d8,.85);
    sun.position.set(-20,35,14);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024,1024);
    Object.assign(sun.shadow.camera,{left:-45,right:45,top:45,bottom:-45,near:1,far:90});
    sun.shadow.bias = -.001;
    scene.add(sun);
    neighborhood();
    createPlayer();
    waypoint = null;
    updateWaypoint();
    camera.position.set(0,32,24);
    camera.lookAt(0,0,-2);
  }
  function clearInput() { heldKeys.clear(); heldPointers.clear(); }
  function showToast(message) {
    clearTimeout(toastTimer);
    ui.toast.textContent = message;
    ui.toast.classList.add('is-visible');
    toastTimer = setTimeout(() => ui.toast.classList.remove('is-visible'),2600);
  }
  function updateUI(oldStage) {
    const stage = session.stage;
    canvas.dataset.lessonStage = stage;
    ui.seed.textContent = String(world.seed).padStart(6,'0');
    const parkDone = session.reachedPark;
    ui.park.classList.toggle('is-active',stage==='to-park');
    ui.park.classList.toggle('is-done',parkDone);
    ui.library.classList.toggle('is-active',stage==='to-library');
    ui.library.classList.toggle('is-done',stage==='complete');
    ui.park.querySelector('.route-state').textContent = parkDone ? '완료' : '다음';
    ui.library.querySelector('.route-state').textContent = stage==='complete' ? '완료' : stage==='to-library' ? '다음' : '대기';
    ui.progress.textContent = (parkDone ? (session.completed ? '2' : '1') : '0')+' / 2';
    ui.fill.style.width = session.completed ? '100%' : parkDone ? '50%' : '0%';
    ui.question.hidden = stage!=='choose-turn';
    ui.complete.hidden = stage!=='complete';
    if (stage==='to-park') {
      ui.title.textContent = '공원까지 가 볼까요?';
      ui.copy.textContent = '앞쪽 길의 노란 표시까지 곧장 걸어가요.';
      ui.phrase.textContent = 'Go straight ahead.';
    } else if (stage==='choose-turn') {
      ui.title.textContent = '공원에 도착했어요!';
      ui.copy.textContent = '도서관으로 가는 길 안내 표현을 골라 보세요.';
      ui.phrase.textContent = 'Where is the library?';
    } else if (stage==='to-library') {
      ui.title.textContent = '도서관으로 출발!';
      ui.copy.textContent = '왼쪽 길을 따라 도서관의 노란 입구 표시로 가요.';
      ui.phrase.textContent = 'Turn left at the park.';
    } else {
      ui.title.textContent = '도서관에 도착했어요!';
      ui.copy.textContent = '길 안내를 따라 목적지까지 잘 걸어왔어요.';
      ui.phrase.textContent = 'You are at the library.';
    }
    if (stage!==oldStage) {
      clearInput();
      updateWaypoint();
      if (stage==='choose-turn') {
        ui.feedback.textContent = '알맞은 표현을 골라 다음 길로 가요.';
        ui.feedback.classList.remove('is-wrong');
        ui.question.querySelector('button').focus({preventScroll:true});
      } else if (stage==='complete') $('#replay').focus({preventScroll:true});
      else canvas.focus({preventScroll:true});
    }
  }
  function reset(seed) {
    world = Core.generateWorld(seed);
    session = Core.createSession();
    failed = false;
    walkTime = 0;
    clearInput();
    clearTimeout(toastTimer);
    ui.toast.classList.remove('is-visible');
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    createScene();
    updateUI(null);
    drawMinimap();
  }
  function choose(choice) {
    const oldStage = session.stage;
    session = Core.answer(session,choice);
    if (session.stage!==oldStage) {
      updateUI(oldStage);
      showToast('맞아요! 왼쪽 길을 따라 도서관으로 가요.');
    } else if (oldStage==='choose-turn') {
      ui.feedback.textContent = '“왼쪽”은 left예요. 방향을 다시 골라 보세요.';
      ui.feedback.classList.add('is-wrong');
    }
  }
  function drawMinimap() {
    const ctx = ui.minimap.getContext('2d');
    const size = ui.minimap.width;
    const scale = size/84;
    const px = x => (x+42)*scale;
    ctx.clearRect(0,0,size,size);
    ctx.fillStyle = '#dce7ce'; ctx.fillRect(0,0,size,size);
    ctx.strokeStyle = '#f8f5eb'; ctx.lineWidth = 4.6*scale;
    for (const line of world.roads) {
      ctx.beginPath(); ctx.moveTo(0,px(line)); ctx.lineTo(size,px(line)); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(px(line),0); ctx.lineTo(px(line),size); ctx.stroke();
    }
    ctx.fillStyle = '#b4c3a7';
    world.buildings.forEach(b => ctx.fillRect(px(b.x-b.width/2),px(b.z-b.depth/2),b.width*scale,b.depth*scale));
    ctx.strokeStyle = '#c39a46'; ctx.lineWidth = 1.6*scale; ctx.setLineDash([3*scale,2*scale]);
    ctx.beginPath();
    const points = session.stage==='to-park' ? world.route.slice(0,2) : world.route.slice(1);
    points.forEach((p,i) => { if(i===0) ctx.moveTo(px(p.x),px(p.z)); else ctx.lineTo(px(p.x),px(p.z)); });
    ctx.stroke(); ctx.setLineDash([]);
    for (const [point,color] of [[Core.LANDMARKS.park,'#6f9668'],[Core.LANDMARKS.library,'#c39348']]) {
      ctx.beginPath(); ctx.arc(px(point.x),px(point.z),2.2*scale,0,Math.PI*2); ctx.fillStyle = color; ctx.fill();
    }
    ctx.save(); ctx.translate(px(session.x),px(session.z)); ctx.rotate(-session.heading);
    ctx.beginPath(); ctx.moveTo(0,4.4*scale); ctx.lineTo(-2.6*scale,-3.5*scale); ctx.lineTo(2.6*scale,-3.5*scale); ctx.closePath();
    ctx.fillStyle = '#325c47'; ctx.fill(); ctx.strokeStyle='#fffaf0'; ctx.lineWidth=scale; ctx.stroke(); ctx.restore();
  }
  function toggleView() {
    overview = !overview;
    ui.view.setAttribute('aria-pressed',String(overview));
    ui.view.querySelector('b').textContent = overview ? '따라가기' : '전체 지도';
    showToast(overview ? '마을 전체를 보고 있어요.' : '캐릭터를 따라가는 시점이에요.');
  }
  function openMapDialog() {
    clearInput();
    ui.seedInput.value = String(world.seed);
    ui.seedError.textContent = '';
    ui.dialog.showModal();
    ui.seedInput.select();
  }
  function inputVector() {
    let x=0,z=0;
    heldKeys.forEach(key => { const direction=keyDirections[key]; if(direction) {x+=direction[0];z+=direction[1];} });
    heldPointers.forEach(direction => {x+=direction[0];z+=direction[1];});
    return {x,z};
  }
  function resize() {
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,1.5));
    renderer.setSize(window.innerWidth,window.innerHeight,false);
  }
  function showError(message) {
    failed = true;
    clearInput();
    ui.errorMessage.textContent = message;
    ui.error.hidden = false;
  }
  function frame(time) {
    if (failed) return;
    try {
      const delta = previousTime===null ? 0 : Math.min((time-previousTime)/1000,.05);
      previousTime = time;
      const blocked = paused || ui.dialog.open;
      const oldStage = session.stage;
      const previousX = session.x, previousZ = session.z;
      if (!blocked) session = Core.step(session,inputVector(),delta);
      if (session.stage!==oldStage) updateUI(oldStage);
      const moving = Math.hypot(session.x-previousX,session.z-previousZ)>.0001;
      if(moving) walkTime += delta*12;
      player.position.set(session.x,moving?Math.abs(Math.sin(walkTime))*.07:0,session.z);
      player.rotation.y = session.heading;
      shadow.position.x = session.x; shadow.position.z = session.z;
      cameraTarget.set(overview?0:session.x,0,overview?0:session.z-2.5);
      cameraPosition.set(cameraTarget.x,overview?70:32,cameraTarget.z+(overview?45:24));
      camera.position.lerp(cameraPosition,1-Math.exp(-4*delta));
      camera.lookAt(cameraTarget);
      cameraExtent = THREE.MathUtils.damp(cameraExtent,overview?48:17,5,delta);
      const aspect=window.innerWidth/window.innerHeight;
      camera.left=-cameraExtent*aspect; camera.right=cameraExtent*aspect;
      camera.top=cameraExtent; camera.bottom=-cameraExtent;
      camera.updateProjectionMatrix();
      if (waypoint) {
        waypoint.children[1].position.y=2.5+Math.sin(time*.0025)*.15;
        waypoint.children[0].scale.setScalar(1+Math.sin(time*.003)*.08);
      }
      renderer.render(scene,camera);
      if(time-lastMinimap>80) {drawMinimap();lastMinimap=time;}
      requestAnimationFrame(frame);
    } catch(error) {
      console.error(error);
      showError('3D 화면을 계속 표시하지 못했어요. 다시 열기를 눌러 주세요.');
    }
  }
  function bindControls() {
    window.addEventListener('resize',resize);
    window.addEventListener('keydown',event => {
      const editable=event.target instanceof HTMLElement && (event.target.matches('input,textarea,select') || event.target.isContentEditable);
      if(editable || ui.dialog.open) return;
      if(keyDirections[event.code]) {
        event.preventDefault();
        if(Core.canMove(session) && !paused) heldKeys.add(event.code);
      } else if(event.code==='KeyM' && !event.repeat) toggleView();
    });
    window.addEventListener('keyup',event => heldKeys.delete(event.code));
    window.addEventListener('blur',clearInput);
    document.addEventListener('visibilitychange',() => {paused=document.hidden;clearInput();previousTime=null;});
    document.querySelectorAll('[data-move]').forEach(button => {
      button.addEventListener('pointerdown',event => {
        event.preventDefault();
        if(!Core.canMove(session) || ui.dialog.open) return;
        button.setPointerCapture(event.pointerId);
        heldPointers.set(event.pointerId,pointerDirections[button.dataset.move]);
      });
      for(const name of ['pointerup','pointercancel','lostpointercapture']) button.addEventListener(name,event=>heldPointers.delete(event.pointerId));
    });
    document.querySelectorAll('[data-choice]').forEach(button=>button.addEventListener('click',()=>choose(button.dataset.choice)));
    $('#toggle-view').addEventListener('click',toggleView);
    $('#new-map').addEventListener('click',openMapDialog);
    $('#cancel-map').addEventListener('click',()=>ui.dialog.close());
    $('#next-seed').addEventListener('click',()=>{ui.seedInput.value=String((world.seed+1)>>>0);});
    $('#map-form').addEventListener('submit',event=>{
      event.preventDefault();
      try {const seed=Core.parseSeed(ui.seedInput.value.trim());ui.dialog.close();reset(seed);showToast('새 마을에서 수업을 시작했어요.');}
      catch {ui.seedError.textContent='0부터 4294967295까지의 정수를 입력해 주세요.';ui.seedInput.focus();}
    });
    ui.dialog.addEventListener('close',()=>{clearInput();canvas.focus({preventScroll:true});});
    $('#reset-lesson').addEventListener('click',()=>reset(world.seed));
    $('#replay').addEventListener('click',()=>reset(world.seed));
    $('#speak-phrase').addEventListener('click',()=>{
      if(!('speechSynthesis' in window)) return showToast('이 브라우저에서는 음성 듣기를 사용할 수 없어요.');
      window.speechSynthesis.cancel();
      const phrase = new SpeechSynthesisUtterance(ui.phrase.textContent);
      phrase.lang='en-US'; phrase.rate=.86;
      phrase.onerror=event=>{if(!['canceled','interrupted'].includes(event.error)) showToast('음성을 불러오지 못했어요. 문장을 읽으며 연습해요.');};
      window.speechSynthesis.speak(phrase);
    });
    canvas.addEventListener('webglcontextlost',event=>{event.preventDefault();showError('3D 연결이 중단됐어요. 다시 열기를 눌러 주세요.');});
  }
  try {
    camera = new THREE.OrthographicCamera(-22,22,22,-22,.1,180);
    renderer = new THREE.WebGLRenderer({canvas,antialias:true,alpha:false});
    renderer.outputEncoding=THREE.sRGBEncoding;
    renderer.toneMapping=THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure=.92;
    renderer.shadowMap.enabled=true;
    renderer.shadowMap.type=THREE.PCFSoftShadowMap;
    resize();
    bindControls();
    let seed=731204;
    let invalidSeed=false;
    const querySeed=new URLSearchParams(location.search).get('seed');
    if(querySeed!==null) {try {seed=Core.parseSeed(querySeed);} catch {invalidSeed=true;}}
    reset(seed);
    if(invalidSeed) showToast('잘못된 지도 번호여서 기본 마을을 열었어요.');
    requestAnimationFrame(frame);
  } catch(error) {
    console.error(error);
    showError('3D 화면을 시작하지 못했어요. WebGL을 지원하는 브라우저에서 다시 열어 주세요.');
  }
})();
