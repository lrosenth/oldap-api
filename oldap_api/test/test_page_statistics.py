"""Exercise aggregate statistics against disposable SQLite databases only."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, timedelta

import pytest

from oldap_api.page_statistics import record_view, report

DAY = date(2026, 12, 31)
VIEW = dict(
    page="record",
    resource="urn:test:1",
    country="CH",
    referrer="direct",
    device="mobile",
)


def test_new_database_includes_zero_days(tmp_path):
    result = report(str(tmp_path / "counts.db"), "demo", DAY, DAY)
    assert result == {
        "from": "2026-12-31",
        "to": "2026-12-31",
        "total": 0,
        "days": [{"day": "2026-12-31", "views": 0}],
        "pages": [],
        "resources": [],
        "countries": [],
        "referrers": [],
        "devices": [],
    }


def test_independent_counts_are_scoped_by_site_and_date(tmp_path):
    path = str(tmp_path / "counts.db")
    end = DAY + timedelta(days=2)
    record_view(path, "other", DAY, **VIEW)
    record_view(path, "demo", DAY - timedelta(days=1), **VIEW)
    record_view(path, "demo", end + timedelta(days=1), **VIEW)
    record_view(path, "demo", DAY, **VIEW)
    record_view(path, "demo", end, **VIEW)
    record_view(path, "demo", DAY, **dict(VIEW, page="story", country="FR"))
    record_view(path, "demo", DAY, **dict(VIEW, page="home", resource=None))
    result = report(path, "demo", DAY, end)
    assert result["total"] == 4
    assert result["days"] == [
        {"day": "2026-12-31", "views": 3},
        {"day": "2027-01-01", "views": 0},
        {"day": "2027-01-02", "views": 1},
    ]
    assert result["pages"] == [
        {"key": "record", "views": 2},
        {"key": "home", "views": 1},
        {"key": "story", "views": 1},
    ]
    assert result["resources"] == [
        {"page": "record", "key": "urn:test:1", "views": 2},
        {"page": "story", "key": "urn:test:1", "views": 1},
    ]
    assert result["countries"] == [{"key": "CH", "views": 3}, {"key": "FR", "views": 1}]
    assert result["devices"] == [{"key": "mobile", "views": 4}]
    assert result["referrers"] == [{"key": "direct", "views": 4}]


def test_resource_limit_applies_after_ranking(tmp_path):
    path = str(tmp_path / "counts.db")
    for i in range(51):
        record_view(path, "demo", DAY, **dict(VIEW, resource=f"urn:test:{i}"))
    record_view(path, "demo", DAY, **dict(VIEW, resource="urn:test:50"))
    result = report(path, "demo", DAY, DAY)
    assert result["total"] == 52
    assert len(result["resources"]) == 50
    assert result["resources"][0]["key"] == "urn:test:50"


def test_parallel_writers_only_store_five_daily_buckets(tmp_path):
    path = str(tmp_path / "counts.db")
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: record_view(path, "demo", DAY, **VIEW), range(20)))
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT views FROM page_views").fetchall() == [(20,)] * 5


def test_failure_in_final_bucket_rolls_back_entire_view(tmp_path):
    path = str(tmp_path / "counts.db")
    record_view(path, "demo", DAY, **VIEW)
    with closing(sqlite3.connect(path)) as db:
        db.execute("""
            CREATE TRIGGER reject_resource BEFORE UPDATE ON page_views
            WHEN NEW.dimension = 'resources'
            BEGIN SELECT RAISE(ABORT, 'blocked'); END
            """)
    with pytest.raises(sqlite3.IntegrityError, match="blocked"):
        record_view(path, "demo", DAY, **VIEW)
    assert report(path, "demo", DAY, DAY)["total"] == 1
