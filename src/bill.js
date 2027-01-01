// Bills and kitchen slips: what goes on paper, closing with split payments, and correcting a bill. Used by the waiter screen and the admin panel.
import { $, $$, esc, inr, clock, toast, sheet, closeSheet, sheetCls, extras, payLink, qrSvg } from './common.js';
import { conf, send1, pacts, BAD } from './printer.js';
const LOGO = ($('.logo') || {}).outerHTML || '', logo = () => LOGO;
export const PAY = { cash: 'Cash', upi: 'UPI', card: 'Card' };
export const paid = b => b.method === 'void' ? 'Cancelled' : b.method === 'unpaid' ? 'Not paid' : (b.pays || []).length > 1 ? b.pays.map(p => `${PAY[p.m]} ${inr(p.a)}`).join(', ') : b.pays && b.pays.length ? PAY[b.pays[0].m] : 'Nothing to pay';
export const two = n => Number(n || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const date = d => new Date(d).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata' });
export const row = (a, b, c = '') => `<div class="r ${c}"><span>${a}</span><span>${b}</span></div>`;

// ---------- on paper ----------
export const mmOf = v => +v === 58 ? 58 : 80;
export function paper(b, qr) {
  const c = b.cafe, t = b.bill, sub = +t.sub, d = +t.discount, tax = +t.tax, tot = +t.total, r = Math.round((tot - (sub - d + tax)) * 100) / 100, reg = c.gst_type === 'regular', comp = c.gst_type === 'composition', qty = b.items.reduce((a, i) => a + i.q, 0), left = tot - b.pays.reduce((a, p) => a + +p.a, 0);
  return `<div class="pp1"><div class="ce"><div class="blogo">${logo()}</div><h1>${esc(c.name || '')}</h1>${c.address ? `<p>${esc(c.address)}</p>` : ''}${c.phone ? `<p>Phone ${esc(c.phone)}</p>` : ''}${c.fssai ? `<p>FSSAI ${c.fssai[0] === '2' ? 'Reg.' : 'Lic.'} No. ${esc(c.fssai)}</p>` : ''}${(reg || comp) && c.gstin ? `<p>GSTIN ${esc(c.gstin)}</p>` : ''}</div>
  <h2>${b.method === 'void' ? 'Bill cancelled' : comp ? 'Bill of supply' : reg && tax > 0 ? 'Tax invoice' : 'Bill'}${b.prints > 1 ? ' (copy)' : ''}</h2>
  ${row(`Bill no. <b>${b.no || 'given when printed'}</b>`, date(b.at))}${row(esc(b.label), clock(b.at))}${row(b.nos.length ? `Order ${b.nos.join(', ')}` : '', `By ${esc(b.by)}`)}${b.cust ? row(esc(b.cust), '') : ''}
  <table><thead><tr><th>Item</th><th>Qty</th><th>Rate</th><th>Amount</th></tr></thead><tbody>${b.items.map(i => `<tr><td>${esc(i.n)}${i.v ? ` (${esc(i.v)})` : ''}${i.a.length ? `<small>${extras(i)}</small>` : ''}</td><td>${i.q}</td><td>${two(i.p).replace('.00', '')}</td><td>${two(i.p * i.q)}</td></tr>`).join('')}</tbody></table>
  ${row(`Items ${qty}`, two(sub))}${d ? row('Discount', '- ' + two(d)) : ''}${tax ? reg ? row(`CGST ${+t.tax_pct / 2}%`, two(tax / 2)) + row(`SGST ${+t.tax_pct / 2}%`, two(tax - Math.round(tax / 2 * 100) / 100)) : row(`${esc(c.tax_label || 'Tax')} ${+t.tax_pct}%`, two(tax)) : ''}${r ? row('Round off', (r < 0 ? '- ' : '') + two(Math.abs(r))) : ''}
  ${row('Total', '₹' + two(tot), 'tot')}
  ${b.open ? (+t.paid ? row('Paid by UPI', two(t.paid)) + row('Left to pay', two(t.due)) : '') : b.pays.map(p => row(`Paid by ${p.m === 'upi' ? 'UPI' : p.m}`, two(p.a))).join('') + (left > 0 && b.method !== 'void' ? row('Not paid yet', two(left)) : '')}
  ${qr ? `<div class="ce q">${qr}<p>Scan with any UPI app to pay ₹${two(b.open ? t.due : left)}</p></div>` : ''}
  <div class="ce ft1">${comp ? '<p>Composition taxable person, not eligible to collect tax on supplies</p>' : ''}<p>${esc(c.bill_foot || 'Thank you! Please visit again.')}</p>${c.instagram ? `<p>Instagram @${esc(c.instagram.replace(/^@/, ''))}</p>` : ''}</div></div>`;
}
export const slip = o => { const it = o.items.filter(i => i.s !== 'cancelled'); return `<div class="pp1 ks"><p class="ce kh">Kitchen order${o.kot ? ' (printed before)' : ''}</p><h1>${esc(o.table)}</h1>${row(`<b>Order ${o.n}</b>`, `<b>${clock(o.at)}</b>`)}${row(date(o.at), o.staff ? esc(o.staff) : '')}${o.cust ? row(esc(o.cust.n), '') : ''}
  <table><tbody>${it.map(i => `<tr><td class="kq">${i.q}</td><td><b>${esc(i.name)}</b>${i.v ? `<span class="kv">${esc(i.v)}</span>` : ''}${(i.a || []).map(a => `<span class="kv">+ ${esc(a)}</span>`).join('')}${i.note ? `<span class="kn">${esc(i.note)}</span>` : ''}</td></tr>`).join('')}</tbody></table>${o.note ? `<p class="kn big">${esc(o.note)}</p>` : ''}${row(`<b>Total items</b>`, `<b>${it.reduce((a, i) => a + i.q, 0)}</b>`)}</div>`; };
// The print page stays set up after printing: phones and tablets draw it a moment later.
export const page = css => { let s = $('#pgs'); if (!s) { s = document.createElement('style'); s.id = 'pgs'; document.head.appendChild(s); } s.textContent = `@page{${css}}`; };
// A kitchen slip: straight to the Bluetooth printer when one is set up here, otherwise through the print window.
export async function printSlip(o, mm) { if (conf()) return send1(() => slip(o), mmOf(mm)); printOut(slip(o), mm); return true; }
export async function printAny(html, mm) { if (!conf()) return printOut(html, mm); const ok = await send1(() => html, mmOf(mm)); toast(ok ? 'Sent to the printer' : BAD, !ok); }
export function printOut(html, mm) {
  let k = $('#kot'); if (!k) { k = document.createElement('div'); k.id = 'kot'; document.body.appendChild(k); }
  const w = mmOf(mm); page(`size:${w}mm auto;margin:0`); k.className = 'w' + w; k.innerHTML = html; document.body.classList.remove('pq', 'pr'); document.body.classList.add('pk'); window.print();
}

// ---------- splitting a payment ----------
const num = v => Math.round((+String(v).replace(/[^\d.]/g, '') || 0) * 100) / 100;
const payRows = ps => `<div class="pys">${Object.keys(PAY).map(m => `<div class="py"><label for="py-${m}">${PAY[m]}</label><input id="py-${m}" data-m="${m}" inputmode="decimal" placeholder="0" value="${(ps.find(p => p.m === m) || {}).a || ''}"><button type="button" class="btn sm line" data-a="rest" data-m="${m}">Rest</button></div>`).join('')}<p id="pyl" role="status"></p></div>`;
const readPays = () => $$('.py input').map(i => ({ m: i.dataset.m, a: num(i.value) })).filter(p => p.a > 0);
let goal = 0; const gap = () => Math.round((goal - readPays().reduce((a, p) => a + p.a, 0)) * 100) / 100;
const payLine = () => { const g = gap(), e = $('#pyl'); if (e) { e.textContent = g > 0 ? `${inr(g)} still to enter` : g < 0 ? `${inr(-g)} too much` : 'All of it is covered'; e.className = g ? 'err' : 'okt'; } return g === 0; };

// ctx: call(fn, args) gives the answer or null, done() refreshes the screen behind.
export function billing(ctx) {
  let cur = null, disc = null;
  const load = async (id, d) => { const r = await ctx.call('staff_bill', { p_session: id, ...(d == null ? {} : { p_discount: d }) }); return r && r.cafe ? r : null; };
  async function qrOf(b) { const due = b.open ? +b.bill.due : b.method === 'void' ? 0 : b.bill.total - b.pays.reduce((a, p) => a + +p.a, 0), l = due > 0 && payLink(b.cafe, due, b.label); if (!l) return ''; try { return await qrSvg(l, 'L'); } catch (e) { return ''; } }
  const KIND = { fix: 'Corrected', void: 'Cancelled', reopen: 'Table opened again' };
  async function open(id, d) { const b = await load(id, d); if (b) { cur = b; await show(); } }
  async function show() {
    const b = cur, qr = await qrOf(b); if (cur !== b) return; b.qr = qr;
    sheet(`<h2 class="sheet-h">${b.no ? `Bill ${b.no}` : esc(b.label)}</h2><div class="stack">${!b.cafe.fssai ? '<p class="onote" style="margin:0">Your FSSAI number is missing. An admin can add it in Settings, under Printed bill.</p>' : ''}${b.pending ? '<p class="onote" style="margin:0">Some orders on this table are still open.</p>' : ''}<div class="pv w${mmOf(b.cafe.paper_mm)}">${paper(b, qr)}</div>
    <button class="btn wide" data-a="bprint">Print bill</button>${b.open ? '<button class="btn wide line" data-a="bedit">Change items or quantities</button><button class="btn wide line" data-a="back">Back to the table</button>' : ''}${b.can ? '<button class="btn wide line" data-a="bfix">Correct this bill</button>' : ''}${b.back ? '<button class="btn wide line" data-a="bopen">Open the table again</button>' : ''}${b.can ? '<button class="link err" data-a="bvoid">Cancel this bill</button>' : ''}
    ${b.changes.length ? `<div><h3 style="margin-bottom:6px">What changed</h3>${b.changes.map(x => `<div class="ln"><span>${KIND[x.k]} by ${esc(x.by)}<br><small class="muted">${esc(x.r)}</small></span><span style="text-align:right">${x.k === 'reopen' || +x.f === +x.t ? '' : `${inr(x.f)} to ${inr(x.t)}<br>`}<small class="muted">${+x.b ? `${inr(x.b)} given back, ` : ''}${clock(x.at)}</small></span></div>`).join('')}</div>` : ''}</div>`, { cls: 'bil' });
  }
  // One screen for changing items: an open table (quantities only) or a closed bill (also discount, payment and a reason)
  let q = {}, auto = null;
  const sub = () => cur.lines.reduce((a, l) => a + l.p * q[l.id], 0);
  const edit = () => {
    const b = cur, c = !b.open; q = {}; b.lines.forEach(l => q[l.id] = l.q); auto = c && b.pays.length === 1 ? b.pays[0].m : null;
    sheet(`<h2 class="sheet-h">${c ? `Correct bill ${b.no || ''}` : `Change items, ${esc(b.label)}`}</h2><form id="bf" class="stack" novalidate>${c ? '' : '<p class="muted">Use this for mistakes on the bill. To add something new, take another order so the kitchen sees it.</p>'}<div>${b.lines.map(l => `<div class="ln bl" data-id="${l.id}"><span>${esc(l.n)}${l.v ? ` (${esc(l.v)})` : ''}${l.a.length ? `<br><small class="muted">${extras(l)}</small>` : ''}<br><small class="muted">${inr(l.p)} each, order ${l.o}</small></span><span class="step"><button type="button" data-a="bq" data-id="${l.id}" data-d="-1" aria-label="One less">${ctx.ic('minus')}</button><b>${l.q}</b><button type="button" data-a="bq" data-id="${l.id}" data-d="1" aria-label="One more">${ctx.ic('plus')}</button></span></div>`).join('')}</div>
    ${c ? `<label>Discount in ₹<input id="bd" inputmode="decimal" value="${+b.bill.discount || ''}" placeholder="0"></label>` : ''}<div class="ln t"><span>New total</span><span id="bt"></span></div>${c ? `<div id="bpay"><p><b>How it was paid</b></p>${payRows(b.pays)}</div><label class="ck"><input type="checkbox" id="bun" ${b.method === 'unpaid' ? 'checked' : ''}> Not paid</label><p id="bb" class="onote" style="margin:0" hidden></p>${why(['Wrong item', 'Wrong quantity', 'Wrong payment type', 'Guest complaint'])}` : ''}<p class="err" id="be" role="alert"></p><button class="btn wide" id="bs">${c ? 'Save the correction' : 'Save changes'}</button><button type="button" class="btn wide line" data-a="bshow">Back to the bill</button></form>`, { cls: 'bfx' });
    sum(); $('#bf').oninput = e => { if (e.target.dataset.m) auto = null; sum(); $('#be').textContent = ''; }; $('#bf').onsubmit = save;
  };
  const why = l => `<div><label>Reason<input id="bw" maxlength="120" autocomplete="off" placeholder="What went wrong?"></label><div class="chips" style="margin-top:8px">${l.map(t => `<button type="button" data-a="bwhy" data-t="${t}">${t}</button>`).join('')}</div></div>`;
  function sum() {
    const b = cur, s = sub(), d = $('#bd') ? num($('#bd').value) : 0; goal = b.open ? s : Math.max(0, Math.round((s - d) * (1 + b.bill.tax_pct / 100))); $('#bt').textContent = inr(goal); if (b.open) return;
    const un = $('#bun').checked; $('#bpay').hidden = un; if (auto && !un) $$('.py input').forEach(i => i.value = i.dataset.m === auto ? goal || '' : ''); payLine();
    const was = b.pays.reduce((a, p) => a + +p.a, 0), now = un ? 0 : goal, e = $('#bb'); e.hidden = was === now; e.textContent = was > now ? `Give ${inr(was - now)} back to the guest` : `Collect ${inr(now - was)} more from the guest`;
  }
  const ERR = { no_reason: 'Write a short reason first.', use_void: 'Nothing is left on the bill. Use "Cancel this bill" instead.', no_change: 'Nothing was changed.', bad_split: "The payments don't add up to the total.", bad_discount: 'The discount is more than the items.', old_bill: 'This bill is too old to change here. Ask an admin.' };
  async function save(e) {
    e.preventDefault(); const b = cur, bad = t => $('#be').textContent = t, lines = b.lines.filter(l => q[l.id] !== l.q).map(l => ({ id: l.id, q: q[l.id] })); bad('');
    if (b.open) { if (!lines.length) return bad(ERR.no_change); $('#bs').disabled = true; const r = await ctx.call('staff_edit', { p_session: b.id, p_lines: lines }); if (!r) return $('#bs') && ($('#bs').disabled = false); toast('Saved'); return sub() ? open(b.id) : closeSheet(); }
    const un = $('#bun').checked, w = $('#bw').value.trim(); if (!sub()) return bad(ERR.use_void); if (num($('#bd').value) > sub()) return bad(ERR.bad_discount); if (!un && !payLine()) return bad(ERR.bad_split); if (w.length < 3) return bad(ERR.no_reason);
    $('#bs').disabled = true; const r = await ctx.raw('staff_fix', { p_session: b.id, p: { lines, discount: num($('#bd').value), pays: readPays(), unpaid: un, reason: w } }); if (r.error) { if ($('#bs')) $('#bs').disabled = false; return bad(ERR[r.error] || ctx.msg(r)); } cur = r; toast('Bill corrected'); ctx.done(); show();
  }
  const ask = (title, text, btn, fn, l) => { sheet(`<h2 class="sheet-h">${title}</h2><form id="bf" class="stack" novalidate><p>${text}</p>${why(l)}<p class="err" id="be" role="alert"></p><button class="btn wide" id="bs">${btn}</button><button type="button" class="btn wide line" data-a="bshow">Back to the bill</button></form>`, { cls: 'bfx' });
    $('#bf').onsubmit = async e => { e.preventDefault(); const w = $('#bw').value.trim(); if (w.length < 3) return $('#be').textContent = ERR.no_reason; $('#bs').disabled = true; const r = await fn(w); if (r.error) { $('#bs').disabled = false; $('#be').textContent = ERR[r.error] || (r.error === 'busy' ? 'New guests are already at this table.' : ctx.msg(r)); return; } }; };
  // Closing with more than one way of paying
  function split(t, due, d, solo) {
    goal = due; disc = d; sheet(`<h2 class="sheet-h">Split payment</h2><form id="sp" class="stack" novalidate><div class="ln t"><span>${esc(t.label)}, to pay</span><span>${inr(due)}</span></div>${payRows([])}<p class="muted">Enter one amount, then tap Rest next to the other.</p><p class="err" id="be" role="alert"></p><button class="btn wide go" id="bs" disabled>${solo ? 'Paid. Hand over' : 'Paid. Close table'}</button><button type="button" class="btn wide line" data-a="back">Back to the table</button></form>`, { cls: 'spl' });
    payLine(); $('#sp').oninput = () => $('#bs').disabled = !payLine(); $('#sp').onsubmit = async e => { e.preventDefault(); if (!payLine()) return; $('#bs').disabled = true; const p = readPays(), ok = await ctx.close(t, p.length > 1 ? 'split' : p[0].m, disc, p.length > 1 ? p : null); if (!ok && $('#bs')) $('#bs').disabled = false; };
  }
  const acts = {
    ...pacts(ctx.mm),
    bill: (d, b) => { b.disabled = true; open(d.id, d.d === undefined ? null : +d.d).then(() => b.disabled = false); }, bshow: show, bedit: edit, bfix: edit,
    bprint: async (d, b) => {
      const id = cur.id, mm = mmOf(cur.cafe.paper_mm); let err = null; b.disabled = true;
      const got = async () => { const r = await ctx.raw('staff_bill_print', { p_session: id }); if (r.error) { err = ctx.msg(r); return null; } if (cur && cur.id === id) cur = r; return [r, await qrOf(r)]; };
      if (conf()) { b.textContent = 'Printing'; const ok = await send1(async () => { const g = await got(); return g && paper(...g); }, mm); b.disabled = false; b.textContent = 'Print bill'; toast(err || (ok ? 'Sent to the printer' : BAD), !!err || !ok); if (!ok) return; }
      else { const g = await got(); b.disabled = false; if (!g) return toast(err, true); printOut(paper(...g), mm); }
      ctx.done(); if (sheetCls() === 'bil' && cur && cur.id === id) show(); },
    bq: (d, b) => { const id = +d.id; q[id] = Math.max(0, Math.min(50, q[id] + +d.d)); const e = b.closest('.bl'); $('b', e).textContent = q[id]; e.classList.toggle('gone', !q[id]); sum(); $('#be').textContent = ''; },
    rest: d => { const i = $('#py-' + d.m), g = Math.round((gap() + num(i.value)) * 100) / 100; i.value = g > 0 ? g : ''; auto = null; i.dispatchEvent(new Event('input', { bubbles: true })); },
    bwhy: d => { $('#bw').value = d.t; $('#be').textContent = ''; },
    bopen: () => ask('Open the table again?', `Use this when ${esc(cur.label)} was closed by mistake. The payment you entered is cleared, so enter it again when you close the table.`, 'Open the table again', async w => { const r = await ctx.raw('staff_reopen', { p_session: cur.id, p_reason: w }); if (!r.error) { closeSheet(); toast(`${cur.label} is open again`); ctx.done(r); } return r; }, ['Closed by mistake', 'They want to order more', 'Wrong table']),
    bvoid: () => { const p = cur.pays.reduce((a, x) => a + +x.a, 0); ask(`Cancel bill ${cur.no || ''}?`, `The whole bill of ${inr(cur.bill.total)} is cancelled and leaves your sales.${p ? ` Give ${inr(p)} back to the guest.` : ''} This can't be undone.`, 'Cancel this bill', async w => { const r = await ctx.raw('staff_fix', { p_session: cur.id, p: { void: true, reason: w } }); if (!r.error) { cur = r; toast('Bill cancelled'); ctx.done(); show(); } return r; }, ['Entered twice', 'Guest left', 'Test bill']); },
  };
  const list = bs => bs.length ? `<div class="bls">${bs.map(b => `<button class="mi bi ${b.method === 'void' ? 'vo' : ''}" data-a="bill" data-id="${b.id}"><span class="grow"><b>${b.no ? `Bill ${b.no}` : 'Bill'}</b>, ${esc(b.label)}<br><small class="muted">${ctx.day ? date(b.at) + ', ' : ''}${clock(b.at)}, ${esc(b.by || '')}${b.fixes ? ', corrected' : ''}</small></span><span style="text-align:right"><b>${inr(b.total)}</b><br><small class="${b.method === 'unpaid' ? 'err' : 'muted'}">${paid(b)}</small></span></button>`).join('')}</div>` : '<p class="empty">No closed bills yet.</p>';
  return { open, split, acts, list };
}
