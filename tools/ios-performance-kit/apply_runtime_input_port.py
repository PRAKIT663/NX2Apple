#!/usr/bin/env python3
"""Optional source-only native input port for the recognized public iOS frontend.

Install into a caller-provided copy of generic frontend source, never a game
binary or its data. Existing input owner, settings and authorization remain.
"""
import argparse
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent

def one(s, old, new):
    if s.count(old) != 1:
        raise ValueError('Unrecognized native input owner anchor: ' + old[:90])
    return s.replace(old, new, 1)

def apply(root):
    pad = root / 'dm/ios/Sources/DmGamepad.m'
    s = pad.read_text(encoding='utf-8')
    if 'RuntimeNativeInputPort.h' in s:
        raise ValueError('Already applied')
    s = one(s, '#import "DmGameMenu.h"', '#import "DmGameMenu.h"\n#include "RuntimeNativeInputPort.h"')
    s = one(s, 'static int32_t g_touch_lx, g_touch_ly, g_touch_rx, g_touch_ry;',
        'static int32_t g_touch_lx, g_touch_ly, g_touch_rx, g_touch_ry;\nstatic EmberNativeInputPort g_ember_port; // guarded by g_mu')
    s = one(s, '    dm_input_set(g_touch_btn | g_shake_btn, g_touch_lx, g_touch_ly, g_touch_rx, g_touch_ry);', '''    EmberNativeInput original={g_touch_btn,g_touch_lx,g_touch_ly,g_touch_rx,g_touch_ry};
    EmberNativeInput combined=ember_port_merge(&g_ember_port,original);
    dm_input_set(combined.buttons | g_shake_btn, combined.lx, combined.ly, combined.rx, combined.ry);''')
    s = one(s, '// ---- Motion: the phone as the controller\'s six-axis sensor, and shaking it ----', '''// The existing native owner is the only publisher. A host-owned overlay feeds
// a snapshot through a short-lived input generation; no authorization is created here.
uint64_t dm_ember_input_begin(void) {
    pthread_mutex_lock(&g_mu); uint64_t generation=ember_port_begin(&g_ember_port); pthread_mutex_unlock(&g_mu);
    publish(); return generation;
}
bool dm_ember_input_current(uint64_t generation) {
    pthread_mutex_lock(&g_mu);
    bool current=generation && g_ember_port.active && g_ember_port.generation==generation;
    pthread_mutex_unlock(&g_mu); return current;
}
bool dm_ember_input_submit(uint64_t generation,EmberNativeInput s) {
    pthread_mutex_lock(&g_mu); bool accepted=ember_port_accept(&g_ember_port,generation,s); pthread_mutex_unlock(&g_mu);
    if (accepted) publish();
    return accepted;
}
void dm_ember_input_end(uint64_t generation) {
    pthread_mutex_lock(&g_mu); bool ended=ember_port_end(&g_ember_port,generation); pthread_mutex_unlock(&g_mu);
    if (ended) publish();
}

// ---- Motion: the phone as the controller's six-axis sensor, and shaking it ----''')
    s = one(s, '- (void)reset { [_owner removeAllObjects];',
        '- (void)reset { pthread_mutex_lock(&g_mu); ember_port_reset(&g_ember_port); pthread_mutex_unlock(&g_mu); [_owner removeAllObjects];')
    old='pthread_mutex_lock(&g_mu); memset(g_recenter_pad, 0, sizeof g_recenter_pad); g_sticks_since = 0; g_shake_btn = 0; pthread_mutex_unlock(&g_mu); publish();'
    if s.count(old)!=2:
        raise ValueError('Unrecognized lifecycle reset anchors')
    s=s.replace(old,old.replace('pthread_mutex_lock(&g_mu);','pthread_mutex_lock(&g_mu); ember_port_reset(&g_ember_port);',1))
    # Validate all anchors before writing any files.
    for name in ('RuntimeNativeInput.h','RuntimeNativeInputPort.h'):
        shutil.copyfile(HERE/'runtime'/name,pad.parent/name)
    pad.write_text(s,encoding='utf-8')

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    apply(p.parse_args().source)
