"""Apply only DS2 activation and touch layout to a clean GL #1 engine checkout.
Usage: python apply.py ENGINE NARUTO_TOOLS (tools/naruto at 3490002).
Run instead of the Naruto gate, never on top of an existing activation.
"""
from pathlib import Path
import json, subprocess, sys

layout = {
    "stick": (.155,.69,1.00), "dpad": (.345,.79,.90),
    "ZL": (.085,.145,1.06), "L": (.085,.335,1.04),
    "ZR": (.915,.145,1.06), "R": (.915,.335,1.04),
    "l3": (.215,.175,1.08), "r3": (.785,.175,1.08),
    "minus": (.405,.09,1), "plus": (.595,.09,1),
    "X": (.84,.485,1), "Y": (.745,.68,1.12),
    "A": (.935,.68,1.08), "B": (.84,.865,1.10),
}
# Right stick is the engine's native right-side swipe, not a fixed button.
def apply(engine, tools):
    src = engine / "dm/ios/Sources"
    main = src / "main.m"
    old = main.read_text()
    anchor = "@interface SceneDelegate : UIResponder <UIWindowSceneDelegate>"
    entry = "    self.window.rootViewController = front_ios_root();"
    if old.count(anchor)!=1 or old.count(entry)!=1 or 'NRActivate(' in (src/'front_ios.m').read_text() or "DemonSlayerActivation" in old:
        raise ValueError("Expected clean iOS entry point")
    activation = Path(__file__).with_name("DemonSlayerActivation.h").read_text()
    if '@"demon-slayer-2"' not in activation:
        raise ValueError("Not the DS2 issuer")
    updated = old.replace(anchor, '#import "DemonSlayerActivation.h"\n'+anchor).replace(entry, '''    DemonSlayerActivation *activation = [DemonSlayerActivation new];
    __weak SceneDelegate *sceneDelegate = self;
    activation.onAllowed = ^{
        SceneDelegate *delegate = sceneDelegate;
        if (!delegate) return;
        delegate.window.rootViewController = front_ios_root();
        front_ios_focus_event(UIApplication.sharedApplication.applicationState == UIApplicationStateActive ? 3 : 0);
    };
    self.window.rootViewController = activation;''')
    inc = (tools/"NarutoPadFiles.inc").read_text()
    groups = ", ".join('@'+json.dumps(key)+': @"'+','.join(map(str,v))+'"' for key,v in layout.items())
    cmd = ["git","apply","--include=dm/ios/Sources/DmGamepad.m"]
    patch = str((tools/"ios.patch").resolve())
    subprocess.run(cmd+["--check",patch],cwd=engine,check=True)
    subprocess.run(cmd+[patch],cwd=engine,check=True)
    pad = src/"DmGamepad.m"
    body = pad.read_text()
    key = '@"DmTouchLayout.3d.L": NR_ARENA_GROUPS,'
    if body.count(key)!=1:
        raise ValueError("Invalid controls patch")
    pad.write_text(body.replace(key, key+'\n            @"DmPadLayout": @1,'))
    (src/"NarutoArena.h").write_text("#define NR_ARENA_GROUPS @{"+groups+"}\n")
    (src/"NarutoPadFiles.inc").write_text(inc.replace("Naruto-controls.json","DS2-controls.json").replace("ของ Naruto","ของ DS2"))
    (src/"DemonSlayerActivation.h").write_text(activation)
    main.write_text(updated)

if __name__ == "__main__":
    apply(*(Path(v).resolve() for v in sys.argv[1:]))
