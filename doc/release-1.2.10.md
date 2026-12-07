# API 1.2.10

This coordinated maintenance release requires oldaplib 1.2.9 and keeps the API
package, runtime and OpenAPI versions aligned. Endpoint behavior is unchanged.
The native service environment remains untouched; release verification uses an
isolated environment and disposable Jena/Redis containers.

Third-party dependency pins are retained from the accepted 1.2.9 API release.
The local `.venv` symlink is now explicitly ignored so a native service environment
cannot accidentally enter a source commit or image bundle.

Docker images are built for AMD64 and ARM64 using the frozen, wheel-only Jena
workflow. Main and the source tag are pushed; the accepted images and multiarch
version index are published. Latest and previous-release tags are unchanged.
Exact checks and registry digests are recorded in `release-1.2.10-results.json`;
`release-1.2.10-images.json` selects immutable API/tools images. API 1.2.10 is now
active on Home and production with library 1.2.9 and separately deployed complete
Java service 1.2.9. API HTTP 200, ready Jena health, recovery and final no-op
deployment plans pass; the receipt retains per-target evidence and rollback paths.

## Verification

The built wheel and each exact image pass 20 isolated HTTP permission,
authentication and model-snapshot tests with networking blocked. OpenAPI, lock
validation, package imports and dependency checks pass. Both images pass packaged
transaction/identity/network-isolation and coordinated-restart acceptance against
a fresh disposable Jena 1.2.9/Redis fixture. ARM64 runs natively; AMD64 is emulated.

The first AMD64 fixture returned HTTP 503 on its first read after restart while
other builds were active. The harness cleaned up its containers. A fresh fixture
with identical code, images and tests passed completely on both architectures
without concurrent build load; no mutation was retried. A cold identity-callback
timeout under emulation is plausible, but the response body was not captured,
so this is not an established cause. Both attempt logs are retained in the bundle.
