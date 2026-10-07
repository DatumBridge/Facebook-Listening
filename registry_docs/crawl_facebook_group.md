# crawl_facebook_group

Crawl posts from a Facebook Group. Returns posts sorted by the specified view option. Fails with a clear error if APIFY_API_TOKEN is missing or invalid.

## Parameters

| Name | Required | Meaning |
|---|---|---|
| `url` | yes | Facebook group URL |
| `limit` | no | Maximum number of posts to retrieve |
| `view_option` | no | Sorting order: CHRONOLOGICAL, RECENT_ACTIVITY, or TOP_POSTS |
| `only_posts_newer_than` | no | Filter posts from this date (e.g., '2025-01-01' or '7 days') |

## Cases

### Typical call

Input:

```json
{
  "url": "https://example.com/page"
}
```

Output:

```json
{
  "success": true,
  "url": "https://example.com/page",
  "type": "example",
  "posts_count": "example",
  "posts": [],
  "crawled_at": "example",
  "source": "example"
}
```

### Missing `url`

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
    "error_message": "url is required",
    "retryable": false
  }
}
```
