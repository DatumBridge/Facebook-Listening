# check_apify_status

Verify APIFY_API_TOKEN is configured and accepted by Apify. Call this first when crawl/search tools return errors or unexpected empty results. Does not print the token value.

## Parameters

| Name | Required | Meaning |
|---|---|---|
| — | — | This call takes no model arguments. |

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
  "result": "completed"
}
```
