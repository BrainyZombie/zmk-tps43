// SPDX-License-Identifier: GPL-3.0-only
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "protocol.h"
#include "maps.h"

int main(void) {
    uint8_t data[MAX_FEATURE];
    assert(parse_trace("overlap")==OVERLAP && parse_trace("scroll")==SCROLL);
    assert(parse_trace("OVERLAP")==INVALID && parse_trace("left\nright")==INVALID);
    assert(parse_trace("")==INVALID && parse_trace("scroll ")==INVALID);
    for (enum trace t=SCROLL;t<INVALID;t++) {
        const unsigned end=steps(t);
        int first=0,mid=0,last=0;
        for(unsigned i=0;i<end+4;i++) {
            unsigned ms=i<end ? 8*i : 8*end+(unsigned[]){0,10,10,20}[i-end];
            size_t n=frame(t,i,1,ms,data);
            assert(n==(i==end+3 ? 11u : 11+9*fingers(t)));
            assert(data[6]==(i>=end ? 2:3) && data[7]==0x31);
            assert((data[8]|(data[9]<<8)|(data[10]<<16))==(int)(8*ms+4));
            int ids=0;
            for (size_t j=11;j<n;j+=9) {
                int state=data[j+3]>>5;
                assert(state==(i==end+2 && j==11 ? 0 : i>=end ? 7 : i ? 4:3));
                assert(data[j+7]==(i>=end ? 0 : 0x25));
                ids |= 1 << (data[j+8]&15);
            }
            if(i<end+3) assert(ids==(2<<fingers(t))-2);
            int x=((int)(data[11]|(data[12]<<8))&8191);
            if (x>=4096) x-=8192;
            if(!i)first=x;
            if(i==end/2)mid=x;
            if(i==end-1)last=x;
            assert(fwrite(data,1,n,stdout)==n);
        }
        if (t==PEEK) assert(mid<first && last==first);
        if (t==SPREAD || t==LEFT) assert(last<first);
        if (t==PINCH || t==RIGHT) assert(last>first);
    }
    frame(LEFT,0,15,1<<21,data);
    assert(data[8]==4 && !data[9] && !data[10]);
    assert(data[19]==0x8f && data[28]==0x81 && data[37]==0x82);
    struct features f={.mode=1};
    const uint8_t ids[]={0,2,0xdb,0xd1,0xd3,0xd0,0xa1,0xd9,0x7f,0xc8};
    const uint8_t lens[]={1,1,71,1,12,15,6,16,4,1};
    for(size_t i=0;i<sizeof ids;i++){
        assert(feature_read(&f,ids[i],data)==lens[i]);
        assert(fwrite(data,1,lens[i],stdout)==lens[i]);
        feature_write(&f,1,ids[i]);
        assert(feature_read(&f,1,data)==(i<2 ? 0 : 4));
        if(i>=2) assert(!memcmp(data,(uint8_t[]){ids[i],0,lens[i],0},4));
    }
    feature_write(&f,2,0);
    assert(feature_read(&f,2,data)==1 && *data==0);
    assert(!feature_read(&f,0xf1,data));
    assert(sizeof(touch_map)==213 && sizeof(keyboard_map)==43);
    assert(sizeof(management_map)==31 && sizeof(actuator_map)==36);
}
