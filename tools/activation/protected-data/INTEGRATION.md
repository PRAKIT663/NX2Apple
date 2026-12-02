# ProtectedDataKit native integration

Generic read-only storage for applications whose data the developer is authorized to protect.
The kit does not contain game code, game data, production secrets or a commercial-game build.

## Application lifecycle

1. Keep the application's existing installation token. Do not request a second activation code.
2. Create a `ProtectedDataAccess` for each selected encrypted file with the trusted HTTPS activation
   endpoint, app ID and authorized installation token. Keep the access object alive.
3. Authorize with a completion and access-loss callback. The returned handle is zero on failure.
   On success, pass the opaque handle into `nxpd_file_init`.
4. Replace direct reads of the ciphertext with `nxpd_file_read`. It performs bounded
   reads, never writes a cleartext file, and reports failure rather than partial success.
   Use `nxpd_file_map` only when a contiguous read-only view is necessary. A view is bounded to 16 MiB.
   Release it with `nxpd_file_unmap`. Do not retain a decrypted view during access loss.
5. The access object renews the server lease automatically before expiry. Renewal of the
   same package preserves its native handle. Network failure or denial closes access.
   On the loss callback, stop the consumer, release its mappings and clear its caches.
   No fallback to an unprotected file is provided by this kit.
6. Call `close` on teardown. Reauthorize explicitly after a revoked or expired session.

The compile-only Objective-C consumer demonstrates the generated header. Applications with
Swift source builds can compile the four Swift files directly, rather than link a static library.
An arm64 device static library and headers are provided by the Xcode preflight artifact. Configure
the application's Swift runtime linkage and deployment target in Xcode. No simulator binary is
provided. Validate memory, performance, multi-file lifecycle, background/resume and end-to-end
authorization on physical devices before distribution.

The server has final authority over future lease requests but cannot recall an already delivered
key or any previously decrypted data. Expiring leases and callbacks are not a guarantee against
a modified client. The package builder must use unique keys for each release package and the
server must keep them in protected secret storage.

The integration kit does not automatically change an existing application's file loader.
The application must explicitly use it instead of direct ciphertext reads.
