"""SPZ-specific acceptance on the model probe's disposable loopback stack."""

import gzip
import hashlib
import json
import math
import struct
from urllib.parse import quote
from uuid import uuid4

import requests

MIME = "model/x.oldap.spz"
ALLOWED = "https://archive.example"
UNRELATED = ALLOWED + ".invalid"


def captures(spz, output):
    """Return a local capture for both paths or generate a ring and a wave."""
    if spz is not True:
        return spz, spz
    paths = []
    count = 512
    for wave in (False, True):
        path = output / ("Wave.spz" if wave else "Ring.spz")
        points = bytearray()
        for i in range(count):
            angle = 2 * math.pi * i / count
            x, y = (
                (2 * i / count - 1, math.sin(2 * angle) / 2)
                if wave
                else (math.cos(angle), math.sin(angle))
            )
            for value in (x, y, 0):
                points.extend(round(4096 * value).to_bytes(3, "little", signed=True))
        path.write_bytes(
            gzip.compress(
                struct.pack("<4sII4B", b"NGSP", 3, count, 3, 12, 0, 0)
                + points
                + b"\xff" * count
                + (b"\xaa\x60\x60" if wave else b"\x50\x70\xb0") * count
                + b"\x60" * (3 * count)
                + struct.pack("<I", 3 << 30) * count
                + b"\x80" * (45 * count),
                mtime=0,
            )
        )
        paths.append(path)
    return paths


def check_delivery(check, label, url, source, name, visible):
    """Exercise Caddy, including authorization and CORS on actual byte ranges."""
    for variant in (
        "",
        "/original?download=1",
        "?derivative=thumb128.jpg",
        "?derivative=thumb256.jpg",
    ):
        endpoint = url + variant
        response = requests.get(
            endpoint, headers={"Origin": ALLOWED}, timeout=15, allow_redirects=False
        )
        if not visible:
            check(label + " private " + variant, response.status_code == 404)
            continue
        thumb = "thumb" in variant
        mime = "image/jpeg" if thumb else MIME
        check(
            label + " public " + variant,
            response.status_code == 200
            and response.headers.get("Content-Type") == mime
            and response.headers.get("Access-Control-Allow-Origin") == ALLOWED
            and (
                response.content.startswith(b"\xff\xd8")
                if thumb
                else response.content == source
            ),
        )
        if "original" in variant:
            disposition = response.headers["Content-Disposition"]
            check(
                label + " original name",
                "attachment" in disposition
                and (name in disposition or quote(name, safe="") in disposition),
            )
        head = requests.head(endpoint, timeout=10)
        check(
            label + " HEAD " + variant,
            head.status_code == 200
            and not head.content
            and int(head.headers["Content-Length"]) == len(response.content),
        )
        for origin in (ALLOWED, UNRELATED):
            part = requests.get(
                endpoint, headers={"Origin": origin, "Range": "bytes=2-17"}, timeout=10
            )
            check(
                label + " range " + variant + " " + origin,
                part.status_code == 206
                and part.content == response.content[2:18]
                and part.headers.get("Content-Range")
                == f"bytes 2-17/{len(response.content)}"
                and part.headers.get("Access-Control-Allow-Origin")
                == (ALLOWED if origin == ALLOWED else None),
            )
        denied = requests.get(endpoint, params={"token": "invalid"}, timeout=10)
        check(label + " invalid grant " + variant, denied.status_code == 403)
    if visible:
        for origin in (ALLOWED, UNRELATED):
            response = requests.options(
                url,
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "Range",
                },
                timeout=10,
            )
            check(
                label + " preflight " + origin,
                response.ok
                and response.headers.get("Access-Control-Allow-Origin")
                == (ALLOWED if origin == ALLOWED else None)
                and (
                    origin != ALLOWED
                    or "range"
                    in response.headers["Access-Control-Allow-Headers"].lower()
                ),
            )


