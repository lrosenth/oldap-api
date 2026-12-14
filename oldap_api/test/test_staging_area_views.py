"""HTTP-boundary regression tests for Step 11B Staging operations."""

from __future__ import annotations

from types import SimpleNamespace

from flask import Flask
from oldaplib.src.helpers.context import Context
from oldaplib.src.helpers.oldaperror import OldapErrorInUse
from oldaplib.src.xsd.iri import Iri
from oldaplib.src.xsd.xsd_qname import Xsd_QName
import pytest

from oldap_api.staging_area import (
    DeletionTarget,
    StagingStructureConflict,
)
from oldap_api.imports.authorization import AuthorizedTarget
from oldap_api.imports.domain import TargetSnapshot
from oldap_api.views import instance_views
from oldap_api.views import import_views
from oldap_api.views import resource_views
from oldap_api.mobile_media.lifecycle import MobileMediaLifecycleError

AREA = "urn:uuid:00000000-0000-0000-0000-000000000301"
TOP = "urn:uuid:00000000-0000-0000-0000-000000000302"
MOBILE = "urn:uuid:00000000-0000-0000-0000-000000000303"
TRASH = "urn:uuid:00000000-0000-0000-0000-000000000304"
USER_FOLDER = "urn:uuid:00000000-0000-0000-0000-000000000305"


def test_staging_upload_target_returns_server_derived_configuration(
    monkeypatch,
) -> None:
    """The media server receives trusted storage and permission facts only."""

    class FakeAuthorizer:
        def authorize_target(self, connection, **kwargs):
            assert connection is fake_connection
            assert kwargs == {
                "project_short_name": "chama",
                "staging_area_iri": AREA,
                "target_root_folder_iri": USER_FOLDER,
            }
            return AuthorizedTarget(
                snapshot=TargetSnapshot(
                    project_short_name="chama",
                    staging_area_iri=AREA,
                    staging_area_name="Chama Demo Staging",
                    target_root_folder_iri=USER_FOLDER,
                    target_root_folder_name="Own photographs",
                ),
                quota_limit_bytes=10_737_418_240,
                media_path="chama",
                default_role_qname="chama:Curator",
                default_permission="DATA_PERMISSIONS",
            )

    fake_connection = object()
    monkeypatch.setattr(
        instance_views, "authenticated_connection", lambda: fake_connection
    )
    monkeypatch.setattr(instance_views, "OldapImportAuthorizer", FakeAuthorizer)
    app = Flask(__name__)

    with app.test_request_context(
        "/data/chama/staging-upload-target",
        method="POST",
        json={"stagingAreaIri": AREA, "stagingFolderIri": USER_FOLDER},
    ):
        response, status = instance_views.authorize_staging_upload_target.__wrapped__(
            "chama"
        )

    assert status == 200
    assert response.get_json() == {
        "projectShortName": "chama",
        "stagingAreaIri": AREA,
        "stagingAreaName": "Chama Demo Staging",
        "stagingFolderIri": USER_FOLDER,
        "stagingFolderName": "Own photographs",
        "mediaPath": "chama",
        "quotaBytes": 10_737_418_240,
        "attachedToRole": {"chama:Curator": "DATA_PERMISSIONS"},
    }


def test_staging_upload_target_rejects_client_owned_extra_fields() -> None:
    app = Flask(__name__)
    with app.test_request_context(
        "/data/chama/staging-upload-target",
        method="POST",
        json={
            "stagingAreaIri": AREA,
            "stagingFolderIri": USER_FOLDER,
            "mediaPath": "../../outside",
        },
    ):
        response, status = instance_views.authorize_staging_upload_target.__wrapped__(
            "chama"
        )

    assert status == 400
    assert "required IRI strings" in response.get_json()["message"]


@pytest.fixture(autouse=True)
def immediate_staging_mutations(monkeypatch):
    """Keep route tests independent from the Redis integration boundary."""

    monkeypatch.setattr(
        instance_views,
        "run_staging_mutation",
        lambda resource_classes, operation: operation(),
    )


