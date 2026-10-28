(function(root, factory) {
  'use strict';
  const catalog = typeof module === 'object' && module.exports ? require('../assets/asset-catalog.json') : null;
  const api = factory(root,catalog);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.EduAssets = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function(root,bundledCatalog) {
  'use strict';

  const REGISTRY = new Map();

  function freezeDeep(value) {
    if (!value || typeof value !== 'object' || Object.isFrozen(value)) return value;
    for (const child of Object.values(value)) freezeDeep(child);
    return Object.freeze(value);
  }

  function register(spec) {
    if (!spec || typeof spec.id !== 'string' || !/^[a-z][a-z0-9:_-]{1,63}$/.test(spec.id)) throw Error('ASSET_SPEC_INVALID');
    const copy = JSON.parse(JSON.stringify(spec));
    const dimensions = copy.dimensions, collision = copy.collision;
    if (!Number.isInteger(copy.version) || copy.version < 1 || !['building', 'nature', 'prop', 'terrain'].includes(copy.category) ||
        !dimensions || !['width', 'depth', 'height'].every(key => Number.isFinite(dimensions[key]) && dimensions[key] > 0) ||
        copy.rotationAxis !== 'y' || !collision || collision.type !== 'box' ||
        !['width', 'depth', 'height'].every(key => Number.isFinite(collision[key]) && collision[key] > 0) ||
        !copy.anchor || !['x', 'y', 'z'].every(key => Number.isFinite(copy.anchor[key])) ||
        (copy.entrance !== null && (!copy.entrance || !Number.isFinite(copy.entrance.x) || !Number.isFinite(copy.entrance.z))) ||
        !copy.materials || typeof copy.materials.source !== 'string' || !Array.isArray(copy.materials.textures) ||
        !copy.package || typeof copy.package.path !== 'string' || !copy.license || typeof copy.license.author !== 'string' || typeof copy.license.license !== 'string') {
      throw Error('ASSET_SPEC_INVALID');
    }
    const paths = [copy.package.path, copy.glb?.url].filter(Boolean);
    if (paths.some(value => value.startsWith('/') || value.includes('\\') || value.split('/').some(part => part === '.' || part === '..') || /^https?:/i.test(value))) throw Error('ASSET_PATH_INVALID');
    if (copy.glb && (!copy.glb.url.startsWith('assets/') || !copy.glb.url.toLowerCase().endsWith('.glb'))) throw Error('ASSET_PATH_INVALID');
    if(copy.walkSurface){
      const w=copy.walkSurface,rect=r=>r&&['minX','maxX','minZ','maxZ'].every(k=>Number.isFinite(r[k])&&Math.abs(r[k])<500)&&r.minX<r.maxX&&r.minZ<r.maxZ;
      if(w.version!==1||typeof w.name!=='string'||!rect(w.deck)||!rect(w.stairs)||!rect(w.approach)||
        !Number.isFinite(w.deck.height)||w.deck.height<=0||w.deck.height>30||w.deck.height!==w.stairs.height||
        !Number.isInteger(w.stairs.steps)||w.stairs.steps<1||w.stairs.steps>100||!Array.isArray(w.obstacles)||w.obstacles.length>128||
        w.obstacles.some(o=>!['x','z','minY','maxY'].every(k=>Number.isFinite(o[k]))||o.minY>=o.maxY||!(Number.isFinite(o.radius)&&o.radius>0||Number.isFinite(o.width)&&o.width>0&&Number.isFinite(o.depth)&&o.depth>0)))throw Error('ASSET_WALK_SURFACE_INVALID');
    }
    REGISTRY.set(copy.id, freezeDeep(copy));
  }

  // Built-in legacy placeholder assets (backward compatibility preserved)
  register({
    id: 'builtin:tree',
    name: '기본 나무',
    version: 1,
    category: 'nature',
    legacyType: 'tree',
    dimensions: { width: 1.3, depth: 1.3, height: 2.8 },
    anchor: { x: 0, y: 0, z: 0 },
    rotationAxis: 'y',
    collision: { type: 'box', width: 0.6, depth: 0.6, height: 2.8 },
    entrance: null,
    materials: { source: 'builtin-procedural', license: 'Public Domain', textures: [] },
    package: { path: 'src/assets.js', format: 'blockout' },
    license: { author: 'EduWorld Project', license: 'CC0-1.0', notes: '절차적 기본 임시 수목' },
    preview: { color: '#497b50', icon: 'tree' }
  });

  register({
    id: 'builtin:building',
    name: '기본 건물',
    version: 1,
    category: 'building',
    legacyType: 'building',
    dimensions: { width: 4.5, depth: 4.5, height: 4.0 },
    anchor: { x: 0, y: 0, z: 0 },
    rotationAxis: 'y',
    collision: { type: 'box', width: 4.5, depth: 4.5, height: 4.0 },
    entrance: { x: 0, z: 2.25 },
    materials: { source: 'builtin-procedural', license: 'Public Domain', textures: [] },
    package: { path: 'src/assets.js', format: 'blockout' },
    license: { author: 'EduWorld Project', license: 'CC0-1.0', notes: '절차적 기본 임시 건물' },
    preview: { color: '#6f8c9b', icon: 'building' }
  });

  register({
    id: 'builtin:sign',
    name: '기본 표지',
    version: 1,
    category: 'prop',
    legacyType: 'sign',
    dimensions: { width: 1.6, depth: 0.25, height: 2.4 },
    anchor: { x: 0, y: 0, z: 0 },
    rotationAxis: 'y',
    collision: { type: 'box', width: 1.6, depth: 0.25, height: 2.4 },
    entrance: null,
    materials: { source: 'builtin-procedural', license: 'Public Domain', textures: [] },
    package: { path: 'src/assets.js', format: 'blockout' },
    license: { author: 'EduWorld Project', license: 'CC0-1.0', notes: '절차적 기본 임시 표지판' },
    preview: { color: '#c0a05c', icon: 'sign' }
  });

  // Stage 2: Verified blockout models with full dimension, collision, and entrance metadata
  register({
    id: 'blockout:community_center',
    name: '마을 회관 (블록아웃)',
    version: 1,
    category: 'building',
    legacyType: 'building',
    dimensions: { width: 6.0, depth: 6.0, height: 5.2 },
    anchor: { x: 0, y: 0, z: 0 },
    rotationAxis: 'y',
    collision: { type: 'box', width: 5.6, depth: 5.6, height: 5.0 },
    entrance: { x: 0, z: 2.9 },
    materials: {
      source: 'eduworld-blockout-library',
      license: 'CC-BY-4.0',
      textures: []
    },
    package: { path: 'src/assets.js', format: 'blockout' },
    license: {
      author: 'EduWorld 3D Modeling Team',
      license: 'CC-BY-4.0',
      notes: '공공시설 1단계 블록아웃 모델 (본관, 박공지붕 상단, 캐노피 현관, 출입구 기둥)'
    },
    preview: { color: '#8d9e96', roofColor: '#b86b53', icon: 'civic' }
  });

  register({
    id: 'blockout:clock_tower',
    name: '마을 시계탑 (블록아웃)',
    version: 1,
    category: 'prop',
    legacyType: 'building',
    dimensions: { width: 2.4, depth: 2.4, height: 7.2 },
    anchor: { x: 0, y: 0, z: 0 },
    rotationAxis: 'y',
    collision: { type: 'box', width: 2.2, depth: 2.2, height: 7.0 },
    entrance: { x: 0, z: 1.2 },
    materials: {
      source: 'eduworld-blockout-library',
      license: 'CC-BY-4.0',
      textures: []
    },
    package: { path: 'src/assets.js', format: 'blockout' },
    license: {
      author: 'EduWorld 3D Modeling Team',
      license: 'CC-BY-4.0',
      notes: '광장 랜드마크 1단계 블록아웃 모델 (받침대, 첨탑 몸체, 시계실, 첨탑 지붕)'
    },
    preview: { color: '#a08e7a', roofColor: '#537482', icon: 'tower' }
  });

  // Packaged low-poly building GLBs. Their coordinates stay in EduWorld game units.
  const buildingModels = [
    { id: 'glb:bakery', name: '동네 베이커리 상점', file: 'ew3d-bld-com-bakery-001-v1.glb', width: 4.8, depth: 4.7, height: 5.0, color: '#b58256' },
    { id: 'glb:cottage', name: '정원 단독주택', file: 'ew3d-bld-res-cottage-001-v1.glb', width: 4.9, depth: 4.7, height: 4.4, color: '#91a886' },
    { id: 'glb:library', name: '동네 도서관', file: 'ew3d-bld-civ-library-001-v1.glb', width: 5.0, depth: 4.8, height: 5.2, color: '#d2c6a7' },
    { id: 'glb:library-neighborhood', name: '동네형 벽돌 도서관', file: 'ew3d-bld-civ-library-neighborhood-001-v1.glb', width: 5.8, depth: 5.8, height: 5.0, color: '#9d4838' },
    { id: 'glb:museum', name: '동네 박물관', file: 'ew3d-bld-civ-museum-001-v1.glb', width: 5.2, depth: 4.9, height: 5.4, color: '#a99bb2' },
    { id: 'glb:conservatory', name: '유리 보타니컬 온실', file: 'ew3d-bld-edu-conservatory-001-v1.glb', width: 5.1, depth: 4.8, height: 4.85, color: '#77947a' },
    { id: 'glb:firestation', name: '마을 소방서', file: 'ew3d-bld-civ-firestation-001-v1.glb', width: 5.2, depth: 4.9, height: 5.75, color: '#c95d49' },
    { id: 'glb:station', name: '마을 기차역', file: 'ew3d-bld-trn-station-001-v1.glb', width: 5.3, depth: 4.8, height: 5.35, color: '#bb8d48' },
    { id: 'glb:windmill', name: '네덜란드식 풍차 방앗간', file: 'ew3d-bld-ind-windmill-001-v1.glb', width: 5.1, depth: 4.7, height: 5.859, color: '#8f765b' },
    { id: 'glb:observatory', name: '언덕 천문대', file: 'ew3d-bld-sci-observatory-001-v1.glb', width: 5.1, depth: 4.8, height: 5.45, color: '#899db2' },
    { id: 'glb:hospital', name: '마을 종합병원', file: 'ew3d-bld-med-hospital-001-v1.glb', width: 5.2, depth: 4.9, height: 5.35, color: '#cdd8d4' }
  ];
  for (const model of buildingModels) {
    const url = 'assets/buildings/' + model.file;
    register({
      id: model.id,
      name: model.name,
      version: 1,
      category: 'building',
      legacyType: 'building',
      dimensions: { width: model.width, depth: model.depth, height: model.height },
      anchor: { x: 0, y: 0, z: 0 },
      rotationAxis: 'y',
      collision: { type: 'box', width: model.width, depth: model.depth, height: model.height },
      entrance: { x: 0, z: model.depth / 2 },
      materials: { source: 'glb-pbr-material-slots', license: 'Internal project use', textures: [] },
      package: { path: url, format: 'glb', unitSystem: 'EduWorld game units', metersPerGameUnit: null },
      license: { author: 'EduWorld 3D Modeling Team', license: 'Internal project use', notes: 'Original low-poly model; no third-party mesh or image texture.' },
      preview: { color: model.color, icon: 'building' },
      glb: { url, unitSystem: 'EduWorld game units', metersPerGameUnit: null }
    });
  }

  register({
    id: 'glb:sea-arch',
    name: '해식아치',
    version: 1,
    category: 'terrain',
    legacyType: 'feature',
    dimensions: { width: 8.0, depth: 4.0, height: 7.0 },
    anchor: { x: 0, y: 0, z: 0 },
    rotationAxis: 'y',
    collision: { type: 'box', width: 8.0, depth: 4.0, height: 7.0 },
    entrance: { x: 0, z: 2.0 },
    materials: { source: 'glb-pbr-slot-and-linear-vertex-colors', license: 'Internal project use', textures: [] },
    package: { path: 'assets/terrain/ew3d-ter-coa-sea-arch-001-v1-1.glb', format: 'glb', unitSystem: 'EduWorld game units', metersPerGameUnit: null },
    license: { author: 'EduWorld 3D Modeling Team', license: 'Internal project use', notes: 'User-approved original low-poly coastal point model; no image texture.' },
    preview: { color: '#8b8277', icon: 'coast' },
    glb: { url: 'assets/terrain/ew3d-ter-coa-sea-arch-001-v1-1.glb', unitSystem: 'EduWorld game units', metersPerGameUnit: null }
  });

  // Courtyard exterior used by the approved three-building entry pilot.
  register({
    "id": "glb:regional-hanok-004",
    "name": "도시형 한옥 · 출입 체험",
    "version": 1,
    "category": "building",
    "legacyType": "building",
    "dimensions": {
      "width": 5.3,
      "depth": 5.49,
      "height": 2.7883
    },
    "anchor": {
      "x": 0,
      "y": 0,
      "z": 0
    },
    "rotationAxis": "y",
    "collision": {
      "type": "box",
      "width": 5.3,
      "depth": 5.49,
      "height": 2.7883
    },
    "entrance": {
      "x": 0,
      "z": 2.64
    },
    "materials": {
      "source": "linear-vertex-colors-pbr",
      "textures": []
    },
    "package": {
      "path": "assets/library/buildings/regional-housing-62/01-hanok/ew3d-bld-res-hanok-004-v1.glb",
      "format": "glb",
      "unitSystem": "EduWorld game units",
      "metersPerGameUnit": null
    },
    "license": {
      "author": "EduWorld Project",
      "license": "Internal project use",
      "notes": "Original procedural mesh; no external mesh or image texture."
    },
    "preview": {
      "color": "#DBC7A3",
      "icon": "building"
    },
    "glb": {
      "url": "assets/library/buildings/regional-housing-62/01-hanok/ew3d-bld-res-hanok-004-v1.glb",
      "unitSystem": "EduWorld game units",
      "metersPerGameUnit": null
    }
  });

  function get(id) {
    return REGISTRY.get(id) || null;
  }

  function has(id) {
    return REGISTRY.has(id);
  }

  function list() {
    return Array.from(REGISTRY.values());
  }

  function catalog() {
    const categories = { building: [], nature: [], prop: [] };
    for (const item of REGISTRY.values()) {
      const cat = categories[item.category] ? item.category : 'prop';
      categories[cat].push(item);
    }
    return categories;
  }

  let libraryPromise=null,libraryLoaded=Boolean(Array.isArray(bundledCatalog?.assets));
  function registerLibrary(value){
    if(!value||value.schemaVersion!==1||!Array.isArray(value.assets)||value.assets.length>10000)throw Error('ASSET_CATALOG_INVALID');
    let registered=0;
    const fields=value.fields||[],items=value.assets.map(row=>Array.isArray(row)?Object.fromEntries(fields.map((field,index)=>[field,row[index]])):row);
    for(const item of items){
      if(!item||typeof item.id!=='string'||typeof item.name!=='string'||typeof (item.package?.path||item.path)!=='string')throw Error('ASSET_CATALOG_INVALID');
      if(REGISTRY.has(item.id))continue;
      register({id:item.id,name:item.name,version:1,category:item.category,legacyType:item.legacyType,
        libraryGroup:item.libraryGroup,subcategory:item.subcategory,englishName:item.englishName,sourceAssetId:item.assetId||item.sourceAssetId,interiorType:item.interiorType,walkSurface:item.walkSurface||null,
        dimensions:item.dimensions||{width:item.width,depth:item.depth,height:item.height},anchor:item.anchor||{x:0,y:0,z:0},rotationAxis:'y',
        collision:item.collision||{type:'box',width:item.collisionWidth||item.width,depth:item.collisionDepth||item.depth,height:item.height,blocking:item.blocking!==false},
        entrance:item.entrance||(Number.isFinite(item.entranceX)&&Number.isFinite(item.entranceZ)?{x:item.entranceX,z:item.entranceZ,normalX:item.entranceNormalX??0,normalZ:item.entranceNormalZ??1,source:item.entranceSource}:null),
        materials:item.materials||{source:'glb-pbr-vertex-color',license:item.license||'internal project use',textures:[]},
        package:item.package||{path:item.path,format:'glb',unitSystem:'EduWorld game units',metersPerGameUnit:null},
        license:item.license&&typeof item.license==='object'?item.license:{author:item.author||'EduWorld Project',license:item.license||'internal project use',notes:'기존 GLB 및 동봉 메타데이터 기준'},
        preview:item.preview||{color:'#84927d',icon:item.category},
        glb:{...(item.glb||{url:item.path,unitSystem:'EduWorld game units',metersPerGameUnit:null}),modelScale:item.modelScale||1},modelScale:item.modelScale||1,
        collisionRecommendation:item.collisionRecommendation,searchText:[item.name,item.englishName,item.assetId,item.sourceAssetId,item.id,item.path,item.package?.path].filter(Boolean).join(' ')});
      registered++;
    }
    libraryLoaded=true;
    return{assetCount:value.assetCount||value.assets.length,registered,families:value.families||{}};
  }
  if(libraryLoaded)registerLibrary(bundledCatalog);
  else if(Array.isArray(root.EduWorldEmbeddedCatalog?.assets))registerLibrary(root.EduWorldEmbeddedCatalog);
  function loadLibrary(){
    if(libraryLoaded)return Promise.resolve({assetCount:bundledCatalog?.assetCount||REGISTRY.size,registered:0,families:bundledCatalog?.families||{}});
    if(libraryPromise)return libraryPromise;
    if(Array.isArray(root.EduWorldEmbeddedCatalog?.assets)){
      try{return Promise.resolve(registerLibrary(root.EduWorldEmbeddedCatalog));}catch(error){return Promise.reject(error);}
    }
    libraryPromise=fetch('assets/asset-catalog.json',{credentials:'same-origin',cache:'no-cache'}).then(response=>{if(!response.ok)throw Error('ASSET_CATALOG_HTTP_'+response.status);return response.json();}).then(registerLibrary).catch(error=>{libraryPromise=null;throw error;});
    return libraryPromise;
  }

  function validate(asset) {
    if (!asset || typeof asset !== 'object') throw Error('ASSET_INVALID');
    const assetId = asset.assetId || (asset.type ? 'builtin:' + asset.type : null);
    if (!assetId || !has(assetId)) throw Error('ASSET_UNKNOWN');
    const spec = get(assetId);
    if (!Number.isFinite(asset.x) || !Number.isFinite(asset.z)) throw Error('ASSET_PLACEMENT');
    const rotation = asset.rotation ?? 0;
    const scale = asset.scale ?? 1;
    if (!Number.isFinite(rotation) || !Number.isFinite(scale) || scale < 0.4 || scale > 2.5) {
      throw Error('ASSET_TRANSFORM');
    }
    return {
      id: asset.id,
      assetId,
      type: spec.legacyType,
      x: Math.round(asset.x * 100) / 100,
      z: Math.round(asset.z * 100) / 100,
      rotation: ((rotation % 360) + 360) % 360,
      scale
    };
  }

  return Object.freeze({
    get,
    has,
    list,
    catalog,
    register,
    loadLibrary,
    libraryLoaded:()=>libraryLoaded,
    validate
  });
});
