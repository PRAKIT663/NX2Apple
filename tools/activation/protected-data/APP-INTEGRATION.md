# Connect an authorized iOS app to protected archives

This Swift package is a reusable storage library, not a game or an IPA.
It contains no content, production keys, installation tokens or game assets.

In the Xcode project for your own application, add the local Swift package
directory and link the ProtectedDataKit product. Import ProtectedDataKit in
Swift. The protected archive consumer must also use the explicit functions
in ProtectedArchiveIO instead of raw file access to the virtual paths.
For a supported generic archive reader see ARCHIVE-INTEGRATION.md. When
linking the Swift package, run its adapter script with `--headers-only`
on a separate supported source checkout. Do not also compile another copy
of protected_archive_io.c, as both the collection and reader must use the
same native registry.

Own a ProtectedArchiveLaunchGate as a long-lived application property. After
your existing activation succeeds, configure the collection using the
trusted HTTPS endpoint, app's registered ID, existing installation token
and the encrypted release manifest. Use the gate to launch and stop your
native consumer:

```swift
let collection = try ProtectedArchiveCollection(
    manifestURL: manifestURL, endpoint: trustedEndpoint,
    appID: registeredAppID, installationToken: existingInstallationToken)
let gate = ProtectedArchiveLaunchGate(collection: collection)
// Retain gate for the lifetime of this consumer.
gate.start(requiredNames: requiredArchiveNames,
    startConsumer: { authorizedPaths in
        // Start your adapted reader with these virtual paths, not raw files.
        return consumer.start(paths: authorizedPaths)
    },
    stopConsumer: {
        // Stop/join readers, unmap views and discard all plaintext caches.
        consumer.stopAndReleaseResources()
    },
    onAccessLost: { showAccessDenied() },
    completion: { allowed in
        if !allowed { showAccessDenied() }
    })
```

Call gate.stop() when leaving the consumer or before replacing the gate.
Never start it again automatically after denial or use unprotected fallback
files. One protected collection is permitted in a process; use a dedicated
protected application, not a shared multi-title runtime without isolation.
The gate cannot revoke data already copied by a modified client. The native
consumer must honor read failures, release mappings and clear caches promptly.
Device testing and integration with the actual application's source remain
required before releasing a protected app.
