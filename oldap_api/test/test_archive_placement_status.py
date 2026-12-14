"""Read-only, generic and bounded placement-status contract tests."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from oldaplib.src.helpers.context import Context
from oldaplib.src.helpers.oldaperror import OldapErrorValue
from oldaplib.src.xsd.iri import Iri
from oldap_api import archive_placement as service


def policy():
    context = Context(name="PLACEMENT_STATUS_TEST")
    context["museum"] = "https://museum.example/"
    return SimpleNamespace(enabled=True, context=context,
        connection=SimpleNamespace(userIri=Iri("urn:test:actor")),
        project=SimpleNamespace(projectShortName="museum"),
        media_classes=("https://museum.example/Media",),
        publication={"rootClassIris": ["https://museum.example/Object"],
                     "mediaToRootPropertyIri": "https://museum.example/represents"})


@pytest.mark.parametrize("body", [None, {}, {"targets": []}, {"targets": [{}]},
    {"targets": [{"iri": "urn:test:a", "kind": "wrong"}]},
    {"targets": [{"iri": "urn:test:a", "kind": "entry", "extra": True}]},
    {"targets": [{"iri": "urn:test:a", "kind": "entry"}]*501}])
def test_reject_invalid_batches_before_policy_or_query(monkeypatch, body):
    load = Mock(side_effect=AssertionError("must validate before database access"))
    monkeypatch.setattr(service.ArchivePolicy, "load", load)
    with pytest.raises(OldapErrorValue):
        service.placement_status(object(), "museum", body)
    load.assert_not_called()


def test_one_aggregate_for_whole_batch_and_generic_policy(monkeypatch):
    monkeypatch.setattr(service.ArchivePolicy, "load", lambda *args: policy())
    query = Mock(return_value={"results": {"bindings": [
        {"key": {"value": "urn:test:a"}, "total": {"value": "3"}, "unassigned": {"value": "1"}}]}})
    monkeypatch.setattr(service, "resource_query", query)
    result = service.placement_status(object(), "museum", {"targets": [
        {"iri": "urn:test:a", "kind": "entry"}, {"iri": "urn:test:b", "kind": "media"}]})
    assert result == {"items": [{"iri": "urn:test:a", "mediaCount": 3, "unassignedCount": 1}]}
    query.assert_called_once()
    sparql = query.call_args.args[1]
    assert "fasnacht" not in sparql
    assert 'VALUES (?key ?target ?kind)' in sparql
    assert "COUNT(DISTINCT ?media)" in sparql
    assert "COUNT(DISTINCT ?free)" in sparql
    assert "targetAccess_role" in sparql and "mediaAccess_role" in sparql
    assert "createdBy" not in sparql
    assert "?unit a shared:ArchiveUnit" in sparql
    assert "?unit shared:hasMediaObject ?media" in sparql
    assert "SELECT ?key" in sparql  # no destination identity in response


def test_endpoint_is_authenticated_and_uncacheable(monkeypatch):
    from flask import Flask
    from oldap_api.views import archive_structure_views as views
    app = Flask(__name__)
    app.register_blueprint(views.archive_structure_bp)
    endpoint, args = app.url_map.bind("localhost").match("/archive/museum/placement-status", method="POST")
    assert endpoint.endswith("content_placement_status") and args == {"project": "museum"}
    monkeypatch.setattr(views, "authenticated_connection", lambda: object())
    monkeypatch.setattr(service, "placement_status", lambda *args: {"items": []})
    with app.test_request_context(json={"targets": [{"iri": "urn:test:a", "kind": "entry"}]}):
        response, status = views.content_placement_status.__wrapped__("museum")
        assert status == 200 and response.get_json() == {"items": []}
        assert views.private_response(response).headers["Cache-Control"] == "no-store"


def test_placement_tree_endpoint_requires_auth_and_no_store(monkeypatch):
    from flask import Flask
    from oldap_api import authentication
    from oldap_api.views import archive_structure_views as views

    app = Flask(__name__)
    app.register_blueprint(views.archive_structure_bp)
    client = app.test_client()
    path = "/archive/museum/media-placement-units"
    assert client.get(path).status_code == 401

    connection = object()
    monkeypatch.setattr(authentication, "Connection", lambda **kwargs: connection)
    load = Mock(return_value={"items": []})
    monkeypatch.setattr(service, "media_placement_units", load)
    response = client.get(path, headers={"Authorization": "Bearer test"})
    load.assert_called_once_with(connection, "museum")
    assert response.status_code == 200 and response.json == {"items": []}
    assert response.headers["Cache-Control"] == "no-store"


def test_placement_tree_omits_read_only_branches_and_preserves_shared_paths(monkeypatch):
    project_policy = policy()
    project_policy.is_admin = lambda: False
    monkeypatch.setattr(service.ArchivePolicy, "load", lambda *args: project_policy)

    def row(name, parent=None, writable=False):
        item = {"unit": {"value": name}, "writable": {"value": str(writable).lower()}}
        if parent:
            item["parent"] = {"value": parent}
        return item

    rows = [row("root"), row("folder", "root"), row("a", "folder", True),
            row("a", "folder"), row("b", "folder", True), row("other", "root")]
    query = Mock(return_value={"results": {"bindings": rows}})
    monkeypatch.setattr(service, "resource_query", query)
    result = service.media_placement_units(object(), "museum")
    assert {n["iri"]: n["canAttachMedia"] for n in result["items"]} == {
        "root": False, "folder": False, "a": True, "b": True}
    query.assert_called_once()
    assert "<<?unit oldap:attachedToRole ?role>>" in query.call_args.args[1]
    rows[:] = [row("root"), row("folder", "root")]
    assert service.media_placement_units(object(), "museum") == {"items": []}
    project_policy.enabled = False
    with pytest.raises(OldapErrorValue):
        service.media_placement_units(object(), "museum")


def test_media_link_target_request_contract(monkeypatch):
    from flask import Flask
    from oldap_api import authentication
    from oldap_api.views import archive_structure_views as views

    app = Flask(__name__)
    app.register_blueprint(views.archive_structure_bp)
    client = app.test_client()
    path = "/archive/museum/media-link-targets"
    assert client.get(path).status_code == 401
    monkeypatch.setattr(authentication, "Connection", lambda **kwargs: object())
    project = policy()
    monkeypatch.setattr(service.ArchivePolicy, "load", lambda *args: project)
    query = Mock(return_value={"results": {"bindings": []}})
    monkeypatch.setattr(service, "resource_query", query)

    def get(args):
        return client.get(path, headers={"Authorization": "Bearer test"}, query_string=args)

    for args in ({"archiveUnitIri": ""}, {"archiveUnitIri": ["museum:a", "museum:b"]},
                 {"unknown": "museum:a"}, {"rootClassIri": "unknown:Thing"},
                 {"rootClassIri": "museum:Media"}, {"offset": "-1"}, {"limit": "abc"},
                 {"limit": 0}, {"limit": 101}, {"offset": 2147483648}, {"q": "a" * 201}):
        assert get(args).status_code == 400, args
    project.enabled = False
    assert get({}).status_code == 400
    project.enabled = True
    publication = project.publication
    project.publication = None
    assert get({}).status_code == 400
    project.publication = publication
    query.assert_not_called()
    result = get({"q": "name", "limit": 12, "offset": 2, "rootClassIri": "museum:Object"})
    assert result.status_code == 200 and result.json == {"items": [], "hasMore": False}
    assert result.headers["Cache-Control"] == "no-store"
    assert "LIMIT 13 OFFSET 2" in query.call_args.args[1]
    assert "targetAccess_role" in query.call_args.args[1]
    assert "hasMediaObject" not in query.call_args.args[1]
