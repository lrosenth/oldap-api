"""Project-neutral archive placement, content summaries and media link selection."""
from rdflib import Literal, URIRef

from oldaplib.src.archive_policy import ArchivePolicy, canonical_iri
from oldaplib.src.enums.datapermissions import DataPermission
from oldaplib.src.helpers.jena_entailment import CLASS_PATH, schema_dataset
from oldaplib.src.helpers.oldaperror import OldapErrorValue
from oldaplib.src.objectfactory import creator_or_max_perm_block
from oldaplib.src.resource_transaction import resource_query
from oldaplib.src.xsd.iri import Iri

MAX_TARGETS = 500


def placement_status(connection, project: str, body: dict) -> dict:
    """Count readable media and missing assignments in one aggregate query.

    Both targets and media require ordinary read grants (no admin bypass).
    Placement existence includes unreadable archive units, so a hidden unit is
    never mistaken for missing placement; neither its identity nor title leaks.
    Policy supplies all project-specific classes and the semantic parent edge.
    Results are advisory; writes must still enforce authoritative invariants.
    """
    if not isinstance(body, dict) or set(body) != {"targets"}:
        raise OldapErrorValue("Exactly one targets array is required.")
    targets = body["targets"]
    if not isinstance(targets, list) or not 1 <= len(targets) <= MAX_TARGETS:
        raise OldapErrorValue(f"Provide 1–{MAX_TARGETS} targets.")
    for target in targets:
        if (not isinstance(target, dict) or set(target) != {"iri", "kind"}
                or not isinstance(target["iri"], str) or not target["iri"].strip()
                or target["kind"] not in ("entry", "media")):
            raise OldapErrorValue("Each target requires an iri and entry/media kind.")
        Iri(target["iri"], validate=True)
    policy = ArchivePolicy.load(connection, project)
    if not policy.enabled or not policy.publication:
        raise OldapErrorValue("Archive content relationships are not configured.")
    query = placement_status_query(policy, targets)
    rows = resource_query(connection, query)["results"]["bindings"]
    return {"items": [{"iri": row["key"]["value"], "mediaCount": int(row["total"]["value"]),
                       "unassignedCount": int(row["unassigned"]["value"])} for row in rows]}


class _PlacementQuery:
    """Project-scoped SPARQL clauses shared by placement summaries and selection."""

    def __init__(self, policy):
        project = policy.project.projectShortName
        self.graph = f"{project}:data"
        self.user = policy.connection.userIri.toRdf
        self.rdf12 = getattr(policy.connection, "_resource_permissions_rdf12", False) is True
        self.dataset = (schema_dataset(policy.connection, project)
                        + f" FROM NAMED {self.graph} FROM NAMED oldap:admin") if self.rdf12 else ""

    def class_match(self, subject, expected, alias):
        """Match exact types or selected-schema ancestors on non-inferencing Jena."""
        if not self.rdf12:
            return f"GRAPH {self.graph} {{ {subject} a {expected} . }}"
        return (f"GRAPH {self.graph} {{ {subject} a ?{alias} . }} "
                f"FILTER (?{alias} = {expected} || EXISTS {{ ?{alias} {CLASS_PATH} {expected} }})")

    def readable(self, variable, alias):
        """Use bounded direct ACL joins on Jena; DISTINCT counts absorb multiple grants."""
        minimum = DataPermission.DATA_VIEW.numeric.toRdf
        if self.rdf12:
            return f"""GRAPH {self.graph} {{
              {variable} oldap:attachedToRole ?{alias}_role .
              ?{alias}_grant rdf:reifies <<( {variable} oldap:attachedToRole ?{alias}_role )>> ;
                  oldap:hasDataPermission ?{alias}_permission .
            }}
            GRAPH oldap:admin {{
              {self.user} oldap:hasRole ?{alias}_role .
              ?{alias}_permission oldap:permissionValue ?{alias}_value .
              FILTER (?{alias}_value >= {minimum})
            }}"""
        return creator_or_max_perm_block(graph_data=self.graph, resource_iri=variable,
            user_iri=self.user, min_perm=minimum, alias=alias, include_creator=False)


