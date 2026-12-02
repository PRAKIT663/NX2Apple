"""Create an original tiny archive and encrypt it using a PUBLIC fixture key."""
import argparse
from pathlib import Path
import struct
import json
from protect_data import pack

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("directory",type=Path)
args=p.parse_args()
root=args.directory
root.mkdir(parents=True,exist_ok=True)
payload=b"original archive payload"
name=b"sample.bin"
entry=struct.Struct("<QQIHBB")
index=entry.pack(1,1,0,0,0,0)+entry.pack(32,len(payload),0,len(name),1,0)+name
archive=struct.pack("<8sQQQ",b"DMROMFS1",32+len(payload),len(index),2)+payload+index
plain=root/"original-archive.img"
plain.write_bytes(archive)
encrypted=root/"data/archive.img.nxdata"
encrypted.parent.mkdir()
package=pack(plain,encrypted,bytes(range(32)))
(root/"manifest.json").write_text(json.dumps({"format":"NXDATA1","app":"demo",
    "files":[{"originalName":"archive.img","file":"data/archive.img.nxdata",
              "packageId":package,"plaintextBytes":len(archive)}]}))
