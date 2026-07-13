# Configuration

## Environment variables

Copy `.env.example` to `.env` (never commit `.env`):

```bash
cp .env.example .env
# Edit APIFY_API_TOKEN=apify_api_...
```

### `APIFY_API_TOKEN` (required for Facebook tools)

1. Open [Apify Integrations](https://console.apify.com/account/integrations).
2. Create or copy an API token.
3. Set in local `.env` or Kubernetes/Docker secrets for the `social-listening` deployment.
4. Restart the MCP process so the env is loaded.
5. Validate:

```text
MCP tool: check_apify_status
→ { "status": "ok", "username": "...", "message": "APIFY_API_TOKEN is valid" }
```

### Common misconfiguration symptoms

| Symptom | Likely cause |
|---------|----------------|
| Tool error: `APIFY_API_TOKEN is not set` | Env missing / not injected into container |
| Tool error: `Apify rejected the API token` | Wrong, expired, or revoked token |
| Tool error: `invalid run object: Run(...)` | Undeployed apify-client 3.x compatibility — redeploy social-listening (normalizes `Run` / `default_dataset_id`) |
| MCP `isError: true` but workflow continues | Undeployed LangGraph fix — tool nodes must set `status: failed` on `isError` |
| `results_count: 0` with no error and Apify dataset empty | Token OK; query/page genuinely empty or actor returned no rows |
| `get_posts` empty after successful search | Same MCP process? Memory is process-local. Ensure Stage-1 ran with `persist=true` on this replica; or bind `results` ← `stage-1.output.results` |
| `save_posts` saved_count 0 | Rows lacked `post_id`/`url` (fixed fallbacks) or Mongo `MONGODB_URL` misconfigured |

### Other variables

See `.env.example` for `MONGODB_URI` / `MONGODB_URL`, `SEARCH_AUTO_SAVE`, and `AIHUB_*`.
