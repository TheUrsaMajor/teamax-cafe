// One-tap printing: Chrome talks to a paired Bluetooth receipt printer itself (Web Serial, or Web Bluetooth for low energy printers), with no print window and no extra app.
// The bill is laid out by the browser, drawn as a picture, and sent as dots. So it looks the same on every printer, and the rupee sign always works.
import { $$, store, toast } from './common.js';
const KEY = 'tm:printer', wide = mm => +mm === 58 ? 384 : 576;
const ser = () => 'serial' in navigator, ble = () => 'bluetooth' in navigator;
// RawBT is an Android app that holds the printer for us. Tablets often pretend to be a desktop, so touch on Linux counts too.
const raw = () => /Android/.test(navigator.userAgent) || (navigator.maxTouchPoints > 0 && /Linux/.test(navigator.userAgent));
export const can = () => ser() || ble() || raw();
export const conf = () => can() && store.get(KEY) || null;
const wait = ms => new Promise(r => setTimeout(r, ms));
const limit = (p, ms) => Promise.race([p, wait(ms).then(() => { throw new Error('slow'); })]);

// ---------- picture of a slip ----------
async function picture(html, mm) {
  const box = document.createElement('div'), dots = wide(mm); box.className = 'ras w' + (+mm === 58 ? 58 : 80); box.innerHTML = html; document.body.appendChild(box);
  try {
    if (document.fonts) { await Promise.all(['500 12px Outfit', '700 12px Outfit', '400 21px "Lilita One"'].map(f => document.fonts.load(f).catch(() => {}))); await document.fonts.ready; }
    const el = box.firstElementChild, o = el.getBoundingClientRect(), k = dots / o.width, cv = document.createElement('canvas'); cv.width = dots; cv.height = Math.ceil(o.height * k) + 2;
    const g = cv.getContext('2d', { willReadFrequently: true }); g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height); g.scale(k, k); g.translate(-o.left, -o.top); g.fillStyle = '#000'; g.textBaseline = 'alphabetic';
    const r = document.createRange(), put = (n, a, b) => { r.setStart(n, a); r.setEnd(n, b); const l = [...r.getClientRects()].filter(x => x.width); if (l.length > 1 && b - a > 1) { for (let i = a; i < b; i++) put(n, i, i + 1); return; } if (!l.length) return; const m = g.measureText('x'), up = m.fontBoundingBoxAscent, dn = m.fontBoundingBoxDescent; g.fillText(n.data.slice(a, b), l[0].left, l[0].top + (l[0].height - up - dn) / 2 + up); };
    const t = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); while (t.nextNode()) { const n = t.currentNode; if (!n.data.trim() || n.parentElement.closest('svg')) continue; const s = getComputedStyle(n.parentElement); g.font = `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`; for (const w of n.data.matchAll(/\S+/g)) put(n, w.index, w.index + w[0].length); }
    for (const e of el.querySelectorAll('*')) {
      if (e.closest('svg')) continue; const s = getComputedStyle(e), b = e.getBoundingClientRect();
      for (const [side, x, y, w, h] of [['Top', b.left, b.top, b.width, 0], ['Bottom', b.left, b.bottom, b.width, 0], ['Left', b.left, b.top, 0, b.height], ['Right', b.right, b.top, 0, b.height]]) {
        const z = parseFloat(s[`border${side}Width`]), st = s[`border${side}Style`]; if (!z || st === 'none') continue; const d = Math.max(z, 1), X = side === 'Right' ? x - d : x, Y = side === 'Bottom' ? y - d : y;
        if (st === 'dashed') for (let i = 0; i < (w || h); i += 5) g.fillRect(X + (w ? i : 0), Y + (h ? i : 0), w ? Math.min(3, w - i) : d, h ? Math.min(3, h - i) : d); else g.fillRect(X, Y, w || d, h || d);
      }
    }
    // The QR is drawn in whole dots, so every square is the same size and it scans easily.
    for (const v of el.querySelectorAll('svg.qr')) { const b = v.getBoundingClientRect(), n = v.viewBox.baseVal.width, c = Math.floor(b.width * k / n), i = new Image(); i.src = 'data:image/svg+xml,' + encodeURIComponent(v.outerHTML.replace('<svg', `<svg xmlns="http://www.w3.org/2000/svg" width="${n * c}" height="${n * c}"`)); await i.decode(); g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(i, Math.round((dots - n * c) / 2), Math.round((b.top - o.top) * k + (b.height * k - n * c) / 2)); g.restore(); }
    for (const v of el.querySelectorAll('svg:not(.qr)')) { const b = v.getBoundingClientRect(), c = v.cloneNode(true); if (!b.width) continue; c.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); c.setAttribute('width', b.width * k); c.setAttribute('height', b.height * k); c.setAttribute('style', 'color:#000'); const i = new Image(); i.src = 'data:image/svg+xml,' + encodeURIComponent(c.outerHTML); await i.decode(); g.imageSmoothingEnabled = false; g.drawImage(i, b.left, b.top, b.width, b.height); }
    return cv;
  } finally { box.remove(); }
}
// Dots for ESC/POS printers. Empty space is sent as white dots: some small printers ignore the command to feed paper, which squeezes the lines together.
function bytes(cv, mm) {
  const W = cv.width, H = cv.height, n = W / 8, p = cv.getContext('2d').getImageData(0, 0, W, H).data, end = 40, out = [0x1b, 0x40, 0x1b, 0x61, 0];
  for (let y0 = 0; y0 < H + end; y0 += 64) { const h = Math.min(64, H + end - y0); out.push(0x1d, 0x76, 0x30, 0, n & 255, n >> 8, h, 0);
    for (let y = y0; y < y0 + h; y++) { const r = new Uint8Array(n); if (y < H) for (let x = 0; x < W; x++) { const i = (y * W + x) * 4; if (p[i] * .3 + p[i + 1] * .59 + p[i + 2] * .11 < 150) r[x >> 3] |= 128 >> (x & 7); } for (const x of r) out.push(x); } }
  out.push(0x1b, 0x64, 3); if (+mm !== 58) out.push(0x1d, 0x56, 66, 0); return new Uint8Array(out);
}

