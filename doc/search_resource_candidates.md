# Candidate-restricted structured search

Both POST structured-search routes accept optional `resourceIris`:

```http
POST /data/search/demo/class/demo:Record
Authorization: Bearer <token>
Content-Type: application/json
Accept: application/json; dating=structured
```

```json
{
  "resourceIris": ["demo:first", "https://example.org/second"],
  "includeProperties": ["schema:name"],
  "sortBy": ["schema:name|asc"],
  "limit": 48,
  "offset": 0
}
```

This narrows root candidates before ordinary permission/filter checks, counting,
sorting and paging. A preceding index read never authorizes later results.
Structured dates and annotations are still expanded only for the returned page.
`countOnly: true` returns the total readable matching candidate count, ignoring
`limit` and `offset` as usual.

- Omitted: existing unrestricted search behavior.
- Empty array: no matches; never interpreted as unrestricted.
- Null, non-array, invalid/unsafe identifiers or more than 10,000 entries: HTTP 400.
- Duplicate IRIs: accepted and deduplicated. Input order is not result order.
- GET and legacy fulltext routes: unsupported; use POST `/data/search`.
- The project route may use `resourceIris` without a class restriction.

The API and library checkouts must be used together: validation delegates to
`oldaplib.src.objectfactory.normalize_search_resource_iris`. The explicit
candidate set complements existing filters; no raw SPARQL is accepted by HTTP.

Isolated parser coverage: `oldap_api/test/test_search_resource_iris_unit.py`.
The library's `test_search_resource_iris.py` verifies query placement and preserved
ACL clauses. Local implementation only; no version bump, service activation,
Home/Production deployment or package publication accompanies this contract.

Real Jena authorization/count/page acceptance also passes through the Flask POST
route in the sibling library's `test_search_resource_iris_native.py`, using its
owned socket-free temporary TDB fixture. Receipt:
`../oldaplib/docs/search-resource-candidates-acceptance.json`. No configured local
or remote database is used.

The coordinated frontend is now locally verified and the native API-only restart
has activated the editable checkouts. No Home/Production service or data changed.
See `../../FasnachtsPage/docs/archive-overview-paging.md` for integration and timing.
