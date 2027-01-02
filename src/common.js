// Shared by the customer menu, waiter screen and admin panel.
import { PROJECT_URL, PUBLISHABLE_KEY } from './config.js';
const local = location.hostname === 'localhost';
const HOST = local ? location.origin : PROJECT_URL;
const KEY = PUBLISHABLE_KEY;
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const inr = n => '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 });
export const img = u => !u ? '' : /^https?:\/\//.test(u) ? esc(u) : '/' + esc(u);
export const store = {
  get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } },
  set(k, v) { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
};
export const sleep = ms => new Promise(r => setTimeout(r, ms));
export const lite = (navigator.deviceMemory && navigator.deviceMemory <= 2) || (navigator.connection && navigator.connection.saveData) || matchMedia('(prefers-reduced-motion:reduce)').matches;
if (lite) document.documentElement.classList.add('lite');

// Returns {error:'net'} when the network fails, throws nothing. Only safe-to-repeat calls are retried.
export async function rpc(fn, args = {}, retry = 0, ms = 15000) {
  for (let i = 0; ; i++) {
    const ctl = window.AbortController ? new AbortController() : null;
    const t = setTimeout(() => ctl && ctl.abort(), ms);
    try {
      const r = await fetch(`${HOST}/rest/v1/rpc/${fn}`, { method: 'POST', headers: { apikey: KEY, 'Content-Type': 'application/json' }, body: JSON.stringify(args), signal: ctl ? ctl.signal : undefined });
      const j = await r.json();
      if (r.ok) return j;
      if (j && j.message && !/^[a-z_]{2,24}$/.test(j.message) && fn !== 'report_fault') fault(`${fn}: ${j.message}`, 'database');
      if (r.status < 500) return { error: (j && j.message) || 'server' };
    } catch (e) {} finally { clearTimeout(t); }
    if (i >= retry) return { error: 'net' };
    await sleep(500 * (i + 1));
  }
}
// ---------- telling the admin when a screen breaks ----------
// Each problem is sent once per page load. Without internet it waits on the device.
let screen = '', tokOf = () => null; const told = new Set(), FQ = 'tm:flt', NOISE = /ResizeObserver|Script error|extension:|Failed to fetch|NetworkError|Load failed|AbortError|aborted|NotAllowedError|play\(\)|The operation was aborted|network error|transaction was aborted due to|WebSocket/i;
export function fault(m, src = '') { m = String(m || '').slice(0, 300); if (!screen || !m || NOISE.test(m) || told.has(m) || told.size > 12) return; told.add(m); const q = store.get(FQ) || []; if (q.length < 15) q.push({ m, src: String(src).slice(0, 300), at: Date.now() }); store.set(FQ, q); setTimeout(flush, 400); }
let fl = false; async function flush() { if (fl || !screen) return; const q = store.get(FQ) || []; if (!q.length) return; fl = true; const s = $(`script[src*=".js?v="]`), ver = s ? s.getAttribute('src').split('v=')[1] : '', x = q[0], r = await rpc('report_fault', { p_screen: screen, p_msg: x.m, p_src: x.src, p_ver: ver, p_ua: navigator.userAgent, p_tok: tokOf() }, 0); fl = false; if (r.error === 'net') return; store.set(FQ, (store.get(FQ) || []).slice(1)); if (q.length > 1) setTimeout(flush, 1500); }
export function watchFaults(name, tok) {
  screen = name; if (tok) tokOf = tok; const ours = s => String(s || '').includes(location.origin);
  const broke = () => { if ($('#brk') || $('#upd')) return; const b = document.createElement('button'); b.id = 'brk'; b.textContent = 'This screen had a problem. Tap to open it again.'; b.onclick = () => location.reload(); document.body.prepend(b); };
  addEventListener('error', e => { if (!e.message) return; const st = e.error && e.error.stack || ''; if (!ours(e.filename) && !ours(st)) return; fault(e.message, st ? st.split('\n').slice(0, 4).join(' ') : `${e.filename}:${e.lineno}:${e.colno}`); if (!NOISE.test(e.message)) broke(); });
  addEventListener('unhandledrejection', e => { const r = e.reason; if (!r || !r.stack || !ours(r.stack)) return; fault(r.message || String(r), r.stack.split('\n').slice(0, 4).join(' ')); });
  setInterval(flush, 60000); addEventListener('online', () => setTimeout(flush, 3000)); setTimeout(flush, 5000);
}
// Bills made on the counter tablet without internet have their own series: T-101, T-102 and so on.
export const bno = n => n >= 100000 ? 'T-' + (n - 100000) : n;

