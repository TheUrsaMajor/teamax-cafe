// Missed-order notifications only. It does not store or change any page.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('push', e => {
  let d = {}; try { d = e.data.json(); } catch (x) {}
  e.waitUntil(self.registration.showNotification(d.title || 'An order is waiting', { body: d.body || 'Open the waiter screen.', tag: d.tag || 'late', renotify: true, requireInteraction: true, icon: '/icon-192.png', vibrate: [400, 150, 400, 150, 400] }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(l => { const to = /^a/.test(e.notification.tag) ? '/admin' : '/staff', w = l.find(c => new URL(c.url).pathname === to); return w ? w.focus() : self.clients.openWindow(to); }));
});
