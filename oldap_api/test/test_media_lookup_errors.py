"""Media lookup HTTP contracts without GraphDB or authentication side effects."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from flask import Flask

from oldap_api.views import instance_views as views
from oldaplib.src import objectfactory
from oldaplib.src.dtypes.namespaceiri import NamespaceIRI
from oldaplib.src.helpers import jena_media
from oldaplib.src.helpers.context import Context
from oldaplib.src.helpers.oldaperror import (
    OldapErrorConfiguration,
    OldapErrorNotFound,
    OldapErrorValue,
)
from oldaplib.src.xsd.iri import Iri
from oldaplib.src.xsd.xsd_qname import Xsd_QName


@pytest.mark.parametrize(
    "endpoint,lookup",
    [
        ("/mediaobject/id/missing", "get_media_object_by_id"),
        ("/mediaobject/iri/urn:uuid:missing", "get_media_object_by_iri"),
    ],
)
@pytest.mark.parametrize(
    "error,result,expected",
    [
        (OldapErrorNotFound("internal lookup details"), None, 404),
        (None, None, 404),
        (OldapErrorValue("invalid request"), None, 400),
        (OldapErrorConfiguration("service unavailable"), None, 503),
        (None, {"iri": "urn:uuid:present"}, 200),
    ],
)
def test_media_lookup_status(monkeypatch, endpoint, lookup, error, result, expected):
    """Only missing results map to 404; successful metadata still uses its serializer."""
    app = Flask(__name__)
    app.register_blueprint(views.instance_bp)
    # Exercise Flask routing/response conversion independently of JWT verification.
    for name in ("media_object_by_id", "media_object_by_iri"):
        app.view_functions["instance." + name] = getattr(views, name).__wrapped__
    monkeypatch.setattr(views, "authenticated_connection", lambda: object())
    resolver = Mock(side_effect=error, return_value=result)
    monkeypatch.setattr(views.ResourceInstance, lookup, resolver)
    serializer = Mock(return_value={"serialized": True})
    monkeypatch.setattr(views, "media_object_json_response", serializer)
    response = app.test_client().get("/data" + endpoint)
    assert response.status_code == expected
    resolver.assert_called_once()
    if expected == 404:
        assert response.json == {"message": "MediaObject not found"}
    if expected == 200:
        serializer.assert_called_once_with(result)
        assert response.json == {"serialized": True}
    else:
        serializer.assert_not_called()


@pytest.mark.parametrize("by_id", [True, False], ids=["asset-id", "media-iri"])
@pytest.mark.parametrize(
    "mime, extension",
    [("model/gltf-binary", "glb"), ("model/x.oldap.spz", "spz")],
)
def test_model_lookup_preserves_dataset_and_http_identity(
    monkeypatch, by_id, mime, extension
):
    """Run both OLDAP lookup serializers over the same authorized RDF rows."""

    app = Flask(__name__)
    app.register_blueprint(views.instance_bp)
    name = "media_object_by_id" if by_id else "media_object_by_iri"
    app.view_functions["instance." + name] = getattr(views, name).__wrapped__
    con = SimpleNamespace(
        context_name="MODEL_LOOKUP",
        _resource_permissions_rdf12=True,
        userIri=Iri("oldap:Viewer"),
        userid="viewer",
        issue_media_token=Mock(return_value="test-capability"),
    )
    namespace = "https://museum.example/ns/"
    Context(name=con.context_name)["museum"] = NamespaceIRI(namespace)
    monkeypatch.setattr(views, "authenticated_connection", lambda: con)
    monkeypatch.setattr(
        objectfactory.Project,
        "search",
        lambda **kw: [SimpleNamespace(projectShortName="museum")],
    )
    monkeypatch.setattr(objectfactory.OldapList, "search", lambda **kw: [])

    fields = {
        "assetId": "model-1",
        "originalName": f"Flöte.{extension}",
        "originalMimeType": mime,
        "mediaAccessMode": "local",
        "protocol": "http",
        "path": "museum/model3d/collection",
        "derivativeName": f"web.{extension}",
        "checksum": "a" * 64,
    }

    def uri(value):
        return {"type": "uri", "value": value}

    def row(prop, val):
        return {
            "subject": uri(namespace + "Model"),
            "graph": uri(namespace + "data"),
            "prop": uri(prop),
            "val": val,
            "maxPerm": {
                "type": "literal",
                "value": "2",
                "datatype": "http://www.w3.org/2001/XMLSchema#integer",
            },
        }

    rows = [
        row("http://oldap.org/shared#" + key, {"type": "literal", "value": value})
        for key, value in fields.items()
    ]
    rows.append(
        row("http://purl.org/dc/terms/type", uri("http://purl.org/dc/dcmitype/Dataset"))
    )
    resolver = Mock(
        return_value={"head": {"vars": list(rows[0])}, "results": {"bindings": rows}}
    )
    monkeypatch.setattr(jena_media, "media_rows", resolver)
    suffix = "id/model-1" if by_id else "iri/museum:Model"
    response = app.test_client().get("/data/mediaobject/" + suffix)
    assert response.status_code == 200
    assert resolver.call_args.kwargs["by_id"] is by_id
    assert response.json == {
        "iri": "museum:Model",
        "graph": "museum:data",
        "permval": 2,
        "dcterms:type": "dcmitype:Dataset",
        **{"shared:" + key: value for key, value in fields.items()},
        "shared:checksum": [fields["checksum"]],
        "token": "test-capability",
    }
    claims = con.issue_media_token.call_args.args[0]
    assert claims["id"] == claims["assetId"] == fields["assetId"]
    assert claims["permval"] == 2
    for key in ("path", "originalName", "derivativeName"):
        assert claims[key] == fields[key]


def test_http_model_summary_projects_discriminators_without_iiif_token(monkeypatch):
    """Readers can distinguish GLB, SPZ and unrelated datasets before opening an asset."""

    context = Context(name="MODEL_SUMMARY")
    context["museum"] = NamespaceIRI("https://museum.example/ns/")
    con = SimpleNamespace(context_name="MODEL_SUMMARY", issue_media_token=Mock())
    monkeypatch.setattr(views, "authenticated_connection", lambda: con)
    kind = Xsd_QName("museum:ArchiveMediaObject")
    mime_types = [
        "model/gltf-binary",
        "model/x.oldap.spz",
        "application/octet-stream",
        "text/csv",
    ]
    factory = Mock()
    factory.read_summaries.return_value = {
        Iri(f"museum:Item{n}"): objectfactory.ResourceReadResult(
            resource_class=kind,
            asserted_types=(kind,),
            properties={},
            data={
                "dcterms:type": [Xsd_QName("dcmitype:Dataset")],
                "shared:originalMimeType": [mime],
                "shared:mediaAccessMode": ["local"],
                "shared:protocol": ["http"],
                "shared:assetId": [f"asset-{n}"],
                "shared:serverUrl": ["https://media.example/"],
            },
        )
        for n, mime in enumerate(mime_types)
    }
    monkeypatch.setattr(views, "ResourceInstanceFactory", Mock(return_value=factory))
    request = {
        "iris": [f"museum:Item{n}" for n in range(len(mime_types))],
        "includeProperties": ["dcterms:type", "shared:originalMimeType"],
        "includeMediaDelivery": True,
    }
    with Flask(__name__).test_request_context(method="POST", json=request):
        response, status = views.summarize_instances.__wrapped__("museum")

    assert status == 200
    projected = factory.read_summaries.call_args.kwargs["include_properties"]
    assert {str(prop) for prop in projected}.issuperset(request["includeProperties"])
    items = response.get_json()["resources"]
    assert [item["data"] for item in items] == [
        {"dcterms:type": ["dcmitype:Dataset"], "shared:originalMimeType": [mime]}
        for mime in mime_types
    ]
    assert all(item["mediaDelivery"] is None for item in items)
    con.issue_media_token.assert_not_called()
