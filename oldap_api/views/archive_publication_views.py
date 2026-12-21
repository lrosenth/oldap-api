"""Authenticated project-neutral publication review and atomic apply endpoints."""

import re
from urllib.parse import urlsplit

from flask import Blueprint, request
from oldap_api.authentication import authenticated_connection, require_auth
from oldap_api.views.archive_structure_views import domain_response
from oldaplib.src.helpers.oldaperror import OldapErrorValue

archive_publication_bp = Blueprint("archive_publication", __name__)


def publication_service(project):
    """Resolve the versioned library service only when the new route is used.

    This lets an operator stage the API source before upgrading its library;
    the new feature fails closed until the matching library is installed.
    """
    from oldaplib.src.archive_publication import ArchivePublication

    return ArchivePublication(authenticated_connection(), project)


@archive_publication_bp.after_request
def private_response(response):
    """Prevent intermediary caching of authorization and reviewed resources."""
    response.headers["Cache-Control"] = "no-store"
    return response


def body(limit=8192):
    """Read a bounded object; the domain service checks its closed schema."""
    request.max_content_length = limit
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        raise OldapErrorValue("A JSON object is required.")
    return value


@archive_publication_bp.get("/archive/<project>/publication/capabilities")
@require_auth
@domain_response
def capabilities(project):
    """Expose configured publication capability for this authenticated actor."""
    return publication_service(project).capabilities(request.args.get("resourceIri"))


@archive_publication_bp.post("/archive/<project>/publication/preview")
@require_auth
@domain_response
def preview(project):
    """Review the complete affected set without changing stored resources."""
    return publication_service(project).preview(body())


@archive_publication_bp.post("/archive/<project>/publication/apply")
@require_auth
@domain_response
def apply(project):
    """Commit a reviewed command with an actor-scoped idempotency key."""
    return publication_service(project).apply(
        body(), request.headers.get("Idempotency-Key")
    )


@archive_publication_bp.get("/archive/<project>/publication/operations/<operation_id>")
@require_auth
@domain_response
def operation(project, operation_id):
    """Resolve an uncertain response without repeating publication."""
    return publication_service(project).operation(operation_id)


@archive_publication_bp.post("/archive/<project>/catalogue-image/<path:instiri>")
@require_auth
@domain_response
def catalogue_image(project, instiri):
    """Validate the transfer contract and invoke the archive domain transaction."""
    from oldaplib.src.xsd.xsd_datetimestamp import Xsd_dateTimeStamp

    data = body(256 * 1024)
    strings = {"archiveUnitIri", "expectedModificationDate", "expectedSourceClass", "targetClass", "draftStatus"}
    if (set(data) != strings | {"properties"} or not isinstance(data["properties"], dict)
            or not all(isinstance(data[key], str) and data[key].strip() for key in strings)):
        raise OldapErrorValue("Invalid catalogue image request fields.")
    return publication_service(project).catalogue_image(
        instiri, data["archiveUnitIri"], Xsd_dateTimeStamp(data["expectedModificationDate"], validate=True),
        data["properties"], source_class=data["expectedSourceClass"], target_class=data["targetClass"],
        draft_status=data["draftStatus"],
    )


def _link_body():
    """Reject self-links even with older libraries that deduplicate parent IRIs."""
    data = body()
    for key in ("mediaIri", "parentIri"):
        value = data.get(key)
        # The policy parser reports invalid schemes as configuration faults.
        # Reject client input here and forbid angle-bracket normalization.
        if not isinstance(value, str) or re.search(r"[\s<>\x00-\x1f]", value):
            raise OldapErrorValue("Expected absolute media and parent IRIs.")
        try:
            if urlsplit(value).scheme not in {"http", "https", "urn"}:
                raise ValueError()
        except ValueError:
            raise OldapErrorValue("Expected absolute media and parent IRIs.") from None
    if data["mediaIri"] == data["parentIri"]:
        raise OldapErrorValue("Distinct media and parent IRIs are required.")
    return data


@archive_publication_bp.post("/archive/<project>/publication/link/preview")
@require_auth
@domain_response
def preview_link(project):
    """Review adding one published parent without modifying the medium."""
    return publication_service(project).preview_link(_link_body())


@archive_publication_bp.post("/archive/<project>/publication/link/apply")
@require_auth
@domain_response
def apply_link(project):
    """Commit the revision-bound link and its actor-scoped receipt together."""
    return publication_service(project).apply_link(
        _link_body(), request.headers.get("Idempotency-Key")
    )
