#include <assert.h>
#include <stdio.h>
#include "RuntimeNativeInput.h"

int main(void) {
    const char *names[]={"A","B","X","Y","L","R","ZL","ZR"};
    const uint64_t bits[]={DM_BTN_A,DM_BTN_B,DM_BTN_X,DM_BTN_Y,DM_BTN_L,DM_BTN_R,DM_BTN_ZL,DM_BTN_ZR};
    uint64_t all=0;
    for (unsigned i=0;i<8;i++) { assert(ember_native_action(names[i])==bits[i]); all|=bits[i]; }
    assert(!ember_native_action("PC_Q") && !ember_native_action(NULL));
    assert((all|ember_native_action("A"))==all);
    EmberNativeInputState s={0};
    ember_native_update(&s,all,1,-1,false,0,0,1);
    assert(s.state.buttons==all && s.state.lx==23170 && s.state.ly==23170);
    assert(!s.state.rx && !s.state.ry);
    ember_native_update(&s,DM_BTN_B,-1,1,true,0.25,-0.5,2);
    assert(s.state.buttons==DM_BTN_B && s.state.lx==-23170 && s.state.ly==-23170);
    assert(s.state.rx==8192 && s.state.ry==-16384);
    assert(!ember_native_expire_camera(&s,2.01));
    ember_native_update(&s,DM_BTN_A,0,-1,true,0,0,2.02);
    assert(s.state.rx==8192 && s.state.buttons==DM_BTN_A);
    assert(ember_native_expire_camera(&s,2.06));
    assert(!s.state.rx && !s.state.ry && s.state.ly==32767 && s.state.buttons==DM_BTN_A);
    ember_native_update(&s,DM_BTN_A,0,0,true,4,-4,3);
    assert(s.state.rx==23170 && s.state.ry==-23170);
    ember_native_update(&s,0,NAN,1,false,1,1,3.01);
    assert(!s.state.buttons && !s.state.lx && !s.state.ly && !s.state.rx && !s.state.ry);
    ember_native_update(&s,DM_BTN_ZL,1,0,true,1,1,4);
    ember_native_reset(&s);
    assert(!s.state.buttons && !s.state.lx && !s.state.ly && !s.state.rx && !s.state.ry && !s.camera_until);
    assert(!ember_native_expire_camera(&s,5));
    puts("PASS: existing native button constants, movement signs, camera pulse/expiry, invalid values and neutral state");
    return 0;
}