def test_dedicated_delete_delegates_to_one_atomic_repository_call(monkeypatch) -> None:
    calls = []

    class FakeRepository:
        def __init__(self, connection, project):
            calls.append((connection, project))

        def delete_empty(self, staging_area_iri):
            calls.append(staging_area_iri)
            return DeletionTarget(AREA, TOP, MOBILE, TRASH)

    connection = object()
    monkeypatch.setattr(instance_views, "authenticated_connection", lambda: connection)
    monkeypatch.setattr(instance_views, "GraphDbStagingAreaRepository", FakeRepository)
    app = Flask(__name__)

    with app.test_request_context(
        f"/data/fasnacht/{AREA}/staging-area", method="DELETE"
    ):
        response, status = instance_views.delete_empty_staging_area.__wrapped__(
            "fasnacht", AREA
        )

    assert status == 200
    assert response.get_json() == {
        "message": "StagingArea successfully deleted",
        "stagingAreaIri": AREA,
    }
    assert calls == [(connection, "fasnacht"), AREA]


def test_dedicated_delete_maps_validation_conflict_without_generic_fallback(
    monkeypatch,
) -> None:
    class FakeRepository:
        def __init__(self, connection, project):
            pass

        def delete_empty(self, staging_area_iri):
            raise StagingStructureConflict("The StagingArea is not empty.")

    monkeypatch.setattr(instance_views, "authenticated_connection", object)
    monkeypatch.setattr(instance_views, "GraphDbStagingAreaRepository", FakeRepository)
    app = Flask(__name__)

    with app.test_request_context(
        f"/data/fasnacht/{AREA}/staging-area", method="DELETE"
    ):
        response, status = instance_views.delete_empty_staging_area.__wrapped__(
            "fasnacht", AREA
        )

    assert status == 409
    assert response.get_json() == {"message": "The StagingArea is not empty."}


def test_generic_staging_move_stops_before_oldaplib_when_policy_rejects(
    monkeypatch,
) -> None:
    calls = []

    class RejectingPolicy:
        def __init__(self, connection, project):
            calls.append((connection, project))

        def assert_move_allowed(self, folder_iri, target_iri):
            calls.append((folder_iri, target_iri))
            raise StagingStructureConflict("The protected inbox cannot be moved.")

    class ForbiddenTree:
        def __init__(self, *args, **kwargs):
            raise AssertionError("oldaplib must not receive a rejected move")

    connection = SimpleNamespace(context_name="DEFAULT")
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"
    monkeypatch.setattr(instance_views, "authenticated_connection", lambda: connection)
    monkeypatch.setattr(instance_views, "StagingSystemFolderPolicy", RejectingPolicy)
    monkeypatch.setattr(instance_views, "StagingFolderTree", ForbiddenTree)
    app = Flask(__name__)
    target = "urn:uuid:00000000-0000-0000-0000-000000000305"

    with app.test_request_context(
        f"/data/fasnacht/{MOBILE}/staging-folder-move",
        method="POST",
        json={"shared:inStagingFolder": target},
    ):
        response, status = instance_views.move_staging_folder.__wrapped__(
            "fasnacht", MOBILE
        )

    assert status == 409
    assert response.get_json() == {"message": "The protected inbox cannot be moved."}
    assert calls == [(connection, "fasnacht"), (MOBILE, target)]


def test_generic_nonfolder_creation_retains_existing_path(monkeypatch) -> None:
    calls = []

    class RecordingPolicy:
        def __init__(self, connection, project):
            raise AssertionError(
                "ordinary resources must not initialize Staging policy"
            )

        def assert_create_allowed(self, resource_class, data):
            calls.append((resource_class, data))

    class FakeInstance:
        iri = Iri("urn:uuid:00000000-0000-0000-0000-000000000306")

        def create(self):
            calls.append("created")

    class FakeFactory:
        def __init__(self, con, project):
            pass

        def createObjectInstance(self, resource):
            return lambda **data: FakeInstance()

    monkeypatch.setattr(instance_views, "authenticated_connection", object)
    monkeypatch.setattr(instance_views, "StagingSystemFolderPolicy", RecordingPolicy)
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    app = Flask(__name__)
    payload = {"schema:name": ["Ordinary resource"]}

    with app.test_request_context(
        "/data/fasnacht/fasnacht:Place", method="PUT", json=payload
    ):
        response, status = instance_views.add_instance.__wrapped__(
            "fasnacht", "fasnacht:Place"
        )

    assert status == 200
    assert response.get_json()["iri"] == str(FakeInstance.iri)
    assert calls == ["created"]


