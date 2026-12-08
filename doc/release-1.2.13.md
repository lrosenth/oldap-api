# API 1.2.13

Consumes oldaplib 1.2.13 to fix slow candidate searches by resolving requested
classes and schema descendants before checking instantiated types. The HTTP
contract, authorization, source filters, counts and paging remain unchanged.
The initial ACL hypothesis from the 1.2.12 Production rollback was disproved by
controlled local comparisons; no ACL lookup changes were retained.

Local library acceptance uses 1,200 synthetic KIMnet UUID records with Dating,
source filters and 24,000 metadata reifiers. Matched median page/count timings
improved from 10,255.8/10,231.6 ms to 125.8/98.8 ms. Current permissions, grant and
role revocation, graph/class/source boundaries and structured API date expansion
passed. These are isolated fixture measurements, not Home browser timings.
See `../../oldaplib/docs/search_resource_candidates.md` and its scale receipts.

This release targets Home first. Production remains API/library 1.2.11 and
FasnachtsPage 0.1.62 following the previous rollback. Home keeps FasnachtsPage
0.1.63; only its API and identity consumers receive the new API image. No Jena,
Redis, tools/harvester, database/model, import or schedule change is included.
Third-party constraints are retained from the accepted API 1.2.12 images.

Frozen AMD64/ARM64 wheels/images, offline tests, packaged disposable Jena
acceptance, registry publication and Home checks are recorded in
`release-1.2.13-results.json` with the completed rollout. Native Python environments are
not installed into or restarted for packaging. Latest tags remain unchanged.

API source `3bcb115` and tag `v1.2.13` are pushed. The accepted multiarch index
`sha256:0e0cf1db15a8dea2f440b48f64989133c39daa9c03dafbf8a710ec24bc8f5271`
is published and active on Home. Each exact architecture passed 88 offline
tests, matching helper SHA and third-party dependency parity; packaged Jena
transaction, identity, network-isolation and coordinated-restart checks passed.
Latest registry tags were unchanged.

Home health and final no-change plan pass. Only API and identity container IDs
changed; six siblings, including frontend/Jena/Redis, and all timer state stayed
unchanged. Browser checks cover 48-row pages, first/last/previous navigation,
detail/back restoration and 320/390px layouts. Counts remain 427 objects,
15 events and 673 media; KIMnet remains five objects and seven media.

A normal anonymous browser request with 1,200 candidate identifiers (five existing
KIMnet objects plus 1,195 nonexistent identifiers) returned the correct five rows
and count, with median 303.1 ms over three page calls. No records were inserted.
This complements, rather than replaces, the isolated 1,200-readable-object test.
Three fresh browser contexts with images blocked equally measured first results
at 461.8→486.0 ms and completed supplements at 1,517.3→794.7 ms. These exclude
image delivery and do not predict Production timings. The standalone Node
request client initially lacked the local CA; the final API check used normal
browser TLS trust without disabling certificate validation.

Deployment and rollback evidence: `../../oldap-setup/docs/home-candidate-fix-20261208.md`.
Production was not contacted or modified. No native service restart, data/model
migration, import, tools/harvester update or schedule change occurred.
