# OLDAP API Codex Context

- API 1.2.8 requires oldaplib 1.2.7 or newer for reviewed returns of catalogue media to private staging. See [archive update and return contracts](doc/archive_update_boundary.md). Jena 1.2.6 supplies actor-bound transaction status for [staging folder inventory](doc/staging_folder_inventory.md).

- API patch 1.2.5 (2026-11-25): dependency refresh adopts published oldaplib 1.2.5 / Redis client 8.2.0 and aligns OpenAPI metadata with existing serializers. Python 3.13/3.14 offline acceptance passes; see doc/dependency-update-2026-11-25.md. Local AMD64/ARM64 images built and isolated packaged Jena acceptance passed; image IDs in doc/release-1.2.5-results.json. Git source/tag and tested multiarch v1.2.5 are published; latest is unchanged. Deployment is explicitly deferred until tools/harvester updates are ready.

- Coordinated superproperty release published (2026-11-19): library 1.2.2 and tools 1.2.2 on PyPI; API 1.2.3/tools 1.2.2 AMD64+ARM64 images verified. Python subPropertyOf reads are sets; matching consumers required. 125 installed regressions per architecture and packaged Jena acceptance pass. No deployment or latest changes. Evidence: doc/release-1.2.3.md and receipt.

- Coordinated superproperty release preparation (2026-11-19): library 1.2.2, API 1.2.3 and tools 1.2.2. Python parent reads are now sets; deploy matching consumers. See doc/release-1.2.3.md. Publication authorized, no deployment.

- Multiple predicate superproperties are retained throughout model/reifier reads and writes. The HTTP contract accepts string or string[] and preserves singleton response strings; replacement arrays retain every parent. Requires the matching library/frontend changes; see doc/reification-model.md.

- Reifier field CRUD now documents and accepts shared `subPropertyOf` through the existing property parser/serializer and matching library persistence. Full replacement clears omitted parents on existing fields; new uses adopt existing parents. See doc/reification-model.md. Local changes, not deployed.

- Production promotion (2026-11-16): Production API 1.2.2 active with library 1.2.1, promoted alongside frontend 0.1.52. Read-only placement/history acceptance passed; database/services retained. See doc/release-1.2.2-production.md.

- API 1.2.2 released/home-active (2026-11-15): Jena placement summaries use RDF 1.2 ACLs, schema inheritance and set-based placement joins. Git/final multiarch Docker publication complete; home API/identity use digest aff1d3dd2a13 with library 1.2.1. A 255-medium status query takes ~0.15s on home; public/authenticated counts and 108 installed regressions per architecture pass. Production remains unchanged. Release evidence/rollback: doc/release-1.2.2.md.

- Release 1.2.0 live on home (2026-11-14): Reification is merged/tagged/pushed; oldaplib is on PyPI and API/tools AMD64+ARM64 images are published. Home API/library and tools selection use 1.2.0; nine additive ontology triples verified. Only API/identity restarted; Jena 1.1.0 and production unchanged. Use setup releases/home-1.2.0.json for subsequent home updates. Evidence/rollback: doc/release-1.2.0.md and receipt.

- Release 1.2.0 preparation (2026-11-14): Reviewed reification stages 1–4 are merged into main. Coordinated package/image publication and home.org deployment are authorized and in progress; consumers require library >=1.2.0. Production is unchanged.

- Final reification source review (2026-11-14): Two complete passes cover stages 1–4 across library/API/tools; concrete findings corrected and regression/package/performance evidence recorded in ../oldaplib/docs/reification-final-check.md. Complete owner model snapshots now cache reifier definitions without extra RDF probes; explicit policy validation remains fresh, and shape writes invalidate at outer transaction completion. Specialized annotated hierarchy restores remain unsupported. Local source only; coordinated release versions and installed/live acceptance are separate.

- Reification stage 4 (2026-11-14): Explicit annotationFilter AND groups bind the same reifier and field value; includeAnnotations hydrates complete page groups only when requested. Class/model and parent/target ACL checks apply. Existing search/read queries remain identical; paired native timing resolves no slowdown. See doc/reification-search.md. All four stages accepted locally; publication/deployment remains separate.

- Reification stage 3 (2026-11-14): Managed assertion annotation CRUD, parent ACLs, fresh validation, transactional cleanup and history/restore are implemented locally. Explicit annotation reads preserve ordinary read/search queries and payloads; paired native measurements resolve no slowdown. See ../oldaplib/docs/reification-stage3.md. Annotated transformations and instance-data YAML v1 remain explicitly unsupported. Stage 4 search is also accepted locally; no release/deployment.

- Reification stage 2 (2026-11-14): Stage 2 YAML round trips are accepted against the actual Flask model routes and isolated native Jena. See ../oldap-tools/docs/reification-stage2.md. Instance lifecycle is now implemented in stage 3 (see above). Local `codex/reification-properties`; no release/deployment.

- Reification stage 1B (2026-11-14): Model API exposes named reifier shape CRUD and property-use attachments with explicit false/clear semantics; legacy annotationProperties remains unchanged. OpenAPI documents the contract. See doc/reification-model.md. Local branch `codex/reification-properties`; 83 focused library/API tests and seven native Jena checks pass. No publication/deployment. Stage 2 YAML is now accepted locally; stage 3 is also accepted; stage 4 search is also accepted locally.

- Published 1.1.0 (2026-11-11): oldaplib is on PyPI; API/tools multiarch images and harvester 0.1.15 standard/OCR images are available. Git release tags are pushed and acceptance passes. No deployment. The next history-aware transfer deployment needs Jena service 1.1.0. See doc/release-1.1.0.md and its immutable receipt.

- Release 1.1.0 (2026-11-11): Release the property-history read/restore endpoints with oldaplib 1.1.0. New history-aware project transfer additionally requires Jena service 1.1.0; no deployment.

- Production property-history deployment (2026-11-11): Property history is now active on production as well as home: exact home-tested library/API 1.0.1+jena.rc1.f4621e4dee0b (API digest 9064a52835c3). Added 21 history-vocabulary triples to production oldap:onto under batch/recovery locks with before-graph and additive rollback. Only API/identity restarted; public health and Fasnacht HTTP checks pass. Setup releases/current.json now retains this API image; no frontend changes. Recovery/evidence: ../oldap-setup/docs/property-history-production-20261111.md. Older pending-production entries below are historical.

- Home property-history deployment (2026-11-11): Property history is active on home.org: library/API 1.0.1+jena.rc1.f4621e4dee0b, immutable API digest 9064a52835c3. Added the 21 history-vocabulary triples to oldap:onto with a saved before-graph and additive rollback; no SHACL changes. Only API/identity restarted; production unchanged. Home requires the explicit setup release selection releases/home-property-history-20261111.json; stable current.json still selects the prior API. See ../oldap-setup/docs/property-history-home-20261111.md.

- Property history (2026-11-11): Expose property history through two simple endpoints and reuse the complete ordinary update pipeline. Added GET /data/history/{project}/{instanceIri} and POST .../restore, strict request parsing and paging; shared manual/history mutation helper retains archive/Staging restrictions. Documentation: doc/property-history.md. 84 focused tests and 12 isolated native Jena checks pass. Local source only; coordinated release remains pending.

- Native Fuseki console (2026-11-10): official UI at http://127.0.0.1:3030, authenticated native Caddy proxy to same-JVM loopback administration. Optional LaunchAgent participates in services-start/stop/status; API restart stays API-only. Installer, private rollback and accepted local checks are documented in doc/jena-local-development.md. Home/production unchanged.

- Native local Jena (2026-11-10): services-start/stop/status and restart now select Jena from .env.local. Loopback Jena, independent identity, API and authenticated Redis run through LaunchAgents from OLDAP; library is editable from sibling oldaplib. Separate verified home snapshot 20261108-operations-acceptance; original GraphDB retained/disabled. Real lifecycle and read/login acceptance pass. See doc/jena-local-development.md for private paths, snapshot age, commands and rollback.

- Consolidated image commands (2026-11-10): API docker-prepare, docker-image/docker-build, docker-accept and docker-push delegate to setup’s reviewed wheel-only Jena pipeline. Explicit absolute bundle path, separate component versions with library-range checking, no implicit publication/deployment. See ../oldap-setup/docs/image-build-workflow.md. Native local Jena service setup is now complete as recorded above.

- Production core 1.0.1 (2026-11-10): published API AMD64/ARM64 images and multiarch digest 7fed616c31b8; API and identity now run API/library 1.0.1. Only those two containers changed; database and other services retained. Functional checks and 231 browser API responses pass with equal visible content; three-repeat filter medians improve 18–24%, detail largely unchanged. Rollback and evidence: API doc/performance-production-1.0.1.md and setup docs/api-performance-1.0.1-production.md. Earlier build-only/not-deployed notes are historical.

- API images (2026-11-10): local v1.0.1-amd64/arm64 builds pass 61 tests each plus package/user/dependency checks. Not pushed or deployed; see doc/performance-release-1.0.1.md for exact inputs, image IDs and distribution policy.

- Publication workflow (2026-11-10): mainline 1.0.1 is pushed. oldaplib 1.0.1 is published on PyPI. The API is distributed operationally as a Docker image; its wheel is a build input, and future API releases do not need PyPI publication. API 1.0.1 was already uploaded before the owner clarified this distinction. API lock resolves published library 1.0.1 with unchanged third-party pins. Container build is separate from deployment.

- Performance mainline integration (2026-11-10): `experiment/dating-read-performance` is fast-forwarded into local `main` in `OLDAP/`. Package/runtime/bump metadata now use 1.0.1; API requires oldaplib >=1.0.1,<2.0.0 and locks the retained local wheel. All 61 focused tests pass against these mainline sources. No push, release tag, publication or deployment in this step; production core remains 1.0.0, home retains the accepted performance candidate. Publish the exact retained library wheel (or regenerate/verify its lock hash) before API installation from an index. Older entries below describe historical checkpoints.

- Home performance candidate active (2026-11-09): API/identity and operator Tools select 40e6a2f777e3; both architectures accepted with exact third-party dependency parity. API date reads improve ~35% public / ~62% admin; all compared contents match. Subsequent home frontend alignment reduced browser overview to ~1.63 s and detail to ~0.78 s; see ../oldap-setup/docs/home-frontend-alignment-20261109.md. Production remains 1.0.0; source experiment branches are unmerged/unpushed. See ../oldap-setup/docs/archive-performance-home-20261109.md for digests, limits and rollback.

