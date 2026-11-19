// Trusted, same-origin document viewer for the class showcase. PDF pages are drawn on a canvas
// by pdf.js; Hangul (HWP/HWPX) pages are rendered to SVG text by rhwp and shown ONLY as an
// <img> backed by a blob URL, so scripts inside a document can never run. Uploaded files are
// never inserted as markup. The raw download keeps its own sandbox CSP.
import {getDocument, GlobalWorkerOptions} from './vendor/pdfjs/pdf.mjs';

GlobalWorkerOptions.workerSrc = '/vendor/pdfjs/pdf.worker.mjs';
const status = document.getElementById('status');
const canvas = document.getElementById('page');
const hwpImage = document.getElementById('hwp-page');
const controls = document.getElementById('controls');
const previous = document.getElementById('previous');
const next = document.getElementById('next');
const smaller = document.getElementById('smaller');
const larger = document.getElementById('larger');
const MAX_BYTES = 5 * 1024 * 1024;
const MAX_SVG_CHARS = 24 * 1024 * 1024;
const ID_PATTERN = /^[A-Za-z0-9_-]{1,200}$/;
const MIME_PDF = 'application/pdf';
const MIME_HWP = 'application/x-hwp';
const MIME_HWPX = 'application/vnd.hancom.hwpx';

let documentTask, pdf, renderTask, revision = 0;
let hwpDoc, hwpUrl = '', hwpPages = 0;
let currentPage = 1, currentZoom = 100, mode = '';

function message(text, state) {
  status.textContent = text;
  status.dataset.state = state;
}
function failed(text) {
  canvas.hidden = true;
  hwpImage.hidden = true;
  controls.hidden = true;
  message(typeof text === 'string' ? text
    : '문서를 표시할 수 없습니다. 접근 권한과 파일 형식을 확인하거나 원본을 내려받아 확인해 주세요.', 'error');
}
function pageFromHash(total) {
  const options = new URLSearchParams(location.hash.slice(1));
  currentPage = Math.trunc(Math.max(1, Math.min(total, Number(options.get('page')) || 1)));
  currentZoom = Math.max(50, Math.min(200, Number(options.get('zoom')) || 100));
}
function move(page, zoom) {
  location.hash = new URLSearchParams({page: String(page), zoom: String(zoom)}).toString();
}
function updateButtons(total) {
  previous.disabled = currentPage <= 1;
  next.disabled = currentPage >= total;
}

async function renderPdfPage() {
  const ownRevision = ++revision;
  if (renderTask) {
    renderTask.cancel();
    try { await renderTask.promise; } catch (_) { /* Superseded page. */ }
  }
  if (ownRevision !== revision) return;
  canvas.hidden = true;
  canvas.dataset.rendered = 'false';
  pageFromHash(pdf.numPages);
  updateButtons(pdf.numPages);
  const page = await pdf.getPage(currentPage);
  if (ownRevision !== revision) return;
  const base = page.getViewport({scale: 1});
  const scale = Math.min(currentZoom / 100 * Math.min(devicePixelRatio || 1, 2),
    4096 / base.width, 4096 / base.height,
    Math.sqrt(8_000_000 / (base.width * base.height)));
  const viewport = page.getViewport({scale});
  canvas.width = Math.ceil(viewport.width);
  canvas.height = Math.ceil(viewport.height);
  renderTask = page.render({canvasContext: canvas.getContext('2d'), viewport});
  try { await renderTask.promise; } catch (error) {
    if (ownRevision !== revision || error.name === 'RenderingCancelledException') return;
    throw error;
  }
  if (ownRevision !== revision) return;
  canvas.hidden = false;
  canvas.dataset.rendered = 'true';
  message(`${currentPage} / ${pdf.numPages} 쪽 · 읽기 전용`, 'rendered');
}

function registerTextMeasure() {
  // rhwp lays text out with the browser's own canvas metrics.
  const context = document.createElement('canvas').getContext('2d');
  globalThis.measureTextWidth = (font, text) => {
    context.font = font;
    return context.measureText(text).width;
  };
}
async function renderHwpPage() {
  const ownRevision = ++revision;
  pageFromHash(hwpPages);
  updateButtons(hwpPages);
  hwpImage.hidden = true;
  hwpImage.dataset.rendered = 'false';
  const svg = hwpDoc.renderPageSvg(currentPage - 1);
  if (ownRevision !== revision) return;
  if (typeof svg !== 'string' || svg.length > MAX_SVG_CHARS) throw Error('Invalid page');
  const url = URL.createObjectURL(new Blob([svg], {type: 'image/svg+xml'}));
  const previousUrl = hwpUrl;
  hwpUrl = url;
  await new Promise((resolve, reject) => {
    hwpImage.onload = resolve;
    hwpImage.onerror = () => reject(Error('Page image failed'));
    hwpImage.src = url;
  });
  if (previousUrl) URL.revokeObjectURL(previousUrl);
  hwpImage.style.width = currentZoom + '%';
  hwpImage.hidden = false;
  hwpImage.dataset.rendered = 'true';
  message(`${currentPage} / ${hwpPages} 쪽 · 읽기 전용`, 'rendered');
}

