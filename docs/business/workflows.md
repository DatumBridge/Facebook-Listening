# Workflows — Social Listening

## Happy path (no MongoDB)

1. Operator configures `APIFY_API_TOKEN`.
2. Agent/workflow calls `check_apify_status` (optional but recommended).
3. Agent calls `search_facebook` or `crawl_facebook_*`.
4. Hits are kept in **MCP process short-term memory** (`persist=true` by default).
5. Stage-2 `get_posts` reads that memory in the **same MCP server process**.

```text
stage-1: search_facebook(query=...)
         → results[] + saved_count (in-memory)
stage-2: get_posts(limit=...)
         → reads short-term memory (source=memory)
```

MongoDB is **not required** for this path.

## Notes

- Memory is process-local: restarts / multiple replicas do not share it.
- Caps: `MEMORY_MAX_POSTS` (default 500), `MEMORY_TTL_SEC` (default 3600).
- Optional durable mirror: `POST_STORE_MIRROR_MONGO=true` + `MONGODB_URL`.
- **`save_posts` with `saved_count=0` and `updated_count>0` is success** — those
  post_ids were already written by `search_facebook` / crawl earlier. Use
  `persisted_count` (= saved + updated), not `saved_count` alone.

## Alternative: bind Stage-1 results

- `get_posts.results` ← `stage-1.output.results`

## Failure path (token)

1. Tool invoked without valid token.
2. Crawler raises `ApifyConfigError` or `ApifyAuthError`.
3. MCP returns tool error (`isError: true`); LangGraph should mark the stage failed.

## Use cases

- Brand mention search (`search_facebook`)
- Page monitoring (`crawl_facebook_profile`)
- Group monitoring (`crawl_facebook_group`)
- Comment deep-dive (`crawl_facebook_comments`)
- Short-term retrieval (`get_posts` — memory / optional upstream binding)
