// The "Browse menu" sheet: groups, their sections, and the items inside each one. Used by the customer menu, waiter screen and admin panel.
import { $, $$, esc, img, inr, ic, dot, sheet, closeSheet } from './common.js';
const CUT = /img\/(chai|coffee|coldcoffee|burger|sandwich|combo)\.webp$|img\/(seafood|hotchocolate)\.svg$/;
export const imgCls = u => CUT.test(u || '') ? 'cut' : '';
const row = r => `<div class="br ${r.on ? 'on' : ''}"><button class="bj" data-a="jump" data-id="${r.id}">${r.pic ? `<img class="${imgCls(r.pic)}" loading="lazy" decoding="async" width="46" height="46" src="${img(r.pic)}" alt="">` : `<i style="background:${esc(r.color)}"></i>`}<span><b>${esc(r.name)}</b><small id="n-${r.id}">${r.count}</small></span></button><button class="bf" data-a="fold" data-id="${r.id}" data-n="${esc(r.name)}" aria-expanded="false" aria-label="Show items in ${esc(r.name)}">${ic('down')}</button></div><ul id="f-${r.id}" hidden>${r.items}</ul>`;
// secs: [{ id, name, group, pic, color, count, items, on }]. Sections without a group come first when top is set, otherwise under "More".
export function browse(secs, note) {
  const top = secs.filter(s => s.top), groups = []; secs.filter(s => !s.top).forEach(s => { const n = s.group || 'More'; let g = groups.find(x => x.n === n); if (!g) groups.push(g = { n, l: [] }); g.l.push(s); });
  sheet(`<div class="bh"><h2 class="sheet-h">Full menu</h2></div><p class="muted">${note}</p>${top.map(row).join('')}${groups.map(g => `<h3 class="bg">${esc(g.n)}</h3>${g.l.map(row).join('')}`).join('')}`, { cls: 'browse' });
  const on = $('.br.on'); if (on) { const p = $('#sheet .panel'); p.scrollTop = Math.max(0, on.offsetTop - p.clientHeight / 2); }
}
export const fold = (d, b) => { const u = $('#f-' + d.id), open = u.hidden; u.hidden = !open; b.setAttribute('aria-expanded', open); b.setAttribute('aria-label', `${open ? 'Hide' : 'Show'} items in ${d.n}`); };

// ---------- waiter and admin menu lists ----------
const count = its => { const off = its.filter(i => !i.available).length; return `${its.length} item${its.length === 1 ? '' : 's'}${off ? `, <b class="err">${off} off</b>` : ''}`; };
const cost = i => i.variants.length ? 'From ' + inr(Math.min(...i.variants.map(v => +v.p))) : inr(i.price);
export const tools = (id, find) => `<input type="search" id="${id}" class="grow" placeholder="Search for an item" aria-label="Search for an item" value="${esc(find)}"><button class="btn" data-a="browse">${ic('book')} Browse menu</button>`;
// act: what the on/off switch calls. all: also list hidden sections and items (admin).
export function panelBrowse(menu, act, all) {
  const bar = $('.bar').offsetHeight + ($('.tools') ? $('.tools').offsetHeight : 0), cur = $$('.mc').filter(e => e.getBoundingClientRect().top <= bar + 60).pop();
  browse(menu.cats.filter(c => all ? $('#c-' + c.id) || c.active : c.active).map(c => { const its = menu.items.filter(i => i.category_id === c.id && (all || i.active)); return { id: c.id, name: c.name + (c.active ? '' : ' (hidden)'), group: c.grp, pic: c.image_url, color: c.color, count: count(its), on: !!cur && cur.id === 'c-' + c.id, n: its.length, items: its.map(i => `<li class="sl"><button data-a="toitem" data-id="${i.id}">${dot(i.diet)}<span>${esc(i.name)}${i.active ? '' : ' (hidden)'}<small>${cost(i)}</small></span></button><button class="sw" role="switch" aria-checked="${i.available}" aria-label="${esc(i.name)} available" data-a="${act}" data-id="${i.id}"></button></li>`).join('') }; }).filter(s => all || s.n), "Tap a section to go there, or the arrow to see its items and turn them on or off.");
}
// Keeps every switch and count on screen the same after a change.
export function syncStock(menu, all) {
  menu.items.forEach(i => $$(`.sw[data-id="${i.id}"]`).forEach(b => b.setAttribute('aria-checked', i.available)));
  menu.cats.forEach(c => { const n = $('#n-' + c.id); if (n) n.innerHTML = count(menu.items.filter(i => i.category_id === c.id && (all || i.active))); });
}
export function goPanel(id, item) {
  closeSheet(); const e = $('#' + id); if (!e) return; const off = $('.bar').offsetHeight + $('.tools').offsetHeight;
  scrollTo(0, e.getBoundingClientRect().top + scrollY - off - (item ? innerHeight * .2 : 6)); if (item) { e.classList.remove('hit'); e.offsetWidth; e.classList.add('hit'); setTimeout(() => e.classList.remove('hit'), 1600); }
}
