"""Generate the public build key or issue one device-bound offline signature."""
import base64
import hashlib
import hmac
import os
from pathlib import Path
import sys
import uuid

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

ORDER = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
DOMAIN = b"Naruto-Storm4-A16/offline/v1/"


def issuer():
    seed = os.environ.get("NARUTO_ACTIVATION_SEED", "").encode()
    if len(seed.strip()) < 32:
        raise SystemExit("Set NARUTO_ACTIVATION_SEED to at least 32 random characters")
    mac = hmac.digest(seed, DOMAIN + b"issuer", hashlib.sha256)
    return ec.derive_private_key(int.from_bytes(mac, "big") % (ORDER - 1) + 1, ec.SECP256R1())


if __name__ == "__main__":
    operation, output = sys.argv[1:]
    key = issuer()
    if operation == "header":
        raw = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        value = '#define NR_PUBLIC_KEY @"' + base64.b64encode(raw).decode() + '"\n'
    elif operation == "issue":
        device = str(uuid.UUID(os.environ["DEVICE_REQUEST"].strip())).upper().encode()
        signature = key.sign(DOMAIN + device, ec.ECDSA(hashes.SHA256()))
        key.public_key().verify(signature, DOMAIN + device, ec.ECDSA(hashes.SHA256()))
        value = base64.b64encode(signature).decode() + "\n"
    else:
        raise SystemExit("Unknown operation")
    Path(output).write_text(value)
