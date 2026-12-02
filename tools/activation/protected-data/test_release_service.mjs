import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDecipheriv, createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import worker from "./worker-protected-data.mjs";

const dir = mkdtempSync(join(tmpdir(), "protected-release-"));
try {
  const input = join(dir, "authorized-sample.bin");
  const plain = Buffer.from("public original test content\n".repeat(70000));
  writeFileSync(input, plain);
  const out = join(dir, "public"), privateDir = join(dir, "private");
  const result = spawnSync("python3", [
    fileURLToPath(new URL("./prepare_release.py", import.meta.url)),
    "--game", "test-app", "--public-dir", out, "--private-dir", privateDir, input,
  ], { encoding: "utf8" });
  assert.equal(result.status, 0, result.stderr);
  const record = JSON.parse(readFileSync(join(out, "manifest.json"), "utf8")).files[0];
  const packageBytes = readFileSync(join(out, record.file));
  const secret = readFileSync(join(privateDir, "PROTECTED_DATA_KEYS.json"), "utf8");
  const token = "a".repeat(64);
  let revoked = false;
  const env = {
    PROTECTED_DATA_KEYS: secret,
    DB: { prepare() { return {bind(game, hash) { return {
      async first() { return !revoked && game === "test-app" &&
        hash === createHash("sha256").update(token).digest("hex") ? {ok:1} : null; }
    }; }}; }},
  };
  async function request(installationToken) {
    return worker.fetch(new Request("https://example.invalid/data-key", {
      method: "POST",
      body: JSON.stringify({game:"test-app", installationToken, packageId:record.packageId})
    }), env);
  }
  const unauthorized = await request("b".repeat(64));
  assert.equal(unauthorized.status, 403);
  const response = await request(token);
  assert.equal(response.status, 200);
  const {keyHex} = await response.json();
  // Independently verify every generated ciphertext chunk using the authorized server key.
  const header = packageBytes.subarray(0,44);
  const chunk = header.readUInt32BE(8);
  const size = Number(header.readBigUInt64BE(12));
  assert.equal(size, plain.length);
  let offset = 44;
  const blocks = [];
  for (let i = 0; i * chunk < size; i++) {
    const count = Math.min(chunk, size - i * chunk);
    const counter = Buffer.alloc(4); counter.writeUInt32BE(i);
    const length = Buffer.alloc(4); length.writeUInt32BE(count);
    const decipher = createDecipheriv("aes-256-gcm", Buffer.from(keyHex,"hex"),
      Buffer.concat([header.subarray(36,44), counter]));
    decipher.setAAD(Buffer.concat([header,counter,length]));
    decipher.setAuthTag(packageBytes.subarray(offset+count,offset+count+16));
    blocks.push(decipher.update(packageBytes.subarray(offset,offset+count)),decipher.final());
    offset += count+16;
  }
  assert.deepEqual(Buffer.concat(blocks), plain);
  assert.equal(offset, packageBytes.length);
  revoked = true;
  assert.equal((await request(token)).status, 403);
  console.log("PASS: newly encrypted generated release, live Worker code with test D1, same device key, revocation");
} finally {
  rmSync(dir,{recursive:true,force:true});
}
