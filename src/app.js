import { $, $$, esc, inr, img, store, sleep, rpc, live, toast, clock, ic, dot, sheet, closeSheet, isOpen, sheetCls, qrSvg, LABEL, actions, lite, extras, upi, payLink, watchFaults } from './common.js';
import { browse, fold, imgCls } from './browse.js';

const qs = new URLSearchParams(location.search);
const TABLE = (qs.get('t') || '').toLowerCase().replace(/[^a-z0-9]/g, '');
let invited = (qs.get('c') || '').replace(/\D/g, '').slice(0, 4);
const TK = 'tm:' + TABLE;
let M = store.get('tm:menu'), st = null, tok = null, info = null;
let vegOnly = false, query = '', pend = 0, muts = 0, chain = Promise.resolve(), pos = null, pick = null, orderNote = '', reqId = null, after = null, sending = false, stars = 0;

if (TABLE) tok = store.get(TK);
const item = id => M && M.items.find(i => i.id === id);
// Combos can have "pick one" choices. What was picked is kept with the option, like "Veg, Chips".
const groupsOf = (i, b) => (i.ch || []).filter(g => !g.for || g.for.includes(b));
const baseOf = (i, v) => i.ch && i.v ? v.split(', ')[0] : v;
const okV = (i, v) => { const b = baseOf(i, v); if (i.v ? !i.v.some(y => y.n === b) : !i.ch && v) return false; if (!i.ch) return true; const p = v ? v.split(', ') : [], r = i.v ? p.slice(1) : p, g = groupsOf(i, i.v ? b : ''); return r.length === g.length && g.every((x, k) => x.o.includes(r[k])); };
const addonsOf = i => { if (!i || i.na) return []; if (i.a) return i.a; const c = M.cats.find(x => x.id === i.c); return (c && c.a) || []; };
const priceOf = (i, v, a = []) => { if (!i) return 0; let p = i.p; if (i.v) { const b = baseOf(i, v), x = i.v.find(y => y.n === b); p = x ? x.p : 0; } const all = addonsOf(i); return p + a.reduce((t, n) => t + ((all.find(y => y.n === n) || {}).p || 0), 0); };
const valid = c => { const i = item(c.item), all = addonsOf(i); return !!i && !i.off && okV(i, c.v || '') && (c.a || []).every(n => all.some(y => y.n === n)); };
const same = (a, b) => (a || []).join('|') === (b || []).join('|');
const light = c => { const n = parseInt((c || '#fff').slice(1), 16); return (n >> 16) * .299 + (n >> 8 & 255) * .587 + (n & 255) * .114 > 135; };
const me = () => st && st.guests.find(g => g.id === st.me);
const guest = id => (st && st.guests.find(g => g.id === id)) || { n: 'Guest', h: 50 };
const av = (g, s = '') => `<span class="av ${s}" style="background:hsl(${g.h},80%,75%)" aria-hidden="true">${esc((g.n.match(/\d+$/) || [g.n[0]])[0]).toUpperCase()}</span>`;
const T12 = t => { const [h, m] = String(t || '').split(':').map(Number); return `${h % 12 || 12}${m ? ':' + String(m).padStart(2, '0') : ''} ${h % 24 < 12 ? 'AM' : 'PM'}`; };
const on = v => v === true || v === 'true';

