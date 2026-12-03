#!/usr/bin/env python3
"""Install original controls in the recognized generic iOS touch-overlay source.

Only visual layers are changed. Hit testing, button bits, per-control positions,
controller ownership, layout selection and gesture handling are kept unchanged.
"""
import argparse
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parent
def one(text, old, new):
    if text.count(old)!=1:
        raise ValueError("Unrecognized overlay source anchor: "+old[:70])
    return text.replace(old,new,1)

def apply(root):
    front=root/"dm/ios/Sources/DmGamepad.m"
    text=front.read_text(encoding="utf-8")
    if 'dm_original_skin_image' in text: raise ValueError("Already applied")
    text=one(text, '#import "DmGameMenu.h"', '#import "DmGameMenu.h"\n#import "OriginalTouchSkin.h"')
    text=one(text,'    CAShapeLayer *_key[B_N]; CATextLayer *_label[B_N];   // one layer per key',
             '    CAShapeLayer *_key[B_N]; CATextLayer *_label[B_N];   // one layer per key\n    CALayer *_ember[B_N], *_emberRing, *_emberKnob; // visual only')
    anchor='static BOOL fullOnly(int b)'
    helper='''// Art layers are children of their original controls; visibility and touch
// geometry remain controlled by the existing overlay.
static CALayer *dm_ember_layer(CAShapeLayer *owner, NSString *name) {
    UIImage *image=dm_original_skin_image(name);
    if (!image.CGImage) return nil;
    CALayer *art=[CALayer layer];
    art.contents=(__bridge id)image.CGImage;
    art.contentsGravity=kCAGravityResizeAspect;
    art.contentsScale=image.scale;
    owner.fillColor=nil; owner.strokeColor=nil; owner.shadowOpacity=0;
    [owner addSublayer:art];
    return art;
}
'''
    text=one(text,anchor,helper+anchor)
    key_anchor='''        for (int b = 0; b < B_N; b++) {
            _key[b] = shape(_controls);
            if (names[b]) _label[b] = label(_key[b], names[b]);   // the D-pad arms carry no label
        }'''
    text=one(text,key_anchor,'''        static NSString *const skinNames[B_N] = {@"A",@"B",@"X",@"Y",@"LS",@"RS",@"L",@"R",@"ZL",@"ZR",@"PLUS",@"MINUS",@"DLEFT",@"DUP",@"DRIGHT",@"DDOWN"};
        for (int b = 0; b < B_N; b++) {
            _key[b] = shape(_controls);
            if (names[b]) _label[b] = label(_key[b], names[b]);   // the D-pad arms carry no label
            _ember[b]=dm_ember_layer(_key[b],skinNames[b]);
            if (_ember[b]) _label[b].hidden=YES;
        }
        _emberRing=dm_ember_layer(_ring,@"STICK_RING");
        _emberKnob=dm_ember_layer(_knob,@"STICK_KNOB");
        if (_emberKnob) in.hidden=YES;''')
    old='''    [_menu setImage:[UIImage systemImageNamed:@"gearshape.fill" withConfiguration:[UIImageSymbolConfiguration configurationWithPointSize:13 * u weight:UIImageSymbolWeightSemibold]] forState:UIControlStateNormal];'''
    text=one(text,old,'''    UIImage *menuArt=dm_original_skin_image(@"GEAR");
    if (menuArt.CGImage) {
        [_menu setImage:[menuArt imageWithRenderingMode:UIImageRenderingModeAlwaysOriginal] forState:UIControlStateNormal];
        _menu.imageView.contentMode=UIViewContentModeScaleAspectFit;
    } else {
    '''+old.strip()+'''
    }''')
    marker='    in.frame = _knob.bounds; in.path = ip; CGPathRelease(ip);'
    text=one(text,marker,marker+'''
    for (int b=0;b<B_N;b++) {
        if (_ember[b] && _key[b].path) _ember[b].frame=CGPathGetBoundingBox(_key[b].path);
    }
    if (_emberRing && _ring.path) _emberRing.frame=CGPathGetBoundingBox(_ring.path);
    if (_emberKnob) _emberKnob.frame=_knob.bounds;
''')
    text=one(text,'''        _key[b].fillColor = (on ? k_on : k_idle).CGColor; _label[b].foregroundColor = (on ? k_textOn : k_text).CGColor; }''',
             '''        if (_ember[b]) _ember[b].opacity=on ? 0.70f : 1.0f;
        else { _key[b].fillColor = (on ? k_on : k_idle).CGColor; _label[b].foregroundColor = (on ? k_textOn : k_text).CGColor; } }''')
    text=one(text,'''    _knob.position = CGPointMake(h.x + o.x, h.y + o.y); _knob.fillColor = (_stick[0] ? k_on : k_idle).CGColor;''',
             '''    _knob.position = CGPointMake(h.x + o.x, h.y + o.y);
    if (_emberKnob) _emberKnob.opacity=_stick[0] ? 0.8f : 1.0f;
    else _knob.fillColor = (_stick[0] ? k_on : k_idle).CGColor;''')
    # All anchor checks complete before writing the generic overlay.
    shutil.copyfile(HERE/"src/OriginalTouchSkin.h",front.parent/"OriginalTouchSkin.h")
    front.write_text(text,encoding="utf-8")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    apply(p.parse_args().source)
