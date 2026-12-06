# Changelog

## 2026-12-05

### Changed

- **FastMCP 3.2.0.** Runtime pin is `fastmcp>=3.2.0,<4`. That closes the Windows `fastmcp install` command injection and the OAuth proxy consent gap, and drops `diskcache` (pickle cache, no patched release). Rebuild the image.

## 2026-07-16

### Fixed
- **`search_facebook` list `query` validation / timeout** — Accept `query` as string or list (`Any` to avoid FastMCP string-only rejection). Cap with `SEARCH_MAX_QUERIES` (default 10). Continue on per-keyword Apify failures; only fail when all keywords fail. Response includes `queries`, `skipped_queries`, `failed_queries`.

### Changed
- Multi-keyword search is sequential with merge/dedupe by post URL; `limit` applies per keyword.

## 2026-07-13

### Fixed

- **Stage-2 `get_posts` empty after Stage-1 search** — `get_posts` now reads **MCP short-term in-memory store** populated by `search_facebook` / crawl tools (MongoDB not required).
- **Apify client 3.x `Run` model** — `actor.call()` returns a pydantic `Run` with `default_dataset_id` (not a camelCase dict). Crawler now normalizes Run/dict and reads dataset items instead of raising `invalid run object`.
- **False empty `search_facebook` while Apify Console shows Output rows**: dataset items can lag after run SUCCEEDED; crawler now retries dataset reads with backoff via run-scoped `run(id).dataset()`
- `search_facebook` field mapping now accepts camelCase and snake_case Apify rows (`post_id`/`postId`, `message`/`text`, nested `author.name`, null counts)
- Null/string/dict reaction counts no longer raise Pydantic errors that made workflows look like “0 results” while Apify Console showed dataset output

### Changed

- Default post store is process **in-memory** short-term memory; Mongo is optional (`POST_STORE_MIRROR_MONGO`)
- Apify search path logs `raw_items` / `mapped` / `run_id` / `dataset_id`
- `SearchResponse` includes `run_id` / `dataset_id` / `saved_count` / `updated_count`
- `GetPostsResponse.source` is `memory` | `database` | `input`
- Tunables: `MEMORY_MAX_POSTS`, `MEMORY_TTL_SEC`, `SEARCH_AUTO_SAVE`, `APIFY_DATASET_READ_*`
- `save_posts` response clarifies that `saved_count=0` + `updated_count>0` means posts
  already existed in short-term memory; adds `persisted_count` / `memory_size`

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