// ---------- menu ----------
async function loadMenu() {
  const r = await rpc('get_menu', {}, 3);
  if (r.error || !r.items) { if (!M) $('#list').innerHTML = `<div class="wait"><p>The menu didn't load. Check your internet and try again.</p><p style="margin-top:16px"><button class="btn" data-a="reload">Try again</button></p></div>`; return; }
  const changed = !M || M.v !== r.v || !$('.cat'); M = r; store.set('tm:menu', r); if (changed) { drawMenu(); if (st && !st.closed && sheetCls() === 'cart') drawCart(); else if (st && !st.closed && sheetCls() === 'orders') drawOrders(); } drawTop();
}
const step = (i, big) => {
  const ls = st ? st.cart.filter(c => c.item === i.id && c.g === st.me) : [], n = ls.reduce((a, c) => a + c.q, 0);
  if (i.off) return `<span class="muted">Sold out today</span>`;
  if (!n) return `<button class="add" data-a="add" data-id="${i.id}" aria-label="Add ${esc(i.n)}">Add</button>`;
  return `<span class="step"><button data-a="less" data-id="${i.id}" aria-label="One less ${esc(i.n)}">${ic('minus')}</button><b>${n}</b><button data-a="add" data-id="${i.id}" aria-label="One more ${esc(i.n)}">${ic('plus')}</button></span>`;
};
// Add-ons shown on the card itself, in one tap. Ticked before Add: goes in with it, or is already ticked in the choice box. Ticked after: changes the one in the cart.
const want = {}, mine = i => st ? st.cart.filter(c => c.item === i.id && c.g === st.me) : [];
const quick = i => { const xs = i.off ? [] : addonsOf(i).slice(0, 2), ls = xs.length ? mine(i) : [], on = ls.length === 1 ? ls[0].a || [] : ls.length ? [] : want[i.id] || []; return ls.length > 1 ? '' : xs.map(x => `<button class="qx ${on.includes(x.n) ? 'on' : ''}" aria-pressed="${on.includes(x.n)}" data-a="qx" data-id="${i.id}" data-x="${esc(x.n)}">${ic(on.includes(x.n) ? 'check' : 'plus')}${esc(x.n)} ${inr(x.p)}</button>`).join(''); };
const pr = i => i.v ? '<small>From</small> ' + inr(Math.min(...i.v.map(v => v.p))) : inr(i.p);
const card = i => `<article class="it ${i.off ? 'off' : ''}" id="i-${i.id}"><div class="grow" ><div data-a="open" data-id="${i.id}">${dot(i.t)}${i.v ? dot('veg') + ' ' + dot('nonveg') : ''} <h3>${esc(i.n)}</h3>${i.tag ? `<span class="tagl">${esc(i.tag)}</span>` : ''}<p class="d">${esc(i.d || '')}</p></div>${addonsOf(i).length ? `<div class="qxs" data-quick="${i.id}">${quick(i)}</div>` : ''}<div class="foot"><span class="p">${pr(i)}</span><span class="act">${i.off ? '' : `<button class="cz" data-a="open" data-id="${i.id}" aria-label="Customise ${esc(i.n)}">Customise</button>`}<span data-step="${i.id}">${step(i)}</span></span></div></div></article>`;
const isVeg = i => i.t === 'veg' || (i.v && i.v.some(v => v.t === 'veg'));
const match = i => (!vegOnly || isVeg(i)) && (!query || (i.n + ' ' + (i.d || '') + ' ' + (M.cats.find(c => c.id === i.c) || {}).name).toLowerCase().includes(query));
function drawItems() {
  const box = $('#cats'), sp = !query ? M.items.filter(i => i.sp && match(i)) : [];
  let h = sp.length ? `<section class="sp" id="c-sp"><h2 class="brush" style="--c:var(--ink);color:#fff;display:inline-block;margin-bottom:10px">Specials</h2><div class="spx">${sp.map(i => `<article class="spc">${i.img ? `<img loading="lazy" src="${img(i.img)}" alt="">` : ''}<h3>${esc(i.n)}</h3>${i.spn ? `<p><b>${esc(i.spn)}</b></p>` : ''}<p class="d">${esc(i.d || '')}</p><div class="row"><span class="p grow"><b>${pr(i)}</b></span><span data-step="${i.id}">${step(i)}</span></div></article>`).join('')}</div></section>` : '';
  let n = 0;
  for (const c of M.cats) {
    const its = M.items.filter(i => i.c === c.id && match(i)); if (!its.length) continue; n += its.length;
    h += `<section class="cat" id="c-${c.id}" data-c="${c.id}"><header><h2 class="brush" style="--c:${esc(c.color)};color:${light(c.color) ? '#1b1b1b' : '#fff'}">${esc(c.name)}</h2>${c.img ? `<img class="${imgCls(c.img)}" loading="lazy" decoding="async" width="96" height="96" src="${img(c.img)}" alt="">` : ''}</header>${c.note ? `<p class="cnote">${esc(c.note)}</p>` : ''}<div class="grid">${its.map(card).join('')}</div></section>`;
  }
  box.innerHTML = n ? h : `<div class="none"><p><b>Nothing matches${query ? ` “${esc(query)}”` : ''}.</b></p><p class="muted">Try a shorter word${vegOnly ? ' or turn off Veg' : ''}.</p></div>`;
  $$('#rail button').forEach(b => b.hidden = !$('#c-' + b.dataset.id)); spy();
}
function drawMenu() {
  const c = M.cafe;
  $('#rail').innerHTML = (M.items.some(i => i.sp) ? `<button data-a="jump" data-id="sp"><i style="background:var(--ink);color:var(--sun)">★</i>Specials</button>` : '') + M.cats.filter(k => M.items.some(i => i.c === k.id)).map(k => `<button data-a="jump" data-id="${k.id}"><i style="background:${esc(k.color)};color:${light(k.color) ? '#1b1b1b' : '#fff'}">${esc(k.name[0])}${k.img ? `<img loading="lazy" decoding="async" src="${img(k.img)}" alt="">` : ''}</i>${esc(k.name)}</button>`).join('');
  const ln = (u, t) => u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${t}</a>` : '';
  const ig = (c.instagram || '').replace(/^@/, ''), wa = (c.whatsapp || '').replace(/\D/g, '');
  $('#list').innerHTML = `<div id="cats"></div>
  <section class="about"><h2>${esc(c.name)}</h2><p>Bidhannagar, Durgapur. Open every day, ${T12(c.open)} to ${T12(c.close)}. We have seating inside and outside.</p>${c.phone ? `<a href="tel:+91${esc(c.phone)}">Call ${esc(c.phone)}</a>` : ''}${ig ? ln('https://instagram.com/' + encodeURIComponent(ig), 'Instagram @' + esc(ig)) : ''}${ln(/^https:/.test(c.facebook) ? c.facebook : '', 'Facebook')}${wa ? ln('https://wa.me/91' + wa.slice(-10), 'WhatsApp us') : ''}${ln(/^https:/.test(c.zomato) ? c.zomato : '', 'Order on Zomato')}${ln(/^https:/.test(c.swiggy) ? c.swiggy : '', 'Order on Swiggy')}${ln(/^https:/.test(c.maps_url) ? c.maps_url : '', 'Find us on Google Maps')}</section>`;
  drawItems();
}
let ft; $('#find').addEventListener('input', e => { clearTimeout(ft); ft = setTimeout(() => { query = e.target.value.trim().toLowerCase(); drawItems(); toMenuTop(); }, 140); });
const toMenuTop = () => { const y = $('#bar').offsetTop; if (scrollY > y) scrollTo(0, y); }; // new results always start at the top
const clearFind = () => { query = ''; $('#find').value = ''; drawItems(); };
// Jump straight to a section or an item. Two passes, because sections far away get their real height only once they are near the screen.
function goTo(id, item) {
  if (query) clearFind(); if (!$('#' + id) && vegOnly) { vegOnly = false; $('.vegb').setAttribute('aria-pressed', false); drawItems(); }
  const e = $('#' + id); if (!e) return; let n = 0; const hop = () => { e.scrollIntoView({ block: item ? 'center' : 'start' }); if (++n < 4) requestAnimationFrame(hop); else { const s = e.closest('.cat,.sp'); s && mark(s.id.slice(2)); if (item) { e.classList.add('hit'); setTimeout(() => e.classList.remove('hit'), 1600); } } }; hop();
}
let io, seen = new Map();
function spy() {
  if (!window.IntersectionObserver) return; io && io.disconnect(); seen.clear();
  io = new IntersectionObserver(es => { es.forEach(e => seen.set(e.target, e.isIntersecting)); const s = $$('.cat,.sp').find(x => seen.get(x)); if (s) mark(s.id.slice(2)); }, { rootMargin: '-80px 0px -70% 0px' });
  $$('.cat,.sp').forEach(s => io.observe(s));
}
function mark(id) { const b = $(`#rail button[data-id="${id}"]`); if (!b || b.classList.contains('on')) return; $$('#rail .on').forEach(x => x.classList.remove('on')); b.classList.add('on'); const r = $('#rail'); r.scrollTo({ top: b.offsetTop - r.clientHeight / 3, behavior: lite ? 'auto' : 'smooth' }); }
const steppers = () => $$('[data-step]').forEach(e => { const i = item(+e.dataset.step); if (!i) return; const h = step(i); if (e._h !== h) { e._h = h; e.innerHTML = h; } }) || $$('[data-quick]').forEach(e => { const i = item(+e.dataset.quick); if (!i) return; const h = quick(i); if (e._h !== h) { e._h = h; e.innerHTML = h; } });

// A photo that fails to load disappears instead of leaving a broken box.
document.addEventListener('error', e => { if (e.target.tagName === 'IMG') e.target.remove(); }, true);

// ---------- top, note, dock, cart bar ----------
const pickNo = () => st && st.pickup && (/(\d+)$/.exec(st.orders.length ? st.label : '') || [])[1];
function drawTop() {
  const w = $('#where'), c = M && M.cafe, pals = st ? st.guests.filter(g => !g.s) : []; let h;
  if (st && st.pickup) h = `<h1>${esc(st.label)}</h1><p>${pickNo() ? "Show this number at the counter when it's ready" : "Order here, then collect it when it's ready"}</p>`;
  else if (st) h = `<h1>${esc(st.label)}</h1><div class="people">${pals.slice(0, 6).map(g => av(g)).join('')}<span class="pc">${pals.length > 1 ? `${pals.length} people ordering` : pals.length ? 'Just you so far' : 'No guests yet'}</span></div>`;
  else if (info && info.label) h = `<h1>${esc(info.label)}</h1><div class="people"><button class="invite" style="margin:0" data-a="start">Start ordering</button></div>`;
  else h = `<h1>Chai, snacks and more</h1><p>Scan our QR code to order</p>`;
  if (w._h !== h) { w._h = h; w.innerHTML = h; }
  const n = $('#note'); let t = '';
  if (M) { const open = st ? st.open : M.open; t = !open ? `We're closed right now. Orders open ${T12(c.open)} to ${T12(c.close)}.` : M.till ? 'Our counter tablet is offline for a moment. Please order with our staff.' : on(c.paused) ? 'The kitchen has paused new orders for a few minutes.' : c.announcement || ''; }
  n.hidden = !t; n.textContent = t;
  const live = st && !st.closed, d = $('#dock'), b = $('#cartbar'), pb = $('#pals'), bb = $('#browse'); d.hidden = !live; pb.hidden = !live || st.pickup;
  if (!bb._d) { bb._d = 1; bb.innerHTML = `${ic('book')}<span>Browse menu</span>`; } bb.hidden = !M;
  const place = () => { document.body.classList.toggle('has-dock', !!live); document.body.classList.toggle('has-cart', !b.hidden); };
  if (!live) { b.hidden = true; return place(); }
  const ph = `${ic('addp')}<span class="t">Add friends</span>${pals.length > 1 ? `<span class="c">${pals.length}</span>` : ''}`; if (pb._h !== ph) { pb._h = ph; pb.innerHTML = ph; pb.setAttribute('aria-label', `Add friends to ${st.label}`); }
  const q = st.cart.reduce((a, x) => a + x.q, 0), act = st.orders.filter(o => ['new', 'accepted', 'ready'].includes(o.status)).length;
  const dh = [['cart', 'cart', st.pickup ? 'Cart' : 'Table cart', q], ['orders', 'bill', 'Orders & bill', act, 't'], ['call', 'bell', 'Call', st.reqs.length, 't']].map(x => `<button data-a="${x[0]}">${ic(x[1])}${x[2]}${x[3] ? `<span class="n ${x[4] || ''}">${x[3]}</span>` : ''}</button>`).join('');
  if (d._h !== dh) { d._h = dh; d.innerHTML = dh; }
  b.hidden = !q; if (q) { const bh = `<button class="row" style="width:100%;text-align:left" data-a="cart"><span class="grow"><b>${q} item${q > 1 ? 's' : ''}, ${inr(cartTotal())}</b><small>${new Set(st.cart.map(x => x.g)).size > 1 ? 'Shared by your table' : 'Not sent to the kitchen yet'}</small></span><span class="go">View cart</span></button>`; if (b._h !== bh) { b._h = bh; b.innerHTML = bh; b.classList.remove('pop'); b.offsetWidth; b.classList.add('pop'); } }
  place();
}
const cartTotal = () => st.cart.reduce((a, c) => a + c.q * priceOf(item(c.item), c.v, c.a), 0);

// ---------- live state ----------
// Every phone hears about a menu change at once, so each waits a moment of its own, and never loads it more than once in 2.5 seconds.
let menuT = 0, menuAt = 0; const menuSoon = () => { if (menuT) return; menuT = setTimeout(() => { menuT = 0; menuAt = Date.now(); loadMenu(); }, Math.max(Math.random() * 600, menuAt + 2500 - Date.now())); };
const net = live((topic, ev) => { if (topic === 'menu') { menuSoon(); if (tok) soon(); } else if (tok) soon(); });
let soonT; const soon = () => { clearTimeout(soonT); soonT = setTimeout(refresh, 120); };
async function refresh() {
  if (!tok || pend) return; const k = muts, r = await rpc('guest_state', { p_token: tok }, 1);
  if (pend || k !== muts) return; if (r.error === 'no_guest') return leave(); if (!r.error) apply(r);
}
function leave(quiet) { tok = null; st = null; last = null; stars = 0; store.set(TK, null); if (isOpen()) closeSheet(); net.set(['menu']); drawTop(); steppers(); boot(quiet === 'quiet'); }
const SAYP = { ready: 'Your order is ready. Please collect it', served: 'Collected. Enjoy!' };
// Pickup guests may have looked away, so ready also rings. Browsers allow it because they have tapped the page.
let ac; document.addEventListener('pointerdown', () => { try { ac = ac || new (window.AudioContext || window.webkitAudioContext)(); if (ac.state !== 'running') ac.resume(); } catch (e) {} });
const ring = () => { try { [[784, 0], [988, .18], [1175, .36], [784, .9], [988, 1.08], [1175, 1.26]].forEach(([f, d]) => { const o = ac.createOscillator(), g = ac.createGain(), t = ac.currentTime + d; o.frequency.value = f; g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(.6, t + .02); g.gain.exponentialRampToValueAtTime(.0001, t + .3); o.connect(g); g.connect(ac.destination); o.start(t); o.stop(t + .32); }); } catch (e) {} };
const SAY = { accepted: 'Your order is being made', ready: 'Your order is ready and on its way', served: 'Served. Enjoy!', cancelled: 'An order was cancelled' };
function apply(n) {
  const o = st; st = n;
  if (o && o.sid === n.sid) {
    for (const c of n.cart) if (c.g !== n.me) { const p = o.cart.find(x => x.id === c.id); if (!p || p.q < c.q) { const i = item(c.item); i && toast(`${guest(c.g).n} added ${i.n}`); break; } }
    for (const x of n.orders) { const p = o.orders.find(y => y.id === x.id); if (!p && x.by !== me().n) toast(`${x.by} sent the order to the kitchen`); if (p && p.status !== x.status && SAY[x.status] && !(x.status === 'cancelled' && x.staff === me().n)) { toast(n.pickup && SAYP[x.status] || SAY[x.status], x.status === 'cancelled'); if (n.pickup && x.status === 'ready') { ring(); if (!n.closed && !['cart', 'item'].includes(sheetCls())) openOrders(); } navigator.vibrate && x.status !== 'cancelled' && navigator.vibrate([80, 60, 80]); } }
    if (n.orders.some(x => x.late && !(o.orders.find(y => y.id === x.id) || {}).late)) { toast('Your order is waiting longer than usual. We\'ve alerted our staff again.'); navigator.vibrate && navigator.vibrate([80, 60, 80]); }
    const hadClaim = o.reqs.some(r => r.type === 'paid'); if (+n.bill.paid > +o.bill.paid) { toast('Payment received. Thank you!'); navigator.vibrate && navigator.vibrate(80); } else if (hadClaim && !n.closed && !n.reqs.some(r => r.type === 'paid')) toast("Our staff can't see your payment yet. Please show them your payment screen.", true);
    if (o.label !== n.label && !n.pickup) toast(`You've been moved to ${n.label}`);
  }
  if (M && M.till !== n.till) { M.till = n.till; drawTop(); if (sheetCls() === 'cart') drawCart(); }
  if (M && n.v !== M.v) loadMenu();
  if (n.stale) return leave(true); // an old visit: start fresh instead of showing last week's bill
  net.set(['menu', 's-' + n.sid]); drawTop(); steppers();
  if (n.closed) return thanks();
  const s = sheetCls(); if (s === 'cart') drawCart(); else if (s === 'orders') drawOrders(); else if (s === 'call' && document.activeElement.tagName !== 'TEXTAREA') drawCall();
}
// Every change goes through one queue so quick taps can't get out of order.
function mutate(guess, fn) {
  guess && guess(); muts++; pend++; drawTop(); steppers(); if (sheetCls() === 'cart') drawCart();
  return chain = chain.then(fn).catch(() => ({ error: 'net' })).then(r => { pend--; if (!r) return refresh(); if (r.error) { fail(r); if (!pend) refresh(); return r; } last = r; if (!pend) apply(r); return r; });
}
let last = null;
const line = (s, id, v, note, a, g = s.me) => s.cart.find(c => c.g === g && c.item === id && c.v === v && c.note === note && same(c.a, a));
function add(id, v = '', q = 1, note = '', a = []) {
  a = [...a].sort();
  mutate(() => { const l = line(st, id, v, note, a); l ? l.q = Math.min(20, l.q + q) : st.cart.push({ id: 'tmp' + Math.random(), g: st.me, item: id, v, a, note, q }); }, () => rpc('cart_add', { p_token: tok, p_item: id, p_variant: v, p_qty: q, p_note: note, p_addons: a }));
}
function setQty(l, q) {
  const { g, item: id, v, note, a } = l; mutate(() => { l.q = q; if (q < 1) st.cart = st.cart.filter(c => c !== l); }, () => { const real = String(l.id).startsWith('tmp') ? last && line(last, id, v, note, a, g) : l; return real ? rpc('cart_qty', { p_token: tok, p_line: real.id, p_qty: q }, 2) : null; });
}
const MSG = { net: 'No connection. Check your internet and try again.', sold_out: 'That just sold out.', paused: 'The kitchen has paused new orders for a few minutes.', shut: "We're closed right now, so the order wasn't sent.", till: 'Our counter tablet is offline for a moment. Please order and pay with our staff. Your cart is kept.', slow_down: 'That was a lot at once. Wait a minute and try again.', too_many: 'Too many at once. Give us a minute, or wave to our staff.', closed: 'This table has been closed.', too_late: 'The kitchen has already started on it. Please talk to our staff.', empty: 'Nothing to send yet.', cart_full: 'The cart is full. Send this order first.', bad_variant: 'That option is no longer available.' };
function fail(r) {
  if (r.error === 'no_guest') return leave(); if (r.error === 'closed') return refresh();
  if (r.error === 'geo_again') { after = after || 'cart'; return askPlace('again'); }
  toast(r.error === 'sold_out' && r.items ? `No longer available: ${r.items.join(', ')}. Remove to continue.` : MSG[r.error] || 'Something went wrong. Please try again.', true); if (r.error === 'sold_out') loadMenu();
}

// ---------- joining a table ----------
const locate = () => new Promise(ok => {
  if (!navigator.geolocation) return ok({ e: 'none' });
  const good = p => ok({ lat: p.coords.latitude, lng: p.coords.longitude, acc: p.coords.accuracy });
  navigator.geolocation.getCurrentPosition(good, e => e.code === 1 ? ok({ e: 'denied' }) : navigator.geolocation.getCurrentPosition(good, e2 => ok({ e: e2.code === 1 ? 'denied' : 'none' }), { enableHighAccuracy: false, timeout: 9000, maximumAge: 120000 }), { enableHighAccuracy: true, timeout: 9000, maximumAge: 60000 });
});
const mark0 = () => `<div class="hero">${window.TM_MARK}</div>`;
function welcome() {
  if (!info || !info.label) return;
  if (info.pickup) return sheet(`${mark0()}<div class="stack" style="text-align:center"><h2 class="sheet-h">Order for pickup</h2><p>Order here and you'll get a number. We'll tell you on this page when it's ready to collect.</p><button class="btn wide go" data-a="join">Start ordering</button>${on(M && M.cafe.geo_on) ? `<p class="muted" style="font-size:14.5px">We'll check your location once to confirm you're at the cafe.</p>` : ''}<button class="link" data-a="close">Just look at the menu</button></div>`, { cls: 'join' });
  const busy = info.busy && !invited;
  sheet(`${mark0()}<div class="stack" style="text-align:center"><h2 class="sheet-h">Welcome to ${esc(info.label)}</h2>${invited ? `<p>Your friends have started an order. Join in and add what you'd like.</p>` : busy ? '' : `<p>Order from your phone and we'll bring it over. Your friends can scan the same code and order with you.</p>`}
  ${busy ? codeForm() : `<button class="btn wide go" data-a="join">${invited ? 'Join the table' : 'Start ordering'}</button>`}${on(M && M.cafe.geo_on) ? `<p class="muted" style="font-size:14.5px">We'll check your location once to confirm you're at the cafe.</p>` : ''}<button class="link" data-a="close">Just look at the menu</button></div>`, { cls: 'join' });
}
const codeForm = err => `<p>Someone at this table is already ordering. Enter the table code from their phone to join them.</p><form id="cf" class="stack"><input class="code4" name="c" inputmode="numeric" pattern="[0-9]{4}" maxlength="4" autocomplete="off" required aria-label="Table code"><p class="err">${err || ''}</p><button class="btn wide go">Join the table</button></form><p class="muted" style="font-size:14.5px">Not your group? Ask our staff to clear the table for you.</p>`;
function askPlace(why, metres) {
  const T = { denied: ['Turn on location to order', `We only take orders at the cafe. Allow location for this site in your browser, then try again.`], none: ["We couldn't find your location", 'Make sure location is switched on in your phone, then try again.'], too_far: ['You seem to be away from the cafe', `Your phone says you're about ${metres > 1500 ? (metres / 1000).toFixed(1) + ' km' : metres + ' m'} away. Ordering only works at our cafe in Durgapur.`], again: ["Quick check that you're still here", "It's been a while, so we need to confirm you're at the cafe."] }[why] || ['Check your location', 'We only take orders at the cafe.'];
  sheet(`<h2 class="sheet-h">${T[0]}</h2><div class="stack"><p>${T[1]}</p><button class="btn wide go" data-a="${tok ? 'verify' : 'join'}">${ic('pin')} Check my location</button><form id="pf" class="stack"><label>At the cafe and it still won't work? Ask our staff for today's cafe code.<input class="code4" name="p" inputmode="numeric" maxlength="4" pattern="[0-9]{4}" autocomplete="off" required aria-label="Cafe code"></label><p class="err" id="pe"></p><button class="btn wide line">Use cafe code</button></form></div>`, { cls: 'place' });
}
const busyBtn = (b, t) => { if (b) { b.disabled = true; b.textContent = t; } };
let code = '';
async function join(b, extra = {}) {
  if (sending) return; sending = true; busyBtn(b, 'One moment');
  if (on(M && M.cafe.geo_on) && !pos && !extra.p_pass) { const p = await locate(); if (p.e) { sending = false; return askPlace(p.e); } pos = p; }
  const pass = extra.p_pass || null, r = await rpc('join_table', { p_table: TABLE, p_code: code || invited || null, p_name: store.get('tm:name'), p_lat: pos ? pos.lat : null, p_lng: pos ? pos.lng : null, p_acc: pos ? pos.acc : null, p_pass: pass });
  sending = false;
  if (r.token) { tok = r.token; store.set(TK, tok); invited = ''; code = ''; passKeep = null; history.replaceState(null, '', '/?t=' + TABLE); await refresh(); closeSheet(); toast(st && st.pickup ? "Add what you'd like, then place your order." : st && st.guests.length > 1 ? "You're in. Add what you'd like." : `You're at ${st ? st.label : 'the table'}. Add what you'd like.`); const a = after; after = null; if (typeof a === 'function') a(); return; }
  if (r.error === 'code_needed' || r.error === 'bad_code' || (r.error === 'wait' && !pass)) { passKeep = pass; const was = code || invited; invited = ''; code = ''; return sheet(`${mark0()}<div class="stack" style="text-align:center"><h2 class="sheet-h">Join ${esc(info.label)}</h2>${codeForm(r.error === 'wait' ? 'Too many tries. Wait 10 minutes or ask our staff.' : r.error === 'bad_code' && was ? "That code isn't right. Check the phone that started the order." : '')}</div>`, { cls: 'code' }); }
  if (r.error === 'too_far') { pos = null; return askPlace('too_far', r.metres); }
  if (r.error === 'geo_needed') return askPlace('none');
  if (r.error === 'bad_pass' || r.error === 'wait') { if (sheetCls() !== 'place') askPlace('none'); $('#pe').textContent = r.error === 'wait' ? 'Too many tries. Wait 10 minutes or ask our staff.' : "That code isn't right. It changes every day."; $$('.place button').forEach(x => x.disabled = false); return; }
  if (r.error === 'bad_table') { closeSheet(); return toast('This table code is no longer in use. Please ask our staff.', true); }
  closeSheet(); toast(r.error === 'full' ? (info && info.pickup ? 'Too many orders right now. Please ask our staff.' : 'This table is full.') : MSG[r.error] || 'Something went wrong. Please try again.', true);
}
let passKeep = null;
async function verify(b, pass) {
  busyBtn(b, 'Checking'); let p = {}; if (!pass) { p = await locate(); if (p.e) return askPlace(p.e); }
  const r = await rpc('verify_here', { p_token: tok, p_lat: p.lat || null, p_lng: p.lng || null, p_acc: p.acc || null, p_pass: pass || null });
  if (r.ok) { closeSheet(); toast('Thanks, you can carry on ordering.'); const a = after; after = null; if (a === 'cart') openCart(); return; }
  if (r.error === 'too_far') return askPlace('too_far', r.metres); askPlace('again'); $('#pe').textContent = r.error === 'wait' ? 'Too many tries. Wait 10 minutes or ask our staff.' : r.error === 'bad_pass' ? "That code isn't right. It changes every day." : MSG[r.error] || '';
}
document.addEventListener('submit', e => {
  e.preventDefault(); const f = e.target, b = $('button', f);
  if (f.id === 'cf') { code = f.c.value; join(b, passKeep ? { p_pass: passKeep } : {}); }
  if (f.id === 'pf') tok ? verify(b, f.p.value) : join(b, { p_pass: f.p.value });
  if (f.id === 'df') return saveDetails(f);
  if (f.id === 'nf') { const n = f.n.value.trim(); if (!n) return; store.set('tm:name', n); rpc('set_name', { p_token: tok, p_name: n }, 1).then(r => { if (r.error) return fail(r); refresh(); toast('Name saved'); }); closeSheet(); }
});
const need = f => { if (st && !st.closed) return f(); if (!TABLE || !info || info.error) return toast('Scan our QR code to order.'); after = f; welcome(); };

// ---------- sheets ----------
const QUICK = { drink: ['Less sugar', 'No sugar', 'Less ice'], food: ['Less spicy', 'Extra spicy', 'No onion'] };
function openItem(id) {
  const i = item(id); if (!i) return; const c = M.cats.find(x => x.id === i.c) || {}; const drink = /chai|coffee|shake|mojito|lassi|smoothie|chocolate/i.test(c.name);
  pick = { id, q: 1, b: i.v ? (vegOnly ? i.v.find(v => v.t === 'veg') : i.v[0]).n : '', c: {}, drink }; setV(i); const xs = addonsOf(i); pick.a = (want[id] || []).filter(n => xs.some(x => x.n === n));
  sheet(`<h2 class="sheet-h">${esc(i.n)}</h2><div class="stack"><p>${dot(i.t)} ${esc(i.d || '')}</p>${!i.t && !i.v ? '<p class="muted">Ask our staff if this is veg or non-veg.</p>' : ''}
  ${i.v ? `<div role="radiogroup" aria-label="Choose one">${i.v.filter(v => !vegOnly || v.t === 'veg').map(v => `<label class="opt"><input type="radio" name="v" value="${esc(v.n)}" ${v.n === pick.b ? 'checked' : ''}>${dot(v.t)} ${esc(v.n)}<b>${inr(v.p)}</b></label>`).join('')}</div>` : ''}${i.ch ? `<div id="chs">${choices(i)}</div>` : ''}
  ${xs.length && !i.off ? `<div role="group" aria-label="Add extras"><p><b>Add extras</b></p>${xs.map(x => `<label class="opt"><input type="checkbox" name="x" value="${esc(x.n)}" ${pick.a.includes(x.n) ? 'checked' : ''}>${esc(x.n)}<b>+ ${inr(x.p)}</b></label>`).join('')}</div>` : ''}
  ${i.off ? '<p class="err">Sold out today.</p>' : `<div class="chips">${QUICK[drink ? 'drink' : 'food'].filter(t => !(/ice/.test(t) && /^chai|hot/i.test(c.name))).map(t => `<button type="button" data-a="chip" data-t="${t}">${t}</button>`).join('')}</div><label>Note for the kitchen<input id="inote" maxlength="120" placeholder="Anything we should know?" autocomplete="off"></label></div><div class="foot-btn row"><span class="step big"><button data-a="pq" data-d="-1" aria-label="One less">${ic('minus')}</button><b id="pq">1</b><button data-a="pq" data-d="1" aria-label="One more">${ic('plus')}</button></span><button class="btn grow go" data-a="pickadd" id="pa"></button>`}</div>`, { cls: 'item' });
  drawPick(); $$('#sheet input[name=v]').forEach(r => r.addEventListener('change', () => { pick.b = r.value; if (i.ch) $('#chs').innerHTML = choices(i); setV(i); drawPick(); }));
  if (i.ch) $('#chs').addEventListener('change', e => { pick.c[e.target.dataset.l] = e.target.value; setV(i); drawPick(); });
  $$('#sheet input[name=x]').forEach(r => r.addEventListener('change', () => { pick.a = $$('#sheet input[name=x]:checked').map(x => x.value); drawPick(); }));
}
// The first choice is ready ticked, so a combo still goes in with one tap.
const got = g => g.o.includes(pick.c[g.l]) ? pick.c[g.l] : g.o[0];
const setV = i => { pick.v = [pick.b, ...groupsOf(i, pick.b).map(got)].filter(Boolean).join(', '); };
const choices = i => groupsOf(i, pick.b).map((g, k) => `<div role="radiogroup" aria-label="${esc(g.l)}"><p><b>${esc(g.l)}</b></p>${g.o.map(o => `<label class="opt"><input type="radio" name="c${k}" data-l="${esc(g.l)}" value="${esc(o)}" ${o === got(g) ? 'checked' : ''}>${esc(o)}</label>`).join('')}</div>`).join('');
const drawPick = () => { const b = $('#pa'); if (b) { b.textContent = `Add for ${inr(pick.q * priceOf(item(pick.id), pick.v, pick.a))}`; $('#pq').textContent = pick.q; } };
const openCart = () => { sheet('', { cls: 'cart' }); drawCart(); };
function drawCart() {
  const n = $('#onote'); if (n) orderNote = n.value; const foc = n && document.activeElement === n, sel = foc && n.selectionStart;
  if (!st.cart.length) return sheet(`<h2 class="sheet-h">${st.pickup ? 'Your cart' : 'Table cart'}</h2><div class="stack"><p>${st.pickup ? 'Nothing here yet. Add something from the menu.' : `Nothing here yet. Whatever anyone at ${esc(st.label)} adds shows up here, so you can send it as one order.`}</p><button class="btn wide" data-a="close">Browse the menu</button></div>`, { cls: 'cart' });
  const by = st.guests.filter(g => st.cart.some(c => c.g === g.id)), multi = !st.pickup && st.guests.filter(g => !g.s).length > 1;
  const can = st.open && !on(M.cafe.paused) && !M.till || me().s;
  sheet(`<h2 class="sheet-h">${st.pickup ? 'Your cart' : 'Table cart'}</h2>${by.map(g => `${multi ? `<p class="who">${av(g, 's')} ${esc(g.n)}${g.id === st.me ? ' (you)' : ''}</p>` : ''}${st.cart.filter(c => c.g === g.id).map(c => { const i = item(c.item), gone = !valid(c); return `<div class="line ${gone ? 'gone' : ''}"><div class="grow"><p class="nm">${i ? esc(i.n) : 'Item removed from the menu'}</p><small>${[esc(c.v), extras(c), esc(c.note)].filter(Boolean).join(', ')}${gone ? ' No longer available. Remove to continue.' : ''}</small></div><span class="step"><button data-a="lq" data-id="${c.id}" data-d="-1" aria-label="One less">${ic('minus')}</button><b>${c.q}</b><button data-a="lq" data-id="${c.id}" data-d="1" aria-label="One more">${ic('plus')}</button></span><span class="amt">${inr(c.q * priceOf(i, c.v, c.a))}</span></div>`; }).join('')}`).join('')}
  <div class="stack" style="margin-top:16px"><label>Instructions for the whole order<textarea id="onote" rows="2" maxlength="300" placeholder="For example: serve the chai first">${esc(orderNote)}</textarea></label><div class="sum tot"><span>Total</span><span>${inr(cartTotal())}</span></div>${+M.cafe.tax_pct > 0 ? `<p class="muted">${esc(M.cafe.tax_label || 'Tax')} is added on the final bill.</p>` : ''}${st.cust && askOn() ? `<p class="billto">Bill for <b>${esc(st.cust.n)}</b>${st.cust.p ? ', mobile number added' : ''} <button class="link" data-a="details">Change</button></p>` : ''}</div>
  <div class="foot-btn"><button class="btn wide go" data-a="place" ${can && !sending ? '' : 'disabled'}>${sending ? 'Sending' : !st.open && !me().s ? "We're closed right now" : M.till && !me().s ? 'Please order with our staff' : on(M.cafe.paused) && !me().s ? 'Kitchen has paused orders' : 'Place order'}</button></div>`, { cls: 'cart' });
  if (foc) { const m = $('#onote'); m.focus(); m.setSelectionRange(sel, sel); }
}
// Asked once per visit, right before the first order. The name is needed, the number is up to the guest.
const askOn = () => ['phone', 'name'].includes(M.cafe.ask_details);
function details(edit) {
  const n = $('#onote'); if (n) orderNote = n.value;
  const c = st.cust, mine = me().n, nm = c ? c.n : store.get('tm:name') || (/^Guest \d+$/.test(mine) ? '' : mine), num = M.cafe.ask_details === 'phone', had = !!(c && c.p), ph = had ? '' : store.get('tm:phone') || '';
  sheet(`<h2 class="sheet-h">${edit ? 'Name for the bill' : 'Who is this order for?'}</h2><form id="df" class="stack" novalidate data-edit="${edit ? 1 : ''}" data-had="${had ? 1 : ''}"><label>Your name<input name="n" maxlength="40" value="${esc(nm)}" autocomplete="name" autocapitalize="words" enterkeyhint="${num ? 'next' : 'go'}"></label>
  ${num ? `<label>Mobile number (optional)<span class="ph91"><span>+91</span><input name="p" type="tel" inputmode="numeric" maxlength="16" value="${esc(ph)}" autocomplete="tel-national" placeholder="${had ? 'Already added' : '10 digits'}" enterkeyhint="go"></span></label>` : ''}
  <p class="why">We collect these details to prepare a proper bill for your order.${num ? ' Your number is visible only to our staff and is deleted from this app after 30 days.' : ''}</p>
  <p class="err" id="de" role="alert"></p><button class="btn wide go">${edit ? 'Save' : 'Place order'}</button><button type="button" class="link" data-a="cart">Back to cart</button></form>`, { cls: 'who1' });
  const i = $('#df [name=n]'); if (!i.value) i.focus();
}
async function saveDetails(f) {
  if (sending) return; const b = $('button', f), n = f.n.value.trim().replace(/\s+/g, ' '), raw = f.p ? f.p.value.trim() : '', d = raw.replace(/\D/g, '').replace(/^(0|91|0091)(?=[6-9]\d{9}$)/, ''), bad = (t, i) => { $('#de').textContent = t; i.focus(); };
  if (!n) return bad('Please enter your name.', f.n); if (raw && !/^[6-9]\d{9}$/.test(d)) return bad("That number doesn't look right. Enter 10 digits, or leave it empty.", f.p);
  $('#de').textContent = ''; const was = b.textContent; b.disabled = true; b.textContent = 'One moment'; sending = true; muts++;
  const r = await rpc('set_details', { p_token: tok, p_name: n, p_phone: f.p && (d || !f.dataset.had) ? d : null }, 3); sending = false; muts++;
  if (r.error) { b.disabled = false; b.textContent = was; if (r.error === 'net') return $('#de').textContent = MSG.net; return fail(r); }
  store.set('tm:name', n.slice(0, 20)); if (f.p && !(f.dataset.had && !d)) store.set('tm:phone', d || null);
  apply(r); if (sheetCls() !== 'who1') return; openCart(); f.dataset.edit ? toast('Saved') : place();
}
async function place() {
  if (sending) return; if (askOn() && !st.cust && !me().s && st.cart.length) return details();
  sending = true; const n = $('#onote'); if (n) orderNote = n.value; drawCart(); await chain;
  reqId = reqId || Date.now().toString(36) + Math.random().toString(36).slice(2, 10); // same id on every retry, so an order can never be sent twice
  const r = await rpc('place_order', { p_token: tok, p_req: reqId, p_note: orderNote }, 3); sending = false;
  if (r.error) { if (r.error !== 'net') reqId = null; if (sheetCls() === 'cart') drawCart(); if (r.error === 'geo_again') after = 'cart'; if (r.error === 'details') { await loadMenu(); return details(); } return fail(r); }
  reqId = null; orderNote = ''; const t = $('#onote'); if (t) t.value = ''; muts++; apply(r); openOrders(); toast('Order sent to the kitchen');
}
const cup = s => { const y = { new: 480, accepted: 420, ready: 365, served: 330 }[s]; return `<span class="fill"><svg viewBox="140 20 600 545" aria-hidden="true"><defs><clipPath id="bowl"><path d="M178 335C195 470 262 540 362 542C470 540 540 450 562 335Z"/></clipPath></defs><g clip-path="url(#bowl)"><rect class="tea" x="150" y="${y}" width="430" height="240" fill="#C9783A"/></g>${window.TM_MARK.replace(/^<svg[^>]*>|<\/svg>$/g, '')}</svg></span>`; };
const STAT = { new: ['Sent', 'Waiting for our staff to confirm'], accepted: ['Being made', 'The kitchen is on it'], ready: ['Ready', 'On its way to you'], served: ['Served', 'Enjoy!'], cancelled: ['Cancelled', ''] };
const STATP = { ready: ['Ready to collect', 'Come to the counter and show your number'], served: ['Collected', 'Enjoy!'] }, stat = s => st.pickup && STATP[s] || STAT[s];
const openOrders = () => { sheet('', { cls: 'orders' }); drawOrders(); };
const reqOf = t => st.reqs.find(r => r.type === t);
// Paying. Only our staff can see that money came, so they confirm every part. The guest can give some in cash or by card: that part is
// collected at the table, and the UPI code always shows what is left after it.
let payOpen = false, payQr = {};
const claims = () => st.reqs.filter(r => r.type === 'paid'), HOW = { cash: 'in cash', card: 'by card', upi: 'by UPI' }, r2 = n => Math.round(n * 100) / 100;
const upiPart = () => r2(Math.max(0, +st.bill.due - claims().filter(r => r.pm !== 'upi').reduce((a, r) => a + +r.amount, 0)));
function payBox(act) {
  const b = st.bill, c = M.cafe, due = +b.due, cl = claims(), hand = cl.filter(r => r.pm !== 'upi'), claim = cl.find(r => r.pm === 'upi'), part = upiPart(), link = payLink(c, part || due, st.label), wait = st.orders.some(o => o.status === 'new');
  const got = +b.paid > 0 ? `${(b.got || []).map(p => `<div class="sum"><span>Paid ${HOW[p.m]}</span><span>- ${inr(p.a)}</span></div>`).join('')}<div class="sum tot"><span>Left to pay</span><span>${inr(due)}</span></div>` : '';
  if (!(b.total > 0)) return ''; if (due <= 0) return `${got}<p class="okp"><b>Payment received. Thank you!</b></p>`;
  let h = '';
  if (hand.length) h += `<div class="okp"><p><b>${hand.map(r => `${inr(r.amount)} ${HOW[r.pm]}`).join(' and ')}</b><br>${st.pickup ? 'Please pay this at the counter.' : 'Our staff will collect this at your table.'}</p>${claim ? '' : '<button class="link" data-a="splitp">Change how you pay</button>'}</div>`;
  if (claim) return `${got}${h}<p class="okp"><b>We're checking your payment of ${inr(claim.amount)} by UPI.</b><br>Please keep your payment screen ready to show our staff.</p>`;
  if (!part) return got + h;
  // A shop's printed counter QR (its reference starts with STQ) is only accepted when scanned. UPI apps refuse it when a website opens them, so those guests get the QR first and no button that fails. An admin can switch the button on once the bank allows it.
  const only = c.upi_btn !== 'on' && /^STQ/i.test((upi(c) || {}).tr || ''), show = only || payOpen;
  if (link && !wait) { if (show && !payQr[link]) qrSvg(link).then(s => { payQr = { [link]: s }; if (sheetCls() === 'orders') drawOrders(); }).catch(() => {});
    const qr = payQr[link] || '<div style="height:220px"></div>', done = `<button class="btn wide line" data-a="saypaid">I've paid ${inr(part)}, tell the staff</button>`;
    h += only ? `<div class="pqr"><h3>Pay ${inr(part)} by UPI</h3>${qr}<p class="muted">${esc(c.upi_name || c.name)}</p><button class="btn wide go" data-a="saveqr">Save QR code</button><ol class="pst"><li>Save the QR code to this phone.</li><li>Open your UPI app and tap Scan.</li><li>Choose the picture from your gallery and pay.</li></ol><p class="muted">Or let a friend scan it from your screen.</p></div>${done}`
      : `<a class="btn wide go" href="${esc(link)}">Pay ${inr(part)} by UPI</a>${done}<button class="link" data-a="payqr" aria-expanded="${payOpen}">${payOpen ? 'Hide the QR code' : 'App not opening? Use a QR code'}</button>${payOpen ? `<div class="pqr">${qr}<p><b>${inr(part)}</b> to ${esc(c.upi_name || c.name)}</p><p class="muted">A friend can scan this. On this phone, save it, then open it from the gallery in your UPI app.</p><button class="btn sm line" data-a="saveqr">Save QR code</button> <button class="btn sm line" data-a="copyupi">Copy UPI ID</button></div>` : ''}`; }
  else if (link) h += '<p class="muted">You can pay here as soon as we accept your order.</p>';
  const split = wait || hand.length ? '' : `<button class="btn wide line" data-a="splitp">Split between ${link ? 'UPI, cash and card' : 'cash and card'}</button>`;
  const ask = hand.length ? '' : st.pickup ? `<p>${link ? 'Or pay' : '<b>Pay'} at the counter when you collect.${link ? '' : '</b>'}</p>` : reqOf('bill') ? `<p><b>We're bringing your bill.</b> ${esc(reqOf('bill').note)}</p>` : `<p>${link ? 'Or pay our staff at the table:' : `Ready to pay? Pick how, and we'll bring the bill.${act ? ' Some items are still on the way.' : ''}`}</p><div class="chips">${(link ? ['Cash', 'Card'] : ['UPI', 'Cash', 'Card']).map(p => `<button data-a="bill" data-p="${p}">${p}</button>`).join('')}</div>`;
  return got + h + split + ask;
}
// Splitting: the guest types the cash and card parts, and the rest is for UPI.
function splitPay() {
  const c = M.cafe, due = +st.bill.due, link = !!payLink(c, due, st.label), old = claims().filter(r => r.pm !== 'upi'), v = m => { const r = old.find(x => x.pm === m); return r ? +r.amount : ''; };
  const row = (m, l) => `<div class="spr"><label for="sp-${m}">${l}</label><span>₹</span><input id="sp-${m}" data-m="${m}" inputmode="decimal" maxlength="9" placeholder="0" autocomplete="off" value="${v(m)}"></div>`;
  sheet(`<h2 class="sheet-h">Split the payment</h2><form id="spf" class="stack" novalidate><div class="sum tot"><span>To pay</span><span>${inr(due)}</span></div>${row('cash', 'Cash')}${row('card', 'Card')}<div class="spr"><b>${link ? 'UPI, the rest' : 'Left over'}</b><b id="spu"></b></div><p class="err" id="spe" role="alert"></p><button class="btn wide" id="spb">Pay this way</button>${old.length ? '<button type="button" class="btn wide line" data-a="nosplit">Pay all of it by UPI instead</button>' : ''}<button type="button" class="link" data-a="orders">Back to the bill</button></form>`, { cls: 'splitp' });
  const num = e => r2(+String(e.value).replace(/[^\d.]/g, '') || 0), read = () => $$('#spf input').map(e => ({ m: e.dataset.m, a: num(e) })).filter(p => p.a > 0);
  const calc = () => { const rest = r2(due - read().reduce((a, p) => a + p.a, 0)); $('#spu').textContent = rest < 0 ? `${inr(-rest)} too much` : inr(rest); $('#spu').className = rest < 0 || (!link && rest) ? 'err' : ''; $('#spe').textContent = ''; return rest; }; calc();
  $('#spf').oninput = calc; $('#spf').onsubmit = async e => { e.preventDefault(); const p = read(), rest = calc(), bad = t => $('#spe').textContent = t; if (!p.length) return bad('Type how much you will pay in cash or by card.'); if (rest < 0) return bad(`That is more than the bill. You have ${inr(due)} to pay.`); if (!link && rest) return bad('The parts must add up to the whole bill.'); planPay(p, $('#spb')); };
}
async function planPay(p, b) {
  b.disabled = true; muts++; const r = await rpc('pay_split', { p_token: tok, p_parts: p }, 1); muts++;
  if (r.error) { b.disabled = false; const t = { not_accepted: 'Please wait until we accept your last order.', upi_waiting: 'We are still checking your UPI payment. Please wait a moment.', too_much: `The bill is now ${inr(r.due)}. Please check the amounts.` }[r.error]; if (!t) return fail(r); if (r.error !== 'not_accepted') refresh(); return $('#spe') ? $('#spe').textContent = t : toast(t, true); }
  apply(r); openOrders(); toast(p.length ? 'Our staff have been told' : 'You can pay all of it by UPI');
}
// The QR as a picture with the amount under it. iPhones only put it in Photos through the share sheet.
async function saveQr() {
  const c = M.cafe, v = Object.values(payQr)[0], due = inr(upiPart()), i = new Image(), z = 720; if (!v) throw new Error('qr');
  i.src = 'data:image/svg+xml,' + encodeURIComponent(v.replace('<svg', `<svg xmlns="http://www.w3.org/2000/svg" width="${z}" height="${z}"`)); await i.decode();
  const k = document.createElement('canvas'); k.width = 800; k.height = 940; const g = k.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, 800, 940); g.drawImage(i, 40, 30, z, z); g.fillStyle = '#000'; g.textAlign = 'center'; g.font = '700 64px Outfit, sans-serif'; g.fillText(due, 400, 825); g.font = '500 36px Outfit, sans-serif'; g.fillText(c.upi_name || c.name || '', 400, 885);
  const blob = await new Promise(r => k.toBlob(r, 'image/png')), name = 'TeaMax-pay.png';
  if (/iPhone|iPad|Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1 && navigator.canShare) { const f = new File([blob], name, { type: 'image/png' }); if (navigator.canShare({ files: [f] })) return navigator.share({ files: [f] }); }
  const u = URL.createObjectURL(blob), a = document.createElement('a'); a.href = u; a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 60000); toast('QR code saved. Open it in your UPI app.');
}
// The first tap on Cancel is remembered for 15 seconds, also when the list is drawn again in between.
let asked = null; const sure = id => asked && asked.id === +id && Date.now() - asked.at < 15000;
function drawOrders() {
  if (!st.orders.length) return sheet(`<h2 class="sheet-h">Orders and bill</h2><div class="stack"><p>You haven't ordered yet. Once you do, you can follow it here.</p><button class="btn wide" data-a="close">Browse the menu</button></div>`, { cls: 'orders' });
  const b = st.bill, by = {}; st.orders.forEach(o => o.status !== 'cancelled' && o.items.forEach(i => { if (i.s !== 'cancelled') by[i.who] = (by[i.who] || 0) + i.p * i.q; }));
  const ppl = Object.keys(by), act = st.orders.some(o => ['new', 'accepted', 'ready'].includes(o.status)), n = Math.max(1, st.guests.filter(g => !g.s).length), c = M.cafe;
  const rdy = st.orders.some(o => o.status === 'ready'), pn = pickNo();
  sheet(`<h2 class="sheet-h">Orders and bill</h2>${pn ? `<div class="pno ${rdy ? 'rdy' : ''}"><p>Your pickup number</p><b>${pn}</b><p>${rdy ? 'Ready! Please collect it from the counter.' : act ? "Keep this page open. We'll ring here when it's ready." : 'All done.'}</p></div>` : ''}${st.orders.map(o => `<div class="ord"><div class="hd">${o.status === 'cancelled' ? '' : cup(o.status)}<div class="grow"><h3>${stat(o.status)[0]}</h3><p>${esc(o.status === 'cancelled' ? o.reason || '' : o.late ? 'This is taking longer than usual' : stat(o.status)[1])}</p><p class="muted" style="font-size:14px">Order ${o.n}, ${clock(o.at)}</p></div></div><ul>${o.items.map(i => `<li><span>${i.q} ×</span><span class="grow">${i.s === 'cancelled' ? `<s>${esc(i.name)}</s> not available` : esc(i.name)}${i.v ? ` (${esc(i.v)})` : ''}${i.a && i.a.length ? `<br><small class="muted">${extras(i)}</small>` : ''}${i.note ? `<br><small class="muted">${esc(i.note)}</small>` : ''}</span><span>${i.s === 'cancelled' ? '' : inr(i.p * i.q)}</span></li>`).join('')}</ul>${o.note ? `<p class="muted" style="margin-top:8px">“${esc(o.note)}”</p>` : ''}${o.late ? `<div class="ltb"><p><b>Nobody has accepted this yet.</b> We've alerted our staff again. If no one comes, please tell someone at the counter${c.phone ? ' or call us' : ''}.</p>${c.phone ? `<a class="btn sm line" href="tel:+91${esc(c.phone)}">Call the cafe</a>` : ''}</div>` : ''}<div class="row" style="margin-top:8px">${o.status === 'new' ? `<button class="link" data-a="cancel" data-id="${o.id}">${sure(o.id) ? 'Tap again to cancel' : 'Cancel order'}</button>` : `<button class="link" data-a="again" data-id="${o.id}">Order again</button>`}</div></div>`).join('')}
  <div style="margin-top:20px"><h3 style="font-size:22px">Bill so far</h3><div class="sum"><span>Items</span><span>${inr(b.sub)}</span></div>${+b.tax ? `<div class="sum"><span>${esc(c.tax_label || 'Tax')} ${+b.tax_pct}%</span><span>${inr(b.tax)}</span></div>` : ''}<div class="sum tot"><span>Total</span><span>${inr(b.total)}</span></div>
  ${b.total > 0 && ppl.length > 1 ? `<details style="margin:10px 0"><summary class="link">Split the bill</summary>${ppl.map(p => `<div class="sum"><span>${esc(p)}'s items</span><span>${inr(b.sub ? Math.round(by[p] / b.sub * b.total) : 0)}</span></div>`).join('')}<div class="sum muted"><span>Or equally between ${n}</span><span>${inr(Math.ceil(b.total / n))} each</span></div></details>` : ''}</div>
  <div class="stack" style="margin-top:14px">${payBox(act)}</div>`, { cls: 'orders' });
}
const openCall = () => { sheet('', { cls: 'call' }); drawCall(); };
function drawCall() {
  const I = st.pickup ? { waiter: 'bell', cutlery: 'fork' } : { waiter: 'bell', water: 'water', cutlery: 'fork', clean: 'clean' };
  sheet(`<h2 class="sheet-h">What do you need?</h2><div class="stack"><div class="ask">${Object.keys(I).map(t => `<button data-a="ask" data-t="${t}" class="${reqOf(t) ? 'on' : ''}">${ic(reqOf(t) ? 'check' : I[t])}<span>${LABEL[t]}${reqOf(t) ? '<br><small>We\'ve been told. Coming!</small>' : ''}</span></button>`).join('')}</div><label>Something else<textarea id="askn" rows="2" maxlength="200" placeholder="Tell us what you need"></textarea></label><button class="btn wide" data-a="askn">Send to staff</button>${st.reqs.filter(r => r.type === 'other').map(r => `<p class="muted">Sent: “${esc(r.note)}”</p>`).join('')}</div>`, { cls: 'call' });
}
async function ask(t, note = '') { muts++; const r = await rpc('ask', { p_token: tok, p_type: t, p_note: note }, 1); if (r.error) { if (r.error === 'geo_again') after = null; return fail(r); } muts++; document.activeElement && document.activeElement.blur(); apply(r); toast('Our staff have been told'); }
async function invite() {
  const url = `${location.origin}/?t=${st.tcode}&c=${st.code}`;
  sheet(`<h2 class="sheet-h">Order together</h2><div class="stack"><p>Friends can scan this, or scan the code on the table and enter the table code below.</p><div id="iq" style="min-height:200px"></div><p class="bigcode" aria-label="Table code">${esc(st.code)}</p>${navigator.share ? `<button class="btn wide" data-a="share" data-u="${esc(url)}">Send link to a friend</button>` : ''}<form id="nf"><label>Your name, so friends know who added what (optional)<span class="row" style="margin-top:5px"><input name="n" maxlength="20" value="${esc(me().n)}" autocomplete="given-name"><button class="btn line">Save</button></span></label></form></div>`, { cls: 'inv' });
  try { const s = await qrSvg(url); $('#iq') && ($('#iq').innerHTML = s); } catch (e) {}
}
// The whole menu at a glance: groups, their sections, and the items inside each one.
function openBrowse() {
  const cur = ($('#rail .on') || { dataset: {} }).dataset.id, sp = M.items.filter(i => i.sp), sec = (o, its) => ({ ...o, on: String(o.id) === cur, count: `${its.length} item${its.length > 1 ? 's' : ''}`, items: its.map(i => `<li><button data-a="toitem" data-id="${i.id}" ${i.off ? 'class="off"' : ''}>${dot(i.t)}${i.v ? dot('veg') + dot('nonveg') : ''}<span>${esc(i.n)}</span><b>${i.off ? 'Sold out' : pr(i)}</b></button></li>`).join('') });
  const secs = M.cats.map(c => [c, M.items.filter(i => i.c === c.id && (!vegOnly || isVeg(i)))]).filter(x => x[1].length).map(([c, its]) => sec({ id: c.id, name: c.name, group: c.g, pic: c.img, color: c.color }, its));
  browse((sp.length ? [sec({ id: 'sp', name: 'Specials', color: 'var(--ink)', top: true }, sp)] : []).concat(secs), `Tap a section to go there, or the arrow to see what's in it.${vegOnly ? ' Showing veg only.' : ''}`);
}
function thanks() {
  if (sheetCls() === 'thanks') return; const c = M.cafe, some = st.orders.some(o => o.status !== 'cancelled'), ig = (c.instagram || '').replace(/^@/, ''); $('#cartbar').hidden = true; $('#dock').hidden = true;
  const b = st.bill, gr = /^https:/.test(c.review_url || '') ? c.review_url : '';
  sheet(`${mark0()}<div class="stack"><div style="text-align:center"><h2 class="sheet-h">${some ? 'Thank you for coming!' : st.pickup ? 'This order has been closed' : 'This table has been closed'}</h2>${some ? '' : '<p>Scan the QR code again to start a new order.</p>'}</div>
  ${some ? `<div class="total"><div class="sum"><span>Items</span><span>${inr(b.sub)}</span></div>${+b.discount ? `<div class="sum"><span>Discount</span><span>- ${inr(b.discount)}</span></div>` : ''}${+b.tax ? `<div class="sum"><span>${esc(c.tax_label || 'Tax')} ${+b.tax_pct}%</span><span>${inr(b.tax)}</span></div>` : ''}<div class="sum tot"><span>${{ cash: 'Paid in cash', upi: 'Paid by UPI', card: 'Paid by card', split: 'Paid by ' + (st.pays || []).map(p => `${{ cash: 'cash', upi: 'UPI', card: 'card' }[p.m]} ${inr(p.a)}`).join(' and ') }[st.pay] || { free: 'On the house', unpaid: 'Still to pay' }[st.pay] || 'Total'}</span><span>${inr(b.total)}</span></div></div>
  ${gr ? `<a class="btn wide go rev" target="_blank" rel="noopener" href="${esc(gr)}">${ic('star')} Review us on Google</a>` : ''}<div id="rate" class="stack" style="text-align:center">${st.rated ? '' : rateHtml()}</div>` : ''}
  <div style="text-align:center">${ig ? `<a class="link" target="_blank" rel="noopener" href="https://instagram.com/${encodeURIComponent(ig)}">Follow @${esc(ig)} on Instagram</a><br>` : ''}<button class="link" data-a="done">Done</button></div></div>`, { cls: 'thanks', lock: true });
}
const rateHtml = () => `<p><b>Or tell us privately. How was it?</b></p><div class="stars">${[1, 2, 3, 4, 5].map(n => `<button data-a="star" data-n="${n}" class="${n <= stars ? 'on' : ''}" aria-label="${n} star${n > 1 ? 's' : ''}">${ic('star')}</button>`).join('')}</div>${stars ? `<textarea id="rc" rows="2" maxlength="500" placeholder="Anything you'd like to tell us?" aria-label="Your comment"></textarea><button class="btn wide" data-a="rate">Send feedback</button>` : ''}`;

