"""Exercise authenticated return routing and the bounded, private HTTP contract."""

from unittest.mock import MagicMock, patch
from uuid import uuid4

from flask import Flask

from oldap_api.views import archive_structure_views as views
from oldaplib.src.helpers.oldaperror import OldapErrorNoPermission


def client(*, authenticated=True):
    """Keep the real blueprint including cache handling; optionally skip token verification."""
    app = Flask(__name__)
    app.register_blueprint(views.archive_structure_bp)
    if authenticated:
        for name, handler in list(app.view_functions.items()):
            if name.startswith("archive_structure."):
                app.view_functions[name] = handler.__wrapped__
    return app.test_client()


def test_routes_require_auth_and_reject_malformed_or_oversize_requests():
    anonymous = client(authenticated=False)
    authenticated = client()
    with patch.object(views, "_archive_return") as service:
        for method in ("preview", "apply", "draft"):
            path = "/archive/museum/return-to-staging/" + method
            assert anonymous.post(path, json={}).status_code == 401
            assert authenticated.post(path, json=[]).status_code == 400
            assert (
                authenticated.post(path, json={"mediaIri": "x" * 8192}).status_code
                == 413
            )
    service.assert_not_called()


def test_preview_and_apply_preserve_review_identity_and_private_metadata():
    api = client()
    review = {"mediaIri": "urn:test:media"}
    apply = {**review, "targetFolderIri": "urn:test:folder", "revision": "a" * 64}
    service = MagicMock()
    service.preview.return_value = {
        **review,
        "targetFolders": [],
        "references": [],
        "archivePlacements": [],
        "blockers": [],
        "hasHiddenBlockers": True,
        "revision": apply["revision"],
    }
    service.apply.return_value = {
        "mediaIri": review["mediaIri"],
        "targetFolderIri": apply["targetFolderIri"],
    }
    service.draft.return_value = {"properties": {}}
    operation_id = str(uuid4())
    with patch.object(views, "_archive_return", return_value=service) as constructor:
        for method, body in [("preview", review), ("apply", apply), ("draft", review)]:
            response = api.post(
                "/archive/museum/return-to-staging/" + method,
                json=body,
                headers={"Idempotency-Key": operation_id},
            )
            assert response.status_code == 200
            assert response.headers["Cache-Control"] == "no-store"
            assert response.json == getattr(service, method).return_value
            constructor.assert_called_with("museum")
    service.preview.assert_called_once_with(review)
    service.apply.assert_called_once_with(apply, operation_id=operation_id)
    service.draft.assert_called_once_with(review)


def test_denied_return_hides_private_identity():
    service = MagicMock()
    service.apply.side_effect = OldapErrorNoPermission("secret-identity")
    with patch.object(views, "_archive_return", return_value=service):
        response = client().post("/archive/museum/return-to-staging/apply", json={})
    assert response.status_code == 403
    assert "secret-identity" not in response.text


def test_capability_opt_in_preserves_legacy_shape_and_detects_missing_library():
    con = MagicMock()
    policy = MagicMock(enabled=True)
    api = client()
    path = "/archive/museum/structure/capabilities"
    with (
        patch.object(views, "authenticated_connection", return_value=con),
        patch.object(views.ArchivePolicy, "load", return_value=policy),
        patch.object(views, "find_spec", return_value=object()) as lookup,
    ):
        assert "supportsReturnToStaging" not in api.get(path).json
        lookup.assert_not_called()
        opt_in = path + "?includeReturnToStaging=true"
        assert api.get(opt_in).json["supportsReturnToStaging"] is True
        lookup.return_value = None
        assert api.get(opt_in).json["supportsReturnToStaging"] is False
        policy.enabled = False
        lookup.return_value = object()
        assert api.get(opt_in).json["supportsReturnToStaging"] is False


def test_return_rejects_glb_storage_overrides():
    """A private return changes placement without accepting new file identity."""
    operation_id = str(uuid4())
    body = {
        "mediaIri": "urn:test:model",
        "targetFolderIri": "urn:test:private",
        "revision": "a" * 64,
        "shared:derivativeName": "web.glb",
    }
    with (
        patch.object(views, "authenticated_connection", return_value=object()),
        patch("oldaplib.src.archive_repository.ResourceInstanceFactory"),
        patch("oldaplib.src.archive_return.resource_transaction") as transaction,
    ):
        response = client().post(
            "/archive/museum/return-to-staging/apply",
            json=body,
            headers={"Idempotency-Key": operation_id},
        )
    assert response.status_code == 400
    assert response.json["code"] == "INVALID_REQUEST"
    transaction.assert_not_called()
