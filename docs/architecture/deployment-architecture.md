# Deployment Architecture

## Runtime

- Container: `Dockerfile` → `uvicorn app.mcp_server:http_app --host 0.0.0.0 --port 8000`
- Local: `bash mcp_server_entrypoint.sh` or `python app/mcp_server.py` (stdio)

## Required secrets

| Variable | Required | Notes |
|----------|----------|-------|
| `APIFY_API_TOKEN` | Yes (for crawl/search) | From https://console.apify.com/account/integrations |
| `AIHUB_*` | For LLM analysis | Optional for crawl-only |
| `MONGODB_URI` / `MONGODB_URL` | No | Only if `POST_STORE_MIRROR_MONGO=true` |

## Short-term memory

- Default store for `search_facebook` / crawl → `get_posts` is **process in-memory**.
- Prefer **one replica** for social-listening if Stage-2 relies on memory without bindings.
- Caps: `MEMORY_MAX_POSTS`, `MEMORY_TTL_SEC`.

## Health

- HTTP healthcheck hits `/health` (container HEALTHCHECK)
- Functional Apify check: MCP tool `check_apify_status`

## Rollback

Revert crawler/MCP changes and redeploy previous image if tool errors are too strict for a given environment; restore token first when empty results were caused by missing secrets.
