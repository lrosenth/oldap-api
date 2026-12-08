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
`release-1.2.13-results.json` as they complete. Native Python environments are
not installed into or restarted for packaging. Latest tags remain unchanged.
