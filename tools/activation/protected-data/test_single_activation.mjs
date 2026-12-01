import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import worker from "./worker-protected-data.mjs";

// The actual activation SQL is exercised on a disposable in-memory database.
const sql = new DatabaseSync(":memory:");
sql.exec(readFileSync(new URL("../schema.sql", import.meta.url), "utf8"));
const DB = {
  prepare(statement) {
    const stmt = sql.prepare(statement);
    return { bind(...args) {
      return {
        async first() { return stmt.get(...args) ?? null; },
        async run() { const result=stmt.run(...args); return {meta:{changes:Number(result.changes)}}; },
      };
    } };
  },
};
const pkg = readFileSync(new URL("./demo/example.nxdata",import.meta.url)).subarray(20,36).toString("hex");
const key = readFileSync(new URL("./demo/PUBLIC-TEST-KEY.hex",import.meta.url),"utf8").trim();
const admin = "c".repeat(64); // synthetic test only
const deviceA = "a".repeat(64), deviceB = "b".repeat(64), game = "demo";
const env = {DB, ADMIN_TOKEN:admin, PROTECTED_DATA_KEYS:JSON.stringify({[game]:{[pkg]:key}})};
async function request(path,body,asAdmin=false) {
  const headers={"Content-Type":"application/json"};
  if(asAdmin)headers.Authorization="Bearer "+admin;
  const r=await worker.fetch(new Request("https://example.invalid"+path,{method:"POST",headers,body:JSON.stringify(body)}),env);
  assert.equal(r.headers.get("Cache-Control"),"no-store");
  return {status:r.status,body:await r.json()};
}
const a={game,installationToken:deviceA},b={game,installationToken:deviceB};
assert.equal((await request("/data-key",{...a,packageId:pkg})).status,403);
const issued=await request("/issue",{game},true);assert.equal(issued.status,201);
const {activationCode,licenseId}=issued.body;
const redeemed=await request("/redeem",{...a,activationCode});
assert.equal(redeemed.body.allowed,true);
assert.equal((await request("/check",a)).body.allowed,true);
const unlocked=await request("/data-key",{...a,packageId:pkg}); // no second activation code
assert.equal(unlocked.status,200);assert.equal(unlocked.body.keyHex,key);
assert.equal((await request("/redeem",{...b,activationCode})).status,403);
assert.equal((await request("/data-key",{...b,packageId:pkg})).status,403);
assert.equal((await request("/data-key",{...a,game:"other",packageId:pkg})).status,403);
assert.equal((await request("/data-key",{...a,packageId:"f".repeat(32)})).status,404);
assert.equal((await request("/revoke",{game,licenseId},true)).body.revoked,true);
assert.equal((await request("/check",a)).body.allowed,false);
assert.equal((await request("/data-key",{...a,packageId:pkg})).status,403);
sql.close();
console.log("PASS: one activation code unlocks app and authorized package, duplicate device and revoked license denied");
