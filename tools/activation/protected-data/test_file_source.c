/* Pure C boundary tests. No real data, token, network, or Swift SDK is needed. */
#include "protected_file_source.h"
#include <assert.h>
#include <stdlib.h>

static uint64_t logical_size = 3u * NXPD_READ_WINDOW;
static int permitted = 1;
static unsigned calls = 0;
static unsigned fail_at = 0;
int32_t nxpd_size(uint64_t handle, uint64_t *size) {
    if (!permitted || handle != 1) return -1;
    *size = logical_size;
    return 0;
}
int32_t nxpd_read(uint64_t handle, uint64_t offset, void *out, int32_t count) {
    calls++;
    if (!permitted || handle != 1 || (fail_at && calls >= fail_at)) return -2;
    assert(count >= 0 && (uint32_t)count <= NXPD_READ_WINDOW);
    assert(offset <= logical_size && (uint64_t)count <= logical_size - offset);
    memset(out, 0x42, (size_t)count);
    return count;
}
void nxpd_close(uint64_t handle) { (void)handle; permitted = 0; }

int main(void) {
    nxpd_file_source file;
    nxpd_file_mapping map;
    size_t count = 2u * NXPD_READ_WINDOW + 127u;
    unsigned char *buffer = malloc(count);
    assert(buffer);
    assert(nxpd_file_init(&file, 1));
    assert(nxpd_file_read(&file, 3, buffer, count));
    assert(calls == 3);
    for (size_t i=0; i<count; i++) assert(buffer[i] == 0x42);
    calls = 0; fail_at = 2;
    memset(buffer, 0x99, count);
    assert(!nxpd_file_read(&file, 0, buffer, count));
    assert(errno == EACCES && calls == 2);
    for (size_t i=0; i<NXPD_READ_WINDOW; i++) assert(!buffer[i]);
    for (size_t i=NXPD_READ_WINDOW; i<count; i++) assert(buffer[i] == 0x99);
    fail_at = 0;
    assert(nxpd_file_map(&file, 20, 8192, &map));
    assert(map.size == 8192 && ((const unsigned char *)map.data)[8191] == 0x42);
    nxpd_file_unmap(&map);
    assert(!map.base && !map.size);
    assert(!nxpd_file_map(&file, 0, NXPD_MAX_MAPPING+1, &map));
    assert(!nxpd_file_read(&file, UINT64_MAX, buffer, count));
    nxpd_close(1);
    assert(!nxpd_file_read(&file, 0, buffer, 1));
    assert(!nxpd_file_map(&file, 0, 8192, &map));
    free(buffer);
    return 0;
}
