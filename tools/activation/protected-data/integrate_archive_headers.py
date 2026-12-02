"""Adapt generic archive/index readers to the authorized byte-source API.

Applies only to the open-source archive reader, not the application launcher,
graphics settings, executable code or game assets. The caller must opt in and
retain the authorization handles. Use a separate engine checkout or scratch copy.
"""
import argparse
from pathlib import Path
import re
import shutil

def require_one(text,old,new):
    if text.count(old)!=1:
        raise ValueError(f"Archive reader changed: expected one {old[:65]!r}")
    return text.replace(old,new,1)

def integrate(engine, headers_only=False):
    engine=Path(engine)
    host=engine/"dm/host"
    gfx=engine/"dm/gfx/nvn"
    files={p:p.read_text() for p in [host/"romfs_image.h",host/"romfs_identity.h",gfx/"msl_image.h"]}
    image=files[host/"romfs_image.h"]
    if '#include "protected_archive_io.h"' in image:
        raise ValueError("Archive adapter already installed")
    image=require_one(image,"#include <unistd.h>","#include <unistd.h>\n#include \"protected_archive_io.h\"")
    image=require_one(image,"open(path, O_RDONLY)","nxpa_open(path)")
    # Only these header-local POSIX archive reads are redirected.
    for old,new,count in [("close","nxpa_close",2),("pread","nxpa_pread",1),("fstat","nxpa_fstat",1)]:
        image,n=re.subn(r"\b"+old+r"\(",new+"(",image)
        if n!=count:raise ValueError(f"Unexpected {old} call count in archive reader: {n}")
    identity=files[host/"romfs_identity.h"]
    identity=require_one(identity,"open(path, O_RDONLY)","nxpa_open(path)")
    for old,new,count in [("close","nxpa_close",5),("pread","nxpa_pread",1),("fstat","nxpa_fstat",1)]:
        identity,n=re.subn(r"\b"+old+r"\(",new+"(",identity)
        if n!=count:raise ValueError(f"Unexpected {old} call count in archive identity: {n}")
    mapping=files[gfx/"msl_image.h"]
    mapping=require_one(mapping,
        "mmap(NULL, (size_t)(x->b + delta), PROT_READ, MAP_SHARED, m->fd, (off_t)(x->a - delta))",
        "nxpa_map(m->fd, (size_t)(x->b + delta), (off_t)(x->a - delta))")
    # Resolve the support files before writing. A Swift package already links
    # the sole native registry, so only copy its public header into the reader.
    here=Path(__file__).resolve().parent
    native=here/"Sources"/"ProtectedArchiveIO"
    names=("protected_archive_io.h",) if headers_only else (
        "protected_archive_io.h","protected_archive_io.c","protected_file_source.h","protected_data_native.h")
    support={}
    for name in names:
        source=here/name
        if not source.is_file():
            source=native/name if name.endswith(".c") else native/"include"/name
        if not source.is_file():raise ValueError(f"Missing adapter source: {name}")
        support[name]=source
    # Prepare and validate all replacements before writing any result.
    (host/"romfs_image.h").write_text(image)
    (host/"romfs_identity.h").write_text(identity)
    (gfx/"msl_image.h").write_text(mapping)
    for name,source in support.items():
        shutil.copyfile(source,host/name)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("engine",type=Path)
    p.add_argument("--headers-only",action="store_true",help="Link the single adapter implementation from the Swift package")
    args=p.parse_args()
    integrate(args.engine,args.headers_only)
