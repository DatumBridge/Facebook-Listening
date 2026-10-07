# search_facebook

Search Facebook for posts, pages, or places using keywords. Useful for finding mentions of brands, topics, or trending discussions. Fails with a clear error if APIFY_API_TOKEN is missing or invalid (does not return empty results). Pass a single string or a list of strings for ``query``. Multiple keywords are searched sequentially and combined (deduplicated by post URL). Per-keyword failures are recorded in ``failed_queries`` and do not abort the whole batch unless every keyword fails. By default, results are kept in process short-term memory so workflow stage-2 `get_posts` can retrieve them without MongoDB. `get_posts` does NOT call Apify.

## Parameters

| Name | Required | Meaning |
|---|---|---|
| `query` | yes | Search keyword (string) OR list of keywords. When a list is provided, each keyword is searched sequentially and results are merged/deduplicated by post URL. Large lists are capped by SEARCH_MAX_QUERIES (default 10). |
| `search_type` | no | Type: 'posts', 'pages', 'places', or 'global' |
| `limit` | no | Maximum number of results per keyword search |
| `recent_posts` | no | Filter for recent posts only |
| `location` | no | Location filter (e.g., 'Hanoi, Vietnam') |
| `start_date` | no | Start date filter (YYYY-MM-DD) |
| `end_date` | no | End date filter (YYYY-MM-DD) |
| `persist` | no | If true (default), keep search hits in MCP short-term memory so a following get_posts stage can read them in the same process. Set false to skip. |

## Cases

### Typical call

Input:

```json
{
  "query": "quarterly report"
}
```

Output:

```json
{
  "success": true,
  "query": "quarterly report",
  "queries": [],
  "search_type": "example",
  "results_count": "example",
  "results": [],
  "crawled_at": "example",
  "run_id": "example-id",
  "dataset_id": "example-id",
  "saved_count": "example",
  "updated_count": "2026-09-08",
  "skipped_queries": [],
  "failed_queries": []
}
```

### Missing `query`

The tool rejects the call and does not guess the missing value.

Input:

```json
{}
```

Output:

```json
{
  "success": false,
  "error": {
    "error_code": "invalid_argument",
    "error_message": "query is required",
    "retryable": false
  }
}
```
