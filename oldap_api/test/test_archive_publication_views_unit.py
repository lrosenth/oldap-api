"""Publication route dispatch, request forwarding and non-disclosing errors."""

import unittest
from unittest.mock import MagicMock, patch
from flask import Flask
from oldap_api.views import archive_publication_views as views
from oldaplib.src.helpers.oldaperror import OldapErrorNoPermission


class PublicationViewsTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.register_blueprint(views.archive_publication_bp)
        for name, handler in list(self.app.view_functions.items()):
            if name.startswith("archive_publication."):
                self.app.view_functions[name] = handler.__wrapped__
        self.client = self.app.test_client()

    def test_all_endpoints_use_shared_service_and_no_store(self):
        service = MagicMock()
        service.capabilities.return_value = {"enabled": False, "canPublish": False}
        service.preview.return_value = {
            "revision": "a" * 64,
            "resources": [],
            "resourceIri": "urn:test:item",
        }
        service.apply.return_value = service.operation.return_value = {
            "state": "committed",
            "resourceIris": [],
            "operationId": "00000000-0000-4000-8000-000000000001",
        }
        with patch.object(
            views, "authenticated_connection", return_value=object()
        ), patch.object(views, "publication_service", return_value=service):
            for path, method, body in [
                ("capabilities?resourceIri=urn:test:item", "get", None),
                (
                    "preview",
                    "post",
                    {"resourceIri": "urn:test:item", "permission": "DATA_VIEW"},
                ),
                (
                    "apply",
                    "post",
                    {
                        "resourceIri": "urn:test:item",
                        "permission": "DATA_VIEW",
                        "revision": "a" * 64,
                    },
                ),
                ("operations/00000000-0000-4000-8000-000000000001", "get", None),
            ]:
                response = getattr(self.client, method)(
                    "/archive/museum/publication/" + path,
                    json=body,
                    headers={"Idempotency-Key": "00000000-0000-4000-8000-000000000001"},
                )
                self.assertEqual(response.status_code, 200, response.json)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
        service.capabilities.assert_called_once_with("urn:test:item")
        self.assertEqual(
            service.apply.call_args.args[1], "00000000-0000-4000-8000-000000000001"
        )

    def test_catalogue_forwards_checked_model_and_metadata(self):
        service = MagicMock()
        service.catalogue_image.return_value = {"iri": "urn:test:image", "resourceClass": "fasnacht:ArchiveMediaObject"}
        path = "/archive/fasnacht/catalogue-image/urn:test:image"
        body = {"archiveUnitIri": "urn:test:unit", "expectedModificationDate": "2026-12-10T09:00:00Z",
                "expectedSourceClass": "fasnacht:MediaLibraryObject", "targetClass": "fasnacht:ArchiveMediaObject",
                "draftStatus": "urn:test:in-progress", "properties": {"schema:name": ["Picture@en"]}}
        with patch.object(views, "publication_service", return_value=service):
            self.assertEqual(self.client.post(path, json=body).status_code, 200)
            self.assertEqual(service.catalogue_image.call_args.args[:2], ("urn:test:image", "urn:test:unit"))
            self.assertEqual(service.catalogue_image.call_args.args[3], body["properties"])
            self.assertEqual(service.catalogue_image.call_args.kwargs["source_class"], "fasnacht:MediaLibraryObject")
            for invalid in ({**body, "attachedToRole": {}}, {**body, "expectedModificationDate": "yesterday"},
                            {**body, "properties": []}):
                self.assertEqual(self.client.post(path, json=invalid).status_code, 400)
            self.assertEqual(service.catalogue_image.call_count, 1)

    def test_denied_dependencies_do_not_disclose_identity(self):
        service = MagicMock()
        service.preview.side_effect = OldapErrorNoPermission("urn:secret:item")
        with patch.object(
            views, "authenticated_connection", return_value=object()
        ), patch.object(views, "publication_service", return_value=service):
            response = self.client.post("/archive/museum/publication/preview", json={})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("urn:secret", response.text)

    def test_invalid_json_is_rejected(self):
        with patch.object(
            views, "authenticated_connection", return_value=object()
        ), patch.object(views, "publication_service"):
            response = self.client.post("/archive/museum/publication/preview", json=[])
        self.assertEqual(response.status_code, 400)

    def test_full_factory_authentication_and_dispatch(self):
        from oldap_api.factory import factory

        app = factory()
        adapter = app.url_map.bind("localhost")
        for iri in ("fasnacht:Image", "http://museum.example/pictures/1"):
            path = "/archive/fasnacht/catalogue-image/" + iri
            self.assertEqual(adapter.match(path, method="POST")[0], "archive_publication.catalogue_image")
            self.assertEqual(app.test_client().post(path).status_code, 401)
        for suffix, method, endpoint in [
            ("capabilities", "GET", "capabilities"),
            ("preview", "POST", "preview"),
            ("apply", "POST", "apply"),
            ("link/preview", "POST", "preview_link"),
            ("link/apply", "POST", "apply_link"),
            ("operations/id", "GET", "operation"),
        ]:
            path = "/archive/museum/publication/" + suffix
            self.assertEqual(
                adapter.match(path, method=method)[0], "archive_publication." + endpoint
            )
            self.assertEqual(
                app.test_client().open(path, method=method).status_code, 401
            )

    def test_publication_rejects_glb_identity_overrides(self):
        """A publication command may not reclassify the reviewed archive asset."""
        with (
            patch.object(views, "authenticated_connection", return_value=object()),
            patch("oldaplib.src.archive_repository.ResourceInstanceFactory"),
            patch(
                "oldaplib.src.archive_publication.resource_transaction"
            ) as transaction,
        ):
            response = self.client.post(
                "/archive/museum/publication/apply",
                json={
                    "resourceIri": "urn:test:model",
                    "permission": "DATA_VIEW",
                    "revision": "a" * 64,
                    "shared:originalMimeType": "model/gltf-binary",
                },
                headers={"Idempotency-Key": "00000000-0000-4000-8000-000000000001"},
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json["code"], "INVALID_REQUEST")
        transaction.assert_not_called()

    def test_published_link_review_and_commit(self):
        """Only an additive command and its reviewed revision reach the service."""
        service = MagicMock()
        route = "/archive/museum/publication/link/"
        pair = {"mediaIri": "urn:test:medium", "parentIri": "urn:test:object"}
        key = "00000000-0000-4000-8000-000000000002"
        command = {**pair, "revision": "a" * 64}
        service.preview_link.return_value = {**command, "alreadyLinked": False}
        service.apply_link.return_value = {
            **pair,
            "operationId": key,
            "state": "committed",
            "alreadyLinked": False,
        }
        with patch.object(views, "publication_service", return_value=service):
            preview = self.client.post(route + "preview", json=pair)
            result = self.client.post(
                route + "apply", json=command, headers={"Idempotency-Key": key}
            )
        for response, method in (
            (preview, service.preview_link),
            (result, service.apply_link),
        ):
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json, method.return_value)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
        service.preview_link.assert_called_once_with(pair)
        service.apply_link.assert_called_once_with(command, key)

    def test_published_link_rejects_invalid_targets_and_mutation_fields(self):
        """Bad inputs and missing keys fail before the library opens a transaction."""
        route = "/archive/museum/publication/link/"
        pair = {"mediaIri": "urn:test:medium", "parentIri": "urn:test:object"}
        command = {**pair, "revision": "a" * 64}
        headers = {"Idempotency-Key": "00000000-0000-4000-8000-000000000002"}
        with (
            patch.object(views, "authenticated_connection", return_value=object()),
            patch("oldaplib.src.archive_repository.ResourceInstanceFactory"),
            patch(
                "oldaplib.src.archive_publication.resource_transaction"
            ) as transaction,
        ):
            for invalid in (
                pair["mediaIri"],
                None,
                [],
                "relative",
                "http://[",
                "urn:test:<medium>",
            ):
                for endpoint in ("preview", "apply"):
                    response = self.client.post(
                        route + endpoint,
                        json={**pair, "parentIri": invalid},
                        headers=headers,
                    )
                    self.assertEqual(response.status_code, 400)
            for invalid in (
                pair,
                {**command, "permission": "DATA_VIEW"},
                {**command, "revision": ""},
            ):
                self.assertEqual(
                    self.client.post(
                        route + "apply", json=invalid, headers=headers
                    ).status_code,
                    400,
                )
            self.assertEqual(
                self.client.post(route + "apply", json=command).status_code, 400
            )
            transaction.assert_not_called()

    def test_published_link_rejects_oversize_payload_and_hides_denied_targets(self):
        """The shared envelope must not disclose resource or role details."""
        service = MagicMock()
        pair = {"mediaIri": "urn:test:medium", "parentIri": "urn:test:object"}
        route = "/archive/museum/publication/link/preview"
        service.preview_link.side_effect = OldapErrorNoPermission("urn:private:role")
        with patch.object(views, "publication_service", return_value=service):
            oversized = self.client.post(
                route, json={**pair, "parentIri": "urn:test:" + "a" * 8192}
            )
            self.assertEqual(oversized.status_code, 413)
            denied = self.client.post(route, json=pair)
            self.assertEqual(denied.status_code, 403)
            self.assertNotIn("urn:private", denied.text)
            self.assertEqual(denied.headers["Cache-Control"], "no-store")
        service.preview_link.assert_called_once_with(pair)
