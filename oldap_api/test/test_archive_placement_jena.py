"""Execute placement summaries on an owned in-memory Jena server; never use live data.

Set PLACEMENT_TEST_JENA_JAR and optionally PLACEMENT_TEST_JAVA to enable.
"""
import os
from pathlib import Path
import socket
import subprocess
import time
from types import SimpleNamespace

import pytest
import requests
from oldaplib.src.helpers.context import Context
from oldaplib.src.xsd.iri import Iri
from oldap_api.archive_placement import placement_status_query


@pytest.fixture
def endpoint(tmp_path):
    jar = os.environ.get("PLACEMENT_TEST_JENA_JAR")
    if not jar:
        pytest.skip("Set PLACEMENT_TEST_JENA_JAR for isolated Jena acceptance")
    assert Path(jar).is_file()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}/placement"
    with (tmp_path / "jena.log").open("w") as log:
        process = subprocess.Popen([os.environ.get("PLACEMENT_TEST_JAVA", "java"),
            "-Xmx256m", "-jar", jar, "--localhost", f"--port={port}",
            "--mem", "--update", "/placement"], cwd=tmp_path, stdout=log, stderr=log,
            env={**os.environ, "FUSEKI_BASE": str(tmp_path / "server")})
        try:
            for _ in range(100):
                assert process.poll() is None, "Owned Jena exited"
                try:
                    if requests.get(url + "/query", params={"query": "ASK {}"}, timeout=1).ok:
                        break
                except requests.ConnectionError:
                    pass
                time.sleep(.1)
            else:
                pytest.fail("Owned Jena did not start")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def test_real_jena_counts_permissions_inheritance_and_hidden_placements(endpoint):
    context = Context(name="PLACEMENT_JENA_TEST")
    context["museum"] = "https://museum.example/"
    policy = SimpleNamespace(context=context,
        connection=SimpleNamespace(userIri=Iri("urn:test:actor"), _resource_permissions_rdf12=True),
        project=SimpleNamespace(projectShortName="museum"),
        media_classes=("https://museum.example/Media",),
        publication={"rootClassIris": ["https://museum.example/Object"],
                     "mediaToRootPropertyIri": "https://museum.example/represents"})
    data = '''GRAPH museum:onto {
      museum:Event rdfs:subClassOf museum:Object .
      museum:Image rdfs:subClassOf museum:Media .
      museum:Folder rdfs:subClassOf shared:ArchiveUnit .
    }
    GRAPH museum:data {
      museum:event a museum:Event . museum:empty a museum:Object . museum:album a museum:Object .
      museum:free a museum:Image ; museum:represents museum:event .
      museum:placed a museum:Media ; museum:represents museum:event .
      museum:restricted a museum:Media ; museum:represents museum:event .
      museum:orphan a museum:Media ; museum:represents museum:event .
      museum:hiddenFolder a museum:Folder ; shared:hasMediaObject museum:placed .
    }
    GRAPH oldap:admin {
      <urn:test:actor> oldap:hasRole museum:reader .
      oldap:DATA_VIEW oldap:permissionValue 2 .
      oldap:DATA_RESTRICTED oldap:permissionValue 1 .
    }'''
    for name in ("event", "empty", "album", "free", "placed", "restricted", "orphan"):
        permission = "DATA_RESTRICTED" if name == "restricted" else "DATA_VIEW"
        membership = f"museum:{name} oldap:attachedToRole museum:reader ." if name != "orphan" else ""
        data += f'''GRAPH museum:data {{ {membership}
          museum:grant_{name} rdf:reifies <<( museum:{name} oldap:attachedToRole museum:reader )>> ;
            oldap:hasDataPermission oldap:{permission} . }}'''
    # Album-sized batches and duplicate grants must not multiply either count.
    for index in range(255):
        data += f"""GRAPH museum:data {{
          museum:page{index} a museum:Image ; museum:represents museum:album ;
            oldap:attachedToRole museum:reader .
          museum:pageGrant{index} rdf:reifies <<( museum:page{index} oldap:attachedToRole museum:reader )>> ;
            oldap:hasDataPermission oldap:DATA_VIEW .
          museum:duplicateGrant{index} rdf:reifies <<( museum:page{index} oldap:attachedToRole museum:reader )>> ;
            oldap:hasDataPermission oldap:DATA_VIEW .
        }}"""
    response = requests.post(endpoint + "/update", data={"update": context.sparql_context + "INSERT DATA {" + data + "}"}, timeout=10)
    response.raise_for_status()

    def counts(targets):
        query = placement_status_query(policy, [{"iri": "museum:" + name, "kind": kind} for name, kind in targets])
        response = requests.post(endpoint + "/query", data={"query": query}, headers={"Accept": "application/sparql-results+json"}, timeout=10)
        response.raise_for_status()
        return {row["key"]["value"]: (int(row["total"]["value"]), int(row["unassigned"]["value"]))
                for row in response.json()["results"]["bindings"]}

    assert counts([("event", "entry"), ("empty", "entry")]) == {"museum:event": (2, 1), "museum:empty": (0, 0)}
    assert counts([("free", "media"), ("placed", "media"), ("restricted", "media"), ("orphan", "media")]) == {
        "museum:free": (1, 1), "museum:placed": (1, 0)}
    assert counts([("event", "entry"), ("free", "media")]) == {"museum:event": (2, 1), "museum:free": (1, 1)}

    assert counts([("album", "entry"), ("event", "entry"), ("placed", "media")]) == {
        "museum:album": (255, 255), "museum:event": (2, 1), "museum:placed": (1, 0)}


