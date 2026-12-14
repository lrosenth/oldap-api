# oldap-api 1.2.15

Release `v1.2.15` uses oldaplib 1.2.14. It adds permission-aware archive placement and scoped media link searches, guarded staging cleanup receipts and corrected browser session handling. Anonymous login leaves the named cookie untouched. A transient refresh failure no longer signals session expiry. See the [OpenAPI contract](../API-def/oldap-api.yaml).

The AMD64 and ARM64 images passed 78 isolated tests each, installed dependency checks and disposable Jena 1.2.9 transaction, identity, isolation and restart checks. The accepted registry index is `lrosenth/oldap-api@sha256:76cfd828e38baa2489faa208412f8f8d2f5815175b6539ffd5eaf71e06422752`. Deployment is tracked in oldap-setup.
