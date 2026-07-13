# System Overview — Social Listening MCP

## Role

`social-listening` is an MCP tool provider for Facebook crawl/search via **Apify**, plus optional MongoDB storage and LLM analysis.

Studio / LangGraph workflows call tools over Streamable HTTP (`POST {baseURL}/mcp`).

## Components

| Component | Path | Responsibility |
|-----------|------|----------------|
| MCP server | `app/mcp_server.py` | Tool surface (`search_facebook`, `crawl_facebook_*`, `check_apify_status`, storage) |
| Apify crawler | `app/domain/crawler/apify_crawler/facebook.py` | Actor runs + result mapping |
| Exceptions | `app/core/exceptions.py` | Typed config/auth/service errors |
| Storage | `app/core/database.py` | MongoDB post persistence |

## Apify dependency

All Facebook crawl/search tools require a valid `APIFY_API_TOKEN`.

Actors:

- Profile/page posts: `KoJrdxJCTtpon81KY` (`apify/facebook-posts-scraper`)
- Search: `l6CUZt8H0214D3I0N` (`danek/facebook-search-ppr`)
- Groups: `2chN8UQcH1CfxLRNE`
- Comments: `us5srxAYnsrkgUv2v`

## Failure model (2026-07-11)

Previously, missing/invalid tokens caused methods to return `None`, and MCP tools responded with **empty result sets** (`results_count=0`). That looked like “no posts found” and hid configuration problems.

Current behavior:

1. Missing token → `ApifyConfigError` → MCP tool error with explicit message
2. Invalid/rejected token → `ApifyAuthError` → MCP tool error
3. Actor/API failure → `ExternalServiceError` → MCP tool error
4. Successful run with zero items → empty list (legitimate empty search)

Use `check_apify_status` to validate the token without running a paid actor scrape.

## Impacted callers

- DatumBridge Studio MCP tool nodes
- LangGraph workflows that bind `search_facebook` / `crawl_facebook_*`
- REST Apify job service (`app/services/facebook_apify_service.py`)
