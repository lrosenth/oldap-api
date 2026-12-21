# Project-configured publication API

Authenticated, no-store endpoints under `/archive/{project}/publication`:

- GET `capabilities` (optional `resourceIri`): configured feature/role availability;
  resource-specific checks restrict the UI to configured classes.
- POST `preview`: `{resourceIri, permission}`. Only DATA_VIEW/DATA_RESTRICTED.
  Returns root, revision and affected resource IRIs/effective public permissions.
- POST `apply`: same body plus `revision`, with UUID `Idempotency-Key` header.
  Commits the complete reviewed set and actor-scoped receipt atomically.
- GET `operations/{operationId}`: owner-scoped confirmed result, rechecking current
  publisher membership and visibility; 404 is not proof that an in-flight call failed.

The service in oldaplib resolves classes, roles, status and media-to-root relation
from `projects.<project>.publication` in OLDAP_ARCHIVE_POLICY_FILE. No project names
or vocabularies are embedded in backend code. Public schema: API-def/oldap-api.yaml.
Existing metadata/create/transform and CaptureApp contracts are unchanged; opted-in
publication status and public ACL changes are protected against generic CRUD bypass.

Matching oldaplib is mandatory before enabling the policy. Stage compatible API,
frontends and all direct-library writers before opt-in. The 0.7.18 published library
does not provide the new service. See the sibling FasnachtsPage
`docs/permissions/archive-roles.md` for role semantics and coordinated release steps.
No policy activation or ontology migration accompanies this source change.

## Cataloguing a library image

POST `/archive/{project}/catalogue-image/{instiri}` with the source IRI as a URL-encoded
path parameter. Supply `archiveUnitIri`, `expectedModificationDate` from the source read,
`expectedSourceClass`, `targetClass`, an unpublished `draftStatus` IRI and editable
`properties` keyed by QName. The service returns `{iri, resourceClass}` after commit.
It checks editor and resource permissions, retains existing public visibility through
the publication command, and rejects stale or incompatible transfers. The same image
can be catalogued once. After a lost response, reload the source by IRI to check its class.

## GLB and prepared SPZ models

Upload one self-contained model through the media server with an explicit
`targetFormat` of `GLB` or `SPZ`. For staging specify
`resourceClass=shared:StagingMediaObject`, project ID and authorized staging area
and folder IRIs. For class searches request `dcterms:type` and
`shared:originalMimeType` in `includeProperties`. Identify models by
`dcmitype:Dataset` together with `model/gltf-binary` for GLB or the private
`model/x.oldap.spz` for SPZ. Use `web.glb` or `web.spz` respectively.
The independent SPZ upload gate defaults to off. HTTP assets have no
IIIF delivery projection. Resolve them through `GET /data/mediaobject/id/{id}`
or `GET /data/mediaobject/iri/{iri}` with the IRI encoded as one path segment.
Use the returned asset token for private delivery. Keep API credentials out
of asset URLs.

Transform the staging resource in place with `preserveClass=shared:MediaObject`
and link the archive unit via `shared:hasMediaObject`. In Fasnacht the target
is `fasnacht:ArchiveMediaObject`. The draft stays private until publication.
Use the ordinary publication and return preview/apply operations. Return
removes the unit link and restores folder placement. New public lookups and
anonymous asset requests then return 404. Previously issued asset tokens can
still work until their configured expiry. Both ZIP exports preserve the
original bytes. Model ZIP import and image catalogue commands remain unsupported
for models.

Direct uploads use `fasnacht:ArchiveMediaObject`, a matching storage path,
private archive grants, a language-tagged name, provider, rights and draft
status. Each representation has its own IRI and asset ID. Publishing one
record grants no access to a second record, even for the same file.
Model, original and JPEG previews use the same grant. Only discard from
staging after checking both asset ID and expected resource IRI.

### Isolated acceptance

Run from oldap-api with the sibling oldaplib, oldap-tools, oldap-setup and
oldap-mediaserver checkouts, their local dependencies (including the Node
validator), Java, redis-server and Caddy installed. Supply a local test model
up to 32 MiB. The probe creates disposable services and uses a six-second
media token lifetime to check expiry.

```sh
PYTHONPATH="$PWD" .venv/bin/python tools/migration/probe_api_jena.py \
  --java "$(command -v java)" \
  --jar "$PWD/../oldaplib/dist/jena-service-1.2.6/lib/fuseki-server.jar" \
  --java-heap-mb 1024 --output "$(mktemp -d)/probe" \
  --glb /absolute/path/to/approved-model.glb
```

Replace the final option with `--spz` for a generated ring and wave or
`--spz /absolute/path/to/model.spz` for two independent uploads of one
approved capture. Use a fresh output directory each time. The probe enables
SPZ only in its own media process. It checks private staging, both original
ZIP exports, archive transformation, direct upload, publication, exact
origin and range headers via Caddy, withdrawal and guarded disposal.
The API, identity verifier, Jena, Redis, helper and export worker use temporary
local state. No production data, VPN or preconfigured login is required.

Inspect `results.json` for the checks. Keep the output directory private
and remove it after review. It contains model copies, ZIPs and credential logs.

On 2026-12-21 the synthetic SPZ run and the Piccolo C run each passed
138 checks on independent Fasnacht fixtures. The Piccolo GLB regression
passed 57 checks. Search returned the correct type and MIME, with only the
independently published record visible after its sibling was returned.
No runtime API or ontology changes were required.
