#ifndef PROTECTED_ARCHIVE_IO_H
#define PROTECTED_ARCHIVE_IO_H
/* Explicit read-only adapter for authorized archive consumers.
 * The caller supplies an already authenticated handle; this module never
 * receives a content key or installs global OS hooks. */
#include <stddef.h>
#include <stdint.h>
#include <sys/stat.h>
#include <sys/types.h>
#ifdef __cplusplus
extern "C" {
#endif
int nxpa_register(const char *logical, const char *ciphertext, uint64_t handle);
int nxpa_require_protected(void);
int nxpa_clear(void); /* Only when all archives are closed. Protection stays enabled. */
int nxpa_is_registered(const char *logical);
int nxpa_stat(const char *path, struct stat *st);
int nxpa_open(const char *path);
int nxpa_fstat(int fd, struct stat *st);
ssize_t nxpa_pread(int fd, void *buf, size_t count, off_t offset);
void *nxpa_map(int fd, size_t count, off_t offset);
int nxpa_close(int fd);
#ifdef __cplusplus
}
#endif
#endif
