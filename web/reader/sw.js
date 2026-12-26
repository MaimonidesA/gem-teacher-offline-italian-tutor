'use strict';
// Keeps the app for reading away from home. The page itself keeps the books, in the cache "parliamo".
const FILES = ['./', 'app.js', 'covers.js', 'epub.js', 'library.js', 'platform.js', 'player.js', 'reader.js', 'text.js', 'tips.js', 'ui.js',
  'style.css', 'icon.svg', 'fonts/literata.woff2'];
/** All files at once or none, so that parts of two versions are never mixed. */
const renew = async () => (await caches.open('parliamo-app')).addAll(FILES);

addEventListener('install', event => event.waitUntil(renew().then(() => skipWaiting())));
addEventListener('activate', event => event.waitUntil((async () => {
  for (const name of await caches.keys()) if (name.startsWith('parliamo-reader-shell')) await caches.delete(name);
  await clients.claim();
})()));

addEventListener('fetch', event => {
  const {request} = event;
  if (request.method !== 'GET') return;
  if (request.mode === 'navigate') event.waitUntil(renew().catch(() => {}));         // for the next visit
  event.respondWith((async () => {
    const list = request.url.endsWith('/library/library.json');
    const kept = await caches.match(request, {ignoreSearch: true});
    if (kept && !list) return kept;
    try {
      const response = await fetch(request, kept && {signal: AbortSignal.timeout(3000)});
      if (list && response.ok) (await caches.open('parliamo-app')).put(request, response.clone());
      return response;
    } catch (error) {
      if (kept) return kept;
      throw error;
    }
  })());
});
