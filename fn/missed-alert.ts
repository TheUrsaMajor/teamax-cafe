// TeaMax: sends missed-order notifications to staff phones.
// Only the cafe database calls this, with a secret it made itself; push_work refuses anything else.
import webpush from "npm:web-push@3.6.7";

const URL_ = Deno.env.get("SUPABASE_URL")!;
const KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const SITE = "https://teamax-cafe.vercel.app";
const HOSTS = /^https:\/\/(fcm\.googleapis\.com|([a-z0-9-]+\.)*push\.apple\.com|([a-z0-9-]+\.)*push\.services\.mozilla\.com|([a-z0-9-]+\.)*notify\.windows\.com)\//;
type Job = { endpoint: string; p256dh: string; auth: string; title: string; body: string; tag: string };

const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
async function rpc(fn: string, args: unknown) {
  const r = await fetch(`${URL_}/rest/v1/rpc/${fn}`, { method: "POST", headers: { apikey: KEY, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json" }, body: JSON.stringify(args) });
  return r.ok ? await r.json() : null;
}

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") return reply({ error: "method" }, 405);
  let hook = "";
  try { hook = String((await req.json()).hook ?? ""); } catch { /* falls through to the refusal below */ }
  let w = hook.length === 64 ? await rpc("push_work", { p_hook: hook }) : null;
  if (!w) return reply({ error: "auth" }, 401);
  if (w.need_keys) {
    const k = webpush.generateVAPIDKeys();
    await rpc("push_keys", { p_hook: hook, p_pub: k.publicKey, p_priv: k.privateKey });
    w = await rpc("push_work", { p_hook: hook });
    if (!w || w.need_keys) return reply({ error: "keys" }, 500);
  }
  const done = await Promise.all((w.jobs as Job[]).filter((j) => HOSTS.test(j.endpoint)).map(async (j) => {
    try {
      const r = await webpush.sendNotification({ endpoint: j.endpoint, keys: { p256dh: j.p256dh, auth: j.auth } }, JSON.stringify({ title: j.title, body: j.body, tag: j.tag }),
        { TTL: 300, urgency: "high", timeout: 8000, vapidDetails: { subject: SITE, publicKey: w.pub, privateKey: w.priv } });
      return r.statusCode;
    } catch (e) {
      const code = (e as { statusCode?: number }).statusCode ?? 0;
      if (code === 404 || code === 410) await rpc("push_gone", { p_hook: hook, p_endpoint: j.endpoint });
      else console.error("push failed", code, String((e as { body?: string }).body ?? e).slice(0, 200));
      return code;
    }
  }));
  return reply({ sent: done });
});
