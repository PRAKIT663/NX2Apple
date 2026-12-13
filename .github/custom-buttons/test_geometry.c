#include <assert.h>
#include <string.h>
#include "NXButtonGeometry.h"

#define ROW(name, x, y, size) {x, y, size, .85},
#define NAME(name, x, y, size) #name,
static const NXButtonSpec buttons[] = { NX_BUTTONS(ROW) };
static const char *names[] = { NX_BUTTONS(NAME) };

int main(void) {
    const char *expected[] = {"A","B","X","Y","L3","R3","L","R","ZL","ZR","Plus","Minus",
                              "Dpad_Left","Dpad_Up","Dpad_Right","Dpad_Down","L_Stick","R_Stick"};
    assert(NXCount == 18);
    NXTarget t[NXCount];
    double areas[][4] = {{47,0,750,369}, {30,375,366,410}, {0,0,1200,800}, {0,0,760,360}};
    for (unsigned j = 0; j < sizeof areas/sizeof *areas; ++j) {
        double *a = areas[j];
        for (int i = 0; i < NXCount; ++i) {
            assert(!strcmp(expected[i], names[i]));
            t[i] = nxTarget(buttons[i], a[0], a[1], a[2], a[3]);
            assert(t[i].r > 0);
            assert(t[i].x-t[i].r >= a[0] && t[i].x+t[i].r <= a[0]+a[2]);
            assert(t[i].y-t[i].r >= a[1] && t[i].y+t[i].r <= a[1]+a[3]);
            assert(nxDistance(t[i], t[i].x, t[i].y) == 0);
            for (int k = 0; k < i; ++k)
                assert(hypot(t[k].x-t[i].x, t[k].y-t[i].y) >= t[k].r+t[i].r);
        }
        for (int i = 0; i < 4; ++i) {
            int b = NX_Dpad_Left + i;
            assert(nxCluster(t, t[i].x, t[i].y, NX_A) == (UINT64_C(1)<<i));
            assert(nxCluster(t, t[b].x, t[b].y, NX_Dpad_Left) == (UINT64_C(1)<<b));
        }
    }
    assert(nxCluster(t, .292*760, .74*360, NX_Dpad_Left) == 0);
    assert(nxCluster(t, (.292+.235)*380, (.62+.74)*180, NX_Dpad_Left) ==
           ((UINT64_C(1)<<NX_Dpad_Left) | (UINT64_C(1)<<NX_Dpad_Up)));
    NXTarget old = t[NX_A];
    t[NX_A] = nxTarget((NXButtonSpec){.5,.5,80,.4},0,0,760,360);
    assert(t[NX_A].r == 40 && nxCluster(t,380,180,NX_A) == 1);
    assert(nxCluster(t,old.x,old.y,NX_A) == 0);
    NXTarget edge = nxTarget((NXButtonSpec){0,1,60,1},10,10,760,360);
    assert(edge.x == 40 && edge.y == 340);
}
