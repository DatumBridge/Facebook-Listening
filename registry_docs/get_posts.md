# get_posts

Retrieve posts from MCP short-term memory (or an upstream stage binding). Important: this tool does NOT crawl Facebook. Stage-1 `search_facebook` / crawl tools write into process memory by default; then this tool reads them. MongoDB is not required.

## Parameters

| Name | Required | Meaning |
|---|---|---|
| `limit` | no | Maximum posts to retrieve |
| `sentiment` | no | Filter by sentiment: 'positive', 'negative', or 'neutral' |
| `page_name` | no | Filter by page/profile name |
| `posts` | no | Optional upstream posts/results (e.g. bind stage-1.output.results). When provided, returns these instead of short-term memory. get_posts never calls Apify — use search_facebook / crawl_* to crawl. |
| `results` | no | Alias of `posts` for binding search_facebook.results from a prior stage. |

## Cases

### Typical call

Input:

```json
{}
```

Output:

```json
{
  "success": true,
  "posts": [],
  "total_count": "example",
  "query_filter": "example",
  "source": "example",
  "message": "example"
}
```
