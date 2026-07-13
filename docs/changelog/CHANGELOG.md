# Changelog

## 2026-07-13

### Fixed

- **Apify client 3.x `Run` model** — `actor.call()` returns a pydantic `Run` with `default_dataset_id` (not a camelCase dict). Crawler now normalizes Run/dict and reads dataset items instead of raising `invalid run object`.
- **False empty `search_facebook` while Apify Console shows Output rows**: dataset items can lag after run SUCCEEDED; crawler now retries dataset reads with backoff via run-scoped `run(id).dataset()`
- `search_facebook` field mapping now accepts camelCase and snake_case Apify rows (`post_id`/`postId`, `message`/`text`, nested `author.name`, null counts)
- Null/string/dict reaction counts no longer raise Pydantic errors that made workflows look like “0 results” while Apify Console showed dataset output
- `save_posts` accepts `postId` / `url` fallbacks so search→save→`get_posts` does not silently drop every row
- `MONGODB_URI` is accepted as an alias of `MONGODB_URL` for storage tools

### Changed

- Apify search path logs `raw_items` / `mapped` / `run_id` / `dataset_id` for easier Console vs MCP comparison
- `SearchResponse` includes optional `run_id` / `dataset_id` so Studio Stage-1 can be matched to `console.apify.com/actors/runs/<run_id>`
- Tunables: `APIFY_DATASET_READ_ATTEMPTS` (default 6), `APIFY_DATASET_READ_INITIAL_DELAY_SEC` (default 0.75)

## 2026-07-11

### Added

- MCP tool `check_apify_status` to validate `APIFY_API_TOKEN` without scraping
- Typed errors: `ApifyConfigError`, `ApifyAuthError`
- Unit tests for missing-token fail-fast (`app/tests/test_apify_config.py`)
- Documentation under `docs/` (architecture, business, technical, ADR)

### Changed

- Apify crawler no longer returns `None` on config/auth/API failure — raises instead
- MCP crawl/search tools propagate Apify errors instead of empty result sets
- REST service search path calls `search` (was broken `search_posts`)
- `.gitignore` no longer ignores committed `tests/`

### Fixed

- Silent zero-result responses when Apify token was missing or invalid
- `_raise_tool_error` bare `raise` that broke non-AppError rethrow (`raise exc`)
- Client-facing Apify errors redact `apify_api_*` / Bearer token fragments
