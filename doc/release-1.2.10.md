# API 1.2.10

This coordinated maintenance release requires oldaplib 1.2.9 and keeps the API
package, runtime and OpenAPI versions aligned. Endpoint behavior is unchanged.
The native service environment remains untouched; release verification uses an
isolated environment and disposable Jena/Redis containers.

Third-party dependency pins are retained from the accepted 1.2.9 API release.
The local `.venv` symlink is now explicitly ignored so a native service environment
cannot accidentally enter a source commit or image bundle.

Docker images are built for AMD64 and ARM64 using the frozen, wheel-only Jena
workflow. Registry publication and deployment are separate operations; neither
is part of this preparation. Exact package/image checks and local image IDs are
recorded in `release-1.2.10-results.json`.
