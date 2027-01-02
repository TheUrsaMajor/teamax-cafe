// Notifications for every device. On the counter tablet only, it also keeps the waiter screen itself, so it opens without internet.
const KEPT = 'teamax-till';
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

const quick = (p, ms) => Promise.race([p, new Promise((ok, no) => setTimeout(() => no(new Error('slow')), ms))]);
// Saves one whole version: the page goes in last, only after every file it names is there. So the kept page always has its own files.
async function keep(page, text, pics) {
  const c = await caches.open(KEPT), need = [...text.matchAll(/(?:src|href)="(\/[^"]+)"/g)].map(m => m[1]), css = need.filter(u => /\.css/.test(u));
  const get = async u => { const old = await c.match(u); if (old) return old; const r = await fetch(u); if (!r.ok) throw new Error(u); await c.put(u, r.clone()); return r; };
  for (const u of css) { const t = await (await get(u)).clone().text(); for (const m of t.matchAll(/url\(["']?(\/[^"')]+)/g)) need.push(m[1]); }
  await Promise.all([...new Set([...need, '/qr.js', '/icon-192.png'])].map(get)); await c.put('/staff', page);
  await Promise.all((pics || []).map(u => get(u).catch(() => {})));
  const now = new Set(need); for (const k of await c.keys()) { const u = new URL(k.url); if (u.search && !now.has(u.pathname + u.search)) await c.delete(k); }
}
self.addEventListener('message', e => {
  if (!e.data || e.data.do !== 'keep') return; const say = ok => e.ports[0] && e.ports[0].postMessage({ ok });
  e.waitUntil((async () => { try { const r = await fetch('/staff', { cache: 'no-store' }); if (!r.ok) throw 0; await keep(r.clone(), await r.text(), e.data.pics); say(true); } catch (x) { const c = await caches.open(KEPT); say(!!await c.match('/staff')); } })());
});
// The newest page when the internet works, the kept one when it doesn't or is too slow.
async function page(req) {
  if (!await caches.has(KEPT)) return fetch(req); const c = await caches.open(KEPT), old = await c.match('/staff'); if (!old) return fetch(req);
  try { const r = await quick(fetch('/staff', { cache: 'no-store' }), 4000); if (!r.ok) return old; const t = await r.clone().text(); if (t !== await old.clone().text()) await quick(keep(r.clone(), t), 8000); return r; } catch (x) { return old; }
}
async function file(req) { const c = await caches.has(KEPT) ? await caches.open(KEPT) : null, hit = c && await c.match(req); return hit || fetch(req); }
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url); if (r.method !== 'GET' || u.origin !== self.location.origin) return;
  if (r.mode === 'navigate') { if (u.pathname === '/staff') e.respondWith(page(r)); return; }
  if (/^\/(staff\.js|panel\.css|qr\.js|staff\.webmanifest|icon[\w-]*\.(png|svg)|fonts\/|img\/)/.test(u.pathname)) e.respondWith(file(r));
});