def test_generic_staging_creation_checks_policy_inside_serialized_write(
    monkeypatch,
) -> None:
    calls = []

    class RecordingPolicy:
        def __init__(self, connection, project):
            pass

        def assert_create_allowed(self, resource_class, data):
            calls.append("policy")

    class FakeInstance:
        iri = Iri("urn:uuid:00000000-0000-0000-0000-000000000307")

        def create(self):
            calls.append("create")

    class FakeFactory:
        def __init__(self, con, project):
            pass

        def createObjectInstance(self, resource):
            return lambda **data: FakeInstance()

    def serialized(resource_classes, operation):
        calls.append(("lock", resource_classes))
        return operation()

    monkeypatch.setattr(instance_views, "authenticated_connection", object)
    monkeypatch.setattr(instance_views, "StagingSystemFolderPolicy", RecordingPolicy)
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(instance_views, "run_staging_mutation", serialized)
    app = Flask(__name__)
    payload = {
        "schema:name": ["Mobile"],
        "shared:inStagingArea": [AREA],
        "shared:inStagingFolder": [TOP],
    }

    with app.test_request_context(
        "/data/fasnacht/shared:StagingFolder", method="PUT", json=payload
    ):
        response, status = instance_views.add_instance.__wrapped__(
            "fasnacht", "shared:StagingFolder"
        )

    assert status == 200
    assert response.get_json()["iri"] == str(FakeInstance.iri)
    assert calls == [
        ("lock", "shared:StagingFolder"),
        "policy",
        "create",
    ]


def test_generic_staging_update_checks_policy_inside_serialized_write(
    monkeypatch,
) -> None:
    calls = []

    class RecordingPolicy:
        def __init__(self, connection, project):
            pass

        def assert_update_allowed(self, folder_iri, data):
            calls.append("policy")

    class FakeInstance:
        name = Xsd_QName("shared:StagingFolder", validate=False)
        properties = {Xsd_QName("schema:name", validate=False): None}

        def __setitem__(self, key, value):
            calls.append("payload")

        def update(self):
            calls.append("update")

    class FakeFactory:
        def __init__(self, con, project):
            self.reads = 0

        def read(self, iri):
            self.reads += 1
            calls.append(f"read-{self.reads}")
            return FakeInstance()

    def serialized(resource_classes, operation):
        calls.append(("lock", str(resource_classes)))
        return operation()

    connection = SimpleNamespace(context_name="DEFAULT")
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"
    monkeypatch.setattr(instance_views, "authenticated_connection", lambda: connection)
    monkeypatch.setattr(instance_views, "StagingSystemFolderPolicy", RecordingPolicy)
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(instance_views, "run_staging_mutation", serialized)
    app = Flask(__name__)

    with app.test_request_context(
        f"/data/fasnacht/{USER_FOLDER}",
        method="POST",
        json={"schema:name": ["Photos"]},
    ):
        response, status = instance_views.update_instance.__wrapped__(
            "fasnacht", USER_FOLDER
        )

    assert status == 200
    assert response.get_json() == {"message": "Instance successfully updated"}
    assert calls == [
        "read-1",
        ("lock", "shared:StagingFolder"),
        "read-2",
        "payload",
        "policy",
        "update",
    ]


