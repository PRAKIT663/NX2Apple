import {test} from "node:test";
import assert from "node:assert/strict";
import {handleOfflineLease,installationHash} from "./offline-worker.mjs";
const keys=await crypto.subtle.generateKey({name:"ECDSA",namedCurve:"P-256"},true,["sign","verify"]);
const priv=Buffer.from(await crypto.subtle.exportKey("pkcs8",keys.privateKey)).toString("base64url");
const pub=Buffer.from(await crypto.subtle.exportKey("raw",keys.publicKey)).toString("base64url");
const env={OFFLINE_LICENSE_SIGNING_KEY:priv};
const appID="original-fixture",installationToken="a".repeat(64),hash=await installationHash(installationToken);
const time=1800000000;
const active=async (app,install)=>app===appID&&install===hash;
const req=(body,method="POST")=>new Request("https://example.invalid/offline-lease",{method,headers:{"Content-Type":"application/json"},...(method==="POST"?{body:JSON.stringify(body)}:{})});
const run=(body,gate=active,secrets=env)=>handleOfflineLease(req(body),secrets,gate,()=>time);
test("only active exact app/installation receives a 24h signed receipt",async()=>{
  const r=await run({appID,installationToken}); assert.equal(r.status,200);
  const {receipt}=await r.json(); const [v,p,s]=receipt.split(".");
  assert.equal(v,"NXOL1"); const claims=JSON.parse(Buffer.from(p,"base64url"));
  assert.deepEqual(claims,{v:1,appID,installationHash:hash,issuedAt:time,expiresAt:time+86400});
  assert(await crypto.subtle.verify({name:"ECDSA",hash:"SHA-256"},keys.publicKey,Buffer.from(s,"base64url"),new TextEncoder().encode(v+"."+p)));
  assert.equal(r.headers.get("cache-control"),"no-store");
});
test("unknown, cross-app and revoked installations denied",async()=>{
  for(const [body,gate] of [[{appID,installationToken:"b".repeat(64)},active],[{appID:"other",installationToken},active],[{appID,installationToken},async()=>false]])
    assert.equal((await run(body,gate)).status,403);
});
test("bad input and missing secret fail closed",async()=>{
  assert.equal((await run({appID,installationToken:"bad"})).status,400);
  assert.equal((await run({appID,installationToken,padding:"x".repeat(4096)})).status,400);
  assert.equal((await run({appID,installationToken},active,{})).status,503);
  assert.equal((await handleOfflineLease(req({},"GET"),env,active)).status,405);
});
// The fixture file contains only a synthetic receipt and ephemeral PUBLIC key.
if(process.env.NX_OFFLINE_FIXTURE){
  const {writeFileSync}=await import("node:fs");
  const {receipt}=await (await run({appID,installationToken})).json();
  writeFileSync(process.env.NX_OFFLINE_FIXTURE,JSON.stringify({receipt,publicKey:pub,appID,installationToken,time}));
}
test("existing routes stay delegated; new route never changes D1",async()=>{
  const {default:worker}=await import("./worker-candidate.mjs");
  const check=await worker.fetch(new Request("https://example.invalid/check",{method:"GET"}),{});
  assert.equal(check.status,405);
  const db={prepare(sql){assert.match(sql,/SELECT 1 FROM licenses/);return {bind(app,h){assert.equal(app,appID);assert.equal(h,hash);return {async first(){return null;}};}};}};
  const response=await worker.fetch(req({appID,installationToken}),{...env,DB:db});
  assert.equal(response.status,403);
});
