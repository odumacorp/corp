/**
 * Oduma Corp Service Worker
 * Keeps the offline page, plus pages people choose to save ("Save Offline"), readable without a connection.
 * Only pages saved on purpose are kept: ordinary browsing (messages, inbox, dashboards) is never stored, so nothing
 * private stays behind on a shared computer.
 */

const CACHE_NAME = 'oduma-v2';
const OFFLINE_URL = '/offline/';

// ── Install: keep the offline page ────────────────────────────────────────────
self.addEventListener('install', function(event) {
  event.waitUntil(
    caches.open(CACHE_NAME).then(function(cache) {
      return cache.add(new Request(OFFLINE_URL, { credentials: 'same-origin' })).catch(function() {});
    })
  );
  self.skipWaiting();
});

// ── Activate: remove older caches (v1 stored every page visited) ──────────────
self.addEventListener('activate', function(event) {
  event.waitUntil(
    caches.keys().then(function(keys) {
      return Promise.all(
        keys.filter(function(k) { return k !== CACHE_NAME; })
            .map(function(k) { return caches.delete(k); })
      );
    })
  );
  self.clients.claim();
});

// ── Fetch: always the network; offline, a saved copy or the offline page ──────
self.addEventListener('fetch', function(event) {
  var req = event.request;
  if (req.method !== 'GET' || req.mode !== 'navigate') return;
  if (!req.url.startsWith(self.location.origin)) return;

  event.respondWith(
    fetch(req).catch(function() {
      return caches.match(req, { ignoreSearch: true }).then(function(cached) {
        return cached || caches.match(OFFLINE_URL);
      });
    })
  );
});

// ── Message: save or remove a page (the "Save Offline" button) ────────────────
self.addEventListener('message', function(event) {
  var data = event.data || {}, port = event.ports && event.ports[0];
  function reply(ok) { if (port) port.postMessage({ ok: ok }); }
  if (data.type === 'CACHE_URL' && data.url) {
    caches.open(CACHE_NAME).then(function(cache) {
      return fetch(new Request(data.url, { credentials: 'same-origin' })).then(function(response) {
        if (!response.ok) return reply(false);
        return cache.put(data.url, response).then(function() { reply(true); });
      });
    }).catch(function() { reply(false); });
  }
  if (data.type === 'REMOVE_URL' && data.url) {
    caches.open(CACHE_NAME).then(function(cache) { return cache.delete(data.url); }).then(function() { reply(true); });
  }
  if (data.type === 'CLEAR_ALL') {  // on log out
    caches.delete(CACHE_NAME).then(function() { reply(true); });
  }
});