async function readBounded(response) {
  if (Number(response.headers.get('content-length')) > MAX_BYTES) throw Error('Too large');
  const reader = response.body.getReader();
  const chunks = []; let size = 0;
  for (;;) {
    const {done, value} = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > MAX_BYTES) { await reader.cancel(); throw Error('Too large'); }
    chunks.push(value);
  }
  const data = new Uint8Array(size); let offset = 0;
  for (const chunk of chunks) { data.set(chunk, offset); offset += chunk.byteLength; }
  return data;
}

async function load() {
  const params = new URL(location.href).searchParams;
  const ids = ['class_id', 'showcase_id', 'media_id'].map(key => params.get(key));
  if (!ids.every(value => value && ID_PATTERN.test(value))) throw Error('Invalid file');
  const query = new URLSearchParams({class_id: ids[0], showcase_id: ids[1], media_id: ids[2]});
  const response = await fetch('/api/essay/showcase-media?' + query.toString(),
    {credentials: 'same-origin', cache: 'no-store', redirect: 'error'});
  if (!response.ok) throw Error('Access denied');
  const type = (response.headers.get('content-type') || '').split(';')[0].trim().toLowerCase();
  if (type !== MIME_PDF && type !== MIME_HWP && type !== MIME_HWPX) {
    await response.body?.cancel();
    failed('이 형식은 미리 볼 수 없습니다. 내려받아 확인해 주세요.');
    return;
  }
  const data = await readBounded(response);
  controls.hidden = false;
  smaller.onclick = () => move(currentPage, Math.max(50, currentZoom - 25));
  larger.onclick = () => move(currentPage, Math.min(200, currentZoom + 25));
  if (type === MIME_PDF) {
    mode = 'pdf';
    documentTask = getDocument({data, isEvalSupported: false, enableXfa: false,
      cMapUrl: '/vendor/pdfjs/cmaps/', cMapPacked: true,
      standardFontDataUrl: '/vendor/pdfjs/standard_fonts/', wasmUrl: '/vendor/pdfjs/wasm/'});
    pdf = await documentTask.promise;
    previous.onclick = () => move(Math.max(1, currentPage - 1), currentZoom);
    next.onclick = () => move(Math.min(pdf.numPages, currentPage + 1), currentZoom);
    addEventListener('hashchange', () => renderPdfPage().catch(() => failed()));
    await renderPdfPage();
    return;
  }
  mode = 'hwp';
  message('한글 문서를 준비하고 있습니다.', 'loading');
  registerTextMeasure();
  // The Hangul engine is only downloaded when a Hangul document is opened.
  const rhwp = await import('./vendor/rhwp/rhwp.js');
  await rhwp.default({module_or_path: '/vendor/rhwp/rhwp_bg.wasm'});
  try {
    hwpDoc = new rhwp.HwpDocument(data);
  } catch (_) {
    failed('한글 문서 형식이 올바르지 않거나 열 수 없는 문서입니다. 내려받아 확인해 주세요.');
    return;
  }
  hwpPages = hwpDoc.pageCount();
  if (!hwpPages) { failed('한글 문서 형식이 올바르지 않거나 열 수 없는 문서입니다. 내려받아 확인해 주세요.'); return; }
  previous.onclick = () => move(Math.max(1, currentPage - 1), currentZoom);
  next.onclick = () => move(Math.min(hwpPages, currentPage + 1), currentZoom);
  addEventListener('hashchange', () => renderHwpPage().catch(() => failed()));
  await renderHwpPage();
}
addEventListener('pagehide', () => {
  revision++;
  renderTask?.cancel();
  documentTask?.destroy();
  canvas.width = canvas.height = 0;
  if (hwpUrl) URL.revokeObjectURL(hwpUrl);
  hwpUrl = '';
  try { hwpDoc?.free(); } catch (_) { /* Already released. */ }
  hwpDoc = null;
}, {once: true});
load().catch(() => failed());
