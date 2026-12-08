# API 1.2.12

Adds optional `resourceIris` to both structured-search POST routes for paged
archive candidate queries. Candidate restriction precedes ordinary authorization,
filters, counting, sorting and paging. Empty arrays match nothing; invalid,
unsafe or oversized arrays are rejected. The matching oldaplib1.2.12 is required.
No database/model migration or Java implementation change is involved.

The release is coordinated with FasnachtsPage0.1.63 for Home first. Production
remains on its existing images. Third-party package constraints are retained from
the accepted1.2.11 API image. Frozen wheel-only AMD64/ARM64 builds and packaged
Jena1.2.9 acceptance use disposable fixtures, never installed databases.

Local verification includes15 candidate parser tests and the library's real
socket-free Jena acceptance for authorization, resource/reader-role revocation,
counts and distinct-resource pages. The local archive first-result median improved
from2.148s to0.341s on the matched427-object/15-event/673-media fixture. This is not
a forecast for Home/Production performance. Frontend behavior and measurement
limits: `../../FasnachtsPage/docs/archive-overview-paging.md`.

Poetry check/build, OpenAPI validation and35 network-blocked exact-wheel tests
pass. The lock changes only oldaplib1.2.11→1.2.12 and its hashes.

Build, exact-wheel/image acceptance, publication and Home activation are recorded
in `release-1.2.12-results.json` when completed. No import or schedule activation
is part of this release.

The exact AMD64 andARM64 images are published after35 offline tests per image,
third-party dependency parity, and packaged disposable Jena1.2.9 transaction,
identity, network-isolation and restart acceptance. Version tags and the
multiarch index are published; latest is unchanged. Home activation is verified.

Home now runs the exact accepted API1.2.12 index with library1.2.12 and
FasnachtsPage0.1.63. Final image planning is a no-op; API/Jena health and public
browser acceptance pass. Only API, identity and frontend containers changed;
Jena/Redis and all other consumers retained their IDs. No imports, schedules,
model changes or data migrations were started. Production remains unchanged.
Coordinated deployment/rollback: `../../oldap-setup/docs/home-archive-paging-20261208.md`.

Production promotion on 2026-12-08 failed functional acceptance: the unfiltered
first page improved (median 8.8113 s to 0.8867 s), but the KIMnet filter found
971 candidates and remained loading beyond 60 s. Home contained only five
KIMnet examples and did not expose this scale-dependent query issue. A guarded
rollback restored the prior API/library 1.2.11 and frontend 0.1.62 images.
Health, original image references/IDs, five unchanged sibling container IDs,
unchanged timers and a no-change plan are verified. The restored browser renders
all 971 KIMnet objects and 1,144 media without JavaScript/content API errors.
The `resourceIris` ACL branch disables the existing grant-extraction subquery;
its partially-bound `rdf:reifies` triple pattern is a likely repeated-scan cause.
Confirm and correct this locally with a representative disposable candidate
fixture and permission regression checks before a new Home/Production release.
See `../../oldap-setup/docs/production-archive-paging-20261208.md` for the final
rollback outcome. No data/model changes or imports accompanied this attempt.

The subsequent controlled investigation disproved the initial ACL hypothesis.
The class-selection helper was the measured bottleneck; API/library 1.2.13
contains its correction. See `release-1.2.13.md`.
