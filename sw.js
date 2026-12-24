// Change the version if you edit this file's caching rules
const CACHE = 'panda-v2';

self.addEventListener('install', () => self.skipWaiting());

self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const key of await caches.keys())
    if (key.startsWith('panda-') && key !== CACHE) await caches.delete(key);
  await self.clients.claim();
  // save the page that is already open, so it works offline after one visit
  const cache = await caches.open(CACHE);
  for (const c of await self.clients.matchAll({ type: 'window' }))
    await cache.add(c.url.split('#')[0]).catch(() => {});
})()));

// Network first (so updates show up), saved copy when offline
self.addEventListener('fetch', e => {
  const req = e.request;
  const url = new URL(req.url);
  const fonts = /^fonts\.(googleapis|gstatic)\.com$/.test(url.hostname);
  if (req.method !== 'GET' || (url.origin !== location.origin && !fonts)) return;
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    try {
      const res = await fetch(req);
      if (res.ok || res.type === 'opaque') e.waitUntil(cache.put(req, res.clone()));
      return res;
    } catch (err) {
      return (await cache.match(req, { ignoreSearch: req.mode === 'navigate' })) || Response.error();
    }
  })());
});
