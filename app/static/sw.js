const CACHE = 'vitiaconnect-v5';
const ASSETS = ['/', '/favicon.png', '/static/img/favicon.ico', '/static/img/icon-192.png', '/static/img/icon-512.png', '/static/css/app.css', '/static/css/admin.css', '/static/js/app.js', '/static/js/map-config.js'];
self.addEventListener('install', event => event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(ASSETS))));
self.addEventListener('activate', event => event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE).map(key => caches.delete(key))))));
self.addEventListener('fetch', event => { if (event.request.method !== 'GET') return; event.respondWith(caches.match(event.request).then(cached => cached || fetch(event.request).then(response => { const copy = response.clone(); caches.open(CACHE).then(cache => cache.put(event.request, copy)); return response; }).catch(() => cached))); });