// ---------- the connection ----------
// Two kinds: ordinary Bluetooth (kind 'bt', a serial port) and low energy (kind 'le'). Both end up as {alive, write, close}.
let con = null, idle = 0, line = Promise.resolve(), le = null;
async function drop() { clearTimeout(idle); const c = con; con = null; if (c) try { await limit(c.close(), 3000); } catch (e) {} }
const forget = async but => { if (ser()) for (const o of await navigator.serial.getPorts()) if (o !== but && o.forget) try { await o.forget(); } catch (e) {} };
async function openBt() {
  const l = await navigator.serial.getPorts(), p = l[l.length - 1] || await navigator.serial.requestPort(); // asks again only if Chrome forgot the printer
  for (let i = 0; ; i++) try { await limit(p.open({ baudRate: 9600, bufferSize: 4096 }), 9000); break; } catch (e) { if (p.writable) break; if (i) throw e; await wait(700); } // small printers often miss the first try
  return { alive: () => !!p.writable, close: () => p.close(), write: async b => { const w = p.writable.getWriter(); try { for (let i = 0; i < b.length; i += 1024) await limit(w.write(b.subarray(i, i + 1024)), 9000); } catch (e) { w.abort().catch(() => {}); throw e; } finally { try { w.releaseLock(); } catch (e) {} } } };
}
// The services receipt printers use to take data, and the part of each that is written to.
const U = x => `0000${x}-0000-1000-8000-00805f9b34fb`, SV = [U('18f0'), U('ff00'), U('ffe0'), U('fff0'), U('ae30'), U('ae00'), U('fee7'), 'e7810a71-73ae-499d-8c15-faa9aef0c3f2', '49535343-fe7d-4ae5-8fa9-9fafd205e455', '6e400001-b5a3-f393-e0a9-e50e24dcca9e'];
const CH = [U('2af1'), U('ff02'), U('ffe1'), U('fff2'), U('ae01'), 'bef8d6c9-9c21-4c9e-b632-bd58c1009f9f', '49535343-8841-43f4-a8d4-ecbe34729bb3', '6e400002-b5a3-f393-e0a9-e50e24dcca9e'];
const pickLe = async () => le = await navigator.bluetooth.requestDevice({ acceptAllDevices: true, optionalServices: SV });
async function openLe() {
  if (!le && navigator.bluetooth.getDevices) { const want = (conf() || {}).id; le = (await navigator.bluetooth.getDevices().catch(() => [])).find(d => d.id === want) || null; }
  if (!le) await pickLe(); let g; for (let i = 0; ; i++) try { g = await limit(le.gatt.connect(), 12000); break; } catch (e) { if (i) throw e; await wait(700); }
  const all = []; for (const v of await limit(g.getPrimaryServices(), 9000)) for (const c of await v.getCharacteristics()) if (c.properties.write || c.properties.writeWithoutResponse) all.push(c);
  const c = all.find(c => CH.includes(c.uuid)) || all[0]; if (!c) { g.disconnect(); const e = new Error('kind'); e.kind = 1; throw e; }
  return { alive: () => le && le.gatt.connected, close: async () => g.disconnect(), write: async b => { for (let i = 0; i < b.length; i += 180) { const x = b.slice(i, i + 180); if (c.properties.write) await limit(c.writeValueWithResponse(x), 9000); else { await limit(c.writeValueWithoutResponse(x), 9000); await wait(18); } } } };
}
let kind = null;
async function link() { clearTimeout(idle); if (con && con.alive()) return; await drop(); con = await ((kind || (conf() || {}).kind) === 'le' ? openLe() : openBt()); }
async function send(b) { await con.write(b); idle = setTimeout(() => queue(drop), 15000); } // then let other devices use it
const queue = f => { const r = line.then(f); line = r.catch(() => {}); return r; };
export const BAD = "The printer isn't answering. Check that it's on, has paper and is near, and that no other app or device is using it.";
// make() gives the slip once the printer has answered, so a printer that is off never uses up a bill number. It may give null to stop.
// Hands the dots to RawBT, which prints them without a print window. Chrome offers the Play Store when the app is missing.
function rawbt(b) { let t = ''; for (let i = 0; i < b.length; i += 8192) t += String.fromCharCode(...b.subarray(i, i + 8192)); const a = document.createElement('a'); a.href = `intent:base64,${btoa(t)}#Intent;scheme=rawbt;package=ru.a402d.rawbtprinter;end;`; document.body.appendChild(a); a.click(); a.remove(); }
let why = '';
export const send1 = (make, mm) => queue(async () => { try { if ((kind || (conf() || {}).kind) === 'rb') { const h = await make(); if (!h) return null; rawbt(bytes(await picture(h, mm), mm)); return true; } await link(); const h = await make(); if (!h) return null; await send(bytes(await picture(h, mm), mm)); return true; } catch (e) { why = e && e.kind ? "That device isn't a printer this page can use. Pick another one from the list." : ''; await drop(); return false; } });

