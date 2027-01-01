// One-tap printing: Chrome talks to a paired Bluetooth receipt printer itself (Web Serial), with no print window and no extra app.
// The bill is laid out by the browser, drawn as a picture, and sent as dots. So it looks the same on every printer, and the rupee sign always works.
import { $$, store, toast } from './common.js';
const KEY = 'tm:printer', wide = mm => +mm === 58 ? 384 : 576;
export const can = () => 'serial' in navigator;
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
    for (const v of el.querySelectorAll('svg')) { const b = v.getBoundingClientRect(), c = v.cloneNode(true); if (!b.width) continue; c.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); c.setAttribute('width', b.width * k); c.setAttribute('height', b.height * k); c.setAttribute('style', 'color:#000'); const i = new Image(); i.src = 'data:image/svg+xml,' + encodeURIComponent(c.outerHTML); await i.decode(); g.imageSmoothingEnabled = false; g.drawImage(i, b.left, b.top, b.width, b.height); }
    return cv;
  } finally { box.remove(); }
}
// Dots for ESC/POS printers. Empty stretches are sent as paper feed, which is quicker.
function bytes(cv, mm) {
  const W = cv.width, H = cv.height, n = W / 8, p = cv.getContext('2d').getImageData(0, 0, W, H).data, out = [0x1b, 0x40, 0x1b, 0x61, 0]; let gap = 0, band = [];
  const flush = () => { if (!band.length) return; out.push(0x1d, 0x76, 0x30, 0, n & 255, n >> 8, band.length & 255, band.length >> 8); for (const r of band) for (const x of r) out.push(x); band = []; };
  const feed = () => { while (gap > 0) { const x = Math.min(gap, 200); out.push(0x1b, 0x4a, x); gap -= x; } };
  for (let y = 0; y < H; y++) {
    const r = new Uint8Array(n); let any = false; for (let x = 0; x < W; x++) { const i = (y * W + x) * 4; if (p[i] * .3 + p[i + 1] * .59 + p[i + 2] * .11 < 150) { r[x >> 3] |= 128 >> (x & 7); any = true; } }
    if (any) { if (gap > 7) { flush(); feed(); } else while (gap > 0) { band.push(new Uint8Array(n)); gap--; } gap = 0; band.push(r); if (band.length >= 64) flush(); } else gap++;
  }
  flush(); out.push(0x1b, 0x64, 4); if (+mm !== 58) out.push(0x1d, 0x56, 66, 0); return new Uint8Array(out);
}

// ---------- the connection ----------
let port = null, idle = 0, line = Promise.resolve();
async function drop() { clearTimeout(idle); const p = port; port = null; if (p) try { await limit(p.close(), 3000); } catch (e) {} }
async function link() {
  clearTimeout(idle); if (port && port.writable) return port; await drop();
  const l = await navigator.serial.getPorts(), p = l[l.length - 1] || await navigator.serial.requestPort(); // asks again only if Chrome forgot the printer
  for (let i = 0; ; i++) try { await limit(p.open({ baudRate: 9600, bufferSize: 4096 }), 9000); break; } catch (e) { if (p.writable) break; if (i) throw e; await wait(700); } // small printers often miss the first try
  return port = p;
}
async function send(b) {
  const w = port.writable.getWriter(); try { for (let i = 0; i < b.length; i += 1024) await limit(w.write(b.subarray(i, i + 1024)), 9000); } catch (e) { w.abort().catch(() => {}); throw e; } finally { try { w.releaseLock(); } catch (e) {} }
  idle = setTimeout(() => queue(drop), 15000); // then let other devices use it
}
const queue = f => { const r = line.then(f); line = r.catch(() => {}); return r; };
export const BAD = "The printer isn't answering. Check that it's on, has paper and is near, and that no other app or device is using it.";
// make() gives the slip once the printer has answered, so a printer that is off never uses up a bill number. It may give null to stop.
export const send1 = (make, mm) => queue(async () => { try { await link(); const h = await make(); if (!h) return null; await send(bytes(await picture(h, mm), mm)); return true; } catch (e) { await drop(); return false; } });

// ---------- setting it up ----------
export const card = () => { const c = conf(), and = /Android/.test(navigator.userAgent); return !can() ? and ? '<div class="prn"><p><b>One-tap printing</b><br>Update Chrome and open this page in Chrome to print straight to your Bluetooth printer.</p></div>' : '' : c ? `<div class="prn"><p><b>Bluetooth printer is set up</b><br>Bills and kitchen slips print in one tap on this device.</p><label class="ck"><input type="checkbox" data-a="pauto" ${c.auto ? 'checked' : ''}> Print the kitchen slip by itself when an order is accepted</label><div class="prb"><button class="btn sm line" data-a="ptest">Test print</button><button class="link" data-a="poff">Remove printer</button></div></div>` : '<div class="prn"><p><b>One-tap printing</b><br>Pair the printer in this device\'s Bluetooth settings first. "Paired" is enough, it doesn\'t need to say connected.</p><div class="prb"><button class="btn sm" data-a="pset">Connect printer</button></div></div>'; };
const redraw = () => $$('.prn').forEach(e => e.outerHTML = card());
const test = mm => `<div class="pp1"><div class="ce"><h1>TeaMax Cafe</h1><p>The printer works.</p><p>₹ 1,234.00</p><h2>${+mm === 58 ? '2 inch (58 mm)' : '3 inch (80 mm)'} paper</h2><p>Both ends of the lines should be visible.</p></div></div>`;
export const pacts = mm => ({
  pset: async () => { let p; try { p = await navigator.serial.requestPort(); } catch (e) { return toast(e && e.name === 'NotFoundError' ? 'No printer chosen' : "Chrome couldn't open the printer list. Allow Nearby devices for Chrome in the device settings.", true); }
    await queue(drop); for (const o of await navigator.serial.getPorts()) if (o !== p && o.forget) try { await o.forget(); } catch (e) {} toast('Connecting'); const w = await mm(); if (await send1(() => test(w), w)) { store.set(KEY, { auto: false }); redraw(); toast('Printer is ready'); } else toast(BAD, true); },
  ptest: async (d, b) => { b.disabled = true; const w = await mm(), ok = await send1(() => test(w), w); b.disabled = false; toast(ok ? 'Sent to the printer' : BAD, !ok); },
  pauto: (d, b) => { store.set(KEY, { auto: b.checked }); toast(b.checked ? 'Kitchen slips will print by themselves' : 'Kitchen slips print when you tap Print'); },
  poff: async () => { await queue(drop); for (const o of await navigator.serial.getPorts()) if (o.forget) try { await o.forget(); } catch (e) {} store.set(KEY, null); redraw(); toast('Printer removed'); },
});