def test_media_destinations_follow_read_and_transform_permissions(endpoint, monkeypatch):
    """Use actual RDF 1.2 role grants, including multi-role and hidden parents."""
    from oldap_api import archive_placement as service

    context = Context(name="PLACEMENT_UNITS_JENA_TEST")
    context["museum"] = "https://museum.example/"
    policy = SimpleNamespace(context=context, enabled=True, is_admin=lambda: False,
        connection=SimpleNamespace(userIri=Iri("urn:test:actor"), _resource_permissions_rdf12=True),
        project=SimpleNamespace(projectShortName="museum"))
    data = """GRAPH museum:onto { museum:Folder rdfs:subClassOf shared:ArchiveUnit }
    GRAPH oldap:admin {
      <urn:test:actor> oldap:hasRole museum:reader, museum:writer .
      oldap:DATA_VIEW oldap:permissionValue 2 .
      oldap:DATA_UPDATE oldap:permissionValue 4 .
    }
    GRAPH museum:data {
      museum:child shared:parentArchiveUnit museum:root ; schema:name "Titel"@de, "Title"@en ;
        shared:archiveLevel shared:File ; schema:position 1 .
      museum:detached shared:parentArchiveUnit museum:hidden .
      museum:created oldap:createdBy <urn:test:actor> .
      museum:hidden oldap:createdBy <urn:test:actor> .
    }"""
    for name in ("root", "child", "other", "created", "hidden", "detached"):
        role = "outsider" if name == "hidden" else "reader"
        data += f"""GRAPH museum:data {{
          museum:{name} a museum:Folder ; oldap:attachedToRole museum:{role} .
          museum:grant_{name} rdf:reifies <<( museum:{name} oldap:attachedToRole museum:{role} )>> ;
            oldap:hasDataPermission oldap:DATA_VIEW .
        }}"""
        if name in ("child", "detached"):
            data += f"""GRAPH museum:data {{
              museum:{name} oldap:attachedToRole museum:writer .
              museum:write_{name} rdf:reifies <<( museum:{name} oldap:attachedToRole museum:writer )>> ;
                oldap:hasDataPermission oldap:DATA_UPDATE .
            }}"""
    requests.post(endpoint + "/update", data={"update": context.sparql_context +
                  "INSERT DATA {" + data + "}"}, timeout=10).raise_for_status()

    def query(connection, sparql):
        response = requests.post(endpoint + "/query", data={"query": sparql},
            headers={"Accept": "application/sparql-results+json"}, timeout=10)
        response.raise_for_status()
        return response.json()

    monkeypatch.setattr(service.ArchivePolicy, "load", lambda *args: policy)
    monkeypatch.setattr(service, "resource_query", query)

    def units():
        items = service.media_placement_units(policy.connection, "museum")["items"]
        return {item["iri"].split("/")[-1]: item for item in items}

    result = units()
    assert set(result) == {"root", "child", "created", "detached"}
    assert not result["root"]["canAttachMedia"]
    assert result["child"]["canAttachMedia"] and result["created"]["canAttachMedia"]
    assert result["child"]["shared:parentArchiveUnit"] == result["root"]["iri"]
    assert set(result["child"]["schema:name"]) == {"Titel@de", "Title@en"}
    assert result["child"]["shared:archiveLevel"] == "shared:File"
    assert result["child"]["schema:position"] == "1"
    assert "shared:parentArchiveUnit" not in result["detached"]
    policy.is_admin = lambda: True
    admin = units()
    assert set(admin) == set(result) | {"other"}
    assert all(unit["canAttachMedia"] for unit in admin.values())


