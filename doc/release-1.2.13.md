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

This release was verified on Home first, then promoted to Production after
user acceptance. Both now run API/library 1.2.13 and FasnachtsPage 0.1.63.
The Home deployment replaced only API and identity; Production also restored
the accepted frontend after its earlier rollback. No Jena,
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
The Home stage did not contact or modify Production. No local native service
restart, data/model migration, import, tools/harvester update or schedule change
occurred in either stage.

## Production acceptance

Production now uses the identical Home-accepted API index and frontend 0.1.63
index `sha256:59f8d5ac1f4dadea31b1f6a98d023ba52626286cc0fec36a52c9de4b265a4338`.
The guarded rollout replaced only API, identity and frontend. Health, original
five sibling container IDs/images, unchanged timer properties and a final
no-change plan are verified. Jena 1.2.9 and Redis were not restarted; KIMnet
remains scheduled Sunday 05:45 Europe/Zurich. Home was unchanged.

Anonymous browser checks pass for pagination, detail/back restoration and
320/390/1440px navigation. The KIMnet filter displays 971 objects and 1,144 media;
its first, second and last pages work, with 11 objects on page 21. All 21 API
pages were read sequentially with the original 971-IRI candidate set, source
filter and structured date projection: exactly 971 distinct returned IRIs match
that set, and the independent count is 971. No JavaScript/content API errors
occurred. The filter completed in 1,711.6 ms after selecting it in the already
loaded archive; API page median was 489.9 ms (maximum 613.0 ms).

Three fresh browser contexts before/after measured initial results at
8,314.7→514.6 ms and supplemental completion at 8,315.4→1,583.9 ms. Overall
counts remain 1,394 objects, 15 events and 1,810 media. Images were blocked
equally to isolate archive/API work; these timings exclude image delivery.
No data, models, imports or schedules were changed. Evidence and rollback:
`../../oldap-setup/docs/production-candidate-fix-20261208.md`.
