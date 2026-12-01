// Lets the site open offline. Pages and news.json are network-first, so updates show up right away.
const CACHE = "newshub-v2";
const SHELL = ["./", "./index.html", "./manifest.json", "./icon.svg"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
  );
  self.clients.claim();
});

function networkFirst(req, key) {
  return fetch(req)
    .then(res => {
      const copy = res.clone();
      caches.open(CACHE).then(c => c.put(key || req, copy));
      return res;
    })
    .catch(() => caches.match(key || req));
}

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;

  if (url.pathname.endsWith("news.json")) {
    e.respondWith(networkFirst(e.request, "news.json"));
    return;
  }

  if (e.request.mode === "navigate" || url.pathname.endsWith(".html") || url.pathname.endsWith("/")) {
    e.respondWith(networkFirst(e.request));
    return;
  }

  e.respondWith(caches.match(e.request).then(hit => hit || fetch(e.request)));
});
