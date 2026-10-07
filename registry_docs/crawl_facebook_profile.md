# crawl_facebook_profile

Crawl recent posts from a Facebook profile or page. Returns posts with content, reactions breakdown, comments count, and shares count. Fails with a clear error if APIFY_API_TOKEN is missing or invalid (does not return empty results).

## Parameters

| Name | Required | Meaning |
|---|---|---|
| `url` | yes | Facebook profile/page URL (e.g., https://www.facebook.com/VPBank) |
| `limit` | no | Maximum number of posts to retrieve |
| `only_posts_newer_than` | no | Filter posts from this date. Accepts: YYYY-MM-DD, ISO timestamp, or relative (e.g., '7 days', '2 weeks') |
| `only_posts_older_than` | no | Filter posts until this date. Same format as only_posts_newer_than |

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
