// The counter till: one tablet that keeps working without internet.
// Online it behaves like any waiter screen, and keeps a copy of the tables, bills and menu. When the connection drops, the same calls are answered
// from that copy by the rules below. Every action is written to the tablet's storage before the screen says it is done, and is sent later, in order, each once.
import { esc, inr, store, rpc, toast, sheet, closeSheet, clock, uid, fault, bno } from './common.js';
const FLAG = 'tm:till', DEV = 'tm:dev', r2 = n => Math.round(n * 100) / 100, copy = x => JSON.parse(JSON.stringify(x));
// Calls that also work without internet. Everything else waits for the connection.
const CAN = new Set(['staff_state', 'till_beat', 'get_menu', 'staff_take', 'staff_order', 'staff_item', 'staff_edit', 'staff_bill', 'staff_bill_print', 'staff_bills', 'staff_kot', 'staff_kot_failed', 'staff_close', 'staff_paid', 'staff_request_done']);

// ---------- storage on the tablet ----------
let db = null;
const open = () => new Promise((ok, no) => { const q = indexedDB.open('teamax-till', 1); q.onupgradeneeded = () => { q.result.createObjectStore('kv'); q.result.createObjectStore('ops', { keyPath: 'n' }); q.result.createObjectStore('sent', { keyPath: 'n' }); }; q.onsuccess = () => { q.result.onversionchange = () => q.result.close(); q.result.onclose = () => { db = null; }; ok(q.result); }; q.onerror = () => no(q.error); q.onblocked = () => no(new Error('blocked')); });
// fn gets a function that opens a store. Resolves only when the whole change is on disk.
async function put(names, fn) { if (!db) db = await open(); return new Promise((ok, no) => { let t; try { t = db.transaction(names, 'readwrite', { durability: 'strict' }); } catch (e) { db = null; return no(e); } t.oncomplete = () => ok(); t.onerror = () => no(t.error); t.onabort = () => no(t.error || new Error('storage')); fn(n => t.objectStore(n)); }); }
async function all(name) { if (!db) db = await open(); return new Promise((ok, no) => { const q = db.transaction(name).objectStore(name).getAll(); q.onsuccess = () => ok(q.result); q.onerror = () => no(q.error); }); }
async function kv(k) { if (!db) db = await open(); return new Promise((ok, no) => { const q = db.transaction('kv').objectStore('kv').get(k); q.onsuccess = () => ok(q.result); q.onerror = () => no(q.error); }); }

const pad = (a, b) => { const o = {}; a.concat(b).forEach(x => o[x.m] = r2((o[x.m] || 0) + +x.a)); return ['cash', 'upi', 'card'].filter(m => o[m] > 0).map(m => ({ m, a: o[m] })); };
const clip = (p, t) => { const out = []; let c = 0; p.forEach(x => { const a = Math.min(+x.a, r2(t - c)); c += +x.a; if (a > 0) out.push({ m: x.m, a }); }); return out; };
const total = (sub, d, tax) => Math.max(0, Math.round((sub - d) * (1 + tax / 100)));

