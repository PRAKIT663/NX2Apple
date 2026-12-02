"""Non-mutating production API smoke test with an unregistered random installation."""
import json
import secrets
import subprocess

URL="https://dragon-ball-activation.fcprakit02443.workers.dev"
def request(path,body):
    response=subprocess.run(["curl","--silent","--show-error","--max-time","20","--max-redirs","0",
        "--header","Content-Type: application/json","--write-out","\n%{http_code}","--request","POST",
        URL+path,"--data-binary","@-"],input=json.dumps(body).encode(),stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,check=False)
    if response.returncode:
        raise SystemExit(f"Live check could not reach Worker (curl exit {response.returncode})")
    content,sep,status=response.stdout.rpartition(b"\n")
    if not sep or not status.isdigit():
        raise SystemExit("Live check returned an invalid response")
    try: data=json.loads(content)
    except ValueError: raise SystemExit(f"Live check did not receive JSON (HTTP {status.decode()})") from None
    if not isinstance(data,dict):
        raise SystemExit("Live response is unexpected")
    return int(status),data
def main():
    body={"game":"dragon-ball-sparking-zero","installationToken":secrets.token_hex(32)}
    status,data=request("/check",body)
    if status!=200 or data.get("allowed") is not False or "keyHex" in data:
        raise SystemExit("Existing check route did not deny an unregistered installation")
    print("PASS: existing check route denies unregistered installation")
    status,data=request("/data-key",{**body,"packageId":secrets.token_hex(16)})
    if status!=403 or data.get("error")!="not_authorized" or "keyHex" in data:
        raise SystemExit("New data-key route did not deny an unregistered installation")
    print("PASS: data-key route is live and denies unauthorized key requests")
    print("No licenses or database records created, modified, or revoked.")
if __name__=="__main__":main()
