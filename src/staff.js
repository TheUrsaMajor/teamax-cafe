import { $, $$, esc, inr, store, sleep, rpc, live, toast, updated, clock, ago, ic, dot, sheet, closeSheet, sheetCls, LABEL, actions, extras, payLink, qrSvg, siren } from './common.js';
import { billing, printSlip } from './bill.js';
import { card, conf, BAD } from './printer.js';
import { pushBox, pushSync, pushActions } from './push.js';
import { panelBrowse, syncStock, goPanel, fold, tools } from './browse.js';
import { login, msg } from './login.js';
import { taking } from './take.js';
let me = store.get('tm:staff'), S = null, tab = 'orders', menu = null, find = '', offline = 0, skew = 0, snooze = new Map(), ringing = false, ac = null, busy = false, logo = $('.logo').outerHTML, lastUp = 0, ver = 0;
const now = () => Date.now() + skew;
const call = async (fn, a = {}) => { ver++; const r = await rpc(fn, { p_tok: me.token, ...a }, 1); ver++; if (r.error === 'auth') { out(); return null; } if (r.error) { toast(msg(r), true); load(); return null; } if (r.orders) apply(r); return r; };
const out = () => { TK.leave(); store.set('tm:staff', null); me = null; S = null; shown = []; ringing = false; $('#alert').hidden = true; closeSheet(); login(false, start); };

// ---------- sound: a loud two-note chime that repeats until someone responds ----------
function unlock() { try { ac = ac || new (window.AudioContext || window.webkitAudioContext)(); if (ac.state !== 'running') ac.resume(); } catch (e) {} wake(); }
document.addEventListener('pointerdown', unlock); document.addEventListener('keydown', unlock);
function chime(req) { if (!ac || ac.state !== 'running') return; const t = ac.currentTime; (req ? [[988, 0], [988, .18], [988, .36]] : [[659, 0], [880, .16], [1109, .32], [880, .5]]).forEach(([f, d]) => { const o = ac.createOscillator(), g = ac.createGain(); o.type = 'triangle'; o.frequency.value = f; g.gain.setValueAtTime(.0001, t + d); g.gain.exponentialRampToValueAtTime(.9, t + d + .02); g.gain.exponentialRampToValueAtTime(.0001, t + d + .3); o.connect(g); g.connect(ac.destination); o.start(t + d); o.stop(t + d + .32); }); }
let lock; async function wake() { try { if (!lock && navigator.wakeLock) { lock = await navigator.wakeLock.request('screen'); lock.addEventListener('release', () => lock = null); } } catch (e) {} }

// ---------- data ----------
const net = live((t, ev) => { if (t === 'menu') { cafe = null; TK.menu(); } if (t === 'menu' && tab === 'menu' && !busy) loadStock(); load(); });
let lt, inflight = false, again = false;
const load = () => { clearTimeout(lt); lt = setTimeout(pull, 80); };
async function pull() {
  if (!me) return; if (inflight) { again = true; return; } inflight = true; const v = ver, r = await rpc('staff_state', { p_tok: me.token }); inflight = false;
  if (!me) return; if (r.error === 'auth') return out(); if (r.error) { offline++; head(); setTimeout(load, 3000); return; }
  offline = 0; if (v === ver) apply(r); else again = true; if (again) { again = false; load(); }
}
// Several tables can change at the same moment, so: never go back to an older answer, never redraw under a finger, never let a moved button take the tap.
let press = 0, dirty = false, hold = false, only = null, by = store.get('tm:by') || 'stage', moved = 0, was = [];
function apply(r) { if (S && new Date(r.now) < new Date(S.now)) return load(); r.tables = r.tables.map(t => ({ ...t, key: String(t.id) })).concat((r.pickups || []).map(t => ({ ...t, key: t.s.id, pick: true }))); const was = S; S = r; net.set([r.rt, 'menu']); skew = new Date(r.now) - Date.now(); paint(); if (was) auto(was); }
async function kot(o) { const ok = await printSlip(o, S.mm), c = conf(); if (!ok) return toast(`${o.table}, order ${o.n} did not print. ${BAD}`, true); if (c) toast(`Kitchen slip printed, ${o.table}`); await raw('staff_kot', { p_order: o.id }); load(); }
// Kitchen slips that print by themselves once an order is accepted, on whichever device that happens, or when another device's printer failed. Only devices with a printer and the switch on do this.
const slipped1 = new Set();
function auto(was) { const c = conf(); if (!c || !c.auto) return; const old = new Map(was.orders.map(o => [o.id, o])); S.orders.filter(o => { const p = old.get(o.id); return o.status === 'accepted' && !o.kot && !slipped1.has(o.id) && (!p || p.status === 'new' || p.kot > 0); }).forEach(o => { slipped1.add(o.id); kot(o); }); }
function paint() { if (hold || press > Date.now()) { dirty = true; return; } dirty = false; draw(); alarm(); }
document.addEventListener('pointerdown', () => { press = Date.now() + 1500; }, true);
const release = () => setTimeout(() => { press = 0; if (dirty && S) paint(); }, 60); document.addEventListener('pointerup', release, true); document.addEventListener('pointercancel', release, true);
setInterval(() => dirty && S && paint(), 1000);
const spots = () => $$('#v [data-a=to],#v [data-a=did],#v [data-a=got],#v [data-a=notgot],#v [data-a=reject],#alert [data-a=to],#alert [data-a=did],#alert [data-a=got],#alert [data-a=notgot],#alert [data-a=reject]').filter(b => b.offsetWidth).map(b => ({ k: b.dataset.a + b.dataset.id, r: b.getBoundingClientRect() }));
function swap(el, html) { if (el._h === html && el.innerHTML) return; was = spots(); el._h = html; el.innerHTML = html; moved = Date.now(); }
// True when the button under the finger was a different one a moment ago.
const slipped = (b, e) => { if (!e || !e.clientX || Date.now() - moved > 400) return false; const o = was.find(x => e.clientX >= x.r.left && e.clientX <= x.r.right && e.clientY >= x.r.top && e.clientY <= x.r.bottom); return !!o && o.k !== b.dataset.a + b.dataset.id; };
function start(r) { me = r; frame(); pushSync(me.token); net.set(['menu']); net.start0 ? 0 : (net.start0 = 1, net.start()); pull(); }

