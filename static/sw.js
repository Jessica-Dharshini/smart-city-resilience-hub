const C = "sc-v1";
self.addEventListener("install", e =>
  e.waitUntil(caches.open(C).then(c => c.addAll(["/"]))));
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  e.respondWith(fetch(e.request).then(r => {
    const copy = r.clone();
    caches.open(C).then(c => c.put(e.request, copy));
    return r;
  }).catch(() => caches.match(e.request)));
});