- Metadata optimization (2026-11-09): search-scoped vocabulary discovery reduces dating-read calls 15 -> 10; direct extracted-role joins remove multi-role cross-products while preserving ACLs. 103 focused tests and native equality/count/paging checks pass. Warm serial case medians improve ~10% public / ~61% audit in aggregate; not browser/production timings. No persistent model/permission/result cache; API/library release together, not deployed. See doc/archive-metadata-optimization.md.

- Dating read integration (2026-11-09): search now uses a private focused reader; general summaries/public signatures stay unchanged. Stored Gregorian endpoints are decoded with their original calendar and precision, fixing Julian round trips without data migration. Local native equivalence and ~25–29% search improvement confirmed. API/library must be released together; not deployed. See doc/dating-read-integration.md. This supersedes the inactive-experiment status below.

- Dating read experiment (2026-11-09): local `experiment/dating-read-performance` retains storage/public APIs and keeps runtime callers unchanged. Focused query gives ~27–30% lower local search latency with equivalent responses; private integration remains next. Existing Julian decoder defects have strict expected-failure coverage. See doc/dating-read-experiment.md for scope, results and adoption gates.

- Archive latency attribution (2026-11-09): current overview ~1.00 s local / ~4.07 s production. Serial local search work is ~68% Jena dispatch and ~25% Python; date hydration and repeated common SELECT plans are next targets. No runtime optimization/deployment; fixture/topology differences prevent direct production percentage claims. See doc/archive-page-breakdown-20261109.md.

- Final release live (2026-11-09): oldap-api 1.0.0 is released; core PyPI wheels and immutable Docker tags are verified. Production API/library 1.0.0 and app 0.2.8 are active. Tools is an operator image; Jena retains its byte-identical existing JAR and namespace. Exact evidence/rollback: ../oldap-setup/docs/oldap-1.0.0-release.md. This supersedes earlier pending-release entries. Home is unchanged; accepted Zod 3 risk and intermittent browser timeout observation remain documented.

- Final release preparation (2026-11-09): package 1.0.0; core metadata/locks move from RC to final while public API contracts remain unchanged. Final artifact acceptance/publication/deployment is coordinated by oldap-setup. Zod 3 remains an explicitly accepted temporary risk for oldap-app.

- Jena mainline integration (2026-11-09): the accepted migration is integrated into `main` with its complete ancestry. Core runtime/package versions remain the tested RC versions; this Git integration does not publish final 1.0.0 packages or change deployed images. Prior primary ref is retained by `pre-jena-merge-20261109`; this tag records Git history, not the deployed GraphDB baseline. Migration branches and old GraphDB checkouts are retained. Coordinated evidence: ../oldap-setup/docs/jena-mainline-merge-20261109.md. Older pending-merge notes below are historical.

- TDB growth maintenance (2026-11-07): Idle worker polling now checks eligibility with an ordinary read and repeats selection under the original transaction only when work may exist. Five empty-poll paths avoid durable Jena reservations/receipts; GraphDB benefits too. Public signatures and leases remain unchanged. See doc/idle-worker-polling.md. Locally tested; updated image/home deployment pending.

- Coordinated 1.0 candidate (2026-11-03): core packages and OLDAP service wrapper now use 1.0.0rc1. API/tools depend on >=1.0.0rc1,<2.0.0 instead of a sibling path/0.x constraint. Poetry-generated portable locks use the exact candidate library wheel hash; library lock is now tracked. Existing development venvs were not reinstalled. Clean installed-wheel tests and rebuilt Java service pass. See ../oldap-setup/docs/jena-1.0rc1-preparation.md and results JSON. No publication, tag, merge or deployment; older dated version statements below describe historical checkpoints.

- HTTP transport acceptance (2026-11-03): the full normal-speed probe now passes all 162 checks after sibling oldaplib reuses HTTP connections. The reproduced 503 was local TCP address exhaustion (errno 49); stale adoption again returns 409. See doc/jena-merge-readiness.md and source-fingerprinted evidence. Remaining gates are 1.0 packaging/consumer and home acceptance; no deployment.

- Merge preparation (2026-11-03): Jena API source/tests/probes/evidence checkpointed locally with library 827bc56. Existing routes/arguments preserved; additive inversePath metadata documented, malformed private identity credentials now return 401. Focused offline and extracted-wheel checks pass; see doc/jena-merge-readiness.md and isolated API evidence. The checkpoint initially failed full acceptance; the later HTTP pooling correction above resolves that gate. Independent verifier isolation alone was insufficient. Version remains 0.2.37; sibling file dependency must be replaced before the 1.0 release. No push, merge or deployment.

- Home RC4 (2026-11-03): API uses library BEGIN-only admission retry (five attempts, 750 ms total backoff, fresh journaled IDs); uncertain admission and UPDATE/COMMIT never replay. Installed-image contention checks pass on both architectures and isolated native home, including replacement. Public checks and existing import states preserved; see sibling setup docs/jena-begin-retry-rc4-home-results.json. Worker leases and public signatures unchanged.

- Import diagnostics (2026-11-03): mapped HTTP 503 failures log bounded exception/cause types and stack locations with the response request ID. No exception messages, source lines, request contents or tokens are logged. Public error contracts and worker lease/retry behavior stay unchanged; see doc/jena-service-connections.md.

- Jena worker authentication (2026-11-03): API-owned export/import/mobile service connections explicitly issue internal access tokens with Jena; GraphDB retains tokenless behavior. Tokens stay inside API, worker JWT contracts and public signatures stay unchanged. See doc/jena-service-connections.md. Home RC2 is deployed; the previously queued 13-file export reached READY and its ZIP integrity/hash pass. Browser download and other worker workflows remain user acceptance; see the setup log.

- Jena image release (2026-11-02): API `jena-0.2.37-rc1-c1cb0919375a` and tools `jena-0.3.22-rc1-c1cb0919375a` published for AMD64/ARM64 with exact source-matched library wheel; stable/latest untouched. Legacy migration-checkout publication targets are disabled. Deployment requires reviewed digests. Installed-image transport passes locally and published API passes on native home.org; full app/source migration and activation remain open. See ../oldap-setup/docs/jena-images-results.json and the setup README. Source snapshots capture uncommitted changes; no Git/PyPI publication.

- Container deployment foundation (2026-11-02): sibling oldap-setup now has a migration/jena checkout, opt-in shared API/Jena network namespace and candidate-only Ansible preparation. Real identity/transaction/isolation/recreation checks pass locally and on api.home.org with synthetic data. Source stack unchanged. See ../oldap-setup/README.md and docs/jena-network-results.json there. Full API release/initialization, source identities/data and coordinated activation/update remain next.

