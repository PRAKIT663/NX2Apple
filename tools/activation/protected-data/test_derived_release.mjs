import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, mkdirSync, readdirSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDecipheriv, createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import worker from "./worker-protected-data.mjs";

const dir=mkdtempSync(join(tmpdir(),"derived-protected-release-"));
try {
  const root="10".repeat(32); // synthetic public test root, never a production secret
  const roots=JSON.stringify({"own-app":root,"other-app":root});
  const source=join(dir,"source"), out=join(dir,"output");
  mkdirSync(join(source,"nested"),{recursive:true});
  const original=Buffer.from("original test data\n".repeat(90000));
  writeFileSync(join(source,"asset.bin"),original);
  writeFileSync(join(source,"nested","asset.bin"),Buffer.from("another original fixture"));
  const run=spawnSync("python3",[fileURLToPath(new URL("./pack_authorized_tree.py",import.meta.url)),
      "--app","own-app","--input",source,"--output",out],
      {encoding:"utf8",env:{...process.env,PROTECTED_DATA_ROOTS:roots}});
  assert.equal(run.status,0,run.stderr);
  assert.ok(!run.stdout.includes(root) && !run.stderr.includes(root));
  assert.deepEqual(readdirSync(out).sort(),["data","manifest.json"]);
  const manifestText=readFileSync(join(out,"manifest.json"),"utf8");
  assert.ok(!manifestText.includes(root));
  const records=JSON.parse(manifestText).files;
  assert.equal(records.length,2);
  assert.notEqual(records[0].packageId,records[1].packageId);
  const record=records.find(x=>x.originalName==="asset.bin");
  assert.equal(records.find(x=>x.originalName==="nested/asset.bin").file,"data/nested/asset.bin.nxdata");
  const encrypted=readFileSync(join(out,record.file));
  assert.ok(!encrypted.includes(original.subarray(0,128)));
  const installationToken="ab".repeat(32);
  let revoked=false;
  const env={PROTECTED_DATA_ROOTS:roots,DB:{prepare(){return {bind(game,hash){return {
    async first(){return !revoked && ["own-app","other-app"].includes(game)
      && hash===createHash("sha256").update(installationToken).digest("hex")?{ok:1}:null;}
  };}};}}};
  async function request(game,token=installationToken) {
    return worker.fetch(new Request("https://example.invalid/data-key",{
      method:"POST",body:JSON.stringify({game,installationToken:token,packageId:record.packageId})
    }),env);
  }
  assert.equal((await request("own-app","cd".repeat(32))).status,403);
  const reply=await request("own-app");
  assert.equal(reply.status,200);
  const key=(await reply.json()).keyHex;
  assert.ok(!manifestText.includes(key) && key!==root);
  const other=await request("other-app");
  assert.equal(other.status,200);
  assert.notEqual((await other.json()).keyHex,key);
  const header=encrypted.subarray(0,44),chunk=header.readUInt32BE(8);
  const size=Number(header.readBigUInt64BE(12));
  let offset=44; const blocks=[];
  for(let i=0;i*chunk<size;i++){
    const n=Math.min(chunk,size-i*chunk);
    const counter=Buffer.alloc(4); counter.writeUInt32BE(i);
    const length=Buffer.alloc(4); length.writeUInt32BE(n);
    const cipher=createDecipheriv("aes-256-gcm",Buffer.from(key,"hex"),
      Buffer.concat([header.subarray(36,44),counter]));
    cipher.setAAD(Buffer.concat([header,counter,length]));
    cipher.setAuthTag(encrypted.subarray(offset+n,offset+n+16));
    blocks.push(cipher.update(encrypted.subarray(offset,offset+n)),cipher.final());
    offset+=n+16;
  }
  assert.deepEqual(Buffer.concat(blocks),original);
  assert.equal(offset,encrypted.length);
  revoked=true;
  assert.equal((await request("own-app")).status,403);
  console.log("PASS: actual release packer and Worker derive same key, nested paths, app-separated keys, no exported secrets, revoked access");
} finally { rmSync(dir,{recursive:true,force:true}); }
