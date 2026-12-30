import { $, $$, esc, inr, store, sleep, rpc, live, toast, clock, ago, ic, dot, sheet, closeSheet, sheetCls, LABEL, actions, extras } from './common.js';
import { login, msg } from './login.js';
let me = store.get('tm:staff'), S = null, tab = 'orders', menu = null, find = '', offline = 0, skew = 0, snooze = new Map(), ringing = false, ac = null, busy = false, logo = $('.logo').outerHTML, lastUp = 0, ver = 0;
const now = () => Date.now() + skew;
const call = async (fn, a = {}) => { ver++; const r = await rpc(fn, { p_tok: me.token, ...a }, 1); ver++; if (r.error === 'auth') { out(); return null; } if (r.error) { toast(msg(r), true); load(); return null; } if (r.orders) apply(r); return r; };
const out = () => { store.set('tm:staff', null); me = null; S = null; $('#alert').hidden = true; closeSheet(); login(false, start); };

// ---------- sound: a loud two-note chime that repeats until someone responds ----------
function unlock() { try { ac = ac || new (window.AudioContext || window.webkitAudioContext)(); if (ac.state !== 'running') ac.resume(); } catch (e) {} wake(); }
document.addEventListener('pointerdown', unlock); document.addEventListener('keydown', unlock);
function chime(req) { if (!ac || ac.state !== 'running') return; const t = ac.currentTime; (req ? [[988, 0], [988, .18], [988, .36]] : [[659, 0], [880, .16], [1109, .32], [880, .5]]).forEach(([f, d]) => { const o = ac.createOscillator(), g = ac.createGain(); o.type = 'triangle'; o.frequency.value = f; g.gain.setValueAtTime(.0001, t + d); g.gain.exponentialRampToValueAtTime(.9, t + d + .02); g.gain.exponentialRampToValueAtTime(.0001, t + d + .3); o.connect(g); g.connect(ac.destination); o.start(t + d); o.stop(t + d + .32); }); }
let lock; async function wake() { try { if (!lock && navigator.wakeLock) { lock = await navigator.wakeLock.request('screen'); lock.addEventListener('release', () => lock = null); } } catch (e) {} }

// ---------- data ----------
const net = live((t, ev) => { if (t === 'menu' && tab === 'menu' && !busy) loadStock(); load(); });
let lt, inflight = false, again = false;
const load = () => { clearTimeout(lt); lt = setTimeout(pull, 80); };
async function pull() {
  if (!me) return; if (inflight) { again = true; return; } inflight = true; const v = ver, r = await rpc('staff_state', { p_tok: me.token }); inflight = false;
  if (!me) return; if (r.error === 'auth') return out(); if (r.error) { offline++; head(); setTimeout(load, 3000); return; }
  offline = 0; if (v === ver) apply(r); else again = true; if (again) { again = false; load(); }
}
function apply(r) { S = r; skew = new Date(r.now) - Date.now(); draw(); alarm(); }
function start(r) { me = r; frame(); net.set(['staff', 'menu']); net.start0 ? 0 : (net.start0 = 1, net.start()); pull(); }

