#!/usr/bin/env python3
"""Test source adapters on a copy and emit a UIKit/Metal compile-only harness."""
import argparse,sys,shutil,tempfile
from pathlib import Path
KIT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(KIT))
import apply_runtime_display, apply_runtime_controls, apply_runtime_skin_import

def check(source, output):
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)
        for name in ('dm/ios/Sources/front_ios.m','dm/ios/Sources/DmGamepad.m','dm/ios/Sources/GameMenu.swift','dm/games/settings.tsv'):
            f=dest/name; f.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source/name,f)
        original=(dest/'dm/ios/Sources/DmGamepad.m').read_text()
        apply_runtime_display.apply(dest)
        apply_runtime_controls.apply(dest)
        apply_runtime_skin_import.apply(dest)
        assert (dest/"dm/ios/Sources/GameMenu.swift").read_text().count("RuntimeControlSkinPicker.shared.makeMenu()")==1
        front=(dest/'dm/ios/Sources/front_ios.m').read_text()
        pad=(dest/'dm/ios/Sources/DmGamepad.m').read_text()
        # Input and ownership code between arrangement and drawing stays byte-identical.
        def input_section(s):
            return s[s.index('- (void)arrange:(DmLayout)layout {'):s.index('static void setPath(')]
        assert input_section(original)==input_section(pad)
        assert pad.count('if (_ember[b]) _ember[b].opacity')==1
        assert pad.count('dm_ember_layer(_key[b],skinNames[b])')==1
        assert front.count('if (!strcmp(env, "DM_OUTPUT_SCALE"))')==1
        assert front.count('self.contentScaleFactor = p.scale')==1
        assert 'runtime output choice=%s cap=%u actual=%.0fx%.0f' in front
        assert len([r for r in (dest/'dm/games/settings.tsv').read_text().splitlines() if r.startswith('DM_OUTPUT_SCALE\t')])==1
        for adapter in (apply_runtime_display,apply_runtime_controls,apply_runtime_skin_import):
            try: adapter.apply(dest)
            except ValueError: pass
            else: raise AssertionError('duplicate adapter application must fail')
        # Compile the exact installed method and visual helper against Apple headers,
        # not the entire host or any third-party app/game.
        start=front.index('- (void)layoutSubviews {   // cap the real Metal presentation')
        end=front.index('\n@end\nstatic void tv_attach(void);',start)
        layout=front[start:end]
        start=pad.index('static CALayer *dm_ember_layer(')
        end=pad.index('static NSString *const skinNames[B_N]',start)
        helper=pad[start:end]
        output.write_text('''#import <UIKit/UIKit.h>
#import <QuartzCore/CAMetalLayer.h>
#include <stdlib.h>
#include "presentation_policy.h"
#import "RuntimeControlSkin.h"
#define LOG(...) do {} while(0)
static void screen_refresh(void) {}
static void dm_fstep_settle(void) {}
@interface DmGameView : UIView
@property(nonatomic) CGFloat maxPixelWidth;
@end
@implementation DmGameView
'''+layout+'\n@end\n'+helper+'''
void original_controls_smoke(CAShapeLayer *parent) {
    CALayer *art=dm_ember_layer(parent,@"A");
    if (art && parent.path) art.frame=CGPathGetBoundingBox(parent.path);
}
''')
    print('PASS: generic display, touch-art and user-skin import adapters; original input/ownership unchanged, duplicate application rejected')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();check(a.source,a.output)
