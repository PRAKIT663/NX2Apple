const slug = /^[a-z0-9-]{1,64}$/;
const token = /^[a-f0-9]{64}$/;
const code = /^[a-f0-9]{36}$/;
const id = /^[a-f0-9]{32}$/;
const hex = bytes => Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
const random = length => hex(crypto.getRandomValues(new Uint8Array(length)));
const digest = async value => hex(new Uint8Array(
  await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value)),
));
const json = (body, status = 200) => Response.json(body, {
  status,
  headers: { "Cache-Control": "no-store" },
});

const issuerPage = `<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Naruto Activation</title>
<style>body{max-width:32rem;margin:3rem auto;padding:0 1rem;font:1rem/1.5 system-ui}label,input,button,textarea{display:block;margin:0.6rem 0;width:100%;box-sizing:border-box;font:inherit}input,button,textarea{padding:.7rem}textarea{min-height:6rem}</style>
<h1>ออกรหัส Naruto</h1><form id="form"><label>Admin token ของ Cloudflare<input id="admin" type="password" autocomplete="off" required></label><label>รหัสเครื่องจากเกม<input id="device" required></label><button>ออกรหัสเฉพาะเครื่อง</button></form><label>รหัส Activation<textarea id="result" readonly></textarea></label>
<script>document.querySelector('#form').onsubmit=async(e)=>{e.preventDefault();const result=document.querySelector('#result'),admin=document.querySelector('#admin');result.value='';try{const response=await fetch(location.pathname,{method:'POST',credentials:'omit',redirect:'error',headers:{Authorization:'Bearer '+admin.value.trim(),'X-Naruto-Device':document.querySelector('#device').value.trim()}});const data=await response.json();result.value=response.ok?data.activationCode:response.status===401?'ตรวจ Admin token อีกครั้ง':'ตรวจรหัสเครื่องอีกครั้ง';}catch{result.value='ติดต่อระบบออกรหัสไม่ได้';}finally{admin.value='';}}</script></html>`;
const offlineKeyPath = "/naruto/offline/public-key";
const offlineIssuePath = "/naruto/offline/issue";
const deviceUUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const to64 = bytes => btoa(String.fromCharCode(...new Uint8Array(bytes)));
const from64 = str => Uint8Array.from(atob(str), c => c.charCodeAt(0));

// Keep a single game-specific issuer in the existing private D1 binding. Only
// the authenticated issuance path reads the private part of the key.
async function publicKey(db) {
  await db.prepare("CREATE TABLE IF NOT EXISTS naruto_offline_issuer (id INTEGER PRIMARY KEY CHECK(id=1), pub TEXT NOT NULL, priv TEXT NOT NULL)").run();
  const select = () => db.prepare("SELECT pub FROM naruto_offline_issuer WHERE id=1").first("pub");
  const prior = await select();
  if (prior) return prior;
  const keys = await crypto.subtle.generateKey({name:"ECDSA", namedCurve:"P-256"}, true, ["sign","verify"]);
  const pub = to64(await crypto.subtle.exportKey("raw", keys.publicKey));
  const priv = to64(await crypto.subtle.exportKey("pkcs8", keys.privateKey));
  await db.prepare("INSERT OR IGNORE INTO naruto_offline_issuer (id,pub,priv) VALUES (1,?,?)").bind(pub, priv).run();
  return await select();
}

// Workers returns r||s. Apple's SecKeyVerifySignature expects ASN.1 DER.
function signatureDER(signature) {
  const raw = new Uint8Array(signature);
  if (raw.length !== 64) throw new Error("Unexpected signature size");
  function integer(bytes) {
    let start = 0;
    while (start < bytes.length - 1 && bytes[start] === 0) start++;
    const part = Array.from(bytes.subarray(start));
    if (part[0] >= 128) part.unshift(0);
    return [2, part.length, ...part];
  }
  const body = [...integer(raw.subarray(0,32)), ...integer(raw.subarray(32))];
  return Uint8Array.from([48, body.length, ...body]);
}