function frame() {
  $('#app').innerHTML = `<div class="bar"><h1>TeaMax</h1><nav class="tabs"></nav><button class="sq" data-a="out" aria-label="Sign out">${ic('out')}</button></div><div id="strip"></div><div class="wrap" id="v"></div>`;
}
function head() {
  if (!S) { if (offline) $('#strip').innerHTML = '<div class="strip bad">No connection. Trying again.</div>'; return; }
  const n = S.orders.filter(o => o.status === 'new').length + S.reqs.length;
  $('.tabs').innerHTML = [['orders', 'Orders', n], ['tables', 'Tables', 0], ['menu', 'Menu on/off', 0]].map(t => `<button data-a="tab" data-t="${t[0]}" class="${tab === t[0] ? 'on' : ''}">${t[1]}${t[2] ? `<span class="n">${t[2]}</span>` : ''}</button>`).join('') + (S.role === 'admin' ? '<button data-a="admin">Admin</button>' : '');
  $('#strip').innerHTML = (offline > 1 ? '<div class="strip bad">No connection. New orders may be missing. Check the internet.</div>' : '') + `<div class="strip${S.paused ? ' bad' : ''}"><span>Cafe code today <b>${esc(S.pass)}</b></span><span class="muted" style="font-size:14px;${S.paused ? 'color:#fff' : ''}">Give it to guests whose location doesn't work</span><button class="btn sm ${S.paused ? 'line' : ''}" style="margin-left:auto" data-a="pause">${S.paused ? 'Resume orders' : 'Pause new orders'}</button></div>`;
  document.title = n ? `(${n}) TeaMax orders` : 'TeaMax orders';
}
const mins = (o, f = o.at) => { const m = ago(f, now()); return `<span class="t ${m >= 20 ? 'late' : ''}" data-at="${f}">${m} min</span>`; };
const li = i => `<li class="${i.s}"><span class="q">${i.q}×</span><button class="nm" data-a="item" data-id="${i.id}" data-s="${i.s === 'open' ? 'done' : 'open'}">${esc(i.name)}${i.v ? ` (${esc(i.v)})` : ''}${i.a && i.a.length ? `<small class="nt">${extras(i)}</small>` : ''}${i.note ? `<small class="nt">${esc(i.note)}</small>` : ''}<small>${esc(i.who)}</small></button>${i.s === 'open' ? `<button class="tk" data-a="nostock" data-id="${i.id}" aria-label="${esc(i.name)} not available">${ic('x')}</button>` : i.s === 'done' ? `<span class="tk">${ic('check')}</span>` : ''}</li>`;
const NEXT = { new: ['accepted', 'Accept'], accepted: ['ready', 'Ready to serve'], ready: ['served', 'Served'] };
const ticket = o => `<article class="tick ${o.status}"><div class="hd"><div><h3>${esc(o.table)}</h3><span>Order ${o.n}, ${clock(o.at)}</span></div>${['served', 'cancelled'].includes(o.status) ? `<span class="t">${o.status === 'served' ? 'Served' : 'Cancelled'}</span>` : mins(o)}</div><ul>${o.items.map(li).join('')}</ul>${o.note ? `<p class="onote">${esc(o.note)}</p>` : ''}${o.reason ? `<p style="padding:0 14px 12px">${esc(o.reason)}</p>` : ''}${NEXT[o.status] ? `<div class="ft"><button class="btn ${o.status === 'ready' ? 'go' : ''}" data-a="to" data-id="${o.id}" data-s="${NEXT[o.status][0]}">${NEXT[o.status][1]}</button><button class="btn line ib" data-a="print" data-id="${o.id}" aria-label="Print kitchen ticket">${ic('print')}</button><button class="btn bad ib" data-a="reject" data-id="${o.id}" aria-label="Cancel order">${ic('x')}</button></div>` : o.status === 'served' ? `<div class="ft"><button class="btn line sm" data-a="to" data-id="${o.id}" data-s="ready">Not served yet</button></div>` : ''}</article>`;
function draw() {
  if (!$('#v')) return; head(); const v = $('#v'); if (!S) return;
  if (tab === 'orders') {
    const by = s => S.orders.filter(o => o.status === s), col = (s, t) => `<section class="col ${by(s).length ? '' : 'zero'}"><h2>${t} <span>${by(s).length}</span></h2>${by(s).map(ticket).join('') || '<p class="empty">Nothing here</p>'}</section>`;
    const past = S.orders.filter(o => ['served', 'cancelled'].includes(o.status)).reverse(), open = $('#past') && $('#past').open, none = !S.reqs.length && !S.orders.some(o => NEXT[o.status]);
    v.innerHTML = (S.reqs.length ? `<div class="reqs">${S.reqs.map(r => `<div class="rq"><div class="grow"><h3>${esc(r.table)}</h3><p><b>${LABEL[r.type]}</b>${r.note ? `<br>${esc(r.note)}` : ''}<br><small>${esc(r.who)}, <span data-at="${r.at}">${ago(r.at, now())} min</span></small></p></div><button class="btn" data-a="did" data-id="${r.id}">Done</button></div>`).join('')}</div>` : '') + (none ? '<p class="empty">No open orders. New ones will pop up here with a sound.</p>' : `<div class="cols">${col('new', 'New')}${col('accepted', 'Being made')}${col('ready', 'Ready')}</div>`) + (past.length ? `<details id="past" ${open ? 'open' : ''} style="margin-top:18px"><summary class="link">Finished in the last 45 minutes (${past.length})</summary><div class="cols" style="margin-top:12px">${past.map(ticket).join('')}</div></details>` : '');
  }
  if (tab === 'tables') v.innerHTML = `<div class="tg">${S.tables.map(t => `<button class="tb ${t.s ? 'on' : ''}" data-a="table" data-id="${t.id}"><h3>${esc(t.label)}</h3>${t.area ? `<p class="muted">${esc(t.area)}</p>` : ''}${t.s ? `<p>${t.s.guests} ${t.s.guests === 1 ? 'person' : 'people'}, code ${esc(t.s.code)}</p><p>Since ${clock(t.s.at)}</p><b>${inr(t.s.bill.total)}</b>` : '<p class="muted">Free</p>'}</button>`).join('')}</div>`;
  if (tab === 'menu' && !$('#stock')) { v.innerHTML = `<input type="search" id="stock" placeholder="Search for an item" aria-label="Search for an item" value="${esc(find)}"><div id="sl"><p class="empty" style="margin-top:14px">Loading</p></div>`; $('#stock').oninput = e => { find = e.target.value; stock(); }; loadStock(); }
  if (sheetCls() === 'tbl') { const a = document.activeElement; if (!a || a.id !== 'disc') tableSheet(cur); }
}
async function loadStock() { const r = await rpc('admin_menu', { p_tok: me.token }, 2); if (r.error) return toast(msg(r), true); menu = r; stock(); }
function stock() {
  if (!menu || !$('#sl')) return; const q = find.trim().toLowerCase();
  $('#sl').innerHTML = menu.cats.filter(c => c.active).map(c => { const it = menu.items.filter(i => i.category_id === c.id && i.active && (!q || i.name.toLowerCase().includes(q))); if (!it.length) return ''; const any = it.some(i => i.available); return `<div class="mc"><h2>${esc(c.name)}</h2>${q ? '' : `<button class="btn sm line" data-a="allstock" data-c="${c.id}" data-on="${any ? '' : 1}">${any ? 'Turn all off' : 'Turn all on'}</button>`}</div>${it.map(i => `<div class="mi">${dot(i.diet)}<div class="grow"><b>${esc(i.name)}</b>${i.available ? '' : '<br><span class="err">Off the menu</span>'}</div><button class="sw" role="switch" aria-checked="${i.available}" aria-label="${esc(i.name)}" data-a="stock" data-id="${i.id}"></button></div>`).join('')}`; }).join('') || '<p class="empty" style="margin-top:14px">No item by that name</p>';
}
async function setStock(ids, onn) { busy = true; menu.items.forEach(i => ids.includes(i.id) && (i.available = onn)); stock(); const r = await call('staff_stock', { p_ids: ids, p_on: onn }); busy = false; if (!r) return loadStock(); toast(ids.length > 1 ? `${ids.length} items turned ${onn ? 'on' : 'off'}` : `${menu.items.find(i => i.id === ids[0]).name} is ${onn ? 'back on' : 'off'} the menu`); }