actions({
  reload: loadMenu, start: welcome, join: (d, b) => join(b), verify: (d, b) => verify(b),
  open: d => openItem(+d.id), veg: (d, b) => { vegOnly = !vegOnly; b.setAttribute('aria-pressed', vegOnly); drawItems(); toMenuTop(); },
  jump: d => { closeSheet(); goTo('c-' + d.id); }, toitem: d => { closeSheet(); goTo('i-' + d.id, true); }, browse: openBrowse,
  fold,
  add: d => { const i = item(+d.id); if (!i) return;     // + on something already in the cart adds one more of the same, with its note and add-ons
    const ls = st ? st.cart.filter(c => c.item === i.id && c.g === st.me) : []; if (ls.length === 1 && valid(ls[0])) return ls[0].q < 20 && setQty(ls[0], ls[0].q + 1); if (ls.length > 1) return openCart(); if (i.v || i.ch) return openItem(i.id); need(() => { const a = (want[i.id] || []).filter(n => addonsOf(i).some(x => x.n === n)); delete want[i.id]; add(i.id, '', 1, '', a); }); },
  qx: d => { const i = item(+d.id), ls = mine(i), flip = a => a.includes(d.x) ? a.filter(n => n !== d.x) : [...a, d.x].sort(); if (ls.length > 1) return openCart();
    if (!ls.length) { want[i.id] = flip(want[i.id] || []); return steppers(); }
    const l = ls[0], { q, note } = l, a = flip(l.a || []); setQty(l, 0); add(i.id, l.v || '', q, note || '', a); toast(a.includes(d.x) ? `${d.x} added` : `${d.x} removed`); },
  less: d => { const ls = st.cart.filter(c => c.item === +d.id && c.g === st.me); if (ls.length > 1) return openCart(); if (ls[0]) setQty(ls[0], ls[0].q - 1); },
  lq: d => { const l = st.cart.find(c => String(c.id) === d.id); if (l) setQty(l, Math.min(20, l.q + +d.d)); },
  pq: d => { pick.q = Math.max(1, Math.min(20, pick.q + +d.d)); drawPick(); },
  chip: (d, b) => { b.classList.toggle('on'); const t = $('#inote'), a = t.value.split(',').map(x => x.trim()).filter(Boolean), k = a.indexOf(d.t); k < 0 ? a.push(d.t) : a.splice(k, 1); t.value = a.join(', '); },
  pickadd: () => { const p = { ...pick, note: $('#inote').value.trim() }; closeSheet(); need(() => { delete want[p.id]; add(p.id, p.v, p.q, p.note, p.a); toast(`${item(p.id).n} added`); }); },
  cart: openCart, orders: openOrders, call: openCall, place, details: () => details(true),
  cancel: async (d, b) => { if (!sure(d.id)) { asked = { id: +d.id, at: Date.now() }; b.textContent = 'Tap again to cancel'; return; } b.disabled = true; muts++; const r = await rpc('cancel_order', { p_token: tok, p_order: +d.id }, 1); if (r.error) { fail(r); return refresh(); } muts++; apply(r); toast('Order cancelled'); },
  again: d => { const o = st.orders.find(x => x.id === +d.id); let n = 0; o.items.forEach(i => { const m = item(i.item); if (m && valid({ item: i.item, v: i.v, a: i.a }) && i.s !== 'cancelled') { add(i.item, i.v, i.q, i.note, i.a || []); n++; } }); n ? openCart() : toast('Those items are not available right now.', true); },
  payqr: () => { payOpen = !payOpen; drawOrders(); },
  splitp: () => splitPay(), nosplit: (d, b) => planPay([], b),
  saypaid: async (d, b) => { b.disabled = true; muts++; const r = await rpc('say_paid', { p_token: tok }, 1); muts++; if (r.error) { b.disabled = false; return r.error === 'not_accepted' ? toast('Please wait until we accept your last order.', true) : fail(r); } apply(r); toast('Our staff will check and confirm'); },
  saveqr: async (d, b) => { b.disabled = true; try { await saveQr(); } catch (e) { if (e.name !== 'AbortError') toast('That did not work. Take a screenshot of the QR code instead.', true); } b.disabled = false; },
  copyupi: async () => { const id = upi(M.cafe).pa; try { await navigator.clipboard.writeText(id); toast('UPI ID copied'); } catch (e) { sheet(`<h2 class="sheet-h">UPI ID</h2><p style="user-select:all;-webkit-user-select:all;overflow-wrap:anywhere"><b>${esc(id)}</b></p>`, { cls: 'uid' }); } },
  bill: d => ask('bill', 'Paying by ' + d.p), ask: d => reqOf(d.t) ? toast('We already know. Coming!') : ask(d.t), askn: () => { const v = $('#askn').value.trim(); v ? ask('other', v) : $('#askn').focus(); },
  invite, share: d => navigator.share({ title: 'TeaMax Cafe', text: `Join ${st.label} at TeaMax Cafe`, url: d.u }).catch(() => {}),
  star: d => { const v = $('#rc') ? $('#rc').value : ''; stars = +d.n; $('#rate').innerHTML = rateHtml(); $('#rc').value = v; },
  rate: async (d, b) => { b.disabled = true; const r = await rpc('rate', { p_token: tok, p_rating: stars, p_comment: $('#rc').value }, 1); if (r.error) { b.disabled = false; return toast(MSG.net, true); } $('#rate').innerHTML = '<p><b>Thank you, that helps us.</b></p>'; },
  done: () => leave('quiet'),
});

async function boot(quiet) {
  if (!TABLE) return; info = await rpc('table_info', { p_table: TABLE }, 3);
  if (info.error) { if (info.error === 'bad_table') toast("This QR code isn't in use any more. Please ask our staff.", true); drawTop(); return; }
  drawTop(); if (!tok && !quiet) welcome();
}
if (M) { drawMenu(); drawTop(); }
net.set(['menu']); net.start();
const ready = loadMenu();
if (tok) rpc('guest_state', { p_token: tok }, 3).then(async r => { if (r.error === 'no_guest') return leave(); if (r.error) { toast(MSG.net, true); return; } if (!M) await ready; if (M) apply(r); });
else ready.then(boot);
watchFaults('guest');
(async () => { for (;;) { await sleep(net.up ? 25000 : 6000); if (!document.hidden && tok) refresh(); } })();
document.addEventListener('visibilitychange', () => { if (!document.hidden) { tok && refresh(); loadMenu(); } });
addEventListener('online', () => tok && refresh());