def placement_status_query(policy, targets: list[dict]) -> str:
    """Build an aggregate query with escaped terms and independent ACL aliases."""
    def term(value):
        return URIRef(canonical_iri(policy.context, value)).n3()

    clauses = _PlacementQuery(policy)
    graph = clauses.graph
    values = "\n".join(f'({Literal(t["iri"]).n3()} {term(t["iri"])} {Literal(t["kind"]).n3()})'
                       for t in { (t["iri"], t["kind"]): t for t in targets }.values())
    media_classes = " ".join(term(v) for v in policy.media_classes)
    root_classes = " ".join(term(v) for v in policy.publication["rootClassIris"])
    parent = term(policy.publication["mediaToRootPropertyIri"])
    # Deduplicate candidate media before joining placements. A set-based OPTIONAL
    # placement join avoids repeating a correlated existence scan for each medium.
    # Bind branch inputs inside each UNION arm: BIND cannot depend on an outer
    # solution when that arm is evaluated independently by the SPARQL engine.
    entries = " ".join(term(t["iri"]) for t in targets if t["kind"] == "entry")
    media = " ".join(f'({term(t["iri"])} {term(t["iri"])})'
                     for t in targets if t["kind"] == "media")
    return policy.context.sparql_context + f"""
SELECT ?key (COUNT(DISTINCT ?media) AS ?total) (COUNT(DISTINCT ?free) AS ?unassigned)
{clauses.dataset}
WHERE {{
  VALUES (?key ?target ?kind) {{ {values} }}
  {clauses.readable('?target', 'targetAccess')}
  OPTIONAL {{
    {{ SELECT DISTINCT ?target ?kind ?media WHERE {{
    {{ VALUES ?kind {{ "entry" }} VALUES ?target {{ {entries} }}
       VALUES ?rootClass {{ {root_classes} }}
       {clauses.class_match('?target', '?rootClass', 'rootType')}
       GRAPH {graph} {{ ?media {parent} ?target . }}
    }} UNION {{ VALUES ?kind {{ "media" }} VALUES (?target ?media) {{ {media} }} }}
    VALUES ?mediaClass {{ {media_classes} }}
    {clauses.class_match("?media", "?mediaClass", "mediaType")}
    {clauses.readable('?media', 'mediaAccess')}
    }} }}
    OPTIONAL {{
      GRAPH {graph} {{ ?unit shared:hasMediaObject ?media . }}
      {clauses.class_match('?unit', 'shared:ArchiveUnit', 'unitType')}
    }}
    BIND(IF(BOUND(?unit), ?notUnassigned, ?media) AS ?free)
  }}
}} GROUP BY ?key
"""


def media_placement_units_query(policy: ArchivePolicy) -> str:
    """Match factory.read visibility and the transform's additional DATA_UPDATE check.

    A creator or resource administrator can update a readable unit, but neither
    can bypass the role-based factory read. Use only asserted grants for both.
    """
    project = policy.project.projectShortName
    graph = f"{project}:data"
    user = policy.connection.userIri.toRdf
    rdf12 = getattr(policy.connection, "_resource_permissions_rdf12", False) is True
    dataset = (schema_dataset(policy.connection, project)
               + f" FROM NAMED {graph} FROM NAMED oldap:admin") if rdf12 else ""
    unit_type = (f"GRAPH {graph} {{ ?unit a ?type }} "
                 f"FILTER (?type = shared:ArchiveUnit || EXISTS {{ ?type {CLASS_PATH} shared:ArchiveUnit }})"
                 if rdf12 else f"GRAPH {graph} {{ ?unit a shared:ArchiveUnit }}")
    grant = ("?grant rdf:reifies <<( ?unit oldap:attachedToRole ?role )>> ;"
             if rdf12 else "<<?unit oldap:attachedToRole ?role>>")
    writable = ("true" if policy.is_admin() else
                f"?value >= {DataPermission.DATA_UPDATE.numeric.toRdf} || "
                f"EXISTS {{ GRAPH {graph} {{ ?unit oldap:createdBy {user} }} }}")
    return policy.context.sparql_context + f"""
SELECT DISTINCT ?unit ?parent ?name ?identifier ?level ?position ?writable
{dataset}
WHERE {{
  {unit_type}
  GRAPH {graph} {{
    ?unit oldap:attachedToRole ?role .
    {grant} oldap:hasDataPermission ?permission .
  }}
  GRAPH oldap:admin {{
    {user} oldap:hasRole ?role .
    ?permission oldap:permissionValue ?value .
    FILTER (?value >= {DataPermission.DATA_VIEW.numeric.toRdf})
  }}
  BIND(({writable}) AS ?writable)
  OPTIONAL {{ GRAPH {graph} {{ ?unit shared:parentArchiveUnit ?parent }} }}
  OPTIONAL {{ GRAPH {graph} {{ ?unit schema:name ?name }} }}
  OPTIONAL {{ GRAPH {graph} {{ ?unit schema:identifier ?identifier }} }}
  OPTIONAL {{ GRAPH {graph} {{ ?unit shared:archiveLevel ?level }} }}
  OPTIONAL {{ GRAPH {graph} {{ ?unit schema:position ?position }} }}
}}
"""


