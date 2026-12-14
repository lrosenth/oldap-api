"""Browser-facing page-view contracts with real bearer claims and isolated SQLite."""

import json
from datetime import datetime, timedelta
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pytest
from flask import Flask

from oldap_api.views.statistics_views import register_statistics
from oldaplib.src.authentication import AuthorizationContext, TokenCodec, TokenSettings
from oldaplib.src.helpers.observable_dict import ObservableDict
from oldaplib.src.in_project import InProjectClass
from oldaplib.src.xsd.iri import Iri
from oldaplib.src.xsd.xsd_ncname import Xsd_NCName

SECRET = "isolated-statistics-test-key-at-least-32-bytes"
PROJECT = "https://example.org/projects/collection"
ORIGIN = "https://collection.example.org"
SITE = "/statistics/collection"
RESOURCE = "urn:uuid:12345678-1234-1234-1234-123456789abc"


def bearer(project=PROJECT, permission="ADMIN_USERS", user="admin"):
    """Use token-only authentication so tests require no external services."""
    actor = AuthorizationContext(
        userIri=Iri("https://example.org/users/" + user),
        userId=Xsd_NCName(user),
        inProject=InProjectClass({project: {permission}}),
        hasRole=ObservableDict(),
    )
    token = TokenCodec(TokenSettings(access_secret=SECRET)).issue_access_token(actor)
    return {"Authorization": "Bearer " + token}


@pytest.fixture
def config(tmp_path):
    return {
        "database": str(tmp_path / "views.db"),
        "sites": {
            "collection": {
                "project": PROJECT,
                "origins": [ORIGIN],
                "pages": ["home", "detail"],
                "referrers": ["example.com"],
            },
            "library": {
                "project": "https://example.org/projects/library",
                "origins": ["https://library.example.org"],
                "pages": ["home"],
            },
        },
        "trusted_proxies": ["10.1.2.0/24"],
    }


@pytest.fixture
def client_for(monkeypatch, tmp_path):
    monkeypatch.setenv("OLDAP_ACCESS_JWT_SECRET", SECRET)
    monkeypatch.setenv("OLDAP_BACKEND", "graphdb")
    monkeypatch.delenv("OLDAP_STATISTICS_CONFIG", raising=False)

    def build(config=None):
        if config is not None:
            path = tmp_path / "sites.json"
            path.write_text(json.dumps(config))
            monkeypatch.setenv("OLDAP_STATISTICS_CONFIG", str(path))
        app = Flask(__name__)
        app.testing = True
        register_statistics(app)
        return app.test_client()

    return build


@pytest.fixture
def client(client_for, config):
    return client_for(config)


def period():
    # Include midnight rollover if the test is running across local days.
    today = datetime.now(ZoneInfo("Europe/Zurich")).date()
    return {"from": today.isoformat(), "to": (today + timedelta(days=1)).isoformat()}


def test_disabled_by_default(client_for, tmp_path):
    client = client_for()
    assert (
        client.post(
            SITE + "/view", headers={"Origin": ORIGIN}, json={"page": "home"}
        ).status_code
        == 404
    )
    assert client.get(SITE, headers=bearer(), query_string=period()).status_code == 404
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "field,value",
    [
        ("origins", ["https://example.org/path"]),
        ("origins", []),
        ("origins", ["https://*.example.org"]),
        ("pages", "home"),
        ("pages", ["private?name"]),
        ("referrers", ["https://example.com"]),
    ],
)
def test_invalid_site_rejected_at_startup(client_for, config, field, value):
    config["sites"]["collection"][field] = value
    with pytest.raises(ValueError):
        client_for(config)


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "null",
        "http://collection.example.org",
        ORIGIN + ".invalid",
        "https://library.example.org",
    ],
)
def test_origin_must_match_this_site(client, tmp_path, origin):
    headers = {"Origin": origin} if origin else {}
    response = client.post(SITE + "/view", headers=headers, json={"page": "home"})
    assert response.status_code == 403
    assert not (tmp_path / "views.db").exists()


@pytest.mark.parametrize(
    "body",
    [
        [],
        {},
        {"page": "admin"},
        {"page": "home", "user": "alice"},
        {"page": "detail", "resource": "https://example.org/private?name=alice"},
        {"page": "home", "referrer": "https://example.com/?email=alice"},
        {"page": "home", "referrer": "192.0.2.123"},
    ],
)
def test_reject_unbounded_or_personal_fields(client, tmp_path, body):
    response = client.post(SITE + "/view", headers={"Origin": ORIGIN}, json=body)
    assert response.status_code == 400
    assert not (tmp_path / "views.db").exists()


def test_reject_large_payload(client):
    response = client.post(
        SITE + "/view", headers={"Origin": ORIGIN}, json={"page": "x" * 1024}
    )
    assert response.status_code == 413