let cur, disc = '';
function tableSheet(id) {
  cur = id; const t = S.tables.find(x => x.id === id); if (!t) return closeSheet(); const s = t.s;
  if (!s) return sheet(`<h2 class="sheet-h">${esc(t.label)}</h2><div class="stack"><p>This table is free.</p><button class="btn wide" data-a="take" data-id="${id}">Take an order for them</button></div>`, { cls: 'tbl' });
  const os = S.orders.filter(o => o.session === s.id && NEXT[o.status]), b = s.bill;
  sheet(`<h2 class="sheet-h">${esc(t.label)}</h2><div class="stack"><p>${s.guests} ${s.guests === 1 ? 'person' : 'people'}, since ${clock(s.at)}. Table code <b>${esc(s.code)}</b>${s.cart ? `. ${s.cart} item${s.cart > 1 ? 's' : ''} in their cart, not sent yet` : ''}.</p>${os.length ? `<p class="onote" style="margin:0">${os.length} order${os.length > 1 ? 's' : ''} still open</p>` : ''}
  <div><div class="ln"><span>Items</span><span>${inr(b.sub)}</span></div>${b.sub > 0 ? `<label class="ln" style="align-items:center"><span>Discount in ₹</span><input id="disc" inputmode="decimal" style="width:110px;margin:0" value="${esc(disc)}" placeholder="0"></label>` : ''}${+b.tax_pct ? `<div class="ln"><span>Tax ${+b.tax_pct}%</span><span id="tx"></span></div>` : ''}<div class="ln t"><span>Total</span><span id="tt"></span></div></div>
  ${b.sub > 0 ? `<p><b>How did they pay?</b> This closes the table.</p><div class="pay">${[['cash', 'Cash'], ['upi', 'UPI'], ['card', 'Card']].map(p => `<button class="btn go" data-a="pay" data-m="${p[0]}">${p[1]}</button>`).join('')}</div>` : `<button class="btn wide" data-a="pay" data-m="empty">Clear this table</button>`}
  <button class="btn wide line" data-a="take" data-id="${id}">Add an order for them</button><button class="btn wide line" data-a="mv">Move to another table</button>${b.sub > 0 ? '<button class="link" data-a="pay" data-m="unpaid">Close as unpaid</button>' : ''}</div>`, { cls: 'tbl' });
  const calc = () => { const d = +disc || 0, a = b.sub - d; $('#tt').textContent = inr(Math.max(0, Math.round(a * (1 + b.tax_pct / 100)))); if ($('#tx')) $('#tx').textContent = inr(Math.round(a * b.tax_pct) / 100); }; calc(); if ($('#disc')) $('#disc').oninput = e => { disc = e.target.value.replace(/[^\d.]/g, ''); calc(); };
}

