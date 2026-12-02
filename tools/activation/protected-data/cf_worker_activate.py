"""Activate ONLY the already-staged Worker version after an explicit CI dispatch."""
import argparse
import json
import os
from cf_worker_stage import Client, CheckError, active_id, latest_id, validate_settings

PREVIOUS = "2ca44bf8-680c-4cc9-9348-c638ee051912"
STAGED = "f4dcdbb3-c55e-49c7-bcd0-e880fa388f15"

def execute(client, mode):
    active=active_id(client)
    latest=latest_id(client)
    if latest!=STAGED:
        raise CheckError("Unexpected latest Worker version; no deployment attempted")
    validate_settings(client.call("/settings"))
    staged=client.call("/versions/"+STAGED)
    if not isinstance(staged,dict) or staged.get("id")!=STAGED:
        raise CheckError("Could not verify staged Worker version")
    if mode=="check":
        if active not in (PREVIOUS,STAGED):
            raise CheckError("Unexpected active Worker version")
        print("Current production version:", active)
        print("Staged version:", STAGED)
        print("PASS: verified target and existing binding names. No change made.")
        return
    if mode=="activate":
        source,target=PREVIOUS,STAGED
    elif mode=="rollback":
        source,target=STAGED,PREVIOUS
    else:
        raise CheckError("Unsupported deployment action")
    if active==target:
        print("Requested version is already active. No change made.")
        return
    if active!=source:
        raise CheckError("Unexpected current Worker version; no deployment attempted")
    if active_id(client)!=source or latest_id(client)!=STAGED:
        raise CheckError("Worker changed during preflight; no deployment attempted")
    result=client.call("/deployments",
                        json.dumps({"strategy":"percentage","versions":[{"version_id":target,"percentage":100}]}).encode(),
                        "application/json")
    # The authoritative active deployment is the verification, not the optional
    # shape of the successful POST response (which may include extra fields).
    # Never repeat an ambiguous write; the check mode can verify it read-only.
    if active_id(client)!=target:
        raise CheckError("Deployment response uncertain; inspect current version before retrying")
    print("PASS: requested Worker version is serving 100 percent of traffic")
    print("Active version:",target)
    print("Previous version remains available:",source)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=("check","activate","rollback"),default="check")
    args=p.parse_args()
    try:
        execute(Client(os.environ.get("CLOUDFLARE_ACCOUNT_ID",""),os.environ.get("CLOUDFLARE_API_TOKEN","")),args.mode)
    except CheckError as error:
        raise SystemExit(str(error)) from None

if __name__=="__main__":
    main()
