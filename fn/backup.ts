// TeaMax: one full copy of the cafe's data, replaced every day.
// Called by the database timer (with a secret the database made itself) or by a signed-in admin.
// The new copy is written beside the old one, read back and counted, and only then takes its place.
const URL_ = Deno.env.get("SUPABASE_URL")!;
const KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const BUCKET = "backups", FILE = "teamax-backup.ndjson.gz", NEW = "incoming.ndjson.gz", PAGE = 2000;

const cors = { "Access-Control-Allow-Origin": "https://teamax-cafe.vercel.app", "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-staff-token", "Access-Control-Allow-Methods": "POST, OPTIONS" };
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json", "Cache-Control": "no-store" } });
const auth = { apikey: KEY, Authorization: `Bearer ${KEY}` };
const rpc = async (fn: string, args: unknown) => {
  const r = await fetch(`${URL_}/rest/v1/rpc/${fn}`, { method: "POST", headers: { ...auth, "Content-Type": "application/json" }, body: JSON.stringify(args) });
  if (!r.ok) throw new Error(`${fn} ${r.status}`);
  return await r.json();
};
const store = (path: string, init: RequestInit = {}) => fetch(`${URL_}/storage/v1/${path}`, { ...init, headers: { ...auth, ...(init.headers ?? {}) } });
const put = async (name: string, bytes: Uint8Array) => {
  const r = await store(`object/${BUCKET}/${name}`, { method: "POST", headers: { "Content-Type": "application/gzip", "x-upsert": "true", "Cache-Control": "no-store" }, body: bytes });
  if (!r.ok) throw new Error(`store ${r.status}`);
};
const lines = async (b: ReadableStream<Uint8Array>) => {
  let n = 0;
  for await (const c of b.pipeThrough(new DecompressionStream("gzip"))) for (const x of c) if (x === 10) n++;
  return n;
};

async function run(hook: string | null) {
  const b = await rpc("backup_begin", { p_hook: hook });
  // By the timer only: a day with fewer bills than the copy we hold means something was lost, so the good copy is kept.
  if (hook && b.bills < b.was) throw new Error(`there are now ${b.bills} bills but the last backup has ${b.was}, so the old backup was kept. If you removed them on purpose, tap Back up now`);
  const gz = new CompressionStream("gzip"), w = gz.writable.getWriter(), enc = new TextEncoder(), got = new Response(gz.readable).arrayBuffer();
  let total = 0;
  const line = async (v: unknown) => { await w.write(enc.encode(JSON.stringify(v) + "\n")); total++; };
  await line({ teamax: 1, at: new Date().toISOString(), tables: b.tables });
  for (const t of b.tables as string[]) for (let off = 0; ; off += PAGE) {
    const rows = await rpc("backup_page", { p_table: t, p_off: off, p_lim: PAGE });
    for (const r of rows) await line({ t, r });
    if (rows.length < PAGE) break;
  }
  await w.close();
  const bytes = new Uint8Array(await got);
  await put(NEW, bytes);
  const back = await store(`object/${BUCKET}/${NEW}`);
  if (!back.ok || await lines(back.body!) !== total) throw new Error("the copy did not read back correctly");
  await put(FILE, bytes);
  await store(`object/${BUCKET}/${NEW}`, { method: "DELETE" });
  await rpc("backup_done", { p_total: total - 1, p_bills: b.bills, p_bytes: bytes.length, p_err: null });
  return { ok: true, total: total - 1, bytes: bytes.length };
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  if (req.method !== "POST") return reply({ error: "method" }, 405);
  let j: { hook?: string; do?: string } = {};
  try { j = await req.json() ?? {}; } catch { /* refused below */ }
  const hook = typeof j.hook === "string" && j.hook.length === 64 ? j.hook : null;
  try {
    if (hook) await rpc("backup_begin", { p_hook: hook });
    else if (!(await rpc("admin_check", { p_tok: req.headers.get("x-staff-token") ?? "" }))) throw 0;
  } catch { return reply({ error: "auth" }, 401); }
  if (!hook && j.do === "link") {
    const r = await store(`object/sign/${BUCKET}/${FILE}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ expiresIn: 120 }) });
    if (!r.ok) return reply({ error: "none" }, 404);
    const u = (await r.json()).signedURL as string;
    return reply({ url: `${URL_}/storage/v1${u}&download=TeaMax-backup-${new Date(Date.now() + 19800000).toISOString().slice(0, 10)}.ndjson.gz` });
  }
  if (!hook && j.do !== "run") return reply({ error: "bad" }, 400);
  try { return reply(await run(hook)); } catch (e) {
    const m = e instanceof Error ? e.message : "unknown"; console.error("backup", m);
    try { await rpc("backup_done", { p_total: 0, p_bills: 0, p_bytes: 0, p_err: m }); } catch { /* the page will show that the backup is old */ }
    return reply({ error: "failed" }, 500);
  }
});
