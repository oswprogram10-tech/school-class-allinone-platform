(function (root, factory) {
  'use strict';
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.EduTerrain = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  // Landform catalog for the whole curriculum plan. Every entry is tracked here with a
  // stable id, its family, how teachers use it, and whether it is implemented. The editor
  // builds its menus only from "available" entries, so the menu never advertises
  // unfinished work. Photo items keep their original wording as the label when it differs
  // from the standard term, and entries needing curriculum review carry review:true.
  const FAMILIES = Object.freeze({
    river: '하천', coast: '해안', ocean: '해양', arid: '건조',
    glacial: '빙하', karst: '카르스트', volcanic: '화산', structural: '구조', weathering: '풍화', etc: '기타',
  });
  const KINDS = Object.freeze({
    global: '맵 전체 설정', line: '선형 지형 편집', area: '면적 지형 편집',
    stamp: '지형 스탬프', point: '점 요소 배치', layer: '수중·지하 레이어',
    process: '과정형 학습 요소', view: '표시 도구', future: '이후 단계',
  });

  // Point features: kind -> anchor rule, procedural form and size range.
  const POINTS = Object.freeze({
    waterfall: Object.freeze({ label: '폭포', anchor: 'river', form: 'falls', size: [2, 6] }),
    spring: Object.freeze({ label: '샘·용천', anchor: 'land', form: 'pool', size: [2, 5] }),
    oasis: Object.freeze({ label: '오아시스', anchor: 'land', form: 'pool', size: [4, 9], blocks: true }),
    hotspring: Object.freeze({ label: '온천', anchor: 'land', form: 'pool', size: [3, 7] }),
    geyser: Object.freeze({ label: '간헐천', anchor: 'land', form: 'cone', size: [2, 5] }),
    seastack: Object.freeze({ label: '시스택', anchor: 'sea', form: 'pillar', size: [3, 8] }),
    iceberg: Object.freeze({ label: '빙산', anchor: 'sea', form: 'ice', size: [4, 10] }),
    pothole: Object.freeze({ label: '돌개구멍', anchor: 'river', form: 'ring', size: [1.5, 4] }),
    oreum: Object.freeze({ label: '오름', anchor: 'land', form: 'cone', size: [6, 14] }),
    mushroom: Object.freeze({ label: '버섯바위', anchor: 'land', form: 'mushroom', size: [2, 5] }),
    ventifact: Object.freeze({ label: '삼릉석', anchor: 'land', form: 'pyramid', size: [1.5, 4] }),
    tafoni: Object.freeze({ label: '풍화혈', anchor: 'land', form: 'holes', size: [2, 6] }),
    tor: Object.freeze({ label: '토르', anchor: 'land', form: 'cluster', size: [3, 8] }),
    columnar: Object.freeze({ label: '주상절리', anchor: 'land', form: 'columns', size: [3, 9] }),
    arch: Object.freeze({ label: '해식아치', anchor: 'coast', form: 'arch', size: [4, 9], assetId: 'glb:sea-arch', modelScale: 6.5 }),
    seamount: Object.freeze({ label: '해산·기요', anchor: 'sea', form: 'seamount', size: [6, 14], layer: 'sea' }),
    bluehole: Object.freeze({ label: '블루홀', anchor: 'sea', form: 'bluehole', size: [5, 12], layer: 'sea' }),
    stalagmite: Object.freeze({ label: '석순', anchor: 'cave', form: 'stalagmite', size: [1.5, 5], layer: 'cave' }),
    stalactite: Object.freeze({ label: '종유석', anchor: 'cave', form: 'stalactite', size: [1.5, 5], layer: 'cave' }),
    columnpillar: Object.freeze({ label: '석주', anchor: 'cave', form: 'columnpillar', size: [1.5, 6], layer: 'cave' }),
    icepeak: Object.freeze({ label: '빙봉', anchor: 'land', form: 'icepeak', size: [3, 8] }),
    iceblock: Object.freeze({ label: '크레바스 빙하 조각', anchor: 'land', form: 'ice', size: [2, 6] }),
    boulderfield: Object.freeze({ label: '잔류 암괴 (군집)', anchor: 'land', form: 'boulders', size: [3, 10] }),
    weatheredrock: Object.freeze({ label: '풍화 암석지형', anchor: 'land', form: 'weathered', size: [3, 10] }),
    cape: Object.freeze({ label: '곶', anchor: 'coast', form: 'cape', size: [5, 12] }),
  });

  // Line features: kind -> surface look and width range. Water lines block walking.
  const LINES = Object.freeze({
    river: Object.freeze({ label: '하천', surface: 'water', width: [3, 10], blocks: true }),
    wadi: Object.freeze({ label: '와디', surface: 'dry', width: [4, 12] }),
    sinking: Object.freeze({ label: '건천', surface: 'dry', width: [3, 8] }),
    tidal: Object.freeze({ label: '간조·조석 하천', surface: 'water', width: [4, 10], blocks: true }),
    spit: Object.freeze({ label: '사주·사취·육계도', surface: 'sand', width: [3, 8] }),
    shelf: Object.freeze({ label: '대륙붕 가장자리', surface: 'shelf', width: [4, 10], layer: 'sea' }),
    slope: Object.freeze({ label: '대륙사면', surface: 'slope', width: [4, 10], layer: 'sea' }),
    rise: Object.freeze({ label: '대륙대', surface: 'rise', width: [4, 10], layer: 'sea' }),
    trench: Object.freeze({ label: '해구', surface: 'trench', width: [5, 12], layer: 'sea' }),
    moridge: Object.freeze({ label: '해령', surface: 'moridge', width: [5, 12], layer: 'sea' }),
    canyon: Object.freeze({ label: '해곡·해저협곡', surface: 'canyon', width: [3, 8], layer: 'sea' }),
    cave: Object.freeze({ label: '석회동굴 통로', surface: 'cave', width: [4, 12], layer: 'cave' }),
    lavatube: Object.freeze({ label: '용암 동굴 통로', surface: 'lava', width: [4, 10], layer: 'cave' }),
    glaciercave: Object.freeze({ label: '빙하동굴 통로', surface: 'ice', width: [4, 10], layer: 'cave' }),
    crevasse: Object.freeze({ label: '크레바스', surface: 'crevasse', width: [1.5, 5], blocks: true }),
    hanging: Object.freeze({ label: '천정천', surface: 'hanging', width: [3, 8], blocks: true }),
  });

  // Braided rivers: one compound feature with branch count and spread, drawn as two
  // anchor points. The generator splits the channel deterministically from the seed.
  const BRAIDED = Object.freeze({
    braided: Object.freeze({ label: '망류하천', width: [6, 12], branches: [2, 5], spread: [14, 34], blocks: true }),
  });

  // Area features: kind -> surface look, radius range and placement rules.
  // overlap 'strict' kinds reject water/relief overlap; 'surface' kinds are color layers.
  const AREAS = Object.freeze({
    lake: Object.freeze({ label: '작은 호수', surface: 'water', radius: [4, 12], blocks: true, overlap: 'strict', need: 'flat', flatMax: 2.5 }),
    oxbow: Object.freeze({ label: '우각호', surface: 'water', radius: [4, 12], blocks: true, overlap: 'strict', need: 'flat', flatMax: 2.5 }),
    glaciallake: Object.freeze({ label: '빙하호', surface: 'water', radius: [4, 12], blocks: true, overlap: 'strict', need: 'flat', flatMax: 3.5 }),
    craterlake: Object.freeze({ label: '화구호', surface: 'water', radius: [4, 10], blocks: true, overlap: 'strict', need: 'flat', flatMax: 4.5 }),
    lagoon: Object.freeze({ label: '석호', surface: 'water', radius: [5, 12], blocks: true, overlap: 'strict', need: 'coast', flatMax: 3 }),
    mudflat: Object.freeze({ label: '펄갯벌', surface: 'mud', radius: [4, 12], need: 'coast', flatMax: 2.5, overlap: 'surface' }),
    sandflat: Object.freeze({ label: '모래갯벌', surface: 'sandflat', radius: [4, 12], need: 'coast', flatMax: 2.5, overlap: 'surface' }),
    tidalflat: Object.freeze({ label: '갯벌', surface: 'flat', radius: [4, 12], need: 'coast', flatMax: 2.5, overlap: 'surface' }),
    sandbeach: Object.freeze({ label: '사빈', surface: 'beach', radius: [4, 12], need: 'coast', flatMax: 3.5, overlap: 'surface' }),
    dune: Object.freeze({ label: '해안 사구', aliases: ['해안사구'], surface: 'dune', radius: [2.5, 6], relief: true, need: 'coast', flatMax: 3.5, coastMax: 46, overlap: 'strict' }),
    floodplain: Object.freeze({ label: '범람원', surface: 'flood', radius: [8, 20], need: 'river', flatMax: 3, overlap: 'surface' }),
    levee: Object.freeze({ label: '자연제방', surface: 'levee', radius: [3, 7], relief: true, need: 'river', flatMax: 3.5, overlap: 'strict' }),
    backswamp: Object.freeze({ label: '배후습지', surface: 'swamp', radius: [5, 14], need: 'river', flatMax: 3, overlap: 'surface' }),
    delta: Object.freeze({ label: '삼각주', surface: 'delta', radius: [6, 16], need: 'river', flatMax: 3.5, overlap: 'surface' }),
    platform: Object.freeze({ label: '파식대', surface: 'rock', radius: [5, 14], need: 'coast', flatMax: 3, overlap: 'surface' }),
    lavafield: Object.freeze({ label: '용암 대지', surface: 'lava', radius: [6, 18], need: 'flat', flatMax: 4.5, overlap: 'surface' }),
    snowfield: Object.freeze({ label: '빙설 지대', surface: 'snow', radius: [6, 18], need: 'flat', flatMax: 4, overlap: 'surface' }),
    erg: Object.freeze({ label: '모래 사막 (에르그)', surface: 'erg', radius: [8, 20], need: 'flat', flatMax: 4, overlap: 'surface' }),
    reg: Object.freeze({ label: '자갈 사막 (레그)', surface: 'reg', radius: [8, 20], need: 'flat', flatMax: 4, overlap: 'surface' }),
    hamada: Object.freeze({ label: '암석 사막 (하마다)', surface: 'hamada', radius: [8, 20], need: 'flat', flatMax: 4, overlap: 'surface' }),
    desertpavement: Object.freeze({ label: '사막포도', surface: 'pavement', radius: [6, 18], need: 'flat', flatMax: 4, overlap: 'surface' }),
    entrenched: Object.freeze({ label: '감입곡류 계곡', surface: 'entrenched', radius: [4, 12], relief: true, need: 'river', flatMax: 5, overlap: 'river' }),
    karren: Object.freeze({ label: '카렌 (석회규)', surface: 'karren', radius: [4, 12], need: 'flat', flatMax: 4, overlap: 'surface' }),
    valleymarsh: Object.freeze({ label: '곡저평야', surface: 'floor', radius: [6, 16], need: 'river', flatMax: 3.5, overlap: 'surface' }),
    fjord: Object.freeze({ label: '피오르 수로', surface: 'fjord', radius: [6, 16], blocks: true, need: 'coast', flatMax: 5, coastMax: 74, overlap: 'surface', seaReach: true }),
    coral: Object.freeze({ label: '산호초', surface: 'coral', radius: [5, 16], need: 'sea', overlap: 'surface', layer: 'sea' }),
    brinepool: Object.freeze({ label: '해저 염수호', surface: 'brine', radius: [4, 12], need: 'sea', overlap: 'surface', layer: 'sea' }),
    abyssalplain: Object.freeze({ label: '심해저 평원', surface: 'abyss', radius: [8, 24], need: 'sea', overlap: 'surface', layer: 'sea' }),
  });

  // Terrain stamps are editor operations that bake a shaped height change into the
  // lesson's heightEdits, so undo, JSON round trips and slope checks all apply.
  // Profiles stay under the road grade limit, so stamps never break a lesson route.
  const STAMPS = Object.freeze({
    doline: Object.freeze({ label: '돌리네 (와지·싱크홀)', aliases: ['돌리네'], kind: 'point', radius: [12, 18, 24], depth: [2.2, 2.6, 3.0] }),
    crater: Object.freeze({ label: '분화구', kind: 'point', radius: [12, 18, 24], peak: [3.2, 4.6, 6.0] }),
    caldera: Object.freeze({ label: '칼데라', kind: 'point', radius: [18, 26, 34], depth: [2.6, 3.4, 4.2] }),
    meteor: Object.freeze({ label: '운석공', kind: 'point', radius: [10, 15, 21], depth: [2.0, 2.8, 3.6], rim: true }),
    mesa: Object.freeze({ label: '메사·탁상지', kind: 'point', radius: [12, 18, 24], height: [1.8, 2.4, 3.0] }),
    valley: Object.freeze({ label: 'V자곡', kind: 'line', half: [12, 16, 20], depth: [2.0, 2.6, 3.2] }),
    canyon: Object.freeze({ label: '협곡', kind: 'line', half: [7, 9, 12], depth: [2.4, 3.0, 3.6] }),
    fault: Object.freeze({ label: '단층애', kind: 'line', band: [10, 14, 18], uplift: [2.2, 2.8, 3.4] }),
    graben: Object.freeze({ label: '지구 (그라벤)', kind: 'line', band: [10, 14, 18], uplift: [-2.2, -2.8, -3.4] }),
    horst: Object.freeze({ label: '지루 (호르스트)', kind: 'line', band: [10, 14, 18], uplift: [2.6, 3.4, 4.2], double: true }),
    seacliff: Object.freeze({ label: '해식애', kind: 'line', band: [10, 14, 18], uplift: [2.6, 3.4, 4.2] }),
    coastterrace: Object.freeze({ label: '해안단구', kind: 'point', radius: [14, 20, 28], height: [1.6, 2.2, 2.8] }),
    riverterrace: Object.freeze({ label: '하안단구', kind: 'point', radius: [14, 20, 28], height: [1.4, 2.0, 2.6] }),
    alluvialfan: Object.freeze({ label: '선상지', kind: 'point', radius: [16, 22, 30], height: [1.5, 2.1, 2.7], fan: true }),
    cirque: Object.freeze({ label: '빙석구 (카르)', kind: 'point', radius: [14, 20, 26], depth: [2.0, 2.6, 3.2], asymmetric: true }),
    drumlin: Object.freeze({ label: '드럼린', kind: 'point', radius: [10, 14, 20], height: [1.6, 2.2, 2.8], asymmetric: true }),
    moraine: Object.freeze({ label: '빙퇴석 (모레인)', kind: 'line', half: [8, 11, 14], depth: [-2.0, -2.6, -3.2] }),
    esker: Object.freeze({ label: '에스커', kind: 'line', half: [5, 7, 9], depth: [-1.6, -2.2, -2.8] }),
    anticline: Object.freeze({ label: '습곡 능선 (배사)', kind: 'line', half: [12, 16, 20], depth: [-2.0, -2.6, -3.2] }),
    syncline: Object.freeze({ label: '습곡 곡 (향사)', kind: 'line', half: [12, 16, 20], depth: [2.0, 2.6, 3.2] }),
    cuesta: Object.freeze({ label: '케스타', kind: 'line', band: [12, 16, 20], uplift: [2.2, 2.8, 3.4], asymmetric: true }),
    horn: Object.freeze({ label: '혼', kind: 'point', radius: [14, 20, 26], peak: [4.0, 5.2, 6.4], sharp: true }),
    uvala: Object.freeze({ label: '우발레', kind: 'point', radius: [22, 30, 40], depth: [2.4, 3.0, 3.6] }),
    polje: Object.freeze({ label: '폴리에', kind: 'point', radius: [26, 34, 44], depth: [1.2, 1.6, 2.0], floor: true }),
    basin: Object.freeze({ label: '분지', kind: 'point', radius: [28, 36, 46], depth: [2.6, 3.2, 3.8], floor: true }),
    erosionalbasin: Object.freeze({ label: '침식분지', kind: 'point', radius: [22, 30, 38], depth: [2.0, 2.6, 3.2], floor: true, asymmetric: true }),
    shieldvolcano: Object.freeze({ label: '순상화산', kind: 'point', radius: [30, 38, 48], peak: [2.6, 3.4, 4.2], shield: true }),
    monogeneticcone: Object.freeze({ label: '단성 화산체', kind: 'point', radius: [10, 14, 20], peak: [2.8, 3.6, 4.4] }),
    cindercone: Object.freeze({ label: '원뿔화산', kind: 'point', radius: [14, 20, 26], peak: [3.6, 4.8, 6.0] }),
    uplandplain: Object.freeze({ label: '고위평탄면', kind: 'point', radius: [20, 28, 36], height: [2.2, 2.8, 3.4] }),
    hornnecks: Object.freeze({ label: '잔류 암괴지형', kind: 'point', radius: [10, 15, 21], height: [1.8, 2.4, 3.0] }),
  });

  // Process demos: deterministic, view-only terrain transformations for observing causes
  // and effects. The editor bakes them into a temporary copy; lessons stay untouched.
  const PROCESSES = Object.freeze({
    erosion: Object.freeze({ label: '하천 침식', note: '단계가 커질수록 경사가 완만해지고 골짜기가 깊어집니다.' }),
    weathering: Object.freeze({ label: '풍화', note: '단계가 커질수록 높은 곳이 낮아지고 지면이 평평해집니다.' }),
    eruption: Object.freeze({ label: '화산 분출', note: '누른 곳을 중심으로 원뿔이 자라고 주변에 재가 쌓입니다.' }),
    landslide: Object.freeze({ label: '산사태·매스무브먼트', note: '높은 곳의 흙이 아래로 이동해 사면이 무너집니다.' }),
    glacier: Object.freeze({ label: '빙하 이동', note: '가파른 골짜기가 U자로 넓고 둥글게 패입니다.' }),
    valleyglacier: Object.freeze({ label: '곡빙하 이동', note: '누른 골짜기를 따라 빙하가 내려가며 U자곡을 만듭니다. 진행 단계를 움직여 관찰하세요.' }),
    hotspot: Object.freeze({ label: '열점 화산열', note: '누른 곳을 열점으로 화산열이 순서대로 생기는 배열을 관찰합니다.' }),
  });

  const LIMITS = Object.freeze({ features: 60 });

  // Shared procedural colors for the temporary shapes. 2D and 3D renderers both read
  // these so a kind keeps one look everywhere; real assets replace them later.
  const SURFACE_2D = Object.freeze({ water:'#6fa7bf', dry:'#cbb086', sand:'#dcc491', flat:'#c9b291', mud:'#a98a68', sandflat:'#dcc9a0', beach:'#e3d3a4', dune:'#d8c08a', flood:'#b9c49a', levee:'#c2b487', swamp:'#8fa784', delta:'#d6c188', rock:'#b7b3a8', lava:'#8a5a48', snow:'#eef4f6', erg:'#e0c894', reg:'#c3b9a6', hamada:'#b3a894', coral:'#d8988c', brine:'#9db3c0', abyss:'#7f95a8', shelf:'#9fc4d0', slope:'#8fb0c4', rise:'#a3bccb', trench:'#4a6a80', moridge:'#c98f7a', canyon:'#6a8ba0', cave:'#6b5b4a', ice:'#cfe4ec', entrenched:'#8a7a5c', pavement:'#c9bda6', karren:'#a9b5a4', floor:'#c6bd9b', fjord:'#5f8fa8', crevasse:'#9fd4e8', hanging:'#6a9cb8' });
  const POINT_2D = Object.freeze({ waterfall:'#41718c', spring:'#5d9dc4', oasis:'#6fa7bf', hotspring:'#8fd0c8', geyser:'#9aa8ab', seastack:'#6f6a60', iceberg:'#dfeef2', pothole:'#41718c', oreum:'#7a5f4d', mushroom:'#b3926f', ventifact:'#a08a64', tafoni:'#a99a80', tor:'#6f6a60', columnar:'#7d7466', arch:'#6f6a60', seamount:'#c98f7a', bluehole:'#2e5a75', stalagmite:'#d9cbb2', stalactite:'#d9cbb2', columnpillar:'#e6dcc6', icepeak:'#e8f2f6', iceblock:'#d7e8ee', boulderfield:'#8d8478', weatheredrock:'#a89878', cape:'#b9a97e' });

  // Full catalog. Every photo item is tracked; entries needing curriculum review carry
  // review:true and keep the original wording.
  const CATALOG = Object.freeze([
    // 하천
    { id: 'preset-basic', family: 'river', kind: 'global', status: 'available', label: '기본 지형 프리셋', data: { preset: 'standard' }, note: '외곽·기복·길 설정만 쓰는 기본 지형. 0.4.0 저장본과 같은 결과.' },
    { id: 'preset-river-valley', family: 'river', kind: 'global', status: 'available', label: '강 계곡형 프리셋', data: { preset: 'river' }, note: '골짜기와 본류 하천 자동 생성. 길은 하천을 건너지 않음.' },
    { id: 'river-draw', family: 'river', kind: 'line', status: 'available', label: '하천 (지류·자유곡류)', aliases: ['지류하천', '자유곡류하천'], data: { line: 'river' }, note: '점을 찍어 그립니다. 여러 줄기를 그려 지류를, 곡선 점으로 자유 곡류를 표현합니다.' },
    { id: 'tidal-river', family: 'river', kind: 'line', status: 'available', label: '간조·조석 하천', aliases: ['하구'], data: { line: 'tidal' }, note: '물이 차오르는 하천 구간. 하구 표현에도 씁니다.' },
    { id: 'sinking-stream', family: 'river', kind: 'line', status: 'available', label: '건천 (소실천)', data: { line: 'sinking' }, note: '물이 마른 하천. 카르스트에서는 물이 땅속으로 사라지는 모습을 표현합니다.' },
    { id: 'meander-entrenched', family: 'river', kind: 'area', status: 'available', label: '감입곡류하천', aliases: ['감입곡류'], data: { area: 'entrenched' }, note: '하천 위에 놓아 하천선을 따라 깊게 파인 골짜기를 만듭니다. V자곡과 함께 쓰면 더 깊어집니다.' },
    { id: 'braided-river', family: 'river', kind: 'line', status: 'available', label: '망류하천', data: { braided: 'braided' }, note: '두 점을 찍으면 물길이 여러 갈래로 갈라졌다 합쳐지고 그 사이에 모래톱이 생깁니다.' },
    { id: 'superimposed-stream', family: 'river', kind: 'line', status: 'available', label: '천정천', data: { line: 'hanging' }, note: '주변 땅보다 높은 제방 위를 흐르는 하천. 하천이 주변보다 높게 보입니다.' },
    { id: 'waterfall', family: 'river', kind: 'point', status: 'available', label: '폭포', data: { point: 'waterfall' }, note: '하천에서 5칸 이내에 배치. 임시 기본 형상.' },
    { id: 'pothole', family: 'river', kind: 'point', status: 'available', label: '돌개구멍', data: { point: 'pothole' }, note: '하천바닥 소용돌이가 패인 구멍. 하천 위에 놓습니다.' },
    { id: 'spring', family: 'river', kind: 'point', status: 'available', label: '샘·용천', data: { point: 'spring' }, note: '물이 솟는 점 요소. 하천 시작점으로 함께 씁니다.' },
    { id: 'v-valley', family: 'river', kind: 'stamp', status: 'available', label: 'V자곡 (스탬프)', aliases:['V자곡'], data: { stamp: 'valley' }, note: '선을 따라 V자 골짜기를 팝니다.' },
    { id: 'canyon', family: 'river', kind: 'stamp', status: 'available', label: '협곡 (스탬프)', aliases:['협곡'], data: { stamp: 'canyon' }, note: '좁고 깊은 골짜기. V자곡보다 폭이 좁고 깊습니다.' },
    { id: 'alluvial-fan', family: 'river', kind: 'stamp', status: 'available', label: '선상지 (스탬프)', aliases:['선상지'], data: { stamp: 'alluvialfan' }, note: '산기슭에 부채꼴로 쌓인 지형.' },
    { id: 'river-terrace', family: 'river', kind: 'stamp', status: 'available', label: '하안단구 (스탬프)', aliases:['하안단구'], data: { stamp: 'riverterrace' }, note: '하천 옆 계단처럼 평평한 단.' },
    { id: 'flood-plain', family: 'river', kind: 'area', status: 'available', label: '범람원', data: { area: 'floodplain' }, note: '하천이 범람할 때 덮이는 낮은 평야. 하천 근처에 둡니다.' },
    { id: 'levee', family: 'river', kind: 'area', status: 'available', label: '자연제방', data: { area: 'levee' }, note: '하천 옆 흙이 쌓인 낮은 언덕. 하천 근처에 둡니다.' },
    { id: 'backswamp', family: 'river', kind: 'area', status: 'available', label: '배후습지', data: { area: 'backswamp' }, note: '자연제방 뒤 물이 고이는 낮은 습지.' },
    { id: 'delta', family: 'river', kind: 'area', status: 'available', label: '삼각주', data: { area: 'delta' }, note: '하천 끝에 퇴적된 부채꼴. 하천 근처에 둡니다.' },
    { id: 'lake-small', family: 'river', kind: 'area', status: 'available', label: '작은 호수', data: { area: 'lake' }, note: '평평한 땅에 만드는 둥근 물 면적.' },
    { id: 'lake-oxbow', family: 'river', kind: 'area', status: 'available', label: '우각호 (말굽호)', data: { area: 'oxbow' }, note: '초승달 모양 호수. 회전으로 방향 지정.' },
    // 해안
    { id: 'preset-coast', family: 'coast', kind: 'global', status: 'available', label: '해안형 프리셋', data: { preset: 'coast' }, note: '한쪽이 바다가 되는 해안 골격과 물가 모래색.' },
    { id: 'preset-rias', family: 'coast', kind: 'global', status: 'available', label: '리아스 해안 프리셋', aliases:['리아스 해안'], data: { preset: 'rias' }, note: '깊게 파인 만이 많은 해안 골격.' },
    { id: 'bay-shape', family: 'coast', kind: 'global', status: 'available', label: '만', data: { shape: 'bay' }, note: '땅 모양 설정의 만이 있는 해안 외곽.' },
    { id: 'cape', family: 'coast', kind: 'point', status: 'available', label: '곶', data: { point: 'cape' }, note: '물가 근처에 놓아 바다 쪽으로 돌출한 땅을 만듭니다.' },
    { id: 'sand-beach', family: 'coast', kind: 'area', status: 'available', label: '사빈', data: { area: 'sandbeach' }, note: '모래 해안 면적. 물가 근처에 둡니다.' },
    { id: 'lagoon', family: 'coast', kind: 'area', status: 'available', label: '석호', data: { area: 'lagoon' }, note: '사주 뒤 막힌 물. 물가 근처 평평한 곳.' },
    { id: 'tidal-flat', family: 'coast', kind: 'area', status: 'available', label: '갯벌', data: { area: 'tidalflat' }, note: '일반 갯벌 면적. 물가 근처 평평한 해안.' },
    { id: 'mud-flat', family: 'coast', kind: 'area', status: 'available', label: '펄갯벌', data: { area: 'mudflat' }, note: '개펄 갯벌. 짙은 색으로 구분됩니다.' },
    { id: 'sand-flat', family: 'coast', kind: 'area', status: 'available', label: '모래갯벌', data: { area: 'sandflat' }, note: '모래로 된 갯벌. 밝은 색으로 구분됩니다.' },
    { id: 'sand-dune', family: 'coast', kind: 'area', status: 'available', label: '해안 사구', aliases: ['해안사구', '사구'], data: { area: 'dune' }, note: '물가에 쌓는 모래 언덕. 길과 겹치면 거부.' },
    { id: 'spit', family: 'coast', kind: 'line', status: 'available', label: '사주·사취', aliases:['사주','사취'], data: { line: 'spit' }, note: '물가를 따라 쌓인 모래 언덕 선.' },
    { id: 'tombolo', family: 'coast', kind: 'line', status: 'available', label: '육계도', data: { line: 'spit' }, note: '섬과 육지를 잇는 모래 언덕. 사주 도구로 그립니다.' },
    { id: 'coastal-terrace', family: 'coast', kind: 'stamp', status: 'available', label: '해안단구 (스탬프)', aliases:['해안단구'], data: { stamp: 'coastterrace' }, note: '해안 옆 솟은 평평한 단.' },
    { id: 'sea-cliff', family: 'coast', kind: 'stamp', status: 'available', label: '해식애 (스탬프)', aliases:['해식애'], data: { stamp: 'seacliff' }, note: '선을 경계로 바다 쪽이 깎인 절벽.' },
    { id: 'sea-cave', family: 'coast', kind: 'layer', status: 'available', label: '해식동굴', data: { line: 'cave' }, note: '지하 보기에서 해안 절벽에 통로를 그립니다.' },
    { id: 'sea-arch', family: 'coast', kind: 'point', status: 'available', label: '해식아치', data: { point: 'arch' }, note: '사용자 승인 GLB 바위 아치. 물가에 배치합니다.' },
    { id: 'sea-stack', family: 'coast', kind: 'point', status: 'available', label: '시스택', data: { point: 'seastack' }, note: '바다 위 남은 기둥 바위. 물 위에 놓습니다.' },
    { id: 'wave-cut-platform', family: 'coast', kind: 'area', status: 'available', label: '파식대', data: { area: 'platform' }, note: '절벽 앞 평평하게 깎인 바닥.' },
    // 해양 — 수중 레이어
    { id: 'preset-archipelago', family: 'ocean', kind: 'global', status: 'available', label: '군도 프리셋', aliases:['군도'], data: { preset: 'archipelago' }, note: '여러 개의 섬이 흩어진 외곽.' },
    { id: 'coral-reef', family: 'ocean', kind: 'layer', status: 'available', label: '산호초', data: { area: 'coral' }, note: '수중 보기에서 물 위 산호 면적.' },
    { id: 'continental-shelf', family: 'ocean', kind: 'layer', status: 'available', label: '대륙붕 가장자리', aliases:['대륙붕'], data: { line: 'shelf' }, note: '수중 보기에서 얕은 바다의 경계선.' },
    { id: 'continental-slope', family: 'ocean', kind: 'layer', status: 'available', label: '대륙사면', data: { line: 'slope' }, note: '수중 보기에서 대륙붕 아래 가파른 사면.' },
    { id: 'continental-rise', family: 'ocean', kind: 'layer', status: 'available', label: '대륙대', data: { line: 'rise' }, note: '수중 보기에서 사면 아래 완만한 경사.' },
    { id: 'abyssal-plain', family: 'ocean', kind: 'layer', status: 'available', label: '심해저 평원', data: { area: 'abyssalplain' }, note: '수중 보기에서 깊고 평평한 바닥.' },
    { id: 'seamount', family: 'ocean', kind: 'layer', status: 'available', label: '해산·기요', aliases:['해산','기요'], data: { point: 'seamount' }, note: '수중 보기에서 솟은 수중 산. 기요트는 평평한 꼭대기입니다.' },
    { id: 'ocean-trench', family: 'ocean', kind: 'layer', status: 'available', label: '해구', data: { line: 'trench' }, note: '수중 보기에서 가장 깊은 골.' },
    { id: 'submarine-canyon', family: 'ocean', kind: 'layer', status: 'available', label: '해곡·해저협곡', aliases:['해곡','해저협곡'], data: { line: 'canyon' }, note: '수중 보기에서 대륙붕을 가로지르는 골짜기.' },
    { id: 'mid-ocean-ridge', family: 'ocean', kind: 'layer', status: 'available', label: '해령', data: { line: 'moridge' }, note: '수중 보기에서 해저 산맥. 구조 지형 목록에도 등장하는 같은 항목입니다.' },
    { id: 'blue-hole', family: 'ocean', kind: 'layer', status: 'available', label: '블루홀', data: { point: 'bluehole' }, note: '수중 보기에서 가라앉은 돌리네. 카르스트와 이어집니다.' },
    { id: 'brine-pool', family: 'ocean', kind: 'layer', status: 'available', label: '해저 염수호', data: { area: 'brinepool' }, note: '수중 보기에서 바닥의 짠 웅덩이.' },
    // 건조
    { id: 'preset-arid', family: 'arid', kind: 'global', status: 'available', label: '건조 기후 프리셋', data: { preset: 'arid' }, note: '모래·바위 팔레트, 사구 물결과 와디 자동 생성.' },
    { id: 'wadi', family: 'arid', kind: 'line', status: 'available', label: '와디', data: { line: 'wadi' }, note: '마른 하천. 보행을 막지 않습니다.' },
    { id: 'erg', family: 'arid', kind: 'area', status: 'available', label: '모래 사막 (에르그)', data: { area: 'erg' }, note: '모래가 쌓인 사막 면적.' },
    { id: 'reg', family: 'arid', kind: 'area', status: 'available', label: '자갈 사막 (레그)', data: { area: 'reg' }, note: '자갈로 덮인 사막 면적.' },
    { id: 'hamada', family: 'arid', kind: 'area', status: 'available', label: '암석 사막 (하마다)', data: { area: 'hamada' }, note: '바위가 드러난 사막 면적.' },
    { id: 'desert-pavement', family: 'arid', kind: 'area', status: 'available', label: '사막포도', aliases: ['사막포도'], review: true, data: { area: 'desertpavement' }, note: '자갈로 덮인 사막 표면 면적. 자갈 사막(레그)과 같은 형태로 보며, 교육과정 용어는 검토가 필요합니다.' },
    { id: 'mesa', family: 'arid', kind: 'stamp', status: 'available', label: '메사·탁상지·테이블 산', aliases: ['탁상지', '테이블 산'], data: { stamp: 'mesa' }, note: '평평한 꼭대기의 대지. 붓 크기로 반경·높이.' },
    { id: 'mushroom-rock', family: 'arid', kind: 'point', status: 'available', label: '버섯바위', data: { point: 'mushroom' }, note: '아래가 좁은 풍화 바위. 임시 형상.' },
    { id: 'ventifact', family: 'arid', kind: 'point', status: 'available', label: '삼릉석', data: { point: 'ventifact' }, note: '바람에 갈린 모서리 바위. 임시 형상.' },
    { id: 'oasis', family: 'arid', kind: 'point', status: 'available', label: '오아시스', data: { point: 'oasis' }, note: '사막의 물 웅덩이. 임시 형상.' },
    // 빙하
    { id: 'preset-glacial', family: 'glacial', kind: 'global', status: 'available', label: '빙하 지형 프리셋', data: { preset: 'glacial' }, note: 'U자 골짜기·측퇴석·녹물 하천·눈 팔레트 자동 생성.' },
    { id: 'preset-ice-sheet', family: 'glacial', kind: 'global', status: 'available', label: '빙상 프리셋', aliases:['빙상'], data: { preset: 'icesheet' }, note: '지도 대부분이 얼음으로 덮이는 극지 환경.' },
    { id: 'u-valley', family: 'glacial', kind: 'global', status: 'available', label: 'U자곡', data: { preset: 'glacial' }, note: '빙하형 프리셋이 자동으로 만듭니다. 직접 그리기는 계획입니다.' },
    { id: 'horn', family: 'glacial', kind: 'stamp', status: 'available', label: '혼', data: { stamp: 'horn' }, note: '뾰족한 봉우리를 세웁니다. 주변에 빙석구(카르)를 함께 놓으면 빙하 침식의 결과를 비교할 수 있습니다.' },
    { id: 'fjord', family: 'glacial', kind: 'area', status: 'available', label: '피오르', data: { area: 'fjord' }, note: '물가에 놓아 바다로 이어지는 깊고 좁은 수로를 만듭니다. 리아스(많은 만)와 달리 하나의 깊은 U자 수로입니다.' },
    { id: 'glacial-lake', family: 'glacial', kind: 'area', status: 'available', label: '빙하호', data: { area: 'glaciallake' }, note: '빙하가 팬 곳에 고인 호수.' },
    { id: 'crevasse', family: 'glacial', kind: 'line', status: 'available', label: '크레바스', review: true, data: { line: 'crevasse' }, note: '빙하 표면의 균열을 선으로 그립니다. 균열 위로는 걸을 수 없습니다. 용어 검토 표시는 유지합니다.' },
    { id: 'glacier-cave', family: 'glacial', kind: 'layer', status: 'available', label: '빙하동굴', aliases:['빙하동굴'], data: { line: 'glaciercave' }, note: '지하 보기에서 빙하 속 통로를 그립니다.' },
    { id: 'ice-peak', family: 'glacial', kind: 'point', status: 'available', label: '빙봉', review: true, data: { point: 'icepeak' }, note: '얼음이 쌓인 뾰족한 빙하 조각으로 표현합니다. 원본 표기를 보존하며 용어 검토가 필요합니다.' },
    { id: 'iceberg', family: 'glacial', kind: 'point', status: 'available', label: '빙산', data: { point: 'iceberg' }, note: '물 위에 떠 있는 얼음. 물 위에 놓습니다.' },
    { id: 'valley-glacier', family: 'glacial', kind: 'process', status: 'available', label: '곡빙하 이동 (과정)', aliases: ['곡빙하'], data: { process: 'valleyglacier' }, note: '과정 보기에서 골짜기를 따라 빙하가 내려가며 U자곡을 만드는 단계를 관찰합니다.' },
    { id: 'cirque', family: 'glacial', kind: 'stamp', status: 'available', label: '빙석구 (카르) 스탬프', data: { stamp: 'cirque' }, note: '의자 모양으로 팬 빙석구.' },
    { id: 'drumlin', family: 'glacial', kind: 'stamp', status: 'available', label: '드럼린 스탬프', data: { stamp: 'drumlin' }, note: '흐름 방향으로 길쭉한 언덕.' },
    { id: 'moraine', family: 'glacial', kind: 'stamp', status: 'available', label: '빙퇴석 (모레인) 스탬프', data: { stamp: 'moraine' }, note: '선을 따라 쌓인 빙하 퇴적물 능선.' },
    { id: 'esker', family: 'glacial', kind: 'stamp', status: 'available', label: '에스커 스탬프', data: { stamp: 'esker' }, note: '빙하 밑 물길이 남긴 좁은 능선.' },
    { id: 'snowfield', family: 'glacial', kind: 'area', status: 'available', label: '빙설 지대', data: { area: 'snowfield' }, note: '눈으로 덮인 면적.' },
    // 카르스트
    { id: 'preset-karst', family: 'karst', kind: 'global', status: 'available', label: '카르스트 프리셋', aliases: ['카르스트 지형'], data: { preset: 'karst' }, note: '석회암 팔레트와 여러 돌리네 자동 생성.' },
    { id: 'doline', family: 'karst', kind: 'stamp', status: 'available', label: '돌리네 (와지) 스탬프', aliases: ['돌리네'], data: { stamp: 'doline' }, note: '둥근 함몰. 붓 크기로 반경·깊이.' },
    { id: 'sinkhole', family: 'karst', kind: 'stamp', status: 'available', label: '싱크홀', data: { stamp: 'doline' }, note: '돌리네 스탬프와 같은 기능. 무너져 생긴 구멍을 가르칠 때 씁니다.' },
    { id: 'uvala', family: 'karst', kind: 'stamp', status: 'available', label: '우발레', data: { stamp: 'uvala' }, note: '돌리네가 합쳐진 넓고 얕은 함몰. 돌리네보다 큽니다.' },
    { id: 'polje', family: 'karst', kind: 'stamp', status: 'available', label: '폴리에', data: { stamp: 'polje' }, note: '카르스트 지역의 넓고 평평하게 내려앉은 분지.' },
    { id: 'karren', family: 'karst', kind: 'area', status: 'available', label: '카렌 (석회규)', data: { area: 'karren' }, note: '석회암 표면에 홈이 파인 용식 지형 면적.' },
    { id: 'limestone-cave', family: 'karst', kind: 'layer', status: 'available', label: '석회동굴', data: { line: 'cave' }, note: '지하 보기에서 동굴 통로를 그립니다.' },
    { id: 'stalagmite', family: 'karst', kind: 'layer', status: 'available', label: '석순', data: { point: 'stalagmite' }, note: '지하 보기에서 바닥에서 자라는 원뿔. 동굴 통로 위에 놓습니다.' },
    { id: 'stalactite', family: 'karst', kind: 'layer', status: 'available', label: '종유석', data: { point: 'stalactite' }, note: '지하 보기에서 천장에 매달린 원뿔.' },
    { id: 'cave-column', family: 'karst', kind: 'layer', status: 'available', label: '석주', data: { point: 'columnpillar' }, note: '석순과 종유석이 만난 기둥.' },
    // 화산
    { id: 'preset-volcanic', family: 'volcanic', kind: 'global', status: 'available', label: '화산 프리셋 (성층 화산)', aliases: ['성층 화산'], data: { preset: 'volcanic' }, note: '광장에서 떨어진 성층 화산체와 분화구 자동 생성.' },
    { id: 'crater', family: 'volcanic', kind: 'stamp', status: 'available', label: '분화구 스탬프', aliases:['분화구'], data: { stamp: 'crater' }, note: '가운데 구멍이 있는 원뿔.' },
    { id: 'caldera', family: 'volcanic', kind: 'stamp', status: 'available', label: '칼데라 스탬프', aliases:['칼데라'], data: { stamp: 'caldera' }, note: '크게 무너진 분화구. 분화구보다 넓습니다.' },
    { id: 'crater-lake', family: 'volcanic', kind: 'area', status: 'available', label: '화구호', data: { area: 'craterlake' }, note: '분화구 안에 고인 호수. 분화구 스탬프 위에 놓습니다.' },
    { id: 'oreum', family: 'volcanic', kind: 'point', status: 'available', label: '오름', data: { point: 'oreum' }, note: '제주의 작은 화산체. 임시 원뿔 형상.' },
    { id: 'monogenetic', family: 'volcanic', kind: 'stamp', status: 'available', label: '단성 화산', data: { stamp: 'monogeneticcone' }, note: '한 번 분출로 만든 작은 화산체. 분화구 스탬프를 얹으면 완성됩니다.' },
    { id: 'shield-volcano', family: 'volcanic', kind: 'stamp', status: 'available', label: '순상화산', data: { stamp: 'shieldvolcano' }, note: '낮고 넓게 완만한 화산체. 성층 화산과 비교할 수 있습니다.' },
    { id: 'cinder-cone', family: 'volcanic', kind: 'stamp', status: 'available', label: '원뿔화산', data: { stamp: 'cindercone' }, note: '가파른 원뿔 화산체. 분화구 스탬프를 얹어 완성합니다.' },
    { id: 'hot-spring', family: 'volcanic', kind: 'point', status: 'available', label: '온천', data: { point: 'hotspring' }, note: '뜨거운 물 웅덩이. 임시 형상.' },
    { id: 'geyser', family: 'volcanic', kind: 'point', status: 'available', label: '간헐천', data: { point: 'geyser' }, note: '주기적으로 솟는 온천. 임시 형상.' },
    { id: 'hotspot', family: 'volcanic', kind: 'process', status: 'available', label: '열점 화산열 (과정)', aliases: ['열점'], data: { process: 'hotspot' }, note: '과정 보기에서 누른 곳을 열점으로 화산열이 순서대로 생기는 배열을 관찰합니다.' },
    { id: 'lava-tube', family: 'volcanic', kind: 'layer', status: 'available', label: '용암 동굴', data: { line: 'lavatube' }, note: '지하 보기에서 용암 통로를 그립니다.' },
    { id: 'columnar-joint', family: 'volcanic', kind: 'point', status: 'available', label: '주상절리', data: { point: 'columnar' }, note: '육각 기둥 무리. 임시 형상.' },
    { id: 'lava-field', family: 'volcanic', kind: 'area', status: 'available', label: '용암 대지', data: { area: 'lavafield' }, note: '용암이 굳어 덮인 면적.' },
    // 구조
    { id: 'preset-structural', family: 'structural', kind: 'global', status: 'available', label: '구조 지형 프리셋', data: { preset: 'structural' }, note: '단층선 경계로 한쪽이 솟은 지괴와 지층 색 띠.' },
    { id: 'preset-plains', family: 'structural', kind: 'global', status: 'available', label: '대평원 프리셋', aliases:['대평원'], data: { preset: 'plains' }, note: '넓고 완만한 초원 지형.' },
    { id: 'pampas', family: 'structural', kind: 'global', status: 'available', label: '팜파스 프리셋', aliases: ['팜파스'], data: { preset: 'plains' }, note: '대평원 프리셋과 같은 초원 환경. 아르헨티나 팜파스를 가르칠 때 씁니다.' },
    { id: 'fault-scarp', family: 'structural', kind: 'stamp', status: 'available', label: '단층애 스탬프', data: { stamp: 'fault' }, note: '선을 경계로 한쪽을 들어 올립니다. 단층산맥은 여러 단층애로 표현합니다.' },
    { id: 'fault-range', family: 'structural', kind: 'stamp', status: 'available', label: '단층산맥', data: { stamp: 'fault' }, note: '단층애 스탬프를 여러 번 그려 표현합니다.' },
    { id: 'graben', family: 'structural', kind: 'stamp', status: 'available', label: '지구 (그라벤) 스탬프', data: { stamp: 'graben' }, note: '선을 경계로 양쪽이 내려앉은 블록.' },
    { id: 'horst', family: 'structural', kind: 'stamp', status: 'available', label: '지루 (호르스트) 스탬프', data: { stamp: 'horst' }, note: '주변보다 솟은 블록.' },
    { id: 'fold-anticline', family: 'structural', kind: 'stamp', status: 'available', label: '습곡 능선 (배사) 스탬프', data: { stamp: 'anticline' }, note: '선을 따라 솟은 습곡 능선.' },
    { id: 'fold-syncline', family: 'structural', kind: 'stamp', status: 'available', label: '습곡 곡 (향사) 스탬프', data: { stamp: 'syncline' }, note: '선을 따라 내려간 습곡 곡.' },
    { id: 'fold-range', family: 'structural', kind: 'stamp', status: 'available', label: '습곡산맥', aliases: ['고기 습곡산맥', '신기 습곡산맥'], review: true, data: { stamp: 'anticline' }, note: '습곡 능선 스탬프를 이어 그립니다. 고기·신기 구분은 자료 검토가 필요합니다.' },
    { id: 'strata-view', family: 'structural', kind: 'view', status: 'available', label: '지층 단면 보기', aliases:['지층'], data: { view: 'section' }, note: '지도에 단면선을 그으면 지층 색 띠가 있는 높이 단면을 보여 줍니다.' },
    { id: 'basin', family: 'structural', kind: 'stamp', status: 'available', label: '분지', data: { stamp: 'basin' }, note: '주변보다 넓게 내려앉은 지형. 지구와 달리 둥근 모양입니다.' },
    { id: 'erosional-basin', family: 'structural', kind: 'stamp', status: 'available', label: '침식분지', data: { stamp: 'erosionalbasin' }, note: '물이 파 내려간 한쪽이 깊은 함몰. 분지와 형태를 비교합니다.' },
    { id: 'cuesta', family: 'structural', kind: 'stamp', status: 'available', label: '케스타', review: true, data: { stamp: 'cuesta' }, note: '한쪽만 완만하고 한쪽만 급한 비대칭 능선. 회전으로 급경사 방향을 정합니다. 용어 검토 표시는 유지합니다.' },
    { id: 'valley-floor-plain', family: 'structural', kind: 'area', status: 'available', label: '곡저평야', data: { area: 'valleymarsh' }, note: '하천·계곡 바닥의 평탄한 영역. 하천 근처에 놓습니다.' },
    { id: 'pediment', family: 'structural', kind: 'area', status: 'available', label: '순상지', review: true, data: { area: 'karren' }, note: '산 기슭의 완만한 침식 면으로 표현합니다(카렌과 같은 표면 도구). 선상지와의 교육과정 구분은 검토가 필요합니다.' },
    { id: 'upland-plain', family: 'structural', kind: 'stamp', status: 'available', label: '고위평탄면', data: { stamp: 'uplandplain' }, note: '주변보다 높은 위치의 평평한 지대를 쌓습니다.' },
    // 풍화
    { id: 'tafoni', family: 'weathering', kind: 'point', status: 'available', label: '풍화혈', aliases: ['타포니'], data: { point: 'tafoni' }, note: '바위 표면의 움푭한 구멍. 임시 형상.' },
    { id: 'tor', family: 'weathering', kind: 'point', status: 'available', label: '토르', data: { point: 'tor' }, note: '풍화로 드러난 바위 봉우리 무리. 임시 형상.' },
    { id: 'weathered-rock', family: 'weathering', kind: 'point', status: 'available', label: '풍화 암석지형', data: { point: 'weatheredrock' }, note: '풍화로 모서리가 둥그런 바위 군집. 토르·버섯바위 등과 함께 배치할 수 있습니다.' },
    { id: 'residual-boulder', family: 'weathering', kind: 'point', status: 'available', label: '잔류 암괴지형', review: true, data: { point: 'boulderfield' }, note: '풍화 후 남은 바위 군집으로 배치합니다. 원본 표기를 보존하며 용어 범위 확인이 필요합니다.' },
    { id: 'weathering-process', family: 'weathering', kind: 'process', status: 'available', label: '풍화 진행 (과정)', data: { process: 'weathering' }, note: '과정 보기에서 단계에 따라 지면이 풍화되는 모습을 관찰합니다.' },
    // 기타
    { id: 'meteor-crater', family: 'etc', kind: 'stamp', status: 'available', label: '운석공 스탬프', aliases:['운석공'], data: { stamp: 'meteor' }, note: '운석이 떨어져 생긴 구멍과 둔덕.' },
    { id: 'mass-movement', family: 'etc', kind: 'process', status: 'available', label: '매스무브먼트 (과정)', aliases: ['산사태', '매스무브먼트'], data: { process: 'landslide' }, note: '과정 보기에서 산사태로 흙이 이동하는 모습을 관찰합니다.' },
    { id: 'erosion-process', family: 'river', kind: 'process', status: 'available', label: '하천 침식 (과정)', data: { process: 'erosion' }, note: '과정 보기에서 골짜기가 깊어지는 모습을 관찰합니다.' },
    { id: 'eruption-process', family: 'volcanic', kind: 'process', status: 'available', label: '화산 분출 (과정)', data: { process: 'eruption' }, note: '과정 보기에서 화산이 자라는 모습을 관찰합니다.' },
    { id: 'glacier-process', family: 'glacial', kind: 'process', status: 'available', label: '빙하 이동 (과정)', data: { process: 'glacier' }, note: '과정 보기에서 골짜기가 U자로 패이는 모습을 관찰합니다.' },
    { id: 'process-view', family: 'etc', kind: 'view', status: 'available', label: '과정 보기', data: { view: 'process' }, note: '과정을 고르고 지도를 누른 뒤 단계를 움직여 원인과 결과를 관찰합니다. 수업 자료는 바뀌지 않습니다.' },
    { id: 'sea-layer-view', family: 'ocean', kind: 'view', status: 'available', label: '수중 보기', data: { view: 'sea' }, note: '수중 레이어 지형을 표시하거나 숨깁니다.' },
    { id: 'cave-layer-view', family: 'karst', kind: 'view', status: 'available', label: '지하 보기', data: { view: 'cave' }, note: '지하 레이어 지형을 표시하거나 숨깁니다.' },
  ].map(Object.freeze));

  function available() { return CATALOG.filter(entry => entry.status === 'available'); }
  function entry(id) { return CATALOG.find(item => item.id === id) || null; }
  function availableTools() {
    const tools = [];
    for (const e of available()) {
      if (e.data?.line) tools.push({ id: e.id, label: e.label, usage: 'line', kind: e.data.line, layer: (LINES[e.data.line] || POINTS[e.data.line] || {}).layer || null });
      else if (e.data?.area) tools.push({ id: e.id, label: e.label, usage: 'area', kind: e.data.area, layer: (AREAS[e.data.area] || {}).layer || null });
      else if (e.data?.point) tools.push({ id: e.id, label: e.label, usage: 'point', kind: e.data.point, layer: POINTS[e.data.point]?.layer || null });
      else if (e.data?.stamp) tools.push({ id: e.id, label: e.label, usage: 'stamp', kind: e.data.stamp });
    }
    return tools;
  }
  function availablePresets() {
    const presets = new Set();
    for (const e of available()) if (e.data?.preset) presets.add(e.data.preset);
    return [...presets];
  }

  return Object.freeze({ FAMILIES, KINDS, CATALOG, POINTS, LINES, AREAS, BRAIDED, STAMPS, PROCESSES, LIMITS, SURFACE_2D, POINT_2D, available, entry, availableTools, availablePresets });
});
