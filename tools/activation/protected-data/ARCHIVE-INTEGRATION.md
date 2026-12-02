# Authorized archive runtime integration

The open-source generic archive index/identity and read-only range mapper can
now read an authenticated protected file instead of the ciphertext bytes.
No game asset or application executable is created by this integration check.

The caller compiles the protected data Swift classes and C archive adapter into
its own application. Apply `integrate_archive_headers.py` to a separate source
checkout of the supported archive reader, then compile the adapted readers.
The script validates the exact expected call sites before writing.
If linking the Swift package instead of compiling its native C file directly,
use the script's `--headers-only` option to avoid duplicate implementations. Do not apply
it twice or to an unknown upstream revision.

## Existing activation and file selection

After an application already confirms the installation's entitlement, open the
packaging tool's `manifest.json` from the authorized data folder with
`ProtectedArchiveCollection`. Pass the installation token already held by the
application, the trusted HTTPS activation endpoint and the application ID.
No second activation code is required. The collection validates names, package
IDs, sizes and paths. It authorizes **all** entries before returning virtual
archive paths. Keep the collection alive for the entire native mount lifetime.

Use `logicalPath(forOriginalName:)` for the virtual path passed to the adapted
archive reader. These paths do not correspond to plaintext files on disk.
Do not use raw open, fstat, pread, mmap, or ordinary file existence checks on
the virtual paths. The adapter uses explicit nxpa_* functions for them. Any
additional application-native archive readers must also use this API, including
direct data reads that bypass the shared index parser. The adapter does not
patch an application's own startup/file-selection logic or other direct read
call sites automatically. Design a protected release to refuse plaintext
fallback. Do not enable protected archive mode for an app that still needs
unregistered ordinary archives.

On access loss, stop consumers, release mapped ranges, and clear caches; the
handles are invalidated immediately. After native descriptors are closed,
close the collection. The application must pause playback or processing and
show an authorization error rather than continue with unrelated plaintext
data. Renewable access cannot recall bytes already copied by a modified client.

The integration preflight exercises the actual shared archive parser and
mapping helper on a tiny original archive, through CryptoKit, using a local
test authorization service. It also checks manifest selection and denial,
and builds a generic device library and generated Objective-C header.
Production deployment and device validation of an individual app remain separate.