// ---------- setting it up ----------
export const card = () => {
  const c = conf(), two = ser() || ble(); if (!can()) return '';
  if (c) return `<div class="prn"><p><b>${c.kind === 'rb' ? 'Printing through RawBT' : 'Bluetooth printer is set up'}</b><br>Bills and kitchen slips print in one tap on this device.${c.kind === 'le' ? ' After this page is opened again, Chrome may ask you to pick the printer once.' : ''}</p>${c.kind === 'rb' ? '' : `<label class="ck"><input type="checkbox" data-a="pauto" ${c.auto ? 'checked' : ''}> Print the kitchen slip by itself when an order is accepted</label>`}<div class="prb"><button class="btn sm line" data-a="ptest">Test print</button><button class="link" data-a="poff">Remove printer</button></div></div>`;
  return `<div class="prn"><p><b>One-tap printing</b><br>Turn the printer on and pair it in this device's Bluetooth settings. "Paired" is enough, it doesn't need to say connected.</p><div class="prb">${ser() ? '<button class="btn sm" data-a="pset">Connect printer</button>' : ''}${ble() ? `<button class="btn sm ${ser() ? 'line' : ''}" data-a="pfind">Search nearby</button>` : ''}${raw() ? `<button class="btn sm ${two ? 'line' : ''}" data-a="praw">Use the RawBT app</button>` : ''}</div><p class="muted" style="margin-top:12px">${[ser() && ble() ? 'Printer not in the list? Tap Search nearby.' : '', raw() ? 'If RawBT already finds your printer, tap Use the RawBT app.' : '', raw() && !ser() ? 'Update Chrome to connect without RawBT.' : ''].filter(Boolean).join(' ')}</p></div>`;
};
const redraw = () => $$('.prn').forEach(e => e.outerHTML = card());
const test = mm => `<div class="pp1"><div class="ce"><h1>TeaMax Cafe</h1><p>The printer works.</p><p>₹ 1,234.00</p><h2>${+mm === 58 ? '2 inch (58 mm)' : '3 inch (80 mm)'} paper</h2><p>Both ends of the lines should be visible.</p></div></div>`;
const NEAR = "Chrome can't use Bluetooth. Turn Bluetooth on and allow Nearby devices for Chrome in the device settings.";
async function ready(mm, k, first) { await queue(drop); await first(); kind = k; toast('Connecting'); const w = await mm(), ok = await send1(() => test(w), w); if (ok) { store.set(KEY, { auto: false, kind: k, id: k === 'le' ? le.id : '' }); redraw(); toast(k === 'rb' ? 'Sent to RawBT' : 'Printer is ready'); } else { if (k === 'le') le = null; toast(why || BAD, true); } kind = null; }
export const pacts = mm => ({
  pset: async () => { let p; try { p = await navigator.serial.requestPort(); } catch (e) { return toast(e && e.name === 'NotFoundError' ? 'No printer chosen' : NEAR, true); } await ready(mm, 'bt', () => forget(p)); },
  pfind: async () => { try { await pickLe(); } catch (e) { return toast(e && e.name === 'NotFoundError' && !/adapter|permission/i.test(e.message) ? 'No printer chosen' : NEAR, true); } await ready(mm, 'le', () => {}); },
  praw: () => ready(mm, 'rb', () => {}),
  ptest: async (d, b) => { b.disabled = true; const w = await mm(), ok = await send1(() => test(w), w); b.disabled = false; toast(ok ? 'Sent to the printer' : BAD, !ok); },
  pauto: (d, b) => { store.set(KEY, { ...conf(), auto: b.checked }); toast(b.checked ? 'Kitchen slips will print by themselves' : 'Kitchen slips print when you tap Print'); },
  poff: async () => { await queue(drop); await forget(); if (le && le.forget) try { await le.forget(); } catch (e) {} le = null; store.set(KEY, null); redraw(); toast('Printer removed'); },
});
