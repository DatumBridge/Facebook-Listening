# Security Architecture

## Secrets

- `APIFY_API_TOKEN` must be injected via env/secrets manager — never commit `.env`
- Logs must not print the token value (only username/id after verification)
- `check_apify_status` returns account metadata only, not credentials

## Least privilege

- Token should be scoped to the Apify account used for Facebook actors
- Deny crawl when token is missing rather than silently returning empty data (avoids false-negative analytics)
- Client-facing Apify error details are sanitized (`apify_api_*` / Bearer fragments redacted)
- Crawler `logger.error` paths also use sanitized exception details

## Threat notes

| Risk | Mitigation |
|------|------------|
| Invalid token → silent empty results | Fail-fast `ApifyConfigError` / `ApifyAuthError` |
| Token leakage in logs | Never log `api_token`; verify endpoint returns username only |
| Over-scrape cost | Callers pass `limit` / `max_posts`; operators monitor Apify usage |
