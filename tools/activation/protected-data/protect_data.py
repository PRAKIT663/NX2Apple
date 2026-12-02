#!/usr/bin/env python3
"""Authenticated, random-access data package for files you are authorized to protect."""
import argparse
import os
import struct
import tempfile
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"NXDATA1\0"
HEADER = struct.Struct(">8sIQ16s8s")
DEFAULT_CHUNK = 1024 * 1024
MAX_CHUNK = 4 * 1024 * 1024
MIN_CHUNK = 4096
TAG = 16

def count_chunks(size, chunk):
    return max(1, (size + chunk - 1) // chunk)

def geometry(header):
    if len(header) != HEADER.size:
        raise ValueError("truncated header")
    magic, chunk, size, package, nonce = HEADER.unpack(header)
    if magic != MAGIC or not MIN_CHUNK <= chunk <= MAX_CHUNK:
        raise ValueError("unsupported package")
    chunks = count_chunks(size, chunk)
    if chunks > 2**32:
        raise ValueError("package too large")
    return chunk, size, package, nonce, chunks

def keygen(path):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(os.urandom(32))

def key_bytes(path):
    data = Path(path).read_bytes()
    if len(data) != 32:
        raise ValueError("key must be exactly 32 bytes")
    return data

def nonce_aad(header, prefix, index, n):
    suffix = struct.pack(">I", index)
    return prefix + suffix, header + suffix + struct.pack(">I", n)

def atomic_write(path, write):
    path = Path(path)
    if path.exists():
        raise FileExistsError(path)
    fd, temporary = tempfile.mkstemp(prefix=".nxdata-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            write(out)
            out.flush()
            os.fsync(out.fileno())
        # Do not overwrite an existing output, even if created concurrently.
        os.link(temporary, path)
    finally:
        os.unlink(temporary)

def pack(source, output, key, chunk=DEFAULT_CHUNK, *, package_id=None):
    if not MIN_CHUNK <= chunk <= MAX_CHUNK:
        raise ValueError("chunk size outside supported range")
    size = Path(source).stat().st_size
    package = os.urandom(16) if package_id is None else package_id
    if not isinstance(package, bytes) or len(package) != 16:
        raise ValueError("package ID must be 16 bytes")
    prefix = os.urandom(8)
    header = HEADER.pack(MAGIC, chunk, size, package, prefix)
    _, _, _, _, chunks = geometry(header)
    cipher = AESGCM(key)
    def write(out):
        out.write(header)
        with open(source, "rb") as inp:
            for idx in range(chunks):
                n = min(chunk, max(0, size - idx * chunk))
                data = inp.read(n)
                if len(data) != n:
                    raise ValueError("source length changed")
                nonce, aad = nonce_aad(header, prefix, idx, n)
                out.write(cipher.encrypt(nonce, data, aad))
            if inp.read(1):
                raise ValueError("source length changed")
    atomic_write(output, write)
    return package.hex()

class Package:
    """Reader for the owner/authorized app; authenticates before returning each chunk."""
    def __init__(self, path, key):
        self.file = open(path, "rb")
        try:
            self.header = self.file.read(HEADER.size)
            self.chunk, self.size, self.id, self.prefix, self.chunks = geometry(self.header)
            if os.fstat(self.file.fileno()).st_size != HEADER.size + self.size + self.chunks * TAG:
                raise ValueError("truncated or extended archive")
            self.cipher = AESGCM(key)
            # Authenticate the header even for an empty package.
            self.read_chunk(0)
        except BaseException:
            self.file.close()
            raise
    def close(self):
        self.file.close()
    def __enter__(self):
        return self
    def __exit__(self, *_):
        self.close()
    def read_chunk(self, index):
        if not 0 <= index < self.chunks:
            raise ValueError("chunk out of range")
        n = min(self.chunk, max(0, self.size - index * self.chunk))
        self.file.seek(HEADER.size + index * (self.chunk + TAG))
        data = self.file.read(n + TAG)
        if len(data) != n + TAG:
            raise ValueError("truncated chunk")
        nonce, aad = nonce_aad(self.header, self.prefix, index, n)
        return self.cipher.decrypt(nonce, data, aad)
    def read_range(self, offset, count):
        if offset < 0 or count < 0 or offset > self.size or count > self.size-offset or count > 16*1024*1024:
            raise ValueError("range outside bounds")
        out = bytearray()
        while count:
            idx, within = divmod(offset, self.chunk)
            take = min(count, self.chunk-within)
            out.extend(self.read_chunk(idx)[within:within+take])
            offset += take
            count -= take
        return bytes(out)
def unpack(source, output, key):
    with Package(source, key) as pkg:
        def write(out):
            for i in range(pkg.chunks):
                out.write(pkg.read_chunk(i))
        atomic_write(output, write)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    k = sub.add_parser("keygen"); k.add_argument("keyfile")
    for command in ["pack", "unpack"]:
        s = sub.add_parser(command)
        s.add_argument("source"); s.add_argument("output"); s.add_argument("--key", required=True)
    args = parser.parse_args()
    if args.command == "keygen":
        keygen(args.keyfile)
        print("Created private 256-bit key; keep it out of the IPA and repository.")
    elif args.command == "pack":
        print("Package ID:", pack(args.source, args.output, key_bytes(args.key)))
    else:
        unpack(args.source, args.output, key_bytes(args.key))
        print("Authenticated and restored.")
if __name__ == "__main__":
    main()
