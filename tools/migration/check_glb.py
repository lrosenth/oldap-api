"""GLB and SPZ acceptance on the Fasnacht probe's disposable API, Jena and Redis."""

from contextlib import contextmanager, ExitStack
import hashlib
import io
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4
import zipfile

import requests

WORKSPACE = Path(__file__).resolve().parents[3]
MEDIA = WORKSPACE / "oldap-mediaserver"
NS = "http://fasnacht.digital/ns/"
AREA = NS + "ModelArea"
FOLDER = NS + "ModelFolder"
UNIT = NS + "ModelUnit"
TARGET = {"stagingAreaIri": AREA, "stagingFolderIri": FOLDER}


def _port():
    """Choose an ephemeral loopback port for an owned subprocess."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def media_services(base, output, *, splats=False):
    """Run the sibling mediahelper and Caddy on loopback with private storage."""
    helper, proxy = _port(), _port()
    origin = f"http://127.0.0.1:{proxy}"
    config = output / "glb.Caddyfile"
    text = (MEDIA / "Caddyfile").read_text()
    config.write_text(
        text.replace("{\n", "{\n admin off\n", 1)
        .replace(":{$CADDY_PORT:8088}", f"http://127.0.0.1:{proxy}")
        .replace("encode zstd gzip", "bind 127.0.0.1\n encode zstd gzip")
        .replace("mediaserver:8000", f"127.0.0.1:{helper}")
    )
    with ExitStack() as stack:
        stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "OLDAP_ARCHIVE_POLICY_FILE": str(
                        WORKSPACE / "oldap-setup/files/jena-home-archive-policy.json"
                    ),
                    "OLDAP_MEDIA_TOKEN_TTL_SECONDS": "6",
                    "OLDAP_MEDIA_INTERNAL_URL": origin,
                    "OLDAP_MEDIA_EXPORT_URL": origin,
                    "OLDAP_EXPORT_SERVICE_JWT_SECRET": secrets.token_urlsafe(40),
                    "OLDAP_EXPORT_DOWNLOAD_JWT_SECRET": secrets.token_urlsafe(40),
                    "OLDAP_EXPORT_SERVICE_USER": "modelworker",
                    "OLDAP_EXPORT_SERVICE_PASSWORD": secrets.token_urlsafe(24),
                    "OLDAP_EXPORT_EMAIL_BACKEND": "console",
                    "OLDAP_PUBLIC_APP_URL": origin,
                },
            )
        )
        env = {
            key: os.environ[key]
            for key in (
                "PATH",
                "OLDAP_MEDIA_JWT_SECRET",
                "OLDAP_ACCESS_JWT_SECRET",
                "OLDAP_EXPORT_SERVICE_JWT_SECRET",
                "OLDAP_EXPORT_DOWNLOAD_JWT_SECRET",
            )
        }
        env.update(
            SPZ_UPLOADS_ENABLED="true" if splats else "false",
            CORS_ORIGINS="https://archive.example",
            OLDAP_API_URL=base,
            MEDIA_BASE_URL=origin + "/",
            HOME=str(output),
            UPLOADER_IMGDIR=str(output / "images"),
            OLDAP_MOBILE_UPLOAD_ROOT=str(output / "mobile"),
            OLDAP_INGEST_ROOT=str(output / "ingest"),
            OLDAP_IMPORT_RECORDS_ROOT=str(output / "records"),
            OLDAP_EXPORT_ROOT=str(output / "exports"),
        )
        runtime = dict(env=env, cwd=MEDIA / "mediaserver")
        log = stack.enter_context((output / "glb.log").open("a"))
        processes = []
        for command in (
            [str(MEDIA / ".venv/bin/gunicorn"), "-b", f"127.0.0.1:{helper}", "app:app"],
            ["caddy", "run", "--adapter", "caddyfile", "--config", str(config)],
        ):
            process = stack.enter_context(
                subprocess.Popen(command, **runtime, stdout=log, stderr=log)
            )
            stack.callback(process.terminate)
            processes.append(process)
        for _ in range(100):
            if any(p.poll() is not None for p in processes):
                raise RuntimeError(
                    "GLB service startup failed, inspect private glb.log"
                )
            try:
                if requests.get(origin + "/health", timeout=1).ok:
                    break
            except requests.ConnectionError:
                pass
            time.sleep(0.1)
        else:
            raise RuntimeError("GLB service readiness timeout")
        yield origin, runtime


def provision(call, con):
    """Provision fixture users, a private work folder and one archive destination."""
    con.update_query("""PREFIX oldap: <http://oldap.org/base#>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        INSERT DATA { GRAPH oldap:admin {
          oldap:Unknown a oldap:Role ; oldap:definedByProject oldap:SystemProject .
          <https://example.org/unknown> oldap:hasRole oldap:Unknown .
          <urn:probe:grant> rdf:reifies <<( <https://example.org/unknown> oldap:hasRole oldap:Unknown )>> ;
             oldap:hasDefaultDataPermission oldap:DATA_RESTRICTED .
        }}""")
    roles = ["ArchiveStructureEditor", "ArchiveMediaEditor", "ModelOwner"]
    for role in roles:
        call("PUT", "/admin/role/fasnacht/" + role, {"label": [role + "@en"]})
    password = secrets.token_urlsafe(24)
    for user, secret in [
        ("modeleditor", password),
        ("modelworker", os.environ["OLDAP_EXPORT_SERVICE_PASSWORD"]),
    ]:
        call(
            "PUT",
            "/admin/user/" + user,
            dict(
                givenName="Test",
                familyName=user,
                email=user + "@example.org",
                password=secret,
                inProjects=[
                    dict(
                        project="https://fasnacht.digital",
                        permissions=["ADMIN_CREATE"] if user == "modeleditor" else [],
                    )
                ],
                hasRole=(
                    {"fasnacht:" + role: "DATA_DELETE" for role in roles}
                    if user == "modeleditor"
                    else {}
                ),
            ),
        )

    def login(user, secret):
        return {
            "Authorization": "Bearer "
            + call("POST", "/admin/auth/" + user, {"password": secret}).json()[
                "accessToken"
            ]
        }

    editor = login("modeleditor", password)
    public = login("unknown", "")
    private = {"fasnacht:ModelOwner": "DATA_DELETE"}
    archive = {"fasnacht:ArchiveMediaEditor": "DATA_DELETE"}

    def create(kind, iri, grants, **props):
        call(
            "PUT",
            "/data/fasnacht/" + kind,
            {"iri": iri, "oldap:attachedToRole": grants, **props},
            headers=editor,
        )

    create(
        "shared:StagingArea",
        "ModelArea",
        private,
        **{
            "schema:name": "Models",
            "shared:mediaPath": "models",
            "shared:stagingDefaultRole": "fasnacht:ModelOwner",
            "shared:stagingQuotaBytes": 64000000,
        },
    )
    for key, parent in [
        ("ModelTop", {}),
        ("ModelFolder", {"shared:inStagingFolder": NS + "ModelTop"}),
    ]:
        create(
            "shared:StagingFolder",
            key,
            private,
            **{
                "schema:name": key if parent else "top",
                "shared:inStagingArea": AREA,
                **parent,
            },
        )
    create(
        "shared:ArchiveUnit",
        "ModelUnit",
        archive,
        **{"schema:name": ["Models@en"], "shared:archiveLevel": "shared:Fonds"},
    )
    create("fasnacht:Agent", "ModelProvider", archive)
    return editor, public


def export_model(call, check, editor, origin, runtime, kind, selection, source, suffix):
    """Freeze a real API snapshot, execute one worker claim and download its ZIP."""
    body = dict(projectShortName="fasnacht", kind=kind, selectionIri=selection)
    estimate = call("POST", "/exports/estimate", body, headers=editor).json()
    check(
        kind + " selects one original",
        estimate["filesTotal"] == 1 and estimate["sourceBytes"] == len(source),
    )
    job = call("POST", "/exports", body, status=202, headers=editor).json()
    path = "/exports/" + job["exportId"]
    worker = """from export_worker import SequentialExportWorker,ExportServiceClient,ExportWorkerSettings
