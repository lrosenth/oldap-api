"""Verify the public status of denied model writes without contacting a backend."""

from unittest.mock import MagicMock, patch

import pytest
from flask import Flask

from oldap_api.views import datamodelling_views as views
from oldaplib.src.helpers.oldaperror import OldapErrorNoPermission


@pytest.mark.parametrize(("method", "suffix", "body"), [
    ("PUT", "/demo:Class", {}),
    ("DELETE", "/demo:Class", None),
    ("DELETE", "", None),
    ("PUT", "/property/demo:title", {"datatype": "xsd:string"}),
    ("DELETE", "/property/demo:title", None),
    ("PUT", "/demo:Class/demo:title", {"datatype": "xsd:string"}),
    ("DELETE", "/demo:Class/demo:title", None),
    ("PUT", "/extonto/ext", {"namespaceIri": "https://example.org/ext#"}),
    ("POST", "/extonto/ext", {"namespaceIri": "https://example.org/ext#"}),
    ("DELETE", "/extonto/ext", None),
])
def test_model_write_denial_returns_forbidden(method, suffix, body):
    """Each route must preserve a library permission denial at the HTTP boundary."""
    app = Flask(__name__)
    app.register_blueprint(views.datamodel_bp)
    model = MagicMock()
    write = model.update if suffix else model.delete
    write.side_effect = OldapErrorNoPermission("Model permission required")
    with (
        patch("oldap_api.authentication.Connection"),
        patch.object(views.Project, "read"),
        patch.object(views.DataModel, "read", return_value=model),
        patch.object(views, "ResourceClass"),
        patch.object(views, "ExternalOntology"),
        patch.object(views, "process_property"),
    ):
        response = app.test_client().open(
            "/admin/datamodel/demo" + suffix, method=method, json=body,
            headers={"Authorization": "Bearer test"},
        )

    write.assert_called_once_with()
    assert response.status_code == 403
    assert response.json == {"message": "Model permission required"}
