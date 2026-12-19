"""HTTP contract tests for the public ZIP export endpoints."""

from datetime import UTC, datetime

from unittest.mock import Mock

import pytest
from flask import Flask
from oldaplib.src.helpers.oldaperror import (
    OldapError,
    OldapErrorNoPermission,
    OldapErrorNotFound,
)

from oldap_api import authentication
from oldap_api.exports import staging_snapshot
from oldap_api.exports.repository import (
    ExportQuotaExceededError,
    InMemoryExportJobRepository,
)
from oldap_api.exports.service import ExportJobService
from oldap_api.test.test_export_service import (
    AREA,
    EXPORT_IDS,
    FakeProfileRegistry,
    FakeProjector,
)
from oldap_api.views import export_views

NOW = datetime(2026, 8, 14, 23, 30, tzinfo=UTC)


class FakeConnection:
    userIri = "https://example.org/users/alice"
    userid = "alice"

    def __init__(self, **kwargs) -> None:
        pass


def _body(kind="STAGING_ALL"):
    return {
        "projectShortName": "museum",
        "kind": kind,
        "selectionIri": AREA,
    }


def _client(monkeypatch, projector=None):
    service = ExportJobService(
        InMemoryExportJobRepository(),
        profile_registry=FakeProfileRegistry(),
        snapshot_projector=projector or FakeProjector(),
    )
    monkeypatch.setattr(authentication, "Connection", FakeConnection)
    monkeypatch.setattr(export_views, "_service", lambda connection, **kwargs: service)
    app = Flask(__name__)
    app.register_blueprint(export_views.export_bp)
    app.config["TESTING"] = True
    return app.test_client()


@pytest.mark.parametrize("path", ["/exports/estimate", "/exports"])
@pytest.mark.parametrize("kind", ["STAGING_FOLDER", "STAGING_ALL"])
@pytest.mark.parametrize(
    "error, status, code",
    [
        (OldapErrorNotFound, 404, "EXPORT_NOT_FOUND"),
        (OldapErrorNoPermission, 404, "EXPORT_NOT_FOUND"),
        (OldapError, 503, "EXPORT_SERVICE_UNAVAILABLE"),
    ],
)
def test_staging_selection_read_errors(monkeypatch, path, kind, error, status, code):
    """Hide inaccessible selections without masking backend failures."""
    factory = Mock()
    factory.return_value.read.side_effect = error("private details")
    monkeypatch.setattr(staging_snapshot, "ResourceInstanceFactory", factory)
    projector = staging_snapshot.StagingSnapshotProjector(
        staging_snapshot.OldapStagingInventoryReader(), Mock()
    )
    client = _client(monkeypatch, projector)
    headers = {"Authorization": "Bearer valid-test-token"}

    response = client.post(path, json=_body(kind), headers=headers)

    factory.return_value.read.assert_called_once()
    assert response.status_code == status
    assert response.json["code"] == code
    assert b"private details" not in response.data
    if status == 404:
        assert response.json["message"] == "Export or selection not found."
    assert client.get("/exports", headers=headers).json["items"] == []


def test_estimate_create_read_list_and_delete_contract(monkeypatch) -> None:
    client = _client(monkeypatch)
    headers = {"Authorization": "Bearer valid-test-token"}

    estimate = client.post("/exports/estimate", json=_body(), headers=headers)
    assert estimate.status_code == 200
    assert estimate.json["maxArchiveBytes"] == 50_000_000_000
    assert estimate.headers["Cache-Control"] == "private, no-store"

    created = client.post("/exports", json=_body(), headers=headers)
    assert created.status_code == 202
    export_id = created.json["exportId"]
    assert created.json["state"] == "QUEUED"
    assert created.headers["Location"] == f"/exports/{export_id}"

    read = client.get(f"/exports/{export_id}", headers=headers)
    assert read.status_code == 200
    assert read.headers["ETag"] == '"0"'

    listed = client.get("/exports?state=QUEUED", headers=headers)
    assert [item["exportId"] for item in listed.json["items"]] == [export_id]

    cancelled = client.delete(
        f"/exports/{export_id}?expectedStateVersion=0", headers=headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json["state"] == "CANCELLED"

    stale = client.delete(
        f"/exports/{export_id}?expectedStateVersion=0", headers=headers
    )
    assert stale.status_code == 409
    assert stale.json["code"] == "EXPORT_STATE_CONFLICT"


def test_authentication_validation_and_available_archive_contract(
    monkeypatch,
) -> None:
    client = _client(monkeypatch)
    headers = {"Authorization": "Bearer valid-test-token"}

    assert client.post("/exports", json=_body()).status_code == 401
    invalid = client.post(
        "/exports", json=_body() | {"unexpected": True}, headers=headers
    )
    assert invalid.status_code == 400
    assert invalid.json["code"] == "EXPORT_REQUEST_INVALID"
    archive = client.post(
        "/exports/estimate", json=_body("ARCHIVE_UNIT"), headers=headers
    )
    assert archive.status_code == 200
    assert archive.json["kind"] == "ARCHIVE_UNIT"
    archive_all = client.post(
        "/exports/estimate",
        json={"projectShortName": "museum", "kind": "ARCHIVE_ALL"},
        headers=headers,
    )
    assert archive_all.status_code == 200
    assert archive_all.json["kind"] == "ARCHIVE_ALL"
    unknown_query = client.get("/exports?mine=true", headers=headers)
    assert unknown_query.status_code == 400


def test_quota_exhaustion_has_a_stable_http_contract() -> None:
    app = Flask(__name__)
    with app.test_request_context("/exports", method="POST"):
        response = export_views._handle_error(
            ExportQuotaExceededError("The user's active export-job quota is full.")
        )

    assert response.status_code == 429
    assert response.json["code"] == "EXPORT_QUOTA_EXCEEDED"


def test_non_ready_download_and_hidden_missing_job(monkeypatch) -> None:
    client = _client(monkeypatch)
    headers = {"Authorization": "Bearer valid-test-token"}
    created = client.post("/exports", json=_body(), headers=headers)
    export_id = created.json["exportId"]

    download = client.post(f"/exports/{export_id}/download-capability", headers=headers)
    assert download.status_code == 409
    assert download.json["code"] == "EXPORT_STATE_CONFLICT"
    missing = client.get(f"/exports/{EXPORT_IDS[0]}", headers=headers)
    assert missing.status_code == 404
    assert missing.json["code"] == "EXPORT_NOT_FOUND"
