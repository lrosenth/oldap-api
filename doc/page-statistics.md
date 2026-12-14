# Public page views

Disabled by default. Set OLDAP_STATISTICS_CONFIG to the path of a read-only JSON file and restart the API workers. Example for one site:

```json
{
  "database": "/var/lib/oldap/statistics/views.sqlite3",
  "timezone": "Europe/Zurich",
  "sites": {
    "collection": {
      "project": "https://example.org/projects/collection",
      "origins": ["https://collection.example.org"],
      "pages": ["home", "detail"],
      "referrers": ["google.ch", "google.com", "example.net"]
    }
  }
}
```

- Create the private, persistent, writable parent directory first. Workers on the same host share one local SQLite file. Use SQLite backup or stop writers before copying. Counters remain until removed by the operator. Use a fresh site key when changing project ownership to avoid exposing historical counters.
- Allow the frontend origin in the API CORS configuration (OLDAP_AUTH_ALLOWED_ORIGINS) and the site policy. Use exact origins without a trailing slash. Site keys and page names start with a lowercase letter and contain at most 48 lowercase letters, digits or hyphens.
- Optionally add a top-level country_database path to a locally provisioned MaxMind-compatible Country MMDB. Maintain and refresh the file separately and restart workers on replacement. Missing data produces unknown. Behind a reverse proxy, add trusted_proxies as a list of exact peer addresses or CIDRs only if the peer sets or appends the real client address as the rightmost X-Forwarded-For entry. Otherwise the peer address is used. No external lookup is made.

## Counting and reading

POST /statistics/collection/view with JSON such as `{"page":"detail","resource":"urn:uuid:12345678-1234-1234-1234-123456789abc","referrer":"www.google.ch"}` and a configured Origin. Omit credentials and the Referer header. Only page is required. Limit the body to 1024 bytes. Resource IDs must refer to public content, never to visitors. Referrers are direct (including missing), internal, the first configured matching hostname or parent domain, or other.

GET /statistics/collection?from=2026-12-01&to=2026-12-31 requires an OLDAP bearer token with ADMIN_USERS on the configured project or ADMIN_OLDAP on oldap:SystemProject. The server binds site to project. Dates are inclusive, up to 366 days. See the [OpenAPI contract](../API-def/oldap-api.yaml).

Each accepted request increments independent daily totals by page, device class, country and referrer, plus an optional resource counter by page type. The report returns up to 50 resources. No event history, visitor identity, raw IP, user agent, referrer URL or session is stored in the counters. Review proxy and application access logs separately.

Counts are approximate. Script blocking, delivery failures and bot filtering can lose views. A public client can spoof origins or resource IDs. Rate-limit writes at the reverse proxy and monitor disk usage. Do not use these counters for billing or auditing.

## Home acceptance, 2026-12-15

API 1.2.16 with oldaplib 1.2.14 was published and activated on Home as `lrosenth/oldap-api@sha256:8652261be213cb58b2fff5702397b1c5e11a4d0657a505b5aac6e208ec6e0759`. Two intentional page views persisted across an API restart. Anonymous access to reports was denied. Country lookup remains disabled. Production is unchanged.
