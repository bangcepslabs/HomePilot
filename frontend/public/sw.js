/* global self, caches, URL, fetch */
const CACHE_NAME = "homepilot-static-v1";
const STATIC_PATH = /^(\/assets\/|\/icons\/)/;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll([
    "/icons/homepilot-192.svg",
    "/icons/homepilot-512.svg",
  ])));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(
    keys.filter((key) => key.startsWith("homepilot-static-") && key !== CACHE_NAME).map((key) => caches.delete(key)),
  )));
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin || !STATIC_PATH.test(url.pathname)) return;
  if (url.pathname.startsWith("/api/") || url.pathname === "/" || url.pathname.endsWith(".html")) return;
  event.respondWith(caches.match(request).then((cached) => cached || fetch(request).then((response) => {
    if (response.ok && response.type === "basic") {
      const copy = response.clone();
      void caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
    }
    return response;
  })));
});

\n