function frame() {
  $('#app').innerHTML = `<div class="bar"><h1>TeaMax</h1><nav class="tabs"></nav><button class="sq" data-a="out" aria-label="Sign out">${ic('out')}</button></div><div id="strip"></div><div class="wrap" id="v"></div>`;
}
function head() {
  if (!S) { if (offline) $('#strip').innerHTML = '<div class="strip bad">No connection. Trying again.</div>'; return; }
  const n = S.orders.filter(o => o.status === 'new').length + S.reqs.length;
  $('.tabs').innerHTML = [['orders', 'Orders', n], ['tables', 'Tables', 0], ['bills', 'Bills', 0], ['menu', 'Menu on/off', 0]].map(t => `<button data-a="tab" data-t="${t[0]}" class="${tab === t[0] ? 'on' : ''}">${t[1]}${t[2] ? `<span class="n">${t[2]}</span>` : ''}</button>`).join('') + (S.role === 'admin' ? '<button data-a="admin">Admin</button>' : '');
  $('#strip').innerHTML = (offline > 1 ? '<div class="strip bad">No connection. New orders may be missing. Check the internet.</div>' : '') + late().map(o => `<button class="strip bad lt" data-a="tab" data-t="orders"><span><b>${esc(o.table)}</b> Order ${o.n} not accepted for <span data-at="${o.at}">${ago(o.at, now())} min</span></span></button>`).join('') + `<div class="strip${S.paused ? ' bad' : ''}"><span>Cafe code today <b>${esc(S.pass)}</b></span><span class="muted" style="font-size:14px;${S.paused ? 'color:#fff' : ''}">Give it to guests whose location doesn't work</span><button class="btn sm ${S.paused ? 'line' : ''}" style="margin-left:auto" data-a="pause">${S.paused ? 'Resume orders' : 'Pause new orders'}</button></div>`;
  document.title = n ? `(${n}) TeaMax orders` : 'TeaMax orders';
}
// An order nobody has accepted in time. It can't stay snoozed: crossing the limit brings the alert back, in red.
const isLate = o => o.status === 'new' && S.late_mins > 0 && now() - new Date(o.at) >= S.late_mins * 60000;
const late = () => S ? S.orders.filter(isLate) : [], seen = new Set();
const ACT = ['new', 'accepted', 'ready'], WORD = { new: 'New', accepted: 'Being made', ready: 'Ready' };
const sum = os => ACT.map(s => [os.filter(o => o.status === s).length, s]).filter(x => x[0]).map(x => `${x[0]} ${WORD[x[1]].toLowerCase()}`).join(', ');
const mins = (o, f = o.at) => { const m = ago(f, now()); return `<span class="t ${m >= 20 ? 'late' : ''}" data-at="${f}">${m} min</span>`; };
const li = i => `<li class="${i.s}"><span class="q">${i.q}×</span><button class="nm" data-a="item" data-id="${i.id}" data-s="${i.s === 'open' ? 'done' : 'open'}">${esc(i.name)}${i.v ? ` (${esc(i.v)})` : ''}${i.a && i.a.length ? `<small class="nt">${extras(i)}</small>` : ''}${i.note ? `<small class="nt">${esc(i.note)}</small>` : ''}<small>${esc(i.who)}</small></button>${i.s === 'open' ? `<button class="tk" data-a="nostock" data-id="${i.id}" aria-label="${esc(i.name)} not available">${ic('x')}</button>` : i.s === 'done' ? `<span class="tk">${ic('check')}</span>` : ''}</li>`;
const NEXT = { new: ['accepted', 'Accept'], accepted: ['ready', 'Ready to serve'], ready: ['served', 'Served'] };
const more = o => { if (by === 'table') return ACT.includes(o.status) ? `<b class="wd">${WORD[o.status]}</b>` : ''; const n = ACT.includes(o.status) ? S.orders.filter(x => x.session === o.session && x.id !== o.id && ACT.includes(x.status)) : []; return n.length ? `<b class="wd">Also open: ${n.map(x => 'order ' + x.n).join(', ')}</b>` : ''; };
// The guest's name and number, ready to copy into the billing app.
const num = p => p.slice(0, 5) + ' ' + p.slice(5);
const who = c => c ? `<p class="cu"><b>${esc(c.n)}</b>${c.p ? `<button data-a="copy" data-v="${esc(c.p)}" data-w="Number">${num(esc(c.p))} ${ic('copy')}</button>` : ''}</p>` : '';
const ticket = o => `<article class="tick ${o.status}${isLate(o) ? ' lt' : ''}" data-o="${o.id}"><div class="hd"><div><h3>${esc(o.table)}</h3><span>Order ${o.n}, ${clock(o.at)}${o.staff && o.status !== 'new' ? `, ${esc(o.staff)}` : ''}</span>${more(o)}</div>${['served', 'cancelled'].includes(o.status) ? `<span class="t">${o.status === 'served' ? 'Served' : 'Cancelled'}</span>` : mins(o)}</div>${who(o.cust)}<ul>${o.items.map(li).join('')}</ul>${o.note ? `<p class="onote">${esc(o.note)}</p>` : ''}${o.reason ? `<p style="padding:0 14px 12px">${esc(o.reason)}</p>` : ''}${NEXT[o.status] ? `<div class="ft">${o.pick && o.status === 'ready' ? `<button class="btn go" data-a="table" data-id="${o.session}">Hand over</button>` : `<button class="btn ${o.status === 'ready' ? 'go' : ''}" data-a="to" data-id="${o.id}" data-s="${NEXT[o.status][0]}">${o.pick && o.status === 'accepted' ? 'Ready to collect' : NEXT[o.status][1]}</button>`}<button class="btn line ib" data-a="print" data-id="${o.id}" aria-label="Print kitchen ticket">${ic('print')}</button><button class="btn bad ib" data-a="reject" data-id="${o.id}" aria-label="Cancel order">${ic('x')}</button></div>` : o.status === 'served' ? `<div class="ft"><button class="btn line sm" data-a="to" data-id="${o.id}" data-s="ready" data-u="1">Not served yet</button></div>` : ''}</article>`;
function draw() {
  if (!$('#v')) return; head(); const v = $('#v'); if (!S) return;
  if (tab === 'orders') {
    const act = S.orders.filter(o => ACT.includes(o.status)), rank = l => S.tables.findIndex(x => x.label === l), T = [];
    [...act.map(o => ({ o })), ...S.reqs.map(r => ({ r }))].forEach(x => { const y = x.o || x.r; let g = T.find(q => q.id === y.session); if (!g) T.push(g = { id: y.session, label: y.table, os: [], rs: [], at: y.at }); x.o ? g.os.push(y) : g.rs.push(y); if (new Date(y.at) < new Date(g.at)) g.at = y.at; });
    if (!T.some(g => g.id === only)) only = null; const see = x => !only || x.session === only, os = act.filter(see), rs = S.reqs.filter(see), worst = g => g.rs.length ? 'req' : ACT.find(s => g.os.some(o => o.status === s));
    const past = S.orders.filter(o => !ACT.includes(o.status)).reverse(), open = $('#past') && $('#past').open;
    const col = s => { const l = os.filter(o => o.status === s); return `<section class="col ${l.length ? '' : 'zero'}"><h2>${WORD[s]} <span>${l.length}</span></h2>${l.map(ticket).join('') || '<p class="empty">Nothing here</p>'}</section>`; };
    const req = r => `<div class="rq"><div class="grow"><h3>${esc(r.table)}</h3><p><b>${LABEL[r.type]}</b>${r.note ? `<br>${esc(r.note)}` : ''}<br><small>${esc(r.who)}, <span data-at="${r.at}">${ago(r.at, now())} min</span></small></p></div>${r.type === 'paid' ? `<div class="pp">${didBtn(r)}</div>` : didBtn(r, 'Done')}</div>`;
    const tables = T.length ? `<div class="tcs">${T.length > 1 ? `<button class="tc ${only ? '' : 'on'}" data-a="only" data-id=""><b>All tables</b><span>${T.length} waiting</span></button>` : ''}${[...T].sort((a, b) => rank(a.label) - rank(b.label)).map(g => `<button class="tc ${worst(g)} ${only === g.id ? 'on' : ''}" data-a="only" data-id="${g.id}"><b>${esc(g.label)}</b><span>${[g.rs.length ? (g.rs.every(r => r.type === 'paid') ? 'Check payment' : 'Needs help') : '', sum(g.os)].filter(Boolean).join(', ')}</span><span class="t ${ago(g.at, now()) >= 20 ? 'late' : ''}" data-at="${g.at}">${ago(g.at, now())} min</span></button>`).join('')}</div><div class="by" role="group" aria-label="Arrange orders">${[['stage', 'By stage'], ['table', 'By table']].map(x => `<button class="pill ${by === x[0] ? 'on' : ''}" aria-pressed="${by === x[0]}" data-a="by" data-v="${x[0]}">${x[1]}</button>`).join('')}</div>` : '';
    const body = by === 'table' ? `<div class="tbl2">${T.filter(g => !only || g.id === only).sort((a, b) => new Date(a.at) - new Date(b.at)).map(g => `<section class="tgp"><h2>${esc(g.label)} <span>${sum(g.os) || 'Needs help'}</span></h2>${g.rs.map(req).join('')}${g.os.map(ticket).join('')}</section>`).join('')}</div>` : (rs.length ? `<div class="reqs">${rs.map(req).join('')}</div>` : '') + (os.length ? `<div class="cols">${ACT.map(col).join('')}</div>` : '');
    const html = tables + (T.length ? body : '<p class="empty">No open orders. New ones will pop up here with a sound.</p>' + pushBox()) + (past.length ? `<details id="past" ${open ? 'open' : ''} style="margin-top:18px"><summary class="link">Finished in the last 45 minutes (${past.length})</summary><div class="cols" style="margin-top:12px">${past.map(ticket).join('')}</div></details>` : '');
    // keep the ticket being read in the same place when others arrive above it, and the table row where it was scrolled to
    const top = $('.bar').offsetHeight, keep = scrollY > 40 && $$('.tick', v).find(e => e.getBoundingClientRect().bottom > top + 40), y = keep && keep.getBoundingClientRect().top, sx = $('.tcs') ? $('.tcs').scrollLeft : 0;
    swap(v, html); if ($('.tcs')) $('.tcs').scrollLeft = sx; if (keep) { const e = $(`.tick[data-o="${keep.dataset.o}"]`, v); if (e) scrollBy(0, e.getBoundingClientRect().top - y); }
  }
  if (tab === 'bills') { closed ? drawBills() : swap(v, '<p class="empty">Loading</p>'); loadBills(); }
  if (tab === 'tables' && TK.on()) TK.draw(v);
  else if (tab === 'tables') {
    const note = t => [S.reqs.some(r => r.session === t.s.id) ? 'Needs help' : '', sum(S.orders.filter(o => o.session === t.s.id))].filter(Boolean).join(', ');
    const tile = t => t.kind === 'pickup' && !t.pick ? `<button class="tb pk" data-a="table" data-id="${t.key}"><h3>${esc(t.label)}</h3>${t.area ? `<p class="muted">${esc(t.area)}</p>` : ''}<p style="margin-top:auto"><b class="nw">${TK.has(t) ? 'Order not sent yet' : 'New pickup order'}</b></p></button>` : `<button class="tb ${t.s ? 'on' : ''}" data-a="table" data-id="${t.key}"><h3>${esc(t.label)}</h3>${t.s ? `${t.pick ? '' : `<p>${t.s.guests} ${t.s.guests === 1 ? 'person' : 'people'}, code ${esc(t.s.code)}</p>`}<p>Since ${clock(t.s.at)}</p>${note(t) ? `<p class="so">${note(t)}</p>` : ''}${TK.has(t) ? '<p class="so err">Order not sent yet</p>' : ''}<b>${inr(t.s.bill.total)}</b>` : TK.has(t) ? '<p class="so err">Order not sent yet</p>' : '<p class="muted">Free</p><p style="margin-top:auto"><b class="nw">Take an order</b></p>'}</button>`;
    const seat = S.tables.filter(t => t.kind !== 'pickup'), pick = S.tables.filter(t => t.kind === 'pickup'), areas = [...new Set(seat.map(t => t.area))], box = (n, l) => `${n ? `<h2 class="ar">${esc(n)}</h2>` : ''}<div class="tg">${l.map(tile).join('')}</div>`;
    swap(v, areas.map(a => box(a || (areas.length > 1 || pick.length ? 'Tables' : ''), seat.filter(t => t.area === a))).join('') + (pick.length ? box('Pickup', pick) : ''));
  }
  if (tab === 'menu' && !$('#stock')) { v._h = ''; v.innerHTML = `<div class="tools">${tools('stock', find)}</div><div id="sl"><p class="empty" style="margin-top:14px">Loading</p></div>`; $('#stock').oninput = e => { find = e.target.value; stock(); }; loadStock(); barH(); }
  if (sheetCls() === 'tbl') { const a = document.activeElement; if (!a || a.id !== 'disc') tableSheet(cur); }
}
const barH = () => document.documentElement.style.setProperty('--bar', $('.bar').offsetHeight + 'px'); addEventListener('resize', () => $('.bar') && barH());
const toMenu = (id, item) => { if (find) { find = ''; $('#stock').value = ''; stock(); } goPanel(id, item); };
async function loadStock() { const r = await rpc('admin_menu', { p_tok: me.token }, 2); if (r.error) return toast(msg(r), true); menu = r; stock(); syncStock(menu); }
function stock() {
  if (!menu || !$('#sl')) return; const q = find.trim().toLowerCase();
  $('#sl').innerHTML = menu.cats.filter(c => c.active).map(c => { const it = menu.items.filter(i => i.category_id === c.id && i.active && (!q || i.name.toLowerCase().includes(q))); if (!it.length) return ''; const any = it.some(i => i.available); return `<div class="mc" id="c-${c.id}"><h2>${esc(c.name)}</h2>${q ? '' : `<button class="btn sm line" data-a="allstock" data-c="${c.id}" data-on="${any ? '' : 1}">${any ? 'Turn all off' : 'Turn all on'}</button>`}</div>${it.map(i => `<div class="mi" id="i-${i.id}">${dot(i.diet)}<div class="grow"><b>${esc(i.name)}</b>${i.available ? '' : '<br><span class="err">Off the menu</span>'}</div><button class="sw" role="switch" aria-checked="${i.available}" aria-label="${esc(i.name)}" data-a="stock" data-id="${i.id}"></button></div>`).join('')}`; }).join('') || '<p class="empty" style="margin-top:14px">No item by that name</p>';
}
async function setStock(ids, onn) { busy = true; menu.items.forEach(i => ids.includes(i.id) && (i.available = onn)); stock(); syncStock(menu); const r = await call('staff_stock', { p_ids: ids, p_on: onn }); busy = false; if (!r) return loadStock(); toast(ids.length > 1 ? `${ids.length} items turned ${onn ? 'on' : 'off'}` : `${menu.items.find(i => i.id === ids[0]).name} is ${onn ? 'back on' : 'off'} the menu`); }

