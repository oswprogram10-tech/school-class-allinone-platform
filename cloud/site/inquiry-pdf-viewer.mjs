// Trusted, same-origin canvas renderer. Uploaded PDF scripts, links, forms and
// embedded files are never executed. The raw download retains its sandbox CSP.
import {getDocument, GlobalWorkerOptions} from './vendor/pdfjs/pdf.mjs';

GlobalWorkerOptions.workerSrc = '/vendor/pdfjs/pdf.worker.mjs';
const status = document.getElementById('status');
const canvas = document.getElementById('page');
const MAX_BYTES = 20 * 1024 * 1024;
let documentTask, pdf, renderTask, revision = 0;
let currentPage = 1, currentZoom = 100;

function message(text, state) {
  status.textContent = text;
  status.dataset.state = state;
}
async function render() {
  const ownRevision = ++revision;
  if (renderTask) {
    renderTask.cancel();
    try { await renderTask.promise; } catch (_) { /* Superseded page. */ }
  }
  if (ownRevision !== revision) return;
  canvas.hidden = true;
  canvas.dataset.rendered = 'false';
  const options = new URLSearchParams(location.hash.slice(1));
  const number = Math.max(1, Math.min(pdf.numPages, Number(options.get('page')) || 1));
  const zoom = Math.max(50, Math.min(200, Number(options.get('zoom')) || 100));
  currentPage = Math.trunc(number); currentZoom = zoom;
  document.getElementById('previous').disabled = currentPage <= 1;
  document.getElementById('next').disabled = currentPage >= pdf.numPages;
  const page = await pdf.getPage(Math.trunc(number));
  if (ownRevision !== revision) return;
  const base = page.getViewport({scale: 1});
  const scale = Math.min(zoom / 100 * Math.min(devicePixelRatio || 1, 2),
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
  message(`${Math.trunc(number)} / ${pdf.numPages} 페이지 · 읽기 전용`, 'rendered');
}
function failed() {
  canvas.hidden = true;
  message('PDF를 표시할 수 없습니다. 접근 권한과 파일 형식을 확인하거나 원본을 내려받아 확인해 주세요.', 'error');
}
async function load() {
  const id = new URL(location.href).searchParams.get('file_id');
  if (!id || !/^[A-Za-z0-9_-]{1,200}$/.test(id)) throw Error('Invalid file');
  const response = await fetch('/api/inquiry/file-download?file_id=' + encodeURIComponent(id),
    {credentials: 'same-origin', cache: 'no-store', redirect: 'error'});
  if (!response.ok || !response.headers.get('content-type')?.includes('application/pdf')) throw Error('Access denied');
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
  documentTask = getDocument({data, isEvalSupported: false, enableXfa: false,
    cMapUrl: '/vendor/pdfjs/cmaps/', cMapPacked: true,
    standardFontDataUrl: '/vendor/pdfjs/standard_fonts/', wasmUrl: '/vendor/pdfjs/wasm/'});
  pdf = await documentTask.promise;
  if (window.top === window) {
    document.getElementById('controls').hidden = false;
    const move = (page, zoom) => {
      location.hash = new URLSearchParams({page: String(page), zoom: String(zoom)}).toString();
    };
    document.getElementById('previous').onclick = () => move(Math.max(1, currentPage - 1), currentZoom);
    document.getElementById('next').onclick = () => move(Math.min(pdf.numPages, currentPage + 1), currentZoom);
    document.getElementById('smaller').onclick = () => move(currentPage, Math.max(50, currentZoom - 25));
    document.getElementById('larger').onclick = () => move(currentPage, Math.min(200, currentZoom + 25));
  }
  addEventListener('hashchange', () => render().catch(failed));
  await render();
}
addEventListener('pagehide', () => {
  revision++;
  renderTask?.cancel();
  documentTask?.destroy();
  canvas.width = canvas.height = 0;
}, {once: true});
load().catch(failed);
