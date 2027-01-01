// Turns on notifications on this phone, so a missed order reaches it even when no TeaMax screen is open.
import { rpc, toast } from './common.js';
const can = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
const ios = () => /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const bytes = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
const worker = async () => { await navigator.serviceWorker.register('/sw.js'); return navigator.serviceWorker.ready; };
const sub = async () => { const r = await navigator.serviceWorker.getRegistration('/'); return r ? r.pushManager.getSubscription() : null; };
const save = (tok, s) => { const k = s.toJSON().keys; return rpc('staff_push_on', { p_tok: tok, p_endpoint: s.endpoint, p_key: k.p256dh, p_auth: k.auth }, 1); };
let on = false;
export const pushBox = () => `<div class="pb" id="pb">${!can() ? `<p class="muted">${ios() ? 'To get alerts on this iPhone or iPad: tap Share, then "Add to Home Screen", and open TeaMax from there.' : "This browser can't show alerts. Use Chrome on Android, or your computer."}</p>`
  : Notification.permission === 'denied' ? '<p class="muted">Notifications are blocked for this site on this device. Allow them in the browser\'s site settings, then come back.</p>'
  : on ? '<p><b>This device gets missed-order alerts</b>, even when this page is closed.</p><div class="row"><button type="button" class="btn sm line" data-a="pushtest">Send a test</button><button type="button" class="link" data-a="pushoff">Turn off</button></div>'
  : '<p>Get an alert on this device when an order is missed, even when this page is closed.</p><button type="button" class="btn sm" data-a="pushon">Turn on alerts here</button>'}</div>`;
const draw = () => { const e = document.getElementById('pb'); if (e) e.outerHTML = pushBox(); };
// Called after every sign-in: a phone that had alerts on keeps them.
export async function pushSync(tok) { try { if (!can() || Notification.permission !== 'granted') return; const s = await sub(); if (!s) return; const r = await save(tok, s); on = !r.error; draw(); } catch (e) {} }
export const pushActions = tok => ({
  pushon: async (d, b) => {
    b.disabled = true; b.textContent = 'One moment';
    try {
      if (await Notification.requestPermission() !== 'granted') { toast('Allow notifications to get these alerts', true); return draw(); }
      const k = await rpc('staff_push_key', { p_tok: tok() }, 1); if (!k.key) throw 0;
      const w = await worker(); let s = await w.pushManager.getSubscription(); if (!s) s = await w.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(k.key) });
      const r = await save(tok(), s); if (r.error) throw 0; on = true; toast('Alerts are on for this device');
    } catch (e) { toast("Couldn't turn on alerts. Check the internet and try again.", true); } draw();
  },
  pushoff: async () => { try { const s = await sub(); if (s) { await rpc('staff_push_off', { p_tok: tok(), p_endpoint: s.endpoint }, 1); await s.unsubscribe(); } } catch (e) {} on = false; draw(); toast('Alerts are off for this device'); },
  pushtest: async (d, b) => { b.disabled = true; setTimeout(() => b.disabled = false, 6000); const s = await sub(), r = s ? await rpc('staff_push_test', { p_tok: tok(), p_endpoint: s.endpoint }, 0) : { error: 1 }; toast(r.error ? "Couldn't send a test. Turn alerts off and on again." : 'Test sent. It should arrive in a few seconds.', !!r.error); },
});