- Offline recovery and first remote target (2026-11-02): user selects `home.org` for initial testing before production. No remote operation performed. Built service now includes an offline five-component backup/verify/restore operator; local real-service/Redis restore checks preserve admin login/grants, receipts, text and representative media/config bytes. Restore creates a new generation handoff but does not activate/fence workers automatically. Actual deployment inventory, coordinator reconciliation and host acceptance remain open. See [recovery workflow](../oldaplib/docs/migration/graphdb-to-jena-cutover.md#offline-backuprestore-and-first-remote-target--2026-11-02).

- Persistent Jena service (2026-11-02): versioned offline build in oldaplib/services/jena reuses the shared engine/servlet, adds explicit private configuration/fixed loopback port and signal-driven lifecycle. Admission UUIDs persist separately from commit receipts, removing the 256-session budget and preventing reuse after abort/expiry/restart. Production entry ignores probe flags; protocol/public Python signatures remain unchanged. Packaged 300-commit/restart/fulltext acceptance and shared regressions pass; no supervisor installed or production switched. Next: complete backup/restore rehearsal. See [service and cutover instructions](../oldaplib/docs/migration/graphdb-to-jena-cutover.md#persistent-private-backend-service-implemented-2026-11-02).

- Production target decision (2026-11-02): user selects Jena/Fuseki following the GraphDB pricing discussion. Prioritize persistent service packaging, full backup/restore, real identity/data migration and release/target acceptance over further benchmark tuning. Source audit finds a 256-transaction process budget and test-only service lifecycle; present probe is not production-ready. Current ordered gates and acceptance criteria: [cutover readiness review](../oldaplib/docs/migration/graphdb-to-jena-cutover.md#production-target-and-readiness-review--2026-11-02). No runtime or production change in this review.

- Post-Python/payload backend comparison (2026-11-02): two runs, 624 successful requests and six-case parity. Confirming GraphDB/Jena medians 57/73, 117/139, 203/250 ms at 1/4/8 readers; Jena now ~19–28% behind in mixed medians. Counts/dates retain larger gaps. GraphDB tail outliers in run 1 did not recur. See doc/graphdb-jena-python-comparison.md; unequal deployment/local read evidence only.

- Summary payload optimization (2026-11-02): Jena materializes grant-pair blank nodes before property/type joins, reducing redundant JSON-LD graph data without changing the decoder or API. Two same-target runs show ~24–25% faster dated pages; 120 full responses and 209 native checks pass. GraphDB query unchanged apart from whitespace. See doc/jena-summary-payload.md.

- Model-read reuse (2026-11-02): synchronous factory/model construction reuses private superclass snapshots with independent copies, current connections and no cross-operation retention. Forced model reloads/transactions bypass the scope. Two same-target comparisons show ~10–13% faster dated pages; 120 complete responses match. See doc/jena-model-read-reuse.md.

- Count/date Python optimization (2026-11-02): finite datatype schema reuse; trusted RDF reads honor validate=False. Original query plans retained after count EXISTS regressed at 12000 records and date UNION regressed end-to-end. 60 equal API responses; count 82→60 ms, date page 367→278 ms, serial schema-reuse comparison. See doc/jena-validation-performance.md.

- Validation boundary (2026-11-02): validate new external/write inputs; treat database RDF values as already valid and use existing `validate=False`/`fromRdf` during reads. Preserve necessary Python decoding and independent authorization checks. Do not add a parallel trust API. Shared datatype schemas may be reused for remaining input validation, never value/permission results.

- Post-optimization backend comparison (2026-11-02): all 312 requests pass; GraphDB/Jena medians 57/118, 132/270, 199/488 ms at 1/4/8 readers. Jena faster than earlier 8 GiB run, GraphDB still ~2–2.5× faster in this workload; separate-run variance applies. See doc/graphdb-jena-precheck-comparison.md.

- Dating eligibility optimization (2026-11-02): live model ASK skips full factory/list preparation for non-Dating search fields. Same-target metadata/text medians 157→119 / 162→118 ms; 60 full responses agree. Inheritance/future/inverse fields and fresh permissions preserved. See doc/jena-dating-precheck.md. Actual date hydration remains next.

- Search profiling (2026-11-02): name-only pages unnecessarily build Dating/model/list machinery (~54–56 ms). First optimize model-driven eligibility without field hardcoding, then actual hydration/query costs. 42 stable diagnostic requests pass; no runtime optimization yet. See doc/jena-backend-profile.md.

- Heap experiment (2026-11-02): 8 GiB versus fresh 512 MiB yields only ~3–4% lower Jena medians on the six-case real-data workload; 624 timed requests pass. No substantial speedup demonstrated. Owned runner supports --java-heap-mb; default stays 512. See doc/jena-heap-comparison.md; profile API/query costs next.

- GraphDB/Jena real-data baseline (2026-11-02): six public search cases agree, 312 timed requests pass at 1/4/8 concurrency. GraphDB/Jena medians 61/164, 128/315, 205/579 ms. Unequal local deployments; no engine-only claim. Source unchanged; no runtime changes. See doc/graphdb-jena-performance.md. Profile this workload before further optimization.

- Concurrent-reader follow-up (2026-11-02): optimized 100-row queries pass 211 checks and 130 mixed reader-wave requests at 1/4/8 concurrency; medians 1.25/1.88/2.99 s. Explicit readable dates, fulltext tails and revocation verified. Test/docs only; production sizing/soak/writes and frontend grouping remain open. See doc/jena-search-load-optimized.md.

- Candidate-query optimization (2026-11-01): shared Jena property patterns resolve schema rules before instance joins, without changing inference/access semantics or adding a cache. Same-target 12000-resource ABBA checks preserve full responses; public metadata/date/text 100-row medians 3.31→0.53 / 5.59→1.27 / 3.34→0.77 s. Native 1000-child growth passes. See doc/jena-search-candidates.md; production memory/concurrency and frontend grouped paging remain open.

- 100-row paging (2026-11-01): existing API/lib default preserved. Counts skip sort joins; deep-page rehearsal exposed and fixed Jena Text's implicit 10000-index-hit cutoff using the full Lucene integer domain before ACL/paging. No reindex/signature change. 214 checks pass; date hydration benefits from small pages, candidate selection remains expensive. Frontend paging and production memory/load remain open. See doc/jena-search-pagination.md.

- Growth/concurrency rehearsal (2026-11-01): 12000 synthetic records; complete API paging over 6000 public/9000 audit results and 130 overlapping/sequential workload requests pass. Broad-query median rises 4.32→9.01→18.03 s at 1/4/8 concurrent requests. Frontend 5000-window replacement and broad-query profiling remain priorities; no production capacity claim. See doc/jena-search-load.md.

- Dating hydration (2026-11-01): per-graph namespace resolution in the common CONSTRUCT processor reduces 437-object hydration ~1.00→0.76 s; queries, permissions, 100-object batches and API signatures stay unchanged. No cross-read cache. See doc/jena-dating-hydration.md.

- Broad metadata/date optimization (2026-11-01): Jena extracts readable resource/type pairs from whole RDF 1.2 grant terms before property joins. Selective text/relationship searches retain direct access checks. Same-target responses agree; media HTTP ~1.86→0.23 s, date count ~1.26→0.20 s. No public contracts or GraphDB changes. See doc/jena-metadata-performance.md.

- Tolerant fulltext (2026-10-31): user approved accent/umlaut/ß equivalence without stemming. Shared analyzer normalizes lowercase/NFC/ASCII for indexed and wildcard query terms; RDF remains unchanged. Managed startup rebuild upgrades existing indexes; identical YAML replay alone does not. See ../oldaplib/docs/migration/jena-fulltext-language.md.

- Fulltext query optimization (2026-10-31): Jena text candidates now precede root ACL/filter joins; independent class selection stays first. Six same-target HTTP shapes preserve full responses and improve from 1.67–3.30 s to 56–143 ms (median per shape). The simple reorder retains score/paging/permission semantics and GraphDB placement. See doc/jena-fulltext-performance.md.

- Fasnacht fulltext acceptance (2026-10-31): YAML-configured fields support word-order-independent AND searches, including separate values. Referenced text requires current read access at every hop. Search configuration reads coexist with active readers; rebuilding stays exclusive. See doc/jena-fasnacht-fulltext.md. Production latency/analyzer acceptance and GraphDB comparison remain open.

- Asset authorization correction (2026-10-31): Invalid supplied capabilities fail closed; matching IDs and integer permissions 1..6 required for signed/public resolution. Tokenless public delivery preserved. 374 mediahelper tests plus four subtests pass (20 skipped); owned real HTTP verifies nine asset, 23 API and ten image checks. Source-overlay container verified; rebuilt release/deployment still pending. See doc/jena-asset-delivery.md.

- PDF/original acceptance (2026-10-31): Owned Caddy/mediahelper verifies exact bytes, ranges and internal/public separation; frontend non-IIIF token omission fixed and PDF page navigation verified. Eight grouped asset checks, 23 API checks, ten image checks and two offline tests pass. Existing signed zero-permission acceptance and invalid-token anonymous fallback remain explicit mediahelper cutover blockers. See doc/jena-asset-delivery.md.

- Signed image acceptance (2026-10-31): Owned SIPI 0.1.3 serves a copied real Fasnacht TIFF through Jena-issued capabilities; browser display/zoom/reset, ten media checks, 23 export API checks and two offline tests pass. Revocation blocks new issuance; existing capabilities retain their bounded lifetime. Source hash unchanged; services stopped. Other media paths remain open. See doc/jena-media-browser.md.


- Jena browser rehearsal (2026-10-31): Existing frontend passes metadata overview, expansion, title sorting, canonical part navigation and public/audit/logout identity checks against an owned real-export Jena/Redis target. Missing Chama role namespace must be provisioned before token issuance. Media/fulltext/direct archive-unit assignment and production gates remain open. See doc/jena-browser-rehearsal.md.

- Concurrent cache acceptance (2026-10-31): Four independent HTTP clients pass 168 requests across warm-cache object/role revocation and restoration; all 26 focused checks pass. Requests started after acknowledged revocation expose no resource; overlapping reads may see either committed snapshot. No runtime change. See doc/jena-cache-reads.md. Production load, multi-process and browser gates remain open.

- Warm-cache read acceptance (2026-10-31): 17 focused HTTP checks with actual isolated Redis plus 16 offline tests pass. Search/count/detail immediately honor object and user-role changes; shared metadata cannot transfer rights between identities. Account deactivation blocks login/refresh but existing access tokens retain their documented default 15-minute lifetime. No runtime behavior change. See doc/jena-cache-reads.md; production cache/browser/load remains open.

- Relationship growth acceptance (2026-10-31): 1,000 synthetic children exposed repeated class-set evaluation when class selection followed candidate resources. Class-set selection now runs first; 185 native and 27 offline checks pass, including 500 visible children across ten sorted pages, subproperty-only links, revoked/orphaned/restricted grants and rollback. The optional --relationship-growth fixture and aggregate evidence preserve this regression. See doc/jena-parts-performance.md.

- Relationship search optimization (2026-10-31): Jena now selects distinct candidates from the first mandatory root EQ-IRI/QName condition after independent class-set selection and before ACL joins. Original filters and security remain authoritative; expressions containing OR fall back unchanged. Public signatures and GraphDB remain unchanged. Native acceptance: 166 checks plus 27 offline tests. See doc/jena-parts-performance.md for measurements, scope and production limits.

- Real Fasnacht rehearsal (2026-10-30): Real local Fasnacht TriG-star export rehearsed on a fresh owned Jena target: 38,674 instance triples, two hasPart reversals, 11 canonical pairs, all 38,663 other triples unchanged. All 23 focused checks pass, including five parent API comparisons and a single-resource read. Source export byte-stable. Archived gzip exports with encoded RDF4J triple IRIs are refused; use native TriG-star with infer=false. Accounts retained/not restored; owned audit-role identity only. Fulltext, binaries, real-user/cache/browser and performance acceptance remain open. See doc/jena-fasnacht-export.md.

- Full Fasnacht fresh-target acceptance (2026-10-30): The actual migration YAML imports through tools/HTTP with 16 classes, 88 property declarations, 10 taxonomies and 3 external registrations. 224 operations, then zero-write replay. Canonical isPartOf reverse lookup excludes an ungranted child after transactional conversion. All 13 focused checks pass. GraphDB connectors skipped; fulltext, actual instance transfer, in-place cleanup and browser/cache acceptance remain open. See doc/jena-fasnacht-model.md.

- Archive assignment HTTP acceptance (2026-10-30): real tools preview/backup/import removes the legacy forward inverse axiom through the normal model API. Direct responses and all instance triples remain unchanged; replay plans zero writes. 162 integration checks pass (8 new). Minimal owned demo fixture uses the actual Fasnacht property declaration; full project import, cache and reverse/external axiom inventory remain separate. See doc/jena-archive-assignment.md.

**Resume the eventual GraphDB → Jena migration here:** [Cutover knowledge and open gates](../oldaplib/docs/migration/graphdb-to-jena-cutover.md). The user explicitly requires retaining this knowledge for the actual transition. Read this index before planning a source export, conversion, restore or cutover; tested prototypes are not a completed production migration.

- Bounded entailment accepted (2026-10-29): common Jena helpers derive inverse properties and class ancestry/equivalence using project/shared/base schemas plus explicitly registered vocabularies. Asserted ACL/type/provenance remain protected; public signatures unchanged. Class searches preselect distinct instantiated types before ACL joins. All 120 real Chama API comparisons now match; seven adversarial native checks, 126 model/search, 154 API and 41 offline regressions pass. Warm local single/batch medians 141→175 ms and 311→414 ms; synthetic 1,000-person growth and identical-page control documented. See doc/jena-bounded-entailment.md. Prefix provisioning remains part of deployment, not a reason to expand schema scope.

- Representative GraphDB rehearsal (2026-10-29): Chama export converted and imported into isolated Jena with source vocabularies and owned Redis. 112 API comparisons: all statuses match, 77 bodies match, 35 differ because scoped reads lack external vocabulary ancestry/equivalence and inverse properties. Content parity remains open; see doc/graphdb-project-rehearsal.md. Converter verification now scales to real models and rejects RDF4J encoded triple URIs; 28 native and 8 CLI checks pass. No public API signature changes.

- Scoped project transfer (2026-10-28): native RDF 1.2 project graph export/import preserves cross-graph blank nodes and grants; server rechecks root rights and validates scope before atomic append. Existing tools project dump/load route via explicit OLDAP_BACKEND=jena with --no-admin; target project/identities must already exist. 154 owned checks and 31 offline tests pass, including real CLI gzip/cache and managed-index rollback. Existing 256 KiB request limit remains; full administrative/legacy restore, streaming, binary/export-job and production recovery remain gates. See ../oldap-tools/docs/jena-project-transfer.md and ../oldap-api/doc/jena-project-transfer.md. Public signatures unchanged.

- Media/inventory acceptance (2026-10-28): Jena media ID/IRI queries use explicit RDF 1.2 grants and project/shared/base class ancestry; selectors bind inside aggregates. Existing metadata/token contracts remain unchanged; ambiguous visible identities return the existing inconsistency error. Full HTTP inventory hydration, paging, reference capabilities and membership revocation pass. 145 owned integration checks; 28 offline tests plus 6 subtests. See ../oldap-api/doc/jena-media-inventory.md. Raw transfer/export, production cache and normal-adapter crash recovery remain gates.

- Coordinated adoption writes (2026-10-28): normal policy-file/HTTP adoption, audit and receipts pass with real isolated durable Redis. Jena level/sibling checks select schemas; source grants require asserted memberships so orphaned annotations cannot revive rights (both backends). 132 owned checks and 117 offline tests pass, plus subtests. Commit/rollback/retry and structure-only mode accepted; cache and crash recovery remain separate gates. Public signatures unchanged. See doc/jena-archive-writes.md.

- Archive read migration (2026-10-28): inventory/adoption queries and folder revision snapshots support RDF 1.2 and scoped schema hierarchy paths. Direct Jena visibility joins prevent the reproduced hidden/orphaned count leak; public shapes and signatures unchanged. 115 owned checks, 62 library tests and 11 API tests pass, plus subtests. Imported fixture data and explicit policy; coordinated writes and complete inventory hydration remain gates. See doc/jena-archive-reads.md.

- Archive publication migration (2026-10-28): Jena publication/link reviews and public-grant writes now use RDF 1.2. Targeted cleanup preserves internal grants/annotation metadata; shared reifiers cause an atomic publication conflict. 102 owned checks and 50 library tests plus 14 subtests pass. Policy selection is fixture-supplied; complete policy/HTTP/coordination and remaining archive reads are still gates. Public signatures unchanged. See doc/jena-publication.md.

- Bulk-read migration (2026-10-28): all_resources now selects RDF 1.2 grants for Jena while preserving GraphDB syntax, asserted-class/role semantics and result shape. 91 owned integration checks and 21 targeted offline tests pass. Existing joined-row pagination is documented, not redesigned. Remaining raw project transfer and specialized archive/media/export paths are inventoried in doc/jena-bulk-reads.md. Public signatures unchanged.


- Fulltext mutation acceptance (2026-10-28): normal API search passes real create/update/delete and rollback, count/pagination, permission downgrade/restoration, new modeled-field activation, combined filters/projection and stale field-revision refusal. Existing application implementation required no changes; acceptance runner and documentation extended. See doc/jena-fulltext-writes.md. Production cache/load/restart and remaining bulk/copy/export workflows remain open.

- Resource write integration (2026-10-28): normal API create/update/delete and basic class transformation use opt-in RDF 1.2 object grants. Shared jena_permission_write helpers now serve users and resources with explicit graph scope; public signatures/callbacks unchanged. Real non-admin thresholds, stale writes, callback/composed rollback, shared-reifier refusal and foreign-graph isolation pass. Remaining bulk/copy/export and specialized data/workflow paths need acceptance. See doc/jena-resource-writes.md.

- User permission writes (2026-10-28): opt-in Jena User create/update/delete now writes asserted memberships with explicit RDF 1.2 reifiers; changed maps are replaced inside existing timestamp/authVersion transactions. Role CRUD and user/role assignments pass the normal API acceptance runner. Duplicate grants are cleared, unrelated metadata/graphs preserved; multi-membership reifiers are rejected before writes (HTTP 409). GraphDB serialization/defaults and public signatures preserved. Resource-instance writers remain next. See doc/jena-user-writes.md.

- Normal Jena API integration (2026-10-28): explicit OLDAP_BACKEND selects the new library JenaConnection through one API factory; GraphDB remains default. Credential login/refresh, real model/list CRUD, managed fulltext and complete tools import/update/backup/dump run without connection mocks. List moves now select their graph explicitly and correct transaction/index defects. Public signatures unchanged. See doc/jena-api-startup.md. Remaining RDF-star writers, exhaustive subtree/concurrency acceptance, normal-adapter search, service packaging and Redis deployment remain gates. This milestone supersedes earlier pending startup/model/list statements.

- Managed fulltext API (2026-10-28): additive /admin/fulltext/<project> GET/PUT uses ProjectFulltext on the authenticated backend-bound connection, freshly resolves project namespace and checks active user plus asserted ADMIN_MODEL/ADMIN_OLDAP reifier. Normal GraphDB connections return 503; no independent backend URL or automatic replay. Tools explicit --fulltext apply preflights before writes, activates last and backs up state; --search-backend jena dumps portable fields. 46 owned integration, 21 API and 76 tools tests pass. Normal Jena application transport/model-writer wiring remains open; see doc/jena-fulltext-api.md.

- Migration compatibility requirement (2026-10-27): keep HTTP API contracts and public oldaplib signatures/returns/errors/transaction composition stable, including harvester/tool callers. Change internal helpers/transport first. Any unavoidable public break requires explicit user discussion plus old/new contract, caller inventory and coordinated migration documentation before implementation. See the public compatibility section of `../oldaplib/docs/migration/transaction-single-request-design.md`.

- Single-request transaction audit (2026-10-27): `../oldaplib/docs/migration/transaction-single-request-design.md` inventories 620 Python files across eight repositories, including helpers/hooks and direct harvester/tool writers. Target one atomic mutation command; arbitrary Python intermediate reads/callbacks cannot be transparently buffered. Guarded data+revision+receipt updates pass isolated concurrency tests; false WHERE does not abort following updates. Proposed pilot: authentication revocation, then resource+audit+outbox composition. No production transaction port yet.

- J0 capability probe (2026-10-27): Jena/Fuseki 6.2.0 with existing Java 25.0.2 passes synthetic TDB2 transactions and RDF 1.2 reifier tests; see `../oldaplib/docs/migration/j0-capability-probe.md`. Stock HTTP updates are atomic per request, not a replacement for Python interactive transactions. Repeated anonymous annotation shorthand creates distinct reifiers; explicit identity is required for current grant semantics. Test server stopped; transaction architecture selection is next.

- Jena migration assessment (2026-10-27): see `../oldaplib/docs/migration/jena-assessment.md`. First feasibility gates are interactive remote transactions and RDF 1.2 permission reifiers. SHACL is model documentation/read metadata, not a runtime validator (user clarification); preserve model loading and Python constraints without introducing SHACL enforcement. Inference and full-text parity require explicit tests. Architecture is proposed, not yet selected or implemented.

## Jena migration development environment

- Native Jena Redis is configured on localhost:6381 (cache DB 0, durable writer DB 1), with private credentials and data outside Git. It is manually started, not managed by the original OLDAP service controllers. See `doc/jena-local-development.md`; Fuseki and API startup isolation remain pending.

- Work on `migration/jena` in `/Users/rosenth/ProgDev/OLDAP-Jena`, with a separate Python 3.13 `.venv` in each repository.
- Library baseline is `refactor/ontology` at 0.7.29, not the outdated library `main` (0.4.27); API baseline is `main` at 0.2.37.
- The migration API uses the sibling `../oldaplib` as an editable Poetry dependency. Install with `poetry install` in the API and `poetry install --with dev` in the library.
- This is a local development configuration; restore a published library dependency before producing distributable API releases.
- Redis isolation and synthetic Jena capability tests are complete. Next: choose the transaction boundary using one real OLDAP operation; API port/startup isolation and full backend compatibility remain pending. Existing GraphDB service controls/configuration are not migration-environment setup commands.

- Clients may request lossless Dating via `Accept: application/json; dating=structured`; legacy responses stay unchanged. Instance/media serialization retains precision, calendar and verbatim text. Search hydrates requested date links through bounded reader-authorized summaries. FasnachtsPage opts in centrally. See `doc/dating-json.md`; no ontology or oldaplib change.

- License (2026-10-20): OLDAP API is explicitly AGPL-3.0-only. The root LICENSE contains the official GNU AGPL v3 text; README.md and tool.poetry.license declare version 3 only. Keep package metadata and licensing documentation consistent. This local declaration does not publish a release or change dependency licenses.

- Media lookup error handling (2026-10-11): ID and IRI routes map OldapErrorNotFound to the existing generic HTTP 404 response, matching empty-result handling. Other lookup failures retain their status. This prevents absent assets from appearing as technical SIPI preflight failures; deploy a new API release to activate.

- Membership-only role correction (2026-10-10): object creation copies only user roles with a non-null default DataPermission; explicit null/malformed object grants fail with OldapErrorValue. No membership/ACL data changes. Active in the native API via an unpublished 0.7.26 development wheel and guarded restart; publish a new release for external rollout. Regression tests: oldaplib/test/test_resource_default_roles.py.

- Structured-search correction (2026-10-07): branch-local BOUND guards prevent missing optional properties from matching value comparisons in GraphDB; OR and NOT_EXISTS semantics remain intact. Active locally via an unpublished 0.7.25 development wheel and guarded API restart; a new release is required for external rollout. See ../oldaplib/docs/search_optional_values.md.

- Project identity optimization (2026-10-01, released and VM-verified): PropertyClass resolves independent short-name/IRI/namespace values from the existing operation-local Project snapshot, avoiding full copies it does not retain. Anonymous medium reads improve 13–16% across two local rounds; summaries 6–13% across users. Full Project ownership and cache lifetime remain unchanged. 108 focused offline checks and 34 full-catalog content comparisons pass; RDF fingerprints unchanged. See oldap-api `doc/performance/2026-10-01-project-identity.md` (sibling repository for oldaplib). User-deployed API 0.2.31 / oldaplib 0.7.25 is source-verified on the VM: 1,152 timed reads pass, 17 contents and RDF unchanged; resource medians improve 10–13%, 16-reader median 167→143 ms, API CPU 1.78→1.57 cores. Keep four workers/two threads. See oldap-api `doc/performance/2026-10-01-vm-project-identity.md`.

- Dependency workflow (2026-09-30): Track `poetry.lock` in Git; the API lock resolves oldaplib 0.7.24. Use targeted `poetry update oldaplib --lock` and validate with `poetry check --lock`. The Docker runtime currently installs the built wheel with pip, so its dependencies are still resolved separately from the Poetry lock.

- Added server-owned frontend mail routing with exact Origin selection, internal durable job IDs, fail-closed validation, and legacy fallback. See doc/frontend-mail-routing.md.

- Publication capabilities include optional automaticEditorialGrants from updated oldaplib. Deploy the library update before the simplified shared-assignment frontend; no new API command or policy key is required.

- Generic placement-status summaries: POST /archive/{project}/placement-status counts readable media and unassigned media for up to 500 targets per aggregate. Existing archive/publication policy supplies project semantics. See doc/archive-placement-status.md; no ontology change.

- Administrative staging provisioning: POST /data/{project}/staging-system-folders completes reserved folders atomically without private-role membership; see doc/staging-provisioning.md. Deploy before the consuming frontend; no ontology change.

- Folder-default proposals now optionally expose directMediaCount, aggregated once in oldaplib over readable direct media and archive references. Counts do not affect structure review snapshots or deletion decisions. Shared GUI consumes the field in both apps. Local API now uses the normally published oldaplib 0.7.20 through Poetry (lock and installed package verified); the temporary development wheel is no longer used. Native API safely restarted on 2026-09-14; production deployment remains separate.

- Publication local activation (2026-09-13): native API now enables the project-configured publication command with oldaplib 0.7.19. API-only media services run v0.2.12; no duplicate policy on those workers. Shared local API also serves SALSAH-2. Production remains unchanged; user UI acceptance is next. See FasnachtsPage/docs/permissions/archive-roles.md for evidence and backups.

- Generic publication (source implementation, not globally activated): configured publisher roles plus resource UPDATE, atomic root/media publication and exact receipts. See doc/archive_publication.md. Matching library/API/all-writer releases and policy opt-in remain required; no ontology change.

- Step-three folder defaults are implemented in FasnachtsPage and shared backend: separate read-only default proposal with current permissions and stable-ID provenance hints; per-folder reviewed set/clear with exact retries. No media moves or unit creation. New route `/archive/{project}/structure/defaults/proposal`; matching local API restarted. See FasnachtsPage `docs/archive-hierarchy/README.md` for current workflow and receipt-scan limits.


- Structure-only archive import: optional plan `applyMappings:false` creates reviewed units without changing working-folder defaults; source/unit correspondence is retained in private GraphDB receipts. Legacy omitted-option behavior stays combined. FasnachtsPage now exposes only source, placement, names/levels and review in step one; normal archive management is step two. Separate default editor/provenance retrieval is still pending. Matching local API was safely restarted; no real archive import was applied during verification.


- Local service modes: `make services-stop`, `make services-start`, and `make services-status` control the native API/GraphDB/two Redis services plus all of Docker Desktop. Frontends remain terminal-managed. Native stop disables automatic loading until start; exact running container IDs are privately journaled for resume. See `doc/local_development.md`.

- WR-04: WR-04 locally activates the shared recovery API for the explicitly approved system role WriterRecoveryOperator (rosenth only). The MacBook API is launchd-supervised, single-process/threaded, with the development reloader disabled. Use `make restart` after Python changes; `restart_api.py` holds the normal writer gate across verified shutdown/startup and refuses an occupied gate. No new HTTP/Capture contracts; see FasnachtsPage `docs/wr-04/README.md`.

- WR-03 is implemented: `views/writer_recovery_views.py` exposes protected no-store capabilities, status and recovery operations under `/admin/writer-recovery`, with closed OpenAPI schemas, fresh role authorization and redacted projections. Both frontends use this contract. See `doc/writer_recovery.md`; WR-04 local activation is now complete; production remains separately gated.

- WR-02 adds `oldap_api/writer_recovery.py`: a project-neutral application service with fresh active-user membership in an explicitly configured ordinary operational role, no admin/archive-role shortcut, and evidence-backed journal operations. WR-03 routes and both UIs are implemented; see `doc/writer_recovery.md`; see WR-04 for completed local activation and remaining production acceptance.

- AS-09 policy compatibility: matching oldaplib supports optional `grantEditorRolesOnCreation` (default false) for transactional creation-time archive ACLs. `doc/archive_update_boundary.md` documents deployment ordering. No API routes/payloads, native Capture contracts or runtime configuration changed.

OLDAP API is a Flask REST API that exposes OLDAP administration, data modelling,
hierarchical list, resource, and instance operations backed by GraphDB through
`oldaplib`.

## Repository State

- Archive/mobile merge: combined `2f7af33` and `9f76807`, preserving archive guards and mobile transactional outbox callbacks through the merged oldaplib 0.7.17 source. Generic note rejection precedes payload/outbox work; real private references still block deletion while legacy receipt identifiers can be normalized. Both archive and internal worker routes are retained. See `doc/archive_mobile_merge.md` for checks and source/runtime limits. No release, lock refresh, deployment or native Capture change.

- AS-05 mixed private ZIP export is implemented: permission-checked folder references, one resolver read per identity, copies/bytes per private path, CSV entry kinds and frozen membership/path reauthorization. Existing v1 manifests and five-minute download links are retained. Media deletion now waits for authoritative RDF deletion before touching originals. See `doc/zip-export/v1/README.md`. AS-06 UI integration is next; no ontology/CaptureApp/production changes.

- AS-04 adds authenticated no-store structure proposal/preflight/apply endpoints and adoption operation receipts, with frozen request/result shapes, strict limits and OpenAPI documentation. Matching oldaplib supplies reviewed atomic creates/mappings and audit. 174 combined focused tests, all 61 ObjectFactory tests and real adoption/lifecycle/HTTP probes pass; 500 actions take 55.733 seconds within the unchanged API timeout. See `doc/archive_structure_adoption.md` and FasnachtsPage `docs/as-04/`. Capture/YAML contracts and source remain unchanged; no policy activation/release. Local GraphDB was restarted at 12 GiB with user approval.

- AS-03 adds `GET /data/{project}/staging-folder-inventory` with the frozen mixed-entry schema, revision-bound signed cursors and no-store errors. Existing transform bodies/results now invoke atomic retained-reference and organisation-read preservation in oldaplib. Mobile commit receipts replay unchanged after transfer/relocation; late notes retain 409. See `doc/staging_folder_inventory.md`. No CaptureApp source, ontology, live ACL or deployment changes; UI/native acceptance and activation remain later steps.

- AS-02 backend source is complete with the matching oldaplib checkout. Generic updates preserve legacy formats, use typed errors and enforce post-catalogue note rejection before conversion. Additive capabilities, atomic reference moves and owner-scoped receipt routes use the frozen v1 schema. Selecting `OLDAP_ARCHIVE_POLICY_FILE` enables shared persistent writer coordination for API/direct-library workers; durable Redis deployment and controlled recovery are mandatory. See `doc/archive_update_boundary.md` and oldaplib `docs/writer_recovery.md`. No release, policy activation, ACL migration or CaptureApp change occurred; AS-03 supplies transfer references/mixed inventory.

- Authentication uses 15-minute access JWTs plus absolute-lifetime refresh JWTs. Existing browser routes retain the secure HttpOnly refresh-cookie contract. Additive `/mobile/v1/auth/login` and `/mobile/v1/auth/refresh` routes expose the same Variant D tokens in JSON for native Keychain/Keystore storage without setting or reading authentication cookies. Refresh reloads current user permissions and checks `authVersion`; `/admin/auth/logout` performs global refresh revocation.
- All protected user, project, role, resource, hierarchical-list, datamodel, and instance routes authenticate through `oldap_api.authentication.require_auth`. The boundary strictly parses Bearer credentials, creates the request-scoped `Connection`, and emits one cache-safe `401` response for missing, malformed, expired, wrong-purpose, or invalid access tokens.
- Generic `GET /data/{project}/{instiri}` uses `ResourceInstanceFactory.read_data()` so its permission-checked main CONSTRUCT also supplies explicit project-graph type provenance and the complete attached-role permission map. The former standalone `rdf:type` and roles queries are removed while `rdf:type`, `virtual:inferredTypes`, `oldap:attachedToRole`, property filtering, datatype shaping, and error responses remain stable.
- Additive `POST /data/summaries/{project}` returns bounded, permission-aware metadata for up to 100 known resource IRIs through one oldaplib batch read. Callers select at most 32 properties and may request authorized IIIF/external-image delivery enrichment. Missing and unreadable resources are indistinguishably omitted; all pre-existing endpoints and response contracts remain unchanged. The contract lives in `API-def/oldap-api.yaml` and its usage guide in `doc/resource_summaries.md`.
- Additive `POST /data/{project}/staging-upload-target` authorizes one explicitly selected StagingArea/StagingFolder pair for a normal single-file ingest. It accepts project QNames or absolute IRIs, canonicalizes QNames through authoritative project metadata before custom SPARQL, and returns canonical absolute target IRIs plus the authoritative media path, quota, and default role permission from OLDAP; clients cannot choose those storage or access-control facts. The protected Mobile inbox remains reserved for its dedicated resumable workflow.
- Python project managed by Poetry.
- Main package: `oldap_api`.
- OpenAPI contract: `API-def/oldap-api.yaml`.
- Instance search documentation: `doc/search_instance.md`.
- Resource-summary documentation: `doc/resource_summaries.md`.
- Tests live in `oldap_api/test` and rely on a local GraphDB repository plus
  OLDAP test data from the sibling `oldaplib` repository.
- Destructive GraphDB-backed tests default to the dedicated `oldap-test`
  repository. They refuse `OLDAP_TEST_TS_REPO=oldap`; developers must select a
  disposable repository explicitly when using another test repository name.
- The API generally requires `oldaplib` 0.7.9 or newer within the 0.7 series.
  The current Poetry lock resolves 0.7.16. Deploying the mobile-media lifecycle
  outbox requires the prepared 0.7.17 release and an updated API lock because
  that release adds the additive `before_commit` mutation hook.
- Fasnacht Capture Step 11A is implemented as the additive internal
  `POST /internal/mobile-media/v1/uploads/{uploadId}/commit` operation. A
  dedicated maximum-five-minute service JWT authenticates only this purpose.
  The API accepts a closed media-publication assertion bound to the durable
  original byte length, checksum, derivative set, and exact published storage
  path, then revalidates the
  active Fasnacht user, organisation membership, immutable StagingArea,
  current role and `ADMIN_CREATE`, and the exact protected root `top` / direct
  `Mobile` inbox. It derives the resource IRI, graph, storage path, class,
  status, role, and permissions and writes one `shared:StagingMediaObject` plus
  its permanent `clientAssetId` receipt in one GraphDB transaction. Exact
  Fasnacht classes and properties in the authorization query are derived from
  the authoritative `oldap:Project` namespace rather than a deployment-local
  or historical hardcoded namespace. Exact
  request replay returns the stored result; conflicting event, upload, or asset
  identity reuse fails closed without exposing foreign data. The API also
  requires the published path to equal the current server-derived StagingArea
  path so a cross-service metadata change cannot create an unreachable medium.
- Fasnacht Capture Step 13D adds an internal GraphDB lifecycle outbox in the
  existing mobile receipt graph. Generic movement, intentional staging
  deletion, and the exact staging-to-archive transformation append immutable
  `moved`, `staging_deleted`, and `archived` events inside the same resource
  transaction, but only when an exact mobile commit receipt exists. A separate
  purpose/audience service JWT protects leased internal claim and completion
  operations. Delivery retries after lease expiry and exact completion is
  idempotent. Receipt resource identifiers are stored as typed URI metadata,
  not semantic RDF references, so the private audit graph cannot falsely trip
  OLDAP's general in-use deletion guard. A permitted deletion transparently
  normalizes the early Step-13D IRI representation before retrying that same
  guard; real incoming resource references remain blocking. OLDAP records facts
  only; the media worker owns exact-file deletion and checksum-receipt release.
  Existing resource URLs, payloads, access/media tokens, IIIF consumers, and
  non-mobile resources remain unchanged.
- Fasnacht Capture Step 11B protects the exact Staging system path through
  additive server-side policy in `oldap_api/staging_area.py`. Generic instance
  operations and the registered legacy `/admin` resource-create path cannot
  create duplicate or misplaced reserved system folders, rename another folder
  to a reserved name, create children below `Mobile`, or rename, move,
  transform, change the role policy of, or delete the exact root `top`, direct
  `Mobile`, or direct `Trash` system folders. Existing malformed reserved-name
  aliases also make further provisioning fail closed. Generic transforms cannot
  create or reclassify a StagingArea,
  and generic deletion cannot bypass the dedicated atomic area operation.
  Project data-graph resolution falls back to authoritative OLDAP project
  metadata when a fresh bearer-token connection has no project QName in its
  process-local context. Protected-folder role validation uses that same
  authoritative namespace to expand project QNames without weakening the exact
  default-role and `DATA_VIEW` policy. The authenticated
  `DELETE /data/{project}/{stagingAreaIri}/staging-area` operation resolves one
  complete system-folder-only area, rechecks current delete authorization and
  external references, and deletes `Mobile`, `Trash`, `top`, and the
  StagingArea in one GraphDB transaction. Any ambiguity, content, reference,
  permission failure, or failed write aborts the complete operation.
  The existing generic StagingArea default-role editor does not migrate the
  protected Mobile role policy; until a dedicated atomic contract is reviewed,
  such a role change can intentionally make mobile commit validation fail closed.
- ZIP import Phase 2 is complete. The API owns an immutable-target
  `ImportJob` domain, GraphDB persistence with optimistic state versions and
  atomic staging-area quota sums, purpose-specific upload capabilities, and
  public create/list/read/reissue/cancel/confirm routes, a purpose-specific
  internal service JWT boundary, idempotent SIP-stored handoff, global
  single-worker claim leases, heartbeats, and idempotent READY/INVALID/FAILED
  validation results with quota reconciliation, checksum-verified protected
  report proxying, separately persisted bounded import-email submission,
  opaque cursor pagination, and privacy-preserving operational audit events.
  Media-owned direct SIP ingress and quarantine begin in Phase 3;
  import/cleanup completion events belong to the later execution phases.
  VALIDATE claims also carry immutable job creation time, requester IRI,
  original filename, and actual compressed byte count so media can build its
  validation manifest without a user-authorized lookup. A claim-bound target
  preflight accepts only the ZIP's explicit/implicit root names and types,
  reads current direct staging children with the dedicated GraphDB service
  connection, and returns bounded target-change/folder-collision/media-warning
  findings using the ZIP validator's NFC/portable key semantics.
  Public job creation accepts absolute HTTP(S) IRIs, canonical UUID URNs, or
  safe QNames whose prefix is the selected project short name. Authorization
  canonicalizes project QNames through authoritative project metadata, and job
  responses expose canonical absolute target IRIs.
- ZIP import Phase 5 is complete. `POST /internal/imports/{id}/commit`
  accepts only the active IMPORT claim and a closed, manifest-bound complete
  folder/media mapping. It derives deterministic UUIDv5 staging IRIs, rechecks
  the original user's live ADMIN_CREATE and DATA_UPDATE rights, target identity,
  default role, direct-child names, resource IRIs, and asset IDs inside the same
  GraphDB transaction that inserts the complete hierarchy and changes the job
  to IMPORTED. Imported media persist the same public `shared:serverUrl`
  delivery fact as normal media-server uploads, derived from
  `OLDAP_MEDIA_INGEST_URL` with the IIIF Image API 3 path for images. Exact
  resource audit dates are emitted as `xsd:dateTimeStamp`, matching inherited
  `oldap:Thing` properties and oldaplib's read/update expectations. Exact
  event replay returns the retained relative-path/resource
  mapping; no resource write can survive a rejected job update. The closed
  image commit mapping accepts JPEG, TIFF, PNG, HEIC, and HEIF originals and
  maps all of them to the canonical IIIF `master.tif` derivative; content
  validation remains media-owned.
  A companion `POST /internal/imports/{id}/failed` accepts only an active IMPORT
  claim plus proof that promoted assets were compensated and temporary payload
  deleted, then atomically records terminal FAILED and releases its reservation.
  Exact failure-event replay is retained for media/API outage recovery.
  FasnachtsPage now submits READY confirmation with the reviewed state version
  and follows IMPORTING to IMPORTED or compensated FAILED. Phase 6 has started:
  the API atomically selects stale UPLOADING, expired READY, and cleanupPending
  terminal jobs for CLEANUP while explicitly excluding IMPORTING. Only an
  idempotent deletion-proof result finalizes EXPIRED or clears cleanupPending;
  IMPORTED keeps its extracted-byte quota. Durable callback receipts, expired
  task leases, deterministic asset/commit replay, and idempotent cleanup cover
  the remaining ingest recovery states without heuristic orphan deletion.
  Failed/PENDING import email is retried by the API only on idle worker polls,
  at most three times and at five-minute spacing; SMTP never crosses into media.
  The automated Phase 6 lifecycle matrix now covers the complete happy path,
  concurrent quota/claim/confirmation races, and cross-service recovery
  boundaries. Physical disk admission is enforced by media; operations
  operations runbook is maintained in oldap-mediaserver under
  `docs/zip-import/v1/OPERATIONS_RUNBOOK.md`; safe paired 30-/90-day record
  pruning, feature activation, and deployed pilots remain.
- Retained ZIP-import reports use the optional server-to-server
  `OLDAP_MEDIA_INTERNAL_URL`, falling back to the public
  `OLDAP_MEDIA_INGEST_URL`. Browser upload capabilities and persisted public
  media delivery URLs always remain on `OLDAP_MEDIA_INGEST_URL`; this permits
  the home deployment to use internal HTTP without weakening production HTTPS.
- Project-neutral ZIP export Phase 0 lives under `oldap_api/exports` and
  `doc/zip-export/v1`. The initial closed domain fixes the four shared Staging/
  Archive scopes, lifecycle transitions, 50 GB archive limit, 24-hour READY
  retention, and 60-day content-free audit retention. `ProjectExportProfile`
  accepts only declarative media subclasses and metadata projections; it cannot
  override shared authorization, binary-path, checksum, lifecycle, or worker
  rules. Both `fasnacht-v1` and a synthetic `museum-v1` profile pass the same
  runtime boundary. The main OpenAPI now defines the public estimate/job/
  capability operations and internal worker claim/manifest/result/cleanup
  operations. Immutable optimistic jobs, a repository boundary, strict worker
  claims, and purpose-specific short-lived capability issuance form the tested
  application-neutral core. Export jobs now round-trip through a transactional
  `GraphDbExportJobRepository` in the dedicated `urn:oldap:export-jobs` graph;
  canonical internal JSON is authoritative and only owner, state, version, and
  creation time are indexed. Each job and its separate RFC-8785-canonical
  manifest are published in one transaction and bound by SHA-256, immutable
  requester/selection/profile identity, inventory totals, and snapshot time;
  manifest reads verify the stored digest. `OldapStagingInventoryReader` uses the
  requester's permission-filtered connection; `StagingSnapshotProjector`
  supports recursive `STAGING_FOLDER` and `STAGING_ALL`, excludes Trash,
  applies declarative Staging projections, validates portable paths, and
  represents external originals as exclusions. Because RDF contains no source
  byte size, `MediaBinarySourceResolver` uses bounded internal batches and a
  dedicated one-minute service JWT to obtain media-confirmed path, MIME, size,
  and digest facts. The public Flask routes now implement Staging estimate,
  atomic job creation, owner-filtered cursor listing/read, optimistic
  cancellation/deletion, and READY download-capability issuance. Download
  issuance re-reads the frozen Staging selection through the current user and
  fails closed if any included source is no longer visible. Runtime profiles
  come from a validated server-owned file registry, with bundled `fasnacht-v1`
  and an optional `OLDAP_EXPORT_PROFILE_DIR`. JWT-protected internal routes now
  atomically claim and renew BUILD/CLEANUP leases, expose canonical manifests
  only to their active BUILD claim, and accept digest-bound idempotent worker
  results. READY evidence fixes 24-hour retention; cleanup proof transitions to
  DELETED, purges the manifest in the same transaction, clears artifact facts,
  and redacts source path/IRI from the 60-day audit record. The paired media
  service now implements the builder/storage/delivery worker boundary.
  READY/FAILED results also create an atomic notification outbox marker;
  token-free status mail is retried at most three times with five-minute
  backoff. Worker polling explicitly expires elapsed READY jobs before cleanup
  and prunes only content-free DELETED audit hulls after 60 days. Phase 1 was
  accepted locally on 2026-08-15 through the actual paired media worker and
  artifact store: small and 32 MiB success, changed-source failure, console
  notification, expiry, manual cleanup, and physical artifact evidence all
  pass. Production secrets/SMTP and real-inventory capacity measurement remain
  deployment/hardening work. Phase 2 now has a deterministic project-neutral
  archive projection kernel:
  it selects one visible subtree or all visible roots, preserves empty units,
  deduplicates media linked from multiple units while retaining every
  relationship, represents external originals as exclusions, and adds a
  closed Archive-kind-only `archiveUnits` manifest inventory. The concrete
  `OldapArchiveInventoryReader` is now wired into the shared public estimate
  and create routes for `ARCHIVE_UNIT` and `ARCHIVE_ALL`: it uses only the
  requester connection, searches profile-permitted media classes, resolves
  profile IRI labels through the same identity, and turns linked but unreadable
  media into opaque metadata warnings. Download capability issuance requires
  the exact active profile digest and rechecks current subtree membership,
  every frozen unit, included medium, and frozen unit/media relationship.
  The paired cross-system acceptance now also runs an `ARCHIVE_UNIT` manifest
  through the real API worker lifecycle and media worker, then verifies the
  physical original plus `README.txt`, `export.csv`, `metadata.csv`, and
  `archive-units.csv`. The FasnachtsPage ArchiveTree actions use the same
  estimate/create/status contract. An authenticated live selection now passes
  from QName-based generic search inventory through GraphDB snapshotting,
  worker recovery, ZIP download, checksum verification, and physical cleanup.
  Archive path validation is contextual to the selected subtree, and OLDAP
  language scalars contribute lexical values rather than serialization suffixes.
  After the explicitly approved source-label correction to
  `Undatierte Dokumente und Medien`, whole-archive acceptance also passes with
  20 retained unit directories, one original, support CSV evidence, exact
  capability delivery, and physical cleanup. Phase 2 is locally complete.
  Phase 3 now separates the immutable 50 GB v1 safety ceiling from a validated
  per-environment operating policy. New manifests freeze the configured
  archive limit; READY/audit retention and active-job/retained-byte quotas are
  configurable. Per-user and system quotas are checked atomically inside the
  same GraphDB transaction that publishes job and manifest, and reservations
  remain until the content-free `DELETED` state. The deployment defaults are
  50 GB, 24 hours, 60 days, 3/20 active jobs and 100/500 GB retained source
  bytes (user/system).
  `OLDAP_MEDIA_EXPORT_URL` is mandatory for download issuance and has no
  production-host fallback, preventing environment-misrouted capabilities.

## Architecture

- `oldap_api.factory.factory()` creates the Flask app and registers all
  blueprints from `oldap_api/views`.
- `oldap_api/mobile_media` owns the HTTP-independent closed commit contract,
  service-JWT boundary, and GraphDB persistence. GraphDB provides atomic writes
  but only read-committed isolation, so `oldap_api/staging_lock.py` supplies one
  bounded global Redis lease shared by mobile commits, generic Staging writes,
  ZIP-import commits, and atomic empty-area deletion across the four API
  workers. The existing API-owned Redis container keeps the oldaplib cache in
  logical DB 0 and Staging coordination in logical DB 1; production startup
  requires the dedicated `OLDAP_STAGING_LOCK_REDIS_URL` and rejects overlapping
  database identities before oldaplib can clear its cache DB. The shared Redis
  process must use `noeviction`, because an evicted active lease would invalidate
  serialization; `FLUSHALL` remains an operator-controlled outage. Redis is
  coordination only; GraphDB resources and permanent receipts remain
  authoritative after crashes or retries. Protected-inbox resolution
  observes every exact root `top`, including roots without a `Mobile` child,
  and therefore fails closed on duplicate or incomplete system-folder
  structures. Generic Staging update, delete, and transform routes re-read the
  resource only after acquiring this lease and reject a concurrent resource-class
  transition instead of applying a stale request to the new lifecycle state.
- Generic instance GET resolves the concrete class's complete OLDAP property model and passes it to oldaplib, preventing GraphDB-inferred predicates from external ontology equivalences from appearing in the REST representation.
- View modules translate HTTP payloads and query parameters into `oldaplib`
  calls, then serialize OLDAP/XSD values into JSON.
- Instance create/update payloads are documented in `API-def/oldap-api.yaml`
  as ontology-driven maps; `oldap:attachedToRole` is the special instance
  permission map and supports role-to-DataPermission replacement plus `add`/`del`
  patches on update.
- Structured instance search accepts direct property filters, hierarchical-list
  filters, Lucene field filters, and one-hop linked-resource filters in the
  `filter` array. Linked filters require an `oldaplib` version exposing
  `LinkedResourceSearchFilter`.
- `POST /data/{project}/{instiri}/transform` is the generic resource lifecycle
  endpoint for atomic class transformations that keep the same IRI. It delegates
  the ontology validation and GraphDB transaction to `oldaplib`. Its optional
  `linkFrom` object can add one validated source-resource object-property link
  in the same transaction; the source requires a fresh `DATA_UPDATE` check and
  any link failure rolls back the class transformation.
- `POST /data/{project}/{instiri}/archive-move` is the narrow mutation boundary
  for `shared:ArchiveUnit` hierarchy changes. It delegates cycle detection plus
  the parent/optional-position update to `oldaplib.ArchiveTree`; the generic
  instance-update route rejects these structure fields on archive units so HTTP
  clients cannot bypass the check. Deployment requires an `oldaplib` release
  that exposes `oldaplib.src.archive_tree`.
- `POST /data/{project}/{instiri}/staging-folder-move` is the narrow mutation boundary for complete logical Staging-folder subtree moves. It delegates system-folder, same-area, cycle, and sibling-name validation to `oldaplib.StagingFolderTree`; the generic update endpoint rejects direct `shared:inStagingFolder` changes on StagingFolder resources so clients cannot bypass those checks.
- Archive YAML HTTP workflow lives under `/archive/{project}` and delegates all schema, parsing, proposal, preflight, and create-only apply semantics to `oldaplib`. Staging proposal download uses only caller-visible folders/media and never writes. Import is a 2 MB/5,000-unit bounded preflight followed by explicit SHA-256-bound apply; it uses `DATA_VIEW`, `ADMIN_CREATE`, and `DATA_UPDATE` on external ArchiveUnit attachment points, with no `ADMIN_ARCHIVE`, model, or list administration permission.
- `oldaplib` owns GraphDB access, domain validation, resource instance classes,
  permissions, and data model interpretation.
- The API should avoid duplicating domain logic from `oldaplib` unless it is
  specifically shaping HTTP response contracts.
- `oldap_api/imports` owns the cross-service ZIP import workflow. Canonical job
  JSON plus indexed ownership/version/quota facts are stored in the dedicated
  `urn:oldap:import-jobs` GraphDB graph; no SQL database or broker is added.
  Public import targets accept HTTP(S) IRIs and the canonical `urn:uuid` IRIs
  generated for OLDAP resource instances; local-file, executable, and other URI
  schemes remain outside the closed input boundary. Custom import SPARQL
  resolves the project's absolute data-graph IRI from its OLDAP namespace,
  uses the canonical HTTPS Schema.org vocabulary, and recognizes asserted
  project-specific subclasses of `shared:StagingArea`; it never depends on a
  request-local QName context or GraphDB reasoning. Transactional project
  authorization matches `oldap:projectShortName` as `xsd:NCName`, consistent
  with the OLDAP admin model, so RDF literal typing cannot cause a false
  permission revocation at commit time.
  Lifecycle mutations are immutable value transformations followed by one
  optimistic GraphDB transaction. Public views never persist or return a user
  access token, and direct upload tokens use `typ=ingest-upload`, audience
  `oldap-media-ingest`, and `OLDAP_IMPORT_UPLOAD_JWT_SECRET`.
  The staging batch intentionally uses direct, closed SPARQL generation rather
  than `ResourceInstance.create()`, because the latter owns a transaction per
  resource and cannot provide the required all-resources-plus-job boundary.
- MediaObject lookup endpoints expose the shared media access contract returned
  by `oldaplib`, including `shared:mediaAccessMode` plus optional external
  `shared:mediaUrl` and `shared:thumbnailUrl`.
- Password reset is handled by unauthenticated auth endpoints:
  `POST /admin/auth/password-reset/request` accepts either `userId` or `email`,
  records `oldap:passwordResetRequestAt`, creates a two-hour JWT reset link, and
  sends it by the configured mail backend; `POST /admin/auth/password-reset/confirm`
  validates the JWT against the current request timestamp, changes the password,
  and clears the timestamp.
- Password reset service configuration is environment-based:
  `OLDAP_PASSWORD_RESET_ADMIN_USER`, `OLDAP_PASSWORD_RESET_ADMIN_PASSWORD`,
  `OLDAP_PASSWORD_RESET_FRONTEND_URL` or `OLDAP_PUBLIC_APP_URL`, and
  `OLDAP_PASSWORD_RESET_JWT_SECRET`. Mail delivery defaults
  to console logging and uses SMTP when `OLDAP_PASSWORD_RESET_EMAIL_BACKEND=smtp`.
- `oldap_api.mail` is the shared console/STARTTLS SMTP transport. Password reset
  retains its existing content and backend variable; ZIP imports use
  `OLDAP_IMPORT_EMAIL_BACKEND` with the same `OLDAP_MAIL_*` connection settings.
  Import mail state is independent from lifecycle state, uses at most three
  submission attempts, and exposes no SMTP error text publicly.
- Public `GET /imports/{id}/report` authorizes job ownership before
  `ImportRecordClient` retrieves the retained JSON from media. A dedicated
  `typ=import-records` token and exact stored SHA-256 protect the internal hop;
  the browser receives neither that token nor an unverified report.
- Reset messages are UTF-8 multipart mail with plain-text and HTML alternatives.
  JWT separators are percent-encoded in the query parameter so mail-client link
  detection cannot truncate the token; the HTML alternative provides an
  explicit reset button and a complete copyable fallback URL.
- `python -m oldap_api.smtp_test` provides an interactive, credential-safe SMTP
  deployment diagnostic using the same mail environment variables. It tests
  STARTTLS, implicit TLS, or plain SMTP independently of OLDAP user data.
- Access/refresh configuration uses `OLDAP_ACCESS_JWT_SECRET`,
  `OLDAP_REFRESH_JWT_SECRET`, optional TTL/issuer/audience settings,
  `OLDAP_AUTH_ADMIN_USER/PASSWORD`, refresh-cookie settings, and optional exact
  `OLDAP_AUTH_ALLOWED_ORIGINS`. The retired `OLDAP_JWT_SECRET` is not accepted.
- Native mobile authentication is a transport-only addition. It reuses
  `TokenCodec`, access/refresh claims, lifetimes, signing keys, and `authVersion`
  semantics unchanged; it adds no server session, refresh rotation, or replay
  persistence and never returns the deprecated browser `token` alias.
- Local MediaObject lookup responses use `oldaplib` to issue one-hour
  `typ=media` capability tokens with audience `oldap-api-media` and
  `OLDAP_MEDIA_JWT_SECRET`. The media deployment must validate those tokens with
  the same media key; it uses the separate access key only for upload Bearer
  credentials.
- Local `make run`, `make run-prod`, and `make docker-run` load authentication
  values from an ignored `.env.local`; `.env.local.example` documents the
  required names without embedding usable credentials in Git.

## Current Conventions

- Code and documentation inside the repository are written in English.
- User communication is in German unless explicitly requested otherwise.
- Keep changes focused and follow existing Flask blueprint patterns.
- Public API changes should update `API-def/oldap-api.yaml` and relevant tests.

## Roadmap / Next Steps

- Implement ZIP-export internal worker claim/manifest/result/cleanup routes,
  the media-local archive builder/storage lifecycle, and READY/FAILED outbox
  transitions. Keep Archive export kinds unavailable until their authorized
  snapshot projector exists.
- Start ZIP import Phase 3 in `oldap-mediaserver`: direct immutable SIP ingress,
  quarantine storage, upload-capability enforcement, and the durable SIP-stored
  callback. Migrate existing staging areas with `shared:stagingQuotaBytes`
  before deploying Shared ontology 0.6.0.
- Expose `/mobile/v1/auth/*` through the deployment proxy over TLS and align the
  exact CORS allowlist with the HTTP transport selected by Fasnacht Capture.
- Configure the completed Step-11 internal boundary before deployment with
  `OLDAP_MOBILE_MEDIA_SERVICE_JWT_SECRET`,
  `OLDAP_MOBILE_MEDIA_SERVICE_USER`, and
  `OLDAP_MOBILE_MEDIA_SERVICE_PASSWORD`. Values remain operator-managed; the
  API repository contains no secret. The media caller, worker, persistent
  storage, and disabled-by-default proxy wiring are implemented; rollout and
  cross-service secret provisioning remain operator-controlled.
- Publish oldaplib 0.7.17, update the oldap-api dependency lock to that release,
  and deploy/restart oldap-api before enabling Step-13D lifecycle consumption.
  The API mutation and outbox write must never be rolled out independently.
- Release and deploy the `oldaplib` archive-tree service before enabling the
  archive move endpoint in FasnachtsPage; the route returns `503` when an older
  library build is installed.
- Complete authentication roadmap work package 6 in the browser clients.
- Keep instance read responses stable while exposing reasoning-derived metadata
  explicitly.
- Continue the shared performance roadmap with search summaries/batching before
  adding SALSAH-specific request reuse.

## MacBook archive rollout (2026-09-09)

Local archive policy/model/ACL activation is applied. The API uses a dedicated
AOF/fsync-always writer Redis on localhost:6380/1 and matching local source;
FasnachtsPage and SALSAH-2 share the activated backend. Production deployment
remains separate. Native Capture acceptance was waived only for this test rollout.
See `../FasnachtsPage/docs/as-09/local-rollout.md` for runtime, backup, recovery, verification and production steps.

- Additive authenticated /admin/lucene/{project} GET/PUT delegates project-scoped connector administration to oldaplib; see doc/lucene-connectors.md. Existing routes remain compatible with older libraries.

- Local Lucene activation (2026-09-22): native API uses an unpublished development oldaplib wheel still versioned 0.7.21 and was safely restarted. Real read-only dump/load planning preserves the Fasnacht connector and yields zero operations; paired published releases remain pending.

- Recovery freshness (2026-09-22): model JSON GET and TriG download bypass the DataModel cache, so Workbench graph deletion cannot make API import planning skip missing definitions. Scoped cache invalidation remains necessary for other direct GraphDB edits; never flush the writer-coordination Redis store.

- Interactive-read performance diagnostics: `tools/read_performance.py` inventories the actual local runtime and benchmarks read-only Fasnacht cases for unknown/rosenth. It uses the installed oldaplib and an isolated `factory()` app to exclude normal worker bootstrap from request profiling. See `doc/performance/README.md` for timing semantics, safety boundaries and reproduction; no service or application behavior changes.

- Baseline 2026-09-29: actual local GraphDB Free 11.5.1, installed oldaplib 0.7.22, API 0.2.28, 9 GiB JVM maximum heap. The read-only study identifies repeated Redis connection setup and model reconstruction (563 cache hits/524 project reads per ordinary resource request) as the first optimization target; only ~15 ms of ~581 ms is GraphDB HTTP in the refined media sample. See `doc/performance/2026-09-29-baseline.md`. The subsequent library optimization is locally active; see `doc/performance/2026-09-29-optimization.md`. Capacity remains unmeasured.

- Local performance activation: unpublished oldaplib 0.7.22 development wheel now reuses Redis pools and scoped Project snapshots. Existing API contracts remain unchanged; medium reads improved from 515 to 97 ms in the warm replay. The normal writer-gated restart was used. Source hashes/rollback backup are recorded in the optimization report; this is not a published library release.

- Read-load baseline (2026-09-30): `tools/read_load.py` replays bounded anonymous workflows with content/fingerprint checks. At 16 active readers the native single-process threaded API reaches 98% of one core, 14.2 requests/s and 1.07 s request p95; 2,083 reads match references and RDF is unchanged. The subsequent startup preparation and Gunicorn 1/2/4-worker comparison are complete; see `doc/performance/2026-09-30-workers.md`. The original ramp remains documented in `doc/performance/2026-09-30-load.md`; the native runtime configuration remains unchanged.

- Worker startup and benchmark (2026-09-30): `create_app()` preserves the shared object cache, initializes DEFAULT project prefixes through a discarded anonymous Connection before readiness, and registers writer-gated `clear-object-cache` CLI maintenance (readers must also be quiesced). Startup requires GraphDB/anonymous access. Native service was not restarted. Separate read-only Gunicorn 1/2/4-worker tests at 16 readers measured p95 783/443/306 ms and 14.46/18.26/19.35 requests/s; all 2,830 responses and RDF fingerprints match. See `doc/performance/2026-09-30-workers.md`. Next: multi-process supervision/fencing/recovery design before write-enabled deployment, then a repeated 2/4-worker comparison on the eight-vCPU VM. Existing native recovery explicitly rejects child processes; read-test success does not change that boundary.

- Docker worker follow-up (2026-09-30): `oldap-setup` now exposes bounded Ansible worker/thread counts and an explicit configuration-only maintenance path. Source-verified isolated real-API recovery probes pass for 2/4 workers, including crash/replacement, all-worker blocking, full container removal, rollback and a post-finish commit. Existing Docker recovery needs no core rewrite; native macOS still remains single-process. See sibling `oldap-setup/docs/api-workers.md`. The user subsequently deployed API v0.2.29 / oldaplib 0.7.23; read acceptance on the unchanged eight-vCPU VM (4 workers × 2 threads) passes 2,409 timed requests with unchanged RDF fingerprints. Full 25-resource batches reach 16.13 requests/s, 232 ms median and 649 ms p95 at 16 readers. See `doc/performance/2026-09-30-vm.md`. Next: per-request model/serialization profiling; controlled worker comparisons and isolated release-image recovery rehearsal remain separate. No service configuration was changed by the read measurements.

- Local serializer follow-up (2026-09-30): sibling oldaplib now caches only immutable constructor connection-keyword metadata (256 entries). Source-pinned 0.7.23 A/B gives resource 90.8→66.5 ms and one-worker HTTP p95 796→568 ms at 16 readers, with matching content/RDF and unchanged native service PIDs. Report: doc/performance/2026-09-30-serializer.md. Benchmark tooling supports selected modes, imported source version/hash recording and cross-run content hashes; temporary workers prove the serializer hash. Native on-disk oldaplib remains 0.7.22; no environment activation or VM change occurred. Next: publish/update consumers, then replay the VM full-batch catalog.

- Released serializer VM acceptance (2026-10-01): API 0.2.30 / oldaplib 0.7.24 verified by actual serializer hash on unchanged 4-worker/2-thread deployment. Full repeated read run passes 1,132 timed requests, all 17 response hashes and the prior 50,396-binding RDF fingerprint. Resource median 185→130 ms; at 16 readers median 232→167 ms, p95 649→591 ms and API CPU 2.13→1.78 cores. The first run's process-list guard counted transient container helpers; sampler now filters service commands and still rejects real PID changes. See doc/performance/2026-10-01-vm-serializer.md. Next: Project/model-copy profiling; no worker/framework/GraphDB change indicated by this bounded workload.

## Patch release 1.2.1 (2026-11-15)
Published and verified: all three packages 1.2.1 on PyPI; API/tools versioned AMD64/ARM64 images with exact oldaplib 1.2.1; source commits and v1.2.1 tags pushed. Taxonomy/reifier model reads are corrected. Installed regressions and isolated packaged Jena acceptance pass on both architectures. No deployment; latest tags and deployment selections unchanged. See doc/release-1.2.1.md and its receipt.