def media_placement_units(connection, project: str) -> dict:
    """Return destinations plus readable paths, never disclosing hidden parent IRIs."""
    policy = ArchivePolicy.load(connection, project)
    if not policy.enabled:
        raise OldapErrorValue("Archive policy is not enabled.")
    rows = resource_query(connection, media_placement_units_query(policy))["results"]["bindings"]
    nodes = {}
    parent_key = "shared:parentArchiveUnit"
    for row in rows:
        iri = row["unit"]["value"]
        node = nodes.setdefault(iri, {"iri": iri, "canAttachMedia": False})
        # Multiple active roles can grant different levels on the same unit.
        if row["writable"]["value"] in ("true", "1"):
            node["canAttachMedia"] = True
        for field, key in (("parent", parent_key), ("identifier", "schema:identifier"),
                           ("position", "schema:position")):
            if field in row:
                node[key] = row[field]["value"]
        if "level" in row:
            level = row["level"]["value"]
            node["shared:archiveLevel"] = str(policy.context.iri2qname(level) or level)
        if "name" in row:
            name = row["name"]["value"]
            if language := row["name"].get("xml:lang"):
                name += f"@{language}"
            names = node.setdefault("schema:name", [])
            if name not in names:
                names.append(name)

    # Walk each edge at most once. A missing/unreadable parent starts a new root.
    included = set()
    for iri, node in nodes.items():
        if not node["canAttachMedia"]:
            continue
        while iri not in included:
            included.add(iri)
            parent = nodes[iri].get(parent_key)
            if parent not in nodes:
                nodes[iri].pop(parent_key, None)
                break
            iri = parent
    return {"items": [node for iri, node in nodes.items() if iri in included]}


def _readable_tree(policy, clauses, selected):
    """Find the selected unit's connected component without traversing hidden parents.

    SPARQL property paths alone would also cross unreadable intermediate units.
    Fetch only readable edges, then traverse in both directions with cycle protection.
    """
    query = policy.context.sparql_context + f"""
SELECT DISTINCT ?unit ?parent
{clauses.dataset}
WHERE {{
  {clauses.class_match('?unit', 'shared:ArchiveUnit', 'unitType')}
  {clauses.readable('?unit', 'unitAccess')}
  OPTIONAL {{ GRAPH {clauses.graph} {{ ?unit shared:parentArchiveUnit ?parent }} }}
}}
"""
    rows = resource_query(policy.connection, query)["results"]["bindings"]
    adjacent = {row["unit"]["value"]: set() for row in rows}
    if selected not in adjacent:
        return set()
    for row in rows:
        unit = row["unit"]["value"]
        parent = row.get("parent", {}).get("value")
        if parent in adjacent:
            adjacent[unit].add(parent)
            adjacent[parent].add(unit)
    seen = set()
    pending = [selected]
    while pending:
        unit = pending.pop()
        if unit not in seen:
            seen.add(unit)
            pending.extend(adjacent[unit] - seen)
    return seen