// ---------- bills ----------
const raw = async (fn, a = {}) => { ver++; const r = await rpc(fn, { p_tok: me.token, ...a }, 0); ver++; if (r.error === 'auth') out(); return r; };
let closed = null, bt = 0;
async function loadBills(force) { if (!force && Date.now() - bt < 2500) return; bt = Date.now(); const r = await rpc('staff_bills', { p_tok: me.token }, 1); if (r.bills) { closed = r.bills; if (tab === 'bills') drawBills(); } }
const drawBills = () => { if (!closed) return; const got = closed.reduce((a, b) => a + b.pays.reduce((x, p) => x + +p.a, 0), 0); swap($('#v'), `<h2 class="ar">Closed bills, last 24 hours</h2><p class="muted" style="margin-bottom:12px">${closed.length} bill${closed.length === 1 ? '' : 's'}, ${inr(got)} received. Tap one to print it again or fix a mistake.</p>${BL.list(closed)}${card()}`); };
// Closes a table or hands over a pickup. Gives true when it worked.
async function closeTable(t, m, d, pays) {
  const s = t.s, mine = S.orders.filter(o => o.session === s.id);
  if (t.pick) { if (mine.some(o => ['new', 'accepted'].includes(o.status))) { toast('Part of this order is not ready yet. Mark it ready first.', true); return false; } hold = true; try { for (const o of mine.filter(o => o.status === 'ready')) if (!await call('staff_order', { p_order: o.id, p_status: 'served' })) return false; } finally { hold = false; } }
  const r = await call('staff_close', { p_session: s.id, p_method: m, p_discount: d, ...(pays ? { p_pays: pays } : {}) }); if (!r) { if (S) paint(); return false; }
  closeSheet(); bt = 0; toast(t.pick ? `${t.label} handed over` : 'Table closed'); return true;
}
const BL = billing({ mm: () => S.mm, call, raw, msg, ic, close: closeTable, done: r => { bt = 0; if (r && r.orders) apply(r); else load(); if (tab === 'bills') loadBills(true); } });

