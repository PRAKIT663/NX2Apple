#!/usr/bin/env python3
"""Connect user-owned PNG import to a compatible generic themed overlay."""
from pathlib import Path
import argparse,shutil
from apply_runtime_controls import one
HERE=Path(__file__).resolve().parent
def apply(root):
    directory=root/"dm/ios/Sources"
    front=directory/"DmGamepad.m"; menu=directory/"GameMenu.swift"
    pad=front.read_text(); menus=menu.read_text()
    if 'dm_active_skin_image(' in pad or 'RuntimeControlSkinPicker.shared.makeMenu()' in menus:
        raise ValueError("Already applied")
    pad=one(pad,'#import "OriginalTouchSkin.h"','#import "RuntimeControlSkin.h"')
    pad=one(pad,'UIImage *image=dm_original_skin_image(name);','UIImage *image=dm_active_skin_image(name);')
    pad=one(pad,'UIImage *menuArt=dm_original_skin_image(@"GEAR");','UIImage *menuArt=dm_active_skin_image(@"GEAR");')
    names='static NSString *const skinNames[B_N] = {@"A",@"B",@"X",@"Y",@"LS",@"RS",@"L",@"R",@"ZL",@"ZR",@"PLUS",@"MINUS",@"DLEFT",@"DUP",@"DRIGHT",@"DDOWN"};'
    pad=one(pad,'        '+names+'\n','')
    pad=one(pad,'static BOOL fullOnly(int b)',names+'\nstatic BOOL fullOnly(int b)')
    anchor='        if (_emberKnob) in.hidden=YES;'
    pad=one(pad,anchor,anchor+'''
        [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(dm_skin_changed:)
            name:@"RuntimeControlSkinChanged" object:nil];''')
    old='''    for (int b=0;b<B_N;b++) {
        if (_ember[b] && _key[b].path) _ember[b].frame=CGPathGetBoundingBox(_key[b].path);
    }
    if (_emberRing && _ring.path) _emberRing.frame=CGPathGetBoundingBox(_ring.path);
    if (_emberKnob) _emberKnob.frame=_knob.bounds;'''
    pad=one(pad,old,'''    for (int b=0;b<B_N;b++) {
        if (_ember[b] && _key[b].path) {
            _ember[b].contents=(__bridge id)dm_active_skin_image(skinNames[b]).CGImage;
            _ember[b].frame=CGPathGetBoundingBox(_key[b].path);
        }
    }
    if (_emberRing && _ring.path) {
        _emberRing.contents=(__bridge id)dm_active_skin_image(@"STICK_RING").CGImage;
        _emberRing.frame=CGPathGetBoundingBox(_ring.path);
    }
    if (_emberKnob) {
        _emberKnob.contents=(__bridge id)dm_active_skin_image(@"STICK_KNOB").CGImage;
        _emberKnob.frame=_knob.bounds;
    }''')
    anchor='- (void)safeAreaInsetsDidChange'
    pad=one(pad,anchor,'''- (void)dm_skin_changed:(NSNotification *)note {
    (void)note; dm_invalidate_control_skin(); [self setNeedsLayout];
}
'''+anchor)
    menus=one(menus,'    return items\n}', '    items.append(RuntimeControlSkinPicker.shared.makeMenu())\n    return items\n}')
    picker=(HERE/"src/RuntimeControlSkinPicker.swift").read_text()
    # Keep imports at top so projects which compile GameMenu.swift automatically
    # do not need a build-system change or an additional source entry.
    menus=one(menus,'import UIKit\n','import UIKit\nimport ImageIO\nimport UniformTypeIdentifiers\n')
    picker=picker.removeprefix('import UIKit\nimport ImageIO\nimport UniformTypeIdentifiers\n')
    menus+='\n'+picker
    shutil.copyfile(HERE/"src/RuntimeControlSkin.h",directory/"RuntimeControlSkin.h")
    front.write_text(pad); menu.write_text(menus)
if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__);a.add_argument("source",type=Path);apply(a.parse_args().source)
