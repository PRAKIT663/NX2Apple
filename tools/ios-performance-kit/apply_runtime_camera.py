#!/usr/bin/env python3
"""Add optional swipe-to-right-stick preferences to recognized generic iOS overlay.

No game inputs, files, or assets required. Existing touch arbitration, physical
controllers, Tap mode and button layout remain unchanged.
"""
from pathlib import Path
import argparse, shutil
from apply_runtime_controls import one
HERE=Path(__file__).resolve().parent
OBJC_HELPER='''// Optional camera settings apply only to the existing virtual right stick.
static int dm_runtime_camera_area(void) {
    NSNumber *v=[[NSUserDefaults standardUserDefaults] objectForKey:@"RuntimeCameraArea"];
    return v ? (int)v.integerValue : DM_CAMERA_RIGHT;
}
static BOOL dm_runtime_camera_hit(CGRect rect, CGPoint p) {
    if (CGRectIsEmpty(rect)) return NO;
    return dm_camera_accept(dm_runtime_camera_area(),
            (p.x-CGRectGetMinX(rect))/CGRectGetWidth(rect),
            (p.y-CGRectGetMinY(rect))/CGRectGetHeight(rect));
}
static void dm_runtime_camera_apply(int32_t *x, int32_t *y) {
    NSUserDefaults *d=[NSUserDefaults standardUserDefaults];
    NSNumber *gain=[d objectForKey:@"RuntimeCameraGain"];
    dm_camera_axes(x,y,gain ? gain.doubleValue : 1.0,
        [d boolForKey:@"RuntimeCameraInvertX"],[d boolForKey:@"RuntimeCameraInvertY"],
        dm_runtime_camera_area()!=DM_CAMERA_OFF);
}
'''
SWIFT_MENU='''

// Original runtime camera preferences. Virtual right-stick only, not a
// guarantee of raw mouse input or of a title's camera mapping.
private func runtimeCameraMenu() -> UIMenu {
    let d=UserDefaults.standard
    let area=d.object(forKey:"RuntimeCameraArea") as? Int ?? 1
    let gain=d.object(forKey:"RuntimeCameraGain") as? Double ?? 1.0
    let zones=["ปิด","ด้านขวา","ครึ่งจอด้านขวา","พื้นที่ว่างทั้งหมด"]
    let choices=zones.enumerated().map { i,title in
        UIAction(title:title,state:area==i ? .on : .off) { _ in d.set(i,forKey:"RuntimeCameraArea") }
    }
    let speeds=[0.5,0.75,1.0,1.25,1.5,2.0].map { v in
        UIAction(title:"\\(Int(v*100))%",state:gain==v ? .on : .off) { _ in d.set(v,forKey:"RuntimeCameraGain") }
    }
    let axes=[("กลับแกนซ้าย–ขวา","RuntimeCameraInvertX"),("กลับแกนขึ้น–ลง","RuntimeCameraInvertY")].map { title,key in
        UIAction(title:title,state:d.bool(forKey:key) ? .on : .off) { _ in d.set(!d.bool(forKey:key),forKey:key) }
    }
    return UIMenu(title:"ปัดจอควบคุมกล้อง (จอยขวา)",children:[
        UIMenu(title:"พื้นที่ปัดจอ",options:.singleSelection,children:choices),
        UIMenu(title:"ความไว",options:.singleSelection,children:speeds),
        UIMenu(options:.displayInline,children:axes)
    ])
}
'''
def apply(root):
    directory=root/"dm/ios/Sources"
    front=directory/"DmGamepad.m"; menu=directory/"GameMenu.swift"
    pad=front.read_text();menus=menu.read_text()
    if 'dm_runtime_camera_apply(' in pad or 'runtimeCameraMenu()' in menus:
        raise ValueError("Already applied")
    pad=one(pad,'#import "DmGameMenu.h"','#import "DmGameMenu.h"\n#include "camera_policy.h"')
    pad=one(pad,'static BOOL fullOnly(int b)',OBJC_HELPER+'\nstatic BOOL fullOnly(int b)')
    pad=one(pad,'    K_RSWIPE = 1.0 / 3,                             // right stick area: this fraction of the screen width from the right edge (not in u)\n','')
    pad=one(pad,'- (BOOL)inRightArea:(CGPoint)p { CGRect b = _layout.controls; return p.x >= CGRectGetMaxX(b) - b.size.width * K_RSWIPE; }',
                '- (BOOL)inRightArea:(CGPoint)p { return dm_runtime_camera_hit(_layout.controls,p); }')
    anchor='    BOOL changed = face != _faceBits || dpad != _dpadBits || btn != _btnBits;'
    pad=one(pad,anchor,'    dm_runtime_camera_apply(&ax[2],&ax[3]); // never modify the left stick or physical controllers\n'+anchor)
    menus=one(menus,'    return items\n}', '    items.append(runtimeCameraMenu())\n    return items\n}')
    menus+=SWIFT_MENU
    shutil.copyfile(HERE/"src/camera_policy.h",directory/"camera_policy.h")
    front.write_text(pad);menu.write_text(menus)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);apply(p.parse_args().source)