// Taking orders. A sent order that starts right away prints its slip here when this device has a printer.
const TK = taking({ tables: () => S.tables, show: () => { tab = 'tables'; $('#v').innerHTML = ''; $('#v')._h = null; scrollTo(0, 0); barH(); draw(); },
  send: async a => { ver++; const r = await rpc('staff_take', { p_tok: me.token, ...a }, 2); ver++; return r; },
  fail: r => { if (r.error === 'auth') { out(); return false; } toast(msg(r), true); load(); return true; },
  sent: async (r, prn) => { slipped1.add(r.order); snooze.set('o' + r.order, Infinity); const v = $('#v'); if (!TK.on()) { v.innerHTML = ''; v._h = null; } apply(r.state); if (S && dirty) { press = 0; paint(); } const o = prn && order(r.order); if (!o) return; if (!await printSlip({ ...o, kot: 0 }, S.mm)) { toast(`${o.table}, order ${o.n} did not print from this device. ${BAD}`, true); await raw('staff_kot_failed', { p_order: o.id }); load(); } } });

let cur, disc = '', dm = store.get('tm:dm') === '%' ? '%' : '₹';
// What the discount box is worth in rupees. A percentage is taken off the items and rounded to a whole rupee.
const off = b => dm === '%' ? Math.round(b.sub * Math.min(100, +disc || 0) / 100) : +disc || 0;
const curT = () => S.tables.find(t => t.key === cur);
let due = 0, cafe = null; const loadCafe = async () => { const r = await rpc('get_menu', {}, 2); if (r && r.cafe) { cafe = r.cafe; if (sheetCls() === 'tbl' && $('#sq')) tableSheet(cur); } };
async function payQr() {
  const t = curT(), l = t && payLink(cafe, due, t.label); if (!l) return; const amt = inr(due); let q; try { q = await qrSvg(l); } catch (e) { return toast('No connection. Try again.', true); }
  sheet(`<h2 class="sheet-h">${esc(t.label)}</h2><div class="stack pq"><p>Ask the guest to scan with any UPI app. The amount is already filled in.</p>${q}<p class="amt">${amt}</p><p class="muted">Wait for your payment speaker or bank app before you confirm.</p><button class="btn wide go" data-a="pay" data-m="upi">Money received</button><button class="btn wide line" data-a="back">Back to the bill</button></div>`, { cls: 'pqs' });
}
function tableSheet(id) {
  if (!cafe) loadCafe(); cur = id; const t = curT(); if (!t) return closeSheet(); const s = t.s;
  if (!s) return sheet(`<h2 class="sheet-h">${esc(t.label)}</h2><div class="stack"><p>${t.kind === 'pickup' ? 'For someone ordering at the counter without a phone. They get their own number.' : 'This table is free.'}</p><button class="btn wide" data-a="take" data-id="${t.id}">${t.kind === 'pickup' ? 'Start a pickup order' : 'Take an order for them'}</button></div>`, { cls: 'tbl' });
  const os = S.orders.filter(o => o.session === s.id && NEXT[o.status]), b = s.bill;
  sheet(`<h2 class="sheet-h">${esc(t.label)}</h2><div class="stack"><p>${t.pick ? `Ordered at ${clock(s.at)}` : `${s.guests} ${s.guests === 1 ? 'person' : 'people'}, since ${clock(s.at)}. Table code <b>${esc(s.code)}</b>`}${s.cart ? `. ${s.cart} item${s.cart > 1 ? 's' : ''} in their cart, not sent yet` : ''}.</p>${(k => k ? `<p class="onote" style="margin:0">${t.pick ? `${k} order${k > 1 ? 's' : ''} not ready yet` : `${k} order${k > 1 ? 's' : ''} still open`}</p>` : '')(t.pick ? os.filter(o => o.status !== 'ready').length : os.length)}
  <div class="cb">${s.cust ? `<div class="cr"><span><small>Name</small><b>${esc(s.cust.n)}</b></span><button class="btn sm line" data-a="copy" data-v="${esc(s.cust.n)}" data-w="Name">Copy</button></div>${s.cust.p ? `<div class="cr"><span><small>Mobile</small><b>${num(esc(s.cust.p))}</b></span><a class="btn sm line" href="tel:+91${esc(s.cust.p)}">Call</a><button class="btn sm line" data-a="copy" data-v="${esc(s.cust.p)}" data-w="Number">Copy</button></div>` : '<p class="muted">No mobile number given</p>'}<button class="link" data-a="cust">Change</button>` : '<button class="link" data-a="cust">Add their name and number</button>'}</div>
  <div><div class="ln"><span>Items</span><span>${inr(b.sub)}</span></div>${b.sub > 0 ? `<div class="ln dc"><label for="disc">Discount</label><span class="seg" role="group" aria-label="Discount type">${['₹', '%'].map(x => `<button type="button" data-a="dm" data-v="${x}" class="${dm === x ? 'on' : ''}" aria-pressed="${dm === x}" aria-label="${x === '%' ? 'Percentage' : 'Rupees'}">${x}</button>`).join('')}</span><input id="disc" inputmode="decimal" value="${esc(disc)}" placeholder="0"></div><div class="ln" id="dl" hidden><span></span><span></span></div>` : ''}${+b.tax_pct ? `<div class="ln"><span>Tax ${+b.tax_pct}%</span><span id="tx"></span></div>` : ''}<div class="ln t"><span>Total</span><span id="tt"></span></div>${+b.paid ? `<div class="ln"><span>Already paid by UPI</span><span>- ${inr(b.paid)}</span></div><div class="ln t"><span id="lw">Left to pay</span><span id="lp"></span></div>` : ''}</div>
  <div id="donep" ${b.sub > 0 && +b.paid ? '' : 'hidden'}><button class="btn wide go" data-a="pay" data-m="upi">${t.pick ? 'Paid. Hand over' : 'Paid. Close table'}</button></div><div id="askp" class="stack">
  ${b.sub > 0 ? `<button class="btn wide" id="sq" data-a="payqr" hidden></button><p><b>How did they pay?</b> ${t.pick ? 'This hands over the order and finishes it.' : 'This closes the table.'}</p><div class="pay">${[['cash', 'Cash'], ['upi', 'UPI'], ['card', 'Card']].map(p => `<button class="btn go" data-a="pay" data-m="${p[0]}">${p[1]}</button>`).join('')}</div><button class="link" data-a="split">Split between cash, UPI and card</button>` : `<button class="btn wide" data-a="pay" data-m="empty">Clear this table</button>`}</div>
  ${b.sub > 0 ? '<button class="btn wide line" data-a="tbill">See, print or change the bill</button>' : ''}<button class="btn wide line" data-a="take" data-id="${t.id}" ${t.pick ? `data-ses="${s.id}"` : ''}>Add an order for them</button>${t.pick ? '' : '<button class="btn wide line" data-a="mv">Move to another table</button>'}${b.sub > 0 ? '<button class="link" data-a="pay" data-m="unpaid">Close as unpaid</button>' : ''}</div>`, { cls: 'tbl' });
  const calc = () => { const d = off(b), l = $('#dl'); if (l) { l.hidden = !(dm === '%' && d > 0); l.firstChild.textContent = `${Math.min(100, +disc || 0)}% off`; l.lastChild.textContent = '- ' + inr(d); } const a = b.sub - d, tot = Math.max(0, Math.round(a * (1 + b.tax_pct / 100))), left = tot - b.paid; $('#tt').textContent = inr(tot); if ($('#lp')) { $('#lw').textContent = left < 0 ? 'Give back to the guest' : 'Left to pay'; $('#lp').textContent = inr(Math.abs(left)); $('#donep').hidden = left > 0; $('#askp').hidden = left <= 0; } const q = $('#sq'); if (q) { due = left; q.hidden = !(left > 0 && payLink(cafe, left, t.label)); q.textContent = `Show QR to pay ${inr(left)}`; } if ($('#tx')) $('#tx').textContent = inr(Math.round(a * b.tax_pct) / 100); }; calc(); if ($('#disc')) $('#disc').oninput = e => { disc = e.target.value.replace(/[^\d.]/g, ''); calc(); };
}

