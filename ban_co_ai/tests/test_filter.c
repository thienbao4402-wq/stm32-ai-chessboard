#include <assert.h>
#include <stdio.h>
#include "../stm32/hall_filter.h"
int main(void) {
    HallFilter f;HallFilter_Init(&f,200U);
    assert(f.uncertain[0] && f.stable[0]==0);
    HallFilter_Sample(&f,0,1,0,1);
    HallFilter_Sample(&f,0,1,199,1);
    assert(f.stable[0]==0 && f.uncertain[0]);
    HallFilter_Sample(&f,0,1,200,1);
    assert(f.stable[0]==1 && !f.uncertain[0]);
    for(unsigned now=210;now<500;now+=10)
        HallFilter_Sample(&f,0,(now/10)&1U,now,1);
    assert(f.stable[0]==1 && f.uncertain[0]);
    HallFilter_Sample(&f,0,0,500,1);
    HallFilter_Sample(&f,0,0,699,1);
    assert(f.stable[0]==1);
    HallFilter_Sample(&f,0,0,700,1);
    assert(f.stable[0]==0 && !f.uncertain[0]);
    HallFilter_Sample(&f,1,1,0,1);
    HallFilter_Sample(&f,1,1,200,1);
    HallFilter_Sample(&f,0,0,701,0);
    assert(f.uncertain[0] && f.stable[1]==1 && !f.uncertain[1]);
    HallFilter_Init(&f,200U);
    HallFilter_Sample(&f,63,1,0xffffff80U,1);
    HallFilter_Sample(&f,63,1,72U,1);
    assert(f.stable[63]==1 && !f.uncertain[63]);
    puts("Hall filter: ổn định 200ms, chống nhảy, độc lập từng ô, wrap tick: PASS");
    return 0;
}