worker=SequentialExportWorker(ExportServiceClient.from_environment(),ExportWorkerSettings.from_environment())
if not worker.run_once():
    raise RuntimeError('No export claimed')
"""
    subprocess.run(
        [str(MEDIA / ".venv/bin/python"), "-c", worker],
        **runtime,
        timeout=60,
        check=True,
    )
    check(
        kind + " ZIP ready",
        call("GET", path, headers=editor).json()["state"] == "READY",
    )
    url = call("POST", path + "/download-capability", headers=editor).json()["url"]
    if not url.startswith(origin + path + "/archive?"):
        raise AssertionError("Unexpected export location")
    response = requests.get(url, allow_redirects=False, timeout=15)
    check(kind + " download authorized", response.status_code == 200)
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        models = [name for name in archive.namelist() if name.lower().endswith(suffix)]
        check(
            kind + " original bytes",
            len(models) == 1 and archive.read(models[0]) == source,
        )


def check_model(call, check, create_connection, base, password, output, glb, spz):
    """Exercise the complete authorized lifecycle without contacting live services."""
    splats = spz is not None
    if splats:
        from check_spz import (
            captures,
            check_delivery,
            check_published_link,
            direct_upload,
            dispose,
        )

        model, second = captures(spz, output)
    else:
        model = glb
    suffix = model.suffix.lower()
    mime = "model/x.oldap.spz" if splats else "model/gltf-binary"
    source = model.read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    with media_services(base, output, splats=splats) as (origin, runtime):
        editor, public = provision(
            call, create_connection(userId="actor", credentials=password)
        )
        target = "/data/fasnacht/staging-upload-target"
        call("POST", target, TARGET, status=403, headers=public)
        upload = requests.post(
            origin + "/upload",
            headers=editor,
            data={
                "projectId": "fasnacht",
                "resourceClass": "shared:StagingMediaObject",
                "targetFormat": suffix[1:].upper(),
                **TARGET,
            },
            files={"file": (model.name, source, mime)},
            timeout=40,
            allow_redirects=False,
        )
        check("Private staging upload", upload.status_code == 200)
        info = upload.json()
        iri = info["iri"]
        asset = info["assetId"]
        url = origin + "/asset/" + asset
        detail = "/data/fasnacht/" + quote(iri, safe="")
        by_id = "/data/mediaobject/id/" + asset
        by_iri = "/data/mediaobject/iri/" + quote(iri, safe="")
        expected = {
            "dcterms:type": "dcmitype:Dataset",
            "shared:originalMimeType": mime,
            "shared:assetId": asset,
            "shared:checksum": digest,
            "shared:derivativeName": "web" + suffix,
            "shared:originalName": model.name,
            "shared:protocol": "http",
            "shared:path": info["storedPath"],
        }

        def verify(label, staged, visible):
            """Check scalar lookups and list-valued projections under both identities."""
            kind = (
                "shared:StagingMediaObject" if staged else "fasnacht:ArchiveMediaObject"
            )
            record = call("GET", detail, headers=editor).json()
            check(
                label + " class and original",
                record["rdf:type"] == [kind]
                and all(record[k] == [v] for k, v in expected.items()),
            )
            if splats and staged:
                check(
                    label + " private workspace grants",
                    record.get("oldap:attachedToRole")
                    == {"fasnacht:ModelOwner": "DATA_DELETE"},
                )
            unit = call(
                "GET", "/data/fasnacht/fasnacht:ModelUnit", headers=editor
            ).json()
            check(
                label + " placement",
                (iri in unit.get("shared:hasMediaObject", [])) == (not staged)
                and record.get("shared:inStagingFolder", [])
                == (["fasnacht:ModelFolder"] if staged else []),
            )
            for reader, allowed in ((editor, True), (public, visible)):
                actor = label + (" editor" if reader is editor else " unknown")
                for endpoint in (by_id, by_iri):
                    resp = call(
                        "GET", endpoint, headers=reader, status=200 if allowed else 404
                    )
                    if allowed:
                        values = resp.json()
                        check(
                            actor + " " + endpoint.split("/")[3] + " lookup",
                            values["iri"] == iri
                            and all(values[k] in (v, [v]) for k, v in expected.items()),
                        )
                rows = call(
                    "POST",
                    "/data/search/fasnacht/class/" + kind,
                    {
                        "resourceIris": [iri],
                        "includeProperties": [
                            "dcterms:type",
                            "shared:originalMimeType",
                        ],
                    },
                    headers=reader,
                ).json()
                check(
                    actor + " search visibility",
                    (
                        rows == []
                        if not allowed
                        else len(rows) == 1
                        and rows[0]["iri"] == iri
                        and rows[0]["dcterms:type"] == ["dcmitype:Dataset"]
                        and rows[0]["shared:originalMimeType"] == [mime]
                    ),
                )
            if splats:
                check_delivery(check, label, url, source, model.name, visible)
                return
            response = requests.get(url, timeout=10)
            check(
                label + " anonymous delivery",
                response.content == source if visible else response.status_code == 404,
            )

        verify("Staged", True, False)
        token = call("GET", by_iri, headers=editor).json()["token"]
        if splats:
            for size in (128, 256):
                name = f"thumb{size}.jpg"
                poster = requests.get(
                    url, params={"token": token, "derivative": name}, timeout=10
                )
                check(
                    f"Editor receives private {size}px poster",
                    info[f"thumb{size}Name"] == name
                    and poster.status_code == 200
                    and poster.headers.get("Content-Type") == "image/jpeg"
                    and poster.content.startswith(b"\xff\xd8"),
                )
        check(
            "Editor receives private original",
            requests.get(url + "/original", params={"token": token}, timeout=10).content
            == source,
        )
        export_model(
            call,
            check,
            editor,
            origin,
            runtime,
            "STAGING_FOLDER",
            FOLDER,
            source,
            suffix,
        )
        transform = {
            "targetClass": "fasnacht:ArchiveMediaObject",
            "expectedSourceClass": "shared:StagingMediaObject",
            "preserveClass": "shared:MediaObject",
            "properties": {
                "schema:name": ["Isolated model test@en"],
                "fasnacht:publicationStatus": NS + "PublicationStatus#InProgress",
                "dcterms:rights": NS + "CreativeCommons#OtherRightsStatement",
                "fasnacht:contributingAgent": "fasnacht:ModelProvider",
            },
            "attachedToRole": {"fasnacht:ArchiveMediaEditor": "DATA_DELETE"},
            "linkFrom": {
                "resourceIri": "fasnacht:ModelUnit",
                "property": "shared:hasMediaObject",
            },
        }
        call("POST", detail + "/transform", transform, headers=public, status=404)
        call("POST", detail + "/transform", transform, headers=editor)
        verify("Draft", False, False)
        export_model(
            call, check, editor, origin, runtime, "ARCHIVE_UNIT", UNIT, source, suffix
        )
        publish = {"resourceIri": iri, "permission": "DATA_VIEW"}
        route = "/archive/fasnacht/publication/"
        review = call("POST", route + "preview", publish, headers=editor).json()
        call(
            "POST",
            route + "apply",
            {**publish, "revision": review["revision"]},
            headers={**editor, "Idempotency-Key": str(uuid4())},
        )
        verify("Published", False, True)
        if splats:
            sibling = direct_upload(
                call, check, editor, origin, second, info, transform
            )
            # A linked public medium cannot be returned. Keep its lifecycle
            # separate from both guarded-discard cases on this disposable stack.
            linked = direct_upload(call, check, editor, origin, second, info, transform)
            check_published_link(call, check, editor, public, origin, linked)
        route = "/archive/fasnacht/return-to-staging/"
        state = call(
            "POST", route + "preview", {"mediaIri": iri}, headers=editor
        ).json()
        body = {
            "mediaIri": iri,
            "targetFolderIri": FOLDER,
            "revision": state["revision"],
        }
        call(
            "POST",
            route + "apply",
            body,
            status=403,
            headers={**public, "Idempotency-Key": str(uuid4())},
        )
        issued = time.monotonic()
        token = call("GET", by_id, headers=public).json()["token"]
        call(
            "POST",
            route + "apply",
            body,
            headers={**editor, "Idempotency-Key": str(uuid4())},
        )
        check(
            "Existing grant remains valid briefly",
            requests.get(url, params={"token": token}, timeout=10).content == source,
        )
        verify("Returned", True, False)
        if splats:
            check_delivery(
                check,
                "Independent direct record",
                origin + "/asset/" + sibling["assetId"],
                second.read_bytes(),
                second.name,
                True,
            )
        time.sleep(max(0, issued + 7 - time.monotonic()))
        check(
            "Expired grant denied",
            requests.get(url, params={"token": token}, timeout=10).status_code == 403,
        )
        if splats:
            dispose(
                call,
                check,
                editor,
                public,
                origin,
                output,
                info,
                sibling,
                second,
                FOLDER,
            )
