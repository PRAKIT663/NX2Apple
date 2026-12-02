"""Check or stage the existing activation Worker without deploying it or reading secret values."""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile

WORKER = "dragon-ball-activation"
EXPECTED_DB = "5b29974e-ee05-4c7d-8723-5c2fd51d61a6"
REQUIRED = {"DB": "d1", "ADMIN_TOKEN": "secret_text", "PROTECTED_DATA_ROOTS": "secret_text"}
ALLOWED = {**REQUIRED, "PROTECTED_DATA_KEYS": "secret_text"}
UUID = re.compile(r"[a-f0-9-]{36}\Z")

class CheckError(Exception):
    pass

class Client:
    def __init__(self, account, token):
        if not re.fullmatch(r"[a-fA-F0-9]{32}", account) or not token or any(c.isspace() for c in token):
            raise CheckError("Missing or invalid Cloudflare account ID or API token")
        self.base = f"https://api.cloudflare.com/client/v4/accounts/{account}/workers/scripts/{WORKER}"
        self.token = token
    def call(self, path, body=None, content_type=None):
        # A header file keeps the bearer token out of argv, logs and curl output.
        # No redirects, no verbose/debug logging, and no retry of write requests.
        with tempfile.NamedTemporaryFile(mode="w", encoding="ascii") as headers:
            headers.write("Authorization: Bearer " + self.token + "\nAccept: application/json\n")
            if content_type:
                headers.write("Content-Type: " + content_type + "\n")
            headers.flush()
            args=["curl","--silent","--show-error","--connect-timeout","15","--max-time","35",
                  "--max-redirs","0","--header","@"+headers.name,"--write-out","\n%{http_code}",
                  "--request","POST" if body is not None else "GET",self.base+path]
            if body is not None:
                args.extend(["--data-binary","@-"])
            reply=subprocess.run(args,input=body,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
        if reply.returncode:
            raise CheckError(f"Cloudflare API transport failed at {path.split('?')[0]} (curl exit {reply.returncode})")
        data,sep,status=reply.stdout.rpartition(b"\n")
        if not sep or not status.isdigit():
            raise CheckError("Cloudflare API returned an invalid response")
        if not 200<=int(status)<300:
            raise CheckError(f"Cloudflare API request failed at {path.split('?')[0]}: HTTP {status.decode('ascii')}")
        try:
            obj=json.loads(data)
        except (ValueError,TypeError):
            raise CheckError("Cloudflare API returned invalid JSON") from None
        if not isinstance(obj,dict) or obj.get("success") is not True:
            raise CheckError("Cloudflare API rejected the request")
        return obj.get("result")

def active_id(client):
    result=client.call("/deployments")
    try:
        versions=result["deployments"][0]["versions"]
        if len(versions)!=1 or versions[0]["percentage"]!=100:
            raise CheckError("Existing Worker has a split deployment; no changes made")
        value=versions[0]["version_id"]
        if not isinstance(value,str) or not UUID.fullmatch(value):
            raise ValueError()
        return value
    except (KeyError, IndexError, TypeError, ValueError):
        raise CheckError("Cannot identify the current production version") from None

def latest_id(client):
    try:
        value=client.call("/versions")["items"][0]["id"]
        if not isinstance(value,str) or not UUID.fullmatch(value):
            raise ValueError()
        return value
    except (KeyError, IndexError, TypeError, ValueError):
        raise CheckError("Cannot identify the latest uploaded version") from None

def validate_settings(settings):
    if not isinstance(settings,dict) or not isinstance(settings.get("bindings"),list):
        raise CheckError("Cannot verify Worker bindings")
    found={}
    for b in settings["bindings"]:
        if not isinstance(b,dict) or b.get("name") not in ALLOWED or b.get("type")!=ALLOWED[b["name"]] or b["name"] in found:
            raise CheckError("Unexpected Worker binding; refusing to replace configuration")
        found[b["name"]]=b
    if not set(REQUIRED)<=set(found):
        raise CheckError("Required DB, ADMIN_TOKEN or PROTECTED_DATA_ROOTS binding is missing")
    db=found["DB"]
    if (db.get("database_id") or db.get("id"))!=EXPECTED_DB:
        raise CheckError("Existing D1 binding does not match the expected database")
    return sorted(found)

def stage_metadata(settings, version, commit):
    # The script settings call may include script-level settings that are
    # deliberately NOT sent to the version endpoint.
    names=validate_settings(settings)
    runtime=version.get("resources",{}).get("script_runtime",{})
    date=runtime.get("compatibility_date") or settings.get("compatibility_date")
    if not isinstance(date,str):
        raise CheckError("Cannot preserve the existing runtime compatibility date")
    date=date[:10]
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        raise CheckError("Unexpected compatibility date") from None
    flags=runtime.get("compatibility_flags",settings.get("compatibility_flags",[]))
    if flags is None: flags=[]
    if not isinstance(flags,list) or not all(isinstance(x,str) for x in flags):
        raise CheckError("Cannot preserve runtime compatibility flags")
    if runtime.get("migration_tag") or any(k!="default" for k in (runtime.get("exports") or {})):
        raise CheckError("Unexpected Worker exports or migrations; refusing to stage")
    meta={"main_module":"worker.js",
          "compatibility_date":date,"compatibility_flags":flags,
          "bindings":[{"name":name,"type":"inherit","version_id":"latest"} for name in names],
          "annotations":{"workers/message":"Protected data support (staged)", "workers/commit_sha":commit}}
    # Preserve the existing version-scoped settings that affect this module.
    for key in ("limits","usage_model"):
        value=runtime.get(key,settings.get(key))
        if value is not None: meta[key]=value
    return meta

def multipart(metadata, source):
    boundary="NXPD-"+secrets.token_hex(24)
    b=boundary.encode()
    body=(b"--"+b+b"\r\nContent-Disposition: form-data; name=\"metadata\"\r\nContent-Type: application/json\r\n\r\n"
        +json.dumps(metadata,separators=(",",":")).encode()
        +b"\r\n--"+b+b"\r\nContent-Disposition: form-data; name=\"worker.js\"; filename=\"worker.js\"\r\n"
        +b"Content-Type: application/javascript+module\r\n\r\n"+source
        +b"\r\n--"+b+b"--\r\n")
    return body, "multipart/form-data; boundary="+boundary

def execute(client, mode, source, commit):
    active=active_id(client)
    latest=latest_id(client)
    settings=client.call("/settings")
    validate_settings(settings)
    if active!=latest:
        # Inherit bindings only from the version actually serving traffic.
        raise CheckError("An inactive version already exists; review the current Worker versions first")
    version=client.call("/versions/"+active)
    if not isinstance(version,dict) or version.get("id")!=active:
        raise CheckError("Cannot verify the existing Worker version")
    meta=stage_metadata(settings,version,commit)
    print("PASS: existing Worker, D1 binding and required secret names verified")
    print("Current production version:",active)
    if mode=="check":
        print("Check only. No Cloudflare changes.")
        return None
    if mode!="stage":
        raise CheckError("Unsupported operation")
    # Recheck the active and latest version immediately before upload.
    if active_id(client)!=active or latest_id(client)!=latest:
        raise CheckError("The Worker changed during preflight; no upload attempted")
    body,content_type=multipart(meta,source)
    result=client.call("/versions?bindings_inherit=strict",body,content_type)
    staged=result.get("id") if isinstance(result,dict) else None
    if not isinstance(staged,str) or not UUID.fullmatch(staged) or staged==active:
        raise CheckError("Upload result could not be verified; inspect versions before retry")
    if active_id(client)!=active:
        raise CheckError("Production version changed unexpectedly; inspect deployments")
    validate_settings(client.call("/settings"))
    print("Staged version:",staged)
    print("PASS: new version uploaded; previous production version remains active")
    return staged

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=("check","stage"),default="check")
    args=p.parse_args()
    commit=os.environ.get("GITHUB_SHA","")
    if not re.fullmatch(r"[a-f0-9]{40}",commit): raise SystemExit("Invalid CI revision")
    try:
        api=Client(os.environ.get("CLOUDFLARE_ACCOUNT_ID",""),os.environ.get("CLOUDFLARE_API_TOKEN",""))
        execute(api,args.mode,Path(__file__).with_name("worker-protected-data.mjs").read_bytes(),commit)
    except CheckError as error:
        raise SystemExit(str(error)) from None
if __name__=="__main__":
    main()