def _link_targets_query(policy, clauses, roots, units, search, offset, limit):
    """Page distinct readable roots before fetching all translations of each name."""
    graph = clauses.graph
    root_terms = " ".join(URIRef(iri).n3() for iri in roots)
    scope = ""
    if units is not None:
        unit_terms = " ".join(URIRef(iri).n3() for iri in sorted(units))
        media_terms = " ".join(URIRef(iri).n3() for iri in policy.media_classes)
        relation = URIRef(policy.publication["mediaToRootPropertyIri"]).n3()
        scope = f"""
      VALUES ?unit {{ {unit_terms} }}
      GRAPH {graph} {{ ?unit shared:hasMediaObject ?media . ?media {relation} ?target . }}
      {clauses.readable('?unit', 'unitAccess')}
      VALUES ?mediaClass {{ {media_terms} }}
      {clauses.class_match('?media', '?mediaClass', 'mediaType')}
      {clauses.readable('?media', 'mediaAccess')}"""
    match = ""
    if search:
        needle = Literal(search).n3()
        # An identifier match must not duplicate entries or suppress translations.
        match = f"""
      FILTER (CONTAINS(LCASE(STR(?title)), LCASE({needle})) || EXISTS {{
        GRAPH {graph} {{ ?target schema:identifier ?identifier }}
        FILTER (CONTAINS(LCASE(STR(?identifier)), LCASE({needle})))
      }})"""
    return policy.context.sparql_context + f"""
SELECT DISTINCT ?target ?kind ?sortName ?name
{clauses.dataset}
WHERE {{
  {{
    SELECT ?target (MIN(STR(?rootClass)) AS ?kind)
           (MIN(LCASE(COALESCE(STR(?title), STR(?target)))) AS ?sortName)
    WHERE {{
      {scope}
      VALUES ?rootClass {{ {root_terms} }}
      {clauses.class_match('?target', '?rootClass', 'targetType')}
      {clauses.readable('?target', 'targetAccess')}
      OPTIONAL {{ GRAPH {graph} {{ ?target schema:name ?title }} }}
      {match}
    }}
    GROUP BY ?target
    ORDER BY ?sortName STR(?target)
    LIMIT {limit + 1} OFFSET {offset}
  }}
  OPTIONAL {{ GRAPH {graph} {{ ?target schema:name ?name }} }}
}}
ORDER BY ?sortName STR(?target) LANG(?name) STR(?name)
"""


def media_link_targets(connection, project, *, archive_unit=None, root_class=None,
                       search="", offset=0, limit=25):
    """Return one page of configured publication roots with ordinary read access.

    Omission alone selects all archives, including roots with no linked media.
    Unknown or inaccessible units must never broaden the search.
    """
    if not (0 <= offset <= 2147483647 and 1 <= limit <= 100 and len(search) <= 200):
        raise OldapErrorValue("Invalid search length, limit or offset.")
    policy = ArchivePolicy.load(connection, project)
    if not policy.enabled or not policy.publication:
        raise OldapErrorValue("Archive content relationships are not configured.")
    roots = policy.publication["rootClassIris"]
    try:
        if root_class is not None:
            root = canonical_iri(policy.context, root_class)
            if root not in roots:
                raise OldapErrorValue("Unsupported archive root class.")
            roots = [root]
        if archive_unit is not None:
            archive_unit = canonical_iri(policy.context, archive_unit)
    except KeyError as error:
        raise OldapErrorValue("Unknown IRI prefix.") from error

    clauses = _PlacementQuery(policy)
    units = None
    if archive_unit is not None:
        units = _readable_tree(policy, clauses, archive_unit)
        if not units:
            return {"items": [], "hasMore": False}
    query = _link_targets_query(policy, clauses, roots, units, search.strip(), offset, limit)
    rows = resource_query(connection, query)["results"]["bindings"]
    classes = {iri: str(policy.context.iri2qname(iri)) for iri in roots}
    entries = {}
    for row in rows:
        iri = row["target"]["value"]
        item = entries.setdefault(iri, {"iri": iri, "rootClassIri": classes[row["kind"]["value"]],
                                        "schema:name": []})
        if "name" in row:
            name = row["name"]["value"]
            if lang := row["name"].get("xml:lang"):
                name += f"@{lang}"
            item["schema:name"].append(name)
    return {"items": list(entries.values())[:limit], "hasMore": len(entries) > limit}
