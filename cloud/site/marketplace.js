'use strict';
/* Unified teacher marketplace: search, detail, copy-to-account, verified file download.
   Server re-verifies role, publish state, approval binding and version on every request;
   the UI never treats hidden buttons as an access control. */

const $ = id => document.getElementById(id);
const sessionState = $('session-state'), statusLine = $('market-status'), grid = $('result-grid'),
  moreButton = $('more-button'), detailDialog = $('detail-dialog'), detailBody = $('detail-body'),
  shareDialog = $('share-dialog'), mineDialog = $('mine-dialog'), mineBody = $('mine-body'),
  reportDialog = $('report-dialog'), reportBody = $('report-body'),
  paymentOrdersDialog = $('payment-orders-dialog'), paymentOrdersBody = $('payment-orders-body'),
  collectionsDialog = $('collections-dialog'), collectionList = $('collection-list'),
  collectionDetail = $('collection-detail'), collectionItems = $('collection-items'),
  copyDialog = $('copy-dialog'), copyResult = $('copy-result'), moreFilters = $('more-filters');

let actor = null;
let isReviewer = false;
let paymentConfig = { enabled: false };
let handledHash = '';
let filtersInitialized = false;
let state = { tab: 'all', q: '', subject: '', grade: '', bundle: '', qtype: '', category: '',
  runtime: '', ready: '', standard: '', duration: '', device: '', material: '', review: '',
  material_subtype: '', app_kind: '',
  cursor: null, nextCursor: null, items: [], detail: '', detailType: '',
  collections: [], openCollection: '', copyItem: null };

async function call(path, body) {
  const options = body === undefined ? { cache: 'no-store' }
    : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  const response = await fetch(path, options);
  if (response.status === 401) {
    sessionState.textContent = '세션 만료';
    throw Object.assign(Error('세션이 만료되었습니다. 다시 로그인해 주세요.'), { expired: true });
  }
  let data = {};
  try { data = await response.json(); } catch { data = {}; }
  if (!response.ok) throw Error(data.error || '요청을 완료하지 못했습니다.');
  return data;
}

// 설치판 호환 (plan P5): same ZIP checked against the installed version's package rules.
function localCompatText(local) {
  if (!local || typeof local.compatible !== 'boolean') return '설치판 호환 확인 전';
  return local.compatible ? '설치판 호환' : '설치판 설치 불가';
}

function popup(message, isError = false) {
  statusLine.textContent = message;
  statusLine.classList.toggle('error', isError);
  if (isError) window.marketAlert?.(message);
}

function fmtDate(value) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleDateString('ko-KR');
}
function fmtBytes(value) {
  const n = Number(value);
  if (!Number.isFinite(n) || n < 0) return '';
  if (n < 1024) return n + ' B';
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
  return (n / 1024 / 1024).toFixed(1) + ' MB';
}
function won(value) { return Number(value || 0).toLocaleString('ko-KR') + '원'; }

function activeFilterCount(s) {
  const keys = ['subject', 'grade', 'bundle', 'qtype', 'category', 'runtime', 'ready',
    'standard', 'duration', 'device', 'material', 'review'];
  let count = 0;
  for (const key of keys) {
    if (s && s[key] != null && String(s[key]).trim() !== '') count += 1;
  }
  if (s && s.tab === 'class_material') {
    if (s.material_subtype) count += 1;
    if (s.app_kind) count += 1;
  }
  return count;
}
function fitFilterValue(text) {
  const value = String(text == null ? '' : text).trim();
  return value === '미기록' ? 'unknown' : value;
}
function fitFilterLabel(value) {
  return value === 'unknown' ? '미기록' : value;
}
function materialFilterState(subtype, appKind) {
  return { material_subtype: subtype || '', app_kind: subtype === 'app' ? (appKind || '') : '' };
}

async function loadPortOneSdk() {
  if (window.PortOne?.requestPayment) return window.PortOne;
  await new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = 'https://cdn.portone.io/v2/browser-sdk.js';
    script.async = true;
    script.onload = resolve;
    script.onerror = () => reject(Error('PortOne 결제 화면을 불러오지 못했습니다.'));
    document.head.append(script);
  });
  if (!window.PortOne?.requestPayment) throw Error('PortOne 결제 화면을 사용할 수 없습니다.');
  return window.PortOne;
}

async function buyTestItem(detail) {
  if (!paymentConfig.enabled) throw Error('PortOne 테스트 결제가 아직 설정되지 않았습니다.');
  if (!window.crypto?.randomUUID) throw Error('이 브라우저에서는 안전한 주문 키를 만들 수 없습니다.');
  const order = await call('/api/marketplace/payments/orders', {
    type: detail.type, id: detail.id, idempotency_key: crypto.randomUUID(),
  });
  if (order.already_paid || order.can_access) {
    popup('이미 이용 권한이 있습니다.');
    await openDetail(detail.id, detail.type, { writeUrl: false });
    return;
  }
  const portOne = await loadPortOneSdk();
  const returnUrl = new URL(location.href);
  returnUrl.searchParams.set('marketplace_payment_order', order.order_id);
  const result = await portOne.requestPayment({
    storeId: paymentConfig.store_id,
    channelKey: paymentConfig.channel_key,
    paymentId: order.payment_id,
    orderName: order.title,
    totalAmount: order.amount_krw,
    currency: 'CURRENCY_KRW',
    payMethod: 'CARD',
    redirectUrl: returnUrl.href,
  });
  if (result?.code) throw Error(result.message || '테스트 결제가 완료되지 않았습니다.');
  const paymentId = result?.paymentId || order.payment_id;
  const confirmed = await call('/api/marketplace/payments/complete', {
    order_id: order.order_id, payment_id: paymentId,
  });
  popup(confirmed.status === 'paid'
    ? 'PortOne 테스트 결제를 확인하고 이용 권한을 부여했습니다.'
    : '결제 상태를 확인했습니다.');
  await search(true);
  await openDetail(detail.id, detail.type, { writeUrl: false });
}

async function finishReturnedPayment() {
  const params = new URLSearchParams(location.search);
  const orderId = params.get('marketplace_payment_order');
  if (!orderId) return;
  const paymentId = params.get('paymentId');
  const providerCode = params.get('code');
  params.delete('marketplace_payment_order');
  params.delete('paymentId'); params.delete('code'); params.delete('message');
  history.replaceState(null, '', location.pathname + (params.size ? '?' + params : '') + location.hash);
  if (providerCode) {
    popup('PortOne에서 결제가 완료되지 않았습니다. 주문 내역에서 상태를 확인할 수 있습니다.', true);
    return;
  }
  if (!paymentId) {
    popup('결제 확인 정보가 돌아오지 않았습니다. 결제 내역에서 상태를 확인해 주세요.', true);
    return;
  }
  try {
    const result = await call('/api/marketplace/payments/complete', {
      order_id: orderId, payment_id: paymentId,
    });
    popup(result.status === 'paid'
      ? 'PortOne 테스트 결제를 확인하고 이용 권한을 부여했습니다.'
      : '결제 상태를 확인했습니다.');
  } catch (error) { popup(error.message, true); }
}

