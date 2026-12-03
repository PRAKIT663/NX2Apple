#!/usr/bin/env python3
"""Apply a generic iOS presentation-control adapter to a compatible source checkout.

No game code, game resources, frame simulation, or native texture formats are modified.
Works only with the explicitly recognized layout implementation.
"""
import argparse
from pathlib import Path
import shutil
import re

HERE = Path(__file__).resolve().parent
START = "- (void)layoutSubviews {   // render at the pixels of the screen the view is on (an iPad window can move to another), at most maxPixelWidth across"
END = "\n}\n@end\nstatic void tv_attach(void);"
BODY = '''- (void)layoutSubviews {   // cap the real Metal presentation surface, not the game simulation
    [super layoutSubviews];
    CAMetalLayer *l = (CAMetalLayer *)self.layer;
    UIScreen *screen = self.window.windowScene.screen;
    CGFloat native = screen ? screen.nativeScale : MAX(self.traitCollection.displayScale, 1);
    NSProcessInfo *info = NSProcessInfo.processInfo;
    const char *request = getenv("DM_OUTPUT_SCALE");
    dm_presentation_plan p = dm_plan_presentation(self.bounds.size.width, self.bounds.size.height,
        native, self.maxPixelWidth, request, info.physicalMemory, (int)info.thermalState, info.lowPowerModeEnabled);
    if (!p.width || !p.height) return;
    // Keep UIView and its backing layer in agreement; independently set the drawable.
    if (fabs(self.contentScaleFactor - p.scale) > 0.0001) self.contentScaleFactor = p.scale;
    if (fabs(l.contentsScale - p.scale) > 0.0001) l.contentsScale = p.scale;
    screen_refresh();
    CGSize px = CGSizeMake(p.width, p.height);
    if (!CGSizeEqualToSize(l.drawableSize, px)) { l.drawableSize = px; dm_fstep_settle(); }
    NSString *line = [NSString stringWithFormat:@"runtime output choice=%s cap=%u actual=%.0fx%.0f",
        request ?: "default", p.effective_cap, l.drawableSize.width, l.drawableSize.height];
    static NSString *last;
    if (![line isEqualToString:last]) { last = [line copy]; LOG("%s", line.UTF8String); }'''
ORIGINAL = """    if (!CGSizeEqualToSize(l.drawableSize, px)) { l.drawableSize = px; dm_fstep_settle(); }"""
LIVE = '''    if (!strcmp(env, "DM_OUTPUT_SCALE")) {
        if (value) {
            [g_root.game setNeedsLayout];
            LOG("front end: output resolution %s (in-game menu)", value);
        }
        return true;
    }
'''
SETTINGS = (
    "DM_OUTPUT_SCALE\tchoice\tauto=อัตโนมัติ,480=480p (ประหยัด),540=540p (ลื่น),720=720p (สมดุล),860=860p,1080=1080p,0=Native"
    "\t540\tplatform:ios\tGame\tความละเอียดภาพส่งขึ้นจอ"
    "\tจำกัดขนาด Metal drawable จริง ไม่ใช่ความละเอียด 3D ภายใน อัตโนมัติจะลดความละเอียดเมื่อเครื่องร้อนหรือประหยัดพลังงาน\tlevel=basic"
)
LABELS = {
    "DM_OPMODE": ("โหมดคอนโซล", "โหมดพกพาช่วยลดภาระการเรนเดอร์ในแอปที่รองรับ"),
    "DM_PRESENT_UPSCALE": ("การอัปสเกล", "โหมดมาตรฐานลดภาระเมื่อเทียบกับการอัปสเกลขั้นสูง"),
    "DM_NVN_ANISO": ("ความคมพื้นผิว", "ค่าเริ่มต้นรักษารูปแบบเดิม ระดับสูงอาจเพิ่มภาระ GPU"),
    "DM_FPS": ("เป้าหมาย FPS", "จังหวะส่งเฟรมไม่ใช่การปลดล็อกเฟรมเรตของตัวแอป"),
    "DM_FPS_TARGET": ("เป้าหมาย FPS", "ตัวเลือกขึ้นกับ Runtime และแอปที่รองรับ"),
    "DM_RENDER_SCALE": ("ความละเอียด 3D ภายใน", "แสดงเฉพาะโปรเจกต์ที่มีจุดควบคุมความละเอียดภายในจริง"),
    "DM_LANG": ("ภาษาในแอปที่รองรับ", "เลือกได้เฉพาะภาษาที่มีในข้อมูลต้นฉบับ"),
    "DM_SHOW_FPS": ("แสดง FPS จริง", "แสดงจำนวนภาพที่ส่งขึ้นจอจริงต่อวินาที"),
    "DM_PICTURE_FIT": ("สัดส่วนภาพ", "เลือกแสดงภาพครบหรือขยายเต็มจอ"),
    "DM_PRESENT_SNAP": ("บัฟเฟอร์เฟรม", "ตัวเลือกปรับการส่งเฟรม"),
}