function custSheet() {
  const t = curT(), s = t && t.s; if (!s) return; const c = s.cust || { n: '', p: '' };
  sheet(`<h2 class="sheet-h">${esc(t.label)}, for the bill</h2><form id="cuf" class="stack" novalidate><label>Name<input name="n" maxlength="40" value="${esc(c.n)}" autocomplete="off"></label><label>Mobile number (optional)<input name="p" type="tel" inputmode="numeric" maxlength="16" value="${esc(c.p)}" autocomplete="off"></label><p class="err" id="ce" role="alert"></p><button class="btn wide">Save</button><button type="button" class="btn wide line" data-a="back">Back to the bill</button></form>`, { cls: 'cuf' });
  $('#cuf').onsubmit = async e => { e.preventDefault(); const f = e.target, b = $('button', f); b.disabled = true; $('#ce').textContent = ''; ver++; const r = await rpc('staff_details', { p_tok: me.token, p_session: s.id, p_name: f.n.value, p_phone: f.p.value }, 1); ver++;
    if (r.error) { b.disabled = false; if (r.error === 'auth') return out(); return $('#ce').textContent = r.error === 'no_name' ? 'Enter a name.' : r.error === 'bad_phone' ? 'Enter a 10 digit mobile number, or leave it empty.' : msg(r); } apply(r); if (sheetCls() === 'cuf') tableSheet(cur); toast('Saved'); };
}

