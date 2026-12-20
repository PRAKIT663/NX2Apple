#pragma once
#include <fcntl.h>
#include <sys/stat.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <stdio.h>
#include <strings.h>
#include <errno.h>
static int connections_th_match(const char *p, const char *expected) {
    // The engine has already resolved this to an existing image entry.
    // Never use the guest path as a host filename.
    for (;;) {
        while (*p=='/' || *p==92) p++;
        if (p[0]=='.' && (p[1]=='/' || p[1]==92)) { p++; continue; }
        while (*p && *p!='/' && *p!=92) {
            if (*p++!=*expected++) return 0;
        }
        if (!*p) return !*expected;
        if (*expected++!='/') return 0;
    }
}
static int connections_th_open(const char *path) {
    static const struct { const char *guest; const char *file; unsigned version; } allowed[] = {
#define TH_ENTRY(group,base,version) {"data/ui/flash/OTHER/" group "/eng/" base ".gfx",base ".gfx",version}
        TH_ENTRY("gametitle","gametitle_lang",10),
        TH_ENTRY("modesel","modesel_txt",31),
        TH_ENTRY("stagesel","stagesel_txt",43),
        TH_ENTRY("freebtl_top","freebtl_top_txt",43),
        TH_ENTRY("freebtl_msg","freebtl_msg_txt",43),
        TH_ENTRY("freebtl_cp","freebtl_cp_txt",43),
        TH_ENTRY("freebtl_rlt","freebtl_rlt_txt",43)
#undef TH_ENTRY
    };
    if (!path || strncasecmp(path,"rom:",4)) return -1;
    path += 4;
    if (*path=='/') path++;
    if (!strncmp(path,"data/",5) && strncmp(path,"data/ui/flash/OTHER/",20)) return -1;
    for (size_t i=0;i<sizeof allowed/sizeof *allowed;i++) {
        if (!connections_th_match(path,allowed[i].guest)) continue;
        int dir=open("ThaiLanguage",O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        if (dir<0) {
            fprintf(stderr,"ThaiLanguage v2: folder unavailable errno=%d\n",errno);
            return -1;
        }
        int fd=openat(dir,allowed[i].file,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
        if (fd<0 && errno==ENOENT) {
            int inner=openat(dir,"ThaiLanguage",O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
            if (inner>=0) {
                fd=openat(inner,allowed[i].file,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
                close(inner);
            }
        }
        int issue=errno;
        close(dir);
        if (fd<0) {
            fprintf(stderr,"ThaiLanguage v2: unavailable %s errno=%d\n",allowed[i].file,issue);
            return -1;
        }
        struct stat st;
        unsigned char h[8];
        if (fstat(fd,&st)==0 && S_ISREG(st.st_mode) && st.st_size>=16 && st.st_size<=4194304 &&
            pread(fd,h,sizeof h,0)==(ssize_t)sizeof h && memcmp(h,"GFX",3)==0 &&
            h[3]==allowed[i].version && ((uint32_t)h[4]|((uint32_t)h[5]<<8)|
            ((uint32_t)h[6]<<16)|((uint32_t)h[7]<<24))==(uint32_t)st.st_size) return fd;
        fprintf(stderr,"ThaiLanguage v2: invalid GFX %s\n",allowed[i].file);
        close(fd);
        return -1;
    }
    return -1;
}
