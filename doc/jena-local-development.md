# Native Jena development from OLDAP

The active checkout is `OLDAP/oldap-api`, with editable sibling `OLDAP/oldaplib`.
The installed macOS LaunchAgents use this checkout's `.venv` and private
`.env.local`. No active native service path depends on the OLDAP-Jena checkout.
The copied Java service was verified against all current Java source hashes.

## Daily commands

```sh
make services-status
make services-stop
make services-start
make restart
```

Stop terminal frontends with Ctrl+C before stopping services. Start them again
with their normal `npm run dev`. Finish uploads/imports/exports before stopping
or restarting the API. No stale writer ownership is cleared by these commands.

`OLDAP_BACKEND=jena` selects the new native service controller. GraphDB settings
continue to select the retained legacy controller. The Jena controller validates
that the API and identity LaunchAgents reference the exact environment and
checkout before making changes. A local flock serializes start/stop/restart;
interrupted operations retain the exact Docker resume IDs for recovery.

Startup order is existing local Redis services, Jena Redis, independent identity,
Jena, API, then previously running Docker containers. Stop closes Docker consumers,
API, Jena, identity and Redis, then Docker Desktop. Jena handles SIGTERM by draining
requests, aborting a remaining transaction and closing TDB. No forced TDB kill or
dataset deletion is performed. Docker shutdown includes ALL local Desktop
containers, preserving the owner's previous music/development workflow.
Startup warns about missing saved IDs and starts the remaining exact IDs.
Same-name replacements are never selected. The resume file is cleared after
success, including when all saved IDs are missing. Docker command or startup
verification failures retain the file for retry. Docker volumes and images are
never deleted. Repeat stop is idempotent. External restarts require
`services-start` before another stop.

`make restart` replaces only the API and waits for readiness, leaving Java,
identity and Redis alive. Python source changes need this restart. A failure is
reported; inspect logs and use `services-start` to restore dependencies.

## HTTP diagnostics

With the Jena backend, both Flask applications emit an opaque `X-Request-ID`
response header. The public API generates a fresh ID for each request. The
private identity callback accepts a 32-character lowercase hexadecimal ID
from Jena. This has no effect on access checks, retries or response bodies.
End-to-end correlation requires a matching library and Java service. With
oldaplib 1.2.15 the ID stays within Flask.

The dedicated `oldap_api.jena_diagnostics` logger records HTTP 5xx responses.
For isolated reproduction, set `OLDAP_JENA_DIAGNOSTICS=1` before starting
the test processes to include successful calls. Match `jena_http` records by
`request_id`, service, static route template and status. The elapsed time in
milliseconds ends when Flask prepares the response, before streaming. These
records omit URL values, request and response bodies, credentials and query
text. Existing access logs are separate.

The offline tests use Python mocks for backend responses, including a failed
Jena READ shared by the hierarchy and class-search scenarios.

```sh
.venv/bin/python -m pytest -q oldap_api/test/test_jena_backend.py oldap_api/test/test_jena_diagnostics.py
```

## Native runtime

Private directory: `~/Library/Application Support/OLDAP/local-jena/` (0700).
Environment/properties/Redis configuration files are 0600 and never committed.

| Service | LaunchAgent | Loopback endpoint |
| --- | --- | --- |
| Official Fuseki console proxy | org.oldap.jena-console | 127.0.0.1:3030 |
| Jena/TDB + managed Lucene | org.oldap.jena | 127.0.0.1:3031 |
| Token identity callback | org.oldap.jena-identity | 127.0.0.1:8001 |
| API | org.oldap.api | 127.0.0.1:8000 |
| Jena Redis | org.oldap.jena-redis | 127.0.0.1:6381 |

Jena uses installed JDK 25 and a 4 GiB maximum heap. Redis has authenticated
loopback access, AOF with `appendfsync always`, no eviction, cache database 0 and
coordination database 1. Never issue FLUSHALL. Existing Redis services used by
local media remain independently configured and are included in lifecycle control.

`native_service.py` loads the private environment and executes Gunicorn. Identity
reuses `OLDAP/oldap-setup/scripts/jena_identity.py`; it never starts the full API.
Logs are `<LaunchAgent label>.stdout.log` / `.stderr.log` in the private runtime.
Email backends are console-only. Existing local media integration settings are
retained; this operation copied the RDF dataset, not a fresh full media tree.

## Data source, rollback and verification

