"""Opt-in page counts for public sites, with OLDAP project-scoped reporting."""

import json
import os
import re
import sqlite3
from datetime import date, datetime
from ipaddress import ip_address, ip_network
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import maxminddb
from flask import Blueprint, current_app, jsonify, request
from oldap_api.authentication import authenticated_connection, require_auth
from oldap_api.page_statistics import record_view, report
from oldaplib.src.enums.adminpermissions import AdminPermission
from oldaplib.src.xsd.iri import Iri

statistics_bp = Blueprint("statistics", __name__, url_prefix="/statistics")
KEY = re.compile(r"[a-z][a-z0-9-]{0,47}")
RESOURCE = re.compile(r"urn:uuid:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
DOMAIN = re.compile(r"(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}")


def register_statistics(app):
    """Load explicit site bindings once per process. No configuration means no writes."""
    app.register_blueprint(statistics_bp)
    filename = os.getenv("OLDAP_STATISTICS_CONFIG")
    if not filename:
        return
    config = json.loads(Path(filename).read_text(encoding="utf-8"))
    if not Path(config["database"]).is_absolute():
        raise ValueError("Statistics database requires an absolute path")
    config["timezone"] = ZoneInfo(config.get("timezone", "Europe/Zurich"))
    for name, site in config["sites"].items():
        if (
            not KEY.fullmatch(name)
            or not isinstance(site["pages"], list)
            or not site["pages"]
            or not isinstance(site["origins"], list)
            or not site["origins"]
            or not isinstance(site.get("referrers", []), list)
        ):
            raise ValueError("Invalid statistics site")
        site["project"] = Iri(site["project"])
        for origin in site["origins"]:
            url = urlsplit(origin)
            if (
                not url.hostname
                or url.username is not None
                or "*" in url.hostname
                or url.scheme not in ("https", "http")
                or origin != f"{url.scheme}://{url.netloc}"
            ):
                raise ValueError("Expected exact statistics origins")
        if not all(KEY.fullmatch(p) for p in site["pages"]) or not all(
            DOMAIN.fullmatch(d) for d in site.get("referrers", [])
        ):
            raise ValueError("Invalid statistics page or referrer")
    config["proxies"] = [
        ip_network(value) for value in config.get("trusted_proxies", [])
    ]
    if config.get("country_database"):
        try:
            config["reader"] = maxminddb.open_database(config["country_database"])
        except (OSError, maxminddb.InvalidDatabaseError):
            app.logger.warning("Country database unavailable. Using unknown country.")
    app.extensions["page_statistics"] = config


def _country(config):
    """Use only the nearest trusted proxy hop. Never persist the address."""
    reader = config.get("reader")
    if not reader or not request.remote_addr:
        return "unknown"
    try:
        address = ip_address(request.remote_addr)
        if any(address in network for network in config["proxies"]):
            address = ip_address(
                request.headers.get("X-Forwarded-For", "").rsplit(",", 1)[-1].strip()
            )
        if address.is_global:
            record = reader.get(str(address)) or {}
            code = record.get("country", {}).get("iso_code", "")
            if re.fullmatch("[A-Z]{2}", code):
                return code
    except (ValueError, OSError, maxminddb.InvalidDatabaseError):
        pass
    return "unknown"


def _device(agent):
    """Classify a browser coarsely without retaining its User-Agent."""
    if not agent:
        return "unknown"
    if (
        "ipad" in agent
        or "tablet" in agent
        or ("android" in agent and "mobile" not in agent)
    ):
        return "tablet"
    if "mobile" in agent or "iphone" in agent:
        return "mobile"
    return "desktop"


@statistics_bp.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@statistics_bp.errorhandler(sqlite3.Error)
def unavailable(error):
    """Do not expose filesystem details or block the originating page."""
    return jsonify(message="Statistics temporarily unavailable."), 503


@statistics_bp.post("/<site>/view")
def view(site):
    """Count one public route transition, accepting only bounded non-personal fields."""
    config = current_app.extensions.get("page_statistics", {})
    policy = config.get("sites", {}).get(site)
    if not policy:
        return "", 404
    if request.origin not in policy["origins"]:
        return "", 403
    agent = request.headers.get("User-Agent", "").lower()
    if re.search(r"bot|crawler|spider|headless|slurp|preview", agent):
        return "", 204
    request.max_content_length = 1024
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) - {"page", "resource", "referrer"}:
        return "", 400
    page = data.get("page")
    if not isinstance(page, str) or page not in policy["pages"]:
        return "", 400
    resource = data.get("resource")
    if "resource" in data and (
        not isinstance(resource, str) or not RESOURCE.fullmatch(resource)
    ):
        return "", 400
    source = data.get("referrer", "direct")
    if not isinstance(source, str):
        return "", 400
    if source not in ("internal", "direct", "other"):
        if len(source) > 253 or not DOMAIN.fullmatch(source):
            return "", 400
        source = next(
            (
                d
                for d in policy.get("referrers", [])
                if source == d or source.endswith("." + d)
            ),
            "other",
        )
    record_view(
        config["database"],
        site,
        datetime.now(config["timezone"]).date(),
        page=page,
        resource=resource,
        country=_country(config),
        referrer=source,
        device=_device(agent),
    )
    return "", 204


@statistics_bp.get("/<site>")
@require_auth
def statistics(site):
    """Serve up to 366 days to authenticated system or bound project administrators."""
    config = current_app.extensions.get("page_statistics", {})
    policy = config.get("sites", {}).get(site)
    if not policy:
        return "", 404
    actor = authenticated_connection().userdata
    grants = actor.inProject or {}
    if str(actor.userId) == "unknown" or not (
        AdminPermission.ADMIN_OLDAP in (grants.get(Iri("oldap:SystemProject")) or ())
        or AdminPermission.ADMIN_USERS in (grants.get(policy["project"]) or ())
    ):
        return "", 403
    try:
        start = date.fromisoformat(request.args.get("from", ""))
        end = date.fromisoformat(request.args.get("to", ""))
    except ValueError:
        return "", 400
    if (
        not 0 <= (end - start).days < 366
        or start.isoformat() != request.args["from"]
        or end.isoformat() != request.args["to"]
    ):
        return "", 400
    return jsonify(report(config["database"], site, start, end))
