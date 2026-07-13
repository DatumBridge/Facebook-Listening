# Business Rules — Social Listening

## Crawl / search availability

1. Facebook crawl and search tools require a configured, valid `APIFY_API_TOKEN`.
2. Missing or invalid tokens must surface as tool errors, not as zero-result success payloads.
3. A successful Apify run that returns an empty dataset is a valid empty result (query genuinely matched nothing).

## Operator checklist

1. Set `APIFY_API_TOKEN` in deployment secrets / `.env`.
2. Restart the MCP server.
3. Call `check_apify_status` — expect `status: ok`.
4. Then run `search_facebook` or `crawl_facebook_profile`.

## Workflow impact

Workflows that previously treated `results_count == 0` as “no mentions” must also handle tool errors (token/config). Prefer branching on tool failure vs empty success.
