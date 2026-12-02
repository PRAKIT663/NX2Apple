#ifndef PROTECTED_FILE_SOURCE_H
#define PROTECTED_FILE_SOURCE_H

/* Native read-only file source shared by archive/index readers. The underlying
 * opaque handle is authorized by ProtectedDataAccess. No OS file descriptor
 * is exposed and no cleartext file or global POSIX interposition is used. */
#include "protected_data_native.h"
#include <errno.h>
#include <stddef.h>
#include <string.h>
#include <sys/mman.h>

typedef struct {
    uint64_t handle;
    uint64_t length;
} nxpd_file_source;

typedef struct {
    const void *data;
    size_t size;
    void *base;
} nxpd_file_mapping;

#define NXPD_READ_WINDOW (1024u * 1024u)
#define NXPD_MAX_MAPPING (16u * 1024u * 1024u)

static inline int nxpd_file_init(nxpd_file_source *source, uint64_t handle) {
    uint64_t length = 0;
    if (!source) { errno = EINVAL; return 0; }
    memset(source, 0, sizeof *source);
    if (!handle || nxpd_size(handle, &length) != 0) { errno = EACCES; return 0; }
    source->handle = handle;
    source->length = length;
    return 1;
}

/* Read the exact requested range, in bounded windows. On failure no partial
 * success is returned. Any bytes already copied by this call are erased. */
static inline int nxpd_file_read(const nxpd_file_source *source, uint64_t offset,
                                 void *buffer, size_t count) {
    if (!source || !source->handle || offset > source->length ||
        count > source->length - offset || (count && !buffer)) {
        errno = EINVAL; return 0;
    }
    uint64_t current = 0;
    if (nxpd_size(source->handle, &current) || current != source->length) {
        errno = EACCES; return 0;
    }
    size_t got = 0;
    while (got < count) {
        size_t window = count - got;
        if (window > NXPD_READ_WINDOW) window = NXPD_READ_WINDOW;
        int32_t result = nxpd_read(source->handle, offset + got,
                                  (unsigned char *)buffer + got, (int32_t)window);
        if (result != (int32_t)window) {
            /* nxpd_read guarantees no bytes copied on error. */
            if (got) memset(buffer, 0, got);
            errno = result == -2 ? EACCES : EIO;
            return 0;
        }
        got += window;
    }
    return 1;
}

/* Materialize only a bounded, requested range in anonymous RAM for consumers
 * needing a contiguous read-only view. Never mmap ciphertext as plaintext.
 * Caller must dispose the view promptly and discard all views on revocation.
 * Existing mapped plaintext cannot be retroactively recalled. */
static inline int nxpd_file_map(const nxpd_file_source *source, uint64_t offset,
                                size_t count, nxpd_file_mapping *mapping) {
    if (!mapping) { errno = EINVAL; return 0; }
    memset(mapping, 0, sizeof *mapping);
    if (!source || !count || offset > source->length ||
        count > source->length - offset || count > NXPD_MAX_MAPPING) {
        errno = EINVAL; return 0;
    }
    void *base = mmap(NULL, count, PROT_READ | PROT_WRITE,
                      MAP_PRIVATE | MAP_ANON, -1, 0);
    if (base == MAP_FAILED) return 0;
    if (!nxpd_file_read(source, offset, base, count) || mprotect(base, count, PROT_READ)) {
        int saved = errno;
        munmap(base, count);
        errno = saved;
        return 0;
    }
    mapping->base = base;
    mapping->data = base;
    mapping->size = count;
    return 1;
}

static inline void nxpd_file_unmap(nxpd_file_mapping *mapping) {
    if (!mapping) return;
    if (mapping->base) munmap(mapping->base, mapping->size);
    memset(mapping, 0, sizeof *mapping);
}
#endif
