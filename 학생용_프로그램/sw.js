/* ThinkGrow student app-shell service worker.
 *
 * Purpose: let the already-installed student app start when the device is
 * offline. Only the shell files that essay.html loads are cached. API calls,
 * attachments and every other page are never cached, so the offline data flow
 * still comes from IndexedDB through essay-offline.js.
 *
 * Strategy: network-first with a cache fallback. Hosting sends
 * Cache-Control: no-cache, but Cache Storage is independent from the HTTP
 * cache, so the copy below survives a real offline reload. Online loads always
 * refresh the cached copy, which keeps the offline shell current without a
 * per-build version bump. Student font pieces are the one exception: they are
 * kept cache-first, and all of them are fetched once after activation (see
 * isFontPiece and warmFonts).
 */
const CACHE_PREFIX = 'thinkgrow-student-shell-';
const CACHE_VERSION = 'v1';
const CACHE_NAME = CACHE_PREFIX + CACHE_VERSION;
const SCOPE = new URL(self.registration.scope);
const APP_SHELL = ['essay.html', 'essay.css', 'essay-app.js', 'help-request-widget.js', 'theme.js', 'app-dialog.css', 'student-metro.css', 'student-launch.css', 'student-tile.css', 'vendor/fonts/asta-sans-5.3.1/asta-sans.css', 'student-icons.js', 'student-launch.js']
  .map(name => new URL(name, SCOPE).href);
const APP_PAGE = APP_SHELL[0];
const ASSETS = new Set(APP_SHELL.slice(1));
const REQUIRED = new Set([APP_PAGE, APP_SHELL[1], APP_SHELL[2]]);

function sameOrigin(url) {
  return url.origin === SCOPE.origin;
}

function inScope(url) {
  return sameOrigin(url) && url.pathname.startsWith(SCOPE.pathname);
}

function canonical(url) {
  return url.origin + url.pathname;
}

async function networkFirst(request, cacheKey) {
  const cache = await caches.open(CACHE_NAME);
  try {
    const response = await fetch(request);
    if (response && response.ok) await cache.put(cacheKey, response.clone());
    return response;
  } catch (error) {
    const cached = await cache.match(cacheKey, { ignoreSearch: true });
    if (cached) return cached;
    throw error;
  }
}

// Font pieces (vendor/fonts/<name>-<version>/*.woff2) never change under the same
// path: a new font version gets a new folder. The browser only asks for the pieces
// that the shown text needs, so each piece is kept after its first download and the
// offline app keeps the same letters it showed online.
function isFontPiece(url) {
  return url.pathname.startsWith(SCOPE.pathname + 'vendor/fonts/') && url.pathname.endsWith('.woff2');
}

// After activation, quietly download every font piece once (about 2 MB) so that
// text the student has not seen yet (for example an answer typed offline) still
// uses the same font offline. This never blocks install or page loads, and a
// piece that fails here is simply fetched again the next time it is needed.
const FONT_CSS = APP_SHELL.find(href => href.endsWith('/asta-sans.css'));

async function warmFonts() {
  const cache = await caches.open(CACHE_NAME);
  const sheet = await cache.match(FONT_CSS);
  if (!sheet) return;
  const pieces = [...(await sheet.text()).matchAll(/url\(\.\/([\w.-]+\.woff2)\)/g)]
    .map(match => new URL(match[1], FONT_CSS).href);
  for (const href of pieces) {
    if (await cache.match(href)) continue;
    try {
      const response = await fetch(href);
      if (response && response.ok) await cache.put(href, response);
    } catch (error) {
      return; // offline or the server is busy: try again on a later activation
    }
  }
}

async function cacheFirst(request, cacheKey) {
  const cache = await caches.open(CACHE_NAME);
  const cached = await cache.match(cacheKey);
  if (cached) return cached;
  const response = await fetch(request);
  if (response && response.ok) await cache.put(cacheKey, response.clone());
  return response;
}

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    const failed = [];
    await Promise.all(APP_SHELL.map(async url => {
      try {
        const response = await fetch(url, { cache: 'reload' });
        if (!response || !response.ok) throw new Error('HTTP ' + (response && response.status));
        await cache.put(url, response);
      } catch (error) {
        failed.push(url);
      }
    }));
    // Keep the previous worker (and its cache) when the shell itself could not
    // be downloaded. The optional widget may fail without blocking install.
    if (failed.some(url => REQUIRED.has(url))) {
      throw new Error('Student app shell could not be precached: ' + failed.join(', '));
    }
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names
      .filter(name => name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME)
      .map(name => caches.delete(name)));
    await self.clients.claim();
    warmFonts().catch(() => {});
  })());
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (!request || request.method !== 'GET') return;
  let url;
  try {
    url = new URL(request.url);
  } catch (error) {
    return;
  }
  if (!inScope(url)) return;
  if (request.mode === 'navigate') {
    // essay.html is the student app entry. Other navigations (QR entry, help
    // pages) keep the normal network behaviour.
    if (url.pathname !== new URL(APP_PAGE).pathname) return;
    event.respondWith(networkFirst(request, APP_PAGE));
    return;
  }
  const key = canonical(url);
  if (ASSETS.has(key)) event.respondWith(networkFirst(request, key));
  else if (isFontPiece(url)) event.respondWith(cacheFirst(request, key));
});
