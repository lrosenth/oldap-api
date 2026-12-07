# API 1.2.11

The release requires oldaplib 1.2.11, which accepts missing properties with an
explicit zero minimum cardinality. API package, runtime and OpenAPI versions
remain aligned; third-party dependency pins are unchanged.

The native macOS updater now accepts a private terminal-shell receipt plus exact
launchd protections when osascript hangs during process teardown. An unresolved
authorization blocks recovery before media shutdown; ordinary rollback resolves
late receipts. See [local update boundaries](jena-local-development.md).

Verification: 55 isolated native-updater/controller tests and 20 network-blocked
HTTP permission, authentication and model-snapshot tests against the installed
wheel pass. OpenAPI validation, Poetry lock/check and package build pass. Native
service environments were not installed into or restarted for release acceptance.

Final AMD64/ARM64 images use the accepted 1.2.10 third-party constraints and the
frozen wheel-only workflow. Both architectures passed all packaged Jena 1.2.9 transaction, identity, network
isolation and coordinated-restart checks. The exact accepted images and the
version index are published; `latest` is unchanged. Evidence and immutable digests
are recorded in `release-1.2.11-results.json`. Home and
production deployment are separate from building or publishing these artifacts.

Home activation is verified with library 1.2.11, the minimal optional-classification
model change and a no-change final image plan. Java 1.2.9/Redis remained running.
No imports or schedules were started during Home activation. Coordinated
evidence: `../oldap-setup/docs/home-kimnet-20261207-results.json`.

Production activation on 2026-12-08 is recorded in the [coordinated deployment receipt](../../oldap-setup/docs/production-kimnet-deployment-20261208.json). Production API and identity now run the same accepted 1.2.11 digest with library 1.2.11; HTTP 200, ready Jena and unchanged final image selections were verified. Java Jena 1.2.9 and Redis were unchanged. The KIMnet timer remained stopped at deployment handoff; metadata reconciliation and timer resumption are separate follow-on work and are not claimed by this receipt.