// ---------- full-screen alert ----------
let shown = [], bulk = [];
const queue = () => !S ? [] : [...S.orders.filter(o => o.status === 'new').map(o => ({ k: 'o' + o.id, at: o.at, o })), ...S.reqs.map(r => ({ k: 'r' + r.id, at: r.at, r }))].filter(x => !(snooze.get(x.k) > Date.now())).sort((a, b) => new Date(a.at) - new Date(b.at));
const didBtn = (r, t) => r.type === 'paid' ? `<button class="btn" data-a="got" data-id="${r.id}">Money received</button><button class="btn bad" data-a="notgot" data-id="${r.id}">Not received</button>` : `<button class="btn" data-a="did" data-id="${r.id}">${t}</button>`;
const lines = o => `<ul>${o.items.filter(i => i.s !== 'cancelled').map(i => `<li><span class="disp">${i.q}×</span><span>${esc(i.name)}${i.v ? ` (${esc(i.v)})` : ''}${i.a && i.a.length ? `<small>${extras(i)}</small>` : ''}${i.note ? `<small>${esc(i.note)}</small>` : ''}</span></li>`).join('')}</ul>${o.note ? `<p class="onote">${esc(o.note)}</p>` : ''}`;
const say = r => r.type === 'paid' ? `<p class="say">Says they paid ${esc(r.note)}<br><small>Check your payment speaker or bank app before you confirm.</small></p>` : `<p class="say">${LABEL[r.type]}${r.note ? `<br>${esc(r.note)}` : ''}</p>`;
// One waiting: big and simple. Two or more: every one on screen together, oldest first, each with its own button.
const wait = o => isLate(o) ? `<span>Order ${o.n}, not accepted for <span data-at="${o.at}"></span></span>` : '';
const one = x => x.o ? `<div><p class="k">${ic('bell')} ${wait(x.o) || `New order ${x.o.n}`}</p><p class="big">${esc(x.o.table)}</p>${who(x.o.cust)}${lines(x.o)}<div class="ac"><button class="btn" data-a="to" data-id="${x.o.id}" data-s="accepted">Accept order</button><button class="btn line" data-a="later">In a minute</button><button class="btn bad" data-a="reject" data-id="${x.o.id}">Can't make it</button></div></div>`
  : `<div><p class="k">${ic('bell')} ${esc(x.r.who)} ${x.r.type === 'paid' ? 'has a payment to check' : 'needs help'}</p><p class="big">${esc(x.r.table)}</p>${say(x.r)}<div class="ac">${didBtn(x.r, "I'm on it")}<button class="btn line" data-a="later">In a minute</button></div></div>`;
