# Reusable authorized-data release

This workflow encrypts files that the application owner is authorized to protect. It
does not build a game, recreate game assets, or alter an existing IPA. Integrate the
native data reader into an application before publishing encrypted data.

## One-time setup

Create a unique cryptographically random 32-byte root per application, store as
64 lowercase hexadecimal characters. Use the SAME JSON mapping in the GitHub
Actions secret and the server Worker secret named `PROTECTED_DATA_ROOTS`.
Keep any existing application roots in the mapping when adding a new one.

Use this shape (the placeholder is not a valid key):

```json
{"your-own-app":"<64-lowercase-hex-characters>"}
```

Do not paste secret values into chat, code, commit messages, logs, the IPA, or
download artifacts. Keep a secure backup. Loss or rotation of a root can make
packages previously encrypted under it unreadable. Existing explicit package
keys in `PROTECTED_DATA_KEYS` remain supported. Do not remove `ADMIN_TOKEN`
or the existing D1 binding.

The new Worker code is backward-compatible with existing activation endpoints.
Deploy it only after preview testing with the authorized application's settings.
The `/data-key` route first checks the active installation for the requested
app, then derives a package key from that app's secret root and public random
package ID. Each authorized installation can access all packages of its app.
App-level authorization is not a separate per-release entitlement system.

## Create a package

Run workflow **Protect Authorized App Data** on this branch, with the app ID,
the run ID containing authorized input files, and their exact artifact name.
The workflow tests with original fixtures before processing the input. It
does not recursively extract archives inside an input artifact. Provide the
actual regular files and folders that your own application expects to read.
Allow room for both the downloaded input and encrypted output on the runner.
The packer fails safely before publishing if storage is insufficient.

The output artifact **Authorized-Protected-Data** contains only a public
manifest and authenticated encrypted files, with relative paths preserved.
No master root, package key, source-data copy or plaintext is published.

Clients still require a new IPA whose authorized file loader uses the native
reader. Existing unencrypted files already distributed cannot be recalled.
The same activation token can request package keys once that integration
and the server are deployed. Revocation blocks new key requests; it does not
erase a key or plaintext already copied by an altered client.