@pytest.mark.parametrize("agent", ["Googlebot", "HeadlessChrome", "Example Spider"])
def test_ignore_bots_without_creating_statistics(client, tmp_path, agent):
    response = client.post(
        SITE + "/view",
        headers={"Origin": ORIGIN, "User-Agent": agent},
        json={"page": "home"},
    )
    assert response.status_code == 204
    assert not (tmp_path / "views.db").exists()


def test_public_counts_have_no_cookie_or_personal_fields(client, tmp_path):
    client.set_cookie("session", "private-session")
    for source in ["news.example.com", "private.other.org"]:
        response = client.post(
            SITE + "/view",
            headers={
                "Origin": ORIGIN,
                "User-Agent": "Mobile private-browser",
                "Referer": ORIGIN + "/alice?private",
            },
            environ_overrides={"REMOTE_ADDR": "8.8.4.4"},
            json={"page": "detail", "resource": RESOURCE, "referrer": source},
        )
        assert response.status_code == 204
        assert "Set-Cookie" not in response.headers
        assert response.cache_control.no_store
    response = client.get(SITE, headers=bearer(), query_string=period())
    assert response.status_code == 200
    assert response.cache_control.no_store
    assert "Set-Cookie" not in response.headers
    result = response.json
    assert result["total"] == 2
    assert result["resources"] == [{"page": "detail", "key": RESOURCE, "views": 2}]
    assert result["referrers"] == [
        {"key": "example.com", "views": 1},
        {"key": "other", "views": 1},
    ]
    assert result["countries"] == [{"key": "unknown", "views": 2}]
    assert result["devices"] == [{"key": "mobile", "views": 2}]
    db = (tmp_path / "views.db").read_bytes()
    for sensitive in (b"8.8.4.4", b"alice", b"private", b"news.example.com"):
        assert sensitive not in db and sensitive not in response.data


def test_reports_require_bound_project_or_system_admin(client):
    assert client.get(SITE, query_string=period()).status_code == 401
    for headers in (
        bearer(user="unknown"),
        bearer(permission="ADMIN_CREATE"),
        bearer(project="https://example.org/other"),
    ):
        assert (
            client.get(SITE, query_string=period(), headers=headers).status_code == 403
        )
    assert (
        client.post(
            SITE + "/view", headers={"Origin": ORIGIN}, json={"page": "home"}
        ).status_code
        == 204
    )
    assert (
        client.get(
            "/statistics/library", query_string=period(), headers=bearer()
        ).status_code
        == 403
    )
    root = bearer("oldap:SystemProject", "ADMIN_OLDAP")
    assert (
        client.get("/statistics/library", query_string=period(), headers=root).json[
            "total"
        ]
        == 0
    )
    assert client.get(SITE, query_string=period(), headers=root).json["total"] == 1


@pytest.mark.parametrize(
    "start,end",
    [
        ("", ""),
        ("2026-02-30", "2026-03-01"),
        ("20260101", "2026-01-02"),
        ("2026-03-02", "2026-03-01"),
        ("2024-01-01", "2025-01-01"),
    ],
)
def test_report_rejects_invalid_ranges(client, start, end):
    assert (
        client.get(
            SITE, headers=bearer(), query_string={"from": start, "to": end}
        ).status_code
        == 400
    )


@pytest.mark.parametrize(
    "remote,forwarded,expected",
    [
        ("10.1.2.3", "1.1.1.1, 8.8.4.4", "8.8.4.4"),
        ("8.8.8.8", "1.1.1.1", "8.8.8.8"),
        ("10.1.2.3", "invalid", None),
        ("10.2.0.1", "1.1.1.1", None),
    ],
)
def test_country_lookup_uses_only_trusted_proxy_hop(
    client_for, config, monkeypatch, remote, forwarded, expected
):
    reader = Mock()
    reader.get.return_value = {"country": {"iso_code": "CH"}}
    monkeypatch.setattr("maxminddb.open_database", lambda path: reader)
    client = client_for(dict(config, country_database="fixture.mmdb"))
    response = client.post(
        SITE + "/view",
        headers={"Origin": ORIGIN, "X-Forwarded-For": forwarded},
        environ_overrides={"REMOTE_ADDR": remote},
        json={"page": "home"},
    )
    assert response.status_code == 204
    if expected:
        reader.get.assert_called_once_with(expected)
    else:
        reader.get.assert_not_called()
    result = client.get(SITE, headers=bearer(), query_string=period()).json
    assert result["countries"] == [{"key": "CH" if expected else "unknown", "views": 1}]


def test_storage_failure_is_generic(client_for, config, tmp_path):
    client = client_for(dict(config, database=str(tmp_path / "missing" / "views.db")))
    response = client.post(
        SITE + "/view", headers={"Origin": ORIGIN}, json={"page": "home"}
    )
    assert response.status_code == 503
    assert str(tmp_path) not in response.text
