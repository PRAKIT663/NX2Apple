import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import worker from "./worker-protected-data.mjs";

// Only the public demonstration fixture and fake database are used.
const packageId = readFileSync(new URL("./demo/example.nxdata", import.meta.url)).subarray(20,36).toString("hex");
const keyHex = readFileSync(new URL("./demo/PUBLIC-TEST-KEY.hex", import.meta.url),"utf8").trim();
const installationToken = "a".repeat(64);
const other = "b".repeat(64);
const hash = v=>createHash("sha256").update(v).digest("hex");
let revoked=false;
const db = {prepare(sql){
  assert.match(sql,/SELECT 1 FROM licenses/);
  assert.match(sql,/revoked = 0/);
  return {bind(game, installation){
    return {async first(){return !revoked&&game==="demo"&&installation===hash(installationToken)?{ok:1}:null;}};
  }};
}};
const env={DB:db,PROTECTED_DATA_KEYS:JSON.stringify({demo:{[packageId]:keyHex}})};
async function req(fields,environment=env,path="/data-key"){
  const result=await worker.fetch(new Request("https://example.invalid"+path,{
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(fields)
  }),environment);
  assert.equal(result.headers.get("Cache-Control"),"no-store");
  return {status:result.status,body:await result.json()};
}
const good={game:"demo",installationToken,packageId};
let answer=await req(good);
assert.equal(answer.status,200);assert.equal(answer.body.keyHex,keyHex);
assert.equal(answer.body.packageId,packageId);assert.ok(answer.body.expiresAt>Math.floor(Date.now()/1000));
for (const fields of [
  {...good,installationToken:other},{...good,game:"different-game"},{...good,packageId:"f".repeat(32)},
  {...good,packageId:"not-a-package"},{...good,installationToken:"invalid"}
]) {
  answer=await req(fields);assert.notEqual(answer.status,200);assert.equal(answer.body.keyHex,undefined);
}
answer=await req(good,{DB:db,PROTECTED_DATA_KEYS:"bad json"});
assert.equal(answer.status,503);assert.equal(answer.body.keyHex,undefined);
answer=await req(good,{DB:db});assert.equal(answer.status,404);assert.equal(answer.body.keyHex,undefined);
revoked=true;answer=await req(good);assert.equal(answer.status,403);assert.equal(answer.body.keyHex,undefined);
answer=await req(good,env,"/check");assert.equal(answer.body.allowed,false);
console.log("PASS: approved installation, package scoping, malformed request, missing config, revoked access");
