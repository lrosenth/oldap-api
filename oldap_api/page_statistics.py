"""Daily page-view counters. No event log, visitor identifiers or joint profiles."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import date, timedelta


@contextmanager
def _database(path: str) -> Iterator[sqlite3.Connection]:
    """Use a short-lived connection per request and a bounded SQLite lock wait."""
    with closing(sqlite3.connect(path, timeout=1, autocommit=True)) as db:
        # Initialise outside the transaction so concurrent first writes do not
        # need to upgrade a read lock. Each report then sees a single snapshot.
        db.execute("""
            CREATE TABLE IF NOT EXISTS page_views (
                site TEXT NOT NULL, dimension TEXT NOT NULL, day TEXT NOT NULL,
                page TEXT NOT NULL, key TEXT NOT NULL, views INTEGER NOT NULL,
                PRIMARY KEY (site, dimension, day, page, key)
            ) WITHOUT ROWID
            """)
        db.autocommit = False
        with db:
            yield db


def record_view(
    path: str,
    site: str,
    day: date,
    *,
    page: str,
    resource: str | None,
    country: str,
    referrer: str,
    device: str,
) -> None:
    """Atomically increment independent counters for one validated page view.

    Only a resource needs its page type to distinguish different detail routes.
    A failure rolls back all dimensions together and propagates to the caller.
    """
    buckets = [
        ("pages", "", page),
        ("countries", "", country),
        ("referrers", "", referrer),
        ("devices", "", device),
    ]
    if resource:
        buckets.append(("resources", page, resource))
    with _database(path) as db:
        db.executemany(
            """
            INSERT INTO page_views (site, day, dimension, page, key, views)
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT DO UPDATE SET views = views + 1
            """,
            [(site, day.isoformat(), *bucket) for bucket in buckets],
        )


def report(path: str, site: str, start: date, end: date) -> dict:
    """Return inclusive daily totals, ranked breakdowns and the top 50 resources."""
    first, last = start.isoformat(), end.isoformat()
    with _database(path) as db:
        counts = dict(
            db.execute(
                """
                SELECT day, SUM(views) FROM page_views
                WHERE site = ? AND dimension = 'pages' AND day BETWEEN ? AND ?
                GROUP BY day
                """,
                (site, first, last),
            )
        )
        days = [
            (start + timedelta(days=i)).isoformat()
            for i in range((end - start).days + 1)
        ]
        result = {
            "from": first,
            "to": last,
            "total": sum(counts.values()),
            "days": [{"day": day, "views": counts.get(day, 0)} for day in days],
        }
        for dimension in ("pages", "countries", "referrers", "devices", "resources"):
            resources = dimension == "resources"
            rows = db.execute(
                """
                SELECT page, key, SUM(views) AS total FROM page_views
                WHERE site = ? AND dimension = ? AND day BETWEEN ? AND ?
                GROUP BY page, key ORDER BY total DESC, page, key LIMIT ?
                """,
                (site, dimension, first, last, 50 if resources else -1),
            )
            result[dimension] = [
                (
                    {"page": page, "key": key, "views": views}
                    if resources
                    else {"key": key, "views": views}
                )
                for page, key, views in rows
            ]
    return result
