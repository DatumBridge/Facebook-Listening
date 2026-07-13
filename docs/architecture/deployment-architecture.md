# Deployment Architecture

## Runtime

- Container: `Dockerfile` → `uvicorn app.mcp_server:http_app --host 0.0.0.0 --port 8000`
- Local: `bash mcp_server_entrypoint.sh` or `python app/mcp_server.py` (stdio)

## Required secrets

| Variable | Required | Notes |
|----------|----------|-------|
| `APIFY_API_TOKEN` | Yes (for crawl/search) | From https://console.apify.com/account/integrations |
| `MONGODB_URI` | For storage tools | Optional if only crawling |
| `AIHUB_*` | For LLM analysis | Optional for crawl-only |

## Health

- HTTP healthcheck hits `/health` (container HEALTHCHECK)
- Functional Apify check: MCP tool `check_apify_status`

## Rollback

Revert crawler/MCP changes and redeploy previous image if tool errors are too strict for a given environment; restore token first when empty results were caused by missing secrets.