def test_generic_staging_transform_uses_a_fresh_instance_inside_the_lock(
    monkeypatch,
) -> None:
    calls = []

    class RecordingPolicy:
        def __init__(self, connection, project):
            pass

        def assert_staging_area_transform_allowed(self, resource_class):
            calls.append("area-policy")

        def assert_transform_allowed(self, folder_iri):
            calls.append("folder-policy")

        def assert_transform_target_allowed(self, target_class):
            calls.append("target-policy")

    class FakeInstance:
        name = Xsd_QName("shared:StagingFolder", validate=False)

        def __init__(self, generation):
            self.generation = generation

        def transform_class(self, target_class, **kwargs):
            calls.append(f"transform-{self.generation}")
            return SimpleNamespace(
                iri=Iri(USER_FOLDER),
                name=Xsd_QName(target_class, validate=False),
            )

    class FakeFactory:
        def __init__(self, con, project):
            self.reads = 0

        def read(self, iri):
            self.reads += 1
            calls.append(f"read-{self.reads}")
            return FakeInstance(self.reads)

    def serialized(resource_classes, operation):
        calls.append(("lock", tuple(str(value) for value in resource_classes)))
        return operation()

    connection = SimpleNamespace(context_name="DEFAULT")
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"
    monkeypatch.setattr(instance_views, "authenticated_connection", lambda: connection)
    monkeypatch.setattr(instance_views, "StagingSystemFolderPolicy", RecordingPolicy)
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(instance_views, "run_staging_mutation", serialized)
    app = Flask(__name__)

    with app.test_request_context(
        f"/data/fasnacht/{USER_FOLDER}/transform",
        method="POST",
        json={
            "targetClass": "fasnacht:Place",
            "preserveClass": "shared:StagingFolder",
        },
    ):
        response, status = instance_views.transform_instance.__wrapped__(
            "fasnacht", USER_FOLDER
        )

    assert status == 200
    assert response.get_json()["resourceClass"] == "fasnacht:Place"
    assert calls == [
        "read-1",
        ("lock", ("shared:StagingFolder", "fasnacht:Place")),
        "read-2",
        "area-policy",
        "folder-policy",
        "target-policy",
        "transform-2",
    ]


def test_generic_staging_area_delete_requires_the_atomic_route(monkeypatch) -> None:
    calls = []

    class RejectingPolicy:
        def __init__(self, connection, project):
            pass

        def assert_staging_area_delete_allowed(self, resource_class):
            calls.append("policy")
            raise StagingStructureConflict("Use the atomic StagingArea operation.")

    class FakeInstance:
        name = Xsd_QName("fasnacht:StagingArea", validate=False)

        def delete(self):
            raise AssertionError("Generic deletion must not reach oldaplib")

    class FakeFactory:
        def __init__(self, con, project):
            self.reads = 0

        def read(self, iri):
            self.reads += 1
            calls.append(f"read-{self.reads}")
            return FakeInstance()

    def serialized(resource_classes, operation):
        calls.append(("lock", str(resource_classes)))
        return operation()

    connection = SimpleNamespace(context_name="DEFAULT")
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"
    monkeypatch.setattr(instance_views, "authenticated_connection", lambda: connection)
    monkeypatch.setattr(instance_views, "StagingSystemFolderPolicy", RejectingPolicy)
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(instance_views, "run_staging_mutation", serialized)
    app = Flask(__name__)

    with app.test_request_context(
        f"/data/fasnacht/{AREA}",
        method="DELETE",
    ):
        response, status = instance_views.delete_instance.__wrapped__("fasnacht", AREA)

    assert status == 409
    assert response.get_json() == {"message": "Use the atomic StagingArea operation."}
    assert calls == [
        "read-1",
        ("lock", "fasnacht:StagingArea"),
        "read-2",
        "policy",
    ]


def test_stale_staging_delete_cannot_delete_a_concurrently_transformed_resource(
    monkeypatch,
) -> None:
    calls = []

    class FakeInstance:
        def __init__(self, resource_class):
            self.name = Xsd_QName(resource_class, validate=False)

        def delete(self):
            calls.append("delete")

    class FakeFactory:
        def __init__(self, con, project):
            self.instances = iter(
                (
                    FakeInstance("shared:StagingMediaObject"),
                    FakeInstance("fasnacht:ArchiveMediaObject"),
                )
            )

        def read(self, iri):
            instance = next(self.instances)
            calls.append(str(instance.name))
            return instance

    def serialized(resource_classes, operation):
        calls.append(("lock", str(resource_classes)))
        return operation()

    connection = SimpleNamespace(context_name="DEFAULT")
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"
    monkeypatch.setattr(instance_views, "authenticated_connection", lambda: connection)
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(instance_views, "run_staging_mutation", serialized)
    app = Flask(__name__)

    with app.test_request_context(
        f"/data/fasnacht/{USER_FOLDER}",
        method="DELETE",
    ):
        response, status = instance_views.delete_instance.__wrapped__(
            "fasnacht", USER_FOLDER
        )

    assert status == 409
    assert response.get_json() == {
        "message": "The resource class changed while the Staging operation was waiting."
    }
    assert calls == [
        "shared:StagingMediaObject",
        ("lock", "shared:StagingMediaObject"),
        "fasnacht:ArchiveMediaObject",
    ]


