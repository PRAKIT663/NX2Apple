/* Portable fake-session driver. The same C integration test is also run with
 * the real CryptoKit session in the iOS/macOS preflight. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "protected_data_native.h"
static unsigned char *bytes;
static size_t length;
static int authorized=1;
int nxpa_archive_integration_test(uint64_t handle,const char *encrypted_path);
int32_t nxpd_size(uint64_t h,uint64_t *size) {
    if (!authorized||h!=1||!size) return -1;
    *size=length;return 0;
}
int32_t nxpd_read(uint64_t h,uint64_t off,void *out,int32_t count) {
    if (!authorized||h!=1||count<0||off>length||(size_t)count>length-off) return -1;
    memcpy(out,bytes+off,(size_t)count);return count;
}
void nxpd_close(uint64_t h) {if(h==1)authorized=0;}
int main(int argc,char **argv) {
    if(argc!=3)return 100;
    FILE *f=fopen(argv[1],"rb");if(!f)return 101;
    if(fseek(f,0,SEEK_END))return 102;
    long n=ftell(f);if(n<=0)return 103;length=(size_t)n; rewind(f);
    bytes=malloc(length);
    if(!bytes||fread(bytes,1,length,f)!=length)return 104;
    fclose(f);
    int result=nxpa_archive_integration_test(1,argv[2]);
    free(bytes);
    if(result)fprintf(stderr,"archive integration test failed: %d\n",result);
    return result;
}
