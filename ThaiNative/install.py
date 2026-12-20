import sys
from pathlib import Path
here=Path(__file__).resolve().parent
mode,base=sys.argv[1:]
base=Path(base).resolve()
if mode=='workflow':
    if base/'ThaiNative'!=here: raise SystemExit("Place ThaiNative at repository root")
    path=base/'.github/workflows/build-connections.yml'
    s=path.read_text()
    if '9d12f4ef33edf96728ecefaee80c9db26f5c1e16' not in s:raise SystemExit('Check engine version or previous screen translator')
    mark='      - name: Build the IPA (RomFS kept separate, DLC packed from the folder)'
    add="""      - name: Checkout Connections native language reader
        if: ${{ !inputs.check_only && env.DETECTED_TITLE_ID == '01005A20190A6000' }}
        uses: actions/checkout@v4
        with:
          ref: ${{ github.sha }}
          path: connections-language-src
          sparse-checkout: ThaiNative
          persist-credentials: false
      - name: Install language reader only
        if: ${{ !inputs.check_only && env.DETECTED_TITLE_ID == '01005A20190A6000' }}
        run: python3 connections-language-src/ThaiNative/install.py engine .

"""
    if add in s:sys.exit(0)
    if 'connections-translation' in s:
        for name in ('Checkout Thai overlay only','Add optional Thai overlay to iOS Sources'):
            block='      - name: '+name+'\n        if: ${{ !inputs.check_only }}'
            if s.count(block)!=1:raise SystemExit('Unexpected screen translator step')
            s=s.replace(block,block.replace('!inputs.check_only', "!inputs.check_only && env.DETECTED_TITLE_ID != '01005A20190A6000'"))
elif mode=='engine':
    path=base/'dm/host/hle_fs.c'
    s=path.read_text()
    mark='        *out = FH_OUT(IMG_HANDLE(mi, k));'
    add="""        if (mode == MODE_READ) {
            int thfd = connections_th_open(path);
            if (thfd >= 0 && thfd < (int)sizeof g_fmode) {
                g_fmode[thfd] = (uint8_t)mode;
                atomic_store(&g_fgen[thfd], 0);
                atomic_store(&g_ftxn[thfd], 0);
                *out = FH_OUT(thfd);
                fslog_open((uint64_t)thfd, path);
                LOG("ThaiLanguage: loaded %s", path);
                return RES_OK;
            }
            if (thfd >= 0) close(thfd);
        }
"""
    if s.count(mark)!=1:raise SystemExit('Unexpected OpenFile layout')
    header=path.with_name('th_language.h')
    content=(here/header.name).read_bytes()
    if header.exists() and header.read_bytes()!=content:raise SystemExit('Header conflict')
    if not header.exists():header.write_bytes(content)
    if '#include "th_language.h"' not in s:
        s=s.replace('#include <fcntl.h>', '#include <fcntl.h>\n#include "th_language.h"',1)
else:raise SystemExit('workflow or engine')
if s.count(mark)!=1:raise SystemExit('Unexpected source')
if add not in s:path.write_text(s.replace(mark,add+mark))