def direct_upload(call, check, editor, origin, model, first, transform):
    """Create and publish an independent standalone archive medium."""
    source = model.read_bytes()
    response = requests.post(
        origin + "/upload",
        headers=editor,
        timeout=40,
        allow_redirects=False,
        data={
            "projectId": "fasnacht",
            "resourceClass": transform["targetClass"],
            "path": "models",
            "targetFormat": "SPZ",
            "attachedToRole": json.dumps(transform["attachedToRole"]),
            **transform["properties"],
        },
        files={"file": (model.name, source, None)},
    )
    check("Direct archive upload", response.status_code == 200)
    info = response.json()
    iri = info["iri"]
    check(
        "Independent archive identity",
        iri != first["iri"]
        and info["assetId"] != first["assetId"]
        and info["checksum"] == hashlib.sha256(source).hexdigest()
        and info["storedPath"] == "fasnacht/model3d/models",
    )
    url = origin + "/asset/" + info["assetId"]
    check_delivery(check, "Direct draft", url, source, model.name, False)
    route = "/archive/fasnacht/publication/"
    publish = {"resourceIri": iri, "permission": "DATA_VIEW"}
    review = call("POST", route + "preview", publish, headers=editor).json()
    call(
        "POST",
        route + "apply",
        {**publish, "revision": review["revision"]},
        headers={**editor, "Idempotency-Key": str(uuid4())},
    )
    check(
        "Both assets public",
        requests.head(url, timeout=10).status_code == 200
        and requests.head(origin + "/asset/" + first["assetId"], timeout=10).status_code
        == 200,
    )
    return info


def dispose(call, check, editor, public, origin, output, first, second, model, folder):
    """Guard deletion by grant, staging membership and exact asset/IRI pair."""

    def discard(info, expected, headers, status):
        response = requests.delete(
            origin + "/upload/" + info["assetId"],
            headers=headers,
            params={"expectedResourceIri": expected, "stagingOnly": "true"},
            timeout=20,
        )
        check(f"Guarded discard {status}", response.status_code == status)
        if status == 200:
            receipt = response.json()
            check(
                "Verified deletion receipt",
                receipt["iri"] == info["iri"]
                and receipt["assetId"] == info["assetId"]
                and receipt["cleanupPending"] is False,
            )
            call(
                "GET",
                "/data/mediaobject/id/" + info["assetId"],
                headers=editor,
                status=404,
            )
            check(
                "Asset files removed",
                not (output / "images" / info["storedPath"] / info["assetId"]).exists(),
            )

    rows = call(
        "POST",
        "/data/search/fasnacht/class/fasnacht:ArchiveMediaObject",
        {
            "resourceIris": [first["iri"], second["iri"]],
            "includeProperties": [
                "dcterms:type",
                "shared:originalMimeType",
                "shared:assetId",
            ],
        },
        headers=public,
    ).json()
    check(
        "Only the independent record is still discoverable",
        len(rows) == 1
        and rows[0]["iri"] == second["iri"]
        and rows[0]["shared:assetId"] == [second["assetId"]]
        and rows[0]["dcterms:type"] == ["dcmitype:Dataset"]
        and rows[0]["shared:originalMimeType"] == [MIME],
    )
    discard(first, first["iri"], public, 404)
    discard(first, second["iri"], editor, 409)
    discard(second, second["iri"], editor, 409)
    discard(first, first["iri"], editor, 200)
    route = "/archive/fasnacht/return-to-staging/"
    media = {"mediaIri": second["iri"]}
    review = call("POST", route + "preview", media, headers=editor).json()
    check(
        "Direct return finds matching storage",
        any(
            row["iri"] == folder and row["defaultRolePermission"] == "DATA_DELETE"
            for row in review["targetFolders"]
        ),
    )
    call(
        "POST",
        route + "apply",
        {**media, "targetFolderIri": folder, "revision": review["revision"]},
        headers={**editor, "Idempotency-Key": str(uuid4())},
    )
    record = call(
        "GET", "/data/fasnacht/" + quote(second["iri"], safe=""), headers=editor
    ).json()
    check(
        "Direct return preserves identity and restores private grants",
        record["shared:assetId"] == [second["assetId"]]
        and record["shared:checksum"] == [second["checksum"]]
        and record["shared:inStagingFolder"] == ["fasnacht:ModelFolder"]
        and record["oldap:attachedToRole"] == {"fasnacht:ModelOwner": "DATA_DELETE"},
    )
    check_delivery(
        check,
        "Direct returned",
        origin + "/asset/" + second["assetId"],
        model.read_bytes(),
        model.name,
        False,
    )
    discard(second, second["iri"], editor, 200)


