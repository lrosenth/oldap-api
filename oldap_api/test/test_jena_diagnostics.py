"""Exercise the actual API and standalone identity hooks without external services."""

from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
import logging
import re
from threading import Barrier

import pytest
from flask import Flask

from oldap_api.jena_diagnostics import request_id
from oldap_api.views.jena_identity_views import jena_identity_bp


@pytest.fixture
def app(monkeypatch):
    """Use the same blueprint registration as the API and identity entry points."""
    monkeypatch.setenv("OLDAP_BACKEND", "jena")
    monkeypatch.delenv("OLDAP_JENA_DIAGNOSTICS", raising=False)
    app = Flask(__name__)
    app.testing = True
    app.register_blueprint(jena_identity_bp)

    @app.post("/example/<name>")
    def example(name):
        if name == "exception":
            raise RuntimeError("test")
        return {"id": request_id.get()}, 503 if name == "private-value" else 200

    return app


def test_failure_correlation_is_opaque_and_redacted(app, caplog):
    response = app.test_client().post(
        "/example/private-value?value=secret-query",
        headers={
            "X-Request-ID": "f" * 32,
            "Authorization": "Bearer private-credential",
        },
        data="secret-content",
    )
    assert response.status_code == 503
    identifier = response.headers["X-Request-ID"]
    assert identifier == response.json["id"] and identifier != "f" * 32
    assert re.fullmatch("[a-f0-9]{32}", identifier)
    assert request_id.get() is None
    assert len(caplog.messages) == 1
    assert re.fullmatch(
        rf"jena_http request_id={identifier} service=api route=/example/<name> "
        r"status=503 elapsed_ms=\d+\.\d{3}",
        caplog.messages[0],
    )


def test_quiet_success_and_teardown_after_propagated_error(app, caplog):
    caplog.set_level(logging.INFO, logger="oldap_api.jena_diagnostics")
    outer = request_id.set("outer")
    try:
        client = app.test_client()
        response = client.post("/example/ok")
        assert response.headers["X-Request-ID"] == response.json["id"]
        assert request_id.get() == "outer"
        with pytest.raises(RuntimeError):
            client.post("/example/exception")
        assert request_id.get() == "outer"
        assert not caplog.messages
    finally:
        request_id.reset(outer)


@pytest.mark.parametrize("incoming", ["a" * 32, "invalid-id", "b" * 33])
def test_identity_propagates_only_valid_ids(app, monkeypatch, caplog, incoming):
    monkeypatch.setenv("OLDAP_JENA_DIAGNOSTICS", "1")
    monkeypatch.setenv("OLDAP_JENA_IDENTITY_KEY", "owned-key")
    caplog.set_level(logging.INFO, logger="oldap_api.jena_diagnostics")
    response = app.test_client().post(
        "/internal/jena/identity",
        headers={"X-Request-ID": incoming, "Authorization": "Bearer owned-key"},
        data={"token": "private-invalid-token"},
    )
    assert response.status_code == 200 and response.json == {"active": False}
    identifier = response.headers["X-Request-ID"]
    assert re.fullmatch("[a-f0-9]{32}", identifier)
    assert (identifier == incoming) == (incoming == "a" * 32)
    assert len(caplog.messages) == 1
    assert f"request_id={identifier} service=identity" in caplog.text
    assert "owned-key" not in caplog.text and "private-invalid-token" not in caplog.text


def test_concurrent_requests_have_separate_contexts(app):
    barrier = Barrier(2, timeout=5)

    @app.get("/simultaneous")
    def simultaneous():
        before = request_id.get()
        barrier.wait()
        return {"before": before, "after": request_id.get()}

    def read():
        response = app.test_client().get("/simultaneous")
        identifier = response.headers["X-Request-ID"]
        assert response.json == {"before": identifier, "after": identifier}
        assert request_id.get() is None
        return identifier

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert len(set(pool.map(lambda _: read(), range(2)))) == 2


def test_graphdb_requests_keep_existing_behavior(app, monkeypatch):
    monkeypatch.setenv("OLDAP_BACKEND", "graphdb")
    response = app.test_client().post("/example/ok")
    assert "X-Request-ID" not in response.headers and response.json["id"] is None


def test_standalone_logger_never_enables_application_info(monkeypatch, capfd):
    """A private worker can emit opt-in records with no root logging setup."""
    from oldap_api import jena_diagnostics

    monkeypatch.setenv("OLDAP_BACKEND", "jena")
    monkeypatch.setenv("OLDAP_JENA_DIAGNOSTICS", "1")
    isolated = logging.Logger("isolated-diagnostic")
    monkeypatch.setattr(jena_diagnostics, "_logger", isolated)
    standalone = Flask(__name__)
    original_level = standalone.logger.level
    standalone.register_blueprint(jena_identity_bp)
    Flask("second-app").register_blueprint(jena_identity_bp)
    assert standalone.logger.level == original_level
    assert len(isolated.handlers) == 1
    response = standalone.test_client().post("/internal/jena/identity")
    assert response.status_code == 401
    assert capfd.readouterr().err.count("jena_http request_id=") == 1


@pytest.mark.parametrize("search", [False, True])
def test_archive_read_failures_keep_existing_response_and_link_transport(
    app, caplog, search
):
    """A single private READ 503 yields the two established archive responses."""
    from types import SimpleNamespace
    from unittest.mock import Mock, patch
    from oldap_api.views import hierarchical_list_views, instance_views
    from oldaplib.src.jena_connection import JenaConnection

    app.register_blueprint(instance_views.instance_bp)
    app.register_blueprint(hierarchical_list_views.hierarchical_list_bp)
    con = object.__new__(JenaConnection)
    con._session_id = None
    con._text_revision = None
    con._token = "owned-test-token"
    con._jena = SimpleNamespace(
        service_key="private-key", url="http://owned.invalid", timeout=1
    )
    con._http = Mock()
    con._http.post.return_value = SimpleNamespace(
        status_code=503, text="private-detail"
    )

    def fail_read(**kwargs):
        return kwargs["con"].query("ASK { <urn:secret-query> ?p ?o }")

    operation = (
        (instance_views.ResourceInstance, "search")
        if search
        else (hierarchical_list_views.OldapList, "read")
    )
    with patch("oldap_api.authentication.Connection", return_value=con), patch.object(
        *operation, side_effect=fail_read
    ):
        client = app.test_client()
        headers = {"Authorization": "Bearer owned-test-token"}
        if search:
            response = client.post(
                "/data/search/fasnacht/class/fasnacht:ExternalSource",
                headers=headers,
                json={},
            )
        else:
            response = client.get(
                "/admin/hlist/fasnacht/CarnivalEventTaxonomy", headers=headers
            )
    assert response.status_code == (503 if search else 500)
    assert response.json == {"message": "Jena READ unavailable or outcome uncertain."}
    assert len(response.data) == 58
    con._http.post.assert_called_once()
    identifier = response.headers["X-Request-ID"]
    assert f"jena_http request_id={identifier}" in caplog.text
    if find_spec("oldaplib.src.jena_diagnostics") is not None:
        assert con._http.post.call_args.kwargs["headers"]["X-Request-ID"] == identifier
        assert (
            f"jena_transport request_id={identifier} operation=READ status=503"
            in caplog.text
        )
    for sentinel in (
        "private-key",
        "private-detail",
        "owned-test-token",
        "secret-query",
    ):
        assert sentinel not in caplog.text