const many = q => { const os = q.filter(x => x.o), rs = q.length - os.length, ts = new Set(q.map(x => (x.o || x.r).table)).size; return `<div class="many"><p class="k">${ic('bell')} ${[os.length ? `${os.length} new order${os.length > 1 ? 's' : ''}` : '', rs ? `${rs} call${rs > 1 ? 's' : ''} for help` : ''].filter(Boolean).join(' and ')}, ${ts} table${ts > 1 ? 's' : ''}</p><div class="ql">${q.map(x => `<article class="qc1 ${x.r ? 'req' : isLate(x.o) ? 'lt' : ''}" data-k="${x.k}"><div class="qh"><h3>${esc((x.o || x.r).table)}</h3><span>${x.o && wait(x.o) || `${x.o ? `Order ${x.o.n}` : esc(x.r.who)}, ${clock(x.at)}`}</span></div>${x.o ? who(x.o.cust) + lines(x.o) : say(x.r)}<div class="qa">${x.o ? `<button class="btn" data-a="to" data-id="${x.o.id}" data-s="accepted">Accept</button><button class="btn bad" data-a="reject" data-id="${x.o.id}">Can't make it</button>` : `${didBtn(x.r, "I'm on it")}`}</div></article>`).join('')}</div><div class="qf">${os.length > 1 ? `<button class="btn" data-a="all">Accept all ${os.length}</button>` : ''}<button class="btn line" data-a="later">In a minute</button></div></div>`; };
function alarm() {
  const due = late().filter(o => !seen.has(o.id)); due.forEach(o => { seen.add(o.id); snooze.delete('o' + o.id); shown = shown.filter(k => k !== 'o' + o.id); });
  const q = sheetCls() === 'rj' ? [] : queue(), a = $('#alert'); bulk = q; if (!q.length) { a.hidden = true; shown = []; ringing = false; return; }
  const fresh = q.filter(x => !shown.includes(x.k)); shown = q.map(x => x.k); a.className = q.some(x => x.o && isLate(x.o)) ? 'late' : q.every(x => x.r) ? 'req' : ''; a.hidden = false; swap(a, q.length > 1 ? many(q) : one(q[0])); tick();
  if (fresh.length) { const x = fresh[fresh.length - 1]; const L = fresh.some(x => x.o && isLate(x.o)); L ? siren(ac) : chime(!x.o); navigator.vibrate && navigator.vibrate(L ? [500, 150, 500, 150, 500] : [200, 100, 200]); try { if (document.hidden && window.Notification && Notification.permission === 'granted') fresh.forEach(x => new Notification(x.o ? `${isLate(x.o) ? 'Still waiting' : 'New order'}, ${x.o.table}` : `${x.r.table}: ${LABEL[x.r.type]}`, { icon: '/icon.svg', tag: x.k })); } catch (e) {} }
  if (!ringing) { ringing = true; (async () => { while (ringing) { await sleep(3500); if (ringing && !$('#alert').hidden) $('#alert').className === 'late' ? siren(ac) : chime($('#alert').className === 'req'); } })(); }
}
const order = id => S.orders.find(o => o.id === +id);
actions({
  ...pushActions(() => me.token), ...BL.acts, ...TK.acts, tab: d => { if (d.t === 'tables' && tab === 'tables') TK.leave(); tab = d.t; $('#v').innerHTML = ''; scrollTo(0, 0); draw(); }, only: d => { only = d.id && d.id !== only ? d.id : null; draw(); }, by: d => { by = d.v; store.set('tm:by', by); draw(); },
  browse: () => menu && panelBrowse(menu, 'stock'), fold, jump: d => toMenu('c-' + d.id), toitem: d => toMenu('i-' + d.id, true),
  all: async (d, b) => { const ids = bulk.filter(x => x.o).map(x => x.o.id); b.disabled = true; hold = true; try { for (const id of ids) await call('staff_order', { p_order: id, p_status: 'accepted' }); } finally { hold = false; if (S) paint(); } }, admin: () => location.href = '/admin', out: async (d, b) => { if (!b._s) { b._s = 1; return toast('Tap again to sign out'); } rpc('staff_logout', { p_tok: me.token }); out(); },
  to: async (d, b, e) => { if (slipped(b, e)) return; b.disabled = true; await call('staff_order', { p_order: +d.id, p_status: d.s, ...(d.u ? { p_reason: 'undo' } : {}) }); b.disabled = false; },
  got: async (d, b, e) => { if (slipped(b, e)) return; b.disabled = true; const r = S.reqs.find(x => x.id === +d.id), x = await call('staff_paid', { p_id: +d.id, p_ok: true }); b.disabled = false; if (x && r) toast(x.tables.some(t => t.s && t.s.id === r.session) || (x.pickups || []).some(t => t.s.id === r.session) ? 'Payment confirmed' : `Payment confirmed. ${r.table} is closed`); },
  notgot: async (d, b, e) => { if (slipped(b, e)) return; b.disabled = true; await call('staff_paid', { p_id: +d.id, p_ok: false }); b.disabled = false; toast('The guest has been asked to show their payment'); },
  dm: d => { if (dm === d.v) return; dm = d.v; store.set('tm:dm', dm); disc = ''; tableSheet(cur); $('#disc').focus(); }, payqr: () => payQr(), back: () => { const t = curT(), k = t && t.s ? +t.s.bill.discount : 0; if (k && off(t.s.bill) !== k) { dm = '₹'; disc = String(k); } tableSheet(cur); }, cust: custSheet,
  copy: async d => { let k = false; try { await navigator.clipboard.writeText(d.v); k = true; } catch (e) { const t = document.createElement('textarea'); t.value = d.v; t.style.cssText = 'position:fixed;opacity:0'; document.body.appendChild(t); t.select(); try { k = document.execCommand('copy'); } catch (e) {} t.remove(); } toast(k ? `${d.w} copied` : `Couldn't copy. Press and hold to select it.`, !k); },
  did: async (d, b, e) => { if (slipped(b, e)) return; b.disabled = true; await call('staff_request_done', { p_id: +d.id }); b.disabled = false; },
  later: () => { bulk.forEach(x => snooze.set(x.k, Date.now() + 60000)); alarm(); }, print: async (d, b) => { b.disabled = true; await kot(order(d.id)); b.disabled = false; },
  item: d => call('staff_item', { p_line: +d.id, p_status: d.s }),
  nostock: d => { const o = S.orders.find(x => x.items.some(i => i.id === +d.id)); if (!o) return; const i = o.items.find(x => x.id === +d.id); sheet(`<h2 class="sheet-h">${esc(i.name)} not available?</h2><div class="stack"><p>It comes off ${esc(o.table)}'s order and bill, and they'll see that on their phone.</p><button class="btn wide" data-a="nos" data-id="${i.id}" data-item="${i.item}">Remove, and turn it off on the menu</button><button class="btn wide line" data-a="nos" data-id="${i.id}">Only remove from this order</button></div>`, { cls: 'ns' }); },
  nos: async d => { closeSheet(); await call('staff_item', { p_line: +d.id, p_status: 'cancelled' }); if (d.item) { await call('staff_stock', { p_ids: [+d.item], p_on: false }); toast('Removed and turned off'); } },
  reject: (d, b, e) => { const o = order(d.id); if (!o || slipped(b, e)) return; $('#alert').hidden = true; ringing = false; snooze.set('o' + d.id, Date.now() + 60000); sheet(`<h2 class="sheet-h">Cancel order ${o.n} for ${esc(o.table)}?</h2><div class="stack"><p>They'll see the reason on their phone.</p>${['Kitchen is too busy right now', 'Item not available', 'Ordered by mistake'].map(t => `<button class="btn wide line" data-a="rej" data-id="${o.id}" data-r="${t}">${t}</button>`).join('')}<button class="link" data-a="close">Keep the order</button></div>`, { cls: 'rj', close: () => setTimeout(alarm) }); },
  rej: async d => { closeSheet(); await call('staff_order', { p_order: +d.id, p_status: 'cancelled', p_reason: d.r }); },
  pause: () => call('staff_pause', { p_on: !S.paused }), table: d => { const t = S.tables.find(x => x.key === d.id); if (t && !t.s) return TK.open(t); const k = t && t.s ? +t.s.bill.discount : 0; dm = k ? '₹' : store.get('tm:dm') === '%' ? '%' : '₹'; disc = k ? String(k) : ''; tableSheet(d.id); },
  tbill: (d, b) => { const t = curT(); if (!t || !t.s) return closeSheet(); b.disabled = true; BL.open(t.s.id, off(t.s.bill)).then(() => b.disabled = false); }, split: () => { const t = curT(); if (!t || !t.s) return closeSheet(); const k = off(t.s.bill), b = t.s.bill; BL.split(t, Math.max(0, Math.round((b.sub - k) * (1 + b.tax_pct / 100))) - b.paid, k, t.pick); },
  take: d => { const t = S.tables.find(x => d.ses ? x.s && x.s.id === d.ses : x.key === d.id); t ? TK.open(t) : closeSheet(); },
  pay: async (d, b) => { if (d.m === 'unpaid' && !b._s) { b._s = 1; b.textContent = 'Tap again to close without payment'; return; } const t = curT(); if (!t || !t.s) return closeSheet(); b.disabled = true; await closeTable(t, d.m, off(t.s.bill)); b.disabled = false; },
  mv: () => { const fr = S.tables.filter(t => !t.s && t.kind !== 'pickup'); sheet(`<h2 class="sheet-h">Move to which table?</h2><div class="stack">${fr.length ? fr.map(t => `<button class="btn wide line" data-a="mvto" data-id="${t.id}">${esc(t.label)}</button>`).join('') : '<p>No table is free right now.</p>'}</div>`, { cls: 'mv' }); },
  mvto: async d => { const s = curT().s, r = await call('staff_move', { p_session: s.id, p_table: +d.id }); if (r) { closeSheet(); toast('Table moved'); } },
  stock: (d, b) => setStock([+d.id], b.getAttribute('aria-checked') !== 'true'), allstock: d => setStock(menu.items.filter(i => i.category_id === +d.c && i.active).map(i => i.id), !!d.on),
});
function tick() { $$('[data-at]').forEach(e => { const m = ago(e.dataset.at, now()); e.textContent = m + ' min'; if (e.classList.contains('t')) e.classList.toggle('late', m >= 20); }); }
setInterval(() => { tick(); if (S && late().some(o => !seen.has(o.id))) paint(); else if (press < Date.now()) alarm(); }, 5000);
(async () => { for (;;) { await sleep(net.up ? 15000 : 4000); if (me) pull(); } })();
document.addEventListener('visibilitychange', () => { if (!document.hidden) { lock = null; wake(); me && pull(); } });
function gate() { // browsers only allow sound after a tap
  $('#app').innerHTML = `<div class="login">${logo}<div class="box stack"><h2 class="sheet-h">Hello ${esc(me.name)}</h2><p>Keep this screen open and the volume up. New orders and table calls will ring here.</p><button class="btn wide go" id="go">Start taking orders</button></div></div>`;
  $('#go').onclick = () => { unlock(); try { window.Notification && Notification.permission === 'default' && Notification.requestPermission(); } catch (e) {} start(me); };
}
updated('staff'); me && me.token ? gate() : login(false, r => { unlock(); start(r); });
