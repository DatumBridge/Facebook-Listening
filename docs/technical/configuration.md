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
| Apify Console has dataset rows, MCP `results_count: 0` | Dataset read race after SUCCEEDED (fixed with retries) or undeployed mapping fix — compare Stage-1 `run_id` to Console URL; check pod logs for `dataset empty attempt=` / `raw_items=` |
| `results_count: 0` with no error and Apify dataset empty | Token OK; query/page genuinely empty or actor returned no rows |
| `get_posts` empty after successful search | Expected unless workflow called `save_posts` — `get_posts` reads MongoDB only |
| `save_posts` saved_count 0 | Rows lacked `post_id`/`url` (fixed fallbacks) or Mongo `MONGODB_URL` misconfigured |

### Other variables

See `.env.example` for `MONGODB_URI` and `AIHUB_*`.