/* URL state: everything lives in the hash so refresh/back/login-return keep it. */
function readHash() {
  const params = new URLSearchParams(location.hash.replace(/^#/, ''));
  state.tab = ['all', 'problem', 'game', 'class_material', 'game_content'].includes(params.get('tab')) ? params.get('tab') : 'all';
  state.q = params.get('q') || '';
  state.subject = params.get('subject') || '';
  state.grade = params.get('grade') || '';
  state.bundle = params.get('bundle') || '';
  state.qtype = params.get('qtype') || '';
  state.category = params.get('category') || '';
  state.runtime = params.get('runtime') || '';
  state.ready = params.get('ready') || '';
  state.standard = params.get('standard') || '';
  state.duration = params.get('duration') || '';
  state.device = params.get('device') || '';
  state.material = params.get('material') || '';
  state.review = params.get('review') || '';
  state.material_subtype = params.get('material_subtype') || '';
  state.app_kind = params.get('app_kind') || '';
  state.detail = params.get('id') || '';
  state.detailType = ['problem', 'game', 'class_material', 'game_content'].includes(params.get('type')) ? params.get('type') : '';
  // Type-specific filters only make sense on their own tab.
  if (state.tab === 'problem') { state.ready = ''; state.runtime = ''; state.category = ''; state.material_subtype = ''; state.app_kind = ''; }
  if (state.tab === 'game') { state.qtype = ''; state.bundle = ''; state.material_subtype = ''; state.app_kind = ''; }
  if (state.tab === 'class_material') {
    state.bundle = ''; state.qtype = ''; state.category = ''; state.runtime = '';
    state.ready = ''; state.standard = ''; state.duration = ''; state.device = ''; state.material = '';
  }
  if (state.tab !== 'class_material') {
    state.material_subtype = ''; state.app_kind = '';
  }
  if (state.tab === 'game_content') clearGameContentFilters();
}
// Game content has no game/problem/classroom-fit metadata (the server skips it when those are set),
// so that tab only keeps the search text, subject and grade.
function clearGameContentFilters() {
  for (const key of ['bundle', 'qtype', 'category', 'runtime', 'ready', 'standard', 'duration',
    'device', 'material', 'review', 'material_subtype', 'app_kind']) state[key] = '';
}
function writeHash() {
  const params = new URLSearchParams();
  if (state.tab !== 'all') params.set('tab', state.tab);
  if (state.q) params.set('q', state.q);
  if (state.subject) params.set('subject', state.subject);
  if (state.grade) params.set('grade', state.grade);
  if (state.bundle) params.set('bundle', state.bundle);
  if (state.qtype) params.set('qtype', state.qtype);
  if (state.category) params.set('category', state.category);
  if (state.runtime) params.set('runtime', state.runtime);
  if (state.ready) params.set('ready', state.ready);
  if (state.standard) params.set('standard', state.standard);
  if (state.duration) params.set('duration', state.duration);
  if (state.device) params.set('device', state.device);
  if (state.material) params.set('material', state.material);
  if (state.review) params.set('review', state.review);
  if (state.material_subtype) params.set('material_subtype', state.material_subtype);
  if (state.app_kind) params.set('app_kind', state.app_kind);
  if (state.detail) { params.set('id', state.detail); params.set('type', state.detailType); }
  const next = '#' + params.toString();
  if (location.hash !== next) history.pushState(null, '', location.pathname + location.search + next);
  handledHash = next;
}

/* Safe login redirect: only the same-site marketplace path is accepted as a return target. */
function gotoLogin() {
  const target = '/marketplace.html' + location.hash;
  const url = new URL('/교사용_프로그램/essay.html', location.origin);
  url.searchParams.set('next', target);
  location.assign(url.href);
}

async function boot() {
  readHash();
  handledHash = location.hash;
  syncControls();
  try {
    actor = await call('/api/essay/session');
  } catch {
    actor = null;
  }
  if (actor?.role !== 'teacher') {
    sessionState.textContent = '교사 로그인 필요';
    popup('조회·공유·다운로드는 교사 로그인이 필요합니다. 로그인 화면으로 이동합니다.');
    gotoLogin();
    return;
  }
  sessionState.textContent = (actor.name || '교사') + ' · 로그인됨';
  try { paymentConfig = await call('/api/marketplace/payments/config'); }
  catch { paymentConfig = { enabled: false }; }
  $('open-payment-orders').hidden = paymentConfig.enabled !== true;
  await finishReturnedPayment();
  try {
    const reportAccess = await call('/api/marketplace/reports');
    $('open-reports').hidden = reportAccess.reviewer !== true;
    isReviewer = reportAccess.reviewer === true;
  } catch { $('open-reports').hidden = true; }
  await search(true);
  if (state.detail) openDetail(state.detail, state.detailType, { writeUrl: false });
  const syncFromLocation = async () => {
    const currentHash = location.hash;
    if (currentHash === handledHash) return;
    handledHash = currentHash;
    readHash(); syncControls();
    if (!state.detail && detailDialog.open) detailDialog.close();
    await search(true);
    if (state.detail) openDetail(state.detail, state.detailType, { writeUrl: false });
  };
  window.addEventListener('hashchange', syncFromLocation);
  window.addEventListener('popstate', syncFromLocation);
}

function syncControls() {
  for (const tab of document.querySelectorAll('.tab')) tab.setAttribute('aria-selected', String(tab.dataset.tab === state.tab));
  $('search-input').value = state.q;
  $('filter-subject').value = state.subject;
  $('filter-grade').value = state.grade;
  $('filter-bundle').value = state.bundle;
  $('filter-qtype').value = state.qtype;
  $('filter-category').value = state.category;
  $('filter-runtime').value = state.runtime;
  $('filter-ready').value = state.ready;
  $('filter-standard').value = state.standard;
  $('filter-duration').value = state.duration;
  $('filter-device').value = fitFilterLabel(state.device);
  $('filter-material').value = fitFilterLabel(state.material);
  $('filter-review').value = state.review;
  if ($('filter-material-subtype')) $('filter-material-subtype').value = state.material_subtype;
  if ($('filter-app-kind')) $('filter-app-kind').value = state.app_kind;
  if (!filtersInitialized) {
    filtersInitialized = true;
    if (activeFilterCount(state) > 0) moreFilters.open = true;
  }
  applyFilterVisibility();
  updateFilterCount();
}
function updateFilterCount() {
  const badge = moreFilters.querySelector('.filter-count');
  if (!badge) return;
  const count = activeFilterCount(state);
  badge.textContent = count ? '· ' + count + '개 적용' : '';
  badge.hidden = count === 0;
}
function applyFilterVisibility() {
  $('fit-row').hidden = state.tab === 'game_content';
  $('fit-group-title').hidden = state.tab === 'game_content';
  for (const label of document.querySelectorAll('[data-filter]')) {
    if (state.tab === 'class_material') {
      label.hidden = label.id === 'filter-app-kind-wrap'
        ? state.material_subtype !== 'app'
        : label.dataset.filter !== 'class_material';
    } else if (label.dataset.filter === 'class_material') {
      label.hidden = true;
    } else {
      label.hidden = state.tab !== 'all' && label.dataset.filter !== state.tab;
    }
  }
}

function searchParams(reset) {
  const params = new URLSearchParams({ type: state.tab === 'all' ? 'all' : state.tab });
  if (state.q) params.set('q', state.q);
  if (state.subject) params.set('subject', state.subject);
  if (state.grade) params.set('grade', state.grade);
  if (state.bundle) params.set('bundle', state.bundle);
  if (state.qtype) params.set('qtype', state.qtype);
  if (state.category) params.set('category', state.category);
  if (state.runtime) params.set('runtime', state.runtime);
  if (state.ready) params.set('ready', state.ready);
  if (state.standard) params.set('standard', state.standard);
  if (state.duration) params.set('duration', state.duration);
  if (state.device) params.set('device', state.device);
  if (state.material) params.set('material', state.material);
  if (state.review) params.set('review', state.review);
  if (state.tab === 'class_material') {
    if (state.material_subtype) params.set('subtype', state.material_subtype);
    if (state.app_kind) params.set('app_kind', state.app_kind);
  }
  params.set('sort', 'newest');
  params.set('page_size', '20');
  if (!reset && state.nextCursor) params.set('cursor', state.nextCursor);
  return params;
}

async function search(reset) {
  if (reset) { state.items = []; state.nextCursor = null; grid.replaceChildren(); moreButton.hidden = true; }
  statusLine.textContent = '자료를 불러오는 중입니다…';
  statusLine.classList.remove('error');
  try {
    const data = await call('/api/marketplace/search?' + searchParams(!state.items.length));
    state.items = state.items.concat(data.items);
    state.nextCursor = data.next_cursor;
    renderResults(data.items.length === 0 && reset);
    statusLine.textContent = state.items.length
      ? `${state.items.length}개 자료를 표시합니다.` + (data.next_cursor ? ' 다음 페이지를 이어서 볼 수 있습니다.' : '')
      : state.tab === 'game_content' && !state.q && !state.subject && !state.grade
        ? '아직 나눈 게임 자료가 없습니다.'
        : '검색 조건에 맞는 게시 자료가 없습니다. 검색어나 필터를 바꿔 보세요.';
    moreButton.hidden = !data.next_cursor;
  } catch (error) {
    if (error.expired) { popup(error.message, true); return; }
    grid.replaceChildren();
    popup(error.message || '자료를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.', true);
  }
}

function renderResults(empty) {
  if (empty) { grid.replaceChildren(); return; }
  grid.replaceChildren();
  for (const item of state.items) grid.append(card(item));
}

function fitChips(item) {
  const fit = item.fit || {};
  const duration = { under20: '20분 이하', '20to40': '21~40분', over40: '40분 초과' };
  const review = { reviewed: '검토 완료', approved: '승인됨', partial: '검토 일부',
    unreviewed: '검토 안 됨', rejected: '반려', revoked: '철회', unknown: '검토 확인 불가' };
  const chips = [];
  if (fit.duration_bucket) chips.push(fit.duration_bucket === 'unknown'
    ? '소요 시간 미기록' : duration[fit.duration_bucket] || fit.duration_bucket);
  if ((fit.standards || []).length) chips.push('성취기준 ' + fit.standards.length + '개');
  chips.push(review[(fit.review || {}).status] || '검토 확인 불가');
  if (fit.devices_recorded === false) chips.push('기기 미기록');
  else if ((fit.required_devices || []).length) chips.push('기기: ' + fit.required_devices.slice(0, 2).join('·'));
  if (fit.materials_recorded === false) chips.push('준비물 미기록');
  else if ((fit.required_materials || []).length) chips.push('준비물: ' + fit.required_materials.slice(0, 2).join('·'));
  return chips;
}


const MATERIAL_SUBTYPES = {
  pdf: 'PDF', hwp: '한글 파일', ppt: 'PPT', video: '동영상', audio: '음악', app: '애플리케이션'
};
const BUILTIN_PLAY_LABELS = {
  browser: '브라우저 게임', together: '함께 하는 게임', content: '문항 활동'
};
const BUILTIN_PLAY_NOTES = {
  browser: '학생이 브라우저에서 바로 실행합니다.',
  together: '교사가 게임 관제실에서 학급 방을 열면 학생이 함께 참여합니다.',
  content: '교사가 준비한 문항 세트로 진행합니다.'
};
const APP_KINDS = {
  web: '웹 앱', installer: '설치형 실행 파일'
};
// Game content shares (GAME-S5). Names for known ids; anything else is shown as the id itself.
const GAME_CONTENT_GAMES = { 'tg-edu-runner-3d': '에듀런 3D', 'tg-eduworld-3d': 'EduWorld 3D' };
const GAME_CONTENT_KINDS = { question_set: '문제 세트', lesson: '수업' };
function gameContentGameName(gameId) {
  return Object.prototype.hasOwnProperty.call(GAME_CONTENT_GAMES, gameId) ? GAME_CONTENT_GAMES[gameId] : String(gameId || '');
}
function gameContentKindName(kind) {
  return Object.prototype.hasOwnProperty.call(GAME_CONTENT_KINDS, kind) ? GAME_CONTENT_KINDS[kind] : String(kind || '');
}
function gameContentLabel(item) {
  return [gameContentGameName(item.game_id), gameContentKindName(item.kind)].filter(Boolean).join(' · ');
}

function card(item) {
  const box = document.createElement('article');
  box.className = 'market-card';
  const isMaterial = item.type === 'class_material';
  const isGameContent = item.type === 'game_content';
  const badge = document.createElement('span');
  badge.className = 'badge ' + (item.type === 'problem' ? 'badge-problem' : isMaterial ? 'badge-material'
    : isGameContent ? 'badge-game-content' : 'badge-game');
  badge.textContent = item.type === 'problem' ? (item.bundle ? '문항 묶음' : '문항') : isMaterial ? '수업 자료'
    : isGameContent ? '게임 자료' : '게임';
  const title = document.createElement('h3');
  const link = document.createElement('a');
  link.href = '#'; link.textContent = item.title || '(제목 없음)';
  link.addEventListener('click', event => { event.preventDefault(); openDetail(item.id, item.type); });
  title.append(link);
  const desc = document.createElement('p'); desc.className = 'desc';
  desc.textContent = item.description || '공유 설명이 없습니다.';
  const meta = document.createElement('div'); meta.className = 'market-meta';
  const chips = [];
  if (isGameContent && gameContentLabel(item)) chips.push(gameContentLabel(item));
  if (item.subject) chips.push(item.subject);
  if (item.grade_band) chips.push(item.grade_band);
  if (item.unit) chips.push(item.unit);
  if (item.category) chips.push(item.category);
  for (const tag of (item.tags || []).slice(0, 4)) chips.push('#' + tag);
  for (const text of chips) { const chip = document.createElement('span'); chip.className = 'chip'; chip.textContent = text; meta.append(chip); }
  if (item.type === 'class_material') {
    const subChip = document.createElement('span');
    subChip.className = 'chip';
    subChip.textContent = MATERIAL_SUBTYPES[item.subtype] || item.subtype || '수업 자료';
    meta.append(subChip);

    if (item.subtype === 'app' && item.app_kind) {
      const appChip = document.createElement('span');
      appChip.className = 'chip';
      appChip.textContent = APP_KINDS[item.app_kind] || item.app_kind;
      meta.append(appChip);
    }

    const sizeChip = document.createElement('span');
    sizeChip.className = 'chip';
    sizeChip.textContent = fmtBytes(item.size_bytes || item.package_bytes || 0);
    meta.append(sizeChip);

    if (item.subtype === 'app') {
      const revChip = document.createElement('span');
      revChip.className = 'chip';
      revChip.textContent = item.app_review_status === 'reviewed' ? '앱 검토 완료' : '앱 검토 대기';
      meta.append(revChip);
    }
  }
  if (item.type === 'game' && item.source_type === 'builtin') {
    // The category chip above already names the play style.
    for (const text of [item.in_library ? '게임 관제실에 담김' : '게임 관제실에 아직 없음']) {
      const chip = document.createElement('span');
      chip.className = 'chip' + (item.in_library ? ' library-chip' : '');
      chip.textContent = text;
      meta.append(chip);
    }
  } else if (item.type === 'game') {
    const pubChip = document.createElement('span');
    pubChip.className = 'chip';
    pubChip.textContent = '공개 게시됨';
    meta.append(pubChip);

    const dlChip = document.createElement('span');
    dlChip.className = 'chip';
    dlChip.textContent = item.can_download !== false ? 'ZIP 다운로드 가능' : '다운로드 불가';
    meta.append(dlChip);

    const ready = document.createElement('span');
    ready.className = 'chip';
    if (item.runtime === 'server') {
      ready.textContent = item.not_ready_reason || '게임 관제실에서 학급에 설치한 뒤 실행 가능';
    } else {
      ready.textContent = item.ready_to_run ? '온라인 실행 준비됨' : (item.not_ready_reason || '소스 패키지만 제공');
    }
    meta.append(ready);
    if (item.runtime !== 'server') {
      const local = document.createElement('span');
      local.className = 'chip local-compat-chip';
      local.textContent = localCompatText(item.local_compat);
      if (item.local_compat && item.local_compat.reasons && item.local_compat.reasons[0]) local.title = item.local_compat.reasons[0];
      meta.append(local);
    }
  }
  if (item.payment_required) {
    const chip = document.createElement('span'); chip.className = 'chip payment-chip';
    chip.textContent = item.can_access ? '테스트 구매 완료' : `테스트 가격 ${won(item.price_krw)}`;
    meta.append(chip);
  }
  if (item.source_type !== 'builtin' && !isGameContent) for (const text of fitChips(item)) {
    const chip = document.createElement('span'); chip.className = 'chip fit-chip'; chip.textContent = text; meta.append(chip);
  }
  const foot = document.createElement('div'); foot.className = 'card-foot';
  const when = document.createElement('span'); when.className = 'when';
  when.textContent = isGameContent ? fmtDate(item.published_at)
    : item.source_type === 'builtin' ? '생각쑥쑥 기본 제공' : `v${item.version || '?'} · ${fmtDate(item.published_at)}` + (item.type === 'problem' && item.problem_count > 1 ? ` · ${item.problem_count}문항` : '');
  const open = document.createElement('button'); open.type = 'button'; open.className = 'pill pill-ghost';
  open.textContent = '상세 보기';
  open.addEventListener('click', () => openDetail(item.id, item.type));
  foot.append(when, open);
  if (item.is_owner) { const mine = document.createElement('span'); mine.className = 'mine-tag'; mine.textContent = '내 게시물'; foot.append(mine); }
  box.append(badge, title, desc, meta, foot);
  box.classList.add('has-cover');
  box.prepend(coverCell(item, 96, 'mk-card-cover'));
  return box;
}

/* MKCOVER: the small cover cell of a card or detail. The ratio is fixed from the row's cover
   size (or the poster ratio) before the picture arrives, so the list does not jump. A material
   without a cover, or whose cover cannot be loaded, shows its automatic poster. */
function coverCell(item, width, className) {
  const cell = document.createElement('div');
  cell.className = className;
  const ratio = window.MarketPoster ? window.MarketPoster.ratio(item) : { w: 3, h: 4 };
  cell.style.aspectRatio = ratio.w + ' / ' + ratio.h;
  const img = document.createElement('img');
  img.alt = (item.title ? item.title + ' ' : '') + '표지';
  img.width = width; img.height = Math.round(width * ratio.h / ratio.w);
  img.loading = 'lazy'; img.decoding = 'async';
  const showPoster = () => {
    if (!window.MarketPoster) { cell.hidden = true; return; }
    window.MarketPoster.thumbUrl(item, width * 2).then(url => { img.src = url; }, () => { cell.hidden = true; });
  };
  if (item.cover && item.cover.w && window.MarketCover) {
    img.addEventListener('error', showPoster, { once: true });
    img.src = window.MarketCover.coverUrl(item.type, item.id, item.cover);
  } else showPoster();
  cell.append(img);
  return cell;
}

/* Keep the open list in step after a cover changed (no new search). */
function syncCardCover(kind, id, cover) {
  const found = state.items.find(item => item.type === kind && item.id === id);
  if (!found) return;
  found.cover = cover;
  renderResults(false);
}

/* Detail dialog: show the cover or poster on top; reviewers get "표지만 내리기". */
function decorateDetail(detail) {
  if (!detail || !detail.type || !detail.id) return;
  detailBody.prepend(coverCell(detail, 132, 'mk-detail-cover'));
  if (isReviewer && detail.cover && window.MarketCover) {
    const actions = document.createElement('div'); actions.className = 'dialog-actions';
    actions.append(actionButton('표지만 내리기', false, async () => {
      if (!await marketConfirm('이 자료의 표지 그림만 내릴까요? 자료는 그대로 두며, 올린 교사는 새 표지를 다시 올릴 수 있습니다.',
        { okLabel: '표지 내리기', danger: true })) return;
      await window.MarketCover.removeByReviewer(detail.type, detail.id);
      syncCardCover(detail.type, detail.id, null);
      popup('표지를 내렸습니다. 자료는 그대로 남아 있습니다.');
      await openDetail(detail.id, detail.type, { writeUrl: false });
    }));
    detailBody.append(actions);
  }
}

async function openDetail(id, type, { writeUrl = true } = {}) {
  if (!type) {
    const found = state.items.find(item => item.id === id);
    type = found ? found.type : '';
  }
  if (!type) { popup('자료 유형을 확인할 수 없습니다. 목록에서 다시 열어 주세요.', true); return; }
  statusLine.textContent = '상세 정보를 불러오는 중입니다…';
  try {
    const detail = await call('/api/marketplace/item?type=' + encodeURIComponent(type) + '&id=' + encodeURIComponent(id));
    renderDetail(detail);
    decorateDetail(detail);
    state.detail = id;
    state.detailType = type;
    if (writeUrl) writeHash();
    detailDialog.showModal();
    statusLine.textContent = '';
  } catch (error) {
    popup(error.message, error.expired);
  }
}

function actionButton(label, primary, fn) {
  const button = document.createElement('button');
  button.type = 'button'; button.className = 'pill ' + (primary ? 'pill-solid' : 'pill-ghost');
  button.textContent = label;
  button.addEventListener('click', async () => {
    if (button.disabled) return;
    button.disabled = true;
    try { await fn(); } catch (error) { popup(error.message, true); } finally { button.disabled = false; }
  });
  return button;
}

function download(kind, id, version) {
  const params = new URLSearchParams({ type: kind, id });
  if (version) params.set('version', version);
  // Authenticated download: the browser session cookie authorizes the response and
  // the server re-verifies publish state, approval binding and version.
  window.location.assign('/api/marketplace/download?' + params.toString());
}

const REVIEW_LABELS = { reviewed: '검토 완료', approved: '승인됨', partial: '검토 일부 완료',
  unreviewed: '검토 기록 없음', rejected: '검토 반려', revoked: '검토 철회', unknown: '검토 확인 불가' };

function metadataOrigin(fit, field) {
  const source = (fit.metadata_provenance || {})[field];
  return source === 'reviewer' ? ' · 검토자 확인'
    : source === 'author' ? ' · 게시자 입력' : '';
}

function fitRows(detail) {
  const fit = detail.fit || {};
  const standards = fit.standards || [];
  const rows = [];
  rows.push(['성취기준', standards.length
    ? standards.map(row => row.id ? row.id + (row.code ? ` (${row.code})` : '') : row.code).join(', ')
      + metadataOrigin(fit, 'standard_ids')
    : '미기록 (게시자가 성취기준을 연결하지 않았습니다)']);
  rows.push(['소요 시간', fit.minutes_recorded === false ? '미기록'
    : fit.estimated_minutes ? `${fit.estimated_minutes}분` + metadataOrigin(fit, 'estimated_minutes')
    : '미기록 (값을 해석할 수 없음)']);
  rows.push(['필요 기기', fit.devices_recorded === false ? '미기록'
    : (fit.required_devices || []).length
      ? fit.required_devices.join(', ') + metadataOrigin(fit, 'required_devices')
      : '기록상 필요 없음' + metadataOrigin(fit, 'required_devices')]);
  rows.push(['준비물', fit.materials_recorded === false ? '미기록'
    : (fit.required_materials || []).length
      ? fit.required_materials.join(', ') + metadataOrigin(fit, 'required_materials')
      : '기록상 필요 없음' + metadataOrigin(fit, 'required_materials')]);
  rows.push(['자료 정보 출처', fit.metadata_source === 'reviewer' ? '검토자 확인 (필드별 출처는 위에 표시)'
    : fit.metadata_source === 'author' ? '게시자 입력 (검토자 확인 아님)' : '미기록']);
  const review = fit.review || {};
  rows.push(['검토 상태', (REVIEW_LABELS[review.status] || '검토 확인 불가')
    + (review.basis ? ` (${review.basis})` : '')]);
  if (review.last_reviewed_at) rows.push(['최근 검토', fmtDate(review.last_reviewed_at)]);
  return rows;
}

function renderFit(detail) {
  const heading = document.createElement('h3'); heading.textContent = '수업 적합 정보';
  const meta = document.createElement('dl');
  for (const [key, value] of fitRows(detail)) {
    const dt = document.createElement('dt'); dt.textContent = key;
    const dd = document.createElement('dd'); dd.textContent = value;
    meta.append(dt, dd);
  }
  detailBody.append(heading, meta);
  const review = (detail.fit || {}).review || {};
  if ((review.history || []).length) {
    const list = document.createElement('ul'); list.className = 'file-list';
    for (const entry of review.history.slice(0, 8)) {
      const li = document.createElement('li');
      li.textContent = `${entry.action || entry.decision || '검토 기록'} · ${fmtDate(entry.at)}`;
      list.append(li);
    }
    detailBody.append(list);
  }
  const note = document.createElement('p');
  note.className = 'collection-note';
  note.textContent = review.status === 'reviewed' || review.status === 'approved'
    ? '게시 시점에 기록된 검토 근거입니다. 그래도 수업에 쓰기 전 내용과 학생 수준 적합성을 직접 확인해 주세요.'
    : '검토가 끝났다는 기록이 없거나 일부만 확인되었습니다. 복사·배정 시 초안으로 처리될 수 있습니다.';
  detailBody.append(note);
}

function reviewLabel(detail) {
  return REVIEW_LABELS[((detail.fit || {}).review || {}).status] || '검토 확인 불가';
}

function renderBuiltinDetail(detail) {
  const head = document.createElement('p');
  head.textContent = '게임 · 생각쑥쑥 기본 제공';
  const meta = document.createElement('dl');
  const rows = [['제목', detail.title], ['설명', detail.description],
    ['실행 방식', (BUILTIN_PLAY_LABELS[detail.play_kind] || '기본 제공 게임') + ' — ' + (BUILTIN_PLAY_NOTES[detail.play_kind] || '')],
    ['게임 관제실', detail.in_library ? '이미 담겨 있습니다. 게임 관제실에서 바로 수업을 열 수 있습니다.'
      : '아직 담지 않았습니다. 담으면 게임 관제실의 수업 운영 목록에 나타납니다.'],
    ['이용 범위', '생각쑥쑥이 제공하는 게임입니다. 파일 다운로드 없이 게임 관제실에서 실행합니다.']];
  for (const [key, value] of rows) {
    if (!value) continue;
    const dt = document.createElement('dt'); dt.textContent = key;
    const dd = document.createElement('dd'); dd.textContent = value;
    meta.append(dt, dd);
  }
  const actions = document.createElement('div'); actions.className = 'dialog-actions';
  if (detail.in_library) {
    const link = document.createElement('a');
    link.className = 'pill pill-solid'; link.href = '/cloud-games.html';
    link.textContent = '게임 관제실 열기';
    actions.append(link);
  } else {
    actions.append(actionButton('게임 관제실에 담기', true, async () => {
      await call('/api/games/' + encodeURIComponent(detail.builtin_game_id) + '/library-add', {});
      popup('게임 관제실에 담았습니다. 수업 운영 목록에서 확인하세요.');
      await search(true);
      await openDetail(detail.id, detail.type, { writeUrl: false });
    }));
  }
  actions.append(actionButton(detail.in_library ? '학급에 성찰 활동 배정' : '담고 바로 배정', false, async () => openCopy(detail)));
  detailBody.append(head, meta, actions);
}

function renderGameContentDetail(detail) {
  const head = document.createElement('p');
  head.textContent = '게임 자료 · ' + (gameContentLabel(detail) || '게임 자료');
  const meta = document.createElement('dl');
  const rows = [['제목', detail.title], ['설명', detail.description || '공유 설명이 없습니다.'],
    ['게임', gameContentGameName(detail.game_id)], ['종류', gameContentKindName(detail.kind)],
    ['교과', detail.subject], ['학년', detail.grade_band],
    ['태그', (Array.isArray(detail.tags) ? detail.tags : []).join(', ')],
    ['올린 사람', detail.author_name],
    ['게임 버전', detail.game_version],
    ['가져간 횟수', String(Number.isInteger(detail.import_count) ? detail.import_count : 0) + '번'],
    ['올린 날', fmtDate(detail.published_at)]];
  for (const [key, value] of rows) {
    if (!value) continue;
    const dt = document.createElement('dt'); dt.textContent = key;
    const dd = document.createElement('dd'); dd.textContent = value;
    meta.append(dt, dd);
  }
  const gameName = gameContentGameName(detail.game_id) || '이 게임';
  const guide = document.createElement('p');
  guide.className = 'collection-note game-content-guide';
  guide.textContent = (typeof detail.import_guide === 'string' && detail.import_guide.trim())
    ? detail.import_guide.trim()
    : `이 자료는 게임 안에서 가져옵니다. 마켓에서 ${gameName}을(를) 설치한 뒤, 게임의 교사 화면 '나눔' 탭에서 이 제목을 찾아 가져오세요.`;
  detailBody.append(head, meta, guide);
  // No download or copy button here: the body is taken inside the game only.
  const actions = document.createElement('div'); actions.className = 'dialog-actions';
  if (detail.is_owner) {
    actions.append(actionButton('나눔 철회', false, async () => {
      if (!await marketConfirm('이 게임 자료의 나눔을 철회할까요? 철회하면 다른 교사가 더 이상 찾거나 가져올 수 없습니다. 이미 가져간 사본은 그대로 남습니다.', { okLabel: '나눔 철회', danger: true })) return;
      await call('/api/essay/game-content-share-withdraw', { id: detail.id });
      popup('게임 자료 나눔을 철회했습니다.');
      detailDialog.close();
      await search(true);
    }));
  } else {
    const reason = document.createElement('textarea');
    reason.rows = 2; reason.maxLength = 500; reason.placeholder = '신고 사유 (1~500자)';
    reason.setAttribute('aria-label', '자료 신고 사유');
    actions.append(reason, actionButton('게임 자료 신고', false, async () => {
      if (!reason.value.trim()) throw Error('신고 사유를 입력해 주세요.');
      if (!await marketConfirm('이 게시 자료를 검토 요청할까요? 신고 내용은 교사 검토자에게 전달됩니다.', { okLabel: '검토 요청' })) return;
      const response = await call('/api/marketplace/game_content/' + encodeURIComponent(detail.id) + '/report', { reason: reason.value.trim() });
      popup(response.already_reported ? '이미 신고를 접수했습니다.' : '신고를 접수했습니다. 교사 검토자에게 전달됩니다.');
    }));
  }
  detailBody.append(actions);
}

function renderDetail(detail) {
  detailBody.replaceChildren();
  if (detail.type === 'game_content') { renderGameContentDetail(detail); return; }
  if (detail.type === 'game' && detail.source_type === 'builtin') { renderBuiltinDetail(detail); return; }
  const isProblem = detail.type === 'problem';
  const isMaterial = detail.type === 'class_material';
  const head = document.createElement('p');
  head.textContent = (isProblem ? (detail.problem_count > 1 ? '문항 묶음' : '문항') : isMaterial ? ('수업 자료 · ' + (MATERIAL_SUBTYPES[detail.subtype] || detail.subtype || '기타')) : '게임') +
    ' · 버전 ' + (detail.version || '?') + ' · 게시일 ' + fmtDate(detail.published_at);
  detailBody.append(head);

  const meta = document.createElement('dl');
  const rows = [['제목', detail.title], ['설명', detail.description || '공유 설명이 없습니다.'],
    ['교과', detail.subject], ['학년', detail.grade_band], ['단원', detail.unit],
    ['태그', (detail.tags || []).join(', ')]];
  if (isProblem) {
    rows.push(['문항 수', String(detail.problem_count || 1)]);
    rows.push(['내용 해시(SHA-256)', detail.package?.manifest?.sha256 || detail.content_sha256 || '']);
    rows.push(['이용 범위', '생각쑥쑥 교사 간 재사용(게시 시점 스냅샷). 권리·개인정보 확인은 게시자가 완료했습니다.']);
  } else if (isMaterial) {
    rows.push(['자료 구분', MATERIAL_SUBTYPES[detail.subtype] || detail.subtype]);
    rows.push(['파일명', detail.filename]);
    rows.push(['파일 크기', fmtBytes(detail.size_bytes)]);
    rows.push(['파일 형식', detail.mime_type]);
    rows.push(['내용 해시(SHA-256)', detail.sha256]);
    if (detail.subtype === 'app') {
      rows.push(['애플리케이션 유형', APP_KINDS[detail.app_kind] || detail.app_kind]);
      rows.push(['앱 검토 상태', detail.app_review_status === 'reviewed' ? '승인 검토 완료 (설치·실행 허용)' : '미검토·검토 대기 (실행 차단)']);
      rows.push(['실행 보안 정책', detail.app_kind === 'web'
        ? '승인된 출처만 브라우저 샌드박스에서 격리 실행되며 인증된 세션이 필요합니다.'
        : 'OS 코드 서명 및 해시 검증 후 사용자 확인을 거쳐 OS 설치 화면을 호출합니다. 자동 실행은 금지됩니다.']);
    }
    rows.push(['이용 범위', '생각쑥쑥 교사 간 열람 및 수업 활용(로그인 교사 전체 열람).']);
  } else {
    rows.push(['분류', detail.category]);
    rows.push(['공개 게시 상태', detail.is_published !== false ? '마켓플레이스 공개 게시 완료' : '미게시']);
    rows.push(['다운로드 가능 여부', detail.can_download !== false ? 'ZIP 패키지 다운로드 가능' : '다운로드 불가']);
    rows.push(['실행 방식', detail.runtime === 'server' ? '서버형 게임(승인된 격리 실행 환경)' : '정적 게임(브라우저 실행)']);
    rows.push(['ThinkGrow 서버 실행 가능 여부', detail.runtime === 'server'
      ? (detail.not_ready_reason || '게임 관제실에서 학급에 설치한 뒤 실행 가능')
      : (detail.can_run
        ? '브라우저 직접 실행 가능 (정적 게임)'
        : 'ThinkGrow 서버 직접 실행 미지원 (클라이언트 브라우저 정적 실행)')]);
    if (detail.not_ready_reason && detail.runtime !== 'server') {
      rows.push(['실행 준비 미완료 사유', detail.not_ready_reason]);
    }
    rows.push(['검증·승인 출처', detail.source_type === 'approved_server_submission' ? '서버 게임 검토·불변 버전 승인 및 격리 배포 완료'
      : detail.source_type === 'approved_submission' ? '서버 검토자 승인 제출 패키지'
      : detail.source_type === 'approved_catalog' ? '승인 카탈로그와 일치'
      : detail.source_type === 'trusted_signature' ? '프로젝트 서명 검증' : '검증 출처 정보 없음']);
    rows.push(['설치·실행 준비', detail.runtime === 'server'
      ? '승인·배포 해시가 일치할 때만 내 계정에 실행본을 설치할 수 있습니다. 수업 실행은 설치 후 게임 관제실의 학급 방에서 시작합니다.'
      : detail.ready_to_run
      ? '준비됨 — 설치 후 바로 온라인 실행할 수 있습니다.'
      : '소스 패키지만 제공 — 파일 수령과 온라인 실행은 별도이며 실행에는 승인된 실행 환경이 필요합니다.']);
    rows.push(['패키지', `${fmtBytes(detail.package_bytes)} · 파일 ${detail.file_count ?? '?'}개 · 해시 ${(detail.package_hash || '').slice(0, 16)}…`]);
    if (detail.runtime !== 'server') {
      const local = detail.local_compat;
      rows.push(['설치판 호환', localCompatText(local) + (local && local.compatible === false && local.reasons && local.reasons[0] ? ` — ${local.reasons[0]}` : '')]);
    }
  }
  if (detail.payment_required)
    rows.push(['이용 권한', detail.can_access ? `테스트 구매 완료 · ${won(detail.price_krw)}` : `테스트 구매 필요 · ${won(detail.price_krw)}`]);
  for (const [key, value] of rows) {
    if (!value) continue;
    const dt = document.createElement('dt'); dt.textContent = key;
    const dd = document.createElement('dd'); dd.textContent = value;
    meta.append(dt, dd);
  }
  detailBody.append(meta);
  renderFit(detail);

  if (detail.payment_required && !detail.can_access) {
    const notice = document.createElement('p');
    notice.className = 'payment-notice';
    notice.textContent = '게시자에게 설정된 PortOne 테스트 가격입니다. 서버에서 결제가 확인되기 전에는 본문·게임 파일을 열거나 복사할 수 없습니다. 실제 판매·정산은 지원하지 않습니다.';
    detailBody.append(notice);
    const actions = document.createElement('div'); actions.className = 'dialog-actions';
    if (detail.purchase_available && paymentConfig.enabled) {
      actions.append(actionButton(`테스트로 구매 · ${won(detail.price_krw)}`, true,
        async () => buyTestItem(detail)));
    } else {
      const disabled = document.createElement('p');
      disabled.textContent = 'PortOne 테스트 결제가 구성되지 않아 구매할 수 없습니다.';
      actions.append(disabled);
    }
    detailBody.append(actions);
    return;
  }

  if (isProblem && detail.package) {
    const heading = document.createElement('h3'); heading.textContent = '문항 본문·정답·평가 기준';
    detailBody.append(heading);
    const problems = detail.package.problems || [detail.package];
    for (const [index, item] of problems.entries()) {
      const block = document.createElement('pre');
      const problem = item.problem || {};
      const lines = [`[${problems.length > 1 ? (index + 1) + '번' : '본문'}] ${problem.title || ''}`, problem.body || '',
        problem.model_answer ? '예시 답안: ' + problem.model_answer : '',
        (item.rubrics || []).map(r => `평가 기준 · ${r.label} (최대 ${r.max_score}점): ${r.description}`).join('\n')].filter(Boolean);
      block.textContent = lines.join('\n');
      detailBody.append(block);
      const files = (problem.attachments || []);
      if (files.length) {
        const listTitle = document.createElement('h3'); listTitle.textContent = '첨부 파일';
        const list = document.createElement('ul'); list.className = 'file-list';
        for (const file of files) { const li = document.createElement('li'); li.textContent = `${file.name} · ${file.mime} · ${fmtBytes(file.bytes)} · sha256 ${String(file.sha256).slice(0, 16)}…`; list.append(li); }
        detailBody.append(listTitle, list);
      }
    }
  } else if (!isProblem && detail.package) {
    const heading = document.createElement('h3'); heading.textContent = '게임 패키지 파일 목록';
    detailBody.append(heading);
    const list = document.createElement('ul'); list.className = 'file-list';
    for (const file of (detail.package.files || []).slice(0, 60)) {
      const li = document.createElement('li');
      li.textContent = `${file.path || file.name} · ${fmtBytes(file.size)}`;
      list.append(li);
    }
    if (detail.package.files_truncated) detailBody.append(Object.assign(document.createElement('p'), { textContent: '파일 목록이 잘려 표시됩니다. 전체 구성은 다운로드한 ZIP에서 확인하세요.' }));
    detailBody.append(list);
    const terms = document.createElement('p');
    terms.textContent = '이용 범위: 게시 버전 스냅샷의 교사 간 재사용. 다른 교사가 받은 사본은 새 버전의 영향을 받지 않습니다.';
    detailBody.append(terms);
  }

  const actions = document.createElement('div'); actions.className = 'dialog-actions';
  const kind = isProblem ? 'problem' : isMaterial ? 'class_material' : 'game';
  if (detail.is_owner && paymentConfig.enabled) {
    const priceControl = document.createElement('div'); priceControl.className = 'test-price-control';
    const label = document.createElement('label'); label.textContent = '테스트 가격(100~100,000원) ';
    const input = document.createElement('input'); input.type = 'number'; input.min = '100'; input.max = '100000';
    input.step = '100'; input.value = detail.price_krw || ''; input.placeholder = '비워 두면 무료';
    label.append(input); priceControl.append(label);
    priceControl.append(actionButton('테스트 가격 저장', false, async () => {
      const raw = input.value.trim();
      const price = raw ? Number(raw) : null;
      if (price !== null && (!Number.isInteger(price) || price < 100 || price > 100000))
        throw Error('100원~100,000원 사이의 정수를 입력해 주세요.');
      await call('/api/marketplace/price', { type: kind, id: detail.id, price_krw: price });
      popup(price === null ? '테스트 가격을 해제했습니다.' : 'PortOne 테스트 가격을 설정했습니다. 실제 결제가 아닙니다.');
      await search(true); await openDetail(detail.id, detail.type, { writeUrl: false });
    }));
    detailBody.append(priceControl);
  }
  if (isMaterial) {
    actions.append(actionButton('파일 다운로드', true, async () => {
      const confirmed = await marketConfirm('수업 자료 파일을 내려받을까요? 파일 형식·크기·SHA-256은 서버가 검증합니다.', { okLabel: '내려받기' });
      if (!confirmed) return;
      download('class_material', detail.id, detail.version);
      popup('다운로드를 시작했습니다. 브라우저 저장 위치를 확인하세요.');
    }));
    if (detail.is_owner) {
      actions.append(actionButton('자료 게시 철회', false, async () => {
        if (!await marketConfirm('이 수업 자료의 게시를 철회할까요? 철회된 자료는 신규 검색과 다운로드가 차단됩니다.', { okLabel: '게시 철회', danger: true })) return;
        await call('/api/class-materials/withdraw', { id: detail.id });
        popup('자료 게시를 철회했습니다.');
        detailDialog.close();
        await search(true);
      }));
    }
    if (detail.subtype === 'app' && detail.review_status === 'pending_review') {
      const reviewBox = document.createElement('div');
      reviewBox.className = 'app-review-box';
      const reviewNotice = document.createElement('p');
      reviewNotice.className = 'collection-note';
      reviewNotice.textContent = detail.is_owner
        ? '현재 독립 검토 대기 중입니다. 작성자 본인은 승인할 수 없으며, 다른 교사의 검토 승인 후 공개됩니다.'
        : '검토 대기 중인 애플리케이션입니다. 코드 서명 및 실행 안전성을 확인한 후 승인 또는 반려할 수 있습니다.';
      reviewBox.append(reviewNotice);
      if (!detail.is_owner) {
        reviewBox.append(actionButton('앱 검토 승인', true, async () => {
          const notes = await marketPrompt('승인 검토 의견을 입력하세요 (선택):', { value: '코드 서명 및 안전성 확인 완료', title: '앱 검토 승인', okLabel: '승인' });
          if (notes === null) return;
          await call('/api/class-materials/review', { id: detail.id, approved: true, notes: notes || '' });
          popup('애플리케이션을 승인했습니다.');
          detailDialog.close();
          await search(true);
        }));
        reviewBox.append(actionButton('앱 반려', false, async () => {
          const notes = await marketPrompt('반려 사유를 입력하세요:', { title: '앱 반려', okLabel: '반려', danger: true });
          if (!notes) return;
          await call('/api/class-materials/review', { id: detail.id, approved: false, notes });
          popup('애플리케이션을 반려했습니다.');
          detailDialog.close();
          await search(true);
        }));
      }
      actions.append(reviewBox);
    }
  } else if (isProblem) {
    actions.append(actionButton('내 문제은행에 담기', true, async () => {
      const confirmed = await marketConfirm('이 자료를 내 문제은행에 독립 사본으로 가져올까요? 상세 내용을 확인했습니다.', { okLabel: '가져오기' });
      if (!confirmed) return;
      const preview = await call('/api/essay/problem-share-detail?id=' + encodeURIComponent(detail.id));
      await call('/api/essay/package-import', {
        package: preview.package, preview_hash: preview.package.manifest.sha256, reviewed: true,
        share_id: detail.id,
      });
      popup('내 문제은행에 사본을 만들었습니다. 교사 화면에서 확인하세요.');
    }));
  } else if (detail.runtime === 'server') {
    const note = document.createElement('p');
    note.textContent = '승인·배포 해시가 일치하는 서버형 게임만 내 계정에 설치됩니다. 아래 “설치 후 바로 배정”은 기존 승인·설치 계약으로 실행본을 설치하고 성찰 활동을 배정하며, 수업 시작은 게임 관제실의 학급 방에서 이 설치 ID로 진행합니다.';
    actions.append(note);
    actions.append(actionButton('설치 후 바로 배정', true, async () => {
      const confirmed = await marketConfirm('승인된 서버형 실행본을 내 계정에 설치하고 선택한 학급에 성찰 활동을 배정할까요? 철회·미승인·실행 불가 상태이면 설치되지 않습니다.', { okLabel: '설치하고 배정' });
      if (!confirmed) return;
      openCopy(detail);
    }));
  } else {
    actions.append(actionButton('내 게임에 추가(설치)', true, async () => {
      const confirmed = await marketConfirm('이 게임을 내 계정의 설치 목록으로 복사할까요? 상세 내용과 검증 결과를 확인했습니다.', { okLabel: '복사하기' });
      if (!confirmed) return;
      await call('/api/games/shares/' + encodeURIComponent(detail.id) + '/install', { reviewed: true });
      popup('내 게임 목록에 설치했습니다. 게임 관제실에서 확인하세요.');
    }));
  }
  if (!(kind === 'game' && detail.runtime === 'server')) {
    actions.append(actionButton('복사 후 바로 배정', true, async () => openCopy(detail)));
  }
  actions.append(collectionControl(detail));
  actions.append(actionButton('파일 다운로드', false, async () => {
    const confirmed = await marketConfirm('게시 버전의 파일을 내려받을까요? 파일명·형식·크기·SHA-256은 서버가 검증합니다.', { okLabel: '내려받기' });
    if (!confirmed) return;
    download(kind, detail.id, detail.version);
    popup('다운로드를 시작했습니다. 브라우저 저장 위치를 확인하세요.');
  }));
  if (!detail.is_owner) {
    const reason = document.createElement('textarea');
    reason.rows = 2; reason.maxLength = 500; reason.placeholder = '신고 사유 (1~500자)';
    reason.setAttribute('aria-label', '자료 신고 사유');
    actions.append(reason, actionButton(isProblem ? '문항 신고' : '게임 신고', false, async () => {
      if (!reason.value.trim()) throw Error('신고 사유를 입력해 주세요.');
      if (!await marketConfirm('이 게시 자료를 검토 요청할까요? 신고 내용은 교사 검토자에게 전달됩니다.', { okLabel: '검토 요청' })) return;
      const response = isProblem
        ? await call('/api/marketplace/problem/' + encodeURIComponent(detail.id) + '/report', { reason: reason.value.trim() })
        : await call('/api/marketplace/game/' + encodeURIComponent(detail.id) + '/report', { reason: reason.value.trim() });
      popup(response.already_reported ? '이미 신고를 접수했습니다.' : '신고를 접수했습니다. 교사 검토자에게 전달됩니다.');
    }));
  }
  detailBody.append(actions);
}

/* --------------------------------------------------------- A14 collections */
function collectionMessage(text) {
  return Object.assign(document.createElement('p'), { className: 'collection-note', textContent: text });
}

async function ensureCollections() {
  if (state.collections.length) return state.collections;
  const data = await call('/api/marketplace/collections');
  state.collections = data.collections || [];
  return state.collections;
}

function collectionControl(detail) {
  const wrap = document.createElement('span');
  wrap.className = 'inline-control';
  const select = document.createElement('select');
  select.setAttribute('aria-label', '담을 컬렉션');
  const button = document.createElement('button');
  button.type = 'button'; button.className = 'pill pill-ghost';
  button.textContent = '컬렉션에 담기'; button.disabled = true;
  wrap.append(select, button);
  ensureCollections().then(rows => {
    select.replaceChildren();
    if (!rows.length) {
      select.append(Object.assign(document.createElement('option'), { value: '', textContent: '아직 컬렉션이 없습니다' }));
      button.textContent = '컬렉션 만들기'; button.disabled = false;
      button.addEventListener('click', () => { detailDialog.close(); openCollections(); });
      return;
    }
    for (const row of rows)
      select.append(Object.assign(document.createElement('option'), {
        value: row.id, textContent: `${row.name} (${row.item_count}개)` }));
    button.disabled = false;
    button.addEventListener('click', async () => {
      if (!select.value) return;
      button.disabled = true;
      try {
        const result = await call('/api/marketplace/collections/' + encodeURIComponent(select.value) + '/items',
          { type: detail.type, id: detail.id });
        popup(result.already_added ? '이미 이 컬렉션에 담긴 자료입니다.' : '내 컬렉션에 담았습니다.');
        const row = state.collections.find(item => item.id === select.value);
        if (row && !result.already_added) row.item_count += 1;
      } finally { button.disabled = false; }
    });
  }).catch(error => { button.textContent = '컬렉션 불러오기 실패'; popup(error.message, true); });
  return wrap;
}

async function openCollections() {
  if (!collectionsDialog.open) collectionsDialog.showModal();
  collectionDetail.hidden = true;
  state.openCollection = '';
  await loadCollections();
}

async function loadCollections() {
  collectionList.replaceChildren(collectionMessage('컬렉션을 불러오는 중입니다…'));
  try {
    const data = await call('/api/marketplace/collections');
    state.collections = data.collections || [];
    renderCollections();
  } catch (error) {
    collectionList.replaceChildren(collectionMessage(error.message));
  }
}

function renderCollections() {
  collectionList.replaceChildren();
  if (!state.collections.length) {
    collectionList.append(collectionMessage('아직 만든 컬렉션이 없습니다. 위에서 이름을 입력해 첫 컬렉션을 만들어 보세요.'));
    return;
  }
  const kindLabel = { lesson: '수업 묶음', folder: '폴더', favorites: '즐겨찾기' };
  for (const row of state.collections) {
    const item = document.createElement('div'); item.className = 'collection-row';
    const info = document.createElement('span');
    info.textContent = `${row.name} · ${kindLabel[row.kind] || row.kind} · 문항 ${row.problem_count} · 게임 ${row.game_count}`;
    const open = document.createElement('button'); open.type = 'button'; open.className = 'pill pill-ghost';
    open.textContent = '열기'; open.addEventListener('click', () => openCollection(row.id));
    const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'pill pill-ghost';
    remove.textContent = '삭제';
    remove.addEventListener('click', async () => {
      if (!await marketConfirm(`‘${row.name}’ 컬렉션을 삭제할까요? 담긴 참조 목록만 삭제되며 원본 자료는 유지됩니다.`, { okLabel: '삭제', danger: true })) return;
      await call('/api/marketplace/collections/' + encodeURIComponent(row.id) + '/delete', {});
      if (state.openCollection === row.id) { state.openCollection = ''; collectionDetail.hidden = true; }
      await loadCollections();
    });
    item.append(info, open, remove);
    collectionList.append(item);
  }
}

async function openCollection(id) {
  state.openCollection = id;
  collectionDetail.hidden = false;
  collectionItems.replaceChildren(Object.assign(document.createElement('li'), { textContent: '컬렉션 항목을 불러오는 중입니다…' }));
  try {
    const detail = await call('/api/marketplace/collection?id=' + encodeURIComponent(id));
    state.collectionData = detail;
    $('collection-detail-title').textContent = detail.name;
    $('collection-detail-meta').textContent =
      `${detail.item_count}개 · 이 목록은 나만 볼 수 있습니다. ${detail.source_policy || ''}`;
    renderCollectionItems(detail);
  } catch (error) {
    collectionItems.replaceChildren(Object.assign(document.createElement('li'), { textContent: error.message }));
  }
}

const AVAILABILITY_LABELS = { available: '사용 가능', withdrawn: '철회됨',
  approval_revoked: '승인 취소·변경', not_found: '삭제·접근 불가' };

function renderCollectionItems(detail) {
  collectionItems.replaceChildren();
  const items = detail.items || [];
  if (!items.length) {
    collectionItems.append(Object.assign(document.createElement('li'),
      { textContent: '컬렉션이 비어 있습니다. 자료 상세에서 ‘컬렉션에 담기’를 눌러 추가하세요.' }));
    return;
  }
  for (const [index, item] of items.entries()) {
    const li = document.createElement('li'); li.className = 'collection-item';
    const head = document.createElement('div'); head.className = 'collection-item-head';
    const name = document.createElement('strong');
    name.textContent = `${item.title || '(제목 없음)'} · v${item.version || '?'}`;
    const status = document.createElement('span');
    status.className = 'status status-' + (item.available ? 'published' : 'withdrawn');
    status.textContent = (AVAILABILITY_LABELS[(item.availability || {}).status] || '사용 불가')
      + (item.version_changed ? ' · 새 버전 있음' : '');
    head.append(name, status);
    const meta = document.createElement('p'); meta.className = 'collection-item-meta';
    meta.textContent = fitChips(item).join(' · ');
    const buttons = document.createElement('div'); buttons.className = 'collection-item-actions';
    if (item.available) {
      buttons.append(actionButton('상세 보기', false, async () => {
        collectionsDialog.close();
        await openDetail(item.share_id, item.type, { writeUrl: false });
      }));
    }
    const up = actionButton('위로', false, () => moveCollectionItem(detail, index, -1));
    const down = actionButton('아래로', false, () => moveCollectionItem(detail, index, 1));
    up.disabled = index === 0;
    down.disabled = index === items.length - 1;
    const remove = actionButton('빼기', false, async () => {
      if (!await marketConfirm('이 자료를 컬렉션에서 뺄까요? 원본 게시 자료는 삭제되지 않습니다.', { okLabel: '빼기', danger: true })) return;
      await call('/api/marketplace/collections/' + encodeURIComponent(detail.id) + '/items/remove',
        { item_id: item.id });
      await openCollection(detail.id); await loadCollections();
    });
    buttons.append(up, down, remove);
    li.append(head, meta, buttons);
    collectionItems.append(li);
  }
}

async function moveCollectionItem(detail, index, delta) {
  const ids = (detail.items || []).map(item => item.id);
  const to = index + delta;
  if (to < 0 || to >= ids.length) return;
  [ids[index], ids[to]] = [ids[to], ids[index]];
  await call('/api/marketplace/collections/' + encodeURIComponent(detail.id) + '/items/reorder',
    { item_ids: ids });
  await openCollection(detail.id);
}

/* ------------------------------------------------------ A16 copy + assign */
function newIdempotencyKey() {
  if (globalThis.crypto && typeof globalThis.crypto.randomUUID === 'function')
    return globalThis.crypto.randomUUID();
  return 'copy-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 14);
}

async function openCopy(detail) {
  state.copyItem = detail;
  state.copyAttempt = null;
  $('copy-form').reset();
  copyResult.replaceChildren();
  $('copy-source').textContent = `${detail.title || '(제목 없음)'} · v${detail.version || '?'} · `
    + `${detail.type === 'problem' ? '문항' : '게임'} · ${reviewLabel(detail)}`
    + (detail.type === 'game' && detail.runtime === 'server'
      ? ' · 승인된 서버형 실행본을 설치한 뒤 배정합니다(철회·미승인·실행 불가 시 차단).' : '');
  const select = $('copy-class');
  select.replaceChildren(Object.assign(document.createElement('option'), { value: '', textContent: '학급을 불러오는 중…' }));
  copyDialog.showModal();
  try {
    const rows = await call('/api/essay/classes');
    select.replaceChildren();
    if (!rows.length) {
      select.append(Object.assign(document.createElement('option'), { value: '', textContent: '배정할 학급이 없습니다' }));
      copyResult.textContent = '교사 화면에서 학급을 먼저 만들어 주세요.';
      return;
    }
    for (const row of rows)
      select.append(Object.assign(document.createElement('option'), {
        value: row.id, textContent: `${row.name || row.id}${row.owner === false ? ' (공동 담당)' : ''}` }));
  } catch (error) { copyResult.textContent = error.message; }
}

async function submitCopy(event) {
  event.preventDefault();
  const detail = state.copyItem;
  if (!detail) return;
  const classId = $('copy-class').value;
  if (!classId) { copyResult.textContent = '배정할 학급을 선택해 주세요.'; return; }
  if (!$('copy-reviewed').checked) { copyResult.textContent = '내용·출처·검토 상태 확인에 체크해 주세요.'; return; }
  const body = {
    type: detail.type, id: detail.id, reviewed: true, class_id: classId,
    idempotency_key: '', source_version: detail.version,
    draft: $('copy-draft').checked,
  };
  if ($('copy-start').value) body.starts_at = $('copy-start').value;
  if ($('copy-due').value) body.due_at = $('copy-due').value;
  // A retry after a failure or a cut-off request sends the same key: the server then finishes the same job
  // ("이미 처리된 요청") and never installs or assigns twice. A changed form is a different request.
  const fingerprint = JSON.stringify({ ...body, idempotency_key: undefined });
  if (state.copyAttempt?.fingerprint !== fingerprint)
    state.copyAttempt = { fingerprint, key: newIdempotencyKey() };
  body.idempotency_key = state.copyAttempt.key;
  const isServerGame = detail.type === 'game' && detail.runtime === 'server';
  const submitButton = $('copy-form').querySelector('button[type="submit"]');
  submitButton.disabled = true;
  copyResult.classList.remove('failed');
  copyResult.classList.toggle('busy', isServerGame);
  copyResult.textContent = isServerGame
    ? '게임 서버를 준비하는 중입니다. 1분쯤 걸립니다.'
    : '원본을 확인하고 사본을 만든 뒤 배정하는 중입니다…';
  try {
    const result = await call('/api/marketplace/copy-and-assign', body);
    state.copyAttempt = null;
    copyResult.classList.remove('busy');
    copyResult.replaceChildren();
    const lines = [];
    if (result.duplicate) lines.push('이미 처리된 요청입니다. 기존 결과를 표시합니다.');
    if (result.review?.message) lines.push(result.review.message);
    if (result.copy?.problem_count) lines.push(`가져온 문항: ${result.copy.problem_count}개`);
    if (result.copy?.module_id) lines.push('설치된 게임 모듈: ' + result.copy.module_id
      + (result.copy.runnable ? ' (승인된 실행 준비됨)' : ' (온라인 실행 가능 여부 미보장)'));
    if (result.copy?.install_contract === 'install_server_game')
      lines.push('서버형 게임은 승인된 실행본을 내 계정에 설치했습니다. 수업 시작은 게임 관제실에서 이 설치 ID로 학급 방을 열어 진행하세요.');
    const assignment = result.assignment || {};
    const published = result.visible_to_students === true;
    lines.push('배정 상태: ' + (published ? '학생에게 공개됨' : '초안 — 학생에게 아직 비공개'));
    lines.push(published ? '학생 화면에서 확인할 수 있습니다.'
      : '검수를 마친 뒤 교사 화면에서 공개해 주세요.');
    if (assignment.assignment_ids) lines.push(`묶음 배정: ${assignment.assignment_ids.length}개 학급 항목`);
    for (const line of lines) copyResult.append(Object.assign(document.createElement('p'), { textContent: line }));
  } catch (error) {
    copyResult.classList.remove('busy');
    copyResult.textContent = error.message;
    if (isServerGame) {
      copyResult.classList.add('failed');
      const retry = Object.assign(document.createElement('button'), {
        type: 'button', className: 'pill pill-ghost copy-retry', textContent: '다시 시도' });
      retry.addEventListener('click', () => $('copy-form').requestSubmit());
      copyResult.append(document.createElement('br'), retry);
    }
  } finally {
    submitButton.disabled = false;
  }
}


$('open-share').addEventListener('click', () => shareDialog.showModal());
$('share-close').addEventListener('click', () => shareDialog.close());

/* MKCOVER: "표지 넣기·바꾸기" and "표지 지우기" (only when a cover exists) for one of my materials. */
function mineCoverControls(item, covers) {
  const box = document.createElement('div'); box.className = 'mine-cover-actions';
  const key = item.kind + ':' + item.id;
  const rowFor = () => ({ type: item.kind, id: item.id, title: item.rawTitle || item.title, subject: item.subject,
    grade_band: item.grade_band, cover: covers.get(key) || null });
  const render = () => {
    box.replaceChildren();
    box.append(actionButton('표지 넣기·바꾸기', false, async () => {
      await window.MarketCover.open({ row: rowFor(), onSaved: result => {
        if (result.cover) covers.set(key, result.cover); else covers.delete(key);
        syncCardCover(item.kind, item.id, result.cover || null);
        popup(result.cover ? '표지를 저장했습니다.' : '표지를 지웠습니다. 자동 포스터가 대신 보입니다.');
        render();
      } });
    }));
    if (covers.has(key)) {
      box.append(actionButton('표지 지우기', false, async () => {
        if (!await marketConfirm('이 자료의 표지를 지울까요? 자동 포스터가 대신 보입니다.', { okLabel: '표지 지우기', danger: true })) return;
        await window.MarketCover.clear(item.kind, item.id);
        covers.delete(key);
        syncCardCover(item.kind, item.id, null);
        popup('표지를 지웠습니다. 자동 포스터가 대신 보입니다.');
        render();
      }));
    }
  };
  render();
  return box;
}

$('open-mine').addEventListener('click', async () => {
  mineBody.replaceChildren(Object.assign(document.createElement('p'), { textContent: '내 게시 자료를 불러오는 중입니다…' }));
  mineDialog.showModal();
  mineBody.replaceChildren();
  const covers = new Map();
  const section = (title, rows, emptyText) => {
    const box = document.createElement('section'); box.className = 'mine-section';
    box.append(Object.assign(document.createElement('h3'), { textContent: title }));
    if (!rows.length) box.append(Object.assign(document.createElement('p'), { textContent: emptyText }));
    for (const item of rows) {
      const row = document.createElement('div'); row.className = 'mine-row';
      const name = document.createElement('span');
      name.textContent = `${item.title || '(제목 없음)'} · v${item.version || '?'} · ${fmtDate(item.published_at || item.updated_at)}` + (item.count > 1 ? ` · ${item.count}문항` : '');
      const status = document.createElement('span');
      status.className = 'status status-' + (item.status || 'published');
      status.textContent = { published: '게시 중', withdrawn: '철회됨', pending_review: '검토 대기',
        pending_build: '격리 빌드 대기', built: '최종 승인 대기', approved: '운영 배포 대기',
        deployed: '배포 완료·미게시', rejected: '거절', revoked: '승인 철회', hidden: '운영자가 숨김' }[item.status || 'published'] || item.status;
      row.append(name, status);
      if (item.kind && item.id && window.MarketCover && (item.status === 'published'
        || (item.kind === 'class_material' && item.status === 'pending_review'))) {
        row.append(mineCoverControls(item, covers));
      }
      box.append(row);
    }
    return box;
  };
  try {
    // The problem endpoint currently returns up to 200 of the publisher's own
    // snapshots, including withdrawn ones (server-checked ownership).
    const [myProblems, games, serverGames, materials, gameContents, myCovers] = await Promise.all([
      call('/api/essay/my-problem-shares'),
      call('/api/games/shares/mine').catch(() => ({ shares: [] })),
      call('/api/games/server-submissions').catch(() => ({ submissions: [] })),
      call('/api/class-materials/mine').catch(() => ({ materials: [] })),
      call('/api/essay/my-game-content-shares').catch(() => ({ items: [] })),
      call('/api/marketplace/covers/mine').catch(() => ({ items: [] })),
    ]);
    for (const entry of (myCovers.items || [])) covers.set(entry.kind + ':' + entry.share_id, entry.cover);
    const problemRows = (myProblems.shares || myProblems || []).map(item => ({
      kind: 'problem', id: item.id, subject: item.subject, grade_band: item.grade_band,
      title: item.title, version: item.version,
      published_at: item.published_at, updated_at: item.updated_at,
      status: item.status === 'published' ? 'published' : 'withdrawn',
      count: item.problem_count,
    }));
    const materialRows = (materials.materials || []).map(item => ({
      kind: 'class_material', id: item.id, subject: item.subject, grade_band: item.grade_band, rawTitle: item.title,
      title: `${item.title} (${MATERIAL_SUBTYPES[item.subtype] || item.subtype || '자료'})`,
      version: item.version,
      published_at: item.published_at || item.created_at,
      status: item.review_status === 'approved' ? 'published' : item.review_status === 'withdrawn' ? 'withdrawn' : 'pending_review',
      count: null,
    }));
    mineBody.append(section('수업 자료 게시 이력', materialRows, '게시한 수업 자료가 없습니다. 자료 공유하기에서 업로드할 수 있습니다.'));
    mineBody.append(section('문항 게시 이력 (최근 200건)', problemRows,
      '게시한 문항이 없습니다. 자료 공유하기에서 게시할 수 있습니다.'));
    const withdrawNote = document.createElement('p');
    withdrawNote.textContent = '철회한 문항은 같은 내용 해시로 다시 게시할 수 있으며, 다시 게시하면 설명·태그도 새로 저장됩니다.';
    mineBody.append(withdrawNote);
    mineBody.append(section('게임 게시·검토 상태', (games.shares || []).map(item => ({ ...item, kind: 'game' })),
      '게시·제출한 게임이 없습니다. 게임 관제실에서 관리합니다.'));
    const serverRows = (serverGames.submissions || []).map(item => {
      const share = item.marketplace_share || {};
      return { kind: 'game', id: item.id, subject: share.subject, grade_band: share.grade_band,
        title: item.title, version: item.version,
        published_at: share.published_at || item.updated_at || item.created_at,
        status: share.status === 'published' ? 'published'
          : share.status === 'withdrawn' ? 'withdrawn' : item.status,
        count: null };
    });
    mineBody.append(section('서버형 게임 공유·승인 상태', serverRows,
      '내 서버형 게임 제출이나 게시 자료가 없습니다. 배포가 완료된 제출 상세에서 파일 공유를 시작할 수 있습니다.'));
    const gameContentRows = (Array.isArray(gameContents.items) ? gameContents.items : []).map(item => ({
      kind: 'game_content', id: item.id, subject: item.subject, grade_band: item.grade_band, rawTitle: item.title,
      title: `${item.title || '(제목 없음)'} (${gameContentLabel(item) || '게임 자료'})`,
      version: item.game_version, published_at: item.published_at,
      status: item.status === 'hidden' || item.hidden ? 'hidden' : item.status === 'published' ? 'published' : 'withdrawn',
      count: null,
    }));
    mineBody.append(section('게임 자료 나눔', gameContentRows,
      "나눈 게임 자료가 없습니다. 게임의 교사 화면 '나눔' 탭에서 나눌 수 있습니다."));
    const note = document.createElement('p');
    note.textContent = '철회된 자료의 새 조회·다운로드·가져오기는 서버에서 차단됩니다. 이미 받은 교사의 독립 사본은 기존 정책대로 유지됩니다.';
    mineBody.append(note);
  } catch (error) {
    mineBody.replaceChildren(Object.assign(document.createElement('p'), { textContent: error.message }));
  }
});

/* ------------------------------------------------------------------- controls */
$('search-form').addEventListener('submit', event => {
  event.preventDefault();
  if (detailDialog.open) detailDialog.close();
  state.q = $('search-input').value.trim();
  state.subject = $('filter-subject').value;
  state.grade = $('filter-grade').value;
  state.bundle = $('filter-bundle').value;
  state.qtype = $('filter-qtype').value;
  state.category = $('filter-category').value.trim();
  state.runtime = $('filter-runtime').value;
  state.ready = $('filter-ready').value;
  state.standard = $('filter-standard').value.trim();
  state.duration = $('filter-duration').value;
  state.device = fitFilterValue($('filter-device').value);
  state.material = fitFilterValue($('filter-material').value);
  state.review = $('filter-review').value;
  state.detail = '';
  state.detailType = '';
  writeHash();
  search(true);
});
for (const tab of document.querySelectorAll('.tab')) tab.addEventListener('click', () => {
  if (detailDialog.open) detailDialog.close();
  state.tab = tab.dataset.tab; state.detail = ''; state.detailType = '';
  if (state.tab === 'problem') { state.ready = ''; state.runtime = ''; state.category = ''; }
  if (state.tab === 'game') { state.qtype = ''; state.bundle = ''; }
  if (state.tab === 'game_content') clearGameContentFilters();
  writeHash(); syncControls(); search(true);
});
for (const id of ['filter-subject', 'filter-grade', 'filter-bundle', 'filter-qtype', 'filter-runtime', 'filter-ready',
  'filter-standard', 'filter-duration', 'filter-device', 'filter-material', 'filter-review',
  'filter-material-subtype', 'filter-app-kind'])
  $(id).addEventListener('change', () => {
    state.subject = $('filter-subject').value; state.grade = $('filter-grade').value;
    state.bundle = $('filter-bundle').value; state.qtype = $('filter-qtype').value; state.runtime = $('filter-runtime').value;
    state.ready = $('filter-ready').value;
    state.standard = $('filter-standard').value.trim(); state.duration = $('filter-duration').value;
    state.device = fitFilterValue($('filter-device').value); state.material = fitFilterValue($('filter-material').value);
    state.review = $('filter-review').value;
    Object.assign(state, materialFilterState($('filter-material-subtype')?.value, $('filter-app-kind')?.value));
    if (state.material_subtype !== 'app' && $('filter-app-kind')) $('filter-app-kind').value = '';
    writeHash(); updateFilterCount(); applyFilterVisibility(); search(true);
  });
$('filter-category').addEventListener('change', () => {
  state.category = $('filter-category').value.trim(); writeHash(); updateFilterCount(); search(true);
});
$('reset-filters').addEventListener('click', () => {
  state = { ...state, q: '', subject: '', grade: '', bundle: '', qtype: '', category: '', runtime: '', ready: '',
    standard: '', duration: '', device: '', material: '', review: '',
    material_subtype: '', app_kind: '', detail: '', detailType: '' };
  writeHash(); syncControls(); updateFilterCount(); search(true);
});
moreButton.addEventListener('click', () => search(false));
$('detail-close').addEventListener('click', () => detailDialog.close());
detailDialog.addEventListener('close', () => {
  if (!state.detail) return;
  state.detail = ''; state.detailType = '';
  const params = new URLSearchParams(location.hash.replace(/^#/, ''));
  params.delete('id'); params.delete('type');
  const hash = params.toString();
  history.replaceState(null, '', location.pathname + location.search + (hash ? '#' + hash : ''));
  handledHash = hash ? '#' + hash : '';
});
$('mine-close').addEventListener('click', () => mineDialog.close());
$('open-collections').addEventListener('click', openCollections);
$('open-payment-orders').addEventListener('click', async () => {
  paymentOrdersDialog.showModal();
  paymentOrdersBody.replaceChildren(Object.assign(document.createElement('p'), {
    textContent: '결제 내역을 불러오는 중입니다…' }));
  try {
    const result = await call('/api/marketplace/payments/orders');
    paymentOrdersBody.replaceChildren();
    const intro = document.createElement('p');
    intro.className = 'payment-notice';
    intro.textContent = result.live_payments === false
      ? '이 내역은 PortOne 테스트 결제입니다. 실제 판매 대금이나 판매자 정산이 발생하지 않습니다.'
      : '결제 내역';
    paymentOrdersBody.append(intro);
    const orders = result.orders || [];
    if (!orders.length) {
      paymentOrdersBody.append(Object.assign(document.createElement('p'), {
        textContent: '아직 결제 주문이 없습니다.' }));
      return;
    }
    for (const order of orders) {
      const box = document.createElement('section'); box.className = 'payment-order';
      const title = document.createElement('h3'); title.textContent = order.title || '자료';
      const status = ({ pending: '결제 대기', paid: '이용 가능', refund_pending: '환불 확인 중',
        refunded: '환불 완료' })[order.status] || order.status;
      const summary = document.createElement('p');
      summary.textContent = `${won(order.amount_krw)} · ${status} · ${fmtDate(order.created_at)}`;
      box.append(title, summary);
      if (order.status === 'paid') {
        box.append(actionButton('테스트 결제 환불', false, async () => {
          const reason = await marketPrompt('환불 사유를 5~500자로 입력해 주세요.', { title: '테스트 결제 환불', okLabel: '다음' });
          if (!reason || reason.trim().length < 5) return;
          if (!await marketConfirm(`${won(order.amount_krw)} 테스트 결제를 환불할까요? 확인된 환불은 이용 권한도 회수됩니다.`, { okLabel: '환불하기', danger: true })) return;
          const updated = await call('/api/marketplace/payments/refund', {
            order_id: order.order_id, reason: reason.trim(),
          });
          popup(updated.status === 'refunded'
            ? '테스트 결제를 환불하고 이용 권한을 회수했습니다.'
            : '환불을 요청했습니다. PortOne 확인이 끝나면 이용 권한을 회수합니다.');
          $('open-payment-orders').click();
          if (state.detail) await openDetail(state.detail, state.detailType, { writeUrl: false });
        }));
      }
      paymentOrdersBody.append(box);
    }
  } catch (error) {
    paymentOrdersBody.replaceChildren(Object.assign(document.createElement('p'), { textContent: error.message }));
  }
});
$('payment-orders-close').addEventListener('click', () => paymentOrdersDialog.close());
$('collections-close').addEventListener('click', () => collectionsDialog.close());
$('collection-form').addEventListener('submit', async event => {
  event.preventDefault();
  const name = $('collection-name').value.trim();
  if (!name) return;
  try {
    await call('/api/marketplace/collections', {
      name, kind: $('collection-kind').value, description: $('collection-description').value.trim(),
    });
    $('collection-form').reset();
    await loadCollections();
    popup('컬렉션을 만들었습니다.');
  } catch (error) { popup(error.message, true); }
});
$('collection-delete').addEventListener('click', async () => {
  if (!state.openCollection) return;
  if (!await marketConfirm('이 컬렉션을 삭제할까요? 담긴 참조 목록만 삭제되며 원본 자료는 유지됩니다.', { okLabel: '삭제', danger: true })) return;
  try {
    await call('/api/marketplace/collections/' + encodeURIComponent(state.openCollection) + '/delete', {});
    state.openCollection = ''; collectionDetail.hidden = true;
    await loadCollections();
  } catch (error) { popup(error.message, true); }
});
$('copy-close').addEventListener('click', () => copyDialog.close());
$('copy-form').addEventListener('submit', submitCopy);

$('open-reports').addEventListener('click', async () => {
  if (!reportDialog.open) reportDialog.showModal();
  reportBody.replaceChildren(Object.assign(document.createElement('p'), { textContent: '신고를 불러오는 중입니다…' }));
  try {
    const result = await call('/api/marketplace/reports');
    if (result.reviewer !== true) throw Error('문항 신고 검토 권한이 없습니다.');
    reportBody.replaceChildren();
    for (const item of result.reports || []) {
      const box = document.createElement('section'); box.className = 'mine-section';
      const typeName = ({ problem: '문항', game: '정적 게임', server_game: '서버형 게임', game_content: '게임 자료' })[item.report_type] || '자료';
      const isGameContentReport = item.report_type === 'game_content';
      const title = document.createElement('h3'); title.textContent = `${typeName} · ${item.share_title || '제목 없음'}`;
      const statusText = isGameContentReport
        ? ({ open: '접수', dismissed: '게시 유지', withdrawn: '숨김 처리' })[item.status] || item.status : item.status;
      const info = document.createElement('p'); info.textContent = `상태: ${statusText} · 신고자: ${item.reporter_id} · ${fmtDate(item.created_at)}`;
      const reason = document.createElement('p'); reason.textContent = '신고 사유: ' + (item.reason || '');
      box.append(title, info, reason);
      if (item.status === 'open') {
        const note = document.createElement('textarea'); note.rows = 2; note.maxLength = 500;
        note.placeholder = '검토 메모 (선택, 최대 500자)'; box.append(note);
        box.append(actionButton('게시를 유지하고 검토 완료', false, async () => {
          await call('/api/marketplace/reports/' + encodeURIComponent(item.id) + '/review',
            { decision: 'dismissed', note: note.value.trim() });
          popup('신고 검토를 완료했습니다.'); $('open-reports').click();
        }));
        box.append(actionButton(isGameContentReport ? '숨김으로 처리' : '게시 중단으로 처리', true, async () => {
          if (!await marketConfirm(isGameContentReport
            ? '이 게임 자료를 숨길까요? 숨기면 다른 교사가 더 이상 찾거나 가져올 수 없고, 올린 교사도 다시 나눌 수 없습니다.'
            : `해당 ${typeName}의 신규 조회와 다운로드를 막을까요?`,
          { okLabel: isGameContentReport ? '숨기기' : '막기', danger: true })) return;
          await call('/api/marketplace/reports/' + encodeURIComponent(item.id) + '/review',
            { decision: 'withdrawn', note: note.value.trim() });
          popup(isGameContentReport ? '신고 검토와 게임 자료 숨김을 기록했습니다.' : `신고 검토와 ${typeName} 게시 중단을 기록했습니다.`); $('open-reports').click();
        }));
      } else {
        const review = document.createElement('p');
        review.textContent = `검토: ${statusText} · ${item.review_note || ''}`; box.append(review);
      }
      reportBody.append(box);
    }
    if (!(result.reports || []).length)
      reportBody.append(Object.assign(document.createElement('p'), { textContent: '접수된 자료 신고가 없습니다.' }));
  } catch (error) {
    reportBody.replaceChildren(Object.assign(document.createElement('p'), { textContent: error.message }));
  }
});
$('report-close').addEventListener('click', () => reportDialog.close());


/* ------------------------------------------------ Class Material Upload */
const materialUploadDialog = $('material-upload-dialog');
const materialUploadForm = $('material-upload-form');
const materialUploadProgress = $('mat-progress-box') || $('material-upload-progress');
const materialUploadBar = $('mat-progress') || $('material-upload-bar');
const materialUploadText = $('mat-progress-text');
const materialUploadStatus = $('mat-upload-status') || $('material-upload-status');

function openMaterialUpload() {
  if (shareDialog && shareDialog.open) shareDialog.close();
  if (!materialUploadForm) return;
  materialUploadForm.reset();
  if (materialUploadProgress) materialUploadProgress.hidden = true;
  if (materialUploadBar) materialUploadBar.value = 0;
  if (materialUploadText) materialUploadText.textContent = '0%';
  if (materialUploadStatus) materialUploadStatus.textContent = '';
  const appRow = $('mat-app-kind-row') || $('material-app-kind-row');
  if (appRow) appRow.hidden = true;
  if (materialUploadDialog) materialUploadDialog.showModal();
}

if ($('open-material-upload')) {
  $('open-material-upload').addEventListener('click', openMaterialUpload);
}
if ($('share-material-btn')) {
  $('share-material-btn').addEventListener('click', openMaterialUpload);
}
if ($('material-upload-close')) {
  $('material-upload-close').addEventListener('click', () => materialUploadDialog?.close());
}

const subtypeSelect = $('mat-subtype') || $('material-subtype');
if (subtypeSelect) {
  subtypeSelect.addEventListener('change', () => {
    const isApp = subtypeSelect.value === 'app';
    const appRow = $('mat-app-kind-row') || $('material-app-kind-row');
    const appSelect = $('mat-app-kind') || $('material-app-kind');
    if (appRow) appRow.hidden = !isApp;
    if (!isApp && appSelect) appSelect.value = '';
  });
}

async function sha256Hex(arrayBuffer) {
  const hashBuffer = await crypto.subtle.digest('SHA-256', arrayBuffer);
  const hashArray = Array.from(new Uint8Array(hashBuffer));
  return hashArray.map(b => b.toString(16).padStart(2, '0')).join('');
}

// MKCOVER: the optional cover of a class material is sent after the upload is complete.
const materialCover = window.MarketCover && $('mat-cover-field')
  ? window.MarketCover.field($('mat-cover-field'), { getRow: () => ({
    type: 'class_material', title: ($('mat-title') || $('material-title'))?.value.trim() || '',
    subject: ($('mat-subject') || $('material-subject'))?.value || '',
    grade_band: ($('mat-grade') || $('material-grade'))?.value || '' }) })
  : null;

if (materialUploadForm) {
  materialUploadForm.addEventListener('submit', async event => {
    event.preventDefault();
    const fileInput = $('mat-file') || $('material-file');
    const file = fileInput?.files?.[0];
    if (!file) {
      window.marketAlert?.('업로드할 파일을 선택해 주세요.');
      return;
    }
    const stSelect = $('mat-subtype') || $('material-subtype');
    const subtype = stSelect?.value;
    if (!subtype) {
      window.marketAlert?.('자료 구분을 선택해 주세요.');
      return;
    }
    const appKindSelect = $('mat-app-kind') || $('material-app-kind');
    const appKind = subtype === 'app' ? (appKindSelect?.value || '') : '';
    if (subtype === 'app' && !appKind) {
      window.marketAlert?.('애플리케이션 유형(웹 앱 / 설치형)을 선택해 주세요.');
      return;
    }
    const titleInput = $('mat-title') || $('material-title');
    const title = titleInput?.value.trim();
    if (!title) {
      window.marketAlert?.('자료 제목을 입력해 주세요.');
      return;
    }
    const rightsCheck = $('mat-rights') || $('material-rights');
    if (rightsCheck && !rightsCheck.checked) {
      window.marketAlert?.('저작권 및 개인정보 미포함 확인에 동의해 주세요.');
      return;
    }

    const submitBtn = $('mat-submit-btn') || $('material-upload-submit');
    if (materialUploadProgress) materialUploadProgress.hidden = false;
    if (materialUploadBar) materialUploadBar.value = 0;
    if (materialUploadText) materialUploadText.textContent = '0%';
    if (materialUploadStatus) materialUploadStatus.textContent = '파일 해시를 계산하고 무결성을 확인하는 중입니다…';
    if (submitBtn) submitBtn.disabled = true;

    try {
      const buffer = await file.arrayBuffer();
      const sha256 = await sha256Hex(buffer);

      if (materialUploadStatus) materialUploadStatus.textContent = '업로드 세션을 시작하는 중입니다…';
      const startRes = await call('/api/class-materials/upload/start', {
        filename: file.name,
        size: file.size,
        size_bytes: file.size,
        mime_type: file.type || 'application/octet-stream',
        sha256: sha256,
        subtype: subtype,
        app_kind: appKind,
        title: title,
        description: ($('mat-desc') || $('material-desc'))?.value.trim() || '',
        subject: ($('mat-subject') || $('material-subject'))?.value || '',
        grade_band: ($('mat-grade') || $('material-grade'))?.value || '',
        unit: ($('mat-unit') || $('material-unit'))?.value.trim() || '',
        tags: (($('mat-tags') || $('material-tags'))?.value || '').split(',').map(t => t.trim()).filter(Boolean),
        rights_confirmed: true,
      });

      const sessionId = startRes.session_id;
      const chunkSize = startRes.chunk_size;
      const totalChunks = startRes.total_chunks;

      for (let i = 0; i < totalChunks; i++) {
        const start = i * chunkSize;
        const end = Math.min(start + chunkSize, file.size);
        const chunkBuffer = buffer.slice(start, end);
        const chunkSha = await sha256Hex(chunkBuffer);

        if (materialUploadStatus) materialUploadStatus.textContent = `조각 전송 중... (${i + 1}/${totalChunks})`;

        const chunkRes = await fetch('/api/class-materials/upload/chunk', {
          method: 'PUT',
          headers: {
            'X-Session-ID': sessionId,
            'X-Chunk-Index': String(i),
            'X-Chunk-SHA256': chunkSha,
            'Content-Type': 'application/octet-stream',
          },
          body: chunkBuffer,
        });
        if (!chunkRes.ok) {
          const errBody = await chunkRes.json().catch(() => ({}));
          throw new Error(errBody.error || `청크 ${i + 1} 업로드 실패 (HTTP ${chunkRes.status})`);
        }

        const pct = Math.round(((i + 1) / totalChunks) * 100);
        if (materialUploadBar) materialUploadBar.value = pct;
        if (materialUploadText) materialUploadText.textContent = `${pct}%`;
      }

      if (materialUploadStatus) materialUploadStatus.textContent = '업로드 완료 및 보안 검토 등록 중…';
      const completed = await call('/api/class-materials/upload/complete', {
        session_id: sessionId,
      });
      // The share is done; a cover that fails to upload never turns it into a failure.
      const coverOutcome = materialCover ? await materialCover.upload('class_material', completed.id) : { status: 'none' };

      if (materialUploadDialog) materialUploadDialog.close();
      popup(window.MarketCover ? window.MarketCover.sharedMessage('수업 자료를 업로드하고 마켓플레이스에 등록했습니다.', coverOutcome)
        : '수업 자료를 업로드하고 마켓플레이스에 등록했습니다.');
      await search(true);
    } catch (err) {
      if (materialUploadStatus) materialUploadStatus.textContent = '업로드 실패: ' + err.message;
      window.marketAlert?.('자료 업로드 중 오류가 발생했습니다: ' + err.message);
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });
}


boot();
