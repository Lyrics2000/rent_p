{% load static %}// Makes the site installable, and shows a page of our own when there is no internet.
// Pages are never kept, because they hold private things and prices that change.
const KEEP = 'rentobay-1';
const OFFLINE = '{% url "growth:offline" %}';

self.addEventListener('install', event => {
    event.waitUntil(caches.open(KEEP).then(cache => cache.add(OFFLINE)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
    event.waitUntil(caches.keys()
        .then(names => Promise.all(names.filter(name => name !== KEEP).map(name => caches.delete(name))))
        .then(() => self.clients.claim()));
});

self.addEventListener('fetch', event => {
    const request = event.request;
    if (request.mode === 'navigate') {
        event.respondWith(fetch(request).catch(() => caches.match(OFFLINE)));
    } else if (request.method === 'GET' && request.url.startsWith(`${self.location.origin}{% get_static_prefix %}`)) {
        // Styles and scripts: the newest when there is internet, else the last ones we saw
        event.respondWith(fetch(request).then(response => {
            if (response.ok) {
                const copy = response.clone();
                event.waitUntil(caches.open(KEEP).then(cache => cache.put(request, copy)));
            }
            return response;
        }).catch(() => caches.match(request).then(kept => kept || Response.error())));
    }
});
