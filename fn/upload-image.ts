// TeaMax: menu photo upload.
// The admin panel shrinks a photo in the browser, then posts the raw bytes here.
// Only a signed-in cafe admin can upload: the staff token in "x-staff-token" is
// checked against the database before anything is stored.
const URL_ = Deno.env.get("SUPABASE_URL")!;
const KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const BUCKET = "menu";
const MAX = 700_000; // bytes

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-staff-token",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const reply = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });
const auth = { apikey: KEY, Authorization: `Bearer ${KEY}` };

// Trust the bytes, not the name or the declared type.
function kind(b: Uint8Array): [string, string] | null {
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return ["jpg", "image/jpeg"];
  if (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return ["png", "image/png"];
  const s = (a: number, z: number) => String.fromCharCode(...b.slice(a, z));
  if (s(0, 4) === "RIFF" && s(8, 12) === "WEBP") return ["webp", "image/webp"];
  return null;
}

async function isAdmin(token: string): Promise<boolean> {
  if (!token) return false;
  const r = await fetch(`${URL_}/rest/v1/rpc/admin_check`, {
    method: "POST",
    headers: { ...auth, "Content-Type": "application/json" },
    body: JSON.stringify({ p_tok: token }),
  });
  return r.ok && (await r.json()) === true;
}

async function put(path: string, type: string, bytes: Uint8Array) {
  return await fetch(`${URL_}/storage/v1/object/${BUCKET}/${path}`, {
    method: "POST",
    headers: { ...auth, "Content-Type": type, "Cache-Control": "max-age=31536000" },
    body: bytes,
  });
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  if (req.method !== "POST") return reply({ error: "method" }, 405);
  if (!(await isAdmin(req.headers.get("x-staff-token") ?? ""))) return reply({ error: "auth" }, 401);

  const bytes = new Uint8Array(await req.arrayBuffer());
  if (bytes.length < 100 || bytes.length > MAX) return reply({ error: "size" }, 400);
  const k = kind(bytes);
  if (!k) return reply({ error: "type" }, 400);

  const path = `${crypto.randomUUID()}.${k[0]}`;
  const up = await put(path, k[1], bytes);
  if (!up.ok) {
    console.error("upload failed", up.status, await up.text());
    return reply({ error: "store" }, 500);
  }
  return reply({ url: `${URL_}/storage/v1/object/public/${BUCKET}/${path}` });
});
