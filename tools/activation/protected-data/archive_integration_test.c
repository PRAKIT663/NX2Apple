/* Uses the actual generic archive/index and mapping readers, adapted to
 * protected byte sources. Test data is an original, tiny synthetic archive. */
#include "romfs_identity.h"
#include "protected_data_native.h"
#include "msl_image.h"
#include <assert.h>
#include <stdio.h>

int nxpa_archive_consumer_test(const char *logical) {
    const char *sample="original archive payload";
    romfs_img *mount=romfs_image_open(logical);
    if (!mount || mount->n!=2) return 1;
    const img_ent *entry=msl_image_find(mount,"sample.bin");
    char bytes[64]={0};
    if (!entry || entry->b!=strlen(sample) ||
        !romfs_image_read(mount->fd,bytes,(size_t)entry->b,(off_t)entry->a) ||
        strcmp(bytes,sample)) {romfs_image_close(mount);return 2;}
    msl_map mapped;
    if (!msl_image_map(mount,entry,&mapped)) {romfs_image_close(mount);return 3;}
    int ok=mapped.size==strlen(sample) && !memcmp(mapped.data,sample,mapped.size);
    munmap(mapped.base,mapped.base_len);
    romfs_image_close(mount);
    return ok?0:4;
}
int nxpa_archive_denied_test(const char *logical) {
    romfs_img *mount=romfs_image_open(logical);
    if (!mount) return 0;
    romfs_image_close(mount);
    return 1;
}

int nxpa_archive_integration_test(uint64_t handle,const char *encrypted_path) {
    const char *logical="/nxpd-integration/authorized.img";
    const char *sample="original archive payload";
    struct stat st;
    if (!nxpa_register(logical,encrypted_path,handle) || !nxpa_require_protected()) return 1;
    if (nxpa_stat(logical,&st) || st.st_size<32) return 2;
    // A file can only be opened under its registered logical path.
    if (nxpa_open(encrypted_path)>=0) return 3;
    romfs_img *mount=romfs_image_open(logical);
    if (!mount || mount->n!=2) return 4;
    const img_ent *entry=msl_image_find(mount,"sample.bin");
    if (!entry || entry->b!=strlen(sample)) return 5;
    char bytes[64]={0};
    if (!romfs_image_read(mount->fd,bytes,(size_t)entry->b,(off_t)entry->a) ||
        strcmp(bytes,sample)) return 6;
    romfs_id identity;
    if (!romfs_id_of_image(logical,&identity) || identity.size!=(uint64_t)st.st_size) return 7;
    msl_map mapped;
    if (!msl_image_map(mount,entry,&mapped) ||
        mapped.size!=strlen(sample) || memcmp(mapped.data,sample,mapped.size)) return 8;
    munmap(mapped.base,mapped.base_len);
    // A lost native lease must not cause a raw file fallback.
    nxpd_close(handle);
    if (romfs_image_read(mount->fd,bytes,1,(off_t)entry->a) ||
        msl_image_map(mount,entry,&mapped) || romfs_image_open(logical)) return 9;
    romfs_image_close(mount);
    if (!nxpa_clear() || nxpa_open(encrypted_path)>=0) return 10;
    return 0;
}
