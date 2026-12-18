"""Isolate user role validation from the identity service and the database."""

from unittest.mock import patch

import pytest
from flask import Flask
from oldaplib.src.enums.datapermissions import DataPermission
from oldaplib.src.xsd.xsd_qname import Xsd_QName

from oldap_api.views import user_views


@pytest.fixture
def users():
    """Keep real authenticated routing and replace only the connection and user storage."""
    app = Flask(__name__)
    app.register_blueprint(user_views.user_bp)
    client = app.test_client()
    client.environ_base["HTTP_AUTHORIZATION"] = "Bearer fixture"
    with patch("oldap_api.authentication.Connection"), patch.object(user_views, "User") as model:
        model.read.return_value.hasRole = {Xsd_QName("test:Previous"): DataPermission.DATA_VIEW}
        yield client, model


def send(client, operation, roles):
    """Exercise the three supported assignment shapes including a combined patch."""
    if operation == "create":
        return client.put("/admin/user/test", json={
            "givenName": "Test", "familyName": "User", "email": "test@example.org",
            "password": "fixture", "hasRole": roles,
        })
    if operation == "patch":
        roles = {"del": ["test:Previous"], "add": roles}
    return client.post("/admin/user/test", json={"hasRole": roles})


@pytest.mark.parametrize("operation", ["create", "replace", "patch"])
@pytest.mark.parametrize("permission", ["DATA_EXTEND", "DATA_UPDATE", "DATA_DELETE", "DATA_PERMISSIONS"])
@pytest.mark.parametrize("prefix", ["", "oldap:"])
def test_reject_public_writes_before_applying_any_role_changes(users, operation, permission, prefix):
    client, model = users
    response = send(client, operation, {"test:Editor": "DATA_DELETE", "oldap:Unknown": prefix + permission})
    assert response.status_code == 400
    assert "oldap:Unknown" in response.json["message"]
    model.assert_not_called()
    model.read.return_value.update.assert_not_called()
    assert model.read.return_value.hasRole == {Xsd_QName("test:Previous"): DataPermission.DATA_VIEW}


@pytest.mark.parametrize("operation", ["create", "replace", "patch"])
@pytest.mark.parametrize("permission", [None, "DATA_RESTRICTED", "DATA_VIEW", "oldap:DATA_VIEW"])
def test_accept_public_reads_without_limiting_other_roles(users, operation, permission):
    client, model = users
    response = send(client, operation, {"test:Editor": "DATA_PERMISSIONS", "oldap:Unknown": permission})
    assert response.status_code == 200
    if operation == "create":
        model.return_value.create.assert_called_once()
        saved = model.call_args.kwargs["hasRole"]
    else:
        model.read.return_value.update.assert_called_once()
        saved = model.read.return_value.hasRole
    assert saved == {
        Xsd_QName("oldap:Unknown"): DataPermission.from_string(permission),
        Xsd_QName("test:Editor"): DataPermission.DATA_PERMISSIONS,
    }