The separate dataset comes from the offline-consistent home snapshot
`20261108-operations-acceptance`, copied on 2026-11-10. API archive SHA-256:
`1b055475172e696e6fae85576ccfa3c5270b42e397fa5392d1d826ed92bfa1e4`.
The archive was verified before extracting only regular dataset files/directories;
links/path escapes are rejected. This is the November 8 snapshot, not ongoing
synchronization with home. Home itself was not stopped or modified.

Jena transport keys and Redis credentials are newly generated. Authentication
service credentials match the copied dataset; existing local JWT/media settings
remain local. The API environment is deliberately not a copy of home deployment
URLs or SMTP configuration. The old GraphDB database was not removed. Its agent
is disabled, with original API/GraphDB plists and `.env.local` retained in
`before-jena/`. Legacy Docker resume state also remains in OLDAP/writer-recovery.

For rollback, first stop Jena services, retain current dataset/runtime state,
restore the original environment and LaunchAgents from `before-jena/`, then use
the legacy `services-start`. Local Jena writes are not merged back into GraphDB;
never overwrite either dataset as part of a service rollback.

Acceptance: 15 controller/restart tests pass; real stop/status/start completes,
Docker resumes its saved containers, anonymous login and configured-account login
return 200, and a public archive search returns ten rows after restart. No home
or production write and no local upload/import acceptance is claimed.

Poetry installation may replace the editable library with the locked PyPI wheel.
To resume editing the sibling library, run `.venv/bin/python -m pip install
--no-deps -e ../oldaplib`, then `make restart`. Packaging/release builds continue
using the locked/reviewed release workflow, independent of the local editable
installation.

## Official local Fuseki console

Open **http://127.0.0.1:3030** (use this exact host). Username/password are the
same operator credentials as fuseki.home.org, read from the protected
`~/.config/oldap/home-console-test.json` during installation. No password or
internal administrator key is committed or passed on the command line.

The unmodified Apache 6.2.0 UI is served by the same native Jena JVM and dataset.
Its optional administrator listener is bound to 127.0.0.1:8040 and requires a
separate private header key. A native Homebrew Caddy proxy on 127.0.0.1:3030 adds
that key after HTTP Basic authentication. Foreign Host names do not select the
proxy; write requests require the exact local Origin. The Java service permits
HTTP origins only with explicit `adminLoopback=true` and host 127.0.0.1. Existing
server deployments retain their HTTPS requirement/default listener behavior.
`/_ready` is an unauthenticated loopback-only ping, not dataset access.

Queries, SPARQL updates and uploads operate directly on the local dataset; they
bypass OLDAP model validation and resource permissions. Dataset creation/deletion,
compaction and backups remain service/operator workflows. There is no second TDB
process and no connection to home or production data.

The optional org.oldap.jena-console LaunchAgent is included automatically once
installed. It starts after API/Jena readiness and stops before the API/Jena.
`make restart` still replaces only the API. Native console logs and configuration
are in the private local-jena runtime. Caddy was installed with Homebrew, but its
service is managed by OLDAP, not `brew services start caddy`.

To reproduce installation after building and accepting a Jena distribution with
loopback administration support:

```sh
make services-stop
.venv/bin/python configure_local_console.py \
  --distribution "$HOME/Library/Application Support/OLDAP/local-jena/service-console" \
  --credentials "$HOME/.config/oldap/home-console-test.json"
make services-start
```

The installer validates proxy syntax and JAR hash, refuses occupied native ports,
and preserves earlier private configuration under `before-console-TIMESTAMP`.
The installed artifact is `service-console`; original `service` is retained.
This is a local development artifact, not a newly published 1.0.1 release.
To roll back, stop services, remove the console LaunchAgent, restore the prior
Jena plist/service.properties from that backup and start services. Do not restore
or delete the dataset. The service controller then omits the absent console.

Acceptance on 2026-11-10: 20 native HTTPS checks, 22 native loopback checks
(including rejection of HTTP without loopback and of foreign HTTP origins),
15 controller/installation tests; official UI bytes match the Apache JAR. Local
query, native update/readback/cleanup, denied anonymous/cross-origin requests,
loopback socket bindings and a complete Make stop/status/start cycle pass.
Poetry's launcher was also repaired to use installed Homebrew Python 3.14.8 after
its old interpreter path proved unavailable; application virtualenvs were retained.

## Updating the installed development backend

Run from `OLDAP/oldap-api`:

```sh
make services-plan
make services-update
make services-plan
```

`services-plan` compares the current runtime with the API checkout/Poetry lock,
installed library mode, and reviewed Java/media artifacts in `local-services.json`.
It does not fetch, build, install or restart services. `services-update` prepares a
new Python environment and verifies/pulls the selected artifacts before stopping
anything. The final plan should report `unchanged`; repeating update is then a no-op.
The default selection upgrades API to 1.2.6, oldaplib to locked 1.2.5, Jena service
1.2.5/Fuseki 6.3.0, mediahelper 0.2.17 and SIPI 1.0.3 with the clock-tolerance policy.