// ---------- the rules, worked out on the tablet ----------
// Plays the actions that the saved copy does not know yet onto it. The result has the same shape as the database's own answer.
export function project(snap, ops, now) {
  const S = copy(snap), B = (S.till && S.till.bl) || {}, closed = []; S.now = new Date(now).toISOString(); S.pickups = S.pickups || [];
  const visit = id => { const t = S.tables.concat(S.pickups).find(x => x.s && x.s.id === id); return t || null; };
  const calc = id => { const t = visit(id); if (!t) return; const b = t.s.bill; b.sub = r2((B[id] ? B[id].lines : []).reduce((a, l) => a + l.p * l.q, 0)); b.discount = +b.discount; b.total = total(b.sub, b.discount, +b.tax_pct); b.tax = r2((b.sub - b.discount) * b.tax_pct / 100); b.due = Math.max(0, r2(b.total - b.paid)); };
  const ord = r => r.id ? S.orders.find(o => o.id === r.id) : S.orders.find(o => o.req === r.req), lid = l => l.id ? l.id : (S.orders.find(o => o.req === l.req) || { items: [] }).items.map(x => x.id)[l.i];
  const drop = o => { const b = B[o.session]; if (b) b.lines = b.lines.filter(l => l.oid !== o.id); calc(o.session); };
  const gone = (o, why, at) => { o.status = 'cancelled'; o.reason = why; o.cancelled = at; drop(o); };
  ops.forEach(x => {
    if (x.k === 'take') {
      const t0 = S.tables.find(t => t.id === x.table); let t = visit(x.sid); if (!t) { const s = { id: x.sid, code: '', at: x.at, guests: 0, cust: null, cart: 0, bill: { sub: 0, discount: 0, tax_pct: x.tax || 0, tax: 0, total: 0, paid: 0, got: [], due: 0 } }; if (x.pick) { t = { id: x.table, label: x.label, area: '', kind: 'pickup', s }; S.pickups.push(t); } else if (t0) { t0.s = s; t = t0; } else return; }
      const b = B[x.sid] = B[x.sid] || { no: null, prints: 0, lines: [] }, oid = -x.n, items = x.lines.map((l, i) => ({ id: -(x.n * 1000 + i), item: l.i, name: l.n, v: l.v, a: l.a, note: l.t, p: l.p, q: l.q, s: 'open', who: x.by + ' (staff)' }));
      S.orders.push({ id: oid, req: x.req, n: x.num, table: t.label, session: x.sid, status: 'accepted', kot: 1, late: false, note: x.note, sub: r2(x.lines.reduce((a, l) => a + l.p * l.q, 0)), by: x.by + ' (staff)', at: x.at, accepted: x.at, staff: x.by, pick: !!x.pick, cust: t.s.cust, items });
      items.forEach(i => b.lines.push({ id: i.id, oid, o: x.num, n: i.name, v: i.v, a: i.a, t: i.note, i: i.item, p: i.p, q: i.q })); calc(x.sid);
    } else if (x.k === 'order') {
      const o = ord(x.o); if (!o || o.status === 'cancelled') return; if (x.s === 'cancelled') return gone(o, x.r || 'Cancelled by cafe', x.at); o.status = x.s; o.staff = x.by; o[x.s] = x.at; if (x.s === 'served') o.items.forEach(i => { if (i.s === 'open') i.s = 'done'; });
    } else if (x.k === 'item') {
      const o = ord(x.o), i = o && o.items.find(y => y.id === lid(x.l)); if (!i) return; const was = i.s; i.s = x.s; const b = B[o.session]; if (x.s === 'cancelled' && b) b.lines = b.lines.filter(l => l.id !== i.id); else if (was === 'cancelled' && b) b.lines.push({ id: i.id, oid: o.id, o: o.n, n: i.name, v: i.v, a: i.a, t: i.note, i: i.item, p: +i.p, q: i.q }); calc(o.session); if (o.items.every(y => y.s === 'cancelled')) gone(o, 'Items not available', x.at);
    } else if (x.k === 'edit') {
      const b = B[x.sid]; if (!b) return; x.lines.forEach(e => { const id = lid(e.l), l = b.lines.find(y => y.id === id); if (!l) return; const o = S.orders.find(y => y.id === l.oid), i = o && o.items.find(y => y.id === id); if (e.q) { l.q = e.q; if (i) i.q = e.q; } else { b.lines = b.lines.filter(y => y.id !== id); if (i) i.s = 'cancelled'; if (o && o.items.every(y => y.s === 'cancelled')) gone(o, 'Taken off the bill', x.at); } }); calc(x.sid); const t = visit(x.sid); if (t) { const k = t.s.bill, adm = x.adm || S.disc_max === ''; k.discount = Math.min(k.discount, k.sub, adm ? k.sub : Math.round(k.sub * Math.max(+S.disc_max, +k.ok || 0) / 100)); if (adm && k.discount && k.sub) k.ok = Math.min(100, k.discount * 100 / k.sub); calc(x.sid); }
    } else if (x.k === 'disc') { const t = visit(x.sid); if (t) { const k = t.s.bill; k.discount = x.d; if (x.adm && x.d && k.sub) k.ok = Math.min(100, x.d * 100 / k.sub); calc(x.sid); }
    } else if (x.k === 'bprint') { const b = B[x.sid], c = closed.find(y => y.id === x.sid); if (c) c.prints++; else if (b) { b.no = b.no || x.no; b.prints++; }
    } else if (x.k === 'req') { const r = S.reqs.find(y => y.id === x.id), t = r && visit(r.session); S.reqs = S.reqs.filter(y => y.id !== x.id); if (t && r.type === 'paid' && x.ok) { const b = t.s.bill; b.paid = r2(+b.paid + +r.amount); b.got = pad(b.got || [], [{ m: r.pm, a: +r.amount }]); calc(r.session); }
    } else if (x.k === 'close') { const t = visit(x.sid); S.orders.forEach(o => { if (o.session === x.sid && ['new', 'accepted', 'ready'].includes(o.status)) o.status = 'served'; }); S.reqs = S.reqs.filter(y => y.session !== x.sid); if (t) { if (S.pickups.includes(t)) S.pickups.splice(S.pickups.indexOf(t), 1); else t.s = null; } delete B[x.sid]; if (x.bill.bill.sub > 0) closed.push(copy(x.bill)); }
  });
  S.pickups = S.pickups.filter(t => S.orders.some(o => o.session === t.s.id && o.status !== 'cancelled') || (B[t.s.id] && B[t.s.id].lines.length)); // a pickup with everything cancelled is over
  return { S, B, closed };
}

