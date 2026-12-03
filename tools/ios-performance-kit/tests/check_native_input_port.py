#!/usr/bin/env python3
"""Run the exact installed common publisher in an independent C harness."""
import argparse
import pathlib
import shutil
import sys
import tempfile

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import apply_runtime_input_port

def check(source, output):
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp)
        relative=pathlib.Path('dm/ios/Sources/DmGamepad.m')
        pad=root/relative
        pad.parent.mkdir(parents=True)
        shutil.copyfile(source/relative,pad)
        original=pad.read_text()
        apply_runtime_input_port.apply(root)
        actual=pad.read_text()
        assert actual.count('ember_port_reset(&g_ember_port)')==3
        assert 'static EmberNativeInputPort g_ember_port;' in actual
        assert actual.count('dm_input_set(')==original.count('dm_input_set(')
        # The actual native ownership, physical path and renderer are untouched.
        assert actual[actual.index('// ---- Physical controllers ----'):actual.index('UIView *dm_gamepad_view(')] == original[original.index('// ---- Physical controllers ----'):original.index('UIView *dm_gamepad_view(')]
        try: apply_runtime_input_port.apply(root)
        except ValueError: pass
        else: raise AssertionError('duplicate application must fail')
        publisher=actual[actual.index('static void publish(void)'):actual.index('// ---- Motion: the phone')]
        output.write_text('''#include <pthread.h>
#include <assert.h>
#include <stdio.h>
#include "RuntimeNativeInputPort.h"
static pthread_mutex_t g_mu=PTHREAD_MUTEX_INITIALIZER;
static EmberNativeInputPort g_ember_port;
static uint64_t g_touch_btn,g_shake_btn;
static int32_t g_touch_lx,g_touch_ly,g_touch_rx,g_touch_ry;
static EmberNativeInput observed;
static void recenter_buttons_locked(void) {}
void dm_input_set(uint64_t buttons,int32_t lx,int32_t ly,int32_t rx,int32_t ry) {
    observed=(EmberNativeInput){buttons,lx,ly,rx,ry};
}
'''+publisher+'''
#ifndef EMBER_NATIVE_LINK_FIXTURE
int main(void) {
    g_touch_btn=DM_BTN_LS|DM_BTN_B; g_shake_btn=DM_BTN_SHAKE; g_touch_lx=12000;
    publish(); assert(observed.buttons==(g_touch_btn|g_shake_btn) && observed.lx==12000);
    assert(!dm_ember_input_submit(0,(EmberNativeInput){DM_BTN_A,0,24000,0,0}));
    uint64_t a=dm_ember_input_begin(); assert(a && dm_ember_input_current(a));
    assert(dm_ember_input_submit(a,(EmberNativeInput){DM_BTN_A,0,24000,32767,0}));
    assert(observed.buttons==(g_touch_btn|g_shake_btn|DM_BTN_A));
    assert(!observed.lx && observed.ly==24000 && observed.rx==32767);
    // Native reset/rotation/modal invalidates pending input from old touches.
    pthread_mutex_lock(&g_mu); ember_port_reset(&g_ember_port); pthread_mutex_unlock(&g_mu); publish();
    assert(observed.buttons==(g_touch_btn|g_shake_btn) && observed.lx==12000 && !observed.rx);
    assert(!dm_ember_input_current(a));
    assert(!dm_ember_input_submit(a,(EmberNativeInput){DM_BTN_A,0,32767,0,32767}));
    uint64_t b=dm_ember_input_begin(); assert(b && b!=a);
    assert(dm_ember_input_submit(b,(EmberNativeInput){DM_BTN_ZL,0,2000,0,0}));
    assert(observed.buttons==(g_touch_btn|g_shake_btn|DM_BTN_ZL) && observed.lx==12000);
    dm_ember_input_end(a); assert(observed.buttons & DM_BTN_ZL);
    dm_ember_input_end(b); assert(observed.buttons==(g_touch_btn|g_shake_btn));
    assert(!dm_ember_input_submit(b,(EmberNativeInput){DM_BTN_X,0,0,0,0}));
    puts("PASS: installed native common publisher preserves legacy input, motion and invalidates old overlay callbacks");
    return 0;
}
#endif
''')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=pathlib.Path)
    p.add_argument('output',type=pathlib.Path)
    a=p.parse_args(); check(a.source,a.output)
