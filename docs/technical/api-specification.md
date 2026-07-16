# API Specification — MCP Tools (Apify-related)

Transport: MCP Streamable HTTP / stdio (FastMCP).

## `check_apify_status`

- **Purpose:** Validate token without running a scrape actor
- **Input:** none
- **Success:** `{ status, username, user_id, message }`
- **Errors:** RuntimeError with config/auth message

## `search_facebook`

| Param | Type | Required | Notes |
|-------|------|----------|-------|
| query | string \| string[] | yes | Keyword, or list of keywords (searched sequentially, merged/deduped by URL). Lists are capped by `SEARCH_MAX_QUERIES` (default 10). LangGraph fans out one MCP call per keyword as a string for registry compatibility. |
| search_type | string | no | `posts` \| `pages` \| `places` \| `global` |
| limit | int | no | Maps to actor `max_posts` **per keyword** |
| recent_posts | bool | no | default true |
| location | string | no | |
| start_date / end_date | string | no | YYYY-MM-DD |

**Response extras (multi-query):** `queries`, `skipped_queries`, `failed_queries`.

**Errors:** missing/invalid `APIFY_API_TOKEN`, Apify actor failures. Per-keyword failures are recorded in `failed_queries` and do not abort the batch unless every keyword fails.

## `crawl_facebook_profile` / `crawl_facebook_group` / `crawl_facebook_comments`

See tool Field descriptions in `app/mcp_server.py`. Same auth error contract as search.