def apply(root: Path):
    front = root / "dm/ios/Sources/front_ios.m"
    settings = root / "dm/games/settings.tsv"
    existing = front.read_text(encoding="utf-8")
    if "dm_plan_presentation(" in existing:
        raise ValueError("Adapter already applied")
    if existing.count(START)!=1:
        raise ValueError("Incompatible presentation view revision")
    start=existing.index(START)
    end=existing.index(END,start)
    if ORIGINAL not in existing[start:end] or "CGFloat scale = screen ? screen.nativeScale" not in existing[start:end]:
        raise ValueError("Unrecognized drawable implementation")
    text=existing[:start]+BODY+existing[end:]
    marker='#include <errno.h>'
    if text.count(marker)!=1: raise ValueError("Missing include anchor")
    text=text.replace(marker,marker+'\n#include <stdlib.h>\n#include "presentation_policy.h"',1)
    anchor='    if (!env || !g_root.game) return false;\n'
    if text.count(anchor)!=1: raise ValueError("Missing settings callback")
    if 'if (!strcmp(env, "DM_OUTPUT_SCALE"))' not in text:
        text=text.replace(anchor,anchor+LIVE,1)
    # Thermal/power changes may occur off the main thread. Refresh layout there.
    a='(void)n; LOG("front end: thermal state → %d (%.0f s after launch)", dm_thermal_now(), (now_ns() - g_t0_ns) / 1e9);'
    b='(void)n; LOG("front end: Low Power Mode → %s (%.0f s after launch)", dm_low_power_now() ? "on" : "off", (now_ns() - g_t0_ns) / 1e9); screen_refresh();'
    refresh=' dispatch_async(dispatch_get_main_queue(), ^{ [g_root.game setNeedsLayout]; });'
    for old in (a,b):
        if text.count(old)!=1: raise ValueError("Missing power observation anchor")
        text=text.replace(old,old+refresh,1)
    rows=settings.read_text(encoding="utf-8").splitlines()
    new=[]
    found=False
    for row in rows:
        fields=row.split("\t")
        key=fields[0]
        if key=="DM_OUTPUT_SCALE":
            if found: raise ValueError("Duplicate output scale row")
            new.append(SETTINGS); found=True; continue
        if key in LABELS and len(fields)>=8:
            fields[6],fields[7]=LABELS[key]
            # Do not fabricate unsupported FPS options or additional game languages.
            row="\t".join(fields)
        new.append(row)
    if not found:
        index=next(i for i,r in enumerate(new) if r.startswith("DM_PRESENT_UPSCALE\t"))
        new.insert(index,SETTINGS)
    # All anchors and settings checked before writing.
    shutil.copyfile(HERE/"src/presentation_policy.h",front.parent/"presentation_policy.h")
    front.write_text(text,encoding="utf-8")
    settings.write_text("\n".join(new)+"\n",encoding="utf-8")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    apply(p.parse_args().source)
