# Archive placement summaries

`POST /archive/{project}/placement-status` takes `targets`, a list of 1–500
objects with `iri` and `kind` (`entry` or `media`). It returns `items` with the
original `iri`, `mediaCount`, and `unassignedCount`. Hidden targets are omitted.
The endpoint is authenticated, read-only and sends `Cache-Control: no-store`.

One aggregate query handles each batch, using COUNT(DISTINCT) so multiple role
or class matches do not inflate counts. Entry targets expand through the
server-configured publication `mediaToRootPropertyIri`; media targets refer to
themselves. Configured root/media classes restrict matches. There are no
project-specific namespaces or caller-supplied relation predicates in the service.

Target and media visibility use ordinary role read grants, not an admin bypass.
Placement existence checks all ArchiveUnits in the same project, including
unreadable ones, but never returns hidden unit identifiers or labels. This keeps
readable media in hidden destinations from being offered as unassigned.
Zero counts mean no readable matching media, not proof of global emptiness.

Counts are advisory snapshots. Clients must recheck before writing and retain
server-side mutation validation. The FasnachtsPage uses summaries for card
checkboxes, page/all-result selection and dialog verification. Failures disable
selection and offer a retry; existing assignments are never silently moved.

Deploy this API before the updated frontend. Existing policy configuration is
reused; no ontology migration or oldaplib release is required. SALSAH-2 can use
the same endpoint for its generic content workflows.

## Media capture

Both GET routes below require authentication and send `Cache-Control: no-store`.
They use existing project policy and do not modify data.

- `/archive/{project}/media-placement-units` lists readable destinations with
  effective update access and their readable ancestors. Only rows with
  `canAttachMedia: true` are selectable. Saving rechecks current permissions.
- `/archive/{project}/media-link-targets` lists readable publication roots
  that may be linked to a medium. It requires an enabled archive policy with
  configured publication relationships.

Pass `archiveUnitIri` to search the whole readable archive containing that unit.
The service follows parent and child edges between readable units only.
An entry must have at least one readable catalogued medium placed in this
tree and linked by the configured `mediaToRootPropertyIri`. A shared entry
may therefore appear in multiple archives. Unknown or unreadable units
return no matches. To include all readable entries, even those without
media, explicitly omit `archiveUnitIri`.

Optional `rootClassIri` accepts a configured publication root class (QName
or absolute IRI). Optional `q` matches a case-insensitive substring of any
name or identifier (up to 200 search characters). Results are grouped by entry before
paging, ordered by matching name then IRI. The zero-based `offset` defaults
to 0 and `limit` to 25 (1–100). Each item contains `iri`, the configured
`rootClassIri` QName and all available `schema:name` translations. Advance
by the number of items only if `hasMore` is true. See
[the API contract](../API-def/oldap-api.yaml) for validation and responses.