def test_media_link_scope_and_paging(endpoint, monkeypatch):
    """An archive spans readable siblings, but cannot cross a hidden unit."""
    from oldap_api import archive_placement as service

    context = Context(name="LINK_TARGETS_JENA_TEST")
    base = "https://museum.example/"
    context["museum"] = base
    policy = SimpleNamespace(context=context, enabled=True,
        connection=SimpleNamespace(userIri=Iri("urn:test:actor"), _resource_permissions_rdf12=True),
        project=SimpleNamespace(projectShortName="museum"), media_classes=(base + "Media",),
        publication={"rootClassIris": [base + "Object", base + "Event"],
                     "mediaToRootPropertyIri": base + "represents"})
    data = """GRAPH museum:onto {
        museum:Folder rdfs:subClassOf shared:ArchiveUnit .
        museum:Image rdfs:subClassOf museum:Media .
        museum:Book rdfs:subClassOf museum:Object .
    }
    GRAPH oldap:admin {
        <urn:test:actor> oldap:hasRole museum:reader .
        oldap:DATA_VIEW oldap:permissionValue 2 .
    }
    GRAPH museum:data {
        museum:root a museum:Folder .
        museum:chosen a museum:Folder ; shared:parentArchiveUnit museum:root .
        museum:sibling a museum:Folder ; shared:parentArchiveUnit museum:root ;
            shared:hasMediaObject museum:one, museum:two, museum:privateImage .
        museum:privateFolder a museum:Folder ; shared:parentArchiveUnit museum:root .
        museum:below a museum:Folder ; shared:parentArchiveUnit museum:privateFolder ;
            shared:hasMediaObject museum:three .
        museum:other a museum:Folder ; shared:hasMediaObject museum:four .
        museum:one a museum:Image ; museum:represents museum:book, museum:event, museum:privateTarget .
        museum:two a museum:Image ; museum:represents museum:book .
        museum:three a museum:Image ; museum:represents museum:detached .
        museum:four a museum:Image ; museum:represents museum:elsewhere, museum:event .
        museum:privateImage a museum:Image ; museum:represents museum:restricted .
        museum:book a museum:Book ; schema:name "Alpha"@de, "Zebra"@en ; schema:identifier "OLD-42a", "OLD-42b" .
        museum:event a museum:Event ; schema:name "Alpha"@de .
        museum:privateTarget a museum:Event ; schema:name "Invisible"@en .
        museum:elsewhere a museum:Object ; schema:name "Other"@en .
        museum:new a museum:Object ; schema:name "Unplaced"@en .
        museum:detached a museum:Object ; schema:name "Detached"@en .
        museum:restricted a museum:Object ; schema:name "Restricted"@en .
    }"""
    for name in ("root", "chosen", "sibling", "below", "other", "one", "two", "three",
                 "four", "book", "event", "elsewhere", "new", "detached", "restricted"):
        data += f"""GRAPH museum:data {{
          museum:{name} oldap:attachedToRole museum:reader .
          museum:grant_{name} rdf:reifies <<( museum:{name} oldap:attachedToRole museum:reader )>> ;
            oldap:hasDataPermission oldap:DATA_VIEW .
        }}"""
    requests.post(endpoint + "/update", data={"update": context.sparql_context +
                  "INSERT DATA {" + data + "}"}, timeout=10).raise_for_status()

    def query(connection, sparql):
        response = requests.post(endpoint + "/query", data={"query": sparql},
            headers={"Accept": "application/sparql-results+json"}, timeout=10)
        response.raise_for_status()
        return response.json()

    monkeypatch.setattr(service.ArchivePolicy, "load", lambda *args: policy)
    monkeypatch.setattr(service, "resource_query", query)

    def page(unit="museum:chosen", **kwargs):
        return service.media_link_targets(policy.connection, "museum", archive_unit=unit, **kwargs)

    def names(result):
        return [item["iri"].removeprefix(base) for item in result["items"]]

    assert names(page()) == ["book", "event"]
    assert names(page(base + "other")) == ["event", "elsewhere"]
    assert names(page("museum:below")) == ["detached"]
    assert names(page("museum:privateFolder")) == names(page("museum:missing")) == []
    assert names(page(None)) == ["book", "event", "detached", "elsewhere", "restricted", "new"]
    assert names(page(search='a"b')) == []
    assert names(page(root_class="museum:Event")) == ["event"]
    book = {"iri": base + "book", "rootClassIri": "museum:Object", "schema:name": ["Alpha@de", "Zebra@en"]}
    assert page(search="eBR") == {"items": [book], "hasMore": False}
    assert page(search="ld-42", limit=1) == {"items": [book], "hasMore": False}
    assert names(page("museum:other", search="ld-42")) == []
    assert page(limit=1) == {"items": [book], "hasMore": True}
    last = page(limit=1, offset=1)
    assert names(last) == ["event"] and not last["hasMore"]
    assert last["items"][0]["rootClassIri"] == "museum:Event"