// ---------- full-screen alert ----------
let shown = '';
const queue = () => !S ? [] : [...S.orders.filter(o => o.status === 'new').map(o => ({ k: 'o' + o.id, o })), ...S.reqs.map(r => ({ k: 'r' + r.id, r }))].filter(x => !(snooze.get(x.k) > Date.now()));
function alarm() {
  const q = queue(), a = $('#alert'), x = sheetCls() === 'rj' ? null : q[0]; if (!x) { a.hidden = true; shown = ''; ringing = false; return; }
  const key = x.k + '/' + q.length + JSON.stringify(x.o ? x.o.items : x.r); if (key !== shown) {
    const fresh = shown.split('/')[0] !== x.k; shown = key; const more = q.length > 1 ? `<span style="margin-left:auto">1 of ${q.length}</span>` : '';
    a.className = x.r ? 'req' : ''; a.hidden = false;
    a.innerHTML = x.o ? `<div><p class="k">${ic('bell')} New order ${x.o.n} ${more}</p><p class="big">${esc(x.o.table)}</p><ul>${x.o.items.filter(i => i.s !== 'cancelled').map(i => `<li><span class="disp">${i.q}×</span><span>${esc(i.name)}${i.v ? ` (${esc(i.v)})` : ''}${i.a && i.a.length ? `<small>${extras(i)}</small>` : ''}${i.note ? `<small>${esc(i.note)}</small>` : ''}</span></li>`).join('')}</ul>${x.o.note ? `<p class="onote">${esc(x.o.note)}</p>` : ''}<div class="ac"><button class="btn" data-a="to" data-id="${x.o.id}" data-s="accepted">Accept order</button><button class="btn line" data-a="later" data-k="${x.k}">In a minute</button><button class="btn bad" data-a="reject" data-id="${x.o.id}">Can't make it</button></div></div>`
      : `<div><p class="k">${ic('bell')} ${esc(x.r.who)} needs help ${more}</p><p class="big">${esc(x.r.table)}</p><p class="say">${LABEL[x.r.type]}${x.r.note ? `<br>${esc(x.r.note)}` : ''}</p><div class="ac"><button class="btn" data-a="did" data-id="${x.r.id}">I'm on it</button><button class="btn line" data-a="later" data-k="${x.k}">In a minute</button></div></div>`;
    if (fresh) { chime(!!x.r); navigator.vibrate && navigator.vibrate([200, 100, 200]); try { if (document.hidden && window.Notification && Notification.permission === 'granted') new Notification(x.o ? `New order, ${x.o.table}` : `${x.r.table}: ${LABEL[x.r.type]}`, { icon: '/icon.svg', tag: x.k }); } catch (e) {} }
  }
  if (!ringing) { ringing = true; (async () => { while (ringing) { await sleep(3500); if (ringing && !$('#alert').hidden) chime($('#alert').className === 'req'); } })(); }
}
function kot(o) {
  $('#kot').innerHTML = `<h1>${esc(o.table)}</h1><div>Order ${o.n}, ${clock(o.at)}</div><table>${o.items.filter(i => i.s !== 'cancelled').map(i => `<tr><td><b>${i.q} ×</b></td><td>${esc(i.name)}${i.v ? ` (${esc(i.v)})` : ''}${i.a && i.a.length ? `<br>${extras(i)}` : ''}${i.note ? `<br>* ${esc(i.note)}` : ''}</td></tr>`).join('')}</table>${o.note ? `<p>Note: ${esc(o.note)}</p>` : ''}`; document.body.classList.add('pk'); window.print(); document.body.classList.remove('pk');
}
const order = id => S.orders.find(o => o.id === +id);
actions({
  tab: d => { tab = d.t; $('#v').innerHTML = ''; draw(); }, admin: () => location.href = '/admin', out: async (d, b) => { if (!b._s) { b._s = 1; return toast('Tap again to sign out'); } rpc('staff_logout', { p_tok: me.token }); out(); },
  to: async (d, b) => { b.disabled = true; await call('staff_order', { p_order: +d.id, p_status: d.s }); b.disabled = false; },
  did: async (d, b) => { b.disabled = true; await call('staff_request_done', { p_id: +d.id }); b.disabled = false; },
  later: d => { snooze.set(d.k, Date.now() + 60000); alarm(); }, print: d => kot(order(d.id)),
  item: d => call('staff_item', { p_line: +d.id, p_status: d.s }),
  nostock: d => { const o = S.orders.find(x => x.items.some(i => i.id === +d.id)), i = o.items.find(x => x.id === +d.id); sheet(`<h2 class="sheet-h">${esc(i.name)} not available?</h2><div class="stack"><p>It comes off ${esc(o.table)}'s order and bill, and they'll see that on their phone.</p><button class="btn wide" data-a="nos" data-id="${i.id}" data-item="${i.item}">Remove, and turn it off on the menu</button><button class="btn wide line" data-a="nos" data-id="${i.id}">Only remove from this order</button></div>`, { cls: 'ns' }); },
  nos: async d => { closeSheet(); await call('staff_item', { p_line: +d.id, p_status: 'cancelled' }); if (d.item) { await call('staff_stock', { p_ids: [+d.item], p_on: false }); toast('Removed and turned off'); } },
  reject: d => { const o = order(d.id); $('#alert').hidden = true; ringing = false; shown = ''; snooze.set('o' + d.id, Date.now() + 60000); sheet(`<h2 class="sheet-h">Cancel order ${o.n} for ${esc(o.table)}?</h2><div class="stack"><p>They'll see the reason on their phone.</p>${['Kitchen is too busy right now', 'Item not available', 'Ordered by mistake'].map(t => `<button class="btn wide line" data-a="rej" data-id="${o.id}" data-r="${t}">${t}</button>`).join('')}<button class="link" data-a="close">Keep the order</button></div>`, { cls: 'rj' }); },
  rej: async d => { closeSheet(); await call('staff_order', { p_order: +d.id, p_status: 'cancelled', p_reason: d.r }); },
  pause: () => call('staff_pause', { p_on: !S.paused }), table: d => { disc = ''; tableSheet(+d.id); },
  take: async d => { const w = window.open('', '_blank'), r = await call('staff_open_table', { p_table: +d.id }); if (!r) return w && w.close(); const u = `/?t=${r.table}#s=${r.token}`; w ? w.location = u : location.href = u; closeSheet(); load(); },
  pay: async (d, b) => { if (d.m === 'unpaid' && !b._s) { b._s = 1; b.textContent = 'Tap again to close without payment'; return; } const s = S.tables.find(t => t.id === cur).s; b.disabled = true; const r = await call('staff_close', { p_session: s.id, p_method: d.m, p_discount: +disc || 0 }); b.disabled = false; if (r) { closeSheet(); toast('Table closed'); } },
  mv: () => { const fr = S.tables.filter(t => !t.s); sheet(`<h2 class="sheet-h">Move to which table?</h2><div class="stack">${fr.length ? fr.map(t => `<button class="btn wide line" data-a="mvto" data-id="${t.id}">${esc(t.label)}</button>`).join('') : '<p>No table is free right now.</p>'}</div>`, { cls: 'mv' }); },
  mvto: async d => { const s = S.tables.find(t => t.id === cur).s, r = await call('staff_move', { p_session: s.id, p_table: +d.id }); if (r) { closeSheet(); toast('Table moved'); } },
  stock: (d, b) => setStock([+d.id], b.getAttribute('aria-checked') !== 'true'), allstock: d => setStock(menu.items.filter(i => i.category_id === +d.c && i.active).map(i => i.id), !!d.on),
});
setInterval(() => { $$('[data-at]').forEach(e => { const m = ago(e.dataset.at, now()); e.textContent = m + ' min'; if (e.classList.contains('t')) e.classList.toggle('late', m >= 20); }); alarm(); }, 15000);
(async () => { for (;;) { await sleep(net.up ? 15000 : 4000); if (me) pull(); } })();
document.addEventListener('visibilitychange', () => { if (!document.hidden) { lock = null; wake(); me && pull(); } });
function gate() { // browsers only allow sound after a tap
  $('#app').innerHTML = `<div class="login">${logo}<div class="box stack"><h2 class="sheet-h">Hello ${esc(me.name)}</h2><p>Keep this screen open and the volume up. New orders and table calls will ring here.</p><button class="btn wide go" id="go">Start taking orders</button></div></div>`;
  $('#go').onclick = () => { unlock(); try { window.Notification && Notification.permission === 'default' && Notification.requestPermission(); } catch (e) {} start(me); };
}
me && me.token ? gate() : login(false, r => { unlock(); start(r); });