// For the moment a page is being closed: the browser sends it even after the page is gone.
export const bye = (fn, args) => { try { fetch(`${HOST}/rest/v1/rpc/${fn}`, { method: 'POST', keepalive: true, headers: { apikey: KEY, 'Content-Type': 'application/json' }, body: JSON.stringify(args) }).catch(() => {}); } catch (e) {} };
export async function upload(token, blob) {
  try {
    const r = await fetch(`${HOST}/functions/v1/upload-image`, { method: 'POST', headers: { apikey: KEY, 'x-staff-token': token, 'Content-Type': blob.type }, body: blob });
    return await r.json();
  } catch (e) { return { error: 'net' }; }
}

export async function backup(token, what) {
  try { const r = await fetch(`${HOST}/functions/v1/backup`, { method: 'POST', headers: { apikey: KEY, 'x-staff-token': token, 'Content-Type': 'application/json' }, body: JSON.stringify({ do: what }) }); return await r.json(); } catch (e) { return { error: 'net' }; }
}

// Tiny realtime client. Messages only say "something changed"; the data is always fetched through rpc().
export function live(onMsg) {
  let ws, ref = 0, beat, wait = 1000, topics = new Set(), up = false, pending = null;
  const url = HOST.replace('http', 'ws') + `/realtime/v1/websocket?apikey=${KEY}&vsn=1.0.0`;
  const send = (topic, event, payload = {}) => ws && ws.readyState === 1 && ws.send(JSON.stringify({ topic, event, payload, ref: String(++ref), join_ref: '1' }));
  const join = t => send('realtime:' + t, 'phx_join', { config: { broadcast: { self: false, ack: false }, presence: { key: '' }, postgres_changes: [], private: false } });
  const open = () => {
    clearInterval(beat);
    try { ws = new WebSocket(url); } catch (e) { return void setTimeout(open, 8000); }
    const mine = ws;
    ws.onopen = () => { wait = 1000; pending = null; topics.forEach(join); beat = setInterval(() => { if (pending) { try { mine.close(); } catch (e) {} return; } send('phoenix', 'heartbeat'); pending = String(ref); }, 25000); };
    ws.onmessage = e => {
      let m; try { m = JSON.parse(e.data); } catch (x) { return; }
      if (m.ref && m.ref === pending) pending = null;
      if (m.event === 'phx_reply' && m.topic !== 'phoenix' && m.payload.status === 'ok') { if (!up) { up = true; onMsg('up', ''); } }
      if (m.event === 'broadcast') onMsg(m.topic.slice(9), (m.payload && m.payload.event) || 'x');
    };
    ws.onclose = () => { if (mine !== ws) return; up = false; clearInterval(beat); setTimeout(open, wait + Math.random() * 500); wait = Math.min(wait * 2, 15000); };
    ws.onerror = () => { try { mine.close(); } catch (e) {} };
  };
  return { start: open, get up() { return up; }, set(list) { const n = new Set(list); topics.forEach(t => n.has(t) || send('realtime:' + t, 'phx_leave')); n.forEach(t => topics.has(t) || join(t)); topics = n; } };
}

