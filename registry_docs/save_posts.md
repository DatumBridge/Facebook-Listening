# save_posts

Upsert posts into MCP short-term memory (dedupe by post_id). If the same posts were already stored by search_facebook / get_posts earlier in this process, saved_count will be 0 and updated_count will be > 0 — that is success, not an empty save. Check persisted_count (= saved + updated).

## Parameters

| Name | Required | Meaning |
|---|---|---|
| `posts` | yes | List of analyzed posts to save |

## Cases

### Typical call

Input:

```json
{
  "posts": [
    "example"
  ]
}
```

Output:

```json
{
  "success": true,
  "message": "example",
  "saved_count": "example",
  "updated_count": "2026-09-08",
  "persisted_count": "example",
  "skipped_count": "example",
  "memory_size": "example"
}
```

### Missing `posts`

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
    "error_message": "posts is required",
    "retryable": false
  }
}
```
