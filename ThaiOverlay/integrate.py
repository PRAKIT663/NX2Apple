"""Run workflow in the NX2Apple checkout OR engine in the pinned engine checkout."""
import sys,shutil
from pathlib import Path
here=Path(__file__).resolve().parent
mode,root=sys.argv[1:]
root=Path(root).resolve()
if mode=='workflow':
    path=root/'.github/workflows/build-connections.yml'
    anchor='      - name: Build the IPA (RomFS kept separate, DLC packed from the folder)'
    addition="""      - name: Checkout Thai overlay only
        if: ${{ !inputs.check_only }}
        uses: actions/checkout@v4
        with:
          ref: ${{ github.sha }}
          path: connections-translation
          sparse-checkout: ThaiOverlay
          persist-credentials: false
      - name: Add optional Thai overlay to iOS Sources
        if: ${{ !inputs.check_only }}
        run: |
          python3 connections-translation/ThaiOverlay/integrate.py engine .
          xcrun --sdk iphoneos swiftc -sdk "$(xcrun --sdk iphoneos --show-sdk-path)" -target arm64-apple-ios26.0 -swift-version 5 -typecheck dm/ios/Sources/ThaiOverlay.swift dm/ios/Sources/THLexicon.swift

"""
    assert here==root/'ThaiOverlay','Place ThaiOverlay at repo root'
elif mode=='engine':
    path=root/'dm/ios/Sources/front_ios.m'
    anchor='    front_ios_boot();'
    addition='    extern void connections_thai_install(void *);\n    connections_thai_install((__bridge void *)self);\n'
else:raise SystemExit('expected workflow or engine')
s=path.read_text()
if addition in s:sys.exit(0)
if s.count(anchor)!=1:raise SystemExit('Source differs; inspect before applying')
if mode=='engine':
    for src in (here/'Sources').glob('*.swift'):
        dest=path.parent/src.name
        if dest.exists() and dest.read_bytes()!=src.read_bytes():raise SystemExit('Conflict: '+src.name)
        shutil.copyfile(src,dest)
path.write_text(s.replace(anchor,addition+anchor))
