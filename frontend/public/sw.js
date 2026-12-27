/* Minimal PWA service worker — enables Android/Chrome "Add to Home Screen" without stale caching. */
self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", () => {
  // Network passthrough — always serves fresh builds and live API data.
});
