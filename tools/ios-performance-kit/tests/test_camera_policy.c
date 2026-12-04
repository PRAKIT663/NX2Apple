#include "camera_policy.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    assert(!dm_camera_accept(DM_CAMERA_OFF,0.9,0.5));
    assert(!dm_camera_accept(DM_CAMERA_RIGHT,0.6,0.5));
    assert(dm_camera_accept(DM_CAMERA_RIGHT,0.8,0.5));
    assert(dm_camera_accept(DM_CAMERA_HALF,0.5,0.5));
    assert(dm_camera_accept(DM_CAMERA_FREE,0.1,0.1));
    assert(!dm_camera_accept(DM_CAMERA_FREE,1.1,0.5));
    assert(!dm_camera_accept(DM_CAMERA_FREE,NAN,0.5));
    int32_t x=1000,y=-2500;
    dm_camera_axes(&x,&y,1,false,false,true);assert(x==1000&&y==-2500);
    dm_camera_axes(&x,&y,2,true,false,true);assert(x==-2000&&y==-5000);
    dm_camera_axes(&x,&y,0.5,false,true,true);assert(x==-1000&&y==2500);
    x=32767;y=32767;dm_camera_axes(&x,&y,2,false,false,true);
    assert(hypot(x,y)<=32768.0);
    dm_camera_axes(&x,&y,2,false,false,false);assert(!x&&!y);
    puts("PASS: camera area, sensitivity, axis inversion, radial cap and disabled release");
}
