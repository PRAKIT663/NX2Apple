#include "protected_file_source.h"
#include <stdint.h>
#include <string.h>
#include <pthread.h>

struct job { uint64_t handle; const uint8_t *plain; uint64_t size; int ok; };
static void *worker(void *arg) {
    struct job *j = arg;
    uint8_t out[97];
    j->ok=1;
    for (unsigned i=0;i<300;++i) {
        uint64_t offset=((uint64_t)i*131u+4090u) % (j->size-sizeof(out));
        if(nxpd_read(j->handle,offset,out,sizeof(out))!=(int32_t)sizeof(out)
            || memcmp(out,j->plain+offset,sizeof(out))) {j->ok=0;break;}
    }
    return 0;
}
int nxpd_bridge_test(uint64_t handle, const uint8_t *plain, uint64_t expected_size) {
    uint64_t size=0;
    uint8_t out[256], sentinel[256];
    memset(sentinel,0xa5,sizeof sentinel);
    if(nxpd_size(handle,&size)!=0 || size!=expected_size || size<9000) return 1;
    if(nxpd_read(handle,4090,out,256)!=256 || memcmp(out,plain+4090,256)) return 2;
    memcpy(out,sentinel,sizeof out);
    if(nxpd_read(handle,size-1,out,256)>=0 || memcmp(out,sentinel,sizeof out)) return 3;
    if(nxpd_read(handle,0,out,-1)>=0 || nxpd_read(handle,0,NULL,1)>=0) return 4;
    if(nxpd_read(handle,size,NULL,0)!=0) return 5;
    nxpd_file_source source;
    nxpd_file_mapping map;
    if (!nxpd_file_init(&source,handle) || source.length!=size) return 10;
    if (!nxpd_file_read(&source,4090,out,256) || memcmp(out,plain+4090,256)) return 11;
    if (!nxpd_file_map(&source,4090,256,&map) || map.size!=256 ||
        memcmp(map.data,plain+4090,256)) return 12;
    nxpd_file_unmap(&map);
    if (map.base || map.size || nxpd_file_map(&source,size-1,256,&map)) return 13;
    if (nxpd_file_map(&source,0,NXPD_MAX_MAPPING+1,&map)) return 14;
    struct job a={handle,plain,size,0}, b={handle,plain,size,0};
    pthread_t ta,tb;
    if(pthread_create(&ta,0,worker,&a)) return 6;
    if(pthread_create(&tb,0,worker,&b)) {pthread_join(ta,0);return 7;}
    pthread_join(ta,0);pthread_join(tb,0);
    if(!a.ok||!b.ok) return 8;
    nxpd_close(handle);
    if(nxpd_size(handle,&size)==0 || nxpd_read(handle,0,out,1)>=0) return 9;
    if (nxpd_file_read(&source,0,out,1) || nxpd_file_map(&source,0,256,&map)) return 15;
    nxpd_close(handle);
    return 0;
}
