// Generic online authorization receipt. Never issues a code, updates a license,
// or grants access without the application's existing active-installation check.
const slug = /^[a-z0-9-]{1,64}$/;
const tokenRE = /^[a-f0-9]{64}$/;
const b64url = bytes => btoa(String.fromCharCode(...bytes)).replaceAll("+","-").replaceAll("/","_").replace(/=+$/,"");
const decode = value => {
  if (typeof value !== "string" || !/^[A-Za-z0-9_-]{1,512}$/.test(value)) throw new Error("invalid key encoding");
  return Uint8Array.from(atob(value.replaceAll("-","+").replaceAll("_","/").padEnd(Math.ceil(value.length/4)*4,"=")), c=>c.charCodeAt(0));
};
const hex = bytes => Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
const enc = new TextEncoder();
const json = (value,status=200)=>Response.json(value,{status,headers:{"Cache-Control":"no-store"}});

export async function installationHash(token) {
  return hex(new Uint8Array(await crypto.subtle.digest("SHA-256",enc.encode(token))));
}
export async function mintOfflineReceipt(appID, installation, issuedAt, privateKey) {
  if (!slug.test(appID) || !tokenRE.test(installation) || !Number.isSafeInteger(issuedAt) || issuedAt<=0)
    throw new Error("invalid claims");
  const claims={v:1,appID,installationHash:installation,issuedAt,expiresAt:issuedAt+86400};
  const body="NXOL1."+b64url(enc.encode(JSON.stringify(claims)));
  const signature=new Uint8Array(await crypto.subtle.sign({name:"ECDSA",hash:"SHA-256"},privateKey,enc.encode(body)));
  if(signature.length!==64) throw new Error("unsupported signature representation");
  return body+"."+b64url(signature);
}
async function boundedBody(request) {
  const reader=request.body?.getReader();
  if (!reader) throw new Error("no body");
  let size=0; const chunks=[];
  try {
    for (;;) {
      const {value,done}=await reader.read(); if(done)break;
      size+=value.byteLength;
      if(size>4096){await reader.cancel();throw new Error("too large");}
      chunks.push(value);
    }
  } finally { reader.releaseLock(); }
  const bytes=new Uint8Array(size); let offset=0;
  for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
  return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
}
// Service must provide a read-only entitlement check for the exact app and
// hashed installation. Explicit denials never receive a cached/offline receipt.
export async function handleOfflineLease(request, env, isActive, now = () => Math.floor(Date.now()/1000)) {
  if(request.method!=="POST")return json({error:"method_not_allowed"},405);
  let data;
  try {data=await boundedBody(request);}catch{return json({error:"invalid_request"},400);}
  const {appID,installationToken}=data??{};
  if(typeof appID!=="string"||!slug.test(appID)||typeof installationToken!=="string"||!tokenRE.test(installationToken))
    return json({error:"invalid_request"},400);
  try {
    const installation=await installationHash(installationToken);
    if(!await isActive(appID,installation))return json({error:"not_authorized"},403);
    const pkcs8=decode(env.OFFLINE_LICENSE_SIGNING_KEY);
    const privateKey=await crypto.subtle.importKey("pkcs8",pkcs8,{name:"ECDSA",namedCurve:"P-256"},false,["sign"]);
    const receipt=await mintOfflineReceipt(appID,installation,now(),privateKey);
    return json({receipt});
  }catch{return json({error:"offline_license_unavailable"},503);}
}
