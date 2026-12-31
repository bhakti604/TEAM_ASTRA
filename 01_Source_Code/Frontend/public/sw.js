// Keeps the app shell for weak connections. It never stores personal data:
//  - only files of this site are handled; the API (another address, or /api/...) is left to the network
//  - the kept pages are the empty public shells; complaints are loaded later by the app, with the citizen's session
//  - the officer console is never kept
const CACHE = "pratisaad-shell-v1";
const PAGES = ["/", "/citizen", "/login"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(PAGES)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((k) => Promise.all(k.filter((x) => x !== CACHE).map((x) => caches.delete(x)))).then(() => self.clients.claim()));
});

const keep = (key, res) => {
  if (res.ok) {
    const copy = res.clone();
    caches.open(CACHE).then((c) => c.put(key, copy));
  }
  return res;
};

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin || /^\/(api|officer)(\/|$)/.test(url.pathname)) return;
  if (url.pathname.startsWith("/_next/static/") || url.pathname.startsWith("/icons/")) {
    // file names change with their content, so a kept copy is always the right one
    e.respondWith(caches.match(e.request).then((hit) => hit || fetch(e.request).then((r) => keep(e.request, r))));
  } else if (e.request.mode === "navigate" && PAGES.includes(url.pathname)) {
    e.respondWith(fetch(e.request).then((r) => keep(url.pathname, r)).catch(() => caches.match(url.pathname)));
  }
});
