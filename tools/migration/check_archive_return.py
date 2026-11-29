"""End-to-end archive return using only owned Jena, Redis and HTTP fixtures."""

import json
import os
from unittest.mock import patch
from uuid import uuid4


def check_archive_return(call, check, create_connection, output):
    """Catalogue a staged asset, detect uses, return it and replay its receipt.

    The caller owns the HTTP service, dataset, Redis and credentials. All user
    workflows use authenticated HTTP. SPARQL readback checks stored grants and
    links independently of response serialization.
    """
    base = "https://example.org/demo/"
    call("PUT", "/admin/datamodel/demo")
    call(
        "PUT",
        "/admin/datamodel/demo/demo:Catalogue",
        {
            "superclass": ["oldap:Thing"],
            "properties": [{"iri": "demo:publicationStatus", "class": "oldap:Thing", "maxCount": 1}],
        },
    )
    call(
        "PUT",
        "/admin/datamodel/demo/demo:ArchiveRoot",
        {"superclass": ["demo:Catalogue"], "properties": []},
    )
    call(
        "PUT",
        "/admin/datamodel/demo/demo:ArchivePhoto",
        {
            "superclass": ["shared:MediaObject", "demo:Catalogue"],
            "properties": [
                {"iri": "demo:depictsRoot", "class": "demo:ArchiveRoot"},
                {"iri": "demo:dating", "class": "oldap:Dating"},
                {"iri": "demo:searchableText", "datatype": "xsd:string", "maxCount": 1},
                {"iri": "demo:textExtraction", "datatype": "xsd:string", "maxCount": 1},
                {
                    "iri": "demo:caption",
                    "datatype": "rdf:langString",
                    "uniqueLang": True,
                },
            ],
        },
    )
    call(
        "PUT",
        "/admin/datamodel/demo/demo:Story",
        {
            "superclass": ["oldap:Thing"],
            "properties": [
                {"iri": "demo:illustration", "class": "demo:ArchivePhoto"},
                {"iri": "demo:storyTitle", "datatype": "xsd:string", "maxCount": 1},
            ],
        },
    )
    for role in ("Editors", "Owners", "Readers"):
        call("PUT", "/admin/role/demo/" + role, {"label": [role + "@en"]})
    call(
        "PUT",
        "/admin/user/writer",
        {
            "givenName": "Test",
            "familyName": "Writer",
            "email": "writer@example.org",
            "password": "owned-writer-password",
            "inProjects": [
                {
                    "project": "https://example.org/project/demo",
                    "permissions": ["ADMIN_CREATE"],
                }
            ],
            "hasRole": {"demo:Editors": "DATA_DELETE", "demo:Owners": "DATA_DELETE"},
        },
    )
    call(
        "PUT",
        "/admin/user/visitor",
        {
            "givenName": "Public",
            "familyName": "Reader",
            "email": "visitor@example.org",
            "password": "owned-visitor-password",
            "hasRole": {"demo:Readers": "DATA_VIEW"},
            "inProjects": [{"project": "https://example.org/project/demo", "permissions": []}],
        },
    )
    visitor_token = call("POST", "/admin/auth/visitor", {"password": "owned-visitor-password"}).json()[
        "accessToken"
    ]
    visitor = {"Authorization": "Bearer " + visitor_token}
    bearer = call("POST", "/admin/auth/writer", {"password": "owned-writer-password"}).json()["accessToken"]
    writer = {"Authorization": "Bearer " + bearer}
    admin = create_connection(userId="actor", credentials="owned-fixture-password")
    prefix = """PREFIX demo: <https://example.org/demo/> PREFIX oldap: <http://oldap.org/base#>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> PREFIX shared: <http://oldap.org/shared#> """

    def stored(pattern):
        return admin.query(prefix + " ASK { GRAPH demo:data { " + pattern + " } }")["boolean"]

    policy = output / "return-policy.json"
    policy.write_text(
        json.dumps(
            {
                "projects": {
                    "demo": {
                        "enabled": True,
                        "publication": {
                            "publisherRoleIris": [base + "Editors"],
                            "rootClassIris": [base + "ArchiveRoot"],
                            "mediaClassIris": [base + "ArchivePhoto"],
                            "statusPropertyIri": base + "publicationStatus",
                            "publishedStatusIri": base + "Published",
                            "mediaToRootPropertyIri": base + "depictsRoot",
                            "publicRoleIri": base + "Readers",
                            "maxResources": 10,
                        },
                        "structureEditorRoleIris": [base + "Editors"],
                        "archiveEditorRoleIris": [base + "Editors"],
                        "cataloguedMediaClassIris": [base + "ArchivePhoto"],
                        "preparationNotePropertyIri": "https://schema.org/comment",
                    }
                }
            }
        )
    )
    with patch.dict(os.environ, {"OLDAP_ARCHIVE_POLICY_FILE": str(policy)}):
        private = {"demo:Owners": "DATA_DELETE"}
        archive = {"demo:Editors": "DATA_DELETE"}
        call(
            "PUT",
            "/data/demo/shared:StagingArea",
            {
                "iri": "area",
                "schema:name": "Workspace",
                "shared:mediaPath": "/workspace",
                "shared:stagingDefaultRole": "demo:Owners",
                "shared:stagingQuotaBytes": 1000000,
                "oldap:attachedToRole": private,
            },
            headers=writer,
        )
        for iri, name, parent in [
            ("top", "top", None),
            ("work", "Editorial", base + "top"),
        ]:
            call(
                "PUT",
                "/data/demo/shared:StagingFolder",
                {
                    "iri": iri,
                    "schema:name": name,
                    "shared:inStagingArea": base + "area",
                    **({"shared:inStagingFolder": parent} if parent else {}),
                    "oldap:attachedToRole": private,
                },
                headers=writer,
            )
        call(
            "PUT",
            "/data/demo/shared:ArchiveUnit",
            {
                "iri": "unit",
                "schema:name": ["Collection@en"],
                "shared:archiveLevel": "shared:Fonds",
                "oldap:attachedToRole": archive,
            },
            headers=writer,
        )
        call(
            "PUT",
            "/data/demo/shared:StagingMediaObject",
            {
                "iri": "photo",
                "dcterms:type": "dcmitype:StillImage",
                "shared:mediaAccessMode": "local",
                "shared:protocol": "iiif",
                "shared:assetId": "original123",
                "shared:originalName": "image.jpg",
                "shared:path": "/workspace",
                "shared:derivativeName": "thumb.jpg",
                "shared:inStagingArea": base + "area",
                "shared:inStagingFolder": "demo:work",
                "shared:stagingStatus": "shared:StagingStatusNew",
                "oldap:attachedToRole": private,
            },
            headers=writer,
        )
        route = "/archive/demo/return-to-staging/"
        media = {"mediaIri": base + "photo"}
        check(
            "A fresh staging medium has no pending catalogue fields",
            call("POST", route + "draft", media, headers=writer).json() == {"properties": {}},
        )
        link = {"resourceIri": "demo:unit", "property": "shared:hasMediaObject"}
        transform = {
            "targetClass": "demo:ArchivePhoto",
            "expectedSourceClass": "shared:StagingMediaObject",
            "preserveClass": "shared:MediaObject",
            "properties": {
                "demo:caption": ["Fotografie@de"],
                "demo:dating": "1930",
                "demo:searchableText": ["Fasnacht 1930"],
                "demo:textExtraction": [json.dumps({"extractor": "acceptance", "pages": [1]})],
            },
            "attachedToRole": archive,
            "linkFrom": link,
        }
        call("POST", "/data/demo/demo:photo/transform", transform, headers=writer)
        check(
            "Cataloguing retains a working-folder reference and attaches the archive unit",
            stored(
                "demo:work shared:referencedMediaObject demo:photo . demo:unit shared:hasMediaObject demo:photo"
            ),
        )

        structured = {**writer, "Accept": "application/json; dating=structured"}
        # Model an imported uncertain date with an identified chronological relation.
        admin.update_query(prefix + """
            PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
            INSERT { GRAPH demo:data {
                ?date oldap:verbatimDate "um 1930" ; oldap:before <urn:owned:later-date> .
                <urn:owned:later-date> a oldap:Dating ; oldap:normalizedStart "1940-01-01"^^xsd:date ;
                    oldap:normalizedEnd "1940-12-31"^^xsd:date ; oldap:datePrecision oldap:YearPrecision ;
                    oldap:inCalendar oldap:GregorianCalendar .
            } } WHERE { GRAPH demo:data { demo:photo demo:dating ?date } }
        """)
        original = call("GET", "/data/demo/demo:photo", headers=structured).json()
        archived_dates = original["demo:dating"]
        check(
            "The source archive date has a verbatim label and linked date",
            archived_dates[0]["verbatimDate"] == "um 1930"
            and archived_dates[0]["before"] == ["urn:owned:later-date"],
        )

        def preview():
            return call("POST", route + "preview", media, headers=writer).json()

        call(
            "PUT",
            "/data/demo/demo:ArchiveRoot",
            {"iri": "depicted", "oldap:attachedToRole": archive},
            headers=writer,
        )
        call(
            "POST",
            "/data/demo/demo:photo",
            {"demo:depictsRoot": ["demo:depicted"]},
            headers=writer,
        )
        check(
            "An outgoing catalogue relationship identifies the archive object's use",
            any(b.get("iri") == base + "depicted" for b in preview()["blockers"]),
        )
        call("POST", "/data/demo/demo:photo", {"demo:depictsRoot": None}, headers=writer)
        publish = {"resourceIri": base + "photo", "permission": "DATA_VIEW"}
        pub_review = call("POST", "/archive/demo/publication/preview", publish, headers=writer).json()
        call(
            "POST",
            "/archive/demo/publication/apply",
            {**publish, "revision": pub_review["revision"]},
            headers={**writer, "Idempotency-Key": str(uuid4())},
        )
        check(
            "The published medium is visible to a user with just the public role",
            call("GET", "/data/demo/demo:photo", headers=visitor).json()["demo:publicationStatus"]
            == ["demo:Published"],
        )
        clean = preview()
        check(
            "The review shows the original working folder and authorized catalogue placement",
            [row["iri"] for row in clean["targetFolders"]] == [base + "work"]
            and [row["iri"] for row in clean["archivePlacements"]] == [base + "unit"]
            and not clean["blockers"]
            and not clean["hasHiddenBlockers"],
        )

        def set_workspace_permission(before, after):
            # Change only the scoped synthetic area grant to exercise both UI choices.
            admin.update_query(prefix + f"""
                WITH demo:data DELETE {{ ?g oldap:hasDataPermission oldap:{before} }}
                INSERT {{ ?g oldap:hasDataPermission oldap:{after} }}
                WHERE {{ ?g rdf:reifies <<( demo:area oldap:attachedToRole demo:Owners )>> ;
                            oldap:hasDataPermission oldap:{before} }}
            """)

        set_workspace_permission("DATA_DELETE", "DATA_UPDATE")
        limited_target = preview()
        check(
            "A target with update-only workspace access advertises the exact grant",
            limited_target["targetFolders"][0]["defaultRolePermission"] == "DATA_UPDATE"
            and clean["targetFolders"][0]["defaultRolePermission"] == "DATA_DELETE"
            and limited_target["revision"] != clean["revision"],
        )
        set_workspace_permission("DATA_UPDATE", "DATA_DELETE")
        annotated = (
            'GRAPH demo:data { demo:attribution rdf:reifies <<( demo:photo demo:caption "Fotografie"@de )>> }'
        )
        admin.update_query(prefix + " INSERT DATA { " + annotated + " }")
        limited = preview()
        check(
            "A business annotation blocks the return before a transform is attempted",
            any(item.get("reason") == "ANNOTATED_MEDIUM" for item in limited["blockers"]),
        )
        admin.update_query(prefix + " DELETE DATA { " + annotated + " }")
        # This use lives outside the project and the reviewer cannot read its identity.
        foreign = (
            "GRAPH <urn:owned:foreign-project> { <urn:owned:hidden-story> demo:illustration demo:photo }"
        )
        admin.update_query(prefix + " INSERT DATA { " + foreign + " }")
        hidden = preview()
        check(
            "A protected usage blocks the return without exposing its identity",
            hidden["hasHiddenBlockers"] and "hidden-story" not in json.dumps(hidden),
        )
        stale = {
            **media,
            "targetFolderIri": base + "work",
            "revision": clean["revision"],
        }
        rejected = call(
            "POST",
            route + "apply",
            stale,
            headers={**writer, "Idempotency-Key": str(uuid4())},
            status=409,
        )
        check(
            "A new reference invalidates an otherwise unchanged review",
            rejected.json()["code"] == "STALE_REVIEW",
        )
        admin.update_query(prefix + " DELETE DATA { " + foreign + " }")
        call("DELETE", "/data/demo/demo:photo", headers=writer, status=409)
        call(
            "PUT",
            "/data/demo/demo:Story",
            {
                "iri": "usage",
                "demo:storyTitle": "Existing use",
                "demo:illustration": "demo:photo",
                "oldap:attachedToRole": archive,
            },
            headers=writer,
        )
        blocked = preview()
        check(
            "A visible story use is identified",
            any(
                item.get("iri") == base + "usage" and item.get("property") == "demo:illustration"
                for item in blocked["blockers"]
            ),
        )
        body = {
            **media,
            "targetFolderIri": base + "work",
            "revision": blocked["revision"],
        }
        call(
            "POST",
            route + "apply",
            body,
            headers={**writer, "Idempotency-Key": str(uuid4())},
            status=409,
        )
        check(
            "A blocked return leaves the archive type and placements untouched",
            stored("demo:photo a demo:ArchivePhoto . demo:unit shared:hasMediaObject demo:photo"),
        )
        call("DELETE", "/data/demo/demo:usage", headers=writer)
        review = preview()
        body["revision"] = review["revision"]
        headers = {**writer, "Idempotency-Key": str(uuid4())}
        first = call("POST", route + "apply", body, headers=headers).json()
        check(
            "An identical retry returns the committed result",
            call("POST", route + "apply", body, headers=headers).json() == first,
        )
        call("GET", "/data/demo/demo:photo", headers=visitor, status=404)
        check(
            "Returning the published medium revokes public reads and removes its status",
            not stored("demo:photo demo:publicationStatus ?value"),
        )
        result = call("GET", "/data/demo/demo:photo", headers=writer).json()
        check(
            "Return preserves the asset identity and places the same medium in its workspace",
            result["shared:assetId"] == ["original123"]
            and result["shared:path"] == ["/workspace"]
            and result["shared:originalName"] == ["image.jpg"]
            and result["shared:derivativeName"] == ["thumb.jpg"]
            and result["shared:inStagingFolder"] == ["demo:work"]
            and result["rdf:type"] == ["shared:StagingMediaObject"],
        )
        check(
            "Return removes archive memberships and grants and installs the workspace grant",
            stored(
                "demo:photo oldap:attachedToRole demo:Owners . ?g rdf:reifies <<( demo:photo oldap:attachedToRole demo:Owners )>> ; "
                "oldap:hasDataPermission oldap:DATA_DELETE . FILTER NOT EXISTS {demo:photo oldap:attachedToRole demo:Readers} "
                "FILTER NOT EXISTS {demo:unit shared:hasMediaObject demo:photo} FILTER NOT EXISTS {demo:work shared:referencedMediaObject demo:photo}"
            ),
        )
        draft = call("POST", route + "draft", media, headers=writer).json()["properties"]
        check(
            "The private draft retains the original language tag and structured dating",
            draft["demo:caption"] == ["Fotografie@de"]
            and draft["demo:dating"] == archived_dates
            and "demo:publicationStatus" not in draft,
        )
        # The editor requests every returned field it did not change, including fields without controls.
        restored = sorted(set(draft) - {"demo:caption"})
        assert {"demo:dating", "demo:searchableText", "demo:textExtraction"} <= set(restored)
        recatalogue = {
            **transform,
            "properties": {
                "demo:caption": ["Korrigierter Titel@de"],
                **{key: {"useReturnedValue": True} for key in restored},
            },
        }
        call("POST", "/data/demo/demo:photo/transform", recatalogue, headers=writer)
        current = call("GET", "/data/demo/demo:photo", headers=structured).json()
        check(
            "Recataloguing restores the linked date and OCR values byte-for-byte, alongside the edited title",
            current["demo:caption"] == ["Korrigierter Titel@de"]
            and all(current[key] == original[key] for key in restored)
            and current["shared:assetId"] == original["shared:assetId"]
            and stored(
                "demo:work shared:referencedMediaObject demo:photo . demo:unit shared:hasMediaObject demo:photo"
            ),
        )
        call("GET", "/data/demo/demo:photo", headers=visitor, status=404)
        second = {**body, "revision": preview()["revision"]}
        call("POST", route + "apply", second, headers={**writer, "Idempotency-Key": str(uuid4())})
        draft = call("POST", route + "draft", media, headers=writer).json()["properties"]
        check(
            "A second return retains the recatalogued values",
            all(draft[key] == current[key] for key in ["demo:caption", *restored]),
        )
        call("DELETE", "/data/demo/demo:photo", headers=writer)
        call("GET", "/data/demo/demo:photo", headers=writer, status=404)
        check(
            "Permanent deletion from staging clears the private draft",
            not admin.query(
                "ASK { GRAPH <urn:oldap:archive-operations> { ?s <urn:oldap:archive:return-draft> ?value }}"
            )["boolean"],
        )
