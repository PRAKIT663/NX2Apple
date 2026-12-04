#include "presentation_policy.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    const uint64_t four=UINT64_C(4)<<30, six=UINT64_C(6)<<30;
    dm_presentation_plan p;
    p=dm_plan_presentation(2096,1179,1,0,"540",six,0,0);
    assert(p.width==960 && p.height==540);
    p=dm_plan_presentation(2096,1179,1,0,"720",six,0,0);
    assert(p.width==1280 && p.height==720);
    p=dm_plan_presentation(2096,1179,1,0,"480",four,0,0);
    assert(p.width==853 && p.height==480);
    p=dm_plan_presentation(2096,1179,1,0,"0",six,0,0);
    assert(p.width==2096 && p.height==1179);
    p=dm_plan_presentation(393,699,3,0,"540",four,0,0);
    assert(p.width==540 && p.height<=961);
    p=dm_plan_presentation(2096,1179,1,0,"auto",four,0,0);
    assert(p.height==540);
    p=dm_plan_presentation(2096,1179,1,0,"auto",six,0,0);
    assert(p.height==720);
    p=dm_plan_presentation(2096,1179,1,0,"auto",six,2,0);
    assert(p.height==540);
    p=dm_plan_presentation(2096,1179,1,0,"auto",six,3,0);
    assert(p.height==480);
    p=dm_plan_presentation(2096,1179,1,0,"auto",six,0,1);
    assert(p.height==540);
    p=dm_plan_presentation(2096,1179,1,900,"720",six,0,0);
    assert(p.width==900 && p.height<=720);
    p=dm_plan_presentation(640,360,1,0,"720",six,0,0);
    assert(p.width==640 && p.height==360);
    p=dm_plan_presentation(2096,1179,1,0,NULL,six,0,0);
    assert(p.height==540);
    p=dm_plan_presentation(2096,1179,1,0,"malformed",six,0,0);
    assert(p.height==540);
    p=dm_plan_presentation(0,1179,1,0,"720",six,0,0);
    assert(!p.width);
    p=dm_plan_presentation(2096,1179,NAN,0,"720",six,0,0);
    assert(!p.width);
    puts("PASS: 16 generic tests; 480p, 540p, 720p, native, rotation, memory class, thermal, power, external display and invalid geometry");
}