export function till(ctx) {
  let dev = store.get(DEV), on = !!store.get(FLAG), mode = 'on', snap = null, menu = null, ops = [], next = 1, cnt = {}, skew = 0, lastOk = 0, fails = 0, since = null, syncing = false, noAuth = false, dup = false, ready = null, chain = Promise.resolve(), booted = null, sum = { orders: 0, bills: 0 }, saved = 0, savedV = null;
  if (!dev) { dev = uid(); store.set(DEV, dev); }
  const me = () => ctx.me(), adm = () => me().role === 'admin' ? { adm: true } : {}, todo = () => ops.filter(x => !x.done), off = () => on && !dup && mode !== 'on', now = () => Date.now() + skew;
  const view = () => project(snap, ops, now());
  const state = () => { const v = view(); return { ...v.S, me: me().name, role: me().role, off: true }; };

  // ---------- starting ----------
  // Only one page on this tablet may be the till, or two copies would each keep half of the orders.
  const lock = () => new Promise(ok => { if (!navigator.locks) return ok(true); navigator.locks.request('teamax-till', { ifAvailable: true }, l => { if (!l) { ok(false); return; } ok(true); return new Promise(() => {}); }).catch(() => ok(true)); });
  const load = async () => {
    const a = await all('ops'); ops = a.sort((x, y) => x.n - y.n); snap = await kv('snap') || null; menu = await kv('menu') || null; cnt = await kv('cnt') || {}; skew = await kv('skew') || 0; sum = await kv('sum') || { orders: 0, bills: 0 }; saved = await kv('saved') || 0;
    const s = await all('sent'); next = Math.max(cnt.n || 0, ...ops.map(x => x.n), ...s.map(x => x.n), 0) + 1; if (s.length > 1500) put(['sent'], t => s.slice(0, s.length - 1000).forEach(x => t('sent').delete(x.n))).catch(() => {});
  };
  function boot() {
    if (!on) return Promise.resolve(); return booted = booted || (async () => {
      if (!await lock()) { dup = true; return; }
      try { await load(); } catch (e) { fault('Till storage did not open: ' + (e && e.message)); toast("This tablet's storage did not open. Close Chrome and open it again.", true); on = false; return; }
      shell(); if (snap && (todo().length || navigator.onLine === false)) go(true); else if (todo().length) go(true); getMenu();
    })();
  }
  // Keeps the page itself on the tablet. Answers true when everything it needs is there.
  async function shell() {
    try { const g = await navigator.serviceWorker.register('/sw.js'); g.update && g.update().catch(() => {}); const w = (await navigator.serviceWorker.ready).active, c = new MessageChannel(), pics = menu ? [...new Set(menu.cats.map(x => x.img).filter(x => x && !/^https?:/.test(x)).map(x => '/' + x.replace(/^\//, '')))] : []; ready = await new Promise(ok => { const t = setTimeout(() => ok(ready || false), 30000); c.port1.onmessage = e => { clearTimeout(t); ok(!!(e.data && e.data.ok)); }; w.postMessage({ do: 'keep', pics }, [c.port2]); }); } catch (e) { ready = ready || false; } ctx.changed(); return ready;
  }
  async function getMenu() { if (!on || dup) return; const r = await rpc('get_menu', {}, 1); if (r && r.items) { const first = !menu; menu = r; put(['kv'], t => t('kv').put(r, 'menu')).catch(() => {}); if (first) shell(); } }
  // A fresh answer from the database replaces the saved copy. Actions it already contains are cleared in the same step.
  function keep(r, clear) {
    if (!r || !r.orders || !r.till || !r.till.me) return Promise.resolve(); snap = r; skew = new Date(r.now) - Date.now(); saved = Date.now(); cnt = { n: next, bn: Math.max(cnt.bn || 0, r.till.bn), day: r.till.day, on: Math.max(cnt.day === r.till.day ? cnt.on || 0 : 0, r.till.on) };
    if (savedV !== r.v) { savedV = r.v; if (menu && menu.v !== r.v || !menu) getMenu(); }
    return put(['kv', 'ops'], t => { const k = t('kv'); k.put(r, 'snap'); k.put(cnt, 'cnt'); k.put(skew, 'skew'); k.put(saved, 'saved'); if (clear) { clear.forEach(n => t('ops').delete(n)); k.put({ orders: 0, bills: 0 }, 'sum'); } }).catch(e => fault('Till copy was not saved: ' + (e && e.message)));
  }

  // A discount or a bill number given just now has to be in the saved copy too, in case the connection drops the next second.
  function patch(r) { const t = snap.tables.concat(snap.pickups || []).find(x => x.s && x.s.id === r.id); if (!t) return; t.s.bill = r.bill; const b = snap.till.bl[r.id]; if (b) { b.no = r.no; b.prints = r.prints; } put(['kv'], k => k('kv').put(snap, 'snap')).catch(() => {}); }

  // ---------- losing and finding the connection ----------
  function go(quiet) { if (mode !== 'on' || !snap && !todo().length) return; mode = 'off'; since = since || Date.now(); ctx.changed(); if (!quiet) toast('No internet. This tablet carries on by itself.'); ctx.fresh(); }
  async function pull() {
    if (!on || dup) return rpc('staff_state', { p_tok: me().token }); await boot(); if (!on || dup) return rpc('staff_state', { p_tok: me().token });
    if (mode !== 'on') { back(); return snap ? state() : { error: 'net' }; }
    const r = document.hidden ? await rpc('staff_state', { p_tok: me().token }, 0, 7000) : await rpc('till_beat', { p_tok: me().token, p_dev: dev }, 0, 7000); if (mode !== 'on') return state(); // behind another app it has said goodbye, and says hello again when it is back in front
    if (r.error === 'not_till') { on = false; store.set(FLAG, null); toast('Another device is the counter till now.', true); ctx.changed(); return rpc('staff_state', { p_tok: me().token }); }
    if (r.error === 'net') { fails++; if (snap && (fails > 1 || navigator.onLine === false || Date.now() - lastOk > 12000)) { go(); return state(); } return r; }
    if (r.orders) { fails = 0; lastOk = Date.now(); keep(r); } return r;
  }
  // Sends everything in order, a few at a time, then takes the database's own picture of the cafe. Only then does the tablet stop working by itself.
  async function back() {
    if (syncing || mode === 'on' || noAuth) return; syncing = true;
    try {
      for (;;) {
        const all = todo(), b = all.slice(0, 8);
        if (b.length) {
          const r = await rpc('till_sync', { p_tok: me().token, p_dev: dev, p_ops: b.map(x => { const y = { ...x }; delete y.n; delete y.bill; if (x.k === 'take') { y.n = x.num; delete y.num; const c = all.find(z => z.k === 'close' && z.sid === x.sid); if (c) y.done = c.at; } return y; }) }, 0, 15000);
          if (r.error === 'auth') { noAuth = true; ctx.changed(); return; } if (r.error === 'not_till') { const k = await rpc('staff_till', { p_tok: me().token, p_dev: dev, p_on: true, p_force: true }); if (k.error) return; continue; }
          if (r.error) { if (r.error !== 'net') fault('Till could not send: ' + r.error); return; }
          if (mode !== 'sync') { mode = 'sync'; ctx.changed(); }
          const d = new Set(r.done || []), hit = b.filter(x => d.has(x.key)); if (!hit.length) return; hit.forEach(x => { x.done = 1; if (x.k === 'take') sum.orders++; if (x.k === 'close') sum.bills++; });
          await put(['ops', 'sent', 'kv'], t => { hit.forEach(x => { t('ops').put(x); t('sent').put(x); }); t('kv').put(sum, 'sum'); }).catch(() => {}); ctx.changed(); continue;
        }
        const s = { ...sum }, r = await rpc('till_beat', { p_tok: me().token, p_dev: dev, ...(s.orders + s.bills ? { p_sum: s } : {}) }, 0, 10000); if (r.error === 'auth') { noAuth = true; ctx.changed(); return; }
        if (r.error === 'not_till') { on = false; store.set(FLAG, null); mode = 'on'; since = null; const d = ops.map(x => x.n); ops = []; put(['ops'], t => d.forEach(n => t('ops').delete(n))).catch(() => {}); toast('Everything is sent. Another device is the counter till now.'); ctx.fresh(); return; }
        if (!r.orders) return; if (r.till && r.till.me === false) return;
        await chain; if (todo().length) continue; // something was done here while the answer was on its way
        const d = ops.filter(x => x.done).map(x => x.n); ops = []; sum = { orders: 0, bills: 0 }; mode = 'on'; fails = 0; lastOk = Date.now(); since = null; keep(r, d); ctx.fresh(r);
        toast(s.orders + s.bills ? `Internet is back. ${[s.orders ? `${s.orders} order${s.orders > 1 ? 's' : ''}` : '', s.bills ? `${s.bills} bill${s.bills > 1 ? 's' : ''}` : ''].filter(Boolean).join(' and ')} sent.` : 'Internet is back.'); return;
      }
    } catch (e) { fault('Till sync stopped: ' + (e && e.message), e && e.stack); } finally { syncing = false; }
  }
  const soon = () => { if (off()) back(); }; addEventListener('online', () => setTimeout(soon, 800)); addEventListener('offline', () => { if (on && !dup && mode === 'on' && snap) setTimeout(() => { if (navigator.onLine === false) go(); }, 1500); });
  setInterval(soon, 5000);
  // Closing or leaving the page on purpose is not a lost connection. It is said at once, so guests are not stopped for it.
  const away = () => { if (on && !dup && mode === 'on' && me()) ctx.bye('till_away', { p_tok: me().token, p_dev: dev }); }; addEventListener('pagehide', away); document.addEventListener('visibilitychange', () => { if (document.hidden) away(); });

  // ---------- one door for every call ----------
  async function R(fn, a = {}, retry = 0) {
    if (!on || dup) return rpc(fn, a, retry); await boot(); if (!on || dup) return rpc(fn, a, retry);
    if (mode !== 'on') return local(fn, a);
    const r = await rpc(fn, a, CAN.has(fn) ? 0 : retry, CAN.has(fn) ? 8000 : 15000);
    if (r && r.error === 'net' && snap && CAN.has(fn)) { go(); return local(fn, a); }
    if (mode === 'on') { if (fn === 'get_menu' && r.items) { menu = r; put(['kv'], t => t('kv').put(r, 'menu')).catch(() => {}); } else if (r.orders) keep(r); else if (r.state) keep(r.state); else if (r.bill && r.open && snap) patch(r); } return r;
  }
  const local = (fn, a) => { const p = chain.then(() => act(fn, a)).catch(e => { if (e !== 'disk') fault(`Till ${fn}: ${e && e.message}`, e && e.stack); return { error: e === 'disk' ? 'disk' : 'local' }; }); chain = p.then(() => {}); return p; };
  // Written to storage first. If that fails, nothing has happened and the screen says so.
  async function add(x, kv) {
    const last = ops.length ? new Date(ops[ops.length - 1].at).getTime() : 0, o = { ...x, n: next, key: uid(), at: new Date(Math.max(now(), last)).toISOString(), by: me().name }, c = { ...cnt, ...(kv || {}), n: next + 1 };
    try { await put(['ops', 'kv'], t => { t('ops').put(o); t('kv').put(c, 'cnt'); }); } catch (e) { fault('Till could not save: ' + (e && e.message)); throw 'disk'; }
    next++; cnt = c; ops.push(o); ctx.changed(); return o;
  }
  const refO = (v, id) => { const o = v.S.orders.find(x => x.id === id); return o && o.req ? { req: o.req } : id > 0 ? { id } : null; };
  const refL = (v, l) => { if (l.id > 0) return { id: l.id }; const o = v.S.orders.find(x => x.id === l.oid); return { req: o.req, i: o.items.findIndex(y => y.id === l.id) }; };
  const price = (i, v, a) => { const b = i.ch && i.v ? v.split(', ')[0] : v; let p = +i.p; if (i.v) { const y = i.v.find(x => x.n === b); if (!y) return null; p = +y.p; } const c = menu.cats.find(x => x.id === i.c), xs = i.na ? [] : i.a || (c && c.a) || []; for (const n of a) { const y = xs.find(x => x.n === n); if (!y) return null; p += +y.p; } return r2(p); };
  const day = () => new Date(now() + 5.5 * 3600e3 - 4 * 3600e3).toISOString().slice(0, 10);
  const findV = (v, id) => v.S.tables.concat(v.S.pickups).find(t => t.s && t.s.id === id);
  function bill(v, id) {
    const c = v.closed.find(x => x.id === id); if (c) return { ...c, me: me().name, role: me().role }; const t = findV(v, id); if (!t) return { error: 'gone' }; const s = t.s, b = v.B[id] || { no: null, prints: 0, lines: [] }, g = [];
    b.lines.forEach(l => { const k = [l.n, l.v, l.a.join('|'), l.p].join('~'), y = g.find(z => z.k === k); if (y) y.q += l.q; else g.push({ k, n: l.n, v: l.v, a: l.a, p: l.p, q: l.q }); });
    return { id, no: b.no, open: true, label: t.label, solo: t.kind === 'pickup', at: new Date(now()).toISOString(), by: me().name, cust: s.cust ? s.cust.n : null, method: null, pays: [], prints: b.prints, note: null, role: me().role, me: me().name, ask: null, settle: false, restore: false, bill: s.bill, cafe: snap.till.cafe, nos: [...new Set(b.lines.map(l => l.o))], pending: v.S.orders.some(o => o.session === id && ['new', 'accepted', 'ready'].includes(o.status)), items: g.map(({ k, ...x }) => x), lines: b.lines.map(l => ({ id: l.id, o: l.o, n: l.n, v: l.v, a: l.a, p: l.p, q: l.q })), can: false, back: false, changes: [], off: true };
  }
  const row = c => ({ id: c.id, no: c.no, label: c.label, at: c.at, total: c.bill.total, pays: c.pays, method: c.method, by: c.by, fixes: 0, discount: c.bill.discount, prints: c.prints, note: c.note, cust: c.cust, fixed: false, ask: null, late: false });
  async function act(fn, a) {
    if (fn === 'get_menu') return menu || { error: 'net' }; if (!CAN.has(fn)) return { error: 'offline' }; if (!snap) return { error: 'net' };
    const v = view(), S = v.S, t = a.p_session ? findV(v, a.p_session) : null;
    if (fn === 'staff_state' || fn === 'till_beat') return state();
    if (fn === 'staff_take') {
      const o0 = S.orders.find(o => o.req === a.p_req); if (o0) return { ok: true, dup: true, order: o0.id, n: o0.n, label: o0.table, state: state() };
      if (!menu) return { error: 'net' }; if (!a.p_lines || !a.p_lines.length) return { error: 'empty' }; if (a.p_session && !t) return { error: 'table_changed' };
      const bad = [], lines = a.p_lines.map(l => { const i = menu.items.find(x => x.id === l.i), p = i && !i.off ? price(i, l.v, l.a) : null; if (p == null) { bad.push(i ? i.n : 'An item'); return null; } return { i: l.i, n: i.n, v: l.v, a: [...l.a].sort(), t: l.n, q: l.q, p }; }); if (bad.length) return { error: 'sold_out', items: [...new Set(bad)] };
      const t0 = t || S.tables.find(x => String(x.id) === String(a.p_table)); if (!t0) return { error: 'gone' }; const pick = t0.kind === 'pickup', d = day(), num = cnt.day === d ? Math.max(701, cnt.on || 701) : 701, sid = t ? t.s.id : !pick && t0.s ? t0.s.id : uid(), fresh = !t && !(t0.s && !pick);
      const x = await add({ k: 'take', sid, table: t0.id, req: a.p_req, num, lines, note: (a.p_note || '').slice(0, 300), pick: pick || undefined, label: fresh && pick ? `${t0.label} ${num}` : t0.label, tax: +(menu.cafe.tax_pct || 0) }, { day: d, on: num + 1 });
      return { ok: true, dup: false, order: -x.n, n: num, label: x.label, state: state(), off: true };
    }
    if (fn === 'staff_order') { const o = S.orders.find(x => x.id === a.p_order), s = a.p_status, u = a.p_reason === 'undo'; if (!o) return { error: 'gone' }; if (o.status === s || (s === 'accepted' && ['ready', 'served'].includes(o.status)) || (s === 'ready' && o.status === 'served' && !u)) return state(); if (o.status === 'cancelled' || (s === 'cancelled' && o.status === 'served') || !findV(v, o.session)) return { error: 'too_late' }; await add({ k: 'order', o: refO(v, o.id), s, ...(u ? { u: true } : {}), ...(s === 'cancelled' ? { r: a.p_reason } : {}) }); return state(); }
    if (fn === 'staff_item') { const o = S.orders.find(x => x.items.some(i => i.id === a.p_line)), i = o && o.items.find(x => x.id === a.p_line); if (!o || o.status === 'cancelled' || !findV(v, o.session)) return { error: 'too_late' }; if (i.s === a.p_status) return state(); await add({ k: 'item', o: refO(v, o.id), l: refL(v, { id: i.id, oid: o.id }), s: a.p_status }); return state(); }
    if (fn === 'staff_edit') { if (!t) return { error: 'gone' }; const ls = v.B[t.s.id].lines, e = a.p_lines.map(x => ({ x, l: ls.find(y => y.id === x.id) })); if (e.some(y => !y.l)) return { error: 'gone' }; if (e.some(y => !(y.x.q >= 0 && y.x.q <= 50))) return { error: 'bad' }; await add({ k: 'edit', sid: t.s.id, lines: e.map(y => ({ l: refL(v, y.l), q: y.x.q })), ...adm() }); return state(); }
    if (fn === 'staff_request_done' || fn === 'staff_paid') { if (S.reqs.some(r => r.id === a.p_id)) await add({ k: 'req', id: a.p_id, ok: !!a.p_ok }); return state(); }
    if (fn === 'staff_kot' || fn === 'staff_kot_failed') return { ok: true };
    const over = d => me().role !== 'admin' && d > 0 && S.disc_max !== '' && d > r2(t.s.bill.sub * Math.max(+S.disc_max, +t.s.bill.ok || 0) / 100) + .5;
    if (fn === 'staff_bill') { if (t && a.p_discount != null && (+a.p_discount !== +t.s.bill.discount || over(+a.p_discount))) { const d = +a.p_discount; if (!(d >= 0 && d <= t.s.bill.sub)) return { error: 'bad_discount' }; if (over(d)) return { error: 'disc_max' }; await add({ k: 'disc', sid: t.s.id, d, ...adm() }); return bill(view(), a.p_session); } return bill(v, a.p_session); }
    if (fn === 'staff_bill_print') { const b = bill(v, a.p_session); if (b.error || !(b.bill.sub > 0)) return { error: 'gone' }; const no = b.no || Math.max(100101, cnt.bn || 0); await add({ k: 'bprint', sid: b.id, no }, b.no ? null : { bn: no + 1 }); return bill(view(), a.p_session); }
    if (fn === 'staff_bills') { const c = v.closed.map(row).reverse(); return { role: me().role, bills: c, dues: c.filter(x => x.method === 'unpaid'), asks: [], off: true }; }
    if (fn === 'staff_close') {
      if (!t) return { error: 'gone' }; const s = t.s, b0 = s.bill, d = +(a.p_discount || 0), why = a.p_why; let m = a.p_method; if (S.orders.some(o => o.session === s.id && ['new', 'accepted', 'ready'].includes(o.status))) return { error: 'pending' };
      if (m === 'empty' && b0.sub > 0) return { error: 'has_bill' }; if (!(d >= 0 && d <= b0.sub)) return { error: 'bad_discount' }; if (over(d)) return { error: 'disc_max' }; if (why && (why.reason || '').trim().length < 3) return { error: 'no_reason' };
      const tot = total(b0.sub, d, +b0.tax_pct), got = clip(pad(b0.got || [], []), tot), self = r2(got.reduce((x, p) => x + p.a, 0)); if (m === 'unpaid' && tot <= self) m = 'cash'; if (m === 'split' && (!a.p_pays || r2(a.p_pays.reduce((x, p) => x + +p.a, 0)) !== r2(tot - self) || a.p_pays.some(p => !(p.a > 0)))) return { error: 'bad_split' };
      const pays = pad(got, m === 'split' ? a.p_pays : ['cash', 'upi', 'card'].includes(m) && tot > self ? [{ m, a: r2(tot - self) }] : []), b = bill(v, s.id), no = b0.sub > 0 ? b.no || Math.max(100101, cnt.bn || 0) : null, ls = (v.B[s.id] || { lines: [] }).lines;
      const method = m === 'unpaid' || m === 'empty' ? m : pays.length > 1 ? 'split' : pays.length ? pays[0].m : m === 'split' ? 'cash' : m, done = { ...b, no, open: false, at: new Date(now()).toISOString(), by: me().name, method, pays, note: m === 'unpaid' ? why && why.reason || null : null, pending: false, bill: { ...b0, discount: d, total: tot, tax: r2((b0.sub - d) * b0.tax_pct / 100), due: 0 } };
      const ids = new Map(); S.orders.filter(o => o.session === s.id).forEach(o => ids.set(o.id, refO(v, o.id))); ls.forEach(l => ids.has(l.oid) || ids.set(l.oid, { id: l.oid }));
      await add({ k: 'close', sid: s.id, table: t.id, m, d, tax: +b0.tax_pct, sub: b0.sub, tot, pays, no, ...(why ? { why } : {}), orders: [...ids.values()], lines: ls.map(l => ({ l: refL(v, l), i: l.i, n: l.n, v: l.v, a: l.a, t: l.t || '', p: +l.p, q: l.q })), bill: done }, no && !b.no ? { bn: no + 1 } : null);
      return { ...state(), asked: !!(why && why.kind) && me().role !== 'admin' };
    }
    return { error: 'offline' };
  }

  // ---------- what the staff see ----------
  const W = { take: x => `Order ${x.num}, ${x.label}: ${x.lines.map(l => `${l.q} ${l.n}`).join(', ')}`, close: x => !x.no ? `${x.bill.label} cleared, nothing to pay` : `Bill ${bno(x.no)}, ${x.bill.label}: ${inr(x.tot)}, ${x.m === 'unpaid' ? 'not paid' : x.pays.length > 1 ? x.pays.map(p => `${inr(p.a)} ${p.m === 'upi' ? 'UPI' : p.m}`).join(' and ') : x.pays.length ? (x.pays[0].m === 'upi' ? 'UPI' : x.pays[0].m) : 'nothing to pay'}` };
  const strip = () => { if (dup) return '<div class="strip bad">TeaMax is already open in another tab on this tablet. Use that one, and close this.</div>'; if (!off()) return ''; const n = todo().length; if (noAuth) return `<button class="strip bad" data-a="tillin"><span><b>Sign in again to send ${n} saved ${n === 1 ? 'action' : 'actions'}</b><br>Nothing is lost. Orders and bills still work.</span><u>Sign in</u></button>`;
    return mode === 'sync' ? `<div class="strip sync"><span><b>Internet is back.</b> Sending what you did, ${n} to go.</span></div>` : `<button class="strip off" data-a="tillsee"><span><b>Working without internet</b> since ${clock(since)}. ${n ? `${n} saved, to send later.` : 'Orders and bills work as usual.'}</span><u>Details</u></button>`; };
  const see = () => { const l = todo().filter(x => W[x.k]), n = todo().length; sheet(`<h2 class="sheet-h">Working without internet</h2><div class="stack"><p>Take orders, print slips and bills, and close tables as usual. Everything is saved on this tablet and sent by itself when the internet is back.</p><p><b>Use only this tablet</b> for orders and payments until then. Guests are asked to order with you.</p><p><b>UPI:</b> the QR still works if the guest's phone has its own internet. Wait for your payment speaker.</p><p class="muted">These wait for the internet: moving a table, correcting a closed bill, turning items off, and names for the bill.</p>${l.length ? `<h3>Saved here, not sent yet</h3><div>${l.slice(-60).reverse().map(x => `<div class="ln"><span>${esc(W[x.k](x))}</span><span>${clock(x.at)}</span></div>`).join('')}</div>` : ''}<p class="muted">${n} ${n === 1 ? 'action' : 'actions'} to send. Don't clear Chrome's data or uninstall Chrome before they are sent.</p><button class="btn wide" data-a="tilltry">Try the internet now</button></div>`, { cls: 'toff' }); };
  const can = () => 'indexedDB' in window && 'serviceWorker' in navigator && !!(window.crypto && crypto.getRandomValues);
  const card = S => { const t = S && S.till; return `<div class="tlc" id="tcard"><p><b>Counter till, works without internet</b><br>${on && !dup ? (ready && menu && snap ? `This tablet is ready. If the internet drops, it carries on by itself and sends everything later.</p><p class="okt">Last saved ${clock(saved || Date.now())}` : ready === false ? 'This tablet is not ready yet. Keep the internet on and tap Check again.' : 'Getting this tablet ready. Keep the internet on.') : t ? `${esc(t.name)}'s device is the counter till. Only one device can be it.` : can() ? 'Turn this on for the one tablet that stays at the counter. It then keeps taking orders and making bills when the internet drops.' : "This browser can't do it. Use Chrome on the tablet."}</p>${!can() || off() ? '' : on && !dup ? `<div class="prb">${ready && menu && snap ? '' : '<button class="btn sm" data-a="tillchk">Check again</button>'}<button class="link" data-a="tilloff">Turn off</button></div>` : `<div class="prb"><button class="btn sm ${t ? 'line' : ''}" data-a="tillon" ${t ? 'data-f="1"' : ''}>${t ? 'Use this device instead' : 'Make this the counter till'}</button></div>`}</div>`; };
  // On the other waiters' phones while the tablet can't be heard.
  const others = S => { const t = S && S.till; if (!t || t.me || !t.silent || off()) return ''; return `<div class="strip bad"><span><b>The counter tablet has had no internet since ${clock(t.seen)}.</b> It may be taking orders itself, so use the tablet for orders and payments.${t.free ? '' : ' Guests are asked to order with you.'}</span>${t.free ? '' : '<button class="btn sm line" data-a="tillfree">The tablet is switched off</button>'}</div>`; };
  async function turnOn(force) {
    try { await open().then(d => { db = d; }); } catch (e) { return toast("This browser can't store orders. Don't use a private window.", true); } try { navigator.storage && navigator.storage.persist && await navigator.storage.persist(); } catch (e) {}
    const r = await rpc('staff_till', { p_tok: me().token, p_dev: dev, p_on: true, p_force: !!force }); if (r.error) return r.error === 'other_till' ? toast(`${r.name}'s device is already the counter till.`, true) : toast(ctx.msg(r), true);
    store.set(FLAG, 1); on = true; dup = false; booted = null; mode = 'on'; await boot(); await getMenu(); const b = await pull(); if (b.orders) ctx.fresh(b); await shell(); toast(ready ? 'This is the counter till now' : 'Turned on. Keep the internet on until it says ready.', !ready);
  }
  return { R, pull, boot, strip, card, others, off, on: () => on && !dup, unsent: () => on ? todo().length : 0, signed: () => { noAuth = false; if (off()) back(); }, menuNew: getMenu, acts: {
    tillsee: see, tilltry: async (d, b) => { b.disabled = true; b.textContent = 'Trying'; await back(); if (off()) { b.disabled = false; b.textContent = 'Try the internet now'; toast(noAuth ? 'Sign in again first' : 'Still no internet', true); } else closeSheet(); }, tillin: () => ctx.signIn(),
    tillon: async (d, b) => { if (d.f && !b._s) { b._s = 1; b.textContent = 'Tap again to use this device'; return; } b.disabled = true; await turnOn(!!d.f); b.disabled = false; ctx.changed(); }, tillchk: async (d, b) => { b.disabled = true; await getMenu(); await shell(); b.disabled = false; toast(ready ? 'This tablet is ready' : 'Not ready yet. Check the internet and try again.', !ready); },
    tilloff: async (d, b) => { if (!b._s) { b._s = 1; b.textContent = 'Tap again to turn off'; return; } if (todo().length) return toast('Wait until everything is sent.', true); const r = await rpc('staff_till', { p_tok: me().token, p_dev: dev, p_on: false }); if (r.error) return toast(ctx.msg(r), true); store.set(FLAG, null); on = false; toast('Turned off'); ctx.fresh(); },
    tillfree: async (d, b) => { if (!b._s) { b._s = 1; b.textContent = 'Tap again if it is really off'; return; } const r = await rpc('staff_till_free', { p_tok: me().token }, 1); if (r.orders) ctx.fresh(r); },
    join: async (d, b) => { b.disabled = true; const r = await rpc('staff_join', { p_tok: me().token, p_session: d.id }); b.disabled = false; if (r.error) return toast(r.error === 'net' || off() ? 'This needs the internet.' : ctx.msg(r), true); closeSheet(); if (on && !dup) keep(r); ctx.fresh(r); toast('Put together'); },
  } };
}
