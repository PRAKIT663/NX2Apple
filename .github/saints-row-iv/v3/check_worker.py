"""Read-only preflight. Never issue a license, redeem a code or send an admin key."""
import http.client
import json
import secrets

conn = http.client.HTTPSConnection("dragon-ball-activation.fcprakit02443.workers.dev", timeout=20)
try:
    body = json.dumps(dict(game="saints-row-iv", installationToken=secrets.token_hex(32)))
    conn.request("POST", "/check", body, {"Content-Type": "application/json"})
    response = conn.getresponse()
    if response.status != 200 or json.loads(response.read(4096)).get("allowed") is not False:
        raise RuntimeError(f"Unexpected fresh installation response (HTTP {response.status})")
    print("Cloudflare denied a fresh installation as expected")
finally:
    conn.close()
