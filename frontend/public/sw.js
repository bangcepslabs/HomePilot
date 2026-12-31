/* global self, caches, URL, fetch */
const CACHE_NAME = "homepilot-static-v2";
const STATIC_PATH = /^(\/assets\/|\/icons\/)/;

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const shellResponse = await fetch("/index.html", { cache: "no-store" });
    if (!shellResponse.ok || shellResponse.type !== "basic") throw new Error("app shell unavailable");
    const shellMarkup = await shellResponse.clone().text();
    const shellAssets = [...shellMarkup.matchAll(/(?:src|href)=["'](\/assets\/[^"']+)["']/g)]
      .map((match) => match[1]);
    const cache = await caches.open(CACHE_NAME);
    await cache.put("/index.html", shellResponse);
    await cache.addAll([
      "/offline.html",
      "/icons/homepilot-192.svg",
      "/icons/homepilot-512.svg",
      ...shellAssets,
    ]);
  })());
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
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(async () => {
      const offlinePage = await caches.match("/offline.html");
      if (offlinePage) return offlinePage;
      // eslint-disable-next-line no-undef
      return new Response("HomePilot is offline and the app shell is unavailable.", {
        status: 503,
        headers: { "Content-Type": "text/plain; charset=utf-8" },
      });
    }));
    return;
  }
  if (!STATIC_PATH.test(url.pathname)) return;
  if (url.pathname.startsWith("/api/") || url.pathname === "/" || url.pathname.endsWith(".html")) return;
  event.respondWith(caches.match(request).then((cached) => cached || fetch(request).then((response) => {
    if (response.ok && response.type === "basic") {
      event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.put(request, response.clone())));
    }
    return response;
  })));
});
