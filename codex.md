# OLDAP API Codex Context

- Add parents to published media through [reviewed publication links](doc/archive_publication.md#add-a-published-parent). Keep link receipts separate from publication receipts.

- Run the [isolated 3D lifecycle](doc/archive_publication.md#isolated-acceptance) with the Jena probe’s `--glb FILE` or `--spz [FILE]` option. SPZ without a file creates two synthetic subjects. Keep output private.

- Home runs API 1.2.16 with oldaplib 1.2.14 with page statistics enabled. Production uses API 1.2.16 and FasnachtsPage 0.1.69 with DB-IP Country Lite. See oldap-setup/docs/production-statistics-20261215.md for rollback.

- Optional project-bound public page counters use independent daily SQLite aggregates. OLDAP_STATISTICS_CONFIG enables configured sites. See [page statistics](doc/page-statistics.md).

- Media capture uses the project-scoped [placement and link target routes](doc/archive-placement-status.md#media-capture). Deploy the API before clients using these routes. Link searches require publication policy and preserve ordinary read grants.

- API 1.2.15 uses oldaplib 1.2.14. See [release details](doc/release-1.2.15.md).

- Coordinated 1.2.14 release with oldaplib 1.2.14. See [oldap-api 1.2.14](doc/release-1.2.14.md).

- API 1.2.14: POST /archive/{project}/catalogue-image/{instiri} transfers an image to the configured archive and retains prior read access. The implementation requires the matching oldaplib with ArchivePublication.catalogue_image. See doc/archive_publication.md.

- API/library 1.2.13 are published and active on Home and Production with the class-selection correction. The earlier ACL hypothesis was disproved; authorization and HTTP contracts remain unchanged. Exact artifact, Home and Production verification are tracked in `doc/release-1.2.13-results.json`; Production KIMnet acceptance returned all 971 objects across 21 pages.

- Production promotion of API/library 1.2.12 and frontend 0.1.63 failed KIMnet-filter acceptance at 971 candidates (>60 s loading); guarded rollback restored API/library 1.2.11 and frontend 0.1.62, with healthy services and unchanged timers/infrastructure. Home's five-candidate acceptance missed this scale issue. The subsequent isolated investigation identified class selection, corrected in 1.2.13; renewed Production acceptance passed on 1.2.13. See `doc/release-1.2.12.md` and the coordinated setup report.

- Previous API/library 1.2.12 introduced candidate search; Home now uses 1.2.13 with unchanged FasnachtsPage0.1.63. Candidate-restricted search preserves permissions/count/page semantics. Third-party pins and Jena1.2.9 are unchanged; Production now uses API/library1.2.13. Release and rollout evidence: `doc/release-1.2.12-results.json`.

- Local candidate-restricted search (2026-12-08): optional `resourceIris` narrows root candidates before existing ACL/filter/count/sort/page logic; empty means no matches, maximum 10,000. Coordinated API/library checkouts activated locally through the API-only restart; introduced in 1.2.12 and corrected in 1.2.13, now active on Home and Production. See `doc/search_resource_candidates.md`.

- Published API 1.2.11 release consumes oldaplib 1.2.11 optional-property validation and includes bounded local updater authorization. Accepted third-party pins are retained; Production retained the verified API/library 1.2.11 release until the accepted 1.2.13 promotion. Image acceptance/publication evidence and deployment status are tracked in `doc/release-1.2.11.md`.

- Local updater authorization uses a private terminal-shell receipt and exact launchd postconditions instead of depending on `osascript` exit. Unresolved attempts block recovery before media shutdown; late receipts are resolved by ordinary rollback. See `doc/jena-local-development.md`.

- API 1.2.10 requires oldaplib 1.2.9 or newer for reviewed returns of catalogue media to private staging. See [archive update and return contracts](doc/archive_update_boundary.md). Jena 1.2.6 supplies actor-bound transaction status for [staging folder inventory](doc/staging_folder_inventory.md).

Home and Production run API/library 1.2.13. Both retain Java service 1.2.9. Production health, minimal optional-type model update and final no-change selections are verified; metadata reconciliation is a separate follow-on. See [current release evidence](doc/release-1.2.13-results.json) and `../oldap-setup/docs/production-kimnet-deployment-20261208.json`.

## Purpose and current state

OLDAP API is a Python/Flask REST API for OLDAP administration, authentication,
data models, hierarchical lists, resources, archive/staging workflows and media
jobs. `oldaplib` owns RDF access, domain validation, permissions and model
interpretation. The API owns HTTP contracts and cross-service workflow boundaries.
Code and documentation are English; user communication is German. License:
AGPL-3.0-only.

Source baseline (2026-11-26): API 1.2.6, Python >=3.13,<4, oldaplib >=1.2.5,<2.0.0
(locked 1.2.5), Redis client 8.2.0. Poetry manages dependencies and the tracked
lock. `oldap_api/backend.py` selects the connection implementation through
`OLDAP_BACKEND`; GraphDB remains the default, while native development selects
Jena. The Jena migration and reification stages 1–4 are integrated; old migration
checkout instructions and completed release-preparation gates are historical.

Latest recorded release/runtime evidence, not a fresh live inventory:

- API 1.2.6 source/tag and PyPI distributions published; local AMD64/ARM64 images
  accepted. Registry publication remains separate: `doc/release-1.2.6-results.json`.
- Native backend update accepted with API 1.2.6/library 1.2.5, Jena service 1.2.5 /
  Fuseki 6.3.0, mediahelper 0.2.17 and SIPI 1.0.3 with pinned policy:
  `doc/local-services-update-results.json`.
- Latest recorded production release is API 1.2.4:
  `doc/release-1.2.4-results.json`. API 1.2.5 image publication did not deploy it;
  see `doc/release-1.2.5-results.json`. Inspect setup selections and actual runtime
  before planning any further deployment.

`CODEX_LOG.md` preserves chronological decisions and verification. Its dated
“Open” entries describe that checkpoint, not necessarily current work. Detailed
release receipts and subsystem documents remain the evidence source; earlier
one-off authorizations do not authorize future publication or deployment.

## Architecture and extension boundaries

- `oldap_api/factory.py` registers Flask blueprints from `oldap_api/views`.
  Views parse/validate HTTP input, call domain services and serialize OLDAP/XSD
  values. Follow these patterns; do not duplicate library domain logic.
- `API-def/oldap-api.yaml` is the shared client-generation contract. Keep route
  validation, serializers, schemas and relevant tests synchronized. Preserve
  public HTTP/library compatibility; coordinate unavoidable breaks with sibling
  library, tools, harvester and frontend consumers.
- `oldap_api/authentication.py` supplies request-scoped authenticated connections
  and a uniform cache-safe 401 boundary. Access JWTs default to 15 minutes;
  refresh tokens have an absolute lifetime and recheck current permissions and
  `authVersion`. Global logout revokes refresh; existing access tokens retain
  their bounded lifetime. Browser refresh uses secure HttpOnly cookies.
  Anonymous login and refresh outages preserve existing cookies. Only confirmed
  invalid sessions return 401 during refresh. See `API-def/oldap-api.yaml`.
  `/mobile/v1/auth/*` carries the same tokens in JSON without auth cookies,
  server sessions or refresh rotation.
- User access, refresh, media capabilities and internal worker JWTs have separate
  purposes/audiences and keys. `OLDAP_JWT_SECRET` is retired. Private environment
  configuration is documented by `.env.local.example`; never persist user tokens
  in workflow jobs or return internal worker/report credentials to clients.
- Jena uses explicit RDF 1.2 grants and scoped schema entailment; preserve
  asserted membership/type/provenance and current ACL checks. SHACL describes
  models; do not introduce runtime SHACL enforcement. Jena service connections
  issue internal access tokens; legacy GraphDB retains its transport semantics.
  See `doc/jena-service-connections.md` and `doc/jena-bounded-entailment.md`.
- Domain mutations preserve transaction composition, audit and outbox callbacks.
  Do not replay uncertain UPDATE/COMMIT operations. Idle worker polling first
  checks eligibility read-only and repeats selection under the write transaction
  only when work may exist: `doc/idle-worker-polling.md`.
- `oldap_api/staging_lock.py` coordinates mobile, generic Staging, import and
  empty-area writes with a bounded Redis lease. Cache and durable writer stores
  must remain separate; coordination Redis requires noeviction and durable
  configuration. Never flush the writer store. RDF resources/receipts remain
  authoritative; generic Staging mutations re-read after taking the lease.
- `oldap_api/writer_recovery.py` and its protected no-store routes use fresh
  membership in an explicitly configured operational role, with no implicit
  admin/archive shortcut. Follow `doc/writer_recovery.md`; native and container
  recovery/supervision boundaries differ.

## API and subsystem map

### Models, reads and search

- Model/reifier CRUD and multi-parent `subPropertyOf` semantics:
  `doc/reification-model.md`. Python parent getters return sets; HTTP retains
  singleton strings and uses sorted arrays for multiple parents. Replacement
  must preserve all supplied parents and distinguish omitted/clear/reuse cases.
- Managed assertion annotation CRUD, ownership, parent ACLs, transactional
  cleanup and history: `doc/reification-instances.md`. Annotation search AND
  groups bind the same reifier/value; explicit `includeAnnotations` hydrates
  complete page groups: `doc/reification-search.md`. Ordinary read/search paths
  remain unchanged. Annotated transformations, specialized annotated hierarchy
  restores and instance-data YAML v1 writes remain unsupported.
- Property history read/restore reuses ordinary validation and mutation guards:
  `doc/property-history.md`. Restore can assign new annotation IDs.
- Instance reads expose modeled properties, explicit graph type provenance,
  inferred types and attached-role permissions without leaking unrelated
  ontology-equivalent predicates. Instance permission maps support replacement
  and `add`/`del` patches; see the OpenAPI contract.
- Structured/property/list/fulltext/one-hop linked filters:
  `doc/search_instance.md`. Missing optional values must not match comparisons;
  preserve OR and NOT_EXISTS semantics and permission checks at linked hops.
- Bounded resource summaries (100 IRIs, up to 32 properties), indistinguishable
  omission of missing/unreadable resources and optional media enrichment:
  `doc/resource_summaries.md`.
- Lossless Dating is opt-in via `Accept: application/json; dating=structured`;
  preserve calendar, precision and verbatim text: `doc/dating-json.md` and
  `doc/dating-read-integration.md`.
- Jena managed fulltext: `doc/jena-fulltext-api.md` and
  `doc/jena-fasnacht-fulltext.md`. Analyzer changes require the managed startup
  rebuild; identical YAML replay alone does not upgrade an existing index.
  Legacy GraphDB connector administration:
  `doc/lucene-connectors.md`. Model JSON/TriG reads bypass stale DataModel caches
  for import planning; direct backend edits still need scoped invalidation.

### Staging, archive and mobile

- `oldap_api/staging_area.py` protects exact root `top`, direct `Mobile` and
  `Trash` folders. Generic writes must not bypass reserved-folder or lifecycle
  rules. Empty-area deletion is atomic and rejects content, ambiguity, external
  references and permission failures. Namespace/graph resolution uses
  authoritative project metadata, not process-local prefix assumptions.
- Single-file upload target authorization derives storage/quota/default-role
  facts server-side and excludes the protected Mobile inbox. Reserved-folder
  provisioning and mixed inventory: `doc/staging-provisioning.md` and
  `doc/staging_folder_inventory.md`.
- `oldap_api/mobile_media` owns closed commit assertions, service authentication,
  permanent clientAssetId receipts and transactional lifecycle outbox events.
  Recheck live user/target/role/storage facts at commit; exact replay is
  idempotent and conflicting identity reuse fails closed. Receipt identifiers
  are metadata, not semantic references that block legitimate deletion.
  OLDAP records lifecycle facts; media owns physical files and cleanup.
- Generic transform preserves the IRI and atomically validates optional
  `linkFrom`. Archive/staging subtree moves use dedicated library boundaries;
  generic updates must not bypass cycle, sibling, system-folder or structure
  checks. Archive policy and mutations: `doc/archive_update_boundary.md`.
- Reviewed structure proposal/preflight/apply and defaults:
  `doc/archive_structure_adoption.md`; `applyMappings:false` creates units without
  changing working-folder defaults. Archive YAML import is bounded and explicit
  hash-bound apply: `doc/archive_yaml_workflow.md`.
- Reviewed catalogue-media returns preserve the asset and descriptive metadata,
  detach authorized placements and restore private workspace access.
  The HTTP and rollout contract is in `doc/archive_update_boundary.md`.
- Project-configured publication, editorial grants and receipts:
  `doc/archive_publication.md`. Generic placement counts:
  `doc/archive-placement-status.md`. Policy activation is environment-specific.

### ZIP jobs and mail

- `oldap_api/imports` owns immutable-target jobs, optimistic versions, atomic
  quota reservations, service claims, validation, confirmation, commit and
  cleanup. Canonical JSON and indexed facts live in `urn:oldap:import-jobs`.
  Closed batch SPARQL commits the entire hierarchy and job together; do not
  replace it with per-resource transactions. Commit rechecks live permissions,
  target/default-role facts, names and identities and retains exact replay.
  IMPORTING is excluded from stale-upload cleanup; failure requires compensation
  proof. Media owns ingress, validation, physical admission and file cleanup.
  Runbook: `../oldap-mediaserver/docs/zip-import/v1/OPERATIONS_RUNBOOK.md`.
- `oldap_api/exports` implements all four Staging/Archive scopes, permission-aware
  snapshots, canonical digest-bound manifests, optimistic jobs, BUILD/CLEANUP
  claims, download reauthorization, quotas and notification outbox. Profiles
  are declarative and cannot override authorization/path/lifecycle rules.
  Frozen source membership and current rights are rechecked before download;
  reservations persist until content-free DELETED state. The v1 safety ceiling
  is 50 GB; operating quotas/retention are configurable. Shared contract,
  defaults, mixed private references and schema files: `doc/zip-export/v1/README.md`.
- Public media delivery URLs remain public; optional `OLDAP_MEDIA_INTERNAL_URL`
  is only for internal report retrieval. Download issuance requires explicit
  `OLDAP_MEDIA_EXPORT_URL`; no production-host fallback.
- `oldap_api/mail.py` owns console/STARTTLS SMTP. Import mail retry state is separate
  from job lifecycle; import/export notifications retry at most three times with
  five-minute backoff. Public errors never disclose SMTP details. Password reset
  uses a two-hour, current-request-bound JWT. Frontend routing is server-owned
  with exact Origin selection: `doc/frontend-mail-routing.md`.
  `python -m oldap_api.smtp_test` is the credential-safe mail diagnostic.

## Development and verification

- Active native checkout is `OLDAP/oldap-api` with editable sibling `oldaplib`;
  the old `OLDAP-Jena` tree is not the active runtime. Native services use private
  `.env.local`, LaunchAgents and isolated Jena/Redis. The dataset originated from
  a November 8 snapshot and is not synchronized with home. Read
  `doc/jena-local-development.md` before service/data operations.
- `make restart` reloads only the native API after Python changes; no development
  reloader or parallel foreground API. `make services-start/stop/status` manages
  the selected backend and Docker Desktop; stop affects all running Desktop
  containers and records exact resume IDs. Frontends remain terminal-managed.
- `make services-plan/update/rollback` uses reviewed `local-services.json`, the
  shared lifecycle lock, immutable staged environments and private recovery
  journals. Pending recovery blocks ordinary lifecycle mutations. Never
  force-kill Jena or bypass artifact verification. Runtime rollback retains
  current editable sources; it does not reconstruct previous source contents.
- Tests live in `oldap_api/test`. Select isolated fixtures explicitly; the default
  suite/Makefile includes service-backed paths and must not target live datasets.
  Offline selection/network-isolation details and prior Python 3.13/3.14 results:
  `doc/dependency-update-2026-11-25.md`. Local updater tests are in
  `test_local_services_{update,native,media}.py`.
- Dependency/contract checks: `poetry check --lock` and
  `python -m openapi_spec_validator API-def/oldap-api.yaml`. Verify the actual
  installed library: Poetry installation can replace editable sources with the
  locked release. Follow the native guide when restoring editable development.
- Docker prepare/build/accept/push delegates to the reviewed wheel-only setup
  pipeline with an explicit absolute IMAGE_BUNDLE and locked dependencies:
  `../oldap-setup/docs/image-build-workflow.md`. Build, publish and deploy are
  distinct operations. Keep package/runtime/bump/OpenAPI versions aligned.

## Remaining work and retained investigation context

- Future API extensions must preserve the contracts and cross-service atomicity
  above. No new feature roadmap is inferred from historical phase checklists.
- Local updater acceptance is complete; optional normal-login frontend smoke
  testing remains recorded in the latest log. Future updates need refreshed
  source/lock and reviewed artifact selection.
- Further image publication/remote promotion and matching tools/harvester/client
  coordination remain explicit release work. Verify actual deployment state
  before reusing any older “pending” item.
- Capacity/sizing and new performance work need workload-specific measurement;
  old benchmarks are not production capacity claims. Start with
  `doc/performance/README.md`, `doc/archive-metadata-optimization.md`,
  `doc/jena-search-load-optimized.md` and `tools/read_performance.py` /
  `tools/read_load.py`. Preserve content/ACL/paging equivalence; do not add broad
  result or permission caches based solely on historical timings.
- Retain GraphDB conversion/restore knowledge for remaining legacy datasets:
  `../oldaplib/docs/migration/graphdb-to-jena-cutover.md` (historical evidence;
  its dated pending gates need revalidation). Read this index before
  export, conversion, restore or cutover; completed integration does not prove
  an arbitrary dataset migrated. Scoped transfer contracts:
  `doc/jena-project-transfer.md`.
- Older hardening candidates (paired import-record pruning, deployment-specific
  secret provisioning and capacity acceptance) live in subsystem/operator docs.
  Recheck their current cross-repository status before scheduling them.