def check_published_link(call, check, editor, public, origin, info):
    """Exercise link review against cached public reads and anonymous delivery."""
    ns = "http://fasnacht.digital/ns/"
    publication = "/archive/fasnacht/publication/"
    route = publication + "link/"
    detail = "/data/fasnacht/" + quote(info["iri"], safe="")
    target = {"mediaIri": info["iri"], "parentIri": ns + "ModelObject"}
    before = call("GET", detail, headers=public).json()
    call(
        "PUT",
        "/data/fasnacht/fasnacht:ArchiveObject",
        {
            "iri": "ModelObject",
            "schema:name": ["Model object@en"],
            "fasnacht:publicationStatus": ns + "PublicationStatus#InProgress",
            "oldap:attachedToRole": {"fasnacht:ArchiveMediaEditor": "DATA_DELETE"},
        },
        headers=editor,
    )
    call("POST", route + "preview", target, headers=editor, status=409)
    publish = {"resourceIri": target["parentIri"], "permission": "DATA_VIEW"}
    review = call("POST", publication + "preview", publish, headers=editor).json()
    call(
        "POST",
        publication + "apply",
        {**publish, "revision": review["revision"]},
        headers={**editor, "Idempotency-Key": str(uuid4())},
    )
    call("POST", route + "preview", target, headers=public, status=403)
    review = call("POST", route + "preview", target, headers=editor).json()
    check("Published medium has no parent yet", not review["alreadyLinked"])
    headers = {**editor, "Idempotency-Key": str(uuid4())}
    command = {**target, "revision": review["revision"]}
    call(
        "POST",
        route + "apply",
        {**target, "revision": "0" * 64},
        headers=headers,
        status=409,
    )

    def projected_parents():
        rows = call(
            "POST",
            "/data/search/fasnacht/class/fasnacht:ArchiveMediaObject",
            {
                "resourceIris": [info["iri"]],
                "includeProperties": ["fasnacht:archiveMediaObjectOf"],
            },
            headers=public,
        ).json()
        return rows[0].get("fasnacht:archiveMediaObjectOf", [])

    check("Public search before linking", not projected_parents())
    result = call("POST", route + "apply", command, headers=headers).json()
    replay = call("POST", route + "apply", command, headers=headers).json()
    check("Idempotent published link", result == replay and not result["alreadyLinked"])
    check(
        "Public search after linking",
        projected_parents() in (["fasnacht:ModelObject"], [target["parentIri"]]),
    )
    after = call("GET", detail, headers=public).json()
    check(
        "Published link leaves delivery and permissions intact",
        after["fasnacht:archiveMediaObjectOf"] == ["fasnacht:ModelObject"]
        and all(
            after[key] == before[key]
            for key in (
                "oldap:attachedToRole",
                "shared:assetId",
                "fasnacht:publicationStatus",
            )
        )
        and requests.head(origin + "/asset/" + info["assetId"], timeout=10).status_code
        == 200,
    )

    current = call("POST", route + "preview", target, headers=editor).json()
    check("Refreshed review confirms link", current["alreadyLinked"])
    withdrawal = call(
        "POST",
        "/archive/fasnacht/return-to-staging/preview",
        {"mediaIri": info["iri"]},
        headers=editor,
    ).json()
    check(
        "Published parent protects against withdrawal",
        any(
            row["iri"] == target["parentIri"] and row["reason"] == "RESOURCE_USE"
            for row in withdrawal["blockers"]
        ),
    )
