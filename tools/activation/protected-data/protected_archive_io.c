#include "protected_archive_io.h"
#include "protected_file_source.h"
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

enum { MAX_FILES = 64, MAX_OPEN = 128 };
typedef struct {
    char *logical;
    char *ciphertext;
    nxpd_file_source source;
} registered_file;
typedef struct {
    int used;
    int fd;
    nxpd_file_source source;
} open_file;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static registered_file registered[MAX_FILES];
static open_file opened[MAX_OPEN];
static int required;
static unsigned registered_count;

static registered_file *find_path(const char *path) {
    if (!path) return NULL;
    for (unsigned i=0;i<registered_count;i++)
        if (!strcmp(path,registered[i].logical)) return &registered[i];
    return NULL;
}
static open_file *find_fd(int fd) {
    for (unsigned i=0;i<MAX_OPEN;i++)
        if (opened[i].used && opened[i].fd==fd) return &opened[i];
    return NULL;
}
int nxpa_register(const char *logical,const char *ciphertext,uint64_t handle) {
    if (!logical || !ciphertext || logical[0]!='/' || ciphertext[0]!='/' ||
        strlen(logical)>=PATH_MAX || strlen(ciphertext)>=PATH_MAX) {
        errno=EINVAL;return 0;
    }
    nxpd_file_source source;
    if (!nxpd_file_init(&source,handle)) return 0;
    if (source.length>INT64_MAX) {errno=EOVERFLOW;return 0;}
    pthread_mutex_lock(&lock);
    if (registered_count>=MAX_FILES || find_path(logical)) {
        pthread_mutex_unlock(&lock);errno=EEXIST;return 0;
    }
    char *a=strdup(logical),*b=strdup(ciphertext);
    if (!a || !b) {
        free(a);free(b);pthread_mutex_unlock(&lock);errno=ENOMEM;return 0;
    }
    registered[registered_count++]=(registered_file){a,b,source};
    pthread_mutex_unlock(&lock);
    return 1;
}
int nxpa_require_protected(void) {
    pthread_mutex_lock(&lock);
    required=1;
    pthread_mutex_unlock(&lock);
    return 1;
}
int nxpa_clear(void) {
    pthread_mutex_lock(&lock);
    for (unsigned i=0;i<MAX_OPEN;i++) if (opened[i].used) {
        pthread_mutex_unlock(&lock);errno=EBUSY;return 0;
    }
    for (unsigned i=0;i<registered_count;i++) {
        free(registered[i].logical);free(registered[i].ciphertext);
    }
    memset(registered,0,sizeof registered);registered_count=0;
    pthread_mutex_unlock(&lock);
    return 1;
}
static int authorized_size(nxpd_file_source source, struct stat *st) {
    uint64_t size=0;
    if (nxpd_size(source.handle,&size) || size!=source.length) {
        errno=EACCES;return -1;
    }
    st->st_size=(off_t)size;
    return 0;
}
int nxpa_is_registered(const char *logical) {
    pthread_mutex_lock(&lock);
    int found=find_path(logical)!=NULL;
    pthread_mutex_unlock(&lock);
    return found;
}
int nxpa_stat(const char *path,struct stat *st) {
    if (!st || !path) {errno=EINVAL;return -1;}
    pthread_mutex_lock(&lock);
    registered_file *file=find_path(path);
    int result;
    if (file) {
        result=stat(file->ciphertext,st);
        if (!result) result=authorized_size(file->source,st);
    } else if (required) {errno=EACCES;result=-1;}
    else result=stat(path,st);
    pthread_mutex_unlock(&lock);
    return result;
}
int nxpa_open(const char *path) {
    if (!path) {errno=EINVAL;return -1;}
    pthread_mutex_lock(&lock);
    registered_file *file=find_path(path);
    if (!file) {
        int fd;
        if (required) {errno=EACCES;fd=-1;}
        else fd=open(path,O_RDONLY|O_CLOEXEC);
        pthread_mutex_unlock(&lock);return fd;
    }
    struct stat st;
    if (authorized_size(file->source,&st)) {
        pthread_mutex_unlock(&lock);return -1;
    }
    unsigned slot=0;
    while (slot<MAX_OPEN && opened[slot].used) slot++;
    if (slot==MAX_OPEN) {pthread_mutex_unlock(&lock);errno=EMFILE;return -1;}
    // The descriptor is used for lifetime tracking only. Its ciphertext
    // bytes must never be passed directly to the archive parser.
    int fd=open(file->ciphertext,O_RDONLY|O_CLOEXEC);
    if (fd>=0) opened[slot]=(open_file){1,fd,file->source};
    pthread_mutex_unlock(&lock);
    return fd;
}
int nxpa_fstat(int fd,struct stat *st) {
    if (!st) {errno=EINVAL;return -1;}
    pthread_mutex_lock(&lock);
    open_file *file=find_fd(fd);
    int result;
    if (file) {result=fstat(fd,st);if (!result)result=authorized_size(file->source,st);}
    else if (required) {errno=EACCES;result=-1;}
    else result=fstat(fd,st);
    pthread_mutex_unlock(&lock);
    return result;
}
ssize_t nxpa_pread(int fd,void *buf,size_t count,off_t offset) {
    if (offset<0 || count>SSIZE_MAX || (count && !buf)) {errno=EINVAL;return -1;}
    pthread_mutex_lock(&lock);
    open_file *file=find_fd(fd);
    if (!file) {
        int enabled=required;
        pthread_mutex_unlock(&lock);
        if (enabled) {errno=EACCES;return -1;}
        return pread(fd,buf,count,offset);
    }
    nxpd_file_source source=file->source;
    pthread_mutex_unlock(&lock);
    if ((uint64_t)offset>=source.length) {
        uint64_t live=0;
        if (nxpd_size(source.handle,&live) || live!=source.length) {errno=EACCES;return -1;}
        return 0;
    }
    if (count>source.length-(uint64_t)offset) count=(size_t)(source.length-(uint64_t)offset);
    if (!nxpd_file_read(&source,(uint64_t)offset,buf,count)) return -1;
    return (ssize_t)count;
}
void *nxpa_map(int fd,size_t count,off_t offset) {
    if (offset<0 || !count) {errno=EINVAL;return MAP_FAILED;}
    pthread_mutex_lock(&lock);
    open_file *file=find_fd(fd);
    if (!file) {
        int enabled=required;
        pthread_mutex_unlock(&lock);
        if (enabled) {errno=EACCES;return MAP_FAILED;}
        return mmap(NULL,count,PROT_READ,MAP_SHARED,fd,offset);
    }
    nxpd_file_source source=file->source;
    pthread_mutex_unlock(&lock);
    nxpd_file_mapping memory;
    if (!nxpd_file_map(&source,(uint64_t)offset,count,&memory)) return MAP_FAILED;
    // Existing callers release the anonymous range with munmap.
    return memory.base;
}
int nxpa_close(int fd) {
    pthread_mutex_lock(&lock);
    open_file *file=find_fd(fd);
    if (file) memset(file,0,sizeof *file);
    int result=close(fd);
    pthread_mutex_unlock(&lock);
    return result;
}
