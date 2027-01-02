// Taking an order on the waiter screen: it opens in place of the table grid, and nothing reaches the table until Send is tapped.
// What has been picked is kept on this device, so an alert, another tab or a reload never loses it.
import { $, $$, esc, inr, store, toast, ic, dot, sheet, closeSheet, sheetCls, extras } from './common.js';
import { conf } from './printer.js';
import { browse, fold } from './browse.js';
const KEY = 'tm:draft', KEEP = 3 * 3600e3, wide = matchMedia('(min-width:900px)');
const key = t => t.s ? 's' + t.s.id : 't' + t.id, newReq = () => 'w' + Date.now().toString(36) + Math.random().toString(36).slice(2, 12), low = s => s.toLowerCase();
let all = store.get(KEY) || {}; Object.keys(all).forEach(k => { if (!all[k] || Date.now() - all[k].at > KEEP) delete all[k]; });
// A draft started on a free table still belongs to it when a guest scans the code meanwhile.
const kept = t => all[key(t)] || (t.s && !t.pick ? all['t' + t.id] : null);
const save = () => store.set(KEY, all);

// ctx: tables() -> the tables now, send(args) -> the database's answer, sent(answer, print), fail(answer), back() -> draws the table grid
export function taking(ctx) {
  let M = null, got = 0, P = null, cat = 0, find = '', pick = null, busy = false, bad = false, who = 0, folds = null;
  // ---------- the menu: same rules as the guest menu ----------
  const item = id => M && M.items.find(i => i.id === id), groups = (i, b) => (i.ch || []).filter(g => !g.for || g.for.includes(b)), base = (i, v) => i.ch && i.v ? v.split(', ')[0] : v;
  const addons = i => { if (!i || i.na) return []; if (i.a) return i.a; const c = M.cats.find(x => x.id === i.c); return (c && c.a) || []; };
  const okV = (i, v) => { const b = base(i, v); if (i.v ? !i.v.some(y => y.n === b) : !i.ch && v) return false; if (!i.ch) return true; const p = v ? v.split(', ') : [], r = i.v ? p.slice(1) : p, g = groups(i, i.v ? b : ''); return r.length === g.length && g.every((x, k) => x.o.includes(r[k])); };
  const price = l => { const i = item(l.i); if (!i) return 0; let p = +i.p; if (i.v) { const x = i.v.find(y => y.n === base(i, l.v)); p = x ? +x.p : 0; } const xs = addons(i); return p + l.a.reduce((t, n) => t + +((xs.find(y => y.n === n) || {}).p || 0), 0); };
  const fine = l => { const i = item(l.i), xs = addons(i); return !!i && !i.off && okV(i, l.v) && l.a.every(n => xs.some(y => y.n === n)); };
  const count = () => P.lines.reduce((a, l) => a + l.q, 0), total = () => P.lines.reduce((a, l) => a + l.q * price(l), 0);
  async function loadMenu() { const r = await ctx.menu(); if (r && r.items) { M = r; got = Date.now(); bad = false; } else if (!M) bad = true; if (P) { const e = $('.op'); if (e) { side(); items(); order(); again(); } } }
  const table = () => ctx.tables().find(t => P.ses ? t.s && t.s.id === P.ses : String(t.id) === String(P.id) && !t.pick);

  // ---------- opening and leaving ----------
  function open(t) {
    const k = key(t), d = kept(t); if (d && !all[k]) delete all['t' + t.id]; P = d || { lines: [], note: '', req: newReq() }; P.id = t.id; P.ses = t.s ? t.s.id : null; P.key = k; P.label = t.s || t.kind !== 'pickup' ? t.label : 'New pickup'; P.pick = t.kind === 'pickup';
    find = ''; cat = 0; closeSheet(); if (!M || Date.now() - got > 300000) loadMenu(); ctx.show();
  }
  function keep() { if (!P) return; P.at = Date.now(); if (P.lines.length || P.note) all[P.key] = P; else delete all[P.key]; save(); }
  const leave = () => { if (!P) return; keep(); P = null; if (['opi', 'opo', 'opw', 'browse'].includes(sheetCls())) closeSheet(); };

  // ---------- drawing ----------
  function draw(v) {
    if ($('.op', v) && v._op === P) return info(); v._op = P; v._h = null;
    v.innerHTML = `<div class="op"><div class="oph"><button class="btn sm line" data-a="opback">Back to tables</button><h2>${P.pick && !P.ses ? 'New pickup order' : `Order for ${esc(P.label)}`}</h2></div><p class="onote opn" id="opn" hidden></p>
    <div class="opg"><nav class="opc" id="opc" aria-label="Menu sections"></nav><div class="opm"><div class="opf1"><input type="search" id="opq" placeholder="Search for an item" aria-label="Search for an item" autocomplete="off" value="${esc(find)}"><button class="btn" data-a="browse">${ic('book')} Browse menu</button></div><div id="opi"></div></div><aside class="opo" id="opo"></aside></div><div class="opb" id="opb"></div></div>`;
    $('#opq').oninput = e => { find = e.target.value; items(); side(); }; side(); items(); order(); info(); scrollTo(0, 0);
  }
  // What the table is doing meanwhile. Only this line changes when other things happen, so nothing moves under the finger.
  function info() {
    const e = $('#opn'); if (!e || !P) return; const t = table(), a = [];
    if (P.warn) a.push(esc(P.warn)); if (P.ses && !t) a.push(`${esc(P.label)} has been closed or changed since you started. Go back and check before you send.`);
    if (t && t.s && t.s.cart) a.push(`Guests have ${t.s.cart} item${t.s.cart === 1 ? '' : 's'} in their own cart, not sent yet. This order does not include ${t.s.cart === 1 ? 'it' : 'them'}.`);
    if (t && t.s && +t.s.bill.sub > 0) a.push(`Already ordered: ${inr(t.s.bill.sub)}.`);
    const h = a.join('<br>'); if (e._h !== h) { e._h = h; e.innerHTML = h; e.hidden = !h; } e.classList.toggle('calm', !P.warn && !!(t || !P.ses));
  }
  const cats = () => M.cats.filter(c => M.items.some(i => i.c === c.id)), inOrder = f => P.lines.filter(f).reduce((a, l) => a + l.q, 0);
  function side() {
    const e = $('#opc'); if (!e || !M) return; const l = cats(); if (!l.some(c => c.id === cat)) cat = l.length ? l[0].id : 0; const x = e.scrollLeft, y = e.scrollTop;
    e.innerHTML = l.map(c => { const n = inOrder(r => (item(r.i) || {}).c === c.id), on = !find.trim() && c.id === cat; return `<button data-a="opcat" data-id="${c.id}" class="${on ? 'on' : ''}" ${on ? 'aria-current="true"' : ''}><span>${esc(c.name)}</span>${n ? `<b>${n}</b>` : ''}</button>`; }).join(''); e.scrollLeft = x; e.scrollTop = y;
  }
  // Plus, minus and Customise, as on the guest's phone. The same control sits on the item and in the menu browser.
  const mine = id => P.lines.filter(l => l.i === id), from = i => `${i.v && new Set(i.v.map(v => +v.p)).size > 1 ? 'From ' : ''}${inr(i.v ? Math.min(...i.v.map(v => +v.p)) : +i.p)}`;
  const step = i => { const ls = mine(i.id), n = ls.reduce((a, l) => a + l.q, 0); return i.off ? '<span class="err">Sold out</span>' : n ? `<span class="step"><button data-a="opless" data-id="${i.id}" aria-label="One less ${esc(i.n)}">${ic('minus')}</button><b>${n}</b><button data-a="opplus" data-id="${i.id}" ${ls.length === 1 && n >= 20 ? 'disabled' : ''} aria-label="One more ${esc(i.n)}">${ic('plus')}</button></span>` : `<button class="add" data-a="opplus" data-id="${i.id}" aria-label="Add ${esc(i.n)}">Add</button>`; };
  const tile = i => `<div class="opx ${inOrder(l => l.i === i.id) ? 'has' : ''} ${i.off ? 'off' : ''}"><button class="nm" data-a="opadd" data-id="${i.id}" ${i.off ? 'disabled' : ''}>${dot(i.t)}${i.v ? dot('veg') + dot('nonveg') : ''} ${esc(i.n)}</button><span class="pr"><span>${from(i)}</span>${i.off ? '' : `<button class="cz" data-a="opcz" data-id="${i.id}" aria-label="Customise ${esc(i.n)}">Customise</button>`}</span><span class="opst" data-ops="${i.id}">${step(i)}</span></div>`;
  // Only the numbers change after a tap, so nothing moves under the finger.
  function steps() { $$('[data-ops]').forEach(e => { const i = item(+e.dataset.ops); if (!i) return; const h = step(i); if (e._h !== h) { e._h = h; e.innerHTML = h; } const x = e.closest('.opx'); if (x) x.classList.toggle('has', mine(i.id).length > 0); }); const f = $('#brf'); if (f) f.innerHTML = foot(); $$('[data-opn]').forEach(e => { const n = inOrder(r => (item(r.i) || {}).c === +e.dataset.opn); e.textContent = n ? `, ${n} in this order` : ''; }); }
  function items() {
    const e = $('#opi'); if (!e) return; if (!M) { e.innerHTML = bad ? '<div class="empty"><p>The menu could not be loaded.</p><button class="btn sm" data-a="opmenu" style="margin-top:10px">Try again</button></div>' : '<p class="empty">Loading the menu</p>'; return; }
    const q = low(find.trim()), l = q ? M.items.filter(i => q.split(/\s+/).every(w => low(i.n).includes(w))) : M.items.filter(i => i.c === cat);
    e.innerHTML = l.length ? `<div class="opl">${(q ? l.slice(0, 60) : l).map(tile).join('')}</div>` : '<p class="empty">No item by that name</p>';
  }
  const straight = () => { const s = store.get('tm:now'); return s === null || s === undefined ? !!conf() : !!s; };
  const row = (l, n) => { const i = item(l.i), ok = !M || fine(l); return `<div class="opr ${ok ? '' : 'gone'}"><button class="grow" data-a="opedit" data-n="${n}" aria-label="Change ${esc(l.n)}"><b>${esc(i ? i.n : l.n)}</b><small>${[esc(l.v), extras(l), esc(l.t)].filter(Boolean).join(', ')}${ok ? '' : ' No longer available. Remove it to continue.'}</small><u>${ok ? (addons(i).length ? 'Add-ons or note' : 'Change or note') : ''}</u></button><span class="step"><button data-a="opq" data-n="${n}" data-d="-1" aria-label="One less ${esc(l.n)}">${ic('minus')}</button><b>${l.q}</b><button data-a="opq" data-n="${n}" data-d="1" ${l.q >= 20 ? 'disabled' : ''} aria-label="One more ${esc(l.n)}">${ic('plus')}</button></span><span class="am">${M ? inr(l.q * price(l)) : ''}</span></div>`; };
  const now1 = () => ctx.off() ? '<p class="muted ops">No internet, so it goes straight to Being made'+ (conf() ? ' and the kitchen slip prints here.' : '. Tell the kitchen yourself.') + '</p>' : '';
  const body = () => `<div class="opol">${P.lines.length ? P.lines.map(row).join('') : '<p class="muted opz">Nothing yet. Tap an item to add it.</p>'}</div>
    <label class="opt1">Note for the whole order<textarea id="opt" rows="2" maxlength="300" placeholder="For example: serve the chai first">${esc(P.note)}</textarea></label>
    ${now1() || `<label class="ck"><input type="checkbox" id="ops" ${straight() ? 'checked' : ''}> Start making it right away</label><p class="muted ops">${straight() ? `It goes straight to Being made${conf() ? ' and the kitchen slip prints here' : ''}.` : 'The waiter screens ring until someone accepts it.'}</p>`}
    <div class="ln t"><span>Total</span><span>${M ? inr(total()) : ''}</span></div><button class="btn wide go" data-a="opsend" ${P.lines.length && M && !busy ? '' : 'disabled'}>${busy ? 'Sending' : `Send order${P.lines.length ? `, ${count()} item${count() === 1 ? '' : 's'}` : ''}`}</button>${P.lines.length && !busy ? '<button class="link" data-a="opclear">Clear this order</button>' : ''}`;
  function wire() { const t = $('#opt'), s = $('#ops'); if (t) t.oninput = () => { P.note = t.value; keep(); }; if (s) s.onchange = () => { store.set('tm:now', s.checked ? 1 : 0); order(); }; }
  function order() {
    const e = $('#opo'); if (!e || !P) return; const big = wide.matches;
    if (big) { if (sheetCls() === 'opo') closeSheet(); const s = $('.opol', e), y = s ? s.scrollTop : 0; e.innerHTML = `<h3>Order</h3>${body()}`; const z = $('.opol', e); z.scrollTop = P.end ? z.scrollHeight : y; P.end = 0; } else e.innerHTML = '';
    if (!big && sheetCls() === 'opo') { sheet(`<h2 class="sheet-h">Order for ${esc(P.label)}</h2>${body()}`, { cls: 'opo' }); }
    $('#opb').innerHTML = big ? '' : see(); wire();
  }
  const tally = () => `${count()} item${count() === 1 ? '' : 's'}, ${M ? inr(total()) : ''}`;
  const see = () => `<button class="btn" data-a="browse" aria-label="Browse menu">${ic('book')} Menu</button>${P.lines.length ? `<button class="btn go grow" data-a="opsee"><b>Check and send</b><small>${tally()}</small></button>` : ''}`;
  const changed = () => { P.warn = ''; keep(); order(); steps(); side(); info(); if (sheetCls() === 'opw') mine(who).length ? lines(who) : folds ? resume(folds) : closeSheet(); };

  // ---------- the whole menu in one sheet, with the same plus and minus ----------
  const foot = () => `<button class="btn wide go" data-a="opdone">${P.lines.length ? wide.matches ? `Done, ${tally()}` : `Check and send, ${tally()}` : 'Close'}</button>`;
  function menu() {
    if (!M || !P) return; folds = null;
    browse(cats().map(c => { const its = M.items.filter(i => i.c === c.id); return { id: c.id, name: c.name, group: c.g, pic: c.img, color: c.color, on: !find.trim() && c.id === cat, count: `${its.length} item${its.length === 1 ? '' : 's'}<b data-opn="${c.id}"></b>`, items: its.map(i => `<li class="sl ${i.off ? 'off' : ''}"><button data-a="${i.off ? 'opno' : 'opcz'}" data-id="${i.id}" aria-label="Customise ${esc(i.n)}">${dot(i.t)}${i.v ? dot('veg') + dot('nonveg') : ''}<span>${esc(i.n)}<small>${from(i)}${i.off ? '' : ', <u>customise</u>'}</small></span></button><span data-ops="${i.id}">${step(i)}</span></li>`).join('') }; }), 'Tap a section to go there, or the arrow to add items from here.');
    $('#sheet .panel').insertAdjacentHTML('beforeend', '<div class="brf" id="brf"></div>'); steps();
  }
  // Going back to the browser after choosing options, with the same sections open.
  const hold = () => { folds = sheetCls() === 'browse' ? { o: $$('#sheet .bf[aria-expanded=true]').map(b => b.dataset.id), y: $('#sheet .panel').scrollTop } : null; };
  function resume(f) { menu(); f.o.forEach(id => { const b = $(`#sheet .bf[data-id="${id}"]`); if (b) fold(b.dataset, b); }); $('#sheet .panel').scrollTop = f.y; }
  const again = () => { if (sheetCls() === 'browse') { hold(); const f = folds; folds = null; resume(f); } };

  // ---------- an item that is in the order in more than one way ----------
  function lines(id) {
    const i = item(id); if (!i) return closeSheet(); who = id;
    sheet(`<h2 class="sheet-h">${esc(i.n)}</h2><p class="muted">Already in this order. Change one, or add another.</p><div>${P.lines.map((l, n) => l.i === id ? row(l, n) : '').join('')}</div><button class="btn wide" style="margin-top:14px" data-a="opnew" data-id="${id}">${i.v || i.ch ? 'Add another, choose options' : 'Add another with changes'}</button>${folds ? '<button class="btn wide line" style="margin-top:10px" data-a="opbk">Back to the menu</button>' : ''}`, { cls: 'opw' });
  }
  const plus = id => { const i = item(id), ls = mine(id); if (!i || i.off || busy) return; if (ls.length > 1) { hold(); return lines(id); } if (!ls.length) return tap(id); if (!fine(ls[0])) return toast('This is no longer available as chosen. Remove it first.', true); if (ls[0].q >= 20) return toast('20 is the most for one line. Use a second order for more.', true); ls[0].q++; changed(); };
  const less = id => { const ls = mine(id); if (!ls.length || busy) return; if (ls.length > 1) { hold(); return lines(id); } if (--ls[0].q < 1) P.lines.splice(P.lines.indexOf(ls[0]), 1); changed(); };
  const custom = id => { const i = item(id); if (!i || i.off || busy) return; hold(); mine(id).length ? lines(id) : ask(i); };

  // ---------- adding ----------
  const same = (x, y) => x.i === y.i && x.v === y.v && x.t === y.t && x.a.join('|') === y.a.join('|');
  function put(l) { const o = P.lines.find(x => same(x, l)); if (o) { if (o.q + l.q > 20) toast('20 is the most for one line. Use a second order for more.', true); o.q = Math.min(20, o.q + l.q); return; } if (P.lines.length >= 80) return toast('Send this order first, then start another.', true); P.lines.push(l); P.end = 1; }
  function tap(id) { const i = item(id); if (!i || i.off || busy) return; if (i.v || i.ch) { hold(); return ask(i); } put({ i: id, n: i.n, v: '', a: [], t: '', q: 1 }); changed(); }
  // One sheet for choosing options, add-ons and a note: for a new line, or for one already in the order (n).
  function ask(i, n) {
    const l = n == null ? null : P.lines[n], back = sheetCls(), f0 = folds, b = l ? base(i, l.v) : i.v ? i.v[0].n : ''; pick = { i: i.id, n, q: l ? l.q : 1, b: i.v ? (i.v.some(v => v.n === b) ? b : i.v[0].n) : '', c: {}, a: l ? l.a.filter(x => addons(i).some(y => y.n === x)) : [] };
    if (l && i.ch) { const p = l.v.split(', ').slice(i.v ? 1 : 0); groups(i, pick.b).forEach((g, k) => pick.c[g.l] = p[k]); }
    const c = M.cats.find(x => x.id === i.c) || {}, drink = /chai|coffee|shake|mojito|lassi|smoothie|chocolate/i.test(c.name), hot = /^chai|hot/i.test(c.name);
    sheet(`<h2 class="sheet-h">${esc(i.n)}</h2><form id="opf" class="stack">${i.v ? `<div role="radiogroup" aria-label="Choose one">${i.v.map(v => `<label class="opp"><input type="radio" name="v" value="${esc(v.n)}" ${v.n === pick.b ? 'checked' : ''}>${dot(v.t)}<span>${esc(v.n)}</span><b>${inr(v.p)}</b></label>`).join('')}</div>` : ''}<div id="opch">${choices(i)}</div>
    ${addons(i).length ? `<div role="group" aria-label="Add-ons"><p><b>Add-ons</b></p>${addons(i).map(x => `<label class="opp"><input type="checkbox" name="x" value="${esc(x.n)}" ${pick.a.includes(x.n) ? 'checked' : ''}><span>${esc(x.n)}</span><b>+ ${inr(x.p)}</b></label>`).join('')}</div>` : ''}
    <div class="chips">${(drink ? ['Less sugar', 'No sugar', hot ? '' : 'Less ice'] : ['Less spicy', 'Extra spicy', 'No onion']).filter(Boolean).map(t => `<button type="button" data-a="opchip" data-t="${t}">${t}</button>`).join('')}</div><label>Note for the kitchen<input id="opnote" maxlength="120" autocomplete="off" value="${esc(l ? l.t : '')}"></label>
    <div class="opfo"><span class="step"><button type="button" data-a="oppq" data-d="-1" aria-label="One less">${ic('minus')}</button><b id="oppq">${pick.q}</b><button type="button" data-a="oppq" data-d="1" aria-label="One more">${ic('plus')}</button></span><button class="btn grow go" id="oppa"></button></div></form>`, { cls: 'opi', close: () => { pick = null; } });
    const f = $('#opf'); f.onchange = e => { if (e.target.name === 'v') { pick.b = e.target.value; $('#opch').innerHTML = choices(i); } else if (e.target.dataset.l) pick.c[e.target.dataset.l] = e.target.value; else if (e.target.name === 'x') pick.a = $$('input[name=x]:checked', f).map(x => x.value).sort(); show(); };
    f.onsubmit = e => { e.preventDefault(); if (!pick || !P) return; const s = pick, line = { i: s.i, n: i.n, v: variant(i), a: [...s.a].sort(), t: $('#opnote').value.trim(), q: s.q }, was = back === 'opo'; if (s.n != null) P.lines.splice(s.n, 1); put(line); if (s.n != null && P.lines[P.lines.length - 1] === line) { P.lines.pop(); P.lines.splice(s.n, 0, line); P.end = 0; } if (was) { sheet('', { cls: 'opo' }); } else if (!f0) closeSheet(); changed(); if (f0) resume(f0); }; show();
  }
  const which = g => g.o.includes(pick.c[g.l]) ? pick.c[g.l] : g.o[0], variant = i => [pick.b, ...groups(i, pick.b).map(which)].filter(Boolean).join(', ');
  const choices = i => groups(i, pick.b).map((g, k) => `<div role="radiogroup" aria-label="${esc(g.l)}"><p><b>${esc(g.l)}</b></p>${g.o.map(o => `<label class="opp"><input type="radio" name="c${k}" data-l="${esc(g.l)}" value="${esc(o)}" ${o === which(g) ? 'checked' : ''}><span>${esc(o)}</span></label>`).join('')}</div>`).join('');
  const show = () => { const i = item(pick.i); $('#oppq').textContent = pick.q; $('#oppa').textContent = `${pick.n == null ? 'Add' : 'Save'}, ${inr(pick.q * price({ i: pick.i, v: variant(i), a: pick.a }))}`; };

  // ---------- sending ----------
  const sig = () => JSON.stringify([P.lines.map(l => [l.i, l.v, l.a, l.t, l.q]), P.note.trim()]);
  async function send() {
    if (busy || !P || !P.lines.length) return; if (P.lines.some(l => !fine(l))) return toast('Something in this order is no longer available. Remove it first.', true);
    const me = P, go = straight() || ctx.off(), prn = go && !!conf(), s = sig(); busy = true; order();
    const r = await ctx.send({ p_table: me.id, p_session: me.ses, p_req: me.req, p_lines: me.lines.map(l => ({ i: l.i, v: l.v, a: l.a, n: l.t, q: l.q })), p_note: me.note.trim(), p_accept: go, p_print: prn }); busy = false;
    if (r.error) {
      if (r.error === 'net') { me.tried = me.tried || s; me.warn = 'No connection. This order is kept here. Tap Send again once the internet is back.'; }
      else if (r.error === 'sold_out') { me.warn = `No longer available: ${(r.items || []).join(', ')}.`; loadMenu(); }
      else if (r.error === 'table_changed') { const t = ctx.tables().find(t => String(t.id) === String(me.id) && !t.pick && t.kind !== 'pickup'); delete all[me.key]; me.ses = t && t.s ? t.s.id : null; me.key = t ? key(t) : me.key; me.warn = `${me.label} was closed or changed while you were taking this order, so it was not sent. Check the table, then tap Send again.`; }
      else if (!ctx.fail(r)) return; if (P === me) { keep(); order(); info(); } else { me.at = Date.now(); all[me.key] = me; save(); } toast(me.warn || 'The order was not sent. Try again.', true); me.warn = me.warn || ''; return;
    }
    // A try that seemed lost had in fact arrived, and the order was changed since. Keep the changes on screen instead of dropping them.
    if (r.dup && me.tried && me.tried !== s) { me.tried = null; me.req = newReq(); delete all[me.key]; me.ses = null; const o = r.state.orders.find(x => x.id === r.order); if (o) me.ses = o.session; me.key = 's' + me.ses; me.label = r.label; me.warn = `Order ${r.n} had already gone through before your last changes. Leave only what is missing here, or clear it.`; ctx.sent(r, false); if (P === me) { keep(); order(); info(); } toast(me.warn, true); return; }
    delete all[me.key]; save(); if (P === me) { P = null; if (sheetCls() === 'opo') closeSheet(); } ctx.sent(r, prn && !r.dup); toast(`Order ${r.n} sent for ${r.label}`);
  }
  wide.addEventListener ? wide.addEventListener('change', () => P && order()) : wide.addListener(() => P && order());
  const jump = id => { closeSheet(); cat = id; find = ''; $('#opq').value = ''; side(); items(); const b = $('.opc .on'), n = $('#opc'); if (b) { n.scrollLeft = b.offsetLeft - n.offsetLeft - 16; n.scrollTop = b.offsetTop - n.offsetTop - n.clientHeight / 3; } scrollTo(0, 0); };
  return { open, draw, leave, browse: menu, jump, on: () => !!P, redo: () => { if (P) { order(); info(); } }, menu: () => { got = 0; if (P) loadMenu(); }, has: t => { const d = kept(t); return !!d && d.lines.length > 0; }, acts: {
    opback: () => { leave(); ctx.show(); }, opcat: d => { cat = +d.id; find = ''; $('#opq').value = ''; side(); items(); const t = $('.opm').getBoundingClientRect().top + scrollY - $('.bar').offsetHeight - 8; if (scrollY > t) scrollTo(0, t); }, opadd: d => tap(+d.id), opplus: d => plus(+d.id), opless: d => less(+d.id), opcz: d => custom(+d.id), opnew: d => { const i = item(+d.id); if (i && !i.off && !busy) ask(i); }, opno: () => toast('That is sold out today', true), opbk: () => folds && resume(folds), opdone: () => { if (wide.matches || !P.lines.length) return closeSheet(); folds = null; sheet('', { cls: 'opo' }); order(); }, opmenu: () => { bad = false; items(); loadMenu(); },
    opq: d => { const l = P.lines[+d.n]; if (!l || busy) return; l.q += +d.d; if (l.q < 1) P.lines.splice(+d.n, 1); changed(); if (!P.lines.length && sheetCls() === 'opo') closeSheet(); }, opedit: d => { const l = P.lines[+d.n], i = l && item(l.i); if (!i || busy) return; if (!fine(l) && (i.off || !okV(i, l.v))) return toast('Remove it with the minus button.', true); if (sheetCls() !== 'opw') folds = null; ask(i, +d.n); },
    opsee: () => { folds = null; sheet('', { cls: 'opo' }); order(); }, opsend: send, opclear: (d, b) => { if (!b._s) { b._s = 1; b.textContent = 'Tap again to clear everything'; return; } P.lines = []; P.note = ''; if (!P.tried) P.req = newReq(); changed(); if (sheetCls() === 'opo') closeSheet(); },
    oppq: d => { if (!pick) return; pick.q = Math.min(20, Math.max(1, pick.q + +d.d)); show(); }, opchip: d => { const n = $('#opnote'), v = n.value.trim(); if (!low(v).includes(low(d.t))) n.value = (v ? v + ', ' : '') + d.t; },
  } };
}