Finish ongoing imports/uploads/exports before updating. Media workers are drained
before API/Jena; identity and Jena must be ready before media resumes. Redis,
Docker Desktop, unrelated containers and terminal frontends stay running. Only
previously running media services resume; an absent mobile worker is not enabled.
The macOS administrator dialog authorizes fixed `launchctl debug` commands that
protect native API/identity/Jena shutdown against KeepAlive respawns. The Caddy
console proxy uses its ordinary bounded stop; its executable signature constraint
does not permit the helper program. Unexpected native replacements abort the
update instead of being force-stopped. Passwords are entered
only in the system dialog, never in this command or a log. Cancellation before
this authorization leaves the runtime running. Shutdown timeouts do not force-kill
the database. A rollback may need another system authorization.

Authorization waits at most 300 seconds without waiting for `osascript` teardown:
macOS can leave that process exiting after its privileged commands have completed.
A fresh private shell receipt records the final command status, and successful
arming additionally requires every exact next-spawn override (or its running
sentinel). The receipt file is pre-created by the user with mode 0600 inside a
0700 attempt directory; the privileged shell only writes its content. No
privileged mutation follows that write. Process exit alone never proves success.

An unresolved attempt leaves the pending journal intact and blocks automatic or
explicit recovery **before** stopping media. Do not rerun authorization or edit
that journal manually: its privileged shell could still execute. Once a matching
terminal receipt arrives, the ordinary `rollback` command resolves it before
recovery; a successful receipt also requires all protections to remain present.
A failed shell receipt permits recovery without claiming successful arming.
Without a receipt, operator diagnosis is required. The updater neither kills the
authorization process nor waits indefinitely to reap it. Only a confirmed initial
system-dialog cancellation without any protection changes is treated as safe to
abandon.

The updater preserves `.env.local`, Java properties, local media environment values,
mounts, data, secrets and the existing locked/editable oldaplib installation mode.
It never pulls/merges Git, changes source files, runs data migrations, clears Redis,
prunes images or deploys to Home/production. It detects source/configuration edits
during preparation and refuses to overwrite them. Candidate environments stay at
immutable paths; `.venv` becomes a symlink to the selected environment.

For an unreleased sibling oldaplib checkout, run both plan and update with
`OLDAP_LOCAL_EDITABLE_LIBRARY=1` in the environment. The updater fingerprints
the checkout and installs it in the prepared environment. Subsequent plans
preserve that editable selection.

### If an update fails or is interrupted

Automatic rollback restores previous dependency, Java and media selections.
If recovery cannot finish, the command retains a private pending journal and
blocks ordinary service start/stop/restart. Run:

```sh
make services-rollback
make services-plan
```

The rollback entry point also works if `.venv` switching was interrupted. Private
receipts, logs and previous runtimes are under
`~/Library/Application Support/OLDAP/local-jena/service-updates/`; they may contain
configuration and must not be committed/shared. Do not delete an active candidate
or pending journal. This is runtime-selection rollback, not a Git or database
rollback: preserved editable source changes remain in effect after restart.

### Selecting a future release

Update the explicit distribution/manifest and media image/policy hashes in
`local-services.json`, or pass `LOCAL_SERVICE_SELECTION=/absolute/path/selection.json`.
The Java artifact must match its complete reviewed hash manifest. The local
mediahelper uses an accepted immutable ARM64 image ID plus its acceptance receipt,
not the older public tag that happens to have the same version string. Keep that
accepted image available; the command refuses a missing/unverified candidate.
The SIPI image is pinned by registry digest. API dependencies come from `poetry.lock`,
not unrestricted `poetry update`. Run the plan again before applying a new selection.

Acceptance on 2026-11-26: 77 focused tests, successful real local update and
automatic/explicit recovery, all native readiness endpoints HTTP 200, verified
media versions/policy, and repeated update with unchanged native PIDs and Docker
container IDs/start timestamps. See `local-services-update-results.json`.
For an optional end-to-end smoke test, start the usual local frontend, sign in,
and open the story overview and one existing story; data and images should load.

Local acceptance on 2026-12-07 reproduced the macOS helper teardown hang while
the updated controller completed successfully from its terminal receipt and
verified protections. API/Jena health passed and the subsequent plan was
`unchanged`; Java/media selections were preserved. The private transaction is
`service-updates/20261207T165306Z-3s5zhtav`.
