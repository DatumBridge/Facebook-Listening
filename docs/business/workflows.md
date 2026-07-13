# Workflows — Social Listening

## Happy path

1. Operator configures `APIFY_API_TOKEN`.
2. Agent/workflow calls `check_apify_status` (optional but recommended).
3. Agent calls `search_facebook` or `crawl_facebook_*`.
4. Results mapped to MCP response models and returned to Studio/LangGraph.

## Failure path (token)

1. Tool invoked without valid token.
2. Crawler raises `ApifyConfigError` or `ApifyAuthError`.
3. MCP returns tool error message instructing operator to fix `APIFY_API_TOKEN`.
4. Workflow should pause/fail visibly — not continue as empty listening results.

## Use cases

- Brand mention search (`search_facebook`)
- Page monitoring (`crawl_facebook_profile`)
- Group monitoring (`crawl_facebook_group`)
- Comment deep-dive (`crawl_facebook_comments`)
- Stored post retrieval (`get_posts` — MongoDB, not Apify)