async function narutoOffline(request, env, path) {
  if (path === offlineKeyPath) {
    if (request.method !== "GET") return json({error:"method_not_allowed"}, 405);
    return json({game:"naruto-storm-4-a16", publicKey:await publicKey(env.DB)});
  }
  if (request.method === "GET") return new Response(issuerPage, {headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store","Referrer-Policy":"no-referrer","Content-Security-Policy":"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'"}});
  if (request.method !== "POST") return json({error:"method_not_allowed"}, 405);
  if (!token.test(env.ADMIN_TOKEN ?? "") || request.headers.get("Authorization") !== "Bearer " + env.ADMIN_TOKEN) {
    return json({error:"unauthorized"}, 401);
  }
  // No body is needed. The owner's client sends only a fixed-size device ID.
  const device = request.headers.get("X-Naruto-Device") ?? "";
  if (!deviceUUID.test(device)) return json({error:"invalid_device"}, 400);
  await publicKey(env.DB);
  const encoded = await env.DB.prepare("SELECT priv FROM naruto_offline_issuer WHERE id=1").first("priv");
  const key = await crypto.subtle.importKey("pkcs8", from64(encoded), {name:"ECDSA", namedCurve:"P-256"}, false, ["sign"]);
  const msg = new TextEncoder().encode("Naruto-Storm4-A16/offline/v1/" + device.toUpperCase());
  const sig = await crypto.subtle.sign({name:"ECDSA", hash:"SHA-256"}, key, msg);
  return json({activationCode:to64(signatureDER(sig))}, 201);
}

export default {
  async fetch(request, env) {
    const route = new URL(request.url).pathname;
    if (route === offlineKeyPath || route === offlineIssuePath) return narutoOffline(request, env, route);
    if (request.method !== "POST") return json({ error: "method_not_allowed" }, 405);
    const path = new URL(request.url).pathname;
    if (!["/issue", "/redeem", "/check", "/revoke"].includes(path)) {
      return json({ error: "not_found" }, 404);
    }
    if (path === "/issue" || path === "/revoke") {
      const bearer = request.headers.get("Authorization") ?? "";
      if (!token.test(env.ADMIN_TOKEN ?? "") || bearer !== "Bearer " + env.ADMIN_TOKEN) {
        return json({ error: "unauthorized" }, 401);
      }
    }

    let data;
    try {
      const reader = request.body?.getReader();
      if (!reader) return json({ error: "invalid_request" }, 400);
      let size = 0;
      const decoder = new TextDecoder();
      let input = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > 4096) {
          await reader.cancel();
          return json({ error: "request_too_large" }, 413);
        }
        input += decoder.decode(value, { stream: true });
      }
      data = JSON.parse(input + decoder.decode());
    } catch {
      return json({ error: "invalid_request" }, 400);
    }
    const { game, activationCode, installationToken, licenseId } = data ?? {};
    if (typeof game !== "string" || !slug.test(game)) return json({ error: "invalid_game" }, 400);

    const now = Math.floor(Date.now() / 1000);
    const db = env.DB;
    if (path === "/issue") {
      const newId = random(16);
      const newCode = random(18);
      const expiresAt = now + 86400;
      await db.prepare("INSERT INTO licenses (id, game, code_hash, expires_at) VALUES (?, ?, ?, ?)")
        .bind(newId, game, await digest(newCode), expiresAt).run();
      return json({ licenseId: newId, activationCode: newCode, expiresAt }, 201);
    }
    if (path === "/revoke") {
      if (typeof licenseId !== "string" || !id.test(licenseId)) return json({ error: "invalid_id" }, 400);
      const result = await db.prepare("UPDATE licenses SET revoked = 1 WHERE id = ? AND game = ? AND revoked = 0")
        .bind(licenseId, game).run();
      return json({ revoked: result.meta.changes === 1 });
    }
    if (typeof installationToken !== "string" || !token.test(installationToken)) {
      return json({ error: "invalid_installation" }, 400);
    }
    const installation = await digest(installationToken);
    if (path === "/check") {
      const found = await db.prepare("SELECT 1 FROM licenses WHERE game = ? AND installation_hash = ? AND revoked = 0")
        .bind(game, installation).first();
      return json({ allowed: Boolean(found) });
    }
    if (typeof activationCode !== "string" || !code.test(activationCode)) {
      return json({ error: "invalid_code" }, 400);
    }
    // A retry by the same installation succeeds. A second installation cannot claim this code.
    const result = await db.prepare(`
      UPDATE licenses SET installation_hash = ?
      WHERE game = ? AND code_hash = ? AND revoked = 0
        AND (installation_hash = ? OR (installation_hash IS NULL AND expires_at > ?))
        AND NOT EXISTS (
          SELECT 1 FROM licenses AS other
          WHERE other.game = licenses.game AND other.installation_hash = ?
            AND other.id != licenses.id AND other.revoked = 0
        )
    `).bind(installation, game, await digest(activationCode), installation, now, installation).run();
    const allowed = result.meta.changes === 1;
    return json({ allowed }, allowed ? 200 : 403);
  },
};
