# crawl_facebook_comments

Crawl comments from one or multiple Facebook posts. Returns comments with author info, content, likes, and threading information. Fails with a clear error if APIFY_API_TOKEN is missing or invalid.

## Parameters

| Name | Required | Meaning |
|---|---|---|
| `post_urls` | yes | List of Facebook post URLs to crawl comments from |
| `limit` | no | Maximum comments per post |
| `include_nested_comments` | no | Include reply threads (up to 3 levels) |
| `view_option` | no | Sort mode: RANKED_UNFILTERED, RANKED_THREADED, or RECENT_ACTIVITY |

## Cases

### Typical call

Input:

```json
{
  "post_urls": [
    "example"
  ]
}
```

Output:

```json
{
  "success": true,
  "post_urls": [],
  "comments_count": "example",
  "comments": [],
  "crawled_at": "example"
}
```

### Missing `post_urls`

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
    "error_message": "post_urls is required",
    "retryable": false
  }
}
```
