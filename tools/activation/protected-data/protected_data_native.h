#ifndef PROTECTED_DATA_NATIVE_H
#define PROTECTED_DATA_NATIVE_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Handles are minted by an authorized Swift session; zero is invalid.
 * Reads return bytes, -1 on invalid handle/range/authentication error,
 * -2 on a session that has expired. No partial success on failure.
 * Callers must provide a valid writable buffer for the requested length.
 * Closing releases the registry reference; in-flight reads may complete. */
int32_t nxpd_size(uint64_t handle, uint64_t *size);
int32_t nxpd_read(uint64_t handle, uint64_t offset, void *out, int32_t count);
void nxpd_close(uint64_t handle);
#ifdef __cplusplus
}
#endif
#endif
