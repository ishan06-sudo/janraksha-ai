const cacheName = 'janraksha-public-guidance-v1'
const paths = ['/offline.html', '/offline.css', '/mark.svg']
self.addEventListener('install', event => {
  event.waitUntil(caches.open(cacheName).then(cache => cache.addAll(paths)))
  self.skipWaiting()
})
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys
    .filter(key => key.startsWith('janraksha-public-guidance-') && key !== cacheName)
    .map(key => caches.delete(key)))).then(() => self.clients.claim()))
})
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url)
  if (event.request.method !== 'GET' || url.origin !== location.origin) return
  if (event.request.mode === 'navigate' && (url.pathname === '/' || url.pathname === '/offline.html')) {
    event.respondWith(fetch(event.request).catch(async () => (await caches.match('/offline.html')) ?? Response.error()))
  } else if (paths.includes(url.pathname)) {
    event.respondWith(caches.match(event.request).then(cached => cached || fetch(event.request)))
  }
})