let toastT;
export function toast(msg, bad) {
  let t = $('#toast'); if (!t) { t = document.createElement('div'); t.id = 'toast'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
  t.textContent = msg; t.className = 'on' + (bad ? ' bad' : ''); clearTimeout(toastT); toastT = setTimeout(() => t.className = '', bad ? 4500 : 2600);
}
export const clock = d => new Date(d).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' });
export const ago = (d, now = Date.now()) => Math.max(0, Math.floor((now - new Date(d)) / 60000));
const P = {
  menu: 'M4 6h16M4 12h16M4 18h10', copy: 'M9 9h11v11H9zM5 15H4V4h11v1', book: 'M12 6c-2-1.500-5-2-8-2v14c3 0 6 .5 8 2 2-1.500 5-2 8-2V4c-3 0-6 .5-8 2zM12 6v14', down: 'M6 9l6 6 6-6', addp: 'M9 11a3.500 3.500 0 100-7 3.500 3.500 0 000 7zM2.500 20c0-4 3-6 6.500-6s6.500 2 6.500 6M19 8v6M16 11h6', cart: 'M5 8h14l-1.2 11H6.2zM9 8V6a3 3 0 016 0v2', bell: 'M6 17V11a6 6 0 1112 0v6l1.5 2h-15zM10 21h4', bill: 'M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6',
  x: 'M6 6l12 12M18 6L6 18', search: 'M11 4a7 7 0 110 14 7 7 0 010-14zM16 16l4.5 4.5', plus: 'M12 5v14M5 12h14', minus: 'M5 12h14', people: 'M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM2.5 20c0-4 3-6 6.500-6s6.500 2 6.500 6M16 4.500a3.500 3.500 0 010 6.500M18 14c2.500.7 3.500 3 3.500 6',
  check: 'M5 12.500l4.500 4.500L19 7.500', water: 'M12 3c4 5 6 7.500 6 11a6 6 0 01-12 0c0-3.500 2-6 6-11z', fork: 'M7 3v7a2 2 0 004 0V3M9 12v9M17 3c-2 1-3 4-3 7h3zM17 10v11', clean: 'M4 20h16M7 20l2-9h6l2 9M12 3v8', chat: 'M4 5h16v11H9l-5 4z', pin: 'M12 21c5-6 7-9 7-12a7 7 0 10-14 0c0 3 2 6 7 12zM12 11.500a2.500 2.500 0 100-5 2.500 2.500 0 000 5', phone: 'M6 3h4l1.500 5-2.500 1.500a12 12 0 005.500 5.500L16 12.500l5 1.500v4c0 2-1.500 3-3 3C10 21 3 14 3 6c0-1.500 1-3 3-3z', star: 'M12 3l2.700 6 6.300.6-4.800 4.300 1.500 6.400L12 17l-5.700 3.300 1.500-6.400L3 9.600 9.300 9z', print: 'M7 9V3h10v6M7 17H4V9h16v8h-3M7 14h10v7H7z', move: 'M4 12h16M15 7l5 5-5 5', cog: 'M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4', edit: 'M4 20l1-4L16 5l3 3L8 19z', trash: 'M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13', chart: 'M5 20V10M12 20V4M19 20v-7', out: 'M14 4h5v16h-5M4 12h11M11 8l4 4-4 4',
};
export const uid = () => { const b = crypto.getRandomValues(new Uint8Array(16)); b[6] = b[6] & 15 | 64; b[8] = b[8] & 63 | 128; const h = [...b].map(x => x.toString(16).padStart(2, '0')).join(''); return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`; };
export const ic = n => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${P[n]}"/></svg>`;
export const dot = d => d ? `<i class="diet ${d}" role="img" aria-label="${{ veg: 'Vegetarian', egg: 'Contains egg', nonveg: 'Non-vegetarian' }[d]}"></i>` : '';

// These screens stay open for days. When a newer version is published, a line at the top offers it. Nothing reloads by itself.
export function updated(name) {
  const mine = ($(`script[src^="/${name}.js"]`) || { getAttribute() {} }).getAttribute('src'); let at = Date.now();
  const look = async () => { if (!mine || $('#upd') || document.hidden || Date.now() - at < 300000) return; at = Date.now(); try { const r = await fetch('/' + name, { cache: 'no-store' }), t = r.ok ? await r.text() : ''; if (!t.includes(`src="/${name}.js`) || t.includes(`src="${mine}"`)) return; const b = document.createElement('button'); b.id = 'upd'; b.textContent = 'TeaMax has been updated. Tap here to refresh.'; b.onclick = () => location.reload(); document.body.prepend(b); } catch (e) {} };
  setInterval(look, 60000); document.addEventListener('visibilitychange', look);
}

// Bottom sheet shared by every screen.
let sheetEl, onClose;
export function sheet(html, { cls = '', close = null, lock = false } = {}) {
  if (!sheetEl) {
    sheetEl = document.createElement('div'); sheetEl.id = 'sheet'; sheetEl.innerHTML = '<div class="shade"></div><div class="panel" role="dialog" aria-modal="true" tabindex="-1"></div>'; document.body.appendChild(sheetEl);
    $('.shade', sheetEl).addEventListener('click', () => sheetEl.dataset.lock || closeSheet());
    document.addEventListener('keydown', e => e.key === 'Escape' && isOpen() && !sheetEl.dataset.lock && closeSheet());
  }
  const was = isOpen(), p = $('.panel', sheetEl), same = was && p.dataset.cls === cls, y = same ? p.scrollTop : 0;
  p.className = 'panel ' + cls; p.dataset.cls = cls; p.innerHTML = (lock ? '' : `<button class="x" data-a="close" aria-label="Close">${ic('x')}</button>`) + html; p.scrollTop = y;
  if (lock) sheetEl.dataset.lock = 1; else delete sheetEl.dataset.lock;
  onClose = close; if (!was) { sheetEl.offsetWidth; sheetEl.classList.add('on'); document.body.classList.add('noscroll'); setTimeout(() => p.focus({ preventScroll: true }), 30); }
}
// Phone keyboards cover the bottom of the page without telling the layout, so sheets are lifted by hand.
if (window.visualViewport) { const vv = window.visualViewport, fit = () => { const k = vv.scale > 1.05 ? 0 : Math.max(0, innerHeight - vv.height - vv.offsetTop); document.documentElement.style.setProperty('--kb', (k > 80 ? k : 0) + 'px'); const f = document.activeElement; if (k > 80 && isOpen() && f && sheetEl.contains(f) && /INPUT|TEXTAREA|SELECT/.test(f.tagName)) setTimeout(() => f.scrollIntoView({ block: 'nearest' }), 60); }; vv.addEventListener('resize', fit); vv.addEventListener('scroll', fit); }
export const isOpen = () => !!sheetEl && sheetEl.classList.contains('on');
export const sheetCls = () => isOpen() ? $('.panel', sheetEl).dataset.cls : '';
export function closeSheet() { if (!isOpen()) return; sheetEl.classList.remove('on'); document.body.classList.remove('noscroll'); const f = onClose; onClose = null; f && f(); }
// The cafe's own payment QR with the amount filled in. upi_id is either name@bank or the whole upi:// link read from the counter QR.
export function upi(c) {
  const raw = String(c && c.upi_id || '').trim(), q = {}; (/^upi:/i.test(raw) ? raw.split('?')[1] || '' : 'pa=' + raw).split('&').forEach(x => { const i = x.indexOf('='); try { q[x.slice(0, i)] = decodeURIComponent(x.slice(i + 1)); } catch (e) {} });
  return /^[\w.-]+@[\w.-]+$/.test(q.pa || '') ? q : null;
}
export function payLink(c, amount, note) {
  const q = upi(c); if (!q || !(amount > 0)) return ''; const e = encodeURIComponent;
  return `upi://pay?pa=${q.pa}&pn=${e(c.upi_name || c.name || 'Cafe')}${/^\d{4}$/.test(q.mc || '') ? '&mc=' + q.mc : ''}${/^[\w-]{1,35}$/.test(q.tr || '') ? '&tr=' + q.tr : ''}&am=${Number(amount).toFixed(2)}&cu=INR&tn=${e(`TeaMax ${note}`.replace(/[^\w ]/g, '').slice(0, 40))}`;
}
export function qrSvg(text, level = 'M') {
  return new Promise((ok, no) => {
    const go = () => { const q = window.qrcode(0, level); q.addData(text); q.make(); const n = q.getModuleCount(); let d = ''; for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (q.isDark(r, c)) d += `M${c} ${r}h1v1h-1z`; ok(`<svg class="qr" viewBox="-2 -2 ${n + 4} ${n + 4}" shape-rendering="crispEdges" role="img" aria-label="QR code"><path fill="#fff" d="M-2-2h${n + 4}v${n + 4}h-${n + 4}z"/><path d="${d}"/></svg>`); };
    if (window.qrcode) return go(); const s = document.createElement('script'); s.src = '/qr.js'; s.onload = go; s.onerror = no; document.head.appendChild(s);
  });
}
// "Chicken, extra cheese" style line for an ordered item
export const extras = i => (i.a || []).map(x => '+ ' + esc(x)).join(', ');
// Rising and falling siren for an order nobody has answered.
export const siren = ac => { if (!ac || ac.state !== 'running') return; const t = ac.currentTime; for (let i = 0; i < 4; i++) { const o = ac.createOscillator(), g = ac.createGain(), d = t + i * .42; o.type = 'square'; o.frequency.setValueAtTime(700, d); o.frequency.linearRampToValueAtTime(1350, d + .36); g.gain.setValueAtTime(.0001, d); g.gain.exponentialRampToValueAtTime(.8, d + .03); g.gain.exponentialRampToValueAtTime(.0001, d + .4); o.connect(g); g.connect(ac.destination); o.start(d); o.stop(d + .41); } };
export const LABEL = { waiter: 'Call the waiter', water: 'Drinking water', cutlery: 'Cutlery or tissues', clean: 'Clean the table', bill: 'Bring the bill', paid: 'Says they have paid', other: 'Something else' };
export const actions = map => document.addEventListener('click', e => { const b = e.target.closest('[data-a]'); if (!b || b.disabled) return; const f = b.dataset.a === 'close' ? closeSheet : map[b.dataset.a]; if (f) { if (b.tagName === 'A' && b.getAttribute('href') === '#') e.preventDefault(); f(b.dataset, b, e); } });