def test_legacy_admin_create_cannot_bypass_staging_policy(monkeypatch) -> None:
    calls = []

    class FakeProject:
        @staticmethod
        def read(*, con, projectIri_SName):
            return SimpleNamespace(projectShortName=projectIri_SName)

    class FakeDataModel:
        @staticmethod
        def read(con, project, ignore_cache=True):
            return object()

    class FakeInstance:
        iri = Iri("urn:uuid:00000000-0000-0000-0000-000000000308")

        def create(self):
            calls.append("create")

    class FakeFactory:
        def __init__(self, con, project):
            pass

        def createObjectInstance(self, resource):
            return lambda **data: FakeInstance()

    class RejectingPolicy:
        def __init__(self, connection, project):
            calls.append(("policy-context", project))

        def assert_create_allowed(self, resource_class, data):
            calls.append(("policy", resource_class))
            if resource_class == "shared:StagingFolder":
                raise StagingStructureConflict("Reserved Staging folder rejected.")

    def serialized(resource_classes, operation):
        calls.append(("lock", resource_classes))
        return operation()

    monkeypatch.setattr(resource_views, "authenticated_connection", object)
    monkeypatch.setattr(resource_views, "Project", FakeProject)
    monkeypatch.setattr(resource_views, "DataModel", FakeDataModel)
    monkeypatch.setattr(resource_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(resource_views, "StagingSystemFolderPolicy", RejectingPolicy)
    monkeypatch.setattr(resource_views, "run_staging_mutation", serialized)
    app = Flask(__name__)

    with app.test_request_context(
        "/admin/fasnacht/shared:StagingFolder",
        method="PUT",
        json={"schema:name": ["Mobile"]},
    ):
        response, status = resource_views.create_resource.__wrapped__(
            "fasnacht", "shared:StagingFolder"
        )

    assert status == 409
    assert response.get_json() == {"message": "Reserved Staging folder rejected."}
    assert calls == [
        ("lock", "shared:StagingFolder"),
        ("policy-context", "fasnacht"),
        ("policy", "shared:StagingFolder"),
    ]

    calls.clear()
    with app.test_request_context(
        "/admin/fasnacht/fasnacht:Place",
        method="PUT",
        json={"schema:name": ["Ordinary resource"]},
    ):
        response, status = resource_views.create_resource.__wrapped__(
            "fasnacht", "fasnacht:Place"
        )

    assert status == 200
    assert response.get_json() == {"message": "OK", "iri": str(FakeInstance.iri)}
    assert calls == [("lock", "fasnacht:Place"), "create"]


def test_zip_import_commit_uses_the_shared_staging_write_lease(monkeypatch) -> None:
    calls = []
    job = SimpleNamespace(to_dict=lambda: {"state": "IMPORTED"})

    class FakeService:
        def commit_import(self, import_id, payload):
            calls.append(("commit", import_id, payload))
            return job, "event-id", ({"iri": "urn:uuid:resource"},)

    def serialized(resource_classes, operation):
        calls.append(("lock", resource_classes))
        return operation()

    monkeypatch.setattr(import_views, "_internal_service", FakeService)
    monkeypatch.setattr(import_views, "run_staging_mutation", serialized)
    monkeypatch.setattr(
        import_views, "_attempt_notification", lambda service, value: value
    )
    monkeypatch.setattr(import_views, "log_import_event", lambda *args, **kwargs: None)
    app = Flask(__name__)
    payload = {"eventId": "event-id"}

    with app.test_request_context(
        "/internal/imports/import-id/commit", method="POST", json=payload
    ):
        response = import_views.commit_staging_import.__wrapped__("import-id")

    assert response.get_json() == {
        "eventId": "event-id",
        "job": {"state": "IMPORTED"},
        "resources": [{"iri": "urn:uuid:resource"}],
    }
    assert calls == [
        ("lock", "shared:StagingMediaObject"),
        ("commit", "import-id", payload),
    ]


@pytest.mark.parametrize(
    ("method", "path_suffix", "payload", "expected_kind"),
    [
        ("DELETE", "", None, "staging_deleted"),
        (
            "POST",
            "",
            {"shared:inStagingFolder": "urn:uuid:00000000-0000-4000-8000-000000000401"},
            "moved",
        ),
        (
            "POST",
            "/transform",
            {
                "targetClass": "fasnacht:ArchiveMediaObject",
                "preserveClass": "shared:MediaObject",
            },
            "archived",
        ),
    ],
)
def test_mobile_staging_mutations_append_lifecycle_inside_oldap_transaction(
    monkeypatch, method, path_suffix, payload, expected_kind
) -> None:
    appended = []
    resource = Iri("urn:uuid:00000000-0000-4000-8000-000000000402")

    class RecordingOutbox:
        def __init__(self, connection):
            assert connection == "active-transaction"

        def append_to_active_transaction(self, **facts):
            appended.append(facts)

    class FakeInstance:
        name = Xsd_QName("shared:StagingMediaObject", validate=False)
        iri = resource
        properties = {
            Xsd_QName("shared:inStagingFolder", validate=False): SimpleNamespace(
                datatype=None
            )
        }

        def get(self, key):
            if str(key) == "shared:checksum":
                return {"a" * 64}
            return None

        def __setitem__(self, key, value):
            pass

        def delete(self, *, before_commit=None):
            before_commit("active-transaction")

        def update(self, *, before_commit=None):
            before_commit("active-transaction")

        def transform_class(self, target_class, **kwargs):
            kwargs["before_commit"]("active-transaction")
            return SimpleNamespace(iri=resource, name=Xsd_QName(target_class))

    class FakeFactory:
        def __init__(self, con, project):
            pass

        def read(self, iri):
            return FakeInstance()

    connection = SimpleNamespace(context_name="DEFAULT")
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"
    monkeypatch.setattr(instance_views, "authenticated_connection", lambda: connection)
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(
        instance_views, "GraphDbMobileMediaLifecycleOutbox", RecordingOutbox
    )
    monkeypatch.setattr(
        instance_views, "run_staging_mutation", lambda unused, operation: operation()
    )
    app = Flask(__name__)

    with app.test_request_context(
        f"/data/fasnacht/{resource}{path_suffix}", method=method, json=payload
    ):
        if path_suffix:
            response, status = instance_views.transform_instance.__wrapped__(
                "fasnacht", str(resource)
            )
        elif method == "POST":
            response, status = instance_views.update_instance.__wrapped__(
                "fasnacht", str(resource)
            )
        else:
            response, status = instance_views.delete_instance.__wrapped__(
                "fasnacht", str(resource)
            )

    assert status == 200
    assert len(appended) == 1
    assert appended[0]["kind"] == expected_kind
    assert appended[0]["resource_iri"] == str(resource)
    assert appended[0]["checksum"] == "sha256:" + "a" * 64


def test_mobile_delete_normalizes_only_internal_legacy_receipt_then_rechecks_in_use(
    monkeypatch,
) -> None:
    calls = []
    resource = Iri("urn:uuid:00000000-0000-4000-8000-000000000404")

    class RecordingOutbox:
        def __init__(self, connection):
            assert connection is authenticated

        def normalize_legacy_resource_reference(self, resource_iri):
            calls.append(("normalize", resource_iri))
            return True

        def append_to_active_transaction(self, **facts):
            calls.append(("append", facts["kind"]))

    class FakeInstance:
        name = Xsd_QName("shared:StagingMediaObject", validate=False)
        iri = resource

        def get(self, key):
            return {"a" * 64} if str(key) == "shared:checksum" else None

        def delete(self, *, before_commit=None):
            calls.append("delete")
            if calls.count("delete") == 1:
                raise OldapErrorInUse("internal receipt still references resource")
            before_commit(authenticated)

    class FakeFactory:
        def __init__(self, con, project):
            pass

        def read(self, iri):
            return FakeInstance()

    authenticated = SimpleNamespace(context_name="DEFAULT")
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"
    monkeypatch.setattr(
        instance_views, "authenticated_connection", lambda: authenticated
    )
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(
        instance_views, "GraphDbMobileMediaLifecycleOutbox", RecordingOutbox
    )
    monkeypatch.setattr(
        instance_views, "run_staging_mutation", lambda unused, operation: operation()
    )
    app = Flask(__name__)

    with app.test_request_context(f"/data/fasnacht/{resource}", method="DELETE"):
        response, status = instance_views.delete_instance.__wrapped__(
            "fasnacht", str(resource)
        )

    assert status == 200
    assert response.get_json() == {"message": "Instance successfully deleted"}
    assert calls == [
        "delete",
        ("normalize", str(resource)),
        "delete",
        ("append", "staging_deleted"),
    ]


def test_real_in_use_reference_remains_a_conflict_after_receipt_normalization(
    monkeypatch,
) -> None:
    resource = Iri("urn:uuid:00000000-0000-4000-8000-000000000405")
    delete_calls = 0

    class RecordingOutbox:
        def __init__(self, connection):
            pass

        def normalize_legacy_resource_reference(self, resource_iri):
            return True

    class FakeInstance:
        name = Xsd_QName("shared:StagingMediaObject", validate=False)
        iri = resource

        def get(self, key):
            return {"a" * 64} if str(key) == "shared:checksum" else None

        def delete(self, *, before_commit=None):
            nonlocal delete_calls
            delete_calls += 1
            raise OldapErrorInUse("a real resource still references this medium")

    class FakeFactory:
        def __init__(self, con, project):
            pass

        def read(self, iri):
            return FakeInstance()

    authenticated = SimpleNamespace(context_name="DEFAULT")
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"
    monkeypatch.setattr(
        instance_views, "authenticated_connection", lambda: authenticated
    )
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(
        instance_views, "GraphDbMobileMediaLifecycleOutbox", RecordingOutbox
    )
    monkeypatch.setattr(
        instance_views, "run_staging_mutation", lambda unused, operation: operation()
    )
    app = Flask(__name__)

    with app.test_request_context(f"/data/fasnacht/{resource}", method="DELETE"):
        response, status = instance_views.delete_instance.__wrapped__(
            "fasnacht", str(resource)
        )

    assert status == 409
    assert "real resource" in response.get_json()["message"]
    assert delete_calls == 2


def test_invalid_legacy_mobile_receipt_returns_structured_service_error(
    monkeypatch,
) -> None:
    resource = Iri("urn:uuid:00000000-0000-4000-8000-000000000406")

    class InvalidOutbox:
        def __init__(self, connection):
            pass

        def normalize_legacy_resource_reference(self, resource_iri):
            raise MobileMediaLifecycleError("receipt is contradictory")

    class FakeInstance:
        name = Xsd_QName("shared:StagingMediaObject", validate=False)
        iri = resource

        def get(self, key):
            return {"a" * 64} if str(key) == "shared:checksum" else None

        def delete(self, *, before_commit=None):
            raise OldapErrorInUse("internal receipt references resource")

    class FakeFactory:
        def __init__(self, con, project):
            pass

        def read(self, iri):
            return FakeInstance()

    authenticated = SimpleNamespace(context_name="DEFAULT")
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"
    monkeypatch.setattr(
        instance_views, "authenticated_connection", lambda: authenticated
    )
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(
        instance_views, "GraphDbMobileMediaLifecycleOutbox", InvalidOutbox
    )
    monkeypatch.setattr(
        instance_views, "run_staging_mutation", lambda unused, operation: operation()
    )
    app = Flask(__name__)

    with app.test_request_context(f"/data/fasnacht/{resource}", method="DELETE"):
        response, status = instance_views.delete_instance.__wrapped__(
            "fasnacht", str(resource)
        )

    assert status == 503
    assert response.get_json() == {
        "message": "Mobile media lifecycle state is unavailable."
    }


def test_non_archive_staging_transform_does_not_emit_archive_lifecycle(
    monkeypatch,
) -> None:
    class FakeInstance:
        name = Xsd_QName("shared:StagingMediaObject", validate=False)
        iri = Iri("urn:uuid:00000000-0000-4000-8000-000000000403")

        def transform_class(self, target_class, **kwargs):
            assert "before_commit" not in kwargs
            return SimpleNamespace(iri=self.iri, name=Xsd_QName(target_class))

    class FakeFactory:
        def __init__(self, con, project):
            pass

        def read(self, iri):
            return FakeInstance()

    connection = SimpleNamespace(context_name="DEFAULT")
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"
    monkeypatch.setattr(instance_views, "authenticated_connection", lambda: connection)
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", FakeFactory)
    monkeypatch.setattr(
        instance_views, "run_staging_mutation", lambda unused, operation: operation()
    )
    app = Flask(__name__)
    payload = {
        "targetClass": "fasnacht:Place",
        "preserveClass": "oldap:Thing",
    }

    with app.test_request_context(
        f"/data/fasnacht/{FakeInstance.iri}/transform", method="POST", json=payload
    ):
        response, status = instance_views.transform_instance.__wrapped__(
            "fasnacht", str(FakeInstance.iri)
        )

    assert status == 200


@pytest.mark.parametrize(
    ("current_class", "current_asset", "current_folder", "expected_status"),
    [
        ("shared:StagingMediaObject", "asset", TRASH, 200),
        ("shared:StagingMediaObject", "newAsset", TRASH, 409),
        ("shared:StagingMediaObject", "asset", MOBILE, 409),
        ("shared:MediaObject", "asset", TRASH, 409),
    ],
)
def test_trash_delete_rechecks_current_resource_under_lock(
    monkeypatch, current_class, current_asset, current_folder, expected_status
):
    """A concurrent restore, transform or changed asset must survive a stale selection."""
    from contextlib import contextmanager

    events = []
    active = False
    con = SimpleNamespace(context_name="DEFAULT", transaction_query=lambda _: None)
    Context(name="DEFAULT")["fasnacht"] = "http://oldap.org/fasnacht#"

    @contextmanager
    def transaction(connection):
        nonlocal active
        assert connection is con and events == ["lock"]
        active = True
        try:
            yield
        finally:
            active = False

    def read(iri):
        values = {"shared:assetId": [current_asset], "shared:inStagingFolder": [current_folder],
                  "shared:inStagingArea": [AREA]}
        def delete():
            assert active
            events.append("delete")
        return SimpleNamespace(
            name=Xsd_QName(current_class if active else "shared:StagingMediaObject", validate=False),
            get=lambda key: values.get(str(key)), delete=delete, iri=iri,
        )

    def membership(area, folder, expected, *, query):
        assert query is con.transaction_query
        assert active and area == AREA and expected == TRASH
        if folder != expected:
            raise StagingStructureConflict("restored")

    def locked(resource_class, operation):
        assert resource_class == instance_views.STAGING_MEDIA_CLASS
        events.append("lock")
        return operation()

    monkeypatch.setattr(instance_views, "authenticated_connection", lambda: con)
    monkeypatch.setattr(instance_views, "resource_transaction", transaction)
    monkeypatch.setattr(instance_views, "run_staging_mutation", locked)
    monkeypatch.setattr(instance_views, "ResourceInstanceFactory", lambda **kwargs: SimpleNamespace(read=read))
    monkeypatch.setattr(instance_views, "StagingSystemFolderPolicy", lambda *_: SimpleNamespace(assert_trash_membership=membership))
    app = Flask(__name__)
    app.register_blueprint(instance_views.staging_trash_bp)
    with app.test_request_context(
        "/staging/fasnacht/trash-media/fasnacht:Fixture",
        method="DELETE", query_string={"expectedTrashFolderIri": TRASH, "expectedAssetId": "asset"},
    ):
        endpoint, params = app.url_map.bind("localhost").match("/staging/fasnacht/trash-media/fasnacht:Fixture", method="DELETE")
        response, status = app.view_functions[endpoint].__wrapped__(**params)
        if status == 200:
            assert response.get_json() == {"iri": "fasnacht:Fixture", "assetId": "asset"}
    assert status == expected_status
    assert events == (["lock", "delete"] if status == 200 else ["lock"])
